# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wackel-Tests P1/P2 (14.12.2026): Unter Last scheiterte das Verbinden der Test-Clients mit WinError 10048, weil Windows die kurzlebigen
Anschlüsse ausgingen (Tausende Verbindungen im TIME_WAIT aus parallelen Läufen). tests/testhilfen (auch über tests/vorlage geladen) versucht das Verbinden dann erneut;
andere Fehler gehen sofort durch, nach der Grenze kommt der ursprüngliche Fehler."""
import http.client
import os
import subprocess
import sys
import unittest
import urllib.error
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "app"))
sys.path.insert(0, HIER)
from tests import testhilfen  # noqa: E402

BELEGT = OSError(10048, "belegt")
BELEGT.winerror = testhilfen.ANSCHLUSS_BELEGT


class NeuversuchBeimVerbinden(unittest.TestCase):
    """HTTPConnection.connect (auch für urllib) wiederholt nur WinError 10048, begrenzt."""

    def setUp(self):
        """Kein echtes Warten zwischen den Versuchen."""
        pause = mock.patch.object(testhilfen.time, "sleep")
        pause.start()
        self.addCleanup(pause.stop)

    def _verbinden(self, fehler: list):
        """Ruft das eingebaute connect mit einem Ersatz auf, der die Fehler der Reihe nach wirft und danach gelingt; liefert die Zahl der Aufrufe."""
        aufrufe = []

        def roh(_self):
            """Ersatz für das echte connect: wirft die nächsten Fehler, dann gelingt es."""
            aufrufe.append(1)
            if len(aufrufe) <= len(fehler):
                raise fehler[len(aufrufe) - 1]
        testhilfen._mit_neuversuch(roh)(http.client.HTTPConnection("127.0.0.1", 1))
        return len(aufrufe)

    def test_eingebaut_und_nur_einmal(self):
        self.assertTrue(getattr(http.client.HTTPConnection.connect, "neuversuch", False))
        vorher = http.client.HTTPConnection.connect
        testhilfen.neuversuch_einbauen()
        self.assertIs(http.client.HTTPConnection.connect, vorher)

    def test_belegt_wird_wiederholt(self):
        self.assertEqual(self._verbinden([BELEGT, BELEGT, BELEGT]), 4)

    def test_anderer_fehler_sofort(self):
        with self.assertRaises(ConnectionRefusedError):
            self._verbinden([ConnectionRefusedError()])

    def test_grenze_dann_ursprungsfehler(self):
        with self.assertRaises(OSError) as fall:
            self._verbinden([BELEGT] * testhilfen.VERBINDEN_VERSUCHE)
        self.assertEqual(fall.exception.winerror, testhilfen.ANSCHLUSS_BELEGT)


# Testdateien, die im eigenen Prozess (tests_laufen.py) echt über http.client verbinden und den Neuversuch selbst laden müssen
MIT_VERBINDUNG = ("test_ablage", "test_daten_kern", "test_update_laden", "test_gegen_testserver_debug")
EINGEBAUT = "import http.client, tests.{0}; print(getattr(http.client.HTTPConnection.connect, 'neuversuch', False))"


class NeuversuchUeberall(unittest.TestCase):
    """Jede Testdatei mit echter Verbindung hat den Neuversuch, und keine wiederholt ihn ein zweites Mal selbst."""

    def test_eigener_prozess_hat_neuversuch(self):
        stamm = os.path.dirname(HIER)
        umgebung = dict(os.environ, PYTHONPATH=os.path.join(stamm, "app"))
        for datei in MIT_VERBINDUNG:
            with self.subTest(datei):
                if not os.path.exists(os.path.join(HIER, datei + ".py")):          # Debug-Tests fehlen in der Weitergabe-Kopie
                    self.skipTest(f"{datei} nicht in dieser Fassung")
                lauf = subprocess.run([sys.executable, "-c", EINGEBAUT.format(datei)], cwd=stamm, env=umgebung, capture_output=True, text=True,
                                      timeout=120)
                self.assertEqual(lauf.stdout.strip().splitlines()[-1:], ["True"], lauf.stderr[-500:])

    def test_ablage_wiederholt_nicht_doppelt(self):
        from tests import test_ablage
        fehler = urllib.error.URLError(BELEGT)
        ersatz = mock.Mock(side_effect=fehler)
        ablage = mock.Mock(adresse="http://127.0.0.1:1")
        with mock.patch.object(test_ablage.urllib.request, "urlopen", ersatz), mock.patch("time.sleep"), self.assertRaises(urllib.error.URLError):
            test_ablage.Ablage.anfrage(ablage, "GET", "/")
        self.assertEqual(ersatz.call_count, 1)


if __name__ == "__main__":
    unittest.main()
