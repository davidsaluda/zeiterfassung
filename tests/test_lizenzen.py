# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fremde Bausteine und Lizenzen (22.11.2026): DRITTLIZENZEN.md nennt jeden fremden Teil, den eine Fassung mitliefert, mit Version und Lizenz;
die Volltexte liegen in app/web/lizenzen/ und kommen so in jede Fassung (Server, Windows, Android, Web-App, NAS-Zip, Weitergabe).
Die Versionen liest der Wächter aus den Bau-Skripten (und dem Pyodide-Lager, wenn es da ist): Ändert sich eine, wird er rot, bis die Übersicht nachgezogen ist."""
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/test_hilfe.py (Seite Hilfe in Node)
LIZENZEN = os.path.join(WURZEL, "app", "web", "lizenzen")
UEBERSICHT = "DRITTLIZENZEN.md"
EIGENER_TEXT = "Zeiterfassung-LICENSE.txt"                     # Kopie von LICENSE, damit jede Fassung den Text der App selbst zeigen kann
LIZENZ_NAME = "PolyForm Noncommercial 1.0.0"                   # Lizenz der App selbst (Entscheidung des Entwicklers 03.12.2026)
EIGENE_ZEILE = f"| Zeiterfassung | – | {LIZENZ_NAME} |"
# So nennt kein Text mehr die App selbst (keine alten MIT-Versionen, Entscheidung des Entwicklers 05.12.2026); MIT fremder Teile bleibt
NICHT_MEHR = ("MIT-Lizenz", "Lizenz MIT", "Lizenz: MIT", "Open Source", "auch gewerblich")
ERLAUBT_OSI = ("nicht Open Source nach OSI", "kein Open Source nach OSI")    # richtige Abgrenzung, keine Open-Source-Aussage
TEXT_DATEI = re.compile(r"`([\w.-]+\.txt)`")
PYODIDE_PAKET = re.compile(r"Pyodide-Paket `([\w-]+)`[^|]*\| ([^ |]+) \|")
QUELLPROJEKT = os.path.isfile(os.path.join(WURZEL, "werkzeuge", "bauen", "fertige_apps.py"))    # fehlt in der Weitergabe-Kopie
# Python-Pakete -> Distribution, fest statt aus dem Rechner: Die Tests sollen ohne pywebview und Co. gleich laufen
VERTEILUNGEN = {"webview": ["pywebview"], "clr": ["pythonnet"], "bottle": ["bottle"], "_cffi_backend": ["cffi"], "requests": ["requests"]}


def lesen(*teile) -> str:
    """Inhalt einer Datei im Projekt als Text."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def uebersicht() -> str:
    """Die Übersicht, wie die Oberfläche sie lädt."""
    return lesen("app", "web", "lizenzen", UEBERSICHT)


