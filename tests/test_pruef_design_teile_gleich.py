# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design-Lauf in gleich schwere Teile (Entscheidung des Entwicklers 20.12.2026): Schwere Kombinationen zerfallen in Einheiten (Zustände-Scheiben,
Rundgang-Scheiben), die per LPT auf die Teile gehen; Verhältnis größter zu kleinster Teil höchstens 1,2. Dauern wie im Lauf vom 20.12.2026
(34 Kombinationen: zwei riesige mit rund 2200 s, zwölf mittlere mit rund 1050 s, zwanzig winzige mit 15 bis 150 s)."""
import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

try:
    import pruef_design
except ImportError:                                              # Weitergabe ohne Prüfwerkzeug
    pruef_design = None

MJS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "werkzeuge", "pruefen", "pruef_design.mjs")
NODE = shutil.which("node")
EINHEIT = re.compile(r"^(.+):([zr])(\d+)/(\d+)$")
VERHAELTNIS = 1.2


def messung(mittlere=12, kleine=20):
    """(kombis, dauern) wie im vollen Lauf vom 20.12.2026: je Zustand 3 s, Rundgang 95 s je Seite, kleine mit 5 s je Zustand."""
    kombis, dauern = [], {}

    def dazu(name, zustaende, je, rundgang=0, rate=95.0):
        """Legt eine Kombination samt gemessener Dauer für den Test an."""
        kombis.append({"name": name, "gewaehlt": zustaende, "alle": zustaende, "bilder": False, "rundgang": rundgang})
        dauern[name] = {"je": je, "rundgang": rate}
    dazu("web-1280-dunkel", 220, 3.0, 16, 94.0)
    dazu("handy-375-dunkel", 230, 3.0, 16, 95.0)
    for i in range(mittlere):
        dazu(f"mittel-{i:02d}", 330 + 4 * i, 3.0)
    for i in range(kleine):
        dazu(f"klein-{i:02d}", 3 + i * 1, 5.0)
    return kombis, dauern


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class EinheitenVerteilen(unittest.TestCase):
    """einheiten() schneidet schwere Kombinationen, verteilen() legt sie gleich schwer auf N Teile."""

    def test_verhaeltnis_bei_der_messung(self):
        """Sechs und acht Teile: größter durch kleinster Teil höchstens 1,2 (vorher gut 2,0, weil zwei Kombinationen allein die Teile bestimmten)."""
        for mittlere, kleine, teile in itertools.product((12, 10, 14), (20, 0), (6, 8)):       # ohne kleine Füller (0) zeigt sich ungleiche Last am deutlichsten
            with self.subTest(mittlere=mittlere, kleine=kleine, teile=teile):
                kombis, dauern = messung(mittlere, kleine)
                gewichte = pruef_design.einheiten(kombis, dauern, teile)
                last = [sum(gewichte[n] for n in t) for t in pruef_design.verteilen(gewichte, teile)]
                self.assertLessEqual(max(last) / min(last), VERHAELTNIS, last)

    def test_jede_einheit_einmal_und_summe_gleich(self):
        """Jede Kombination liegt ganz oder in vollständigen Scheiben (z1/m bis zm/m, r1/m bis rm/m) genau einmal in den Teilen; die Summe bleibt."""
        kombis, dauern = messung()
        for teile in (6, 8):
            with self.subTest(teile=teile):
                gewichte = pruef_design.einheiten(kombis, dauern, teile)
                verteilt = [n for t in pruef_design.verteilen(gewichte, teile) for n in t]
                self.assertEqual(sorted(verteilt), sorted(gewichte))
                je_kombi = {}
                for n in gewichte:
                    treffer = EINHEIT.match(n)
                    je_kombi.setdefault(treffer[1] if treffer else n, []).append(treffer.groups()[1:] if treffer else None)
                for k in kombis:
                    scheiben = je_kombi[k["name"]]
                    if scheiben == [None]:
                        continue
                    for art in "zr":
                        teilen = [(int(i), int(m)) for a, i, m in (s for s in scheiben if s) if a == art]
                        if teilen:
                            self.assertEqual(sorted(i for i, _ in teilen), list(range(1, teilen[0][1] + 1)), (k["name"], art))
                            self.assertEqual({m for _, m in teilen}, {teilen[0][1]})
                self.assertAlmostEqual(sum(gewichte.values()), sum(pruef_design.gewichte(kombis, dauern).values()), places=6)

    def test_ohne_schwere_kombination_bleibt_alles_ganz(self):
        """Kleine Kombinationen werden nicht geschnitten: dieselben Namen wie in gewichte()."""
        kombis, dauern = messung()
        kleine = [k for k in kombis if k["name"].startswith("klein")]
        self.assertEqual(pruef_design.einheiten(kleine, dauern, 2), pruef_design.gewichte(kleine, dauern))

    def test_gleiche_eingabe_gleiche_teilung(self):
        """Reihenfolge der Eingabe ändert die Teilung nicht."""
        kombis, dauern = messung()
        vor = pruef_design.verteilen(pruef_design.einheiten(kombis, dauern, 6), 6)
        rueck = pruef_design.verteilen(pruef_design.einheiten(kombis[::-1], dauern, 6), 6)
        self.assertEqual(vor, rueck)

    def test_ohne_messung_und_ohne_gewicht(self):
        """Ohne Messung gilt die Schätzung; Kombinationen mit Gewicht 0 bleiben ganz (kein Teilen durch 0)."""
        kombis = [{"name": "a", "gewaehlt": 0, "alle": 0, "bilder": False, "rundgang": False}, {"name": "b", "gewaehlt": 900, "alle": 900, "bilder": False, "rundgang": 16}]
        gewichte = pruef_design.einheiten(kombis, {}, 4)
        self.assertIn("a", gewichte)
        self.assertGreater(len(gewichte), 2)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class DauernZusammenfuehren(unittest.TestCase):
    """Dauern der Einheiten einer Kombination (je, rundgang) ergänzen sich beim Zusammenführen, statt sich zu überschreiben."""

    def test_einheiten_ergaenzen_sich(self):
        """Eine Datei hat nur „je“ (Zustände-Scheibe), eine nur „rundgang“; das Ergebnis hat beides, gemerkte Felder bleiben, wo nichts Neues kommt."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        ziel, a, b = (os.path.join(ordner, n) for n in ("dauer.json", "teil-1.json", "teil-2.json"))
        for pfad, inhalt in ((ziel, {"k": {"je": 1, "rundgang": 2}, "x": {"je": 5, "rundgang": 6}}), (a, {"k": {"je": 3}}), (b, {"k": {"rundgang": 9}})):
            with open(pfad, "w", encoding="utf-8") as f:
                json.dump(inhalt, f)
        pruef_design.dauern_zusammenfuehren([a, b], ziel)
        with open(ziel, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"k": {"je": 3, "rundgang": 9}, "x": {"je": 5, "rundgang": 6}})


