# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche 25.12.2026, Rechenkern und Synchronisieren (unabhängig vom Bauteam geschrieben, nur gegen das Verhalten):
Abbruch mitten im Schreiben (Papierkorb, Tag leeren, Wiederherstellen), Einträge eines Tages bei einem Konflikt, drei Geräte mit falscher Uhr,
Teilzeitwechsel mitten in der Woche mit Feiertag und Dienstbefreiung, Jahreswechsel mit Kappung und Angespartem Urlaub, Uhr über Silvester
und über die Zeitumstellung, Summen der Exporte, Papierkorb-Route (JSON-Kopf, Origin, Grenzen, Fehler ohne Echo). Erwartungen von Hand gerechnet; nur Wegwerf-Datenbanken."""
import contextlib
import csv
import http.client
import json
import os
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from ausgabe import dokument, export
from daten import db as dbmodul
from daten import konfig, papierkorb, stempel, sync
from daten.db import Db
from kern import bericht, regeln, woche
from kern.regeln import Abschnitt
from kern.zeit import parse_hhmm
from routen import routen_zeiten as rz
from routen.eingabe import Fehler
from tests import test_sync_fuzz_dauer6 as fuzz  # als Modul: sonst liefen seine Testklassen hier doppelt
from tests.test_gegen_jahreswechsel_debug import MESZ, MEZ, Uhr
from tests.test_gegen_resturlaub import heute_ist
from tests.vorlage import frisch, server_starten, standard_db

TAG = date(2027, 3, 2)                                   # Dienstag ohne Feiertag
FOLGETAG = TAG + timedelta(days=1)
SCHRITTE_MAX = 40                                        # so viele Schreibschritte hat keine Aktion hier (Schutz vor einer endlosen Schleife)


def block(art: str, kommen: str, gehen: str) -> dict:
    """Ein Block des Bearbeiten-Formulars ohne Pause von Hand."""
    return {"art": art, "kommen": kommen, "gehen": gehen, "pause": ""}


ZWEI_BLOECKE = [block("ho", "08:00", "10:00"), block("dst", "11:00", "12:00")]
ZWEI_EINTRAEGE = [["ho", 480, 600, 0, 120], ["dst", 660, 720, 0, 60]]
ANDERE_BLOECKE = [block("dst", "08:00", "11:00"), block("ho", "11:30", "13:00")]
ANDERE_EINTRAEGE = [["dst", 480, 660, 0, 180], ["ho", 690, 780, 0, 90]]


def speichern(db, d: date, bloecke=None, **felder) -> dict:
    """Speichert den Tag d wie PUT /api/tag, mit Blöcken oder ohne Stunden."""
    zeiten = {"eintraege": bloecke} if bloecke else {"ho": "", "dst": ""}
    return rz.tag_mit_rueckgaengig(db, {"datum": d.isoformat(), "art": "", **zeiten, **felder})


def tag_am(db, d: date):
    """Der gespeicherte Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


def eintraege_am(db, d: date) -> list:
    """Die einzelnen Einträge des Tages d, wie die Seite Tag sie zeigt."""
    return stempel.eintraege(db, tag_am(db, d))


class Abgebrochen(BaseException):
    """Der Dienst endet mitten in einer Aktion. Kein Exception: Die App darf es nicht abfangen, ein beendeter Dienst fängt auch nichts ab."""


