# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Restpunkte des Auftrags vom 29.11.2026 (Team restapp).

R2: Kein Weg darf einen Eintrag schreiben, der die laufende Stempeluhr von ihrem Beginn bis jetzt schneidet (sonst zählte die Zeit doppelt).
Festgelegt je Weg:
- Sammel-Import, Papierkorb (Zurückholen), Rückgängig: abgewiesen mit der Meldung LAUFENDE_UHR, nichts geschrieben.
- Wiederherstellen einer Sicherung: hält die laufende Uhr an (die ganze Datenbank wird ersetzt), also kann nichts doppelt zählen.
- Synchronisieren: übernimmt den fremden Eintrag ohne Abbruch und ohne Verlust; „Gehen“ lehnt die doppelte Zeit ab (die Uhr läuft weiter) und die
  Live-Werte der Uhr zählen nur die Minuten, die noch nicht gebucht sind.
R3: Der Name der Tagesgrenze folgt der Einstellung des Tages: „10-Stunden-Grenze“ ab Werk und vor KAPPZEIT_AB, „9-Stunden-Grenze“,
sonst „Tagesgrenze 9:30 h“, abgeschaltet kein Name (A2, 08.12.2026; Band und Kachel Heute der Stempeluhr, Haken der Freigabe, Meldung beim Speichern).
R4: Die Web-App auf GitHub Pages (*.github.io) fragt nie nach /api/ablage (sonst 404 in der Konsole); vom eigenen Server ausgeliefert schon.
Erfundene Tage, keine echten Daten."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import konfig, papierkorb, rueckgaengig, stempel  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from tests.test_webapp import js_ausfuehren, js_auszug  # noqa: E402
from webtext import lesen  # noqa: E402

TAG = date(2030, 3, 5)                                   # ein Dienstag


def wand(stunde: int, minute: int = 0, tag: date = TAG) -> datetime:
    """Wanduhrzeit ohne Versatz (so rechnen Stempeluhr und PUT /api/tag)."""
    return datetime.combine(tag, datetime.min.time()).replace(hour=stunde, minute=minute)


def mit_versatz(stunde: int, minute: int = 0, tag: date = TAG) -> datetime:
    """Derselbe Zeitpunkt mit dem Versatz der Ortszeit (so rechnen Papierkorb und Rückgängig)."""
    return wand(stunde, minute, tag).astimezone()


