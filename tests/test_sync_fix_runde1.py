# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, syncfix Runde 1: Format der eigenen Datei je Ziel gemerkt, letzter Sync der Web-App meldet
auch ab, wenn die Ablage erst beim letzten Lauf als fehlend erkannt wird oder kein Passwort da ist. Wegwerf-Ordner, Test-Passwort."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from daten import sicherung, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from routen.ziele import eigene_ablage  # noqa: E402
from webtext import block, lesen  # noqa: E402

PW = "Testpasswort-2033"
TAG = date(2033, 5, 2)
NEUES_FORMAT = sicherung.FORMAT + 1


class FormatJeZiel(unittest.TestCase):
    """Nach einem Formatwechsel legt das Gerät seine Datei in jedem Ziel neu ab, nicht nur im ersten."""

    def setUp(self):
        """Senkt die Schlüssel-Runden und legt ein Gerät mit Passwort, einem Tag und einem Wolken-Ziel an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.o = os.path.join(self.t, "a")
        os.makedirs(self.o)
        self.db = Db(os.path.join(self.o, "z.db"), sicherung.geraet_lesen(self.o)["geraet"])
        sicherung.passwort_setzen(self.o, PW)
        self.db.tag_setzen(TAG, 60, 0, "", "")
        self.wolke = sicherung.OrdnerZiel(os.path.join(self.t, "wolke"), "drive")
        self.eigene = sicherung.sync_name(sicherung.geraet_lesen(self.o)["geraet"])

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def beide(self):
        """Ein Lauf wie „Jetzt synchronisieren“: Cloud-Ordner, dann eigene Ablage."""
        for ziel in (self.wolke, eigene_ablage(self.o)):
            sync.synchronisieren(self.db, self.o, ziel, PW)

    def format_in(self, ordner: str) -> int:
        """Format der eigenen Datei, wie sie im Ordner liegt (roher Kopf: kopf_lesen kennt das erfundene Format nicht)."""
        with open(os.path.join(ordner, self.eigene), "rb") as f:
            return sicherung.KOPF.unpack_from(f.read())[1]

    def test_formatwechsel_erreicht_beide_ziele(self):
        self.beide()
        with unittest.mock.patch.object(sicherung, "FORMAT", NEUES_FORMAT):
            self.beide()
        self.assertEqual(self.format_in(self.wolke.ordner), NEUES_FORMAT)
        self.assertEqual(self.format_in(eigene_ablage(self.o).ordner), NEUES_FORMAT)

    def test_ohne_wechsel_kein_neuer_upload(self):
        self.beide()
        pfade = [os.path.join(o, self.eigene) for o in (self.wolke.ordner, eigene_ablage(self.o).ordner)]
        vorher = [os.stat(p).st_mtime_ns for p in pfade]
        self.beide()
        self.assertEqual([os.stat(p).st_mtime_ns for p in pfade], vorher)


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def letzter_lauf(passwort: bool, netz: str = "null") -> list:
    """letzterSync (grundlage.js) in Node, ohne GitHub; api und netzSync nachgebaut. passwort: Antwort von GET /abgleich.
    netz: JS-Ausdruck als Rückgabe von netzSync. Rückgabe: Pfade der api-Aufrufe."""
    js = lesen("grundlage.js")
    zeilen = [z for z in js.splitlines() if z.startswith(("const syncOk", "const syncErlaubt"))]
    prog = "\n".join([
        "const PLATTFORM = 'browser', EIGEN = '/mobil/', document = {hidden: false}; let KEINE_ABLAGE = false, LETZTER_OFFEN = false, NETZ = false; const AUFRUFE = [];",
        "const modulAn = () => false, autoLokal = () => true, ohneNetz = () => false, syncSymbol = () => {}, neuZeichnen = () => {};",
        f"async function api(m, p) {{ AUFRUFE.push(p); if (p === '/abgleich') return {{github: false, passwort: {json.dumps(passwort)}}}; return {{}}; }}",
        f"async function netzSync() {{ return {netz}; }}",
        "const githubNochmal = () => {}, netzNochmal = () => {}, STAFFEL = [], SERVERFEHLER_AB = 500;",   # Debugging 29.11.2026 (syncwdh): Staffel nach Fehlschlag
        *zeilen, block(js, "async function githubSync("), block(js, "async function letzterSync("),
        "(async () => { await letzterSync(); console.log(JSON.stringify(AUFRUFE)); })();"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class LetzterSyncOhnePasswort(unittest.TestCase):
    """Ohne Passwort gibt es in der Ablage nichts zu melden: Abmelden wie ohne Ablage, sonst bliebe „letzter offen“ für immer."""

    def test_ohne_passwort_meldet_ab(self):
        self.assertIn("/abgleich/abmelden", letzter_lauf(False))

    def test_mit_passwort_und_ohne_ablage_erreicht_meldet_nicht_ab(self):
        self.assertNotIn("/abgleich/abmelden", letzter_lauf(True))


def nachholen_lauf(offen: bool, modul_an: bool = False, aufruf: str = "netzZurueck()", rueck: bool = False, pages: bool = False) -> list:
    """Befund 163: netzZurueck und syncStart (grundlage.js) der Web-App in Node mit dem echten letzterSync; api nachgebaut. offen: letzter_offen
    im Stand, modul_an: Modul „Synchronisieren“. aufruf: JS-Ausdruck (Promise oder Wert). Rückgabe: Pfade der api-Aufrufe."""
    js = lesen("grundlage.js")
    zeilen = [z for z in js.splitlines() if z.startswith(("const syncOk", "const syncErlaubt"))]
    prog = "\n".join([
        "const PLATTFORM = 'browser', EIGEN = '/mobil/', document = {hidden: false, addEventListener() {}}; let KEINE_ABLAGE = false, LETZTER_OFFEN = false, NETZ = false, STAND, KONFLIKTE = 0, ZURUECK_ZULETZT = 0; const AUFRUFE = [];",
        f"const rueckId = {json.dumps('a' * 16 if rueck else None)}, aufPages = () => {json.dumps(pages)};",
        f"const modulAn = () => {json.dumps(modul_an)}, autoLokal = () => true, ohneNetz = () => false, syncSymbol = () => {{}}, neuZeichnen = () => {{}}, seitenName = () => '', zeigen = () => {{}};",
        f"async function api(m, p) {{ AUFRUFE.push(p); if (p === '/abgleich') return {{github: false, passwort: false, konflikte: [], letzter_offen: {json.dumps(offen)}}}; return {{}}; }}",
        "async function netzSync() { AUFRUFE.push(KEINE_ABLAGE ? 'ohne-ablage' : 'ablage'); return null; }",
        "const githubNochmal = () => {}, netzNochmal = () => {}, STAFFEL = [], SERVERFEHLER_AB = 500; let GITHUB_AUTO = null, AUSSTEHEND = false;",
        *zeilen, block(js, "async function githubSync("), block(js, "function githubAutomatisch("), block(js, "async function letzterSync("), block(js, "async function letzterNachholen("),
        block(js, "function netzZurueck("), block(js, "async function syncStart("),
        f"(async () => {{ await {aufruf}; await new Promise(r => setTimeout(r, 0)); console.log(JSON.stringify(AUFRUFE)); }})();"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class LetzterSyncNachholen(unittest.TestCase):
    """Befund 163: Scheiterte der letzte Sync beim Abschalten (offline), holt die Web-App ihn beim Start und bei „online“ einmal nach."""

    def test_netz_zurueck_holt_nach(self):
        self.assertEqual(nachholen_lauf(True).count("/abgleich/abmelden"), 1)

    def test_start_holt_nach(self):
        self.assertEqual(nachholen_lauf(True, aufruf="syncStart()").count("/abgleich/abmelden"), 1)

    def test_start_und_netz_zugleich_nur_einmal(self):
        self.assertEqual(nachholen_lauf(True, aufruf="Promise.all([syncStart(), netzZurueck()])").count("/abgleich/abmelden"), 1)

    def test_nichts_offen(self):
        self.assertNotIn("/abgleich/abmelden", nachholen_lauf(False))

    def test_nicht_bei_offenem_rueckgaengig(self):
        """Der letzte Sync schickt /abgleich/jetzt ohne „automatik“ und verwürfe ein offenes Rückgängig: dann warten wie der Takt."""
        self.assertEqual(nachholen_lauf(True, rueck=True), [])

    def test_auf_pages_ohne_ablage(self):
        """GitHub Pages hat keine Ablage: nicht danach fragen (sonst 404 in der Konsole), wie netzAutomatik."""
        aufrufe = nachholen_lauf(True, aufruf="syncStart()", pages=True)
        self.assertNotIn("ablage", aufrufe)
        self.assertIn("/abgleich/abmelden", aufrufe)

    def test_modul_an(self):
        self.assertNotIn("/abgleich/abmelden", nachholen_lauf(True, modul_an=True))


if __name__ == "__main__":
    unittest.main()
