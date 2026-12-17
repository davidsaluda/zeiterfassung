# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abnahme Android 16.12.2026: PDF speichert über den Speichern-Dialog (nie über den Öffnen-Dialog in eine fremde Datei), Ansage zu Rückgängig
am Touch-Gerät, Toast nach dem Ausblenden leer, Sicherungs-Seite ohne Springen, Knöpfe nicht markierbar, Hinweis zum Cloud-Ordner,
einheitliche Dateinamen der Exporte und ein Prüfwerkzeug, das keine alte Oberfläche liest."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import webtext  # noqa: E402
from test_webapp import js_auszug  # noqa: E402

STAMM = os.path.join(HIER, "..")
JAVA = os.path.join(STAMM, "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java")
EMULATOR = os.path.join(STAMM, "werkzeuge", "pruefen", "pruef_emulator.py")
ABLAUF = os.path.join(STAMM, "werkzeuge", "pruefen", "ablauf_pruefen.py")
NODE = shutil.which("node")
NUR_QUELLPROJEKT = "Prüfwerkzeug fehlt (Weitergabe-Kopie)"


def lesen(pfad: str) -> str:
    """Liest eine Datei als Text."""
    with open(pfad, encoding="utf-8") as datei:
        return datei.read()


def node(prog: str) -> str:
    """Führt prog mit node aus. -> Standardausgabe."""
    return subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", check=True).stdout


def block(text: str, kopf: str) -> str:
    """Inhalt des Blocks, der mit kopf (endet auf „{“) beginnt, bis zur passenden schließenden Klammer."""
    anfang, tiefe = text.index(kopf) + len(kopf), 1
    for stelle in range(anfang, len(text)):
        tiefe += {"{": 1, "}": -1}.get(text[stelle], 0)
        if tiefe == 0:
            return text[anfang:stelle]
    raise ValueError(kopf)


class PdfSpeichernAndroid(unittest.TestCase):
    """HOCH: „PDF“ öffnete in der Hülle den Öffnen-Dialog (ACTION_OPEN_DOCUMENT */*) und überschrieb die dort gewählte Datei (etwa eine Sicherung .db)."""

    def setUp(self):
        """Rumpf von onShowFileChooser ohne Kommentare."""
        java = re.sub(r"(?:^|(?<=\s))//[^\n]*", "", lesen(JAVA), flags=re.M)
        self.wahl = block(java, "public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> antwort, FileChooserParams p) {")

    def test_speichern_nur_mit_create_document(self):
        """Speichermodus (showSaveFilePicker): Speichern-Dialog des Geräts mit Namensfeld, die Person wählt Ort und Namen selbst."""
        self.assertIn("FileChooserParams.MODE_SAVE", self.wahl)
        self.assertIn("Intent.ACTION_CREATE_DOCUMENT", self.wahl)
        self.assertIn("Intent.EXTRA_TITLE", self.wahl)

    def test_oeffnen_nur_fuer_die_oeffnen_modi(self):
        """OPEN_DOCUMENT nur bei MODE_OPEN und MODE_OPEN_MULTIPLE; jeder andere Modus (Ordner, künftige) bekommt nichts."""
        self.assertIn("FileChooserParams.MODE_OPEN", self.wahl)
        self.assertIn("FileChooserParams.MODE_OPEN_MULTIPLE", self.wahl)
        self.assertRegex(self.wahl, r"antwort\.onReceiveValue\(null\)")

    @unittest.skipUnless(NODE, "node fehlt")
    def test_pdf_in_der_huelle_ueber_den_download(self):
        """pdfSpeichern nimmt in der Android-Hülle den Download (DownloadListener, CREATE_DOCUMENT mit dem Namen des Servers), nie showSaveFilePicker."""
        js = webtext.lesen("grundlage.js")
        prog = "\n".join(["let picker = 0; const location = {href: ''}, window = {showSaveFilePicker: () => { picker++; }};",
                          "const PLATTFORM = 'android', amHandy = () => true, teilenMoeglich = () => false, pdfName = () => 'x.pdf';",
                          js_auszug(js, "pdfSpeichern"),
                          "pdfSpeichern('api/monatsnachweis/2026/11.pdf').then(() => process.stdout.write(location.href + '|' + picker));"])
        self.assertEqual(node(prog), "api/monatsnachweis/2026/11.pdf|0")