def tag_von(db, d: date = TAG):
    """Der gespeicherte Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


class GueltigAbNurVon1970Bis2200(unittest.TestCase):
    """Prüft, dass „gültig ab“ nur Daten von 1970 bis 2200 annimmt, als Text und als date."""
    def test_datum_als_text_und_als_date(self):
        """R1: „ab“ einer Regel-Version gilt als Text und als date (Aufruf im Code) nur von 1970 bis 2200."""
        self.assertEqual([konfig.ab_datum(x) for x in ("2040-01-01", date(2040, 1, 1), date(1970, 1, 1), "2200-12-31")],
                         ["2040-01-01", "2040-01-01", "1970-01-01", "2200-12-31"])
        for x in (date(1960, 1, 1), "1969-12-31", date(2201, 1, 1), None, 1960):
            with self.subTest(x=x), self.assertRaises(konfig.KonfigFehler):
                konfig.ab_datum(x)


class LaufendeUhrBeimImport(unittest.TestCase):
    """Prüft, dass ein Import abgewiesen wird, wenn er die laufende Uhr schneidet, auch über Jahreswechsel und Mitternacht."""
    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def test_import_schneidet_die_uhr_wird_abgewiesen(self):
        self.db.stempel_setzen("ho", wand(9))
        tage = {"tage": [{"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "10:00", "ort": "ho"}]}
        with self.assertRaises(Fehler) as f:
            routen_zeiten.tage_import(self.db, tage, jetzt=wand(12))
        self.assertIn("laufenden Stempeluhr", str(f.exception))
        self.assertIsNone(tag_von(self.db))

    def test_import_beruehrt_die_uhr_geht(self):
        self.db.stempel_setzen("ho", wand(9))
        tage = {"tage": [{"datum": TAG.isoformat(), "kommen": "06:00", "gehen": "09:00", "ort": "ho"},
                         {"datum": (TAG - timedelta(days=1)).isoformat(), "ho": "8:00"}]}
        self.assertEqual(routen_zeiten.tage_import(self.db, tage, jetzt=wand(12))["tage"], 2)

    def test_import_ohne_uhrzeit_und_planen_bleiben_frei(self):
        self.db.stempel_setzen("ho", wand(9))
        self.assertTrue(routen_zeiten.tage_import(self.db, {"tage": [{"datum": TAG.isoformat(), "ho": "4:00"}]}, jetzt=wand(12))["ok"])

    def test_import_ueber_den_jahreswechsel(self):
        neujahr = date(2031, 1, 1)
        self.db.stempel_setzen("ho", wand(23, 30, date(2030, 12, 31)))
        tage = {"tage": [{"datum": neujahr.isoformat(), "kommen": "00:00", "gehen": "01:00", "ort": "ho"}]}
        with self.assertRaises(Fehler):
            routen_zeiten.tage_import(self.db, tage, jetzt=wand(0, 30, neujahr))
        self.assertIsNone(tag_von(self.db, neujahr))

    def test_import_vom_vortag_ueber_mitternacht(self):
        """Ein Eintrag des Vortags bis 00:45 (Gehen über 24:00) schneidet eine Uhr, die um 00:15 begann."""
        self.db.stempel_setzen("ho", wand(0, 15))
        vortag = TAG - timedelta(days=1)
        tage = {"tage": [{"datum": vortag.isoformat(), "kommen": "22:00", "gehen": "24:45", "ort": "ho"}]}
        with self.assertRaises(Fehler):
            routen_zeiten.tage_import(self.db, tage, jetzt=wand(1))


class LaufendeUhrImPapierkorb(unittest.TestCase):
    """Prüft, dass das Zurückholen aus dem Papierkorb abgewiesen wird, wenn es die laufende Uhr schneidet."""
    def setUp(self):
        """Legt eine Datenbank mit Uhr auf 12:00 (Ortszeit) an und legt einen Tag 08:00–10:00 Homeoffice in den Papierkorb."""
        self.db = frisch()
        self.db.uhr = lambda: mit_versatz(12)
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "10:00", "ort": "ho"})
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": TAG.isoformat()})
        self.nr = papierkorb.liste(self.db)[0]["id"]

    def test_zurueckholen_schneidet_die_uhr_wird_abgewiesen(self):
        self.db.stempel_setzen("ho", wand(9))
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, self.nr, mit_versatz(12))
        self.assertEqual(f.exception.status, 400)
        self.assertIn("laufenden Stempeluhr", str(f.exception))
        self.assertIsNone(tag_von(self.db))
        self.assertEqual([e["id"] for e in papierkorb.liste(self.db)], [self.nr])

    def test_zurueckholen_beides_in_einer_spanne(self):
        """HO und Büro in einer Spanne 08:00–16:00 (Stunden ohne Uhrzeit je Ort): zählt wie beim Kommen als gebuchte Spanne."""
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "16:00", "ort": "beides", "ho": "4:00"})
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": TAG.isoformat()})
        nr = papierkorb.liste(self.db)[0]["id"]
        self.db.stempel_setzen("ho", wand(10))
        with self.assertRaises(papierkorb.PapierkorbFehler):
            papierkorb.wiederherstellen(self.db, nr, mit_versatz(12))

    def test_zurueckholen_neben_der_uhr_geht(self):
        self.db.stempel_setzen("ho", wand(10))
        self.assertTrue(papierkorb.wiederherstellen(self.db, self.nr, mit_versatz(12))["ok"])
        self.assertEqual(tag_von(self.db).kommen, 8 * 60)


class LaufendeUhrBeimRueckgaengig(unittest.TestCase):
    """Prüft, dass Rückgängig abgewiesen wird, wenn es die laufende Uhr schneidet, und nach dem Gehen die Uhr zurückholt."""
    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def gemerkt(self, r: dict) -> str:
        """Kennung des Rückgängig, gültig bis kurz nach dem erfundenen Jetzt (12:00)."""
        self.db._rueckgaengig["bis"] = mit_versatz(12, 1)
        return r["rueckgaengig"]["id"]

    def test_rueckgaengig_schneidet_die_uhr_wird_abgewiesen(self):
        speichern = routen_zeiten.tag_mit_rueckgaengig
        speichern(self.db, {"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "10:00", "ort": "ho"})
        kennung = self.gemerkt(speichern(self.db, {"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "09:00", "ort": "ho"}))
        self.db.stempel_setzen("ho", wand(9))
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, kennung, mit_versatz(12))
        self.assertEqual(f.exception.status, 409)
        self.assertIn("laufenden Stempeluhr", str(f.exception))
        self.assertEqual(tag_von(self.db).gehen, 9 * 60)

    def test_rueckgaengig_nach_gehen_holt_die_uhr_zurueck(self):
        """Nach „Gehen“ setzt Rückgängig Tag und Uhr auf den Stand davor; der war beim Gehen geprüft, also keine Ablehnung."""
        self.db.stempel_setzen("ho", wand(9))
        alt = self.db.stempel_lesen()
        with self.db.aufnahme() as aufnahme:
            stempel.stop(self.db, wand(10))
        m = rueckgaengig.merken(self.db, "Gebucht", dict(aufnahme), alt, jetzt=mit_versatz(12))
        rueckgaengig.anwenden(self.db, m["id"], mit_versatz(10, 0, TAG))
        self.assertIsNotNone(self.db.stempel_lesen())
        self.assertIsNone(tag_von(self.db))


class LaufendeUhrBeimWiederherstellen(unittest.TestCase):
    """Prüft, dass das Wiederherstellen einer Sicherung die laufende Uhr anhält."""
    def test_wiederherstellen_haelt_die_uhr_an(self):
        quelle = frisch()
        quelle.tag_setzen(TAG, 120, 0, "", "", 0, "", 0, 8 * 60, 10 * 60, 0)
        db = frisch()
        db.stempel_setzen("ho", wand(9))
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        db.wiederherstellen(quelle.pfad, ordner)
        self.assertIsNone(db.stempel_lesen())
        self.assertEqual(tag_von(db).ho, 120)


class LaufendeUhrNachDemSynchronisieren(unittest.TestCase):
    """Ein anderes Gerät hat für heute 08:00–10:00 gebucht, hier läuft die Uhr seit 09:00 (das Synchronisieren schreibt den Tag wie tag_setzen)."""
    def setUp(self):
        """Legt eine Datenbank mit laufender Uhr ab 09:00 im Homeoffice und einem Tag 08:00–10:00 an."""
        self.db = frisch()
        self.db.stempel_setzen("ho", wand(9))
        self.db.tag_setzen(TAG, 120, 0, "", "", 0, "", 0, 8 * 60, 10 * 60, 0)

    def test_gehen_lehnt_ab_und_die_uhr_laeuft_weiter(self):
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, wand(11))
        self.assertIsNotNone(self.db.stempel_lesen())
        self.assertEqual(tag_von(self.db).ho, 120)

    def test_live_zaehlt_die_gebuchte_zeit_nicht_doppelt(self):
        self.assertEqual(stempel.tagesziel(self.db, wand(11), TAG)[1], 60)        # nur 10:00–11:00 ist neu
        self.assertEqual(stempel.gehen_jetzt(self.db, wand(11), TAG), (180, 0))  # 08:00–11:00

    def test_live_ohne_ueberschneidung_unveraendert(self):
        db = frisch()
        db.tag_setzen(TAG, 60, 0, "", "", 0, "", 0, 7 * 60, 8 * 60, 0)
        db.stempel_setzen("ho", wand(9))
        self.assertEqual(stempel.tagesziel(db, wand(11), TAG)[1], 120)
        self.assertEqual(stempel.gehen_jetzt(db, wand(11), TAG), (180, 0))


NACH_STICHTAG = date(2027, 1, 4)                         # nach regeln.KAPPZEIT_AB: die Tagesgrenze der Regeln gilt
GRENZE_TEILE = ("KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE", "kappRegeln", "ZEHN_STUNDEN_MIN", "freigabeGrenze", "grenzeName")


def grenze_js(minuten, datum: str = NACH_STICHTAG.isoformat(), an: bool = True) -> str:
    """Name der Grenze, wie die Oberfläche ihn für den Tag datum bei der Tagesgrenze minuten schreibt."""
    vorab = f"const KONFIG = {json.dumps({'tagesgrenze_an': an, 'tagesgrenze_min': minuten})};"
    return js_ausfuehren(GRENZE_TEILE, vorab, f"grenzeName({json.dumps(datum)})")


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class NameDerTagesgrenze(unittest.TestCase):
    """Prüft den Namen der Tagesgrenze in ganzen, halben und anderen Stunden, vor dem Stichtag und abgeschaltet."""
    def test_ganze_stunden(self):
        self.assertEqual([grenze_js(m) for m in (600, 540, 720, 1440)], ["10-Stunden-Grenze", "9-Stunden-Grenze", "12-Stunden-Grenze", "24-Stunden-Grenze"])

    def test_andere_minuten(self):
        """A2 (Auftrag 08.12.2026): sonst „Tagesgrenze 9:30 h“, auch bei halben Stunden."""
        self.assertEqual([grenze_js(m) for m in (570, 555, 601, 30, 1)],
                         ["Tagesgrenze 9:30 h", "Tagesgrenze 9:15 h", "Tagesgrenze 10:01 h", "Tagesgrenze 0:30 h", "Tagesgrenze 0:01 h"])

    def test_vor_dem_stichtag_zehn_stunden(self):
        self.assertEqual(grenze_js(540, "2026-11-25"), "10-Stunden-Grenze")
        self.assertEqual(grenze_js(570, "2026-11-25", an=False), "10-Stunden-Grenze")

    def test_abgeschaltet_kein_name(self):
        """A2: Tagesgrenze abgeschaltet: keine Zeile, auch wenn der Dienst einen Zeitpunkt nennt."""
        self.assertEqual(grenze_js(540, an=False), "")
        vorab = ("const KONFIG = {tagesgrenze_an: false}; let stempelDaten = {laeuft: true, start: '2027-01-04T08:00:00', start_datum: '2027-01-04', "
                 "soll_erreicht_um: '2027-01-04T16:30:00', grenze_10h_um: '2027-01-04T17:30:00'}; const stempelSekunden = () => 3600;")
        teile = (*GRENZE_TEILE, "FEIERABEND_SOLL", "feierabendGrenze", "feierabendTeil", "feierabendTeile")
        self.assertEqual(js_ausfuehren(teile, vorab, "feierabendTeile()"), ["Soll erreicht um 16:30"])

    def test_band_mit_halber_stunde(self):
        """A2: Band der Uhr bei 9:30 h: „Tagesgrenze 9:30 h um 17:30“."""
        vorab = ("const KONFIG = {tagesgrenze_min: 570}; let stempelDaten = {laeuft: true, start: '2027-01-04T08:00:00', start_datum: '2027-01-04', "
                 "soll_erreicht_um: '2027-01-04T16:30:00', grenze_10h_um: '2027-01-04T17:30:00'}; const stempelSekunden = () => 3600;")
        teile = (*GRENZE_TEILE, "FEIERABEND_SOLL", "feierabendGrenze", "feierabendTeil", "feierabendTeile")
        self.assertEqual(js_ausfuehren(teile, vorab, "feierabendTeile()"), ["Soll erreicht um 16:30", "Tagesgrenze 9:30 h um 17:30"])

    def test_band_der_uhr_nennt_die_grenze_des_tages(self):
        vorab = ("const KONFIG = {tagesgrenze_min: 540}; let stempelDaten = {laeuft: true, start: '2027-01-04T08:00:00', start_datum: '2027-01-04', "
                 "soll_erreicht_um: '2027-01-04T16:30:00', grenze_10h_um: '2027-01-04T17:30:00'}; const stempelSekunden = () => 3600;")
        teile = (*GRENZE_TEILE, "FEIERABEND_SOLL", "feierabendGrenze", "feierabendTeil", "feierabendTeile")
        self.assertEqual(js_ausfuehren(teile, vorab, "feierabendTeile()"), ["Soll erreicht um 16:30", "9-Stunden-Grenze um 17:30"])


class MeldungNachDerTagesgrenze(unittest.TestCase):
    """Prüft die Meldung, wenn Stunden ohne Uhrzeit über der Tagesgrenze liegen."""
    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_stunden_ohne_uhrzeit_ueber_der_grenze(self):
        konfig.setzen({"tagesgrenze_min": 540})
        with self.assertRaises(Fehler) as f:
            routen_zeiten.tag_speichern(frisch(), {"datum": NACH_STICHTAG.isoformat(), "ho": "9:30"})
        self.assertTrue(str(f.exception).startswith("Mehr als 9 Stunden an einem Tag gehen nur mit Freigabe („Über 9 Stunden freigegeben“"))

    def test_vor_dem_stichtag_zehn_stunden(self):
        konfig.setzen({"tagesgrenze_min": 570})
        with self.assertRaises(Fehler) as f:
            routen_zeiten.tag_speichern(frisch(), {"datum": "2026-11-24", "ho": "10:30"})
        self.assertIn("„Über 10 Stunden freigegeben“", str(f.exception))
        with self.assertRaises(Fehler) as f:
            routen_zeiten.tag_speichern(frisch(), {"datum": NACH_STICHTAG.isoformat(), "ho": "10:00"})
        self.assertIn("Mehr als 9:30 Stunden", str(f.exception))


def abrufe_beim_synchronisieren(host: str, ablauf: str = "netzAutomatik().then(() => netzSync())") -> list:
    """Adressen, die netzSync und netzAutomatik der Web-App ohne Server (Pfad /mobil/) auf dem Rechner host abrufen; ablauf: Aufrufe als JS-Promise."""
    js = lesen("app.js")
    vorab = f"""const PLATTFORM = "browser", EIGEN = "/mobil/", location = {{hostname: {json.dumps(host)}}}, abrufe = [];
