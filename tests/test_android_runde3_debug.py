# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Android Runde 3 (Debugging 30.11.2026, Entscheidungen des Entwicklers):
1) Zu alte WebView bzw. zu alter Browser: lesbare Meldung statt kaputter Seite (Hülle nativ, dazu browserpruefung.js vor allen Skripten).
2) Kalter Prozess (nur der Alarm weckt die App): vor der Erinnerung einmal synchronisieren, danach die Uhr neu prüfen.
3) „Beenden erzwingen“ löscht den Alarm: beim nächsten Öffnen plant die Seite neu, die Hilfe sagt es."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_hilfe import hilfe  # noqa: E402
from test_sicherheit_android import HAUPT, _lesen, _ohne_kommentare, _rumpf  # noqa: E402

JAVA = (HAUPT, "java", "de", "zeiterfassung", "app")
PRUEFUNG = "browserpruefung.js"


def _mindest_js() -> int:
    """Mindestversion aus browserpruefung.js (CHROME_MIN)."""
    return int(re.search(r"var CHROME_MIN = (\d+);", webtext.lesen(PRUEFUNG)).group(1))


CSS_ALLES = ("color-mix", ":has", "round(", "mod(100%")   # Safari ab 17.2 (mod mit % und px, 02.12.2026), Chrome ab 125, Firefox ab 125: alles da


def _pruefung_laufen(mit_hasown: bool, mit_at: bool, css=CSS_ALLES, lookbehind: bool = True) -> dict:
    """Führt browserpruefung.js in Node mit einer Attrappe von window/document/CSS aus. css: welche der Stilmerkmale CSS.supports kennt
    (None: kein CSS-Objekt). -> {"meldung": Text im body oder "", "alt": Merker}."""
    prog = "\n".join([
        "const body = {kinder: [], textContent: 'x', appendChild(k) { this.kinder.push(k); }};",
        "const hoerer = {}; const document = {body, documentElement: {setAttribute() {}, removeAttribute() {}}, createElement: () => ({style: {}, setAttribute() {}}), addEventListener: (n, f) => { hoerer[n] = f; }};",
        "const window = {addEventListener() {}}; const setTimeout = () => {};",
        "" if css is None else f"const CSS = {{supports: (...a) => {json.dumps(list(css))}.some(m => a.join(' ').includes(m))}};",
        "" if mit_hasown else "delete Object.hasOwn;",
        "" if mit_at else "delete Array.prototype.at;",
        "" if lookbehind else "const _RegExp = RegExp; RegExp = function (q, f) { if (String(q).includes('(?<=')) throw new SyntaxError('lookbehind'); return new _RegExp(q, f); };",
        webtext.lesen(PRUEFUNG),
        "if (hoerer.DOMContentLoaded) hoerer.DOMContentLoaded();",
        "console.log(JSON.stringify({meldung: body.kinder.map(k => k.textContent).join(''), alt: !!window.ZEITERFASSUNG_ZU_ALT}));"])
    aus = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if aus.returncode:
        raise AssertionError(aus.stderr)
    return json.loads(aus.stdout)


class AlteWebViewHuelle(unittest.TestCase):
    """MainActivity prüft die WebView vor dem Start und zeigt bei zu alter Version eine native Meldung mit Knopf zum Play Store."""

    def setUp(self):
        """Liest MainActivity.java ohne Kommentare und die Texte aus strings.xml."""
        self.haupt = _ohne_kommentare(_lesen(*JAVA, "MainActivity.java"))
        self.texte = _lesen(HAUPT, "res", "values", "strings.xml")

    def test_mindestversion_wie_browserpruefung(self):
        self.assertEqual(int(re.search(r"static final int WEBVIEW_MIN = (\d+);", self.haupt).group(1)), _mindest_js())

    def test_prueft_vor_dem_start(self):
        rumpf = _rumpf(self.haupt, "protected void onCreate(Bundle zustand) {")
        self.assertIn("webViewZuAlt()", rumpf)
        self.assertLess(rumpf.index("webViewZuAlt()"), rumpf.index("new Thread("))
        alt = _rumpf(self.haupt, "private boolean webViewZuAlt() {")
        self.assertIn("WebView.getCurrentWebViewPackage()", alt)
        self.assertIn("WebSettings.getDefaultUserAgent", self.haupt)

    def test_play_store_nur_als_intent(self):
        rumpf = _rumpf(self.haupt, "private void webViewAktualisieren(String paket) {")
        self.assertIn('"market://details?id="', rumpf)
        self.assertIn('"https://play.google.com/store/apps/details?id="', rumpf)
        self.assertIn("ActivityNotFoundException", rumpf)                # Gerät ohne Play Store (Emulator): Browser statt Absturz
        self.assertIn('"com.google.android.webview"', self.haupt)

    def test_meldung_text(self):
        self.assertRegex(self.texte, r'<string name="webview_alt">[^<]*„Android System WebView“[^<]*Play Store[^<]*</string>')
        self.assertIn('<string name="webview_aktualisieren">', self.texte)


