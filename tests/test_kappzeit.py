# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Pause und Kappzeit (Auftrag 25.11.2026, Zählregel in CLAUDE.md): eine Tagesrechnung für alle Wege (regeln.tag_rechnen).
Reihenfolge: Zeit außerhalb der Regelarbeitszeit verfällt (Kappzeit), dann die Pflichtpause (Lücken und Pausen von Hand zählen an,
der Rest geht vom letzten Eintrag rückwärts ab), dann Kappzeit über der Tagesgrenze ohne Genehmigung (vom letzten Eintrag rückwärts).
Jedes Beispiel der Vorgabe steht hier wörtlich; Tage vor regeln.KAPPZEIT_AB rechnen wie bisher."""
import itertools
import json
import os
import sys
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import konfig, stempel
from kern import regeln
from kern.zeit import parse_hhmm
from tests.vorlage import frisch

TAG = date(2030, 3, 5)                                  # nach regeln.KAPPZEIT_AB, ein Dienstag
OHNE = regeln.OHNE_UHRZEIT


def e(art, kommen, gehen, hand=0):
    """Ein Roh-Eintrag [Ort, Kommen, Gehen, Pause von Hand, 0] aus Uhrzeiten hh:mm."""
    return [art, parse_hhmm(kommen), parse_hhmm(gehen, 47), hand, 0]


def rechnen(*eintraege, d=TAG, freigabe=False):
    """(Minuten je Eintrag, Kappzeit {vor, nach, ueber}) der Tagesrechnung."""
    liste, kapp = regeln.tag_rechnen([list(x) for x in eintraege], d, freigabe)
    return [x[4] for x in liste], kapp


def ist(*eintraege, **kw):
    """Ist des Tages (Summe der Minuten) nach der Tagesrechnung."""
    return sum(rechnen(*eintraege, **kw)[0])


class MitRegeln(unittest.TestCase):
    """Jeder Test mit den Voreinstellungen (06:00–20:00, Tagesgrenze 10:00, über 6:00 30 Minuten)."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen für diesen Test."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()

    def tearDown(self):
        """Schließt den eigenen Stand der Voreinstellungen wieder."""
        self._stand.__exit__(None, None, None)


