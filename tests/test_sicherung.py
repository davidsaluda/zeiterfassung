# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Verschlüsselte Sicherung der Handy-Fassung (sicherung.py): Dateiformat, Fehlerfälle, Ziele, Automatik und Schnittstelle.
Alle Daten sind erfunden, die Passwörter stehen nur für diese Tests hier."""
import base64
import json
import os
import sqlite3
import struct
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import zlib
from datetime import date, datetime, timedelta

from daten import sync
from daten import aes
import pruefdaten
from kern import regeln
import server
from daten import sicherung
from daten.db import Db
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.test_sicherung“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests import testhilfen

PASSWORT = "Nur-ein-Test-2033"
# Eine Datei im Format 1, am 15.11.2026 mit packen() erzeugt (Passwort „Format-1-Probe“). Jede spätere Fassung der App muss sie weiter lesen können.
FORMAT_1 = ("WkVJVFNJQ0gBAQABhqABAgMEBQYHCAkKCwwNDg8QBME6jRsuTue/ikxPS2+AyuU2RsU0HJfYXDo9dOlHhaPg5IvXFdNJduv0ncmv+ZFSK6S/HzwS+PXzEkGK+yEOSHk3wxXX7Rp8vhwaWh+K5wlly232BIi1rNHIUWDmw6j9R1jln2CpQQ4cABbY2939moRcCPBUJ0zsqRG4KNtdUPqa8Yvg1ITEKR/kerhqldLht7IfPcP+gDk+4HaJ6IuvWz6lhW64w5D2pwQM8SQ/LR+2O4UOYeOmK5IptnkMfyuRFg==")


def neue_db(ordner):
    """Liefert eine neue Datenbank im Ordner, befüllt mit dem Prüfdatensatz."""
    db = Db(os.path.join(ordner, "zeiterfassung.db"))
    pruefdaten.befuellen(db)
    return db


class Format(unittest.TestCase):
    """Prüft das Dateiformat der Sicherung: Verschlüsselung (AES-256-GCM), Kopf, falsches Passwort, beschädigte, fremde und alte Dateien."""
    @classmethod
    def setUpClass(cls):
        """Leitet einmal einen Schlüssel aus dem Testpasswort und einem festen Salz ab."""
        cls.salz = bytes(range(16))
        cls.schluessel = sicherung.schluessel_ableiten(PASSWORT, cls.salz, sicherung.RUNDEN_MIN)

    def paket(self, daten=b"Inhalt \x00\xff" * 500, art="sqlite"):
        """Liefert verschlüsselte Testdaten mit dem festen Schlüssel."""
        return sicherung.packen(daten, art, self.schluessel, self.salz, sicherung.RUNDEN_MIN, "abcdef0123456789", "2033-05-02T08:00:00")

    def test_hin_und_zurueck(self):
        daten = os.urandom(70000) + b"\x00" * 5000
        roh = self.paket(daten)
        kopf, zurueck = sicherung.auspacken(roh, passwort=PASSWORT)
        self.assertEqual(zurueck, daten)
        self.assertEqual(kopf["art"], "sqlite")
        self.assertEqual(kopf["erstellt"], "2033-05-02T08:00:00")
        self.assertEqual(sicherung.auspacken(roh, schluessel=self.schluessel)[1], daten)
        self.assertEqual(sicherung.auspacken(self.paket(b""), passwort=PASSWORT)[1], b"")

    def test_kopf_nach_beschreibung(self):
        roh = self.paket()
        self.assertEqual(roh[:8], b"ZEITSICH")
        self.assertEqual(roh[8], 2)                                         # Version des Formats: 2 = AES-256-GCM
        self.assertEqual(struct.unpack(">I", roh[10:14])[0], sicherung.RUNDEN_MIN)
        self.assertEqual(roh[14:30], self.salz)
        self.assertEqual(sicherung.KOPF.size, 54)

    def test_inhalt_ist_nicht_lesbar(self):
        geheimnis = b"Sehr geheimer Eintrag vom 02.05.2033 " * 40
        roh = self.paket(geheimnis)
        self.assertNotIn(b"geheim", roh)
        self.assertNotIn(b"sqlite", roh)                                    # auch der innere Kopf ist verschlüsselt
        self.assertNotEqual(roh, self.paket(geheimnis))                     # jede Datei hat einen neuen Einmalwert

    def test_falsches_passwort(self):
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.auspacken(self.paket(), passwort="Ganz-anderes-Wort")
        self.assertEqual(str(f.exception), sicherung.FALSCHES_PASSWORT)
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.auspacken(self.paket())
        self.assertEqual(str(f.exception), sicherung.PASSWORT_NOETIG)

    def test_beschaedigte_datei(self):
        roh = self.paket()
        for stelle in (sicherung.KOPF.size, sicherung.KOPF.size + 40, len(roh) - 40, len(roh) - 1, 31):      # Inhalt, Prüfsumme, Einmalwert
            kaputt = bytearray(roh)
            kaputt[stelle] ^= 1
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.auspacken(bytes(kaputt), passwort=PASSWORT)
            self.assertEqual(str(f.exception), sicherung.BESCHAEDIGT, stelle)
        for kurz in (roh[:-1], roh[:len(roh) // 2], roh[:sicherung.KOPF.size + 32]):                        # abgeschnitten
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.auspacken(kurz, passwort=PASSWORT)
            self.assertEqual(str(f.exception), sicherung.BESCHAEDIGT)

    def test_fremde_datei(self):
        for roh in (b"", b"SQLite format 3\x00" + b"\x00" * 200, b"ZEITSICH", os.urandom(300)):
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.auspacken(roh, passwort=PASSWORT)
            self.assertEqual(str(f.exception), sicherung.KEINE_SICHERUNG)

    def test_neuere_fassung_wird_erkannt(self):
        roh = bytearray(self.paket())
        roh[8] = sicherung.FORMAT + 1
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.auspacken(bytes(roh), passwort=PASSWORT)
        self.assertEqual(str(f.exception), sicherung.ZU_NEU)

    def test_unsinnige_runden_werden_abgelehnt(self):
        """Eine präparierte Datei darf das Gerät nicht minutenlang rechnen lassen und keine schwache Ableitung erzwingen."""
        for runden in (1, 1000, sicherung.RUNDEN_MAX + 1, 2 ** 32 - 1):
            roh = bytearray(self.paket())
            roh[10:14] = struct.pack(">I", runden)
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.auspacken(bytes(roh), passwort=PASSWORT)
            self.assertEqual(str(f.exception), sicherung.BESCHAEDIGT)

    def test_format_2_ist_aes_256_gcm(self):
        """Der Inhalt ist mit AES-256-GCM verschlüsselt: erste Hälfte des abgeleiteten Schlüssels, die ersten 12 Byte des Einmalwerts, der Kopf wird mit geprüft."""
        daten = b"Tag 02.05.2033 " * 300
        roh = self.paket(daten)
        kopf, geheim = roh[:sicherung.KOPF.size], roh[sicherung.KOPF.size:]
        klar = zlib.decompress(aes.entschluesseln(self.schluessel[:32], kopf[30:42], geheim, kopf))
        self.assertTrue(klar.endswith(daten))
        self.assertEqual(len(roh), sicherung.KOPF.size + len(zlib.compress(klar, 6)) + aes.MARKE)     # Kopf, Geheimtext, 16 Byte Prüfmarke
        with self.assertRaises(aes.Ungueltig):                                                        # der lesbare Kopf ist gegen Änderung geschützt
            aes.entschluesseln(self.schluessel[:32], kopf[30:42], geheim, kopf[:-1] + b"\x00")
        self.assertEqual(sicherung.kopf_lesen(roh)["format"], 2)

    def test_ohne_aes_wird_nichts_schwaecher_geschrieben(self):
        """Fehlt AES auf einem Gerät (weder OpenSSL noch pycryptodome), schreibt die App keine Sicherung im alten Format, sondern sagt es. Alte Dateien bleiben lesbar."""
        roh, lib, crypto = self.paket(), aes._lib, getattr(aes, "_crypto", None)
        aes._lib = aes._crypto = None
        try:
            for aufruf in (self.paket, lambda: sicherung.auspacken(roh, passwort=PASSWORT)):
                with self.assertRaises(sicherung.SicherungFehler) as f:
                    aufruf()
                self.assertEqual(str(f.exception), sicherung.OHNE_AES)
            self.assertEqual(sicherung.auspacken(base64.b64decode(FORMAT_1), passwort="Format-1-Probe")[0]["art"], "probe")
        finally:
            aes._lib, aes._crypto = lib, crypto

    def test_ohne_schluesselableitung_klarer_fehler(self):
        """Fehlt PBKDF2 (weder hashlib.pbkdf2_hmac aus OpenSSL noch pycryptodome), sagt die App das, statt mit einem internen Fehler abzubrechen."""
        crypto = getattr(aes, "_crypto", None)
        aes._crypto = None
        try:
            with unittest.mock.patch.object(sicherung.hashlib, "pbkdf2_hmac", None), self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.schluessel_ableiten(PASSWORT, self.salz, sicherung.RUNDEN_MIN)
            self.assertEqual(str(f.exception), sicherung.OHNE_AES)
        finally:
            aes._crypto = crypto

    def test_alte_datei_im_format_1_bleibt_lesbar(self):
        kopf, daten = sicherung.auspacken(base64.b64decode(FORMAT_1), passwort="Format-1-Probe")
        self.assertEqual(kopf, {"art": "probe", "erstellt": "2026-11-15T23:30:00", "app": "20261116.0070", "geraet": "0123456789abcdef"})
        self.assertEqual(daten, "Zeiterfassung, Sicherungsformat 1, äöü".encode("utf-8"))

    def test_unicode_schreibweisen_des_passworts(self):
        self.assertEqual(sicherung.schluessel_ableiten("Ärger-im-Büro", self.salz, sicherung.RUNDEN_MIN),
                         sicherung.schluessel_ableiten("Ärger-im-Büro", self.salz, sicherung.RUNDEN_MIN))


class Aes(unittest.TestCase):
    """AES-256-GCM kommt aus OpenSSL (aes.py). Die Prüfwerte stammen aus der Beschreibung von GCM (McGrew und Viega, Testfälle 13 und 16)."""
    K = bytes.fromhex("feffe9928665731c6d6a8f9467308308feffe9928665731c6d6a8f9467308308")
    IV = bytes.fromhex("cafebabefacedbaddecaf888")
    P = bytes.fromhex("d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a721c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b39")
    A = bytes.fromhex("feedfacedeadbeeffeedfacedeadbeefabaddad2")
    C = bytes.fromhex("522dc1f099567d07f47f37a32a84427d643a8cdcbfe5c0c97598a2bd2555d1aa8cb08e48590dbb3da7b08b1056828838c5f61e6393ba7a0abcc9f662")
    T = bytes.fromhex("76fc6ece0f4e1768cddf8853bb2d551b")

    def test_verfuegbar_und_bekannte_pruefwerte(self):
        self.assertTrue(aes.verfuegbar(), "OpenSSL mit AES-256-GCM wurde nicht gefunden")
        self.assertTrue(aes.selbsttest())
        self.assertEqual(aes.verschluesseln(self.K, self.IV, self.P, self.A), self.C + self.T)
        self.assertEqual(aes.entschluesseln(self.K, self.IV, self.C + self.T, self.A), self.P)
        self.assertEqual(aes.verschluesseln(bytes(32), bytes(12), b"").hex(), "530f8afbc74536b9a963b4f1c4cb738b")
        self.assertEqual(aes.entschluesseln(bytes(32), bytes(12), bytes.fromhex("530f8afbc74536b9a963b4f1c4cb738b")), b"")

    def test_jede_aenderung_wird_erkannt(self):
        gut = self.C + self.T
        for name, k, iv, daten, kopf in (("Daten", self.K, self.IV, bytes([gut[0] ^ 1]) + gut[1:], self.A), ("Marke", self.K, self.IV, gut[:-1] + bytes([gut[-1] ^ 1]), self.A),
                                         ("Kopf", self.K, self.IV, gut, self.A + b"x"), ("Schlüssel", bytes(32), self.IV, gut, self.A),
                                         ("Einmalwert", self.K, bytes(12), gut, self.A), ("zu kurz", self.K, self.IV, gut[:10], self.A)):
            with self.assertRaises(aes.Ungueltig, msg=name):
                aes.entschluesseln(k, iv, daten, kopf)

    def test_falsche_laengen_und_grosse_daten(self):
        for k, iv in ((self.K[:16], self.IV), (self.K, self.IV + b"\x00"), (b"", b"")):
            with self.assertRaises(ValueError):
                aes.verschluesseln(k, iv, b"x")
        gross = os.urandom(3_000_000)
        self.assertEqual(aes.entschluesseln(self.K, self.IV, aes.verschluesseln(self.K, self.IV, gross)), gross)


class NurFuerTests(unittest.TestCase):
    """Fund 15: Das Ziel im Speicher gehört zu den Tests, nicht ins Modul, das jede Fassung mitbaut."""

    def test_testziel_nicht_im_produktionsmodul(self):
        self.assertFalse(hasattr(sicherung, "TestZiel"))


class Ablauf(unittest.TestCase):
    """Prüft Sichern und Wiederherstellen: Passwort nie gespeichert, anderes Gerät, Passwortwechsel, beschädigte Sicherung und nicht erreichbares Ziel."""
    def setUp(self):
        """Senkt die Schlüssel-Runden, legt eine Datenbank mit dem Prüfdatensatz, ein Ziel im Speicher und ein Passwort an."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN                             # schnellere Tests, gleicher Weg
        self.t = tempfile.TemporaryDirectory()
        self.ordner = self.t.name
        self.db = neue_db(self.ordner)
        self.anzahl = len(self.db.tage_alle())
        self.ziel = TestZiel("drive")
        sicherung.passwort_setzen(self.ordner, PASSWORT)

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self.runden
        self.t.cleanup()

    def test_passwort_wird_nicht_gespeichert(self):
        text = open(os.path.join(self.ordner, sicherung.GERAET_DATEI), encoding="utf-8").read()
        self.assertNotIn(PASSWORT, text)
        self.assertNotIn(PASSWORT, json.dumps(sicherung.stand(self.ordner, self.ziel)))
        self.assertNotIn("schluessel", sicherung.stand(self.ordner, self.ziel))
        for falsch in ("kurz", "", None, 12345678, "x" * 201, "kaputt-\ud800-zeichen"):
            with self.assertRaises(sicherung.SicherungFehler):
                sicherung.passwort_setzen(self.ordner, falsch)

    def test_sichern_und_wiederherstellen(self):
        r = sicherung.sichern(self.db, self.ordner, self.ziel, datetime(2033, 5, 2, 8, 0, 0))
        self.assertTrue(r["ok"])
        self.assertRegex(r["datei"], r"^zeiterfassung-2033-05-02_080000-[0-9a-f]{6}\.zsich$")
        self.assertNotIn(b"SQLite format 3", self.ziel.dateien[r["datei"]])
        self.db.tag_setzen(date(2024, 3, 4), 0, 0, "urlaub", "nach der Sicherung geändert")
        self.assertNotEqual(pruefdaten.abweichungen(self.db), [])
        e = sicherung.wiederherstellen(self.db, self.ordner, self.ziel.lesen(r["datei"]))          # eigenes Gerät: ohne Passwort
        self.assertEqual(e["tage"], self.anzahl)
        self.assertEqual(pruefdaten.abweichungen(self.db), [])
        self.assertTrue(os.path.isfile(os.path.join(self.ordner, "sicherung", e["davor"])))      # der Stand davor ist gesichert
        self.assertGreater(self.db.saetze()[("tag", "2024-03-04")]["fassung"].get(self.db.geraet, 0), 1)   # Sync-Fund 5: neue Fassung, gilt beim Synchronisieren als neuester

    def test_wiederherstellen_nennt_die_beendete_uhr(self):
        """Nichts still verlieren: Läuft vor dem Wiederherstellen eine Uhr, nennt die Antwort ihren Beginn (uhr_beendet, ohne Sekunden);
        die Uhr ist danach aus, gebucht wird nichts in den eingespielten Stand."""
        r = sicherung.sichern(self.db, self.ordner, self.ziel)
        tage_vorher = self.db.tage_alle()
        self.db.stempel_setzen("ho", datetime(2026, 12, 9, 8, 15, 42))
        e = sicherung.wiederherstellen(self.db, self.ordner, self.ziel.lesen(r["datei"]))
        self.assertEqual(e["uhr_beendet"], "2026-12-09T08:15:00")
        self.assertIsNone(self.db.stempel_lesen())
        self.assertEqual(self.db.tage_alle(), tage_vorher)

    def test_alte_uhr_der_sicherung_meldet_nichts(self):
        """Eine Uhr, die nur in der Sicherung lief, ist nicht die Zeit dieser Person jetzt: kein Hinweis, Uhr aus."""
        self.db.stempel_setzen("dst", datetime(2025, 1, 2, 7, 0))
        r = sicherung.sichern(self.db, self.ordner, self.ziel)
        self.db.stempel_loeschen()
        e = sicherung.wiederherstellen(self.db, self.ordner, self.ziel.lesen(r["datei"]))
        self.assertEqual(e["uhr_beendet"], "")
        self.assertIsNone(self.db.stempel_lesen())

    def test_anderes_geraet_braucht_das_passwort(self):
        r = sicherung.sichern(self.db, self.ordner, self.ziel)
        roh = self.ziel.lesen(r["datei"])
        with tempfile.TemporaryDirectory() as neu:
            db2 = Db(os.path.join(neu, "zeiterfassung.db"))
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.wiederherstellen(db2, neu, roh)
            self.assertEqual(str(f.exception), sicherung.PASSWORT_NOETIG)
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.wiederherstellen(db2, neu, roh, "Falsch-geraten-1")
            self.assertEqual(str(f.exception), sicherung.FALSCHES_PASSWORT)
            self.assertEqual(db2.tage_alle(), [])                                                 # nach einem Fehler ist nichts verändert
            sicherung.wiederherstellen(db2, neu, roh, PASSWORT)
            self.assertEqual(pruefdaten.abweichungen(db2), [])

    def test_passwortwechsel_alte_sicherung_bleibt_lesbar(self):
        alt = self.ziel.lesen(sicherung.sichern(self.db, self.ordner, self.ziel, datetime(2033, 5, 2, 8, 0, 0))["datei"])
        sicherung.passwort_setzen(self.ordner, "Neues-Passwort-2")
        neu = self.ziel.lesen(sicherung.sichern(self.db, self.ordner, self.ziel, datetime(2033, 5, 3, 8, 0, 0))["datei"])
        self.assertNotEqual(sicherung.kopf_lesen(alt)["salz"], sicherung.kopf_lesen(neu)["salz"])
        with self.assertRaises(sicherung.SicherungFehler):
            sicherung.wiederherstellen(self.db, self.ordner, alt)                                 # passt nicht mehr zum Schlüssel des Geräts
        sicherung.wiederherstellen(self.db, self.ordner, alt, PASSWORT)
        sicherung.wiederherstellen(self.db, self.ordner, neu)

    def test_beschaedigte_sicherung_aendert_nichts(self):
        roh = bytearray(self.ziel.lesen(sicherung.sichern(self.db, self.ordner, self.ziel)["datei"]))
        roh[200] ^= 4
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.wiederherstellen(self.db, self.ordner, bytes(roh), PASSWORT)
        self.assertEqual(str(f.exception), sicherung.BESCHAEDIGT)
        self.assertEqual(pruefdaten.abweichungen(self.db), [])
        self.assertFalse(os.path.isdir(os.path.join(self.ordner, "sicherung")))

    def test_sicherung_mit_fremdem_inhalt(self):
        g = sicherung.geraet_lesen(self.ordner)
        schluessel, salz = bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"])
        for inhalt, art in ((b"keine Datenbank", "sqlite"), (self.db.sicherung_bytes(), "abgleich")):
            with self.assertRaises(ValueError):
                sicherung.wiederherstellen(self.db, self.ordner, sicherung.packen(inhalt, art, schluessel, salz, g["runden"]))
        boese = os.path.join(self.ordner, "boese.db")                       # Datenbank mit Trigger: wird wie beim unverschlüsselten Weg abgelehnt
        con = sqlite3.connect(boese)
        quelle = sqlite3.connect(os.path.join(self.ordner, "zeiterfassung.db"))
        quelle.backup(con)
        quelle.close()
        con.execute("CREATE TRIGGER t AFTER INSERT ON tag BEGIN DELETE FROM meta; END")
        con.commit()
        con.close()
        with self.assertRaises(ValueError):
            sicherung.wiederherstellen(self.db, self.ordner, sicherung.packen(open(boese, "rb").read(), "sqlite", schluessel, salz, g["runden"]))
        self.assertEqual(pruefdaten.abweichungen(self.db), [])

    def test_sicherung_aus_alter_app_wird_angepasst(self):
        """Eine Sicherung mit dem Tabellenstand einer frühen Fassung (ohne spätere Spalten) wird beim Einspielen auf den heutigen Stand gebracht."""
        alt = os.path.join(self.ordner, "alt.db")
        con = sqlite3.connect(alt)
        con.executescript("CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '');"
                          "CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);"
                          "INSERT INTO tag VALUES ('2033-05-02', 480, 0, '', 'alt');")
        con.commit()
        con.close()
        g = sicherung.geraet_lesen(self.ordner)
        roh = sicherung.packen(open(alt, "rb").read(), "sqlite", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"])
        self.assertEqual(sicherung.wiederherstellen(self.db, self.ordner, roh)["tage"], 1)
        tag = self.db.tage(2033)[0]
        self.assertEqual((tag.datum, tag.ho, tag.notiz, tag.konto, tag.attest), (date(2033, 5, 2), 480, "alt", 0, ""))
        self.db.tag_setzen(date(2033, 5, 3), 0, 480, "", "neu")              # und lässt sich weiter beschreiben

    def test_ziel_nicht_erreichbar_voll_oder_abgebrochen(self):
        for stoerung, text in (("weg", sicherung.ZIEL_WEG), ("voll", sicherung.ZIEL_VOLL), ("halb", sicherung.PROBE_FEHLER)):
            self.ziel.stoerung = stoerung
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.sichern(self.db, self.ordner, self.ziel)
            self.assertEqual(str(f.exception), text)
            self.ziel.stoerung = None
            self.assertEqual(self.ziel.dateien, {}, stoerung)                # keine halbe Datei bleibt liegen
            letzte = sicherung.stand(self.ordner, self.ziel)["letzte"]
            self.assertEqual((letzte["ok"], letzte["fehler"]), (False, text))
        self.assertEqual(pruefdaten.abweichungen(self.db), [])
        self.assertTrue(sicherung.sichern(self.db, self.ordner, self.ziel)["ok"])
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.sichern(self.db, self.ordner, None)
        self.assertEqual(str(f.exception), sicherung.KEIN_ZIEL)

    def test_ohne_passwort_keine_sicherung(self):
        with tempfile.TemporaryDirectory() as neu:
            db2 = Db(os.path.join(neu, "zeiterfassung.db"))
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.sichern(db2, neu, self.ziel)
            self.assertEqual(str(f.exception), sicherung.KEIN_PASSWORT)
            self.assertFalse(sicherung.faellig(sicherung.einstellungen_setzen(neu, auto=True), datetime(2033, 5, 2), True))

    def test_aufbewahren_nur_eigene(self):
        fremd = "zeiterfassung-2033-01-01_000000-ffffff.zsich"               # Sicherung eines anderen Geräts im selben Cloud-Ordner
        self.ziel.dateien[fremd] = b"x"
        self.ziel.dateien["Urlaubsfoto.jpg"] = b"y"
        sicherung.einstellungen_setzen(self.ordner, behalten=3)
        start = datetime(2033, 5, 2, 8, 0, 0)
        for i in range(6):
            sicherung.sichern(self.db, self.ordner, self.ziel, start + timedelta(days=i))
        namen = sorted(self.ziel.dateien)
        self.assertIn(fremd, namen)
        self.assertIn("Urlaubsfoto.jpg", namen)
        self.assertEqual([n[14:24] for n in namen if n not in (fremd, "Urlaubsfoto.jpg")], ["2033-05-05", "2033-05-06", "2033-05-07"])
        eintraege = sicherung.liste(self.ziel, sicherung.geraet_lesen(self.ordner)["geraet"])
        self.assertEqual([e["zeit"][:10] for e in eintraege], ["2033-05-07", "2033-05-06", "2033-05-05", "2033-01-01"])
        self.assertEqual([e["eigene"] for e in eintraege], [True, True, True, False])
        spaeter = start + timedelta(days=9)
        a = sicherung.sichern(self.db, self.ordner, self.ziel, spaeter)["datei"]                  # gleiche Sekunde: nichts wird überschrieben
        b = sicherung.sichern(self.db, self.ordner, self.ziel, spaeter)["datei"]
        self.assertNotEqual(a, b)

    def test_geraetedatei_wird_bei_lesefehler_nicht_ersetzt(self):
        """Ist die Datei gerade nicht lesbar, dürfen Kennung und Schlüssel nicht durch neue Vorgaben überschrieben werden."""
        pfad = os.path.join(self.ordner, sicherung.GERAET_DATEI)
        vorher = sicherung.geraet_lesen(self.ordner)
        inhalt = open(pfad, "rb").read()
        os.remove(pfad)
        os.mkdir(pfad)                                                      # steht für „gesperrt“ oder „kein Zugriff“
        try:
            with self.assertRaises(OSError):
                sicherung.geraet_lesen(self.ordner)
            with self.assertRaises(OSError):
                sicherung.geraet_aendern(self.ordner, auto=True)
        finally:
            os.rmdir(pfad)
            open(pfad, "wb").write(inhalt)
        self.assertEqual(sicherung.geraet_lesen(self.ordner), vorher)

    def test_aufraeumen_loescht_nie_die_neue_sicherung(self):
        """Fund Sync 1: Sicherungen mit Zukunftsdatum im Namen (Uhr ging einmal falsch) verdrängen nie die eben geschriebene."""
        kurz = sicherung.geraet_lesen(self.ordner)["geraet"][:6]
        zukunft = [f"zeiterfassung-2040-01-0{t}_000000-{kurz}.zsich" for t in (1, 2)]
        for n in zukunft:
            self.ziel.dateien[n] = b"x"
        sicherung.einstellungen_setzen(self.ordner, behalten=2)
        start = datetime(2033, 5, 2, 8, 0, 0)
        neue = [sicherung.sichern(self.db, self.ordner, self.ziel, start + timedelta(days=i))["datei"] for i in range(2)]
        for n in neue:
            self.assertIn(n, self.ziel.dateien)
        eigene = sorted(n for n in self.ziel.dateien if kurz in n)
        self.assertEqual(eigene, sorted(neue))                              # Zukunfts-Namen zählen als die ältesten

    def test_kaputte_geraetedatei_wird_beiseitegelegt(self):
        """Fund Sync 3: Eine unlesbare geraet.json wird nicht still ersetzt, sondern als „.kaputt-<Zeit>“ behalten und in Zu tun gemeldet."""
        pfad = os.path.join(self.ordner, sicherung.GERAET_DATEI)
        alt = sicherung.geraet_lesen(self.ordner)["geraet"]
        open(pfad, "w", encoding="utf-8").write('{"geraet": "' + alt + '", "schl')     # halb geschrieben
        g = sicherung.geraet_lesen(self.ordner)
        self.assertNotEqual(g["geraet"], alt)
        beiseite = [n for n in os.listdir(self.ordner) if n.startswith(sicherung.GERAET_DATEI + ".kaputt-")]
        self.assertEqual(len(beiseite), 1)
        self.assertIn(alt, open(os.path.join(self.ordner, beiseite[0]), encoding="utf-8").read())
        self.assertTrue(g["geraet_kaputt"])
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["geraet_kaputt"], g["geraet_kaputt"])     # bleibt beim nächsten Lesen
        from kern import zutun
        heute = datetime.fromisoformat(g["geraet_kaputt"])
        e = [x for x in zutun.eintraege(self.db, heute, {"geraet_kaputt": g["geraet_kaputt"]}) if x["id"] == "geraet-kaputt"]
        self.assertEqual(len(e), 1)
        self.assertEqual(e[0]["stufe"], "rot")
        self.assertFalse([x for x in zutun.eintraege(self.db, heute + timedelta(days=zutun.GERAET_KAPUTT_TAGE + 1), {"geraet_kaputt": g["geraet_kaputt"]}) if x["id"] == "geraet-kaputt"])

    def test_gleichzeitige_aenderungen_gehen_nicht_verloren(self):
        import threading
        def viele(feld):
            """Ändert das Feld der Geräte-Datei 40-mal hintereinander."""
            for i in range(40):
                sicherung.geraet_aendern(self.ordner, **{feld: i})
        faeden = [threading.Thread(target=viele, args=(f,)) for f in ("behalten", "geprueft", "inhalt")]
        [f.start() for f in faeden]
        [f.join() for f in faeden]
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual((g["behalten"], g["geprueft"], g["inhalt"]), (39, 39, 39))
        self.assertTrue(g["schluessel"])

    def test_ordner_ziel_laesst_keinen_rest_liegen(self):
        ordner = os.path.join(self.ordner, "wolke")
        ziel = sicherung.OrdnerZiel(ordner)
        name = "zeiterfassung-2033-05-02_080000-abcdef.zsich"
        os.makedirs(os.path.join(ordner, name))                             # Umbenennen auf einen Ordner schlägt fehl (steht für „Speicher voll“)
        with self.assertRaises(OSError):
            ziel.ablegen(name, b"x")
        self.assertEqual(os.listdir(ordner), [name])

    def test_wiederherstellen_prueft_die_tage(self):
        """Eine Sicherung mit unmöglichen Tagen (über 24 Stunden, keine ganzen Minuten, unbekannte Art …) wird abgelehnt; genau 24 Stunden gehen."""
        gut = os.path.join(self.ordner, "gut.db")
        open(gut, "wb").write(self.db.sicherung_bytes())
        erster = "WHERE datum=(SELECT MIN(datum) FROM tag)"
        for sql in (f"UPDATE tag SET ho=1000, dst=441 {erster}", f"UPDATE tag SET ho=-5 {erster}", f"UPDATE tag SET ho='viel' {erster}", f"UPDATE tag SET dst=1.5 {erster}",
                    f"UPDATE tag SET art='unbekannt' {erster}", f"UPDATE tag SET konto='x' {erster}", f"UPDATE tag SET konto=1969 {erster}", f"UPDATE tag SET freigabe=2 {erster}",
                    f"UPDATE tag SET attest='irgendwann' {erster}", f"UPDATE tag SET notiz=x'00ff' {erster}"):
            boese = os.path.join(self.ordner, "boese3.db")
            open(boese, "wb").write(open(gut, "rb").read())
            con = sqlite3.connect(boese)
            con.execute(sql)
            con.commit()
            con.close()
            with self.assertRaises(ValueError, msg=sql) as e:
                self.db.wiederherstellen(boese, os.path.join(self.ordner, "sicherung"))
            self.assertIn("ungültigen Tag", str(e.exception), sql)
        self.assertEqual(pruefdaten.abweichungen(self.db), [])                # nach den abgelehnten Versuchen ist nichts verändert
        con = sqlite3.connect(gut)
        con.execute(f"UPDATE tag SET ho=1000, dst=440, art='' {erster}")       # genau 24 Stunden bleiben erlaubt
        con.commit()
        con.close()
        self.db.wiederherstellen(gut, os.path.join(self.ordner, "sicherung"))

    def test_wiederherstellen_nur_mit_datum_in_der_schreibweise_der_app(self):
        """SecOps 18.11.2026: Python liest auch 20240102 oder 9999-12-31. Solche Tage standen nach dem Wiederherstellen doppelt in der Liste,
        ließen sich nicht löschen und machten die Sync-Datei dieses Geräts für alle anderen ungültig."""
        gut = os.path.join(self.ordner, "gut.db")
        open(gut, "wb").write(self.db.sicherung_bytes())
        erster = "WHERE datum=(SELECT MIN(datum) FROM tag)"
        for sql in (f"UPDATE tag SET datum='20240102' {erster}", f"UPDATE tag SET datum='9999-12-31' {erster}", f"UPDATE tag SET datum='2024-W01-1' {erster}",
                    f"UPDATE tag SET art='krank_attest', attest='20240102' {erster}"):
            boese = os.path.join(self.ordner, "boese_datum.db")
            open(boese, "wb").write(open(gut, "rb").read())
            con = sqlite3.connect(boese)
            con.execute(sql)
            con.commit()
            con.close()
            with self.assertRaises(ValueError, msg=sql):
                self.db.wiederherstellen(boese, os.path.join(self.ordner, "sicherung"))
        self.assertEqual(pruefdaten.abweichungen(self.db), [])

    def test_wiederherstellen_prueft_das_aenderungsprotokoll_wie_der_sync(self):
        """SecOps 18.11.2026: Ein Protokoll mit fremder Gerätekennung oder riesigem Zähler legte nach dem Wiederherstellen die Synchronisierung still."""
        gut = os.path.join(self.ordner, "gut.db")
        open(gut, "wb").write(self.db.sicherung_bytes())
        for schluessel, fassung in (("2024-01-02", '{"GERÄT X": 1}'), ("2024-01-02", '{"abc": 10000000000}'), ("20240102", '{"abc": 1}'),
                                    ("2024-01-02", "{" + ",".join(f'"g{i}": 1' for i in range(65)) + "}")):
            boese = os.path.join(self.ordner, "boese_stand.db")
            open(boese, "wb").write(open(gut, "rb").read())
            con = sqlite3.connect(boese)
            con.execute("INSERT OR REPLACE INTO stand (art, schluessel, zeit, geraet, fassung) VALUES ('tag', ?, '', '', ?)", (schluessel, fassung))
            con.commit()
            con.close()
            with self.assertRaises(ValueError, msg=fassung):
                self.db.wiederherstellen(boese, os.path.join(self.ordner, "sicherung"))

    def test_zu_lange_notiz_wird_beim_wiederherstellen_gekuerzt(self):
        """Eine Notiz über 300 Zeichen (alte Sicherung, Import) wird gekürzt statt abgelehnt; die Synchronisierung nimmt sie dann an."""
        gut = os.path.join(self.ordner, "gut.db")
        open(gut, "wb").write(self.db.sicherung_bytes())
        con = sqlite3.connect(gut)
        con.execute("UPDATE tag SET notiz=? WHERE datum=(SELECT MIN(datum) FROM tag)", ("x" * 400,))
        con.commit()
        con.close()
        self.db.wiederherstellen(gut, os.path.join(self.ordner, "sicherung"))
        self.assertEqual(max(len(t.notiz) for j in range(2020, 2031) for t in self.db.tage(j)), regeln.NOTIZ_MAX)
        sync.paket_lesen(sync.paket(self.db))                          # die Datei dieses Geräts bleibt für die anderen lesbar

    def test_alte_sicherung_ohne_neue_spalten_bleibt_lesbar(self):
        """Eine Sicherung aus der Zeit vor Konto, Attest und Freigabe wird weiter angenommen."""
        alt = os.path.join(self.ordner, "alt.db")
        con = sqlite3.connect(alt)
        con.executescript("CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '');"
                          "CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL); INSERT INTO tag VALUES ('2024-03-04', 480, 60, '', 'alt');")
        con.commit()
        con.close()
        self.assertEqual(self.db.wiederherstellen(alt, os.path.join(self.ordner, "sicherung"))["tage"], 1)

    def test_wiederherstellen_prueft_jahre_konten_abschnitte_einstellungen(self):
        """Eine Sicherung mit unlesbaren Urlaubsjahren, Konten, Abschnitten oder Startständen wird abgelehnt (sonst rechnet die App danach nicht mehr)."""
        gut = os.path.join(self.ordner, "gut.db")
        open(gut, "wb").write(self.db.sicherung_bytes())
        jahr, konto = "INSERT OR REPLACE INTO jahr (jahr,anspruch,eigene_frei,uebertrag) VALUES", "INSERT OR REPLACE INTO konto (herkunft,tage) VALUES"
        abschnitt, meta = "INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage) VALUES", "INSERT OR REPLACE INTO meta (k,v) VALUES"
        faelle = {"ungültiges Urlaubsjahr": (f"{jahr} (2030,'viel','[]',NULL)", f"{jahr} (2030,30,'kein json',NULL)", f"{jahr} (2030,30,'[\"irgendwann\"]',NULL)",
                                              f"{jahr} (2030,30,'{{}}',NULL)", f"{jahr} (1800,30,'[]',NULL)", f"{jahr} (2030,500,'[]',NULL)", f"{jahr} (2030,30,'[]','x')",
                                              f"{jahr} (2030,-1,'[]',NULL)"),
                  "ungültiges Urlaubskonto": (f"{konto} (2030,'x')", f"{konto} (1800,3)", f"{konto} (2030,-1)", f"{konto} (2030,9e999)"),
                  "ungültigen Abschnitt": (f"{abschnitt} ('irgendwann','2030-12-31',40,'normal','Mo')", f"{abschnitt} ('2030-12-31','2030-01-01',40,'normal','Mo')",
                                           f"{abschnitt} ('2030-01-01','2030-12-31','x','normal','Mo')", f"{abschnitt} ('2030-01-01','2030-12-31',100,'normal','Mo')",
                                           f"{abschnitt} ('2030-01-01','2030-12-31',40,'fremd','Mo')", f"{abschnitt} ('2030-01-01','2030-12-31',40,'normal','Mo,Xx')",
                                           f"{abschnitt} ('2030-01-01','2030-12-31',40,'normal',7)", f"{abschnitt} ('1800-01-01','2030-12-31',40,'normal','Mo')"),
                  "ungültige Einstellung": (f"{meta} ('gleitzeit_start_min','viel')", f"{meta} ('freizeit_start_min','1.5')", f"{meta} ('gleitzeit_start_min',x'00ff')",
                                            f"{meta} ('irgendwas',x'00ff')")}
        for meldung, liste in faelle.items():
            for sql in liste:
                boese = os.path.join(self.ordner, "boese4.db")
                open(boese, "wb").write(open(gut, "rb").read())
                con = sqlite3.connect(boese)
                con.execute(sql)
                con.commit()
                con.close()
                with self.assertRaises(ValueError, msg=sql) as e:
                    self.db.wiederherstellen(boese, os.path.join(self.ordner, "sicherung"))
                self.assertIn(meldung, str(e.exception), sql)
        self.assertEqual(pruefdaten.abweichungen(self.db), [])                # nach den abgelehnten Versuchen ist nichts verändert
        con = sqlite3.connect(gut)                                            # Grenzwerte und Unbekanntes, das die App verträgt, bleiben erlaubt
        for sql in (f"{jahr} (2200,366,'[\"2200-12-31\"]',-366)", f"{konto} (1970,366)", f"{abschnitt} ('1970-01-01','1970-01-01',0,'elternzeit','')",
                    f"{meta} ('freizeit_start_min','-90')", f"{meta} ('konfig','kein json')", f"{meta} ('buero_pro_woche','oft')", f"{meta} ('buero_pro_woche_monat','oft')", f"{meta} ('unbekannt','x')"):
            con.execute(sql)
        con.commit()
        con.close()
        self.db.wiederherstellen(gut, os.path.join(self.ordner, "sicherung"))

    def test_wiederherstellen_prueft_das_protokoll(self):
        """Eine Sicherung mit unlesbarem Änderungsprotokoll wird abgelehnt; offene Konflikte aus der Sicherung werden nicht übernommen."""
        self.db.konflikte_aendern({("tag", "2024-03-04"): {"wert": {"ho": 1, "boese": True}, "zeit": "", "geraet": "", "fassung": {"x": 1}}})
        gut = os.path.join(self.ordner, "gut.db")
        open(gut, "wb").write(self.db.sicherung_bytes())
        for sql in ("UPDATE stand SET fassung='kein json' WHERE rowid=(SELECT MIN(rowid) FROM stand)", "UPDATE stand SET fassung='[1]' WHERE rowid=(SELECT MIN(rowid) FROM stand)",
                    "UPDATE stand SET fassung='{\"a\": \"viel\"}' WHERE rowid=(SELECT MIN(rowid) FROM stand)", "INSERT INTO stand VALUES ('sqlite_master','x','','','{}',0)"):
            boese = os.path.join(self.ordner, "boese2.db")
            open(boese, "wb").write(open(gut, "rb").read())
            con = sqlite3.connect(boese)
            con.execute(sql)
            con.commit()
            con.close()
            with self.assertRaises(ValueError, msg=sql):
                self.db.wiederherstellen(boese, os.path.join(self.ordner, "sicherung"))
        self.assertEqual(len(self.db.konflikte()), 1)                        # nach den abgelehnten Versuchen ist nichts verändert
        self.db.wiederherstellen(gut, os.path.join(self.ordner, "sicherung"))
        self.assertEqual(self.db.konflikte(), {})
        self.assertEqual(pruefdaten.abweichungen(self.db), [])
        self.db.tag_setzen(date(2024, 3, 4), 480, 0, "", "geht weiter")

    def test_einstellungen(self):
        g = sicherung.einstellungen_setzen(self.ordner, auto=True, rhythmus="woechentlich", behalten=14)
        self.assertEqual((g["auto"], g["rhythmus"], g["behalten"]), (True, "woechentlich", 14))
        for falsch in ({"auto": "ja"}, {"rhythmus": "stuendlich"}, {"behalten": 0}, {"behalten": 31}, {"behalten": True}, {"behalten": "7"}):
            with self.assertRaises(sicherung.SicherungFehler):
                sicherung.einstellungen_setzen(self.ordner, **falsch)
        s = sicherung.stand(self.ordner, self.ziel)
        self.assertEqual((s["auto"], s["rhythmus"], s["behalten"], s["passwort"]), (True, "woechentlich", 14, True))

    def test_automatik_taeglich_woechentlich_bei_aenderung(self):
        t0 = datetime(2033, 5, 2, 9, 0, 0)
        schritt = lambda jetzt, gesehen: sicherung.automatik_schritt(self.db, self.ordner, self.ziel, jetzt, gesehen)
        gesehen, r = schritt(t0, -1)
        self.assertIsNone(r)                                                # aus: nichts
        sicherung.einstellungen_setzen(self.ordner, auto=True, rhythmus="taeglich")
        gesehen, r = schritt(t0, gesehen)
        self.assertTrue(r["ok"] and r["neu"])
        self.assertIsNone(schritt(t0 + timedelta(hours=5), gesehen)[1])     # am selben Tag nicht noch einmal
        gesehen, r = schritt(t0 + timedelta(days=1), gesehen)
        self.assertFalse(r["neu"])                                          # nächster Tag, aber nichts geändert: keine neue Datei
        self.assertEqual(len(self.ziel.dateien), 1)
        self.db.tag_setzen(date(2033, 5, 3), 480, 0, "", "")
        gesehen, r = schritt(t0 + timedelta(days=2), gesehen)
        self.assertTrue(r["neu"])
        self.assertEqual(len(self.ziel.dateien), 2)
        sicherung.einstellungen_setzen(self.ordner, rhythmus="woechentlich")
        self.db.tag_setzen(date(2033, 5, 4), 480, 0, "", "")
        self.assertIsNone(schritt(t0 + timedelta(days=8), gesehen)[1])
        gesehen, r = schritt(t0 + timedelta(days=9), gesehen)
        self.assertTrue(r["neu"])
        sicherung.einstellungen_setzen(self.ordner, rhythmus="aenderung")
        self.assertIsNone(schritt(t0 + timedelta(days=9, minutes=1), gesehen)[1])
        self.db.tag_setzen(date(2033, 5, 5), 480, 0, "", "")
        gesehen, r = schritt(t0 + timedelta(days=9, minutes=2), gesehen)
        self.assertTrue(r["neu"])
        self.assertEqual(len(self.ziel.dateien), 4)

    def test_automatik_versucht_es_nach_einem_fehler_wieder(self):
        sicherung.einstellungen_setzen(self.ordner, auto=True)
        t0 = datetime(2033, 5, 2, 9, 0, 0)
        self.ziel.stoerung = "weg"
        gesehen, r = sicherung.automatik_schritt(self.db, self.ordner, self.ziel, t0, -1)
        self.assertEqual(r, {"ok": False, "fehler": sicherung.ZIEL_WEG})
        self.ziel.stoerung = None
        self.assertIsNone(sicherung.automatik_schritt(self.db, self.ordner, self.ziel, t0 + timedelta(minutes=5), gesehen)[1])
        gesehen, r = sicherung.automatik_schritt(self.db, self.ordner, self.ziel, t0 + timedelta(minutes=16), gesehen)
        self.assertTrue(r["ok"])

    def test_ordner_ziel(self):
        ordner = os.path.join(self.ordner, "wolke", "Zeiterfassung")
        ziel = sicherung.OrdnerZiel(ordner, "drive")
        r = sicherung.sichern(self.db, self.ordner, ziel, datetime(2033, 5, 2, 8, 0, 0))
        self.assertEqual(os.listdir(ordner), [r["datei"]])                  # keine „.teil“-Datei bleibt liegen
        self.assertEqual(sicherung.stand(self.ordner, ziel)["ziel"], {"eingerichtet": True, "art": "drive", "erreichbar": True})
        for boese in ("../zeiterfassung.db", "..\\geraet.json", "/etc/passwd", "zeiterfassung-2033-05-02_080000-abcdef.zsich/../x", ""):
            with self.assertRaises(sicherung.SicherungFehler):
                ziel.lesen(boese)
        with self.assertRaises(sicherung.SicherungFehler):
            ziel.lesen("zeiterfassung-2033-05-02_080000-abcdef.zsich")      # gültiger Name, aber nicht vorhanden
        riesig = "abgleich-00000000000000ff.zsich"                          # Prüfung 17.11.2026: wer in den geteilten Ordner schreibt, darf den Speicher nicht füllen
        with open(os.path.join(ordner, riesig), "wb") as f:
            f.truncate(sicherung.MAX_DATEI + 1)
        with self.assertRaises(sicherung.SicherungFehler):
            ziel.lesen(riesig)
        os.remove(os.path.join(ordner, riesig))
        genau = "abgleich-00000000000000fe.zsich"                           # die Grenze selbst ist noch erlaubt
        with open(os.path.join(ordner, genau), "wb") as f:
            f.truncate(sicherung.MAX_DATEI)
        self.assertEqual(len(ziel.lesen(genau)), sicherung.MAX_DATEI)
        os.remove(os.path.join(ordner, genau))
        sicherung.wiederherstellen(self.db, self.ordner, ziel.lesen(r["datei"]))
        os.environ["HO_SICHERUNG_ZIEL"], os.environ["HO_SICHERUNG_ART"] = ordner, "Drive"
        try:
            z = sicherung.ziel_aus_umgebung()
            self.assertEqual((z.art, z.namen()), ("drive", [r["datei"]]))
            os.environ["HO_SICHERUNG_ART"] = "icloud"                       # Art der entfernten iOS-Hülle: gilt als Ordner auf dem Gerät
            self.assertEqual(sicherung.ziel_aus_umgebung().art, "lokal")
        finally:
            del os.environ["HO_SICHERUNG_ZIEL"], os.environ["HO_SICHERUNG_ART"]
        self.assertIsNone(sicherung.ziel_aus_umgebung())