class Uebersicht(unittest.TestCase):
    """Die Übersicht selbst: eine Quelle, jeder genannte Text liegt bei, kein Text ohne Eintrag."""

    def test_wurzel_und_oberflaeche_gleich(self):
        """DRITTLIZENZEN.md im Stammordner ist dieselbe Datei wie die, die jede Fassung mitliefert."""
        self.assertEqual(lesen(UEBERSICHT), uebersicht())

    def test_jeder_text_genannt_und_vorhanden(self):
        """Jeder genannte Lizenztext liegt in app/web/lizenzen, und jede Datei dort ist genannt."""
        genannt = set(TEXT_DATEI.findall(uebersicht()))
        vorhanden = set(os.listdir(LIZENZEN)) - {UEBERSICHT}
        self.assertTrue(genannt)
        self.assertEqual(genannt, vorhanden)

    def test_eigener_code_unter_polyform(self):
        """Source Available (Entscheidung des Entwicklers 03.12.2026, ohne alte MIT-Versionen 05.12.2026): Der eigene Code steht unter PolyForm Noncommercial 1.0.0;
        die Übersicht nennt ihn als erste Zeile mit dem Lizenztext, der in der App aufrufbar ist."""
        self.assertIn("© 2026 David Saluda, Lizenz PolyForm Noncommercial 1.0.0", uebersicht())
        self.assertNotIn("Lizenz MIT", uebersicht())
        self.assertIn(EIGENE_ZEILE, uebersicht())
        self.assertNotIn("alle Rechte vorbehalten", uebersicht())

    def test_anleitungen_nennen_polyform(self):
        """Jede Anleitung hat einen Abschnitt Lizenz mit PolyForm Noncommercial und Link auf LICENSE; kein „Open Source“, kein MIT für die App, kein Hinweis auf alte MIT-Versionen."""
        for name in ("README.md", "WEITERGABE.md", "ENTWICKLER.md", "DESKTOP.md", os.path.join("mobil", "README.md")):
            if not os.path.isfile(os.path.join(WURZEL, name)):
                continue                                                  # in der Weitergabe-Kopie ist WEITERGABE.md die README
            text = lesen(name)
            self.assertIn("## Lizenz", text, name)
            self.assertRegex(text, r"PolyForm Noncommercial.*\]\((\.\./)?LICENSE\)|\]\((\.\./)?LICENSE\).*PolyForm Noncommercial", name)
            for alt in ("schriftliche Zustimmung", "keine Lizenz", "alle Rechte vorbehalten", "Open Source unter", "MIT-Lizenz", "Lizenz: MIT", "bleiben MIT", "auch gewerblich"):
                self.assertNotIn(alt, text, name)

    def test_kein_mit_fuer_die_app(self):
        """Kein Text nennt die App selbst noch MIT oder Open Source, auch nicht als „frühere Versionen“ (Entscheidung des Entwicklers 05.12.2026)."""
        for teile in (("README.md",), ("WEITERGABE.md",), ("ENTWICKLER.md",), ("DESKTOP.md",), ("mobil", "README.md"), ("mobil", "web", "APP-REPO.md"),
                      ("mobil", "web", "datenschutz.html"), ("app", "web", "seiten", "hilfe.js"), ("app", "web", "grundlage.js"), (UEBERSICHT,)):
            if not os.path.isfile(os.path.join(WURZEL, *teile)):
                continue                                                  # in der Weitergabe-Kopie fehlen manche Anleitungen
            text = lesen(*teile)
            for erlaubt in ERLAUBT_OSI:
                text = text.replace(erlaubt, "")
            for alt in NICHT_MEHR:
                self.assertNotIn(alt, text, teile)

    def test_eigener_lizenztext_gleich_license(self):
        """Der Lizenztext der App (app/web/lizenzen) ist dieselbe Datei wie LICENSE im Stammordner."""
        self.assertEqual(lesen("LICENSE"), lesen("app", "web", "lizenzen", EIGENER_TEXT))
        for name in ("README.md", "WEITERGABE.md"):                   # in der Weitergabe-Kopie ist WEITERGABE.md die README
            if os.path.isfile(os.path.join(WURZEL, name)):
                self.assertIn("[DRITTLIZENZEN.md](DRITTLIZENZEN.md)", lesen(name), name)


