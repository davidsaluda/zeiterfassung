# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Nacharbeit aus der Abnahme 30.11.2026, Android (Emulator):
1) Der Dienst lief je Start auf einem anderen Port: Der WebView sah jedes Mal einen neuen Ursprung, alles im Speicher der Seite (letzte Sicherung von Hand,
   Darstellung) war nach einem Neustart weg. Jetzt zuerst ein fester Port, nur wenn er belegt ist ein freier.
2) Export-Hinweis sprach in der Android-App von „Browser“.
3) Datumsfelder im US-Format (Gebietsschema des Geräts): Die Hülle stellt ihren Prozess vor dem ersten WebView auf Deutsch.
4) Offene Bildschirmtastatur: die untere Leiste saß über der Tastatur und verdeckte Felder.
5) Erststart: leeres Gerüst mit „Version –“ statt einer Ladeanzeige.
8) Gradle-Bau: alter Daemon und 2 GB Speicher reichten für den Wechsel der Variante nicht."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_barriere import funktion  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _handy_start():
    """Lädt handy_start.py der Android-Hülle als eigenes Modul (ohne Chaquopy)."""
    spec = importlib.util.spec_from_file_location("handy_start_3011", os.path.join(HAUPT, "python", "handy_start.py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class FesterPort(unittest.TestCase):
    """1) Gleicher Ursprung über Neustarts: erst der feste Port, belegt ein freier (0)."""

    def setUp(self):
        """Lädt handy_start frisch und leert die Liste der Startversuche."""
        self.hs = _handy_start()
        self.versuche = []

    def _server(self, belegt):
        """Attrappe von server.erstellen: merkt den Port, wirft OSError für belegte Ports."""
        versuche = self.versuche

        class Attrappe:
            """Ersatz für das Server-Modul mit einer Funktion erstellen."""
            @staticmethod
            def erstellen(daten, port, host, hosts, zugang, ausweichen=False):
                """Merkt (Port, Host); ein belegter Port weicht aus (0), sonst Fehler; liefert einen Schein-Server und eine Schein-Datenbank."""
                versuche.append((port, host, ausweichen))
                if port in belegt:
                    if not ausweichen:
                        raise OSError(98, "Address already in use")
                    port = 0
                return ("httpd", port), "db"
        return Attrappe

    def test_fester_port_zuerst(self):
        ergebnis = self.hs._dienst_erstellen(self._server(()), "daten", "geheim")
        self.assertEqual([(self.hs.HANDY_ANSCHLUSS, "127.0.0.1", True)], self.versuche)
        self.assertEqual((("httpd", self.hs.HANDY_ANSCHLUSS), "db"), ergebnis)

    def test_belegt_dann_freier_port(self):
        ergebnis = self.hs._dienst_erstellen(self._server((self.hs.HANDY_ANSCHLUSS,)), "daten", "geheim")
        self.assertEqual([(self.hs.HANDY_ANSCHLUSS, "127.0.0.1", True)], self.versuche)    # ein Aufruf: server.erstellen weicht selbst aus
        self.assertEqual(("httpd", 0), ergebnis[0])

    def test_port_nicht_in_freigaben(self):
        """Der feste Port ist keiner der Anschlüsse, die die App im Netz freigeben darf (8793, 8794), und liegt über 1024."""
        self.assertNotIn(self.hs.HANDY_ANSCHLUSS, (8793, 8794))
        self.assertGreater(self.hs.HANDY_ANSCHLUSS, 1024)

    def test_starten_nutzt_ihn(self):
        self.assertIn("_dienst_erstellen(server,", _lesen(HAUPT, "python", "handy_start.py"))


class ExportHinweis(unittest.TestCase):
    """2) Ohne Teilen-Menü sagt die Export-Seite der Android-App nichts von „Browser“."""

    def test_android_eigener_text(self):
        js = webtext.lesen(os.path.join("seiten", "export.js"))
        self.assertIn("EXPORT_OHNE_TEILEN", js)
        texte = re.search(r"const EXPORT_OHNE_TEILEN = (\{.*?\});", js).group(1)
        self.assertIn("android:", texte)
        android = re.search(r'android: "([^"]+)"', texte).group(1)
        self.assertNotIn("Browser", android)
        self.assertIn("Speichern", android)


class DeutschesDatum(unittest.TestCase):
    """3) Die Hülle stellt Deutsch ein, bevor der erste WebView entsteht (Datumsfelder im Format TT.MM.JJJJ, auch auf englischen Geräten)."""

    def test_vor_dem_webview(self):
        java = _ohne_kommentare(_lesen(HAUPT, "java", "de", "zeiterfassung", "app", "MainActivity.java"))
        rumpf = _rumpf(java, "protected void onCreate(Bundle zustand) {")
        self.assertIn("deutschEinstellen();", rumpf)
        self.assertLess(rumpf.index("deutschEinstellen();"), rumpf.index("webViewZuAlt()"))
        methode = _rumpf(java, "private static void deutschEinstellen() {")
        self.assertIn("Locale.setDefault(", methode)
        self.assertIn("LocaleList.setDefault(", methode)


class TastaturOhneLeiste(unittest.TestCase):
    """4) Bei offener Bildschirmtastatur (Textfeld mit Fokus, Fenster deutlich kleiner als der Bildschirm, Touch) fällt die untere Leiste weg."""

    def _offen(self, *werte):
        """Führt tastaturOffen aus grundlage.js mit den Werten in Node aus und liefert das Ergebnis."""
        quelle = webtext.lesen("grundlage.js")
        js = re.search(r"const TASTATUR_ANTEIL = [^;]+;", quelle).group(0) + "\n" + funktion(quelle, "tastaturOffen")
        r = subprocess.run(["node", "-e", f"{js}\nconsole.log(JSON.stringify(tastaturOffen({', '.join(json.dumps(w) for w in werte)})))"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(0, r.returncode, r.stderr)
        return json.loads(r.stdout)

    def test_regeln(self):
        self.assertTrue(self._offen(True, 476, 812, True))              # Handy, Tastatur nimmt 336 px
        self.assertFalse(self._offen(False, 476, 812, True))            # kein Textfeld: keine Tastatur
        self.assertFalse(self._offen(True, 760, 812, True))             # nur Leisten des Geräts
        self.assertFalse(self._offen(True, 476, 812, False))            # Maus: ein kleines Fenster ist keine Tastatur
        self.assertFalse(self._offen(True, 375, 375, True))             # quer ohne Tastatur

    def test_stil_blendet_leiste_aus(self):
        css = webtext.lesen(webtext.GESAMT_STIL).replace(" ", "")
        self.assertRegex(css, r"body\.tastatur-offen#nav\{[^}]*display:none")

    def test_wird_geschaltet(self):
        js = webtext.lesen(webtext.GESAMT_SKRIPT)
        self.assertIn('classList.toggle("tastatur-offen"', js)
        for ereignis in ('"focusin"', '"focusout"', '"resize"'):
            self.assertIn(ereignis, funktion(js, "tastaturBeobachten"))


class ErststartLadeanzeige(unittest.TestCase):
    """5) Bis die Oberfläche steht: Ladeanzeige im Inhalt, keine Zeile „Version –“."""

    def setUp(self):
        """Liest index.html für die Prüfungen."""
        self.html = webtext.lesen("index.html")

    def test_inhalt_laedt(self):
        main = re.search(r'<main id="inhalt"[^>]*>(.*?)</main>', self.html, re.S).group(1)
        self.assertIn('class="lade"', main)
        self.assertIn('aria-busy="true"', main)

    def test_sichtbar_bis_zur_ersten_seite(self):
        """Am Emulator stand der Titel schon, der Inhalt (.lade, sonst unsichtbar) blieb Sekunden leer: Bis die erste Seite steht, zeigt .lade
        nach kurzer Zeit einen Kreis; danach (body.gestartet) bleibt der Platzhalter wie bisher leer (keine Unruhe beim Seitenwechsel)."""
        css = webtext.lesen(webtext.GESAMT_STIL).replace(" ", "")
        self.assertRegex(css, r"body:not\(\.gestartet\)\.lade:not\(\.klein\)::after\{[^}]*animation")
        self.assertIn('classList.add("gestartet")', funktion(webtext.lesen("grundlage.js"), "zeigen"))

    def test_kreis_ohne_verzoegertes_einblenden(self):
        """Emulator 30.11.2026 (WebView 113, frische Installation): Der Kreis blieb unsichtbar. Er startete mit opacity:0 und einer verzögerten
        Einblende-Animation; solange der Haupt-Faden die Skripte lädt, startet sie nicht. Der Kreis ist darum sofort sichtbar."""
        css = webtext.lesen(webtext.GESAMT_STIL).replace(" ", "")
        regeln = re.findall(r"body:not\(\.gestartet\)\.lade:not\(\.klein\)::after\{([^}]*)\}", css)
        self.assertTrue(regeln)
        for regel in regeln:
            self.assertNotIn("opacity:0", regel)
            self.assertNotIn("forwards", regel)

    def test_version_erst_wenn_bekannt(self):
        self.assertNotIn(">–<", self.html.split("<footer")[1].split("</footer>")[0])
        self.assertRegex(self.html, r'<span id="fuss-version" hidden>')
        self.assertIn('$("#fuss-version")', webtext.lesen("anlauf.js"))


class GradleBau(unittest.TestCase):
    """8) Bau robust: kein alter Daemon, 4 GB (Abnahme 30.11.2026: mit -Xmx4g ging der Wechsel der Variante durch, mit 2 GB nicht)."""

    def test_speicher(self):
        props = _lesen(WURZEL, "mobil", "android", "gradle.properties")
        self.assertRegex(props, r"org\.gradle\.jvmargs=-Xmx4g\b")

    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "alles_bauen.py")), "nur im Quellprojekt")
    def test_ohne_daemon(self):
        sys.path.insert(0, WURZEL)
        import alles_bauen
        self.assertIn("--no-daemon", alles_bauen.BAUTEN["android"][0])
        self.assertIn("--no-daemon", alles_bauen.ANDROID_EMULATOR_BAU)


if __name__ == "__main__":
    unittest.main()
