# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026 (Team demoprofile): unabhängig vom Team-Test geschrieben.
Prüft die Korrektur „Startstand der Gleitzeit wächst mit dem Tagessoll“ (demo.GLEITZEIT_BEZUG_MIN) an ihren Grenzen
und die Demo an den Grenzfällen aus CLAUDE.md: Jahreswechsel, Schaltjahr, Feiertage, Teilzeit, Tagessoll genau 8:00/10:00,
Profilwechsel mitten im Zeitraum, nichts vor „ab“, keine Uhrzeiten (keine Mitternacht, keine Überschneidung)."""
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import demo, konfig, stempel
from kern import regeln, woche
from kern.feiertage import freie_tage
from tests.vorlage import frisch

SAMEN = range(40)


def _demo(werte: dict, heute: date, samen: int):
    """Demo für ein Profil (alle Versionen ersetzt) an einem Stichtag; Rückgabe: Datenbank."""
    konfig.zuruecksetzen()
    if werte:
        konfig.aendern(werte, "rueckwirkend")
    db = frisch()
    demo.befuellen(db, heute, samen)
    return db


class StartstandGleitzeit(unittest.TestCase):
    """Der Startstand bleibt bis 8:00 Tagessoll unverändert und wächst darüber im Verhältnis Tagessoll / 8:00."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def _startstaende(self, werte):
        """Liefert die Menge der Startstände der Gleitzeit über alle Samen für die Werte."""
        return {_demo(werte, date(2031, 6, 18), s).startwerte_lesen().gleitzeit_min for s in SAMEN}

    def test_tagessoll_genau_acht_stunden_nutzt_die_festen_startwerte(self):
        self.assertLessEqual(self._startstaende({"wochenstunden": 40.0}), set(demo.GLEITZEIT_START_MIN))

    def test_teilzeit_unter_acht_stunden_verkleinert_den_startstand_nicht(self):
        self.assertLessEqual(self._startstaende({"wochenstunden": 20.0}), set(demo.GLEITZEIT_START_MIN))

    def test_vier_tage_woche_mit_zehn_stunden_vergroessert_den_startstand_um_ein_viertel(self):
        erwartet = {round(m * 600 / 480) for m in demo.GLEITZEIT_START_MIN}
        self.assertLessEqual(self._startstaende({"wochenstunden": 40.0, "arbeitstage": "Mo,Di,Mi,Do"}), erwartet)


class KontoBleibtImPlusBeiGrossemTagessoll(unittest.TestCase):
    """Gemeldeter Fehler: Tagessoll über 8 Stunden, Gleitzeit der Demo fiel ins Minus (bis −13:18)."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def _pruefen(self, werte, heute):
        """Prüft für jeden Samen, dass Gleitzeit- und Freizeitkonto der Demo nicht ins Minus fallen."""
        for s in SAMEN:
            with self.subTest(samen=s, heute=heute):
                db = _demo(werte, heute, s)
                self.assertGreaterEqual(woche.konto(db, heute), 0)
                self.assertGreaterEqual(woche.freizeit_konto(db, heute), 0)

    def test_vierzig_stunden_an_vier_tagen_am_jahreswechsel(self):
        self._pruefen({"wochenstunden": 40.0, "arbeitstage": "Mo,Di,Mi,Do"}, date(2027, 1, 5))

    def test_einundvierzig_stunden_an_zwei_tagen_im_schaltjahr(self):
        self._pruefen({"wochenstunden": 41.0, "arbeitstage": "Di,Do"}, date(2028, 2, 29))

    def test_fuenfzig_stunden_an_fuenf_tagen_um_den_stichtag_der_kappzeit(self):
        self._pruefen({"wochenstunden": 50.0}, regeln.KAPPZEIT_AB + timedelta(days=10))


class DemoTageAnGrenzfaellen(unittest.TestCase):
    """Jeder Demo-Tag: nicht vor „ab“, Uhrzeit nur ohne Kappzeit und mit genau seinen Minuten, keine Arbeit an Feiertagen, ganze Tage nur an Solltagen."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def _pruefen(self, werte, heute):
        """Prüft für 15 Samen jeden Demo-Tag gegen die Grenzfälle: nicht vor „ab“, keine Arbeit an Feiertagen, ganze Tage nur an
        Arbeitstagen."""
        for s in SAMEN[:15]:
            with self.subTest(samen=s, heute=heute):
                db = _demo(werte, heute, s)
                start, tage = db.startwerte_lesen(), db.tage_alle()
                self.assertTrue(tage)
                self.assertFalse([t.datum for t in tage if t.datum < start.ab], "Tag vor „ab“")
                self.assertFalse([t.datum for t in tage if t.kommen >= 0 and (t.datum >= heute or sum(stempel.kappzeit(db, t).values())
                                                                              or not stempel._wie_gespeichert(t, stempel.einzeln(db, t)))])
                feiertage = set(freie_tage(heute.year)) | set(freie_tage(heute.year - 1)) | set(freie_tage(heute.year + 1))
                self.assertFalse([t.datum for t in tage if t.datum in feiertage and (t.ho or t.dst or t.art)])
                for t in tage:
                    if t.art and t.art != regeln.KRANK_IM_DIENST:
                        self.assertTrue(regeln.ist_soll_tag(t.datum, [], db.abschnitte()), f"{t.datum} {t.art} an freiem Tag")

    def test_bayern_um_heilige_drei_koenige(self):
        self._pruefen({"bundesland": "BY"}, date(2027, 1, 8))

    def test_schaltjahr_neunundzwanzigster_februar(self):
        self._pruefen({"bundesland": "BW", "wochenstunden": 30.0, "arbeitstage": "Mo,Di,Mi,Do"}, date(2028, 2, 29))

    def test_silvester_und_heiligabend_frei_am_jahresende(self):
        self._pruefen({"heiligabend_frei": True, "silvester_frei": True}, date(2029, 12, 31))

    def test_ein_arbeitstag_mit_acht_stunden(self):
        self._pruefen({"wochenstunden": 8.0, "arbeitstage": "Mi"}, date(2032, 4, 2))

    def test_jahreswechsel_ab_im_vorjahr_startwerte_leer(self):
        db = _demo({}, date(2027, 1, 5), 3)
        start = db.startwerte_lesen()
        self.assertLess(start.ab.year, 2027)
        self.assertEqual((start.ho_min, start.dst_min, start.urlaub, start.krank), (0, 0, 0, 0))


class ProfilwechselImZeitraum(unittest.TestCase):
    """Teilzeit ab einem Datum mitten im Demo-Zeitraum (versionierte Regel): Die Demo folgt der Regel, die am jeweiligen Tag gilt."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_vier_tage_woche_ab_mitte_des_zeitraums_bucht_keinen_ganzen_tag_an_freien_tagen(self):
        heute = date(2031, 6, 18)
        konfig.zuruecksetzen()
        konfig.aendern({"wochenstunden": 32.0, "arbeitstage": "Mo,Di,Mi,Do"}, "ab_datum", (heute - timedelta(days=30)).isoformat())
        for s in SAMEN[:15]:
            with self.subTest(samen=s):
                db = frisch()
                demo.befuellen(db, heute, s)
                falsch = [t.datum for t in db.tage_alle() if t.art and t.art != regeln.KRANK_IM_DIENST
                          and not regeln.ist_soll_tag(t.datum, [], db.abschnitte())]
                self.assertEqual(falsch, [])


if __name__ == "__main__":
    unittest.main()
