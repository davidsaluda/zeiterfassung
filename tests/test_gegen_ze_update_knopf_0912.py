# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Auftrag T6b „Update gebündelt und Jetzt prüfen“ (tasks/todo.md T6b, CLAUDE.md Grenze „Update“). Unabhängig vom Bauteam geschrieben,
nur gegen den Auftrag: Der Pfad der neuen Route wird aus app/routen/routen_einstellungen.py gelesen (POST /api/update/<name>, nicht „installieren“),
damit der Test den Namen nicht rät. Fehlt die Route, wird jeder Test einzeln rot.

Keine Anfrage ins Netz: urllib.request.build_opener ist eine zählende Attrappe, update.paket_laden ebenso. Keine echte Datenbank, je Test ein
eigener Dienst mit leerem Datenordner. Die Uhr (time.time, time.monotonic) läuft je Test um RATE_SPRUNG weiter, damit die Sperre von 60 s
(höchstens eine Abfrage je 60 s) aus dem vorigen Test nicht in den nächsten reicht."""
import glob
import http.client
import io
import itertools
import json
import os
import re
import sys
import time
import unittest
import urllib.error
from datetime import date
from unittest import mock

import server
import urheber
from daten import sicherung, update
from routen import eingabe

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/vorlage.py (bei „-m unittest tests.…“ nicht von selbst auf dem Pfad)
from vorlage import SERVER_TAKT, server_starten  # noqa: E402

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROUTEN = os.path.join(WURZEL, "app", "routen", "*.py")
UEBER_JS = os.path.join(WURZEL, "app", "web", "seiten", "einstellungen_ueber.js")
GERAETE_JS = os.path.join(WURZEL, "app", "web", "seiten", "einstellungen_geraete.js")
GRUNDLAGE_JS = os.path.join(WURZEL, "app", "web", "grundlage.js")

ECHT = "20261231.2359"                                        # eigene Version: letzte Minute des Jahres
MITTERNACHT = "20270101.0000"                                 # eine Minute später, Jahreswechsel
SCHALTTAG = "20280229.0000"                                   # Schaltjahr
AELTER = "20261231.2358"
ZUKUNFT = "2027-01-01"                                        # Uhr verstellt: letzte Antwort liegt in der Zukunft
RATE_SEKUNDEN = 60
RATE_SPRUNG = 3600                                            # je Test so viele Sekunden weiter, damit keine Sperre aus einem anderen Test greift
LADE_WARTEN = 3.0                                             # Sekunden, die der Test auf den Lade-Faden wartet
FREMD = "https://boese.example"
SKRIPT = "<script>x</script>"
VERBOTEN_IN_ANTWORT = ("Traceback", "OSError", "HTTPError", "api.github.com", "<script>", "Authorization")
_UHR = itertools.count(1)
_ECHTE_UHR = {"time": time.time, "monotonic": time.monotonic}   # einmal gemerkt: ein zweites Stellen darf nicht auf der schon gestellten Uhr aufbauen


def _routen_text() -> str:
    """Quelltext aller Routen-Module."""
    teile = []
    for pfad in sorted(glob.glob(ROUTEN)):
        with open(pfad, encoding="utf-8") as f:
            teile.append(f.read())
    return "\n".join(teile)


def _route() -> str:
    """Pfad der neuen POST-Route „Jetzt auf Update prüfen“ (/api/update/<name> ohne „installieren“) aus den Routen, sonst None."""
    namen = set(re.findall(r'"/api/update/([a-z_]+)"', _routen_text())) - {"installieren"}
    return f"/api/update/{sorted(namen)[0]}" if len(namen) == 1 else None


def _methode() -> str:
    """Name der Handler-Methode, die die Verteilzeile der neuen Route aufruft (return self.<name>(…)), sonst None."""
    route = _route()
    treffer = route and re.search(re.escape(f'"{route}"') + r'[^\n]*\n\s*return self\.(\w+)\(', _routen_text())
    return treffer[1] if treffer else None


def _antwort(tag: str) -> bytes:
    """Antwort von GitHub mit tag_name und dem Anhang der Windows-Fassung (so prüft update.paket_aus)."""
    return json.dumps({"tag_name": "v" + tag, "assets": []}).encode()


class Netz:
    """Attrappe von urllib.request.build_opener: zählt jede Anfrage und antwortet mit status/roh, oder wirft fehler."""

    def __init__(self, roh: bytes = b"", fehler: Exception = None):
        """roh: Körper der Antwort 200; fehler: wird beim Öffnen geworfen (OSError, HTTPError)."""
        self.roh, self.fehler, self.anfragen = roh, fehler, []

    def __call__(self, *handler):
        """Ersatz für build_opener(*handler): liefert sich selbst als Opener."""
        return self

    def open(self, anfrage, timeout=None):
        """Merkt die Anfrage; liefert die feste Antwort oder wirft den Fehler."""
        self.anfragen.append(anfrage)
        if self.fehler:
            raise self.fehler
        return io.BytesIO(self.roh)


class Rahmen(unittest.TestCase):
    """Eigener Dienst je Test, saubere Umgebung (ohne Prüflauf-Schalter), echte Version, Netz und Laden als Attrappen, Uhr weitergestellt."""

    plattform = "desktop"

    def setUp(self):
        """Umgebung, Version ECHT, Uhrsprung, Attrappen, Dienst."""
        self.route = _route()
        self.assertIsNotNone(self.route, "neue Route POST /api/update/<name> fehlt in routen_einstellungen.py (Bauteam T6b)")
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        for k in (eingabe.OHNE_UPDATE, update.SPIEGEL, update.EIGENE, eingabe.ANMELDEDIENST):
            os.environ.pop(k, None)
        os.environ["HO_PLATTFORM"] = self.plattform
        self.version(ECHT)
        self.uhr = next(_UHR) * RATE_SPRUNG
        for name, echt in _ECHTE_UHR.items():
            p = mock.patch.object(time, name, lambda echt=echt: echt() + self.uhr)
            p.start()
            self.addCleanup(p.stop)
        self.netz = Netz(_antwort(MITTERNACHT))
        self.geladen = []
        for p in (mock.patch("urllib.request.build_opener", self.netz),
                  mock.patch.object(update, "paket_laden", lambda *a, **k: self.geladen.append(a))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(eingabe.SERVER_ADMIN.clear)
        server_starten(self, SERVER_TAKT)

    def version(self, wert: str):
        """Eigene Version für diesen Test (urheber und update, wie test_kern_routen)."""
        for ziel in (mock.patch.object(urheber, "VERSION", wert), mock.patch.object(update, "VERSION", wert)):
            ziel.start()
            self.addCleanup(ziel.stop)

    def uhr_stellen(self, plus: float):
        """Stellt time.time und time.monotonic um plus Sekunden weiter (beide, weil offen ist, welche Uhr die Sperre nutzt)."""
        self.uhr += plus

    def js(self, methode, pfad=None, daten=None, kopf=None):
        """Anfrage an die neue Route (Vorgabe POST {} mit JSON-Kopf von der eigenen Seite). -> (Status, Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad or self.route, body=json.dumps({} if daten is None else daten).encode() if methode != "GET" else None,
                      headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def jetzt(self, **k) -> dict:
        """POST an die Route, erwartet 200; liefert den Stand danach aus GET /api/update (Form der POST-Antwort legt der Auftrag nicht fest)."""
        s, text = self.js("POST", **k)
        self.assertEqual(s, 200, text[:200])
        s, text = self.js("GET", "/api/update", kopf=k.get("kopf"))
        self.assertEqual(s, 200, text[:200])
        return json.loads(text)

    def ohne_echo(self, text: str):
        """Antwort ohne Traceback, Ausnahme, Adresse, Datenordner und Eingabe."""
        for teil in VERBOTEN_IN_ANTWORT + (self.ordner, self.ordner.replace("\\", "\\\\")):
            self.assertNotIn(teil, text)


class JetztFragt(Rahmen):
    """Windows-App: Die Route fragt sofort, ohne Prüfabstand, nur RELEASE_API per GET ohne Token, und meldet „aktuell“ oder „Version X verfügbar“."""

    def test_genau_eine_abfrage_an_release_api(self):
        """Eine Anfrage: GET an RELEASE_API, ohne Körper, ohne Authorization, Kopf nur KOPF."""
        self.jetzt()
        self.assertEqual([(a.get_method(), a.full_url, a.data) for a in self.netz.anfragen], [("GET", update.RELEASE_API, None)])
        self.assertFalse(self.netz.anfragen[0].has_header("Authorization"))
        self.assertEqual({k.lower() for k, _ in self.netz.anfragen[0].header_items()}, {k.lower() for k in update.KOPF})

    def test_ohne_pruefabstand_auch_heute_schon_gefragt(self):
        """update_versuch und update_zuletzt von heute (Automatik fragte schon): Jetzt prüfen fragt trotzdem."""
        heute = date.today().isoformat()
        sicherung.geraet_aendern(self.ordner, update_versuch=heute, update_zuletzt=heute, update_neueste=ECHT)
        r = self.jetzt()
        self.assertEqual(len(self.netz.anfragen), 1)
        self.assertEqual((r["neueste"], r["neuer"]), (MITTERNACHT, True))

    def test_letzte_antwort_in_der_zukunft(self):
        """Uhr verstellt (letzte Antwort morgen, Jahreswechsel): fragt und merkt das Datum von heute."""
        sicherung.geraet_aendern(self.ordner, update_zuletzt=ZUKUNFT, update_versuch=ZUKUNFT)
        vorher = date.today().isoformat()
        r = self.jetzt()
        self.assertIn(r["zuletzt"], (vorher, date.today().isoformat()))
        self.assertEqual(len(self.netz.anfragen), 1)

    def test_neuere_version_mitternacht_jahreswechsel(self):
        """20270101.0000 gegen eigene 20261231.2359: verfügbar."""
        r = self.jetzt()
        self.assertEqual((r["neueste"], r["neuer"], r["eigene"]), (MITTERNACHT, True, ECHT))

    def test_schaltjahr_version(self):
        """Tag am 29.02.2028: verfügbar und genau so gemerkt."""
        self.netz.roh = _antwort(SCHALTTAG)
        self.assertEqual((self.jetzt()["neueste"], sicherung.geraet_lesen(self.ordner)["update_neueste"]), (SCHALTTAG, SCHALTTAG))

    def test_gleiche_version_ist_aktuell(self):
        """GitHub meldet die eigene Version: nicht neuer („aktuell“); ob geladen wird, entscheidet paket_laden wie bei der Automatik."""
        self.netz.roh = _antwort(ECHT)
        r = self.jetzt()
        self.assertEqual((r["neueste"], r["neuer"]), (ECHT, False))

    def test_aeltere_version_ist_aktuell(self):
        """GitHub meldet eine ältere Version (eine Minute früher): nie zurück."""
        self.netz.roh = _antwort(AELTER)
        self.assertIs(self.jetzt()["neuer"], False)

    def test_laedt_danach_wie_automatisch(self):
        """Windows mit neuerer Version: Laden wird wie bei der Automatik angestoßen (update.paket_laden)."""
        self.jetzt()
        ende = time.perf_counter() + LADE_WARTEN
        while not self.geladen and time.perf_counter() < ende:
            time.sleep(0.05)
        self.assertTrue(self.geladen, "paket_laden nicht angestoßen")

    def test_antwort_ohne_interna(self):
        """Antwort ohne Adresse, Datenordner, Schlüssel."""
        s, text = self.js("POST")
        self.assertEqual(s, 200)
        self.ohne_echo(text)


class JetztAndroid(JetztFragt):
    """Android: gleich wie Windows (Laden wie automatisch)."""

    plattform = "android"


class Fehlerfaelle(Rahmen):
    """Fehler von GitHub oder Unsinn in der Antwort: kein 500, keine internen Details, nichts Falsches gemerkt."""

    def test_keine_verbindung(self):
        """OSError: Antwort ohne Ausnahme und Adresse; update_neueste bleibt."""
        self.netz.fehler = OSError("getaddrinfo failed api.github.com")
        s, text = self.js("POST")
        self.assertLess(s, 500)
        self.ohne_echo(text)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["update_neueste"], "")

    def test_fehlantwort_503(self):
        """HTTP 503: kein 500, nichts gemerkt."""
        self.netz.fehler = urllib.error.HTTPError(update.RELEASE_API, 503, "Service Unavailable", {}, io.BytesIO(b""))
        s, text = self.js("POST")
        self.assertLess(s, 500)
        self.ohne_echo(text)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["update_neueste"], "")

    def test_tag_mit_skript_oder_pfad(self):
        """tag_name mit Skript oder Pfad: nicht gemerkt, nicht zurückgegeben."""
        for tag in ("<script>alert(1)</script>", "../../etc/passwd", "v2027"):
            with self.subTest(tag=tag):
                self.netz.roh = json.dumps({"tag_name": tag}).encode()
                self.uhr_stellen(RATE_SEKUNDEN + 1)
                s, text = self.js("POST")
                self.assertLess(s, 500)
                self.assertNotIn(tag, text)
                self.assertEqual(sicherung.geraet_lesen(self.ordner)["update_neueste"], "")

    def test_zu_lange_antwort(self):
        """Antwort über MAX_ANTWORT: nicht gemerkt."""
        self.netz.roh = b'{"tag_name": "v' + MITTERNACHT.encode() + b'", "x": "' + b"a" * update.MAX_ANTWORT + b'"}'
        self.assertLess(self.js("POST")[0], 500)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["update_neueste"], "")

    def test_koerper_wird_nicht_zurueckgegeben(self):
        """Unbekannte Felder im Körper: 200 oder 400, aber ohne Echo."""
        s, text = self.js("POST", daten={"x": SKRIPT, "y": "z" * 5000})
        self.assertIn(s, (200, 400))
        self.assertNotIn("z" * 100, text)
        self.ohne_echo(text)


