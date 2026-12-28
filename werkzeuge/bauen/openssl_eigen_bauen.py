# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""OpenSSL 3.5.10 mit den Korrekturen für CVE-2026-120664 und CVE-2026-95690 selbst bauen (Bauwerkzeug, Entscheidung des Entwicklers
26.12.2026; gehört nicht zur App; liegt für andere Entwickler in der Weitergabe-Kopie). Grund: OpenSSL 3.5.11 war am 26.12.2026 nicht veröffentlicht, die Korrekturen
standen nur als Commits da. Sobald es amtliche fertige Dateien ab 3.5.11 gibt (cpython-bin-deps, cpython-android-source-deps), ersetzen sie
diesen Bau (ENTWICKLER, „OpenSSL der Windows-App“ und „OpenSSL der Android-App“).

Aufruf:  py -3.15 werkzeuge/bauen/openssl_eigen_bauen.py <schritt> <arbeitsordner> [--ohne-tests]
  eingaben  lädt Quelltext, Signatur, Schlüssel, Korrektur-Patches, Rezept von Android, NDK und Perl in <arbeitsordner>/eingaben (nur die festen
            Adressen aus EINGABEN, nur https) und prüft jede Datei gegen ihre SHA-256; den Quelltext zusätzlich per PGP gegen den Fingerabdruck von
            openssl-library.org. Alles, was schon dort liegt, wird nur geprüft.
  windows   baut libcrypto-3.dll und libssl-3.dll (x64) wie die amtlichen DLLs in cpython-bin-deps (Configure VC-WIN64A-masm no-uplink, nmake)
            mit Visual Studio und einem Perl aus den Eingaben; danach nmake test, außer mit --ohne-tests.
  android   baut libcrypto_python.so und libssl_python.so für arm64-v8a und x86_64 in WSL (openssl_android_bauen.sh, NDK r27c aus den Eingaben).
