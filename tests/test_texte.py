# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sichtbare Texte der Ausgaben (Runde 2.1, Wörterbuch namen.md 1 und 5): „Büro“ und „Synchronisierung“ statt der alten Wörter (ALT).
Die CSV-Kopfzeile ist Text für die Person und heißt `buero`, `buero_minuten`; JSON- und XML-Schlüssel behalten den alten Namen (Schnittstelle S18a).
Alle Exporte (CSV, Excel, PDF, Word beim Monatsnachweis, Kalender) werden einmal aus dem Prüfdatensatz erzeugt und nach alten Wörtern durchsucht."""
import io
import json
import os
import re
import tempfile
import unittest
import zipfile
import zlib
from datetime import date

import pruefdaten
from ausgabe import dokument, export
from daten.db import Db
from kern import bericht
from kern.feiertage import ist_frei

ALT = re.compile(r"(?i)dienststelle|abgleich|pf(?:oe|ö)rtner")
JAHR = 2023                                     # Jahr des Prüfdatensatzes mit HO, Büro, Urlaub, Krank und Mitternacht


def pruef_db() -> Db:
    """Prüfdatensatz in einer neuen Datenbank im Temp-Ordner (nie die echte)."""
    db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))
    pruefdaten.befuellen(db)
    return db


def text_aus(daten: bytes) -> str:
    """Lesbarer Text einer Ausgabe: Zip-Dateien (Word, ODT, ODS, Excel) entpackt, PDF-Inhalte entpackt, sonst UTF-8."""
    if daten[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            return "\n".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())
    if daten[:4] == b"%PDF":
        return "\n".join(zlib.decompress(roh).decode("latin-1") for roh in re.findall(rb"stream\n(.*?)\nendstream", daten, re.S))
    return daten.decode("utf-8")


class CsvKopf(unittest.TestCase):
    """CSV-Kopfzeile auf Deutsch ohne alte Wörter; die Werte darunter bleiben dieselben."""

    def setUp(self):
        """Legt eine Datenbank mit dem Prüfdatensatz an."""
        self.db = pruef_db()

    def kopf(self, daten: bytes) -> list:
        """Liefert die Spalten der Kopfzeile einer CSV-Datei."""
        return daten.decode("utf-8-sig").splitlines()[0].split(";")

    def test_alle_tage(self):
        kopf = self.kopf(export.tage_csv(export.alle_tage(self.db)))
        self.assertEqual(kopf[:6], ["datum", "art", "ho", "buero", "ho_minuten", "buero_minuten"])
        self.assertFalse([k for k in kopf if ALT.search(k)])

    def test_monat(self):
        kopf = self.kopf(export.tage_csv_monat(export.monat_zeilen(bericht.monat(self.db, JAHR, 1))))
        self.assertIn("buero", kopf)
        self.assertFalse([k for k in kopf if ALT.search(k)])

    def test_werte_unter_dem_kopf_unveraendert(self):
        """Spalte „buero_minuten“ trägt die Büro-Minuten wie zuvor unter dem alten Namen."""
        zeilen = export.alle_tage(self.db)
        csv = export.tage_csv(zeilen).decode("utf-8-sig").splitlines()
        kopf = csv[0].split(";")
        mit_buero = next(i for i, z in enumerate(zeilen) if z["dienststelle_minuten"])
        werte = csv[1 + mit_buero].split(";")
        self.assertEqual(werte[kopf.index("buero_minuten")], str(zeilen[mit_buero]["dienststelle_minuten"]))

    def test_json_schluessel_bleiben(self):
        """Schnittstelle S18a: Wer das JSON der Tage liest, findet die Felder unter dem alten Namen."""
        zeilen = export.alle_tage(self.db)
        self.assertIn("dienststelle_minuten", json.loads(export.zu_json({"tage": zeilen}))["tage"][0])
        self.assertEqual(set(export.CSV_KOPF), {"dienststelle", "dienststelle_minuten"})


class ExporteOhneAlteWoerter(unittest.TestCase):
    """Jede Ausgabe einmal erzeugen und nach den alten Wörtern (ALT) durchsuchen (Gate Runde 2.1)."""

    @classmethod
    def setUpClass(cls):
        """Legt eine Datenbank mit dem Prüfdatensatz für alle Tests der Klasse an."""
        cls.db = pruef_db()

    def assertOhneAlt(self, name, text):
        """Prüft, dass der Text keine alten Begriffe (ALT) enthält."""
        self.assertEqual(ALT.findall(text), [], name)

    def test_monat_alle_formate(self):
        for m in range(1, 13):
            with self.subTest(monat=m):
                self.assertOhneAlt("xlsx", text_aus(dokument.monat_xlsx(self.db, JAHR, m)))
        self.assertOhneAlt("pdf", text_aus(dokument.monat_pdf(self.db, JAHR, 1)))

    def test_monat_csv(self):
        self.assertOhneAlt("csv", export.tage_csv_monat(export.monat_zeilen(bericht.monat(self.db, JAHR, 1))).decode("utf-8-sig"))

    def test_uebersicht_alle_formate(self):
        s = bericht.steuer(self.db, JAHR)
        self.assertOhneAlt("xlsx", text_aus(dokument.steuer_xlsx(s)))
        self.assertOhneAlt("pdf", text_aus(dokument.steuer_pdf(s)))

    def test_nachweis(self):
        daten = dokument.nachweis_daten(self.db, JAHR, 1)
        for endung in ("pdf", "docx"):
            with self.subTest(endung=endung):
                self.assertOhneAlt(endung, text_aus(dokument.nachweis_datei(daten, endung, True)))

    def test_alle_tage_csv(self):
        self.assertOhneAlt("csv", export.tage_csv(export.alle_tage(self.db)).decode("utf-8-sig"))

    def test_kalender(self):
        eigene = bericht.eigene_frei(self.db, (JAHR,))
        ics = export.kalender_ics(self.db.tage(JAHR), lambda d: ist_frei(d, eigene))
        self.assertOhneAlt("ics", ics.decode("utf-8"))

    def test_texte_der_auswertung(self):
        """Anzeigetexte aus bericht (Monat, Jahr, Woche, Übersicht): keine alten Wörter in Werten."""
        werte = [bericht.monat(self.db, JAHR, 1), bericht.jahr(self.db, JAHR), bericht.woche(self.db, JAHR, 2), bericht.steuer(self.db, JAHR)]
        self.assertOhneAlt("bericht", repr(werte))
        self.assertOhneAlt("zeilen", repr(bericht._ZEILEN))


if __name__ == "__main__":
    unittest.main()
