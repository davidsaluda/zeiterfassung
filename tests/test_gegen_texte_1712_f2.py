# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fix-Release 17.12.2026, App-Texte außerhalb der Hilfe (Stilblatt Texte): Dienstbefreiung mit Beispiel Feuerwehreinsatz statt Arzttermin,
ein Name „Notiz“ für die Tages-Notiz (die Spalte „Anmerkung“ im Monatsnachweis bleibt) und „Kachel“ statt „Karte“ oder „Kasten“
in sichtbaren Texten. Kommentare, interne Namen und die Hilfe (eigenes Team) prüft dieser Test nicht."""
import os
import re
import unittest

STAMM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WEB = os.path.join(STAMM, "app", "web")
HILFE = os.path.join("seiten", "hilfe.js")
KOMMENTAR = re.compile(r"^\s*//.*$|\s{2,}//.*$")             # ganze Kommentarzeile oder Kommentar hinter dem Code (Projektstil: mit Abstand)
ALTES_WORT = re.compile(r"(?<![A-Za-zÄÖÜäöüß])(Karten?|Kasten|Kästen|Hauptkarte)(?![A-Za-zÄÖÜäöüß])")


def web(*teile: str) -> str:
    """Inhalt einer Datei unter app/web."""
    with open(os.path.join(WEB, *teile), encoding="utf-8") as f:
        return f.read()


def oberflaeche_dateien():
    """Relative Pfade aller Skripte der Oberfläche ohne die Hilfe."""
    for wurzel, _, namen in os.walk(WEB):
        for name in namen:
            pfad = os.path.relpath(os.path.join(wurzel, name), WEB)
            if name.endswith(".js") and pfad != HILFE and "vendor" not in pfad:
                yield pfad


class DienstbefreiungBeispiel(unittest.TestCase):
    """Beispiel der Dienstbefreiung ist der Feuerwehreinsatz, nie der Arzttermin."""

    def test_sondertage_hinweis(self):
        zeile = next(z for z in web("seiten", "sondertage.js").splitlines() if "BEFREIT_NAME" in z and "Stunden" in z and "hinweis" in z)
        self.assertIn("Feuerwehreinsatz, Ehrenamt", zeile)
        self.assertNotIn("Arzttermin", zeile)

    def test_demo_ohne_arzttermin(self):
        with open(os.path.join(STAMM, "app", "daten", "demo.py"), encoding="utf-8") as f:
            self.assertFalse("Arzttermin" in f.read(), "Arzttermin in demo.py")


class NotizEinName(unittest.TestCase):
    """Die Tages-Notiz heißt sichtbar „Notiz“, nicht „Anmerkung“."""

    def test_tagblatt_feld(self):
        self.assertIn('<label for="e-notiz">Notiz</label>', web("bausteine", "tagblatt.js"))

    def test_suche_feld(self):
        self.assertIn('<label for="s-text">Text in der Notiz</label>', web("seiten", "suche.js"))

    def test_monatsnachweis_spalte_bleibt(self):
        self.assertIn('"Stunden", "Anmerkung"]', web("seiten", "monatsnachweis.js"))


class KachelStattKarte(unittest.TestCase):
    """Sichtbare Texte der Oberfläche sagen „Kachel“, nicht „Karte“ oder „Kasten“ (Bezeichner wie syncKarte bleiben)."""

    def test_keine_karte_in_texten(self):
        funde = []
        for pfad in oberflaeche_dateien():
            for nr, zeile in enumerate(web(pfad).splitlines(), 1):
                if ALTES_WORT.search(KOMMENTAR.sub("", zeile)):
                    funde.append(f"{pfad}:{nr}")
        self.assertEqual(funde, [])


if __name__ == "__main__":
    unittest.main()
