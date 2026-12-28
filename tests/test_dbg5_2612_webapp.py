# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Durchgang 5 der Fehlersuche Web-App (26.12.2026): kleine Node-Tests mit erfundenen Helfern statt DOM.
(a) Wiederherstellen: Die Meldung zur vorigen Datei verschwindet, sobald eine neue Datei gewählt wird.
(b) QR-Code lesen: Ein Text, der kein Kopplungs-Code ist, und der Ablauf der Zeit melden sich sofort statt still."""
import json
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import lesen  # noqa: E402
from test_sync_web_1612 import funktion, lauf, zeile  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


class DateiWahlLoeschtAlteMeldung(unittest.TestCase):
    """Wiederherstellen: eine neue Dateiwahl räumt die Fehlermeldung der vorigen Datei weg."""

    @MIT_NODE
    def test_neue_datei_leert_die_fehlermeldung(self):
        s = lesen("seiten/sicherung.js")
        r = lauf("const felder = {'#wh-fehler': {innerHTML: '<div>Die Datei ist keine Datenbank-Sicherung</div>'}, '#wh-name': {}};",
                 "const $ = s => felder[s]; const WH_ZSICH = '.zsich'; const DATUM_BINDESTRICH = /(\\d{4}-\\d\\d)-/g;",
                 "const document = {querySelectorAll: () => []};",
                 "const istZsich = () => false;", funktion(s, "dateiNameZeigen"),
                 "dateiNameZeigen('', {files: [{name: 'neu.db'}]});",
                 "console.log(JSON.stringify({fehler: felder['#wh-fehler'].innerHTML, name: felder['#wh-name'].textContent}));")
        self.assertEqual(r, {"fehler": "", "name": "neu.db"})


class SyncDateiNochmalWaehlen(unittest.TestCase):
    """Sync-Datei einlesen: Die Auswahl wird vor dem Öffnen geleert, sonst löst dieselbe Datei nach einem Passwortfehler kein change mehr aus."""

    @MIT_NODE
    def test_auswahl_wird_vor_dem_oeffnen_geleert(self):
        s = lesen("seiten/sync.js")
        r = lauf("const feld = {value: 'alt.zsich', click() { aufruf.push(this.value); }}; const aufruf = [];",
                 "const $ = () => feld;", funktion(s, "syncDateiWaehlen"), "syncDateiWaehlen();",
                 "console.log(JSON.stringify({aufruf}));")
        self.assertEqual(r, {"aufruf": [""]})


class QrLesenMeldet(unittest.TestCase):
    """syncScannen: falscher QR-Text und Zeitablauf enden mit Meldung, nicht still nach 60 s."""

    def programm(self, qr_text, zeit_schritt):
        """Lässt syncScannen mit Attrappen laufen; qr_text ist, was die Hülle liest, zeit_schritt die Millisekunden je Date.now-Aufruf."""
        s = lesen("seiten/sync.js")
        return lauf("let jetzt = 1000; const Date = {now: () => (jetzt += %d)};" % zeit_schritt,
                    "const setTimeout = f => f();",
                    "const box = {innerHTML: ''}; const syncBox = () => box; const meldung = t => '[' + t + ']';",
                    "const video = {hidden: true, videoWidth: 4, videoHeight: 4, play: async () => {}};",
                    "const stift = {drawImage() {}, getImageData: () => ({data: new Uint8Array(4 * 16)})};",
                    "const canvas = {getContext: () => stift};",
                    "const $ = s => s === '#sync-video' ? video : {value: ''};",
                    "const document = {createElement: () => canvas};",
                    "const strom = {getTracks: () => [{stop() {}}]};",
                    "const navigator = {mediaDevices: {getUserMedia: async () => strom}};",
                    "const window = {ZeiterfassungHuelle: {qrLesen: () => %s}};" % json.dumps(qr_text),
                    "let koppelt = 0; const syncKoppelnAnnehmen = () => { koppelt++; };",
                    zeile(s, "const SCAN_FALSCH"), zeile(s, "const SCAN_ZEIT"), funktion(s, "scanStop"), "let scanStrom = null;",
                    funktion(s, "syncScannen"),
                    "await syncScannen();",
                    "console.log(JSON.stringify({meldung: box.innerHTML, koppelt, kamera: scanStrom === null}));")

    @MIT_NODE
    def test_falscher_text_meldet_sofort(self):
        r = self.programm("hallo", 10)
        self.assertEqual(r["koppelt"], 0)
        self.assertIn("kein Code", r["meldung"])
        self.assertTrue(r["kamera"])

    @MIT_NODE
    def test_ablauf_der_zeit_meldet(self):
        r = self.programm("", 30000)
        self.assertIn("kein Code", r["meldung"])
        self.assertTrue(r["kamera"])

    @MIT_NODE
    def test_guter_code_koppelt_ohne_meldung(self):
        r = self.programm("ABCD-EFGH-IJKL-MNOP", 10)
        self.assertEqual((r["koppelt"], r["meldung"]), (1, ""))


if __name__ == "__main__":
    unittest.main()
