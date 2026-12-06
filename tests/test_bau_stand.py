# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Bau nur bei geänderten Eingaben: Prüfsumme, Stand, NAS-Zip stabil (bau_stand.py, weitergabe_bauen.nas_zip_bauen)."""
import os
import shutil
import tempfile
import time
import unittest

try:
    from werkzeuge.bauen import bau_stand
    from werkzeuge.bauen import weitergabe_bauen
except ImportError:                                                # fehlt in der Weitergabe-Kopie selbst
    bau_stand = weitergabe_bauen = None


@unittest.skipIf(bau_stand is None, "nur im Quellprojekt")
class BauStand(unittest.TestCase):
    """Summe ändert sich bei Inhalt, Name und Werkzeug, nicht bei Zwischenständen."""

    def setUp(self):
        """Legt einen Temp-Ordner mit app/a.py, skript.py und einem Cache-Ordner an und merkt den Pfad der Stand-Datei."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        os.makedirs(os.path.join(self.ordner, "app", "__pycache__"))
        self.schreiben("app/a.py", "x")
        self.schreiben("skript.py", "y")
        self.stand = os.path.join(self.ordner, "build", "stand.json")

    def schreiben(self, name, text):
        """Schreibt den Text in die Datei name im Temp-Ordner."""
        with open(os.path.join(self.ordner, name), "w") as f:
            f.write(text)

    def summe(self, extra=""):
        """Liefert die Summe über app und skript.py im Temp-Ordner, mit optionalem Zusatz."""
        return bau_stand.summe(("app", "skript.py"), extra, self.ordner)

    def test_gleich_und_aenderungen(self):
        s = self.summe()
        self.assertEqual(s, self.summe())
        self.schreiben("app/__pycache__/a.pyc", "zwischenstand")
        self.assertEqual(s, self.summe())                           # Zwischenstand zählt nicht
        self.assertNotEqual(s, self.summe("PyInstaller 7"))        # anderes Werkzeug
        self.schreiben("skript.py", "z")
        self.assertNotEqual(s, self.summe())                        # Bauskript geändert
        self.schreiben("skript.py", "y")
        self.schreiben("app/neu.py", "")
        self.assertNotEqual(s, self.summe())                        # neue Datei

    def test_version_ist_eingabe(self):
        """Version steht in app/urheber.py: Änderung dort ändert die Summe der echten Eingaben."""
        for fassung, eingaben in bau_stand.EINGABEN.items():
            self.assertIn("app", eingaben, fassung)

    def test_jede_eingabe_gibt_es(self):
        """Eine gelöschte Eingabe zählte als „fehlt“ still weiter mit (19.11.2026: Bauskript einer entfernten Fassung): Jeder Pfad muss im Projekt liegen."""
        for fassung, eingaben in bau_stand.EINGABEN.items():
            for pfad in eingaben:
                self.assertTrue(os.path.exists(os.path.join(bau_stand.QUELLE, pfad)), f"{fassung}: {pfad}")

    def test_aktuell_nur_mit_ausgabe_und_gleicher_summe(self):
        aus = os.path.join(self.ordner, "aus.exe")
        s = self.summe()
        self.assertFalse(bau_stand.aktuell("w", aus, s, self.stand))   # nichts gemerkt
        bau_stand.merken("w", s, self.stand)
        self.assertFalse(bau_stand.aktuell("w", aus, s, self.stand))   # Ausgabe fehlt
        self.schreiben("aus.exe", "b")
        self.assertTrue(bau_stand.aktuell("w", aus, s, self.stand))
        self.assertFalse(bau_stand.aktuell("w", aus, self.summe("x"), self.stand))
        self.assertFalse(bau_stand.aktuell("l", aus, s, self.stand))   # andere Fassung
        with open(self.stand, "w") as f:
            f.write("kaputt")
        self.assertFalse(bau_stand.aktuell("w", aus, s, self.stand))   # kaputter Stand = bauen


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class NasZipStabil(unittest.TestCase):
    """Gleicher Inhalt: gleiche Datei, nicht neu geschrieben."""

    def test_zweiter_bau_laesst_datei_unberuehrt(self):
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        zip1 = weitergabe_bauen.nas_zip_bauen(ordner)
        with open(zip1, "rb") as f:
            inhalt = f.read()
        os.utime(zip1, (1e9, 1e9))
        time.sleep(0.05)
        weitergabe_bauen.nas_zip_bauen(ordner)
        with open(zip1, "rb") as f:
            self.assertEqual(inhalt, f.read())
        self.assertEqual(1e9, os.path.getmtime(zip1))               # nicht neu geschrieben
        self.assertFalse(os.path.exists(zip1 + ".tmp"))


@unittest.skipUnless(os.name == "nt", "Die Desktop-Fassung gibt es nur für Windows")
class DesktopBauOhneBauStand(unittest.TestCase):
    """In der Weitergabe-Kopie fehlt bau_stand.py (STAMM_DATEIEN): desktop_bauen.py baut dann immer, statt mit AttributeError abzubrechen."""

    def setUp(self):
        """Lädt desktop_bauen.py frisch, ohne bau_stand (wie in der Weitergabe-Kopie) und mit einem Leerordner statt dist/ und build/."""
        import importlib.util
        from unittest import mock
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "werkzeuge/bauen/desktop_bauen.py")
        spec = importlib.util.spec_from_file_location("desktop_bauen_probe", pfad)
        self.modul = importlib.util.module_from_spec(spec)
        with mock.patch.dict("sys.modules", {"werkzeuge.bauen.bau_stand": None}):        # None: der Import scheitert wie in der Kopie
            spec.loader.exec_module(self.modul)
        self.modul.QUELLE, self.modul.ZIEL = self.ordner, os.path.join(self.ordner, "dist")    # nie das echte dist/ oder build/ anfassen

    def test_baut_ohne_bau_stand(self):
        from unittest import mock
        modul = self.modul
        self.assertIsNone(modul.bau_stand)
        modul.MINDEST_PYTHON = (0, 0)                                       # der Test prüft bau_stand, nicht die Python-Fassung des Testlaufs
        pyinstaller = mock.Mock(__version__=modul.PYINSTALLER)
        with (mock.patch.dict("sys.modules", {"PyInstaller": pyinstaller}),
              mock.patch("importlib.metadata.version", return_value=modul.WEBVIEW),
              mock.patch.object(modul, "sqlite_dll", return_value=os.path.join(self.ordner, "sqlite3.dll")),    # kein Netz im Test
              mock.patch.object(modul, "openssl_dlls", return_value={n: os.path.join(self.ordner, n) for n in modul.OPENSSL_DLLS}),   # ohne Ablage
              mock.patch.object(modul.subprocess, "run") as lauf):
            ausgabe = modul.bauen()
        lauf.assert_called_once()
        self.assertEqual(os.path.join(self.ordner, "dist", "Zeiterfassung", "Zeiterfassung.exe"), ausgabe)

    def test_hinweis_nennt_die_verlangte_python_fassung(self):
        """Der Hinweis bei zu altem Python schlägt genau die verlangte Fassung vor (früher stand dort fest „py -3.14“)."""
        self.modul.MINDEST_PYTHON = (99, 0)
        with self.assertRaises(SystemExit) as ende:
            self.modul.bauen()
        self.assertIn("py -99.0 werkzeuge/bauen/desktop_bauen.py", str(ende.exception))

if __name__ == "__main__":
    unittest.main()
