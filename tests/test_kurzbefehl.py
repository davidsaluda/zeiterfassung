# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kurzbefehle der Android-Fassung (Phase 2, Runde 2.6): die Oberfläche bucht nur auf gleichen Wegen wie die mittlere Taste und erst nach dem Laden
der Stempel-Daten. Quelltext-Prüfung, weil kein Browser nötig sein soll; die Hülle prüft tests/test_sicherheit_android.py."""
import os
import unittest

WEB = os.path.join(os.path.dirname(__file__), "..", "app", "web")
KOPF = "async function kurzbefehl(kennung) {"


def _kurzbefehl() -> str:
    """Rumpf von kurzbefehl() aus stempeluhr.js (bis zur schließenden Klammer in Spalte 0)."""
    with open(os.path.join(WEB, "stempeluhr.js"), encoding="utf-8") as f:
        return f.read().split(KOPF)[1].split("\n}")[0]


class KurzbefehlOberflaeche(unittest.TestCase):
    """Prüft die Kurzbefehle der Oberfläche: nur feste Kennungen, Warten auf die Stempel-Daten, Buchen nur bei passender Lage."""
    def setUp(self):
        """Liest den Teil der Oberfläche für die Kurzbefehle."""
        self.js = _kurzbefehl()

    def test_wartet_auf_stempel_daten(self):
        """Sonst bucht ein Kaltstart ohne Stand der Uhr falsch: erst Regeln und Stempel-Daten laden, dann entscheiden."""
        laden = self.js.index("await stempelLaden()")
        self.assertLess(laden, self.js.index("schnellGehen()"))
        self.assertLess(laden, self.js.index("kommenMit(ort)"))
        self.assertLess(self.js.index('api("GET", "/konfig")'), self.js.index('modulAn("stempel")'))

    def test_nur_feste_kennungen(self):
        self.assertIn("!KURZBEFEHL_AKTIONEN.includes(kennung) && !KURZBEFEHL_ORT.has(kennung)", self.js)

    def test_bucht_nur_wenn_die_lage_passt(self):
        """Stempeluhr aus, Gehen ohne laufende Uhr, Kommen bei laufender Uhr, Ort, den das Profil nicht kennt: keine Buchung."""
        self.assertLess(self.js.index('!modulAn("stempel")'), self.js.index("schnellGehen()"))
        self.assertIn("laeuft ? schnellGehen() : stempelBlatt()", self.js)
        self.assertIn("laeuft || (einOrt() && einOrt() !== ort)) return stempelBlatt()", self.js)
        self.assertEqual(self.js.count("kommenMit("), 1)


if __name__ == "__main__":
    unittest.main()
