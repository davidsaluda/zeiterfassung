# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Fassung „Server (Docker)“ (Anmeldedienst mit App) kommt als Zeiterfassung-Server-Docker.zip zu jedem Release (Auftrag 18.11.2026, Name seit 23.11.2026).
Geprüft wird: richtiger Inhalt, keine Daten oder Tests, compose.yaml passt zum Zip, keine Heimnetz-Angaben, Prüfsumme stimmt.
Dazu: die Dateien aus dem Stammordner, die in die Weitergabe-Kopie gehen."""
import hashlib
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile

try:
    from werkzeuge.bauen import weitergabe_bauen                                        # fehlt in der Weitergabe-Kopie selbst
except ImportError:
    weitergabe_bauen = None
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # tests/webtext.py (bei „-m unittest tests.test_weitergabe_nas“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class NasZip(unittest.TestCase):
    """Zeiterfassung-Server-Docker.zip: gebaut in einen Temp-Ordner, nie in fertige-apps/."""

    @classmethod
    def setUpClass(cls):
        """Baut das ZIP für den Server (Docker) und liest Dateiliste und compose.yaml."""
        cls.ordner = tempfile.mkdtemp()
        cls.zip = weitergabe_bauen.nas_zip_bauen(cls.ordner)
        with zipfile.ZipFile(cls.zip) as z:
            cls.namen = z.namelist()
            cls.compose = z.read("compose.yaml").decode("utf-8")

    @classmethod
    def tearDownClass(cls):
        """Entfernt den Temp-Ordner."""
        shutil.rmtree(cls.ordner, ignore_errors=True)

    def test_inhalt(self):
        for name in ("app/server.py", "app/web/index.html", *("app/web/" + n for n in webtext.skripte() + webtext.stile()), "anmeldedienst/anmeldedienst.py", "compose.yaml"):
            self.assertIn(name, self.namen)
        self.assertEqual([n for n in self.namen if n.endswith(".md") and "ANLEITUNG" in n], [])   # Anleitung nur noch im Wiki (Auftrag 22.11.2026)
        self.assertEqual([n for n in self.namen if n.startswith("pfoertner/")], [])   # kein Ordner unter dem alten Namen (kein Platzhalter)

    def test_ohne_daten_und_tests(self):
        verboten = [n for n in self.namen if n.startswith(("tests/", "data/")) or "__pycache__" in n
                    or n.endswith((".pyc", ".db", ".enc", ".tmp", ".sperre")) or os.path.basename(n) in ("pfoertner.json", "anmeldedienst.json", "sitzungen.json")
                    or "/personen/" in n or "/papierkorb/" in n]
        self.assertEqual(verboten, [])

    def test_compose_passt_zum_zip(self):
        """Die Ordner im Zip liegen neben compose.yaml: Sie müssen ohne Bearbeiten eingebunden werden, sonst bindet Docker leere Ordner ein."""
        for zeile in ("./app:/app:ro", "./anmeldedienst:/anmeldedienst:ro", "./data:/data", "./ablage:/ablage"):
            self.assertIn(zeile, self.compose)
        for rest in ("<ablage>", "wud.", "1.1.1.1", "8.8.8.8"):
            self.assertNotIn(rest, self.compose)
        self.assertNotIn("uebernahme", self.compose.lower())                     # keine Übernahme alter Datenordner, auch nicht als Kommentar
        self.assertIn("command: python -u /anmeldedienst/anmeldedienst.py", self.compose)

    def test_dns_nur_als_kommentar(self):
        """Keine fremde Adresse als Vorgabe: DNS nur auskommentiert mit Hinweis, eigenen einzutragen."""
        self.assertEqual([z for z in self.compose.splitlines() if "dns" in z and not z.lstrip().startswith("#")], [])
        self.assertIn("# eigenen DNS eintragen, nur nötig für das Synchronisieren über GitHub", self.compose)

    def test_compose_verweist_aufs_wiki(self):
        """Seit 22.11.2026 steht die Anleitung nur im Wiki: Der Kopf von compose.yaml nennt die volle Adresse der Seite Server-Docker."""
        self.assertTrue(self.compose.splitlines()[0].endswith("Anleitung: " + weitergabe_bauen.WIKI + "Server-Docker"))

    def test_name_des_anhangs(self):
        """Sichtbarer Name der Fassung ist „Server (Docker)“ (Entscheidung 23.11.2026): so heißt auch der Release-Anhang."""
        self.assertEqual(weitergabe_bauen.NAS_ZIP, "Zeiterfassung-Server-Docker.zip")
        self.assertEqual(os.path.basename(self.zip), "Zeiterfassung-Server-Docker.zip")

    def test_keine_heimnetz_angaben(self):
        with tempfile.TemporaryDirectory() as aus:
            with zipfile.ZipFile(self.zip) as z:
                z.extractall(aus)
            self.assertEqual(weitergabe_bauen.pruefen(aus), [])

    def test_pruefsumme_stimmt(self):
        with open(self.zip, "rb") as f:
            summe = hashlib.sha256(f.read()).hexdigest()
        with open(os.path.join(self.ordner, "Zeiterfassung-Server-Docker.zip.sha256"), encoding="utf-8") as f:
            self.assertEqual(f.read(), f"{summe}  Zeiterfassung-Server-Docker.zip\n")

    def test_weitergabe_pruefung_nimmt_das_zip_an(self):
        """Die volle Weitergabe kopiert fertige-apps/ mit: Das geprüfte Zip (seine Summe steht in LIESMICH) darf dort kein Fund sein, ein anderes Archiv schon."""
        with tempfile.TemporaryDirectory() as kopie:
            nas = os.path.join(kopie, "fertige-apps", "nas")
            os.makedirs(nas)
            shutil.copy(self.zip, nas)
            with open(self.zip, "rb") as f, open(os.path.join(kopie, "fertige-apps", "LIESMICH.md"), "w", encoding="utf-8") as liesmich:
                liesmich.write(f"| nas | `{hashlib.sha256(f.read()).hexdigest()}` |\n")
            self.assertEqual(weitergabe_bauen.pruefen(kopie), [])
            shutil.copy(self.zip, os.path.join(nas, "anderes.zip"))
            self.assertEqual(len(weitergabe_bauen.pruefen(kopie)), 1)


class VorlageOhneUebernahme(unittest.TestCase):
    """Entscheidung 23.11.2026: Neue Installationen fangen leer an. Vorlage und Anleitung für andere nennen keine Übernahme alter Datenordner
    (PFOERTNER_UEBERNAHME, /uebernahme); die Funktion im Code bleibt für den eigenen Umzug."""

    def test_vorlage_und_readme_ohne_uebernahme(self):
        """compose-vorschlag.yaml und anmeldedienst/README.md (beide gehen mit in Zip und Weitergabe): kein „uebernahme“, in keiner Schreibweise."""
        wurzel = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("compose-vorschlag.yaml", "README.md"):
            with open(os.path.join(wurzel, "anmeldedienst", name), encoding="utf-8") as f:
                text = f.read().lower()
            with self.subTest(datei=name):
                self.assertNotIn("uebernahme", text)
                self.assertNotIn("übernahme", text)


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class OhneListenDesAnmeldedienstes(unittest.TestCase):
    """Fund der Gegenprüfung 19.11.2026: Seit der Dienst neue Installationen in anmeldedienst.json führt, darf auch diese Liste nie in
    Weitergabe oder NAS-Zip geraten, ebenso wenig die Sperrdateien, die Sitzungen (ein lokaler Probelauf legt sie im Code-Ordner an) und Reste
    der Temp-Dateien beim Schreiben von Liste und Sitzungen (mkstemp ohne Endung: .anmeldedienst-…, .pfoertner-… bzw. .sitzungen-…)."""

    def test_listen_sperren_und_sitzungen_werden_nie_kopiert(self):
        privat = ["anmeldedienst.json", "pfoertner.json", "anmeldedienst.json.sperre", "pfoertner.json.sperre", "sitzungen.json",
                  "sitzungen.json.sperre", "anmeldedienst.json.tmp", ".anmeldedienst-k3x9q1", ".pfoertner-k3x9q1", ".sitzungen-k3x9q1", "personen", "papierkorb"]
        code = ["anmeldedienst.py", "anmeldedienst.css", "README.md", "compose-vorschlag.yaml"]
        ausgelassen = weitergabe_bauen.OHNE_ANMELDEDIENST("ordner", privat + code)
        self.assertEqual(sorted(ausgelassen), sorted(privat))


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class NasInFertigenApps(unittest.TestCase):
    """fertige_apps.py legt die NAS-Fassung mit Prüfsumme und Verweis aufs Wiki neben die anderen Apps."""

    def test_liesmich_zeile_mit_pruefsumme(self):
        from werkzeuge.bauen import fertige_apps
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, weitergabe_bauen.NAS_ZIP)
            with open(pfad, "wb") as f:
                f.write(b"zip")
            zeile = fertige_apps.nas_zeile(pfad)
        self.assertTrue(zeile.startswith("| [`nas`](nas/README.md) |") and zeile.endswith("|"))
        self.assertIn(f"`{hashlib.sha256(b'zip').hexdigest()}`", zeile)
        self.assertIn(fertige_apps.WIKI + "Server-Docker#installieren", zeile)
        self.assertNotIn("ANLEITUNG", zeile)                                        # Anleitung nur noch im Wiki (Auftrag 22.11.2026)

    def test_readme_fuer_nas(self):
        from werkzeuge.bauen import fertige_apps
        text = fertige_apps.readme("nas", "1")
        self.assertIn(fertige_apps.WIKI + "Server-Docker#neue-version-installieren", text)
        self.assertNotIn("ANLEITUNG", text)
        self.assertIsNone(weitergabe_bauen.VERBOTEN.search(text))


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class SperrlistenPassenZusammen(unittest.TestCase):
    """Auftrag 18.11.2026: Jeder private Name, den die fertigen Apps sperren (EINDEUTIG), ist auch in der Weitergabe gesperrt (VERBOTEN),
    in jeder Schreibweise. Die Namen selbst stehen nur in den beiden Listen, nicht in diesem Test (er geht mit in die Weitergabe)."""

    def test_eindeutige_namen_auch_in_der_weitergabe(self):
        from werkzeuge.bauen import fertige_apps
        woerter = [w for w in fertige_apps.EINDEUTIG.pattern.removeprefix("(?i)").split("|") if re.fullmatch(r"[A-Za-z-]+", w)]
        self.assertGreater(len(woerter), 5)
        for w in woerter:
            for text in (w, w.lower(), w.upper(), f"profil_{w.lower()}.py"):
                self.assertTrue(weitergabe_bauen.VERBOTEN.search(text), text)
                self.assertTrue(fertige_apps.EINDEUTIG.search(text), text)


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class NasZipBrichtAb(unittest.TestCase):
    """Ein Fund bricht ab, das alte Zip bleibt liegen (wie bei fertige_apps.py)."""

    def test_fund_laesst_altes_zip_stehen(self):
        with tempfile.TemporaryDirectory() as ordner:
            alt = os.path.join(ordner, weitergabe_bauen.NAS_ZIP)
            with open(alt, "wb") as f:
                f.write(b"alt")
            original = weitergabe_bauen.NAS_KOPF
            weitergabe_bauen.NAS_KOPF = "# Server unter " + "192" + ".168.1.5\n"      # landet in compose.yaml im Zip
            try:
                with self.assertRaises(SystemExit):
                    weitergabe_bauen.nas_zip_bauen(ordner)
            finally:
                weitergabe_bauen.NAS_KOPF = original
            with open(alt, "rb") as f:
                self.assertEqual(f.read(), b"alt")


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class StammDateienInDerKopie(unittest.TestCase):
    """ENTWICKLER.md geht mit in die Kopie und nennt „py -3.15 tests_laufen.py“: Ohne den Testläufer liefe der Befehl dort ins Leere."""

    def test_testlaeufer_und_seine_tests_gehen_mit(self):
        """Der Läufer steht bei den Dateien aus dem Stammordner, seine Tests sind nicht ausgelassen."""
        self.assertIn("tests_laufen.py", weitergabe_bauen.STAMM_DATEIEN)
        self.assertNotIn("test_tests_laufen.py", weitergabe_bauen.OHNE_TESTS)

    def test_pruefwerkzeuge_der_oberflaeche_gehen_mit(self):
        """Die Design-Prüfung (Skript, Zustände, Messskript) kommt mit, ihre Tests laufen sonst in der Kopie ins Leere; test_namen bleibt draußen."""
        self.assertLessEqual({"werkzeuge/pruefen/pruef_design.mjs", "werkzeuge/pruefen/chrome_schalter.mjs", "doku/design_pruefung.js"}, set(weitergabe_bauen.STAMM_DATEIEN))
        self.assertIn("werkzeuge/pruefen/zustaende", weitergabe_bauen.STAMM_ORDNER)
        self.assertIn("test_namen.py", weitergabe_bauen.OHNE_TESTS)
        for name in weitergabe_bauen.STAMM_ORDNER:
            self.assertTrue(os.path.isdir(os.path.join(weitergabe_bauen.QUELLE, name)), name)

    def test_gecko_stichprobe_bleibt_draussen(self):
        """Die Gecko-Stichprobe startet den Prüf-Dienst über pruef_design.py, das nicht in die Kopie kommt: Ihr Skript bliebe dort ohne
        Dienst (Rückgabe 2) und ihr Test wäre mit Firefox rot. Darum bleiben Skript und Test draußen."""
        self.assertNotIn("werkzeuge/pruefen/pruef_gecko.mjs", weitergabe_bauen.STAMM_DATEIEN)
        self.assertNotIn("pruef_design.py", weitergabe_bauen.STAMM_DATEIEN)
        self.assertIn("test_pruef_gecko.py", weitergabe_bauen.OHNE_TESTS)

    def test_webkit_stichprobe_bleibt_draussen(self):
        """Wie Gecko: Die WebKit-Stichprobe braucht pruef_design.py (Prüf-Dienst) und Playwright außerhalb des Repos. Skript, gemeinsames
        Modul und Test bleiben draußen."""
        for skript in ("werkzeuge/pruefen/pruef_webkit.mjs", "werkzeuge/pruefen/stichprobe_dienst.mjs"):
            self.assertNotIn(skript, weitergabe_bauen.STAMM_DATEIEN)
        self.assertIn("test_pruef_webkit.py", weitergabe_bauen.OHNE_TESTS)

    def test_jede_datei_gibt_es(self):
        """Ein Tippfehler in der Liste fiele sonst erst beim Bau auf."""
        for name in weitergabe_bauen.STAMM_DATEIEN:
            self.assertTrue(os.path.isfile(os.path.join(weitergabe_bauen.QUELLE, name)), name)

    def test_mobil_ohne_python_zwischenstand(self):
        """Testläufe legen in mobil/ __pycache__ mit Rechnerpfaden an; kopiert, bräche die Abschlussprüfung den Bau ab."""
        self.assertEqual(weitergabe_bauen.OHNE_MOBIL("x", ["__pycache__", "a.pyc", "README.md"]), {"__pycache__", "a.pyc"})


if __name__ == "__main__":
    unittest.main()
