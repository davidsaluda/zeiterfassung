# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Dritte Mutationsprobe Rechenkern (Dauerlauf 7): urlaub.py, woche.py, feiertage.py. Jeder Test tötet einen Mutanten, den die übrigen
Tests überleben ließen. Alle Werte sind von Hand gerechnet, die Herleitung steht im Docstring des Tests."""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import konfig
from kern import urlaub, woche
from kern.regeln import Abschnitt
from tests.test_freizeit_live import startwerte_ab
from tests.test_kappung import mit_plus
from tests.vorlage import frisch


class Basis(unittest.TestCase):
    """Werkseinstellung vor und nach jedem Test."""

    def setUp(self):
        """Werkseinstellung herstellen und am Ende wieder zurücksetzen."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()


class Urlaubskonten(Basis):
    """Zusatzurlaub, Elternzeit-Kürzung und Konten des angesparten Urlaubs."""

    def test_eigener_zusatzurlaub_zaehlt_nur_versionen_des_jahres(self):
        """Version A ab 01.01.2024 mit 9 eigenen Tagen, Version B ab 01.06.2025 mit 3: im Jahr 2026 gilt B (01.01.2026 → 3). Der Beginn der
        älteren Version A (2024) gehört nicht zu den geprüften Tagen von 2026: 3, nicht 9."""
        konfig.aendern({"zusatzurlaub_art": konfig.ZUSATZ_EIGEN, "zusatzurlaub_tage": 9}, "ab_datum", "2024-01-01")
        konfig.aendern({"zusatzurlaub_art": konfig.ZUSATZ_EIGEN, "zusatzurlaub_tage": 3}, "ab_datum", "2025-06-01")
        self.assertEqual(urlaub.zusatzurlaub(2026, []), 3)

    def test_elternteilzeit_ohne_stunden_kuerzt_nicht(self):
        """Ein Abschnitt der Art Teilzeit mit 0 Std. ruht zwar (ohne Stunden), ist aber keine Elternzeit: kein Monat gekürzt, 0."""
        konfig.aendern({"elternzeit_kuerzen": True}, "rueckwirkend")
        teil = Abschnitt(date(2027, 3, 1), date(2027, 5, 31), 0, "teilzeit", "")
        self.assertEqual(urlaub.elternzeit_monate(2027, [teil]), 0)
        elternzeit = Abschnitt(date(2027, 3, 1), date(2027, 5, 31), 0, "elternzeit", "")
        self.assertEqual(urlaub.elternzeit_monate(2027, [elternzeit]), 3)

    def test_erst_ab_bei_genau_einem_tag_rest(self):
        """Konto 2027 mit 1 Tag, davon 0,5 Zuschlag erst ab 01.06.2027: am 01.03. hat es 1 Tag Rest (angespart_verfuegbar), buchbar sind nur
        0,5 (kein ganzer Tag), also nennt erst_ab genau dieses Konto; ab dem 01.06. ist 1 Tag buchbar."""
        k = urlaub.Konto(2027, 1.0, 0.5, date(2027, 6, 1))
        self.assertIs(urlaub.erst_ab([k], date(2027, 3, 1), {}), k)
        self.assertEqual(urlaub.buchbar([k], date(2027, 3, 1), {}), {})
        self.assertEqual(urlaub.buchbar([k], date(2027, 6, 1), {}), {2027: 1.0})

    def test_erst_ab_nicht_nach_dem_zuschlagsdatum(self):
        """Konto 2027 mit 3 Tagen, Zuschlag 1 ab 01.03.2027: am 01.06.2027 ist der Zuschlag buchbar, es fehlt nichts, erst_ab nennt kein Konto (None)."""
        k = urlaub.Konto(2027, 3.0, 1.0, date(2027, 3, 1))
        self.assertIsNone(urlaub.erst_ab([k], date(2027, 6, 1), {}))

    def test_bruecke_sterne_mindestens_ein_stern(self):
        """3 Urlaubstage bei nur 1 geschenkten Tag: 1 · 1 < 3 und 1 · 2 < 3, also ein Stern (nicht zwei)."""
        self.assertEqual([urlaub.bruecke_sterne(3, 1), urlaub.bruecke_sterne(2, 1), urlaub.bruecke_sterne(1, 1)], [1, 2, 3])