@unittest.skipUnless(NODE, "node fehlt")
class RueckgaengigAnsage(unittest.TestCase):
    """Bildschirmleser: „Rückgängig mit Strg+Z“ nur mit Tastatur oder Maus; am Touch-Gerät ohne beides der Knopf."""

    def ansage(self, fein: bool) -> str:
        """Ansage bei (any-pointer: fine) = fein."""
        js = webtext.lesen("bausteine/rueckgaengig.js")
        prog = "\n".join([f"const window = {{matchMedia: q => ({{matches: q.includes('fine') && {str(fein).lower()}}})}};",
                          js_auszug(js, "RUECK_ANSAGE_TOUCH"), js_auszug(js, "RUECK_ANSAGE"),
                          js_auszug(js, "rueckAnsage"), "process.stdout.write(rueckAnsage());"])
        return node(prog)

    def test_touch_ohne_tastatur(self):
        self.assertNotIn("Strg", self.ansage(False))
        self.assertIn("„Rückgängig“", self.ansage(False))

    def test_mit_maus_oder_tastatur(self):
        self.assertEqual(self.ansage(True), "Rückgängig mit Strg+Z möglich.")


@unittest.skipUnless(NODE, "node fehlt")
class ToastNachDemAusblenden(unittest.TestCase):
    """#toast blieb nach dem Ausblenden (opacity:0) mit Text und role=status im Bedienungsbaum; TalkBack erreichte die alte Meldung."""

    def test_text_weg_nach_dem_ausblenden(self):
        js = webtext.lesen("darstellung.js")
        attrappe = ("let uhren = [];const feld = {classList: {toggle() {}, add() {}, remove() {}}, setAttribute() {}, textContent: ''};"
                    "const toastFeld = () => feld, toastDauer = () => 1, festText = t => t;"
                    "const setTimeout = (f, ms) => uhren.push(f), clearTimeout = () => 0;")
        prog = "\n".join([attrappe, js_auszug(js, "TOAST_AUSBLENDEN_MS"), js_auszug(js, "toast"),
                          "toast('Wiederhergestellt'); while (uhren.length) uhren.shift()(); process.stdout.write('[' + feld.textContent + ']');"])
        self.assertEqual(node(prog), "[]")


class SicherungOhneSpringen(unittest.TestCase):
    """Daten > Sicherung zeigte in Android und Web-App erst die allgemeine Karte und sprang nach etwa 1 s um; ein Tipp traf ein anderes Element."""

    def setUp(self):
        """Liest sicherung.js."""
        self.js = webtext.lesen("seiten/sicherung.js")

    @unittest.skipUnless(NODE, "node fehlt")
    def test_karten_erst_nach_dem_laden(self):
        """Mit verschlüsselter Sicherung (android, browser) stehen die Karten verdeckt hinter einer Ladeanzeige, am Server sofort."""
        def seite(plattform):
            """HTML von seiteSicherung() für die Plattform."""
            prog = "\n".join([f"const PLATTFORM = '{plattform}', FERN = false, window = {{}};", "const kl = () => '', modulAn = () => true, pwForm = inhalt => inhalt;",
                              js_auszug(self.js, "ZSICH_FASSUNGEN"), js_auszug(self.js, "PRUEFEN_LAUFENDE_UHR"),
                              js_auszug(self.js, "WH_ARTEN_DB"), js_auszug(self.js, "WH_LABEL_DB"), js_auszug(self.js, "WH_ZSICH_TEXT"),
                              js_auszug(self.js, "PAPIERKORB_TEXT"), js_auszug(self.js, "seiteSicherung"), "process.stdout.write(seiteSicherung());"])
            return node(prog)
        android = seite("android")
        self.assertIn('id="sich-lade"', android)
        self.assertRegex(android, r'id="sichern-karte" hidden')
        self.assertRegex(android, r'id="wiederherstellen-karte" hidden')
        server = seite("server")
        self.assertNotIn("sich-lade", server)
        self.assertNotIn(" hidden>", server.split("wh-zsich")[0])

    def test_sich_info_deckt_auf(self):
        """sichInfo wartet auf die verschlüsselte Sicherung und deckt die Karten danach immer auf, auch nach einem Fehler."""
        rumpf = js_auszug(self.js, "sichInfo")
        self.assertIn("await handySicherung()", rumpf)
        self.assertIn("sicherungAufdecken()", rumpf.split("} catch (e) {}")[1])


