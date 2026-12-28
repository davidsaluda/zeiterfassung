# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Sync wiederholen: Nach einem Fehlschlag, der von selbst vergeht (Netz weg, Ziel nicht erreichbar, GitHub 5xx),
versucht die Automatik es nach 1, 5 und 15 Minuten noch einmal, danach im normalen Takt. Fehler, die ein Eingreifen brauchen, nicht.
Wegwerf-Ordner, erfundene Tage, Test-Passwort."""
import errno
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import sicherung, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from webtext import block, lesen  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402

PW = "Testpasswort-2033"
T0 = datetime(2033, 5, 2, 9, 0, 0)
MIN = timedelta(minutes=1)


class Staffel(unittest.TestCase):
    """sync.faellig und sync.automatik_schritt: Wiederholen nach 1, 5, 15 Minuten, danach normaler Takt."""

    def setUp(self):
        """Senkt die Schlüssel-Runden und legt eine Datenbank mit Passwort, automatischer Synchronisierung und Ziel im Speicher an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.t, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t, PW)
        sicherung.geraet_aendern(self.t, abgleich_auto=True)
        self.ziel = TestZiel()

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def schritt(self, jetzt, zustand):
        """Ein Blick der Automatik -> (Zustand, Ergebnis oder None)."""
        return sync.automatik_schritt(self.db, self.t, self.ziel, jetzt, zustand)

    def test_staffel_nach_netz_weg(self):
        self.ziel.stoerung = "weg"
        zustand, r = self.schritt(T0, (-1, None))
        self.assertFalse(r["ok"])
        self.assertIsNone(self.schritt(T0 + MIN - timedelta(seconds=1), zustand)[1])   # noch keine Minute
        zustand, r = self.schritt(T0 + MIN, zustand)                                     # 1. Wiederholung nach 1 Minute
        self.assertIsNotNone(r)
        self.assertIsNone(self.schritt(T0 + 5 * MIN, zustand)[1])
        zustand, r = self.schritt(T0 + 6 * MIN, zustand)                                 # 2. nach 5 Minuten
        self.assertIsNotNone(r)
        self.assertIsNone(self.schritt(T0 + 20 * MIN, zustand)[1])
        zustand, r = self.schritt(T0 + 21 * MIN, zustand)                                # 3. nach 15 Minuten
        self.assertIsNotNone(r)
        self.assertIsNone(self.schritt(T0 + 30 * MIN, zustand)[1])                      # danach normaler Takt: 10 Minuten (seit 20.12.2026), nie schneller
        zustand, r = self.schritt(T0 + 31 * MIN, zustand)
        self.assertIsNotNone(r)

    def test_erfolg_setzt_staffel_zurueck(self):
        self.ziel.stoerung = "weg"
        zustand, _ = self.schritt(T0, (-1, None))
        self.ziel.stoerung = None
        zustand, r = self.schritt(T0 + MIN, zustand)
        self.assertTrue(r["ok"])
        self.assertIsNone(self.schritt(T0 + 2 * MIN, zustand)[1])                       # nach Erfolg wieder der Takt (10 Minuten)
        self.assertIsNone(self.schritt(T0 + 10 * MIN, zustand)[1])
        self.assertIsNotNone(self.schritt(T0 + 11 * MIN, zustand)[1])

    def test_voller_speicher_wird_nicht_wiederholt(self):
        self.ziel.stoerung = "voll"
        zustand, r = self.schritt(T0, (-1, None))
        self.assertEqual(r["fehler"], sicherung.ZIEL_VOLL)
        self.assertIsNone(self.schritt(T0 + MIN, zustand)[1])                           # braucht ein Eingreifen: keine Staffel
        self.assertIsNone(self.schritt(T0 + 6 * MIN, zustand)[1])

    def test_falsches_passwort_wird_nicht_wiederholt(self):
        with mock.patch.object(sync, "synchronisieren", return_value={"ok": False, "fehler": sync.PASSWORT_FALSCH, "gesperrt": 1}):
            zustand, r = self.schritt(T0, (-1, None))
            self.assertFalse(r["ok"])
            self.assertIsNone(self.schritt(T0 + MIN, zustand)[1])

    def test_aenderung_geht_sofort(self):
        self.ziel.stoerung = "weg"
        zustand, _ = self.schritt(T0, (-1, None))
        self.db.tag_setzen(date(2033, 5, 2), 480, 0, "", "")
        self.assertIsNotNone(self.schritt(T0 + timedelta(seconds=10), zustand)[1])      # eigene Änderung: sofort, wie bisher

    def test_alter_zustand_mit_zwei_werten(self):
        zustand, r = self.schritt(T0, (-1, None))                                       # verträglich: (Datenstand, Zeit) ohne Zähler
        self.assertTrue(r["ok"])
        self.assertTrue(sync.faellig((self.db.gen, T0), self.db.gen, T0 + 10 * MIN))
        self.assertFalse(sync.faellig((self.db.gen, T0), self.db.gen, T0 + 9 * MIN))

    def test_unerreicht_zaehlt_als_fehlversuch(self):
        z = sync.unerreicht((5, None), 5, T0)
        self.assertFalse(sync.faellig(z, 5, T0 + MIN - timedelta(seconds=1)))
        self.assertTrue(sync.faellig(z, 5, T0 + MIN))
        z = sync.unerreicht(z, 5, T0 + MIN)
        self.assertFalse(sync.faellig(z, 5, T0 + 5 * MIN))
        self.assertTrue(sync.faellig(z, 5, T0 + 6 * MIN))
        for _ in range(20):                                                              # Dauerfehler: nie schneller als der normale Takt
            z = sync.unerreicht(z, 5, T0)
        self.assertFalse(sync.faellig(z, 5, T0 + 9 * MIN))
        self.assertTrue(sync.faellig(z, 5, T0 + 10 * MIN))

    def test_staffel_im_stand_nur_sekunden(self):
        s = sync.stand(self.db, self.t, None)
        self.assertEqual(s["wiederholen"], [60, 300, 900])
        self.assertNotIn(PW, json.dumps(s))