class BrowserPruefungSeite(unittest.TestCase):
    """browserpruefung.js: ES5, vor allen anderen Skripten, nicht im Bündel (ein SyntaxError dort hielte sie mit an)."""

    def test_es5_ohne_neuere_syntax(self):
        js = webtext.lesen(PRUEFUNG)
        ohne = re.sub(r"//[^\n]*", "", js)
        self.assertNotRegex(ohne, r"=>|`|\blet\b|\bconst\b|\?\.|\?\?|\bclass\b")
        self.assertNotRegex(ohne, r"\beval\b|new Function|innerHTML")      # CSP script-src 'self' verbietet eval: Prüfung nur über Merkmale

    def test_zu_alt_zeigt_meldung(self):
        for hasown, at in ((False, True), (True, False), (False, False)):
            aus = _pruefung_laufen(hasown, at)
            self.assertTrue(aus["alt"])
            self.assertIn("Browser", aus["meldung"])
            self.assertIn("Android System WebView", aus["meldung"])

    def test_aktuell_nichts(self):
        """Auch Safari (iPhone, iPad, Web-App) ab 17.2 ohne Chrome-Versionsnummer: alle Merkmale da, keine Meldung."""
        self.assertEqual(_pruefung_laufen(True, True), {"meldung": "", "alt": False})

    def test_stile_zu_alt_zeigt_meldung(self):
        """Chrome 93 bis 124 (Safari bis 16.1): Sprache da, aber color-mix, :has oder round() (ganze Pixel, 02.12.2026) fehlt."""
        for css in (("color-mix",), (":has",), ("color-mix", ":has"), (), None):
            with self.subTest(css=css):
                self.assertTrue(_pruefung_laufen(True, True, css)["alt"])

    def test_safari_vor_17_2_zeigt_meldung(self):
        """02.12.2026 (Safari-Prüfung): Safari 16.2–17.1 kennt mod() mit % und px nicht (Leisten verlieren ihren Abstand), 16.2–16.3 kein
        Lookbehind in Suchmustern (darstellung.js: das Bündel fällt beim Lesen aus). Beides führt zur Meldung statt zu einer kaputten Seite."""
        self.assertTrue(_pruefung_laufen(True, True, ("color-mix", ":has", "round("))["alt"])
        self.assertTrue(_pruefung_laufen(True, True, lookbehind=False)["alt"])
        self.assertIn("Safari 17.2", _pruefung_laufen(True, True, ("color-mix",))["meldung"])

    def test_gespeicherte_farbe_vor_dem_ersten_zeichnen(self):
        """Gespeicherte Wahl hell/dunkel setzt data-theme schon im Kopf (sonst zeichnet die Seite erst nach dem System und springt dann);
        Automatisch, nichts gespeichert, Unbekanntes oder ein gesperrter Speicher setzen es nach dem System (der Dunkel-Satz steht nur einmal,
        Plan 09.12.2026 D7); ohne matchMedia bleibt es offen. Der Schlüssel trägt den Unterordner davor wie EIGEN (grundlage.js)."""
        def lauf(pfad, speicher, sperre=False, system="hell"):
            """Führt browserpruefung.js mit Adresse pfad, Speicher speicher (sperre: getItem wirft) und Systemfarbe system (None: kein matchMedia)
            aus -> gesetztes data-theme oder None."""
            prog = "\n".join([
                "const html = {a: {}, setAttribute(k, v) { this.a[k] = v; }, removeAttribute() {}}; const setTimeout = () => {};",
                "const document = {documentElement: html, addEventListener() {}}; const location = {pathname: %s};" % json.dumps(pfad),
                "const window = %s;" % ("{addEventListener() {}}" if system is None else "{addEventListener() {}, matchMedia: q => ({matches: q === '(prefers-color-scheme: dark)' && %s})}" % json.dumps(system == "dunkel")),
                "const localStorage = {getItem(k) { %s return %s[k] ?? null; }};" % ("throw new Error('gesperrt');" if sperre else "", json.dumps(speicher)),
                "const CSS = {supports: () => true};", webtext.lesen(PRUEFUNG), "console.log(JSON.stringify(html.a['data-theme'] ?? null));"])
            aus = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
            if aus.returncode:
                raise AssertionError(aus.stderr)
            return json.loads(aus.stdout)
        self.assertEqual(lauf("/", {"ho_farbe": "dunkel"}), "dark")
        self.assertEqual(lauf("/index.html", {"ho_farbe": "hell"}), "light")
        self.assertEqual(lauf("/mobil/", {"/mobil/ho_farbe": "dunkel", "ho_farbe": "hell"}), "dark")
        for speicher in ({"ho_farbe": "auto"}, {}, {"ho_farbe": "<b>"}):
            self.assertEqual(lauf("/", speicher, system="dunkel"), "dark")
            self.assertEqual(lauf("/", speicher, system="hell"), "light")
            self.assertIsNone(lauf("/", speicher, system=None))
        self.assertEqual(lauf("/", {"ho_farbe": "dunkel"}, sperre=True, system="hell"), "light")

    def test_mindestversion_125(self):
        self.assertEqual(_mindest_js(), 125)

    def test_offline_im_dienst_skript(self):
        """sw.js hält die Vorab-Prüfung mit den übrigen Dateien im Gerät (sonst fehlte sie ohne Verbindung)."""
        import buendel
        dateien = re.search(r"^const DATEIEN = (\[[^\]]*\]);", webtext.lesen("sw.js"), re.M).group(1)
        self.assertIn(json.dumps(buendel.VORAB_DATEI), dateien)

    def test_zuerst_und_ausserhalb_des_buendels(self):
        import buendel
        html = webtext.lesen("index.html")
        tag = f'<script src="{PRUEFUNG}" data-vorab></script>'
        self.assertEqual(html.count(tag), 1)
        self.assertLess(html.index(tag), webtext.SKRIPT.search(html).start())
        self.assertLess(html.index(tag), html.index("</head>"))
        self.assertNotIn(PRUEFUNG, buendel.bestandteile(html)[buendel.BUENDEL_JS])
        self.assertIn(tag, buendel.mit_buendel(html))
        self.assertNotIn(PRUEFUNG, webtext.skripte())

    def test_web_app_behaelt_sie(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "werkzeuge", "bauen"))
        import web_bauen
        seite = web_bauen.startseite(webtext.lesen("index.html"))
        self.assertLess(seite.index(PRUEFUNG), seite.index("start.js"))

    def test_urheber(self):
        self.assertIn("© 2026 David Saluda", "\n".join(webtext.lesen(PRUEFUNG).splitlines()[:3]))


