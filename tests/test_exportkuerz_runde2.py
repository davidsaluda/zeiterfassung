# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, exportkuerz Runde 2: Alte Einträge, die nicht zählen (Elternzeit ohne Stunden, kein Werktag), kommen nicht als
Termin in den Kalender (.ics) und tragen in den CSV-Exporten den Hinweis „Zählt nicht: …“ in der letzten Spalte „hinweis“ (nur wenn ein
Tag ihn hat); der Monatsnachweis nennt den Angesparten Urlaub bei seinem Namen. Nur erfundene Tage in Wegwerf-Datenbanken."""
import http.client
import os
import re
import tempfile
import threading
import unittest
from datetime import date

import server
from ausgabe import dokument, export
from daten import konfig
from kern.regeln import Abschnitt
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402

SCHALTER = "elternzeit_kuerzen"
ELTERNZEIT_TAG = date(2027, 4, 12)        # Montag in der Elternzeit 01.03.–31.05.2027
SAMSTAG_TAG = date(2027, 1, 9)            # Samstag: kein Werktag
NORMALER_TAG = date(2027, 1, 11)          # Montag außerhalb der Elternzeit
EZ_HINWEIS = "Zählt nicht: Elternzeit (0 Std.)."          # Exporte ohne Aufforderung (Restliste 30.11.2026)


class EinSatz(unittest.TestCase):
    """Satzteil „Zählt nicht: <Grund>.“ der Exporte (Restliste 30.11.2026: ohne „Bitte ändern oder leeren.“, das nur die Seiten zeigen): Grund
    aus dem Feld ohne_stunden_urlaub von bericht.monat oder „kein Werktag“; die Oberfläche nutzt dieselbe Vorlage."""

    def test_art_ohne_stunden(self):
        for art in ("Elternzeit", "Mutterschutz", "Teilzeit"):
            with self.subTest(art=art):
                self.assertEqual(dokument.zaehlt_nicht({"ohne_stunden_urlaub": art, "kein_werktag": False}), f"Zählt nicht: {art}.")

    def test_kein_werktag(self):
        self.assertEqual(dokument.zaehlt_nicht({"ohne_stunden_urlaub": "", "kein_werktag": True}), "Zählt nicht: kein Werktag.")
        self.assertEqual(dokument.HINWEIS_KEIN_WERKTAG, "Zählt nicht: kein Werktag.")

    def test_zaehlt(self):
        self.assertEqual(dokument.zaehlt_nicht({"ohne_stunden_urlaub": "", "kein_werktag": False}), "")

    def test_gleiche_vorlage_in_der_oberflaeche(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "app", "web", "bausteine", "tagblatt.js"), encoding="utf-8") as f:
            js = re.search(r"const zaehltNichtSatz = grund => `(.*?)`;", f.read()).group(1)
        self.assertEqual(js, dokument.HINWEIS_ZAEHLT_NICHT.replace("{}", "${grund}"))


class Export(unittest.TestCase):
    """Server mit Elternzeit-Abschnitt, altem Urlaub darin, altem Urlaub am Samstag und gültigem Urlaub im Januar."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank und legt Elternzeit und die alten Urlaubstage an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        konfig.aendern({SCHALTER: True}, "rueckwirkend")
        self.db.abschnitt_speichern(Abschnitt(date(2027, 3, 1), date(2027, 5, 31), 0, "elternzeit", ""))
        self.db.tag_setzen(NORMALER_TAG, 0, 0, "urlaub", "")
        self.db.tag_setzen(SAMSTAG_TAG, 0, 0, "urlaub", "")
        self.db.tag_setzen(ELTERNZEIT_TAG, 0, 0, "urlaub", "=1+1")

    def holen(self, pfad: str) -> str:
        """Antworttext (UTF-8, ohne BOM) eines GET."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", pfad)
            r = c.getresponse()
            self.assertEqual(r.status, 200, pfad)
            return r.read().decode("utf-8-sig")
        finally:
            c.close()

    def termine(self, pfad: str) -> list:
        """Die DTSTART-Tage (JJJJMMTT) aller Termine der .ics-Antwort."""
        return [z.split(":")[1] for z in self.holen(pfad).split("\r\n") if z.startswith("DTSTART")]

    def test_kalender_ohne_tage_die_nicht_zaehlen(self):
        self.assertEqual(self.termine("/api/kalender/2027.ics"), ["20270111"])

    def test_planung_ohne_tage_die_nicht_zaehlen(self):
        self.assertEqual(self.termine("/api/planung/2027-01-01_2027-12-31.ics"), ["20270111"])

    def test_monat_csv_hinweis_letzte_spalte(self):
        zeilen = self.holen("/api/monat/2027/4.csv").split("\r\n")
        self.assertEqual(zeilen[0].split(";")[-1], "hinweis")
        tag = next(z for z in zeilen if z.startswith("2027-04-12")).split(";")
        self.assertEqual(tag[-1], EZ_HINWEIS)
        self.assertEqual(tag[zeilen[0].split(";").index("notiz")], "'=1+1")           # Formelschutz bleibt auch daneben
        self.assertTrue(all(len(z.split(";")) == len(tag) for z in zeilen if z))

    def test_monat_csv_ohne_hinweis_gleiche_spalten(self):
        """Feste Spalten (16.12.2026): Ein Monat ohne Hinweis hat dieselbe Kopfzeile wie einer mit, die Zelle bleibt leer."""
        zeilen = self.holen("/api/monat/2027/2.csv").split("\r\n")
        self.assertEqual(zeilen[0], self.holen("/api/monat/2027/4.csv").split("\r\n")[0])
        self.assertEqual({z.split(";")[-1] for z in zeilen[1:] if z}, {""})

    def test_monat_csv_kein_werktag(self):
        tag = next(z for z in self.holen("/api/monat/2027/1.csv").split("\r\n") if z.startswith("2027-01-09")).split(";")
        self.assertEqual(tag[-1], dokument.HINWEIS_KEIN_WERKTAG)

    def test_alle_tage_csv_hinweis(self):
        zeilen = self.holen("/api/export.csv").split("\r\n")
        kopf = zeilen[0].split(";")
        self.assertEqual(kopf[-1], "hinweis")
        hinweise = {z.split(";")[0]: z.split(";")[-1] for z in zeilen[1:] if z}
        self.assertEqual(hinweise, {"2027-01-09": dokument.HINWEIS_KEIN_WERKTAG, "2027-01-11": "", "2027-04-12": EZ_HINWEIS})

    def test_alle_tage_csv_ohne_hinweis_wie_bisher(self):
        self.db.tag_setzen(SAMSTAG_TAG, 0, 0, "", "")
        self.db.tag_setzen(ELTERNZEIT_TAG, 0, 0, "", "")
        self.assertNotIn("hinweis", self.holen("/api/export.csv").split("\r\n")[0])

    def test_tage_csv_ohne_hinweise_ist_unveraendert(self):
        self.assertNotIn(b"hinweis", export.tage_csv([{"datum": "2027-01-11", "art": "urlaub", "notiz": ""}]))


class Nachweis(unittest.TestCase):
    """Anmerkung des Nachweises: Angesparter Urlaub wird nie als Erholungsurlaub ausgegeben."""

    def test_angesparter_urlaub_hat_eigenen_namen(self):
        self.assertEqual(dokument.NACHWEIS_ARTEN["angespart"], "Angesparter Urlaub")
        self.assertNotEqual(dokument.NACHWEIS_ARTEN["angespart"], dokument.NACHWEIS_ARTEN["urlaub"])


if __name__ == "__main__":
    unittest.main()
