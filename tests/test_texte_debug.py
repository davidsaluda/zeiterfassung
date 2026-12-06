# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team Texte: sichtbare Texte einheitlich (Menüwege, „zum Beispiel“, Mehrzahl, Satzzeichen der Meldungen, Zeitraum-Fehler).
Nur Wortlaut; geprüft wird der Quelltext der Oberfläche (alle Skripte wie im Browser) und die Meldungen des Servers."""
import os
import re
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from daten import rueckgaengig, stempel  # noqa: E402
from kern import planung  # noqa: E402
from routen import routen_bericht  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
KOMMENTAR = re.compile(r"(?:^|\s)//\s.*$", re.M)                     # Kommentar am Zeilenende oder als ganze Zeile (nicht „https://“)
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`')   # Text in "…" oder `…`
EINSETZUNG = re.compile(r"\$\{[^{}]*\}")                                  # ${…} in Vorlagen: Code, kein sichtbarer Text
PLATZHALTER_BEISPIEL = re.compile(r"z\. B\. [−\d:,-]+")                    # Platzhalter im Eingabefeld, dort reicht der Platz nicht
HILFE = "seiten/hilfe.js"
MENUEWEG_ARBEITSZEIT = "Einstellungen → Arbeitszeit und Regeln"        # wie weg("einstellungen", "arbeitszeit") am Rechner


def oberflaeche() -> str:
    """Alle Skripte der Oberfläche wie im Browser, ohne die Hilfe (deren Inhalte gleicht das Team Hilfe-Wiki ab)."""
    return "\n".join(webtext.lesen(n) for n in webtext.skripte() if n != HILFE)


def code(text: str) -> str:
    """Quelltext ohne //-Kommentare: Kommentare sind keine sichtbaren Texte."""
    return KOMMENTAR.sub("", text)


def texte(js: str) -> list:
    """Alle Texte in Anführungszeichen oder Vorlagen eines Skripts, ohne ${…}-Einsetzungen."""
    return [EINSETZUNG.sub(" ", a or b) for a, b in LITERAL.findall(code(js))]


def quelle(*teile: str) -> str:
    """Eine Datei unter app/ als Text."""
    with open(os.path.join(APP, *teile), encoding="utf-8") as f:
        return f.read()


class Menuewege(unittest.TestCase):
    """Wege in Texten heißen wie die Seiten und nutzen den Trenner von weg() („ → “), nicht „›“ oder ein Komma."""

    def test_kein_alter_trenner_in_der_oberflaeche(self):
        js = code(oberflaeche())
        self.assertEqual(re.findall(r"Einstellungen ›[^\"`]{0,30}", js), [])
        self.assertNotIn("Einstellungen, Aussehen", js)

    def test_stempeluhr_meldungen_mit_seitenname(self):
        for text in (stempel.ENDE_AM_STARTTAG, stempel.GEHEN_NACH_MITTERNACHT):
            with self.subTest(text):
                self.assertIn(MENUEWEG_ARBEITSZEIT, text)

    def test_eintrag_ueber_mitternacht_wie_server(self):
        self.assertIn('Über Mitternacht unter ${weg("einstellungen", "arbeitszeit")} erlauben.', webtext.lesen("bausteine/tagblatt.js"))


class Abkuerzungen(unittest.TestCase):
    """In Meldungen und Hinweisen steht „zum Beispiel“ aus; nur Platzhalter in Eingabefeldern dürfen kurz „z. B.“ sagen."""

    def test_oberflaeche_ohne_z_b_ausser_platzhalter(self):
        js = re.sub(r'placeholder="[^"$]*"', "", oberflaeche())
        kurz = [t for t in texte(js) if "z. B." in t and not PLATZHALTER_BEISPIEL.fullmatch(t.strip(' "'))]
        self.assertEqual(kurz, [])

    def test_server_meldung_rueckgaengig(self):
        self.assertNotIn("z. B.", rueckgaengig.GEAENDERT)


class Mehrzahl(unittest.TestCase):
    """Keine Mehrzahl in Klammern („Konflikt(e)“): Die Oberfläche wählt Einzahl oder Mehrzahl selbst."""

    def test_keine_klammer_mehrzahl(self):
        klammer = re.compile(r"(?<![\w.$])[A-ZÄÖÜ][a-zäöü]+\((?:e|n|en|s)\)(?=[ ,])")   # Wort mit Endung in Klammern, nicht String(s) im Code
        self.assertEqual([m.group(0) for t in texte(oberflaeche()) for m in klammer.finditer(t)], [])


class Meldungen(unittest.TestCase):
    """Jede feste Meldung (toast mit Text) endet mit einem Satzzeichen, wie die meisten schon."""

    def test_toasts_mit_satzzeichen(self):
        js = code(oberflaeche())
        ohne = [t for t in re.findall(r"toast\((?:\"([^\"]*)\"|`([^`]*)`)", js) for t in t if t and not re.search(r"[.!?)(]$", t)]
        ohne += [t for a, b in re.findall(r"toast\(\w+ \? \"([^\"]*)\" : \"([^\"]*)\"\)", js) for t in (a, b) if not re.search(r"[.!?)(]$", t)]
        self.assertEqual(ohne, [])

    def test_github_ohne_doppeltes_jetzt(self):
        self.assertFalse("Jetzt „Jetzt" in oberflaeche(), "doppeltes „Jetzt“ in der Meldung nach dem Verbinden mit GitHub")


class Zeitraum(unittest.TestCase):
    """„von“ nach „bis“ heißt überall gleich (Verlauf, Suche, Urlaub planen, Planung)."""

    def test_planung_wie_verlauf(self):
        with self.assertRaises(planung.PlanFehler) as f:
            planung._pruefe("urlaub", date(2027, 3, 2), date(2027, 3, 1), date(2027, 1, 4))
        self.assertEqual(str(f.exception), routen_bericht.VERLAUF_REIHENFOLGE_FEHLER)

    def test_einstellungen_ohne_von_datum(self):
        self.assertNotIn("Von-Datum", quelle("routen", "routen_einstellungen.py"))


if __name__ == "__main__":
    unittest.main()
