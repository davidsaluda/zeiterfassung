# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zählregeln des Rechenkerns (Pflichtenheft Phase 2, R1 bis R8). Jeder erwartete Wert ist von Hand gerechnet, die Minuten stehen im Kommentar."""
import io
import json
import os
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from unittest import mock
from datetime import date, datetime, timedelta

from kern import bericht
from ausgabe import dokument
from kern import feiertage
from daten import konfig
from kern import notiz
from kern import planung
import pruefdaten
from kern import regeln
import server
from daten import stempel
from kern import woche
from daten.db import Db
from tests.vorlage import SERVER_TAKT, frisch
from kern.regeln import Abschnitt
from kern.zeit import fmt_hhmm, fmt_prozent

AUTO_FELDER = ("auto_quote", "auto_rot", "auto_buero_tage", "rate_auto")


def _neue_db(test):
    """Leere Datenbank (frisch) mit Regeln auf Standard (Bayern, Mo–Fr, 40 h, Grenze 80 %, 30 Urlaubstage), danach wieder Standard."""
    konfig.zuruecksetzen()
    test.addCleanup(konfig.zuruecksetzen)
    return frisch()


def startwerte(ab: date, kind_krank: int):
    """Startwerte nur mit „ab“ und dem Stand Kind krank, alle anderen Felder 0."""
    return konfig.Startwerte(ab, 0, 0, 0, 0, 0, kind_krank, 0, 0)


class ArbeitstageJeWoche(unittest.TestCase):
    """n(d) für R7: Arbeitstage je Woche laut gültigem Abschnitt, ohne Abschnitt laut Regeln (Runde 0c: ohne Teilzeit je Tag, R4)."""

    def test_regeln_abschnitt_und_ohne_tage(self):
        """Ohne Abschnitt 5 (Voreinstellung Mo–Fr), Teilzeit Mo–Mi 3, Abschnitt ohne Arbeitstage 0, außerhalb des Abschnitts wieder 5."""
        teil = [Abschnitt(date(2031, 3, 10), date(2031, 3, 16), 24.0, "teilzeit", "Mo,Di,Mi")]
        leer = [Abschnitt(date(2031, 3, 10), date(2031, 3, 16), 0.0, "elternzeit", "")]
        self.assertEqual(regeln.arbeitstage_je_woche(date(2031, 3, 12), []), 5)
        self.assertEqual(regeln.arbeitstage_je_woche(date(2031, 3, 12), teil), 3)
        self.assertEqual(regeln.arbeitstage_je_woche(date(2031, 3, 17), teil), 5)
        self.assertEqual(regeln.arbeitstage_je_woche(date(2031, 3, 12), leer), 0)

    def test_arbeitstage_der_regeln(self):
        """Ohne Abschnitt zählen die Arbeitstage der Regeln (Profil Mo–Do: 4)."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen({"arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 32})
        self.assertEqual(regeln.arbeitstage_je_woche(date(2031, 3, 12), []), 4)


class PrognoseEineRechnung(unittest.TestCase):
    """R7 (Entscheidung E-0c, Runde 0c): Kacheln 0 bis 5, „Automatisch“ und „Bei diesem Tempo“ rechnen mit einer Funktion variante(r).
    Je Kalenderwoche Ziel = Σ min(1, r / n(d)) über die Soll-Tage der Woche im Zeitraum ohne Abwesenheit (auch vergangene),
    minus schon gearbeitete Büro-Tage, höchstens die Rest-Tage; Minuten mit dem mittleren Tagessoll der Rest-Tage der Woche.
    Kalender 2031: 01.01. Mi, 03.03. Mo (KW 10), Ostern 13.04. (Karfreitag 11.04., Ostermontag 14.04.), 01.05. Do."""
    HEUTE = date(2031, 3, 12)                                   # Mi; Rest im März: 12.–14., 17.–21., 24.–28., 31. = 14 Soll-Tage

    def beispiel_3(self, db=None):
        """Beispiel 3 aus R7: Mo 03.03. HO 9:00, Di 04.03. HO 1:00 und Büro 8:00 (zählt als Büro-Tag)."""
        db = db or frisch()
        db.tag_setzen(date(2031, 3, 3), 540, 0, "", "")
        db.tag_setzen(date(2031, 3, 4), 60, 480, "", "")
        return db

    def nur_ho(self):
        """Fünf Tage nur HO (03.–07.03.2031, je 8:00): rate_auto 0,0."""
        db = frisch()
        for t in range(3, 8):
            db.tag_setzen(date(2031, 3, t), 480, 0, "", "")
        return db

    def quoten(self, p):
        """Quote je Kachel 0 bis 5."""
        return {v["rate"]: v["quote"] for v in p["varianten"]}

    def auto(self, p):
        """Die neuen Felder von „Automatisch“: auto_quote (Text wie quote_ende), auto_rot, auto_buero_tage."""
        return p["auto_quote"], p["auto_rot"], p["auto_buero_tage"]

    def test_ohne_daten_ein_tag_je_woche(self):
        """Beispiel 1: März 2031 ohne Daten, heute 20.02. Automatisch ist Kachel 1, genau an der Grenze ist nicht rot."""
        p = bericht.prognose(frisch(), 2031, 3, heute=date(2031, 2, 20))
        # 21 Rest-Tage (03.–07., 10.–14., 17.–21., 24.–28., 31.); KW 10–13 je 5 × 1/5 = 1, KW 14 nur Mo 31.03. = 0,2: 4,2 Tage × 480 = 2016
        # g = 21 × 480 = 10080, HO 10080 − 2016 = 8064, Grenze 10080 × 80 // 100 = 8064, Reserve 0 → knapp
        self.assertEqual((p["rest_tage"], p["rate_auto"], p["buero"], p["buero_tage"], p["reserve_min"], p["status"]),
                         (21, 1.0, fmt_hhmm(2016), 4, 0, "knapp"))
        self.assertEqual(p["quote_ende"], fmt_prozent(8064 / 10080))
        self.assertEqual(p["auto_quote"], fmt_prozent(8064 / 10080))                  # 80,00 %
        self.assertIs(p["auto_rot"], False)                                            # 8064 > 8064 ist falsch
        self.assertEqual(self.quoten(p)[1], p["auto_quote"])

    def test_krank_im_dienst_heute_kein_rest_tag(self):
        """N1: Heute Mi 12.03.2031 „Krank im Dienst“ ohne Minuten: heute ist kein Rest-Tag. Rest 13.–14., 17.–21., 24.–28., 31. = 13.
        Gegenprobe ohne Eintrag: heute zählt mit, 14."""
        db = frisch()
        self.assertEqual(bericht.prognose(db, 2031, 3, heute=date(2031, 3, 12))["rest_tage"], 14)
        db.tag_setzen(date(2031, 3, 12), 0, 0, regeln.KRANK_IM_DIENST, "")
        self.assertEqual(bericht.prognose(db, 2031, 3, heute=date(2031, 3, 12))["rest_tage"], 13)

    def test_kurze_woche_anteilig(self):
        """Beispiel 2: April 2031 ohne Daten, heute 20.02. Wochen mit Feiertag zählen anteilig über die Arbeitstage je Woche (5)."""
        p = bericht.prognose(frisch(), 2031, 4, heute=date(2031, 2, 20))
        # KW 14 Di–Fr 01.–04.: 4 × 0,2 = 0,8; KW 15 ohne Karfreitag 4 × 0,2 = 0,8; KW 16 ohne Ostermontag 0,8; KW 17 1,0; KW 18 28.–30.04.: 0,6
        # 4,0 Tage × 480 = 1920; g = 20 × 480 = 9600; HO 7680 = 80,00 % (vorher 77,25 % über die Soll-Tage der ganzen Woche)
        # r = 4: 3,2 + 3,2 + 3,2 + 4 + 2,4 = 16 Tage = 7680 → HO 1920; r = 2: 8 Tage = 3840 → 5760; r = 3: 12 Tage = 5760 → 3840
        self.assertEqual((p["rest_tage"], p["buero"], p["buero_tage"], p["reserve_min"]), (20, fmt_hhmm(1920), 4, 0))
        self.assertEqual(self.quoten(p), {0: fmt_prozent(9600 / 9600), 1: fmt_prozent(7680 / 9600), 2: fmt_prozent(5760 / 9600),
                                          3: fmt_prozent(3840 / 9600), 4: fmt_prozent(1920 / 9600), 5: fmt_prozent(0 / 9600)})
        self.assertEqual(self.auto(p), (fmt_prozent(7680 / 9600), False, 4))

    def test_automatisch_ist_variante_mit_rate_auto(self):
        """Beispiel 3: „Automatisch (2,5 Tage)“ rechnet genau wie die Hand-Annahme 2,5 (Fund Phase 0: 54,46 % gegen 50,58 %)."""
        p = bericht.prognose(self.beispiel_3(), 2031, 3, heute=self.HEUTE)
        # Ist: HO 540 + 60 = 600, Büro 480, ist 1080; 1 von 2 gearbeiteten Tagen Büro: rate_auto 0,5 × 5 = 2,5, je Tag min(1, 2,5/5) = 0,5
        # KW 11 Ziel 5 × 0,5 = 2,5 (10., 11. ohne Eintrag zählen mit), schon 0, Rest 3 → 2,5; KW 12, 13 je 2,5; KW 14 (31.03.) 0,5
        # 8,0 Tage × 480 = 3840; g = 14 × 480 = 6720; HO 600 + 6720 − 3840 = 3480; gesamt 1080 + 6720 = 7800 → 44,62 %
        # Grenze 7800 × 80 // 100 = 6240, Reserve 2760, 2760 // 480 = 5 Tage; nötig max(0, 600 + 6720 − 6240) = 1080 → 3 Tage
        self.assertEqual((p["rate_auto"], p["rate"], p["rate_hand"], p["tag_laenge"]), (2.5, 2.5, False, fmt_hhmm(480)))
        self.assertEqual((p["buero"], p["buero_tage"], p["geplant"], p["gesamt"]), (fmt_hhmm(3840), 8, fmt_hhmm(6720), fmt_hhmm(7800)))
        self.assertEqual((p["quote_ende"], p["reserve_min"], p["reserve_tage"], p["status"], p["noetig_tage"]),
                         (fmt_prozent(3480 / 7800), 2760, 5, "sicher", 3))
        self.assertEqual(self.auto(p), (fmt_prozent(3480 / 7800), False, 8))
        hand = self.beispiel_3()
        hand.meta_setzen("buero_pro_woche_monat", "2.5")
        h = bericht.prognose(hand, 2031, 3, heute=self.HEUTE)
        felder = ("quote_ende", "buero", "buero_tage", "reserve_min", "gesamt", "status", "noetig_tage", "auto_quote", "auto_rot", "auto_buero_tage")
        self.assertEqual({k: h[k] for k in felder}, {k: p[k] for k in felder})
        self.assertTrue(h["rate_hand"])
        # Varianten mit derselben Rechnung: r = 0 HO 600 + 6720 = 7320; r = 5: KW 11 Ziel 5, höchstens 3 Rest-Tage, + 5 + 5 + 1 = 14 Tage → HO 600
        self.assertEqual((self.quoten(p)[0], self.quoten(p)[5]), (fmt_prozent(7320 / 7800), fmt_prozent(600 / 7800)))

    def test_automatisch_mit_gerundetem_rate_auto(self):
        """„Automatisch“ nimmt rate_auto gerundet auf eine Stelle (1/3 × 5 = 1,67 → 1,7), damit Text und Zahl zusammenpassen."""
        def daten():
            """1 Büro-Tag und 2 HO-Tage (03.–05.03.2031)."""
            db = frisch()
            db.tag_setzen(date(2031, 3, 3), 0, 480, "", "")                            # Büro
            db.tag_setzen(date(2031, 3, 4), 480, 0, "", "")
            db.tag_setzen(date(2031, 3, 5), 480, 0, "", "")
            return db
        p = bericht.prognose(daten(), 2031, 3, heute=self.HEUTE)
        # r = 1,7, je Tag 0,34: KW 11 Ziel 5 × 0,34 = 1,7 (Rest 3), KW 12 und 13 je 1,7, KW 14 0,34 → 5,44 Tage × 480 = 2611,2 → 2611
        # h 960, ist 1440, g 6720: HO 960 + 6720 − 2611 = 5069, gesamt 8160 → 62,12 %; Grenze 6528, Reserve 1459
        # (mit 5/3 ungerundet: 5,33 Tage = 2560, HO 5120 → 62,75 %)
        self.assertEqual((p["rate_auto"], p["buero"], p["reserve_min"], p["quote_ende"]), (1.7, fmt_hhmm(2611), 1459, fmt_prozent(5069 / 8160)))
        self.assertEqual(p["auto_quote"], fmt_prozent(5069 / 8160))
        hand = daten()
        hand.meta_setzen("buero_pro_woche_monat", "1.7")
        self.assertEqual(bericht.prognose(hand, 2031, 3, heute=self.HEUTE)["quote_ende"], p["auto_quote"])

    def test_vergangene_tage_ohne_eintrag_im_ziel(self):
        """Das Wochenziel zählt alle Soll-Tage der Woche im Zeitraum, auch vergangene ohne Eintrag (Beispiel 3: KW 11 2,5 auf 3 Rest-Tage)."""
        p = bericht.prognose(self.beispiel_3(), 2031, 3, heute=self.HEUTE)
        # nur Rest-Tage im Ziel wären KW 11 3 × 0,5 = 1,5 und zusammen 7,0 Tage = 3360; richtig 2,5 + 2,5 + 2,5 + 0,5 = 8,0 Tage = 3840
        self.assertEqual((p["buero"], p["buero_tage"]), (fmt_hhmm(3840), 8))
        q = bericht.prognose(frisch(), 2031, 3, heute=self.HEUTE)
        # ohne Daten, r = 1: KW 11 5 × 0,2 = 1,0 (statt 0,6), KW 12, 13 je 1, KW 14 0,2 → 3,2 Tage = 1536; g 6720, HO 5184
        self.assertEqual((q["buero"], q["quote_ende"], q["auto_quote"]), (fmt_hhmm(1536), fmt_prozent(5184 / 6720), fmt_prozent(5184 / 6720)))

    def test_tempo_auch_bei_hand_rate(self):
        """„Bei diesem Tempo“ ist die Quote von Automatisch und kommt immer mit, auch wenn eine Kachel gewählt ist."""
        db = self.beispiel_3()
        db.meta_setzen("buero_pro_woche_monat", "0")
        p = bericht.prognose(db, 2031, 3, heute=self.HEUTE)
        # Kachel 0: HO 600 + 6720 = 7320 von 7800, über der Grenze 6240; Automatisch weiter 3480 / 7800 (Beispiel 3)
        self.assertEqual((p["rate"], p["rate_hand"], p["rate_auto"], p["quote_ende"], p["status"]), (0.0, True, 2.5, fmt_prozent(7320 / 7800), "ueber"))
        self.assertEqual(self.auto(p), (fmt_prozent(3480 / 7800), False, 8))
        db = self.nur_ho()
        db.meta_setzen("buero_pro_woche_monat", "5")
        p = bericht.prognose(db, 2031, 3, heute=self.HEUTE)
        # h = ist = 5 × 480 = 2400, g 6720, gesamt 9120. Kachel 5: KW 11 Ziel 5, Rest 3 → 3, + 5 + 5 + 1 = 14 Tage = 6720 → HO 2400 → 26,32 %
        # Automatisch: rate_auto 0,0 → kein Büro-Tag, HO 9120 = 100,00 %, Grenze 7296 → rot
        self.assertEqual((p["rate"], p["buero"], p["buero_tage"], p["quote_ende"], p["reserve_min"]), (5.0, fmt_hhmm(6720), 14, fmt_prozent(2400 / 9120), 7296 - 2400))
        self.assertEqual((p["rate_auto"], *self.auto(p)), (0.0, fmt_prozent(9120 / 9120), True, 0))

    def test_rate_groesser_als_arbeitstage(self):
        """Teilzeit Mo–Mi (24 h, 8:00 je Tag), Annahme 5 Tage: min(1, 5/3) = 1, jeder Rest-Tag ist Büro."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi"))
        db.meta_setzen("buero_pro_woche_monat", "5")
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 2, 20))
        # Rest: Mo 3, 10, 17, 24, 31; Di 4, 11, 18, 25; Mi 5, 12, 19, 26 = 13 Tage × 480 = 6240, alle Büro → HO 0
        self.assertEqual((p["rest_tage"], p["buero"], p["buero_tage"], p["quote_ende"]), (13, fmt_hhmm(6240), 13, fmt_prozent(0 / 6240)))
        # Automatisch ohne Daten r = 1, je Tag 1/3: KW 10–13 je 1, KW 14 (31.03.) 1/3 → 4 1/3 Tage = 2080, HO 4160 → 66,67 %
        self.assertEqual((p["auto_quote"], p["auto_rot"]), (fmt_prozent(4160 / 6240), False))

    def test_wechsel_der_arbeitstage_in_der_woche(self):
        """n je Tag: ab Mi 12.03.2031 Teilzeit Mo–Mi (24 h, 8:00 je Tag); Mo 10. und Di 11. zählen noch mit n = 5."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 3, 12), date(2031, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi"))
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 2, 20))
        # Rest: KW 10 03.–07. (5), KW 11 10., 11., 12. (Do, Fr kein Arbeitstag), KW 12 17.–19., KW 13 24.–26., KW 14 31. = 15 Tage × 480 = 7200
        # r = 1: KW 10 1,0; KW 11 0,2 + 0,2 + 1/3 = 0,7333 (352 Min.); KW 12 und 13 je 1,0; KW 14 1/3 (160 Min.) → 480 + 352 + 480 + 480 + 160 = 1952
        #        HO 7200 − 1952 = 5248 → 72,89 % (über die Soll-Tage der ganzen Woche wären es 4 1/3 Tage = 2080, 71,11 %)
        # r = 3: KW 10 5 × 0,6 = 3,0; KW 11 0,6 + 0,6 + 1 = 2,2; KW 12, 13 je 3; KW 14 1 → 12,2 Tage = 5856, HO 1344 → 18,67 %
        self.assertEqual((p["rest_tage"], p["geplant"], p["buero"]), (15, fmt_hhmm(7200), fmt_hhmm(1952)))
        self.assertEqual((self.quoten(p)[1], self.quoten(p)[3], self.quoten(p)[5]), (fmt_prozent(5248 / 7200), fmt_prozent(1344 / 7200), fmt_prozent(0 / 7200)))
        self.assertEqual((p["quote_ende"], p["auto_quote"]), (fmt_prozent(5248 / 7200), fmt_prozent(5248 / 7200)))

    def test_jahreswechsel_randwoche(self):
        """Die Randwoche über den Jahreswechsel zählt nur ihre Tage im Zeitraum, je Tag r / n (n = 5), nicht die Soll-Tage der ganzen Woche."""
        db = frisch()
        db.tag_setzen(date(2031, 12, 29), 480, 0, "", "")                              # Verlauf des alten Jahres zählt im Januar nicht
        p = bericht.prognose(db, 2032, 1, heute=date(2031, 12, 29))
        # Januar 2032: Do 01. Neujahr, Fr 02., KW 2 ohne Di 06. (4), KW 3–5 je 5 = 20 Tage × 480 = 9600
        # KW 1 nur Fr 02.01. = 0,2 (vorher 1/3: 29., 30.12., 02.01.), KW 2 0,8, KW 3–5 je 1 → 4,0 Tage = 1920, HO 7680 → 80,00 %
        self.assertEqual((p["rest_tage"], p["rate_auto"], p["buero"], p["buero_tage"]), (20, 1.0, fmt_hhmm(1920), 4))
        self.assertEqual((p["quote_ende"], p["auto_quote"], p["auto_rot"]), (fmt_prozent(7680 / 9600), fmt_prozent(7680 / 9600), False))
        j = bericht.prognose(frisch(), 2031, heute=date(2031, 12, 29))
        # Jahr 2031 ab Mo 29.12.: 29., 30. (31.12. frei) = 960; KW 1/2032 im Jahr 2 × 0,2 = 0,4 Tage = 192, HO 768 → 80,00 %
        # (über die Soll-Tage der ganzen Woche 29., 30.12., 02.01. wären es 2/3 Tage = 320, HO 640 → 66,67 %)
        self.assertEqual((j["rest_tage"], j["buero"], j["quote_ende"], j["reserve_min"]), (2, fmt_hhmm(192), fmt_prozent(768 / 960), 0))

    def test_schaltjahr_28_und_29_februar(self):
        """Schaltjahr 2028: Mo 28.02. (8:00) und Di 29.02. (Faschingsdienstag 4:00) sind Rest; gesamt ist Ist + geplantes Soll."""
        db = frisch()
        db.tag_setzen(date(2028, 2, 1), 480, 0, "", "")
        p = bericht.prognose(db, 2028, 2, heute=date(2028, 2, 28))
        # rate_auto 0,0 (1 HO-Tag): kein Büro; h = ist = 480, g = 480 + 240 = 720, gesamt 1200 = 20:00 (mit dem alten Schnitt 24:00)
        # HO 1200 → 100,00 %; Grenze 1200 × 80 // 100 = 960, Reserve −240 → über, 04:00 zu viel; nötig 240 → 1 Tag
        self.assertEqual((p["rest_tage"], p["rate_auto"], p["gesamt"], p["quote_ende"]), (2, 0.0, fmt_hhmm(1200), fmt_prozent(1200 / 1200)))
        self.assertEqual((p["reserve_min"], p["reserve"], p["reserve_tage"], p["status"], p["noetig_tage"]), (-240, fmt_hhmm(240), 0, "ueber", 1))
        self.assertEqual(self.auto(p), (fmt_prozent(1200 / 1200), True, 0))
        # Kachel 1: KW 9 im Februar 2 × 0,2 = 0,4 Tage × (480 + 240) / 2 = 144 → HO 1056 → 88,00 %; Kachel 5: 2 Tage × 360 = 720 → HO 480 → 40,00 %
        self.assertEqual((self.quoten(p)[1], self.quoten(p)[5]), (fmt_prozent(1056 / 1200), fmt_prozent(480 / 1200)))

    def test_noetig_hoechstens_die_geplante_zeit(self):
        """Mehr Büro-Zeit als noch geplant ist nicht möglich: noetig ist höchstens g (wie das alte dst_noetig), auch Kachel 5 bleibt rot."""
        db = frisch()
        for d in regeln.tage_im_zeitraum(date(2031, 3, 3), date(2031, 3, 28)):
            if d.weekday() < 5:
                db.tag_setzen(d, 600, 0, "", "")                                      # 20 Tage HO zu 10:00
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 3, 31))
        # h = ist = 20 × 600 = 12000, g = 480 (31.03.), gesamt 12480, Grenze 12480 × 80 // 100 = 9984
        # ohne Deckel 12000 + 480 − 9984 = 2496 (41:36, 6 Tage); mit Deckel 480 → 1 Tag, je Woche 1 / 1 Restwoche = 1,0
        self.assertEqual((p["noetig"], p["noetig_tage"], p["noetig_je_woche"]), (fmt_hhmm(480), 1, 1.0))
        # Kachel 5: 31.03. Büro → HO 12000 von 12480 = 96,15 %, weiter über der Grenze
        self.assertEqual((self.quoten(p)[5], p["varianten"][5]["rot"], p["status"]), (fmt_prozent(12000 / 12480), True, "ueber"))

    def test_krank_im_dienst_im_wochenziel(self):
        """Krank im Dienst zählt im Wochenziel wie ein Arbeitstag; mit Büro-Minuten ist er ein schon gearbeiteter Büro-Tag."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 10), 0, 120, regeln.KRANK_IM_DIENST, "")        # Mo, Büro 2:00
        db.meta_setzen("buero_pro_woche_monat", "1")                                # sonst rate_auto 1/1 × 5 = 5,0
        p = bericht.prognose(db, 2031, 3, heute=self.HEUTE)
        # r = 1: KW 11 Ziel 5 × 0,2 = 1,0 − schon 1 = 0; KW 12 und 13 je 1; KW 14 (31.03.) 0,2 → 2,2 Tage × 480 = 1056 = 17:36
        # (ohne Abzug des schon gearbeiteten Büro-Tags wären es 3,2 Tage = 1536)
        self.assertEqual((p["rest_tage"], p["buero"], p["buero_tage"]), (14, fmt_hhmm(1056), 2))

    def test_rest_nur_abwesend(self):
        """Ist jeder Rest-Tag abwesend, gibt es keine Prognose; eine Woche nur mit Abwesenheit trägt nichts zum Ziel bei."""
        for art in ("urlaub", "krank", "gleittag"):
            db = frisch()
            db.tag_setzen(date(2031, 3, 31), 0, 0, art, "")
            self.assertIsNone(bericht.prognose(db, 2031, 3, heute=date(2031, 3, 31)), art)
        db = frisch()
        for t in (28, 29, 30):
            db.tag_setzen(date(2031, 4, t), 0, 0, "urlaub", "")
        p = bericht.prognose(db, 2031, 4, heute=date(2031, 2, 20))
        # April 2031 ohne KW 18 (28.–30. Urlaub): 17 Tage × 480 = 8160; 0,8 + 0,8 + 0,8 + 1,0 = 3,4 Tage = 1632, HO 6528 → 80,00 %
        # (über die Soll-Tage der ganzen Woche: 0,8 + 1 + 1 + 1 = 3,8 Tage = 1824, 77,65 %)
        self.assertEqual((p["rest_tage"], p["buero"], p["quote_ende"], p["auto_quote"]), (17, fmt_hhmm(1632), fmt_prozent(6528 / 8160), fmt_prozent(6528 / 8160)))

    def test_monatsende_heute(self):
        """Heute ist der letzte Tag des Monats: nur Mo 31.03. ist Rest, mit dem Anteil seiner Randwoche."""
        p = bericht.prognose(self.beispiel_3(), 2031, 3, heute=date(2031, 3, 31))
        # rate_auto 2,5, KW 14 nur 31.03. im März: 0,5 Tage = 240; h 600, ist 1080, g 480: HO 600 + 480 − 240 = 840 von 1560 → 53,85 %
        # Grenze 1560 × 80 // 100 = 1248, Reserve 408 < 480 → knapp, 0 Tage (mit dem alten Schnitt 870 / 1620 = 53,70 %)
        self.assertEqual((p["rest_tage"], p["rate_auto"], p["buero"], p["buero_tage"]), (1, 2.5, fmt_hhmm(240), 1))     # 0,5 → 1 kaufmännisch (round gäbe 0)
        self.assertEqual((p["quote_ende"], p["reserve_min"], p["reserve_tage"], p["status"]), (fmt_prozent(840 / 1560), 408, 0, "knapp"))
        self.assertEqual((p["auto_quote"], p["auto_rot"]), (fmt_prozent(840 / 1560), False))

    def test_andere_grenze_und_ohne_grenze(self):
        """auto_rot folgt der Grenze des Profils (andere Grenze) und ist ohne Grenze nie rot."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen({"ho_grenze": 40})
        p = bericht.prognose(self.beispiel_3(), 2031, 3, heute=self.HEUTE)
        # Beispiel 3: HO 3480 von 7800; Grenze 7800 × 40 // 100 = 3120 → rot, Reserve −360
        self.assertEqual((p["auto_quote"], p["auto_rot"], p["reserve_min"], p["status"]), (fmt_prozent(3480 / 7800), True, -360, "ueber"))
        konfig.setzen({"ho_modus": "ohne"})
        p = bericht.prognose(self.nur_ho(), 2031, 3, heute=self.HEUTE)
        # ohne Grenze gilt 100 %: Grenze 9120, HO 9120 (100,00 %) ist nicht darüber
        self.assertEqual((p["auto_quote"], p["auto_rot"], p["reserve_min"]), (fmt_prozent(9120 / 9120), False, 0))
        self.assertEqual([v["rot"] for v in p["varianten"]], [False] * 6)

    def test_alter_block_weg(self):
        """Der alte Block `prognose` (Monat, HO-Rest) ist weg; vergangene Zeiträume haben keine Prognose."""
        self.assertFalse(hasattr(bericht, "_prognose"))
        db = self.beispiel_3()
        m = bericht.monat(db, 2031, 3)
        self.assertNotIn("prognose", set(m))
        h = bericht.horest(db, 2031, 3)
        self.assertNotIn("prognose", set(h["monat_block"]))
        self.assertNotIn("prognose", set(h["jahr_block"]))
        alt = frisch()
        alt.tag_setzen(date(2020, 1, 6), 480, 0, "", "")
        self.assertIsNone(bericht.monat(alt, 2020, 1)["monat_prognose"])               # vergangener Monat

    def test_spielraum_bloecke_fuer_den_ring(self):
        """Auftrag 26.11.2026: Die Karten des HO-Spielraums zeigen den Quote-Ring; jeder Block trägt die Quote als Zahl (Anteil 0–1, wie summe.quote),
        die Jahreskarte heißt seit Auftrag 29.11.2026 nur „Jahr 2031“, die Monatskarte bleibt „März 2031“."""
        h = bericht.horest(self.beispiel_3(), 2031, 3)
        self.assertEqual((h["monat_block"]["titel"], h["jahr_block"]["titel"]), ("März 2031", "Jahr 2031"))
        for b in (h["monat_block"], h["jahr_block"]):
            self.assertEqual((b["quote_zahl"], b["quote"]), (600 / 1080, fmt_prozent(600 / 1080)))
            self.assertEqual(b["dst"], fmt_hhmm(480))                                  # Büro-Zeit für den Kopf wie auf Monat
        self.assertIsNone(bericht.horest(frisch(), 2031, 3)["jahr_block"]["quote_zahl"])     # ohne Zeiten: leerer Ring wie auf Monat

    def test_schnittstelle_monat_horest_jahr(self):
        """/api/monat, /api/horest, /api/jahr: monat_prognose und jahr_prognose tragen auto_quote, auto_rot, auto_buero_tage, rate_auto."""
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        j = date.today().year + 6                                                       # ganz in der Zukunft: Automatisch ist Kachel 1

        def hole(pfad):
            """GET an den Test-Server, Antwort als JSON."""
            with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}{pfad}") as r:
                return json.loads(r.read())
        monat, horest, jahr = hole(f"/api/monat/{j}/3"), hole(f"/api/horest/{j}/3"), hole(f"/api/jahr/{j}")
        self.assertNotIn("prognose", set(monat))
        self.assertNotIn("prognose", set(horest["monat_block"]))
        self.assertNotIn("prognose", set(horest["jahr_block"]))
        for p in (monat["monat_prognose"], monat["jahr_prognose"], horest["monat_prognose"], horest["jahr_prognose"], jahr["jahr_prognose"]):
            self.assertTrue(set(AUTO_FELDER) <= set(p), p.keys())
            self.assertIsInstance(p["auto_rot"], bool)
            self.assertTrue(isinstance(p["auto_buero_tage"], (int, float)) and not isinstance(p["auto_buero_tage"], bool))
            self.assertEqual(p["rate_auto"], round(p["rate_auto"], 1))
            self.assertEqual((p["auto_quote"], p["auto_rot"]), (p["quote_ende"], p["status"] == "ueber"))     # ohne Hand-Annahme dasselbe


def kw_tage(w, von, bis):
    """Tageszeilen einer Antwort (Monat oder Woche) von „von“ bis „bis“ (ISO-Texte) nach Datum."""
    return {z["datum"]: z for z in w["tage"] if von <= z["datum"] <= bis}


class QuoteRotGenau80(unittest.TestCase):
    """R1 (Festlegung 19.11.2026, 00:21): genau auf der Grenze ist erlaubt, rot erst darüber. Formel ho × 100 > grenze × ist.
    Ein Tag im Januar 2027, Stichtag 01.02.2027: nichts mehr geplant, also plan_min = ist_min."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def summe(self, ho, dst):
        """Summe Januar 2027 mit einem Tag (Mo 04.01.2027) und den gegebenen Minuten."""
        return regeln.summe([regeln.Tag(date(2027, 1, 4), ho=ho, dst=dst)], frozenset(), [], date(2027, 1, 1), date(2027, 1, 31), stichtag=date(2027, 2, 1))

    def test_genau_80_nicht_rot(self):
        """HO 480, Büro 120: 48000 > 80 × 600 = 48000 ist falsch; überschritten 480 − 600 × 80 // 100 = 0."""
        s = self.summe(480, 120)
        self.assertEqual((s["quote_rot"], s["ueberschritten"], fmt_prozent(s["quote"])), (False, 0, "80,00 %"))
        self.assertFalse(regeln.ueber_grenze(480, 600, 80))

    def test_eine_minute_drueber_rot(self):
        """HO 481, Büro 120: 48100 > 48080, rot (80,03 %); überschritten 481 − 601 × 80 // 100 = 481 − 480 = 1."""
        s = self.summe(481, 120)
        self.assertEqual((s["quote_rot"], s["ueberschritten"]), (True, 1))
        self.assertTrue(regeln.ueber_grenze(481, 601, 80))

    def test_grenze_60(self):
        """Grenze 60 % (Profil): HO 360, Büro 240: 36000 > 36000 nein; HO 361: 36100 > 60 × 601 = 36060, rot."""
        konfig.setzen({"ho_grenze": 60})
        self.assertEqual((self.summe(360, 240)["quote_rot"], self.summe(360, 240)["an_grenze"]), (False, True))
        self.assertEqual((self.summe(361, 240)["quote_rot"], self.summe(361, 240)["an_grenze"]), (True, False))

    def test_ohne_grenze_nie_rot(self):
        """Ohne, kein oder nur Homeoffice gilt die Grenze 100: auch 100 % HO ist nie rot und nie „an der Grenze“."""
        for modus in ("ohne", "kein", "nur"):
            konfig.setzen({"ho_modus": modus})
            s = self.summe(600, 0)
            self.assertEqual((s["quote_rot"], s["an_grenze"]), (False, False), modus)
        self.assertFalse(regeln.ueber_grenze(600, 600, 100))

    def test_null_minuten(self):
        """Ist 0: Quote „–“, nie rot, nie an der Grenze (auch nicht 0 × 100 == 80 × 0)."""
        s = regeln.summe([], frozenset(), [], date(2027, 1, 1), date(2027, 1, 31), stichtag=date(2027, 2, 1))
        self.assertEqual((s["quote"], s["quote_rot"], s["an_grenze"]), (None, False, False))
        self.assertFalse(regeln.ueber_grenze(0, 0, 80))

    def test_zutun_gleiche_regel(self):
        """Jahr 2025 genau 80 % (HO 480, Büro 120): „Zu tun“ meldet keinen roten Eintrag quote-grenze; eine Minute mehr HO schon.
        Heute 31.12.2025 ist frei, also keine Prognose mehr."""
        from kern import zutun
        db = frisch()
        db.tag_setzen(date(2025, 1, 13), 480, 120, "", "")
        self.assertEqual(zutun._quote(db, date(2025, 12, 31), True), [])
        db.tag_setzen(date(2025, 1, 13), 481, 120, "", "")
        self.assertEqual([(e["id"], e["stufe"]) for e in zutun._quote(db, date(2025, 12, 31), True)], [("quote-grenze", "rot")])

    def test_varianten_rot_gleich_summe(self):
        """Varianten und auto_rot folgen derselben Regel: März 2031 ohne Daten, Kachel 1 ergibt genau 8064 von 10080 = 80,00 %, nicht rot.
        Kachel 0: HO 10080 > Grenze 8064, rot; Kacheln 2 bis 5 darunter."""
        p = bericht.prognose(frisch(), 2031, 3, heute=date(2031, 2, 20))
        self.assertEqual([v["rot"] for v in p["varianten"]], [True, False, False, False, False, False])
        self.assertEqual((p["varianten"][1]["quote"], p["auto_rot"]), ("80,00 %", False))
        self.assertEqual(p["varianten"][1]["rot"], regeln.ueber_grenze(8064, 10080, 80))

    def test_an_grenze_nur_genau(self):
        """an_grenze nur bei genau der Grenze: 480/120 ja; 479/120 = 79,97 % nein; 19999/5000 = 79,9992 % zeigt „80,00 %“, ist aber weder
        an der Grenze (1999900 ≠ 1999920) noch rot; Ist 0 nein; Grenze 100 (ohne Grenze) nein."""
        self.assertTrue(self.summe(480, 120)["an_grenze"])
        self.assertFalse(self.summe(479, 120)["an_grenze"])
        s = self.summe(19999, 5000)
        self.assertEqual((fmt_prozent(s["quote"]), s["an_grenze"], s["quote_rot"]), ("80,00 %", False, False))
        self.assertFalse(self.summe(0, 0)["an_grenze"])
        konfig.setzen({"ho_modus": "ohne"})
        self.assertFalse(self.summe(480, 120)["an_grenze"])

    def test_monat_und_jahr_liefern_an_grenze(self):
        """/api/monat und /api/jahr tragen summe.an_grenze (Monat und Jahr mit genau 80 %: True, nicht rot)."""
        db = frisch()
        db.tag_setzen(date(2025, 1, 13), 480, 120, "", "")
        m, j = bericht.monat(db, 2025, 1), bericht.jahr(db, 2025)
        self.assertEqual((m["summe"]["an_grenze"], m["rot"], j["gesamt"]["an_grenze"], j["rot"]), (True, False, True, False))


