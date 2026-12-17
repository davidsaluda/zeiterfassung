# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Verkleinerte Standardbibliothek der Web-App ohne Server (web_bauen.py, Phase 3 „Apps verkleinern“, Maßnahme B1).

Der Bau packt python_stdlib.zip neu, nur mit den Modulen, die app.zip, die geladenen Pakete und der Start von Pyodide brauchen (Import-Hülle).
Die Hülle wird bei jedem Bau aus app.zip gerechnet. Geprüft an erfundenen Mini-Zips und, wenn das Pyodide-Lager da ist, am echten Bau."""
import base64
import gzip
import hashlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, ".."))
from werkzeuge.bauen import web_bauen  # noqa: E402

LAGER = os.path.join(HIER, "..", "build", "pyodide-" + web_bauen.PYODIDE)
ZEIT = (2020, 2, 29, 23, 59, 58)                           # Schalttag kurz vor Mitternacht: muss beim Neupacken erhalten bleiben
SPAETER_IMPORT = "def f():\n    import importlib\n    return importlib.import_module('wave')\n"
VERSTECKTE_IMPORTE = ("exec('import wave')\n", "eval('1')\n", "compile('import wave', 'x', 'exec')\n", "imp = __import__\nimp('wave')\n",
                      "import importlib\nladen = importlib.import_module\nladen('wave')\n", "ausfuehren = exec\nausfuehren('import wave')\n")
NODE = shutil.which("node")
NODE_ZEIT = 900                                            # Sekunden; die Maschine ist beim Testlauf oft stark belastet
# Prüfhilfe für node: startet Pyodide aus dem gebauten Ordner wie kern.js (Pakete, app.zip unter /app), importiert jede Modulliste und meldet
# die Fehler und sys.modules als JSON.
IMPORT_PROBE = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [ordner, liste] = process.argv.slice(2);
const { loadPyodide } = await import(pathToFileURL(ordner + "/pyodide/pyodide.mjs").href);
const py = await loadPyodide({ indexURL: ordner + "/pyodide/" });
py.setStdout({ batched: () => {} });
py.setStderr({ batched: () => {} });
await py.loadPackage(["pycryptodome"], { messageCallback: () => {} });
py.unpackArchive(new Uint8Array(readFileSync(ordner + "/app.zip")), "zip", { extractDir: "/app" });
py.globals.set("namen", py.toPy(JSON.parse(readFileSync(liste, "utf-8"))));
const ergebnis = py.runPython(`
import importlib, json, sys, warnings
sys.path.insert(0, "/app")
warnings.simplefilter("ignore")
fehler = {}
for n in namen:
    try:
        importlib.import_module(n)
    except BaseException as e:
        fehler[n] = type(e).__name__ + ": " + str(e)
json.dumps({"fehler": fehler, "module": sorted(sys.modules)})`);
process.stdout.write(ergebnis, () => process.exit(0));
"""
# Prüfhilfe für node: startet die gebaute Web-App wie kern.js, ohne Netz (fetch nach außen schlägt fehl), und lässt KRYPTO_PY rechnen.
KRYPTO_PROBE = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [ordner, eingabe, skript] = process.argv.slice(2);
const echt = globalThis.fetch;
globalThis.fetch = (ziel, ...rest) => String(ziel).startsWith("file:") ? echt(ziel, ...rest) : Promise.reject(new Error("Netz gesperrt: " + ziel));
const { loadPyodide } = await import(pathToFileURL(ordner + "/pyodide/pyodide.mjs").href);
const py = await loadPyodide({ indexURL: ordner + "/pyodide/" });
py.setStdout({ batched: () => {} });
await py.loadPackage(["pycryptodome"], { messageCallback: () => {} });
py.unpackArchive(new Uint8Array(readFileSync(ordner + "/app.zip")), "zip", { extractDir: "/app" });
py.globals.set("eingabe", readFileSync(eingabe, "utf-8"));
process.stdout.write(py.runPython(readFileSync(skript, "utf-8")), () => process.exit(0));
"""
# Läuft in Pyodide: Prüfwerte, Zufallsfälle und Sync-Datei aus CPython (eingabe), Antwort als JSON.
KRYPTO_PY = r"""
import base64, hashlib, json, sys
sys.path.insert(0, "/app")
from daten import aes, sicherung
import pruefdaten
e = json.loads(eingabe)
salz = bytes.fromhex(e["salz"])
roh = base64.b64decode(e["datei"])
kopf, inhalt = sicherung.auspacken(roh, passwort=e["passwort"])
def abgelehnt(stelle, passwort=e["passwort"]):
    kaputt = bytearray(roh)
    if stelle is not None:
        kaputt[stelle] ^= 1
    try:
        sicherung.auspacken(bytes(kaputt), passwort=passwort)
        return "angenommen"
    except sicherung.SicherungFehler as f:
        return str(f)
def fall(k, n, d, a):
    return aes.verschluesseln(bytes.fromhex(k), bytes.fromhex(n), bytes.fromhex(d), bytes.fromhex(a)).hex()
