# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 6 (26.12.2026) zur Android-Hülle: Speicher des Geräts voll.

Beobachtet im Emulator (Füll-Datei auf /data): „Jetzt sichern“ und „Jetzt synchronisieren“ meldeten „Das Sicherungsziel ist nicht erreichbar“, obwohl der
Speicher des Geräts selbst voll war (die temporäre Kopie der Datenbank scheitert, bevor das Ziel berührt wird). Richtig ist „kein Speicherplatz mehr frei“,
und der Fehler gehört mit Art ins Protokoll. Alle Daten sind erfunden."""
import errno
import os
import sqlite3
import tempfile
import threading
import unittest
import unittest.mock

import pruefdaten
import server
from daten import protokoll, sicherung, sync
from daten.db import Db
from tests import testhilfen
from tests.speicherziel import TestZiel
from tests.vorlage import SERVER_TAKT

PASSWORT = "Nur-ein-Test-2033"
VOLL = OSError(errno.ENOSPC, "No space left on device")
STATUS_NICHT_ERREICHBAR = 503


class SpeicherDesGeraetsVoll(unittest.TestCase):
    """Ein OSError vor dem Ziel (lokaler Speicher) wird als „kein Speicherplatz“ gemeldet, nicht als „Ziel nicht erreichbar“."""

    @classmethod
    def setUpClass(cls):
        """Senkt die Schlüssel-Runden und startet einen Server mit Prüfdatensatz und einem Ziel im Speicher."""
        cls.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        pruefdaten.befuellen(cls.db)
        cls.httpd.RequestHandlerClass.handy_ziel = TestZiel("drive")
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stellt die Schlüssel-Runden wieder her, hält den Server an und schließt ihn."""
        sicherung.RUNDEN = cls.runden
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        """Stellt die Fassung „android“ ein und legt das Passwort der Sicherung fest."""
        os.environ["HO_PLATTFORM"] = "android"
        self.js("POST", "/api/handysicherung/passwort", {"passwort": PASSWORT})

    def tearDown(self):
        """Entfernt die Fassung aus der Umgebung."""
        os.environ.pop("HO_PLATTFORM", None)

    def js(self, methode, pfad, daten=None):
        """Schickt Daten als JSON und liefert Status und gelesene JSON-Antwort."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten, timeout=20)

    def test_jetzt_sichern_bei_vollem_geraet(self):
        with unittest.mock.patch.object(Db, "sicherung_bytes", side_effect=VOLL):
            s, d = self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertEqual((s, d["fehler"]), (STATUS_NICHT_ERREICHBAR, sicherung.ZIEL_VOLL))

    def test_jetzt_sichern_sqlite_voll(self):
        """Scheitert die SQLite-Kopie mit „database or disk is full“ (kein OSError), gilt ebenfalls „kein Speicherplatz“."""
        verbindung = unittest.mock.MagicMock()
        verbindung.backup.side_effect = sqlite3.OperationalError("database or disk is full")
        with unittest.mock.patch("daten.db_sicherung.sqlite3.connect", return_value=verbindung), unittest.mock.patch("daten.db_sicherung.nur_besitzer"):
            s, d = self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertEqual((s, d["fehler"]), (STATUS_NICHT_ERREICHBAR, sicherung.ZIEL_VOLL))

    def test_sqlite_gesperrt_bleibt_speicherfehler(self):
        """Eine gesperrte Datenbank ist kein voller Speicher: sie bleibt beim allgemeinen Text (server)."""
        with unittest.mock.patch.object(Db, "sicherung_bytes", side_effect=sqlite3.OperationalError("database is locked")):
            s, d = self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertEqual((s, d["fehler"]), (STATUS_NICHT_ERREICHBAR, server.SPEICHERFEHLER_SCHREIBEN))

    def test_jetzt_synchronisieren_bei_vollem_geraet(self):
        with unittest.mock.patch.object(sync, "synchronisieren", side_effect=VOLL):
            s, d = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual((s, d["fehler"]), (STATUS_NICHT_ERREICHBAR, sicherung.ZIEL_VOLL))

    def test_anderer_fehler_bleibt_nicht_erreichbar(self):
        with unittest.mock.patch.object(Db, "sicherung_bytes", side_effect=OSError(errno.EIO, "E/A")):
            s, d = self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertEqual((s, d["fehler"]), (STATUS_NICHT_ERREICHBAR, sicherung.ZIEL_WEG))

    def test_text_nennt_nicht_nur_das_ziel(self):
        """Der Text gilt auch für den Speicher des Geräts (das Ziel wurde dann nie berührt)."""
        self.assertIn("Gerät", sicherung.ZIEL_VOLL)

    def test_sicherungsdatei_bei_vollem_speicher(self):
        with unittest.mock.patch.object(TestZiel, "namen", return_value=["x.sicherung"]), unittest.mock.patch.object(TestZiel, "lesen", side_effect=VOLL):
            s, d = self.js("GET", "/api/handysicherung/datei/x.sicherung")
        self.assertEqual((s, d["fehler"]), (STATUS_NICHT_ERREICHBAR, sicherung.ZIEL_VOLL))

    def test_syncdatei_bei_vollem_speicher(self):
        os.environ["HO_PLATTFORM"] = "browser"
        with unittest.mock.patch.object(server.Handler, "_eigene_syncdatei", side_effect=VOLL):
            s, d = self.js("GET", "/api/abgleich/datei")
        self.assertEqual((s, d["fehler"]), (STATUS_NICHT_ERREICHBAR, sicherung.ZIEL_VOLL))

    def test_fehler_steht_im_protokoll(self):
        with unittest.mock.patch.object(protokoll, "melden") as melden, unittest.mock.patch.object(Db, "sicherung_bytes", side_effect=VOLL):
            self.js("POST", "/api/handysicherung/jetzt", {})
        self.assertTrue(any("OSError" in str(aufruf) for aufruf in melden.call_args_list))

    def test_sicherungsdatei_fehler_steht_im_protokoll(self):
        with unittest.mock.patch.object(protokoll, "melden") as melden, unittest.mock.patch.object(TestZiel, "namen", return_value=["x.sicherung"]), \
                unittest.mock.patch.object(TestZiel, "lesen", side_effect=VOLL):
            self.js("GET", "/api/handysicherung/datei/x.sicherung")
        self.assertTrue(any("OSError" in str(aufruf) for aufruf in melden.call_args_list))

    def test_syncdatei_fehler_steht_im_protokoll(self):
        os.environ["HO_PLATTFORM"] = "browser"
        with unittest.mock.patch.object(protokoll, "melden") as melden, unittest.mock.patch.object(server.Handler, "_eigene_syncdatei", side_effect=VOLL):
            self.js("GET", "/api/abgleich/datei")
        self.assertTrue(any("OSError" in str(aufruf) for aufruf in melden.call_args_list))

    def test_ablage_fehler_steht_im_protokoll(self):
        os.environ["HO_PLATTFORM"] = "server"
        with unittest.mock.patch.object(protokoll, "melden") as melden, unittest.mock.patch.object(TestZiel, "sync_namen", side_effect=VOLL):
            s, d = self.js("GET", "/api/ablage")
        self.assertEqual((s, d["fehler"]), (STATUS_NICHT_ERREICHBAR, sicherung.ZIEL_VOLL))
        self.assertTrue(any("OSError" in str(aufruf) for aufruf in melden.call_args_list))


if __name__ == "__main__":
    unittest.main()
