# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from kern import bericht
from ausgabe import dokument
from kern import planung
from kern import regeln
import server
from daten import konfig, stempel
from kern import woche
from daten.db import Db
from tests import apptext
from tests.vorlage import SERVER_TAKT, frisch
from kern.regeln import Abschnitt
from kern.zeit import fmt_hhmm, fmt_prozent
from tests import vorlage
from tests import testhilfen


def urlaub_nehmen(db, jahr, n):
    """Trägt n Urlaubstage an den ersten Werktagen ab März des Jahres ein (Rest ohne Übertrag: 30 minus n)."""
    werktage = [d for d in regeln.tage_im_zeitraum(date(jahr, 3, 1), date(jahr, 6, 30)) if regeln.ist_werktag(d, set())]
    db.tage_setzen([(d, 0, 0, "urlaub", "", 0) for d in werktage[:n]])


class Stempel(unittest.TestCase):
    """Prüft Kommen und Gehen mit der Stempeluhr: Vorgabe Homeoffice, vergessenes Gehen, Fehler und leere Eingaben."""
    def setUp(self):
        """Legt eine frische Testdatenbank und eine feste Uhrzeit (05.03.2030 16:30:40) an."""
        self.db = frisch()
        self.jetzt = datetime(2030, 3, 5, 16, 30, 40)

    def test_eingetragenes_ende_gilt_auch_kurz_vor_der_vollen_stunde(self):
        """Meldung vom 17.11.2026: kurz vor 12:00 „Gehen“ mit Ende 12:00. Gebucht wurde still die aktuelle Minute statt 12:00."""
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 6, 0, 0))
        r = stempel.stop(self.db, datetime(2030, 3, 5, 11, 58, 20), ende="12:00", pause_min=0)
        self.assertEqual(r["gebucht"], "06:00")
        stempel.start(self.db, "ho", datetime(2030, 3, 6, 6, 0, 0))
        with self.assertRaises(stempel.StempelFehler):                # weiter in der Zukunft: Meldung, nie eine stille Änderung
            stempel.stop(self.db, datetime(2030, 3, 6, 11, 50, 0), ende="12:00", pause_min=0)

    def test_kommen_gehen_ho_ist_vorgabe(self):
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 7, 45, 0))
        s = stempel.status(self.db, self.jetzt)
        self.assertTrue(s["laeuft"])
        self.assertEqual((s["art"], s["start_text"]), ("ho", "07:45"))
        r = stempel.stop(self.db, self.jetzt, pause_min=30)
        self.assertEqual((r["gebucht"], r["laeuft"]), ("08:15", False))     # 07:45 bis 16:30:40 = 525 Min. (Sekunden fallen weg, K4 25.11.2026), abzüglich 30 Min Pause
        self.assertEqual(r["heute"], {"ho": "08:15", "dst": ""})

    def test_vergessen_beginn_und_ende_von_hand(self):
        stempel.start(self.db, "dst", self.jetzt, beginn="06:00")
        r = stempel.stop(self.db, self.jetzt, ende="15:00", pause_min=45)
        self.assertEqual(r["gebucht"], "08:15")
        self.assertEqual(r["heute"], {"ho": "", "dst": "08:15"})

    def test_art_beim_gehen_aendern_und_zeiten_addieren(self):
        self.db.tag_setzen(date(2030, 3, 5), 60, 0, "", "Notiz")
        stempel.start(self.db, "ho", self.jetzt, beginn="14:00")
        r = stempel.stop(self.db, self.jetzt, ende="16:00", art="dst")
        self.assertEqual(r["heute"], {"ho": "01:00", "dst": "02:00"})
        self.assertEqual(self.db.tage(2030)[0].notiz, "Notiz")

    def test_fehler(self):
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, self.jetzt)                       # nichts läuft
        stempel.start(self.db, "ho", self.jetzt, beginn="08:00")
        with self.assertRaises(stempel.StempelFehler):
            stempel.start(self.db, "ho", self.jetzt)                # läuft schon
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, self.jetzt, ende="07:00")          # Ende vor Beginn
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, self.jetzt, ende="17:00")         # Ende in der Zukunft
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, self.jetzt, pause_min=600)        # Pause länger als die Zeit
        self.assertTrue(stempel.verwerfen(self.db, self.jetzt)["laeuft"] is False)
        with self.assertRaises(stempel.StempelFehler):
            stempel.start(self.db, "xx", self.jetzt)

    def test_vergessenes_gehen_ueber_nacht(self):
        """Läuft die Uhr seit einem früheren Tag, gilt ein von Hand genanntes Ende für den Tag des Beginns. Ohne Ende wird nichts gebucht
        (vorher: 32 Stunden an einem Tag, mit Freigabe sogar gespeichert)."""
        stempel.start(self.db, "ho", datetime(2030, 3, 4, 8, 0, 0))
        morgen = datetime(2030, 3, 5, 9, 0, 0)
        self.assertEqual(stempel.status(self.db, morgen)["start_datum"], "2030-03-04")
        with self.assertRaises(stempel.StempelFehler) as f:
            stempel.stop(self.db, morgen)                           # ohne Ende: Rückfrage statt Buchung
        self.assertIn("04.03.2030", str(f.exception))
        for falsch in ({"freigabe": True}, {"ende": " "}, {"ende": "07:00"}):      # 07:00 liegt vor dem Beginn, meint also den Folgetag: 23 Stunden, ohne Freigabe zu viel
            with self.assertRaises(stempel.StempelFehler, msg=falsch):
                stempel.stop(self.db, morgen, **falsch)
        self.assertEqual(self.db.tage(2030), [])
        self.assertTrue(stempel.status(self.db, morgen)["laeuft"])
        r = stempel.stop(self.db, morgen, ende="16:30")             # 08:00 bis 16:30 am 04.03., abzüglich 30 Min. Pause
        self.assertEqual((r["gebucht"], r["gebucht_datum"], r["laeuft"]), ("08:00", "2030-03-04", False))
        self.assertEqual(r["heute"], {"ho": "", "dst": ""})
        self.assertEqual([(t.datum, t.ho, t.dst) for t in self.db.tage(2030)], [(date(2030, 3, 4), 480, 0)])

    def test_vergessenes_gehen_ueber_den_jahreswechsel(self):
        """Eine kurze Zeit über Mitternacht bleibt erlaubt und zählt zum Tag des Beginns; ein Ende von Hand vor dem Beginn meint den Tag danach."""
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})   # Nachtarbeit ohne Regelarbeitszeit (sonst Kappzeit nach 20:00); über Mitternacht nur mit der Regel (ab Werk aus, Entscheidung des Entwicklers vom 24.11.2026)
        self.addCleanup(konfig.zuruecksetzen)
        neujahr = datetime(2031, 1, 1, 0, 30, 0)
        stempel.start(self.db, "dst", datetime(2030, 12, 31, 22, 0, 0))
        r = stempel.stop(self.db, neujahr)                          # ohne Ende: bis jetzt
        self.assertEqual((r["gebucht"], r["gebucht_datum"]), ("02:30", "2030-12-31"))
        self.db.tag_setzen(date(2030, 12, 31), 0, 0, "", "")
        stempel.start(self.db, "dst", datetime(2030, 12, 31, 22, 0, 0))
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, neujahr, ende="00:45")             # 00:45 am Neujahrstag liegt noch in der Zukunft
        r = stempel.stop(self.db, neujahr, ende="00:15")             # Uhrzeit vor dem Beginn = nach Mitternacht
        self.assertEqual((r["gebucht"], r["gebucht_datum"]), ("02:15", "2030-12-31"))
        stempel.start(self.db, "dst", datetime(2030, 12, 31, 22, 0, 0))
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, neujahr, ende="23:59", art="ho")      # über die schon gebuchte Zeit: zählte doppelt (seit 26.11.2026 abgelehnt)
        stempel.verwerfen(self.db, neujahr)
        stempel.start(self.db, "dst", datetime(2030, 12, 31, 19, 0, 0))
        r = stempel.stop(self.db, neujahr, ende="21:59", art="ho")  # Uhrzeit nach dem Beginn = am Tag des Beginns
        self.assertEqual((r["gebucht"], r["gebucht_datum"]), ("02:59", "2030-12-31"))
        self.assertEqual([(t.datum, t.ho, t.dst) for t in self.db.tage(2030)], [(date(2030, 12, 31), 179, 135)])
        self.assertEqual(self.db.tage(2031), [])

    def test_leerzeichen_gelten_als_leer(self):
        s = stempel.start(self.db, "ho", self.jetzt, beginn="  ")     # vorher: interner Fehler (Vergleich mit None)
        self.assertEqual(s["start_text"], "16:30")
        r = stempel.stop(self.db, self.jetzt.replace(hour=17), ende=" ")
        self.assertEqual(r["gebucht"], "01:00")


class Gleitzeit(unittest.TestCase):
    """Prüft Gleitzeit-Saldo, Konto und das Setzen des Startsaldos."""
    def setUp(self):
        """Legt eine Woche mit drei Arbeitstagen, einem Urlaubstag und einem Gleittag an."""
        self.db = frisch()
        for tag, minuten in ((4, 540), (5, 480), (6, 420)):         # Mo 09:00, Di 08:00, Mi 07:00 (Soll je 08:00)
            self.db.tag_setzen(date(2030, 3, tag), minuten, 0, "", "")
        self.db.tag_setzen(date(2030, 3, 7), 0, 0, "urlaub", "")    # Do Urlaub: kein Soll
        self.db.tag_setzen(date(2030, 3, 8), 0, 0, "gleittag", "")  # Fr Gleittag: bucht -08:00 ab

    def test_saldo_und_konto(self):
        self.assertEqual(woche.konto(self.db, date(2030, 3, 6)), 60 + 240 - 60)     # Di 05.03.2030 ist Faschingsdienstag: Soll 04:00
        self.assertEqual(woche.konto(self.db, date(2030, 3, 8)), 240 - 480)
        w = bericht.woche(self.db, 2030, 10)
        self.assertEqual(w["von"], "2030-03-04")
        self.assertEqual([z["saldo"] for z in w["tage"][:5]], ["+01:00", "+04:00", "−01:00", "", "−08:00"])
        self.assertEqual(w["konto_min"], -240 if w["bis"] < date.today().isoformat() else w["konto_min"])

    def test_startsaldo_stand_setzen(self):
        woche.stand_setzen(self.db, 57 * 60 + 40, date(2030, 3, 8))
        self.assertEqual(woche.konto(self.db, date(2030, 3, 8)), 57 * 60 + 40)
        self.assertEqual(woche.fmt_saldo(-195), "−03:15")


class JahresPrognose(unittest.TestCase):
    """Prüft die Jahresprognose der Homeoffice-Quote mit ihren Raten und Varianten."""
    def test_rate_auto_hand_und_varianten(self):
        db = frisch()
        j = date.today().year + 6
        p = bericht.prognose(db, j)
        self.assertEqual((p["rate"], p["rate_hand"]), (1, False))                              # ohne Daten: 1 Tag pro Woche
        self.assertIn(p["status"], ("knapp", "sicher"))                                        # 1 von 5 Tagen = 80 %, in Wochen mit Feiertag etwas Luft (seit 16.11.2026 je Woche gerechnet)
        self.assertEqual([v["rate"] for v in p["varianten"]], [0, 1, 2, 3, 4, 5])
        self.assertTrue(p["varianten"][0]["rot"] and not p["varianten"][2]["rot"])              # lauter HO ist über 80 %
        db.meta_setzen("buero_pro_woche", "0")
        p0 = bericht.prognose(db, j)
        self.assertEqual((p0["rate"], p0["status"], p0["buero_tage"]), (0.0, "ueber", 0))
        self.assertTrue(p0["noetig_tage"] > 0)

    def test_je_woche_gerechnet_nie_ueber_dem_anteil_der_tage(self):
        """Meldung vom 16.11.2026: 2027 mit Elternteilzeit (4 Tage zu 7 h) zeigte bei 1 Tag pro Woche 81,05 % und bei 5 Tagen noch 5,24 %.
        Die Prognose nahm 5-Tage-Wochen und eine feste Tageslänge an. Jetzt zählt jede Kalenderwoche mit ihren eigenen Soll-Tagen."""
        db = frisch()
        j = date.today().year + 6
        db.abschnitt_speichern(Abschnitt(date(j, 1, 1), date(j, 6, 30), 40.0, "normal", "Mo,Di,Mi,Do,Fr"))
        db.abschnitt_speichern(Abschnitt(date(j, 7, 1), date(j, 12, 31), 28.0, "elternteilzeit", "Mo,Di,Mi,Do"))
        p = bericht.prognose(db, j)
        quote = {v["rate"]: float(v["quote"].replace(",", ".").rstrip(" %")) for v in p["varianten"]}
        self.assertLessEqual(quote[1], 80.0)                                                    # 1 Tag von 4 oder 5: höchstens 80 %
        self.assertGreaterEqual(quote[1], 70.0)
        self.assertEqual(quote[5], 0.0)                                                         # jeder Soll-Tag in der Dienststelle: kein HO mehr
        self.assertGreater(quote[4], 0.0)                                                       # in den 5-Tage-Wochen bleibt ein HO-Tag
        self.assertLess(quote[3], quote[2])
        teil = frisch()
        teil.abschnitt_speichern(Abschnitt(date(j, 1, 1), date(j, 12, 31), 28.0, "elternteilzeit", "Mo,Di,Mi,Do"))
        q = {v["rate"]: v["quote"] for v in bericht.prognose(teil, j)["varianten"]}
        self.assertLessEqual(float(q[1].replace(",", ".").rstrip(" %")), 75.0)                  # 1 von 4 Tagen: höchstens 75 %

    def test_api(self):
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            def put(d):
                """Speichert die Büro-Angaben per PUT /api/buero und liefert den HTTP-Status."""
                req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}/api/buero", method="PUT", data=json.dumps(d).encode(), headers={"Content-Type": "application/json"})
                try:
                    with urllib.request.urlopen(req) as r:
                        return r.status
                except urllib.error.HTTPError as e:
                    return e.code
            self.assertEqual(put({"rate": "1,5"}), 200)
            self.assertEqual(bericht.buero_rate(db), 1.5)
            self.assertEqual(put({"rate": 9}), 400)
            self.assertEqual(put({"rate": ""}), 200)
            self.assertIsNone(bericht.buero_rate(db))
        finally:
            httpd.shutdown()
            httpd.server_close()


