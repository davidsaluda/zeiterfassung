# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tag mit Pause −1 (alte Fassungen, regeln.PAUSE_AUS) darf in Exporten nie als „-1:59“ erscheinen."""
import os
import sys
import tempfile
import unittest
from datetime import date

from ausgabe import export
from kern import bericht
from daten import db as dbmod
from kern.zeit import fmt_pause


class PauseAusImExport(unittest.TestCase):
    """fmt_pause und alle_tage mit Pause −1."""

    def test_fmt_pause_negativ_ist_null(self):
        self.assertEqual(fmt_pause(-1), "00:00")
        self.assertEqual(fmt_pause(30), "00:30")

    def test_alle_tage_pause_minus_eins(self):
        with tempfile.TemporaryDirectory() as ordner:
            db = dbmod.Db(os.path.join(ordner, "t.db"))
            db.tag_setzen(date(2026, 11, 2), 0, 480, "", "", kommen=480, gehen=960, pause=-1)
            zeile = export.alle_tage(db)[0]
            self.assertEqual(zeile["pause"], "00:00")

    def test_monat_zeile_pause_minus_eins(self):
        with tempfile.TemporaryDirectory() as ordner:
            db = dbmod.Db(os.path.join(ordner, "t.db"))
            db.tag_setzen(date(2026, 11, 2), 0, 480, "", "", kommen=480, gehen=960, pause=-1)
            zeile = bericht.monat(db, 2026, 11)["tage"][1]
            self.assertEqual(zeile["pause"], "00:00")


if __name__ == "__main__":
    unittest.main()
