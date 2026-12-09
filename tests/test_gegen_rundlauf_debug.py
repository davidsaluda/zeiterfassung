# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Rundlauf (Debugging 29.11.2026), unabhängig vom Team-Test: Grenzfälle, die dort fehlen, gehen über jeden Weg verlustfrei
auf ein anderes Gerät: Schaltjahr (29.02.), Jahreswechsel (31.12./01.01.), Feiertag mit Arbeit, Tag mit 0 Minuten, Eintrag über Mitternacht,
Teilzeit über den Jahreswechsel, Elternzeit im Schaltjahr. Wege: Sicherung (.db), verschlüsselte Sicherung, Sync auf ein leeres und auf ein
Gerät mit eigenen Daten, Hochladen der Sicherung als Base64 über die Route (dazu Schutz: JSON-Kopf, Origin, kaputte Daten ohne Echo).
Nur Wegwerf-Datenbanken, alle Daten erfunden."""
import base64
import contextlib
import json
import os
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from unittest import mock

import server
from daten import konfig, sicherung, sync
from daten.db import Db
from kern import bericht
from kern.regeln import Abschnitt
from routen.routen_zeiten import tag_mit_rueckgaengig
from tests.vorlage import SERVER_TAKT
from tests.speicherziel import TestZiel  # noqa: E402

PASSWORT = "Nur-ein-Test-2026"
SCHALTTAG, SILVESTER, NEUJAHR, NULL_TAG, NACHT_TAG = "2028-02-29", "2026-12-31", "2027-01-01", "2026-12-23", "2026-12-30"
EIGENER_TAG = "2026-12-29"       # nur auf dem Zielgerät, das schon Daten hat
UNSINN = "kein-base64-<script>"  # darf in keiner Fehlermeldung zurückkommen


def tage_roh(db) -> list:
    """Alle Zeilen der Tabelle tag mit allen Spalten, sortiert (Rohvergleich, nicht die Feldliste der App)."""
    con = sqlite3.connect(db.pfad)
    try:
        return sorted(con.execute("SELECT * FROM tag").fetchall(), key=repr)
    finally:
        con.close()


def tag_roh(db, iso: str) -> tuple:
    """Die eine Rohzeile eines Tages (oder None)."""
    con = sqlite3.connect(db.pfad)
    try:
        return con.execute("SELECT * FROM tag WHERE datum=?", (iso,)).fetchone()
    finally:
        con.close()


def abschnitte(db) -> list:
    """Abschnitte ohne ihre Nummer (gilt je Gerät)."""
    return sorted((a.von, a.bis, a.wochenstunden, a.art, a.arbeitstage) for a in db.abschnitte())


def zaehler(db) -> dict:
    """Jahres- und Urlaubswerte der Grenzjahre und die Gleitzeit, mit den Regeln dieser Datenbank."""
    konfig.laden(db)
    return {"jahre": {j: bericht.jahr(db, j, "hhmm") for j in (2026, 2027, 2028)},
            "urlaub": {j: bericht.urlaub_stand(db, j) for j in (2026, 2027, 2028)},
            "gleitzeit": bericht.gleitzeit(db, "hhmm")}


def grenzfaelle(db) -> None:
    """Quelle mit den Grenzfällen, über die Speicher-Route wie eine Eingabe; über Mitternacht nur mit der Regel (ab Werk aus)."""
    konfig.laden(db)
    konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
    konfig.speichern(db)
    for p in ({"datum": SCHALTTAG, "art": "", "ho": "8:00", "notiz": "Schalttag"},
              {"datum": SILVESTER, "art": "", "eintraege": [{"art": "ho", "kommen": "08:00", "gehen": "12:00"}]},
              {"datum": NEUJAHR, "art": "", "eintraege": [{"art": "dst", "kommen": "09:00", "gehen": "11:00"}], "notiz": "Feiertag mit Arbeit"},
              {"datum": NULL_TAG, "art": "", "ho": "0:00", "notiz": "null Minuten"},
              {"datum": NACHT_TAG, "art": "", "eintraege": [{"art": "ho", "kommen": "22:00", "gehen": "26:00"}]},
              {"datum": "2027-01-04", "art": "urlaub"}):
        tag_mit_rueckgaengig(db, p)
    db.abschnitt_speichern(Abschnitt(date(2026, 12, 1), date(2027, 1, 31), 20.0, "teilzeit", "Mo,Di,Mi"))
    db.abschnitt_speichern(Abschnitt(date(2028, 2, 1), date(2028, 3, 31), 0.0, "elternzeit", ""))


@contextlib.contextmanager
def app(daten: str):
    """Die App (Desktop) im eigenen Thread -> aufruf(methode, weg, koerper, kopf) -> (Status, Antworttext)."""
    with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
        httpd, db = server.erstellen(daten, 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

        def aufruf(methode, weg, koerper=None, kopf=None):
            """Anfrage; ab Werk mit JSON-Kopf von der eigenen Seite, kopf ersetzt die Köpfe."""
            roh = json.dumps(koerper or {}).encode()
            req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}{weg}", data=roh, method=methode,
                                         headers={"Content-Type": "application/json"} if kopf is None else kopf)
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                with e:
                    return e.code, e.read().decode()
        try:
            yield aufruf, db
        finally:
            httpd.shutdown()
            httpd.server_close()


class Grundlage(unittest.TestCase):
    """Temp-Ordner, Quelle mit den Grenzfällen; Regeln (Modulzustand) und Rechenrunden werden zurückgesetzt."""

    def setUp(self):
        """Setzt schnelle Schlüsselrunden, legt einen Temp-Ordner mit einer Quelle voller Grenzfälle an und stellt alles nach dem Test
        wieder her."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", self.runden)
        self.addCleanup(konfig.zuruecksetzen)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.wurzel = t.name
        self.quelle, self.quelle_ordner = self.geraet("quelle")
        grenzfaelle(self.quelle)
        self.vorher = zaehler(self.quelle)

    def geraet(self, name: str):
        """(Db, Datenordner) eines frischen Geräts."""
        o = os.path.join(self.wurzel, name)
        os.makedirs(o)
        return Db(os.path.join(o, "zeiterfassung.db"), sicherung.geraet_lesen(o)["geraet"]), o

    def gleich_wie_quelle(self, ziel):
        """Tage roh, Abschnitte und Zähler gleich der Quelle."""
        self.assertEqual(tage_roh(ziel), tage_roh(self.quelle))
        self.assertEqual(abschnitte(ziel), abschnitte(self.quelle))
        self.assertEqual(zaehler(ziel), self.vorher)