schluessel = sicherung.schluessel_ableiten(e["passwort"], salz, sicherung.RUNDEN_MIN)
json.dumps({"openssl": aes._lib is not None, "pbkdf2_hmac": hasattr(hashlib, "pbkdf2_hmac"), "selbsttest": aes.selbsttest(),
            "rechenwerte": pruefdaten.anzahl(), "abweichungen": len(pruefdaten.selbsttest()),
            "rfc7914": sicherung.schluessel_ableiten("passwd", b"salt", 1).hex(), "voll": sicherung.schluessel_ableiten(e["passwort"], salz).hex(),
            "gcm": aes.verschluesseln(bytes([0x11]) * 32, bytes([0x22]) * 12, "Zeiterfassung Testinhalt".encode(), b"KOPF").hex(),
            "faelle": [fall(*f) for f in e["faelle"]], "zurueck": all(aes.entschluesseln(bytes.fromhex(k), bytes.fromhex(n), bytes.fromhex(g), bytes.fromhex(a)) == bytes.fromhex(d)
                                                                    for (k, n, d, a), g in zip(e["faelle"], e["erwartet"])),
            "kopf": kopf, "inhalt": hashlib.sha256(inhalt).hexdigest(), "falsches_passwort": abgelehnt(None, "falsch"),
            "einmalwert": abgelehnt(30), "daten": abgelehnt(len(roh) // 2), "marke": abgelehnt(len(roh) - 1),
            "eigene": base64.b64encode(sicherung.packen(inhalt, kopf["art"], schluessel, salz, sicherung.RUNDEN_MIN, "pyodide", kopf["erstellt"])).decode()})
"""
RFC7914 = "55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc49ca9cccf179b645991664b39d77ef317c71b845b1e30bd509112041d3a19783"   # RFC 7914, Abschnitt 11, c=1
GCM_FEST = "4d926e3da5bdf93e964cab522f86bdb06ce7a48c02e0c03fd8100ba53527d547dbcb42fb0208ef40"   # OpenSSL, Schlüssel 0x11, Einmalwert 0x22, Kopf „KOPF“
SYNC_PASSWORT = "Prüf-Passwort ß"                          # erfunden, nur für diesen Test
SYNC_INHALT = json.dumps({"tage": [{"datum": "2028-02-29", "ho": 480}, {"datum": "2027-01-01", "ho": 0}]}).encode()   # Schalttag, Feiertag mit 0 Minuten
ZUFALLSFAELLE = 60
SQLITE_PY = "import json, sqlite3\njson.dumps(sqlite3.sqlite_version)\n"   # läuft in Pyodide: die SQLite-Fassung im Kern
# Läuft in Pyodide ohne pycryptodome: Die App startet, Tage lassen sich schreiben und lesen, Sicherung und Synchronisierung sagen, was fehlt.
PANNE_PY = r"""
import json, sys
sys.path.insert(0, "/app")
import web_start
from daten import aes
web_start.starten("/daten")
def frage(methode, pfad, inhalt=None):
    koerper = json.dumps(inhalt).encode() if inhalt is not None else b""
    status, _, antwort = web_start.anfrage(methode, pfad, "application/json" if inhalt is not None else "", "", koerper)
    return [status, bytes(antwort).decode("utf-8", "replace")]
json.dumps({"verfuegbar": aes.verfuegbar(), "selbsttest": web_start.selbsttest(),
            "tag": frage("PUT", "/api/tag", {"datum": "2028-02-29", "ho": "8:00", "dst": "", "art": "", "notiz": ""})[0],
            "monat": frage("GET", "/api/monat/2028/2"), "passwort": frage("POST", "/api/handysicherung/passwort", {"passwort": "Nur-ein-Test-2033"}),
            "sichern": frage("POST", "/api/handysicherung/jetzt", {}), "sync": frage("POST", "/api/abgleich/passwort", {"passwort": "Nur-ein-Test-2033"})})
"""
BIBLIOTHEK = {"importlib/__init__.py": "", "wave.py": "import struct\n", "struct.py": "", "xml/__init__.py": "", "xml/dom/__init__.py": "",
              "email/__init__.py": "def f():\n    from . import utils\n", "email/utils.py": "", "email/charset.py": ""}


def _zip(dateien: dict, ordner: tuple = ()) -> bytes:
    """Baut eine Zip im Speicher: {Name: Text}, dazu leere Ordner-Einträge (ordner), alle mit fester Zeit."""
    ziel = io.BytesIO()
    with zipfile.ZipFile(ziel, "w") as z:
        for name in ordner:
            z.writestr(zipfile.ZipInfo(name, ZEIT), b"")
        for name, text in dateien.items():
            info = zipfile.ZipInfo(name, ZEIT)
            info.compress_type = zipfile.ZIP_STORED if name.endswith(".txt") else zipfile.ZIP_DEFLATED
            z.writestr(info, text)
    return ziel.getvalue()


def _namen(daten: bytes) -> set:
    """Die Einträge einer Zip im Speicher."""
    with zipfile.ZipFile(io.BytesIO(daten)) as z:
        return set(z.namelist())


class Huelle(unittest.TestCase):
    """Welche Module der Standardbibliothek die App braucht, auch über späte Importe."""

    def test_spaeter_import_ueber_importlib_ist_eine_luecke(self):
        """Ein Modul, das die App erst in einer Funktion über importlib lädt, fehlt in der gekürzten Zip: Das ist eine Lücke."""
        app, voll = _zip({"a.py": SPAETER_IMPORT}), _zip(BIBLIOTHEK)
        kurz = _zip({n: t for n, t in BIBLIOTHEK.items() if n != "wave.py"})
        self.assertEqual(web_bauen.luecken(app, voll, kurz), {"wave"})

    def test_import_in_einer_funktion_ist_eine_luecke(self):
        """Ein Import in einer Funktion und dessen eigene Importe zählen als gebraucht."""
        app, voll = _zip({"a.py": "def f():\n    import wave\n"}), _zip(BIBLIOTHEK)
        kurz = _zip({n: t for n, t in BIBLIOTHEK.items() if n not in ("wave.py", "struct.py")})
        self.assertEqual(web_bauen.luecken(app, voll, kurz), {"wave", "struct"})

    def test_huelle_nimmt_spaeten_import_und_seine_importe_auf(self):
        """Die Hülle nimmt den späten Import samt Folge-Importen auf, aber nichts Ungenutztes und keine Module der App."""
        huelle = web_bauen.huelle(_zip({"a.py": SPAETER_IMPORT}), _zip(BIBLIOTHEK))
        self.assertTrue({"importlib", "wave", "struct"} <= huelle, huelle)
        self.assertNotIn("xml", huelle)
        self.assertNotIn("a", huelle)                       # nur Module der Bibliothek, nicht die der App

    def test_import_ueber_dunder_import_und_import_module_ohne_modul(self):
        """Auch __import__("x") und ein direkt importiertes import_module("x") gehören zur Hülle."""
        app = _zip({"a.py": "from importlib import import_module\nimport_module('xml.dom')\n__import__('wave')\n"})
        self.assertTrue({"xml", "xml.dom", "wave"} <= web_bauen.huelle(app, _zip(BIBLIOTHEK)))

    def test_relativer_import_im_paket(self):
        """„from . import x“ in einem Paket wird zum vollen Modulnamen aufgelöst."""
        huelle = web_bauen.huelle(_zip({"a.py": "import email\n"}), _zip(BIBLIOTHEK))
        self.assertIn("email.utils", huelle)
        self.assertNotIn("email.charset", huelle)

    def test_app_in_paketen_wird_ganz_erfasst(self):
        """Liegt die App in Paketen (kern/, daten/), zählen auch deren Module und späten Importe."""
        app = _zip({"kern/__init__.py": "", "kern/regeln.py": "from . import hilfe\n", "kern/hilfe.py": "def f():\n    import wave\n"})
        self.assertIn("wave", web_bauen.huelle(app, _zip(BIBLIOTHEK)))

    def test_importe_der_pakete_gehoeren_zur_huelle(self):
        """Was die Python-Teile der Pyodide-Pakete (Wheels) importieren, bleibt in der Bibliothek."""
        paket = _zip({"sqlite3/__init__.py": "from sqlite3.dbapi2 import *\n", "sqlite3/dbapi2.py": "import struct\n"})
        self.assertIn("struct", web_bauen.huelle(_zip({"a.py": "import sqlite3\n"}), _zip(BIBLIOTHEK), (paket,)))

    def test_import_ohne_festen_namen_in_der_app_bricht_ab(self):
        """Ein Import der App, dessen Name erst zur Laufzeit feststeht, bricht den Bau mit dem Dateinamen ab."""
        app = _zip({"a.py": "import importlib\nname = 'wave'\nimportlib.import_module(name)\n"})
        with self.assertRaises(SystemExit) as fehler:
            web_bauen.huelle(app, _zip(BIBLIOTHEK))
        self.assertIn("a.py", str(fehler.exception))

    def test_syntaxfehler_in_der_bibliothek_bricht_ab(self):
        """Eine unlesbare Datei bricht den Bau mit ihrem Namen ab, statt ihre Importe still zu übergehen."""
        with self.assertRaises(SystemExit) as fehler:
            web_bauen.huelle(_zip({"a.py": "import wave\n"}), _zip({**BIBLIOTHEK, "wave.py": "def (:\n"}))
        self.assertIn("wave.py", str(fehler.exception))

    def test_kodierungen_aus_texten_gehoeren_zur_huelle(self):
        """Kodierungsnamen in Texten (auch als Alias und in Großschrift) holen ihr Modul unter encodings, andere nicht."""
        bibliothek = _zip({"encodings/__init__.py": "", "encodings/aliases.py": "aliases = {'latin1': 'latin_1', 'iso_8859_1': 'latin_1'}\n",
                           "encodings/latin_1.py": "", "encodings/cp1252.py": "", "encodings/koi8_r.py": "", "encodings/utf_16_be.py": ""})
        app = _zip({"a.py": "b'x'.decode('CP1252')\n'x'.encode('ISO-8859-1')\nopen('f', encoding='utf-16-be')\n"})
        huelle = web_bauen.huelle(app, bibliothek)
        self.assertTrue({"encodings.cp1252", "encodings.latin_1", "encodings.utf_16_be"} <= huelle, huelle)
        self.assertNotIn("encodings.koi8_r", huelle)

    def test_versteckter_import_in_der_app_bricht_ab(self):
        """exec, eval, compile (auch als Alias) und ein Verweis auf __import__ oder import_module ohne Aufruf (Alias) brechen den Bau mit dem Dateinamen ab:
        Die Hülle sähe das geladene Modul sonst nicht."""
        for quelle in VERSTECKTE_IMPORTE:
            with self.subTest(quelle=quelle):
                with self.assertRaises(SystemExit) as fehler:
                    web_bauen.huelle(_zip({"a.py": quelle}), _zip(BIBLIOTHEK))
                self.assertIn("a.py", str(fehler.exception))

    def test_versteckter_import_in_der_bibliothek_und_re_compile_brechen_nicht_ab(self):
        """Nur die App wird streng geprüft; re.compile ist kein compile."""
        bibliothek = _zip({**BIBLIOTHEK, "wave.py": "exec('x = 1')\nimp = __import__\n"})
        self.assertIn("wave", web_bauen.huelle(_zip({"a.py": "import re\nre.compile('x')\nimport wave\n"}), bibliothek))

    def test_aliasliste_in_anderer_form_bricht_verstaendlich_ab(self):
        """Steht die Liste der Kodierungen anders in encodings/aliases.py (hier mit Typangabe), bricht der Bau mit dem Dateinamen ab."""
        bibliothek = _zip({"encodings/__init__.py": "", "encodings/aliases.py": "aliases: dict = {'latin1': 'latin_1'}\n"})
        with self.assertRaises(SystemExit) as fehler:
            web_bauen.huelle(_zip({"a.py": ""}), bibliothek)
        self.assertIn("aliases.py", str(fehler.exception))


class Kuerzen(unittest.TestCase):
    """Die neu gepackte Zip: nur die Hülle, sonst unverändert und bei gleichen Quellen gleich."""

    def setUp(self):
        """Volle Mini-Bibliothek mit Ordnern und Datendateien, gekürzt für eine App, die nur email braucht."""
        self.voll = _zip({**BIBLIOTHEK, "email/hinweis.txt": "x", "xml/hinweis.txt": "y"}, ordner=("email/", "xml/", "xml/dom/"))
        self.kurz = web_bauen.bibliothek_kuerzen(self.voll, _zip({"a.py": "import email\n"}))

    def test_nur_die_huelle_ohne_leere_ordner(self):
        """Nur die Hülle samt Ordnern und Dateien behaltener Pakete; Ordner ohne behaltenes Modul fallen weg."""
        start = {"importlib/__init__.py"}                    # lädt Pyodide immer (HUELLE_START)
        self.assertEqual(_namen(self.kurz) - start, {"email/", "email/__init__.py", "email/utils.py", "email/hinweis.txt"})

    def test_eintraege_bleiben_unveraendert(self):
        """Zeit, Packart und Inhalt jedes behaltenen Eintrags bleiben wie in der vollen Zip."""
        with zipfile.ZipFile(io.BytesIO(self.voll)) as voll, zipfile.ZipFile(io.BytesIO(self.kurz)) as kurz:
            for info in kurz.infolist():
                alt = voll.getinfo(info.filename)
                self.assertEqual((info.date_time, info.compress_type, kurz.read(info)), (alt.date_time, alt.compress_type, voll.read(alt)))

    def test_gleiche_quellen_ergeben_dieselbe_datei(self):
        """Gleiche Quellen ergeben dieselbe Zip und damit dieselbe Prüfsumme im Dienst-Skript."""
        self.assertEqual(self.kurz, web_bauen.bibliothek_kuerzen(self.voll, _zip({"a.py": "import email\n"})))


@unittest.skipUnless(web_bauen.lager_vollstaendig(LAGER), "Pyodide-Lager fehlt (python werkzeuge/bauen/web_bauen.py)")
class EchterBau(unittest.TestCase):
    """Der Bau gegen das echte Pyodide-Lager und die echte app.zip."""

    @classmethod
    def setUpClass(cls):
        """Sammelt die Seite einmal aus dem echten Lager und liest die volle Bibliothek."""
        cls.seite = web_bauen.dateien_sammeln(LAGER)
        with open(os.path.join(LAGER, "python_stdlib.zip"), "rb") as f:
            cls.voll = f.read()
        cls.pakete = tuple(i for n, i in cls.seite.items() if n.endswith(".whl"))

    def test_jedes_modul_aus_app_zip_loest_sich_in_der_gekuerzten_bibliothek_auf(self):
        """Jedes Modul aus app.zip findet alle seine Importe (auch späte) in der gekürzten Bibliothek, und sie ist kleiner."""
        kurz = self.seite["pyodide/python_stdlib.zip"]
        self.assertEqual(web_bauen.luecken(self.seite["app.zip"], self.voll, kurz, self.pakete), set())
        self.assertLess(len(kurz), len(self.voll))

    def _seite_schreiben(self, ordner: str) -> None:
        """Legt die gebaute Seite in ordner ab, so wie sie ausgeliefert wird."""
        for name, inhalt in self.seite.items():
            os.makedirs(os.path.dirname(os.path.join(ordner, name)), exist_ok=True)
            with open(os.path.join(ordner, name), "wb") as f:
                f.write(inhalt)

    def _importieren(self, ordner: str, bibliothek: bytes, namen: list) -> dict:
        """Importiert die Module namen in Pyodide unter node, mit dieser python_stdlib.zip im gebauten Ordner. -> {"fehler": …, "module": …}"""
        with open(os.path.join(ordner, "pyodide", "python_stdlib.zip"), "wb") as f:
            f.write(bibliothek)
        lauf = subprocess.run([NODE, os.path.join(ordner, "probe.mjs"), ordner, os.path.join(ordner, "namen.json")],
                              capture_output=True, text=True, encoding="utf-8", timeout=NODE_ZEIT)
        self.assertEqual(lauf.returncode, 0, lauf.stderr[-2000:])
        return json.loads(lauf.stdout)

    @unittest.skipUnless(NODE, "node fehlt")
    def test_jedes_modul_aus_app_zip_laesst_sich_mit_der_gekuerzten_bibliothek_importieren(self):
        """Echter Import in Pyodide: Jedes Modul aus app.zip und jedes Modul der gekürzten Zip lädt mit ihr genauso wie mit der vollen
        (gleiche Fehler, gleiche sys.modules), und kein Modul der App scheitert."""
        kurz = self.seite["pyodide/python_stdlib.zip"]
        app = sorted(web_bauen._module(self.seite["app.zip"]))
        namen = app + sorted(web_bauen._module(kurz))
        with tempfile.TemporaryDirectory() as ordner:
            self._seite_schreiben(ordner)
            with open(os.path.join(ordner, "probe.mjs"), "w", encoding="utf-8") as f:
                f.write(IMPORT_PROBE)
            with open(os.path.join(ordner, "namen.json"), "w", encoding="utf-8") as f:
                json.dump(namen, f)
            gekuerzt, voll = self._importieren(ordner, kurz, namen), self._importieren(ordner, self.voll, namen)
        self.assertEqual(gekuerzt, voll)
        self.assertEqual(set(voll["fehler"]) & set(app), set())

    def _krypto_in_pyodide(self, eingabe: dict, skript: str = KRYPTO_PY, ohne: str = "") -> dict:
        """Lässt skript in der gebauten Seite unter node rechnen (ohne Netz); ohne: Dateien der Seite, die fehlen sollen (Anfang des Pfads). -> Antwort als dict."""
        with tempfile.TemporaryDirectory() as ordner:
            self._seite_schreiben(ordner)
            for name in [n for n in self.seite if ohne and n.startswith(ohne)]:
                os.remove(os.path.join(ordner, name))
            for name, text in (("probe.mjs", KRYPTO_PROBE), ("krypto.py", skript), ("eingabe.json", json.dumps(eingabe))):
                with open(os.path.join(ordner, name), "w", encoding="utf-8") as f:
                    f.write(text)
            lauf = subprocess.run([NODE, os.path.join(ordner, "probe.mjs"), ordner, os.path.join(ordner, "eingabe.json"), os.path.join(ordner, "krypto.py")],
                                  capture_output=True, text=True, encoding="utf-8", timeout=NODE_ZEIT)
        self.assertEqual(lauf.returncode, 0, lauf.stderr[-2000:])
        return json.loads(lauf.stdout)

    @unittest.skipUnless(NODE, "node fehlt")
    def test_verschluesselung_in_pyodide_gleich_wie_mit_openssl(self):
        """Seit Pyodide 314 (ohne OpenSSL) rechnet die Web-App mit pycryptodome. PBKDF2 und AES-256-GCM sind bitgleich mit OpenSSL hier (feste Werte,
        Zufallsfälle), eine Sync-Datei von hier lässt sich dort lesen und umgekehrt, veränderte Daten und ein falsches Passwort werden abgelehnt.
        Dazu der Selbsttest des Rechenkerns in derselben Laufzeit."""
        from daten import aes, sicherung
        import pruefdaten
        zufall = random.Random(20261122)
        faelle = [tuple(zufall.randbytes(n).hex() for n in (32, 12, zufall.randint(0, 1000), zufall.randint(0, 100))) for _ in range(ZUFALLSFAELLE)]
        erwartet = [aes.verschluesseln(*(bytes.fromhex(x) for x in f)).hex() for f in faelle]
        salz = bytes(range(100, 116))
        schluessel = sicherung.schluessel_ableiten(SYNC_PASSWORT, salz, sicherung.RUNDEN_MIN)
        datei = sicherung.packen(SYNC_INHALT, "abgleich", schluessel, salz, sicherung.RUNDEN_MIN, "cpython", "2026-12-31T23:59:59")
        w = self._krypto_in_pyodide({"salz": salz.hex(), "passwort": SYNC_PASSWORT, "datei": base64.b64encode(datei).decode(), "faelle": faelle, "erwartet": erwartet})
        self.assertEqual((w["openssl"], w["pbkdf2_hmac"], w["selbsttest"]), (False, False, True))
        self.assertEqual((w["rechenwerte"], w["abweichungen"]), (pruefdaten.anzahl(), 0))
        self.assertEqual((w["rfc7914"], sicherung.schluessel_ableiten("passwd", b"salt", 1).hex()), (RFC7914, RFC7914))
        self.assertEqual(w["voll"], sicherung.schluessel_ableiten(SYNC_PASSWORT, salz).hex())               # die echte Rundenzahl
        self.assertEqual((w["gcm"], aes.verschluesseln(bytes([0x11]) * 32, bytes([0x22]) * 12, "Zeiterfassung Testinhalt".encode(), b"KOPF").hex()), (GCM_FEST, GCM_FEST))
        self.assertEqual(w["faelle"], erwartet)
        self.assertTrue(w["zurueck"])
        self.assertEqual((w["kopf"]["geraet"], w["inhalt"]), ("cpython", hashlib.sha256(SYNC_INHALT).hexdigest()))
        self.assertEqual((w["einmalwert"], w["daten"], w["marke"], w["falsches_passwort"]), (sicherung.BESCHAEDIGT,) * 3 + (sicherung.FALSCHES_PASSWORT,))
        kopf, inhalt = sicherung.auspacken(base64.b64decode(w["eigene"]), passwort=SYNC_PASSWORT)
        self.assertEqual((kopf["geraet"], inhalt), ("pyodide", SYNC_INHALT))

    @unittest.skipUnless(NODE, "node fehlt")
    def test_ohne_pycryptodome_startet_die_app_und_meldet_nur_bei_sicherung(self):
        """Saubere Panne: Fehlt pycryptodome in der Web-App, startet sie trotzdem, Tage bleiben les- und schreibbar, und nur Sicherung (Passwort, Jetzt sichern) und Synchronisierung (Passwort)
        melden klar, dass die Verschlüsselung fehlt (Status 400, kein interner Fehler). Pyodide versucht dabei das Netz; die Probe sperrt es wie kern.js."""
        from daten import sicherung
        w = self._krypto_in_pyodide({}, PANNE_PY, "pyodide/pycryptodome-")
        self.assertFalse(w["verfuegbar"])
        self.assertTrue(w["selbsttest"].endswith("0 Abweichungen, AES-256-GCM FEHLT"), w["selbsttest"])
        self.assertEqual(w["tag"], 200)
        self.assertEqual(w["monat"][0], 200)
        self.assertEqual(next(t["ho"] for t in json.loads(w["monat"][1])["tage"] if t["datum"] == "2028-02-29"), "08:00")
        for name, text in (("passwort", sicherung.OHNE_AES), ("sync", sicherung.OHNE_AES), ("sichern", sicherung.KEIN_PASSWORT)):
            with self.subTest(name):
                self.assertEqual(w[name][0], 400, w[name])
                self.assertIn(text, w[name][1])

    def test_was_app_und_start_brauchen_ist_dabei(self):
        """Stichproben: Dienst, Datum, Kodierungen der Exporte und der Zip, Start von Pyodide."""
        namen = _namen(self.seite["pyodide/python_stdlib.zip"])
        for name in ("http/server.py", "datetime.py", "encodings/cp1252.py", "encodings/cp437.py",
                     "encodings/utf_8.py", "_strptime.py", "pyodide/ffi/__init__.py", "_pyodide/_base.py", "zipfile/__init__.py"):
            self.assertIn(name, namen)


PY_PYODIDE = web_bauen.python_fuer_pyodide()
# Obergrenzen der Übertragung (gzip wie groessen()), Stand 29.11.2026 (gesamt rund 3 %, je Datei 5 bis 20 % Luft): Wächst eine Datei darüber, wird der
# erste Start messbar langsamer (doku/tempo/ladezeit-2026-11-29.json). Pyodide selbst (pyodide.asm.*) ist eine feste Fassung und zählt nur im Ganzen.
# Schlüssel = Anfang des Pfads, damit eine neue Fassung von pycryptodome den Test nicht bricht.
# 15.12.2026 angehoben (Grenzen folgen der Funktion): Auftrag 14.12. (Live-Stand, Geräte, Passwort-Regeln, Härtungen) bringt gzip rund
# 19 KB mehr App-Code, gemessen 9 402 477 Bytes gesamt; neue Grenze rund 1 % Luft.
# 17.12.2026 angehoben (Grenzen folgen der Funktion): Release 20261217.0352 (Uhr-Sync, Sofort-Sync, Stand der Geräte, Ansichten vor dem
# Erfassungsbeginn, Prognose ohne Tempo, Hell-Kontraste) bringt rund 142 KB gzip mehr, gemessen 9 544 045 Bytes gesamt; neue Grenze rund 1 % Luft.
GRENZE_GESAMT = 9_650_000
# app.zip 1 050 000 -> 1 100 000 (Entscheidung des Entwicklers 01.12.2026): gemessen 964 270 (29.11.) -> 1 063 928 gzip durch echte neue Funktionen
# (Liste der Geräte, Schutz des Speicherorts und der Anmeldung); Inhalt geprüft, nur Quellen und Bytecode der App.
# app.zip 1 100 000 -> 1 150 000 und buendel.js 250 000 -> 280 000 (eigenständige Entscheidung der Leitung im Release 06.12.2026, Vollmacht
# des Entwicklers): gemessen 1 100 327 und 263 670 gzip durch die 15 Themen des Auftrags 05.12.2026 (Brückentage, Pausen, Rückfragen,
# Screenreader, Krank eintragen u. a.); Inhalt nur Quellen/Bytecode der App bzw. eigene Oberfläche, Abstand wieder rund 5 %.
# buendel.js 280 000 -> 200 000, buendel.css 50 000 -> 26 000 (Entscheidung des Entwicklers 09.12.2026, Bündel
# ohne Kommentare): gemessen 271 366 -> 188 867 und 50 652 -> 24 008 gzip (doku/messwerte.md), Abstand rund 5 bis 8 %. Gesamt bleibt
# 9 400 000: gemessen 9 420 471 -> 9 311 328 (vorher schon über der Grenze).
# app.zip 1 150 000 -> 1 190 000 (Entscheidung des Entwicklers 10.12.2026, Zuwachs aus gewollten Funktionen): gemessen 1 152 486 (ohne desktop.py)
# -> 1 165 680 gzip nach dem Merge der Themen vom 09.12.2026 (Zu tun, Fehlerprotokoll, Regel-Vorschau, Einrichtung u. a.); Inhalt nur Quellen
# und Bytecode der App (doku/messwerte.md), Abstand rund 2 %.
# app.zip 1 190 000 -> 1 240 000 und buendel.js 200 000 -> 215 000 (Merge 10.12.2026, Zuwachs aus gewollten Funktionen, zur Bestätigung durch
# die Leitung): gemessen 1 203 421 und 204 258 gzip nach dem Merge von ze-sicherung-0912 (Sicherung ordnen, Sync-Statuszeile),
# ze-ablage-0912 (Lese-Nachweis, Heimnetz-Frage, verbundene Handys) und ze-tagblatt-0912 (Kurzform der Zeiten, Enter, Attest nachtragen);
# Inhalt nur Quellen/Bytecode der App bzw. eigene Oberfläche, Abstand rund 3 bzw. 5 %.
# buendel.css 28 500 -> 29 500 (Release 13.12.2026, Zuwachs aus gewollten Funktionen: Krank-Seite N11, Papierkorb N13, Anmeldung/Mail N14/N15, Brückentage N16, Übersicht N17, Design D1–D40): gemessen 28 613 gzip (doku/messwerte.md, Ladezeit 13.12.); Ladezeit nicht schlechter.
# buendel.css 26 000 -> 28 500 (Merge 10.12.2026, Zuwachs aus gewollten Funktionen): gemessen 24 346 -> 26 913 gzip nach dem Merge von
# ze-design-seiten-0912 (Monat, Woche, Tag, Jahr nach Skizze) und 27 124 mit der dreispaltigen Übersicht ab 1600 px (D21); eigene Oberfläche,
# Abstand rund 5 %. app.zip 1 211 219 und buendel.js 206 693 bleiben unter ihren Grenzen.
# buendel.js 215 000 -> 220 000 (Z11 14.12.2026, Zuwachs aus gewollter Funktion „Start aus dem Seitenspeicher“): gemessen 215 057 gzip in der
# Arbeitskopie ze-webstart-1412; eigene Oberfläche, Abstand rund 2 %.
# app.zip 1 240 000 -> 1 310 000 und buendel.js 220 000 -> 232 000 (eigenständige Entscheidung der Leitung im Release 15.12.2026, Vollmacht
# des Entwicklers, Grenzen folgen der Funktion): gemessen 1 246 297 und 220 017 gzip nach dem Auftrag 14.12.2026 (Live-Stand, Monat und Jahr
# live, Angemeldete Geräte, Passwort-Regeln, Anmeldesperren, Web-Start, Härtungen); Inhalt nur Quellen/Bytecode der App bzw. eigene
# Oberfläche, Abstand rund 5 %. Bis dahin lief der Test in der Merge-Kopie ohne Pyodide-Lager übersprungen.
# app.zip 1 310 000 -> 1 440 000, buendel.js 232 000 -> 246 000, buendel.css 29 500 -> 31 000 (eigenständige Entscheidung der Leitung im
# Release 17.12.2026, Grenzen folgen der Funktion): gemessen 1 371 569, 234 703 und 29 621 gzip nach dem Auftrag 16.12.2026 (Uhr-Sync,
# Sofort-Sync, Stand der Geräte, Ansichten vor dem Erfassungsbeginn, Prognose ohne Tempo, Hell-Kontraste, Fehlerseite); Inhalt geprüft:
# nur Quellen/Bytecode der App bzw. eigene Oberfläche, Abstand rund 5 %. Auch hier lief der Test in den Arbeitskopien ohne Bau übersprungen.
GRENZEN = {"pyodide/python_stdlib.zip": 3_650_000, "app.zip": 1_440_000, "buendel.js": 246_000, "buendel.css": 31_000,
           "pyodide/pycryptodome-": 380_000}
SPERRE_QUELLE = "raise RuntimeError('Quelle statt Bytecode gelesen')\n"
# Läuft in Pyodide: ersetzt jede Quelle der App durch eine, die abbricht, und startet dann den Rechenkern. Gelingt der Selbsttest, kam alles aus dem Bytecode.
AUS_BYTECODE_PY = r"""
import os, sys
for ordner, _, dateien in os.walk("/app"):
    for name in dateien:
        if name.endswith(".py"):
            with open(os.path.join(ordner, name), "w") as f:
                f.write(SPERRE)
sys.path.insert(0, "/app")
import web_start
web_start.starten("/daten")
""".replace("SPERRE", repr(SPERRE_QUELLE))


MENGE = "def f(x):\n    return x in {" + ", ".join(repr(f"wert{i}") for i in range(40)) + "}\n"   # im Bytecode eine feste Menge: Ihre Reihenfolge im Speicher hängt vom Hash ab, in der Datei darf sie es nicht


def _mini_seite(python: str = "3.14.2") -> dict:
    """Erfundene Seite mit Mini-Bibliothek (samt Datendatei), Mini-App in einem Paket und dem Verzeichnis von Pyodide (Python-Fassung python)."""
    return {"pyodide/python_stdlib.zip": _zip({**BIBLIOTHEK, "email/hinweis.txt": "x"}, ordner=("email/",)),
            "app.zip": _zip({"a.py": "import email\n", "kern/__init__.py": "X = 1\n", "kern/regeln.py": MENGE}),
            "pyodide/pyodide-lock.json": json.dumps({"info": {"python": python}, "packages": {}}).encode(), "index.html": b"<!doctype html>"}


@unittest.skipUnless(PY_PYODIDE, "Python 3.14 fehlt (Bauwerkzeug der Web-App)")
class Vorkompilieren(unittest.TestCase):
    """Seit 22.11.2026 (Startzeit): Bibliothek und App kommen als fertiger Bytecode, sonst übersetzt Python bei jedem Start alle Quellen neu."""

    @classmethod
    def setUpClass(cls):
        """Kompiliert die Mini-Seite einmal."""
        cls.alt = _mini_seite()
        cls.neu = web_bauen.vorkompilieren(cls.alt, PY_PYODIDE)

    def test_bibliothek_nur_noch_als_bytecode(self):
        """Jede Quelle der Bibliothek wird zu .pyc am selben Ort, Ordner und Datendateien bleiben."""
        alt = _namen(self.alt["pyodide/python_stdlib.zip"])
        erwartet = {n + "c" if n.endswith(".py") else n for n in alt}
        self.assertEqual(_namen(self.neu["pyodide/python_stdlib.zip"]), erwartet)

    def test_app_behaelt_quellen_mit_bytecode_daneben(self):
        """Die App behält ihre Quellen (Fehlerberichte mit Zeilen) und bekommt __pycache__ wie bei einem normalen Import."""
        self.assertEqual(_namen(self.neu["app.zip"]), {"a.py", "kern/__init__.py", "kern/regeln.py", "__pycache__/a.cpython-314.pyc",
                                                       "kern/__pycache__/__init__.cpython-314.pyc", "kern/__pycache__/regeln.cpython-314.pyc"})

    def test_bytecode_ohne_pruefung_gegen_die_quelle(self):
        """Kopf jeder .pyc: Magic von Python 3.14, Prüfart „Summe, nicht prüfen“ (PEP 552), damit weder Datei-Zeit noch Quelle zählen."""
        magic = bytes.fromhex(subprocess.run(PY_PYODIDE + ["-I", "-c", "import importlib.util,sys;sys.stdout.write(importlib.util.MAGIC_NUMBER.hex())"],
                                             capture_output=True, text=True, check=True).stdout)
        for zip_name in ("pyodide/python_stdlib.zip", "app.zip"):
            with zipfile.ZipFile(io.BytesIO(self.neu[zip_name])) as z:
                for name in [n for n in z.namelist() if n.endswith(".pyc")]:
                    kopf = z.read(name)[:8]
                    self.assertEqual((kopf[:4], int.from_bytes(kopf[4:], "little")), (magic, 0b01), name)

    def test_andere_dateien_bleiben(self):
        """Alles außer den beiden Zips bleibt Byte für Byte gleich."""
        for name in ("index.html", "pyodide/pyodide-lock.json"):
            self.assertEqual(self.neu[name], self.alt[name])

    def test_gleiche_quellen_ergeben_dieselben_dateien(self):
        """Gleiche Quellen ergeben dieselben Zips (auch mit Mengen im Bytecode), sonst lüde jedes Update die Bibliothek neu."""
        zweiter = web_bauen.vorkompilieren(_mini_seite(), PY_PYODIDE)
        for name in ("pyodide/python_stdlib.zip", "app.zip"):
            self.assertEqual(zweiter[name], self.neu[name], name)

    def test_falsche_python_fassung_bricht_ab(self):
        """Bytecode eines anderen Python liefe in Pyodide nicht: Der Bau bricht ab."""
        with self.assertRaises(SystemExit):
            web_bauen.vorkompilieren(_mini_seite(), [sys.executable])

    def test_pyodide_mit_anderer_python_fassung_bricht_ab(self):
        """Nennt Pyodide eine andere Python-Fassung als PYTHON_FUER_PYODIDE, bricht der Bau ab."""
        with self.assertRaises(SystemExit):
            web_bauen.vorkompilieren(_mini_seite("3.15.0"), PY_PYODIDE)


@unittest.skipUnless(PY_PYODIDE, "Python 3.14 fehlt (Bauwerkzeug der Web-App)")
class EchterBauVorkompiliert(EchterBau):
    """Der fertige Bau (mit Bytecode) gegen das echte Pyodide: Verschlüsselung, Panne ohne pycryptodome und Start nur aus Bytecode."""

    @classmethod
    def setUpClass(cls):
        """Sammelt die Seite wie bauen(): erst gekürzt, dann vorkompiliert."""
        super().setUpClass()
        cls.seite = web_bauen.vorkompilieren(cls.seite, PY_PYODIDE)

    # Diese Tests prüfen die Quellen der gekürzten Bibliothek, das deckt EchterBau ab; None nimmt sie aus dem Lauf, ohne als übersprungen zu zählen
    test_jedes_modul_aus_app_zip_loest_sich_in_der_gekuerzten_bibliothek_auf = None
    test_jedes_modul_aus_app_zip_laesst_sich_mit_der_gekuerzten_bibliothek_importieren = None
    test_was_app_und_start_brauchen_ist_dabei = None

    def test_download_bleibt_unter_der_grenze(self):
        """Debugging 29.11.2026 (Ladezeit): Die ganze Seite und ihre großen eigenen Dateien bleiben unter ihrer Obergrenze."""
        self.assertLess(web_bauen.groessen(self.seite)[1], GRENZE_GESAMT)
        for anfang, grenze in GRENZEN.items():
            with self.subTest(anfang):
                (inhalt,) = [i for n, i in self.seite.items() if n.startswith(anfang)]
                self.assertLess(len(gzip.compress(inhalt, 6)), grenze)

    @unittest.skipUnless(NODE, "node fehlt")
    def test_rechenkern_startet_nur_aus_bytecode(self):
        """Mit unbrauchbaren Quellen der App startet der Rechenkern trotzdem und rechnet den Prüfdatensatz ohne Abweichung: Pyodide nimmt den Bytecode."""
        import pruefdaten
        ergebnis = self._krypto_in_pyodide({}, AUS_BYTECODE_PY + "import json\njson.dumps(web_start.selbsttest())\n")
        self.assertEqual(ergebnis, f"{pruefdaten.anzahl()} Rechenwerte, 0 Abweichungen, AES-256-GCM in Ordnung")

    @unittest.skipUnless(NODE, "node fehlt")
    def test_sqlite_im_kern_kommt_aus_dem_eigenen_bau(self):
        """Pyodide 314.0.8 bringt SQLite 3.39.0 von 2022 mit. Der Kern der Seite kommt aus dem eigenen Bau (werkzeuge/bauen/pyodide_sqlite_bauen.sh)
        und rechnet mit der SQLite-Fassung aus web_bauen.SQLITE."""
        self.assertEqual(self._krypto_in_pyodide({}, SQLITE_PY), web_bauen.SQLITE)


if __name__ == "__main__":
    unittest.main()


class OhneDauerSkip(unittest.TestCase):
    """Abschlussprüfung 01.12.2026: EchterBauVorkompiliert erbt die Quellen-Tests von EchterBau nicht (vorher drei Tests mit unittest.skip,
    die in jedem Lauf als übersprungen zählten und die Grenze im Release-Gate belegten)."""

    def test_vorkompiliert_ohne_die_quellen_tests(self):
        namen = unittest.TestLoader().getTestCaseNames(EchterBauVorkompiliert)
        for name in ("test_jedes_modul_aus_app_zip_loest_sich_in_der_gekuerzten_bibliothek_auf",
                     "test_jedes_modul_aus_app_zip_laesst_sich_mit_der_gekuerzten_bibliothek_importieren", "test_was_app_und_start_brauchen_ist_dabei"):
            with self.subTest(name):
                self.assertNotIn(name, namen)


class UnbekannteSchalter(unittest.TestCase):
    """Befund Runde 6 (01.12.2026): `web_bauen.py --help` galt als Zielordner, startete die volle Suite und die Design-Prüfung und hätte nach
    ./--help gebaut. Unbekannte Schalter brechen jetzt vor allem anderen ab; --help und -h zeigen die Aufrufzeile."""

    def starten(self, *argumente) -> tuple:
        """main mit ersetztem Bau, Lager und Prüfungen. -> (SystemExit-Code oder None, Ausgabe, [Bau, Lager, Tests, Design])"""
        import contextlib
        import tests_laufen
        code, design = None, mock.MagicMock()              # auch in der Weitergabe-Kopie ohne pruef_design.py: nie ein echter Design-Lauf
        with mock.patch.object(web_bauen, "bauen") as bau, mock.patch.object(web_bauen, "lager_vorbereiten") as lager, \
                mock.patch.object(tests_laufen, "vor_dem_bau") as tests, mock.patch.dict(sys.modules, {"pruef_design": design}), \
                contextlib.redirect_stdout(io.StringIO()) as aus:
            try:
                web_bauen.main(list(argumente))
            except SystemExit as ende:
                code = ende.code
        return code, aus.getvalue(), [bau, lager, tests, design.vor_dem_bau]

    def test_unbekannter_schalter_vor_allem_anderen_abgelehnt(self):
        for argumente in (("--hilfe",), ("--pruefbau", "-x", "wegwerf"), ("--lager", "--neu")):
            with self.subTest(argumente):
                code, _, attrappen = self.starten(*argumente)
                self.assertIn("Unbekannter Schalter", str(code))
                self.assertIn(web_bauen.AUFRUF, str(code))
                for attrappe in attrappen:
                    attrappe.assert_not_called()

    def test_hilfe_zeigt_die_aufrufzeile(self):
        for schalter in ("--help", "-h"):
            with self.subTest(schalter):
                code, aus, attrappen = self.starten(schalter)
                self.assertIsNone(code)
                self.assertIn(web_bauen.AUFRUF, aus)
                for attrappe in attrappen:
                    attrappe.assert_not_called()