class Reihe1(MitRegeln):
    """Pausenregel Reihe 1: Kommen 06:00, letztes Gehen 14:30 (Gesamt 8:30)."""

    def test_a_ohne_pause(self):
        self.assertEqual(rechnen(e("dst", "06:00", "14:30")), ([480], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_b_pause_von_hand_0_schaltet_die_regel_aus(self):
        # Entscheidung des Entwicklers 02.12.2026 (vorher 480): ausdrücklich 0 = keine Pflichtpause für diesen Eintrag; leer (0 gespeichert) = Regel
        self.assertEqual(ist(e("dst", "06:00", "14:30", regeln.PAUSE_AUS)), 510)
        self.assertEqual(ist(e("dst", "06:00", "14:30", 0)), 480)

    def test_c_pause_von_hand_15_rest_15(self):
        self.assertEqual(ist(e("dst", "06:00", "14:30", 15)), 480)

    def test_d_pause_von_hand_45(self):
        self.assertEqual(ist(e("dst", "06:00", "14:30", 45)), 465)

    def test_e_luecke_10_rest_20_vom_zweiten(self):
        self.assertEqual(rechnen(e("dst", "06:00", "10:00"), e("dst", "10:10", "14:30"))[0], [240, 240])

    def test_f_luecke_30(self):
        self.assertEqual(rechnen(e("dst", "06:00", "10:00"), e("dst", "10:30", "14:30"))[0], [240, 240])

    def test_g_luecke_45(self):
        self.assertEqual(rechnen(e("dst", "06:00", "10:00"), e("dst", "10:45", "14:30"))[0], [240, 225])

    def test_h_luecke_10_und_pause_von_hand_10(self):
        self.assertEqual(rechnen(e("dst", "06:00", "10:00"), e("dst", "10:10", "14:30", 10))[0], [240, 240])

    def test_i_ho_dann_buero(self):
        self.assertEqual(rechnen(e("ho", "06:00", "10:00"), e("dst", "10:10", "14:30"))[0], [240, 240])

    def test_j_rest_wandert_rueckwaerts(self):
        self.assertEqual(rechnen(e("dst", "06:00", "14:20"), e("ho", "14:20", "14:30"))[0], [480, 0])


class Reihe2(MitRegeln):
    """Schwelle: Büro ab 06:00 ohne Pause, ab Werk eine Stufe (über 6:00 30 Minuten, anteilig)."""

    def test_schwelle(self):
        for gehen, erwartet in (("12:00", 360), ("12:20", 360), ("12:30", 360), ("13:00", 390), ("16:00", 570)):
            with self.subTest(gehen=gehen):
                self.assertEqual(ist(e("dst", "06:00", gehen)), erwartet)


class KnopfPause(MitRegeln):
    """Wandert mit: 06:00 Kommen, 10:00 Pause, 10:10 Weiter; jedes Gehen rechnet den ganzen Tag neu."""

    def test_live_und_gehen(self):
        vorher = e("dst", "06:00", "10:00")
        self.assertEqual(ist(vorher, e("dst", "10:10", "12:00")), 350)
        self.assertEqual(ist(vorher, e("dst", "10:10", "13:00")), 390)
        self.assertEqual(rechnen(vorher, e("dst", "10:10", "14:30"))[0], [240, 240])

    def test_frueherer_abzug_wird_nicht_festgeschrieben(self):
        """06:00–12:30 bekommt 30 Abzug; nach 12:40–14:30 wandert der Rest zum letzten Eintrag (nie doppelt)."""
        erst, _ = regeln.tag_rechnen([e("dst", "06:00", "12:30")], TAG, False)
        self.assertEqual(erst[0][3:], [0, 360])          # gespeichert bleibt nur die Pause von Hand
        self.assertEqual(rechnen(erst[0], e("dst", "12:40", "14:30"))[0], [390, 90])


class Zehn(MitRegeln):
    """Tagesgrenze netto 10:00: Gehen 16:30 ergibt 10:00 ohne Kappzeit, 16:31 kappt 1 Minute; mit Genehmigung zählt alles."""

    def test_grenze(self):
        self.assertEqual(rechnen(e("dst", "06:00", "16:30")), ([600], {"vor": 0, "nach": 0, "ueber": 0}))
        self.assertEqual(rechnen(e("dst", "06:00", "16:31")), ([600], {"vor": 0, "nach": 0, "ueber": 1}))
        self.assertEqual(rechnen(e("dst", "06:00", "16:31"), freigabe=True), ([601], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_mit_luecke(self):
        self.assertEqual(rechnen(e("dst", "06:00", "10:00"), e("dst", "10:30", "17:00")), ([240, 360], {"vor": 0, "nach": 0, "ueber": 30}))


class Kappzeit(MitRegeln):
    """K1 bis K7 der Vorgabe."""

    def test_k1_vor_6(self):
        self.assertEqual(rechnen(e("dst", "05:00", "13:00")), ([390], {"vor": 60, "nach": 0, "ueber": 0}))

    def test_k2(self):
        self.assertEqual(rechnen(e("dst", "06:00", "16:30")), ([600], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_k3(self):
        self.assertEqual(rechnen(e("dst", "06:00", "17:00")), ([600], {"vor": 0, "nach": 0, "ueber": 30}))

    def test_k4_mit_genehmigung(self):
        self.assertEqual(rechnen(e("dst", "06:00", "17:00"), freigabe=True), ([630], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_k5_nach_20_auch_mit_genehmigung(self):
        self.assertEqual(rechnen(e("dst", "06:00", "21:00", 30), freigabe=True), ([810], {"vor": 0, "nach": 60, "ueber": 0}))

    def test_k6_ohne_genehmigung(self):
        self.assertEqual(rechnen(e("dst", "06:00", "21:00", 30)), ([600], {"vor": 0, "nach": 60, "ueber": 210}))

    def test_k7_ho_dann_buero(self):
        self.assertEqual(rechnen(e("ho", "06:00", "10:00"), e("dst", "10:30", "17:30")), ([240, 360], {"vor": 0, "nach": 0, "ueber": 60}))


class Grenzfaelle(MitRegeln):
    """Prüft Grenzfälle der Kappzeit: 20 Uhr, ganz außerhalb, über Mitternacht, Jahreswechsel, Schaltjahr, Pausen von Hand, eigene Werte und
    Stichtag."""
    def tearDown(self):
        """Setzt die Voreinstellungen zurück und schließt den eigenen Stand."""
        konfig.zuruecksetzen()
        super().tearDown()

    def test_20_uhr_einschliesslich(self):
        self.assertEqual(rechnen(e("dst", "12:00", "20:00")), ([450], {"vor": 0, "nach": 0, "ueber": 0}))
        self.assertEqual(rechnen(e("dst", "12:00", "20:01")), ([450], {"vor": 0, "nach": 1, "ueber": 0}))   # Gesamt innen 8:00, Pause 30

    def test_ganz_ausserhalb_0_minuten(self):
        self.assertEqual(rechnen(e("dst", "04:00", "05:00")), ([0], {"vor": 60, "nach": 0, "ueber": 0}))

    def test_ganz_gekappt_bleibt_erhalten(self):
        """Ein Eintrag ganz außerhalb der Regelarbeitszeit verliert nicht Kommen, Gehen und seine Kappzeit (Stempeluhr und Formular)."""
        from routen.routen_zeiten import tag_speichern
        db = frisch()
        stempel.start(db, "dst", datetime(2030, 3, 5, 21, 0))
        stempel.stop(db, datetime(2030, 3, 5, 23, 0))
        tag_speichern(db, {"datum": "2030-03-06", "kommen": "04:00", "gehen": "05:30", "ort": "ho"})
        for d, kapp in ((TAG, {"vor": 0, "nach": 120, "ueber": 0}), (date(2030, 3, 6), {"vor": 90, "nach": 0, "ueber": 0})):
            with self.subTest(d=d):
                t = stempel._tag_von(db, d)
                self.assertIsNotNone(t)
                self.assertEqual((t.ho + t.dst, t.kommen >= 0), (0, True))
                self.assertEqual(stempel.kappzeit(db, t), kapp)

    def test_ueber_mitternacht(self):
        konfig.setzen({konfig.MITTERNACHT_REGEL: True})
        self.assertEqual(rechnen(e("dst", "18:00", "26:00")), ([120], {"vor": 0, "nach": 360, "ueber": 0}))
        konfig.setzen({"regelzeit_an": False})
        self.assertEqual(rechnen(e("dst", "18:00", "26:00")), ([450], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_jahreswechsel_und_schaltjahr(self):
        for d in (date(2030, 12, 31), date(2031, 1, 1), date(2032, 2, 29)):
            with self.subTest(d=d):
                self.assertEqual(rechnen(e("dst", "05:00", "17:30"), d=d), ([600], {"vor": 60, "nach": 0, "ueber": 60}))

    def test_tag_von_hand_ohne_erfundene_kappzeit(self):
        """Ein Tag mit Uhrzeiten, dessen Minuten nicht aus der Tagesrechnung kommen (Import, Synchronisierung, alte Fassung), zeigt keine Kappzeit."""
        db = frisch()
        db.tag_setzen(TAG, 0, 240, "", "", kommen=parse_hhmm("22:00"), gehen=parse_hhmm("26:00", 47), pause=0)
        self.assertEqual(stempel.kappzeit(db, stempel._tag_von(db, TAG)), {"vor": 0, "nach": 0, "ueber": 0})

    def test_pause_von_hand_ganz_vor_beginn_zaehlt_nicht_an(self):
        """Regressionstest: Die Pause von Hand eines Eintrags ganz vor 06:00 verfällt mit ihm (K1); 06:00–14:30 braucht trotzdem 30 Minuten."""
        self.assertEqual(rechnen(e("dst", "04:00", "05:30", 30), e("dst", "06:00", "14:30")), ([0, 480], {"vor": 90, "nach": 0, "ueber": 0}))

    def test_pause_von_hand_innerhalb_zaehlt_an(self):
        """05:00–07:00 mit Pause 30 hat 60 Minuten innerhalb der Regelarbeitszeit; die Pause von Hand zählt dort ganz an."""
        self.assertEqual(rechnen(e("dst", "05:00", "07:00", 30), e("dst", "07:00", "14:30")), ([30, 450], {"vor": 60, "nach": 0, "ueber": 0}))

    def test_ueberlappung_ist_keine_luecke(self):
        """Zwei Einträge übereinander (Stempeluhr über einen gebuchten Eintrag hinweg) ziehen nichts ab, was keine Pflichtpause ist;
        die gemeinsame Zeit zählt nur einmal (K4, vorher [135, 119] doppelt)."""
        self.assertEqual(rechnen(e("dst", "08:00", "10:15"), e("ho", "08:00", "09:59")), ([135, 0], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_nur_ho(self):
        self.assertEqual(rechnen(e("ho", "05:00", "17:00")), ([600], {"vor": 60, "nach": 0, "ueber": 30}))

    def test_einstellungen_aus(self):
        konfig.setzen({"regelzeit_an": False, "tagesgrenze_an": False})
        self.assertEqual(rechnen(e("dst", "05:00", "21:00")), ([930], {"vor": 0, "nach": 0, "ueber": 0}))
        konfig.setzen({"pausen": []})
        self.assertEqual(ist(e("dst", "05:00", "21:00")), 960)

    def test_eigene_werte(self):
        konfig.setzen({"regelzeit": ["07:00", "19:00"], "tagesgrenze_min": 480})
        self.assertEqual(rechnen(e("dst", "06:00", "20:00")), ([480], {"vor": 60, "nach": 60, "ueber": 210}))

    def test_gilt_ab(self):
        konfig.aendern({"regelzeit": ["08:00", "18:00"]}, "ab_datum", "2030-03-06")
        self.assertEqual(rechnen(e("dst", "07:00", "15:00"))[1]["vor"], 0)
        self.assertEqual(rechnen(e("dst", "07:00", "15:00"), d=date(2030, 3, 6))[1]["vor"], 60)

    def test_vor_dem_stichtag_wie_bisher(self):
        """K4c: Tage vor regeln.KAPPZEIT_AB ohne Kappzeit (die Grenze von 10 Stunden prüft der Weg wie bisher)."""
        alt = date(2025, 3, 10)
        self.assertLess(alt, regeln.KAPPZEIT_AB)
        self.assertEqual(rechnen(e("dst", "05:00", "21:00"), d=alt), ([930], {"vor": 0, "nach": 0, "ueber": 0}))
        self.assertEqual(rechnen(e("dst", "22:00", "25:00"), d=alt), ([180], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_stunden_ohne_uhrzeit_netto(self):
        """Ohne Uhrzeit: kein Abzug, zählt nicht in die Schwelle, aber in die Tagesgrenze; gekappt wird zuerst der Eintrag mit Uhrzeit."""
        self.assertEqual(rechnen(["ho", OHNE, OHNE, 0, 300], e("dst", "06:00", "12:20")), ([300, 300], {"vor": 0, "nach": 0, "ueber": 60}))
        self.assertEqual(rechnen(["ho", OHNE, OHNE, 0, 300])[0], [300])


class Wege(MitRegeln):
    """Stempeluhr, Blatt und Formular buchen nach derselben Tagesrechnung; die Kappzeit ist aus dem Tag ableitbar (stempel.kappzeit)."""

    def setUp(self):
        """Legt eine frische Datenbank an."""
        super().setUp()
        self.db = frisch()

    def tag(self):
        """Liefert den gespeicherten Testtag."""
        return next(t for t in self.db.tage(TAG.year) if t.datum == TAG)

    def stempeln(self, art, kommen, gehen, **kw):
        """Stempelt am 05.03.2030 von kommen bis gehen (mit Sekunden, die wegfallen) und liefert das Ergebnis von stop."""
        k, g = parse_hhmm(kommen), parse_hhmm(gehen)
        stempel.start(self.db, art, datetime(2030, 3, 5, k // 60, k % 60, 40))
        return stempel.stop(self.db, datetime(2030, 3, 5, g // 60, g % 60, 20), **kw)

    def test_pause_und_weiter_wie_e(self):
        self.stempeln("dst", "06:00", "10:00")
        self.stempeln("dst", "10:10", "14:30")
        t = self.tag()
        self.assertEqual((t.dst, t.kommen, t.gehen, t.pause), (480, 360, 870, 30))
        self.assertEqual(stempel.eintraege(self.db, t), [["dst", 360, 600, 0, 240], ["dst", 610, 870, 0, 240]])

    def test_wandert_mit(self):
        self.stempeln("dst", "06:00", "12:30")
        self.assertEqual(self.tag().dst, 360)
        self.stempeln("dst", "12:40", "14:30")
        self.assertEqual(self.tag().dst, 480)

    def test_stempel_kappt_statt_fehler(self):
        r = self.stempeln("dst", "06:00", "17:00")
        self.assertEqual((self.tag().dst, r["gebucht_min"]), (600, 600))
        self.assertEqual(stempel.kappzeit(self.db, self.tag()), {"vor": 0, "nach": 0, "ueber": 30})

    def test_stempel_vor_dem_stichtag_fehler_wie_bisher(self):
        stempel.start(self.db, "dst", datetime(2025, 3, 4, 6, 0))
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, datetime(2025, 3, 4, 17, 0))

    def test_blatt_und_genehmigung_danach(self):
        from routen.routen_zeiten import tag_speichern
        tag_speichern(self.db, {"datum": TAG.isoformat(), "eintraege": [{"art": "dst", "kommen": "06:00", "gehen": "17:00", "pause": ""}]})
        self.assertEqual((self.tag().dst, self.tag().pause), (600, 30))
        tag_speichern(self.db, {"datum": TAG.isoformat(), "freigabe": 1, "eintraege": [{"art": "dst", "kommen": "06:00", "gehen": "17:00", "pause": ""}]})
        self.assertEqual(self.tag().dst, 630)
        self.assertEqual(stempel.kappzeit(self.db, self.tag()), {"vor": 0, "nach": 0, "ueber": 0})

    def test_blatt_k7_und_j(self):
        from routen.routen_zeiten import tag_speichern
        tag_speichern(self.db, {"datum": TAG.isoformat(), "eintraege": [{"art": "ho", "kommen": "06:00", "gehen": "10:00"},
                                                                        {"art": "dst", "kommen": "10:30", "gehen": "17:30"}]})
        self.assertEqual((self.tag().ho, self.tag().dst, self.tag().pause), (240, 360, 30))
        self.assertEqual(stempel.kappzeit(self.db, self.tag()), {"vor": 0, "nach": 0, "ueber": 60})
        tag_speichern(self.db, {"datum": TAG.isoformat(), "eintraege": [{"art": "dst", "kommen": "06:00", "gehen": "14:20"},
                                                                        {"art": "ho", "kommen": "14:20", "gehen": "14:30"}]})
        self.assertEqual((self.tag().ho, self.tag().dst), (0, 480))

    def test_formular_kommen_gehen_und_beides(self):
        from routen.routen_zeiten import tag_speichern
        tag_speichern(self.db, {"datum": TAG.isoformat(), "kommen": "05:00", "gehen": "13:00", "ort": "dst"})
        self.assertEqual((self.tag().dst, self.tag().pause), (390, 30))
        self.assertEqual(stempel.kappzeit(self.db, self.tag()), {"vor": 60, "nach": 0, "ueber": 0})
        tag_speichern(self.db, {"datum": TAG.isoformat(), "kommen": "05:00", "gehen": "13:00", "ort": "beides", "ho": "02:00"})
        self.assertEqual((self.tag().ho, self.tag().dst), (120, 270))
        self.assertEqual(stempel.kappzeit(self.db, self.tag()), {"vor": 60, "nach": 0, "ueber": 0})

    def test_ganzer_tag_pause_bleibt_echte_pause(self):
        from routen.routen_zeiten import tag_speichern
        konfig.setzen({"regelzeit_an": False})
        tag_speichern(self.db, {"datum": TAG.isoformat(), "kommen": "00:00", "gehen": "23:59", "ort": "dst"})
        t = self.tag()
        self.assertEqual((t.kommen, t.gehen, t.pause, t.dst), (0, 1439, 30, 600))
        self.assertEqual(stempel.kappzeit(self.db, t), {"vor": 0, "nach": 0, "ueber": 809})

    def test_kappzeit_ohne_tag_und_alter_tag(self):
        self.assertEqual(stempel.kappzeit(self.db, None), {"vor": 0, "nach": 0, "ueber": 0})
        self.db.tag_setzen(date(2025, 3, 4), 0, 600, "", "", kommen=300, gehen=930, pause=30, freigabe=1)
        alt = next(t for t in self.db.tage(2025) if t.datum == date(2025, 3, 4))
        self.assertEqual(stempel.kappzeit(self.db, alt), {"vor": 0, "nach": 0, "ueber": 0})


class Einstellungen(unittest.TestCase):
    """Regelarbeitszeit und Tagesgrenze: geprüft wie die anderen Regeln, versioniert über konfig.fuer."""

    def test_voreinstellung(self):
        with konfig.eigener_stand():
            w = konfig.fuer(TAG)
            self.assertEqual((w["regelzeit_an"], w["regelzeit"], w["tagesgrenze_an"], w["tagesgrenze_min"], w["pausen"]),
                             (True, [360, 1200], True, 600, [[360, 30]]))

    def test_pruefen(self):
        self.assertEqual(konfig.pruefen({"regelzeit": ["06:30", "24:00"], "tagesgrenze_min": 540, "regelzeit_an": False, "tagesgrenze_an": True}),
                         {"regelzeit": [390, 1440], "tagesgrenze_min": 540, "regelzeit_an": False, "tagesgrenze_an": True})
        for falsch in ({"regelzeit": ["20:00", "06:00"]}, {"regelzeit": ["06:00"]}, {"regelzeit": "06:00-20:00"}, {"regelzeit": ["06:00", "24:01"]},
                       {"regelzeit": [-1, 600]}, {"regelzeit": [True, 600]}, {"tagesgrenze_min": 0}, {"tagesgrenze_min": 1441}, {"tagesgrenze_min": "x"},
                       {"regelzeit_an": "ja"}, {"tagesgrenze_an": 1}):
            with self.subTest(falsch=falsch), self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen(falsch)

    def test_gespeichert_kaputt_wird_uebersprungen(self):
        self.assertEqual(konfig.pruefen({"regelzeit": "kaputt", "tagesgrenze_an": "x", "wochenstunden": 39}, gespeichert=True), {"wochenstunden": 39.0})


if __name__ == "__main__":
    unittest.main()


class Anzeige(MitRegeln):
    """Kappzeit je Tag in GET /woche und /monat (stempel.mit_eintraegen), Monatsnachweis und Exporte: Spalte nur, wenn ein Tag Kappzeit hat."""

    def setUp(self):
        """Legt eine frische Datenbank mit einem Büro-Tag von 05:00 bis 17:30 und einer Anmerkung wie eine Formel an."""
        super().setUp()
        self.db = frisch()
        from routen.routen_zeiten import tag_speichern
        tag_speichern(self.db, {"datum": TAG.isoformat(), "kommen": "05:00", "gehen": "17:30", "ort": "dst", "notiz": "=SUMME(A1)"})

    def test_tageszeile(self):
        from kern import bericht
        z = next(x for x in stempel.mit_eintraegen(self.db, bericht.monat(self.db, 2030, 3), "hhmm")["tage"] if x["datum"] == TAG.isoformat())
        self.assertEqual((z["kappzeit"], z["kappzeit_min"], z["kappzeit_grund"], z["dst"]), ("02:00", 120, "vor 06:00 · über 10:00 Std.", "10:00"))
        ohne = next(x for x in stempel.mit_eintraegen(self.db, bericht.monat(self.db, 2030, 3), "hhmm")["tage"] if x["datum"] == "2030-03-06")
        self.assertNotIn("kappzeit", ohne)

    def test_csv_und_dokumente(self):
        from ausgabe import dokument, export
        from kern import bericht
        zeilen = export.monat_zeilen(stempel.mit_eintraegen(self.db, bericht.monat(self.db, 2030, 3), "hhmm"))
        csv = export.tage_csv_monat(zeilen).decode("utf-8-sig").splitlines()
        self.assertTrue(csv[0].endswith(";aufgefuellt;kappzeit;hinweis"))                # feste Spalten hinten (16.12.2026)
        self.assertTrue(csv[5].endswith(";02:00;"))                                       # Zeile des 05.03.
        self.assertIn("'=SUMME(A1)", csv[5])                                         # Text gegen Formeln geschützt
        alle = export.tage_csv(export.alle_tage(self.db)).decode("utf-8-sig").splitlines()
        self.assertIn("pause;kappzeit;notiz", alle[0])
        tabelle = dokument.monat_dokument(self.db, 2030, 3)[-1]
        self.assertEqual(tabelle[1][5], dokument.KAPPZEIT)
        nachweis = dokument.nachweis_dokument(dokument.nachweis_daten(self.db, 2030, 3), mit_zeiten=True)
        self.assertIn(dokument.KAPPZEIT, nachweis[3][1])
        self.assertNotIn(dokument.KAPPZEIT, dokument.nachweis_dokument(dokument.nachweis_daten(self.db, 2030, 3))[3][1])

    def test_ohne_kappzeit_keine_spalte(self):
        from ausgabe import dokument, export
        from kern import bericht
        db = frisch()
        db.tag_setzen(TAG, 0, 480, "", "")
        csv = export.tage_csv_monat(export.monat_zeilen(stempel.mit_eintraegen(db, bericht.monat(db, 2030, 3), "hhmm"))).decode("utf-8-sig").splitlines()
        self.assertEqual({z.split(";")[-2] for z in csv[1:]}, {""})                   # Spalte fest da, aber leer (16.12.2026)
        self.assertNotIn(dokument.KAPPZEIT, dokument.monat_dokument(db, 2030, 3)[-1][1])


class Demo(unittest.TestCase):
    """Die Demo folgt der Tagesgrenze des Profils (CLAUDE.md, Demo): Tage darüber tragen die Freigabe, sonst wären sie so nicht speicherbar."""

    def test_eigene_tagesgrenze(self):
        from daten import demo
        with konfig.eigener_stand():
            konfig.setzen({"tagesgrenze_min": 420, "wochenstunden": 40})
            for samen in range(5):
                db = frisch()
                demo.befuellen(db, date(2030, 6, 28), samen)
                tage = [t for t in db.tage(2030) if t.datum >= regeln.KAPPZEIT_AB]
                self.assertTrue(any(t.ho + t.dst > 420 for t in tage))
                self.assertFalse([t.datum for t in tage if t.ho + t.dst > 420 and not t.freigabe], samen)


class EinRechenkern(unittest.TestCase):
    """Die Vorschau der Oberfläche (tagRechnen in darstellung.js) gilt ab demselben Tag wie der Kern; ein Unterschied rechnete Formular und Gehen verschieden."""

    def test_kappzeit_ab_gleich(self):
        import re
        with open(os.path.join(os.path.dirname(__file__), "..", "app", "web", "darstellung.js"), encoding="utf-8") as f:
            js = re.search(r'const KAPPZEIT_AB = "([\d-]+)"', f.read())
        self.assertEqual(js and js.group(1), regeln.KAPPZEIT_AB.isoformat())

    def test_werkswerte_einmal_und_gleich(self):
        """Regelarbeitszeit und Tagesgrenze ab Werk stehen in der Oberfläche einmal als Konstante (gleich konfig) und nirgends als Zahl."""
        import re
        web = os.path.join(os.path.dirname(__file__), "..", "app", "web")
        with open(os.path.join(web, "darstellung.js"), encoding="utf-8") as f:
            js = f.read()
        rz = re.search(r"const REGELZEIT_VORGABE = \[(\d+), (\d+)\];", js)
        tg = re.search(r"const TAGESGRENZE_VORGABE = (\d+);", js)
        self.assertEqual(rz and [int(rz.group(1)), int(rz.group(2))], konfig.REGELZEIT_VORGABE)
        self.assertEqual(tg and int(tg.group(1)), konfig.TAGESGRENZE_VORGABE)
        for name in ("darstellung.js", os.path.join("seiten", "einstellungen_arbeitszeit.js")):
            with open(os.path.join(web, name), encoding="utf-8") as f:
                quelltext = re.sub(r"const (REGELZEIT|TAGESGRENZE)_VORGABE = .*", "", f.read())
            for zahl in (r"\[360, 1200\]", r"\|\|\s*600\b"):
                self.assertNotRegex(quelltext, zahl, name)


class MitternachtUndRegelarbeitszeit(unittest.TestCase):
    """Einstellungen › Arbeitszeit (Entscheidung des Entwicklers vom 26.11.2026): Mit „über Mitternacht“ und eingeschalteter Regelarbeitszeit zeigt ein
    kurzer Hinweis, dass ab dem Ende der Regelarbeitszeit gekappt wird; das Verhalten bleibt. Er folgt den Schaltern sofort, nicht erst nach dem Speichern."""

    def setUp(self):
        """Liest seiten/einstellungen_arbeitszeit.js und anlauf.js."""
        sys.path.insert(0, os.path.dirname(__file__))
        from webtext import block, lesen
        self.js, self.block = lesen("seiten/einstellungen_arbeitszeit.js"), block
        self.anlauf = lesen("anlauf.js")

    def zeigen(self, sm: bool, rz: bool) -> dict:
        """Führt mitternachtKappHinweis mit den Schaltern sm (über Mitternacht) und rz (Regelarbeitszeit) aus; Rückgabe: {hidden, text}."""
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        felder = {"#r-sm": {"checked": sm}, "#r-rz": {"checked": rz}, "#r-re": {"value": "19:30"}, "#r-sm-kapp": {"hidden": False, "textContent": ""}}
        text = next(z for z in self.js.splitlines() if z.startswith("const mitternachtKappText "))
        prog = "\n".join([f"const F = {json.dumps(felder)}; const $ = s => F[s];", text, self.block(self.js, "function mitternachtKappHinweis("),
                          'mitternachtKappHinweis(); console.log(JSON.stringify({hidden: F["#r-sm-kapp"].hidden, text: F["#r-sm-kapp"].textContent}));'])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    def test_nur_mit_beidem(self):
        self.assertFalse(self.zeigen(True, True)["hidden"])
        self.assertIn("19:30", self.zeigen(True, True)["text"])                       # das Ende aus dem Feld, nicht fest 20:00
        for sm, rz in ((True, False), (False, True), (False, False)):
            self.assertTrue(self.zeigen(sm, rz)["hidden"], (sm, rz))

    def test_folgt_den_schaltern(self):
        self.assertIn('id="r-sm-kapp"', self.js)
        self.assertEqual(self.js.count('data-wechsel="mitternachtKappHinweis"'), 3)       # „über Mitternacht“, „Regelarbeitszeit“ und ihr Ende
        self.assertIn("mitternachtKappHinweis", self.anlauf.split("const WECHSEL = {")[1].split("};")[0])
        self.assertIn("mitternachtKappHinweis();", self.block(self.js, "function regelnStandard("))   # Voreinstellung laden setzt die Schalter ohne Ereignis


class UeberlappendeEintraege(MitRegeln):
    """Funde K4 und K5 (Prüfung 08.12.2026): Überlappende Einträge (aus Synchronisierung oder alten Daten, die Eingabe lehnt sie ab) zählen ihre
    gemeinsame Zeit nur einmal, wie die Lücken (_luecken); die Pause je Eintrag reicht nie über seine Zeit innerhalb der Regelarbeitszeit."""

    def test_k4_ueberlappung_zaehlt_einmal(self):
        # 08:00–15:00 und 10:00–16:40: Vereinigung 08:00–16:40 = 520, Pflichtpause 30 vom letzten Eintrag (vorher 820 vor der Tagesgrenze)
        self.assertEqual(rechnen(e("ho", "08:00", "15:00"), e("dst", "10:00", "16:40")), ([420, 70], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_k4_eintrag_ganz_in_einem_anderen(self):
        # 09:00–10:00 liegt ganz in 08:00–16:00: zählt 0, die Pflichtpause geht vom Eintrag davor ab
        self.assertEqual(rechnen(e("ho", "08:00", "16:00"), e("dst", "09:00", "10:00")), ([450, 0], {"vor": 0, "nach": 0, "ueber": 0}))

    def test_k4_ueberlappung_ausserhalb_kappt_einmal(self):
        # 05:00–07:00 und 05:30–06:30: Kappzeit vor 06:00 = 60 (nicht 90), innerhalb 06:00–07:00 = 60
        self.assertEqual(rechnen(e("ho", "05:00", "07:00"), e("dst", "05:30", "06:30")), ([60, 0], {"vor": 60, "nach": 0, "ueber": 0}))

    def test_k4_pause_je_eintrag_bei_ueberlappung(self):
        liste = [e("ho", "08:00", "15:00"), e("dst", "10:00", "16:40")]
        self.assertEqual(regeln.pausen_je_eintrag(liste, TAG, False), [0, 30])

    def test_k5_pause_von_hand_nur_bis_zur_zeit_innerhalb(self):
        # 05:00–07:00 mit 90 Minuten Pause: 60 Kappzeit, innerhalb 60, also Pause 60 (vorher 90, zusammen 150 für 120 Minuten)
        liste = [e("ho", "05:00", "07:00", 90)]
        self.assertEqual(regeln.pausen_je_eintrag(liste, TAG, False), [60])
        self.assertEqual(rechnen(*liste), ([0], {"vor": 60, "nach": 0, "ueber": 0}))
        self.assertEqual(regeln.pausen_je_eintrag([e("ho", "05:00", "07:00", 40)], TAG, False), [40])     # kürzere Pause bleibt ganz


class UeberlappungOhneReihenfolge(MitRegeln):
    """Debug 20.12.2026 (Entscheidung des Entwicklers 20.12.2026): Überlappende Einträge rechnen unabhängig von der Reihenfolge der Liste.
    Bei gleichem Kommen deckt der längere Eintrag zuerst ab, bei gleicher Spanne der mit der größeren Pause von Hand (PAUSE_AUS zuletzt)."""

    FAELLE = {
        "gleiches_kommen_lange_pause": [e("ho", "08:00", "16:00", 200), e("dst", "08:00", "13:00", 0)],
        "gleiche_spanne_pausen": [e("ho", "08:00", "16:00", 30), e("dst", "08:00", "16:00", 0),
                                  e("ho", "08:00", "16:00", regeln.PAUSE_AUS), e("dst", "08:00", "16:00", 200)],
        "vor_der_regelzeit": [e("ho", "05:00", "09:00", 45), e("dst", "05:00", "07:00", 10), e("ho", "05:00", "12:00")],
        "nach_der_regelzeit": [e("dst", "14:00", "21:30", 20), e("ho", "14:00", "20:30", 60), e("dst", "13:00", "14:00")],
        "tagesgrenze": [e("ho", "07:00", "18:30", 15), e("dst", "07:00", "17:45", regeln.PAUSE_AUS), e("ho", "18:00", "19:00")],
        "pflichtpause_stufen": [e("dst", "08:00", "17:15", 0), e("ho", "08:00", "14:10", 5), e("dst", "08:00", "08:00", 0)],
        "ganz_ausserhalb": [e("ho", "21:00", "22:00", 10), e("dst", "21:00", "21:30", 0), e("ho", "09:00", "15:30")],
        "ueber_mitternacht": [e("ho", "19:00", "25:30", 10), e("dst", "19:00", "23:00", 0), e("ho", "12:00", "19:00", 15)],
        "laufende_uhr_gleiches_kommen": [e("ho", "09:00", "09:00", 0), e("dst", "09:00", "15:00", regeln.PAUSE_AUS)],
    }

    def ergebnis(self, liste, freigabe):
        """Alles, was von der Tagesrechnung nach außen geht, ohne die Reihenfolge der Liste: Summe je Ort, Kappzeit, Einträge mit Minuten
        und Pause als Multimenge, Aufschlüsselung (Blöcke als Multimenge)."""
        gerechnet, kapp = regeln.tag_rechnen([list(x) for x in liste], TAG, freigabe)
        pausen = regeln.pausen_je_eintrag([list(x) for x in liste], TAG, freigabe)
        info = regeln.pausen_aufschluesseln([list(x) for x in liste], TAG, freigabe)
        je_ort = {o: sum(x[4] for x in gerechnet if x[0] == o) for o in ("ho", "dst")}
        eintraege = sorted((tuple(x), p) for x, p in zip(gerechnet, pausen))
        bloecke = sorted(tuple(sorted(b.items())) for b in info.pop("bloecke"))
        return je_ort, kapp, eintraege, bloecke, info

    def test_alle_reihenfolgen_gleich(self):
        for name, liste in self.FAELLE.items():
            for freigabe in (False, True):
                erwartet = self.ergebnis(liste, freigabe)
                for p in itertools.permutations(liste):
                    with self.subTest(fall=name, freigabe=freigabe, reihenfolge=p):
                        self.assertEqual(self.ergebnis(list(p), freigabe), erwartet)

    def test_laengerer_eintrag_deckt_zuerst(self):
        # 08:00–16:00 mit 200 Pause und 08:00–13:00 ohne: der lange deckt ganz (480 − 200 = 280), der kurze liegt darin (0); vorher je nach Reihenfolge 280 oder 300
        for liste in (self.FAELLE["gleiches_kommen_lange_pause"], self.FAELLE["gleiches_kommen_lange_pause"][::-1]):
            self.assertEqual(ist(*liste), 280)

    def test_gleiche_spanne_groesste_pause_gilt(self):
        # Viermal 08:00–16:00: die Pause von Hand 200 gilt (480 − 200 = 280), die anderen liegen ganz darin
        self.assertEqual(ist(*self.FAELLE["gleiche_spanne_pausen"]), 280)


class QuoteAmpelLaufendeUhr(MitRegeln):
    """Die Quote-Ampel zählt die heute laufende Uhr je Ort so, wie „Gehen“ jetzt bucht (Tagesrechnung über alle Einträge des Tages)."""

    def test_beispiel_j(self):
        # Büro 06:00–14:20 gebucht (7:50), HO läuft seit 14:20; um 14:30 bucht „Gehen“ HO 0 und Büro 8:00 (Rest der Pflichtpause rückwärts)
        from kern import bericht
        db = frisch()
        stempel.start(db, "dst", datetime(2030, 3, 5, 6, 0))
        stempel.stop(db, datetime(2030, 3, 5, 14, 20))
        stempel.start(db, "ho", datetime(2030, 3, 5, 14, 20))
        self.assertEqual(bericht._laufend_heute(db, datetime(2030, 3, 5, 14, 30, 40), TAG), (0, 480))
        self.assertIsNone(bericht._laufend_heute(db, datetime(2030, 3, 6, 9, 0), date(2030, 3, 6)))   # Uhr seit einem früheren Tag: zählt nicht


class MonatsCsvFesteSpalten(unittest.TestCase):
    """Fund 16.12.2026 (Entscheidung der Leitung): Die Monats-CSV hat immer dieselben Spalten, damit zusammengeführte Monate nicht verrutschen.
    „kappzeit“ und „hinweis“ stehen immer hinten (leer, wenn nichts), die Grundspalten bleiben an ihrer bisherigen Stelle."""

    GRUND = ["datum", "wochentag", "feiertag", "arbeitstag", "soll", "ho", "buero", "kommen", "gehen", "pause", "art", "notiz", "attest", "aufgefuellt"]
    TAG = {"datum": "2030-03-05", "wochentag": "Di", "feiertag": "", "arbeitstag": True, "soll": "07:54", "ho": "", "dienststelle": "08:00",
           "kommen": "07:00", "gehen": "15:30", "pause": "00:30", "art": "", "notiz": "", "attest": "", "aufgefuellt": ""}

    def kopf_und_zeilen(self, *tage) -> list:
        """Zeilen der Monats-CSV als Listen von Zellen (Kopfzeile zuerst)."""
        import csv
        import io
        from ausgabe import export
        return list(csv.reader(io.StringIO(export.tage_csv_monat(list(tage)).decode("utf-8-sig")), delimiter=";"))

    def test_gleiche_kopfzeile_mit_und_ohne_kappzeit_und_hinweis(self):
        """Monat ohne alles, mit Kappzeit, mit Zeitumstellung (Hinweis) und Jahreswechsel 31.12.: immer dieselbe Kopfzeile."""
        ohne = self.kopf_und_zeilen(self.TAG)[0]
        mit_kapp = self.kopf_und_zeilen({**self.TAG, "kappzeit": "01:00"})[0]
        mit_hinweis = self.kopf_und_zeilen({**self.TAG, "datum": "2030-10-27", "hinweis": "Zeitumstellung"})[0]
        silvester = self.kopf_und_zeilen({**self.TAG, "datum": "2030-12-31", "kappzeit": "00:15", "hinweis": "Zeitumstellung"})[0]
        self.assertEqual(ohne, [*self.GRUND, "kappzeit", "hinweis"])
        self.assertEqual([mit_kapp, mit_hinweis, silvester], [ohne] * 3)

    def test_leere_zellen_ohne_kappzeit(self):
        """0 Minuten Kappzeit und kein Hinweis: die Zellen sind leer, jede Zeile hat so viele Zellen wie der Kopf."""
        kopf, zeile = self.kopf_und_zeilen({**self.TAG, "kappzeit": ""})
        self.assertEqual(zeile[-2:], ["", ""])
        self.assertEqual(len(zeile), len(kopf))

    def test_dienstbefreiung_verschiebt_kappzeit_und_hinweis_nicht(self):
        """Ein Monat mit stundenweiser Dienstbefreiung hängt ihre Spalte hinter „hinweis“ an; kappzeit und hinweis bleiben an derselben Stelle."""
        kopf = self.kopf_und_zeilen({**self.TAG, "dienstbefreiung": "02:00"})[0]
        self.assertEqual(kopf[:len(self.GRUND) + 2], [*self.GRUND, "kappzeit", "hinweis"])
        self.assertEqual(kopf[-1], "dienstbefreiung")

    def test_formelschutz_in_festen_spalten(self):
        """Auch in den festen Spalten wird ein Text gegen Formeln entschärft."""
        zeile = self.kopf_und_zeilen({**self.TAG, "hinweis": "=1+1", "notiz": "@SUMME(A1)"})[1]
        self.assertEqual(zeile[-1], "'=1+1")
        self.assertIn("'@SUMME(A1)", zeile)