class KrankStatusFrei(unittest.TestCase):
    """R2: Eine Krankphase ohne gezählten Kranktag (Wochenende, Feiertag, freier Tag bei Teilzeit, Elternzeit 0 h) hat den Status „frei“;
    mit „Krank im Dienst“ bleibt es „dienst“. Kalender 2031: 01.01. Mi, 06.01. Mo, 01.03. Sa, 31.12. Mi."""

    def phasen(self, db, j=2031):
        """Phasen des Jahres als (von, bis, gezählte Tage, im Dienst, Status)."""
        return [(p["von"], p["bis"], p["tage"], p["im_dienst"], p["status"]) for p in bericht.krank(db, j)["phasen"]]

    def test_status_liste(self):
        """Die möglichen Status stehen an einer Stelle (die Oberfläche braucht für jeden einen Text)."""
        self.assertEqual(bericht.KRANK_STATUS, ("attest", "ohne", "fehlt", "dienst", "frei"))

    def test_nur_samstag(self):
        """Krank nur Sa 15.03.2031: Phase 15.03.–15.03., 0 Tage, frei (vorher „dienst“)."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 15), 0, 0, "krank", "")
        self.assertEqual(self.phasen(db), [("2031-03-15", "2031-03-15", 0, 0, "frei")])

    def test_freier_freitag_teilzeit(self):
        """Teilzeit Mo–Do (32 h): Krank Fr 14.03.2031 ist kein Arbeitstag, frei."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        db.tag_setzen(date(2031, 3, 14), 0, 0, "krank", "")
        self.assertEqual(self.phasen(db), [("2031-03-14", "2031-03-14", 0, 0, "frei")])

    def test_elternzeit_0h(self):
        """Krank Mi 12.03.2031 in Elternzeit mit 0 h: kein Soll-Tag, frei."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 3, 1), date(2031, 3, 31), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        db.tag_setzen(date(2031, 3, 12), 0, 0, "krank", "")
        self.assertEqual(self.phasen(db), [("2031-03-12", "2031-03-12", 0, 0, "frei")])

    def test_mit_krank_im_dienst_bleibt_dienst(self):
        """Krank Sa 15.03. und Krank im Dienst Mo 17.03.2031 (dazwischen nur Sonntag, trennt nicht): eine Phase, 0 Tage, 1 im Dienst, dienst."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 15), 0, 0, "krank", "")
        db.tag_setzen(date(2031, 3, 17), 0, 120, regeln.KRANK_IM_DIENST, "")
        self.assertEqual(self.phasen(db), [("2031-03-15", "2031-03-17", 0, 1, "dienst")])

    def test_mit_gezaehltem_tag_wie_bisher(self):
        """Krank Sa 15.03. und Mo 17.03.2031: 1 gezählter Tag ohne Attest, Status ohne (unter 4 Tagen fehlt kein Attest)."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 15), 0, 0, "krank", "")
        db.tag_setzen(date(2031, 3, 17), 0, 0, "krank", "")
        self.assertEqual(self.phasen(db), [("2031-03-15", "2031-03-17", 1, 0, "ohne")])

    def test_nur_31_12(self):
        """Jahreswechsel: Krank nur Mi 31.12.2031 (frei laut Regeln): frei."""
        db = frisch()
        db.tag_setzen(date(2031, 12, 31), 0, 0, "krank", "")
        self.assertEqual(self.phasen(db), [("2031-12-31", "2031-12-31", 0, 0, "frei")])

    def test_nur_feiertag(self):
        """Krank nur Mo 06.01.2031 (Heilige Drei Könige): frei."""
        db = frisch()
        db.tag_setzen(date(2031, 1, 6), 0, 0, "krank", "")
        self.assertEqual(self.phasen(db), [("2031-01-06", "2031-01-06", 0, 0, "frei")])


class KrankImDienstFuelltAuf(unittest.TestCase):
    """R3 (Festlegung 18.11., 22:27, bestätigt 19.11., 00:21): Die gearbeitete Zeit zählt als HO oder Büro und in die Quote; die fehlende Zeit
    bis zum Tagessoll dieses Tages wird aufgefüllt und zählt für Ist (Soll/Ist) und Gleitzeit, nicht in die Quote, nicht als Kranktag.
    Voreinstellungen: 40 h Mo–Fr = 480 je Tag, Faschingsdienstag 4 h = 240."""
    KID = regeln.KRANK_IM_DIENST

    @classmethod
    def setUpClass(cls):
        """Legt eine Datenbank mit dem Prüfdatensatz für alle Tests der Klasse an."""
        konfig.zuruecksetzen()
        cls.ordner = tempfile.TemporaryDirectory()
        cls.pruef = Db(os.path.join(cls.ordner.name, "pruef.db"))
        pruefdaten.befuellen(cls.pruef)

    @classmethod
    def tearDownClass(cls):
        """Entfernt den Temp-Ordner."""
        cls.ordner.cleanup()

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def auf(self, d, ho=0, dst=0, eigene=frozenset(), abschnitte=(), art=KID, **kw):
        """Aufgefüllte Minuten eines Tags mit den gegebenen Minuten."""
        return regeln.aufgefuellt_min(d, regeln.Tag(d, ho=ho, dst=dst, art=art), eigene, list(abschnitte), **kw)

    def saldo(self, d, ho=0, dst=0, eigene=frozenset(), abschnitte=()):
        """Gleitzeit-Saldo des Tags „Krank im Dienst“ mit den gegebenen Minuten."""
        return woche.saldo_tag(d, regeln.Tag(d, ho=ho, dst=dst, art=self.KID), eigene, list(abschnitte))

    def test_vollzeit_fuellt_bis_tagessoll(self):
        """Mi 15.02.2023, Büro 180, Soll 480: aufgefüllt 300, Saldo 180 + 300 − 480 = 0. Andere Arten füllen nie auf."""
        self.assertEqual((self.auf(date(2023, 2, 15), dst=180), self.saldo(date(2023, 2, 15), dst=180)), (300, 0))
        for art in ("", "krank", "urlaub", "gleittag"):
            self.assertEqual(self.auf(date(2023, 2, 15), dst=180, art=art), 0, art)
        self.assertEqual(regeln.aufgefuellt_min(date(2023, 2, 15), None, frozenset(), []), 0)          # Tag ohne Eintrag

    def test_mehr_als_soll_keine_auffuellung(self):
        """Büro 540 bei Soll 480: aufgefüllt 0, Saldo +60, die Quote rechnet mit 540 Büro."""
        d = date(2031, 3, 12)
        self.assertEqual((self.auf(d, dst=540), self.saldo(d, dst=540)), (0, 60))
        s = regeln.summe([regeln.Tag(d, dst=540, art=self.KID)], frozenset(), [], date(2031, 3, 1), date(2031, 3, 31), stichtag=date(2031, 4, 1))
        self.assertEqual((s["dst_min"], s["ist_min"], s["aufgefuellt_min"], s["ist_soll_min"], s["quote"]), (540, 540, 0, 540, 0.0))

    def test_null_minuten_ganzer_tag_kein_kranktag(self):
        """HO 0, Büro 0: aufgefüllt 480, Saldo 0, kein Kranktag, Quote „–“ (Ist der Quote 0), Ist (Soll/Ist) 480."""
        d = date(2031, 3, 12)
        self.assertEqual((self.auf(d), self.saldo(d)), (480, 0))
        s = regeln.summe([regeln.Tag(d, art=self.KID)], frozenset(), [], date(2031, 3, 1), date(2031, 3, 31), stichtag=date(2031, 4, 1))
        self.assertEqual((s["krank"], s["krank_dienst"], s["quote"], s["ist_min"], s["aufgefuellt_min"], s["ist_soll_min"]), (0, 1, None, 0, 480, 480))

    def test_k6_zaehler_nur_an_soll_tagen(self):
        """Fund K6: „Krank im Dienst“ zählt wie die Auffüllung nur an Soll-Tagen. Sa 15.03.2031, Neujahr Mi 01.01.2031 und eigener freier Tag
        Do 13.03.2031 zählen nicht, Mi 12.03.2031 zählt; die Minuten zählen überall."""
        tage = [regeln.Tag(d, dst=120, art=self.KID) for d in (date(2031, 1, 1), date(2031, 3, 12), date(2031, 3, 13), date(2031, 3, 15))]
        s = regeln.summe(tage, {date(2031, 3, 13)}, [], date(2031, 1, 1), date(2031, 3, 31), stichtag=date(2031, 4, 1))
        self.assertEqual((s["krank_dienst"], s["dst_min"], s["aufgefuellt_min"]), (1, 480, 360))

    def test_null_minuten_nicht_geplant_und_kein_rest_tag(self):
        """Do 13.03.2031 Krank im Dienst ohne Minuten, heute Mi 12.03.: kein geplanter Tag, kein Rest-Tag der Prognose, kein gearbeiteter Tag."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 13), 0, 0, self.KID, "")
        s = regeln.summe(db.tage(2031), set(), [], date(2031, 3, 1), date(2031, 3, 31), stichtag=date(2031, 3, 12))
        # Soll-Tage ab 12.03.: 12.–14., 17.–21., 24.–28., 31. = 14, ohne den 13.03. 13 × 480 = 6240
        self.assertEqual(s["geplant_min"], 6240)
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 3, 12))
        # r = 1 (ohne gearbeiteten Tag): KW 11 Ziel 5 × 0,2 = 1,0 (der 13.03. zählt im Ziel wie ein Arbeitstag), Rest 12., 14. → 1,0;
        # KW 12, 13 je 1,0; KW 14 (31.03.) 0,2 → 3,2 Tage × 480 = 1536 = 25:36; HO 6240 − 1536 = 4704 von 6240
        self.assertEqual((p["rest_tage"], p["geplant"], p["buero"], p["quote_ende"], p["ohne_daten"]),
                         (13, fmt_hhmm(6240), fmt_hhmm(1536), fmt_prozent(4704 / 6240), True))

    def test_teilzeit_tag_eigenes_soll(self):
        """Teilzeit 20 h Mo–Mi: Tagessoll 1200 / 3 = 400. Mi 12.03.2031 HO 60: aufgefüllt 340, Saldo 0 (Teilzeit je Tag folgt mit R4)."""
        teil = [Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi")]
        self.assertEqual((self.auf(date(2031, 3, 12), ho=60, abschnitte=teil), self.saldo(date(2031, 3, 12), ho=60, abschnitte=teil)), (340, 0))
        self.assertEqual(self.auf(date(2031, 3, 13), ho=60, abschnitte=teil), 0)       # Do ist kein Arbeitstag: kein Soll, nichts aufzufüllen

    def test_faschingsdienstag(self):
        """Faschingsdienstag Di 25.02.2031 (Soll 240), Büro 120: aufgefüllt 120, Saldo 0."""
        self.assertEqual((self.auf(date(2031, 2, 25), dst=120), self.saldo(date(2031, 2, 25), dst=120)), (120, 0))

    def test_feiertag_kein_soll(self):
        """Fr 06.01.2023 (Feiertag), HO 120: kein Soll, aufgefüllt 0, Saldo 0, Freizeitkonto +120 (wie heute).
        Eigener freier Tag Mi 12.03.2031, Büro 60: ebenso 0."""
        d = date(2023, 1, 6)
        self.assertEqual((self.auf(d, ho=120), self.saldo(d, ho=120)), (0, 0))
        self.assertEqual(woche.freizeit_tag(d, regeln.Tag(d, ho=120, art=self.KID), frozenset(), []), 120)
        eigen = {date(2031, 3, 12)}
        self.assertEqual((self.auf(date(2031, 3, 12), dst=60, eigene=eigen), self.saldo(date(2031, 3, 12), dst=60, eigene=eigen)), (0, 0))

    def test_ueber_mitternacht_nur_starttag(self):
        """Di 11.03.2031 Kommen 20:00, Gehen 26:00, Pause 0: Arbeit 360 auf dem Starttag; aufgefüllt 120 am 11.03., Mi 12.03. unberührt."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 11), 0, 360, self.KID, "", kommen=1200, gehen=1560, pause=0)
        z = kw_tage(bericht.woche(db, 2031, 11), "2031-03-11", "2031-03-12")
        self.assertEqual([(z[d]["ist_min"], z[d]["aufgefuellt_min"], z[d]["ist_soll_min"], z[d]["saldo_min"]) for d in sorted(z)],
                         [(360, 120, 480, 0), (0, 0, 0, -480)])

    def test_elternzeit_0h(self):
        """Elternzeit mit 0 h: kein Soll-Tag, also nichts aufzufüllen."""
        eltern = [Abschnitt(date(2031, 3, 1), date(2031, 3, 31), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr")]
        self.assertEqual((self.auf(date(2031, 3, 12), abschnitte=eltern), self.saldo(date(2031, 3, 12), abschnitte=eltern)), (0, 0))

    def test_schaltjahr_29_februar(self):
        """Di 29.02.2028 ist Faschingsdienstag (Soll 240), Büro 0: aufgefüllt 240; Mo 28.02.2028: 480."""
        self.assertEqual((self.auf(date(2028, 2, 29)), self.auf(date(2028, 2, 28))), (240, 480))

    def test_jahreswechsel_31_12_frei(self):
        """Mi 31.12.2031 ist frei laut Regeln: 0. Di 30.12.2031 normal: 480."""
        self.assertEqual((self.auf(date(2031, 12, 31)), self.auf(date(2031, 12, 30))), (0, 480))

    def test_vor_beginn_der_erfassung(self):
        """Vor „Erfassung gültig ab“ (R6) wird nichts aufgefüllt; am Tag selbst schon."""
        d = date(2031, 3, 12)
        self.assertEqual((self.auf(d, ab=date(2031, 3, 13)), self.auf(d, ab=d)), (0, 480))

    def test_quote_unberuehrt(self):
        """Prüfdatensatz, Februar 2023: Quote 240 / 420 = 57,14 % und Rest 336 − 240 = 96 wie vorher; Ist 420 + 300 = 720 = 12:00,
        Ist der Quote 07:00, aufgefüllt 05:00."""
        m = bericht.monat(self.pruef, 2023, 2)
        t, s = m["text"], m["summe"]
        self.assertEqual((t["quote"], t["rest"], t["ist"], t["ist_quote"], t["aufgefuellt"]), ("57,14 %", "01:36", "12:00", "07:00", "05:00"))
        self.assertEqual((s["ist_min"], s["aufgefuellt_min"], s["ist_soll_min"]), (420, 300, 720))

    def test_woche_ist_und_saldo(self):
        """KW 7/2023: 13., 14. krank (kein Soll), 15. Büro 180 + 300 aufgefüllt, 16., 17. ohne Eintrag.
        Ist 480 (08:00), Ist der Quote 180, Soll 3 × 480 = 1440, Saldo 480 − 1440 = −960 (vorher −1260)."""
        w = bericht.woche(self.pruef, 2023, 7)
        self.assertEqual((w["ist"], w["ist_min"], w["ist_soll_min"], w["aufgefuellt_min"], w["saldo_min"], w["saldo_woche_min"]),
                         ("08:00", 180, 480, 300, -960, -960))
        z = kw_tage(w, "2023-02-15", "2023-02-15")["2023-02-15"]
        self.assertEqual((z["ist_min"], z["aufgefuellt_min"], z["ist_soll_min"], z["saldo_min"], z["ist"]), (180, 300, 480, 0, "08:00"))

    def test_zukunft_zaehlt_nur_gearbeitete_minuten(self):
        """Ein künftiger Tag hat noch kein Soll im Wochensaldo; also zählt dort auch keine Auffüllung (sonst entstünde ein Plus aus dem Nichts).
        Mi 12.03.2031 Krank im Dienst, Büro 120: Ist der Woche 120, Saldo 120 − 0 = +120 (wie vorher); ohne Minuten: 0."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 12), 0, 120, self.KID, "")
        w = bericht.woche(db, 2031, 11)
        self.assertEqual((w["ist_min"], w["ist_soll_min"], w["aufgefuellt_min"], w["saldo_min"]), (120, 120, 0, 120))
        db.tag_setzen(date(2031, 3, 12), 0, 0, self.KID, "")
        w = bericht.woche(db, 2031, 11)
        self.assertEqual((w["ist_min"], w["ist_soll_min"], w["saldo_min"]), (0, 0, 0))

    def test_gleitzeit_konto(self):
        """Prüfdatensatz: Konto am 12.02.2023 −11385 (15.01. −1785, dann vier Wochen à −2400); am 19.02.:
        13., 14. krank 0, 15. aufgefüllt 0, 16., 17. je −480 → −12345 (vorher −12645 mit −300 am 15.02.)."""
        self.assertEqual((woche.konto(self.pruef, date(2023, 2, 12)), woche.konto(self.pruef, date(2023, 2, 19))), (-11385, -12345))

    def test_monat_tage_mit_ist_soll_und_soll_konto(self):
        """Monat 2023-02 je Tag: 15.02. ist_min 180, aufgefüllt 300 („05:00“), ist_soll_min 480, soll_konto_min 480;
        13.02. krank: kein Soll fürs Konto; Sa 18.02.: 0; 21.02. Faschingsdienstag HO 240: 240."""
        z = kw_tage(bericht.monat(self.pruef, 2023, 2), "2023-02-13", "2023-02-21")
        self.assertEqual({k: z["2023-02-15"][k] for k in ("ist_min", "aufgefuellt", "aufgefuellt_min", "ist_soll_min", "soll_konto_min")},
                         {"ist_min": 180, "aufgefuellt": "05:00", "aufgefuellt_min": 300, "ist_soll_min": 480, "soll_konto_min": 480})
        self.assertEqual([(z[d]["aufgefuellt"], z[d]["ist_soll_min"], z[d]["soll_konto_min"]) for d in ("2023-02-13", "2023-02-18", "2023-02-21")],
                         [("", 0, 0), ("", 0, 0), ("", 240, 240)])

    def test_monat_gleittag_soll_wie_woche(self):
        """Gleittag Fr 17.03.2023 behält sein Soll (480) auch im Monat; die KW-11-Zeile summiert nur saldo_konto_min (ohne Filter in der
        Oberfläche) und ergibt den Saldo der Woche: 5 × (0 − 480) = −2400."""
        z = kw_tage(bericht.monat(self.pruef, 2023, 3), "2023-03-13", "2023-03-19")
        self.assertEqual((z["2023-03-17"]["soll_konto_min"], z["2023-03-17"]["saldo_konto_min"]), (480, -480))
        kw = sum(t["saldo_konto_min"] for t in z.values())
        self.assertEqual((kw, bericht.woche(self.pruef, 2023, 11)["saldo_min"]), (-2400, -2400))


class KwZeileAusDemKern(unittest.TestCase):
    """Fund des Prüfers (19.11.2026): Die KW-Zeile im Monat summiert nur Kern-Felder, die Oberfläche filtert nichts.
    saldo_konto_min = woche.saldo_tag (Arbeit an freien Tagen zählt zum Freizeitkonto, also 0); Ist der Zeile = Σ (soll_konto_min +
    saldo_konto_min). Prüfdatensatz, alle Wochen in der Vergangenheit; Vollzeit 480 je Tag, Teilzeit Jul–Dez 2023 420 an Mo, Di, Mi."""

    @classmethod
    def setUpClass(cls):
        """Legt eine Datenbank mit dem Prüfdatensatz für alle Tests der Klasse an."""
        konfig.zuruecksetzen()
        cls.ordner = tempfile.TemporaryDirectory()
        cls.pruef = Db(os.path.join(cls.ordner.name, "pruef.db"))
        pruefdaten.befuellen(cls.pruef)

    @classmethod
    def tearDownClass(cls):
        """Entfernt den Temp-Ordner."""
        cls.ordner.cleanup()

    def kw_zeile(self, j, kw):
        """Saldo und Ist einer KW nur aus den Monatszeilen (über alle Monate der Woche), wie die Oberfläche sie summiert."""
        montag = date.fromisocalendar(j, kw, 1)
        tage = [montag + timedelta(n) for n in range(7)]
        zeilen = {}
        for y, m in sorted({(d.year, d.month) for d in tage}):
            zeilen.update(kw_tage(bericht.monat(self.pruef, y, m), tage[0].isoformat(), tage[-1].isoformat()))
        self.assertEqual(len(zeilen), 7)
        return (sum(z["saldo_konto_min"] for z in zeilen.values()),
                sum(z["soll_konto_min"] + z["saldo_konto_min"] for z in zeilen.values()))

    def pruefe(self, j, kw, saldo, ist):
        """KW-Zeile gleich den Handwerten und gleich Saldo und Ist der Wochenansicht."""
        self.assertEqual(self.kw_zeile(j, kw), (saldo, ist))
        w = bericht.woche(self.pruef, j, kw)
        self.assertEqual((w["saldo_min"], w["ist_soll_min"]), (saldo, ist))

    def test_feiertag_mit_arbeit(self):
        """KW 1/2023: 02. 495 − 480 = +15, 03. 0, 04. 0 (HO und Büro), 05. Urlaub 0, Fr 06.01. Feiertag 120 Arbeit → 0 (Freizeitkonto),
        Sa/So 0. Saldo +15; Ist 495 + 480 + 480 = 1455 (die 120 am Feiertag fehlen, vorher hätte die Oberfläche 1575 gezeigt)."""
        z = kw_tage(bericht.monat(self.pruef, 2023, 1), "2023-01-06", "2023-01-06")["2023-01-06"]
        self.assertEqual((z["ist_soll_min"], z["saldo_konto_min"]), (120, 0))
        self.pruefe(2023, 1, 15, 1455)

    def test_krank_im_dienst(self):
        """KW 7/2023: 13., 14. krank 0; 15. 180 + 300 aufgefüllt − 480 = 0; 16., 17. ohne Eintrag je −480. Saldo −960, Ist 480."""
        self.pruefe(2023, 7, -960, 480)

    def test_teilzeit_und_arbeit_am_freien_wochentag(self):
        """KW 27/2023 (Teilzeit 420 Mo, Di, Mi): 03. 0, 04. 450 − 420 = +30, 05. −420, Do 06. 60 ohne Soll = +60 (kein Feiertag, also Gleitzeit),
        Fr 0. Saldo −330; Ist 420 + 450 + 60 = 930."""
        self.pruefe(2023, 27, -330, 930)

    def test_elternzeit(self):
        """KW 23/2023 (05.–11.06.) in Elternzeit: kein Soll, keine Arbeit. Saldo 0, Ist 0."""
        self.pruefe(2023, 23, 0, 0)

    def test_jahreswechsel(self):
        """KW 52/2023 (25.–31.12., Teilzeit): 25., 26. Feiertage 0, 27. 420 − 420 = 0, So 31.12. 120 → Freizeitkonto 0. Saldo 0, Ist 420.
        KW 1/2024 (Vollzeit): Neujahr 60 → 0, 02. 0, 03.–05. je −480. Saldo −1440, Ist 480."""
        self.pruefe(2023, 52, 0, 420)
        self.pruefe(2024, 1, -1440, 480)

    def test_schaltjahr_ueber_den_monatswechsel(self):
        """KW 9/2024 (26.02.–03.03.): 26.–28.02. je −480, 29.02. 510 − 480 = +30, 01.03. Freizeitausgleich 0 (das Soll trägt das Freizeitkonto).
        Saldo −1410; Ist 3 × 0 + 510 = 510."""
        self.pruefe(2024, 9, -1410, 510)

    def test_null_minuten_und_gleittag(self):
        """KW 41/2024: 07., 08. angespart 0, 09. 600 − 480 = +120, 10. nur Notiz (0 Minuten) −480, 11. Gleittag −480. Saldo −840;
        Ist 600 + 0 + 0 = 600 (Gleittag: Soll bleibt, Ist 0)."""
        self.pruefe(2024, 41, -840, 600)

    def test_mitternacht(self):
        """KW 11/2025: Stempel 10.03. 22:00 bis 11.03. 01:00 = 180 Büro am 10.03. → −300, 11.–14. je −480. Saldo −2220, Ist 180."""
        self.pruefe(2025, 11, -2220, 180)


class PrognoseKennzeichen(unittest.TestCase):
    """R7-Haken (Nachtrag der Leitung 19.11.2026, 05:36): ohne_daten = noch kein gearbeiteter Tag; buero_reicht_nicht = auch mit Büro an allen
    Rest-Tagen bleibt die Quote über der Grenze (dann ist das HO-Ende die bisherige HO-Zeit h). Unabhängig von der Kachel, auch bei 6 Tagen je Woche."""

    def test_ohne_daten(self):
        """Ohne Eintrag und mit nur einem Tag „Krank im Dienst“ ohne Minuten: ohne_daten; mit einem gearbeiteten Tag nicht."""
        self.assertTrue(bericht.prognose(frisch(), 2031, 3, heute=date(2031, 3, 12))["ohne_daten"])
        db = frisch()
        db.tag_setzen(date(2031, 3, 10), 0, 0, regeln.KRANK_IM_DIENST, "")
        self.assertTrue(bericht.prognose(db, 2031, 3, heute=date(2031, 3, 12))["ohne_daten"])
        db.tag_setzen(date(2031, 3, 11), 60, 0, "", "")
        self.assertFalse(bericht.prognose(db, 2031, 3, heute=date(2031, 3, 12))["ohne_daten"])

    def sechs_tage(self, ho_je_tag):
        """Abschnitt Mo–Sa 48 h (8:00 je Tag, n = 6), März 2031, heute Mo 24.03.; HO an den 19 Tagen Mo–Sa davor (Sa 01., 03.–08., 10.–15., 17.–22.).
        Samstage sind laut Regeln immer frei (kein Soll-Tag, Arbeit geht aufs Freizeitkonto), zählen aber in HO und Ist der Quote."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 48.0, "normal", "Mo,Di,Mi,Do,Fr,Sa"))
        for d in regeln.tage_im_zeitraum(date(2031, 3, 1), date(2031, 3, 22)):
            if d.weekday() < 6:
                db.tag_setzen(d, ho_je_tag, 0, "", "")
        return bericht.prognose(db, 2031, 3, heute=date(2031, 3, 24))

    def test_sechs_tage_letzte_kachel_rot_aber_reicht(self):
        """HO 19 × 600 = 11400; Rest 24.–28., 31.03. = 6 × 480 = 2880, gesamt 14280, Grenze 14280 × 80 // 100 = 11424.
        Kachel 5: KW 13 5 Soll-Tage × min(1, 5/6) = 4 1/6 Tage, KW 14 (31.03.) 5/6 Tag → 5 Tage = 2400, HO 11400 + 2880 − 2400 = 11880 > 11424: rot
        (83,19 %). Alles Büro: HO 11400 ≤ 11424, es reicht; die letzte Kachel taugt also nicht als Zeichen „reicht nicht“."""
        p = self.sechs_tage(600)
        self.assertEqual((p["rest_tage"], p["varianten"][5]["quote"], p["varianten"][5]["rot"], p["buero_reicht_nicht"]),
                         (6, fmt_prozent(11880 / 14280), True, False))

    def test_sechs_tage_auch_alles_buero_reicht_nicht(self):
        """HO 19 × 720 = 13680, gesamt 13680 + 2880 = 16560, Grenze 16560 × 80 // 100 = 13248: auch mit Büro an allen Rest-Tagen 13680 > 13248."""
        p = self.sechs_tage(720)
        self.assertEqual((p["varianten"][5]["rot"], p["buero_reicht_nicht"]), (True, True))

    def test_ohne_daten_reicht_buero(self):
        """Ohne Daten (h = 0) reicht Büro immer."""
        self.assertFalse(bericht.prognose(frisch(), 2031, 3, heute=date(2031, 2, 20))["buero_reicht_nicht"])


class PrognoseTempoAusDemJahr(unittest.TestCase):
    """Entscheidung der Leitung 17.12.2026 (A): Ohne gearbeiteten Tag im Monat nimmt „Automatisch“ den Anteil der Büro-Tage aus dem Jahr bis
    heute (mal die übliche Zahl der Arbeitstage je Woche im Monat); erst ohne gearbeiteten Tag im Jahr gilt ohne_daten (RATE_OHNE_DATEN).
    ende_offen = ohne_daten und keine Zahl von Hand: die eine Quelle für Anzeige und „Zu tun“ (B). Zählregeln unverändert."""
    MAERZ = date(2031, 3, 3)                                    # Mo; März ohne Eintrag

    @staticmethod
    def januar(db):
        """Mo 13. bis Fr 24.01.2031: 10 Tage je 8:00, Büro Mo und Di (4 Tage), sonst HO. Anteil Büro 4 / 10."""
        for d in regeln.tage_im_zeitraum(date(2031, 1, 13), date(2031, 1, 24)):
            if d.weekday() < 5:
                buero = d.weekday() < 2
                db.tag_setzen(d, 0 if buero else 480, 480 if buero else 0, "", "")
        return db

    def maerz(self, db):
        """Monats-Prognose März 2031, heute Mo 03.03."""
        return bericht.prognose(db, 2031, 3, heute=self.MAERZ)

    def test_monat_leer_tempo_aus_dem_jahr(self):
        """4 / 10 × 5 Arbeitstage = 2,0 Büro-Tage je Woche statt RATE_OHNE_DATEN; die Quote „Bei diesem Tempo“ ist damit keine Annahme mehr."""
        p = self.maerz(self.januar(frisch()))
        self.assertEqual((p["rate_auto"], p["ohne_daten"], p["ende_offen"]), (2.0, False, False))
        self.assertEqual(p["auto_quote"], p["varianten"][2]["quote"])

    def test_teilzeit_im_monat(self):
        """Anteil aus dem Vollzeit-Januar, Arbeitstage aus dem Teilzeit-Abschnitt des März (Mo–Mi): 0,4 × 3 = 1,2."""
        db = self.januar(frisch())
        db.abschnitt_speichern(Abschnitt(date(2031, 3, 1), date(2031, 12, 31), 18.0, "teilzeit", "Mo,Di,Mi"))
        self.assertEqual((self.maerz(db)["rate_auto"], self.maerz(db)["ohne_daten"]), (1.2, False))

    def test_nach_elternzeit(self):
        """Elternzeit im Februar dazwischen: das Tempo des Januar gilt im März weiter."""
        db = self.januar(frisch())
        db.abschnitt_speichern(Abschnitt(date(2031, 2, 1), date(2031, 2, 28), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.assertEqual(self.maerz(db)["rate_auto"], 2.0)

    def test_januar_ohne_daten(self):
        """Im Januar ohne Eintrag hat auch das Jahr noch keinen gearbeiteten Tag: ohne_daten und offen, RATE_OHNE_DATEN."""
        p = bericht.prognose(frisch(), 2031, 1, heute=date(2031, 1, 7))
        self.assertEqual((p["rate_auto"], p["ohne_daten"], p["ende_offen"]), (bericht.RATE_OHNE_DATEN, True, True))

    def test_jahreswechsel_heute_im_vorjahr(self):
        """Januar des nächsten Jahres, angesehen im Dezember: das Jahr bis heute ist leer (Daten nur im Vorjahr), kein Fehler, ohne Tempo."""
        p = bericht.prognose(self.januar(frisch()), 2032, 1, heute=date(2031, 12, 17))
        self.assertEqual((p["ohne_daten"], p["ende_offen"], p["rate_auto"]), (True, True, bericht.RATE_OHNE_DATEN))

    def test_nur_kuenftiger_eintrag(self):
        """Ein Eintrag nach heute (Mai) ist kein Tempo des Jahres bis heute."""
        db = frisch()
        db.tag_setzen(date(2031, 5, 5), 0, 480, "", "")
        self.assertEqual((self.maerz(db)["ohne_daten"], self.maerz(db)["ende_offen"]), (True, True))

    def test_vor_erfassungsbeginn(self):
        """Tage vor „Erfassung gültig ab“ (01.02.) zählen nirgends, also auch nicht als Tempo; nur Startwerte geben kein Tempo (nur Stunden, keine Tage)."""
        db = mit_startwerte(self.januar(frisch()), date(2031, 2, 1), ho_min=4800, dst_min=4800)
        self.assertEqual((self.maerz(db)["ohne_daten"], self.maerz(db)["ende_offen"]), (True, True))

    def test_von_hand_nie_offen(self):
        """Eine Zahl Büro-Tage von Hand ist eine echte Annahme: ende_offen falsch, ohne_daten bleibt (kein Tempo)."""
        db = frisch()
        db.meta_setzen(bericht.RATE_SCHLUESSEL["monat"], "2")
        p = self.maerz(db)
        self.assertEqual((p["ohne_daten"], p["ende_offen"], p["rate"]), (True, False, 2.0))

    def test_jahres_prognose_unveraendert(self):
        """Die Jahres-Prognose hat ihr Tempo schon aus dem Jahr: mit Januar-Daten wie bisher (4 / 10 × 5 = 2,0)."""
        p = bericht.prognose(self.januar(frisch()), 2031, heute=self.MAERZ)
        self.assertEqual((p["rate_auto"], p["ohne_daten"], p["ende_offen"]), (2.0, False, False))


WEG3 = "Mo:480,Di:360,Mi:240"                                   # Stunden je Tag Mo 8, Di 6, Mi 4 (Wochen-Soll 1080 = 18:00)


def teilzeit_je_tag(von, bis, tagesminuten=WEG3, stunden=18.0, tage="Mo,Di,Mi"):
    """Abschnitt Weg 3 (Stunden je Tag); gespeichert werden zusätzlich Wochenstunden = Summe / 60 und die Tage mit Minuten (R4)."""
    return Abschnitt(von, bis, stunden, "teilzeit", tage, tagesminuten=tagesminuten)


class TeilzeitJeTag(unittest.TestCase):
    """R4 (Festlegung 18.11., 22:30/22:31): drei gültige Wege. Weg 1 nur Wochenstunden (verteilt auf die Arbeitstage der Regeln am Tag),
    Weg 2 Tage ohne Stunden (Wochenstunden / Zahl der Tage), Weg 3 Stunden je Tag (Wochen-Soll = Summe).
    Kalender 2025: 01.09. Mo, 01.10. Mi (03.10. Fr Feiertag); 2031: 12.03. Mi; 2028: 29.02. Di = Faschingsdienstag (Ostern 16.04.)."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_eine_quelle_fuer_felder_und_lesen(self):
        """regeln übernimmt Lesefunktion und Steuerzeichen aus konfig (keine doppelte Logik); neue Felder haben Vorgaben,
        sodass alte Aufrufe Abschnitt(von, bis, ws, art, tage) und Tag(datum) gültig bleiben."""
        self.assertIs(regeln.tagesminuten_lesen, konfig.tagesminuten_lesen)
        self.assertIs(regeln.STEUERZEICHEN, konfig.STEUERZEICHEN)
        self.assertEqual(regeln.tagesminuten_lesen(WEG3), {"Mo": 480, "Di": 360, "Mi": 240})
        self.assertEqual(Abschnitt(date(2025, 9, 1), date(2025, 9, 30), 18.0, "teilzeit", "Mo,Di,Mi").tagesminuten, "")
        t = regeln.Tag(date(2025, 9, 1))
        self.assertEqual((t.kommen, t.gehen, t.pause), (-1, -1, 0))

    def test_weg3_stunden_je_tag_und_wochensoll(self):
        """Mo 8, Di 6, Mi 4: Soll 480/360/240, Do kein Arbeitstag (0). Wochen-Soll 480 + 360 + 240 = 1080. n = 3.
        September 2025: 5 Mo (1., 8., 15., 22., 29.), 5 Di (2., …, 30.), 4 Mi (3., …, 24.): 5 × 480 + 5 × 360 + 4 × 240 = 5160 = 86:00 an 14 Tagen."""
        a = [teilzeit_je_tag(date(2025, 9, 1), date(2025, 12, 31))]
        self.assertEqual([regeln.tagessoll_min(date(2025, 9, n), a) for n in (1, 2, 3, 4)], [480, 360, 240, 0])
        self.assertEqual([regeln.ist_soll_tag(date(2025, 9, n), frozenset(), a) for n in (1, 2, 3, 4)], [True, True, True, False])
        self.assertEqual((regeln.arbeitstage_am(date(2025, 9, 1), a[0]), regeln.arbeitstage_je_woche(date(2025, 9, 1), a)), (["Mo", "Di", "Mi"], 3))
        self.assertEqual(regeln.wochensoll_min(a[0]), 1080)
        s = regeln.summe([], frozenset(), a, date(2025, 9, 1), date(2025, 9, 30))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (14, 5160))

    def test_weg1_nur_wochenstunden_regeltage(self):
        """30 h ohne Tage, Regeln Mo–Fr: 1800 / 5 = 360 je Tag, n = 5, Wochen-Soll 1800. Oktober 2025: 23 Werktage ohne Fr 03.10. = 22 × 360 = 7920.
        Mit Regeln Mo–Do: 1800 / 4 = 450, Fr 10.10. ist kein Arbeitstag, n = 4."""
        a = [Abschnitt(date(2025, 10, 1), date(2025, 10, 31), 30.0, "teilzeit", "")]
        self.assertEqual((regeln.tagessoll_min(date(2025, 10, 1), a), regeln.arbeitstage_je_woche(date(2025, 10, 1), a), regeln.wochensoll_min(a[0])), (360, 5, 1800))
        self.assertEqual(regeln.arbeitstage_am(date(2025, 10, 1), a[0]), ["Mo", "Di", "Mi", "Do", "Fr"])
        s = regeln.summe([], frozenset(), a, date(2025, 10, 1), date(2025, 10, 31))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (22, 7920))
        konfig.setzen({"arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 32.0})
        self.assertEqual((regeln.tagessoll_min(date(2025, 10, 1), a), regeln.arbeitstage_je_woche(date(2025, 10, 1), a)), (450, 4))
        self.assertFalse(regeln.ist_soll_tag(date(2025, 10, 10), frozenset(), a))

    def test_weg1_folgt_regelaenderung(self):
        """30 h ohne Tage vom 01.06. bis 31.07.2025, Regeln ab 01.07. Mo–Do: Fr 27.06. und Mo 30.06. je 360 (n = 5), Fr 04.07. kein Soll, Mo 07.07. 450 (n = 4)."""
        a = [Abschnitt(date(2025, 6, 1), date(2025, 7, 31), 30.0, "teilzeit", "")]
        konfig.aendern({"arbeitstage": "Mo,Di,Mi,Do"}, "ab_datum", "2025-07-01")
        self.assertEqual([regeln.tagessoll_min(date(2025, 6, 27), a), regeln.tagessoll_min(date(2025, 6, 30), a), regeln.tagessoll_min(date(2025, 7, 7), a)], [360, 360, 450])
        self.assertEqual([regeln.arbeitstage_je_woche(date(2025, 6, 30), a), regeln.arbeitstage_je_woche(date(2025, 7, 7), a)], [5, 4])
        self.assertEqual([regeln.ist_soll_tag(date(2025, 6, 27), frozenset(), a), regeln.ist_soll_tag(date(2025, 7, 4), frozenset(), a)], [True, False])

    def test_weg2_tage_ohne_stunden(self):
        """Prüfdatensatz Juli 2023: 21 h Mo, Di, Mi = 1260 / 3 = 420; 5 Mo + 4 Di + 4 Mi = 13 Tage × 420 = 5460 = 91:00 (unverändert)."""
        a = [Abschnitt(date(2023, 7, 1), date(2023, 12, 31), 21.0, "elternteilzeit", "Mo,Di,Mi")]
        self.assertEqual((regeln.tagessoll_min(date(2023, 7, 3), a), regeln.wochensoll_min(a[0]), regeln.arbeitstage_je_woche(date(2023, 7, 3), a)), (420, 1260, 3))
        s = regeln.summe([], frozenset(), a, date(2023, 7, 1), date(2023, 7, 31))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (13, 5460))
        # 37,5 h Mo–Fr: 2250 / 5 = 450 je Tag, Wochen-Soll round(37,5 × 60) = 2250
        b = Abschnitt(date(2023, 7, 1), date(2023, 12, 31), 37.5, "teilzeit", "Mo,Di,Mi,Do,Fr")
        self.assertEqual((regeln.tagessoll_min(date(2023, 7, 3), [b]), regeln.wochensoll_min(b)), (450, 2250))

    def test_null_stunden_aus_sync_kein_arbeitstag(self):
        """0 Minuten an einem Tag (nur über Synchronisierung oder Sicherung möglich): Mo:480,Di:0 → Di kein Arbeitstag, n = 1, Wochen-Soll 480."""
        a = [teilzeit_je_tag(date(2025, 9, 1), date(2025, 9, 30), "Mo:480,Di:0", 8.0, "Mo,Di")]
        self.assertEqual((regeln.ist_soll_tag(date(2025, 9, 2), frozenset(), a), regeln.tagessoll_min(date(2025, 9, 2), a)), (False, 0))
        self.assertEqual((regeln.arbeitstage_am(date(2025, 9, 2), a[0]), regeln.arbeitstage_je_woche(date(2025, 9, 2), a), regeln.wochensoll_min(a[0])), (["Mo"], 1, 480))

    def test_fasching_schaltjahr_2028(self):
        """Faschingsdienstag Di 29.02.2028 (Ostern 16.04.2028 − 47 Tage): Weg 3 mit Di 6 h → min(360, 240) = 240; mit Di 3 h → 180. Di 07.03.2028: 360."""
        a = [teilzeit_je_tag(date(2028, 1, 1), date(2028, 12, 31), "Mo:480,Di:360", 14.0, "Mo,Di")]
        self.assertEqual((regeln.tagessoll_min(date(2028, 2, 29), a), regeln.tagessoll_min(date(2028, 3, 7), a)), (240, 360))
        b = [teilzeit_je_tag(date(2028, 1, 1), date(2028, 12, 31), "Mo:480,Di:180", 11.0, "Mo,Di")]
        self.assertEqual(regeln.tagessoll_min(date(2028, 2, 29), b), 180)

    def test_feiertag_im_abschnitt(self):
        """Weg 1 (30 h): Fr 03.10.2025 (Tag der Dt. Einheit) hat kein Soll, auch nicht fürs Gleitzeit-Konto."""
        a = [Abschnitt(date(2025, 10, 1), date(2025, 10, 31), 30.0, "teilzeit", "")]
        self.assertEqual((regeln.ist_soll_tag(date(2025, 10, 3), frozenset(), a), woche.soll_tag(date(2025, 10, 3), None, frozenset(), a)), (False, 0))

    def test_jahreswechsel_im_abschnitt(self):
        """Weg 3 vom 01.12.2031 bis 31.01.2032: Mo 29.12. 480, Di 30.12. 360, Mi 31.12. 0 (Silvester), Mo 05.01.2032 480, Di 06.01. 0 (Feiertag), Mi 07.01. 240.
        KW 1/2032 (29.12.2031–04.01.2032; Do 01.01. Neujahr, Do/Fr kein Arbeitstag): 480 + 360 = 840."""
        a = [teilzeit_je_tag(date(2031, 12, 1), date(2032, 1, 31))]
        tage = [date(2031, 12, 29), date(2031, 12, 30), date(2031, 12, 31), date(2032, 1, 5), date(2032, 1, 6), date(2032, 1, 7)]
        self.assertEqual([woche.soll_tag(d, None, frozenset(), a) for d in tage], [480, 360, 0, 480, 0, 240])
        self.assertEqual(regeln.summe([], frozenset(), a, date(2031, 12, 29), date(2032, 1, 4))["soll_min"], 840)

    def test_wechsel_vollzeit_teilzeit_mitten_in_der_woche(self):
        """Vollzeit bis Mi 12.03.2031, ab Do 13.03. Weg 3 (Mo 8, Di 6, Mi 4): KW 11 Soll 10., 11., 12. je 480 = 1440, Do und Fr 0."""
        db = frisch()
        db.abschnitt_speichern(teilzeit_je_tag(date(2031, 3, 13), date(2031, 12, 31)))
        self.assertEqual(bericht.woche(db, 2031, 11)["soll_woche_min"], 1440)
        self.assertEqual(regeln.summe([], frozenset(), db.abschnitte(), date(2031, 3, 10), date(2031, 3, 16))["soll_min"], 1440)

    def test_urlaub_an_kurzem_tag(self):
        """Urlaub Mi 03.09.2025 (Soll 240): Soll September 5160 − 240 = 4920, Urlaubstage 1 (Zählregel Werktag), Gleitzeit des Tages 0."""
        a = [teilzeit_je_tag(date(2025, 9, 1), date(2025, 12, 31))]
        t = regeln.Tag(date(2025, 9, 3), art="urlaub")
        s = regeln.summe([t], frozenset(), a, date(2025, 9, 1), date(2025, 9, 30))
        self.assertEqual((s["soll_min"], s["urlaub"], woche.saldo_tag(t.datum, t, frozenset(), a)), (4920, 1, 0))

    def test_krank_im_dienst_an_kurzem_tag(self):
        """Krank im Dienst Mi 03.09.2025 (Soll 240), HO 60: aufgefüllt 240 − 60 = 180, Saldo 60 + 180 − 240 = 0."""
        a = [teilzeit_je_tag(date(2025, 9, 1), date(2025, 12, 31))]
        t = regeln.Tag(date(2025, 9, 3), ho=60, art=regeln.KRANK_IM_DIENST)
        self.assertEqual((regeln.aufgefuellt_min(t.datum, t, frozenset(), a), woche.saldo_tag(t.datum, t, frozenset(), a)), (180, 0))

    def test_mitternacht_kurzer_tag(self):
        """Di 02.09.2025 (Soll 360), Kommen 20:00, Gehen 26:00: Spanne 6:00, Pause erst über 6 Stunden → 0, Arbeit 360, Saldo am Di 0."""
        d = date(2025, 9, 2)
        a = [teilzeit_je_tag(date(2025, 9, 1), date(2025, 12, 31))]
        self.assertEqual(regeln.arbeitszeit(1200, 1560, None, d), (0, 360))
        t = regeln.Tag(d, ho=360, kommen=1200, gehen=1560, pause=0)
        self.assertEqual(woche.saldo_tag(d, t, frozenset(), a), 0)

    def test_alte_abschnitte_rechnen_wie_bisher(self):
        """Abschnitte des Prüfdatensatzes unverändert: Elternzeit 0 h kein Soll, Elternteilzeit 21 h Mo–Mi 420, Do kein Arbeitstag.
        Ausnahme mit Absicht (rechenkern.md R4): 30 h ohne Tage aus einer Sicherung ergab früher Soll 0, jetzt Weg 1 mit 1800 / 5 = 360."""
        a = [Abschnitt(date.fromisoformat(v), date.fromisoformat(b), ws, art, tage) for v, b, ws, art, tage in pruefdaten.ABSCHNITTE]
        self.assertEqual([regeln.tagessoll_min(date(2023, 7, 3), a), regeln.ist_soll_tag(date(2023, 6, 5), frozenset(), a), regeln.ist_soll_tag(date(2023, 7, 6), frozenset(), a)], [420, False, False])
        alt = [Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 30.0, "teilzeit", "")]
        self.assertEqual((regeln.ist_soll_tag(date(2031, 3, 12), frozenset(), alt), regeln.tagessoll_min(date(2031, 3, 12), alt)), (True, 360))


class PrognoseTeilzeitJeTag(unittest.TestCase):
    """R7-Haken: n(d) = Arbeitstage je Woche laut R4 (Weg 3: Tage mit Stunden, Weg 1: Tage der Regeln), Minuten mit dem Tagessoll der Rest-Tage.
    März 2031: 01. Sa, Mo 3., 10., 17., 24., 31.; kein Feiertag. Heute 20.02.2031, ohne Daten: rate_auto 1,0."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_teilzeit_je_tag_n_tage(self):
        """Weg 3 Mo 8, Di 6, Mi 4: Rest 5 Mo + 4 Di + 4 Mi = 13 Tage, g = 2400 + 1440 + 960 = 4800. n = 3, r = 1: je Tag 1/3.
        KW 10–13 je 3 × 1/3 = 1 Tag × (480 + 360 + 240) / 3 = 360; KW 14 (Mo 31.03.) 1/3 × 480 = 160 → 1600 = 26:40, 4 1/3 → 4 Tage.
        HO 4800 − 1600 = 3200 → 66,67 %. Kachel 3: jeder Rest-Tag Büro (min(1, 3/3)) → HO 0. Übliches Tagessoll 480 (5 Mo)."""
        db = frisch()
        db.abschnitt_speichern(teilzeit_je_tag(date(2031, 1, 1), date(2031, 12, 31)))
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 2, 20))
        self.assertEqual((p["rest_tage"], p["geplant"], p["rate_auto"], p["ohne_daten"]), (13, fmt_hhmm(4800), 1.0, True))
        self.assertEqual((p["buero"], p["buero_tage"], p["quote_ende"], p["tag_laenge"]), (fmt_hhmm(1600), 4, fmt_prozent(3200 / 4800), fmt_hhmm(480)))
        self.assertEqual(p["varianten"][3]["quote"], fmt_prozent(0 / 4800))

    def test_weg1_n_aus_den_regeln(self):
        """Weg 1, 32 h ohne Tage, Regeln Mo–Do: 1920 / 4 = 480 je Tag, n = 4. Rest 5 Mo + 4 Di + 4 Mi + 4 Do = 17 Tage, g = 8160.
        r = 1: je Tag 1/4 × 480 = 120 → 17 × 120 = 2040 = 34:00, HO 6120 → 75,00 % (vor R4: Soll 0, keine Prognose)."""
        konfig.setzen({"arbeitstage": "Mo,Di,Mi,Do", "wochenstunden": 32.0})
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 32.0, "teilzeit", ""))
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 2, 20))
        self.assertEqual((p["rest_tage"], p["geplant"], p["buero"], p["quote_ende"]), (17, fmt_hhmm(8160), fmt_hhmm(2040), fmt_prozent(6120 / 8160)))


