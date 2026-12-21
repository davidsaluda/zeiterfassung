# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""regeln.summe: Die HO-Grenze gehört zum betrachteten Zeitraum (von bis bis), nicht zu dem Teil, den „Erfassung gültig ab“ übrig lässt."""
import unittest
from datetime import date

from daten import konfig
from kern import regeln
from tests import vorlage


class GrenzeVorDemKuerzen(unittest.TestCase):
    """Entscheidung 21.12.2026: ho_grenze_zeitraum bekommt in summe das von vor dem Kürzen auf ab (CLAUDE.md: Grenze je betrachtetem Zeitraum)."""

    def setUp(self):
        """Regeln mit Grenze 80 %, ab 2027-01-01 Grenze 50 %."""
        vorlage.standard_db(self)
        konfig.aendern({"ho_modus": "grenze", "ho_grenze": 80}, "rueckwirkend")
        konfig.aendern({"ho_grenze": 50}, "ab_datum", "2027-01-01")

    def test_ab_aendert_die_grenze_nicht(self):
        """Laufender Zeitraum Dez bis März (heute 21.12.): Grenze 80, auch wenn ab das von auf Februar hebt (sonst fiele sie auf 50)."""
        tag = regeln.Tag(date(2027, 2, 2), ho=70, dst=30)             # 70 % HO: unter 80, über 50
        r = regeln.summe([tag], [], [], date(2026, 12, 1), date(2027, 3, 31), stichtag=date(2026, 12, 21), ab=date(2027, 2, 1))
        self.assertFalse(r["quote_rot"])
        r = regeln.summe([tag], [], [], date(2027, 2, 1), date(2027, 3, 31), stichtag=date(2026, 12, 21))
        self.assertTrue(r["quote_rot"])                                # künftiger Zeitraum ab Februar: Regel vom ersten Tag (50)


if __name__ == "__main__":
    unittest.main()
