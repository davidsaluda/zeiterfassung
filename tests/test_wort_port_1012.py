# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Nutzertexte nennen Netzwerk-Ports „Port“, nicht „Anschluss“ (einheitlich wie README und ENTWICKLER, 10.12.2026)."""
import os
import re
import unittest

STAMM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANLEITUNGEN = ["DESKTOP.md", "WEITERGABE.md", os.path.join("mobil", "README.md")]
HILFE = os.path.join("app", "web", "seiten", "hilfe.js")
FEHLERTEXTE = [os.path.join("app", "routen", "kopplung.py"), os.path.join("app", "routen", "routen_sync.py")]   # Meldungen, die die Person sieht
ALTES_WORT = re.compile(r"Anschl(uss|üsse)")


def lesen(name: str) -> str:
    """Inhalt der Datei name (relativ zum Stammordner)."""
    with open(os.path.join(STAMM, name), encoding="utf-8") as f:
        return f.read()


class WortPort(unittest.TestCase):
    """Kein „Anschluss“ in den Anleitungen, den Texten der Hilfe und den Fehlermeldungen (Kommentare und Protokoll bleiben)."""

    def test_anleitungen(self):
        for name in ANLEITUNGEN:
            with self.subTest(datei=name):
                if not os.path.exists(os.path.join(STAMM, name)):
                    self.skipTest("nur im Quellprojekt")   # die Weitergabe-Kopie hat nicht jede Anleitung
                self.assertEqual(ALTES_WORT.findall(lesen(name)), [])

    def test_hilfe(self):
        texte = [z for z in lesen(HILFE).splitlines() if not z.lstrip().startswith("//")]
        self.assertEqual([z[:80] for z in texte if ALTES_WORT.search(z)], [])

    def test_fehlermeldungen(self):
        for name in FEHLERTEXTE:
            with self.subTest(datei=name):
                self.assertEqual([z.strip()[:80] for z in lesen(name).splitlines() if "Fehler(" in z and ALTES_WORT.search(z)], [])


if __name__ == "__main__":
    unittest.main()