class KopieSchliesstBeideVerbindungen(unittest.TestCase):
    """Debugging 20.12.2026: Scheitert das Öffnen der Zieldatei, blieb die Verbindung zur Datenbank offen (Db._kopieren)."""

    def test_zieldatei_nicht_zu_oeffnen_schliesst_die_quelle(self):
        """Der zweite connect-Aufruf wirft: Die Verbindung des ersten ist danach geschlossen und der Fehler geht weiter."""
        ordner = tempfile.mkdtemp()
        db = Db(os.path.join(ordner, "z.db"))
        echt, offen = sqlite3.connect, []

        def connect(pfad, *a, **k):
            """Der erste Aufruf öffnet wirklich, der zweite scheitert wie bei einem nicht beschreibbaren Ziel."""
            if offen:
                raise sqlite3.OperationalError("unable to open database file")
            offen.append(echt(pfad))
            return offen[0]
        with unittest.mock.patch("sqlite3.connect", connect), self.assertRaises(sqlite3.OperationalError):
            db._kopieren(db.pfad, os.path.join(ordner, "ziel.db"))
        with self.assertRaises(sqlite3.ProgrammingError):          # geschlossen
            offen[0].execute("SELECT 1")


class LangsamPruefen(sqlite3.Connection):
    """Verbindung, die nach dem Lesen der Spalten kurz wartet: weitet das Zeitfenster zwischen Prüfen und Umstellen, damit der Test den Fehler sicher trifft."""
    def execute(self, sql, *werte):
        """Führt SQL aus wie echt, liest PRAGMA table_info aber langsam, damit ein paralleler Zugriff dazwischen kommt."""
        if not sql.startswith("PRAGMA table_info"):
            return super().execute(sql, *werte)
        zeilen = super().execute(sql, *werte).fetchall()
        time.sleep(0.002)
        return zeilen


