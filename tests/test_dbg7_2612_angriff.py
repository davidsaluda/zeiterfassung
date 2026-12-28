# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Angriff auf die eigene App (Durchgang 7, 26.12.2026): alle schreibenden Routen mit verdrehten Eingaben (fester Startwert), beschädigte Dateien
für Sicherung, Profil und Sammel-Import. Erwartung: 4xx mit Meldung, nie 500, keine Interna in der Antwort, der Bestand bleibt bei Ablehnung gleich.
Alle Daten erfunden, Wegwerf-Dienst, keine Verbindung nach außen (Routen mit Netzzugriff stehen nicht in der Liste)."""
import http.client
import json
import random
import contextlib
import csv
import errno
import io
import re
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import date, datetime
from unittest import mock

from daten import db_pruefung, db_sicherung, konfig, sicherung, stempel, sync
from kern import bericht
from routen import routen_zeiten
from routen.eingabe import Fehler
from tests import vorlage
from tests.speicherziel import TestZiel
from tests.testhilfen import mutieren, pruefsumme
from tests.vorlage import frisch

SAMEN = 20261226
VARIANTEN_JE_ROUTE = 60
MEIDEN = ("/api/update", "/api/abgleich/koppeln", "/api/abgleich/jetzt", "/api/abgleich/koppeln/annehmen", "/api/abgleich/netz-bestaetigen",
          "/api/abgleich/server-abmelden", "/api/abgleich/nachweis", "/api/desktop/beenden", "/api/werkseinstellungen", "/api/demo",
          "/api/handysicherung/jetzt", "/api/handysicherung/wiederherstellen", "/api/sicherung/wiederherstellen")
ROUTEN = [("PUT", "/api/tag"), ("POST", "/api/tage"), ("PUT", "/api/freizeit"), ("POST", "/api/planung/vorschau"), ("POST", "/api/planung"),
          ("POST", "/api/krank/vorschau"), ("POST", "/api/krank"), ("POST", "/api/rueckgaengig"), ("POST", "/api/rueckgaengig/ende"),
          ("POST", "/api/papierkorb/wiederherstellen"), ("POST", "/api/papierkorb/loeschen"), ("POST", "/api/stempel"), ("PUT", "/api/konfig"),
          ("POST", "/api/konfig/vorschau"), ("POST", "/api/abschnitt"), ("PUT", "/api/startwerte"), ("PUT", "/api/urlaub"),
          ("PUT", "/api/familientage"), ("POST", "/api/jahreswechsel/erledigt"), ("PUT", "/api/buero"), ("PUT", "/api/nachweiskopf"),
          ("POST", "/api/profile"), ("POST", "/api/profile/loeschen"), ("POST", "/api/profile/schalten"), ("POST", "/api/profile/import"),
          ("POST", "/api/profile/wahl"), ("POST", "/api/pruefen/ignorieren"), ("POST", "/api/zutun/ausblenden"), ("PUT", "/api/einrichtung"),
          ("PUT", "/api/desktop/browser"), ("PUT", "/api/abgleich"), ("POST", "/api/abgleich/passwort"), ("POST", "/api/abgleich/entscheiden"),
          ("POST", "/api/abgleich/entfernen"), ("PUT", "/api/handysicherung"), ("POST", "/api/handysicherung/passwort"),
          ("PUT", "/api/kappung/2041"), ("DELETE", "/api/tag/1"), ("DELETE", "/api/abschnitt/1"), ("DELETE", "/api/konfig/2041-05-06"),
          ("POST", "/api/abgleich/abmelden"), ("POST", "/api/abgleich/handy-entfernen"), ("POST", "/api/ablage/koppeln"),
          ("PUT", "/api/ablage/abgleich-aaaaaaaaaaaaaaaa.zsich"), ("DELETE", "/api/ablage/abgleich-aaaaaaaaaaaaaaaa.zsich")]
ROUTEN_BROWSER = [("POST", "/api/abgleich/einlesen")]
FELDER = ("datum", "ho", "dst", "art", "notiz", "id", "von", "bis", "werte", "modus", "ab", "jahr", "name", "akzent", "farbe", "bestaetigt", "tage",
          "eintraege", "kommen", "gehen", "pause", "wo", "ort", "passwort", "schluessel", "kennung", "wahl", "nr", "datei", "daten", "stunden",
          "minuten", "tage_anzahl", "attest", "konto", "befreit", "freigabe", "anspruch", "wochenstunden", "ignorieren", "jahre", "stand")
WERTE = (None, True, False, 0, -1, 1, 7, 1.5, float("nan"), float("inf"), -float("inf"), 10 ** 30, -10 ** 30, 2 ** 63, 2 ** 31, "", " ", "x", "ä" * 20,
         "\x00", "a\x00b", "\ufeff", "\u202e", "😀", "\ud800".encode("utf-8", "surrogatepass").decode("latin-1"), "x" * 70000, "2041-05-06", "1969-12-31",
         "2201-01-01", "2041-02-30", "2041-13-01", "8:00", "25:99", "-1:00", "=cmd|' /C calc'!A0", "'; DROP TABLE tag; --", "../../x", "ho", "dst",
         "urlaub", "krank", "ab_heute", "rueckwirkend", [], {}, [[]], {"a": {"b": {}}}, [None] * 50, {"x": 1}, [1, 2, 3], ["a"] * 300)


class Angriff(unittest.TestCase):
    """Dienst mit leerer Datenbank; roh() schickt Bytes mit JSON-Kopf."""

    @classmethod
    def setUpClass(cls):
        """Startet den Wegwerf-Dienst."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def roh(self, methode: str, pfad: str, body: bytes):
        """Anfrage mit JSON-Kopf; (Status, Text der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            c.request(methode, pfad, body=body, headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def gut(self, status: int, text: str, was: str):
        """Kein 500 und keine Interna in der Antwort."""
        self.assertLess(status, 500, f"{was}: {status} {text[:200]}")
        for marke in ("Traceback", 'File "', ".py", "sqlite3.", "Errno"):
            self.assertNotIn(marke, text, was)


class SchreibendeRouten(Angriff):
    """Jede schreibende Route mit Zufallskörpern (fester Startwert)."""

    def test_zufallskoerper(self):
        """Zufallskörper an jede Route: nie 500, keine Interna, bei Ablehnung gleicher Bestand."""
        self.angreifen(ROUTEN, random.Random(SAMEN))

    def test_zufallskoerper_nur_browser(self):
        """Dasselbe für die Routen, die es nur in der Browser-Fassung gibt (Sync-Datei eines anderen Geräts einlesen, ohne Netz)."""
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}):
            self.angreifen(ROUTEN_BROWSER, random.Random(SAMEN + 5))

    def test_selbsttest_aendert_nichts(self):
        """„App prüfen“ liest keinen Körper und rechnet nur in Wegwerf-Datenbanken: gleicher Bestand, keine Abweichung, keine Interna."""
        for body in (b"{}", b"[1,2", b"\xff\xfe\x00"):
            vorher = pruefsumme(self.db)
            s, t = self.roh("POST", "/api/selbsttest", body)
            self.assertEqual(s, 200, t[:200])
            self.gut(s, t, "selbsttest")
            self.assertEqual(json.loads(t)["abweichungen"], [])
            self.assertEqual(pruefsumme(self.db), vorher)

    def angreifen(self, routen, z: random.Random) -> None:
        """Schickt je Route VARIANTEN_JE_ROUTE Körper (kaputtes JSON, falsche Bytes, einzelne Werte, Zufallsfelder) und prüft Antwort und Bestand."""
        for methode, pfad in routen:
            for i in range(VARIANTEN_JE_ROUTE):
                n = z.randint(0, 6)
                if i == 0:
                    body = b"[1,2"
                elif i == 1:
                    body = b"\xff\xfe\x00"
                elif i == 2:
                    body = json.dumps(z.choice(WERTE[:20]), allow_nan=True).encode()
                elif i == 3:
                    body = b"null"
                else:
                    body = json.dumps({z.choice(FELDER): z.choice(WERTE) for _ in range(n)}, allow_nan=True).encode()
                with self.subTest(route=f"{methode} {pfad}", i=i):
                    vorher = pruefsumme(self.db)
                    s, t = self.roh(methode, pfad, body)
                    self.gut(s, t, f"{methode} {pfad} {body[:120]!r}")
                    if s >= 400:
                        self.assertEqual(pruefsumme(self.db), vorher, f"abgelehnt, aber verändert: {methode} {pfad} {body[:120]!r}")
                    else:
                        self.assertIsInstance(self.db.tage_alle(), list, f"angenommen, aber Bestand unlesbar: {methode} {pfad} {body[:120]!r}")

    def test_meiden_nicht_in_liste(self):
        """Routen mit Netzzugriff oder Wirkung auf den Dienst stehen nicht in ROUTEN."""
        self.assertEqual({p for _, p in ROUTEN} & set(MEIDEN), set())


# ---- Beschädigte und manipulierte Dateien (Sicherung .db und .zsich, Sync-Datei, Sammel-Import, Profil) ----

VARIANTEN_JE_DATEI = 200                                   # Sicherung und Sync-Datei: die 500 je Dateiart stehen in test_gegen_dbg7_2612_angriff, hier die Stichprobe (Entschlüsseln kostet)
VARIANTEN_JE_DATEI_JSON = 500                              # Sammel-Import und Profil gibt es nur hier; die Rechnung ist billig, also die volle Mindestzahl
GRENZE_SEKUNDEN = 20
WORT = "Erfundenes-Wort-2041"
SCHLIMME_WERTE = (None, True, -1, 0, 10 ** 400, -10 ** 30, 1.5e308, "", "x" * 100000, "\x00", "😀", [], {}, [[[[]]]] * 30, {"a": {"b": {"c": {}}}},
                  "2200-12-31", "1969-12-31", "9999-12-31", "2041-02-30", 2 ** 63, float("nan"))


LOESCHEN = object()                                        # Marke für „Schlüssel entfernen“ in ersetzt()


def tief(n: int) -> str:
    """JSON mit n ineinander liegenden Listen."""
    return "[" * n + "]" * n


def pfade(w, vorn=()):
    """Alle Pfade zu Blättern und Behältern einer JSON-Struktur."""
    yield vorn
    if isinstance(w, dict):
        for k, v in w.items():
            yield from pfade(v, vorn + (k,))
    elif isinstance(w, list):
        for i, v in enumerate(w[:40]):
            yield from pfade(v, vorn + (i,))


def ersetzt(w, pfad, neu):
    """Kopie von w, an pfad durch neu ersetzt (leerer Pfad: ganz neu); neu == Marke LOESCHEN entfernt den Schlüssel."""
    if not pfad:
        return neu
    kopie = json.loads(json.dumps(w))
    ziel = kopie
    for schritt in pfad[:-1]:
        ziel = ziel[schritt]
    if neu is LOESCHEN and isinstance(ziel, dict):
        del ziel[pfad[-1]]
    elif neu is not LOESCHEN:
        ziel[pfad[-1]] = neu
    return kopie



def json_variante(z: random.Random, basis):
    """Eine zufällige Verdrehung der Struktur: Wert ersetzen, Schlüssel löschen oder ein fremdes Feld ergänzen."""
    pf = list(pfade(basis))
    p = z.choice(pf)
    wahl = z.random()
    if wahl < 0.2 and p:
        return ersetzt(basis, p, LOESCHEN)
    if wahl < 0.3:
        ziel = basis
        for schritt in p:
            ziel = ziel[schritt]
        if isinstance(ziel, dict):
            return ersetzt(basis, p + ("unbekannt_" + str(z.randint(0, 9)),), z.choice(SCHLIMME_WERTE))
    return ersetzt(basis, p, z.choice(SCHLIMME_WERTE))


class Dateien(unittest.TestCase):
    """Die Dateiwege im Aufruf der Routen, ohne Netz: Es zählen nur die vorgesehenen Meldungen, ein abgelehnter Bestand bleibt gleich, jede Datei ist schnell fertig."""

    def setUp(self):
        """Wegwerf-Datenbank mit zwei Tagen, niedrige Schlüsselrunden."""
        runden = sicherung.RUNDEN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(konfig.zuruecksetzen)
        self.ordner = os.path.join(self.t.name, "daten")
        self.db = frisch(os.path.join(self.ordner, "zeiterfassung.db"), "a" * 16)
        self.db.tag_setzen(date(2041, 5, 6), 480, 0, "", "")
        self.db.tag_setzen(date(2041, 5, 7), 0, 450, "", "Notiz")

    def pruefen(self, aufruf, was: str, erlaubt):
        """Ruft auf: nur die erlaubten Meldungen, nie eine andere Ausnahme, nie länger als GRENZE_SEKUNDEN. -> True, wenn angenommen."""
        vorher, t0 = pruefsumme(self.db), time.monotonic()
        try:
            aufruf()
            angenommen = True
        except erlaubt as e:
            angenommen = False
            self.assertNotIn("Traceback", str(e), was)
            self.assertEqual(pruefsumme(self.db), vorher, f"abgelehnt, aber verändert: {was}")
        self.assertLess(time.monotonic() - t0, GRENZE_SEKUNDEN, was)
        return angenommen

    def test_sicherung_db_beschaedigt(self):
        """Beschädigte .db-Sicherung: nur Meldung, Bestand bleibt, intakte Datei danach einspielbar."""
        roh = self.db.sicherung_bytes()
        self.assertTrue(roh)
        z = random.Random(SAMEN)
        quelle = os.path.join(self.t.name, "q.db")
        for i in range(VARIANTEN_JE_DATEI):
            v = mutieren(z, roh)
            with open(quelle, "wb") as f:
                f.write(v)
            with self.subTest(i=i):
                if self.pruefen(lambda: self.db.wiederherstellen(quelle, os.path.join(self.ordner, "sicherung"), neuester_stand=True), f"db {i}", konfig.Meldung):
                    with open(quelle, "wb") as f:
                        f.write(roh)
                    self.db.wiederherstellen(quelle, os.path.join(self.ordner, "sicherung"), neuester_stand=True)

    def test_sicherung_zsich_beschaedigt(self):
        """Beschädigte oder inhaltlich verdrehte .zsich: nur Meldung, Bestand bleibt."""
        roh_db = self.db.sicherung_bytes()
        salz = os.urandom(16)
        schluessel = sicherung.schluessel_ableiten("pw-erfunden", salz, sicherung.RUNDEN_MIN)
        gut = sicherung.packen(roh_db, "sqlite", schluessel, salz, sicherung.RUNDEN_MIN)
        z = random.Random(SAMEN + 1)
        for i in range(VARIANTEN_JE_DATEI):
            # Hälfte: außen beschädigt (Prüfsumme); Hälfte: gültig verpackt, aber der Inhalt verdreht (kommt an der Prüfsumme vorbei)
            v = mutieren(z, gut) if i % 2 else sicherung.packen(mutieren(z, roh_db), "sqlite", schluessel, salz, sicherung.RUNDEN_MIN)
            with self.subTest(i=i):
                if self.pruefen(lambda: sicherung.wiederherstellen(self.db, self.ordner, v, "pw-erfunden"), f"zsich {i}", konfig.Meldung):
                    sicherung.wiederherstellen(self.db, self.ordner, gut, "pw-erfunden")

    def test_zsich_bombe_und_tiefer_kopf(self):
        """Entpack-Bombe, sehr tiefer und sehr großer Kopf: nur Meldung, schnell fertig."""
        salz = os.urandom(16)
        schluessel = sicherung.schluessel_ableiten("pw-erfunden", salz, sicherung.RUNDEN_MIN)
        fertig = []
        for art, nutz in (("sqlite", b"\x00" * (sicherung.MAX_KLAR + 1024)), (tief(100000), b"x"), ("x" * 5_000_000, b"x")):
            fertig.append(sicherung.packen(nutz, art, schluessel, salz, sicherung.RUNDEN_MIN))
        for i, v in enumerate(fertig):
            with self.subTest(i=i):
                self.pruefen(lambda: sicherung.wiederherstellen(self.db, self.ordner, v, "pw-erfunden"), f"bombe {i}", konfig.Meldung)

    def test_sync_datei_verdreht(self):
        """Verdrehte oder beschädigte Sync-Datei: nur Meldung, Bestand bleibt."""
        gut = sync.paket(self.db)
        basis = json.loads(gut)
        z = random.Random(SAMEN + 2)
        for i in range(VARIANTEN_JE_DATEI):
            v = json.dumps(json_variante(z, basis), allow_nan=True).encode() if i % 3 else mutieren(z, gut)
            with self.subTest(i=i):
                self.pruefen(lambda: sync.zusammenfuehren(self.db, sync.paket_lesen(v)), f"sync {i}", konfig.Meldung)

    def test_sync_tief_und_riesig(self):
        """Sehr tief verschachtelte und riesige Sync-Dateien: nur Meldung, schnell fertig."""
        for i, v in enumerate((tief(200000).encode(), b'{"format":13,"saetze":' + tief(100000).encode() + b"}", b'{"format":' + b"9" * 400000 + b',"saetze":[]}',
                               b'{"format":13,"saetze":[{"art":"tag","schluessel":"' + b"x" * 30_000_000 + b'"}]}')):
            with self.subTest(i=i):
                self.pruefen(lambda: sync.zusammenfuehren(self.db, sync.paket_lesen(v)), f"sync tief {i}", konfig.Meldung)

    def test_import_json_verdreht(self):
        """Verdrehter Sammel-Import: nur Fehler-Meldung, Bestand bleibt."""
        basis = {"tage": [{"datum": "2041-06-0%d" % n, "ho": 480, "dst": 0, "art": "", "notiz": "n"} for n in range(1, 6)]}
        z = random.Random(SAMEN + 3)
        for i in range(VARIANTEN_JE_DATEI_JSON):
            p = json_variante(z, basis)
            with self.subTest(i=i):
                if not isinstance(p, dict):
                    continue
                self.pruefen(lambda: routen_zeiten.tage_import(self.db, p), f"import {i}", Fehler)

    def test_profil_verdreht(self):
        """Verdrehte Profil-Datei: nur Meldung, Bestand bleibt."""
        konfig.zuruecksetzen()
        basis = konfig.profil_datei({"name": "Eigenes", "werte": dict(konfig.STANDARD), "akzent": "", "farbe": ""})
        z = random.Random(SAMEN + 4)
        for i in range(VARIANTEN_JE_DATEI_JSON):
            p = json_variante(z, basis)
            with self.subTest(i=i):
                self.pruefen(lambda: konfig.profil_importieren(self.db, p), f"profil {i}", konfig.Meldung)


class UnsinnigeStaende(unittest.TestCase):
    """Formal gültige, inhaltlich unsinnige Sync-Stände eines fremden Geräts: Das empfangende Gerät behält seine Tage, die App rechnet danach weiter und gibt den Stand zurück."""

    FREMD = "b" * 16

    def setUp(self):
        """Empfänger a mit zwei Tagen; ein Paket-Gerüst von b."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(konfig.zuruecksetzen)
        self.a = frisch(os.path.join(self.t.name, "a", "zeiterfassung.db"), "a" * 16)
        self.a.tag_setzen(date(2041, 5, 6), 480, 0, "", "")
        self.a.tag_setzen(date(2041, 5, 7), 0, 450, "", "Notiz")
        self.eigene = {t.datum: (t.ho, t.dst, t.art, t.notiz) for t in self.a.tage_alle()}

    def satz(self, datum: str, zeit: str = "2041-05-08T10:00:00+00:00", **wert) -> dict:
        """Ein Tages-Satz von b mit Fassung 1."""
        w = {"ho": 480, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0, "befreit": 0, **wert}
        return {"art": "tag", "schluessel": datum, "wert": w, "zeit": zeit, "geraet": self.FREMD, "fassung": {self.FREMD: 1}}

    def einspielen(self, saetze: list, format_: int = sync.FORMAT) -> None:
        """Paket lesen und zusammenführen; eine Ablehnung (SyncFehler) ist erlaubt, dann bleibt alles."""
        roh = json.dumps({"format": format_, "saetze": saetze}).encode()
        vorher = pruefsumme(self.a)
        try:
            sync.zusammenfuehren(self.a, sync.paket_lesen(roh))
        except sync.SyncFehler:
            self.assertEqual(pruefsumme(self.a), vorher)
        heute = {t.datum: (t.ho, t.dst, t.art, t.notiz) for t in self.a.tage_alle()}
        for d, w in self.eigene.items():
            self.assertEqual(heute.get(d), w, f"eigener Tag {d} verloren oder verändert")
        bericht.monat(self.a, 2041, 5)                         # die App rechnet weiter
        sync.paket(self.a)                                     # und kann den Stand weitergeben

    def test_tage_in_ferner_zukunft_und_vergangenheit(self):
        """Tage von 1970 bis 2200 aus fremdem Stand: eigene Tage bleiben, Rechnung läuft."""
        self.einspielen([self.satz(d) for d in ("2200-12-31", "2200-01-01", "1970-01-01", "2199-02-28", "2096-02-29")])

    def test_tausend_eintraege_an_einem_tag(self):
        """Tausend Einträge an einem fremden Tag: eigene Tage bleiben, Rechnung läuft."""
        eintraege = [{"kommen": 360 + (i % 600), "gehen": 361 + (i % 600), "ort": "ho", "pause": 0} for i in range(1000)]
        self.einspielen([self.satz("2041-06-03"), {"art": "meta", "schluessel": stempel.EINTRAEGE_META.format("2041-06-03"), "wert": json.dumps(eintraege),
                                                    "zeit": "2041-06-03T10:00:00+00:00", "geraet": self.FREMD, "fassung": {self.FREMD: 2}}])

    def test_zeitstempel_weit_in_der_zukunft(self):
        """Zeitstempel in ferner Zukunft sperrt spätere eigene Änderungen nicht."""
        self.einspielen([self.satz("2041-05-06", zeit="2999-01-01T00:00:00+00:00", ho=1, notiz="fremd"), self.satz("2041-05-07", zeit="9999-12-31T23:59:59+00:00")])
        # Ein Zeitstempel aus der Zukunft darf spätere Änderungen hier nicht für immer sperren: Der Zähler der Fassung zählt, nicht die Uhr.
        self.a.tag_setzen(date(2041, 5, 8), 60, 0, "", "danach")
        self.assertIn(date(2041, 5, 8), {t.datum for t in self.a.tage_alle()})

    def test_unbekannte_felder_und_neuere_stufe(self):
        """Unbekannte Felder und neuere Formatstufe: Ablehnung oder Übernahme ohne Verlust."""
        mit_feld = {**self.satz("2041-06-04"), "neu": 1}
        self.einspielen([mit_feld])
        self.einspielen([self.satz("2041-06-05")], sync.FORMAT + 1)
        self.einspielen([{**self.satz("2041-06-06"), "wert": {**self.satz("2041-06-06")["wert"], "zukunft": 1}}])

    def test_konflikt_mit_zukunftszeit_laesst_sich_entscheiden(self):
        """Konflikt mit Zukunftszeit lässt sich entscheiden, beide Seiten wählbar."""
        self.einspielen([self.satz("2041-05-06", zeit="9999-12-31T23:59:59+00:00", ho=7)])
        self.assertIn(("tag", "2041-05-06"), self.a.konflikte())
        self.a.tag_setzen(date(2041, 5, 6), 99, 0, "", "lokal")                   # eigene Änderung danach gilt
        self.assertEqual([t.ho for t in self.a.tage_alle() if t.datum == date(2041, 5, 6)], [99])
        sync.entscheiden(self.a, "tag", "2041-05-06", sync.DORT)
        self.assertNotIn(("tag", "2041-05-06"), self.a.konflikte())
        self.assertEqual([t.ho for t in self.a.tage_alle() if t.datum == date(2041, 5, 6)], [7])


