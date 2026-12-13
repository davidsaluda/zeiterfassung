# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fund D24 (12.12.2026): Im Web zog `.knoepfe .prim{flex:1 0 auto}` den Hauptknopf einer Karte (Jahres-PDF, Export, Steuer, Monatsnachweis)
über die ganze Kartenbreite (bis 900 px). Leitlinie: volle Breite nur am Handy, im Web steht die Knopfgruppe rechts außen.
Die feste Knopfleiste von #tag-daneben (Speichern, Änderungen verwerfen) bleibt wie sie ist. Das Bild prüft die Design-Prüfung."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import lesen  # noqa: E402

KARTE = ".knoepfe:where(.card>:not(#tag-daneben *,.dash *))"   # Spezifität wie .knoepfe .prim (steht danach); Übersicht (.dash) ordnet ihre Knöpfe selbst
WEB_TOKEN = "--karte-knoepfe-lage:flex-end;--karte-prim-flex:0 0 auto;--karte-prim-min:160px"


def token_block(css, design):
    """Gibt den Token-Block `body[data-design=<design>]{…}` zurück."""
    anfang = css.index(f"body[data-design={design}]{{")
    return css[anfang:css.index("}", anfang)]


class HauptknopfImWebRechts(unittest.TestCase):
    """Im Web steht die Knopfgruppe einer Karte rechts, der Hauptknopf nur so breit wie sein Text (mindestens 160 px); über Token, kein neuer Design-Schalter."""

    def setUp(self):
        """Liest grundlage.css einmal je Test."""
        self.css = lesen("grundlage.css")

    def test_regeln_lesen_die_token(self):
        self.assertIn(KARTE + "{justify-content:var(--karte-knoepfe-lage,normal)}", self.css)
        self.assertIn(KARTE + ">.prim{flex:var(--karte-prim-flex,1 0 auto);min-width:var(--karte-prim-min,0)}", self.css)
        self.assertGreater(self.css.index(KARTE + ">.prim"), self.css.index(".knoepfe .prim{flex:1 0 auto}"))   # gleiche Spezifität: muss danach stehen

    def test_web_setzt_die_token(self):
        self.assertIn(WEB_TOKEN, token_block(self.css, "web"))

    def test_handy_behaelt_volle_breite(self):
        self.assertNotIn("--karte-prim-flex", token_block(self.css, "handy"))   # Rückfall 1 0 auto: volle Breite


if __name__ == "__main__":
    unittest.main()
