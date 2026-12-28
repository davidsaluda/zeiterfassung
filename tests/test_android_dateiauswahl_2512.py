# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fehlersuche Android-Hülle 25.12.2026: Gibt es auf dem Gerät keine Dateiauswahl (Dateien-App abgeschaltet, Kiosk), stürzt die Hülle nicht ab,
und die Seite wartet nicht ewig auf eine Antwort der Dateiauswahl."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java"))
STRINGS = _lesen(HAUPT, "res", "values", "strings.xml")


class OhneDateiauswahl(unittest.TestCase):
    """Jeder Start einer Dateiauswahl geht über eine Hilfe, die ActivityNotFoundException abfängt."""

    def test_kein_ungeschuetzter_start(self):
        """startActivityForResult steht nur noch in der Hilfe auswahlStarten."""
        self.assertEqual(len(re.findall(r"startActivityForResult\(", JAVA)), 1)
        rumpf = _rumpf(JAVA, "private boolean auswahlStarten(")
        self.assertIn("startActivityForResult(", rumpf)
        self.assertIn("catch (ActivityNotFoundException", rumpf)
        self.assertIn("R.string.keine_dateiauswahl", rumpf)

    def test_text_vorhanden(self):
        """Der Hinweistext steht in strings.xml."""
        self.assertIn('name="keine_dateiauswahl"', STRINGS)

    def test_dateiwahl_wird_beantwortet(self):
        """Scheitert der Start, bekommt die Seite null (kein hängendes Auswahlfeld)."""
        rumpf = _rumpf(JAVA, "public boolean onShowFileChooser(")
        self.assertIn("auswahlStarten(wahl, DATEI_WAEHLEN)", rumpf)
        self.assertIn("antwort.onReceiveValue(null)", rumpf.split("auswahlStarten(wahl, DATEI_WAEHLEN)")[1])

    def test_download_und_ordner_nutzen_die_hilfe(self):
        """Speichern-Dialog und Ordnerwahl starten über die Hilfe; bei Fehlschlag bleibt kein Speicherziel stehen."""
        self.assertIn("auswahlStarten(ziel, DATEI_SPEICHERN)", JAVA)
        self.assertIn("auswahlStarten(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), ORDNER_WAEHLEN)", JAVA)
        self.assertRegex(JAVA, r"if \(!auswahlStarten\(ziel, DATEI_SPEICHERN\)\) \{\s*zuSpeichern = null;")


if __name__ == "__main__":
    unittest.main()
