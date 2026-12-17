# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hilfe nach dem Stilblatt des Fix-Releases 17.12.2026: Kachel statt Karte, eigener Abschnitt zur Notiz, Dienstbefreiung mit Feuerwehreinsatz,
„Monatsübersicht als PDF“ mit Teilen-Menü. Geprüft wird der Quelltext von HILFE_TEXTE über alle Bausteine, nicht eine einzelne Darstellung."""
from html import unescape
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_hilfe import MODI, hilfe  # noqa: E402

HILFE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "web", "seiten", "hilfe.js")
ABSCHNITT = re.compile(r"^  (\w+): \{titel: (.*)\},?$", re.M)            # eine Zeile je Abschnitt: Schlüssel und alles ab dem Titel
VERBOTEN = re.compile(r"[Kk]arte|Kasten")                                 # sichtbar heißt jede umrandete Fläche „Kachel“
SPALTE_ANMERKUNG = "Spalte „Anmerkung“"                                   # einziger erlaubter Gebrauch: der Spaltenname im Monatsnachweis
NOTIZ_ORTE = ("300 Zeichen", "Live-Stand", "Hauptkachel", "Tag-Blatt", "<b>Tag</b>", "<b>Woche</b>", "<b>Monat</b>", "Suche",
              "Monatsübersicht als PDF", "Excel", "Spalte „Hinweis“", "Monatsnachweis", SPALTE_ANMERKUNG, "Kranktag", "Seite Krank",
              "CSV", "Spalte „notiz“", ".ics", "synchronisiert", "Rückgängig")
WORTE_HOECHSTENS = 20                                                     # Stilblatt: ein Gedanke je Satz, höchstens etwa 20 Wörter
MODULE_AUS = ["stempel", "zutun", "monat", "gleittage", "gleitzeit", "krank", "kind_krank", "urlaub", "angespart", "planung", "sonderurlaub"]
FASSUNGEN = ("android", "browser", "desktop", "server")
SATZENDE = re.compile(r"(?<=[.!?:])\s+(?=[A-ZÄÖÜ„0-9])")                 # nach Punkt, Ausrufe-, Frage- oder Doppelpunkt beginnt ein neuer Satz
KEIN_ENDE = re.compile(r"z\. B\.|u\. a\.|d\. h\.|Std\.|Min\.|Abs\.|Nr\.|bzw\.|ca\.|ggf\.|\d{1,2}\.\d{1,2}\.(?:\d{4})?|\d+\.\d+")   # Punkte, die keinen Satz beenden


def _texte() -> dict:
    """Abschnitte der Hilfe: Schlüssel -> Quelltext von Titel, Weg und Text (mit Bausteinen und Platzhaltern)."""
    with open(HILFE, encoding="utf-8") as f:
        quelle = f.read()
    block = re.search(r"const HILFE_TEXTE = \{\n(.*?)\n\};", quelle, re.S)[1]
    return dict(ABSCHNITT.findall(block))


class HilfeStilblatt1712(unittest.TestCase):
    """Pflichtpunkte des Stilblatts für die Hilfe."""

    def test_kachel_statt_karte(self):
        """Kein Abschnitt nennt eine Fläche „Karte“ oder „Kasten“; der Live-Stand nennt die Hauptkachel."""
        texte = _texte()
        funde = {s: VERBOTEN.findall(t) for s, t in texte.items() if VERBOTEN.search(t)}
        self.assertEqual(funde, {})
        self.assertIn("Hauptkachel", texte["uebersicht_karten"])
        self.assertIn("Kachel „Heute“", texte["uebersicht_heute"])

    def test_notiz_abschnitt(self):
        """Eigener Abschnitt „notiz“ in einer Gruppe mit Wiki-Ziel; nennt Länge, Orte zum Schreiben und jeden Ort, an dem sie steht."""
        with open(HILFE, encoding="utf-8") as f:
            quelle = f.read()
        text = _texte()["notiz"]
        for ort in NOTIZ_ORTE:
            self.assertIn(ort, text, ort)
        self.assertNotIn("Kind beim Arzt", text)
        self.assertRegex(quelle, r'\["zeiten_buchen", "Zeiten buchen", \[[^\]]*"notiz"')
        self.assertRegex(quelle, r'\n  notiz: "[\w\-]+#[\w\-]+",')

    def test_anmerkung_nur_als_spalte(self):
        """„Anmerkung“ steht nur noch als Spaltenname des Monatsnachweises; sonst heißt der freie Text „Notiz“."""
        for s, t in _texte().items():
            self.assertEqual(t.count("Anmerkung"), t.count(SPALTE_ANMERKUNG), s)

    def test_dienstbefreiung_feuerwehr(self):
        """Beispiel der Dienstbefreiung ist der Feuerwehreinsatz, nie ein Arzttermin."""
        texte = _texte()
        self.assertIn("Feuerwehreinsatz", texte["dienstbefreiung"])
        self.assertEqual([s for s, t in texte.items() if "Arzt" in t], [])

    def test_monatsuebersicht_pdf_teilt(self):
        """„Monatsübersicht als PDF“ in der Kachel „Im Monat“: am Handy als App das Teilen-Menü, am Rechner „Speichern unter“."""
        text = _texte()["monat_raster"]
        self.assertIn("Monatsübersicht als PDF", text)
        self.assertIn("Teilen-Menü", text)
        self.assertIn("Speichern unter", text)


def _abschnitt_saetze(html: str, s: str) -> list:
    """Sätze und Listenpunkte des sichtbaren Textes eines Abschnitts (ohne Titel, Weg und Wiki-Link), je als Klartext."""
    teil = html.split(f'data-abschnitt="{s}"')[1].split("</summary><div>")[1].split('<p class="hilfe-')[0]
    teile = re.split(r"<li>|</li>|<p[^>]*>|</p>|<br>|<ul>|</ul>|<ol>|</ol>", teil)
    saetze = []
    for t in teile:
        klar = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", t))).strip()
        geschuetzt = KEIN_ENDE.sub(lambda m: m.group(0).replace(".", "\0"), klar)
        saetze += [x.replace("\0", ".") for x in SATZENDE.split(geschuetzt) if x.strip()]
    return saetze


class HilfeSatzbau1712(unittest.TestCase):
    """Satzbau nach dem Stilblatt in jeder Fassung, jedem Homeoffice-Modus, mit und ohne Module: kein „;“, kurze Sätze und Listenpunkte."""

    def test_kurze_saetze_ohne_strichpunkt(self):
        """Jeder Satz und jeder Listenpunkt hat höchstens WORTE_HOECHSTENS Wörter, kein Abschnitt reiht Gedanken mit „;“."""
        funde = {}
        for plattform in FASSUNGEN:
            for modus in MODI:
                for aus in ([], MODULE_AUS):
                    seite = hilfe(konfig={"ho_modus": modus, "module_aus": aus}, plattform=plattform, PERSON="x", ADMIN=True)
                    for s in seite["schluessel"]:
                        if s == "lizenzen":
                            continue
                        for satz in _abschnitt_saetze(seite["html"], s):
                            if ";" in satz or len(satz.split()) > WORTE_HOECHSTENS:
                                funde.setdefault(s, set()).add(satz)
        self.assertEqual(funde, {}, "\n".join(f"{s}: {x}" for s, menge in funde.items() for x in sorted(menge)))


if __name__ == "__main__":
    unittest.main()
