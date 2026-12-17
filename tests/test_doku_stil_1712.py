# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Stilblatt Texte (Fix-Release 17.12.2026): Die README nennt sichtbare Flächen „Kachel“ (die große oben „Hauptkachel“),
den freien Text zum Tag „Notiz“, das Bearbeiten-Fenster „Tag-Blatt“ und als Beispiel der Dienstbefreiung den Feuerwehreinsatz."""
import os
import re
import unittest

WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
# Die README der Weitergabe ist eine eigene Fassung; der Doku-Test gilt nur im Quellprojekt (wie test_heute_notiz_1612)
NUR_QUELLPROJEKT = unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")
CODE = re.compile(r"`[^`\n]*`")                     # Bezeichner im Code (`syncKarte`, Feld `karte`) bleiben
VERBOTEN = re.compile(r"(?<!Netz)[Kk]arte|Arzttermin|Tag-Dialog|Schaltfläche|(?<!Spalte „)Anmerkung\b")   # die Spalte „Anmerkung“ im Monatsnachweis bleibt


def readme_ohne_code(datei="README.md"):
    """Liest eine Doku-Datei ohne die Stellen in Backticks."""
    with open(os.path.join(WURZEL, datei), encoding="utf-8") as f:
        return CODE.sub("", f.read())


@NUR_QUELLPROJEKT
class ReadmeStil(unittest.TestCase):
    """Begriffe der README folgen dem Stilblatt."""

    def test_keine_alten_begriffe(self):
        """Weder Karte noch Arzttermin noch Tag-Dialog noch die Anmerkung als Begriff für die Notiz."""
        funde = [z[:80] for z in readme_ohne_code().splitlines() if VERBOTEN.search(z)]
        self.assertEqual([], funde)

    def test_notiz_in_der_hauptkachel(self):
        """Der Knopf „Notiz“ steht in der Hauptkachel."""
        zeile = next(z for z in readme_ohne_code().splitlines() if "**Notiz zum Tag" in z)
        self.assertIn("Hauptkachel", zeile)

    def test_dienstbefreiung_feuerwehreinsatz(self):
        """Erstes Beispiel der Dienstbefreiung ist der Feuerwehreinsatz."""
        self.assertIn("jede bezahlte Freistellung (Feuerwehreinsatz,", readme_ohne_code())

    def test_monats_pdf_teilt_in_der_app(self):
        """Der Knopf „Monatsübersicht als PDF“ teilt in der App vom Home-Bildschirm."""
        zeile = next(z for z in readme_ohne_code().splitlines() if "„Monatsübersicht als PDF“ steht im Kopf" in z)
        self.assertIn("Home-Bildschirm", zeile)

    def test_ausgeblendete_heute_kachel_eindeutig(self):
        """Nach dem Umbenennen heißen beide Flächen Kachel; der Satz nennt die ausgeblendete eindeutig."""
        self.assertIn("ist die Kachel „Heute“ ausgeblendet, nennt die Hauptkachel die Art.", readme_ohne_code())

    def test_fassung_server_docker(self):
        """Sichtbar heißt die Fassung „Server (Docker)“, nicht NAS-Fassung."""
        text = readme_ohne_code()
        self.assertIn("läuft die Fassung Server (Docker) als **ein Container mit Anmeldedienst**", text)
        self.assertNotIn("NAS-Fassung", text)


@NUR_QUELLPROJEKT
class WeitereDokuStil(unittest.TestCase):
    """Auch WEITERGABE, DESKTOP, die Anleitungen in mobil und der Anmeldedienst nutzen die Begriffe des Stilblatts."""

    DATEIEN = ("WEITERGABE.md", "DESKTOP.md", "mobil/README.md", "mobil/web/README.md", "anmeldedienst/README.md", "ENTWICKLER.md")

    def test_keine_alten_begriffe(self):
        """Weder Karte noch Schaltfläche noch Arzttermin noch die Anmerkung als Begriff für die Notiz."""
        for datei in self.DATEIEN:
            with self.subTest(datei=datei):
                funde = [z[:80] for z in readme_ohne_code(datei).splitlines() if VERBOTEN.search(z)]
                self.assertEqual([], funde)

    def test_weitergabe_notiz_und_suche(self):
        """WEITERGABE erklärt die Notiz (300 Zeichen, Kranktage nie im Monatsnachweis) und nennt das Suchfeld „Text in der Notiz“."""
        text = readme_ohne_code("WEITERGABE.md")
        for satz in ("höchstens 300 Zeichen", "An Kranktagen steht sie nie im Monatsnachweis", "„Text in der Notiz“", "Feuerwehreinsatz"):
            self.assertIn(satz, text)


if __name__ == "__main__":
    unittest.main()
