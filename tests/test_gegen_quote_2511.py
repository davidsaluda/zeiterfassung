# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Quote-Ampel (Team QUOTE, Zweig quote-2511), unabhängig vom Team geschrieben: Grenzfälle aus Auftrag und CLAUDE.md
(Schaltjahr, Jahreswechsel, Krank im Dienst, eigene Grenze, Abschnitt endet im Monat, Mitternacht, 0 Minuten, Sekunden der laufenden Uhr)
und die Route (nur lesen, Schreibschutz, Fehler ohne Echo). Jeder Erwartungswert ist von Hand gerechnet."""
import http.client
import itertools
import json
import os
import tempfile
import threading
import unittest
from datetime import date, datetime
from unittest import mock

import server
from daten import konfig
from daten import stempel
from kern import bericht
from kern import regeln
from kern.regeln import Abschnitt
from tests.vorlage import frisch

TAG = 480                                                  # Tagessoll bei 40 Stunden an 5 Tagen
MAERZ_2037_VOR_16 = list(range(2, 7)) + list(range(9, 14))   # Mo 02.–Fr 13.03.2037: 10 Arbeitstage


def _db(test):
    """Leere Datenbank mit Standardregeln (Bayern, Mo–Fr, 40 h, Grenze 80 %), danach wieder Standard."""
    konfig.zuruecksetzen()
    test.addCleanup(konfig.zuruecksetzen)
    return frisch()


def _tage(db, jahr, monat, tage, ho=TAG, dst=0, art=""):
    """Trägt an den Tagen „tage“ des Monats je ho und dst Minuten ein."""
    for t in tage:
        db.tag_setzen(date(jahr, monat, t), ho, dst, art, "")


class AmpelRechnungEigenschaften(unittest.TestCase):
    """regeln.buero_noetig / quote_ampel über ein Raster von Eingaben: Ergebnis passt zur Zählregel R1 (minutengenau, Grenze erlaubt)."""

    RASTER = list(itertools.product((0, 1, 479, 480, 4000, 4800), (0, 1, 480, 600, 4800, 6000), (0, 1, 480, 5760), (1, 50, 79, 80, 99, 100)))

    def test_noetig_liegt_zwischen_0_und_restzeit(self):
        """Nie negativ, nie mehr als die noch geplante Zeit."""
        for h, ist, g, gr in self.RASTER:
            with self.subTest(h=h, ist=ist, g=g, gr=gr):
                self.assertTrue(0 <= regeln.buero_noetig(h, ist, g, gr) <= g)

    def test_mit_noetig_buero_haelt_die_quote_am_ende(self):
        """Nicht rot: Kommt „noetig“ als Büro und der Rest als HO, liegt die Endquote nicht über der Grenze."""
        for h, ist, g, gr in self.RASTER:
            if h > ist or regeln.quote_ampel(h, ist, g, gr) == regeln.AMPEL_ROT:
                continue
            n = regeln.buero_noetig(h, ist, g, gr)
            with self.subTest(h=h, ist=ist, g=g, gr=gr, n=n):
                self.assertFalse(regeln.ueber_grenze(h + g - n, ist + g, gr))

    def test_noetig_ist_minimal(self):
        """Eine Minute weniger Büro als „noetig“ reicht nicht (sonst wäre der Wert zu hoch angesagt)."""
        for h, ist, g, gr in self.RASTER:
            if h > ist or regeln.quote_ampel(h, ist, g, gr) == regeln.AMPEL_ROT:
                continue
            n = regeln.buero_noetig(h, ist, g, gr)
            if n == 0:
                continue
            with self.subTest(h=h, ist=ist, g=g, gr=gr, n=n):
                self.assertTrue(regeln.ueber_grenze(h + g - (n - 1), ist + g, gr))

    def test_rot_heisst_auch_mit_ganzer_restzeit_im_buero_drueber(self):
        """Rot nur, wenn selbst die ganze Restzeit im Büro die Endquote nicht unter die Grenze bringt."""
        for h, ist, g, gr in self.RASTER:
            if h > ist:
                continue
            with self.subTest(h=h, ist=ist, g=g, gr=gr):
                self.assertEqual(regeln.quote_ampel(h, ist, g, gr) == regeln.AMPEL_ROT, regeln.ueber_grenze(h, ist + g, gr))

    def test_gelb_wenn_buero_zeit_noetig_und_erreichbar(self):
        """K3: gelb = Büro-Zeit nötig und erreichbar (auch wenn jetzt nicht drüber); grün nur, wenn keine Büro-Zeit nötig ist."""
        self.assertEqual(regeln.quote_ampel(481, 600, 480, 80), regeln.AMPEL_GELB)      # 80,17 % jetzt, Ende 481/1080 geht
        self.assertEqual(regeln.quote_ampel(480, 600, 480, 80), regeln.AMPEL_GELB)      # genau 80 %, nötig 96
        self.assertEqual(regeln.quote_ampel(384, 600, 480, 80), regeln.AMPEL_GRUEN)     # 384 + 480 = 864 = Grenze von 1080, nötig 0

    def test_minutengenau_ohne_rundung(self):
        """HO 4001 von 5001 = 80,004 %: schon über der Grenze (keine Rundung auf ganze Prozent); 4000 von 5000 genau darauf."""
        self.assertEqual(regeln.quote_ampel(4001, 5001, 0, 80), regeln.AMPEL_ROT)
        self.assertEqual(regeln.quote_ampel(4000, 5000, 0, 80), regeln.AMPEL_GRUEN)


class AmpelKalender(unittest.TestCase):
    """bericht.quote_ampel an Kalender-Grenzen: Schaltjahr, Jahreswechsel, Monatswechsel um Mitternacht."""

    def test_schaltjahr_monatsanfang_zaehlt_den_29_februar(self):
        """Di 01.02.2028: Februar 2028 hat 21 Arbeitstage (Di 01. bis Di 29.); der 29. ist Faschingsdienstag (Soll 4 Std.):
        20 x 480 + 240 = 9840; Grenze 7872; nötig 9840 − 7872 = 1968."""
        a = bericht.quote_ampel(_db(self), datetime(2028, 2, 1, 8, 0))
        self.assertEqual((a["geplant_min"], a["noetig_min"], a["stufe"]), (20 * TAG + 240, 1968, regeln.AMPEL_GELB))

    def test_schaltjahr_29_februar_ist_letzter_tag(self):
        """Di 29.02.2028 (Faschingsdienstag, Soll 4 Std.) morgens, 20 Tage HO davor: Rest nur der 29. = 240; auch mit Büro 9600 / 9840: rot."""
        db = _db(self)
        _tage(db, 2028, 2, [1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 21, 22, 23, 24, 25, 28])
        a = bericht.quote_ampel(db, datetime(2028, 2, 29, 7, 0))
        self.assertEqual((a["geplant_min"], a["noetig_min"], a["stufe"]), (240, 240, regeln.AMPEL_ROT))

    def test_ende_dezember_ignoriert_januar_des_folgejahrs(self):
        """Do 31.12.2037: Einträge im Januar 2038 ändern die Dezember-Ampel nicht."""
        db = _db(self)
        _tage(db, 2037, 12, [1, 2, 3, 4], ho=0, dst=TAG)
        vorher = bericht.quote_ampel(db, datetime(2037, 12, 31, 8, 0))
        _tage(db, 2038, 1, [4, 5, 7, 8])
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 12, 31, 8, 0)), vorher)

    def test_uhr_ueber_mitternacht_in_neuen_monat_zaehlt_nicht(self):
        """Uhr läuft seit Di 31.03.2037 23:30, jetzt Mi 01.04. 00:15: April-Ampel ohne die Uhr (laeuft False), Rest April unverändert.
        April 2037: 22 Werktage ohne Karfreitag 03.04. und Ostermontag 06.04. = 20 Tage = 9600."""
        db = _db(self)
        konfig.setzen({konfig.MITTERNACHT_REGEL: True})
        stempel.start(db, "ho", datetime(2037, 3, 31, 23, 30))
        a = bericht.quote_ampel(db, datetime(2037, 4, 1, 0, 15))
        self.assertEqual((a["laeuft"], a["geplant_min"], a["stufe"]), (False, 20 * TAG, regeln.AMPEL_GELB))


class AmpelZaehlregeln(unittest.TestCase):
    """Zählregeln aus CLAUDE.md in der Ampel: Krank im Dienst, eigene Grenze, Abschnitt endet im Monat, Erfassung ab."""

    def test_krank_im_dienst_auffuellung_zaehlt_nicht_in_die_quote(self):
        """Mo 16.03.2037: 9 Tage HO (4320) und Fr 13.03. Krank im Dienst mit 240 HO. Quote-Basis ohne Auffüllung: HO 4560 = Ist 4560.
        Rest 12 Tage = 5760, gesamt 10320, Grenze 8256, nötig 4560 + 5760 − 8256 = 2064 (mit Auffüllung im Ist wären es 1872)."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16[:-1])
        db.tag_setzen(date(2037, 3, 13), 240, 0, regeln.KRANK_IM_DIENST, "")
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))
        self.assertEqual((a["noetig_min"], a["quote"]), (2064, "100,00 %"))

    def test_eigene_grenze_60_prozent(self):
        """Grenze 60 %: Mo 16.03.2037 nach 10 Tagen HO (4800), Rest 5760, gesamt 10560, Grenze 6336; nötig 4800 + 5760 − 6336 = 4224."""
        db = _db(self)
        konfig.setzen({"ho_grenze": 60})
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))
        self.assertEqual((a["grenze"], a["noetig_min"], a["stufe"]), (60, 4224, regeln.AMPEL_GELB))

    def test_teilzeit_endet_mitten_im_rest(self):
        """Mo 16.03.2037: Teilzeit 20 h bis Fr 20.03., danach wieder 40 h. Rest: 5 x 240 + 7 x 480 = 4560."""
        db = _db(self)
        db.abschnitt_speichern(Abschnitt(date(2037, 1, 1), date(2037, 3, 20), 20.0, "teilzeit"))
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))["geplant_min"], 5 * 240 + 7 * TAG)

    def test_modi_kein_und_nur_homeoffice_keine_ampel(self):
        """Modus „kein Homeoffice“ und „nur Homeoffice“ sind nicht „mit Grenze“: die Ampel bleibt leer."""
        db = _db(self)
        for modus in ("kein", "nur"):
            with self.subTest(modus=modus):
                konfig.setzen({"ho_modus": modus})
                self.assertEqual(bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0)), {"stufe": ""})