Ergebnis liegt in <arbeitsordner>/ergebnis/<schritt> mit einer Zeile je Datei (SHA-256). Der Arbeitsordner muss neu oder leer sein bzw. nur die
Eingaben enthalten; heruntergeladene Dateien sind fremde Daten, nichts daraus wird außerhalb des Baus ausgeführt (Perl und NDK als entpackte Fassung,
keine Installation im System). Rückgabe 0: gebaut, 1: Fehler (mit Meldung)."""
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import urllib.parse
import urllib.request
import zipfile

VERSION = "3.5.10"
# OpenSSL-Commits, die openssl-library.org bei den zwei Meldungen als Korrektur für 3.5.11 nennt (Zweig openssl-3.5)
KORREKTUREN = {"CVE-2026-120664": "7b8b76968ed09e0d9b9e4a920f269c4b639953f9", "CVE-2026-95690": "efa1372d949a1ceb61063aa4cd9fb89caeca1257"}
FINGERABDRUCK = "B146647E45A7B33947AB226B2A2C87D161692D40"      # Hauptschlüssel der Release-Signatur, so auf openssl-library.org/source/ genannt
REZEPT_STAND = "5521f2c16ee87dd7f9d081421351f675fac2ee45"        # Commit von beeware/cpython-android-source-deps (Tag openssl-3.5.10-0)
KORREKTUR_ENDUNG = ".patch"
ERLAUBTE_HOSTS = ("github.com", "openssl-library.org", "dl.google.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
                  "raw.githubusercontent.com")
_GITHUB = "https://github.com/openssl/openssl"
_REZEPT = f"https://raw.githubusercontent.com/beeware/cpython-android-source-deps/{REZEPT_STAND}"
# Name in <arbeitsordner>/eingaben -> (Adresse, SHA-256). Die Summen stammen aus den Dateien selbst (am 26.12.2026 geladen und gelesen), die
# Fassung des Quelltexts zusätzlich aus der PGP-Prüfung.
EINGABEN = {
    f"openssl-{VERSION}.tar.gz": (f"{_GITHUB}/releases/download/openssl-{VERSION}/openssl-{VERSION}.tar.gz",
                                  "809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03"),
    f"openssl-{VERSION}.tar.gz.asc": (f"{_GITHUB}/releases/download/openssl-{VERSION}/openssl-{VERSION}.tar.gz.asc", None),     # per PGP geprüft
    "pubkeys.asc": ("https://openssl-library.org/source/pubkeys.asc", None),                                                      # per Fingerabdruck geprüft
    f"{KORREKTUREN['CVE-2026-120664']}.patch": (f"{_GITHUB}/commit/{KORREKTUREN['CVE-2026-120664']}.patch",
                                                "2c2a48ed62307c0bddde95ee08f51b8becbd80cf54f42a602cc11a90a202bc7c"),
    f"{KORREKTUREN['CVE-2026-95690']}.patch": (f"{_GITHUB}/commit/{KORREKTUREN['CVE-2026-95690']}.patch",
                                               "507437f7344d6bcf6b4255c9e8d16f4799b0e75f205561f2881d042990d016ae"),
    "android-env.sh": (f"{_REZEPT}/android-env.sh", "d4fff46553ea2c8eb3dd4efdbd4b45dd53cb319e85bae2c5febfaf5a1f7b72f9"),
    "at_secure.patch": (f"{_REZEPT}/openssl/at_secure.patch", "12f302bf923a90cb0f0ed73a425952d84d02e5461aab6a043f3a30cb19be8dcf"),
    "configuration.patch": (f"{_REZEPT}/openssl/configuration.patch", "541f1360edbcbd3463f931174fe63e287513a2d728a4be9ebaaa77343bf8732e"),
    "soname-3.patch": (f"{_REZEPT}/openssl/soname-3.patch", "fca14d7d5e81d811f793ceae1c27e35367edf91b4b0cdf76b6d54bc084205e2d"),
    "android-ndk-r27c-linux.zip": ("https://dl.google.com/android/repository/android-ndk-r27c-linux.zip",
                                   "59c2f6dc96743b5daf5d1626684640b20a6bd2b1d85b13156b90333741bad5cc"),
    "strawberry-perl-portable.zip": ("https://github.com/StrawberryPerl/Perl-Dist-Strawberry/releases/download/SP_54231_64bit/"
                                     "strawberry-perl-5.42.3.1-64bit-portable.zip",
                                     "6a081a811781c30aca51dbc036afd93092af91e3297901f02c17043795a10690"),
}
EINGABEN_ORDNER = "eingaben"
ERGEBNIS_ORDNER = "ergebnis"
QUELLE_ORDNER = "quelle"
PERL_ORDNER = "perl"
VCVARS_UMGEBUNG = "OPENSSL_VCVARS"                                # Umgebungsvariable: Ort von vcvars64.bat (übersteuert den festen Ort)
VCVARS = os.environ.get(VCVARS_UMGEBUNG) or r"C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
WINDOWS_PLATTFORM = "VC-WIN64A-masm"
WINDOWS_OPTIONEN = ("no-uplink",)                                # mit Assembler (MASM): so sind die amtlichen DLLs in cpython-bin-deps gebaut (aesni_ steckt
                                                                 # darin), obwohl openssl.vcxproj no-asm nennt; maßgeblich ist die Datei
NDK_FASSUNG = "27.2.12479018"
WSL_NAME = "Ubuntu-24.04"
ANDROID_HOSTS = {"arm64-v8a": "aarch64-linux-android", "x86_64": "x86_64-linux-android"}
ANDROID_BIBLIOTHEKEN = ("libcrypto_python.so", "libssl_python.so")
ANDROID_SKRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "openssl_android_bauen.sh")
TEST_PARALLEL = 8                                                # Prüfläufe von OpenSSL gleichzeitig (HARNESS_JOBS)
TEST_ABBRUCH = 7200                                              # Sekunden: nmake test dauert eine Stunde und mehr nicht


def sha256(pfad: str) -> str:
    """SHA-256 einer Datei als Text."""
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def fehler(text: str) -> None:
    """Bricht mit Meldung ab (SystemExit mit Rückgabecode 1, die Meldung geht auf den Fehlerkanal)."""
    print(text, file=sys.stderr)
    raise SystemExit(1)


def adresse_pruefen(url: str) -> None:
    """Nur https und nur die Hosts aus ERLAUBTE_HOSTS; sonst Abbruch."""
    teile = urllib.parse.urlsplit(url)
    if teile.scheme != "https" or teile.hostname not in ERLAUBTE_HOSTS:
        fehler(f"Adresse nicht erlaubt: {url}")


def laden(url: str, ziel: str) -> None:
    """Lädt url nach ziel (nur erlaubte Adressen; Weiterleitungen der Hosts von GitHub und Google sind erlaubt, jede Weiterleitung wird geprüft)."""
    adresse_pruefen(url)

    class Pruefung(urllib.request.HTTPRedirectHandler):
        """Prüft jedes Weiterleitungsziel gegen die erlaubten Hosts."""
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            """Weiterleitung nur auf erlaubte Adressen."""
            adresse_pruefen(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    with urllib.request.build_opener(Pruefung()).open(url, timeout=600) as antwort, open(ziel, "wb") as f:
        shutil.copyfileobj(antwort, f)


def eingaben_holen(arbeit: str) -> str:
    """Alle Eingaben in <arbeit>/eingaben bereitstellen (fehlende laden) und gegen ihre SHA-256 prüfen, den Quelltext auch per PGP.
    -> der Ordner der Eingaben. Fehler: SystemExit bei falscher Summe oder Signatur."""
    ordner = os.path.join(arbeit, EINGABEN_ORDNER)
    os.makedirs(ordner, exist_ok=True)
    for name, (url, summe) in EINGABEN.items():
        pfad = os.path.join(ordner, name)
        if not os.path.isfile(pfad):
            laden(url, pfad)
        if summe and sha256(pfad) != summe:
            fehler(f"Prüfsumme von {name} stimmt nicht (erwartet SHA-256 {summe}, gelesen {sha256(pfad)}); Bau abgebrochen.")
    signatur_pruefen(ordner)
    return ordner


def signatur_pruefen(ordner: str) -> None:
    """Prüft die PGP-Signatur des Quelltexts mit einem frischen Schlüsselbund; gültig nur, wenn der Hauptschlüssel der Signatur genau FINGERABDRUCK
    ist (so steht er auf openssl-library.org). Fehler: SystemExit."""
    heim = os.path.join(ordner, "gnupg")
    shutil.rmtree(heim, ignore_errors=True)
    os.makedirs(heim)
    # relative Namen im Ordner: das gpg von Git für Windows (MSYS) versteht keine Pfade mit Laufwerksbuchstaben
    gpg = ["gpg", "--homedir", "gnupg", "--batch", "--no-tty"]
    try:
        subprocess.run(gpg + ["--import", "pubkeys.asc"], cwd=ordner, capture_output=True, check=True, timeout=120)
        ergebnis = subprocess.run(gpg + ["--status-fd", "1", "--verify", f"openssl-{VERSION}.tar.gz.asc", f"openssl-{VERSION}.tar.gz"],
                                  cwd=ordner, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)   # Namen im Status sind nicht immer UTF-8
    except (OSError, subprocess.SubprocessError) as problem:
        fehler(f"gpg nicht nutzbar ({type(problem).__name__}); Signatur nicht geprüft, Bau abgebrochen.")
    finally:
        gpg_beenden(ordner)
    gueltig = re.search(r"^\[GNUPG:\] VALIDSIG \S+ .*? (\w{40})$", ergebnis.stdout, re.M)
    if ergebnis.returncode != 0 or not gueltig or gueltig.group(1).upper() != FINGERABDRUCK:
        fehler(f"PGP-Signatur des Quelltexts ungültig oder nicht vom erwarteten Schlüssel ({FINGERABDRUCK}); Bau abgebrochen.")


def gpg_beenden(ordner: str) -> None:
    """Beendet den gpg-Agenten, den die Prüfung gestartet hat (er bliebe sonst stehen und hielte den Schlüsselbund offen). Ein Fehler hier
    ändert das Ergebnis der Prüfung nicht."""
    try:
        subprocess.run(["gpgconf", "--homedir", "gnupg", "--kill", "all"], cwd=ordner, capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def leer_machen(ordner: str) -> None:
    """Legt den Ordner neu und leer an (ein vorhandener Bau-Ordner wird verworfen; nur unterhalb des Arbeitsordners, vom Aufrufer gewählt)."""
    shutil.rmtree(ordner, ignore_errors=True)
    os.makedirs(ordner)


def blobs_pruefen(patch: str, quelle: str) -> list:
    """Vergleicht jede Datei, die der Patch ändert (Zeile „index alt..neu“), mit dem Git-Blob „neu“ aus dem Commit. Ausgenommen sind CHANGES.md (wird
    nicht eingespielt) und alles unter test/ (die Patches wurden gegen den Zweig 3.5 geschrieben, die Testdateien in 3.5.10 sind älter und
    nehmen sie nur mit Versatz an). -> Pfade, deren Inhalt nicht dem Commit entspricht (leer = der Code ist genau der des Commits)."""
    with open(patch, encoding="utf-8") as f:
        text = f.read()
    abweichend = []
    for pfad, neu in re.findall(r"^diff --git a/(\S+) b/\S+\nindex [0-9a-f]+\.\.([0-9a-f]+)", text, re.M):
        if pfad == "CHANGES.md" or pfad.startswith("test/"):
            continue
        with open(os.path.join(quelle, pfad), "rb") as f:
            daten = f.read()
        if not hashlib.sha1(b"blob %d\x00" % len(daten) + daten).hexdigest().startswith(neu):
            abweichend.append(pfad)
    return abweichend


def quelle_vorbereiten(eingaben: str, ziel: str, korrekturen: bool = True) -> str:
    """Quelltext entpacken (tar) und die Korrektur-Patches einspielen (git apply ohne Zeilenende-Umwandlung, ohne CHANGES.md: nur Text, passt nicht auf 3.5.10).
    -> Ordner des Quelltexts. korrekturen=False ergibt den Vergleichsbau ohne Korrekturen. Fehler: SystemExit."""
    leer_machen(ziel)
    subprocess.run(["tar", "-xzf", os.path.join(eingaben, f"openssl-{VERSION}.tar.gz"), "-C", ziel], check=True, timeout=600)
    quelle = os.path.join(ziel, f"openssl-{VERSION}")
    for commit in KORREKTUREN.values() if korrekturen else ():
        ergebnis = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--exclude=CHANGES.md", os.path.join(eingaben, commit + KORREKTUR_ENDUNG)], cwd=quelle,
                                  capture_output=True, text=True, timeout=120)
        if ergebnis.returncode != 0:
            fehler(f"Korrektur {commit} lässt sich nicht einspielen: {ergebnis.stderr.strip()[:300]}")
        if abweichend := blobs_pruefen(os.path.join(eingaben, commit + KORREKTUR_ENDUNG), quelle):
            fehler(f"Nach der Korrektur {commit} stimmt der Inhalt nicht mit dem Commit überein: {', '.join(abweichend)}")
    return quelle


def perl_bereitstellen(eingaben: str, arbeit: str) -> str:
    """Perl (Strawberry, portabel) aus den Eingaben entpacken, ohne Installation. -> Ordner mit perl.exe. Fehler: SystemExit, wenn perl.exe fehlt."""
    ziel = os.path.join(arbeit, PERL_ORDNER)
    leer_machen(ziel)
    with zipfile.ZipFile(os.path.join(eingaben, "strawberry-perl-portable.zip")) as z:
        z.extractall(ziel)
    perl = os.path.join(ziel, "perl", "bin")
    if not os.path.isfile(os.path.join(perl, "perl.exe")):
        fehler(f"perl.exe fehlt in {perl}")
    return perl


def windows_befehle(quelle: str, bau: str, perl: str, tests: bool) -> str:
    """Inhalt der .bat-Datei für den Windows-Bau: Visual-Studio-Umgebung, Perl vorn im Suchpfad (ohne den mitgelieferten gcc), Configure und
    nmake (wie CPython), danach nmake test. Jeder Schritt bricht bei einem Fehler mit eigenem Rückgabecode ab."""
    zeilen = ["@echo off", f'call "{VCVARS}" || exit /b 1', f"set PATH={perl};%PATH%", f"set HARNESS_JOBS={TEST_PARALLEL}", f'mkdir "{bau}"', f'cd /D "{bau}"',
              f'perl "{quelle}\\Configure" {WINDOWS_PLATTFORM} {" ".join(WINDOWS_OPTIONEN)} || exit /b 2', "nmake || exit /b 3"]
    if tests:
        zeilen.append("nmake test || exit /b 4")
    return "\r\n".join(zeilen + ["echo BAU-FERTIG", ""])


def windows_bauen(arbeit: str, tests: bool = True) -> list:
    """Baut die OpenSSL-DLLs für Windows x64 und legt sie in <arbeit>/ergebnis/windows. -> Liste der Ergebnisdateien. Fehler: SystemExit (auch wenn Visual Studio fehlt, vor jedem Schritt)."""
    if not os.path.isfile(VCVARS):
        fehler(f"Visual Studio (Build Tools mit C++) fehlt: {VCVARS} nicht gefunden (Ort mit {VCVARS_UMGEBUNG} setzen); Bau abgebrochen.")
    eingaben = eingaben_holen(arbeit)
    perl = perl_bereitstellen(eingaben, arbeit)
    quelle = quelle_vorbereiten(eingaben, os.path.join(arbeit, QUELLE_ORDNER, "windows"))
    bau = os.path.join(arbeit, "bau", "windows")
    shutil.rmtree(bau, ignore_errors=True)                 # die Bat-Datei legt ihn neu an (mkdir)
    os.makedirs(os.path.dirname(bau), exist_ok=True)
    skript = os.path.join(arbeit, "windows-bauen.bat")
    with open(skript, "w", newline="") as f:
        f.write(windows_befehle(quelle, bau, perl, tests))
    ergebnis = subprocess.run(["cmd", "/c", skript], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TEST_ABBRUCH * 2)
    print(ergebnis.stdout[-3000:])
    if ergebnis.returncode != 0:
        fehler(f"Windows-Bau scheitert mit Rückgabecode {ergebnis.returncode} (1 Umgebung, 2 Configure, 3 nmake, 4 nmake test).")
    return ergebnis_ablegen(arbeit, "windows", [os.path.join(bau, n) for n in sorted(os.listdir(bau)) if re.fullmatch(r"lib(crypto|ssl)-3\.dll", n)])


def ergebnis_ablegen(arbeit: str, name: str, dateien: list) -> list:
    """Kopiert die Dateien nach <arbeit>/ergebnis/<name> und schreibt SHA-256 je Datei nach summen.txt. -> die Zeilen „<Summe> <Name>“."""
    ziel = os.path.join(arbeit, ERGEBNIS_ORDNER, name)
    leer_machen(ziel)
    zeilen = []
    for pfad in dateien:
        shutil.copy2(pfad, ziel)
        zeilen.append(f"{sha256(os.path.join(ziel, os.path.basename(pfad)))} {os.path.basename(pfad)}")
    with open(os.path.join(ziel, "summen.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(zeilen) + "\n")
    print("\n".join(zeilen))
    return zeilen


def wsl_pfad(pfad: str) -> str:
    """Windows-Pfad als Pfad in WSL (wslpath; mit Schrägstrichen, weil wsl.exe Rückwärtsstriche verschluckt)."""
    return subprocess.run(["wsl", "-d", WSL_NAME, "--", "wslpath", "-a", pfad.replace("\\", "/")], capture_output=True, text=True, check=True,
                          timeout=60).stdout.strip()


def android_skript(eingaben: str, host: str) -> str:
    """Text eines Shell-Skripts für WSL (LF): NDK einmal entpacken, dann openssl_android_bauen.sh für einen Host; der Bau liegt im Linux-Dateisystem
    von WSL. Als Datei statt als Befehlszeile, weil wsl.exe Anführungszeichen und $ der Zeile selbst auswertet."""
    korrekturen = " ".join(c + KORREKTUR_ENDUNG for c in KORREKTUREN.values())
    ndk = f"$HOME/android-sdk/ndk/{NDK_FASSUNG}"
    eingaben = shlex.quote(eingaben)
    zeilen = ["set -eu",
              f"[ -d {ndk} ] || (mkdir -p $HOME/android-sdk/ndk && cd $HOME/android-sdk/ndk && unzip -q {eingaben}/android-ndk-r27c-linux.zip "
              f"&& mv android-ndk-r27c {NDK_FASSUNG})",
              f"rm -rf $HOME/openssl-bau-{host}",
              "export ANDROID_HOME=$HOME/android-sdk",
              f"export OPENSSL_KORREKTUREN='{korrekturen}'",
              f"bash {shlex.quote(wsl_pfad(ANDROID_SKRIPT))} {eingaben} $HOME/openssl-bau-{host} {host}"]
    return "\n".join(zeilen)


def wsl_ausfuehren(skript: str, arbeit: str, name: str) -> subprocess.CompletedProcess:
    """Schreibt das Skript (LF) nach <arbeit>/<name> und führt es in WSL mit bash aus."""
    pfad = os.path.join(arbeit, name)
    with open(pfad, "w", newline="\n", encoding="utf-8") as f:
        f.write(skript + "\n")
    return subprocess.run(["wsl", "-d", WSL_NAME, "--", "bash", wsl_pfad(pfad)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=TEST_ABBRUCH)


def android_bauen(arbeit: str) -> list:
    """Baut die OpenSSL-Bibliotheken für Android (arm64-v8a, x86_64) in WSL und legt die Archive in <arbeit>/ergebnis/android.
    -> Zeilen „<Summe> <Archiv>“. Fehler: SystemExit."""
    eingaben = wsl_pfad(eingaben_holen(arbeit))
    ziel = os.path.join(arbeit, "bau", "android")
    leer_machen(ziel)
    archive = []
    for host in ANDROID_HOSTS.values():
        archiv = f"openssl-{VERSION}-{host}.tar.gz"
        ergebnis = wsl_ausfuehren(android_skript(eingaben, host) + f"\ncp $HOME/openssl-bau-{host}/{archiv} {wsl_pfad(ziel)}/", arbeit, f"android-bauen-{host}.sh")
        print(ergebnis.stdout[-1500:])
        if ergebnis.returncode != 0:
            fehler(f"Android-Bau für {host} scheitert mit Rückgabecode {ergebnis.returncode}: {ergebnis.stderr.strip()[-400:]}")
        archive.append(os.path.join(ziel, archiv))
    return ergebnis_ablegen(arbeit, "android", archive)


def main(argv=None) -> int:
    """Einstieg: <schritt> <arbeitsordner> [--ohne-tests]. -> 0 gebaut, 1 Fehler (Aufruf falsch oder Bau gescheitert)."""
    argumente = sys.argv[1:] if argv is None else list(argv)
    tests = "--ohne-tests" not in argumente
    argumente = [a for a in argumente if a != "--ohne-tests"]
    schritte = {"eingaben": lambda a: eingaben_holen(a), "windows": lambda a: windows_bauen(a, tests), "android": android_bauen}
    if len(argumente) != 2 or argumente[0] not in schritte:
        print(__doc__.split("Ergebnis liegt")[0].split("Aufruf:", 1)[1].strip())
        return 1
    try:
        schritte[argumente[0]](os.path.abspath(argumente[1]))
    except SystemExit as ende:
        return 1 if ende.code else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
