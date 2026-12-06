# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Schneller Seitenwechsel während die Urlaubsplanung lädt: #planung fehlt dann, kein TypeError „reading 'isConnected'“ in der Konsole (Befund Debugging 29.11.2026)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import lesen  # noqa: E402


class PlanungOhneZiel(unittest.TestCase):
    """Das Nachladen der Planung prüft #planung mit ?. (das Ziel kann nach einem Seitenwechsel fehlen)."""

    def test_kein_zugriff_auf_fehlendes_ziel(self):
        js = lesen("seiten/urlaub.js")
        self.assertNotIn("!ziel.isConnected", js)
        self.assertNotIn("if (ziel.isConnected)", js)
        self.assertIn("ziel?.isConnected", js)


if __name__ == "__main__":
    unittest.main()
