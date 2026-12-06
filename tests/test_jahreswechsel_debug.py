# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging nach dem Release 20261129.0537, Team jahreswechsel: Grenzfälle des Rechenkerns um den Jahreswechsel 2026/27, Elternzeit-Abschnitte 2027
und die Zeitumstellung 2026/2027. Jede Erwartung ist von Hand nach den Zählregeln gerechnet (Herleitung neben der Zahl). Alle Tests laufen in
Wegwerf-Datenbanken (tests.vorlage.frisch) mit vorgestellter Uhr (heute_ist), nie mit der echten Datenbank.

Kalender (Bayern, Voreinstellungen): 01.01.2027 Fr (Neujahr), 06.01.2027 Mi (Hl. Drei Könige), Ostern 2027 am 28.03. (Karfreitag 26.03.,
Ostermontag 29.03.), Christi Himmelfahrt 06.05.2027 (Do), 31.12.2026 Do (Silvester frei). Sommerzeit 2027 vom So 28.03. 02:00 bis So 31.10. 03:00."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

import server
from daten import konfig, rueckgaengig, stempel
from routen import routen_bericht, routen_zeiten
from kern import bericht, regeln, urlaub as ur, woche
from kern.regeln import Abschnitt
from tests.test_gegen_resturlaub import heute_ist
from tests.vorlage import SERVER_TAKT, frisch

WINTER, SOMMER = timezone(timedelta(hours=1)), timezone(timedelta(hours=2))   # MEZ und MESZ
OHNE_FREI = set()                                                              # keine eigenen freien Tage


def werktage(von: date, bis: date) -> list:
    """Alle Tage Mo–Fr von „von“ bis „bis“ (die Aufrufer wählen Zeiträume ohne Feiertag in Bayern)."""
    return [von + timedelta(days=i) for i in range((bis - von).days + 1) if (von + timedelta(days=i)).weekday() < 5]


