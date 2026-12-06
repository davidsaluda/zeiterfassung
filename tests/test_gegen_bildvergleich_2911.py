# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu W4 (Team bildvergleich, 29.11.2026): Feld-Vergleich der Design-Prüfung (Block „Feld-Vergleich“ in
werkzeuge/pruefen/pruef_design.mjs) unabhängig vom Team-Test geprüft.

Geprüft: Schwellen genau an der Grenze, Rand-Felder bei Maßen, die kein Vielfaches von 8 oder 16 sind, ein einzelnes Pixel,
Kasten um die Abweichung, Farbe ohne Helligkeit, gleiches Mittel mit anderer Struktur, die Höhen-/Breitenregel (bildAnders)
und dass der Browser-Vergleich (__bild) denselben Block mit denselben Schwellen einsetzt.
Zählregeln (Jahreswechsel, Schaltjahr, Feiertage, Teilzeit, Mitternacht) und Routen sind von W4 nicht berührt: kein Gegentest dafür."""
import json
import os
import re
import shutil
import subprocess
import unittest

QUELLE = os.path.join(os.path.dirname(__file__), "..", "werkzeuge", "pruefen", "pruef_design.mjs")
ANFANG, ENDE = "// ---- Feld-Vergleich", "// ---- Ende Feld-Vergleich"

# Testbilder (RGBA, mittelgrauer Grund ohne Abschneiden). flaeche(w, h, x0, y0, x1, y1, d): Rechteck [x0, x1) × [y0, y1) um d = [r, g, b]
# verschoben. vergleich(a, b, w, h): Ergebnis von feldVergleich.
HELFER = """
const GRUND = [120, 124, 128];
const grund = (w, h) => { const p = new Uint8ClampedArray(w * h * 4); for (let i = 0; i < w * h; i++) p.set([...GRUND, 255], i * 4); return p; };
const flaeche = (w, h, x0, y0, x1, y1, d) => { const q = grund(w, h); for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++)
  for (let k = 0; k < 3; k++) q[(y * w + x) * 4 + k] += d[k]; return q; };