class Vorübergehend(unittest.TestCase):
    """sicherung.voruebergehend: nur Fehler, die von selbst vergehen."""

    def github(self, text, status=0):
        """Ein GitHubFehler mit Text und Status."""
        e = sicherung.GitHubFehler(text)
        e.status = status
        return e

    def test_vergeht_von_selbst(self):
        for e in (OSError(errno.ENOENT, "weg"), OSError("GitHub antwortet nicht wie erwartet"), TimeoutError(),
                  self.github(sicherung.GITHUB_WEG), self.github("GitHub antwortet mit dem Fehler 503.", 503), self.github("429", 429)):
            self.assertTrue(sicherung.voruebergehend(e), e)

    def test_braucht_eingreifen(self):
        for e in (self.github(sicherung.GITHUB_TOKEN_NEIN), self.github("GitHub antwortet mit dem Fehler 409.", 409),
                  self.github("422", 422), sicherung.AnmeldeFehler("anmeldung"), sicherung.NachweisFehler("x"),
                  sicherung.NurIpFehler("x"), OSError(errno.ENOSPC, "voll")):
            self.assertFalse(sicherung.voruebergehend(e), e)


class Schleife(unittest.TestCase):
    """server._lokale_automatik: GitHub gerade nicht erreichbar -> nach 1 Minute noch einmal fragen, nicht erst nach 15."""

    def setUp(self):
        """Legt eine Datenbank mit automatischer Synchronisierung über ein GitHub-Repo mit Test-Token an."""
        self.t = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.t, "zeiterfassung.db"))
        sicherung.geraet_aendern(self.t, abgleich_auto=True, github_repo="konto/repo", github_token="test-token")

    def tearDown(self):
        """Entfernt den Temp-Ordner."""
        shutil.rmtree(self.t, ignore_errors=True)

    def test_github_unerreicht_nach_einer_minute(self):
        zeiten = iter([T0, T0 + timedelta(seconds=30), T0 + MIN, T0 + 2 * MIN])
        halt, gefragt = threading.Event(), []

        class Uhr(datetime):
            """Uhr der Automatik: vier Durchgänge, dann halt."""
            @classmethod
            def now(cls, tz=None):
                """Liefert die nächste vorgegebene Zeit; danach hält sie den Lauf an."""
                try:
                    return next(zeiten)
                except StopIteration:
                    halt.set()
                    return T0 + 3 * MIN

        def github(daten, pruefen=False):
            """Ersatz für das GitHub-Ziel: merkt die Frage und liefert keins."""
            gefragt.append(1)
            return None
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(server, "datetime", Uhr), \
                mock.patch.object(server, "github_ziel", side_effect=github), mock.patch.object(server, "netz_ziel", return_value=None), \
                mock.patch.object(server, "_update_pruefen"), mock.patch.object(server.anschluesse, "freigabe_angleichen"):
            server._lokale_automatik(self.db, self.t, halt, abstand=0, ziel_holen=lambda: None)
        self.assertEqual(len(gefragt), 2)                                               # T0 und T0+1 min; nicht nach 30 s, nicht schon nach 2 min (dann 5 min)