class SicherungHinweise(unittest.TestCase):
    """Rückmeldung nach „Passwort festlegen“ sichtbar, Hinweis zum gemeinsamen Cloud-Ordner, „Datei auswählen“ nicht markierbar."""

    def setUp(self):
        """Liest sicherung.js."""
        self.js = webtext.lesen("seiten/sicherung.js")

    def test_passwort_meldung_im_bild(self):
        rumpf = js_auszug(self.js, "handyPasswort")
        self.assertRegex(rumpf, r'\$\("#hs-pw-meldung"\)\.scrollIntoView\(')

    def test_cloud_ordner_auch_fuer_den_sync(self):
        self.assertIn("HANDY_ORDNER_SYNC", js_auszug(self.js, "handySichernHtml"))
        self.assertIn("Derselbe Ordner dient auch zum Synchronisieren", js_auszug(self.js, "HANDY_ORDNER_SYNC"))

    def test_knoepfe_nicht_markierbar(self):
        css = webtext.lesen("grundlage.css")
        self.assertRegex(css, r"\nbutton,\.btn\{[^}]*-webkit-user-select:none;user-select:none")


class DateinamenEinheitlich(unittest.TestCase):
    """Vorgeschlagene Dateinamen der Downloads beginnen alle mit „Zeiterfassung-…“; gespeicherte Namen (Nachtsicherung,
    verschlüsselte Sicherung, Synchronisieren) bleiben, sonst fänden alte Stände sie nicht."""

    def test_keine_kleinen_namen_in_den_routen(self):
        quelle = "".join(lesen(os.path.join(STAMM, "app", "routen", d)) for d in ("routen_export.py", "routen_sicherung.py"))
        self.assertEqual(re.findall(r'"zeiterfassung-[^"]*"', quelle), [])