class EigeneFeiertage(unittest.TestCase):
    """R4b (Festlegung 19.11., 00:31): jährliche eigene Feiertage (Regel feiertage_eigen) und abgewählte (feiertage_aus) wirken in feiertage._freie
    wie gesetzliche; einmalige stehen mit Namen in jahr.eigene_frei. Kalender 2027: 01.01. Fr, Ostern 28.03. (Himmelfahrt Do 06.05.,
    Pfingstmontag 17.05., Fronleichnam Do 27.05.), 01.05. Sa; 2026: Fronleichnam Do 04.06.; 30.12.2026 Mi, 30.12.2027 Do."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_eigener_gleich_gesetzlich_fehler(self):
        """M10: „01-06“ ist in Bayern Heilige Drei Könige: Fehler mit Datum und Name. Nach Abwahl erlaubt, in Berlin (kein Feiertag am 06.01.)
        erlaubt, ein gewöhnlicher Tag (02.01.) erlaubt. „08-15“ nur mit Mariä Himmelfahrt in Bayern doppelt. Bewegliche Feiertage zählen nicht:
        „05-06“ (2027 Christi Himmelfahrt, 2028 nicht) ist erlaubt, auch über den Jahreswechsel 2027/2028; der 29.02. ist nie gesetzlich frei."""
        by = {"bundesland": "BY", "feiertage_aus": [], "himmelfahrt_frei": False}
        with self.assertRaisesRegex(ValueError, r"^Am 06\.01\. ist schon ein Feiertag \(Heilige Drei Könige\)$"):
            feiertage.eigene_pruefen({**by, "feiertage_eigen": [["01-02", "Brückentag"], ["01-06", "Dreikönig"]]}, 2027)
        with self.assertRaisesRegex(ValueError, r"^Am 25\.12\. ist schon ein Feiertag \(1\. Weihnachtstag\)$"):
            feiertage.eigene_pruefen({**by, "bundesland": "BE", "feiertage_eigen": [["12-25", "x"]]}, 2027)
        with self.assertRaisesRegex(ValueError, r"Mariä Himmelfahrt"):
            feiertage.eigene_pruefen({**by, "himmelfahrt_frei": True, "feiertage_eigen": [["08-15", "x"]]}, 2027)
        for erlaubt in ({**by, "feiertage_eigen": [["01-06", "Dreikönig"]], "feiertage_aus": ["Heilige Drei Könige"]},
                        {**by, "bundesland": "BE", "feiertage_eigen": [["01-06", "Dreikönig"]]},
                        {**by, "feiertage_eigen": [["08-15", "x"], ["05-06", "y"], ["02-29", "Schalttag"]]},
                        {**by, "feiertage_eigen": []}):
            with self.subTest(erlaubt=erlaubt):
                feiertage.eigene_pruefen(erlaubt, 2027)

    def test_wiederkehrend_29_02(self):
        """„02-29“ jährlich: Di 29.02.2028 frei (auch Faschingsdienstag: frei geht vor, Soll 0); 2027 und 2029 kein freier Tag im Februar, kein Fehler."""
        konfig.setzen({"feiertage_eigen": [["02-29", "Schalttag"]]})
        self.assertEqual((feiertage.freie_tage(2028)[date(2028, 2, 29)], feiertage.feiertage(2028)[date(2028, 2, 29)]), ("Schalttag", "Schalttag"))
        self.assertEqual((regeln.ist_soll_tag(date(2028, 2, 29), frozenset(), []), woche.soll_tag(date(2028, 2, 29), None, frozenset(), [])), (False, 0))
        self.assertEqual([d for j in (2027, 2029) for d in feiertage.freie_tage(j) if d.month == 2], [])
        self.assertFalse(feiertage.ist_frei(date(2029, 3, 1)))

    def test_tag_auf_wochenende(self):
        """„05-22 Stadtfest“ (Sa 22.05.2027): Soll Mai unverändert 21 Werktage − 3 Feiertage = 18 Tage, Name im Monat."""
        konfig.setzen({"feiertage_eigen": [["05-22", "Stadtfest"]]})
        s = regeln.summe([], frozenset(), [], date(2027, 5, 1), date(2027, 5, 31))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (18, 8640))
        self.assertEqual(bericht.monat(frisch(), 2027, 5)["tage"][21]["feiertag"], "Stadtfest")

    def test_abgewaehlt_urlaub_soll_prognose(self):
        """Fronleichnam abgewählt ab 2027: Do 27.05.2027 Werktag (Soll 480, Urlaub zählt 1), Do 04.06.2026 bleibt frei.
        Mai 2027: 18 + 1 = 19 Soll-Tage = 9120; mit Urlaub am 27.05. Soll 8640. Prognose heute Mo 03.05.2027, ohne Daten, r = 1:
        KW 18 4 × 0,2 = 0,8; KW 19 1,0; KW 20 (ohne Pfingstmontag) 0,8; KW 21 mit dem 27.05. 1,0; KW 22 (31.05.) 0,2 → 3,8 Tage = 1824, HO 7296 → 80,00 %."""
        konfig.aendern({"feiertage_aus": ["Fronleichnam"]}, "ab_datum_folgend", "2027-01-01")
        self.assertEqual((feiertage.ist_frei(date(2027, 5, 27)), feiertage.ist_frei(date(2026, 6, 4))), (False, True))
        s = regeln.summe([], frozenset(), [], date(2027, 5, 1), date(2027, 5, 31))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (19, 9120))
        u = regeln.summe([regeln.Tag(date(2027, 5, 27), art="urlaub")], frozenset(), [], date(2027, 5, 1), date(2027, 5, 31))
        self.assertEqual((u["urlaub"], u["soll_min"]), (1, 8640))
        p = bericht.prognose(frisch(), 2027, 5, heute=date(2027, 5, 3))
        self.assertEqual((p["rest_tage"], p["buero"], p["quote_ende"]), (19, fmt_hhmm(1824), fmt_prozent(7296 / 9120)))

    def test_gueltig_ab_ueber_jahreswechsel(self):
        """„12-30 Betriebsruhe“ ab 2027: Mi 30.12.2026 Arbeitstag, Do 30.12.2027 frei. Dezember 2027: 23 Werktage ohne 24. und 31. (frei)
        und ohne 30. = 20 Tage = 9600. Jahresprognose 2027, heute Mi 29.12.: nur der 29. ist Rest-Tag (480).
        Randwoche KW 52/2027 (Mo 27.12.–So 02.01.) ohne Daten, r = 1: Ziel Mo 27., Di 28., Mi 29. je 0,2 = 0,6 (30. eigener Tag, 31. frei),
        auf den einen Rest-Tag 0,6 × 480 = 288 = 04:48 (wäre der 30. Arbeitstag: 0,8 × 480 = 384). HO 480 − 288 = 192 von 480 = 40,00 %.
        Januar 2028, heute 29.12.2027: 01.01. Sa, aus KW 52 liegen nur Sa 01. und So 02. im Zeitraum, Beitrag 0 (27.–30.12. liegen davor).
        Soll-Tage: 21 Werktage (03.–07., 10.–14., 17.–21., 24.–28., 31.) ohne Do 06.01. = 20 = 9600. Ziel KW 1 4 × 0,2 = 0,8,
        KW 2–4 je 1,0, Mo 31.01. 0,2 → 4,0 Tage = 1920 = 32:00; HO 9600 − 1920 = 7680 von 9600 = 80,00 %."""
        konfig.aendern({"feiertage_eigen": [["12-30", "Betriebsruhe"]]}, "ab_datum_folgend", "2027-01-01")
        self.assertEqual((feiertage.ist_frei(date(2026, 12, 30)), feiertage.ist_frei(date(2027, 12, 30))), (False, True))
        s = regeln.summe([], frozenset(), [], date(2027, 12, 1), date(2027, 12, 31))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (20, 9600))
        p = bericht.prognose(frisch(), 2027, heute=date(2027, 12, 29))
        self.assertEqual((p["rest_tage"], p["geplant"], p["buero"], p["quote_ende"]), (1, fmt_hhmm(480), fmt_hhmm(288), fmt_prozent(192 / 480)))
        p = bericht.prognose(frisch(), 2028, 1, heute=date(2027, 12, 29))
        self.assertEqual((p["rest_tage"], p["geplant"], p["buero"], p["quote_ende"]), (20, fmt_hhmm(9600), fmt_hhmm(1920), fmt_prozent(7680 / 9600)))

    def test_gilt_auch_in_spaeteren_regel_versionen(self):
        """Spätere Versionen (Wochenstunden 38 ab 01.07.2027, eigener Tag „11-11“ ab 01.09.2027) übernehmen „12-30“ ab 2027:
        30.12.2027 frei, Do 11.11.2027 wieder Arbeitstag (überschrieben), die 38 h bleiben (2280 / 5 = 456 je Tag)."""
        konfig.aendern({"wochenstunden": 38.0}, "ab_datum", "2027-07-01")
        konfig.aendern({"feiertage_eigen": [["11-11", "Martini"]]}, "ab_datum", "2027-09-01")
        konfig.aendern({"feiertage_eigen": [["12-30", "Betriebsruhe"]]}, "ab_datum_folgend", "2027-01-01")
        self.assertEqual((feiertage.ist_frei(date(2027, 12, 30)), feiertage.ist_frei(date(2027, 11, 11))), (True, False))
        self.assertEqual(regeln.tagessoll_min(date(2027, 7, 1), []), 456)

    def test_teilzeit_abschnitt_und_abgewaehlter_feiertag(self):
        """Fronleichnam abgewählt, Teilzeit Mo–Mi 2027: Do 27.05. bleibt ohne Soll (kein Arbeitstag), Mi 26.05. 480; Urlaub am 27.05. zählt 1 (Werktag)."""
        konfig.aendern({"feiertage_aus": ["Fronleichnam"]}, "ab_datum_folgend", "2027-01-01")
        a = [Abschnitt(date(2027, 1, 1), date(2027, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi")]
        self.assertEqual((regeln.ist_soll_tag(date(2027, 5, 27), frozenset(), a), woche.soll_tag(date(2027, 5, 26), None, frozenset(), a)), (False, 480))
        u = regeln.summe([regeln.Tag(date(2027, 5, 27), art="urlaub")], frozenset(), a, date(2027, 5, 27), date(2027, 5, 27))
        self.assertEqual(u["urlaub"], 1)

    def test_einmalig_mit_namen(self):
        """Einmalige Tage mit Namen: Mo 14.06.2027 „Umzug“, Di 15.06. ohne Namen (alte Daten) „Eigener freier Tag“, beide frei ohne Soll.
        Auf einem gesetzlichen Feiertag (Pfingstmontag 17.05.2027) gewinnt der gesetzliche Name."""
        db = frisch()
        db.jahr_setzen(2027, 30, [date(2027, 6, 14), date(2027, 6, 15), date(2027, 5, 17)], namen={date(2027, 6, 14): "Umzug", date(2027, 5, 17): "Ausflug"})
        juni = bericht.monat(db, 2027, 6)["tage"]
        self.assertEqual([(juni[n]["feiertag"], juni[n]["frei"], juni[n]["soll"]) for n in (13, 14, 15)],
                         [("Umzug", True, False), (bericht.EIGENER_FREIER_TAG, True, False), ("", False, True)])
        self.assertEqual(bericht.monat(db, 2027, 5)["tage"][16]["feiertag"], "Pfingstmontag")
        self.assertEqual(bericht.EIGENER_FREIER_TAG, "Eigener freier Tag")

    def test_krank_im_dienst_an_eigenem_feiertag(self):
        """R3 × R4b: „03-12“ jährlich, Mi 12.03.2031 Krank im Dienst: kein Soll, keine Auffüllung, Saldo 0."""
        konfig.setzen({"feiertage_eigen": [["03-12", "Stadtfest"]]})
        t = regeln.Tag(date(2031, 3, 12), art=regeln.KRANK_IM_DIENST)
        self.assertEqual((regeln.aufgefuellt_min(t.datum, t, frozenset(), []), woche.saldo_tag(t.datum, t, frozenset(), [])), (0, 0))


class SonderurlaubUndKindKrank(unittest.TestCase):
    """R5 (Festlegung 18.11., 23:52): ganze Tage „Sonderurlaub“ (sonderurlaub_tag) und „Kind krank“ (kind_krank) gelten als erfüllt wie Urlaub,
    ohne Abzug vom Urlaub, mit eigenem Zähler nur an Arbeitstagen laut Abschnitt; Kind krank mit Jahreslimit kind_krank_max (Vorgabe 10).
    Juni 2025: 21 Werktage (02.–06., 09.–13., 16.–20., 23.–27., 30.) ohne Pfingstmontag 09.06. und Fronleichnam 19.06. = 19 Soll-Tage."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_arten_und_listen(self):
        """Sichtbare Namen; beide ohne Soll (ABWESEND, ENTFALLEN). Gleittag bleibt in ABWESEND, aber nicht in ENTFALLEN (Soll bleibt fürs Konto)."""
        self.assertEqual((regeln.ARTEN["sonderurlaub_tag"], regeln.ARTEN["kind_krank"]), ("Sonderurlaub", "Kind krank"))
        for art in ("sonderurlaub_tag", "kind_krank"):
            self.assertIn(art, regeln.ABWESEND)
            self.assertIn(art, woche.ENTFALLEN)
        self.assertEqual(("gleittag" in regeln.ABWESEND, "gleittag" in woche.ENTFALLEN), (True, False))

    def test_zaehlt_wie_urlaub_ohne_abzug(self):
        """Urlaub Fr 13.06., Kind krank Mo 23.06., Sonderurlaub Di 24.06.2025: Soll (19 − 3) × 480 = 7680; Urlaub 1, Kind krank 1, Sonderurlaub 1, kein Kranktag.
        Urlaubsstand: Rest 30 − 1 = 29 (nur der Urlaub zählt), Kind krank 1 von 15 (§ 45 Abs. 2a SGB V, N5), Rest 14. Homeoffice-Übersicht mit beiden Zählern."""
        db = frisch()
        db.tag_setzen(date(2025, 6, 13), 0, 0, "urlaub", "")
        db.tag_setzen(date(2025, 6, 23), 0, 0, "kind_krank", "")
        db.tag_setzen(date(2025, 6, 24), 0, 0, "sonderurlaub_tag", "")
        s = regeln.summe(db.tage(2025), frozenset(), [], date(2025, 6, 1), date(2025, 6, 30))
        self.assertEqual((s["soll_tage"], s["soll_min"], s["urlaub"], s["kind_krank"], s["sonderurlaub"], s["krank"]), (19, 7680, 1, 1, 1, 0))
        u = bericht.urlaub_stand(db, 2025)
        self.assertEqual((u["genommen"], u["rest"], u["sonderurlaub"], u["kind_krank"], u["kind_krank_max"], u["kind_krank_rest"]), (1, 29.0, 1, 1, 15, 14))
        st = bericht.steuer(db, 2025)
        self.assertEqual((st["sonderurlaub"], st["kind_krank"], st["krank"]), (1, 1, 0))
        self.assertEqual(bericht.krank(db, 2025)["liste"], [])

    def test_gleitzeit_ohne_minus(self):
        """Beide Arten: Soll 0, Saldo 0. Mit Minuten aus der Synchronisierung (HO 120) wie Urlaub mit Minuten: Saldo +120, der Tag zählt weiter."""
        d = date(2025, 6, 23)
        for art in ("kind_krank", "sonderurlaub_tag"):
            t = regeln.Tag(d, art=art)
            self.assertEqual((woche.soll_tag(d, t, frozenset(), []), woche.saldo_tag(d, t, frozenset(), [])), (0, 0), art)
        t = regeln.Tag(d, ho=120, art="kind_krank")
        s = regeln.summe([t], frozenset(), [], d, d)
        self.assertEqual((woche.saldo_tag(d, t, frozenset(), []), s["ho_min"], s["kind_krank"], s["soll_min"]), (120, 120, 1, 0))

    def test_ueber_sync_an_freiem_tag_nicht_gezaehlt(self):
        """Teilzeit Mo–Mi ab 01.09.2025: Kind krank Do 04.09. und Sa 06.09. zählen nicht, Sonderurlaub Mi 03.09. zählt.
        Vollzeit: Kind krank am Feiertag Fr 03.10.2025 zählt nicht."""
        a = [Abschnitt(date(2025, 9, 1), date(2025, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi")]
        tage = [regeln.Tag(date(2025, 9, 4), art="kind_krank"), regeln.Tag(date(2025, 9, 6), art="kind_krank"), regeln.Tag(date(2025, 9, 3), art="sonderurlaub_tag")]
        s = regeln.summe(tage, frozenset(), a, date(2025, 9, 1), date(2025, 9, 30))
        self.assertEqual((s["kind_krank"], s["sonderurlaub"]), (0, 1))
        f = regeln.summe([regeln.Tag(date(2025, 10, 3), art="kind_krank")], frozenset(), [], date(2025, 10, 1), date(2025, 10, 31))
        self.assertEqual(f["kind_krank"], 0)

    def test_jahreswechsel_zaehler_getrennt(self):
        """Kind krank Do 30.12.2027, Fr 31.12.2027 (Silvester frei, zählt nicht), Mo 03.01.2028: je Kalenderjahr 1."""
        tage = [regeln.Tag(date(2027, 12, 30), art="kind_krank"), regeln.Tag(date(2027, 12, 31), art="kind_krank"), regeln.Tag(date(2028, 1, 3), art="kind_krank")]
        z = [regeln.summe(tage, frozenset(), [], date(j, 1, 1), date(j, 12, 31))["kind_krank"] for j in (2027, 2028)]
        self.assertEqual(z, [1, 1])

    def test_schaltjahr_29_februar_zaehlt(self):
        """Kind krank Di 29.02.2028 (Faschingsdienstag ist Arbeitstag, Soll 240): zählt 1. Februar 2028: 21 Soll-Tage,
        Soll ohne den Tag 20 × 480 = 9600 (sonst 9600 + 240 = 9840)."""
        s = regeln.summe([regeln.Tag(date(2028, 2, 29), art="kind_krank")], frozenset(), [], date(2028, 2, 1), date(2028, 2, 29))
        self.assertEqual((s["kind_krank"], s["soll_tage"], s["soll_min"]), (1, 21, 9600))

    def test_limit_aus_regeln_je_jahr(self):
        """Eigene Werte 15 ab 01.01.2026 und 10 ab 01.01.2027; davor folgt das leere Profil dem Gesetz (N5): 2025 → 15, 2026 → 15, 2027 → 10."""
        konfig.aendern({"kind_krank_max": 15}, "ab_datum", "2026-01-01")
        konfig.aendern({"kind_krank_max": 10}, "ab_datum", "2027-01-01")
        self.assertEqual([regeln.kind_krank_max(j) for j in (2025, 2026, 2027)], [15, 15, 10])

    def test_limit_null_rest_nie_negativ(self):
        """Limit 0 und ein Tag (über die Synchronisierung gekommen): Rest max(0, 0 − 1) = 0."""
        konfig.setzen({"kind_krank_max": 0})
        db = frisch()
        db.tag_setzen(date(2025, 6, 23), 0, 0, "kind_krank", "")
        u = bericht.urlaub_stand(db, 2025)
        self.assertEqual((u["kind_krank"], u["kind_krank_max"], u["kind_krank_rest"]), (1, 0, 0))

    def test_notiz_ueberfluessig(self):
        """Anmerkungen, die nur die Art wiederholen, werden nicht gespeichert (Festlegung K1: Wörter der sichtbaren Namen). Ohne Vermerk (seit 26.11.2026)
        ist „Dienstreise“ oder „Fortbildung“ an einem Arbeitstag die einzige Angabe und bleibt."""
        for art, text in (("kind_krank", "Kind krank"), ("kind_krank", "Kinderkrankentag 23.06."), ("sonderurlaub_tag", "Sonderurlaub Juni")):
            self.assertTrue(notiz.ueberfluessig(art, text), text)
        self.assertFalse(notiz.ueberfluessig("sonderurlaub_tag", "Sonderurlaub Hochzeit"))
        for text in ("Dienstreise", "Außentermin", "Fortbildung 12.11.", "Dienstreise Berlin"):
            self.assertFalse(notiz.ueberfluessig("", text), text)

    def test_notiz_freizeitausgleich_ueberfluessig(self):
        """Entscheidung 20.11.2026: Freizeitausgleich wie Urlaub; die Notiz „Freizeitausgleich“ (auch mit Monat oder Datum) fällt weg, ein eigener Grund bleibt."""
        for text in ("Freizeitausgleich", "freizeitausgleich November", "FZA 03.11.", "Freizeit"):
            self.assertTrue(notiz.ueberfluessig("freizeit", text), text)
        self.assertFalse(notiz.ueberfluessig("freizeit", "Freizeitausgleich Umzug"))
        self.assertFalse(notiz.ueberfluessig("", "Fortbildung"))
        self.assertFalse(notiz.ueberfluessig("urlaub", "Urlaub Dienstreise"))

    def test_planung_sonderurlaub(self):
        """Planung Mo 10.–Fr 14.03.2031 bei Teilzeit Mo–Mi: Sonderurlaub nur an Arbeitstagen (3 Tage), ohne Limit (keine Jahreszeile);
        Urlaub weiter nach der Zählregel Werktag (5 Tage). Mo–Mi zweier Wochen ist ein Zeitraum (Do/Fr kein Arbeitstag). Kind krank ist nicht planbar."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi"))
        heute = date(2031, 3, 1)
        v = planung.vorschau(db, "sonderurlaub_tag", date(2031, 3, 10), date(2031, 3, 14), heute=heute)
        self.assertEqual((v["neu"], v["titel"], v["jahre"], v["gesperrt"]), (["2031-03-10", "2031-03-11", "2031-03-12"], "Sonderurlaub", [], False))
        self.assertEqual(len(planung.vorschau(db, "urlaub", date(2031, 3, 10), date(2031, 3, 14), heute=heute)["neu"]), 5)
        for d in (10, 11, 12, 17, 18, 19):
            db.tag_setzen(date(2031, 3, d), 0, 0, "sonderurlaub_tag", "")
        self.assertEqual([(z["von"], z["bis"], z["tage"]) for z in planung.zeitraeume(db, heute=heute)], [("2031-03-10", "2031-03-19", 6)])
        with self.assertRaises(planung.PlanFehler):
            planung.vorschau(db, "kind_krank", date(2031, 3, 10), date(2031, 3, 14), heute=heute)

    def test_nur_an_arbeitstagen_eingabe(self):
        """Eingabe nur an Arbeitstagen laut Abschnitt: Sa 06.02.2027, Do 04.03.2027 bei Teilzeit Mo–Mi, Mo 07.06.2027 in Elternzeit 0 h abgelehnt;
        Mi 03.03.2027 bei Teilzeit Mo–Mi angenommen. 0 Minuten sind der gültige Fall (ganzer Tag). Urlaub prüft sie seit dem Fund vom 19.11.2026
        nach der Zählregel Werktag: Do 04.03.2027 (Werktag, kein Arbeitstag der Teilzeit) geht durch, Sa 06.02.2027 nicht."""
        a = [Abschnitt(date(2027, 3, 1), date(2027, 3, 31), 24.0, "teilzeit", "Mo,Di,Mi"), Abschnitt(date(2027, 6, 1), date(2027, 6, 30), 0.0, "elternzeit", "")]
        for art, name in (("sonderurlaub_tag", "Sonderurlaub"), ("kind_krank", "Kind krank")):
            for d in (date(2027, 2, 6), date(2027, 3, 4), date(2027, 6, 7)):
                with self.assertRaisesRegex(ValueError, f"^{name} nur an Arbeitstagen$"):
                    regeln.ganzen_tag_pruefen(d, art, 0, frozenset(), a, {})
            regeln.ganzen_tag_pruefen(date(2027, 3, 3), art, 0, frozenset(), a, {})
        regeln.ganzen_tag_pruefen(date(2027, 3, 4), "urlaub", 480, frozenset(), a, {})
        with self.assertRaisesRegex(ValueError, "^Erholungsurlaub nur an Werktagen"):
            regeln.ganzen_tag_pruefen(date(2027, 2, 6), "urlaub", 480, frozenset(), a, {})

    def test_feiertag_fehler(self):
        """Feiertag Fr 01.01.2027 (Neujahr), Do 06.01.2028 (Heilige Drei Könige) und eigener freier Tag Mo 01.02.2027: kein Arbeitstag, Fehler."""
        for d, eigene in ((date(2027, 1, 1), frozenset()), (date(2028, 1, 6), frozenset()), (date(2027, 2, 1), frozenset({date(2027, 2, 1)}))):
            with self.assertRaisesRegex(ValueError, "^Kind krank nur an Arbeitstagen$"):
                regeln.ganzen_tag_pruefen(d, "kind_krank", 0, eigene, [], {})

    def test_mit_minuten_fehler(self):
        """Ganzer Tag: 1 Minute, 480 und Kommen 20:00 / Gehen 26:00 über Mitternacht (1560 − 1200 = 360) werden abgelehnt;
        Di 29.02.2028 (Schaltjahr, Faschingsdienstag ist Arbeitstag) mit 0 Minuten geht."""
        for minuten in (1, 480, 26 * 60 - 20 * 60):
            for art, name in (("sonderurlaub_tag", "Sonderurlaub"), ("kind_krank", "Kind krank")):
                with self.assertRaisesRegex(ValueError, f"^{name} ist ein ganzer Tag ohne Arbeitszeit$"):
                    regeln.ganzen_tag_pruefen(date(2027, 2, 2), art, minuten, frozenset(), [], {})
        regeln.ganzen_tag_pruefen(date(2028, 2, 29), "kind_krank", 0, frozenset(), [], {})

    def test_kind_krank_jahreslimit(self):
        """Limit 10: Mo 01.–Fr 05.02. und Mo 08.–Fr 12.02.2027 (10 Arbeitstage) eingetragen, der 11. (Mo 15.02.) abgelehnt.
        Derselbe Tag noch einmal (12.02.) zählt sich nicht selbst: 9 andere, erlaubt. Sonderurlaub hat kein Limit.
        Jahreswechsel: dieselben 10 Tage 2027, Mo 03.01.2028 zählt neu (0 von 10)."""
        arten = {date(2027, 2, t): "kind_krank" for t in (1, 2, 3, 4, 5, 8, 9, 10, 11, 12)}
        with self.assertRaisesRegex(ValueError, r"^Höchstens 10 Tage „Kind krank“ pro Jahr \(2027: schon 10 eingetragen\)$"):
            regeln.ganzen_tag_pruefen(date(2027, 2, 15), "kind_krank", 0, frozenset(), [], arten)
        regeln.ganzen_tag_pruefen(date(2027, 2, 12), "kind_krank", 0, frozenset(), [], arten)
        regeln.ganzen_tag_pruefen(date(2027, 2, 15), "sonderurlaub_tag", 0, frozenset(), [], {d: "sonderurlaub_tag" for d in arten})
        regeln.ganzen_tag_pruefen(date(2028, 1, 3), "kind_krank", 0, frozenset(), [], arten)

    def test_limit_null(self):
        """Limit 0 (Regeln): schon der erste Tag wird abgelehnt."""
        konfig.setzen({"kind_krank_max": 0})
        with self.assertRaisesRegex(ValueError, r"^Höchstens 0 Tage „Kind krank“ pro Jahr \(2027: schon 0 eingetragen\)$"):
            regeln.ganzen_tag_pruefen(date(2027, 2, 1), "kind_krank", 0, frozenset(), [], {})

    def test_sammel_import_limit(self):
        """Sammel-Import: Die Tage davor im selben Zug zählen mit (server mischt sie wie bei Gleittagen in die Arten des Jahres).
        Datenbank 01.–05.02.2027, Bündel 08.–12.02.2027: 10, der 15.02. abgelehnt. Ersetzt das Bündel den 03.02. durch Urlaub: 9, erlaubt."""
        arten = {date(2027, 2, t): "kind_krank" for t in (1, 2, 3, 4, 5)}
        arten.update({date(2027, 2, t): "kind_krank" for t in (8, 9, 10, 11, 12)})
        with self.assertRaisesRegex(ValueError, "schon 10 eingetragen"):
            regeln.ganzen_tag_pruefen(date(2027, 2, 15), "kind_krank", 0, frozenset(), [], arten)
        arten[date(2027, 2, 3)] = "urlaub"
        regeln.ganzen_tag_pruefen(date(2027, 2, 15), "kind_krank", 0, frozenset(), [], arten)

    def test_limit_zaehlt_nur_arbeitstage_ab_datum(self):
        """Teilzeit Mo–Mi ab 01.03.2027, ab = Mo 01.03.2027. 10 Einträge Kind krank, davon zählen nur 6:
        Do 04.03. und Do 11.03. (über die Synchronisierung, kein Arbeitstag) und Mo 01.02., Di 02.02. (vor ab) nicht;
        Mo–Mi 08.–10.03. und 15.–17.03. ja. 6 < 10: Mo 22.03. erlaubt. Ohne die Filter wären es 10, der Tag würde abgelehnt."""
        a = [Abschnitt(date(2027, 3, 1), date(2027, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi")]
        arten = {date(2027, m, t): "kind_krank" for m, t in ((3, 4), (3, 11), (2, 1), (2, 2), (3, 8), (3, 9), (3, 10), (3, 15), (3, 16), (3, 17))}
        regeln.ganzen_tag_pruefen(date(2027, 3, 22), "kind_krank", 0, frozenset(), a, arten, startwerte(date(2027, 3, 1), 0))

    def test_limit_mit_startwert(self):
        """Startwert Kind krank 4 mit ab = Mo 01.03.2027, Limit 10: 01.–05.03. (5) dazu: 4 + 5 = 9, der 6. (Mo 08.03.) geht;
        mit ihm 4 + 6 = 10, der 7. (Di 09.03.) wird abgelehnt. Im Folgejahr gilt der Startwert nicht:
        Mo 03.01.2028 mit 9 Einträgen 2028 (04., 05., 07., 10.–14., 17.01.; Do 06.01. Feiertag) geht."""
        sw = startwerte(date(2027, 3, 1), 4)
        arten = {date(2027, 3, t): "kind_krank" for t in (1, 2, 3, 4, 5)}
        regeln.ganzen_tag_pruefen(date(2027, 3, 8), "kind_krank", 0, frozenset(), [], arten, sw)
        arten[date(2027, 3, 8)] = "kind_krank"
        with self.assertRaisesRegex(ValueError, r"^Höchstens 10 Tage „Kind krank“ pro Jahr \(2027: schon 10 eingetragen\)$"):
            regeln.ganzen_tag_pruefen(date(2027, 3, 9), "kind_krank", 0, frozenset(), [], arten, sw)
        arten_2028 = {date(2028, 1, t): "kind_krank" for t in (4, 5, 7, 10, 11, 12, 13, 14, 17)}
        regeln.ganzen_tag_pruefen(date(2028, 1, 3), "kind_krank", 0, frozenset(), [], arten_2028, sw)

    def test_kind_krank_verkuerzt_ziel(self):
        """R7 Beispiel 4: März 2031 ohne Daten, Kind krank Mi 05.03., heute 20.02.: kein Rest-Tag, nicht im Wochenziel.
        KW 10 4 × 0,2 = 0,8; KW 11–13 je 1; 31.03. 0,2 → 4,0 Tage = 1920; g = 20 × 480 = 9600, HO 7680 → 80,00 %."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 5), 0, 0, "kind_krank", "")
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 2, 20))
        self.assertEqual((p["rest_tage"], p["geplant"], p["buero"], p["quote_ende"]), (20, fmt_hhmm(9600), fmt_hhmm(1920), fmt_prozent(7680 / 9600)))


def mit_startwerte(db, ab: date, **werte):
    """Startwerte direkt schreiben (wie Synchronisierung oder Prüfdatensatz, ohne Einfrieren der Konten); fehlende Felder 0."""
    db.startwerte_setzen({**{f: 0 for f in konfig.STARTWERTE_NAMEN}, **werte, "ab": ab.isoformat()}, sichern=False)
    return db


def datensatz_b():
    """Wegwerf-Datenbank mit Datensatz B (ab 16.06.2025, Herleitung in tests/test_rechenwerte.py, Klasse RechenwerteB)."""
    db = frisch()
    pruefdaten.befuellen_b(db)
    return db


class StartwerteErfassungAb(unittest.TestCase):
    """R6 (Festlegung 18.11., 23:44): „Erfassung gültig ab“ mit dem Stand des Jahres bis zum Vortag. Tage davor bleiben sichtbar, zählen aber nirgends;
    kein Soll vor ab; die Startwerte gelten nur im Jahr von ab, das Gleitzeit-Konto läuft weiter. Juni 2025: Mo 16.06., Fronleichnam Do 19.06.
    Voreinstellungen: 40 h Mo–Fr = 480 je Tag, Grenze 80 %."""
    AB = date(2025, 6, 16)

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_start_mitten_im_monat(self):
        """Datensatz B, Juni 2025: Der Tag 12.06. (HO 4:00) bleibt mit seinen Zeiten sichtbar, hat aber kein Soll und keinen Saldo; ab 16.06. wie sonst."""
        m = bericht.monat(datensatz_b(), 2025, 6)
        self.assertEqual((m["erfassung_ab"], m["vor_beginn"]), ("2025-06-16", False))
        t12, t13, t16 = m["tage"][11], m["tage"][12], m["tage"][15]
        self.assertEqual((t12["ho"], t12["vor_beginn"], t12["soll_konto_min"], t12["saldo_konto_min"], t12["ist_soll_min"]), ("04:00", True, 0, 0, 240))
        self.assertEqual((t12["soll"], t12["soll_zeit"]), (False, ""))                  # kein Soll vor ab, auch nicht in der Anzeige
        self.assertEqual((t13["art"], t13["vor_beginn"], t13["soll_konto_min"]), ("urlaub", True, 0))
        self.assertEqual((t16["vor_beginn"], t16["soll_konto_min"], t16["saldo_konto_min"]), (False, 480, 0))     # HO 480 gegen Soll 480

    def test_monat_vor_beginn(self):
        """Monate, die vor ab enden, zeigen „vor Beginn der Erfassung“: B (ab 16.06.) Mai ja, Juni nein; ab am 01.07. auch der Juni."""
        db = datensatz_b()
        self.assertEqual((bericht.monat(db, 2025, 5)["vor_beginn"], bericht.monat(db, 2025, 6)["vor_beginn"]), (True, False))
        self.assertEqual([x["vor_beginn"] for x in bericht.jahr(db, 2025)["monate"]], [True] * 5 + [False] * 7)
        db2 = mit_startwerte(frisch(), date(2025, 7, 1))
        self.assertEqual((bericht.monat(db2, 2025, 6)["vor_beginn"], bericht.monat(db2, 2025, 7)["vor_beginn"]), (True, False))
        self.assertEqual(bericht.monat(frisch(), 2025, 6)["erfassung_ab"], "")

    def test_jahr_quote_formel(self):
        """R1 mit Startwerten: (Start-HO + HO) / (Start-HO + Start-Büro + Ist). Start HO 48000, Büro 12000 (ab 01.07.2031): genau 80 %, nicht rot.
        Eine Minute HO am 01.07. dazu: 48001 × 100 = 4800100 > 80 × 60001 = 4800080, rot. Büro 600 am 30.06. (vor ab) ändert nichts.
        HO-Tage zählen nur erfasste Tage (1), die Start-Minuten keine."""
        sw = konfig.Startwerte(date(2031, 7, 1), 48000, 12000, 0, 0, 0, 0, 0, 0)
        jahr = (date(2031, 1, 1), date(2031, 12, 31))
        s = regeln.summe([], frozenset(), [], *jahr, ab=sw.ab, start=sw)
        self.assertEqual((s["ho_min"], s["ist_min"], s["quote_rot"], s["an_grenze"], s["ho_tage"]), (48000, 60000, False, True, 0))
        tage = [regeln.Tag(date(2031, 7, 1), ho=1), regeln.Tag(date(2031, 6, 30), dst=600)]
        s = regeln.summe(tage, frozenset(), [], *jahr, ab=sw.ab, start=sw)
        self.assertEqual((s["ho_min"], s["dst_min"], s["quote_rot"], s["ho_tage"], s["dst_tage"]), (48001, 12000, True, 1, 0))
        self.assertEqual(s["start"], sw.werte())                                   # als Wörterbuch mit ab als Text (JSON)

    def test_start_am_01_01_nur_gleitzeit(self):
        """ab Mi 01.01.2025 (Neujahr), alle Startfelder 0, Gleitzeit +10:00. HO 480 am Mo 30.12.2024 zählt nicht, auch nicht im Vorjahr.
        Konto 31.12.2024 = 600 (vor ab), 01.01. = 600 (Feiertag), Do 02.01. ohne Eintrag 600 − 480 = 120. Übertrag 2025 automatisch 0 (erstes Jahr)."""
        db = mit_startwerte(frisch(), date(2025, 1, 1), gleitzeit_min=600)
        db.tag_setzen(date(2024, 12, 30), 480, 0, "", "")
        self.assertEqual([woche.konto(db, date(2024, 12, 31)), woche.konto(db, date(2025, 1, 1)), woche.konto(db, date(2025, 1, 2))], [600, 600, 120])
        j = bericht.jahr(db, 2024)
        self.assertEqual((j["gesamt"]["ho_min"], j["monate"][11]["vor_beginn"]), (0, True))
        self.assertEqual(bericht.urlaub_stand(db, 2025)["uebertrag_auto"], 0.0)

    def test_jahreswechsel_nur_im_jahr_des_datums(self):
        """B: 2026 ohne Startwerte (HO 0, Urlaub 0, Krank 0), Übertrag 18 (30 + 0 − 12), Rest 30 + 18 = 48. Das Gleitzeit-Konto läuft weiter:
        Do 01.01.2026 Neujahr, Fr 02.01. Soll 480 ohne Eintrag (2026 ohne Abschnitt, Mo–Fr): Konto 02.01. = Konto 31.12.2025 − 480."""
        db = datensatz_b()
        db.meta_setzen("resturlaub_behalten_2026", "1")       # ohne Frist 31.03. (Angestellte; Frist: test_resturlaub_frist)
        g = bericht.jahr(db, 2026)["gesamt"]
        self.assertEqual((g["start"], g["ho_min"], g["urlaub"], g["krank"]), (None, 0, 0, 0))
        u = bericht.urlaub_stand(db, 2026)
        self.assertEqual((u["urlaub_start"], u["uebertrag_auto"], u["rest"]), (0, 18.0, 48.0))
        self.assertEqual(bericht.krank(db, 2026)["krank_start"], 0)
        self.assertEqual(woche.konto(db, date(2026, 1, 2)) - woche.konto(db, date(2025, 12, 31)), -480)

    def test_datum_in_der_zukunft_rechnet(self):
        """Ein künftiges ab (nur über Synchronisierung oder Sicherung möglich, fremde Uhr): Konto bis dahin = Startwert, Monate davor „vor Beginn“, keine Fehler."""
        db = mit_startwerte(frisch(), date(2200, 12, 1), gleitzeit_min=300)
        self.assertEqual(woche.konto(db, date.today()), 300)
        self.assertTrue(bericht.monat(db, 2200, 11)["vor_beginn"])
        self.assertIsNotNone(bericht.prognose(db, 2200))

    def test_tage_davor_gespeichert_zaehlen_nicht(self):
        """B plus Krank Di 10.06. und Krank im Dienst Mi 11.06. (Büro 2:00) vor ab: gespeichert, aber keine Auffüllung (Jahr weiter 09:00),
        kein Kranktag (4 = Startwert), Krank im Dienst weiter 2, Konto 15.06. weiter 750, Quote wie ohne die Tage."""
        db = datensatz_b()
        db.tag_setzen(date(2025, 6, 10), 0, 0, "krank", "")
        db.tag_setzen(date(2025, 6, 11), 0, 120, "krank_dienst", "")
        self.assertIn(date(2025, 6, 11), [t.datum for t in db.tage(2025)])
        j = bericht.jahr(db, 2025)
        self.assertEqual((j["text"]["aufgefuellt"], j["gesamt"]["krank"], j["gesamt"]["krank_dienst"], j["text"]["quote"]), ("09:00", 4, 2, "57,13 %"))
        self.assertEqual(woche.konto(db, date(2025, 6, 15)), 750)
        self.assertEqual(bericht.monat(db, 2025, 6)["tage"][10]["aufgefuellt_min"], 0)

    def test_krank_seite_zeigt_tage_vor_ab_grau(self):
        """B plus Krank Di 10.06. und Mi 11.06. vor ab: in der Liste mit zaehlt False und Hinweis, aber keine Phase (weiter 3), Kranktage 4, ohne Attest 0."""
        db = datensatz_b()
        db.tag_setzen(date(2025, 6, 10), 0, 0, "krank", "")
        db.tag_setzen(date(2025, 6, 11), 0, 0, "krank", "")
        k = bericht.krank(db, 2025)
        davor = [e for e in k["liste"] if e["iso"] < "2025-06-16"]
        self.assertEqual([(e["iso"], e["zaehlt"], e["vor_beginn"], e["hinweis"]) for e in davor],
                         [("2025-06-10", False, True, "vor Beginn der Erfassung"), ("2025-06-11", False, True, "vor Beginn der Erfassung")])
        self.assertEqual((len(k["phasen"]), k["kranktage"], k["krank_start"], k["ohne_attest"], k["attest_fehlt"]), (3, 4, 4, 0, 0))

    def test_kranktage_kennzahl_mit_start(self):
        """B plus Krank Di 01.07.2025 (Arbeitstag ohne Abschnitt): Kranktage 4 (Start) + 1 = 5 überall gleich, ohne Attest 1 (nur der erfasste Tag)."""
        db = datensatz_b()
        db.tag_setzen(date(2025, 7, 1), 0, 0, "krank", "")
        k = bericht.krank(db, 2025)
        self.assertEqual((k["kranktage"], k["krank_start"], k["ohne_attest"]), (5, 4, 1))
        self.assertEqual((bericht.steuer(db, 2025)["krank"], bericht.jahr(db, 2025)["gesamt"]["krank"]), (5, 5))

    def test_kind_krank_startwert_zaehlt(self):
        """Start Kind krank 2 (ab 16.06.2025), Einträge Mo 02.06. (vor ab) und Mo 23.06.: Zähler 2 + 1 = 3, Rest 15 − 3 = 12 (2025 gesetzlich 15, N5), Startwert 2."""
        db = mit_startwerte(frisch(), self.AB, kind_krank=2)
        db.tag_setzen(date(2025, 6, 2), 0, 0, "kind_krank", "")
        db.tag_setzen(date(2025, 6, 23), 0, 0, "kind_krank", "")
        u = bericht.urlaub_stand(db, 2025)
        self.assertEqual((u["kind_krank"], u["kind_krank_rest"], u["kind_krank_start"]), (3, 12, 2))
        self.assertEqual(bericht.steuer(db, 2025)["kind_krank"], 3)

    def test_urlaub_davor_gegen_konten(self):
        """Konto 2024 mit 5 Tagen; angespart Mo 02.06. (vor ab) und Di 17.06.2025: nur der 17.06. zählt, auch für das Konto (genommen 1, Rest 4)."""
        db = mit_startwerte(frisch(), self.AB)
        db.konto_setzen(2024, 5)
        db.tag_setzen(date(2025, 6, 2), 0, 0, "angespart", "", 2024)
        db.tag_setzen(date(2025, 6, 17), 0, 0, "angespart", "", 2024)
        u = bericht.urlaub_stand(db, 2025)
        self.assertEqual([(k["herkunft"], k["tage"], k["genommen"], k["rest"]) for k in u["konten"]], [(2024, 5.0, 1, 4.0)])
        self.assertEqual((u["angespart_genommen_jahr"], bericht.angespart_genommen(db)), (1, {2024: 1}))
        v = planung.vorschau(db, "angespart", date(2025, 7, 1), date(2025, 7, 1), heute=date(2025, 6, 20))
        self.assertEqual(v["jahre"][0]["vor"], 4)

    def test_urlaub_verlauf_mit_start(self):
        """B: Startwert 12 Urlaubstage im Monat von ab (Juni), damit Rest nach Dezember = Rest = 30 − 12 = 18; Januar bis Mai „vor Beginn“, Rest 30."""
        u = bericht.urlaub_stand(datensatz_b(), 2025)
        self.assertEqual((u["urlaub_start"], u["gleittage_start"], u["kind_krank_start"]), (12, 3, 0))
        v = u["verlauf"]
        self.assertEqual([(x["vor_beginn"], x["start"], x["rest_nach"]) for x in v[4:7]], [(True, 0, 30.0), (False, 12, 18.0), (False, 0, 18.0)])
        self.assertEqual((v[11]["rest_nach"], u["rest"]), (18.0, 18.0))

    def test_teilzeit_abschnitt_ueber_dem_datum(self):
        """Teilzeit 01.–30.06.2025, 20 h Mo–Fr = 240 je Tag, ab 16.06.: Soll nur ab ab, 10 Tage (16.–18., 20., 23.–27., 30.) = 2400 (40:00).
        Konto Fr 20.06. ohne Einträge: −4 × 240 = −960; die Tage 02.–13.06. im Abschnitt wirken nicht."""
        db = mit_startwerte(frisch(), self.AB)
        db.abschnitt_speichern(Abschnitt(date(2025, 6, 1), date(2025, 6, 30), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        m = bericht.monat(db, 2025, 6)
        self.assertEqual((m["summe"]["soll_tage"], m["text"]["soll"]), (10, "40:00"))
        self.assertEqual(woche.konto(db, date(2025, 6, 20)), -960)

    def test_schaltjahr_29_februar(self):
        """ab Di 29.02.2028 = Faschingsdienstag (Soll 4:00): Februar 1 Soll-Tag mit 240; Konto 28.02. = 0, 29.02. = −240."""
        db = mit_startwerte(frisch(), date(2028, 2, 29))
        m = bericht.monat(db, 2028, 2)
        self.assertEqual((m["summe"]["soll_tage"], m["text"]["soll"], m["vor_beginn"]), (1, "04:00", False))
        self.assertEqual((woche.konto(db, date(2028, 2, 28)), woche.konto(db, date(2028, 2, 29))), (0, -240))

    def test_ab_an_feiertag(self):
        """ab Mo 06.01.2025 (Heilige Drei Könige): Konto beginnt am 06.01., das erste Soll kommt am Di 07.01. (−480). Arbeit an ab selbst (HO 2:00)
        geht aufs Freizeitkonto (+120), Sa 04.01. (HO 1:00, vor ab) nicht."""
        db = mit_startwerte(frisch(), date(2025, 1, 6))
        db.tag_setzen(date(2025, 1, 4), 60, 0, "", "")
        db.tag_setzen(date(2025, 1, 6), 120, 0, "", "")
        self.assertEqual((woche.konto(db, date(2025, 1, 6)), woche.konto(db, date(2025, 1, 7))), (0, -480))
        self.assertEqual((woche.freizeit_konto(db, date(2025, 1, 5)), woche.freizeit_konto(db, date(2025, 1, 7))), (0, 120))

    def test_schicht_in_ab_hinein_zaehlt_nicht(self):
        """Stempeluhr So 15.06.2025 22:00 bis Mo 16.06. 02:00: 4 Stunden auf den Starttag 15.06. gebucht, also vor ab; zählt weder aufs
        Freizeitkonto (ohne ab +240) noch gegen das Soll des 16.06. (Konto −480)."""
        konfig.setzen({"stempel_mitternacht": True})   # über Mitternacht nur mit der Regel (ab Werk aus, Entscheidung des Entwicklers vom 24.11.2026)
        self.addCleanup(konfig.zuruecksetzen)
        from daten import stempel
        from datetime import datetime
        db = mit_startwerte(frisch(), self.AB)
        stempel.start(db, "ho", datetime(2025, 6, 15, 22, 0))
        stempel.stop(db, datetime(2025, 6, 16, 2, 0))
        self.assertEqual([(t.datum, t.ho) for t in db.tage(2025)], [(date(2025, 6, 15), 240)])
        self.assertEqual((woche.konto(db, self.AB), woche.freizeit_konto(db, self.AB)), (-480, 0))

    def test_gleittage_grenze_mit_startwert(self):
        """Grenze 20, Start 3 Gleittage ab 16.06.2025: 17 Einträge ab ab (16.–18., 20., 23.–27., 30.06., 01.–04., 07.–09.07.) ergeben 3 + 17 = 20,
        der 18. (Do 10.07.) wird abgelehnt; ein Gleittag am 02.06. (vor ab) zählt nicht. Im Folgejahr gilt der Startwert nicht."""
        sw = konfig.Startwerte(self.AB, 0, 0, 0, 3, 0, 0, 0, 0)
        tage = [date(2025, 6, t) for t in (16, 17, 18, 20, 23, 24, 25, 26, 27, 30)] + [date(2025, 7, t) for t in (1, 2, 3, 4, 7, 8, 9)]
        arten = {d: "gleittag" for d in tage + [date(2025, 6, 2)]}
        self.assertEqual(regeln.bisher_im_jahr(date(2025, 7, 10), "gleittag", arten, sw), 20)
        self.assertEqual(regeln.bisher_im_jahr(date(2025, 7, 9), "gleittag", arten, sw), 19)        # der eigene Tag zählt nicht mit
        self.assertEqual(regeln.bisher_im_jahr(date(2026, 1, 5), "gleittag", {}, sw), 0)
        self.assertEqual(regeln.bisher_im_jahr(date(2025, 7, 10), "familientag", {date(2025, 6, 2): "familientag"}, sw), 0)   # ohne Startwert

    def test_gleitzeit_konto_ab_datum(self):
        """R6 Beispiel 3 (B): 15.06. = 750 (ohne ab wären es 510), 22.06. = 750 + 30 = 780, 29.06. = 780; 01.06. (vor ab) = 750."""
        db = datensatz_b()
        self.assertEqual([woche.konto(db, date(2025, 6, t)) for t in (1, 15, 22, 29)], [750, 750, 780, 780])

    def test_gleitzeit_ab_vor_erstem_eintrag(self):
        """ab Mo 16.06.2025, erster Eintrag Mi 18.06. (HO 8:00): Mo und Di ohne Eintrag je −480, Konto 18.06. = −960."""
        db = mit_startwerte(frisch(), self.AB)
        db.tag_setzen(date(2025, 6, 18), 480, 0, "", "")
        self.assertEqual(woche.konto(db, date(2025, 6, 18)), -960)

    def test_gleitzeit_ab_ohne_eintraege(self):
        """ab Mo 16.06.2025 ohne jeden Eintrag: Konto zählt ab ab mit −Tagessoll je Soll-Tag, Fr 20.06.: 16., 17., 18., 20. = −1920 (19. Feiertag)."""
        self.assertEqual(woche.konto(mit_startwerte(frisch(), self.AB), date(2025, 6, 20)), -1920)

    def test_stand_setzen_mit_ab(self):
        """B: Gleitzeit-Stand 0 am 29.06.: gleitzeit_min = 0 − (30 + 0) = −30 im JSON der Startwerte, der alte Meta-Schlüssel bleibt leer;
        Freizeit-Stand 60 am 29.06.: freizeit_min = 60 − 0 = 60."""
        db = datensatz_b()
        woche.stand_setzen(db, 0, date(2025, 6, 29))
        woche.freizeit_stand_setzen(db, 60, date(2025, 6, 29))
        sw = db.startwerte_lesen()
        self.assertEqual((sw.gleitzeit_min, sw.freizeit_min, woche.konto(db, date(2025, 6, 29))), (-30, 60, 0))
        self.assertIsNone(db.meta_lesen("gleitzeit_start_min"))

    def test_stand_setzen_vor_ab_fehler(self):
        """Ein Stand vor ab lässt sich nicht setzen (das Konto beginnt erst an ab); KonfigFehler, damit die Route nur diese Meldung weitergibt."""
        db = datensatz_b()
        for setzen in (woche.stand_setzen, woche.freizeit_stand_setzen):
            with self.assertRaisesRegex(konfig.KonfigFehler, r"^Datum vor Beginn der Erfassung \(16\.06\.2025\)$"):
                setzen(db, 0, date(2025, 6, 15))

    def test_ab_setzen_aendert_freizeitkonto_nicht(self):
        """Mo 02.06.2025 HO 8:00, Sa 14.06. HO 2:00, heute Fr 20.06. Vorher: Konto ab 02.06. mit 13 Soll-Tagen (09.06. und 19.06. Feiertage)
        480 − 13 × 480 = −5760, Freizeit +120. ab 16.06. ohne Gleitzeit-Feld: Vorbelegung Konto 15.06. = 480 − 9 × 480 = −3840, Freizeit 120
        eingefroren; danach Konto 20.06. = −3840 − 4 × 480 = −5760 und Freizeit 120 wie vorher."""
        db = frisch()
        db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        db.tag_setzen(date(2025, 6, 14), 120, 0, "", "")
        heute = date(2025, 6, 20)
        self.assertEqual((woche.konto(db, heute), woche.freizeit_konto(db, heute)), (-5760, 120))
        self.assertEqual(bericht.startwerte_speichern(db, {"ab": "2025-06-16", **{f: 0 for f in konfig.STARTWERTE_ZEITEN + konfig.STARTWERTE_TAGE}}, heute), [])
        sw = db.startwerte_lesen()
        self.assertEqual((sw.gleitzeit_min, sw.freizeit_min), (-3840, 120))
        self.assertEqual((woche.konto(db, heute), woche.freizeit_konto(db, heute)), (-5760, 120))

    def test_ab_setzen_gleitzeit_vorbelegt_mit_konto_vortag(self):
        """Vorbelegung für ein gewähltes Datum (GET ?ab=): Konto am Vortag mit den jetzt geltenden Einstellungen (−3840 wie oben), nichts geschrieben;
        ohne Startwerte und ohne Datum leere Felder."""
        db = frisch()
        db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        st = bericht.startwerte_stand(db, self.AB, heute=date(2025, 6, 20))
        self.assertEqual((st["ab"], st["gleitzeit_min"], st["gleitzeit"], st["stand_bis"], st["ho"]), ("2025-06-16", -3840, "−64:00", "15.06.2025", "00:00"))
        self.assertIsNone(db.startwerte_lesen())
        self.assertEqual((bericht.startwerte_stand(db)["ab"], bericht.startwerte_stand(db)["stand_bis"]), ("", ""))
        with self.assertRaisesRegex(ValueError, "nicht in der Zukunft"):
            bericht.startwerte_stand(db, date(2025, 6, 21), heute=date(2025, 6, 20))

    def test_startwerte_stand_gespeichert(self):
        """B gespeichert: HO 300:00, Büro 240:00, Gleitzeit +12:30, Stand bis 15.06.2025, die Tage wie eingetragen."""
        st = bericht.startwerte_stand(datensatz_b())
        self.assertEqual({k: st[k] for k in ("ab", "ho", "dst", "gleitzeit", "stand_bis", "urlaub", "gleittage", "krank", "kind_krank", "ho_min")},
                         {"ab": "2025-06-16", "ho": "300:00", "dst": "240:00", "gleitzeit": "+12:30", "stand_bis": "15.06.2025",
                          "urlaub": 12, "gleittage": 3, "krank": 4, "kind_krank": 0, "ho_min": 18000})

    def test_ab_verschieben_rechnet_mit_jetzigem_stand(self):
        """B, ab 16.06. → 01.07.: gleitzeit_min = Konto 30.06. mit ab 16.06. = 780 + 0 (30.06. HO 480 gegen 480) = 780. Kein Übertrag zu übernehmen
        (2025 ist schon das erste Jahr, automatisch 0)."""
        db = datensatz_b()
        werte = {"ab": "2025-07-01", "ho_min": 18000, "dst_min": 14400, "urlaub": 12, "gleittage": 3, "krank": 4, "kind_krank": 0}
        self.assertEqual(bericht.startwerte_speichern(db, werte, date(2025, 12, 31)), [])
        self.assertEqual((db.startwerte_lesen().ab, db.startwerte_lesen().gleitzeit_min), (date(2025, 7, 1), 780))

    def test_gleitzeit_von_hand_geht_vor(self):
        """Schickt die Eingabe einen Gleitzeit-Saldo mit, gilt er (Wert der Person) statt der Vorbelegung."""
        db = datensatz_b()
        werte = {"ab": "2025-07-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": -90}
        bericht.startwerte_speichern(db, werte, date(2025, 12, 31))
        self.assertEqual(db.startwerte_lesen().gleitzeit_min, -90)

    def test_uebertrag_wird_festgeschrieben(self):
        """Vorjahr 2024 mit Anspruch 5 und einem Arbeitstag (erstes Jahr, kein Urlaub): automatischer Übertrag 2025 = 5 + 0 − 0 = 5.
        Setzen von ab 16.06.2025 schreibt ihn als Wert von Hand fest (danach automatisch 0, weil 2025 das erste Jahr ist) und nennt es.
        Mit Rest 0 (Anspruch 0) wird nichts geschrieben. Gleitzeit von Hand 0 (die Vorbelegung läge über 999:59 im Minus: seit März 2024 fehlt jeder Tag)."""
        werte = {"ab": "2025-06-16", "gleitzeit_min": 0, **{f: 0 for f in konfig.STARTWERTE_ZEITEN + konfig.STARTWERTE_TAGE}}
        for anspruch, hinweise, hand in ((5, ["Übertrag 2025: 5 Tage von Hand übernommen"], 5), (0, [], None)):
            db = frisch()
            db.jahr_setzen(2024, anspruch, [])
            db.tag_setzen(date(2024, 3, 4), 480, 0, "", "")
            self.assertEqual(bericht.urlaub_stand(db, 2025)["uebertrag_auto"], float(anspruch))
            self.assertEqual(bericht.startwerte_speichern(db, werte, date(2025, 6, 20)), hinweise)
            self.assertEqual(db.jahr_einstellung(2025)["uebertrag"], hand)
            u = bericht.urlaub_stand(db, 2025)
            self.assertEqual((u["uebertrag"], u["uebertrag_hand"], u["uebertrag_auto"]), (float(anspruch), hand is not None, 0.0))

    def test_startwerte_loeschen(self):
        """B, heute 31.12.2025: Löschen von ab lässt Gleitzeit- und Freizeitkonto heute gleich; danach zählen alle Tage
        (HO des Jahres 240 + 2190 + 560 + 360 + 480 = 3830, ohne Startwerte)."""
        db = datensatz_b()
        heute = date(2025, 12, 31)
        vorher = (woche.konto(db, heute), woche.freizeit_konto(db, heute))
        self.assertEqual(bericht.startwerte_speichern(db, {"ab": ""}, heute), [])
        self.assertIsNone(db.startwerte_lesen())
        self.assertEqual((woche.konto(db, heute), woche.freizeit_konto(db, heute)), vorher)
        self.assertEqual(bericht.jahr(db, 2025)["gesamt"]["ho_min"], 3830)

    def test_ab_frueher_verschieben_haelt_stand(self):
        """Fund der Prüfung: „ab“ vorverlegen darf die Konten nicht still ändern. Einträge Mo 02.06.2025 HO 8:00, Di 03.06. HO 9:00,
        Sa 07.06. HO 2:00, Mi 18.06. HO 8:00. Startwerte ab Mo 16.06. mit Gleitzeit +100 und Freizeit +30, heute Fr 20.06.
        Vorher: Konto = 100 + (16. −480, 17. −480, 18. 0, 19. Fronleichnam, 20. −480) = −1340, Freizeit 30.
        ab → Mo 02.06. ohne Gleitzeit-Feld: neu gezählt werden 02.06. bis 15.06.: 02. 0, 03. +60, 04.–06. je −480 (−1440), 07. Sa (Freizeit +120),
        09. Pfingstmontag, 10.–13. je −480 (−1920) = −3300. Vorbelegung 100 − (−3300) = 3400 (+56:40), Freizeit 30 − 120 = −90:
        Konto 20.06. = 3400 − 3300 − 1440 = −1340 und Freizeit −90 + 120 = 30 wie vorher, Konto 15.06. = 100 wie eingegeben.
        ab → Mo 26.05. (vor dem ersten Eintrag): dazu 26.–28.05. und Fr 30.05. je −480 (29.05. Christi Himmelfahrt) = −1920,
        Vorbelegung 100 + 3300 + 1920 = 5320."""
        heute = date(2025, 6, 20)
        leer = {f: 0 for f in konfig.STARTWERTE_ZEITEN + konfig.STARTWERTE_TAGE}
        for ab_neu, gleitzeit, text in ((date(2025, 6, 2), 3400, "+56:40"), (date(2025, 5, 26), 5320, "+88:40")):
            db = frisch()
            for tag, ho in ((date(2025, 6, 2), 480), (date(2025, 6, 3), 540), (date(2025, 6, 7), 120), (date(2025, 6, 18), 480)):
                db.tag_setzen(tag, ho, 0, "", "")
            mit_startwerte(db, self.AB, gleitzeit_min=100, freizeit_min=30)
            self.assertEqual((woche.konto(db, heute), woche.freizeit_konto(db, heute)), (-1340, 30))
            st = bericht.startwerte_stand(db, ab_neu, heute=heute)
            self.assertEqual((st["gleitzeit_min"], st["gleitzeit"]), (gleitzeit, text))
            self.assertEqual(bericht.startwerte_speichern(db, {"ab": ab_neu.isoformat(), **leer}, heute), [])
            sw = db.startwerte_lesen()
            self.assertEqual((sw.ab, sw.gleitzeit_min, sw.freizeit_min), (ab_neu, gleitzeit, -90))
            self.assertEqual((woche.konto(db, heute), woche.freizeit_konto(db, heute)), (-1340, 30))
            self.assertEqual(woche.konto(db, date(2025, 6, 15)), 100)

    def test_loeschen_ohne_startwerte_schreibt_nichts(self):
        """Löschen ohne vorhandene Startwerte ist nichts: keine Kopie vor-startwerte, keine Startstände, kein Schreibzugriff (nichts für die Synchronisierung)."""
        db = frisch()
        db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        gen = db.gen
        self.assertEqual(bericht.startwerte_speichern(db, {"ab": ""}, date(2025, 6, 20)), [])
        self.assertEqual((db.gen, db.meta_lesen("gleitzeit_start_min"), db.meta_lesen("freizeit_start_min")), (gen, None, None))
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(db.pfad), "sicherung")))

    def test_vorbelegung_ueber_grenze_meldung(self):
        """Liegt ein Konto am Vortag über ±999:59, nennt die Meldung den Stand und den Weg (die Person hat den Wert nicht eingegeben); nichts geschrieben.
        Mo 02.06.2025 HO 8:00, Stand des Kontos am 02.06. von Hand 70000: Konto 15.06. = 70000 − 8 × 480 (03.–06., 10.–13.; 09. Pfingstmontag)
        = 66160 = +1102:40. Freizeit-Stand am 02.06. 61000 = +1016:40 (kein freier Tag mit Arbeit bis 15.06.)."""
        leer = {"ab": "2025-06-16", **{f: 0 for f in konfig.STARTWERTE_ZEITEN + konfig.STARTWERTE_TAGE}}
        heute = date(2025, 6, 20)
        db = frisch()
        db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        woche.stand_setzen(db, 70000, date(2025, 6, 2))
        with self.assertRaisesRegex(konfig.KonfigFehler, r"^Gleitzeit-Konto am Vortag: \+1102:40\. Bitte einen Stand bis ±999:59 eintragen\.$"):
            bericht.startwerte_speichern(db, leer, heute)
        woche.freizeit_stand_setzen(db, 61000, date(2025, 6, 2))
        with self.assertRaisesRegex(konfig.KonfigFehler, r"^Freizeitkonto am Vortag: \+1016:40\. Bitte zuerst dessen Stand auf höchstens ±999:59 setzen\.$"):
            bericht.startwerte_speichern(db, {**leer, "gleitzeit_min": 0}, heute)
        self.assertIsNone(db.startwerte_lesen())
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(db.pfad), "sicherung")))
        with self.assertRaisesRegex(konfig.KonfigFehler, r"^Gleitzeit-Saldo: höchstens ±999:59$"):      # von der Person eingegeben: Feld und Grenze
            bericht.startwerte_speichern(db, {**leer, "gleitzeit_min": 60000}, heute)

    def test_uebertrag_merker_folgt_startwerten_im_selben_jahr(self):
        """Der gemerkte Übertrag folgt einer Änderung des Start-Urlaubs im selben Jahr, auch wenn sie ohne „geändert ab“ eintrifft (Synchronisierung):
        B mit Start-Urlaub 12 gibt 2026 automatisch 18; mit 20 sind es 30 − 20 = 10, gleich wie eine frisch geöffnete Datenbank."""
        db = datensatz_b()
        self.assertEqual(bericht.urlaub_stand(db, 2026)["uebertrag_auto"], 18.0)
        db.meta_setzen(konfig.STARTWERTE, konfig.startwerte_pruefen({**pruefdaten.STARTWERTE_B, "urlaub": 20}).text())     # wie ein Satz aus dem Sync
        self.assertEqual((bericht.urlaub_stand(db, 2026)["uebertrag_auto"], bericht.urlaub_stand(Db(db.pfad), 2026)["uebertrag_auto"]), (10.0, 10.0))

    def test_gemerkte_summen_nach_aenderung(self):
        """Setzen und Ändern von ab wirkt sofort auf gemerkte Konten und Überträge (gleich wie eine frisch geöffnete Datenbank)."""
        db = datensatz_b()
        werte = lambda d: (woche.konto(d, date(2025, 6, 29)), woche.freizeit_konto(d, date(2025, 6, 29)), bericht.urlaub_stand(d, 2026)["uebertrag_auto"])
        self.assertEqual(werte(db), (780, 0, 18.0))
        mit_startwerte(db, date(2025, 6, 23), gleitzeit_min=0)
        self.assertEqual(werte(db), werte(Db(db.pfad)))
        self.assertEqual(werte(db), (0, 0, 30.0))                                 # 23.–29.06. Saldo 0; Urlaub 2025 ohne Start: 30 − 0
        db.startwerte_setzen(None, sichern=False)
        self.assertEqual(werte(db), werte(Db(db.pfad)))

    def test_prognose_jahr_mit_start(self):
        """R7 Beispiel 5: ab 01.07.2031, Start HO 600:00 (36000) und Büro 100:00 (6000), keine Einträge, heute 01.07.2031.
        127 Rest-Tage (Jul 23, Aug 21, Sep 22, Okt 22, Nov 20, Dez 19), g = 60960; ohne Daten r = 1: 127 × 0,2 = 25,4 Tage = 12192 (203:12).
        HO 36000 + 60960 − 12192 = 84768 von 42000 + 60960 = 102960 = 82,33 %, über der Grenze 82368: Reserve −2400.
        Nötig 36000 + 60960 − 82368 = 14592 = 30,4 Tage, also 31. Mo 30.06. (vor ab) zählt nicht ins Wochenziel der KW 27 (sonst 25,6)."""
        db = mit_startwerte(frisch(), date(2031, 7, 1), ho_min=36000, dst_min=6000)
        p = bericht.prognose(db, 2031, heute=date(2031, 7, 1))
        self.assertEqual((p["zeitraum"], p["rest_tage"], p["geplant"], p["buero"], p["quote_ende"], p["status"], p["reserve_min"], p["noetig_tage"], p["ohne_daten"]),
                         ("jahr", 127, fmt_hhmm(60960), fmt_hhmm(12192), fmt_prozent(84768 / 102960), "ueber", -2400, 31, True))
        self.assertIsNone(bericht.prognose(db, 2031, 6, heute=date(2031, 7, 1)))

    def test_prognose_jahr_ab_im_dezember_bleibt_jahr(self):
        """ab Mo 01.12.2031: die Jahresprognose bleibt eine Jahresprognose, auch wenn nur noch Dezember zählt (19 Soll-Tage: ohne 24., 25., 26., 31.)."""
        p = bericht.prognose(mit_startwerte(frisch(), date(2031, 12, 1)), 2031, heute=date(2031, 12, 1))
        self.assertEqual((p["zeitraum"], p["monat"], p["rest_tage"]), ("jahr", None, 19))


    def test_obergrenze_mit_feiertags_regeln(self):
        """M11: 40 Werktage 01.01.–28.02.2028 (wie test_daten_kern StartwerteSpeicher.test_schaltjahr_29_februar). Regel „01-10“ (Mo 10.01.2028)
        ab 2028: 39. Dazu Heilige Drei Könige abgewählt (Do 06.01.2028 wird Werktag): wieder 40. Ein eigener Tag am Sonntag (02.01.) senkt nichts."""
        heute = date(2028, 3, 1)
        db = frisch()
        werte = {**{f: 0 for f in konfig.STARTWERTE_NAMEN}, "ab": "2028-02-29"}
        konfig.aendern({"feiertage_eigen": [["01-02", "Sonntag"], ["01-10", "Betriebsruhe"]]}, "ab_datum_folgend", "2028-01-01")
        db.startwerte_setzen({**werte, "urlaub": 39}, heute=heute, sichern=False)
        with self.assertRaisesRegex(konfig.KonfigFehler, "höchstens 39 Tage"):
            db.startwerte_setzen({**werte, "urlaub": 40}, heute=heute, sichern=False)
        konfig.aendern({"feiertage_aus": ["Heilige Drei Könige"]}, "ab_datum_folgend", "2028-01-01")
        db.startwerte_setzen({**werte, "urlaub": 40}, heute=heute, sichern=False)
        self.assertEqual(db.startwerte_lesen().urlaub, 40)
        with self.assertRaisesRegex(konfig.KonfigFehler, "höchstens 40 Tage"):
            db.startwerte_setzen({**werte, "urlaub": 41}, heute=heute, sichern=False)

    def test_zutun_quote_mit_start(self):
        """H1: ab Di 01.07.2031, Start HO 100:00 (6000), Büro 400:00 (24000); erfasst Mi 02.07. HO 480; vor ab Mo 02.06. HO 480 (zählt nicht).
        Jahresquote (6000 + 480) / (30000 + 480) = 21,26 %: kein roter Eintrag. Ohne Startwerte und mit dem Tag vor ab wäre es 960 / 960 = 100 % (rot).
        Zu tun rechnet dieselbe Jahressumme wie bericht.jahr_summe."""
        from kern import zutun
        db = frisch()
        db.tag_setzen(date(2031, 6, 2), 480, 0, "", "")
        mit_startwerte(db, date(2031, 7, 1), ho_min=6000, dst_min=24000)
        db.tag_setzen(date(2031, 7, 2), 480, 0, "", "")
        s = bericht.jahr_summe(db, 2031)
        self.assertEqual((s["ho_min"], s["ist_min"], s["quote_rot"]), (6480, 30480, False))
        rot = [e for e in zutun._quote(db, date(2031, 7, 3), True) if e["stufe"] == "rot"]
        self.assertEqual(rot, [])

    def test_zutun_quote_rot_mit_start(self):
        """H1 Gegenprobe: ab Mo 01.12.2031 Start HO 1000:00 (60000), Büro 0; erfasst Di 02.12.2031 Büro 480. Auch mit Büro an allen restlichen
        Arbeitstagen des Dezembers bleibt die Jahresquote über 80 %: rot (rot nur, wenn das Jahr nicht mehr zu halten ist, Abnahme 30.11.2026),
        obwohl die erfassten Tage allein (0 / 480) bei 0 % lägen."""
        from kern import zutun
        db = mit_startwerte(frisch(), date(2031, 12, 1), ho_min=60000)
        db.tag_setzen(date(2031, 12, 2), 0, 480, "", "")
        rot = [e for e in zutun._quote(db, date(2031, 12, 3), True) if e["stufe"] == "rot"]
        self.assertEqual([e["id"] for e in rot], ["quote-grenze"])


