# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Jahresrückblick (Wunsch 22.11.2026): Jahres-PDF aus bericht.jahr und woche.verlauf (dokument.jahr_dokument, GET /api/jahr/<J>.pdf).
Alle Werte kommen aus dem Rechenkern; die Tests vergleichen mit dessen Antwort und mit von Hand gerechneten Gleitzeit-Ständen
(Voreinstellungen: 40 h Mo–Fr = 480 je Tag, Bayern)."""
import http.client
import json
import os
import tempfile
import threading
import unittest
from datetime import date
from unittest import mock

from ausgabe import dokument
from daten import konfig
from daten.db import Db
from kern import bericht, woche
from kern.regeln import Abschnitt
import server


def frisch():
    """Leere Wegwerf-Datenbank im Temp-Ordner (nie die echte)."""
    return Db(os.path.join(tempfile.mkdtemp(), "j.db"))


def tabelle(bl, kopf0):
    """Die Tabelle, deren erste Kopfzelle kopf0 ist: (Kopf, Zeilen) oder None."""
    return next(((b[1], b[2]) for b in bl if b[0] == "t" and b[1][0] == kopf0), None)


def kennzahlen(bl) -> dict:
    """Tabelle „Kennzahl/Wert“ als Wörterbuch."""
    return dict(tabelle(bl, "Kennzahl")[1])


class JahrDokument(unittest.TestCase):
    """Prüft das Jahres-Dokument: Werte aus dem Rechenkern, Jahr ohne Einträge, laufendes Jahr, Jahreswechsel, Schaltjahr, Teilzeit, Module
    aus und PDF."""
    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine frische Datenbank an."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        self.db = frisch()

    def doc(self, j, heute, zf="hhmm"):
        """Liefert das Jahres-Dokument für das Jahr j am Tag heute im Zeitformat zf."""
        return dokument.jahr_dokument(self.db, j, zf, heute)

    def test_werte_aus_dem_rechenkern(self):
        """Kennzahlen und Monatszeilen sind die Texte von bericht.jahr; Krank je Monat aus der Summe."""
        self.db.tag_setzen(date(2025, 3, 3), 480, 0, "", "")
        self.db.tag_setzen(date(2025, 3, 4), 0, 450, "", "")
        self.db.tag_setzen(date(2025, 5, 6), 0, 0, "krank", "")
        self.db.tag_setzen(date(2025, 8, 4), 0, 0, "urlaub", "")
        bl = self.doc(2025, date(2026, 1, 10))
        j = bericht.jahr(self.db, 2025)
        self.assertEqual(bl[0], ("h", f"{dokument.JAHR_TITEL} 2025"))
        k = kennzahlen(bl)
        self.assertEqual((k["Ist-Zeit"], k["HO-Stunden"], k["Büro-Stunden"], k["HO-Quote"]), (j["text"]["ist"], j["text"]["ho"], j["text"]["dst"], j["text"]["quote"]))
        self.assertEqual((k["Erholungsurlaub"], k["Krank"]), ("1", "1"))
        kopf, zeilen = tabelle(bl, "Monat")
        self.assertEqual(kopf, ["Monat", "Ist", "HO", "Büro", "Quote", "Erholungsurlaub", "Krank"])
        self.assertEqual(len(zeilen), 13)                                    # 12 Monate und die Summe
        self.assertEqual(zeilen[2], ["März", j["monate"][2]["text"]["ist"], "08:00", "07:30", j["monate"][2]["text"]["quote"], "0", "0"])
        self.assertEqual(zeilen[4][-1], "1")
        self.assertEqual(zeilen[-1][0], "Summe")

    def test_jahr_ohne_eintraege(self):
        """Ohne Einträge: zwölf Monate mit 0, kein Gleitzeit-Verlauf (woche.verlauf ist leer)."""
        bl = self.doc(2025, date(2026, 1, 10))
        self.assertEqual(len(tabelle(bl, "Monat")[1]), 13)
        self.assertIsNone(tabelle(bl, "Monat bis"))
        self.assertNotIn("Gleitzeit-Konto", kennzahlen(bl))

    def test_laufendes_jahr_nur_bis_heute(self):
        """Erster Eintrag Mo 02.06.2025, heute Fr 20.06.2025: Verlauf nur für Juni, Stand am 20.06. = woche.konto (−96:00)."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        bl = self.doc(2025, date(2025, 6, 20))
        self.assertEqual(tabelle(bl, "Monat bis")[1], [["Juni", "20.06.2025", "−96:00"]])
        self.assertEqual(kennzahlen(bl)["Gleitzeit-Konto"], woche.fmt_saldo(woche.konto(self.db, date(2025, 6, 20))))

    def test_jahreswechsel(self):
        """Eintrag Mo 28.12.2026, heute So 10.01.2027: 2026 endet am 31.12. mit −16:00 (29., 30.; 31.12. frei), 2027 steht am 10.01. bei −48:00."""
        self.db.tag_setzen(date(2026, 12, 28), 480, 0, "", "")
        heute = date(2027, 1, 10)
        self.assertEqual(tabelle(self.doc(2026, heute), "Monat bis")[1], [["Dezember", "31.12.2026", "−16:00"]])
        self.assertEqual(tabelle(self.doc(2027, heute), "Monat bis")[1], [["Januar", "10.01.2027", "−48:00"]])

    def test_schaltjahr(self):
        """Der 29.02.2028 zählt im Februar."""
        self.db.tag_setzen(date(2028, 2, 29), 0, 240, "", "")
        zeilen = tabelle(self.doc(2028, date(2029, 1, 5)), "Monat")[1]
        self.assertEqual(zeilen[1][:4], ["Februar", bericht.jahr(self.db, 2028)["monate"][1]["text"]["ist"], "00:00", "04:00"])

    def test_teilzeit_abschnitt(self):
        """Teilzeit Mo, Di im November 2026: Der Stand des Gleitzeit-Kontos ist der des Rechenkerns (woche.konto)."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2026, 11, 30), 16.0, "teilzeit", "Mo,Di"))
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", "")
        heute = date(2027, 1, 5)
        zeilen = tabelle(self.doc(2026, heute), "Monat bis")[1]
        self.assertEqual([z[0] for z in zeilen], ["November", "Dezember"])
        self.assertEqual(zeilen[-1][2], woche.fmt_saldo(woche.konto(self.db, date(2026, 12, 31))))

    def test_startwerte_zeile_vor_der_summe(self):
        """Startwerte ab 01.03.2026 (R6): Januar und Februar „vor Beginn“, Zeile „Startwerte bis 28.02.2026“ direkt vor der Summe."""
        self.db.startwerte_setzen({"ab": "2026-03-01", "ho_min": 600, "dst_min": 300, "urlaub": 2, "gleittage": 0, "krank": 1, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        zeilen = tabelle(self.doc(2026, date(2026, 3, 10)), "Monat")[1]
        self.assertEqual(zeilen[0][1], bericht.VOR_BEGINN)
        self.assertEqual(zeilen[-2], ["Startwerte bis 28.02.2026", "15:00", "10:00", "05:00", "–", "2", "1"])

    def test_dezimal(self):
        self.db.tag_setzen(date(2025, 3, 3), 450, 0, "", "")
        self.assertEqual(kennzahlen(self.doc(2025, date(2026, 1, 1), "dezimal"))["HO-Stunden"], "7,50")

    def test_module_aus(self):
        """Krank, Urlaub und Gleitzeit-Konto abgeschaltet: keine Zeilen, Spalten und kein Verlauf dazu."""
        self.db.tag_setzen(date(2025, 6, 2), 480, 0, "", "")
        konfig.aendern({"module_aus": ["krank", "urlaub", "gleitzeit"]}, "rueckwirkend")
        bl = self.doc(2025, date(2026, 1, 10))
        self.assertEqual(tabelle(bl, "Monat")[0], ["Monat", "Ist", "HO", "Büro", "Quote"])
        self.assertFalse({"Krank", "Erholungsurlaub", "Gleitzeit-Konto"} & set(kennzahlen(bl)))
        self.assertIsNone(tabelle(bl, "Monat bis"))

    def test_ohne_homeoffice_keine_quote(self):
        """Nur ein Arbeitsort (ho_modus „kein“): keine Quote, keine Spalten HO und Büro."""
        konfig.aendern({"ho_modus": "kein"}, "rueckwirkend")
        bl = self.doc(2025, date(2026, 1, 10))
        self.assertEqual(tabelle(bl, "Monat")[0], ["Monat", "Ist", "Erholungsurlaub", "Krank"])
        self.assertNotIn("HO-Quote", kennzahlen(bl))

    def test_pdf(self):
        self.db.tag_setzen(date(2025, 3, 3), 480, 0, "", "Notiz =HYPERLINK(1)")
        roh = dokument.jahr_pdf(self.db, 2025, "hhmm", date(2026, 1, 1))
        self.assertTrue(roh.startswith(b"%PDF") and roh.rstrip().endswith(b"%%EOF"))


class JahrPdfRoute(unittest.TestCase):
    """GET /api/jahr/<J>.pdf: Anhang mit Dateinamen, Zeitformat, das heute gilt; die JSON-Antwort bleibt unverändert."""

    def setUp(self):
        """Eigener Dienst mit leerer Datenbank im Temp-Ordner."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def roh(self, methode, pfad) -> tuple:
        """Anfrage ohne Körper; Rückgabe (Status, Kopfzeilen, Körper als Bytes)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request(methode, pfad)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def js(self, methode, pfad) -> tuple:
        """Wie roh, Antwort als Objekt: (Status, Antwort)."""
        s, _, b = self.roh(methode, pfad)
        return s, json.loads(b)

    def test_route(self):
        s, kopf, roh = self.roh("GET", "/api/jahr/2025.pdf")
        self.assertEqual((s, kopf["Content-Type"]), (200, "application/pdf"))
        self.assertEqual(kopf["Content-Disposition"], f'attachment; filename="{dokument.JAHR_DATEI}-2025.pdf"')
        self.assertTrue(roh.startswith(b"%PDF"))

    def test_zeitformat(self):
        konfig.aendern({"zeitformat": "dezimal"}, "rueckwirkend")
        self.addCleanup(konfig.zuruecksetzen)
        with mock.patch.object(dokument, "jahr_pdf", return_value=b"%PDF") as m:
            self.assertEqual(self.roh("GET", "/api/jahr/2025.pdf")[0], 200)
        self.assertEqual(m.call_args.args[1:3], (2025, "dezimal"))

    def test_json_bleibt(self):
        s, r = self.js("GET", "/api/jahr/2025")
        self.assertEqual((s, len(r["monate"])), (200, 12))


if __name__ == "__main__":
    unittest.main()