@unittest.skipUnless(os.path.isfile(EMULATOR), NUR_QUELLPROJEKT)
class EmulatorKnoten(unittest.TestCase):
    """pruef_emulator.knoten las nach einem gescheiterten „uiautomator dump“ die alte /sdcard/ui.xml (Fehltipps auf eine frühere Seite)."""

    def setUp(self):
        """Lädt pruef_emulator.py ohne Befehl (sys.argv leer), damit beim Laden nichts mit adb geschieht."""
        spez = importlib.util.spec_from_file_location("pruef_emulator_1612", EMULATOR)
        self.emu = importlib.util.module_from_spec(spez)
        with mock.patch("sys.argv", ["pruef_emulator.py"]):
            spez.loader.exec_module(self.emu)

    def laufen(self, dumps: list):
        """knoten mit einer adb-Attrappe: dumps = Ergebnis je Dump-Versuch (True: neue Datei). -> (Ergebnis oder Ausnahme, Aufrufe)."""
        aufrufe, stand = [], {"datei": "<hierarchy><node text=\"alt\" bounds=\"[0,0][1,1]\"/></hierarchy>"}
        folge = iter(dumps)

        def adb(*a, roh=False):
            """Attrappe für adb: löscht, dumpt (nach dumps) und liest die Datei."""
            aufrufe.append(a)
            if a[:3] == ("shell", "rm", "-f"):
                stand["datei"] = ""
            elif a[:3] == ("shell", "uiautomator", "dump"):
                if next(folge):
                    stand["datei"] = "<hierarchy><node text=\"neu\" bounds=\"[0,0][1,1]\"/></hierarchy>"
                    return "UI hierchary dumped to: /sdcard/ui.xml"
                return "ERROR: could not get idle state."
            elif a[:2] == ("shell", "cat"):
                return stand["datei"] or "cat: /sdcard/ui.xml: No such file or directory"
            return ""
        with mock.patch.object(self.emu, "adb", adb), mock.patch.object(self.emu.time, "sleep", lambda s: None):
            try:
                return self.emu.knoten(), aufrufe
            except Exception as fehler:          # noqa: BLE001 – der Test prüft die Art
                return fehler, aufrufe

    def test_nie_die_alte_datei(self):
        ergebnis, aufrufe = self.laufen([False, True])
        self.assertEqual([k[0] for k in ergebnis], ["neu"])
        self.assertIn(("shell", "rm", "-f", "/sdcard/ui.xml"), aufrufe)

    def test_klarer_fehler_nach_drei_versuchen(self):
        ergebnis, aufrufe = self.laufen([False, False, False, False])
        self.assertIsInstance(ergebnis, self.emu.DumpFehler)
        self.assertEqual(sum(1 for a in aufrufe if a[:3] == ("shell", "uiautomator", "dump")), 3)

    def test_tipp_von_unten(self):
        """tipp <Text> -1 trifft den untersten gleichen Text (die Tableiste), ohne n den ersten (Nachbesserung 2: „Homeoffice“ der Suche)."""
        getippt = []
        knoten = [("Homeoffice", 400, 2150, 600, 2280, False), ("Homeoffice", 400, 1100, 700, 1200, False)]   # Tableiste zuerst im Dump
        with mock.patch.object(self.emu, "knoten", lambda: knoten), mock.patch.object(self.emu.time, "sleep", lambda s: None), \
                mock.patch.object(self.emu, "adb", lambda *a, roh=False: getippt.append(a[-1]) if a[:3] == ("shell", "input", "tap") else ""):
            self.emu.lauf("tipp", ["Homeoffice", "-1"])
            self.emu.lauf("tipp", ["Homeoffice"])
        self.assertEqual(getippt, ["2215", "2215"])
        with mock.patch.object(self.emu, "knoten", lambda: knoten[::-1]), mock.patch.object(self.emu.time, "sleep", lambda s: None), \
                mock.patch.object(self.emu, "adb", lambda *a, roh=False: getippt.append(a[-1]) if a[:3] == ("shell", "input", "tap") else ""):
            self.emu.lauf("tipp", ["Homeoffice", "-1"])
        self.assertEqual(getippt[-1], "2215")

    def test_tipp_rollt_ziel_hinter_der_navigation_frei(self):
        """Abnahme 16.12.2026: Ein Ziel, dessen Mitte hinter der unteren Navigation (#nav) oder dem Blatt-Fuß liegt, traf den Deckel.
        Liegt die Mitte in einem später gezeichneten Element (Navigation, Fuß), rollt tipp erst und tippt dann."""
        ziel = ("Urlaub", 0, 2100, 1080, 2250, False)
        deckel = ("Zeit", 200, 2150, 400, 2280, False)                       # Tableiste nach dem Inhalt im Dump
        frei = ("Urlaub", 0, 1500, 1080, 1650, False)
        dumps, aufrufe = iter([[ziel, deckel], [frei, deckel]]), []
        with mock.patch.object(self.emu, "knoten", lambda: next(dumps)), mock.patch.object(self.emu.time, "sleep", lambda s: None), \
                mock.patch.object(self.emu, "adb", lambda *a, roh=False: aufrufe.append(a[2]) or ""):
            self.emu.lauf("tipp", ["Urlaub"])
        self.assertEqual(aufrufe, ["swipe", "tap"])

    def test_tipp_gleiche_zeile_ist_kein_deckel(self):
        """Elemente derselben Zeile (Tableiste neben Tableiste, Knopf neben Knopf) verdecken einander nicht."""
        links, rechts = ("Live-Stand", 0, 2150, 200, 2280, False), ("Zeit", 200, 2150, 400, 2280, False)
        aufrufe = []
        with mock.patch.object(self.emu, "knoten", lambda: [links, rechts]), mock.patch.object(self.emu.time, "sleep", lambda s: None), \
                mock.patch.object(self.emu, "adb", lambda *a, roh=False: aufrufe.append(a[2]) or ""):
            self.emu.lauf("tipp", ["Live-Stand", "-1"])
        self.assertEqual(aufrufe, ["tap"])

    def test_tipp_kleiner_mittiger_knopf_ist_kein_deckel(self):
        """Nachbesserung 1: Der Stempelknopf #fab (kleiner, mittig in der Leiste, im Dump nach dem linken Nav-Link) deckt dessen Mitte, reicht
        aber nicht bis unter den Link. Nur Elemente, die bis unter das Ziel reichen, decken; sonst rollte tipp 14-mal und fand nichts."""
        links, fab = ("Live-Stand", 0, 2150, 200, 2290, False), ("Stempeluhr", 200, 2158, 330, 2282, False)
        aufrufe = []
        with mock.patch.object(self.emu, "knoten", lambda: [links, fab]), mock.patch.object(self.emu.time, "sleep", lambda s: None), \
                mock.patch.object(self.emu, "adb", lambda *a, roh=False: aufrufe.append(a[2]) or ""):
            self.emu.lauf("tipp", ["Live-Stand", "-1"])
        self.assertEqual(aufrufe, ["tap"])

    def test_docstring_zur_release_apk_im_emulator(self):
        """Im Abbild API 37 (x86_64) läuft die Release-APK per ARM-Übersetzung; der Docstring behauptete, sie lasse sich nicht installieren."""
        self.assertIn("ARM-Übersetzung", self.emu.__doc__)
        self.assertNotIn("nicht installieren", self.emu.__doc__)