class Fassungen(unittest.TestCase):
    """Was die Bau-Skripte festlegen, steht mit derselben Version in der Übersicht."""

    def test_windows(self):
        """pywebview und der Bootloader von PyInstaller in der Fassung aus desktop_bauen.py."""
        from werkzeuge.bauen import desktop_bauen
        text = uebersicht()
        self.assertIn(f"| pywebview | {desktop_bauen.WEBVIEW} |", text)
        self.assertIn(f"| PyInstaller-Bootloader | {desktop_bauen.PYINSTALLER} |", text)

    def test_android(self):
        """Jede Bibliothek aus build.gradle, Chaquopy in der Fassung des Plugins und dessen Python-Reihe."""
        app = lesen("mobil", "android", "app", "build.gradle")
        bibliotheken = re.findall(r'implementation "([^:"]+:[^:"]+):([^"]+)"', app)
        self.assertTrue(bibliotheken)
        text = uebersicht()
        for name, version in bibliotheken:
            self.assertIn(f"`{name}` | {version} |", text)
        chaquopy = re.search(r'id "com\.chaquo\.python" version "([^"]+)"', lesen("mobil", "android", "build.gradle"))[1]
        self.assertIn(f"| Chaquopy | {chaquopy} |", text)
        python = re.search(r'version = "([0-9.]+)"', app)[1]
        self.assertRegex(text, rf"\| Python \(Chaquopy\) \| {re.escape(python)}[.0-9]* \|")

    def test_web_pyodide_und_pakete(self):
        """Pyodide in der Fassung aus web_bauen.py und genau die Pakete aus PAKETE: Fällt ein Paket weg (etwa libopenssl), muss auch sein Eintrag gehen."""
        from werkzeuge.bauen import web_bauen
        text = uebersicht()
        self.assertIn(f"| Pyodide | {web_bauen.PYODIDE} |", text)
        self.assertIn(f"| SQLite (im Kern von Pyodide, eigener Bau) | {web_bauen.SQLITE} |", text)
        self.assertEqual({n for n, _ in PYODIDE_PAKET.findall(text)}, set(web_bauen.PAKETE))

    def test_web_versionen_aus_dem_lager(self):
        """Mit Lager: Python in Pyodide und jedes Paket in der Version aus pyodide-lock.json."""
        from werkzeuge.bauen import web_bauen
        lager = os.path.join(WURZEL, "build", "pyodide-" + web_bauen.PYODIDE)
        if not web_bauen.lager_vollstaendig(lager):
            self.skipTest("Pyodide-Lager fehlt (erst python werkzeuge/bauen/web_bauen.py)")
        with open(os.path.join(lager, "pyodide-lock.json"), encoding="utf-8") as f:
            verzeichnis = json.load(f)
        text = uebersicht()
        self.assertIn(f"| Python (Pyodide) | {verzeichnis['info']['python']} |", text)
        self.assertEqual(dict(PYODIDE_PAKET.findall(text)), {n: verzeichnis["packages"][n]["version"] for n in web_bauen.PAKETE})

    def test_jede_fassung_liefert_die_uebersicht(self):
        """Die Übersicht liegt in der Oberfläche: Web-App (oberflaeche_sammeln), Android (oberflaecheKopieren nimmt app/web), Windows (datas web), NAS-Zip (app/)."""
        from werkzeuge.bauen import web_bauen
        self.assertIn("lizenzen/" + UEBERSICHT, web_bauen.oberflaeche_sammeln(os.path.join(WURZEL, "app", "web")))
        self.assertIn('from "../../../app/web"', lesen("mobil", "android", "app", "build.gradle"))
        self.assertIn('datas=[({web!r}, "web")]', lesen("werkzeuge", "bauen", "desktop_bauen.py"))

    @unittest.skipUnless(QUELLPROJEKT, "nur im Quellprojekt")
    def test_nas_zip_enthaelt_die_texte(self):
        """Das NAS-Zip (weitergabe_bauen.nas_zip_bauen) enthält die Übersicht und jeden Lizenztext."""
        from werkzeuge.bauen import weitergabe_bauen
        with tempfile.TemporaryDirectory() as ordner:
            with zipfile.ZipFile(weitergabe_bauen.nas_zip_bauen(ordner)) as z:
                namen = set(z.namelist())
        self.assertLessEqual({"app/web/lizenzen/" + n for n in os.listdir(LIZENZEN)}, namen)

    @unittest.skipUnless(QUELLPROJEKT, "nur im Quellprojekt")
    def test_weitergabe_nimmt_die_uebersicht_mit(self):
        """Die Weitergabe-Kopie hat die Übersicht auch im Stammordner (app/ mit den Texten kopiert sie ohnehin)."""
        from werkzeuge.bauen import weitergabe_bauen
        self.assertIn(UEBERSICHT, weitergabe_bauen.STAMM_DATEIEN)

    @unittest.skipUnless(QUELLPROJEKT, "nur im Quellprojekt")
    def test_weitergabe_nimmt_license_mit(self):
        """Die Quelltext-Kopie trägt LICENSE im Stammordner."""
        from werkzeuge.bauen import weitergabe_bauen
        self.assertIn("LICENSE", weitergabe_bauen.STAMM_DATEIEN)


class WindowsPaket(unittest.TestCase):
    """desktop_bauen.lizenz_befunde: Jede fremde Bibliothek im gebauten Paket steht in der Übersicht."""

    def setUp(self):
        """Lädt desktop_bauen, legt die eigenen App-Module fest und ersetzt die Paketliste durch VERTEILUNGEN."""
        from werkzeuge.bauen import desktop_bauen
        self.bau = desktop_bauen
        self.app = {"server", "kern.regeln", "urheber"}
        patcher = mock.patch("importlib.metadata.packages_distributions", lambda: VERTEILUNGEN)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_bekannte_teile_ohne_befund(self):
        """Standardbibliothek, App, Bootloader und die genannten Pakete und DLLs ergeben keinen Befund."""
        namen = {"json", "server", "kern.regeln", "pyiboot01_bootstrap", "PYZ", "base_library", "webview.platforms.winforms", "clr", "bottle",
                 "_cffi_backend", "python315", "libcrypto-3", "libssl-3", "libffi-8", "VCRUNTIME140", "web.index", "web.lizenzen.DRITTLIZENZEN"}
        self.assertEqual([], self.bau.lizenz_befunde(namen, self.app, uebersicht()))

    def test_eigene_dateiliste_ist_kein_fremder_teil(self):
        """22.11.2026: _internal/web-dateien.txt (desktop_bauen.WEB_LISTE) schreibt der Bau selbst; sie brauchte keinen Eintrag in der Übersicht."""
        liste = os.path.splitext(self.bau.WEB_LISTE)[0]
        self.assertEqual([], self.bau.lizenz_befunde({"json", liste, "web.lizenzen.DRITTLIZENZEN"}, self.app, uebersicht()))

    def test_unbekannte_bibliothek_ist_ein_befund(self):
        """Ein Paket, das die Übersicht nicht nennt, und eine unbekannte DLL sind Befunde."""
        befunde = self.bau.lizenz_befunde({"json", "requests.api", "fremd-1", "web.lizenzen.DRITTLIZENZEN"}, self.app, uebersicht())
        self.assertEqual(len(befunde), 2)
        self.assertTrue(any("requests" in b for b in befunde) and any("fremd-1" in b for b in befunde))

    def test_ohne_uebersicht_im_paket_ein_befund(self):
        """Fehlt die Übersicht im Paket, ist das ein Befund."""
        self.assertTrue(self.bau.lizenz_befunde({"json"}, self.app, uebersicht()))
        self.assertEqual([], self.bau.lizenz_befunde({"json", "web.lizenzen.DRITTLIZENZEN"}, self.app, uebersicht()))


