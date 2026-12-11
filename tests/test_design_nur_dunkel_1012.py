# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design-Prüfung nur in Dunkel mit Standard-Hintergrund und Standard-Akzentfarbe (Entscheidung des Entwicklers 10.12.2026):
Abweichungen in Hell, anderen Hintergründen oder Akzentfarben kommen über Issues. Druck bleibt hell (Regel der App, keine Farbwahl)."""
import json
import os
import re
import shutil
import subprocess
import unittest

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MJS = os.path.join(HIER, "werkzeuge", "pruefen", "pruef_design.mjs")
REFERENZ = os.path.join(HIER, "doku", "design", "referenz")
# Sonder-Kombinationen nach der Entscheidung: Kontrastmodus, „Mehr Kontrast“, Glas aus und die gewöhnliche Darstellung (Kanten, Erkennbarkeit) je Design in Dunkel
SONDER_SOLL = ["web-1280-glas-aus-dunkel", "handy-375-glas-aus-auto-dunkel", "web-1280-bewegung-reduziert-dunkel", "handy-375-bewegung-reduziert-dunkel", "web-1280-bewegung-normal-dunkel",
               "web-1280-druck-dunkel", "web-1280-druck-auto-dunkel", "web-1280-hochkontrast-dunkel", "handy-375-hochkontrast-dunkel",
               "web-1280-mehr-kontrast-dunkel", "handy-375-mehr-kontrast-dunkel"]
# Neutrale Sonder-Kombination für die Erkennbarkeit am Rechner (die Prüfung stellt Bewegung ohnehin auf reduziert; am Handy dieselbe mit handy-375)
ERKENNBAR_KOMBI = "web-1280-bewegung-reduziert-dunkel"
# Endungen und Namen von Zuständen, die nur Hintergründe oder Akzentfarben wechselten
ENTFALLEN = re.compile(r"/akzente$|/hintergruende$|/hintergrund-(aurora|verlauf|uni)(/kombi)?$")


def liste(*argumente) -> dict:
    """pruef_design.mjs --liste mit den Argumenten, ohne Chrome. -> JSON der Ausgabe."""
    aus = subprocess.run([shutil.which("node"), MJS, "--liste", *argumente], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout)


@unittest.skipIf(not os.path.exists(MJS) or not shutil.which("node"), "nur im Quellprojekt mit Node")
class NurDunkel(unittest.TestCase):
    """Kombinationen und Zustände der Design-Prüfung nur noch in Dunkel, Standard-Hintergrund, Standard-Akzent."""

    @classmethod
    def setUpClass(cls):
        """Liste einmal holen (Node-Aufruf)."""
        cls.daten = liste()
        cls.namen = [k["name"] for k in cls.daten["kombis"]]

    def test_keine_helle_kombination(self):
        """Keine Kombination in Hell; jede endet auf dunkel (auch „auto-dunkel“)."""
        self.assertEqual([n for n in self.namen if not n.endswith("dunkel")], [])

    def test_keine_akzente_kombination(self):
        """Die Akzente-Kombinationen (6 Farben nacheinander) entfallen."""
        self.assertEqual([n for n in self.namen if "akzente" in n], [])

    def test_sonder_kombinationen(self):
        """Sonder-Kombinationen genau wie in SONDER_SOLL."""
        sonder = [n for n in self.namen if re.search(r"-(glas-aus|bewegung|druck|hochkontrast|mehr-kontrast)", n)]
        self.assertEqual(sorted(sonder), sorted(SONDER_SOLL))

    def test_keine_hintergrund_oder_akzent_zustaende(self):
        """Keine Zwillinge „/akzente“, „/hintergruende“ und keine Zustände je Hintergrund mehr."""
        alle = [z for phase in self.daten["phasen"].values() for z in phase]
        self.assertEqual([z for z in alle if ENTFALLEN.search(z)], [])

    def test_erkennbar_nur_standard(self):
        """Erkennbarkeit nur noch mit Standard-Hintergrund und Standard-Akzent, ohne Schleife über alle."""
        with open(MJS, encoding="utf-8") as f:
            quelle = f.read()
        rumpf = quelle[quelle.index("async function erkennbarMessen("):]
        rumpf = rumpf[:rumpf.index("\n}\n")]
        self.assertNotIn("of AKZENT_FARBEN", rumpf)
        self.assertNotIn("of HINTERGRUENDE", rumpf)
        self.assertIn("start/hintergrund-erkennbar", self.daten["phasen"]["demo"])
        self.assertIn("start/hintergrund-erkennbar", liste("--kombis", ERKENNBAR_KOMBI)["folge"])

    def test_kanten_zwilling_bleibt(self):
        """Kanten auf ganzen Pixeln misst weiter ein Zwilling „/kanten“, je Design mit und ohne Glas, nie in gewöhnlichen Kombinationen."""
        for kombi, formular in (("web-1280-bewegung-reduziert-dunkel", "tag/daneben"), ("handy-375-bewegung-reduziert-dunkel", "tag/blatt"),
                                ("web-1280-glas-aus-dunkel", "tag/daneben"),
                                ("handy-375-glas-aus-auto-dunkel", "tag/blatt")):
            with self.subTest(kombi=kombi):
                folge = liste("--kombis", kombi)["folge"]
                for z in ("start", "tag", "monat", "einstellungen", formular, "einstellungen/ueber-leeren-rueckfrage"):
                    self.assertIn(f"{z}/kanten", folge)
        self.assertEqual([z for z in liste("--kombis", "handy-375-dunkel")["folge"] if z.endswith("/kanten")], [])

    def test_stichprobe_dunkel(self):
        """Vorgabe der Stichprobe nur mit dunklen Kombinationen."""
        with open(MJS, encoding="utf-8") as f:
            zeile = next(z for z in f if z.startswith("const STICHPROBE"))
        self.assertNotIn("hell", zeile)


@unittest.skipUnless(os.path.isdir(REFERENZ), "nur im Quellprojekt")
class KeineTotenReferenzen(unittest.TestCase):
    """Referenzen entfallener Kombinationen und Zustände liegen nicht mehr im Repo."""

    def test_keine_hellen_oder_akzent_referenzen(self):
        """Keine Referenz *-hell--*, *akzente* oder je Hintergrund."""
        tot = [n for n in os.listdir(REFERENZ) if "-hell--" in n or "akzente" in n or re.search(r"--(start|monat)-hintergrund-(aurora|verlauf|uni)\.", n)]
        self.assertEqual(tot, [])


if __name__ == "__main__":
    unittest.main()
