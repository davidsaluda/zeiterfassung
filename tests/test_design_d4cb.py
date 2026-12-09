# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Funde aus dem Bilder-Ansehen der Runde 2.8 D4c (Tag-Spalte am Rechner, Jahr ohne Homeoffice).

Eigene Datei, weil andere Teams parallel an test_design.py und test_design_d4b.py anfügen."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import alle_stile, bloecke, norm, seiten_css  # noqa: E402

SPALTE = "body[data-design=web]#tag-daneben:not([hidden])"
KARTE = "body[data-design=web]#tag-daneben:not([hidden])>.card"
KNOEPFE = "body[data-design=web]#tag-daneben>.card>.knoepfe"


class TagSpalteKnoepfeSichtbar(unittest.TestCase):
    """Tag rechts daneben (1280 × 900): Bei langem Formular (Vermerk, Zeiten geprüft) lagen Speichern, Leeren und Abbrechen unter dem Rand der Spalte
    und die Karte endete ohne Rundung. Jetzt rollt die Karte selbst, ihr Rand bleibt sichtbar, und die Knopfzeile steht unten fest."""

    def setUp(self):
        """Liest alle Stile."""
        self.css = alle_stile()

    def test_spalte_rollt_nicht_selbst(self):
        """Die Spalte begrenzt nur die Höhe; rollte sie selbst, schnitte ihr Rand die Karte ab."""
        spalte = "".join(bloecke(self.css, SPALTE))
        self.assertIn("max-height:calc(100vh-var(--kopf-unten,104px)-16px)", spalte)   # Spalte beginnt am Kopfende (ein- oder zweizeilig): Ende bei scrollY 0 im Fenster
        self.assertNotIn("overflow-y:auto", spalte)
        self.assertIn("display:flex", spalte)

    def test_karte_rollt(self):
        karte = "".join(bloecke(self.css, KARTE))
        for teil in ("overflow-y:auto", "min-height:0", "overscroll-behavior:contain"):
            with self.subTest(teil=teil):
                self.assertIn(teil, karte)

    def test_knopfzeile_fest_unten(self):
        knoepfe = "".join(bloecke(self.css, KNOEPFE))
        for teil in ("position:sticky", "bottom:0", "background:var(--card-fest)", "border-top:1pxsolidvar(--line)"):   # --card ist Glas und ließe Felder durchscheinen
            with self.subTest(teil=teil):
                self.assertIn(teil, knoepfe)

    def test_fehler_nicht_unter_knopfzeile(self):
        """#e-fehler wird mit scrollIntoView geholt: der Abstand unten hält es über der festen Knopfzeile."""
        self.assertIn("scroll-padding-bottom", "".join(bloecke(self.css, KARTE)))

    def test_schmal_wieder_ohne_grenze(self):
        """Unter 1180 px (Seitenleiste bis 336 px mit Abmelden + 420 + 24 + 400) steht die Spalte unter der Ansicht und rollt mit der Seite
        (Sichtung 08.12.2026: mit Abmelden war die Ansicht bei 1160 px nur 400 px breit)."""
        schmal = "".join(bloecke(self.css, "@media(max-width:1179px)"))
        self.assertIn(SPALTE + "{position:static;max-height:none", schmal)


class JahrOhneRing(unittest.TestCase):
    """Jahr ohne Homeoffice-Modul: Ohne Quote-Ring steht „2026 gesamt“ links wie am Handy, nicht in der Mitte der Karte."""

    def test_text_links(self):
        css = norm(seiten_css(["jahr"]))
        self.assertIn("justify-content:flex-start", "".join(bloecke(css, "body[data-design=web].jahr-karte.hero:not(:has(.ring))")))


if __name__ == "__main__":
    unittest.main()