class UebersichtZeilen(unittest.TestCase):
    """R8: eine Liste der Zeilen der Homeoffice-Übersicht (bericht.uebersicht_zeilen) für CSV, Excel und Dokumente; neue Zeilen Sonderurlaub und
    Kind krank, mit Startwerten ein Block „Stand bis …“; Zeiträume (Elternzeit, Krank) nur aus Tagen ab ab."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_neue_zeilen_sonderurlaub_kind_krank(self):
        """Kind krank Mo 23.06., Sonderurlaub Di 24.06.2025: je 1, als Zahl (Zeilen für Excel und PDF)."""
        db = frisch()
        db.tag_setzen(date(2025, 6, 23), 0, 0, "kind_krank", "")
        db.tag_setzen(date(2025, 6, 24), 0, 0, "sonderurlaub_tag", "")
        s = bericht.steuer(db, 2025)
        zeilen = bericht.uebersicht_zeilen(s)
        self.assertIn(["Sonderurlaub (Tage)", 1], zeilen)
        self.assertIn(["Kind krank (Tage)", 1], zeilen)

    def test_startwerte_block_nur_mit_startwerten(self):
        """R8 Beispiel 2 (B, 2025): Kranktage 4, davon vor Beginn der Erfassung 4; Block „Stand bis 15.06.2025 (Startwerte)“ mit HO 300:00,
        Büro 240:00, Urlaub 12, Gleittage 3, Kranktage 4; Kind krank 0 ohne Zeile (Auftrag 29.11.2026: nur, was zutrifft). Ohne Modul Krank keine Zeile Kranktage; 2026 und ohne Startwerte kein Block."""
        db = datensatz_b()
        s = bericht.steuer(db, 2025)
        self.assertEqual((s["start"]["ho_min"], s["stand_bis"]), (18000, "15.06.2025"))
        zeilen = bericht.uebersicht_zeilen(s)
        i = zeilen.index(["Kranktage (ohne „Krank im Dienst“)", 4])
        self.assertEqual(zeilen[i + 1], ["davon vor Beginn der Erfassung", 4])
        k = zeilen.index(["Stand bis 15.06.2025 (Startwerte)", ""])
        self.assertEqual(zeilen[k + 1:], [["HO-Stunden", "300:00"], ["Büro-Stunden", "240:00"], ["Erholungsurlaub (Tage)", 12], ["Gleittage", 3], ["Kranktage", 4]])
        konfig.setzen({"module_aus": ["krank"]})
        self.assertNotIn(["Kranktage", 4], bericht.uebersicht_zeilen(s))
        for ohne in (bericht.steuer(db, 2026), bericht.steuer(frisch(), 2025)):
            self.assertFalse([z for z in bericht.uebersicht_zeilen(ohne) if z[0].startswith(("Stand bis", "davon vor Beginn"))])
            self.assertEqual((ohne["start"], ohne["stand_bis"]), (None, ""))

    def test_startwerte_block_im_zeitformat(self):
        """Der Block „Stand bis …“ steht im Zeitformat der Übersicht: dezimal 300,00 und 240,00, hh:mm 300:00; 0 Minuten als 0,00 bzw. 00:00.
        Auch in der Excel-Mappe (Befund Codeprüfung Phase 2)."""
        db = datensatz_b()
        s = bericht.steuer(db, 2025, "dezimal")
        zeilen = bericht.uebersicht_zeilen(s, "dezimal")
        k = zeilen.index(["Stand bis 15.06.2025 (Startwerte)", ""])
        self.assertEqual(zeilen[k + 1:k + 3], [["HO-Stunden", "300,00"], ["Büro-Stunden", "240,00"]])
        with mock.patch.object(bericht, "uebersicht_zeilen", wraps=bericht.uebersicht_zeilen) as z:
            dokument.steuer_xlsx(s, "dezimal")
        self.assertEqual(z.call_args.args[1:], ("dezimal",))
        null = {**s, "start": {**s["start"], "ho_min": 0, "dst_min": 0}}
        for zf, text in (("dezimal", "0,00"), ("hhmm", "00:00")):
            z = bericht.uebersicht_zeilen(null, zf)
            self.assertEqual(z[k + 1:k + 3], [["HO-Stunden", text], ["Büro-Stunden", text]], zf)

    def test_steuer_start_ohne_konten(self):
        """Die Übersicht kann an Dritte gehen: „start“ trägt nur ab und die sechs Zählwerte des Blocks (R8), nie Gleitzeit- oder Freizeitkonto;
        auch nicht im JSON der Seite. B: HO 18000, Büro 14400, Urlaub 12, Gleittage 3, Krank 4, Kind krank 0."""
        s = bericht.steuer(datensatz_b(), 2025)
        self.assertEqual(s["start"], {"ab": "2025-06-16", "ho_min": 18000, "dst_min": 14400, "urlaub": 12, "gleittage": 3, "krank": 4, "kind_krank": 0})
        datei = json.dumps(s).encode()
        self.assertNotIn(b"gleitzeit_min", datei)
        self.assertNotIn(b"freizeit_min", datei)

    def test_monat_vor_beginn_text(self):
        """Zeile für den Monatsexport (R6): Mai 2025 endet vor ab 16.06.2025, Juni nicht; ohne Startwerte leer."""
        db = datensatz_b()
        self.assertEqual([bericht.monat(db, 2025, m)["vor_beginn_text"] for m in (5, 6)], ["vor Beginn der Erfassung (ab 16.06.2025)", ""])
        self.assertEqual(bericht.monat(frisch(), 2025, 5)["vor_beginn_text"], "")

    def test_zeitraeume_erst_ab_datum(self):
        """B plus Krank Di 10.06., Mi 11.06. (vor ab) und Di 01.07.2025: nur der 01.07. bildet einen Zeitraum."""
        db = datensatz_b()
        for d in (date(2025, 6, 10), date(2025, 6, 11), date(2025, 7, 1)):
            db.tag_setzen(d, 0, 0, "krank", "")
        s = bericht.steuer(db, 2025)
        self.assertEqual([(z["von"], z["bis"], z["tage"]) for z in s["krank_zeitraeume"]], [("01.07.2025", "01.07.2025", 1)])

    def test_elternzeit_erst_ab_datum(self):
        """Elternzeit-Abschnitt 0 h 02.06.–27.06.2025 mit ab Mo 16.06.: Zeitraum 16.–27.06., 9 Tage (19.06. Fronleichnam), Kennzahl auch 9."""
        db = mit_startwerte(frisch(), date(2025, 6, 16))
        db.abschnitt_speichern(Abschnitt(date(2025, 6, 2), date(2025, 6, 27), 0, "elternzeit", ""))
        s = bericht.steuer(db, 2025)
        self.assertEqual([(z["von"], z["bis"], z["tage"]) for z in s["elternzeit_zeitraeume"]], [("16.06.2025", "27.06.2025", 9)])
        self.assertEqual(s["elternzeit_tage"], 9)

    def test_krank_ueber_feiertag_ein_zeitraum(self):
        """Krank Mo 05.01. und Mi 07.01.2032, dazwischen Di 06.01. Heilige Drei Könige: ein Zeitraum mit 2 Tagen."""
        db = frisch()
        db.tag_setzen(date(2032, 1, 5), 0, 0, "krank", "")
        db.tag_setzen(date(2032, 1, 7), 0, 0, "krank", "")
        self.assertEqual([(z["von"], z["bis"], z["tage"]) for z in bericht.steuer(db, 2032)["krank_zeitraeume"]], [("05.01.2032", "07.01.2032", 2)])

    def test_alle_exportformate_mit_startwerten(self):
        """B über den Server: beide Formate der Übersicht 2025 (Excel, PDF) antworten mit 200; Excel zeigt den Block „Stand bis 15.06.2025“
        und schreibt keine Formel und kein Steuerzeichen (Schutz gegen Formeln, auch mit Startwerten und neuen Arten)."""
        import io
        import re
        import zipfile
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        pruefdaten.befuellen_b(db)
        texte = {}
        for endung in ("xlsx", "pdf"):
            with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/api/steuer/2025.{endung}") as r:
                self.assertEqual(r.status, 200, endung)
                texte[endung] = r.read()
        xlsx = "".join(zipfile.ZipFile(io.BytesIO(texte["xlsx"])).read(n).decode("utf-8") for n in zipfile.ZipFile(io.BytesIO(texte["xlsx"])).namelist())
        self.assertIn("Stand bis 15.06.2025 (Startwerte)", xlsx)
        self.assertNotRegex(xlsx, "<f[ >]|[\x00-\x08\x0b\x0c\x0e-\x1f]")

    def test_xlsx_tage_als_zahl(self):
        """B in Excel: Tage (Urlaub 12, Kranktage 4) sind Zahlen, Stunden bleiben Text hh:mm."""
        import io
        import zipfile
        roh = dokument.steuer_xlsx(bericht.steuer(datensatz_b(), 2025))
        blatt = zipfile.ZipFile(io.BytesIO(roh)).read("xl/worksheets/sheet1.xml").decode("utf-8")
        self.assertIn("<v>12</v>", blatt)
        self.assertNotIn('<t xml:space="preserve">12</t>', blatt)
        self.assertIn("300:00", blatt)

    def test_krank_vor_beginn_in_allen_formaten(self):
        """Fehler 23.11.2026: „Kranktage 2“, Tabelle mit einem Tag; nur die CSV nannte „davon vor Beginn der Erfassung;1“. Jetzt beide Formate (Excel, PDF)
        und die Daten der Seite (start.krank), wenn der Wert > 0 ist; bei 0 und im Folgejahr (Jahreswechsel, Startwerte gelten nur im Jahr von ab) keines."""
        import io
        import json
        import re
        import zipfile
        import zlib
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)

        def holen(jahr, endung) -> bytes:
            """Rohe Exportdatei der Übersicht."""
            with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/api/steuer/{jahr}.{endung}") as r:
                return r.read()

        def text(roh: bytes) -> str:
            """Lesbarer Text: Zip entpackt, PDF-Seiten entpackt, sonst UTF-8."""
            if roh.startswith(b"PK"):
                z = zipfile.ZipFile(io.BytesIO(roh))
                return "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())
            if roh.startswith(b"%PDF"):
                return "".join(zlib.decompress(x).decode("latin-1") for x in re.findall(rb"stream\n(.*?)\nendstream", roh, re.S))
            return roh.decode("utf-8-sig")
        dokumente = ("xlsx", "pdf")
        for krank_start, da in ((1, True), (0, False)):
            mit_startwerte(db, date(2031, 3, 3), krank=krank_start)
            db.tag_setzen(date(2031, 3, 4), 0, 0, "krank", "")
            self.assertEqual(bericht.steuer(db, 2031)["krank"], 1 + krank_start)
            for endung in dokumente:
                self.assertEqual(bericht.KRANK_VOR_BEGINN in text(holen(2031, endung)), da, (krank_start, endung))
            self.assertEqual(bericht.steuer(db, 2031)["start"]["krank"], krank_start)
        for endung in dokumente:                                              # 2032: keine Startwerte mehr
            self.assertNotIn(bericht.KRANK_VOR_BEGINN, text(holen(2032, endung)), endung)
        self.assertIsNone(bericht.steuer(db, 2032)["start"])


def heute_fest(tag: date):
    """bericht.date so ersetzen, dass date.today() den festen Tag liefert (alles andere wie date)."""
    class Fest(date):
        """date mit festem heute."""
        @classmethod
        def today(cls):
            """Der feste Tag."""
            return tag
    return mock.patch.object(bericht, "date", Fest)


class ElternzeitAlsTagesArt(unittest.TestCase):
    """Fund 19.11.2026 (hoch): Die Tages-Art „Elternzeit“ hat kein Soll, kostet also keine Gleitzeit und ist keine geplante Arbeitszeit.
    Kalender BY: Di 27.12.2039 bis Fr 06.01.2040 über den Jahreswechsel; 30.12.2039 Fr, 31.12. Sa, 01.01.2040 So, 06.01.2040 Fr (Hl. Drei Könige)."""

    def test_listen_gleich(self):
        """Eine Liste der Arten ohne Soll: das Konto (ENTFALLEN) ist ABWESEND ohne den Gleittag, „elternzeit“ steht in beiden."""
        self.assertEqual(set(woche.ENTFALLEN), set(regeln.ABWESEND) - {"gleittag"})
        self.assertIn("elternzeit", regeln.ABWESEND)

    def test_konto_soll_und_geplant(self):
        """Elternzeit an jedem Tag vom 27.12.2039 bis 06.01.2040 (0 Minuten). Soll-Tage: 27., 28., 29., 30.12. und 02. bis 05.01. = 8 Tage;
        bisher je 480 Soll, Konto 8 × −480 = −3840. Richtig: Konto 0. Summe 01. bis 06.01.2040 mit Stichtag 01.01.2040: soll_min 0 (bisher 4 × 480 = 1920),
        geplant_min 0 (bisher 1920), elternzeit_tage 4 (02. bis 05.01., der 06.01. ist Feiertag); 2039: 4 Tage (27. bis 30.12.)."""
        db = frisch()
        for d in regeln.tage_im_zeitraum(date(2039, 12, 27), date(2040, 1, 6)):
            db.tag_setzen(d, 0, 0, "elternzeit", "")
        self.assertEqual(woche.konto(db, date(2040, 1, 6)), 0)
        s = regeln.summe(db.tage(2040), set(), [], date(2040, 1, 1), date(2040, 1, 6), stichtag=date(2040, 1, 1))
        self.assertEqual((s["soll_min"], s["geplant_min"], s["elternzeit_tage"]), (0, 0, 4))
        self.assertEqual(regeln.summe(db.tage(2039), set(), [], date(2039, 12, 1), date(2039, 12, 31))["elternzeit_tage"], 4)

    def test_teilzeit_und_woche(self):
        """Teilzeit Mo–Mi 24 h (480 je Tag) im Januar 2040: Elternzeit am Di 03.01. hat kein Soll, Saldo des Tages 0 statt −480; der Monat hat
        Soll-Tage Mo–Mi ohne Feiertag: 02., 03., 04., 09., 10., 11., 16., 17., 18., 23., 24., 25., 30., 31. = 14, davon 13 mit Soll = 6240."""
        a = [Abschnitt(date(2040, 1, 1), date(2040, 1, 31), 24.0, "teilzeit", "Mo,Di,Mi")]
        t = regeln.Tag(date(2040, 1, 3), art="elternzeit")
        self.assertEqual(woche.saldo_tag(t.datum, t, set(), a), 0)
        s = regeln.summe([t], set(), a, date(2040, 1, 1), date(2040, 1, 31), stichtag=date(2040, 2, 1))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (14, 6240))

    def test_schaltjahr(self):
        """Mi 29.02.2040 (Schaltjahr) mit Art Elternzeit: Saldo des Tages 0 (bisher −480), im Februar 1 Tag in Elternzeit und Soll 0 für den Tag:
        Februar 2040 hat 21 Werktage (01.–29.02., kein Feiertag in BY; Faschingsdienstag 14.02. mit 4 h), Soll 19 × 480 + 240 = 9360."""
        t = regeln.Tag(date(2040, 2, 29), art="elternzeit")
        self.assertEqual(woche.saldo_tag(t.datum, t, set(), []), 0)
        s = regeln.summe([t], set(), [], date(2040, 2, 1), date(2040, 2, 29), stichtag=date(2040, 3, 1))
        self.assertEqual((s["elternzeit_tage"], s["soll_tage"], s["soll_min"]), (1, 21, 9360))


    def test_mit_minuten(self):
        """Elternzeit am Mi 29.02.2040 mit 120 Minuten HO (Grenzfall, nicht im Pflichtenheft): Soll des Tages 0, die Minuten zählen als Ist.
        Saldo des Tages 120 − 0 = +120; Februar: ho_min 120, ho_tage 1, elternzeit_tage 1, Soll weiter 19 × 480 + 240 = 9360, Quote 120 / 120 = 100 %."""
        t = regeln.Tag(date(2040, 2, 29), ho=120, art="elternzeit")
        self.assertEqual(woche.saldo_tag(t.datum, t, set(), []), 120)
        s = regeln.summe([t], set(), [], date(2040, 2, 1), date(2040, 2, 29), stichtag=date(2040, 3, 1))
        self.assertEqual((s["ho_min"], s["ho_tage"], s["elternzeit_tage"], s["soll_min"], s["quote"]), (120, 1, 1, 9360, 1.0))

class WochenSaldoMitGleittag(unittest.TestCase):
    """Fund 19.11.2026 (klein): „Saldo der Woche“ rechnet wie das Konto, der Gleittag kostet sein Soll."""

    def test_abgelaufene_woche(self):
        """KW 47/2025 (Mo 17. bis So 23.11.2025, in BY ohne Feiertag, vergangen): Mo–Do je 480 Büro, Fr 21.11. Gleittag.
        Ist 4 × 480 = 1920, Soll fürs Konto 5 × 480 = 2400: Saldo −480 in beiden Zeilen (bisher saldo_woche_min 0).
        Die zu arbeitende Zeit der Woche (soll_woche) bleibt 4 × 480 = 1920 = 32:00."""
        db = frisch()
        for n in range(4):
            db.tag_setzen(date(2025, 11, 17 + n), 0, 480, "", "")
        db.tag_setzen(date(2025, 11, 21), 0, 0, "gleittag", "")
        w = bericht.woche(db, 2025, 47)
        self.assertEqual((w["saldo_woche_min"], w["saldo_min"], w["soll_woche"]), (-480, -480, "32:00"))
        self.assertEqual(woche.konto(db, date(2025, 11, 23)), -480)

    def test_kuenftige_woche_ganzes_soll(self):
        """Künftige Woche KW 9/2038 (Mo 01.03. bis So 07.03.2038, ohne Feiertag; der Faschingsdienstag ist am 09.03.) mit Gleittag am Fr 05.03.,
        sonst leer: saldo_woche_min = 0 − 5 × 480 = −2400 (bisher −1920, weil der Gleittag fehlte), soll_woche_min 4 × 480 = 1920."""
        db = frisch()
        db.tag_setzen(date(2038, 3, 5), 0, 0, "gleittag", "")
        w = bericht.woche(db, 2038, 9)
        self.assertEqual((w["saldo_woche_min"], w["soll_woche_min"]), (-2400, 1920))


    def test_woche_ueber_den_jahreswechsel(self):
        """KW 1/2041 (Mo 31.12.2040 bis So 06.01.2041): Mo Silvester frei, Di 01.01. Neujahr, So 06.01. Hl. Drei Könige; Soll-Tage Mi 02., Do 03., Fr 04.01.
        Mi und Do je 480 Büro, Fr Gleittag: Ist 960, Soll fürs Konto 3 × 480 = 1440, saldo_woche_min −480; soll_woche_min 2 × 480 = 960.
        Konto am So 06.01.2041 (Beginn erster Eintrag 02.01.) ebenfalls −480."""
        db = frisch()
        db.tag_setzen(date(2041, 1, 2), 0, 480, "", "")
        db.tag_setzen(date(2041, 1, 3), 0, 480, "", "")
        db.tag_setzen(date(2041, 1, 4), 0, 0, "gleittag", "")
        w = bericht.woche(db, 2041, 1)
        self.assertEqual((w["saldo_woche_min"], w["soll_woche_min"]), (-480, 960))
        self.assertEqual(woche.konto(db, date(2041, 1, 6)), -480)

class FreieTageUndLimits(unittest.TestCase):
    """Fund 19.11.2026 (mittel): Angesparter Urlaub, Gleittag und Familientag an freien Tagen. Konto, Limit und Bericht zählen dieselben Tage
    (Zählregel Werktag), und die Eingabe an einem freien Tag wird abgelehnt. Kalender: Mi 21.11., Do 22.11., Fr 23.11., Sa 24.11., Mo 26.11.2040."""

    def setUp(self):
        """Setzt die Einstellungen nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)

    def test_angespart_nur_werktage(self):
        """Konto 2040 mit 5 Tagen, angespart am Sa 24.11. (alter Eintrag) und Mo 26.11.: genommen 1 (bisher 2), Rest 5 − 1 = 4,
        gleich angespart_genommen_jahr 1 im Bericht."""
        db = frisch()
        db.konto_setzen(2040, 5)
        db.tag_setzen(date(2040, 11, 24), 0, 0, "angespart", "", 2040)
        db.tag_setzen(date(2040, 11, 26), 0, 0, "angespart", "", 2040)
        self.assertEqual(bericht.angespart_genommen(db), {2040: 1})
        u = bericht.urlaub_stand(db, 2040)
        self.assertEqual((u["konten"][0]["genommen"], u["konten"][0]["rest"], u["angespart_genommen_jahr"]), (1, 4, 1))

    def test_eingabe_nur_an_werktagen(self):
        """Urlaub, angesparter Urlaub, Gleittag und Familientag am Sa 24.11.2040, am Feiertag 25.12.2040 und am eigenen freien Tag Mi 21.11.2040: Fehler.
        Am Mo 26.11.2040 angenommen (0 Minuten)."""
        for art in ("urlaub", "angespart", "gleittag", "familientag"):
            for d in (date(2040, 11, 24), date(2040, 12, 25), date(2040, 11, 21)):
                with self.assertRaisesRegex(ValueError, f"^{regeln.ARTEN[art]} nur an Werktagen"):
                    regeln.ganzen_tag_pruefen(d, art, 0, {date(2040, 11, 21)}, [], {})
            regeln.ganzen_tag_pruefen(date(2040, 11, 26), art, 0, {date(2040, 11, 21)}, [], {})

    def test_limit_zaehlt_wie_der_bericht(self):
        """Höchstens 2 Gleittage: Gleittag am Mi 21.11. und Do 22.11.2040. Wird der 21.11. ein eigener freier Tag, zählt er weder im Bericht
        (gleittage 1) noch im Limit: Fr 23.11. geht (bisher 1 < 2). Ohne den freien Tag: bisher 2, Fehler. Familientage (Limit 1) genauso."""
        konfig.setzen({"gleittage_max": 2, "familientage_max": 1})
        frei = {date(2040, 11, 21)}
        arten = {date(2040, 11, 21): "gleittag", date(2040, 11, 22): "gleittag"}
        s = regeln.summe([regeln.Tag(d, art=a) for d, a in arten.items()], frei, [], date(2040, 1, 1), date(2040, 12, 31))
        self.assertEqual(s["gleittage"], 1)
        regeln.ganzen_tag_pruefen(date(2040, 11, 23), "gleittag", 0, frei, [], arten)
        with self.assertRaisesRegex(ValueError, r"^Höchstens 2 Gleittage pro Jahr \(2040: schon 2 eingetragen\)$"):
            regeln.ganzen_tag_pruefen(date(2040, 11, 23), "gleittag", 0, set(), [], arten)
        familie = {date(2040, 11, 21): "familientag"}
        regeln.ganzen_tag_pruefen(date(2040, 11, 23), "familientag", 0, frei, [], familie)
        with self.assertRaisesRegex(ValueError, r"^Höchstens 1 Familientage pro Jahr \(2040: schon 1 eingetragen\)$"):
            regeln.ganzen_tag_pruefen(date(2040, 11, 23), "familientag", 0, set(), [], familie)


    def test_werktag_schaltjahr_und_heiligabend(self):
        """Mo 29.02.2044 (Schaltjahr, kein Feiertag; Fasching erst Di 01.03., Ostern 17.04. − 47) ist Werktag: alle vier Arten angenommen.
        Do 24.12.2043 und Do 31.12.2043 sind laut Regeln frei: Fehler. Angespart (Konto 2043, 5 Tage) am 24.12.2043 und am 29.02.2044: genommen 1."""
        for art in ("urlaub", "angespart", "gleittag", "familientag"):
            regeln.ganzen_tag_pruefen(date(2044, 2, 29), art, 0, set(), [], {})
            for d in (date(2043, 12, 24), date(2043, 12, 31)):
                with self.assertRaisesRegex(ValueError, f"^{regeln.ARTEN[art]} nur an Werktagen"):
                    regeln.ganzen_tag_pruefen(d, art, 0, set(), [], {})
        db = frisch()
        db.konto_setzen(2043, 5)
        db.tag_setzen(date(2043, 12, 24), 0, 0, "angespart", "", 2043)
        db.tag_setzen(date(2044, 2, 29), 0, 0, "angespart", "", 2043)
        self.assertEqual(bericht.angespart_genommen(db), {2043: 1})