class RouteWebApp(unittest.TestCase):
    """POST /api/abgleich/jetzt wie in der Web-App (Ordner-Ziel im Browser plus GitHub): Die Antwort sagt, ob ein neuer Versuch lohnt."""

    def setUp(self):
        """Stellt die Web-App ohne Server ein, legt Passwort und Sync über GitHub mit Test-Token an und startet den Server."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        umgebung = mock.patch.dict(os.environ, HO_PLATTFORM="browser", HO_SICHERUNG_ZIEL=os.path.join(self.t, "ziel"), HO_SICHERUNG_ART="browser")
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.makedirs(os.path.join(self.t, "ziel"))
        sicherung.passwort_setzen(self.t, PW)
        sicherung.geraet_aendern(self.t, abgleich_auto=True, github_repo="konto/repo", github_token="test-token")
        self.httpd, self.db = server.erstellen(self.t, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def jetzt(self) -> tuple:
        """POST /api/abgleich/jetzt mit automatik -> (Status, Antwort)."""
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request("POST", "/api/abgleich/jetzt", body=json.dumps({"automatik": True}).encode(), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_github_nicht_erreichbar_sagt_unerreicht(self):
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen", side_effect=sicherung.GitHubFehler(sicherung.GITHUB_WEG)):
            status, r = self.jetzt()
        self.assertEqual(status, 200, r)
        self.assertIs(r.get("unerreicht"), True)                                         # der Ordner im Browser lief, GitHub nicht

    def test_github_erreichbar_kein_unerreicht(self):
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen", return_value=[]), mock.patch.object(sicherung.GitHubZiel, "ablegen"):
            status, r = self.jetzt()
        self.assertEqual(status, 200, r)
        self.assertNotIn("unerreicht", r)

    def test_abbruch_mitten_im_lauf_ist_503(self):
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen", return_value=[]),                 mock.patch.object(sicherung.GitHubZiel, "ablegen", side_effect=sicherung.GitHubFehler(sicherung.GITHUB_WEG)):
            status, r = self.jetzt()
        self.assertEqual(status, 503, r)                                                 # vergeht von selbst: Die Web-App plant den nächsten Versuch

    def test_token_abgelehnt_beim_lauf_bleibt_400(self):
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen", return_value=[]),                 mock.patch.object(sicherung.GitHubZiel, "ablegen", side_effect=sicherung.GitHubFehler(sicherung.GITHUB_TOKEN_NEIN)):
            status, r = self.jetzt()
        self.assertEqual(status, 400, r)                                                 # braucht ein Eingreifen: kein neuer Versuch


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def web(programm: str) -> dict:
    """Führt wiederholer und githubSync (grundlage.js) in Node mit Attrappen aus; programm läuft danach. Rückgabe: was es ausgibt (JSON)."""
    js = lesen("grundlage.js")
    prog = "\n".join([
        "let ZEITGEBER = [], AUFRUFE = [], ANTWORT = {}, FEHLER = null, STAFFEL = [60, 300, 900];",
        "function setTimeout(f, ms) { ZEITGEBER.push(ms); return ZEITGEBER.length; } function clearTimeout() {}",
        "const document = {hidden: false}; let LETZTER_OFFEN = false, NETZ = false; const syncErlaubt = () => true, autoLokal = () => true, ohneNetz = () => false;",
        "function neuZeichnen() {} function syncSymbol() {}",
        "async function api(m, p) { AUFRUFE.push(p); if (p === '/abgleich') return {github: true, passwort: true};"
        " if (FEHLER) throw FEHLER; return ANTWORT; }",
        *[z for z in js.splitlines() if z.startswith(("const syncOk", "const FEHLER_SPEICHER", "const WIEDERHOLEN_KENNUNG"))],
        block(js, "function wiederholer("), *[z for z in js.splitlines() if z.startswith("const githubNochmal")],
        block(js, "async function githubSync("), "let GITHUB_AUTO = null, AUSSTEHEND = false;", block(js, "function githubAutomatisch("),
        programm])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class WebApp(unittest.TestCase):
    """Web-App: dieselbe Staffel (aus dem Stand des Rechenkerns), ein Zeitgeber je Fehlschlag, nie ohne Versuch."""

    def test_wiederholer_staffel_dann_schluss(self):
        aus = web("const w = wiederholer(() => {}); for (let i = 0; i < 5; i++) w(true, [60, 300, 900]);"
                  " console.log(JSON.stringify(ZEITGEBER));")
        self.assertEqual(aus, [60000, 300000, 900000])                                   # danach übernimmt der normale Takt

    def test_wiederholer_erfolg_setzt_zurueck(self):
        aus = web("const w = wiederholer(() => {}); w(true, [60, 300]); w(true, [60, 300]); w(false, [60, 300]); w(true, [60, 300]);"
                  " console.log(JSON.stringify(ZEITGEBER));")
        self.assertEqual(aus, [60000, 300000, 60000])

    def test_github_nicht_erreicht_plant(self):
        aus = web("ANTWORT = {unerreicht: true, letzter: {zeit: '2033-05-02T09:00:00', ok: true}};"
                  " githubSync().then(() => console.log(JSON.stringify(ZEITGEBER)));")
        self.assertEqual(aus, [60000])                                                   # die Route meldet: GitHub war nicht erreichbar

    def test_github_eingreifen_plant_nicht(self):
        aus = web("FEHLER = Object.assign(new Error('Token'), {status: 400});"
                  " githubSync().then(() => console.log(JSON.stringify(ZEITGEBER)));")
        self.assertEqual(aus, [])

    def test_github_erfolg_plant_nicht(self):
        aus = web("ANTWORT = {letzter: {zeit: '2033-05-02T09:01:00', ok: true}};"
                  " githubSync().then(() => console.log(JSON.stringify(ZEITGEBER)));")
        self.assertEqual(aus, [])

    def test_ohne_versuch_kein_zeitgeber(self):
        aus = web("document.hidden = true; githubSync().then(() => console.log(JSON.stringify(ZEITGEBER)));")
        self.assertEqual(aus, [])                                                        # versteckt: kein Versuch, also auch keine Schleife

    def test_dienst_nicht_erreichbar_plant(self):
        aus = web("FEHLER = Object.assign(new Error('weg'), {status: 503}); githubSync().then(() => console.log(JSON.stringify(ZEITGEBER)));")
        self.assertEqual(aus, [60000])

    def test_online_ohne_drossel(self):
        js = lesen("grundlage.js")
        self.assertRegex(lesen("anlauf.js"), r'window\.addEventListener\("online", \(\) => \{[^\n]*netzZurueck\(\); \}\);')
        aus = web("let rueckId = null, KEINE_ABLAGE = false, ZURUECK_ZULETZT = 5; const PLATTFORM = 'browser', modulAn = () => true;"   # Modul an: Befund 163
                  " async function netzSync() { AUFRUFE.push('ablage'); } function beimZurueckkommen() { AUFRUFE.push('zurueck'); }\n"
                  + block(js, "function netzZurueck(") + "netzZurueck(); setImmediate(() => console.log(JSON.stringify(AUFRUFE)));")
        self.assertEqual(aus, ["/abgleich", "ablage", "/abgleich/jetzt"])            # sofort GitHub und die Ablage, ohne Drossel

    def test_online_andere_fassungen_ohne_drossel(self):
        js = lesen("grundlage.js")
        aus = web("let rueckId = null, KEINE_ABLAGE = false, ZURUECK_ZULETZT = Date.now(); const PLATTFORM = 'desktop';"
                  " function beimZurueckkommen() { console.log(JSON.stringify(ZURUECK_ZULETZT)); }\n" + block(js, "function netzZurueck(") + "netzZurueck();")
        self.assertEqual(aus, 0)                                                         # Desktop, Android, Server: Drossel zurück, dann wie beim Zurückkehren


def _github_ziel() -> "TestZiel":
    """Ziel im Speicher, das wie GitHub eine eigene Merkliste führt (Vorsilbe github:)."""
    z = TestZiel("github")
    z.merk = "github:"
    return z


class ZieleGetrennt(unittest.TestCase):
    """Runde 2: Fehler je Ziel. Ein Erfolg am Ordner löscht den Fehler bei GitHub nicht; die Warnung nennt das Ziel und bleibt bis zu dessen Erfolg."""

    def setUp(self):
        """Legt eine Datenbank mit Passwort, automatischer Synchronisierung, einem Ordner-Ziel und einem GitHub-Ziel an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.t, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t, PW)
        sicherung.geraet_aendern(self.t, abgleich_auto=True, github_repo="konto/repo", github_token="test-token")
        self.ordner, self.github = TestZiel(), _github_ziel()

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def warnung(self):
        """Der Eintrag abgleich-fehler der Karte „Zu tun“ (oder None)."""
        from kern import zutun
        stand = {**sync.stand(self.db, self.t, self.ordner), "github": {"repo": "konto/repo"}}
        return next((e for e in zutun._sync(date(2033, 5, 2), stand) if e["id"] == "abgleich-fehler"), None)

    def lauf(self, ziel, jetzt=T0):
        """Ein Sync; ein Fehler bleibt im Stand stehen."""
        try:
            return sync.synchronisieren(self.db, self.t, ziel, jetzt=jetzt)
        except ValueError:
            return None

    def test_ordner_erfolg_loescht_github_fehler_nicht(self):
        self.github.stoerung = "weg"
        self.lauf(self.github)
        self.assertTrue(self.lauf(self.ordner, T0 + MIN)["ok"])
        w = self.warnung()
        self.assertIsNotNone(w)                                                          # vorher: der Erfolg am Ordner überschrieb den Fehler
        self.assertIn("GitHub", w["text"])
        self.github.stoerung = None
        self.lauf(self.github, T0 + 2 * MIN)
        self.assertIsNone(self.warnung())                                                # erst der Erfolg bei GitHub nimmt die Warnung weg

    def test_zwei_ziele_mit_fehler_beide_genannt(self):
        self.github.stoerung = self.ordner.stoerung = "weg"
        self.lauf(self.github)
        self.lauf(self.ordner)
        w = self.warnung()
        self.assertIn("GitHub", w["text"])
        self.assertIn("Ordner", w["text"])

    def test_getrenntes_github_warnt_nicht_mehr(self):
        self.github.stoerung = "weg"
        self.lauf(self.github)
        sicherung.geraet_aendern(self.t, github_repo="", github_token="")
        self.assertIsNone(self.warnung())                                                # nicht mehr eingerichtet: kein Dauerrot

    def test_alter_stand_ohne_fehler_je_ziel(self):
        from kern import zutun
        self.lauf(None)                                                                  # ohne Ziel: nur der letzte Sync, kein Ergebnis je Ziel
        self.assertEqual(self.warnung()["text"], zutun.SYNC_FEHLER)                     # geraet.json einer älteren Fassung: Warnung wie bisher

    def test_stand_je_ziel_ohne_interna(self):
        self.github.stoerung = "weg"
        self.lauf(self.github)
        ziele = sync.stand(self.db, self.t, self.ordner)["fehler_ziele"]
        self.assertEqual([z["ziel"] for z in ziele], ["github"])
        self.assertEqual(set(ziele[0]), {"ziel", "zeit", "wiederholen"})            # kein Pfad, kein Repo, kein Token, kein Fehlertext von außen


