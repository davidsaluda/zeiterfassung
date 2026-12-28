# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag „Bausteine aktualisieren“ (09.12.2026, Plan T8), unabhängig vom Bau nur aus Auftrag und Repo geschrieben.

Auftrag: sqlite-web und sqlite-windows 3.54.1 -> 3.55.0, python-windows 3.15.2 -> 3.15.3, node 26.14.0 -> 26.15.0 (nur Prüfwerkzeug);
openssl-android (seit 26.12.2026 3.5.10, nicht mehr aus Chaquopy; die zwei CVEs sind im eigenen Bau behoben). Quellen nur von den offiziellen Adressen aus versionen.json, Summen geprüft; SQLite der
Web-App heißt eigenen Pyodide-Kern neu bauen (EIGENER_KERN, KERN_SUMMEN, dazu der Patch mit Archiv-Adresse und SHA3-256).

Der Test liest die Bauwerkzeuge nur als Text (kein Import, kein Bau, kein Netz). Grenzfälle Jahreswechsel, Schaltjahr, Feiertage, Teilzeit,
0 Minuten, Mitternacht und Routen gelten hier nicht (kein Rechenkern, keine Route). Prüfungen der installierten Werkzeuge (py -3.15, node)
laufen nur auf dem Bau-Rechner und werden sonst übersprungen."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from urllib.parse import urlsplit

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)

ZIEL = {"sqlite-web": "3.55.0", "sqlite-windows": "3.55.0", "python-windows": "3.15.3", "node": "26.15.0"}
OPENSSL_ANDROID = "3.5.10"       # seit 26.12.2026 fest aus cpython-android-source-deps statt aus Chaquopy (Auftrag OpenSSL Android)
# Werkzeuge, deren Anheben eine Installation am Bau-Rechner braucht; die Ausnahme beschließt die Leitung, nicht das Bau-Team.
NUR_INSTALLATION = ("python-windows", "node")
INSTALLATION_OFFEN = "python-windows 3.15.3 und node 26.15.0 brauchen die Installation am Bau-Rechner (Entscheidung der Leitung offen)"
# Stand vor dem Auftrag: Eine neue Version mit alter Summe hieße „Version umgeschrieben, nicht neu gebaut“.
ALT_SQLITE = "3.54.1"
ALT_SUMMEN = {
    "desktop_sqlite_sha3": "c2d09c8babb9399277055c057c97a53f1ffd7c5f11d0c1f2118ffdfa39f2daa4",
    "patch_sqlite_sha3": "b6ced585c750916b1052667239a12c25a7ff34e7f06e1e6e01ecb0427657d9c4",
    "eigener_kern": "1f6e02f4831700ec0b2b0aeee8182ac0ea6069691ee4e0e52341fcebee473dff",
    "pyodide.asm.wasm": "efcb063d57a654e3a34f1e34a433a792981ffc36ed463820cd19483d6341fb5a",
}
HEX64 = re.compile(r"[0-9a-f]{64}")
SQLITE_HOSTS = ("sqlite.org", "www.sqlite.org")
PROZESS_ZEIT = 60
QUELLPROJEKT = os.path.exists(os.path.join(WURZEL, "werkzeuge", "bauen", "versionen.json"))   # kommt nicht in die Weitergabe-Kopie
NUR_QUELLE = "nur im Quellprojekt"