class KrankphaseUeberJahreswechsel(unittest.TestCase):
    """Fund 19.11.2026 (mittel): Eine Krankphase über den Jahreswechsel zählt ganz, „Attest fehlt“ und der Eintrag unter „Zu tun“ kommen.
    Kalender BY: Do 27.12., Fr 28.12.2040, Mo 31.12. (Silvester frei), Di 01.01.2041 (Neujahr), Mi 02.01., Do 03.01., Fr 04.01.2041."""

    def _db(self):
        """Krank ohne Attest am 27. und 28.12.2040 sowie am 02., 03. und 04.01.2041."""
        db = frisch()
        for d in (date(2040, 12, 27), date(2040, 12, 28), date(2041, 1, 2), date(2041, 1, 3), date(2041, 1, 4)):
            db.tag_setzen(d, 0, 0, "krank", "")
        return db

    def test_attest_fehlt_im_neuen_jahr(self):
        """Heute Fr 04.01.2041: 5 gezählte Tage in Folge, der 4. (03.01.) und 5. (04.01.) brauchen ein Attest: attest_fehlt 2 (bisher 0).
        Die Phase zählt über den Jahreswechsel, gezeigt wird sie im Jahr gekappt: 02. bis 04.01.2041 mit 3 Tagen, Status fehlt; Liste und Kranktage
        2041 sind 3, so wie die Summe der Phasen."""
        from kern import zutun
        db = self._db()
        with heute_fest(date(2041, 1, 4)):
            k = bericht.krank(db, 2041)
            ids = [e["id"] for e in zutun.eintraege(db, date(2041, 1, 4), {})]
        self.assertEqual((k["attest_fehlt"], k["kranktage"], len(k["liste"])), (2, 3, 3))
        self.assertEqual([(p["von"], p["bis"], p["tage"], p["status"]) for p in k["phasen"]], [("2041-01-02", "2041-01-04", 3, "fehlt")])
        self.assertIn("attest-fehlt", ids)

    def test_altes_jahr_zeigt_dieselbe_phase(self):
        """Dieselbe Phase aus Sicht von 2040: Liste 2 Tage ohne Hinweis (die fehlenden Atteste liegen in 2041), Kranktage 2, Phase 27. bis 28.12.2040
        mit 2 Tagen, Status fehlt (der 4. und 5. Tag der ganzen Phase liegen in 2041)."""
        db = self._db()
        with heute_fest(date(2041, 1, 4)):
            k = bericht.krank(db, 2040)
        self.assertEqual((k["attest_fehlt"], k["kranktage"], len(k["liste"])), (0, 2, 2))
        self.assertEqual([(p["von"], p["bis"], p["tage"], p["status"]) for p in k["phasen"]], [("2040-12-27", "2040-12-28", 2, "fehlt")])

    def test_vergangene_phase_und_trenner(self):
        """Heute Mo 07.01.2041: Die Phase liegt zurück, kein Hinweis mehr (Status ohne). Mit Arbeit am Mi 02.01.2041 statt Krank trennt der Arbeitstag:
        zwei Phasen (27.–28.12.2040 mit 2 Tagen, 03.–04.01.2041 mit 2 Tagen), 2041 sieht nur die zweite."""
        db = self._db()
        with heute_fest(date(2041, 1, 7)):
            self.assertEqual(bericht.krank(db, 2041)["phasen"][0]["status"], "ohne")
        db.tag_setzen(date(2041, 1, 2), 0, 480, "", "")
        with heute_fest(date(2041, 1, 4)):
            k = bericht.krank(db, 2041)
        self.assertEqual([(p["von"], p["tage"]) for p in k["phasen"]], [("2041-01-03", 2)])


