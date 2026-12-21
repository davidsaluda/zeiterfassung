# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, exportkuerz (unabhängig vom Team geschrieben): Der Monatsnachweis zählt Urlaub, Angesparten Urlaub
und Gleittage jetzt aus bericht.monat. Geprüft wird, dass er in Grenzfällen dieselben Zahlen wie die App liefert (Jahreswechsel,
Schaltjahr, Feiertag, Teilmonat, Teilzeit, Elternzeit mit Stunden, vor Beginn der Erfassung, Schalter aus, 0 Minuten) und dass die
Route /api/monatsnachweis sicher bleibt. Nur erfundene Tage in Wegwerf-Datenbanken, nie die echte Datenbank."""
import http.client
import json
import tempfile
import threading
import unittest
from datetime import date

import server
from ausgabe import dokument
from daten import konfig
from kern import bericht
from kern.regeln import Abschnitt
from tests.vorlage import SERVER_TAKT, frisch

SCHALTER = "elternzeit_kuerzen"
ZAEHLER = ("urlaub", "angespart", "gleittage")


def ez(von: date, bis: date, stunden: float = 0) -> Abschnitt:
    """Abschnitt Elternzeit (ab Werk 0 Std., mit Stunden = Teilzeit in der Elternzeit)."""
    return Abschnitt(von, bis, stunden, "elternzeit", "")


def nachweis(db, j: int, m: int) -> tuple:
    """(Urlaub, Angespart, Gleittage) aus der Summe des Monatsnachweises."""
    s = dokument.nachweis_daten(db, j, m)["summe"]
    return tuple(s[k] for k in ZAEHLER)


def app(db, j: int, m: int) -> tuple:
    """(Urlaub, Angespart, Gleittage) aus bericht.monat, also wie die Seite Monat der App."""
    s = bericht.monat(db, j, m)["summe"]
    return tuple(s[k] for k in ZAEHLER)


class Grundlage(unittest.TestCase):
    """Schalter „Urlaub bei Elternzeit kürzen“ an, frische Datenbank."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück, schaltet die Kürzung ein und legt eine frische Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.aendern({SCHALTER: True}, "rueckwirkend")
        self.db = frisch()


class JahreswechselSchaltjahr(Grundlage):
    """Elternzeit 01.12.2027 bis 29.02.2028: der Schalttag liegt noch darin, der 01.03.2028 nicht mehr."""

    def setUp(self):
        """Legt zusätzlich die Elternzeit vom 01.12.2027 bis 29.02.2028 an."""
        super().setUp()
        self.db.abschnitt_speichern(ez(date(2027, 12, 1), date(2028, 2, 29)))

    def test_urlaub_am_schalttag_zaehlt_nicht_und_traegt_hinweis(self):
        self.db.tag_setzen(date(2028, 2, 29), 0, 0, "urlaub", "")       # Dienstag, alter Eintrag
        self.assertEqual(nachweis(self.db, 2028, 2), (0, 0, 0))
        self.assertIn(dokument.HINWEIS_ZAEHLT_NICHT.format("Elternzeit (0 Std.)"), dokument.nachweis_daten(self.db, 2028, 2)["tage"][28]["anmerkung"])

    def test_urlaub_am_tag_nach_der_elternzeit_zaehlt(self):
        self.db.tag_setzen(date(2028, 3, 1), 0, 0, "angespart", "")
        self.assertEqual(nachweis(self.db, 2028, 3), (0, 1, 0))
        self.assertNotIn(dokument.HINWEIS_ZAEHLT_NICHT.format("Elternzeit (0 Std.)"), dokument.nachweis_daten(self.db, 2028, 3)["tage"][0]["anmerkung"])

    def test_dezember_vor_dem_jahreswechsel_wie_die_app(self):
        self.db.tag_setzen(date(2027, 12, 1), 0, 0, "gleittag", "")
        self.db.tag_setzen(date(2027, 11, 30), 0, 0, "gleittag", "")    # Tag vor Beginn der Elternzeit zählt
        self.assertEqual(nachweis(self.db, 2027, 12), app(self.db, 2027, 12))
        self.assertEqual(nachweis(self.db, 2027, 11), (0, 0, 1))
        self.assertEqual(nachweis(self.db, 2027, 12), (0, 0, 0))


