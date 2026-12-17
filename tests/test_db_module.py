# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Datenbank ist nach Zuständigkeit auf Module verteilt (db_schema, db_pruefung, db_sync, db_sicherung). Die Schnittstelle bleibt:
Alles aus den Modulen ist weiter über daten.db erreichbar (dasselbe Objekt), und jede Fassung (Web, Desktop, Android) liefert die Module mit."""
import ast
import importlib
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
APP = os.path.join(WURZEL, "app")
sys.path.insert(0, WURZEL)
from werkzeuge.bauen import desktop_bauen, web_bauen  # noqa: E402
from daten import db  # noqa: E402

MODULE = ("db_schema", "db_pruefung", "db_sync", "db_sicherung")
GRADLE = os.path.join(WURZEL, "mobil", "android", "app", "build.gradle")


def eigene_namen(modul: str) -> list:
    """Namen, die das Modul selbst festlegt (Funktionen, Klassen, Zuweisungen auf oberster Ebene), ohne Importe."""
    with open(os.path.join(APP, "daten", modul + ".py"), encoding="utf-8") as f:
        baum = ast.parse(f.read())
    namen = []
    for k in baum.body:
        if isinstance(k, (ast.FunctionDef, ast.ClassDef)):
            namen.append(k.name)
        elif isinstance(k, (ast.Assign, ast.AnnAssign)):
            ziele = k.targets if isinstance(k, ast.Assign) else [k.target]
            namen += [n.id for z in ziele for n in ast.walk(z) if isinstance(n, ast.Name)]
    return namen


class SchnittstelleBleibt(unittest.TestCase):
    """Importe anderer Module (from daten.db import …, dbmod.<Name>) laufen unverändert."""

    def test_jeder_name_der_module_ueber_db_erreichbar(self):
        for modul in MODULE:
            m = importlib.import_module("daten." + modul)
            for name in eigene_namen(modul):
                with self.subTest(modul=modul, name=name):
                    self.assertIs(getattr(db, name), getattr(m, name))

    def test_db_erbt_die_teile(self):
        for modul, klasse in (("db_schema", "SchemaTeil"), ("db_sync", "SyncTeil"), ("db_sicherung", "SicherungTeil")):
            self.assertTrue(issubclass(db.Db, getattr(importlib.import_module("daten." + modul), klasse)), klasse)

    def test_ein_schema_schloss(self):
        from daten import db_schema
        self.assertIs(db._SCHEMA_SCHLOSS, db_schema._SCHEMA_SCHLOSS)


class FassungenLiefernDieModule(unittest.TestCase):
    """Web-App (app.zip), Desktop (PyInstaller) und Android (Chaquopy) nehmen die neuen Module mit."""

    def test_web(self):
        quellen = {os.path.relpath(p, APP).replace(os.sep, "/") for p in web_bauen.python_quellen(APP)}
        self.assertLessEqual({f"daten/{m}.py" for m in MODULE}, quellen)

    def test_desktop(self):
        self.assertLessEqual({f"daten.{m}" for m in MODULE}, desktop_bauen.app_module())

    def test_android(self):
        with open(GRADLE, encoding="utf-8") as f:
            text = f.read()
        block = text.split('srcDir "../../../app"', 1)[1].split("}", 1)[0]        # die Python-Quellen für Chaquopy bis zum Ende des Blocks
        self.assertEqual(re.findall(r'exclude "([^"]+)"', block), ["web/**"])


if __name__ == "__main__":
    unittest.main()
