# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zweite Mutationsprobe Rechenkern (Dauerlauf 5): jeder Test tötet einen Mutanten, den die übrigen Rechenkern-Tests überleben ließen.
Alle Werte sind von Hand gerechnet, die Herleitung steht im Docstring des Tests."""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import konfig
from kern import bericht, regeln
from tests.vorlage import frisch


class Basis(unittest.TestCase):
    """Werkseinstellung vor und nach jedem Test."""

    def setUp(self):
        """Werkseinstellung herstellen und am Ende wieder zurücksetzen."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()


class Jahreslimits(Basis):
    """Welche Einträge das Jahreslimit zählt (regeln.limit_bisher)."""

    def test_kind_krank_zaehlt_nur_arbeitstage(self):
        """Teilzeit Mo–Do: zehn Kind-krank-Einträge an Freitagen (kein Arbeitstag, Limit 10) zählen nicht, ein Mittwoch (11.08.2027) bleibt erlaubt."""
        teil = regeln.Abschnitt(date(2027, 1, 1), date(2027, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do")
        freitage = [date(2027, 6, 4), date(2027, 6, 11), date(2027, 6, 18), date(2027, 6, 25), date(2027, 7, 2),
                    date(2027, 7, 9), date(2027, 7, 16), date(2027, 7, 23), date(2027, 7, 30), date(2027, 8, 6)]
        self.assertEqual({d.weekday() for d in freitage}, {4})
        arten = {d: "kind_krank" for d in freitage}
        regeln.ganzen_tag_pruefen(date(2027, 8, 11), "kind_krank", 0, frozenset(), [teil], arten)
        self.assertEqual(regeln.limit_bisher(date(2027, 8, 11), "kind_krank", arten, frozenset(), [teil]), 0)

    def test_gleittage_in_elternzeit_ohne_stunden_zaehlen_nicht(self):
        """20 Gleittage (Limit 20) an den Werktagen 01.–26.02.2027 in einem Elternzeit-Abschnitt mit 0 Std. zählen für das Limit nicht:
        ein Gleittag am 14.07.2027 ist erlaubt. Ohne den Abschnitt wären es 20 von 20 und der Tag würde abgelehnt."""
        arten = {d: "gleittag" for d in (date(2027, 2, t) for t in (1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 15, 16, 17, 18, 19, 22, 23, 24, 25, 26))}
        eltern = regeln.Abschnitt(date(2027, 2, 1), date(2027, 2, 28), 0.0, "elternzeit", "")
        regeln.ganzen_tag_pruefen(date(2027, 7, 14), "gleittag", 0, frozenset(), [eltern], arten)
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(date(2027, 7, 14), "gleittag", 0, frozenset(), [], arten)


class Prognose(Basis):
    """Status der Prognose an der Grenze zwischen „sicher“ und „knapp“ (bericht.prognose)."""

    def test_reserve_genau_ein_tag_ist_sicher(self):
        """Februar 2027 (Mo 01.–Fr 26., 4 volle Wochen, 20 Soll-Tage zu 8:00, Faschingsdienstag ohne Kürzung), ganz in der Zukunft:
        geplant 160:00, Grenze 80 % = 128:00. Bei 1,25 Büro-Tagen je Woche sind es 5 Büro-Tage = 40:00, HO am Ende 120:00,
        Reserve 8:00 = genau ein Tag: „sicher“ (erst unter einem Tag „knapp“). Bei 1,0 Büro-Tag je Woche: Reserve 0, „knapp“."""
        konfig.setzen({"fasching_std": None})
        db = frisch()
        db.meta_setzen("buero_pro_woche_monat", "1.25")
        p = bericht.prognose(db, 2027, 2, heute=date(2027, 1, 20))
        self.assertEqual((p["reserve_min"], p["tag_laenge"], p["status"]), (480, "08:00", "sicher"))
        db.meta_setzen("buero_pro_woche_monat", "1.0")
        p = bericht.prognose(db, 2027, 2, heute=date(2027, 1, 20))
        self.assertEqual((p["reserve_min"], p["status"]), (0, "knapp"))


TAG = date(2030, 3, 12)      # nach regeln.KAPPZEIT_AB, ein Dienstag, Tagessoll 8:00 (480)


class Summen(Basis):
    """Zähler und Soll in regeln.summe."""

    def test_soll_tage_und_soll_min_erst_ab_dem_beginn_des_kontos(self):
        """Dienstag 12.03.2030 ohne Eintrag: Beginnt das Gleitzeit-Konto erst am Mittwoch (soll_ab), zählt der Dienstag nicht (0 Tage, 0 Minuten);
        beginnt es am Dienstag selbst, zählt er mit (1 Tag, 480 Minuten)."""
        spaeter = regeln.summe([], frozenset(), [], TAG, TAG, stichtag=TAG, soll_ab=date(2030, 3, 13))
        gleich = regeln.summe([], frozenset(), [], TAG, TAG, stichtag=TAG, soll_ab=TAG)
        self.assertEqual((spaeter["soll_tage"], spaeter["soll_min"], gleich["soll_tage"], gleich["soll_min"]), (0, 0, 1, 480))

    def test_urlaub_in_elternzeit_ohne_stunden_zaehlt_nicht(self):
        """Ein Urlaubstag (Dienstag 12.03.2030) in einem Elternzeit-Abschnitt mit 0 Std. zählt nicht als Urlaub (summe: Zählregel Werktag mit
        Abschnitt ohne Stunden); ohne den Abschnitt zählt er einmal."""
        t = [regeln.Tag(TAG, art="urlaub")]
        eltern = regeln.Abschnitt(date(2030, 3, 1), date(2030, 3, 31), 0.0, "elternzeit", "")
        self.assertEqual(regeln.summe(t, frozenset(), [eltern], TAG, TAG, stichtag=TAG)["urlaub"], 0)
        self.assertEqual(regeln.summe(t, frozenset(), [], TAG, TAG, stichtag=TAG)["urlaub"], 1)


class Dienstbefreiung(Basis):
    """Beginn der Erfassung bei der stundenweisen Dienstbefreiung (regeln.befreit_min)."""

    def test_am_tag_des_beginns_zaehlt_sie_schon(self):
        """Beginnt die Erfassung („ab“) am Dienstag 12.03.2030 selbst, zählen 60 Minuten Dienstbefreiung dieses Tages (60); beginnt sie einen Tag
        später, nicht mehr (0)."""
        t = regeln.Tag(TAG, befreit=60)
        self.assertEqual(regeln.befreit_min(TAG, t, frozenset(), [], TAG), 60)
        self.assertEqual(regeln.befreit_min(TAG, t, frozenset(), [], date(2030, 3, 13)), 0)


class Ampel(Basis):
    """Grenze zwischen Grün und Gelb der Quote-Ampel (regeln.quote_ampel)."""

    def test_eine_minute_buero_noetig_ist_gelb(self):
        """Bisher 0 HO und 0 Ist, geplant 5 Minuten, Grenze 80 %: erlaubt sind 5 · 80 // 100 = 4 HO-Minuten, also muss genau 1 Büro-Minute kommen
        (buero_noetig 1): gelb, nicht grün."""
        self.assertEqual(regeln.buero_noetig(0, 0, 5, 80), 1)
        self.assertEqual(regeln.quote_ampel(0, 0, 5, 80), regeln.AMPEL_GELB)


class Tagesrechnung(Basis):
    """Tagesrechnung auf der Achse der Zeitumstellung (regeln.tag_rechnen)."""

    def test_ende_ohne_regelzeit_liegt_auf_der_achse(self):
        """Ohne Regelarbeitszeit gilt der ganze Tag bis 48:00 auf der Achse: Am Tag der Herbst-Umstellung (hier nachgebildet: ab 02:00 eine Stunde
        mehr, 48:00 liegt auf Minute 2940) zählt ein Eintrag 23:00 bis 49:00 (1380 bis 2940) mit Freigabe 1560 Minuten brutto, nach der Pflichtpause
        von 30 Minuten 1530 (nicht 1470 wie bei einem Ende bei 2880)."""
        konfig.setzen({"regelzeit_an": False})

        def achse(m):
            """Wanduhr-Minute auf die Achse: ab 02:00 eine Stunde mehr."""
            return m + 60 if m >= 120 else m

        netto, kapp = regeln.tag_rechnen([["ho", 1380, 2940, 0, 0]], TAG, 1, achse)
        self.assertEqual((netto[0][4], kapp), (1530, {"vor": 0, "nach": 0, "ueber": 0}))


class Eingaben(Basis):
    """Eingabeprüfungen der ganzen Tage und der stundenweisen Dienstbefreiung."""

    def test_kuerzen_an_einem_freien_tag_wird_geprueft(self):
        """Samstag 16.03.2030 (kein Soll-Tag), gespeichert 60 Minuten Dienstbefreiung: dieselben 60 bleiben erlaubt, aber auch das Kürzen auf 30
        geht dort nicht (nur an Soll-Tagen ist Kürzen immer erlaubt)."""
        samstag = date(2030, 3, 16)
        self.assertIsNone(regeln.befreit_pruefen(samstag, 60, 0, "", frozenset(), [], 60))
        with self.assertRaises(konfig.Meldung):
            regeln.befreit_pruefen(samstag, 30, 0, "", frozenset(), [], 60)

    def test_ganze_tage_ohne_minuten_in_der_sicherung(self):
        """Sonderurlaub, Kind krank und Dienstbefreiung (ganze Tage) tragen aus Synchronisieren und Sicherung nie Minuten (60 HO oder 60 Büro),
        eine Arbeitsart mit 60 Minuten ist gültig."""
        for art in regeln.GANZE_TAGE:
            self.assertEqual((regeln.tageszeit_gueltig(60, 0, art), regeln.tageszeit_gueltig(0, 60, art), regeln.tageszeit_gueltig(0, 0, art)),
                             (False, False, True), art)
        self.assertTrue(regeln.tageszeit_gueltig(60, 0, ""))

    def test_sperre_in_elternzeit_gilt_fuer_alle_werktag_arten(self):
        """Dienstag 12.03.2030 in einem Elternzeit-Abschnitt mit 0 Std.: Urlaub, angesparter Urlaub, Gleittag und Familientag werden alle abgelehnt
        (dort wird kein Urlaub gebraucht), Krank dagegen nicht."""
        eltern = regeln.Abschnitt(date(2030, 3, 1), date(2030, 3, 31), 0.0, "elternzeit", "")
        for art in regeln.WERKTAG_ARTEN:
            with self.assertRaises(konfig.Meldung, msg=art):
                regeln.ganzen_tag_pruefen(TAG, art, 0, frozenset(), [eltern], {})
        regeln.ganzen_tag_pruefen(TAG, "krank", 0, frozenset(), [eltern], {})


class Fasching(Basis):
    """Faschingsdienstag (09.02.2027) und seine Sollzeit."""

    def test_ohne_begrenzung_voller_tag(self):
        """Ab Werk (4,0 Std.) gilt am Faschingsdienstag 09.02.2027 höchstens 240 Minuten, mit 6,0 Std. 360; ist die Begrenzung leer (None),
        ist es kein besonderer Tag und das Tagessoll bleibt 480. Der Tag davor (08.02.) hat immer 480."""
        fasching = date(2027, 2, 9)
        self.assertEqual([regeln.tagessoll_min(date(2027, 2, 8), []), regeln.tagessoll_min(fasching, [])], [480, 240])
        konfig.setzen({"fasching_std": 6.0})
        self.assertEqual(regeln.tagessoll_min(fasching, []), 360)
        konfig.setzen({"fasching_std": None})
        self.assertEqual((regeln.ist_faschingsdienstag(fasching), regeln.tagessoll_min(fasching, [])), (False, 480))


class RestZeit(Basis):
    """Rechnung der Restzeit hinter der Prognose (bericht.RestWoche, _rest_wochen, _ueblich, _tempo, hochrechnung)."""

    def test_mehr_buero_tage_als_ziel_ergibt_keine_negativen(self):
        """Eine Woche mit 5 Soll-Tagen und 2 Rest-Tagen (8:00), schon 3 Büro-Tage eingetragen, Ziel bei 1 Tag je Woche: 5 · (1/5) = 1 Büro-Tag;
        1 − 3 = −2 zählt als 0 Tage, 0 Minuten (nicht negativ)."""
        w = bericht.RestWoche([480, 480], [5, 5], [5] * 5, 3)
        self.assertEqual((w.dst_tage(1), w.dst_min(1)), (0.0, 0.0))

    def test_tag_mit_buero_zeit_ist_kein_rest_tag(self):
        """Mo 04.03.2030 bis Fr 08.03., heute Montag: Ein Tag mit 8:00 nur Büro (Dienstag) ist kein Rest-Tag, die vier anderen sind es
        (Faschingsdienstag 05.03.2030 ohne Kürzung gedacht: es zählt nur die Zahl der Rest-Tage)."""
        wochen = bericht._rest_wochen([regeln.Tag(date(2030, 3, 5), dst=480)], frozenset(), [], date(2030, 3, 4), date(2030, 3, 8), date(2030, 3, 4))
        self.assertEqual([len(w.rest) for w in wochen], [4])

    def test_ueblich_bei_gleichstand_der_groessere(self):
        """Je zweimal 4 und 5 Arbeitstage je Woche: die übliche Zahl ist bei Gleichstand die größere, 5."""
        self.assertEqual(bericht._ueblich([4, 5, 4, 5]), 5)

    def test_tempo_nur_mit_buero_tagen_bleibt_im_zeitraum(self):
        """Zwei Büro-Tage und kein HO-Tag im Zeitraum: Tempo (2, 2) kommt aus dem Zeitraum selbst, nicht aus dem Jahr (dort ohne Einträge 0, 0)."""
        s = {"ho_tage": 0, "dst_tage": 2}
        self.assertEqual(bericht._tempo(s, [], frozenset(), [], date(2030, 3, 1), date(2030, 3, 12), None), (2, 2))

    def test_buero_nie_ueber_der_geplanten_zeit(self):
        """Letzter Tag des Monats Fr 29.03.2030 (heute) mit 4:00 Dienstbefreiung: geplant 8:00 − 4:00 = 4:00. Mit 5 Büro-Tagen je Woche wären es
        rechnerisch 8:00 Büro (ein Rest-Tag zu 8:00), es zählen höchstens die geplanten 4:00."""
        t = [regeln.Tag(date(2030, 3, 29), befreit=240)]
        p = bericht.hochrechnung(t, frozenset(), [], date(2030, 3, 1), date(2030, 3, 31), rate_hand=5, heute=date(2030, 3, 29))
        self.assertEqual((p["geplant"], p["buero"]), ("04:00", "04:00"))

    def test_noetig_nutzt_die_grenze_des_profils(self):
        """März 2030 ganz geplant (21 Soll-Tage zu 8:00 = 168:00, Faschingsdienstag ohne Kürzung), Grenze 60 %: erlaubt sind 100:48 HO, also
        67:12 Büro nötig (nicht 33:36 wie bei 80 %)."""
        konfig.setzen({"fasching_std": None, "ho_grenze": 60})
        p = bericht.hochrechnung([], frozenset(), [], date(2030, 3, 1), date(2030, 3, 31), heute=date(2030, 3, 1))
        self.assertEqual((p["geplant"], p["noetig"]), ("168:00", "67:12"))


if __name__ == "__main__":
    unittest.main()
