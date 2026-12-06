# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Phase 3 „Apps verkleinern“, Windows: Was in die gebaute Datei gehört und was nicht (Pflichtenheft groesse.md, V0 und W1 bis W11)."""
import importlib.util
import io
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
from unittest import mock

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bauskript_laden():
    """Lädt desktop_bauen.py frisch aus dem Projektordner (liegt nicht auf dem Suchpfad der Tests)."""
    spec = importlib.util.spec_from_file_location("desktop_bauen_groesse", os.path.join(WURZEL, "werkzeuge/bauen/desktop_bauen.py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class InhaltPruefen(unittest.TestCase):
    """Die Prüfung des Paketinhalts: jedes App-Modul drin, kein ausgeschlossenes Modul drin (V0)."""

    def setUp(self):
        """Bauskript laden und die Module der App aus dem Quellcode lesen."""
        self.bau = bauskript_laden()
        self.module = self.bau.app_module()

    def test_app_module_aus_dem_quellcode(self):
        """Die Module der App heißen wie im Paket, ohne Endung."""
        self.assertTrue({"server", "desktop", "kern.regeln", "urheber"} <= self.module)
        self.assertFalse(any(n.endswith(".py") for n in self.module))

    def test_vollstaendiges_paket_ohne_befund(self):
        """Ein Paket mit allen App-Modulen und ohne Ausgeschlossenes ergibt keinen Befund."""
        self.assertEqual([], self.bau.inhalt_befunde(self.module | {"json", "webview"}, self.module))

    def test_fehlendes_app_modul_ist_ein_befund(self):
        """Fehlt ein App-Modul, meldet die Prüfung es mit Namen."""
        befunde = self.bau.inhalt_befunde(self.module - {"kern.regeln"}, self.module)
        self.assertEqual(1, len(befunde))
        self.assertIn("regeln", befunde[0])

    def test_selbsttest_gehoert_ins_paket(self):
        """Seit Runde 2.7 ruft POST /api/selbsttest pruefdaten auch am Desktop auf: fehlt es im Paket, ist das ein Befund."""
        self.assertEqual((), self.bau.NUR_MOBIL)
        self.assertTrue(self.bau.inhalt_befunde(self.module - {"pruefdaten"}, self.module))

    def test_noch_ohne_route_nennt_nur_vorhandene_module(self):
        """Zieht ein Modul um (Phase 2: nach kern/), muss der Eintrag mit; ein alter Name bliebe sonst still stehen."""
        self.assertLessEqual(set(self.bau.NOCH_OHNE_ROUTE), self.module)

    def test_noch_ohne_route_hat_keinen_aufrufer_in_der_app(self):
        """Bekommt ein Modul aus NOCH_OHNE_ROUTE einen Aufrufer in app/, nimmt PyInstaller es von selbst auf: dann den Eintrag streichen."""
        for name in self.bau.NOCH_OHNE_ROUTE:
            kurz = name.rsplit(".", 1)[-1]
            muster = re.compile(rf"^\s*(import|from)\s+[\w.]*\b{kurz}\b|^\s*from\s+[\w.]+\s+import\s+.*\b{kurz}\b", re.M)
            for ordner, _, dateien in os.walk(self.bau.APP):
                for datei in dateien:
                    if datei.endswith(".py") and datei[:-3] != kurz:
                        with open(os.path.join(ordner, datei), encoding="utf-8") as f:
                            with self.subTest(datei=datei):
                                self.assertNotRegex(f.read(), muster)

    def test_ausgeschlossenes_modul_ist_ein_befund(self):
        """Ein ausgeschlossenes Modul, ein Teil davon oder seine .pyd (als Name ohne Endung) im Paket ist ein Befund."""
        for name in ("unittest", "xmlrpc.client", "_lzma"):
            with self.subTest(name=name):
                befunde = self.bau.inhalt_befunde(self.module | {name}, self.module)
                self.assertEqual(1, len(befunde))
                self.assertIn(name, befunde[0])

    def test_aehnlicher_name_ist_kein_befund(self):
        """Nur der Name selbst und seine Teile zählen, nicht jeder Name mit demselben Anfang („pipes“ ist nicht „pip“)."""
        self.assertEqual([], self.bau.inhalt_befunde(self.module | {"pipes", "bz2x", "unittesting"}, self.module))

    def test_modul_nur_in_base_library_wird_gesehen(self):
        """PyInstaller legt Kernmodule (encodings, re, os …) nicht ins PYZ, sondern in base_library.zip im Paket.
        Ein ausgeschlossenes Modul allein dort muss trotzdem ein Befund sein."""
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as z:
            for pfad in ("os.pyc", "re/__init__.pyc", "re/_parser.pyc", "unittest/__init__.pyc", "encodings/bz2_codec.pyc"):
                z.writestr(pfad, b"")
        inhalt = {self.bau.PYZ: b"", self.bau.BASE_LIBRARY: puffer.getvalue()}
        paket = mock.Mock(toc={self.bau.PYZ: None, self.bau.BASE_LIBRARY: None}, extract=inhalt.__getitem__)
        leser = types.SimpleNamespace(CArchiveReader=lambda exe: paket,
                                      ZlibArchiveReader=lambda pfad: types.SimpleNamespace(toc={"json": None}))
        with mock.patch.dict(sys.modules, {"PyInstaller.archive.readers": leser}):
            namen = self.bau.paket_namen("Zeiterfassung.exe")
        self.assertLessEqual({"json", "os", "re", "re._parser", "unittest", "encodings.bz2_codec"}, namen)
        self.assertNotIn("re.__init__", namen)
        self.assertEqual(["ausgeschlossen, aber im Paket: unittest"], self.bau.inhalt_befunde(namen | self.module, self.module))

    def test_onedir_ordner_wird_gesehen(self):
        """onedir (22.11.2026): Binärdateien und base_library.zip liegen in _internal neben der .exe, nicht in ihr. Auch dort zählt jeder Name."""
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, self.bau.INTERN, "webview", "lib"))
            for name in ("_lzma.pyd", "webview/lib/x.dll"):
                open(os.path.join(ordner, self.bau.INTERN, name), "wb").close()
            with zipfile.ZipFile(os.path.join(ordner, self.bau.INTERN, self.bau.BASE_LIBRARY), "w") as z:
                z.writestr("unittest/__init__.pyc", b"")
            paket = mock.Mock(toc={self.bau.PYZ: None}, extract={self.bau.PYZ: b""}.__getitem__)
            leser = types.SimpleNamespace(CArchiveReader=lambda exe: paket, ZlibArchiveReader=lambda pfad: types.SimpleNamespace(toc={"json": None}))
            with mock.patch.dict(sys.modules, {"PyInstaller.archive.readers": leser}):
                namen = self.bau.paket_namen(os.path.join(ordner, "Zeiterfassung.exe"))
        self.assertLessEqual({"json", "_lzma", "webview.lib.x", "unittest"}, namen)
        self.assertIn("ausgeschlossen, aber im Paket: _lzma", self.bau.inhalt_befunde(namen | self.module, self.module))


