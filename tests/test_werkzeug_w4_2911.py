# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, W4 (Team bildvergleich): leise Änderungen im Feld-Vergleich der Design-Prüfung.
Die Schwellen bleiben 4: Eine ruhigere Aufnahme (Chrome in Software, Zeichnen erst nach fertigem Raster) nahm das flächige Rauschen zwar weg,
ließ aber einzelne Stellen in zwei Varianten (bis 2,71); in einem von zehn Läufen hing Chrome damit beim Bild (Ursache nicht belegt). Beleg und
nächster Schritt: OPTIMIERUNG.md (Offen, W4)."""
import json
import os
import shutil
import subprocess
import unittest

QUELLE = os.path.join(os.path.dirname(__file__), "..", "werkzeuge", "pruefen", "pruef_design.mjs")
ANFANG, ENDE = "// ---- Feld-Vergleich", "// ---- Ende Feld-Vergleich"

# Testbilder (JavaScript, 32 × 32 Pixel RGBA, mittelgrauer Grund ohne Abschneiden an 0 oder 255). rest(p): Rest zweier Aufnahmen desselben
# Stands an einer unruhigen Stelle (gemessen 29.11.2026: Symbol der App bis 1,83, flächig bis 2,56): je Pixel ein Muster ohne Mittel mit
# Spitze 20, je 8-px-Feld ein Mittel von ±2, keine Farbe. aendern(p, groesse, d): das Feld groesse × groesse oben links um d ([r, g, b]) anders.
BILDER = """
const B = 32, H = 32, GRUND = [120, 124, 128];
const grund = () => { const p = new Uint8ClampedArray(B * H * 4); for (let i = 0; i < B * H; i++) p.set([...GRUND, 255], i * 4); return p; };
const rest = p => { const q = Uint8ClampedArray.from(p); for (let y = 0; y < H; y++) for (let x = 0; x < B; x++) {
  const mittel = (Math.floor(y / 8) + Math.floor(x / 8)) % 2 ? 2 : -2, muster = (x + y) % 2 ? 20 : -20, i = (y * B + x) * 4;
  for (let k = 0; k < 3; k++) q[i + k] = p[i + k] + mittel + muster; } return q; };
const aendern = (p, groesse, d) => { const q = Uint8ClampedArray.from(p); for (let y = 0; y < groesse; y++) for (let x = 0; x < groesse; x++)
  for (let k = 0; k < 3; k++) q[(y * B + x) * 4 + k] += d[k]; return q; };
const felder = (a, b) => feldVergleich(a, b, B, H).felder;
"""


class LeiseAenderung(unittest.TestCase):
    """Feld-Vergleich (reine Funktionen aus pruef_design.mjs) mit leisen Änderungen und dem Rest zweier Aufnahmen."""

    @classmethod
    def setUpClass(cls):
        """Liest den Quelltext von pruef_design.mjs für alle Tests der Klasse."""
        with open(QUELLE, encoding="utf-8") as f:
            cls.quelle = f.read()

    def felder(self, ausdruck):
        """Zahl der abweichenden Felder für ausdruck (JavaScript mit den Testbildern aus BILDER und dem Block Feld-Vergleich)."""
        block = self.quelle[self.quelle.index(ANFANG):self.quelle.index(ENDE)]
        aus = subprocess.run([shutil.which("node"), "-e", f"{block}\n{BILDER}\nconsole.log(JSON.stringify({ausdruck}));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_ruhige_paare_ohne_feld(self):
        """Gleiche Bilder und der Rest an einer unruhigen Stelle: kein Feld weicht ab."""
        self.assertEqual(self.felder("felder(grund(), grund())"), 0)
        self.assertEqual(self.felder("felder(grund(), rest(grund()))"), 0)

    def test_leise_farbaenderung_wird_rot(self):
        """Ein Feld um 6 Helligkeitsstufen heller oder dunkler und eine leise Farbverschiebung (Rot +7, Blau -7: Farbmittel 4,7) sind
        Abweichungen, ohne Rest und über dem Rest in Richtung der Änderung (Feld oben links: Rest -2). Gegen den Rest in Gegenrichtung
        bleibt bei Schwelle 4 nur 4 übrig: kein Befund, offen (Modul-Docstring)."""
        faelle = {"hell +6": "aendern(grund(), 8, [6, 6, 6])", "dunkel -6 ohne Rest": "aendern(grund(), 8, [-6, -6, -6])",
                  "Farbe Rot +7 Blau -7": "aendern(grund(), 16, [7, 0, -7])"}
        for name, neu in faelle.items():
            with self.subTest(name):
                self.assertGreater(self.felder(f"felder(grund(), {neu})"), 0)
        for name, neu in {"hell +6": "aendern(grund(), 8, [6, 6, 6])", "Farbe Rot +7 Blau -7": "aendern(grund(), 16, [7, 0, -7])"}.items():
            with self.subTest(f"{name} über dem Rest"):
                self.assertGreater(self.felder(f"felder(rest(grund()), {neu})"), 0)


if __name__ == "__main__":
    unittest.main()
