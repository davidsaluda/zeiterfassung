# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tag der Arbeit (01.05.) fällt in manchen Jahren auf Christi Himmelfahrt (2008, 2160): ein Tag, ein Feiertag, aber der feste Feiertag
bleibt „Tag der Arbeit“, damit ein eigener jährlicher 01.05. in jedem Jahr gleich abgewiesen wird."""
import unittest
from datetime import date

from kern import feiertage

WERTE = {"bundesland": "BY", "feiertage_aus": [], "himmelfahrt_frei": False, "feiertage_eigen": [["05-01", "Eigener"]]}


class TagDerArbeitAmHimmelfahrtstag(unittest.TestCase):
    """Eigener 01.05. wird in allen Jahren rund um 2008 und 2160 mit demselben Namen abgewiesen."""

    def test_namen_je_jahr_gleich(self):
        """eigene_pruefen meldet 2006 bis 2009 und 2159 bis 2161 immer „Tag der Arbeit“."""
        for jahr in (2006, 2007, 2008, 2009, 2159, 2160, 2161):
            with self.subTest(jahr=jahr):
                with self.assertRaisesRegex(ValueError, r"^Am 01\.05\. ist schon ein Feiertag \(Tag der Arbeit\)$"):
                    feiertage.eigene_pruefen(WERTE, jahr)

    def test_zaehlung_unveraendert(self):
        """Der Tag bleibt genau ein Feiertag, 2008 mit dem Namen Christi Himmelfahrt (Anzeige und Zählung wie bisher)."""
        self.assertEqual(feiertage.feiertage(2008)[date(2008, 5, 1)], "Christi Himmelfahrt")


if __name__ == "__main__":
    unittest.main()
