# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die gemeinsamen Datenbank-Vorlagen der Tests (tests/vorlage.py) räumen ihre Temp-Ordner am Prozessende auf.
Vorher blieb je frisch() ohne Pfad und je Prozess für die Vorlage ein Ordner liegen: im geteilten Temp-Ordner über 2 Mio Einträge,
und jeder Lauf von pruef_design.alte_temp_ordner_loeschen scannte sie (rund 4 s je Gate-Test)."""
import os
import subprocess
import sys
import tempfile
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAMM = "from tests import vorlage\nvorlage.frisch()\nvorlage.frisch()\n"


class VorlageRaeumtAuf(unittest.TestCase):
    """Ein Prozess, der frisch() nutzt, hinterlässt nach dem Ende keine Ordner im Temp-Ordner."""

    def test_temp_ordner_ist_nach_dem_prozess_leer(self):
        """Eigener Temp-Ordner als TMP/TEMP/TMPDIR des Unterprozesses: danach darf nichts darin liegen."""
        with tempfile.TemporaryDirectory() as temp:
            umgebung = {**os.environ, "TMP": temp, "TEMP": temp, "TMPDIR": temp, "PYTHONPATH": os.pathsep.join((os.path.join(WURZEL, "app"), WURZEL))}
            lauf = subprocess.run([sys.executable, "-c", PROGRAMM], cwd=WURZEL, env=umgebung, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(lauf.returncode, 0, lauf.stderr)
            self.assertEqual(os.listdir(temp), [])


if __name__ == "__main__":
    unittest.main()
