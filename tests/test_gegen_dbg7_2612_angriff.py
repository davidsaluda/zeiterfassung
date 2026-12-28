# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 7 (26.12.2026, Störungen und Sicherheit): beschädigte und manipulierte Dateien mit festem Startwert (je mindestens
500 Varianten), verdrehte Anfragen an die schreibenden Routen, unsinnige Sync-Stände, Fehler der Ablage und Stichproben der Schutzregeln.
Nur Wegwerf-Ordner und erfundene Daten, nie die echte Datenbank, keine Verbindung nach außen."""
import contextlib
import errno
import http.client
import json
import os
import random
import shutil
import sqlite3
import struct
import tempfile
import time
import unittest
import zlib
from datetime import date, datetime
from unittest import mock

from daten import aes
from daten import db as dbmod
from daten import konfig, sicherung, sync
from tests import testhilfen, vorlage
from tests.testhilfen import mutieren, pruefsumme
from tests.speicherziel import TestZiel
from tests.vorlage import frisch

STARTWERT = 20261226                                       # fester Startwert: jeder Lauf probiert dieselben Varianten
VARIANTEN = 500                                            # Mindestzahl je Dateiart
MO = date(2041, 5, 6)
DI = date(2041, 5, 7)
WORT = "Angriff-Test-2612"
GRENZE_SEKUNDEN = 120                                      # eine Beschädigung darf nie ewig dauern (Dekompressionsbombe, Verschachtelung)
INTERN = ("Traceback", "sqlite3.", "File \"", "OperationalError", "DatabaseError", "Temp\\", "/tmp/")
VERDREHTE_WERTE = (None, True, False, 0, -1, 1.5, 10 ** 30, -10 ** 30, float("nan"), float("inf"), "", " ", "x", "x" * 5000, "\x00", "a\x00b",
                   "ä\u202e\ud7ff\U0001f600", [], {}, [1, 2], {"a": 1}, "2041-05-06", "1969-12-31", "2201-01-01", "2041-13-40", "8:00",
                   "=cmd|' /C calc'!A0", "'; DROP TABLE tag; --", "-1:00", "99999:00")


def ohne_interna(test: unittest.TestCase, text: str):
    """Eine Meldung nennt keinen Pfad (auch nicht den Wegwerf-Ordner des Tests), keine Ausnahme-Namen und keine Spur."""
    for teil in INTERN + tuple(filter(None, (getattr(test, "t", ""),))):
        test.assertNotIn(teil, text)


class Grundlage(unittest.TestCase):
    """Wegwerf-Ordner, eine Datenbank mit zwei erfundenen Tagen und ein fester Zufallsgeber."""

    def setUp(self):
        """Senkt die Schlüsselrunden (nur Tempo) und legt Ordner und Datenbank an."""
        self.runden = sicherung.RUNDEN
        self.addCleanup(setattr, sicherung, "RUNDEN", self.runden)
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.addCleanup(konfig.zuruecksetzen)
        self.ordner = os.path.join(self.t, "daten")
        os.makedirs(self.ordner)
        self.db = frisch(os.path.join(self.ordner, "zeiterfassung.db"), sicherung.geraet_lesen(self.ordner)["geraet"])
        sicherung.passwort_setzen(self.ordner, WORT)
        self.db.tag_setzen(MO, 480, 0, "", "erfunden")
        self.db.tag_setzen(DI, 0, 300, "", "auch erfunden")
        self.rng = random.Random(STARTWERT)


class SicherungDatei(Grundlage):
    """Beschädigte .db-Sicherungen: nur Meldung ohne Interna, Bestand danach gleich, schnell."""

    abgelehnt = 0                                           # Zahl der abgelehnten Varianten: ein Test, der nie ablehnt, prüft nichts

    def pruefen(self, quelle: str, gut: str):
        """Eine Variante einspielen: Meldung (Bestand gleich) oder Erfolg (danach benutzbar); sonst nichts."""
        vorher, ordner = pruefsumme(self.db), os.path.join(self.t, "sich")
        start = time.monotonic()
        try:
            self.db.wiederherstellen(quelle, ordner)
        except konfig.Meldung as e:
            self.abgelehnt += 1
            ohne_interna(self, str(e))
            self.assertEqual(pruefsumme(self.db), vorher)
        else:
            self.db.tage_alle()
            self.db.wiederherstellen(gut, ordner)               # zurück auf den guten Stand für die nächste Variante
        self.assertLess(time.monotonic() - start, GRENZE_SEKUNDEN)

    def test_bytes_beschaedigt(self):
        """500 Byte-Beschädigungen einer echten Sicherung."""
        gut = os.path.join(self.t, "gut.db")
        with open(gut, "wb") as f:
            f.write(self.db.sicherung_bytes())
        quelle = os.path.join(self.t, "q.db")
        with open(gut, "rb") as f:
            roh = f.read()
        for i in range(VARIANTEN):
            with self.subTest(i=i):
                with open(quelle, "wb") as f:
                    f.write(mutieren(self.rng, roh))
                self.pruefen(quelle, gut)
        self.assertGreater(self.abgelehnt, VARIANTEN // 4)

    def test_zellen_verdreht(self):
        """500 gültige SQLite-Dateien, deren Zellen verdrehte Typen und Werte tragen (Text statt Zahl, riesige Zahlen, BLOB, NULL, lange Texte)."""
        gut = os.path.join(self.t, "gut.db")
        with open(gut, "wb") as f:
            f.write(self.db.sicherung_bytes())
        quelle = os.path.join(self.t, "q.db")
        werte = (None, "x", "", 10 ** 30, -1, 2 ** 63, 1e308, b"\x00\xff", "x" * 100000, "2041-99-99", "\x00", "[1,2", "{}", "null")
        with contextlib.closing(sqlite3.connect(gut)) as c:
            ziele = [(n, s) for (n,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
                     for s in [r[1] for r in c.execute(f'PRAGMA table_info("{n}")')]]
        for i in range(VARIANTEN):
            with self.subTest(i=i):
                shutil.copyfile(gut, quelle)
                with contextlib.closing(sqlite3.connect(quelle)) as c:
                    for _ in range(self.rng.randint(1, 3)):
                        tabelle, spalte = self.rng.choice(ziele)
                        with contextlib.suppress(sqlite3.Error, OverflowError):    # eine eigene Regel der Tabelle darf das Verdrehen schon verhindern
                            c.execute(f'UPDATE "{tabelle}" SET "{spalte}" = ?', (self.rng.choice(werte),))
                    c.commit()
                self.pruefen(quelle, gut)
                self.assertTrue(self.db.tage_alle() is not None and self.db.saetze() is not None)
        self.assertGreater(self.abgelehnt, 0)

    def test_fremde_und_leere_dateien(self):
        """Keine Datei, Müll, fremde SQLite-Datei, große Nullfläche: Meldung, Bestand gleich."""
        quelle, vorher = os.path.join(self.t, "q.db"), pruefsumme(self.db)
        fremd = sqlite3.connect(quelle)
        fremd.execute("CREATE TABLE x (a)")
        fremd.commit()
        fremd.close()
        with open(quelle, "rb") as f:
            fremd_roh = f.read()
        for roh in (b"", b"SQLite format 3\x00" + b"\x00" * 100, b"\x00" * (4 * 1024 * 1024), fremd_roh, self.rng.randbytes(5000)):
            with self.subTest(laenge=len(roh)):
                with open(quelle, "wb") as f:
                    f.write(roh)
                with self.assertRaises(konfig.Meldung) as r:
                    self.db.wiederherstellen(quelle, os.path.join(self.t, "sich"))
                ohne_interna(self, str(r.exception))
                self.assertEqual(pruefsumme(self.db), vorher)


class SicherungVerschluesselt(Grundlage):
    """Beschädigte und gültig verpackte, aber bösartige .zsich-Dateien."""

    def schluessel(self) -> tuple:
        """(Schlüssel, Salz, Runden, Gerät) dieses Geräts."""
        g = sicherung.geraet_lesen(self.ordner)
        return bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"], g["geraet"]

    def verpackt(self, nutz: bytes, art: str = "sqlite") -> bytes:
        """Mit dem Schlüssel dieses Geräts verpackt: so gut wie ein Angreifer, der das Passwort kennt."""
        s, salz, runden, geraet = self.schluessel()
        return sicherung.packen(nutz, art, s, salz, runden, geraet)

    def einspielen(self, roh: bytes):
        """Wiederherstellen mit Passwort: Meldung ohne Interna und Bestand gleich, oder Erfolg."""
        vorher, start = pruefsumme(self.db), time.monotonic()
        try:
            sicherung.wiederherstellen(self.db, self.ordner, roh, WORT)
        except konfig.Meldung as e:
            ohne_interna(self, str(e))
            self.assertEqual(pruefsumme(self.db), vorher)
        else:
            self.db.tage_alle()
        self.assertLess(time.monotonic() - start, GRENZE_SEKUNDEN)
        try:
            sicherung.vorpruefen(self.ordner, roh, WORT)
        except konfig.Meldung as e:
            ohne_interna(self, str(e))

    def test_bytes_beschaedigt(self):
        """500 Beschädigungen einer echten verschlüsselten Sicherung: jede wird abgelehnt (die Prüfsumme der Verschlüsselung), der Bestand bleibt."""
        gut = self.verpackt(self.db.sicherung_bytes())
        for i in range(VARIANTEN):
            roh = mutieren(self.rng, gut)
            if roh == gut:
                continue
            with self.subTest(i=i):
                vorher = pruefsumme(self.db)
                with self.assertRaises(konfig.Meldung) as r:
                    sicherung.wiederherstellen(self.db, self.ordner, roh, WORT)
                ohne_interna(self, str(r.exception))
                self.assertEqual(pruefsumme(self.db), vorher)

    def test_gueltig_verpackter_muell(self):
        """500 mit dem richtigen Schlüssel verpackte Inhalte: Müll, beschädigte Datenbanken, Art falsch; nie ein anderer Fehler als die Meldung."""
        gut = self.db.sicherung_bytes()
        for i in range(VARIANTEN):
            nutz = mutieren(self.rng, gut) if i % 5 else self.rng.randbytes(self.rng.randint(0, 3000))
            with self.subTest(i=i):
                self.einspielen(self.verpackt(nutz, self.rng.choice(("sqlite", "sqlite", "abgleich", "", "x" * 300))))
                self.db.tag_setzen(MO, 480, 0, "", "erfunden")

    def test_dekompressionsbombe_und_verschachtelung(self):
        """Stark komprimierter Inhalt (1 GiB Nullen), tief verschachtelter Kopf, riesige Längenangabe: Meldung, kein großer Speicher, schnell."""
        s, salz, runden, geraet = self.schluessel()
        kopf = json.dumps({"art": "sqlite", "erstellt": "", "app": "", "geraet": geraet}).encode()
        tief = (b"[" * 100000) + (b"]" * 100000)
        klar_roh = (struct.pack(">I", len(kopf)) + kopf, struct.pack(">I", 2 ** 32 - 1) + kopf, struct.pack(">I", len(tief)) + tief,
                    struct.pack(">I", 0), b"", b"\x00\x00")
        gepackt = [zlib.compress(k + b"\x00" * 1000, 9) for k in klar_roh]
        bombe = zlib.compressobj(9)
        gepackt.append(b"".join(bombe.compress(b"\x00" * 1048576) for _ in range(1024)) + bombe.flush())
        for i, g in enumerate(gepackt):
            with self.subTest(i=i):
                einmal = os.urandom(16)
                kopfzeile = sicherung.KOPF.pack(sicherung.KENNUNG, sicherung.FORMAT, sicherung.ABLEITUNG_PBKDF2, runden, salz, einmal, sicherung._probe(s, salz))
                roh = kopfzeile + aes.verschluesseln(s[:aes.SCHLUESSEL], einmal[:aes.EINMAL], g, kopfzeile)
                self.einspielen(roh)

    def test_falsches_passwort_und_zu_neues_format(self):
        """Falsches Passwort, Kopf mit zu neuer Fassung, unmögliche Rundenzahl: Meldung, Bestand gleich."""
        gut = self.verpackt(self.db.sicherung_bytes())
        vorher = pruefsumme(self.db)
        zu_neu = bytearray(gut)
        zu_neu[8:10] = struct.pack(">H", 0xFFFF) if sicherung.KOPF.format.startswith(">") else b"\xff\xff"
        for roh, wort in ((gut, "falsch"), (gut, "ä" * 5000), (bytes(zu_neu), WORT), (gut[:sicherung.KOPF.size], WORT)):
            with self.subTest(laenge=len(roh), wort=wort[:3]):
                with self.assertRaises(konfig.Meldung) as r:
                    sicherung.wiederherstellen(self.db, self.ordner, roh, wort)
                ohne_interna(self, str(r.exception))
                self.assertEqual(pruefsumme(self.db), vorher)


class SyncDatei(Grundlage):
    """Sync-Dateien anderer Geräte: beschädigt, formal gültig aber unsinnig; der empfangende Stand verliert nichts."""

    def setUp(self):
        """Zweites Gerät b mit gleichem Passwort und gemeinsamem Ziel im Speicher."""
        super().setUp()
        self.ziel = TestZiel("drive")
        self.b_ordner = os.path.join(self.t, "b")
        os.makedirs(self.b_ordner)
        self.b = frisch(os.path.join(self.b_ordner, "zeiterfassung.db"), sicherung.geraet_lesen(self.b_ordner)["geraet"])
        sicherung.passwort_setzen(self.b_ordner, WORT)
        self.b.tag_setzen(DI, 0, 60, "", "von b")
        sync.synchronisieren(self.b, self.b_ordner, self.ziel, WORT)
        self.name = sicherung.sync_name(self.b.geraet)
        self.gut = self.ziel.dateien[self.name]

    def eigene_tage(self) -> list:
        """Montag mit Inhalt: der eigene Tag, der nie verloren gehen darf."""
        return [(t.datum, t.ho, t.dst, t.notiz) for t in self.db.tage_alle() if t.datum == MO]

    def lauf(self):
        """Ein Lauf von a; erlaubt sind nur die vorgesehenen Meldungen, bei einer Meldung bleibt der ganze Bestand gleich."""
        vorher = pruefsumme(self.db)
        try:
            sync.synchronisieren(self.db, self.ordner, self.ziel, WORT)
        except konfig.Meldung as e:
            ohne_interna(self, str(e))
            self.assertEqual(pruefsumme(self.db), vorher, "abgelehnt, aber verändert")

    def verpackt(self, nutz: bytes) -> bytes:
        """Mit dem Schlüssel von b verpackt (gleiches Passwort, gleiches Salz)."""
        g = sicherung.geraet_lesen(self.b_ordner)
        return sicherung.packen(nutz, "abgleich", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"], self.b.geraet)

    def test_bytes_beschaedigt(self):
        """500 Beschädigungen der Datei von b: Meldung oder Übernahme, der eigene Tag bleibt, danach klappt der Lauf mit der guten Datei."""
        vorher = self.eigene_tage()
        for i in range(VARIANTEN):
            with self.subTest(i=i):
                self.ziel.dateien[self.name] = mutieren(self.rng, self.gut)
                self.lauf()
                self.assertEqual(self.eigene_tage(), vorher)
        self.ziel.dateien[self.name] = self.gut
        self.lauf()
        self.assertIn(DI, [t.datum for t in self.db.tage_alle()])

    def test_json_verdreht(self):
        """500 formal gültig verpackte Pakete mit verdrehten Feldern, Typen, riesigen Zahlen und tiefer Verschachtelung."""
        paket = json.loads(sync.paket(self.b))
        vorher = self.eigene_tage()
        for i in range(VARIANTEN):
            p = json.loads(json.dumps(paket))
            for _ in range(self.rng.randint(1, 4)):
                satz = self.rng.choice(p["saetze"]) if isinstance(p["saetze"], list) and p["saetze"] and self.rng.random() < 0.8 else p
                if not isinstance(satz, dict):
                    continue
                schluessel = self.rng.choice(sorted(satz))
                satz[schluessel] = self.rng.choice(VERDREHTE_WERTE + ([[[]]] * 3, {"a": {"a": {"a": None}}}))
            roh = json.dumps(p, allow_nan=True).encode()
            if i % 50 == 0:
                roh = b"[" * 100000 + b"]" * 100000                 # tiefer, als der Auslegeraum der Sprache trägt
            with self.subTest(i=i):
                self.ziel.dateien[self.name] = self.verpackt(roh)
                self.lauf()
                self.assertEqual(self.eigene_tage(), vorher)

    def test_unsinnige_aber_gueltige_staende(self):
        """Formal gültige Pakete: Tag 2199, 1000 Einträge an einem Tag, Zeitstempel im Jahr 2999, unbekannte Felder, neuere Stufe.
        Der eigene Tag bleibt, der Lauf endet mit Meldung oder Erfolg, und der Stand lässt sich danach noch einmal synchronisieren (nichts unauflösbar)."""
        paket = json.loads(sync.paket(self.b))
        satz_tag = next(s for s in paket["saetze"] if s["art"] == "tag")
        faelle = {}
        ferne = json.loads(json.dumps(paket))
        ferne["saetze"].append({**satz_tag, "schluessel": "2199-12-31"})
        faelle["ferne_zukunft"] = ferne
        spaet = json.loads(json.dumps(paket))
        for s in spaet["saetze"]:
            s["zeit"] = "2999-01-01T00:00:00+00:00"
        faelle["zeitstempel_2999"] = spaet
        viele = json.loads(json.dumps(paket))
        viele["saetze"] += [{**satz_tag, "schluessel": f"2041-05-{1 + k % 28:02d}", "zeit": f"2041-06-01T10:{k % 60:02d}:00+00:00"} for k in range(1000)]
        faelle["tausend_eintraege"] = viele
        fremd = json.loads(json.dumps(paket))
        fremd["unbekannt"] = {"x": [1, 2, 3]}
        for s in fremd["saetze"]:
            s["neu"] = "feld"
        faelle["unbekannte_felder"] = fremd
        neuer = {**json.loads(json.dumps(paket)), "format": sync.FORMAT + 1}
        faelle["neuere_stufe"] = neuer
        vorher = self.eigene_tage()
        for name, p in faelle.items():
            with self.subTest(name):
                self.ziel.dateien[self.name] = self.verpackt(json.dumps(p).encode())
                self.lauf()
                self.assertEqual(self.eigene_tage(), vorher)
                self.lauf()                                        # zweiter Lauf: nichts darf hängen bleiben
                self.assertEqual(self.eigene_tage(), vorher)
        self.ziel.dateien[self.name] = self.gut                    # die gute Datei löst alles wieder auf
        self.lauf()
        self.assertEqual(self.eigene_tage(), vorher)


class RoutenVerdreht(unittest.TestCase):
    """Schreibende Routen mit verdrehten Anfragen: 4xx mit Meldung, nie 500, bei 4xx nichts geändert."""

    ROUTEN = (("PUT", "/api/tag"), ("POST", "/api/tage"), ("PUT", "/api/freizeit"), ("POST", "/api/planung/vorschau"), ("POST", "/api/planung"),
              ("POST", "/api/krank/vorschau"), ("POST", "/api/krank"), ("POST", "/api/rueckgaengig"), ("POST", "/api/rueckgaengig/ende"),
              ("POST", "/api/papierkorb/wiederherstellen"), ("POST", "/api/papierkorb/loeschen"), ("POST", "/api/pruefen/ignorieren"),
              ("POST", "/api/zutun/ausblenden"), ("PUT", "/api/urlaub"), ("POST", "/api/abschnitt"), ("PUT", "/api/konfig"), ("PUT", "/api/startwerte"),
              ("PUT", "/api/gleitzeit"), ("PUT", "/api/familientage"), ("PUT", "/api/nachweiskopf"), ("POST", "/api/profile"),
              ("POST", "/api/profile/loeschen"), ("POST", "/api/profile/schalten"), ("POST", "/api/profile/import"), ("POST", "/api/profile/wahl"),
              ("POST", "/api/stempel"), ("PUT", "/api/stempel"), ("POST", "/api/jahreswechsel"), ("PUT", "/api/handysicherung"))
    FELDER = ("datum", "von", "bis", "ho", "dst", "art", "notiz", "kommen", "gehen", "pause", "id", "jahr", "tage", "werte", "modus", "ab", "name",
              "anspruch", "wochenstunden", "wert", "minuten", "saldo", "schluessel", "ignorieren", "profil", "nr", "stunden", "freigabe", "ort")

    @classmethod
    def setUpClass(cls):
        """Dienst mit leerer Datenbank; ein erfundener Tag, damit Löschen und Rückgängig etwas finden."""
        vorlage.server_klasse_starten(cls)
        cls.db.tag_setzen(MO, 480, 0, "", "erfunden")

    @classmethod
    def tearDownClass(cls):
        """Dienst beenden und aufräumen."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.ordner, True)
        konfig.zuruecksetzen()

    def anfrage(self, methode: str, pfad: str, koerper: bytes, kopf: dict = None) -> tuple:
        """Roh gesendet (auch NaN, Nullzeichen, kaputtes JSON); Rückgabe (Status, Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=koerper, headers={**testhilfen.JSON_KOPF, **(kopf or {})})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_verdrehte_felder_nie_500_und_nie_halb(self):
        """Je schreibender Route mindestens 20 Varianten (fester Startwert): falsche Typen, fehlende und zusätzliche Felder, Grenzen, NaN, Nullzeichen."""
        rng = random.Random(STARTWERT + 1)
        stati = set()
        for methode, pfad in self.ROUTEN:
            for i in range(25):
                feld = {k: rng.choice(VERDREHTE_WERTE) for k in rng.sample(self.FELDER, rng.randint(0, 6))}
                koerper = rng.choice((feld, [feld], "x", 7, None, {"tage": [feld, feld]}, {"werte": feld}))
                roh = json.dumps(koerper, allow_nan=True, ensure_ascii=rng.random() < 0.5).encode()
                if i == 0:
                    roh = b"{\"datum\": NaN, \"ho\": Infinity"
                with self.subTest(route=pfad, i=i):
                    vorher = pruefsumme(self.db)
                    status, text = self.anfrage(methode, pfad, roh)
                    self.assertLess(status, 500, text[:200])
                    stati.add(status // 100)
                    ohne_interna(self, text)
                    if status >= 400:
                        self.assertEqual(pruefsumme(self.db), vorher, "bei Ablehnung nichts gespeichert")

        self.assertIn(4, stati)

    def test_datum_nur_1970_bis_2200(self):
        """Grenzen des Datums: 1970-01-01 und 2200-12-31 gehen, 1969-12-31 und 2201-01-01 nicht; kein 500."""
        for datum, erlaubt in (("1969-12-31", False), ("2201-01-01", False), ("0001-01-01", False), ("9999-12-31", False), ("2041-02-30", False),
                               ("1970-01-01", True), ("2200-12-31", True)):
            with self.subTest(datum):
                status, text = self.anfrage("PUT", "/api/tag", json.dumps({"datum": datum, "notiz": "grenze"}).encode())
                self.assertLess(status, 500, text)
                self.assertEqual(status < 400, erlaubt, text[:200])

    def test_geheimnisse_nie_in_antworten(self):
        """Schlüssel, Salz und Passwort dieses Geräts stehen in keiner Antwort der Einstellungen zum Synchronisieren und zur Sicherung."""
        sicherung.passwort_setzen(self.ordner, WORT)
        g = sicherung.geraet_lesen(self.ordner)
        for pfad in ("/api/abgleich", "/api/handysicherung", "/api/sicherung/info", "/api/einrichtung", "/api/version"):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
            try:
                c.request("GET", pfad)
                text = c.getresponse().read().decode("utf-8", "replace")
            finally:
                c.close()
            with self.subTest(pfad):
                for geheim in (g["schluessel"], g["salz"], WORT):
                    self.assertNotIn(geheim, text)


class AblageFehler(Grundlage):
    """Fehler der Ablage bei Nachtsicherung, Sicherung und Synchronisieren: Meldung, alte Sicherung lesbar, nächster Lauf klappt."""

    def lesbar(self, pfad: str) -> bool:
        """Die Datei ist eine vollständige, prüfbare SQLite-Datenbank."""
        with contextlib.closing(sqlite3.connect(pfad)) as c:
            return c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    def alle_lesbar(self, ordner: str):
        """Jede Tagessicherung im Ordner ist lesbar: nie bleibt eine halbe Datei als jüngste liegen."""
        for n in dbmod.nachtsicherungen(ordner):
            self.assertTrue(self.lesbar(os.path.join(ordner, n)), n)

    def test_nachtsicherung_gestoert_dann_naechster_lauf(self):
        """Datei gesperrt, Platte voll, nur lesbar, Abbruch mitten im Kopieren: Ausnahme der Ablage, danach sind alle Sicherungen lesbar und der nächste Lauf gelingt."""
        ordner = os.path.join(self.ordner, "sicherung")
        alt = self.db.sicherung(ordner)
        fehler = (PermissionError(errno.EACCES, "gesperrt"), OSError(errno.ENOSPC, "voll"), OSError(errno.EROFS, "nur lesbar"),
                  sqlite3.OperationalError("database or disk is full"), KeyboardInterrupt())

        def halb_dann_fehler(art):
            """Schreibt eine halbe Datei und scheitert dann."""
            def f(selbst, von, nach):
                """Ersatz für das Kopieren der Sicherung."""
                with open(nach, "wb") as h:
                    h.write(b"SQLite format 3\x00" + b"\x00" * 100)
                raise art
            return f
        for art in fehler:
            with self.subTest(art=type(art).__name__):
                with mock.patch.object(dbmod.Db, "_kopieren", halb_dann_fehler(art)):
                    with self.assertRaises((OSError, sqlite3.Error, KeyboardInterrupt)):
                        self.db.sicherung(ordner)
                self.assertTrue(self.lesbar(alt if isinstance(alt, str) else os.path.join(ordner, dbmod.nachtsicherungen(ordner)[0])))
                self.alle_lesbar(ordner)
        time.sleep(1.1)                                            # eine neue Zeitmarke im Dateinamen
        self.db.sicherung(ordner)
        self.alle_lesbar(ordner)
        self.assertGreaterEqual(len(dbmod.nachtsicherungen(ordner)), 1)

    def test_ordner_weg_oder_datei_im_weg(self):
        """Der Sicherungsordner ist eine Datei: Ausnahme der Ablage statt Absturz; nach dem Aufräumen gelingt die Sicherung."""
        ordner = os.path.join(self.ordner, "sicherung-weg")
        with open(ordner, "wb") as f:
            f.write(b"im Weg")
        with self.assertRaises(OSError):
            self.db.sicherung(ordner)
        os.remove(ordner)
        self.db.sicherung(ordner)
        self.alle_lesbar(ordner)

    def test_verschluesselte_sicherung_bei_gestoertem_ziel(self):
        """Ziel nicht erreichbar, voll, halbe Datei: SicherungFehler mit Text ohne Interna, die alte Sicherung bleibt lesbar, danach klappt es."""
        ziel = TestZiel("drive")
        erst = sicherung.sichern(self.db, self.ordner, ziel, datetime(2041, 5, 1, 10, 0, 0))
        g = sicherung.geraet_lesen(self.ordner)
        schluessel = bytes.fromhex(g["schluessel"])
        for stoerung in ("weg", "voll", "halb"):
            with self.subTest(stoerung):
                ziel.stoerung = stoerung
                with self.assertRaises(sicherung.SicherungFehler) as r:
                    sicherung.sichern(self.db, self.ordner, ziel, datetime(2041, 5, 2, 10, 0, 0))
                ohne_interna(self, str(r.exception))
                ziel.stoerung = None
                kopf, nutz = sicherung.auspacken(ziel.dateien[erst["datei"]], schluessel=schluessel)
                self.assertEqual(kopf["art"], "sqlite")
                for n in ziel.dateien:                              # nie eine halbe Datei als gültige Sicherung stehen lassen
                    sicherung.auspacken(ziel.dateien[n], schluessel=schluessel)
        spaeter = sicherung.sichern(self.db, self.ordner, ziel, datetime(2041, 5, 3, 10, 0, 0))
        self.assertTrue(spaeter["ok"])

    def test_sync_bei_gestoertem_ziel(self):
        """Synchronisieren mit nicht erreichbarem, vollem oder halbem Ziel: Meldung, eigener Stand bleibt, der nächste Lauf klappt."""
        ziel = TestZiel("drive")
        sync.synchronisieren(self.db, self.ordner, ziel, WORT)
        vorher = pruefsumme(self.db)
        for stoerung in ("weg", "voll", "halb"):
            with self.subTest(stoerung):
                ziel.stoerung = stoerung
                self.db.tag_setzen(DI, 0, 61, "", "neu")
                try:
                    sync.synchronisieren(self.db, self.ordner, ziel, WORT)
                except konfig.Meldung as e:
                    ohne_interna(self, str(e))
                except OSError:
                    self.fail("rohe Ausnahme der Ablage statt Meldung")
                ziel.stoerung = None
                self.assertIn(DI, [t.datum for t in self.db.tage_alle()])
                self.assertTrue(sync.synchronisieren(self.db, self.ordner, ziel, WORT)["ok"])
        self.assertNotEqual(pruefsumme(self.db), vorher)


if __name__ == "__main__":
    unittest.main()
