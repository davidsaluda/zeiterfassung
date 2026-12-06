# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Baut die Desktop-Fassung (Entwurf: DESKTOP.md) mit PyInstaller als Ordner dist/Zeiterfassung/ mit Zeiterfassung.exe darin (onedir).

    pip install pyinstaller==6.22.3 pywebview==6.2.1   # PyInstaller ist nur Bauwerkzeug; pywebview ist das eigene App-Fenster (einzige Zusatzbibliothek, nur in dieser Datei, Freigabe vom 17.11.2026)
    python werkzeuge/bauen/desktop_bauen.py          # (--neu: Bau erzwingen, sonst entfällt er bei unveränderten Eingaben)  # danach: dist/Zeiterfassung/Zeiterfassung.exe

Seit 22.11.2026 ein Ordner statt einer Datei (Tempo): onefile entpackte bei jedem Start 22,7 MB in einen neuen Temp-Ordner (0,7 bis 1,1 s, unter Last 6 s).
Der Ordner ist die ganze App (Zeiterfassung.exe und _internal); weitergegeben wird er als Zip (fertige_apps.py). Die Daten entstehen beim ersten Start
versteckt im Benutzerprofil (%LOCALAPPDATA%/Zeiterfassung); im Ordner der App entsteht nichts."""
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))   # Stammordner: Paket werkzeuge und die Starter, auch beim Start als Skript
try:
    import werkzeuge.bauen.bau_stand as bau_stand          # fehlt in der Weitergabe-Kopie (weitergabe_bauen.STAMM_DATEIEN); diese Form beachtet sys.modules (test_bau_stand)
except ImportError:
    bau_stand = None

QUELLE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
APP = os.path.join(QUELLE, "app")
ZIEL = os.path.join(QUELLE, "dist")
NAME = "Zeiterfassung"
EXE = os.path.join(ZIEL, NAME, NAME + ".exe")     # die gebaute App (onedir): dist/Zeiterfassung/Zeiterfassung.exe
INTERN = "_internal"                            # Unterordner der App mit Python, Bibliotheken und Oberfläche (PyInstaller 6)
WEB_LISTE = "web-dateien.txt"                   # neben _internal/web: nur diese Dateien liefert der Dienst aus (server.WEB_LISTE, gleicher Name)
WEBVIEW = "6.2.1"                # feste Fassung des App-Fensters
PYINSTALLER = "6.22.3"           # feste Fassung des Bauwerkzeugs: Ein Bau soll morgen dasselbe ergeben wie heute
OPTIMIEREN = 2                   # W4: Bytecode ohne Docstrings und assert; die App liest keine Docstrings, Tracebacks behalten Datei und Zeile
# SQLite: Python für Windows bringt eine ältere sqlite3.dll mit. Seit 23.11.2026 kommt die DLL in fester Fassung von sqlite.org ins Paket
# (_sqlite3.pyd bindet sie dynamisch ein). Angenommen wird das Archiv nur mit der SHA3-256-Summe von sqlite.org/download.html.
SQLITE = "3.54.1"
SQLITE_ARCHIV = "https://sqlite.org/2026/sqlite-dll-win-x64-3540100.zip"
SQLITE_SHA3 = "c2d09c8babb9399277055c057c97a53f1ffd7c5f11d0c1f2118ffdfa39f2daa4"
SQLITE_DLL = "sqlite3.dll"
# OpenSSL: Python 3.15.2 für Windows bringt 3.5.9 mit, 3.5.10 schließt Sicherheitslücken. Seit 06.12.2026 (Entscheidung des Entwicklers) kommen
# libssl-3.dll und libcrypto-3.dll aus cpython-bin-deps, dem Bau des CPython-Projekts, aus dem auch Python für Windows seine DLLs nimmt:
# gleiche Namen und Bau-Einstellungen, von der PSF signiert, also passend zu _ssl.pyd und _hashlib.pyd. Der Bau lädt sie nie selbst,
# sie liegen in einer Ablage außerhalb des Git (openssl_ablagen) und werden bei jedem Bau geprüft.
OPENSSL = "3.5.10"
OPENSSL_QUELLE = "https://github.com/python/cpython-bin-deps/tree/ef8a8d56d8eb5285bef39a1c6c9887f48b9b9d58/amd64"   # Tag openssl-bin-3.5.10
OPENSSL_DLLS = {"libcrypto-3.dll": "2e9c9fc7863e9eeb8bc5a75b6e149425fe89e55bd6215928daeedba495baa01a",            # SHA-256
                "libssl-3.dll": "bb341d208efc9bd568ee39200c7fe590057a4ffc08f1553978e11cd740e0caa9"}
OPENSSL_ORT = "OPENSSL_ORT"
OPENSSL_VORSILBEN = ("libcrypto", "libssl")     # so beginnen die OpenSSL-DLLs in _internal; je genau eine darf es geben (aes.py sucht libcrypto*.dll)


def symbol(png: str, ico: str) -> None:
    """Aus dem PNG der App eine .ico-Datei machen (eine .ico darf ein PNG unverändert enthalten)."""
    with open(png, "rb") as f:
        daten = f.read()
    breite, hoehe = struct.unpack(">II", daten[16:24])
    with open(ico, "wb") as f:
        f.write(struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", breite % 256, hoehe % 256, 0, 0, 1, 32, len(daten), 22) + daten)


MINDEST_PYTHON = (3, 15)        # Das Paket enthält Python des Rechners, auf dem gebaut wird (OpenSSL seit 06.12.2026 fest, OPENSSL). Für Python 3.12 gibt es unter Windows seit
                                # April 2025 keine Installer mit Sicherheitskorrekturen mehr (letzter: 3.12.10 mit OpenSSL 3.0.16).
# ssl gehört seit 17.11.2026 ins Paket: Der Sync mit GitHub läuft über https (ohne ssl scheiterte er in der gebauten Datei), und das App-Fenster lädt es.
OHNE_MODULE = (# seit 16.11.2026 (Wunsch: schlanker): Teile der Standardbibliothek, die die App nicht benutzt
               "tkinter", "_tkinter", "unittest", "doctest", "pydoc", "pydoc_data", "pdb", "bdb", "multiprocessing", "_multiprocessing", 
               "xmlrpc", "ftplib", "smtplib", "imaplib", "poplib", "nntplib", "telnetlib", "lzma", "_lzma", "bz2", "_bz2", "compression.zstd", "_zstd",
               "curses", "_curses", "readline", "turtle", "idlelib", "lib2to3", "ensurepip", "venv", "pip", "_wmi",   # nicht mehr ausgeschlossen seit dem App-Fenster: wsgiref (braucht pywebview)
               # seit 19.11.2026 (Phase 3, W1): Nur diese Bauteile von cffi ziehen setuptools ins Paket; sie werden nur beim Kompilieren gebraucht, nie zur Laufzeit.
               # setuptools selbst nicht ausschließen: Abgeschnitten an der Quelle nimmt PyInstaller es samt Start-Haken gar nicht erst auf.
               "cffi._shimmed_dist_utils", "cffi.recompiler", "cffi.ffiplatform", "cffi.verifier", "cffi.setuptools_ext", "cffi.pkgconfig",
               "cffi.vengine_cpy", "cffi.vengine_gen", "cffi._imp_emulation",
               "asyncio", "_asyncio", "_overlapped", "concurrent",      # W3: nur in Server-Adaptern von bottle, die die App nie nutzt
               "decimal", "_decimal", "_pydecimal", "statistics", "fractions",   # W5: lädt die App nie
               "xml.etree", "xml.parsers", "xml.dom", "pyexpat", "_elementtree", "plistlib",   # W7: XML schreibt die App nur mit xml.sax.saxutils
               # W8: pywebview anderer Systeme; unter Windows gilt winforms mit edgechromium (mshtml bleibt als Notweg von pywebview)
               "webview.platforms.cocoa", "webview.platforms.gtk", "webview.platforms.qt", "webview.platforms.cef", "webview.platforms.android",
               "tarfile", "argparse", "tomllib",      # W9: nur in main()-Funktionen fremder Module; difflib bleibt (braucht traceback)
               # W11 (seit 21.11.2026, Phase 3): Die Eingabezeile von Python lädt site nur im interaktiven Modus und erst nach „import readline“
               # (oben ausgeschlossen, also bricht site dort ab); „python -m sqlite3“ startet niemand in der App. datetime nimmt das eingebaute
               # _datetime, _pydatetime ist nur Ersatz. getopt steht nur in main()-Funktionen (base64, quopri). Kein App-Modul importiert eines davon.
               "_pyrepl", "rlcompleter", "sqlite3.__main__", "_pydatetime", "getopt")
NICHT_IM_PAKET = OHNE_MODULE + ("setuptools", "packaging", "_distutils_hack", "pyi_rth_setuptools",      # fallen mit W1 von allein weg
                                "code", "gettext")   # fallen mit W11 von allein weg; codeop lädt traceback (3.15), sqlite3._completer holt der Hook
NUR_MOBIL = ()                  # seit Runde 2.7 braucht auch der Desktop pruefdaten (POST /api/selbsttest); hier steht nur, was allein Handy und Web brauchen
# Bewusst nicht im Paket, solange kein App-Code sie importiert. Kommt eine Route, nimmt PyInstaller das Modul von selbst auf;
# dann den Eintrag streichen (Test test_noch_ohne_route_hat_keinen_aufrufer_in_der_app). kern.eintraege_pruefen hat seit Runde 2.5 /api/pruefen.
NOCH_OHNE_ROUTE = ()
PYZ = "PYZ.pyz"                 # Archiv der Python-Module in der gebauten Datei
BASE_LIBRARY = "base_library.zip"   # Kernmodule (encodings, re, os …), die Python vor dem PYZ braucht; PyInstaller legt sie dort ab
# Muster (fnmatch, „/“, klein) für Binär- und Datendateien, die nicht ins Paket kommen
WEGLASSEN = ("ucrtbase.dll", "api-ms-win-*",    # W2: Laufzeit von C (UCRT), Teil von Windows 10 und 11; Python 3.15 läuft nur dort
             # W6: Die .exe ist x64; Teile für x86 und Android sowie die Doku-Datei braucht sie nie. Die WebView2-Lader unter runtimes/ bleiben alle drei:
             # edgechromium sucht beim Import jeden der Ordner und fällt ohne sie still auf den Browser zurück.
             "webview/lib/webbrowserinterop.x86.dll", "clr_loader/ffi/dlls/x86/*", "webview/lib/pywebview-android.jar", "pythonnet/runtime/python.runtime.xml")
# Eigene Spec statt Befehlszeile: Nur so lassen sich Binär- und Datendateien weglassen (PyInstaller 6.22 hat dafür keine Option).
# upx=False (W10): UPX nie nutzen. Ein später installiertes UPX änderte den Bau sonst still, gepackte Dateien lösen Fehlalarme von Virenscannern aus.
SPEC = '''# Von desktop_bauen.py geschrieben; Änderungen dort, nicht hier.
from fnmatch import fnmatch

WEGLASSEN = {weglassen!r}


def noetig(eintrag):
    """Gehört die Datei (Zielname im Paket) hinein, oder steht sie in WEGLASSEN?"""
    return not any(fnmatch(eintrag[0].replace("\\\\", "/").lower(), muster) for muster in WEGLASSEN)


a = Analysis([{skript!r}], pathex=[{app!r}], datas=[({web!r}, "web")], excludes={ohne!r}, optimize={optimieren!r})
a.binaries = [b for b in a.binaries if noetig(b)]
# Feste DLLs statt der von Python: sqlite3.dll von sqlite.org (desktop_bauen.SQLITE), OpenSSL aus cpython-bin-deps (desktop_bauen.OPENSSL);
# desktop_bauen prüft nach dem Bau, was im Paket liegt
ERSATZ = {ersatz!r}
a.binaries = [(b[0], ERSATZ.get(b[0].lower(), b[1]), b[2]) for b in a.binaries]
a.datas = [d for d in a.datas if noetig(d)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("O", None, "OPTION")] * {optimieren!r}, exclude_binaries=True, name={name!r}, console=False, upx=False, icon=[{ico!r}])
COLLECT(exe, a.binaries, a.datas, name={name!r}, upx=False)
'''


def app_module() -> set:
    """Die Module der App (app/**.py) mit ihrem Importnamen im Paket, z. B. „server“ oder „kern.regeln“."""
    namen = set()
    for ordner, _, dateien in os.walk(APP):
        for datei in dateien:
            if datei.endswith(".py"):
                name = os.path.relpath(os.path.join(ordner, datei[:-3]), APP).replace(os.sep, ".")
                namen.add(name.removesuffix(".__init__"))
    return namen


def zip_module(daten: bytes) -> set:
    """Die Modulnamen in einem Zip-Archiv aus .pyc-Dateien (base_library.zip): „re/_parser.pyc“ zu „re._parser“, „re/__init__.pyc“ zu „re“."""
    with zipfile.ZipFile(io.BytesIO(daten)) as archiv:
        pfade = [os.path.splitext(n)[0] for n in archiv.namelist() if n.endswith(".pyc")]
    return {p.removesuffix("/__init__").replace("/", ".") for p in pfade}


def ordner_dateien(exe: str) -> dict:
    """Die Dateien im Ordner _internal neben der .exe: {Name wie im Paket mit „/“ (z. B. „web/index.html“): voller Pfad}. Ohne Ordner leer."""
    intern = os.path.join(os.path.dirname(exe), INTERN)
    return {os.path.relpath(os.path.join(o, d), intern).replace(os.sep, "/"): os.path.join(o, d) for o, _, dateien in os.walk(intern) for d in dateien}


def web_liste_schreiben(exe: str) -> None:
    """Legt neben _internal/web die Liste der Dateien dieses Baus ab (WEB_LISTE). Entpackt jemand über einen alten Ordner, liefert der
    Dienst übrig gebliebene Dateien nicht aus. Eine Liste der Namen genügt: Wer in _internal schreiben darf, kann ohnehin die .exe ersetzen."""
    namen = sorted(n.removeprefix("web/") for n in ordner_dateien(exe) if n.startswith("web/"))
    with open(os.path.join(os.path.dirname(exe), INTERN, WEB_LISTE), "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(n + "\n" for n in namen))


def paket_namen(exe: str) -> set:
    """Die Namen in der gebauten App: Module aus dem PYZ (z. B. „xml.dom“) und aus base_library.zip (z. B. „encodings.cp1252“)
    und die Einträge der .exe und des Ordners _internal ohne Endung (z. B. „_lzma“ für _lzma.pyd oder ein Start-Haken wie „pyi_rth_inspect“).
    PyInstaller ist hier nur Bauwerkzeug."""
    import tempfile
    from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
    paket = CArchiveReader(exe)
    with tempfile.TemporaryDirectory() as ordner:
        pyz = os.path.join(ordner, PYZ)
        with open(pyz, "wb") as f:
            f.write(paket.extract(PYZ))
        namen = set(ZlibArchiveReader(pyz).toc)
    if BASE_LIBRARY in paket.toc:
        namen |= zip_module(paket.extract(BASE_LIBRARY))
    dateien = ordner_dateien(exe)
    if BASE_LIBRARY in dateien:
        with open(dateien[BASE_LIBRARY], "rb") as f:
            namen |= zip_module(f.read())
    return namen | {os.path.splitext(n.replace("\\", "/"))[0].replace("/", ".") for n in [*paket.toc, *dateien]}


def inhalt_befunde(namen: set, module: set) -> list:
    """Vergleicht die Namen im Paket mit den Modulen der App. -> Befunde als Text, leer, wenn jedes App-Modul drin ist
    (außer NUR_MOBIL und NOCH_OHNE_ROUTE) und kein Modul aus NICHT_IM_PAKET, auch kein Teil davon („xmlrpc.client“ zu „xmlrpc“)."""
    fehlt = sorted(module - namen - set(NUR_MOBIL) - set(NOCH_OHNE_ROUTE))
    drin = sorted(n for n in namen if any(n == m or n.startswith(m + ".") for m in NICHT_IM_PAKET))
    return [f"App-Modul fehlt im Paket: {n}" for n in fehlt] + [f"ausgeschlossen, aber im Paket: {n}" for n in drin]


UEBERSICHT_IM_PAKET = "web.lizenzen.DRITTLIZENZEN"     # app/web/lizenzen/DRITTLIZENZEN.md, so geschrieben wie in paket_namen
# Teile im Paket, die kein Python-Paket sind -> ihr Name in DRITTLIZENZEN.md
BAUTEILE = {"PYZ": "PyInstaller-Bootloader", "base_library": "PyInstaller-Bootloader", "python315": "Python", "libcrypto-3": "OpenSSL",
            "libssl-3": "OpenSSL", "libffi-8": "libffi", "VCRUNTIME140": "Microsoft-Laufzeit"}
BOOTLOADER_VORSILBE = "pyi"     # pyiboot01_bootstrap, pyimod01_archive, pyi_rth_inspect …: Teile des Bootloaders und seine Start-Haken


def lizenz_befunde(namen: set, module: set, uebersicht: str) -> list:
    """Vergleicht die Namen im Paket (paket_namen) mit der Übersicht der fremden Teile (Text von DRITTLIZENZEN.md).
    Standardbibliothek, App (module), die Oberfläche und ihre Dateiliste (WEB_LISTE) zählen nicht; jeder andere Teil muss mit seinem Namen eine Zeile der Tabelle beginnen
    (Python-Pakete über ihre Distribution, z. B. „clr“ zu „pythonnet“). -> Befunde als Text, leer, wenn alles genannt ist und die Übersicht im Paket liegt."""
    from importlib.metadata import packages_distributions
    verteilungen = packages_distributions()
    eigene = {m.split(".")[0] for m in module} | {"web", os.path.splitext(WEB_LISTE)[0]} | set(sys.stdlib_module_names)
    befunde = [] if UEBERSICHT_IM_PAKET in namen else [f"DRITTLIZENZEN.md fehlt im Paket ({UEBERSICHT_IM_PAKET})"]
    for oben in sorted({n.split(".")[0] for n in namen} - eigene):
        teile = [BAUTEILE[oben]] if oben in BAUTEILE else ["PyInstaller-Bootloader"] if oben.startswith(BOOTLOADER_VORSILBE) else verteilungen.get(oben, [])
        if not teile or not all(re.search(rf"^\| {re.escape(t)}\b", uebersicht, re.M | re.I) for t in teile):
            befunde.append(f"fremder Teil ohne Eintrag in DRITTLIZENZEN.md: {oben} ({', '.join(teile) or 'unbekannt'})")
    return befunde


def herunterladen(adresse: str) -> bytes:
    """Lädt eine Datei aus dem Netz (nur beim Bauen, nie in der App). -> Inhalt. Fehler: OSError, wenn das Netz fehlt."""
    import urllib.request
    with urllib.request.urlopen(adresse, timeout=60) as antwort:
        return antwort.read()


def sqlite_dll(ablage: str) -> str:
    """Legt sqlite3.dll aus dem Archiv von sqlite.org (SQLITE_ARCHIV) in den Ordner ablage und gibt ihren Pfad zurück.
    Das Archiv wird nur einmal geladen und bei jedem Bau neu gegen SQLITE_SHA3 geprüft. Fehler: SystemExit bei abweichender Summe."""
    archiv = os.path.join(ablage, os.path.basename(SQLITE_ARCHIV))
    if os.path.isfile(archiv):
        with open(archiv, "rb") as f:
            daten = f.read()
    else:
        daten = herunterladen(SQLITE_ARCHIV)
    import hashlib
    if hashlib.sha3_256(daten).hexdigest() != SQLITE_SHA3:
        sys.exit(f"Prüfsumme von {os.path.basename(SQLITE_ARCHIV)} stimmt nicht (erwartet SHA3-256 {SQLITE_SHA3}); Bau abgebrochen.")
    os.makedirs(ablage, exist_ok=True)
    with open(archiv, "wb") as f:
        f.write(daten)
    dll = os.path.join(ablage, SQLITE_DLL)
    with zipfile.ZipFile(io.BytesIO(daten)) as z, open(dll, "wb") as f:
        f.write(z.read(SQLITE_DLL))
    return dll


def git_gemeinsam() -> str:
    """Der gemeinsame Git-Ordner aller Arbeitskopien dieses Repos (git rev-parse --git-common-dir), leer ohne Git (etwa in der Weitergabe-Kopie)."""
    try:
        r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=QUELLE, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def openssl_ablagen() -> list:
    """Wo die DLLs von OpenSSL liegen dürfen, in dieser Reihenfolge: die Umgebungsvariable OPENSSL_ORT (übersteuert alles), sonst
    build/openssl-<OPENSSL> dieser Arbeitskopie und der Hauptarbeitskopie (neben dem gemeinsamen Git-Ordner). So finden Release und
    Team-Arbeitskopien dieselbe Ablage wie das Pyodide-Lager, ohne dass jemand etwas setzt."""
    if os.environ.get(OPENSSL_ORT):
        return [os.environ[OPENSSL_ORT]]
    unterordner = os.path.join("build", "openssl-" + OPENSSL)
    orte = [os.path.join(QUELLE, unterordner)]
    if gemeinsam := git_gemeinsam():
        haupt = os.path.join(os.path.dirname(os.path.normpath(gemeinsam)), unterordner)
        if os.path.normcase(os.path.abspath(haupt)) != os.path.normcase(os.path.abspath(orte[0])):
            orte.append(haupt)
    return orte


def openssl_dlls() -> dict:
    """Die DLLs von OpenSSL (OPENSSL_DLLS) aus der ersten Ablage (openssl_ablagen), in der beide liegen, je gegen ihre SHA-256 geprüft.
    -> {Name: Pfad}. Fehler: SystemExit, wenn sie in keiner Ablage liegen oder eine Summe nicht stimmt (der Bau lädt nichts nach)."""
    import hashlib
    ablagen = openssl_ablagen()
    ablage = next((a for a in ablagen if all(os.path.isfile(os.path.join(a, n)) for n in OPENSSL_DLLS)), None)
    if ablage is None:
        summen = ", ".join(f"{n} SHA-256 {s}" for n, s in OPENSSL_DLLS.items())
        sys.exit(f"OpenSSL {OPENSSL} fehlt in {' und '.join(ablagen)}. Die DLLs von {OPENSSL_QUELLE} in einen dieser Ordner legen "
                 f"oder {OPENSSL_ORT} auf die Ablage setzen ({summen}); Bau abgebrochen.")
    pfade = {}
    for name, summe in OPENSSL_DLLS.items():
        pfad = os.path.join(ablage, name)
        with open(pfad, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != summe:
                sys.exit(f"Prüfsumme von {pfad} stimmt nicht (erwartet SHA-256 {summe}); Bau abgebrochen.")
        pfade[name] = pfad
    return pfade


def openssl_nicht_aelter(im_python: tuple) -> None:
    """Bricht ab, wenn das Python des Bau-Rechners (ssl.OPENSSL_VERSION_INFO) schon ein neueres OpenSSL als OPENSSL mitbringt:
    Sonst verdrängte die feste Fassung still eine neuere. Fehler: SystemExit."""
    if tuple(im_python[:3]) > tuple(int(z) for z in OPENSSL.split(".")):
        sys.exit(f"Python bringt OpenSSL {'.'.join(map(str, im_python[:3]))} mit, neuer als die feste Fassung {OPENSSL}: "
                 f"OPENSSL anheben oder den Ersatz streichen; Bau abgebrochen.")


def openssl_befunde(exe: str) -> list:
    """Prüft die OpenSSL-DLLs in _internal der gebauten App: je Vorsilbe (OPENSSL_VORSILBEN) genau eine Datei, Namen und SHA-256 wie OPENSSL_DLLS.
    -> Befunde als Text, leer, wenn genau die festen DLLs im Paket liegen."""
    import hashlib
    intern = os.path.join(os.path.dirname(exe), INTERN)
    da = sorted(d for d in os.listdir(intern) if d.lower().startswith(OPENSSL_VORSILBEN) and d.lower().endswith(".dll"))
    if da != sorted(OPENSSL_DLLS):
        return [f"OpenSSL-DLLs im Paket: {da}, erwartet {sorted(OPENSSL_DLLS)}"]
    befunde = []
    for name, summe in OPENSSL_DLLS.items():
        with open(os.path.join(intern, name), "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != summe:
                befunde.append(f"{name} im Paket ist nicht die feste Fassung {OPENSSL}")
    return befunde


def sqlite_im_paket(exe: str) -> str:
    """Die Fassung der sqlite3.dll im Ordner _internal der gebauten App (sqlite3_libversion), z. B. „3.54.1“."""
    import ctypes
    dll = ctypes.CDLL(os.path.join(os.path.dirname(exe), INTERN, SQLITE_DLL))
    dll.sqlite3_libversion.restype = ctypes.c_char_p
    return dll.sqlite3_libversion().decode()


def bauen() -> str:
    """Baut dist/Zeiterfassung/ (onedir) mit den festen Fassungen von Python, PyInstaller und pywebview, außer die Eingaben sind unverändert (--neu erzwingt).
    -> Pfad der .exe. Fehler: SystemExit außerhalb von Windows oder bei falscher Werkzeug-Fassung."""
    if os.name != "nt":
        sys.exit("Die Desktop-Fassung gibt es nur für Windows.")
    if sys.version_info < MINDEST_PYTHON:
        sys.exit(f"Bitte mit Python {MINDEST_PYTHON[0]}.{MINDEST_PYTHON[1]} oder neuer bauen (zum Beispiel: py -{MINDEST_PYTHON[0]}.{MINDEST_PYTHON[1]} werkzeuge/bauen/desktop_bauen.py). "
                 f"Dieses Python ist {sys.version.split()[0]}; damit käme veraltetes Python und OpenSSL ins Paket.")
    import PyInstaller
    if PyInstaller.__version__ != PYINSTALLER:
        sys.exit(f"Bitte mit PyInstaller {PYINSTALLER} bauen (pip install pyinstaller=={PYINSTALLER}). Installiert ist {PyInstaller.__version__}.")
    from importlib.metadata import version
    if version("pywebview") != WEBVIEW:
        sys.exit(f"Bitte mit pywebview {WEBVIEW} bauen (pip install pywebview=={WEBVIEW}). Installiert ist {version('pywebview')}.")
    import ssl
    openssl_nicht_aelter(ssl.OPENSSL_VERSION_INFO)
    ersatz = {name.lower(): pfad for name, pfad in openssl_dlls().items()}            # vor dem Bau: fehlt die Ablage, bricht er sofort ab
    ausgabe = os.path.join(ZIEL, NAME, NAME + ".exe")                   # aus ZIEL zur Laufzeit (Tests lenken ZIEL in einen Leerordner)
    stand = bau_stand.eingaben_von("windows") if bau_stand else ""          # Weitergabe-Kopie ohne bau_stand: immer bauen
    if bau_stand and "--neu" not in sys.argv and bau_stand.aktuell("windows", ausgabe, stand):
        print("Eingaben unverändert, Bau übersprungen (--neu erzwingt ihn)")
        return ausgabe
    arbeit = os.path.join(QUELLE, "build")
    shutil.rmtree(os.path.dirname(ausgabe), ignore_errors=True)                                # kein Rest des letzten Baus bleibt im Ordner
    if os.path.isfile(os.path.join(ZIEL, NAME + ".exe")):
        os.remove(os.path.join(ZIEL, NAME + ".exe"))                          # die frühere Fassung als eine Datei (onefile, bis 22.11.2026)
    os.makedirs(arbeit, exist_ok=True)
    ico = os.path.join(arbeit, "zeiterfassung.ico")
    symbol(os.path.join(APP, "web", "icon-180.png"), ico)
    spec = os.path.join(arbeit, NAME + ".spec")
    with open(spec, "w", encoding="utf-8") as f:
        f.write(SPEC.format(weglassen=WEGLASSEN, skript=os.path.join(APP, "desktop.py"), app=APP, web=os.path.join(APP, "web"),
                            ohne=list(OHNE_MODULE), optimieren=OPTIMIEREN, name=NAME, ico=ico,
                            ersatz={**ersatz, SQLITE_DLL: sqlite_dll(os.path.join(arbeit, "sqlite-" + SQLITE))}))
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", ZIEL, "--workpath", arbeit, spec], check=True)
    os.makedirs(os.path.join(os.path.dirname(ausgabe), INTERN), exist_ok=True)
    web_liste_schreiben(ausgabe)
    if bau_stand:
        bau_stand.merken("windows", stand)
    return ausgabe


if __name__ == "__main__":
    datei = bauen()
    groesse = os.path.getsize(datei) + sum(os.path.getsize(p) for p in ordner_dateien(datei).values())
    sqlite = sqlite_im_paket(datei)
    print(f"Gebaut: {os.path.dirname(datei)} ({groesse / 1e6:.1f} MB) mit Python {sys.version.split()[0]}, OpenSSL {OPENSSL} und SQLite {sqlite}")
    if sqlite != SQLITE:
        sys.exit(f"Im Paket steckt SQLite {sqlite}, erwartet {SQLITE}.")
    if befunde := openssl_befunde(datei):
        sys.exit("; ".join(befunde))
