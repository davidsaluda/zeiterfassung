# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zeitformat (funktionen.md 0.8): Dauern als „07:30“ (hhmm) oder „7,50“ (dezimal), gerechnet in ganzen Minuten.
Dezimal kaufmännisch auf zwei Stellen, Summen immer aus Minuten. Eingaben „7:30“, „07:30“ und „7,5“ ergeben dieselben Minuten. Nur erfundene Tage."""
import os
import tempfile
import unittest
from datetime import date

from ausgabe import dokument, export
from daten.db import Db
from kern import bericht, zeit


def neue_db() -> Db:
    """Leere Datenbank in einem eigenen Temp-Ordner (nie die echte)."""
    return Db(os.path.join(tempfile.mkdtemp(), "t.db"))


class FmtDauer(unittest.TestCase):
    """zeit.fmt_dauer: beide Formate, Rundung, Grenzen."""

    def test_hhmm_ist_vorgabe(self):
        self.assertEqual(zeit.fmt_dauer(450), "07:30")
        self.assertEqual(zeit.fmt_dauer(450, "hhmm"), zeit.fmt_hhmm(450))

    def test_dezimal_beispiele(self):
        werte = {465: "7,75", 450: "7,50", 440: "7,33", 1: "0,02", 0: "0,00", 3: "0,05", 20: "0,33", 50: "0,83"}
        self.assertEqual({m: zeit.fmt_dauer(m, "dezimal") for m in werte}, werte)

    def test_kaufmaennisch_bei_genau_halb(self):
        """3 Minuten = 0,05 h genau; 9 Minuten = 0,15 h genau; 33 Minuten = 0,55 h genau: nie abrunden auf gerade Zahl (kein round())."""
        self.assertEqual([zeit.fmt_dauer(m, "dezimal") for m in (9, 33, 81)], ["0,15", "0,55", "1,35"])

    def test_summe_aus_minuten(self):
        """3 × 7:20 = 1320 Minuten = 22,00 (nicht 3 × 7,33 = 21,99)."""
        self.assertEqual(zeit.fmt_dauer(3 * 440, "dezimal"), "22,00")

    def test_null(self):
        self.assertEqual((zeit.fmt_dauer(0), zeit.fmt_dauer(0, "dezimal")), ("00:00", "0,00"))

    def test_negativ_mit_minuszeichen(self):
        """Saldo im Minus: echtes Minuszeichen wie woche.fmt_saldo, Betrag wie positiv gerundet."""
        self.assertEqual(zeit.fmt_dauer(-90, "dezimal"), "−1,50")
        self.assertEqual(zeit.fmt_dauer(-90), "−01:30")
        self.assertEqual(zeit.fmt_dauer(-1, "dezimal"), "−0,02")

    def test_24_stunden_und_mehr(self):
        """Ein ganzer Tag (Mitternacht bis Mitternacht) und Monatssummen über 100 Stunden."""
        self.assertEqual((zeit.fmt_dauer(1440), zeit.fmt_dauer(1440, "dezimal")), ("24:00", "24,00"))
        self.assertEqual(zeit.fmt_dauer(10000, "dezimal"), "166,67")

    def test_unbekanntes_format(self):
        for falsch in ("minuten", "", None, "HHMM"):
            with self.subTest(falsch=falsch), self.assertRaises(ValueError):
                zeit.fmt_dauer(60, falsch)


class DauerLesen(unittest.TestCase):
    """zeit.dauer_lesen: beide Schreibweisen ergeben ganze Minuten."""

    def test_schreibweisen(self):
        for text in ("7:30", "07:30", "7,5", "7.5", "7,50", " 7:30 "):
            with self.subTest(text=text):
                self.assertEqual(zeit.dauer_lesen(text), 450)

    def test_null_und_ganze_stunden(self):
        self.assertEqual((zeit.dauer_lesen("0"), zeit.dauer_lesen("0:00"), zeit.dauer_lesen("24:00")), (0, 0, 1440))

    def test_hin_und_zurueck(self):
        """Was fmt_dauer schreibt, liest dauer_lesen wieder auf die Minute genau (hhmm immer; dezimal bis auf Rundung von 0,6 Minuten)."""
        for m in (0, 1, 59, 450, 465, 1440):
            with self.subTest(m=m):
                self.assertEqual(zeit.dauer_lesen(zeit.fmt_dauer(m)), m)
                self.assertLessEqual(abs(zeit.dauer_lesen(zeit.fmt_dauer(m, "dezimal")) - m), 1)

    def test_unsinn_ist_fehler(self):
        for text in ("", "abc", "7:60", "7,555", "-1", "1e3", "nan", "inf", "7:3", None, "7 30"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                zeit.dauer_lesen(text)


class FormatInDenAusgaben(unittest.TestCase):
    """Bericht, Dokumente und Export nehmen das Format als Parameter (Vorgabe hhmm); Rechenwerte bleiben Minuten."""

    def setUp(self):
        """Legt eine Datenbank mit Mo 01.02.2027 7:20 Homeoffice und Di 02.02.2027 7:45 Büro an."""
        self.db = neue_db()
        self.db.tag_setzen(date(2027, 2, 1), 440, 0, "", "")          # Mo HO 7:20
        self.db.tag_setzen(date(2027, 2, 2), 0, 465, "", "")          # Di Büro 7:45

    def test_monat_dezimal(self):
        d = bericht.monat(self.db, 2027, 2, zeitformat="dezimal")
        self.assertEqual((d["tage"][0]["ho"], d["tage"][1]["dst"]), ("7,33", "7,75"))
        self.assertEqual((d["text"]["ho"], d["text"]["dst"], d["text"]["ist_quote"]), ("7,33", "7,75", "15,08"))
        self.assertEqual(d["summe"]["ist_min"], 905)

    def test_monat_vorgabe_hhmm_unveraendert(self):
        self.assertEqual(bericht.monat(self.db, 2027, 2), bericht.monat(self.db, 2027, 2, zeitformat="hhmm"))
        self.assertEqual(bericht.monat(self.db, 2027, 2)["text"]["ho"], "07:20")

    def test_jahr_und_woche_dezimal(self):
        self.assertEqual(bericht.jahr(self.db, 2027, zeitformat="dezimal")["text"]["ist_quote"], "15,08")
        w = bericht.woche(self.db, 2027, 5, zeitformat="dezimal")
        self.assertEqual(w["tage"][0]["ho"], "7,33")
        self.assertEqual(w["soll_woche"], zeit.fmt_dauer(w["soll_woche_min"], "dezimal"))

    def test_prognose_horest_und_uebersicht_dezimal(self):
        """Jede Dauer der Prognose, des HO-Rests und der Übersicht folgt dem Format: dezimal = dieselben Minuten wie hh:mm."""
        def gleich(hhmm, dezimal, felder):
            """Prüft, dass jedes Feld in Dezimal dem Wert in hh:mm entspricht."""
            for feld in felder:
                with self.subTest(feld=feld):
                    self.assertEqual(dezimal[feld], zeit.fmt_dauer(zeit.dauer_lesen(hhmm[feld]), "dezimal"))
        h, d = bericht.horest(self.db, 2027, 2), bericht.horest(self.db, 2027, 2, zeitformat="dezimal")
        self.assertEqual((d["monat_block"]["ho"], d["monat_block"]["ist"]), ("7,33", "15,08"))
        gleich(h["monat_block"], d["monat_block"], ("soll", "ist", "geplant", "gesamt", "grenze80", "ho", "rest", "tag_laenge", "rest_tage_std"))
        gleich(h["monat_prognose"], d["monat_prognose"], ("buero", "reserve", "noetig", "tag_laenge", "geplant", "gesamt", "grenze80"))
        self.assertEqual(bericht.monat(self.db, 2027, 2, zeitformat="dezimal")["monat_prognose"], d["monat_prognose"])
        self.assertEqual((bericht.steuer(self.db, 2027, "dezimal")["ho_stunden"], bericht.steuer(self.db, 2027)["dst_stunden"]), ("7,33", "07:45"))

    def test_uhrzeiten_bleiben_hhmm(self):
        """Kommen, Gehen und Pause sind Uhrzeiten, keine Dauern: immer hh:mm."""
        self.db.tag_setzen(date(2027, 2, 3), 450, 0, "", "", kommen=480, gehen=960, pause=30)
        z = bericht.monat(self.db, 2027, 2, zeitformat="dezimal")["tage"][2]
        self.assertEqual((z["kommen"], z["gehen"], z["pause"]), ("08:00", "16:00", "00:30"))

    def test_monatsdokument_dezimal(self):
        tabelle = dokument.monat_dokument(self.db, 2027, 2, zeitformat="dezimal")[-1][2]
        self.assertEqual(tabelle[0][1:4], ["7,33", "", "7,33"])
        self.assertEqual(tabelle[1][2:4], ["7,75", "7,75"])

    def test_alle_tage_dezimal(self):
        zeilen = export.alle_tage(self.db, zeitformat="dezimal")
        self.assertEqual((zeilen[0]["ho"], zeilen[1]["dienststelle"], zeilen[0]["ho_minuten"]), ("7,33", "7,75", 440))

    def test_nachweis_nimmt_zeit_fmt_dauer(self):
        d = dokument.nachweis_daten(self.db, 2027, 2, zeitformat="dezimal")
        self.assertEqual(d["summe"]["stunden"], zeit.fmt_dauer(905, "dezimal"))


if __name__ == "__main__":
    unittest.main()
