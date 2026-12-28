# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Restfund 27.12.2026: Pause, Weiter und Gehen in derselben Minute buchen nichts (_nichts_gebucht); der Pause-Merker darf danach nicht bleiben,
sonst fragt die Stempeluhr am nächsten Tag „Pause seit … nicht beendet“. Nur Wegwerf-Datenbank mit erfundenen Zeiten."""
import unittest
from datetime import datetime

from daten import stempel
from tests.vorlage import standard_db


class PauseMerkerNachGehenInDerselbenMinute(unittest.TestCase):
    """Nach Gehen gilt die Pause als beendet, auch wenn nichts gebucht wird."""

    def test_merker_weg_nach_pause_weiter_gehen(self):
        db = standard_db(self)
        db.stempel_setzen("ho", datetime(2027, 3, 2, 8, 0))
        stempel.stop(db, datetime(2027, 3, 2, 9, 0), als_pause=True)
        self.assertIn("pause", stempel._pause_offen(db))
        stempel.start(db, "ho", datetime(2027, 3, 2, 9, 30, 5))
        r = stempel.stop(db, datetime(2027, 3, 2, 9, 30, 40))
        self.assertTrue(r["leer"])
        self.assertEqual(stempel._pause_offen(db), {})


if __name__ == "__main__":
    unittest.main()