class Schutz(Rahmen):
    """Sicherheit der Route: JSON-Kopf, eigene Seite, kein GET, nicht über den Fern-Anschluss 8794, höchstens eine Abfrage je 60 s."""

    def test_ohne_json_kopf_415(self):
        """Ohne application/json: 415, keine Abfrage."""
        self.assertEqual(self.js("POST", kopf={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.netz.anfragen, [])

    def test_fremde_seite_403(self):
        """Sec-Fetch-Site cross-site oder fremder Origin: 403, keine Abfrage."""
        for kopf in ({"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "same-site"},
                     {"Content-Type": "application/json", "Origin": FREMD}):
            with self.subTest(kopf=kopf):
                self.assertEqual(self.js("POST", kopf=kopf)[0], 403)
        self.assertEqual(self.netz.anfragen, [])

    def test_get_fragt_nie(self):
        """GET auf die Route (etwa ein Bild einer fremden Seite) stößt keine Abfrage an."""
        self.assertNotEqual(self.js("GET")[0], 200)
        self.assertEqual(self.netz.anfragen, [])

    def test_fern_anschluss_nie(self):
        """Über die freigegebene Oberfläche (fern): keine 200, keine Abfrage."""
        with mock.patch.object(self.httpd.RequestHandlerClass, "fern", True):
            try:
                s = self.js("POST")[0]
            except (http.client.RemoteDisconnected, ConnectionError):
                s = None
        self.assertNotEqual(s, 200)
        self.assertEqual(self.netz.anfragen, [])

    def test_route_selbst_lehnt_fern_ab(self):
        """Die Methode der Route lehnt über den Fern-Anschluss selbst mit 403 ab (nicht nur der allgemeine Schutz), ohne Abfrage."""
        name = _methode()
        self.assertIsNotNone(name, "Verteilzeile der Route ruft keine Methode")
        h = object.__new__(self.httpd.RequestHandlerClass)
        h.fern, h.daten_ordner, h.headers = True, self.ordner, {"Content-Type": "application/json"}
        with self.assertRaises(server.Fehler) as f:
            getattr(h, name)()
        self.assertEqual(f.exception.status, 403)
        self.assertEqual(self.netz.anfragen, [])

    def test_hoechstens_eine_abfrage_je_60_s(self):
        """Zwei und drei Klicks direkt hintereinander: eine Abfrage, kein 500."""
        for _ in range(3):
            self.assertLess(self.js("POST")[0], 500)
        self.assertEqual(len(self.netz.anfragen), 1)

    def test_nach_60_s_wieder_erlaubt(self):
        """Nach mehr als 60 s darf wieder gefragt werden."""
        self.jetzt()
        self.uhr_stellen(RATE_SEKUNDEN + 1)
        self.jetzt()
        self.assertEqual(len(self.netz.anfragen), 2)

    def test_kurz_vor_60_s_gesperrt(self):
        """59 s nach der ersten Abfrage: keine zweite."""
        self.jetzt()
        self.uhr_stellen(RATE_SEKUNDEN - 1)
        self.assertLess(self.js("POST")[0], 500)
        self.assertEqual(len(self.netz.anfragen), 1)


class Prueflaeufe(Rahmen):
    """Prüfläufe fragen nie: HO_OHNE_UPDATE, Prüfversion ohne Spiegel; der Spiegel wirkt nur in der Prüfversion."""

    def test_ohne_update_fragt_nie(self):
        """HO_OHNE_UPDATE=1: keine Abfrage, kein 500."""
        os.environ[eingabe.OHNE_UPDATE] = "1"
        self.assertLess(self.js("POST")[0], 500)
        self.assertEqual(self.netz.anfragen, [])

    def test_pruefversion_fragt_nie(self):
        """Prüfversion ohne Spiegel: keine Abfrage."""
        self.version(urheber.PRUEFVERSION)
        self.assertLess(self.js("POST")[0], 500)
        self.assertEqual(self.netz.anfragen, [])

    def test_spiegel_nur_in_pruefversion(self):
        """Echte Version mit gesetztem Spiegel: gefragt wird nur RELEASE_API, nie der Spiegel."""
        os.environ[update.SPIEGEL] = "http://127.0.0.1:9"
        self.jetzt()
        self.assertEqual([a.full_url for a in self.netz.anfragen], [update.RELEASE_API])

    def test_spiegel_in_pruefversion(self):
        """Prüfversion mit Spiegel: gefragt wird nur der Spiegel."""
        self.version(urheber.PRUEFVERSION)
        os.environ[update.SPIEGEL] = "http://127.0.0.1:9"
        self.assertLess(self.js("POST")[0], 500)
        self.assertEqual([a.full_url for a in self.netz.anfragen], ["http://127.0.0.1:9" + update.API_PFAD])


class ServerUndWeb(Rahmen):
    """Server (Docker): nur Admins hinter dem Anmeldedienst, nur Link (nie laden). Web-App ohne Server: Route unbekannt, keine Abfrage."""

    plattform = "server"

    def test_server_ohne_admin_403(self):
        """Ohne Anmeldedienst oder als Nicht-Admin: 403 (oder 404), keine Abfrage."""
        for umgebung, kopf in ((None, None), ("1", "0")):
            with self.subTest(kopf=kopf):
                if umgebung:
                    os.environ[eingabe.ANMELDEDIENST] = umgebung
                k = {"Content-Type": "application/json"} | ({eingabe.ADMIN_KOPF: kopf} if kopf else {})
                self.assertIn(self.js("POST", kopf=k)[0], (403, 404))
        self.assertEqual(self.netz.anfragen, [])

    def test_server_admin_fragt_und_laedt_nie(self):
        """Admin hinter dem Anmeldedienst: eine Abfrage, Ergebnis verfügbar, aber kein Laden (nur Link)."""
        os.environ[eingabe.ANMELDEDIENST] = "1"
        r = self.jetzt(kopf={"Content-Type": "application/json", eingabe.ADMIN_KOPF: "1"})
        self.assertEqual((len(self.netz.anfragen), r["neuer"]), (1, True))
        time.sleep(0.5)
        self.assertEqual(self.geladen, [])

    def test_web_app_kennt_die_route_nicht(self):
        """Plattform browser: nicht 200, keine Abfrage (die Web-App prüft ihren Service Worker)."""
        os.environ["HO_PLATTFORM"] = "browser"
        self.assertNotEqual(self.js("POST")[0], 200)
        self.assertEqual(self.netz.anfragen, [])


class Oberflaeche(unittest.TestCase):
    """Karte „Neue Version“ unter Über die App bündelt alles; unter Geräte und Anmeldung nichts mehr davon. Quelltext-Tests."""

    @classmethod
    def setUpClass(cls):
        """Liest beide Seiten."""
        with open(UEBER_JS, encoding="utf-8") as f:
            cls.ueber = f.read()
        with open(GERAETE_JS, encoding="utf-8") as f:
            cls.geraete = f.read()

    def test_knopf_jetzt_pruefen(self):
        """Knopf „Jetzt auf Update prüfen“ in Über die App."""
        self.assertTrue("Jetzt auf Update prüfen" in self.ueber, "Knopf fehlt")

    def test_knopf_ruft_die_route(self):
        """Der Knopf ruft POST an die neue Route."""
        route = _route()
        self.assertIsNotNone(route, "neue Route fehlt")
        self.assertTrue(re.search(r'api\("POST",\s*"' + re.escape(route.removeprefix("/api")) + '"', self.ueber), "Knopf ruft die Route nicht")

    def test_ergebnis_aktuell_oder_verfuegbar(self):
        """Ergebnis sichtbar: „aktuell“ oder „Version … verfügbar“."""
        self.assertTrue(re.search(r"(?i)aktuell", self.ueber), "„aktuell“ fehlt")
        self.assertTrue(re.search(r"Version \$\{[^}]+\} verfügbar", self.ueber), "„Version X verfügbar“ fehlt")

    def test_web_app_prueft_service_worker(self):
        """Web-App ohne Server: Jetzt prüfen nutzt den Service Worker (versionPruefen, oder versionJetzt aus grundlage.js mit serviceWorker…update)."""
        self.assertTrue(re.search(r"versionPruefen|versionJetzt|serviceWorker", self.ueber), "kein Service-Worker-Weg")
        if "versionJetzt" in self.ueber:
            with open(GRUNDLAGE_JS, encoding="utf-8") as f:
                self.assertRegex(self._funktion(f.read(), "async function versionJetzt"), r"serviceWorker[\s\S]*\.update\(\)")

    @staticmethod
    def _funktion(quelle: str, kopf: str) -> str:
        """Quelltext einer Funktion ab kopf bis zur schließenden Klammer am Zeilenanfang."""
        teil = quelle[quelle.index(kopf):]
        return teil[:teil.index("\n}\n")]

    def test_alles_in_einer_karte(self):
        """Version, beide Schalter, zuletzt gefragt, Jetzt prüfen und Jetzt installieren in der Karte „Neue Version“. Der Knopf darf als
        Baustein updateJetztHtml() mit dem Text als Konstante kommen (Clean Code: Texte als Konstanten)."""
        karte = self._funktion(self.ueber, "function updateKarte")
        if "${updateJetztHtml()}" in karte:
            knopf = self._funktion(self.ueber, "function updateJetztHtml")
            for name, wert in re.findall(r'(UPDATE_[A-Z_]+) = "([^"]*)"', self.ueber):
                knopf = knopf.replace("${" + name + "}", wert)
            karte = karte.replace("${updateJetztHtml()}", knopf)
        for text in ("Neue Version", "Nach einer neuen Version fragen", "Updates automatisch installieren", "Zuletzt gefragt",
                     "Jetzt auf Update prüfen", "Jetzt installieren"):
            with self.subTest(text=text):
                self.assertTrue(text in karte, text)

    def test_geraete_ohne_update(self):
        """Geräte und Anmeldung: keine Update-Schalter, keine Update-Route."""
        for text in ("Nach einer neuen Version fragen", "Updates automatisch installieren", '"/update', "Jetzt auf Update prüfen", "up-an", "up-auto"):
            with self.subTest(text=text):
                self.assertFalse(text in self.geraete, text)


if __name__ == "__main__":
    unittest.main()
