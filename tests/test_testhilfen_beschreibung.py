# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Öffentlicher Quelltext: Testklassen und Hilfsfunktionen der Tests ab tests/test_l* tragen eine kurze Beschreibung (Docstring).

Methoden test_* sind ausgenommen, ihr Name sagt schon, was sie prüfen."""
import ast
import glob
import os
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


if __name__ == "__main__":
    unittest.main()
