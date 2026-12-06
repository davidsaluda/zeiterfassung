# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, designschnell: Grenzfälle des Lastwächters und Vollständigkeit der Einmal-je-Klasse-Läufe."""
import ast
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "werkzeuge", "pruefen"))
try:
    import lastwaechter
except ImportError:                                                # fehlt in der Weitergabe-Kopie
    lastwaechter = None


def _still(funktion, *argumente):
    """Ruft funktion ohne Ausgabe auf; gibt (Rückgabe, stdout, stderr) zurück."""
    aus, fehler = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(fehler):
        ergebnis = funktion(*argumente)
    return ergebnis, aus.getvalue(), fehler.getvalue()


@unittest.skipIf(lastwaechter is None, "nur im Quellprojekt")
class LastwaechterGrenzen(unittest.TestCase):
    """Rechnung und Eingaben an den Rändern: volle Last, Leerlauf, große Zähler, unsinnige Messdauern."""

    def test_volle_last_ohne_leerlauf_ist_100(self):
        """Kein Leerlauf-Tick in der Messung: 100 % und „voll“."""
        prozent = lastwaechter.auslastung((10, 50, 50), (10, 150, 100))
        self.assertAlmostEqual(prozent, 100.0)
        self.assertEqual(lastwaechter.urteil(prozent), lastwaechter.VOLL)

    def test_nur_leerlauf_ist_0(self):
        """Alle Kernzeit war Leerlauf: 0 % und „frei“."""
        prozent = lastwaechter.auslastung((0, 0, 0), (200, 200, 0))
        self.assertAlmostEqual(prozent, 0.0)
        self.assertEqual(lastwaechter.urteil(prozent), lastwaechter.FREI)

    def test_grosse_64_bit_zaehler_bleiben_genau(self):
        """Zähler nach Wochen Laufzeit (nahe 2**63): nur die Differenz zählt, kein Genauigkeitsverlust."""
        basis = 2 ** 62
        prozent = lastwaechter.auslastung((basis, basis, basis), (basis + 30, basis + 80, basis + 20))
        self.assertAlmostEqual(prozent, 70.0)

    def test_messen_nutzt_differenz_ueber_die_dauer(self):
        """messen() schläft genau die Dauer und rechnet aus dem Stand davor und danach."""
        with mock.patch.object(lastwaechter, "systemzeiten", side_effect=[(0, 0, 0), (50, 100, 100)]), \
                mock.patch.object(lastwaechter.time, "sleep") as schlafen:
            self.assertAlmostEqual(lastwaechter.messen(7), 75.0)
        schlafen.assert_called_once_with(7)

    def test_bruchteil_sekunden_erlaubt(self):
        """--sekunden 0.5 ist gültig und wird als Zahl weitergereicht."""
        with mock.patch.object(lastwaechter, "messen", return_value=1.0) as m:
            code, _, _ = _still(lastwaechter.main, ["--sekunden", "0.5"])
        self.assertEqual(code, lastwaechter.CODE_FREI)
        m.assert_called_once_with(0.5)

    def test_unsinnige_messdauer_endet_mit_2_ohne_messung(self):
        """Negativ, keine Zahl, NaN, fehlender Wert, Zusatzargument: Rückgabe 2, keine Messung, Anleitung auf stderr."""
        for argumente in (["--sekunden", "-1"], ["--sekunden", "abc"], ["--sekunden", "nan"], ["--sekunden"],
                          ["--sekunden", "5", "x"], ["5"]):
            with self.subTest(argumente=argumente), mock.patch.object(lastwaechter, "messen") as m:
                code, aus, fehler = _still(lastwaechter.main, argumente)
                self.assertEqual(code, lastwaechter.CODE_FEHLER)
                self.assertEqual(aus, "")
                self.assertIn("--sekunden", fehler)
                m.assert_not_called()

    def test_unendliche_messdauer_endet_mit_2_statt_traceback(self):
        """--sekunden inf (oder 1e300) darf nicht mit OverflowError aus time.sleep abstürzen, sondern endet mit 2."""
        for wert in ("inf", "1e300"):
            with self.subTest(wert=wert), mock.patch.object(lastwaechter, "systemzeiten", return_value=(0, 0, 0)):
                try:
                    code, _, _ = _still(lastwaechter.main, ["--sekunden", wert])
                except OverflowError as fehler:
                    self.fail(f"Traceback statt Rückgabe 2: {fehler}")
                self.assertEqual(code, lastwaechter.CODE_FEHLER)

    def test_ausgabeformat(self):
        """Ausgabe genau „frei (CPU 42 %)“ bzw. „voll (CPU 97 %)“, eine Zeile."""
        for last, erwartet in ((42.0, "frei (CPU 42 %)\n"), (97.0, "voll (CPU 97 %)\n")):
            with self.subTest(last=last), mock.patch.object(lastwaechter, "messen", return_value=last):
                _, aus, _ = _still(lastwaechter.main, [])
                self.assertEqual(aus, erwartet)

    def test_fehlender_windows_zugang_endet_mit_2(self):
        """Ohne ctypes.windll (anderes System) meldet er „nicht lesbar“ und gibt 2 zurück."""
        with mock.patch.object(lastwaechter, "systemzeiten", side_effect=AttributeError("windll")), \
                mock.patch.object(lastwaechter.time, "sleep"):
            code, aus, fehler = _still(lastwaechter.main, ["--sekunden", "1"])
        self.assertEqual(code, lastwaechter.CODE_FEHLER)
        self.assertEqual(aus, "")
        self.assertIn("nicht lesbar", fehler)

    def test_als_skript_mit_rueckgabecode(self):
        """Aufruf als Programm mit falscher Eingabe endet mit Rückgabe 2 (sys.exit), nicht 0."""
        import subprocess
        lauf = subprocess.run([sys.executable, os.path.join(WURZEL, "werkzeuge", "pruefen", "lastwaechter.py"), "--quatsch"],
                              capture_output=True, timeout=60)
        self.assertEqual(lauf.returncode, 2)


