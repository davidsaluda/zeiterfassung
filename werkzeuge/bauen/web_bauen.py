# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Baut die eigenständige Web-App (ohne Server) als Ordner mit festen Dateien, zum Beispiel für GitHub Pages. Anleitung: mobil/web/README.md.

    python werkzeuge/bauen/web_bauen.py [Zielordner]          # Vorgabe: dist/web

Inhalt: die Oberfläche (app/web; Skripte und Stile als je ein Bündel, app/buendel.py), der unveränderte Python-Code (app/*.py, als app.zip), die Anbindung (mobil/web) und Pyodide
(Python als WebAssembly); dessen Standardbibliothek nur mit den Modulen, die app.zip braucht (bibliothek_kuerzen). Bibliothek und App kommen als fertiger Bytecode (vorkompilieren, braucht Python 3.14 beim Bau). Pyodide ist ein Bauwerkzeug wie PyInstaller und Chaquopy: Es wird einmal geladen (nur von den Adressen unten),
gegen die festen SHA-256-Summen geprüft und in build/pyodide abgelegt. Der Kern selbst (ohne Lock-Datei) kommt aus einem eigenen Bau mit neuerer SQLite (EIGENER_KERN). Die fertige Seite lädt zur Laufzeit nur von ihrer eigenen Adresse."""
import ast
import encodings
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import warnings
import zipfile

QUELLE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [os.path.join(QUELLE, "app"), QUELLE]                  # app-Module und Stammordner (Paket werkzeuge, Starter)
from urheber import VERSION  # noqa: E402
import buendel  # noqa: E402
from buendel import SKRIPT, STIL  # noqa: E402

PYODIDE = "314.0.8"                                        # Python 3.14, ohne OpenSSL: AES-GCM und PBKDF2 rechnet dort pycryptodome (aes.py; seit 22.11.2026, vorher 0.29.5 mit OpenSSL 1.1.1w)
KERN = (f"https://github.com/pyodide/pyodide/releases/download/{PYODIDE}/pyodide-core-{PYODIDE}.tar.bz2",
        "ff3e5f9d9bc8e98ff30b99515535fc24d375994f47a978c61975d653e162ca37")
SQLITE = "3.55.0"                                          # SQLite im eigenen Kern-Bau (EIGENER_KERN); das offizielle Pyodide 314.0.8 hat 3.39.0 von 2022
# Eigener Bau des Kerns aus den offiziellen Quellen von Pyodide 314.0.8, nur mit neuerer SQLite (werkzeuge/bauen/pyodide_sqlite_bauen.sh und pyodide_sqlite.patch).
# Nicht im Netz: Das Archiv liegt unter build/ oder dort, wohin die Umgebungsvariable EIGENER_KERN_ORT zeigt. Name, SHA-256:
EIGENER_KERN = (f"pyodide-core-{PYODIDE}-sqlite-{SQLITE}.tar.bz2", "72887c9fb76fa6d052b4204b21f7d75d27994d44a20d9c9b37b26a2ff3061ffc")
EIGENER_KERN_ORT = "PYODIDE_EIGENER_KERN"
EIGENE_DATEIEN = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip")   # aus EIGENER_KERN; die Lock-Datei bleibt die offizielle (Pakete)
# Kern-Dateien aus den Archiven EIGENER_KERN und KERN -> SHA-256: bei jedem Bau gegen das Lager geprüft, nicht nur beim Auspacken
KERN_SUMMEN = {"pyodide.mjs": "9fdbe4a27cd079a9a752d510862dbdcb47b8bb9f6811b07754c1b717f8601cd8",
               "pyodide.asm.mjs": "663999743986be41965bef3480725dba513d8e5c08571f7b96d0b41bf5bffbc0",
               "pyodide.asm.wasm": "bd8d316e0da58709fc2bd9c922a9e16517483a53f458bb397633c247a38834d9",
               "python_stdlib.zip": "f16088098235ec65ee8809b6002618f0698559829b3e443332d01bfd31e9af93",
               "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010"}
KERN_DATEIEN = tuple(KERN_SUMMEN)
# Die offiziellen Kern-Dateien aus KERN (im Lager bis 30.11.2026): Solche Dateien tauscht pyodide_holen gegen den eigenen Kern, statt abzubrechen
OFFIZIELLER_KERN = {"pyodide.mjs": "1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70",
                    "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",
                    "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329",
                    "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28"}
# Kern-Dateien des vorigen eigenen Baus (SQLite 3.54.1): Auch sie tauscht pyodide_holen, damit ein Lager von vor dem Anheben den Bau nicht abbricht
FRUEHERER_EIGENER_KERN = {"pyodide.mjs": "b2c081a9b7c8c5844ca78cae4aee1c39c6e8ff643aa0ce03ac2a88a99a6d5c60",
                          "pyodide.asm.mjs": "01092c42fa153502a095ba49d9571da6aadeeafd1c6838b72b6c86dcd4da6979",
                          "pyodide.asm.wasm": "efcb063d57a654e3a34f1e34a433a792981ffc36ed463820cd19483d6341fb5a",
                          "python_stdlib.zip": "df6df9ec9536a78a863e0b387275f89fb60bd6e0050ce97c2abfaa2d70c76229"}
PYTHON_FUER_PYODIDE = "3.14"                               # die Python-Fassung von Pyodide 314; ihr Bytecode passt nur zu genau dieser Fassung
BIBLIOTHEK = "pyodide/python_stdlib.zip"
# Pfade, unter denen Pyodide die Module findet (Fehlerberichte nennen sie): die Bibliothek als Zip, die App so, wie kern.js app.zip auspackt (APP)
BIBLIOTHEK_ORT = "/lib/python" + PYTHON_FUER_PYODIDE.replace(".", "") + ".zip/"
APP_ORT = "/app/"
FASSUNG_FALSCH = 3                                         # Rückgabe des Kompilier-Skripts, wenn es unter einer anderen Python-Fassung läuft
# Läuft unter Python 3.14 (Unterprozess): liest eine Zip von stdin, schreibt sie mit Bytecode nach stdout. Bibliothek: .pyc statt .py; App: .py bleibt,
# __pycache__ daneben wie bei einem normalen Import. Bytecode „Summe, nicht prüfen“ (PEP 552): ohne Datei-Zeit, Pyodide liest weder Zeit noch Quelle nach.
KOMPILIEREN = r"""
import importlib._bootstrap_external as be, importlib.util, io, sys, zipfile
art, ort, fassung = sys.argv[1:4]
if "%d.%d" % sys.version_info[:2] != fassung:
    sys.exit(FASSUNG_FALSCH)
quelle, ziel = zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())), io.BytesIO()
with zipfile.ZipFile(ziel, "w") as neu:
    for info in quelle.infolist():
        daten = quelle.read(info)
        if not info.filename.endswith(".py") or art == "app":
            neu.writestr(info, daten)
        if not info.filename.endswith(".py"):
            continue
        ordner, _, datei = info.filename.rpartition("/")
        name = info.filename + "c" if art == "bibliothek" else (ordner + "/" if ordner else "") + "__pycache__/" + datei[:-3] + "." + sys.implementation.cache_tag + ".pyc"
        code = compile(daten, ort + info.filename, "exec", dont_inherit=True)
        info_neu = zipfile.ZipInfo(name, info.date_time)
        info_neu.compress_type = zipfile.ZIP_DEFLATED
        neu.writestr(info_neu, be._code_to_hash_pyc(code, importlib.util.source_hash(daten), checked=False), compresslevel=9)
sys.stdout.buffer.write(ziel.getvalue())
""".replace("FASSUNG_FALSCH", str(FASSUNG_FALSCH))
PAKET_ADRESSE = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/"
PAKETE = {"pycryptodome": "67b86abb0de02dceebf422d10fc6e0e3754aea08626d1957e6fe69b75cbf644d"}  # Name in pyodide-lock.json -> SHA-256 der Datei; sqlite3 und hashlib sind seit 314 im Kern
# Aus pycryptodome braucht die App nur AES-GCM und PBKDF2 (daten/aes.py). Weg fallen Schlüsselpaare (rund 0,7 MB, fünf WebAssembly-Bibliotheken, die Pyodide
# bei jedem Start lädt), Signaturen, Selbsttests, Langzahlen und Schlüsseldateien; sie bauen aufeinander auf, AES, Hash, KDF und Util nutzen sie nicht.
PAKET_WEGLASSEN = ("Crypto/PublicKey/", "Crypto/Signature/", "Crypto/SelfTest/", "Crypto/Math/", "Crypto/IO/")
PAKET_WEG_ENDUNGEN = (".pyi", "py.typed")                  # nur Typ-Hinweise für Editoren
ANBINDUNG = ("start.js", "kern.js", "start.css")           # aus mobil/web, unverändert
SKRIPT_ZEILE = re.compile(SKRIPT.pattern + r"\r?\n?")                    # ein Skript-Eintrag samt Zeilenende, zum Entfernen
NICHT_AUS_WEB = ("sw.js",)                                 # das Dienst-Skript der Server-Fassung; die Web-App bekommt ihr eigenes
CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self' https://api.github.com; worker-src 'self'; "
       "object-src 'none'; base-uri 'self'; form-action 'self';")              # Strichpunkt am Ende: Schutzprogramme (Virenschutz mit Web-Schutz) hängen eigene Angaben an, ohne ihn entsteht eine kaputte Richtlinie
try:                                                       # dieselbe Liste wie für die Weitergabe-Kopie; dort fehlt die Datei, und es gibt nichts zu prüfen
    from werkzeuge.bauen.weitergabe_bauen import VERBOTEN
except ImportError:
    if os.path.isfile(os.path.join(QUELLE, "werkzeuge", "bauen", "weitergabe_bauen.py")):
        raise                                              # Quellprojekt: ohne die Liste prüfte der Bau keine Heimnetz-Angaben
    VERBOTEN = re.compile(r"(?!)")
PRUEFEN_ENDUNGEN = (".js", ".mjs", ".html", ".css", ".webmanifest", ".svg", ".json", ".py")
ZIP_ZEIT = (2026, 1, 1, 0, 0, 0)                           # feste Zeit: gleiche Quellen ergeben dieselbe app.zip (und damit dieselbe Prüfsumme)
# Module, die der Interpreter aus C heraus nach Namen lädt; kein Python-Quelltext nennt sie, also findet die Hülle sie sonst nicht.
HUELLE_START = ("site", "encodings", "encodings.aliases", "encodings.utf_8", "zipimport", "copyreg", "traceback", "warnings", "_strptime",
                "functools", "importlib", "sysconfig", "_sysconfigdata__emscripten_wasm32-emscripten",
                "ctypes._layout")                          # seit Python 3.14: _ctypes lädt es für jede Structure (aes.py, pycryptodome)
HUELLE_PYODIDE = ("pyodide", "_pyodide")                   # Pyodides eigene Python-Teile: das JavaScript von Pyodide ruft sie nach Namen auf
DYNAMISCH = ("import_module", "__import__")                # Aufrufe, die ein Modul erst zur Laufzeit nach Namen laden
AUSFUEHREN = ("exec", "eval", "compile")                   # führen Quelltext aus Texten aus; deren Importe sieht die Hülle nicht
# shortcut: getattr(importlib, "import_module"), "from importlib import import_module as x" und pickle.loads erkennt die Wache nicht;
# die App nutzt keinen dieser Wege. Bei Bedarf die Wache in _versteckter_import erweitern.
KODIERUNG = re.compile(r"[\w.\- ]{1,40}", re.ASCII)         # Form eines Kodierungsnamens ("UTF-8", "iso-8859-1"); andere Texte nennen keine


def lesen(pfad: str) -> bytes:
    """Inhalt einer Datei als Bytes; schließt sie gleich wieder (der Bau liest über hundert Dateien). Die eine Lesefunktion der Bau- und Prüfwerkzeuge
    (fertige_apps, bildpakete); die App selbst hat ihre eigene (server._datei_lesen), weil sie ohne die Werkzeuge läuft."""
    with open(pfad, "rb") as f:
        return f.read()


def summe(pfad: str) -> str:
    """SHA-256 einer Datei als Hex-Text. Die eine Summenfunktion der Bauwerkzeuge (release, fertige_apps, weitergabe_bauen)."""
    return hashlib.sha256(lesen(pfad)).hexdigest()


def _summe(daten: bytes) -> str:
    """SHA-256 der Bytes als Hex-Text."""
    return hashlib.sha256(daten).hexdigest()


def _laden(adresse: str, summe: str) -> bytes:
    """Lädt adresse herunter und prüft die SHA-256 gegen summe; bei Abweichung Abbruch (nichts Ungeprüftes ins Paket)."""
    print("lade", adresse)
    with urllib.request.urlopen(adresse, timeout=120) as antwort:
        daten = antwort.read()
    if _summe(daten) != summe:
        raise SystemExit(f"Prüfsumme stimmt nicht: {adresse}")
    return daten


TEXT_ENDUNGEN = (".html", ".js", ".mjs", ".css", ".json", ".svg", ".webmanifest", ".txt", ".md")


def lager_vollstaendig(lager: str) -> bool:
    """Liegt alles im Lager, sodass pyodide_holen nichts aus dem Netz lädt?"""
    try:
        with open(os.path.join(lager, "pyodide-lock.json"), encoding="utf-8") as f:
            pakete = json.load(f)["packages"]
    except (OSError, ValueError, KeyError):
        return False
    namen = list(KERN_DATEIEN) + [pakete[n]["file_name"] for n in PAKETE if n in pakete]
    return len(namen) == len(KERN_DATEIEN) + len(PAKETE) and all(os.path.isfile(os.path.join(lager, n)) for n in namen)


def _eigener_kern() -> bytes:
    """-> Inhalt des Archivs aus dem eigenen Kern-Bau (EIGENER_KERN), von build/ oder aus der Umgebungsvariable EIGENER_KERN_ORT.
    Fehler: SystemExit, wenn es fehlt (mit dem Weg zum Bau) oder seine Summe nicht stimmt."""
    pfad = os.environ.get(EIGENER_KERN_ORT) or os.path.join(QUELLE, "build", EIGENER_KERN[0])
    if not os.path.isfile(pfad):
        raise SystemExit(f"Eigener Pyodide-Kern fehlt: {pfad}. Bauen mit werkzeuge/bauen/pyodide_sqlite_bauen.sh (in WSL), dann nach build/ legen "
                         f"oder den Pfad in {EIGENER_KERN_ORT} angeben.")
    daten = lesen(pfad)
    if _summe(daten) != EIGENER_KERN[1]:
        raise SystemExit(f"Prüfsumme stimmt nicht: {pfad}")
    return daten


def _auspacken(archiv: bytes, ordner: str, namen, lager: str) -> None:
    """Legt die Dateien namen aus dem Archiv (tar.bz2, darin unter ordner) im Lager ab."""
    with tarfile.open(fileobj=io.BytesIO(archiv), mode="r:bz2") as a:
        for name in namen:
            with open(os.path.join(lager, name), "wb") as f:
                f.write(a.extractfile(ordner + name).read())


def pyodide_holen(lager: str) -> dict:
    """-> {Dateiname: Inhalt} aller Pyodide-Dateien der Seite. Holt nur, was im Lager fehlt (Kern aus EIGENER_KERN, Lock-Datei und Pakete aus dem Netz); Kern- und Paketdateien werden bei jedem Bau gegen ihre Summe
    geprüft (KERN_SUMMEN, PAKETE). Fehler: SystemExit, wenn eine Summe nicht stimmt."""
    os.makedirs(lager, exist_ok=True)
    fehlt = {n for n in KERN_DATEIEN if not os.path.isfile(os.path.join(lager, n)) or _summe(lesen(os.path.join(lager, n))) in (OFFIZIELLER_KERN.get(n), FRUEHERER_EIGENER_KERN.get(n))}
    if fehlt & set(EIGENE_DATEIEN):
        _auspacken(_eigener_kern(), "", EIGENE_DATEIEN, lager)
    if fehlt - set(EIGENE_DATEIEN):
        _auspacken(_laden(*KERN), "pyodide/", [n for n in KERN_DATEIEN if n not in EIGENE_DATEIEN], lager)
    dateien = {name: lesen(os.path.join(lager, name)) for name in KERN_DATEIEN}
    for name, summe in KERN_SUMMEN.items():
        if _summe(dateien[name]) != summe:
            raise SystemExit(f"Prüfsumme stimmt nicht: {name} im Pyodide-Lager (Lager löschen, dann holt python werkzeuge/bauen/web_bauen.py "
                             f"den Kern neu aus {EIGENER_KERN[0]} und den Rest aus dem Netz)")
    verzeichnis = json.loads(dateien["pyodide-lock.json"])
    pakete = {}
    for name, summe in PAKETE.items():
        eintrag = verzeichnis["packages"][name]
        pfad = os.path.join(lager, eintrag["file_name"])
        if not os.path.isfile(pfad):
            with open(pfad, "wb") as f:
                f.write(_laden(PAKET_ADRESSE + eintrag["file_name"], summe))
        dateien[eintrag["file_name"]] = lesen(pfad)
        if _summe(dateien[eintrag["file_name"]]) != summe or eintrag["sha256"] != summe:
            raise SystemExit(f"Prüfsumme stimmt nicht: {eintrag['file_name']}")
        dateien[eintrag["file_name"]] = paket_kuerzen(dateien[eintrag["file_name"]])
        pakete[name] = {**eintrag, "sha256": _summe(dateien[eintrag["file_name"]])}   # Pyodide prüft das Paket gegen diese Summe
    # Das Verzeichnis nennt über 300 Pakete; die Seite braucht nur die aus PAKETE.
    dateien["pyodide-lock.json"] = json.dumps({"info": verzeichnis["info"], "packages": pakete}, sort_keys=True).encode()
    return dateien


def paket_kuerzen(rad: bytes) -> bytes:
    """-> das Rad (Zip) ohne die Einträge aus PAKET_WEGLASSEN und PAKET_WEG_ENDUNGEN; alle anderen bleiben mit Inhalt, Zeit und Reihenfolge gleich."""
    ziel = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(rad)) as alt, zipfile.ZipFile(ziel, "w") as neu:
        for info in alt.infolist():
            if not info.filename.startswith(PAKET_WEGLASSEN) and not info.filename.endswith(PAKET_WEG_ENDUNGEN):
                neu.writestr(info, alt.read(info))
    return ziel.getvalue()


# Nur die Windows-Fassung startet über desktop.py; die Web-App erreicht ihn nie (routen_oberflaeche lädt ihn erst bei plattform() "desktop"), er kostet rund 44 KB in app.zip.
NICHT_IN_DER_WEB_APP = ("desktop.py",)


def python_quellen(app: str) -> list:
    """Alle .py unter app/ (auch in den Paket-Ordnern kern, daten, ausgabe, routen), sortiert; ohne __pycache__, ohne die Oberfläche und ohne NICHT_IN_DER_WEB_APP."""
    quellen = []
    for ordner, unter, dateien in os.walk(app):
        unter[:] = [u for u in unter if u not in ("__pycache__", "web")]
        quellen += [os.path.join(ordner, n) for n in dateien if n.endswith(".py")]
    return sorted(q for q in quellen if os.path.relpath(q, app).replace(os.sep, "/") not in NICHT_IN_DER_WEB_APP)


def app_zip() -> bytes:
    """Der Python-Code der App, unverändert, dazu der Start für den Browser."""
    ziel = io.BytesIO()
    quellen = [(os.path.relpath(p, os.path.join(QUELLE, "app")).replace(os.sep, "/"), p) for p in python_quellen(os.path.join(QUELLE, "app"))]
    quellen.append(("web_start.py", os.path.join(QUELLE, "mobil", "web", "web_start.py")))
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, pfad in quellen:
            info = zipfile.ZipInfo(name, ZIP_ZEIT)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, lesen(pfad))
    return ziel.getvalue()


def _module(daten: bytes) -> dict:
    """-> {Modulname: (Zip, Dateiname)} aller .py einer Zip im Speicher; ein Paket heißt wie sein Ordner."""
    z = zipfile.ZipFile(io.BytesIO(daten))
    module = {}
    for name in z.namelist():
        if name.endswith(".py"):
            modul = name[:-3].replace("/", ".")
            module[modul.removesuffix(".__init__")] = (z, name)
    return module


def _baum(z: zipfile.ZipFile, name: str) -> ast.AST:
    """Liest eine Quelldatei aus der Zip als Syntaxbaum. Bricht mit dem Dateinamen ab, statt ihre Importe still zu übergehen."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")                 # Pyodides Quellen sind älter als dieses Python; Hinweise dazu sind hier ohne Belang
            return ast.parse(z.read(name), name)
    except SyntaxError:
        raise SystemExit(f"{name}: nicht lesbar, die Import-Hülle lässt sich nicht rechnen") from None


def _dynamischer_name(knoten: ast.Call, datei: str, streng: bool) -> set:
    """Der Modulname eines Aufrufs import_module("x") oder __import__("x"). In der App (streng) bricht ein Name, der erst zur Laufzeit feststeht, den Bau ab:
    Sonst fehlte das Modul womöglich erst im Browser. In der Bibliothek lädt so nur der Interpreter (HUELLE_START) oder etwas, das die App nicht nutzt."""
    funktion = knoten.func
    if (funktion.attr if isinstance(funktion, ast.Attribute) else getattr(funktion, "id", "")) not in DYNAMISCH:
        return set()
    erster = knoten.args[0] if knoten.args else None
    if isinstance(erster, ast.Constant) and isinstance(erster.value, str) and not erster.value.startswith("."):
        return {erster.value}
    if streng:
        raise SystemExit(f"{datei}: Import ohne festen Modulnamen, die Import-Hülle lässt sich nicht rechnen")
    return set()


def _versteckter_import(baum: ast.AST, datei: str) -> None:
    """Bricht ab, wenn die App Quelltext aus Texten ausführt (exec, eval, compile, auch als Alias) oder __import__ bzw. import_module weiterreicht, statt sie
    aufzurufen (etwa als Alias): Was so geladen wird, kennt die Hülle nicht, und das Modul fehlte erst im Browser."""
    aufgerufen = {id(k.func) for k in ast.walk(baum) if isinstance(k, ast.Call)}
    for knoten in ast.walk(baum):
        name = knoten.attr if isinstance(knoten, ast.Attribute) else getattr(knoten, "id", "")
        ausfuehren = isinstance(knoten, ast.Name) and name in AUSFUEHREN          # aufgerufen oder weitergereicht; re.compile ist ein Attribut
        if ausfuehren or (name in DYNAMISCH and id(knoten) not in aufgerufen):
            raise SystemExit(f"{datei}: versteckter Import ({name}), die Import-Hülle lässt sich nicht rechnen")


def _importe(modul: str, z: zipfile.ZipFile, datei: str, streng: bool) -> tuple:
    """-> (genannte Module samt übergeordneter Pakete, Texte im Quelltext) eines Moduls, auch Importe in Funktionen und über import_module.
    streng (Module der App): bricht auch bei versteckten Importen ab (siehe _versteckter_import)."""
    paket = modul if datei.endswith("__init__.py") else modul.rpartition(".")[0]
    namen, texte = set(), set()
    baum = _baum(z, datei)
    if streng:
        _versteckter_import(baum, datei)
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            namen |= {a.name for a in knoten.names}
        elif isinstance(knoten, ast.ImportFrom):
            basis = knoten.module or ""
            if knoten.level:
                teile = paket.split(".")[:len(paket.split(".")) - knoten.level + 1]
                basis = ".".join(teile + ([knoten.module] if knoten.module else []))
            namen |= {basis} | {f"{basis}.{a.name}" for a in knoten.names}
        elif isinstance(knoten, ast.Call):
            namen |= _dynamischer_name(knoten, datei, streng)
        elif isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
            texte.add(knoten.value)
    return {".".join(n.split(".")[:i]) for n in namen for i in range(1, n.count(".") + 2)}, texte


def _aliase(module: dict) -> dict:
    """-> {Name: Modulname} der Kodierungen aus encodings/aliases.py der Bibliothek (leer, wenn sie fehlt).
    Bricht ab, wenn die Datei die Liste nicht als schlichte Zuweisung „aliases = {…}“ enthält."""
    if "encodings.aliases" not in module:
        return {}
    z, datei = module["encodings.aliases"]
    liste = next((k.value for k in _baum(z, datei).body if isinstance(k, ast.Assign) and getattr(k.targets[0], "id", "") == "aliases"), None)
    if liste is None:
        raise SystemExit(f"{datei}: Liste der Kodierungen nicht gefunden, die Import-Hülle lässt sich nicht rechnen")
    return ast.literal_eval(liste)


def _kodierungen(texte: set, aliase: dict) -> set:
    """-> Module unter encodings, die ein Text als Kodierung nennt ("UTF-8", "cp1252" …): codecs lädt sie erst zur Laufzeit nach Namen.
    Die Namen werden wie dort umgesetzt (klein, normalisiert, über die Aliase der Bibliothek)."""
    namen = (encodings.normalize_encoding(text.lower()) for text in filter(KODIERUNG.fullmatch, texte))
    return {"encodings." + aliase.get(name, name) for name in namen}


def huelle(app: bytes, bibliothek: bytes, pakete: tuple = ()) -> set:
    """-> Namen der Module aus der Bibliothek (python_stdlib.zip), die der Start von Pyodide und jedes Modul aus app.zip brauchen, auch über späte Importe.
    pakete: die geladenen Pyodide-Pakete (Wheels); ihre Python-Teile importieren selbst aus der Bibliothek. Bricht ab bei unlesbarem Quelltext
    und bei einem Import der App ohne festen Modulnamen."""
    eigene = _module(bibliothek)
    app_module = _module(app)
    alle = {**eigene, **{m: q for p in pakete for m, q in _module(p).items()}, **app_module}
    offen = list(app_module) + [m for m in eigene if m.split(".")[0] in HUELLE_PYODIDE] + [m for m in HUELLE_START if m in alle]
    aliase, gesehen = _aliase(alle), set()
    while offen:
        modul = offen.pop()
        if modul in gesehen:
            continue
        gesehen.add(modul)
        z, datei = alle[modul]
        namen, texte = _importe(modul, z, datei, streng=modul in app_module)
        if modul.split(".")[0] != "encodings":             # die Aliasliste nennt alle Kodierungen; sie zählt nur als Wörterbuch
            namen |= _kodierungen(texte, aliase)
        offen += [n for n in namen if n in alle and n not in gesehen]
    return gesehen & set(eigene)


def bibliothek_kuerzen(bibliothek: bytes, app: bytes, pakete: tuple = ()) -> bytes:
    """-> python_stdlib.zip nur mit der Hülle (siehe huelle) und den Ordnern und Dateien der behaltenen Pakete. Jeder Eintrag bleibt unverändert
    (Zeit, Packart, Inhalt), damit gleiche Quellen dieselbe Datei und dieselbe Prüfsumme im Dienst-Skript ergeben. Leere Ordner fallen weg:
    zipimport hielte sie sonst für ein Paket ohne Inhalt, und ein fehlendes Modul fiele erst später auf."""
    noetig = huelle(app, bibliothek, pakete)
    behalten = {datei for modul, (_, datei) in _module(bibliothek).items() if modul in noetig}
    ordner = {datei[:i + 1] for datei in behalten for i, zeichen in enumerate(datei) if zeichen == "/"}
    ziel = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(bibliothek)) as quelle, zipfile.ZipFile(ziel, "w") as neu:
        for info in quelle.infolist():
            name = info.filename
            im_ordner = (name if name.endswith("/") else name.rpartition("/")[0] + "/") in ordner
            if name in behalten or (not name.endswith(".py") and im_ordner):
                neu.writestr(info, quelle.read(info))
    return ziel.getvalue()


def luecken(app: bytes, voll: bytes, kurz: bytes, pakete: tuple = ()) -> set:
    """-> Module, die app.zip oder der Start mit der vollen Bibliothek erreichen, die in der gekürzten aber fehlen (leer: nichts fehlt).
    Was auch die volle Bibliothek nicht hat (Pakete, eingebaute C-Module, desktop.py mit pywebview), ist keine Lücke der Kürzung."""
    return huelle(app, voll, pakete) - set(_module(kurz))


def startseite(html: str) -> str:
    """Die Seite der App für den Betrieb ohne Server: Statt der Skripte aus index.html lädt nur start.js; es lädt danach das Bündel der Oberfläche
    (buendel.js, Name in data-skripte am body; buendel.css bleibt Stil-Datei der Seite, buendel_einsetzen läuft vorher). Versions-Kennung an jeder Stil-Datei wie beim Server, start.css zuletzt,
    Schutzregeln als meta-Angabe. Bricht ab, wenn index.html kein Skript, keine Stil-Datei, ein Skript oder eine Stil-Datei in anderer Form
    oder einen Anker nicht genau einmal enthält: Ein Skript in anderer Form liefe sonst still außerhalb des Laders."""
    namen = SKRIPT.findall(html)
    if not namen or not STIL.search(html):
        raise SystemExit("index.html: keine Skripte oder keine Stil-Datei gefunden")
    if html.count("<script") != len(namen) + html.count(buendel.VORAB) or html.count('rel="stylesheet"') != len(STIL.findall(html)):
        raise SystemExit('index.html: Skript oder Stil-Datei in unbekannter Form (nur <script src="x.js"></script> '
                         'und <link rel="stylesheet" href="x.css">, Namen nur aus A-Z, a-z, 0-9, _ . / -)')
    html = STIL.sub(lambda treffer: f'<link rel="stylesheet" href="{treffer[1]}?v={VERSION}">', SKRIPT_ZEILE.sub("", html))
    teile = (("<body>", f'<body data-skripte="{" ".join(namen)}">'),
             ("</body>", f'<script src="start.js?v={VERSION}"></script>\n</body>'),
             ("</head>", f'<link rel="stylesheet" href="start.css?v={VERSION}">\n</head>'),
             ('<meta charset="utf-8">', f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{CSP}">\n<meta name="referrer" content="no-referrer">'))
    for alt, neu in teile:
        if html.count(alt) != 1:
            raise SystemExit(f"index.html: „{alt}“ nicht genau einmal gefunden")
        html = html.replace(alt, neu)
    return html


def oberflaeche_sammeln(web: str) -> dict:
    """-> {Pfad in der Seite: Inhalt} aller Dateien der Oberfläche samt Unterordnern (Pfad mit „/“), ohne NICHT_AUS_WEB.
    Bricht ab, wenn ein Pfad einer Datei der Anbindung gehört: Sie läge sonst still an ihrer Stelle."""
    seite = {}
    for ordner, unterordner, dateien in os.walk(web):
        unterordner.sort()
        for datei in sorted(dateien):
            pfad = os.path.join(ordner, datei)
            name = os.path.relpath(pfad, web).replace(os.sep, "/")
            if name in ANBINDUNG + buendel.NAMEN:
                raise SystemExit(f"app/web/{name}: Der Name gehört der Anbindung aus mobil/web oder einem Bündel.")
            if name not in NICHT_AUS_WEB:
                with open(pfad, "rb") as f:
                    seite[name] = f.read()
    return seite


def oberflaeche_pruefen(seite: dict) -> None:
    """Bricht ab, wenn index.html ein Skript oder eine Stil-Datei nennt, die nicht in der Oberfläche liegt (auch „../“ und fremde Adressen):
    Offline fehlte sie sonst, und unter /mobil/ käme über „../“ eine Datei des Servers."""
    html = seite["index.html"].decode("utf-8")
    fehlt = [n for n in SKRIPT.findall(html) + STIL.findall(html) if n not in seite]
    if fehlt:
        raise SystemExit(f"index.html nennt Dateien, die app/web nicht hat: {fehlt}")


def buendel_einsetzen(seite: dict) -> dict:
    """-> seite mit den Bündeln (buendel.py) statt der Skripte und Stile aus index.html; index.html nennt danach nur die Bündel.
    Andere Dateien bleiben. So lädt die Seite die Oberfläche mit zwei Anfragen, und das Dienst-Skript hält zwei Dateien statt fünfzig bereit."""
    html = seite["index.html"].decode("utf-8")
    neu = {**seite, "index.html": buendel.mit_buendel(html).encode("utf-8")}
    for name, dateien in buendel.bestandteile(html).items():
        neu[name] = buendel.buendel(name, dateien, seite.__getitem__)
        for datei in dateien:
            del neu[datei]
    return neu


def dateien_sammeln(lager: str) -> dict:
    """-> {Pfad in der Seite: Inhalt}, noch ohne das Dienst-Skript."""
    seite = oberflaeche_sammeln(os.path.join(QUELLE, "app", "web"))
    oberflaeche_pruefen(seite)
    seite = buendel_einsetzen(seite)
    seite["index.html"] = startseite(seite["index.html"].decode("utf-8")).encode("utf-8")
    for name in ANBINDUNG:
        seite[name] = lesen(os.path.join(QUELLE, "mobil", "web", name))
    seite["app.zip"] = app_zip()
    # Zeilenenden immer LF: Git speichert Textdateien mit LF (autocrlf), GitHub Pages liefert sie so aus.
    # Mit CRLF aus dem Arbeitsordner gerechnet, passte dort keine Summe im Dienst-Skript, und die App ließe sich nie einrichten.
    for name in seite:
        if name.endswith(TEXT_ENDUNGEN):
            seite[name] = seite[name].replace(b"\r\n", b"\n")
    for name, inhalt in pyodide_holen(lager).items():
        seite["pyodide/" + name] = inhalt
    pakete = tuple(inhalt for name, inhalt in sorted(seite.items()) if name.endswith(".whl"))
    seite["pyodide/python_stdlib.zip"] = bibliothek_kuerzen(seite["pyodide/python_stdlib.zip"], seite["app.zip"], pakete)
    return seite


def python_fuer_pyodide():
    """-> Aufruf eines Python in der Fassung PYTHON_FUER_PYODIDE (Windows: py -3.14, sonst python3.14), None, wenn keins da ist."""
    for aufruf in (["py", "-" + PYTHON_FUER_PYODIDE], ["python" + PYTHON_FUER_PYODIDE]):
        if not shutil.which(aufruf[0]):
            continue
        lauf = subprocess.run(aufruf + ["-c", "import sys; print('%d.%d' % sys.version_info[:2])"], capture_output=True, text=True)
        if lauf.returncode == 0 and lauf.stdout.strip() == PYTHON_FUER_PYODIDE:
            return aufruf
    return None


def _kompilieren(daten: bytes, art: str, ort: str, python: list) -> bytes:
    """-> die Zip daten mit Bytecode (art „bibliothek“ oder „app“, siehe KOMPILIEREN), übersetzt von python.
    Ohne PYTHON…-Umgebung und ohne Benutzer- und Arbeitsordner im Suchpfad: Gleiche Quellen müssen dieselbe Zip ergeben, sonst lüde jedes Update die Bibliothek neu.
    Fehler: SystemExit bei falscher Fassung oder wenn die Übersetzung scheitert."""
    umgebung = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    lauf = subprocess.run(python + ["-s", "-P", "-c", KOMPILIEREN, art, ort, PYTHON_FUER_PYODIDE], input=daten, capture_output=True, env=umgebung)
    if lauf.returncode == FASSUNG_FALSCH:
        raise SystemExit(f"{' '.join(python)} ist nicht Python {PYTHON_FUER_PYODIDE}: Dessen Bytecode liefe in Pyodide nicht.")
    if lauf.returncode:
        raise SystemExit(f"Bytecode für {art} ließ sich nicht erzeugen: {lauf.stderr.decode('utf-8', 'replace')[-500:]}")
    return lauf.stdout


def vorkompilieren(seite: dict, python: list = None) -> dict:
    """-> seite mit Bytecode in python_stdlib.zip und app.zip (gemessen: Start rund dreimal so schnell, Python übersetzt sonst bei jedem Start alle Quellen).
    Läuft nach dem Kürzen, weil die Import-Hülle die Quellen liest. python: Aufruf eines Python 3.14 (Vorgabe: python_fuer_pyodide).
    Fehler: SystemExit, wenn Python 3.14 fehlt oder Pyodide eine andere Fassung nennt."""
    python = python or python_fuer_pyodide()
    if not python:
        raise SystemExit(f"Python {PYTHON_FUER_PYODIDE} fehlt: Es übersetzt die Web-App in Bytecode für Pyodide (Windows: py install {PYTHON_FUER_PYODIDE}).")
    fassung = json.loads(seite["pyodide/pyodide-lock.json"])["info"]["python"]
    if fassung.rpartition(".")[0] != PYTHON_FUER_PYODIDE:
        raise SystemExit(f"Pyodide nennt Python {fassung}, der Bau erwartet {PYTHON_FUER_PYODIDE} (PYTHON_FUER_PYODIDE anpassen).")
    return {**seite, BIBLIOTHEK: _kompilieren(seite[BIBLIOTHEK], "bibliothek", BIBLIOTHEK_ORT, python),
            "app.zip": _kompilieren(seite["app.zip"], "app", APP_ORT, python)}


def dienst_skript(seite: dict) -> bytes:
    """Der Service Worker der Seite: mobil/web/sw.js mit Version und der Liste {Pfad: Prüfsumme (16 Zeichen)} aller Dateien von seite eingesetzt.
    Fehler: SystemExit, wenn ein Platzhalter (__VERSION__, __DATEIEN__) nicht genau einmal in der Vorlage steht."""
    vorlage = lesen(os.path.join(QUELLE, "mobil", "web", "sw.js")).decode("utf-8").replace("\r\n", "\n")   # LF wie in dateien_sammeln
    liste = json.dumps({name: _summe(inhalt)[:16] for name, inhalt in sorted(seite.items())}, indent=1)
    if vorlage.count('"__VERSION__"') != 1 or vorlage.count("__DATEIEN__") != 1:
        raise SystemExit("sw.js: Platzhalter fehlen")
    return vorlage.replace("__VERSION__", VERSION).replace("__DATEIEN__", liste).encode("utf-8")


def pruefen(seite: dict) -> None:
    """Keine Heimnetz-Angaben in den eigenen Dateien (Pyodide ist fremder, geprüfter Inhalt)."""
    for name, inhalt in seite.items():
        if name.startswith("pyodide/") or not name.endswith(PRUEFEN_ENDUNGEN):
            continue
        fund = VERBOTEN.search(inhalt.decode("utf-8", "replace"))
        if fund:
            raise SystemExit(f"{name}: Heimnetz-Angabe „{fund[0]}“")
    with zipfile.ZipFile(io.BytesIO(seite["app.zip"])) as z:
        for name in z.namelist():
            fund = VERBOTEN.search(z.read(name).decode("utf-8", "replace"))
            if fund:
                raise SystemExit(f"app.zip/{name}: Heimnetz-Angabe „{fund[0]}“")


def bauen(ziel: str, lager: str = "") -> dict:
    """-> {Pfad: Inhalt} der fertigen Seite; schreibt sie nach ziel (der Ordner wird ersetzt)."""
    seite = vorkompilieren(dateien_sammeln(lager or lager_ort()))
    seite["sw.js"] = dienst_skript(seite)
    seite[".nojekyll"] = b""                                 # GitHub Pages: Dateien unverändert ausliefern
    pruefen(seite)
    if os.path.isdir(ziel):
        if os.listdir(ziel) and not os.path.isfile(os.path.join(ziel, ".nojekyll")):     # nur einen früheren Bau ersetzen, nie einen fremden Ordner löschen
            raise SystemExit(f"{ziel}: Der Ordner ist nicht leer und kein früherer Bau der Web-App. Nichts gelöscht.")
        shutil.rmtree(ziel)
    for name, inhalt in seite.items():
        pfad = os.path.join(ziel, *name.split("/"))
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "wb") as f:
            f.write(inhalt)
    return seite


def groessen(seite: dict) -> tuple:
    """-> (Bytes, Bytes gepackt wie bei der Übertragung): So viel lädt ein Gerät beim ersten Start."""
    return sum(len(i) for i in seite.values()), sum(len(gzip.compress(i, 6)) for i in seite.values())


LAGER_SCHALTER = "--lager"                                 # nur das Pyodide-Lager vorbereiten (Release, vor dem Gate), nichts bauen
LAGER_BEREIT = "Pyodide-Lager bereit"


def lager_ort() -> str:
    """Pyodide-Lager des Projekts: build/pyodide-<PYODIDE>."""
    return os.path.join(QUELLE, "build", "pyodide-" + PYODIDE)


def kern_nach_build() -> None:
    """Legt das Archiv des eigenen Kerns aus EIGENER_KERN_ORT nach build/, damit Bau und Release es auch ohne die Umgebungsvariable finden.
    Kopie über eine Zwischendatei, nur bei stimmender SHA-256 (_eigener_kern). Ohne Variable oder schon dort: nichts. Fehler: SystemExit."""
    quelle, ziel = os.environ.get(EIGENER_KERN_ORT), os.path.join(QUELLE, "build", EIGENER_KERN[0])
    if not quelle or os.path.abspath(quelle) == os.path.abspath(ziel):
        return
    daten = _eigener_kern()
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    with open(ziel + ".neu", "wb") as f:
        f.write(daten)
    os.replace(ziel + ".neu", ziel)
    print(f"Eigener Pyodide-Kern nach build/ kopiert (SHA-256 {EIGENER_KERN[1][:12]}… geprüft)")


def lager_vorbereiten() -> None:
    """Release-Vorbereitung: Archiv des eigenen Kerns nach build/ (kern_nach_build), dann das Lager füllen (pyodide_holen: ersetzt die alten
    offiziellen Kern-Dateien, prüft alle Summen). Ohne vollständiges Lager übersprängen die Tests der Web-App. Fehler: SystemExit."""
    kern_nach_build()
    pyodide_holen(lager_ort())
    print(f"{LAGER_BEREIT} (eigener Kern mit SQLite {SQLITE}, Summen geprüft)")


PRUEF_BAU = "--pruefbau"                                   # Bau nur zum Prüfen (Wegwerf-Ablage): ohne volle Suite und Design-Prüfung, nie zum Ausliefern


HILFE = ("--help", "-h")
AUFRUF = f"Aufruf: web_bauen.py [Ziel] [{PRUEF_BAU}] [{LAGER_SCHALTER}]"


def _liegt_in(pfad: str, ordner: str) -> bool:
    """True, wenn pfad der ordner selbst ist oder darin liegt (Groß- und Kleinschreibung wie das System)."""
    pfad, ordner = (os.path.normcase(os.path.abspath(p)) for p in (pfad, ordner))
    return pfad == ordner or pfad.startswith(ordner + os.sep)


def main(argumente: list) -> None:
    """Baut die Web-App nach argumente[0] (Vorgabe dist/web). Vorher die volle Suite und die Design-Prüfung, rot bricht ab (SystemExit);
    mit PRUEF_BAU ohne beide und nur mit eigenem Ziel, etwa um den Pyodide-Kern in einer Wegwerf-Ablage zu prüfen. Mit LAGER_SCHALTER nur lager_vorbereiten.
    HILFE zeigt AUFRUF; ein unbekannter Schalter bricht vor allem anderen ab (SystemExit), sonst gälte er als Ziel und die volle Suite liefe."""
    if any(a in HILFE for a in argumente):
        print(AUFRUF)
        return
    unbekannt = [a for a in argumente if a.startswith("-") and a not in (PRUEF_BAU, LAGER_SCHALTER)]
    if unbekannt:
        raise SystemExit(f"Unbekannter Schalter {unbekannt[0]}; {AUFRUF}")
    if LAGER_SCHALTER in argumente:
        lager_vorbereiten()
        return
    pruefbau = PRUEF_BAU in argumente
    argumente = [a for a in argumente if a != PRUEF_BAU]
    auslieferung = os.path.join(QUELLE, "dist", "web")
    ziel = os.path.abspath(argumente[0]) if argumente else auslieferung
    if pruefbau and (not argumente or _liegt_in(ziel, auslieferung)):
        raise SystemExit(f"{PRUEF_BAU} nur mit eigenem Ziel (Wegwerf-Ablage), nie nach dist/web.")
    if pruefbau:
        print("Prüf-Bau: ohne Tests und Design-Prüfung, nicht zum Ausliefern.")
    else:
        import tests_laufen
        tests_laufen.vor_dem_bau()                          # alle Tests vor dem Bau: rot bricht ab
        try:                                                # Design-Prüfung vor dem Bau (fehlt in der Weitergabe-Kopie): ein Befund bricht ab
            import pruef_design
        except ModuleNotFoundError as fehler:
            if fehler.name != "pruef_design":               # nur das fehlende Modul selbst; ein fehlender Baustein darin bricht ab
                raise
            print("Design-Prüfung: nicht dabei (pruef_design.py fehlt), Bau ohne Prüfung.")
        else:
            pruef_design.vor_dem_bau()
    seite = bauen(ziel)
    roh, gepackt = groessen(seite)
    print(f"Web-App {VERSION} gebaut: {ziel}")
    print(f"{len(seite)} Dateien, {roh / 1e6:.1f} MB, bei der Übertragung gepackt rund {gepackt / 1e6:.1f} MB")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