@unittest.skipUnless(os.path.isfile(ABLAUF), NUR_QUELLPROJEKT)
class AblaufPdfDialog(unittest.TestCase):
    """Ablauf-Prüfung Android: der Knopf „PDF“ muss den Speichern-Dialog (CREATE_DOCUMENT) starten, nie den Öffnen-Dialog."""

    def setUp(self):
        """Lädt ablauf_pruefen.py."""
        sys.path.insert(0, os.path.join(STAMM, "werkzeuge", "pruefen"))
        spez = importlib.util.spec_from_file_location("ablauf_pruefen_1612", ABLAUF)
        self.ablauf = importlib.util.module_from_spec(spez)
        spez.loader.exec_module(self.ablauf)

    def test_befunde(self):
        start = "I ActivityTaskManager: START u0 {act=android.intent.action.%s cat=[android.intent.category.OPENABLE] typ=%s} from uid 10238 (de.zeiterfassung.app)"
        self.assertEqual(self.ablauf.pdf_dialog_befunde(start % ("CREATE_DOCUMENT", "application/pdf")), [])
        self.assertTrue(self.ablauf.pdf_dialog_befunde(start % ("OPEN_DOCUMENT", "*/*")))
        self.assertTrue(self.ablauf.pdf_dialog_befunde(""))
        self.assertTrue(self.ablauf.pdf_dialog_befunde(start % ("CREATE_DOCUMENT", "application/octet-stream")))   # Typ muss PDF sein

    def test_weg_schaltet_monatsnachweis_ein(self):
        """Nachbesserung 16.12.2026 (extra3): Der Monatsnachweis ist ab Werk aus (konfig.STANDARD, nur „Nur Büro“). Nach frischer Installation
        stand er nicht unter „Menü“ › „Oft“, „tipp Monatsnachweis“ traf nichts und der PDF-Schritt war rot. Der Weg schaltet die Module vorher
        über die Voreinstellung „Alles“ ein."""
        sys.path.insert(0, os.path.join(STAMM, "app"))
        from daten import konfig
        self.assertIn(konfig.MONATSNACHWEIS, konfig.STANDARD["module_aus"])
        weg = list(self.ablauf.PDF_WEG)
        self.assertIn("Alles", weg)
        self.assertLess(weg.index("Alles"), weg.index("Monatsnachweis"))
        self.assertEqual(weg[weg.index("Alles") + 2:weg.index("Monatsnachweis")], ["tipp", "Menü", "--", "tipp"])

    def test_protokoll_mit_startzeile(self):
        """Die Startzeile des Dialogs aus dem Logcat liegt als Beleg in belege/pdf-dialog-protokoll.txt."""
        zeile = ("I ActivityTaskManager: START u0 {act=android.intent.action.CREATE_DOCUMENT cat=[android.intent.category.OPENABLE] "
                 "typ=application/pdf} from uid 10238 (de.zeiterfassung.app)")
        a = self.ablauf
        a.adb = lambda *x: ("andere Zeile\n" + zeile + "\n") if x[:2] == ("logcat", "-d") else ""
        a.bedienen = lambda *x, **k: ""
        a.start_einmal = lambda: ([(1.0, False, True)], [])
        with tempfile.TemporaryDirectory() as belege:
            a.pdf_dialog_pruefen(belege)
            with open(os.path.join(belege, "pdf-dialog-protokoll.txt"), encoding="utf-8") as f:
                inhalt = f.read()
        self.assertIn(zeile, inhalt)
        self.assertNotIn("andere Zeile", inhalt)

    def test_zweiter_start_wenn_system_ui_hing(self):
        """Nachbesserung 2: Bleibt nach der PDF-Prüfung die erste Seite aus, weil System UI hing, startet die App einmal neu."""
        zeile = "START u0 {act=android.intent.action.CREATE_DOCUMENT typ=application/pdf} from uid 10238 (de.zeiterfassung.app)"
        a, starts = self.ablauf, []
        a.adb = lambda *x: (f"I ActivityTaskManager: {zeile}\nE ActivityManager: ANR in com.android.systemui\n") if x[:2] == ("logcat", "-d") else ""
        a.bedienen = lambda *x, **k: ""
        a.start_einmal = lambda: (starts.append(1), ([(1.0, False, len(starts) > 1)], []))[1]
        with tempfile.TemporaryDirectory() as belege:
            a.pdf_dialog_pruefen(belege)
        self.assertEqual(len(starts), 2)

    def test_dialog_wird_beendet_nicht_nur_zurueck(self):
        """Nachbesserung 3 (17.12.2026): Merkt sich die Ordnerauswahl einen Unterordner (etwa nach einer Wahl des Cloud-Ordners am selben
        Emulator), führt BACK nur eine Ebene hinauf; der Dialog blieb vorn, und nach dem Neustart fehlte „Erster Start“. Darum wird die
        Ordnerauswahl des Emulators (ablauf_pruefen.ORDNERAUSWAHL) beendet."""
        zeile = ("START u0 {act=android.intent.action.CREATE_DOCUMENT typ=application/pdf "
                 "cmp=com.google.android.documentsui/com.android.documentsui.picker.PickActivity} from uid 10238 (de.zeiterfassung.app)")
        a, befehle = self.ablauf, []
        a.adb = lambda *x: (befehle.append(x), f"I ActivityTaskManager: {zeile}\n" if x[:2] == ("logcat", "-d") else "")[1]
        a.bedienen = lambda *x, **k: ""
        a.start_einmal = lambda: ([(1.0, False, True)], [])
        with tempfile.TemporaryDirectory() as belege:
            a.pdf_dialog_pruefen(belege)
        self.assertIn(("shell", "am", "force-stop", "com.google.android.documentsui"), befehle)
        self.assertIn(("shell", "am", "force-stop", "com.android.documentsui"), befehle)   # AOSP-Abbild (API 34, „default“)