class Hochrechnung(unittest.TestCase):
    """Auftrag vom 18.11.2026: Prognose je Karte (Monatsende und Jahresende) mit einer Rechenfunktion. Seit R7 (Runde 0c) ist
    „Automatisch“ die Variante mit dem gerundeten rate_auto: je Tag min(1, r / Arbeitstage je Woche), Minuten mit dem Tagessoll der Rest-Tage."""
    HEUTE = date(2031, 3, 12)                                   # Mi; Rest im März: 12.–14., 17.–21., 24.–28., 31. = 14 Arbeitstage

    def zwei_tage(self):
        """Liefert eine Datenbank mit einem Homeoffice-Tag und einem Tag mit Homeoffice und Büro."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 3), 540, 0, "", "")         # HO 9:00
        db.tag_setzen(date(2031, 3, 4), 60, 480, "", "")        # HO und Dienststelle: zählt als Dienststellen-Tag
        return db

    def test_auto_monat_ist_variante_mit_rate_auto(self):
        """Monat: Automatisch rechnet wie die Kachel mit rate_auto 2,5 und dem Tagessoll 8:00 (nicht mehr mit dem Schnitt 9:00)."""
        p = bericht.prognose(self.zwei_tage(), 2031, 3, heute=self.HEUTE)
        # rate_auto 1/2 × 5 = 2,5, je Tag 0,5: KW 11 2,5 (Ziel über die ganze Woche, Rest 3), KW 12, 13 je 2,5, KW 14 (31.03.) 0,5 = 8,0 Tage × 480 = 3840
        # HO 600 + 6720 − 3840 = 3480 von 1080 + 6720 = 7800; Grenze 6240, Reserve 2760 = 5 Tage zu 8:00
        self.assertEqual((p["zeitraum"], p["rest_tage"], p["tag_laenge"], p["rate_auto"], p["rate_hand"]), ("monat", 14, fmt_hhmm(480), 2.5, False))
        self.assertNotIn("std_je_tag", p)                                                # derselbe Wert wie tag_laenge
        self.assertEqual((p["quote_ende"], p["buero"], p["buero_tage"]), (fmt_prozent(3480 / 7800), fmt_hhmm(3840), 8))
        self.assertEqual((p["reserve_min"], p["reserve_tage"], p["status"]), (7800 * 80 // 100 - 3480, 5, "sicher"))
        v = {x["rate"]: x for x in p["varianten"]}                                       # Varianten mit dem Tagessoll: Rest 14 × 8:00 = 6720
        self.assertEqual((v[0]["quote"], v[0]["rot"]), (fmt_prozent(7320 / 7800), True))
        self.assertEqual((v[5]["quote"], v[5]["rot"]), (fmt_prozent(600 / 7800), False))

    def test_auto_jahr_aus_dem_verlauf_des_jahres(self):
        """Jahr: rate_auto aus dem Verlauf des Jahres, Automatisch und Kacheln 1 bis 4 mit derselben Rechnung."""
        p = bericht.prognose(self.zwei_tage(), 2031, heute=self.HEUTE)
        # 12.03.–31.12.2031: 211 Tage Mo–Fr, ohne 11 freie Werktage (Karfreitag, Ostermontag, 1. Mai, Himmelfahrt, Pfingstmontag,
        # Fronleichnam, 3. Oktober, 24., 25., 26. und 31.12.; Allerheiligen ist ein Samstag) = 200 Rest-Tage
        # g = 200 × 480 = 96000, gesamt 97080. Je Tag r/5; KW 11: Ziel 5 × r/5 = r, höchstens 3 Rest-Tage; danach 197 Rest-Tage × r/5:
        # r = 2,5: 2,5 + 98,5 = 101 Tage = 48480 → HO 600 + 96000 − 48480 = 48120 (49,57 %)
        # r = 1: 1 + 39,4 = 40,4 Tage = 19392 → 77208; r = 2: 2 + 78,8 = 80,8 = 38784 → 57816; r = 3: 3 + 118,2 = 121,2 = 58176 → 38424;
        # r = 4: 3 + 157,6 = 160,6 = 77088 → 19512
        n = 200
        self.assertEqual((p["zeitraum"], p["rate_auto"], p["rest_tage"]), ("jahr", 2.5, n))
        self.assertEqual((p["quote_ende"], p["buero"], p["buero_tage"]), (fmt_prozent(48120 / 97080), fmt_hhmm(48480), 101))
        q = self.quoten(p)
        self.assertEqual((q[1], q[2], q[3], q[4]), (fmt_prozent(77208 / 97080), fmt_prozent(57816 / 97080), fmt_prozent(38424 / 97080), fmt_prozent(19512 / 97080)))

    def test_auswahl_je_karte_getrennt(self):
        db = self.zwei_tage()
        db.meta_setzen("buero_pro_woche_monat", "0")
        m, j = bericht.prognose(db, 2031, 3, heute=self.HEUTE), bericht.prognose(db, 2031, heute=self.HEUTE)
        self.assertEqual((m["rate"], m["rate_hand"], m["status"], m["quote_ende"]), (0.0, True, "ueber", fmt_prozent(7320 / 7800)))
        self.assertEqual((j["rate"], j["rate_hand"]), (2.5, False))
        self.assertEqual((bericht.buero_rate(db, "monat"), bericht.buero_rate(db)), (0.0, None))

    def test_null_tage_gearbeitet_tagessoll_und_ein_tag_dienststelle(self):
        """Ohne gearbeiteten Tag ist „Automatisch“ genau die Variante „1 Tag pro Woche“ mit dem Tagessoll."""
        p = bericht.prognose(frisch(), 2031, 3, heute=date(2031, 2, 20))                # März ganz in der Zukunft: 21 Arbeitstage zu 8:00
        # Wochen 3.–7., 10.–14., 17.–21., 24.–28.: je 1 Tag; Mo 31.03. ist 1 von 5 Soll-Tagen seiner Woche: 0,2 Tage.
        # 4,2 × 480 = 2016 Dienststelle von 21 × 480 = 10080; HO 8064 = 80,00 %, Grenze 8064, Reserve 0 → knapp
        self.assertEqual((p["rest_tage"], p["tag_laenge"], p["rate_auto"], p["rate"], p["rate_hand"]), (21, fmt_hhmm(480), 1.0, 1.0, False))
        self.assertEqual((p["quote_ende"], p["reserve_min"], p["status"], p["buero"], p["buero_tage"]), ("80,00 %", 0, "knapp", fmt_hhmm(2016), 4))
        self.assertEqual(p["quote_ende"], self.quoten(p)[1])

    def quoten(self, p):
        """Liefert die Quote je Rate aus den Varianten der Prognose."""
        return {v["rate"]: v["quote"] for v in p["varianten"]}

    def laufende_woche(self):
        """Liefert eine Datenbank mit Montag Büro und Dienstag Homeoffice der laufenden Woche."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 10), 0, 480, "", "")       # Mo Dienststelle
        db.tag_setzen(date(2031, 3, 11), 480, 0, "", "")       # Di HO, heute ist Mi 12.03.
        return db

    def test_varianten_im_monat_von_hand(self):
        """Randwochen (Review 18.11.2026): je Woche r × (Soll-Tage der Woche im Zeitraum) / (Soll-Tage der ganzen Kalenderwoche) Büro-Tage,
        davon die schon eingetragenen abgezogen, höchstens die Rest-Tage der Woche."""
        p = bericht.prognose(self.laufende_woche(), 2031, 3, heute=self.HEUTE)
        # Ist 960 (HO 480), Rest 14 Tage × 480 = 6720, gesamt 7680.
        # KW 11 (10.–14.): r − 1 (Mo schon Dienststelle), höchstens 3; KW 12 und 13: r; KW 14 (31.03.–06.04.): nur Mo im März, r × 1/5.
        # r=1: 0 + 1 + 1 + 0,2 = 2,2 Tage = 1056 → HO 480 + 6720 − 1056 = 6144 / 7680 = 80 %; r=2: 5,4 Tage = 2592 → 4608 = 60 %;
        # r=3: 8,6 Tage = 4128 → 3072 = 40 %; r=4: 11,8 Tage = 5664 → 1536 = 20 %; r=0: 7200 = 93,75 %; r=5: 3 + 5 + 5 + 1 = 14 Tage → 480 = 6,25 %
        self.assertEqual(self.quoten(p), {0: "93,75 %", 1: "80,00 %", 2: "60,00 %", 3: "40,00 %", 4: "20,00 %", 5: "6,25 %"})
        self.assertEqual([v["rot"] for v in p["varianten"]], [True, False, False, False, False, False])      # 6144 ist genau die Grenze
        # Automatisch: Schnitt 480, Anteil 1/2 → Rest 6720, davon 3360 Dienststelle; HO 3840 / 7680; 1 von 2 Tagen × 5 Soll-Tage je Woche
        self.assertEqual((p["quote_ende"], p["rate_auto"], p["buero"], p["buero_tage"]), ("50,00 %", 2.5, fmt_hhmm(3360), 7))

    def test_kaufmaennisch_gerundet(self):
        """Prüfung 18.11.2026: halbe Werte runden auf (nicht auf die gerade Zahl wie round), passend zu den Stunden daneben."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 3), 0, 480, "", "")                                 # 1 von 4 Tagen in der Dienststelle
        for t in (4, 5, 6):
            db.tag_setzen(date(2031, 3, t), 480, 0, "", "")
        self.assertEqual(bericht.prognose(db, 2031, 3, heute=self.HEUTE)["rate_auto"], 1.3)      # 0,25 × 5 = 1,25
        db = frisch()
        db.meta_setzen("buero_pro_woche_monat", "2")
        p = bericht.prognose(db, 2031, 5, heute=date(2031, 5, 1))
        # Do 01.05.2031 (Feiertag): KW 18 im Mai nur Fr 02.05.: 2/5 = 0,4; KW 19, 20, 22 je 2; KW 21 ohne Himmelfahrt (22.05.) 4 × 0,4 = 1,6
        # → 8,0 Tage = 3840 = 64:00
        self.assertEqual((p["buero"], p["buero_tage"]), (fmt_hhmm(3840), 8))
        db = frisch()
        db.meta_setzen("buero_pro_woche_monat", "2.5")
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 2, 20))
        # März 2031 ohne Daten, je Tag 0,5: KW 10–13 je 2,5, KW 14 (31.03.) 0,5 → 10,5 Tage = 5040 = 84:00, gerundet 11 (round gäbe 10)
        self.assertEqual((p["buero"], p["buero_tage"]), (fmt_hhmm(5040), 11))

    def test_varianten_im_jahr_mit_feiertagswoche_und_jahreswechsel(self):
        """Dezember und Jahr ab 01.12.2031: Feiertagswoche und Randwoche über den Jahreswechsel zählen je Tag r / 5."""
        # Rest ab Mo 01.12.2031: KW 49–51 je 5 Tage; KW 52: 22., 23. (24. frei, 25./26. Feiertag) = 2 Soll-Tage;
        # KW 1/2032: 29., 30. im Jahr (31.12. frei). 19 Tage × 480 = 9120. Je Tag r/5, Wochen mit Feiertag und Randwoche anteilig:
        # r=1: 1+1+1+0,4+0,4 = 3,8 Tage = 1824 → HO 7296; r=2: 7,6 = 3648 → 5472; r=3: 11,4 = 5472 → 3648; r=4: 15,2 = 7296 → 1824
        for m in (None, 12):                                                             # der Monat Dezember rechnet hier dasselbe
            p = bericht.prognose(frisch(), 2031, m, heute=date(2031, 12, 1))
            erwartet = {0: "100,00 %", 1: fmt_prozent(7296 / 9120), 2: fmt_prozent(5472 / 9120), 3: fmt_prozent(3648 / 9120), 4: fmt_prozent(1824 / 9120), 5: "0,00 %"}
            self.assertEqual(self.quoten(p), erwartet, m)
            self.assertEqual((p["rest_tage"], p["quote_ende"], p["rate_auto"], p["buero"], p["buero_tage"]), (19, erwartet[1], 1.0, fmt_hhmm(1824), 4), m)

    def test_monat_ganz_in_der_zukunft_mit_feiertagswochen(self):
        """April 2031 ohne Daten: Wochen mit Karfreitag, Ostermontag und die Randwochen zählen anteilig."""
        p = bericht.prognose(frisch(), 2031, 4, heute=date(2031, 2, 20))
        # April 2031: KW 14 Di–Fr, KW 15 ohne Karfreitag, KW 16 ohne Ostermontag je 4 Tage, KW 17 5, KW 18 Mo–Mi 3; 20 Tage × 480 = 9600.
        # Je Tag r/5: r=1: 0,8 + 0,8 + 0,8 + 1 + 0,6 = 4,0 Tage = 1920 → 7680; r=4: 3,2 × 3 + 4 + 2,4 = 16 = 7680 → 1920
        q = self.quoten(p)
        self.assertEqual((p["rest_tage"], q[1], q[4], p["quote_ende"]), (20, fmt_prozent(7680 / 9600), fmt_prozent(1920 / 9600), fmt_prozent(7680 / 9600)))

    def test_eigener_freier_tag_im_monat_verkuerzt_ziel(self):
        """Ein eigener freier Tag ist kein Soll-Tag: er fällt aus Rest und Wochenziel (je Tag r / 5)."""
        db = frisch()
        db.jahr_setzen(2032, 30, [date(2032, 1, 16)])
        p = bericht.prognose(db, 2032, 1, heute=date(2031, 12, 29))
        # Januar 2032: KW 1 nur Fr 02.01. = 0,2; KW 2 ohne Di 06.01. 0,8; KW 3 ohne Fr 16.01. 0,8; KW 4 und 5 je 1,0 → 3,8 Tage = 1824
        # 19 Tage × 480 = 9120 → HO 7296 = 80,00 %
        self.assertEqual((p["rest_tage"], p["buero"], self.quoten(p)[1], p["quote_ende"]), (19, fmt_hhmm(1824), fmt_prozent(7296 / 9120), fmt_prozent(7296 / 9120)))

    def test_monatsende_heute_nur_der_anteil_der_randwoche(self):
        p = bericht.prognose(frisch(), 2031, 3, heute=date(2031, 3, 31))                 # Mo 31.03.: 1 von 5 Soll-Tagen seiner Woche
        self.assertEqual((self.quoten(p)[1], self.quoten(p)[5], p["quote_ende"]), ("80,00 %", "0,00 %", "80,00 %"))     # 0,2 × 480 = 96 von 480

    def teilzeit(self):
        """Liefert eine Datenbank mit einem Teilzeit-Abschnitt (32 Stunden, Montag bis Donnerstag) für 2031."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        return db

    def test_teilzeit_mo_do_ohne_daten(self):
        p = bericht.prognose(self.teilzeit(), 2031, 3, heute=date(2031, 2, 20))
        # 4 Wochen zu 4 Tagen und Mo 31.03. (1 von 4 Soll-Tagen Mo–Do): 17 × 480 = 8160; 1 Tag je Woche: 4,25 Tage = 2040 → HO 6120 = 75 %
        self.assertEqual((p["rest_tage"], p["rate_auto"], p["quote_ende"], self.quoten(p)[1]), (17, 1.0, "75,00 %", "75,00 %"))

    def test_teilzeit_mo_do_ein_von_vier_tagen_dienststelle(self):
        """Teilzeit Mo–Do: rate_auto bezieht sich auf 4 Arbeitstage, je Tag 1/4."""
        db = self.teilzeit()
        db.tag_setzen(date(2031, 3, 3), 0, 480, "", "")
        for t in (4, 5, 6):
            db.tag_setzen(date(2031, 3, t), 480, 0, "", "")
        p = bericht.prognose(db, 2031, 3, heute=self.HEUTE)
        # Anteil 1/4 × 4 Arbeitstage je Woche = 1 (nicht 1,2 wie mit einer 5-Tage-Woche); Rest 12., 13., 17.–20., 24.–27., 31. = 11 Tage.
        # Je Tag 1/4: KW 11 Ziel 4 × 1/4 = 1 (Rest 12., 13.), KW 12 und 13 je 1, KW 14 (31.03.) 0,25 → 3,25 Tage = 1560 = 26:00, gerundet 3
        self.assertEqual((p["rate_auto"], p["rest_tage"], p["buero_tage"], p["buero"]), (1.0, 11, 3, fmt_hhmm(1560)))

    def test_auswahl_bei_soll_wechsel_im_monat(self):
        """Soll-Wechsel im Monat (Teilzeit Mo–Do ab 17.03.): n und Tagessoll je Tag aus dem gültigen Abschnitt."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 3, 17), date(2031, 3, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do"))
        db.meta_setzen("buero_pro_woche_monat", "1")
        p = bericht.prognose(db, 2031, 3, heute=date(2031, 2, 20))
        # KW 10, 11: je 1 Tag zu 480; KW 12, 13: je 4 × 1/4 = 1 Tag zu 300; KW 14: Mo 31.03. (Teilzeit Mo–Do, n = 4) 1/4 × 300 = 75
        # Büro 480 + 480 + 300 + 300 + 75 = 1635 von 10 × 480 + 9 × 300 = 7500 → HO 5865 = 78,20 %
        self.assertEqual((p["rate"], p["rate_hand"], p["quote_ende"], p["geplant"]), (1.0, True, fmt_prozent(5865 / 7500), fmt_hhmm(7500)))

    def test_faschingsdienstag_in_der_woche(self):
        p = bericht.prognose(frisch(), 2031, 2, heute=date(2031, 1, 20))
        # Februar 2031: 4 volle Wochen, Faschingsdienstag 25.02. mit 4:00; letzte Woche im Schnitt (4 × 480 + 240) / 5 = 432
        # r=1: 3 × 480 + 432 = 1872 von 19 × 480 + 240 = 9360 → HO 7488 = 80 %; r=2: 3744 → 5616 = 60 %
        self.assertEqual((self.quoten(p)[1], self.quoten(p)[2]), ("80,00 %", "60,00 %"))

    def test_andere_grenze_und_ohne_grenze(self):
        from daten import konfig
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen({"ho_grenze": 60})
        p = bericht.prognose(self.laufende_woche(), 2031, 3, heute=self.HEUTE)
        self.assertEqual([v["rot"] for v in p["varianten"]], [True, True, False, False, False, False])        # Grenze 60 % von 7680 = 4608
        self.assertEqual((p["reserve_min"], p["status"]), (4608 - 3840, "sicher"))
        konfig.setzen({"ho_modus": "ohne"})
        p = bericht.prognose(self.laufende_woche(), 2031, 3, heute=self.HEUTE)
        self.assertEqual(([v["rot"] for v in p["varianten"]], p["reserve_min"]), ([False] * 6, 7680 - 3840))

    def test_rest_nur_abwesend_gibt_keine_prognose(self):
        for art in ("urlaub", "krank", "gleittag"):
            db = frisch()
            db.tag_setzen(date(2031, 3, 31), 0, 0, art, "")
            self.assertIsNone(bericht.prognose(db, 2031, 3, heute=date(2031, 3, 31)), art)

    def test_null_minuten_zaehlen_nicht_als_gearbeitet(self):
        db = frisch()
        db.tag_setzen(date(2031, 3, 10), 0, 0, "urlaub", "")    # nur Art
        db.tag_setzen(date(2031, 3, 11), 0, 0, "", "")          # 0 Minuten
        p = bericht.prognose(db, 2031, 3, heute=self.HEUTE)
        # kein gearbeiteter Tag: 1 Tag je Woche; KW 11 ohne Urlaubstag 4 von 5 Soll-Tagen = 0,8, KW 12 und 13 je 1, Mo 31.03. 0,2:
        # 3 Tage = 1440 von 14 × 480 = 6720 → HO 5280
        self.assertEqual((p["rate_auto"], p["rate_hand"], p["quote_ende"]), (1.0, False, fmt_prozent(5280 / 6720)))

    def test_monatsende_ist_heute(self):
        db = frisch()
        self.assertEqual(bericht.prognose(db, 2031, 3, heute=date(2031, 3, 31))["rest_tage"], 1)
        db.tag_setzen(date(2031, 3, 31), 480, 0, "", "")
        self.assertIsNone(bericht.prognose(db, 2031, 3, heute=date(2031, 3, 31)))
        self.assertIsNone(bericht.prognose(frisch(), 2031, 3, heute=date(2031, 4, 1)))  # vergangener Monat

    def test_letzter_tag_des_jahres(self):
        self.assertEqual(bericht.prognose(frisch(), 2031, heute=date(2031, 12, 30))["rest_tage"], 1)   # 31.12. ist frei (Voreinstellung)
        self.assertIsNone(bericht.prognose(frisch(), 2031, heute=date(2031, 12, 31)))
        self.assertIsNone(bericht.prognose(frisch(), 2031, 12, heute=date(2031, 12, 31)))

    def test_jahreswechsel_und_feiertage_im_rest(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 29), 480, 0, "", "")                               # Verlauf des alten Jahres zählt im neuen Monat nicht
        p = bericht.prognose(db, 2032, 1, heute=date(2031, 12, 29))
        self.assertEqual((p["rest_tage"], p["rate_auto"]), (20, 1.0))                   # Januar 2032: 22 Werktage ohne Neujahr und Hl. Drei Könige
        self.assertIsNone(bericht.prognose(db, 2031, heute=date(2032, 1, 2)))

    def test_schaltjahr_29_februar(self):
        db = frisch()
        db.tag_setzen(date(2028, 2, 1), 480, 0, "", "")
        p = bericht.prognose(db, 2028, 2, heute=date(2028, 2, 28))                      # Mo 28. und Di 29. (Faschingsdienstag)
        self.assertEqual((p["rest_tage"], p["rate_auto"], p["quote_ende"]), (2, 0.0, "100,00 %"))

    def test_teilzeit_und_elternzeit_im_rest(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 3, 17), date(2031, 3, 23), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        db.abschnitt_speichern(Abschnitt(date(2031, 3, 24), date(2031, 3, 31), 0.0, "elternzeit", ""))
        p = bericht.prognose(db, 2031, 3, heute=self.HEUTE)
        self.assertEqual((p["rest_tage"], p["geplant"]), (7, fmt_hhmm(7 * 480)))         # 12.–14. und 17.–20., die Elternzeit plant nichts

    def test_tag_ueber_mitternacht(self):
        db = frisch()
        db.tag_setzen(date(2031, 3, 11), 480, 0, "", "", kommen=22 * 60, gehen=30 * 60, pause=0)   # 22:00 bis 6:00 am Folgetag
        p = bericht.prognose(db, 2031, 3, heute=self.HEUTE)
        self.assertEqual((p["tag_laenge"], p["rate_auto"], p["quote_ende"]), (fmt_hhmm(480), 0.0, "100,00 %"))

    def test_horest_und_monat_liefern_beide_prognosen(self):
        db = self.zwei_tage()
        for r in (bericht.horest(db, 2031, 3), bericht.monat(db, 2031, 3)):
            self.assertEqual(r["monat_prognose"]["zeitraum"], "monat")
            self.assertEqual(r["jahr_prognose"]["zeitraum"], "jahr")

    def test_api_zeitraum(self):
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            def put(d):
                """Speichert die Büro-Angaben per PUT /api/buero und liefert den HTTP-Status."""
                req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}/api/buero", method="PUT", data=json.dumps(d).encode(), headers={"Content-Type": "application/json"})
                try:
                    with urllib.request.urlopen(req) as r:
                        return r.status
                except urllib.error.HTTPError as e:
                    return e.code
            self.assertEqual(put({"rate": 2, "zeitraum": "monat"}), 200)
            self.assertEqual((bericht.buero_rate(db, "monat"), bericht.buero_rate(db)), (2.0, None))
            self.assertEqual(put({"rate": 1, "zeitraum": "woche"}), 400)
            self.assertEqual(put({"rate": 1, "zeitraum": ["jahr"]}), 400)
            self.assertIsNone(bericht.buero_rate(db))
        finally:
            httpd.shutdown()
            httpd.server_close()


class ZeitraeumeInDerUebersicht(unittest.TestCase):
    """Auftrag vom 18.11.2026: Homeoffice-Übersicht zeigt Elternzeit und Kranktage als Zeiträume statt einzelner Tage.
    Zusammenhängend = nur durch arbeitsfreie Tage (Wochenende, Feiertag, freie Tage, Nicht-Arbeitstage des Abschnitts) getrennt."""

    def krank(self, db, j):
        """Liefert die Krankheitszeiträume des Jahres als Tupel (von, bis, Tage, Attest-Text, Attest-Datum)."""
        return [(k["von"], k["bis"], k["tage"], k["attest_text"], k["attest_datum"]) for k in bericht.steuer(db, j)["krank_zeitraeume"]]

    def test_ueber_wochenende_feiertag_und_einzeltag(self):
        db = frisch()
        for d in (date(2031, 3, 6), date(2031, 3, 7), date(2031, 3, 10)):                 # Do, Fr, Mo
            db.tag_setzen(d, 0, 0, "krank", "")
        for d in (date(2031, 4, 10), date(2031, 4, 15)):                                    # Do vor Karfreitag, Di nach Ostermontag
            db.tag_setzen(d, 0, 0, "krank", "")
        db.tag_setzen(date(2031, 6, 16), 0, 0, "krank", "")
        db.tag_setzen(date(2031, 6, 17), 0, 0, "krank_dienst", "")                          # Krank im Dienst trennt und zählt nicht
        db.tag_setzen(date(2031, 6, 18), 0, 0, "krank", "")
        self.assertEqual(self.krank(db, 2031), [("06.03.2031", "10.03.2031", 3, "ohne Attest", ""), ("10.04.2031", "15.04.2031", 2, "ohne Attest", ""),
                                                ("16.06.2031", "16.06.2031", 1, "ohne Attest", ""), ("18.06.2031", "18.06.2031", 1, "ohne Attest", "")])

    def test_attest_mit_und_gemischt(self):
        db = frisch()
        db.tag_setzen(date(2031, 5, 5), 0, 0, "krank", "")
        db.tag_setzen(date(2031, 5, 6), 0, 0, "krank_attest", "", attest="2031-05-07")
        db.tag_setzen(date(2031, 5, 7), 0, 0, "krank_attest", "", attest="2031-05-07")
        db.tag_setzen(date(2031, 5, 12), 0, 0, "krank_attest", "", attest="2031-05-12")
        self.assertEqual(self.krank(db, 2031), [("05.05.2031", "07.05.2031", 3, "teilweise mit Attest (2 von 3 Tagen)", "07.05.2031"),
                                                ("12.05.2031", "12.05.2031", 1, "mit Attest", "12.05.2031")])

    def test_ueber_jahreswechsel_gekappt_und_gekennzeichnet(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 30), 0, 0, "krank", "")                                # 31.12. und 1.1. sind frei
        db.tag_setzen(date(2032, 1, 2), 0, 0, "krank", "")
        alt, neu = bericht.steuer(db, 2031)["krank_zeitraeume"], bericht.steuer(db, 2032)["krank_zeitraeume"]
        self.assertEqual([(k["von"], k["bis"], k["tage"], k["ab_vorjahr"], k["ins_folgejahr"]) for k in alt], [("30.12.2031", "30.12.2031", 1, False, True)])
        self.assertEqual([(k["von"], k["bis"], k["tage"], k["ab_vorjahr"], k["ins_folgejahr"]) for k in neu], [("02.01.2032", "02.01.2032", 1, True, False)])

    def test_schaltjahr(self):
        db = frisch()
        for d in (date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1)):
            db.tag_setzen(d, 0, 0, "krank", "")
        self.assertEqual(self.krank(db, 2028), [("28.02.2028", "01.03.2028", 3, "ohne Attest", "")])

    def test_teilzeit_freier_freitag_trennt_nicht(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 9, 1), date(2031, 9, 30), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        db.tag_setzen(date(2031, 9, 11), 0, 0, "krank", "")                                 # Do, Fr ist frei, Mo
        db.tag_setzen(date(2031, 9, 15), 0, 0, "krank", "")
        self.assertEqual(self.krank(db, 2031), [("11.09.2031", "15.09.2031", 2, "ohne Attest", "")])

    def test_elternzeit_abschnitt_ueber_jahresgrenze(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 11, 17), date(2032, 2, 27), 0, "elternzeit", ""))
        alt, neu = bericht.steuer(db, 2031), bericht.steuer(db, 2032)
        zr = lambda s: [(z["von"], z["bis"], z["tage"], z["ab_vorjahr"], z["ins_folgejahr"]) for z in s["elternzeit_zeitraeume"]]
        self.assertEqual(zr(alt), [("17.11.2031", "30.12.2031", 29, False, True)])          # 24.–26.12. und 31.12. frei, trennen nicht
        self.assertEqual(zr(neu), [("02.01.2032", "27.02.2032", 40, True, False)])          # ohne Neujahr und Hl. Drei Könige
        self.assertEqual((alt["elternzeit_tage"], neu["elternzeit_tage"]), (29, 40))

    def test_exporte_zeigen_zeitraeume(self):
        from ausgabe import dokument
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 11, 17), date(2032, 2, 27), 0, "elternzeit", ""))
        db.tag_setzen(date(2031, 3, 6), 0, 0, "krank_attest", "", attest="2031-03-06")
        s = bericht.steuer(db, 2031)
        bl = dokument.steuer_dokument(s)
        self.assertIn(("t", bericht.ELTERNZEIT_KOPF, [["17.11.2031", "30.12.2031", "29", "geht 2032 weiter"]]), bl)     # Tabelle wie Krank, kein Fließtext
        self.assertIn(("t", bericht.KRANK_KOPF, [["06.03.2031", "06.03.2031", "1", "mit Attest", "06.03.2031", ""]]), bl)
        self.assertEqual([z["tage"] for z in s["elternzeit_zeitraeume"]], [29])
        self.assertNotIn("text", s["elternzeit_zeitraeume"][0])

    def test_alle_exportformate_zeigen_zeitraeume(self):
        import io
        import re
        import zipfile
        import zlib
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        db.abschnitt_speichern(Abschnitt(date(2031, 11, 17), date(2032, 2, 27), 0, "elternzeit", ""))

        def inhalt(roh: bytes) -> str:
            """Lesbarer Text einer Exportdatei: Zip-Dateien entpackt, PDF-Seiten entpackt."""
            if roh.startswith(b"PK"):
                z = zipfile.ZipFile(io.BytesIO(roh))
                return "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())
            if roh.startswith(b"%PDF"):
                return "".join(zlib.decompress(x).decode("latin-1") for x in re.findall(rb"stream\n(.*?)\nendstream", roh, re.S))
            return roh.decode("utf-8-sig")
        for endung in ("xlsx", "pdf"):
            with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/api/steuer/2031.{endung}") as r:
                self.assertEqual(r.status, 200, endung)
                text = inhalt(r.read())
            self.assertIn("17.11.2031", text, endung)
            self.assertIn("geht 2032 weiter", text, endung)
            if endung == "xlsx":
                self.assertNotIn('<t xml:space="preserve">29</t>', text)              # Tage bleiben in Excel eine Zahl, kein Text


class KrankNurAnArbeitstagen(unittest.TestCase):
    """Review 18.11.2026: Krank und Krank mit Attest zählen nur an Arbeitstagen laut Abschnitt (Teilzeit, Elternzeit), überall gleich:
    Kennzahl der Übersicht, Krank-Seite (Zahl, Phasen und Liste) und Zeiträume. „Krank im Dienst“ zählt nie."""

    def ueberall(self, db, j):
        """(Kennzahl der Übersicht, Kranktage der Krank-Seite, Summe der Phasen, Summe der Zeiträume, gezählte Tage der Liste der Krank-Seite)."""
        s, k = bericht.steuer(db, j), bericht.krank(db, j)
        return s["krank"], k["kranktage"], sum(p["tage"] for p in k["phasen"]), sum(z["tage"] for z in s["krank_zeitraeume"]), sum(x["zaehlt"] for x in k["liste"])

    def test_teilzeit_freier_freitag_zaehlt_nicht(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 9, 1), date(2031, 9, 30), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        for t in (11, 12, 15):                                                          # Do, Fr (frei laut Abschnitt), Mo
            db.tag_setzen(date(2031, 9, t), 0, 0, "krank", "")
        self.assertEqual(self.ueberall(db, 2031), (2, 2, 2, 2, 2))
        k = bericht.krank(db, 2031)
        self.assertEqual([(p["von"], p["bis"], p["tage"]) for p in k["phasen"]], [("2031-09-11", "2031-09-15", 2)])     # eine Phase, wie die Zeiträume
        self.assertEqual([e["zaehlt"] for e in k["liste"]], [True, False, True])
        self.assertEqual(bericht.monat(db, 2031, 9)["summe"]["krank"], 2)

    def test_krank_in_elternzeit_zaehlt_nicht(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 10, 1), date(2031, 10, 31), 0, "elternzeit", ""))
        db.tag_setzen(date(2031, 10, 15), 0, 0, "krank_attest", "", attest="2031-10-15")
        self.assertEqual(self.ueberall(db, 2031), (0, 0, 0, 0, 0))
        self.assertEqual((bericht.krank(db, 2031)["attest"], bericht.steuer(db, 2031)["elternzeit_tage"]), (0, 22))    # Oktober: 23 Werktage ohne 3.10.

    def test_elternzeit_trennt_krankphasen(self):
        """Prüfung 18.11.2026: Ein Abschnitt mit 0 h hat keinen Arbeitstag. Seine Werktage trennen trotzdem zwei Krankphasen,
        sonst schreibt ein Attest am 03.11. auch auf Kranktage im September."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 10, 1), date(2031, 10, 31), 0, "elternzeit", ""))
        for d in (date(2031, 9, 30), date(2031, 10, 15), date(2031, 11, 3)):           # Di vor, Mi in, Mo nach der Elternzeit
            db.tag_setzen(d, 0, 0, "krank", "")
        self.assertEqual(self.ueberall(db, 2031), (2, 2, 2, 2, 2))
        z = bericht.steuer(db, 2031)["krank_zeitraeume"]
        self.assertEqual([(x["von"], x["bis"], x["tage"]) for x in z], [("30.09.2031", "30.09.2031", 1), ("03.11.2031", "03.11.2031", 1)])
        phasen = [(p["von"], p["bis"], p["tage"]) for p in bericht.krank(db, 2031)["phasen"]]
        self.assertEqual(phasen, [("2031-11-03", "2031-11-03", 1), ("2031-10-15", "2031-10-15", 0), ("2031-09-30", "2031-09-30", 1)])
        self.assertEqual(server.krank_phase(db, date(2031, 11, 3)), [date(2031, 11, 3)])
        server.attest_fuer_phase(db, date(2031, 11, 3), "2031-11-03")
        self.assertEqual({t.datum: t.art for t in db.tage(2031)}[date(2031, 9, 30)], "krank")
        self.assertEqual((bericht.steuer(db, 2031)["krank_attest"], bericht.krank(db, 2031)["attest"]), (1, 1))

    def test_elternzeit_ueber_den_jahreswechsel_trennt(self):
        """Wie oben, aber die Elternzeit reicht ins Folgejahr: Phase, Zeiträume und Attest bleiben je Seite getrennt."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 12, 1), date(2032, 1, 31), 0, "elternzeit", ""))
        for d in (date(2031, 11, 28), date(2032, 2, 2)):                                # Fr vor, Mo nach der Elternzeit
            db.tag_setzen(d, 0, 0, "krank", "")
        for d in (date(2031, 11, 28), date(2032, 2, 2)):
            self.assertEqual(server.krank_phase(db, d), [d])
        for j, d in ((2031, "28.11.2031"), (2032, "02.02.2032")):
            z = bericht.steuer(db, j)["krank_zeitraeume"]
            self.assertEqual([(x["von"], x["bis"], x["tage"], x["hinweis"]) for x in z], [(d, d, 1, "")])

    def test_jahreswechsel_schaltjahr_und_feiertage(self):
        db = frisch()
        for d in (date(2031, 12, 30), date(2031, 12, 31), date(2032, 1, 1), date(2032, 1, 2)):     # 31.12. frei, Neujahr
            db.tag_setzen(d, 0, 0, "krank", "")
        for d in (date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1)):
            db.tag_setzen(d, 0, 0, "krank", "")
        for d in (date(2031, 4, 10), date(2031, 4, 11), date(2031, 4, 14), date(2031, 4, 15)):    # Do, Karfreitag, Ostermontag, Di
            db.tag_setzen(d, 0, 0, "krank", "")
        self.assertEqual(self.ueberall(db, 2031), (3, 3, 3, 3, 3))
        self.assertEqual(self.ueberall(db, 2032), (1, 1, 1, 1, 1))
        self.assertEqual(self.ueberall(db, 2028), (3, 3, 3, 3, 3))
        z = bericht.steuer(db, 2031)["krank_zeitraeume"]
        self.assertEqual([(x["von"], x["bis"], x["tage"], x["hinweis"]) for x in z], [("10.04.2031", "15.04.2031", 2, ""), ("30.12.2031", "30.12.2031", 1, "geht 2032 weiter")])

    def test_nur_am_wochenende_und_von_bis_aus_den_gezaehlten_tagen(self):
        db = frisch()
        for t in (7, 8, 9):                                                             # Fr, Sa, So
            db.tag_setzen(date(2031, 3, t), 0, 0, "krank", "")
        db.tag_setzen(date(2031, 3, 15), 0, 0, "krank", "")                             # Sa allein: zählt nicht, kein Zeitraum
        z = bericht.steuer(db, 2031)["krank_zeitraeume"]
        self.assertEqual([(x["von"], x["bis"], x["tage"]) for x in z], [("07.03.2031", "07.03.2031", 1)])
        self.assertEqual(self.ueberall(db, 2031), (1, 1, 1, 1, 1))

    def test_elternzeit_als_art_ohne_abschnitt(self):
        db = frisch()
        for t in range(5, 12):                                                          # Mo 05.05. bis So 11.05.2031
            db.tag_setzen(date(2031, 5, t), 0, 0, "elternzeit", "")
        s = bericht.steuer(db, 2031)
        self.assertEqual([(z["von"], z["bis"], z["tage"], z["hinweis"]) for z in s["elternzeit_zeitraeume"]], [("05.05.2031", "09.05.2031", 5, "")])
        self.assertEqual(s["elternzeit_tage"], 5)

    def test_elternzeit_ueber_zwei_jahreswechsel(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2029, 3, 1), date(2032, 2, 27), 0, "elternzeit", ""))
        s = bericht.steuer(db, 2031)
        z = s["elternzeit_zeitraeume"]
        self.assertEqual([(x["von"], x["bis"], x["ab_vorjahr"], x["ins_folgejahr"], x["hinweis"]) for x in z],
                         [("02.01.2031", "30.12.2031", True, True, "begann vor 2031, geht 2032 weiter")])
        self.assertEqual(z[0]["tage"], s["elternzeit_tage"])


class KrankOhneAttest(unittest.TestCase):
    """Prüft den Hinweis auf ein fehlendes Attest ab dem 4. Krankheitstag, auch über Wochenende, Feiertag, Jahreswechsel und freie Teilzeit-Tage."""
    def test_ab_tag_4_ohne_attest_hinweis(self):
        db = frisch()
        for tag in (3, 4, 5, 6):                                   # Mo bis Do 2033-05: 4 Tage
            db.tag_setzen(date(2033, 5, tag), 0, 0, "krank", "")
        l = bericht.krank(db, 2033)["liste"]
        self.assertEqual([bool(e.get("hinweis")) for e in l], [False, False, False, True])
        db.tag_setzen(date(2033, 5, 6), 0, 0, "krank_attest", "", 0, "2033-05-06")
        self.assertFalse(any(e.get("hinweis") for e in bericht.krank(db, 2033)["liste"]))
        db.tag_setzen(date(2020, 5, 4), 0, 0, "krank", "")
        for tag in (5, 6, 7, 8):
            db.tag_setzen(date(2020, 5, tag), 0, 0, "krank", "")
        self.assertFalse(any(e.get("hinweis") for e in bericht.krank(db, 2020)["liste"]))      # vergangene Phase: kein Hinweis
        db.tag_setzen(date(2033, 5, 10), 0, 0, "krank", "")         # neue Phase, 1 Tag
        self.assertFalse(any(e.get("hinweis") for e in bericht.krank(db, 2033)["liste"]))

    @staticmethod
    def _status(db, tage, heute, jahr=None):
        """Trägt die Tage krank ohne Attest ein und gibt den Status der jüngsten Phase am Tag heute zurück."""
        for d in tage:
            db.tag_setzen(d, 0, 0, "krank", "")
        return bericht.krank(db, jahr or heute.year, heute)["phasen"][0]["status"]

    def test_phase_laeuft_ueber_wochenende_weiter(self):
        """Mo–Fr krank: am Sa und So läuft die Phase noch (Attest fehlt), am Mo ohne Eintrag ist sie vorbei."""
        woche = [date(2033, 5, t) for t in range(2, 7)]               # Mo 02.05. bis Fr 06.05.2033
        for heute, status in ((date(2033, 5, 7), "fehlt"), (date(2033, 5, 8), "fehlt"), (date(2033, 5, 9), "ohne")):
            with self.subTest(heute=heute):
                self.assertEqual(self._status(frisch(), woche, heute), status)

    def test_phase_laeuft_ueber_feiertag_weiter(self):
        """Fr 10.06. bis Mi 15.06.2033 krank, heute Fronleichnam (Do 16.06.): läuft noch; am Fr 17.06. ohne Eintrag vorbei."""
        tage = [date(2033, 6, 10), date(2033, 6, 13), date(2033, 6, 14), date(2033, 6, 15)]
        self.assertEqual(self._status(frisch(), tage, date(2033, 6, 16)), "fehlt")
        self.assertEqual(self._status(frisch(), tage, date(2033, 6, 17)), "ohne")

    def test_phase_laeuft_ueber_jahreswechsel_weiter(self):
        """Mo 22.12. bis Di 30.12.2031 krank (Feiertage dazwischen), heute Neujahr 2032: Die Phase von 2031 läuft noch."""
        tage = [date(2031, 12, t) for t in (22, 23, 29, 30)]
        self.assertEqual(self._status(frisch(), tage, date(2032, 1, 1), 2031), "fehlt")
        self.assertEqual(self._status(frisch(), tage, date(2032, 1, 2), 2031), "ohne")      # Fr 02.01.2032 ist Arbeitstag

    def test_phase_laeuft_ueber_freien_tag_der_teilzeit_weiter(self):
        """Teilzeit Mo–Do: Mo–Do krank, heute der freie Freitag: läuft noch; Elternzeit (0 h) trennt dagegen an jedem Werktag."""
        tage = [date(2033, 5, t) for t in range(2, 6)]
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2033, 1, 1), date(2033, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.assertEqual(self._status(db, tage, date(2033, 5, 6)), "fehlt")
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2033, 5, 6), date(2033, 12, 31), 0, "elternzeit", ""))
        self.assertEqual(self._status(db, tage, date(2033, 5, 6)), "ohne")

    def test_phase_mit_attest_fehlt_nie(self):
        """Mit Attest kein Hinweis, auch wenn die Phase noch läuft (Sa nach Mo–Fr)."""
        db = frisch()
        for t in range(2, 6):
            db.tag_setzen(date(2033, 5, t), 0, 0, "krank", "")
        db.tag_setzen(date(2033, 5, 6), 0, 0, "krank_attest", "", 0, "2033-05-06")
        self.assertEqual(bericht.krank(db, 2033, date(2033, 5, 7))["phasen"][0]["status"], "attest")

    def test_krank_mit_attest_ohne_datum_gilt_als_attest(self):
        """Fund K2: Art „Krank mit Attest“ ohne Abgabedatum (in der Oberfläche freiwillig) gilt auf der Krank-Seite wie in der Übersicht als Attest."""
        db = frisch()
        for t in range(2, 6):
            db.tag_setzen(date(2033, 5, t), 0, 0, "krank", "")
        db.tag_setzen(date(2033, 5, 6), 0, 0, "krank_attest", "")
        k = bericht.krank(db, 2033, date(2033, 5, 7))
        self.assertEqual(k["phasen"][0]["status"], "attest")
        self.assertEqual(k["attest_fehlt"], 0)
        self.assertFalse(any(e.get("hinweis") for e in k["liste"]))
        self.assertEqual(bericht.steuer(db, 2033)["krank_zeitraeume"][0]["attest_text"], bericht.ATTEST_TEILWEISE.format(mit=1, alle=5))

    def attest_zahlen(self, db, j):
        """(mit Attest, ohne Attest) eines Jahres; prüft, dass Seite Krank, Kennzahl der Übersicht und Zeiträume dieselbe Zahl nennen."""
        k, s = bericht.krank(db, j), bericht.steuer(db, j)
        self.assertEqual((k["attest"], s["krank_attest"]), (sum(z["attest_tage"] for z in s["krank_zeitraeume"]),) * 2)
        return k["attest"], k["ohne_attest"]

    def test_abgabedatum_an_der_art_krank_zaehlt_als_attest(self):
        """Fund 27.12.2026: Art „Krank“ mit Abgabedatum zeigte „mit Attest 0“, die Tabelle der Übersicht aber „1 von 5 Tagen“."""
        db = frisch()
        for t in range(2, 7):                                      # Mo bis Fr
            db.tag_setzen(date(2026, 11, t), 0, 0, "krank", "", attest="2026-11-05" if t == 5 else "")
        self.assertEqual(self.attest_zahlen(db, 2026), (1, 4))
        self.assertIn(["davon mit Attest", 1], [list(z) for z in bericht.uebersicht_zeilen(bericht.steuer(db, 2026))])

    def test_abgabedatum_zaehlt_nur_an_kranktagen_des_jahres(self):
        """Grenzfälle: Jahreswechsel je Jahr getrennt, freier Tag der Teilzeit und „Krank im Dienst“ zählen auch mit Abgabedatum nicht."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2032, 1, 1), date(2032, 1, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        db.tag_setzen(date(2031, 12, 30), 0, 0, "krank", "", attest="2031-12-30")      # Di
        db.tag_setzen(date(2032, 1, 2), 0, 0, "krank", "", attest="2032-01-02")        # Fr, frei laut Abschnitt
        db.tag_setzen(date(2032, 1, 5), 0, 0, "krank", "")                             # Mo
        db.tag_setzen(date(2032, 1, 7), 0, 0, "krank_dienst", "", attest="2032-01-07")
        self.assertEqual(self.attest_zahlen(db, 2031), (1, 0))
        self.assertEqual(self.attest_zahlen(db, 2032), (0, 1))


