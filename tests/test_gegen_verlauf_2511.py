# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Gleitzeit-Verlauf mit Zeitraum (Wunsch vom 25.11.2026, Zweig verlauf-2511), unabhängig vom bauenden Team geschrieben:
woche.verlauf/verlauf_kappungen mit von/bis, Route GET /api/gleitzeit/verlauf?von=&bis= und die Zeiträume der Karten (gzZeitraum).
Erwartete Werte von Hand gerechnet (Voreinstellungen: 40 h Mo–Fr = 480 je Tag, Bayern); nur Wegwerf-Datenbanken im Temp-Ordner."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from unittest import mock

from daten import konfig
from daten.db import Db
from kern import woche
from kern.regeln import Abschnitt
from routen import routen_bericht
import server

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_ui_zeit import STUBS, node  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER  # noqa: E402


def frisch():
    """Leere Wegwerf-Datenbank im Temp-Ordner (nie die echte)."""
    return Db(os.path.join(tempfile.mkdtemp(), "g.db"))


def zeitraum(db, von, bis, heute):
    """woche.verlauf mit von/bis als Paare (Datum, Stand in Minuten)."""
    return [(p["datum"], p["saldo_min"]) for p in woche.verlauf(db, heute=heute, von=von, bis=bis)]


class VerlaufGrenzfaelle(unittest.TestCase):
    """woche.verlauf mit von/bis: Feiertage, Elternzeit, 0 Minuten, ein einzelner Tag, Grenze täglich/wöchentlich."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine frische Datenbank an."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        self.db = frisch()

    def test_ostern_feiertage_ohne_soll(self):
        """Eintrag Mo 30.03.2026 HO 8:00; Karfreitag 03.04. und Ostermontag 06.04. ohne Soll: Stand bleibt dort stehen."""
        self.db.tag_setzen(date(2026, 3, 30), 480, 0, "", "")
        self.assertEqual(zeitraum(self.db, date(2026, 3, 30), date(2026, 4, 7), date(2026, 4, 20)),
                         [("2026-03-30", 0), ("2026-03-31", -480), ("2026-04-01", -960), ("2026-04-02", -1440), ("2026-04-03", -1440),
                          ("2026-04-04", -1440), ("2026-04-05", -1440), ("2026-04-06", -1440), ("2026-04-07", -1920)])

    def test_elternzeit_aendert_den_stand_nicht(self):
        """Elternzeit (0 h) ab Di 03.06.2025: kein Soll, der Stand bleibt bei 0."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        self.db.abschnitt_speichern(Abschnitt(date(2025, 6, 3), date(2025, 6, 30), 0.0, "elternzeit", ""))
        self.assertEqual(zeitraum(self.db, date(2025, 6, 2), date(2025, 6, 6), date(2025, 6, 20)),
                         [("2025-06-02", 0), ("2025-06-03", 0), ("2025-06-04", 0), ("2025-06-05", 0), ("2025-06-06", 0)])

    def test_null_minuten_jeder_punkt_wie_konto(self):
        """Ein Tag mit 0 Minuten mitten im Zeitraum: jeder Punkt ist genau woche.konto am selben Tag (keine eigene Rechnung im Verlauf)."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        self.db.tag_setzen(date(2025, 6, 4), 0, 0, "", "")
        for d, stand in zeitraum(self.db, date(2025, 6, 2), date(2025, 6, 8), date(2025, 6, 20)):
            with self.subTest(d=d):
                self.assertEqual(stand, woche.konto(self.db, date.fromisoformat(d)))

    def test_von_gleich_bis_gleich_heute_ein_punkt(self):
        """Zeitraum aus einem Tag, der heute ist: genau ein Punkt."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        self.assertEqual(zeitraum(self.db, date(2025, 6, 4), date(2025, 6, 4), date(2025, 6, 4)), [("2025-06-04", -960)])

    def test_bis_gestern_vor_heute_endet_bei_bis(self):
        """bis vor heute: letzter Punkt ist bis, nicht heute."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        self.assertEqual(zeitraum(self.db, date(2025, 6, 2), date(2025, 6, 3), date(2025, 6, 20))[-1], ("2025-06-03", -480))

    def test_grenze_taeglich_bei_99_tagen(self):
        """bis − von = 99 Tage: ein Punkt je Tag (100 Punkte); = 100 Tage: je Sonntag plus letzter Tag."""
        self.db.tag_setzen(date(2025, 1, 6), 480, 0, "", "")
        von, heute = date(2025, 1, 6), date(2025, 12, 1)
        taeglich = zeitraum(self.db, von, von + timedelta(days=woche.VERLAUF_TAEGLICH_TAGE - 1), heute)
        self.assertEqual(len(taeglich), woche.VERLAUF_TAEGLICH_TAGE)
        grob = zeitraum(self.db, von, von + timedelta(days=woche.VERLAUF_TAEGLICH_TAGE), heute)
        self.assertTrue(all(date.fromisoformat(d).weekday() == 6 for d, _ in grob[:-1]), grob)
        self.assertEqual(grob[-1][0], (von + timedelta(days=woche.VERLAUF_TAEGLICH_TAGE)).isoformat())


class VerlaufKappungJahreswechsel(unittest.TestCase):
    """Kappung am Stichtag 31.12.: Zeitraum über den Jahreswechsel zeigt den Sprung, das Folgejahr kennt die Kappung nicht."""

    def setUp(self):
        """Schaltet die Kappung zum 31.12. ab 2027 ein und legt die letzte Woche 2027 mit 8 Stunden HO je Tag an."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        konfig.setzen({"gleitzeit_kappung": "an", "kappung_stichtag": "12-31", "kappung_ab_jahr": 2027})
        self.db = frisch()
        d = date(2027, 12, 27)                                  # Mo bis Fr HO 8:00, Saldo 0
        while d <= date(2027, 12, 31):
            self.db.tag_setzen(d, 480, 0, "", "")
            d += timedelta(days=1)
        self.db.startkonto_setzen("gleitzeit", 3450)
        self.heute = date(2028, 1, 10)

    def test_sprung_am_31_12(self):
        """30.12. 57:30, 31.12. vor der Kappung 57:30 und danach 50:00, Sa 01.01. (Neujahr) und So 02.01. 50:00, Mo 03.01. ohne Eintrag −8:00."""
        self.assertEqual(zeitraum(self.db, date(2027, 12, 30), date(2028, 1, 3), self.heute),
                         [("2027-12-30", 3450), ("2027-12-31", 3450), ("2027-12-31", 3000), ("2028-01-01", 3000), ("2028-01-02", 3000), ("2028-01-03", 2520)])

    def test_kappungen_nur_im_zeitraum(self):
        """Über den Jahreswechsel eine Kappung (31.12.2027); das Jahr 2028 und ein Zeitraum ab 01.01.2028 keine."""
        self.assertEqual([k["datum"] for k in woche.verlauf_kappungen(self.db, heute=self.heute, von=date(2027, 12, 30), bis=date(2028, 1, 3))], ["2027-12-31"])
        self.assertEqual(woche.verlauf_kappungen(self.db, 2028, self.heute), [])
        self.assertEqual(woche.verlauf_kappungen(self.db, heute=self.heute, von=date(2028, 1, 1), bis=date(2028, 1, 9)), [])
        self.assertEqual([k["datum"] for k in woche.verlauf_kappungen(self.db, 2027, self.heute)], ["2027-12-31"])