class GleichzeitigAnlegen(unittest.TestCase):
    """Fund der Design-Prüfung vom 19.11.2026: Zwei Db-Objekte für dieselbe frische Datei stellten das Schema gleichzeitig um,
    das zweite scheiterte mit „duplicate column name“ (Antwort 503). Ein Prozess darf beliebig viele Db gleichzeitig anlegen."""
    THREADS, RUNDEN = 12, 8

    def test_viele_db_auf_derselben_frischen_datei(self):
        """THREADS Db gleichzeitig auf derselben frischen Datei, RUNDEN Mal: kein Fehler, Schema vollständig."""
        from daten import db as dbm
        import functools
        import unittest.mock
        verbinden = functools.partial(sqlite3.connect, factory=LangsamPruefen)
        with unittest.mock.patch.object(dbm.sqlite3, "connect", verbinden):
            self._runden(dbm)

    def _runden(self, dbm):
        """Je Runde eine neue Datei, alle Threads starten zugleich (Barrier)."""
        for _ in range(self.RUNDEN):
            pfad = os.path.join(tempfile.mkdtemp(), "zeiterfassung.db")
            start, fehler = threading.Barrier(self.THREADS), []

            def anlegen():
                """Ein Db auf der gemeinsamen Datei anlegen; merkt sich jeden Fehler."""
                start.wait()
                try:
                    Db(pfad)
                except Exception as e:                                 # jeder Fehler zählt, nicht nur der gemeldete
                    fehler.append(e)
            laeufe = [threading.Thread(target=anlegen) for _ in range(self.THREADS)]
            for t in laeufe:
                t.start()
            for t in laeufe:
                t.join()
            self.assertEqual(fehler, [])
            with sqlite3.connect(pfad) as con:
                spalten = {r[1] for r in con.execute("PRAGMA table_info(tag)")}
                self.assertIn("uebertrag", {r[1] for r in con.execute("PRAGMA table_info(jahr)")})
            con.close()
            self.assertEqual(spalten, {"datum", *dbm.TAG_FELDER})


