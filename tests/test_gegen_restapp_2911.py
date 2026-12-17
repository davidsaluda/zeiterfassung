# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu den Restpunkten R1 bis R6 (Auftrag 29.11.2026, Team restapp), unabhängig von tests/test_restapp_2911.py geschrieben.

Geprüft wird nur Verhalten von außen: Grenzen von „ab“ (R1, auch über HTTP mit JSON-Kopf und Origin), die laufende Stempeluhr auf allen Wegen,
die einen Tag schreiben (R2, auch über den echten Synchronisieren-Weg sync.zusammenfuehren), der Name der Tagesgrenze und die passende Meldung
(R3), kein Abruf von /api/ablage auf GitHub Pages (R4) und keine Reste von „Synchronisierung“ in Kommentaren (R6). Erfundene Tage, keine echten Daten."""
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tokenize
import unittest
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, HIER)
from daten import konfig, rueckgaengig, stempel, sync  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from tests.test_webapp import js_ausfuehren, js_auszug  # noqa: E402
from webtext import lesen  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from tests import vorlage  # noqa: E402

TAG = date(2030, 3, 5)                                   # ein Dienstag
NACH_STICHTAG = date(2027, 1, 5)                         # nach regeln.KAPPZEIT_AB


def wand(stunde: int, minute: int = 0, tag: date = TAG) -> datetime:
    """Wanduhrzeit ohne Versatz am Tag tag."""
    return datetime.combine(tag, datetime.min.time()).replace(hour=stunde, minute=minute)


def tag_von(db, d: date = TAG):
    """Gespeicherter Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


def stempeln(db, von: datetime, bis: datetime, art: str = "ho") -> None:
    """Kommen und Gehen mit der Stempeluhr."""
    stempel.start(db, art, von)
    stempel.stop(db, bis)


# ---- R1: „ab“ von 1970 bis 2200

class GegenAbDatum(unittest.TestCase):
    """Prüft die Grenzen von „ab“: Schalttag nur im Schaltjahr, nur JJJJ-MM-TT, Jahresgrenzen genau."""
    def test_schalttag_nur_im_schaltjahr(self):
        self.assertEqual(konfig.ab_datum("2028-02-29"), "2028-02-29")
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.ab_datum("2027-02-29")
        self.assertEqual(str(f.exception), konfig.AB_FEHLER)

    def test_andere_iso_schreibweisen_abgewiesen(self):
        """Nur JJJJ-MM-TT: Kurzform, Wochenform, Uhrzeit und Leerzeichen gelten nicht, auch wenn Python sie lesen könnte."""
        for text in ("20400101", "2040-W01-1", "2040-01-01T00:00", " 2040-01-01", "2040-1-1", "", "x" * 5000):
            with self.subTest(text=text[:20]), self.assertRaises(konfig.KonfigFehler) as f:
                konfig.ab_datum(text)
            self.assertEqual(str(f.exception), konfig.AB_FEHLER)

    def test_jahresgrenzen_genau(self):
        for gut in ("1970-01-01", "2200-12-31"):
            self.assertEqual(konfig.ab_datum(gut), gut)
        for schlecht in ("1969-12-31", "2201-01-01"):
            with self.subTest(schlecht=schlecht), self.assertRaises(konfig.KonfigFehler):
                konfig.ab_datum(schlecht)


