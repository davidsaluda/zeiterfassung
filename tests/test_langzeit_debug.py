# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Langzeit: Papierkorb räumt Altes endgültig weg und nennt das Datum, an dem ein Eintrag entfernt wird;
nach einer gelungenen Nachtsicherung verdichtet VACUUM die Datenbank (nur wenn genug frei ist, Fehler abgefangen, nie neben einem Schreibzugriff)."""
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import db as dbmod, papierkorb  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

WEB = os.path.join(HIER, "..", "app", "web")


def _lesen(*teile) -> str:
    """Text einer Datei der Oberfläche."""
    with open(os.path.join(WEB, *teile), encoding="utf-8") as f:
        return f.read()


def _leeren(db, d: date, jetzt: datetime) -> None:
    """Belegt den Tag d und leert ihn zur Zeit jetzt (so kommt er in den Papierkorb)."""
    db.uhr = lambda: jetzt
    routen_zeiten.tag_mit_rueckgaengig(db, {"datum": d.isoformat(), "ho": "6:00", "notiz": "Akte"})
    routen_zeiten.tag_mit_rueckgaengig(db, {"datum": d.isoformat()})


class PapierkorbEntfernt(unittest.TestCase):
    """Prüft, dass der Papierkorb nennt, wann ein Eintrag endgültig entfernt wird, und ihn nach 90 Tagen mit der Nachtsicherung löscht."""
    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def test_liste_nennt_zeitpunkt_des_entfernens(self):
        faelle = [(date(2030, 3, 5), datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc)),
                  (date(2030, 12, 20), datetime(2030, 12, 20, 23, 59, tzinfo=timezone.utc)),     # Jahreswechsel
                  (date(2028, 2, 10), datetime(2028, 2, 10, 0, 0, tzinfo=timezone.utc))]         # Schaltjahr: 29.02. zählt mit
        for d, jetzt in faelle:
            with self.subTest(d=d):
                _leeren(self.db, d, jetzt)
                [e] = [e for e in papierkorb.liste(self.db, jetzt) if e["datum"] == d.isoformat()]
                self.assertEqual(datetime.fromisoformat(e["weg"]), jetzt + timedelta(days=papierkorb.TAGE))

    def test_eintrag_ueber_90_tage_ist_nach_der_nachtsicherung_endgueltig_weg(self):
        _leeren(self.db, date(2030, 3, 5), datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc))
        self.db.uhr = lambda: datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc) + timedelta(days=91)
        self.db.sicherung(os.path.join(tempfile.mkdtemp(), "sicherung"))
        with self.db._c() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM papierkorb").fetchone()[0], 0)

    def test_eintrag_vor_ablauf_bleibt_nach_der_nachtsicherung(self):
        _leeren(self.db, date(2030, 3, 5), datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc))
        self.db.uhr = lambda: datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc) + timedelta(days=papierkorb.TAGE - 1)
        self.db.sicherung(os.path.join(tempfile.mkdtemp(), "sicherung"))
        self.assertEqual(len(papierkorb.liste(self.db)), 1)

    def test_oberflaeche_zeigt_wann_entfernt_wird(self):
        zeile = re.search(r"function papierkorbZeile\(e\) \{.*?\n\}", _lesen("seiten", "sicherung.js"), re.S)[0]
        self.assertIn("e.weg", zeile)
        self.assertIn("PAPIERKORB_WEG", zeile)
        self.assertRegex(_lesen("seiten", "sicherung.js"), r'const PAPIERKORB_WEG = .*wird am')

    def test_hilfe_nennt_das_datum_in_der_liste(self):
        self.assertRegex(_lesen("seiten", "hilfe.js"), r"Papierkorb[^`]*wird am")


def _mit_freiraum(db, kb: int) -> None:
    """Schreibt kb Kilobyte in eine Einstellung und löscht sie wieder: Die Datei behält die Seiten als freien Platz."""
    db.meta_setzen("langzeit_probe", "x" * (kb * 1024))
    with db._c() as c:
        c.execute("DELETE FROM meta WHERE k='langzeit_probe'")


def _frei(pfad: str) -> int:
    """Zahl der freien Seiten in der Datei."""
    con = sqlite3.connect(pfad)
    try:
        return con.execute("PRAGMA freelist_count").fetchone()[0]
    finally:
        con.close()


class NachtsicherungVerdichtet(unittest.TestCase):
    """Prüft, dass die Nachtsicherung die Datenbank nach gelungener Sicherung verdichtet (VACUUM), nur mit genug freiem Platz und ohne laufende Schreibzugriffe zu stören."""
    def setUp(self):
        """Legt eine frische Testdatenbank und einen leeren Sicherungsordner im Temp-Verzeichnis an."""
        self.db = frisch()
        self.ordner = os.path.join(tempfile.mkdtemp(), "sicherung")

    def test_nach_gelungener_sicherung_ist_die_datei_verdichtet(self):
        _mit_freiraum(self.db, 2048)
        self.assertGreater(_frei(self.db.pfad), dbmod.VERDICHTEN_AB_SEITEN)
        self.db.sicherung(self.ordner)
        self.assertEqual(_frei(self.db.pfad), 0)

    def test_wenig_freier_platz_bleibt_ohne_vacuum(self):
        with mock.patch.object(dbmod.Db, "verdichten") as v:
            self.db.sicherung(self.ordner)
        v.assert_called_once()
        self.assertFalse(self.db.verdichten())                 # leere Datei: nichts zu tun

    def test_misslungene_sicherung_verdichtet_nicht(self):
        with mock.patch.object(dbmod.Db, "_kopieren", side_effect=OSError("voll")), mock.patch.object(dbmod.Db, "verdichten") as v:
            with self.assertRaises(OSError):
                self.db.sicherung(self.ordner)
        v.assert_not_called()

    def test_fehler_beim_verdichten_laesst_die_sicherung_gelten(self):
        _mit_freiraum(self.db, 2048)
        echt = sqlite3.connect
        def kaputt(pfad, *a, **k):
            """Verbindung, deren VACUUM scheitert (für die Datenbank selbst, nicht für die Kopie)."""
            con = echt(pfad, *a, **k)
            if k.get("timeout") == dbmod.VERDICHTEN_WARTEN_S and os.path.samefile(pfad, self.db.pfad):
                con.close()
                raise sqlite3.OperationalError("disk I/O error")
            return con
        with mock.patch.object(dbmod.sqlite3, "connect", kaputt):
            ziel = self.db.sicherung(self.ordner)
        self.assertTrue(os.path.isfile(ziel))

    def test_laufender_schreibzugriff_wird_nicht_gestoert(self):
        _mit_freiraum(self.db, 2048)
        fremd = sqlite3.connect(self.db.pfad, isolation_level=None)
        fremd.execute("BEGIN IMMEDIATE")
        try:
            echt, wartezeiten = sqlite3.connect, []
            def merken(pfad, *a, **k):
                """Echte Verbindung; merkt die Wartezeit statt die Wanduhr zu messen (unter Last schwankt sie)."""
                wartezeiten.append(k.get("timeout"))
                return echt(pfad, *a, **k)
            with mock.patch.object(dbmod.sqlite3, "connect", merken):
                self.assertFalse(self.db.verdichten())
            self.assertEqual(wartezeiten, [dbmod.VERDICHTEN_WARTEN_S])
        finally:
            fremd.execute("ROLLBACK")
            fremd.close()
        self.assertTrue(self.db.verdichten())


if __name__ == "__main__":
    unittest.main()