class QuelleHatDieGrenzfaelle(Grundlage):
    """Sonst vergliche jeder Rundlauf Leeres mit Leerem."""

    def test_schalttag_jahreswechsel_feiertag_gespeichert(self):
        for iso in (SCHALTTAG, SILVESTER, NEUJAHR, NULL_TAG):
            self.assertIsNotNone(tag_roh(self.quelle, iso), iso)

    def test_eintrag_ueber_mitternacht_bleibt_am_starttag(self):
        t = next(t for t in self.quelle.tage_alle() if t.datum.isoformat() == NACHT_TAG)
        self.assertEqual((t.kommen, t.gehen), (22 * 60, 26 * 60))
        self.assertEqual(t.ho, 240)

    def test_abschnitte_ueber_jahreswechsel_und_im_schaltjahr(self):
        self.assertEqual([a[3] for a in abschnitte(self.quelle)], ["teilzeit", "elternzeit"])


class Wege(Grundlage):
    """Jeder Weg der App bringt die Grenzfälle ohne Verlust auf ein anderes Gerät."""

    def test_sicherung_db_in_leere_app(self):
        ziel, o = self.geraet("ziel")
        datei = os.path.join(self.wurzel, "download.db")
        with open(datei, "wb") as f:
            f.write(self.quelle.sicherung_bytes())
        ziel.wiederherstellen(datei, os.path.join(o, "sicherung"))
        self.gleich_wie_quelle(ziel)

    def test_verschluesselte_sicherung_mit_passwort(self):
        sicherung.passwort_setzen(self.quelle_ordner, PASSWORT)
        ablage = TestZiel("drive")
        sicherung.sichern(self.quelle, self.quelle_ordner, ablage)
        ziel, o = self.geraet("ziel")
        sicherung.wiederherstellen(ziel, o, ablage.lesen(sicherung.liste(ablage)[0]["name"]), PASSWORT)
        self.gleich_wie_quelle(ziel)

    def test_verschluesselte_sicherung_falsches_passwort_laesst_ziel_unberuehrt(self):
        sicherung.passwort_setzen(self.quelle_ordner, PASSWORT)
        ablage = TestZiel("drive")
        sicherung.sichern(self.quelle, self.quelle_ordner, ablage)
        ziel, o = self.geraet("ziel")
        tag_mit_rueckgaengig(ziel, {"datum": EIGENER_TAG, "art": "", "ho": "3:00"})
        vorher = tage_roh(ziel)
        with self.assertRaises(Exception):
            sicherung.wiederherstellen(ziel, o, ablage.lesen(sicherung.liste(ablage)[0]["name"]), "falsch-" + PASSWORT)
        self.assertEqual(tage_roh(ziel), vorher)

    def test_sync_auf_leeres_geraet(self):
        ablage = TestZiel("drive")
        ziel, o = self.geraet("ziel")
        for ordner in (self.quelle_ordner, o):
            sicherung.passwort_setzen(ordner, PASSWORT)
        sync.synchronisieren(self.quelle, self.quelle_ordner, ablage, PASSWORT)
        r = sync.synchronisieren(ziel, o, ablage, PASSWORT)
        self.assertTrue(r["ok"], r)
        self.assertEqual(tage_roh(ziel), tage_roh(self.quelle))
        self.assertEqual(abschnitte(ziel), abschnitte(self.quelle))
        self.assertEqual(ziel.konflikte(), {})

    def test_sync_mit_geraet_mit_eigenen_daten_vereint_beide(self):
        """Ziel hat einen eigenen Tag: nach dem Sync in beide Richtungen haben beide Geräte alle Tage, keiner geht verloren."""
        ablage = TestZiel("drive")
        ziel, o = self.geraet("ziel")
        tag_mit_rueckgaengig(ziel, {"datum": EIGENER_TAG, "art": "", "ho": "3:00", "notiz": "nur am Ziel"})
        eigener = tag_roh(ziel, EIGENER_TAG)
        for ordner in (self.quelle_ordner, o):
            sicherung.passwort_setzen(ordner, PASSWORT)
        quelle_tage = tage_roh(self.quelle)
        for db, ordner in ((self.quelle, self.quelle_ordner), (ziel, o), (self.quelle, self.quelle_ordner)):
            self.assertTrue(sync.synchronisieren(db, ordner, ablage, PASSWORT)["ok"])
        self.assertEqual(tag_roh(self.quelle, EIGENER_TAG), eigener)
        self.assertEqual(tage_roh(ziel), tage_roh(self.quelle))
        self.assertEqual(sorted(quelle_tage + [eigener], key=repr), tage_roh(ziel))
        self.assertEqual((ziel.konflikte(), self.quelle.konflikte()), ({}, {}))