@unittest.skipIf(not os.path.exists(MJS) or not NODE, "nur im Quellprojekt mit Node")
class EinheitenInDerMjs(unittest.TestCase):
    """--kombis name:z1/2 und name:r1/2 wählen Scheiben; zusammen ergeben sie genau die ganze Kombination (nur --liste, ohne Chrome)."""

    def liste(self, *kombis):
        """Ausgabe von pruef_design.mjs --liste --kombis <kombis> als Wörterbuch."""
        aus = subprocess.run([NODE, MJS, "--liste", "--kombis", ",".join(kombis)], capture_output=True, text=True, encoding="utf-8", timeout=120, check=True).stdout
        return json.loads(aus)

    def test_scheiben_ergeben_die_ganze_kombination(self):
        """Zustände-Scheiben teilen die Zustände ohne Rest und ohne Doppel; Rundgang-Scheiben die Seiten; z-Scheiben haben keinen Rundgang, r-Scheiben keine Zustände."""
        ganz = self.liste("web-1280-dunkel")
        z = [self.liste(f"web-1280-dunkel:z{i}/3") for i in (1, 2, 3)]
        r = [self.liste(f"web-1280-dunkel:r{i}/3") for i in (1, 2, 3)]
        folgen = [d["folge"] for d in z]
        self.assertEqual(sorted(sum(folgen, [])), sorted(ganz["folge"]))
        self.assertEqual(len(set(sum(folgen, []))), len(ganz["folge"]))
        self.assertEqual([d["kombis"][0]["rundgang"] for d in z], [0, 0, 0])
        self.assertEqual(sum(d["kombis"][0]["rundgang"] for d in r), ganz["kombis"][0]["rundgang"])
        self.assertEqual([d["kombis"][0]["gewaehlt"] for d in r], [0, 0, 0])
        self.assertEqual(sum(d["kombis"][0]["gewaehlt"] for d in z), ganz["kombis"][0]["gewaehlt"])

    def test_kombi_laeuft_je_einheit(self):
        """kombi() nimmt die Einheit entgegen und schreibt je Einheit nur ihr Feld in DAUERN (je oder rundgang), ergänzend statt überschreibend."""
        with open(MJS, encoding="utf-8") as f:
            text = f.read()
        k = text[text.index("async function kombi("):]
        k = k[:k.index("\n}\n")]
        self.assertIn("einheit", k)
        self.assertRegex(k, r"DAUERN\[dauerSchluessel\(k\)\] = \{\s*\.\.\.DAUERN\[dauerSchluessel\(k\)\]")


if __name__ == "__main__":
    unittest.main()