class Gleitzeit(Basis):
    """Gleitzeit-Konto und Freizeitkonto mit laufender Uhr."""

    def test_konto_zuwachs_am_stichtag_ueber_der_grenze(self):
        """Kappung an, Startsaldo 3450 min, Saldo 0 bis 30.09.2027: der Stand am Stichtag (3450) liegt über der Grenze (3000). Eine laufende
        Uhr (+60 min) ändert das Konto am Ende des Stichtags nicht (der Rest verfällt ohnehin): [0], nicht 3000 − 3450."""
        konfig.setzen({"gleitzeit_kappung": "an"})
        db = mit_plus(3450)
        self.assertEqual(woche.konto_zuwachs(db, date(2027, 9, 30), [60]), [0])

    def test_tagessalden_enthalten_den_letzten_tag(self):
        """Mo 27.09.2027 mit 9:00 HO (+60 gegen das Tagessoll 8:00) und Di 28.09. mit 7:00 (−60): bis Di liefert tagessalden beide Tage."""
        db = frisch()
        db.tage_setzen([(date(2027, 9, 27), 540, 0, "", ""), (date(2027, 9, 28), 420, 0, "", "")])
        self.assertEqual(woche.tagessalden(db, date(2027, 9, 28)), {date(2027, 9, 27): 60, date(2027, 9, 28): -60})

    def test_verlauf_spitzen_hoch_und_tief(self):
        """Gleiches Konto wie oben: Stand Mo 27.09. +60, Di 28.09. 0. Höchststand 60 am 27.09., Tiefststand 0 am 28.09."""
        db = frisch()
        db.tage_setzen([(date(2027, 9, 27), 540, 0, "", ""), (date(2027, 9, 28), 420, 0, "", "")])
        self.assertEqual(woche.verlauf_spitzen(db, 2027, date(2027, 9, 28)),
                         {"hoch": {"datum": "2027-09-27", "saldo_min": 60}, "tief": {"datum": "2027-09-28", "saldo_min": 0}})

    def test_verlauf_kappungen_am_ersten_tag_des_zeitraums(self):
        """Kappung an, Startsaldo 3450 min (Grenze 3000): am Stichtag 30.09.2027 verfallen 450 Minuten (07:30). Beginnt der Zeitraum genau
        am Stichtag, zählt er mit."""
        konfig.setzen({"gleitzeit_kappung": "an"})
        db = mit_plus(3450)
        r = woche.verlauf_kappungen(db, heute=date(2027, 9, 30), von=date(2027, 9, 30), bis=date(2027, 9, 30))
        self.assertEqual([(k["datum"], k["verfallen_min"]) for k in r], [("2027-09-30", 450)])

    def test_wochenziel_prozent_nie_negativ(self):
        """Negatives Ist (−60 von 480 Minuten Soll) ergibt 0 Prozent, nicht −13."""
        self.assertEqual(woche.wochenziel_balken(480, -60, 0)["prozent"], 0)

    def test_freizeit_zuwachs_am_tag_der_startwerte(self):
        """Startwerte ab Sonntag 06.12.2026: an genau diesem Tag zählt das Konto schon (ab ist der erste Tag), 90 min Arbeit am freien
        Sonntag erhöhen das Freizeitkonto um 90."""
        db = frisch()
        startwerte_ab(db, "2026-12-06")
        self.assertEqual(woche.freizeit_zuwachs(db, date(2026, 12, 6), [90]), [90])


if __name__ == "__main__":
    unittest.main()