@contextlib.contextmanager
def ende_nach_schreiben(nummer: int):
    """Beendet die Aktion direkt nach dem nummer-ten abgeschlossenen Schreiben (Transaktion mit Änderung oder Kopie der Datei). Was SQLite bis
    dahin gespeichert hat, bleibt in der Datei, wie wenn das Betriebssystem die App an dieser Stelle beendet."""
    gezaehlt = 0
    verlassen, kopieren = dbmodul._Ctx.__exit__, Db._kopieren

    def zaehlen():
        """Zählt ein Schreiben und bricht beim gesuchten ab."""
        nonlocal gezaehlt
        gezaehlt += 1
        if gezaehlt == nummer:
            raise Abgebrochen

    def mit_ende(ctx, typ, wert, tb):
        """Wie _Ctx.__exit__, zählt danach eine gelungene Transaktion mit Änderung."""
        geaendert = typ is None and ctx.con.total_changes > 0
        ergebnis = verlassen(ctx, typ, wert, tb)
        if geaendert:
            zaehlen()
        return ergebnis

    def kopie_mit_ende(db, von, nach):
        """Wie Db._kopieren, zählt danach die Kopie."""
        kopieren(db, von, nach)
        zaehlen()

    with mock.patch.object(dbmodul._Ctx, "__exit__", mit_ende), mock.patch.object(Db, "_kopieren", kopie_mit_ende):
        yield


def an_jeder_stelle(test, vorbereiten, aktion, pruefen) -> None:
    """Führt die Aktion je Schreibschritt einmal mit Abbruch genau danach aus (jedes Mal frisch vorbereitet) und ruft pruefen(stand) auf;
    endet, wenn die Aktion ohne Abbruch durchläuft."""
    for nummer in range(1, SCHRITTE_MAX):
        stand = vorbereiten()
        abgebrochen = False
        with ende_nach_schreiben(nummer):
            try:
                aktion(stand)
            except Abgebrochen:
                abgebrochen = True
        with test.subTest(abbruch_nach_schreiben=nummer if abgebrochen else "keiner"):
            pruefen(stand)
        if not abgebrochen:
            test.assertGreater(nummer, 1, "Die Aktion hat nichts geschrieben: Der Test prüft nichts")
            return
    test.fail("Die Aktion endet nicht")