class Fasching(unittest.TestCase):
    """Prüft, dass der Faschingsdienstag ein halbes Soll hat."""
    def test_faschingsdienstag_halbes_soll(self):
        from kern import regeln
        self.assertEqual(regeln.tagessoll_min(date(2026, 2, 17), []), 240)       # Faschingsdienstag 2026
        self.assertEqual(regeln.tagessoll_min(date(2026, 2, 18), []), 480)
        self.assertEqual(regeln.tagessoll_min(date(2025, 3, 4), []), 240)
        db = frisch()
        db.tag_setzen(date(2026, 2, 17), 240, 0, "", "")
        z = [x for x in bericht.monat(db, 2026, 2)["tage"] if x["tag"] == 17][0]
        self.assertEqual((z["soll_zeit"], z["feiertag"]), ("04:00", "Faschingsdienstag · Soll 4 Std."))


class Grenzen(unittest.TestCase):
    """Prüft die Obergrenze der Gleittage (höchstens 20) und die optionalen Familientage."""
    def test_gleittage_max_20_und_familientage_optional(self):
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            def put(pfad, d):
                """Schickt Daten per PUT an den Pfad und liefert den HTTP-Status."""
                req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}{pfad}", method="PUT", data=json.dumps(d).encode(), headers={"Content-Type": "application/json"})
                try:
                    with urllib.request.urlopen(req) as r:
                        return r.status
                except urllib.error.HTTPError as e:
                    return e.code
            tage = [date(2036, 1, 1).toordinal() + n for n in range(0, 40)]
            ok = 0
            for o in tage:
                d = date.fromordinal(o)
                if regeln.ist_werktag(d, set()) and ok < 20:                   # 01.01. ist Feiertag: Gleittag nur an Werktagen
                    self.assertEqual(put("/api/tag", {"datum": d.isoformat(), "art": "gleittag"}), 200)
                    ok += 1
            self.assertEqual(ok, 20)
            nxt = next(date.fromordinal(o) for o in tage if date.fromordinal(o).weekday() < 5 and date.fromordinal(o) > date(2036, 2, 1))
            self.assertEqual(put("/api/tag", {"datum": nxt.isoformat(), "art": "gleittag"}), 400)               # 21. Gleittag
            self.assertEqual(put("/api/tag", {"datum": "2036-03-03", "art": "familientag"}), 400)               # Familientage standardmäßig aus
            self.assertEqual(put("/api/familientage", {"jahr": 2036, "aktiv": True}), 200)
            self.assertEqual(put("/api/tag", {"datum": "2036-03-03", "art": "familientag"}), 200)
            self.assertEqual(bericht.urlaub_stand(db, 2036)["familientage"], 1)
            self.assertEqual(put("/api/familientage", {"jahr": 2036, "aktiv": False}), 400)                     # noch Familientage eingetragen
            self.assertEqual(put("/api/tag", {"datum": "2036-03-03", "art": ""}), 200)
            self.assertEqual(put("/api/familientage", {"jahr": 2036, "aktiv": False}), 200)
        finally:
            httpd.shutdown()
            httpd.server_close()


