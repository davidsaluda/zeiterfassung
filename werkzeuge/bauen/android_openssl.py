# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""OpenSSL 3.5.10 mit zwei Korrekturen für die Android-Fassung (Bauwerkzeug, Entscheidung des Entwicklers 26.12.2026).

Chaquopy 17.2.0 bringt OpenSSL 3.5.9 mit. Beim Bau ersetzt dieses Skript libssl_python.so und libcrypto_python.so im Ordner
build/python/jniLibs/<Bauart>/<Architektur> durch die eigenen: OpenSSL 3.5.10 mit den Korrekturen für CVE-2026-120664 und CVE-2026-95690, die
erst 3.5.11 enthält (am 26.12.2026 noch nicht veröffentlicht). Gebaut mit openssl_eigen_bauen.py android nach dem Rezept von
github.com/beeware/cpython-android-source-deps (Tag openssl-3.5.10-0, dieselbe Ablage, aus der CPython 3.15 für Android seine Bibliotheken nimmt):
gleiche Patches, gleiche Einstellungen, libssl_python.so ohne die Korrekturen Byte für Byte die amtliche. Die Bibliothek meldet sich weiter als
„OpenSSL 3.5.10“; den Beleg liefern die festen Summen (versionen.json „eigener_bau“).
Sobald es 3.5.11 fertig in der Ablage gibt, ersetzt es diesen Bau. Die Stümpfe libssl_chaquopy.so und
libcrypto_chaquopy.so tragen kein eigenes OpenSSL (sie hängen nur von den _python-Bibliotheken ab) und bleiben, wie sie sind.