class PlanungUeberJahreswechsel(unittest.TestCase):
    """Fund 19.11.2026 (klein): Die Vorschau rechnet über den Jahreswechsel mit dem ganzen Plan. Seit dem Zusammenführen mit strang/planung
    gilt dessen Form: „vor“ ist der Stand heute (wie die Seite Urlaub), „nach“ der Stand nach dem ganzen Plan.
    Kalender BY: 21.12.2041 Sa; Werktage bis 31.12.: Mo 23., Fr 27., Mo 30. (24. und 31. frei, 25./26. Feiertag) = 3;
    2042: Do 02., Fr 03., Di 07., Mi 08.01. (01.01. Neujahr, 06.01. Hl. Drei Könige, 04./05. Wochenende) = 4."""

    def test_angespart(self):
        """Konto 2040 mit 5 Tagen (nutzbar bis 2043), ein Konto für beide Jahre: vor je 5. Der Plan bucht 3 + 2 Tage, danach ist 2041 nichts mehr frei (0);
        2042 fehlen 4 − 2 = 2 Tage (−2), also gesperrt."""
        db = frisch()
        db.konto_setzen(2040, 5)
        v = planung.vorschau(db, "angespart", date(2041, 12, 21), date(2042, 1, 8), heute=date(2041, 12, 1))
        self.assertEqual([(j["jahr"], j["neu"], j["vor"], j["nach"]) for j in v["jahre"]], [(2041, 3, 5, 0), (2042, 4, 5, -2)])
        self.assertTrue(v["gesperrt"])

    def test_resturlaub(self):
        """Anspruch 2041 2 Tage, ein Arbeitstag am Mo 07.01.2041 (erstes Jahr): Rest 2041 = 2, nach 2 − 3 = −1. Übertrag 2042 automatisch
        heute 2: 2042 vor 30 + 2 = 32; nach dem Plan max(0, −1) = 0, also nach 30 + 0 − 4 = 26."""
        db = frisch()
        db.tag_setzen(date(2041, 1, 7), 0, 480, "", "")
        db.jahr_setzen(2041, 2, [])
        v = planung.vorschau(db, "urlaub", date(2041, 12, 21), date(2042, 1, 8), heute=date(2041, 12, 1))
        self.assertEqual([(j["jahr"], j["vor"], j["nach"]) for j in v["jahre"]], [(2041, 2, -1), (2042, 32, 26)])

    def test_resturlaub_teilweise_uebertragen(self):
        """Anspruch 2041 10 Tage: Rest 10, nach 7; 2042 vor 30 + 10 = 40, nach dem Plan Übertrag 7: 30 + 7 − 4 = 33.
        Mit Übertrag 2042 von Hand (5) ändert der Plan nichts: vor 35."""
        db = frisch()
        db.tag_setzen(date(2041, 1, 7), 0, 480, "", "")
        db.jahr_setzen(2041, 10, [])
        v = planung.vorschau(db, "urlaub", date(2041, 12, 21), date(2042, 1, 8), heute=date(2041, 12, 1))
        self.assertEqual([(j["jahr"], j["vor"], j["nach"]) for j in v["jahre"]], [(2041, 10, 7), (2042, 40, 33)])
        db.uebertrag_setzen(2042, 5)
        v = planung.vorschau(db, "urlaub", date(2041, 12, 21), date(2042, 1, 8), heute=date(2041, 12, 1))
        self.assertEqual(v["jahre"][1]["vor"], 35)


    def test_resturlaub_schaltjahr(self):
        """Erstes Jahr 2040 ist ein Schaltjahr (366 Tage). Plan Do 27.12.2040 bis Di 08.01.2041: Werktage 2040 Do 27., Fr 28. (31.12. frei) = 2;
        2041 Mi 02., Do 03., Fr 04., Mo 07., Di 08. (01.01. Neujahr, 05./06. Wochenende) = 5. Anspruch 2040 4 Tage, Arbeitstag Mo 09.01.2040:
        2040 vor 4, nach 4 − 2 = 2; 2041 vor 30 + 4 = 34, nach dem Plan Übertrag 2, also 30 + 2 − 5 = 27."""
        db = frisch()
        db.tag_setzen(date(2040, 1, 9), 0, 480, "", "")
        db.jahr_setzen(2040, 4, [])
        v = planung.vorschau(db, "urlaub", date(2040, 12, 27), date(2041, 1, 8), heute=date(2040, 12, 1))
        self.assertEqual([(j["jahr"], j["neu"], j["vor"], j["nach"]) for j in v["jahre"]], [(2040, 2, 4, 2), (2041, 5, 34, 27)])


