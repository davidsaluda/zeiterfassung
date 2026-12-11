# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Abdeckung der Design-Prüfung (Debugging 29.11.2026, Team designabdeckung), unabhängig vom Team geschrieben.

Geprüft ohne Chrome über pruef_design.mjs --liste und pruef_design.py: Akzent-Zwillinge nur in den Akzente-Kombinationen und ohne
Bilder, der Schalter --gate-bilder ändert nur die Bilder (nie die Auswahl der Zustände), Sonder-Kombinationen nehmen nie Bilder auf,
nur die Gate-Breiten legen fehlende Referenzen selbst an (375 und 1280 px melden weiter „Referenz fehlt“)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MJS = os.path.join(HIER, "werkzeuge", "pruefen", "pruef_design.mjs")
sys.path.insert(0, HIER)
try:
    import pruef_design
except ImportError:                                                # fehlt in der Weitergabe-Kopie
    pruef_design = None
NODE = shutil.which("node")
OHNE_NODE = not os.path.exists(MJS) or not NODE
STANDARD = re.compile(r"(handy|web)-\d+-dunkel")             # gewöhnliche Kombinationen ohne Zusatz
# Akzent-Zwillinge entfielen am 10.12.2026 (Entscheidung des Entwicklers: nur Dunkel, Standard-Akzent; tests/test_design_nur_dunkel_1012.py).


def liste(*argumente) -> dict:
    """pruef_design.mjs --liste mit den Argumenten (ohne Chrome). -> JSON der Ausgabe."""
    aus = subprocess.run([NODE, MJS, "--liste", *argumente], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout)


@unittest.skipIf(OHNE_NODE, "nur im Quellprojekt mit Node")
class GateBilderSchalter(unittest.TestCase):
    """--gate-bilder schaltet nur Bilder bei 390, 430, 768 und 1920 px zu, nichts sonst."""

    def test_auswahl_der_zustaende_bleibt_gleich(self):
        """Je Kombination dieselben Zustände mit und ohne Schalter (nur das Bild kommt dazu)."""
        ohne = {k["name"]: (k["gewaehlt"], k["alle"]) for k in liste()["kombis"]}
        mit = {k["name"]: (k["gewaehlt"], k["alle"]) for k in liste("--gate-bilder")["kombis"]}
        self.assertEqual(ohne, mit)

    def test_sonder_kombinationen_nie_mit_bildern(self):
        """Quer, Tastatur, Schrift, Zoom, Fensterhöhe, Glas, Bewegung und Druck nehmen auch im Gate keine Bilder auf."""
        mit_bild = [k["name"] for k in liste("--gate-bilder")["kombis"] if k["bilder"] and not STANDARD.fullmatch(k["name"])]
        self.assertEqual(mit_bild, [])

    def test_360_px_auch_im_gate_ohne_bilder(self):
        """Die kleinste Breite 360 px bleibt ohne Bilder (nicht Teil der Entscheidung)."""
        b = {k["name"]: k["bilder"] for k in liste("--gate-bilder")["kombis"]}
        self.assertFalse(b["handy-360-dunkel"])

    def test_nichts_beobachtet_im_gate(self):
        """Auch im Gate beobachtet keine Kombination: Schrift 200 % meldet Befunde, 288 px gibt es nicht (Runde 2, WCAG 1.4.4 und 1.4.10)."""
        k = {k["name"]: k.get("beobachten", False) for k in liste("--gate-bilder")["kombis"]}
        self.assertEqual(sorted(n for n, b in k.items() if b), [])
        self.assertNotIn("handy-288-zoom130-dunkel", k)

def gate_bild(name: str, schalter: bool) -> bool:
    """Führt gateBild aus pruef_design.mjs in Node aus (die zwei Zeilen der Definition, hat() liefert schalter). -> ob der Lauf
    für das Bild name eine fehlende Referenz selbst anlegt."""
    with open(MJS, encoding="utf-8") as f:
        quelle = f.read()
    zeilen = [z for z in quelle.splitlines() if z.startswith("const GATE_BILDER =") or z.startswith("const gateBild =")]
    skript = f"const hat = () => {json.dumps(schalter)};\n" + "\n".join(zeilen) + f"\nprocess.stdout.write(String(gateBild({json.dumps(name)})));"
    aus = subprocess.run([NODE, "-e", skript], capture_output=True, text=True, timeout=30, check=True)
    return aus.stdout == "true"


