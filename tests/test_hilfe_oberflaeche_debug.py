# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Hilfe gegen die Oberfläche geprüft: Namen in der Hilfe heißen wie auf dem Bildschirm."""
import re
import unittest
from tests.testhilfen import quelle_lesen as lesen  # noqa: E402


def hilfe_text(schluessel: str) -> str:
    """Quelltext eines Abschnitts aus HILFE_TEXTE (eine Zeile je Abschnitt)."""
    treffer = re.search(r"^  " + schluessel + r": \{.*$", lesen("app", "web", "seiten", "hilfe.js"), re.M)
    return treffer.group(0) if treffer else ""


class HilfeWieOberflaeche(unittest.TestCase):
    """Prüft, dass die Hilfe Ampeln, freie Tage und Lizenzen mit denselben Worten nennt wie die Oberfläche."""
    def test_ampeln_heissen_wie_ihre_karten(self):
        """Die Hilfe nennt die Karten der Ampeln so wie „Kacheln anpassen“ (bereiche.js; seit Plan 09.12.2026 Ampel und Ring in einer Karte)."""
        karten = lesen("app", "web", "bausteine", "bereiche.js")
        text = hilfe_text("quote_ampel")
        for name in ("Quote Monat", "Quote Jahr"):
            self.assertIn(name, karten)
            self.assertIn(f"<b>{name}</b>", text)

    def test_freier_tag_nennt_kein_arbeitstag(self):
        """Am freien Tag zeigt die Kachel Heute „Kein Arbeitstag“, „zählt zum Freizeitkonto“ nur mit Arbeit oder laufender Uhr."""
        start = lesen("app", "web", "seiten", "start.js")
        self.assertIn('KEIN_ARBEITSTAG = "Kein Arbeitstag"', start)
        self.assertIn("„Kein Arbeitstag“", hilfe_text("uebersicht_heute"))

    def test_lizenzen_sagen_synchronisieren(self):
        """Die Liste „Fremde Bausteine und Lizenzen“ (in der Hilfe sichtbar) nennt den Zweck mit dem Wort der Oberfläche „Synchronisieren“."""
        for pfad in (("DRITTLIZENZEN.md",), ("app", "web", "lizenzen", "DRITTLIZENZEN.md")):
            text = lesen(*pfad)
            self.assertEqual(3, text.count("Verschlüsselung für Synchronisieren und Sicherung"), pfad)
            self.assertIn("Verbindungen (Synchronisieren, Update-Prüfung)", text, pfad)


if __name__ == "__main__":
    unittest.main()
