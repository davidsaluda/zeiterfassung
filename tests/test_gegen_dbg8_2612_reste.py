# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche 26.12.2026, Durchgang 8, Reste (unabhängig vom Bauteam geschrieben, nur gegen das Verhalten): Der Urlaubsanspruch
eines Jahres folgt der Regel „Urlaubstage pro Jahr“, solange ihn die Person nicht selbst einträgt, auch nach eigenem freien Tag, Übertrag,
Sicherung und Synchronisieren (auch mit einer älteren Fassung); dazu zwei Tests, die unter Last wackelten, mit der erzwungenen Ursache.
Erwartungen von Hand gerechnet, nur Wegwerf-Datenbanken."""
import http.client
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
import test_ui_abwesenheit  # noqa: E402
from daten import konfig, sicherung, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from kern import bericht  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from routen.routen_urlaub import urlaub_speichern  # noqa: E402
from tests import test_gegen_dbg_2512_kern as g1  # noqa: E402  (als Module: sonst liefen ihre Testklassen hier doppelt)
from tests import test_sicherheit_sync_dienst  # noqa: E402
from tests.test_gegen_resturlaub import heute_ist  # noqa: E402
from tests.vorlage import server_starten, standard_db  # noqa: E402
try:
    from tests import test_release
except ImportError:                                        # Weitergabe-Kopie: release.py und sein Test liegen nur im Quellprojekt
    test_release = None

JAHR, SCHALTJAHR = 2027, 2028
FREI, SCHALTTAG = "2027-05-07", "2028-02-29"              # Freitag nach Himmelfahrt und der Schalttag, beide Arbeitstage
AB_WERK, NEU, EIGEN = 30, 28, 25                          # Regel ab Werk, geänderte Regel, von der Person eingetragener Anspruch
STARTWERTE = {"ab": "2027-03-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}
JAHR_FELDER_ALT = {"anspruch", "eigene_frei", "uebertrag"}  # genau diese Felder nimmt eine ältere Fassung beim Synchronisieren an


def regel(db, tage: float, modus: str = "rueckwirkend", ab: str = None) -> None:
    """Ändert und speichert die Regel „Urlaubstage pro Jahr“ wie die Einstellungen."""
    konfig.aendern_und_speichern(db, lambda: konfig.aendern({"urlaub_tage": tage}, modus, ab))


def anspruch(db, jahr: int = JAHR) -> float:
    """Der geltende Erholungsurlaub des Jahres, wie ihn die Seite Urlaub zeigt (ungekürzt)."""
    return bericht.urlaub_stand(db, jahr)["erholung"]


def freier_tag(db, *tage: str, jahr: int = JAHR) -> None:
    """Speichert die Liste der eigenen freien Tage, ohne einen Anspruch einzutragen."""
    urlaub_speichern(db, {"jahr": jahr, "eigene_frei": list(tage)})


def eintragen(db, wert: float, jahr: int = JAHR) -> None:
    """Die Person trägt den Anspruch des Jahres selbst ein."""
    urlaub_speichern(db, {"jahr": jahr, "anspruch": wert})


def alte_zeile(db, wert: float, frei: str = "[]", uebertrag: float = None) -> None:
    """Schreibt das Jahr so, wie es eine Fassung vor dieser Änderung gespeichert hat: nur die Zeile und ihr Vermerk im Protokoll."""
    with db._c() as c:
        c.execute("INSERT OR REPLACE INTO jahr (jahr,anspruch,eigene_frei,uebertrag) VALUES (?,?,?,?)", (JAHR, wert, frei, uebertrag))
        db._stempeln(c, "jahr", str(JAHR), True)
    db._geaendert()


class AnspruchFolgtDerRegel(unittest.TestCase):
    """Ohne eigene Eingabe gilt immer die Regel, egal was sonst am Jahr gespeichert wird."""

    def setUp(self):
        """Leere Datenbank, Regel 30 Tage."""
        self.db = standard_db(self)

    def test_nach_eigenem_freien_tag(self):
        for jahr, tag in ((JAHR, FREI), (SCHALTJAHR, SCHALTTAG)):
            with self.subTest(jahr=jahr):
                regel(self.db, AB_WERK)
                freier_tag(self.db, tag, jahr=jahr)
                self.assertEqual(anspruch(self.db, jahr), AB_WERK)
                regel(self.db, NEU)
                self.assertEqual(anspruch(self.db, jahr), NEU)
                self.assertEqual(self.db.jahr_einstellung(jahr)["eigene_frei"], [date.fromisoformat(tag)])

    def test_nach_wieder_geloeschtem_freien_tag(self):
        freier_tag(self.db, FREI)
        freier_tag(self.db)
        regel(self.db, NEU)
        self.assertEqual(anspruch(self.db), NEU)

    def test_freier_tag_nach_der_regelaenderung_schreibt_nichts_fest(self):
        """Wechselfolge Regel, freier Tag, Regel: Es gilt immer die letzte, auch bei 0 Tagen und wieder zurück."""
        for tage in (NEU, 0, AB_WERK, 35):
            with self.subTest(regel=tage):
                regel(self.db, tage)
                self.assertEqual(anspruch(self.db), tage)
                freier_tag(self.db, FREI)
                self.assertEqual(anspruch(self.db), tage)

    def test_nach_uebertrag_aus_den_startwerten(self):
        self.db.startwerte_setzen(STARTWERTE, uebertrag=(JAHR, 4))
        regel(self.db, NEU)
        self.assertEqual((anspruch(self.db), self.db.jahr_einstellung(JAHR)["uebertrag"]), (NEU, 4))

    def test_nach_uebertrag_von_hand_und_wieder_automatisch(self):
        for wert in (4, 0, None):
            with self.subTest(uebertrag=wert):
                regel(self.db, AB_WERK)
                urlaub_speichern(self.db, {"jahr": JAHR, "uebertrag": wert})
                regel(self.db, NEU)
                self.assertEqual((anspruch(self.db), self.db.jahr_einstellung(JAHR)["uebertrag"]), (NEU, wert))

    def test_freier_tag_und_uebertrag_in_jeder_reihenfolge(self):
        schritte = (lambda: freier_tag(self.db, FREI), lambda: self.db.uebertrag_setzen(JAHR, 4))
        for reihe in (schritte, schritte[::-1]):
            self.setUp()
            for schritt in reihe:
                schritt()
            regel(self.db, NEU)
            e = self.db.jahr_einstellung(JAHR)
            self.assertEqual((e["anspruch"], e["eigene_frei"], e["uebertrag"]), (NEU, [date.fromisoformat(FREI)], 4))

    def test_neue_regel_ab_dem_jahreswechsel(self):
        """Regel 28 erst ab 01.01.2028: 2027 bleibt bei 30, 2028 hat 28, obwohl in beiden Jahren ein freier Tag gespeichert ist."""
        freier_tag(self.db, FREI)
        freier_tag(self.db, SCHALTTAG, jahr=SCHALTJAHR)
        regel(self.db, NEU, "ab_datum", "2028-01-01")
        with heute_ist(date(2027, 12, 31)):
            self.assertEqual((anspruch(self.db), anspruch(self.db, SCHALTJAHR)), (AB_WERK, NEU))
        with heute_ist(date(2028, 1, 1)):
            self.assertEqual((anspruch(self.db), anspruch(self.db, SCHALTJAHR)), (AB_WERK, NEU))

    def test_elternzeit_kuerzt_die_neue_regel(self):
        """Sechs volle Monate Elternzeit: 24 Tage laut Regel, gekürzt um 6/12 auf 12."""
        konfig.aendern({"elternzeit_kuerzen": True}, "rueckwirkend")
        self.db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 6, 30), 0, "elternzeit"))
        freier_tag(self.db, "2027-08-06")
        regel(self.db, 24)
        stand = bericht.urlaub_stand(self.db, JAHR)
        self.assertEqual((stand["erholung"], stand["anspruch"]), (24, 12))

    def test_uebertrag_ins_naechste_jahr_folgt(self):
        """Drei Urlaubstage 2027 genommen: 2028 kommen 28 − 3 = 25 Tage an, nicht 27."""
        freier_tag(self.db, FREI)
        for t in range(3):
            self.db.tag_setzen(date(2027, 6, 7) + timedelta(days=t), 0, 0, "urlaub", "")   # Mo bis Mi ohne Feiertag
        with heute_ist(date(2028, 1, 10)):
            self.assertEqual(bericht.urlaub_stand(self.db, SCHALTJAHR)["uebertrag"], 27)
            regel(self.db, NEU)
            self.assertEqual(bericht.urlaub_stand(self.db, SCHALTJAHR)["uebertrag"], 25)

    def test_nach_neustart(self):
        freier_tag(self.db, FREI)
        regel(self.db, NEU)
        self.assertEqual(anspruch(Db(self.db.pfad)), NEU)


class KarteFeiertage(unittest.TestCase):
    """Die Oberfläche trägt beim Speichern eines freien Tages keinen Anspruch für die Person ein: Der Server könnte ihn von einer Eingabe nicht unterscheiden."""

    def test_freier_tag_schickt_keinen_anspruch(self):
        gesendet = test_ui_abwesenheit.node(
            "seiten/einstellungen_arbeitszeit.js",
            f"(feiertagDaten = {{u: {{jahr: {JAHR}, erholung: {AB_WERK}, eigene_frei: []}}, liste: []}}, await einmaligSetzen(['{FREI}']), GESENDET)",
            {"PUT /urlaub": {"ok": True}})
        self.assertEqual(gesendet[0][:2], ["PUT", "/urlaub"])
        self.assertEqual(gesendet[0][2], {"jahr": JAHR, "eigene_frei": [FREI]})


class EigenerAnspruchBleibt(unittest.TestCase):
    """Was die Person selbst eingetragen hat, geht nie verloren."""

    def setUp(self):
        """Leere Datenbank, Regel 30 Tage."""
        self.db = standard_db(self)

    def test_auch_gleich_der_regel_und_bei_null(self):
        for wert in (EIGEN, AB_WERK, 0, 27.5):
            with self.subTest(anspruch=wert):
                regel(self.db, AB_WERK)
                eintragen(self.db, wert)
                regel(self.db, NEU)
                self.assertEqual(anspruch(self.db), wert)

    def test_freier_tag_und_uebertrag_kommen_spaeter_dazu(self):
        for wert in (EIGEN, AB_WERK):
            with self.subTest(anspruch=wert):
                self.setUp()
                eintragen(self.db, wert)
                freier_tag(self.db, FREI)
                self.db.startwerte_setzen(STARTWERTE, uebertrag=(JAHR, 4))
                urlaub_speichern(self.db, {"jahr": JAHR, "uebertrag": None})
                freier_tag(self.db)
                regel(self.db, NEU)
                self.assertEqual(anspruch(self.db), wert)
                self.assertEqual(anspruch(Db(self.db.pfad)), wert)

    def test_eingabe_nach_freiem_tag_und_uebertrag(self):
        """Das Jahr folgte der Regel; die Eingabe gleicht ihr zufällig und gilt ab dann trotzdem fest."""
        freier_tag(self.db, FREI)
        self.db.uebertrag_setzen(JAHR, 4)
        eintragen(self.db, AB_WERK)
        regel(self.db, NEU)
        self.assertEqual(anspruch(self.db), AB_WERK)

    def test_gilt_nur_fuer_sein_jahr(self):
        eintragen(self.db, EIGEN)
        freier_tag(self.db, SCHALTTAG, jahr=SCHALTJAHR)
        self.assertEqual((anspruch(self.db), anspruch(self.db, SCHALTJAHR)), (EIGEN, AB_WERK))

    def test_schon_gespeichertes_jahr_wird_nicht_umgedeutet(self):
        """Ein Jahr aus einer älteren Fassung bleibt, auch wenn sein Wert der Regel gleicht und danach ein freier Tag dazukommt."""
        for wert in (AB_WERK, EIGEN):
            with self.subTest(anspruch=wert):
                self.setUp()
                alte_zeile(self.db, wert)
                self.db = Db(self.db.pfad)                   # Start der neuen Fassung mit den alten Daten
                freier_tag(self.db, FREI)
                self.db.uebertrag_setzen(JAHR, 4)
                regel(self.db, NEU)
                self.assertEqual(anspruch(self.db), wert)

    def test_abgelehnte_eingabe_aendert_nichts(self):
        eintragen(self.db, AB_WERK)
        for schlecht in ({"anspruch": 61}, {"anspruch": -1}, {"anspruch": EIGEN, "uebertrag": 999}, {"anspruch": EIGEN, "eigene_frei": ["2028-05-07"]}):
            with self.subTest(eingabe=schlecht):
                with self.assertRaises(Fehler):
                    urlaub_speichern(self.db, {"jahr": JAHR, "eigene_frei": [FREI], **schlecht})
                self.assertEqual(self.db.jahr_einstellung(JAHR), {"anspruch": AB_WERK, "eigene_frei": [], "uebertrag": None})
        regel(self.db, NEU)
        self.assertEqual(anspruch(self.db), AB_WERK)


class SicherungUndPapierkorb(unittest.TestCase):
    """Sichern, Wiederherstellen, Papierkorb und Rückgängig ändern weder den festen noch den der Regel folgenden Anspruch."""

    def setUp(self):
        """2027 folgt der Regel (mit freiem Tag), 2028 ist von der Person auf den Wert der Regel gesetzt."""
        self.db = standard_db(self)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        freier_tag(self.db, FREI)
        eintragen(self.db, AB_WERK, SCHALTJAHR)

    def pruefen(self) -> None:
        """Nach der nächsten Regeländerung folgt 2027, 2028 bleibt."""
        regel(self.db, NEU)
        self.assertEqual((anspruch(self.db), anspruch(self.db, SCHALTJAHR)), (NEU, AB_WERK))

    def test_wiederherstellen(self):
        quelle = os.path.join(self.ordner, "alt.db")
        with open(quelle, "wb") as f:
            f.write(self.db.sicherung_bytes())
        for neuester in (False, True):
            with self.subTest(neuester_stand=neuester):
                eintragen(self.db, EIGEN)                    # nach der Sicherung: 2027 fest, 2028 anders
                eintragen(self.db, EIGEN, SCHALTJAHR)
                self.db.wiederherstellen(quelle, os.path.join(self.ordner, "davor"), neuester_stand=neuester)
                konfig.laden(self.db)
                self.assertEqual((anspruch(self.db), anspruch(self.db, SCHALTJAHR)), (AB_WERK, AB_WERK))
                self.pruefen()

    def test_papierkorb_und_rueckgaengig(self):
        g1.speichern(self.db, g1.TAG, art="urlaub")
        g1.speichern(self.db, g1.TAG)
        g1.rz.aus_papierkorb(self.db, g1.papierkorb.liste(self.db)[0]["id"])
        self.assertEqual(g1.tag_am(self.db, g1.TAG).art, "urlaub")
        self.pruefen()


class AnspruchImSync(g1.Geraete):
    """Zwei Geräte zeigen nach dem Austausch denselben Anspruch."""

    def setUp(self):
        """Beide Geräte mit den Regeln ab Werk."""
        konfig.zuruecksetzen()
        super().setUp()

    def auf(self, n: str, jahr: int = JAHR) -> float:
        """Anspruch auf Gerät n mit dessen eigenen, gespeicherten Regeln."""
        konfig.laden(self.db[n])
        return anspruch(self.db[n], jahr)

    def regel_auf(self, n: str, tage: float) -> None:
        """Gerät n ändert die Regel; danach tauschen alle aus."""
        konfig.laden(self.db[n])
        self.spaeter()
        regel(self.db[n], tage)
        self.alle_runden()

    def beide(self, erwartet: float) -> None:
        """Beide zeigen erwartet, ohne offenen Konflikt."""
        self.assertEqual({n: (self.auf(n), db.konflikte()) for n, db in self.db.items()}, {n: (erwartet, {}) for n in self.db})

    def test_jahr_nach_regel_folgt_auf_beiden(self):
        freier_tag(self.a, FREI)
        self.alle_runden()
        self.regel_auf("b", NEU)
        self.beide(NEU)

    def test_eigener_anspruch_gleich_der_regel_bleibt_auf_beiden(self):
        eintragen(self.a, AB_WERK)
        self.alle_runden()
        self.spaeter()
        freier_tag(self.b, FREI)                             # das andere Gerät ergänzt nur einen freien Tag
        self.alle_runden()
        self.regel_auf("b", NEU)
        self.beide(AB_WERK)

    def test_eingabe_auf_dem_anderen_geraet_ueber_ein_jahr_nach_regel(self):
        freier_tag(self.a, FREI)
        self.alle_runden()
        self.spaeter()
        eintragen(self.b, AB_WERK)
        self.alle_runden()
        self.regel_auf("a", NEU)
        self.beide(AB_WERK)

    def test_wiederhergestellter_stand_gilt_auf_beiden(self):
        """a spielt einen Stand ein, in dem das Jahr der Regel folgte; b hatte danach einen eigenen Anspruch eingetragen."""
        freier_tag(self.a, FREI)
        quelle = os.path.join(self.t.name, "alt.db")
        with open(quelle, "wb") as f:
            f.write(self.a.sicherung_bytes())
        self.alle_runden()
        self.spaeter()
        eintragen(self.b, EIGEN)
        self.alle_runden()
        self.beide(EIGEN)
        self.spaeter()
        self.a.wiederherstellen(quelle, os.path.join(self.t.name, "davor"), neuester_stand=True)
        self.alle_runden()
        self.regel_auf("a", NEU)
        self.beide(NEU)


class SyncMitAeltererFassung(AnspruchImSync):
    """Gerät b lief bis eben mit einer älteren Fassung: Sein Jahr schrieb diese (alte_zeile), und sie liest die Zeile weiter, etwa nach dem Rückweg
    auf die alte Windows-Fassung. Geräte mit älterem Sync-Format prüft test_format14_2612.GemischteFassungen."""

    test_jahr_nach_regel_folgt_auf_beiden = test_eigener_anspruch_gleich_der_regel_bleibt_auf_beiden = None   # laufen in AnspruchImSync
    test_eingabe_auf_dem_anderen_geraet_ueber_ein_jahr_nach_regel = test_wiederhergestellter_stand_gilt_auf_beiden = None

    def alt_liest(self) -> float:
        """Anspruch, wie ihn die ältere Fassung auf b rechnet: der Wert der Zeile, ohne Zeile oder ohne Wert die Regel (Db.jahr_einstellung vor Format 14)."""
        konfig.laden(self.b)
        with self.b._c() as c:
            r = c.execute("SELECT anspruch FROM jahr WHERE jahr=?", (JAHR,)).fetchone()
        return r["anspruch"] if r and r["anspruch"] is not None else konfig.fuer_jahr(JAHR)["urlaub_tage"]

    def test_satz_des_jahres_bleibt_lesbar(self):
        """Die ältere Fassung lehnt eine ganze Datei ab, wenn ein Jahr andere Felder oder keinen Zahlenwert trägt: Dann nennt die Datei Format 14
        („bitte aktualisieren“), mit eingetragenem Anspruch bleibt sie bei Format 13."""
        for eingabe, format_ in ((lambda: eintragen(self.a, EIGEN), 13), (lambda: freier_tag(self.a, SCHALTTAG, jahr=SCHALTJAHR), 14),
                                 (lambda: eintragen(self.a, AB_WERK, SCHALTJAHR), 13), (lambda: self.a.uebertrag_setzen(SCHALTJAHR + 1, 4), 14)):
            eingabe()
            datei = json.loads(sync.paket(self.a))
            jahre = [s["wert"] for s in datei["saetze"] if s["art"] == "jahr"]
            with self.subTest(jahre=jahre):
                self.assertEqual({frozenset(w) for w in jahre}, {frozenset(JAHR_FELDER_ALT)})
                self.assertEqual((datei["format"], all(isinstance(w["anspruch"], (int, float)) for w in jahre)), (format_, format_ == 13))

    def test_beide_zeigen_nach_der_regelaenderung_dasselbe(self):
        freier_tag(self.a, FREI)
        self.alle_runden()
        self.regel_auf("a", NEU)
        self.assertEqual((self.auf("a"), self.alt_liest()), (NEU, NEU))

    def test_eigener_anspruch_der_aelteren_fassung_gewinnt(self):
        """Das Jahr folgte auf a der Regel; auf b trägt die Person danach 25 ein (oder 30, gleich der Regel): Das gilt auf beiden und bleibt."""
        for wert in (EIGEN, AB_WERK):
            with self.subTest(anspruch=wert):
                self.tearDown()
                self.setUp()
                freier_tag(self.a, FREI)
                self.alle_runden()
                self.spaeter()
                alte_zeile(self.b, wert, json.dumps([{"datum": FREI, "name": "Brücke"}]))   # Name dazu: auch mit 30 eine echte Änderung
                self.alle_runden()
                self.regel_auf("a", NEU)
                self.assertEqual((self.auf("a"), self.alt_liest()), (wert, wert))


class UrlaubRoute(unittest.TestCase):
    """PUT /api/urlaub: nur mit JSON-Kopf und von der eigenen Seite, Grenzen des Anspruchs, Fehler ohne Echo; ohne Anspruch gilt die Regel."""

    ECHO = "<b>echo</b>"

    def setUp(self):
        """Startet einen Dienst mit leerer Datenbank."""
        server_starten(self)
        self.addCleanup(konfig.zuruecksetzen)

    def senden(self, daten: dict, **koepfe) -> tuple:
        """Schickt daten; koepfe ergänzen oder ersetzen den JSON-Kopf. Rückgabe: (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(c.close)
        c.request("PUT", "/api/urlaub", json.dumps(daten), {"Content-Type": "application/json", **koepfe})
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")

    def unveraendert(self) -> None:
        """Nichts ist gespeichert."""
        self.assertNotIn(("jahr", str(JAHR)), self.db.saetze())

    def test_ohne_json_kopf_und_von_fremder_seite_abgelehnt(self):
        for koepfe in ({"Content-Type": "text/plain"}, {"Origin": "https://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(koepfe=koepfe):
                self.assertIn(self.senden({"jahr": JAHR, "eigene_frei": [FREI]}, **koepfe)[0], (400, 403, 415))
                self.unveraendert()

    def test_ungueltiger_anspruch_ohne_echo(self):
        for wert in (-0.5, 60.5, 10 ** 400, self.ECHO, [self.ECHO], {self.ECHO: 1}, True, float("nan"), float("inf")):
            with self.subTest(anspruch=str(wert)[:20]):
                status, text = self.senden({"jahr": JAHR, "eigene_frei": [FREI], "anspruch": wert})
                self.assertEqual(status, 400, text)
                self.assertNotIn("echo", text)
                self.assertNotIn("Traceback", text)
                self.unveraendert()

    def test_freier_tag_ohne_anspruch_folgt_der_regel(self):
        self.assertEqual(self.senden({"jahr": JAHR, "eigene_frei": [{"datum": FREI, "name": "Brücke"}]})[0], 200)
        regel(self.db, NEU)
        self.assertEqual(anspruch(self.db), NEU)

    def test_grenzwerte_gelten_als_eingabe(self):
        for wert in (0, 60):
            with self.subTest(anspruch=wert):
                self.assertEqual(self.senden({"jahr": JAHR, "anspruch": wert})[0], 200)
                regel(self.db, NEU)
                self.assertEqual(anspruch(self.db), wert)


class WackligeTests(unittest.TestCase):
    """Die beiden Tests, die unter Last rot wurden, laufen hier mit der erzwungenen Ursache: Sie müssen auch dann grün sein."""

    def gruen(self, klasse, name: str) -> None:
        """Führt den Test name aus klasse aus; rot mit dessen Fehlertext."""
        ergebnis = unittest.TestResult()
        klasse(name).run(ergebnis)
        self.assertEqual(ergebnis.testsRun, 1)
        self.assertEqual([text for _, text in ergebnis.failures + ergebnis.errors], [])

    @unittest.skipIf(test_release is None, "nur im Quellprojekt")
    def test_kopie_mit_add_im_namen_des_temp_ordners(self):
        """Attrappe.mit sucht das Wort in jedem Teil des Befehls: Enthält der zufällige Name des Temp-Ordners „add“, zählt jeder Befehl mit Pfad als „git add“."""
        with tempfile.TemporaryDirectory(prefix="tmpadd") as ordner, mock.patch.object(tempfile, "tempdir", ordner):
            self.gruen(test_release.Release, "test_tests_der_kopie_hinterlassen_nichts")

    def test_abmeldung_auf_langsamem_rechner(self):
        """Die Vorbereitung der Abmeldung (geraet.json schreiben) dauert länger als die verkürzte Gesamtfrist des Tests."""
        schreiben = sicherung.geraet_aendern

        def langsam(ordner, **werte):
            """Wie geraet_aendern; das Ausschalten vor dem ersten Ziel dauert 0,2 s."""
            if werte.get("abgleich_aus"):
                time.sleep(0.2)
            return schreiben(ordner, **werte)

        with mock.patch.object(sicherung, "geraet_aendern", langsam):
            self.gruen(test_sicherheit_sync_dienst.SynchronisierenImDienst, "test_abmeldung_hat_eine_gesamtfrist")


class Gesamtfrist(unittest.TestCase):
    """sync.abmelden_versuchen mit gestellter Uhr: Die Frist gilt für alle Ziele zusammen, unabhängig von der Last."""

    class Uhr:
        """Ersatz für das Modul time in sync: monotonic läuft nur, wenn der Test sie stellt, alles andere bleibt echt."""
        jetzt = 1000.0

        def monotonic(self) -> float:
            """Die gestellte Zeit in Sekunden."""
            return self.jetzt

        def __getattr__(self, name):
            """Alles andere aus dem echten Modul."""
            return getattr(time, name)

    def gefragt(self, sekunden_je_ziel: float) -> list:
        """Meldet mit drei Zielen ab, von denen jedes sekunden_je_ziel dauert. Rückgabe: die angefragten Ziele."""
        db, uhr, gesehen = standard_db(self), self.Uhr(), []

        def ziel_anfragen(_db, _ordner, ziel, *_):
            """Merkt das Ziel und stellt die Uhr weiter."""
            gesehen.append(ziel)
            uhr.jetzt += sekunden_je_ziel

        with (tempfile.TemporaryDirectory() as ordner, mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN), mock.patch.object(sync, "time", uhr),
              mock.patch.object(sync, "synchronisieren", ziel_anfragen), mock.patch("builtins.print")):
            sicherung.passwort_setzen(ordner, g1.fuzz.GEMEINSAMES_WORT)
            sync.abmelden_versuchen(db, ordner, lambda _warten: ["eins", "zwei", "drei"])
        return gesehen

    def test_frist_begrenzt_die_ziele(self):
        for sekunden, erwartet in ((0, 3), (sync.ABMELDEN_GESAMT * 0.6, 2), (sync.ABMELDEN_GESAMT + 1, 1)):
            with self.subTest(sekunden=sekunden):
                self.assertEqual(len(self.gefragt(sekunden)), erwartet)


if __name__ == "__main__":
    unittest.main()