class RouteWiederherstellen(Grundlage):
    """POST /api/sicherung/wiederherstellen mit der Sicherung als Base64: gleicher Inhalt, und der Schutz der Route hält."""

    def setUp(self):
        """Kodiert die Sicherung der Quelle als Base64 und merkt den Zielordner."""
        super().setUp()
        self.daten = base64.b64encode(self.quelle.sicherung_bytes()).decode()
        self.ziel_ordner = os.path.join(self.wurzel, "ziel")

    def test_base64_sicherung_kommt_gleich_an(self):
        with app(self.ziel_ordner) as (aufruf, ziel):
            status, text = aufruf("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": self.daten})
            self.assertEqual(status, 200, text)
            self.assertEqual(tage_roh(ziel), tage_roh(self.quelle))
            self.assertEqual(abschnitte(ziel), abschnitte(self.quelle))

    def test_ohne_json_kopf_abgelehnt(self):
        with app(self.ziel_ordner) as (aufruf, ziel):
            status, _ = aufruf("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": self.daten}, kopf={"Content-Type": "text/plain"})
            self.assertGreaterEqual(status, 400)
            self.assertEqual(tage_roh(ziel), [])

    def test_fremde_seite_abgelehnt(self):
        with app(self.ziel_ordner) as (aufruf, ziel):
            status, _ = aufruf("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": self.daten},
                               kopf={"Content-Type": "application/json", "Origin": "http://fremd.example", "Sec-Fetch-Site": "cross-site"})
            self.assertEqual(status, 403)
            self.assertEqual(tage_roh(ziel), [])

    def test_kaputte_daten_400_ohne_echo_und_ohne_verlust(self):
        with app(self.ziel_ordner) as (aufruf, ziel):
            tag_mit_rueckgaengig(ziel, {"datum": EIGENER_TAG, "art": "", "ho": "3:00"})
            vorher = tage_roh(ziel)
            for daten in (UNSINN, base64.b64encode(b"SQLite format 3\x00 abgeschnitten").decode(), ""):
                status, text = aufruf("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
                self.assertEqual(status, 400, daten)
                self.assertNotIn("<script>", text)
                self.assertNotIn("Traceback", text)
            self.assertEqual(tage_roh(ziel), vorher)

    def test_ohne_bestaetigung_nichts_ersetzt(self):
        with app(self.ziel_ordner) as (aufruf, ziel):
            self.assertEqual(aufruf("POST", "/api/sicherung/wiederherstellen", {"daten": self.daten})[0], 400)
            self.assertEqual(tage_roh(ziel), [])


if __name__ == "__main__":
    unittest.main()
