# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Durchgang Dauerlauf 3, Android (handy_start.py): Der Start öffnet die Datenbank nur einmal, auch wenn der feste Port belegt ist, gibt den Port bei einem
Fehler nach dem Binden wieder frei, und update_pfad übersteht ein gerade geleertes update_bereit."""
import os
import shutil
import socket
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_android_nacharbeit_3011 import _handy_start  # noqa: E402


class DienstStart(unittest.TestCase):
    """_dienst_erstellen und _starten mit dem echten server-Modul in einem Wegwerf-Datenordner."""

    def setUp(self):
        """Datenordner, Umgebung und frisch geladenes handy_start."""
        self.daten = tempfile.mkdtemp(prefix="ze-dauer3-")
        patch = mock.patch.dict(os.environ, {"HO_DATEN": self.daten, "HO_PLATTFORM": "android"})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(shutil.rmtree, self.daten, True)
        import server
        self.server = server
        self.hs = _handy_start()

    def test_belegter_port_oeffnet_die_datenbank_einmal(self):
        """Ist HANDY_ANSCHLUSS belegt, weicht der Start aus, ohne die Datenbank ein zweites Mal zu öffnen (die erste bliebe offen)."""
        with socket.socket() as fremd:
            fremd.bind(("127.0.0.1", 0))
            fremd.listen()
            belegt = fremd.getsockname()[1]
            with mock.patch.object(self.hs, "HANDY_ANSCHLUSS", belegt), mock.patch.object(self.server, "Db", wraps=self.server.Db) as db_klasse:
                httpd, _ = self.hs._dienst_erstellen(self.server, self.daten, "geheim")
            try:
                self.assertEqual(db_klasse.call_count, 1)
                self.assertNotEqual(httpd.server_address[1], belegt)
                self.assertEqual(httpd.server_address[0], "127.0.0.1")
            finally:
                httpd.server_close()

    def test_fehler_nach_dem_binden_gibt_den_port_frei(self):
        """Scheitert der Start nach dem Binden (etwa die Umstellung des Ordners), bleibt der Port nicht belegt: „Erneut versuchen“ bekäme sonst einen anderen Ursprung."""
        gebunden = []
        echt = self.server.erstellen

        def merken(*a):
            """Ruft server.erstellen und merkt den Dienst."""
            ergebnis = echt(*a)
            gebunden.append(ergebnis[0])
            return ergebnis
        with mock.patch.dict(self.hs._zustand, clear=True), mock.patch.object(self.server, "erstellen", merken), \
                mock.patch("routen.ziele.ordner_bestand_umstellen", side_effect=RuntimeError("kaputt")), mock.patch.object(self.hs, "HANDY_ANSCHLUSS", 0):
            with self.assertRaises(RuntimeError):
                self.hs._starten(self.daten, "", "", "lokal", None, "android", "geheim")
        self.assertEqual(len(gebunden), 1)
        self.assertEqual(gebunden[0].socket.fileno(), -1)           # geschlossen


class UpdatePfad(unittest.TestCase):
    """update_pfad(beim_start) fällt nicht um, wenn update_bereit zwischen paket_pfad und dem Lesen geleert wurde (Ladevorgang im Hintergrund)."""

    def test_leeres_update_bereit(self):
        """Ein leeres update_bereit heißt: kein Paket, also "" statt eines Fehlers."""
        hs = _handy_start()
        from daten import update
        with mock.patch.dict(hs._zustand, {"daten": "x"}), mock.patch.object(update, "paket_pfad", return_value="/p.apk"), \
                mock.patch("daten.sicherung.geraet_lesen", return_value={"update_bereit": None, "update_abgelehnt": ""}):
            self.assertEqual(hs.update_pfad(True), "")
            self.assertEqual(hs.update_pfad(False), "/p.apk")


if __name__ == "__main__":
    unittest.main()


class UpdateAbbruchMeldet(unittest.TestCase):
    """Update.installieren: Scheitert abandonSession selbst, muss melden trotzdem laufen (sonst bliebe LAEUFT gesetzt und „Jetzt installieren“ tot)."""

    def test_abandon_session_ist_abgesichert(self):
        """abandonSession steht in einem eigenen try mit catch (RuntimeException) vor melden(ABGELEHNT)."""
        pfad = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "Update.java")
        with open(pfad, encoding="utf-8") as f:
            java = f.read()
        stelle = java.index("installer.abandonSession(nummer)")
        self.assertRegex(java[stelle - 40:stelle + 200], r"try \{\s*installer\.abandonSession\(nummer\);\s*\} catch \(RuntimeException")
