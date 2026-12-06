# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hinweis unter „Erinnerung an Sicherung nach … Tagen“ nennt die Rot-Grenze so, wie konfig sie rechnet (Entscheidung des Entwicklers 29.11.2026: 60/180)."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import konfig  # noqa: E402
from webtext import lesen  # noqa: E402

FAKTOR_WORT = {2: "doppelten", 3: "dreifachen", 4: "vierfachen"}


class HinweisRotGrenze(unittest.TestCase):
    """Text und Rechnung der Rot-Grenze stimmen überein."""

    def test_hinweis_nennt_faktor_und_mindestens(self):
        js = lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertIn(f"rot nach der {FAKTOR_WORT[konfig.SICHERUNG_ROT_FAKTOR]} Zeit, mindestens nach {konfig.SICHERUNG_ROT_TAGE} Tagen.", js)


if __name__ == "__main__":
    unittest.main()
