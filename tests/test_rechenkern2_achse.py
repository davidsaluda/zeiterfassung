# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tagesrechnung ohne Regelarbeitszeit am Tag der Herbst-Umstellung: die Achse reicht bis GEHEN_MAX_MIN + 60, nichts davon verfällt."""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from daten import konfig  # noqa: E402
from kern import regeln  # noqa: E402


class OhneRegelzeitHerbst(unittest.TestCase):
    """Ohne Regelarbeitszeit und ohne Tagesgrenze zählt jede Minute der Achse."""

    def setUp(self):
        """Schaltet Regelarbeitszeit und Tagesgrenze aus; Aufräumen am Ende."""
        konfig.setzen({"regelzeit_an": False, "tagesgrenze_an": False})
        self.addCleanup(konfig.zuruecksetzen)

    def test_herbsttag_achse_bis_ende_zaehlt(self):
        tag = date(2026, 10, 25)
        achse = lambda w: w + 60 if w >= 180 else w   # noqa: E731  Herbst: ab 03:00 Wanduhr liegt die Achse 60 Minuten vor
        ende = achse(regeln.GEHEN_MAX_MIN)
        self.assertEqual(ende, regeln.GEHEN_MAX_MIN + 60)
        netto, kapp = regeln.tag_rechnen([["ho", 0, ende, regeln.PAUSE_AUS, 0]], tag, True, achse)
        self.assertEqual(kapp["nach"], 0)
        self.assertEqual(netto[0][4], ende)


if __name__ == "__main__":
    unittest.main()