class Exportformate(unittest.TestCase):
    """Prüft die Exporte als JSON, CSV und Word, auch über die HTTP-Endpunkte."""
    def test_json_csv(self):
        from ausgabe import export
        db = frisch()
        db.tag_setzen(date(2035, 4, 3), 300, 60, "", "Büro & Co <1>")
        z = export.alle_tage(db)
        self.assertEqual((z[0]["datum"], z[0]["ho"], z[0]["dienststelle"]), ("2035-04-03", "05:00", "01:00"))
        self.assertEqual(z[0]["notiz"], "Büro & Co <1>")
        self.assertTrue(export.tage_csv(z).decode("utf-8-sig").startswith("datum;art;"))

    def test_word(self):
        import zipfile, io
        from ausgabe import dokument
        import xml.etree.ElementTree as ET
        db = frisch()
        db.tag_setzen(date(2036, 5, 6), 300, 60, "", "Büro & Co")
        bl = dokument.monat_dokument(db, 2036, 5)
        w = zipfile.ZipFile(io.BytesIO(dokument.zu_docx(bl)))
        self.assertIn("word/document.xml", w.namelist())
        ET.fromstring(w.read("word/document.xml"))
        self.assertIn("Büro &amp; Co".encode("utf-8"), w.read("word/document.xml"))

    def test_word_ohne_bidi_und_del(self):
        """Überschrift und Tabellenzelle (kein Notizfeld) mit Bidi-Zeichen und DEL: Word enthält sie nicht (wie export.py)."""
        import zipfile, io
        boese = "A‮B\x7fC⁦D‏"
        bl = [("h", boese), ("t", ["Angabe", "Wert"], [[boese, "1"]])]
        xml = zipfile.ZipFile(io.BytesIO(dokument.zu_docx(bl))).read("word/document.xml").decode("utf-8")
        self.assertIn("ABCD", xml)
        for z in "‮\x7f⁦‏":
            self.assertNotIn(z, xml, repr(z))

    def test_http_endpunkte(self):
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            def get(pfad):
                """Ruft den Pfad per GET ab und liefert Status, Inhaltstyp und Inhalt."""
                r = urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}{pfad}")
                return r.status, r.headers["Content-Type"], r.read()
            for pfad, typ in (("/api/export.json", "json"), ("/api/export.csv", "csv"), ("/api/monat/2035/4.csv", "csv"), ("/api/monat/2035/4.xlsx", "spreadsheet"),
                              ("/api/steuer/2035.xlsx", "spreadsheet"), ("/api/monatsnachweis/2035/4.docx", "wordprocessing")):
                s, ct, body = get(pfad)
                self.assertEqual(s, 200, pfad)
                self.assertIn(typ, ct, pfad)
                self.assertTrue(body, pfad)
        finally:
            httpd.shutdown()
            httpd.server_close()


class Notizen(unittest.TestCase):
    """Prüft, welche Notizen neben der Art überflüssig sind (etwa „Urlaub“ an einem Urlaubstag) und welche bleiben."""
    def test_ueberfluessig(self):
        from kern import notiz
        for art, n in (("gleittag", "Gleittage"), ("gleittag", "Gleittag"), ("urlaub", "Urlaub Oktober"), ("krank", "21.05.2019 - 24.05.2019"),
                       ("urlaub", "31.07"), ("krank_dienst", "Krank im Dienst"), ("krank", "Krank")):
            self.assertTrue(notiz.ueberfluessig(art, n), (art, n))
        for art, n in (("krank", "Knie"), ("urlaub", "Southside 2024"), ("urlaub", "Urlaub Hochzeit"), ("", "Gleittag"), ("urlaub", "Urlaub eingereicht 23.12.2026"), ("gleittag", "Geburtstag Gleittag")):
            self.assertFalse(notiz.ueberfluessig(art, n), (art, n))


class Server(unittest.TestCase):
    """Prüft die HTTP-Schnittstelle eines laufenden Servers: Attest, Kalender (ICS), Tage, Stempeluhr, Gleitzeit, PDF und Sicherung."""
    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def call(self, methode, pfad, daten=None):
        """Schickt eine Anfrage mit JSON-Kopf an den Server und liefert Status, Kopfzeilen und Inhalt, auch bei HTTP-Fehlern."""
        return testhilfen.json_aufruf(self.port, methode, pfad, daten)

    def js(self, *a):
        """Schickt eine Anfrage und liefert Status und die gelesene JSON-Antwort."""
        s, h, b = self.call(*a)
        return s, json.loads(b)

    def test_attest_datum(self):
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2032-02-02", "art": "krank_attest", "attest": "2032-02-04"})[0], 200)
        k = self.js("GET", "/api/krank/2032")[1]
        self.assertEqual(k["liste"][0]["attest"], "04.02.2032")
        s = self.js("GET", "/api/steuer/2032")[1]
        self.assertEqual(s["krank_zeitraeume"][0]["attest_datum"], "04.02.2032")
        # Attest-Datum bei anderer Art wird verworfen
        self.js("PUT", "/api/tag", {"datum": "2032-02-02", "art": "urlaub", "attest": "2032-02-04"})
        self.assertEqual(self.js("GET", "/api/krank/2032")[1]["liste"], [])
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2032-02-02", "art": "krank", "attest": "morgen"})[0], 400)

    def test_attest_phase_ueber_freien_teilzeit_tag(self):
        """Review 18.11.2026: Die Attest-Phase trennt wie die Zeiträume nur an Arbeitstagen laut Abschnitt (Teilzeit Mo–Do: der Freitag trennt nicht)."""
        self.db.abschnitt_speichern(Abschnitt(date(2039, 9, 1), date(2039, 9, 30), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.js("PUT", "/api/tag", {"datum": "2039-09-08", "art": "krank"})                                  # Do
        self.js("PUT", "/api/tag", {"datum": "2039-09-12", "art": "krank", "attest": "2039-09-12"})          # Mo
        l = {e["iso"]: e["attest"] for e in self.js("GET", "/api/krank/2039")[1]["liste"]}
        self.assertEqual(l, {"2039-09-08": "12.09.2039", "2039-09-12": "12.09.2039"})

    def test_attest_gilt_fuer_ganze_phase(self):
        for tag in ("2034-03-06", "2034-03-07", "2034-03-08", "2034-03-09", "2034-03-10", "2034-03-13"):    # Mo bis Fr, dann nach dem Wochenende Mo
            self.js("PUT", "/api/tag", {"datum": tag, "art": "krank"})
        self.js("PUT", "/api/tag", {"datum": "2034-03-15", "art": "krank"})                                  # Mi: eigene Phase (Di fehlt)
        self.js("PUT", "/api/tag", {"datum": "2034-03-08", "art": "krank", "attest": "2034-03-08"})
        l = {e["iso"]: e["attest"] for e in self.js("GET", "/api/krank/2034")[1]["liste"]}
        self.assertEqual([l[t] for t in ("2034-03-06", "2034-03-10", "2034-03-13")], ["08.03.2034"] * 3)      # ganze Folge über das Wochenende
        self.assertEqual(l["2034-03-15"], "")
        k = self.js("GET", "/api/krank/2034")[1]
        self.assertEqual(k["attest"], 6)
        self.js("PUT", "/api/tag", {"datum": "2034-03-07", "art": "krank_attest", "attest": ""})             # falsch: Löschen räumt die Folge
        self.assertEqual(self.js("GET", "/api/krank/2034")[1]["attest"], 0)

    def test_ics(self):
        for d, art in (("2036-03-04", "urlaub"), ("2036-03-06", "urlaub"), ("2036-03-07", "urlaub"), ("2036-03-10", "urlaub"), ("2036-03-12", "gleittag"), ("2036-03-13", "krank")):
            self.js("PUT", "/api/tag", {"datum": d, "art": art, "notiz": "geheim"})
        s, h, b = self.call("GET", "/api/kalender/2036.ics")
        t = b.decode("utf-8")
        self.assertEqual(s, 200)
        self.assertIn("text/calendar", h["Content-Type"])
        self.assertIn("BEGIN:VCALENDAR", t)
        self.assertIn("DTSTART;VALUE=DATE:20360306", t)    # Do, Fr, (Sa/So frei), Mo = ein Termin, Ende exklusiv
        self.assertIn("DTEND;VALUE=DATE:20360311", t)
        self.assertEqual(t.count("SUMMARY:Erholungsurlaub"), 2)       # Mi 04.03. getrennt (Do 05.03. fehlt)
        self.assertIn("SUMMARY:Gleittag", t)
        self.assertIn("SUMMARY:Krank", t)
        self.assertNotIn("geheim", t)
        self.assertEqual(t.count("BEGIN:VEVENT"), t.count("END:VEVENT"))
        self.assertEqual(self.call("GET", "/api/kalender.ics")[0], 200)

    def test_api_und_speichern(self):
        from daten import konfig
        self.addCleanup(konfig.zuruecksetzen)
        s, r = self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 75}, "modus": "ab_datum", "ab": "2040-01-01"})
        self.assertEqual(s, 200)
        self.assertEqual([v["ab"] for v in r["versionen"]], [konfig.BEGINN, "2040-01-01"])
        self.assertEqual(self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 0}})[0], 400)
        self.assertEqual(self.js("PUT", "/api/konfig", {"werte": {}, "modus": "ab_datum", "ab": "kaputt"})[0], 400)
        self.assertEqual(self.db.meta_lesen("konfig").count("2040-01-01"), 1)
        konfig.zuruecksetzen()
        konfig.laden(self.db)                                                         # nach Neustart wieder da
        self.assertEqual(konfig.fuer("2040-06-01")["ho_grenze"], 75)
        s, r = self.js("DELETE", "/api/konfig/2040-01-01")
        self.assertEqual(s, 200)
        self.assertEqual(len(r["versionen"]), 1)
        self.assertEqual(self.js("DELETE", "/api/konfig/0001-01-01")[0], 400)

    def test_stempel_api_und_heute(self):
        self.assertFalse(self.js("GET", "/api/stempel")[1]["laeuft"])
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})[0], 200)
        self.assertTrue(self.js("GET", "/api/heute")[1]["stempel_laeuft"])
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})[0], 400)
        s, r = self.js("POST", "/api/stempel", {"aktion": "stop", "art": "dst"})
        self.assertEqual(s, 200)
        self.assertFalse(r["laeuft"])
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "nix"})[0], 400)

    def test_gleitzeit_woche_pdf_sicherung(self):
        s, g = self.js("PUT", "/api/gleitzeit", {"stand": "57:40", "datum": "2032-03-01"})
        self.assertEqual(s, 200)
        self.assertEqual(self.js("GET", "/api/woche/2032/9")[0], 200)
        self.assertEqual(self.js("GET", "/api/woche/2032/99")[0], 400)
        self.assertEqual(self.js("PUT", "/api/gleitzeit", {"stand": "abc"})[0], 400)
        s, h, b = self.call("GET", "/api/sicherung")
        self.assertEqual(s, 200)
        self.assertTrue(b.startswith(b"SQLite format 3"))
        self.assertIn("attachment", h["Content-Disposition"])
        self.assertTrue(dokument.monat_pdf(self.db, 2032, 2).startswith(b"%PDF"))


class ProfileMitGueltigerAkzentfarbe(unittest.TestCase):
    """Jedes mitgelieferte Profil nennt eine der 6 Akzentfarben der Oberfläche (AKZENTE in darstellung.js) oder keine; eine andere zeigte die App still als Blau."""

    def test_akzent_ist_eine_der_6_farben(self):
        from tests.webtext import lesen
        quelle = lesen("darstellung.js")
        akzente = set(re.findall(r'"(#[0-9a-f]{6})"', re.search(r"const AKZENTE = \{(.*?)\}", quelle).group(1)))
        self.assertEqual(len(akzente), 6)
        for name, profil in konfig.PROFILE_FEST.items():
            with self.subTest(profil=name):
                self.assertIn(profil["akzent"], akzente | {""})


class ProfilNurBuero(unittest.TestCase):
    """Mitgeliefertes Profil „Nur Büro“ (seit 18.11.2026, vorher ein privates Profil): 40,5 Stunden, 28 Urlaubstage, kein Homeoffice,
    Faschingsdienstag normal, Bayern mit Mariä Himmelfahrt, 24.12. und 31.12. Arbeitstage, weniger Seiten."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        from daten import konfig
        konfig.zuruecksetzen()

    def test_regeln(self):
        from kern import feiertage, regeln
        from daten import konfig
        from daten.profil_nur_buero import NAME
        w = konfig.PROFILE_FEST[NAME]["werte"]
        self.assertEqual(konfig.pruefen(w), w)                                                  # jedes Feld gültig, Module in der festen Reihenfolge
        self.assertEqual(w["module_aus"], ["horest", "gleittage", "familientage", "angespart", "freizeit", "nachweis", "ex_office", "ex_daten"])
        self.assertEqual((konfig.PROFILE_FEST[NAME]["akzent"], konfig.PROFILE_FEST[NAME]["farbe"]), ("#007aff", "auto"))
        db = frisch()
        self.assertEqual(db.jahr_einstellung(2031)["anspruch"], 30.0)                           # Voreinstellung
        self.assertNotIn(date(2031, 8, 15), feiertage.feiertage(2031))
        konfig.aendern(w, "rueckwirkend")
        self.assertEqual(db.jahr_einstellung(2031)["anspruch"], 28.0)                           # Jahr ohne eigenen Wert folgt der Regel
        db.jahr_setzen(2031, 25, [])
        self.assertEqual(db.jahr_einstellung(2031)["anspruch"], 25.0)                           # ein eigener Wert bleibt
        self.assertEqual(feiertage.feiertage(2031)[date(2031, 8, 15)], "Mariä Himmelfahrt")
        self.assertEqual(regeln.tagessoll_min(date(2031, 6, 3), []), 486)                       # 40,5 Std. auf 5 Tage = 8:06
        self.assertEqual(regeln.tagessoll_min(date(2031, 2, 25), []), 486)                      # Faschingsdienstag 2031: normaler Tag
        self.assertEqual(regeln.ho_grenze(), 100)                                               # kein Homeoffice: keine Quote
        self.assertFalse(feiertage.ist_frei(date(2031, 12, 24)))                                # 24.12. Arbeitstag
        self.assertFalse(feiertage.ist_frei(date(2031, 12, 31)))                                # 31.12. Arbeitstag

    def test_waehlen_ohne_server(self):
        from daten import konfig
        from daten.profil_nur_buero import NAME
        db = frisch()
        self.assertEqual((konfig.gewaehlt(db), konfig.voreinstellung(db)), ("", konfig.voreinstellung()))
        konfig.profil_waehlen(db, NAME)
        self.assertEqual((konfig.gewaehlt(db), konfig.voreinstellung(db)), (NAME, NAME))
        self.assertEqual(konfig.CFG, konfig.PROFILE_FEST[NAME]["werte"])
        self.assertNotIn(("meta", konfig.PROFIL_WAHL), db.saetze())                             # die Wahl gilt je Gerät, nicht im Sync
        db.meta_setzen(konfig.PROFIL_WAHL, "Gibt es nicht")                                     # z. B. Profil-Datei fehlt: dann die mitgelieferte Voreinstellung
        self.assertEqual(konfig.voreinstellung(db), konfig.voreinstellung())


class ProfilNurHomeoffice(unittest.TestCase):
    """Mitgeliefertes Profil „Nur Homeoffice“ (Auftrag 18.11.2026, seit 19.11.2026 eines von fünf und ab Werk aus, funktionen.md 6.1): ho_modus „nur“, nur der HO-Spielraum ist aus (gibt es ohne Grenze nicht),
    sonst die eingebauten Regeln. Rechenkern, Zu tun und Startfrage laufen damit ohne Quote."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        from daten import konfig
        konfig.zuruecksetzen()

    def test_werte_und_farbe(self):
        from daten import konfig
        from daten.profil_nur_homeoffice import NAME, BESCHREIBUNG
        p = konfig.PROFILE_FEST[NAME]
        self.assertEqual(p["werte"], {**konfig.STANDARD, "ho_modus": "nur", "module_aus": ["horest", "gleittage", "familientage", "freizeit", "monatsnachweis"]})
        self.assertEqual((p["farbe"], p["beschreibung"], BESCHREIBUNG), ("auto", "Nur Homeoffice, ohne Büro-Tage.", "Nur Homeoffice, ohne Büro-Tage."))
        self.assertFalse(p["voreinstellung"])
        self.assertEqual(p["akzent"], "#007aff")                                          # Blau der 6 Akzentfarben; den Kontrast passt darstellung.js an (test_themen)
        from daten.profil_buero_homeoffice import NAME as BUERO_HOMEOFFICE
        self.assertEqual(list(konfig.PROFILE_FEST), ["Nur Zeiterfassung", "Mit Homeoffice-Grenze", BUERO_HOMEOFFICE, "Nur Büro", NAME])   # Reihenfolge der Vorlagen (funktionen.md 6.1)
        self.assertEqual(konfig.voreinstellung(), BUERO_HOMEOFFICE)                       # Voreinstellung bleibt „Büro + Homeoffice“, auch wenn es nicht vorne steht

    def test_gleittage_und_freizeit_nur_bei_buero_und_homeoffice(self):
        """Vorgabe 18.11.2026: Gleittage und Freizeitkonto gibt es nur im Profil „Büro + Homeoffice“, nicht in „Nur Büro“ und „Nur Homeoffice“.
        Die Vorlagen vom 19.11.2026 behalten beide (funktionen.md 6.1, Festlegung bis zu einer anderen Entscheidung)."""
        from daten import konfig
        from daten.profil_buero_homeoffice import NAME as BUERO_HOMEOFFICE
        mit = {BUERO_HOMEOFFICE, "Nur Zeiterfassung", "Mit Homeoffice-Grenze"}
        for name, p in konfig.PROFILE_FEST.items():
            for modul in ("gleittage", "freizeit"):
                self.assertEqual(modul not in p["werte"]["module_aus"], name in mit, (name, modul))

    def test_rechenkern_und_zu_tun_ohne_quote(self):
        from daten import konfig
        from kern import regeln, zutun
        from daten.profil_nur_homeoffice import NAME
        db = frisch()
        konfig.profil_waehlen(db, NAME)
        self.assertEqual(regeln.ho_grenze(date(2031, 6, 3)), 100)
        for t in range(2, 7):
            db.tag_setzen(date(2031, 6, t), 480, 0, "", "")
        s = regeln.summe(db.tage(2031), set(), db.abschnitte(2031), date(2031, 1, 1), date(2031, 12, 31))
        self.assertFalse(s["quote_rot"])                                                  # 100 % Homeoffice ist hier kein Verstoß
        self.assertFalse([e for e in zutun.eintraege(db, date(2031, 6, 7), {}) if e["id"] == "quote-grenze"])
        self.assertEqual(konfig.gewaehlt(db), NAME)

