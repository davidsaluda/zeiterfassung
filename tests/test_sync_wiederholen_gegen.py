# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests 29.11.2026 zu „Sync wiederholen“ (syncwdh), unabhängig vom Team geschrieben, ändern keinen App-Code.
Geprüft: Staffel 1, 5, 15 Minuten, danach normaler Takt; Grenzen (0 Minuten, genau an der Grenze, Mitternacht, Jahreswechsel, Schaltjahr);
keine Wiederholung bei Fehlern, die ein Eingreifen brauchen; keine Last bei Dauerfehler; Route mit JSON-Kopf, Herkunft, ohne Interna.
Feiertage, Teilzeit und Elternzeit berühren den Takt nicht: Die Automatik rechnet nur mit der Uhrzeit, nicht mit Arbeitstagen.
Wegwerf-Ordner, erfundene Zeiten, Test-Passwort."""
import errno
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import sicherung, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from webtext import block, lesen  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402

PW = "Gegen-Testpasswort-2034"
MIN = timedelta(minutes=1)
SEK = timedelta(seconds=1)


class FaelligGrenzen(unittest.TestCase):
    """sync.faellig: genau an der Grenze fällig, eine Sekunde davor nicht; nach der Staffel der normale Takt."""

    T = datetime(2034, 3, 6, 10, 0)

    def test_null_minuten_nach_fehlschlag_nicht_faellig(self):
        self.assertFalse(sync.faellig((7, self.T, 1), 7, self.T))

    def test_jede_stufe_genau_an_der_grenze(self):
        for n, abstand in enumerate(sync.WIEDERHOLEN_NACH, start=1):
            with self.subTest(fehlversuche=n):
                self.assertFalse(sync.faellig((7, self.T, n), 7, self.T + abstand - SEK))
                self.assertTrue(sync.faellig((7, self.T, n), 7, self.T + abstand))

    def test_nach_der_staffel_normaler_takt(self):
        for n in (len(sync.WIEDERHOLEN_NACH) + 1, 50):
            with self.subTest(fehlversuche=n):
                self.assertFalse(sync.faellig((7, self.T, n), 7, self.T + sync.AUTOMATIK_ABSTAND - SEK))
                self.assertTrue(sync.faellig((7, self.T, n), 7, self.T + sync.AUTOMATIK_ABSTAND))

    def test_ohne_fehlversuch_normaler_takt(self):
        self.assertFalse(sync.faellig((7, self.T, 0), 7, self.T + 9 * MIN))
        self.assertFalse(sync.faellig((7, self.T), 7, self.T + 9 * MIN))            # alter Zustand mit zwei Werten
        self.assertTrue(sync.faellig((7, self.T), 7, self.T + 10 * MIN))

    def test_aenderung_hier_sofort_auch_mitten_in_der_staffel(self):
        self.assertTrue(sync.faellig((7, self.T, 2), 8, self.T))

    def test_erster_blick_sofort(self):
        self.assertTrue(sync.faellig((None, None), 0, self.T))
        self.assertTrue(sync.faellig((-1, None, 3), 0, self.T))

    def test_ueber_mitternacht(self):
        t = datetime(2034, 3, 6, 23, 59, 30)
        self.assertFalse(sync.faellig((1, t, 1), 1, datetime(2034, 3, 7, 0, 0, 29)))
        self.assertTrue(sync.faellig((1, t, 1), 1, datetime(2034, 3, 7, 0, 0, 30)))

    def test_ueber_jahreswechsel(self):
        t = datetime(2034, 12, 31, 23, 56)
        self.assertTrue(sync.faellig((1, t, 2), 1, datetime(2035, 1, 1, 0, 1)))     # 5 Minuten
        self.assertFalse(sync.faellig((1, t, 3), 1, datetime(2035, 1, 1, 0, 10)))   # 15 Minuten noch nicht um

    def test_schalttag(self):
        t = datetime(2036, 2, 28, 23, 50)
        self.assertTrue(sync.faellig((1, t, 3), 1, datetime(2036, 2, 29, 0, 5)))
        self.assertFalse(sync.faellig((1, t, 3), 1, datetime(2036, 2, 29, 0, 4, 59)))

    def test_staffel_waechst_und_endet_im_takt(self):
        self.assertEqual(list(sync.WIEDERHOLEN_NACH), sorted(sync.WIEDERHOLEN_NACH))
        # Seit 20.12.2026 (Takt 10 Minuten) bleibt die Staffel 1, 5, 15 Minuten (Entscheidung des Entwicklers): ihr letzter Schritt ist länger als
        # der Takt, danach gilt wieder der Takt (test_nach_der_staffel_normaler_takt); nie schneller als 1 Minute
        self.assertEqual(sync.WIEDERHOLEN_NACH[-1], timedelta(minutes=15))
        self.assertGreaterEqual(sync.WIEDERHOLEN_NACH[0], MIN)


class Unerreicht(unittest.TestCase):
    """sync.unerreicht: zählt Fehlversuche weiter, auch aus alten Zuständen."""

    T = datetime(2034, 3, 6, 10, 0)

    def test_aus_altem_zustand(self):
        self.assertEqual(sync.unerreicht((3, self.T - MIN), 5, self.T), (5, self.T, 1))
        self.assertEqual(sync.unerreicht((None, None), 0, self.T), (0, self.T, 1))

    def test_zaehlt_weiter(self):
        self.assertEqual(sync.unerreicht((5, self.T - MIN, 2), 5, self.T), (5, self.T, 3))


class AutomatikSchritt(unittest.TestCase):
    """sync.automatik_schritt mit einem Ziel im Arbeitsspeicher."""

    T = datetime(2034, 12, 31, 23, 59)

    def setUp(self):
        """Setzt schnelle Schlüsselrunden und legt eine Datenbank mit Passwort und eingeschaltetem automatischem Synchronisieren an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.t, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t, PW)
        sicherung.geraet_aendern(self.t, abgleich_auto=True)
        self.ziel = TestZiel()

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her und räumt den Temp-Ordner weg."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def schritt(self, jetzt, zustand):
        """Ein Blick der Automatik -> (Zustand, Ergebnis oder None)."""
        return sync.automatik_schritt(self.db, self.t, self.ziel, jetzt, zustand)

    def test_dauerfehler_ueber_jahreswechsel_hoechstens_staffel_plus_takt(self):
        self.ziel.stoerung = "weg"
        zustand, versuche, jetzt = (-1, None), 0, self.T
        for _ in range(120):                                                        # zwei Stunden, jede Minute ein Blick
            zustand, r = self.schritt(jetzt, zustand)
            versuche += r is not None
            jetzt += MIN
        # erster Versuch, 3 aus der Staffel (bis Minute 21), danach alle 10 Minuten: 31, 41, …, 111
        self.assertEqual(versuche, 1 + 3 + 9)

    def test_fehler_bleibt_im_stand_bis_zum_erfolg(self):
        self.ziel.stoerung = "weg"
        zustand, _ = self.schritt(self.T, (-1, None))
        zustand, _ = self.schritt(self.T + MIN, zustand)
        self.assertEqual(sync.stand(self.db, self.t, None)["letzter"]["fehler"], sicherung.ZIEL_WEG)
        self.ziel.stoerung = None
        zustand, r = self.schritt(self.T + 6 * MIN, zustand)
        self.assertTrue(r["ok"], r)
        self.assertEqual(zustand[2], 0)
        self.assertFalse(sync.stand(self.db, self.t, None)["letzter"].get("fehler"))

    def test_voller_speicher_zaehlt_nicht_als_fehlversuch(self):
        self.ziel.stoerung = "voll"
        zustand, r = self.schritt(self.T, (-1, None))
        self.assertFalse(r["ok"])
        self.assertEqual(zustand[2], 0)
        self.assertIsNone(self.schritt(self.T + 9 * MIN, zustand)[1])               # braucht ein Eingreifen: erst im normalen Takt

    def test_abgeschaltet_laesst_zustand_unberuehrt(self):
        sicherung.geraet_aendern(self.t, abgleich_auto=False, sync_auto_gewaehlt=True)     # die Person hat ausgeschaltet (am Server sonst ab Werk an)
        self.ziel.stoerung = "weg"
        z = (3, self.T, 2)
        self.assertEqual(self.schritt(self.T + 20 * MIN, z), (z, None))

    def test_ohne_ziel_kein_versuch(self):
        z = (3, self.T, 1)
        self.assertEqual(sync.automatik_schritt(self.db, self.t, None, self.T + 20 * MIN, z), (z, None))


