# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit der Vorschau-Route POST /api/konfig/vorschau (U15, Plan 09.12.2026): nur mit JSON-Kopf und von der eigenen Seite, Grenzen wie
PUT /api/konfig, Fehler ohne Echo der Eingabe, gesperrt im Demo-Modus, nur POST, und sie schreibt nie (Regeln, Datenbank)."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
import test_api as _api  # noqa: E402  (nur call/js)
from daten import konfig  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402

VORSCHAU = "/api/konfig/vorschau"
GUELTIG = {"modus": "rueckwirkend", "werte": {"wochenstunden": 30}}
BOESE = "<img src=x onerror=alert(1)>"


class VorschauRouteSicher(unittest.TestCase):
    """Schutzregeln der Schreib-Routen gelten auch für die Vorschau, obwohl sie nur liest."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank auf einem freien Port und trägt einen Tag ein."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2025-03-03", "ho": "8:00", "dst": ""})[0], 200)
        self.vorher = self.stand()

    def tearDown(self):
        """Prüft, dass nichts geschrieben wurde, stoppt den Server und setzt die Voreinstellungen zurück."""
        self.assertEqual(self.stand(), self.vorher, "Vorschau hat Regeln oder Datenbank geändert")
        self.httpd.shutdown()
        self.httpd.server_close()
        server.konfig.zuruecksetzen()

    call, js = _api.T.call, _api.T.js

    def stand(self):
        """Gespeicherte Regeln, Versionen im Speicher und Schreibzähler der Datenbank."""
        return self.db.meta_lesen("konfig"), json.dumps(konfig.VERSIONEN, sort_keys=True), self.db.gen

    def roh(self, kopf, daten=GUELTIG, methode="POST"):
        """Anfrage mit eigenen Köpfen -> (Status, Text der Antwort)."""
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{VORSCHAU}", method=methode, data=json.dumps(daten).encode(), headers=kopf)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode()

    def test_gueltig_mit_json_kopf(self):
        s, r = self.js("POST", VORSCHAU, GUELTIG)
        self.assertEqual(s, 200, r)
        self.assertEqual(set(r), {"tage", "gleitzeit_min", "gleitzeit"})

    def test_ohne_json_kopf_abgelehnt(self):
        self.assertEqual(self.roh({"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.roh({"Content-Type": "application/x-www-form-urlencoded"})[0], 415)

    def test_fremde_seite_abgelehnt(self):
        json_kopf = {"Content-Type": "application/json"}
        self.assertEqual(self.roh({**json_kopf, "Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.roh({**json_kopf, "Sec-Fetch-Site": "same-site"})[0], 403)
        self.assertEqual(self.roh({**json_kopf, "Origin": "http://boese.example"})[0], 403)

    def test_nur_post(self):
        self.assertEqual(self.call("GET", VORSCHAU)[0], 404)
        self.assertEqual(self.call("PUT", VORSCHAU, GUELTIG)[0], 404)

    def test_datum_grenzen_ohne_echo(self):
        for ab in ("2025-02-29", "1969-12-31", "2201-01-01", BOESE, "2025-1-1"):
            s, r = self.js("POST", VORSCHAU, {**GUELTIG, "modus": "ab_datum", "ab": ab})
            self.assertEqual((s, r["fehler"]), (400, konfig.AB_FEHLER), ab)

    def test_werte_und_modus_pruefen_ohne_echo(self):
        for koerper in ({"werte": [1]}, {"werte": "x"}, {"modus": BOESE, "werte": {"wochenstunden": 30}}, {"werte": {BOESE: 1}},
                        {"werte": {"wochenstunden": BOESE}}, {"werte": {"ho_grenze": 101}}, {"modus": 5, "werte": {}}):
            s, r = self.js("POST", VORSCHAU, koerper)
            self.assertEqual(s, 400, koerper)
            self.assertNotIn("onerror", r["fehler"])
            self.assertNotIn("Traceback", r["fehler"])

    def test_kaputter_koerper(self):
        s, text = self.roh({"Content-Type": "application/json"}, daten=None)
        self.assertEqual(s, 400, text)

    def test_im_demo_modus_gesperrt(self):
        s, text = self.roh({"Content-Type": "application/json", "Cookie": "ho_demo=1"})
        self.assertEqual(s, 400, text)
        self.assertIn("Demo", json.loads(text)["fehler"])


if __name__ == "__main__":
    unittest.main()
