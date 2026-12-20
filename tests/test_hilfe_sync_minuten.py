# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Hilfe nennt Sync-Takt und Gelb-Schwelle der Wolke aus den Konstanten der Oberfläche, nie als feste Zahl."""
import os
import re
import unittest

import server

WEB = os.path.join(os.path.dirname(server.__file__), "web")
GELB_TEXT = "länger als 15 Minuten"
TAKT_TEXT = "10 Minuten"


def lesen(*teile):
    """Inhalt einer Datei unter app/web."""
    with open(os.path.join(WEB, *teile), encoding="utf-8") as f:
        return f.read()


class HilfeSyncMinuten(unittest.TestCase):
    """Platzhalter statt fester Minutenzahlen für Sync-Takt und Gelb der Wolke."""

    def test_konstanten_ergeben_heutige_texte(self):
        """SYNC_TAKT und SYNC_WARTET_MS ergeben die bisher gezeigten Zahlen 10 und 15."""
        grundlage = lesen("grundlage.js")
        takt = int(re.search(r"const SYNC_TAKT = (\d+);", grundlage).group(1))
        self.assertEqual(takt // 60000, 10)
        self.assertEqual(round(takt * 1.5) // 60000, 15)
        self.assertIn("const SYNC_WARTET_MS = SYNC_TAKT * 1.5;", grundlage)

    def test_hilfe_ohne_feste_zahl(self):
        """Im Quelltext der Hilfe stehen Platzhalter, gefüllt aus den Konstanten."""
        hilfe = lesen("seiten", "hilfe.js")
        self.assertNotIn(GELB_TEXT, hilfe)
        self.assertNotIn("alle " + TAKT_TEXT, hilfe)
        self.assertNotIn("spätestens nach " + TAKT_TEXT, hilfe)
        self.assertIn("länger als {sync_wartet_min} Minuten", hilfe)
        self.assertIn("alle {sync_takt_min} Minuten", hilfe)
        self.assertIn("sync_wartet_min: Math.round(SYNC_WARTET_MS / 60000)", hilfe)
        self.assertIn("sync_takt_min: Math.round(SYNC_TAKT / 60000)", hilfe)


if __name__ == "__main__":
    unittest.main()