let netzLaeuft = false, NETZ = false, KEINE_ABLAGE = false, rueckId = null;
const syncErlaubt = () => true, ohneNetz = () => false, netzFrist = () => undefined, modulAn = () => true, autoLokal = () => true;
const setInterval = () => 0, zurueckGedrosselt = () => {{}}, SYNC_TAKT = 1;
const netzNochmal = () => {{}}, STAFFEL = [], SERVERFEHLER_AB = 500;
let NETZ_NOCHMAL = false, NETZ_EIGENE = "", NETZ_LISTE = ""; const ablageAbgelaufen = () => false, ablageAbdruck = () => "", syncSymbolLaden = async () => {{}}, ABLAGE_ANMELDUNG = "x", ablageListePruefen = () => {{}}, SEITE_TAKT = 1;   // seit 16.12.2026 (Web-Sync)
const fetch = async adresse => {{ abrufe.push(adresse); return {{ok: false, status: 404}}; }};"""
    teile = "\n".join(js_auszug(js, n) for n in ("ABLAGE", "aufPages", "netzSync", "netzAutomatik"))
    prog = f"{vorab}\n{teile}\n{ablauf}.then(() => console.log(JSON.stringify(abrufe)));"   # netzSync allein: Knopf „Jetzt synchronisieren“
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class PagesOhneAblage(unittest.TestCase):
    """Prüft, dass die Web-App auf GitHub Pages keine Ablage abruft, vom eigenen Server aber wie bisher."""
    def test_auf_github_pages_kein_abruf(self):
        self.assertEqual(abrufe_beim_synchronisieren("jemand.github.io"), [])

    def test_auf_github_pages_auch_ohne_automatik_vorher_kein_abruf(self):
        """A4 (08.12.2026): „Jetzt synchronisieren“ oder ein Nachholen vor netzAutomatik fragt auf GitHub Pages schon beim ersten Mal nicht (sonst 404)."""
        self.assertEqual(abrufe_beim_synchronisieren("jemand.github.io", "netzSync()"), [])

    def test_vom_eigenen_server_wie_bisher(self):
        self.assertEqual(abrufe_beim_synchronisieren("server.example"), ["../api/ablage"] * 2)


if __name__ == "__main__":
    unittest.main()
