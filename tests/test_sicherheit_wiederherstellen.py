# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit beim Wiederherstellen und Einspielen (aus tests/test_sicherheit.py geteilt, 16.12.2026): Sicherungen, fremde Datenbanken, Profile, Härtetests, gemerkte Einträge."""
import contextlib
import base64
import hashlib
import http.client
import json
import os
import pathlib
import tempfile
import threading
import sqlite3
import sys
import unittest
import unittest.mock
from datetime import date, datetime
from daten import sync
from daten import db as dbmod
import server
from daten import sicherung
from kern import regeln, woche
from unittest import mock
import io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
from test_sicherheit import BOESE_PROFILNAMEN, GUTES_PROFIL, INTERNES, UNGUELTIGE_PROFILTEXTE, VERSCHACHTELT  # noqa: E402  (Grundlagen und gemeinsame Werte, ohne eigene Tests)
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests import vorlage  # noqa: E402
from daten import konfig  # noqa: E402


class Wiederherstellen(unittest.TestCase):
    """Prüft das Wiederherstellen einer Sicherung, die Werkseinstellungen und das Abweisen falscher Dateien."""
    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def js(self, methode, pfad, daten=None, cookie=""):
        """Schickt Daten als JSON, wahlweise mit Cookie, und liefert Status und die gelesene JSON-Antwort."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json", "Cookie": cookie})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_nur_pruefen_ersetzt_nichts(self):
        """Debugging 16.12.2026: {"pruefen": true} prüft die Datei vor der Rückfrage. Eine fremde Datei: 400 mit dem Grund ohne interne Details;
        eine gute: 200. Beide Male bleiben die Tage und es entsteht kein Stand davor (nichts ersetzt)."""
        import base64
        from daten.db import SICHERUNG_KEINE_DB, VOR_WIEDERHERSTELLUNG
        tag = "2027-04-05"
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()          # Sicherung ohne den Tag
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag, "ho": "8:00"})[0], 200)
        davor = [x["name"] for x in self.js("GET", "/api/sicherung/liste")[1]["sicherungen"] if x["name"].startswith(VOR_WIEDERHERSTELLUNG)]
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"pruefen": True, "daten": base64.b64encode(b"%PDF-1.4 keine Sicherung").decode()})
        self.assertEqual(s, 400)
        self.assertEqual(r["fehler"], SICHERUNG_KEINE_DB)
        self.assertNotIn("Traceback", r["fehler"])
        for wert in ({"pruefen": True, "daten": daten}, {"pruefen": True, "bestaetigt": True, "daten": daten}):
            s, r = self.js("POST", "/api/sicherung/wiederherstellen", wert)
            self.assertEqual((s, r), (200, {"ok": True}))
        self.assertIn(tag, {t.datum.isoformat() for t in self.db.tage_alle()})
        nachher = [x["name"] for x in self.js("GET", "/api/sicherung/liste")[1]["sicherungen"] if x["name"].startswith(VOR_WIEDERHERSTELLUNG)]
        self.assertEqual(nachher, davor)

    def test_ohne_pruefen_und_ohne_bestaetigt_abgelehnt(self):
        """pruefen nur als echtes true: "pruefen": "ja" ersetzt nicht und prüft nicht, ohne bestaetigt bleibt es bei 400."""
        import base64
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"pruefen": "ja", "daten": daten})
        self.assertEqual(s, 400)
        self.assertIn("bestätigen", r["fehler"])

    def test_stand_davor_hoechstens_fuenf_und_der_neueste_bleibt_abrufbar(self):
        """Fund Server 25 (08.12.2026): Jedes Wiederherstellen legt einen Stand davor an; es bleiben die letzten fünf, der neueste ist abrufbar."""
        import base64
        from daten.db import KOPIEN_BEHALTEN, VOR_WIEDERHERSTELLUNG
        self.js("PUT", "/api/tag", {"datum": "2027-02-01", "ho": "8:00"})
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        for _ in range(KOPIEN_BEHALTEN + 2):
            s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
            self.assertEqual(s, 200, r)
        namen = [x["name"] for x in self.js("GET", "/api/sicherung/liste")[1]["sicherungen"] if x["name"].startswith(VOR_WIEDERHERSTELLUNG)]
        self.assertEqual(len(namen), KOPIEN_BEHALTEN)
        self.assertIn(r["davor"], namen)
        self.assertEqual(self.js("GET", "/api/sicherung/info")[1]["davor"]["name"], r["davor"])

    def test_rueckgaengig_nach_wiederherstellen_abgelaufen(self):
        """Fund F20 (12.12.2026): Ein offenes Rückgängig (etwa aus einem zweiten Tab) schreibt nach dem Wiederherstellen keine alten Tage
        in den eingespielten Bestand, sondern antwortet 410."""
        import base64
        tag = "2027-03-01"
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()          # Sicherung ohne den Tag
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag, "ho": "8:00"})[0], 200)
        s, r = self.js("PUT", "/api/tag", {"datum": tag, "ho": ""})           # leeren: „nachher“ = None wie in der Sicherung
        self.assertEqual(s, 200, r)
        self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})[0], 200)
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})[0], 410)
        self.assertNotIn(tag, {t.datum.isoformat() for t in self.db.tage_alle()})

    def test_wiederherstellen_nennt_nur_den_beginn_der_beendeten_uhr(self):
        """Fund 09.12.2026: Die Antwort nennt die beendete Uhr nur mit ihrem Beginn (keine Art, kein Pfad), danach läuft keine Uhr mehr."""
        import base64
        from datetime import datetime
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        self.db.stempel_setzen("ho", datetime(2027, 2, 1, 7, 45, 30))
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
        self.assertEqual(s, 200, r)
        self.assertEqual((sorted(r), r["uhr_beendet"]), (["davor", "ok", "tage", "uhr_beendet"], "2027-02-01T07:45:00"))
        self.assertIsNone(self.db.stempel_lesen())

    def test_ablauf(self):
        import base64
        self.js("PUT", "/api/tag", {"datum": "2027-02-01", "ho": "8:00"})
        self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 70}, "modus": "rueckwirkend"})
        s, _ = self.js("GET", "/api/monat/2027/2")
        alt = self.db.sicherung_bytes()
        self.js("PUT", "/api/tag", {"datum": "2027-02-02", "ho": "6:00"})
        self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 80}, "modus": "rueckwirkend"})
        self.assertEqual(len(self.db.tage(2027)), 2)
        daten = base64.b64encode(alt).decode()
        self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"daten": daten})[0], 400)                 # ohne Bestätigung
        self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten}, "ho_demo=1")[0], 400)
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
        self.assertEqual((s, r["tage"]), (200, 1), r)
        self.assertEqual(len(self.db.tage(2027)), 1)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["ho_grenze"], 70)                                   # Regeln kommen mit zurück
        s, m = self.js("GET", "/api/monat/2027/2")
        self.assertEqual([z["ho"] for z in m["tage"] if z["datum"] == "2027-02-02"], [""])                           # kein alter Stand aus dem Zwischenspeicher
        # der Stand davor lässt sich herunterladen (nur diese Dateien, keine Pfade, nicht im Demo-Modus)
        info = self.js("GET", "/api/sicherung/info")[1]
        self.assertEqual(info["davor"]["name"], r["davor"])
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/api/sicherung/davor/" + r["davor"])
        antwort = c.getresponse()
        roh = antwort.read()
        c.close()
        self.assertEqual(antwort.status, 200)
        self.assertTrue(roh.startswith(b"SQLite format 3"))
        self.assertIn("attachment", antwort.getheader("Content-Disposition"))
        for name in ("zeiterfassung.db", "..%2Fzeiterfassung.db", "vor-wiederherstellung-x.db", "vor-wiederherstellung-2000-01-01_000000.db", "../" + r["davor"]):
            self.assertEqual(self.js("GET", "/api/sicherung/davor/" + name)[0], 404, name)
        self.assertEqual(self.js("GET", "/api/sicherung/davor/" + r["davor"], None, "ho_demo=1")[0], 404)
        # der Stand davor liegt als Sicherung auf dem Server und lässt sich wieder einspielen
        s, l = self.js("GET", "/api/sicherung/liste")
        self.assertEqual(l["sicherungen"][0]["name"], r["davor"])
        s, r2 = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": r["davor"]})
        self.assertEqual((s, r2["tage"]), (200, 2), r2)
        self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 80}, "modus": "rueckwirkend"})

    def test_wiederhergestellter_stand_gilt_als_neuester(self):
        """Sync-Fund 5: Nach dem Wiederherstellen trägt ein später angelegter Tag eine Löschmarke mit neuer eigener Fassung, damit das nächste
        Synchronisieren ihn nicht von einem anderen Gerät zurückholt."""
        import base64
        self.js("PUT", "/api/tag", {"datum": "2027-04-01", "ho": "8:00"})
        vorher = self.db.saetze()
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        self.js("PUT", "/api/tag", {"datum": "2027-04-02", "ho": "6:00"})
        self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})[0], 200)
        nachher = self.db.saetze()
        self.assertTrue(nachher[("tag", "2027-04-02")]["geloescht"])
        eigen = lambda s, k: s[k]["fassung"].get(self.db.geraet, 0)
        self.assertGreater(eigen(nachher, ("tag", "2027-04-01")), eigen(vorher, ("tag", "2027-04-01")))

    def test_werkseinstellungen(self):
        """Alles auf Anfang: nur mit Bestätigung, nicht im Demo-Modus; der Stand davor wird gesichert und lässt sich wieder einspielen."""
        self.js("PUT", "/api/tag", {"datum": "2027-03-01", "ho": "8:00"})
        self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 70}, "modus": "rueckwirkend"})
        self.assertEqual(self.js("POST", "/api/werkseinstellungen", {})[0], 400)                                      # ohne Bestätigung
        self.assertEqual(self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True}, "ho_demo=1")[0], 400)
        vorher = len(self.db.tage(2027))                                                                                # andere Tests der Klasse teilen den Dienst
        self.assertGreaterEqual(vorher, 1)
        s, r = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual((s, r["tage"]), (200, 0), r)
        self.assertEqual(len(self.db.tage(2027)), 0)
        self.assertEqual([k for k, s in self.db.saetze().items() if s["geloescht"]], [])                             # keine Löschmarken für andere Geräte (Sync-Fund 5)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["ho_grenze"], 80)                                   # Regeln wieder Voreinstellung
        s, m = self.js("GET", "/api/monat/2027/3")
        self.assertEqual([z["ho"] for z in m["tage"] if z["datum"] == "2027-03-01"], [""])                           # nichts aus dem Zwischenspeicher
        s, r2 = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": r["davor"]})
        self.assertEqual(s, 200, r2)
        self.assertEqual(len(self.db.tage(2027)), vorher)
        self.assertEqual(self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})[0], 200)                    # Regeln wieder Voreinstellung für die folgenden Tests

    def test_falsche_dateien(self):
        import base64
        import sqlite3
        vorher = len(self.db.tage_alle())
        for roh in (b"kein sqlite", b"SQLite format 3\x00" + b"\x00" * 200):
            s, d = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(roh).decode()})
            self.assertEqual(s, 400, d)
        fremd = os.path.join(tempfile.mkdtemp(), "fremd.db")
        con = sqlite3.connect(fremd)
        con.executescript("CREATE TABLE tag (datum TEXT, ho INT, dst INT, art TEXT, notiz TEXT); CREATE TABLE meta (k TEXT, v TEXT); CREATE TABLE x (a); "
                          "CREATE TRIGGER boese AFTER INSERT ON tag BEGIN DELETE FROM meta; END;")
        con.commit()
        con.close()
        s, d = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(pathlib.Path(fremd).read_bytes()).decode()})
        self.assertEqual(s, 400, d)
        unmoeglich = os.path.join(tempfile.mkdtemp(), "unmoeglich.db")            # richtige Tabellen, aber ein Tag mit 25 Stunden
        con = sqlite3.connect(unmoeglich)
        con.executescript("CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INT, dst INT, art TEXT, notiz TEXT); CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL); "
                          "INSERT INTO tag VALUES ('2027-03-01', 900, 600, '', '');")
        con.commit()
        con.close()
        s, d = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(pathlib.Path(unmoeglich).read_bytes()).decode()})
        self.assertEqual((s, d["fehler"]), (400, "Die Sicherung enthält einen ungültigen Tag (01.03.2027)"))
        for name in ("../zeiterfassung.db", "gibt-es-nicht.db", "/etc/passwd"):
            self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": name})[0], 400)
        self.assertEqual(len(self.db.tage_alle()), vorher)


class WiederherstellenFremderAufbau(unittest.TestCase):
    """Debugging 29.11.2026: Sicherung mit den Tabellennamen der App, aber fremdem Aufbau (ohne Schlüssel, eigene Regeln), über beide Routen
    (.db und verschlüsselt): 400 mit einem Text ohne Technik, Bestand unverändert. Eigener Dienst, weil das Wiederherstellen den Bestand ersetzt."""

    def setUp(self):
        """Startet einen Server mit einem Tag als Bestand und senkt die Schlüssel-Runden."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.db.tag_setzen(date(2031, 2, 3), 480, 0, "", "Bestand")
        runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)

    def senden(self, pfad: str, daten: dict):
        """POST mit JSON-Kopf an den eigenen Dienst: (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        try:
            c.request("POST", pfad, body=json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode()
        finally:
            c.close()

    def test_verschluesselt_nur_pruefen(self):
        """Debugging 16.12.2026: {"pruefen": true} an /api/handysicherung/wiederherstellen prüft vor der Rückfrage nur den Kopf und ob ein Passwort
        nötig ist (ohne Entschlüsseln, ohne Ersetzen): falsche Datei 400 mit KEINE_SICHERUNG, fremder Schlüssel ohne Passwort 400 PASSWORT_NOETIG,
        mit Passwort 200. Der Bestand bleibt."""
        salz = bytes(16)
        zsich = sicherung.packen(b"SQLite format 3\x00", "sqlite", sicherung.schluessel_ableiten("pruef-passwort-1", salz, sicherung.RUNDEN_MIN), salz, sicherung.RUNDEN_MIN)
        b64 = lambda roh: base64.b64encode(roh).decode()      # noqa: E731
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}):
            faelle = [({"pruefen": True, "daten": b64(b"%PDF-1.4 keine Sicherung"), "passwort": "x"}, 400, sicherung.KEINE_SICHERUNG),
                      ({"pruefen": True, "daten": b64(zsich), "passwort": ""}, 400, sicherung.PASSWORT_NOETIG),
                      ({"pruefen": True, "daten": b64(zsich), "passwort": "pruef-passwort-1"}, 200, None)]
            for daten, status, text in faelle:
                with self.subTest(status=status, text=text):
                    s, antwort = self.senden("/api/handysicherung/wiederherstellen", daten)
                    self.assertEqual(s, status, antwort)
                    self.assertEqual(json.loads(antwort).get("fehler"), text)
        self.assertEqual([(t.datum, t.notiz) for t in self.db.tage_alle()], [(date(2031, 2, 3), "Bestand")])

    def test_beide_routen_lehnen_ab(self):
        import test_wiederherstellen_debug as w
        with tempfile.TemporaryDirectory() as t:
            vorher = w.tabellen(self.db.pfad)
            for name, sql in w.FREMDER_AUFBAU.items():
                pfad = os.path.join(t, f"{len(name)}-{abs(hash(name))}.db")
                con = sqlite3.connect(pfad)
                con.executescript(sql)
                con.commit()
                con.close()
                with open(pfad, "rb") as f:
                    roh = f.read()
                salz = bytes(16)
                zsich = sicherung.packen(roh, "sqlite", sicherung.schluessel_ableiten(w.PASSWORT, salz, sicherung.RUNDEN_MIN), salz, sicherung.RUNDEN_MIN)
                with self.subTest(fall=name):
                    s, antwort = self.senden("/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(roh).decode()})
                    self.assertEqual((s, json.loads(antwort)["fehler"]), (400, dbmod.SICHERUNG_FREMD))
                    with mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}):
                        s, antwort = self.senden("/api/handysicherung/wiederherstellen",
                                                 {"bestaetigt": True, "daten": base64.b64encode(zsich).decode(), "passwort": w.PASSWORT})
                    self.assertEqual((s, json.loads(antwort)["fehler"]), (400, dbmod.SICHERUNG_FREMD))
                    for wort in ("sqlite", "Traceback", "constraint", "CHECK", "PRIMARY"):
                        self.assertNotIn(wort, antwort)
            self.assertEqual(w.tabellen(self.db.pfad), vorher)


class ProfileBeimWiederherstellen(unittest.TestCase):
    """Review 18.11.2026: eigene Profile als S\u00e4tze \u201eprofil:<Name>\u201c in einer eingespielten Sicherung; b\u00f6sartige Schl\u00fcssel und Inhalte
    werden abgelehnt (400, Daten unver\u00e4ndert) oder sauber umgestellt, nie ein interner Fehler."""

    @classmethod
    def setUpClass(cls):
        """Eigener Dienst mit eigener Temp-Datenbank und einem Tag (die echten Daten bleiben unber\u00fchrt)."""
        vorlage.server_klasse_starten(cls)
        cls.db.tag_setzen(date(2027, 4, 1), ho=480, dst=0, art="", notiz="")

    @classmethod
    def tearDownClass(cls):
        """Dienst anhalten."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def anfrage(self, methode, pfad, daten=None):
        """Anfrage an den Dienst -> (Status, Kopfzeilen, Rohantwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r, r.read()
        finally:
            c.close()

    def einspielen(self, *aenderungen):
        """Kopie des heutigen Stands, darin die SQL-\u00c4nderungen (Befehl, Parameter), als Sicherung einspielen -> (Status, Antwort)."""
        import base64
        import sqlite3
        pfad = os.path.join(tempfile.mkdtemp(), "boese.db")
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        con = sqlite3.connect(pfad)
        for sql, werte in aenderungen:
            con.execute(sql, werte)
        con.commit()
        con.close()
        s, _, roh = self.anfrage("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(pathlib.Path(pfad).read_bytes()).decode()})
        return s, json.loads(roh)

    def sicherungen(self):
        """Dateien im Sicherungsordner (ein abgelehntes Einspielen legt keinen \u201eStand davor\u201c an)."""
        ordner = os.path.join(self.ordner, "sicherung")
        return sorted(os.listdir(ordner)) if os.path.isdir(ordner) else []

    def assert_abgelehnt(self, *aenderungen):
        """Einspielen wird mit 400 und einer Meldung ohne interne Details abgelehnt; Tage, Einstellungen und Sicherungsordner bleiben unver\u00e4ndert."""
        vorher = (self.db.tage_alle(), self.db.meta_mit(""), self.sicherungen())
        s, d = self.einspielen(*aenderungen)
        self.assertEqual(s, 400, (aenderungen, d))
        for wort in (*INTERNES, self.ordner):
            self.assertNotIn(wort, d["fehler"])
        self.assertEqual((self.db.tage_alle(), self.db.meta_mit(""), self.sicherungen()), vorher)

    def profile(self):
        """Namen der Profile, die die Oberfl\u00e4che zeigt (der Abruf darf nie scheitern)."""
        s, _, roh = self.anfrage("GET", "/api/profile")
        self.assertEqual(s, 200, roh[:200])
        return [p["name"] for p in json.loads(roh)["profile"]]

    @staticmethod
    def meta(k, v):
        """SQL-\u00c4nderung: Einstellung k mit Text v in die Sicherung schreiben."""
        return "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, v)

    @staticmethod
    def stand(schluessel):
        """SQL-\u00c4nderung: Protokolleintrag einer Einstellung in die Sicherung schreiben."""
        return "INSERT OR REPLACE INTO stand (art, schluessel, zeit, geraet, fassung, geloescht) VALUES ('meta', ?, '', 'b', '{\"b\": 1}', 0)", (schluessel,)

    def test_gueltiges_profil_kommt_mit(self):
        """Gegenprobe: Ein g\u00fcltiges eigenes Profil wird eingespielt und angezeigt."""
        s, d = self.einspielen(self.meta("profil:Gut", GUTES_PROFIL), self.stand("profil:Gut"))
        self.assertEqual(s, 200, d)
        self.assertIn("Gut", self.profile())

    def test_boese_namen_im_protokoll_abgelehnt(self):
        """Ein Protokolleintrag \u201eprofil:<Name>\u201c mit Steuerzeichen, Spitzklammern, 200 Zeichen oder leerem Namen: ganze Sicherung abgelehnt."""
        for name in BOESE_PROFILNAMEN:
            with self.subTest(name=name[:20]):
                self.assert_abgelehnt(self.stand("profil:" + name))

    def test_boese_namen_als_einstellung_abgelehnt(self):
        """Eine Einstellung \u201eprofil:<Name>\u201c mit ung\u00fcltigem Namen bliebe sonst unsichtbar liegen: ganze Sicherung abgelehnt."""
        for name in BOESE_PROFILNAMEN:
            with self.subTest(name=name[:20]):
                self.assert_abgelehnt(self.meta("profil:" + name, GUTES_PROFIL))

    def test_ungueltiger_profiltext_abgelehnt(self):
        """G\u00fcltiger Name, aber kein Profil (kein JSON, zu tief verschachtelt, falscher Akzent, zu gro\u00df): abgelehnt statt sp\u00e4ter 500."""
        for text in UNGUELTIGE_PROFILTEXTE:
            with self.subTest(text=text[:20]):
                self.assert_abgelehnt(self.meta("profil:Boese", text))

    def test_verschachtelter_schalter_abgelehnt(self):
        """Ein/Aus der Profile zu tief verschachtelt: abgelehnt, sonst scheitert danach jeder Abruf der Profile."""
        self.assert_abgelehnt(self.meta("profile_aktiv", VERSCHACHTELT))
        self.profile()

    def test_unicode_namen_ohne_folgen(self):
        """Pfad- und Formatzeichen im Namen (U+202E, „../“, Backslash, nur Punkte, Rand-Leerzeichen) lehnt das Wiederherstellen seit 18.11.2026 ab
        (strengere Profilnamen); erlaubte Namen mit Umlauten ergeben beim Export einen reinen ASCII-Dateinamen."""
        for falsch in ("\u202eexe.txt", "../../etc", "a\\b", "...", " Rand", "a\U000e0041"):
            s, d = self.einspielen(self.meta("profil:" + falsch, GUTES_PROFIL))
            self.assertEqual(s, 400, falsch)
            self.assertNotIn(falsch, self.profile())
        namen = ("Müller und Co. Ä", "a..b")
        s, d = self.einspielen(*(self.meta("profil:" + n, GUTES_PROFIL) for n in namen))
        self.assertEqual(s, 200, d)
        liste = self.profile()
        for n in namen:
            nr = liste.index(n)
            s, r, roh = self.anfrage("GET", f"/api/profile/{nr}.json")
            self.assertEqual(s, 200)
            datei = r.getheader("Content-Disposition")
            self.assertTrue(datei.isascii() and "/" not in datei and "\\" not in datei and ".." not in datei, datei)
            self.assertEqual(json.loads(roh)["name"], n)

    def test_alter_sammelsatz_wird_umgestellt(self):
        """Sicherung vom 18.11.2026 mit dem Sammelsatz \u201eprofile\u201c: je g\u00fcltiges Profil ein Satz, ung\u00fcltige Namen und Eintr\u00e4ge fallen weg, der Sammelsatz verschwindet."""
        alt = json.dumps({"Alt": json.loads(GUTES_PROFIL), "a<b": json.loads(GUTES_PROFIL), "a\nb": json.loads(GUTES_PROFIL), "Zahl": 5})
        s, d = self.einspielen(self.meta("profile", alt), self.stand("profile"))
        self.assertEqual(s, 200, d)
        self.assertIsNone(self.db.meta_lesen("profile"))
        self.assertNotIn(("meta", "profile"), self.db.saetze())
        eigene = {k for k in self.db.meta_mit("profil:")}
        self.assertIn("profil:Alt", eigene)
        self.assertFalse({"profil:a<b", "profil:a\nb", "profil:Zahl"} & eigene)
        self.assertIn("Alt", self.profile())

    def test_verwaister_schalter_beim_einspielen(self):
        """Sicherung mit Ein/Aus für ein Profil, das es nicht mehr gibt (z. B. umbenannt): Einspielen klappt, nur dieser Schalter fällt weg."""
        from daten.profil_buero_homeoffice import NAME
        s, d = self.einspielen(self.meta("profile_aktiv", json.dumps({"Altes Profil": False, NAME: False})))
        self.assertEqual(s, 200, d)
        self.assertNotIn("Altes Profil", self.profile())
        self.assertEqual(json.loads(self.db.meta_lesen("profile_aktiv")), {NAME: False})
        self.einspielen(self.meta("profile_aktiv", "{}"))

    def test_kaputter_sammelsatz_bleibt_liegen(self):
        """Unlesbarer Sammelsatz (kein JSON, zu tief verschachtelt, keine Liste von Profilen): Einspielen klappt, der Text bleibt unter \u201eprofile_unlesbar\u201c."""
        for roh in ("kein json", VERSCHACHTELT, "[1]"):
            with self.subTest(roh=roh[:20]):
                s, d = self.einspielen(self.meta("profile", roh), self.stand("profile"))
                self.assertEqual(s, 200, d)
                self.assertEqual(self.db.meta_lesen("profile_unlesbar"), roh)
                self.assertIsNone(self.db.meta_lesen("profile"))
                self.profile()


class DienstbefreiungEingaenge(unittest.TestCase):
    """Feld befreit (Minuten stundenweise Dienstbefreiung, 09.12.2026) aus Sync und Sicherung: nur ganze Zahl 0 bis 24 Stunden."""
    TAG = {"ho": 0, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0}

    def test_sync_lehnt_falsche_werte_ab(self):
        for w in (-1, 1441, True, 1.5, "60", None, [60]):
            with self.subTest(w=w), self.assertRaises(ValueError):
                sync._wert_tag("2025-06-04", {**self.TAG, "befreit": w})

    def test_sicherung_lehnt_falsche_werte_ab(self):
        for w in (-1, 1441, True, 1.5, "60"):
            with self.subTest(w=w):
                self.assertFalse(dbmod._tag_gueltig({**self.TAG, "befreit": w}))

    def test_alte_sicherung_ohne_feld_gilt(self):
        self.assertTrue(dbmod._tag_gueltig(self.TAG))
        self.assertTrue(dbmod._tag_gueltig({**self.TAG, "befreit": 120}))
        self.assertTrue(dbmod._tag_gueltig({**self.TAG, "art": "dienstbefreiung_tag"}))
        self.assertFalse(dbmod._tag_gueltig({**self.TAG, "art": "dienstbefreiung_tag", "dst": 60}))

    def test_route_grenze_nur_beim_erhoehen_gelockert(self):
        """PUT /api/tag: unverändert mitgeschickte Dienstbefreiung über der Grenze geht durch (Rechenkern kappt), mehr als gespeichert nur bis zur Grenze."""
        from routen import routen_zeiten as rz
        from tests.vorlage import standard_db
        db, tag = standard_db(self), {"datum": "2025-06-04", "art": ""}
        rz.tag_speichern(db, {**tag, "dst": "06:00", "befreit": "02:00"})
        rz.tag_speichern(db, {**tag, "dst": "08:00", "befreit": "02:00"})
        for befreit in ("02:01", "24:00"):
            with self.subTest(befreit=befreit), self.assertRaises(rz.Fehler):
                rz.tag_speichern(db, {**tag, "dst": "08:00", "befreit": befreit})
        self.assertEqual(db.tage_alle()[0].befreit, 120)
        self.assertEqual(woche.saldo_tag(date(2025, 6, 4), db.tage_alle()[0], [], []), 0)


class WiederherstellProbeSicher(unittest.TestCase):
    """Betrieb B2: Die Wiederherstell-Probe nach der Sicherung führt untergeschobenes SQL nie aus, fasst echte Datenbank und Ordner „sicherung“
    nicht an und nennt in Log und Antwort keine Pfade oder Interna."""

    def test_untergeschobener_trigger_abgelehnt_ohne_spuren(self):
        with tempfile.TemporaryDirectory() as t:
            httpd, d = server.erstellen(t, 0)
            self.addCleanup(httpd.server_close)
            d.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
            ordner = os.path.join(t, server.SICHERUNG_ORDNER)
            server.tagessicherung(d, t).join(30)
            pfad = os.path.join(ordner, dbmod.nachtsicherungen(ordner)[-1])
            con = sqlite3.connect(pfad)
            con.execute("CREATE TRIGGER boese AFTER INSERT ON meta BEGIN DELETE FROM tag; END")
            con.commit()
            con.close()
            with open(d.pfad, "rb") as f:
                echt = hashlib.sha256(f.read()).hexdigest()
            vorher = sorted(os.listdir(ordner))
            aus = io.StringIO()
            with contextlib.redirect_stdout(aus):
                server._probe_versuchen(ordner)
            self.assertFalse(dbmod.letzte_probe(ordner)["ok"])
            self.assertEqual(set(dbmod.letzte_probe(ordner)), {"zeit", "ok"})
            self.assertEqual(sorted(os.listdir(ordner)), vorher)
            with open(d.pfad, "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), echt)
            self.assertNotIn(t, aus.getvalue())
            self.assertNotIn("boese", aus.getvalue())


class AlteSicherungMitVermerk(unittest.TestCase):
    """Sicherung einer alten Version mit den Spalten vermerk und geprueft (bis 26.11.2026), auch mit Werten, die sie nie schrieb: Wiederherstellen
    nimmt sie still an, der Tag kommt ohne Vermerk an, die Antwort nennt nichts davon (eigener Dienst: das Wiederherstellen ersetzt den Bestand)."""

    def setUp(self):
        """Startet einen Server mit leerem Datenordner im Hintergrund."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def test_wiederherstellen_mit_alten_vermerk_spalten(self):
        with tempfile.TemporaryDirectory() as t:
            pfad = os.path.join(t, "s.db")
            dbmod.Db(pfad).tag_setzen(date(2031, 2, 3), 480, 0, "", "")
            con = sqlite3.connect(pfad)
            con.execute("ALTER TABLE tag ADD COLUMN vermerk TEXT NOT NULL DEFAULT ''")
            con.execute("ALTER TABLE tag ADD COLUMN geprueft INTEGER NOT NULL DEFAULT 0")
            con.execute("UPDATE tag SET vermerk=?, geprueft=?", ("<script>x</script>", 2))
            con.commit()
            con.close()
            with open(pfad, "rb") as f:
                daten = base64.b64encode(f.read()).decode()
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request("POST", "/api/sicherung/wiederherstellen", body=json.dumps({"bestaetigt": True, "daten": daten}).encode(), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            s, antwort = r.status, r.read().decode()
        finally:
            c.close()
        self.assertEqual(s, 200, antwort)
        self.assertNotIn("script", antwort)
        self.assertEqual([(t.datum.isoformat(), t.ho) for t in self.db.tage_alle()], [("2031-02-03", 480)])


class AnsparenAutoWiederherstellen(unittest.TestCase):
    """„ansparen_auto_<Vorjahr>“ wandert seit Format 5 im Sync mit (Phase 2, Schuld B): Wiederherstellen prüft ihn mit derselben Regel
    (db.meta_eintrag_gueltig), sonst brächte eine Sicherung einen Wert, den die anderen Geräte in der Synchronisierung ablehnen."""

    def test_nur_endliche_zahl_in_den_grenzen(self):
        """Gültig: Zahl in ±URLAUB_MAX; ungültig: Text, nan, inf, zu groß."""
        for wert, gueltig in (("7", True), ("6.5", True), ("-2", True), ("0", True), ("kaputt", False), ("nan", False), ("inf", False),
                              ("-inf", False), ("100000", False), ("", False)):
            with self.subTest(wert=wert):
                self.assertEqual(dbmod._meta_gueltig({"k": "ansparen_auto_2027", "v": wert}), gueltig)


class StartstandKontenGrenze(unittest.TestCase):
    """Debug-Lauf 20.12.2026 (Server-Tiefe): Der Startstand von Gleitzeit- und Freizeitkonto aus einer Sicherung oder vom Sync ist eine ganze Zahl in
    ASCII-Ziffern mit endlichem Betrag (db_pruefung.START_MIN_MAX); sonst zeigte das Konto Millionen Stunden oder rechnete mit Ziffern anderer Schriften."""

    GUT = ("0", "-90", "59999", "-59999", "1000000")
    SCHLECHT = ("", "kaputt", "1.5", "٣", "１２", "1" * 4000, "-" + "9" * 30, "1000000001", " 5", "+5")

    def test_sicherung_nur_endliche_ascii_zahl(self):
        """Wiederherstellen: beide Konten mit denselben Grenzen."""
        for k in ("gleitzeit_start_min", "freizeit_start_min"):
            for wert, gueltig in [(w, True) for w in self.GUT] + [(w, False) for w in self.SCHLECHT]:
                with self.subTest(k=k, wert=wert[:12]):
                    self.assertEqual(dbmod._meta_gueltig({"k": k, "v": wert}), gueltig)

    def test_sync_nimmt_dieselben_werte(self):
        """Synchronisieren: dieselbe Regel (sonst brächte eine Sicherung einen Wert, den die anderen Geräte ablehnen)."""
        for k in ("gleitzeit_start_min", "freizeit_start_min"):
            for wert in self.GUT:
                with self.subTest(k=k, wert=wert):
                    self.assertEqual(sync._wert_meta(k, {"v": wert}), {"v": wert})
            for wert in self.SCHLECHT:
                with self.subTest(k=k, wert=wert[:12]), self.assertRaises(ValueError):
                    sync._wert_meta(k, {"v": wert})


class FremdeDatenbank(unittest.TestCase):
    """Eingangsprüfung jeder fremden Datenbank-Datei vor dem Einspielen (Schutz vor Lücken in SQLite, die virtuelle Tabellen oder eigenes SQL brauchen):
    Prüfung in einer Wegwerf-Kopie mit trusted_schema=OFF, Aufbau vor integrity_check; abgelehnt wird alles, was die App nicht selbst anlegt."""

    def setUp(self):
        """Legt eine Datenbank mit einem Tag und einen Sicherungsordner im Temp-Ordner an."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.db = dbmod.Db(os.path.join(self.t.name, "zeiterfassung.db"))
        self.db.tag_setzen(date(2027, 3, 1), 480, 0, "", "")
        self.ordner = os.path.join(self.t.name, "sicherung")

    def datei(self, name: str, sql: str = "") -> str:
        """Kopie des heutigen Bestands, danach „sql“ ausgeführt."""
        pfad = os.path.join(self.t.name, name)
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        con = sqlite3.connect(pfad)
        con.executescript(sql)
        con.close()
        return pfad

    def untergeschoben(self, name: str, sql_text: str) -> str:
        """Virtuelle Tabelle mit erlaubtem Namen (stempel) ohne Schattentabellen, direkt in sqlite_master geschrieben."""
        pfad = self.datei(name, "DROP TABLE stempel;")
        con = sqlite3.connect(pfad)
        con.execute("PRAGMA writable_schema=ON")
        con.execute("INSERT INTO sqlite_master VALUES ('table', 'stempel', 'stempel', 0, ?)", (sql_text,))
        con.commit()
        con.close()
        return pfad

    def abgelehnt(self, pfad: str, meldung: str = None) -> None:
        """Wiederherstellen scheitert mit einer Meldung, der Bestand bleibt und es entsteht keine Kopie „vor-wiederherstellung“."""
        with self.assertRaises(dbmod.konfig.Meldung) as f:
            self.db.wiederherstellen(pfad, self.ordner)
        if meldung:
            self.assertEqual(str(f.exception), meldung)
        self.assertEqual([t.datum for t in self.db.tage_alle()], [date(2027, 3, 1)])
        self.assertFalse(os.path.isdir(self.ordner) and os.listdir(self.ordner))

    def test_trigger_sicht_fremde_tabelle(self):
        for name, sql in (("trigger", "CREATE TRIGGER t AFTER INSERT ON tag BEGIN DELETE FROM meta; END;"), ("sicht", "CREATE VIEW v AS SELECT * FROM tag;"),
                          ("fremd", "CREATE TABLE x (a);"), ("fts5", "CREATE VIRTUAL TABLE suche USING fts5(a);"),
                          ("rtree", "CREATE VIRTUAL TABLE raum USING rtree(id, x0, x1);")):
            with self.subTest(name):
                self.abgelehnt(self.datei(name + ".db", sql), dbmod.SICHERUNG_FREMD)

    def test_virtuelle_tabelle_mit_erlaubtem_namen(self):
        for i, sql in enumerate(("CREATE VIRTUAL TABLE stempel USING fts5(a)", "CREATE/**/VIRTUAL TABLE stempel USING nichtda(a)",
                                 "create virtual table \"stempel\" using rtree(id, x0, x1)")):
            with self.subTest(sql):
                self.abgelehnt(self.untergeschoben(f"v{i}.db", sql), dbmod.SICHERUNG_FREMD)

    def test_kaputte_seite_und_falscher_kopf(self):
        kaputt = self.datei("kaputt.db", "CREATE TABLE IF NOT EXISTS tag (datum TEXT);" + "".join(
            f"INSERT INTO tag (datum, ho) VALUES ('2026-{m:02d}-{t:02d}', 60);" for m in range(1, 13) for t in range(2, 28)))
        with open(kaputt, "r+b") as f:
            seite = int.from_bytes(pathlib.Path(kaputt).read_bytes()[16:18], "big")
            f.seek(seite + 8)                                    # Kopf der zweiten Seite überschrieben
            f.write(b"\xff" * 64)
        self.abgelehnt(kaputt)
        kopf = self.datei("kopf.db")
        with open(kopf, "r+b") as f:
            f.write(b"SQLite format 2\x00")
        self.abgelehnt(kopf, dbmod.SICHERUNG_KEINE_DB)

    def test_zu_gross(self):
        from daten import db_pruefung
        pfad = self.datei("gross.db")
        with mock.patch.object(db_pruefung, "SICHERUNG_MAX", os.path.getsize(pfad) - 1):
            self.abgelehnt(pfad, dbmod.SICHERUNG_ZU_GROSS)

    def test_pruefung_in_kopie_mit_trusted_schema_aus(self):
        """Erste Anweisung trusted_schema=OFF, sqlite_master vor integrity_check, und die Quelle selbst öffnet die App nie (eingespielt wird die geprüfte Kopie)."""
        quelle, verbinden, anweisungen = self.datei("gut.db"), sqlite3.connect, []

        def mitschreiben(pfad, *a, **k):
            """Öffnet die Verbindung wie echt und schreibt jede SQL-Anweisung je Datei mit."""
            con = verbinden(pfad, *a, **k)
            liste = []
            anweisungen.append((os.path.abspath(pfad), liste))
            con.set_trace_callback(liste.append)
            return con
        with mock.patch.object(dbmod.sqlite3, "connect", mitschreiben):
            self.db.wiederherstellen(quelle, self.ordner)
        self.assertNotIn(os.path.abspath(quelle), [p for p, _ in anweisungen])
        pruefung = next(l for _, l in anweisungen if any("integrity_check" in s for s in l))
        self.assertEqual(pruefung[0], "PRAGMA trusted_schema=OFF")
        self.assertLess(next(i for i, s in enumerate(pruefung) if "sqlite_master" in s), next(i for i, s in enumerate(pruefung) if "integrity_check" in s))

    def aufbau(self, pfad: str) -> set:
        """_pruefe_aufbau allein auf der Datei (ohne die späteren Prüfungen der Form). Rückgabe: Tabellennamen."""
        con = sqlite3.connect(pfad)
        try:
            return dbmod._pruefe_aufbau(con)
        finally:
            con.close()

    def test_fremder_index_schon_im_aufbau_abgelehnt(self):
        """Härtung F4: _pruefe_aufbau nimmt nur die Indizes, die die App selbst anlegt (Name, Tabelle und SQL wie in einer frischen Datei),
        nicht erst _form_fremd. Auch ein eigener Index, der in sqlite_master einer anderen Tabelle zugeschrieben ist, ist fremd."""
        for name, sql in (("einfach", "CREATE INDEX i ON tag(ho);"), ("eindeutig", "CREATE UNIQUE INDEX u ON meta(v);"),
                          ("ausdruck", "CREATE INDEX a ON tag(lower(notiz));"), ("teil", "CREATE INDEX p ON tag(ho) WHERE ho > 0;")):
            with self.subTest(name):
                pfad = self.datei(name + ".db", sql)
                with self.assertRaises(dbmod.konfig.Meldung) as f:
                    self.aufbau(pfad)
                self.assertEqual(str(f.exception), dbmod.SICHERUNG_FREMD)
                self.abgelehnt(pfad, dbmod.SICHERUNG_FREMD)
        pfad = self.datei("fremde_tabelle.db")
        con = sqlite3.connect(pfad)
        con.execute("PRAGMA writable_schema=ON")
        con.execute("UPDATE sqlite_master SET tbl_name = 'meta' WHERE name = 'sqlite_autoindex_tag_1'")
        con.commit()
        con.close()
        with self.assertRaises(dbmod.konfig.Meldung):
            self.aufbau(pfad)

    def test_alte_sicherungen_bleiben_lesbar(self):
        from tests.test_altstand import SICHERUNG_1825, entschluesselt
        from tests.test_daten_kern import alte_db
        minimal = os.path.join(self.t.name, "minimal.db")
        con = sqlite3.connect(minimal)
        con.executescript("CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INT, dst INT, art TEXT, notiz TEXT); CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);"
                          "INSERT INTO tag VALUES ('2025-01-02', 480, 0, '', '');")
        con.close()
        v1825 = os.path.join(self.t.name, "v1825.db")
        with open(v1825, "wb") as f:
            f.write(entschluesselt(SICHERUNG_1825)[1])
        for pfad in (minimal, alte_db(os.path.join(self.t.name, "alt.db"), "INSERT INTO tag (datum, ho) VALUES ('2025-06-16', 480);"), v1825, self.datei("heute.db")):
            with self.subTest(os.path.basename(pfad)):
                self.assertIn("tag", self.aufbau(pfad))
                self.assertGreaterEqual(self.db.wiederherstellen(pfad, self.ordner)["tage"], 1)


class HuelleTiefVerschachtelt(unittest.TestCase):
    """Härtetest 22.11.2026 (Zufallsdaten): Eine richtig verschlüsselte Datei, deren Kopf-JSON zu tief verschachtelt ist, ergab RecursionError
    statt SicherungFehler. Im Sync fängt die Schleife nur SicherungFehler und SyncFehler: Eine solche Datei eines Partners brach den ganzen Lauf ab."""

    def test_tiefer_kopf_ist_beschaedigt(self):
        """auspacken meldet SicherungFehler(BESCHAEDIGT), keine andere Ausnahme."""
        import struct
        import zlib
        from daten import aes
        salz, einmal = bytes(range(16)), bytes(16)
        k = sicherung.schluessel_ableiten("probe-passwort", salz, sicherung.RUNDEN_MIN)
        kopf = sicherung.KOPF.pack(sicherung.KENNUNG, sicherung.FORMAT, sicherung.ABLEITUNG_PBKDF2, sicherung.RUNDEN_MIN, salz, einmal, sicherung._probe(k, salz))
        tief = b"[" * 200_000
        roh = kopf + aes.verschluesseln(k[:aes.SCHLUESSEL], einmal[:aes.EINMAL], zlib.compress(struct.pack(">I", len(tief)) + tief), kopf)
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.auspacken(roh, schluessel=k)
        self.assertEqual(str(f.exception), sicherung.BESCHAEDIGT)


class SchemaKeinUtf8(unittest.TestCase):
    """Härtetest 22.11.2026 (Zufallsdaten): Eine Sicherung mit kaputtem Schema ohne gültiges UTF-8 ließ sqlite3 einen UnicodeDecodeError werfen
    (die Fehlermeldung von SQLite enthält das kaputte Byte). pruefe_sicherung fing nur sqlite3.DatabaseError: Statt der Meldung „unlesbar“ kam
    UNGUELTIGE_EINGABE mit Traceback im Protokoll."""

    def test_kaputtes_schema_ist_unlesbar(self):
        """Ein Byte im CREATE TABLE ersetzt: konfig.Meldung(SICHERUNG_UNLESBAR), der Bestand bleibt, kein Stand davor."""
        from tests.vorlage import frisch
        db = frisch()
        db.tag_setzen(date(2027, 4, 1), ho=480, dst=0, art="", notiz="")
        roh = db.sicherung_bytes()
        stelle = roh.index(b"CREATE TABLE konto") + 2
        pfad = os.path.join(tempfile.mkdtemp(), "kaputt.db")
        with open(pfad, "wb") as f:
            f.write(roh[:stelle] + b"\xc5" + roh[stelle + 1:])
        ordner = os.path.join(tempfile.mkdtemp(), "sicherung")
        with self.assertRaises(konfig.Meldung) as f:
            db.wiederherstellen(pfad, ordner)
        self.assertEqual(str(f.exception), dbmod.SICHERUNG_UNLESBAR)
        self.assertEqual(len(db.tage_alle()), 1)
        self.assertFalse(os.path.isdir(ordner) and os.listdir(ordner))


class HaertetestWiederherstellenUndImport(unittest.TestCase):
    """Härtetest 22.11.2026 (Zufallsdaten): weitere Funde beim Wiederherstellen und beim Profil-Import."""

    def setUp(self):
        """Datenbank mit einem Tag, Regeln ab Werk."""
        from tests.vorlage import frisch
        self.db = vorlage.standard_db(self)
        self.db.tag_setzen(date(2027, 4, 1), ho=480, dst=0, art="", notiz="Probe")
        self.ordner = os.path.join(tempfile.mkdtemp(), "sicherung")

    def kaputt(self, alt: bytes, neu: bytes) -> str:
        """Sicherung des Stands, in der ein Stück des Schemas byteweise ersetzt ist (gleiche Länge, jede Fundstelle: SQLite hält alte Seiten). Rückgabe: Pfad."""
        roh = self.db.sicherung_bytes()
        self.assertEqual(len(alt), len(neu))
        self.assertIn(alt, roh)
        pfad = os.path.join(tempfile.mkdtemp(), "kaputt.db")
        with open(pfad, "wb") as f:
            f.write(roh.replace(alt, neu))
        return pfad

    def abgelehnt_ohne_verlust(self, pfad):
        """konfig.Meldung, der Bestand ist noch da und lesbar, kein Stand davor im Sicherungsordner."""
        with self.assertRaises(konfig.Meldung):
            self.db.wiederherstellen(pfad, self.ordner)
        self.assertEqual([(t.datum, t.ho, t.notiz) for t in self.db.tage_alle()], [(date(2027, 4, 1), 480, "Probe")])
        self.assertEqual(os.listdir(self.ordner) if os.path.isdir(self.ordner) else [], [])

    def test_umbenannte_spalte_ersetzt_den_bestand_nicht(self):
        """Ein gekipptes Bit im Spaltennamen („wochenstunden“ der Abschnitte) hält integrity_check aus, die Umstellung scheitert aber.
        Vorher war der Bestand dann schon durch die kaputte Datei ersetzt (OperationalError, App startet damit nicht mehr)."""
        self.abgelehnt_ohne_verlust(self.kaputt(b"wochenstunden REAL", b"wochenstundeX REAL"))

    def test_umbenannte_spalte_ohne_umstellung_wird_abgelehnt(self):
        """Gekipptes Bit in „id“ der Abschnitte: Die Umstellung läuft durch, danach scheiterte aber jeder Sync (OperationalError in saetze).
        Nach dem Einspielen muss jede Spalte des heutigen Stands da sein."""
        self.abgelehnt_ohne_verlust(self.kaputt(b"(id INTEGER PRIMARY KEY AUTOINCREMENT, von", b"(iX INTEGER PRIMARY KEY AUTOINCREMENT, von"))

    def test_bestand_mit_zusatzspalte_nimmt_frische_sicherung(self):
        """Das Soll der Spalten kommt aus einer frisch angelegten Datenbank, nicht aus dem Bestand: Hat der Bestand eine Spalte mehr
        (z. B. aus einer früheren Umstellung), bleibt eine frische Sicherung einspielbar."""
        import sqlite3
        from tests.vorlage import frisch
        frische = frisch()
        frische.tag_setzen(date(2027, 5, 3), ho=60, dst=0, art="", notiz="neu")
        pfad = os.path.join(tempfile.mkdtemp(), "frisch.db")
        with open(pfad, "wb") as f:
            f.write(frische.sicherung_bytes())
        con = sqlite3.connect(self.db.pfad)
        con.execute("ALTER TABLE tag ADD COLUMN zusatz TEXT NOT NULL DEFAULT ''")
        con.commit()
        con.close()
        self.assertEqual(self.db.wiederherstellen(pfad, self.ordner)["tage"], 1)

    def test_kopf_nur_lesen_wird_abgelehnt(self):
        """Gekipptes Bit in der Schreib-Version des SQLite-Kopfs (Byte 18): Die Datei ist nur lesbar. Vorher wurde sie eingespielt, scheiterte beim
        ersten Schreiben, und auch das Zurückkopieren des Stands davor scheiterte (der Bestand blieb nur lesbar)."""
        roh = bytearray(self.db.sicherung_bytes())
        roh[18] = 3
        pfad = os.path.join(tempfile.mkdtemp(), "nurlesen.db")
        with open(pfad, "wb") as f:
            f.write(roh)
        self.abgelehnt_ohne_verlust(pfad)
        self.db.tag_setzen(date(2027, 4, 2), ho=60, dst=0, art="", notiz="")        # der Bestand bleibt beschreibbar

    def test_schema_als_blob_ist_fremd(self):
        """sqlite_master.sql als BLOB statt Text: vorher TypeError in _pruefe_aufbau."""
        import sqlite3
        pfad = os.path.join(tempfile.mkdtemp(), "blob.db")
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        con = sqlite3.connect(pfad)
        con.execute("PRAGMA writable_schema=ON")
        con.execute("UPDATE sqlite_master SET sql = CAST(sql AS BLOB) WHERE name = 'konto'")
        con.commit()
        con.close()
        self.abgelehnt_ohne_verlust(pfad)

    def test_profil_mit_liste_in_module_aus(self):
        """module_aus mit einer Liste als Eintrag: vorher TypeError (unhashable). Eine Profil-Datei gilt als gespeichert: Der Eintrag fällt weg;
        aus der Oberfläche gibt es KonfigFehler."""
        d = {"zeiterfassung_profil": konfig.PROFIL_DATEI_FORMAT, "name": "Probe", "werte": {**konfig.STANDARD, "module_aus": [["monat"]]}, "akzent": "", "farbe": ""}
        konfig.profil_importieren(self.db, d)
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"module_aus": [["monat"]]})
        self.assertEqual(konfig.pruefen({"module_aus": [["monat"], "monat"]}, True)["module_aus"], ["monat"])


class EintraegeMerkmalSchutz(unittest.TestCase):
    """Debugging 29.11.2026 (Herbstnacht): Das 6. Feld eines gespeicherten Eintrags (stempel.ECHT, echte Minuten) aus Sync oder Sicherung wird
    streng gelesen: nur genau ECHT, sonst gibt der Tag keine Einträge, nie einen Fehler; der Sync nimmt den Text unverändert wie bisher."""

    def test_fremde_werte_ohne_fehler(self):
        from daten import stempel
        from tests.vorlage import frisch
        db, tag = frisch(), date(2030, 3, 5)
        for wert in (["ho", 480, 540, 0, 60, 7], ["ho", 480, 540, 0, 60, None], ["ho", 480, 540, 0, 60, 1.5], ["ho", 480, 99999, 0, 60, 1],
                     ["ho", -5, 540, 0, 60, 1], ["ho", 540, 480, 0, 60, 1], ["ho", 480, 540, 0, 999, 1]):
            with self.subTest(wert=wert):
                db.tag_setzen(tag, 60, 0, "", "", 0, "", 0, -1, -1, 0, meta=(stempel.EINTRAEGE_META.format(tag.isoformat()), json.dumps([wert])))
                t = next(x for x in db.tage(2030) if x.datum == tag)
                self.assertEqual(stempel.eintraege(db, t), [])

    def test_sync_nimmt_den_text_mit_merkmal(self):
        gut = json.dumps([["dst", 30, 210, 0, 180, 1]])
        satz = {"art": "meta", "schluessel": "eintraege_2027-10-31", "wert": {"v": gut}, "zeit": "", "geraet": "", "fassung": {"a" * 16: 1}}
        self.assertEqual(sync.satz_pruefen(satz)[1]["wert"], {"v": gut})


class PauseAusNurGueltig(unittest.TestCase):
    """Pause von Hand ausdrücklich 0 (regeln.PAUSE_AUS, 02.12.2026) in gemerkten Einträgen aus Synchronisieren oder Wiederherstellen: nur −1 und nur
    mit Uhrzeit; jeder andere negative Wert macht die Liste unlesbar (der Tag zeigt seine eine Zeile), nie ein Fehler oder eine erfundene Pause."""

    def setUp(self):
        """Frische Datenbank mit einem Tag 06:00–14:00 (480 Minuten HO, Pause 0) am 02.12.2026."""
        from tests.vorlage import frisch
        from daten import stempel
        self.stempel, self.db, self.d = stempel, frisch(), date(2026, 12, 2)
        self.db.tag_setzen(self.d, 480, 0, "", "", 0, "", 0, 360, 840, 0)

    def _liste(self, hand) -> list:
        """Gemerkte Einträge des Tages, nachdem die Liste mit Pause von Hand hand gespeichert wurde."""
        self.db.meta_setzen(self.stempel.EINTRAEGE_META.format(self.d.isoformat()), json.dumps([["ho", 360, 840, hand, 480]]))
        return self.stempel.eintraege(self.db, next(t for t in self.db.tage(2026) if t.datum == self.d))

    def test_minus_eins_gilt(self):
        self.assertEqual(self._liste(regeln.PAUSE_AUS), [["ho", 360, 840, regeln.PAUSE_AUS, 480]])

    def test_andere_negative_werte_nicht(self):
        for hand in (-2, -600, -(10 ** 9)):
            self.assertEqual(self._liste(hand), [], hand)

    def test_ohne_uhrzeit_nie(self):
        self.assertFalse(self.stempel._eintrag_gueltig(["ho", self.stempel.OHNE, self.stempel.OHNE, regeln.PAUSE_AUS, 480]))


class EineDateiwahlSchutz(unittest.TestCase):
    """U4 (10.12.2026): Eine Dateiwahl für .db und .zsich. Beide Wege fragen vor dem Senden nach, senden bestaetigt: true, prüfen 5 MB, und der
    Dateiname erscheint nur in der Rückfrage (Text, kein HTML); das Passwort steht in einem Passwortfeld."""

    def test_beide_wege_mit_rueckfrage(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from webtext import block, lesen
        js = lesen("seiten/sicherung.js")
        for kopf in ("async function wiederherstellen(", "async function handyWiederDatei("):
            rumpf = block(js, kopf)
            with self.subTest(kopf):
                self.assertLess(rumpf.index("datei.size > 5 * 1024 * 1024"), rumpf.index("await frage("))
                # Vor der Rückfrage höchstens die Prüfung der Datei (pruefen: true, Debugging 16.12.2026), ersetzt wird erst danach
                vorher = rumpf[:rumpf.index("await frage(")]
                self.assertNotIn("bestaetigt", vorher)
                if 'api("POST"' in vorher:
                    self.assertIn("{pruefen: true, daten}", vorher)
                self.assertLess(rumpf.index("await frage("), rumpf.index("bestaetigt: true"))
                self.assertNotIn("innerHTML = `", rumpf)
        self.assertIn('<input type="password" id="wh-pw"', js)

    def test_zsich_nur_in_den_handy_fassungen(self):
        """Die Dateiwahl nimmt .zsich nur in Android und der Web-App (dort gibt es /api/handysicherung); Server und Windows bleiben bei .db."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from webtext import lesen
        js = lesen("seiten/sicherung.js")
        self.assertIn('if (ZSICH_FASSUNGEN.includes(s.plattform)) zsichErlauben();', js)
        self.assertIn('const ZSICH_FASSUNGEN = ["android", "browser"];', js)


if __name__ == "__main__":
    unittest.main()
