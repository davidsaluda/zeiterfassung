# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Läuft die Uhr zurück (falsche Zeit korrigiert), dürfen Sicherung und Synchronisieren nicht bis zur alten Zeit stehen bleiben."""
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import sicherung, sync  # noqa: E402

JETZT = datetime(2033, 5, 2, 12, 0)
VOR_SPAET = JETZT + timedelta(days=30)                      # Zeitpunkt, den eine falsch gehende Uhr geschrieben hat


class UhrZurueck(unittest.TestCase):
    """Zeitpunkte in der Zukunft gelten als abgelaufen."""

    def g(self, **w):
        """Gerätestand mit Automatik an."""
        return {"auto": True, "schluessel": "ab", "letzte": None, "geprueft": "", "rhythmus": "taeglich", **w}

    def test_fehlversuch_in_der_zukunft_wird_wiederholt(self):
        g = self.g(letzte={"zeit": VOR_SPAET.isoformat(), "ok": False, "fehler": "x", "datei": ""})
        self.assertTrue(sicherung.faellig(g, JETZT, False))

    def test_pruefzeit_in_der_zukunft_ist_faellig(self):
        g = self.g(letzte={"zeit": VOR_SPAET.isoformat(), "ok": True, "fehler": "", "datei": "a"}, geprueft=VOR_SPAET.isoformat())
        self.assertTrue(sicherung.faellig(g, JETZT, False))

    def test_sync_letzter_lauf_in_der_zukunft_ist_faellig(self):
        self.assertTrue(sync.faellig((1, VOR_SPAET), 1, JETZT))

    def test_normal_bleibt(self):
        self.assertFalse(sync.faellig((1, JETZT - timedelta(seconds=5)), 1, JETZT))
        g = self.g(letzte={"zeit": JETZT.isoformat(), "ok": True, "fehler": "", "datei": "a"}, geprueft=JETZT.isoformat())
        self.assertFalse(sicherung.faellig(g, JETZT, False))


if __name__ == "__main__":
    unittest.main()