class Voruebergehend(unittest.TestCase):
    """sicherung.voruebergehend an den Grenzen der GitHub-Antworten."""

    def github(self, status, text="GitHub antwortet mit einem Fehler."):
        """Ein GitHubFehler mit Status."""
        e = sicherung.GitHubFehler(text)
        e.status = status
        return e

    def test_grenzen_der_statuscodes(self):
        for status, erwartet in ((428, False), (429, True), (430, False), (499, False), (500, True), (502, True), (599, True), (404, False), (401, False)):
            with self.subTest(status=status):
                self.assertIs(sicherung.voruebergehend(self.github(status)), erwartet)

    def test_token_text_ohne_status_wird_nicht_wiederholt(self):
        self.assertFalse(sicherung.voruebergehend(self.github(0, sicherung.GITHUB_TOKEN_NEIN)))

    def test_speicher_voll_und_kontingent(self):
        self.assertFalse(sicherung.voruebergehend(OSError(errno.ENOSPC, "voll")))
        if hasattr(errno, "EDQUOT"):
            self.assertFalse(sicherung.voruebergehend(OSError(errno.EDQUOT, "Kontingent")))

    def test_netzfehler_ohne_errno(self):
        for e in (ConnectionResetError(), ConnectionRefusedError(), TimeoutError(), OSError()):
            with self.subTest(e=type(e).__name__):
                self.assertTrue(sicherung.voruebergehend(e))


