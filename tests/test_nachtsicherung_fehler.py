# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gescheiterte Nachtsicherung sichtbar (Prüfung 3, Runde 2): Der letzte Versuch wird gemerkt (Zeit, ok, ohne interne Details), die Seite
Sicherung zeigt ihn als Fehler, „Zu tun“ meldet ihn sofort rot. Server, Windows und Android; die Web-App ohne Server zeigt nichts, die Demo auch nicht.
Nur Wegwerf-Ordner und erfundene Tage, nie die echte Datenbank."""
import contextlib
import http.client
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date
from unittest import mock

import server
from daten import db as dbmod
from kern import zutun
from daten import konfig
from daten import sicherung
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402
from test_hilfe import hilfe, abschnitt  # noqa: E402

HEUTE = date(2031, 6, 18)


class Versuch(unittest.TestCase):
    """tagessicherung merkt das Ergebnis und hält den Start nie an."""

    def setUp(self):
        """Erstellt einen Server mit eigenem Datenordner und einem Tag mit 8 Stunden Büro, ohne ihn zu starten."""
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        self.httpd, self.db = server.erstellen(self.daten, 0)
        self.addCleanup(self.httpd.server_close)
        self.db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        self.ordner = os.path.join(self.daten, server.SICHERUNG_ORDNER)

    def test_fehler_gemerkt_ohne_ausnahme_und_ohne_details(self):
        server.protokoll.zuruecksetzen()                     # gedrosselte Meldung: ein früherer Test im selben Prozess schluckte sie sonst
        aus = io.StringIO()
        with mock.patch.object(dbmod.Db, "sicherung", side_effect=PermissionError(13, "geheim /data/x")), contextlib.redirect_stdout(aus):
            server.tagessicherung(self.db, self.daten)
        v = dbmod.nacht_versuch(self.ordner)
        self.assertFalse(v["ok"])
        self.assertRegex(v["zeit"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")
        self.assertEqual(set(v), {"zeit", "ok"})
        self.assertIn("Sicherung fehlgeschlagen: PermissionError", aus.getvalue())
        self.assertNotIn("geheim", aus.getvalue())

    def test_erfolg_ueberschreibt_fehler(self):
        with mock.patch.object(dbmod.Db, "sicherung", side_effect=OSError("voll")), contextlib.redirect_stdout(io.StringIO()):
            server.tagessicherung(self.db, self.daten)
        server.tagessicherung(self.db, self.daten)
        self.assertTrue(dbmod.nacht_versuch(self.ordner)["ok"])

    def test_abbruch_beim_kopieren_laesst_keine_halbe_sicherung(self):
        """Endet der Prozess mitten im Kopieren (Fenster gleich nach dem Start zu, Fund 14), steht unter dem Namen von heute keine halbe Datei;
        der nächste Start holt die Sicherung nach."""
        def abbruch(selbst, von, nach):
            """Schreibt den Anfang der Datei und bricht ab wie ein beendeter Prozess."""
            with open(nach, "wb") as f:
                f.write(b"SQLite format 3")
            raise KeyboardInterrupt
        with mock.patch.object(dbmod.Db, "_kopieren", abbruch), self.assertRaises(KeyboardInterrupt):
            self.db.sicherung(self.ordner)
        self.assertEqual(dbmod.nachtsicherungen(self.ordner), [])
        server.tagessicherung(self.db, self.daten)
        [datei] = dbmod.nachtsicherungen(self.ordner)
        dbmod.pruefe_sicherung(os.path.join(self.ordner, datei))

    def test_web_app_ohne_server_merkt_nichts(self):
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}), mock.patch.object(dbmod.Db, "sicherung", side_effect=OSError("x")), \
                contextlib.redirect_stdout(io.StringIO()):
            server.tagessicherung(self.db, self.daten)
        self.assertIsNone(dbmod.nacht_versuch(self.ordner))

    def test_nacht_in_der_schleife_gemerkt(self):
        """_sicherung_schleife: der nächtliche Schritt scheitert -> gemerkt, die Schleife läuft weiter (hier nach zwei Nächten beendet)."""
        naechte = iter([None, StopIteration])

        def warten(_):
            """Erste Nacht durchlassen, danach die Schleife beenden."""
            if next(naechte) is StopIteration:
                raise StopIteration
        with mock.patch.object(dbmod.Db, "sicherung", side_effect=OSError("x")), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(StopIteration):
                server._sicherung_schleife(self.db, self.daten, warten)
        self.assertFalse(dbmod.nacht_versuch(self.ordner)["ok"])


class Anzeige(unittest.TestCase):
    """GET /api/sicherung/info nennt nacht_fehler (Zeitpunkt) nur nach einem gescheiterten Versuch, nie in der Demo; GET /api/zutun meldet ihn sofort."""

    def setUp(self):
        """Startet einen Server mit eigenem Datenordner und einem Tag mit 8 Stunden Büro im Hintergrund."""
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        self.httpd, self.db = server.erstellen(self.daten, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")

    def _get(self, pfad: str, kopf: dict = None) -> dict:
        """GET pfad -> JSON."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            v.request("GET", pfad, headers=kopf or {})
            return json.loads(v.getresponse().read())
        finally:
            v.close()

    def _scheitern(self):
        """Einen gescheiterten Versuch erzeugen."""
        with mock.patch.object(dbmod.Db, "sicherung", side_effect=OSError("x")), contextlib.redirect_stdout(io.StringIO()):
            server.tagessicherung(self.db, self.daten)

    def test_info_ohne_fehler(self):
        server.tagessicherung(self.db, self.daten)
        self.assertIsNone(self._get("/api/sicherung/info")["nacht_fehler"])

    def test_info_und_zutun_mit_fehler(self):
        self._scheitern()
        zeit = dbmod.nacht_versuch(os.path.join(self.daten, server.SICHERUNG_ORDNER))["zeit"]
        self.assertEqual(self._get("/api/sicherung/info")["nacht_fehler"], zeit)
        eintrag = next(e for e in self._get("/api/zutun")["eintraege"] if e["id"] == "sicherung-nacht")
        self.assertEqual(eintrag["stufe"], "rot")
        self.assertEqual(eintrag["ziel"], "#/sicherung")

    def test_zutun_meldet_kaputte_geraetedatei(self):
        """Fund Sync 3: Eine unlesbare geraet.json kommt über GET /api/zutun als rote Meldung an."""
        with open(os.path.join(self.daten, sicherung.GERAET_DATEI), "w", encoding="utf-8") as f:
            f.write('{"geraet": "0123')
        eintrag = next(e for e in self._get("/api/zutun")["eintraege"] if e["id"] == "geraet-kaputt")
        self.assertEqual((eintrag["stufe"], eintrag["ziel"]), ("rot", "#/sync"))

    def test_demo_zeigt_nichts(self):
        self._scheitern()
        self.assertIsNone(self._get("/api/sicherung/info", {"Cookie": "ho_demo=1"})["nacht_fehler"])