class AmpelLaufendeUhrGrenzfaelle(unittest.TestCase):
    """Laufende Uhr: Wert live = Wert nach „Gehen“ zur selben Zeit, auch in Grenzfällen."""

    def _live_und_gebucht(self, db, art, beginn, jetzt):
        """Ampel bei laufender Uhr und nach stempel.stop zur selben Zeit, beide ohne „laeuft“."""
        stempel.start(db, art, beginn)
        live = bericht.quote_ampel(db, jetzt)
        stempel.stop(db, jetzt)
        gebucht = bericht.quote_ampel(db, jetzt)
        live.pop("laeuft"), gebucht.pop("laeuft")
        return live, gebucht

    def test_zweiter_block_am_selben_tag(self):
        """Mo 16.03.2037: vormittags 240 Büro gebucht, dann HO 13:00–16:00 laufend: live gleich gebucht (Block wird addiert)."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        stempel.start(db, "dst", datetime(2037, 3, 16, 8, 0))
        stempel.stop(db, datetime(2037, 3, 16, 12, 0))
        live, gebucht = self._live_und_gebucht(db, "ho", datetime(2037, 3, 16, 13, 0), datetime(2037, 3, 16, 16, 0))
        self.assertEqual(live, gebucht)

    def test_null_minuten_gerade_gestartet(self):
        """Uhr eben gestartet (0 Minuten): live gleich gebucht."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        live, gebucht = self._live_und_gebucht(db, "ho", datetime(2037, 3, 16, 8, 0), datetime(2037, 3, 16, 8, 0))
        self.assertEqual(live, gebucht)

    def test_sekunden_der_uhr_wie_gehen(self):
        """Route rechnet mit Sekunden (datetime.now ohne Mikrosekunden). Büro 08:00:00 bis 12:00:40: „Gehen“ bucht 240 Minuten
        (K4: Sekunden abgeschnitten, nicht gerundet); die Ampel bei laufender Uhr muss dieselben Werte zeigen."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        live, gebucht = self._live_und_gebucht(db, "dst", datetime(2037, 3, 16, 8, 0, 0), datetime(2037, 3, 16, 12, 0, 40))
        self.assertEqual(live, gebucht)

    def test_uhr_am_wochenende_zaehlt_ohne_soll(self):
        """Sa 14.03.2037, HO 10:00–12:00 laufend nach 10 Tagen Büro: HO 120, Ist 4920, Rest 12 Tage 5760; grün, live gleich gebucht."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16, ho=0, dst=TAG)
        live, gebucht = self._live_und_gebucht(db, "ho", datetime(2037, 3, 14, 10, 0), datetime(2037, 3, 14, 12, 0))
        self.assertEqual(live, gebucht)
        self.assertEqual((live["stufe"], live["geplant_min"]), (regeln.AMPEL_GRUEN, 12 * TAG))


