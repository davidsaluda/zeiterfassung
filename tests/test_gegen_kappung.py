# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Kappung der Gleitzeit (Entscheidungen vom 23.11.2026), unabhängig vom Bau aus der Spezifikation geschrieben (Black-Box).
Regel: an/aus, Stichtag (ab Werk 30.09.), Grenze (ab Werk 50:00); ab Werk an bei Dienstverhältnis Beamte Bayern, sonst aus. Mit Ablauf des
Stichtags wird ein Plus über der Grenze auf die Grenze gekappt, Minus nie; eine genehmigte Übernahme je Jahr (Stunden) kommt dazu, höchstens bis zum
tatsächlichen Plus. Nicht rückwirkend: erste Kappung am 30.09.2027. „Zu tun“ warnt ab 4 Wochen vor dem Stichtag (gelb, ab 7 Tagen rot).
Das Freizeitkonto wird nicht gekappt.

Aufbau der Fälle: Konto ohne Startwerte, Startsaldo per db.startkonto_setzen, erster Eintrag am Stichtag mit genau dem Tagessoll (8:00 = 480,
Voreinstellung 40 h Mo–Fr, Bayern), dazu ein Eintrag am Tag danach. Geprüft wird woche.konto am Tag nach dem Stichtag (der Stand am Stichtag selbst ist
in der Spezifikation offen: „mit Ablauf des Stichtags“). Die neuen Namen kennt dieser Test nicht; sie werden über konfig.STANDARD gesucht (Teilwörter
oben), die Übernahme über die Kandidaten in UEBERNAHME_METHODEN. Auf main fehlt die Regel: Die Tests sind dort rot (FAIL/ERROR), bis auf die Fälle,
die schon heute stimmen (Minus, Regel aus, Freizeitkonto, Nicht rückwirkend)."""
import os
import tempfile
import unittest
from datetime import date

from daten import konfig
from daten.db import Db
from kern import woche
from kern import zutun

# Erwartete Stelle der Regel: konfig.STANDARD (Seite „Arbeitszeit und Regeln“). Gesucht wird nach Teilwörtern, weil der Name erst im Bau entsteht.
TEIL_KAPPUNG = "kapp"
TEIL_STICHTAG = "stichtag"
TEIL_GRENZE = "grenze"
TEIL_DIENST = ("dienstverh", "kind_krank_dienst")          # Dienstverhältnis: eigener Schlüssel, sonst der vorhandene von „Kind krank“
BEAMTE_BY = "beamte_by"
# 23.11.2026: Der Schlüssel „dienstverhaeltnis“ kennt „angestellt“, nicht „gesetzlich“ (Wert der Wahl bei Kind krank); die Notbrücke in konfig.setzen ist entfernt.
GESETZLICH = "angestellt"
# Erwartete Stelle der Übernahme je Jahr: eine Methode der Db (wie uebertrag_setzen beim Urlaub), Aufruf (jahr, stunden).
UEBERNAHME_METHODEN = ("gleitzeit_uebernahme_setzen", "uebernahme_setzen", "kappung_uebernahme_setzen", "kappung_setzen")
SOLL = 480                                                   # Tagessoll Mo–Fr bei 40 h
STD = 60


def frisch():
    """Leere Wegwerf-Datenbank im Temp-Ordner (nie die echte)."""
    return Db(os.path.join(tempfile.mkdtemp(), "k.db"))


def hm(stunden: int, minuten: int = 0) -> int:
    """Stunden und Minuten als Minuten (Vorzeichen der Stunden gilt für beide)."""
    return stunden * STD + (minuten if stunden >= 0 else -minuten)


def _schluessel(*teile, ohne=()) -> str:
    """Erster Schlüssel in konfig.STANDARD, der alle Teilwörter enthält und keins aus ohne; AssertionError mit der erwarteten Stelle, wenn keiner da ist."""
    for k in sorted(konfig.STANDARD):
        if all(t in k for t in teile) and not any(t in k for t in ohne):
            return k
    raise AssertionError(f"Regel mit {teile} fehlt in konfig.STANDARD (erwartet: Kappung unter Arbeitszeit und Regeln)")


def schalter() -> str:
    """Schlüssel der Regel Kappung an/aus."""
    return _schluessel(TEIL_KAPPUNG, ohne=(TEIL_STICHTAG, TEIL_GRENZE, "uebernahme"))


def stichtag_wert(tag: int, monat: int):
    """Stichtag in der Schreibweise des Werkswerts (30.09.): „30“ und „09“ darin ersetzt, z. B. „30.09.“ → „31.03.“, „09-30“ → „03-31“."""
    vorgabe = konfig.STANDARD[_schluessel(TEIL_KAPPUNG, TEIL_STICHTAG)] if any(TEIL_KAPPUNG in k and TEIL_STICHTAG in k for k in konfig.STANDARD) \
        else konfig.STANDARD[_schluessel(TEIL_STICHTAG)]
    return str(vorgabe).replace("30", "{t:02d}", 1).replace("09", "{m:02d}", 1).format(t=tag, m=monat)


def grenze_wert(minuten: int):
    """Grenze in der Schreibweise des Werkswerts (50:00): 50 → Stunden, 3000 → Minuten, Text → „hh:mm“."""
    vorgabe = konfig.STANDARD[_schluessel(TEIL_KAPPUNG, TEIL_GRENZE)]
    if isinstance(vorgabe, str):
        return f"{minuten // STD}:{minuten % STD:02d}"
    return minuten if vorgabe == 3000 else minuten / STD


def dienst_schluessel() -> str:
    """Schlüssel des Dienstverhältnisses (eigener oder der von „Kind krank“)."""
    for teil in TEIL_DIENST:
        if any(teil in k for k in konfig.STANDARD):
            return _schluessel(teil)
    raise AssertionError("Dienstverhältnis fehlt in konfig.STANDARD")


def kappung(an: bool = True, **mehr) -> None:
    """Regel Kappung rückwirkend setzen (nur im Speicher), dazu weitere Regeln. KonfigFehler, wenn die Regel unbekannt ist."""
    konfig.setzen({schalter(): an, **mehr})


def uebernahme(db, jahr: int, stunden: int) -> None:
    """Genehmigte Übernahme eines Jahres in Stunden setzen (erwartete Stelle: Db-Methode, siehe UEBERNAHME_METHODEN)."""
    for name in UEBERNAHME_METHODEN:
        if hasattr(db, name):
            getattr(db, name)(jahr, stunden)
            return
    raise AssertionError(f"Übernahme je Jahr fehlt (erwartet eine Db-Methode aus {UEBERNAHME_METHODEN})")


def konto_um_stichtag(stand_min: int, stichtag: date, danach: date, danach_ist: int = SOLL, db=None) -> int:
    """Stand am Ende des Stichtags = stand_min (Startsaldo, erster Eintrag am Stichtag mit dem Soll, Saldo 0), Eintrag am Tag „danach“ mit danach_ist.
    Rückgabe: woche.konto am Tag „danach“. Liegt „danach“ auf einem freien Tag, zählt danach_ist zum Freizeitkonto, nicht hierher."""
    db = db or frisch()
    db.tag_setzen(stichtag, SOLL, 0, "", "")
    db.tag_setzen(danach, danach_ist, 0, "", "")
    db.startkonto_setzen("gleitzeit", stand_min)
    return woche.konto(db, danach)


STICHTAG_27, NACH_27 = date(2027, 9, 30), date(2027, 10, 1)       # Do / Fr


class KappungAmStichtag(unittest.TestCase):
    """Kappung mit den Werkswerten (30.09., 50:00) am ersten zulässigen Stichtag 30.09.2027; Prüfstelle woche.konto am Fr 01.10.2027."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_49_59_bleibt(self):
        """+49:59 = 2999 liegt unter 50:00 = 3000: bleibt; 01.10. Soll erfüllt (+0) → 2999."""
        kappung()
        self.assertEqual(konto_um_stichtag(hm(49, 59), STICHTAG_27, NACH_27), 2999)

    def test_50_00_bleibt(self):
        """+50:00 = 3000 genau an der Grenze: nichts verfällt → 3000."""
        kappung()
        self.assertEqual(konto_um_stichtag(hm(50), STICHTAG_27, NACH_27), 3000)

    def test_50_01_wird_gekappt(self):
        """+50:01 = 3001 > 3000: 1 Minute verfällt → 3000."""
        kappung()
        self.assertEqual(konto_um_stichtag(hm(50, 1), STICHTAG_27, NACH_27), 3000)

    def test_57_30_wird_gekappt(self):
        """+57:30 = 3450 > 3000: 450 Minuten (7:30) verfallen → 3000."""
        kappung()
        self.assertEqual(konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27), 3000)

    def test_minus_nie_gekappt(self):
        """−10:00 = −600: Minus wird nie gekappt → −600 (stimmt auch ohne Regel)."""
        kappung()
        self.assertEqual(konto_um_stichtag(hm(-10), STICHTAG_27, NACH_27), -600)

    def test_minus_ueber_grenze_nie_gekappt(self):
        """−60:00 = −3600, betragsmäßig über 50:00: trotzdem keine Kappung → −3600."""
        kappung()
        self.assertEqual(konto_um_stichtag(hm(-60), STICHTAG_27, NACH_27), -3600)

    def test_tag_danach_zaehlt_normal_weiter(self):
        """+57:30 gekappt auf 3000; Fr 01.10. 8:30 gearbeitet = 510 − 480 = +30 → 3030. Mo 04.10. ohne Eintrag: −480 → 2550 (keine zweite Kappung)."""
        kappung()
        db = frisch()
        self.assertEqual(konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27, SOLL + 30, db=db), 3030)
        self.assertEqual(woche.konto(db, date(2027, 10, 4)), 3030 - SOLL)

    def test_naechstes_jahr_wieder(self):
        """Nach der Kappung 2027 (3450 → 3000) bis Sa 30.09.2028 jeden Soll-Tag das Soll (Saldo 0), dazu Do 28.09. und Fr 29.09.2028 je +5:00
        (Soll + 300, unter der Tageshöchstzeit). Stand Ende 29.09.2028: 3000 + 300 + 300 = 3600 > 3000 → So 01.10.2028: 3000."""
        kappung()
        db = frisch()
        konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27, db=db)
        from kern import regeln                                   # nur für die Liste der Soll-Tage, der Rechenkern selbst wird nicht nachgebaut
        for d in regeln.tage_im_zeitraum(date(2027, 10, 2), date(2028, 9, 30)):
            soll = woche.soll_tag(d, None, db.eigene_frei_tage(d.year), db.abschnitte())
            if soll:
                db.tag_setzen(d, soll + (300 if d in (date(2028, 9, 28), date(2028, 9, 29)) else 0), 0, "", "")
        self.assertEqual(woche.konto(db, date(2028, 9, 29)), 3600)
        self.assertEqual(woche.konto(db, date(2028, 10, 1)), 3000)


