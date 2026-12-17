# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (unabhängig vom Team) zu Debugging 29.11.2026, fehlerprotokoll: Grenzfälle des Fehlerfilters (Jahreswechsel, Schaltjahr,
Mitternacht, 0 Minuten, Pfade, Adressen), Speichern im Gerät, Drossel der Meldungen, /health der App und des Anmeldedienstes."""
import contextlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, os.path.join(WURZEL, "anmeldedienst"))
sys.path.insert(0, HIER)

import anmeldedienst  # noqa: E402
import server  # noqa: E402
from daten import protokoll  # noqa: E402
from routen import routen_oberflaeche  # noqa: E402
from webtext import block, lesen  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
HEALTH_FELDER = {"ok", "version", "alter_nachtsicherung_stunden", "platz_frei_prozent"}


def stdout_von(f) -> str:
    """Was f nach stdout schreibt."""
    puffer = io.StringIO()
    with contextlib.redirect_stdout(puffer):
        f()
    return puffer.getvalue()


def js_protokoll() -> str:
    """Konstanten und Funktionen des Fehlerprotokolls aus grundlage.js (ohne die Fänger am window)."""
    js = lesen("grundlage.js")
    einzeilig = [z for z in js.splitlines() if z.startswith(("const FEHLER_SPEICHER", "const fehlerBereinigen", "const fehlerSeite"))]
    return "\n".join(einzeilig + [block(js, "const FEHLER_FILTER"), block(js, "function fehlerListe("), block(js, "function fehlerMerken(")])


def in_node(programm: str, adresse: str = "#/start", version: str = "20261129.0537", geladen: str = "", speicher_wirft: bool = False):
    """Führt programm mit dem Protokoll-Code in Node aus (erfundener Speicher, Adresse, Version); Rückgabe: JSON von stdout."""
    speicher = ("const speicher = {l: (k, v) => v, s: () => { throw new Error('voll'); }};" if speicher_wirft else
                "const WERTE = {}; const speicher = {l: (k, v) => k in WERTE ? WERTE[k] : v, s: (k, v) => { WERTE[k] = v; }};")
    prog = "\n".join([speicher, f"const location = {{hash: {json.dumps(adresse)}}};",
                      f"let APP_VERSION = {json.dumps(version)}, GELADEN = {json.dumps(geladen)}, PLATTFORM = 'android';", js_protokoll(), programm])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def gefiltert(text) -> str:
    """fehlerBereinigen(text) in Node; text kann auch null oder eine Zahl sein."""
    return in_node(f"console.log(JSON.stringify(fehlerBereinigen({json.dumps(text)})));")


@MIT_NODE
class GegenFilterZeitUndDatum(unittest.TestCase):
    """Zeiten und Daten fallen auch an den Grenzen weg: Mitternacht, 0 Minuten, Jahreswechsel, Schaltjahr, Tag über Mitternacht."""

    def test_mitternacht_und_null_minuten(self):
        t = gefiltert("Kommen 00:00 Gehen 24:00 Pause 0:00 Ende 23:59:59")
        for verboten in ("00:00", "24:00", "0:00", "23:59"):
            self.assertNotIn(verboten, t)

    def test_tag_ueber_mitternacht(self):
        t = gefiltert("Eintrag 22:30-01:15 schneidet die laufende Uhr")
        self.assertNotIn("22:30", t)
        self.assertNotIn("01:15", t)

    def test_jahreswechsel(self):
        t = gefiltert("Tag 31.12.2026 und 1.1.2027 und 2026-12-31 bis 2027-01-01")
        for verboten in ("31.12", "1.1.", "2026", "2027"):
            self.assertNotIn(verboten, t)

    def test_schalttag(self):
        t = gefiltert("Feiertag 29.02.2028 oder 2028-02-29T00:00:00.000Z")
        self.assertNotIn("29.02", t)
        self.assertNotIn("2028", t)

    def test_negatives_saldo_und_lange_summe(self):
        t = gefiltert("Saldo -0:30 und Jahr 9999:59")
        self.assertNotIn("0:30", t)
        self.assertNotIn("9999", t)

    def test_datum_ohne_jahr(self):
        self.assertNotIn("24.12.", gefiltert("Heiligabend 24.12. halber Tag"))


@MIT_NODE
class GegenFilterPfadeUndAdressen(unittest.TestCase):
    """Keine Pfade, Rechnernamen, Adressen oder Schlüssel im Protokoll."""

    def test_netzwerkpfad(self):
        t = gefiltert("kann " + "\\" * 2 + r"ablage\freigabe\Anna\daten.db nicht lesen")
        self.assertNotIn("Anna", t)
        self.assertNotIn("ablage", t)

    def test_nackte_ip_adresse(self):
        t = gefiltert("keine Antwort von 203.0.113.7 auf Anschluss 8000")
        self.assertNotIn("203.0.113.7", t)

    def test_adresse_mit_ip_und_anschluss(self):
        t = gefiltert("Fehler in http://203.0.113.7:8794/seiten/woche.js?v=20261129.0537")
        self.assertNotIn("203.0", t)
        self.assertIn("woche.js", t)

    def test_adresse_ohne_skript_bleibt_verborgen(self):
        self.assertNotIn("geheim", gefiltert("Abbruch bei https://geheim.example.org/api/tag"))

    def test_mail_in_klammern(self):
        self.assertNotIn("anna", gefiltert("Konto (anna@example.org) fehlt"))

    def test_linux_pfad_am_anfang(self):
        self.assertNotIn("anna", gefiltert("/data/anna/zeiterfassung.db ist gesperrt"))


@MIT_NODE
class GegenFilterForm(unittest.TestCase):
    """Leere und fremde Eingaben, Länge und Zeilen."""

    def test_leer_null_und_zahl(self):
        self.assertEqual(in_node("console.log(JSON.stringify([fehlerBereinigen(null), fehlerBereinigen(undefined), fehlerBereinigen(''), fehlerBereinigen(42)]));"),
                         ["", "", "", "42"])

    def test_eine_zeile(self):
        self.assertNotIn("\n", gefiltert("Zeile eins\nZeile zwei\r\n\tdrei"))

    def test_genau_160_zeichen(self):
        self.assertEqual(len(gefiltert("ab " * 200)), 160)

    def test_seitennamen(self):
        self.assertEqual(in_node("console.log(JSON.stringify(['#/einstellungen/ueber', '#/Tag', '#/' + 'a'.repeat(21), '#', '#/urlaub?x=1'].map(fehlerSeite)));"),
                         ["einstellungen", "", "", "start", ""])


@MIT_NODE
class GegenFehlerMerken(unittest.TestCase):
    """Speichern im Gerät: Ersetzen nur beim neuesten gleichen Eintrag, Version zur Not aus der geladenen Oberfläche, nie ein Folgefehler."""

    def test_gleicher_text_andere_seite_bleibt(self):
        l = in_node("fehlerMerken('X'); location.hash = '#/woche'; fehlerMerken('X'); console.log(JSON.stringify(fehlerListe().map(e => e.seite)));")
        self.assertEqual(l, ["woche", "start"])

    def test_nicht_hintereinander_bleibt_alles(self):
        l = in_node("fehlerMerken('A'); fehlerMerken('B'); fehlerMerken('A'); console.log(JSON.stringify(fehlerListe().map(e => e.text)));")
        self.assertEqual(l, ["A", "B", "A"])

    def test_gleich_nach_dem_filtern(self):
        l = in_node("fehlerMerken('Boom 07:00'); fehlerMerken('Boom 08:00'); console.log(JSON.stringify(fehlerListe().length));")
        self.assertEqual(l, 1)

    def test_version_aus_geladener_oberflaeche(self):
        l = in_node("fehlerMerken('A'); console.log(JSON.stringify(fehlerListe()[0]));", version="", geladen="20261129.0001")
        self.assertEqual((l["version"], l["fassung"]), ("20261129.0001", "android"))

    def test_zeit_im_iso_format(self):
        self.assertRegex(in_node("fehlerMerken('A'); console.log(JSON.stringify(fehlerListe()[0].zeit));"), r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")

    def test_voller_speicher_wirft_nicht(self):
        self.assertTrue(in_node("fehlerMerken('A'); console.log('true');", speicher_wirft=True))


class GegenDrossel(unittest.TestCase):
    """Die Frist gilt genau: kurz davor still, genau danach wieder; Schlüssel getrennt; Anmeldedienst genauso."""

    def setUp(self):
        """Leert das Fehlerprotokoll und die Merkliste gemeldeter Fehler des Anmeldedienstes."""
        protokoll.zuruecksetzen()
        anmeldedienst._GEMELDET.clear()

    def test_kurz_vor_der_frist_still(self):
        stdout_von(lambda: protokoll.melden("k", "M", jetzt=0.0))
        self.assertEqual(stdout_von(lambda: protokoll.melden("k", "M", jetzt=protokoll.MELDUNG_FRIST - 0.001)), "")

    def test_genau_nach_der_frist_ohne_zahl_wenn_nichts_unterdrueckt(self):
        stdout_von(lambda: protokoll.melden("k", "M", jetzt=0.0))
        self.assertEqual(stdout_von(lambda: protokoll.melden("k", "M", jetzt=protokoll.MELDUNG_FRIST)), "M\n")

    def test_zahl_wird_danach_zurueckgesetzt(self):
        stdout_von(lambda: [protokoll.melden("k", "M", jetzt=0.0) for _ in range(3)])
        stdout_von(lambda: protokoll.melden("k", "M", jetzt=60.0))
        self.assertEqual(stdout_von(lambda: protokoll.melden("k", "M", jetzt=120.0)), "M\n")

    def test_anmeldedienst_frist_genau(self):
        stdout_von(lambda: anmeldedienst.melden_gedrosselt("A", jetzt=10.0))
        self.assertEqual(stdout_von(lambda: anmeldedienst.melden_gedrosselt("A", jetzt=10.0 + anmeldedienst.MELDUNG_FRIST - 0.001)), "")
        self.assertEqual(stdout_von(lambda: anmeldedienst.melden_gedrosselt("A", jetzt=10.0 + anmeldedienst.MELDUNG_FRIST)), "A\n")

    def test_viele_faeden_eine_meldung(self):
        def los():
            """Meldet denselben Fehler 50-mal zur selben Zeit."""
            for _ in range(50):
                protokoll.melden("k", "Takt", jetzt=5.0)
        puffer = io.StringIO()
        with contextlib.redirect_stdout(puffer):
            faeden = [threading.Thread(target=los) for _ in range(8)]
            for f in faeden:
                f.start()
            for f in faeden:
                f.join()
        self.assertEqual(puffer.getvalue().count("Takt"), 1)


class FesteUhr(datetime):
    """datetime mit fester Uhr (JETZT) für alter_nachtsicherung."""
    JETZT = datetime(2027, 1, 1, 1, 29)

    @classmethod
    def now(cls, tz=None):
        """Feste Uhrzeit."""
        return cls.JETZT


MIT_TAGEN = mock.Mock(hat_tage=mock.Mock(return_value=True))      # eine Datenbank mit Tagen: nur dann zählt das Alter


class GegenAlterNachtsicherung(unittest.TestCase):
    """Ganze Stunden, abgeschnitten: Jahreswechsel, Schaltjahr, 0 Minuten, Uhr der Datei in der Zukunft, kein Ordner."""

    def setUp(self):
        """Legt einen Wegwerf-Datenordner mit leerem Ordner sicherung an."""
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        os.makedirs(os.path.join(self.daten, "sicherung"))

    def _sicherung(self, tag: str, zeit: datetime):
        """Legt eine leere Tagessicherung mit dieser Änderungszeit an."""
        pfad = os.path.join(self.daten, "sicherung", f"zeiterfassung-{tag}.db")
        open(pfad, "wb").close()
        os.utime(pfad, (zeit.timestamp(), zeit.timestamp()))

    def _alter(self, jetzt: datetime):
        """alter_nachtsicherung bei fester Uhr."""
        with mock.patch.object(FesteUhr, "JETZT", jetzt), mock.patch.object(routen_oberflaeche, "datetime", FesteUhr):
            return routen_oberflaeche.alter_nachtsicherung(self.daten, MIT_TAGEN)

    def test_jahreswechsel_abgeschnitten(self):
        self._sicherung("2026-12-31", datetime(2026, 12, 31, 23, 30))
        self.assertEqual(self._alter(datetime(2027, 1, 1, 1, 29)), 1)

    def test_schaltjahr(self):
        self._sicherung("2028-02-28", datetime(2028, 2, 28, 12, 0))
        self.assertEqual(self._alter(datetime(2028, 3, 1, 12, 0)), 48)

    def test_null_minuten(self):
        self._sicherung("2026-11-29", datetime(2026, 11, 29, 3, 0))
        self.assertEqual(self._alter(datetime(2026, 11, 29, 3, 0)), 0)

    def test_zukunft_ergibt_null(self):
        self._sicherung("2026-11-30", datetime(2026, 11, 30, 3, 0))
        self.assertEqual(self._alter(datetime(2026, 11, 29, 3, 0)), 0)

    def test_ohne_ordner_und_ohne_sicherung(self):
        self.assertIsNone(routen_oberflaeche.alter_nachtsicherung("", MIT_TAGEN))
        self.assertIsNone(routen_oberflaeche.alter_nachtsicherung(self.daten, MIT_TAGEN))
        self.assertIsNone(routen_oberflaeche.alter_nachtsicherung(os.path.join(self.daten, "fehlt"), MIT_TAGEN))


class GegenPlatzFrei(unittest.TestCase):
    """Prozent mit einer Nachkommastelle, None bei Fehlern statt Absturz."""

    def test_grenzen(self):
        for frei, erwartet in ((0, 0.0), (1000, 100.0), (1, 0.1), (999, 99.9)):
            with self.subTest(frei=frei), mock.patch.object(routen_oberflaeche.shutil, "disk_usage", return_value=shutil._ntuple_diskusage(1000, 1000 - frei, frei)):
                self.assertEqual(routen_oberflaeche.platz_frei("x"), erwartet)

    def test_laufwerk_ohne_groesse(self):
        with mock.patch.object(routen_oberflaeche.shutil, "disk_usage", return_value=shutil._ntuple_diskusage(0, 0, 0)):
            self.assertIsNone(routen_oberflaeche.platz_frei("x"))

    def test_fehlender_ordner(self):
        self.assertIsNone(routen_oberflaeche.platz_frei(os.path.join(tempfile.gettempdir(), "gibt-es-nicht-29112026", "x")))


class GegenHealthZusammenfassen(unittest.TestCase):
    """Anmeldedienst: nur geprüfte Werte, gültiges JSON, Grenzen genau."""

    def _eins(self, **werte):
        """Zusammenfassung einer einzigen Antwort."""
        return anmeldedienst.health_zusammenfassen([dict(ok=True, **werte)])

    def test_grenzen_platz(self):
        self.assertEqual(self._eins(platz_frei_prozent=0)["platz_frei_prozent"], 0)
        self.assertEqual(self._eins(platz_frei_prozent=100.0)["platz_frei_prozent"], 100.0)
        self.assertIsNone(self._eins(platz_frei_prozent=100.1)["platz_frei_prozent"])
        self.assertIsNone(self._eins(platz_frei_prozent=-0.1)["platz_frei_prozent"])

    def test_alter_null_zaehlt_negativ_nicht(self):
        self.assertEqual(self._eins(alter_nachtsicherung_stunden=0)["alter_nachtsicherung_stunden"], 0)
        self.assertIsNone(self._eins(alter_nachtsicherung_stunden=-1)["alter_nachtsicherung_stunden"])

    def test_nan_und_unendlich_ergeben_gueltiges_json(self):
        antworten = [json.loads('{"ok": true, "alter_nachtsicherung_stunden": Infinity, "platz_frei_prozent": NaN}')]
        json.dumps(anmeldedienst.health_zusammenfassen(antworten), allow_nan=False)

    def test_version_mit_zeilenumbruch_oder_zu_lang(self):
        for falsch in ("20261129.0537\n", "120261129.0537", "20261129.05371", "2026-11-29"):
            with self.subTest(version=falsch):
                self.assertIsNone(self._eins(version=falsch)["version"])

    def test_ein_dienst_ohne_werte_stoert_nicht(self):
        d = anmeldedienst.health_zusammenfassen([{}, {"ok": True, "alter_nachtsicherung_stunden": 7, "platz_frei_prozent": 50}])
        self.assertEqual(d, {"ok": True, "version": None, "alter_nachtsicherung_stunden": 7, "platz_frei_prozent": 50})


class _Antwort(BaseHTTPRequestHandler):
    """Erfundener Dienst: antwortet auf /health mit STATUS und KOERPER der Klasse des Servers."""

    def do_GET(self):
        """Gibt die vorgegebene Antwort."""
        self.send_response(self.server.status)
        self.send_header("Content-Length", str(len(self.server.koerper)))
        self.end_headers()
        self.wfile.write(self.server.koerper)

    def log_message(self, *_):
        """Still."""


class GegenHealthLesen(unittest.TestCase):
    """Der Anmeldedienst liest /health eines Dienstes begrenzt und übersteht fremde Antworten."""

    def _lesen(self, status: int, koerper: bytes):
        """_health_lesen gegen einen erfundenen Dienst."""
        httpd = HTTPServer(("127.0.0.1", 0), _Antwort)
        httpd.status, httpd.koerper = status, koerper
        threading.Thread(target=httpd.handle_request, daemon=True).start()
        try:
            return anmeldedienst._health_lesen(httpd.server_address[1])
        finally:
            httpd.server_close()

    def test_gueltig(self):
        self.assertEqual(self._lesen(200, b'{"ok": true, "version": "20261129.0537"}'), {"ok": True, "version": "20261129.0537"})

    def test_kein_json_und_liste(self):
        self.assertEqual(self._lesen(200, b"<html>"), {})
        self.assertEqual(self._lesen(200, b"[1, 2]"), {})

    def test_zu_gross(self):
        self.assertEqual(self._lesen(200, b'{"x": "' + b"a" * 10000 + b'"}'), {})

    def test_fehlerstatus(self):
        self.assertIsNone(self._lesen(503, b'{"ok": false}'))

    def test_niemand_am_anschluss(self):
        frei = HTTPServer(("127.0.0.1", 0), _Antwort)
        port = frei.server_address[1]
        frei.server_close()
        self.assertIsNone(anmeldedienst._health_lesen(port))


class GegenHealthAnmeldedienstRoute(unittest.TestCase):
    """/health des Anmeldedienstes: 503, wenn ein Dienst fehlt, und nie mehr als die vier Felder."""

    def _health(self, gesundheit: dict, person=None):
        """Status und Körper von Handler._health mit erfundenem Anmeldedienst, Anfrage von außen ohne Proxy (Prüfung 3: nur Admins und
        der Container selbst sehen alle vier Felder)."""
        gesendet = []
        h = mock.Mock()
        h.client_address = ("203.0.113.5", 50000)
        h._weitergeleitet.return_value = False
        h.pf.gesundheit.return_value = gesundheit
        h._json = lambda status, d: gesendet.append((status, d))
        anmeldedienst.Handler._health(h, person)
        return gesendet[0]

    def test_rot_bei_fehlendem_dienst(self):
        self.assertEqual(self._health(anmeldedienst.health_zusammenfassen([None]))[0], 503)

    def test_gruen_mit_vier_feldern(self):
        status, d = self._health(anmeldedienst.health_zusammenfassen([{"ok": True, "person": "x", "pfad": "/data/x"}]), {"admin": True})
        self.assertEqual(status, 200)
        self.assertEqual(set(d), HEALTH_FELDER)

    def test_gesundheit_ohne_laufenden_dienst(self):
        pf = mock.Mock(personen={"a": {"port": 1}}, dienst_laeuft=lambda p: False, gesund_merker=(0.0, None))
        self.assertFalse(anmeldedienst.Anmeldedienst.gesundheit(pf)["ok"])


class GegenHealthAppSicherheit(unittest.TestCase):
    """/health der App: ohne Anmeldung lesbar, auch von fremder Herkunft nur die vier Felder; Schreiben dort abgelehnt ohne Echo."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def tearDown(self):
        """Stoppt den Server."""
        self.httpd.shutdown()
        self.httpd.server_close()

    def _anfrage(self, methode: str, kopf: dict, koerper: bytes = None):
        """Status und Text der Antwort auf /health."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            v.request(methode, "/health", body=koerper, headers=kopf)
            r = v.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            v.close()

    def test_fremde_herkunft_liest_nur_vier_felder(self):
        status, text = self._anfrage("GET", {"Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 200)
        self.assertEqual(set(json.loads(text)), HEALTH_FELDER)

    def test_schreiben_mit_json_kopf_und_eigener_herkunft_abgelehnt(self):
        status, text = self._anfrage("POST", {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"}, b'{"x": "<script>gruss</script>"}')
        self.assertNotEqual(status, 200)
        self.assertNotIn("<script>", text)
        self.assertNotIn("gruss", text)
        self.assertNotIn("Traceback", text)

    def test_schreiben_von_fremder_herkunft_abgelehnt(self):
        status, _ = self._anfrage("POST", {"Content-Type": "application/json", "Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"}, b"{}")
        self.assertIn(status, (403, 404, 405))

    def test_keine_pfade_auch_mit_sicherung(self):
        os.makedirs(os.path.join(self.ordner, "sicherung"))
        open(os.path.join(self.ordner, "sicherung", "zeiterfassung-2028-02-29.db"), "wb").close()
        text = self._anfrage("GET", {})[1]
        for verboten in (self.ordner, "2028-02-29", ".db", "\\\\"):
            self.assertNotIn(verboten, text)


class GegenFehlerprotokollOberflaeche(unittest.TestCase):
    """Über die App: Leer-Zustand, Leeren schreibt eine leere Liste, kein innerHTML-Einschleusen über das Protokoll."""

    @classmethod
    def setUpClass(cls):
        """Liest seiten/einstellungen_ueber.js einmal für alle Tests."""
        cls.ueber = lesen("seiten/einstellungen_ueber.js")

    def test_leer_zustand_sichtbar(self):
        self.assertIn("FEHLER_LEER", block(self.ueber, "function fehlerKarte("))

    def test_leeren_schreibt_leere_liste(self):
        zeile = block(self.ueber, "async function fehlerLeeren(")         # seit der Rückfrage mehrzeilig
        self.assertIn('speicher.s(FEHLER_SPEICHER, "[]")', zeile)

    def test_zeile_ohne_ungeschuetzte_felder(self):
        zeile = block(self.ueber, "function fehlerZeile(")
        self.assertNotRegex(zeile, r"\$\{f\.")


if __name__ == "__main__":
    unittest.main()