@unittest.skipUnless(os.path.isfile(EMULATOR), NUR_QUELLPROJEKT)
class EmulatorZustaende(unittest.TestCase):
    """pruef_emulator.py zustaende: Die Kette bis 11-pdf-speichern schließt das Tag-Blatt mit dessen echtem Knopf. Mit „Abbrechen“ blieb das Blatt
    offen, „Menü“, „Monatsnachweis“ und „PDF“ trafen nichts, und Zustand 11 zeigte nie den Speichern-Dialog (Nachbesserung 16.12.2026)."""

    def test_tag_blatt_schliessen_mit_echtem_knopf(self):
        with open(os.path.join(STAMM, "app", "web", "bausteine", "tagblatt.js"), encoding="utf-8") as f:
            knopf = re.search(r'TAG_SCHLIESSEN = "([^"]+)"', f.read())[1]
        with open(EMULATOR, encoding="utf-8") as f:
            monat = re.search(r'\("04-monat", \[(.*)\]\),', f.read())[1]
        self.assertIn(f'("tipp", "{knopf}")', monat)

    def test_wege_folgen_der_navigation(self):
        """Nachbesserung 2: Die Zustände 04 und 06 bis 10 tippten „Monat“, „Export“, „Jahr“ und „Urlaub“ ohne ihren Bereich (NICHT GEFUNDEN) und
        „feld“ auf einer Seite ohne Eingabefeld (KEIN FELD 1). Nachgespielt mit der Navigation am Handy: Tableiste (HANDY_NAV), Reiter nur im eigenen
        Bereich, „Menü“ mit „Oft“ (MENUE_OFT) und den übrigen Bereichen; „feld“ nur im Tag-Blatt oder auf der Suche. Die Tableiste wird mit
        n = -1 (unterster Treffer) getippt: „Homeoffice“ traf am Emulator sonst den Ort-Schalter der Suche, „Zeit“ steht auch als Seitentitel da.
        Nachbesserung 16.12.2026 (extra3): Ein Eintrag unter „Oft“, dessen Modul ab Werk aus ist (Monatsnachweis), steht erst nach der
        Voreinstellung „Alles“ (Einstellungen › Module und Profile) im Menü; Zustand 11 tippte ihn ohne sie."""
        sys.path.insert(0, os.path.join(STAMM, "app"))
        from daten import konfig
        bereiche = json.loads(re.search(r"const BEREICHE = (\[.*?\]\]\]);", lesen(os.path.join(STAMM, "app", "web", "bausteine", "bereiche.js")), re.S)[1])
        leiste = json.loads(re.search(r"const HANDY_NAV = (\[[^]]*\]);", lesen(os.path.join(STAMM, "app", "web", "grundlage.js")))[1].replace("'", '"'))
        oft = {n: s for s, n, _ in json.loads(re.search(r"const MENUE_OFT = (\[.*?\]\]);", lesen(os.path.join(STAMM, "app", "web", "darstellung.js")))[1])}
        bereich_von = {s: b for b, _, reiter in bereiche for s, _ in reiter}
        name = {n: b for b, n, _ in bereiche}
        spez = importlib.util.spec_from_file_location("pruef_emulator_wege", EMULATOR)
        emu = importlib.util.module_from_spec(spez)
        with mock.patch("sys.argv", ["pruef_emulator.py"]):
            spez.loader.exec_module(emu)
        bereich, seite, menue, blatt, alles = "start", "start", False, False, False
        for zustand, schritte in emu.ZUSTAENDE:
            for art, *wert in schritte:
                ziel = wert[0] if wert else ""
                if art == "feld":
                    self.assertTrue(blatt or seite == "suche", f"{zustand}: feld ohne Eingabefeld (Seite {seite})")
                if art != "tipp":
                    continue
                if menue:
                    self.assertTrue(alles or oft.get(ziel) not in konfig.STANDARD["module_aus"], f"{zustand}: „{ziel}“ ab Werk aus, „Alles“ fehlt")
                    self.assertTrue(ziel in oft or (name.get(ziel) and name[ziel] not in leiste), f"{zustand}: „{ziel}“ steht nicht im Menü")
                    seite = oft.get(ziel) or ziel.lower()
                    bereich, menue = bereich_von.get(seite, name.get(ziel)), False
                elif ziel == "Menü":
                    menue = True
                elif name.get(ziel) in leiste:
                    self.assertEqual(wert[1:], ["-1"], f"{zustand}: Tableiste „{ziel}“ ohne n = -1")
                    bereich = name[ziel]
                    seite = next(s for b, _, r in bereiche if b == bereich for s, _ in r)
                elif ziel in {n for _, _, r in bereiche for _, n in r}:
                    reiter = {n: s for b, _, r in bereiche if b == bereich for s, n in r}
                    self.assertIn(ziel, reiter, f"{zustand}: Reiter „{ziel}“ ohne seinen Bereich (gezeigt: {bereich})")
                    seite = reiter[ziel]
                elif ziel == "Heute eintragen":
                    blatt = True
                elif ziel == "Schließen":
                    blatt = False
                elif ziel == "Alles":
                    alles = alles or seite == "einstellungen"


if __name__ == "__main__":
    unittest.main()