class Uebernahme(unittest.TestCase):
    """Genehmigte Übernahme je Jahr (Stunden) zusätzlich zur Grenze, höchstens bis zum tatsächlichen Plus. Jahr der Übernahme = Jahr des Stichtags."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_5_stunden_bei_57_30(self):
        """Plus 3450, Grenze 3000 + Übernahme 300 = 3300 < 3450 → 3300 (55:00)."""
        kappung()
        db = frisch()
        uebernahme(db, 2027, 5)
        self.assertEqual(konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27, db=db), hm(55))

    def test_20_stunden_bei_57_30(self):
        """Plus 3450, Grenze 3000 + 1200 = 4200 > 3450: höchstens das tatsächliche Plus → 3450 (57:30), nichts verfällt."""
        kappung()
        db = frisch()
        uebernahme(db, 2027, 20)
        self.assertEqual(konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27, db=db), hm(57, 30))

    def test_uebernahme_nur_im_eigenen_jahr(self):
        """Übernahme 20 Std. für 2028 gilt nicht am Stichtag 2027: 3450 → 3000."""
        kappung()
        db = frisch()
        uebernahme(db, 2028, 20)
        self.assertEqual(konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27, db=db), 3000)


class Sonderfaelle(unittest.TestCase):
    """Stichtag am Samstag und im Schaltjahr, Regel aus, eigener Stichtag und eigene Grenze, Nicht rückwirkend, Freizeitkonto."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_stichtag_samstag_im_schaltjahr(self):
        """30.09.2028 ist ein Samstag (2028 Schaltjahr). Erster Eintrag Fr 29.09.2028 mit 8:00 (Saldo 0), Startsaldo 3450; Sa 30.09. und So 01.10. ohne
        Soll (Saldo 0). Kappung mit Ablauf des Samstags: Mo 02.10. mit 8:00 → 3000. Vor dem Stichtag (Fr 29.09.) noch 3450."""
        kappung()
        db = frisch()
        konto_um_stichtag(hm(57, 30), date(2028, 9, 29), date(2028, 10, 2), db=db)
        self.assertEqual(woche.konto(db, date(2028, 9, 29)), 3450)
        self.assertEqual(woche.konto(db, date(2028, 10, 2)), 3000)

    def test_schaltjahr_29_februar_zaehlt_mit(self):
        """Beginn Di 29.02.2028 (Faschingsdienstag, Soll 4:00): 4:00 gearbeitet = 0, Startsaldo 3000. Bis 30.09.2028 jeden Soll-Tag das Soll, am 29.02.
        stattdessen 4:00 + 7:30 = 690 (+450). Stand Ende 29.09.: 3000 + 450 = 3450 → So 01.10.2028: 3000."""
        kappung()
        db = frisch()
        from kern import regeln
        for d in regeln.tage_im_zeitraum(date(2028, 2, 29), date(2028, 9, 30)):
            soll = woche.soll_tag(d, None, db.eigene_frei_tage(d.year), db.abschnitte())
            if soll:
                db.tag_setzen(d, soll + (450 if d == date(2028, 2, 29) else 0), 0, "", "")
        db.startkonto_setzen("gleitzeit", 3000)
        self.assertEqual(woche.konto(db, date(2028, 3, 1)), 3450)
        self.assertEqual(woche.konto(db, date(2028, 9, 29)), 3450)
        self.assertEqual(woche.konto(db, date(2028, 10, 1)), 3000)

    def test_regel_aus(self):
        """Regel aus: +57:30 bleibt → 3450 (stimmt auch ohne Regel; sobald die Regel existiert, prüft er, dass „aus“ wirkt)."""
        kappung(False)
        self.assertEqual(konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27), 3450)

    def test_eigener_stichtag_und_grenze(self):
        """Stichtag 31.03., Grenze 40:00: Fr 31.03.2028, Stand 3450 > 2400 → Mo 03.04.2028 mit 8:00: 2400. Am 30.09.2028 (Werks-Stichtag) nichts."""
        kappung(**{_schluessel(TEIL_KAPPUNG, TEIL_STICHTAG): stichtag_wert(31, 3), _schluessel(TEIL_KAPPUNG, TEIL_GRENZE): grenze_wert(hm(40))})
        db = frisch()
        self.assertEqual(konto_um_stichtag(hm(57, 30), date(2028, 3, 31), date(2028, 4, 3), db=db), 2400)

    def test_nicht_rueckwirkend(self):
        """Regel an, Stichtag 30.09.2026 liegt vor der Einführung (23.11.2026): keine Kappung, +57:30 bleibt am Do 01.10.2026 → 3450
        (stimmt auch ohne Regel)."""
        kappung()
        self.assertEqual(konto_um_stichtag(hm(57, 30), date(2026, 9, 30), date(2026, 10, 1)), 3450)

    def test_freizeitkonto_nicht_gekappt(self):
        """Freizeitkonto +60:00 = 3600 (Startsaldo), Gleitzeit 0: nach dem Stichtag 3600 unverändert (stimmt auch ohne Regel)."""
        kappung()
        db = frisch()
        konto_um_stichtag(0, STICHTAG_27, NACH_27, db=db)
        db.startkonto_setzen("freizeit", hm(60))
        self.assertEqual(woche.freizeit_konto(db, NACH_27), 3600)


