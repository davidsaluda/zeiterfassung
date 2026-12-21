# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hilfe „Einstellungen“ gegen den Code: Eingabeform von Daten und Zahlen in den Regeln (Prüfung 21.12.2026)."""
import os
import re
import unittest

import server
from daten import konfig

WEB = os.path.join(os.path.dirname(server.__file__), "web")


def eintrag(schluessel):
    """Zeile eines Hilfe-Eintrags aus app/web/seiten/hilfe.js."""
    with open(os.path.join(WEB, "seiten", "hilfe.js"), encoding="utf-8") as f:
        return re.search(r"^  %s: \{.*$" % schluessel, f.read(), re.M).group(0)


class HilfeEinstellungenEingaben(unittest.TestCase):
    """Die Hilfe „Ab wann gelten geänderte Regeln?“ beschreibt die Felder so, wie sie in der Oberfläche stehen."""

    def test_daten_sind_datumsfelder_nur_frist_und_stichtag_als_text(self):
        """Datumsfelder wählt man aus; nur Frist und Stichtag tippt man als TT.MM. (nicht als JJJJ-MM-TT)."""
        e = eintrag("gueltigkeit")
        self.assertNotIn("JJJJ-MM-TT", e)
        self.assertIn("TT.MM.", e)

    def test_nur_wochenstunden_und_fasching_mit_komma(self):
        """Nur Wochenstunden und Faschingsdienstag-Stunden dürfen ein Komma haben, alle anderen Zahlen sind ganz (konfig.FELD_PRUEFUNGEN)."""
        e = eintrag("gueltigkeit")
        self.assertNotIn("Zahlen in den Regeln und Einstellungen sind ganze Zahlen", e)
        self.assertRegex(e, r"Wochenstunden[^<]*Faschingsdienstag[^<]*Komma|Komma[^<]*Wochenstunden[^<]*Faschingsdienstag")
        kommafelder = {k for k, f in konfig.FELD_PRUEFUNGEN.items() if f in (konfig._fasching_std, konfig._wochenstunden)}
        self.assertEqual(kommafelder, {"fasching_std", "wochenstunden"})