class MitDb(unittest.TestCase):
    """Je Test eine leere Datenbank und Regeln ab Werk."""

    def setUp(self):
        """Legt eine frische Datenbank an und setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.db = frisch()
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def tage(self, art: str, tage: list, konto: int = 0) -> None:
        """Trägt an jedem Tag einen ganzen Tag der Art ein (konto: Herkunftsjahr bei angespartem Urlaub)."""
        for d in tage:
            self.db.tag_setzen(d, 0, 0, art, "", konto)

    def stand(self, jahr: int, heute: date) -> dict:
        """bericht.urlaub_stand des Jahres mit eingefrorenem „heute“."""
        with heute_ist(heute):
            return bericht.urlaub_stand(self.db, jahr)


# ---------------------------------------------------------------------------------------------------------------- 1) Jahreswechsel 2026/27

class UrlaubUebertrag2027(MitDb):
    """Resturlaub 2026 geht als Übertrag nach 2027 und verfällt an der Frist 31.03.2027 (ohne Ansparen, ab Werk)."""

    def setUp(self):
        """Legt 8 Tage Urlaub im Juli 2026 und einen Tag Urlaub im Januar 2027 an."""
        super().setUp()
        self.tage("urlaub", werktage(date(2026, 7, 6), date(2026, 7, 15)))   # 8 Tage Urlaub 2026
        self.tage("urlaub", [date(2027, 1, 4)])                               # 1 Tag Urlaub 2027 (Mo)

    def test_vor_der_frist(self):
        # Rest 2026 = 30 − 8 = 22 → Übertrag 22; Rest 2027 = 30 + 22 − 1 = 51
        u = self.stand(2027, date(2027, 2, 1))
        self.assertEqual((u["uebertrag_auto"], u["uebertrag"], u["genommen"], u["rest"], u["frist"], u["frist_vorbei"]),
                         (22.0, 22.0, 1, 51.0, "2027-03-31", False))

    def test_nach_der_frist(self):
        # bis zur Frist verbraucht der eine Tag zuerst den Übertrag: offen 22 − 1 = 21, verfällt; Rest 30 + 22 − 21 − 1 = 30
        u = self.stand(2027, date(2027, 4, 15))
        self.assertEqual((u["frist_vorbei"], u["frist_offen"], u["frist_verfallen"], u["rest"]), (True, 21.0, 21.0, 30.0))

    def test_2026_selbst_ohne_uebertrag(self):
        # erstes Jahr mit Einträgen: kein Übertrag; Rest 30 − 8 = 22
        u = self.stand(2026, date(2026, 12, 31))
        self.assertEqual((u["uebertrag"], u["genommen"], u["rest"]), (0.0, 8, 22.0))


class AngesparterUrlaub2027(MitDb):
    """Angesparter Urlaub je Herkunftsjahr: höchstens 15 Tage, nutzbar bis Herkunftsjahr + 3, ältestes Konto zuerst."""

    def setUp(self):
        """Legt angesparten Urlaub aus 2023 (3 Tage), 2024 (5 Tage) und 2026 (2 Tage) an."""
        super().setUp()
        for herkunft, tage in ((2023, 3), (2024, 5), (2026, 2)):
            self.db.konto_setzen(herkunft, tage)

    def konten(self, jahr: int, heute: date) -> list:
        """(Herkunft, Rest, nutzbar) je Konto und das nächste Konto des Jahres."""
        u = self.stand(jahr, heute)
        return [(k["herkunft"], k["rest"], k["nutzbar"]) for k in u["konten"]], u["naechstes_konto"]

    def test_2023_endet_mit_2026(self):
        # 2026 − 2023 = 3: 2023 noch nutzbar und das älteste; 2027 − 2023 = 4: nicht mehr, ältestes ist 2024
        self.assertEqual(self.konten(2026, date(2026, 12, 31)), ([(2023, 3.0, True), (2024, 5.0, True), (2026, 2.0, True)], 2023))
        self.assertEqual(self.konten(2027, date(2027, 1, 1)), ([(2023, 3.0, False), (2024, 5.0, True), (2026, 2.0, True)], 2024))

    def test_buchen_2027_aus_2024(self):
        self.tage("angespart", [date(2027, 1, 5)], konto=2024)
        self.assertEqual(self.konten(2027, date(2027, 1, 6))[0][1], (2024, 4.0, True))
        self.assertEqual(self.stand(2027, date(2027, 1, 6))["angespart_genommen_jahr"], 1)

    def test_verfall_und_obergrenze(self):
        self.assertEqual(ur.verfaellt_am(2024), date(2027, 12, 31))
        ur.pruefe_konto(2026, 15)                               # genau 15 Tage erlaubt
        with self.assertRaises(konfig.Meldung):
            ur.pruefe_konto(2026, 15.5)


class KindKrankUeberDenJahreswechsel(MitDb):
    """Kind krank: Limit nach Jahr (gesetzlich 2026 15, 2027 10), Zähler beginnt am 01.01. neu."""

    def arten(self) -> dict:
        """{Datum: Art} aller Tage (wie die Aufrufer von ganzen_tag_pruefen)."""
        return {t.datum: t.art for t in self.db.tage_alle()}

    def pruefen(self, d: date, startwerte=None) -> None:
        """Eingabeprüfung eines neuen Tages „Kind krank“ am Tag d."""
        regeln.ganzen_tag_pruefen(d, regeln.KIND_KRANK, 0, OHNE_FREI, [], self.arten(), startwerte)

    def test_limit_je_jahr_und_dienst(self):
        self.assertEqual((regeln.kind_krank_max(2026), regeln.kind_krank_max(2027)), (15, 10))
        konfig.setzen({"kind_krank_dienst": "beamte_by"})
        self.assertEqual((regeln.kind_krank_max(2026), regeln.kind_krank_max(2027)), (12, 8))

    def test_wechsel_des_dienstes_ab_2027(self):
        konfig.aendern({"kind_krank_dienst": "beamte_by"}, "ab_datum", "2027-01-01")
        self.assertEqual((regeln.kind_krank_max(2026), regeln.kind_krank_max(2027)), (15, 8))

    def test_volles_2026_zaehlt_2027_nicht(self):
        self.tage(regeln.KIND_KRANK, werktage(date(2026, 11, 2), date(2026, 11, 20)))     # 15 Tage
        with self.assertRaises(konfig.Meldung):
            self.pruefen(date(2026, 11, 23))
        self.pruefen(date(2027, 1, 4))                          # 2027: 0 von 10
        u = self.stand(2027, date(2027, 1, 4))
        self.assertEqual((u["kind_krank"], u["kind_krank_max"], u["kind_krank_rest"]), (0, 10, 10))

    def test_2027_nach_zehn_tagen_voll(self):
        self.tage(regeln.KIND_KRANK, werktage(date(2027, 1, 11), date(2027, 1, 22)))      # 10 Tage
        with self.assertRaises(konfig.Meldung):
            self.pruefen(date(2027, 1, 25))


class Gleittage2027(MitDb):
    """Gleittage zählen je Kalenderjahr (ab Werk 20)."""

    def test_neues_jahr_beginnt_bei_null(self):
        self.tage("gleittag", [date(2026, 12, 14), date(2026, 12, 15)])
        a, b = self.stand(2026, date(2027, 1, 4)), self.stand(2027, date(2027, 1, 4))
        self.assertEqual(((a["gleittage"], a["gleittage_rest"]), (b["gleittage"], b["gleittage_rest"])), ((2, 18), (0, 20)))


class Quote2027(MitDb):
    """Quote Januar und Jahr 2027 ohne Zeit aus Dezember 2026; Soll Januar 2027 = 19 Tage (21 Werktage ohne 01.01. und 06.01.)."""

    def setUp(self):
        """Legt einen HO-Tag im Dezember 2026 und HO-, Büro- und gemischte Tage im Januar 2027 an."""
        super().setUp()
        self.db.tag_setzen(date(2026, 12, 30), 480, 0, "", "")
        self.db.tag_setzen(date(2027, 1, 4), 480, 0, "", "")
        self.db.tag_setzen(date(2027, 1, 5), 0, 480, "", "")
        self.db.tag_setzen(date(2027, 1, 7), 240, 240, "", "")     # HO und Büro: Büro-Tag

    def test_januar(self):
        # HO 8 + 4 = 12:00, Büro 8 + 4 = 12:00, Quote 720 / 1440 = 50 %
        with heute_ist(date(2027, 2, 1)):
            r = bericht.monat(self.db, 2027, 1)
        self.assertEqual([r["text"][f] for f in ("ho", "dst", "ist", "quote", "soll")], ["12:00", "12:00", "24:00", "50,00 %", "152:00"])
        self.assertEqual([r["summe"][f] for f in ("ho_tage", "dst_tage", "soll_tage")], [1, 2, 19])

    def test_jahre_getrennt(self):
        with heute_ist(date(2027, 2, 1)):
            a, b = bericht.jahr(self.db, 2026), bericht.jahr(self.db, 2027)
        self.assertEqual((a["text"]["ho"], a["text"]["quote"]), ("08:00", "100,00 %"))
        self.assertEqual((b["text"]["ho"], b["text"]["dst"], b["text"]["quote"]), ("12:00", "12:00", "50,00 %"))


class Startwerte2026(MitDb):
    """Startwerte mit „ab“ 02.11.2026 gelten nur in 2026; 2027 rechnet Übertrag und Zähler daraus weiter."""
    START = {"ab": "2026-11-02", "ho_min": 0, "dst_min": 0, "urlaub": 20, "gleittage": 5, "krank": 0, "kind_krank": 15,
             "gleitzeit_min": 0, "freizeit_min": 0}

    def setUp(self):
        """Setzt Startwerte ab 02.11.2026 und legt Urlaub vor und nach „ab“ an."""
        super().setUp()
        self.db.startwerte_setzen(self.START, sichern=False)
        self.tage("urlaub", [date(2026, 10, 12), date(2026, 11, 9)])     # 12.10. liegt vor „ab“ (steckt im Startwert), 09.11. zählt

    def test_2026_mit_startwerten(self):
        u = self.stand(2026, date(2026, 12, 31))
        self.assertEqual((u["genommen"], u["rest"], u["gleittage"], u["kind_krank"], u["kind_krank_rest"]), (21, 9.0, 5, 15, 0))

    def test_2027_ohne_startwerte(self):
        # Übertrag 30 − 21 = 9; Start-Gleittage und -Kind-krank zählen 2027 nicht
        u = self.stand(2027, date(2027, 1, 4))
        self.assertEqual((u["uebertrag_auto"], u["urlaub_start"], u["gleittage"], u["kind_krank"], u["kind_krank_rest"]), (9.0, 0, 0, 0, 10))

    def test_kind_krank_limit_mit_startwert(self):
        sw = self.db.startwerte_lesen()
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(date(2026, 11, 10), regeln.KIND_KRANK, 0, OHNE_FREI, [], {}, sw)
        regeln.ganzen_tag_pruefen(date(2027, 1, 4), regeln.KIND_KRANK, 0, OHNE_FREI, [], {}, sw)


class UhrUeberSilvester(MitDb):
    """Laufende Uhr über Silvester-Mitternacht: gebucht auf den 31.12.2026 (Tag des Beginns), 2027 bleibt leer. Silvester ist ab Werk frei,
    die Zeit geht also aufs Freizeitkonto."""

    def gehen(self, beginn: datetime, jetzt: datetime) -> dict:
        """Uhr um beginn starten, um jetzt „Gehen“."""
        stempel.start(self.db, "dst", beginn)
        return stempel.stop(self.db, jetzt)

    def test_ohne_regelarbeitszeit(self):
        # 22:00 bis 01:00 = 3 Stunden, unter 6 Stunden ohne Pflichtpause
        konfig.setzen({konfig.MITTERNACHT_REGEL: True, "regelzeit_an": False})
        r = self.gehen(datetime(2026, 12, 31, 22, 0), datetime(2027, 1, 1, 1, 0))
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (180, "2026-12-31"))
        self.assertEqual(self.db.tage(2027), [])
        with heute_ist(date(2027, 1, 2)):
            self.assertEqual(woche.freizeit_konto(self.db, date(2026, 12, 31)), 180)
            self.assertEqual(bericht.jahr(self.db, 2027)["text"]["ist"], "00:00")

    def test_kappzeit_nach_20_uhr(self):
        # Regelarbeitszeit ab Werk 06:00–20:00: von 19:00 bis 01:00 zählt nur 19:00–20:00
        konfig.setzen({konfig.MITTERNACHT_REGEL: True})
        self.assertEqual(self.gehen(datetime(2026, 12, 31, 19, 0), datetime(2027, 1, 1, 1, 0))["gebucht_min"], 60)

    def test_regel_erst_ab_neujahr(self):
        # die laufende Uhr fragt die Regel von heute (01.01.2027), gebucht wird der 31.12.: 22:00 bis 00:30 = 150 Minuten
        konfig.setzen({"regelzeit_an": False})
        konfig.aendern({konfig.MITTERNACHT_REGEL: True}, "ab_datum", "2027-01-01")
        self.assertEqual(self.gehen(datetime(2026, 12, 31, 22, 0), datetime(2027, 1, 1, 0, 30))["gebucht_min"], 150)


# ---------------------------------------------------------------------------------------------------------------- 2) Elternzeit 2027

class Elternzeit2027(MitDb):
    """Elternzeit März–April, Elternteilzeit 20 Stunden Mo–Fr bis 15.08., ab 16.08. (mitten im Monat) Teilzeit 30 Stunden Mo–Do (7:30 je Tag)."""
    ABSCHNITTE = [(date(2027, 3, 1), date(2027, 4, 30), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"),
                  (date(2027, 5, 1), date(2027, 8, 15), 20.0, "elternteilzeit", "Mo,Di,Mi,Do,Fr"),
                  (date(2027, 8, 16), date(2027, 12, 31), 30.0, "teilzeit", "Mo,Di,Mi,Do")]

    def setUp(self):
        """Legt die Abschnitte für Elternzeit, Elternteilzeit und Teilzeit 2027 und je einen Tag davor und darin an."""
        super().setUp()
        for a in self.ABSCHNITTE:
            self.db.abschnitt_speichern(Abschnitt(*a))
        self.db.tag_setzen(date(2027, 2, 26), 480, 0, "", "")      # Fr vor der Elternzeit: Konto beginnt, Saldo 0
        self.db.tag_setzen(date(2027, 8, 2), 240, 0, "", "")       # Mo, Elternteilzeit
        self.db.tag_setzen(date(2027, 8, 17), 0, 450, "", "")      # Di, Teilzeit

    def monat(self, m: int) -> dict:
        """Monatsbericht 2027 mit „heute“ am Jahresende."""
        with heute_ist(date(2027, 12, 31)):
            return bericht.monat(self.db, 2027, m)

    def test_maerz_ohne_soll(self):
        # 23 Werktage im März ohne Karfreitag und Ostermontag = 21 Tage Elternzeit, kein Soll
        r = self.monat(3)
        self.assertEqual((r["summe"]["soll_tage"], r["text"]["soll"], r["summe"]["elternzeit_tage"]), (0, "00:00", 21))

    def test_august_zwei_abschnitte(self):
        # 02.–13.08.: 10 Tage × 4:00 = 40:00; 16.–31.08. Mo–Do: 10 Tage × 7:30 = 75:00; Quote 240 / 690 = 34,78 %
        r = self.monat(8)
        self.assertEqual((r["summe"]["soll_tage"], r["text"]["soll"], r["text"]["ho"], r["text"]["dst"], r["text"]["quote"]),
                         (20, "115:00", "04:00", "07:30", "34,78 %"))

    def test_gleitzeit_ueber_die_elternzeit(self):
        # Elternzeit kostet keine Gleitzeit; 03.–07.05. Mo–Fr ohne Himmelfahrt = 4 Tage × 4:00 Soll ohne Eintrag = −16:00
        with heute_ist(date(2027, 12, 31)):
            self.assertEqual([woche.konto(self.db, d) for d in (date(2027, 2, 28), date(2027, 4, 30), date(2027, 5, 7))], [0, 0, -960])

    def test_urlaubsanspruch_bleibt_eingabe(self):
        # kein automatisches Zwölfteln wegen Elternzeit (§ 17 BEEG ist eine Kann-Regel des Arbeitgebers): Anspruch bleibt die Eingabe
        self.assertEqual(self.stand(2027, date(2027, 6, 1))["anspruch"], 30.0)


class KappungMitTeilzeit(MitDb):
    """Kappung am Stichtag 30.09.2027 (erstes Jahr ab Werk, ab Werk nur für Beamte in Bayern) auch in einem Teilzeit-Abschnitt: über 50 Stunden
    verfällt der Rest."""

    def test_stichtag_im_teilzeit_abschnitt(self):
        konfig.setzen({"dienstverhaeltnis": "beamte_by"})
        self.db.abschnitt_speichern(Abschnitt(date(2027, 8, 16), date(2027, 12, 31), 30.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.db.meta_setzen("gleitzeit_start_min", 6000)
        self.db.tag_setzen(date(2027, 9, 29), 450, 0, "", "")      # Mi, Soll 7:30, Saldo 0
        self.db.tag_setzen(date(2027, 9, 30), 450, 0, "", "")      # Do, Stichtag, Saldo 0
        with heute_ist(date(2027, 10, 1)):
            self.assertEqual([woche.konto(self.db, d) for d in (date(2027, 9, 29), date(2027, 9, 30), date(2027, 10, 1))], [6000, 3000, 3000])


# ---------------------------------------------------------------------------------------------------------------- 3) Zeitumstellung

def ortszeit(wand: datetime) -> datetime:
    """Erfundene Ortszeit wie in Deutschland 2026 und 2027 (letzter Sonntag im März 02:00 bis letzter Sonntag im Oktober 03:00); die doppelte Stunde
    im Herbst ist mit fold=0 die Sommerzeit, mit fold=1 die Winterzeit (wie datetime.now)."""
    beginn = {2026: datetime(2026, 3, 29, 2), 2027: datetime(2027, 3, 28, 2)}[wand.year]
    ende = {2026: datetime(2026, 10, 25, 3), 2027: datetime(2027, 10, 31, 3)}[wand.year]
    w = wand.replace(tzinfo=None, fold=0)
    sommer = beginn <= w < ende and not (wand.fold and ende - timedelta(hours=1) <= w)
    return w.replace(tzinfo=SOMMER if sommer else WINTER)


class Zeitumstellung(MitDb):
    """Kommen und Gehen in den Nächten der Zeitumstellung: Dauer in echten Minuten, Kappzeit nach der Wanduhr (Regelarbeitszeit 06:00–20:00)."""

    def setUp(self):
        """Rechnet mit der Ortszeit des Tests statt der des Rechners."""
        super().setUp()
        ort = unittest.mock.patch.object(stempel, "_ortszeit", ortszeit)
        ort.start()
        self.addCleanup(ort.stop)

    def gehen(self, beginn: datetime, ende: datetime, **regel) -> int:
        """Uhr von beginn bis ende (beide mit Versatz) mit den Regeln „regel“; Rückgabe: gebuchte Minuten."""
        konfig.setzen(regel)
        stempel.start(self.db, "dst", beginn)
        return stempel.stop(self.db, ende)["gebucht_min"]

    def test_fruehjahr_2027_ohne_regelzeit(self):
        # 01:30 MEZ bis 03:30 MESZ = 1 Stunde
        self.assertEqual(self.gehen(datetime(2027, 3, 28, 1, 30, tzinfo=WINTER), datetime(2027, 3, 28, 3, 30, tzinfo=SOMMER), regelzeit_an=False), 60)

    def test_herbst_2027_ohne_regelzeit(self):
        # 02:40 MESZ bis 02:10 MEZ = 30 Minuten
        self.assertEqual(self.gehen(datetime(2027, 10, 31, 2, 40, tzinfo=SOMMER), datetime(2027, 10, 31, 2, 10, tzinfo=WINTER), regelzeit_an=False), 30)

    def test_fruehjahr_kappzeit_nach_der_wanduhr(self):
        # 01:30 MEZ bis 07:00 MESZ: vor 06:00 Kappzeit, es zählt 06:00–07:00 = 60
        self.assertEqual(self.gehen(datetime(2027, 3, 28, 1, 30, tzinfo=WINTER), datetime(2027, 3, 28, 7, 0, tzinfo=SOMMER)), 60)

    def test_herbst_kappzeit_nach_der_wanduhr(self):
        # 01:00 MESZ bis 07:00 MEZ: vor 06:00 Kappzeit, es zählt 06:00–07:00 = 60
        self.assertEqual(self.gehen(datetime(2027, 10, 31, 1, 0, tzinfo=SOMMER), datetime(2027, 10, 31, 7, 0, tzinfo=WINTER)), 60)

    def test_herbst_2026_vor_der_kappzeit(self):
        # 25.10.2026 liegt vor regeln.KAPPZEIT_AB: keine Kappzeit, 01:00 MESZ bis 07:00 MEZ = 7 Stunden − 30 Minuten Pflichtpause = 390
        self.assertEqual(self.gehen(datetime(2026, 10, 25, 1, 0, tzinfo=SOMMER), datetime(2026, 10, 25, 7, 0, tzinfo=WINTER)), 390)

    def test_herbst_beginn_vor_ein_uhr(self):
        # 00:30 MESZ bis 07:00 MEZ: vor 06:00 Kappzeit, es zählt 06:00–07:00 = 60 (der Beginn rückt in der Wanduhr des Endes auf 0, nie davor)
        self.assertEqual(self.gehen(datetime(2027, 10, 31, 0, 30, tzinfo=SOMMER), datetime(2027, 10, 31, 7, 0, tzinfo=WINTER)), 60)

    def test_ueber_mitternacht_vor_der_umstellung(self):
        # Sa 27.03. 19:00 MEZ bis So 28.03. 03:30 MESZ, gebucht auf Samstag: es zählt nur 19:00–20:00 (die Umstellung liegt am Tag danach)
        self.assertEqual(self.gehen(datetime(2027, 3, 27, 19, 0, tzinfo=WINTER), datetime(2027, 3, 28, 3, 30, tzinfo=SOMMER),
                                    stempel_mitternacht=True), 60)

    def test_doppelte_stunde_ohne_falsche_ueberschneidung(self):
        # gebucht 01:00–01:30 (Sommerzeit), danach 02:40 MESZ bis 02:10 MEZ: keine Überschneidung, zusammen 30 + 30 = 60
        konfig.setzen({"regelzeit_an": False})
        stempel.start(self.db, "dst", datetime(2027, 10, 31, 1, 0, tzinfo=SOMMER))
        stempel.stop(self.db, datetime(2027, 10, 31, 1, 30, tzinfo=SOMMER))
        self.assertEqual(self.gehen(datetime(2027, 10, 31, 2, 40, tzinfo=SOMMER), datetime(2027, 10, 31, 2, 10, tzinfo=WINTER)), 30)
        self.assertEqual(next(t.dst for t in self.db.tage(2027) if t.datum == date(2027, 10, 31)), 60)

    def test_ueberschneidung_vor_der_umstellung_faellt_auf(self):
        # gebucht 01:00–01:45 MEZ; „Kommen“ um 04:00 MESZ mit Beginn 01:30 schneidet sie (auch wenn die Tagesrechnung in der Wanduhr des Endes zählt)
        konfig.setzen({"regelzeit_an": False})
        stempel.start(self.db, "dst", datetime(2027, 3, 28, 1, 0, tzinfo=WINTER))
        stempel.stop(self.db, datetime(2027, 3, 28, 1, 45, tzinfo=WINTER))
        with self.assertRaisesRegex(stempel.StempelFehler, "überschneidet"):
            stempel.start(self.db, "dst", datetime(2027, 3, 28, 4, 0, tzinfo=SOMMER), beginn="1:30")

    def test_rueckgaengig_mit_weltzeit_ohne_falsche_ueberschneidung(self):
        # Rückgängig prüft mit „jetzt“ in Weltzeit: an einem normalen Tag ist das keine Zeitumstellung. Gebucht 08:00–12:00, Uhr seit 12:30 MESZ,
        # jetzt 11:00 UTC = 13:00 MESZ: der Stand 08:00–12:00 schneidet die Uhr nicht
        tag = date(2027, 6, 1)
        stempel.start(self.db, "dst", datetime(2027, 6, 1, 12, 30, tzinfo=SOMMER))
        stempel.neben_der_uhr(self.db, tag, [(480, 720)], datetime(2027, 6, 1, 11, 0, tzinfo=timezone.utc))
        with self.assertRaises(stempel.StempelFehler):
            stempel.neben_der_uhr(self.db, tag, [(480, 760)], datetime(2027, 6, 1, 11, 0, tzinfo=timezone.utc))

    def test_nacht_ganz_in_der_kappzeit(self):
        self.assertEqual(self.gehen(datetime(2027, 3, 28, 1, 30, tzinfo=WINTER), datetime(2027, 3, 28, 3, 30, tzinfo=SOMMER)), 0)



class Wanduhr(datetime):
    """datetime, dessen now() die Wanduhr „wand“ ohne Versatz liefert (wie datetime.now am Rechner, fold in der doppelten Stunde)."""
    wand = datetime(2027, 1, 1)

    @classmethod
    def now(cls, tz=None):
        """Die eingestellte Wanduhr (mit tz: derselbe Zeitpunkt in tz)."""
        w = cls.wand
        return ortszeit(w).astimezone(tz) if tz else cls(w.year, w.month, w.day, w.hour, w.minute, w.second, fold=w.fold)


class ZeitumstellungUeberDieRoute(unittest.TestCase):
    """POST /api/stempel in den Nächten der Zeitumstellung: Die Route gibt der Stempeluhr die Ortszeit mit Versatz, damit die Dauer echte Minuten
    zählt (vorher Wanduhr: im Frühjahr eine Stunde zu viel, im Herbst „Ende vor dem Beginn“). Ohne Regelarbeitszeit, sonst wäre die Nacht Kappzeit."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank, schaltet die Regelarbeitszeit aus und räumt nach dem Test auf."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        konfig.setzen({"regelzeit_an": False})
        self.addCleanup(konfig.zuruecksetzen)
        for mod, name, wert in ((stempel, "_ortszeit", ortszeit), (stempel, "datetime", Wanduhr), (routen_zeiten, "datetime", Wanduhr),
                                (routen_bericht, "datetime", Wanduhr), (rueckgaengig, "datetime", Wanduhr)):
            p = unittest.mock.patch.object(mod, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def rufen(self, methode: str, pfad: str, wand: datetime, daten: dict = None) -> tuple:
        """Anfrage an den Testdienst zur Wanduhr „wand“; Rückgabe (Status, Antwort als JSON)."""
        Wanduhr.wand = wand
        req = urllib.request.Request(f"http://127.0.0.1:{self.httpd.server_address[1]}{pfad}", method=methode,
                                     data=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def stempeln(self, kommen: datetime, gehen: datetime) -> tuple:
        """Kommen zur Wanduhr kommen, Gehen zur Wanduhr gehen; Rückgabe (Status, Antwort) des Gehens."""
        self.assertEqual(self.rufen("POST", "/api/stempel", kommen, {"aktion": "start", "art": "dst"})[0], 200)
        return self.rufen("POST", "/api/stempel", gehen, {"aktion": "stop"})

    def test_fruehjahr_eine_stunde(self):
        # 01:30 MEZ bis 03:30 MESZ = 60 Minuten (die Wanduhr zeigt 2 Stunden)
        self.assertEqual(self.stempeln(datetime(2027, 3, 28, 1, 30), datetime(2027, 3, 28, 3, 30)), (200, unittest.mock.ANY))
        self.assertEqual(self.rufen("GET", "/api/stempel", datetime(2027, 3, 28, 4, 0))[1]["heute"]["dst"], "01:00")

    def test_herbst_doppelte_stunde(self):
        # 02:40 MESZ bis 02:10 MEZ (zweite 02:10) = 30 Minuten, kein Fehler
        s, r = self.stempeln(datetime(2027, 10, 31, 2, 40), datetime(2027, 10, 31, 2, 10, fold=1))
        self.assertEqual((s, r.get("gebucht_min")), (200, 30))

    def test_antwort_wie_bisher_in_wanduhr(self):
        # die Oberfläche bekommt Beginn und Zeitpunkte weiter ohne Versatz (Form wie bisher, tests/test_altstand); die Sekunden sind echte
        self.rufen("POST", "/api/stempel", datetime(2027, 3, 28, 1, 30), {"aktion": "start", "art": "dst"})
        r = self.rufen("GET", "/api/stempel", datetime(2027, 3, 28, 3, 30))[1]
        self.assertEqual((r["start"], r["start_text"], r["start_datum"], r["sekunden"]), ("2027-03-28T01:30:00", "01:30", "2027-03-28", 3600))

    def zustand(self, wand: datetime) -> tuple:
        """Stempeluhr (läuft, Beginn) und gebuchte Zeit des 31.10. bzw. 28.03.2027 zur Wanduhr wand."""
        st = self.rufen("GET", "/api/stempel", wand)[1]
        return st["laeuft"], st.get("start"), st["heute"]

    def kommen_rueckgaengig(self, kommen: datetime, danach: datetime):
        """Befund 144: Kommen mit Beginn 01:30 in der Umstellungsnacht, eine halbe Minute später Rückgängig: kein Fehler, Zustand wie vorher."""
        vorher = self.zustand(kommen)
        s, r = self.rufen("POST", "/api/stempel", kommen, {"aktion": "start", "art": "dst", "beginn": "01:30"})
        self.assertEqual((s, r.get("start_text")), (200, "01:30"))
        self.assertEqual(self.rufen("POST", "/api/rueckgaengig", danach, {"id": r["rueckgaengig"]["id"]}), (200, {"ok": True, "tage": 0}))
        self.assertEqual(self.zustand(danach), vorher)

    def gehen_rueckgaengig(self, kommen: datetime, gehen: datetime, danach: datetime):
        """Befund 144: Kommen 01:30, Gehen nach der Umstellung, Rückgängig: die Uhr läuft wieder ab 01:30, keine falsche Überschneidung, der Tag ist leer."""
        self.assertEqual(self.rufen("POST", "/api/stempel", kommen, {"aktion": "start", "art": "dst"})[0], 200)
        s, r = self.rufen("POST", "/api/stempel", gehen, {"aktion": "stop"})
        self.assertEqual(s, 200)
        self.assertEqual(self.rufen("POST", "/api/rueckgaengig", danach, {"id": r["rueckgaengig"]["id"]})[0], 200)
        laeuft, start, heute = self.zustand(danach)
        self.assertEqual((laeuft, start), (True, kommen.isoformat()))
        self.assertFalse(heute.get("dst"))

    def leeren_rueckgaengig(self, tag: str, block: tuple, kommen: datetime, leeren: datetime):
        """Befund 144 mit echter Prüfung (rueckgaengig._neben_der_uhr): Block vor 01:30 gebucht, Uhr seit 01:30, nach der Umstellung den Tag
        über die Route leeren und Rückgängig. Der Block schneidet die Uhr nicht: 200, Block wieder da, Uhr läuft weiter."""
        self.stempeln(*block)
        gebucht = self.zustand(kommen)[2]["dst"]
        self.assertTrue(gebucht)
        self.assertEqual(self.rufen("POST", "/api/stempel", kommen, {"aktion": "start", "art": "dst", "beginn": "01:30"})[0], 200)
        s, r = self.rufen("PUT", "/api/tag", leeren, {"datum": tag, "ho": "", "dst": ""})
        self.assertEqual(s, 200, r)
        self.assertEqual(self.rufen("POST", "/api/rueckgaengig", leeren + timedelta(seconds=30), {"id": r["rueckgaengig"]["id"]})[0], 200)
        laeuft, start, heute = self.zustand(leeren + timedelta(seconds=40))
        self.assertEqual((laeuft, start[11:16], heute["dst"]), (True, "01:30", gebucht))

    def test_herbst_leeren_rueckgaengig(self):
        self.leeren_rueckgaengig("2027-10-31", (datetime(2027, 10, 31, 0, 30), datetime(2027, 10, 31, 1, 0)),
                                 datetime(2027, 10, 31, 2, 10, fold=1), datetime(2027, 10, 31, 2, 20, fold=1))

    def test_fruehjahr_leeren_rueckgaengig(self):
        self.leeren_rueckgaengig("2027-03-28", (datetime(2027, 3, 28, 0, 30), datetime(2027, 3, 28, 1, 0)),
                                 datetime(2027, 3, 28, 3, 10), datetime(2027, 3, 28, 3, 20))

    def test_herbst_kommen_rueckgaengig(self):
        self.kommen_rueckgaengig(datetime(2027, 10, 31, 2, 10, fold=1), datetime(2027, 10, 31, 2, 10, 30, fold=1))

    def test_fruehjahr_kommen_rueckgaengig(self):
        self.kommen_rueckgaengig(datetime(2027, 3, 28, 3, 10), datetime(2027, 3, 28, 3, 10, 30))

    def test_herbst_gehen_rueckgaengig(self):
        self.gehen_rueckgaengig(datetime(2027, 10, 31, 1, 30), datetime(2027, 10, 31, 2, 10, fold=1), datetime(2027, 10, 31, 2, 10, 30, fold=1))

    def test_fruehjahr_gehen_rueckgaengig(self):
        self.gehen_rueckgaengig(datetime(2027, 3, 28, 1, 30), datetime(2027, 3, 28, 3, 30), datetime(2027, 3, 28, 3, 30, 30))

    def test_laufende_uhr_mit_versatz_in_anderen_routen(self):
        # Zu tun, Ampel und Stempeluhr lesen die mit Versatz gespeicherte Uhr ohne Fehler (vorher naiv minus mit Versatz)
        self.assertEqual(self.rufen("POST", "/api/stempel", datetime(2027, 3, 28, 1, 30), {"aktion": "start", "art": "dst"})[0], 200)
        for pfad in ("/api/stempel", "/api/zutun", "/api/quote/ampel", "/api/heute"):
            with self.subTest(pfad=pfad):
                self.assertEqual(self.rufen("GET", pfad, datetime(2027, 3, 28, 13, 0))[0], 200)


if __name__ == "__main__":
    unittest.main()
