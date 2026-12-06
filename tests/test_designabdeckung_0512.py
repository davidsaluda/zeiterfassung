# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abdeckung der Design-Prüfung (Auftrag 05.12.2026): Kontrast jeder Akzentfarbe auf jedem Hintergrund auf repräsentativen Seiten,
Blatt und Rückfrage, und der Messwert „Hintergrund im ersten Bildschirm erkennbar“ (größter Farbabstand von 9 Punkten)."""
import json
import os
import re
import shutil
import subprocess
import unittest

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MJS = os.path.join(HIER, "werkzeuge", "pruefen", "pruef_design.mjs")
GEMEINSAM = os.path.join(HIER, "werkzeuge", "pruefen", "zustaende", "gemeinsam.mjs")
DARSTELLUNG = os.path.join(HIER, "app", "web", "darstellung.js")
# Seiten und Dialoge, die jede Akzentfarbe auf jedem Hintergrund messen (Start, Tag, Monat, Einstellungen, Rückfrage), dazu das Formular des Tages:
# am Handy als Blatt, am Rechner daneben (tag/blatt läuft nur am Handy, tag/daneben nur am Rechner)
VERTRETER = ["start", "tag", "monat", "einstellungen", "einstellungen/ueber-leeren-rueckfrage"]
FORMULAR = {"handy": "tag/blatt", "web": "tag/daneben"}
AKZENTE_KOMBIS = ["web-1280-akzente-hell", "web-1280-akzente-dunkel", "handy-375-akzente-hell", "handy-375-akzente-dunkel"]
ERKENNBAR = ["start/hintergrund-erkennbar", "einstellungen/hintergrund-erkennbar"]


def liste(*argumente) -> dict:
    """pruef_design.mjs --liste mit den Argumenten, ohne Chrome. -> JSON der Ausgabe."""
    aus = subprocess.run([shutil.which("node"), MJS, "--liste", *argumente], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout)


def gemeinsam(ausdruck: str):
    """Wertet ausdruck (JavaScript, Namen aus zustaende/gemeinsam.mjs als g.<Name>) in Node aus. -> Ergebnis als JSON."""
    url = "file:///" + GEMEINSAM.replace("\\", "/")
    code = f"import(process.argv[1]).then(g => console.log(JSON.stringify({ausdruck})));"
    aus = subprocess.run([shutil.which("node"), "-e", code, url], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout)


@unittest.skipIf(not os.path.exists(MJS) or not shutil.which("node"), "nur im Quellprojekt mit Node")
class HintergrundJeAkzent(unittest.TestCase):
    """Jede Akzentfarbe × jeder Hintergrund × Hell/Dunkel auf Start, Tag, Monat, Einstellungen, Blatt und Rückfrage: nur Messung, keine Bilder."""

    def test_hintergruende_wie_in_der_app(self):
        """Die Prüfung kennt genau die Hintergründe der App (HINTERGRUENDE in darstellung.js), die Vorgabe zuerst."""
        with open(DARSTELLUNG, encoding="utf-8") as f:
            text = f.read()
        app = re.findall(r"(\w+): \"", re.search(r"HINTERGRUENDE = \{([^}]*)\}", text).group(1))
        vorgabe = re.search(r'HINTERGRUND_VORGABE = "(\w+)"', text).group(1)
        pruefung = gemeinsam("g.HINTERGRUENDE")
        self.assertEqual(sorted(pruefung), sorted(app))
        self.assertEqual(pruefung[0], vorgabe)

    def test_zwilling_je_vertreter(self):
        """Je Vertreter ein Zwilling „<Zustand>/hintergruende“ in derselben Phase (Rückfrage: leer, sonst Demo)."""
        alle = [n for phase in liste()["phasen"].values() for n in phase]
        for z in VERTRETER + list(FORMULAR.values()):
            with self.subTest(z=z):
                self.assertIn(f"{z}/hintergruende", alle)

    def test_nur_in_akzente_kombinationen(self):
        """Die Zwillinge laufen in allen vier Akzente-Kombinationen, nie in einer gewöhnlichen."""
        for kombi in AKZENTE_KOMBIS:
            with self.subTest(kombi=kombi):
                folge = liste("--kombis", kombi)["folge"]
                soll = VERTRETER + [FORMULAR[kombi.split("-")[0]]]
                self.assertEqual([z for z in soll if f"{z}/hintergruende" not in folge], [])
        self.assertEqual([z for z in liste("--kombis", "handy-375-dunkel")["folge"] if z.endswith("/hintergruende")], [])

    def test_zwilling_misst_alle_hintergruende_und_akzente(self):
        """Das Skript des Zwillings stellt erst den Zustand her, dann je Hintergrund und Akzent um (ohne zeigen(), das schlösse das Blatt)."""
        name, seite, skript, schalter = gemeinsam('g.HINTERGRUND_ZWILLING(["tag/blatt", "tag", "/* ZUSTAND */"])')
        self.assertEqual((name, seite), ("tag/blatt/hintergruende", "tag"))
        self.assertLess(skript.index("/* ZUSTAND */"), skript.index("ho_hintergrund"))
        self.assertIn("ho_akzent", skript)
        self.assertNotIn("await zeigen()", skript)
        self.assertTrue(schalter["sonder"])

    def test_zwillinge_zeichnen_den_ausgangszustand_neu(self):
        """Nach dem Zurücksetzen von Akzent, Hintergrund und Glas zeichnet das Skript neu: die anschließende volle Messung sieht den Ausgangszustand, nicht Uni/Graphit."""
        for name in ("AKZENT_ZWILLING", "HINTERGRUND_ZWILLING"):
            with self.subTest(zwilling=name):
                skript = gemeinsam(f'g.{name}(["probe", "probe", ""])[2]')
                ende = skript[skript.rindex('speicher.s("ho_akzent", alt)'):]
                self.assertLess(ende.index("darstellung(); await __ruhig();"), ende.index("return {funde"))

    def test_ein_mess_skript_fuer_beide_hintergrund_zwillinge(self):
        """HINTERGRUND_ZWILLING und HINTERGRUND_ZWILLING_GLAS messen mit demselben Skript, sie unterscheiden sich nur in den Kombinationen."""
        zustand = '["probe", "probe", ""]'
        self.assertEqual(gemeinsam(f"g.HINTERGRUND_ZWILLING({zustand})[2]"), gemeinsam(f"g.HINTERGRUND_ZWILLING_GLAS({zustand})[2]"))
        self.assertIn("HINTERGRUND_MESSEN", gemeinsam("Object.keys(g)"))

    def test_zwilling_meldet_nur_farben(self):
        """Gemeldet werden Kontrast (Schrift), rand3 (Bedienelemente) und Kanten (einmal je Zwilling); übriges Layout stünde sonst 18-mal in der Liste."""
        self.assertEqual(sorted(gemeinsam("g.HINTERGRUND_ARTEN")), ["kante", "kontrast", "rand3"])


@unittest.skipIf(not os.path.exists(MJS) or not shutil.which("node"), "nur im Quellprojekt mit Node")
class HintergrundErkennbar(unittest.TestCase):
    """Messwert „Hintergrund im ersten Bildschirm erkennbar“: Farbabstand (CIE76) zwischen oberem und unterem Streifen des ersten Bildschirms."""

    def test_farbabstand_schwarz_weiss(self):
        """Schwarz gegen Weiß: ΔE 100 (L* 0 gegen 100)."""
        self.assertAlmostEqual(gemeinsam("g.farbAbstand([0, 0, 0], [255, 255, 255])"), 100, places=1)

    def test_farbabstand_gleich_null(self):
        """Gleiche Farbe: ΔE 0."""
        self.assertEqual(gemeinsam("g.farbAbstand([12, 200, 99], [12, 200, 99])"), 0)

    def test_farbabstand_rot_gruen(self):
        """Reines Rot gegen reines Grün: ΔE76 rund 170,6 (Lab nach sRGB D65)."""
        self.assertAlmostEqual(gemeinsam("g.farbAbstand([255, 0, 0], [0, 255, 0])"), 170.6, delta=0.5)

    def test_grenzwert_als_konstante(self):
        """Grenzwert 8 (Entscheidung der Leitung 06.12.2026, Messung des Teams Verlauf: Graphit hell ΔE 8 bis 10, alle anderen ab 14); Uni ist flach
        und wird nicht bewertet. Gemessen wird wie beim Team Verlauf an 9 Punkten (3 %, 50 %, 97 % je Richtung), sonst passte die Grenze nicht zur Zahl."""
        self.assertEqual(gemeinsam("g.ERKENNBAR_GRENZE"), 8)
        self.assertEqual(gemeinsam("g.ERKENNBAR_BEWERTET"), ["aurora", "verlauf"])
        self.assertEqual(gemeinsam("g.ERKENNBAR_PUNKTE"), [0.03, 0.5, 0.97])

    def test_zustaende_mit_schalter(self):
        """Messung auf langen Seiten (Start, Einstellungen), nur in den Akzente-Kombinationen, mit Schalter erkennbar."""
        demo = liste()["phasen"]["demo"]
        for z in ERKENNBAR:
            with self.subTest(z=z):
                self.assertIn(z, demo)
                self.assertIn(z, liste("--kombis", "handy-375-akzente-dunkel")["folge"])
                self.assertNotIn(z, liste("--kombis", "handy-375-dunkel")["folge"])
        schalter = gemeinsam('g.ERKENNBAR_ZUSTAND("start")[3]')
        self.assertTrue(schalter["erkennbar"])

    def test_inhalt_ohne_inline_stil_ausgeblendet(self):
        """Die CSP der App sperrt <style> und style-Attribute (Konsole „Applying inline style violates …“, Lauf 05.12.2026): ausgeblendet wird
        über ein konstruiertes Stylesheet (adoptedStyleSheets), sonst bliebe der Inhalt im Bild und der Messwert wäre falsch."""
        with open(MJS, encoding="utf-8") as f:
            quelle = f.read()
        start = quelle.index("async function erkennbarMessen(")
        rumpf = quelle[start:quelle.index("\n}\n", start)]
        self.assertIn("adoptedStyleSheets", rumpf)
        self.assertNotIn('createElement("style")', rumpf)


    def rumpf(self, kopf: str) -> str:
        """Quelltext von pruef_design.mjs ab kopf bis zum Ende der Funktion."""
        with open(MJS, encoding="utf-8") as f:
            quelle = f.read()
        start = quelle.index(kopf)
        return quelle[start:quelle.index("\n}", start)]

    def test_unter_grenze_ist_befund(self):
        """Ein bewerteter Wert unter ERKENNBAR_GRENZE ist ein Befund der Art „erkennbar“ (Gate rot), gemeldet je Kombination und Zustand
        nach dem Lauf, nicht in erkennbarMessen (ein abgebrochener Versuch verwirft seine Werte, standZurueck); kein Sammelhinweis mehr."""
        rumpf = self.rumpf("async function erkennbarMessen(")
        self.assertNotIn("melden(", rumpf)
        with open(MJS, encoding="utf-8") as f:
            quelle = f.read()
        self.assertRegex(quelle, r'melden\(\{name: kn\}, z, "erkennbar", ')
        self.assertNotIn("hinweise.push(`erkennbar:", quelle)
        auswertung = quelle[quelle.index("const erkennbar = new Map("):quelle.index("writeFileSync(new URL(`kaesten-")]
        self.assertNotIn("vorläufig", auswertung)

    def test_werte_folgen_den_versuchen(self):
        """erkennbarWerte steht in ergebnisListen: standZurueck verwirft die Werte eines abgebrochenen Versuchs mit."""
        with open(MJS, encoding="utf-8") as f:
            zeile = next(z for z in f if z.startswith("const ergebnisListen"))
        self.assertIn("erkennbarWerte", zeile)

    def test_erster_bildschirm_ohne_strecken(self):
        """aufnehmen mit sicht streckt die festen Elemente nicht bis zum Seitenende (nur der erste Bildschirm wird aufgenommen)."""
        self.assertIn("__vorBild(${!!ausschnitt?.leiste}, ${!ausschnitt && !sicht});", self.rumpf("async function aufnehmen("))


@unittest.skipUnless(os.path.exists(os.path.join(HIER, "doku", "design")), "nur im Quellprojekt")
class DokuAbdeckung(unittest.TestCase):
    """doku/design: Kosten der neuen Zustände und offene Lücke „ganze Pixel“ wie im Lauf."""

    def test_kosten_acht_zustaende(self):
        """Laut Befundliste 8 von 8 Zuständen je Kombination: 6 Zwillinge und 2 Erkennbar-Zustände."""
        with open(os.path.join(HIER, "doku", "design", "abdeckung-0512.md"), encoding="utf-8") as f:
            self.assertIn("Kosten: 8 neue Zustände je Akzente-Kombination", f.read())

    def test_ganze_pixel_offen_fuer_die_leitung(self):
        """Kanten misst die Prüfung seit Runde 2 zur Laufzeit; die Befundliste führt den Fund an den Karten (375 px) als offenen Befund."""
        with open(os.path.join(HIER, "doku", "design", "befunde-0512.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertRegex(text, r"Ganze Pixel \(Kanten.*\| \*\*1 Befund\*\*")
        self.assertRegex(text, re.compile(r"^2\. \*\*Karten der Startseite auf halben Pixeln", re.M))


if __name__ == "__main__":
    unittest.main()