class SchleifeStaffel(unittest.TestCase):
    """server._lokale_automatik: eigener Server nicht erreichbar -> 1, 5, 15 Minuten, dann Takt; Automatik aus -> GitHub gar nicht gefragt."""

    T = datetime(2034, 12, 31, 23, 50)

    def setUp(self):
        """Legt eine Datenbank in einem Temp-Ordner an."""
        self.t = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.t, "zeiterfassung.db"))

    def tearDown(self):
        """Räumt den Temp-Ordner weg."""
        shutil.rmtree(self.t, ignore_errors=True)

    def laufen(self, minuten, netz=None, github=None):
        """Lässt die Schleife zu den Minuten (ab T) laufen; netz/github: Attrappen für netz_ziel und github_ziel."""
        zeiten = iter([self.T + m * MIN for m in minuten])
        halt = threading.Event()
        ende = self.T + (minuten[-1] + 1) * MIN

        class Uhr(datetime):
            """Uhr der Automatik: die vorgegebenen Durchgänge, dann halt."""
            @classmethod
            def now(cls, tz=None):
                """Liefert die nächste vorgegebene Zeit; sind alle verbraucht, hält die Schleife an und liefert das Ende."""
                try:
                    return next(zeiten)
                except StopIteration:
                    halt.set()
                    return ende
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(server, "datetime", Uhr), \
                mock.patch.object(server, "github_ziel", side_effect=github or (lambda d, pruefen=False: None)), \
                mock.patch.object(server, "netz_ziel", side_effect=netz or (lambda d: None)), \
                mock.patch.object(server, "_update_pruefen"), mock.patch.object(server.anschluesse, "freigabe_angleichen"):
            server._lokale_automatik(self.db, self.t, halt, abstand=0, ziel_holen=lambda: None)

    def test_eigener_server_weg_staffel_ueber_jahreswechsel(self):
        gefragt = []
        self.laufen(list(range(0, 40)), netz=lambda d: gefragt.append(1))
        self.assertEqual(len(gefragt), 5)                                           # 0, 1, 6, 21, 36

    def test_automatik_aus_fragt_github_nicht(self):
        sicherung.geraet_aendern(self.t, abgleich_auto=False, github_repo="konto/repo", github_token="test-token")
        gefragt = []
        self.laufen(list(range(0, 20)), github=lambda d, pruefen=False: gefragt.append(1))
        self.assertEqual(gefragt, [])                                               # keine Last, kein Netz


