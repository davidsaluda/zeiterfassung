# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wiederherstell-Probe nach jeder Nachtsicherung (Betrieb B2, Entscheidung des Entwicklers 14.12.2026): Die eben geschriebene Sicherung wird in eine
Wegwerf-Datenbank im Temp-Ordner eingespielt (Weg von „Wiederherstellen“), geprüft und gezählt; das Ergebnis (Zeit, ok) steht auf der Seite
Sicherung und bei einem Fehler rot in „Zu tun“. Die echte Datenbank und der Ordner „sicherung“ bleiben unberührt, Kommen und Gehen warten nicht.
Nur Wegwerf-Ordner und erfundene Tage, nie die echte Datenbank."""
import contextlib
import hashlib
import http.client
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import date
from unittest import mock

import server
from daten import db as dbmod
from daten import konfig
from kern import zutun
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402
from test_hilfe import hilfe, abschnitt  # noqa: E402

HEUTE = date(2031, 6, 18)
WARTEN_S = 30
SEITE = 4096                                               # Seitengröße von SQLite ab Werk: ab hier liegen die Tabellen


def _hash(pfad: str) -> str:
    """SHA-256 einer Datei."""
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _beschaedigen(pfad: str) -> None:
    """Überschreibt die Tabellen-Seiten der Datei mit Unsinn (Kopf bleibt, damit die Datei noch wie eine Sicherung aussieht)."""
    with open(pfad, "r+b") as f:
        f.seek(SEITE)
        f.write(b"\xab" * (os.path.getsize(pfad) - SEITE))


class Probe(unittest.TestCase):
    """tagessicherung probt die jüngste Sicherung im Hintergrund und merkt nur Zeit und Ergebnis."""

    def setUp(self):
        """Server mit eigenem Datenordner und zwei erfundenen Tagen, ohne ihn zu starten."""
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        self.httpd, self.db = server.erstellen(self.daten, 0)
        self.addCleanup(self.httpd.server_close)
        self.db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        self.db.tag_setzen(date(2031, 6, 3), 240, 240, "", "")
        self.ordner = os.path.join(self.daten, server.SICHERUNG_ORDNER)

    def _sichern_und_proben(self):
        """tagessicherung samt Probe; wartet auf das Ende der Probe."""
        faden = server.tagessicherung(self.db, self.daten)
        self.assertIsNotNone(faden)
        faden.join(WARTEN_S)
        self.assertFalse(faden.is_alive())

    def test_gute_sicherung_ok(self):
        self._sichern_und_proben()
        p = dbmod.letzte_probe(self.ordner)
        self.assertEqual(set(p), {"zeit", "ok"})
        self.assertTrue(p["ok"])
        self.assertRegex(p["zeit"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")

    def test_echte_db_und_sicherungsordner_unveraendert(self):
        server.tagessicherung(self.db, self.daten).join(WARTEN_S)
        vorher = (_hash(self.db.pfad), sorted(os.listdir(self.ordner)), [_hash(os.path.join(self.ordner, f)) for f in sorted(os.listdir(self.ordner))])
        dbmod.wiederherstell_probe(os.path.join(self.ordner, dbmod.nachtsicherungen(self.ordner)[-1]))
        nachher = (_hash(self.db.pfad), sorted(os.listdir(self.ordner)), [_hash(os.path.join(self.ordner, f)) for f in sorted(os.listdir(self.ordner))])
        self.assertEqual(vorher, nachher)
        self.assertEqual(len(self.db.tage_alle()), 2)

    def test_beschaedigte_sicherung_gemeldet_ohne_details(self):
        server.tagessicherung(self.db, self.daten).join(WARTEN_S)
        _beschaedigen(os.path.join(self.ordner, dbmod.nachtsicherungen(self.ordner)[-1]))
        echt = _hash(self.db.pfad)
        server.protokoll.zuruecksetzen()                     # gedrosselte Meldung: ein früherer Test im selben Prozess schluckte sie sonst
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            self._sichern_und_proben()                       # von heute gibt es schon eine: der Start probt die vorhandene
        self.assertFalse(dbmod.letzte_probe(self.ordner)["ok"])
        self.assertEqual(dbmod.probe_fehler(self.ordner), dbmod.letzte_probe(self.ordner)["zeit"])
        self.assertIn("Wiederherstell-Probe fehlgeschlagen:", aus.getvalue())
        self.assertNotIn(self.daten, aus.getvalue())
        self.assertEqual(_hash(self.db.pfad), echt)

    def test_alte_sicherung_ok(self):
        """Eine Sicherung im Format einer älteren Fassung (nur tag und meta) besteht die Probe: Die Umstellung beim Einspielen ist kein Fehler."""
        alt = os.path.join(self.daten, "alt.db")
        con = sqlite3.connect(alt)
        con.executescript("CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '', "
                          "notiz TEXT NOT NULL DEFAULT ''); CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL); "
                          "INSERT INTO tag VALUES ('2026-03-02', 60, 420, '', ''), ('2026-03-03', 480, 0, '', '');")
        con.close()
        dbmod.wiederherstell_probe(alt)

    def test_abweichende_zahl_ist_fehler(self):
        """Fehlen nach dem Einspielen Tage, ist die Probe gescheitert, auch wenn die Datei sonst stimmt."""
        server.tagessicherung(self.db, self.daten).join(WARTEN_S)
        pfad = os.path.join(self.ordner, dbmod.nachtsicherungen(self.ordner)[-1])
        echt = dbmod.Db._eingespielt_umstellen

        def weniger(selbst, *a):
            """Einspielen wie sonst, danach fehlt ein Tag."""
            n = echt(selbst, *a)
            with selbst._c() as c:
                c.execute("DELETE FROM tag WHERE datum='2031-06-03'")
            return n
        with mock.patch.object(dbmod.Db, "_eingespielt_umstellen", weniger), self.assertRaises(konfig.Meldung):
            dbmod.wiederherstell_probe(pfad)

    def test_gescheiterte_umstellung_ohne_wiederherstellen_im_log(self):
        """Scheitert die Umstellung in der Probe, nennt das Log kein „Wiederherstellen abgelehnt“: die echte Datenbank wurde nie ersetzt."""
        server.tagessicherung(self.db, self.daten).join(WARTEN_S)
        pfad = os.path.join(self.ordner, dbmod.nachtsicherungen(self.ordner)[-1])
        aus = io.StringIO()
        with mock.patch.object(dbmod.Db, "_eingespielt_umstellen", side_effect=sqlite3.OperationalError("kaputt")),                 contextlib.redirect_stdout(aus), self.assertRaises(konfig.Meldung):
            dbmod.wiederherstell_probe(pfad)
        self.assertNotIn("Wiederherstellen abgelehnt", aus.getvalue())

    def test_kommen_und_gehen_warten_nicht(self):
        """Die Probe läuft im eigenen Faden: Während sie hängt, kehrt tagessicherung zurück und die echte Datenbank nimmt Änderungen an."""
        frei, angefangen = threading.Event(), threading.Event()

        def haengt(pfad):
            """Hält die Probe an, bis der Test sie freigibt."""
            angefangen.set()
            frei.wait(WARTEN_S)
        with mock.patch.object(server, "wiederherstell_probe", haengt):
            faden = server.tagessicherung(self.db, self.daten)
            self.assertTrue(angefangen.wait(WARTEN_S))
            self.db.tag_setzen(date(2031, 6, 4), 0, 480, "", "")
            self.assertTrue(faden.is_alive())
            frei.set()
            faden.join(WARTEN_S)
        self.assertEqual(len(self.db.tage_alle()), 3)

    def test_ohne_sicherung_keine_probe(self):
        leer_daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, leer_daten, True)
        httpd, leer = server.erstellen(leer_daten, 0)
        self.addCleanup(httpd.server_close)
        faden = server.tagessicherung(leer, leer_daten)
        if faden:
            faden.join(WARTEN_S)
        self.assertIsNone(dbmod.letzte_probe(os.path.join(leer_daten, server.SICHERUNG_ORDNER)))

    def test_web_app_ohne_server_probt_nicht(self):
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}):
            self.assertIsNone(server.tagessicherung(self.db, self.daten))
        self.assertIsNone(dbmod.letzte_probe(self.ordner))

    def test_nacht_in_der_schleife_geprobt(self):
        """_sicherung_schleife probt auch nach der Sicherung in der Nacht."""
        naechte = iter([None, StopIteration])
        gestartet = []

        def warten(_):
            """Erste Nacht durchlassen, danach die Schleife beenden."""
            if next(naechte) is StopIteration:
                raise StopIteration
        with mock.patch.object(server, "_probe_starten", side_effect=lambda o: gestartet.append(o)), self.assertRaises(StopIteration):
            server._sicherung_schleife(self.db, self.daten, warten)
        self.assertEqual(gestartet, [self.ordner, self.ordner])


class Anzeige(unittest.TestCase):
    """GET /api/sicherung/info nennt die letzte Probe (nie in der Demo), GET /api/zutun meldet eine gescheiterte rot."""

    def setUp(self):
        """Startet einen Server mit eigenem Datenordner und einem Tag mit 8 Stunden Büro im Hintergrund."""
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        self.httpd, self.db = server.erstellen(self.daten, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        self.ordner = os.path.join(self.daten, server.SICHERUNG_ORDNER)

    def _get(self, pfad: str, kopf: dict = None) -> dict:
        """GET pfad -> JSON."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            v.request("GET", pfad, headers=kopf or {})
            return json.loads(v.getresponse().read())
        finally:
            v.close()

    def test_info_mit_guter_probe(self):
        server.tagessicherung(self.db, self.daten).join(WARTEN_S)
        self.assertEqual(self._get("/api/sicherung/info")["probe"], dbmod.letzte_probe(self.ordner))
        self.assertFalse(any(e["id"] == "sicherung-probe" for e in self._get("/api/zutun")["eintraege"]))

    def test_info_und_zutun_mit_fehler(self):
        dbmod.probe_merken(self.ordner, False)
        probe = self._get("/api/sicherung/info")["probe"]
        self.assertEqual(probe, {"zeit": dbmod.letzte_probe(self.ordner)["zeit"], "ok": False})
        eintrag = next(e for e in self._get("/api/zutun")["eintraege"] if e["id"] == "sicherung-probe")
        self.assertEqual((eintrag["stufe"], eintrag["ziel"]), ("rot", "#/sicherung"))

    def test_demo_zeigt_nichts(self):
        dbmod.probe_merken(self.ordner, False)
        self.assertIsNone(self._get("/api/sicherung/info", {"Cookie": "ho_demo=1"})["probe"])


