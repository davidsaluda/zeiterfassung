# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Ausgabe und Hinweise (Team K3, funktionen.md 2 und 3): Routen des Monatsnachweises und seines Kopfs über HTTP gegen einen Dienst
im Temp-Ordner, dazu die neuen Einträge der Karte „Zu tun“ (Testklassen hier statt in der Sammeldatei test_zutun.py)."""
import http.client
import io
import json
import os
import re
import sqlite3
import tempfile
import threading
import unittest
import zipfile
import zlib
from datetime import date, datetime, timedelta
from unittest import mock

from daten import konfig
import server
from daten import update
import urheber
from kern import bericht
from kern import zutun
from routen import routen_urlaub
from daten.db import ANSPAREN_AUTO, Db
from kern.regeln import Abschnitt

MONAT = "/api/monatsnachweis/2026/11"


class MitDienst(unittest.TestCase):
    """Grundlage: je Test ein eigener Dienst mit leerer Datenbank."""

    def setUp(self):
        """Dienst im Temp-Ordner starten."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def roh(self, methode, pfad, daten=None, kopf=None) -> tuple:
        """Anfrage (Vorgabe: JSON-Kopf von der eigenen Seite); Rückgabe (Status, Kopfzeilen, Körper als Bytes)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers={"Content-Type": "application/json"} if kopf is None else kopf)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def js(self, methode, pfad, daten=None) -> tuple:
        """Wie roh, Antwort als Objekt: (Status, Antwort)."""
        s, _, b = self.roh(methode, pfad, daten)
        return s, json.loads(b)


class MonatsnachweisRouten(MitDienst):
    """GET /api/monatsnachweis/<J>/<M> (JSON) und [/mit-zeiten].pdf|.docx (funktionen.md 3, Schnittstellen)."""

    def setUp(self):
        """Ein Arbeitstag, ein Kranktag mit Notiz und ein Kopf."""
        super().setUp()
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", "Projekt", kommen=480, gehen=990, pause=30)
        self.db.tag_setzen(date(2026, 11, 3), 0, 0, "krank", "Grippe")
        self.db.nachweis_kopf_setzen({"name": "Erika Muster", "personalnummer": "12345"})

    def test_json_vorschau(self):
        s, d = self.js("GET", MONAT)
        self.assertEqual(s, 200, d)
        self.assertEqual((d["jahr"], d["monat"], len(d["tage"])), (2026, 11, 30))
        self.assertEqual(d["kopf"], {"name": "Erika Muster", "arbeitgeber": "", "personalnummer": "12345"})
        self.assertEqual(d["tage"][1]["stunden"], "08:00")
        self.assertEqual((d["tage"][2]["stunden"], d["tage"][2]["anmerkung"]), ("", "abwesend"))
        self.assertEqual(d["summe"]["stunden"], "08:00")

    def test_pdf_und_docx(self):
        for pfad, typ, name in ((MONAT + ".pdf", "application/pdf", "Monatsnachweis-2026-11.pdf"),
                                (MONAT + ".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Monatsnachweis-2026-11.docx")):
            s, h, b = self.roh("GET", pfad)
            self.assertEqual(s, 200, pfad)
            self.assertEqual(h["Content-Type"], typ)
            self.assertEqual(h["Content-Disposition"], f'attachment; filename="{name}"')
            self.assertTrue(b.startswith(b"%PDF") if name.endswith(".pdf") else zipfile.is_zipfile(io.BytesIO(b)))

    def test_mit_zeiten(self):
        def text(pfad):
            """Text von word/document.xml der Datei unter „pfad“."""
            return zipfile.ZipFile(io.BytesIO(self.roh("GET", pfad)[2])).read("word/document.xml").decode()
        self.assertIn("Kommen", text(MONAT + "/mit-zeiten.docx"))
        self.assertIn("16:30", text(MONAT + "/mit-zeiten.docx"))
        self.assertNotIn("Kommen", text(MONAT + ".docx"))
        self.assertEqual(self.roh("GET", MONAT + "/mit-zeiten.pdf")[0], 200)

    def test_falsche_pfade(self):
        for pfad in (MONAT + "/mit-zeiten", "/api/monatsnachweis/2026/13", "/api/monatsnachweis/2026/0.pdf", "/api/monatsnachweis/1969/1",
                     "/api/monatsnachweis/2201/1.docx", MONAT + ".csv", MONAT + ".ods"):
            s, _, b = self.roh("GET", pfad)
            self.assertIn(s, (400, 404), pfad)
            self.assertNotIn(b"Traceback", b)

    def test_vor_beginn_der_erfassung(self):
        self.db.startwerte_setzen({"ab": "2026-11-10", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        d = self.js("GET", MONAT)[1]
        self.assertEqual(d["tage"][8]["anmerkung"], "vor Beginn der Erfassung")
        self.assertEqual(d["tage"][9]["anmerkung"], "")
        self.assertEqual(d["summe"]["stunden"], "00:00")             # der 2.11. liegt vor „ab“

    def test_kopf_aenderung_sofort_sichtbar(self):
        self.js("GET", MONAT)
        self.assertEqual(self.js("PUT", "/api/nachweiskopf", {"name": "Max Muster"})[0], 200)
        self.assertEqual(self.js("GET", MONAT)[1]["kopf"]["name"], "Max Muster")


class ExportOhneVermerk(MitDienst):
    """Gesamtexport (JSON/CSV) ohne Vermerk und „geprüft“ (entfernt am 26.11.2026): die Spalten enden mit dem Konto, auch wenn die Datenbank
    einer alten Version die Spalten noch belegt hat."""

    def setUp(self):
        """Ein Tag, dessen alte Spalten vermerk und geprueft noch belegt sind."""
        super().setUp()
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", "")
        with sqlite3.connect(self.db.pfad) as con:
            con.execute("ALTER TABLE tag ADD COLUMN vermerk TEXT NOT NULL DEFAULT ''")
            con.execute("UPDATE tag SET vermerk='fortbildung'")

    def test_json(self):
        tage = json.loads(self.roh("GET", "/api/export.json")[2])["tage"]
        self.assertEqual(len(tage), 1)
        self.assertFalse({"vermerk", "geprueft"} & set(tage[0]))

    def test_csv_endet_mit_konto(self):
        zeilen = self.roh("GET", "/api/export.csv")[2].decode("utf-8-sig").splitlines()
        self.assertTrue(zeilen[0].endswith(";attest;konto"), zeilen[0])
        self.assertFalse(any("Fortbildung" in z for z in zeilen))


class UebersichtZeitraeume(MitDienst):
    """R8: Beide Formate der Übersicht (Excel, PDF) zeigen den Kranken-Zeitraum über Silvester mit Beginn und dem Hinweis „geht 2032 weiter“."""
    ENDUNGEN = ("xlsx", "pdf")

    def text(self, endung: str) -> str:
        """Lesbarer Text einer Datei der Übersicht 2031: ZIP-Formate alle Teile, PDF die entpackten Seiten, sonst UTF-8."""
        s, _, b = self.roh("GET", f"/api/steuer/2031.{endung}")
        self.assertEqual(s, 200, endung)
        if b[:2] == b"PK":
            mappe = zipfile.ZipFile(io.BytesIO(b))
            return "".join(mappe.read(n).decode("utf-8", "replace") for n in mappe.namelist())
        if b.startswith(b"%PDF"):
            return "".join(zlib.decompress(roh).decode("latin-1") for roh in re.findall(rb"stream\n(.*?)\nendstream", b, re.S))
        return b.decode("utf-8-sig")

    def test_alle_formate_enthalten_zeitraeume(self):
        for tag in (17, 18, 19, 20, 21, 24, 25, 26, 27, 28):                # über den Rest des Novembers; danach bis in den Januar
            self.db.tag_setzen(date(2031, 11, tag), 0, 0, "krank", "")
        for d in (date(2031, 12, 1) + timedelta(days=n) for n in range(31)):
            if d.weekday() < 5:
                self.db.tag_setzen(d, 0, 0, "krank", "")
        self.db.tag_setzen(date(2032, 1, 2), 0, 0, "krank", "")
        for endung in self.ENDUNGEN:
            text = self.text(endung)
            self.assertIn("17.11.2031", text, endung)
            self.assertIn("geht 2032 weiter", text, endung)


class NachweisKopfRoute(MitDienst):
    """GET/PUT /api/nachweiskopf {name, arbeitgeber, personalnummer} (funktionen.md 3, Schnittstellen)."""

    def test_lesen_und_setzen(self):
        self.assertEqual(self.js("GET", "/api/nachweiskopf"), (200, {"name": "", "arbeitgeber": "", "personalnummer": "", "ort": "", "datum": "", "zweite": "", "vorgesetzt": ""}))
        s, d = self.js("PUT", "/api/nachweiskopf", {"name": " Erika Muster ", "arbeitgeber": "Beispiel-Arbeitgeber"})
        self.assertEqual((s, d), (200, {"name": "Erika Muster", "arbeitgeber": "Beispiel-Arbeitgeber", "personalnummer": "", "ort": "", "datum": "", "zweite": "", "vorgesetzt": ""}))
        self.assertEqual(self.db.nachweis_kopf()["name"], "Erika Muster")

    def test_falsche_eingaben(self):
        for daten in ({"name": "x" * 81}, {"name": 5}, {"geheim": "x"}, {"name": None}):
            s, d = self.js("PUT", "/api/nachweiskopf", daten)
            self.assertEqual(s, 400, daten)
            self.assertNotIn("Traceback", d["fehler"])
        self.assertEqual(self.db.nachweis_kopf()["name"], "")

    def test_grenze_80_zeichen(self):
        self.assertEqual(self.js("PUT", "/api/nachweiskopf", {"name": "x" * 80})[0], 200)


def frisch():
    """Neue, leere Datenbank in einem eigenen Ordner."""
    return Db(os.path.join(tempfile.mkdtemp(), "t.db"))


def eintrag(db, heute, kennung):
    """Der Eintrag „kennung“ der Karte Zu tun am Tag „heute“ (date oder datetime) oder None."""
    return eintrag_stand(db, heute, {}, kennung)


def eintrag_stand(db, heute, stand, kennung):
    """Wie eintrag, mit dem Stand von Sicherung, Synchronisierung und Update."""
    return next((e for e in zutun.eintraege(db, heute, stand) if e["id"] == kennung), None)


def nur_ho_bis(heute: date, buero_vor_monat: bool = False) -> Db:
    """Datenbank mit 8:00 an jedem Werktag vom 2.1. bis gestern: im Monat von heute nur Homeoffice, davor Homeoffice oder Büro."""
    db = frisch()
    d = date(heute.year, 1, 2)
    while d < heute:
        if d.weekday() < 5:
            ho = 0 if buero_vor_monat and d.month != heute.month else 480
            db.tag_setzen(d, ho, 480 - ho, "", "")
        d += timedelta(days=1)
    return db


class QuoteMonat(unittest.TestCase):
    """quote-monat (funktionen.md 2a): Büro-Tage, die im laufenden Monat laut Prognose noch nötig sind; nur wenn auch das Jahr nicht sicher ist."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_schaffbar_gelb(self):
        e = eintrag(nur_ho_bis(date(2031, 11, 17)), date(2031, 11, 17), "quote-monat")
        self.assertEqual((e["stufe"], e["knopf"], e["ziel"]), ("gelb", "Ansehen", "#/horest"))
        self.assertEqual(e["text"], "Homeoffice im November droht über 80 % zu kommen: noch 4 Büro-Tage in diesem Monat nötig.")

    def test_ein_tag_einzahl(self):
        db = nur_ho_bis(date(2031, 11, 26))
        for tag in (3, 4, 5):
            db.tag_setzen(date(2031, 11, tag), 0, 480, "", "")
        e = eintrag(db, date(2031, 11, 26), "quote-monat")
        self.assertEqual(e["text"], "Homeoffice im November droht über 80 % zu kommen: noch 1 Büro-Tag in diesem Monat nötig.")

    def test_nicht_schaffbar_rot(self):
        e = eintrag(nur_ho_bis(date(2031, 11, 28)), date(2031, 11, 28), "quote-monat")
        self.assertEqual(e["stufe"], "rot")
        self.assertEqual(e["text"], "Homeoffice im November bleibt über 80 %, auch wenn du nur noch im Büro arbeitest.")

    def test_dezember(self):
        self.assertIn("im Dezember", eintrag(nur_ho_bis(date(2031, 12, 15)), date(2031, 12, 15), "quote-monat")["text"])

    def test_jahr_sicher_kein_hinweis(self):
        self.assertIsNone(eintrag(nur_ho_bis(date(2031, 11, 17), buero_vor_monat=True), date(2031, 11, 17), "quote-monat"))

    def test_null_minuten_im_monat_kein_hinweis(self):
        self.assertIsNone(eintrag(nur_ho_bis(date(2031, 11, 3)), date(2031, 11, 3), "quote-monat"))

    def test_modus_ohne_grenze(self):
        konfig.aendern({"ho_modus": "kein"}, "rueckwirkend")
        self.assertIsNone(eintrag(nur_ho_bis(date(2031, 11, 17)), date(2031, 11, 17), "quote-monat"))

    def test_modul_horest_aus(self):
        konfig.aendern({"module_aus": ["horest"]}, "rueckwirkend")
        self.assertIsNone(eintrag(nur_ho_bis(date(2031, 11, 17)), date(2031, 11, 17), "quote-monat"))

    def test_mit_uhrzeit(self):
        self.assertIsNotNone(eintrag(nur_ho_bis(date(2031, 11, 17)), datetime(2031, 11, 17, 9, 0), "quote-monat"))


