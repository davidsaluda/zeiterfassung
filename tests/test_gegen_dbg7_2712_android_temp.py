# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 7 (27.12.2026) zur Android-Hülle: Der Ordner für Wegwerf-Dateien fehlt.

Beobachtet im Emulator (Speicher voll, dann Zwischenspeicher der App gelöscht): „Jetzt sichern“ meldete dauernd „Das Sicherungsziel ist nicht erreichbar“,
weil Python seinen Temp-Ordner (cache/chaquopy/tmp) nicht mehr fand; erst ein Neustart der App legte ihn wieder an. Sicherung, Wiederherstellen und
Prüfung legen ihn nun bei Bedarf selbst neu an. Alle Daten sind erfunden."""
import os
import shutil
import tempfile
import unittest
import unittest.mock

import pruefdaten
from daten import sicherung
from daten.db import Db


class TempOrdnerFehlt(unittest.TestCase):
    """Ein gelöschter Temp-Ordner (Android räumt bei Platzmangel den Zwischenspeicher) bricht Sicherung und Prüfung nicht."""

    def setUp(self):
        """Legt Datenordner und Datenbank mit Prüfdatensatz an und lenkt Python auf einen Temp-Ordner, den es nicht gibt."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, ignore_errors=True)
        self.db = Db(os.path.join(self.ordner, "zeiterfassung.db"))
        pruefdaten.befuellen(self.db)
        self.temp = os.path.join(self.ordner, "cache", "tmp")
        muster = unittest.mock.patch.object(tempfile, "tempdir", self.temp)
        muster.start()
        self.addCleanup(muster.stop)

    def test_wegwerf_ordner_wird_neu_angelegt(self):
        """Der Hilfsaufruf liefert einen vorhandenen Ordner, auch wenn der Temp-Ordner fehlt."""
        self.assertFalse(os.path.isdir(self.temp))
        self.assertTrue(os.path.isdir(sicherung.wegwerf_ordner()))

    def test_sicherung_bytes_ohne_temp_ordner(self):
        """Die Kopie der Datenbank für „Jetzt sichern“ gelingt, obwohl der Temp-Ordner fehlt."""
        self.assertGreater(len(self.db.sicherung_bytes()), 0)

    def test_sicherung_pruefen_ohne_temp_ordner(self):
        """Die Prüfung einer Sicherungsdatei vor „Wiederherstellen“ gelingt ohne Temp-Ordner."""
        kopie = os.path.join(self.ordner, "quelle.db")
        with open(kopie, "wb") as f:
            f.write(self.db.sicherung_bytes())
        Db.sicherung_pruefen(kopie)


if __name__ == "__main__":
    unittest.main()
