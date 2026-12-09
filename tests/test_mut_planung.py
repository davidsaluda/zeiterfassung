# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Mutationsprobe Phase 2 für kern/planung.py: Lücken, die nach den Tests in test_urlaub, test_neu und test_zaehlregeln noch offen waren
(Bezeichnung der Jahreszeile je Art). Kalender 2038: Mo 01.03., keine Feiertage im März; Regeln ab Werk (20 Gleittage, 30 Urlaubstage)."""
import os
import unittest
from datetime import date

from daten import konfig
from kern import planung
from tests import vorlage  # noqa: E402

HEUTE = date(2038, 3, 1)          # Montag


class JahreszeileBezeichnung(unittest.TestCase):
    """Die Jahreszeile der Vorschau nennt das Konto, aus dem geplant wird; die Seite Urlaub zeigt diesen Text an."""

    def setUp(self):
        """Regeln ab Werk (auch nach dem Test) und eine leere Wegwerf-Datenbank."""
        self.db = vorlage.standard_db(self)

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


class AngesparterUrlaubKuenftigesKonto(unittest.TestCase):
    """Die Vorschau zeigt den Stand der Konten, von denen sie bucht, auch eines automatischen Kontos, das erst nach heute entsteht."""

    def setUp(self):
        """Beamte Bayern (Frist 30.06., Rest wird angespart), eine Wegwerf-Datenbank mit einem Arbeitstag 2037 (Beginn der Erfassung)."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.aendern({"dienstverhaeltnis": "beamte_by"}, modus="rueckwirkend")
        self.db = vorlage.frisch()
        self.db.tag_setzen(date(2037, 3, 2), 480, 0, "", "", 0, "")

    def test_stand_des_kuenftigen_kontos(self):
        """Rest 2037 (30 Tage) wird an der Frist 30.06.2038 angespart: höchstens 15 Tage, buchbar ab 01.07.2038. Plan Mo 05.07. bis
        Fr 09.07.2038 = 5 Tage aus 2037: vorher 15, nachher 10 (wie das Konto nach dem Buchen), nicht 0, weil das Konto heute noch nicht besteht."""
        j = planung.vorschau(self.db, "angespart", date(2038, 7, 5), date(2038, 7, 9), heute=HEUTE.replace(year=2037))["jahre"]
        self.assertEqual([(z["aus_konten"], z["vor"], z["nach"], z["bleiben"], z["gesperrt"]) for z in j], [("5 aus 2037", 15, 10, 10, False)])

    def test_vor_der_frist_zaehlt_nur_was_buchbar_ist(self):
        """Plan Mo 01.03. bis Fr 05.03.2038, also vor dem 01.07.: Das automatische Konto ist dann noch nicht buchbar, die Zeile zeigt 0 frei
        (nicht 15 neben „nur 0 frei“). Mit 3 Tagen von Hand (Herkunft 2037, das automatische füllt auf 15 auf): 3 frei, 2 fehlen."""
        def zeile():
            """Vorschau-Zeile des Plans 01.03. bis 05.03.2038: frei vorher, nachher, gesperrt, Warnung."""
            z = planung.vorschau(self.db, "angespart", date(2038, 3, 1), date(2038, 3, 5), heute=HEUTE.replace(year=2037))["jahre"][0]
            return z["vor"], z["nach"], z["gesperrt"], z["warnung"]
        self.assertEqual(zeile(), (0, -5, True, "Angesparter Urlaub: 5 Tage geplant, nur 0 frei"))
        self.db.konto_setzen(2037, 3)
        self.assertEqual(zeile(), (3, -2, True, "Angesparter Urlaub: 5 Tage geplant, nur 3 frei"))


if __name__ == "__main__":
    unittest.main()
