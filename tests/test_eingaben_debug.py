# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Eingaben: Rückgängig nach „Beginn korrigieren“ prüft die Überschneidung mit gebuchter Zeit wie Kommen, Gehen und Speichern
(Regel „Überschneidung mit der laufenden Uhr“). Nur Wegwerf-Datenbanken."""
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from daten import konfig, rueckgaengig  # noqa: E402
from daten.db import Db  # noqa: E402
from routen import routen_zeiten as rz  # noqa: E402
from routen.routen_urlaub import urlaub_speichern  # noqa: E402

GESTERN = date.today() - timedelta(days=1)                  # Rückgängig rechnet mit der echten Uhr: die Uhr läuft seit gestern bis jetzt
UM_14 = datetime.combine(GESTERN, time(14, 0))


class RueckgaengigNebenGebuchtem(unittest.TestCase):
    """Rückgängig setzt die Uhr nur zurück, wenn die wieder laufende Zeit keine gebuchte Zeit schneidet."""

    def setUp(self):
        """Wegwerf-Datenbank mit Regeln ab Werk."""
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.db = Db(os.path.join(self.ordner.name, "wegwerf.db"))
        konfig.laden(self.db)

    def test_beginn_zurueck_schneidet_gebuchte_zeit_409(self):
        """Uhr seit 10:00, Beginn auf 11:00, dann 08:00–11:00 gebucht (berührt nur): Rückgängig auf 10:00 schnitte 10:00–11:00, also 409, Uhr bleibt 11:00."""
        rz.einbuchen(self.db, {"art": "ho", "beginn": "10:00"}, UM_14)
        r = rz.beginn_korrigieren(self.db, {"beginn": "11:00"}, UM_14)
        rz.tage_import(self.db, {"tage": [{"datum": GESTERN.isoformat(), "art": "", "ho": "3:00", "dst": "", "kommen": "08:00", "gehen": "11:00"}]}, UM_14)
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(f.exception.status, 409)
        self.assertNotIn("Error", str(f.exception))
        self.assertEqual(self.db.stempel_lesen()["start"].time(), time(11, 0))

    def test_beginn_zurueck_ohne_gebuchtes_bleibt_erlaubt(self):
        """Gegenprobe: ohne gebuchte Zeit nimmt Rückgängig die Korrektur zurück (Beginn wieder 10:00)."""
        rz.einbuchen(self.db, {"art": "ho", "beginn": "10:00"}, UM_14)
        r = rz.beginn_korrigieren(self.db, {"beginn": "11:00"}, UM_14)
        self.assertTrue(rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])["ok"])
        self.assertEqual(self.db.stempel_lesen()["start"].time(), time(10, 0))

    def test_rueckgaengig_nach_gehen_bleibt_erlaubt(self):
        """Gegenprobe: Rückgängig nach „Gehen“ nimmt die eben gebuchte Zeit selbst zurück; sie zählt nicht als Überschneidung."""
        rz.einbuchen(self.db, {"art": "ho", "beginn": "10:00"}, UM_14)
        r = rz.ausbuchen(self.db, {}, UM_14)
        self.assertTrue(rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])["ok"])
        self.assertEqual(self.db.stempel_lesen()["start"].time(), time(10, 0))
        self.assertEqual(self.db.tage_alle(), [])


class EigeneFreiAltdaten(unittest.TestCase):
    """Alte Daten mit einem freien Tag aus einem fremden Jahr sperren das Speichern des Jahres nicht (die Oberfläche schickt die Liste zurück)."""

    def setUp(self):
        """Wegwerf-Datenbank; 2026 enthält wie vor der Prüfung gespeichert einen Tag aus 2031."""
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.db = Db(os.path.join(self.ordner.name, "wegwerf.db"))
        konfig.laden(self.db)
        self.db.jahr_setzen(2026, 30, [date(2031, 5, 9), date(2026, 6, 1)])

    def test_gespeicherter_fremder_tag_wird_still_entfernt(self):
        """Der alte fremde Tag kommt zurück: Speichern gelingt, gespeichert bleibt nur der Tag des Jahres."""
        urlaub_speichern(self.db, {"jahr": 2026, "anspruch": 30, "eigene_frei": ["2031-05-09", "2026-06-01"]})
        self.assertEqual(self.db.eigene_frei_tage(2026), {date(2026, 6, 1)})

    def test_neuer_fremder_tag_bleibt_400(self):
        """Ein fremder Tag, der noch nicht gespeichert war, bleibt ein Eingabefehler."""
        with self.assertRaises(Exception) as f:
            urlaub_speichern(self.db, {"jahr": 2026, "anspruch": 30, "eigene_frei": ["2031-05-10", "2026-06-01"]})
        self.assertIn("gewählten Jahr", str(f.exception))


if __name__ == "__main__":
    unittest.main()