if __name__ == "__main__":
    unittest.main()


class Konfig(unittest.TestCase):
    """Prüft die Einstellungen: Bundesland, Arbeitszeit, Module, Gültigkeit ab Datum und deren Prüfung über die API."""
    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        from daten import konfig
        konfig.zuruecksetzen()

    def test_bundesland_und_regeln(self):
        from daten import konfig
        from kern import feiertage, regeln
        from datetime import date
        self.assertIn(date(2030, 11, 1), feiertage.feiertage(2030))                 # Bayern: Allerheiligen
        konfig.setzen({"bundesland": "BE"})
        self.assertNotIn(date(2030, 11, 1), feiertage.feiertage(2030))
        self.assertIn(date(2030, 3, 8), feiertage.feiertage(2030))                  # Berlin: Frauentag
        konfig.setzen({"bundesland": "SN"})
        self.assertEqual(feiertage.feiertage(2030)[date(2030, 11, 20)], "Buß- und Bettag")
        konfig.setzen({"silvester_frei": False, "heiligabend_frei": False})
        self.assertNotIn(date(2030, 12, 31), feiertage.freie_tage(2030))
        konfig.setzen({"fasching_std": None})
        self.assertFalse(feiertage.ist_faschingsdienstag(date(2030, 3, 5)))
        self.assertEqual(regeln.tagessoll_min(date(2030, 3, 5), []), 480)
        konfig.setzen({"ho_grenze": 60})
        self.assertEqual(regeln.grenze_min(1000), 600)
        konfig.setzen({"gleittage_max": 5, "familientage_max": 3})
        self.assertEqual((regeln.gleittage_max(2030), regeln.familientage_max(2030)), (5, 3))

    def test_standardarbeitszeit(self):
        from daten import konfig
        from kern import regeln
        from datetime import date
        konfig.setzen({"wochenstunden": 30, "arbeitstage": "Mo,Di,Mi"})
        self.assertEqual(regeln.tagessoll_min(date(2030, 6, 3), []), 600)            # 30 h auf 3 Tage
        self.assertTrue(regeln.ist_soll_tag(date(2030, 6, 5), frozenset(), []))      # Mi
        self.assertFalse(regeln.ist_soll_tag(date(2030, 6, 6), frozenset(), []))     # Do

    def test_module_abschalten_gilt_fuer_alle_zeitraeume(self):
        """Wunsch vom 17.11.2026: Module lassen sich abschalten; die Wahl steht in jeder Version der Regeln, die Gültigkeiten bleiben."""
        from daten import konfig
        konfig.aendern({"wochenstunden": 30}, "ab_datum", "2030-01-01")
        konfig.aendern({"module_aus": ["sicherung", "gleittage"]}, "ueberall")
        self.assertEqual(len(konfig.VERSIONEN), 2)
        for v in konfig.VERSIONEN:
            self.assertEqual(v["werte"]["module_aus"], ["gleittage", "sicherung"])           # Reihenfolge wie in MODULE
        self.assertEqual([v["werte"]["wochenstunden"] for v in konfig.VERSIONEN], [40, 30])  # sonst nichts verändert
        self.assertEqual(konfig.uebersicht()["module"], konfig.MODULE)
        for m in ("export", "sicherung", "gleittage", "familientage", "stempel", "github"):
            self.assertIn(m, konfig.MODULE)
        with self.assertRaises(konfig.KonfigFehler):
            konfig.aendern({"module_aus": ["gibt_es_nicht"]}, "ueberall")
        self.assertEqual(konfig.pruefen({"module_aus": ["gibt_es_nicht", "krank"]}, gespeichert=True)["module_aus"], ["krank"])   # Modul einer neueren Version

    def test_modul_sync_aus_dann_kein_sync(self):
        """Wunsch vom 17.11.2026: Ist „Synchronisierung“ abgeschaltet, geht noch eine letzte Synchronisierung hinaus (Abmeldung), danach keiner mehr. Die Wahl gilt je Gerät."""
        from daten import sync, sicherung
        from datetime import datetime
        with tempfile.TemporaryDirectory() as ordner:
            sicherung.geraet_aendern(ordner, schluessel="00" * 32)
            self.assertFalse(sync.aus(ordner))
            sync.modul_setzen(ordner, True)
            self.assertFalse(sync.aus(ordner))                                              # der letzte Sync steht noch aus
            self.assertTrue(sync.letzter_offen(ordner))
            sync.abmelden(ordner)                                                           # er ist durch
            self.assertTrue(sync.aus(ordner))
            self.assertFalse(sync.letzter_offen(ordner))
            with self.assertRaises(sync.SyncFehler):
                sync.synchronisieren(None, ordner, object())                                     # bricht ab, bevor irgendetwas gelesen oder geschrieben wird
            self.assertEqual(sync.automatik_schritt(None, ordner, object(), datetime(2030, 1, 1), (0, None)), ((0, None), None))
            sync.modul_setzen(ordner, False)                                                # wieder an: Beim nächsten Abschalten geht wieder ein letzter hinaus
            self.assertFalse(sync.aus(ordner))
            self.assertFalse(sicherung.geraet_lesen(ordner)["abgleich_abgemeldet"])
        with tempfile.TemporaryDirectory() as ordner:                                           # nie eingerichtet: nichts zu melden, sofort aus
            sync.modul_setzen(ordner, True)
            self.assertTrue(sync.aus(ordner))
        text = apptext.alle()
        self.assertIn("if sync.aus(ordner):", text)                                         # Sync-Adressen
        self.assertIn("if self.daten_ordner and sync.aus(self.daten_ordner):", text)        # Ablage für andere Geräte
        self.assertIn("sync.abmelden_nach(daten, ziel)", text)                                 # Automatik meldet nach dem letzten Sync ab
        self.assertIn('werte = {**werte, "module_aus": [x for x in werte["module_aus"] if x != "abgleich"]}', text)   # steht nie in den abgeglichenen Regeln

    def test_unbekannte_einstellung_einer_neueren_version_verwirft_die_regeln_nicht(self):
        """17.11.2026: Kommen über die Synchronisierung Regeln mit einer Einstellung, die erst eine neuere Version kennt, bleiben die übrigen Regeln gültig."""
        import json
        from daten import konfig
        from kern import regeln
        from datetime import date
        class Ablage(dict):                                                          # statt der Datenbank: nur der Eintrag „konfig“
            """Ersatz für die Datenbank, der nur die Metadaten (Eintrag „konfig“) im Speicher hält."""
            def meta_setzen(self, k, v):
                """Speichert einen Metadaten-Wert."""
                self[k] = v
            def meta_lesen(self, k, standard=None):
                """Liefert einen Metadaten-Wert oder den Standard."""
                return self.get(k, standard)
        ablage = Ablage()
        konfig.setzen({"wochenstunden": 30, "arbeitstage": "Mo,Di,Mi"})
        konfig.speichern(ablage)
        gespeichert = json.loads(ablage["konfig"])
        gespeichert["versionen"][0]["werte"]["kuenftige_einstellung"] = "x"
        ablage.meta_setzen("konfig", json.dumps(gespeichert))
        konfig.zuruecksetzen()
        konfig.laden(ablage)
        self.assertEqual(regeln.tagessoll_min(date(2030, 6, 3), []), 600)
        with self.assertRaises(konfig.KonfigFehler):                                 # eine Eingabe in der App bleibt streng
            konfig.pruefen({"kuenftige_einstellung": "x"})

    def test_gueltig_ab_nur_zukuenftig(self):
        from daten import konfig
        from kern import feiertage, regeln
        from datetime import date, timedelta
        morgen = date.today() + timedelta(days=1)
        konfig.aendern({"bundesland": "BE", "wochenstunden": 30}, "ab_datum", morgen.isoformat())
        gestern = date.today() - timedelta(days=1)
        self.assertEqual(konfig.fuer(gestern)["bundesland"], "BY")                   # Vergangenheit unverändert
        self.assertEqual(konfig.fuer(morgen)["wochenstunden"], 30)
        self.assertEqual(konfig.CFG["wochenstunden"], 40.0)                          # heute gilt noch die alte Regel
        jahr = morgen.year + 1
        self.assertIn(date(jahr, 3, 8), feiertage.feiertage(jahr))                   # künftig: Berlin
        self.assertNotIn(date(jahr, 11, 1), feiertage.feiertage(jahr))
        konfig.aendern({"ho_grenze": 70}, "ab_heute")
        self.assertEqual(konfig.CFG["ho_grenze"], 70)
        self.assertEqual(konfig.fuer(gestern)["ho_grenze"], 80)
        konfig.aendern({"ho_grenze": 60}, "rueckwirkend")                            # ersetzt alle Versionen
        self.assertEqual(len(konfig.VERSIONEN), 1)
        self.assertEqual(konfig.fuer(date(2020, 1, 1))["ho_grenze"], 60)
        konfig.aendern({"ho_grenze": 50}, "ab_datum", "2031-01-01")
        konfig.loeschen("2031-01-01")
        self.assertEqual(len(konfig.VERSIONEN), 1)
        with self.assertRaises(konfig.KonfigFehler):
            konfig.loeschen(konfig.BEGINN)

    def test_pruefung_und_api(self):
        from daten import konfig
        for schlecht in ({"bundesland": "XX"}, {"ho_grenze": 0}, {"ho_grenze": 101}, {"fasching_std": 13}, {"gleittage_max": -1}, {"nix": 1}, {"silvester_frei": "ja"},
                         {"arbeitstage": "Sa"}, {"arbeitstage": ""}, {"wochenstunden": 0}):
            with self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen(schlecht)
        with self.assertRaises(konfig.KonfigFehler):
            konfig.aendern({}, "morgen")
        self.assertEqual(konfig.pruefen({"fasching_std": "3,5"})["fasching_std"], 3.5)
        self.assertEqual(konfig.pruefen({"arbeitstage": "Fr,Mo"})["arbeitstage"], "Mo,Fr")
        with self.assertRaisesRegex(konfig.KonfigFehler, konfig.ARBEITSTAGE_DOPPELT):      # eine Meldung für Einstellungen und Abschnitte
            konfig.pruefen({"arbeitstage": "Mo,Di,Mo"})

    def test_arbeitstage_lesen(self):
        """Gemeinsame Prüfung der Arbeitstage (Einstellungen, Abschnitte, Synchronisierung): Reihenfolge bleibt, Leeres fällt weg, doppelt nur auf Wunsch still entfernt."""
        from daten import konfig
        self.assertEqual(konfig.arbeitstage_lesen(" Fr, Mo ,,"), ["Fr", "Mo"])
        self.assertEqual(konfig.arbeitstage_lesen(""), [])
        self.assertEqual(konfig.arbeitstage_lesen("Sa,Xy"), ["Sa", "Xy"])            # bekannte Kürzel prüft jede Stelle selbst (eigene Meldung)
        with self.assertRaisesRegex(konfig.KonfigFehler, konfig.ARBEITSTAGE_DOPPELT):
            konfig.arbeitstage_lesen("Mo, Mo")
        self.assertEqual(konfig.arbeitstage_lesen("Di,Mo,Di", doppelte_entfernen=True), ["Di", "Mo"])

    def test_grenzen_der_regeln_stehen_an_einer_stelle(self):
        from daten import konfig
        self.assertEqual(konfig.GRENZEN, {"urlaub_tage": (0, 60), "gleittage_max": (0, 60), "familientage_max": (0, 30), "ho_grenze": (1, 100),
                                          "zutun_sicherung_tage": (0, 365), "zutun_saldo_grenze": (0, 999), "kind_krank_max": (0, 70), "zutun_saldo_minus": (0, 999),
                                          "zusatzurlaub_tage": (0, 30),
                                          "kappung_grenze_min": (0, 59_999), "kappung_ab_jahr": (1970, 2200), "tagesgrenze_min": (1, 1440),
                                          "gehen_hinweis_min": (1, 1440)})   # Werte unverändert; gehen_hinweis_min seit 21.12.2026 (Gehen vergessen);  tagesgrenze_min seit 25.11.2026 (Kappzeit); zutun_* seit 18.11.2026 (Karte „Zu tun“), kind_krank_max seit Phase 2 (R5), zutun_saldo_minus seit Phase 2 (funktionen.md 11), kappung_* seit 23.11.2026 (Kappung der Gleitzeit), zusatzurlaub_tage seit 23.11.2026 (Zusatzurlaub), zutun_saldo_grenze ab 0 seit 23.11.2026 (0 = kein Hinweis)
        self.assertEqual(konfig.FASCHING_MAX_STD, 12)
        for feld, (von, bis) in konfig.GRENZEN.items():
            self.assertEqual((konfig.pruefen({feld: von})[feld], konfig.pruefen({feld: bis})[feld]), (von, bis))
            self.assertTrue(von <= konfig.STANDARD[feld] <= bis)
            for falsch in (von - 1, bis + 1):
                with self.assertRaises(konfig.KonfigFehler) as f:
                    konfig.pruefen({feld: falsch})
                self.assertEqual(str(f.exception), f"{konfig.EINSTELLUNG_NAMEN[feld]}: zwischen {konfig.GRENZEN_TEXT.get(feld, f'{von} und {bis}')}")
        self.assertEqual(konfig.pruefen({"fasching_std": konfig.FASCHING_MAX_STD})["fasching_std"], 12.0)
        for falsch in (konfig.FASCHING_MAX_STD + 0.5, -1):
            with self.assertRaises(konfig.KonfigFehler) as f:
                konfig.pruefen({"fasching_std": falsch})
            self.assertEqual(str(f.exception), "Faschingsdienstag: zwischen 0 und 12 Stunden")
        self.assertIsNone(konfig.pruefen({"fasching_std": ""})["fasching_std"])


class Planung(Server):
    """Urlaubsplanung: Vorschau, Eintragen, Zeiträume, Kalender-Auswahl, Löschen (Jahr 2038, Mo 2038-03-01 bis So)."""

    def test_planung_ablauf(self):
        import datetime as _dt
        import functools
        import unittest.mock
        mo = _dt.date(2038, 3, 1)
        while mo.weekday():
            mo += _dt.timedelta(days=1)
        fr, naechster_mo, naechster_di = mo + _dt.timedelta(days=4), mo + _dt.timedelta(days=7), mo + _dt.timedelta(days=8)
        v = self.js("POST", "/api/planung/vorschau", {"art": "urlaub", "von": mo.isoformat(), "bis": naechster_di.isoformat()})[1]
        self.assertEqual(len(v["neu"]), 7)                       # Mo-Fr plus Mo, Di; Wochenende übersprungen
        self.assertEqual(v["jahre"][0]["vor"] - v["jahre"][0]["nach"], 7)
        self.assertEqual(self.js("POST", "/api/planung", {"art": "urlaub", "von": mo.isoformat(), "bis": naechster_di.isoformat()})[1]["eingetragen"], 7)
        z = [x for x in self.js("GET", "/api/planung")[1]["zeitraeume"] if x["von"] == mo.isoformat()]
        self.assertEqual((z[0]["bis"], z[0]["tage"]), (naechster_di.isoformat(), 7))     # über das Wochenende ein Zeitraum
        self.assertEqual(self.js("GET", f"/api/urlaub/2038")[1]["genommen"], 7)          # vom Urlaub abgezogen
        # Gleittag auf belegten Tag wird übersprungen, erneutes Eintragen derselben Art zählt nicht doppelt
        v2 = self.js("POST", "/api/planung/vorschau", {"art": "gleittag", "von": mo.isoformat(), "bis": mo.isoformat()})[1]
        self.assertEqual((len(v2["neu"]), len(v2["uebersprungen"])), (0, 1))
        v3 = self.js("POST", "/api/planung/vorschau", {"art": "urlaub", "von": mo.isoformat(), "bis": mo.isoformat()})[1]
        self.assertEqual((len(v3["neu"]), v3["schon"]), (0, 1))
        # Kalender nur für die gewählten Zeiträume
        # DTSTAMP mit fester Zeit: sonst unterscheiden sich zwei Abrufe derselben Datei (b unten) über einen Sekundensprung
        fest = functools.partial(server.exportformat.kalender_ics, jetzt=_dt.datetime(2038, 3, 1, 12, tzinfo=_dt.timezone.utc))
        self.enterContext(unittest.mock.patch.object(server.exportformat, "kalender_ics", fest))
        s, h, b = self.call("GET", f"/api/planung/{mo.isoformat()}_{fr.isoformat()}.ics")
        t = b.decode()
        self.assertEqual((s, t.count("BEGIN:VEVENT")), (200, 1))
        self.assertIn("DTSTART;VALUE=DATE:" + mo.strftime("%Y%m%d"), t)
        self.assertIn("DTSTAMP:20380301T120000Z", t)
        self.assertTrue(h["Content-Disposition"].startswith("attachment;"))
        # „In Kalender übernehmen“: dieselbe Datei zum Anzeigen, damit iPhone und Android sie direkt dem Kalender anbieten statt sie zu speichern
        for pfad in (f"/api/planung/{mo.isoformat()}_{fr.isoformat()}.ics?ansehen=1", "/api/kalender.ics?ansehen=1", "/api/kalender/2038.ics?ansehen=1"):
            s2, h2, b2 = self.call("GET", pfad)
            self.assertEqual((s2, h2["Content-Type"]), (200, "text/calendar; charset=utf-8"), pfad)
            self.assertTrue(h2["Content-Disposition"].startswith("inline;"), pfad)
        self.assertEqual(self.call("GET", f"/api/planung/{mo.isoformat()}_{fr.isoformat()}.ics?ansehen=1")[2], b)
        # Löschen
        self.assertEqual(self.js("DELETE", f"/api/planung/{mo.isoformat()}_{naechster_di.isoformat()}_urlaub")[1]["geloescht"], 7)
        self.assertEqual(self.js("GET", "/api/urlaub/2038")[1]["genommen"], 0)

    def tag(self, iso):
        """Der Tag aus der Datenbank als (Art, HO-Minuten, Notiz); ohne Eintrag None."""
        d = date.fromisoformat(iso)
        return next(((t.art, t.ho, t.notiz) for t in self.db.tage(d.year) if t.datum == d), None)

    def test_planung_behaelt_notiz(self):
        """Mo 05.03. bis Mi 07.03.2040: eine Notiz und eine Notiz mit Vermerk bleiben beim Planen und Löschen erhalten,
        der Tag mit Zeit und Notiz wird übersprungen und bleibt unverändert."""
        self.db.tag_setzen(date(2040, 3, 5), 0, 0, "", "Arzttermin 9 Uhr")
        self.db.tag_setzen(date(2040, 3, 6), 0, 0, "", "Dienstreise: Messe Köln (Zeiten prüfen)")
        self.db.tag_setzen(date(2040, 3, 7), 240, 0, "", "Projekt")
        r = self.js("POST", "/api/planung", {"art": "urlaub", "von": "2040-03-05", "bis": "2040-03-07"})[1]
        self.assertEqual((r["eingetragen"], [u["datum"] for u in r["uebersprungen"]]), (2, ["2040-03-07"]))
        self.assertEqual(self.tag("2040-03-05"), ("urlaub", 0, "Arzttermin 9 Uhr"))
        self.assertEqual(self.tag("2040-03-06"), ("urlaub", 0, "Dienstreise: Messe Köln (Zeiten prüfen)"))
        self.assertEqual(self.tag("2040-03-07"), ("", 240, "Projekt"))
        self.assertEqual(self.js("DELETE", "/api/planung/2040-03-05_2040-03-07_urlaub")[1]["geloescht"], 2)
        self.assertEqual(self.tag("2040-03-05"), ("", 0, "Arzttermin 9 Uhr"))

    def test_planung_behaelt_notiz_ueber_den_jahreswechsel(self):
        """Fr 28.12.2040 bis Do 03.01.2041 (Silvester und Neujahr frei): Notizen in beiden Jahren bleiben, ein Tag ohne Notiz bekommt keine."""
        self.db.tag_setzen(date(2040, 12, 28), 0, 0, "", "Brückentag")
        self.db.tag_setzen(date(2041, 1, 2), 0, 0, "", "Schule zu")
        self.js("POST", "/api/planung", {"art": "urlaub", "von": "2040-12-28", "bis": "2041-01-03"})
        self.assertEqual([self.tag(d) for d in ("2040-12-28", "2040-12-31", "2041-01-02", "2041-01-03")],
                         [("urlaub", 0, "Brückentag"), None, ("urlaub", 0, "Schule zu"), ("urlaub", 0, "")])

    def test_planung_zuruecknehmen_behaelt_notiz(self):
        """Scheitert das Eintragen am zweiten Tag, wird der erste zurückgenommen und behält seine Notiz (Mo 12.03.2040)."""
        import unittest.mock
        from routen import routen_zeiten
        self.db.tag_setzen(date(2040, 3, 12), 0, 0, "", "Handwerker")
        echt, aufrufe = routen_zeiten.tag_speichern, []

        def zweiter_scheitert(db, p, buendel=None):
            """Speichert den ersten Tag, beim zweiten ein Fehler."""
            aufrufe.append(p["datum"])
            if len(aufrufe) > 1:
                raise routen_zeiten.Fehler("Test")
            return echt(db, p, buendel)
        with unittest.mock.patch.object(routen_zeiten, "tag_speichern", zweiter_scheitert):
            self.assertEqual(self.js("POST", "/api/planung", {"art": "urlaub", "von": "2040-03-12", "bis": "2040-03-13"})[0], 400)
        self.assertEqual(self.tag("2040-03-12"), ("", 0, "Handwerker"))

    def test_planung_fehler_und_grenzen(self):
        self.assertEqual(self.js("POST", "/api/planung/vorschau", {"art": "urlaub", "von": "2020-01-06", "bis": "2020-01-07"})[0], 400)    # Vergangenheit
        self.assertEqual(self.js("POST", "/api/planung/vorschau", {"art": "x", "von": "2038-06-01", "bis": "2038-06-02"})[0], 400)
        self.assertEqual(self.js("POST", "/api/planung/vorschau", {"art": "urlaub", "von": "2038-06-09", "bis": "2038-06-02"})[0], 400)
        # mehr Gleittage als erlaubt: gesperrt, nichts wird geschrieben
        s, v = self.js("POST", "/api/planung/vorschau", {"art": "gleittag", "von": "2039-01-03", "bis": "2039-12-30"})
        self.assertTrue(v["gesperrt"])
        self.assertEqual(self.js("POST", "/api/planung", {"art": "gleittag", "von": "2039-01-03", "bis": "2039-12-30"})[0], 400)
        self.assertEqual([x for x in self.js("GET", "/api/planung")[1]["zeitraeume"] if x["art"] == "gleittag" and x["von"].startswith("2039")], [])


