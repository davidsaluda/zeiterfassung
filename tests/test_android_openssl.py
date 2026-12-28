# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""OpenSSL 3.5.10 in der Android-Fassung (Entscheidung des Entwicklers 26.12.2026): Die Bibliotheken libssl_python.so und libcrypto_python.so
kommen fertig gebaut aus cpython-android-source-deps und ersetzen beim Bau die aus dem Chaquopy-Target. Geprüft werden Summen, Abbruchfälle
(falsche Summe, fehlende Datei, neuere oder gleiche Fassung von Chaquopy, unveränderte Bibliothek) und die Verdrahtung im Bau; alles mit
erfundenen Dateien, ohne Netz und ohne Android-Werkzeuge."""
import hashlib
import importlib.util
import io
import os
import shutil
import struct
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUELLPROJEKT = os.path.isfile(os.path.join(WURZEL, "werkzeuge", "bauen", "versionen.json"))     # die Kopie für andere hat Versionsliste und Weitergabe-Bau nicht
NUR_QUELLE = "nur im Quellprojekt (Versionsliste und Weitergabe-Bau kommen nicht in die Kopie)"


def modul_laden():
    """Lädt android_openssl.py frisch aus dem Projektordner (werkzeuge liegt nicht auf dem Suchpfad der Tests)."""
    spec = importlib.util.spec_from_file_location("android_openssl_test", os.path.join(WURZEL, "werkzeuge/bauen/android_openssl.py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def elf(version, abschnitte=(".text", ".dynsym")) -> bytes:
    """Eine erfundene, minimale ELF64-Datei (little endian) mit den genannten Abschnitten und der Zeichenkette „OpenSSL <version>“;
    ohne Fassung (None) ein Text ohne sie, wie in libssl_python.so."""
    namen = [""] + list(abschnitte) + [".shstrtab"]
    tabelle = b"\0".join(n.encode() for n in namen) + b"\0"
    inhalt = f"OpenSSL {version} 1 Jan 2026".encode() if version else b"ohne Fassung"
    kopf = 64
    tab_ort = kopf + len(inhalt)
    shdr_ort = tab_ort + len(tabelle)
    header = b"\x7fELF" + bytes([2, 1, 1]) + bytes(9) + struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 0, shdr_ort, 0, 64, 0, 0, 64, len(namen), len(namen) - 1)
    abschnitt = b""
    name_ort = 0
    for n in namen:
        art = 0 if n == "" else (3 if n == ".shstrtab" else 1)
        ort, groesse = (tab_ort, len(tabelle)) if n == ".shstrtab" else (kopf, len(inhalt))
        abschnitt += struct.pack("<IIQQQQIIQQ", name_ort, art, 0, 0, ort, groesse, 0, 0, 1, 0)
        name_ort += len(n) + 1
    return header + inhalt + tabelle + abschnitt


def archiv(bibliotheken: dict) -> bytes:
    """Ein erfundenes tar.gz mit lib/<Name> je Eintrag, dazu eine Datei, die niemand braucht."""
    roh = io.BytesIO()
    with tarfile.open(fileobj=roh, mode="w:gz") as t:
        for name, daten in {**bibliotheken, "bin/openssl": b"nicht gebraucht"}.items():
            info = tarfile.TarInfo(("" if name.startswith("bin/") else "lib/") + name)
            info.size = len(daten)
            t.addfile(info, io.BytesIO(daten))
    return roh.getvalue()


def summe(daten: bytes) -> str:
    """SHA-256 als Text."""
    return hashlib.sha256(daten).hexdigest()


class Festwerte(unittest.TestCase):
    """Fassung, Herkunft und Summen stehen fest im Bauskript; der Auftrag nennt die Summen der Archive."""

    def setUp(self):
        """Bauskript laden."""
        self.m = modul_laden()

    def test_fassung_und_herkunft(self):
        """3.5.10 mit den zwei Korrekturen, aus dem eigenen Bau (openssl_eigen_bauen.py): Fassung in der Bibliothek bleibt 3.5.10."""
        self.assertEqual(self.m.OPENSSL, "3.5.10")
        self.assertIn("openssl_eigen_bauen.py", self.m.OPENSSL_QUELLE)
        self.assertEqual(self.m.KORREKTUREN, ("CVE-2026-120664", "CVE-2026-95690"))

    def test_summen_der_archive(self):
        """Beide Archive des eigenen Baus mit ihrer SHA-256 (nicht die der amtlichen 3.5.10-0-Archive)."""
        self.assertEqual(self.m.ARCHIVE["arm64-v8a"], ("openssl-3.5.10-aarch64-linux-android.tar.gz",
                         "853bc857948c198d3a7918cb2a035d99660e78a0cd13a9b692a9c76671b3e6e3"))
        self.assertEqual(self.m.ARCHIVE["x86_64"], ("openssl-3.5.10-x86_64-linux-android.tar.gz",
                         "4a43b17613109aa3bd9416e8ef6288bd5044b1af5dc57799f98b2c112e8ea636"))

    def test_summen_je_bibliothek(self):
        """Je Architektur beide Bibliotheken mit fester SHA-256 (64 Hex-Zeichen)."""
        for abi in ("arm64-v8a", "x86_64"):
            self.assertEqual(sorted(self.m.BIBLIOTHEKEN[abi]), ["libcrypto_python.so", "libssl_python.so"])
            for s in self.m.BIBLIOTHEKEN[abi].values():
                self.assertRegex(s, r"^[0-9a-f]{64}$")


class Ablage(unittest.TestCase):
    """Die Archive liegen außerhalb des Git; der Bau lädt nichts."""

    def setUp(self):
        """Bauskript laden, eine leere Ablage anlegen und die Summen auf erfundene Dateien umstellen."""
        self.m = modul_laden()
        self.ablage = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ablage, True)
        self.libs = {abi: {"libcrypto_python.so": elf("3.5.10", (".text", ".rodata")), "libssl_python.so": elf(None, (".text", ".data"))}
                     for abi in ("arm64-v8a", "x86_64")}
        self.archive = {abi: archiv(self.libs[abi]) for abi in self.libs}
        for abi, (name, _) in list(self.m.ARCHIVE.items()):
            self.setzen("ARCHIVE", {**self.m.ARCHIVE, abi: (name, summe(self.archive[abi]))})
        self.setzen("BIBLIOTHEKEN", {abi: {n: summe(d) for n, d in l.items()} for abi, l in self.libs.items()})
        umgebung = mock.patch.dict(os.environ, {self.m.OPENSSL_ORT: self.ablage})
        umgebung.start()
        self.addCleanup(umgebung.stop)

    def setzen(self, name, wert):
        """Ersetzt eine Konstante des Bauskripts für die Dauer des Tests."""
        p = mock.patch.object(self.m, name, wert)
        p.start()
        self.addCleanup(p.stop)

    def ablegen(self, abi, daten=None):
        """Legt das Archiv der Architektur in die Ablage (auf Wunsch mit anderem Inhalt)."""
        with open(os.path.join(self.ablage, self.m.ARCHIVE[abi][0]), "wb") as f:
            f.write(self.archive[abi] if daten is None else daten)

    def test_umgebungsvariable_uebersteuert(self):
        """OPENSSL_ANDROID_ORT nennt die einzige Ablage."""
        self.assertEqual(self.m.ablagen(), [self.ablage])

    def test_ohne_variable_arbeitskopie_und_hauptkopie(self):
        """Ohne Variable: build/openssl-android-<Fassung>-korr dieser Arbeitskopie, dann der Hauptarbeitskopie (neben dem gemeinsamen Git-Ordner)."""
        haupt = os.path.join(self.ablage, "haupt")
        with mock.patch.dict(os.environ, {self.m.OPENSSL_ORT: ""}), mock.patch.object(self.m, "git_gemeinsam", return_value=os.path.join(haupt, ".git")):
            orte = self.m.ablagen()
        self.assertEqual(orte, [os.path.join(self.m.QUELLE, "build", "openssl-android-3.5.10-korr"), os.path.join(haupt, "build", "openssl-android-3.5.10-korr")])

    def test_fehlendes_archiv_bricht_ab(self):
        """Fehlt ein Archiv, nennt die Meldung Ablage, Variable, Quelle und Summe; nichts wird geladen."""
        self.ablegen("arm64-v8a")
        with self.assertRaises(SystemExit) as f:
            self.m.bibliotheken(["arm64-v8a", "x86_64"])
        text = str(f.exception)
        for teil in (self.ablage, self.m.OPENSSL_ORT, self.m.OPENSSL_QUELLE, self.m.ARCHIVE["x86_64"][0], self.m.ARCHIVE["x86_64"][1]):
            self.assertIn(teil, text)

    def test_falsche_summe_des_archivs_bricht_ab(self):
        """Ein Archiv mit anderer SHA-256 wird nie geöffnet."""
        self.ablegen("arm64-v8a", daten=self.archive["arm64-v8a"] + b"x")
        with self.assertRaises(SystemExit) as f:
            self.m.bibliotheken(["arm64-v8a"])
        self.assertIn("Prüfsumme", str(f.exception))

    def test_falsche_summe_der_bibliothek_bricht_ab(self):
        """Stimmt das Archiv, aber nicht die Bibliothek darin, bricht der Bau ab."""
        self.setzen("BIBLIOTHEKEN", {"arm64-v8a": {"libcrypto_python.so": "0" * 64, "libssl_python.so": summe(self.libs["arm64-v8a"]["libssl_python.so"])}})
        self.ablegen("arm64-v8a")
        with self.assertRaises(SystemExit) as f:
            self.m.bibliotheken(["arm64-v8a"])
        self.assertIn("libcrypto_python.so", str(f.exception))

    def test_bibliothek_fehlt_im_archiv(self):
        """Ein Archiv ohne libssl_python.so bricht ab."""
        kaputt = archiv({"libcrypto_python.so": self.libs["arm64-v8a"]["libcrypto_python.so"]})
        self.setzen("ARCHIVE", {**self.m.ARCHIVE, "arm64-v8a": (self.m.ARCHIVE["arm64-v8a"][0], summe(kaputt))})
        self.ablegen("arm64-v8a", daten=kaputt)
        with self.assertRaises(SystemExit) as f:
            self.m.bibliotheken(["arm64-v8a"])
        self.assertIn("libssl_python.so", str(f.exception))

    def test_gute_archive_liefern_die_bibliotheken(self):
        """Stimmen alle Summen, kommen die Bytes beider Bibliotheken je Architektur zurück."""
        for abi in self.libs:
            self.ablegen(abi)
        self.assertEqual(self.m.bibliotheken(list(self.libs)), self.libs)


class Ersetzen(unittest.TestCase):
    """Der Austausch im Ordner build/python/jniLibs/<Bauart> von Chaquopy."""

    def setUp(self):
        """Bauskript laden, Ablage mit erfundenen Archiven, ein jniLibs-Ordner mit „Chaquopy“-Bibliotheken (3.5.9)."""
        self.m = modul_laden()
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.neu = {abi: {"libcrypto_python.so": elf("3.5.10", (".text", ".symtab", ".debug_info")),
                          "libssl_python.so": elf(None, (".text", ".symtab"))} for abi in ("arm64-v8a", "x86_64")}
        for abi, (name, _) in list(self.m.ARCHIVE.items()):
            with open(os.path.join(self.ordner, name), "wb") as f:
                f.write(archiv(self.neu[abi]))
            self.setzen("ARCHIVE", {**self.m.ARCHIVE, abi: (name, summe(archiv(self.neu[abi])))})
        self.setzen("BIBLIOTHEKEN", {abi: {n: summe(d) for n, d in l.items()} for abi, l in self.neu.items()})
        umgebung = mock.patch.dict(os.environ, {self.m.OPENSSL_ORT: self.ordner})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.libs = os.path.join(self.ordner, "jniLibs")
        self.alt = {"libcrypto_python.so": elf("3.5.9"), "libssl_python.so": elf(None, (".text", ".symtab")),
                    "libcrypto_chaquopy.so": b"stumpf-c", "libssl_chaquopy.so": b"stumpf-s"}
        for abi in self.neu:
            self.schreiben(abi, self.alt)

    def setzen(self, name, wert):
        """Ersetzt eine Konstante des Bauskripts für die Dauer des Tests."""
        p = mock.patch.object(self.m, name, wert)
        p.start()
        self.addCleanup(p.stop)

    def schreiben(self, abi, dateien):
        """Legt Dateien {Name: Bytes} in jniLibs/<abi>."""
        os.makedirs(os.path.join(self.libs, abi), exist_ok=True)
        for name, daten in dateien.items():
            with open(os.path.join(self.libs, abi, name), "wb") as f:
                f.write(daten)

    def lesen(self, abi, name):
        """Bytes einer Datei in jniLibs/<abi>."""
        with open(os.path.join(self.libs, abi, name), "rb") as f:
            return f.read()

    def ersetzen(self):
        """Ersetzt mit einem Strip-Ersatz, der .symtab und .debug_* aus der erfundenen ELF-Datei nimmt."""
        return self.m.ersetzen(self.libs, strip=lambda d: elf(self.m.version_in(d), (".text",)))

    def test_ersetzt_beide_architekturen(self):
        """Beide Bibliotheken je Architektur tragen danach 3.5.10 ohne Fehlersuch-Abschnitte; die Stümpfe bleiben unberührt."""
        self.ersetzen()
        for abi in self.neu:
            for name in ("libcrypto_python.so", "libssl_python.so"):
                daten = self.lesen(abi, name)
                self.assertEqual(self.m.version_in(daten), "3.5.10" if name == "libcrypto_python.so" else None)
                self.assertEqual(self.m.abschnitte(daten), [".text", ".shstrtab"])
            self.assertEqual(self.lesen(abi, "libssl_chaquopy.so"), b"stumpf-s")

    def test_zweiter_lauf_aendert_nichts(self):
        """Ist schon ersetzt (Aufgabe lief schon), bleibt es bei einer Meldung: kein Abbruch, gleiche Bytes."""
        self.ersetzen()
        vorher = self.lesen("x86_64", "libcrypto_python.so")
        self.ersetzen()
        self.assertEqual(self.lesen("x86_64", "libcrypto_python.so"), vorher)

    def test_nur_vorhandene_architekturen(self):
        """Gibt es nur arm64-v8a (Handy-Bau), wird nur diese ersetzt; x86_64 wird nicht verlangt."""
        shutil.rmtree(os.path.join(self.libs, "x86_64"))
        self.ersetzen()
        self.assertFalse(os.path.exists(os.path.join(self.libs, "x86_64")))

    def test_fremde_architektur_bricht_ab(self):
        """Eine Architektur ohne Ersatz (armeabi-v7a) bricht ab: kein stiller Rückfall auf 3.5.9."""
        self.schreiben("armeabi-v7a", self.alt)
        with self.assertRaises(SystemExit) as f:
            self.ersetzen()
        self.assertIn("armeabi-v7a", str(f.exception))

    def test_ohne_architektur_bricht_ab(self):
        """Ein leerer Ordner bricht ab, statt nichts zu tun."""
        shutil.rmtree(self.libs)
        os.makedirs(self.libs)
        with self.assertRaises(SystemExit):
            self.ersetzen()

    def test_fehlende_datei_bricht_ab(self):
        """Fehlt libssl_python.so im Ordner von Chaquopy, bricht der Bau ab."""
        os.remove(os.path.join(self.libs, "arm64-v8a", "libssl_python.so"))
        with self.assertRaises(SystemExit) as f:
            self.ersetzen()
        self.assertIn("libssl_python.so", str(f.exception))

    def test_gleiche_fassung_von_chaquopy_bricht_ab(self):
        """Bringt Chaquopy schon 3.5.10 mit, soll der Ersatz gestrichen werden; der Bau bricht mit diesem Hinweis ab."""
        self.schreiben("arm64-v8a", {"libcrypto_python.so": elf("3.5.10", (".text", ".dynsym"))})
        with self.assertRaises(SystemExit) as f:
            self.ersetzen()
        self.assertIn("streichen", str(f.exception))

    def test_neuere_fassung_von_chaquopy_bricht_ab(self):
        """Eine neuere Fassung von Chaquopy (3.5.11) darf nie still durch die ältere verdrängt werden."""
        self.schreiben("x86_64", {"libcrypto_python.so": elf("3.5.11")})
        with self.assertRaises(SystemExit) as f:
            self.ersetzen()
        self.assertIn("3.5.11", str(f.exception))

    def test_unbekannte_bibliothek_bricht_ab(self):
        """Ohne lesbare OpenSSL-Fassung in der vorhandenen Datei bricht der Bau ab."""
        self.schreiben("arm64-v8a", {"libcrypto_python.so": b"kein ELF"})
        with self.assertRaises(SystemExit):
            self.ersetzen()

    def test_gleiche_libssl_wird_getauscht(self):
        """libssl_python.so trägt keine Fassung im Text: Sie wird mit libcrypto getauscht, nie einzeln (alt und neu unterscheiden sich in den Bytes)."""
        self.ersetzen()
        self.assertNotEqual(self.lesen("arm64-v8a", "libssl_python.so"), self.alt["libssl_python.so"])

    def test_unveraenderte_bibliothek_bricht_ab(self):
        """Bleibt nach dem Schreiben die alte Fassung stehen (Schreiben ohne Wirkung), bricht die Nachprüfung ab."""
        with mock.patch.object(self.m, "_schreiben", lambda pfad, daten: None):
            with self.assertRaises(SystemExit) as f:
                self.ersetzen()
        self.assertIn("3.5.9", str(f.exception))

    def test_strip_ohne_wirkung_bricht_ab(self):
        """Bleiben Fehlersuch-Abschnitte (.symtab, .debug_*) stehen, bricht die Nachprüfung ab."""
        with self.assertRaises(SystemExit) as f:
            self.m.ersetzen(self.libs, strip=lambda d: d)
        self.assertIn(".symtab", str(f.exception))


class GeladeneBibliotheken(unittest.TestCase):
    """Prüfung am Gerät: Die Bibliotheken, die die laufende App wirklich geladen hat, müssen die der gebauten APK sein."""

    def setUp(self):
        """Bauskript laden."""
        self.m = modul_laden()
        self.apk = {"libcrypto_python.so": elf("3.5.10", (".text",)), "libssl_python.so": elf(None, (".text",))}

    def test_gleich_ist_ohne_befund(self):
        """Gleiche Bytes wie in der APK, 3.5.10 und keine Fehlersuch-Teile: kein Befund."""
        self.assertEqual(self.m.geladene_befunde(dict(self.apk), self.apk), [])

    def test_andere_bytes_sind_ein_befund(self):
        """Eine geladene Bibliothek, die nicht die der APK ist, wird genannt."""
        geladen = {**self.apk, "libssl_python.so": elf(None, (".text", ".data"))}
        befunde = self.m.geladene_befunde(geladen, self.apk)
        self.assertEqual(len(befunde), 1)
        self.assertIn("libssl_python.so", befunde[0])

    def test_alte_fassung_ist_ein_befund(self):
        """Trägt die geladene libcrypto 3.5.9, ist das ein Befund, auch wenn APK und Gerät übereinstimmen."""
        alt = {**self.apk, "libcrypto_python.so": elf("3.5.9", (".text",))}
        self.assertIn("3.5.9", " ".join(self.m.geladene_befunde(dict(alt), alt)))

    def test_architektur_aus_dem_pfad(self):
        """Android legt die Bibliotheken unter lib/arm64 oder lib/x86_64 ab; die APK nennt sie arm64-v8a und x86_64 (läuft die ARM-APK im
        x86_64-Emulator, gilt die Architektur der geladenen Bibliothek, nicht die des Geräts). Unbekanntes: None."""
        basis = "/data/app/~~x==/de.zeiterfassung.app-y==/lib/"
        self.assertEqual(self.m.abi_aus_pfad(basis + "arm64/libcrypto_python.so"), "arm64-v8a")
        self.assertEqual(self.m.abi_aus_pfad(basis + "x86_64/libssl_python.so"), "x86_64")
        self.assertIsNone(self.m.abi_aus_pfad(basis + "arm/libssl_python.so"))
        self.assertIsNone(self.m.abi_aus_pfad("/system/lib64/libcrypto.so"))

    def test_fehlende_bibliothek_ist_ein_befund(self):
        """Fehlt eine der beiden unter den geladenen Bibliotheken, heißt das: nicht geladen."""
        befunde = self.m.geladene_befunde({"libcrypto_python.so": self.apk["libcrypto_python.so"]}, self.apk)
        self.assertIn("libssl_python.so", " ".join(befunde))


@unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
class PruefBefehl(unittest.TestCase):
    """`pruef_emulator.openssl_pruefen` mit erfundener APK und erfundenen Geräte-Bibliotheken (ohne adb)."""

    def setUp(self):
        """pruef_emulator laden, eine kleine APK mit lib/arm64-v8a schreiben."""
        spec = importlib.util.spec_from_file_location("pruef_emulator_test", os.path.join(WURZEL, "werkzeuge/pruefen/pruef_emulator.py"))
        self.pe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.pe)
        self.lib = {"libcrypto_python.so": elf("3.5.10", (".text",)), "libssl_python.so": elf(None, (".text",))}
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, ignore_errors=True)
        self.apk = os.path.join(ordner, "a.apk")
        with zipfile.ZipFile(self.apk, "w") as z:
            for n, d in self.lib.items():
                z.writestr(f"lib/arm64-v8a/{n}", d)

    def _lauf(self, geladen, abi="arm64-v8a"):
        """openssl_pruefen mit vorgegebenen geladenen Bibliotheken; -> (Rückgabe, Ausgabe)."""
        with mock.patch.object(self.pe, "geladene_bibliotheken", return_value=(geladen, abi)), mock.patch("builtins.print") as p:
            rc = self.pe.openssl_pruefen(self.apk)
        return rc, " ".join(str(a[0]) for a in p.call_args_list)

    def test_gleich_ist_gut(self):
        """Geladen = APK: Rückgabe 0, Ausgabe nennt die Fassung."""
        rc, aus = self._lauf(dict(self.lib))
        self.assertEqual(rc, 0)
        self.assertIn("3.5.10", aus)

    def test_abweichung_ist_befund(self):
        """Eine andere (alte) Bibliothek am Gerät: Rückgabe 1 mit BEFUND."""
        rc, aus = self._lauf({**self.lib, "libcrypto_python.so": elf("3.5.9", (".text",))})
        self.assertEqual(rc, 1)
        self.assertIn("BEFUND", aus)

    def test_nichts_geladen_ist_befund(self):
        """Keine App-Bibliothek geladen (abi None): Rückgabe 1."""
        rc, aus = self._lauf({}, abi=None)
        self.assertEqual(rc, 1)
        self.assertIn("BEFUND", aus)


class Abschnitte(unittest.TestCase):
    """Die kleinen ELF-Helfer: Fassung aus der Zeichenkette, Abschnittsnamen aus den Kopfzeilen."""

    def setUp(self):
        """Bauskript laden."""
        self.m = modul_laden()

    def test_version_in(self):
        """Liest „OpenSSL x.y.z“; ohne Treffer None."""
        self.assertEqual(self.m.version_in(b"..OpenSSL 3.5.10 1 Jan.."), "3.5.10")
        self.assertIsNone(self.m.version_in(b"nichts"))

    def test_abschnitte(self):
        """Namen der Abschnitte ohne den leeren ersten."""
        self.assertEqual(self.m.abschnitte(elf("3.5.9", (".text", ".debug_str"))), [".text", ".debug_str", ".shstrtab"])

    def test_abschnitte_kein_elf(self):
        """Keine ELF-Datei: leere Liste (die Nachprüfung meldet sie über die fehlende Fassung)."""
        self.assertEqual(self.m.abschnitte(b"MZ"), [])


class StripWerkzeug(unittest.TestCase):
    """llvm-strip kommt aus dem NDK im Android-SDK; ohne es bricht der Bau mit Hinweis ab."""

    def setUp(self):
        """Bauskript laden und ein erfundenes SDK anlegen."""
        self.m = modul_laden()
        self.sdk = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.sdk, True)

    def ndk(self, version, name):
        """Legt ndk/<version>/toolchains/llvm/prebuilt/x/bin/<name> an."""
        ordner = os.path.join(self.sdk, "ndk", version, "toolchains", "llvm", "prebuilt", "windows-x86_64", "bin")
        os.makedirs(ordner)
        with open(os.path.join(ordner, name), "wb") as f:
            f.write(b"")
        return os.path.join(ordner, name)

    def test_neuestes_ndk(self):
        """Mehrere NDK: das mit der höchsten Fassung (Zahlen, nicht Text: 27 vor 9)."""
        self.ndk("9.1.1", "llvm-strip.exe")
        neu = self.ndk("27.0.12077973", "llvm-strip.exe")
        self.assertEqual(self.m.strip_programm(self.sdk), neu)

    def test_ohne_ndk_bricht_ab(self):
        """Ohne NDK nennt die Meldung, was fehlt und wo gesucht wurde."""
        with self.assertRaises(SystemExit) as f:
            self.m.strip_programm(self.sdk)
        self.assertIn("NDK", str(f.exception))
        self.assertIn(self.sdk, str(f.exception))

    def test_sdk_aus_umgebung_oder_local_properties(self):
        """Das SDK kommt aus ANDROID_HOME, ANDROID_SDK_ROOT oder sdk.dir in local.properties (in dieser Reihenfolge)."""
        lokal = os.path.join(self.sdk, "local.properties")
        with open(lokal, "w", encoding="utf-8") as f:
            f.write("sdk.dir=C\\:\\\\Test\\\\Sdk\n")
        with mock.patch.dict(os.environ, {"ANDROID_HOME": "", "ANDROID_SDK_ROOT": ""}):
            self.assertEqual(self.m.sdk_ordner(lokal), "C:\\Test\\Sdk")
        with mock.patch.dict(os.environ, {"ANDROID_HOME": "A", "ANDROID_SDK_ROOT": "B"}):
            self.assertEqual(self.m.sdk_ordner(lokal), "A")
        with mock.patch.dict(os.environ, {"ANDROID_HOME": "", "ANDROID_SDK_ROOT": "B"}):
            self.assertEqual(self.m.sdk_ordner(lokal), "B")


class Verdrahtung(unittest.TestCase):
    """Der Bau ruft den Austausch nach Chaquopy auf, und die Kopie für andere bringt das Skript mit."""

    def test_gradle_hakt_sich_an_chaquopy(self):
        """build.gradle ruft android_openssl.py nach generate<Bauart>PythonJniLibs und bricht bei Fehlern ab (kein stilles Weiterbauen)."""
        with open(os.path.join(WURZEL, "mobil/android/app/build.gradle"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("PythonJniLibs", text)
        self.assertIn("android_openssl.py", text)
        self.assertIn("GradleException", text)

    def test_gradle_bricht_ab_wenn_der_haken_an_keiner_aufgabe_haengt(self):
        """Heißt Chaquopys Aufgabe nach einem Update anders, liefe der Austausch sonst still nicht und die APK hätte wieder 3.5.9: der Bau prüft
        nach der Auswertung, dass beide Aufgaben (Debug, Release) existieren, und bricht sonst ab."""
        with open(os.path.join(WURZEL, "mobil/android/app/build.gradle"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("projectsEvaluated", text)
        self.assertIn("OpenSSL-Austausch hängt an keiner Aufgabe", text)

    @unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
    def test_weitergabe_nimmt_das_skript_mit(self):
        """Ohne das Skript bräche der Bau in der Kopie für andere mit einer Gradle-Meldung statt mit unserem Hinweis ab."""
        with open(os.path.join(WURZEL, "werkzeuge/bauen/weitergabe_bauen.py"), encoding="utf-8") as f:
            self.assertIn("werkzeuge/bauen/android_openssl.py", f.read())

    @unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
    def test_versionsliste_stimmt_mit_dem_bau_ueberein(self):
        """versionen.json führt openssl-android auf der Fassung des Bauskripts, mit der Ablage als Quelle und den Fundstellen im Bauskript und im Test;
        Chaquopy liefert sie nicht mehr mit. Die zwei CVEs gelten als behoben, belegt durch die Prüfsummen der eigenen Bibliotheken (eigener_bau),
        nicht durch die Warteliste."""
        import json
        with open(os.path.join(WURZEL, "werkzeuge/bauen/versionen.json"), encoding="utf-8") as f:
            bausteine = {b["name"]: b for b in json.load(f)["bausteine"]}
        eintrag = bausteine["openssl-android"]
        self.assertEqual(eintrag["version"], modul_laden().OPENSSL)
        self.assertNotIn("mitgeliefert_von", eintrag)
        self.assertEqual(eintrag["quelle"]["art"], "openssl-ablage")
        self.assertIn("beeware/cpython-android-source-deps", eintrag["quelle"]["url"])
        self.assertNotIn("wartet", eintrag)
        self.assertEqual(eintrag["eigener_bau"]["behoben"], list(modul_laden().KORREKTUREN))
        self.assertEqual(eintrag["eigener_bau"]["datei"], "werkzeuge/bauen/android_openssl.py")
        self.assertEqual(sorted(eintrag["eigener_bau"]["summen"]), sorted(s for abi in modul_laden().BIBLIOTHEKEN.values() for s in abi.values()))
        dateien = {f["datei"] for f in eintrag["fundstellen"]}
        self.assertLessEqual({"werkzeuge/bauen/android_openssl.py", "tests/test_android_openssl.py", "DRITTLIZENZEN.md",
                              "app/web/lizenzen/DRITTLIZENZEN.md", "mobil/README.md", "OPTIMIERUNG.md"}, dateien)
        self.assertIn("openssl", bausteine["chaquopy"]["von_hand"].lower())

    @unittest.skipUnless(QUELLPROJEKT, NUR_QUELLE)
    def test_bau_stand_kennt_das_skript(self):
        """Ändert sich Fassung oder Summe in android_openssl.py, ist die APK nicht mehr „aktuell“ (bau_stand.EINGABEN der Android-Fassung)."""
        spec = importlib.util.spec_from_file_location("bau_stand_test", os.path.join(WURZEL, "werkzeuge/bauen/bau_stand.py"))
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        self.assertIn("werkzeuge/bauen/android_openssl.py", modul.EINGABEN["android"])

    def test_module_ohne_netz(self):
        """Das Bauskript öffnet keine Verbindung: keine Netz-Module im Quelltext."""
        with open(os.path.join(WURZEL, "werkzeuge/bauen/android_openssl.py"), encoding="utf-8") as f:
            text = f.read()
        for verboten in ("urllib", "socket", "http.client", "requests"):
            self.assertNotIn(verboten, text)


if __name__ == "__main__":
    unittest.main()