class AblageStoerungen(unittest.TestCase):
    """Fehler der Ablage bei Nachtsicherung, verschlüsselter Sicherung und Synchronisieren: Meldung statt Absturz, die alte Sicherung bleibt lesbar, der nächste Lauf klappt."""

    def setUp(self):
        """Wegwerf-Datenbank mit Passwort und niedrigen Schlüsselrunden."""
        runden = sicherung.RUNDEN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(konfig.zuruecksetzen)
        self.ordner = os.path.join(self.t.name, "daten")
        os.makedirs(self.ordner)
        self.db = frisch(os.path.join(self.ordner, "zeiterfassung.db"), "a" * 16)
        self.db.tag_setzen(date(2041, 5, 6), 480, 0, "", "")
        sicherung.passwort_setzen(self.ordner, WORT)
        self.ablage = os.path.join(self.ordner, "sicherung")

    def lesbar(self, ordner: str) -> list:
        """Alle Nachtsicherungen im Ordner bestehen die Prüfung der App; -> ihre Namen."""
        namen = db_sicherung.nachtsicherungen(ordner)
        for n in namen:
            db_pruefung.pruefe_sicherung(os.path.join(ordner, n))
        return namen

    def test_nachtsicherung_umbenennen_scheitert_gesperrte_datei(self):
        """Gesperrte Datei beim Umbenennen: alte Sicherung bleibt, nächster Lauf räumt auf."""
        alt = self.db.sicherung(self.ablage)
        with open(alt, "rb") as f:
            inhalt = f.read()
        self.db.tag_setzen(date(2041, 5, 7), 0, 450, "", "neu")
        if sys.platform == "win32":                            # echte Sperre: ein offenes Lesen der Datei (Virenscanner, Cloud-Programm)
            with open(alt, "rb"), self.assertRaises(PermissionError):
                self.db.sicherung(self.ablage)
        with mock.patch("os.replace", side_effect=PermissionError(13, "gesperrt")), self.assertRaises(PermissionError):
            self.db.sicherung(self.ablage)
        with open(alt, "rb") as f:
            self.assertEqual(f.read(), inhalt)                 # die alte Sicherung von heute blieb, wie sie war
        self.assertEqual(self.lesbar(self.ablage), [os.path.basename(alt)])
        self.db.sicherung(self.ablage)                         # nächster Lauf: räumt den Rest weg und gelingt
        self.assertEqual([n for n in os.listdir(self.ablage) if n.endswith(db_sicherung.SICHERUNG_TEIL)], [])
        self.lesbar(self.ablage)

    def test_nachtsicherung_platte_voll_beim_kopieren(self):
        """Platte voll beim Kopieren: alte Sicherung bleibt lesbar, nächster Lauf klappt."""
        alt = self.db.sicherung(self.ablage)

        def voll(selbst, von, nach):
            """Schreibt einen Anfang und meldet dann „kein Platz“."""
            with open(nach, "wb") as f:
                f.write(b"SQLite format 3")
            raise OSError(errno.ENOSPC, "kein Platz")
        with mock.patch.object(db_sicherung.SicherungTeil, "_kopieren", voll), self.assertRaises(OSError):
            self.db.sicherung(self.ablage)
        self.assertEqual(self.lesbar(self.ablage), [os.path.basename(alt)])
        self.db.sicherung(self.ablage)
        self.lesbar(self.ablage)

    def test_nachtsicherung_ordner_ist_eine_datei_oder_nur_lesbar(self):
        """Ablage-Ordner ist eine Datei oder nur lesbar: Fehler, danach geht es wieder."""
        block = os.path.join(self.t.name, "block")
        with open(block, "w") as f:
            f.write("x")
        for fehler in (None, PermissionError(13, "nur lesbar")):
            with self.subTest(fehler=repr(fehler)):
                ziel = block if fehler is None else self.ablage
                with contextlib.ExitStack() as st:
                    if fehler:
                        st.enter_context(mock.patch("os.makedirs", side_effect=fehler))
                    with self.assertRaises(OSError):
                        self.db.sicherung(ziel)
        self.db.sicherung(self.ablage)                         # danach geht es wieder
        self.lesbar(self.ablage)

    def test_verschluesselte_sicherung_bei_stoerung_des_ziels(self):
        """Gestörtes Ziel bei verschlüsselter Sicherung: Meldung ohne Interna, alte Datei bleibt."""
        ziel = TestZiel("drive")
        gut = sicherung.sichern(self.db, self.ordner, ziel)["datei"]
        self.db.tag_setzen(date(2041, 5, 8), 60, 0, "", "")
        for stoerung in ("weg", "voll", "halb"):
            with self.subTest(stoerung=stoerung):
                ziel.stoerung = stoerung
                with self.assertRaises(sicherung.SicherungFehler) as e:
                    sicherung.sichern(self.db, self.ordner, ziel, jetzt=datetime(2041, 5, 9, 9, 0, 0))
                self.assertNotIn("errno", str(e.exception).lower())
                self.assertFalse(sicherung.geraet_lesen(self.ordner)["letzte"]["ok"])
                ziel.stoerung = None
                self.assertEqual(sorted(ziel.dateien), [gut])  # die alte bleibt, keine halbe Datei liegt dort
                sicherung.vorpruefen(self.ordner, ziel.dateien[gut])
        r = sicherung.sichern(self.db, self.ordner, ziel, jetzt=datetime(2041, 5, 10, 9, 0, 0))
        self.assertTrue(r["ok"] and len(ziel.dateien) == 2)

    def test_synchronisieren_bei_stoerung_des_ziels(self):
        """Gestörtes Ziel beim Synchronisieren: Bestand und alte Sync-Datei bleiben, nächster Lauf legt neu ab."""
        ziel = TestZiel("drive")
        ziel.stoerung = None
        sync.synchronisieren(self.db, self.ordner, ziel, WORT)
        name = sicherung.sync_name(sicherung.geraet_lesen(self.ordner)["geraet"])
        gut = ziel.dateien[name]
        self.db.tag_setzen(date(2041, 5, 7), 0, 450, "", "neu")
        vorher = pruefsumme(self.db)
        for stoerung in ("weg", "voll"):
            with self.subTest(stoerung=stoerung):
                ziel.stoerung = stoerung
                try:
                    sync.synchronisieren(self.db, self.ordner, ziel, WORT)
                except (OSError, konfig.Meldung) as e:
                    self.assertNotIn("Traceback", str(e))
                self.assertEqual(pruefsumme(self.db), vorher)
                self.assertEqual(ziel.dateien[name], gut)       # die alte Sync-Datei im Ziel bleibt lesbar
                sicherung.kopf_lesen(ziel.dateien[name])
        ziel.stoerung = None
        sync.synchronisieren(self.db, self.ordner, ziel, WORT)
        self.assertNotEqual(ziel.dateien[name], gut)            # der nächste Lauf legt den neuen Stand ab


