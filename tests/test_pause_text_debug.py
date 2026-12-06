# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 30.11.2026 (Team kachel-schrift, Zusatz aus oberflaeche2): Nach „Pause“ an der Stempeluhr merkt der Dienst für die Rückgängig-Leiste
denselben Text wie die Oberfläche („Pause um … Uhr gebucht · … Std.“, ohne Zusatz der Pflichtpause), nicht „Gehen um …“; nach dem Neuladen
stand sonst ein anderer Text in der Leiste. Die Oberfläche sagt es mit „als_pause“; nur echtes true zählt, alles andere ist Gehen."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE, node  # noqa: E402
from test_kern_routen import MitDienst, uhr_anhalten  # noqa: E402
from daten import konfig  # noqa: E402

BOESE = "<img src=x onerror=alert(1)>"


class PauseTextUeberHttp(MitDienst):
    """POST /api/stempel „stop“ mit als_pause: Text der Rückgängig-Leiste."""

    def setUp(self):
        """Hält die Uhr an, schaltet die Regelarbeitszeit aus und startet die Stempeluhr um 00:00 im Homeoffice."""
        super().setUp()
        uhr_anhalten(self)                                # feste Uhr: 00:00–00:09 sonst kurz nach Mitternacht in der Zukunft
        konfig.setzen({"regelzeit_an": False})            # 00:00–00:01 läge sonst vor der Regelarbeitszeit (Kappzeit)
        self.addCleanup(konfig.zuruecksetzen)
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "00:00"})

    def stop(self, als_pause, ende="00:01") -> dict:
        """Bucht die laufende Uhr bis ende aus; Rückgabe: Antwort des Dienstes."""
        return self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": ende, "pause": 0, "als_pause": als_pause})

    def test_pause_merkt_pause_text(self):
        self.assertEqual(self.stop(True)["rueckgaengig"]["text"], "Pause um 00:01 Uhr gebucht · 00:01 Std.")

    @MIT_NODE
    def test_dienst_und_oberflaeche_gleich(self):
        r = self.stop(True)
        oberflaeche = node(f"gehenText({json.dumps({'ende': r['ende'], 'gebucht': r['gebucht'], 'pause_min': r['pause_min']})}, STEMPEL_PAUSE)")
        self.assertEqual(r["rueckgaengig"]["text"], oberflaeche)

    def test_nur_echtes_true_ist_pause_ohne_echo(self):
        for i, wert in enumerate(("true", 1, BOESE, None)):
            with self.subTest(wert=wert):
                if i:
                    self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": f"00:{2 * i:02d}"})
                r = self.stop(wert, f"00:{2 * i + 1:02d}")
                self.assertTrue(r["rueckgaengig"]["text"].startswith(f"Gehen um 00:{2 * i + 1:02d} Uhr gebucht · "), r["rueckgaengig"]["text"])
                self.assertNotIn(BOESE, json.dumps(r, ensure_ascii=False))


class PauseKnopfSagtEs(unittest.TestCase):
    """stempeluhr.pauseMachen schickt als_pause mit, Gehen nicht."""

    def test_pause_schickt_als_pause(self):
        self.assertIn("als_pause: true", block(lesen("stempeluhr.js"), "async function pauseMachen("))


if __name__ == "__main__":
    unittest.main()
