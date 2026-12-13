# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fund F27 (12.12.2026): „heute“ ist in der Oberfläche das Datum der Ortszeit. new Date().toISOString() liefert UTC und läge
zwischen Mitternacht und 01:00 (Sommerzeit 02:00) auf dem Vortag: Gleitzeit- und Freizeitkonto wären mit gestern vorbelegt,
„Erfassung gültig ab“ sperrte heute."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import GESAMT_SKRIPT, lesen, ohne_kommentare  # noqa: E402

# Heutiges Datum aus dem UTC-Zeitstempel
HEUTE_UTC = re.compile(r"new Date\(\)\.toISOString\(\)\.slice\(0,\s*10\)")


class HeuteInOrtszeit(unittest.TestCase):
    """Kein Skript nimmt das heutige Datum aus toISOString."""

    def test_kein_heute_aus_utc(self):
        """Alle Skripte der Oberfläche nutzen für „heute“ die Ortszeit (datumZuIso)."""
        self.assertEqual(HEUTE_UTC.findall(ohne_kommentare(lesen(GESAMT_SKRIPT))), [])


if __name__ == "__main__":
    unittest.main()