class ZuTun(unittest.TestCase):
    """zutun: sicherung-nacht rot sofort, auch mit Synchronisieren; aus mit Modul „sicherung“ oder „zutun“; kaputter Wert meldet nichts."""

    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def _nacht(self, stand: dict):
        """Eintrag sicherung-nacht oder None."""
        return next((e for e in zutun.eintraege(self.db, HEUTE, stand) if e["id"] == "sicherung-nacht"), None)

    def test_sofort_rot_mit_datum(self):
        e = self._nacht({"nachtsicherung_fehler": "2031-06-18T03:10"})
        self.assertEqual(e["stufe"], "rot")
        self.assertIn("18.06.2031", e["text"])
        self.assertIn("fehlgeschlagen", e["text"])

    def test_auch_mit_synchronisieren(self):
        self.assertIsNotNone(self._nacht({"nachtsicherung_fehler": "2031-06-18T03:10", "ziel": {"art": "ordner", "eingerichtet": True}}))

    def test_ohne_fehler_oder_kaputt_nichts(self):
        for wert in ("", None, "kaputt"):
            with self.subTest(wert=wert):
                self.assertIsNone(self._nacht({"nachtsicherung_fehler": wert}))

    def test_modul_aus(self):
        for modul in ("sicherung", "zutun"):
            with self.subTest(modul=modul):
                with mock.patch.object(konfig, "fuer", return_value={**konfig.fuer(HEUTE), "module_aus": [modul]}):
                    self.assertIsNone(self._nacht({"nachtsicherung_fehler": "2031-06-18T03:10"}))


class Hilfe(unittest.TestCase):
    """Die Hilfe nennt den Fehlerzustand, wo es eine Nachtsicherung gibt, nicht in der Web-App ohne Server."""

    def test_satz_je_fassung(self):
        for plattform, soll in (("server", True), ("desktop", True), ("android", True), ("browser", False)):
            with self.subTest(plattform=plattform):
                self.assertIs("Scheitert eine Sicherung" in abschnitt(hilfe(plattform=plattform)["html"], "sicherung"), soll)


if __name__ == "__main__":
    unittest.main()
