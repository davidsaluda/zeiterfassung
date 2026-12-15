# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fund G1 (14.12.2026): Die Design-Prüfung misst Kontrast auf festen, durchscheinenden Glasflächen (Tableiste, Kopfleiste, Leisten) gegen den
tatsächlich gezeichneten Hintergrund (Befundart „glas-kontrast“), nicht nur gegen die Hintergründe der Vorfahren."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design_abschluss import funde  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402

MESSUNG = os.path.join(HIER, "..", "doku", "design_pruefung.js")
PRUEF = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs")
# Feste Leiste unten wie #nav im Dunkeln (6 % Weiß, Glas) mit drei Texten, deckende Kopfleiste oben. Das Bild der Seite entsteht im Canvas.
# Globale Namen der App (kontrast in darstellung.js) dürfen nicht mit der Messung zusammenstoßen (sie läuft im selben Bereich).
# Unter der Leiste wahlweise heller, farbiger Inhalt (#4a90e2) oder dunkler Grund, ohne die Texte (wie nach designGlasVerbergen). Synchron über
# glasBefunde: Chrome schreibt das DOM (--dump-dom) sonst vor dem Ende von createImageBitmap aus.
GLAS_SEITE = """<!doctype html><html lang="de"><body style="margin:0;background:#0b0f19;font:11px sans-serif;width:375px;height:2000px">
<header id="kopf" style="position:fixed;top:0;left:0;right:0;height:40px;background:#111"><span id="titel" style="color:#ddd">Titel</span></header>
<nav id="nav" style="position:fixed;bottom:0;left:0;right:0;height:60px;background:rgba(255,255,255,.06);backdrop-filter:blur(24px)">
<a id="zeit" style="position:absolute;left:10px;top:20px;color:rgb(188,193,202)">Zeit</a>
<span id="klein" style="position:absolute;left:60px;top:20px;color:#fff">Klein</span>
<span id="gross" style="position:absolute;left:150px;top:10px;font-size:26px;color:#fff">Groß</span></nav>
<p>Inhalt</p><pre id="aus"></pre><script>const kontrast = "Name der App (darstellung.js)", hell = 1, kurz = 1;</script><script src="design_pruefung.js"></script>
<script>
  const ziele = designGlasZiele();
  designGlasVerbergen(true); const verborgen = getComputedStyle(document.getElementById("zeit")).color;
  designGlasVerbergen(false); const zurueck = getComputedStyle(document.getElementById("zeit")).color;
  // Bild des Fensters wie aus Page.captureScreenshot (1 Bildpixel je CSS-px): unter der Leiste farbe, sonst dunkler Grund
  const bild = farbe => { const c = document.createElement("canvas"); c.width = innerWidth; c.height = innerHeight; const g = c.getContext("2d");
    g.fillStyle = "#0b0f19"; g.fillRect(0, 0, c.width, c.height); g.fillStyle = farbe; g.fillRect(0, innerHeight - 60, c.width, 60);
    return designRechnung.glasBefunde(g.getImageData(0, 0, c.width, c.height).data, c.width, c.height, 1, ziele); };
  document.getElementById("aus").textContent = JSON.stringify({ziele: ziele.map(z => z.text), verborgen, zurueck, hell: bild("#4a90e2"), dunkel: bild("#141a26")});
</script></body></html>"""


@unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
class GlasKontrastInDerSeite(unittest.TestCase):
    """designGlasZiele findet Texte auf festen, durchscheinenden Flächen; glasBefunde (Kern von designGlasAuswerten) rechnet sie gegen das Bild."""

    @classmethod
    def setUpClass(cls):
        """Misst die Glas-Seite einmal für alle Tests."""
        cls.aus = funde(GLAS_SEITE)

    def test_nur_texte_auf_durchscheinender_flaeche(self):
        self.assertEqual(self.aus["ziele"], ["Zeit", "Klein", "Groß"], self.aus)

    def test_verbergen_und_zurueck(self):
        self.assertEqual(self.aus["verborgen"], "rgba(0, 0, 0, 0)", self.aus)
        self.assertEqual(self.aus["zurueck"], "rgb(188, 193, 202)", self.aus)

    def test_heller_inhalt_unter_dem_glas_ist_befund(self):
        hell = " | ".join(self.aus["hell"])
        self.assertRegex(hell, r"^1\.\d\d a#zeit „Zeit“ 11px", self.aus)
        self.assertIn("„Klein“", hell)

    def test_grosse_schrift_braucht_nur_3_zu_1(self):
        self.assertFalse([t for t in self.aus["hell"] if "Groß" in t], self.aus)

    def test_dunkler_grund_ohne_befund(self):
        self.assertEqual(self.aus["dunkel"], [], self.aus)