class TokenAbgelehnt(unittest.TestCase):
    """Runde 2: Abgelehntes Token bei der Automatik: sofort die Warnung, kein schnellerer Versuch."""

    def setUp(self):
        """Legt eine Datenbank mit Passwort und automatischer Synchronisierung über GitHub mit Test-Token an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.t, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t, PW)
        sicherung.geraet_aendern(self.t, abgleich_auto=True, github_repo="konto/repo", github_token="test-token")

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self._runden
        shutil.rmtree(self.t, ignore_errors=True)

    def abgelehnt(self):
        """sync_namen von GitHub antwortet mit 401."""
        f = sicherung.GitHubFehler(sicherung.GITHUB_TOKEN_NEIN)
        f.status = 401
        return mock.patch.object(sicherung.GitHubZiel, "sync_namen", side_effect=f)

    def test_github_ziel_gibt_abgelehntes_ziel_zurueck(self):
        with self.abgelehnt():
            self.assertIsInstance(server.github_ziel(self.t, pruefen=True), sicherung.GitHubZiel)   # der Sync läuft und meldet den Grund

    def test_nicht_erreichbar_bleibt_still(self):
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen", side_effect=sicherung.GitHubFehler(sicherung.GITHUB_WEG)):
            self.assertIsNone(server.github_ziel(self.t, pruefen=True))

    def test_schleife_warnt_sofort_und_wiederholt_nicht_schneller(self):
        zeiten = iter([T0, T0 + MIN, T0 + 5 * MIN, T0 + 9 * MIN])
        halt = threading.Event()

        class Uhr(datetime):
            """Uhr der Automatik: vier Durchgänge, dann halt."""
            @classmethod
            def now(cls, tz=None):
                """Liefert die nächste vorgegebene Zeit; danach hält sie den Lauf an."""
                try:
                    return next(zeiten)
                except StopIteration:
                    halt.set()
                    return T0 + 9 * MIN
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(server, "datetime", Uhr), self.abgelehnt() as namen, \
                mock.patch.object(server, "netz_ziel", return_value=None), \
                mock.patch.object(server, "_update_pruefen"), mock.patch.object(server.anschluesse, "freigabe_angleichen"):
            server._lokale_automatik(self.db, self.t, halt, abstand=0, ziel_holen=lambda: None)
        self.assertEqual(namen.call_count, 2)                                           # Probe und Sync um T0, danach erst nach dem normalen Takt
        ziele = sync.stand(self.db, self.t, None)["fehler_ziele"]
        self.assertEqual([(z["ziel"], z["wiederholen"]) for z in ziele], [("github", False)])   # Warnung sofort: eingreifen nötig


class VonHand(unittest.TestCase):
    """Runde 2: „Jetzt synchronisieren“ scheitert an etwas, das von selbst vergeht: Die Staffel beginnt auch dann."""

    def test_kern_zaehlt_fehlschlag_von_hand(self):
        g = {"sync_ziele": {"github": {"ok": False, "zeit": (T0 + 3 * MIN).isoformat(timespec="seconds"), "wiederholen": True}}}
        zustand = sync.nach_hand((7, T0, 0), g, "github")
        self.assertEqual(zustand, (7, T0 + 3 * MIN, 1))
        self.assertFalse(sync.faellig(zustand, 7, T0 + 3 * MIN + timedelta(seconds=59)))
        self.assertTrue(sync.faellig(zustand, 7, T0 + 4 * MIN))                     # eine Minute nach dem Fehlschlag von Hand

    def test_kern_zaehlt_eigenen_fehlschlag_nicht_doppelt(self):
        g = {"sync_ziele": {"github": {"ok": False, "zeit": T0.isoformat(timespec="seconds"), "wiederholen": True}}}
        self.assertEqual(sync.nach_hand((7, T0, 1), g, "github"), (7, T0, 1))     # derselbe Lauf wie die Automatik

    def test_kern_eingreifen_oder_erfolg_aendert_nichts(self):
        for satz in ({"ok": False, "wiederholen": False}, {"ok": True, "wiederholen": False}):
            g = {"sync_ziele": {"github": {**satz, "zeit": (T0 + MIN).isoformat(timespec="seconds")}}}
            self.assertEqual(sync.nach_hand((7, T0, 0), g, "github"), (7, T0, 0))
        self.assertEqual(sync.nach_hand((-1, None), {"sync_ziele": {}}, "github"), (-1, None))

    def test_route_von_hand_kennung_wiederholen(self):
        import http.client
        r = RouteWebApp("test_github_erreichbar_kein_unerreicht")
        r.setUp()
        try:
            with mock.patch.object(sicherung.GitHubZiel, "sync_namen", side_effect=sicherung.GitHubFehler(sicherung.GITHUB_WEG)):
                c = http.client.HTTPConnection("127.0.0.1", r.httpd.server_address[1], timeout=10)
                c.request("POST", "/api/abgleich/jetzt", body=b"{}", headers={"Content-Type": "application/json"})
                a = c.getresponse()
                status, antwort = a.status, json.loads(a.read())
                c.close()
        finally:
            r.doCleanups()
            r.tearDown()
        self.assertEqual(status, 400, antwort)                                          # „Jetzt synchronisieren“ meldet wie bisher
        self.assertEqual(antwort.get("kennung"), "wiederholen")                         # die Web-App beginnt trotzdem die Staffel

    @MIT_NODE
    def test_web_von_hand_plant(self):
        aus = web("FEHLER = Object.assign(new Error('weg'), {status: 400, kennung: 'wiederholen'});"
                  " githubSync(true).then(() => console.log(JSON.stringify(ZEITGEBER)));")
        self.assertEqual(aus, [60000])

    def test_knopf_der_sync_seite_plant(self):
        """Der Knopf auf der Seite Synchronisieren geht über syncSenden, nicht über githubSync (im Chrome-Beleg gefunden)."""
        block_ = block(lesen("seiten/sync.js"), "async function syncSenden(")
        self.assertIn('if (PLATTFORM === "browser" && e.kennung === WIEDERHOLEN_KENNUNG) githubNochmal(true, STAFFEL);', block_)

    def test_api_gibt_kennung_weiter(self):
        self.assertIn("e.kennung = d.kennung", lesen("grundlage.js"))


class GoogleDrive(unittest.TestCase):
    """Runde 2: Android mit Google Drive. Die Hülle überträgt nur (Wolke.java ohne eigenen Zeitplan); scheitert das Holen, gilt das für den Sync als
    Fehlschlag, der von selbst vergeht, und der Python-Kern plant 1, 5, 15 Minuten wie bei allen Zielen."""

    JAVA = os.path.join(HIER, "..", "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "Wolke.java")
    PY = os.path.join(HIER, "..", "mobil", "android", "app", "src", "main", "python", "handy_start.py")

    def test_wolke_ohne_eigenen_zeitplan(self):
        with open(self.JAVA, encoding="utf-8") as f:
            java = f.read()
        for wort in ("Handler", "Timer", "AlarmManager", "WorkManager", "Executor", "schedule", "postDelayed", "Thread.sleep"):
            self.assertNotIn(wort, java)                                                 # den Zeitpunkt bestimmt der Rechenkern
        self.assertIn("static synchronized boolean uebertragen(", java)                # Ergebnis zurück an Python: false = nicht übertragen

    def test_holen_gescheitert_ist_voruebergehend(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("handy_start_drive", self.PY)
        hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hs)
        umgebung = {k: os.environ.get(k) for k in ("HO_DATEN", "HO_PLATTFORM", "HO_WEB")}
        t = tempfile.mkdtemp()
        wolke = os.path.join(t, "wolke")
        os.makedirs(wolke)

        class Huelle:
            """Wolke.uebertragen: kein Netz."""
            def call(self):
                """Meldet „nicht übertragen“ (false), wie die Hülle ohne Netz."""
                return False
        echt, dienste = server.erstellen, []

        def merken(*a, **k):
            """Startet den Server wie echt und merkt ihn zum Aufräumen."""
            httpd, db = echt(*a, **k)
            dienste.append(httpd)
            return httpd, db
        try:
            with mock.patch.object(server, "erstellen", side_effect=merken), mock.patch.object(server, "tagessicherung"), \
                    mock.patch.object(server, "_lokale_automatik"):
                hs.starten(os.path.join(t, "daten"), server.WEB, wolke, "drive", Huelle(), "android", "z" * 64)
                ziel = dienste[0].RequestHandlerClass._ziel(None)
            with self.assertRaises(OSError) as f:
                ziel.sync_namen()                                                        # vorher: still der alte Stand, der Sync galt als gelungen
            self.assertTrue(sicherung.voruebergehend(f.exception))
            self.assertEqual(ziel.namen(), [])                                           # Liste der Sicherungen: notfalls der letzte Stand wie bisher
        finally:
            for d in dienste:
                d.shutdown()
                d.server_close()
            for k, v in umgebung.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(t, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
