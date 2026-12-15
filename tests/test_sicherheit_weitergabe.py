# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheitsprüfung 19.11.2026, Bereich Weitergabe: Zielwächter, erst prüfen dann ablegen, .gitignore der Kopie, Prüfsummen in LIESMICH,
Sperrliste, Git-Referenzen der Kopie, Pyodide-Lager, Signatur und Inhalt der APK, Eingaben des Bau-Stands.
Private Beispielwerte sind zusammengesetzt: Diese Datei geht mit in die Weitergabe, deren Prüfung jede solche Zeile meldet."""
import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest import mock

try:
    from werkzeuge.bauen import bau_stand
    from werkzeuge.bauen import weitergabe_bauen                                        # fehlt in der Weitergabe-Kopie selbst
except ImportError:
    bau_stand = weitergabe_bauen = None

HEIMNETZ = "home" + ".arpa"
GIT = shutil.which("git")
GERAET = "\\\\?\\"                                                   # Windows-Geräte-Schreibweise eines Pfads


def schreiben(pfad: str, inhalt="x") -> None:
    """Datei samt Ordnern anlegen; Text als UTF-8, Bytes unverändert."""
    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
    with open(pfad, "wb") as f:
        f.write(inhalt if isinstance(inhalt, bytes) else inhalt.encode("utf-8"))


def kleine_quelle(wurzel: str) -> str:
    """Eine Quelle mit allem, was bauen() kopiert, je eine kleine Datei (ohne Pyodide-Lager, also ohne docs). -> wurzel"""
    for name in ("app/a.py", "anmeldedienst/anmeldedienst.py", "tests/test_a.py", "mobil/README.md", "WEITERGABE.md", "DESKTOP.md",
                 "ENTWICKLER.md", *weitergabe_bauen.STAMM_DATEIEN, *(n + "/a.mjs" for n in weitergabe_bauen.STAMM_ORDNER)):
        schreiben(os.path.join(wurzel, name))
    return wurzel


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class Zielwaechter(unittest.TestCase):
    """Fund hoch: Die Quelle in anderer Schreibweise oder ein Elternordner ging als Ziel durch, bauen() leerte ihn dann."""

    def setUp(self):
        """Legt eine kleine Quelle im Temp-Ordner an und lässt weitergabe_bauen sie als QUELLE nutzen."""
        self.temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp, True)
        self.quelle = kleine_quelle(os.path.join(self.temp, "quelle"))
        patcher = mock.patch.object(weitergabe_bauen, "QUELLE", self.quelle)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_quelle_und_elternordner_sind_nie_ziel(self):
        q = weitergabe_bauen.QUELLE
        for ziel in (q, q.lower(), q.upper(), os.path.dirname(q), os.path.join(q, "kopie")):
            self.assertFalse(weitergabe_bauen.ziel_erlaubt(ziel), ziel)
        self.assertTrue(weitergabe_bauen.ziel_erlaubt(os.path.join(self.temp, "kopie")))

    @unittest.skipUnless(os.name == "nt", "Geräte-Schreibweise nur unter Windows")
    def test_quelle_in_geraete_schreibweise_ist_nie_ziel(self):
        """Nachprüfung: In Geräte-Schreibweise (Präfix GERAET) gingen die Quelle und jeder Elternordner durch (commonpath warf ValueError)."""
        q = weitergabe_bauen.QUELLE
        for ziel in (q, os.path.dirname(q), os.path.join(q, "neu")):
            self.assertFalse(weitergabe_bauen.ziel_erlaubt(GERAET + ziel), ziel)

    def test_fremder_ordner_wird_nicht_geleert(self):
        ziel = os.path.join(self.temp, "fremd")
        schreiben(os.path.join(ziel, "fremd.txt"))
        with self.assertRaises(SystemExit):
            weitergabe_bauen.bauen(ziel)
        self.assertEqual(os.listdir(ziel), ["fremd.txt"])

    def test_quelle_selbst_wird_nie_gebaut(self):
        with self.assertRaises(SystemExit):
            weitergabe_bauen.bauen(self.quelle.upper())
        self.assertTrue(os.path.isfile(os.path.join(self.quelle, "WEITERGABE.md")))

    @unittest.skipUnless(os.name == "nt", "Sperre offener Dateien nur unter Windows")
    def test_gesperrte_datei_laesst_die_alte_kopie_stehen(self):
        """Nachprüfung: Eine offene Datei der alten Kopie brach das Löschen mittendrin ab; Marke und Inhalt waren weg, die neue Kopie verworfen."""
        ziel = os.path.join(self.temp, "kopie")
        for name in (weitergabe_bauen.MARKE, "README.md", "app/alt.py", "zz_offen.txt"):
            schreiben(os.path.join(ziel, name), "")
        offen = open(os.path.join(ziel, "zz_offen.txt"))
        self.addCleanup(offen.close)
        vorher = sorted(os.listdir(ziel))
        with self.assertRaises(SystemExit):
            weitergabe_bauen.bauen(ziel)
        self.assertEqual(sorted(os.listdir(ziel)), vorher)
        self.assertTrue(os.path.isfile(os.path.join(ziel, "app", "alt.py")))
        self.assertEqual([n for n in os.listdir(self.temp) if n.startswith(".weitergabe-")], [])

    def test_kopie_mit_docs_bleibt_ohne_lager_stehen(self):
        """Eine frühere Kopie (mit Marke) mit veröffentlichter Web-App: Ohne Pyodide-Lager (die kleine Quelle hat keins) bricht der Bau ab."""
        ziel = os.path.join(self.temp, "kopie")
        schreiben(os.path.join(ziel, weitergabe_bauen.MARKE), "")
        schreiben(os.path.join(ziel, "docs", "merk"))
        with self.assertRaises(SystemExit):
            weitergabe_bauen.bauen(ziel)
        self.assertTrue(os.path.isfile(os.path.join(ziel, "docs", "merk")))

    def test_frischer_klon_und_frueherer_bau(self):
        """Ein Ordner nur mit .git (frischer Klon) wird gebaut und bekommt die Marke; ein früherer Bau wird ersetzt, .git bleibt."""
        ziel = os.path.join(self.temp, "kopie")
        schreiben(os.path.join(ziel, ".git", "HEAD"))
        weitergabe_bauen.bauen(ziel)
        self.assertTrue(os.path.isfile(os.path.join(ziel, weitergabe_bauen.MARKE)))
        schreiben(os.path.join(ziel, "alt.txt"))
        weitergabe_bauen.bauen(ziel)
        self.assertFalse(os.path.exists(os.path.join(ziel, "alt.txt")))
        self.assertTrue(os.path.isfile(os.path.join(ziel, ".git", "HEAD")))
        self.assertTrue(os.path.isfile(os.path.join(ziel, "app", "a.py")))


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class ErstPruefenDannAblegen(unittest.TestCase):
    """Fund mittel: Die Kopie wurde erst gebaut und danach geprüft; bei einem Fund lag die verbotene Datei schon im Git-Arbeitsbaum."""

    def test_fund_laesst_die_alte_kopie_stehen(self):
        with tempfile.TemporaryDirectory() as temp:
            quelle = kleine_quelle(os.path.join(temp, "quelle"))
            schreiben(os.path.join(quelle, "app", "b.py"), "SERVER = 'nas." + HEIMNETZ + "'\n")
            ziel = os.path.join(temp, "kopie")
            schreiben(os.path.join(ziel, weitergabe_bauen.MARKE), "")
            schreiben(os.path.join(ziel, "alt.txt"))
            with mock.patch.object(weitergabe_bauen, "QUELLE", quelle), self.assertRaises(SystemExit):
                weitergabe_bauen.bauen(ziel)
            self.assertEqual(sorted(os.listdir(ziel)), sorted([weitergabe_bauen.MARKE, "alt.txt"]))
            self.assertEqual(sorted(os.listdir(temp)), ["kopie", "quelle"])       # kein Bau-Ordner bleibt liegen


@unittest.skipIf(weitergabe_bauen is None or GIT is None, "nur im Quellprojekt mit git")
class GitignoreDerKopie(unittest.TestCase):
    """Fund mittel: Datenordner der Desktop-Fassung, Geräte-Datei (Schlüssel, Token) und Sicherungen müssen in der Kopie ignoriert sein."""

    def test_daten_und_geraet_sind_ignoriert(self):
        with tempfile.TemporaryDirectory() as ordner:
            subprocess.run([GIT, "init", "-q", ordner], check=True)
            schreiben(os.path.join(ordner, ".gitignore"), weitergabe_bauen.GITIGNORE)
            privat = ["daten/geraet.json", "daten/sicherung.zsich", "daten/zeiterfassung.db-wal", "app/geraet.json", "anmeldedienst/anmeldedienst.json",
                      "mobil/android/keystore.properties"]
            for name in privat + ["app/server.py"]:
                schreiben(os.path.join(ordner, name))
            for name in privat:
                self.assertEqual(subprocess.run([GIT, "-C", ordner, "check-ignore", "-q", name]).returncode, 0, name)
            self.assertEqual(subprocess.run([GIT, "-C", ordner, "check-ignore", "-q", "app/server.py"]).returncode, 1)

    def test_geraet_datei_ist_ein_fund(self):
        with tempfile.TemporaryDirectory() as ordner:
            schreiben(os.path.join(ordner, "app", "daten", "geraet.json"), "{}")
            self.assertEqual(len(weitergabe_bauen.pruefen(ordner)), 1)

    PFAD_DES_RECHNERS = "C:" + "\\Vaults\\x"                   # zur Laufzeit gebaut: die Testdatei selbst bleibt ohne Fund

    def test_bytecode_der_kopie_tests_ist_kein_fund(self):
        """Release 20261215.0825 brach ab: Die Tests in der Kopie legten app/daten/__pycache__/*.pyc mit dem Pfad des Rechners ab.
        __pycache__ steht in .gitignore und geht nie zu GitHub; dieselbe Angabe in einer Quelldatei bleibt ein Fund."""
        with tempfile.TemporaryDirectory() as ordner:
            schreiben(os.path.join(ordner, "app", "daten", "__pycache__", "aes.cpython-315.pyc"), self.PFAD_DES_RECHNERS)
            self.assertEqual(weitergabe_bauen.pruefen(ordner), [])
            schreiben(os.path.join(ordner, "app", "daten", "aes.py"), f"# {self.PFAD_DES_RECHNERS}\n")
            self.assertEqual(len(weitergabe_bauen.pruefen(ordner)), 1)


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class PruefsummenInLiesmich(unittest.TestCase):
    """Fund mittel: LIESMICH nannte für das NAS-Zip eine andere Summe als die mitgelieferte Datei."""

    def kopie(self, ordner: str, liesmich_inhalt: bytes) -> None:
        """Kopie mit NAS-Zip (Inhalt „neu“) und LIESMICH, die die Summe von liesmich_inhalt nennt."""
        schreiben(os.path.join(ordner, "fertige-apps", "nas", weitergabe_bauen.NAS_ZIP), b"neu")
        schreiben(os.path.join(ordner, "fertige-apps", "LIESMICH.md"), f"| nas | `{hashlib.sha256(liesmich_inhalt).hexdigest()}` |\n")

    def test_falsche_summe_ist_ein_fund(self):
        with tempfile.TemporaryDirectory() as ordner:
            self.kopie(ordner, b"alt")
            self.assertEqual(len(weitergabe_bauen.pruefen(ordner)), 1)

    def test_richtige_summe_ist_kein_fund(self):
        with tempfile.TemporaryDirectory() as ordner:
            self.kopie(ordner, b"neu")
            self.assertEqual(weitergabe_bauen.pruefen(ordner), [])


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class Sperrliste(unittest.TestCase):
    """Fund klein: Mail-Adressen, WSL- und Linux-Benutzerpfade, IPv6-ULA, 169.254 und UTF-16-Dateien gingen ungeprüft durch."""

    def test_neue_muster_und_utf16(self):
        proben = {"mail.md": "Kontakt: jemand" + "@" + "icloud.com", "wsl.txt": "/mnt/c/" + "Users/x/bau", "linux.txt": "/ho" + "me/anna/bau",
                  "ula.txt": "Adresse fd" + "12:3456::1", "apipa.txt": "169" + ".254.1.2"}
        with tempfile.TemporaryDirectory() as ordner:
            for name, text in proben.items():
                schreiben(os.path.join(ordner, name), text)
            schreiben(os.path.join(ordner, "ps.txt"), ("\ufeffServer nas." + HEIMNETZ + "\r\n").encode("utf-16-le"))
            funde = weitergabe_bauen.pruefen(ordner)
        self.assertEqual(sorted(f.split(":")[0] for f in funde), sorted([*proben, "ps.txt"]))

    def test_beispiel_compose_begrenzt_das_log(self):
        """Die Beispiel-compose der Weitergabe begrenzt das Log des Containers wie die eigene (sonst wächst es bei anderen ohne Grenze)."""
        self.assertRegex(weitergabe_bauen.COMPOSE, r"\n    logging:\n      driver: json-file\n      options:\n        max-size: \"\d+m\"\n        max-file: \"\d+\"\n")

    def test_bilder_nicht_als_text(self):
        """Zufällige Bytes in Bildern (Wiki-Bilder, Release 01.12.2026) sind kein Laufwerkspfad; Text daneben bleibt geprüft."""
        bytes_ = b"\xff\xd8\xff\xe0 U" + b":\\v k" + b":/Pfad \xff\xd9"   # zusammengesetzt: sonst Treffer im Quelltext dieses Tests
        with tempfile.TemporaryDirectory() as ordner:
            for name in ("bild.jpg", "bild.jpeg", "bild.webp", "bild.gif"):
                schreiben(os.path.join(ordner, name), bytes_)
            schreiben(os.path.join(ordner, "text.md"), "Ablage unter D:\\" + "Daten\\x\n")
            self.assertEqual([f.split(":")[0] for f in weitergabe_bauen.pruefen(ordner)], ["text.md"])

    def test_spitzname_nur_als_ganzes_wort(self):
        """Der Spitzname (auch mit s) ist in jeder Schreibung gesperrt, „David Saluda“ und Wörter, die ihn nur enthalten, nicht
        (Nachprüfung 22.11.2026: klein geschrieben ging er ohne Fund durch)."""
        name = "Da" + "ve"
        with tempfile.TemporaryDirectory() as ordner:
            schreiben(os.path.join(ordner, "fund1.md"), f"Für {name} gebaut\n")
            schreiben(os.path.join(ordner, "fund2.md"), f"{name}s Auftrag\n")
            schreiben(os.path.join(ordner, "fund3.md"), f"benutzer {name.lower()}\n")
            schreiben(os.path.join(ordner, "fund4.md"), f"{name.upper()}S NOTIZ\n")
            schreiben(os.path.join(ordner, "frei.md"), f"© 2026 David Saluda, {name.lower()}x, {name}sto, {name.upper()}NPORT\n")
            self.assertEqual(sorted(f.split(":")[0] for f in weitergabe_bauen.pruefen(ordner)), ["fund1.md", "fund2.md", "fund3.md", "fund4.md"])

    def test_erlaubte_adressen(self):
        """noreply-Adresse von GitHub, Beispiel-Domains und Platzhalter sind kein Fund."""
        with tempfile.TemporaryDirectory() as ordner:
            schreiben(os.path.join(ordner, "a.md"), "123+name" + "@users.noreply.github.com, anna" + "@example.org, x" + "@y.de, /home\n")
            self.assertEqual(weitergabe_bauen.pruefen(ordner), [])

    def test_lizenztexte_mit_fremden_adressen(self):
        """Lizenztexte (Ordner lizenzen) nennen Mail-Adressen fremder Urheber: kein Fund. Heimnetz-Angaben bleiben dort ein Fund, und außerhalb
        des Ordners bleibt auch eine fremde Mail-Adresse einer."""
        fremd = "jseward" + "@acm.org"
        with tempfile.TemporaryDirectory() as ordner:
            schreiben(os.path.join(ordner, "app/web/lizenzen/Python-LICENSE.txt"), f"Julian Seward, {fremd}\n")
            schreiben(os.path.join(ordner, "docs/lizenzen/heim.txt"), f"Server {HEIMNETZ}\n")
            schreiben(os.path.join(ordner, "app/lizenzen.md"), f"{fremd}\n")
            schreiben(os.path.join(ordner, "lizenzen"), f"{fremd}\n")
            schreiben(os.path.join(ordner, "tests/lizenzen/x.txt"), f"{fremd}\n")              # ausgenommen sind nur die Ordner der Oberfläche und der Web-App
            self.assertEqual(sorted(f.split(":")[0] for f in weitergabe_bauen.pruefen(ordner)),
                             ["app/lizenzen.md", "docs/lizenzen/heim.txt", "lizenzen", "tests/lizenzen/x.txt"])

    def test_platzhalter_nur_genau_x_at_y(self):
        """Nachprüfung: Eine Unterdomain aus einem Zeichen vor der Domain (name at x.firma.de) galt als Platzhalter."""
        with tempfile.TemporaryDirectory() as ordner:
            schreiben(os.path.join(ordner, "frei.md"), "Etwa x" + "@y.de.\n")
            schreiben(os.path.join(ordner, "fund.md"), "name" + "@x.firma.de\n")
            self.assertEqual([f.split(":")[0] for f in weitergabe_bauen.pruefen(ordner)], ["fund.md"])


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class SperrlisteSchonInDerSuite(unittest.TestCase):
    """Befund beim Release 23.11.2026: Die Sperrliste fand den Spitznamen in 6 Testdateien erst im Release-Schritt, nach Gate und Bau.
    Dieselbe Prüfung über den Quelltext, der in die Weitergabe geht (quelltext_kopieren), läuft darum schon in der vollen Suite."""

    def test_quelltext_der_weitergabe_ohne_fund(self):
        """Der echte Quelltext der Weitergabe (ohne Web-App-Bau und fertige Apps, die eigene Prüfungen haben) hat keinen Treffer der Sperrliste."""
        with tempfile.TemporaryDirectory() as ziel:
            weitergabe_bauen.quelltext_kopieren(ziel)
            self.assertEqual(weitergabe_bauen.pruefen(ziel), [])

    def test_fund_in_einer_testdatei(self):
        """Ein Treffer in einer Testdatei, die mitgeht, ist ein Fund; eine Testdatei aus OHNE_TESTS bleibt draußen."""
        with tempfile.TemporaryDirectory() as quelle, tempfile.TemporaryDirectory() as ziel:
            kleine_quelle(quelle)
            schreiben(os.path.join(quelle, "tests", "test_b.py"), "# Auftrag von " + "Da" + "ves Team\n")
            schreiben(os.path.join(quelle, "tests", weitergabe_bauen.OHNE_TESTS[0]), "# " + "Da" + "ve\n")
            with mock.patch.object(weitergabe_bauen, "QUELLE", quelle):
                weitergabe_bauen.quelltext_kopieren(ziel)
            self.assertEqual([f.split(":")[0] for f in weitergabe_bauen.pruefen(ziel)], ["tests/test_b.py"])


@unittest.skipIf(weitergabe_bauen is None or GIT is None, "nur im Quellprojekt mit git")
class GitReferenzenDerKopie(unittest.TestCase):
    """Fund klein: refs/original (nach filter-branch) hielt alte Commits mit privaten Angaben; ein push --mirror hätte sie veröffentlicht."""

    def test_nur_main_und_origin(self):
        with tempfile.TemporaryDirectory() as ordner:
            git = [GIT, "-C", ordner, "-c", "user.name=t", "-c", "user.email=t" + "@example.invalid"]
            subprocess.run([GIT, "init", "-q", "-b", "main", ordner], check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "a"], check=True)
            self.assertEqual(weitergabe_bauen.referenzen_pruefen(ordner), [])
            subprocess.run(git + ["update-ref", "refs/original/refs/heads/main", "HEAD"], check=True)
            self.assertEqual(len(weitergabe_bauen.referenzen_pruefen(ordner)), 1)

    def test_tags_aus_origin_main_sind_erlaubt(self):
        """Nachprüfung: Release-Tags des App-Repos (git pull holt sie mit) brachen --app ab; nur ein Tag außerhalb von origin/main ist ein Fund."""
        with tempfile.TemporaryDirectory() as ordner:
            git = [GIT, "-C", ordner, "-c", "user.name=t", "-c", "user.email=t" + "@example.invalid"]
            subprocess.run([GIT, "init", "-q", "-b", "main", ordner], check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "a"], check=True)
            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
            subprocess.run(git + ["tag", "v1"], check=True)
            subprocess.run(git + ["tag", "-a", "v1a", "-m", "v1a"], check=True)
            self.assertEqual(weitergabe_bauen.referenzen_pruefen(ordner), [])
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "b"], check=True)
            subprocess.run(git + ["tag", "v2"], check=True)
            self.assertEqual([f.split(":")[0] for f in weitergabe_bauen.referenzen_pruefen(ordner)], ["refs/tags/v2"])

    def test_ohne_git_kein_fund(self):
        with tempfile.TemporaryDirectory() as ordner:
            self.assertEqual(weitergabe_bauen.referenzen_pruefen(ordner), [])


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class EigenerPyodideBau(unittest.TestCase):
    """Der Kern der Web-App ist selbst gebaut (neuere SQLite). Bau-Skript und Patch gehen mit in die Weitergabe (MPL-2.0: Änderungen an Pyodide
    offenlegen, und nur so kann jemand mit der Kopie den Kern selbst bauen), ohne Heimnetz-Angaben."""

    def test_bauanleitung_geht_mit_in_die_weitergabe(self):
        for name in ("werkzeuge/bauen/pyodide_sqlite_bauen.sh", "werkzeuge/bauen/pyodide_sqlite.patch"):
            self.assertIn(name, weitergabe_bauen.STAMM_DATEIEN)
            with open(os.path.join(weitergabe_bauen.QUELLE, name), encoding="utf-8") as f:
                self.assertIsNone(weitergabe_bauen.VERBOTEN.search(f.read()), name)

    def test_stamm_dateien_ohne_pfade_des_eigenen_rechners(self):
        """Werkzeuge der Weitergabe nennen keine Arbeitsordner des Entwickler-Rechners (etwa /mnt/<laufwerk>/… in WSL), nur Platzhalter."""
        rechner_pfad = re.compile(r"ClaudeTemp|/mnt/[a-z]/", re.I)
        for name in weitergabe_bauen.STAMM_DATEIEN:
            with open(os.path.join(weitergabe_bauen.QUELLE, name), encoding="utf-8") as f:
                self.assertIsNone(rechner_pfad.search(f.read()), name)


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class PyodideLager(unittest.TestCase):
    """Fund klein: Die Kern-Dateien im Lager wurden nur beim Herunterladen gegen die Summe geprüft."""

    def test_veraenderter_kern_bricht_ab(self):
        from werkzeuge.bauen import web_bauen
        lager = os.path.join(weitergabe_bauen.QUELLE, "build", "pyodide-" + web_bauen.PYODIDE)
        if not web_bauen.lager_vollstaendig(lager):
            self.skipTest("Pyodide-Lager fehlt (python werkzeuge/bauen/web_bauen.py)")
        with tempfile.TemporaryDirectory() as temp:
            kopie = os.path.join(temp, "lager")
            shutil.copytree(lager, kopie)
            with mock.patch.object(web_bauen, "_laden", side_effect=AssertionError("kein Netz")):
                self.assertIn("pyodide.asm.mjs", web_bauen.pyodide_holen(kopie))      # das unveränderte Lager passt zu den Summen
                with open(os.path.join(kopie, "pyodide.asm.mjs"), "r+b") as f:
                    erstes = f.read(1)
                    f.seek(0)
                    f.write(bytes([erstes[0] ^ 1]))
                with self.assertRaises(SystemExit):
                    web_bauen.pyodide_holen(kopie)


def _lp(*teile: bytes) -> bytes:
    """Teile mit vorangestellter Länge (uint32), wie im APK-Signaturblock."""
    return b"".join(len(t).to_bytes(4, "little") + t for t in teile)


def apk_bauen(pfad: str, zertifikat: bytes, app_imy: dict, version: str = "1.0", lizenzen: bool = True, abis: tuple = ("arm64-v8a",)) -> None:
    """Eine kleine APK: assets/chaquopy/app.imy (gepackt) mit urheber.pyc und den Dateien aus app_imy, mit lizenzen die Übersicht der fremden
    Bausteine in der Oberfläche, je ABI aus abis eine native Bibliothek, vor dem Inhaltsverzeichnis ein Signaturblock (v2) mit dem Zertifikat."""
    imy = io.BytesIO()
    with zipfile.ZipFile(imy, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("urheber.pyc", b"VERSION " + version.encode())
        for name, inhalt in app_imy.items():
            z.writestr(name, inhalt)
    apk = io.BytesIO()
    with zipfile.ZipFile(apk, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("assets/chaquopy/app.imy", imy.getvalue())
        if lizenzen:
            z.writestr("assets/web/lizenzen/DRITTLIZENZEN.md", "# Fremde Bausteine")
        for abi in abis:                                            # so legen Android und Chaquopy die Teile je ABI ab
            for name in (f"lib/{abi}/libpython.so", f"assets/chaquopy/bootstrap-native/{abi}/math.so", f"assets/chaquopy/stdlib-{abi}.imy"):
                z.writestr(name, b"so")
        z.writestr("assets/chaquopy/stdlib-common.imy", b"py")
    daten = apk.getvalue()
    signiert = _lp(_lp(), _lp(zertifikat), _lp())                  # Summen, Zertifikate, Attribute
    wert = _lp(_lp(_lp(signiert, _lp(), b"schluessel")))           # Folge der Unterzeichner: signierte Daten, Signaturen, Schlüssel
    paar = (len(wert) + 4).to_bytes(8, "little") + (0x7109871a).to_bytes(4, "little") + wert
    groesse = (len(paar) + 24).to_bytes(8, "little")
    block = groesse + paar + groesse + b"APK Sig Block 42"
    eocd = daten.rfind(b"PK\x05\x06")
    cd = int.from_bytes(daten[eocd + 16:eocd + 20], "little")
    daten = daten[:cd] + block + daten[cd:eocd + 16] + (cd + len(block)).to_bytes(4, "little") + daten[eocd + 20:]
    schreiben(pfad, daten)


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class ApkPruefung(unittest.TestCase):
    """Funde klein: Jede Signatur galt als gut, und app.imy (gepackt in der APK) blieb bei der Suche nach privaten Angaben zu."""

    def setUp(self):
        """Lädt fertige_apps und lässt APK auf eine Datei im Temp-Ordner zeigen."""
        from werkzeuge.bauen import fertige_apps
        self.fa = fertige_apps
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.apk = os.path.join(self.ordner, "app-release.apk")
        patcher = mock.patch.object(fertige_apps, "APK", self.apk)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fingerabdruck(self, zertifikat: bytes) -> str:
        """SHA-256 des Zertifikats in der Schreibweise von apksigner (aa:bb:…)."""
        return ":".join(f"{b:02x}" for b in hashlib.sha256(zertifikat).digest())

    def test_fremdes_zertifikat_bricht_ab(self):
        apk_bauen(self.apk, b"fremdes Zertifikat", {})
        with self.assertRaises(SystemExit):
            self.fa.apk_pruefen("1.0")

    def test_eigenes_zertifikat_geht_durch(self):
        apk_bauen(self.apk, b"eigenes Zertifikat", {"a.py": b"x = 1"})
        with mock.patch.object(self.fa, "FINGERABDRUCK", self.fingerabdruck(b"eigenes Zertifikat")):
            self.assertEqual(self.fa.apk_pruefen("1.0"), [])

    def test_app_imy_nur_entpackt_durchsucht(self):
        """02.12.2026: Die gepackten Bytes von app.imy ergaben zufällig einen Treffer der Sperrliste ohne echten Text. app.imy wird nur
        entpackt Datei für Datei durchsucht, nie als gepackte Bytes."""
        apk_bauen(self.apk, b"eigenes Zertifikat", {"a.py": b"x = 1"})
        namen, echt = [], self.fa.funde
        mitschreiben = lambda name, daten: namen.append(name) or echt(name, daten)
        with mock.patch.object(self.fa, "FINGERABDRUCK", self.fingerabdruck(b"eigenes Zertifikat")), mock.patch.object(self.fa, "funde", mitschreiben):
            self.fa.apk_pruefen("1.0")
        self.assertNotIn("apk:" + self.fa.APP_IMY, namen)
        self.assertIn(f"apk:{self.fa.APP_IMY}:a.py", namen)

    def test_ohne_lizenzen_bricht_ab(self):
        """Eine APK ohne die Übersicht der fremden Bausteine wird nicht bereitgestellt."""
        apk_bauen(self.apk, b"eigenes Zertifikat", {}, lizenzen=False)
        with mock.patch.object(self.fa, "FINGERABDRUCK", self.fingerabdruck(b"eigenes Zertifikat")), self.assertRaises(SystemExit):
            self.fa.apk_pruefen("1.0")

    def test_apk_fuer_den_emulator_bricht_ab(self):
        """22.11.2026: Der Selbsttest braucht eine APK mit x86_64 (-Pemulator); ausgeliefert wird nur die für Handys (arm64-v8a)."""
        apk_bauen(self.apk, b"eigenes Zertifikat", {}, abis=("arm64-v8a", "x86_64"))
        with mock.patch.object(self.fa, "FINGERABDRUCK", self.fingerabdruck(b"eigenes Zertifikat")), self.assertRaises(SystemExit) as f:
            self.fa.apk_pruefen("1.0")
        self.assertIn("x86_64", str(f.exception))

    def test_emulator_teil_nur_im_python_bereich_bricht_ab(self):
        """Auch ein x86_64-Teil nur unter assets/chaquopy (ohne lib/) ist ein Abbruch."""
        apk_bauen(self.apk, b"eigenes Zertifikat", {})
        with zipfile.ZipFile(self.apk, "a") as z:
            z.writestr("assets/chaquopy/requirements-x86_64.imy", b"so")
        # Anhängen verschiebt den Signaturblock; die Signatur prüfen die Tests oben
        with mock.patch.object(self.fa, "fingerabdruecke", lambda daten: [self.fa.FINGERABDRUCK]), self.assertRaises(SystemExit) as f:
            self.fa.apk_pruefen("1.0")
        self.assertIn("x86_64", str(f.exception))

    def test_inhalt_von_app_imy_wird_geprueft(self):
        apk_bauen(self.apk, b"eigenes Zertifikat", {"x.py": ("SERVER = 'nas." + HEIMNETZ + "'\n").encode() * 20})
        with mock.patch.object(self.fa, "FINGERABDRUCK", self.fingerabdruck(b"eigenes Zertifikat")):
            funde = self.fa.apk_pruefen("1.0")
        self.assertTrue(funde and all("x.py" in f for f in funde), funde)

    def test_bereitgestellte_apk_hat_den_veroeffentlichten_fingerabdruck(self):
        echt = os.path.join(self.fa.ZIEL, "android", "Zeiterfassung-Android.apk")
        if not os.path.isfile(echt):
            self.skipTest("keine fertige APK")
        with open(echt, "rb") as f:
            self.assertIn(self.fa.FINGERABDRUCK, self.fa.fingerabdruecke(f.read()))


@unittest.skipIf(bau_stand is None, "nur im Quellprojekt")
class BauStandOhneFehlendeEingaben(unittest.TestCase):
    """Fund klein: Ein fehlender Pfad (nach einer Umbenennung) zählte still als fester Wert; Änderungen am neuen Ordner blieben unbemerkt."""

    def test_fehlender_pfad_bricht_ab(self):
        with tempfile.TemporaryDirectory() as ordner:
            schreiben(os.path.join(ordner, "da.py"))
            bau_stand.summe(("da.py",), "", ordner)
            with self.assertRaises(SystemExit):
                bau_stand.summe(("da.py", "weg"), "", ordner)


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class WebBauOhneSperrliste(unittest.TestCase):
    """Teamplan Runde 1.6: Fehlt im Quellprojekt der Import von weitergabe_bauen (etwa nach einem Umzug ohne Suchpfad), bricht web_bauen ab,
    statt die Prüfung auf Heimnetz-Angaben still abzuschalten. Nur in der Weitergabe-Kopie (Datei fehlt) bleibt die Liste leer."""

    def test_import_fehlt_bricht_ab(self):
        import importlib.util
        pfad = os.path.join(weitergabe_bauen.QUELLE, "werkzeuge", "bauen", "web_bauen.py")
        spec = importlib.util.spec_from_file_location("web_bauen_ohne_liste", pfad)
        with mock.patch.dict("sys.modules", {"werkzeuge.bauen.weitergabe_bauen": None}), self.assertRaises(ImportError):
            spec.loader.exec_module(importlib.util.module_from_spec(spec))


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class BauFunde0812(unittest.TestCase):
    """Prüfung der Bauwerkzeuge 08.12.2026 (Funde 11 bis 16): Datenbank-Reste, app.zip, Bauordner-Reste, Vorbedingungen vor dem Gate,
    App-Repo erst prüfen, dann ablegen."""
    MAIL = "jemand" + "@" + "firma-xy.de"                       # zusammengesetzt: NUR_KOPIE_VERBOTEN trifft sie, VERBOTEN nicht

    def setUp(self):
        """Kleine Quelle im Temp-Ordner als QUELLE."""
        self.temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp, True)
        self.quelle = kleine_quelle(os.path.join(self.temp, "quelle"))
        patcher = mock.patch.object(weitergabe_bauen, "QUELLE", self.quelle)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_datenbank_reste_sind_ein_fund(self):
        """Fund 11: WAL-, SHM- und Journal-Dateien einer Datenbank enthalten echte Zeiten."""
        kopie = os.path.join(self.temp, "kopie")
        for name in ("z.db-wal", "z.db-shm", "z.db-journal"):
            schreiben(os.path.join(kopie, "app", name))
        self.assertEqual(len(weitergabe_bauen.pruefen(kopie)), 3)

    def test_datenbank_reste_werden_nicht_kopiert(self):
        """Fund 11: quelltext_kopieren lässt Datenbank-Reste in app/ und anmeldedienst/ weg."""
        schreiben(os.path.join(self.quelle, "app", "z.db-wal"))
        schreiben(os.path.join(self.quelle, "anmeldedienst", "z.db-shm"))
        kopie = os.path.join(self.temp, "kopie")
        weitergabe_bauen.quelltext_kopieren(kopie)
        self.assertFalse(os.path.exists(os.path.join(kopie, "app", "z.db-wal")))
        self.assertFalse(os.path.exists(os.path.join(kopie, "anmeldedienst", "z.db-shm")))

    def test_app_zip_wird_auf_die_ganze_sperrliste_geprueft(self):
        """Fund 12: web_bauen prüft app.zip nur auf VERBOTEN; eine Mail-Adresse (NUR_KOPIE_VERBOTEN) ging durch."""
        kopie = os.path.join(self.temp, "kopie")
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as z:
            z.writestr("a.py", f"KONTAKT = '{self.MAIL}'\n")
        schreiben(os.path.join(kopie, "docs", "app.zip"), puffer.getvalue())
        funde = weitergabe_bauen.pruefen(kopie)
        self.assertEqual(len(funde), 1)
        self.assertTrue(funde[0].startswith("docs/app.zip/a.py:1:"), funde)

    def test_bauordner_rest_in_fertige_apps_bleibt_draussen(self):
        """Fund 13: Ein Rest des Bauordners von fertige_apps (nach Abbruch oder gleichzeitigem Lauf) kam mit in die Kopie, pruefen brach ab."""
        schreiben(os.path.join(self.quelle, "fertige-apps", "LIESMICH.md"))
        schreiben(os.path.join(self.quelle, "fertige-apps", ".bau-rest", "windows", "rest.zip"))
        ziel = os.path.join(self.temp, "kopie")
        weitergabe_bauen.bauen(ziel)
        self.assertEqual(os.listdir(os.path.join(ziel, "fertige-apps")), ["LIESMICH.md"])

    def main_ohne_gate(self, *argv):
        """weitergabe_bauen.main mit Attrappen für Tests und Design-Prüfung. -> Liste der gelaufenen Prüfungen."""
        import pruef_design
        import tests_laufen
        gelaufen = []
        with mock.patch.object(tests_laufen, "vor_dem_bau", lambda: gelaufen.append("tests")), \
             mock.patch.object(pruef_design, "vor_dem_bau", lambda: gelaufen.append("design")), \
             self.assertRaises(SystemExit):
            weitergabe_bauen.main(list(argv))
        return gelaufen

    def test_fremdes_ziel_bricht_vor_dem_gate_ab(self):
        """Fund 15: Ein fremder Ordner als Ziel brach erst nach voller Suite und Design-Prüfung ab."""
        ziel = os.path.join(self.temp, "fremd")
        schreiben(os.path.join(ziel, "fremd.txt"))
        self.assertEqual(self.main_ohne_gate(ziel), [])
        self.assertEqual(self.main_ohne_gate("--app", ziel), [])
        self.assertEqual(os.listdir(ziel), ["fremd.txt"])

    def test_fehlendes_lager_bricht_vor_dem_gate_ab(self):
        """Fund 15: Kopie mit docs oder App-Repo ohne Pyodide-Lager (die kleine Quelle hat keins) bricht vor dem Gate ab."""
        kopie = os.path.join(self.temp, "kopie")
        schreiben(os.path.join(kopie, weitergabe_bauen.MARKE), "")
        schreiben(os.path.join(kopie, "docs", "merk"))
        self.assertEqual(self.main_ohne_gate(kopie), [])
        self.assertEqual(self.main_ohne_gate("--app", os.path.join(self.temp, "app-repo")), [])

    def test_app_repo_mit_fund_bleibt_unveraendert(self):
        """Fund 16: app_repo_bauen schrieb direkt ins Ziel und prüfte erst danach; bei einem Fund blieb der Arbeitsbaum geändert."""
        schreiben(os.path.join(self.quelle, "LICENSE"), "Lizenz")
        schreiben(os.path.join(self.quelle, "mobil", "web", "APP-REPO.md"), "Anleitung")
        schreiben(os.path.join(self.quelle, "mobil", "web", "datenschutz.html"), "Datenschutz")
        ziel = os.path.join(self.temp, "app-repo")
        schreiben(os.path.join(ziel, ".git", "HEAD"))
        schreiben(os.path.join(ziel, "README.md"), "alt")

        def web_app_mit_fund(ordner, lager=""):
            """Attrappe für web_app_bauen: legt eine Datei mit privater Angabe nach docs."""
            schreiben(os.path.join(ordner, "docs", "x.txt"), f"Kontakt {self.MAIL}\n")
            return True
        with mock.patch.object(weitergabe_bauen, "web_app_bauen", web_app_mit_fund), self.assertRaises(SystemExit):
            weitergabe_bauen.app_repo_bauen(ziel)
        self.assertEqual(sorted(os.listdir(ziel)), [".git", "README.md"])
        with open(os.path.join(ziel, "README.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "alt")
        self.assertEqual(sorted(os.listdir(self.temp)), ["app-repo", "quelle"])      # kein Bauordner bleibt liegen


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class DesignPruefungImWebBau(unittest.TestCase):
    """Fund 14 (08.12.2026): except ImportError fing auch Fehler aus pruef_design selbst; ein fehlender Baustein wurde still zu „Bau ohne Prüfung“."""

    def main(self, vor_dem_bau):
        """web_bauen.main mit Attrappen für Tests, Bau und Größen; vor_dem_bau ersetzt pruef_design.vor_dem_bau."""
        from werkzeuge.bauen import web_bauen
        import pruef_design
        import tests_laufen
        with mock.patch.object(tests_laufen, "vor_dem_bau", lambda: None), mock.patch.object(pruef_design, "vor_dem_bau", vor_dem_bau), \
             mock.patch.object(web_bauen, "bauen", return_value={}), mock.patch.object(web_bauen, "groessen", return_value=(0, 0)), \
             mock.patch("builtins.print"):
            web_bauen.main([os.path.join(tempfile.gettempdir(), "web-attrappe")])

    def test_fehler_in_der_design_pruefung_schlaegt_durch(self):
        """Ein fehlender Baustein innerhalb der Design-Prüfung bricht den Bau ab."""
        def kaputt():
            """Attrappe: pruef_design findet einen eigenen Baustein nicht."""
            raise ModuleNotFoundError("fehlt", name="werkzeuge.lauf_sperre")
        with self.assertRaises(ModuleNotFoundError):
            self.main(kaputt)

    def test_ohne_pruef_design_baut_er_weiter(self):
        """In der Weitergabe-Kopie fehlt pruef_design.py: Bau ohne Design-Prüfung wie bisher."""
        with mock.patch.dict("sys.modules", {"pruef_design": None}):
            from werkzeuge.bauen import web_bauen
            import tests_laufen
            with mock.patch.object(tests_laufen, "vor_dem_bau", lambda: None), mock.patch.object(web_bauen, "bauen", return_value={}), \
                 mock.patch.object(web_bauen, "groessen", return_value=(0, 0)), mock.patch("builtins.print") as ausgabe:
                web_bauen.main([os.path.join(tempfile.gettempdir(), "web-attrappe")])
        self.assertIn("nicht dabei", " ".join(str(a) for a in ausgabe.call_args_list))


PRIVATES_NETZ = re.compile(r"\b(?:" + "192" + r"\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+|" + "Disk" + "station|" + re.escape(HEIMNETZ), re.I)


@unittest.skipIf(weitergabe_bauen is None or GIT is None, "nur im Quellprojekt mit git")
class DokuOhneHeimnetz(unittest.TestCase):
    """Fund F2 (12.12.2026): doku/ und tasks/ gehen nicht in die Weitergabe, stehen aber im Git; private Adressen und der NAS-Name
    gehören auch dort nicht hinein (CLAUDE.md „keine Heimnetz-Angaben … in Logs, Berichten“)."""

    def test_versionierte_doku_ohne_private_adressen(self):
        """Keine Datei unter doku/ oder tasks/ im Git nennt eine private IPv4 (192.168/172.16-31), den NAS-Namen oder die Heimnetz-Domäne."""
        dateien = subprocess.run([GIT, "ls-files", "-z", "--", "doku/*.md", "tasks/*.md"], cwd=weitergabe_bauen.QUELLE,
                                 capture_output=True, check=True).stdout.decode("utf-8").split("\0")
        funde = []
        for name in filter(None, dateien):
            with open(os.path.join(weitergabe_bauen.QUELLE, name), encoding="utf-8", errors="replace") as f:
                funde += [f"{name}:{nr}" for nr, zeile in enumerate(f, 1) if PRIVATES_NETZ.search(zeile)]
        self.assertEqual(funde, [])


if __name__ == "__main__":
    unittest.main()