def _lesen(*teile) -> str:
    """Datei des Repos als Text."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as datei:
        return datei.read()


def _wert(muster: str, *teile) -> str:
    """Erste Gruppe von muster in der Datei; fehlt sie, scheitert der Test mit Dateiname."""
    treffer = re.search(muster, _lesen(*teile), re.M)
    if not treffer:
        raise AssertionError(f"{muster!r} nicht in {'/'.join(teile)}")
    return treffer.group(1)


def _baustein(name: str) -> dict:
    """Eintrag name aus werkzeuge/bauen/versionen.json."""
    liste = json.loads(_lesen("werkzeuge", "bauen", "versionen.json"))["bausteine"]
    return next(b for b in liste if b["name"] == name)


def _archivzahl(version: str) -> str:
    """SQLite-Archivnummer wie auf sqlite.org: '3.55.0' -> '3550000', '3.54.1' -> '3540100'."""
    haupt, neben, flick = (int(t) for t in version.split("."))
    return f"{haupt}{neben:02d}{flick:02d}00"


def _zahlen(version: str) -> tuple:
    """'v26.15.0' oder 'Python 3.15.3' -> (26, 15, 0) bzw. (3, 15, 3)."""
    return tuple(int(t) for t in re.search(r"(\d+(?:\.\d+)+)", version).group(1).split("."))


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class Zielversionen(unittest.TestCase):
    """versionen.json trägt die Fassungen aus dem Auftrag; openssl-android bleibt unberührt."""

    def _zielversionen(self, namen):
        """Jeder Baustein aus namen steht in versionen.json auf seiner Zielversion aus ZIEL."""
        for name in namen:
            with self.subTest(name):
                self.assertEqual(_baustein(name)["version"], ZIEL[name])

    def test_angehobene_bausteine(self):
        """Jeder Baustein ohne Installation am Bau-Rechner steht auf der Zielversion."""
        self._zielversionen(n for n in ZIEL if n not in NUR_INSTALLATION)

    @unittest.skip(INSTALLATION_OFFEN)
    def test_angehobene_werkzeuge_mit_installation(self):
        """Python und Node stehen auf der Zielversion; nach der Installation den Skip entfernen."""
        self._zielversionen(NUR_INSTALLATION)

    def test_openssl_android_eigener_bau_schliesst_die_cves(self):
        """3.5.10 aus der Ablage, nicht mehr von Chaquopy mitgeliefert; „eigener_bau“ nennt die zwei CVEs (behoben in 3.5.11), die der eigene Bau
        schon enthält; nichts steht mehr auf der Warteliste."""
        eintrag = _baustein("openssl-android")
        self.assertEqual(eintrag["version"], OPENSSL_ANDROID)
        self.assertNotIn("wartet", eintrag)
        self.assertEqual(eintrag["eigener_bau"]["behoben"], ["CVE-2026-120664", "CVE-2026-95690"])
        self.assertNotIn("mitgeliefert_von", eintrag)

    def test_quellen_bleiben_offiziell(self):
        erwartet = {"sqlite-web": "www.sqlite.org", "sqlite-windows": "www.sqlite.org", "python-windows": "www.python.org",
                    "node": "nodejs.org"}
        for name, host in erwartet.items():
            with self.subTest(name):
                adresse = urlsplit(_baustein(name)["quelle"]["url"])
                self.assertEqual((adresse.scheme, adresse.hostname), ("https", host))

    def test_optimierung_nennt_node(self):
        self.assertIn(f"| Node (nur Prüfwerkzeug) | {_baustein('node')['version']} |", _lesen("OPTIMIERUNG.md"))


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class SqliteWindows(unittest.TestCase):
    """desktop_bauen.py: Version, Archivname und SHA3-256 passen zueinander und zur Liste."""

    def setUp(self):
        """Liest Version und Archivadresse aus desktop_bauen.py."""
        self.version = _wert(r'^SQLITE = "([^"]+)"', "werkzeuge", "bauen", "desktop_bauen.py")
        self.archiv = _wert(r'^SQLITE_ARCHIV = "([^"]+)"', "werkzeuge", "bauen", "desktop_bauen.py")
        self.summe = _wert(r'^SQLITE_SHA3 = "([^"]+)"', "werkzeuge", "bauen", "desktop_bauen.py")

    def test_gleich_der_liste(self):
        eintrag = _baustein("sqlite-windows")
        self.assertEqual(self.version, eintrag["version"])
        self.assertEqual(self.summe, eintrag["pruefsumme"]["wert"])

    def test_archiv_passt_zur_version(self):
        adresse = urlsplit(self.archiv)
        self.assertEqual(adresse.scheme, "https")
        self.assertIn(adresse.hostname, SQLITE_HOSTS)
        self.assertRegex(adresse.path, rf"^/20\d\d/sqlite-dll-win-x64-{_archivzahl(self.version)}\.zip$")

    def test_summe_ist_sha3_und_neu_bei_neuer_version(self):
        self.assertRegex(self.summe, HEX64)
        if self.version != ALT_SQLITE:
            self.assertNotEqual(self.summe, ALT_SUMMEN["desktop_sqlite_sha3"])

    def test_groessentest_zieht_mit(self):
        text = _lesen("tests", "test_groesse_windows.py")
        self.assertIn(f'self.bau.SQLITE, "{self.version}"', text)
        self.assertIn(self.archiv, text)
        self.assertIn(self.summe, text)


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class SqliteWeb(unittest.TestCase):
    """Eigener Pyodide-Kern: web_bauen.py, Bauskript und Patch nennen dieselbe SQLite; neue Version heißt neue Summen."""

    def setUp(self):
        """Liest die SQLite-Version aus web_bauen.py und den Patch des Kerns."""
        self.version = _wert(r'^SQLITE = "([^"]+)"', "werkzeuge", "bauen", "web_bauen.py")
        self.patch = _lesen("werkzeuge", "bauen", "pyodide_sqlite.patch")

    def test_gleich_in_liste_und_bauskript(self):
        self.assertEqual(self.version, _baustein("sqlite-web")["version"])
        self.assertEqual(self.version, _wert(r"^SQLITE_VERSION=(\S+)", "werkzeuge", "bauen", "pyodide_sqlite_bauen.sh"))

    def test_patch_laedt_dieselbe_version(self):
        # Der Patch ist keine Fundstelle der Liste; ohne diesen Test baute ein neuer Kern still die alte SQLite.
        adresse = urlsplit(re.search(r"^\+SQLITE3TARBALL=(\S+)", self.patch, re.M).group(1))
        self.assertEqual(adresse.scheme, "https")
        self.assertIn(adresse.hostname, SQLITE_HOSTS)
        self.assertRegex(adresse.path, rf"^/20\d\d/sqlite-autoconf-{_archivzahl(self.version)}\.tar\.gz$")

    def test_patch_summe_neu_bei_neuer_version(self):
        summe = re.search(r"^\+SQLITE3_SHA3=(\S+)", self.patch, re.M).group(1)
        self.assertRegex(summe, HEX64)
        if self.version != ALT_SQLITE:
            self.assertNotEqual(summe, ALT_SUMMEN["patch_sqlite_sha3"])

    def test_kern_neu_gebaut_bei_neuer_version(self):
        text = _lesen("werkzeuge", "bauen", "web_bauen.py")
        kern = re.search(r'^EIGENER_KERN = \(f"pyodide-core-\{PYODIDE\}-sqlite-\{SQLITE\}\.tar\.bz2", "([0-9a-f]{64})"\)', text, re.M)
        self.assertIsNotNone(kern, "EIGENER_KERN trägt Name mit {SQLITE} und SHA-256")
        wasm = re.search(r'"pyodide\.asm\.wasm": "([0-9a-f]{64})"', text).group(1)
        if self.version != ALT_SQLITE:
            self.assertNotEqual(kern.group(1), ALT_SUMMEN["eigener_kern"])
            self.assertNotEqual(wasm, ALT_SUMMEN["pyodide.asm.wasm"])


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class Pruefwerkzeug(unittest.TestCase):
    """versionen_pruefen.py --offline: alle Fundstellen gleich, ohne Traceback."""

    def test_offline_ohne_befund(self):
        lauf = subprocess.run([sys.executable, os.path.join(WURZEL, "werkzeuge", "pruefen", "versionen_pruefen.py"), "--offline"],
                              capture_output=True, text=True, encoding="utf-8", timeout=PROZESS_ZEIT, cwd=WURZEL)
        self.assertEqual(lauf.returncode, 0, lauf.stdout + lauf.stderr)
        self.assertNotIn("Traceback", lauf.stderr)


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class InstallierteWerkzeuge(unittest.TestCase):
    """Bau-Rechner: Das installierte Werkzeug ist mindestens so neu wie die Liste (sonst baut die Windows-Fassung mit altem Python)."""

    def _version(self, befehl: list) -> tuple:
        """Startet das Werkzeug mit --version und liefert seine Fassung als Zahlentupel."""
        lauf = subprocess.run(befehl, capture_output=True, text=True, timeout=PROZESS_ZEIT)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return _zahlen(lauf.stdout + lauf.stderr)

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("py"), "nur auf dem Windows-Bau-Rechner")
    def test_python_fuer_windows(self):
        self.assertGreaterEqual(self._version(["py", "-3.15", "--version"]), _zahlen(_baustein("python-windows")["version"]))

    @unittest.skipUnless(shutil.which("node"), "Node nicht installiert")
    def test_node_pruefwerkzeug(self):
        self.assertGreaterEqual(self._version(["node", "--version"]), _zahlen(_baustein("node")["version"]))


if __name__ == "__main__":
    unittest.main()
