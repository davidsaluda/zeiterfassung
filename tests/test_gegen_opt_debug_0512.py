# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 05.12.2026 (unabhängig vom Bauteam opt-debug-0512): Grenzfälle der Tagesrechnung (0 Minuten, Mitternacht, Regelzeit-Kanten,
Pflichtpause, Tagesgrenze, Jahreswechsel, Schaltjahr), Soll-Tage mit Feiertag, Teilzeit und Elternzeit, und ein Schutz-Durchlauf über alle
Schreibrouten (JSON-Kopf, Herkunft, Datumsgrenzen 1970 bis 2200, 8 MB, Fehler ohne Echo). Werte von Hand gerechnet aus den Regeln ab Werk
(Regelarbeitszeit 06:00–20:00, Tagesgrenze 10:00, über 6:00 Pause 0:30). Alle Werte erfunden; keine echte Datenbank, keine Anfrage ins Netz."""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server                                                               # noqa: E402
from daten import konfig                                                    # noqa: E402
from kern import regeln                                                     # noqa: E402
from kern.regeln import OHNE_UHRZEIT, PAUSE_AUS, Abschnitt, tag_rechnen    # noqa: E402
from tests.vorlage import SERVER_TAKT                                       # noqa: E402

TAG = date(2027, 3, 3)                          # Mittwoch, nach KAPPZEIT_AB, kein Feiertag
VOR_KAPPZEIT = regeln.KAPPZEIT_AB - timedelta(days=1)
SILVESTER, NEUJAHR = date(2027, 12, 31), date(2028, 1, 1)
SCHALTTAG = date(2028, 2, 29)                   # Dienstag und Faschingsdienstag (Ostern 16.04.2028)
BOESE = "<script>alert(1)</script>"
STUNDE = 60


def eintrag(kommen, gehen, pause=0, ort="ho"):
    """Ein Eintrag für tag_rechnen: [Ort, Kommen, Gehen, Pause von Hand, Minuten brutto]."""
    return [ort, kommen, gehen, pause, gehen - kommen if kommen != OHNE_UHRZEIT else 0]


def netto(liste, d=TAG, freigabe=0):
    """Minuten netto des Tages und die Kappzeit je Grund."""
    neu, kapp = tag_rechnen(liste, d, freigabe)
    return sum(e[4] for e in neu), kapp


class MitRegeln(unittest.TestCase):
    """Eigener Stand der Voreinstellungen je Test (Regeln ab Werk)."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()

    def tearDown(self):
        """Schließt den eigenen Stand wieder."""
        self._stand.__exit__(None, None, None)