class GegenKonfigUeberHttp(unittest.TestCase):
    """PUT /api/konfig an einem eigenen Server: Schutz vor der Prüfung, feste Meldung ohne Echo."""
    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server, setzt die Voreinstellungen zurück und räumt den Wegwerf-Ordner weg."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        konfig.zuruecksetzen()
        shutil.rmtree(cls.ordner, True)

    def js(self, methode, pfad, daten, kopf=None):
        """Schickt eine Anfrage mit JSON-Körper (ab Werk mit JSON-Kopf) und liefert (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode(), headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def versionen(self) -> list:
        """Liefert die Daten „ab“ aller Versionen der Regeln aus GET /api/konfig."""
        return [v["ab"] for v in json.loads(self.js("GET", "/api/konfig", None)[1])["versionen"]]

    def test_fremde_seite_und_falscher_kopf_vor_der_pruefung(self):
        vorher = self.versionen()
        daten = {"modus": "ab_datum", "ab": "2040-01-01", "werte": {}}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "https://boese.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.js("PUT", "/api/konfig", daten, kopf)[0], (403, 415))
        self.assertEqual(self.versionen(), vorher)

    def test_meldung_ohne_echo_der_eingabe(self):
        boese = "<img src=x onerror=alert(1)>"
        for ab in (boese, "1960-01-01" + boese, {"a": 1}, ["2040-01-01"], True, 2040.5):
            with self.subTest(ab=ab):
                s, text = self.js("PUT", "/api/konfig", {"modus": "ab_datum_folgend", "ab": ab, "werte": {}})
                self.assertEqual((s, json.loads(text)), (400, {"fehler": konfig.AB_FEHLER}))
                self.assertNotIn("onerror", text)
                self.assertNotIn("Traceback", text)

    def test_ab_heute_lehnt_falsches_ab_ab(self):
        """Modus ab_heute nimmt immer das heutige Datum; ein mitgeschicktes falsches „ab“ ist seit A3 (Auftrag 08.12.2026) trotzdem ein Fehler 400
        (vorher still angenommen), ohne neue Version. Die Oberfläche schickt „ab“ nur noch in den Modi mit Datum."""
        vorher = self.versionen()
        s, _ = self.js("PUT", "/api/konfig", {"modus": "ab_heute", "ab": "1960-01-01", "werte": {}})
        self.assertEqual((s, self.versionen()), (400, vorher))


# ---- R2: laufende Stempeluhr auf allen Wegen

class GegenImport(unittest.TestCase):
    """Prüft, dass der Import keinen Tag schreibt, der die laufende Stempeluhr schneidet, auch über Mitternacht und am Schalttag."""
    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def test_eintrag_nach_jetzt_schneidet_die_uhr_nicht(self):
        """Die Uhr läuft seit 09:00 bis jetzt (12:00); 13:00–14:00 liegt dahinter."""
        self.db.stempel_setzen("ho", wand(9))
        r = routen_zeiten.tage_import(self.db, {"tage": [{"datum": TAG.isoformat(), "kommen": "13:00", "gehen": "14:00", "ort": "ho"}]}, jetzt=wand(12))
        self.assertTrue(r["ok"])
        self.assertEqual(tag_von(self.db).kommen, 13 * 60)

    def test_ganz_oder_gar_nicht(self):
        """Ein passender und ein schneidender Tag: keiner wird geschrieben."""
        self.db.stempel_setzen("ho", wand(9))
        gestern = TAG - timedelta(days=1)
        tage = {"tage": [{"datum": gestern.isoformat(), "kommen": "08:00", "gehen": "12:00", "ort": "ho"},
                         {"datum": TAG.isoformat(), "kommen": "11:00", "gehen": "11:30", "ort": "dst"}]}
        with self.assertRaises(Fehler) as f:
            routen_zeiten.tage_import(self.db, tage, jetzt=wand(12))
        self.assertIn("11:00–11:30", str(f.exception))
        self.assertIsNone(tag_von(self.db, gestern))
        self.assertIsNone(tag_von(self.db))

    def test_ohne_laufende_uhr_frei(self):
        r = routen_zeiten.tage_import(self.db, {"tage": [{"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "10:00", "ort": "ho"}]}, jetzt=wand(12))
        self.assertTrue(r["ok"])

    def test_schalttag_ueber_mitternacht(self):
        """Uhr seit 28.02.2028 23:50, jetzt 29.02. 00:30: ein Eintrag am Schalttag 00:00–00:20 zählte doppelt."""
        schalttag = date(2028, 2, 29)
        self.db.stempel_setzen("ho", wand(23, 50, date(2028, 2, 28)))
        with self.assertRaises(Fehler):
            routen_zeiten.tage_import(self.db, {"tage": [{"datum": schalttag.isoformat(), "kommen": "00:00", "gehen": "00:20", "ort": "ho"}]},
                                      jetzt=wand(0, 30, schalttag))
        self.assertIsNone(tag_von(self.db, schalttag))

    def test_vortag_bis_mitternacht_beruehrt_nur(self):
        """Uhr seit 00:00; ein Eintrag des Vortags bis 24:00 endet genau an ihrem Beginn."""
        self.db.stempel_setzen("ho", wand(0, 0))
        vortag = TAG - timedelta(days=1)
        r = routen_zeiten.tage_import(self.db, {"tage": [{"datum": vortag.isoformat(), "kommen": "22:00", "gehen": "24:00", "ort": "ho"}]},
                                      jetzt=wand(1))
        self.assertTrue(r["ok"])

    def test_null_minuten_uhr(self):
        """Die Uhr startet genau jetzt (0 Minuten gelaufen): ein Eintrag über diesen Zeitpunkt schneidet keine gelaufene Zeit."""
        self.db.stempel_setzen("ho", wand(12))
        r = routen_zeiten.tage_import(self.db, {"tage": [{"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "12:00", "ort": "ho"}]}, jetzt=wand(12))
        self.assertTrue(r["ok"])


class GegenRueckgaengig(unittest.TestCase):
    """Prüft, dass Rückgängig keinen Stand zurückholt, der die laufende Stempeluhr schneidet; Berühren an der Kante ist erlaubt."""
    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def gemerkt(self, r: dict) -> str:
        """Hält das Rückgängig bis 12:01 offen und liefert die Kennung aus der Antwort r."""
        self.db._rueckgaengig["bis"] = wand(12, 1).astimezone()
        return r["rueckgaengig"]["id"]

    def test_stand_ohne_uhrzeit_neben_der_uhr_geht(self):
        """Der Stand davor hatte nur Stunden ohne Uhrzeit: nichts kann die laufende Uhr schneiden."""
        speichern = routen_zeiten.tag_mit_rueckgaengig
        speichern(self.db, {"datum": TAG.isoformat(), "ho": "4:00"})
        kennung = self.gemerkt(speichern(self.db, {"datum": TAG.isoformat(), "kommen": "07:00", "gehen": "08:00", "ort": "ho"}))
        self.db.stempel_setzen("ho", wand(9))
        rueckgaengig.anwenden(self.db, kennung, wand(12).astimezone())
        self.assertEqual((tag_von(self.db).ho, tag_von(self.db).kommen < 0), (240, True))
        self.assertIsNotNone(self.db.stempel_lesen())

    def test_stand_beruehrt_die_uhr(self):
        """Stand davor 08:00–09:00, Uhr seit 09:00: Berühren an der Kante ist erlaubt."""
        speichern = routen_zeiten.tag_mit_rueckgaengig
        speichern(self.db, {"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "09:00", "ort": "ho"})
        kennung = self.gemerkt(speichern(self.db, {"datum": TAG.isoformat(), "kommen": "07:00", "gehen": "08:00", "ort": "ho"}))
        self.db.stempel_setzen("ho", wand(9))
        rueckgaengig.anwenden(self.db, kennung, wand(12).astimezone())
        self.assertEqual(tag_von(self.db).gehen, 9 * 60)

    def test_abgewiesen_laesst_rueckgaengig_offen_nichts_geschrieben(self):
        speichern = routen_zeiten.tag_mit_rueckgaengig
        speichern(self.db, {"datum": TAG.isoformat(), "kommen": "08:00", "gehen": "11:00", "ort": "ho"})
        kennung = self.gemerkt(speichern(self.db, {"datum": TAG.isoformat(), "kommen": "06:00", "gehen": "07:00", "ort": "ho"}))
        self.db.stempel_setzen("ho", wand(10))
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, kennung, wand(12).astimezone())
        self.assertEqual(f.exception.status, 409)
        self.assertEqual((tag_von(self.db).kommen, tag_von(self.db).gehen), (6 * 60, 7 * 60))


class GegenSynchronisieren(unittest.TestCase):
    """Echter Weg: Gerät a bucht 08:00–10:00, auf Gerät b läuft die Uhr seit 09:00; b liest die Sync-Datei von a."""
    def setUp(self):
        """Gerät a bucht 08:00–10:00, auf Gerät b läuft die Uhr seit 09:00; b übernimmt die Sync-Datei von a."""
        self.a, self.b = frisch(geraet="a" * 16), frisch(geraet="b" * 16)
        self.addCleanup(konfig.zuruecksetzen)
        stempeln(self.a, wand(8), wand(10))
        self.b.stempel_setzen("ho", wand(9))
        self.ergebnis = sync.zusammenfuehren(self.b, sync.paket_lesen(sync.paket(self.a)))

    def test_kein_abbruch_kein_verlust(self):
        self.assertGreaterEqual(self.ergebnis["uebernommen"], 1)
        self.assertEqual(tag_von(self.b).ho, 120)
        self.assertIsNotNone(self.b.stempel_lesen())

    def test_gehen_lehnt_doppelte_zeit_ab(self):
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.b, wand(11))
        self.assertEqual(tag_von(self.b).ho, 120)
        self.assertIsNotNone(self.b.stempel_lesen())

    def test_live_nur_die_freien_minuten(self):
        self.assertEqual(stempel.tagesziel(self.b, wand(11), TAG)[1], 60)
        self.assertEqual(stempel.gehen_jetzt(self.b, wand(11), TAG), (180, 0))


class GegenLiveWerte(unittest.TestCase):
    """Prüft, dass die laufende Uhr nur die Minuten zählt, die noch nicht gebucht sind."""
    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def test_uhr_ueber_zwei_gebuchte_stuecke(self):
        """Gebucht 08:00–10:00 und 10:30–11:00, Uhr seit 09:00, jetzt 12:00: neu sind nur 10:00–10:30 und 11:00–12:00."""
        stempeln(self.db, wand(8), wand(10))
        stempeln(self.db, wand(10, 30), wand(11))
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual(stempel.tagesziel(self.db, wand(12), TAG)[1], 90)
        self.assertEqual(stempel.gehen_jetzt(self.db, wand(12), TAG), (240, 0))

    def test_uhr_ganz_in_gebuchter_zeit(self):
        stempeln(self.db, wand(8), wand(12))
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual(stempel.tagesziel(self.db, wand(11), TAG)[1], 0)
        self.assertEqual(stempel.gehen_jetzt(self.db, wand(11), TAG), (240, 0))

    def test_anderer_ort_zaehlt_nur_freie_minuten(self):
        """Gebucht HO 08:00–10:00, Büro-Uhr seit 09:00, jetzt 11:00: Büro bekommt nur 10:00–11:00."""
        stempeln(self.db, wand(8), wand(10))
        self.db.stempel_setzen("dst", wand(9))
        self.assertEqual(stempel.gehen_jetzt(self.db, wand(11), TAG), (120, 60))


# ---- R3: Name der Tagesgrenze und Meldung

GRENZE_TEILE = ("KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE", "kappRegeln", "ZEHN_STUNDEN_MIN", "freigabeGrenze", "grenzeName", "freigabeText")


def js_grenze(aufruf: str, minuten: int) -> str:
    """Ergebnis von aufruf (grenzeName/freigabeText) bei der Tagesgrenze minuten."""
    return js_ausfuehren(GRENZE_TEILE, f"const KONFIG = {json.dumps({'tagesgrenze_an': True, 'tagesgrenze_min': minuten})};", aufruf)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class GegenGrenzeName(unittest.TestCase):
    """Prüft den Namen der Tagesgrenze in der Oberfläche nach dem Stichtag, am Stichtag selbst und ohne Datum."""
    def test_dreiviertel_stunde(self):
        self.assertEqual(js_grenze(f"grenzeName('{NACH_STICHTAG}')", 585), "Tagesgrenze 9:45 h")

    def test_am_stichtag_selbst_gilt_die_einstellung(self):
        self.assertEqual(js_grenze("grenzeName(KAPPZEIT_AB)", 540), "9-Stunden-Grenze")

    def test_ohne_datum_zehn_stunden(self):
        self.assertEqual(js_grenze("grenzeName('')", 540), "10-Stunden-Grenze")


class GegenMeldungPasstZumHaken(unittest.TestCase):
    """Die Meldung beim Speichern nennt den Haken genau so, wie er im Blatt steht (sonst findet man ihn nicht)."""
    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def meldung(self, minuten: int) -> str:
        """Setzt die Tagesgrenze auf minuten, speichert 11 Stunden nach dem Stichtag und liefert die Fehlermeldung."""
        konfig.setzen({"tagesgrenze_min": minuten})
        with self.assertRaises(Fehler) as f:
            routen_zeiten.tag_speichern(frisch(), {"datum": NACH_STICHTAG.isoformat(), "ho": "11:00"})
        return str(f.exception)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_haken_text_gleich(self):
        for minuten in (540, 570, 555):
            with self.subTest(minuten=minuten):
                haken = js_grenze(f"freigabeText('{NACH_STICHTAG}')", minuten)
                self.assertIn(f"„{haken}“", self.meldung(minuten))

    def test_eingetragen_steht_in_der_meldung(self):
        self.assertTrue(self.meldung(540).endswith("Eingetragen wären 11:00."))

    def test_genau_auf_der_grenze_kein_fehler(self):
        konfig.setzen({"tagesgrenze_min": 540})
        self.assertTrue(routen_zeiten.tag_speichern(frisch(), {"datum": NACH_STICHTAG.isoformat(), "ho": "9:00"})["ok"])


class GegenKeinFesterName(unittest.TestCase):
    """Prüft, dass die Stempeluhr keine feste 10-Stunden-Grenze mehr im Code nennt."""
    def test_stempeluhr_nennt_keine_feste_zehn_im_code(self):
        """Außer in Kommentaren steht „10-Stunden-Grenze“ nicht mehr fest im Code der Stempeluhr und des Tagblatts."""
        for datei in ("stempeluhr.js", "bausteine/tagblatt.js"):
            code = [z.split("//")[0] for z in lesen(datei).splitlines()]
            with self.subTest(datei=datei):
                self.assertFalse([z for z in code if "10-Stunden-Grenze" in z or "Über 10 Stunden freigegeben" in z])


# ---- R4: GitHub Pages ohne /api/ablage

def abrufe(host: str, modul_an: bool = True) -> dict:
    """Abrufe von netzAutomatik und danach netzSync (Knopf) auf dem Rechner host; dazu KEINE_ABLAGE danach."""
    js = lesen("app.js")
    vorab = f"""const PLATTFORM = "browser", EIGEN = "/mobil/", location = {{hostname: {json.dumps(host)}}}, liste = [];
