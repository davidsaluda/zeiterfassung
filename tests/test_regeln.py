# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import unittest
from datetime import date, timedelta

from daten import konfig
from kern import feiertage
from kern import regeln
from kern.regeln import Tag, Abschnitt, summe, ho_rest, ueberschritten, abschnitt_fuer, ist_soll_tag, tageszeit_gueltig, zahl_gueltig

LEER = frozenset()
MONATSENDE = {1: 31, 2: 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}


def jahr_soll(jahr):
    """Liefert die Soll-Tage je Monat des Jahres."""
    return [summe([], LEER, [], date(jahr, m, 1), date(jahr, m, MONATSENDE[m]))["soll_tage"] for m in range(1, 13)]


class T(unittest.TestCase):
    """Prüft den Rechenkern regeln: Soll, Gültigkeit von Eingaben, Quote, Abwesenheit, Teilzeit, Elternzeit und Schaltjahr."""
    def test_soll_2027_wie_excel(self):
        s = jahr_soll(2027)
        self.assertEqual(s, [19, 20, 21, 22, 18, 22, 22, 22, 22, 21, 21, 21])
        self.assertEqual(sum(s), 251)

    def test_tageszeit_gueltig(self):
        for ho, dst in ((0, 0), (1440, 0), (0, 1440), (1000, 440), (480, 60)):
            self.assertTrue(tageszeit_gueltig(ho, dst), (ho, dst))
        for ho, dst in ((1000, 441), (1441, 0), (-1, 0), (0, -1), (1.5, 0), (480.0, 0), ("480", 0), (None, 0), (True, 0), (0, False)):
            self.assertFalse(tageszeit_gueltig(ho, dst), (ho, dst))

    def test_zahl_gueltig(self):
        for w in (0, 30, 30.5, 366, 366.0):
            self.assertTrue(zahl_gueltig(w, 0, 366), w)
        for w in (-1, 366.5, float("inf"), float("nan"), "30", None, True, [30]):
            self.assertFalse(zahl_gueltig(w, 0, 366), w)

    def test_quote_und_rest(self):
        r = summe([Tag(date(2027, 1, 4), ho=1800, dst=600)], LEER, [], date(2027, 1, 1), date(2027, 1, 31))
        self.assertAlmostEqual(r["quote"], 0.75)
        self.assertFalse(r["quote_rot"])
        self.assertEqual(r["soll_min"], 9120)
        self.assertEqual(ho_rest(9120, 2400), 4896)
        self.assertEqual(ho_rest(9120, 7296), 0)
        self.assertEqual(ueberschritten(9120, 7297), 1)
        self.assertEqual(ueberschritten(9120, 7296), 0)

    def test_quote_rot_erst_ueber_80(self):
        """R1 (Festlegung 19.11.2026): genau 80,0 % sind erlaubt, rot erst darüber."""
        r = summe([Tag(date(2027, 1, 4), ho=2400, dst=600)], LEER, [], date(2027, 1, 1), date(2027, 1, 31))
        self.assertFalse(r["quote_rot"])                # 2400 / 3000 = 80,00 %: 240000 > 240000 ist falsch
        r = summe([Tag(date(2027, 1, 4), ho=2401, dst=600)], LEER, [], date(2027, 1, 1), date(2027, 1, 31))
        self.assertTrue(r["quote_rot"])                 # 2401 / 3001 = 80,01 %: 240100 > 240080

    def test_ohne_grenze_kein_und_nur_homeoffice_warnen_nie(self):
        """Wunsch vom 17.11.2026: Wer keine HO-Grenze hat, kein HO oder nur HO macht, bekommt keine Quote-Warnung."""
        from daten import konfig
        try:
            for modus in ("ohne", "kein", "nur"):
                konfig.setzen({"ho_modus": modus})
                r = summe([Tag(date(2027, 1, 4), ho=3000, dst=0)], LEER, [], date(2027, 1, 1), date(2027, 1, 31))
                self.assertFalse(r["quote_rot"], modus)
                self.assertEqual(r["ueberschritten"], 0, modus)
            konfig.setzen({"ho_modus": "grenze", "ho_grenze": 100})                   # auch mit Grenze 100 % ist 100 % HO nicht „über der Grenze“
            self.assertFalse(summe([Tag(date(2027, 1, 4), ho=3000)], LEER, [], date(2027, 1, 1), date(2027, 1, 31))["quote_rot"])
            with self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen({"ho_modus": "irgendwas"})
        finally:
            konfig.zuruecksetzen()

    def test_ohne_zeiten(self):
        r = summe([], LEER, [], date(2027, 2, 1), date(2027, 2, 28))
        self.assertIsNone(r["quote"])
        self.assertFalse(r["quote_rot"])

    def test_ho_und_dst_am_selben_tag(self):
        r = summe([Tag(date(2027, 1, 7), ho=240, dst=240), Tag(date(2027, 1, 8), ho=480)], LEER, [], date(2027, 1, 1), date(2027, 1, 31))
        self.assertEqual((r["dst_tage"], r["ho_tage"]), (1, 1))
        self.assertEqual((r["ho_min"], r["dst_min"]), (720, 240))

    def test_abwesenheit(self):
        tage = [Tag(date(2027, 1, 4), art="urlaub"), Tag(date(2027, 1, 2), art="urlaub"),      # Montag, Samstag
                Tag(date(2027, 1, 6), art="urlaub"),                                           # Feiertag
                Tag(date(2027, 1, 5), art="krank"), Tag(date(2027, 1, 7), art="krank_attest"),
                Tag(date(2027, 1, 8), art="krank_dienst"), Tag(date(2027, 1, 11), art="gleittag"),
                Tag(date(2027, 1, 12), art="angespart")]
        r = summe(tage, LEER, [], date(2027, 1, 1), date(2027, 1, 31))
        self.assertEqual((r["urlaub"], r["krank"], r["krank_attest"], r["krank_dienst"], r["gleittage"], r["angespart"]), (1, 2, 1, 1, 1, 1))
        self.assertEqual(r["soll_tage"], 19)
        self.assertEqual(r["soll_min"], (19 - 5) * 480)      # Urlaub, 2x krank, Gleittag, angespart ohne Soll-Zeit

    def test_elternzeit_und_teilzeit(self):
        ab = [Abschnitt(date(2027, 12, 20), date(2028, 1, 9), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"),
              Abschnitt(date(2028, 1, 10), date(2028, 3, 31), 28, "elternteilzeit", "Mo,Di,Mi,Do")]
        r = summe([], LEER, ab, date(2027, 12, 1), date(2028, 1, 31))
        # 20.–23.12. (4), 27.–30.12. (4), 3.–5.1. (3), 7.1. (1) = 12; 6.1. und die Feiertage sind frei
        self.assertEqual(r["elternzeit_tage"], 12)
        self.assertEqual(r["elternzeit_liste"][0], date(2027, 12, 20))
        self.assertIn(date(2028, 1, 5), r["elternzeit_liste"])
        self.assertNotIn(date(2028, 1, 6), r["elternzeit_liste"])
        self.assertTrue(ist_soll_tag(date(2028, 1, 13), LEER, ab))     # Donnerstag
        self.assertFalse(ist_soll_tag(date(2028, 1, 14), LEER, ab))    # Freitag
        r = summe([], LEER, ab, date(2028, 1, 10), date(2028, 1, 16))
        self.assertEqual(r["soll_tage"], 4)
        self.assertEqual(r["soll_min"], 4 * 420)

    def test_schaltjahr(self):
        ab = [Abschnitt(date(2028, 2, 28), date(2028, 3, 1), 0, "elternzeit", "Mo,Di,Mi,Do,Fr")]
        r = summe([], LEER, ab, date(2028, 2, 1), date(2028, 3, 31))
        self.assertEqual(r["elternzeit_tage"], 3)    # Mo 28.2., Di 29.2., Mi 1.3.
        self.assertEqual(abschnitt_fuer(date(2028, 2, 29), ab), ab[0])

    def test_elternzeit_art_am_tag(self):
        r = summe([Tag(date(2027, 3, 1), art="elternzeit")], LEER, [], date(2027, 3, 1), date(2027, 3, 31))
        self.assertEqual(r["elternzeit_tage"], 1)

    def test_rest_mit_stichtag(self):
        tage = [Tag(date(2027, 1, d), ho=480) for d in (4, 5, 6 + 1, 8)] + [Tag(date(2027, 1, d), dst=480) for d in (11, 12, 13, 14)]
        # 4 HO-Tage (4., 5., 7., 8.) = 1920, 4 Dienststellen-Tage = 1920; ab 15.1. noch 11 Soll-Tage x 480 = 5280
        r = summe(tage, LEER, [], date(2027, 1, 1), date(2027, 1, 31), stichtag=date(2027, 1, 15))
        self.assertEqual((r["ho_min"], r["dst_min"], r["geplant_min"], r["plan_min"]), (1920, 1920, 5280, 9120))
        self.assertEqual(r["grenze_min"], 7296)
        self.assertEqual(r["ho_rest"], 7296 - 1920)
        self.assertEqual(r["ueberschritten"], 0)

    def test_rest_passt_zur_quote(self):
        # vergangener Monat (Stichtag danach): Überschreitung genau dann, wenn Quote über 80 %
        stich = date(2030, 1, 1)
        for ho, dst in [(8500, 1500), (8000, 2000), (7999, 2001), (13000, 5000), (7800, 10800), (0, 600), (100, 0)]:
            r = summe([Tag(date(2027, 1, 4), ho=ho, dst=dst)], LEER, [], date(2027, 1, 1), date(2027, 1, 31), stichtag=stich)
            self.assertEqual(r["geplant_min"], 0)
            self.assertEqual(r["ueberschritten"] > 0, ho * 5 > 4 * (ho + dst), (ho, dst))
            if r["ho_rest"] > 0:
                self.assertLess(ho * 5, 4 * (ho + dst), (ho, dst))

    def test_ueberstunden_monat(self):
        # 130 h HO + 50 h Dienststelle = 72 % -> grün, trotz mehr Zeit als Soll
        r = summe([Tag(date(2027, 1, 4), ho=130 * 60, dst=50 * 60)], LEER, [], date(2027, 1, 1), date(2027, 1, 31), stichtag=date(2030, 1, 1))
        self.assertFalse(r["quote_rot"])
        self.assertEqual(r["ueberschritten"], 0)
        self.assertGreater(r["ho_rest"], 0)

    def test_abwesend_zaehlt_nicht_als_geplant(self):
        r = summe([Tag(date(2027, 1, 15), art="urlaub")], LEER, [], date(2027, 1, 15), date(2027, 1, 15), stichtag=date(2027, 1, 1))
        self.assertEqual(r["geplant_min"], 0)


class TagessollVerteilt(unittest.TestCase):
    """Fund 19.11.2026 (klein): Das Wochensoll wird in ganzen Minuten auf die Arbeitstage verteilt, die Summe ist genau das Wochensoll.
    Rest-Minuten bekommen die ersten Arbeitstage der Woche (Mo zuerst), gleich in welcher Reihenfolge die Tage eingetragen sind.
    Woche Mo 09. bis So 15.01.2040 ohne Feiertag; Fr 13.01.2040."""

    WOCHE = [date(2040, 1, 9 + n) for n in range(4)]          # Mo bis Do

    def setUp(self):
        """Setzt die Einstellungen nach dem Test zurück."""
        from daten import konfig
        self.addCleanup(konfig.zuruecksetzen)

    def test_regeln_33_5_stunden_vier_tage(self):
        """Regeln Mo–Do 33,5 h: 2010 Minuten, 2010 // 4 = 502 Rest 2: Mo und Di 503, Mi und Do 502, Summe 2010 (bisher 4 × 502 = 2008)."""
        from daten import konfig
        from kern.regeln import tagessoll_min
        konfig.setzen({"arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 33.5})
        self.assertEqual([tagessoll_min(d, []) for d in self.WOCHE], [503, 503, 502, 502])

    def test_abschnitt_reihenfolge_egal(self):
        """Abschnitt 37,5 h mit Tagen „Do,Mi,Di,Mo“: 2250 // 4 = 562 Rest 2 → Mo, Di 563, Mi, Do 562, Summe 2250 (bisher 4 × 562 = 2248).
        38,5 h: 2310 // 4 = 577 Rest 2 → 578, 578, 577, 577, Summe 2310 (bisher 4 × 578 = 2312). Fr ist kein Arbeitstag: 577 (nur der Grundwert)."""
        from kern.regeln import tagessoll_min
        for stunden, erwartet in ((37.5, [563, 563, 562, 562]), (38.5, [578, 578, 577, 577])):
            a = [Abschnitt(date(2040, 1, 1), date(2040, 1, 31), stunden, "teilzeit", "Do,Mi,Di,Mo")]
            self.assertEqual([tagessoll_min(d, a) for d in self.WOCHE], erwartet)
            self.assertEqual(sum(erwartet), round(stunden * 60))
        self.assertEqual(tagessoll_min(date(2040, 1, 13), a), 577)

    def test_glatt_und_null(self):
        """40 h auf 5 Tage: 480 an jedem Tag (kein Rest). 0 h: 0. Teilzeit 21 h Mo–Mi: 420. Schaltjahr bei 33,5 h Mo–Do: Do 29.02.2024 ist der
        4. Arbeitstag, also 502; Di 29.02.2028 ist Faschingsdienstag (Ostern 16.04.2028 − 47 Tage), also höchstens 4 h = 240."""
        from daten import konfig
        from kern.regeln import tagessoll_min
        self.assertEqual([tagessoll_min(date(2040, 1, 9 + n), []) for n in range(5)], [480] * 5)
        self.assertEqual(tagessoll_min(date(2040, 1, 9), [Abschnitt(date(2040, 1, 1), date(2040, 1, 31), 0.0, "elternzeit", "")]), 0)
        self.assertEqual(tagessoll_min(date(2040, 1, 9), [Abschnitt(date(2040, 1, 1), date(2040, 1, 31), 21.0, "elternteilzeit", "Mo,Di,Mi")]), 420)
        konfig.setzen({"arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 33.5})
        self.assertEqual((tagessoll_min(date(2024, 2, 29), []), tagessoll_min(date(2028, 2, 29), [])), (502, 240))

    def test_woche_mit_feiertag_und_fasching(self):
        """33,5 h Mo–Do in der Woche mit Neujahr Di 01.01.2030: Mo 31.12.2029 ist Silvester (frei), also nur Mi 502 und Do 502 als Soll-Tage.
        Faschingsdienstag 05.03.2030 (Di, 2. Arbeitstag, 503) bleibt bei fasching_std 4 h auf 240 begrenzt."""
        from daten import konfig
        from kern.regeln import tagessoll_min
        konfig.setzen({"arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 33.5})
        soll = sum(tagessoll_min(d, []) for d in (date(2029, 12, 31), date(2030, 1, 1), date(2030, 1, 2), date(2030, 1, 3)) if ist_soll_tag(d, LEER, []))
        self.assertEqual(soll, 1004)
        self.assertEqual(tagessoll_min(date(2030, 3, 5), []), 240)


class FeiertageGueltigAb(unittest.TestCase):
    """Fund 19.11.2026 (klein): Feiertage mit den Jahren, in denen sie galten (Daten ab 1970)."""

    def setUp(self):
        """Setzt die Einstellungen nach dem Test zurück."""
        from daten import konfig
        self.addCleanup(konfig.zuruecksetzen)

    def _mit(self, bl, jahr):
        """Feiertage des Jahres im Bundesland bl (rückwirkend gesetzt)."""
        from daten import konfig
        from kern import feiertage
        konfig.setzen({"bundesland": bl})
        return feiertage.feiertage(jahr)

    def test_reformationstag(self):
        """2017 (500 Jahre Reformation) überall frei, auch in BY; 2016 und 2018 in BY nicht. In NI ab 2018, 2016 nicht; in SN immer."""
        self.assertIn(date(2017, 10, 31), self._mit("BY", 2017))
        self.assertNotIn(date(2016, 10, 31), self._mit("BY", 2016))
        self.assertNotIn(date(2018, 10, 31), self._mit("BY", 2018))
        self.assertIn(date(2018, 10, 31), self._mit("NI", 2018))
        self.assertNotIn(date(2016, 10, 31), self._mit("NI", 2016))
        self.assertIn(date(2016, 10, 31), self._mit("SN", 2016))

    def test_tag_der_einheit(self):
        """03.10. ab 1990, davor der 17.06. (bis 1990): 1985 frei am 17.06., nicht am 03.10.; 1990 beide; 1991 nur der 03.10."""
        f = self._mit("BY", 1985)
        self.assertIn(date(1985, 6, 17), f)
        self.assertNotIn(date(1985, 10, 3), f)
        f = self._mit("BY", 1990)
        self.assertTrue({date(1990, 6, 17), date(1990, 10, 3)} <= set(f))
        f = self._mit("BY", 1991)
        self.assertIn(date(1991, 10, 3), f)
        self.assertNotIn(date(1991, 6, 17), f)

    def test_frauentag_weltkindertag_buss_und_bettag(self):
        """Frauentag BE ab 2019 (08.03.2018 nicht, 08.03.2019 frei). Weltkindertag TH ab 2019 (20.09.2018 nicht, 20.09.2019 frei).
        Buß- und Bettag bis 1994 überall (Mi 16.11.1994 in BY frei), danach nur SN (Mi 22.11.1995: BY nicht, SN frei)."""
        self.assertNotIn(date(2018, 3, 8), self._mit("BE", 2018))
        self.assertIn(date(2019, 3, 8), self._mit("BE", 2019))
        self.assertNotIn(date(2018, 9, 20), self._mit("TH", 2018))
        self.assertIn(date(2019, 9, 20), self._mit("TH", 2019))
        self.assertIn(date(1994, 11, 16), self._mit("BY", 1994))
        self.assertNotIn(date(1995, 11, 22), self._mit("BY", 1995))
        self.assertIn(date(1995, 11, 22), self._mit("SN", 1995))


class MutationRegeln(unittest.TestCase):
    """Grenzen der Zählregeln aus der Mutationsprobe vom 19.11.2026: jeder Test tötet mindestens einen Mutanten, den vorher kein Test bemerkte.
    Alle erwarteten Werte sind von Hand gerechnet, die Herleitung steht im Docstring."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def januar(self, *tage):
        """Summe Januar 2027 (abgeschlossen: Stichtag 01.02.2027, nichts mehr geplant)."""
        return regeln.summe(list(tage), LEER, [], date(2027, 1, 1), date(2027, 1, 31), stichtag=date(2027, 2, 1))

    def test_grenze_des_zeitraums_nicht_die_von_heute(self):
        """Regelwechsel: bis 31.12.2025 gilt 80 %, ab 01.01.2026 nur 50 %. Der Januar 2025 wird mit den 80 % von damals bewertet.
        Mo 13.01.2025: HO 360, Büro 240, Ist 600. Quote 360 / 600 = 60 %: 36000 > 80 × 600 = 48000 ist falsch, nicht rot.
        Grenze in Minuten 600 × 80 // 100 = 480, Rest 480 − 360 = 120, überschritten 0. (Mit 50 %: 36000 > 30000, rot, Grenze 300, Rest 0, über 60.)"""
        konfig.aendern({"ho_grenze": 50}, "ab_datum", "2026-01-01")
        s = regeln.summe([Tag(date(2025, 1, 13), ho=360, dst=240)], LEER, [], date(2025, 1, 1), date(2025, 1, 31), stichtag=date(2025, 2, 1))
        self.assertEqual((s["quote_rot"], s["grenze_min"], s["ho_rest"], s["ueberschritten"]), (False, 480, 120, 0))

    def test_grenze_99_prozent(self):
        """Grenze 99 % (erlaubt sind 1 bis 100): 600 HO von 600 = 100 %: 60000 >= 99 × 600 = 59400, rot.
        Nur bei 100 % gibt es keine Grenze; 99 % ist eine echte Grenze."""
        konfig.setzen({"ho_grenze": 99})
        self.assertTrue(self.januar(Tag(date(2027, 1, 4), ho=600))["quote_rot"])

    def test_eine_minute_homeoffice_ist_rot(self):
        """Kleinster Monat: 1 Minute HO, 0 Büro = 100 %: 1 × 100 = 100 >= 80 × 1 = 80, rot (Ist 1 Minute reicht für eine Quote)."""
        self.assertTrue(self.januar(Tag(date(2027, 1, 4), ho=1))["quote_rot"])

    def test_eine_minute_zaehlt_als_tag(self):
        """Mo 04.01.2027: HO 479 und 1 Minute Büro ist ein Büro-Tag (Tag mit HO und Büro zählt als Büro-Tag).
        Di 05.01.2027: nur 1 Minute HO ist ein HO-Tag. Zusammen: 1 Büro-Tag, 1 HO-Tag, HO 480, Büro 1."""
        s = self.januar(Tag(date(2027, 1, 4), ho=479, dst=1), Tag(date(2027, 1, 5), ho=1))
        self.assertEqual((s["dst_tage"], s["ho_tage"], s["ho_min"], s["dst_min"]), (1, 1, 480, 1))

    def test_tagessoll_rundet_krumme_wochenstunden(self):
        """39,8 Wochenstunden an 5 Tagen: 39,8 × 60 = 2388 Minuten, 2388 / 5 = 477,6, gerundet 478 (nicht abgeschnitten 477).
        Einmal als Teilzeit-Abschnitt, einmal als Regel ohne Abschnitt."""
        teil = [Abschnitt(date(2031, 3, 1), date(2031, 3, 31), 39.8, "teilzeit", "Mo,Di,Mi,Do,Fr")]
        self.assertEqual(regeln.tagessoll_min(date(2031, 3, 12), teil), 478)
        konfig.setzen({"wochenstunden": 39.8})
        self.assertEqual(regeln.tagessoll_min(date(2031, 3, 12), []), 478)

    def test_fasching_deckel_nur_wenn_das_soll_groesser_ist(self):
        """Teilzeit 15 h an 5 Tagen: 15 × 60 / 5 = 180 je Tag. Faschingsdienstag 25.02.2031: Deckel 4 h = 240 ist größer, es bleibt bei 180.
        Abschnitt ohne Arbeitstage (0 h): Soll 0, auch am Faschingsdienstag (nicht 240)."""
        teil = [Abschnitt(date(2031, 2, 1), date(2031, 2, 28), 15.0, "teilzeit", "Mo,Di,Mi,Do,Fr")]
        leer = [Abschnitt(date(2031, 2, 1), date(2031, 2, 28), 0.0, "elternzeit", "")]
        self.assertEqual(regeln.tagessoll_min(date(2031, 2, 25), teil), 180)
        self.assertEqual(regeln.tagessoll_min(date(2031, 2, 25), leer), 0)

    def test_fasching_deckel_mit_krummen_stunden(self):
        """Faschingsdienstag 25.02.2031 mit Deckel 3,83 h: 3,83 × 60 = 229,8 Minuten, gerundet 230 (nicht abgeschnitten 229)."""
        konfig.setzen({"fasching_std": 3.83})
        self.assertEqual(regeln.tagessoll_min(date(2031, 2, 25), []), 230)


    def test_grenze_als_angabe_schlaegt_die_von_heute(self):
        """Voreinstellung heute 80 %. Mit der Angabe 60 % rechnen die drei Funktionen mit 60, nicht mit der heutigen Grenze:
        Grenze 600 × 60 // 100 = 360 (mit 80 wären es 480); Rest 360 − 100 = 260; überschritten 400 − 360 = 40."""
        self.assertEqual(regeln.grenze_min(600, 60), 360)
        self.assertEqual(regeln.ho_rest(600, 100, 60), 260)
        self.assertEqual(regeln.ueberschritten(600, 400, 60), 40)

    def test_ho_grenze_am_tag(self):
        """Regelwechsel zum 01.01.2026 von 80 % auf 50 %: am 31.12.2025 gelten noch 80, am 01.01.2026 schon 50."""
        konfig.aendern({"ho_grenze": 50}, "ab_datum", "2026-01-01")
        self.assertEqual((regeln.ho_grenze(date(2025, 12, 31)), regeln.ho_grenze(date(2026, 1, 1))), (80, 50))

    def test_ueberschneidung_spaeterer_beginn_gilt(self):
        """Teilzeit 30 h Mo–Fr im ganzen Jahr 2031, darin Elternzeit 0 h im März. Am Mi 12.03.2031 gilt die Elternzeit (späterer Beginn),
        egal in welcher Reihenfolge: kein Soll-Tag, aber Elternzeit-Tag. Am Mi 12.02.2031 gilt die Teilzeit: 30 × 60 / 5 = 360 Minuten."""
        teil = Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 30.0, "teilzeit", "Mo,Di,Mi,Do,Fr")
        eltern = Abschnitt(date(2031, 3, 1), date(2031, 3, 31), 0.0, "elternzeit", "")
        for beide in ([teil, eltern], [eltern, teil]):
            self.assertIs(regeln.abschnitt_fuer(date(2031, 3, 12), beide), eltern)
            self.assertFalse(regeln.ist_soll_tag(date(2031, 3, 12), LEER, beide))
            self.assertTrue(regeln.ist_elternzeit_tag(date(2031, 3, 12), LEER, beide))
            self.assertIs(regeln.abschnitt_fuer(date(2031, 2, 12), beide), teil)
            self.assertEqual(regeln.tagessoll_min(date(2031, 2, 12), beide), 360)

    def test_elternzeit_tage_nur_art_elternzeit_mit_0_stunden(self):
        """Woche Mo 03.03. bis Fr 07.03.2031: 5 Werktage, kein Feiertag.
        Abschnitt „Mutterschutz“ mit 0 h: 0 Elternzeit-Tage. Abschnitt „Elternzeit“ mit 20 h Mo–Fr: Arbeitstage, 0 Elternzeit-Tage,
        Soll 5 × (20 × 60 / 5 = 240) = 1200. Abschnitt „Elternzeit“ mit 0 h: 5 Elternzeit-Tage, kein Soll."""
        def woche(stunden, art, tage):
            """Liefert Elternzeit-Tage, Soll-Tage und Soll-Minuten einer Märzwoche 2031 mit dem gegebenen Abschnitt."""
            ab = [Abschnitt(date(2031, 3, 1), date(2031, 3, 31), stunden, art, tage)]
            s = regeln.summe([], LEER, ab, date(2031, 3, 3), date(2031, 3, 7), stichtag=date(2031, 4, 1))
            return s["elternzeit_tage"], s["soll_tage"], s["soll_min"]
        self.assertEqual(woche(0.0, "mutterschutz", ""), (0, 0, 0))
        self.assertEqual(woche(20.0, "elternzeit", "Mo,Di,Mi,Do,Fr"), (0, 5, 1200))
        self.assertEqual(woche(0.0, "elternzeit", ""), (5, 0, 0))

    def test_wochenende_und_feiertag_in_elternzeit_trennen_krankphase_nicht(self):
        """Elternzeit 0 h vom 01.03. bis 30.04.2031. Sa 08.03. und So 09.03. sind keine Werktage und Karfreitag 11.04.2031
        (Ostern 13.04.2031) ist Feiertag: sie trennen keine Krankphase. Mo 10.03. ist Werktag im 0-h-Abschnitt: trennt.
        Krank am Fr 07.03. und Mo 10.03.: dazwischen liegen nur Sa und So, also ein Zeitraum."""
        ab = [Abschnitt(date(2031, 3, 1), date(2031, 4, 30), 0.0, "elternzeit", "")]
        trennt = lambda d: regeln.unterbricht_krank(d, LEER, ab)
        self.assertEqual([trennt(date(2031, 3, 8)), trennt(date(2031, 3, 9)), trennt(date(2031, 4, 11)), trennt(date(2031, 3, 10))],
                         [False, False, False, True])
        tage = [date(2031, 3, 7), date(2031, 3, 10)]
        self.assertEqual(regeln.zeitraeume_bilden(tage, trennt), [tage])

    def test_abschnitt_ohne_angabe_hat_40_stunden(self):
        """Ein Abschnitt ohne Stunden und Tage hat 40 h Mo–Fr, auch wenn die Regeln 30 h sagen: 40 × 60 / 5 = 480 je Tag."""
        konfig.setzen({"wochenstunden": 30})
        a = Abschnitt(date(2031, 3, 1), date(2031, 3, 31))
        self.assertEqual((a.wochenstunden, a.arbeitstage), (40.0, "Mo,Di,Mi,Do,Fr"))
        self.assertEqual(regeln.tagessoll_min(date(2031, 3, 12), [a]), 480)

    def test_pause_genau_auf_einer_stufe(self):
        """Hält das heutige „über“ fest (Vorgabe 19.11.2026: Pausenstufen so lassen; regeln-092).
        Voreinstellung „über 6:00 = 0:30“: genau 6:00 (360) ist nicht darüber, Pause 0; 6:01 anteilig 1 Minute.
        Enge Stufen 6:00/0:30 und 6:10/0:45: genau 6:10 (370) ist nicht „über 6:10“, es gilt nur Stufe 1 anteilig: 370 − 360 = 10."""
        d = date(2031, 3, 12)
        self.assertEqual((regeln.pause_auto(360, d), regeln.pause_auto(361, d)), (0, 1))
        konfig.setzen({"pausen": [[360, 30], [370, 45]]})
        self.assertEqual(regeln.pause_auto(370, d), 10)


GEMEINSAM = {"Neujahr", "Karfreitag", "Ostermontag", "Tag der Arbeit", "Christi Himmelfahrt", "Pfingstmontag", "Tag der Dt. Einheit",
             "1. Weihnachtstag", "2. Weihnachtstag"}
EXTRA_2026 = {"BW": {"Heilige Drei Könige", "Fronleichnam", "Allerheiligen"}, "BY": {"Heilige Drei Könige", "Fronleichnam", "Allerheiligen"},
              "BE": {"Frauentag"}, "BB": {"Reformationstag"}, "HB": {"Reformationstag"}, "HH": {"Reformationstag"}, "HE": {"Fronleichnam"},
              "MV": {"Frauentag", "Reformationstag"}, "NI": {"Reformationstag"}, "NW": {"Fronleichnam", "Allerheiligen"},
              "RP": {"Fronleichnam", "Allerheiligen"}, "SL": {"Fronleichnam", "Mariä Himmelfahrt", "Allerheiligen"},
              "SN": {"Reformationstag", "Buß- und Bettag"}, "ST": {"Heilige Drei Könige", "Reformationstag"}, "SH": {"Reformationstag"},
              "TH": {"Weltkindertag", "Reformationstag"}}


def ostern_gauss(j):
    """Ostersonntag nach der ursprünglichen Formel von Gauß mit den beiden Ausnahmen (anders gerechnet als feiertage.ostern, zum Gegenrechnen)."""
    a, b, c, k = j % 19, j % 4, j % 7, j // 100
    p, q = (13 + 8 * k) // 25, k // 4
    m, n = (15 - p + k - q) % 30, (4 + k - q) % 7
    d = (19 * a + m) % 30
    e = (2 * b + 4 * c + 6 * d + n) % 7
    if d == 29 and e == 6:
        return date(j, 4, 19)
    if d == 28 and e == 6 and (11 * m + 11) % 30 < 19:
        return date(j, 4, 18)
    return date(j, 3, 22) + timedelta(days=d + e)


class OsternImBereich(unittest.TestCase):
    """Osterformel im ganzen erlaubten Bereich 1970 bis 2200 (Mutationsprobe feiertage :11 bis :20; vorher nur 2027 und 2028 geprüft)."""

    def test_bekannte_daten_auch_frueh_und_spaet(self):
        """Bekannte Ostersonntage, darunter der früheste (23.03.2008) und Ausnahmen der Formel (19.04.1981, 18.04.2049, 19.04.2076)."""
        for d in (date(1970, 3, 29), date(1981, 4, 19), date(2000, 4, 23), date(2008, 3, 23), date(2011, 4, 24), date(2019, 4, 21),
                  date(2038, 4, 25), date(2049, 4, 18), date(2076, 4, 19)):
            self.assertEqual(feiertage.ostern(d.year), d)

    def test_ganzer_bereich_1970_bis_2200(self):
        """Jedes Jahr: gleich wie die Originalformel, ein Sonntag, zwischen 22.03. und 25.04."""
        for j in range(1970, 2201):
            o = feiertage.ostern(j)
            self.assertEqual(o, ostern_gauss(j), j)
            self.assertEqual(o.weekday(), 6, j)
            self.assertTrue(date(j, 3, 22) <= o <= date(j, 4, 25), j)


class FeiertageJeLandUndJahr(unittest.TestCase):
    """Gesetzliche Feiertage aller 16 Länder und die Jahre, in denen sie galten (Mutationsprobe feiertage :32 bis :50)."""

    def namen(self, jahr, bl):
        """Namen der gesetzlichen Feiertage eines Landes im Jahr."""
        return set(feiertage._feiertage(jahr, bl).values())

    def test_namen_je_land_2026(self):
        """2026: die neun gemeinsamen Feiertage und je Land die eigenen."""
        for bl, extra in EXTRA_2026.items():
            self.assertEqual(self.namen(2026, bl), GEMEINSAM | extra, bl)

    def test_feste_daten_2026(self):
        """Datum je Name 2026 (Ostern 05.04.): Karfreitag 03.04., Himmelfahrt +39 = 14.05., Pfingstmontag +50 = 25.05.,
        Fronleichnam +60 = 04.06., Buß- und Bettag Mittwoch vor dem 23.11. = 18.11."""
        f = {n: d for bl in EXTRA_2026 for d, n in feiertage._feiertage(2026, bl).items()}
        self.assertEqual(f, {"Neujahr": date(2026, 1, 1), "Karfreitag": date(2026, 4, 3), "Ostermontag": date(2026, 4, 6),
                             "Tag der Arbeit": date(2026, 5, 1), "Christi Himmelfahrt": date(2026, 5, 14), "Pfingstmontag": date(2026, 5, 25),
                             "Tag der Dt. Einheit": date(2026, 10, 3), "1. Weihnachtstag": date(2026, 12, 25), "2. Weihnachtstag": date(2026, 12, 26),
                             "Heilige Drei Könige": date(2026, 1, 6), "Frauentag": date(2026, 3, 8), "Fronleichnam": date(2026, 6, 4),
                             "Mariä Himmelfahrt": date(2026, 8, 15), "Weltkindertag": date(2026, 9, 20), "Reformationstag": date(2026, 10, 31),
                             "Allerheiligen": date(2026, 11, 1), "Buß- und Bettag": date(2026, 11, 18)})

    def test_neue_feiertage_erst_ab_ihrem_jahr(self):
        """Grenzjahr und Vorjahr: Frauentag BE ab 2019 und MV ab 2023, Weltkindertag TH ab 2019, Reformationstag HB/HH/NI/SH ab 2018
        (als Vorjahr dort 2016, weil 2017 überall frei war)."""
        for bl, name, ab in (("BE", "Frauentag", 2019), ("MV", "Frauentag", 2023), ("TH", "Weltkindertag", 2019),
                             ("HB", "Reformationstag", 2018), ("HH", "Reformationstag", 2018), ("NI", "Reformationstag", 2018),
                             ("SH", "Reformationstag", 2018)):
            vorher = 2016 if name == "Reformationstag" else ab - 1
            self.assertNotIn(name, self.namen(vorher, bl), (bl, vorher))
            self.assertIn(name, self.namen(ab, bl), (bl, ab))

    def test_reformationstag_2017_ueberall(self):
        """500 Jahre Reformation: 31.10.2017 in allen Ländern frei, in Bayern 2016 und 2018 nicht."""
        for bl in EXTRA_2026:
            self.assertEqual(feiertage._feiertage(2017, bl).get(date(2017, 10, 31)), "Reformationstag", bl)
        self.assertNotIn(date(2016, 10, 31), feiertage._feiertage(2016, "BY"))
        self.assertNotIn(date(2018, 10, 31), feiertage._feiertage(2018, "BY"))

    def test_tag_der_einheit_1989_1990_1991(self):
        """Bis 1990 am 17.06., ab 1990 am 03.10., 1990 beide."""
        tage = lambda j: sorted(d for d, n in feiertage._feiertage(j, "BY").items() if n == "Tag der Dt. Einheit")
        self.assertEqual(tage(1989), [date(1989, 6, 17)])
        self.assertEqual(tage(1990), [date(1990, 6, 17), date(1990, 10, 3)])
        self.assertEqual(tage(1991), [date(1991, 10, 3)])

    def test_buss_und_bettag(self):
        """Mittwoch vor dem 23.11.: bis 1994 überall (BY 16.11.1994 ja, 1995 nein), danach nur Sachsen; dort jedes Jahr genau einer."""
        self.assertEqual(feiertage._feiertage(1994, "BY")[date(1994, 11, 16)], "Buß- und Bettag")
        self.assertNotIn("Buß- und Bettag", self.namen(1995, "BY"))
        for d in (date(1995, 11, 22), date(2022, 11, 16), date(2023, 11, 22), date(2024, 11, 20), date(2025, 11, 19), date(2027, 11, 17)):
            self.assertEqual(feiertage._feiertage(d.year, "SN")[d], "Buß- und Bettag")
        for j in range(1970, 2201):
            bub = [d for d, n in feiertage._feiertage(j, "SN").items() if n == "Buß- und Bettag"]
            self.assertEqual(len(bub), 1, j)
            self.assertEqual(bub[0].weekday(), 2, j)
            self.assertTrue(bub[0].month == 11 and 16 <= bub[0].day <= 22, j)


class FeiertageRegelVersionen(unittest.TestCase):
    """Einstellungen, die die Feiertage ändern: Mariä Himmelfahrt in Bayern, 24.12./31.12., Bundesland-Wechsel mitten im Jahr."""

    def setUp(self):
        """Regeln ab Werk, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_himmelfahrt_frei_nur_in_bayern(self):
        """Der Schalter „Mariä Himmelfahrt frei“ wirkt nur in Bayern; nach dem Wechsel nach NW ist der 15.08. kein Feiertag."""
        konfig.aendern({"himmelfahrt_frei": True}, "rueckwirkend")
        self.assertEqual(feiertage.feiertage(2026)[date(2026, 8, 15)], "Mariä Himmelfahrt")
        konfig.aendern({"himmelfahrt_frei": True, "bundesland": "NW"}, "rueckwirkend")
        self.assertNotIn(date(2026, 8, 15), feiertage.feiertage(2026))

    def test_sondertage_nur_in_freie_tage(self):
        """24.12. und 31.12. stehen nicht unter den Feiertagen, nur unter den freien Tagen (ab Werk beide frei)."""
        self.assertNotIn(date(2027, 12, 24), feiertage.feiertage(2027))
        self.assertNotIn(date(2027, 12, 31), feiertage.feiertage(2027))
        frei = feiertage.freie_tage(2027)
        self.assertEqual((frei[date(2027, 12, 24)], frei[date(2027, 12, 31)]), ("Heiligabend", "Silvester"))

    def test_version_gilt_ab_ihrem_ersten_tag_bis_vor_die_naechste(self):
        """Berlin, ab 06.01.2031 Bayern, ab 01.11.2031 wieder Berlin: Heilige Drei Könige (erster Tag der Bayern-Version) und
        Fronleichnam 12.06.2031 sind frei, Allerheiligen 01.11. (erster Tag der Berlin-Version) nicht, Frauentag 08.03. nicht (Bayern)."""
        konfig.aendern({"bundesland": "BE"}, "rueckwirkend")
        konfig.aendern({"bundesland": "BY"}, "ab_datum", "2031-01-06")
        konfig.aendern({"bundesland": "BE"}, "ab_datum", "2031-11-01")
        f = feiertage.feiertage(2031)
        self.assertEqual(f[date(2031, 1, 6)], "Heilige Drei Könige")
        self.assertEqual(f[date(2031, 6, 12)], "Fronleichnam")
        self.assertNotIn(date(2031, 11, 1), f)
        self.assertNotIn(date(2031, 3, 8), f)
        self.assertIn(date(2031, 12, 25), f)


if __name__ == "__main__":
    unittest.main()