class ZuTun(unittest.TestCase):
    """zutun: sicherung-probe rot sofort; aus mit Modul „sicherung“ oder „zutun“; kaputter Wert meldet nichts."""

    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _probe(self, stand: dict):
        """Eintrag sicherung-probe oder None."""
        return next((e for e in zutun.eintraege(self.db, HEUTE, stand) if e["id"] == "sicherung-probe"), None)

    def test_sofort_rot_mit_datum(self):
        e = self._probe({"probe_fehler": "2031-06-18T03:11"})
        self.assertEqual((e["stufe"], e["ziel"]), ("rot", "#/sicherung"))
        self.assertIn("18.06.2031", e["text"])
        self.assertIn("„Daten prüfen“", e["text"])
        self.assertNotIn("von Hand sichern", e["text"])
        self.assertNotIn("neu starten", e["text"])                     # die Probe läuft bei jedem Start und nach jeder Sicherung von selbst
        self.assertIn("Die App probt erneut beim nächsten Start und nach der nächsten Nachtsicherung.", e["text"])

    def test_seite_sicherung_mit_demselben_rat(self):
        """Die Fehlerzeile der Seite Sicherung rät dasselbe wie „Zu tun“."""
        rat = zutun.TEXT_PROBE_FEHLER.split("fehlgeschlagen: ", 1)[1]
        with open(os.path.join(os.path.dirname(__file__), "..", "app", "web", "seiten", "sicherung.js"), encoding="utf-8") as f:
            self.assertIn(rat, f.read())

    def test_design_zustand_mit_demselben_rat(self):
        """Der Zustand start/zutun-probe der Design-Prüfung zeigt den Text, den „Zu tun“ wirklich meldet."""
        rat = zutun.TEXT_PROBE_FEHLER.split("fehlgeschlagen: ", 1)[1]
        with open(os.path.join(os.path.dirname(__file__), "..", "werkzeuge", "pruefen", "zustaende", "start.mjs"), encoding="utf-8") as f:
            self.assertIn(rat, f.read())

    def test_ohne_fehler_oder_kaputt_nichts(self):
        for wert in ("", None, "kaputt"):
            with self.subTest(wert=wert):
                self.assertIsNone(self._probe({"probe_fehler": wert}))

    def test_modul_aus(self):
        for modul in ("sicherung", "zutun"):
            with self.subTest(modul=modul):
                with mock.patch.object(konfig, "fuer", return_value={**konfig.fuer(HEUTE), "module_aus": [modul]}):
                    self.assertIsNone(self._probe({"probe_fehler": "2031-06-18T03:11"}))


class Hilfe(unittest.TestCase):
    """Die Hilfe nennt die Probe, wo es eine Nachtsicherung gibt, nicht in der Web-App ohne Server."""

    def test_satz_je_fassung(self):
        for plattform, soll in (("server", True), ("desktop", True), ("android", True), ("browser", False)):
            with self.subTest(plattform=plattform):
                text = abschnitt(hilfe(plattform=plattform)["html"], "sicherung")
                self.assertIs("Probe" in text, soll)
                self.assertIs("zeigt die Seite das in Rot" in text, soll)


if __name__ == "__main__":
    unittest.main()