class ExporteNeueRegeln(unittest.TestCase):
    """Exporte über den Server für R3 (aufgefüllt), R4b (eigene Feiertage), R5 (neue Arten) und R8 (JSON/XML ohne alte Listen).
    Der Zeitraum-Text in allen zehn Formaten steht schon in test_neu.test_alle_exportformate_zeigen_zeitraeume."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def _holen(self, fuellen, pfad) -> str:
        """Wegwerf-Server auf freiem Anschluss, Daten mit fuellen(db), Antwort als Text (Excel: alle Teile der Mappe entpackt)."""
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        fuellen(db)
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}{pfad}") as r:
            roh = r.read()
        if roh.startswith(b"PK"):
            mappe = zipfile.ZipFile(io.BytesIO(roh))
            return "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist())
        return roh.decode("utf-8-sig")

    def test_monat_export_zeigt_aufgefuellt(self):
        """Prüfdatensatz A, Mi 15.02.2023 „Krank im Dienst“ mit Büro 03:00: 05:00 aufgefüllt (Tagessoll 08:00) in CSV, Daten der Seite und Excel;
        ein voller Tag (Di 21.02., Faschingsdienstag, HO 04:00 = Soll) hat keinen Wert."""
        csv = self._holen(pruefdaten.befuellen, "/api/monat/2023/2.csv").split("\r\n")
        kopf = csv[0].split(";")
        zeile = lambda iso: dict(zip(kopf, next(z for z in csv if z.startswith(iso)).split(";")))
        self.assertEqual((zeile("2023-02-15")["aufgefuellt"], zeile("2023-02-21")["aufgefuellt"]), ("05:00", ""))
        tage = json.loads(self._holen(pruefdaten.befuellen, "/api/monat/2023/2"))["tage"]
        self.assertEqual(next(t["aufgefuellt"] for t in tage if t["datum"] == "2023-02-15"), "05:00")
        self.assertIn("aufgefüllt 05:00", self._holen(pruefdaten.befuellen, "/api/monat/2023/2.xlsx"))

    def test_monat_export_name_eigener_feiertag(self):
        """Eigener freier Tag Mo 10.01.2028 „Betriebsausflug“: Name in der Spalte feiertag der CSV und in Excel."""
        def f(db):
            """Trägt 2028 einen eigenen freien Tag (Betriebsausflug) am 10.01. ein."""
            db.jahr_setzen(2028, 30, [date(2028, 1, 10)], namen={date(2028, 1, 10): "Betriebsausflug"})
        self.assertIn("2028-01-10;Mo;Betriebsausflug;nein;", self._holen(f, "/api/monat/2028/1.csv"))
        self.assertIn("Betriebsausflug", self._holen(f, "/api/monat/2028/1.xlsx"))

    def test_kalender_fasst_ueber_eigenen_feiertag_zusammen(self):
        """Urlaub Mi 09. und Fr 11.03.2033, eigener freier Tag Do 10.03.: ein Termin; ohne den eigenen Tag zwei."""
        def urlaub(db):
            """Trägt Urlaub am 09.03. und 11.03.2033 ein."""
            db.tag_setzen(date(2033, 3, 9), 0, 0, "urlaub", "")
            db.tag_setzen(date(2033, 3, 11), 0, 0, "urlaub", "")

        def mit_eigenem(db):
            """Trägt einen eigenen freien Tag am 10.03.2033 und den Urlaub drumherum ein."""
            db.jahr_setzen(2033, 30, [date(2033, 3, 10)], namen={date(2033, 3, 10): "Geheimer Name"})
            urlaub(db)
        ics = self._holen(mit_eigenem, "/api/kalender/2033.ics?arten=urlaub")
        self.assertEqual(ics.count("BEGIN:VEVENT"), 1)
        self.assertNotIn("Geheimer Name", ics)                                  # Namen eigener Feiertage gehen nicht in die Datei
        self.assertEqual(self._holen(urlaub, "/api/kalender/2033.ics?arten=urlaub").count("BEGIN:VEVENT"), 2)

    def test_kalender_fasst_ueber_jaehrlichen_feiertag_zusammen(self):
        """Regel feiertage_eigen „03-10“ ab 2033: Urlaub Mi 09. und Fr 11.03.2033 ergibt einen Termin."""
        def f(db):
            """Setzt einen eigenen Feiertag am 10.03. und trägt den Urlaub drumherum ein."""
            konfig.setzen({"feiertage_eigen": [["03-10", "Stadtfest"]]})          # nach server.erstellen, das die Regeln aus der Datenbank lädt
            db.tag_setzen(date(2033, 3, 9), 0, 0, "urlaub", "")
            db.tag_setzen(date(2033, 3, 11), 0, 0, "urlaub", "")
        self.assertEqual(self._holen(f, "/api/kalender/2033.ics?arten=urlaub").count("BEGIN:VEVENT"), 1)

    def test_kalender_export_neue_arten(self):
        """R5: Kind krank Mo 23.06., Sonderurlaub Di 24.06.2025: zwei Termine mit sichtbarem Namen; ohne Auswahl sind sie auch dabei."""
        def f(db):
            """Trägt einen Tag Kind krank und einen Tag Sonderurlaub im Juni 2025 ein."""
            db.tag_setzen(date(2025, 6, 23), 0, 0, "kind_krank", "")
            db.tag_setzen(date(2025, 6, 24), 0, 0, "sonderurlaub_tag", "")
        for pfad in ("/api/kalender/2025.ics?arten=sonderurlaub_tag,kind_krank", "/api/kalender/2025.ics"):
            ics = self._holen(f, pfad)
            self.assertIn("SUMMARY:Kind krank", ics, pfad)
            self.assertIn("SUMMARY:Sonderurlaub", ics, pfad)
            self.assertEqual(ics.count("BEGIN:VEVENT"), 2, pfad)

    def test_json_ohne_alte_listen(self):
        """R8: Die Daten der Übersicht (GET /api/steuer/<J>) tragen nur die Zeiträume, nicht die alten Listen krank_liste und elternzeit_liste;
        Prüfdatensatz A 2023 hat Kranktage, die Zeiträume stehen in der Antwort."""
        text = self._holen(pruefdaten.befuellen, "/api/steuer/2023")
        self.assertIn("krank_zeitraeume", text)
        self.assertNotIn("krank_liste", text)
        self.assertNotIn("elternzeit_liste", text)



class AbschnittWeg(unittest.TestCase):
    """R4: weg (1/2/3) und Minuten je Tag eines Abschnitts für die Antwort GET /api/abschnitte; dieselbe Unterscheidung wie arbeitstage_am."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_drei_wege(self):
        """Weg 3: Mo 8, Di 6, Mi 4 = {Mo: 480, Di: 360, Mi: 240}, Wochensoll 1080. Weg 1: 30 h ohne Tage, keine Minuten je Tag.
        Weg 2: 21 h an Mo, Di, Mi. Elternzeit 0 h ohne Tage ist Weg 2 (Weg 1 braucht Wochenstunden über 0), Wochensoll 0."""
        w3 = Abschnitt(date(2025, 9, 1), date(2025, 12, 31), 18.0, "teilzeit", "Mo,Di,Mi", tagesminuten="Mo:480,Di:360,Mi:240")
        w1 = Abschnitt(date(2025, 10, 1), date(2025, 10, 31), 30.0, "teilzeit", "")
        w2 = Abschnitt(date(2023, 7, 1), date(2023, 7, 31), 21.0, "teilzeit", "Mo,Di,Mi")
        ez = Abschnitt(date(2026, 1, 1), date(2026, 12, 31), 0.0, "elternzeit", "")
        self.assertEqual([regeln.weg(a) for a in (w1, w2, w3, ez)], [1, 2, 3, 2])
        self.assertEqual([regeln.tagessoll_min(date(2025, 9, t), [w3]) for t in (1, 2, 3, 4)], [480, 360, 240, 0])
        self.assertEqual([regeln.wochensoll_min(a) for a in (w1, w2, w3, ez)], [1800, 1260, 1080, 0])

    def test_null_minuten_aus_sync_und_kopie(self):
        """Weg 3 mit Di 0 (nur über Synchronisierung oder Sicherung möglich): weiter Weg 3, Di ist kein Arbeitstag, Tagessoll Mo 480, Di 0.
        Die ungenutzte öffentliche Lesefunktion minuten_je_tag ist entfernt (Fund K8)."""
        a = Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 8.0, "teilzeit", "Mo", tagesminuten="Mo:480,Di:0")
        self.assertEqual((regeln.weg(a), regeln.arbeitstage_am(date(2031, 3, 11), a)), (3, ["Mo"]))
        self.assertEqual([regeln.tagessoll_min(date(2031, 3, t), [a]) for t in (10, 11)], [480, 0])
        self.assertFalse(hasattr(regeln, "minuten_je_tag"))


class FeiertagListe(unittest.TestCase):
    """R4b: feiertage.liste für die Karte (GET /api/feiertage/<J>): je Tag datum, name, quelle (gesetzlich, jaehrlich, einmalig, abgewaehlt), frei.
    Bayern 2027: Neujahr Fr 01.01., Hl. Drei Könige 06.01., Karfreitag 26.03., Ostermontag 29.03., 01.05., Himmelfahrt 06.05., Pfingstmontag 17.05.,
    Fronleichnam Do 27.05., 03.10., Allerheiligen Mo 01.11., 25.12., 26.12. = 12 Tage (Mariä Himmelfahrt ab Werk aus)."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_vier_quellen_sortiert(self):
        """Ab 2027 Fronleichnam abgewählt und „12-30 Betriebsruhe“ jährlich; einmalig Mo 14.06.2027 „Umzug“ und Di 15.06. ohne Namen (alte Daten).
        2027: 12 Tage + Betriebsruhe + 2 einmalige = 15, nach Datum; Fronleichnam steht als abgewählt da und ist nicht frei.
        Heiligabend und Silvester haben eigene Schalter und stehen nicht in der Liste."""
        konfig.aendern({"feiertage_aus": ["Fronleichnam"], "feiertage_eigen": [["12-30", "Betriebsruhe"]]}, "ab_datum_folgend", "2027-01-01")
        einmalige = [{"datum": date(2027, 6, 14), "name": "Umzug"}, {"datum": date(2027, 6, 15), "name": ""}]
        liste = feiertage.liste(2027, einmalige)
        self.assertEqual(len(liste), 15)
        self.assertEqual([x["datum"] for x in liste], sorted(x["datum"] for x in liste))
        nach_tag = {x["datum"]: (x["name"], x["quelle"], x["frei"]) for x in liste}
        self.assertEqual(nach_tag["2027-01-01"], ("Neujahr", "gesetzlich", True))
        self.assertEqual(nach_tag["2027-05-27"], ("Fronleichnam", "abgewaehlt", False))
        self.assertEqual(nach_tag["2027-12-30"], ("Betriebsruhe", "jaehrlich", True))
        self.assertEqual((nach_tag["2027-06-14"], nach_tag["2027-06-15"]), (("Umzug", "einmalig", True), ("Eigener freier Tag", "einmalig", True)))
        self.assertNotIn("2027-12-24", nach_tag)

    def test_jahreswechsel_und_version_mitten_im_jahr(self):
        """Regeln ab Do 01.07.2027: Fronleichnam und Allerheiligen abgewählt. Jeder Tag folgt der Version, die an ihm gilt:
        Fronleichnam 27.05.2027 (vorher) bleibt gesetzlich, Allerheiligen 01.11.2027 ist abgewählt; 2026 (Fronleichnam 04.06.) unverändert gesetzlich."""
        konfig.aendern({"feiertage_aus": ["Fronleichnam", "Allerheiligen"]}, "ab_datum_folgend", "2027-07-01")
        j27 = {x["datum"]: x["quelle"] for x in feiertage.liste(2027, [])}
        self.assertEqual((j27["2027-05-27"], j27["2027-11-01"]), ("gesetzlich", "abgewaehlt"))
        self.assertEqual({x["datum"]: x["quelle"] for x in feiertage.liste(2026, [])}["2026-06-04"], "gesetzlich")

    def test_schaltjahr(self):
        """„02-29 Schalttag“ jährlich: 2028 in der Liste (jaehrlich, frei), 2027 nicht (kein Ersatztag, kein Fehler)."""
        konfig.setzen({"feiertage_eigen": [["02-29", "Schalttag"]]})
        self.assertIn({"datum": "2028-02-29", "name": "Schalttag", "quelle": "jaehrlich", "frei": True}, feiertage.liste(2028, []))
        self.assertEqual([x for x in feiertage.liste(2027, []) if x["datum"].startswith("2027-02")], [])


class UrlaubUeberAnspruch(unittest.TestCase):
    """Urlaub über dem Anspruch: der Rest wird negativ (keine Sperre im Rechenkern, „Daten prüfen“ meldet ihn), der Übertrag ins Folgejahr nie unter 0."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_rest_negativ_uebertrag_null(self):
        """Anspruch 2027 von Hand 2 Tage. Urlaub an Fr 01.01. (Neujahr), Mo 04., Di 05., Mi 06. (Hl. Drei Könige), Do 07., Sa 09.01.2027:
        Werktage 04., 05., 07. = 3, also Rest 2 − 3 = −1, im Verlauf ab Januar −1. Soll Januar 2027: 21 Werktage − 2 Feiertage = 19, ohne
        3 Urlaubstage 16 × 480 = 7680. 2028 (Schaltjahr): Übertrag automatisch max(0, −1) = 0, Rest 30."""
        db = frisch()
        db.jahr_setzen(2027, 2, [])
        for t in (1, 4, 5, 6, 7, 9):
            db.tag_setzen(date(2027, 1, t), 0, 0, "urlaub", "")
        u = bericht.urlaub_stand(db, 2027)
        self.assertEqual((u["genommen"], u["rest"], u["verlauf"][0]["rest_nach"], u["verlauf"][11]["rest_nach"]), (3, -1, -1, -1))
        self.assertEqual(bericht.monat(db, 2027, 1)["summe"]["soll_min"], 7680)
        n = bericht.urlaub_stand(db, 2028)
        self.assertEqual((n["uebertrag"], n["uebertrag_auto"], n["rest"]), (0, 0, 30))


class SamstagMitArbeit(unittest.TestCase):
    """U22 (a), Entscheidung „Rechnung bleibt“: Arbeit am Samstag zählt minutengenau in die Quote und als gearbeiteter Tag in rate_auto,
    hat kein Soll und geht im Gleitzeit-Konto auf 0 (sie zählt zum Freizeitkonto)."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def _db(self):
        """Mo 01.03.2021 Büro 480, Di 02.03. HO 480, Sa 06.03. HO 120 (März 2021: 23 Werktage, kein Feiertag)."""
        db = frisch()
        db.tag_setzen(date(2021, 3, 1), 0, 480, "", "")
        db.tag_setzen(date(2021, 3, 2), 480, 0, "", "")
        db.tag_setzen(date(2021, 3, 6), 120, 0, "", "")
        return db

    def test_quote_und_soll(self):
        """HO 600, Büro 480, Ist 1080, Quote 600 / 1080 = 55,56 %; Soll 23 × 480 = 11040 (Samstag ohne Soll); HO-Tage 2 (Di und Sa), Büro-Tage 1.
        Samstag: ist_min 120, Soll fürs Konto 0, Saldo 0, Freizeitkonto +120."""
        db = self._db()
        m = bericht.monat(db, 2021, 3)
        s = m["summe"]
        self.assertEqual((s["ho_min"], s["ist_min"], s["soll_min"], s["ho_tage"], s["dst_tage"], m["text"]["quote"]), (600, 1080, 11040, 2, 1, "55,56 %"))
        sa = m["tage"][5]
        self.assertEqual((sa["wochenende"], sa["ist_min"], sa["soll_konto_min"], sa["saldo_konto_min"]), (True, 120, 0, 0))
        self.assertEqual(woche.freizeit_tag(date(2021, 3, 6), regeln.Tag(date(2021, 3, 6), ho=120), frozenset(), []), 120)

    def test_rate_auto_zaehlt_samstag(self):
        """Prognose März 2021, heute Mo 08.03.: gearbeitet 3 Tage (Mo Büro, Di HO, Sa HO), Büro-Anteil 1 / 3 × 5 Arbeitstage = 1,67, gerundet 1,7
        (ohne den Samstag wäre es 1 / 2 × 5 = 2,5)."""
        db = self._db()
        h = bericht.hochrechnung(db.tage(2021), set(), [], date(2021, 3, 1), date(2021, 3, 31), heute=date(2021, 3, 8))
        self.assertEqual(h["rate_auto"], 1.7)


class LaufendeUhr(unittest.TestCase):
    """U22 (b): Die laufende Stempeluhr ist noch kein gespeicherter Tag. Monat, Woche, Quote und Konto zählen sie erst nach „Gehen“,
    gebucht auf den Tag des Beginns, auch über Mitternacht."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_zaehlt_erst_nach_gehen_ueber_mitternacht(self):
        """Kommen HO Mi 11.03.2037 22:00: Monat, Woche (KW 11) und Konto ohne die Zeit (Ist 0, Quote ohne Wert, Konto wie vor dem Kommen).
        Gehen Do 12.03. 01:00: 180 Minuten (unter 6 Stunden, keine Pause) am Mi 11.03., Kommen 22:00, Gehen 25:00; Do 12.03. bleibt leer.
        Konto am 11.03.: erster Eintrag, 180 − 480 = −300."""
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})   # Nachtarbeit ohne Regelarbeitszeit (sonst Kappzeit nach 20:00); über Mitternacht nur mit der Regel (ab Werk aus, Entscheidung des Entwicklers vom 24.11.2026)
        self.addCleanup(konfig.zuruecksetzen)
        db = frisch()
        vorher = woche.konto(db, date(2037, 3, 11))
        stempel.start(db, "ho", datetime(2037, 3, 11, 22, 0))
        m = bericht.monat(db, 2037, 3)
        self.assertEqual((m["tage"][10]["ist_min"], m["summe"]["ist_min"], m["summe"]["quote"]), (0, 0, None))
        self.assertEqual((bericht.woche(db, 2037, 11)["ist_min"], woche.konto(db, date(2037, 3, 11))), (0, vorher))
        stempel.stop(db, datetime(2037, 3, 12, 1, 0))
        mi, do = bericht.monat(db, 2037, 3)["tage"][10:12]
        self.assertEqual((mi["ist_min"], mi["ho"], mi["kommen"], mi["gehen"], do["ist_min"]), (180, "03:00", "22:00", "25:00", 0))
        self.assertEqual((bericht.woche(db, 2037, 11)["ist_min"], woche.konto(db, date(2037, 3, 11))), (180, -300))