@unittest.skipIf(OHNE_NODE, "nur im Quellprojekt mit Node")
class ReferenzNurFuerGateBreiten(unittest.TestCase):
    """Eine fehlende Referenz legt das Gate nur bei den Gate-Breiten selbst an; bei 375 und 1280 px bleibt es ein Befund."""

    def test_gate_breiten_mit_schalter(self):
        """390, 430, 768 und 1920 px, hell und dunkel: Referenz wird angelegt."""
        for b in ("handy-390", "handy-430", "handy-768", "web-1920"):
            for farbe in ("hell", "dunkel"):
                with self.subTest(b=b, farbe=farbe):
                    self.assertTrue(gate_bild(f"{b}-{farbe}--leer/start.jpg", True))

    def test_ohne_schalter_nie(self):
        """Ohne --gate-bilder legt kein Lauf eine Referenz selbst an, auch nicht bei 390 px."""
        self.assertFalse(gate_bild("handy-390-dunkel--leer/start.jpg", False))

    def test_standard_breiten_nie_auch_im_gate(self):
        """375, 360 und 1280 px legen auch im Gate keine Referenz an (sonst verschwände der Befund „Referenz fehlt“)."""
        for name in ("handy-375-dunkel--leer/start.jpg", "web-1280-hell--leer/start.jpg", "handy-360-dunkel--fusszeile.jpg",
                     "handy-3900-dunkel--x.jpg", "web-19200-hell--x.jpg"):
            with self.subTest(name):
                self.assertFalse(gate_bild(name, True))


@unittest.skipIf(pruef_design is None or OHNE_NODE, "nur im Quellprojekt mit Node")
class GateAuswahl(unittest.TestCase):
    """pruef_design.py --gate: GATE wird ersetzt, GATE_BILDER kommt immer dazu, auch wenn keine Seite voll läuft."""

    def auswahl(self, dateien, argumente=None) -> list:
        """_gate_auswaehlen mit festen Zuständen und geänderten Dateien dateien. -> Argumente an pruef_design.mjs."""
        with mock.patch.object(pruef_design, "_liste", return_value={"zustaende": {"urlaub": "urlaub", "start": "start"}}), \
                mock.patch.object(pruef_design, "geaenderte_dateien", return_value=dateien), mock.patch("builtins.print"):
            return pruef_design._gate_auswaehlen("node", argumente or [pruef_design.GATE])

    def test_keine_seite_betroffen(self):
        """Keine geänderte Datei: VOLL mit VOLL_KEINE und trotzdem GATE_BILDER."""
        a = self.auswahl([])
        self.assertIn(pruef_design.GATE_BILDER, a)
        self.assertEqual(a[a.index(pruef_design.VOLL) + 1], pruef_design.VOLL_KEINE)

    def test_gate_selbst_geht_nicht_an_mjs(self):
        """Der Schalter --gate kennt pruef_design.mjs nicht: er fehlt in der Ausgabe, andere Schalter bleiben."""
        a = self.auswahl(None, [pruef_design.GATE, "--ohne-bildbefund"])
        self.assertNotIn(pruef_design.GATE, a)
        self.assertIn("--ohne-bildbefund", a)
        self.assertIn(pruef_design.GATE_BILDER, a)

    def test_gate_bilder_auch_ohne_gate_erlaubt(self):
        """Der Schalter allein ist ein bekannter Schalter ohne Wert (kein Abbruch der Anleitung)."""
        self.assertIn(pruef_design.GATE_BILDER, pruef_design.SCHALTER)
        self.assertNotIn(pruef_design.GATE_BILDER, pruef_design.GATE_FREMD)


if __name__ == "__main__":
    unittest.main()