@unittest.skipUnless(QUELLPROJEKT, "nur im Quellprojekt")
class Auslieferung(unittest.TestCase):
    """fertige_apps: Windows-App und APK werden nur mit der Übersicht bereitgestellt (lizenzen_dabei, windows_lizenzen_pruefen)."""

    def test_apk_mit_und_ohne(self):
        from werkzeuge.bauen import fertige_apps
        for namen, erwartet in ((["assets/web/index.html", "assets/web/lizenzen/" + UEBERSICHT], True), (["assets/web/index.html"], False)):
            puffer = io.BytesIO()
            with zipfile.ZipFile(puffer, "w") as z:
                for n in namen:
                    z.writestr(n, "x")
            with zipfile.ZipFile(puffer) as z:
                self.assertEqual(fertige_apps.lizenzen_dabei(z.namelist(), "assets/web/"), erwartet)

    def test_windows_mit_und_ohne(self):
        """Mit Übersicht und nur genannten Teilen geht es durch; ohne Übersicht oder mit unbekannter Bibliothek bricht es ab."""
        from werkzeuge.bauen import desktop_bauen, fertige_apps
        for namen, bricht_ab in (({"json", "webview", "web.lizenzen.DRITTLIZENZEN"}, False), ({"json", "webview"}, True),
                                 ({"json", "requests", "web.lizenzen.DRITTLIZENZEN"}, True)):
            with mock.patch.object(desktop_bauen, "paket_namen", lambda pfad, n=namen: n),                  mock.patch("importlib.metadata.packages_distributions", lambda: VERTEILUNGEN):
                if bricht_ab:
                    with self.assertRaises(SystemExit):
                        fertige_apps.windows_lizenzen_pruefen("Zeiterfassung.exe")
                else:
                    fertige_apps.windows_lizenzen_pruefen("Zeiterfassung.exe")


class Server(unittest.TestCase):
    """Der Server liefert die Übersicht und die Lizenztexte aus app/web/lizenzen aus, wie die Hilfe sie lädt."""

    def test_uebersicht_und_text_abrufbar(self):
        import server
        from tests.vorlage import SERVER_TAKT
        httpd, _ = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        for name in (UEBERSICHT, "Apache-2.0.txt"):
            with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/lizenzen/{name}") as r:
                self.assertEqual(r.status, 200)
                with open(os.path.join(LIZENZEN, name), "rb") as f:
                    self.assertEqual(r.read(), f.read())


