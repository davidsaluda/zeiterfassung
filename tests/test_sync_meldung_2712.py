# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Scheitert beim Synchronisieren erst das Hochladen, nachdem der Stand der anderen Geräte übernommen ist, sagt die Meldung das Wahre
und das Ergebnis nennt die übernommene Zahl (Durchgang 11, 27.12.2026)."""
import json
import os
import tempfile
import threading
import unittest
from unittest import mock
from datetime import date

import server
from daten import konfig, sicherung, sync
from tests import testhilfen
from tests.speicherziel import TestZiel

WORT = "Meldung-Test"
TAG_FREMD, TAG_EIGEN = date(2041, 8, 1), date(2041, 8, 2)


class MeldungBeiHochladenFehler(unittest.TestCase):
    """Zwei Geräte, ein Ziel im Speicher, das nur beim Ablegen scheitert."""

    def setUp(self):
        """Gerät 1 legt einen Tag ab, Gerät 0 hat einen eigenen neuen Tag und soll hochladen."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.ziel = TestZiel()
        self.db0, self.o0 = testhilfen.geraet_anlegen(self.t.name, "g0", WORT, "zeiterfassung.db")
        self.db1, self.o1 = testhilfen.geraet_anlegen(self.t.name, "g1", WORT, "zeiterfassung.db")
        self.db0.tag_setzen(TAG_EIGEN, 480, 0, "", "")

    def tearDown(self):
        """Regeln zurück, Ordner weg."""
        sicherung.RUNDEN = self._runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def scheitern(self, art: str) -> sicherung.SicherungFehler:
        """Gerät 0 synchronisiert gegen ein Ziel mit Störung art beim Ablegen; liefert den Fehler."""
        self.ziel.stoerung = art
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sync.synchronisieren(self.db0, self.o0, self.ziel, WORT)
        return f.exception

    def test_uebernommen_dann_voll_sagt_wahres(self):
        self.db1.tag_setzen(TAG_FREMD, 300, 0, "", "")
        sync.synchronisieren(self.db1, self.o1, self.ziel, WORT)
        f = self.scheitern("voll")
        self.assertIn(TAG_FREMD, {t.datum for t in self.db0.tage_alle()})
        self.assertNotIn("unverändert", str(f))
        self.assertTrue(str(f).endswith(sync.UEBERNOMMEN_HINWEIS))
        self.assertGreater(f.uebernommen, 0)
        self.assertEqual(f.uebernommen, sicherung.geraet_lesen(self.o0)["abgleich"]["uebernommen"])

    def test_nichts_uebernommen_alter_text(self):
        f = self.scheitern("voll")
        self.assertEqual(sicherung.ZIEL_VOLL, str(f))
        self.assertEqual(0, getattr(f, "uebernommen", 0))

    def test_ziel_ganz_weg_alter_text(self):
        self.db1.tag_setzen(TAG_FREMD, 300, 0, "", "")
        sync.synchronisieren(self.db1, self.o1, self.ziel, WORT)
        self.assertEqual(sicherung.ZIEL_WEG, str(self.scheitern("weg")))


class RouteMeldet(unittest.TestCase):
    """POST /api/abgleich/jetzt reicht die übernommene Zahl des Fehlers weiter, damit sich die Seite neu zeichnet."""

    def test_antwort_nennt_uebernommen(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        httpd, db = server.erstellen(os.path.join(t.name, "d"), 0)
        threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        for zahl, erwartet in ((3, {"uebernommen": 3}), (0, {})):
            f = sicherung.SicherungFehler("Text")
            f.uebernommen = zahl
            with mock.patch.object(sync, "synchronisieren", side_effect=f):
                status, _, koerper = testhilfen.json_aufruf(port, "POST", "/api/abgleich/jetzt", {})
            antwort = json.loads(koerper)
            self.assertEqual(400, status)
            self.assertEqual(erwartet.get("uebernommen"), antwort.get("uebernommen"))

    def _anfrage_mit_ziele(self, ergebnisse):
        """Server mit zwei Zielen (Platzhalter); synchronisieren liefert nacheinander ergebnisse (Ausnahmen werden geworfen). -> (Status, Antwort, Handler-Klasse)"""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        httpd, db = server.erstellen(os.path.join(t.name, "d"), 0)
        threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        h = httpd.RequestHandlerClass
        h.antworten["alt"], h.gepackt["alt"] = {"x": 1}, b"x"
        with mock.patch.object(sync, "synchronisieren", side_effect=ergebnisse), \
                mock.patch.object(h, "_sync_ziele", return_value=[object(), object()]), mock.patch.object(sync, "abmelden_nach"):
            status, _, koerper = testhilfen.json_aufruf(httpd.server_address[1], "POST", "/api/abgleich/jetzt", {})
        return status, json.loads(koerper), h

    def test_mehrere_ziele_zaehlen_zusammen(self):
        """Das erste Ziel übernimmt 2, das zweite scheitert beim Hochladen: Die Meldung sagt es, die Zahl ist 2."""
        f = sicherung.SicherungFehler(sicherung.ZIEL_VOLL)
        status, antwort, _ = self._anfrage_mit_ziele([{"ok": True, "uebernommen": 2}, f])
        self.assertEqual((400, 2), (status, antwort["uebernommen"]))
        self.assertNotIn("unverändert", antwort["fehler"])
        self.assertTrue(antwort["fehler"].endswith(sync.UEBERNOMMEN_HINWEIS))

    def test_zahlen_beider_ziele_addieren_sich(self):
        a = sicherung.SicherungFehler(sync._hochladen_text(sicherung.ZIEL_VOLL, 1))   # wie der Lauf ihn wirft
        b = sicherung.SicherungFehler(sicherung.ZIEL_VOLL)
        a.uebernommen = 1
        b.uebernommen = 3
        status, antwort, _ = self._anfrage_mit_ziele([a, b])
        self.assertEqual(4, antwort["uebernommen"])
        self.assertEqual(1, antwort["fehler"].count(sync.UEBERNOMMEN_HINWEIS))

    def test_fehlerweg_leert_gemerkte_antworten(self):
        f = sicherung.SicherungFehler("Text")
        f.uebernommen = 2
        _, _, h = self._anfrage_mit_ziele([f, f])
        self.assertEqual(({}, {}), (h.antworten, h.gepackt))


class OberflaecheLaesstEingaben(unittest.TestCase):
    """Quelltext-Prüfung: Die Karte wird nach einem übernommenen, aber nicht hochgeladenen Stand nie über eine Eingabe hinweg neu gezeichnet."""

    def test_syncsenden_prueft_karteinarbeit(self):
        js = testhilfen.web_lesen("seiten", "sync.js")
        self.assertIn("if (e.uebernommen && karte && !karteInArbeit(karte)) await syncKarte();", js)
        self.assertNotIn("if (e.uebernommen) await syncKarte();", js)


if __name__ == "__main__":
    unittest.main()