class Teilmonat(Grundlage):
    """Elternzeit ab 15.03.2027: Tage davor zählen, Tage darin nicht; im selben Monat gemischt."""

    def test_gemischter_monat(self):
        self.db.abschnitt_speichern(ez(date(2027, 3, 15), date(2027, 5, 31)))
        self.db.tag_setzen(date(2027, 3, 12), 0, 0, "urlaub", "")       # Freitag vor Beginn
        self.db.tag_setzen(date(2027, 3, 15), 0, 0, "urlaub", "")       # erster Tag der Elternzeit
        self.assertEqual(nachweis(self.db, 2027, 3), (1, 0, 0))
        self.assertEqual(nachweis(self.db, 2027, 3), app(self.db, 2027, 3))


class Feiertag(Grundlage):
    """Urlaub an Neujahr (Freitag, bundesweit frei) ist kein Werktag: zählt nicht, Hinweis „kein Werktag“."""

    def test_neujahr(self):
        self.db.tag_setzen(date(2027, 1, 1), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2027, 1, 4), 0, 0, "urlaub", "")
        self.assertEqual(nachweis(self.db, 2027, 1), (1, 0, 0))
        tage = dokument.nachweis_daten(self.db, 2027, 1)["tage"]
        self.assertIn(dokument.HINWEIS_KEIN_WERKTAG, tage[0]["anmerkung"])
        self.assertNotIn(dokument.HINWEIS_KEIN_WERKTAG, tage[3]["anmerkung"])


class Abschnitte(Grundlage):
    """Teilzeit und Elternzeit mit Stunden: dort gibt es Soll, also zählt Urlaub wie in der App."""

    def test_teilzeit_wie_die_app(self):
        self.db.abschnitt_speichern(Abschnitt(date(2027, 2, 1), date(2027, 2, 28), 18, "teilzeit", "Mo,Di,Mi"))
        self.db.tag_setzen(date(2027, 2, 1), 0, 0, "urlaub", "")        # Montag, Arbeitstag
        self.db.tag_setzen(date(2027, 2, 4), 0, 0, "gleittag", "")      # Donnerstag, kein Arbeitstag laut Abschnitt
        self.assertEqual(nachweis(self.db, 2027, 2), app(self.db, 2027, 2))
        self.assertEqual(nachweis(self.db, 2027, 2)[0], 1)

    def test_elternzeit_mit_stunden_zaehlt_urlaub(self):
        self.db.abschnitt_speichern(ez(date(2027, 3, 1), date(2027, 5, 31), 20))
        self.db.tag_setzen(date(2027, 4, 12), 0, 0, "urlaub", "")
        self.assertEqual(nachweis(self.db, 2027, 4), (1, 0, 0))
        self.assertNotIn(dokument.HINWEIS_ZAEHLT_NICHT.format("Elternzeit (0 Std.)"), dokument.nachweis_daten(self.db, 2027, 4)["tage"][11]["anmerkung"])