@unittest.skipUnless(shutil.which("node"), "Node fehlt")
class GlasGrundRechnung(unittest.TestCase):
    """Reine Rechnung (Block „Kontrast-Rechnung“ in design_pruefung.js, läuft allein in Node): Hintergrund ist der Median der Pixel im Kasten."""

    def rechnen(self, ausdruck):
        """Wertet ausdruck mit dem Block Kontrast-Rechnung aus design_pruefung.js aus."""
        with open(MESSUNG, encoding="utf-8") as f:
            quelle = f.read()
        block = quelle[quelle.index("// ---- Kontrast-Rechnung"):quelle.index("// ---- Ende Kontrast-Rechnung")]
        aus = subprocess.run([shutil.which("node"), "-e", f"{block}\nconsole.log(JSON.stringify({ausdruck}));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_median_uebergeht_einzelne_helle_pixel(self):
        # 5 × 2 Pixel: 6 dunkle, 4 weiße (etwa ein Symbol am Rand des Textkastens)
        pixel = "[" + ",".join(["11,15,25,255"] * 6 + ["255,255,255,255"] * 4) + "]"
        self.assertEqual(self.rechnen(f"designRechnung.glasGrund(new Uint8ClampedArray({pixel}), 5, {{x: 0, y: 0, w: 5, h: 2}})"), [11, 15, 25, 1])

    def test_kasten_im_bild(self):
        # 4 × 1 Pixel, gemessen nur die rechten zwei (weiß)
        pixel = "[0,0,0,255, 0,0,0,255, 255,255,255,255, 255,255,255,255]"
        self.assertEqual(self.rechnen(f"designRechnung.glasGrund(new Uint8ClampedArray({pixel}), 4, {{x: 2, y: 0, w: 2, h: 1}})"), [255, 255, 255, 1])

    def test_grenze_klein_und_gross(self):
        self.assertEqual(self.rechnen("[designRechnung.noetigFuer(11, false), designRechnung.noetigFuer(24, false), designRechnung.noetigFuer(18.66, true), designRechnung.noetigFuer(18.66, false)]"), [4.5, 3, 3, 4.5])

    def test_befund_mit_mass_und_bildrand(self):
        # Bild 2 × 2 Pixel weiß, mass 2: Text 1 × 1 CSS-px; grauer Text 4,5:1 fehlt knapp, ein Kasten außerhalb des Bilds zählt nicht
        ziel = '{wer: "a", text: "T", gr: 11, noetig: 4.5, farbe: [118, 118, 118, 1], kasten: {x: 0, y: 0, w: 1, h: 1}}'
        weg = '{wer: "b", text: "W", gr: 11, noetig: 4.5, farbe: [0, 0, 0, 1], kasten: {x: 5, y: 5, w: 1, h: 1}}'
        aus = self.rechnen(f"designRechnung.glasBefunde(new Uint8ClampedArray(16).fill(255), 2, 2, 2, [{ziel}, {weg}])")
        self.assertEqual(aus, [])  # 118 auf Weiß: 4,54:1, gerade noch genug
        aus = self.rechnen(f"designRechnung.glasBefunde(new Uint8ClampedArray(16).fill(255), 2, 2, 2, [{ziel.replace('118, 118, 118', '130, 130, 130')}])")
        self.assertRegex(aus[0], r"^3\.\d\d a „T“ 11px auf rgb\(255, 255, 255\)$")

    def test_kontrast_weiss_schwarz(self):
        self.assertAlmostEqual(self.rechnen("designRechnung.kontrast([255, 255, 255, 1], [0, 0, 0, 1])"), 21, places=3)


class GlasZustaendeImGate(unittest.TestCase):
    """Die zwei Zustände des Funds stehen in der Prüfung (nur Messung, Handy, Schalter glas), und messen ruft die Glas-Messung auf."""

    @classmethod
    def setUpClass(cls):
        """Liest pruef_design.mjs und die Zustände."""
        with open(PRUEF, encoding="utf-8") as f:
            cls.pruef = f.read()

    def test_glas_messung_bei_schalter(self):
        self.assertRegex(self.pruef, r"if \(schalter\.glas\) await gestoppt\(\"messen\", \(\) => glasMessen\(k, name\)\)")
        self.assertIn('"glas-kontrast"', self.pruef)

    @unittest.skipUnless(shutil.which("node"), "Node fehlt")
    def test_zustaende_in_der_liste(self):
        aus = subprocess.run([shutil.which("node"), PRUEF, "--liste"], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        zustaende = json.loads(aus.stdout)["zustaende"]
        self.assertEqual(zustaende.get("einstellungen-aussehen-tableiste-ueber-schalter"), "einstellungen")
        self.assertEqual(zustaende.get("monat-tableiste-ueber-prognose"), "monat")

    def test_kopf_nennt_die_befundart(self):
        with open(MESSUNG, encoding="utf-8") as f:
            self.assertTrue(re.search(r"glas-kontrast", f.read().split("const ZAHL")[0]))


if __name__ == "__main__":
    unittest.main()
