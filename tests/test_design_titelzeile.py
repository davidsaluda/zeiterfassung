# Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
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

    def test_am_handy_links_vor_der_wolke(self):
        """Gleiche Ordnung wie die Wolke; die Folge im DOM (schnellSymbole) setzt es davor."""
        self.assertRegex(alle_stile(), r"body\[data-design=handy\]\.kopfleiste#titel-hilfe[,{][^{}]*\{order:2")


class SpalteRechnetMitDemKopf(unittest.TestCase):
    """Die Tag-Spalte beginnt am Kopfende; der Kopf ist je nach Breite ein- oder zweizeilig (Reiterleiste unter dem Titel). Eine feste Zahl passte nie für beide."""

    def test_kopfende_wird_gemessen(self):
        js = lesen("anlauf.js")
        self.assertIn("new ResizeObserver(kopfEndeMerken).observe($(KOPF))", js)
        self.assertIn('setProperty("--kopf-unten"', js)


if __name__ == "__main__":
    unittest.main()
