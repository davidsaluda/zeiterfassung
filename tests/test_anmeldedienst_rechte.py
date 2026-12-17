# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tests zur Härtung H4 im Anmeldedienst: Bestehende Datenordner, Datenbanken und Nachtsicherungen werden einmalig auf nur Besitzer umgestellt
(Ordner 0700, Dateien 0600), aber erst nach einer geprüften Sicherung jeder Datenbank. Nur Wegwerf-Ordner, nie die echte Datenbank."""
import hashlib
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import unittest
from unittest import mock

from tests.test_anmeldedienst import anmeldedienst, ohne_dienst_umgebung

NACHTSICHERUNG = re.compile(r"(?:zeiterfassung|homeoffice)-(\d{4}-\d{2}-\d{2})\.db")   # wie app/daten/db_sicherung.py: dieses Muster räumt die App auf


def _datenbank(pfad: str) -> None:
    """Legt eine kleine SQLite-Datenbank mit einer Zeile an."""
    with sqlite3.connect(pfad) as db:
        db.execute("PRAGMA journal_mode=WAL")            # wie die App
        db.execute("CREATE TABLE t (x)")
        db.execute("INSERT INTO t VALUES (1)")
    db.close()


def _hash(pfad: str) -> str:
    """SHA-256 des Dateiinhalts."""
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class RechteBasis(unittest.TestCase):
    """Wegwerf-Aufbau: Anmeldedienst-Ordner und ein Personenordner mit Datenbank und Nachtsicherung, offen lesbar wie ein alter Bestand."""

    def setUp(self):
        """Legt den Wegwerf-Bestand mit Rechten 0755/0644 an."""
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.daten = os.path.join(self.tmp, "data")
        self.person = os.path.join(self.tmp, "personen", "p1")
        self.nacht = os.path.join(self.person, "sicherung")
        os.makedirs(self.daten)
        os.makedirs(self.nacht)
        self.db = os.path.join(self.person, "zeiterfassung.db")
        _datenbank(self.db)
        _datenbank(os.path.join(self.nacht, "zeiterfassung-2026-12-13.db"))
        with open(os.path.join(self.daten, "anmeldedienst.json"), "w", encoding="utf-8") as f:
            f.write('{"personen": []}')
        for wurzel, ordner, dateien in os.walk(self.tmp):
            os.chmod(wurzel, 0o755)
            for d in dateien:
                os.chmod(os.path.join(wurzel, d), 0o644)

    def umstellen(self):
        """Ruft die Umstellung für den Wegwerf-Aufbau auf -> Meldungen."""
        return anmeldedienst.rechte_einschraenken(self.daten, [self.person])

    def merker(self) -> bool:
        """Ist der Merker der erledigten Umstellung gesetzt?"""
        return os.path.exists(os.path.join(self.daten, anmeldedienst.RECHTE_MERKER))


class RechteAblauf(RechteBasis):
    """Reihenfolge Sicherung vor chmod, Abbruch und Merker; läuft auf jeder Plattform (chmod beobachtet)."""

    def test_sicherung_geprueft_inhalt_unveraendert_und_merker(self):
        vorher = _hash(self.db)
        meldungen = self.umstellen()
        kopie = os.path.join(self.nacht, anmeldedienst.RECHTE_SICHERUNG.format(name="zeiterfassung.db"))
        with sqlite3.connect(kopie) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT x FROM t").fetchall(), [(1,)])
        db.close()
        self.assertEqual(_hash(self.db), vorher)
        self.assertFalse(NACHTSICHERUNG.fullmatch(os.path.basename(kopie)))
        self.assertTrue(self.merker())
        self.assertNotIn(self.tmp, "\n".join(meldungen))

    def test_kaputte_datenbank_stellt_nichts_um(self):
        with open(self.db, "wb") as f:
            f.write(b"keine Datenbank " * 64)
        with mock.patch.object(anmeldedienst.os, "chmod") as chmod:
            meldungen = self.umstellen()
        chmod.assert_not_called()
        self.assertFalse(self.merker())
        self.assertEqual(meldungen, [anmeldedienst.LOG_RECHTE_OHNE_SICHERUNG.format(ordner="p1", fehler="DatabaseError")])
        self.assertEqual(os.listdir(self.nacht), ["zeiterfassung-2026-12-13.db"])     # keine halbe Kopie übrig

    def test_mit_merker_kein_zweiter_lauf(self):
        self.umstellen()
        with mock.patch.object(anmeldedienst.os, "chmod") as chmod:
            self.assertEqual(self.umstellen(), [])
        chmod.assert_not_called()

    def test_chmod_fehler_kein_merker(self):
        echt, nacht = os.chmod, os.path.join(self.nacht, "zeiterfassung-2026-12-13.db")

        def chmod(pfad, modus):
            """Scheitert nur an der Nachtsicherung, sonst echtes chmod."""
            if os.path.normpath(pfad) == os.path.normpath(nacht):
                raise PermissionError
            echt(pfad, modus)
        with mock.patch.object(anmeldedienst.os, "chmod", side_effect=chmod):
            meldungen = self.umstellen()
        self.assertFalse(self.merker())
        self.assertEqual(meldungen, [anmeldedienst.LOG_RECHTE_TEILWEISE.format(anzahl=1, fehler="PermissionError")])

    def test_ordner_ohne_datenbank_und_fehlender_ordner(self):
        leer = os.path.join(self.tmp, "personen", "leer")
        os.makedirs(leer)
        anmeldedienst.rechte_einschraenken(self.daten, [leer, os.path.join(self.tmp, "fehlt")])
        self.assertTrue(self.merker())

    def test_papierkorb_wird_mitgesichert(self):
        korb = os.path.join(self.tmp, "papierkorb", "20261201-000000_alt")
        os.makedirs(korb)
        _datenbank(os.path.join(korb, "zeiterfassung.db"))
        anmeldedienst.rechte_einschraenken(self.daten, [self.person, os.path.join(self.tmp, "papierkorb")])
        self.assertTrue(os.path.isfile(os.path.join(korb, "sicherung", anmeldedienst.RECHTE_SICHERUNG.format(name="zeiterfassung.db"))))
        self.assertTrue(self.merker())


class RechteImDienst(unittest.TestCase):
    """dienst() ruft die Umstellung unter POSIX mit gemeinsamem Personenordner, Papierkorb und Personenordnern auf, unter Windows nie."""

    class Halt(Exception):
        """Bricht dienst() nach der Umstellung ab, bevor ein Anmeldedienst entsteht."""

    def aufruf(self, posix: bool) -> mock.Mock:
        """Führt dienst() bis zum Anlegen des Anmeldedienstes aus -> der beobachtete rechte_einschraenken."""
        umgebung = ohne_dienst_umgebung(ANMELDEDIENST_PERSONEN="/x/personen", ANMELDEDIENST_PAPIERKORB="/x/korb")
        with mock.patch.dict(os.environ, umgebung, clear=True), mock.patch.object(anmeldedienst, "RECHTE_POSIX", posix), \
                mock.patch.object(anmeldedienst.anmelde_betrieb, "notdienst_oder_none", return_value=None), \
                mock.patch.object(anmeldedienst.anmelde_personen, "uebernehmen", return_value=[]), \
                mock.patch.object(anmeldedienst.anmelde_sitzungen, "codes_nachtragen", return_value=[]), \
                mock.patch.object(anmeldedienst.anmelde_grund, "personen_lesen", return_value=[{"ordner": "/x/personen/p1"}]), \
                mock.patch.object(anmeldedienst.anmelde_betrieb, "rechte_einschraenken", return_value=[]) as rechte, \
                mock.patch.object(anmeldedienst, "Anmeldedienst", side_effect=self.Halt):
            with self.assertRaises(self.Halt):
                anmeldedienst.dienst("/x/data")
        return rechte

    def test_posix_ruft_mit_allen_wurzeln(self):
        self.aufruf(True).assert_called_once_with("/x/data", ["/x/personen", "/x/korb", "/x/personen/p1"])

    def test_windows_ruft_nie(self):
        self.aufruf(False).assert_not_called()


@unittest.skipUnless(os.name == "posix", "Dateirechte nur unter POSIX")
class RechteModus(RechteBasis):
    """Echte Modusbits nach der Umstellung (nur POSIX)."""

    def modus(self, pfad: str) -> int:
        """Rechte-Bits ohne Dateiart."""
        return stat.S_IMODE(os.lstat(pfad).st_mode)

    def test_ordner_0700_dateien_0600(self):
        self.umstellen()
        for wurzel in (self.daten, self.person):
            for ort, ordner, dateien in os.walk(wurzel):
                self.assertEqual(self.modus(ort), 0o700, ort)
                for d in dateien:
                    self.assertEqual(self.modus(os.path.join(ort, d)), 0o600, d)
        self.assertEqual(self.modus(os.path.join(self.nacht, "zeiterfassung-2026-12-13.db")), 0o600)

    def test_offene_wal_datei_wird_gesichert_und_umgestellt(self):
        offen = sqlite3.connect(self.db)                    # hält -wal und -shm offen wie ein laufender Dienst
        self.addCleanup(offen.close)
        offen.execute("PRAGMA wal_autocheckpoint=0")
        offen.execute("INSERT INTO t VALUES (2)")
        offen.commit()
        vorher = _hash(self.db)
        self.assertEqual(self.umstellen(), [anmeldedienst.LOG_RECHTE_FERTIG])
        self.assertEqual(_hash(self.db), vorher)
        kopie = sqlite3.connect(os.path.join(self.nacht, anmeldedienst.RECHTE_SICHERUNG.format(name="zeiterfassung.db")))
        self.addCleanup(kopie.close)
        self.assertEqual(kopie.execute("SELECT x FROM t ORDER BY x").fetchall(), [(1,), (2,)])
        for endung in ("-wal", "-shm"):
            self.assertEqual(self.modus(self.db + endung), 0o600, endung)

    def test_link_nach_draussen_bleibt(self):
        draussen = os.path.join(self.tmp, "draussen.txt")
        with open(draussen, "w", encoding="utf-8") as f:
            f.write("x")
        os.chmod(draussen, 0o644)
        os.symlink(draussen, os.path.join(self.person, "link"))
        self.umstellen()
        self.assertEqual(self.modus(draussen), 0o644)


if __name__ == "__main__":
    unittest.main()
