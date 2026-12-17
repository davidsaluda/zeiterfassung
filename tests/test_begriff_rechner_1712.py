# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Stilblatt Texte (Fix-Release 17.12.2026): Das Gerät am Schreibtisch heißt sichtbar „Rechner“, nicht „Computer“ oder „PC“.
Geprüft werden Oberfläche samt Hilfe (ohne Kommentare), die Doku des Repos (ohne Backticks) und das Wiki (ohne Neu-in-*.md).
Ausgenommen sind wörtlich zitierte Fremdtexte wie die Warnung von Windows."""
import glob
import os
import re
import unittest

WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WEB = os.path.join(WURZEL, "app", "web")
WIKI_ORDNER = os.environ.get("ZEITERFASSUNG_WIKI") or os.path.join(os.path.dirname(os.path.abspath(WURZEL)), "zeiterfassung-app.wiki")
KOMMENTAR = re.compile(r"(^|\s)//.*$")              # Zeilen- und Endkommentar; „https://“ hat kein Leerzeichen davor
CODE = re.compile(r"`[^`\n]*`")                     # Bezeichner im Code bleiben
VERBOTEN = re.compile(r"\bComputer|\bPCs?\b")
FREMDTEXTE = ("„Der Computer wurde durch Windows geschützt“",)   # wörtliche Meldung von Windows
DOKU = ("README.md", "WEITERGABE.md", "DESKTOP.md")
# Die Doku-Dateien fehlen in der Weitergabe; der Test gilt dort nur für die Oberfläche (wie test_doku_stil_1712)
NUR_QUELLPROJEKT = unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")


def funde(pfad, ohne):
    """Zeilen einer Datei mit „Computer“ oder „PC“, nachdem das Muster `ohne` und die Fremdtexte entfernt sind."""
    with open(pfad, encoding="utf-8") as f:
        zeilen = list(enumerate(f, 1))
    treffer = []
    for nr, zeile in zeilen:
        text = ohne.sub("", zeile)
        for fremd in FREMDTEXTE:
            text = text.replace(fremd, "")
        if VERBOTEN.search(text):
            treffer.append(f"{os.path.basename(pfad)}:{nr}")
    return treffer


class BegriffRechner(unittest.TestCase):
    """Sichtbare Texte nennen das Gerät „Rechner“."""

    def test_oberflaeche_und_hilfe(self):
        """Kein sichtbarer Text der Oberfläche (Skripte und index.html) nennt „Computer“ oder „PC“."""
        dateien = [os.path.join(o, n) for o, _, ns in os.walk(WEB) for n in ns if n.endswith((".js", ".html"))]
        self.assertEqual([], [t for p in dateien for t in funde(p, KOMMENTAR)])

    @NUR_QUELLPROJEKT
    def test_doku(self):
        """README, WEITERGABE, DESKTOP und die Anleitungen in mobil nennen weder „Computer“ noch „PC“."""
        dateien = [os.path.join(WURZEL, d) for d in DOKU] + glob.glob(os.path.join(WURZEL, "mobil", "**", "*.md"), recursive=True)
        self.assertEqual([], [t for p in dateien for t in funde(p, CODE)])

    @unittest.skipUnless(os.path.isdir(WIKI_ORDNER), "Wiki nicht ausgecheckt")
    def test_wiki(self):
        """Das Wiki (ohne die Seiten Neu-in-*) nennt weder „Computer“ noch „PC“."""
        dateien = [p for p in glob.glob(os.path.join(WIKI_ORDNER, "**", "*.md"), recursive=True)
                   if not os.path.basename(p).startswith("Neu-in-")]
        self.assertEqual([], [t for p in dateien for t in funde(p, CODE)])


if __name__ == "__main__":
    unittest.main()