let netzLaeuft = false, NETZ = false, KEINE_ABLAGE = false, rueckId = null;
const syncErlaubt = () => true, ohneNetz = () => false, netzFrist = () => undefined, modulAn = () => {json.dumps(modul_an)}, autoLokal = () => true;
const setInterval = () => 0, zurueckGedrosselt = () => {{}}, SYNC_TAKT = 1;
const netzNochmal = () => {{}}, STAFFEL = [], SERVERFEHLER_AB = 500;
let NETZ_NOCHMAL = false, NETZ_EIGENE = "", NETZ_LISTE = ""; const ablageAbgelaufen = () => false, ablageAbdruck = () => "", syncSymbolLaden = async () => {{}}, ABLAGE_ANMELDUNG = "x", ablageListePruefen = () => {{}}, SEITE_TAKT = 1;   // seit 16.12.2026 (Web-Sync)
const fetch = async a => {{ liste.push(a); return {{ok: false, status: 404}}; }};"""
    teile = "\n".join(js_auszug(js, n) for n in ("ABLAGE", "aufPages", "netzSync", "netzAutomatik"))
    prog = f"{vorab}\n{teile}\nnetzAutomatik().then(() => netzSync()).then(() => console.log(JSON.stringify({{liste, KEINE_ABLAGE}})));"
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class GegenPages(unittest.TestCase):
    """Prüft, dass auf GitHub Pages keine Ablage abgefragt wird und nur echte Pages-Namen als Pages gelten."""
    def test_pages_mit_abgeschaltetem_modul_merkt_keine_ablage(self):
        """Auch wenn das Modul aus ist: auf Pages gilt sofort „keine Ablage“, der Knopf fragt danach nicht."""
        self.assertEqual(abrufe("jemand.github.io", modul_an=False), {"liste": [], "KEINE_ABLAGE": True})

    def test_aehnlicher_name_ist_kein_pages(self):
        """github.io nur als Endung des Rechnernamens: „github.io.boese.example“ und „meingithub.io“ sind eigene Server."""
        for host in ("github.io.boese.example", "meingithub.io"):
            with self.subTest(host=host):
                self.assertEqual(abrufe(host)["liste"][0], "../api/ablage")


# ---- R6: Kommentare ohne „Synchronisierung“

R6_DATEIEN = ("app/daten/db.py", "app/daten/db_schema.py", "app/daten/db_pruefung.py", "app/daten/db_sync.py", "app/daten/db_sicherung.py",
              "app/daten/konfig.py", "app/daten/sync.py", "app/daten/stempel.py", "app/daten/sicherung.py",
              "app/daten/rueckgaengig.py", "app/daten/papierkorb.py", "app/kern/regeln.py", "app/kern/zutun.py", "app/server.py",
              "app/routen/routen_ablage.py", "app/routen/routen_zeiten.py")
R6_ZEICHENKETTEN = ("daten/sync.py", "daten/sicherung.py", "kern/zutun.py", "routen/routen_sync.py", "routen/routen_ablage.py", "server.py")

# N5 (Auftrag 12.12.2026): der ganze Code ohne „Synchronisierung“, auch Kommentare in JavaScript, Werkzeuge und Prüfzustände
N5_ORDNER = ("app", "anmeldedienst", "mobil", "werkzeuge")
N5_DATEIEN = ("doku/design_pruefung.js",)
N5_ENDUNGEN = (".py", ".js", ".mjs", ".java", ".kt", ".css", ".html")
N5_UEBERSPRINGEN = {"build", ".gradle", "node_modules", "__pycache__"}


def n5_dateien() -> list:
    """Quelltext-Dateien (relativ zur Wurzel) aus N5_ORDNER und N5_DATEIEN, ohne Bau- und Zwischenordner."""
    dateien = [d for d in N5_DATEIEN if os.path.isfile(os.path.join(WURZEL, d))]
    for ordner in N5_ORDNER:
        for wurzel, unter, namen in os.walk(os.path.join(WURZEL, ordner)):
            unter[:] = [u for u in unter if u not in N5_UEBERSPRINGEN]
            dateien += [os.path.relpath(os.path.join(wurzel, n), WURZEL) for n in namen if n.endswith(N5_ENDUNGEN)]
    return dateien


def kommentare_und_docstrings(pfad: str) -> list:
    """(Zeile, Text) aller Kommentare und Docstrings (Zeichenkette als ganze Anweisung) einer Python-Datei."""
    with open(pfad, encoding="utf-8") as f:
        quelle = f.read()
    treffer, vorher = [], tokenize.NEWLINE
    for t in tokenize.generate_tokens(io.StringIO(quelle).readline):
        if t.type == tokenize.COMMENT or (t.type == tokenize.STRING and vorher in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.NL)):
            treffer.append((t.start[0], t.string))
        if t.type not in (tokenize.COMMENT,):
            vorher = t.type
    return treffer


class GegenSynchronisierenImKommentar(unittest.TestCase):
    """Prüft die Wortwahl „Synchronisieren“ in Kommentaren und Texten und dass das Format der Sync-Datei bleibt."""
    def test_keine_synchronisierung_ausser_als_zitat(self):
        """Kommentare und Docstrings der Dateien des Teams sagen „Synchronisieren“; erlaubt ist das Wort nur als Zitat eines Werts („…“)."""
        funde = []
        for datei in R6_DATEIEN:
            for zeile, text in kommentare_und_docstrings(os.path.join(WURZEL, datei)):
                rest = text.replace("„Synchronisierung“", "")
                if "Synchronisierung" in rest:
                    funde.append(f"{datei}:{zeile}")
        self.assertEqual(funde, [])

    def test_keine_synchronisierung_in_zeichenketten(self):
        """Meldungen, Protokolltexte und die Commit-Nachricht auf GitHub (Zeichenketten ohne Docstrings) sagen „Synchronisieren“ (ab-wortwahl, 01.12.2026)."""
        from test_texte2_debug import python_texte
        funde = [(datei, t) for datei in R6_ZEICHENKETTEN for t in python_texte(datei) if "Synchronisierung" in t]
        self.assertEqual(funde, [])

    def test_kein_synchronisierung_im_ganzen_code(self):
        """N5: Kein Quelltext (App, Werkzeuge, Prüfzustände, auch JavaScript-Kommentare) sagt „Synchronisierung“; erlaubt ist nur das Zitat „…“.
        Der Wiki-Anker in hilfe.js ist klein geschrieben."""
        funde = []
        for datei in n5_dateien():
            with open(os.path.join(WURZEL, datei), encoding="utf-8", errors="replace") as f:
                for nr, zeile in enumerate(f, 1):
                    rest = zeile.replace("„Synchronisierung“", "")
                    if "Synchronisierung" in rest:
                        funde.append(f"{datei}:{nr}")
        self.assertEqual(funde, [])

    def test_schluessel_der_sync_datei_bleiben(self):
        """Das Format der Sync-Datei ist unverändert (alte Geräte lesen es weiter)."""
        d = json.loads(sync.paket(frisch(geraet="c" * 16)))
        self.assertEqual(set(d), {"format", "geraet", "saetze", "angaben"})   # „angaben“ seit 01.12.2026 bewusst ohne Formatsprung: ältere Leser übersehen es


if __name__ == "__main__":
    unittest.main()
