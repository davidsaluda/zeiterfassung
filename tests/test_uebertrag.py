# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from kern import bericht
from daten.db import Db


class T(unittest.TestCase):
    """Prüft den Übertrag des Resturlaubs ins Folgejahr: automatisch, von Hand korrigiert, nie negativ, auch für Homeoffice-Tage."""
    def setUp(self):
        """Legt eine Datenbank mit Resturlaub behalten 2029 bis 2034 und Urlaubstagen im Januar 2030 und 2031 an."""
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))
        for j in range(2029, 2035):                       # Mechanik des Übertrags ohne Frist 31.03. (die Frist prüft test_resturlaub_frist)
            self.db.meta_setzen(f"resturlaub_behalten_{j}", "1")
        for tag in (7, 8, 9, 10, 11):                     # 5 Urlaubstage im Januar 2030
            self.db.tag_setzen(date(2030, 1, tag), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2031, 1, 7), 0, 0, "urlaub", "")

    def test_rest_wird_ins_folgejahr_uebernommen(self):
        u30 = bericht.urlaub_stand(self.db, 2030)
        self.assertEqual((u30["uebertrag"], u30["rest"]), (0.0, 25.0))
        u31 = bericht.urlaub_stand(self.db, 2031)
        self.assertEqual((u31["uebertrag"], u31["uebertrag_auto"], u31["uebertrag_hand"]), (25.0, 25.0, False))
        self.assertEqual((u31["anspruch"], u31["genommen"], u31["rest"]), (30.0, 1, 54.0))
        self.assertEqual(u31["verlauf"][0]["rest_nach"], 54.0)
        self.assertEqual(bericht.urlaub_stand(self.db, 2032)["uebertrag"], 54.0)

    def test_merker_folgt_jeder_aenderung(self):
        """Der Übertrag wird je Datenstand einmal für alle Jahre gerechnet und gemerkt: jede Änderung (Tag, Anspruch, Korrektur, Regeln) zählt sofort."""
        from daten import konfig
        self.addCleanup(konfig.zuruecksetzen)
        self.assertEqual(bericht.urlaub_stand(self.db, 2032)["uebertrag"], 54.0)
        self.assertEqual(bericht.urlaub_stand(self.db, 2029)["uebertrag"], 0.0)          # vor dem ersten Jahr mit Einträgen
        self.db.tag_setzen(date(2030, 1, 14), 0, 0, "urlaub", "")                        # ein Urlaubstag mehr im ersten Jahr
        self.assertEqual([bericht.urlaub_stand(self.db, j)["uebertrag"] for j in (2031, 2032, 2033)], [24.0, 53.0, 83.0])
        self.db.jahr_setzen(2030, 28, [])                                                # Anspruch geändert
        self.assertEqual(bericht.urlaub_stand(self.db, 2031)["uebertrag"], 22.0)
        self.db.uebertrag_setzen(2031, 5)                                                # von Hand
        self.assertEqual([bericht.urlaub_stand(self.db, j)["uebertrag"] for j in (2031, 2032)], [5.0, 34.0])
        self.db.uebertrag_setzen(2031, None)
        self.db.tag_setzen(date(2030, 6, 20), 0, 0, "urlaub", "")                        # Fronleichnam: in Bayern frei, zählt nicht als Urlaub
        self.assertEqual(bericht.urlaub_stand(self.db, 2031)["uebertrag"], 22.0)
        konfig.setzen({"bundesland": "BE"})                                              # in Berlin ein Arbeitstag: der Urlaubstag zählt
        self.assertEqual(bericht.urlaub_stand(self.db, 2031)["uebertrag"], 21.0)
        self.db.tag_setzen(date(2028, 3, 1), 480, 0, "", "")                             # früheres erstes Jahr: die Kette beginnt dort
        self.assertEqual(bericht.urlaub_stand(self.db, 2029)["uebertrag"], 30.0)

    def test_korrigieren_und_zurueck_auf_automatisch(self):
        self.db.uebertrag_setzen(2031, 10)
        u = bericht.urlaub_stand(self.db, 2031)
        self.assertEqual((u["uebertrag"], u["uebertrag_auto"], u["uebertrag_hand"], u["rest"]), (10.0, 25.0, True, 39.0))
        self.assertEqual(bericht.urlaub_stand(self.db, 2032)["uebertrag"], 39.0)   # Folgejahr rechnet mit dem korrigierten Wert
        self.db.jahr_setzen(2031, 28, [])                                           # Anspruch ändern behält die Korrektur
        self.assertEqual(self.db.jahr_einstellung(2031)["uebertrag"], 10.0)
        self.db.uebertrag_setzen(2031, None)
        self.assertEqual(bericht.urlaub_stand(self.db, 2031)["uebertrag"], 25.0)

    def test_nie_negativ(self):
        for tag in range(1, 29):
            d = date(2030, 2, tag)
            if d.weekday() < 5:
                self.db.tag_setzen(d, 0, 0, "urlaub", "")
        for monat in (3, 4, 5, 6):
            for tag in range(1, 29):
                d = date(2030, monat, tag)
                if d.weekday() < 5:
                    self.db.tag_setzen(d, 0, 0, "urlaub", "")
        self.assertGreater(bericht.urlaub_stand(self.db, 2030)["genommen"], 30)
        self.assertEqual(bericht.urlaub_stand(self.db, 2031)["uebertrag"], 0.0)

    def test_ho_rest_in_tagen(self):
        self.db.tag_setzen(date(2030, 3, 4), 8 * 60, 0, "", "")
        h = bericht.horest(self.db, 2030, 3)["monat_block"]
        self.assertEqual(h["tag_laenge"], "08:00")
        self.assertEqual(h["rest_tage"] * 480 + int(h["rest_tage_std"][:2]) * 60 + int(h["rest_tage_std"][3:]), h["rest_min"])


if __name__ == "__main__":
    unittest.main()
