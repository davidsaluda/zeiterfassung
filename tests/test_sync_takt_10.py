# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sync-Takt 10 Minuten (Entscheidung des Entwicklers 20.12.2026) und Gelb an der Wolke: Die Automatik synchronisiert jedes Ziel alle 10 Minuten,
auch ohne Änderung, und jeder erfolgreiche Lauf („nichts Neues“) setzt die Zeit des letzten Syncs. Im Normalbetrieb ist der letzte Sync deshalb nie
älter als die Gelb-Schwelle (1,5 × Takt = 15 Minuten); gelb wird die Wolke nur, wenn ein Takt wirklich ausfällt. Nur Wegwerf-Daten."""
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import lesen  # noqa: E402
from daten import sicherung, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402

PASSWORT = "Nur-ein-Test-2027"
DURCHGANG = timedelta(seconds=60)                 # server._lokale_automatik: ein Blick je Minute (Vorgabe abstand)


def gelb_schwelle() -> timedelta:
    """Gelb-Schwelle der Oberfläche aus grundlage.js (SYNC_TAKT × 1,5)."""
    takt = int(re.search(r"const SYNC_TAKT = (\d+);", lesen("grundlage.js")).group(1))
    return timedelta(milliseconds=takt * 1.5)


class Takt(unittest.TestCase):
    """Ein Takt für alle Fassungen: Rechenkern (Server, Windows, Android) und Web-App gleich."""

    def test_zehn_minuten_ueberall(self):
        self.assertEqual(sync.AUTOMATIK_ABSTAND, timedelta(minutes=10))
        self.assertEqual(int(re.search(r"const SYNC_TAKT = (\d+);", lesen("grundlage.js")).group(1)), sync.AUTOMATIK_ABSTAND.total_seconds() * 1000)

    def test_staffel_bleibt(self):
        """Die Wiederholung nach einem Fehlschlag bleibt 1, 5, 15 Minuten."""
        self.assertEqual(sync.WIEDERHOLEN_NACH, (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15)))

    def test_toleranz_reicht(self):
        """Takt plus ein Durchgang der Automatik plus die längste Laufzeit eines Syncs bleibt unter der Gelb-Schwelle: Zeitgeber und Lauf lösen nie Gelb aus."""
        self.assertLess(sync.AUTOMATIK_ABSTAND + DURCHGANG + timedelta(seconds=sync.SYNC_GESAMT), gelb_schwelle())


class NormalbetriebNieGelb(unittest.TestCase):
    """Die Automatik im Minutentakt (sync.faellig wie server._lokale_automatik): Über 3 Stunden ohne jede Änderung ist der letzte Lauf zu jeder
    Minute höchstens einen Takt alt, also nie über der Gelb-Schwelle."""

    def test_ohne_aenderung_alle_zehn_minuten(self):
        start, gen, zustand, laeufe = datetime(2033, 5, 2, 8, 0, 7), 4, (-1, None), []
        letzter, aeltester = None, timedelta(0)
        for minute in range(180):
            jetzt = start + minute * DURCHGANG
            if letzter is not None:
                aeltester = max(aeltester, jetzt - letzter)
            if sync.faellig(zustand, gen, jetzt):
                zustand, letzter = (gen, jetzt, 0), jetzt
                laeufe.append(jetzt)
        self.assertEqual({b - a for a, b in zip(laeufe, laeufe[1:])}, {timedelta(minutes=10)})
        self.assertLessEqual(aeltester, timedelta(minutes=10))
        self.assertLess(aeltester, gelb_schwelle())


class NichtsNeuesSetztDieZeit(unittest.TestCase):
    """Ein Lauf ohne Änderung („Nichts Neues“) zählt als erfolgreicher Sync: Er setzt die Zeit des letzten Syncs (Stand „letzter“ der Oberfläche)."""

    def setUp(self):
        """Senkt die Schlüssel-Runden und legt ein Gerät mit Sync-Passwort in einem Temp-Ordner an."""
        self.runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.ordner = self.t.name
        self.db = Db(os.path.join(self.ordner, "zeiterfassung.db"), sicherung.geraet_lesen(self.ordner)["geraet"])
        sicherung.passwort_setzen(self.ordner, PASSWORT)

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self.runden
        self.db.schliessen() if hasattr(self.db, "schliessen") else None
        self.t.cleanup()

    def test_zweiter_lauf_ohne_aenderung(self):
        ziel, erster = TestZiel("drive"), datetime(2033, 5, 2, 8, 0, 0)
        self.assertTrue(sync.synchronisieren(self.db, self.ordner, ziel, PASSWORT, jetzt=erster)["ok"])
        r = sync.synchronisieren(self.db, self.ordner, ziel, PASSWORT, jetzt=erster + timedelta(minutes=10))
        self.assertTrue(r["ok"])
        self.assertEqual(r["uebernommen"], 0)
        letzter = sicherung.geraet_lesen(self.ordner)["abgleich"]
        self.assertEqual((letzter["ok"], letzter["zeit"]), (True, "2033-05-02T08:10:00"))


if __name__ == "__main__":
    unittest.main()