class Massnahmen(unittest.TestCase):
    """Die Maßnahmen aus dem Pflichtenheft, je eine Prüfung am Bauskript."""

    def setUp(self):
        """Bauskript laden."""
        self.bau = bauskript_laden()

    def bau_befehl(self) -> list:
        """Führt bauen() ohne echten PyInstaller-Lauf aus (Leerordner statt dist/ und build/) und gibt den Befehl zurück."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        bau = self.bau
        bau.QUELLE, bau.ZIEL, bau.bau_stand, bau.MINDEST_PYTHON = ordner, os.path.join(ordner, "dist"), None, (0, 0)
        with (mock.patch.object(bau.os, "name", "nt"),
              mock.patch.dict("sys.modules", {"PyInstaller": mock.Mock(__version__=bau.PYINSTALLER)}),
              mock.patch("importlib.metadata.version", return_value=bau.WEBVIEW),
              mock.patch.object(bau, "sqlite_dll", return_value=os.path.join(ordner, "sqlite3.dll")),    # kein Netz im Test
              mock.patch.object(bau, "openssl_dlls", return_value={n: os.path.join(ordner, n) for n in bau.OPENSSL_DLLS}),   # ohne Ablage
              mock.patch.object(bau.subprocess, "run") as lauf):
            bau.bauen()
        lauf.assert_called_once()
        return lauf.call_args[0][0]

    def spec_ausfuehren(self, binaries=(), datas=()) -> dict:
        """Führt die von bauen() geschriebene Spec mit nachgebildeten Bausteinen von PyInstaller aus.
        -> {"skripte", "analysis": Schlüsselwörter, "exe": (Argumente, Schlüsselwörter), "collect": (Argumente, Schlüsselwörter)}."""
        befehl = self.bau_befehl()
        with open(befehl[-1], encoding="utf-8") as f:
            text = f.read()
        erfasst = {}

        class Analysis:
            """Nimmt die Werte der Analyse auf und liefert die vorgegebenen Dateien."""

            def __init__(self, skripte, **werte):
                """Merkt Skripte und Werte, setzt die vorgegebenen Binär- und Datendateien."""
                erfasst["skripte"], erfasst["analysis"] = skripte, werte
                self.binaries, self.datas, self.pure, self.scripts = list(binaries), list(datas), [], []

        def exe(*argumente, **werte):
            """Merkt die Werte des Pakets."""
            erfasst["exe"] = (argumente, werte)

        def collect(*argumente, **werte):
            """Merkt die Werte des Ordners (onedir)."""
            erfasst["collect"] = (argumente, werte)
        exec(compile(text, befehl[-1], "exec"), {"Analysis": Analysis, "PYZ": lambda rein: rein, "EXE": exe, "COLLECT": collect})
        return erfasst

    def test_eigene_spec_wie_der_befehl_von_frueher(self):
        """W2-Grundlage: bauen() schreibt eine eigene Spec mit denselben Werten wie der frühere Befehl und baut nur mit ihr."""
        befehl = self.bau_befehl()
        self.assertTrue(befehl[-1].endswith(".spec"))
        for frueher in ("--onefile", "--windowed", "--exclude-module", "--add-data", "--icon"):
            self.assertNotIn(frueher, befehl)                       # bei einer Spec übergangen; die Werte stehen in der Spec
        bau = self.bau
        werte = self.spec_ausfuehren()
        self.assertEqual([os.path.join(bau.APP, "desktop.py")], werte["skripte"])
        self.assertEqual([bau.APP], werte["analysis"]["pathex"])
        self.assertEqual(list(bau.OHNE_MODULE), werte["analysis"]["excludes"])
        self.assertIn((os.path.join(bau.APP, "web"), "web"), werte["analysis"]["datas"])
        exe = werte["exe"][1]
        self.assertEqual((bau.NAME, False), (exe["name"], exe["console"]))
        self.assertTrue(exe["icon"][0].endswith("zeiterfassung.ico"))

    def test_onedir_statt_onefile(self):
        """Tempo (22.11.2026): ein Ordner statt einer Datei. onefile entpackte bei jedem Start 22,7 MB in einen neuen Temp-Ordner
        (0,7 bis 1,1 s, unter Last 6 s). Die .exe trägt nur die Skripte, Binär- und Datendateien legt COLLECT in den Ordner."""
        werte = self.spec_ausfuehren(binaries=[("python315.dll", "q", "BINARY")], datas=[("web/index.html", "q", "DATA")])
        argumente, schluessel = werte["exe"]
        self.assertTrue(schluessel["exclude_binaries"])
        self.assertNotIn([("python315.dll", "q", "BINARY")], argumente)
        argumente, schluessel = werte["collect"]
        self.assertEqual(([("python315.dll", "q", "BINARY")], [("web/index.html", "q", "DATA")]), (argumente[1], argumente[2]))
        self.assertEqual((self.bau.NAME, False), (schluessel["name"], schluessel["upx"]))

    def test_w1_cffi_bauteile_statt_setuptools(self):
        """W1: Die Bauteile von cffi sind ausgeschlossen, setuptools selbst nicht (es fällt dadurch von allein weg) und darf nicht im Paket sein."""
        self.assertLessEqual({"cffi._shimmed_dist_utils", "cffi.recompiler", "cffi.ffiplatform", "cffi.verifier", "cffi.setuptools_ext",
                              "cffi.pkgconfig", "cffi.vengine_cpy", "cffi.vengine_gen", "cffi._imp_emulation"}, set(self.bau.OHNE_MODULE))
        self.assertNotIn("setuptools", self.bau.OHNE_MODULE)
        self.assertNotIn("cffi", self.bau.OHNE_MODULE)
        self.assertLessEqual({"setuptools", "packaging", "_distutils_hack", "pyi_rth_setuptools"}, set(self.bau.NICHT_IM_PAKET))

    def test_w3_ohne_asyncio(self):
        """W3: asyncio braucht nur bottle in Server-Adaptern, die die App nie nutzt."""
        self.assertLessEqual({"asyncio", "_asyncio", "_overlapped", "concurrent"}, set(self.bau.OHNE_MODULE))

    def test_w4_ohne_docstrings_und_asserts(self):
        """W4: Bytecode mit optimize 2 (die App liest keine Docstrings und nutzt kein assert), auch für den Interpreter in der .exe."""
        werte = self.spec_ausfuehren()
        self.assertEqual(2, werte["analysis"]["optimize"])
        self.assertIn([("O", None, "OPTION")] * 2, werte["exe"][0])

    def test_w5_ohne_decimal(self):
        """W5: decimal und was darauf aufbaut lädt die App nie (Zahlen in xlsx und ods schreibt sie selbst)."""
        self.assertLessEqual({"decimal", "_decimal", "_pydecimal", "statistics", "fractions"}, set(self.bau.OHNE_MODULE))

    def test_w7_ohne_xml_leser(self):
        """W7: Die App schreibt XML nur mit xml.sax.saxutils; Leser (expat, ElementTree, DOM) und plistlib braucht sie nicht."""
        self.assertLessEqual({"xml.etree", "xml.parsers", "xml.dom", "pyexpat", "_elementtree", "plistlib"}, set(self.bau.OHNE_MODULE))
        self.assertNotIn("xml", self.bau.OHNE_MODULE)
        self.assertNotIn("xml.sax", self.bau.OHNE_MODULE)

    def test_w8_nur_die_anzeige_von_windows(self):
        """W8: Unter Windows gilt nur winforms mit edgechromium; mshtml bleibt als Notweg von pywebview."""
        plattformen = {"webview.platforms." + n for n in ("cocoa", "gtk", "qt", "cef", "android")}
        self.assertLessEqual(plattformen, set(self.bau.OHNE_MODULE))
        for bleibt in ("webview", "webview.platforms", "webview.platforms.winforms", "webview.platforms.edgechromium", "webview.platforms.mshtml"):
            self.assertNotIn(bleibt, self.bau.OHNE_MODULE)

    def test_w9_ohne_tarfile_argparse_tomllib(self):
        """W9: nur in main()-Funktionen fremder Module; difflib bleibt, weil traceback es braucht."""
        self.assertLessEqual({"tarfile", "argparse", "tomllib"}, set(self.bau.OHNE_MODULE))
        self.assertNotIn("difflib", self.bau.OHNE_MODULE)

    def test_w11_ohne_eingabezeile_und_ersatzmodule(self):
        """W11: Die Eingabezeile von Python (_pyrepl samt Vervollständigen, „python -m sqlite3“), der reine Python-Ersatz von datetime
        und getopt (nur in main()-Funktionen) braucht die App ohne Konsole nie; was nur daran hing, fällt von allein weg.
        Bleiben müssen sqlite3, datetime, uuid mit _uuid (webview.http ruft uuid1) und unicodedata (pdf, sicherung)."""
        self.assertLessEqual({"_pyrepl", "rlcompleter", "sqlite3.__main__", "_pydatetime", "getopt"}, set(self.bau.OHNE_MODULE))
        self.assertLessEqual({"code", "gettext"}, set(self.bau.NICHT_IM_PAKET))
        for bleibt in ("sqlite3", "sqlite3.dbapi2", "sqlite3.dump", "datetime", "uuid", "_uuid", "unicodedata", "site", "traceback"):
            self.assertNotIn(bleibt, self.bau.NICHT_IM_PAKET)

    def test_w10_ohne_upx(self):
        """W10: UPX ausdrücklich aus; ein später installiertes UPX änderte den Bau sonst still (Fehlalarme von Virenscannern)."""
        werte = self.spec_ausfuehren()
        self.assertIs(False, werte["exe"][1]["upx"])
        self.assertIs(False, werte["collect"][1]["upx"])

    def test_w2_ohne_ucrt(self):
        """W2: Die Laufzeit von C (UCRT) gehört zu Windows 10 und 11 und kommt nicht ins Paket; VCRUNTIME140 bleibt."""
        binaries = [(n, "quelle", "BINARY") for n in ("ucrtbase.dll", "api-ms-win-crt-heap-l1-1-0.dll", "API-MS-WIN-core-file-l1-1-0.dll",
                                                      "python315.dll", "VCRUNTIME140.dll", "libcrypto-3.dll", r"pythonnet\runtime\Python.Runtime.dll")]
        bleibt = self.spec_ausfuehren(binaries=binaries)["collect"][0][1]
        self.assertEqual(["python315.dll", "VCRUNTIME140.dll", "libcrypto-3.dll", r"pythonnet\runtime\Python.Runtime.dll"], [b[0] for b in bleibt])

    def test_w6_nur_x64_und_keine_doku(self):
        """W6: Die .exe ist x64; Teile für x86 und Android sowie die Doku-Datei von pythonnet kommen nicht ins Paket. Die Startbilder bleiben (iPhone über 8794).
        Die WebView2-Lader für arm64 und x86 bleiben: edgechromium sucht beim Import alle drei Ordner und fällt ohne sie auf den Browser zurück (Bau vom 19.11.2026)."""
        weg = (r"webview\lib\WebBrowserInterop.x86.dll", r"clr_loader\ffi\dlls\x86\ClrLoader.dll", r"webview\lib\pywebview-android.jar",
               r"pythonnet\runtime\Python.Runtime.xml")
        bleibt = (r"webview\lib\runtimes\win-x64\native\WebView2Loader.dll", r"webview\lib\runtimes\win-arm64\native\WebView2Loader.dll",
                  r"webview\lib\runtimes\win-x86\native\WebView2Loader.dll", r"webview\lib\WebBrowserInterop.x64.dll",
                  r"clr_loader\ffi\dlls\amd64\ClrLoader.dll", r"pythonnet\runtime\Python.Runtime.dll", r"web\start-375x667-2-dunkel.png")
        werte = self.spec_ausfuehren(binaries=[(n, "quelle", "BINARY") for n in weg + bleibt], datas=[(n, "quelle", "DATA") for n in weg + bleibt])
        argumente = werte["collect"][0]
        self.assertEqual(list(bleibt), [b[0] for b in argumente[1]])
        self.assertEqual(list(bleibt), [d[0] for d in argumente[2]])

    def test_liste_der_oberflaeche(self):
        """Nachprüfung 22.11.2026 (onedir): Der Bau legt neben _internal/web die Liste seiner Dateien ab. Der Dienst liefert nur sie aus,
        übrig gebliebene Dateien eines alten Ordners nicht. Der Name steht im Bau und im Dienst gleich."""
        import server
        self.assertEqual(self.bau.WEB_LISTE, server.WEB_LISTE)
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        exe = os.path.join(ordner, "Zeiterfassung.exe")
        for name in ("web/index.html", "web/seiten/start.js", "python315.dll"):
            os.makedirs(os.path.dirname(os.path.join(ordner, "_internal", name)), exist_ok=True)
            open(os.path.join(ordner, "_internal", name), "wb").close()
        self.bau.web_liste_schreiben(exe)
        with open(os.path.join(ordner, "_internal", self.bau.WEB_LISTE), encoding="utf-8") as f:
            self.assertEqual(f.read().split(), ["index.html", "seiten/start.js"])
        self.assertIn("web_liste_schreiben(ausgabe)", open(self.bau.__file__, encoding="utf-8").read())


@unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_windows_app.py")), "Prüfwerkzeug fehlt (Quelltext-Kopie ohne Werkzeuge)")
class PruefOrdnerJeLauf(unittest.TestCase):
    """pruef_windows_app.py: Jeder Lauf hat seinen eigenen Wegwerf-Ordner (zwei Läufe gleichzeitig stören sich nicht) und räumt nur ihn auf."""

    def setUp(self):
        """Nur die Teile für den Ordner aus dem Prüfskript holen (beim Laden startete es sonst die gebaute App) und eine erfundene App anlegen."""
        import ast
        with open(os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_windows_app.py"), encoding="utf-8") as f:
            baum = ast.parse(f.read())
        teile = [k for k in baum.body if (isinstance(k, ast.FunctionDef) and k.name in ("pruef_ordner", "aufraeumen"))
                 or (isinstance(k, ast.Assign) and k.targets[0].id in ("DATEI", "APP_ORDNER", "PRAEFIX"))]
        from werkzeuge.bauen import desktop_bauen
        self.ns = {"os": os, "shutil": shutil, "tempfile": tempfile, "desktop_bauen": desktop_bauen}
        exec(compile(ast.Module(teile, []), "pruef_windows_app.py", "exec"), self.ns)
        self.quelle = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.quelle, True)
        os.makedirs(os.path.join(self.quelle, "dist", "Zeiterfassung", "_internal"))
        with open(os.path.join(self.quelle, "dist", "Zeiterfassung", self.ns["DATEI"]), "wb") as f:
            f.write(b"MZ")
        open(os.path.join(self.quelle, "dist", "Zeiterfassung", "_internal", "python315.dll"), "wb").close()

    def test_zwei_laeufe_eigene_ordner(self):
        eins, zwei = self.ns["pruef_ordner"](self.quelle), self.ns["pruef_ordner"](self.quelle)
        self.addCleanup(shutil.rmtree, zwei, True)
        self.assertNotEqual(eins, zwei)
        for w in (eins, zwei):
            self.assertTrue(os.path.basename(w).startswith(self.ns["PRAEFIX"]))
            self.assertEqual(sorted(os.listdir(w)), ["a", "b", "wolke"])
            self.assertTrue(os.path.isfile(os.path.join(w, "a", self.ns["DATEI"])))
            self.assertTrue(os.path.isfile(os.path.join(w, "b", "_internal", "python315.dll")))      # onedir: der ganze Ordner
        self.ns["aufraeumen"](eins)
        self.assertFalse(os.path.exists(eins))
        self.assertTrue(os.path.isfile(os.path.join(zwei, "b", self.ns["DATEI"])))   # der andere Lauf bleibt unberührt


class SqliteVonSqliteOrg(unittest.TestCase):
    """23.11.2026 (Bauwerkzeuge aktualisieren): Die Windows-Fassung bringt sqlite3.dll in fester Fassung von sqlite.org mit, nicht die von Python.
    Das Archiv wird nur mit passender SHA3-256-Summe (wie auf sqlite.org/download.html) angenommen."""

    def setUp(self):
        """Bauskript laden und einen leeren Ablageordner anlegen."""
        self.bau = bauskript_laden()
        self.ablage = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ablage, True)

    @staticmethod
    def archiv(dll: bytes) -> bytes:
        """Ein Zip wie das von sqlite.org: sqlite3.dll und sqlite3.def."""
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as z:
            z.writestr("sqlite3.dll", dll)
            z.writestr("sqlite3.def", "EXPORTS")
        return puffer.getvalue()

    def test_feste_fassung_nur_von_sqlite_org(self):
        """Fassung, Adresse und Prüfsumme stehen fest im Bauskript; die Spec tauscht sqlite3.dll aus."""
        self.assertEqual(self.bau.SQLITE, "3.54.1")
        self.assertEqual(self.bau.SQLITE_ARCHIV, "https://sqlite.org/2026/sqlite-dll-win-x64-3540100.zip")
        self.assertEqual(self.bau.SQLITE_SHA3, "c2d09c8babb9399277055c057c97a53f1ffd7c5f11d0c1f2118ffdfa39f2daa4")
        self.assertIn("{ersatz!r}", self.bau.SPEC)

    def test_falsche_pruefsumme_bricht_ab_und_legt_nichts_ab(self):
        """Weicht die Summe ab, bricht der Bau ab; in der Ablage entsteht keine DLL."""
        with mock.patch.object(self.bau, "herunterladen", return_value=self.archiv(b"MZ fremd")):
            with self.assertRaises(SystemExit):
                self.bau.sqlite_dll(self.ablage)
        self.assertFalse(os.path.exists(os.path.join(self.ablage, "sqlite3.dll")))

    def test_passende_pruefsumme_legt_die_dll_ab_und_laedt_nur_einmal(self):
        """Stimmt die Summe, liegt sqlite3.dll in der Ablage; beim zweiten Bau wird nicht noch einmal geladen."""
        daten = self.archiv(b"MZ echt")
        import hashlib
        with mock.patch.object(self.bau, "SQLITE_SHA3", hashlib.sha3_256(daten).hexdigest()),                 mock.patch.object(self.bau, "herunterladen", return_value=daten) as laden:
            pfad = self.bau.sqlite_dll(self.ablage)
            self.assertEqual(self.bau.sqlite_dll(self.ablage), pfad)
        self.assertEqual(laden.call_count, 1)
        with open(pfad, "rb") as f:
            self.assertEqual(f.read(), b"MZ echt")


class OpensslAusCpythonBinDeps(unittest.TestCase):
    """06.12.2026 (Entscheidung des Entwicklers): Die Windows-Fassung bringt OpenSSL 3.5.10 statt der 3.5.9 aus Python 3.15.2 mit.
    libssl-3.dll und libcrypto-3.dll kommen aus cpython-bin-deps (Bau des CPython-Projekts, gleiche Namen und Einstellungen wie in Python).
    Der Bau lädt nichts: Die DLLs liegen in einer Ablage außerhalb des Repos und werden bei jedem Bau gegen ihre SHA-256 geprüft."""

    def setUp(self):
        """Bauskript laden und eine leere Ablage anlegen, auf die OPENSSL_ORT zeigt."""
        self.bau = bauskript_laden()
        self.ablage = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ablage, True)
        umgebung = mock.patch.dict(os.environ, {self.bau.OPENSSL_ORT: self.ablage})
        umgebung.start()
        self.addCleanup(umgebung.stop)

    def ablegen(self, inhalte: dict) -> None:
        """Legt Dateien {Name: Bytes} in die Ablage."""
        for name, daten in inhalte.items():
            with open(os.path.join(self.ablage, name), "wb") as f:
                f.write(daten)

    def test_feste_fassung_und_summen(self):
        """Fassung, Herkunft (fester Commit) und je DLL die SHA-256 stehen fest im Bauskript."""
        self.assertEqual(self.bau.OPENSSL, "3.5.10")
        self.assertIn("python/cpython-bin-deps", self.bau.OPENSSL_QUELLE)
        self.assertIn("ef8a8d56d8eb5285bef39a1c6c9887f48b9b9d58", self.bau.OPENSSL_QUELLE)
        self.assertEqual(self.bau.OPENSSL_DLLS, {
            "libcrypto-3.dll": "2e9c9fc7863e9eeb8bc5a75b6e149425fe89e55bd6215928daeedba495baa01a",
            "libssl-3.dll": "bb341d208efc9bd568ee39200c7fe590057a4ffc08f1553978e11cd740e0caa9"})

    def test_fehlende_ablage_bricht_ab(self):
        """Fehlt eine DLL, bricht der Bau mit Hinweis auf Quelle und Ablage ab, statt still die DLL von Python zu nehmen."""
        with self.assertRaises(SystemExit) as fehler:
            self.bau.openssl_dlls()
        self.assertIn(self.bau.OPENSSL_ORT, str(fehler.exception))
        self.assertIn("cpython-bin-deps", str(fehler.exception))

    def test_falsche_pruefsumme_bricht_ab(self):
        """Weicht eine Summe ab, bricht der Bau ab."""
        self.ablegen({n: b"MZ fremd" for n in self.bau.OPENSSL_DLLS})
        with self.assertRaises(SystemExit) as fehler:
            self.bau.openssl_dlls()
        self.assertIn("Prüfsumme", str(fehler.exception))

    def test_passende_summen_liefern_die_pfade(self):
        """Stimmen die Summen, liefert openssl_dlls die Pfade in der Ablage, je Name wie in Python."""
        import hashlib
        inhalte = {"libcrypto-3.dll": b"MZ crypto", "libssl-3.dll": b"MZ ssl"}
        self.ablegen(inhalte)
        with mock.patch.object(self.bau, "OPENSSL_DLLS", {n: hashlib.sha256(d).hexdigest() for n, d in inhalte.items()}):
            self.assertEqual(self.bau.openssl_dlls(), {n: os.path.join(self.ablage, n) for n in inhalte})

    def test_spec_tauscht_beide_dlls_und_sqlite(self):
        """Die Spec nimmt libssl-3.dll, libcrypto-3.dll und sqlite3.dll aus der Ablage statt von Python; anderes bleibt."""
        werte = Massnahmen.spec_ausfuehren(self._massnahmen(), binaries=[("libssl-3.dll", "py", "BINARY"), ("LIBCRYPTO-3.dll", "py", "BINARY"),
                                                                    ("sqlite3.dll", "py", "BINARY"), ("_ssl.pyd", "py", "EXTENSION")])
        quellen = {b[0].lower(): b[1] for b in werte["collect"][0][1]}
        self.assertTrue(quellen["libssl-3.dll"].endswith("libssl-3.dll") and quellen["libssl-3.dll"] != "py")
        self.assertTrue(quellen["libcrypto-3.dll"].endswith("libcrypto-3.dll") and quellen["libcrypto-3.dll"] != "py")
        self.assertTrue(quellen["sqlite3.dll"].endswith("sqlite3.dll") and quellen["sqlite3.dll"] != "py")
        self.assertEqual(quellen["_ssl.pyd"], "py")

    def _massnahmen(self):
        """Ein Massnahmen-Test mit demselben Bauskript (für spec_ausfuehren)."""
        fall = Massnahmen("test_onedir_statt_onefile")
        fall.bau = self.bau
        self.addCleanup(fall.doCleanups)
        return fall

    def test_ablage_ohne_umgebungsvariable_in_der_hauptarbeitskopie(self):
        """Ohne OPENSSL_ORT gilt build/openssl-<Fassung> dieser Arbeitskopie, sonst der Hauptarbeitskopie (git-common-dir):
        Release und Team-Arbeitskopien finden so dieselbe Ablage, ohne dass jemand eine Umgebungsvariable setzt."""
        haupt = os.path.join(self.ablage, "haupt")
        os.makedirs(os.path.join(haupt, ".git"))
        self.bau.QUELLE = os.path.join(self.ablage, "arbeitskopie")
        with mock.patch.dict(os.environ, {self.bau.OPENSSL_ORT: ""}),              mock.patch.object(self.bau, "git_gemeinsam", return_value=os.path.join(haupt, ".git")):
            self.assertEqual(self.bau.openssl_ablagen(), [os.path.join(self.bau.QUELLE, "build", "openssl-3.5.10"),
                                                          os.path.join(haupt, "build", "openssl-3.5.10")])
            with mock.patch.object(self.bau, "git_gemeinsam", return_value=""):       # kein Git (etwa die Weitergabe-Kopie)
                self.assertEqual(self.bau.openssl_ablagen(), [os.path.join(self.bau.QUELLE, "build", "openssl-3.5.10")])
        self.assertEqual(self.bau.openssl_ablagen(), [self.ablage])                    # die Umgebungsvariable übersteuert

    def test_erste_vollstaendige_ablage_gilt(self):
        """openssl_dlls nimmt die erste Ablage, in der beide DLLs liegen; fehlen sie überall, nennt der Abbruch alle Orte."""
        import hashlib
        leer, voll = os.path.join(self.ablage, "leer"), os.path.join(self.ablage, "voll")
        os.makedirs(leer)
        os.makedirs(voll)
        inhalte = {"libcrypto-3.dll": b"MZ crypto", "libssl-3.dll": b"MZ ssl"}
        for name, daten in inhalte.items():
            with open(os.path.join(voll, name), "wb") as f:
                f.write(daten)
        with mock.patch.object(self.bau, "OPENSSL_DLLS", {n: hashlib.sha256(d).hexdigest() for n, d in inhalte.items()}):
            with mock.patch.object(self.bau, "openssl_ablagen", return_value=[leer, voll]):
                self.assertEqual(self.bau.openssl_dlls(), {n: os.path.join(voll, n) for n in inhalte})
            with mock.patch.object(self.bau, "openssl_ablagen", return_value=[leer, os.path.join(self.ablage, "fehlt")]):
                with self.assertRaises(SystemExit) as fehler:
                    self.bau.openssl_dlls()
                self.assertIn(leer, str(fehler.exception))
                self.assertIn("fehlt", str(fehler.exception))

    def test_neueres_openssl_in_python_bricht_ab(self):
        """Bringt das Python des Bau-Rechners schon ein neueres OpenSSL mit, bricht der Bau ab, statt es still zu verdrängen."""
        with mock.patch.object(self.bau, "OPENSSL", "3.5.10"):
            self.bau.openssl_nicht_aelter((3, 5, 9, 0, 0))
            self.bau.openssl_nicht_aelter((3, 5, 10, 0, 0))
            with self.assertRaises(SystemExit):
                self.bau.openssl_nicht_aelter((3, 5, 11, 0, 0))

    def test_paket_hat_genau_die_festen_dlls(self):
        """Nach dem Bau liegen in _internal genau eine libssl- und eine libcrypto-DLL mit den festen Summen; sonst ein Befund."""
        import hashlib
        exe = os.path.join(self.ablage, "Zeiterfassung.exe")
        intern = os.path.join(self.ablage, self.bau.INTERN)
        os.makedirs(intern)
        inhalte = {"libcrypto-3.dll": b"MZ crypto", "libssl-3.dll": b"MZ ssl"}
        for name, daten in inhalte.items():
            with open(os.path.join(intern, name), "wb") as f:
                f.write(daten)
        with mock.patch.object(self.bau, "OPENSSL_DLLS", {n: hashlib.sha256(d).hexdigest() for n, d in inhalte.items()}):
            self.assertEqual(self.bau.openssl_befunde(exe), [])
            with open(os.path.join(intern, "libcrypto-3-x64.dll"), "wb") as f:
                f.write(b"MZ zweite")
            self.assertEqual(len(self.bau.openssl_befunde(exe)), 1)
            os.remove(os.path.join(intern, "libcrypto-3-x64.dll"))
        self.assertEqual(len(self.bau.openssl_befunde(exe)), 2)       # die echten Summen passen nicht zu den Probe-Inhalten


if __name__ == "__main__":
    unittest.main()
