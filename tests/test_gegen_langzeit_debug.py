# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, Langzeit (unabhängig vom Team geschrieben): Feld „weg“ im Papierkorb passt genau zum Aufräumen
(Grenze, Jahreswechsel, Schaltjahr, Mitternacht), VACUUM nach der Nachtsicherung verliert nichts, hält die Schwelle, wartet auf das Schloss,
läuft nicht beim Download und nennt bei Fehlern keine Einzelheiten."""
import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import db as dbmod, db_sicherung, papierkorb  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

UTC = timezone.utc


def _geleert(db, d: date, jetzt: datetime, ho: str = "6:00") -> None:
    """Belegt den Tag d mit Homeoffice ho und leert ihn zur Zeit jetzt: So liegt er im Papierkorb."""
    db.uhr = lambda: jetzt
    routen_zeiten.tag_mit_rueckgaengig(db, {"datum": d.isoformat(), "ho": ho, "notiz": "Gegenprobe"})
    routen_zeiten.tag_mit_rueckgaengig(db, {"datum": d.isoformat()})


def _eintrag(db, d: date, jetzt: datetime):
    """Der Papierkorb-Eintrag des Tages d in der Liste zur Zeit jetzt, sonst None."""
    return next((e for e in papierkorb.liste(db, jetzt) if e["datum"] == d.isoformat()), None)


def _zeilen(db) -> int:
    """Zahl der Zeilen in der Tabelle papierkorb (auch fällige, die die Liste schon ausblendet)."""
    with db._c() as c:
        return c.execute("SELECT COUNT(*) FROM papierkorb").fetchone()[0]


def _frei(pfad: str) -> int:
    """Freie Seiten der Datei."""
    con = sqlite3.connect(pfad)
    try:
        return con.execute("PRAGMA freelist_count").fetchone()[0]
    finally:
        con.close()


def _freiraum(db, kb: int) -> None:
    """Schreibt kb Kilobyte in meta und löscht sie wieder: Die Seiten bleiben als freier Platz in der Datei."""
    db.meta_setzen("gegen_langzeit", "x" * (kb * 1024))
    with db._c() as c:
        c.execute("DELETE FROM meta WHERE k='gegen_langzeit'")


class WegPasstZumAufraeumen(unittest.TestCase):
    """Das Datum „wird am … entfernt“ ist genau der Zeitpunkt, ab dem die App den Eintrag wirklich wegräumt."""

    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def test_bis_zum_zeitpunkt_weg_bleibt_der_eintrag_sichtbar(self):
        jetzt = datetime(2030, 6, 3, 14, 5, 0, tzinfo=UTC)
        _geleert(self.db, date(2030, 6, 3), jetzt)
        weg = datetime.fromisoformat(_eintrag(self.db, date(2030, 6, 3), jetzt)["weg"])
        self.assertIsNotNone(_eintrag(self.db, date(2030, 6, 3), weg))

    def test_eine_sekunde_nach_weg_ist_der_eintrag_aus_der_liste(self):
        jetzt = datetime(2030, 6, 3, 14, 5, 0, tzinfo=UTC)
        _geleert(self.db, date(2030, 6, 3), jetzt)
        weg = datetime.fromisoformat(_eintrag(self.db, date(2030, 6, 3), jetzt)["weg"])
        self.assertIsNone(_eintrag(self.db, date(2030, 6, 3), weg + timedelta(seconds=1)))

    def test_nachtsicherung_eine_sekunde_vor_weg_behaelt_den_eintrag(self):
        jetzt = datetime(2030, 6, 3, 14, 5, 0, tzinfo=UTC)
        _geleert(self.db, date(2030, 6, 3), jetzt)
        weg = datetime.fromisoformat(_eintrag(self.db, date(2030, 6, 3), jetzt)["weg"])
        self.db.uhr = lambda: weg - timedelta(seconds=1)
        self.db.sicherung(os.path.join(tempfile.mkdtemp(), "sicherung"))
        self.assertEqual(_zeilen(self.db), 1)

    def test_nachtsicherung_nach_weg_entfernt_den_eintrag_endgueltig(self):
        jetzt = datetime(2030, 6, 3, 14, 5, 0, tzinfo=UTC)
        _geleert(self.db, date(2030, 6, 3), jetzt)
        weg = datetime.fromisoformat(_eintrag(self.db, date(2030, 6, 3), jetzt)["weg"])
        self.db.uhr = lambda: weg + timedelta(seconds=1)
        self.db.sicherung(os.path.join(tempfile.mkdtemp(), "sicherung"))
        self.assertEqual(_zeilen(self.db), 0)

    def test_weg_traegt_die_zone_damit_der_browser_weltzeit_liest(self):
        jetzt = datetime(2030, 6, 3, 14, 5, 0, tzinfo=UTC)
        _geleert(self.db, date(2030, 6, 3), jetzt)
        self.assertIsNotNone(datetime.fromisoformat(_eintrag(self.db, date(2030, 6, 3), jetzt)["weg"]).tzinfo)

    def test_weg_ueber_jahreswechsel_um_mitternacht(self):
        jetzt = datetime(2030, 12, 31, 23, 59, 59, tzinfo=UTC)
        _geleert(self.db, date(2030, 12, 31), jetzt)
        self.assertEqual(_eintrag(self.db, date(2030, 12, 31), jetzt)["weg"], "2031-01-30T23:59:59+00:00")

    def test_weg_im_schaltjahr_zaehlt_den_29_februar(self):
        jetzt = datetime(2028, 2, 15, 0, 0, 0, tzinfo=UTC)
        _geleert(self.db, date(2028, 2, 15), jetzt)
        self.assertEqual(_eintrag(self.db, date(2028, 2, 15), jetzt)["weg"], "2028-03-16T00:00:00+00:00")

    def test_weg_ohne_schaltjahr(self):
        jetzt = datetime(2029, 2, 15, 0, 0, 0, tzinfo=UTC)
        _geleert(self.db, date(2029, 2, 15), jetzt)
        self.assertEqual(_eintrag(self.db, date(2029, 2, 15), jetzt)["weg"], "2029-03-17T00:00:00+00:00")

    def test_feiertag_im_papierkorb_bekommt_weg(self):
        jetzt = datetime(2030, 12, 26, 8, 0, tzinfo=UTC)                         # 2. Weihnachtstag
        _geleert(self.db, date(2030, 12, 25), jetzt, ho="2:00")
        self.assertEqual(_eintrag(self.db, date(2030, 12, 25), jetzt)["weg"], "2031-01-25T08:00:00+00:00")

    def test_tag_mit_0_minuten_und_notiz_im_papierkorb_bekommt_weg(self):
        jetzt = datetime(2030, 4, 1, 0, 0, tzinfo=UTC)
        _geleert(self.db, date(2030, 4, 1), jetzt, ho="0:00")
        self.assertEqual(_eintrag(self.db, date(2030, 4, 1), jetzt)["weg"], "2030-05-01T00:00:00+00:00")

    def test_weg_liegt_genau_tage_nach_dem_loeschen_fuer_jeden_eintrag(self):
        zeiten = [datetime(2030, 3, 1, 9, tzinfo=UTC) + timedelta(days=i, minutes=7 * i) for i in range(5)]
        for i, z in enumerate(zeiten):
            _geleert(self.db, date(2030, 3, 1) + timedelta(days=i), z)
        liste = papierkorb.liste(self.db, zeiten[-1])
        self.assertEqual(len(liste), 5)
        for e in liste:
            with self.subTest(datum=e["datum"]):
                self.assertEqual(datetime.fromisoformat(e["weg"]) - datetime.fromisoformat(e["zeit"]), timedelta(days=papierkorb.TAGE))

    def test_liste_bleibt_lesend(self):
        jetzt = datetime(2030, 6, 3, 14, 5, 0, tzinfo=UTC)
        _geleert(self.db, date(2030, 6, 3), jetzt)
        papierkorb.liste(self.db, jetzt + timedelta(days=papierkorb.TAGE + 5))
        self.assertEqual(_zeilen(self.db), 1)


class VerdichtenSchwelle(unittest.TestCase):
    """VACUUM erst über VERDICHTEN_AB_SEITEN freien Seiten."""

    def setUp(self):
        """Legt eine frische Datenbank mit 600 freien Seiten an und merkt deren Zahl."""
        self.db = frisch()
        _freiraum(self.db, 600)
        self.frei = _frei(self.db.pfad)

    def test_genau_an_der_schwelle_kein_vacuum(self):
        with mock.patch.object(db_sicherung, "VERDICHTEN_AB_SEITEN", self.frei):
            self.assertFalse(self.db.verdichten())
        self.assertEqual(_frei(self.db.pfad), self.frei)

    def test_eine_seite_ueber_der_schwelle_vacuum(self):
        with mock.patch.object(db_sicherung, "VERDICHTEN_AB_SEITEN", self.frei - 1):
            self.assertTrue(self.db.verdichten())
        self.assertEqual(_frei(self.db.pfad), 0)


class VerdichtenVerliertNichts(unittest.TestCase):
    """Nach Sicherung und VACUUM sind Tage, Papierkorb und Sicherung vollständig und die Datei heil."""

    def setUp(self):
        """Legt eine frische Datenbank mit fester Uhr und 40 Tagen ab 01.01.2030 an und legt den 05.03.2030 zusätzlich in den Papierkorb."""
        self.db = frisch()
        self.jetzt = datetime(2030, 3, 10, 12, 0, tzinfo=UTC)
        self.db.uhr = lambda: self.jetzt
        for i in range(40):
            routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": (date(2030, 1, 1) + timedelta(days=i)).isoformat(), "ho": "7:30", "notiz": f"Tag {i}"})
        _geleert(self.db, date(2030, 3, 5), self.jetzt)
        _freiraum(self.db, 2048)
        self.vorher = [(t.datum, t.ho, t.notiz) for t in self.db.tage(2030)]
        self.ordner = os.path.join(tempfile.mkdtemp(), "sicherung")
        self.ziel = self.db.sicherung(self.ordner)

    def test_datei_ist_verdichtet(self):
        self.assertEqual(_frei(self.db.pfad), 0)

    def test_tage_unveraendert(self):
        self.assertEqual([(t.datum, t.ho, t.notiz) for t in self.db.tage(2030)], self.vorher)

    def test_papierkorb_unveraendert(self):
        self.assertEqual(len(papierkorb.liste(self.db, self.jetzt)), 1)

    def test_integritaet_der_datei(self):
        con = sqlite3.connect(self.db.pfad)
        try:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        finally:
            con.close()

    def test_sicherung_enthaelt_alle_tage(self):
        con = sqlite3.connect(self.ziel)
        try:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM tag").fetchone()[0], len(self.vorher))
        finally:
            con.close()

    def test_wiederherstellen_aus_dem_papierkorb_klappt_nach_vacuum(self):
        [e] = papierkorb.liste(self.db, self.jetzt)
        self.assertEqual(papierkorb.wiederherstellen(self.db, e["id"], self.jetzt)["datum"], "2030-03-05")

    def test_schreiben_nach_vacuum_klappt(self):
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": "2030-03-20", "ho": "1:00"})
        self.assertIn(date(2030, 3, 20), [t.datum for t in self.db.tage(2030)])


class VerdichtenNurNachtsicherung(unittest.TestCase):
    """Download der Sicherung verdichtet nicht; die Nachtsicherung verdichtet genau einmal."""

    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def test_download_verdichtet_nicht(self):
        with mock.patch.object(dbmod.Db, "verdichten") as v:
            self.db.sicherung_bytes()
        v.assert_not_called()

    def test_nachtsicherung_verdichtet_einmal(self):
        with mock.patch.object(dbmod.Db, "verdichten") as v:
            self.db.sicherung(os.path.join(tempfile.mkdtemp(), "sicherung"))
        v.assert_called_once_with()

    def test_ohne_freien_platz_bleibt_datei_gleich_gross(self):
        groesse = os.path.getsize(self.db.pfad)
        self.db.sicherung(os.path.join(tempfile.mkdtemp(), "sicherung"))
        self.assertEqual(os.path.getsize(self.db.pfad), groesse)


class VerdichtenSchlossUndFehler(unittest.TestCase):
    """VACUUM wartet auf das Schloss der App; Fehler landen nur als Typname im Log."""

    def setUp(self):
        """Legt eine frische Datenbank mit 2048 freien Seiten an."""
        self.db = frisch()
        _freiraum(self.db, 2048)

    def test_wartet_auf_das_schloss_der_app(self):
        fertig = threading.Event()
        with self.db.lock:
            t = threading.Thread(target=lambda: (self.db.verdichten(), fertig.set()), daemon=True)
            t.start()
            self.assertFalse(fertig.wait(0.3))                                   # Schloss gehalten: VACUUM läuft nicht dazwischen
        self.assertTrue(fertig.wait(10))
        self.assertEqual(_frei(self.db.pfad), 0)

    def test_fehler_nennt_nur_den_typ(self):
        geheim = "C:/geheimer/pfad/zeiterfassung.db"
        echt = sqlite3.connect

        def kaputt(pfad, *a, **k):
            """VACUUM-Verbindung scheitert mit einem Text, der nicht ins Log darf."""
            if k.get("timeout") == dbmod.VERDICHTEN_WARTEN_S:
                raise sqlite3.OperationalError(f"unable to open {geheim}")
            return echt(pfad, *a, **k)
        aus = io.StringIO()
        with mock.patch.object(dbmod.sqlite3, "connect", kaputt), contextlib.redirect_stdout(aus):
            self.assertFalse(self.db.verdichten())
        self.assertIn("OperationalError", aus.getvalue())
        self.assertNotIn(geheim, aus.getvalue())

    def test_oserror_wird_abgefangen(self):
        with mock.patch.object(dbmod.sqlite3, "connect", side_effect=OSError("Laufwerk weg")), contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(self.db.verdichten())

    def test_fremde_lesesperre_haelt_vacuum_nicht_ewig_auf(self):
        fremd = sqlite3.connect(self.db.pfad, isolation_level=None)
        fremd.execute("BEGIN")
        fremd.execute("SELECT COUNT(*) FROM meta").fetchone()                     # offene Lesetransaktion
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                ergebnis = self.db.verdichten()
            self.assertIn(ergebnis, (True, False))                               # kein Hänger, keine Ausnahme
        finally:
            fremd.execute("ROLLBACK")
            fremd.close()


class PapierkorbAntwortSicher(unittest.TestCase):
    """Das neue Feld kommt aus der Datenbank, nicht aus der Anfrage, und ist reine Zeit."""

    def test_weg_ist_iso_zeit_ohne_fremde_zeichen(self):
        db = frisch()
        jetzt = datetime(2030, 6, 3, 14, 5, tzinfo=UTC)
        _geleert(db, date(2030, 6, 3), jetzt)
        weg = _eintrag(db, date(2030, 6, 3), jetzt)["weg"]
        self.assertRegex(weg, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$")

    def test_antwort_bleibt_json(self):
        db = frisch()
        jetzt = datetime(2030, 6, 3, 14, 5, tzinfo=UTC)
        _geleert(db, date(2030, 6, 3), jetzt)
        self.assertEqual(json.loads(json.dumps(papierkorb.liste(db, jetzt)))[0]["weg"], "2030-07-03T14:05:00+00:00")


if __name__ == "__main__":
    unittest.main()
