# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Stilblatt Texte (Fix-Release 17.12.2026) in der Oberfläche: Die große Kachel oben auf dem Live-Stand heißt „Hauptkachel“,
nicht „Hauptkarte“ oder „Heute“ (die kleine Kachel „Heute“ lässt sich anordnen); der freie Text zum Tag heißt „Notiz“.
Die Hilfe prüft test_hilfe_texte_1712; Kommentare und interne Namen bleiben."""
import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")
KOMMENTAR = re.compile(r"(^|\s)//.*$")              # Zeilen- und Endkommentar; „https://“ hat kein Leerzeichen davor
VERBOTEN = re.compile(r"Hauptkarte|[Kk]arte „Heute“|„Heute“ mit der Stempeluhr|Anmerkung")
SPALTE_ANMERKUNG = '"Anmerkung"'                     # Spaltenname im Monatsnachweis bleibt (dokument.NACHWEIS_SPALTEN)


def oberflaeche_dateien():
    """Alle Skripte und index.html der Oberfläche außer der Hilfe."""
    for ordner, _, dateien in os.walk(WEB):
        for name in dateien:
            if name.endswith((".js", ".html")) and name != "hilfe.js":
                yield os.path.join(ordner, name)


def sichtbare_zeilen(pfad):
    """Zeilen einer Datei ohne Kommentare, mit Dateiname und Nummer."""
    with open(pfad, encoding="utf-8") as f:
        for nr, zeile in enumerate(f, 1):
            yield f"{os.path.relpath(pfad, WEB)}:{nr}", KOMMENTAR.sub("", zeile)


class OberflaecheStil(unittest.TestCase):
    """Sichtbare Texte der Oberfläche folgen dem Stilblatt."""

    def test_keine_alten_begriffe(self):
        """Weder Hauptkarte noch Karte „Heute“ noch die Anmerkung (außer der Spalte im Monatsnachweis)."""
        funde = [ort for pfad in oberflaeche_dateien() for ort, zeile in sichtbare_zeilen(pfad)
                 if VERBOTEN.search(zeile.replace(SPALTE_ANMERKUNG, ""))]
        self.assertEqual([], funde)

    def test_kacheln_anpassen_nennt_die_hauptkachel(self):
        """Der Hinweis unter „Kacheln anpassen“ nennt die feste Kachel oben „Hauptkachel“, ohne Stempeluhr (die fehlt, wenn ihr Modul aus ist)."""
        with open(os.path.join(WEB, "seiten", "einstellungen_aussehen.js"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("Die Hauptkachel steht immer oben.", text)
        self.assertNotIn("Hauptkachel mit der Stempeluhr", text)


if __name__ == "__main__":
    unittest.main()
