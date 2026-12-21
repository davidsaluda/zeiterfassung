# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Mutationsprobe Rechenkern (Dauerlauf 4): jeder Test tötet einen Mutanten, den die übrigen Rechenkern-Tests überleben ließen.
Alle Werte sind von Hand gerechnet, die Herleitung steht im Docstring des Tests."""
import os
import sys
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import konfig
from kern import bericht, regeln, urlaub, woche
from tests import vorlage

TAG = date(2030, 3, 12)      # nach regeln.KAPPZEIT_AB, ein Dienstag


class Rechenkern(unittest.TestCase):
    """Grenzfälle der Tagesrechnung und der Pausenregel."""

    def setUp(self):
        """Werkseinstellung vor und nach jedem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_pause_zweite_stufe_anteilig(self):
        """Stufen 6:00/0:30 und 9:00/0:45: bei 9:10 (550 Minuten) gilt Stufe 2 anteilig, 550 − 540 + 30 = 40 (nicht nur die Stufe 1 mit 30);
        bei 10:00 (600) voll 45."""
        konfig.setzen({"pausen": [[360, 30], [540, 45]]})
        self.assertEqual([regeln.pause_auto(m, TAG) for m in (510, 550, 600)], [30, 40, 45])

    def test_tagesgrenze_am_stichtag_der_kappzeit(self):
        """Am Stichtag KAPPZEIT_AB selbst (26.11.2026) gilt schon die Tagesgrenze der Regeln (hier 8:00 = 480), erst der Tag davor die feste 10:00."""
        konfig.setzen({"tagesgrenze_min": 480})
        self.assertEqual((regeln.tagesgrenze(regeln.KAPPZEIT_AB), regeln.tagesgrenze(date(2026, 11, 25))), (480, regeln.MAX_TAG_MIN))

    def test_aneinander_angrenzende_eintraege_keine_luecke(self):
        """08:00–12:00 und 12:00–16:00 grenzen aneinander: keine Lücke (von == bis zählt nicht)."""
        liste = [["ho", 480, 720, 0, 0], ["ho", 720, 960, 0, 0]]
        self.assertEqual(regeln.pausen_aufschluesseln(liste, TAG, 0)["luecken"], [])

    def test_zehn_stunden_fehler_vor_kappzeit_genau_auf_der_grenze(self):
        """Vor KAPPZEIT_AB gilt die feste Grenze 10:00: genau 600 Minuten sind erlaubt, 601 ohne Freigabe ein Fehler, mit Freigabe nicht."""
        tag = date(2026, 11, 25)
        self.assertEqual([regeln.zehn_stunden_fehler(tag, m, 0) for m in (600, 601)], [False, True])
        self.assertFalse(regeln.zehn_stunden_fehler(tag, 601, 1))

    def test_pause_von_hand_hoechstens_zehn_stunden(self):
        """Pause von Hand: genau 600 Minuten (10 Stunden) gehen (Kommen 00:00, Gehen 12:00, Arbeitszeit 120), 601 nicht."""
        self.assertEqual(regeln.arbeitszeit(0, 720, 600), (600, 120))
        self.assertFalse(regeln.uhrzeiten_gueltig(0, 720, 601))
        self.assertTrue(regeln.uhrzeiten_gueltig(0, 720, 600))

    def test_kommen_und_gehen_grenzen(self):
        """Kommen 23:59 (1439) geht, 24:00 (1440) nicht; Gehen gleich Kommen geht nicht, Gehen 48:00 (2880) geht, 2881 nicht."""
        self.assertEqual(regeln.arbeitszeit(1439, 1440, 0), (0, 1))
        for kommen, gehen in ((1440, 1441), (480, 480), (0, 2881)):
            with self.assertRaises(konfig.Meldung, msg=(kommen, gehen)):
                regeln.arbeitszeit(kommen, gehen, 0)
        self.assertEqual(regeln.arbeitszeit(0, 2880, 0), (0, 2880))

    def test_pause_gleich_spanne(self):
        """Pause genau so lang wie die Spanne (60 von 08:00 bis 09:00) geht mit 0 Minuten Arbeitszeit, 61 nicht."""
        self.assertEqual(regeln.arbeitszeit(480, 540, 60), (60, 0))
        with self.assertRaises(konfig.Meldung):
            regeln.arbeitszeit(480, 540, 61)

    def test_grenze_100_ist_ohne_grenze(self):
        """Grenze 100 heißt „ohne Grenze“: nie rot, auch nicht bei einer (unmöglichen) HO-Zeit über der Ist-Zeit (120 von 100); bei 99 schon."""
        self.assertFalse(regeln.ueber_grenze(120, 100, 100))
        self.assertTrue(regeln.ueber_grenze(120, 100, 99))


