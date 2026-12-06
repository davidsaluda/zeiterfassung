# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import os
import tempfile
import unittest
from datetime import date

from daten.db import Db
from kern.regeln import Abschnitt


class T(unittest.TestCase):
    """Prüft die Datenbank: Tage, Jahresvorgaben, Abschnitte, Konten und Sicherung."""
    def setUp(self):
        """Legt eine Datenbank in einem neuen Unterordner eines Temp-Ordners an."""
        self.dir = tempfile.mkdtemp()
        self.db = Db(os.path.join(self.dir, "x", "t.db"))

    def test_tag(self):
        d = date(2027, 1, 4)
        self.db.tag_setzen(d, 465, 0, "", "Test")
        t = self.db.tage(2027)[0]
        self.assertEqual((t.datum, t.ho, t.dst, t.notiz), (d, 465, 0, "Test"))
        self.db.tag_setzen(d, 0, 0, "", "")
        self.assertEqual(self.db.tage(2027), [])

    def test_jahr_vorgabe(self):
        self.assertEqual(self.db.jahr_einstellung(2030), {"anspruch": 30.0, "eigene_frei": [], "uebertrag": None})
        self.db.jahr_setzen(2030, 28, [date(2030, 5, 31)])
        self.assertEqual(self.db.jahr_einstellung(2030), {"anspruch": 28.0, "eigene_frei": [date(2030, 5, 31)], "uebertrag": None})

    def test_keine_vorlage(self):
        self.assertEqual(self.db.abschnitte(), [])                  # neue Datenbank ohne persönliche Voreinträge
        self.assertEqual(len(Db(self.db.pfad).abschnitte()), 0)

    def test_abschnitt_aendern_loeschen(self):
        self.db.abschnitt_speichern(Abschnitt(date(2027, 4, 27), date(2027, 6, 26), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        a = self.db.abschnitte()[0]
        a.bis = date(2027, 7, 1)
        self.db.abschnitt_speichern(a)
        self.assertEqual(self.db.abschnitte()[0].bis, date(2027, 7, 1))
        nid = self.db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 32, "normal", "Mo,Di,Mi,Do"))
        self.assertGreater(nid, 0)
        self.db.abschnitt_loeschen(nid)
        self.assertEqual(self.db.abschnitte(2031), [])

    def test_konten_und_sicherung(self):
        self.db.konto_setzen(2026, 5)
        self.db.tag_setzen(date(2027, 3, 1), 0, 0, "angespart", "", 2026)
        self.assertEqual([(t.art, t.konto) for t in self.db.tage_alle()], [("angespart", 2026)])
        self.assertEqual(self.db.konten()[0].tage, 5)
        datei = self.db.sicherung(os.path.join(self.dir, "sich"))
        self.assertTrue(os.path.exists(datei))


if __name__ == "__main__":
    unittest.main()