class TagesrechnungGrenzen(MitRegeln):
    """regeln.tag_rechnen an den Kanten der Zählregel „Pause und Kappzeit“."""

    def test_null_minuten(self):
        self.assertEqual(netto([eintrag(8 * STUNDE, 8 * STUNDE)]), (0, {"vor": 0, "nach": 0, "ueber": 0}))

    def test_leere_liste(self):
        self.assertEqual(netto([]), (0, {"vor": 0, "nach": 0, "ueber": 0}))

    def test_genau_sechs_stunden_ohne_pause(self):
        self.assertEqual(netto([eintrag(8 * STUNDE, 14 * STUNDE)])[0], 360)

    def test_eine_minute_ueber_sechs_stunden_eine_minute_pause(self):
        """Pause anteilig: 6:01 brutto gibt 1 Minute Pflichtpause, netto bleibt 6:00."""
        self.assertEqual(netto([eintrag(8 * STUNDE, 14 * STUNDE + 1)])[0], 360)

    def test_regelzeit_kante_vor_beginn(self):
        self.assertEqual(netto([eintrag(5 * STUNDE + 59, 7 * STUNDE)]), (60, {"vor": 1, "nach": 0, "ueber": 0}))

    def test_regelzeit_kante_genau_ende(self):
        self.assertEqual(netto([eintrag(19 * STUNDE, 20 * STUNDE)]), (60, {"vor": 0, "nach": 0, "ueber": 0}))

    def test_ab_mitternacht_bis_regelbeginn_ganz_kappzeit(self):
        self.assertEqual(netto([eintrag(0, 6 * STUNDE)]), (0, {"vor": 360, "nach": 0, "ueber": 0}))

    def test_ueber_mitternacht_ganz_kappzeit(self):
        """22:00 bis 02:00 (Gehen 26:00) liegt ganz nach der Regelarbeitszeit: alles Kappzeit, keine Pflichtpause."""
        self.assertEqual(netto([eintrag(22 * STUNDE, 26 * STUNDE)]), (0, {"vor": 0, "nach": 240, "ueber": 0}))

    def test_ueber_mitternacht_vor_kappzeit_ab_zaehlt_ganz(self):
        """Alte Tage werden nicht umgerechnet: vor KAPPZEIT_AB keine Regelarbeitszeit, 4:00 unter der Pausenschwelle."""
        self.assertEqual(netto([eintrag(22 * STUNDE, 26 * STUNDE)], VOR_KAPPZEIT)[0], 240)

    def test_ueber_mitternacht_mit_regelzeit_anteil(self):
        """18:00 bis 01:00: 2:00 innerhalb, 5:00 Kappzeit danach; Pflichtpause nur über die Zeit innerhalb (2:00, also keine)."""
        self.assertEqual(netto([eintrag(18 * STUNDE, 25 * STUNDE)]), (120, {"vor": 0, "nach": 300, "ueber": 0}))

    def test_tagesgrenze_ohne_und_mit_freigabe(self):
        """06:00–17:00 = 11:00 brutto, 0:30 Pause, 10:30 netto: ohne Freigabe 0:30 Kappzeit über der Grenze."""
        liste = [eintrag(6 * STUNDE, 17 * STUNDE)]
        self.assertEqual(netto(liste), (600, {"vor": 0, "nach": 0, "ueber": 30}))
        self.assertEqual(netto(liste, freigabe=1), (630, {"vor": 0, "nach": 0, "ueber": 0}))

    def test_genau_tagesgrenze_keine_kappzeit(self):
        self.assertEqual(netto([eintrag(6 * STUNDE, 16 * STUNDE + 30)]), (600, {"vor": 0, "nach": 0, "ueber": 0}))

    def test_pause_aus_keine_pflichtpause(self):
        self.assertEqual(netto([eintrag(8 * STUNDE, 16 * STUNDE, PAUSE_AUS)])[0], 480)

    def test_pause_aus_nur_bei_einem_eintrag_rest_vom_anderen(self):
        """Zwei Einträge ohne Lücke (8:00 gesamt): 0:30 Pflichtpause geht nur vom Eintrag ohne PAUSE_AUS ab."""
        neu, _ = tag_rechnen([eintrag(8 * STUNDE, 12 * STUNDE, PAUSE_AUS), eintrag(12 * STUNDE, 16 * STUNDE, 0, "dst")], TAG, 0)
        self.assertEqual([e[4] for e in neu], [240, 210])

    def test_luecke_zaehlt_auf_pflichtpause(self):
        self.assertEqual(netto([eintrag(8 * STUNDE, 12 * STUNDE), eintrag(12 * STUNDE + 30, 16 * STUNDE + 30)])[0], 480)

    def test_kurze_luecke_rest_vom_letzten_eintrag(self):
        """Lücke 0:10, also fehlen 0:20 Pflichtpause, abgezogen vom zeitlich letzten Eintrag."""
        neu, _ = tag_rechnen([eintrag(13 * STUNDE + 10, 17 * STUNDE, 0, "dst"), eintrag(9 * STUNDE, 13 * STUNDE)], TAG, 0)
        self.assertEqual([e[4] for e in neu], [210, 240])

    def test_pause_von_hand_groesser_als_eintrag_nie_negativ(self):
        self.assertEqual(netto([eintrag(8 * STUNDE, 8 * STUNDE + 20, 45)])[0], 0)

    def test_eintrag_ohne_uhrzeit_bleibt_unberuehrt(self):
        liste = [["ho", OHNE_UHRZEIT, OHNE_UHRZEIT, 0, 700]]
        self.assertEqual(netto(liste), (700, {"vor": 0, "nach": 0, "ueber": 0}))
        self.assertTrue(regeln.zehn_stunden_fehler(TAG, 700, 0))
        self.assertFalse(regeln.zehn_stunden_fehler(TAG, 700, 1))

    def test_eingabe_bleibt_unveraendert(self):
        liste = [eintrag(6 * STUNDE, 17 * STUNDE)]
        tag_rechnen(liste, TAG, 0)
        self.assertEqual(liste, [eintrag(6 * STUNDE, 17 * STUNDE)])

    def test_jahreswechsel_und_schalttag_rechnen_gleich(self):
        liste = [eintrag(7 * STUNDE, 16 * STUNDE + 30)]
        erwartet = (540, {"vor": 0, "nach": 0, "ueber": 0})
        for d in (SILVESTER, NEUJAHR, SCHALTTAG, date(2028, 3, 1)):
            with self.subTest(d=d):
                self.assertEqual(netto(liste, d), erwartet)