class OhneVermerkJeTag(unittest.TestCase):
    """Monat und Woche liefern je Tag keinen Vermerk und kein „geprüft“ mehr (entfernt am 26.11.2026); eine alte, belegte Spalte ändert keine Rechnung."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    @staticmethod
    def alte_spalte(db, vermerk: str) -> None:
        """Belegt die Spalte vermerk einer alten Version an allen Tagen (die App liest sie nicht)."""
        with sqlite3.connect(db.pfad) as con:
            con.execute("ALTER TABLE tag ADD COLUMN vermerk TEXT NOT NULL DEFAULT ''")
            con.execute("UPDATE tag SET vermerk=?", (vermerk,))
        db._geaendert()

    def test_monat_ohne_vermerk(self):
        """Mi 12.03.2031 Büro 480, alte Spalte „dienstreise“; Di 11.03. ohne Eintrag. Saldo am 12.03. 480 − 480 = 0."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 12), 0, 480, "", "")
        self.alte_spalte(db, "dienstreise")
        tage = bericht.monat(db, 2031, 3)["tage"]
        self.assertEqual((tage[11]["dst"], tage[11]["saldo_konto_min"]), ("08:00", 0))
        for t in (tage[10], tage[11]):
            self.assertFalse({"vermerk", "geprueft"} & set(t))

    def test_woche_ueber_jahreswechsel_und_mitternacht(self):
        """KW 1/2032 beginnt Mo 29.12.2031. Di 30.12.2031 Kommen 20:00, Gehen 26:00 (nach Mitternacht), Pause 0, Büro 360, alte Spalte „fortbildung“."""
        db = frisch()
        db.tag_setzen(date(2031, 12, 30), 0, 360, "", "", kommen=1200, gehen=1560, pause=0)
        self.alte_spalte(db, "fortbildung")
        di = bericht.woche(db, 2032, 1)["tage"][1]
        self.assertEqual((di["datum"], di["ist_min"], di["gehen"]), ("2031-12-30", 360, "26:00"))
        self.assertNotIn("vermerk", di)


# Aus den Mutationsproben woche.py und bericht.py (19.11.2026, gegen 99d03a2 geschrieben, auf Stufe d nachgeprüft): jede Klasse tötet dort
# überlebende Mutanten; Werte von Hand gerechnet, nur erfundene Tage.
class GleitzeitKontoMutation(unittest.TestCase):
    """Gleitzeit-Konto über woche.konto mit echter Datenbank, damit _summe die Abschnitte und eigenen freien Tage selbst lädt."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_familientag_hat_kein_soll(self):
        """Familientag Mi 12.03.2031 entfällt wie Urlaub: Soll 0, Saldo 0.
        Di 11.03. Büro 480: 480 − 480 = 0; Mi 12.03. Familientag: 0 − 0 = 0; Konto am 12.03. = 0 (Mutant: 0 − 480 = −480)."""
        self.assertEqual(woche.soll_tag(date(2031, 3, 12), regeln.Tag(date(2031, 3, 12), art="familientag"), frozenset(), []), 0)
        db = frisch()
        db.tag_setzen(date(2031, 3, 11), 0, 480, "", "")
        db.tag_setzen(date(2031, 3, 12), 0, 0, "familientag", "")
        self.assertEqual(woche.konto(db, date(2031, 3, 12)), 0)

    def test_teilzeit_abschnitt_zaehlt_im_konto(self):
        """Teilzeit 20 h Mo–Mi ab 01.01.2031: Tagessoll 1200 / 3 = 400. Mi 12.03. HO 400: 400 − 400 = 0;
        Do 13.03. und Fr 14.03. ohne Eintrag sind keine Arbeitstage: je 0. Konto am 14.03. = 0
        (Mutant ohne Abschnitte, 40 h Mo–Fr: 400 − 480 − 480 − 480 = −1040)."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi"))
        db.tag_setzen(date(2031, 3, 12), 400, 0, "", "")
        self.assertEqual(woche.konto(db, date(2031, 3, 14)), 0)

    def test_eigener_freier_tag_hat_kein_soll(self):
        """Eigener freier Tag Do 13.03.2031 ohne Eintrag: kein Soll. Mi 12.03. HO 480: 0; Do 13.03.: 0. Konto am 13.03. = 0
        (Mutant ohne eigene freie Tage: 0 − 480 = −480)."""
        db = frisch()
        db.jahr_setzen(2031, 30, [date(2031, 3, 13)])
        db.tag_setzen(date(2031, 3, 12), 480, 0, "", "")
        self.assertEqual(woche.konto(db, date(2031, 3, 13)), 0)

    def test_konto_am_ersten_erfassten_tag(self):
        """Nur ein Eintrag, Mi 12.03.2031 Büro 540: Saldo 540 − 480 = +60, Konto am selben Tag +60 (Mutant „bis <= erster“: 0).
        Am Tag davor gibt es noch kein Konto: 0."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 12), 0, 540, "", "")
        self.assertEqual((woche.konto(db, date(2031, 3, 11)), woche.konto(db, date(2031, 3, 12))), (0, 60))

    def test_fmt_saldo_null_mit_plus(self):
        """0 Minuten zeigen „+00:00“ (Docstring von fmt_saldo), −1 zeigt „−00:01“, 61 zeigt „+01:01“."""
        self.assertEqual([woche.fmt_saldo(m) for m in (0, -1, 61)], ["+00:00", "−00:01", "+01:01"])


class UrlaubVerlauf(unittest.TestCase):
    """urlaub_stand: Monatsverlauf des Erholungsurlaubs und Rest der Familientage."""

    def test_verlauf_mit_uebertrag_und_monatserstem(self):
        """Anspruch 30 + Übertrag 5 von Hand; Urlaub Mi 03.02., Do 04.02. und Mo 01.03.2027 (Monatserster), Familientag Fr 05.02.2027."""
        db = _neue_db(self)
        db.uebertrag_setzen(2027, 5)
        for d in (date(2027, 2, 3), date(2027, 2, 4), date(2027, 3, 1)):
            db.tag_setzen(d, 0, 0, "urlaub", "")
        db.tag_setzen(date(2027, 2, 5), 0, 0, "familientag", "")
        u = bericht.urlaub_stand(db, 2027)
        # Start 30 + 5 = 35; Januar 0 genommen: 35; Februar 2: 33; März 1 (der 01.03.): 32; danach unverändert 32
        self.assertEqual([v["rest_nach"] for v in u["verlauf"]], [35, 33, 32] + [32] * 9)
        self.assertEqual(u["verlauf"][0]["monat"], "Januar")
        # Familientage: höchstens 10 (Standard), 1 genommen, also 9 übrig
        self.assertEqual(u["familientage_rest"], 9)


class TagLaenge(unittest.TestCase):
    """tag_min: Länge eines Tages = übliches Tagessoll der Soll-Tage im Zeitraum, sonst 8:00."""

    def test_teilzeit_vor_elternzeit_und_ganzer_elternzeit_monat(self):
        """Teilzeit 18 h Mo-Mi 01.-08.03.2037, danach Elternzeit 0 h bis 30.04.2037."""
        db = _neue_db(self)
        db.abschnitt_speichern(Abschnitt(date(2037, 3, 1), date(2037, 3, 8), 18.0, "teilzeit", "Mo,Di,Mi"))
        db.abschnitt_speichern(Abschnitt(date(2037, 3, 9), date(2037, 4, 30), 0.0, "elternzeit", ""))
        # März: Soll-Tage nur Mo 02., Di 03., Mi 04.03. mit 18 h / 3 = 6:00; Elternzeit-Werktage sind keine Soll-Tage: 06:00
        self.assertEqual(bericht.horest(db, 2037, 3)["monat_block"]["tag_laenge"], "06:00")
        # April: kein einziger Soll-Tag, also Ersatzwert 8:00
        self.assertEqual(bericht.horest(db, 2037, 4)["monat_block"]["tag_laenge"], "08:00")


class HoRestInTagen(unittest.TestCase):
    """_in_tagen: noch möglich und überschritten als ganze Tage plus Rest (vergangene Monate, nichts mehr geplant)."""

    def test_ganze_tage_und_rest(self):
        """März 2021: HO 8:00 Mo 01., Di 02., Büro 8:00 Mi 03.03.; April 2021: HO 8:00 Mo 12., Di 13., Mi 14.04."""
        db = _neue_db(self)
        db.tag_setzen(date(2021, 3, 1), 480, 0, "", "")
        db.tag_setzen(date(2021, 3, 2), 480, 0, "", "")
        db.tag_setzen(date(2021, 3, 3), 0, 480, "", "")
        for t in (12, 13, 14):
            db.tag_setzen(date(2021, 4, t), 480, 0, "", "")
        m = bericht.horest(db, 2021, 3)["monat_block"]
        # Ist 1440, Grenze 1440 * 80 // 100 = 1152, HO 960, Rest 192 = 0 Tage (192 // 480) und 03:12
        self.assertEqual((m["rest_tage"], m["rest_tage_std"]), (0, "03:12"))
        a = bericht.horest(db, 2021, 4)["monat_block"]
        # Ist 1440 nur HO, Grenze 1152, 288 zu viel = 0 Tage und 04:48
        self.assertEqual((a["ueber_tage"], a["ueber_tage_std"]), (0, "04:48"))


class PrognoseRand(unittest.TestCase):
    """hochrechnung: Grenzwechsel im Zeitraum, Felder monat und buero_tage, nötige Büro-Tage je Woche."""

    def test_grenze_von_heute_nicht_vom_monatsende(self):
        """Grenze 60 % ab Mo 16.03.2037, heute Mo 02.03.2037, März ohne Einträge."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.aendern({"ho_grenze": 60}, "ab_datum", "2037-03-16")
        h = bericht.hochrechnung([], set(), [], date(2037, 3, 1), date(2037, 3, 31), heute=date(2037, 3, 2))
        # Rest-Tage 02.-31.03.2037: 4 volle Wochen (2.-27.) + Mo 30., Di 31. = 22 x 480 = 10560; Grenze von heute 80 % = 8448 = 140:48
        self.assertEqual(h["grenze80"], "140:48")
        self.assertEqual((h["monat"], h["zeitraum"]), (3, "monat"))
        self.assertIs(type(h["buero_tage"]), int)

    def test_noetige_buero_tage_je_woche(self):
        """Heute Mo 16.03.2037; Mo 02.-Fr 13.03.2037 je HO 8:00 (10 Tage), kein Büro."""
        db = _neue_db(self)
        for t in list(range(2, 7)) + list(range(9, 14)):
            db.tag_setzen(date(2037, 3, t), 480, 0, "", "")
        h = bericht.hochrechnung(db.tage(2037), set(), [], date(2037, 3, 1), date(2037, 3, 31), heute=date(2037, 3, 16))
        # HO 4800, g = 12 Rest-Tage (16.-20., 23.-27., 30.-31.) x 480 = 5760, gesamt 10560, Grenze 8448
        # nötig 4800 + 5760 - 8448 = 2112, aufgerundet 5 Tage (4,4); Restwochen KW 12, 13, 14 = 3; 5 / 3 = 1,67, gerundet 1,7
        self.assertEqual((h["noetig_tage"], h["noetig_je_woche"]), (5, 1.7))


class EigenerFreierTag(unittest.TestCase):
    """Eigene freie Tage in Monat, Woche, Krank und Übersicht (dort kein Soll, keine Kranktage, Arbeit zum Freizeitkonto)."""

    def test_monat_ohne_soll_und_ohne_auffuellung(self):
        """Eigene freie Tage Mo 08.03. (ohne Eintrag) und Di 09.03.2021 (Krank im Dienst, HO 1:00)."""
        db = _neue_db(self)
        db.jahr_setzen(2021, 30, [date(2021, 3, 8), date(2021, 3, 9)])
        db.tag_setzen(date(2021, 3, 9), 60, 0, "krank_dienst", "")
        tage = bericht.monat(db, 2021, 3)["tage"]
        mo, di = tage[7], tage[8]
        # freier Tag: kein Soll-Tag, Soll und Saldo fürs Konto 0; am freien Tag wird nichts aufgefüllt
        self.assertEqual((mo["soll"], mo["soll_konto_min"], mo["saldo_konto_min"]), (False, 0, 0))
        self.assertEqual(di["aufgefuellt_min"], 0)
        # Sa 06.03.2021 ist Wochenende, Tage ohne Eintrag haben Konto 0
        self.assertEqual((tage[5]["wochenende"], tage[4]["konto"]), (True, 0))

    def test_woche_arbeit_am_freien_tag_ins_freizeitkonto(self):
        """Eigener freier Tag Mo 08.03.2021 mit HO 2:00, KW 10/2021 (vergangen)."""
        db = _neue_db(self)
        db.jahr_setzen(2021, 30, [date(2021, 3, 8)])
        db.tag_setzen(date(2021, 3, 8), 120, 0, "", "")
        w = bericht.woche(db, 2021, 10)
        # Arbeit an einem freien Tag zählt zum Freizeitkonto: +120 am Montag und in der Woche
        self.assertEqual((w["tage"][0]["freizeit_min"], w["freizeit_woche_min"]), (120, 120))

    def test_krank_ueber_freien_tag(self):
        """Krank Mo 09., Di 10. (eigener freier Tag) und Mi 11.03.2037."""
        db = _neue_db(self)
        db.jahr_setzen(2037, 30, [date(2037, 3, 10)])
        for t in (9, 10, 11):
            db.tag_setzen(date(2037, 3, t), 0, 0, "krank", "")
        k = bericht.krank(db, 2037)
        # der freie Dienstag zählt nicht und trennt nicht: eine Phase mit 2 Kranktagen
        self.assertEqual({e["iso"]: e["zaehlt"] for e in k["liste"]}, {"2037-03-09": True, "2037-03-10": False, "2037-03-11": True})
        self.assertEqual([p["tage"] for p in k["phasen"]], [2])
        z = bericht.steuer(db, 2037)["krank_zeitraeume"]
        self.assertEqual([(x["von"], x["bis"], x["tage"]) for x in z], [("09.03.2037", "11.03.2037", 2)])

    def test_elternzeit_ueber_freien_tag(self):
        """Elternzeit 0 h Mo 09.-Fr 13.03.2037, eigener freier Tag Mi 11.03.2037."""
        db = _neue_db(self)
        db.jahr_setzen(2037, 30, [date(2037, 3, 11)])
        db.abschnitt_speichern(Abschnitt(date(2037, 3, 9), date(2037, 3, 13), 0.0, "elternzeit", ""))
        z = bericht.steuer(db, 2037)["elternzeit_zeitraeume"]
        # Werktage 9., 10., 12., 13. = 4; der freie Mittwoch trennt nicht
        self.assertEqual([(x["von"], x["bis"], x["tage"]) for x in z], [("09.03.2037", "13.03.2037", 4)])
        self.assertEqual(bericht.monat(db, 2037, 3)["tage"][8]["abschnitt"], "elternzeit")


class WocheHeute(unittest.TestCase):
    """woche: der heutige Tag zählt mit Soll, Auffüllung und Freizeit (Saldo bis heute)."""

    def _db(self):
        """Mo 09. und Di 10.03.2037 je HO 8:00."""
        db = _neue_db(self)
        db.tag_setzen(date(2037, 3, 9), 480, 0, "", "")
        db.tag_setzen(date(2037, 3, 10), 480, 0, "", "")
        return db

    def test_heute_ohne_eintrag(self):
        """Heute Mi 11.03.2037 ohne Eintrag."""
        db = self._db()
        with heute_fest(date(2037, 3, 11)):
            w = bericht.woche(db, 2037, 11)
        # Soll bis heute 3 x 480 = 1440, Ist 960, Saldo -480
        self.assertEqual((w["ist_soll_min"], w["saldo_min"]), (960, -480))
        self.assertEqual([t["zukunft"] for t in w["tage"]], [False, False, False, True, True, True, True])

    def test_heute_krank_im_dienst(self):
        """Heute Mi 11.03.2037 Krank im Dienst mit HO 2:00."""
        db = self._db()
        db.tag_setzen(date(2037, 3, 11), 120, 0, "krank_dienst", "")
        with heute_fest(date(2037, 3, 11)):
            w = bericht.woche(db, 2037, 11)
        # heute 120 gearbeitet + 360 aufgefüllt = 480; Ist mit Auffüllung 1440, Soll 1440, Saldo 0; Quote-Basis 1080
        self.assertEqual((w["ist_min"], w["ist_soll_min"], w["saldo_min"]), (1080, 1440, 0))

    def test_heute_freizeitausgleich(self):
        """Heute Mi 11.03.2037 Freizeitausgleich (ganzer Tag)."""
        db = self._db()
        db.tag_setzen(date(2037, 3, 11), 0, 0, "freizeit", "")
        with heute_fest(date(2037, 3, 11)):
            w = bericht.woche(db, 2037, 11)
        # Freizeitausgleich zieht das Tagessoll 480 vom Freizeitkonto ab
        self.assertEqual(w["freizeit_woche_min"], -480)
        self.assertTrue(w["tage"][2]["freizeit"])

    def test_heute_samstag_mit_arbeit(self):
        """Heute Sa 14.03.2037 mit HO 2:00."""
        db = _neue_db(self)
        db.tag_setzen(date(2037, 3, 14), 120, 0, "", "")
        with heute_fest(date(2037, 3, 14)):
            w = bericht.woche(db, 2037, 11)
        # Arbeit am Samstag: +120 Freizeitkonto, heute ist nicht Zukunft
        self.assertEqual((w["freizeit_woche_min"], w["tage"][5]["zukunft"]), (120, False))
        self.assertTrue(w["tage"][5]["freizeit"])


class MonatKommenUmMitternacht(unittest.TestCase):
    """_zeile: Kommen um 0:00 ist eine gültige Zeit (nur -1 heißt ohne Kommen/Gehen)."""

    def test_kommen_null_uhr(self):
        """Mo 01.03.2021 Kommen 0:00, Gehen 8:00, ohne Pause, HO 8:00."""
        db = _neue_db(self)
        db.tag_setzen(date(2021, 3, 1), 480, 0, "", "", kommen=0, gehen=480, pause=0)
        z = bericht.monat(db, 2021, 3)["tage"][0]
        self.assertEqual((z["kommen"], z["gehen"]), ("00:00", "08:00"))


class ZeitformatInDenBerichten(unittest.TestCase):
    """funktionen.md 0.8: Salden (woche.fmt_saldo) über zeit.fmt_dauer im Zeitformat; die Routen der Berichte geben die Regel „zeitformat“
    an Monat, Jahr, HO-Rest und Übersicht weiter. HO Mo 02.06.2025 = 450 Minuten = 7:30 = 7,50 Stunden."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_fmt_saldo_beide_formate(self):
        """0 ergibt „+00:00“ bzw. „+0,00“; −102 ergibt „−01:42“ bzw. „−1,70“; Mitternachtsschicht 360 ergibt „+6,00“."""
        self.assertEqual([woche.fmt_saldo(m) for m in (0, -102, 360)], ["+00:00", "−01:42", "+06:00"])
        self.assertEqual([woche.fmt_saldo(m, "dezimal") for m in (0, -102, 360)], ["+0,00", "−1,70", "+6,00"])

    def test_woche_und_konten_dezimal(self):
        """KW 23/2025 (Mo 02.06. HO 450, Soll 480): Tagessaldo −0,50; Konto Ende der Woche (02.–06.06., 4 Tage ohne Eintrag) −30 − 4 × 480 = −1950 = −32,50."""
        db = frisch()
        db.tag_setzen(date(2025, 6, 2), 450, 0, "", "")
        w = bericht.woche(db, 2025, 23, "dezimal")
        self.assertEqual((w["tage"][0]["saldo"], w["konto"]), ("−0,50", "−32,50"))
        self.assertEqual(bericht.woche(db, 2025, 23)["konto"], "−32:30")
        self.assertEqual(bericht.gleitzeit(db, "dezimal")["start"], "+0,00")

    def test_routen_geben_zeitformat_weiter(self):
        """Mit Regel „dezimal“: /api/monat, /api/jahr, /api/horest, /api/steuer und der Monatsexport (CSV, Excel) zeigen 7,50 statt 07:30."""
        ordner = tempfile.mkdtemp()
        httpd, db = server.erstellen(ordner, 0)
        konfig.aendern({"zeitformat": "dezimal"}, "rueckwirkend")       # nach erstellen: der Dienst lädt die Regeln seiner Datenbank
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        db.tag_setzen(date(2025, 6, 2), 450, 0, "", "")
        basis = f"http://127.0.0.1:{httpd.server_address[1]}"

        def holen(pfad):
            """Ruft den Pfad am Server ab und liefert den Text."""
            with urllib.request.urlopen(basis + pfad, timeout=10) as r:
                return r.read().decode("utf-8")
        self.assertEqual(json.loads(holen("/api/monat/2025/6"))["text"]["ho"], "7,50")
        self.assertEqual(json.loads(holen("/api/jahr/2025"))["text"]["ho"], "7,50")
        self.assertEqual(json.loads(holen("/api/horest/2025/6"))["jahr_block"]["ho"], "7,50")
        self.assertEqual(json.loads(holen("/api/steuer/2025"))["ho_stunden"], "7,50")
        self.assertIn("7,50", holen("/api/monat/2025/6.csv"))
        with urllib.request.urlopen(basis + "/api/monat/2025/6.xlsx", timeout=10) as r:
            mappe = zipfile.ZipFile(io.BytesIO(r.read()))
        self.assertIn("7,50", "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist()))


class StempelUeberMitternacht(unittest.TestCase):
    """Regel „stempel_mitternacht“ (Entscheidung des Entwicklers vom 24.11.2026, ab Werk aus): aus endet die Stempeluhr spätestens um 23:59 am Tag des
    Beginns, läuft sie über 0 Uhr, braucht „Gehen“ das Ende von Hand (nichts automatisch); an wie bisher (Ende nach Mitternacht am Tag danach)."""

    def setUp(self):
        """Legt eine frische Testdatenbank an, schaltet die Regelarbeitszeit aus und startet die Stempeluhr Mo 10.03.2031 um 22:00 im Homeoffice."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        konfig.setzen({"regelzeit_an": False})          # Nachtarbeit: ohne Regelarbeitszeit (sonst Kappzeit nach 20:00, Auftrag 25.11.2026)
        self.db.stempel_setzen("ho", datetime(2031, 3, 10, 22, 0))     # Mo 22:00

    def test_ab_werk_aus(self):
        self.assertIs(konfig.STANDARD["stempel_mitternacht"], False)
        self.assertIs(konfig.fuer(date(2031, 3, 10))["stempel_mitternacht"], False)

    def test_aus_gehen_0_30_abgelehnt(self):
        with self.assertRaises(stempel.StempelFehler) as f:
            stempel.stop(self.db, datetime(2031, 3, 11, 0, 45), "00:30")
        self.assertEqual(str(f.exception), stempel.ENDE_AM_STARTTAG)
        self.assertTrue(self.db.stempel_lesen(), "abgelehntes Gehen beendet die Zeit nicht")

    def test_aus_ohne_ende_nach_mitternacht_abgelehnt(self):
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, datetime(2031, 3, 11, 0, 30))           # erst 2:30 Stunden, trotzdem kein „jetzt“ am Folgetag
        self.assertTrue(self.db.stempel_lesen())

    def test_aus_ende_23_59_am_starttag(self):
        r = stempel.stop(self.db, datetime(2031, 3, 11, 7, 0), "23:59")
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"]), ("2031-03-10", 119))

    def test_an_wie_bisher(self):
        konfig.setzen({"stempel_mitternacht": True})
        r = stempel.stop(self.db, datetime(2031, 3, 11, 0, 45), "00:30")
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"]), ("2031-03-10", 150))
        self.db.stempel_setzen("ho", datetime(2031, 3, 11, 23, 0))
        self.assertEqual(stempel.stop(self.db, datetime(2031, 3, 12, 0, 30))["gebucht_min"], 90)   # ohne Ende: jetzt, unter 10 Stunden

    def test_nach_mitternacht_ab_heute_eingeschaltet(self):
        """Die Seite speichert ab Werk „ab heute“: Wer die Regel nach 0 Uhr einschaltet, darf die Uhr von gestern danach bis 00:30 buchen."""
        konfig.aendern({"stempel_mitternacht": True}, "ab_datum", "2031-03-11")
        r = stempel.stop(self.db, datetime(2031, 3, 11, 0, 45), "00:30")
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"]), ("2031-03-10", 150))

    def test_am_selben_tag_unveraendert(self):
        self.db.stempel_setzen("ho", datetime(2031, 3, 10, 8, 0))
        self.assertEqual(stempel.stop(self.db, datetime(2031, 3, 10, 12, 0))["gebucht_min"], 240)

    def test_regel_pruefen(self):
        self.assertEqual(konfig.pruefen({"stempel_mitternacht": True}), {"stempel_mitternacht": True})
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.pruefen({"stempel_mitternacht": "ja"})
        self.assertEqual(str(f.exception), "Stempeluhr über Mitternacht erlauben: ja oder nein")
        self.assertEqual(konfig.pruefen({"stempel_mitternacht": "ja"}, gespeichert=True), {})   # kaputter Wert aus einer Datei: Vorgabe gilt


class BeginnKorrigieren(unittest.TestCase):
    """stempel.beginn_korrigieren (Entscheidung des Entwicklers vom 24.11.2026): nur der Beginn der laufenden Uhr, früher oder später, nie in der Zukunft,
    ohne Überschneidung mit gebuchten Zeiten des Tages des Beginns; nur, wenn die Uhr heute gestartet wurde, außer die Regel stempel_mitternacht ist an."""

    JETZT = datetime(2031, 3, 10, 10, 0)

    def setUp(self):
        """Legt eine frische Testdatenbank an und setzt die Einstellungen zurück."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def starten(self, start=datetime(2031, 3, 10, 8, 0)):
        """Uhr im Büro starten."""
        self.db.stempel_setzen("dst", start)

    def beginn(self, text, jetzt=None):
        """Korrigiert den Beginn und gibt den Text des neuen Beginns zurück."""
        return stempel.beginn_korrigieren(self.db, jetzt or self.JETZT, text)["start_text"]

    def fehler(self, text, jetzt=None):
        """Die Meldung, mit der die Korrektur abgelehnt wird; die Uhr bleibt dabei, wie sie war."""
        vorher = self.db.stempel_lesen()
        with self.assertRaises(stempel.StempelFehler) as f:
            stempel.beginn_korrigieren(self.db, jetzt or self.JETZT, text)
        self.assertEqual(self.db.stempel_lesen(), vorher)
        return str(f.exception)

    def test_frueher_und_spaeter(self):
        self.starten()
        self.assertEqual(self.beginn("7:30"), "07:30")
        self.assertEqual(self.beginn("09:15"), "09:15")
        self.assertEqual(self.db.stempel_lesen()["art"], "dst")                       # der Ort bleibt

    def test_nie_in_der_zukunft(self):
        self.starten()
        self.assertEqual(self.fehler("10:04"), "Der Beginn liegt in der Zukunft")
        self.assertEqual(self.beginn("10:02"), "10:00")                               # Uhren weichen ab: bis 3 Minuten gilt jetzt

    def test_ohne_uhr_und_falsches_format(self):
        self.assertEqual(self.fehler("7:30"), "Es läuft keine Zeit")
        self.starten()
        self.assertEqual(self.fehler("25:00"), "Ungültige Zeit (erlaubt: 00:00 bis 23:59, Format hh:mm)")
        self.assertEqual(self.fehler(""), stempel.BEGINN_FEHLT)

    def test_keine_ueberschneidung(self):
        self.db.stempel_setzen("ho", datetime(2031, 3, 10, 6, 0))
        stempel.stop(self.db, datetime(2031, 3, 10, 7, 0))                             # 06:00 bis 07:00 gebucht
        self.starten(datetime(2031, 3, 10, 8, 0))
        self.assertEqual(self.fehler("06:30"), stempel.UEBERSCHNEIDUNG.format(von="06:00", bis="07:00"))
        self.assertEqual(self.beginn("07:00"), "07:00")                               # direkt danach geht

    def test_ueberschneidung_mit_tag_ohne_eintraege(self):
        """Ein von Hand gespeicherter Tag mit Kommen und Gehen zählt als eine gebuchte Spanne."""
        self.db.tag_setzen(date(2031, 3, 10), 60, 0, "", "", kommen=360, gehen=420, pause=0)
        self.starten()
        self.assertEqual(self.fehler("06:59"), stempel.UEBERSCHNEIDUNG.format(von="06:00", bis="07:00"))

    def test_uhr_seit_gestern(self):
        self.starten(datetime(2031, 3, 9, 22, 0))
        self.assertEqual(self.fehler("21:00"), stempel.NUR_HEUTE)
        konfig.setzen({"stempel_mitternacht": True})
        self.assertEqual(self.beginn("21:00"), "21:00")
        self.assertEqual(self.db.stempel_lesen()["start"], datetime(2031, 3, 9, 21, 0))   # bezogen auf den Tag des Beginns

    def test_mitternacht_an_heute_gestartet(self):
        konfig.setzen({"stempel_mitternacht": True})
        self.starten()
        self.assertEqual(self.beginn("07:00"), "07:00")


if __name__ == "__main__":
    unittest.main()