class Werkswerte(unittest.TestCase):
    """Werkswerte: Stichtag 30.09., Grenze 50:00, an bei Beamte Bayern, sonst aus (Erwartete Stelle: konfig.STANDARD und das Dienstverhältnis)."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_stichtag_und_grenze_ab_werk(self):
        """Stichtag-Wert enthält 30 und 09; Grenze ist 50 Std. (50, 3000 oder „50:00“)."""
        stichtag = str(konfig.STANDARD[_schluessel(TEIL_KAPPUNG, TEIL_STICHTAG)])
        self.assertIn("30", stichtag)
        self.assertIn("09", stichtag)
        self.assertIn(konfig.STANDARD[_schluessel(TEIL_KAPPUNG, TEIL_GRENZE)], (50, 50.0, 3000, "50:00"))

    def test_beamte_bayern_ab_werk_an(self):
        """Nur das Dienstverhältnis Beamte Bayern gesetzt, Schalter nicht angefasst: +57:30 → 3000."""
        konfig.setzen({dienst_schluessel(): BEAMTE_BY})
        self.assertEqual(konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27), 3000)

    def test_gesetzlich_ab_werk_aus(self):
        """Dienstverhältnis gesetzlich (Werkswert), Schalter nicht angefasst: keine Kappung → 3450. Der Schlüssel muss aber existieren."""
        schalter()
        konfig.setzen({dienst_schluessel(): GESETZLICH})
        self.assertEqual(konto_um_stichtag(hm(57, 30), STICHTAG_27, NACH_27), 3450)


def zutun_neu(db, heute: date, **regeln_) -> list:
    """Einträge von „Zu tun“, die nur mit Kappung an erscheinen (Unterschied zu Kappung aus). zutun_saldo_grenze 999 schaltet den alten Saldo-Hinweis
    (ab 40 Std.) praktisch ab, damit er nichts verdeckt. Erwartete Stelle: zutun.eintraege (Karte „Zu tun“, GET /api/zutun)."""
    kappung(False, zutun_saldo_grenze=999, **regeln_)
    aus = zutun.eintraege(db, heute, {})
    kappung(True, zutun_saldo_grenze=999, **regeln_)
    return [e for e in zutun.eintraege(db, heute, {}) if e not in aus]


def konto_am(stand_min: int, heute: date):
    """Db, deren Gleitzeit-Konto am Ende von heute stand_min zeigt (einziger Eintrag heute mit dem Soll, Startsaldo)."""
    db = frisch()
    db.tag_setzen(heute, SOLL, 0, "", "")
    db.startkonto_setzen("gleitzeit", stand_min)
    return db


class ZuTun(unittest.TestCase):
    """Warnung vor dem Stichtag 30.09.2027 bei Plus über der Grenze: ab 28 Tagen vorher gelb, ab 7 Tagen rot; sonst keine."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def _stufen(self, stand_min, heute, **regeln_):
        """Stufen der neuen Einträge."""
        return [e["stufe"] for e in zutun_neu(konto_am(stand_min, heute), heute, **regeln_)]

    def test_29_tage_vorher_nichts(self):
        """Mi 01.09.2027 = 29 Tage vor dem 30.09.: noch keine Warnung."""
        self.assertEqual(self._stufen(hm(57, 30), date(2027, 9, 1)), [])

    def test_28_tage_vorher_gelb(self):
        """Do 02.09.2027 = 28 Tage (4 Wochen) vor dem 30.09., Plus 3450 > 3000: gelb."""
        self.assertEqual(self._stufen(hm(57, 30), date(2027, 9, 2)), ["gelb"])

    def test_8_tage_vorher_gelb(self):
        """Mi 22.09.2027 = 8 Tage vorher: noch gelb."""
        self.assertEqual(self._stufen(hm(57, 30), date(2027, 9, 22)), ["gelb"])

    def test_7_tage_vorher_rot(self):
        """Do 23.09.2027 = 7 Tage vorher: rot."""
        self.assertEqual(self._stufen(hm(57, 30), date(2027, 9, 23)), ["rot"])

    def test_am_stichtag_rot(self):
        """Do 30.09.2027 = 0 Tage vorher (Kappung erst mit Ablauf des Tages): rot."""
        self.assertEqual(self._stufen(hm(57, 30), date(2027, 9, 30)), ["rot"])

    def test_genau_an_der_grenze_nichts(self):
        """Plus 3000 = Grenze: nichts verfällt, keine Warnung."""
        self.assertEqual(self._stufen(hm(50), date(2027, 9, 23)), [])

    def test_minus_nichts(self):
        """Minus −10:00 und −60:00: Minus wird nie gekappt, keine Warnung."""
        self.assertEqual(self._stufen(hm(-10), date(2027, 9, 23)), [])
        self.assertEqual(self._stufen(hm(-60), date(2027, 9, 23)), [])

    def test_modul_gleitzeit_aus_nichts(self):
        """Modul gleitzeit aus: keine Warnung, auch bei 3450 am 23.09.2027 (zusätzlich muss die Warnung mit Modul an erscheinen, sonst prüft der Fall nichts)."""
        self.assertEqual(self._stufen(hm(57, 30), date(2027, 9, 23)), ["rot"])
        self.assertEqual(self._stufen(hm(57, 30), date(2027, 9, 23), module_aus=["gleitzeit"]), [])

    def test_regel_aus_nichts(self):
        """Regel aus: keine Warnung. Geprüft wird direkt: kein Eintrag nennt den 30.09.2027 oder „Kapp“/„verfällt“."""
        db = konto_am(hm(57, 30), date(2027, 9, 23))
        kappung(False, zutun_saldo_grenze=999)
        texte = " ".join(e["text"] for e in zutun.eintraege(db, date(2027, 9, 23), {}))
        self.assertNotIn("30.09.", texte)
        self.assertNotIn("Kapp", texte)

    def test_vor_einfuehrung_nichts(self):
        """Do 24.09.2026, 6 Tage vor dem 30.09.2026, aber vor der Einführung (nicht rückwirkend, erste Kappung 30.09.2027): keine Warnung."""
        self.assertEqual(self._stufen(hm(57, 30), date(2026, 9, 24)), [])


if __name__ == "__main__":
    unittest.main()