class SollGrenzen(MitRegeln):
    """Soll-Tage an Jahreswechsel, Schalttag, Feiertag und in Abschnitten (Teilzeit, Elternzeit 0 Stunden)."""

    def test_silvester_und_neujahr_frei_erster_montag_soll(self):
        """31.12.2027 (Freitag) ist ab Werk frei (silvester_frei), 01.01.2028 Feiertag (Samstag), 03.01.2028 (Montag) wieder Soll."""
        self.assertFalse(regeln.ist_soll_tag(SILVESTER, set(), []))
        self.assertFalse(regeln.ist_soll_tag(NEUJAHR, set(), []))
        self.assertTrue(regeln.ist_soll_tag(date(2028, 1, 3), set(), []))

    def test_neujahr_an_werktag_kein_solltag(self):
        self.assertFalse(regeln.ist_soll_tag(date(2027, 1, 1), set(), []))        # Freitag, Feiertag

    def test_schalttag_ist_faschingsdienstag_mit_vier_stunden(self):
        self.assertTrue(regeln.ist_soll_tag(SCHALTTAG, set(), []))
        self.assertEqual(regeln.tagessoll_min(SCHALTTAG, []), 240)
        self.assertEqual(regeln.tagessoll_min(date(2028, 2, 28), []), 480)

    def test_februar_schaltjahr_21_solltage(self):
        """20 Tage zu 8:00 und der Schalttag als Faschingsdienstag zu 4:00 (fasching_std ab Werk)."""
        s = regeln.summe([], set(), [], date(2028, 2, 1), date(2028, 2, 29), stichtag=date(2100, 1, 1))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (21, 20 * 480 + 240))

    def test_summe_ueber_jahreswechsel(self):
        """27.12.2027 bis 07.01.2028: 10 Werktage ohne Silvester (frei) und 06.01. (Hl. Drei Könige, Bayern ab Werk); Neujahr ist ein Samstag."""
        s = regeln.summe([], set(), [], date(2027, 12, 27), date(2028, 1, 7), stichtag=date(2100, 1, 1))
        self.assertEqual((s["soll_tage"], s["soll_min"]), (8, 8 * 480))

    def test_eigener_freier_tag_kein_soll(self):
        self.assertFalse(regeln.ist_soll_tag(TAG, {TAG}, []))

    def test_teilzeit_abschnitt_ueber_jahreswechsel(self):
        tz = Abschnitt(date(2027, 12, 1), date(2028, 1, 31), 20, "teilzeit", "Mo,Di,Mi,Do,Fr")
        self.assertEqual(regeln.tagessoll_min(SILVESTER, [tz]), 240)
        self.assertEqual(regeln.tagessoll_min(date(2028, 1, 3), [tz]), 240)
        self.assertEqual(regeln.tagessoll_min(date(2028, 2, 1), [tz]), 480)

    def test_elternzeit_null_stunden_kein_soll_aber_elternzeittag(self):
        ez = Abschnitt(date(2028, 2, 1), SCHALTTAG, 0, "elternzeit", "")
        self.assertFalse(regeln.ist_soll_tag(SCHALTTAG, set(), [ez]))
        self.assertTrue(regeln.zaehlt_als_elternzeit(SCHALTTAG, "", set(), [ez]))
        s = regeln.summe([], set(), [ez], date(2028, 2, 1), date(2028, 2, 29), stichtag=date(2100, 1, 1))
        self.assertEqual((s["soll_tage"], s["soll_min"], s["elternzeit_tage"]), (0, 0, 21))

    def test_quote_ohne_ist_ist_none(self):
        self.assertIsNone(regeln.summe([], set(), [], TAG, TAG, stichtag=TAG)["quote"])