Der Bau lädt nichts: Die Archive liegen in einer Ablage außerhalb des Git (ablagen) und werden gegen ihre SHA-256 geprüft, ebenso die
Bibliotheken darin. Kein stiller Rückfall auf 3.5.9: Jede Abweichung bricht ab (SystemExit mit Meldung).
Aufruf (macht build.gradle):  python -I android_openssl.py <Ordner build/python/jniLibs/<Bauart>>"""
import hashlib
import io
import os
import re
import struct
import subprocess
import sys
import tarfile
import tempfile

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, WURZEL)
from werkzeuge.bauen.desktop_bauen import QUELLE, git_gemeinsam  # noqa: E402

OPENSSL = "3.5.10"
OPENSSL_QUELLE = "werkzeuge/bauen/openssl_eigen_bauen.py android (OpenSSL 3.5.10 plus Korrekturen, Rezept von beeware/cpython-android-source-deps)"
KORREKTUREN = ("CVE-2026-120664", "CVE-2026-95690")    # was der eigene Bau gegenüber dem amtlichen 3.5.10 behebt
OPENSSL_ORT = "OPENSSL_ANDROID_ORT"                     # Umgebungsvariable: Ordner mit den Archiven (übersteuert alles)
ABLAGE_ORDNER = "openssl-android-" + OPENSSL + "-korr"  # unter build/; die Ablage der amtlichen Archive (openssl-android-3.5.10) bleibt als Rückweg
# Archiv je Architektur mit SHA-256 des ganzen Archivs (Ergebnis von openssl_eigen_bauen.py android, ergebnis/android/summen.txt)
ARCHIVE = {"arm64-v8a": ("openssl-3.5.10-aarch64-linux-android.tar.gz", "853bc857948c198d3a7918cb2a035d99660e78a0cd13a9b692a9c76671b3e6e3"),
           "x86_64": ("openssl-3.5.10-x86_64-linux-android.tar.gz", "4a43b17613109aa3bd9416e8ef6288bd5044b1af5dc57799f98b2c112e8ea636")}
# SHA-256 der beiden Bibliotheken in lib/ der Archive (mit Fehlersuch-Teilen; entfernt wird beim Bau, siehe strip_alles)
BIBLIOTHEKEN = {"arm64-v8a": {"libcrypto_python.so": "1e639f53b401df89feec2a58a9ab560703192ce62f24d2c42318a7cefbf772c3",
                              "libssl_python.so": "c686e926ef77f5f05eb21cf5a061a3246d686d851997c001be02a546c5fcf9c3"},
                "x86_64": {"libcrypto_python.so": "26df734d90c5b455f795bf0ec44e972157ad7b597855f48568e5298dc197fed1",
                           "libssl_python.so": "e683482ef1127196d107dbc07ca5b7cef72bc03ecebee1913cdbe999ed6ee5c9"}}
ARCHIV_ORDNER = "lib"                                   # in den Archiven liegen die Bibliotheken unter lib/
MIT_FASSUNG = "libcrypto_python.so"                      # nur libcrypto trägt die Fassung als Text; libssl_python.so nicht
FASSUNG = re.compile(rb"OpenSSL (\d+\.\d+\.\d+)")        # so meldet sich libcrypto (OpenSSL_version)
FEHLERSUCHE = (".symtab", ".strtab", ".debug")           # Abschnitte, die Chaquopy entfernt (llvm-strip --strip-all); .debug* als Vorsilbe
STRIP_NAME = "llvm-strip"
LOKAL = os.path.join(QUELLE, "mobil", "android", "local.properties")     # sdk.dir=… (steht nicht im Git)
SDK_STANDARD = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk")
ELF_KOPF = 64                                            # Länge des ELF64-Kopfes; dahinter die Daten
ELF_ABSCHNITT = 64                                       # Länge einer Abschnittskopfzeile (ELF64)


def ablagen() -> list:
    """Wo die Archive liegen dürfen, in dieser Reihenfolge: die Umgebungsvariable OPENSSL_ORT (übersteuert alles), sonst
    build/<ABLAGE_ORDNER> dieser Arbeitskopie und der Hauptarbeitskopie (neben dem gemeinsamen Git-Ordner). So finden Release und
    Team-Arbeitskopien dieselbe Ablage, ohne dass jemand etwas setzt."""
    if os.environ.get(OPENSSL_ORT):
        return [os.environ[OPENSSL_ORT]]
    unterordner = os.path.join("build", ABLAGE_ORDNER)
    orte = [os.path.join(QUELLE, unterordner)]
    if gemeinsam := git_gemeinsam():
        haupt = os.path.join(os.path.dirname(os.path.normpath(gemeinsam)), unterordner)
        if os.path.normcase(os.path.abspath(haupt)) != os.path.normcase(os.path.abspath(orte[0])):
            orte.append(haupt)
    return orte


def _sha256(daten: bytes) -> str:
    """SHA-256 als Text."""
    return hashlib.sha256(daten).hexdigest()


def _archiv_lesen(abi: str) -> bytes:
    """Das Archiv der Architektur aus der ersten Ablage, in der es liegt, gegen seine SHA-256 geprüft. Fehler: SystemExit."""
    name, soll = ARCHIVE[abi]
    orte = ablagen()
    ort = next((o for o in orte if os.path.isfile(os.path.join(o, name))), None)
    if ort is None:
        sys.exit(f"OpenSSL {OPENSSL} für Android fehlt in {' und '.join(orte)}. Die Datei {name} aus {OPENSSL_QUELLE} in einen dieser Ordner "
                 f"legen oder {OPENSSL_ORT} auf die Ablage setzen (SHA-256 {soll}); Bau abgebrochen.")
    with open(os.path.join(ort, name), "rb") as f:
        daten = f.read()
    if _sha256(daten) != soll:
        sys.exit(f"Prüfsumme von {os.path.join(ort, name)} stimmt nicht (erwartet SHA-256 {soll}); Bau abgebrochen.")
    return daten


def _bibliothek_lesen(archiv: bytes, abi: str, name: str) -> bytes:
    """Eine Bibliothek aus dem (schon geprüften) Archiv lesen, ohne irgendetwas zu entpacken, und gegen BIBLIOTHEKEN prüfen. Fehler: SystemExit."""
    with tarfile.open(fileobj=io.BytesIO(archiv), mode="r:gz") as t:
        try:
            datei = t.extractfile(f"{ARCHIV_ORDNER}/{name}")
        except KeyError:
            datei = None
        if datei is None:
            sys.exit(f"{name} fehlt im Archiv {ARCHIVE[abi][0]}; Bau abgebrochen.")
        daten = datei.read()
    if _sha256(daten) != BIBLIOTHEKEN[abi][name]:
        sys.exit(f"Prüfsumme von {name} im Archiv {ARCHIVE[abi][0]} stimmt nicht (erwartet SHA-256 {BIBLIOTHEKEN[abi][name]}); Bau abgebrochen.")
    return daten


def bibliotheken(abis: list) -> dict:
    """Die geprüften Bibliotheken (mit Fehlersuch-Teilen) je Architektur aus der Ablage. -> {abi: {Name: Bytes}}. Fehler: SystemExit."""
    return {abi: {name: _bibliothek_lesen(_archiv_lesen(abi), abi, name) for name in BIBLIOTHEKEN[abi]} for abi in abis}


def version_in(daten: bytes):
    """Die OpenSSL-Fassung, die in der Bibliothek steht („3.5.9“), oder None."""
    treffer = FASSUNG.search(daten)
    return treffer.group(1).decode() if treffer else None


def abschnitte(daten: bytes) -> list:
    """Namen der Abschnitte einer ELF64-Datei (little endian) ohne den leeren ersten; keine ELF-Datei -> []."""
    if daten[:4] != b"\x7fELF" or len(daten) < ELF_KOPF or daten[4] != 2 or daten[5] != 1:
        return []
    ort, = struct.unpack_from("<Q", daten, 0x28)
    groesse, anzahl, namen = struct.unpack_from("<HHH", daten, 0x3A)
    zeilen = [struct.unpack_from("<II", daten, ort + i * groesse) for i in range(anzahl)]
    tab_ort, tab_groesse = struct.unpack_from("<QQ", daten, ort + namen * groesse + 24)
    tabelle = daten[tab_ort:tab_ort + tab_groesse]
    return [tabelle[n:tabelle.index(b"\0", n)].decode() for n, _ in zeilen[1:]]


def fehlersuche_in(daten: bytes) -> list:
    """Die Abschnitte der Bibliothek, die nur zur Fehlersuche dienen (FEHLERSUCHE)."""
    return [a for a in abschnitte(daten) if a.startswith(FEHLERSUCHE)]


def abi_aus_pfad(pfad: str):
    """Die Architektur (Namen wie in ARCHIVE) zu einem Pfad …/lib/<arm64|x86_64>/<Datei> der installierten App; sonst None."""
    treffer = re.search(r"/lib/(arm64|x86_64)/[^/]+$", pfad)
    return {"arm64": "arm64-v8a", "x86_64": "x86_64"}[treffer.group(1)] if treffer else None


def geladene_befunde(geladen: dict, apk: dict) -> list:
    """Vergleicht die Bibliotheken, die die laufende App geladen hat (am Gerät gelesen), mit denen der gebauten APK. Je Name {Name: Bytes}.
    -> Befunde als Text, leer, wenn beide vorhanden und gleich sind, libcrypto OPENSSL trägt und keine Fehlersuch-Teile bleiben."""
    befunde = []
    for name in sorted(BIBLIOTHEKEN["x86_64"]):
        if name not in geladen:
            befunde.append(f"{name} ist in der laufenden App nicht geladen")
        elif name not in apk:
            befunde.append(f"{name} fehlt in der APK")
        elif geladen[name] != apk[name]:
            befunde.append(f"{name} in der laufenden App ist nicht die der gebauten APK")
        elif name.startswith(MIT_FASSUNG) and version_in(geladen[name]) != OPENSSL:
            befunde.append(f"{name} trägt OpenSSL {version_in(geladen[name])}, erwartet {OPENSSL}")
        elif fehlersuche_in(geladen[name]):
            befunde.append(f"{name} hat noch Fehlersuch-Teile")
    return befunde


def sdk_ordner(lokal: str = LOKAL) -> str:
    """Das Android-SDK: ANDROID_HOME, ANDROID_SDK_ROOT, sdk.dir in local.properties, sonst der Ort ab Werk des Android-Studios."""
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(name):
            return os.environ[name]
    try:
        with open(lokal, encoding="utf-8") as f:
            for zeile in f:
                if zeile.startswith("sdk.dir="):
                    return re.sub(r"\\(.)", r"\1", zeile[len("sdk.dir="):].strip())    # Java-Properties schreiben \: und \\
    except OSError:
        pass
    return SDK_STANDARD


def strip_programm(sdk: str) -> str:
    """Pfad zu llvm-strip im neuesten NDK des SDK. Fehler: SystemExit, wenn kein NDK da ist (Bau ohne Ersatz wäre ein stiller Rückfall)."""
    ndk = os.path.join(sdk, "ndk")
    fassungen = sorted((v for v in os.listdir(ndk) if re.fullmatch(r"\d+(\.\d+)*", v)), key=lambda v: tuple(map(int, v.split(".")))) \
        if os.path.isdir(ndk) else []
    for fassung in reversed(fassungen):
        vorbau = os.path.join(ndk, fassung, "toolchains", "llvm", "prebuilt")
        for plattform in sorted(os.listdir(vorbau)) if os.path.isdir(vorbau) else []:
            for name in (STRIP_NAME + ".exe", STRIP_NAME):
                pfad = os.path.join(vorbau, plattform, "bin", name)
                if os.path.isfile(pfad):
                    return pfad
    sys.exit(f"Das NDK mit {STRIP_NAME} fehlt in {ndk}; ohne es lassen sich die Fehlersuch-Teile der OpenSSL-Bibliotheken nicht entfernen "
             f"(sdkmanager \"ndk;<Fassung>\"); Bau abgebrochen.")


def strip_alles(daten: bytes) -> bytes:
    """Entfernt die Fehlersuch-Teile wie Chaquopy (llvm-strip --strip-all aus dem NDK). Gleiche Eingabe, gleiche Ausgabe. Fehler: SystemExit."""
    # shortcut: Bytes der gestrippten Datei hängen von der NDK-Fassung ab, es gibt keine feste Summe danach; die geladene Bibliothek wird am Gerät gegen die APK verglichen (pruef_emulator.py openssl), bei Bedarf NDK-Fassung festschreiben.
    programm = strip_programm(sdk_ordner())
    with tempfile.TemporaryDirectory() as ordner:
        pfad = os.path.join(ordner, "bibliothek.so")
        _schreiben(pfad, daten)
        ergebnis = subprocess.run([programm, "--strip-all", pfad], capture_output=True, text=True)
        if ergebnis.returncode != 0:
            sys.exit(f"{STRIP_NAME} schlug fehl (Rückgabecode {ergebnis.returncode}); Bau abgebrochen.")
        with open(pfad, "rb") as f:
            return f.read()


def _schreiben(pfad: str, daten: bytes) -> None:
    """Schreibt eine Datei."""
    with open(pfad, "wb") as f:
        f.write(daten)


def _lesen(pfad: str) -> bytes:
    """Liest eine Datei."""
    with open(pfad, "rb") as f:
        return f.read()


def _pruefen_gestrippt(name: str, daten: bytes) -> None:
    """Bricht ab, wenn die Bibliothek (libcrypto) nicht 3.5.10 trägt oder eine der beiden noch Fehlersuch-Teile hat. Fehler: SystemExit."""
    if name.startswith(MIT_FASSUNG) and (v := version_in(daten)) != OPENSSL:
        sys.exit(f"{name} trägt nach dem Austausch OpenSSL {v}, erwartet {OPENSSL}; Bau abgebrochen.")
    if rest := fehlersuche_in(daten):
        sys.exit(f"{name} hat noch Fehlersuch-Teile ({', '.join(rest)}); Bau abgebrochen.")


def _abis_im_ordner(ordner: str) -> list:
    """Die Architekturen im jniLibs-Ordner; eine ohne Ersatz oder keine einzige bricht ab. Fehler: SystemExit."""
    abis = sorted(d for d in os.listdir(ordner) if os.path.isdir(os.path.join(ordner, d))) if os.path.isdir(ordner) else []
    if not abis:
        sys.exit(f"Keine Architektur in {ordner}; nichts zu ersetzen, Bau abgebrochen.")
    if fremde := [a for a in abis if a not in ARCHIVE]:
        sys.exit(f"Für {', '.join(fremde)} gibt es keine OpenSSL-Bibliotheken {OPENSSL}; kein Rückfall auf die Fassung von Chaquopy, Bau abgebrochen.")
    return abis


def _eine_ersetzen(pfad: str, neu: bytes) -> None:
    """Ersetzt eine Bibliothek von Chaquopy durch die gestrippte neue. Schon ersetzt (gleiche Bytes) bleibt. Fehler: SystemExit bei fehlender
    Datei, unlesbarer Fassung und bei Chaquopy-Fassung gleich oder neuer (dann den Ersatz streichen). Die Fassung liest nur libcrypto aus;
    libssl wird mit ihr getauscht (die Reihenfolge in BIBLIOTHEKEN stellt libcrypto zuerst, so bricht ein Ersatz-Streichen vor jedem Schreiben ab)."""
    name = os.path.basename(pfad)
    if not os.path.isfile(pfad):
        sys.exit(f"{pfad} fehlt im Ordner von Chaquopy; Bau abgebrochen.")
    alt = _lesen(pfad)
    if alt == neu:
        return
    gesehen = version_in(alt) if name == MIT_FASSUNG else None
    if name == MIT_FASSUNG and gesehen is None:
        sys.exit(f"In {pfad} steht keine lesbare OpenSSL-Fassung; Bau abgebrochen.")
    if gesehen and tuple(map(int, gesehen.split("."))) >= tuple(map(int, OPENSSL.split("."))):
        sys.exit(f"Chaquopy bringt {name} mit OpenSSL {gesehen} mit, gleich oder neuer als die feste Fassung {OPENSSL}: den Ersatz streichen "
                 f"(android_openssl.py, build.gradle, versionen.json) oder OPENSSL anheben; Bau abgebrochen.")
    _schreiben(pfad, neu)
    _pruefen_gestrippt(name, _lesen(pfad))
    if _lesen(pfad) == alt:
        sys.exit(f"{pfad} blieb unverändert; Bau abgebrochen.")


def ersetzen(ordner: str, strip=strip_alles) -> None:
    """Ersetzt in ordner/<Architektur>/ libssl_python.so und libcrypto_python.so durch die geprüften, gestrippten aus der Ablage.
    Ohne Netz, ohne Entpacken. Fehler: SystemExit (falsche Summe, fehlende Datei oder Archiv, neuere Fassung von Chaquopy, Ersatz ohne Wirkung)."""
    abis = _abis_im_ordner(ordner)
    neu = bibliotheken(abis)
    for abi in abis:
        for name, daten in neu[abi].items():
            gestrippt = strip(daten)
            _pruefen_gestrippt(f"{name} ({abi}) aus der Ablage", gestrippt)
            _eine_ersetzen(os.path.join(ordner, abi, name), gestrippt)
    print(f"OpenSSL {OPENSSL} in {', '.join(abis)} eingesetzt ({OPENSSL_QUELLE})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Aufruf: python -I android_openssl.py <Ordner build/python/jniLibs/<Bauart>>")
    ersetzen(sys.argv[1])
