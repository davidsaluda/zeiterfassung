# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Aufbau des Anmeldedienstes (code-betrieb.md Punkt 11): ein Einstieg anmeldedienst.py und Teile nach Zuständigkeit im selben Ordner.

Geprüft wird, dass jeder Teil vollständig ist (kein Name ohne Definition), keiner den Einstieg oder app/ einbindet, der Einstieg alle Namen
weiter bereitstellt, die Tests und Werkzeuge über anmeldedienst.<name> nutzen, und Weitergabe und Ausrollen jeden Teil mitnehmen."""
import ast
import builtins
import fnmatch
import glob
import importlib
import os
import re
import symtable
import sys
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDNER = os.path.join(WURZEL, "anmeldedienst")
sys.path.insert(0, ORDNER)
sys.path.insert(0, WURZEL)
import anmeldedienst  # noqa: E402

EINSTIEG = "anmeldedienst"
TEILE = ("anmelde_grund", "anmelde_sitzungen", "anmelde_personen", "anmelde_mail", "anmelde_betrieb", "anmelde_weiterleitung", "anmelde_verwaltung")
ZEILEN_MAX = 1300                                          # kein Teil wieder so groß wie die alte Datei (4862 Zeilen)
MODUL_NAMEN = ("__file__", "__name__")


def quelle(name: str) -> str:
    """Quelltext eines Moduls im Ordner anmeldedienst/."""
    with open(os.path.join(ORDNER, name + ".py"), encoding="utf-8") as f:
        return f.read()


def oben_gebunden(baum: ast.Module) -> set:
    """Namen, die ein Modul auf oberster Ebene bindet (Definitionen, Zuweisungen, Importe)."""
    namen = set()
    for k in baum.body:
        if isinstance(k, (ast.FunctionDef, ast.ClassDef)):
            namen.add(k.name)
        elif isinstance(k, (ast.Import, ast.ImportFrom)):
            namen |= {(a.asname or a.name).split(".")[0] for a in k.names}
        else:
            namen |= {n.id for n in ast.walk(k) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    return namen


def undefinierte(name: str) -> list:
    """Globale Namen, die ein Modul liest, aber weder bindet noch als eingebaute Namen kennt (sonst NameError erst zur Laufzeit)."""
    text = quelle(name)
    bekannt = oben_gebunden(ast.parse(text)) | set(dir(builtins)) | set(MODUL_NAMEN)
    funde = []

    def bereich(tabelle):
        """Sammelt die Funde einer Symboltabelle und ihrer Kinder."""
        for s in tabelle.get_symbols():
            if s.is_referenced() and s.is_global() and s.get_name() not in bekannt:
                funde.append(f"{tabelle.get_name()}: {s.get_name()}")
        for kind in tabelle.get_children():
            bereich(kind)
    bereich(symtable.symtable(text, name + ".py", "exec"))
    return funde


class TeileDesAnmeldedienstes(unittest.TestCase):
    """Die Teile gibt es, sie sind klein, vollständig und hängen nur voneinander ab."""

    def test_teile_vorhanden_und_klein(self):
        dateien = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ORDNER, "*.py"))}
        self.assertEqual(dateien, {EINSTIEG, *TEILE})
        for name in (EINSTIEG, *TEILE):
            with self.subTest(name=name):
                self.assertLessEqual(quelle(name).count("\n"), ZEILEN_MAX)

    def test_kein_name_ohne_definition(self):
        for name in (EINSTIEG, *TEILE):
            with self.subTest(name=name):
                self.assertEqual(undefinierte(name), [])

    def test_teile_binden_weder_einstieg_noch_app_ein(self):
        """Der Einstieg läuft als __main__: bände ein Teil ihn ein, gäbe es seinen Zustand zweimal. Aus app/ kommt nichts (eigener Container-Teil)."""
        app = {os.path.splitext(n)[0] for n in os.listdir(os.path.join(WURZEL, "app")) if not n.startswith((".", "_"))}
        for name in TEILE:
            baum = ast.parse(quelle(name))
            eingebunden = {a.name.split(".")[0] for k in ast.walk(baum) if isinstance(k, ast.Import) for a in k.names}
            eingebunden |= {k.module.split(".")[0] for k in ast.walk(baum) if isinstance(k, ast.ImportFrom) and k.module}
            with self.subTest(name=name):
                self.assertNotIn(EINSTIEG, eingebunden)
                self.assertEqual(eingebunden & app, set())

    def test_teile_nur_von_vorn_nach_hinten(self):
        """Ein Teil bindet nur Teile ein, die in TEILE vor ihm stehen: keine Ringe beim Laden."""
        for i, name in enumerate(TEILE):
            baum = ast.parse(quelle(name))
            eingebunden = {a.name for k in baum.body if isinstance(k, ast.Import) for a in k.names}
            eingebunden |= {k.module for k in baum.body if isinstance(k, ast.ImportFrom)}
            with self.subTest(name=name):
                self.assertEqual({e for e in eingebunden if e in TEILE} - set(TEILE[:i]), set())


class EinstiegStelltNamenBereit(unittest.TestCase):
    """Tests und Werkzeuge nutzen anmeldedienst.<name>: jeder dieser Namen muss es weiter geben."""

    def test_namen_aus_tests_und_werkzeugen(self):
        muster = re.compile(r"\banmeldedienst\.([A-Za-z_][A-Za-z0-9_]*)")
        genutzt = set()
        for pfad in glob.glob(os.path.join(WURZEL, "tests", "*.py")) + glob.glob(os.path.join(WURZEL, "werkzeuge", "**", "*.py"), recursive=True) + glob.glob(
                os.path.join(WURZEL, "pruef_design.py")):   # glob: in der Quelltext-Kopie fehlen Werkzeuge
            with open(pfad, encoding="utf-8") as f:
                genutzt |= set(muster.findall(f.read()))
        genutzt -= {"py", "json", "css", "cssX", "log", "mjs"}   # Dateinamen wie anmeldedienst.py in Texten
        self.assertTrue(genutzt)
        self.assertEqual(sorted(n for n in genutzt if not hasattr(anmeldedienst, n)), [])


def definiert_im_einstieg() -> set:
    """Namen, die der Einstieg selbst definiert (def, class, Zuweisung), ohne die nur eingebundenen Namen der Teile."""
    namen = set()
    for k in ast.parse(quelle(EINSTIEG)).body:
        if isinstance(k, (ast.FunctionDef, ast.ClassDef)):
            namen.add(k.name)
        elif isinstance(k, (ast.Assign, ast.AnnAssign)):
            namen |= {n.id for n in ast.walk(k) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    return namen


def patch_ins_leere(text: str, eigene: set) -> list:
    """Aufrufe mock.patch.object(anmeldedienst, <name>, …) in text, die nur die Bindung im Einstieg ersetzen, obwohl der Name in einem Teil
    definiert ist (der Teil sähe den Ersatz nie): jeder Name, den der Einstieg nicht selbst definiert (auch aus einer Variablen), außer unter
    `if hasattr(anmeldedienst, …)`. -> Liste „Zeile: Aufruf“."""
    baum = ast.parse(text)
    eltern = {kind: k for k in ast.walk(baum) for kind in ast.iter_child_nodes(k)}

    def geprueft(k):
        """True, wenn ein umgebendes if erst prüft, ob der Einstieg den Namen hat."""
        while k in eltern:
            k = eltern[k]
            if isinstance(k, ast.If) and "hasattr(anmeldedienst," in ast.unparse(k.test):
                return True
        return False
    funde = []
    for k in ast.walk(baum):
        if isinstance(k, ast.Call) and ast.unparse(k.func).endswith("patch.object") and len(k.args) > 1 and ast.unparse(k.args[0]) == EINSTIEG:
            name = k.args[1]
            fest = isinstance(name, ast.Constant) and isinstance(name.value, str)
            if not (fest and name.value in eigene) and not geprueft(k):
                funde.append(f"{k.lineno}: {ast.unparse(k)[:80]}")
    return funde


class PatchZieleTreffen(unittest.TestCase):
    """Seit der Zerlegung ersetzt mock.patch.object(anmeldedienst, name) nur die Bindung im Einstieg; Tests ersetzen Namen der Teile im Teil."""

    def test_probe(self):
        eigene = {"dienst"}
        self.assertEqual(patch_ins_leere('mock.patch.object(anmeldedienst, "dienst")\n', eigene), [])
        self.assertTrue(patch_ins_leere('mock.patch.object(anmeldedienst, "mail_senden")\n', eigene))
        self.assertTrue(patch_ins_leere("mock.patch.object(anmeldedienst, name, huelle)\n", eigene))
        self.assertEqual(patch_ins_leere("if hasattr(anmeldedienst, name):\n    mock.patch.object(anmeldedienst, name, x)\n", eigene), [])
        self.assertEqual(patch_ins_leere('if hasattr(anmeldedienst, "X"):\n    mock.patch.object(anmeldedienst, "X", x)\n', eigene), [])

    def test_kein_patch_ins_leere(self):
        eigene = definiert_im_einstieg() | set(dir(builtins))
        funde = {}
        for pfad in sorted(glob.glob(os.path.join(WURZEL, "tests", "*.py"))):
            with open(pfad, encoding="utf-8") as f:
                treffer = patch_ins_leere(f.read(), eigene)
            if treffer:
                funde[os.path.basename(pfad)] = treffer
        self.assertEqual(funde, {})


class KopienNehmenAlleTeileMit(unittest.TestCase):
    """Weitergabe (Server-Zip) und Ausrollen spiegeln den Ordner anmeldedienst/ mit Ausschlusslisten; kein Teil darf darunter fallen."""

    def werkzeug(self, name: str):
        """Bauwerkzeug aus werkzeuge/bauen; in der Quelltext-Kopie fehlt es (dort übersprungen, wie test_weitergabe_nas)."""
        try:
            return importlib.import_module("werkzeuge.bauen." + name)
        except ImportError:
            self.skipTest("nur im Quellprojekt")

    def test_weitergabe_laesst_keinen_teil_weg(self):
        weitergabe_bauen = self.werkzeug("weitergabe_bauen")
        namen = [n + ".py" for n in (EINSTIEG, *TEILE)]
        self.assertEqual(weitergabe_bauen.OHNE_ANMELDEDIENST(ORDNER, namen), set())

    def test_ausrollen_laesst_keinen_teil_weg(self):
        zeiterfassung_ausrollen = self.werkzeug("zeiterfassung_ausrollen")
        self.assertIn("anmeldedienst", zeiterfassung_ausrollen.ORDNER)
        for name in (EINSTIEG, *TEILE):
            with self.subTest(name=name):
                self.assertFalse([m for m in zeiterfassung_ausrollen.OHNE if fnmatch.fnmatch(name + ".py", m)])


if __name__ == "__main__":
    unittest.main()
