# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wächter: README und ENTWICKLER verweisen nur auf Testdateien und Testklassen, die es gibt.

Nach dem Aufräumen der Tests (Umbau 16.12.) zeigten Verweise wie `test_sicherheit.ExportJsonGemerkt` ins Leere.
"""
import re
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
TESTS = WURZEL / "tests"
DOKUS = ("README.md", "ENTWICKLER.md")
DATEI = re.compile(r"tests/(test_\w+\.py)")
KLASSE = re.compile(r"`(test_\w+)\.([A-Z]\w*)`")
DATEI_KLASSE = re.compile(r"tests/(test_\w+)\.py`\s*\(`([A-Z]\w*)`")         # Datei (`Klasse`)
KLASSE_DATEI = re.compile(r"`([A-Z]\w*)`\s*\(`tests/(test_\w+)\.py`\)")       # `Klasse` (Datei)
GELOESCHT = {"test_schnitt.py"}       # ENTWICKLER nennt ihn ausdrücklich als gelöscht (Runde 2.9)
QUELLPROJEKT = (WURZEL / "werkzeuge" / "bauen" / "weitergabe_bauen.py").is_file()   # die Weitergabe-Kopie lässt Tests weg (OHNE_TESTS), die die Doku nennt


def vorhanden(modul, name):
    """True, wenn tests/<modul>.py die Klasse oder Konstante `name` auf oberster Ebene festlegt."""
    datei = TESTS / f"{modul}.py"
    return datei.is_file() and re.search(rf"^(class {name}\b|{name}\s*=)", datei.read_text(encoding="utf-8"), re.M) is not None


def befunde(text):
    """Liefert die Verweise aus `text`, deren Testdatei oder Testklasse unter tests/ fehlt."""
    fehlend = [name for name in DATEI.findall(text) if name not in GELOESCHT and not (TESTS / name).is_file()]
    paare = KLASSE.findall(text) + DATEI_KLASSE.findall(text) + [(modul, name) for name, modul in KLASSE_DATEI.findall(text)]
    return fehlend + [f"{modul}.{name}" for modul, name in paare if not vorhanden(modul, name)]


class DokuTestverweise(unittest.TestCase):
    """Jeder Testverweis in der Doku trifft eine vorhandene Datei oder Klasse."""

    @unittest.skipUnless(QUELLPROJEKT, "nur im Quellprojekt (die Weitergabe-Kopie hat nicht alle Testdateien)")
    def test_verweise_vorhanden(self):
        """README und ENTWICKLER nennen keine verschwundenen Testdateien oder Testklassen."""
        for doku in DOKUS:
            with self.subTest(doku=doku):
                self.assertEqual(befunde((WURZEL / doku).read_text(encoding="utf-8")), [])

    def test_probe_schlaegt_an(self):
        """Ein erfundener Verweis wird gemeldet, ein echter nicht."""
        self.assertEqual(befunde("`test_doku_testverweise.Fehlt` tests/test_gibtsnicht.py"),
                         ["test_gibtsnicht.py", "test_doku_testverweise.Fehlt"])
        self.assertEqual(befunde("`test_doku_testverweise.DokuTestverweise`"), [])

    def test_probe_datei_mit_klasse_in_klammern(self):
        """Verweise der Form Datei (`Klasse`) und `Klasse` (Datei) werden geprüft; Konstanten der Testdatei zählen als vorhanden."""
        datei = "`tests/test_doku_testverweise.py`"
        self.assertEqual(befunde(f"{datei} (`Fehlt`), `AuchWeg` ({datei})"),
                         ["test_doku_testverweise.Fehlt", "test_doku_testverweise.AuchWeg"])
        self.assertEqual(befunde(f"{datei} (`DokuTestverweise`), `GELOESCHT` ({datei})"), [])


if __name__ == "__main__":
    unittest.main()