class PlanungJahreswechsel(unittest.TestCase):
    """Die Vorschau der Urlaubsplanung zeigt je Jahr den Stand nach dem ganzen Plan, auch über den Jahreswechsel.
    Zeitraum Mo 28.12.2026 bis Fr 08.01.2027 (Regeln ab Werk, Bayern): geplant werden 28., 29., 30.12. (3 Tage) und 04., 05., 07., 08.01. (4 Tage);
    frei sind Silvester, Neujahr, Heilige Drei Könige und die Wochenenden."""
    HEUTE, VON, BIS = date(2026, 11, 19), date(2026, 12, 28), date(2027, 1, 8)
    TAGE = ["2026-12-28", "2026-12-29", "2026-12-30", "2027-01-04", "2027-01-05", "2027-01-07", "2027-01-08"]

    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def staende(self, art="urlaub", von=VON, bis=BIS):
        """Die Vorschau je Jahr als (Jahr, neue Tage, Stand vorher, Stand nachher)."""
        v = planung.vorschau(self.db, art, von, bis, self.HEUTE)
        return [(x["jahr"], x["neu"], x["vor"], x["nach"]) for x in v["jahre"]]

    def test_automatischer_uebertrag_folgt_dem_rest_des_vorjahres(self):
        """2026: 30 - 23 = 7, mit dem Plan 7 - 3 = 4. 2027 vorher 30 + 7 = 37; mit dem Plan ist der Übertrag 4, also 30 + 4 - 4 = 30 (nicht 37 - 4 = 33)."""
        urlaub_nehmen(self.db, 2026, 23)
        v = planung.vorschau(self.db, "urlaub", self.VON, self.BIS, self.HEUTE)
        self.assertEqual(v["neu"], self.TAGE)                                    # Feiertage, Silvester und Wochenenden zählen nicht
        self.assertEqual(self.staende(), [(2026, 3, 7.0, 4.0), (2027, 4, 37.0, 30.0)])
        self.assertEqual([x["warnung"] for x in v["jahre"]], ["", ""])

    def test_uebertrag_von_hand_aendert_sich_nicht(self):
        """Übertrag 2027 von Hand 10: 30 + 10 = 40, mit dem Plan 40 - 4 = 36; die 3 Tage im alten Jahr ändern daran nichts."""
        urlaub_nehmen(self.db, 2026, 23)
        self.db.uebertrag_setzen(2027, 10)
        self.assertEqual(self.staende(), [(2026, 3, 7.0, 4.0), (2027, 4, 40.0, 36.0)])

    def test_uebertrag_sinkt_nie_unter_null(self):
        """2026: 30 - 28 = 2, mit dem Plan 2 - 3 = -1 (Hinweis, nicht gesperrt). 2027 vorher 30 + 2 = 32; der Übertrag wird 0, also 30 + 0 - 4 = 26."""
        urlaub_nehmen(self.db, 2026, 28)
        v = planung.vorschau(self.db, "urlaub", self.VON, self.BIS, self.HEUTE)
        self.assertEqual(self.staende(), [(2026, 3, 2.0, -1.0), (2027, 4, 32.0, 26.0)])
        self.assertEqual(([x["warnung"] for x in v["jahre"]], v["gesperrt"]), (["Erholungsurlaub: 1 Tag zu viel geplant", ""], False))

    def test_kein_tag_im_alten_jahr(self):
        """Ab Silvester: im alten Jahr ist kein Werktag mehr, der Übertrag bleibt 7: 37 - 4 = 33."""
        urlaub_nehmen(self.db, 2026, 23)
        self.assertEqual(self.staende(von=date(2026, 12, 31)), [(2027, 4, 37.0, 33.0)])

    def test_alles_im_alten_jahr(self):
        """Bis 30.12.: nur das alte Jahr steht in der Vorschau, 7 - 3 = 4."""
        urlaub_nehmen(self.db, 2026, 23)
        self.assertEqual(self.staende(bis=date(2026, 12, 30)), [(2026, 3, 7.0, 4.0)])

    def test_zwei_jahreswechsel(self):
        """Bis Mo 03.01.2028, Anspruch 2027: 300 Tage. 2027 hat in Bayern 251 Werktage: vorher 300 + 7 = 307, mit dem Plan 300 + 4 - 251 = 53.
        2028 vorher 30 + 300 = 330 (seit 23.11.2026: der Übertrag 7 aus 2026 bleibt bis 31.03.2027 ungenutzt und verfällt voraussichtlich),
        mit dem Plan 30 + 53 - 1 = 82 (die 4 geplanten Januartage verbrauchen den Übertrag 4 vor der Frist): die 3 Tage aus 2026 wirken über zwei Jahreswechsel."""
        urlaub_nehmen(self.db, 2026, 23)
        self.db.jahr_setzen(2027, 300, [])
        self.assertEqual(self.staende(bis=date(2028, 1, 3)), [(2026, 3, 7.0, 4.0), (2027, 251, 307.0, 53.0), (2028, 1, 330.0, 82.0)])

    def test_schaltjahr(self):
        """Mo 28.02. bis Mi 01.03.2028 sind 3 Tage mit dem 29.02.: vorher 30 + 30 = 60 (Rest 2027 = 30 + 7 − 7 verfallen am 31.03.2027), danach 57."""
        urlaub_nehmen(self.db, 2026, 23)
        v = planung.vorschau(self.db, "urlaub", date(2028, 2, 28), date(2028, 3, 1), self.HEUTE)
        self.assertEqual(v["neu"], ["2028-02-28", "2028-02-29", "2028-03-01"])
        self.assertEqual([(x["vor"], x["nach"]) for x in v["jahre"]], [(60.0, 57.0)])

    def test_leere_datenbank(self):
        """Ohne Einträge gibt es keinen Übertrag (er zählt erst ab dem ersten Jahr mit Einträgen): 2027 vorher 30.
        Mit dem Plan ist 2026 das erste Jahr: Rest 27 geht ins Jahr 2027, 30 + 27 - 4 = 53."""
        self.assertEqual(self.staende(), [(2026, 3, 30.0, 27.0), (2027, 4, 30.0, 53.0)])

    def test_gleittage_zaehlen_je_jahr(self):
        """Gleittage haben je Jahr ihre eigene Grenze (20) und keinen Übertrag: 20 - 3 = 17 und 20 - 4 = 16."""
        self.assertEqual(self.staende("gleittag"), [(2026, 3, 20, 17), (2027, 4, 20, 16)])

    def test_angespart_ein_konto_fuer_beide_jahre(self):
        """Konto 2025 mit 10 Tagen: Beide Jahre buchen vom selben Konto, nach dem Plan sind in jedem Jahr 10 - 7 = 3 frei."""
        self.db.konto_setzen(2025, 10)
        self.assertEqual(self.staende("angespart"), [(2026, 3, 10.0, 3.0), (2027, 4, 10.0, 3.0)])

    def test_angespart_reicht_nicht_ueber_den_jahreswechsel(self):
        """Konto 2025 mit 5 Tagen: 3 Tage im alten Jahr, dann sind für die 4 Tage im neuen nur noch 2 frei: gesperrt, 2 Tage fehlen."""
        self.db.konto_setzen(2025, 5)
        v = planung.vorschau(self.db, "angespart", self.VON, self.BIS, self.HEUTE)
        self.assertEqual(self.staende("angespart"), [(2026, 3, 5.0, 0.0), (2027, 4, 5.0, -2)])
        self.assertEqual([x["warnung"] for x in v["jahre"]], ["", "Angesparter Urlaub: 4 Tage geplant, nur 2 frei"])
        self.assertEqual(([x["gesperrt"] for x in v["jahre"]], v["gesperrt"]), ([False, True], True))

    def test_angespart_aeltestes_konto_zuerst_und_verfall(self):
        """Konto 2023 (2 Tage, nutzbar bis 31.12.2026) und Konto 2025 (10 Tage): 2026 vorher 12, 2027 vorher 10 (2023 verfallen).
        Der Plan nimmt 2 Tage vom Konto 2023 und 5 vom Konto 2025: danach sind in beiden Jahren 5 frei."""
        self.db.konto_setzen(2023, 2)
        self.db.konto_setzen(2025, 10)
        self.assertEqual(self.staende("angespart"), [(2026, 3, 12.0, 5.0), (2027, 4, 10.0, 5.0)])

    def test_angespart_eintrag_vor_ab_zaehlt_nicht(self):
        """R6: Erfassung gültig ab 01.12.2026, ein angesparter Tag am 02.11.2026 liegt davor und kostet das Konto nichts. Konto 2025 mit 7 Tagen
        reicht genau für die 7 Plan-Tage: in beiden Jahren vorher 7, nach dem ganzen Plan 0, nicht gesperrt. Vorschau und Stand zählen gleich."""
        self.db.konto_setzen(2025, 7)
        self.db.tag_setzen(date(2026, 11, 2), 0, 0, "angespart", "", 2025)
        self.db.startwerte_setzen({"ab": "2026-12-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0})
        v = planung.vorschau(self.db, "angespart", self.VON, self.BIS, self.HEUTE)
        self.assertEqual(self.staende("angespart"), [(2026, 3, 7.0, 0.0), (2027, 4, 7.0, 0.0)])
        self.assertFalse(v["gesperrt"])

    def test_angespart_nur_ganze_tage(self):
        """Zwei Konten mit je 1,5 Tagen sind zusammen 3 Tage, buchen lassen sich aber nur 2 ganze: 3 Tage geplant, 1 fehlt."""
        self.db.konto_setzen(2025, 1.5)
        self.db.konto_setzen(2026, 1.5)
        v = planung.vorschau(self.db, "angespart", date(2027, 1, 4), date(2027, 1, 7), self.HEUTE)
        self.assertEqual([(x["neu"], x["vor"], x["nach"], x["warnung"]) for x in v["jahre"]],
                         [(3, 3.0, -1, "Angesparter Urlaub: 3 Tage geplant, nur 2 frei")])
        self.assertTrue(v["gesperrt"])

    def test_vorschau_schreibt_nichts(self):
        """Die Vorschau rechnet den Stand mit Plan nur im Speicher: Datenstand, Tage und der gemerkte Übertrag der Datenbank bleiben, wie sie sind."""
        urlaub_nehmen(self.db, 2026, 23)
        self.db.konto_setzen(2025, 10)
        vorher = (self.db.gen, self.db.tage_alle(), bericht.angespart_genommen(self.db))
        for art in ("urlaub", "angespart", "gleittag"):
            planung.vorschau(self.db, art, self.VON, self.BIS, self.HEUTE)
        self.assertEqual((self.db.gen, self.db.tage_alle(), bericht.angespart_genommen(self.db)), vorher)
        self.assertEqual([bericht.urlaub_stand(self.db, j)["rest"] for j in (2026, 2027)], [7.0, 37.0])


class PlanungWieEingetragen(unittest.TestCase):
    """Vorschau und Seite Urlaub nach dem Eintragen zeigen denselben Stand (über die Schnittstelle, je Fall eine eigene Datenbank).
    Zeitraum Mo 28.12.2037 bis Fr 08.01.2038: dieselben Wochentage wie 2026/2027, also 3 Tage im alten und 4 im neuen Jahr."""
    call, js = Server.call, Server.js
    PLAN = {"von": "2037-12-28", "bis": "2038-01-08"}

    def setUp(self):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)

    def seite(self, art, jahre):
        """Der Stand der Art auf der Seite Urlaub je Jahr."""
        staende = [self.js("GET", f"/api/urlaub/{j}")[1] for j in jahre]
        if art == "angespart":
            return [sum(k["rest"] for k in st["konten"] if k["nutzbar"]) for st in staende]
        return [st["rest" if art == "urlaub" else "gleittage_rest"] for st in staende]

    def pruefe(self, art, erwartet):
        """Vorschau wie erwartet (Jahr, vorher, nachher); vorher und nach dem Eintragen stehen dieselben Werte auf der Seite Urlaub."""
        v = self.js("POST", "/api/planung/vorschau", {"art": art, **self.PLAN})[1]
        jahre = [x["jahr"] for x in v["jahre"]]
        self.assertEqual([(x["jahr"], x["vor"], x["nach"]) for x in v["jahre"]], erwartet)
        self.assertEqual(self.seite(art, jahre), [x["vor"] for x in v["jahre"]])
        self.assertEqual(self.js("POST", "/api/planung", {"art": art, **self.PLAN})[1]["eingetragen"], 7)
        self.assertEqual(self.seite(art, jahre), [x["nach"] for x in v["jahre"]])

    def test_urlaub_uebertrag_automatisch(self):
        urlaub_nehmen(self.db, 2037, 23)
        self.pruefe("urlaub", [(2037, 7.0, 4.0), (2038, 37.0, 30.0)])

    def test_urlaub_uebertrag_von_hand(self):
        urlaub_nehmen(self.db, 2037, 23)
        self.db.uebertrag_setzen(2038, 10)
        self.pruefe("urlaub", [(2037, 7.0, 4.0), (2038, 40.0, 36.0)])

    def test_urlaub_in_teilzeit_und_elternzeit(self):
        """Urlaub zählt an Werktagen, unabhängig von den Arbeitstagen eines Abschnitts: dieselben 3 und 4 Tage. Seit 29.11.2026 Elternteilzeit
        statt Elternzeit mit 0 Std.: dort lehnt das Speichern Urlaub ab und Planen lässt die Tage aus (test_ezurlaub_debug)."""
        urlaub_nehmen(self.db, 2037, 23)
        self.db.abschnitt_speichern(Abschnitt(date(2037, 12, 1), date(2037, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi"))
        self.db.abschnitt_speichern(Abschnitt(date(2038, 1, 1), date(2038, 6, 30), 15.0, "elternteilzeit", "Mo,Di"))
        self.pruefe("urlaub", [(2037, 7.0, 4.0), (2038, 37.0, 30.0)])

    def test_urlaub_ohne_fruehere_eintraege(self):
        self.pruefe("urlaub", [(2037, 30.0, 27.0), (2038, 30.0, 53.0)])

    def test_gleittage(self):
        self.pruefe("gleittag", [(2037, 20, 17), (2038, 20, 16)])

    def test_angespart(self):
        self.db.konto_setzen(2036, 10)
        self.pruefe("angespart", [(2037, 10.0, 3.0), (2038, 10.0, 3.0)])

    def test_gesperrter_plan_schreibt_nichts(self):
        """Angesparter Urlaub reicht nur für 5 der 7 Tage: Die Planung lehnt vorab ab, statt 5 Tage einzutragen und wieder zu löschen."""
        self.db.konto_setzen(2036, 5)
        stand = self.db.gen
        s, antwort = self.js("POST", "/api/planung", {"art": "angespart", **self.PLAN})
        self.assertEqual((s, antwort["fehler"]), (400, "Angesparter Urlaub: 4 Tage geplant, nur 2 frei"))
        self.assertEqual((self.db.gen, self.db.tage_alle()), (stand, []))


class FreizeitDemo(Server):
    """Freizeitkonto (Wochenend-/Feiertagsarbeit, Freizeitausgleich) und Demo-Modus."""

    def test_wochenende_geht_aufs_freizeitkonto(self):
        import datetime as _dt
        sa = _dt.date(2020, 3, 7)                                                  # ein Samstag in der Vergangenheit (das Konto zählt bis heute)
        di = sa + _dt.timedelta(days=3)
        self.js("PUT", "/api/tag", {"datum": "2020-03-02", "ho": "08:00"})            # frühester Eintrag, ab hier rechnet das Konto
        g0 = self.js("GET", "/api/gleitzeit")[1]
        self.js("PUT", "/api/tag", {"datum": sa.isoformat(), "ho": "03:00", "art": ""})
        g1 = self.js("GET", "/api/gleitzeit")[1]
        self.assertEqual(g1["konto_min"], g0["konto_min"])                         # Gleitzeit unverändert
        self.assertEqual(g1["freizeit_min"] - g0["freizeit_min"], 180)             # Freizeitkonto +03:00
        s, _ = self.js("PUT", "/api/tag", {"datum": (sa + _dt.timedelta(days=1)).isoformat(), "art": "freizeit"})
        self.assertEqual(s, 400)                                                   # Ausgleich am Sonntag nicht möglich
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": di.isoformat(), "art": "freizeit"})[0], 200)
        g2 = self.js("GET", "/api/gleitzeit")[1]
        self.assertEqual(g2["freizeit_min"] - g0["freizeit_min"], 180 - 480)       # Tagessoll 08:00 abgebucht
        woche = self.js("GET", f"/api/woche/{sa.isocalendar()[0]}/{sa.isocalendar()[1]}")[1]
        z = [x for x in woche["tage"] if x["datum"] == sa.isoformat()][0]
        self.assertEqual((z["saldo"], z["freizeit_min"]), ("", 180))
        # Startstand setzen
        self.js("PUT", "/api/freizeit", {"stand": "10:00", "datum": sa.isoformat()})
        self.assertEqual(self.js("GET", "/api/gleitzeit")[1]["freizeit_min"], 600 - 480)
        self.assertEqual(self.js("PUT", "/api/freizeit", {"stand": "abc"})[0], 400)

    def test_demo_modus_getrennt(self):
        import json as _j, urllib.request as _u
        def mit_cookie(methode, pfad, daten=None):
            """Schickt eine Anfrage mit dem Demo-Cookie und liefert die gelesene JSON-Antwort."""
            req = _u.Request(f"http://127.0.0.1:{self.port}{pfad}", method=methode, data=_j.dumps(daten).encode() if daten is not None else None,
                             headers={"Content-Type": "application/json", "Cookie": "ho_demo=1"})
            with _u.urlopen(req) as r:
                return _j.loads(r.read())
        echt_vorher = self.js("GET", "/api/gleitzeit")[1]
        self.assertTrue(mit_cookie("POST", "/api/demo")["ok"])
        self.assertTrue(mit_cookie("GET", "/api/demo")["aktiv"])
        self.assertFalse(self.js("GET", "/api/demo")[1]["aktiv"])
        heute = date.today()
        vormonat = heute.replace(day=1) - timedelta(days=1)                       # Demo füllt nur Tage bis gestern: am Monatsersten ist der Monat noch leer
        tage = [t for d in (heute, vormonat) for t in mit_cookie("GET", f"/api/monat/{d.year}/{d.month}")["tage"]]
        self.assertTrue(any(t["ho"] or t["dst"] for t in tage))                   # Demo hat Beispieltage
        self.assertTrue(mit_cookie("GET", "/api/planung")["zeitraeume"])           # und geplante Tage
        mit_cookie("PUT", "/api/tag", {"datum": "2041-05-06", "art": "urlaub"})     # Schreiben landet in der Demo
        self.assertEqual(self.js("GET", "/api/urlaub/2041")[1]["genommen"], 0)
        self.assertEqual(self.js("GET", "/api/gleitzeit")[1], echt_vorher)
        with self.assertRaises(Exception):
            mit_cookie("PUT", "/api/konfig", {"werte": {"ho_grenze": 70}})           # Regeln in der Demo gesperrt


class DemoGleichzeitig(unittest.TestCase):
    """Fund der Design-Prüfung vom 19.11.2026: Die Seite schickt beim Laden rund neun Anfragen auf einmal. Bei einem frischen Dienst legten
    mehrere davon je eine Demo-Datenbank an und befüllten sie mehrfach (zwei Zufallsstände gemischt, dazu „duplicate column name“ und 503)."""
    THREADS, RUNDEN = 10, 2

    def _runde(self):
        """Ein frischer Dienst bekommt THREADS erste Demo-Anfragen im selben Augenblick."""
        import unittest.mock
        from daten import demo
        httpd, _ = server.erstellen(tempfile.mkdtemp(), 0)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        port, start, status = httpd.server_address[1], threading.Barrier(self.THREADS), []

        def laden():
            """Eine erste Anfrage mit Demo-Cookie; merkt sich den Status oder den Fehler."""
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/konfig", headers={"Cookie": "ho_demo=1"})
            start.wait()
            try:
                with urllib.request.urlopen(req) as r:
                    status.append(r.status)
            except urllib.error.HTTPError as e:
                status.append(e.code)
            except OSError as e:                                       # abgebrochene Verbindung: als Befund statt still fehlend
                status.append(repr(e))
        laeufe = [threading.Thread(target=laden) for _ in range(self.THREADS)]
        with (unittest.mock.patch.object(demo, "zuruecksetzen", wraps=demo.zuruecksetzen) as befuellt,
              unittest.mock.patch.object(server, "Db", wraps=Db) as angelegt):
            for t in laeufe:
                t.start()
            for t in laeufe:
                t.join()
        self.assertEqual(status, [200] * self.THREADS)
        self.assertEqual(angelegt.call_count, 1)                       # genau eine Demo-Datenbank
        self.assertEqual(befuellt.call_count, 1)                       # und genau einmal befüllt

    def test_erste_demo_anfragen_gleichzeitig(self):
        """Alle Antworten 200, genau eine Demo-Datenbank, genau einmal befüllt."""
        for runde in range(self.RUNDEN):
            with self.subTest(runde=runde):
                self._runde()


class PauseUndGrenze(unittest.TestCase):
    """Automatische Pause (über 6 h anteilig, höchstens 30 Min.) und Höchstarbeitszeit 10 h pro Tag."""

    def test_pause_auto(self):
        from kern import regeln
        self.assertEqual([regeln.pause_auto(m) for m in (300, 360, 385, 390, 480, 600)], [0, 0, 25, 30, 30, 30])

    def test_stempel_zieht_pause_ab(self):
        db = frisch()
        stempel.start(db, "ho", datetime(2030, 3, 5, 8, 0, 0))
        r = stempel.stop(db, datetime(2030, 3, 5, 14, 25, 0))                  # 06:25 -> 25 Min. Pause -> 06:00
        self.assertEqual((r["pause_min"], r["gebucht_min"]), (25, 360))
        stempel.start(db, "dst", datetime(2030, 3, 6, 7, 0, 0))
        r = stempel.stop(db, datetime(2030, 3, 6, 15, 0, 0))                   # 08:00 -> 30 Min. -> 07:30
        self.assertEqual((r["pause_min"], r["gebucht_min"]), (30, 450))
        stempel.start(db, "ho", datetime(2030, 3, 7, 7, 0, 0))
        r = stempel.stop(db, datetime(2030, 3, 7, 15, 0, 0), pause_min=0)      # Pause von Hand 0 schaltet die Pflichtpause aus (Entscheidung des Entwicklers 02.12.2026)
        self.assertEqual((r["pause_min"], r["gebucht_min"]), (0, 480))

    def test_pause_von_hand_hat_eine_obergrenze(self):
        from kern import regeln
        self.assertEqual(regeln.PAUSE_HAND_MAX_MIN, 600)                       # Wert unverändert
        db = frisch()
        konfig.setzen({"regelzeit_an": False})                                 # ganzer Tag ab 0 Uhr: ohne Regelarbeitszeit (sonst Kappzeit vor 06:00)
        self.addCleanup(konfig.zuruecksetzen)
        stempel.start(db, "ho", datetime(2030, 3, 8, 0, 0, 0))
        for falsch in (regeln.PAUSE_HAND_MAX_MIN + 1, -1):
            with self.assertRaises(stempel.StempelFehler) as f:
                stempel.stop(db, datetime(2030, 3, 8, 23, 0, 0), pause_min=falsch)
            self.assertEqual(str(f.exception), "Pause: 0 bis 600 Minuten")
        r = stempel.stop(db, datetime(2030, 3, 8, 23, 0, 0), pause_min=regeln.PAUSE_HAND_MAX_MIN, freigabe=True)
        self.assertEqual((r["pause_min"], r["gebucht_min"]), (600, 780))

    def test_stempel_hoechstens_10_stunden(self):
        """Seit 25.11.2026 verfällt Zeit über der Tagesgrenze ohne Freigabe als Kappzeit (vorher Fehler); mit Freigabe zählt sie."""
        db = frisch()
        stempel.start(db, "ho", datetime(2030, 4, 2, 6, 0, 0))
        r = stempel.stop(db, datetime(2030, 4, 2, 18, 0, 0))                   # 12:00 - 30 = 11:30, 1:30 über 10 h verfällt
        self.assertEqual(r["gebucht_min"], 600)
        self.assertEqual(stempel.kappzeit(db, db.tage(2030)[0])["ueber"], 90)
        stempel.start(db, "ho", datetime(2030, 4, 3, 6, 0, 0))
        r = stempel.stop(db, datetime(2030, 4, 3, 18, 0, 0), freigabe=True)
        self.assertEqual(r["gebucht_min"], 690)
        self.assertEqual(db.tage(2030)[1].freigabe, 1)

    def test_tag_ueber_10_stunden_nur_mit_freigabe(self):
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        port = httpd.server_address[1]

        def put(daten):
            """Speichert einen Tag per PUT /api/tag und liefert den HTTP-Status."""
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/tag", method="PUT", data=json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code
        try:
            self.assertEqual(put({"datum": "2030-05-06", "ho": "06:00", "dst": "04:30"}), 400)
            self.assertEqual(put({"datum": "2030-05-06", "ho": "06:00", "dst": "04:00"}), 200)       # genau 10:00 erlaubt
            self.assertEqual(put({"datum": "2030-05-07", "ho": "11:00", "freigabe": True}), 200)
            self.assertEqual(db.tage(2030)[-1].freigabe, 1)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_tag_hat_hoechstens_24_stunden(self):
        """Auch mit Freigabe passen in einen Tag nie mehr als 24 Stunden: Tag bearbeiten, Sammel-Import und Stempeluhr."""
        db = frisch()
        mit_freigabe = {"datum": "2030-05-08", "ho": "12:00", "dst": "12:01", "freigabe": True}
        with self.assertRaises(server.Fehler):
            server.tag_speichern(db, mit_freigabe)
        with self.assertRaises(server.Fehler):
            server.tage_import(db, {"tage": [{"datum": "2030-05-09", "ho": "08:00"}, {"datum": "2030-05-10", "ho": "23:59", "dst": "23:59"}]})
        self.assertEqual(db.tage(2030), [])                                    # der Sammel-Import schreibt bei einem Fehler nichts
        server.tag_speichern(db, {**mit_freigabe, "dst": "12:00"})             # genau 24:00 geht
        self.assertEqual((db.tage(2030)[0].ho, db.tage(2030)[0].dst), (720, 720))
        server.tag_speichern(db, {"datum": "2030-05-08", "ho": "23:00", "freigabe": True})
        konfig.setzen({"regelzeit_an": False})                                 # Nachtarbeit: ohne Regelarbeitszeit (sonst Kappzeit nach 20:00)
        self.addCleanup(konfig.zuruecksetzen)
        stempel.start(db, "dst", datetime(2030, 5, 8, 22, 0, 0))
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(db, datetime(2030, 5, 8, 23, 30, 0))                  # 23:00 + 01:30 = 24:30
        self.assertIsNotNone(db.stempel_lesen())                               # Uhr läuft weiter
        self.assertEqual(stempel.stop(db, datetime(2030, 5, 8, 23, 0, 0))["gebucht_min"], 60)


class Urheberhinweis(Server):
    """Prüft, dass die Exporte den Urheberhinweis tragen."""
    def test_exporte_tragen_den_vermerk(self):
        import io, zipfile
        from urheber import VERMERK
        self.js("PUT", "/api/tag", {"datum": "2037-06-02", "ho": "07:00"})
        from urheber import FUSS
        for url, teil, text in (("/api/monatsnachweis/2037/6.docx", "word/footer1.xml", FUSS), ("/api/monat/2037/6.xlsx", "xl/worksheets/sheet1.xml", VERMERK),
                                ("/api/steuer/2037.xlsx", "xl/worksheets/sheet1.xml", VERMERK)):
            s, h, b = self.call("GET", url)
            self.assertEqual(s, 200, url)
            inhalt = zipfile.ZipFile(io.BytesIO(b)).read(teil).decode("utf-8")
            self.assertIn(text, inhalt, (url, teil))
            self.assertNotIn("©", inhalt, url)                                    # © nur in Hilfe und Datenschutz (24.11.2026)


class Version(Server):
    """Prüft, dass der Server seine Version meldet."""
    def test_version(self):
        s, d = self.js("GET", "/api/version")
        self.assertEqual((s, d["version"]), (200, __import__("urheber").VERSION))


class RegelnMerker(unittest.TestCase):
    """Die Regeln je Tag und die freien Tage sind gemerkt; nach jeder Änderung der Regeln gilt sofort der neue Stand."""

    def test_aenderung_wirkt_sofort(self):
        from kern import feiertage
        from daten import konfig
        konfig.zuruecksetzen()
        tag = date(2031, 12, 24)
        vorher_frei, vorher = feiertage.ist_frei(tag), konfig.fuer(tag)["heiligabend_frei"]
        try:
            konfig.aendern({"heiligabend_frei": not vorher}, "rueckwirkend")
            self.assertEqual(konfig.fuer(tag)["heiligabend_frei"], not vorher)
            self.assertEqual(konfig.fuer(tag.isoformat())["heiligabend_frei"], not vorher)
            self.assertEqual(feiertage.ist_frei(tag), not vorher_frei)
            konfig.aendern({"heiligabend_frei": vorher}, "ab_datum", "2031-06-01")
            self.assertEqual(feiertage.ist_frei(tag), vorher_frei)
            self.assertEqual(feiertage.ist_frei(date(2030, 12, 24)), not vorher_frei)
        finally:
            konfig.zuruecksetzen()
        self.assertEqual(feiertage.ist_frei(tag), vorher_frei)
        self.assertIs(konfig.fuer(tag), konfig.fuer(tag))


class DemoPasstZumProfil(unittest.TestCase):
    """Meldung vom 18.11.2026: Ein Profil ohne Homeoffice zeigte in der Demo Homeoffice-Tage. Dauerregel seitdem:
    Jede Demo ist zufällig und folgt den geltenden Regeln (Profil). Geprüft über viele Zufallsläufe."""
    SAMEN = range(25)
    KEIN_HO = {"ho_modus": "kein", "module_aus": ["horest", "gleittage", "familientage", "angespart", "freizeit", "nachweis"]}   # wie das gemeldete Profil
    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        from daten import konfig
        konfig.zuruecksetzen()

    def _demo(self, werte=None, samen=1):
        """Liefert eine mit Demo-Tagen befüllte Datenbank und ihre Tage; Regeln und Samen sind wählbar."""
        from daten import demo, konfig
        if werte:
            konfig.aendern(werte, "rueckwirkend")
        db = frisch()
        demo.befuellen(db, date(2031, 6, 18), samen)
        return db, db.tage_alle()

    def _alle(self, werte=None):
        """Liefert die Demo-Tage für jeden Samen aus SAMEN, wahlweise nach geänderten Regeln."""
        from daten import konfig
        if werte:
            konfig.aendern(werte, "rueckwirkend")
        return [self._demo(None, s)[1] for s in self.SAMEN]

    def test_brueckentage_mit_geschenkten_tagen(self):
        """Brückentage auf Demo-Tagen (Entscheidung des Entwicklers 13.12.2026): jeder Vorschlag schenkt mindestens einen Tag mit passendem Text,
        und der beste Vorschlag des Jahres (rang 0) steht als bester seines Feiertags oben."""
        from kern import bericht
        for samen in range(3):
            db, _ = self._demo(None, samen)
            for j in (2031, 2032):
                with self.subTest(samen=samen, j=j):
                    r = bericht.brueckentage(db, j, date(2031, 6, 18))
                    self.assertTrue(r)
                    self.assertTrue(all(v["geschenkt"] >= 1 and "geschenkt" in v["geschenkt_text"] for v in r))
                    self.assertTrue([v for v in r if v["beste"]])
                    self.assertEqual(min(v["rang"] for v in r if v["beste"]), 0)

    def test_uebersicht_frei(self):
        """N17 a: eine Demo am Samstag zeigt „Frei“ mit dem nächsten Arbeitstag (Montag mit Tagessoll nach den Regeln)."""
        from daten import demo
        from kern import bericht
        for samen in range(3):
            with self.subTest(samen=samen):
                db = frisch()
                demo.befuellen(db, date(2031, 6, 21), samen)                 # Samstag
                z = bericht.woche(db, 2031, 25, jetzt=datetime(2031, 6, 21, 10, 0))["tagesziel"]
                self.assertEqual((z["naechster"]["tag"], z["naechster"]["soll_min"]), ("Mo 23.06.", 480))

    def test_modul_dienstbefreiung_aus_ohne_dienstbefreiung(self):
        """Modul Dienstbefreiung aus (09.12.2026): kein ganzer Tag und keine Stunden Dienstbefreiung in der Demo."""
        for tage in self._alle({"module_aus": ["dienstbefreiung"]}):
            self.assertFalse([t for t in tage if t.art == regeln.DIENSTBEFREIUNG or t.befreit])

    def test_modul_gehen_vergessen_aus(self):
        """Modul „Gehen vergessen?“ aus (24.12.2026): Die Demo baut ihre Tage wie sonst; sie legt keine laufende Uhr an, also nichts zu fragen."""
        for tage in self._alle({"module_aus": ["gehen_vergessen"]}):
            self.assertTrue(tage)

    def test_tage_mit_uhrzeit_zeigen_die_pausenleiste(self):
        """Pausen sichtbar: Einige Arbeitstage ab regeln.KAPPZEIT_AB haben Kommen und Gehen, deren Tagesrechnung genau die Minuten des Tages
        ergibt; jeder davon trägt auf der Seite Tag die Leiste (Prüfrunde 3, Befund 2)."""
        from daten import stempel
        from kern import bericht
        for samen in range(5):
            db, tage = self._demo(None, samen)
            mit = [t for t in tage if t.kommen >= 0]
            self.assertTrue(mit, samen)
            for t in mit:
                kj, kw = t.datum.isocalendar()[:2]
                z = next(z for z in stempel.mit_eintraegen(db, bericht.woche(db, kj, kw), "hhmm", seite_tag=True)["tage"] if z["datum"] == t.datum.isoformat())
                self.assertIn("pausen", z, t)

    def test_uhrzeit_folgt_der_regelarbeitszeit(self):
        """Beginnt die Regelarbeitszeit erst um 10:00, kommen die Demo-Tage nicht davor (keine Kappzeit); Uhrzeiten gibt es trotzdem."""
        from daten import stempel
        mit = []
        for samen in range(5):
            db, tage = self._demo({"regelzeit": ["10:00", "20:00"]} if samen == 0 else None, samen)
            mit += [t for t in tage if t.kommen >= 0]
            self.assertFalse([t.datum for t in tage if t.kommen >= 0 and sum(stempel.kappzeit(db, t).values())], samen)
        self.assertTrue(mit and min(t.kommen for t in mit) >= 600)

    def test_neue_pausenregel_baut_die_demo_neu(self):
        """Pausenregel, Regelarbeitszeit und Tagesgrenze bestimmen Kommen und Gehen der Demo-Tage; ändert sich eine, passt die Demo nicht mehr."""
        from daten import demo, konfig
        db, _ = self._demo()
        self.assertTrue(demo.passt(db))
        konfig.setzen({"pausen": [[360, 45]]})
        self.assertFalse(demo.passt(db))

    def test_abbruch_beim_befuellen_laesst_keine_alten_werte_im_zwischenspeicher(self):
        from daten import demo
        from unittest import mock
        db = frisch()
        demo.zuruecksetzen(db, date(2031, 6, 18), 1)
        self.assertTrue(db.tage_alle() and demo.passt(db))             # Zwischenspeicher füllen
        with mock.patch.object(db, "_tag_schreiben", side_effect=RuntimeError("Abbruch")):
            with self.assertRaises(RuntimeError):
                demo.zuruecksetzen(db, date(2031, 6, 18), 1)
        self.assertEqual(db.tage_alle(), [])                            # Transaktion zurückgerollt, nicht die alten Tage
        self.assertFalse(demo.passt(db))                                # leere Demo gilt nicht als gültig

    def test_kein_homeoffice_und_ohne_abgeschaltete_arten(self):
        for tage in self._alle(self.KEIN_HO):
            self.assertTrue(any(t.dst for t in tage))
            self.assertFalse([t.datum for t in tage if t.ho])                      # kein Homeoffice, auch nicht am Wochenende
            self.assertFalse({t.art for t in tage} & {"gleittag", "freizeit", "familientag", "angespart"})   # abgeschaltete Module
            self.assertTrue(any(t.art == "urlaub" for t in tage))

    def test_nur_homeoffice(self):
        for tage in self._alle({"ho_modus": "nur"}):
            self.assertTrue(any(t.ho for t in tage))
            self.assertFalse([t.datum for t in tage if t.dst])

    def test_arbeitstage_und_wochenstunden(self):
        for tage in self._alle({"arbeitstage": "Mo,Di,Mi", "wochenstunden": 24.0}):
            gearbeitet = [t for t in tage if t.ho or t.dst]
            self.assertFalse([t.datum for t in gearbeitet if t.datum.weekday() in (3, 4)])   # Do und Fr sind frei
            for t in gearbeitet:
                if t.datum.weekday() < 5 and t.art != "krank_dienst":                          # Krank im Dienst: nur ein Teil des Tages
                    self.assertLessEqual(abs(t.ho + t.dst + t.befreit - 480), 30)        # 24 Std. auf 3 Tage = 8:00, höchstens 30 Min. Schwankung (Dienstbefreiung zählt mit)

    def test_kappung_der_gleitzeit(self):
        """Kappung an (Stichtag 15.05., in den 75 Tagen der Demo; Grenze 10:00, ab 2031): Die Demo bucht frei, das Konto am Stichtag geht nie über die Grenze, und wo der
        Stand darüber lag, steht die Kappung im Verlauf. Eine geänderte Kappung macht die Demo ungültig (Fingerabdruck)."""
        from daten import demo
        from kern import woche
        werte = {"gleitzeit_kappung": "an", "kappung_stichtag": "05-15", "kappung_grenze_min": 600, "kappung_ab_jahr": 2031}
        gekappt = 0
        for s in self.SAMEN:
            db, _ = self._demo(werte if s == self.SAMEN[0] else None, s)
            self.assertLessEqual(woche.konto(db, date(2031, 5, 15)), 600)
            ks = woche.kappungen(db, date(2031, 6, 18))
            self.assertEqual([k["datum"] for k in ks], [date(2031, 5, 15)])
            gekappt += ks[0]["verfallen_min"] > 0
        self.assertGreater(gekappt, 0)                                  # Startstand 20 bis 30 Std. liegt über 10 Std.: es wird gekappt
        self.assertTrue(demo.passt(db))
        from daten import konfig
        konfig.aendern({"kappung_grenze_min": 1200}, "rueckwirkend")
        self.assertFalse(demo.passt(db))

    def test_eigene_frist_des_resturlaubs(self):
        """Eigene Frist (23.11.2026): Die Demo folgt dem Profil mit eigener Frist (Urlaubsstand rechnet ohne Fehler, Rest nie unter 0);
        eine geänderte Frist oder ein geänderter Schalter „ansparen“ macht die Demo ungültig (Fingerabdruck)."""
        from daten import demo, konfig
        from kern import bericht
        db, _ = self._demo({"dienstverhaeltnis": "eigen", "resturlaub_frist": "05-31", "resturlaub_ansparen": True})
        u = bericht.urlaub_stand(db, 2031)
        self.assertEqual((u["dienstverhaeltnis"], u["frist"], u["frist_sicher"], u["behalten_moeglich"]), ("eigen", "2031-05-31", True, False))
        self.assertGreaterEqual(u["rest"], 0)
        self.assertTrue(demo.passt(db))
        konfig.aendern({"resturlaub_frist": "06-15"}, "rueckwirkend")
        self.assertFalse(demo.passt(db))

    def test_urlaubstage_aus_dem_profil(self):
        """Jahresanspruch der Demo = Regel „Urlaubstage pro Jahr“; bei 0 Tagen kein Urlaub (vorher: 0 wurde zu 30)."""
        for tage_regel in (28, 0):
            db, tage = self._demo({"urlaub_tage": tage_regel})
            self.assertEqual(db.jahr_einstellung(2031)["anspruch"], tage_regel)
            self.assertEqual(any(t.art == "urlaub" for t in tage), tage_regel > 0)

    def test_ohne_krank_modul_keine_kranktage(self):
        for tage in self._alle({"module_aus": ["krank"]}):
            self.assertFalse([t.datum for t in tage if t.art.startswith("krank")])

    def test_standard_gemischt_mit_allen_arten(self):
        for tage in self._alle():
            self.assertTrue(any(t.ho for t in tage) and any(t.dst for t in tage))
            self.assertTrue({"urlaub", "gleittag", "krank", "freizeit"} <= {t.art for t in tage})

    def test_mit_grenze_bleibt_jeder_monat_darunter(self):
        for werte in ({}, {"ho_grenze": 50}):
            for tage in self._alle(werte):
                grenze = 80 if not werte else 50
                monate = {}
                for t in tage:
                    m = monate.setdefault((t.datum.year, t.datum.month), [0, 0])
                    m[0] += t.ho; m[1] += t.ho + t.dst
                for (j, mo), (ho, alle) in monate.items():
                    self.assertLessEqual(ho * 100, grenze * alle, f"{mo}/{j}: Quote über {grenze} %")

    def test_konten_bleiben_im_plus(self):
        """Design-Prüfung 18.11.2026: Freizeitkonto −3:00 in der Demo (ein Tag Ausgleich, zu wenig Wochenendarbeit). Freizeitausgleich nur mit Guthaben."""
        from daten import demo
        for s in self.SAMEN:
            db, tage = self._demo(samen=s)
            ausgleich = sum(1 for t in tage if t.art == "freizeit")
            wochenende = sum(t.ho + t.dst for t in tage if t.datum.weekday() >= 5)
            self.assertGreaterEqual(wochenende, ausgleich * 480, f"Samen {s}")
            self.assertGreaterEqual(db.startkonto("gleitzeit"), min(demo.GLEITZEIT_START_MIN))   # mit Startwerten (ab) gilt ihr Konto, nicht der Meta-Schlüssel
            self.assertGreaterEqual(min(demo.GLEITZEIT_START_MIN), 900)              # ein Gleittag (8 Std.) und Schwankungen bleiben im Plus
            from kern import bericht, woche
            self.assertGreaterEqual(bericht.gleitzeit(db)["konto_min"], 0, f"Samen {s}: Gleitzeit im Minus")
            self.assertGreaterEqual(woche.freizeit_konto(db, date(2031, 6, 18)), 0, f"Samen {s}: Freizeitkonto im Minus")

    def test_mitgelieferte_profile(self):
        """Beide Profile zur Wahl beim ersten Start: Die Demo folgt dem gewählten (Homeoffice nur mit HO-Modus, keine Arten abgeschalteter Module)."""
        from daten import konfig
        arten = {"gleittag": "gleittage", "freizeit": "freizeit", "familientag": "familientage", "angespart": "angespart",
                 "sonderurlaub_tag": "sonderurlaub", "kind_krank": "kind_krank"}
        for name, p in konfig.PROFILE_FEST.items():
            with self.subTest(name=name):
                aus = set(p["werte"]["module_aus"])
                for tage in self._alle(p["werte"]):
                    if p["werte"]["ho_modus"] == "nur":
                        self.assertFalse([t.datum for t in tage if t.dst])                 # nur Homeoffice: keine Dienststellen-Tage
                    else:
                        self.assertTrue(any(t.dst for t in tage))
                    if p["werte"]["ho_modus"] == "kein":
                        self.assertFalse([t.datum for t in tage if t.ho])
                    self.assertFalse({a for a, m in arten.items() if m in aus} & {t.art for t in tage})
                konfig.zuruecksetzen()

    def test_nachweis_kopf_nur_bei_nur_buero(self):
        """Monatsnachweis ab Werk nur bei „Nur Büro“ (Entscheidung des Entwicklers 16.12.2026): Nur dort füllt die Demo den Kopf des Nachweises."""
        from daten import konfig
        for name, p in konfig.PROFILE_FEST.items():
            with self.subTest(name=name):
                db, _ = self._demo(p["werte"])
                self.assertEqual(any(db.nachweis_kopf().values()), name == konfig.NUR_BUERO)
                konfig.zuruecksetzen()

    def test_dienstbefreiung_nur_an_soll_tagen(self):
        """Dienstbefreiung (09.12.2026): Die Demo zeigt sie zufällig als ganzen Tag und stundenweise, nur an Soll-Tagen des Profils,
        stundenweise wie die Eingabe (regeln.befreit_pruefen: höchstens bis zum Tagessoll, nie neben einer Art)."""
        from kern import regeln
        ganz = stunden = 0
        for samen in self.SAMEN:
            db, tage = self._demo(None, samen)
            for t in tage:
                if t.art == regeln.DIENSTBEFREIUNG or t.befreit:
                    eigene = db.eigene_frei_tage(t.datum.year)
                    self.assertTrue(regeln.ist_soll_tag(t.datum, eigene, db.abschnitte()), t)
                if t.befreit:
                    self.assertEqual(t.art, "")
                    regeln.befreit_pruefen(t.datum, t.befreit, t.ho + t.dst, t.art, eigene, db.abschnitte())   # wie die Eingabe
                ganz += t.art == regeln.DIENSTBEFREIUNG
                stunden += t.befreit > 0
        self.assertGreater(ganz, 0)
        self.assertGreater(stunden, 0)

    def test_schreibt_alle_tage_in_einer_transaktion(self):
        """Tempo (erste Demo, Tests): befuellen schreibt die Tage gesammelt mit tage_setzen, nicht je Tag eine Transaktion."""
        from daten import demo
        db = frisch()
        with mock.patch.object(Db, "tag_setzen", side_effect=AssertionError("je Tag eine Transaktion")):
            demo.befuellen(db, date(2031, 6, 18), 1)
        self.assertGreater(len(db.tage_alle()), 40)

    def test_jede_demo_ist_anders_aber_ein_samen_wiederholbar(self):
        muster = lambda tage: [(t.datum, t.ho, t.dst, t.art) for t in tage]
        self.assertEqual(muster(self._demo(samen=7)[1]), muster(self._demo(samen=7)[1]))           # Design-Prüfung: gleiche Bilder
        self.assertGreater(len({tuple(muster(t)) for t in self._alle()}), 20)                         # sonst jedes Mal anders
        from daten import demo
        a, b = frisch(), frisch()
        demo.befuellen(a, date(2031, 6, 18)); demo.befuellen(b, date(2031, 6, 18))                  # ohne Samen: Zufall
        self.assertNotEqual(muster(a.tage_alle()), muster(b.tage_alle()))

    def test_demo_wird_neu_befuellt_wenn_sich_die_regeln_aendern(self):
        from daten import demo, konfig
        db, _ = self._demo()
        self.assertTrue(demo.passt(db))
        konfig.aendern(self.KEIN_HO, "ab_heute")
        self.assertFalse(demo.passt(db))                                                 # alte Demo mit Homeoffice passt nicht mehr
        demo.zuruecksetzen(db, date(2031, 6, 18), 3)
        self.assertTrue(demo.passt(db))
        self.assertFalse([t.datum for t in db.tage_alle() if t.ho])

    # Lücke N10 (kern-abdeckung.md): neue Arten, Krank im Dienst, eigene Feiertage, Abschnitte und Startwerte folgen dem Profil
    def _arten_ueber_samen(self, werte=None) -> set:
        """Alle Arten aus allen Samen (Regeln rückwirkend gesetzt)."""
        return {t.art for tage in self._alle(werte) for t in tage}

    def test_keine_abschnitte(self):
        """Profile kennen keine Abschnitte und keine Stunden je Tag (R4): Die Demo legt keine an."""
        for s in self.SAMEN:
            self.assertEqual(self._demo(samen=s)[0].abschnitte(), [], f"Samen {s}")

    def test_keine_arbeit_an_eigenem_feiertag(self):
        """Regel eigener jährlicher Feiertag 20.05. (R4b; 20.05.2031 ist ein Dienstag im Zeitraum): an dem Tag kein Eintrag."""
        stadtfest = date(2031, 5, 20)
        for tage in self._alle({"feiertage_eigen": [["05-20", "Stadtfest"]]}):
            self.assertFalse([t for t in tage if t.datum == stadtfest and (t.ho or t.dst or t.art)])

    def _ganzer_tag_nur_mit_modul(self, art: str, modul: str):
        """Mit Modul kommt die Art in einigen Samen vor, immer als ganzer Tag ohne Zeit an einem Arbeitstag des Profils; ohne Modul nie."""
        self.assertNotIn(art, self._arten_ueber_samen({"module_aus": [modul]}))
        from daten import konfig
        konfig.zuruecksetzen()
        profil = {"arbeitstage": "Mo,Di,Mi", "wochenstunden": 24.0}
        tage = [t for alle in self._alle(profil) for t in alle if t.art == art]
        self.assertTrue(tage, f"{art}: kein Tag in {len(self.SAMEN)} Samen")
        for t in tage:
            self.assertEqual((t.ho, t.dst), (0, 0), t)
            self.assertIn(t.datum.weekday(), (0, 1, 2), t)

    def test_ohne_sonderurlaub_modul_kein_tag(self):
        from kern import regeln
        self._ganzer_tag_nur_mit_modul(regeln.SONDERURLAUB, "sonderurlaub")

    def test_ohne_kind_krank_modul_kein_tag(self):
        from kern import regeln
        self._ganzer_tag_nur_mit_modul(regeln.KIND_KRANK, "kind_krank")

    def test_krank_im_dienst_nur_mit_modul_krank(self):
        """R3: Mit Modul krank in einigen Samen ein vergangener Arbeitstag „Krank im Dienst“ mit 50 bis 75 % des Tagessolls (480), Saldo 0; ohne Modul nie."""
        from kern import regeln, woche
        self.assertNotIn(regeln.KRANK_IM_DIENST, self._arten_ueber_samen({"module_aus": ["krank"]}))
        from daten import konfig
        konfig.zuruecksetzen()
        gefunden = 0
        for s in self.SAMEN:
            db, tage = self._demo(samen=s)
            for t in tage:
                if t.art == regeln.KRANK_IM_DIENST:
                    gefunden += 1
                    self.assertLess(t.datum, date(2031, 6, 18), t)
                    self.assertTrue(240 <= t.ho + t.dst <= 360, t)
                    self.assertEqual((t.ho + t.dst) % 6, 0, t)
                    self.assertEqual(woche.saldo_tag(t.datum, t, set(), []), 0, t)
        self.assertTrue(gefunden)

    def test_startwerte_im_rahmen(self):
        """R6: ab = erster Demo-Tag (heute − 75). Im laufenden Jahr Startwerte im Rahmen der Plausibilität und der Limits des Jahres
        (zusammen mit den Demo-Tagen), Jahresquote bei „grenze“ unter der Grenze; Gleitzeit-Start im Plus."""
        from kern import bericht, regeln
        from daten import demo, konfig
        for werte in ({}, {"ho_grenze": 50}, {"arbeitstage": "Mo,Di,Mi", "wochenstunden": 24.0}, self.KEIN_HO, {"ho_modus": "nur"}):
            konfig.zuruecksetzen()
            if werte:
                konfig.aendern(werte, "rueckwirkend")
            r = konfig.fuer(date(2031, 6, 18))
            for s in self.SAMEN:
                with self.subTest(werte=werte, samen=s):
                    db, tage = self._demo(samen=s)
                    sw = db.startwerte_lesen()
                    self.assertEqual(sw.ab, date(2031, 4, 4))
                    db.startwerte_setzen(sw.werte(), heute=date(2031, 6, 18), sichern=False)   # Plausibilität wie bei einer Eingabe
                    self.assertGreater(sw.ho_min + sw.dst_min, 0)
                    self.assertGreaterEqual(sw.gleitzeit_min, min(demo.GLEITZEIT_START_MIN))
                    self.assertEqual(sw.freizeit_min, 0)
                    j = bericht.jahr_summe(db, 2031)
                    self.assertLessEqual(j["urlaub"], db.jahr_einstellung(2031)["anspruch"])
                    self.assertLessEqual(j["gleittage"], regeln.gleittage_max(2031))
                    self.assertLessEqual(j["kind_krank"], regeln.kind_krank_max(2031))
                    if r["ho_modus"] == "grenze":
                        self.assertLess(j["ho_min"] * 100, r["ho_grenze"] * (j["ho_min"] + j["dst_min"]))
                    if r["ho_modus"] == "kein":
                        self.assertEqual((sw.ho_min, sw.gleittage), (0, 0))
                    if r["ho_modus"] == "nur":
                        self.assertEqual(sw.dst_min, 0)

    def test_daten_pruefen_findet_in_der_demo_nichts(self):
        """„Daten prüfen“ (GET /api/pruefen) meldet bei jeder Demo 0 Funde, auch mit eigenem Feiertag, wenigen Arbeitstagen und ohne Module."""
        from kern import eintraege_pruefen
        profile = ({}, {"ho_modus": "nur"}, self.KEIN_HO, {"arbeitstage": "Mo,Di,Mi", "wochenstunden": 24.0},
                   {"feiertage_eigen": [["05-20", "Stadtfest"]]}, {"kind_krank_dienst": "eigen", "kind_krank_max": 2})
        from daten import konfig
        for werte in profile:
            konfig.zuruecksetzen()
            if werte:
                konfig.aendern(werte, "rueckwirkend")
            for s in range(10):
                with self.subTest(werte=werte, samen=s):
                    db, tage = self._demo(samen=s)
                    self.assertEqual(eintraege_pruefen.pruefen(db)["funde"], [])
                    self.assertTrue(tage)

    def test_kein_vermerk(self):
        """Den Vermerk gibt es nicht mehr (26.11.2026): kein Demo-Tag trägt ihn."""
        self.assertFalse(any(hasattr(t, "vermerk") for tage in self._alle() for t in tage))

    def test_nachweiskopf_nur_mit_modul(self):
        """Die Personendaten des Monatsnachweises sind in der Demo erfunden ausgefüllt (Name, Arbeitgeber, Personalnummer, Ort); ohne Modul
        „monatsnachweis“ bleiben sie leer. Früher hing das am Modul „nachweis“ (Homeoffice-Übersicht): ein Profil ohne Übersicht zeigte einen leeren Kopf."""
        db, _ = self._demo({"module_aus": ["nachweis"]})
        self.assertEqual({k: v for k, v in db.nachweis_kopf().items() if v},
                         {"name": "Max Mustermann", "arbeitgeber": "Musterfirma", "personalnummer": "12345", "ort": "Musterstadt"})
        db, _ = self._demo({"module_aus": ["monatsnachweis"]})
        self.assertFalse(any(db.nachweis_kopf().values()))

    def test_startwerte_ohne_modul_null(self):
        """R6 mit Regel „abgeschaltete Module“: ein Startwert bleibt 0, wenn eines seiner Module (START_MODULE) aus ist."""
        from daten import demo, konfig
        for feld, module in demo.START_MODULE.items():
            for modul in module:
                for s in range(5):
                    with self.subTest(feld=feld, modul=modul, samen=s):
                        konfig.zuruecksetzen()
                        db, _ = self._demo({"module_aus": [modul]}, samen=s)
                        self.assertEqual(getattr(db.startwerte_lesen(), feld), 0)

    def test_startwerte_jahreswechsel_und_schaltjahr(self):
        """ab im Vorjahr (heute 16.03.2031: ab 31.12.2030) oder am 01.01. (17.03.2031; Schaltjahr 16.03.2028): nur ab, alle Werte 0 außer dem Gleitzeit-Start."""
        for heute, ab in ((date(2031, 3, 16), date(2030, 12, 31)), (date(2031, 3, 17), date(2031, 1, 1)), (date(2028, 3, 16), date(2028, 1, 1))):
            for s in range(5):
                with self.subTest(heute=heute, samen=s):
                    from daten import demo
                    db = frisch()
                    demo.befuellen(db, heute, s)
                    sw = db.startwerte_lesen()
                    self.assertEqual(sw.ab, ab)
                    self.assertEqual((sw.ho_min, sw.dst_min, sw.urlaub, sw.gleittage, sw.krank, sw.kind_krank, sw.freizeit_min), (0,) * 7)
                    self.assertGreater(sw.gleitzeit_min, 0)