class Schutzregeln(Angriff):
    """Stichproben der Schutzregeln aus der README gegen den laufenden Wegwerf-Dienst."""

    def anfrage(self, methode, pfad, body=b"{}", kopf=None):
        """Rohe Anfrage mit frei wählbaren Köpfen; (Status, Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            c.request(methode, pfad, body=body, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_schreiben_nur_mit_json_kopf_und_eigener_herkunft(self):
        """Schreiben nur mit JSON-Kopf und eigener Herkunft, sonst 415 oder 403."""
        vorher = pruefsumme(self.db)
        body = b'{"datum":"2041-05-06","ho":"01:00","art":"","notiz":""}'
        for kopf, erwartet in (({}, 415), ({"Content-Type": "text/plain"}, 415), ({"Content-Type": "application/x-www-form-urlencoded"}, 415),
                               ({"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}, 403),
                               ({"Content-Type": "application/json", "Sec-Fetch-Site": "same-site"}, 403),
                               ({"Content-Type": "application/json", "Origin": "http://fremd.example"}, 403)):
            with self.subTest(kopf=kopf):
                s, t = self.anfrage("PUT", "/api/tag", body, kopf)
                self.assertEqual(s, erwartet, t[:200])
        self.assertEqual(pruefsumme(self.db), vorher)
        s, t = self.anfrage("PUT", "/api/tag", body, {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(s, 200, t[:200])

    def test_acht_megabyte_grenze(self):
        """Körper über 8 MiB: 413, Bestand bleibt."""
        vorher = pruefsumme(self.db)
        s, t = self.anfrage("POST", "/api/tage", b" " * (8 * 1024 * 1024 + 1), {"Content-Type": "application/json"})
        self.assertEqual(s, 413, t[:200])
        self.assertEqual(pruefsumme(self.db), vorher)
        self.gut(s, t, "gross")

    def test_formeln_im_export_neutralisiert(self):
        """Formeln in Notizen stehen im CSV-Export nie als Formel."""
        formeln = ("=cmd|' /C calc'!A0", "+1+1", "-2+3", "@SUM(1)", "\t=1", "\r=1")
        for i, f in enumerate(formeln):
            s, t = self.roh("PUT", "/api/tag", json.dumps({"datum": f"2041-07-0{i + 1}", "ho": "01:00", "art": "", "notiz": f}).encode())
            self.assertEqual(s, 200, t[:200])
        s, csv_text = self.anfrage("GET", "/api/export.csv")
        self.assertEqual(s, 200)
        for zeile in csv_text.splitlines():
            for feld in next(csv.reader([zeile]), []):
                self.assertFalse(feld[:1] in ("=", "+", "-", "@") and not re.fullmatch(r"-?[\d:.,]+", feld), f"Formel im CSV: {feld[:40]}")
        s, js = self.anfrage("GET", "/api/export.json")
        self.assertEqual(s, 200)

    def test_geheimnisse_nie_in_antworten_und_log(self):
        """Passwörter erscheinen nie in Antworten, Ausgabe oder auf der Platte."""
        geheim = "Erfundenes-Geheimwort-2041"
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(aus):
            s, t = self.roh("POST", "/api/abgleich/passwort", json.dumps({"passwort": geheim}).encode())
            antworten = [t]
            for pfad in ("/api/abgleich", "/api/handysicherung", "/api/sicherung/info", "/api/konfig", "/api/export.json", "/api/version"):
                antworten.append(self.anfrage("GET", pfad)[1])
            s2, t2 = self.roh("POST", "/api/handysicherung/passwort", json.dumps({"passwort": geheim + "2"}).encode())
            antworten.append(t2)
        for a in antworten:
            self.assertNotIn(geheim, a)
        self.assertNotIn(geheim, aus.getvalue())
        with open(os.path.join(self.ordner, "geraet.json"), encoding="utf-8") as f:
            self.assertNotIn(geheim, f.read())                 # auch auf der Platte nur abgeleitet, nie im Klartext


if __name__ == "__main__":
    unittest.main()
