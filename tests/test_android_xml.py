# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Jede XML-Datei der Android-Hülle ist gültiges XML (Release 06.12.2026: „--“ in einem Kommentar von fenster.xml brach den Gradle-Bau ab,
die anderen Tests sahen es nicht)."""
import glob
import os
import unittest
import xml.etree.ElementTree as ET

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ANDROID = os.path.join(WURZEL, "mobil", "android", "app", "src", "main")


class AndroidXml(unittest.TestCase):
    """Ressourcen und Manifest lassen sich mit dem Standard-Parser lesen (er lehnt wie aapt2 „--“ in Kommentaren ab)."""

    def test_alle_xml_dateien_sind_gueltig(self):
        dateien = glob.glob(os.path.join(ANDROID, "**", "*.xml"), recursive=True)
        self.assertTrue(dateien)
        kaputt = []
        for datei in dateien:
            try:
                ET.parse(datei)
            except ET.ParseError as fehler:
                kaputt.append(f"{os.path.relpath(datei, WURZEL)}: {fehler}")
        self.assertEqual([], kaputt)


if __name__ == "__main__":
    unittest.main()
