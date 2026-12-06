# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gleitzeit-Verlauf (funktionen.md 11, woche.verlauf): Stand des Gleitzeit-Kontos je Sonntag des Jahres, im laufenden Jahr dazu heute,
in einem vergangenen Jahr der 31.12. Erwartete Werte von Hand gerechnet (Voreinstellungen: 40 h Mo–Fr = 480 je Tag, Bayern)."""
import http.client
import json
import os
import tempfile
import threading
import unittest
from datetime import date, timedelta

from daten import konfig
import pruefdaten
from kern import regeln, woche
from kern.regeln import Abschnitt
from daten.db import Db
import server


def frisch():
    """Leere Wegwerf-Datenbank im Temp-Ordner (nie die echte)."""
    return Db(os.path.join(tempfile.mkdtemp(), "v.db"))


def punkte(db, jahr, heute):
    """Verlauf als Paare (Datum, Stand in Minuten)."""
    return [(p["datum"], p["saldo_min"]) for p in woche.verlauf(db, jahr, heute)]


class GleitzeitVerlauf(unittest.TestCase):
    """Prüft den Gleitzeit-Verlauf eines Jahres an Feiertagen, über den Jahreswechsel, im Schaltjahr, ohne Einträge und mit Beginn mitten im
    Jahr."""
    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_letzter_punkt_ist_heute_wie_konto(self):
        """Erster Eintrag Mo 02.06.2025 (HO 8:00), heute Fr 20.06.2025 (09.06. Pfingstmontag, 19.06. Fronleichnam):
        So 08.06.: 480 − 5 × 480 = −1920; So 15.06.: − 4 × 480 = −3840; heute: − 4 × 480 = −5760, gleich woche.konto(heute)."""
        db = frisch()
        db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        heute = date(2025, 6, 20)
        self.assertEqual(punkte(db, 2025, heute), [("2025-06-08", -1920), ("2025-06-15", -3840), ("2025-06-20", -5760)])
        self.assertEqual(punkte(db, 2025, heute)[-1][1], woche.konto(db, heute))

    def test_sonntag_03_01_2027_gehoert_zu_2027(self):
        """Eintrag Mo 28.12.2026 (HO 8:00), heute So 10.01.2027. 2026 (vergangen) endet am 31.12.: 0 − 480 (29.) − 480 (30.), 31.12. frei = −960.
        2027: So 03.01. (Fr 01.01. Neujahr) −960; So 10.01.: 04., 05., 07., 08. (06.01. Feiertag) = −960 − 1920 = −2880; heute ist Sonntag, kein Doppel."""
        db = frisch()
        db.tag_setzen(date(2026, 12, 28), 480, 0, "", "")
        heute = date(2027, 1, 10)
        self.assertEqual(punkte(db, 2026, heute), [("2026-12-31", -960)])
        self.assertEqual(punkte(db, 2027, heute), [("2027-01-03", -960), ("2027-01-10", -2880)])

    def test_schaltjahr_29_februar(self):
        """Eintrag Mo 28.02.2028 (HO 8:00), Di 29.02.2028 Faschingsdienstag (Soll 4:00): heute 29.02. → −240;
        heute So 05.03.: −240 − 3 × 480 (01.–03.03.) = −1680."""
        db = frisch()
        db.tag_setzen(date(2028, 2, 28), 480, 0, "", "")
        self.assertEqual(punkte(db, 2028, date(2028, 2, 29)), [("2028-02-29", -240)])
        self.assertEqual(punkte(db, 2028, date(2028, 3, 5)), [("2028-03-05", -1680)])

    def test_jahr_ohne_eintraege_leer(self):
        """Ohne Einträge und ohne ab, ein Jahr vor dem Beginn und ein Jahr nach heute: keine Punkte."""
        self.assertEqual(punkte(frisch(), 2025, date(2025, 6, 20)), [])
        db = frisch()
        db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        self.assertEqual(punkte(db, 2024, date(2025, 6, 20)), [])
        self.assertEqual(punkte(db, 2026, date(2025, 6, 20)), [])

    def test_ab_mitten_im_jahr(self):
        """Datensatz B (ab Mo 16.06.2025, Gleitzeit +12:30): erster Punkt So 22.06. = 750 + 30 = 780, So 29.06. = 780 (R6 Beispiel 3);
        kein Punkt vor ab (auch nicht für den Eintrag 12.06.), das Konto davor ist der Startwert. Vergangenes Jahr: letzter Punkt 31.12."""
        db = frisch()
        pruefdaten.befuellen_b(db)
        p = punkte(db, 2025, date(2026, 2, 1))
        self.assertEqual(p[:2], [("2025-06-22", 780), ("2025-06-29", 780)])
        self.assertEqual(p[-1], ("2025-12-31", woche.konto(db, date(2025, 12, 31))))
        self.assertEqual(woche.konto(db, date(2025, 6, 8)), 750)

    def test_teilzeit_je_tag_und_krank_im_dienst(self):
        """B: KW 36 mit Teilzeit je Tag (Mo 480, Di 360, Mi 240; Mi 03.09. Krank im Dienst HO 60 + 180 aufgefüllt): Saldo +20,
        also Punkt 07.09. = Punkt 31.08. + 20. KW 26 (25.06. Krank im Dienst, Büro 120 + 360 aufgefüllt): 29.06. = 22.06. + 0 (ohne Auffüllen −360)."""
        db = frisch()
        pruefdaten.befuellen_b(db)
        p = dict(punkte(db, 2025, date(2026, 2, 1)))
        self.assertEqual(p["2025-09-07"] - p["2025-08-31"], 20)
        self.assertEqual(p["2025-06-29"] - p["2025-06-22"], 0)


def zeitraum(db, von, bis, heute):
    """Verlauf eines Zeitraums (woche.verlauf mit von/bis) als Paare (Datum, Stand in Minuten)."""
    return [(p["datum"], p["saldo_min"]) for p in woche.verlauf(db, heute=heute, von=von, bis=bis)]


class VerlaufZeitraum(unittest.TestCase):
    """woche.verlauf mit von/bis (Karten „Gleitzeit-Verlauf“ der Seiten Tag, Woche, Monat; Wunsch vom 25.11.2026): bis VERLAUF_TAEGLICH_TAGE Tage
    der Stand des Kontos an jedem Tag, nie vor dem Beginn und nie nach heute. Werte von Hand gerechnet (40 h Mo–Fr = 480 je Tag, Bayern)."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine frische Datenbank an."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        self.db = frisch()

    def test_jeder_tag_ein_punkt(self):
        """Eintrag Mo 02.06.2025 HO 8:00, Zeitraum Mo 02.06. bis So 08.06.: 0, dann je Arbeitstag −480, Wochenende ohne Änderung."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        self.assertEqual(zeitraum(self.db, date(2025, 6, 2), date(2025, 6, 8), date(2025, 6, 20)),
                         [("2025-06-02", 0), ("2025-06-03", -480), ("2025-06-04", -960), ("2025-06-05", -1440), ("2025-06-06", -1920),
                          ("2025-06-07", -1920), ("2025-06-08", -1920)])

    def test_nie_nach_heute(self):
        """Zeitraum bis 08.06., heute Mi 04.06.: letzter Punkt heute, gleich woche.konto(heute)."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        p = zeitraum(self.db, date(2025, 6, 2), date(2025, 6, 8), date(2025, 6, 4))
        self.assertEqual(p[-1], ("2025-06-04", -960))
        self.assertEqual(p[-1][1], woche.konto(self.db, date(2025, 6, 4)))

    def test_zeitraum_vor_beginn(self):
        """Beginn 02.06.2025: Ein Zeitraum ab 20.05. beginnt erst am 02.06.; ganz davor oder ganz nach heute leer."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        heute = date(2025, 6, 20)
        self.assertEqual(zeitraum(self.db, date(2025, 5, 20), date(2025, 6, 3), heute), [("2025-06-02", 0), ("2025-06-03", -480)])
        self.assertEqual(zeitraum(self.db, date(2025, 5, 1), date(2025, 5, 31), heute), [])
        self.assertEqual(zeitraum(self.db, date(2025, 6, 21), date(2025, 6, 30), heute), [])

    def test_jahreswechsel(self):
        """Eintrag Mo 28.12.2026 HO 8:00, Zeitraum bis So 03.01.2027: 31.12. und Neujahr frei, Sa/So ohne Änderung."""
        self.db.tag_setzen(date(2026, 12, 28), 480, 0, "", "")
        self.assertEqual(zeitraum(self.db, date(2026, 12, 28), date(2027, 1, 3), date(2027, 1, 10)),
                         [("2026-12-28", 0), ("2026-12-29", -480), ("2026-12-30", -960), ("2026-12-31", -960), ("2027-01-01", -960),
                          ("2027-01-02", -960), ("2027-01-03", -960)])

    def test_schaltjahr(self):
        """Eintrag Mo 28.02.2028 HO 8:00, Di 29.02. Faschingsdienstag (Soll 4:00), Mi 01.03. Soll 8:00."""
        self.db.tag_setzen(date(2028, 2, 28), 480, 0, "", "")
        self.assertEqual(zeitraum(self.db, date(2028, 2, 27), date(2028, 3, 1), date(2028, 3, 5)),
                         [("2028-02-28", 0), ("2028-02-29", -240), ("2028-03-01", -720)])

    def test_teilzeit_und_krank_im_dienst(self):
        """Teilzeit 20 h (4:00 je Tag) ab Di 03.06.2025; Mi 04.06. Krank im Dienst Büro 1:00, aufgefüllt auf 4:00: Stand 0, −240, −240."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        self.db.abschnitt_speichern(Abschnitt(date(2025, 6, 3), date(2025, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        self.db.tag_setzen(date(2025, 6, 4), 0, 60, regeln.KRANK_IM_DIENST, "")
        self.assertEqual(zeitraum(self.db, date(2025, 6, 2), date(2025, 6, 4), date(2025, 6, 4)), [("2025-06-02", 0), ("2025-06-03", -240), ("2025-06-04", -240)])

    def test_leer(self):
        """Ohne Einträge und ohne ab: keine Punkte."""
        self.assertEqual(zeitraum(self.db, date(2025, 6, 1), date(2025, 6, 10), date(2025, 6, 20)), [])

    def test_mehr_als_taeglich_wie_jahr(self):
        """Über VERLAUF_TAEGLICH_TAGE Tage: Punkte je Sonntag und am letzten Tag wie das Jahr (Seite Jahr, Jahres-PDF)."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        heute = date(2026, 2, 1)
        self.assertEqual(woche.verlauf(self.db, heute=heute, von=date(2025, 1, 1), bis=date(2025, 12, 31)), woche.verlauf(self.db, 2025, heute))


class GleitzeitVerlaufRoute(unittest.TestCase):
    """GET /api/gleitzeit/verlauf/<J> (funktionen.md 11): {jahr, punkte, plus_min, minus_min}; Grenzen aus den Regeln von heute
    (zutun_saldo_grenze, zutun_saldo_minus, 0 = kein Hinweis und keine Grenzlinie), Punkte wie woche.verlauf. Je Test ein Dienst mit leerer Datenbank im Temp-Ordner."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank und setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        konfig.zuruecksetzen()
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def js(self, pfad):
        """GET-Anfrage an den Dienst; Rückgabe (Status, Antwort als Objekt)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request("GET", pfad)
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def gut(self, pfad) -> dict:
        """Wie js, erwartet aber 200 und gibt nur die Antwort zurück."""
        status, antwort = self.js(pfad)
        self.assertEqual(status, 200, antwort)
        return antwort

    def test_form_und_grenzen_ab_werk(self):
        """Ab Werk Plus 40 h und Minus 40 h: beide 2400 Minuten; ohne Einträge keine Punkte und keine Kappungen (seit 23.11.2026)."""
        self.assertEqual(self.gut("/api/gleitzeit/verlauf/2025"), {"jahr": 2025, "von": "2025-01-01", "bis": "2025-12-31", "punkte": [], "plus_min": 2400, "minus_min": 2400, "kappungen": []})

    def test_eigene_minus_grenze(self):
        """Plus 30 h, Minus 10 h: 1800 und 600 Minuten."""
        konfig.aendern({"zutun_saldo_grenze": 30, "zutun_saldo_minus": 10}, "rueckwirkend")
        r = self.gut("/api/gleitzeit/verlauf/2025")
        self.assertEqual((r["plus_min"], r["minus_min"]), (1800, 600))

    def test_grenze_0_aus(self):
        """Plus 0 und Minus 0: keine Grenzen (0 Minuten, die Karte zeichnet dann keine Linie)."""
        konfig.aendern({"zutun_saldo_grenze": 0, "zutun_saldo_minus": 0}, "rueckwirkend")
        r = self.gut("/api/gleitzeit/verlauf/2025")
        self.assertEqual((r["plus_min"], r["minus_min"]), (0, 0))

    def test_punkte_wie_woche_verlauf(self):
        """Vergangenes Jahr 2025 mit einem Eintrag: die Punkte der Route sind genau woche.verlauf (letzter Punkt 31.12.)."""
        self.db.tag_setzen(date(2025, 12, 1), 480, 0, "", "")
        r = self.gut("/api/gleitzeit/verlauf/2025")
        self.assertEqual(r["punkte"], woche.verlauf(self.db, 2025))
        self.assertEqual(r["punkte"][-1]["datum"], "2025-12-31")

    def test_jahr_ausserhalb_abgelehnt(self):
        """Jahr 1969 und 2201: 400 (Jahresprüfung des Servers)."""
        for j in (1969, 2201):
            self.assertEqual(self.js(f"/api/gleitzeit/verlauf/{j}")[0], 400)


    def test_zeitraum_route(self):
        """GET /api/gleitzeit/verlauf?von=…&bis=…: Punkte wie woche.verlauf mit von/bis, dazu von, bis, Grenzen und Kappungen."""
        self.db.tag_setzen(date(2025, 6, 2), 540, 0, "", "")
        r = self.gut("/api/gleitzeit/verlauf?von=2025-06-02&bis=2025-06-03")
        self.assertEqual(r, {"von": "2025-06-02", "bis": "2025-06-03", "punkte": [{"datum": "2025-06-02", "saldo_min": 60}, {"datum": "2025-06-03", "saldo_min": -420}],
                             "plus_min": 2400, "minus_min": 2400, "kappungen": []})

    def test_zeitraum_route_bis_heute(self):
        """Der letzte Punkt ist heute (Mittwoch 04.06.2025, fest), auch wenn bis später liegt."""
        from unittest import mock
        from routen import routen_bericht

        class Heute(date):
            """date mit festem heute."""
            @classmethod
            def today(cls):
                """Mittwoch, 04.06.2025."""
                return date(2025, 6, 4)
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        with mock.patch.object(routen_bericht, "date", Heute):
            r = self.gut("/api/gleitzeit/verlauf?von=2025-06-02&bis=2025-06-08")
        self.assertEqual(r["punkte"][-1], {"datum": "2025-06-04", "saldo_min": -960})

    def test_zeitraum_route_fehler(self):
        """Fehlendes oder falsches Datum, Jahr außerhalb 1970–2200, von nach bis, mehr als VERLAUF_TAEGLICH_TAGE Tage: 400 mit Meldung."""
        for q in ("", "?von=2025-06-02", "?von=x&bis=2025-06-02", "?von=1969-12-31&bis=1970-01-01", "?von=2025-06-03&bis=2025-06-02",
                  f"?von=2025-01-01&bis={date(2025, 1, 1) + timedelta(days=woche.VERLAUF_TAEGLICH_TAGE)}"):
            status, antwort = self.js("/api/gleitzeit/verlauf" + q)
            self.assertEqual(status, 400, q)
            self.assertTrue(antwort["fehler"], q)
        self.gut(f"/api/gleitzeit/verlauf?von=2025-01-01&bis={date(2025, 1, 1) + timedelta(days=woche.VERLAUF_TAEGLICH_TAGE - 1)}")


class SaldoGrenzen(unittest.TestCase):
    """woche.saldo_grenzen: Plus- und Minus-Grenze des Gleitzeit-Kontos in Minuten aus den Regeln eines Tages."""

    def test_null_kein_hinweis(self):
        """Seit 23.11.2026: 0 heißt kein Hinweis in dieser Richtung (alte Regeln mit Minus 0 stellt konfig._saldo_minus_alt beim Laden um)."""
        self.assertEqual(woche.saldo_grenzen({"zutun_saldo_grenze": 40, "zutun_saldo_minus": 0}), (2400, 0))
        self.assertEqual(woche.saldo_grenzen({"zutun_saldo_grenze": 0, "zutun_saldo_minus": 10}), (0, 600))
        self.assertEqual(woche.saldo_grenzen({"zutun_saldo_grenze": 0, "zutun_saldo_minus": 0}), (0, 0))

    def test_eigene_minus(self):
        self.assertEqual(woche.saldo_grenzen({"zutun_saldo_grenze": 1, "zutun_saldo_minus": 999}), (60, 59940))

    def test_alte_regeln_ohne_schluessel(self):
        """Regeln ohne zutun_saldo_minus rechnen symmetrisch."""
        self.assertEqual(woche.saldo_grenzen({"zutun_saldo_grenze": 40}), (2400, 2400))


if __name__ == "__main__":
    unittest.main()
