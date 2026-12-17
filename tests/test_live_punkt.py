# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Live-Zeichen im Kopf der Übersicht (Auftrag Z4, Entscheidung des Entwicklers 14.12.2026).

Läuft die Stempeluhr seit heute, steht neben dem Titel der Seite start ein dezenter, pulsierender Punkt mit „zählt live mit“ (bis 16.12.2026 „läuft mit“); ohne laufende Uhr nichts.
Das Ein- und Ausblenden (livePunktLaufend) läuft in Node mit erfundenem Element; Kopf, Stile und Hilfe prüfen Ausschnitte des Quelltexts.
Lage, Kontrast und ganze Pixel misst die Design-Prüfung (Zustände start/live-punkt-laeuft und start/live-punkt-aus)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
ZUSTAENDE = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen", "zustaende", "start.mjs")
VORLESEN = "Werte laufen mit der Uhr mit"
SICHTBAR = "zählt live mit"
CSS_ANFANG = "/* Live-Zeichen im Kopf"            # eigener Block in seiten/start.css


def schalten(laeufe: list) -> dict:
    """Ruft livePunktLaufend in Node je Wert aus laeufe (stempelHeute) einmal auf. Rückgabe: hidden je Schritt und Zahl der Schreibzugriffe."""
    js = lesen("stempeluhr.js")
    prog = "\n".join([
        "let SCHREIBEN = 0, H = true, LAEUFT = false;",
        "const p = {get hidden() { return H; }, set hidden(v) { SCHREIBEN++; H = v; }};",
        "const $ = s => s === '#live-punkt' ? p : null, stempelHeute = () => LAEUFT;",
        block(js, "function livePunktLaufend("),
        f"const aus = []; for (const l of {json.dumps(laeufe)}) {{ LAEUFT = l; livePunktLaufend(); aus.push(H); }}",
        "console.log(JSON.stringify({aus, schreiben: SCHREIBEN}));"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class Schalten(unittest.TestCase):
    """Der Punkt folgt der Uhr und wird nur bei einer Änderung geschrieben (Sekundentakt)."""

    def test_erscheint_und_verschwindet(self):
        self.assertEqual(schalten([True, False])["aus"], [False, True])

    def test_schreibt_nur_bei_aenderung(self):
        e = schalten([True, True, True, False, False])
        self.assertEqual(e["schreiben"], 2)

    def test_ohne_uhr_bleibt_er_weg_ohne_schreiben(self):
        self.assertEqual(schalten([False, False]), {"aus": [True, True], "schreiben": 0})


class Aufbau(unittest.TestCase):
    """Kopf, Takt, Stile, Hilfe und Zustände der Design-Prüfung."""

    def test_kopf_neben_titel_ab_werk_verborgen(self):
        kopf = re.search(r'<div class="titel-allein">.*?</div>', lesen("index.html"), re.S).group(0)
        punkt = re.search(r'<span id="live-punkt"[^>]*>', kopf)
        self.assertIsNotNone(punkt, "Punkt fehlt neben dem Titel")
        self.assertIn(" hidden", punkt.group(0))
        self.assertIn(f'<span class="sr">{VORLESEN}</span>', kopf)
        self.assertIn(SICHTBAR, kopf)
        self.assertNotIn("aria-live", kopf)
        self.assertNotIn('role="status"', kopf)

    def test_takt_haelt_den_punkt_aktuell(self):
        self.assertIn("livePunktLaufend();", block(lesen("stempeluhr.js"), "function gleitzeitLaufend("))

    def test_stile_nur_auf_start_mit_token(self):
        css = lesen("seiten/start.css")
        teil = css[css.index(CSS_ANFANG):]
        self.assertIn("body[data-seite=start]", teil)
        self.assertIn("animation:puls", teil)
        self.assertIn("var(--ok", teil)
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b(?![-\w])", re.sub(r"#live-punkt", "", teil)), "Farbe ohne Token")
        self.assertNotIn("@media print", teil, "Druck gehört in den einen Block von grundlage.css")

    def test_im_druck_aus(self):
        druck = lesen("grundlage.css").split("@media print", 1)[1]
        self.assertIn(",#live-punkt{display:none!important}", druck)

    def test_hilfe_nennt_den_punkt(self):
        """Genau ein kurzer Satz der Hilfe beschreibt den Punkt: nur bei Uhr seit heute (stempelHeute), Lage beim Titel, Bedeutung."""
        zeilen = [z for z in lesen("seiten/hilfe.js").splitlines() if "„zählt live mit“" in z]
        self.assertEqual(len(zeilen), 1, "Punkt mehrfach oder gar nicht in der Hilfe beschrieben")
        self.assertIn("uebersicht_karten:", zeilen[0])
        self.assertIn("Läuft die Uhr seit heute, steht beim Titel ein kleiner pulsierender Punkt „zählt live mit“", zeilen[0])
        self.assertIn("Die Zahlen der Seite zählen dann mit der Uhr mit, ebenso auf den Seiten Woche, Monat und Jahr.</li>[[/]]", zeilen[0])
        self.assertNotIn("bei laufender Uhr steht beim Titel", zeilen[0], "Punkt fehlt bei Uhr über Mitternacht")

    def test_zustaende_der_design_pruefung(self):
        with open(ZUSTAENDE, encoding="utf-8") as f:
            z = f.read()
        for name in ("start/live-punkt-laeuft", "start/live-punkt-aus"):
            self.assertIn(f'["{name}", "start"', z)


if __name__ == "__main__":
    unittest.main()