class Schnittstelle(unittest.TestCase):
    """Prüft die HTTP-Schnittstelle der Sicherung am Handy: Ablauf, fehlendes Ziel, Demo, fremde Seite und Hilfe."""
    @classmethod
    def setUpClass(cls):
        """Senkt die Schlüssel-Runden und startet einen Server mit Prüfdatensatz und einem Ziel im Speicher."""
        cls.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        pruefdaten.befuellen(cls.db)
        cls.ziel = TestZiel("drive")
        cls.httpd.RequestHandlerClass.handy_ziel = cls.ziel
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stellt die Schlüssel-Runden wieder her, hält den Server an und schließt ihn."""
        sicherung.RUNDEN = cls.runden
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        """Stellt die Fassung „android“ ein."""
        os.environ["HO_PLATTFORM"] = "android"

    def tearDown(self):
        """Entfernt die Fassung aus der Umgebung."""
        os.environ.pop("HO_PLATTFORM", None)

    def js(self, methode, pfad, daten=None, kopf=None):
        """Schickt Daten als JSON, wahlweise mit Zusatz-Kopfzeilen, und liefert Status und die gelesene JSON-Antwort."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten, kopf=kopf, timeout=20)

    def test_1_auf_dem_server_gibt_es_die_adressen_nicht(self):
        os.environ["HO_PLATTFORM"] = "server"
        for m, p in (("GET", "/api/handysicherung"), ("PUT", "/api/handysicherung"), ("POST", "/api/handysicherung/passwort"), ("POST", "/api/handysicherung/jetzt"),
                     ("POST", "/api/handysicherung/wiederherstellen")):
            self.assertEqual(self.js(m, p, None if m == "GET" else {"passwort": PASSWORT})[0], 404, p)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["schluessel"], "")

    def test_2_ablauf(self):
        s, d = self.js("GET", "/api/handysicherung")
        self.assertEqual(s, 200)
        self.assertEqual((d["plattform"], d["ziel"], d["passwort"], d["auto"], d["sicherungen"]),
                         ("android", {"eingerichtet": True, "art": "drive", "erreichbar": True}, False, False, []))
        s, d = self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertEqual((s, d["fehler"]), (400, sicherung.KEIN_PASSWORT))
        self.assertEqual(self.js("POST", "/api/handysicherung/passwort", {"passwort": "kurz"})[0], 400)
        s, d = self.js("POST", "/api/handysicherung/passwort", {"passwort": PASSWORT})
        self.assertEqual((s, d["passwort"]), (200, True))
        s, d = self.js("PUT", "/api/handysicherung", {"auto": True, "rhythmus": "aenderung", "behalten": 5})
        self.assertEqual((s, d["auto"], d["rhythmus"], d["behalten"]), (200, True, "aenderung", 5))
        self.assertEqual(self.js("PUT", "/api/handysicherung", {"rhythmus": "nie"})[0], 400)
        s, d = self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertEqual((s, d["letzte"]["ok"], len(d["sicherungen"])), (200, True, 1))
        name = d["sicherungen"][0]["name"]
        antwort = json.dumps(d)
        for geheim in (PASSWORT, self.ordner, "schluessel", "salz"):
            self.assertNotIn(geheim, antwort)
        anzahl = len(self.db.tage_alle())
        self.js("PUT", "/api/tag", {"datum": "2024-03-04", "art": "urlaub"})
        self.assertNotEqual(pruefdaten.abweichungen(self.db), [])
        self.assertEqual(self.js("POST", "/api/handysicherung/wiederherstellen", {"datei": name})[0], 400)       # ohne Bestätigung
        self.assertEqual(self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "datei": "../geraet.json"})[0], 400)
        s, d = self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "datei": name, "passwort": "Falsch-geraten-1"})
        self.assertEqual((s, d["fehler"]), (400, sicherung.FALSCHES_PASSWORT))
        self.assertNotEqual(pruefdaten.abweichungen(self.db), [])
        s, d = self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "datei": name})
        self.assertEqual((s, d["tage"]), (200, anzahl))
        self.assertEqual(pruefdaten.abweichungen(self.db), [])
        self.assertEqual(self.js("GET", "/api/monat/2024/3")[0], 200)
        # Datei von einem anderen Gerät (hochgeladen): geht nur mit Passwort
        roh = base64.b64encode(self.ziel.lesen(name)).decode()
        sicherung.passwort_setzen(self.ordner, "Anderes-Geraet-9")
        s, d = self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": roh})
        self.assertEqual((s, d["fehler"]), (400, sicherung.PASSWORT_NOETIG))
        self.assertEqual(self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": roh, "passwort": PASSWORT})[0], 200)
        self.assertEqual(self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": "kein base64!"})[0], 400)
        self.assertEqual(self.js("POST", "/api/handysicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(b"Unsinn" * 30).decode(), "passwort": PASSWORT})[1]["fehler"],
                         sicherung.KEINE_SICHERUNG)

    def test_3_ziel_weg_und_demo(self):
        self.js("POST", "/api/handysicherung/passwort", {"passwort": PASSWORT})
        self.ziel.stoerung = "weg"
        try:
            s, d = self.js("POST", "/api/handysicherung/jetzt", {})
            self.assertEqual((s, d["fehler"]), (400, sicherung.ZIEL_WEG))
            s, d = self.js("GET", "/api/handysicherung")
            self.assertEqual((s, d["ziel"]["erreichbar"], d["letzte"]["ok"], d["letzte"]["fehler"]), (200, False, False, sicherung.ZIEL_WEG))
        finally:
            self.ziel.stoerung = None
        demo = {"Cookie": "ho_demo=1"}
        for m, p in (("PUT", "/api/handysicherung"), ("POST", "/api/handysicherung/passwort"), ("POST", "/api/handysicherung/jetzt"), ("POST", "/api/handysicherung/wiederherstellen")):
            self.assertEqual(self.js(m, p, {"passwort": PASSWORT, "bestaetigt": True}, demo)[0], 400, p)

    def test_4_fremde_seite_abgelehnt(self):
        s, _ = self.js("POST", "/api/handysicherung/jetzt", {}, {"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(s, 403)

    def test_5_oberflaeche_und_hilfe(self):
        text = webtext.lesen("app.js")
        self.assertIn('const ZSICH_FASSUNGEN = ["android", "browser"];', text)   # nur in der Handy-Fassung
        self.assertIn('if (ZSICH_FASSUNGEN.includes(i.plattform)) await handySicherung();', text)
        for stueck in ("Jetzt sichern", "Aus Sicherung wiederherstellen", "Ohne dieses Passwort ist die Sicherung nicht lesbar", 'handy_sicherung: () => ["android", "browser"].includes(PLATTFORM)'):
            self.assertIn(stueck, text)


if __name__ == "__main__":
    unittest.main()


class ProtokollWieImSync(unittest.TestCase):
    """Review 18.11.2026: Zeit und Schlüssel des Änderungsprotokolls prüft das Wiederherstellen wie die Synchronisierung."""
    def test_stand_gueltig(self):
        from daten import db as dbm
        f = '{"0123456789abcdef": 1}'
        self.assertTrue(dbm._stand_gueltig("tag", "2031-05-06", "", f, "2031-05-06T10:00:00"))
        self.assertTrue(dbm._stand_gueltig("jahr", "2031", "", f, ""))
        self.assertTrue(dbm._stand_gueltig("meta", "konfig", "", f, ""))
        self.assertTrue(dbm._stand_gueltig("abschnitte", "alle", "", f, ""))
        self.assertFalse(dbm._stand_gueltig("tag", "2031-05-06", "", f, "gestern"))
        self.assertFalse(dbm._stand_gueltig("tag", "2031-05-06", "", f, "2031-05-06T10:00:00" + "0" * 30))
        self.assertFalse(dbm._stand_gueltig("jahr", "02031", "", f, ""))
        self.assertFalse(dbm._stand_gueltig("jahr", 2031, "", f, ""))
        self.assertFalse(dbm._stand_gueltig("meta", "passwort", "", f, ""))
        self.assertFalse(dbm._stand_gueltig("abschnitte", "1", "", f, ""))

    def test_einzelne_surrogate_sind_steuerzeichen(self):
        from kern import regeln
        self.assertEqual(regeln.notiz_bereinigen("a\ud800b\udfffc"), "a b c")
