# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""GitHub-Vorprüfung der Web-App ohne Server (27.12.2026): kern.js fragt vor jeder Anfrage, die mit GitHub spricht, asynchron nach, ob api.github.com
antwortet, damit das synchrone XMLHttpRequest den Rechenkern nicht bis zur Frist anhält. Hier die Python-Seite (Merker, Entscheidung) und der Aufbau von kern.js;
den Ablauf im echten Chrome prüft test_gegen_githubwarten_2712.py. Nur erfundene Werte, nie eine echte Verbindung."""
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "mobil", "web"))
import web_start  # noqa: E402
from daten import sicherung  # noqa: E402
from test_browser import UMGEBUNG  # noqa: E402

KERN = os.path.join(HIER, "..", "mobil", "web", "kern.js")


def _mit_js(**merker):
    """Ersatz-Modul js mit einer XMLHttpRequest-Attrappe, die jedes Senden mitzählt; merker: Werte wie GITHUB_TOT."""
    gesendet = []

    class Anfrage:
        """Ersatz für XMLHttpRequest."""
        status, responseText, timeout = 200, "{}", 0

        @staticmethod
        def new():
            """Liefert die Ersatz-Anfrage."""
            return Anfrage()

        def open(self, *_):
            """Ohne Wirkung."""

        def setRequestHeader(self, *_):
            """Ohne Wirkung."""

        def send(self, _):
            """Zählt das Senden."""
            gesendet.append(1)

        def getResponseHeader(self, _):
            """Keine Kopfzeilen."""
            return None
    return types.SimpleNamespace(XMLHttpRequest=Anfrage, **merker), gesendet


class MerkerImPythonTeil(unittest.TestCase):
    """_browser_anfrage: toter Merker wirft sofort den Fehler der fehlenden Verbindung; ein Netzfehler setzt den Merker für kern.js."""

    def aufrufen(self, js):
        """Ruft GitHubZiel._holen wie in Pyodide auf; Rückgabe: die Ausnahme (oder None)."""
        with mock.patch.dict(sys.modules, {"js": js}), mock.patch.object(sys, "platform", "emscripten"):
            try:
                sicherung.GitHubZiel("konto/repo", "geheim")._holen()
            except sicherung.GitHubFehler as e:
                return e

    def test_toter_merker_sendet_nichts_und_meldet_wie_ohne_verbindung(self):
        js, gesendet = _mit_js(**{sicherung.BROWSER_GITHUB_TOT: True})
        fehler = self.aufrufen(js)
        self.assertEqual(gesendet, [], "nichts darf gesendet werden")
        self.assertTrue(str(fehler).startswith(sicherung.GITHUB_WEG), fehler)
        self.assertNotIn("geheim", str(fehler))

    def test_ohne_merker_wird_wie_bisher_gesendet(self):
        js, gesendet = _mit_js()
        self.aufrufen(js)
        self.assertEqual(len(gesendet), 1)
        js, gesendet = _mit_js(**{sicherung.BROWSER_GITHUB_TOT: False})
        self.aufrufen(js)
        self.assertEqual(len(gesendet), 1)

    def test_netzfehler_setzt_den_merker_fuer_kern_js(self):
        js, _ = _mit_js()
        js.XMLHttpRequest.send = lambda self, _: (_ for _ in ()).throw(RuntimeError("Netz"))
        self.aufrufen(js)
        self.assertIs(getattr(js, sicherung.BROWSER_NETZFEHLER), True)

    def test_antwort_setzt_den_merker_nicht(self):
        js, _ = _mit_js()
        self.aufrufen(js)
        self.assertFalse(getattr(js, sicherung.BROWSER_NETZFEHLER, False))


class GithubNoetig(unittest.TestCase):
    """web_start.github_noetig: nur Anfragen, die mit einem eingerichteten GitHub sprechen, lösen die Vorprüfung aus."""

    def setUp(self):
        """Startet die Web-App in einem Temp-Ordner."""
        self.alt = {k: os.environ.get(k) for k in UMGEBUNG}
        self.ordner = tempfile.TemporaryDirectory()
        web_start.starten(self.ordner.name)

    def tearDown(self):
        """Beendet die Web-App und stellt die Umgebung wieder her."""
        web_start.beenden()
        self.ordner.cleanup()
        for k, v in self.alt.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def einrichten(self):
        """Trägt ein erfundenes GitHub-Ziel ein, ohne Verbindung."""
        sicherung.geraet_aendern(self.ordner.name, github_repo="konto/repo", github_token="erfunden")

    def test_ohne_github_nie(self):
        for m, p in (("POST", "/api/abgleich/jetzt"), ("POST", "/api/abgleich/entfernen"), ("POST", "/api/abgleich/passwort"), ("POST", "/api/werkseinstellungen")):
            self.assertFalse(web_start.github_noetig(m, p, b"{}"), (m, p))

    def test_mit_github_nur_die_routen_die_es_brauchen(self):
        self.einrichten()
        for m, p in (("POST", "/api/abgleich/jetzt"), ("POST", "/api/abgleich/entfernen"), ("POST", "/api/abgleich/passwort"), ("POST", "/api/werkseinstellungen")):
            self.assertTrue(web_start.github_noetig(m, p, b"{}"), (m, p))
        for m, p in (("GET", "/api/abgleich"), ("PUT", "/api/abgleich"), ("POST", "/api/abgleich/entscheiden"), ("PUT", "/api/tag"), ("POST", "/api/rueckgaengig/ende"), ("GET", "/api/monat/2027/2"), ("POST", "/api/sicherung/wiederherstellen")):
            self.assertFalse(web_start.github_noetig(m, p, b"{}"), (m, p))

    def test_verbinden_fragt_auch_ohne_eintrag_aber_trennen_nicht(self):
        self.assertTrue(web_start.github_noetig("PUT", "/api/abgleich", json.dumps({"github": {"repo": "a/b", "token": "x"}}).encode()))
        self.assertFalse(web_start.github_noetig("PUT", "/api/abgleich", json.dumps({"github": None}).encode()))
        self.assertFalse(web_start.github_noetig("PUT", "/api/abgleich", b"kein json"))
        self.assertFalse(web_start.github_noetig("PUT", "/api/abgleich", b""))

    def test_vor_dem_start_nie(self):
        web_start.beenden()
        self.assertFalse(web_start.github_noetig("POST", "/api/abgleich/jetzt", b"{}"))
        web_start.starten(self.ordner.name)


class KernJsAufbau(unittest.TestCase):
    """kern.js: Vorprüfung vor der Schlange, Zeitgrenze, kurze Gültigkeit, kein Token, Merker gesetzt und zurückgenommen."""

    def setUp(self):
        """Liest kern.js."""
        with open(KERN, encoding="utf-8") as f:
            self.q = f.read()

    def test_pruefung_ohne_token_und_ohne_zwischenspeicher_mit_zeitgrenze(self):
        self.assertIn('GITHUB_ADRESSE = ERLAUBT[1] + "/"', self.q)
        self.assertIn('cache: "no-store"', self.q)
        self.assertIn("AbortSignal.timeout(GITHUB_FRIST_MS)", self.q)
        self.assertNotIn("Authorization", self.q)

    def test_merker_heissen_wie_in_python(self):
        for name in (sicherung.BROWSER_GITHUB_TOT, sicherung.BROWSER_NETZFEHLER):
            self.assertIn(name, self.q)

    def test_gelungene_pruefung_gilt_kurz(self):
        self.assertRegex(self.q, r"GITHUB_GUELTIG_MS = 60000")


if __name__ == "__main__":
    unittest.main()