class StempelVergessen(unittest.TestCase):
    """stempel-vergessen (funktionen.md 2b): Am letzten Soll-Tag vor heute steht nichts; tage-fehlen zählt diesen Tag dann nicht mit."""

    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_montag_meldet_freitag(self):
        self.db.tag_setzen(date(2026, 11, 12), 480, 0, "", "")
        e = eintrag(self.db, date(2026, 11, 16), "stempel-vergessen")
        self.assertEqual((e["stufe"], e["knopf"], e["ziel"]), ("gelb", "Nachtragen", "#/tag/2026-11-13/bearbeiten"))
        self.assertEqual(e["text"], "Am Freitag, 13.11. ist nichts eingetragen. Stempeluhr vergessen?")
        self.assertIsNone(eintrag(self.db, date(2026, 11, 16), "tage-fehlen"))

    def test_gestern(self):
        self.db.tag_setzen(date(2026, 11, 17), 480, 0, "", "")
        self.assertEqual(eintrag(self.db, date(2026, 11, 19), "stempel-vergessen")["text"],
                         "Gestern (Mi, 18.11.) ist nichts eingetragen. Stempeluhr vergessen?")

    def test_feiertag_dazwischen(self):
        self.db.tag_setzen(date(2026, 4, 1), 480, 0, "", "")
        e = eintrag(self.db, date(2026, 4, 7), "stempel-vergessen")              # Karfreitag 03.04., Ostermontag 06.04.
        self.assertEqual(e["text"], "Am Donnerstag, 02.04. ist nichts eingetragen. Stempeluhr vergessen?")

    def test_silvester_und_neujahr(self):
        self.db.tag_setzen(date(2025, 12, 29), 480, 0, "", "")
        self.assertEqual(eintrag(self.db, date(2026, 1, 2), "stempel-vergessen")["ziel"], "#/tag/2025-12-30/bearbeiten")

    def test_schaltjahr(self):
        self.db.tag_setzen(date(2028, 2, 28), 480, 0, "", "")
        self.assertEqual(eintrag(self.db, date(2028, 3, 1), "stempel-vergessen")["text"],
                         "Gestern (Di, 29.02.) ist nichts eingetragen. Stempeluhr vergessen?")

    def test_teilzeit_abschnitt(self):
        self.db.tag_setzen(date(2026, 11, 9), 480, 0, "", "")
        self.db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2026, 11, 30), 16.0, "teilzeit", "Mo,Di"))
        self.assertEqual(eintrag(self.db, date(2026, 11, 13), "stempel-vergessen")["ziel"], "#/tag/2026-11-10/bearbeiten")

    def test_eingetragen_kein_hinweis(self):
        self.db.tag_setzen(date(2026, 11, 13), 0, 0, "urlaub", "")
        self.assertIsNone(eintrag(self.db, date(2026, 11, 16), "stempel-vergessen"))

    def test_notiz_allein_zaehlt_nicht(self):
        self.db.tag_setzen(date(2026, 11, 12), 480, 0, "", "")
        self.db.tag_setzen(date(2026, 11, 13), 0, 0, "", "nur eine Notiz")
        self.assertIsNotNone(eintrag(self.db, date(2026, 11, 16), "stempel-vergessen"))

    def test_stempeluhr_seit_gestern_nur_stempel_offen(self):
        self.db.tag_setzen(date(2026, 11, 17), 480, 0, "", "")
        self.db.stempel_setzen("ho", datetime(2026, 11, 18, 7, 30))
        heute = datetime(2026, 11, 19, 9, 0)
        self.assertIsNone(eintrag(self.db, heute, "stempel-vergessen"))
        self.assertIsNotNone(eintrag(self.db, heute, "stempel-offen"))

    def test_vor_erfassung_gueltig_ab(self):
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", "")
        self.db.startwerte_setzen({"ab": "2026-11-19", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.assertIsNone(eintrag(self.db, date(2026, 11, 19), "stempel-vergessen"))
        self.assertIsNone(eintrag(self.db, date(2026, 11, 19), "tage-fehlen"))

    def test_vor_dem_ersten_eintrag_und_leer(self):
        self.assertIsNone(eintrag(self.db, date(2026, 11, 16), "stempel-vergessen"))
        self.db.tag_setzen(date(2026, 11, 16), 480, 0, "", "")
        self.assertIsNone(eintrag(self.db, date(2026, 11, 17), "stempel-vergessen"))

    def test_tage_fehlen_ohne_diesen_tag(self):
        self.db.tag_setzen(date(2026, 11, 9), 480, 0, "", "")
        e = eintrag(self.db, date(2026, 11, 13), "tage-fehlen")
        self.assertEqual(e["text"], "2 Arbeitstage ohne Eintrag (seit 10.11.)")                # 10. und 11.; den 12. meldet stempel-vergessen
        self.assertEqual(e["ziel"], "#/tag/2026-11-10/bearbeiten")

    def test_modul_stempel_aus_dann_zaehlt_tage_fehlen(self):
        konfig.aendern({"module_aus": ["stempel"]}, "rueckwirkend")
        self.db.tag_setzen(date(2026, 11, 12), 480, 0, "", "")
        self.assertIsNone(eintrag(self.db, date(2026, 11, 16), "stempel-vergessen"))
        self.assertEqual(eintrag(self.db, date(2026, 11, 16), "tage-fehlen")["text"], "1 Arbeitstag ohne Eintrag (seit 13.11.)")


class UpdateHinweis(unittest.TestCase):
    """update-da und update-anderes-geraet (funktionen.md 8.2, 8.3): neuere Version laut Stand; nur gültige Versionsnummern zählen."""
    NEU = "29991231.2359"

    def setUp(self):
        """Echte Version gesetzt: unabhängig von der Prüfversion im Arbeitsbaum (Plan 8a)."""
        version = mock.patch.object(urheber, "VERSION", "20261201.1742")
        version.start()
        self.addCleanup(version.stop)

    def test_pruefversion_kein_hinweis(self):
        """Ein Stand vor dem Release (Prüfversion) ist neuer als jedes Release: kein update-da, kein update-anderes-geraet."""
        with mock.patch.object(urheber, "VERSION", urheber.PRUEFVERSION):
            self.assertIsNone(self._eintrag({"update_neueste": self.NEU}, "update-da"))
            self.assertIsNone(self._eintrag({"sync_app_neueste": self.NEU}, "update-anderes-geraet"))

    def _eintrag(self, stand, kennung):
        """Der Eintrag „kennung“ bei leerer Datenbank und diesem Stand oder None."""
        return eintrag_stand(frisch(), date(2026, 11, 19), stand, kennung)

    def test_update_da(self):
        e = self._eintrag({"update_neueste": self.NEU}, "update-da")
        self.assertEqual((e["stufe"], e["knopf"], e["ziel"]), ("info", "Zum Download", update.RELEASE_SEITE))
        self.assertEqual(e["text"], f"Version {self.NEU} ist erschienen. Du hast {urheber.VERSION}.")

    def test_gleich_aelter_oder_unsinn_kein_hinweis(self):
        for wert in (urheber.VERSION, "20000101.0000", "<script>", "v29991231.2359", "29991231.2359x", 29991231.2359, None, ""):
            self.assertIsNone(self._eintrag({"update_neueste": wert}, "update-da"), wert)
            self.assertIsNone(self._eintrag({"sync_app_neueste": wert}, "update-anderes-geraet"), wert)

    def test_jetzt_aktualisieren_oeffnet_die_datei_der_fassung(self):
        """Entscheidung des Entwicklers 06.12.2026 („Option A“): In der Windows- und der Android-App führt der Knopf „Jetzt aktualisieren“ direkt
        zur Datei des neuesten Release (nur ein Link, die App lädt nichts), mit kurzem Hinweis zur Installation. Am Handy, das die Windows-App
        über den Fern-Anschluss bedient, passt die Zip nicht: dort bleibt die Release-Seite."""
        hinweise = {"desktop": update.HINWEIS["desktop"], "android": update.HINWEIS["android"]}
        for plattform, datei in (("desktop", "Zeiterfassung-Windows.zip"), ("android", "Zeiterfassung-Android.apk")):
            ziel = update.RELEASE_SEITE + "/download/" + datei
            self.assertEqual(update.DOWNLOAD[plattform], ziel)
            e = self._eintrag({"update_neueste": self.NEU, "plattform": plattform}, "update-da")
            self.assertEqual((e["knopf"], e["ziel"]), ("Jetzt aktualisieren", ziel), plattform)
            self.assertEqual(e["text"], f"Version {self.NEU} ist erschienen. Du hast {urheber.VERSION}. {hinweise[plattform]}")
            e = self._eintrag({"sync_app_neueste": self.NEU, "plattform": plattform}, "update-anderes-geraet")
            self.assertEqual((e["knopf"], e["ziel"]), ("Jetzt aktualisieren", ziel), plattform)
            self.assertEqual(e["text"], f"Ein anderes Gerät nutzt schon Version {self.NEU}. Bitte auch hier aktualisieren. {hinweise[plattform]}")
        self.assertIn("Daten bleiben", update.HINWEIS["desktop"])
        self.assertIn("nicht vorher deinstallieren", update.HINWEIS["android"])
        e = self._eintrag({"update_neueste": self.NEU, "plattform": "server"}, "update-da")          # Server (Docker): nur Admins bekommen update_neueste
        self.assertEqual((e["knopf"], e["ziel"]), ("Jetzt aktualisieren", update.RELEASE_SEITE + "/download/Zeiterfassung-Server-Docker.zip"))
        self.assertEqual(e["text"], f"Version {self.NEU} ist erschienen. Du hast {urheber.VERSION}. {update.HINWEIS['server']}")
        self.assertIn("Abschnitt „Neue Version installieren“", update.HINWEIS["server"])
        fern = {"plattform": "desktop", "fern": True}
        self.assertEqual(self._eintrag({**fern, "update_neueste": self.NEU}, "update-da")["ziel"], update.RELEASE_SEITE)
        self.assertEqual(self._eintrag({**fern, "sync_app_neueste": self.NEU}, "update-anderes-geraet")["ziel"], update.RELEASE_SEITE)

    def test_anderes_geraet(self):
        for plattform, ziel in (("browser", "#/hilfe"), ("server", "#/hilfe")):
            e = self._eintrag({"sync_app_neueste": self.NEU, "plattform": plattform}, "update-anderes-geraet")
            self.assertEqual((e["stufe"], e["knopf"], e["ziel"]), ("info", "Aktualisieren", ziel), plattform)
            self.assertEqual(e["text"], f"Ein anderes Gerät nutzt schon Version {self.NEU}. Bitte auch hier aktualisieren.")


def form(eintraege):
    """Einträge als Tupel (id, stufe, text, knopf, ziel)."""
    return [(e["id"], e["stufe"], e["text"], e["knopf"], e["ziel"]) for e in eintraege]


def ohne_ziel(eintraege):
    """Einträge als Tupel (id, stufe, text, knopf): die Ziele der Synchronisierung stellt K2 um (#/sync)."""
    return [(e["id"], e["stufe"], e["text"], e["knopf"]) for e in eintraege]


MUT_HEUTE = date(2031, 6, 18)


class ZutunGenau(unittest.TestCase):
    """Mutationsprobe zutun.py (scratchpad mutation/weitere-vorschlag, 17 Tests, an den heutigen Stand angepasst): genaue Texte, Knöpfe
    und Ziele je Eintrag, Ein- und Mehrzahl, Grenzen (31 Tage Lücke, Saldo genau an der Grenze), Module urlaub und horest."""

    def tearDown(self):
        """Regeln zurück auf den Standard."""
        konfig.zuruecksetzen()

    def test_tage_ein_und_mehrzahl(self):
        self.assertEqual([zutun._tage(n) for n in (1, 2, 0, 1.5, 3.0)], ["1 Tag", "2 Tage", "0 Tage", "1,5 Tage", "3 Tage"])

    def test_sync_rot_genau(self):
        stand = {"ziel": {"eingerichtet": True}, "passwort": False, "server_anmeldung": {"fehler": "gibt-es-nicht"}, "letzter": {"ok": False}, "konflikte": [{}]}
        self.assertEqual(ohne_ziel(zutun._sync(MUT_HEUTE, stand)), [
            ("abgleich-passwort", "rot", "Zum Synchronisieren fehlt das Passwort.", "Passwort eingeben"),
            ("abgleich-anmeldung", "rot", zutun.ANMELDUNG_UNBEKANNT, "Anmelden"),
            ("abgleich-fehler", "rot", zutun.SYNC_FEHLER, "Ansehen"),
            ("abgleich-konflikte", "rot", "Ein Konflikt nach dem Synchronisieren.", "Entscheiden")])
        stand["konflikte"] = [{}, {}]
        self.assertIn("2 Konflikte nach dem Synchronisieren.", [e["text"] for e in zutun._sync(MUT_HEUTE, stand)])

    def test_sync_alt_genau(self):
        r = zutun._sync(MUT_HEUTE, {"ziel": {"eingerichtet": True}, "passwort": True, "letzter": {"ok": True, "zeit": "2031-06-10T08:00:00"}})
        self.assertEqual(ohne_ziel(r), [("abgleich-alt", "gelb", "Seit 8 Tagen nicht synchronisiert (zuletzt am 10.06.2031).", "Synchronisieren")])

    def test_eigene_ablage_mit_passwort_gilt_als_begonnen(self):
        self.assertTrue(zutun._sync_eingerichtet({"ziel": {"eingerichtet": True, "art": "lokal"}, "passwort": True}))
        self.assertFalse(zutun._sync_eingerichtet({"ziel": {"eingerichtet": True, "art": "lokal"}}))
        self.assertFalse(zutun._sync_eingerichtet({"ziel": {"eingerichtet": True, "art": "browser"}, "passwort": False}))   # Speicher der Web-App
        self.assertFalse(zutun._sync_eingerichtet({"ziel": {"eingerichtet": True, "art": "browser"}, "passwort": True}))    # dasselbe Passwort schützt die Sicherung
        self.assertTrue(zutun._sync_eingerichtet({"ziel": {"eingerichtet": True, "art": "browser"}, "letzter": {"ok": True}}))
        self.assertTrue(zutun._sync_eingerichtet({"ziel": {"eingerichtet": True, "art": "drive"}}))   # Google Drive wählt die Person selbst

    def test_sicherung_genau(self):
        db = frisch()
        db.tag_setzen(date(2030, 12, 1), 0, 480, "", "")
        self.assertEqual(form(zutun._sicherung(db, MUT_HEUTE, {"letzte_sicherung": ""})),
                         [("sicherung-nie", "rot", "Deine Daten sind noch nie gesichert.", "Jetzt sichern", "#/sicherung")])
        self.assertEqual(form(zutun._sicherung(db, MUT_HEUTE, {"letzte_sicherung": "2030-12-01"})),
                         [("sicherung-alt", "rot", "Letzte Sicherung am 01.12.2030, vor 199 Tagen.", "Jetzt sichern", "#/sicherung")])

    def test_stempel_genau(self):
        db = frisch()
        db.stempel_setzen("ho", datetime(2031, 6, 17, 8, 5))
        self.assertEqual(form(zutun._stempel(db, MUT_HEUTE)),
                         [("stempel-offen", "rot", "Die Stempeluhr läuft seit 17.06., 08:05 Uhr: Gehen nachtragen.", "Gehen nachtragen", "#/start/stempel")])

    def test_attest_genau(self):
        with mock.patch.object(bericht, "krank", side_effect=lambda db, j, heute=None: {"attest_fehlt": 2 if j == MUT_HEUTE.year else 0}):   # _attest fragt Vorjahr und Jahr ab
            self.assertEqual(form(zutun._attest(frisch(), MUT_HEUTE)),
                             [("attest-fehlt", "rot", "2 Tage krank ohne Attest, länger als 3 Tage: Attest fehlt.", "Attest eintragen", "#/krank")])

    def test_verfall_genau(self):
        db = frisch()
        db.konto_setzen(2028, 5)
        self.assertEqual(form(zutun._verfall(db, date(2031, 11, 1))),
                         [("urlaub-verfaellt-2028", "gelb", "5 Tage angesparter Urlaub aus 2028 verfallen am 31.12.2031 (in 60 Tagen).", "Urlaub planen", "#/urlaub/planung")])

    def test_modul_urlaub_aus_auch_kein_verfall(self):
        db = frisch()
        db.konto_setzen(2028, 5)
        konfig.aendern({"module_aus": ["urlaub"]}, "rueckwirkend")
        self.assertFalse([e for e in zutun.eintraege(db, date(2031, 11, 1), {}) if e["id"].startswith("urlaub-verfaellt")])

    def test_admin_genau(self):
        self.assertEqual(form(zutun._admin({"passwort_offen": 1, "papierkorb": 1})), [
            ("admin-passwort-offen", "info", "1 Konto wartet auf ein Passwort.", "Verwalten", "#/einstellungen/geraete"),
            ("admin-papierkorb", "info", "1 Eintrag liegt im Papierkorb.", "Verwalten", "#/einstellungen/geraete")])
        self.assertEqual([e["text"] for e in zutun._admin({"passwort_offen": 2, "papierkorb": 3})],
                         ["2 Konten warten auf ein Passwort.", "3 Einträge liegen im Papierkorb."])
        self.assertEqual(zutun._admin({}), [])
        self.assertEqual(zutun._admin({"passwort_offen": None, "papierkorb": None}), [])

    def test_genau_31_tage_zurueck(self):
        db = frisch()
        db.tag_setzen(date(2031, 1, 6), 0, 480, "", "")
        self.assertEqual(min(zutun.fehlende_tage(db, date(2031, 6, 20))), date(2031, 5, 20))      # Fr minus 31 Tage = Di 20.05., der Mo davor zählt nicht

    def test_leere_datenbank_ist_leere_liste(self):
        self.assertEqual(zutun.fehlende_tage(frisch(), MUT_HEUTE), [])

    def test_ab_dem_ersten_nicht_dem_letzten_eintrag(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
        db.tag_setzen(date(2031, 6, 10), 0, 480, "", "")
        self.assertEqual(zutun.fehlende_tage(db, date(2031, 6, 12)),
                         [date(2031, 6, 3), date(2031, 6, 4), date(2031, 6, 5), date(2031, 6, 6), date(2031, 6, 9), date(2031, 6, 11)])

    def test_ein_arbeitstag_genau(self):
        db = frisch()
        db.tag_setzen(date(2031, 6, 16), 0, 480, "", "")
        self.assertEqual(form(zutun._luecken(db, MUT_HEUTE)),
                         [("tage-fehlen", "gelb", "1 Arbeitstag ohne Eintrag (seit 17.06.)", "Nachtragen", "#/tag/2031-06-17/bearbeiten")])

    def test_quote_rot_ganzes_jahr_und_ziel_nach_modul(self):
        with mock.patch.object(bericht, "jahr_nicht_zu_halten", return_value=True) as rot:     # rot nur, wenn das Jahr nicht mehr zu halten ist
            self.assertEqual(form(zutun._quote(frisch(), MUT_HEUTE, True)), [("quote-grenze", "rot", "Homeoffice 2031 über 80 %.", "Ansehen", "#/horest")])
            self.assertEqual(rot.call_args.args[1], MUT_HEUTE)
            self.assertEqual(zutun._quote(frisch(), MUT_HEUTE, False)[0]["ziel"], "#/jahr")
            konfig.aendern({"module_aus": [], "ho_modus": "ohne"}, "rueckwirkend")
            self.assertEqual(zutun._quote(frisch(), MUT_HEUTE, True), [])

    def test_prognose_gelb(self):
        ueber = {"status": "ueber", "quote_ende": "85,0 %"}
        with mock.patch.object(bericht, "jahr_nicht_zu_halten", return_value=False), mock.patch.object(bericht, "prognose", return_value=ueber):
            self.assertEqual(form(zutun._quote(frisch(), MUT_HEUTE, True)),
                             [("quote-grenze", "gelb", "Prognose 2031 über 80 % Homeoffice (85,0 %).", "Ansehen", "#/horest")])
        for p in ({"status": "unter", "quote_ende": "50,0 %"}, None):                  # None: keine Hochrechnung möglich
            with mock.patch.object(bericht, "jahr_nicht_zu_halten", return_value=False), mock.patch.object(bericht, "prognose", return_value=p):
                self.assertEqual(zutun._quote(frisch(), MUT_HEUTE, True), [])

    def test_saldo_genau_an_der_grenze(self):
        db = frisch()
        db.meta_setzen("gleitzeit_start_min", str(40 * 60))
        self.assertEqual(zutun._saldo(db, MUT_HEUTE), [])
        db.meta_setzen("gleitzeit_start_min", str(40 * 60 + 1))
        self.assertEqual(form(zutun._saldo(db, MUT_HEUTE)),
                         [("saldo-grenze", "gelb", "Gleitzeit-Konto +40:01 Stunden, mehr als 40:00 Stunden im Plus.", "Woche ansehen", "#/woche")])

    def test_saldo_im_zeitformat_dezimal(self):
        """Regel „zeitformat“ dezimal: Saldo und Grenze als Stunden mit Komma, auch im Minus (Befund Codeprüfung Phase 2)."""
        konfig.aendern({"zeitformat": "dezimal"}, "rueckwirkend")
        db = frisch()
        db.meta_setzen("gleitzeit_start_min", str(40 * 60 + 30))
        self.assertEqual(zutun._saldo(db, MUT_HEUTE)[0]["text"], "Gleitzeit-Konto +40,50 Stunden, mehr als 40,00 Stunden im Plus.")
        db.meta_setzen("gleitzeit_start_min", str(-41 * 60))
        self.assertEqual(zutun._saldo(db, MUT_HEUTE)[0]["text"], "Gleitzeit-Konto −41,00 Stunden, mehr als 40,00 Stunden im Minus.")


class OhneVermerkPruefen(unittest.TestCase):
    """„Zu tun“ kennt den Hinweis vermerk-pruefen nicht mehr (Vermerk entfernt am 26.11.2026), auch nicht für Tage mit alter, belegter Spalte."""

    def test_kein_hinweis(self):
        db = frisch()
        db.tag_setzen(date(2026, 11, 12), 0, 480, "", "")
        with sqlite3.connect(db.pfad) as con:
            con.execute("ALTER TABLE tag ADD COLUMN vermerk TEXT NOT NULL DEFAULT ''")
            con.execute("UPDATE tag SET vermerk='dienstreise'")
        db._geaendert()
        self.assertIsNone(eintrag(db, date(2026, 11, 20), "vermerk-pruefen"))


def vorjahr_mit_rest(rest: float = 7, jahr: int = 2027) -> Db:
    """Datenbank mit einem Arbeitstag im Jahr „jahr“ und Anspruch „rest“: Der Resturlaub des Jahres ist dann genau „rest“."""
    db = frisch()
    db.tag_setzen(date(jahr, 3, 1), 0, 480, "", "")
    db.jahr_setzen(jahr, rest, [])
    return db


def schritte(karte) -> dict:
    """Schritte der Jahreswechsel-Karte als {id: erledigt}."""
    return {s["id"]: s["erledigt"] for s in karte["schritte"]}


class Jahreswechsel(unittest.TestCase):
    """Jahreswechsel-Helfer (funktionen.md 4): Karte vom 1. bis 31. Januar, Schritte je Modul, Ansparen in einem Zug, uebertrag-pruefen."""
    JANUAR = date(2028, 1, 10)                                # 2028 ist ein Schaltjahr

    def setUp(self):
        """Stichjahr der Frist-Regel nach hinten: hier gilt noch das Ansparen von Hand."""
        alt = mock.patch("kern.urlaub.FRIST_AB_HERKUNFT", 3000)    # altes Ansparen von Hand (gilt nur für Vorjahre vor der Frist-Regel)
        alt.start()
        self.addCleanup(alt.stop)

    def tearDown(self):
        """Regeln zurück auf den Standard."""
        konfig.zuruecksetzen()

    def test_nur_im_januar(self):
        db = vorjahr_mit_rest()
        for heute, da in ((date(2027, 12, 31), False), (date(2028, 1, 1), True), (date(2028, 1, 31), True), (date(2028, 2, 1), False),
                          (date(2028, 2, 29), False)):
            self.assertEqual(zutun.jahreswechsel(db, heute, {}) is not None, da, heute)

    def test_form_und_texte(self):
        db = vorjahr_mit_rest()
        k = zutun.jahreswechsel(db, self.JANUAR, {})
        self.assertEqual((k["jahr"], k["rest_urlaub"]), (2027, 7))
        self.assertEqual([s["id"] for s in k["schritte"]], ["ansparen", "gleitzeit", "steuer", "sicherung"])
        for s in k["schritte"]:
            self.assertEqual(set(s), {"id", "text", "erledigt", "knopf", "ziel"})
            self.assertFalse(s["erledigt"], s["id"])
        texte = {s["id"]: s["text"] for s in k["schritte"]}
        self.assertEqual(texte["ansparen"], "Resturlaub 2027: 7 Tage. Wie viele davon ansparen? (höchstens 7)")
        self.assertTrue(texte["gleitzeit"].startswith("Gleitzeit-Konto am 31.12.2027: "), texte["gleitzeit"])
        self.assertEqual(texte["steuer"], "Homeoffice-Übersicht 2027 für die Steuer herunterladen")
        self.assertEqual({s["id"]: s["ziel"] for s in k["schritte"]}["steuer"], "api/steuer/2027.pdf")

    def ansparen_text(self, db):
        """Text des Schritts „ansparen“ der Karte im Januar 2028, None ohne den Schritt."""
        return {s["id"]: s["text"] for s in zutun.jahreswechsel(db, self.JANUAR, {})["schritte"]}.get("ansparen")

    def startwerte(self, db, ab: str, urlaub: int = 0):
        """„Erfassung gültig ab“ mit Start-Urlaub setzen (ohne Sicherungskopie)."""
        db.startwerte_setzen({"ab": ab, "ho_min": 0, "dst_min": 0, "urlaub": urlaub, "gleittage": 0, "krank": 0, "kind_krank": 0,
                              "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)

    def test_ansparen_grenze_wie_beim_ansparen(self):
        """Text und Grenze kommen aus uebertrag_auto wie bei jahreswechsel_ansparen: höchstens der Rest, nie mehr als 15; 0,5 Tage ergeben 0."""
        for rest, grenze in ((7, 7), (15, 15), (20, 15), (0.5, 0)):
            with self.subTest(rest=rest):
                self.assertEqual(self.ansparen_text(vorjahr_mit_rest(rest)),
                                 f"Resturlaub 2027: {zutun._tage(rest)}. Wie viele davon ansparen? (höchstens {grenze})")

    def test_vorjahr_vor_erfassung_ab_ohne_ansparen(self):
        """„Erfassung gültig ab“ am 1.1. des neuen Jahres oder später im Januar: Das Vorjahr zählt nicht (R6), der Schritt Ansparen fehlt,
        die übrigen Schritte bleiben. Ab am 31.12. des Vorjahres: Das Vorjahr zählt (Rest 7 − Start-Urlaub 2), der Schritt bleibt."""
        for ab in ("2028-01-01", "2028-01-09"):
            with self.subTest(ab=ab):
                db = vorjahr_mit_rest()
                self.startwerte(db, ab)
                k = zutun.jahreswechsel(db, self.JANUAR, {})
                self.assertEqual([s["id"] for s in k["schritte"]], ["gleitzeit", "steuer", "sicherung"])
        db = vorjahr_mit_rest()
        self.startwerte(db, "2027-12-31", urlaub=2)
        self.assertEqual(self.ansparen_text(db), "Resturlaub 2027: 5 Tage. Wie viele davon ansparen? (höchstens 5)")

    def test_gleitzeit_im_zeitformat_dezimal(self):
        """Schritt „gleitzeit“ zeigt den Stand am 31.12. im Zeitformat der Regel (dezimal), über den Jahreswechsel ins Schaltjahr."""
        konfig.aendern({"zeitformat": "dezimal"}, "rueckwirkend")
        db = vorjahr_mit_rest()
        db.meta_setzen("gleitzeit_start_min", str(12 * 60 + 30))
        texte = {s["id"]: s["text"] for s in zutun.jahreswechsel(db, self.JANUAR, {})["schritte"]}
        self.assertRegex(texte["gleitzeit"], r"^Gleitzeit-Konto am 31\.12\.2027: [+−]\d+,\d\d Stunden\. ")

    def test_vorjahr_leer_keine_karte(self):
        db = frisch()
        db.tag_setzen(date(2028, 1, 3), 0, 480, "", "")
        self.assertIsNone(zutun.jahreswechsel(db, self.JANUAR, {}))

    def test_rest_null_ansparen_erledigt(self):
        self.assertTrue(schritte(zutun.jahreswechsel(vorjahr_mit_rest(0), self.JANUAR, {}))["ansparen"])

    def test_uebertrag_von_hand_oder_konto_ansparen_erledigt(self):
        db = vorjahr_mit_rest()
        db.uebertrag_setzen(2028, 3)
        self.assertTrue(schritte(zutun.jahreswechsel(db, self.JANUAR, {}))["ansparen"])
        db = vorjahr_mit_rest()
        db.konto_setzen(2027, 2)
        self.assertTrue(schritte(zutun.jahreswechsel(db, self.JANUAR, {}))["ansparen"])

    def test_sicherung_im_neuen_jahr_erledigt(self):
        db = vorjahr_mit_rest()
        self.assertFalse(schritte(zutun.jahreswechsel(db, self.JANUAR, {"letzte_sicherung": "2027-12-31"}))["sicherung"])
        self.assertTrue(schritte(zutun.jahreswechsel(db, self.JANUAR, {"letzte_sicherung": "2028-01-01"}))["sicherung"])

    def test_module_aus_schritt_fehlt(self):
        db = vorjahr_mit_rest()
        konfig.aendern({"module_aus": ["gleitzeit"]}, "rueckwirkend")
        self.assertEqual([s["id"] for s in zutun.jahreswechsel(db, self.JANUAR, {})["schritte"]], ["ansparen", "steuer", "sicherung"])
        konfig.aendern({"module_aus": ["angespart", "gleitzeit", "sicherung"], "ho_modus": "kein"}, "rueckwirkend")
        self.assertIsNone(zutun.jahreswechsel(db, self.JANUAR, {}))      # kein Schritt übrig

    def test_alle_erledigt_oder_ausgeblendet_keine_karte(self):
        db = vorjahr_mit_rest()
        for schritt in ("gleitzeit", "steuer", "sicherung"):
            db.jahreswechsel_abhaken(2027, schritt)
        self.assertIsNotNone(zutun.jahreswechsel(db, self.JANUAR, {}))
        db.jahreswechsel_abhaken(2027, "ansparen")
        self.assertIsNone(zutun.jahreswechsel(db, self.JANUAR, {}))
        db = vorjahr_mit_rest()
        db.jahreswechsel_abhaken(2027, "aus")
        self.assertIsNone(zutun.jahreswechsel(db, self.JANUAR, {}))

    def test_ansparen_5_von_7(self):
        db = vorjahr_mit_rest()
        vorher = bericht.urlaub_stand(db, 2028)["rest"]
        zutun.jahreswechsel_ansparen(db, self.JANUAR, 5)
        self.assertEqual([(k.herkunft, k.tage) for k in db.konten()], [(2027, 5)])
        stand = bericht.urlaub_stand(db, 2028)
        self.assertEqual((stand["uebertrag"], stand["uebertrag_hand"], stand["rest"]), (2, True, vorher - 5))
        self.assertIn("ansparen", db.jahreswechsel_erledigt(2027))

    def test_ansparen_fehler(self):
        for tage in (16, 8, -1, 2.5, True, "5", None):        # über ANSPAR_MAX, über dem Rest, negativ, halb, kein int
            with self.assertRaises(ValueError, msg=repr(tage)):
                zutun.jahreswechsel_ansparen(vorjahr_mit_rest(), self.JANUAR, tage)
        db = vorjahr_mit_rest()
        zutun.jahreswechsel_ansparen(db, self.JANUAR, 5)
        with self.assertRaises(ValueError):
            zutun.jahreswechsel_ansparen(db, self.JANUAR, 1)    # doppelt
        db = vorjahr_mit_rest()
        db.konto_setzen(2027, 3)
        with self.assertRaisesRegex(ValueError, "Für 2027 ist schon ein Konto angelegt."):
            zutun.jahreswechsel_ansparen(db, self.JANUAR, 1)

    def test_ansparen_in_einem_zug(self):
        """Bricht der letzte Schreibschritt (Merker) ab, ist weder Übertrag noch Konto geschrieben; danach klappt das Ansparen."""
        db = vorjahr_mit_rest()
        with mock.patch.object(Db, "_meta_schreiben", side_effect=RuntimeError("Absturz")), self.assertRaises(RuntimeError):
            zutun.jahreswechsel_ansparen(db, self.JANUAR, 5)
        self.assertEqual((db.konten(), db.jahr_einstellung(2028)["uebertrag"], db.jahreswechsel_erledigt(2027)), ([], None, set()))
        self.assertEqual(zutun.jahreswechsel_ansparen(db, self.JANUAR, 5), {"ok": True, "konto": 5, "uebertrag": 2})
        self.assertEqual(([(k.herkunft, k.tage) for k in db.konten()], db.jahr_einstellung(2028)["uebertrag"]), ([(2027, 5)], 2))
        self.assertIn("ansparen", db.jahreswechsel_erledigt(2027))

    def test_ansparen_null_hakt_nur_ab(self):
        db = vorjahr_mit_rest()
        zutun.jahreswechsel_ansparen(db, self.JANUAR, 0)
        self.assertEqual((db.konten(), db.jahr_einstellung(2028)["uebertrag"], db.jahreswechsel_erledigt(2027)), ([], None, {"ansparen"}))

    def test_vorjahr_nach_ansparen_geaendert(self):
        db = vorjahr_mit_rest()
        zutun.jahreswechsel_ansparen(db, self.JANUAR, 5)
        self.assertIsNone(eintrag(db, self.JANUAR, "uebertrag-pruefen"))
        db.tag_setzen(date(2027, 12, 20), 0, 0, "urlaub", "")
        e = eintrag(db, date(2028, 3, 1), "uebertrag-pruefen")       # gilt auch nach Januar
        self.assertEqual(form([e]), [("uebertrag-pruefen", "gelb", "Resturlaub aus 2027 hat sich geändert: Übertrag jetzt 1 statt 2 Tage?", "Ansehen", "#/urlaub")])
        db.uebertrag_setzen(2028, 1)
        self.assertIsNone(eintrag(db, date(2028, 3, 1), "uebertrag-pruefen"))

    def test_uebertrag_bewusst_von_hand_geaendert(self):
        """Nach dem Ansparen (Konto 5, Übertrag 2) setzt die Person den Übertrag bewusst auf 3, das Vorjahr bleibt gleich: kein Hinweis,
        auch nicht am 31.12. des Schaltjahres. Ändert sich danach das Vorjahr, meldet sich der Hinweis wieder."""
        db = vorjahr_mit_rest()
        zutun.jahreswechsel_ansparen(db, self.JANUAR, 5)
        db.uebertrag_setzen(2028, 3)
        for heute in (self.JANUAR, date(2028, 2, 29), date(2028, 12, 31)):
            self.assertIsNone(eintrag(db, heute, "uebertrag-pruefen"), heute)
        db.tag_setzen(date(2027, 12, 20), 0, 0, "urlaub", "")
        self.assertIsNotNone(eintrag(db, date(2028, 3, 1), "uebertrag-pruefen"))

    def test_uebertrag_ohne_merkwert_wie_bisher(self):
        """Angespart mit einer älteren Fassung (kein gemerkter automatischer Übertrag) oder unlesbarer Wert: Der Hinweis prüft wie bisher nur
        Übertrag gegen automatisch − Konto. Ansparen mit 0 Tagen merkt nichts."""
        for wert in (None, "kaputt"):
            with self.subTest(wert=wert):
                db = vorjahr_mit_rest()
                zutun.jahreswechsel_ansparen(db, self.JANUAR, 5)
                db.meta_loeschen(ANSPAREN_AUTO.format(2027))
                if wert:
                    db.meta_setzen(ANSPAREN_AUTO.format(2027), wert)
                db.uebertrag_setzen(2028, 3)
                self.assertIsNotNone(eintrag(db, date(2028, 3, 1), "uebertrag-pruefen"))
        db = vorjahr_mit_rest()
        zutun.jahreswechsel_ansparen(db, self.JANUAR, 0)
        self.assertIsNone(db.ansparen_auto(2027))


class FesterTag(date):
    """date mit festem heute (10.01.2028) für die Routen des Jahreswechsels."""

    @classmethod
    def today(cls):
        """Fester Tag im Januar."""
        return cls(2028, 1, 10)


class JahreswechselRouten(MitDienst):
    """GET /api/jahreswechsel, POST /api/jahreswechsel/ansparen und /erledigt (funktionen.md 4, Schnittstellen)."""

    def setUp(self):
        """Dienst mit Vorjahr 2027 (Rest 7) und festem heute im Januar 2028."""
        super().setUp()
        alt = mock.patch("kern.urlaub.FRIST_AB_HERKUNFT", 3000)    # altes Ansparen von Hand (gilt nur für Vorjahre vor der Frist-Regel)
        alt.start()
        self.addCleanup(alt.stop)
        self.db.tag_setzen(date(2027, 3, 1), 0, 480, "", "")
        self.db.jahr_setzen(2027, 7, [])
        patcher = mock.patch.object(routen_urlaub, "date", FesterTag)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_karte_ansparen_erledigt(self):
        s, k = self.js("GET", "/api/jahreswechsel")
        self.assertEqual((s, k["jahr"], k["rest_urlaub"]), (200, 2027, 7))
        s, a = self.js("POST", "/api/jahreswechsel/ansparen", {"tage": 5})
        self.assertEqual((s, a), (200, {"ok": True, "konto": 5, "uebertrag": 2}))
        self.assertEqual(self.js("POST", "/api/jahreswechsel/ansparen", {"tage": 1})[0], 400)
        self.assertEqual(self.js("POST", "/api/jahreswechsel/erledigt", {"id": "steuer"}), (200, {"ok": True}))
        self.assertTrue(schritte(self.js("GET", "/api/jahreswechsel")[1])["steuer"])
        self.assertEqual(self.js("POST", "/api/jahreswechsel/erledigt", {"id": "aus"})[0], 200)
        self.assertEqual(self.js("GET", "/api/jahreswechsel"), (200, None))

    def test_demo_null(self):
        s, _, b = self.roh("GET", "/api/jahreswechsel", kopf={"Cookie": "ho_demo=1"})
        self.assertEqual((s, b), (200, b"null"))


class DatenPruefenRoute(MitDienst):
    """GET /api/pruefen (funktionen.md 10): Funde mit schwere, ändert nichts."""

    def test_funde_ohne_aenderung(self):
        self.db.tag_setzen(date(2026, 11, 3), 0, 240, "urlaub", "")
        gen = self.db.gen
        s, r = self.js("GET", "/api/pruefen")
        self.assertEqual((s, set(r)), (200, {"funde", "ignoriert", "tage", "mehr"}))
        self.assertEqual([(f["id"], f["schwere"], f["ziel"]) for f in r["funde"]], [("doppelt", "fehler", "#/tag/2026-11-03")])
        self.assertEqual(self.db.gen, gen)


class ZeitformatDerExporte(MitDienst):
    """Exporte und Monatsnachweis im Zeitformat, das heute gilt (konfig.CFG, funktionen.md 0.8), nicht in dem des Monats."""

    def setUp(self):
        """Ein Arbeitstag im März 2025, Zeitformat „dezimal“ erst ab heute."""
        super().setUp()
        self.db.tag_setzen(date(2025, 3, 3), 450, 0, "", "")
        konfig.aendern({"zeitformat": "dezimal"})
        self.addCleanup(konfig.zuruecksetzen)

    def test_alle_tage(self):
        s, r = self.js("GET", "/api/export.json")
        self.assertEqual((s, r["tage"][0]["ho"]), (200, "7,50"))

    def test_monatsnachweis(self):
        s, r = self.js("GET", "/api/monatsnachweis/2025/3")
        self.assertEqual((s, r["summe"]["stunden"]), (200, "7,50"))

    def test_monat_pdf_parameter(self):
        from ausgabe import dokument
        with mock.patch.object(dokument, "monat_dokument", wraps=dokument.monat_dokument) as m:
            dokument.monat_pdf(self.db, 2025, 3, "dezimal")
        self.assertEqual(m.call_args.args[3:], ("dezimal",))

    def test_woche(self):
        """Die Woche (GET /api/woche, KW 10/2025 mit dem 03.03.) steht im Zeitformat, das heute gilt."""
        s, r = self.js("GET", "/api/woche/2025/10")
        self.assertEqual((s, r["ist"], r["tage"][0]["ist"]), (200, "7,50", "7,50"))

    def test_gleitzeit_und_freizeit(self):
        """Gleitzeit- und Freizeitkonto (GET und PUT) stehen im Zeitformat, das heute gilt; der Stand wird weiter als hh:mm eingegeben."""
        for methode, pfad, daten in (("GET", "/api/gleitzeit", None), ("GET", "/api/freizeit", None),
                                     ("PUT", "/api/gleitzeit", {"stand": "01:30"}), ("PUT", "/api/freizeit", {"stand": "-00:30"})):
            with self.subTest(methode=methode, pfad=pfad):
                s, r = self.js(methode, pfad, daten)
                self.assertEqual(s, 200, r)
                self.assertRegex(r["konto"], r"^[+−]\d+,\d\d$")

    def test_steuer_xlsx_route(self):
        """GET /api/steuer/J.xlsx übergibt das Zeitformat, das heute gilt (Block der Startwerte, bericht._start_zeilen)."""
        from ausgabe import dokument
        with mock.patch.object(dokument, "steuer_xlsx", return_value=b"x") as x:
            self.assertEqual(self.roh("GET", "/api/steuer/2025.xlsx")[0], 200)
        self.assertEqual(x.call_args.args[1:], ("dezimal",))

    def test_monat_pdf_route(self):
        """GET /api/monat/J/M.pdf übergibt das Zeitformat an dokument.monat_pdf."""
        from ausgabe import dokument
        with mock.patch.object(dokument, "monat_pdf", return_value=b"%PDF") as m:
            self.assertEqual(self.roh("GET", "/api/monat/2025/3.pdf")[0], 200)
        self.assertEqual(m.call_args.args[3:], ("dezimal",))


class ExportFormate(MitDienst):
    """Nur noch nützliche Export-Formate (Entscheidung des Entwicklers, 25.11.2026): PDF, Excel, CSV, Word nur beim Monatsnachweis, Kalender.
    ODT, ODS, Markdown, Text, JSON und XML gibt es nicht mehr als Datei; ihre Wege liefern 404 ohne Details."""
    BLEIBEN = ("/api/monat/2026/11.pdf", "/api/monat/2026/11.xlsx", "/api/monat/2026/11.csv", "/api/steuer/2026.pdf", "/api/steuer/2026.xlsx",
               "/api/export.csv", MONAT + ".pdf", MONAT + ".docx", "/api/kalender/2026.ics")
    WEG = tuple(f"/api/monat/2026/11{e}" for e in (".docx", ".odt", ".ods", ".md", ".txt", ".json", ".xml"))         + tuple(f"/api/steuer/2026{e}" for e in (".docx", ".odt", ".ods", ".md", ".txt", ".json", ".xml", ".csv")) + ("/api/export.xml",)

    def setUp(self):
        """Ein Tag im Homeoffice und einer im Büro im November 2026."""
        super().setUp()
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", "")
        self.db.tag_setzen(date(2026, 11, 3), 0, 450, "", "")

    def test_bleibende_formate(self):
        for pfad in self.BLEIBEN:
            with self.subTest(pfad=pfad):
                self.assertEqual(self.roh("GET", pfad)[0], 200)

    def test_entfallene_formate_404_ohne_details(self):
        for pfad in self.WEG:
            with self.subTest(pfad=pfad):
                self.assertEqual(self.js("GET", pfad), (404, {"fehler": "Nicht gefunden"}))

    def test_alle_tage_bleibt_fuer_die_vorschau(self):
        """Die Seite Export liest die Tage für Vorschau und Kalender weiter über GET /api/export.json (kein Knopf mehr)."""
        s, r = self.js("GET", "/api/export.json")
        self.assertEqual((s, [t["datum"] for t in r["tage"]]), (200, ["2026-11-02", "2026-11-03"]))

    def test_nur_csv_als_download(self):
        """/api/export.json sind nur Daten der Seite (ohne Content-Disposition), /api/export.csv bleibt ein Download mit Dateinamen."""
        s, kopf, _ = self.roh("GET", "/api/export.json")
        self.assertEqual(s, 200)
        self.assertNotIn("Content-Disposition", kopf)
        s, kopf, _ = self.roh("GET", "/api/export.csv")
        self.assertEqual(s, 200)
        self.assertRegex(kopf["Content-Disposition"], r'^attachment; filename="zeiterfassung-alle-tage-\d{4}-\d{2}-\d{2}\.csv"$')

    def test_monat_excel(self):
        """Monat als Excel-Mappe: Blätter Kennzahlen und Tage wie im PDF, Dateiname wie die anderen Monatsdateien."""
        s, kopf, roh = self.roh("GET", "/api/monat/2026/11.xlsx")
        self.assertEqual((s, kopf["Content-Type"]), (200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
        self.assertIn('filename="Zeiterfassung-2026-11.xlsx"', kopf["Content-Disposition"])
        mappe = zipfile.ZipFile(io.BytesIO(roh))
        blaetter = "".join(mappe.read(n).decode("utf-8") for n in sorted(mappe.namelist()) if n.startswith("xl/worksheets/"))
        for text in ("HO-Quote", "2. Mo", "08:00", "07:30"):
            self.assertIn(text, blaetter)

    def test_monat_excel_zeitformat(self):
        """Die Excel-Mappe des Monats steht im Zeitformat, das heute gilt."""
        konfig.aendern({"zeitformat": "dezimal"})
        self.addCleanup(konfig.zuruecksetzen)
        mappe = zipfile.ZipFile(io.BytesIO(self.roh("GET", "/api/monat/2026/11.xlsx")[2]))
        self.assertIn("7,50", "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist() if n.startswith("xl/worksheets/")))

    def test_entfallenes_modul_still_ignoriert(self):
        """Das Modul „Export: Markdown und Text“ gibt es nicht mehr: alte Listen (Sicherung, Synchronisierung, ältere Oberfläche) gehen ohne Fehler durch."""
        self.assertNotIn("ex_text", konfig.MODULE)
        self.assertEqual(konfig.pruefen({"module_aus": ["ex_text", "ex_daten"]})["module_aus"], ["ex_daten"])
        self.assertEqual(konfig.pruefen({"module_aus": ["ex_text", "ex_pdf"]}, gespeichert=True)["module_aus"], ["ex_pdf"])
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"module_aus": ["gibtsnicht"]})


if __name__ == "__main__":
    unittest.main()
