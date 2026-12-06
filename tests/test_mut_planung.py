# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Mutationsprobe Phase 2 für kern/planung.py: Lücken, die nach den Tests in test_urlaub, test_neu und test_zaehlregeln noch offen waren
(Bezeichnung der Jahreszeile je Art). Kalender 2038: Mo 01.03., keine Feiertage im März; Regeln ab Werk (20 Gleittage, 30 Urlaubstage)."""
import os
import tempfile
import unittest
from datetime import date

from daten import konfig
from daten.db import Db
from kern import planung

HEUTE = date(2038, 3, 1)          # Montag


class JahreszeileBezeichnung(unittest.TestCase):
    """Die Jahreszeile der Vorschau nennt das Konto, aus dem geplant wird; die Seite Urlaub zeigt diesen Text an."""

    def setUp(self):
        """Regeln ab Werk (auch nach dem Test) und eine leere Wegwerf-Datenbank."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))

    def jahr(self, art, bis):
        """Die einzige Jahreszeile der Vorschau von heute (Mo 01.03.2038) bis „bis“."""
        jahre = planung.vorschau(self.db, art, HEUTE, bis, heute=HEUTE)["jahre"]
        self.assertEqual(len(jahre), 1)
        return jahre[0]

    def test_urlaub_heisst_erholungsurlaub(self):
        """Urlaub Mo 01.03. bis Fr 05.03.2038 = 5 Werktage: Bezeichnung „Erholungsurlaub“, 30 vorher, 25 danach, keine Warnung."""
        j = self.jahr("urlaub", date(2038, 3, 5))
        self.assertEqual((j["bezeichnung"], j["neu"], j["vor"], j["nach"], j["warnung"]), ("Erholungsurlaub", 5, 30, 25, ""))

    def test_gleittage_heissen_gleittage_auch_in_der_warnung(self):
        """Gleittage Mo 01.03. bis Fr 05.03.2038 = 5 Tage: Bezeichnung „Gleittage“, 20 vorher, 15 danach.
        Mo 01.03. bis Mo 29.03. = 4 × 5 + 1 = 21 Tage: gesperrt, die Warnung nennt das Konto und die Zahlen (21 geplant, 20 frei).
        Die Warnung ist ein Satz ohne Verb, passt also für jede Art; bei genau 1 Tag heißt es „1 Tag“, nie „1 Tage“."""
        j = self.jahr("gleittag", date(2038, 3, 5))
        self.assertEqual((j["bezeichnung"], j["vor"], j["nach"], j["gesperrt"]), ("Gleittage", 20, 15, False))
        j = self.jahr("gleittag", date(2038, 3, 29))
        self.assertEqual((j["bezeichnung"], j["neu"], j["nach"], j["gesperrt"]), ("Gleittage", 21, -1, True))
        self.assertEqual(j["warnung"], "Gleittage: 21 Tage geplant, nur 20 frei")

    def test_familientage_warnung_und_ein_tag_im_singular(self):
        """Familientage: nur 1 Tag geplant, aber keiner frei (Konto auf 0): „1 Tag geplant“ statt „1 Tage“, Bezeichnung „Familientage“."""
        self.db.meta_setzen("familientage_2038", "1")
        konfig.aendern({"familientage_max": 0}, "rueckwirkend", None)
        j = self.jahr("familientag", HEUTE)
        self.assertEqual((j["bezeichnung"], j["neu"], j["nach"]), ("Familientage", 1, -1))
        self.assertEqual(j["warnung"], "Familientage: 1 Tag geplant, nur 0 frei")


if __name__ == "__main__":
    unittest.main()
