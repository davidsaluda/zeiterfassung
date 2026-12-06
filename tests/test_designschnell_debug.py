# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, designschnell: Lastwächter (werkzeuge/pruefen/lastwaechter.py) und schnellere Prüfläufe."""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "werkzeuge", "pruefen"))
try:
    import lastwaechter
except ImportError:                                                # fehlt in der Weitergabe-Kopie
    lastwaechter = None
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tests_laufen  # noqa: E402

# Testdateien, die einen teuren Lauf (Chrome, gebaute Web-App) einmal je Prozess zwischenspeichern: Ihre Klassen dürfen nicht in Methoden
# geteilt werden, sonst wiederholt jeder Prozess den ganzen Lauf (gemessen 29.11.2026: 291 s und 221 s für rund 65 s und 8 s Arbeit).
EIN_LAUF_JE_KLASSE = {
    "test_gegen_starthaenger": ("Starthaenger",),
    "test_gegen_tagblatt_2511": ("KeinSofortSpeichern", "Vorbelegung", "Mehr", "Karten", "Freigabe", "Speichern", "OhneVermerkUndVorlagen"),
}


@unittest.skipIf(lastwaechter is None, "nur im Quellprojekt")
class Lastwaechter(unittest.TestCase):
    """CPU-Last über eine Messdauer, Urteil „frei“ unter der Grenze, sonst „voll“, mit Rückgabecode."""

    def test_auslastung_aus_zwei_staenden(self):
        """Kernzeit enthält die Leerlaufzeit (GetSystemTimes): 100 Ticks gesamt, davon 25 Leerlauf, sind 75 % Last."""
        self.assertAlmostEqual(lastwaechter.auslastung((0, 0, 0), (25, 60, 40)), 75.0)

    def test_auslastung_ohne_vergangene_zeit_ist_null(self):
        """Gleiche Stände (keine Zeit vergangen) teilen nicht durch 0."""
        self.assertEqual(lastwaechter.auslastung((5, 9, 9), (5, 9, 9)), 0.0)

    def test_grenze_85_ist_voll(self):
        """Unter 85 % frei, ab 85 % voll."""
        self.assertEqual(lastwaechter.urteil(84.9), lastwaechter.FREI)
        self.assertEqual(lastwaechter.urteil(85.0), lastwaechter.VOLL)
        self.assertEqual(lastwaechter.urteil(0.0), lastwaechter.FREI)

    def test_rueckgabe_und_ausgabe(self):
        """frei: Rückgabe 0, voll: 1; das erste Wort der Ausgabe ist das Urteil."""
        for last, code, wort in ((40.0, 0, "frei"), (97.0, 1, "voll")):
            ausgabe = io.StringIO()
            with mock.patch.object(lastwaechter, "messen", return_value=last), contextlib.redirect_stdout(ausgabe):
                self.assertEqual(lastwaechter.main([]), code)
            self.assertEqual(ausgabe.getvalue().split()[0], wort)

    def test_messdauer_ab_werk_30_sekunden(self):
        """Ohne Schalter misst er 30 s; --sekunden ändert die Dauer."""
        with mock.patch.object(lastwaechter, "messen", return_value=10.0) as m, contextlib.redirect_stdout(io.StringIO()):
            lastwaechter.main([])
            lastwaechter.main(["--sekunden", "2"])
        self.assertEqual([c.args[0] for c in m.call_args_list], [30, 2])

    def test_unbekannte_option_ist_fehler(self):
        """Falsche Eingabe misst nicht und endet mit 2."""
        with mock.patch.object(lastwaechter, "messen") as m, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lastwaechter.main(["--sekunden", "0"]), 2)
            self.assertEqual(lastwaechter.main(["--quatsch"]), 2)
        m.assert_not_called()

    def test_nicht_messbar_ist_fehler(self):
        """Lässt sich die Last nicht lesen (z. B. kein Windows), endet er mit 2 statt „frei“ zu raten."""
        with mock.patch.object(lastwaechter, "messen", side_effect=OSError("nicht lesbar")), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lastwaechter.main([]), 2)

    def test_ueberlauf_beim_messen_ist_fehler(self):
        """OverflowError aus time.sleep endet mit 2 und Anleitung statt Traceback."""
        fehler = io.StringIO()
        with mock.patch.object(lastwaechter, "messen", side_effect=OverflowError("sleep length is too large")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(fehler):
            self.assertEqual(lastwaechter.main([]), 2)
        self.assertIn(lastwaechter.ANLEITUNG, fehler.getvalue())

    def test_last_knapp_unter_grenze_abgerundet(self):
        """84,6 % ist „frei“ und erscheint als 84 %, nie als „frei (CPU 85 %)“."""
        ausgabe = io.StringIO()
        with mock.patch.object(lastwaechter, "messen", return_value=84.6), contextlib.redirect_stdout(ausgabe):
            self.assertEqual(lastwaechter.main([]), 0)
        self.assertEqual(ausgabe.getvalue().strip(), "frei (CPU 84 %)")

    @unittest.skipUnless(os.name == "nt", "GetSystemTimes nur unter Windows")
    def test_echte_messung_liegt_zwischen_0_und_100(self):
        """Eine kurze echte Messung liefert einen Prozentwert."""
        self.assertTrue(0.0 <= lastwaechter.messen(0.3) <= 100.0)


class TeureLaeufeEinmalJeKlasse(unittest.TestCase):
    """Der Testläufer startet Klassen mit gemeinsamem Lauf als Ganzes, nie Methode für Methode."""

    def test_klassen_bleiben_zusammen(self):
        """testklassen() gibt für diese Klassen keine einzeln startbaren Methoden zurück (setUpClass hält sie zusammen)."""
        for modul, klassen in EIN_LAUF_JE_KLASSE.items():
            gefunden = tests_laufen.testklassen(modul)
            for klasse in klassen:
                with self.subTest(modul=modul, klasse=klasse):
                    self.assertIn(klasse, gefunden)
                    self.assertEqual(gefunden[klasse], [])


if __name__ == "__main__":
    unittest.main()