class Dienstbefreiung(unittest.TestCase):
    """Eingabeprüfung der stundenweisen Dienstbefreiung (befreit_pruefen)."""

    def setUp(self):
        """Werkseinstellung vor und nach jedem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_gespeicherter_wert_bleibt_erlaubt_anderer_wird_geprueft(self):
        """Dienstag 12.03.2030, Tagessoll 480: 481 Minuten ohne gearbeitete Zeit sind zu viel, 480 gehen. Ist der Wert schon gespeichert
        (bisher gleich befreit), bleibt er auch an einem Samstag erlaubt; ein anderer Wert am Samstag nicht."""
        frei = frozenset()
        with self.assertRaises(konfig.Meldung):
            regeln.befreit_pruefen(TAG, 481, 0, "", frei, [], 0)
        self.assertIsNone(regeln.befreit_pruefen(TAG, 480, 0, "", frei, [], 0))
        samstag = date(2030, 3, 16)
        self.assertIsNone(regeln.befreit_pruefen(samstag, 60, 0, "", frei, [], 60))
        with self.assertRaises(konfig.Meldung):
            regeln.befreit_pruefen(samstag, 60, 0, "", frei, [], 0)

    def test_null_minuten_werden_abgewiesen(self):
        """0 Minuten Dienstbefreiung weist die Eingabe ab (Zählregel), auch wenn bisher 0 gespeichert ist; 1 Minute geht."""
        with self.assertRaises(konfig.Meldung):
            regeln.befreit_pruefen(TAG, 0, 0, "", frozenset(), [], 0)
        self.assertIsNone(regeln.befreit_pruefen(TAG, 1, 0, "", frozenset(), [], 0))

    def test_befreit_gekappt_auf_tagessoll_minus_ho_und_buero(self):
        """Dienstag 12.03.2030: 300 Minuten Büro und 300 Minuten befreit werden auf Tagessoll − 300 gekappt (nicht Tagessoll − 0)."""
        soll = regeln.tagessoll_min(TAG, [])
        t = regeln.Tag(TAG, dst=300, befreit=300)
        self.assertEqual(regeln.befreit_min(TAG, t, frozenset(), [], None), soll - 300)

    def test_summe_ist_soll_und_geplant_mit_befreiung(self):
        """Ein Soll-Tag mit 240 HO und 120 befreit: ist_min 240, ist_soll_min 360 (mit befreit_min). Ein heutiger Tag nur mit 120 befreit
        plant Tagessoll − 120."""
        soll = regeln.tagessoll_min(TAG, [])
        s = regeln.summe([regeln.Tag(TAG, ho=240, befreit=120)], frozenset(), [], TAG, TAG, stichtag=TAG)
        self.assertEqual((s["ist_min"], s["ist_soll_min"], s["befreit_min"]), (240, 360, 120))
        g = regeln.summe([regeln.Tag(TAG, befreit=120)], frozenset(), [], TAG, TAG, stichtag=TAG)
        self.assertEqual(g["geplant_min"], soll - 120)


class Urlaubskonten(unittest.TestCase):
    """Konten angesparten Urlaubs (kern.urlaub)."""

    def test_zuschlag_ab_dem_stichtag_buchbar(self):
        """Konto 2025 mit 3 Tagen, davon 2 Zuschlag ab 01.04.2026: am 31.03. nur 1 Tag buchbar, am 01.04. selbst schon alle 3."""
        k = urlaub.Konto(2025, 3.0, 2.0, date(2026, 4, 1))
        self.assertEqual(urlaub.buchbar([k], date(2026, 3, 31), {}), {2025: 1.0})
        self.assertEqual(urlaub.buchbar([k], date(2026, 4, 1), {}), {2025: 3.0})

    def test_verfaellt_am_ende_des_dritten_folgejahres(self):
        """Angesparter Urlaub aus 2025 ist bis 31.12.2028 nutzbar (Herkunftsjahr plus drei Jahre)."""
        self.assertEqual(urlaub.verfaellt_am(2025), date(2028, 12, 31))

    def test_ansparen_grenze_rundet_ab(self):
        """Anspruch 25: die Hälfte ist 12,5, angespart wird in ganzen Tagen abgerundet, also 12; offen 20, verfallen 8 (nicht 13 angespart)."""
        self.assertEqual(urlaub.frist_verfall(20.0, 0.0, 25.0, 0.0, True), (20.0, 12.0, 8.0))

    def test_ansparen_konto_von_hand_zaehlt_auf_die_grenze(self):
        """Konto von Hand 5 Tage, Grenze 12 (Anspruch 25): es kommen nur 7 dazu (Konto dann 12), 13 der offenen 20 verfallen."""
        self.assertEqual(urlaub.frist_verfall(20.0, 0.0, 25.0, 5.0, True), (20.0, 7.0, 13.0))

    def test_zusatz_schwer_rundet_zugunsten_der_person_auf(self):
        """Zusatzurlaub nach § 208 SGB IX: 10 volle Monate bei 5 Arbeitstagen 4,17 → 5, ein Monat 0,42 → 1, 12 Monate genau 5, drei Tage Woche 3."""
        self.assertEqual([urlaub.zusatz_schwer(m) for m in ([5] * 10, [5], [5] * 12, [3] * 12, [])], [5, 1, 5, 3, 0])

    def test_zusatz_schwer_zaehlt_die_guenstigste_woche(self):
        """Wechselt die Woche im Jahr (6 Monate 5 Tage, 6 Monate 3 Tage), zählt die günstigste: 5 · 5 · 12 / 60 = 5 (mit der ungünstigsten wären es 3)."""
        self.assertEqual(urlaub.zusatz_schwer([5] * 6 + [3] * 6), 5)

    def test_erholung_gekuerzt_rundet_auf(self):
        """Ein Monat Elternzeit kürzt 30 Tage um 1/12: 27,5 wird zugunsten der Person auf 28 aufgerundet; ohne Monat bleiben 28,5 unverändert."""
        self.assertEqual((urlaub.erholung_gekuerzt(30.0, 1), urlaub.erholung_gekuerzt(28.5, 0)), (28.0, 28.5))

    def test_zusatz_im_rest_zuerst_erholung_uebrig(self):
        """Rest 30 Tage bei 25 Erholung und 10 Zusatz: übrig bleibt zuerst Erholungsurlaub, der Zusatzurlaub im Rest ist 5."""
        self.assertEqual(urlaub.zusatz_im_rest(30.0, 25.0, 10.0), 5.0)

    def test_frist_beamte_30_06_sonst_31_03(self):
        """Resturlaub-Frist 2026: Beamte Bayern bis 30.06., alle anderen bis 31.03."""
        self.assertEqual((urlaub.frist(2026, True), urlaub.frist(2026, False)), (date(2026, 6, 30), date(2026, 3, 31)))

    def test_frist_offen_teilen_zieht_genommenes_vom_zusatz_ab(self):
        """Übertrag 10 mit 4 Zusatzurlaub, bis zur Frist 1 genommen: offen 9, davon Zusatz 4 − 1 = 3, aus Erholung 6."""
        self.assertEqual(urlaub.frist_offen_teilen(10.0, 4.0, 1.0), (6.0, 3.0))


class Gleitzeitkonto(unittest.TestCase):
    """Freizeitausgleich und laufende Uhr im Konto (kern.woche)."""

    def setUp(self):
        """Werkseinstellung und frische Prüf-Datenbank."""
        self.db = vorlage.standard_db(self)

    def test_freizeitausgleich_kostet_nur_an_soll_tagen(self):
        """Teilzeit Mo–Do: ein Freizeitausgleich am freien Freitag 15.03.2030 kostet nichts (0), am Dienstag 12.03. das Tagessoll."""
        a = regeln.Abschnitt(date(2030, 1, 1), date(2030, 12, 31), 32.0, "normal", "Mo,Di,Mi,Do")
        freitag, dienstag = date(2030, 3, 15), TAG
        self.assertEqual(woche.freizeit_tag(freitag, regeln.Tag(freitag, art="freizeit"), frozenset(), [a]), 0)
        self.assertEqual(woche.freizeit_tag(dienstag, regeln.Tag(dienstag, art="freizeit"), frozenset(), [a]), -regeln.tagessoll_min(dienstag, [a]))

    def test_konto_zuwachs_am_tag_der_startwerte_zaehlt(self):
        """Beginnen die Startwerte genau heute („ab“ = Dienstag 12.03.2030), zählt die laufende Uhr schon: Gehen nach 60 Minuten ändert das Konto um 60."""
        self.db.startwerte_setzen({"ab": TAG.isoformat(), "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.assertEqual(woche.konto_zuwachs(self.db, TAG, [0, 60]), [0, 60])


class Startwerte(unittest.TestCase):
    """Vorbelegung der Konten in den Startwerten (bericht._konten_vorbelegt)."""

    def test_vortagskonto_genau_auf_der_grenze_erlaubt(self):
        """Ein Konto am Vortag von genau ±999:59 (59 999 Minuten) ist erlaubt, eine Minute mehr nicht (Meldung mit dem Stand)."""
        for stand in (59999, -59999):
            with mock.patch.object(woche, "konten_am_vortag", return_value={"gleitzeit_min": stand, "freizeit_min": 0}):
                self.assertEqual(bericht._konten_vorbelegt(None, date(2030, 3, 12), None)["gleitzeit_min"], stand)
        with mock.patch.object(woche, "konten_am_vortag", return_value={"gleitzeit_min": 60000, "freizeit_min": 0}):
            with self.assertRaises(konfig.KonfigFehler):
                bericht._konten_vorbelegt(None, date(2030, 3, 12), None)


if __name__ == "__main__":
    unittest.main()