const vergleich = (a, b, w, h) => feldVergleich(a, b, w, h);
"""


def node():
    """Pfad zu node; ohne node wird die Klasse übersprungen."""
    return shutil.which("node")


@unittest.skipUnless(node(), "node fehlt")
class FeldVergleichGrenzen(unittest.TestCase):
    """Schwellen, Rand-Felder und Kasten des Feld-Vergleichs."""

    @classmethod
    def setUpClass(cls):
        """Liest den Quelltext des Bildvergleichs und daraus den Block des Feld-Vergleichs."""
        with open(QUELLE, encoding="utf-8") as f:
            cls.quelle = f.read()
        cls.block = cls.quelle[cls.quelle.index(ANFANG):cls.quelle.index(ENDE)]

    def js(self, ausdruck):
        """Wert von ausdruck (JavaScript mit dem Block Feld-Vergleich und HELFER), als JSON zurückgelesen."""
        aus = subprocess.run([node(), "-e", f"{self.block}\n{HELFER}\nconsole.log(JSON.stringify({ausdruck}));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_schwellen_sind_vier(self):
        """Die Schwellen bleiben 4 (Bericht W4: keine Lockerung, keine Verschärfung ohne neuen Auftrag)."""
        self.assertEqual(self.js("[HELL_MITTEL, FARBE_MITTEL, FELD, FARBFELD]"), [4, 4, 8, 16])

    def test_gleiche_bilder_ohne_feld(self):
        """Zwei gleiche Bilder: 0 Felder, Anteil 0."""
        v = self.js("vergleich(grund(32, 32), grund(32, 32), 32, 32)")
        self.assertEqual((v["felder"], v["anteil"]), (0, 0))

    def test_grau_genau_vier_ist_kein_befund(self):
        """Ein Feld um genau 4 Grau-Stufen: Helligkeit 4 liegt nicht über der Schwelle (Grenze „über 4“)."""
        self.assertEqual(self.js("vergleich(grund(32, 32), flaeche(32, 32, 0, 0, 8, 8, [4, 4, 4]), 32, 32).felder"), 0)

    def test_grau_fuenf_ist_ein_feld(self):
        """Ein Feld um 5 Grau-Stufen: genau dieses eine Feld weicht ab, Kasten genau um das Feld."""
        v = self.js("vergleich(grund(32, 32), flaeche(32, 32, 8, 16, 16, 24, [5, 5, 5]), 32, 32)")
        self.assertEqual(v["felder"], 1)
        self.assertEqual(v["kasten"], [8, 16, 16, 24])

    def test_sechs_dunkler_in_jeder_ecke(self):
        """−6 Helligkeit wird in jeder Ecke eines 48 × 40-Bilds erkannt (kein Feld wird übersprungen)."""
        for x0, y0 in [(0, 0), (40, 0), (0, 32), (40, 32)]:
            with self.subTest(ecke=(x0, y0)):
                self.assertEqual(self.js(f"vergleich(grund(48, 40), flaeche(48, 40, {x0}, {y0}, {x0 + 8}, {y0 + 8}, [-6, -6, -6]), 48, 40).felder"), 1)

    def test_randstreifen_bei_krummer_breite(self):
        """Breite 20 (kein Vielfaches von 8): ein 4 px schmaler Rand-Streifen um +6 ist ein Feld; das Mittel zählt nur echte Pixel."""
        self.assertEqual(self.js("vergleich(grund(20, 20), flaeche(20, 20, 16, 0, 20, 8, [6, 6, 6]), 20, 20).felder"), 1)

    def test_ein_pixel_bild(self):
        """Ein Bild aus einem Pixel: gleich 0 Felder, um 10 heller 1 Feld (kein Teilen durch 0)."""
        self.assertEqual(self.js("vergleich(grund(1, 1), grund(1, 1), 1, 1).felder"), 0)
        self.assertEqual(self.js("vergleich(grund(1, 1), flaeche(1, 1, 0, 0, 1, 1, [10, 10, 10]), 1, 1).felder"), 1)

    def test_farbe_ohne_helligkeit_wird_rot(self):
        """Rot +12, Grün −6, Blau 0 (Helligkeit fast gleich) über ein 16-px-Farbfeld: Farbe allein meldet die Abweichung."""
        hell = self.js("(()=>{const d=[12,-6,0]; return YCC[0][0]*d[0]+YCC[0][1]*d[1]+YCC[0][2]*d[2];})()")
        self.assertLess(abs(hell), 4)
        self.assertGreater(self.js("vergleich(grund(32, 32), flaeche(32, 32, 0, 0, 16, 16, [12, -6, 0]), 32, 32).felder"), 0)

    def test_farbe_auf_kleiner_flaeche_verduennt(self):
        """Grenze, wie dokumentiert: Farbe wird je 16-px-Feld gemittelt; Rot +7/Blau −7 auf nur 8 × 8 px (ein Viertel) bleibt unter 4."""
        self.assertEqual(self.js("vergleich(grund(32, 32), flaeche(32, 32, 0, 0, 8, 8, [7, 0, -7]), 32, 32).felder"), 0)

    def test_gleiches_mittel_andere_struktur(self):
        """Feld halb +60, halb −60 (Mittel 0): Spitze und Betragsmittel melden es trotzdem (andere Ziffer gleicher Breite)."""
        ausdruck = ("(()=>{const q=grund(16,8); for(let y=0;y<8;y++) for(let x=0;x<8;x++) for(let k=0;k<3;k++) q[(y*16+x)*4+k]+=x<4?60:-60;"
                    " return vergleich(grund(16,8), q, 16, 8);})()")
        v = self.js(ausdruck)
        self.assertEqual(v["felder"], 1)
        self.assertEqual(v["kasten"], [0, 0, 8, 8])

    def test_kasten_umfasst_zwei_entfernte_felder(self):
        """Zwei abweichende Felder an entgegengesetzten Ecken: Kasten über beide, Anteil 2 von 16."""
        ausdruck = ("(()=>{const q=flaeche(32,32,0,0,8,8,[9,9,9]); for(let y=24;y<32;y++) for(let x=24;x<32;x++) for(let k=0;k<3;k++)"
                    " q[(y*32+x)*4+k]+=9; return vergleich(grund(32,32), q, 32, 32);})()")
        v = self.js(ausdruck)
        self.assertEqual((v["felder"], v["kasten"], v["anteil"]), (2, [0, 0, 32, 32], 2 / 16))

    def test_richtung_egal(self):
        """Vergleich ist symmetrisch: alt gegen neu und neu gegen alt melden gleich viele Felder."""
        a, b = "grund(32, 32)", "flaeche(32, 32, 0, 0, 8, 8, [-6, -6, -6])"
        self.assertEqual(self.js(f"vergleich({a}, {b}, 32, 32).felder"), self.js(f"vergleich({b}, {a}, 32, 32).felder"))


@unittest.skipUnless(node(), "node fehlt")
class BildAndersMasse(unittest.TestCase):
    """Höhe darf um 2 px schwanken, Breite gar nicht; ein Feld genügt."""

    @classmethod
    def setUpClass(cls):
        """Liest den Block des Feld-Vergleichs aus dem Quelltext des Bildvergleichs."""
        with open(QUELLE, encoding="utf-8") as f:
            q = f.read()
        cls.block = q[q.index(ANFANG):q.index(ENDE)]

    def anders(self, felder, masse):
        """bildAnders für die Zahl abweichender Felder und masse [Breite alt, Höhe alt, Breite neu, Höhe neu]."""
        aus = subprocess.run([node(), "-e", f"{self.block}\nconsole.log(JSON.stringify(bildAnders({{felder: {felder}, masse: {masse}}})));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_masse(self):
        """Grenzfälle der Maße: 0 und 2 px Höhe gleich, 3 px anders, 1 px Breite anders, ein Feld anders."""
        faelle = [(0, [375, 800, 375, 800], False), (0, [375, 800, 375, 802], False), (0, [375, 800, 375, 797], True),
                  (0, [375, 800, 376, 800], True), (1, [375, 800, 375, 800], True)]
        for felder, masse, erwartet in faelle:
            with self.subTest(felder=felder, masse=masse):
                self.assertIs(self.anders(felder, json.dumps(masse)), erwartet)


class BrowserVergleichNutztBlock(unittest.TestCase):
    """__bild (im Browser) muss dieselben Funktionen und Schwellen einsetzen wie der getestete Block."""

    def test_bild_setzt_alle_teile_ein(self):
        """Jede Konstante und beide Funktionen des Blocks stehen in __bild; keine Zahl ist dort fest eingetragen."""
        with open(QUELLE, encoding="utf-8") as f:
            q = f.read()
        bild = q[q.index("window.__bild"):q.index("})()`;", q.index("window.__bild"))]
        for name in ["HELL_MITTEL", "FARBE_MITTEL", "STRUKTUR_SPITZE", "STRUKTUR_MITTEL", "FELD", "FARBFELD"]:
            with self.subTest(name):
                self.assertRegex(bild, rf"{name} = \$\{{{name}\}}")
        self.assertIn("${JSON.stringify(YCC)}", bild)
        self.assertIn("${feldSummen}", bild)
        self.assertIn("${feldVergleich}", bild)
        self.assertNotRegex(bild, re.compile(r"HELL_MITTEL = \d"))


if __name__ == "__main__":
    unittest.main()
