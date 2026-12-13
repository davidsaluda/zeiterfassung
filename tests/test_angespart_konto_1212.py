# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fund F15 (12.12.2026): Die Kontowahl für Angesparten Urlaub steht als eigene Funktion routen_zeiten._angespart_konto neben
tag_speichern. Geprüft: ältestes Konto zuerst, vorgemerkte Tage zählen mit (Planen in einem Zug), Wunschkonto, Fehlertexte.
Nur erfundene Tage."""
import unittest
from datetime import date

from daten.db import Vormerkung
from routen import routen_zeiten as rz
from routen.eingabe import Fehler
from tests.vorlage import standard_db

MONTAG = date(2026, 11, 16)
TAGE = ("2026-11-16", "2026-11-17", "2026-11-18")


class AngespartKonto(unittest.TestCase):
    """Kontowahl für Art „angespart“ über die eigene Funktion und über tag_speichern."""

    def setUp(self):
        """Leere Datenbank mit zwei Konten: 2024 mit 2 Tagen, 2025 mit 1 Tag."""
        self.db = standard_db(self)
        self.db.konto_setzen(2024, 2)
        self.db.konto_setzen(2025, 1)

    def test_aeltestes_konto_zuerst(self):
        """Ohne Wunsch kommt das älteste Konto mit freiem Tag."""
        self.assertEqual(rz._angespart_konto(self.db, {}, MONTAG, None), 2024)

    def test_wunschkonto(self):
        """Ein Wunschkonto mit freiem Tag wird genommen."""
        self.assertEqual(rz._angespart_konto(self.db, {"konto": 2025}, MONTAG, None), 2025)

    def test_wunschkonto_ohne_freien_tag(self):
        """Ein Konto ohne freien Tag wird abgelehnt."""
        with self.assertRaisesRegex(Fehler, "Konto 2023 hat keinen freien Tag für 2026"):
            rz._angespart_konto(self.db, {"konto": 2023}, MONTAG, None)

    def test_konto_keine_zahl(self):
        """Ein Konto, das keine Zahl ist, wird abgelehnt."""
        with self.assertRaisesRegex(Fehler, "Konto: Herkunftsjahr als Zahl"):
            rz._angespart_konto(self.db, {"konto": "x"}, MONTAG, None)

    def test_vorgemerkte_tage_zaehlen_mit(self):
        """Planen in einem Zug: jeder vorgemerkte Tag belegt sein Konto, der vierte findet keines mehr."""
        buendel = Vormerkung()
        for t in TAGE:
            rz.tag_speichern(self.db, {"datum": t, "art": "angespart"}, buendel)
        self.assertEqual([x[5] for x in buendel], [2024, 2024, 2025])
        with self.assertRaisesRegex(Fehler, "Kein angesparter Urlaub verfügbar"):
            rz.tag_speichern(self.db, {"datum": "2026-11-19", "art": "angespart"}, buendel)


if __name__ == "__main__":
    unittest.main()
