# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Direkter Start mit jeder früheren Schemastufe (nicht über Wiederherstellen): Die Datenbank wird umgestellt, verliert keinen Tag, legt vorher genau
eine Sicherung mit dem alten Stand an und stellt beim zweiten Start nichts mehr um. Nur Wegwerf-Datenbanken mit erfundenen Tagen."""
import glob
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from daten.db import Db  # noqa: E402
from test_wiederherstellen_debug import STAENDE, alte_sicherung  # noqa: E402


class StufenStart(unittest.TestCase):
    """Jede Schemastufe aus der Geschichte startet sauber auf dem heutigen Stand."""

    def test_jede_stufe_startet_ohne_verlust_mit_einer_sicherung(self):
        """Tage bleiben gleich viele, genau eine Kopie „vor-umstellung“ mit den alten Tagen, zweiter Start ohne neue Kopie."""
        for name, stand in STAENDE.items():
            with self.subTest(stand=name):
                ordner = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, ordner, True)
                pfad = os.path.join(ordner, "zeiterfassung.db")
                tage = alte_sicherung(pfad, stand)
                muster = os.path.join(ordner, "sicherung", "vor-umstellung-*.db")
                self.assertEqual(len(Db(pfad).tage_alle()), len(tage))
                kopien = glob.glob(muster)
                self.assertEqual(len(kopien), 1)
                con = sqlite3.connect(kopien[0])
                try:
                    self.assertEqual(con.execute("SELECT COUNT(*) FROM tag").fetchone()[0], len(tage))
                finally:
                    con.close()
                Db(pfad)
                self.assertEqual(glob.glob(muster), kopien)


if __name__ == "__main__":
    unittest.main()
