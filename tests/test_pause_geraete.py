# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""U21 (Plan 09.12.2026): „Pause“ und „Weiter“ über Geräte. Der Dienst merkt sich die Pause (POST /api/stempel „stop“ mit als_pause) und meldet
sie in GET /api/stempel als „pause“, solange am Tag nach dem Pausenbeginn nichts gebucht ist und keine Uhr läuft. So sieht jede Oberfläche
desselben Dienstes „Weiter“, und „Pause nicht beendet“ erscheint nicht mehr, wenn anderswo weitergearbeitet wurde. Der Merker bleibt auf
diesem Gerät (kein Sync-Schlüssel, Sync-Format unverändert). Alle Daten erfunden."""
import json
import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_kern_routen import MitDienst, uhr_anhalten  # noqa: E402
from webtext import block, lesen  # noqa: E402
from test_gegen_einhaendig_debug import node, speicher_js, stempeluhr, zeile  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from daten.db import SYNC_META  # noqa: E402

TAG = "2026-12-01"                                         # Tag von test_kern_routen.UHR_MITTAGS (12:00)


class PauseImDienst(MitDienst):
    """Stand der Pause in GET /api/stempel nach Pause, Weiter, Gehen, Rückgängig und an späteren Tagen."""

    def setUp(self):
        """Uhr fest auf 12:00, ohne Regelarbeitszeit; Stempeluhr läuft seit 08:00 im Homeoffice."""
        super().setUp()
        uhr_anhalten(self)
        konfig.setzen({"regelzeit_an": False})
        self.addCleanup(konfig.zuruecksetzen)
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "08:00"})

    def stop(self, ende: str, als_pause=True) -> dict:
        """Bucht die Uhr bis ende aus (als Pause oder Gehen); Rückgabe: Antwort des Dienstes."""
        return self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": ende, "pause": 0, "als_pause": als_pause})

    def stand(self) -> dict:
        """GET /api/stempel."""
        return self.gut("GET", "/api/stempel")

    def test_pause_steht_im_stand(self):
        r = self.stop("10:30")
        erwartet = {"datum": TAG, "seit": "10:30", "art": "ho"}
        self.assertEqual(r.get("pause"), erwartet)                  # die Antwort der Pause kennt sie schon (Band sofort)
        self.assertEqual(self.stand().get("pause"), erwartet)       # und jedes andere Gerät desselben Dienstes

    def test_gehen_ist_keine_pause(self):
        self.stop("10:30", als_pause=False)
        self.assertIsNone(self.stand().get("pause"))

    def test_nur_echtes_true_ist_pause(self):
        self.stop("10:30", als_pause="true")
        self.assertIsNone(self.stand().get("pause"))

    def test_weiter_beendet_pause(self):
        self.stop("10:30")
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "dst", "beginn": "10:45"})
        self.assertIsNone(self.stand().get("pause"))                # Uhr läuft
        self.stop("11:30", als_pause=False)
        self.assertIsNone(self.stand().get("pause"))                # spätere Buchung am Tag

    def test_weiter_in_derselben_minute(self):
        self.stop("10:30")
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "10:30"})
        self.stop("11:00", als_pause=False)
        self.assertIsNone(self.stand().get("pause"))

    def test_rueckgaengig_der_pause(self):
        r = self.stop("10:30")
        self.gut("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})
        self.assertIsNone(self.stand().get("pause"))                # Uhr läuft wieder
        self.stop("11:00", als_pause=False)
        self.assertIsNone(self.stand().get("pause"))                # Gehen nach dem Rückgängig ist keine Pause

    def test_nichts_gebucht_ist_keine_pause(self):
        self.stop("08:00")                                          # Kommen und Gehen in derselben Minute
        self.assertIsNone(self.stand().get("pause"))

    def test_pause_von_gestern_bleibt_fuer_die_meldung(self):
        self.stop("10:30")
        uhr_anhalten(self, datetime(2026, 12, 2, 9, 0))
        self.assertEqual(self.stand().get("pause"), {"datum": TAG, "seit": "10:30", "art": "ho"})

    def test_pause_von_gestern_bleibt_nach_kommen_und_gehen_heute(self):
        """Gewollt (U21): Der Merker wird nie gelöscht; maßgeblich ist nur der Tag der Pause. Bei laufender Uhr meldet der Dienst keine Pause,
        nach dem Gehen an einem späteren Tag wieder die alte (Meldung „Pause … nicht beendet“ bleibt)."""
        self.stop("10:30")
        uhr_anhalten(self, datetime(2026, 12, 2, 9, 0))
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "08:00"})
        self.assertIsNone(self.stand().get("pause"))                # Uhr läuft: kein „Weiter“
        self.assertNotEqual(self.db.meta_lesen(stempel.PAUSE_META, ""), "")       # Merker bleibt
        self.stop("09:00", als_pause=False)
        self.assertEqual(self.stand().get("pause"), {"datum": TAG, "seit": "10:30", "art": "ho"})

    def test_neue_pause_ersetzt_die_alte(self):
        self.stop("10:30")
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "10:45"})
        self.stop("11:15")
        self.assertEqual(self.stand().get("pause")["seit"], "11:15")

    def test_kaputter_merker_ist_keine_pause(self):
        self.stop("10:30")
        for wert in ("{kaputt", "[]", json.dumps({"datum": "2026-13-01", "seit": "10:30", "art": "ho", "bis": 630}),
                     json.dumps({"datum": TAG, "seit": "<b>", "art": "ho", "bis": 630}), json.dumps({"datum": TAG, "seit": "10:30", "art": "x", "bis": 630}),
                     json.dumps({"datum": TAG, "seit": "10:30", "art": "ho", "bis": "630"}),
                     *(json.dumps({"datum": TAG, "seit": seit, "art": "ho", "bis": 630}) for seit in ("99:99", "24:00", "10:60", "１０:３０", "١٠:٣٠"))):
            with self.subTest(wert=wert):
                self.db.meta_setzen(stempel.PAUSE_META, wert)
                self.assertIsNone(self.stand().get("pause"))


class PauseWieDieOberflaeche(MitDienst):
    """Wie pauseMachen: pause null, ab Werk Regelarbeitszeit und Pflichtpause (über 6 Stunden); das Ende der Pause ist das gebuchte Gehen."""

    def test_pause_nach_sieben_stunden(self):
        uhr_anhalten(self, datetime(2026, 12, 1, 15, 0))
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "08:00"})
        r = self.gut("POST", "/api/stempel", {"aktion": "stop", "art": "ho", "ende": "15:00", "pause": None, "freigabe": False, "als_pause": True})
        self.assertGreater(r["pause_min"], 0)                       # Pflichtpause gerechnet
        self.assertEqual(self.gut("GET", "/api/stempel").get("pause"), {"datum": TAG, "seit": "15:00", "art": "ho"})


class PauseUmMitternacht(MitDienst):
    """Pause um 23:59 (letzte Minute des Tages) gilt; am Folgetag meldet sie der Dienst mit dem Tag der Pause."""

    def test_pause_um_2359(self):
        uhr_anhalten(self, datetime(2026, 12, 31, 23, 59, 30))      # Silvester: Meldung am Neujahrstag nennt das alte Jahr
        konfig.setzen({"regelzeit_an": False})
        self.addCleanup(konfig.zuruecksetzen)
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "dst", "beginn": "22:00"})
        self.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "23:59", "pause": 0, "freigabe": True, "als_pause": True})
        uhr_anhalten(self, datetime(2027, 1, 1, 8, 0))
        self.assertEqual(self.gut("GET", "/api/stempel").get("pause"), {"datum": "2026-12-31", "seit": "23:59", "art": "dst"})


class MerkerWandertMit(unittest.TestCase):
    """Seit Sync-Format 13 (16.12.2026) ist der Merker ein Sync-Schlüssel: „Weiter“ erscheint auf jedem Gerät (tests/test_sync_uhr.py)."""

    def test_sync_schluessel(self):
        self.assertIsNotNone(SYNC_META.fullmatch(stempel.PAUSE_META))


def plus(stempel_daten, gesehen: str, heute: str) -> dict:
    """pauseGemerkt, pauseHeute und pauseOffenText mit echtem speicher; stempel_daten: Stand von GET /api/stempel (oder None),
    gesehen: Inhalt des Merkers „Nicht mehr zeigen“, heute: ISO-Datum. Rückgabe: {heute, offen}."""
    js = stempeluhr()
    return node("\n".join([
        speicher_js({"ho_pause": gesehen} if gesehen else {}), f"let stempelDaten = {json.dumps(stempel_daten)}; const zeitHeuteIso = () => {json.dumps(heute)};",
        zeile(js, "const PAUSE_MERKER"), zeile(js, "function pauseGemerkt("), zeile(js, "const pauseHeute"), zeile(js, "const pauseSchluessel"),
        block(js, "function pauseOffen("),
        "console.log(JSON.stringify({heute: pauseHeute(), offen: !!pauseOffen()}));"]))


@MIT_NODE
class OberflaecheLiestDenDienst(unittest.TestCase):
    """stempeluhr.js nimmt die Pause aus dem Stand des Dienstes, nicht aus dem Speicher des Geräts."""

    PAUSE = {"datum": "2026-12-01", "seit": "10:30", "art": "ho"}

    def test_pause_vom_anderen_geraet_zeigt_weiter(self):
        self.assertTrue(plus({"laeuft": False, "pause": self.PAUSE}, "", "2026-12-01")["heute"])

    def test_ohne_pause_im_stand_kein_weiter(self):
        self.assertFalse(plus({"laeuft": False}, "", "2026-12-01")["heute"])

    def test_alter_merker_im_speicher_zaehlt_nicht(self):
        alt = json.dumps(self.PAUSE)                                  # Merker der Fassungen vor U21
        self.assertFalse(plus({"laeuft": False}, alt, "2026-12-01")["heute"])

    def test_meldung_nur_fuer_fruehere_tage(self):
        self.assertTrue(plus({"laeuft": False, "pause": self.PAUSE}, "", "2026-12-02")["offen"])
        self.assertFalse(plus({"laeuft": False, "pause": self.PAUSE}, "", "2026-12-01")["offen"])

    def test_nicht_mehr_zeigen_gilt_je_pause(self):
        self.assertFalse(plus({"laeuft": False, "pause": self.PAUSE}, "2026-12-01 10:30", "2026-12-02")["offen"])
        self.assertTrue(plus({"laeuft": False, "pause": self.PAUSE}, "2026-11-30 10:30", "2026-12-02")["offen"])

    def test_pause_macht_keinen_eigenen_merker(self):
        self.assertNotIn("PAUSE_MERKER", block(lesen("stempeluhr.js"), "async function pauseMachen("))


if __name__ == "__main__":
    unittest.main()
