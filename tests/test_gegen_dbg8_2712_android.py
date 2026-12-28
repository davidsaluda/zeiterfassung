# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 8 (27.12.2026) zur Android-Hülle, Thema Dauerbetrieb: laufende Stempeluhr über Stunden und über den Jahreswechsel,
Uhr des Geräts vor und zurück, doppeltes Gehen (keine verlorene, keine doppelte Buchung) sowie die Automatik der nächtlichen Sicherung
(fällig über Mitternacht, Jahreswechsel und Schaltjahr, Nachholen nach Tagen ohne App, Aufräumen nach Regel, Uhr zurück).
Der Rechenkern läuft auf dem Gerät unverändert; geprüft wird er mit erfundenen Zeitpunkten. Nur Wegwerf-Ordner, nie die echte Datenbank."""
import os
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta

from daten import konfig, sicherung, stempel
from tests.speicherziel import TestZiel
from tests.vorlage import frisch

PASSWORT = "Nur-ein-Test-2034"
ABSTAND_TAG = timedelta(days=1)


class _MitDb(unittest.TestCase):
    """Frische Wegwerf-Datenbank und Standardregeln vor und nach jedem Test."""

    def tag(self, d: date):
        """Der gespeicherte Tag d oder None."""
        return next((t for t in self.db.tage(d.year) if t.datum == d), None)

    def setUp(self):
        """Legt die Datenbank an und stellt die Regeln zurück."""
        self.db = frisch()
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)


class UhrUeberStundenUndJahreswechsel(_MitDb):
    """Die Uhr läuft weiter, wenn die App ruht; Buchung genau einmal, auf den Tag des Beginns."""

    def test_status_nach_fuenf_stunden_ueber_den_jahreswechsel(self):
        stempel.start(self.db, "dst", datetime(2026, 12, 31, 22, 0))
        s = stempel.status(self.db, datetime(2027, 1, 1, 3, 0))
        self.assertTrue(s["laeuft"])
        self.assertEqual(s["sekunden"], 5 * 3600)
        self.assertEqual(s["start_datum"], "2026-12-31")

    def test_gehen_nach_dem_jahreswechsel_bucht_auf_den_tag_des_beginns(self):
        konfig.setzen({konfig.MITTERNACHT_REGEL: True, "regelzeit_an": False})
        stempel.start(self.db, "dst", datetime(2026, 12, 31, 22, 0))
        r = stempel.stop(self.db, datetime(2027, 1, 1, 2, 0))
        self.assertEqual(r["gebucht_min"], 240)
        self.assertEqual(self.tag(date(2026, 12, 31)).dst, 240)
        self.assertIsNone(self.tag(date(2027, 1, 1)))

    def test_zweites_gehen_bucht_nichts_dazu(self):
        stempel.start(self.db, "dst", datetime(2027, 3, 1, 8, 0))
        stempel.stop(self.db, datetime(2027, 3, 1, 12, 0))
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, datetime(2027, 3, 1, 12, 0))
        self.assertEqual(self.tag(date(2027, 3, 1)).dst, 240)

    def test_sehr_lange_uhr_bucht_hoechstens_die_tagesgrenze(self):
        """17 Stunden ohne Freigabe: die Uhr endet, gebucht wird nur bis zur Tagesgrenze (Kappzeit), nichts doppelt."""
        stempel.start(self.db, "dst", datetime(2027, 3, 2, 6, 0))
        stempel.stop(self.db, datetime(2027, 3, 2, 23, 0))
        self.assertFalse(stempel.status(self.db, datetime(2027, 3, 2, 23, 1))["laeuft"])
        self.assertLessEqual(self.tag(date(2027, 3, 2)).dst, 600)

    def test_schalttag_2028(self):
        stempel.start(self.db, "ho", datetime(2028, 2, 29, 8, 0))
        r = stempel.stop(self.db, datetime(2028, 2, 29, 12, 0))
        self.assertEqual(r["gebucht_min"], 240)
        self.assertEqual(self.tag(date(2028, 2, 29)).ho, 240)


class UhrDesGeraetsZurueck(_MitDb):
    """Uhr des Geräts von Hand zurückgestellt: nie negative Zeit, nie eine Buchung aus dem Nichts."""

    def test_status_vor_dem_beginn_zeigt_null_sekunden(self):
        stempel.start(self.db, "dst", datetime(2027, 5, 10, 9, 0))
        self.assertEqual(stempel.status(self.db, datetime(2027, 5, 10, 7, 0))["sekunden"], 0)

    def test_gehen_vor_dem_beginn_bucht_keine_negative_zeit(self):
        stempel.start(self.db, "dst", datetime(2027, 5, 10, 9, 0))
        try:
            stempel.stop(self.db, datetime(2027, 5, 10, 7, 0))
        except stempel.StempelFehler:
            return
        tag = self.tag(date(2027, 5, 10))
        self.assertTrue(tag is None or (tag.dst or 0) == 0)


class Nachtsicherung(unittest.TestCase):
    """Automatik (sicherung.automatik_schritt) mit Ziel im Speicher: fällig über Mitternacht, Nachholen, Aufräumen, Uhr zurück."""

    def setUp(self):
        """Datenbank mit einem Tag, Datenordner mit Passwort, tägliche Automatik an, Ziel im Speicher."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", self.runden)
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.db = frisch(os.path.join(self.ordner, "t.db"))
        self.db.tag_setzen(date(2026, 12, 1), 0, 480, "", "")
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        sicherung.einstellungen_setzen(self.ordner, auto=True, rhythmus="taeglich", behalten=3)
        self.ziel = TestZiel("drive")
        self.gesehen = -1

    def blick(self, jetzt: datetime, aendern: bool = False):
        """Ein Blick der Automatik zu jetzt; aendern speichert vorher einen Tag, damit sich der Inhalt ändert. Rückgabe: Ergebnis oder None."""
        if aendern:
            self.db.tag_setzen(jetzt.date(), 0, 60 + jetzt.day, "", "")
        self.gesehen, r = sicherung.automatik_schritt(self.db, self.ordner, self.ziel, jetzt, self.gesehen)
        return r

    def test_ueber_mitternacht_und_jahreswechsel_kommt_die_naechste(self):
        self.blick(datetime(2026, 12, 31, 23, 50), True)
        self.assertEqual(len(self.ziel.namen()), 1)
        self.blick(datetime(2026, 12, 31, 23, 59), True)
        self.assertEqual(len(self.ziel.namen()), 1)                 # derselbe Tag: keine zweite
        self.blick(datetime(2027, 1, 1, 0, 10), True)
        self.assertEqual(len(self.ziel.namen()), 2)

    def test_nach_tagen_ohne_app_genau_eine_sicherung(self):
        self.blick(datetime(2026, 12, 20, 3, 0), True)
        r = self.blick(datetime(2026, 12, 27, 3, 0), True)
        self.assertTrue(r["ok"])
        self.assertEqual(len(self.ziel.namen()), 2)
        self.blick(datetime(2026, 12, 27, 3, 5), False)
        self.assertEqual(len(self.ziel.namen()), 2)

    def test_ohne_aenderung_keine_neue_datei_am_naechsten_tag(self):
        self.blick(datetime(2027, 2, 27, 3, 0), True)
        r = self.blick(datetime(2027, 2, 28, 3, 0), False)
        self.assertFalse(r["neu"])
        self.assertEqual(len(self.ziel.namen()), 1)

    def test_aufraeumen_behaelt_die_juengsten_drei_ueber_schaltjahr(self):
        tage = [datetime(2028, 2, 27, 3, 0) + i * ABSTAND_TAG for i in range(6)]    # 27., 28., 29.2., 1.3., 2.3., 3.3.
        for t in tage:
            self.blick(t, True)
        namen = sorted(self.ziel.namen())
        self.assertEqual(len(namen), 3)
        self.assertTrue(all(f"{t:%Y-%m-%d}" in " ".join(namen) for t in tage[-3:]))

    def test_sicherung_eines_fremden_geraets_bleibt(self):
        fremd = "zeiterfassung-2020-01-01_030000-ffffff" + sicherung.ENDUNG
        self.ziel.dateien[fremd] = b"fremd"
        for i in range(5):
            self.blick(datetime(2027, 6, 1, 3, 0) + i * ABSTAND_TAG, True)
        self.assertIn(fremd, self.ziel.dateien)
        self.assertEqual(len(self.ziel.namen()), 3 + 1)

    def test_uhr_zurueckgestellt_sichert_wieder_und_verdraengt_nichts(self):
        self.blick(datetime(2027, 9, 10, 3, 0), True)
        spaet = self.blick(datetime(2027, 9, 12, 3, 0), True)
        self.assertTrue(spaet["ok"])
        zurueck = self.blick(datetime(2027, 9, 8, 3, 0), True)     # Uhr drei Tage zurück: geprueft liegt in der Zukunft
        self.assertTrue(zurueck["ok"])
        self.assertIn("2027-09-08", " ".join(self.ziel.namen()))

    def test_fehlgeschlagener_versuch_wird_nach_fuenfzehn_minuten_wiederholt(self):
        self.ziel.stoerung = "weg"
        self.assertFalse(self.blick(datetime(2027, 1, 5, 3, 0), True)["ok"])
        self.ziel.stoerung = None
        self.assertIsNone(self.blick(datetime(2027, 1, 5, 3, 10)))
        self.assertTrue(self.blick(datetime(2027, 1, 5, 3, 16))["ok"])
        self.assertEqual(len(self.ziel.namen()), 1)


if __name__ == "__main__":
    unittest.main()
