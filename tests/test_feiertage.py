# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import unittest
from datetime import date
from kern.feiertage import ostern, feiertage, ist_frei, freie_tage


class T(unittest.TestCase):
    """Prüft die Feiertage: Ostern, das Jahr 2027, freie Tage und ihre Namen."""
    def test_ostern(self):
        self.assertEqual(ostern(2027), date(2027, 3, 28))
        self.assertEqual(ostern(2028), date(2028, 4, 16))

    def test_2027(self):
        f = feiertage(2027)
        for d in [(1, 1), (1, 6), (3, 26), (3, 29), (5, 1), (5, 6), (5, 17), (5, 27), (10, 3), (11, 1), (12, 25), (12, 26)]:
            self.assertIn(date(2027, *d), f)
        self.assertNotIn(date(2027, 8, 15), f)

    def test_frei(self):
        self.assertTrue(ist_frei(date(2027, 12, 24)))
        self.assertTrue(ist_frei(date(2027, 12, 31)))
        self.assertTrue(ist_frei(date(2027, 8, 15)))   # Sonntag
        self.assertFalse(ist_frei(date(2028, 8, 15)))  # Dienstag, kein Feiertag
        self.assertTrue(ist_frei(date(2028, 8, 15), {date(2028, 8, 15)}))

    def test_namen(self):
        self.assertEqual(freie_tage(2027)[date(2027, 12, 24)], "Heiligabend")


if __name__ == "__main__":
    unittest.main()