def _chrome_klassen(pfad: str) -> dict:
    """Klassen einer Testdatei mit Dekorator MIT_CHROME (teurer Chrome-Lauf), die von TestCase erben: Name -> Namen der Basisklassen."""
    with open(pfad, encoding="utf-8") as datei:
        baum = ast.parse(datei.read())
    klassen = {}
    for knoten in baum.body:
        if isinstance(knoten, ast.ClassDef) and "MIT_CHROME" in [ast.unparse(d) for d in knoten.decorator_list]:
            basen = [ast.unparse(b) for b in knoten.bases]
            if any(b.endswith("TestCase") for b in basen):
                klassen[knoten.name] = basen
    return klassen


class EinLaufJeKlasseVollstaendig(unittest.TestCase):
    """Keine Chrome-Klasse vergessen: Jede TestCase-Klasse der teuren Dateien misst einmal je Klasse (setUpClass)."""

    def test_jede_tagblatt_klasse_hat_eine_messung(self):
        """Alle Chrome-Klassen in test_gegen_tagblatt_2511 erben EineMessung vor TestCase (sonst ruft super() nicht)."""
        klassen = _chrome_klassen(os.path.join(WURZEL, "tests", "test_gegen_tagblatt_2511.py"))
        self.assertTrue(klassen)
        for name, basen in klassen.items():
            with self.subTest(klasse=name):
                self.assertIn("EineMessung", basen)
                self.assertLess(basen.index("EineMessung"), len(basen) - 1)

    def test_starthaenger_hat_setupclass(self):
        """Die Klasse Starthaenger baut ihren Lauf in setUpClass."""
        with open(os.path.join(WURZEL, "tests", "test_gegen_starthaenger.py"), encoding="utf-8") as datei:
            baum = ast.parse(datei.read())
        klasse = next(k for k in baum.body if isinstance(k, ast.ClassDef) and k.name == "Starthaenger")
        self.assertIn("setUpClass", [f.name for f in klasse.body if isinstance(f, ast.FunctionDef)])


if __name__ == "__main__":
    unittest.main()
