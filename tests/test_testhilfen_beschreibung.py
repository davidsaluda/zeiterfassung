# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Öffentlicher Quelltext: Testklassen und Hilfsfunktionen der Tests ab tests/test_l* tragen eine kurze Beschreibung (Docstring).

Methoden test_* sind ausgenommen, ihr Name sagt schon, was sie prüfen."""
import ast
import glob
import os
import re
import unittest

TESTORDNER = os.path.dirname(os.path.abspath(__file__))
AB_BUCHSTABE = "l"
VORSILBE = "test_"
KNOTEN = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def dateien_im_bereich():
    """Liefert die Pfade der Testdateien test_*.py, deren Name nach „test_“ ab AB_BUCHSTABE beginnt."""
    alle = sorted(glob.glob(os.path.join(TESTORDNER, VORSILBE + "*.py")))
    return [p for p in alle if os.path.basename(p)[len(VORSILBE):] >= AB_BUCHSTABE]


def ohne_beschreibung(pfad):
    """Liefert „Datei:Zeile Name“ jeder Klasse und Funktion ohne Docstring außer test_*-Methoden."""
    with open(pfad, encoding="utf-8") as f:
        baum = ast.parse(f.read())
    name = os.path.basename(pfad)
    return [f"{name}:{n.lineno} {n.name}" for n in ast.walk(baum)
            if isinstance(n, KNOTEN) and not n.name.startswith("test") and ast.get_docstring(n) is None]


class TesthilfenBeschrieben(unittest.TestCase):
    """Prüft, dass jede Testklasse und Hilfsfunktion ab tests/test_l* eine Beschreibung hat."""

    def test_jede_klasse_und_hilfe_hat_docstring(self):
        fehlend = [z for p in dateien_im_bereich() for z in ohne_beschreibung(p)]
        self.assertEqual(fehlend, [], f"{len(fehlend)} ohne Beschreibung")


class LeereDatenbankAusVorlage(unittest.TestCase):
    """Werkzeug-Fund 5 (08.12.2026): Eine leere Datenbank für einen Test kommt aus tests/vorlage.frisch (Kopie), nicht aus einem neuen Schema je Test.
    Das Anlegen selbst prüfen test_db, test_sicherung und die Umstellungstests über eigene Wege."""

    def test_kein_neues_schema_im_temp_ordner(self):
        """Kein Test legt mit Db(os.path.join(tempfile.mkdtemp(), …)) eine leere Datenbank neu an."""
        muster = re.compile(r"Db\(os\.path\.join\(tempfile\.mkdtemp\(\)")
        funde = []
        for pfad in sorted(set(glob.glob(os.path.join(TESTORDNER, VORSILBE + "*.py"))) - {os.path.abspath(__file__)}):
            with open(pfad, encoding="utf-8") as f:
                funde += [f"{os.path.basename(pfad)}:{n}" for n, zeile in enumerate(f, 1) if muster.search(zeile)]
        self.assertEqual([], funde)

    def test_standard_db_statt_drei_zeilen(self):
        """Werkzeug-Fund 7 (Rest): Regeln ab Werk samt Aufräumen und leere Datenbank kommen aus vorlage.standard_db, nicht je Test in drei Zeilen."""
        muster = re.compile(r"konfig\.zuruecksetzen\(\)\s+self\.addCleanup\(konfig\.zuruecksetzen\)\s+self\.db = (vorlage\.)?frisch\(\)"
                            r"|self\.addCleanup\(konfig\.zuruecksetzen\)\s+konfig\.zuruecksetzen\(\)\s+self\.db = (vorlage\.)?frisch\(\)")
        funde = []
        for pfad in sorted(glob.glob(os.path.join(TESTORDNER, VORSILBE + "*.py"))):
            with open(pfad, encoding="utf-8") as f:
                funde += [os.path.basename(pfad)] * len(muster.findall(f.read()))
        self.assertEqual([], funde)


class GemeinsameTestkoerper(unittest.TestCase):
    """Werkzeug-Fund 7 (Rest): Dienst starten, Gerät anlegen, JSON-Anfrage und rohe Anfrage stehen in vorlage.py und testhilfen.py, nicht je Test kopiert."""
    KOPIEN = {
        "Dienst je Klasse": r"cls\.ordner = tempfile\.mkdtemp\(\)\s+cls\.httpd, cls\.db = server\.erstellen\(cls\.ordner, 0\)\s+cls\.port = cls\.httpd\.server_address\[1\]\s+threading\.Thread\(target=cls\.httpd\.serve_forever, (kwargs=SERVER_TAKT, )?daemon=True\)",
        "Dienst je Klasse ohne Ordner": r"cls\.httpd, cls\.db = server\.erstellen\(tempfile\.mkdtemp\(\), 0\)\s+cls\.port = cls\.httpd\.server_address\[1\]\s+threading\.Thread\(target=cls\.httpd\.serve_forever, kwargs=SERVER_TAKT, daemon=True\)\.start\(\)\s+\n",
        "Dienst je Test": r"self\.ordner = tempfile\.mkdtemp\(\)\s+self\.httpd, self\.db = server\.erstellen\(self\.ordner, 0\)\s+self\.port = self\.httpd\.server_address\[1\]\s+threading\.Thread\(target=self\.httpd\.serve_forever, daemon=True\)\.start\(\)\s+self\.addCleanup\(self\.httpd\.server_close\)\s+self\.addCleanup\(self\.httpd\.shutdown\)",
        "Dienst mit Plattform": r"\"HO_PLATTFORM\": \"server\"\}\)\s+self\.umgebung\.start\(\)\s+self\.httpd, _ = server\.erstellen\(tempfile\.mkdtemp\(\), 0\)\s+threading\.Thread\(target=self\.httpd\.serve_forever, daemon=True\)",
        "Gerät anlegen": r"os\.makedirs\((\w+)\)\s+db = Db\(os\.path\.join\(\1, \"[\w.]+\"\), sicherung\.geraet_lesen\(\1\)\[\"geraet\"\]\)\s+sicherung\.passwort_setzen\(\1, \w+\)[^\n]*\s+return db, \1\n",
        "JSON-Anfrage": r"HTTPConnection\(\"127\.0\.0\.1\", self\.port, timeout=\d+\)\s+try:\s+c\.request\(methode, pfad, body=json\.dumps\(daten\)\.encode\(\) if daten is not None else None, headers=\{\"Content-Type\": \"application/json\"(, \*\*\(kopf or \{\}\))?\}\)\s+r = c\.getresponse\(\)\s+return r\.status, json\.loads\(r\.read\(\)\)",
        "rohe Anfrage": r"s\.sendall\(anfrage\)\s+teile = \[\]",
    }

    def test_keine_kopie_der_gemeinsamen_koerper(self):
        """Keine Testdatei außer test_testhilfen_beschreibung selbst enthält einen dieser Körper noch einmal."""
        funde = []
        for pfad in sorted(set(glob.glob(os.path.join(TESTORDNER, VORSILBE + "*.py"))) - {os.path.abspath(__file__)}):
            with open(pfad, encoding="utf-8") as f:
                text = f.read()
            funde += [f"{os.path.basename(pfad)}: {name}" for name, muster in self.KOPIEN.items() if re.search(muster, text)]
        self.assertEqual([], funde)


if __name__ == "__main__":
    unittest.main()