class Heute(date):
    """date mit festem heute (Mittwoch, 04.06.2025)."""

    @classmethod
    def today(cls):
        """Mittwoch, 04.06.2025."""
        return date(2025, 6, 4)


class VerlaufRouteSicherheit(unittest.TestCase):
    """GET /api/gleitzeit/verlauf?von=&bis=: nur GET, Fehler ohne Echo, Grenzen 1970–2200, nicht zwischengespeichert, alte Route weg."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank und setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        konfig.zuruecksetzen()
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def anfrage(self, methode, pfad, kopf=None, rumpf=None):
        """Anfrage an den Dienst; Rückgabe (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request(methode, pfad, body=rumpf, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_schreibende_methoden_liefern_keine_daten(self):
        """POST, PUT, DELETE (auch mit JSON-Kopf, fremde Herkunft) auf die Route: kein 200 und keine Punkte."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        for m in ("POST", "PUT", "DELETE"):
            for kopf in ({}, {"Content-Type": "application/json", "Origin": "http://fremd.example"}):
                with self.subTest(m=m, kopf=kopf):
                    s, text = self.anfrage(m, "/api/gleitzeit/verlauf?von=2025-06-02&bis=2025-06-03", kopf, "{}")
                    self.assertGreaterEqual(s, 400)
                    self.assertNotIn("saldo_min", text)

    def test_alte_saldo_route_entfallen(self):
        """GET /api/gleitzeit/saldo gibt es nicht mehr: 404, keine Punkte."""
        s, text = self.anfrage("GET", "/api/gleitzeit/saldo?von=2025-06-02&bis=2025-06-03")
        self.assertEqual(s, 404)
        self.assertNotIn("punkte", text)

    def test_fehler_ohne_echo_und_kurz(self):
        """Lange und feindliche Eingaben: 400, Meldung ist eine der festen Meldungen, nichts aus der Eingabe."""
        feste = {routen_bericht.VERLAUF_DATUM_FEHLER.format("von"), routen_bericht.VERLAUF_DATUM_FEHLER.format("bis"),
                 routen_bericht.VERLAUF_REIHENFOLGE_FEHLER, routen_bericht.VERLAUF_LAENGE_FEHLER}
        for q in ("von=" + "9" * 3000 + "&bis=2025-06-02", "von=2025-06-02&bis=2025-06-02<img>", "von=2025-13-01&bis=2025-13-02",
                  "von=2025-06-02&bis=2025-06-02%0d%0aX:1", "von=0000-01-01&bis=0000-01-02", "von=2025-06-02&bis=9999-12-31",
                  "von=2025-02-30&bis=2025-03-01", "von=2025-02-01&bis=2025-02-30"):
            with self.subTest(q=q[:40]):
                s, text = self.anfrage("GET", "/api/gleitzeit/verlauf?" + q)
                self.assertEqual(s, 400)
                fehler = json.loads(text)["fehler"]
                self.assertLess(len(fehler), 200)
                self.assertNotIn("<img>", fehler)
                self.assertNotIn("999", fehler)
                self.assertNotIn("%0d", fehler.lower())
                self.assertNotIn("-30", fehler)
                self.assertIn(fehler, feste)                # auch unmögliche Daten (30. Februar, 13. Monat) ohne Echo, wie /api/suche (Endprüfung 26.11.2026)

    def test_grenzen_1970_und_2200_erlaubt(self):
        """Erster und letzter zulässiger Zeitraum: 200 mit leeren Punkten (nichts erfasst)."""
        for q in ("von=1970-01-01&bis=1970-01-10", "von=2200-12-22&bis=2200-12-31"):
            with self.subTest(q=q):
                s, text = self.anfrage("GET", "/api/gleitzeit/verlauf?" + q)
                self.assertEqual(s, 200, text)
                self.assertEqual(json.loads(text)["punkte"], [])

    def test_nicht_zwischengespeichert(self):
        """Gleiche Abfrage vor und nach einer Änderung und eine andere Abfrage: jeweils frische Antwort."""
        with mock.patch.object(routen_bericht, "date", Heute):
            erst = json.loads(self.anfrage("GET", "/api/gleitzeit/verlauf?von=2025-06-02&bis=2025-06-04")[1])
            self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
            danach = json.loads(self.anfrage("GET", "/api/gleitzeit/verlauf?von=2025-06-02&bis=2025-06-04")[1])
            anders = json.loads(self.anfrage("GET", "/api/gleitzeit/verlauf?von=2025-06-03&bis=2025-06-04")[1])
        self.assertEqual(erst["punkte"], [])
        self.assertEqual(danach["punkte"], [{"datum": "2025-06-02", "saldo_min": 0}, {"datum": "2025-06-03", "saldo_min": -480}, {"datum": "2025-06-04", "saldo_min": -960}])
        self.assertEqual((anders["von"], [p["datum"] for p in anders["punkte"]]), ("2025-06-03", ["2025-06-03", "2025-06-04"]))

    def test_nie_zukunft_auch_bei_bis_morgen(self):
        """Heute 04.06.2025, bis 05.06.: kein Punkt nach heute."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        with mock.patch.object(routen_bericht, "date", Heute):
            r = json.loads(self.anfrage("GET", "/api/gleitzeit/verlauf?von=2025-06-02&bis=2025-06-05")[1])
        self.assertTrue(all(p["datum"] <= "2025-06-04" for p in r["punkte"]), r)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class KartenZeitraum(unittest.TestCase):
    """gzZeitraum der Oberfläche passt zur Route (höchstens VERLAUF_TAEGLICH_TAGE − 1 Tage) und rechnet über Sommerzeit-Wechsel richtig."""

    def zeitraeume(self, aufrufe):
        """Liste von [art, d, heute] → Liste der Zeiträume [von, bis] aus gzZeitraum (ein node-Lauf)."""
        return node("bausteine/gleitzeit_verlauf.js", "[" + ",".join(f"gzZeitraum({json.dumps(a)}, {json.dumps(d)}, {json.dumps(h)})" for a, d, h in aufrufe) + "]",
                    vorher=STUBS + ZEIT_HELFER)

    def test_jeder_zeitraum_passt_zur_route(self):
        """Alle Tage 2027 und 2028 (Schaltjahr), heute weit danach: Länge unter dem Limit der Route, Woche genau 21 Tage, Tag genau 10 Tage."""
        tage = [date(2027, 1, 1) + timedelta(days=i) for i in range(0, 731, 3)]
        laengen = {"tag": 10, "woche": 21}
        for art in ("tag", "woche", "monat"):
            with self.subTest(art=art):
                for (von, bis), d in zip(self.zeitraeume([(art, d.isoformat(), "2030-01-01") for d in tage]), tage):
                    dauer = (date.fromisoformat(bis) - date.fromisoformat(von)).days
                    self.assertLess(dauer, woche.VERLAUF_TAEGLICH_TAGE, (art, d))
                    if art in laengen:
                        self.assertEqual(dauer + 1, laengen[art], (art, d))

    def test_sommerzeit_wechsel(self):
        """Ende Sommerzeit So 25.10.2026, Beginn So 28.03.2027: kein Tag zu viel oder zu wenig."""
        self.assertEqual(self.zeitraeume([("tag", "2026-10-27", "2026-11-25"), ("tag", "2027-03-30", "2027-04-30"),
                                          ("woche", "2026-10-28", "2026-11-25"), ("woche", "2027-04-01", "2027-04-30")]),
                         [["2026-10-18", "2026-10-27"], ["2027-03-21", "2027-03-30"], ["2026-10-12", "2026-11-01"], ["2027-03-15", "2027-04-04"]])

    def test_heute_kappt_bis(self):
        """Gezeigter Tag = heute: bis ist heute (nie Zukunft), auch Woche und Monat."""
        self.assertEqual(self.zeitraeume([("tag", "2026-11-25", "2026-11-25"), ("woche", "2026-11-25", "2026-11-25"), ("monat", "2026-11-25", "2026-11-25")]),
                         [["2026-11-16", "2026-11-25"], ["2026-11-09", "2026-11-25"], ["2026-09-01", "2026-11-25"]])


if __name__ == "__main__":
    unittest.main()
