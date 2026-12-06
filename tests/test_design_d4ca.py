# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Funde aus dem Bilder-Ansehen der Runde 2.8 d4c (Seite Einstellungen, Handy 375 px): abgeschnittene Auswahl und zu schmale Felder.

Eigene Datei, weil andere Teams parallel an test_design.py anfügen."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import lesen  # noqa: E402
from test_design import norm, seiten_css  # noqa: E402


class KindKrankUntereinander(unittest.TestCase):
    """Regeln › Kind krank: Neben „Eigener Wert“ zeigte die Auswahl nur „Gesetzlich vers“. Am Handy stehen beide untereinander in voller Breite."""

    def test_reihe_am_handy_einspaltig(self):
        self.assertIn('<div class="reihe kind-krank"><div><label for="kk-dienst">', lesen("seiten/einstellungen_arbeitszeit.js"))
        self.assertIn(".reihe.kind-krank,.reihe.zusatzurlaub{grid-auto-flow:row;grid-template-rows:none;grid-template-columns:minmax(0,1fr)}", norm(seiten_css(["einstellungen"])))


class StundenJeTagZweireihig(unittest.TestCase):
    """Abschnitt bearbeiten › Stunden je Tag: Fünf Felder nebeneinander schnitten „z. B. 6:30“ und „04:00“ ab. Am Handy drei je Reihe, Platzhalter kurz."""

    def test_platzhalter_kurz(self):
        js = lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertIn('placeholder="6:30"', js)
        self.assertNotIn('placeholder="z. B. 6:30"', js)

    def test_drei_spalten_am_handy(self):
        self.assertIn("@media(max-width:479px){.je-tag{grid-template-columns:repeat(3,minmax(0,1fr))}}", norm(seiten_css(["einstellungen"])))


if __name__ == "__main__":
    unittest.main()