class Route(unittest.TestCase):
    """POST /api/abgleich/jetzt (Web-App ohne Server mit GitHub): Schutz, 503 nur für die Automatik, keine Interna."""

    def setUp(self):
        """Setzt schnelle Schlüsselrunden und die Umgebung der Web-App ohne Server mit Ziel im Temp-Ordner."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        umgebung = mock.patch.dict(os.environ, HO_PLATTFORM="browser", HO_SICHERUNG_ZIEL=os.path.join(self.t, "ziel"), HO_SICHERUNG_ART="browser")
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.makedirs(os.path.join(self.t, "ziel"))
        sicherung.passwort_setzen(self.t, PW)
        sicherung.geraet_aendern(self.t, abgleich_auto=True, github_repo="konto/geheimes-repo", github_token="test-token")
        self.httpd, self.db = server.erstellen(self.t, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her und räumt den Temp-Ordner weg."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def senden(self, koerper, kopf=None) -> tuple:
        """POST /api/abgleich/jetzt -> (Status, Text der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request("POST", "/api/abgleich/jetzt", body=json.dumps(koerper).encode(), headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def ablegen_weg(self):
        """GitHub mitten im Lauf nicht erreichbar."""
        return mock.patch.multiple(sicherung.GitHubZiel, sync_namen=mock.DEFAULT, ablegen=mock.DEFAULT)

    def test_fremde_seite_und_ohne_json_abgelehnt(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf), mock.patch.object(sicherung.GitHubZiel, "sync_namen") as gefragt:
                self.assertIn(self.senden({"automatik": True}, kopf)[0], (403, 415))
                gefragt.assert_not_called()                                         # abgelehnt, bevor GitHub gefragt wird

    def test_automatik_nur_mit_echtem_wahrheitswert(self):
        for wert in ("true", 1, [True], {"a": True}):
            with self.subTest(wert=wert), self.ablegen_weg() as m:
                m["sync_namen"].return_value = []
                m["ablegen"].side_effect = sicherung.GitHubFehler(sicherung.GITHUB_WEG)
                status, _ = self.senden({"automatik": wert})
                self.assertEqual(status, 400)                                       # wie „Jetzt synchronisieren“, nie 503

    def test_503_ohne_interna(self):
        with self.ablegen_weg() as m:
            m["sync_namen"].return_value = []
            m["ablegen"].side_effect = sicherung.GitHubFehler(sicherung.GITHUB_WEG)
            status, text = self.senden({"automatik": True})
        self.assertEqual(status, 503, text)
        for geheim in ("test-token", "geheimes-repo", "api.github.com", "Traceback", self.t.replace("\\", "\\\\")):
            self.assertNotIn(geheim, text)
        self.assertEqual(json.loads(text).get("fehler"), sicherung.GITHUB_WEG)

    def test_unerreicht_ohne_interna_und_staffel_in_sekunden(self):
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen", side_effect=sicherung.GitHubFehler(sicherung.GITHUB_WEG)):
            status, text = self.senden({"automatik": True})
        self.assertEqual(status, 200, text)
        r = json.loads(text)
        self.assertIs(r["unerreicht"], True)
        self.assertEqual(r["wiederholen"], [int(t.total_seconds()) for t in sync.WIEDERHOLEN_NACH])
        self.assertNotIn("test-token", text)

    def test_von_hand_kein_unerreicht(self):
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen", side_effect=sicherung.GitHubFehler(sicherung.GITHUB_WEG)):
            status, text = self.senden({})
        self.assertNotIn("unerreicht", json.loads(text) if status == 200 else {})
        self.assertNotEqual(status, 503)

    def test_zu_grosser_koerper_abgelehnt(self):
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen") as gefragt:
            status, text = self.senden({"automatik": True, "x": "a" * (9 * 1024 * 1024)})
        self.assertIn(status, (400, 413), text)
        gefragt.assert_not_called()


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def node(programm: str) -> object:
    """Führt wiederholer (grundlage.js) mit Attrappen für Zeitgeber in Node aus; programm gibt JSON aus."""
    js = lesen("grundlage.js")
    prog = "\n".join([
        "let ZEITGEBER = [], GELOESCHT = 0, LAUF = [];",
        "function setTimeout(f, ms) { ZEITGEBER.push(ms); LAUF.push(f); return ZEITGEBER.length; } function clearTimeout(id) { if (id) GELOESCHT++; }",
        block(js, "function wiederholer("), programm])
    return node_json(prog)


@MIT_NODE
class WebWiederholer(unittest.TestCase):
    """wiederholer in der Web-App: leere Staffel, höchstens ein Zeitgeber, Aufgabe läuft wirklich."""

    def test_leere_staffel_kein_zeitgeber(self):
        self.assertEqual(node("const w = wiederholer(() => {}); w(true, []); w(true, []); console.log(JSON.stringify(ZEITGEBER));"), [])

    def test_neuer_fehlschlag_loescht_alten_zeitgeber(self):
        aus = node("const w = wiederholer(() => {}); w(true, [60, 300]); w(true, [60, 300]); console.log(JSON.stringify(GELOESCHT));")
        self.assertEqual(aus, 1)                                                    # nie zwei Zeitgeber zugleich

    def test_erfolg_loescht_geplanten_versuch(self):
        aus = node("const w = wiederholer(() => {}); w(true, [60]); w(false, [60]); console.log(JSON.stringify(GELOESCHT));")
        self.assertEqual(aus, 1)

    def test_zeitgeber_ruft_aufgabe(self):
        aus = node("let n = 0; const w = wiederholer(() => { n++; }); w(true, [60]); LAUF[0](); console.log(JSON.stringify(n));")
        self.assertEqual(aus, 1)

    def test_web_staffel_gleich_rechenkern(self):
        aus = node("const w = wiederholer(() => {}); for (let i = 0; i < 9; i++) w(true, %s); console.log(JSON.stringify(ZEITGEBER));"
                   % json.dumps([int(t.total_seconds()) for t in sync.WIEDERHOLEN_NACH]))
        self.assertEqual(aus, [int(t.total_seconds() * 1000) for t in sync.WIEDERHOLEN_NACH])


class Hilfe(unittest.TestCase):
    """Die Hilfe nennt dieselbe Staffel wie der Rechenkern."""

    def test_hilfe_nennt_staffel(self):
        minuten = [int(t.total_seconds() // 60) for t in sync.WIEDERHOLEN_NACH]
        self.assertEqual(minuten, [1, 5, 15])
        self.assertIn("nach 1, 5 und 15 Minuten", lesen("seiten/hilfe.js"))


if __name__ == "__main__":
    unittest.main()
