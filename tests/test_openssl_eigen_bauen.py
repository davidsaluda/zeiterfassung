# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Eigener OpenSSL-Bau mit den Korrekturen für CVE-2026-120664 und CVE-2026-95690 (Entscheidung des Entwicklers 26.12.2026):
werkzeuge/bauen/openssl_eigen_bauen.py prüft seine Eingaben (SHA-256, PGP-Fingerabdruck, erlaubte Adressen) und baut mit festen Einstellungen.
Geprüft wird alles ohne Netz, ohne Visual Studio, ohne WSL und ohne gpg: mit erfundenen Dateien und ersetzten Aufrufen. Skript und Rezept
kommen mit in die Kopie für andere (weitergabe_bauen.STAMM_DATEIEN), darum läuft auch dieser Test dort."""
import hashlib
import importlib.util
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKRIPT = os.path.join(WURZEL, "werkzeuge", "bauen", "openssl_eigen_bauen.py")
SHELL = os.path.join(WURZEL, "werkzeuge", "bauen", "openssl_android_bauen.sh")
QUELLPROJEKT = os.path.isfile(SKRIPT)
HEX64 = re.compile(r"[0-9a-f]{64}")


def werkzeug():
    """Lädt openssl_eigen_bauen.py frisch aus dem Projektordner (werkzeuge liegt nicht auf dem Suchpfad der Tests)."""
    spec = importlib.util.spec_from_file_location("openssl_eigen_bauen_test", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


@unittest.skipUnless(QUELLPROJEKT, "nur im Quellprojekt")
class Festwerte(unittest.TestCase):
    """Die festen Eingaben: nur https, nur erlaubte Hosts, jede Datei mit Summe oder eigener Prüfung."""

    def setUp(self):
        """Werkzeug laden."""
        self.w = werkzeug()

    def test_adressen_nur_https_und_erlaubte_hosts(self):
        """Jede Adresse in EINGABEN besteht die Adressprüfung; fremde Hosts und http fallen durch."""
        for name, (url, _) in self.w.EINGABEN.items():
            self.w.adresse_pruefen(url)
        for fremd in ("http://github.com/x", "https://example.org/x", "ftp://github.com/x", "https://github.com.example.org/x"):
            with self.assertRaises(SystemExit, msg=fremd), mock.patch("sys.stderr"):
                self.w.adresse_pruefen(fremd)

    def test_summen_sind_sha256(self):
        """Jede Datei hat eine SHA-256 (64 Hex), außer Signatur und Schlüssel (anders geprüft)."""
        ohne = {name for name, (_, summe) in self.w.EINGABEN.items() if summe is None}
        self.assertEqual(ohne, {"openssl-3.5.10.tar.gz.asc", "pubkeys.asc"})
        for name, (_, summe) in self.w.EINGABEN.items():
            if summe:
                self.assertRegex(summe, HEX64, name)

    def test_korrekturen_sind_die_beiden_commits(self):
        """Genau die zwei Commits von openssl-library.org (Zweig 3.5), je als .patch in den Eingaben; Fingerabdruck wie auf der Seite."""
        self.assertEqual(self.w.KORREKTUREN, {"CVE-2026-120664": "7b8b76968ed09e0d9b9e4a920f269c4b639953f9",
                                              "CVE-2026-95690": "efa1372d949a1ceb61063aa4cd9fb89caeca1257"})
        for commit in self.w.KORREKTUREN.values():
            self.assertIn(commit + ".patch", self.w.EINGABEN)
        self.assertEqual(self.w.FINGERABDRUCK, "B146647E45A7B33947AB226B2A2C87D161692D40")


@unittest.skipUnless(QUELLPROJEKT, "nur im Quellprojekt")
class Eingaben(unittest.TestCase):
    """Eingaben bereitstellen und prüfen: falsche Summe oder Signatur bricht ab, nie ein stiller Weiterbau."""

    def setUp(self):
        """Werkzeug laden; Arbeitsordner mit erfundenen Eingaben, deren Summen in EINGABEN eingesetzt werden."""
        self.w = werkzeug()
        self.arbeit = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.arbeit, True)
        ordner = os.path.join(self.arbeit, self.w.EINGABEN_ORDNER)
        os.makedirs(ordner)
        self.eingaben = {}
        for name in self.w.EINGABEN:
            inhalt = f"erfunden {name}".encode()
            with open(os.path.join(ordner, name), "wb") as f:
                f.write(inhalt)
            self.eingaben[name] = (f"https://github.com/{name}", hashlib.sha256(inhalt).hexdigest() if self.w.EINGABEN[name][1] else None)

    def test_alles_vorhanden_und_signatur_gut(self):
        """Stimmen alle Summen und die Signatur, wird nichts geladen und der Ordner der Eingaben zurückgegeben."""
        with mock.patch.object(self.w, "EINGABEN", self.eingaben), mock.patch.object(self.w, "signatur_pruefen") as sig, \
                mock.patch.object(self.w, "laden", side_effect=AssertionError("darf nicht laden")):
            ordner = self.w.eingaben_holen(self.arbeit)
        self.assertEqual(ordner, os.path.join(self.arbeit, self.w.EINGABEN_ORDNER))
        sig.assert_called_once_with(ordner)

    def test_falsche_summe_bricht_ab(self):
        """Eine veränderte Datei bricht mit Meldung ab (SystemExit), die Signatur wird gar nicht erst geprüft."""
        name = "soname-3.patch"
        with open(os.path.join(self.arbeit, self.w.EINGABEN_ORDNER, name), "wb") as f:
            f.write(b"untergeschoben")
        with mock.patch.object(self.w, "EINGABEN", self.eingaben), mock.patch.object(self.w, "signatur_pruefen") as sig:
            with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                self.w.eingaben_holen(self.arbeit)
        sig.assert_not_called()

    def test_fehlende_datei_wird_geladen_und_geprueft(self):
        """Eine fehlende Datei wird von der festen Adresse geladen; stimmt ihre Summe danach nicht, bricht der Bau ab."""
        name = "at_secure.patch"
        os.remove(os.path.join(self.arbeit, self.w.EINGABEN_ORDNER, name))

        def laden(url, ziel):
            """Ersatz für den Abruf: schreibt falschen Inhalt."""
            self.assertEqual(url, self.eingaben[name][0])
            with open(ziel, "wb") as f:
                f.write(b"falsch")
        with mock.patch.object(self.w, "EINGABEN", self.eingaben), mock.patch.object(self.w, "laden", side_effect=laden), \
                mock.patch.object(self.w, "signatur_pruefen"):
            with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                self.w.eingaben_holen(self.arbeit)

    def _gpg(self, status: str, rueckgabe: int = 0):
        """Ersatz für subprocess.run in signatur_pruefen: Import gelingt, die Prüfung liefert die Statuszeilen."""
        def lauf(befehl, **kw):
            """Ersatz: --import ohne Ausgabe, --verify mit Status."""
            return mock.Mock(returncode=rueckgabe if "--verify" in befehl else 0, stdout=status if "--verify" in befehl else "")
        return mock.patch.object(self.w.subprocess, "run", side_effect=lauf)

    def test_signatur_nur_vom_erwarteten_schluessel(self):
        """Gültig ist nur eine Signatur, deren Hauptschlüssel der feste Fingerabdruck ist; ein anderer Schlüssel oder ein Fehler bricht ab."""
        gut = f"[GNUPG:] VALIDSIG {'C' * 40} 2026-12-01 1 0 4 0 1 10 00 {self.w.FINGERABDRUCK}\n"
        fremd = f"[GNUPG:] VALIDSIG {'C' * 40} 2026-12-01 1 0 4 0 1 10 00 {'D' * 40}\n"
        ordner = os.path.join(self.arbeit, self.w.EINGABEN_ORDNER)
        with self._gpg(gut):
            self.w.signatur_pruefen(ordner)
        for status, rc in ((fremd, 0), (gut, 1), ("[GNUPG:] BADSIG xyz\n", 1), ("", 0)):
            with self._gpg(status, rc), self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                self.w.signatur_pruefen(ordner)

    def test_gpg_fehlt_bricht_ab(self):
        """Ohne gpg gibt es keine Prüfung, also keinen Bau."""
        with mock.patch.object(self.w.subprocess, "run", side_effect=FileNotFoundError), self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            self.w.signatur_pruefen(os.path.join(self.arbeit, self.w.EINGABEN_ORDNER))


@unittest.skipUnless(QUELLPROJEKT, "nur im Quellprojekt")
class Befehle(unittest.TestCase):
    """Die Bau-Einstellungen sind fest: wie CPython für Windows, wie das Rezept von beeware für Android."""

    def setUp(self):
        """Werkzeug laden."""
        self.w = werkzeug()

    def test_windows_wie_die_dlls_von_cpython(self):
        """Configure VC-WIN64A-masm no-uplink mit Assembler (die DLLs in cpython-bin-deps enthalten ihn, auch wenn openssl.vcxproj no-asm nennt),
        dann nmake; mit Tests danach nmake test; jeder Schritt mit eigenem Rückgabecode."""
        bat = self.w.windows_befehle("Q", "B", "P", tests=True)
        self.assertIn('perl "Q\\Configure" VC-WIN64A-masm no-uplink || exit /b 2', bat)
        self.assertNotIn("no-asm", bat)
        self.assertIn("nmake || exit /b 3", bat)
        self.assertIn("nmake test || exit /b 4", bat)
        self.assertIn("set PATH=P;%PATH%", bat)
        self.assertNotIn("nmake test", self.w.windows_befehle("Q", "B", "P", tests=False))
        self.assertTrue(bat.endswith("echo BAU-FERTIG\r\n"))

    def test_windows_ohne_visual_studio_bricht_vor_dem_bau_ab(self):
        """Fehlt vcvars64.bat, meldet der Bau das klar und rührt weder Eingaben noch Quelle an (statt Rückgabecode 1 aus der .bat)."""
        with mock.patch.object(self.w.os.path, "isfile", return_value=False), \
                mock.patch.object(self.w, "eingaben_holen", side_effect=AssertionError("darf nicht laden")), \
                self.assertRaises(SystemExit), mock.patch("sys.stderr") as fehlerkanal:
            self.w.windows_bauen("A")
        self.assertIn("Visual Studio", "".join(str(a) for a in fehlerkanal.write.call_args_list))

    def test_vcvars_laesst_sich_per_umgebungsvariable_uebersteuern(self):
        """OPENSSL_VCVARS ersetzt den festen Ort von vcvars64.bat (andere Installation, Weitergabe-Kopie)."""
        ort = os.path.join("andere-installation", "vcvars64.bat")
        with mock.patch.dict(os.environ, {"OPENSSL_VCVARS": ort}):
            w = werkzeug()
        self.assertEqual(w.VCVARS, ort)
        self.assertIn(f'call "{ort}"', w.windows_befehle("Q", "B", "P", tests=False))

    def test_android_skript_setzt_pfade_in_anfuehrungszeichen(self):
        """Eingaben- und Skriptpfad mit Leerzeichen bleiben im WSL-Skript je ein Wort (shlex.quote)."""
        with mock.patch.object(self.w, "wsl_pfad", side_effect=lambda p: "/mnt/a b/" + os.path.basename(p)):
            befehl = self.w.android_skript("/e f", "aarch64-linux-android")
        self.assertIn("'/e f'/android-ndk-r27c-linux.zip", befehl)
        self.assertIn("bash '/mnt/a b/openssl_android_bauen.sh' '/e f' ", befehl)

    def test_android_skript_nennt_die_korrekturen_und_den_host(self):
        """Das WSL-Skript führt das Rezept mit beiden Korrektur-Patches und dem Host aus, mit dem NDK r27c (27.2.12479018)."""
        with mock.patch.object(self.w, "wsl_pfad", side_effect=lambda p: "/mnt/x/" + os.path.basename(p)):
            befehl = self.w.android_skript("/e", "aarch64-linux-android")
        for commit in self.w.KORREKTUREN.values():
            self.assertIn(commit + ".patch", befehl)
        self.assertIn("27.2.12479018", befehl)
        self.assertTrue(befehl.rstrip().endswith("aarch64-linux-android"))

    def test_rezept_wie_beeware(self):
        """Das Shell-Rezept: nur LF, Configure android-python (32/64 Bit) shared, -O2, -latomic, die drei Patches des Rezepts in dieser Reihenfolge,
        Korrekturen ohne CHANGES.md, leerer Arbeitsordner."""
        with open(SHELL, "rb") as f:
            roh = f.read()
        self.assertNotIn(b"\r", roh)
        text = roh.decode("utf-8")
        for stueck in ('./Configure "android-python$bits" shared', 'CFLAGS+=" -O2"', 'LDLIBS="-latomic"', "make install_sw",
                       "at_secure.patch configuration.patch soname-3.patch", "git -c core.autocrlf=false apply --exclude=CHANGES.md", "nicht leer"):
            self.assertIn(stueck, text)

    def test_ohne_korrekturen_gibt_es_den_vergleichsbau(self):
        """Mit korrekturen=False spielt die Quelle keinen Patch ein (Vergleich gegen den amtlichen Bau); mit Korrekturen genau zwei Aufrufe."""
        aufrufe, git_befehle = [], []

        def lauf(befehl, **kw):
            """Ersatz für tar und git: merkt sich die Aufrufe."""
            aufrufe.append(befehl[0])
            if befehl[0] == "git":
                git_befehle.append(befehl)
            return mock.Mock(returncode=0, stderr="")
        with tempfile.TemporaryDirectory() as ordner, mock.patch.object(self.w.subprocess, "run", side_effect=lauf), \
                mock.patch.object(self.w, "blobs_pruefen", return_value=[]):
            self.w.quelle_vorbereiten(ordner, os.path.join(ordner, "q"), korrekturen=False)
            self.assertEqual(aufrufe, ["tar"])
            aufrufe.clear()
            self.w.quelle_vorbereiten(ordner, os.path.join(ordner, "q"))
            self.assertEqual(aufrufe, ["tar", "git", "git"])
            for befehl in git_befehle:          # git für Windows schriebe sonst die gepatchten Dateien mit CRLF (autocrlf), der Quelltext wäre nicht der des Commits
                self.assertEqual(befehl[:3], ["git", "-c", "core.autocrlf=false"])

    def test_falscher_inhalt_nach_dem_patch_bricht_ab(self):
        """Stimmt eine Datei nach dem Einspielen nicht mit dem Blob des Commits überein, bricht der Bau ab."""
        def lauf(befehl, **kw):
            """Ersatz: tar und git apply gelingen."""
            return mock.Mock(returncode=0, stderr="")
        with tempfile.TemporaryDirectory() as ordner, mock.patch.object(self.w.subprocess, "run", side_effect=lauf), \
                mock.patch.object(self.w, "blobs_pruefen", return_value=["crypto/x509/v3_addr.c"]):
            with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                self.w.quelle_vorbereiten(ordner, os.path.join(ordner, "q"))

    def test_patch_der_nicht_passt_bricht_ab(self):
        """Lässt sich eine Korrektur nicht einspielen, bricht der Bau ab, statt ohne sie zu bauen."""
        def lauf(befehl, **kw):
            """Ersatz: tar gelingt, git apply scheitert."""
            return mock.Mock(returncode=1 if befehl[0] == "git" else 0, stderr="patch failed")
        with tempfile.TemporaryDirectory() as ordner, mock.patch.object(self.w.subprocess, "run", side_effect=lauf):
            with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                self.w.quelle_vorbereiten(ordner, os.path.join(ordner, "q"))

    def test_blobs_nach_dem_einspielen_muessen_zum_commit_passen(self):
        """Nach den Patches muss jede Code-Datei (nicht test/ und nicht CHANGES.md) genau den Blob haben, den der Korrektur-Commit nennt
        („index alt..neu“ im Patch): sonst ist der Quelltext nicht der des Commits. Ein falscher Inhalt ist ein Befund."""
        with tempfile.TemporaryDirectory() as ordner:
            quelle = os.path.join(ordner, "q")
            os.makedirs(os.path.join(quelle, "crypto"))
            with open(os.path.join(quelle, "crypto", "a.c"), "wb") as f:
                f.write(b"neu\n")
            blob = hashlib.sha1(b"blob 4\x00neu\n").hexdigest()
            patch = (f"diff --git a/crypto/a.c b/crypto/a.c\nindex 1234567..{blob[:12]} 100644\n"
                     f"diff --git a/test/t.c b/test/t.c\nindex 1234567..abcdef0 100644\n"
                     f"diff --git a/CHANGES.md b/CHANGES.md\nindex 1234567..abcdef0 100644\n")
            with open(os.path.join(ordner, "k.patch"), "w", encoding="utf-8") as f:
                f.write(patch)
            self.assertEqual(self.w.blobs_pruefen(os.path.join(ordner, "k.patch"), quelle), [])
            with open(os.path.join(quelle, "crypto", "a.c"), "wb") as f:
                f.write(b"anders\n")
            self.assertEqual(self.w.blobs_pruefen(os.path.join(ordner, "k.patch"), quelle), ["crypto/a.c"])

    def test_ergebnis_mit_summen(self):
        """Das Ergebnis liegt mit einer Zeile „<SHA-256> <Name>“ je Datei in ergebnis/<Name> und in summen.txt."""
        with tempfile.TemporaryDirectory() as ordner:
            datei = os.path.join(ordner, "a.dll")
            with open(datei, "wb") as f:
                f.write(b"abc")
            with mock.patch("builtins.print"):
                zeilen = self.w.ergebnis_ablegen(ordner, "windows", [datei])
            self.assertEqual(zeilen, [hashlib.sha256(b"abc").hexdigest() + " a.dll"])
            with open(os.path.join(ordner, "ergebnis", "windows", "summen.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read(), zeilen[0] + "\n")

    def test_aufruf_ohne_schritt_zeigt_hilfe(self):
        """Falscher Aufruf: Rückgabe 1 ohne zu bauen."""
        with mock.patch("builtins.print"):
            self.assertEqual(self.w.main([]), 1)
            self.assertEqual(self.w.main(["unbekannt", "x"]), 1)


if __name__ == "__main__":
    unittest.main()
