# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tests für tests/chrome_lauf.py (Wiederholung bei leerer Chrome-Ausgabe, Fehler nur einmal messen), ohne echten Browser."""
import os
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import chrome_lauf  # noqa: E402


def lauf(stdout="", stderr="", code=0):
    """Ein fertiger Chrome-Lauf."""
    return subprocess.CompletedProcess([], code, stdout, stderr)


GUT = '<pre id="aus">{}</pre>'


class DumpDom(unittest.TestCase):
    """dump_dom wiederholt leere Läufe mit frischem Profil und nennt die Ursache."""

    def starter(self, antworten):
        """Fälscht subprocess.run: gibt die Antworten der Reihe nach zurück (Ausnahmen werden geworfen) und merkt sich die Befehle."""
        self.befehle = []

        def starten(befehl, **_):
            """Ersatz für subprocess.run."""
            self.befehle.append(befehl)
            a = antworten[len(self.befehle) - 1]
            if isinstance(a, BaseException):
                raise a
            return a
        return starten

    def test_leerer_lauf_wird_wiederholt_mit_neuem_profil(self):
        """Erst leer, dann Ergebnis: zweiter Start, anderes Profil, eine Pause."""
        pausen = []
        aus = chrome_lauf.dump_dom("c", "seite.html", "/o", starten=self.starter([lauf(""), lauf(GUT)]), schlafen=pausen.append)
        self.assertIn("{}", aus.stdout)
        self.assertEqual(2, len(self.befehle))
        self.assertNotEqual(self.befehle[0][4], self.befehle[1][4])
        self.assertEqual([chrome_lauf.PAUSE], pausen)

    def test_leeres_pre_zaehlt_als_leer(self):
        """`<pre id="aus"></pre>` ist kein Ergebnis."""
        aus = chrome_lauf.dump_dom("c", "s", "/o", versuche=2, starten=self.starter([lauf('<pre id="aus"></pre>'), lauf(GUT)]), schlafen=lambda _: None)
        self.assertEqual(2, len(self.befehle))
        self.assertIn("{}", aus.stdout)

    def test_ohne_ergebnis_nennt_code_und_fehlerausgabe(self):
        """Nach allen Versuchen leer: Lauf zurück, stderr nennt Rückgabecode und Chrome-Fehler."""
        aus = chrome_lauf.dump_dom("c", "s", "/o", versuche=2, starten=self.starter([lauf("", "kaputt", 5)] * 2), schlafen=lambda _: None)
        self.assertEqual(2, len(self.befehle))
        self.assertIn("Rückgabecode 5", aus.stderr)
        self.assertIn("kaputt", aus.stderr)

    def test_zeitgrenze_wird_wiederholt_und_am_ende_gemeldet(self):
        """Nur Zeitgrenzen: AssertionError mit Hinweis, nicht TimeoutExpired."""
        zeit = subprocess.TimeoutExpired("c", 1)
        with self.assertRaisesRegex(AssertionError, "abgebrochen"):
            chrome_lauf.dump_dom("c", "s", "/o", versuche=2, starten=self.starter([zeit, zeit]), schlafen=lambda _: None)
        self.assertEqual(2, len(self.befehle))


class EinmalMessen(unittest.TestCase):
    """einmal_messen misst genau einmal, auch bei Fehlern."""

    def test_fehler_wird_nicht_neu_gemessen(self):
        """Zweiter Aufruf nach Fehlschlag wirft denselben Fehler ohne neue Messung."""
        zaehler = []

        def messung():
            """Zählt Aufrufe und scheitert."""
            zaehler.append(1)
            raise AssertionError("weg")
        m = chrome_lauf.einmal_messen(messung)
        for _ in range(3):
            with self.assertRaisesRegex(AssertionError, "weg"):
                m()
        self.assertEqual(1, len(zaehler))

    def test_erfolg_wird_gemerkt(self):
        """Erfolg kommt gleich zurück, ohne neue Messung."""
        zaehler = []
        def messung():
            """Zählt Aufrufe."""
            zaehler.append(1)
            return {"a": 1}
        m = chrome_lauf.einmal_messen(messung)
        self.assertEqual(m(), m())
        self.assertEqual(1, len(zaehler))


if __name__ == "__main__":
    unittest.main()