# Schreibrouten mit einem gültig aussehenden Körper (Methode, Pfad, Körper); alle müssen am Schutz scheitern, bevor sie etwas tun.
SCHREIBROUTEN = (
    ("PUT", "/api/tag", {"datum": "2027-03-01", "ho": "8:00"}),
    ("POST", "/api/tage", {"tage": [{"datum": "2027-03-01", "ho": "8:00"}]}),
    ("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30}),
    ("POST", "/api/abschnitt", {"von": "2027-03-01", "bis": "2027-03-31", "art": "teilzeit", "wochenstunden": 20}),
    ("POST", "/api/stempel", {"aktion": "start"}),
    ("PUT", "/api/konfig", {"werte": {"wochenstunden": 30}, "weg": "rueckwirkend"}),
    ("POST", "/api/rueckgaengig", {}),
    ("POST", "/api/werkseinstellungen", {}),
    ("POST", "/api/sicherung/wiederherstellen", {"daten": ""}),
    ("POST", "/api/papierkorb/wiederherstellen", {"id": 1}),
    ("POST", "/api/profile/wahl", {"name": "x"}),
    ("PUT", "/api/startwerte", {"ab": "2027-01-01"}),
    ("PUT", "/api/nachweiskopf", {"name": "x"}),
    ("POST", "/api/pruefen/ignorieren", {"datum": "2027-03-01"}),
    ("POST", "/api/jahreswechsel/erledigt", {"jahr": 2027}),
    ("POST", "/api/selbsttest", {}),
)
FREMDE_KOEPFE = (
    ({"Content-Type": "text/plain"}, 415),
    ({"Content-Type": "application/x-www-form-urlencoded"}, 415),
    ({"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}, 403),
    ({"Content-Type": "application/json", "Sec-Fetch-Site": "same-site"}, 403),
    ({"Content-Type": "application/json", "Origin": "https://boese.example"}, 403),
)


class SchutzAllerSchreibrouten(unittest.TestCase):
    """Schreibzugriffe nur mit JSON-Kopf und von der eigenen Seite; nichts gespeichert (db.gen bleibt); Fehler ohne Echo und ohne Interna."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss."""
        cls._stand = konfig.eigener_stand()
        cls._stand.__enter__()
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt den eigenen Stand der Voreinstellungen."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls._stand.__exit__(None, None, None)

    def anfrage(self, methode, pfad, body: bytes, kopf=None):
        """Rohe Anfrage (ab Werk mit JSON-Kopf); Rückgabe Status und Text der Antwort."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=body, headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_fremde_koepfe_abgelehnt_und_nichts_geschrieben(self):
        for methode, pfad, koerper in SCHREIBROUTEN:
            for kopf, status in FREMDE_KOEPFE:
                with self.subTest(pfad=pfad, kopf=kopf):
                    vorher = self.db.gen
                    s, text = self.anfrage(methode, pfad, json.dumps(koerper).encode(), kopf)
                    self.assertEqual(s, status)
                    self.assertEqual(self.db.gen, vorher)
                    self.assertNotIn("Traceback", text)

    def test_eigene_herkunft_mit_port_erlaubt(self):
        s, _ = self.anfrage("PUT", "/api/tag", json.dumps({"datum": "2027-03-04", "ho": "1:00"}).encode(),
                            {"Content-Type": "application/json; charset=utf-8", "Origin": f"http://127.0.0.1:{self.port}"})
        self.assertEqual(s, 200)

    def test_datumsgrenzen_1970_bis_2200(self):
        for datum, ok in (("1969-12-31", False), ("1970-01-01", True), ("2200-12-31", True), ("2201-01-01", False),
                          ("2027-02-29", False), ("2028-02-29", True), ("2027-13-01", False)):
            with self.subTest(datum=datum):
                s, _ = self.anfrage("PUT", "/api/tag", json.dumps({"datum": datum, "ho": "0:30"}).encode())
                self.assertEqual(s == 200, ok, (datum, s))

    def test_null_minuten_tag_speicherbar(self):
        s, _ = self.anfrage("PUT", "/api/tag", json.dumps({"datum": "2027-03-05", "ho": "0:00"}).encode())
        self.assertEqual(s, 200)

    def test_jahrpfade_ausserhalb_der_grenzen_abgelehnt(self):
        for jahr in ("1969", "2201", "0000", "9999"):
            with self.subTest(jahr=jahr):
                s, text = self.anfrage("GET", f"/api/monat/{jahr}/1", None)
                self.assertGreaterEqual(s, 400)
                self.assertLess(s, 500)
                self.assertNotIn(jahr, text.replace('"fehler"', ""))

    def test_ueber_8_mb_abgelehnt(self):
        vorher = self.db.gen
        s, _ = self.anfrage("POST", "/api/tage", b'{"tage": "' + b"x" * (server.MAX_BODY + 1) + b'"}')
        self.assertEqual(s, 413)
        self.assertEqual(self.db.gen, vorher)

    def test_kaputtes_json_400_ohne_interna(self):
        for koerper in (b"{", b"[1,2", b"\xff\xfe", b"null", b"[]", b'"text"'):
            with self.subTest(koerper=koerper):
                s, text = self.anfrage("PUT", "/api/tag", koerper)
                self.assertEqual(s, 400)
                self.assertNotIn("Traceback", text)
                self.assertNotIn("Error", text)

    def test_boese_werte_ohne_echo(self):
        faelle = (
            ("PUT", "/api/tag", {"datum": BOESE, "ho": "8:00"}),
            ("PUT", "/api/tag", {"datum": "2027-03-01", "ho": BOESE}),
            ("PUT", "/api/tag", {"datum": "2027-03-01", "art": BOESE}),
            ("POST", "/api/tage", {"tage": [{"datum": BOESE}]}),
            ("POST", "/api/abschnitt", {"von": BOESE, "bis": "2027-03-31", "art": "teilzeit", "wochenstunden": 20}),
            ("POST", "/api/abschnitt", {"von": "2027-03-01", "bis": "2027-03-31", "art": BOESE, "wochenstunden": 20}),
            ("POST", "/api/stempel", {"aktion": BOESE}),
            ("PUT", "/api/konfig", {"werte": {BOESE: 1}, "weg": "rueckwirkend"}),
            ("PUT", "/api/konfig", {"werte": {"wochenstunden": BOESE}, "weg": "rueckwirkend"}),
            ("PUT", "/api/urlaub", {"jahr": BOESE, "anspruch": 30}),
        )
        for methode, pfad, koerper in faelle:
            with self.subTest(pfad=pfad, koerper=koerper):
                vorher = self.db.gen
                s, text = self.anfrage(methode, pfad, json.dumps(koerper).encode())
                self.assertGreaterEqual(s, 400)
                self.assertLess(s, 500)
                self.assertNotIn("<script>", text)
                self.assertNotIn("alert(1)", text)
                self.assertEqual(self.db.gen, vorher)

    def test_unbekannte_route_404_ohne_echo(self):
        s, text = self.anfrage("POST", "/api/" + BOESE.replace("<", "%3C").replace(">", "%3E"), b"{}")
        self.assertEqual(s, 404)
        self.assertNotIn("alert", text)


if __name__ == "__main__":
    unittest.main()
