# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Karte „Im Monat“ am Handy auf derselben Kante wie die übrigen Karten (Fund D11, 12.12.2026).

Am Handy bekommt jedes Kartenkind 16 px Rand (grundlage.css). Kopf und Zählerliste polstern selbst 16 px; mit dem Rand lagen Titel und
Zeilen bei 32 px statt 16 px. Eigene Datei, weil andere Teams parallel an den übrigen test_design*.py anfügen."""
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen, ohne_kommentare  # noqa: E402

HANDY_KINDER_RAND = re.compile(r"body\[data-design=handy\] \.card:not\(\.dash \.kachel\)>\*((?::not\([^)]*\))+)\{margin-left:16px;margin-right:16px\}")


class ImMonatEingerueckt(unittest.TestCase):
    """Kopf und Zählerliste der Karte „Im Monat“ nehmen am Handy keinen zweiten Rand zum eigenen Polster."""

    def ausnahmen(self) -> str:
        """Die :not-Liste der Handy-Regel, die Kartenkindern 16 px Rand gibt."""
        treffer = HANDY_KINDER_RAND.search(ohne_kommentare(lesen("grundlage.css")))
        self.assertIsNotNone(treffer, "Handy-Regel für den Rand der Kartenkinder fehlt")
        return treffer.group(1)

    def test_kopf_ohne_zweiten_rand(self):
        """Der Kopf polstert seitlich selbst (--card-kopf-innen), der Titel steht so bei 16 px wie die h2 der anderen Karten."""
        self.assertIn(":not(.karte-kopf)", self.ausnahmen())
        self.assertRegex(lesen("seiten/monat.css"), r"--card-kopf-innen:12px 16px 4px")

    def test_zaehler_ohne_zweiten_rand(self):
        """Die Zeilen polstern selbst 16 px; ohne Rand reichen ihre Trennlinien wie in den übrigen Karten über die volle Breite."""
        self.assertIn(":not(.zaehler)", self.ausnahmen())


if __name__ == "__main__":
    unittest.main()