class Hilfe(unittest.TestCase):
    """Unter „Über diese App“: Abschnitt „Fremde Bausteine und Lizenzen“ als Liste je Fassung, Lizenztext im Blatt, alles nur als Text eingesetzt."""

    def js(self) -> str:
        """Quelltext der Seite Hilfe."""
        return lesen("app", "web", "seiten", "hilfe.js")

    def test_app_selbst_unter_polyform(self):
        """Der Abschnitt nennt zuerst die Lizenz der App selbst (PolyForm Noncommercial); ihr Text kommt als erste Zeile aus der Übersicht."""
        abschnitt = self.js()[self.js().index("const lizenzAbschnitt"):]
        self.assertIn(f"Die App selbst steht unter der Lizenz {LIZENZ_NAME}", abschnitt[:abschnitt.index("lizenz-liste")])
        self.assertLess(uebersicht().index(EIGENE_ZEILE), uebersicht().index("## Windows-App"))

    def funktion(self, name: str) -> str:
        """Rumpf der Funktion name aus hilfe.js."""
        teil = self.js()[self.js().index("function " + name):]
        return teil[:teil.index("\n}\n")]

    def test_laden_einmal_je_datei_und_relativ(self):
        """Jede Datei kommt einmal über fetch (Apache-2.0 und MPL-2.0 nennen mehrere Zeilen), relativ zum Ordner, nur mit gültigem Namen."""
        teil = self.funktion("lizenzLaden")
        self.assertIn("fetch(LIZENZ_ORDNER + name)", teil)            # relativ: gilt auch unter /mobil/ und GitHub Pages
        self.assertIn("LIZENZ_GELADEN", teil)
        self.assertIn("LIZENZ_NAME.test(name)", teil)

    def test_lizenztext_im_blatt_nur_als_text(self):
        """Der Lizenztext steht in einem Blatt mit Schließen, eingesetzt über textContent; kein innerHTML im ganzen Abschnitt."""
        teil = self.funktion("lizenzText")
        self.assertIn("blatt(", teil)
        self.assertIn(".textContent", teil)
        self.assertIn("blattZu", teil)
        js = self.js()
        abschnitt = js[js.index("const LIZENZ_ORDNER"):js.index("async function seiteHilfe")]
        self.assertIn("k.textContent = text", abschnitt)               # jeder Wert aus der Datei nur als Text (kein innerHTML in hilfe.js, test_hilfe)
        self.assertIn("lizenzText", lesen("app", "web", "anlauf.js"))
        self.assertIn('data-auf="lizenzListe"', self.js())                # Liste lädt beim Aufklappen (toggle in anlauf.js)
        self.assertIn("lizenzListe", lesen("app", "web", "anlauf.js"))

    def test_keine_dateinamen_wolke(self):
        """Kein Knopf „Übersicht anzeigen“ und keine Knöpfe mit Dateinamen mehr."""
        self.assertNotIn("Übersicht anzeigen", self.js())
        self.assertNotIn("lizenz-dateien", self.js())

    def gruppen(self, md: str) -> list:
        """lizenzGruppen in Node auf den Text md angewandt."""
        import test_hilfe
        return test_hilfe.in_node(f"console.log(JSON.stringify(lizenzGruppen({json.dumps(md)})));")

    def test_liste_aus_der_echten_uebersicht(self):
        """Zuerst die App selbst (eigene Lizenz, seit 01.12.2026), dann drei Fassungen mit allen Zeilen der Tabelle, Spalten über die Kopfzeile;
        je genanntem Text ein Knopf „Lizenztext“ in der Zeile."""
        md = uebersicht()
        gruppen = self.gruppen(md)
        self.assertEqual([g["titel"] for g in gruppen], ["Die App selbst", "Windows-App", "Android-App", "Web-App ohne Server"])
        zeilen = [z for z in md.splitlines() if z.startswith("| ") and not z.startswith("| Teil ")]
        teile = [t for g in gruppen for t in g["teile"]]
        self.assertEqual(len(teile), len(zeilen))
        self.assertTrue(all(t["name"] and t["version"] and t["lizenz"] and t["wofuer"] for t in teile))
        nach_name = {t["name"]: t for t in teile}
        self.assertEqual(nach_name["Python"]["texte"], ["Python-LICENSE.txt", "Python-Anerkennungen.txt"])
        self.assertEqual(nach_name["SQLite"]["texte"], [])
        self.assertIn("Pyodide-Paket pycryptodome (AES-GCM und PBKDF2, ohne OpenSSL)", nach_name)       # Backticks weg
        self.assertFalse([t for t in teile if "`" in str(t) or "|" in str(t)])
        self.assertEqual({d for t in teile for d in t["texte"]}, set(TEXT_DATEI.findall(md)))

    def test_fremde_dateinamen_kein_knopf(self):
        """Ein Dateiname mit Weg (../) wird kein Knopf; Spalten zählen nach der Kopfzeile, nicht nach der Stelle."""
        md = ("## Fassung\n\n| Teil | Lizenz | Version | Wofür | Text |\n|---|---|---|---|---|\n"
              "| A | MIT | 1 | Zweck | `../geheim.txt`, `gut.txt` |\n")
        self.assertEqual(self.gruppen(md), [{"titel": "Fassung", "teile": [{"name": "A", "version": "1", "lizenz": "MIT", "wofuer": "Zweck", "texte": ["gut.txt"]}]}])


if __name__ == "__main__":
    unittest.main()