class KalterProzess(unittest.TestCase):
    """handy_start.vor_erinnerung: ohne laufenden Dienst einmal synchronisieren (höchstens frist Sekunden), danach die Uhr aus der Datenbank lesen."""

    def setUp(self):
        """Lädt handy_start als eigenes Modul und legt einen Temp-Ordner an."""
        pfad = os.path.join(HAUPT, "python", "handy_start.py")
        spec = importlib.util.spec_from_file_location("handy_start_runde3", pfad)
        self.hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.hs)
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.addCleanup(os.environ.pop, "HO_PLATTFORM", None)
        self.addCleanup(os.environ.pop, "HO_DATEN", None)
        self.addCleanup(os.environ.pop, "HO_WEB", None)
        self.daten = os.path.join(self.ordner.name, "daten")

    def _stempeln(self):
        """Legt eine laufende Uhr in einer Wegwerf-Datenbank an (wie die App)."""
        from datetime import datetime
        import server
        _, db = server.handler_erstellen(self.daten)
        db.stempel_setzen("ho", datetime(2026, 12, 1, 7, 30))

    def test_ohne_ziel_liest_uhr(self):
        self.assertFalse(self.hs.vor_erinnerung(self.daten, "", "", "", None))
        self._stempeln()
        self.assertTrue(self.hs.vor_erinnerung(self.daten, "", "", "", None))

    def test_synchronisiert_vorher(self):
        aufrufe = []
        self.hs._einmal_synchronisieren = lambda db, daten, ziel: aufrufe.append((daten, ziel))
        self._stempeln()
        self.assertTrue(self.hs.vor_erinnerung(self.daten, "web-ordner", "", "", None))
        self.assertEqual(os.environ["HO_WEB"], "web-ordner")          # server liest WEB beim Import: der spätere Dienst braucht denselben Ordner
        self.assertEqual(aufrufe, [(self.daten, None)])

    def test_frist_ueberschritten_unbekannt(self):
        los = threading.Event()
        self.hs._einmal_synchronisieren = lambda db, daten, ziel: los.wait(5)
        self.assertIsNone(self.hs.vor_erinnerung(self.daten, "", "", "", None, frist=0.1))
        los.set()
        with self.hs._start_sperre:                                     # der Faden ist fertig, bevor der Ordner verschwindet
            pass

    def test_fehler_unbekannt(self):
        def kaputt(db, daten, ziel):
            """Ersatz für das Synchronisieren, das immer mit OSError scheitert."""
            raise OSError("weg")
        self.hs._einmal_synchronisieren = kaputt
        self._stempeln()
        self.assertTrue(self.hs.vor_erinnerung(self.daten, "", "", "", None))   # Sync kaputt: die Uhr steht trotzdem in der Datenbank

    def test_laufender_dienst_ohne_sync(self):
        aufrufe = []
        self.hs._einmal_synchronisieren = lambda *a: aufrufe.append(a)
        self.hs._zustand["db"] = type("D", (), {"stempel_lesen": lambda self: None})()
        self.assertFalse(self.hs.vor_erinnerung(self.daten, "", "", "", None))
        self.assertEqual(aufrufe, [])

    def test_huelle_wartet_im_eigenen_faden(self):
        java = _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        rumpf = _rumpf(java, "public void onReceive(Context c, Intent i) {")
        self.assertIn("goAsync()", rumpf)
        self.assertIn("uhrLaeuftLautDienst()", rumpf)
        kalt = _rumpf(java, "private static Boolean kaltSynchronisieren(Context c) {")
        self.assertIn('"vor_erinnerung"', kalt)
        self.assertIn("MainActivity.START_SPERRE", kalt)
        self.assertIn("finish()", java)


class BeendenErzwingen(unittest.TestCase):
    """„Beenden erzwingen“ löscht Alarme; ein neuer Prozess vergisst „geplant“, und die Seite meldet bei jeder Anzeige: die App plant beim Öffnen neu."""

    def test_neuer_prozess_plant_neu(self):
        java = _ohne_kommentare(_lesen(*JAVA, "Erinnerung.java"))
        self.assertIn("private static long geplant = -1;", java)
        planen = _rumpf(java, "static synchronized void planen(Context c, long zeitpunkt) {")
        self.assertIn("neu == geplant", planen)
        self.assertIn("wecken(c, neu)", planen)

    def test_hilfe_nennt_mindestversion(self):
        self.assertIn("Chrome ab 125", hilfe(plattform="browser")["html"])

    def test_hilfe_sagt_es(self):
        html = hilfe(plattform="android")["html"]
        self.assertIn("Beenden erzwingen", html)
        self.assertNotIn("Beenden erzwingen", hilfe(plattform="desktop")["html"])


if __name__ == "__main__":
    unittest.main()
