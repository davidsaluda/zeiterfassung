# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegenprobe zur Textersetzung (Runde 2.1): sucht in der ganzen Oberfläche nach Wendungen, die nach „Abgleich“ zu „Synchronisierung“ falsch geworden wären."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # tests/webtext.py auch bei „-m unittest tests.test_texte_muster“
import webtext  # noqa: E402

FALSCH = {
    "zur Beispiel": r"\bzur Beispiel\b",
    "Fürwort er nach „Synchronisierung“": r"Synchronisierung[^.<]{0,60}\.\s+[^.<]{0,60}\b(?:geht|läuft|ist|hat|kann|muss) er\b",
    "gleicht … ab": r"\b[Gg]leich(?:t|en|st)\b(?:\s+[^\s.,:;<>\"`()]+){0,12}?\s+ab\b",
    "mit synchronisiert": r"\bmit synchronisier(?:t|en)\b",
    "Spaltenkopf DST": r"<th>(?:T )?DST</th>",
    "Wort „Abgleich“ im Satz": r"(?<![\w/#.-])(?:der|die|den|dem|des|einen|zum|beim|im) Abgleich\b",
    "Homeoffice-Übersicht männlich": r"\b(?:den|im|Der|des) Homeoffice-Übersicht",
}


class TextMusterTest(unittest.TestCase):
    """Jedes Muster darf in der Oberfläche nicht vorkommen."""

    def test_keine_falschen_wendungen(self):
        """Findet kein Muster aus FALSCH in app.js (alle Skripte hintereinander)."""
        js = webtext.lesen("app.js")
        for name, muster in FALSCH.items():
            with self.subTest(name):
                self.assertEqual(re.findall(muster, js), [], name)


if __name__ == "__main__":
    unittest.main()
