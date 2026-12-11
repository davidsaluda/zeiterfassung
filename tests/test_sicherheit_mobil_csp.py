# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""S10 (Entscheidung des Entwicklers 09.12.2026): Der Server liefert die Web-App unter /mobil/ mit ihrer Sicherheitsrichtlinie auch als HTTP-Kopf aus,
connect-src dort nur 'self' (kein api.github.com im Ursprung der Server-App). Nur Wegwerf-Ordner und 127.0.0.1."""
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

import server
from daten import konfig
from tests.vorlage import SERVER_TAKT

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from werkzeuge.bauen import web_bauen  # noqa: E402


class MobilMitCspKopf(unittest.TestCase):
    """GET /mobil/ am Server trägt die CSP der Web-App als Kopf, mit connect-src 'self'."""

    def setUp(self):
        """Server mit kleiner Web-App in einem Wegwerf-Ordner."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        alt = os.environ.get("HO_PLATTFORM")
        self.addCleanup(lambda: os.environ.pop("HO_PLATTFORM", None) if alt is None else os.environ.__setitem__("HO_PLATTFORM", alt))
        self.addCleanup(konfig.zuruecksetzen)
        os.environ["HO_PLATTFORM"] = "server"
        webapp_alt, server.WEBAPP = server.WEBAPP, os.path.join(t.name, "webapp")
        self.addCleanup(setattr, server, "WEBAPP", webapp_alt)
        os.makedirs(server.WEBAPP)
        for name, inhalt in (("index.html", "<!doctype html><title>Web-App</title>"), ("kern.js", "// Kern"), ("sw.js", "// Dienst"), ("start.js", "// Start")):
            with open(os.path.join(server.WEBAPP, name), "w", encoding="utf-8") as f:
                f.write(inhalt)
        self.httpd, _ = server.erstellen(os.path.join(t.name, "daten"), 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def kopf(self, pfad):
        """Kopfzeilen der Antwort auf GET pfad."""
        with urllib.request.urlopen(f"http://127.0.0.1:{self.httpd.server_address[1]}{pfad}", timeout=10) as r:
            return dict(r.headers)

    def test_index_traegt_csp_ohne_github(self):
        csp = self.kopf("/mobil/")["Content-Security-Policy"]
        self.assertIn("connect-src 'self';", csp)
        self.assertNotIn("api.github.com", csp)
        self.assertIn("'wasm-unsafe-eval'", csp)                             # sonst startet der Rechenkern nicht
        self.assertIn("frame-ancestors 'none'", csp)                          # als Kopf wirkt auch der Rahmenschutz (im meta nicht)

    def test_kopf_folgt_der_richtlinie_des_baus(self):
        """Gleiche Richtlinie wie im meta der Web-App (web_bauen.CSP), nur ohne GitHub und mit Rahmenschutz: Beide gelten zugleich, das strengere gewinnt."""
        bau = web_bauen.CSP.replace(" https://api.github.com", "")
        self.assertEqual(server.WEBAPP_CSP, bau + " frame-ancestors 'none'")

    def test_worker_tragen_eigene_richtlinie(self):
        """Rechenkern (Worker) und Dienst-Skript übernehmen weder meta noch Kopf der Seite, ihre Richtlinie kommt aus dem Kopf ihrer eigenen Antwort.
        Dort spricht der Rechenkern mit dem Netz: connect-src nur 'self'. Sonst nichts begrenzt, Pyodide lädt darin WebAssembly und Module."""
        for pfad in ("/mobil/kern.js", "/mobil/sw.js"):
            with self.subTest(pfad=pfad):
                self.assertEqual(self.kopf(pfad)["Content-Security-Policy"], server.WORKER_CSP)
        self.assertEqual(server.WORKER_CSP, "connect-src 'self'")

    def test_andere_skripte_ohne_kopf(self):
        self.assertNotIn("Content-Security-Policy", self.kopf("/mobil/start.js"))


class GithubNurOhneServer(unittest.TestCase):
    """Unter /mobil/ geht kein GitHub (connect-src 'self' im Rechenkern): Die Karte fehlt dort, außer eine Verbindung besteht schon (zum Trennen);
    die Hilfe sagt es."""

    def lesen(self, *teile):
        """Inhalt einer Datei unter app/web."""
        with open(os.path.join(os.path.dirname(server.__file__), "web", *teile), encoding="utf-8") as f:
            return f.read()

    def test_karte_fehlt_am_server(self):
        js = self.lesen("darstellung.js")
        # seit dem Merge 10.12.2026 sammelt syncOrte die Karten der Speicherorte (Statuszeile U10); die Bedingung steht dort
        self.assertIn('modulAn("github") && !(s.plattform === "browser" && NETZ && !s.github) && [!!s.github, syncGithubKarte(s)]', js)
        self.assertIn('s.plattform, browser && NETZ)', js)                                    # auch nicht unter den Wegen (wegeHtml ohneGithub)
        self.assertIn('modulAn("github") && !ohneGithub ? [`${WEG_GITHUB} ${GITHUB_PRIVAT}`] : []', js)

    def test_verbunden_kein_sync_und_hinweis_zum_trennen(self):
        """Schon verbundenes GitHub unter /mobil/: githubSync versucht es nicht (sonst dauerhaft „nicht erreichbar“ mit Staffel), die Karte erklärt
        es und bietet das Trennen an."""
        rumpf = self.lesen("grundlage.js").split("async function githubSync(", 1)[1].split("\n}", 1)[0]
        self.assertIn("|| NETZ ||", rumpf)
        with open(os.path.join(os.path.dirname(server.__file__), "web", "anlauf.js"), encoding="utf-8") as f:   # NETZ ist vor dem ersten githubSync bekannt
            self.assertIn("netzAutomatik().finally(githubAutomatik)", f.read())
        self.assertIn("const SYNC_GITHUB_NUR_SERVER = \"Diese Web-App vom eigenen Server synchronisiert nur mit diesem Server, nicht mehr über GitHub. "
                      "Bitte die Verbindung trennen.\";", self.lesen("seiten", "sync.js"))
        karte = self.lesen("darstellung.js").split("function syncGithubKarte(", 1)[1].split("\n}", 1)[0]
        self.assertIn('s.plattform === "browser" && NETZ ? `<p class="hinweis">${SYNC_GITHUB_NUR_SERVER}</p>` : ""', karte)

    def test_hilfe_nennt_es(self):
        self.assertIn("Web-App vom eigenen Server", self.lesen("seiten", "hilfe.js"))


if __name__ == "__main__":
    unittest.main()
