# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 30.11.2026, Team fix-werkzeug: Sperrliste der Windows-App auch in den gepackten App-Modulen (PYZ, Befund 41) und
kein Python-Quelltext im Projekt mit ungültigen Escape-Folgen (SyntaxWarning im vollen Lauf), Gradle-Zuweisungen (Befund 50)."""
import ast
import importlib.util
import marshal
import os
import re
import sys
import unittest
import warnings
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
MIT_PYINSTALLER = importlib.util.find_spec("PyInstaller") is not None
PRIVAT = "10" + ".0.0.1"                                    # zusammengesetzt wie HEIMNETZ
HEIMNETZ = "Disk" + "station"                               # zusammengesetzt: sonst träfe die Sperrliste diese Datei selbst
OHNE = (".git", "node_modules", "build", "dist", ".venv", "__pycache__", "graphify-out")


class FremdesPyz:
    """PYZ-Archiv der exe als Attrappe: {Modul: Quelltext}; extract(raw=True) liefert wie PyInstaller die marshal-Bytes."""

    def __init__(self, module: dict):
        """module: {Importname: Python-Quelltext}."""
        self.module = module
        self.toc = {name: None for name in module}

    def extract(self, name: str, raw: bool = False) -> bytes:
        """Code des Moduls als marshal-Bytes (nur raw wird gebraucht)."""
        return marshal.dumps(compile(self.module[name], name, "exec"))


@unittest.skipUnless(MIT_PYINSTALLER and os.path.isfile(os.path.join(WURZEL, "werkzeuge", "bauen", "fertige_apps.py")),
                     "braucht PyInstaller (Bauwerkzeug) und fertige_apps.py (nur im Quellprojekt)")
class SperrlisteImPyz(unittest.TestCase):
    """Befund 41: Die App-Module liegen in der exe einzeln zlib-gepackt im PYZ; ohne Entpacken griffe das Muster dort nie."""

    def inhalt(self, module: dict) -> dict:
        """fertige_apps.paket_inhalt gegen eine exe mit einem PYZ aus module (kein Ordner _internal)."""
        from PyInstaller.archive.readers import PKG_ITEM_PYZ
        from werkzeuge.bauen import fertige_apps
        exe = mock.Mock(toc={"PYZ.pyz": (0, 0, 0, 1, PKG_ITEM_PYZ)}, extract=lambda name: b"gepackt",
                        open_embedded_archive=lambda name: FremdesPyz(module))
        with mock.patch("PyInstaller.archive.readers.CArchiveReader", lambda pfad: exe), \
                mock.patch("werkzeuge.bauen.desktop_bauen.ordner_dateien", lambda pfad: {}):
            return fertige_apps.paket_inhalt("x.exe")

    def test_app_modul_im_pyz_wird_gefunden(self):
        from werkzeuge.bauen import fertige_apps
        inhalt = self.inhalt({"daten.db": f"ZIEL = '{HEIMNETZ}'\n"})
        funde = [f for name, daten in inhalt.items() for f in fertige_apps.funde("x.exe:" + name, daten)]
        self.assertTrue(any(HEIMNETZ in f for f in funde), funde)

    def test_fremde_module_bleiben_draussen(self):
        """Standardbibliothek und pywebview: dort träfen die allgemeinen Muster zufällig (fertige_apps.FREMD)."""
        inhalt = self.inhalt({"ipaddress": f"X = '{PRIVAT}'\n", "server": "Y = 1\n"})
        self.assertEqual(sorted(inhalt), ["PYZ.pyz", "PYZ.pyz/server"])


class GradleOhneVeralteteZuweisung(unittest.TestCase):
    """Befund 50: „gradlew assembleDebug --warning-mode all“ meldete für app/build.gradle Zeile 18, 46 und 51 die veraltete Form „propName value“
    (entfällt in Gradle 10). Diese drei Eigenschaften stehen mit Zuweisung da."""

    def test_zuweisung_statt_aufruf(self):
        with open(os.path.join(WURZEL, "mobil", "android", "app", "build.gradle"), encoding="utf-8") as f:
            gradle = f.read()
        for muster in (r'^\s*namespace = "', r"^\s*signingConfig = ", r"^\s*buildConfig = true$"):
            with self.subTest(muster=muster):
                self.assertRegex(gradle, re.compile(muster, re.M))


class KeineUngueltigenEscapes(unittest.TestCase):
    """Im vollen Lauf stand „<unknown>:277: SyntaxWarning: invalid escape sequence“ (tests/test_brueckenez_debug.py, ast.parse ohne Dateiname)."""

    def test_kein_python_quelltext_mit_syntaxwarning(self):
        funde = []
        for ordner, unter, dateien in os.walk(WURZEL):
            unter[:] = [u for u in unter if u not in OHNE]
            for datei in (d for d in dateien if d.endswith(".py")):
                pfad = os.path.join(ordner, datei)
                with open(pfad, encoding="utf-8") as f, warnings.catch_warnings(record=True) as w:
                    warnings.simplefilter("always")
                    ast.parse(f.read())
                funde += [f"{os.path.relpath(pfad, WURZEL)}:{x.lineno}: {x.message}" for x in w if issubclass(x.category, SyntaxWarning)]
        self.assertEqual([], funde)


if __name__ == "__main__":
    unittest.main()
