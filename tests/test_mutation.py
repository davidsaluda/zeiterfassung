# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Mutationstest-Werkzeug werkzeuge/pruefen/mutation.py: findet die Fundstellen im Text (Kopf und Kommentare bleiben),
liefert feste Kennungen und mutiert nie im Projektordner."""
import os
import unittest

try:
    from werkzeuge.pruefen import mutation
except ImportError:                                                # fehlt in der Weitergabe-Kopie
    mutation = None

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
QUELLE = ("# Kopf bleibt\n"
          "GRENZE = 80  # Kommentar bleibt\n"
          "def quote(ho, ist):\n"
          "    \"\"\"Text 5 bleibt.\"\"\"\n"
          "    if ist <= 0 and ho > 0:\n"
          "        return 0\n"
          "    return min(GRENZE, ho * 100 // ist + 1)\n")


@unittest.skipIf(mutation is None, "Prüfwerkzeug fehlt in dieser Kopie")
class Fundstellen(unittest.TestCase):
    """Prüft, dass die Mutationsprüfung jede Fundstelle mit Kennung und Art findet und nur diese Stelle ändert."""
    def setUp(self):
        """Alle Mutanten der kleinen Quelle, nach Kennung."""
        self.liste = list(mutation.mutanten("probe.py", QUELLE))
        self.mutanten = {m.kennung: m for m in self.liste}

    def test_kennungen_und_arten(self):
        """Vergleich, Rechenzeichen, Konstante, und/oder, return und min/max werden gefunden, mit Datei:Zeile:Spalte:Art (Spalte des Zeichens ab 0)."""
        self.assertIn("probe.py:5:11:vergleich", self.mutanten)
        self.assertIn("probe.py:5:16:und_oder", self.mutanten)
        self.assertIn("probe.py:2:9:konstante_plus", self.mutanten)
        self.assertIn("probe.py:7:11:min_max", self.mutanten)
        self.assertIn("probe.py:7:39:rechnen", self.mutanten)
        self.assertIn("probe.py:6:15:return_none", self.mutanten)
        self.assertEqual(len(self.mutanten), len(self.liste), "Kennungen eindeutig")

    def test_nur_die_fundstelle_aendert_sich(self):
        """Kopf, Kommentar und Docstring bleiben, nur das eine Zeichen wechselt."""
        neu = self.mutanten["probe.py:5:11:vergleich"].quelle
        self.assertEqual(neu, QUELLE.replace("ist <= 0", "ist < 0"))
        self.assertEqual(self.mutanten["probe.py:2:9:konstante_plus"].quelle, QUELLE.replace("= 80", "= 81"))
        self.assertEqual(self.mutanten["probe.py:7:11:min_max"].quelle, QUELLE.replace("min(", "max("))

    def test_texte_und_wahrheitswerte_bleiben(self):
        """Die 5 im Docstring und True/False sind keine Fundstellen."""
        self.assertFalse(any(m.zeile == 4 for m in self.mutanten.values()))
        self.assertEqual(list(mutation.mutanten("b.py", "X = True\n")), [])

    def test_jede_mutante_uebersetzbar(self):
        """Jede gelieferte Mutante lässt sich übersetzen und unterscheidet sich vom Original."""
        for m in self.mutanten.values():
            compile(m.quelle, "probe.py", "exec")
            self.assertNotEqual(m.quelle, QUELLE)


@unittest.skipIf(mutation is None, "Prüfwerkzeug fehlt in dieser Kopie")
class RotesTor(unittest.TestCase):
    """Prüft, dass die Meldung bei roter unveränderter Kopie jeden roten Test nennt."""
    def test_nennt_die_roten_tests(self):
        """Ist die unveränderte Kopie rot, nennt die Meldung jeden roten Test (vorher nur das Ende der Ausgabe, die Namen fehlten)."""
        ausgabe = "FAIL: test_a (tests.test_x.K.test_a)" + chr(10) + "x" * 5000 + chr(10) + "ERROR: test_b (tests.test_y.K.test_b)" + chr(10)
        self.assertEqual(mutation.rote_tests(ausgabe), ["FAIL: test_a (tests.test_x.K.test_a)", "ERROR: test_b (tests.test_y.K.test_b)"])


@unittest.skipIf(mutation is None, "Prüfwerkzeug fehlt in dieser Kopie")
class Arbeitsordner(unittest.TestCase):
    """Prüft, dass die Mutationsprüfung einen Arbeitsordner im Projekt ablehnt."""
    def test_nie_im_projekt(self):
        """Ein Arbeitsordner im Projekt wird abgelehnt, einer außerhalb nicht."""
        with self.assertRaises(ValueError):
            mutation.arbeitsordner_pruefen(os.path.join(WURZEL, "build", "mut"))
        mutation.arbeitsordner_pruefen(os.path.join(os.path.dirname(WURZEL), "anderswo"))


if __name__ == "__main__":
    unittest.main()