class AbbruchImPapierkorb(unittest.TestCase):
    """Endet die App mitten in Leeren oder Wiederherstellen, geht kein Eintrag verloren (das Rückgängig der Leiste ist dann weg)."""

    def setUp(self):
        """Setzt die Regeln vor und nach dem Test auf die Voreinstellung."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def gefuellt(self) -> Db:
        """Datenbank mit einem Tag aus zwei Einträgen."""
        db = frisch()
        speichern(db, TAG, ZWEI_BLOECKE)
        return db

    def geleert(self) -> Db:
        """Wie gefuellt, der Tag liegt danach im Papierkorb."""
        db = self.gefuellt()
        speichern(db, TAG)
        return db

    def nichts_verloren(self, db: Db) -> None:
        """Nach dem Neustart stehen beide Einträge am Tag, oder der Papierkorb gibt sie her."""
        neu = Db(db.pfad)
        if tag_am(neu, TAG) is None:
            liste = papierkorb.liste(neu)
            self.assertEqual([z["datum"] for z in liste], [TAG.isoformat()], "Tag weg und nicht im Papierkorb")
            rz.aus_papierkorb(neu, liste[0]["id"])
        self.assertEqual(eintraege_am(neu, TAG), ZWEI_EINTRAEGE)

    def test_wiederherstellen_aus_dem_papierkorb(self):
        an_jeder_stelle(self, self.geleert, lambda db: rz.aus_papierkorb(db, papierkorb.liste(db)[0]["id"]), self.nichts_verloren)

    def test_tag_leeren(self):
        an_jeder_stelle(self, self.gefuellt, lambda db: speichern(db, TAG), self.nichts_verloren)


class Geraete(fuzz.Zwei):
    """Grundlage: Geräte a und b (fuzz.Zwei) mit gemeinsamem Ziel und eigener Uhr."""

    def spaeter(self, minuten: int = 5) -> None:
        """Stellt alle Uhren weiter, jede behält ihren Versatz."""
        self.jetzt = {n: t + timedelta(minutes=minuten) for n, t in self.jetzt.items()}

    def alle_runden(self) -> None:
        """Jedes Gerät synchronisiert dreimal: genug, damit jede Änderung überall ankommt."""
        for _ in range(3):
            for n in self.db:
                self.lauf(n)


class EintraegeBeimKonflikt(Geraete):
    """Ein Konflikt am Tag betrifft auch dessen Einträge: Ändert ein Gerät nur die Tageszeile (hier das Attest der Krankphase) und das andere die
    Einträge, darf das Synchronisieren die eigenen Einträge nicht vor der Entscheidung austauschen."""

    def vorbereiten(self, aenderung_b) -> None:
        """Beide kennen den Kranktag mit zwei Einträgen; a trägt am Folgetag das Attest nach (gilt für die Phase), b ändert den Tag."""
        speichern(self.a, TAG, ZWEI_BLOECKE, art="krank")
        self.runde()
        self.assertEqual(eintraege_am(self.b, TAG), ZWEI_EINTRAEGE)
        self.spaeter()
        speichern(self.a, FOLGETAG, art=regeln.KRANK_ATTEST, attest=FOLGETAG.isoformat())
        self.assertEqual(tag_am(self.a, TAG).attest, FOLGETAG.isoformat())
        aenderung_b()
        for n in "bab":
            self.lauf(n)
        self.assertIn(("tag", TAG.isoformat()), self.a.konflikte())
        self.assertIn(("tag", TAG.isoformat()), self.b.konflikte())

    def aendern_b(self) -> None:
        """Gerät b korrigiert die Einträge des Kranktags."""
        speichern(self.b, TAG, ANDERE_BLOECKE, art="krank")

    def loeschen_b(self) -> None:
        """Gerät b leert den Kranktag."""
        speichern(self.b, TAG)

    def beide_zeigen(self, erwartet: list) -> None:
        """Nach dem Austausch zeigen beide Geräte genau diese Einträge, ohne offenen Konflikt."""
        self.alle_runden()
        for n, db in self.db.items():
            with self.subTest(geraet=n):
                self.assertEqual(eintraege_am(db, TAG), erwartet)
                self.assertFalse(db.konflikte())

    def test_offener_konflikt_laesst_eigene_eintraege_stehen(self):
        self.vorbereiten(self.aendern_b)
        self.assertEqual(eintraege_am(self.a, TAG), ZWEI_EINTRAEGE)
        self.assertEqual(eintraege_am(self.b, TAG), ANDERE_EINTRAEGE)

    def test_dieses_geraet_behaelt_seine_eintraege(self):
        self.vorbereiten(self.aendern_b)
        sync.alle_entscheiden(self.a, sync.HIER)
        self.beide_zeigen(ZWEI_EINTRAEGE)

    def test_anderes_geraet_bringt_seine_eintraege_mit(self):
        """b wählt den Tag von a: Er kommt mit den Einträgen von a, nicht mit den eigenen."""
        self.vorbereiten(self.aendern_b)
        sync.alle_entscheiden(self.b, sync.DORT)
        self.beide_zeigen(ZWEI_EINTRAEGE)

    def test_eintraege_von_b_gewinnen(self):
        self.vorbereiten(self.aendern_b)
        sync.alle_entscheiden(self.a, sync.DORT)
        self.beide_zeigen(ANDERE_EINTRAEGE)

    def test_geloescht_gegen_attest_behalten(self):
        """b hat den Tag geleert, a behält ihn: samt Einträgen."""
        self.vorbereiten(self.loeschen_b)
        sync.alle_entscheiden(self.a, sync.HIER)
        self.beide_zeigen(ZWEI_EINTRAEGE)

    def test_geloescht_gegen_attest_loeschen(self):
        self.vorbereiten(self.loeschen_b)
        sync.alle_entscheiden(self.a, sync.DORT)
        self.beide_zeigen([])
        self.assertIsNone(tag_am(self.b, TAG))


class AbbruchBeimWiederherstellen(Geraete):
    """Endet die App mitten im Einspielen einer alten Sicherung, geht eine spätere Eingabe beim Synchronisieren nicht still verloren."""

    def vorbereiten(self) -> str:
        """Gerät a sichert, ändert den Tag danach mehrmals (b kennt also höhere Zähler von a). Rückgabe: Pfad der alten Sicherung."""
        self.tearDown()
        self.setUp()
        speichern(self.a, TAG, ZWEI_BLOECKE, notiz="alt")
        quelle = os.path.join(self.t.name, "alt.db")
        with open(quelle, "wb") as f:
            f.write(self.a.sicherung_bytes())
        for n in range(3):
            self.spaeter()
            speichern(self.a, TAG, ZWEI_BLOECKE, notiz=f"Stand {n}")
        self.runde()
        return quelle

    def neue_eingabe_kommt_an(self, _quelle: str) -> None:
        """Nach dem Neustart gibt a den Tag neu ein: b übernimmt ihn oder meldet einen Konflikt, nie bleiben beide still verschieden."""
        self.a = self.db["a"] = Db(self.a.pfad, self.a.geraet)
        self.a.uhr = lambda: self.jetzt["a"].astimezone(timezone.utc)
        self.spaeter(60)
        speichern(self.a, TAG, ZWEI_BLOECKE, notiz="neu")
        self.alle_runden()
        if not (self.a.konflikte() or self.b.konflikte()):
            self.assertEqual([tag_am(db, TAG).notiz for db in (self.a, self.b)], ["neu", "neu"])

    def test_eingabe_nach_dem_abbruch(self):
        an_jeder_stelle(self, self.vorbereiten, lambda q: self.a.wiederherstellen(q, os.path.join(self.t.name, "davor"), neuester_stand=True),
                        self.neue_eingabe_kommt_an)


class DreiGeraeteFalscheUhr(Geraete):
    """Drei Geräte ändern denselben Tag gleichzeitig: a richtig, b geht einen Tag vor und löscht, c geht zwei Tage nach."""

    def setUp(self):
        """Legt Gerät c dazu und verstellt die Uhren von b und c."""
        super().setUp()
        self.o["c"] = os.path.join(self.t.name, "c")
        self.jetzt = {"a": fuzz.T0, "b": fuzz.T0 + timedelta(days=1), "c": fuzz.T0 - timedelta(days=2)}
        self.db["c"] = self.neu("c")

    def offene(self) -> list:
        """Geräte mit offenem Konflikt, in fester Reihenfolge."""
        return [n for n in self.db if self.db[n].konflikte()]

    def entscheiden(self, wahl_a: str) -> None:
        """a entscheidet mit wahl_a, b und c übernehmen danach jeweils den anderen Stand. Jedes Gerät merkt sich nur einen fremden Stand je Tag,
        darum kann nach a noch ein Konflikt auf b oder c offen sein."""
        for _ in range(len(self.db) * 2):
            if not self.offene():
                return
            n = self.offene()[0]
            sync.alle_entscheiden(self.db[n], wahl_a if n == "a" else sync.DORT)
            self.alle_runden()

    def test_nach_den_entscheidungen_sind_alle_drei_gleich(self):
        """Keine der drei Änderungen geht wegen der falschen Uhr still verloren; nach den Entscheidungen gilt überall derselbe Stand."""
        for wahl in (sync.HIER, sync.DORT):
            with self.subTest(wahl=wahl):
                self.tearDown()
                self.setUp()
                speichern(self.a, TAG, ZWEI_BLOECKE, notiz="gemeinsam")
                self.alle_runden()
                self.spaeter()
                speichern(self.a, TAG, ZWEI_BLOECKE, notiz="von a")
                speichern(self.b, TAG)
                speichern(self.db["c"], TAG, ANDERE_BLOECKE, notiz="von c")
                self.alle_runden()
                self.assertEqual(self.offene(), ["a", "b", "c"])
                self.assertEqual([t and t.notiz for t in (tag_am(db, TAG) for db in self.db.values())], ["von a", None, "von c"],
                                 "Bis zur Entscheidung behält jedes Gerät seinen Stand")
                self.entscheiden(wahl)
                self.assertEqual(self.offene(), [])
                staende = [(tag_am(db, TAG), eintraege_am(db, TAG)) for db in self.db.values()]
                self.assertEqual(staende[1:], staende[:1] * 2)
                tag, eintraege = staende[0]                # welcher Stand gewinnt, hängt an der Reihenfolge der zufälligen Gerätekennungen
                self.assertIn((tag and tag.notiz, eintraege), [("von a", ZWEI_EINTRAEGE), (None, []), ("von c", ANDERE_EINTRAEGE)])


class RegelnZusammen(unittest.TestCase):
    """Mehrere Zählregeln in einem Zeitraum; Woche, Monat, Jahr und Konto nennen dieselben Zahlen."""

    def test_teilzeitwechsel_feiertag_und_dienstbefreiung_in_einer_woche(self):
        """KW 18/2027: Mo und Di 40 Std. (je 480), ab Mi 05.05. Teilzeit 20 Std. Mo–Do (je 300), Do 06.05. Himmelfahrt, Fr teilzeitfrei."""
        db = standard_db(self)
        db.abschnitt_speichern(Abschnitt(date(2027, 5, 5), date(2027, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do"))
        db.tag_setzen(date(2027, 5, 3), 480, 0, "", "")
        db.tag_setzen(date(2027, 5, 4), 0, 480, "", "")
        db.tag_setzen(date(2027, 5, 5), 240, 0, "", "", befreit=120)   # höchstens 300 − 240 = 60 zählen
        db.tag_setzen(date(2027, 5, 6), 120, 0, "", "", befreit=60)    # Feiertag: Arbeit ins Freizeitkonto, Befreiung zählt nicht
        db.tag_setzen(date(2027, 5, 7), 60, 0, "", "", befreit=60)     # kein Soll, aber kein freier Tag: +60 Gleitzeit, Befreiung zählt nicht
        with heute_ist(date(2027, 5, 9)):
            w, m, j = bericht.woche(db, 2027, 18), bericht.monat(db, 2027, 5)["summe"], bericht.jahr(db, 2027)["gesamt"]
            self.assertEqual([z["soll_min"] for z in w["tage"]], [480, 480, 300, 0, 0, 0, 0])
            self.assertEqual([z["befreit_min"] for z in w["tage"]], [0, 0, 60, 0, 0, 0, 0])
            self.assertEqual((w["saldo_min"], w["konto_min"], woche.konto(db, date(2027, 5, 9))), (60, 60, 60))
            self.assertEqual(woche.freizeit_konto(db, date(2027, 5, 9)), 120)
            for s in (m, j):
                self.assertEqual((s["ho_min"], s["dst_min"], s["befreit_min"], s["ist_soll_min"]), (900, 480, 60, 1440))
                self.assertEqual(s["quote"], 900 / 1380)              # ohne die 60 Minuten Dienstbefreiung

    def test_kappung_an_silvester(self):
        """28. bis 30.12.2026 je 13:00 bei Soll 8:00: +900. Kappung am 31.12. auf 600, das neue Jahr beginnt mit 600."""
        db = standard_db(self)
        konfig.setzen({"gleitzeit_kappung": "an", "kappung_stichtag": "12-31", "kappung_grenze_min": 600, "kappung_ab_jahr": 2026})
        for n in (28, 29, 30):
            db.tag_setzen(date(2026, 12, n), 0, 780, "", "")
        db.tag_setzen(date(2027, 1, 4), 0, 480, "", "")
        with heute_ist(date(2027, 1, 4)):
            self.assertEqual([woche.konto(db, d) for d in (date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 4))],
                             [900, 600, 600, 600])
            self.assertEqual([k["verfallen_min"] for k in woche.kappungen(db, date(2027, 1, 4))], [300])
            self.assertEqual(bericht.woche(db, 2026, 53)["konto_min"], 600)

    def test_angesparter_urlaub_ueber_den_jahreswechsel(self):
        """2026: 30 − 5 = 25 Rest. Bis zur Frist 30.06.2027 3 Tage genommen: 22 offen, 15 angespart (Höchstwert), 7 verfallen.
        Buchbar ab 01.07.2027 bis 31.12.2029, auch am Schalttag 2028."""
        db = standard_db(self)
        konfig.setzen({"dienstverhaeltnis": "beamte_by"})
        for d in [date(2026, 11, n) for n in range(2, 7)] + [date(2027, 2, n) for n in (1, 2, 3)]:
            speichern(db, d, art="urlaub")
        with heute_ist(date(2027, 7, 1)):
            u = bericht.urlaub_stand(db, 2027)
            self.assertEqual((u["uebertrag"], u["frist_offen"], u["frist_angespart"], u["frist_verfallen"], u["rest"]), (25, 22, 15, 7, 30))
            self.assertEqual(u["verlauf"][-1]["rest_nach"], u["rest"])
            with self.assertRaises(Fehler):
                speichern(db, date(2027, 6, 30), art="angespart")
            for d in (date(2027, 7, 1), date(2028, 2, 29), date(2029, 12, 28)):
                self.assertEqual(speichern(db, d, art="angespart")["konto"], 2026)
            self.assertEqual(bericht.angespart_genommen(db), {2026: 3})
            self.assertNotIn(2026, {k["herkunft"] for k in bericht.urlaub_stand(db, 2030)["konten"] if k["nutzbar"]})


class UhrUeberSilvester(unittest.TestCase):
    """Die laufende Uhr über den Jahreswechsel bucht auf den Tag des Beginns, also ins alte Jahr."""

    def buchen(self, ende: datetime, **werte) -> Db:
        """Kommen Fr 31.12.2027 22:00, Gehen zur Zeit ende, Uhr über Mitternacht erlaubt."""
        db = standard_db(self)
        konfig.setzen({"stempel_mitternacht": True, **werte})
        stempel.start(db, "dst", datetime(2027, 12, 31, 22, 0))
        stempel.stop(db, ende)
        self.assertIsNone(db.stempel_lesen())
        return db

    def test_zeit_zaehlt_im_alten_jahr(self):
        db = self.buchen(datetime(2028, 1, 1, 1, 0), regelzeit_an=False)
        self.assertEqual([[(t.datum, t.dst) for t in db.tage(j)] for j in (2027, 2028)], [[(date(2027, 12, 31), 180)], []])
        self.assertEqual([bericht.jahr_summe(db, j)["dst_min"] for j in (2027, 2028)], [180, 0])

    def test_ganz_in_der_kappzeit(self):
        """Mit Regelarbeitszeit bis 20:00 zählt nichts, der Tag behält aber Kommen und Gehen."""
        t = tag_am(self.buchen(datetime(2028, 1, 1, 1, 0)), date(2027, 12, 31))
        self.assertEqual((t.dst, t.kommen, t.gehen), (0, 22 * 60, 25 * 60))

    def test_null_minuten_hinterlassen_keinen_tag(self):
        self.assertEqual(self.buchen(datetime(2027, 12, 31, 22, 0, 59)).tage_alle(), [])


class UhrUeberDieZeitumstellung(Uhr):
    """Was die laufende Uhr live zeigt, bucht „Gehen“ in derselben Minute: echte Minuten in beiden Umstellungsnächten, mit und ohne Pflichtpause."""

    def live(self, jetzt: datetime) -> int:
        """Zuwachs des Tagesist zur Zeit jetzt, aus den Stücken der Antwort abgelesen wie in der Oberfläche."""
        s = stempel.status(self.db, jetzt)
        minute = s["sekunden"] // 60
        von, wert, steigung = next(x for x in reversed(s["live"]) if x[0] <= minute)
        return wert + steigung * (minute - von)

    def test_live_gleich_gebucht(self):
        konfig.setzen({"regelzeit_an": False})
        herbst, fruehjahr = datetime(2027, 10, 31, tzinfo=MESZ), datetime(2027, 3, 28, tzinfo=MEZ)
        for beginn, ende, minuten in (
                (herbst.replace(hour=1), datetime(2027, 10, 31, 2, 30, tzinfo=MESZ), 90),    # erster Durchlauf der doppelten Stunde
                (herbst.replace(hour=1), datetime(2027, 10, 31, 2, 30, tzinfo=MEZ), 150),    # zweiter Durchlauf
                (herbst, datetime(2027, 10, 31, 6, 0, tzinfo=MEZ), 390),                     # 7 echte Stunden − 30 Pflichtpause
                (fruehjahr.replace(hour=1), datetime(2027, 3, 28, 4, 0, tzinfo=MESZ), 120),  # die Stunde ab 02:00 fehlt
                (fruehjahr, datetime(2027, 3, 28, 7, 0, tzinfo=MESZ), 360)):                 # genau 6 echte Stunden: keine Pflichtpause
            with self.subTest(beginn=beginn, ende=ende):
                speichern(self.db, beginn.date())   # der Eintrag der Runde davor
                stempel.start(self.db, "ho", beginn)
                self.assertEqual(self.live(ende), minuten)
                self.assertEqual(stempel.stop(self.db, ende)["gebucht_min"], minuten)
                self.assertEqual(tag_am(self.db, beginn.date()).ho, minuten)


class SummenDerExporte(Uhr):
    """Alle Exporte nennen dieselben Summen wie Monat und Jahr, auch mit mehreren Einträgen am Tag, Urlaub und der Uhr über die Zeitumstellung."""

    HO, BUERO = 120 + 270, 60 + 480                       # Mo zwei Einträge, Di 8:30 − 0:30 Pflichtpause, So 01:00 MESZ bis 04:30 MEZ = 4:30

    def setUp(self):
        """Füllt den Oktober 2027 ohne Regelarbeitszeit (sonst wäre die Nacht Kappzeit)."""
        super().setUp()
        konfig.setzen({"regelzeit_an": False})
        speichern(self.db, date(2027, 10, 4), ZWEI_BLOECKE)
        speichern(self.db, date(2027, 10, 5), [block("dst", "08:00", "16:30")])
        speichern(self.db, date(2027, 10, 7), art="urlaub")
        stempel.start(self.db, "ho", datetime(2027, 10, 31, 1, 0, tzinfo=MESZ))
        stempel.stop(self.db, datetime(2027, 10, 31, 4, 30, tzinfo=MEZ))

    def spalten(self, daten: bytes, *namen: str) -> list:
        """Zeilen einer CSV, nur die Spalten namen."""
        return [[z[n] for n in namen] for z in csv.DictReader(daten.decode("utf-8-sig").splitlines(), delimiter=";")]

    def summen(self, zeilen: list) -> list:
        """Summe je Spalte in Minuten; Zeiten als hh:mm, leer zählt 0."""
        return [sum(parse_hhmm(w) or 0 for w in spalte) for spalte in zip(*zeilen)]

    def test_monat_und_jahr(self):
        for s in (bericht.monat(self.db, 2027, 10)["summe"], bericht.jahr(self.db, 2027)["gesamt"]):
            self.assertEqual((s["ho_min"], s["dst_min"], s["urlaub"]), (self.HO, self.BUERO, 1))

    def test_csv(self):
        m = stempel.mit_eintraegen(self.db, bericht.monat(self.db, 2027, 10), "hhmm")
        monat = export.tage_csv_monat(export.monat_zeilen(m, dokument.hinweise_monat(m)))
        alle = export.tage_csv(export.alle_tage(self.db))
        self.assertEqual(self.summen(self.spalten(monat, "ho", "buero")), [self.HO, self.BUERO])
        self.assertEqual(self.summen(self.spalten(alle, "ho", "buero")), [self.HO, self.BUERO])
        self.assertEqual([sum(map(int, s)) for s in zip(*self.spalten(alle, "ho_minuten", "buero_minuten"))], [self.HO, self.BUERO])

    def test_monatsbericht_und_jahresrueckblick(self):
        """Blöcke für PDF und Excel: Kennzahlen, Tageszeilen und die Summe der Monate."""
        ist = self.HO + self.BUERO
        monat, jahr = dokument.monat_dokument(self.db, 2027, 10), dokument.jahr_dokument(self.db, 2027, heute=date(2027, 11, 1))
        for kennzahlen in (dict(monat[2][2]), dict(jahr[2][2])):
            self.assertEqual([parse_hhmm(kennzahlen[k]) for k in ("HO-Stunden", "Büro-Stunden", "Ist-Zeit")], [self.HO, self.BUERO, ist])
        self.assertEqual(self.summen([z[1:4] for z in monat[3][2]]), [self.HO, self.BUERO, ist])
        *monate, summe = [z[1:4] for z in jahr[3][2]]
        self.assertEqual(self.summen(monate), [ist, self.HO, self.BUERO])
        self.assertEqual(self.summen([summe]), [ist, self.HO, self.BUERO])

    def test_monatsnachweis(self):
        n = dokument.nachweis_daten(self.db, 2027, 10)
        ist = self.HO + self.BUERO
        self.assertEqual((parse_hhmm(n["summe"]["stunden"]), n["summe"]["urlaub"]), (ist, 1))
        self.assertEqual(self.summen([[t["stunden"]] for t in n["tage"]]), [ist])
        self.assertEqual(self.summen([[b["stunden"]] for t in n["tage"] for b in t["bloecke"]]), [180])   # nur der Montag hat mehrere Einträge


class PapierkorbRoute(unittest.TestCase):
    """POST /api/papierkorb/wiederherstellen: nur mit JSON-Kopf und von der eigenen Seite, Grenzen der Nummer, Fehler ohne Echo."""

    PFAD = "/api/papierkorb/wiederherstellen"

    def setUp(self):
        """Startet einen Dienst mit einem geleerten Tag im Papierkorb."""
        server_starten(self)
        self.addCleanup(konfig.zuruecksetzen)
        speichern(self.db, TAG, ZWEI_BLOECKE)
        speichern(self.db, TAG)
        self.nr = papierkorb.liste(self.db)[0]["id"]

    def senden(self, nr, **koepfe) -> tuple:
        """Schickt die Nummer; koepfe ergänzen oder ersetzen den JSON-Kopf. Rückgabe: (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(c.close)
        c.request("POST", self.PFAD, json.dumps({"id": nr}), {"Content-Type": "application/json", **koepfe})
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")

    def test_ohne_json_kopf_und_von_fremder_seite_abgelehnt(self):
        for koepfe in ({"Content-Type": "text/plain"}, {"Origin": "https://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(koepfe=koepfe):
                self.assertIn(self.senden(self.nr, **koepfe)[0], (400, 403, 415))
                self.assertIsNone(tag_am(self.db, TAG))
                self.assertEqual(len(papierkorb.liste(self.db)), 1)

    def test_ungueltige_nummern_ohne_echo(self):
        for nr in (0, -1, 2 ** 63, 1.5, True, None, "<b>echo</b>", [1]):
            with self.subTest(nr=nr):
                status, text = self.senden(nr)
                self.assertEqual(status, 400)
                self.assertNotIn("echo", text)
                self.assertNotIn("Traceback", text)
        self.assertEqual(self.senden(self.nr + 1)[0], 404)

    def test_eigene_seite_holt_den_tag_samt_eintraegen_einmal(self):
        self.assertEqual(self.senden(self.nr)[0], 200)
        self.assertEqual(eintraege_am(self.db, TAG), ZWEI_EINTRAEGE)
        self.assertEqual(self.senden(self.nr)[0], 404)


if __name__ == "__main__":
    unittest.main()
