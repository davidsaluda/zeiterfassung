# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kopf der Seite: Titel allein, das „?“ als rundes Symbol in der Symbolleiste (Auftrag 23.11.2026; vorher neben dem Titel in einer Titelzeile),
und die Tag-Spalte am Rechner rechnet mit dem gemessenen Kopfende."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import alle_stile  # noqa: E402
from webtext import lesen  # noqa: E402


class TitelStehtAllein(unittest.TestCase):
    """Seit das „?“ in der Symbolleiste steht (Auftrag 23.11.2026), steht der Titel wieder allein im Kopf; die Titelzeile von heute Nacht ist weg."""

    def test_keine_titelzeile(self):
        self.assertNotIn("titel-zeile", alle_stile())
        self.assertNotIn("titel-zeile", lesen("index.html"))

    def test_versteckt_bleibt_versteckt(self):
        """button.rund setzt display:inline-flex; ohne die Regel stünde das „?“ auch auf der Hilfe und bei Modul Hilfe aus."""
        self.assertIn("#titel-hilfe[hidden]{display:none!important}", alle_stile())

    def test_feste_plaetze(self):
        """UX-Prüfung 05.12.2026 Punkt 12: Am Handy fällt kein Symbol je Seite weg (die Lücke ist schmaler, damit Zurück und sechs Symbole passen);
        auf der Hilfe bleibt der Platz des „?“ leer, damit am Rechner die Symbole nicht nachrücken. Modul Hilfe aus bleibt hidden (überall gleich)."""
        css = alle_stile()
        self.assertNotRegex(css, r"zurueck\.da[^{}]*#(suche-knopf|zu-heute)\{display:none")      # je Seite (mit Zurück) fällt nichts weg
        self.assertNotRegex(css, r"kopfleiste[^{}]*#zu-heute\{display:none")
        self.assertIn("#titel-hilfe.leer-platz{visibility:hidden}", css)
        self.assertIn('k.classList.toggle("leer-platz", seite === "hilfe")', lesen("bausteine/blatt.js"))

    def test_feste_plaetze_auch_mit_bildlaufleiste(self):
        """Punkt 12, Gegentest mit echter Bildlaufleiste: Die Lücke rechnet mit der Breite der Kopfleiste (100 %), nicht des Fensters (100vw zählt
        die Leiste mit, die Zeile brach dann mit Zurück um); die Rinne der Leiste ist am Handy immer reserviert, sonst rücken die Symbole je
        nach Seitenlänge um ihre Breite. Die Rinne nur bis 560 px Fensterbreite: Darüber steht die Hülle (höchstens 560 px) mittig, und eine
        Rinne von 15 px legte ihre Kanten auf halbe Pixel (test_design_ganze_pixel)."""
        css = alle_stile()
        self.assertNotRegex(css, r"kopfleiste\{gap:[^}]*100vw")
        self.assertRegex(css, r"body\[data-design=handy\]\.kopfleiste\{gap:var\(--a-2\)\}")   # seit D12 (Plan 09.12.2026) nur noch drei Symbole: feste 8 px
        self.assertRegex(css, r"@media\(max-width:560px\)\{html:has\(>body\[data-design=handy\]\)\{scrollbar-gutter:stable\}\}")

    def test_am_handy_links_vor_der_wolke(self):
        """Gleiche Ordnung wie die Wolke; seit D12 füllt sich die Zeile von rechts (order 6 = links neben der Lupe)."""
        self.assertRegex(alle_stile(), r"body\[data-design=handy\]\.kopfleiste#titel-hilfe\{order:6\}")   # seit D12 füllt sich die Zeile von rechts: 6 = links neben der Lupe (5)


class SpalteRechnetMitDemKopf(unittest.TestCase):
    """Die Tag-Spalte beginnt am Kopfende; der Kopf ist je nach Breite ein- oder zweizeilig (Reiterleiste unter dem Titel). Eine feste Zahl passte nie für beide."""

    def test_kopfende_wird_gemessen(self):
        js = lesen("anlauf.js")
        self.assertIn("new ResizeObserver(kopfEndeMerken).observe($(KOPF))", js)
        self.assertIn('setProperty("--kopf-unten"', js)


if __name__ == "__main__":
    unittest.main()