class AmpelRouteGegen(unittest.TestCase):
    """GET /api/quote/ampel: Schreibschutz und Fehler ohne Echo."""

    def setUp(self):
        """Setzt die Plattform auf Server und startet einen Server mit leerer Datenbank."""
        self.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "server"})
        self.umgebung.start()
        self.httpd, _ = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        """Stoppt den Server und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def _anfrage(self, methode, pfad, kopf=None, koerper=None):
        """Anfrage an den Testdienst -> (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=koerper, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_post_ohne_json_kopf_abgelehnt(self):
        """POST ohne JSON-Kopf: abgelehnt (Formular-Angriff)."""
        status, _ = self._anfrage("POST", "/api/quote/ampel", {"Content-Type": "text/plain"}, b"x")
        self.assertGreaterEqual(status, 400)

    def test_post_von_fremder_seite_abgelehnt(self):
        """POST mit JSON-Kopf, aber von fremder Seite: abgelehnt."""
        kopf = {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site", "Origin": "http://boese.example"}
        status, text = self._anfrage("POST", "/api/quote/ampel", kopf, b"{}")
        self.assertGreaterEqual(status, 400)
        self.assertNotIn("boese.example", text)

    def test_unterpfad_ohne_echo(self):
        """Unbekannter Unterpfad mit Skript-Text: Fehler, der Text kommt nicht zurück, keine internen Details."""
        status, text = self._anfrage("GET", "/api/quote/ampel/%3Cscript%3Eabc%3C/script%3E")
        self.assertGreaterEqual(status, 400)
        for wort in ("<script>", "%3Cscript", "Traceback", ".py"):
            self.assertNotIn(wort, text)

    def test_abfrageteil_aendert_nichts(self):
        """Parameter nach „?“ werden nicht ausgewertet: dieselben Felder wie ohne."""
        s1, t1 = self._anfrage("GET", "/api/quote/ampel")
        s2, t2 = self._anfrage("GET", "/api/quote/ampel?grenze=100&jahr=1969")
        self.assertEqual((s1, s2), (200, 200))
        self.assertEqual(set(json.loads(t1)), set(json.loads(t2)))
        self.assertEqual(json.loads(t1)["grenze"], json.loads(t2)["grenze"])


if __name__ == "__main__":
    unittest.main()
