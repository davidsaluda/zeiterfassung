# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit von Bau und Hülle (aus tests/test_sicherheit.py geteilt, 16.12.2026): Android-Hülle nur eigene Adresse, gradlew mit LF, Handy-Start, festgelegte Bauwerkzeuge, Geräte-Rechte."""
import os
import tempfile
import threading
import time
import re
import unittest
import unittest.mock
import server
from unittest import mock
import io
import zipfile
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
import webtext  # noqa: E402


class AndroidHuelleNurEigeneAdresse(unittest.TestCase):
    """Die Android-Hülle vergleicht Adressen immer bis zum Schrägstrich hinter dem Anschluss. Ein Anschluss, der nur gleich anfängt (8099 und 80991), gilt nicht als eigene App."""

    def test_kamera_nur_fuer_die_eigene_adresse(self):
        import os
        with open(os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            java = f.read()
        self.assertIn('eigeneAdresse = "http://127.0.0.1:" + port + "/";', java)
        self.assertIn('(anfrage.getOrigin().toString().replaceAll("/$", "") + "/").equals(eigeneAdresse)', java)
        self.assertNotIn('startsWith(eigeneAdresse.replaceAll(', java)

    def test_huellen_oeffnen_nur_wiki_und_issues_im_browser(self):
        """Auftrag 18.11.2026: Der Wiki-Link der Hilfe öffnet in Android den Browser (iPhone und iPad nutzen die Web-App, Entscheidung 18.11.2026).
        Seit 02.12.2026 ebenso der Link „Issue auf GitHub melden“ (Hilfe nur in Android) und „Quelltext auf GitHub“ (Über diese App).
        Erlaubt sind Wiki und Issues (gleich oder mit „/“ dahinter) und genau die Adresse des Quelltext-Repos; jede andere fremde Adresse bleibt blockiert."""
        import os
        import re
        wurzel = os.path.join(os.path.dirname(__file__), "..", "mobil")
        wiki = "https://github.com/davidsaluda/zeiterfassung-app/wiki"
        issues = "https://github.com/davidsaluda/zeiterfassung-app/issues"
        quelltext = "https://github.com/davidsaluda/zeiterfassung"
        with open(os.path.join(wurzel, "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            java = f.read()
        # sonst nur die Play-Store-Seite der WebView, als Intent und nur bei zu alter WebView (Entscheidung des Entwicklers 30.11.2026)
        from daten import update
        apk = update.DOWNLOAD["android"]                                         # „Jetzt aktualisieren“ (Entscheidung des Entwicklers 06.12.2026), nur genau diese Datei
        self.assertEqual(re.findall(r"https://[^\"\s]+", java), [wiki, issues, quelltext, apk, "https://play.google.com/store/apps/details?id="])
        self.assertIn(f'static final String APK = "{apk}";', java)
        self.assertIn(f'static final String WIKI = "{wiki}";', java)
        self.assertIn(f'static final String ISSUES = "{issues}";', java)
        self.assertIn(f'static final String QUELLTEXT = "{quelltext}";', java)
        self.assertIn('if (a.equals(WIKI) || a.startsWith(WIKI + "/") || a.equals(ISSUES) || a.startsWith(ISSUES + "/") || a.equals(QUELLTEXT) || a.equals(APK)) {', java)
        self.assertNotIn("startsWith(APK", java)
        self.assertNotIn("startsWith(QUELLTEXT", java)                            # nur genau das Quelltext-Repo, es ist Präfix der anderen Adressen
        self.assertEqual(java.count("Intent.ACTION_VIEW, u)"), 1)                  # ein einziger Weg in den Browser
        self.assertIn("startActivity(new Intent(Intent.ACTION_VIEW, u));", java)
        self.assertIn("return !a.startsWith(eigeneAdresse);", java)

    def test_webview_spricht_nicht_von_selbst_mit_google(self):
        """Prüfung 18.11.2026: Der WebView fragt sonst Safe Browsing ab und sendet Messdaten; die App verbindet sich nicht nach außen."""
        import os
        with open(os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main", "AndroidManifest.xml"), encoding="utf-8") as f:
            manifest = f.read()
        self.assertIn('<meta-data android:name="android.webkit.WebView.EnableSafeBrowsing" android:value="false" />', manifest)
        self.assertIn('<meta-data android:name="android.webkit.WebView.MetricsOptOut" android:value="true" />', manifest)

    def test_datenordner_schutz_wird_beim_start_aufgerufen(self):
        import inspect
        import desktop
        self.assertIn("ordner_schuetzen(daten)", inspect.getsource(desktop.lauf))

    def test_kalender_nur_als_eine_datei_mit_leseerlaubnis(self):
        """„In Kalender übernehmen“ (Android): nicht exportierter Anbieter, nur kalender.ics, nur lesen, Erlaubnis je Aufruf."""
        import os
        haupt = os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main")
        with open(os.path.join(haupt, "AndroidManifest.xml"), encoding="utf-8") as f:
            manifest = f.read()
        with open(os.path.join(haupt, "java", "de", "zeiterfassung", "app", "Kalender.java"), encoding="utf-8") as f:
            anbieter = f.read()
        with open(os.path.join(haupt, "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            java = f.read()
        self.assertIn('android:name=".Kalender"', manifest)
        self.assertIn('android:exported="false"', manifest.split('android:name=".Kalender"')[1].split("/>")[0])
        self.assertIn('if (!DATEI.equals(uri.getLastPathSegment()) || !"r".equals(modus))', anbieter)
        self.assertIn("ParcelFileDescriptor.MODE_READ_ONLY", anbieter)
        self.assertIn('if (adresse.endsWith("?ansehen=1") && typ != null && typ.startsWith("text/calendar"))', java)
        self.assertIn(".addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)", java)


class GradlewMitLfZeilenenden(unittest.TestCase):
    """gradlew ist ein Shell-Skript: Mit CRLF (core.autocrlf unter Windows) bricht es in einer Unix-Shell ab. .gitattributes hier und in der Weitergabe halten LF fest."""

    def test_gitattributes_hier_und_in_der_weitergabe(self):
        import os
        wurzel = os.path.join(os.path.dirname(__file__), "..")
        if not os.path.exists(os.path.join(wurzel, "werkzeuge/bauen/weitergabe_bauen.py")):   # fehlt in der Weitergabe-Kopie selbst
            self.skipTest("nur im Quellprojekt")
        with open(os.path.join(wurzel, ".gitattributes"), encoding="utf-8") as f:
            eigene = f.read()
        with open(os.path.join(wurzel, "werkzeuge/bauen/weitergabe_bauen.py"), encoding="utf-8") as f:
            weitergabe = f.read()
        self.assertIn("gradlew text eol=lf", eigene)
        self.assertIn("gradlew text eol=lf", weitergabe)
        self.assertFalse("*.sh" in eigene or "*.sh" in weitergabe)      # seit 19.11.2026 außer gradlew kein Shell-Skript mehr im Repo


class HandyStartNurEinmal(unittest.TestCase):
    """17.11.2026, im Emulator gesehen: Nach einer Aktualisierung zeigte die Android-App einmal „Kein Zugang“. Entsteht das Fenster beim Start
    zweimal kurz hintereinander, liefen zwei Aufrufe von starten() gleichzeitig: zwei Dienste, zwei Geheimnisse, Adresse und Geheimnis passten nicht zusammen."""

    def test_zwei_gleichzeitige_starts_ergeben_einen_dienst(self):
        import importlib.util
        import os
        import tempfile
        import threading
        import time
        import server
        pfad = os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main", "python", "handy_start.py")
        spec = importlib.util.spec_from_file_location("handy_start_probe", pfad)
        hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hs)
        umgebung = {k: os.environ.get(k) for k in ("HO_DATEN", "HO_PLATTFORM", "HO_WEB")}
        echt, dienste = server.erstellen, []

        def langsam(*a, **k):
            """Startet den Server wie echt, aber langsam wie am Handy, damit der zweite Aufruf mittendrin kommt."""
            httpd, db = echt(*a, **k)
            dienste.append(httpd)
            time.sleep(0.3)                                  # so lange braucht der Start am Handy mindestens: Der zweite Aufruf kommt mittendrin
            return httpd, db

        server.erstellen = langsam
        ergebnis = {}
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
                def start(name, geheim):
                    """Startet den Dienst für Android mit dem Geheimnis und merkt Ergebnis und Zugang unter dem Namen."""
                    ergebnis[name] = (hs.starten(ordner, server.WEB, "", "", None, "android", geheim), hs.zugang())

                faeden = [threading.Thread(target=start, args=(n, g)) for n, g in (("a", "a" * 64), ("b", "b" * 64))]
                [f.start() for f in faeden]
                [f.join() for f in faeden]
                try:
                    self.assertEqual(len(dienste), 1, "starten() hat zwei Dienste gestartet")
                    self.assertEqual(ergebnis["a"], ergebnis["b"])                       # beide Fenster bekommen dieselbe Adresse und dasselbe Geheimnis
                    self.assertEqual(ergebnis["a"][0], dienste[0].server_address[1])
                    self.assertEqual(ergebnis["a"][1], dienste[0].RequestHandlerClass.zugang)
                finally:
                    for d in dienste:
                        d.shutdown()
                        d.server_close()
        finally:
            server.erstellen = echt
            for k, v in umgebung.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class BauwerkzeugeFestgelegt(unittest.TestCase):
    """17.11.2026: feste Fassung für PyInstaller, Android-App zielt auf Stufe 35 (seit 23.11.2026 Stufe 36; Bau gegen 37 seit 29.11.2026, Ziel 37 seit 30.11.2026 mit dem Recht für das lokale Netz), Sammelskript löscht bei Abbruch nichts."""

    def lesen(self, *teile):
        """Liefert den Inhalt einer Projektdatei; überspringt den Test außerhalb des Quellprojekts."""
        import os
        pfad = os.path.join(os.path.dirname(__file__), "..", *teile)
        if not os.path.exists(pfad):
            self.skipTest("nur im Quellprojekt")
        return open(pfad, encoding="utf-8").read()

    def test_pyinstaller_mit_fester_fassung(self):
        self.assertIn('PYINSTALLER = "6.22.3"', self.lesen("werkzeuge/bauen/desktop_bauen.py"))
        self.assertIn("PyInstaller.__version__ != PYINSTALLER", self.lesen("werkzeuge/bauen/desktop_bauen.py"))

    def test_android_zielt_auf_stufe_37_und_haelt_abstand_zu_den_leisten(self):
        gradle = self.lesen("mobil", "android", "app", "build.gradle")
        self.assertIn("compileSdk 37", gradle)
        self.assertIn("targetSdk 37", gradle)
        # ab Stufe 37 sperrt Android 17 das lokale Netz ohne dieses Laufzeitrecht (eigener Server, Koppeln, Speicherort auf 8793)
        self.assertIn('<uses-permission android:name="android.permission.ACCESS_LOCAL_NETWORK" />',
                      self.lesen("mobil", "android", "app", "src", "main", "AndroidManifest.xml"))
        # ab Stufe 35 zeichnet Android 15 die App bis unter Status- und Navigationsleiste: Die Hülle hält den Abstand selbst
        self.assertIn("setOnApplyWindowInsetsListener", self.lesen("mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java"))
        # ab Stufe 36 ruft Android 16 onBackPressed nicht mehr auf (Zurück mit Vorschau): Der Schritt zurück im WebView hängt an OnBackInvokedCallback
        java = self.lesen("mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java")
        self.assertIn("registerOnBackInvokedCallback", java)
        self.assertIn("doUpdateVisitedHistory", java)

    def test_android_leert_den_ordner_der_oberflaeche_vor_dem_auspacken(self):
        """Seit dem Schnitt (Runde 1.4) heißen die Dateien der Oberfläche anders: Ohne Leeren blieben app.js und style.css einer früheren Version
        im App-Speicher liegen und abrufbar. Geleert wird nur der Ordner web, nie der Ordner daten. Nur Quelltext geprüft, kein Bau."""
        java = self.lesen("mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java")
        start = java[java.index('File web_ordner = new File(getFilesDir(), "web");'):]
        self.assertIn("leeren(web_ordner);", start)
        self.assertLess(start.index("leeren(web_ordner);"), start.index('auspacken(getAssets(), "web", web_ordner);'))
        self.assertEqual(java.count("leeren("), 3)                                # Aufruf, Methode, Unterordner: kein anderer Ordner wird geleert

    def test_sammelskript_schreibt_erst_nach_der_pruefung_und_loescht_nichts(self):
        import importlib.util
        import os
        import tempfile
        pfad = os.path.join(os.path.dirname(__file__), "..", "werkzeuge/bauen/fertige_apps.py")
        if not os.path.exists(pfad):
            self.skipTest("nur im Quellprojekt")
        spec = importlib.util.spec_from_file_location("fertige_apps_probe", pfad)
        fa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fa)
        with tempfile.TemporaryDirectory() as ordner:
            ziel = os.path.join(ordner, "Zeiterfassung.exe")
            open(ziel, "wb").write(b"alte gute App")
            oberflaeche = {"web/" + n: webtext.roh(n) for n in webtext.skripte() + webtext.stile()}
            fa.paket_inhalt = lambda pfad: {**oberflaeche, "geheim.txt": b"C:/" + b"Vaults/irgendwo"}      # ein privater Pfad im Paket
            quelle = os.path.join(ordner, "neu.exe")
            open(quelle, "wb").write(b"neue App")
            gefunden, daten = fa.paket_pruefen(quelle, "bauen")
            self.assertTrue(gefunden)
            self.assertEqual(fa.zip_lesen(daten), {"Zeiterfassung/neu.exe": b"neue App"})      # ausgeliefert wird der Ordner als Zip (onedir)
            self.assertEqual(open(ziel, "rb").read(), b"alte gute App")           # die Prüfung fasst das Ziel nicht an
        quelle = open(pfad, encoding="utf-8").read()
        self.assertNotIn("os.remove(weg)", quelle)                                # bei einem Fund bleibt die frühere App liegen

    def test_paket_vergleicht_jede_datei_aus_index_html(self):
        """Festlegung B5: Das Sammelskript nimmt Skripte und Stile aus index.html (auch in Unterordnern), nicht eine feste app.js oder style.css.
        Fehlt eine Datei im Paket oder weicht sie ab, passt die .exe nicht zum Quellcode: Abbruch."""
        import importlib.util
        from unittest import mock
        pfad = os.path.join(os.path.dirname(__file__), "..", "werkzeuge/bauen/fertige_apps.py")
        if not os.path.exists(pfad):
            self.skipTest("nur im Quellprojekt")
        spec = importlib.util.spec_from_file_location("fertige_apps_probe", pfad)
        fa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fa)
        skripte = {"a.js": b"const A = 1;", "seiten/b.js": b"const B = 2;"}
        stile = {"a.css": b"a { color: red; }", "seiten/b.css": b"b { color: blue; }"}
        echt = {"web/" + n: d for n, d in {**skripte, **stile}.items()}
        with tempfile.TemporaryDirectory() as quelle:
            web = os.path.join(quelle, "app", "web")
            os.makedirs(os.path.join(web, "seiten"))
            for name, daten in {**skripte, **stile}.items():
                with open(os.path.join(web, name), "wb") as f:
                    f.write(daten)
            with open(os.path.join(web, "index.html"), "w", encoding="utf-8") as f:
                f.write("".join(f'<link rel="stylesheet" href="{n}">\n' for n in stile) + "".join(f'<script src="{n}"></script>\n' for n in skripte))
            exe = os.path.join(quelle, "neu.exe")
            with open(exe, "wb") as f:
                f.write(b"neue App")
            for paket, passt in ((echt, True),
                                 ({n.replace("/", "\\"): d for n, d in echt.items()}, True),   # PyInstaller schreibt unter Windows \
                                 ({**echt, "web/seiten/b.js": b"const B = 3;"}, False),
                                 ({**echt, "web/seiten/b.css": b"b { color: red; }"}, False),
                                 ({n: d for n, d in echt.items() if n != "web/a.css"}, False),
                                 ({"web/a.js": skripte["a.js"]}, False)):
                with self.subTest(paket=sorted(paket)), mock.patch.object(fa, "QUELLE", quelle), mock.patch.object(fa, "paket_inhalt", lambda p, paket=paket: paket):
                    if passt:
                        gefunden, daten = fa.paket_pruefen(exe, "bauen")
                        self.assertEqual((gefunden, fa.zip_lesen(daten)), ([], {"Zeiterfassung/neu.exe": b"neue App"}))
                    else:
                        with self.assertRaises(SystemExit):
                            fa.paket_pruefen(exe, "bauen")

    def test_eine_dateiliste_ein_ausdruck(self):
        """Festlegung B5: index.html ist die eine Liste der Oberfläche. webtext liest sie für die Verbotsprüfungen der Tests, das Sammelskript und die
        Windows-Prüfung mit demselben Ausdruck wie web_bauen; keines liest eine feste app.js oder style.css (sonst fiele ein Skript still aus der Prüfung).
        Der Ausdruck steht nur in app/buendel.py (Dienst und web_bauen: Bündel und Versions-Kennung); webtext und pruef_design nehmen ihn von dort,
        keine Kopie. Verglichen wird der Quelltext, ohne die Bau-Werkzeuge einzubinden."""
        wurzel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        self.assertIsNotNone(webtext.SKRIPT.fullmatch('<script src="seiten/monat.js"></script>'))
        self.assertIsNotNone(webtext.STIL.fullmatch('<link rel="stylesheet" href="themen/glas.css">'))
        for name, ausdruecke in {"app/buendel.py": ("<script", "<link"), "pruef_design.py": (), "tests/webtext.py": ()}.items():
            if not os.path.exists(os.path.join(wurzel, name)):
                continue                                                          # nur im Quellprojekt
            with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                text = f.read()
            self.assertEqual(sorted(re.findall(r"re\.compile\(r'(<\w+) ", text)), sorted(ausdruecke), name)
            if not ausdruecke:
                self.assertIn("buendel.SKRIPT", text, name)
        for name in ("werkzeuge/bauen/fertige_apps.py", "werkzeuge/pruefen/pruef_windows_app.py"):
            if not os.path.exists(os.path.join(wurzel, name)):
                continue                                                          # nur im Quellprojekt
            with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("webtext.skripte(", text, name)
            self.assertIn("webtext.stile(", text, name)                         # auch die Stile liegen seit dem Schnitt in vielen Dateien
            self.assertNotIn("[0]}?v=", text, name)                             # nie nur die erste Datei der Liste prüfen
            self.assertNotRegex(text, r'["\'/](app\.js|style\.css)\b', name)  # auch die alten Schreibweisen "/app.js" und "web/app.js"

    def test_sammelskript_nimmt_keine_alte_apk(self):
        """17.11.2026: Der Android-Bau war gescheitert, das Sammelskript nahm still die APK vom Vormittag. Die Version in der APK muss passen."""
        import importlib.util
        import io
        import os
        import tempfile
        import zipfile
        pfad = os.path.join(os.path.dirname(__file__), "..", "werkzeuge/bauen/fertige_apps.py")
        if not os.path.exists(pfad):
            self.skipTest("nur im Quellprojekt")
        spec = importlib.util.spec_from_file_location("fertige_apps_probe2", pfad)
        fa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fa)
        fa.fingerabdruecke = lambda daten: [fa.FINGERABDRUCK]           # die Signatur prüft test_sicherheit_weitergabe.ApkPruefung
        with tempfile.TemporaryDirectory() as ordner:
            for version, gut in (("20990101.0000", True), ("20990101.0001", False)):
                app = io.BytesIO()
                with zipfile.ZipFile(app, "w") as z:
                    z.writestr("urheber.pyc", b"\x00VERSION\x00" + version.encode())
                fa.APK = os.path.join(ordner, version + ".apk")
                with zipfile.ZipFile(fa.APK, "w") as z:
                    z.writestr("META-INF/A.RSA", b"signiert")
                    z.writestr("assets/chaquopy/app.imy", app.getvalue())
                    z.writestr("assets/web/lizenzen/DRITTLIZENZEN.md", "# Fremde Bausteine")     # sonst bricht apk_pruefen schon dort ab
                if gut:
                    self.assertEqual(fa.apk_pruefen("20990101.0000"), [])
                else:
                    with self.assertRaises(SystemExit) as f:
                        fa.apk_pruefen("20990101.0000")
                    self.assertIn("passt nicht zur Version", str(f.exception))


class GeraeteRechte(unittest.TestCase):
    """Permissions-Policy (server.schutz_kopf): Die Android-WebView bekommt nur Funktionen, die sie kennt. Annahme (OPTIMIERUNG.md, 30.11.2026):
    Was Android abschaltet, schalten auch alle anderen Fassungen ab; der einzige Unterschied ist GERAETE_AUS_BROWSER und die Kamera (QR-Code)."""

    @staticmethod
    def namen(plattform: str) -> set:
        """Namen der Funktionen im Kopf Permissions-Policy der Fassung plattform (über HO_PLATTFORM, alter Wert danach zurück)."""
        with unittest.mock.patch.dict(os.environ, {"HO_PLATTFORM": plattform}):
            kopf = server.schutz_kopf()["Permissions-Policy"]
        return {teil.split("=", 1)[0].strip() for teil in kopf.split(",")}

    def test_browser_schaltet_alles_ab_was_android_abschaltet(self):
        android, browser = self.namen("android"), self.namen("server")
        nur_browser = {teil.split("=", 1)[0].strip() for teil in server.GERAETE_AUS_BROWSER.split(",")}
        self.assertLessEqual(android, browser)                              # nie eine Funktion nur auf Android aus
        self.assertEqual(browser - android, nur_browser)                     # Unterschied genau die Liste für Browser am Rechner
        self.assertFalse(android & nur_browser)                             # die WebView bekommt keine ihr unbekannte Funktion


if __name__ == "__main__":
    unittest.main()
