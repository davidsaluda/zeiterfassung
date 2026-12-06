# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (nur aus dem Auftrag geschrieben, ohne den Bau zu kennen) für die WebKit-Stichprobe werkzeuge/pruefen/pruef_webkit.mjs
(Entscheidung des Entwicklers 05.12.2026: Safari automatisch mitprüfen). Hintergrund: Am 02.12.2026 lief am iPhone „Heute“ über den Pfeil,
weil calc-size() ohne Ersatzzeile stand (behoben in 203cf5a4); die Design-Prüfung (Chrome) und die Gecko-Stichprobe fanden es erst danach.

Gemessen 05.12.2026: Playwright-WebKit (Build 2388, Version/27.2) kennt calc-size(), round(), mod(), color-mix() und :has. Am Layout
allein ist der alte Fehler dort also nicht zu sehen; rot werden kann der alte Stand nur über die Prüfung „im Code genutzte Funktion ohne
Ersatzzeile davor“. Darum prüfen die Läufe hier „calc-size“ in der Ausgabe statt der Überlappung von „Heute“.

Annahmen über die Schnittstelle (wie pruef_gecko.mjs, Auftrag „nach dem Muster“): Rückgabe 0 und eine Zeile mit dem Grün-Text des Gate-Teils,
1 mit je Befund einer Zeile, 2 mit „WebKit: Prüfung lief nicht“; Schalter --web <Ordner> (wird HO_WEB); Prüf-Dienst mit PRUEF_PYTHON;
Zusammenfassung „(N Messungen“. Den Gate-Teil sucht der Test über den Skriptnamen in release.GATE, nicht über einen Konstantennamen.

release.py und das Skript gehen nicht in die Weitergabe: Fehlt release.py, werden alle Klassen übersprungen. Browser-Läufe nur über
127.0.0.1 mit Demo und Wegwerf-Ordnern; Routen, Rechenkern-Grenzfälle (Jahreswechsel, Schaltjahr, Feiertage, 0 Minuten, Mitternacht) und
JSON-Kopf/Origin treffen dieses Prüfwerkzeug nicht."""
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
try:
    from werkzeuge.bauen import release, weitergabe_bauen  # noqa: E402
except ImportError:                                           # in der Weitergabe nicht dabei
    release = weitergabe_bauen = None
try:
    from tests.test_pruef_webkit import DA as PLAYWRIGHT_DA  # noqa: E402  gleiche Bedingung wie die eigenen Läufe der Stichprobe
except ImportError:
    PLAYWRIGHT_DA = False

NAME = "pruef_webkit.mjs"
SKRIPT = os.path.join(WURZEL, "werkzeuge", "pruefen", NAME)
GECKO = "pruef_gecko.mjs"
DIESE_DATEI = os.path.basename(__file__)
GRUEN, BEFUND, LIEF_NICHT = 0, 1, 2                           # Rückgaben wie pruef_gecko.mjs
LIEF_NICHT_TEXT = "WebKit: Prüfung lief nicht"
FRIST = 300                                                   # Sekunden je Lauf: Ziel des Auftrags unter 5 min
MINDEST_MESSUNGEN = 12                                        # wie Gecko: 3 Seiten mit Kopf × 4 Breiten
HANDY_BREITEN, WEB_BREITE = (375, 390, 430), 1280             # iPhone-Profile und eine Web-Breite (Auftrag)
CSS_FUNKTIONEN = ("calc-size", "round(", "mod(", "color-mix", ":has")   # im Code genutzt, Safari-kritisch (Auftrag)
VOR_DER_KORREKTUR = "203cf5a4^"                               # grundlage.css mit calc-size ohne Ersatzzeile
MARKER = "webkit-gegenprobe-7f3a"                             # eindeutiger Konsolenfehler der künstlichen Gegenprobe
EIGENE_ADRESSEN = ("127.0.0.1", "localhost")
ADRESSE = re.compile(r"(?:https?|wss?)://([^/:\"'`\s$]+)")
MESSUNGEN = re.compile(r"\((\d+) Messungen")


def skript_text(test: unittest.TestCase) -> str:
    """Quelltext von pruef_webkit.mjs; fehlt das Skript, ist der Test rot (nicht übersprungen), denn im Quellprojekt gehört es dazu."""
    if not os.path.isfile(SKRIPT):
        test.fail(f"{NAME} fehlt in werkzeuge/pruefen")
    with open(SKRIPT, encoding="utf-8") as f:
        return f.read()


def webkit_teil() -> tuple | None:
    """Der Gate-Teil, dessen Befehl pruef_webkit.mjs startet, oder None."""
    return next((t for t in release.GATE if any(NAME in str(a) for a in t[1])), None)


def stichprobe(*argumente: str, python: str = sys.executable) -> tuple:
    """pruef_webkit.mjs starten (Prüf-Dienst mit python). -> (CompletedProcess, Sekunden)."""
    beginn = time.monotonic()
    r = subprocess.run(["node", SKRIPT, *argumente], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=FRIST,
                       env=dict(os.environ, PRUEF_PYTHON=python), cwd=WURZEL)
    return r, time.monotonic() - beginn


@unittest.skipUnless(release, "release.py fehlt (Weitergabe)")
class WebKitSkript(unittest.TestCase):
    """Statische Gegenproben am Skript: iPhone-Profile, Safari-kritische Funktionen, nur eigene Adressen, Playwright nicht im Repo."""

    def test_skript_da(self):
        """Die Stichprobe liegt neben pruef_gecko.mjs."""
        self.assertTrue(os.path.isfile(SKRIPT), f"{NAME} fehlt")

    def test_iphone_profile_und_web_breite(self):
        """375/390/430 px als iPhone (deviceScaleFactor 3, Touch, mobil) und 1280 px."""
        text = skript_text(self)
        for breite in (*HANDY_BREITEN, WEB_BREITE):
            self.assertRegex(text, rf"\b{breite}\b")
        self.assertRegex(text, r"deviceScaleFactor\s*:\s*3\b")
        self.assertRegex(text, r"hasTouch\s*:\s*true")
        self.assertRegex(text, r"isMobile\s*:\s*true")

    def test_safari_kritische_funktionen_genannt(self):
        """Jede im Auftrag genannte CSS-Funktion steht in der Liste der Prüfung (CSS.supports und Ersatzzeile)."""
        text = skript_text(self)
        self.assertIn("CSS.supports", text)
        for funktion in CSS_FUNKTIONEN:
            self.assertIn(funktion.rstrip("("), text, funktion)

    def test_nur_eigene_adressen(self):
        """Keine Adresse außer 127.0.0.1/localhost (keine Verbindung nach außen, test_keine_verbindung_nach_aussen)."""
        fremd = [h for h in ADRESSE.findall(skript_text(self)) if h not in EIGENE_ADRESSEN]
        self.assertEqual([], fremd)

    def test_playwright_nicht_im_repo(self):
        """Playwright ist Bauwerkzeug außerhalb des Repos: kein package.json, package-lock.json oder node_modules unter Versionskontrolle."""
        dateien = subprocess.run(["git", "-C", WURZEL, "ls-files"], capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
        self.assertEqual([], [d for d in dateien if re.search(r"(^|/)(node_modules/|package(-lock)?\.json$)", d)])

    def test_kein_erneuern(self):
        """Die Stichprobe misst nur; sie legt keine Referenzen ab."""
        self.assertNotIn("--erneuern", skript_text(self))


@unittest.skipUnless(release, "release.py fehlt (Weitergabe)")
class WebKitImGate(unittest.TestCase):
    """Wie Gecko (83d04c80): letzter Gate-Teil, nach der Gecko-Stichprobe, eigene Meldung bei Rückgabe 2, auch beim Fortsetzen, mit Zeitzeile."""

    def setUp(self):
        """Gate-Teil über den Skriptnamen suchen; ohne ihn ist jeder Test hier rot."""
        self.teil = webkit_teil()
        if self.teil is None:
            self.fail(f"kein Gate-Teil startet {NAME}")
        self.ablage = tempfile.TemporaryDirectory()
        self.addCleanup(self.ablage.cleanup)

    def lauf(self, rot: tuple | None = None):
        """Ersatz für release.LAUFEN: alles grün mit dem Grün-Text des jeweiligen Teils; rot = (Rückgabe, Ausgabe) nur für die WebKit-Stichprobe."""
        self.aufrufe = []

        def antwort(argv, **_art):
            """Befehl merken und beantworten."""
            text = " ".join(map(str, argv))
            self.aufrufe.append(text)
            if NAME in text and rot:
                return subprocess.CompletedProcess(argv, rot[0], rot[1], "")
            aus = "rot: 0, übersprungen: 0," if "tests_laufen" in text else next((t[2] for t in release.GATE if t[1][-1] in text), "")
            return subprocess.CompletedProcess(argv, 0, aus, "")
        return antwort

    def gate(self, rot: tuple | None = None) -> list:
        """release.gate() gegen die Attrappe, Zeitdatei im Temp-Ordner. -> Namen der grün gemerkten Teile."""
        gruen = []
        with mock.patch.object(release, "LAUFEN", self.lauf(rot)), mock.patch.object(release, "ABLAGE", self.ablage.name), \
                mock.patch.object(release, "gate_gruen", gruen.append), mock.patch.object(release, "uebersprungen_pruefen", lambda _a: None), \
                mock.patch("builtins.print"):
            release.gate()
        return gruen

    def test_letzter_teil_nach_gecko(self):
        """WebKit ist GATE[-1] und steht nach der Gecko-Stichprobe."""
        namen = [t[1][-1] for t in release.GATE]
        self.assertIs(self.teil, release.GATE[-1])
        self.assertTrue(any(GECKO in str(n) for n in namen[:-1]), namen)

    def test_gruen_text_nicht_leer(self):
        """Ohne Erwartungstext wäre Rückgabe 0 mit leerer Ausgabe grün."""
        self.assertTrue(self.teil[2].strip())
        self.assertNotEqual(self.teil[0], next(t[0] for t in release.GATE if any(GECKO in str(a) for a in t[1])))

    def test_gate_gruen_mit_zeitzeile(self):
        """Grünes Gate: WebKit läuft als letzter Befehl, wird grün gemerkt und bekommt eine Zeile in schrittzeiten.tsv."""
        gruen = self.gate()
        self.assertIn(NAME, self.aufrufe[-1])
        self.assertEqual(self.teil[0], gruen[-1])
        with open(os.path.join(self.ablage.name, release.ZEITEN), encoding="utf-8") as f:
            self.assertIn(f"\tGate {self.teil[0]}\n", f.read())

    def test_rueckgabe_2_eigene_meldung(self):
        """Lief nicht (Rückgabe 2): Abbruch mit eigener Meldung (nicht die von Gecko), nicht grün gemerkt."""
        with self.assertRaises(release.Abbruch) as fehler:
            self.gate((LIEF_NICHT, LIEF_NICHT_TEXT + ": WebKit fehlt\n"))
        self.assertNotEqual(release.GECKO_LIEF_NICHT, str(fehler.exception))
        self.assertIn("WebKit", str(fehler.exception))
        self.assertIn("lief nicht", str(fehler.exception))   # die allgemeine Meldung (Ausgang 2, Grün-Text fehlt) reicht nicht

    def test_befund_ist_rot(self):
        """Rückgabe 1 (Befund) bricht ab."""
        with self.assertRaises(release.Abbruch):
            self.gate((BEFUND, "WebKit: rot – 1 Befunde\n"))

    def test_null_ohne_gruen_text_ist_rot(self):
        """Rückgabe 0 ohne den Grün-Text ist rot (etwa Absturz ohne Ausgabe)."""
        with self.assertRaises(release.Abbruch):
            self.gate((GRUEN, ""))

    def test_fortsetzen_faehrt_webkit_nach_gecko(self):
        """--gate-fortsetzen fährt WebKit als letzten Teil und merkt ihn grün."""
        gruen = []
        with mock.patch.object(release, "LAUFEN", self.lauf()), mock.patch.object(release, "ABLAGE", self.ablage.name), \
                mock.patch.object(release, "gate_gruen", gruen.append), mock.patch.object(release, "tests_seit", lambda _a: None), \
                mock.patch.object(release, "design_fortsetzen", lambda _s: [release.DESIGN_GATE[1]]), \
                mock.patch.object(release, "bezug_auf_head", lambda: None), mock.patch("builtins.print"):
            release.gate_fortsetzen({"commit": "a" * 40, "befunde": []})
        self.assertIn(NAME, self.aufrufe[-1])
        self.assertLess(next(i for i, a in enumerate(self.aufrufe) if GECKO in a), len(self.aufrufe) - 1)
        self.assertIn(self.teil[0], gruen)


@unittest.skipUnless(weitergabe_bauen, "weitergabe_bauen.py fehlt (Weitergabe)")
class WeitergabeOhneWebKit(unittest.TestCase):
    """Die Stichprobe braucht pruef_design.py und Playwright: weder sie noch ihre Tests gehen in die Weitergabe-Kopie."""

    def test_skript_nicht_in_der_kopie(self):
        """pruef_webkit.mjs steht nicht in STAMM_DATEIEN."""
        self.assertNotIn(f"werkzeuge/pruefen/{NAME}", weitergabe_bauen.STAMM_DATEIEN)

    def test_werkzeug_tests_nicht_in_der_kopie(self):
        """Es gibt mindestens einen Werkzeug-Test zu WebKit (wie test_pruef_gecko.py), und jeder steht in OHNE_TESTS."""
        tests = [d for d in os.listdir(os.path.join(WURZEL, "tests")) if "webkit" in d.lower() and d.endswith(".py") and d != DIESE_DATEI]
        self.assertTrue(tests, "kein Werkzeug-Test zu WebKit in tests/")
        self.assertEqual([], [d for d in tests if d not in weitergabe_bauen.OHNE_TESTS])


@unittest.skipUnless(release, "release.py fehlt (Weitergabe)")
class EntwicklerNenntGrenze(unittest.TestCase):
    """ENTWICKLER.md beschreibt die Stichprobe und ihre Grenze: Playwright-WebKit unter Windows ist nicht iOS-Safari."""

    def test_grenze_beschrieben(self):
        """pruef_webkit.mjs und iOS stehen in ENTWICKLER.md."""
        with open(os.path.join(WURZEL, "ENTWICKLER.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(NAME in text, f"{NAME} fehlt in ENTWICKLER.md")
        self.assertRegex(text, r"(?s)WebKit.{0,400}iOS|iOS.{0,400}WebKit")


@unittest.skipUnless(release, "release.py fehlt (Weitergabe)")
class NacharbeitRunde1(unittest.TestCase):
    """Befunde der Prüfrunde 1: Doku im Abschnitt „Release“, Grün-Bedingung der Vorlage, Name der Rückgabe 2, Konsole der Startseite."""

    def lesen(self, *pfad: str) -> str:
        """Text einer Datei im Repo."""
        with open(os.path.join(WURZEL, *pfad), encoding="utf-8") as f:
            return f.read()

    def test_release_abschnitt_nennt_webkit(self):
        """Die Gate-Liste unter „Release“ nennt die WebKit-Stichprobe und ihre Zeitzeile, das Fortsetzen fährt beide Stichproben."""
        text = self.lesen("ENTWICKLER.md")
        self.assertIn("Gate WebKit-Stichprobe", text)
        self.assertIn("ganze Gecko- und WebKit-Stichprobe", text)
        self.assertNotIn("letzter Teil des Release-Gates (auch beim Fortsetzen", text)

    def test_kein_privater_pfad_und_keine_zweite_versionsstelle(self):
        """ENTWICKLER.md geht in die Quelltext-Kopie: kein Pfad des Entwickler-PCs, keine Playwright-Version (steht in OPTIMIERUNG.md)."""
        text = self.lesen("ENTWICKLER.md")
        self.assertNotRegex(text, r"[A-Za-z]:[/\\]ClaudeTemp")
        self.assertNotIn("playwright@", text)

    def test_vorlage_gruen_nur_mit_webkit(self):
        """Die Release-Vorlage verlangt für ein grünes Gate auch „WebKit: grün“."""
        self.assertRegex(self.lesen(".claude", "workflows", "vorlagen", "release.js"), r"„Gecko: grün“ und „WebKit: grün“")

    def test_rueckgabe_2_heisst_stichprobe(self):
        """Die Rückgabe „lief nicht“ gilt für beide Stichproben und heißt danach."""
        self.assertEqual(LIEF_NICHT, release.STICHPROBE_NICHT_GELAUFEN)
        self.assertFalse(hasattr(release, "GECKO_NICHT_GELAUFEN"))

    def test_startseite_konsole_und_pflegeregel(self):
        """Konsolenfehler der Startseite zählen („start: Konsole“); der Kopf nennt die Pflege von SAFARI_FEHLT."""
        text = skript_text(self)
        self.assertIn("start: Konsole", text)
        self.assertRegex(text.split("import ", 1)[0], r"Neue Safari-Lücken von Hand in SAFARI_FEHLT eintragen")


@unittest.skipUnless(release, "release.py fehlt (Weitergabe)")
class NacharbeitRunde2(unittest.TestCase):
    """Befunde der Prüfrunde 2: __main__ am Ende, kein privater Pfad im Skript, gleiche Überspring-Bedingung, Kommentare beim Entfernen,
    Meldung der Gecko-Stichprobe bei Last."""

    def test_main_block_am_dateiende(self):
        """test_pruef_webkit.py startet direkt alle Klassen: der __main__-Block ist die letzte Anweisung."""
        with open(os.path.join(WURZEL, "tests", "test_pruef_webkit.py"), encoding="utf-8") as f:
            letzte = ast.parse(f.read()).body[-1]
        self.assertIsInstance(letzte, ast.If)
        self.assertIn("__main__", ast.unparse(letzte.test))

    def test_kein_privater_pfad_im_skript(self):
        """Der Kopf von pruef_webkit.mjs nennt keine Berichte-Ablage des Entwickler-PCs."""
        self.assertNotRegex(skript_text(self), r"[A-Za-z]:[/\\]Vaults")

    def test_laeufe_ohne_playwright_uebersprungen(self):
        """WebKitLaeufe springt wie test_pruef_webkit.py über, wenn Playwright fehlt (gleiche Bedingung)."""
        with open(__file__, encoding="utf-8") as f:
            kopf = f.read().split("\nclass WebKitLaeufe", 1)[0].rsplit("@unittest.skipUnless", 1)[1]
        self.assertIn("PLAYWRIGHT_DA", kopf)

    @unittest.skipUnless(shutil.which("node") and os.path.isfile(SKRIPT), "node oder pruef_webkit.mjs fehlt")
    def test_entfernen_laesst_kommentare_heil(self):
        """Ein Kommentar mit calc-size( zerschneidet das CSS nicht: Kommentare fallen vor ENTFERNEN weg, die Angabe danach fällt weg."""
        url = "file:///" + SKRIPT.replace(os.sep, "/")
        css = "a{/* Ersatz: calc-size(auto) */color:red;width:calc-size(auto,size)}"
        r = subprocess.run(["node", "--input-type=module", "-e", f"import {{wieSafari}} from {url!r}; console.log(wieSafari({css!r}))"],
                           capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=WURZEL)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("a{color:red;}", r.stdout.strip())

    def test_gecko_meldung_nennt_last(self):
        """Rückgabe 2 der Gecko-Stichprobe kommt auch, wenn Firefox unter Last nicht antwortet; die Meldung sagt das."""
        self.assertIn("antwortet nicht (Last)", release.GECKO_LIEF_NICHT)


@unittest.skipUnless(release, "release.py fehlt (Weitergabe)")
class NacharbeitRunde3(unittest.TestCase):
    """Befunde der Prüfrunde 3: ENTFERNEN trifft keine @supports-Bedingung, cssPruefen prüft Antwort und Frist, Grenze „nur CSS-Dateien“."""

    GRENZE = "Nur CSS-Dateien, kein <style> in index.html und keine style-Angaben aus JavaScript."

    @unittest.skipUnless(shutil.which("node") and os.path.isfile(SKRIPT), "node oder pruef_webkit.mjs fehlt")
    def test_supports_bedingung_bleibt_heil(self):
        """Die übliche Ersatzform @supports (calc-size) bleibt lesbar; die Angabe im Block fällt weg, die Regel danach bleibt."""
        url = "file:///" + SKRIPT.replace(os.sep, "/")
        css = "@supports (width:calc-size(auto,size)){.a{width:calc-size(auto,size)}} .b{color:red}"
        r = subprocess.run(["node", "--input-type=module", "-e", f"import {{wieSafari}} from {url!r}; console.log(wieSafari({css!r}))"],
                           capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=WURZEL)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("@supports (width:calc-size(auto,size)){.a{}} .b{color:red}", r.stdout.strip())

    def test_css_abruf_mit_frist_und_status(self):
        """Ein CSS-Abruf mit 404/500 oder ohne Antwort endet mit Rückgabe 2, statt den Fehlertext als CSS zu lesen."""
        text = skript_text(self)
        self.assertRegex(text, r"AbortSignal\.timeout\(START_MS\)")
        self.assertRegex(text, r"if \(!antwort\.ok\) throw")

    def test_grenze_nur_css_dateien_genannt(self):
        """Kopf des Skripts und ENTWICKLER „WebKit-Stichprobe“ nennen, dass <style> und style-Angaben aus JS nicht geprüft werden."""
        self.assertIn(self.GRENZE, re.sub(r"\s*\n//\s*", " ", skript_text(self).split("import ", 1)[0]))
        with open(os.path.join(WURZEL, "ENTWICKLER.md"), encoding="utf-8") as f:
            abschnitt = next(z for z in f if z.startswith("- **WebKit-Stichprobe"))
        self.assertIn(self.GRENZE, abschnitt.replace("`", ""))


@unittest.skipUnless(release and PLAYWRIGHT_DA and shutil.which("node") and os.path.isfile(SKRIPT),
                     "release.py, Playwright mit WebKit, node oder pruef_webkit.mjs fehlt")
class WebKitLaeufe(unittest.TestCase):
    """Echte Läufe (Playwright-WebKit, je höchstens FRIST): rot gegen den alten und einen künstlich kaputten Stand, grün gegen heute.
    Rückgabe 2 heißt „lief nicht“ (Playwright oder WebKit fehlen), nie ein Befund der App."""

    def kopie_mit(self, ordner: str, aenderungen: dict) -> str:
        """app/web nach ordner/web kopieren und je Datei (relativ) den Inhalt ersetzen (bytes) oder anhängen (str). -> Pfad."""
        web = os.path.join(ordner, "web")
        shutil.copytree(os.path.join(WURZEL, "app", "web"), web)
        for name, inhalt in aenderungen.items():
            ziel = os.path.join(web, *name.split("/"))
            if isinstance(inhalt, bytes):
                with open(ziel, "wb") as f:
                    f.write(inhalt)
            else:
                with open(ziel, "a", encoding="utf-8") as f:
                    f.write(inhalt)
        return web

    def test_alter_stand_rot(self):
        """grundlage.css vor 203cf5a4 (calc-size ohne Ersatzzeile): Rückgabe 1 und calc-size im Befund."""
        try:
            alt = subprocess.run(["git", "-C", WURZEL, "show", f"{VOR_DER_KORREKTUR}:app/web/grundlage.css"], capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("Git-Geschichte fehlt")
        with tempfile.TemporaryDirectory() as ordner:
            r, _ = stichprobe("--web", self.kopie_mit(ordner, {"grundlage.css": alt}))
        self.assertEqual(BEFUND, r.returncode, r.stdout + r.stderr)
        self.assertIn("calc-size", r.stdout)

    def test_kuenstlich_kaputt_rot(self):
        """calc-size ohne Ersatzzeile in einer Seiten-CSS (nicht grundlage.css) und ein Konsolenfehler: beide gemeldet."""
        kaputt = {"seiten/monat.css": "\n.webkit-gegenprobe{width:calc-size(auto,size)}\n",
                  "grundlage.js": f'\nconsole.error("{MARKER}");\n'}
        with tempfile.TemporaryDirectory() as ordner:
            r, _ = stichprobe("--web", self.kopie_mit(ordner, kaputt))
        self.assertEqual(BEFUND, r.returncode, r.stdout + r.stderr)
        self.assertIn("calc-size", r.stdout)
        self.assertIn(MARKER, r.stdout)

    def test_heutiger_stand_gruen_unter_5_min(self):
        """app/web: Rückgabe 0, Grün-Text des Gate-Teils, mindestens 12 Messungen, unter FRIST Sekunden."""
        teil = webkit_teil()
        r, dauer = stichprobe()
        self.assertEqual(GRUEN, r.returncode, r.stdout + r.stderr)
        self.assertIsNotNone(teil, f"kein Gate-Teil startet {NAME}")
        self.assertIn(teil[2], r.stdout)
        treffer = MESSUNGEN.search(r.stdout)
        self.assertIsNotNone(treffer, r.stdout)
        self.assertGreaterEqual(int(treffer.group(1)), MINDEST_MESSUNGEN)
        self.assertLess(dauer, FRIST)

    def test_startfehler_rueckgabe_2(self):
        """Prüf-Dienst startet nicht (Python fehlt): Rückgabe 2 und „Prüfung lief nicht“, ohne Absturz von node."""
        r, _ = stichprobe(python=os.path.join(WURZEL, "gibt-es-nicht.exe"))
        self.assertEqual(LIEF_NICHT, r.returncode, r.stdout + r.stderr)
        self.assertIn(LIEF_NICHT_TEXT, r.stdout + r.stderr)
        self.assertNotIn("node:", r.stderr)


if __name__ == "__main__":
    unittest.main()