class VorBeginn(Grundlage):
    """Tage vor „Erfassung gültig ab“ zählen im Nachweis weiter nicht (früher eigene Prüfung, jetzt über bericht.monat)."""

    def test_urlaub_vor_beginn_zaehlt_nicht(self):
        self.db.tag_setzen(date(2027, 1, 11), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2027, 1, 13), 0, 0, "angespart", "")
        self.db.startwerte_setzen({"ab": "2027-01-12", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.assertEqual(nachweis(self.db, 2027, 1), (0, 1, 0))
        self.assertEqual(dokument.nachweis_daten(self.db, 2027, 1)["tage"][10]["anmerkung"], bericht.VOR_BEGINN)


class SchalterAus(Grundlage):
    """Ohne Kürzung bleibt die Zählregel Werktag: alte Urlaubstage in der Elternzeit zählen trotzdem nicht, wie in der App."""

    def test_alte_tage_zaehlen_auch_ohne_schalter_nicht(self):
        konfig.zuruecksetzen()
        self.db.abschnitt_speichern(ez(date(2027, 3, 1), date(2027, 5, 31)))
        self.db.tag_setzen(date(2027, 4, 12), 0, 0, "urlaub", "")
        self.assertEqual(nachweis(self.db, 2027, 4), app(self.db, 2027, 4))
        self.assertEqual(nachweis(self.db, 2027, 4), (0, 0, 0))


class NullMinuten(Grundlage):
    """Monat ganz in der Elternzeit mit nur alten Einträgen: Stunden 0, keine Urlaubssumme, Freizeitausgleich zählt nicht."""

    def test_nur_nullen(self):
        self.db.abschnitt_speichern(ez(date(2027, 3, 1), date(2027, 5, 31)))
        self.db.tag_setzen(date(2027, 4, 13), 0, 0, "freizeit", "")
        s = dokument.nachweis_daten(self.db, 2027, 4)["summe"]
        self.assertEqual((s["stunden"], s["urlaub"], s["angespart"], s["gleittage"], s["freizeit"]), ("00:00", 0, 0, 0, 0))


class Route(unittest.TestCase):
    """GET /api/monatsnachweis über HTTP: getrennte Summe, Hinweis, Fehler ohne Echo, kein Schreiben."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und startet einen Server mit leerer Datenbank."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        konfig.aendern({SCHALTER: True}, "rueckwirkend")
        self.db.abschnitt_speichern(ez(date(2027, 3, 1), date(2027, 5, 31)))
        self.db.tag_setzen(date(2027, 1, 11), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2027, 1, 12), 0, 0, "angespart", "")
        self.db.tag_setzen(date(2027, 4, 12), 0, 0, "urlaub", "")

    def anfrage(self, methode, pfad, kopf=None) -> tuple:
        """(Status, Körper als Bytes)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def test_januar_getrennte_summen(self):
        s, b = self.anfrage("GET", "/api/monatsnachweis/2027/1")
        self.assertEqual(s, 200)
        summe = json.loads(b)["summe"]
        self.assertEqual((summe["urlaub"], summe["angespart"]), (1, 1))

    def test_april_alter_urlaub_mit_hinweis(self):
        d = json.loads(self.anfrage("GET", "/api/monatsnachweis/2027/4")[1])
        self.assertEqual(d["summe"]["urlaub"], 0)
        self.assertIn(dokument.HINWEIS_ZAEHLT_NICHT.format("Elternzeit (0 Std.)"), d["tage"][11]["anmerkung"])

    def test_falscher_monat_ohne_echo(self):
        for pfad in ("/api/monatsnachweis/2027/13", "/api/monatsnachweis/2027/0.pdf", "/api/monatsnachweis/1969/4.docx"):
            s, b = self.anfrage("GET", pfad)
            self.assertIn(s, (400, 404), pfad)
            self.assertNotIn(b"Traceback", b)
            self.assertNotIn(b"1969", b)

    def test_schreiben_ohne_json_kopf_abgelehnt(self):
        s, _ = self.anfrage("POST", "/api/monatsnachweis/2027/4", {"Content-Type": "text/plain"})
        self.assertGreaterEqual(s, 400)

    def test_fremde_seite_abgelehnt(self):
        s, _ = self.anfrage("POST", "/api/monatsnachweis/2027/4", {"Content-Type": "application/json", "Origin": "https://fremd.example",
                                                                   "Sec-Fetch-Site": "cross-site"})
        self.assertGreaterEqual(s, 400)


if __name__ == "__main__":
    unittest.main()
