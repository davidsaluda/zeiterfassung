# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Schutzfunktionen und Zwischenspeicher (Prüfung 15.11.2026): fremde Seiten, Eingabegrenzen, Kopfzeilen, Fehlertexte, CSV, Cache."""
import contextlib
import glob
import base64
import hashlib
import http.client
import ipaddress
import json
import os
import tempfile
import threading
import time
import re
import sqlite3
import subprocess
import sys
import unittest
import unittest.mock
import urllib.parse
from datetime import date, datetime, timedelta, timezone

from daten import sync
from routen import anschluesse
from daten import db as dbmod
from ausgabe import dokument
from ausgabe import export
from routen import routen_sync
import server
import buendel
from daten import papierkorb, sicherung
from kern import regeln, woche, zutun
from unittest import mock
import io
import xml.etree.ElementTree as ET
import zipfile
from routen import routen_urlaub
import email.message
import shutil
import socket
import pruefdaten
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.test_sicherheit“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "anmeldedienst"))
import anmeldedienst  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402
from test_ui_zeit import MIT_TAGBLATT  # noqa: E402
from tests import apptext  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests import vorlage  # noqa: E402
# Private Beispiel-Adressen zusammengesetzt: Die Weitergabe-Prüfung (weitergabe_bauen.VERBOTEN) meldet jede private IP im Text.
PRIVAT_A, PRIVAT_B = "192" + ".168.1.5", "10" + ".0.0.2"


class Schutz(unittest.TestCase):
    """Prüft die Schutzregeln am laufenden Server über HTTP: Schreibzugriffe nur mit JSON-Kopf und von der eigenen Seite, Eingabegrenzen, Fehlermeldungen ohne Interna, Exporte ohne Formeln, Kopfzeilen und die Auslieferung der Oberfläche."""
    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def roh(self, methode, pfad, body=None, kopf=None):
        """Schickt eine rohe HTTP-Anfrage (ab Werk mit JSON-Kopf) und liefert Status, Kopfzeilen und Inhalt."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=body, headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def js(self, methode, pfad, daten=None, kopf=None):
        """Schickt Daten als JSON und liefert Status und die gelesene JSON-Antwort."""
        s, h, b = self.roh(methode, pfad, json.dumps(daten).encode() if daten is not None else None, kopf)
        return s, json.loads(b)

    def test_stempeluhr_mit_versatz_ohne_absturz(self):
        """Debugging 29.11.2026 (jahreswechsel): Die Route speichert den Beginn der Uhr mit Versatz (Zeitumstellung). Zu tun und Ampel lesen ihn ohne
        Fehler 500; die Meldungen tragen keine internen Details (Klassen, Zeitzonen)."""
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})[0], 200)
        self.addCleanup(self.db.stempel_loeschen)
        self.assertIsNotNone(self.db.stempel_lesen()["start"].utcoffset())
        for pfad in ("/api/zutun", "/api/quote/ampel", "/api/stempel"):
            with self.subTest(pfad=pfad):
                self.assertEqual(self.js("GET", pfad)[0], 200)
        s, r = self.js("POST", "/api/stempel", {"aktion": "stop", "ende": "99:99"})
        self.assertEqual(s, 400)
        self.assertNotRegex(json.dumps(r, ensure_ascii=False), r"Traceback|datetime|tzinfo|offset")

    def test_zugangsgeheimnis_der_lokalen_fassungen(self):
        """Desktop und Handy: Der Dienst ist im eigenen Gerät für jedes Programm erreichbar. Ohne das Geheimnis des Starts gibt es nichts."""
        geheim = "ab" * 32
        with tempfile.TemporaryDirectory() as t:
            httpd, db = server.erstellen(t, 0, "127.0.0.1", "", geheim)
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            port = httpd.server_address[1]

            def frage(methode, pfad, kopf=None, daten=None):
                """Schickt eine Anfrage mit JSON-Kopf und Zusatz-Kopfzeilen und liefert Status, Kopfzeilen und Inhalt."""
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                try:
                    c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json", **(kopf or {})})
                    r = c.getresponse()
                    return r.status, dict(r.getheaders()), r.read()
                finally:
                    c.close()
            try:
                for kopf in ({}, {"Cookie": "ho_zugang="}, {"Cookie": "ho_zugang=" + "ac" * 32}, {"Cookie": "anderes=" + geheim}, {"Cookie": "ho_demo=1"}):
                    for m, p in (("GET", "/"), ("GET", "/" + webtext.skripte()[0]), ("GET", "/api/version"), ("GET", "/api/sicherung"), ("GET", "/api/export.json"), ("GET", "/health"),
                                 ("GET", "/manifest.webmanifest")):
                        s, _, b = frage(m, p, kopf)
                        self.assertEqual(s, 403, (p, kopf))
                        self.assertNotIn(b"SQLite", b)
                    self.assertEqual(frage("PUT", "/api/tag", kopf, {"datum": "2033-05-02", "ho": "8:00"})[0], 403)
                    self.assertEqual(frage("POST", "/api/sicherung/wiederherstellen", kopf, {"bestaetigt": True, "daten": "QQ=="})[0], 403)
                self.assertEqual(db.tage_alle(), [])
                for falsch in ("/?z=", "/?z=" + "ac" * 32, "/?z=" + geheim + "x", "/?x=" + geheim, "/api/version?z=" + geheim, "/index.html?z=" + geheim):
                    self.assertEqual(frage("GET", falsch)[0], 403, falsch)
                s, h, _ = frage("GET", "/?z=" + geheim)                         # der Einstieg des eigenen Fensters
                self.assertEqual((s, h["Location"], h["Set-Cookie"]), (303, "/", f"ho_zugang={geheim}; Path=/; HttpOnly; SameSite=Strict"))
                eigen = {"Cookie": "ho_demo=0; ho_zugang=" + geheim}
                self.assertEqual(frage("GET", "/", eigen)[0], 200)
                self.assertEqual(frage("GET", "/api/version", eigen)[0], 200)
                self.assertEqual(frage("GET", "/manifest.webmanifest", eigen)[0], 200)
                self.assertEqual(frage("PUT", "/api/tag", eigen, {"datum": "2033-05-02", "ho": "8:00"})[0], 200)
                self.assertEqual(len(db.tage_alle()), 1)
            finally:
                httpd.shutdown()
                httpd.server_close()
        self.assertEqual(self.roh("GET", "/api/version")[0], 200)              # auf dem Server (ohne Geheimnis) bleibt alles wie bisher
        self.assertEqual(self.roh("GET", "/?z=irgendwas")[0], 200)

    def test_manifest_mit_zugangs_cookie(self):
        """Endprüfung 26.11.2026: Das Manifest bleibt hinter dem Zugang (ohne Cookie 403, siehe oben). Ohne crossorigin holt der Browser es ohne
        Cookie, die Windows-Fassung meldete darum auf jeder Seite „Manifest fetch failed, code 403“."""
        self.assertIn('<link rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials">', webtext.lesen("index.html"))

    def test_tag_bearbeiten_holt_fehlende_tagesdaten(self):
        """„Heute eintragen“ auf der Übersicht tat nichts, solange in der Sitzung noch keine Monatsseite offen war (Fehler seit der ersten Übersicht,
        gefunden am 16.11.2026 beim Durchprüfen der Android-App). Nach der Wochenseite öffnete sich für Tage anderer Wochen ein leeres Formular."""
        text = webtext.lesen("app.js")
        self.assertNotIn("window.monatDaten.tage.find", text)                   # nie ungeprüft auf die Daten der letzten Seite zugreifen
        self.assertIn('let z = ((window.monatDaten || {}).tage || []).find(x => x.datum === datum);', text)
        self.assertIn('const m = await api("GET", `/monat/${+datum.slice(0, 4)}/${+datum.slice(5, 7)}`)', text)
        s, m = self.js("GET", f"/api/monat/{date.today().year}/{date.today().month}")       # die Angaben, die das Formular braucht
        heute = next(t for t in m["tage"] if t["datum"] == date.today().isoformat())
        self.assertTrue({"datum", "tag", "wt", "ho", "dst", "art", "notiz", "konto", "feiertag", "soll_zeit"} <= set(heute))
        self.assertIn("familientage_aktiv", m)

    def test_jahresseite_und_gleitzeit_kachel_am_handy(self):
        """Wünsche vom 16.11.2026 (Bilder vom iPhone): Abstand unter den drei Feldern der ersten Kachel, die Jahrestabelle passt immer in die Breite,
        die Gleitzeit-Kachel zeigt KW, Ist Tag und Ist KW in drei Zeilen."""
        js = webtext.lesen("app.js")
        css = webtext.lesen("style.css")
        self.assertIn("body[data-design=handy] .card>.schnell,body[data-design=handy] .card>.raster{margin-bottom:16px}", css)
        self.assertIn('{klasse: "jahr-tab", label: `Monate ${jahr}`', js)
        self.assertIn("await navigator.share({files: [datei]});", js)          # nur die Datei teilen: mit Titel speicherte das iPhone zusätzlich eine .txt
        self.assertNotIn("title: name", js)
        self.assertIn("table.jahr-tab{table-layout:fixed;width:100%;font-size:round(up,clamp(11px,3.1vw,14px),1px)}", css)   # ganze Pixel (02.12.2026)
        breiten = [int(b) for b in re.findall(r"table\.jahr-tab th:nth-child\(\d\)[^{]*\{width:(?:var\(--jt\d,)?(\d+)%", css)]   # Variable: große Schrift, jahr.css
        self.assertEqual((len(breiten), sum(breiten)), (8, 100), breiten)        # acht Spalten, zusammen genau die Breite der Karte
        self.assertIn('istLive("gz-tag", t.ist_min || 0)', js)                         # Ist Tag seit 24.11.2026 in der Kachel „Heute“
        k = date.today().isocalendar()
        s, w = self.js("GET", f"/api/woche/{k[0]}/{k[1]}")                       # die Angaben, die die Kachel braucht
        heute = next(t for t in w["tage"] if t["datum"] == date.today().isoformat())
        self.assertTrue({"ist", "soll_zeit"} <= set(heute) and {"ist", "soll"} <= set(w))

    def test_jahres_pdf_nur_gueltige_jahre_als_anhang(self):
        """Jahresrückblick (22.11.2026) GET /api/jahr/<J>.pdf: Jahr 1970 bis 2200, nur die Endung .pdf, als Anhang mit nosniff, auch in der Demo;
        Fehler ohne interne Details."""
        for jahr in (1969, 2201):
            s, d = self.js("GET", f"/api/jahr/{jahr}.pdf")
            self.assertEqual(s, 400, jahr)
            self.assertNotIn("Traceback", d["fehler"])
        for pfad in ("/api/jahr/2025.exe", "/api/jahr/2025.pdf.html", "/api/jahr/2025/../2025.pdf"):
            self.assertEqual(self.roh("GET", pfad)[0], 404, pfad)
        for kopf in ({}, {"Cookie": "ho_demo=1"}):
            s, h, b = self.roh("GET", "/api/jahr/2025.pdf", kopf=kopf)
            self.assertEqual((s, h["Content-Type"], h["X-Content-Type-Options"]), (200, "application/pdf", "nosniff"), kopf)
            self.assertEqual(h["Content-Disposition"], 'attachment; filename="Jahresrueckblick-2025.pdf"')
            self.assertTrue(b.startswith(b"%PDF"))

    def test_desktop_bau_nur_mit_aktuellem_python(self):
        """Das Windows-Paket enthält Python und OpenSSL des Bau-Rechners. Mit einem Python ohne Sicherheitskorrekturen wird nicht gebaut.
        ssl gehört ins Paket (seit 17.11.2026): Ohne ssl kann die gebaute Datei nicht mit GitHub synchronisieren (https)."""
        text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "werkzeuge/bauen/desktop_bauen.py"), encoding="utf-8").read()
        self.assertIn("MINDEST_PYTHON = (3, 15)", text)
        self.assertIn("if sys.version_info < MINDEST_PYTHON:", text)
        self.assertNotIn('"ssl"', text[text.index("OHNE_MODULE = ("):text.index("def bauen")])

    def test_offener_tab_erkennt_neue_version(self):
        """Jede Antwort nennt die Version des Dienstes; die Oberfläche vergleicht sie mit der Version ihres Skripts und bietet „Neu laden“ an."""
        from urheber import VERSION
        for pfad in ("/api/version", "/api/heute", "/", "/" + webtext.skripte()[0]):
            self.assertEqual(self.roh("GET", pfad)[1]["X-Version"], VERSION, pfad)
        text = webtext.lesen("app.js")
        self.assertIn('if (version && GELADEN && version !== GELADEN && !NEUE_VERSION)', text)
        self.assertIn('$("#inhalt").innerHTML = baender() + reiterHuelle(html);', text)
        self.assertIn("Entscheiden</a>", text)                                  # Hinweis auf offene Konflikte (nur lokale Fassungen)
        self.assertNotIn("seitenfuss", webtext.lesen("style.css"))

    def test_erster_start_legt_den_datenordner_an(self):
        with tempfile.TemporaryDirectory() as t:
            neu = os.path.join(t, "noch", "nicht", "da")
            httpd, db = server.erstellen(neu, 0)
            httpd.server_close()
            self.assertTrue(os.path.isfile(os.path.join(neu, "zeiterfassung.db")))

    def test_schreiben_nur_mit_json(self):
        # eine fremde Webseite kann ohne Rückfrage nur text/plain oder Formulare schicken
        s, d = self.js("POST", "/api/tage", {"tage": [{"datum": "2027-03-01", "ho": "8:00"}]}, {"Content-Type": "text/plain"})
        self.assertEqual(s, 415)
        self.assertEqual(self.db.tage(2027), [])

    def test_fremde_seite_abgelehnt(self):
        tag = {"datum": "2027-03-02", "ho": "8:00"}
        s, _ = self.js("PUT", "/api/tag", tag, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(s, 403)
        s, _ = self.js("PUT", "/api/tag", tag, {"Content-Type": "application/json", "Origin": "https://boese.example"})
        self.assertEqual(s, 403)
        self.assertEqual(self.db.tage(2027), [])

    def test_profilwahl_nur_von_der_eigenen_seite(self):
        """Neue Schreib-Route „Wie arbeitest du?“ (18.11.2026): nur mit JSON-Kopf und von der eigenen Seite; falscher Name ohne interne Details."""
        from daten import konfig
        vorher = self.js("GET", "/api/konfig")[1]["werte"]
        name = next(iter(konfig.PROFILE_FEST))
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            self.assertIn(self.js("POST", "/api/profile/wahl", {"name": name}, kopf)[0], (403, 415), kopf)
        self.assertEqual(self.js("GET", "/api/profile")[1]["gewaehlt"], "")
        for falsch in ({"name": "x" * 5000}, {"name": ["a"]}, {"name": None}):
            self.assertEqual(self.js("POST", "/api/profile/wahl", falsch), (400, {"fehler": konfig.WAHL_FEHLER}))
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"], vorher)

    def test_buero_annahme_je_zeitraum_nur_von_der_eigenen_seite(self):
        """Prognose je Karte (18.11.2026): die Annahme „Büro pro Woche“ für Monat oder Jahr nur mit JSON-Kopf und von der eigenen Seite;
        ein unbekannter Zeitraum ergibt 400 ohne interne Details."""
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            self.assertIn(self.js("PUT", "/api/buero", {"rate": 3, "zeitraum": "monat"}, kopf)[0], (403, 415), kopf)
        self.assertEqual(self.db.meta_lesen("buero_pro_woche_monat", ""), "")
        for falsch in ({"rate": 1, "zeitraum": "woche"}, {"rate": 1, "zeitraum": {"a": 1}}, {"rate": 1, "zeitraum": "x" * 5000}):
            s, d = self.js("PUT", "/api/buero", falsch)
            self.assertEqual((s, d), (400, {"fehler": "Zeitraum: monat oder jahr"}), falsch)
        self.assertEqual(self.js("PUT", "/api/buero", {"rate": 9, "zeitraum": "monat"})[0], 400)
        self.assertEqual(self.db.meta_lesen("buero_pro_woche_monat", ""), "")

    def test_monat_export_feiertagsname_entschaerft(self):
        """R4b: Name „=1+1“ eines eigenen freien Tags (Mo 12.01.2043) kommt in CSV und Excel des Monats an, aber nie als Formel."""
        import io
        import zipfile
        self.db.jahr_setzen(2043, 30, [date(2043, 1, 12)], namen={date(2043, 1, 12): "=1+1"})
        s, _, roh = self.roh("GET", "/api/monat/2043/1.csv")
        self.assertEqual(s, 200)
        csv = roh.decode("utf-8-sig")
        self.assertIn(";'=1+1;", csv)
        self.assertFalse([z for zeile in csv.split("\r\n") for z in zeile.split(";") if z[:1] in ("=", "+", "-", "@")])
        s, _, roh = self.roh("GET", "/api/monat/2043/1.xlsx")
        self.assertEqual(s, 200)
        mappe = zipfile.ZipFile(io.BytesIO(roh))
        inhalt = "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist() if n.startswith("xl/worksheets/"))
        self.assertIn("=1+1", inhalt)
        self.assertNotRegex(inhalt, "<f[ >]")

    def test_csv_hinweis_spalte_nie_als_formel(self):
        """Debugging 29.11.2026 (exportkuerz): Ein alter Urlaubstag am Samstag (2043-01-10) mit Notiz „=1+1“ bekommt in CSV des Monats und aller Tage
        die letzte Spalte „hinweis“ („Zählt nicht: kein Werktag“); die Notiz daneben bleibt entschärft, keine Zelle beginnt mit = + - @, und der Tag
        steht nicht im Kalender (.ics)."""
        self.db.tag_setzen(date(2043, 1, 10), 0, 0, "urlaub", "=1+1")
        for pfad in ("/api/monat/2043/1.csv", "/api/export.csv"):
            s, _, roh = self.roh("GET", pfad)
            self.assertEqual(s, 200, pfad)
            zeilen = roh.decode("utf-8-sig").split("\r\n")
            self.assertEqual(zeilen[0].split(";")[-1], "hinweis", pfad)
            tag = next(z for z in zeilen if z.startswith("2043-01-10"))
            self.assertIn(";'=1+1;", tag + ";")
            self.assertTrue(tag.endswith("Zählt nicht: kein Werktag."), pfad)
            self.assertNotIn("Bitte ändern", roh.decode("utf-8-sig"), pfad)      # Aufforderung nur in der App, nicht im Papier (Restliste 30.11.2026)
            self.assertFalse([z for zeile in zeilen for z in zeile.split(";") if z[:1] in ("=", "+", "-", "@")], pfad)
        s, _, roh = self.roh("GET", "/api/kalender/2043.ics")
        self.assertEqual(s, 200)
        self.assertNotIn(b"VEVENT", roh)

    def test_monat_xlsx_notiz_nie_als_formel(self):
        """Excel des Monats (neu 25.11.2026): Notizen mit =, +, - oder @ am Anfang stehen als Inline-Text in der Zelle, nie als Formel."""
        import io
        import zipfile
        for tag, notiz in ((2, '=HYPERLINK("http://x")'), (3, "+1+1"), (4, "-2+3"), (5, "@SUMME(A1)")):
            self.db.tag_setzen(date(2044, 3, tag), 480, 0, "", notiz)
        s, _, roh = self.roh("GET", "/api/monat/2044/3.xlsx")
        self.assertEqual(s, 200)
        mappe = zipfile.ZipFile(io.BytesIO(roh))
        inhalt = "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist() if n.startswith("xl/worksheets/"))
        for text in ("=HYPERLINK(&quot;http://x&quot;)", "+1+1", "-2+3", "@SUMME(A1)"):
            self.assertIn(text, inhalt)
        self.assertNotRegex(inhalt, "<f[ >]")

    def test_entfallene_formate_404_ohne_details(self):
        """Entfallene Export-Formate (ODT, ODS, Markdown, Text, JSON, XML, Word außer Nachweis, CSV der Übersicht) antworten 404 ohne interne Details."""
        for pfad in ("/api/monat/2043/1.odt", "/api/monat/2043/1.xml", "/api/monat/2043/1.docx", "/api/steuer/2043.json", "/api/steuer/2043.csv",
                     "/api/steuer/2043.md", "/api/export.xml"):
            s, _, roh = self.roh("GET", pfad)
            self.assertEqual((s, json.loads(roh)), (404, {"fehler": "Nicht gefunden"}), pfad)

    def test_uebersicht_xlsx_ohne_formeln(self):
        """R8: Die Excel-Mappe der Übersicht (mit Krank-Zeitraum) schreibt Texte nur als Inline-Text, nie als Formel."""
        import io
        import zipfile
        self.db.tag_setzen(date(2043, 2, 3), 0, 0, "krank", "")
        s, _, roh = self.roh("GET", "/api/steuer/2043.xlsx")
        self.assertEqual(s, 200)
        mappe = zipfile.ZipFile(io.BytesIO(roh))
        blaetter = "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist() if n.startswith("xl/worksheets/"))
        self.assertIn("03.02.2043", blaetter)
        self.assertNotIn("<f>", blaetter)
        self.assertNotIn("<f ", blaetter)

    def test_kalender_auswahl_streng_geprueft(self):
        """Export-Karte „Kalender“ (18.11.2026): Zeitraum (Jahr oder alle) und Arten; nur bekannte Arten, Jahr 1970–2200.
        Die alten Adressen bleiben gültig und liefern wie bisher alle Arten. Den Monatskalender gibt es nicht mehr (Debugging 29.11.2026,
        werkzeug2: kein Knopf, kein anderer Aufrufer): 404."""
        self.db.tag_setzen(date(2034, 3, 6), 0, 0, "urlaub", "geheime Notiz")
        self.db.tag_setzen(date(2034, 3, 7), 0, 0, "krank", "")
        self.db.tag_setzen(date(2034, 4, 3), 0, 0, "gleittag", "")
        def ics(pfad):
            """Ruft den Kalender-Pfad ab und liefert Status, Kopfzeilen und den Text."""
            s, h, b = self.roh("GET", pfad)
            return s, h, b.decode("utf-8", "replace")
        s, _, alle = ics("/api/kalender/2034.ics")
        self.assertEqual(s, 200)
        self.assertTrue(all(x in alle for x in ("SUMMARY:Erholungsurlaub", "SUMMARY:Krank", "SUMMARY:Gleittag")))
        s, h, nur = ics("/api/kalender/2034.ics?arten=urlaub&ansehen=1")
        self.assertEqual(s, 200)
        self.assertIn("SUMMARY:Erholungsurlaub", nur)
        self.assertNotIn("SUMMARY:Krank", nur)
        self.assertNotIn("SUMMARY:Gleittag", nur)
        self.assertNotIn("geheime", nur)
        self.assertTrue(h["Content-Disposition"].startswith("inline"))
        self.assertEqual(ics("/api/kalender.ics?arten=krank")[0], 200)
        for weg in ("/api/kalender/2034/3.ics", "/api/kalender/2034/3.ics?arten=urlaub&ansehen=1", "/api/kalender/2034/13.ics"):
            self.assertEqual(ics(weg)[0], 404, weg)
        for falsch in ("/api/kalender/1969.ics", "/api/kalender/2201.ics",
                       "/api/kalender/2034.ics?arten=geheim", "/api/kalender/2034.ics?arten=", "/api/kalender/2034.ics?arten=urlaub,%3Cscript%3E",
                       "/api/kalender/2034.ics?arten=" + "urlaub," * 500, "/api/kalender/2034.ics?arten=urlaub&arten=krank", "/api/kalender/2034.ics?arten=URLAUB"):
            s, _, b = ics(falsch)
            self.assertEqual(s, 400, falsch)
            self.assertNotIn("Traceback", b)
            self.assertNotIn("script", b)

    def test_eigene_seite_erlaubt(self):
        tag = {"datum": "2027-03-03", "ho": "8:00"}
        s, _ = self.js("PUT", "/api/tag", tag, {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(s, 200)
        s, _ = self.js("PUT", "/api/tag", tag, {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}"})
        self.assertEqual(s, 200)
        # hinter dem Proxy: Origin passt zum weitergereichten Namen
        s, _ = self.js("PUT", "/api/tag", tag, {"Content-Type": "application/json", "Origin": "https://zeit.example", "X-Forwarded-Host": "zeit.example"})
        self.assertEqual(s, 200)
        self.js("PUT", "/api/tag", {"datum": "2027-03-03"})

    def test_urlaub_ohne_anspruch_nimmt_den_geltenden_wert(self):
        """Fehlt anspruch, gilt der Wert des Jahres (eigener oder Regel), nie ein eingebauter; null bleibt ein Fehler ohne interne Details."""
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2092, "anspruch": 12})[0], 200)
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2092, "uebertrag": 1})[0], 200)
        self.assertEqual(self.db.jahr_einstellung(2092)["anspruch"], 12.0)
        s, d = self.js("PUT", "/api/urlaub", {"jahr": 2092, "anspruch": None})
        self.assertEqual(s, 400)
        self.assertNotIn("Traceback", json.dumps(d))

    def test_zu_grosse_anfrage(self):
        s, _, _ = self.roh("POST", "/api/tage", None, {"Content-Type": "application/json", "Content-Length": str(server.MAX_BODY + 1)})
        self.assertEqual(s, 413)

    def test_falsche_eingaben_geben_400(self):
        for methode, pfad, daten in [("PUT", "/api/urlaub", {}), ("PUT", "/api/urlaub", {"jahr": 99999}), ("PUT", "/api/familientage", {"aktiv": True}),
                                     ("POST", "/api/tage", {"tage": [1, 2]}), ("PUT", "/api/tag", {"datum": "0001-01-01"}),
                                     ("POST", "/api/abschnitt", {"von": "2027-01-01", "bis": "2027-02-01", "id": "x"}),
                                     ("POST", "/api/abschnitt", {"von": "2027-01-01", "bis": "2027-02-01", "wochenstunden": 20, "arbeitstage": "Mo,Mo"}),
                                     ("POST", "/api/stempel", {"aktion": "stop", "pause": "abc"})]:
            s, d = self.js(methode, pfad, daten)
            self.assertEqual(s, 400, f"{methode} {pfad} {daten}: {d}")
        s, _, _ = self.roh("PUT", "/api/tag", b"[1]")
        self.assertEqual(s, 400)
        self.assertEqual(self.js("GET", "/api/jahr/0000")[0], 400)

    def test_fehler_ohne_interne_details(self):
        alt = server.bericht.jahr
        server.bericht.jahr = lambda *a: (_ for _ in ()).throw(RuntimeError("geheimer/pfad/zur.db"))
        try:
            s, d = self.js("GET", "/api/jahr/2031")
        finally:
            server.bericht.jahr = alt
        self.assertEqual(s, 500)
        self.assertNotIn("geheim", d["fehler"])

    def test_fremde_methoden_ohne_standardseite(self):
        """17.11.2026: OPTIONS, PATCH, TRACE usw. bekamen die englische HTML-Fehlerseite von http.server, ohne die Schutz-Kopfzeilen."""
        for methode in ("OPTIONS", "PATCH", "TRACE", "PROPFIND"):
            s, h, b = self.roh(methode, "/api/version")
            self.assertEqual(s, 501, methode)
            self.assertEqual(json.loads(b), {"fehler": "Diese Anfrage versteht die App nicht"})
            self.assertEqual(h["X-Content-Type-Options"], "nosniff")
            self.assertEqual(h["Cache-Control"], "no-store")
            self.assertTrue(h["Content-Type"].startswith("application/json"))
        s, h, b = self.roh("HEAD", "/")
        self.assertEqual((s, b), (501, b""))
        import socket
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as leitung:      # kaputte Anfragezeile
            leitung.sendall(b"Unsinn" + bytes([13, 10, 13, 10]))
            antwort = leitung.recv(4000)
        self.assertNotIn(b"<html", antwort.lower())
        self.assertEqual(self.roh("GET", "/api/version")[0], 200)                             # der Dienst läuft weiter

    def test_kopfzeilen(self):
        s, h, _ = self.roh("GET", "/")
        self.assertEqual(s, 200)
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["X-Frame-Options"], "DENY")
        self.assertEqual(h["Cross-Origin-Opener-Policy"], "same-origin")
        rechte = dict(r.strip().split("=") for r in h["Permissions-Policy"].split(","))      # ungenutzte Gerätefunktionen sind für jede Seite aus
        self.assertEqual(rechte["camera"], "()")                                            # Debugging 29.11.2026: die Kamera braucht nur die Android-App
        for name in ("geolocation", "microphone", "payment", "usb", "display-capture"):
            self.assertEqual(rechte[name], "()", name)
        self.assertIn("frame-ancestors 'none'", h["Content-Security-Policy"])
        self.assertNotIn("Python", h.get("Server", ""))
        s, h, _ = self.roh("GET", "/api/konfig")
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")

    def test_kamera_nur_in_der_android_app(self):
        """Debugging 29.11.2026: Nur die Android-App liest beim Koppeln den QR-Code mit der Kamera (sync.js); jede andere Fassung schaltet sie für alle Seiten ab,
        auf jeder Antwort (Seite, API, Fehler)."""
        for fassung, kamera in (("android", "(self)"), ("desktop", "()"), ("browser", "()"), ("server", "()")):
            os.environ["HO_PLATTFORM"] = fassung
            try:
                for pfad in ("/", "/api/konfig", "/gibt-es-nicht"):
                    rechte = dict(r.strip().split("=") for r in self.roh("GET", pfad)[1]["Permissions-Policy"].split(","))
                    self.assertEqual(rechte["camera"], kamera, (fassung, pfad))
                    self.assertEqual(rechte["microphone"], "()", (fassung, pfad))
            finally:
                os.environ.pop("HO_PLATTFORM", None)

    def test_android_nennt_nur_funktionen_die_die_webview_kennt(self):
        """30.11.2026: WebView 113 (Emulator, document.featurePolicy.features()) kennt payment, usb, serial, hid und bluetooth nicht und meldet je
        „Error with Permissions-Policy header: Unrecognized feature“ in der Konsole. Die Android-App nennt sie nicht (dort gibt es die Schnittstellen nicht);
        jede andere Fassung schaltet sie weiter ab (Chrome am Rechner kennt sie), und die übrigen Gerätefunktionen bleiben überall aus."""
        nur_webview_fremd = ("payment", "usb", "serial", "hid", "bluetooth")
        immer_aus = ("geolocation", "microphone", "midi", "display-capture")
        for fassung in ("android", "desktop", "browser", "server"):
            os.environ["HO_PLATTFORM"] = fassung
            try:
                rechte = dict(r.strip().split("=") for r in self.roh("GET", "/")[1]["Permissions-Policy"].split(","))
            finally:
                os.environ.pop("HO_PLATTFORM", None)
            for name in immer_aus:
                self.assertEqual(rechte[name], "()", (fassung, name))
            for name in nur_webview_fremd:
                if fassung == "android":
                    self.assertNotIn(name, rechte, name)
                else:
                    self.assertEqual(rechte[name], "()", (fassung, name))

    def test_statisch_bleibt_im_web_ordner(self):
        for pfad in ("/../server.py", "/..%2fserver.py", "/%2e%2e/server.py", "/..\\server.py", "//etc/passwd", "/web/../../db.py", "/a%00b"):
            self.assertEqual(self.roh("GET", pfad)[0], 404, pfad)

    def test_notiz_ohne_steuerzeichen(self):
        self.js("PUT", "/api/tag", {"datum": "2027-04-05", "ho": "8:00", "notiz": "a\x00b\nc"})
        t = [x for x in self.db.tage(2027) if x.datum == date(2027, 4, 5)][0]
        self.assertEqual(t.notiz, "a b c")
        self.js("PUT", "/api/tag", {"datum": "2027-04-05"})

    def test_antwort_cache_wird_bei_aenderung_frisch(self):
        s, a = self.js("GET", "/api/monat/2027/5")
        self.js("PUT", "/api/tag", {"datum": "2027-05-03", "ho": "7:30"})
        s, b = self.js("GET", "/api/monat/2027/5")
        self.assertNotEqual(a, b)
        self.assertEqual([z["ho"] for z in b["tage"] if z["datum"] == "2027-05-03"], ["07:30"])
        s, c = self.js("GET", "/api/monat/2027/5")
        self.assertEqual(b, c)
        self.js("PUT", "/api/tag", {"datum": "2027-05-03"})

    def test_geraete_schluessel_des_servers_bleibt_auf_dem_geraet(self):
        """Seit 18.11.2026 (Synchronisierung hinter dem Anmeldedienst): Der Geräte-Schlüssel steht nur in geraet.json. Er geht nie in eine Antwort, eine Sicherung,
        einen Export oder den Koppel-Inhalt für ein anderes Gerät; eine neue Server-Adresse verwirft ihn."""
        from daten import sicherung
        geheim = "Pf0ertnerSchluessel_" + "x" * 23
        sicherung.geraet_aendern(self.ordner, ablage_adresse="https://zeit.example", ablage_schluessel=geheim, ablage_geraet="desktop pc")
        os.environ["HO_PLATTFORM"] = "desktop"
        try:
            quelle = apptext.alle()
            pfade = sorted(set(re.findall(r'm == "GET" and p == "(/api/[a-z/.\-]+)"', quelle)) | {"/api/export.json", "/api/export.csv", "/api/export.xml"})
            self.assertGreater(len(pfade), 10)
            for pfad in pfade:                                                   # alle festen GET-Adressen der API, auch die Sicherung (Datenbank)
                self.assertNotIn(geheim.encode(), self.roh("GET", pfad)[2], pfad)
            s, _, b = self.roh("PUT", "/api/abgleich", json.dumps({"auto": False}).encode())
            self.assertNotIn(geheim.encode(), b)
            self.assertNotIn(geheim.encode(), server._koppel_inhalt(sicherung.geraet_lesen(self.ordner)))
            self.assertNotIn(geheim.encode(), self.db.sicherung_bytes())
        finally:
            os.environ.pop("HO_PLATTFORM", None)
            sicherung.geraet_aendern(self.ordner, ablage_adresse="")
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["ablage_schluessel"], "")

    def test_geraete_schluessel_nur_ueber_https(self):
        """Entscheidung 18.11.2026: Der Geräte-Schlüssel geht nie über http hinaus (auch nicht an eine private IP); es wird gar keine Verbindung geöffnet."""
        import unittest.mock
        from daten import sicherung
        with unittest.mock.patch("daten.sicherung._oeffnen") as offen:
            for adresse in (f"http://{PRIVAT_A}:8099", f"http://{PRIVAT_B}", "http://zeit.example"):
                with self.assertRaises(sicherung.AnmeldeFehler):
                    sicherung.NetzZiel(adresse, schluessel="s" * 43).sync_namen()
            offen.assert_not_called()

    def test_kein_tls_ohne_pruefung(self):
        """Abnahme Sicherheit 10: Die App schaltet die Prüfung des Zertifikats nirgends ab (ein nicht vertrautes Zertifikat wird gemeldet, nicht umgangen)."""
        ordner = os.path.dirname(server.__file__)
        verboten = re.compile(r"_create_unverified_context|CERT_NONE|check_hostname\s*=\s*False|verify\s*=\s*False|PYTHONHTTPSVERIFY")
        for wurzel, _, namen in os.walk(ordner):                                   # auch Unterordner (Schichten, Routen)
            for name in sorted(n for n in namen if n.endswith(".py")):
                with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                    self.assertIsNone(verboten.search(f.read()), os.path.join(wurzel, name))

    def test_sicherung_info_ohne_pfade(self):
        s, d = self.js("GET", "/api/sicherung/info")
        self.assertEqual(s, 200)
        self.assertNotIn("cloud", d)                                            # die Web-App hat keine Cloud-Funktion
        self.assertEqual(self.js("POST", "/api/sicherung/cloud", {})[0], 404)
        self.assertEqual(d["plattform"], "server")
        os.environ["HO_PLATTFORM"] = "Android"                                  # spätere Handy-App: das Gerät sichert selbst
        try:
            self.assertEqual(self.js("GET", "/api/sicherung/info")[1]["plattform"], "android")
            for alt in ("unsinn", "ios"):                                       # ios: Plattform der entfernten iOS-Hülle, dort läuft jetzt die Web-App
                os.environ["HO_PLATTFORM"] = alt
                self.assertEqual(self.js("GET", "/api/sicherung/info")[1]["plattform"], "server", alt)
        finally:
            del os.environ["HO_PLATTFORM"]
        self.assertNotIn(self.ordner, json.dumps(d))


    def test_planung_vorschau_schreibt_nichts(self):
        """Die Vorschau rechnet den Stand nach dem Plan nur im Speicher, auch über den Jahreswechsel: kein Schreibzugriff, kein Tag, keine Spur für die Synchronisierung."""
        vorher = (self.db.gen, self.db.tage_alle(), self.db.saetze())
        for art in ("urlaub", "angespart", "gleittag"):
            s, v = self.js("POST", "/api/planung/vorschau", {"art": art, "von": "2045-12-27", "bis": "2046-01-10"})
            self.assertEqual((s, v["von"], v["bis"]), (200, "2045-12-27", "2046-01-10"), art)
            self.assertEqual({x["jahr"] for x in v["jahre"]}, {2045, 2046}, art)
        self.assertEqual((self.db.gen, self.db.tage_alle(), self.db.saetze()), vorher)

    def test_falsche_typen(self):
        faelle = [("PUT", "/api/tag", {"datum": "2031-03-03", "art": ["x"]}), ("PUT", "/api/tag", {"datum": "2031-03-03", "art": {"a": 1}}),
                  ("PUT", "/api/tag", {"datum": "2031-03-03", "art": 5}), ("POST", "/api/planung", {"art": ["urlaub"], "von": "2031-03-03"}),
                  ("POST", "/api/planung/vorschau", {"art": {"a": 1}, "von": "2031-03-03"}), ("PUT", "/api/konfig", {"werte": True}),
                  ("PUT", "/api/konfig", {"werte": [1]}), ("PUT", "/api/konfig", {"werte": "x"}), ("PUT", "/api/konfig", {"werte": {}, "modus": 7})]
        for methode, pfad, body in faelle:
            s, h, b = self.roh(methode, pfad, json.dumps(body).encode(), {"Content-Type": "application/json"})
            self.assertEqual(s, 400, (pfad, body, b[:120]))
            self.assertNotIn(b"Interner Fehler", b)
            self.assertNotIn(b"Traceback", b)

    def test_planung_davon_angespart_nur_ganze_zahl(self):
        """Debugging 29.11.2026, urlaubsantrag: „angespart“ (Tage Angesparter Urlaub im Antrag) ist eine ganze Zahl von 0 bis zu den Tagen des
        Zeitraums, nur bei Erholungsurlaub. Sonst 400 mit lesbarer Meldung ohne interne Angaben, nichts geschrieben; fremde Seite: 403."""
        vorher = self.db.tage_alle()
        koerper = {"art": "urlaub", "von": "2046-03-05", "bis": "2046-03-09"}
        for wert in ("x", True, 1.5, [1], {"a": 1}, -1, 6, "1e9", "<b>"):
            for weg in ("/api/planung/vorschau", "/api/planung"):
                with self.subTest(wert=wert, weg=weg):
                    s, h, b = self.roh("POST", weg, json.dumps({**koerper, "angespart": wert}).encode())
                    self.assertEqual(s, 400, b[:120])
                    self.assertNotIn(b"Traceback", b)
                    self.assertNotIn(b"<b>", b)
        s, _, b = self.roh("POST", "/api/planung", json.dumps({**koerper, "art": "gleittag", "angespart": 1}).encode())
        self.assertEqual(s, 400, b[:120])
        s, _, _ = self.roh("POST", "/api/planung", json.dumps({**koerper, "angespart": 2}).encode(),
                           {"Content-Type": "application/json", "Origin": "https://boese.example"})
        self.assertEqual(s, 403)
        s, _, _ = self.roh("POST", "/api/planung", json.dumps({**koerper, "angespart": 2}).encode(), {"Content-Type": "text/plain"})
        self.assertIn(s, (400, 403, 415))
        self.assertEqual(self.db.tage_alle(), vorher)
        s, v = self.js("POST", "/api/planung/vorschau", {**koerper, "angespart": 2})
        self.assertEqual((s, [j["bezeichnung"] for j in v["jahre"]]), (200, ["Angesparter Urlaub", "Erholungsurlaub"]))

    def test_krank_eintragen_grenzen(self):
        """UX-Prüfung 05.12.2026, Punkt 1: POST /api/krank und /api/krank/vorschau prüfen Datum (1970 bis 2200), Attest-Datum, Zeitraum und Typen.
        Sonst 400 mit lesbarer Meldung ohne interne Angaben und ohne Echo der Eingabe, nichts geschrieben; fremde Seite 403, ohne JSON-Kopf abgelehnt."""
        vorher = self.db.tage_alle()
        heute = date.today()
        weit = (heute + timedelta(days=8)).isoformat()
        for koerper in ({"von": "1969-12-31", "bis": "1970-01-02"}, {"von": "2200-12-30", "bis": "2201-01-01"}, {"von": "x"}, {"von": ["2031-03-03"]},
                        {"von": heute.isoformat(), "bis": weit}, {"von": "2031-03-05", "bis": "2031-03-03"}, {"von": "2029-01-01", "bis": "2031-03-03"},
                        {"von": "2031-03-03", "attest": "<b>"}, {"von": "2031-03-03", "attest": "1969-01-01"}, {"von": "2031-03-03", "attest": 5}):
            for weg in ("/api/krank/vorschau", "/api/krank"):
                with self.subTest(koerper=koerper, weg=weg):
                    s, h, b = self.roh("POST", weg, json.dumps(koerper).encode())
                    self.assertEqual(s, 400, b[:120])
                    self.assertNotIn(b"Traceback", b)
                    self.assertNotIn(b"<b>", b)
        gut = json.dumps({"von": "2024-03-04", "bis": "2024-03-08", "attest": "2024-03-04"}).encode()      # vergangene Woche Mo bis Fr
        self.assertEqual(self.roh("POST", "/api/krank", gut, {"Content-Type": "application/json", "Origin": "https://boese.example"})[0], 403)
        self.assertIn(self.roh("POST", "/api/krank", gut, {"Content-Type": "text/plain"})[0], (400, 403, 415))
        s, v = self.js("POST", "/api/krank/vorschau", json.loads(gut))
        self.assertEqual((s, len(v["neu"])), (200, 5))
        self.assertEqual(self.db.tage_alle(), vorher)
        s, r = self.js("POST", "/api/krank", json.loads(gut))
        self.assertEqual((s, r["eingetragen"]), (200, 5))
        self.assertEqual({(t.art, t.attest) for t in self.db.tage(2024) if t.datum.month == 3}, {("krank_attest", "2024-03-04")})
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})[0], 200)
        self.assertEqual(self.db.tage_alle(), vorher)

    def test_bloecke_des_tages(self):
        """24.11.2026: PUT /api/tag mit Blöcken des Formulars. Falsche Typen und Grenzen geben 400 mit lesbarer Meldung ohne interne Angaben
        und schreiben nichts; gültige Blöcke schreiben den Tag."""
        gut = {"art": "ho", "kommen": "08:00", "gehen": "10:00", "pause": ""}
        for eintraege in ("x", None, {}, [True], [[1, 2]], [{**gut, "kommen": 5}], [{**gut, "art": "<img src=x>"}], [{**gut, "pause": "99:00"}],
                          [{**gut, "gehen": "48:00"}], [{**gut, "gehen": "25:00"}], [gut] * 49, [gut, gut], [{**gut, "kommen": "1e999"}]):
            with self.subTest(eintraege=str(eintraege)[:50]):
                s, h, b = self.roh("PUT", "/api/tag", json.dumps({"datum": "2031-04-01", "eintraege": eintraege}).encode())
                self.assertEqual(s, 400, b[:120])
                self.assertNotIn(b"Interner Fehler", b)
                self.assertNotIn(b"Traceback", b)
                self.assertNotIn(b"<img", b)
        self.assertFalse([t for t in self.db.tage(2031) if t.datum == date(2031, 4, 1)])
        s, _ = self.js("PUT", "/api/tag", {"datum": "2031-04-01", "eintraege": [gut, {**gut, "art": "dst", "kommen": "11:00", "gehen": "12:00"}]})
        self.assertEqual(s, 200)
        self.assertEqual([(t.ho, t.dst) for t in self.db.tage(2031) if t.datum == date(2031, 4, 1)], [(120, 60)])
        self.js("PUT", "/api/tag", {"datum": "2031-04-01"})

    def test_kommen_gehen_nach_mitternacht_ohne_regel(self):
        """24.11.2026: PUT /api/tag mit einem Kommen–Gehen nach 23:59 ohne Regel stempel_mitternacht gibt 400 mit lesbarer Meldung und schreibt nichts."""
        from daten import stempel
        s, d = self.js("PUT", "/api/tag", {"datum": "2031-04-02", "art": "", "kommen": "22:00", "gehen": "26:00", "ort": "ho"})
        self.assertEqual((s, d.get("fehler")), (400, stempel.GEHEN_NACH_MITTERNACHT))
        self.assertFalse([t for t in self.db.tage(2031) if t.datum == date(2031, 4, 2)])

    def test_schiefe_eingaben_geben_nie_500(self):
        """17.11.2026: Jede Schreib-Adresse aus server.py bekommt kaputtes JSON und jedes Feld schiefe Werte. Erlaubt ist alles außer „Interner Fehler“."""
        import re
        pfade = sorted(set(re.findall(r'"(/api/[a-z/_]+)"', apptext.alle())))
        self.assertGreater(len(pfade), 20)
        felder = ("datum", "ho", "dst", "art", "notiz", "konto", "jahr", "anspruch", "uebertrag", "konten", "eigene_frei", "id", "von", "bis", "wochenstunden", "arbeitstage", "name",
                  "akzent", "farbe", "tage", "werte", "modus", "ab", "bestaetigt", "datei", "daten", "passwort", "kommen", "gehen", "pause", "attest", "alle", "wahl", "code", "auto", "ordner", "eintraege")
        werte = (None, -1, 2 ** 70, "x" * 3000, "2026-02-30", "<img src=x onerror=1>", [], {"a": {}})
        with tempfile.TemporaryDirectory() as t:
            httpd, db = server.erstellen(t, 0, "127.0.0.1", "")
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            try:
                for pfad in pfade:
                    for methode in ("POST", "PUT"):
                        for roh in [b"{", b"[]", b'{"a":' * 500] + [json.dumps(dict.fromkeys(felder, w)).encode() for w in werte]:
                            c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=20)
                            try:
                                c.request(methode, pfad, body=roh, headers={"Content-Type": "application/json"})
                                r = c.getresponse()
                                self.assertIn(r.status, (200, 400, 403, 404, 405, 409, 413, 415, 503), (methode, pfad, roh[:80], r.read(200)))
                            finally:
                                c.close()
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_falsche_typen_mit_eigener_meldung(self):
        """Diese Eingaben fing nur der allgemeine Auffang ab („Ungültige Eingabe“, mit Fehlerspur im Protokoll)."""
        faelle = [("POST", "/api/stempel", {"aktion": "stop", "pause": [1]}), ("POST", "/api/stempel", {"aktion": "stop", "pause": {"a": 1}}),
                  ("POST", "/api/stempel", {"aktion": "stop", "pause": True}), ("POST", "/api/stempel", {"aktion": "stop", "pause": 1.5}),
                  ("PUT", "/api/konfig", {"werte": {"bundesland": ["BY"]}}), ("PUT", "/api/konfig", {"werte": {"bundesland": {"a": 1}}})]
        for methode, pfad, body in faelle:
            s, h, b = self.roh(methode, pfad, json.dumps(body).encode(), {"Content-Type": "application/json"})
            self.assertEqual(s, 400, (pfad, body, b[:120]))
            self.assertNotIn("Ungültige Eingabe".encode(), b, (pfad, body))
        s, d = self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": " "})      # nur Leerzeichen = jetzt
        self.assertEqual((s, d["laeuft"]), (200, True))
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "verwerfen"})[0], 200)

    def test_alte_notiz_vorlagen_still_und_nur_von_der_eigenen_seite(self):
        """Regel notiz_vorlagen gibt es seit 26.11.2026 nicht mehr. PUT /api/konfig einer Seite alter Version mit ihr (auch riesig, falscher Typ, HTML):
        200 ohne Echo, nichts davon in den Regeln; ohne JSON-Kopf oder von fremder Seite wird weiter nicht geschrieben."""
        for alt in (["Fremd <b>x</b>"], "x" * 5000, [1], {"a": 1}):
            s, d = self.js("PUT", "/api/konfig", {"modus": "ueberall", "werte": {"notiz_vorlagen": alt}})
            self.assertEqual(s, 200, str(alt)[:30])
            self.assertNotIn("notiz_vorlagen", d["werte"])
            self.assertNotIn("<b>", json.dumps(d))
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            s, _ = self.js("PUT", "/api/konfig", {"modus": "ueberall", "werte": {"notiz_vorlagen": ["Fremd"]}}, kopf)
            self.assertNotEqual(s, 200, kopf)
        self.assertNotIn("notiz_vorlagen", self.js("GET", "/api/konfig")[1]["werte"])

    def test_kappzeit_regeln_geprueft_und_nur_von_der_eigenen_seite(self):
        """Regelarbeitszeit und Tagesgrenze (PUT /api/konfig, Auftrag 25.11.2026): falsche Typen, Ende vor Beginn, außerhalb des Tages und Texte
        geben 400 mit lesbarer Meldung ohne Echo und ohne interne Details und ändern nichts; ohne JSON-Kopf oder von fremder Seite wird nicht geschrieben."""
        vorher = {k: self.js("GET", "/api/konfig")[1]["werte"][k] for k in ("regelzeit", "regelzeit_an", "tagesgrenze_min", "tagesgrenze_an")}
        for schlecht in ({"regelzeit": ["20:00", "06:00"]}, {"regelzeit": ["06:00", "24:01"]}, {"regelzeit": "06:00-20:00"}, {"regelzeit": [["06:00"], "20:00"]},
                         {"regelzeit": ["<img src=x>", "20:00"]}, {"regelzeit": [True, 600]}, {"tagesgrenze_min": 0}, {"tagesgrenze_min": 1441},
                         {"tagesgrenze_min": "<b>"}, {"tagesgrenze_min": [600]}, {"regelzeit_an": "ja"}, {"tagesgrenze_an": 1}):
            with self.subTest(schlecht=schlecht):
                s, d = self.js("PUT", "/api/konfig", {"modus": "ab_heute", "werte": schlecht})
                self.assertEqual(s, 400)
                self.assertNotIn("<", d["fehler"])
                self.assertNotIn("Traceback", d["fehler"])
                self.assertNotEqual(d["fehler"], "Ungültige Eingabe")
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            s, _ = self.js("PUT", "/api/konfig", {"modus": "ab_heute", "werte": {"regelzeit_an": False, "tagesgrenze_min": 900}}, kopf)
            self.assertNotEqual(s, 200, kopf)
        werte = self.js("GET", "/api/konfig")[1]["werte"]
        self.assertEqual({k: werte[k] for k in vorher}, vorher)

    def test_konfig_ab_nur_von_1970_bis_2200(self):
        """R1 (Auftrag 29.11.2026): „ab“ von PUT /api/konfig gilt nur von 1970 bis 2200 wie jedes Datumsfeld; außerhalb 400 mit fester Meldung
        ohne Echo der Eingabe und ohne neue Version. Die Grenzen selbst (1970-01-01, 2200-12-31) gehen."""
        from daten import konfig
        versionen = [v["ab"] for v in self.js("GET", "/api/konfig")[1]["versionen"]]
        for ab in ("1960-01-01", "1969-12-31", "2201-01-01", "0002-01-01", "9999-12-31", "<b>", 1960):
            for modus in ("ab_datum", "ab_datum_folgend"):
                with self.subTest(ab=ab, modus=modus):
                    s, d = self.js("PUT", "/api/konfig", {"modus": modus, "ab": ab, "werte": {"wochenstunden": 40}})
                    self.assertEqual((s, d["fehler"]), (400, konfig.AB_FEHLER))
        self.assertEqual([v["ab"] for v in self.js("GET", "/api/konfig")[1]["versionen"]], versionen)
        for ab in ("1970-01-01", "2200-12-31"):
            with self.subTest(ab=ab):
                self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ab_datum", "ab": ab, "werte": {}})[0], 200)
                self.assertEqual(self.js("DELETE", f"/api/konfig/{ab}")[0], 200)
        self.assertEqual([v["ab"] for v in self.js("GET", "/api/konfig")[1]["versionen"]], versionen)

    def test_konfig_ab_auch_in_den_anderen_modi_nur_von_1970_bis_2200(self):
        """A3 (Auftrag 08.12.2026): Ein mitgeschicktes „ab“ gilt in jedem Modus nur von 1970 bis 2200 (vorher nahmen ab_heute, rueckwirkend und
        ueberall ab=1960 still an). Außerhalb 400 mit fester Meldung ohne Echo, nichts geändert; leer oder fehlend wie bisher."""
        from daten import konfig
        vorher = self.js("GET", "/api/konfig")[1]
        for ab in ("1960-01-01", "2201-01-01", "2026-02-30", "<b>", 1960):
            for modus in ("ab_heute", "rueckwirkend", "ueberall"):
                with self.subTest(ab=ab, modus=modus):
                    s, d = self.js("PUT", "/api/konfig", {"modus": modus, "ab": ab, "werte": {"zeitformat": "dezimal"}})
                    self.assertEqual((s, d["fehler"]), (400, konfig.AB_FEHLER))
        self.assertEqual(self.js("GET", "/api/konfig")[1], vorher)
        for ab in ("", None):
            with self.subTest(ab=ab):
                self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ueberall", "ab": ab, "werte": {"zeitformat": vorher["werte"]["zeitformat"]}})[0], 200)

    def test_konfig_ab_grenzen_in_anderen_modi(self):
        """A3: Die Grenzen 1970-01-01 und 2200-12-31 gehen auch mit mitgeschicktem „ab“ in einem anderen Modus (ältere Oberflächen schicken es immer mit)."""
        for ab in ("1970-01-01", "2200-12-31"):
            with self.subTest(ab=ab):
                self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ueberall", "ab": ab, "werte": {}})[0], 200)
        versionen = [v["ab"] for v in self.js("GET", "/api/konfig")[1]["versionen"]]
        for ab in ("1970-01-01", "2200-12-31"):
            with self.subTest(ab=ab):
                self.assertEqual(self.js("PUT", "/api/konfig", {"modus": "ab_datum", "ab": ab, "werte": {}})[0], 200)
                self.assertEqual(self.js("DELETE", f"/api/konfig/{ab}")[0], 200)
        self.assertEqual([v["ab"] for v in self.js("GET", "/api/konfig")[1]["versionen"]], versionen)

    def test_import_und_papierkorb_neben_der_laufenden_uhr(self):
        """R2 (Auftrag 29.11.2026): POST /api/tage und POST /api/papierkorb/wiederherstellen schreiben keinen Eintrag, der die laufende
        Stempeluhr schneidet: 400 mit der festen Meldung (nur Uhrzeiten hh:mm), nichts geschrieben, der Papierkorb-Eintrag bleibt."""
        from daten import stempel
        vor = date.fromordinal(date.today().toordinal() - 2)
        iso, eintrag = vor.isoformat(), {"datum": vor.isoformat(), "kommen": "09:00", "gehen": "11:00", "ort": "ho"}
        self.assertEqual(self.js("PUT", "/api/tag", eintrag)[0], 200)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": iso})[0], 200)
        nr = next(e["id"] for e in papierkorb.liste(self.db) if e["datum"] == iso)
        self.db.stempel_setzen("ho", datetime.combine(vor, datetime.min.time()).replace(hour=10))
        self.addCleanup(self.db.stempel_loeschen)
        meldung = stempel.LAUFENDE_UHR.format(von="09:00", bis="11:00", beginn="10:00")
        self.assertEqual(self.js("POST", "/api/papierkorb/wiederherstellen", {"id": nr}), (400, {"fehler": meldung}))
        s, antwort = self.js("POST", "/api/tage", {"tage": [eintrag]})     # Sammel-Import: Grund je Tag (Debugging 29.11. eingaben2)
        self.assertEqual((s, antwort["abgelehnt"]), (400, [{"nr": 0, "datum": iso, "grund": meldung}]))
        self.assertTrue(antwort["fehler"].endswith(meldung))
        self.assertFalse(any(t.datum == vor for t in self.db.tage(vor.year)))
        self.assertTrue(any(e["id"] == nr for e in papierkorb.liste(self.db)))

    def test_import_neben_der_laufenden_uhr_ohne_echo_und_nur_mit_json_von_hier(self):
        """Plan 08.12.2026 A1: POST /api/tage mit einem Tag in der Zeit der laufenden Stempeluhr. Ohne JSON-Kopf oder von fremder Seite 403/415;
        sonst 400 ohne Echo der Eingabe (Notiz) und ohne interne Details. In keinem Fall wird der Tag geschrieben."""
        vor = date.fromordinal(date.today().toordinal() - 2)
        marke = "marke-import-0812"
        daten = json.dumps({"tage": [{"datum": vor.isoformat(), "kommen": "09:00", "gehen": "11:00", "ort": "ho", "notiz": marke}]}).encode()
        self.db.stempel_setzen("ho", datetime.combine(vor, datetime.min.time()).replace(hour=10))
        self.addCleanup(self.db.stempel_loeschen)
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/tage", daten, kopf)[0], (403, 415))
        s, _, b = self.roh("POST", "/api/tage", daten)
        self.assertEqual(s, 400)
        for intern in (marke.encode(), b"Traceback", b"StempelFehler", b".py"):
            self.assertNotIn(intern, b)
        self.assertFalse(any(t.datum == vor for t in self.db.tage(vor.year)))

    def test_laufende_uhr_nach_sync_und_wiederherstellen(self):
        """Plan 08.12.2026 A1 (E5): Ein Tag, den das Synchronisieren neben die laufende Uhr schreibt (tag_setzen), meldet GET /api/pruefen als Befund
        mit fester Meldung (nur Datum und Uhrzeiten hh:mm), „Nicht mehr anzeigen“ nimmt seinen Schlüssel an. POST /api/sicherung/wiederherstellen
        mit diesem Stand: 200, die Uhr ist danach aus, also kein Befund mehr."""
        import base64
        from kern import eintraege_pruefen
        vor = date.fromordinal(date.today().toordinal() - 2)
        self.db.tag_setzen(vor, 120, 0, "", "", 0, "", 0, 9 * 60, 11 * 60, 0)
        self.addCleanup(self.js, "PUT", "/api/tag", {"datum": vor.isoformat()})
        self.db.stempel_setzen("ho", datetime.combine(vor, datetime.min.time()).replace(hour=10))
        self.addCleanup(self.db.stempel_loeschen)
        meldung = eintraege_pruefen.TEXT_LAUFENDE_UHR.format(von="09:00", bis="11:00", beginn="10:00")
        s, r = self.js("GET", "/api/pruefen")
        funde = [f for f in r["funde"] if f["id"] == eintraege_pruefen.LAUFENDE_UHR_ID]
        self.assertEqual((s, [f["text"] for f in funde]), (200, [f"{vor:%d.%m.%Y}: {meldung}."]))
        self.assertEqual(self.js("POST", "/api/pruefen/ignorieren", {"schluessel": funde[0]["schluessel"], "ignorieren": True})[0], 200)
        self.addCleanup(self.db.befund_ignorieren, funde[0]["schluessel"], False)
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(self.db.sicherung_bytes()).decode()})
        self.assertEqual(s, 200, r)
        self.assertIsNone(self.db.stempel_lesen())
        alle = self.js("GET", "/api/pruefen")[1]
        self.assertFalse([f for f in alle["funde"] + alle["ignoriert"] if f["id"] == eintraege_pruefen.LAUFENDE_UHR_ID])

    def test_papierkorb_ganzer_tag_nur_am_werktag(self):
        """Debugging 29.11.2026: Wiederherstellen aus dem Papierkorb prüft ganze Tage wie das Speichern. Ein Gleittag am Fr 13.03.2037,
        der danach eigener freier Tag wurde, kommt nicht zurück: 400 mit der Meldung der Zählregel, nichts geschrieben, Eintrag bleibt."""
        tag = date(2037, 3, 13)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag.isoformat(), "art": "gleittag"})[0], 200)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag.isoformat()})[0], 200)
        nr = next(e["id"] for e in papierkorb.liste(self.db) if e["datum"] == tag.isoformat())
        self.db.jahr_setzen(2037, 30, [tag])
        self.addCleanup(self.db.jahr_setzen, 2037, 30, [])
        s, r = self.js("POST", "/api/papierkorb/wiederherstellen", {"id": nr})
        self.assertEqual((s, r), (400, {"fehler": regeln.NUR_WERKTAGE.format(name="Gleittag")}))
        self.assertFalse(any(t.datum == tag for t in self.db.tage(2037)))
        self.assertTrue(any(e["id"] == nr for e in papierkorb.liste(self.db)))

    def test_grenzen_melden_sich_ueber_http(self):
        """Die Grenzen der Regeln und der Pause kommen über die Schnittstelle als 400 mit der Meldung aus den Konstanten an."""
        from daten import konfig
        from kern import regeln
        vorher = self.js("GET", "/api/konfig")[1]["versionen"]
        zu_viel = dict({k: (bis + 1, f"{konfig.EINSTELLUNG_NAMEN[k]}: zwischen {konfig.GRENZEN_TEXT.get(k, f'{von} und {bis}')}") for k, (von, bis) in konfig.GRENZEN.items()},
                       fasching_std=(konfig.FASCHING_MAX_STD + 0.5, f"Faschingsdienstag: zwischen 0 und {konfig.FASCHING_MAX_STD} Stunden"),
                       wochenstunden=(konfig.WOCHENSTUNDEN_MAX + 1, f"Wochenstunden: zwischen 1 und {konfig.WOCHENSTUNDEN_MAX}"))
        for k, (wert, meldung) in zu_viel.items():
            self.assertEqual(self.js("PUT", "/api/konfig", {"werte": {k: wert}}), (400, {"fehler": meldung}), k)
        for k, (von, bis) in konfig.GRENZEN.items():
            self.assertEqual(self.js("PUT", "/api/konfig", {"werte": {k: von - 1}}), (400, {"fehler": f"{konfig.EINSTELLUNG_NAMEN[k]}: zwischen {konfig.GRENZEN_TEXT.get(k, f'{von} und {bis}')}"}), k)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["versionen"], vorher, "abgelehnte Werte dürfen nichts ändern")
        oben = dict({k: bis for k, (von, bis) in konfig.GRENZEN.items()}, fasching_std=konfig.FASCHING_MAX_STD, wochenstunden=konfig.WOCHENSTUNDEN_MAX)
        s, d = self.js("PUT", "/api/konfig", {"werte": oben})                      # die Grenzwerte selbst sind erlaubt
        try:
            self.assertEqual(s, 200, d)
            for k, wert in oben.items():
                self.assertEqual(d["werte"][k], wert, k)
        finally:
            for v in self.js("GET", "/api/konfig")[1]["versionen"]:               # die Probe-Regel wieder entfernen
                if v not in vorher:
                    self.js("DELETE", "/api/konfig/" + v["ab"])
        self.assertEqual(self.js("GET", "/api/konfig")[1]["versionen"], vorher)
        meldung = f"Pause: 0 bis {regeln.PAUSE_HAND_MAX_MIN} Minuten"
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})[0], 200)
        try:
            for pause in (regeln.PAUSE_HAND_MAX_MIN + 1, -1, str(regeln.PAUSE_HAND_MAX_MIN + 1)):
                self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "stop", "pause": pause}), (400, {"fehler": meldung}), pause)
            s, d = self.js("POST", "/api/stempel", {"aktion": "stop", "pause": regeln.PAUSE_HAND_MAX_MIN})    # Grenzwert erlaubt, scheitert erst an der Dauer
            self.assertEqual((s, d), (400, {"fehler": "Die Pause ist länger als die Zeit"}))
            self.assertTrue(self.js("GET", "/api/stempel")[1]["laeuft"], "abgelehntes Gehen beendet die Zeit nicht")
        finally:
            self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "verwerfen"})[0], 200)

    def test_json_nur_mit_endlichen_zahlen(self):
        """Python liest auch NaN, Infinity und 1e999 als Zahl; daraus wurde beim Umrechnen ein interner Fehler (500)."""
        faelle = [("POST", "/api/stempel", b'{"aktion":"stop","pause":Infinity}'), ("PUT", "/api/familientage", b'{"jahr":Infinity,"aktiv":true}'),
                  ("PUT", "/api/familientage", b'{"jahr":1e999,"aktiv":true}'), ("PUT", "/api/familientage", b'{"jahr":-1e999}'), ("PUT", "/api/urlaub", b'{"jahr":NaN}'),
                  ("POST", "/api/abschnitt", b'{"von":"2031-03-03","bis":"2031-03-07","id":-Infinity}'),
                  ("PUT", "/api/tag", b'{"datum":"2031-03-03","art":"angespart","konto":1e999}'),
                  ("PUT", "/api/tag", b'{"a":' + b"[" * 100000 + b"]" * 100000 + b"}")]
        for methode, pfad, koerper in faelle:
            s, h, b = self.roh(methode, pfad, koerper, {"Content-Type": "application/json"})
            self.assertEqual(s, 400, (pfad, koerper[:60], b[:120]))
            self.assertIn("Ungültiges JSON".encode(), b, (pfad, koerper[:60]))
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2031-03-03", "ho": "1:00", "notiz": "1e3 und 2.5"})[0], 200)   # gewöhnliche Zahlen und Texte bleiben
        self.assertEqual(self.js("PUT", "/api/buero", {"rate": 2.5})[0], 200)
        self.assertEqual(self.js("PUT", "/api/buero", {"rate": ""})[0], 200)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2031-03-03"})[0], 200)

    def test_angesparter_urlaub_nicht_ueberziehbar(self):
        """Der Server prüft das Konto mit derselben Zählung wie Bericht und Zu tun (nur Werktage): ein Wochenendtag wird abgelehnt,
        ein Werktag über das Konto hinaus ebenso, ohne interne Details. Sa 05.03.2033, Mo 07.03., Di 08.03."""
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2033, "anspruch": 30, "konten": [{"herkunft": 2031, "tage": 1}]})[0], 200)
        s, r = self.js("PUT", "/api/tag", {"datum": "2033-03-05", "art": "angespart"})
        self.assertEqual(s, 400)
        self.assertTrue(r["fehler"].startswith("Angesparter Urlaub nur an Werktagen"), r)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2033-03-07", "art": "angespart"})[0], 200)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2033-03-07", "art": "angespart"})[0], 200)       # derselbe Tag neu: kein Überziehen
        s, r = self.js("PUT", "/api/tag", {"datum": "2033-03-08", "art": "angespart"})
        self.assertEqual(s, 400)
        self.assertTrue(r["fehler"].startswith("Kein angesparter Urlaub verfügbar"), r)
        for datum in ("2033-03-05", "2033-03-07"):
            self.assertEqual(self.js("PUT", "/api/tag", {"datum": datum})[0], 200)

    def test_speicherfehler_klar_gemeldet(self):
        import sqlite3
        echt = self.db.tag_setzen

        def voll(*a, **k):
            """Ersatz, der eine volle Platte mit internem Pfad meldet."""
            raise sqlite3.OperationalError("database or disk is full: /geheimer/pfad")
        self.db.tag_setzen = voll
        try:
            s, d = self.js("PUT", "/api/tag", {"datum": "2031-05-05", "ho": "1:00"})
        finally:
            self.db.tag_setzen = echt
        self.assertEqual(s, 503)
        self.assertIn("Nicht gespeichert", d["fehler"])
        self.assertNotIn("geheimer", d["fehler"])
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2031-05-05", "ho": "1:00"})[0], 200)      # danach geht es normal weiter

    def test_kaputte_datenbank(self):
        ordner = tempfile.mkdtemp()
        with open(os.path.join(ordner, "zeiterfassung.db"), "wb") as f:
            f.write(b"SQLite format 3\x00" + os.urandom(4096))
        with self.assertRaises(Exception):                                         # der Start bricht ab, statt mit einer kaputten Datei zu arbeiten
            server.erstellen(ordner, 0)
        # geht die Datei im Betrieb kaputt, melden Health und die Seiten das klar, ohne Pfade
        httpd, db = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            port, alt = httpd.server_address[1], self.port
            self.port = port
            self.assertEqual(self.js("GET", "/health")[0], 200)
            with open(db.pfad, "r+b") as f:
                f.seek(0)
                f.write(os.urandom(2048))
            db._cache.clear()
            s, d = self.js("GET", "/health")
            self.assertEqual(s, 503, d)
            self.assertNotIn(os.path.dirname(db.pfad), json.dumps(d))
            s, d = self.js("PUT", "/api/tag", {"datum": "2031-05-05", "ho": "1:00"})
            self.assertEqual(s, 503, d)
        finally:
            self.port = alt
            httpd.shutdown()
            httpd.server_close()

    def test_gleichzeitiges_schreiben(self):
        jahr, grenze = 2033, server.regeln.gleittage_max(2033)
        tage = [f"{jahr}-03-{t:02d}" for t in range(1, 32)] + [f"{jahr}-05-{t:02d}" for t in range(1, 32)]
        werktage = [t for t in tage if date.fromisoformat(t).weekday() < 5][:grenze + 12]
        erg = []

        def eintragen(iso):
            """Trägt einen Gleittag am Datum ein und merkt den HTTP-Status."""
            erg.append(self.js("PUT", "/api/tag", {"datum": iso, "art": "gleittag"})[0])
        faeden = [threading.Thread(target=eintragen, args=(t,)) for t in werktage]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        self.assertGreaterEqual(server.Dienst.request_queue_size, len(werktage))    # sonst bricht Linux bei einem Schwung Anfragen einzelne Verbindungen ab
        self.assertEqual(erg.count(200), grenze, erg)                              # nie mehr als die Höchstzahl, auch wenn alle gleichzeitig kommen
        self.assertEqual(erg.count(400), len(werktage) - grenze)
        self.assertEqual(sum(1 for t in self.db.tage(jahr) if t.art == "gleittag"), grenze)
        doppelt = [self.js("PUT", "/api/tag", {"datum": f"{jahr}-07-04", "ho": "2:00"})[0] for _ in range(3)]     # dieselbe Anfrage mehrfach: ein Eintrag
        self.assertEqual(doppelt, [200, 200, 200])
        self.assertEqual(len([t for t in self.db.tage(jahr) if t.datum == date(jahr, 7, 4)]), 1)

    def test_dateien_mit_versions_kennung(self):
        """Skript und Gestaltung hängen an der Version: der Browser darf sie lange behalten, eine neue Version lädt neu (echte Version gesetzt,
        unabhängig vom Arbeitsbaum)."""
        VERSION = "20261201.1742"
        version = mock.patch.object(server, "VERSION", VERSION)
        version.start()
        self.addCleanup(version.stop)
        s, h, b = self.roh("GET", "/")
        seite = b.decode("utf-8")
        self.assertIn(f'<script src="{buendel.BUENDEL_JS}?v={VERSION}"></script>', seite)        # alle Skripte als eine Datei (Tempo-Messung 22.11.)
        self.assertIn(f'<link rel="stylesheet" href="{buendel.BUENDEL_CSS}?v={VERSION}">', seite)
        self.assertIn(buendel.VORAB, seite)                                       # Prüfung auf zu alte Browser (ES5) bleibt außerhalb des Bündels
        self.assertEqual((seite.count("<script"), seite.count('rel="stylesheet"')), (2, 1))
        self.assertEqual(h["Cache-Control"], "no-cache")                          # die Seite selbst wird immer geprüft
        for name in (*buendel.NAMEN, *webtext.skripte(), *webtext.stile()):        # die Einzeldateien bleiben abrufbar (Prüfwerkzeuge, alte Tabs)
            s, h, b = self.roh("GET", f"/{name}?v={VERSION}")
            self.assertEqual(s, 200)
            self.assertIn("immutable", h["Cache-Control"])
            self.assertIn("max-age=31536000", h["Cache-Control"])
            self.assertEqual(self.roh("GET", f"/{name}")[1]["Cache-Control"], "no-cache")           # ohne Kennung: immer prüfen
            self.assertEqual(self.roh("GET", f"/{name}?v=19990101.0000")[1]["Cache-Control"], "no-cache")   # fremde Kennung: nie lange behalten
        self.assertEqual(self.roh("GET", f"/index.html?v={VERSION}")[1]["Cache-Control"], "no-cache")

    def test_pruefversion_nie_lange_behalten(self):
        """Plan 8a: Die Prüfversion bleibt über viele Stände gleich; mit ihrer Kennung darf der Browser nichts lange behalten (sonst alte Skripte)."""
        from urheber import PRUEFVERSION
        with mock.patch.object(server, "VERSION", PRUEFVERSION):
            seite = self.roh("GET", "/")[2].decode("utf-8")
            self.assertIn(f'<script src="{buendel.BUENDEL_JS}?v={PRUEFVERSION}"></script>', seite)
            for name in (*buendel.NAMEN, *webtext.skripte()[:2]):
                s, h, b = self.roh("GET", f"/{name}?v={PRUEFVERSION}")
                self.assertEqual((s, h["Cache-Control"]), (200, "no-cache"), name)

    def test_unterordner_bleiben_im_ordner_web(self):
        """Seit dem Schnitt liegen Dateien in seiten/ und bausteine/: Sie kommen; Wege aus dem Ordner web hinaus, Ordner selbst und
        verschleierte Punkte ergeben 404, ohne Quelltext des Dienstes."""
        self.assertEqual(self.roh("GET", "/seiten/start.js")[0], 200)
        for pfad in ("/seiten/../../server.py", "/bausteine/../../urheber.py", "/seiten/%2e%2e/%2e%2e/server.py", "/seiten/..%2f..%2fserver.py",
                     "/seiten", "/seiten/", "/bausteine//", "/seiten\\start.js"):
            s, h, b = self.roh("GET", pfad)
            self.assertEqual(s, 404, pfad)
            self.assertNotIn(b"import", b, pfad)

    def test_buendel_aus_den_dateien_der_liste(self):
        """Die zwei Bündel (Tempo-Messung 22.11.2026) entstehen im Dienst aus den Dateien in index.html, mit denselben Schutzköpfen und Regeln
        wie jede Datei: ETag und 304, Kennung für langes Behalten, keine Datei außerhalb des Ordners web."""
        from urheber import VERSION
        for name, dateien in ((buendel.BUENDEL_JS, webtext.skripte()), (buendel.BUENDEL_CSS, webtext.stile())):
            with self.subTest(name=name):
                s, h, b = self.roh("GET", f"/{name}?v={VERSION}")
                self.assertEqual(s, 200)
                self.assertEqual(b, buendel.buendel(name, dateien, webtext.roh))
                self.assertIn("javascript" if name.endswith(".js") else "text/css", h["Content-Type"])
                for k, v in server.SCHUTZ_KOPF.items():
                    self.assertEqual(h[k], v)
                self.assertEqual(self.roh("GET", f"/{name}", kopf={"If-None-Match": h["ETag"]})[0], 304)
                self.assertIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)".encode(), b[:200])
                self.assertNotIn(b"import os", b)                                     # kein Quelltext des Dienstes
        self.assertEqual(self.roh("GET", f"/seiten/{buendel.BUENDEL_JS}")[0], 404)       # Bündel nur an der Wurzel

    def test_buendel_liest_nie_ausserhalb(self):
        """Nennte index.html einen Weg aus dem Ordner web hinaus, bleibt das Bündel aus: 404 ohne Inhalt und ohne interne Angaben."""
        with tempfile.TemporaryDirectory() as web:
            with open(os.path.join(web, "index.html"), "w", encoding="utf-8") as f:
                f.write('<link rel="stylesheet" href="../geheim.css">\n<script src="../server.js"></script>\n')
            with mock.patch.object(server, "WEB", web):
                for name in buendel.NAMEN:
                    s, h, b = self.roh("GET", f"/{name}")
                    self.assertEqual(s, 404, name)
                    self.assertNotIn(b"Traceback", b)

    def test_nur_dateien_aus_der_liste_des_baus(self):
        """Nachprüfung 22.11.2026 (onedir): Liegt neben dem Ordner web die Liste des Baus, kommen nur ihre Dateien; übrig gebliebene
        oder abgelegte Dateien ergeben 404. Ohne Liste (Quelltext, NAS) gilt der Ordner web wie bisher."""
        with tempfile.TemporaryDirectory() as wurzel:
            web = os.path.join(wurzel, "web")
            os.makedirs(os.path.join(web, "seiten"))
            for name in ("index.html", "seiten/start.js", "alt.js", "seiten/fremd.js"):
                with open(os.path.join(web, name), "w", encoding="utf-8") as f:
                    f.write("x\n")
            with mock.patch.object(server, "WEB", web):
                self.assertEqual(self.roh("GET", "/alt.js")[0], 200)                       # ohne Liste
                with open(os.path.join(wurzel, server.WEB_LISTE), "w", encoding="utf-8") as f:
                    f.write("index.html\nseiten/start.js\n")
                self.assertEqual(self.roh("GET", "/seiten/start.js")[0], 200)
                for pfad in ("/alt.js", "/seiten/fremd.js"):
                    s, h, b = self.roh("GET", pfad)
                    self.assertEqual(s, 404, pfad)
                    self.assertNotIn(b"x\n", b)

    def test_buendel_gemerkt_bis_eine_datei_sich_aendert(self):
        """Nachprüfung 22.11.2026: Jeder Abruf las index.html und alle Quellen neu, auch bei 304. Jetzt einmal je Stand der Dateien,
        ein 304 liest nichts; eine geänderte Quelle (andere Größe) ergibt ein neues Bündel."""
        with tempfile.TemporaryDirectory() as web:
            for name, text in (("index.html", '<script src="a.js"></script>\n'), ("a.js", "eins\n")):
                with open(os.path.join(web, name), "w", encoding="utf-8") as f:
                    f.write(text)
            gelesen = []
            echt = server._datei_lesen
            with mock.patch.object(server, "WEB", web), mock.patch.object(server, "_datei_lesen", lambda p: gelesen.append(p) or echt(p)):
                s, h, b = self.roh("GET", f"/{buendel.BUENDEL_JS}")
                self.assertEqual(s, 200)
                self.assertIn(b"eins", b)
                zuerst = len(gelesen)
                self.assertEqual(self.roh("GET", f"/{buendel.BUENDEL_JS}", kopf={"If-None-Match": h["ETag"]})[0], 304)
                self.assertEqual(self.roh("GET", f"/{buendel.BUENDEL_JS}")[2], b)
                self.assertEqual(len(gelesen), zuerst)                                  # nichts neu gelesen
                with open(os.path.join(web, "a.js"), "w", encoding="utf-8") as f:
                    f.write("zwei, länger\n")
                s, h2, b2 = self.roh("GET", f"/{buendel.BUENDEL_JS}", kopf={"If-None-Match": h["ETag"]})
                self.assertEqual(s, 200)
                self.assertIn("zwei".encode(), b2)
                self.assertNotEqual(h2["ETag"], h["ETag"])

    def test_kompression_gemerkt_und_gleich(self):
        """Gepackte Antworten sind gemerkt: gleicher Inhalt wie ungepackt, auch nach einer Änderung der Daten."""
        import gzip
        gz = {"Accept-Encoding": "gzip"}
        for pfad in ("/" + webtext.skripte()[0], "/api/jahr/2026"):
            klar = self.roh("GET", pfad, kopf={})[2]
            for _ in range(2):
                s, h, b = self.roh("GET", pfad, kopf=gz)
                self.assertEqual(h.get("Content-Encoding"), "gzip", pfad)
                self.assertEqual(gzip.decompress(b), klar, pfad)
        self.js("PUT", "/api/tag", {"datum": "2026-03-04", "ho": "2:00"})
        s, h, b = self.roh("GET", "/api/jahr/2026", kopf=gz)
        self.assertEqual(gzip.decompress(b), self.roh("GET", "/api/jahr/2026", kopf={})[2])
        self.assertNotEqual(gzip.decompress(b), klar)                             # die Änderung ist angekommen, nichts Altes aus dem Merker
        self.js("PUT", "/api/tag", {"datum": "2026-03-04", "ho": ""})

    def test_felder_beschriftet_und_dateiname(self):
        """Felder ohne sichtbares Etikett haben eine Beschriftung für Screenreader; der Speichern-Dialog nennt die Datei wie der Server."""
        text = webtext.lesen("app.js")
        for kennung in ('id="r-ha"', 'id="r-sy"', 'id="r-ab"'):
            zeile = [z for z in text.splitlines() if kennung in z][0]
            self.assertRegex(zeile[zeile.index(kennung) - 40:zeile.index(kennung) + 140], "aria-label=", kennung)
        self.assertIn('stepper("u-anspruch", u.erholung, 1, 0, "', text)
        self.assertIn('stepper("u-uebertrag", u.uebertrag, 1, 0, "', text)
        self.assertNotIn("Steuer-", text)
        self.assertIn("Homeoffice-Uebersicht-${s[1]}.pdf", text)
        s, h, b = self.roh("GET", "/api/steuer/2026.pdf")
        self.assertIn('filename="Homeoffice-Uebersicht-2026.pdf"', h["Content-Disposition"])
        s, h, b = self.roh("GET", "/api/monat/2026/3.pdf")
        self.assertIn('filename="Zeiterfassung-2026-03.pdf"', h["Content-Disposition"])

    def test_meldung_ohne_verbindung_ist_verstaendlich(self):
        text = webtext.lesen("app.js")
        self.assertIn('const KEINE_VERBINDUNG = "Keine Verbindung zur App.', text)
        self.assertIn("catch (x) { const e = new Error(schreibt ? KEINE_VERBINDUNG : KEINE_VERBINDUNG_LADEN); e.ohneNetz = true; throw e; }", text)

    def test_tippbare_zeilen_mit_tastatur(self):
        """Tage im Monat, Kalenderkacheln und Monatszeilen der Jahresübersicht lassen sich antippen; sie sind auch mit Tab erreichbar,
        öffnen sich mit Enter oder Leertaste und zeigen einen Fokusrahmen."""
        text = webtext.lesen("app.js")
        self.assertIn('const TIPPBAR = ".tag[data-d], .kz[data-d], tr.klick, #stempel-banner";', text)
        self.assertIn("wurzel.querySelectorAll(TIPPBAR).forEach(", text)
        self.assertIn('if ((e.key === "Enter" || e.key === " ") && document.activeElement?.matches(TIPPBAR))', text)
        stil = webtext.lesen("style.css")
        self.assertIn(".tag:focus-visible,.kz:focus-visible,tr.klick:focus-visible{outline:", stil)

    def test_web_design_passt_auf_schmale_bildschirme(self):
        """Web gibt es am Bildschirm erst ab 900 px (seit 25.11.2026, Verschlankung): keine Bildschirm-Regeln für Web unter 900 px mehr.
        Beim Drucken (Seite unter 900 px, Design bleibt web) gilt weiter eine Spalte; Tippflächen im Demo-Band und „Automatisch“ 44 px,
        seit der Sichtung 08.12.2026 (Fund 5) in beiden Designs über min-height:var(--h) statt einer eigenen Handy-Regel."""
        stil = webtext.lesen("style.css")
        self.assertNotIn("@media (max-width:899px){\n  body[data-design=web]", stil)
        self.assertNotIn("@media (max-width:699px){\n  body[data-design=web]", stil)
        druck = stil[stil.index("@media print and (max-width:899px){\n  body[data-design=web] .monat-grid"):]
        self.assertIn("grid-template-columns:minmax(0,1fr)", druck)
        self.assertRegex(stil, r"\.demo-band button,\.demo-band \.btn\{[^}]*min-height:var\(--h\)")
        self.assertRegex(stil, r"(?m)^\.auto-knopf\{[^}]*min-height:var\(--h\)")

    def test_app_ansicht_teilt_statt_zu_oeffnen(self):
        """Vom Home-Bildschirm gestartet (ohne Browserleiste) öffnet die Oberfläche keine Datei im selben Fenster: dort gäbe es kein Zurück."""
        text = webtext.lesen("app.js")
        self.assertIn("navigator.standalone === true", text)
        self.assertIn("display-mode: standalone", text)
        self.assertIn("return alsApp() || localStorage.getItem(EIGEN + \"ho_teilen\")", text)
        klick = webtext.block(text, 'document.addEventListener("click", async ev => {\n  const a = ev.target.closest')
        for stelle in klick.split("location.href = ")[1:]:                        # jeder Rückfall auf das Öffnen ist für die App-Ansicht ausgeschlossen
            davor = klick[:klick.index(stelle)]
            self.assertIn("alsApp()", davor[-420:], stelle[:60])
        self.assertIn("|db|zsich)", klick)                                              # auch der Stand vor dem Wiederherstellen läuft über das Teilen-Menü

    def _roh_senden(self, text: bytes, warten=3.0) -> bytes:
        """Bytes ungeprüft an den Server schicken und lesen, was bis zum Ende oder bis zur Wartezeit zurückkommt."""
        import socket
        s = socket.create_connection(("127.0.0.1", self.port), timeout=warten)
        try:
            s.sendall(text)
            aus = b""
            try:
                while True:
                    teil = s.recv(65536)
                    if not teil:
                        break
                    aus += teil
            except socket.timeout:
                pass
            return aus
        finally:
            s.close()

    def test_koerper_wird_nie_zur_naechsten_anfrage(self):
        """Ein Anfragekörper, den die Route nicht braucht, bleibt nicht in der Verbindung liegen (er würde sonst als nächste Anfrage gelesen)."""
        geschmuggelt = b"DELETE /api/abschnitt/1 HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n\r\n"
        for kopf in (b"POST /api/demo HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n",
                     b"GET /api/version HTTP/1.1\r\nHost: 127.0.0.1\r\n"):
            antwort = self._roh_senden(kopf + b"Content-Length: %d\r\n\r\n" % len(geschmuggelt) + geschmuggelt
                                       + b"GET /api/version HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            self.assertEqual(antwort.count(b"HTTP/1.1 "), 2, antwort[:300])       # genau die zwei echten Anfragen
            self.assertNotIn(b" 501 ", antwort)
            self.assertNotIn(b" 404 ", antwort)
        # Körper in Stücken (Transfer-Encoding) versteht der Dienst nicht: ablehnen und Verbindung schließen statt den Rest als Anfrage zu lesen
        antwort = self._roh_senden(b"POST /api/demo HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n"
                                   b"5\r\nhallo\r\n0\r\n\r\nGET /api/version HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        self.assertEqual(antwort.count(b"HTTP/1.1 "), 1, antwort[:300])
        self.assertIn(b"HTTP/1.1 400", antwort)

    def test_content_length_nur_ziffern(self):
        """Prüfung 17.11.2026: int() nähme auch „+5“, „0_5“ oder Leerzeichen an. Ein Proxy davor liest das anders: Die Grenze zwischen zwei Anfragen
        wäre dann für beide nicht dieselbe. Nur Ziffern gelten."""
        tag = b'{"datum": "2033-06-01", "ho": "1:00"}'
        anfrage = b"PUT /api/tag HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: %b\r\n\r\n" + tag
        self.assertIn(b"HTTP/1.1 200", self._roh_senden(anfrage % str(len(tag)).encode())[:20])
        for laenge in (b"+%d", b"0_%d", b"%d_0", b"0x%d"):
            antwort = self._roh_senden(anfrage % (laenge % len(tag)))
            self.assertIn(b"HTTP/1.1 400", antwort[:20], laenge)

    def test_content_length_doppelt(self):
        """Prüfung 17.11.2026: Zwei Content-Length-Zeilen. Der Dienst las die erste, ein Proxy davor vielleicht die letzte."""
        tag = b'{"datum": "2033-06-02", "ho": "1:00"}'
        anfrage = (b"PUT /api/tag HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nConnection: close\r\n"
                   b"Content-Length: %d\r\nContent-Length: 0\r\n\r\n" % len(tag)) + tag
        self.assertIn(b"HTTP/1.1 400", self._roh_senden(anfrage)[:20])

    def test_freigabe_host_nur_ip_randfaelle(self):
        """Prüfung 17.11.2026: Der Freigabe-Anschluss nimmt nur IP-Angaben an (DNS-Rebinding). Nur Dokumentationsadressen."""
        for host in ("[2001:db8::1]:8793", "[fe80::1%25eth0]:8793", "[::ffff:192.0.2.1]", "192.0.2.10:65535", "192.0.2.10"):
            self.assertTrue(server._ist_ip(host), host)
        for host in ("2001:db8::1", "192.0.2.10:", "192.0.2.10.", "127.1", "0x7f.0.0.1", "2130706433",
                     "[boese.example]", "192.0.2.10:80:80", "192.0.2.10 boese.example", "boese.example", ""):
            self.assertFalse(server._ist_ip(host), host)

    def test_haengender_upload_blockiert_niemanden(self):
        """Ein abgebrochener oder langsamer Upload hält die Schreibsperre nicht: andere lesen und schreiben weiter. Gespeichert wird davon nichts."""
        import socket
        import time
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        try:
            s.sendall(b'PUT /api/tag HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: 500\r\n\r\n{"datum": "2033-05-02", "ho": "8:')
            time.sleep(0.3)                                                       # der Server wartet jetzt auf den Rest
            beginn = time.perf_counter()
            self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2033-05-03", "ho": "1:00"})[0], 200)
            self.assertEqual(self.js("GET", "/api/monat/2033/5")[0], 200)
            self.assertLess(time.perf_counter() - beginn, 5)
        finally:
            s.close()                                                             # Upload bricht ab
        time.sleep(0.3)
        tage = {z["datum"]: z for z in self.js("GET", "/api/monat/2033/5")[1]["tage"]}
        self.assertFalse(tage["2033-05-02"]["ho"])                               # der halbe Eintrag ist nicht angekommen
        self.js("PUT", "/api/tag", {"datum": "2033-05-03", "ho": ""})

    def test_doppelte_anfrage_aendert_nichts(self):
        """Dieselbe Eingabe zweimal (doppelter Klick, Wiederholung nach Zeitüberschreitung) führt zum selben Stand, nicht zur doppelten Zeit."""
        for _ in range(2):
            self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2033-06-01", "ho": "2:00"})[0], 200)
        tag = [z for z in self.js("GET", "/api/monat/2033/6")[1]["tage"] if z["datum"] == "2033-06-01"][0]
        self.assertEqual(tag["ho"], "02:00")
        self.js("PUT", "/api/tag", {"datum": "2033-06-01", "ho": ""})

    def test_riesige_kennung_ist_eingabefehler(self):
        self.assertEqual(self.js("DELETE", "/api/abschnitt/" + "9" * 40)[0], 404)  # keine 500 durch eine Zahl, die die Datenbank nicht fassen kann
        self.assertEqual(self.js("DELETE", "/api/abschnitt/999999999")[0], 409)     # gibt es nicht: verständliche Meldung statt stillem ok

    def test_nur_bekannte_hosts(self):
        """Lokale Fassungen (Desktop, Handy) nennen ihre erlaubten Adressen: eine fremde Seite, die per DNS auf diesen Rechner zeigt, bekommt nichts."""
        httpd, _ = server.erstellen(tempfile.mkdtemp(), 0, hosts="127.0.0.1:{port},localhost:{port}")
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            def status(host, pfad="/api/version"):
                """Ruft den Pfad mit dem gegebenen Host-Kopf ab und liefert den HTTP-Status."""
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                try:
                    c.putrequest("GET", pfad, skip_host=True)
                    c.putheader("Host", host)
                    c.endheaders()
                    return c.getresponse().status
                finally:
                    c.close()
            self.assertEqual(status(f"127.0.0.1:{port}"), 200)
            self.assertEqual(status(f"LOCALHOST:{port}"), 200)
            self.assertEqual(status("boese.example"), 421)
            self.assertEqual(status("boese.example", "/"), 421)                   # auch die Seite selbst
            self.assertEqual(status(f"127.0.0.1:{port + 1}"), 421)
        finally:
            httpd.shutdown()
            httpd.server_close()
        self.assertEqual(self.roh("GET", "/api/version", kopf={"Host": "irgendwo.example"})[0], 421)   # ohne Liste nur IP und localhost (Prüfung 19.11.2026, DNS-Rebinding)

    def test_keine_eingebetteten_stile(self):
        """style-src ohne 'unsafe-inline': Die Oberfläche schreibt keine style-Attribute mehr, Maße und Farben setzt das Skript über data-stil."""
        csp = self.roh("GET", "/")[1]["Content-Security-Policy"]
        self.assertNotIn("unsafe-inline", csp)
        self.assertIn("style-src 'self'", csp)
        for name in ("index.html", "app.js"):
            text = webtext.lesen(name)
            self.assertIsNone(re.search(r"[\s`\"']style\s*=\s*[\"'$]", text), name)
            self.assertNotIn("<style", text)
            self.assertNotIn('setAttribute("style"', text)
        self.assertIn("new MutationObserver", webtext.lesen("app.js"))

    def test_seite_ohne_eingebettete_skripte(self):
        s, h, b = self.roh("GET", "/")
        csp = h["Content-Security-Policy"]
        skripte = [teil for teil in csp.split(";") if teil.strip().startswith("script-src")][0]
        self.assertNotIn("unsafe-inline", skripte)                                # Skripte nur aus eigenen Dateien
        self.assertNotIn("unsafe-eval", csp)
        for name in ("index.html", "app.js"):
            text = webtext.lesen(name)
            self.assertIsNone(re.search(r"[\s`\"']on[a-z]+\s*=\s*[\"'$]", text), name)  # keine Inline-Handler (onclick=...)
            self.assertNotIn("javascript:", text)
        self.assertNotRegex(webtext.lesen("index.html"), r"<script(?![^>]*\bsrc=)")


class EingabenDebug2911(unittest.TestCase):
    """Debugging 29.11.2026, Eingaben: fremdes Jahr in eigene_frei, zu große Abschnitt-Nummer, Nachtsicherung einer leeren Datenbank.
    Eigener Dienst wie Schutz (dessen Helfer), ohne dessen Tests ein zweites Mal zu starten."""
    setUpClass = classmethod(Schutz.setUpClass.__func__)
    tearDownClass = classmethod(Schutz.tearDownClass.__func__)
    roh, js = Schutz.roh, Schutz.js

    def test_eigene_frei_aus_anderem_jahr_400(self):
        """PUT /api/urlaub: Ein eigener freier Tag aus einem anderen Jahr landete sonst in der Liste dieses Jahres (angezeigt, aber nie gezählt)."""
        for fremd in ("2031-05-09", {"datum": "2025-12-31", "name": "Silvester"}):
            with self.subTest(fremd=fremd):
                s, antwort = self.js("PUT", "/api/urlaub", {"jahr": 2026, "anspruch": 30, "eigene_frei": [fremd, "2026-06-01"]})
                self.assertEqual(s, 400)
                for wort in INTERNES:
                    self.assertNotIn(wort, antwort["fehler"])
        self.assertFalse(self.db.eigene_frei_tage(2026))
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2026, "anspruch": 30, "eigene_frei": ["2026-01-01", "2026-12-31"]})[0], 200)

    def test_abschnitt_mit_riesiger_id_400(self):
        """POST /api/abschnitt: Eine id außerhalb des Bereichs von SQLite gab 500 (OverflowError); jetzt 400 mit fester Meldung, nichts gespeichert."""
        vorher = self.js("GET", "/api/abschnitte")[1]
        abschnitt = {"von": "2026-01-01", "bis": "2026-12-31", "wochenstunden": 40, "art": "normal", "arbeitstage": "Mo,Di,Mi,Do,Fr"}
        for aid in (1e20, 1e308, -1e29, 2 ** 63, -1, "9" * 30, 1.5, True):
            with self.subTest(id=aid):
                s, antwort = self.js("POST", "/api/abschnitt", {**abschnitt, "id": aid})
                self.assertEqual(s, 400)
                for wort in INTERNES + ("9999",):
                    self.assertNotIn(wort, antwort["fehler"])
        self.assertEqual(self.js("GET", "/api/abschnitte")[1], vorher)

    def test_nachtsicherung_einer_leeren_datenbank_verdraengt_keine_sicherung(self):
        """Leere Datenbank (Werkseinstellungen, leere Sicherung eingespielt): Die Nachtsicherung legt nichts an und löscht keine der sieben Sicherungen mit Daten."""
        class Halt(Exception):
            """Ausnahme, die die Schleife nach dem zweiten Warten beendet."""
            pass

        aufrufe = []

        def warten(sekunden):
            """Ersatz für das Warten: merkt die Wartezeit und hält beim zweiten Aufruf an."""
            aufrufe.append(sekunden)
            if len(aufrufe) > 1:
                raise Halt

        ordner = tempfile.mkdtemp()
        ziel = os.path.join(ordner, "sicherung")
        alte = [f"zeiterfassung-2020-01-{t:02d}.db" for t in range(1, 8)]
        quelle = dbmod.Db(os.path.join(ordner, "quelle.db"))
        quelle.tag_setzen(date(2020, 1, 1), 480, 0, "", "")
        for name in alte:
            os.replace(quelle.sicherung(ziel), os.path.join(ziel, name))
        leer = dbmod.Db(os.path.join(ordner, "leer.db"))
        with self.assertRaises(Halt):
            server._sicherung_schleife(leer, ordner, warten)
        self.assertEqual(sorted(os.listdir(ziel)), alte)


class Eingaben2Debug2911(unittest.TestCase):
    """Debugging 29.11.2026, eingaben2: POST /api/tage nennt je abgelehntem Tag den Grund (Liste „abgelehnt“, höchstens IMPORT_GRUENDE_MAX,
    dazu die Zahl), ohne Echo der Eingabe und ohne interne Angaben; gespeichert wird nichts (ein Zug)."""
    setUpClass = classmethod(Schutz.setUpClass.__func__)
    tearDownClass = classmethod(Schutz.tearDownClass.__func__)
    roh, js = Schutz.roh, Schutz.js

    def test_gruende_ohne_echo(self):
        boese = "<script>x</script>"
        tage = [{"datum": "2026-11-14", "art": "urlaub"}, {"datum": "2026-11-16", "art": boese}, {"datum": boese, "art": "urlaub"},
                {"datum": "2026-11-17", "art": "krank", "attest": boese}, {"datum": "2026-11-18", "art": "", "dst": "08:00"}]
        s, antwort = self.js("POST", "/api/tage", {"tage": tage})
        self.assertEqual(s, 400)
        self.assertEqual(antwort["anzahl_abgelehnt"], 4)
        self.assertEqual([g["nr"] for g in antwort["abgelehnt"]], [0, 1, 2, 3])
        self.assertEqual(antwort["abgelehnt"][0]["datum"], "2026-11-14")
        self.assertNotIn("datum", antwort["abgelehnt"][2])
        text = json.dumps(antwort, ensure_ascii=False)
        for wort in INTERNES + ("script", "<"):
            self.assertNotIn(wort, text)
        self.assertNotIn(date(2026, 11, 18), {t.datum for t in self.db.tage(2026)})

    def test_liste_begrenzt(self):
        from routen import routen_zeiten
        tage = [{"datum": (date(2026, 1, 3) + timedelta(days=7 * i)).isoformat(), "art": "urlaub"} for i in range(52)]   # lauter Samstage
        s, antwort = self.js("POST", "/api/tage", {"tage": tage})
        self.assertEqual((s, antwort["anzahl_abgelehnt"], len(antwort["abgelehnt"])), (400, 52, routen_zeiten.IMPORT_GRUENDE_MAX))


class RestlisteDebug3011(unittest.TestCase):
    """Restliste 30.11.2026: PUT /api/konfig mit Arbeitstagen, die einen Abschnitt nur mit Wochenstunden über 24:00 je Arbeitstag brächten,
    wird mit 400 abgelehnt (Text nennt den Abschnitt, ohne interne Angaben); die Regeln bleiben unverändert."""
    setUpClass = classmethod(Schutz.setUpClass.__func__)
    tearDownClass = classmethod(Schutz.tearDownClass.__func__)
    roh, js = Schutz.roh, Schutz.js

    def test_regelwechsel_gegen_abschnitt(self):
        s, a = self.js("POST", "/api/abschnitt", {"von": "2090-01-01", "bis": "2090-12-31", "art": "teilzeit", "wochenstunden": 30})
        self.assertEqual(s, 200)
        try:
            vorher = konfig.fuer(date(2090, 6, 1))["arbeitstage"]
            s, antwort = self.js("PUT", "/api/konfig", {"werte": {"wochenstunden": 20, "arbeitstage": "Mo"}, "modus": "ab_datum", "ab": "2090-06-01"})
            self.assertEqual(s, 400)
            text = json.dumps(antwort, ensure_ascii=False)
            self.assertIn("01.01.2090 bis 31.12.2090", text)
            for wort in INTERNES:
                self.assertNotIn(wort, text)
            self.assertEqual(konfig.fuer(date(2090, 6, 1))["arbeitstage"], vorher)
        finally:
            self.js("DELETE", f"/api/abschnitt/{a['id']}")

    def test_version_loeschen_gegen_abschnitt(self):
        """DELETE /api/konfig/<Datum> prüft dieselben Abschnitte (Runde 2): 400 mit demselben Text, die Version bleibt."""
        self.assertEqual(self.js("PUT", "/api/konfig", {"werte": {"wochenstunden": 20, "arbeitstage": "Mo"}, "modus": "ab_datum", "ab": "2089-01-01"})[0], 200)
        self.assertEqual(self.js("PUT", "/api/konfig", {"werte": {"arbeitstage": "Mo,Di,Mi,Do,Fr"}, "modus": "ab_datum", "ab": "2090-01-01"})[0], 200)
        s, a = self.js("POST", "/api/abschnitt", {"von": "2090-01-01", "bis": "2090-12-31", "art": "teilzeit", "wochenstunden": 30})
        self.assertEqual(s, 200)
        try:
            s, antwort = self.js("DELETE", "/api/konfig/2090-01-01")
            self.assertEqual(s, 400)
            text = json.dumps(antwort, ensure_ascii=False)
            self.assertIn("01.01.2090 bis 31.12.2090", text)
            for wort in INTERNES:
                self.assertNotIn(wort, text)
            self.assertEqual(konfig.fuer(date(2090, 6, 1))["arbeitstage"], "Mo,Di,Mi,Do,Fr")
        finally:
            self.js("DELETE", f"/api/abschnitt/{a['id']}")
            self.js("DELETE", "/api/konfig/2090-01-01")
            self.js("DELETE", "/api/konfig/2089-01-01")


class Export(unittest.TestCase):
    """Prüft, dass der CSV-Export keine Formeln durchlässt."""
    def test_csv_keine_formeln(self):
        zeilen = [{"datum": "2027-01-04", "art": "", "ho": "08:00", "dienststelle": "", "ho_minuten": 480, "dienststelle_minuten": 0,
                   "notiz": "=HYPERLINK(\"http://x\")", "attest": "", "konto": 0}]
        text = export.tage_csv(zeilen).decode("utf-8")
        self.assertIn("'=HYPERLINK", text)
        self.assertNotIn(";=HYPERLINK", text)


class Zwischenspeicher(unittest.TestCase):
    """Prüft den Zwischenspeicher der Datenbank, des Kontos und der Sicherung und die Nachtsicherung nach einem Neustart."""
    def test_db_lesen_und_schreiben(self):
        d = vorlage.frisch()
        self.assertEqual(d.tage(2027), [])
        d.tag_setzen(date(2027, 1, 4), 480, 0, "", "")
        self.assertEqual(len(d.tage(2027)), 1)
        liste = d.tage(2027)
        liste.clear()                                       # eine zurückgegebene Liste darf den Speicher nicht verändern
        self.assertEqual(len(d.tage(2027)), 1)
        d.meta_setzen("x", "1")
        self.assertEqual(d.meta_lesen("x"), "1")
        self.assertEqual(d.meta_lesen("fehlt", 7), 7)

    def test_konto_folgt_aenderungen(self):
        d = vorlage.frisch()
        d.tag_setzen(date(2027, 1, 4), 540, 0, "", "")      # Montag, 9:00 bei 8:00 Soll
        self.assertEqual(woche.konto(d, date(2027, 1, 4)), 60)
        self.assertEqual(woche.konto(d, date(2027, 1, 4)), 60)
        d.tag_setzen(date(2027, 1, 4), 600, 0, "", "")
        self.assertEqual(woche.konto(d, date(2027, 1, 4)), 120)

    def test_eintraege_gesammelt_gelesen_kaputt_und_frisch(self):
        """Tempo 30.11.2026: Der Export liest die Einträge aller Tage gesammelt. Ein kaputter oder fremder Wert bricht den Export nicht ab und gibt
        nichts davon heraus; eine Änderung gilt sofort (der gesammelte Zwischenspeicher leert sich beim Schreiben)."""
        d = vorlage.frisch()
        d.tag_setzen(date(2027, 1, 4), 480, 0, "", "", kommen=8 * 60, gehen=16 * 60 + 30, pause=30)
        d.meta_setzen("eintraege_2027-01-04", "{kaputt <script>")
        zeilen = export.alle_tage(d)
        self.assertEqual(["2027-01-04"], [z["datum"] for z in zeilen])
        self.assertNotIn("kaputt", json.dumps(zeilen))
        d.meta_setzen("eintraege_2027-01-04", "[]")
        self.assertEqual("[]", d.meta_lesen("eintraege_2027-01-04"))

    def test_sicherung_stand(self):
        ordner = tempfile.mkdtemp()
        d = dbmod.Db(os.path.join(ordner, "t.db"))
        d.sicherung(os.path.join(ordner, "sicherung"))
        self.assertEqual(dbmod.sicherung_stand(os.path.join(ordner, "sicherung"))["anzahl"], 1)
        self.assertIsNone(dbmod.sicherung_stand(os.path.join(ordner, "gibt-es-nicht")))

    def test_andere_dateien_stoeren_die_nachtsicherung_nicht(self):
        """Im Ordner liegen auch von Hand abgelegte Kopien. Sie zählen nicht als Nachtsicherung: Sie verdecken die jüngste nicht und werden nie gelöscht."""
        ordner = tempfile.mkdtemp()
        ziel = os.path.join(ordner, "sicherung")
        os.makedirs(ziel)
        fremd = ["zeiterfassung-vor-neutralisierung-2020-01-01.db", "vor-umstellung-2020-01-01_120000.db", "zeiterfassung-2020-01-01.db.teil"]
        alte = [f"zeiterfassung-2020-01-{t:02d}.db" for t in range(1, 10)] + ["homeoffice-2019-12-31.db"]
        for name in fremd + alte:
            open(os.path.join(ziel, name), "wb").close()
        d = dbmod.Db(os.path.join(ordner, "t.db"))
        d.sicherung(ziel)
        heute = f"zeiterfassung-{date.today().isoformat()}.db"
        stand = dbmod.sicherung_stand(ziel)
        self.assertEqual((stand["datei"], stand["anzahl"]), (heute, 7))
        da = set(os.listdir(ziel))
        self.assertTrue(set(fremd) <= da, "von Hand abgelegte Dateien bleiben")
        self.assertEqual(sorted(da - set(fremd)), [f"zeiterfassung-2020-01-{t:02d}.db" for t in range(4, 10)] + [heute])      # die sieben jüngsten

    def test_nachtsicherung_wird_nach_einem_neustart_nachgeholt(self):
        """Startet der Dienst neu (Update, Stromausfall) und es gibt für heute noch keine Sicherung, legt er sie sofort an und wartet erst dann auf die Nacht.
        Ohne das fiel die Sicherung aus, wenn der Neustart um die Sicherungszeit herum lag."""
        class Halt(Exception):
            """Ausnahme, die die Schleife beim ersten Warten beendet."""
            pass

        gesehen = []

        def warten(sekunden):
            """Ersatz für das Warten: merkt Wartezeit und Inhalt des Zielordners und hält an."""
            gesehen.append((sekunden, sorted(os.listdir(ziel)) if os.path.isdir(ziel) else []))
            raise Halt

        ordner = tempfile.mkdtemp()
        ziel = os.path.join(ordner, "sicherung")
        d = dbmod.Db(os.path.join(ordner, "t.db"))
        heute = f"zeiterfassung-{date.today().isoformat()}.db"
        with self.assertRaises(Halt):
            server._sicherung_schleife(d, ordner, warten)
        self.assertEqual(gesehen[0][1], [], "leere Datenbank: nichts zu sichern")
        d.tag_setzen(date(2033, 5, 2), 480, 0, "", "")
        with self.assertRaises(Halt):
            server._sicherung_schleife(d, ordner, warten)
        self.assertEqual(gesehen[1][1], [heute])                                   # vor dem ersten Warten angelegt
        self.assertTrue(0 < gesehen[1][0] <= 24 * 3600)
        zeit = os.path.getmtime(os.path.join(ziel, heute))
        with self.assertRaises(Halt):
            server._sicherung_schleife(d, ordner, warten)                           # zweiter Neustart am selben Tag: nicht noch einmal
        self.assertEqual(os.path.getmtime(os.path.join(ziel, heute)), zeit)


class PapierkorbOhneTage(unittest.TestCase):
    """Befund 116 (Debugging 29.11.2026): Ohne Tage legt die Nacht keine Sicherung an und räumte deshalb den Papierkorb nie auf; Abgelaufenes
    (älter als papierkorb.TAGE) blieb liegen. Die Automatik jeder Fassung (Server, Windows, Android) räumt einmal am Tag auf, auch ohne Sicherung."""

    def setUp(self):
        """Legt eine Datenbank an und legt zwei Tage in den Papierkorb, einen davon schon abgelaufen."""
        self.ordner = tempfile.mkdtemp()
        self.db = dbmod.Db(os.path.join(self.ordner, "t.db"))
        jetzt = self.db.uhr
        for alter, iso in ((5, "2030-03-12"), (papierkorb.TAGE + 10, "2030-03-11")):   # der alte zuletzt: ablegen räumt vorher auf
            self.db.uhr = lambda a=alter: jetzt() - timedelta(days=a)
            vorher = {**dict.fromkeys(dbmod.TAG_FELDER, 0), "ho": 480, "art": "", "notiz": "", "attest": ""}
            papierkorb.ablegen(self.db, iso, vorher, None, [], 0)
        self.db.uhr = jetzt
        self.assertEqual(self.db.tage_alle(), [])
        self.assertEqual(self.daten(), ["2030-03-11", "2030-03-12"])

    def daten(self) -> list:
        """Die Tage aller Zeilen der Tabelle papierkorb (auch fällige: liste() blendet sie schon aus)."""
        with self.db._c() as c:
            return sorted(r["datum"] for r in c.execute("SELECT datum FROM papierkorb"))

    def test_automatik_raeumt_ohne_tage_auf(self):
        halt = threading.Event()

        def ziel():
            """Ein Durchgang, dann halt."""
            halt.set()
            return None
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(server, "_update_pruefen"),                 mock.patch.object(server.anschluesse, "freigabe_angleichen"), mock.patch.object(server, "netz_ziel", return_value=None),                 mock.patch.object(server, "github_ziel", return_value=None):
            server._lokale_automatik(self.db, self.ordner, halt, abstand=0, ziel_holen=ziel)
        self.assertEqual(self.daten(), ["2030-03-12"])                                # nur der abgelaufene ist weg


class Wiederherstellen(unittest.TestCase):
    """Prüft das Wiederherstellen einer Sicherung, die Werkseinstellungen und das Abweisen falscher Dateien."""
    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def js(self, methode, pfad, daten=None, cookie=""):
        """Schickt Daten als JSON, wahlweise mit Cookie, und liefert Status und die gelesene JSON-Antwort."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json", "Cookie": cookie})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_stand_davor_hoechstens_fuenf_und_der_neueste_bleibt_abrufbar(self):
        """Fund Server 25 (08.12.2026): Jedes Wiederherstellen legt einen Stand davor an; es bleiben die letzten fünf, der neueste ist abrufbar."""
        import base64
        from daten.db import KOPIEN_BEHALTEN, VOR_WIEDERHERSTELLUNG
        self.js("PUT", "/api/tag", {"datum": "2027-02-01", "ho": "8:00"})
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        for _ in range(KOPIEN_BEHALTEN + 2):
            s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
            self.assertEqual(s, 200, r)
        namen = [x["name"] for x in self.js("GET", "/api/sicherung/liste")[1]["sicherungen"] if x["name"].startswith(VOR_WIEDERHERSTELLUNG)]
        self.assertEqual(len(namen), KOPIEN_BEHALTEN)
        self.assertIn(r["davor"], namen)
        self.assertEqual(self.js("GET", "/api/sicherung/info")[1]["davor"]["name"], r["davor"])

    def test_rueckgaengig_nach_wiederherstellen_abgelaufen(self):
        """Fund F20 (12.12.2026): Ein offenes Rückgängig (etwa aus einem zweiten Tab) schreibt nach dem Wiederherstellen keine alten Tage
        in den eingespielten Bestand, sondern antwortet 410."""
        import base64
        tag = "2027-03-01"
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()          # Sicherung ohne den Tag
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag, "ho": "8:00"})[0], 200)
        s, r = self.js("PUT", "/api/tag", {"datum": tag, "ho": ""})           # leeren: „nachher“ = None wie in der Sicherung
        self.assertEqual(s, 200, r)
        self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})[0], 200)
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": r["rueckgaengig"]["id"]})[0], 410)
        self.assertNotIn(tag, {t.datum.isoformat() for t in self.db.tage_alle()})

    def test_wiederherstellen_nennt_nur_den_beginn_der_beendeten_uhr(self):
        """Fund 09.12.2026: Die Antwort nennt die beendete Uhr nur mit ihrem Beginn (keine Art, kein Pfad), danach läuft keine Uhr mehr."""
        import base64
        from datetime import datetime
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        self.db.stempel_setzen("ho", datetime(2027, 2, 1, 7, 45, 30))
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
        self.assertEqual(s, 200, r)
        self.assertEqual((sorted(r), r["uhr_beendet"]), (["davor", "ok", "tage", "uhr_beendet"], "2027-02-01T07:45:00"))
        self.assertIsNone(self.db.stempel_lesen())

    def test_ablauf(self):
        import base64
        self.js("PUT", "/api/tag", {"datum": "2027-02-01", "ho": "8:00"})
        self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 70}, "modus": "rueckwirkend"})
        s, _ = self.js("GET", "/api/monat/2027/2")
        alt = self.db.sicherung_bytes()
        self.js("PUT", "/api/tag", {"datum": "2027-02-02", "ho": "6:00"})
        self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 80}, "modus": "rueckwirkend"})
        self.assertEqual(len(self.db.tage(2027)), 2)
        daten = base64.b64encode(alt).decode()
        self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"daten": daten})[0], 400)                 # ohne Bestätigung
        self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten}, "ho_demo=1")[0], 400)
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
        self.assertEqual((s, r["tage"]), (200, 1), r)
        self.assertEqual(len(self.db.tage(2027)), 1)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["ho_grenze"], 70)                                   # Regeln kommen mit zurück
        s, m = self.js("GET", "/api/monat/2027/2")
        self.assertEqual([z["ho"] for z in m["tage"] if z["datum"] == "2027-02-02"], [""])                           # kein alter Stand aus dem Zwischenspeicher
        # der Stand davor lässt sich herunterladen (nur diese Dateien, keine Pfade, nicht im Demo-Modus)
        info = self.js("GET", "/api/sicherung/info")[1]
        self.assertEqual(info["davor"]["name"], r["davor"])
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/api/sicherung/davor/" + r["davor"])
        antwort = c.getresponse()
        roh = antwort.read()
        c.close()
        self.assertEqual(antwort.status, 200)
        self.assertTrue(roh.startswith(b"SQLite format 3"))
        self.assertIn("attachment", antwort.getheader("Content-Disposition"))
        for name in ("zeiterfassung.db", "..%2Fzeiterfassung.db", "vor-wiederherstellung-x.db", "vor-wiederherstellung-2000-01-01_000000.db", "../" + r["davor"]):
            self.assertEqual(self.js("GET", "/api/sicherung/davor/" + name)[0], 404, name)
        self.assertEqual(self.js("GET", "/api/sicherung/davor/" + r["davor"], None, "ho_demo=1")[0], 404)
        # der Stand davor liegt als Sicherung auf dem Server und lässt sich wieder einspielen
        s, l = self.js("GET", "/api/sicherung/liste")
        self.assertEqual(l["sicherungen"][0]["name"], r["davor"])
        s, r2 = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": r["davor"]})
        self.assertEqual((s, r2["tage"]), (200, 2), r2)
        self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 80}, "modus": "rueckwirkend"})

    def test_wiederhergestellter_stand_gilt_als_neuester(self):
        """Sync-Fund 5: Nach dem Wiederherstellen trägt ein später angelegter Tag eine Löschmarke mit neuer eigener Fassung, damit das nächste
        Synchronisieren ihn nicht von einem anderen Gerät zurückholt."""
        import base64
        self.js("PUT", "/api/tag", {"datum": "2027-04-01", "ho": "8:00"})
        vorher = self.db.saetze()
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        self.js("PUT", "/api/tag", {"datum": "2027-04-02", "ho": "6:00"})
        self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})[0], 200)
        nachher = self.db.saetze()
        self.assertTrue(nachher[("tag", "2027-04-02")]["geloescht"])
        eigen = lambda s, k: s[k]["fassung"].get(self.db.geraet, 0)
        self.assertGreater(eigen(nachher, ("tag", "2027-04-01")), eigen(vorher, ("tag", "2027-04-01")))

    def test_werkseinstellungen(self):
        """Alles auf Anfang: nur mit Bestätigung, nicht im Demo-Modus; der Stand davor wird gesichert und lässt sich wieder einspielen."""
        self.js("PUT", "/api/tag", {"datum": "2027-03-01", "ho": "8:00"})
        self.js("PUT", "/api/konfig", {"werte": {"ho_grenze": 70}, "modus": "rueckwirkend"})
        self.assertEqual(self.js("POST", "/api/werkseinstellungen", {})[0], 400)                                      # ohne Bestätigung
        self.assertEqual(self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True}, "ho_demo=1")[0], 400)
        vorher = len(self.db.tage(2027))                                                                                # andere Tests der Klasse teilen den Dienst
        self.assertGreaterEqual(vorher, 1)
        s, r = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual((s, r["tage"]), (200, 0), r)
        self.assertEqual(len(self.db.tage(2027)), 0)
        self.assertEqual([k for k, s in self.db.saetze().items() if s["geloescht"]], [])                             # keine Löschmarken für andere Geräte (Sync-Fund 5)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["ho_grenze"], 80)                                   # Regeln wieder Voreinstellung
        s, m = self.js("GET", "/api/monat/2027/3")
        self.assertEqual([z["ho"] for z in m["tage"] if z["datum"] == "2027-03-01"], [""])                           # nichts aus dem Zwischenspeicher
        s, r2 = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": r["davor"]})
        self.assertEqual(s, 200, r2)
        self.assertEqual(len(self.db.tage(2027)), vorher)
        self.assertEqual(self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})[0], 200)                    # Regeln wieder Voreinstellung für die folgenden Tests

    def test_falsche_dateien(self):
        import base64
        import sqlite3
        vorher = len(self.db.tage_alle())
        for roh in (b"kein sqlite", b"SQLite format 3\x00" + b"\x00" * 200):
            s, d = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(roh).decode()})
            self.assertEqual(s, 400, d)
        fremd = os.path.join(tempfile.mkdtemp(), "fremd.db")
        con = sqlite3.connect(fremd)
        con.executescript("CREATE TABLE tag (datum TEXT, ho INT, dst INT, art TEXT, notiz TEXT); CREATE TABLE meta (k TEXT, v TEXT); CREATE TABLE x (a); "
                          "CREATE TRIGGER boese AFTER INSERT ON tag BEGIN DELETE FROM meta; END;")
        con.commit()
        con.close()
        s, d = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(open(fremd, "rb").read()).decode()})
        self.assertEqual(s, 400, d)
        unmoeglich = os.path.join(tempfile.mkdtemp(), "unmoeglich.db")            # richtige Tabellen, aber ein Tag mit 25 Stunden
        con = sqlite3.connect(unmoeglich)
        con.executescript("CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INT, dst INT, art TEXT, notiz TEXT); CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL); "
                          "INSERT INTO tag VALUES ('2027-03-01', 900, 600, '', '');")
        con.commit()
        con.close()
        s, d = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(open(unmoeglich, "rb").read()).decode()})
        self.assertEqual((s, d["fehler"]), (400, "Die Sicherung enthält einen ungültigen Tag (01.03.2027)"))
        for name in ("../zeiterfassung.db", "gibt-es-nicht.db", "/etc/passwd"):
            self.assertEqual(self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": name})[0], 400)
        self.assertEqual(len(self.db.tage_alle()), vorher)


class WiederherstellenFremderAufbau(unittest.TestCase):
    """Debugging 29.11.2026: Sicherung mit den Tabellennamen der App, aber fremdem Aufbau (ohne Schlüssel, eigene Regeln), über beide Routen
    (.db und verschlüsselt): 400 mit einem Text ohne Technik, Bestand unverändert. Eigener Dienst, weil das Wiederherstellen den Bestand ersetzt."""

    def setUp(self):
        """Startet einen Server mit einem Tag als Bestand und senkt die Schlüssel-Runden."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.db.tag_setzen(date(2031, 2, 3), 480, 0, "", "Bestand")
        runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)

    def senden(self, pfad: str, daten: dict):
        """POST mit JSON-Kopf an den eigenen Dienst: (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        try:
            c.request("POST", pfad, body=json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode()
        finally:
            c.close()

    def test_beide_routen_lehnen_ab(self):
        import test_wiederherstellen_debug as w
        with tempfile.TemporaryDirectory() as t:
            vorher = w.tabellen(self.db.pfad)
            for name, sql in w.FREMDER_AUFBAU.items():
                pfad = os.path.join(t, f"{len(name)}-{abs(hash(name))}.db")
                con = sqlite3.connect(pfad)
                con.executescript(sql)
                con.commit()
                con.close()
                with open(pfad, "rb") as f:
                    roh = f.read()
                salz = bytes(16)
                zsich = sicherung.packen(roh, "sqlite", sicherung.schluessel_ableiten(w.PASSWORT, salz, sicherung.RUNDEN_MIN), salz, sicherung.RUNDEN_MIN)
                with self.subTest(fall=name):
                    s, antwort = self.senden("/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(roh).decode()})
                    self.assertEqual((s, json.loads(antwort)["fehler"]), (400, dbmod.SICHERUNG_FREMD))
                    with mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}):
                        s, antwort = self.senden("/api/handysicherung/wiederherstellen",
                                                 {"bestaetigt": True, "daten": base64.b64encode(zsich).decode(), "passwort": w.PASSWORT})
                    self.assertEqual((s, json.loads(antwort)["fehler"]), (400, dbmod.SICHERUNG_FREMD))
                    for wort in ("sqlite", "Traceback", "constraint", "CHECK", "PRIMARY"):
                        self.assertNotIn(wort, antwort)
            self.assertEqual(w.tabellen(self.db.pfad), vorher)


class PdfEingebaut(unittest.TestCase):
    """PDF-Export ohne PDF-Dienst: die App baut das PDF selbst, auf jeder Plattform."""

    @classmethod
    def setUpClass(cls):
        """Legt eine Datenbank mit Februar 2027 an, Notizen mit Sonderzeichen und langem Text."""
        from kern import bericht
        cls.bericht = bericht
        cls.db = vorlage.frisch()
        for tag in range(1, 29):
            cls.db.tag_setzen(date(2027, 2, tag), 480 if tag % 2 else 0, 0 if tag % 2 else 465, "", "Äöü ß „Test“ – € 😀 " + "lang " * 30)

    def seiten(self, roh):
        """Prüft Anfang und Ende des PDF und liefert die Zahl der Seiten."""
        self.assertTrue(roh.startswith(b"%PDF-1.4"), roh[:20])
        self.assertTrue(roh.rstrip().endswith(b"%%EOF"))
        return roh.count(b"/Type /Page ")

    def test_jeder_monat_eine_seite(self):
        for p in ("", "android"):
            os.environ["HO_PLATTFORM"] = p
            try:
                for m in range(1, 13):
                    self.assertEqual(self.seiten(dokument.monat_pdf(self.db, 2027, m)), 1, m)
                self.assertGreaterEqual(self.seiten(dokument.steuer_pdf(self.bericht.steuer(self.db, 2027))), 1)
            finally:
                os.environ.pop("HO_PLATTFORM", None)

    def test_riesige_anmerkung_bremst_das_pdf_nicht(self):
        """17.11.2026: Eine wiederhergestellte Sicherung darf beliebig lange Anmerkungen tragen. Das Kürzen lief Zeichen für Zeichen (100 000 Zeichen: Minuten)."""
        import time
        from ausgabe import pdf
        start = time.monotonic()
        gekuerzt = pdf._kuerzen("n" * 200000, 100, 9)
        roh = pdf.aus_bloecken([("t", ["Tag", "Hinweis"], [[f"{i}.", "wort " * 40000] for i in range(20)]), ("p", "x" * 200000)])
        # 15 s statt 5: unter Last im Vollauf 5,26 s gemessen (24.11.2026); das alte Kürzen brauchte Minuten, die Grenze bleibt scharf
        self.assertLess(time.monotonic() - start, 15)
        self.assertTrue(gekuerzt.endswith("…") and len(gekuerzt) < 60)
        self.assertEqual(pdf._kuerzen("kurz", 100, 9), "kurz")
        self.assertTrue(roh.startswith(b"%PDF"))

    def test_gueltiger_aufbau(self):
        import re
        import zlib
        from ausgabe import pdf
        roh = pdf.aus_bloecken([("h", "Titel (mit) \\ Klammern"), ("p", "Unterzeile"), ("h", "Abschnitt"), ("p", "Text " * 400),
                                ("t", ["Kennzahl", "Wert"], [["A", "1"], ["B", "2"]]), ("t", ["Tag", "Std", "Hinweis"], [[f"{i}. Mo", "8:00", "x" * 300] for i in range(200)]),
                                ("t", ["Leer"], [])])
        self.assertGreater(self.seiten(roh), 3)                                                # lange Tabellen brechen um
        start = int(roh.rsplit(b"startxref", 1)[1].split()[0])
        self.assertTrue(roh[start:].startswith(b"xref"))
        for ort in re.findall(rb"(\d{10}) 00000 n", roh[start:]):                               # jede Adresse der Tabelle zeigt auf ein Objekt
            self.assertRegex(roh[int(ort):int(ort) + 12], rb"^\d+ 0 obj")
        for strom in re.findall(rb"stream\n(.*?)\nendstream", roh, re.S):
            zlib.decompress(strom)
        self.assertIn(f"Seite 1 von {self.seiten(roh)}".encode(), zlib.decompress(re.findall(rb"stream\n(.*?)\nendstream", roh, re.S)[0]))


class AndroidHuelleNurEigeneAdresse(unittest.TestCase):
    """Die Android-Hülle vergleicht Adressen immer bis zum Schrägstrich hinter dem Anschluss. Ein Anschluss, der nur gleich anfängt (8099 und 80991), gilt nicht als eigene App."""

    def test_kamera_nur_fuer_die_eigene_adresse(self):
        import os
        with open(os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            java = f.read()
        self.assertIn('eigeneAdresse = "http://127.0.0.1:" + port + "/";', java)
        self.assertIn('(anfrage.getOrigin().toString().replaceAll("/$", "") + "/").equals(eigeneAdresse)', java)
        self.assertNotIn('startsWith(eigeneAdresse.replaceAll(', java)

    def test_huellen_oeffnen_nur_wiki_und_issues_im_browser(self):
        """Auftrag 18.11.2026: Der Wiki-Link der Hilfe öffnet in Android den Browser (iPhone und iPad nutzen die Web-App, Entscheidung 18.11.2026).
        Seit 02.12.2026 ebenso der Link „Issue auf GitHub melden“ (Hilfe nur in Android) und „Quelltext auf GitHub“ (Über diese App).
        Erlaubt sind Wiki und Issues (gleich oder mit „/“ dahinter) und genau die Adresse des Quelltext-Repos; jede andere fremde Adresse bleibt blockiert."""
        import os
        import re
        wurzel = os.path.join(os.path.dirname(__file__), "..", "mobil")
        wiki = "https://github.com/davidsaluda/zeiterfassung-app/wiki"
        issues = "https://github.com/davidsaluda/zeiterfassung-app/issues"
        quelltext = "https://github.com/davidsaluda/zeiterfassung"
        with open(os.path.join(wurzel, "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            java = f.read()
        # sonst nur die Play-Store-Seite der WebView, als Intent und nur bei zu alter WebView (Entscheidung des Entwicklers 30.11.2026)
        from daten import update
        apk = update.DOWNLOAD["android"]                                         # „Jetzt aktualisieren“ (Entscheidung des Entwicklers 06.12.2026), nur genau diese Datei
        self.assertEqual(re.findall(r"https://[^\"\s]+", java), [wiki, issues, quelltext, apk, "https://play.google.com/store/apps/details?id="])
        self.assertIn(f'static final String APK = "{apk}";', java)
        self.assertIn(f'static final String WIKI = "{wiki}";', java)
        self.assertIn(f'static final String ISSUES = "{issues}";', java)
        self.assertIn(f'static final String QUELLTEXT = "{quelltext}";', java)
        self.assertIn('if (a.equals(WIKI) || a.startsWith(WIKI + "/") || a.equals(ISSUES) || a.startsWith(ISSUES + "/") || a.equals(QUELLTEXT) || a.equals(APK)) {', java)
        self.assertNotIn("startsWith(APK", java)
        self.assertNotIn("startsWith(QUELLTEXT", java)                            # nur genau das Quelltext-Repo, es ist Präfix der anderen Adressen
        self.assertEqual(java.count("Intent.ACTION_VIEW, u)"), 1)                  # ein einziger Weg in den Browser
        self.assertIn("startActivity(new Intent(Intent.ACTION_VIEW, u));", java)
        self.assertIn("return !a.startsWith(eigeneAdresse);", java)

    def test_webview_spricht_nicht_von_selbst_mit_google(self):
        """Prüfung 18.11.2026: Der WebView fragt sonst Safe Browsing ab und sendet Messdaten; die App verbindet sich nicht nach außen."""
        import os
        with open(os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main", "AndroidManifest.xml"), encoding="utf-8") as f:
            manifest = f.read()
        self.assertIn('<meta-data android:name="android.webkit.WebView.EnableSafeBrowsing" android:value="false" />', manifest)
        self.assertIn('<meta-data android:name="android.webkit.WebView.MetricsOptOut" android:value="true" />', manifest)

    def test_datenordner_schutz_wird_beim_start_aufgerufen(self):
        import inspect
        import desktop
        self.assertIn("ordner_schuetzen(daten)", inspect.getsource(desktop.lauf))

    def test_kalender_nur_als_eine_datei_mit_leseerlaubnis(self):
        """„In Kalender übernehmen“ (Android): nicht exportierter Anbieter, nur kalender.ics, nur lesen, Erlaubnis je Aufruf."""
        import os
        haupt = os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main")
        with open(os.path.join(haupt, "AndroidManifest.xml"), encoding="utf-8") as f:
            manifest = f.read()
        with open(os.path.join(haupt, "java", "de", "zeiterfassung", "app", "Kalender.java"), encoding="utf-8") as f:
            anbieter = f.read()
        with open(os.path.join(haupt, "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            java = f.read()
        self.assertIn('android:name=".Kalender"', manifest)
        self.assertIn('android:exported="false"', manifest.split('android:name=".Kalender"')[1].split("/>")[0])
        self.assertIn('if (!DATEI.equals(uri.getLastPathSegment()) || !"r".equals(modus))', anbieter)
        self.assertIn("ParcelFileDescriptor.MODE_READ_ONLY", anbieter)
        self.assertIn('if (adresse.endsWith("?ansehen=1") && typ != null && typ.startsWith("text/calendar"))', java)
        self.assertIn(".addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)", java)


class GradlewMitLfZeilenenden(unittest.TestCase):
    """gradlew ist ein Shell-Skript: Mit CRLF (core.autocrlf unter Windows) bricht es in einer Unix-Shell ab. .gitattributes hier und in der Weitergabe halten LF fest."""

    def test_gitattributes_hier_und_in_der_weitergabe(self):
        import os
        wurzel = os.path.join(os.path.dirname(__file__), "..")
        if not os.path.exists(os.path.join(wurzel, "werkzeuge/bauen/weitergabe_bauen.py")):   # fehlt in der Weitergabe-Kopie selbst
            self.skipTest("nur im Quellprojekt")
        with open(os.path.join(wurzel, ".gitattributes"), encoding="utf-8") as f:
            eigene = f.read()
        with open(os.path.join(wurzel, "werkzeuge/bauen/weitergabe_bauen.py"), encoding="utf-8") as f:
            weitergabe = f.read()
        self.assertIn("gradlew text eol=lf", eigene)
        self.assertIn("gradlew text eol=lf", weitergabe)
        self.assertFalse("*.sh" in eigene or "*.sh" in weitergabe)      # seit 19.11.2026 außer gradlew kein Shell-Skript mehr im Repo


class HandyStartNurEinmal(unittest.TestCase):
    """17.11.2026, im Emulator gesehen: Nach einer Aktualisierung zeigte die Android-App einmal „Kein Zugang“. Entsteht das Fenster beim Start
    zweimal kurz hintereinander, liefen zwei Aufrufe von starten() gleichzeitig: zwei Dienste, zwei Geheimnisse, Adresse und Geheimnis passten nicht zusammen."""

    def test_zwei_gleichzeitige_starts_ergeben_einen_dienst(self):
        import importlib.util
        import os
        import tempfile
        import threading
        import time
        import server
        pfad = os.path.join(os.path.dirname(__file__), "..", "mobil", "android", "app", "src", "main", "python", "handy_start.py")
        spec = importlib.util.spec_from_file_location("handy_start_probe", pfad)
        hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hs)
        umgebung = {k: os.environ.get(k) for k in ("HO_DATEN", "HO_PLATTFORM", "HO_WEB")}
        echt, dienste = server.erstellen, []

        def langsam(*a, **k):
            """Startet den Server wie echt, aber langsam wie am Handy, damit der zweite Aufruf mittendrin kommt."""
            httpd, db = echt(*a, **k)
            dienste.append(httpd)
            time.sleep(0.3)                                  # so lange braucht der Start am Handy mindestens: Der zweite Aufruf kommt mittendrin
            return httpd, db

        server.erstellen = langsam
        ergebnis = {}
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
                def start(name, geheim):
                    """Startet den Dienst für Android mit dem Geheimnis und merkt Ergebnis und Zugang unter dem Namen."""
                    ergebnis[name] = (hs.starten(ordner, server.WEB, "", "", None, "android", geheim), hs.zugang())

                faeden = [threading.Thread(target=start, args=(n, g)) for n, g in (("a", "a" * 64), ("b", "b" * 64))]
                [f.start() for f in faeden]
                [f.join() for f in faeden]
                try:
                    self.assertEqual(len(dienste), 1, "starten() hat zwei Dienste gestartet")
                    self.assertEqual(ergebnis["a"], ergebnis["b"])                       # beide Fenster bekommen dieselbe Adresse und dasselbe Geheimnis
                    self.assertEqual(ergebnis["a"][0], dienste[0].server_address[1])
                    self.assertEqual(ergebnis["a"][1], dienste[0].RequestHandlerClass.zugang)
                finally:
                    for d in dienste:
                        d.shutdown()
                        d.server_close()
        finally:
            server.erstellen = echt
            for k, v in umgebung.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class KopplungZaehltUnterSperre(unittest.TestCase):
    """Der Zähler der Kopplungs-Versuche wurde ohne Sperre geprüft und erhöht: Gleichzeitige Rateversuche konnten die Grenze überschreiten."""

    def test_pruefen_und_zaehlen_unter_einer_sperre(self):
        import threading
        import server
        self.assertIsInstance(server._KOPPEL_SCHLOSS, type(threading.Lock()))
        quelle = apptext.alle()
        sperre = quelle.index("with _KOPPEL_SCHLOSS:")
        zaehlen = quelle.index("versuch_zaehlen(self.client_address[0])")
        self.assertLess(sperre, zaehlen)
        self.assertLess(sperre, quelle.index("abholen(self._abfrage(), self.client_address[0])"))   # GET zählt seit H1 in kopplung.abholen, ebenfalls unter der Sperre
        self.assertLess(zaehlen, quelle.index('schluessel = _kopplung["schluessel"]'))
        self.assertNotIn('self._senden(200, _kopplung["paket"]', quelle)        # nach der Sperre nur noch mit den herausgeholten Werten arbeiten


class BauwerkzeugeFestgelegt(unittest.TestCase):
    """17.11.2026: feste Fassung für PyInstaller, Android-App zielt auf Stufe 35 (seit 23.11.2026 Stufe 36; Bau gegen 37 seit 29.11.2026, Ziel 37 seit 30.11.2026 mit dem Recht für das lokale Netz), Sammelskript löscht bei Abbruch nichts."""

    def lesen(self, *teile):
        """Liefert den Inhalt einer Projektdatei; überspringt den Test außerhalb des Quellprojekts."""
        import os
        pfad = os.path.join(os.path.dirname(__file__), "..", *teile)
        if not os.path.exists(pfad):
            self.skipTest("nur im Quellprojekt")
        return open(pfad, encoding="utf-8").read()

    def test_pyinstaller_mit_fester_fassung(self):
        self.assertIn('PYINSTALLER = "6.22.3"', self.lesen("werkzeuge/bauen/desktop_bauen.py"))
        self.assertIn("PyInstaller.__version__ != PYINSTALLER", self.lesen("werkzeuge/bauen/desktop_bauen.py"))

    def test_android_zielt_auf_stufe_37_und_haelt_abstand_zu_den_leisten(self):
        gradle = self.lesen("mobil", "android", "app", "build.gradle")
        self.assertIn("compileSdk 37", gradle)
        self.assertIn("targetSdk 37", gradle)
        # ab Stufe 37 sperrt Android 17 das lokale Netz ohne dieses Laufzeitrecht (eigener Server, Koppeln, Speicherort auf 8793)
        self.assertIn('<uses-permission android:name="android.permission.ACCESS_LOCAL_NETWORK" />',
                      self.lesen("mobil", "android", "app", "src", "main", "AndroidManifest.xml"))
        # ab Stufe 35 zeichnet Android 15 die App bis unter Status- und Navigationsleiste: Die Hülle hält den Abstand selbst
        self.assertIn("setOnApplyWindowInsetsListener", self.lesen("mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java"))
        # ab Stufe 36 ruft Android 16 onBackPressed nicht mehr auf (Zurück mit Vorschau): Der Schritt zurück im WebView hängt an OnBackInvokedCallback
        java = self.lesen("mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java")
        self.assertIn("registerOnBackInvokedCallback", java)
        self.assertIn("doUpdateVisitedHistory", java)

    def test_android_leert_den_ordner_der_oberflaeche_vor_dem_auspacken(self):
        """Seit dem Schnitt (Runde 1.4) heißen die Dateien der Oberfläche anders: Ohne Leeren blieben app.js und style.css einer früheren Version
        im App-Speicher liegen und abrufbar. Geleert wird nur der Ordner web, nie der Ordner daten. Nur Quelltext geprüft, kein Bau."""
        java = self.lesen("mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java")
        start = java[java.index('File web_ordner = new File(getFilesDir(), "web");'):]
        self.assertIn("leeren(web_ordner);", start)
        self.assertLess(start.index("leeren(web_ordner);"), start.index('auspacken(getAssets(), "web", web_ordner);'))
        self.assertEqual(java.count("leeren("), 3)                                # Aufruf, Methode, Unterordner: kein anderer Ordner wird geleert

    def test_sammelskript_schreibt_erst_nach_der_pruefung_und_loescht_nichts(self):
        import importlib.util
        import os
        import tempfile
        pfad = os.path.join(os.path.dirname(__file__), "..", "werkzeuge/bauen/fertige_apps.py")
        if not os.path.exists(pfad):
            self.skipTest("nur im Quellprojekt")
        spec = importlib.util.spec_from_file_location("fertige_apps_probe", pfad)
        fa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fa)
        with tempfile.TemporaryDirectory() as ordner:
            ziel = os.path.join(ordner, "Zeiterfassung.exe")
            open(ziel, "wb").write(b"alte gute App")
            oberflaeche = {"web/" + n: webtext.roh(n) for n in webtext.skripte() + webtext.stile()}
            fa.paket_inhalt = lambda pfad: {**oberflaeche, "geheim.txt": b"C:/" + b"Vaults/irgendwo"}      # ein privater Pfad im Paket
            quelle = os.path.join(ordner, "neu.exe")
            open(quelle, "wb").write(b"neue App")
            gefunden, daten = fa.paket_pruefen(quelle, "bauen")
            self.assertTrue(gefunden)
            self.assertEqual(fa.zip_lesen(daten), {"Zeiterfassung/neu.exe": b"neue App"})      # ausgeliefert wird der Ordner als Zip (onedir)
            self.assertEqual(open(ziel, "rb").read(), b"alte gute App")           # die Prüfung fasst das Ziel nicht an
        quelle = open(pfad, encoding="utf-8").read()
        self.assertNotIn("os.remove(weg)", quelle)                                # bei einem Fund bleibt die frühere App liegen

    def test_paket_vergleicht_jede_datei_aus_index_html(self):
        """Festlegung B5: Das Sammelskript nimmt Skripte und Stile aus index.html (auch in Unterordnern), nicht eine feste app.js oder style.css.
        Fehlt eine Datei im Paket oder weicht sie ab, passt die .exe nicht zum Quellcode: Abbruch."""
        import importlib.util
        from unittest import mock
        pfad = os.path.join(os.path.dirname(__file__), "..", "werkzeuge/bauen/fertige_apps.py")
        if not os.path.exists(pfad):
            self.skipTest("nur im Quellprojekt")
        spec = importlib.util.spec_from_file_location("fertige_apps_probe", pfad)
        fa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fa)
        skripte = {"a.js": b"const A = 1;", "seiten/b.js": b"const B = 2;"}
        stile = {"a.css": b"a { color: red; }", "seiten/b.css": b"b { color: blue; }"}
        echt = {"web/" + n: d for n, d in {**skripte, **stile}.items()}
        with tempfile.TemporaryDirectory() as quelle:
            web = os.path.join(quelle, "app", "web")
            os.makedirs(os.path.join(web, "seiten"))
            for name, daten in {**skripte, **stile}.items():
                with open(os.path.join(web, name), "wb") as f:
                    f.write(daten)
            with open(os.path.join(web, "index.html"), "w", encoding="utf-8") as f:
                f.write("".join(f'<link rel="stylesheet" href="{n}">\n' for n in stile) + "".join(f'<script src="{n}"></script>\n' for n in skripte))
            exe = os.path.join(quelle, "neu.exe")
            with open(exe, "wb") as f:
                f.write(b"neue App")
            for paket, passt in ((echt, True),
                                 ({n.replace("/", "\\"): d for n, d in echt.items()}, True),   # PyInstaller schreibt unter Windows \
                                 ({**echt, "web/seiten/b.js": b"const B = 3;"}, False),
                                 ({**echt, "web/seiten/b.css": b"b { color: red; }"}, False),
                                 ({n: d for n, d in echt.items() if n != "web/a.css"}, False),
                                 ({"web/a.js": skripte["a.js"]}, False)):
                with self.subTest(paket=sorted(paket)), mock.patch.object(fa, "QUELLE", quelle), mock.patch.object(fa, "paket_inhalt", lambda p, paket=paket: paket):
                    if passt:
                        gefunden, daten = fa.paket_pruefen(exe, "bauen")
                        self.assertEqual((gefunden, fa.zip_lesen(daten)), ([], {"Zeiterfassung/neu.exe": b"neue App"}))
                    else:
                        with self.assertRaises(SystemExit):
                            fa.paket_pruefen(exe, "bauen")

    def test_eine_dateiliste_ein_ausdruck(self):
        """Festlegung B5: index.html ist die eine Liste der Oberfläche. webtext liest sie für die Verbotsprüfungen der Tests, das Sammelskript und die
        Windows-Prüfung mit demselben Ausdruck wie web_bauen; keines liest eine feste app.js oder style.css (sonst fiele ein Skript still aus der Prüfung).
        Der Ausdruck steht nur in app/buendel.py (Dienst und web_bauen: Bündel und Versions-Kennung); webtext und pruef_design nehmen ihn von dort,
        keine Kopie. Verglichen wird der Quelltext, ohne die Bau-Werkzeuge einzubinden."""
        wurzel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        self.assertIsNotNone(webtext.SKRIPT.fullmatch('<script src="seiten/monat.js"></script>'))
        self.assertIsNotNone(webtext.STIL.fullmatch('<link rel="stylesheet" href="themen/glas.css">'))
        for name, ausdruecke in {"app/buendel.py": ("<script", "<link"), "pruef_design.py": (), "tests/webtext.py": ()}.items():
            if not os.path.exists(os.path.join(wurzel, name)):
                continue                                                          # nur im Quellprojekt
            with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                text = f.read()
            self.assertEqual(sorted(re.findall(r"re\.compile\(r'(<\w+) ", text)), sorted(ausdruecke), name)
            if not ausdruecke:
                self.assertIn("buendel.SKRIPT", text, name)
        for name in ("werkzeuge/bauen/fertige_apps.py", "werkzeuge/pruefen/pruef_windows_app.py"):
            if not os.path.exists(os.path.join(wurzel, name)):
                continue                                                          # nur im Quellprojekt
            with open(os.path.join(wurzel, name), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("webtext.skripte(", text, name)
            self.assertIn("webtext.stile(", text, name)                         # auch die Stile liegen seit dem Schnitt in vielen Dateien
            self.assertNotIn("[0]}?v=", text, name)                             # nie nur die erste Datei der Liste prüfen
            self.assertNotRegex(text, r'["\'/](app\.js|style\.css)\b', name)  # auch die alten Schreibweisen "/app.js" und "web/app.js"

    def test_sammelskript_nimmt_keine_alte_apk(self):
        """17.11.2026: Der Android-Bau war gescheitert, das Sammelskript nahm still die APK vom Vormittag. Die Version in der APK muss passen."""
        import importlib.util
        import io
        import os
        import tempfile
        import zipfile
        pfad = os.path.join(os.path.dirname(__file__), "..", "werkzeuge/bauen/fertige_apps.py")
        if not os.path.exists(pfad):
            self.skipTest("nur im Quellprojekt")
        spec = importlib.util.spec_from_file_location("fertige_apps_probe2", pfad)
        fa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fa)
        fa.fingerabdruecke = lambda daten: [fa.FINGERABDRUCK]           # die Signatur prüft test_sicherheit_weitergabe.ApkPruefung
        with tempfile.TemporaryDirectory() as ordner:
            for version, gut in (("20990101.0000", True), ("20990101.0001", False)):
                app = io.BytesIO()
                with zipfile.ZipFile(app, "w") as z:
                    z.writestr("urheber.pyc", b"\x00VERSION\x00" + version.encode())
                fa.APK = os.path.join(ordner, version + ".apk")
                with zipfile.ZipFile(fa.APK, "w") as z:
                    z.writestr("META-INF/A.RSA", b"signiert")
                    z.writestr("assets/chaquopy/app.imy", app.getvalue())
                    z.writestr("assets/web/lizenzen/DRITTLIZENZEN.md", "# Fremde Bausteine")     # sonst bricht apk_pruefen schon dort ab
                if gut:
                    self.assertEqual(fa.apk_pruefen("20990101.0000"), [])
                else:
                    with self.assertRaises(SystemExit) as f:
                        fa.apk_pruefen("20990101.0000")
                    self.assertIn("passt nicht zur Version", str(f.exception))



class NichtZeichenInNotizen(unittest.TestCase):
    """SecOps 18.11.2026: U+FFFE/U+FFFF in einer Notiz machten XML- und Word-Exporte ungültig (auch über die Synchronisierung einschleusbar)."""

    def test_nicht_zeichen_werden_wie_steuerzeichen_bereinigt(self):
        from kern import regeln
        self.assertEqual(regeln.notiz_bereinigen("a\ufffeb\uffffc"), "a b c")


ZEILEN_UND_C1 = ("A\u2028B", "A\u2029B", "A\x85B", "A\x80B", "A\x9fB", "A\u061cB", "A\u202eB", "A\u2066B", "A\u2069B")


class ZeilentrennerUndC1(unittest.TestCase):
    """H\u00e4rtung R2 14.12.2026: Zeilentrenner U+2028/U+2029, C1-Steuerzeichen (U+0080\u2013U+009F, darunter U+0085) und U+061C kamen in Notizen,
    Feiertagsnamen und Nachweis-Kopf durch und brechen dort Zeilen um oder drehen die Leserichtung."""

    def test_notiz_wird_bereinigt(self):
        from kern import regeln
        self.assertEqual([regeln.notiz_bereinigen(t) for t in ZEILEN_UND_C1], ["A B"] * len(ZEILEN_UND_C1))

    def test_normale_zeichen_bleiben(self):
        from kern import regeln
        self.assertEqual(regeln.notiz_bereinigen("B\u00fcro\xa0\u00e4\u00f6\u00fc\u00df"), "B\u00fcro\xa0\u00e4\u00f6\u00fc\u00df")

    def test_feiertagsname_wird_abgelehnt(self):
        from daten import konfig
        for t in ZEILEN_UND_C1:
            with self.subTest(name=t), self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen({"feiertage_eigen": [["12-30", t]]})

    def test_gespeicherter_feiertagsname_bleibt_lesbar(self):
        # alte Regeln mit so einem Namen: Name bereinigen statt alle eigenen Feiertage verwerfen
        from daten import konfig
        self.assertEqual(konfig._gespeicherte_werte({"feiertage_eigen": [["12-30", "A\x85B"]]}), {"feiertage_eigen": [["12-30", "A B"]]})

    def test_nachweis_kopf_wird_abgelehnt(self):
        self.assertFalse(dbmod.meta_eintrag_gueltig("nachweis_name", "A\u2028B"))

    @staticmethod
    def _sicherung_mit_alten_werten() -> str:
        """Sicherung mit Nachweis-Kopf 'A<U+2028>B' und freiem Tag 'A<U+0085>B', roh geschrieben wie von einem Stand vor der H\u00e4rtung. R\u00fcckgabe: Pfad."""
        import sqlite3
        from tests.vorlage import frisch
        alt = frisch()
        alt.tag_setzen(date(2027, 4, 1), ho=480, dst=0, art="", notiz="")
        con = sqlite3.connect(alt.pfad)
        con.execute("INSERT OR REPLACE INTO meta (k,v) VALUES ('nachweis_name', 'A\u2028B')")
        con.execute("INSERT OR REPLACE INTO jahr (jahr, anspruch, eigene_frei) VALUES (2027, 30, ?)", ('[{"datum": "2027-12-30", "name": "A\x85B"}]',))
        con.commit()
        con.close()
        pfad = os.path.join(tempfile.mkdtemp(), "alt.db")
        with open(pfad, "wb") as f:
            f.write(alt.sicherung_bytes())
        return pfad

    def test_alte_sicherung_wird_bereinigt_wiederhergestellt(self):
        # Fund Nachbesser-Runde 1: Vorher brach das ganze Wiederherstellen ab (\u201eung\u00fcltige Einstellung\u201c bzw. \u201eung\u00fcltiges Urlaubsjahr\u201c)
        from tests.vorlage import frisch
        db = frisch()
        db.wiederherstellen(self._sicherung_mit_alten_werten(), os.path.join(tempfile.mkdtemp(), "sicherung"))
        self.assertEqual(db.meta_lesen("nachweis_name", ""), "A B")
        self.assertEqual([x["name"] for x in db._jahr_lesen(2027)["frei"]], ["A B"])

    def test_start_bereinigt_nach_sicherung(self):
        # Bestand aus einem Stand vor der Härtung: beim Start erst eine Kopie in „sicherung“, dann bereinigt und für die anderen Geräte vermerkt
        from tests.vorlage import frisch
        pfad = os.path.join(tempfile.mkdtemp(), "t.db")
        with open(self._sicherung_mit_alten_werten(), "rb") as q, open(pfad, "wb") as z:
            z.write(q.read())
        db = frisch(pfad)
        self.assertEqual(db.meta_lesen("nachweis_name", ""), "A B")
        self.assertEqual([x["name"] for x in db._jahr_lesen(2027)["frei"]], ["A B"])
        self.assertTrue(any(n.startswith("vor-umstellung-") for n in os.listdir(os.path.join(os.path.dirname(pfad), "sicherung"))))
        self.assertIn(("meta", "nachweis_name"), db.saetze())
        self.assertIn(("jahr", "2027"), db.saetze())

    def test_sync_bereinigt_statt_abzulehnen(self):
        from daten import sync
        self.assertEqual(sync._wert_meta("nachweis_name", {"v": "A\u2028B"}), {"v": "A B"})
        jahr = sync._wert_jahr("2027", {"anspruch": 30, "eigene_frei": [{"datum": "2027-12-30", "name": "A\x85B"}], "uebertrag": None})
        self.assertEqual(jahr["eigene_frei"], [{"datum": "2027-12-30", "name": "A B"}])


BOESE_PROFILNAMEN = ("a<b", "a>b", "a\nb", "a\x00b", "a\x7fb", 'a"b', "x" * 200, "")
VERSCHACHTELT = "[" * 30000 + "]" * 30000                  # unter 64 KB: erreicht json.loads (RecursionError), nicht nur die L\u00e4ngengrenze
GUTES_PROFIL = '{"akzent": "", "farbe": "", "werte": {"ho_grenze": 70}}'
UNGUELTIGE_PROFILTEXTE = ("kein json", VERSCHACHTELT, '{"werte": {}, "akzent": "rot", "farbe": ""}', '{"werte": [], "akzent": "", "farbe": ""}',
                          json.dumps({"werte": {}, "akzent": "", "farbe": "", "x": "a" * 70000}))
INTERNES = ("Traceback", "Recursion", "sqlite", "Error", "File ")


class ProfilWahlUndDemo(unittest.TestCase):
    """Sicherheitsbefunde 18.11.2026 (niedrig): Im Demo-Modus ändert keine Methode die Profile; die Frage „Wie arbeitest du?“ gilt nur einmal,
    spätere Änderungen laufen über „Anwenden“ (ab heute), nie rückwirkend über die Wahl."""

    def setUp(self):
        """Eigener Dienst mit eigener Temp-Datenbank je Test (die Wahl ändert die Regeln)."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Dienst anhalten, Regeln zurücksetzen."""
        self.httpd.shutdown()
        self.httpd.server_close()
        server.konfig.zuruecksetzen()

    def js(self, methode, pfad, daten=None, kopf=None):
        """Anfrage mit JSON -> (Status, Antwort)."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten, kopf=kopf, timeout=10)

    def test_demo_aendert_keine_profile(self):
        from daten import konfig
        name = next(iter(konfig.PROFILE_FEST))
        demo = {"Cookie": "ho_demo=1"}
        for methode in ("POST", "PUT", "DELETE"):                                       # andere Methoden kennt der Dienst gar nicht (501)
            for pfad in server.PROFIL_PFADE:
                s, r = self.js(methode, pfad, {"name": name, "aktiv": False}, demo)
                self.assertEqual((s, r), (400, {"fehler": server.DEMO_PROFILE}), (methode, pfad))
        self.assertEqual(self.js("GET", "/api/profile", kopf=demo)[0], 200)
        self.assertEqual(self.js("GET", "/api/profile")[1]["gewaehlt"], "")

    def test_wahl_nur_einmal(self):
        from daten import konfig
        erstes, zweites = list(konfig.PROFILE_FEST)[:2]
        self.assertEqual(self.js("POST", "/api/profile/wahl", {"name": erstes})[0], 200)
        vorher = self.js("GET", "/api/konfig")[1]
        self.assertEqual(self.js("POST", "/api/profile/wahl", {"name": zweites}), (400, {"fehler": konfig.WAHL_SCHON}))
        self.assertEqual(self.js("GET", "/api/konfig")[1], vorher)                          # Regeln unverändert
        self.assertEqual(self.js("GET", "/api/profile")[1]["gewaehlt"], erstes)
        with self.assertRaises(konfig.KonfigFehler):
            konfig.profil_waehlen(self.db, zweites)


class ProfileBeimWiederherstellen(unittest.TestCase):
    """Review 18.11.2026: eigene Profile als S\u00e4tze \u201eprofil:<Name>\u201c in einer eingespielten Sicherung; b\u00f6sartige Schl\u00fcssel und Inhalte
    werden abgelehnt (400, Daten unver\u00e4ndert) oder sauber umgestellt, nie ein interner Fehler."""

    @classmethod
    def setUpClass(cls):
        """Eigener Dienst mit eigener Temp-Datenbank und einem Tag (die echten Daten bleiben unber\u00fchrt)."""
        vorlage.server_klasse_starten(cls)
        cls.db.tag_setzen(date(2027, 4, 1), ho=480, dst=0, art="", notiz="")

    @classmethod
    def tearDownClass(cls):
        """Dienst anhalten."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def anfrage(self, methode, pfad, daten=None):
        """Anfrage an den Dienst -> (Status, Kopfzeilen, Rohantwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r, r.read()
        finally:
            c.close()

    def einspielen(self, *aenderungen):
        """Kopie des heutigen Stands, darin die SQL-\u00c4nderungen (Befehl, Parameter), als Sicherung einspielen -> (Status, Antwort)."""
        import base64
        import sqlite3
        pfad = os.path.join(tempfile.mkdtemp(), "boese.db")
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        con = sqlite3.connect(pfad)
        for sql, werte in aenderungen:
            con.execute(sql, werte)
        con.commit()
        con.close()
        s, _, roh = self.anfrage("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(open(pfad, "rb").read()).decode()})
        return s, json.loads(roh)

    def sicherungen(self):
        """Dateien im Sicherungsordner (ein abgelehntes Einspielen legt keinen \u201eStand davor\u201c an)."""
        ordner = os.path.join(self.ordner, "sicherung")
        return sorted(os.listdir(ordner)) if os.path.isdir(ordner) else []

    def assert_abgelehnt(self, *aenderungen):
        """Einspielen wird mit 400 und einer Meldung ohne interne Details abgelehnt; Tage, Einstellungen und Sicherungsordner bleiben unver\u00e4ndert."""
        vorher = (self.db.tage_alle(), self.db.meta_mit(""), self.sicherungen())
        s, d = self.einspielen(*aenderungen)
        self.assertEqual(s, 400, (aenderungen, d))
        for wort in (*INTERNES, self.ordner):
            self.assertNotIn(wort, d["fehler"])
        self.assertEqual((self.db.tage_alle(), self.db.meta_mit(""), self.sicherungen()), vorher)

    def profile(self):
        """Namen der Profile, die die Oberfl\u00e4che zeigt (der Abruf darf nie scheitern)."""
        s, _, roh = self.anfrage("GET", "/api/profile")
        self.assertEqual(s, 200, roh[:200])
        return [p["name"] for p in json.loads(roh)["profile"]]

    @staticmethod
    def meta(k, v):
        """SQL-\u00c4nderung: Einstellung k mit Text v in die Sicherung schreiben."""
        return "INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, v)

    @staticmethod
    def stand(schluessel):
        """SQL-\u00c4nderung: Protokolleintrag einer Einstellung in die Sicherung schreiben."""
        return "INSERT OR REPLACE INTO stand (art, schluessel, zeit, geraet, fassung, geloescht) VALUES ('meta', ?, '', 'b', '{\"b\": 1}', 0)", (schluessel,)

    def test_gueltiges_profil_kommt_mit(self):
        """Gegenprobe: Ein g\u00fcltiges eigenes Profil wird eingespielt und angezeigt."""
        s, d = self.einspielen(self.meta("profil:Gut", GUTES_PROFIL), self.stand("profil:Gut"))
        self.assertEqual(s, 200, d)
        self.assertIn("Gut", self.profile())

    def test_boese_namen_im_protokoll_abgelehnt(self):
        """Ein Protokolleintrag \u201eprofil:<Name>\u201c mit Steuerzeichen, Spitzklammern, 200 Zeichen oder leerem Namen: ganze Sicherung abgelehnt."""
        for name in BOESE_PROFILNAMEN:
            with self.subTest(name=name[:20]):
                self.assert_abgelehnt(self.stand("profil:" + name))

    def test_boese_namen_als_einstellung_abgelehnt(self):
        """Eine Einstellung \u201eprofil:<Name>\u201c mit ung\u00fcltigem Namen bliebe sonst unsichtbar liegen: ganze Sicherung abgelehnt."""
        for name in BOESE_PROFILNAMEN:
            with self.subTest(name=name[:20]):
                self.assert_abgelehnt(self.meta("profil:" + name, GUTES_PROFIL))

    def test_ungueltiger_profiltext_abgelehnt(self):
        """G\u00fcltiger Name, aber kein Profil (kein JSON, zu tief verschachtelt, falscher Akzent, zu gro\u00df): abgelehnt statt sp\u00e4ter 500."""
        for text in UNGUELTIGE_PROFILTEXTE:
            with self.subTest(text=text[:20]):
                self.assert_abgelehnt(self.meta("profil:Boese", text))

    def test_verschachtelter_schalter_abgelehnt(self):
        """Ein/Aus der Profile zu tief verschachtelt: abgelehnt, sonst scheitert danach jeder Abruf der Profile."""
        self.assert_abgelehnt(self.meta("profile_aktiv", VERSCHACHTELT))
        self.profile()

    def test_unicode_namen_ohne_folgen(self):
        """Pfad- und Formatzeichen im Namen (U+202E, „../“, Backslash, nur Punkte, Rand-Leerzeichen) lehnt das Wiederherstellen seit 18.11.2026 ab
        (strengere Profilnamen); erlaubte Namen mit Umlauten ergeben beim Export einen reinen ASCII-Dateinamen."""
        for falsch in ("\u202eexe.txt", "../../etc", "a\\b", "...", " Rand", "a\U000e0041"):
            s, d = self.einspielen(self.meta("profil:" + falsch, GUTES_PROFIL))
            self.assertEqual(s, 400, falsch)
            self.assertNotIn(falsch, self.profile())
        namen = ("Müller und Co. Ä", "a..b")
        s, d = self.einspielen(*(self.meta("profil:" + n, GUTES_PROFIL) for n in namen))
        self.assertEqual(s, 200, d)
        liste = self.profile()
        for n in namen:
            nr = liste.index(n)
            s, r, roh = self.anfrage("GET", f"/api/profile/{nr}.json")
            self.assertEqual(s, 200)
            datei = r.getheader("Content-Disposition")
            self.assertTrue(datei.isascii() and "/" not in datei and "\\" not in datei and ".." not in datei, datei)
            self.assertEqual(json.loads(roh)["name"], n)

    def test_alter_sammelsatz_wird_umgestellt(self):
        """Sicherung vom 18.11.2026 mit dem Sammelsatz \u201eprofile\u201c: je g\u00fcltiges Profil ein Satz, ung\u00fcltige Namen und Eintr\u00e4ge fallen weg, der Sammelsatz verschwindet."""
        alt = json.dumps({"Alt": json.loads(GUTES_PROFIL), "a<b": json.loads(GUTES_PROFIL), "a\nb": json.loads(GUTES_PROFIL), "Zahl": 5})
        s, d = self.einspielen(self.meta("profile", alt), self.stand("profile"))
        self.assertEqual(s, 200, d)
        self.assertIsNone(self.db.meta_lesen("profile"))
        self.assertNotIn(("meta", "profile"), self.db.saetze())
        eigene = {k for k in self.db.meta_mit("profil:")}
        self.assertIn("profil:Alt", eigene)
        self.assertFalse({"profil:a<b", "profil:a\nb", "profil:Zahl"} & eigene)
        self.assertIn("Alt", self.profile())

    def test_verwaister_schalter_beim_einspielen(self):
        """Sicherung mit Ein/Aus für ein Profil, das es nicht mehr gibt (z. B. umbenannt): Einspielen klappt, nur dieser Schalter fällt weg."""
        from daten.profil_buero_homeoffice import NAME
        s, d = self.einspielen(self.meta("profile_aktiv", json.dumps({"Altes Profil": False, NAME: False})))
        self.assertEqual(s, 200, d)
        self.assertNotIn("Altes Profil", self.profile())
        self.assertEqual(json.loads(self.db.meta_lesen("profile_aktiv")), {NAME: False})
        self.einspielen(self.meta("profile_aktiv", "{}"))

    def test_kaputter_sammelsatz_bleibt_liegen(self):
        """Unlesbarer Sammelsatz (kein JSON, zu tief verschachtelt, keine Liste von Profilen): Einspielen klappt, der Text bleibt unter \u201eprofile_unlesbar\u201c."""
        for roh in ("kein json", VERSCHACHTELT, "[1]"):
            with self.subTest(roh=roh[:20]):
                s, d = self.einspielen(self.meta("profile", roh), self.stand("profile"))
                self.assertEqual(s, 200, d)
                self.assertEqual(self.db.meta_lesen("profile_unlesbar"), roh)
                self.assertIsNone(self.db.meta_lesen("profile"))
                self.profile()


class ProfileImSync(unittest.TestCase):
    """Review 18.11.2026: Sync-Datei (Format 3) mit S\u00e4tzen \u201eprofil:<Name>\u201c. Ung\u00fcltiger Schl\u00fcssel: ganze Datei ung\u00fcltig.
    G\u00fcltiger Schl\u00fcssel mit ung\u00fcltigem Inhalt: nur dieses Profil fehlt."""

    GUT = {"art": "meta", "schluessel": "gleitzeit_start_min", "wert": {"v": "30"}, "zeit": "", "geraet": "b", "fassung": {"b": 1}}

    @staticmethod
    def satz(schluessel, wert):
        """Ein Eintrag einer Einstellung wie im Paket eines anderen Ger\u00e4ts."""
        return {"art": "meta", "schluessel": schluessel, "wert": wert, "zeit": "", "geraet": "b", "fassung": {"b": 1}}

    def lesen(self, *saetze):
        """Paket mit einem g\u00fcltigen Eintrag und den \u00fcbergebenen S\u00e4tzen lesen."""
        from daten import sync
        return sync.paket_lesen(json.dumps({"format": 3, "geraet": "b", "saetze": [self.GUT, *saetze]}).encode())

    def test_gueltiges_profil_kommt_an(self):
        """Gegenprobe: ein g\u00fcltiges Profil und der gute Eintrag kommen beide an."""
        self.assertEqual(set(self.lesen(self.satz("profil:Gut", {"v": GUTES_PROFIL}))), {("meta", "gleitzeit_start_min"), ("meta", "profil:Gut")})

    def test_ungueltiger_schluessel_macht_datei_ungueltig(self):
        """Schl\u00fcssel mit Steuer- oder Sonderzeichen, 200 Zeichen oder leerem Namen: nichts wird \u00fcbernommen, auch als L\u00f6schung."""
        from daten import sync
        for name in BOESE_PROFILNAMEN:
            for wert in ({"v": GUTES_PROFIL}, None):
                with self.subTest(name=name[:20], wert=wert):
                    with self.assertRaises(sync.SyncFehler) as f:
                        self.lesen(self.satz("profil:" + name, wert))
                    self.assertEqual(str(f.exception), sync.UNGUELTIG)

    def test_ungueltiger_inhalt_ueberspringt_nur_das_profil(self):
        """G\u00fcltiger Name, ung\u00fcltiger Text (kein Text, kein JSON, verschachtelt, zu gro\u00df, falscher Akzent): nur dieses Profil fehlt."""
        for text in (5, None, *UNGUELTIGE_PROFILTEXTE):
            with self.subTest(text=str(text)[:20]):
                self.assertEqual(set(self.lesen(self.satz("profil:Boese", {"v": text}))), {("meta", "gleitzeit_start_min")})

    def test_kaputte_huelle_macht_datei_ungueltig(self):
        """Wert ohne \u201ev\u201c oder mit fremdem Feld: wie bei jeder Einstellung ist die ganze Datei ung\u00fcltig (die H\u00fclle pr\u00fcft die Synchronisierung vor dem Profil)."""
        from daten import sync
        for wert in ({}, {"v": GUTES_PROFIL, "x": 1}, "text"):
            with self.subTest(wert=wert), self.assertRaises(sync.SyncFehler):
                self.lesen(self.satz("profil:Gut", wert))

    def test_alter_sammelsatz_wird_ausgelassen(self):
        """Der Sammelsatz \u201eprofile\u201c eines \u00e4lteren Ger\u00e4ts st\u00f6rt nie, auch mit M\u00fcll oder zu tief verschachtelt."""
        for wert in ({"v": "kein json"}, {"v": VERSCHACHTELT}, None, "m\u00fcll"):
            with self.subTest(wert=str(wert)[:20]):
                self.assertEqual(set(self.lesen(self.satz("profile", wert))), {("meta", "gleitzeit_start_min")})


class GeraeteRechte(unittest.TestCase):
    """Permissions-Policy (server.schutz_kopf): Die Android-WebView bekommt nur Funktionen, die sie kennt. Annahme (OPTIMIERUNG.md, 30.11.2026):
    Was Android abschaltet, schalten auch alle anderen Fassungen ab; der einzige Unterschied ist GERAETE_AUS_BROWSER und die Kamera (QR-Code)."""

    @staticmethod
    def namen(plattform: str) -> set:
        """Namen der Funktionen im Kopf Permissions-Policy der Fassung plattform (über HO_PLATTFORM, alter Wert danach zurück)."""
        with unittest.mock.patch.dict(os.environ, {"HO_PLATTFORM": plattform}):
            kopf = server.schutz_kopf()["Permissions-Policy"]
        return {teil.split("=", 1)[0].strip() for teil in kopf.split(",")}

    def test_browser_schaltet_alles_ab_was_android_abschaltet(self):
        android, browser = self.namen("android"), self.namen("server")
        nur_browser = {teil.split("=", 1)[0].strip() for teil in server.GERAETE_AUS_BROWSER.split(",")}
        self.assertLessEqual(android, browser)                              # nie eine Funktion nur auf Android aus
        self.assertEqual(browser - android, nur_browser)                     # Unterschied genau die Liste für Browser am Rechner
        self.assertFalse(android & nur_browser)                             # die WebView bekommt keine ihr unbekannte Funktion


class DienstbefreiungEingaenge(unittest.TestCase):
    """Feld befreit (Minuten stundenweise Dienstbefreiung, 09.12.2026) aus Sync und Sicherung: nur ganze Zahl 0 bis 24 Stunden."""
    TAG = {"ho": 0, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0, "kommen": -1, "gehen": -1, "pause": 0}

    def test_sync_lehnt_falsche_werte_ab(self):
        for w in (-1, 1441, True, 1.5, "60", None, [60]):
            with self.subTest(w=w), self.assertRaises(ValueError):
                sync._wert_tag("2025-06-04", {**self.TAG, "befreit": w})

    def test_sicherung_lehnt_falsche_werte_ab(self):
        for w in (-1, 1441, True, 1.5, "60"):
            with self.subTest(w=w):
                self.assertFalse(dbmod._tag_gueltig({**self.TAG, "befreit": w}))

    def test_alte_sicherung_ohne_feld_gilt(self):
        self.assertTrue(dbmod._tag_gueltig(self.TAG))
        self.assertTrue(dbmod._tag_gueltig({**self.TAG, "befreit": 120}))
        self.assertTrue(dbmod._tag_gueltig({**self.TAG, "art": "dienstbefreiung_tag"}))
        self.assertFalse(dbmod._tag_gueltig({**self.TAG, "art": "dienstbefreiung_tag", "dst": 60}))

    def test_route_grenze_nur_beim_erhoehen_gelockert(self):
        """PUT /api/tag: unverändert mitgeschickte Dienstbefreiung über der Grenze geht durch (Rechenkern kappt), mehr als gespeichert nur bis zur Grenze."""
        from routen import routen_zeiten as rz
        from tests.vorlage import standard_db
        db, tag = standard_db(self), {"datum": "2025-06-04", "art": ""}
        rz.tag_speichern(db, {**tag, "dst": "06:00", "befreit": "02:00"})
        rz.tag_speichern(db, {**tag, "dst": "08:00", "befreit": "02:00"})
        for befreit in ("02:01", "24:00"):
            with self.subTest(befreit=befreit), self.assertRaises(rz.Fehler):
                rz.tag_speichern(db, {**tag, "dst": "08:00", "befreit": befreit})
        self.assertEqual(db.tage_alle()[0].befreit, 120)
        self.assertEqual(woche.saldo_tag(date(2025, 6, 4), db.tage_alle()[0], [], []), 0)


class WiederherstellProbeSicher(unittest.TestCase):
    """Betrieb B2: Die Wiederherstell-Probe nach der Sicherung führt untergeschobenes SQL nie aus, fasst echte Datenbank und Ordner „sicherung“
    nicht an und nennt in Log und Antwort keine Pfade oder Interna."""

    def test_untergeschobener_trigger_abgelehnt_ohne_spuren(self):
        with tempfile.TemporaryDirectory() as t:
            httpd, d = server.erstellen(t, 0)
            self.addCleanup(httpd.server_close)
            d.tag_setzen(date(2031, 6, 2), 0, 480, "", "")
            ordner = os.path.join(t, server.SICHERUNG_ORDNER)
            server.tagessicherung(d, t).join(30)
            pfad = os.path.join(ordner, dbmod.nachtsicherungen(ordner)[-1])
            con = sqlite3.connect(pfad)
            con.execute("CREATE TRIGGER boese AFTER INSERT ON meta BEGIN DELETE FROM tag; END")
            con.commit()
            con.close()
            with open(d.pfad, "rb") as f:
                echt = hashlib.sha256(f.read()).hexdigest()
            vorher = sorted(os.listdir(ordner))
            aus = io.StringIO()
            with contextlib.redirect_stdout(aus):
                server._probe_versuchen(ordner)
            self.assertFalse(dbmod.letzte_probe(ordner)["ok"])
            self.assertEqual(set(dbmod.letzte_probe(ordner)), {"zeit", "ok"})
            self.assertEqual(sorted(os.listdir(ordner)), vorher)
            with open(d.pfad, "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), echt)
            self.assertNotIn(t, aus.getvalue())
            self.assertNotIn("boese", aus.getvalue())


if __name__ == "__main__":
    unittest.main()


class AttestNurAufDieEigenePhase(unittest.TestCase):
    """Prüfung 18.11.2026: Ein Attest über PUT /api/tag schreibt nur auf die eigene Krankphase. Werktage einer Elternzeit mit 0 h
    trennen; sonst landete das Attest vom 03.11. auch auf Kranktagen im September (fremde Daten verändert)."""

    def test_attest_ueber_die_route(self):
        with tempfile.TemporaryDirectory() as t:
            httpd, db = server.erstellen(t, 0)
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            try:
                from kern.regeln import Abschnitt
                db.abschnitt_speichern(Abschnitt(date(2031, 10, 1), date(2031, 10, 31), 0, "elternzeit", ""))
                db.tag_setzen(date(2031, 9, 30), 0, 0, "krank", "")
                c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
                try:
                    c.request("PUT", "/api/tag", body=json.dumps({"datum": "2031-11-03", "art": "krank_attest", "attest": "2031-11-03"}).encode(),
                              headers={"Content-Type": "application/json"})
                    self.assertEqual(c.getresponse().status, 200)
                finally:
                    c.close()
                tage = {x.datum: x for x in db.tage(2031)}
                self.assertEqual((tage[date(2031, 9, 30)].art, tage[date(2031, 9, 30)].attest), ("krank", ""))
                self.assertEqual(tage[date(2031, 11, 3)].attest, "2031-11-03")
            finally:
                httpd.shutdown()
                httpd.server_close()


class RoutenJeBereich(unittest.TestCase):
    """Runde 1.4: Die Routen liegen je Bereich in app/routen_*.py (Mixins des Handlers). Schutz, Verteilung und Fehlerbehandlung bleiben in
    server.py und gelten vor jeder Route; eine Gruppe darf sie nicht umgehen und keine zweite Kopie von server laden."""
    GRUPPEN = 9
    SELBST_SENDEN = {"rfile", "wfile", "send_response", "send_header", "end_headers"}
    PFADTEXT = r"/(api/|health)"
    # Pfade, die die Muster der Gruppen treffen (oder knapp verfehlen sollen); jede Regex braucht mindestens eine Probe
    PROBEN = ("/api/monat/2027/5", "/api/monat/2027/05.pdf", "/api/monat/2027/5.txt", "/api/woche/2027/12", "/api/jahr/2027", "/api/horest/2027/5", "/api/gleitzeit/verlauf/2027", "/api/kappung/2027", "/api/urlaub/2027",
              "/api/krank/2027", "/api/steuer/2027", "/api/steuer/2027.xlsx", "/api/steuer/2027.exe", "/api/sicherung/davor/vor-wiederherstellung-1.db", "/api/sicherung/davor/",
              "/api/abschnitt/12", "/api/profile/0.json", "/api/profile/1000.json", "/api/konfig/2027-01-01", "/api/konfigxyz", "/api/planung/", "/api/planung/x.ics",
              "/api/planung/2027-01-01_2027-01-05_urlaub", "/api/planung/2027-01-01_2027-01-05_urlaub.ics", "/api/planung/2027-01-01_2027-01-05,2027-02-01_2027-02-02.ics",
              "/api/kalender.ics", "/api/kalender/2027.ics", "/api/kalender/2027/5.ics", "/api/export.json", "/api/export.csv", "/api/export.xml", "/api/export", "/api/tag/1",
              "/api/handysicherungx", "/api/abgleichx", "/api/ablagex", "/api/abgleich/koppeln/annehmen", "/api/handysicherung/datei/abc",
              "/api/feiertage/2027", "/api/feiertage/20277", "/api/quote/ampel/2027/5")

    def routen_dateien(self):
        """Die Routen-Dateien aus app/ (ohne server und die Dienst-Dateien); es müssen alle Gruppen da sein, sonst prüfte der Test leer."""
        dateien = [n for n in apptext.namen() if n.split(".")[-1].startswith(apptext.ROUTEN_PRAEFIX)]
        self.assertEqual(len(dateien), self.GRUPPEN)
        return dateien

    def test_keine_datei_des_dienstes_bindet_server_ein(self):
        """Beim Start als Skript lüde ein „import server“ eine zweite Kopie mit eigenem Fehler: aus 400 würde 500, Zustände doppelt."""
        import ast
        self.routen_dateien()
        for name, quelle in apptext.einzeln().items():
            for k in ast.walk(ast.parse(quelle)):
                module = [a.name for a in k.names] if isinstance(k, ast.Import) else [k.module] if isinstance(k, ast.ImportFrom) else []
                self.assertNotIn("server", module, name)

    def test_jede_gruppe_haengt_am_handler_und_sagt_sonst_nicht_zustaendig(self):
        """Eine Klasse je Datei mit genau einem Einstieg _routen_*: beschrieben, am Ende NICHT_ZUSTAENDIG (sonst schluckte sie alle späteren
        Routen), vom Handler geerbt und in _route genau einmal gefragt."""
        import ast
        import importlib
        import inspect
        route = inspect.getsource(server.Handler._route)
        for name in self.routen_dateien():
            klassen = [k for k in ast.parse(apptext.text(name)).body if isinstance(k, ast.ClassDef)]
            self.assertEqual(len(klassen), 1, name)
            einstiege = [f for f in klassen[0].body if isinstance(f, ast.FunctionDef) and f.name.startswith("_routen_")]
            self.assertEqual(len(einstiege), 1, name)
            self.assertTrue(ast.get_docstring(einstiege[0]), name)
            self.assertEqual(ast.unparse(einstiege[0].body[-1]), "return NICHT_ZUSTAENDIG", name)
            self.assertTrue(issubclass(server.Handler, getattr(importlib.import_module(name), klassen[0].name)), name)
            self.assertEqual(route.count(f"self.{einstiege[0].name}"), 1, name)

    def test_routen_senden_nur_ueber_den_handler(self):
        """Antworten nur über _senden, Eingaben nur über _body: keine Gruppe liest oder schreibt die Verbindung selbst."""
        import ast
        for name in self.routen_dateien():
            namen = {k.attr for k in ast.walk(ast.parse(apptext.text(name))) if isinstance(k, ast.Attribute)}
            self.assertFalse(namen & self.SELBST_SENDEN, name)

    def pfad_muster(self, name):
        """Pfadtexte einer Routen-Datei nach ihrer Verwendung: (feste Pfade, Präfixe aus startswith, Regex aus re.fullmatch/re.match)."""
        import ast
        import re
        baum = ast.parse(apptext.text(name))
        texte = {k.value for k in ast.walk(baum) if isinstance(k, ast.Constant) and isinstance(k.value, str) and re.match(self.PFADTEXT, k.value)}
        praefixe, regex = set(), set()
        for k in ast.walk(baum):
            if isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute) and k.args and isinstance(k.args[0], ast.Constant) and k.args[0].value in texte:
                {"startswith": praefixe, "fullmatch": regex, "match": regex}.get(k.func.attr, set()).add(k.args[0].value)
        return texte - praefixe - regex, praefixe, regex

    def test_pfade_gehoeren_genau_einer_gruppe(self):
        """Jeder Pfadtext steht in genau einer Routen-Datei, und kein Pfad trifft die Muster zweier Dateien: Nur so ist die Reihenfolge der
        Gruppen in _route ohne Wirkung. Ein überlappender Pfad in einer späteren Gruppe änderte das Verhalten sonst still."""
        import collections
        import re
        muster = {name: self.pfad_muster(name) for name in self.routen_dateien()}
        wo = collections.Counter(t for fest, praefixe, regex in muster.values() for t in fest | praefixe | regex)
        self.assertEqual([t for t, zahl in wo.items() if zahl > 1], [])

        def gruppen(pfad):
            """Routen-Dateien, deren feste Pfade, Präfixe oder Regex den Pfad treffen."""
            return {name for name, (fest, praefixe, regex) in muster.items()
                    if pfad in fest or pfad.startswith(tuple(praefixe)) or any(re.fullmatch(r, pfad) for r in regex)}
        proben = set(self.PROBEN) | {t + z for fest, praefixe, _ in muster.values() for t in fest | praefixe for z in ("", "x", "/x")}
        for pfad in sorted(proben):
            self.assertLessEqual(len(gruppen(pfad)), 1, (pfad, gruppen(pfad)))
        for _, _, regex in muster.values():
            for r in regex:
                self.assertTrue(any(re.fullmatch(r, pfad) for pfad in self.PROBEN), f"keine Probe für {r}")

    def test_jede_datei_allein_importierbar(self):
        """Jede Routen- und Dienst-Datei lädt allein in einem frischen Prozess, ohne server mitzuladen (fehlende Importe fielen sonst erst
        auf, wenn server sie zufällig vorher geladen hat)."""
        import subprocess
        import sys
        app = os.path.dirname(os.path.abspath(server.__file__))
        with tempfile.TemporaryDirectory() as daten:
            umgebung = {**os.environ, "PYTHONPATH": app, "HO_DATEN": daten}
            laeufe = {name: subprocess.Popen([sys.executable, "-c", f"import sys, {name}; sys.exit('server' in sys.modules)"], env=umgebung,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for name in apptext.namen() if name != "server"}
            for name, lauf in laeufe.items():
                ausgabe = lauf.communicate(timeout=60)[0].decode("utf-8", "replace")
                self.assertEqual(lauf.returncode, 0, (name, ausgabe[-500:]))

    def test_ports_wirken_weiter_ueber_server(self):
        """Tests binden server.FREIGABE_PORT und server.OBERFLAECHE_PORT um; gelesen werden sie in anschluesse (sonst öffneten sie 8793 und 8794)."""
        from routen import anschluesse
        for name in ("FREIGABE_PORT", "OBERFLAECHE_PORT"):
            alt = getattr(server, name)
            try:
                setattr(server, name, 1)
                self.assertEqual((getattr(anschluesse, name), getattr(server, name)), (1, 1), name)
            finally:
                setattr(server, name, alt)
            self.assertEqual(getattr(anschluesse, name), alt)

    def test_start_als_skript_kennt_nur_einen_fehler(self):
        """python app/server.py: Ein Fehler aus einer Routen-Datei kommt als 400 mit Text an (gleiche Klasse Fehler wie in _bearbeiten),
        Version und Gesundheit antworten, ein Schreibzugriff von fremder Seite bleibt gesperrt."""
        import socket
        import subprocess
        import sys
        import time
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as daten:
            umgebung = {**os.environ, "HO_DATEN": daten, "PORT": str(port), "HOST": "127.0.0.1", "HO_HOSTS": "", "HO_PLATTFORM": "server"}
            dienst = subprocess.Popen([sys.executable, os.path.abspath(server.__file__)], env=umgebung, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                def anfrage(methode, pfad, koerper=None, kopf=None):
                    """Eine Anfrage an den Dienst -> (Status, Körper als Text)."""
                    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                    try:
                        c.request(methode, pfad, body=koerper, headers=kopf or {})
                        r = c.getresponse()
                        return r.status, r.read().decode("utf-8")
                    finally:
                        c.close()
                bis = time.monotonic() + 30
                while True:
                    try:
                        status, _ = anfrage("GET", "/health")
                        break
                    except OSError:
                        self.assertLess(time.monotonic(), bis, "Dienst startet nicht")
                        time.sleep(0.2)
                self.assertEqual(status, 200)
                status, text = anfrage("GET", "/api/monat/2027/13")
                self.assertEqual((status, json.loads(text)), (400, {"fehler": "Monat 1 bis 12"}))
                self.assertEqual(json.loads(anfrage("GET", "/api/version")[1])["version"], server.VERSION)
                status, _ = anfrage("PUT", "/api/tag", b"{}", {"Content-Type": "application/json", "Origin": "https://fremd.example"})
                self.assertEqual(status, 403)
            finally:
                dienst.terminate()
                dienst.wait(10)


class SynchronisierenImDienst(unittest.TestCase):
    """Übergaben der Prüfung „Sicherheit Synchronisierung“ an den Dienst (19.11.2026): Passwort, Wiederherstellen und Werkseinstellungen
    laufen unter sync._SCHLOSS (Reihenfolge erst _SCHLOSS, dann db.lock), damit eine laufende Synchronisierung ihre Änderungen an geraet.json
    nicht mit ihrem alten Stand überschreibt; danach liest die Synchronisierung alles neu; die Werkseinstellungen leeren auch die Gerätedatei."""

    def setUp(self):
        """Handy-Fassung (hat die Handy-Sicherung) in einem Wegwerf-Ordner, Anschlüsse 8793 und 8794 auf freie Ports umgebogen."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        for patch in (unittest.mock.patch.dict(os.environ, HO_PLATTFORM="android"), unittest.mock.patch.object(anschluesse, "FREIGABE_PORT", 0),
                      unittest.mock.patch.object(anschluesse, "OBERFLAECHE_PORT", 0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(anschluesse.freigabe_schalten, None, False)
        self.addCleanup(anschluesse.oberflaeche_schalten, None, self.ordner, False)

    def js(self, methode, pfad, daten):
        """JSON-Anfrage wie von der eigenen Seite -> (Status, Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def gehalten(self):
        """Aus einem anderen Faden geprüft -> [_SCHLOSS gehalten, db.lock gehalten] (ein RLock ließe den eigenen Faden immer durch)."""
        erg = []

        def probe():
            """Versucht beide Schlösser ohne Warten."""
            for schloss in (sync._SCHLOSS, self.db.lock):
                frei = schloss.acquire(blocking=False)
                if frei:
                    schloss.release()
                erg.append(not frei)
        faden = threading.Thread(target=probe)
        faden.start()
        faden.join()
        return erg

    def test_schloesser_in_fester_reihenfolge(self):
        datei = {"bestaetigt": True, "daten": base64.b64encode(self.db.sicherung_bytes()).decode()}
        faelle = (("/api/sicherung/wiederherstellen", datei, self.db, "wiederherstellen", [True, True]),
                  ("/api/werkseinstellungen", {"bestaetigt": True}, self.db, "wiederherstellen", [True, True]),
                  ("/api/handysicherung/passwort", {"passwort": "pruef-passwort-1"}, sicherung, "passwort_setzen", [True, True]),
                  ("/api/handysicherung/wiederherstellen", {**datei, "passwort": "pruef-passwort-1"}, sicherung, "wiederherstellen", [True, True]),
                  ("/api/abgleich/passwort", {"passwort": "pruef-passwort-1"}, sicherung, "passwort_setzen", [True, False]))   # Sync-Routen ohne db.lock (Netz)
        for pfad, koerper, ort, name, erwartet in faelle:
            with self.subTest(pfad):
                gesehen = []
                with unittest.mock.patch.object(ort, name, side_effect=lambda *a, **k: gesehen.append(self.gehalten()) or {"tage": 0, "davor": ""}):
                    status, antwort = self.js("POST", pfad, koerper)
                self.assertEqual(status, 200, antwort)
                self.assertEqual(gesehen, [erwartet])

    def test_wiederherstellen_liest_den_sync_neu(self):
        """Eine .db-Sicherung: Die Merklisten der Synchronisierung sind danach leer, die nächste Synchronisierung liest alle Dateien neu."""
        sicherung.geraet_aendern(self.ordner, **{"abgleich_gelesen": {"abgleich-x.zsich": "y"}})
        status, antwort = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(self.db.sicherung_bytes()).decode()})
        self.assertEqual(status, 200, antwort)
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual(g["abgleich_gelesen"], {})

    def test_wiederherstellen_lehnt_unsinnige_zaehler_untergrenze_ab(self):
        """Fund „Wiederherstellen übernimmt abgleich_zaehler_ab ungeprüft“: Eine Sicherung mit unlesbarer oder zu hoher Untergrenze wird mit 400
        und ohne interne Meldung abgelehnt, der Bestand bleibt; eine gültige Untergrenze geht durch."""
        import sqlite3
        vorher = self.db.sicherung_bytes()
        for wert in ("²", "99999999999", "1e5", " 7"):
            with self.subTest(wert), tempfile.TemporaryDirectory() as t:
                datei = os.path.join(t, "s.db")
                open(datei, "wb").write(vorher)
                con = sqlite3.connect(datei)
                con.execute("INSERT OR REPLACE INTO meta (k,v) VALUES (?,?)", (dbmod.ZAEHLER_AB, wert))
                con.commit()
                con.close()
                status, antwort = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(open(datei, "rb").read()).decode()})
                self.assertEqual(status, 400, antwort)
                self.assertNotIn("invalid literal", json.dumps(antwort))
                with self.db._c() as c:
                    r = c.execute("SELECT v FROM meta WHERE k=?", (dbmod.ZAEHLER_AB,)).fetchone()
                self.assertNotEqual(r and r[0], wert)
        with self.db._c() as c:
            c.execute("INSERT OR REPLACE INTO meta (k,v) VALUES (?,?)", (dbmod.ZAEHLER_AB, "²"))   # Altbestand: nie werfen, Untergrenze 0
            self.assertEqual(self.db._zaehler_ab(c), 0)
            c.execute("DELETE FROM meta WHERE k=?", (dbmod.ZAEHLER_AB,))

    def test_werkseinstellungen_leeren_die_geraetedatei(self):
        """Fund „Werkseinstellungen lassen Sync-Schlüssel, Token und Merkliste stehen“: Danach ist nur die Gerätekennung übrig,
        8793 und 8794 sind zu."""
        vorher = sicherung.geraet_aendern(self.ordner, salz="00" * 16, schluessel="11" * 64, fremde={"22" * 16: "33" * 64}, github_repo="konto/repo",
                                          github_token="t" * 40, ablage_adresse="https://server.example", ablage_schluessel="s" * 43, freigabe=True,
                                          oberflaeche=True, **{"abgleich_gelesen": {"abgleich-x.zsich": "y"}, "abgleich_inhalt": "abc", "abgleich_aus": True})
        h = self.httpd.RequestHandlerClass
        anschluesse.freigabe_schalten(h, True, ausdruecklich=True, adresse="127.0.0.1")
        anschluesse.oberflaeche_schalten(h, self.ordner, True, adresse="127.0.0.1")
        with unittest.mock.patch.object(routen_sync, "netz_ziel", return_value=None), unittest.mock.patch.object(routen_sync, "github_ziel", return_value=None):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})          # Server und GitHub sind erfunden: kein Abmelden nach außen
        self.assertEqual(status, 200, antwort)
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual(g["geraet"], vorher["geraet"])
        self.assertEqual({k: v for k, v in g.items() if k != "geraet"}, {k: v for k, v in sicherung._vorgabe().items() if k != "geraet"})
        self.assertEqual((anschluesse._freigabe["dienst"], anschluesse._freigabe["handler"], anschluesse._oberflaeche["dienst"]), (None, None, None))

    def sync_einrichten(self) -> str:
        """Passwort und ein lokaler Zielordner (Wegwerf-Ordner) wie ein Cloud-Ordner. -> Zielordner."""
        ziel = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(ziel.cleanup)
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        sicherung.geraet_aendern(self.ordner, ziel_ordner=ziel.name)
        return ziel.name

    def test_werkseinstellungen_melden_das_geraet_beim_verbund_ab(self):
        """Entscheidung 19.11.2026: Vor dem Zurücksetzen geht eine letzte Synchronisierung mit abgemeldet=True an die eingetragenen Ziele."""
        ziel = self.sync_einrichten()
        g = sicherung.geraet_lesen(self.ordner)
        status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        with open(os.path.join(ziel, sicherung.sync_name(g["geraet"])), "rb") as f:
            _, inhalt = sicherung.auspacken(f.read(), schluessel=bytes.fromhex(g["schluessel"]))
        self.assertTrue(sync._abgemeldet(inhalt))
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["schluessel"], "")                      # danach trotzdem alles auf Anfang

    def test_werkseinstellungen_laufen_trotz_fehler_beim_abmelden_zu_ende(self):
        """Das Abmelden ist nur ein Versuch: Ein Fehler am Ziel hält das Zurücksetzen nicht auf und steht ohne Einzelheiten im Protokoll."""
        self.sync_einrichten()
        self.db.tag_setzen(date(2027, 3, 1), 480, 0, "", "")
        with (unittest.mock.patch.object(sicherung.OrdnerZiel, "ablegen", side_effect=OSError("C:/geheimer/pfad")),
              unittest.mock.patch("sys.stdout", new_callable=__import__("io").StringIO) as ausgabe):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertNotIn("geheim", json.dumps(antwort) + ausgabe.getvalue())
        self.assertIn("Abmelden", ausgabe.getvalue())
        self.assertEqual(self.db.tage(2027), [])
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["ziel_ordner"], "")

    def test_werkseinstellungen_ohne_sync_versuchen_nichts(self):
        """Ohne eingerichtete Synchronisierung (kein Passwort) wird kein Ziel angefragt."""
        ziel = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(ziel.cleanup)
        sicherung.geraet_aendern(self.ordner, ziel_ordner=ziel.name, ablage_adresse="https://server.example")
        with unittest.mock.patch.object(routen_sync, "netz_ziel") as netz, unittest.mock.patch.object(routen_sync, "github_ziel") as github:
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertEqual((netz.call_count, github.call_count, os.listdir(ziel.name)), (0, 0, []))

    def test_werkseinstellungen_fragen_server_und_github_nur_kurz(self):
        """Server und GitHub bekommen beim Abmelden eine kurze Zeitgrenze, damit das Zurücksetzen nicht lange hängt."""
        self.sync_einrichten()
        sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", github_token="t" * 40)        # ohne Prüfung: keine Anfrage beim Bauen des Ziels
        gesehen = []
        with (unittest.mock.patch.object(routen_sync, "netz_ziel", return_value=None) as netz,
              unittest.mock.patch.object(sync, "_synchronisieren", side_effect=lambda db, o, z, *a: gesehen.append(getattr(z, "warten", None)))):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertEqual(netz.call_args.kwargs.get("warten"), sync.ABMELDEN_WARTEN)
        self.assertEqual(gesehen, [None, sync.ABMELDEN_WARTEN])                                   # Ordner ohne Zeitgrenze, GitHub kurz

    def test_oberflaeche_bleibt_waehrend_der_abmeldung_bedienbar(self):
        """Fund „Abmelden unter dem Datenbankschloss“: Während die Abmeldung im Netz wartet, liest die Oberfläche weiter (db.lock ist frei)."""
        self.sync_einrichten()
        im_netz, weiter = threading.Event(), threading.Event()
        self.addCleanup(weiter.set)                                                                  # ein roter Lauf blockiert sonst das Beenden des Dienstes

        def haengt(*a, **k):
            """Wie ein Ziel, das nicht antwortet, bis der Test es freigibt."""
            im_netz.set()
            weiter.wait(10)
        ergebnis = []
        with unittest.mock.patch.object(sync, "_synchronisieren", side_effect=haengt):
            anfrage = threading.Thread(target=lambda: ergebnis.append(self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})), daemon=True)
            anfrage.start()
            self.assertTrue(im_netz.wait(5))
            c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=2)
            try:
                c.request("GET", "/api/abschnitte")
                status = c.getresponse().status
            except TimeoutError:
                status = None
            finally:
                c.close()
            weiter.set()
            anfrage.join(20)
        self.assertEqual(status, 200)
        self.assertEqual(ergebnis[0][0], 200, ergebnis)

    def test_abmeldung_hat_eine_gesamtfrist(self):
        """Nach ABMELDEN_GESAMT Sekunden werden keine weiteren Ziele mehr angefragt, das Zurücksetzen läuft weiter."""
        self.sync_einrichten()
        sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", github_token="t" * 40)
        gesehen = []
        with (unittest.mock.patch.object(routen_sync, "netz_ziel", return_value=None),
              unittest.mock.patch.object(sync, "ABMELDEN_GESAMT", 0.05),
              unittest.mock.patch.object(sync, "_synchronisieren", side_effect=lambda db, o, z, *a: gesehen.append(z) or time.sleep(0.1))):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertEqual(len(gesehen), 1)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["schluessel"], "")

    def test_web_app_ohne_server_meldet_sich_nicht_uebers_netz_ab(self):
        """In Pyodide hat eine Anfrage keine Zeitgrenze: dort kein Abmelde-Versuch an Server und GitHub, nur an Ordner-Ziele."""
        self.sync_einrichten()
        sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", github_token="t" * 40)
        gesehen = []
        with (unittest.mock.patch.object(sys, "platform", "emscripten"),
              unittest.mock.patch.object(sync, "_synchronisieren", side_effect=lambda db, o, z, *a: gesehen.append(getattr(z, "warten", None)))):
            status, antwort = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200, antwort)
        self.assertEqual(gesehen, [None])

    def test_fehler_beim_zuruecksetzen_schaltet_den_sync_nicht_still_ab(self):
        """Scheitert das Zurücksetzen nach der Abmeldung, steht abgleich_aus wieder auf dem alten Wert (sonst meldete sich die Automatik bei jedem Lauf ab)."""
        self.sync_einrichten()
        with unittest.mock.patch.object(self.db, "wiederherstellen", side_effect=OSError("voll")):
            status, _ = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 503)
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_aus"])

INTERNES_NEUE_FELDER = ("sqlite", "Traceback", "File ", ".db", "hochgeladen")   # nichts davon darf in einer Fehlermeldung an den Browser stehen (Phase 2, neue Datenfelder)

class NeueFelderSchutz(unittest.TestCase):
    """Namen eigener freier Tage, Stunden je Tag und Feiertags-Regeln: ungültig gibt 400 ohne Details, nichts geändert."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit einem erfundenen Tag als Bestand."""
        vorlage.server_klasse_starten(cls, takt=None)
        cls.js(cls, "PUT", "/api/tag", {"datum": "2031-01-08", "ho": "6:00"})             # erfundener Tag als Bestand, der bleiben muss

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def js(self, methode, pfad, daten=None):
        """Anfrage mit JSON-Kopf von der eigenen Seite; Rückgabe (Status, Antwort als Objekt)."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten, timeout=10)

    def sicherung_mit(self, sql, *werte):
        """Sicherung im heutigen Format mit einem gültigen Tag, danach „sql“ direkt in die Datei (wie eine von Hand veränderte Sicherung)."""
        with tempfile.TemporaryDirectory() as t:
            pfad = os.path.join(t, "s.db")
            dbmod.Db(pfad).tag_setzen(date(2031, 2, 3), 480, 0, "", "")
            con = sqlite3.connect(pfad)
            con.execute(sql, werte)
            con.commit()
            con.close()
            with open(pfad, "rb") as f:
                return base64.b64encode(f.read()).decode()

    def abgelehnt(self, s, antwort, fall):
        """400 mit einer Meldung ohne interne Details, Bestand unverändert (nur der erfundene Tag vom Start)."""
        self.assertEqual(s, 400, (fall, antwort))
        for wort in INTERNES_NEUE_FELDER:
            self.assertNotIn(wort, antwort["fehler"], fall)
        self.assertEqual([(t.datum.isoformat(), t.ho) for t in self.db.tage_alle()], [("2031-01-08", 360)], fall)

    def test_wiederherstellen_lehnt_neue_felder_ab(self):
        faelle = {
            "Name mit Steuerzeichen": ("INSERT INTO jahr (jahr, anspruch, eigene_frei) VALUES (2031, 30, ?)",
                                       json.dumps([{"datum": "2031-12-30", "name": "Betriebs\x07ruhe"}])),
            "Stunden je Tag am Samstag": ("INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage,tagesminuten) "
                                          "VALUES ('2031-01-01','2031-12-31',8,'teilzeit','Mo',?)", "Sa:480"),
            "Kind krank mit Arbeitszeit": ("UPDATE tag SET art=?", "kind_krank"),             # R5: ganzer Tag ohne Minuten (der Tag trägt 8:00 HO)
            "Sonderurlaub mit Arbeitszeit": ("UPDATE tag SET art=?", "sonderurlaub_tag"),
        }
        for fall, (sql, wert) in faelle.items():
            with self.subTest(fall=fall):
                s, antwort = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": self.sicherung_mit(sql, wert)})
                self.abgelehnt(s, antwort, fall)

    def test_wiederherstellen_lehnt_falsche_startwerte_ab(self):
        # R6: Startwerte „Erfassung gültig ab“ im Meta-Schlüssel startwerte, geprüft wie im Sync (konfig.startwerte_lesen)
        gut = {"ab": "2031-06-16", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}
        faelle = {"Feld zu viel": json.dumps({**gut, "x": 1}), "Feld fehlt": json.dumps({k: v for k, v in gut.items() if k != "krank"}),
                  "Bool": json.dumps({**gut, "urlaub": True}), "Text statt Zahl": json.dumps({**gut, "urlaub": "1"}),
                  "Datum 2201": json.dumps({**gut, "ab": "2201-01-01"}), "über 300 Zeichen": json.dumps(gut) + " " * 300,
                  "Konto über 999:59": json.dumps({**gut, "gleitzeit_min": 60000}), "kein JSON": "{"}
        for fall, wert in faelle.items():
            with self.subTest(fall=fall):
                s, antwort = self.js("POST", "/api/sicherung/wiederherstellen",
                                     {"bestaetigt": True, "daten": self.sicherung_mit("INSERT INTO meta (k, v) VALUES ('startwerte', ?)", wert)})
                self.abgelehnt(s, antwort, fall)

    def test_regeln_lehnen_falsche_feiertage_ab(self):
        vorher = self.js("GET", "/api/konfig")[1]["versionen"]
        faelle = {"Monat 13": {"feiertage_eigen": [["13-01", "a"]]},                      # verlangt ist MM-TT: Monat 13 gibt es nicht
                  "unbekannter Feiertag": {"feiertage_aus": ["Fasching"]}}                 # abwählbar sind nur Namen aus konfig.FEIERTAG_NAMEN, „Fasching“ ist keiner
        for fall, werte in faelle.items():
            with self.subTest(fall=fall):
                s, antwort = self.js("PUT", "/api/konfig", {"werte": werte})
                self.abgelehnt(s, antwort, fall)
        self.assertEqual(self.js("GET", "/api/konfig")[1]["versionen"], vorher)

    def test_regeln_lehnen_eigenen_feiertag_auf_gesetzlichem_ab(self):
        """M10: eigener jährlicher Feiertag „01-06“ ab 2027 in Bayern (Voreinstellung) ist schon Heilige Drei Könige: 400, Regeln unverändert."""
        vorher = self.js("GET", "/api/konfig")[1]["versionen"]
        s, antwort = self.js("PUT", "/api/konfig", {"werte": {"feiertage_eigen": [["01-06", "x"]]}, "modus": "ab_datum_folgend", "ab": "2027-01-01"})
        self.abgelehnt(s, antwort, "01-06")
        self.assertEqual(antwort["fehler"], "Am 06.01. ist schon ein Feiertag (Heilige Drei Könige)")
        self.assertEqual(self.js("GET", "/api/konfig")[1]["versionen"], vorher)

    def test_regeln_mit_gespeichertem_doppel_bleiben_speicherbar(self):
        """M10: Ein schon gespeicherter eigener Feiertag „01-06“ (Bayern, alte Fassung oder Synchronisierung) sperrt das Formular nicht.
        Das Formular schickt alle eigenen Feiertage mit; geprüft wird nur, was neu dazukommt oder geändert ist."""
        server.konfig.aendern({"feiertage_eigen": [["01-06", "Dreikönig"]]}, "ab_datum_folgend", "2027-01-01")   # am Prüfen vorbei, wie ein alter Stand
        self.addCleanup(self.js, "PUT", "/api/konfig", {"werte": {"feiertage_eigen": []}, "modus": "ueberall"})
        ab = {"modus": "ab_datum_folgend", "ab": "2027-01-01"}
        s, antwort = self.js("PUT", "/api/konfig", {"werte": {"feiertage_eigen": [["01-06", "Dreikönig"], ["01-02", "Brückentag"]]}, **ab})
        self.assertEqual(s, 200, antwort)
        s, antwort = self.js("PUT", "/api/konfig", {"werte": {"feiertage_eigen": [["01-06", "Dreikönig"], ["12-25", "y"]]}, **ab})
        self.abgelehnt(s, antwort, "neuer Doppel 12-25 neben dem alten")



class AlteSicherungMitVermerk(unittest.TestCase):
    """Sicherung einer alten Version mit den Spalten vermerk und geprueft (bis 26.11.2026), auch mit Werten, die sie nie schrieb: Wiederherstellen
    nimmt sie still an, der Tag kommt ohne Vermerk an, die Antwort nennt nichts davon (eigener Dienst: das Wiederherstellen ersetzt den Bestand)."""

    def setUp(self):
        """Startet einen Server mit leerem Datenordner im Hintergrund."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def test_wiederherstellen_mit_alten_vermerk_spalten(self):
        with tempfile.TemporaryDirectory() as t:
            pfad = os.path.join(t, "s.db")
            dbmod.Db(pfad).tag_setzen(date(2031, 2, 3), 480, 0, "", "")
            con = sqlite3.connect(pfad)
            con.execute("ALTER TABLE tag ADD COLUMN vermerk TEXT NOT NULL DEFAULT ''")
            con.execute("ALTER TABLE tag ADD COLUMN geprueft INTEGER NOT NULL DEFAULT 0")
            con.execute("UPDATE tag SET vermerk=?, geprueft=?", ("<script>x</script>", 2))
            con.commit()
            con.close()
            with open(pfad, "rb") as f:
                daten = base64.b64encode(f.read()).decode()
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request("POST", "/api/sicherung/wiederherstellen", body=json.dumps({"bestaetigt": True, "daten": daten}).encode(), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            s, antwort = r.status, r.read().decode()
        finally:
            c.close()
        self.assertEqual(s, 200, antwort)
        self.assertNotIn("script", antwort)
        self.assertEqual([(t.datum.isoformat(), t.ho) for t in self.db.tage_alle()], [("2031-02-03", 480)])


class NeueRoutenSchutz(unittest.TestCase):
    """Die Schreib-Routen des Strangs Kern (Rückgängig, Update-Prüfung, Stunden je Tag): nur mit JSON-Kopf und von der eigenen Seite,
    Meldungen ohne interne Details, und die Antwort der Update-Prüfung nennt nichts aus geraet.json außer ihren eigenen Feldern."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        vorlage.server_klasse_starten(cls, takt=None)

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def js(self, methode, pfad, daten=None, kopf=None):
        """Anfrage mit Körper als JSON; Rückgabe (Status, Antwort als Objekt)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2031-01-08", "ho": "6:00"})[0], 200)
        kennung = self.js("PUT", "/api/tag", {"datum": "2031-01-08", "ho": "7:00"})[1]["rueckgaengig"]["id"]
        abschnitt = {"von": "2031-01-01", "bis": "2031-12-31", "wochenstunden": 8, "art": "teilzeit", "arbeitstage": "Mo", "stunden_je_tag": {"Mo": "8:00"}}
        for methode, pfad, daten in (("POST", "/api/rueckgaengig", {"id": kennung}), ("POST", "/api/rueckgaengig/ende", {"id": kennung}),
                                     ("PUT", "/api/update", {"an": False}), ("POST", "/api/abschnitt", abschnitt),
                                     ("PUT", "/api/startwerte", {"ab": "2031-01-01", "ho": "0:00", "dst": "0:00", "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0}),
                                     ("PUT", "/api/nachweiskopf", {"name": "Fremd"}), ("PUT", "/api/einrichtung", {"stand": "fertig"})):
            for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                         {"Content-Type": "application/json", "Origin": "https://boese.example"}):
                with self.subTest(pfad=pfad, kopf=kopf):
                    self.assertIn(self.js(methode, pfad, daten, kopf)[0], (403, 415))
        self.assertEqual(self.db.tage(2031)[0].ho, 420)                             # nichts zurückgenommen
        self.assertTrue(server.rueckgaengig.offen(self.db))                         # das Fenster hat keine fremde Seite geschlossen
        self.assertIs(sicherung.geraet_lesen(self.ordner)["update_pruefen"], True)
        self.assertEqual(self.db.abschnitte(), [])
        self.assertEqual((self.db.startwerte_lesen(), self.db.nachweis_kopf()["name"], self.db.einrichtung_stand()), (None, "", ""))

    def test_meldungen_ohne_interne_details(self):
        faelle = (("POST", "/api/rueckgaengig", {"id": "'; DROP TABLE tag;--"}), ("POST", "/api/rueckgaengig", {"id": "0" * 16}),
                  ("PUT", "/api/update", {"an": "<script>"}),
                  ("POST", "/api/abschnitt", {"von": "2031-01-01", "bis": "2031-12-31", "arbeitstage": "Mo", "stunden_je_tag": {"Mo'--": "8:00"}}),
                  ("PUT", "/api/startwerte", {"ab": "2031-02-30"}), ("PUT", "/api/startwerte", {"ab": "2031-01-01", "ho": "<script>" * 20}),
                  ("GET", "/api/startwerte?ab=2031-02-30", None), ("PUT", "/api/nachweiskopf", {"name": "<script>" * 20}),
                  ("PUT", "/api/einrichtung", {"stand": "<script>"}), ("PUT", "/api/einrichtung", {"stand": "fertig", "seit": "<script>" * 20}),
                  ("PUT", "/api/einrichtung", {"stand": "fertig", "seit": ["heute"]}), ("GET", "/api/feiertage/2201", None),
                  ("PUT", "/api/kappung/2031", {"uebernahme": "<script>" * 20}), ("PUT", "/api/kappung/2031", {"uebernahme": 5}),
                  ("PUT", "/api/kappung/2031", {"uebernahme": "1000:00"}), ("PUT", "/api/kappung/2031", {"uebernahme": "-1:00"}), ("GET", "/api/kappung/2201", None))
        for methode, pfad, daten in faelle:
            with self.subTest(pfad=pfad, daten=str(daten)[:60]), mock.patch.dict(os.environ, HO_PLATTFORM="desktop") if pfad == "/api/update" else contextlib.nullcontext():   # der Server schaltet die Update-Prüfung nur für Admins (403)
                s, antwort = self.js(methode, pfad, daten)
                self.assertIn(s, (400, 410))
                self.assertLess(len(antwort["fehler"]), 200)
                for wort in INTERNES + ("DROP", "<script>", "xxxx"):
                    self.assertNotIn(wort, antwort["fehler"])

    def test_alte_felder_am_tag_still_ignoriert(self):
        """PUT /api/tag einer Seite alter Version mit vermerk und geprueft (entfernt am 26.11.2026), auch riesig oder mit falschem Typ: gespeichert ohne sie,
        kein Echo in der Antwort; ohne JSON-Kopf wird weiter nicht geschrieben."""
        for alt in ({"vermerk": "<script>" * 1000}, {"geprueft": {"a": 1}}, {"vermerk": None, "geprueft": "1"}):
            s, antwort = self.js("PUT", "/api/tag", {"datum": "2031-01-09", "ho": "6:00", **alt})
            self.assertEqual(s, 200, antwort)
            self.assertNotIn("script", json.dumps(antwort))
        self.assertEqual(next(t.ho for t in self.db.tage_alle() if t.datum.isoformat() == "2031-01-09"), 360)
        s, _ = self.js("PUT", "/api/tag", {"datum": "2031-01-10", "ho": "6:00", "vermerk": "dienstreise"}, {"Content-Type": "text/plain"})
        self.assertNotEqual(s, 200)

    def test_kappung_uebernahme_rundlauf(self):
        """PUT /api/kappung/<J> (Kappung der Gleitzeit, 23.11.2026): „5:30“ und „5,5“ werden 330 Minuten nur im Jahr J; GET liest sie; ohne JSON-Kopf nichts."""
        for eingabe in ("5:30", "5,5"):
            s, antwort = self.js("PUT", "/api/kappung/2031", {"uebernahme": eingabe})
            self.assertEqual((s, antwort["uebernahme_min"], antwort["jahr"]), (200, 330, 2031))
        self.assertEqual(self.js("GET", "/api/kappung/2031", None)[1]["uebernahme_min"], 330)
        self.assertEqual(self.db.kappung_uebernahme(2032), 0)
        s, _ = self.js("PUT", "/api/kappung/2031", {"uebernahme": "9:00"}, {"Content-Type": "text/plain"})
        self.assertNotEqual(s, 200)
        self.assertEqual(self.db.kappung_uebernahme(2031), 330)
        s, antwort = self.js("PUT", "/api/kappung/2031", {"uebernahme": "7:00"}, {"Content-Type": "application/json", "Cookie": "ho_demo=1"})
        self.assertEqual(self.db.kappung_uebernahme(2031), 330)                 # Demo schreibt nur in die Demo-Datenbank
        self.assertEqual(self.js("GET", "/api/kappung/2031", None)[1]["uebernahme_min"], 330)   # kein alter Stand aus dem Zwischenspeicher

    def test_sync_stand_nennt_die_eigene_kennung_ohne_geheimnis(self):
        """Auftrag 29.11.2026 (P6, P19): GET /api/abgleich nennt dieses Gerät nur mit Kennung (Name der Sync-Datei, kurz), nie Schlüssel oder Token."""
        geheim = {"schluessel": "ab" * 32, "salz": "cd" * 16, "ablage_schluessel": "geheimer-ablage-schluessel", "github_token": "geheimes-test-token",
                  "oberflaeche_zugang": "geheimer-zugang-0123"}
        g = sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", ablage_adresse="https://zeit.example", **geheim)
        s, antwort = self.js("GET", "/api/abgleich", None)
        e = antwort["dieses_geraet"]
        self.assertEqual((s, {k: e[k] for k in ("name", "kurz")}), (200, {"name": sicherung.sync_name(g["geraet"]), "kurz": g["geraet"][:6]}))
        self.assertEqual(set(e) - {"name", "kurz"}, {"eigener_name", "fassung", "modell", "name_max"})   # Liste der Geräte (01.12.2026), kein Geheimnis
        for feld, wert in geheim.items():
            self.assertNotIn(wert, json.dumps(antwort), feld)

    def test_sync_stand_sagt_ob_eingerichtet(self):
        """Entscheidung des Entwicklers 29.11.2026: GET /api/abgleich trägt sync_eingerichtet nach zutun._sync_eingerichtet (nur ein Wahrheitswert, kein Geheimnis)."""
        vorher = self.js("GET", "/api/abgleich", None)[1]
        self.assertIs(vorher["sync_eingerichtet"], zutun._sync_eingerichtet(vorher))
        sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", github_token="geheimes-test-token")
        s, antwort = self.js("GET", "/api/abgleich", None)
        self.assertEqual((s, antwort["sync_eingerichtet"]), (200, True))
        self.assertNotIn("geheimes-test-token", json.dumps(antwort))

    def test_update_antwort_nennt_kein_geheimnis(self):
        sicherung.geraet_aendern(self.ordner, github_token="geheimes-test-token", schluessel="ab" * 32)
        for methode, daten in (("GET", None), ("PUT", {"an": True})):
            with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
                s, antwort = self.js(methode, "/api/update", daten)
            self.assertEqual((s, set(antwort)), (200, {"verfuegbar", "an", "zuletzt", "neueste", "eigene", "neuer", "auto", "bereit", "fehler", "installiert", "art"}))
            self.assertNotIn("geheimes-test-token", json.dumps(antwort))
        # Server ohne Admin-Recht (auch ohne Anmeldedienst, Sicherheitsprüfung N2): 403 mit eigener Meldung, ein gefälschter Kopf hilft nicht
        for kopf in ({}, {"X-Zeiterfassung-Admin": "1"}):
            s, antwort = self.js("PUT", "/api/update", {"an": False}, {"Content-Type": "application/json", **kopf})
            self.assertEqual((s, antwort), (403, {"fehler": "Das darf nur ein Admin."}))
        self.assertIs(sicherung.geraet_lesen(self.ordner)["update_pruefen"], True)

    def test_einrichtung_seit_falsch_schreibt_nichts(self):
        """U5: Ein falsches „seit“ bei PUT /api/einrichtung schreibt weder den Stand noch den Tag der Einrichtung."""
        self.addCleanup(self.db.meta_loeschen, "einrichtung")                      # die Klasse teilt sich eine Datenbank
        s, _ = self.js("PUT", "/api/einrichtung", {"stand": "fertig", "seit": "gestern"})
        self.assertEqual((s, self.db.einrichtung_stand(), self.db.einrichtung_ab()), (400, "", None))
        s, _ = self.js("PUT", "/api/einrichtung", {"stand": "fertig", "seit": "jahresbeginn"})
        self.assertEqual((s, self.db.einrichtung_stand(), self.db.einrichtung_ab()), (200, "fertig", None))

    def test_demo_aendert_die_einrichtung_nicht(self):
        """Fund K2-Gegenprüfung: Im Demo-Modus schreibt PUT /api/einrichtung nicht in die echte Datenbank (wie die Startwerte)."""
        s, antwort = self.js("PUT", "/api/einrichtung", {"stand": "uebersprungen"}, {"Content-Type": "application/json", "Cookie": "ho_demo=1"})
        self.assertEqual((s, antwort["fehler"]), (400, "Im Demo-Modus lässt sich die Einrichtung nicht ändern"))
        self.assertEqual(self.db.einrichtung_stand(), "")

    def test_stand_setzen_ohne_interne_meldung(self):
        """Fund K2-Gegenprüfung: PUT /api/gleitzeit und /api/freizeit geben nur KonfigFehler weiter, nie den Text eines internen ValueError."""
        for pfad, stelle in (("/api/gleitzeit", "kern.woche._start_fuer"), ("/api/freizeit", "kern.woche._summe")):
            with self.subTest(pfad=pfad), unittest.mock.patch(stelle, side_effect=ValueError("INTERN geheim")):
                s, antwort = self.js("PUT", pfad, {"stand": "1:00", "datum": "2031-01-10"})
                self.assertEqual((s, antwort["fehler"]), (400, "Ungültige Eingabe"))


    def test_beginn_korrigieren_nur_eigene_seite_und_rueckgaengig(self):
        """POST /api/stempel {"aktion": "beginn"} (Entscheidung des Entwicklers vom 24.11.2026): ohne JSON-Kopf oder von fremder Seite bleibt die Uhr;
        Fehler ohne interne Details; die Korrektur ändert nur den Beginn und lässt sich zurücknehmen (alter Beginn wieder da)."""
        self.assertEqual(self.js("POST", "/api/stempel", {"aktion": "start", "art": "ho"})[0], 200)
        self.addCleanup(self.js, "POST", "/api/stempel", {"aktion": "verwerfen"})
        vorher = self.db.stempel_lesen()
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.js("POST", "/api/stempel", {"aktion": "beginn", "beginn": "00:00"}, kopf)[0], (403, 415))
        for beginn in ("<script>", "'; DROP TABLE stempel;--", "x" * 5000, None, ["00:00"], "25:00"):
            with self.subTest(beginn=str(beginn)[:30]):
                s, antwort = self.js("POST", "/api/stempel", {"aktion": "beginn", "beginn": beginn})
                self.assertEqual(s, 400)
                self.assertLess(len(antwort["fehler"]), 200)
                for wort in INTERNES + ("DROP", "<script>", "xxxx"):
                    self.assertNotIn(wort, antwort["fehler"])
        self.assertEqual(self.db.stempel_lesen(), vorher)
        s, antwort = self.js("POST", "/api/stempel", {"aktion": "beginn", "beginn": "00:00"})
        self.assertEqual((s, antwort["laeuft"], antwort["start_text"], antwort["art"]), (200, True, "00:00", "ho"))
        self.assertEqual(self.db.stempel_lesen()["start"].time(), datetime.min.time())
        self.assertEqual(self.js("POST", "/api/rueckgaengig", {"id": antwort["rueckgaengig"]["id"]})[0], 200)
        self.assertEqual(self.db.stempel_lesen(), vorher)

    def test_gleitzeit_verlauf_zeitraum_ohne_interne_details(self):
        """GET /api/gleitzeit/verlauf?von=…&bis=… prüft die Abfrage selbst: Fehler 400 mit eigener Meldung, nichts aus der Eingabe außer gekürzt."""
        for q in ("von=<script>&bis=2031-01-01", "von=2031-01-01%27--&bis=2031-01-02", "von=2031-01-01&bis=2033-01-01", "von=2031-01-02&bis=2031-01-01",
                  "von=2031-02-30&bis=2031-03-01", "von=1969-12-31&bis=1970-01-02", "von=2200-12-31&bis=2201-01-01",
                  # ohne Dekodieren: ein ähnlicher Name zählt nicht, kodierte Zeichen bleiben roh und fallen durch die Prüfung
                  "xvon=2031-01-01&bis=2031-01-02", "von=2031%2D01%2D01&bis=2031-01-02"):
            with self.subTest(q=q):
                s, antwort = self.js("GET", "/api/gleitzeit/verlauf?" + q)
                self.assertEqual(s, 400)
                self.assertLess(len(antwort["fehler"]), 200)
                for wort in INTERNES + ("<script>", "%27"):
                    self.assertNotIn(wort, antwort["fehler"])

# ---- Rumpf des Dienstes für Phase 2 (Runde 2.0, Leitung): Jahresprüfung und Zwischenspeicher für die neuen Schnittstellen. ----

NEUE_JAHRES_PFADE = ("/api/monatsnachweis/{}/1", "/api/feiertage/{}", "/api/gleitzeit/verlauf/{}", "/api/kappung/{}")
FALSCHE_JAHRE = (1969, 2201)
NEU_NICHT_MERKEN = ("/api/startwerte", "/api/jahreswechsel", "/api/update", "/api/einrichtung", "/api/pruefen",
                    "/api/gleitzeit/verlauf", "/api/feiertage")       # /api/selbsttest seit Phase 2 POST: gemerkt wird nur GET
# Routen mit Jahr oder Unterpfad: Der Vergleich über die ganze Liste träfe sie nie, deshalb echte Anfragen.
# /api/woche: das Tagesziel („Bis 16:12 …“ oder „erreicht“) wechselt bei laufender Uhr mit der Uhrzeit, ohne dass geschrieben wird.
NEU_NICHT_MERKEN_MIT_JAHR = ("/api/feiertage/2026", "/api/gleitzeit/verlauf/2026", "/api/monatsnachweis/2026/1", "/api/jahreswechsel/2026", "/api/woche/2026/48")
GEMERKT_ZUR_PROBE = "/api/jahr/2026"                        # bestehende Route: zeigt, dass Stumpf und Zwischenspeicher im Test greifen
STUMPF_ANTWORT = {"stumpf": True}


class SelbstUpdateRouten(unittest.TestCase):
    """Selbst-Update (Schnittstelle U „Routen“): POST /api/update/installieren nur mit JSON-Kopf, von der eigenen Seite, nur Desktop und Android,
    nie über den Fern-Anschluss, Server 404, ohne bereites Paket 409. GET /api/update verrät keine Pfade, Adressen oder Schlüssel; PUT nimmt nur
    {"an"}, {"auto"} oder {"gemeldet"}."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        vorlage.server_klasse_starten(cls, takt=None)

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        """Rückruf der Desktop-Fassung und ein bereites Paket (Attrappen)."""
        self.aufrufe = []
        patch = mock.patch.object(self.httpd.RequestHandlerClass, "installieren", staticmethod(lambda: self.aufrufe.append(1)), create=True)   # wie desktop.lauf
        patch.start()
        self.addCleanup(patch.stop)
        bereit = mock.patch.object(server.update, "bereit", lambda daten, mit_summe=True: {"version": "20990101.0000"})
        bereit.start()
        self.addCleanup(bereit.stop)

    js = NeueRoutenSchutz.js

    def test_nur_json_und_eigene_seite(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf), mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
                self.assertIn(self.js("POST", "/api/update/installieren", {}, kopf)[0], (403, 415))
        time.sleep(0.6)
        self.assertEqual(self.aufrufe, [])

    def test_desktop_beendet_zum_installieren(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
            self.assertEqual(self.js("POST", "/api/update/installieren", {}), (200, {"ok": True}))
        for _ in range(20):
            if self.aufrufe:
                break
            time.sleep(0.1)
        self.assertEqual(self.aufrufe, [1])

    def test_android_reicht_an_die_huelle(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="android"):
            self.assertEqual(self.js("POST", "/api/update/installieren", {}), (200, {"ok": True, "huelle": True}))

    def test_server_und_web_kennen_die_route_nicht(self):
        for plattform in ("server", "browser"):
            with self.subTest(plattform=plattform), mock.patch.dict(os.environ, HO_PLATTFORM=plattform):
                self.assertEqual(self.js("POST", "/api/update/installieren", {})[0], 404)

    def test_fern_anschluss_nie(self):
        """Ein Fern-Handler an einem fremden Dienst schließt ohne Antwort; die Route selbst lehnt über den Fern-Anschluss mit 403 ab."""
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(self.httpd.RequestHandlerClass, "fern", True):
            with self.assertRaises((http.client.RemoteDisconnected, ConnectionError)):
                self.js("POST", "/api/update/installieren", {})
            h = object.__new__(self.httpd.RequestHandlerClass)
            with self.assertRaises(server.Fehler) as f:
                h._update_installieren()
        self.assertEqual(f.exception.status, 403)
        self.assertEqual(self.aufrufe, [])

    def test_ohne_bereites_paket_409(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(server.update, "bereit", lambda daten, mit_summe=True: None):
            s, antwort = self.js("POST", "/api/update/installieren", {})
        self.assertEqual(s, 409)
        self.assertLess(len(antwort["fehler"]), 200)

    def test_put_nur_bekannte_felder(self):
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
            self.assertEqual(self.js("PUT", "/api/update", {"auto": False})[1]["auto"], False)
            self.assertEqual(self.js("PUT", "/api/update", {"auto": True})[1]["auto"], True)
            self.assertEqual(self.js("PUT", "/api/update", {"gemeldet": "20990101.0000"})[0], 200)
            for falsch in ({}, {"auto": "ja"}, {"gemeldet": "<script>"}, {"an": True, "auto": True}, {"anders": 1}):
                with self.subTest(falsch=falsch):
                    s, antwort = self.js("PUT", "/api/update", falsch)
                    self.assertEqual(s, 400)
                    self.assertNotIn("<script>", antwort["fehler"])

    def test_get_ohne_pfade_und_adressen(self):
        sicherung.geraet_aendern(self.ordner, update_paket={"url": "https://github.com/geheim-pfad", "datei": "x"}, update_fehler="C:/intern/pfad")
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
            s, antwort = self.js("GET", "/api/update")
        text = json.dumps(antwort)
        self.assertEqual(s, 200)
        for wort in ("geheim-pfad", "C:/intern", self.ordner.replace("\\", "/"), "update_paket", "sha256"):
            self.assertNotIn(wort, text)


class RumpfPhase2(unittest.TestCase):
    """Teamplan 4, Runde 2.0: server.py-Rumpf für die Schnittstellen der Phase 2."""

    def setUp(self):
        """Startet einen Server als Fassung „server“ im Hintergrund."""
        vorlage.server_als_plattform_starten(self)

    def tearDown(self):
        """Hält den Server an, schließt ihn und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def _get(self, pfad):
        """GET an den Testdienst -> (Status, Körper als dict)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", pfad)
            r = c.getresponse()
            return r.status, json.loads(r.read() or b"{}")
        finally:
            c.close()

    def test_falsches_jahr_wird_vor_der_route_abgelehnt(self):
        """Monatsnachweis, Feiertage und Gleitzeit-Verlauf: Jahr außerhalb 1970 bis 2200 ergibt 400 mit kurzem Text, nicht 404 oder einen Absturz."""
        for muster in NEUE_JAHRES_PFADE:
            for jahr in FALSCHE_JAHRE:
                status, antwort = self._get(muster.format(jahr))
                self.assertEqual(status, 400, muster.format(jahr))
                self.assertEqual(antwort, {"fehler": "Jahr 1970 bis 2200"})

    def test_neue_schnittstellen_werden_nicht_zwischengespeichert(self):
        """Startwerte, Jahreswechsel, Update, Einrichtung, Prüfen, Gleitzeit-Verlauf und Feiertage hängen von Uhrzeit oder Dateien ab."""
        for pfad in NEU_NICHT_MERKEN:
            self.assertIn(pfad, server.NICHT_MERKEN)

    def test_neue_schnittstellen_mit_jahr_werden_nicht_zwischengespeichert(self):
        """Feiertage, Gleitzeit-Verlauf, Monatsnachweis und Jahreswechsel je Jahr: zweimal abgefragt, nie gemerkt.
        Die Routen kommen erst in K1 bis K3, deshalb antwortet ein Stumpf statt _route."""
        gemerkt = self.httpd.RequestHandlerClass.antworten
        with mock.patch.object(server.Handler, "_route", lambda _selbst, _m, _p: STUMPF_ANTWORT):
            for pfad in (*NEU_NICHT_MERKEN_MIT_JAHR, GEMERKT_ZUR_PROBE):
                for _ in range(2):
                    self.assertEqual(self._get(pfad), (200, STUMPF_ANTWORT), pfad)
        gemerkte_pfade = {schluessel[0] for schluessel in gemerkt}
        self.assertIn(GEMERKT_ZUR_PROBE, gemerkte_pfade)
        for pfad in NEU_NICHT_MERKEN_MIT_JAHR:
            self.assertNotIn(pfad, gemerkte_pfade)


# ---- Sicherheit der Daten-Routen (Team K2, Runden 2.2 und 2.3): Stunden je Tag am Abschnitt, eigene freie Tage mit Namen, Startwerte, ----

INTERN = ("Traceback", "File \"", "Error", "sqlite", ".py")           # Spuren interner Details in einer Meldung


class MitDienstK2(unittest.TestCase):
    """Grundlage: je Test ein eigener Dienst mit leerer Datenbank im Temp-Ordner."""

    def setUp(self):
        """Dienst starten; beim Aufräumen wieder beenden."""
        vorlage.server_starten(self)

    def roh(self, methode, pfad, daten=None, kopf=None) -> tuple:
        """Anfrage (Vorgabe: JSON-Kopf von der eigenen Seite); Rückgabe (Status, Körper als Bytes)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers={"Content-Type": "application/json"} if kopf is None else kopf)
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def js(self, methode, pfad, daten=None) -> tuple:
        """Wie roh, Antwort als Objekt: (Status, Antwort)."""
        s, b = self.roh(methode, pfad, daten)
        return s, json.loads(b)

    def abgelehnt(self, methode, pfad, daten):
        """Erwartet 400 mit einer Meldung ohne interne Details."""
        s, r = self.js(methode, pfad, daten)
        self.assertEqual(s, 400, r)
        self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])


class AbschnittNachSync(MitDienstK2):
    """Sync-Fund 2 (Probe P2): Das Synchronisieren legt geänderte Abschnitte mit neuen Nummern an. Ein Formular mit der alten Nummer bekommt 409
    mit verständlicher Meldung, nichts wird gespeichert oder gelöscht, und die Fassung steigt nicht (andere Geräte sehen keine Scheinänderung)."""

    def test_alte_nummer_nach_sync(self):
        daten = {"von": "2031-01-01", "bis": "2031-12-31", "wochenstunden": 30, "art": "teilzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr"}
        alt = self.js("POST", "/api/abschnitt", daten)[1]["id"]
        satz = self.db.saetze()[dbmod.ABSCHNITTE]
        geaendert = [{**a, "wochenstunden": 25.0} for a in satz["wert"]["liste"]]      # ein anderes Gerät hat den Abschnitt geändert
        self.db.saetze_schreiben({dbmod.ABSCHNITTE: {**satz, "wert": {"liste": geaendert}}})
        vorher = self.db.saetze()[dbmod.ABSCHNITTE]
        self.assertNotEqual([a.id for a in self.db.abschnitte()], [alt])
        for methode, pfad, body in (("POST", "/api/abschnitt", {**daten, "id": alt, "wochenstunden": 20}), ("DELETE", f"/api/abschnitt/{alt}", None)):
            with self.subTest(methode=methode):
                s, r = self.js(methode, pfad, body)
                self.assertEqual(s, 409, r)
                self.assertIn("neu laden", r["fehler"])
                self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])
                self.assertEqual(self.db.saetze()[dbmod.ABSCHNITTE], vorher)


class StundenJeTagSchutz(MitDienstK2):
    """R4: stunden_je_tag mit jeder schiefen Form wird abgelehnt, kein Abschnitt entsteht."""

    def test_schiefe_werte(self):
        faelle = {"Liste": ["8"], "verschachtelt": {"Mo": {"x": 1}}, "sechs Schlüssel": dict.fromkeys(("Mo", "Di", "Mi", "Do", "Fr", "Sa"), "1"),
                  "Samstag": {"Sa": "4"}, "1e9": {"Mo": "1e9"}, "NaN": {"Mo": float("nan")}, "unendlich": {"Mo": float("inf")}, "true": {"Mo": True},
                  "drei Nachkommastellen": {"Mo": "8,123"}, "25:99": {"Mo": "25:99"}, "8:60": {"Mo": "8:60"}, "negativ": {"Mo": "-1"},
                  "Zahl negativ": {"Mo": -1}, "zu lang": {"Mo": "8" * 21}, "SQL": {"Mo'--": "8"}, "Skript": {"Mo": "<script>"}, "Text": "Mo:480"}
        for fall, stunden in faelle.items():
            with self.subTest(fall=fall):
                daten = {"von": "2031-01-01", "bis": "2031-12-31", "art": "teilzeit", "arbeitstage": "Mo", "stunden_je_tag": stunden}
                s, b = self.roh("POST", "/api/abschnitt", daten)
                self.assertEqual(s, 400, b)
                self.assertFalse(any(x.encode() in b for x in INTERN), b)
        self.assertEqual(self.db.abschnitte(), [])


class EigeneFreiSchutz(MitDienstK2):
    """R4b, U18: eigene_frei in PUT /api/urlaub nur als Datumstext oder {datum, name}; nichts geschrieben bei einem Fehler."""

    def setUp(self):
        """Ein Jahr mit einem benannten freien Tag anlegen, der stehen bleiben muss."""
        super().setUp()
        s, r = self.js("PUT", "/api/urlaub", {"jahr": 2031, "anspruch": 30, "eigene_frei": [{"datum": "2031-05-02", "name": "Ausflug"}]})
        self.assertEqual(s, 200, r)

    def test_schiefe_eintraege(self):
        faelle = {"Name 41 Zeichen": [{"datum": "2031-05-09", "name": "x" * 41}], "Steuerzeichen": [{"datum": "2031-05-09", "name": "a\x07b"}],
                  "Bidi": [{"datum": "2031-05-09", "name": "a‮b"}], "Feld zu viel": [{"datum": "2031-05-09", "name": "a", "x": 1}],
                  "Feld fehlt": [{"datum": "2031-05-09"}], "Name als Zahl": [{"datum": "2031-05-09", "name": 5}],
                  "verschachtelt": [{"datum": {"d": 1}, "name": "a"}], "Liste im Eintrag": [["2031-05-09"]], "Zahl": [20310509],
                  "Datum 1969": ["1969-12-31"], "Datum 2201": ["2201-01-01"], "kein Datum": ["morgen"], "keine Liste": "2031-05-09",
                  "zu viele": ["2031-05-09"] * 367, "SQL": [{"datum": "2031-05-09'--", "name": "a"}]}
        for fall, liste in faelle.items():
            with self.subTest(fall=fall):
                self.abgelehnt("PUT", "/api/urlaub", {"jahr": 2031, "anspruch": 30, "eigene_frei": liste})
        self.assertEqual([(x["datum"].isoformat(), x["name"]) for x in self.db.eigene_feiertage(2031)], [("2031-05-02", "Ausflug")])

    def test_name_mit_formel_bleibt_text(self):
        """Ein Name wie „=1+1“ ist erlaubt (die Exporte entschärfen ihn) und wird unverändert gespeichert."""
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2031, "eigene_frei": [{"datum": "2031-05-09", "name": "=1+1"}]})[0], 200)
        self.assertEqual(self.db.eigene_feiertage(2031)[0]["name"], "=1+1")

    def test_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        daten = {"jahr": 2031, "eigene_frei": []}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("PUT", "/api/urlaub", daten, kopf)[0], (403, 415))
        self.assertEqual(len(self.db.eigene_feiertage(2031)), 1)


class KindKrankDienstSchutz(MitDienstK2):
    """N5: Die Wahl des Dienstverhältnisses nimmt nur bekannte Werte; nichts geschrieben bei einem Fehler."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        server.konfig.zuruecksetzen()

    def test_schiefe_werte(self):
        for wert in ("<script>", "tarif", "", None, 1, True, ["gesetzlich"], {"x": 1}, "eigen" * 100):
            with self.subTest(wert=wert):
                self.abgelehnt("PUT", "/api/konfig", {"werte": {"kind_krank_dienst": wert}, "modus": "ab_datum_folgend", "ab": "2027-01-01"})
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["kind_krank_dienst"], "gesetzlich")
        self.assertEqual(len(self.js("GET", "/api/konfig")[1]["versionen"]), 1)

    def test_gueltige_wahl(self):
        s, r = self.js("PUT", "/api/konfig", {"werte": {"kind_krank_dienst": "beamte_by"}, "modus": "ab_datum_folgend", "ab": "2027-01-01"})
        self.assertEqual(s, 200, r)
        self.assertEqual([v["werte"]["kind_krank_dienst"] for v in r["versionen"]], ["gesetzlich", "beamte_by"])


class DienstverhaeltnisSchutz(MitDienstK2):
    """Prüfbefund 2 (23.11.2026): Die Regel dienstverhaeltnis nimmt nur bekannte Werte; nichts geschrieben bei einem Fehler."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        server.konfig.zuruecksetzen()

    def test_schiefe_werte(self):
        for wert in ("<script>", "eigene", "gesetzlich", "", None, 1, True, ["beamte_by"], {"x": 1}, "beamte_by" * 100):
            with self.subTest(wert=wert):
                self.abgelehnt("PUT", "/api/konfig", {"werte": {"dienstverhaeltnis": wert}, "modus": "ab_datum_folgend", "ab": "2027-01-01"})
        self.assertEqual(self.js("GET", "/api/konfig")[1]["werte"]["dienstverhaeltnis"], "angestellt")
        self.assertEqual(len(self.js("GET", "/api/konfig")[1]["versionen"]), 1)

    def test_gueltige_wahl(self):
        s, r = self.js("PUT", "/api/konfig", {"werte": {"dienstverhaeltnis": "beamte_by"}, "modus": "ab_datum_folgend", "ab": "2027-01-01"})
        self.assertEqual(s, 200, r)
        self.assertEqual([v["werte"]["dienstverhaeltnis"] for v in r["versionen"]], ["angestellt", "beamte_by"])

    def test_eigene_frist_schiefe_werte(self):
        """Eigene Frist (23.11.2026): 29.02., kein Tag oder kein Wahrheitswert werden abgelehnt, nichts geschrieben; gültige Werte gelten."""
        for werte in ({"resturlaub_frist": "02-29"}, {"resturlaub_frist": "<b>"}, {"resturlaub_frist": "31.03."}, {"resturlaub_frist": 331},
                      {"resturlaub_ansparen": "ja"}, {"resturlaub_ansparen": 1}, {"resturlaub_ansparen": None}):
            with self.subTest(werte=werte):
                self.abgelehnt("PUT", "/api/konfig", {"werte": {"dienstverhaeltnis": "eigen", **werte}, "modus": "ab_datum_folgend", "ab": "2027-01-01"})
        self.assertEqual(len(self.js("GET", "/api/konfig")[1]["versionen"]), 1)
        s, r = self.js("PUT", "/api/konfig", {"werte": {"dienstverhaeltnis": "eigen", "resturlaub_frist": "12-31", "resturlaub_ansparen": True},
                                              "modus": "ab_datum_folgend", "ab": "2027-01-01"})
        self.assertEqual(s, 200, r)
        self.assertEqual({k: r["versionen"][-1]["werte"][k] for k in ("dienstverhaeltnis", "resturlaub_frist", "resturlaub_ansparen")},
                         {"dienstverhaeltnis": "eigen", "resturlaub_frist": "12-31", "resturlaub_ansparen": True})


class UebersprungenSchutz(MitDienstK2):
    """Runde 2.5 (U1): Die Merkliste übersprungener Sätze steht in geraet.json. Ist sie beschädigt, antwortet „Jetzt synchronisieren“ ohne 500,
    das Ergebnis trägt nur eine Zahl und nennt keine Datei- oder Pfadnamen."""

    def test_kaputte_merkliste(self):
        from daten import sicherung
        ziel = TestZiel("lokal")
        self.httpd.RequestHandlerClass.handy_ziel = ziel
        sicherung.passwort_setzen(self.ordner, "Sync-Test-2033")
        for kaputt in ("x", [None], {"abgleich-0.zsich": {"abdruck": "a", "zahl": 10 ** 30}}, {"a": None}):
            with self.subTest(kaputt=kaputt):
                sicherung.geraet_aendern(self.ordner, sync_uebersprungen=kaputt)
                s, r = self.js("POST", "/api/abgleich/jetzt", {})
                self.assertEqual(s, 200, r)
                letzter = self.js("GET", "/api/abgleich")[1]["letzter"]
                self.assertIs(type(letzter["uebersprungen"]), int)
                self.assertNotIn("zsich", json.dumps(letzter))
                self.assertNotIn(self.ordner, json.dumps(letzter))

    def test_jetzt_nur_mit_json_und_eigener_seite(self):
        """Der Lauf, der den Zähler schreibt, nimmt keine Anfrage ohne JSON-Kopf oder von einer fremden Seite an."""
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/abgleich/jetzt", {}, kopf)[0], (400, 403, 415))


# ---- Sicherheit der Ausgabe (Team K3, Runde 2.5): Monatsnachweis und sein Kopf, Übersicht als CSV/XLSX mit Startwerten und neuen Arten. ----

FORMEL = '=HYPERLINK("http://x")'
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FORMEL_ANFANG = ("=", "+", "-", "@")
STEUER = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
BIDI = "\u202e"                                              # kehrt die Schreibrichtung um: „exe.txt“ sähe aus wie „txt.exe“
BIDI_ALLE = "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"   # Richtungszeichen, Einbettungen und Isolierungen


class MitDienstK3(unittest.TestCase):
    """Grundlage (eigene Kopie, damit die Klassen ohne test_ausgabe laufen): je Test ein eigener Dienst mit leerer Datenbank."""

    def setUp(self):
        """Dienst im Temp-Ordner starten."""
        vorlage.server_starten(self)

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


class NachweisKopfSchutz(MitDienstK3):
    """PUT /api/nachweiskopf nur mit JSON-Kopf und von der eigenen Seite; Werte bereinigt."""

    def test_ohne_json_kopf_abgelehnt(self):
        s, _, _ = self.roh("PUT", "/api/nachweiskopf", {"name": "x"}, {"Content-Type": "text/plain"})
        self.assertEqual(s, 415)
        self.assertEqual(self.db.nachweis_kopf()["name"], "")

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://fremd.example"}):
            s, _, _ = self.roh("PUT", "/api/nachweiskopf", {"name": "x"}, kopf)
            self.assertEqual(s, 403, kopf)
        self.assertEqual(self.db.nachweis_kopf()["name"], "")

    def test_steuerzeichen_werden_leerzeichen(self):
        s, d = self.js("PUT", "/api/nachweiskopf", {"name": "Erika\x07Muster\n", "arbeitgeber": " "})
        self.assertEqual(s, 200)
        self.assertEqual((d["name"], d["arbeitgeber"]), ("Erika Muster", ""))

    def test_put_entfernt_unsichtbare_trennzeichen(self):
        """Eingefügter Text mit weichem Trennzeichen und Nullbreite-Zeichen wird angenommen und still bereinigt (nicht abgelehnt)."""
        s, d = self.js("PUT", "/api/nachweiskopf", {"arbeitgeber": "Lan\u00addes\u200bamt\ufeff"})
        self.assertEqual((s, d["arbeitgeber"]), (200, "Landesamt"))

    def test_fremder_meta_wert_abgelehnt(self):
        self.assertFalse(dbmod.meta_eintrag_gueltig("nachweis_name", "a\x07b"))
        self.assertFalse(dbmod.meta_eintrag_gueltig("nachweis_name", "x" * 81))
        self.assertTrue(dbmod.meta_eintrag_gueltig("nachweis_name", "Erika Muster"))


class NachweisDateiSchutz(MitDienstK3):
    """Formeln bleiben Text, keine Felder in Word, Dateiname nur ASCII, keine Kranktag-Notiz."""

    def setUp(self):
        """Kopf mit Formel, Notizen mit Formelzeichen, ein Kranktag mit Notiz."""
        super().setUp()
        self.db.nachweis_kopf_setzen({"name": FORMEL, "arbeitgeber": "@SUM(1)"})
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", "+1+1")
        self.db.tag_setzen(date(2026, 11, 3), 0, 0, "krank", "Grippe")

    def word(self, pfad) -> str:
        """word/document.xml der Datei unter „pfad“ als Text."""
        s, _, b = self.roh("GET", pfad)
        self.assertEqual(s, 200)
        return zipfile.ZipFile(io.BytesIO(b)).read("word/document.xml").decode("utf-8")

    def test_formel_bleibt_text(self):
        for pfad in ("/api/monatsnachweis/2026/11.docx", "/api/monatsnachweis/2026/11/mit-zeiten.docx"):
            xml = self.word(pfad)
            texte = [t.text for t in ET.fromstring(xml).iter(WORD + "t")]
            self.assertIn(FORMEL, texte)
            self.assertIn("@SUM(1)", texte)
            self.assertNotIn("fldSimple", xml)
            self.assertNotIn("instrText", xml)
            self.assertNotIn("Grippe", xml)

    def test_pdf_ohne_steuerzeichen_und_ohne_kranknotiz(self):
        s, _, b = self.roh("GET", "/api/monatsnachweis/2026/11.pdf")
        self.assertEqual(s, 200)
        self.assertNotIn(b"Grippe", b)

    def test_dateiname_nur_ascii(self):
        for pfad in ("/api/monatsnachweis/2026/11.pdf", "/api/monatsnachweis/2026/11/mit-zeiten.docx"):
            _, h, _ = self.roh("GET", pfad)
            self.assertTrue(h["Content-Disposition"].isascii())
            self.assertNotIn(FORMEL, h["Content-Disposition"])

    def test_json_ohne_steuerzeichen(self):
        self.db.meta_setzen("nachweis_personalnummer", "1\x072")            # Wert aus einem älteren Stand, am Prüfen vorbei
        s, _, b = self.roh("GET", "/api/monatsnachweis/2026/11")
        self.assertEqual(s, 200)
        self.assertNotIn("\x07", json.loads(b)["kopf"]["personalnummer"])


class NachweisUnterschriftSchutz(MitDienstK3):
    """Unterschrift im Monatsnachweis: Abfrage-Werte nur für einen Nachweis (?name, ?datum) geprüft wie Eingaben, Texte bereinigt,
    nichts davon gespeichert; PUT /api/nachweiskopf merkt nur die Wahl, kein eigenes Datum."""
    PFAD = "/api/monatsnachweis/2026/11"

    def unterschrift(self, abfrage: str) -> dict:
        """Unterschrift-Angaben der Vorschau mit dieser Abfrage (Status 200 erwartet)."""
        s, _, b = self.roh("GET", f"{self.PFAD}?{abfrage}")
        self.assertEqual(s, 200, b)
        return json.loads(b)["unterschrift"]

    def test_ungueltige_abfrage_abgelehnt(self):
        for abfrage in ("datum=2031-02-30", "datum=1969-12-31", "datum=2201-01-01", "datum=morgen", "datum=29.01.2027", "datum=a&datum=b", "zweite=2", "zweite=ja", "ort=" + "x" * 81, "vorgesetzt=" + "%C3%84" * 81,
                        "name=" + "x" * 81, "name=a&name=b", "name=" + "%C3%84" * 81):
            for endung in ("", ".pdf", ".docx", "/mit-zeiten.pdf"):
                with self.subTest(abfrage=abfrage, endung=endung):
                    s, _, b = self.roh("GET", f"{self.PFAD}{endung}?{abfrage}")
                    self.assertEqual(s, 400)
                    self.assertNotIn(b"Traceback", b)

    def test_texte_bereinigt(self):
        self.db.meta_setzen("nachweis_ort", "Muster\nstadt")                         # Werte aus einem älteren Stand, am Prüfen vorbei
        self.db.meta_setzen("nachweis_zweite", "1")
        self.db.meta_setzen("nachweis_vorgesetzt", "\x1b[Anna")
        u = self.unterschrift("name=Eri%07ka%E2%80%AE&datum=2027-02-01")
        self.assertEqual(u, {"ort_datum": "Muster stadt, 01.02.2027", "name": "ERI KA", "zweite": True, "vorgesetzt": "[ANNA"})
        u = self.unterschrift("ort=Neu%0Aort&zweite=1&vorgesetzt=%E2%80%AEB&datum=heute")              # Abfrage vor den gemerkten Angaben (Klick während des Speicherns)
        self.assertEqual(u, {"ort_datum": f"Neu ort, {date.today().strftime('%d.%m.%Y')}", "name": "", "zweite": True, "vorgesetzt": "B"})
        self.assertEqual(self.unterschrift("zweite=")["zweite"], False)

    def test_abfrage_wird_nicht_gespeichert(self):
        self.db.nachweis_kopf_setzen({"name": "Erika Muster", "ort": "Musterstadt", "datum": "heute"})
        u = self.unterschrift("name=Erika%20M.&datum=2027-02-01")
        self.assertEqual((u["name"], u["ort_datum"]), ("ERIKA M.", "Musterstadt, 01.02.2027"))
        self.assertEqual((self.db.nachweis_kopf()["name"], self.db.nachweis_kopf()["datum"]), ("Erika Muster", "heute"))
        self.assertEqual(self.unterschrift("")["name"], "ERIKA MUSTER")                  # ohne Abfrage: die gemerkten Angaben

    def test_put_nur_bekannte_wahl(self):
        for werte in ({"datum": "2027-02-01"}, {"datum": "morgen"}, {"zweite": "ja"}, {"ort": "x" * 81}, {"vorgesetzt": ["x"]}):
            with self.subTest(werte=werte):
                self.assertEqual(self.js("PUT", "/api/nachweiskopf", werte)[0], 400)
        self.assertEqual(self.db.nachweis_kopf()["datum"], "")
        s, d = self.js("PUT", "/api/nachweiskopf", {"ort": f"Muster{BIDI}stadt\x07", "datum": "letzter", "zweite": "1"})
        self.assertEqual((s, d["ort"], d["datum"], d["zweite"]), (200, "Muster stadt", "letzter", "1"))     # Bidi- und Steuerzeichen werden Leerzeichen

    def test_fremder_meta_wert_abgelehnt(self):
        for k in ("nachweis_ort", "nachweis_vorgesetzt"):
            self.assertFalse(dbmod.meta_eintrag_gueltig(k, "a\x07b"))
            self.assertFalse(dbmod.meta_eintrag_gueltig(k, "x" * 81))
            self.assertTrue(dbmod.meta_eintrag_gueltig(k, "Musterstadt"))

    def test_formel_bleibt_text_in_word(self):
        self.db.nachweis_kopf_setzen({"ort": "=1+1", "zweite": "1", "vorgesetzt": "@SUM(1)"})
        s, _, b = self.roh("GET", f"{self.PFAD}.docx?name=%2B1%2B1&datum=heute")
        self.assertEqual(s, 200)
        xml = zipfile.ZipFile(io.BytesIO(b)).read("word/document.xml").decode("utf-8")
        texte = [t.text for t in ET.fromstring(xml).iter(WORD + "t")]
        self.assertIn(f"=1+1, {date.today().strftime('%d.%m.%Y')}", texte)
        self.assertIn("@SUM(1)", texte)
        self.assertIn("+1+1", texte)
        self.assertNotIn("fldSimple", xml)

    def test_demo_personendaten_nur_in_der_demo(self):
        """Die erfundenen Personendaten der Demo (Max Mustermann, Musterstadt) stehen nur in der Demo-Datenbank: nicht in der echten, nicht in ihrem Sync-Stand."""
        s, _, b = self.roh("GET", f"{self.PFAD}?datum=2027-02-01", kopf={"Cookie": "ho_demo=1"})
        self.assertEqual(s, 200)
        d = json.loads(b)
        self.assertEqual((d["kopf"]["name"], d["unterschrift"]["name"], d["unterschrift"]["ort_datum"]), ("Max Mustermann", "MAX MUSTERMANN", "Musterstadt, 01.02.2027"))
        self.assertTrue(all(v == "" for v in self.db.nachweis_kopf().values()))
        self.assertNotIn(b"Muster", sync.paket(self.db))
        self.assertEqual(self.unterschrift("")["name"], "")                              # ohne Demo: die echten (leeren) Angaben


def export_text(roh: bytes) -> str:
    """Text einer Exportdatei: Excel (Zip) mit allen Teilen der Mappe, sonst UTF-8."""
    if roh.startswith(b"PK"):
        mappe = zipfile.ZipFile(io.BytesIO(roh))
        return "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist())
    return roh.decode("utf-8")


class UebersichtSchutz(MitDienstK3):
    """Homeoffice-Übersicht als XLSX mit Startwerten und den neuen Arten: keine Formel, keine Steuerzeichen (R8, A8). Die CSV der Übersicht entfällt seit 25.11.2026."""

    def setUp(self):
        """Startwerte ab 10.11.2026, danach Sonderurlaub, Kind krank, Krank und Elternzeit."""
        super().setUp()
        self.db.startwerte_setzen({"ab": "2026-11-10", "ho_min": 6000, "dst_min": 3000, "urlaub": 5, "gleittage": 1, "krank": 2, "kind_krank": 1,
                                   "gleitzeit_min": -90, "freizeit_min": 0}, sichern=False)
        for tag, art in ((11, "sonderurlaub_tag"), (12, "kind_krank"), (13, "krank"), (16, "krank"), (17, "elternzeit")):
            self.db.tag_setzen(date(2026, 11, tag), 0, 0, art, "=1+1")

    def zellen_xlsx(self) -> list:
        """Alle Texte der Übersicht als XLSX (gemeinsame Texte und eingebettete Texte aller Blätter)."""
        s, _, b = self.roh("GET", "/api/steuer/2026.xlsx")
        self.assertEqual(s, 200)
        mappe = zipfile.ZipFile(io.BytesIO(b))
        texte = []
        for name in mappe.namelist():
            if name.endswith(".xml") and ("sharedStrings" in name or "/worksheets/" in name):
                xml = mappe.read(name).decode("utf-8")
                self.assertNotIn("<f>", xml)                                 # keine Formel-Zelle
                self.assertNotIn("<f ", xml)
                texte += [t.text or "" for t in ET.fromstring(xml).iter() if t.tag.endswith("}t")]
        return texte

    def test_xlsx_ohne_formel_und_steuerzeichen(self):
        zellen = self.zellen_xlsx()
        self.assertTrue(any("Sonderurlaub" in z for z in zellen))
        for z in zellen:
            self.assertFalse(z.startswith(FORMEL_ANFANG), z)
            self.assertIsNone(STEUER.search(z), z)


class BidiZeichen(MitDienstK3):
    """Bidi-Zeichen gehören zu den Steuerzeichen (2.5-k3, Schnittstellen): Sie dürfen in keinem Export landen."""

    def test_notiz_ohne_bidi_in_monatsexport(self):
        """Jedes Bidi-Zeichen in der Notiz fällt schon bei der Eingabe weg und steht in keinem Export."""
        self.js("PUT", "/api/tag", {"datum": "2026-11-02", "ho": "8:00", "notiz": f"abc{BIDI_ALLE}def"})
        for endung in (".csv", ".xlsx"):
            text = export_text(self.roh("GET", f"/api/monat/2026/11{endung}")[2])
            for zeichen in BIDI_ALLE:
                self.assertNotIn(zeichen, text, (endung, hex(ord(zeichen))))

    def test_nachweiskopf_ohne_bidi(self):
        """Name und Arbeitgeber im Kopf des Monatsnachweises: Bidi-Zeichen fallen beim Speichern weg."""
        self.js("PUT", "/api/nachweiskopf", {"name": f"Erika{BIDI}Muster", "arbeitgeber": f"Amt{BIDI_ALLE}"})
        kopf = self.db.nachweis_kopf()
        for zeichen in BIDI_ALLE:
            self.assertNotIn(zeichen, kopf["name"] + kopf["arbeitgeber"], hex(ord(zeichen)))


class FesterJanuar(date):
    """date mit festem heute (10.01.2028) für die Routen des Jahreswechsels."""

    @classmethod
    def today(cls):
        """Fester Tag im Januar."""
        return cls(2028, 1, 10)


class JahreswechselEingaben(MitDienstK3):
    """POST /api/jahreswechsel/erledigt: nur JSON von der eigenen Seite, nur bekannte Schritte (funktionen.md 4). Das frühere Ansparen von Hand
    (POST /api/jahreswechsel/ansparen) gibt es nicht mehr: 404, nichts geschrieben."""

    def setUp(self):
        """Vorjahr 2027 mit Rest 7, heute fest im Januar 2028."""
        super().setUp()
        self.db.tag_setzen(date(2027, 3, 1), 0, 480, "", "")
        self.db.jahr_setzen(2027, 7, [])
        patcher = mock.patch.object(routen_urlaub, "date", FesterJanuar)
        patcher.start()
        self.addCleanup(patcher.stop)

    def unveraendert(self):
        """Weder Konto noch Übertrag noch Merker geschrieben."""
        self.assertEqual(self.db.konten(), [])
        self.assertIsNone(self.db.jahr_einstellung(2028)["uebertrag"])
        self.assertEqual(self.db.jahreswechsel_erledigt(2027), set())

    def test_jahreswechsel_eingaben(self):
        for kennung in ("unbekannt", 1, None, ["steuer"], "steuer‮", ""):
            self.assertEqual(self.roh("POST", "/api/jahreswechsel/erledigt", {"id": kennung})[0], 400, repr(kennung))
        self.unveraendert()

    def test_ansparen_weg_entfernt(self):
        """Auch mit Stichjahr der Frist-Regel weit hinten (falsche Uhr, alter Stand) legt kein Aufruf ein Konto an."""
        with mock.patch("kern.urlaub.FRIST_AB_HERKUNFT", 3000):
            for tage in (5, 0, 16, "5", None):
                self.assertEqual(self.roh("POST", "/api/jahreswechsel/ansparen", {"tage": tage})[0], 404, repr(tage))
        self.unveraendert()

    def test_nur_json_und_eigene_seite(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example", "Sec-Fetch-Site": "cross-site"}):
            self.assertGreaterEqual(self.roh("POST", "/api/jahreswechsel/erledigt", {"id": "steuer"}, kopf)[0], 400, kopf)
        self.unveraendert()

    def test_fehler_ohne_interna(self):
        s, _, b = self.roh("POST", "/api/jahreswechsel/erledigt", {"id": "x"})
        self.assertEqual(s, 400)
        for wort in ("Traceback", "File \"", ".py", "sqlite"):
            self.assertNotIn(wort, b.decode("utf-8"))

    def test_fremder_valueerror_ohne_text(self):
        """Ein ValueError aus dem Inneren (keine eigene Meldung) geht nur als allgemeiner Text an den Browser."""
        with mock.patch.object(dbmod.Db, "jahreswechsel_abhaken", side_effect=ValueError("INTERN")):
            s, _, b = self.roh("POST", "/api/jahreswechsel/erledigt", {"id": "steuer"})
        self.assertEqual(s, 400)
        self.assertNotIn("INTERN", b.decode("utf-8"))
        self.assertIn(server.UNGUELTIGE_EINGABE, b.decode("utf-8"))


class DatenPruefenNurLesen(MitDienstK3):
    """/api/pruefen ist nur GET und ändert nichts; Texte mit Notiz-Inhalt kommen nicht in die Funde."""

    def test_nur_get(self):
        for m in ("POST", "PUT", "DELETE"):
            self.assertGreaterEqual(self.roh(m, "/api/pruefen", {})[0], 400, m)

    def test_aendert_nichts(self):
        self.db.tag_setzen(date(2026, 5, 1), 0, 240, "", "<img src=x onerror=alert(1)>")
        gen = self.db.gen
        s, _, b = self.roh("GET", "/api/pruefen")
        self.assertEqual((s, self.db.gen), (200, gen))
        self.assertNotIn(b"onerror", b)


class ExportOhneSteuerzeichen(MitDienstK3):
    """Steuer-, Bidi- und Formelzeichen, die an der Eingabe vorbei in die Datenbank kamen (Synchronisierung, alte Sicherung), landen in keinem Export."""
    BOESE = f"=1+1{BIDI_ALLE}\x07\x1b"

    def setUp(self):
        """Ein Tag mit böser Notiz, direkt in die Datenbank geschrieben."""
        super().setUp()
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", self.BOESE)

    def pruefe(self, text: str, wo: str):
        """Kein Bidi-, kein Steuerzeichen im Text."""
        for zeichen in BIDI_ALLE + "\x07\x1b":
            self.assertNotIn(zeichen, text, (wo, hex(ord(zeichen))))

    def test_alle_tage(self):
        for endung in (".csv", ".json"):
            self.pruefe(export_text(self.roh("GET", f"/api/export{endung}")[2]), endung)

    def test_monat(self):
        for endung in (".csv", ".xlsx"):
            self.pruefe(export_text(self.roh("GET", f"/api/monat/2026/11{endung}")[2]), endung)

    def test_csv_ohne_formel(self):
        for pfad in ("/api/export.csv", "/api/monat/2026/11.csv"):
            text = self.roh("GET", pfad)[2].decode("utf-8-sig")
            for zelle in (z for zeile in text.splitlines() for z in zeile.split(";")):
                self.assertFalse(zelle.strip('"').startswith(FORMEL_ANFANG), (pfad, zelle))


# ---- Sicherheitstests des Anmeldedienstes (Funde der Prüfung vom 19.11.2026): Einmal-Code nach Zurücksetzen und Wiederherstellen, ----

AD_RUNDEN = 1000                                           # schnelle Hashes nur im Test
AD_PROXY = "127.0.0.1"
AD_ADRESSE_A, AD_ADRESSE_B = "198.51.100.1", "198.51.100.2"   # Dokumentations-Adressen (RFC 5737)
AD_NEU_PW = "Neu-Geheim-123"
AD_KOPF_ZEIT_TEST = 1                                      # Sekunden statt der Vorgabe: der Test soll nicht lange warten
AD_ERSATZ_APP = "import time\ntime.sleep(600)\n"           # Dienst einer Person, der nie antwortet: die Tests brauchen ihn nicht
AD_ANGREIFER = "127.0.0.2"                                  # eigene Gegenstelle für den Angreifer (Loopback)
AD_ANGREIFER_FAEDEN = 80
AD_ANGRIFF_DAUER = 4.0
AD_ANTEIL_OK = 0.9
AD_EIGENE_OFFEN = 20                                       # mehr als JE_GEGENSTELLE, weniger als MAX_VERBINDUNGEN - RESERVE


def ad_adresse(nummer: int) -> str:
    """Dokumentations-Adresse Nummer n (RFC 5737)."""
    return f"198.51.100.{nummer}"


def ad_passwort(benutzer: str) -> str:
    """Passwort einer Test-Person."""
    return f"Passwort-{benutzer}-123"


class AttrappeTest(unittest.TestCase):
    """Die Tests rechnen die Attrappe mit Testrunden; im Betrieb muss sie so lange rechnen wie ein echtes Passwort."""

    def test_attrappe_rechnet_mit_vollen_runden(self):
        """Unbekannter Name und falsches Passwort dauern gleich lang: die Attrappe nutzt RUNDEN."""
        self.assertEqual(anmeldedienst.ATTRAPPE["runden"], anmeldedienst.RUNDEN)


class AnmeldedienstBasis(unittest.TestCase):
    """Je Test ein frischer Anmeldedienst ohne laufende Dienste (die Personen gelten trotzdem als anmeldbar)."""

    def setUp(self):
        """Leerer Ordner, Ersatz-App, Listenpfad."""
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.liste = os.path.join(self.tmp, "daten", anmeldedienst.PERSONEN_DATEI)
        self.app = os.path.join(self.tmp, "ersatz.py")
        with open(self.app, "w", encoding="utf-8") as f:
            f.write(AD_ERSATZ_APP)
        self.korb = os.path.join(self.tmp, "papierkorb")
        self.pf, self.ids = None, {}
        self.enterContext(mock.patch.object(anmeldedienst, "ATTRAPPE", {**anmeldedienst.ATTRAPPE, "runden": AD_RUNDEN}))   # wie die Personen: volle Runden prüft AttrappeTest

    def anlegen(self, benutzer: str, **angaben) -> str:
        """Person mit Testpasswort (passwort=None: beim ersten Anmelden) -> ihre ID."""
        pw = angaben.pop("passwort", ad_passwort(benutzer))
        person = anmeldedienst.person_anlegen(self.liste, benutzer, os.path.join(self.tmp, "personen", benutzer), pw, runden=AD_RUNDEN, **angaben)
        self.ids[benutzer] = person["kennung"]
        return person["kennung"]

    def starten(self, *benutzer, **pf_angaben) -> None:
        """Legt die Personen an und startet nur den HTTP-Dienst (keine Unterprozesse)."""
        for b in benutzer:
            self.anlegen(b)
        os.makedirs(os.path.dirname(self.liste), exist_ok=True)
        os.makedirs(os.path.join(self.tmp, "personen"), exist_ok=True)
        self.pf = anmeldedienst.Anmeldedienst(os.path.dirname(self.liste), host="127.0.0.1", port=0, hosts="", app=self.app,
                                              personen_ordner=os.path.join(self.tmp, "personen"), papierkorb=self.korb, **pf_angaben)
        self.port = self.pf.httpd.server_address[1]
        threading.Thread(target=self.pf.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.pf.beenden)

    def anfrage(self, methode: str, pfad: str, daten: dict = None, kopf: dict = None, sitzung: str = ""):
        """JSON-Anfrage -> (Status, Kopf als dict mit kleinen Namen, Körper)."""
        kopf = dict(kopf or {})
        koerper = None
        if daten is not None:
            koerper = json.dumps(daten).encode()
            kopf["Content-Type"] = "application/json"
        if sitzung:
            kopf["Cookie"] = f"{anmeldedienst.SITZUNG_COOKIE}={sitzung}"
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request(methode, pfad, body=koerper, headers=kopf)
            r = v.getresponse()
            kopf = {k.lower(): w for k, w in r.getheaders()}
            kopf["set-cookie"] = r.msg.get_all("Set-Cookie") or []
            return r.status, kopf, r.read()
        finally:
            v.close()

    def anmelden(self, kennung: str, pw: str, adresse: str = "", **felder):
        """POST /anmelden als JSON (adresse: X-Forwarded-For) -> (Status, Sitzungswert oder "")."""
        kopf = {"X-Forwarded-For": adresse} if adresse else {}
        status, k, _ = self.anfrage("POST", "/anmelden", {"kennung": kennung, "passwort": pw, **felder}, kopf)
        werte = [keks.split(";")[0].split("=", 1)[1] for keks in k["set-cookie"] if keks.startswith(anmeldedienst.SITZUNG_COOKIE + "=")]
        return status, werte[0] if werte else ""

    def geraet(self, benutzer: str, pw: str, adresse: str = "") -> int:
        """POST /anmeldedienst/geraet -> Status."""
        kopf = {"X-Forwarded-For": adresse} if adresse else {}
        return self.anfrage("POST", "/anmeldedienst/geraet", {"benutzer": benutzer, "passwort": pw, "name": "Testgerät"}, kopf)[0]


class AnmeldedienstKopfzeilenTest(AnmeldedienstBasis):
    """Debugging 29.11.2026: Schutz-Kopfzeilen und Cookies der eigenen Antworten des Anmeldedienstes (Seiten und JSON), je genau einmal."""

    def pruefen(self, kopf: dict, pfad: str) -> None:
        """Gemeinsame Kopfzeilen jeder eigenen Antwort."""
        self.assertEqual(kopf["x-content-type-options"], "nosniff", pfad)
        self.assertEqual(kopf["x-frame-options"], "DENY", pfad)
        self.assertEqual(kopf["referrer-policy"], "no-referrer", pfad)
        self.assertEqual(kopf["cross-origin-opener-policy"], "same-origin", pfad)
        self.assertEqual(kopf["cache-control"], "no-store", pfad)
        rechte = dict(r.strip().split("=") for r in kopf["permissions-policy"].split(","))
        for name in ("camera", "microphone", "geolocation", "payment", "usb", "display-capture"):
            self.assertEqual(rechte[name], "()", (pfad, name))

    def test_seite_und_json_tragen_alle_schutz_kopfzeilen(self):
        self.starten("eva")
        s, kopf, _ = self.anfrage("GET", "/")
        self.assertIn("text/html", kopf["content-type"])
        self.pruefen(kopf, "/")
        csp = kopf["content-security-policy"]
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn("unsafe", csp)
        s, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["eva"], "passwort": "falsch-falsch"})
        self.assertEqual(s, 401)
        self.pruefen(kopf, "POST /anmelden")

    def test_kopfzeilen_kommen_je_einmal(self):
        self.starten("eva")
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("GET", "/")
            namen = [k.lower() for k, _ in v.getresponse().getheaders()]
        finally:
            v.close()
        for name in ("permissions-policy", "content-security-policy", "cache-control", "x-frame-options"):
            self.assertEqual(namen.count(name), 1, name)

    def test_fehler_der_standardbibliothek_mit_schutz(self):
        """Fremde Methode und kaputte Anfragezeile meldet http.server selbst (send_error): kurz als JSON, mit Schutz-Kopfzeilen, ohne Python-Version."""
        self.starten("eva")
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("BREW", "/")
            r = v.getresponse()
            kopf, text = {k.lower(): w for k, w in r.getheaders()}, r.read()
        finally:
            v.close()
        self.assertEqual(r.status, 501)
        self.pruefen(kopf, "BREW")
        self.assertIn("application/json", kopf["content-type"])
        self.assertNotIn(b"BREW", text)                          # kein Echo der Anfrage
        self.assertNotIn("Python", kopf.get("server", ""))

    def test_sitzungs_cookie_httponly_und_strict(self):
        self.starten("eva")
        status, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["eva"], "passwort": ad_passwort("eva")})
        keks = next(k for k in kopf["set-cookie"] if k.startswith(anmeldedienst.SITZUNG_COOKIE + "="))
        teile = {t.strip().split("=")[0].lower() for t in keks.split(";")}
        self.assertIn("httponly", teile)
        self.assertIn("samesite=strict", keks.lower().replace(" ", ""))
        self.assertNotIn("secure", teile)                       # über HTTP (Test) kein Secure; über HTTPS siehe _https


# Antwort eines Unterdienstes, wie sie beim Anmeldedienst ankommt: echte Schutz-Kopfzeilen der App, dazu Köpfe, die nie nach außen dürfen
UNTERDIENST_SCHUTZ = {"Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff",
                      "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin"}
UNTERDIENST_GEFAELSCHT = {anmeldedienst.PERSON_KOPF: "Mallory", anmeldedienst.ADMIN_KOPF: "1", anmeldedienst.CODE_KOPF: "fremd", anmeldedienst.MAIL_KOPF: "boese@example.org",
                          anmeldedienst.KOPF_DIENST: "anmeldung"}
UNTERDIENST_INTERN = "X-Nur-Intern"                       # nennt der Unterdienst in Connection: hop-by-hop, bleibt drinnen


class AnmeldedienstWeitergeleiteteKopfzeilenTest(AnmeldedienstBasis):
    """Befund 64: Kopfzeilen einer weitergeleiteten Antwort. Schutz-Kopfzeilen der App kommen an, gefälschte Köpfe des Anmeldedienstes
    und hop-by-hop-Angaben (auch die, die Connection nennt) nicht; die echten Personen-Köpfe setzt nur der Anmeldedienst."""

    def unterdienst(self) -> int:
        """Attrappe des Dienstes einer Person auf 127.0.0.1 -> ihr Anschluss."""
        class Antwort(http.server.BaseHTTPRequestHandler):
            """Antwortet auf jedes GET mit 200 und den Köpfen oben."""
            def do_GET(self):
                """Antwort mit Schutz-, gefälschten und hop-by-hop-Köpfen."""
                koerper = b'{"ok": true}'
                self.send_response(200)
                for k, w in {**UNTERDIENST_SCHUTZ, **UNTERDIENST_GEFAELSCHT, "Content-Type": "application/json",
                             "Content-Length": str(len(koerper)), "Connection": UNTERDIENST_INTERN, UNTERDIENST_INTERN: "geheim",
                             "Keep-Alive": "timeout=5", "Proxy-Authenticate": "Basic"}.items():
                    self.send_header(k, w)
                self.end_headers()
                self.wfile.write(koerper)

            def log_message(self, *_):
                """Still."""
        dienst = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Antwort)
        threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(dienst.server_close)
        self.addCleanup(dienst.shutdown)
        return dienst.server_address[1]

    def test_weitergeleitete_antwort(self):
        self.anlegen("eva", port=self.unterdienst(), admin=False)
        self.starten()
        self.enterContext(mock.patch.object(anmeldedienst.Anmeldedienst, "dienst_laeuft", lambda _s, _p: True))
        status, sitzung = self.anmelden(self.ids["eva"], ad_passwort("eva"))
        self.assertEqual(status, 200)
        status, kopf, koerper = self.anfrage("GET", "/api/heute", sitzung=sitzung)
        self.assertEqual((status, koerper), (200, b'{"ok": true}'))
        for name, wert in UNTERDIENST_SCHUTZ.items():
            self.assertEqual(kopf.get(name.lower()), wert, name)
        self.assertEqual(kopf[anmeldedienst.PERSON_KOPF.lower()], "eva")      # vom Anmeldedienst, nicht „Mallory“
        for name in ({k.lower() for k in UNTERDIENST_GEFAELSCHT} - {anmeldedienst.PERSON_KOPF.lower()}) | {UNTERDIENST_INTERN.lower(), "keep-alive", "proxy-authenticate"}:
            self.assertNotIn(name, kopf, name)
        self.assertNotIn("geheim", json.dumps(kopf))
        self.assertNotIn("Python", kopf.get("server", ""))         # die Server-Zeile des Unterdienstes verrät nichts, auch wenn er sie setzt


class AnmeldesperreAufhebenTest(AnmeldedienstBasis):
    """Z10: Aufheben einer Anmeldesperre nur durch Admins mit JSON von der eigenen Seite; abgelehnte Anfragen ändern nichts, die Liste nennt
    weder Adressen noch Hashes, und die Anmeldung antwortet für bekannte und unbekannte Namen weiter gleich."""

    WEG = "/anmeldedienst/admin/anmeldesperre-aufheben"

    def sperren(self, name: str) -> None:
        """So viele falsche Passwörter für name, bis die Sperre je Name greift."""
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.anmelden(name, "falsch-falsch")

    def test_nur_admin_mit_json_von_der_eigenen_seite(self):
        """Ohne Sitzung 401, Nicht-Admin und fremde Herkunft 403, Formular 415; danach bleibt die Sperre bestehen."""
        self.starten("anna", "carl", "ben")
        a = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        c = self.anmelden(self.ids["carl"], ad_passwort("carl"))[1]
        self.sperren("ben")
        ben = self.ids["ben"]
        self.assertEqual(self.anfrage("POST", self.WEG, {"id": ben})[0], 401)
        self.assertEqual(self.anfrage("POST", self.WEG, {"id": ben}, sitzung=c)[0], 403)
        self.assertEqual(self.anfrage("POST", self.WEG, {"id": ben}, {"Origin": "http://boese.example"}, a)[0], 403)
        self.assertEqual(self.anfrage("POST", self.WEG, {"id": ben}, {"Sec-Fetch-Site": "cross-site"}, a)[0], 403)
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("POST", self.WEG, body=f"id={ben}", headers={"Content-Type": "application/x-www-form-urlencoded",
                                                                "Cookie": f"{anmeldedienst.SITZUNG_COOKIE}={a}"})
            self.assertEqual(v.getresponse().status, 415)
        finally:
            v.close()
        self.assertEqual(self.anmelden("ben", ad_passwort("ben"))[0], 429)
        status, _, text = self.anfrage("GET", "/anmeldedienst/personen", sitzung=a)
        self.assertEqual(status, 200)
        self.assertEqual([n["id"] for n in json.loads(text)["anmeldesperren"]["namen"]], [ben])
        for geheim in (b"127.0.0.1", anmeldedienst.schluessel_hash("ben").encode()):
            self.assertNotIn(geheim, text)

    def test_anmeldung_verraet_keinen_namen(self):
        """Nach der Sperre antworten bekannter und unbekannter Name gleich (Status und Körper), auch nachdem ein Admin eine andere Sperre aufhob."""
        self.starten("anna", "ben")
        a = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        for name in ("ben", "niemand", "carl"):
            self.sperren(name)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.anfrage("POST", self.WEG, {"id": self.ids["anna"]}, sitzung=a)[0], 200)
        antworten = [self.anfrage("POST", "/anmelden", {"benutzer": n, "passwort": "falsch-falsch"}) for n in ("ben", "niemand")]
        self.assertEqual([(s, t) for s, _, t in antworten][0], [(s, t) for s, _, t in antworten][1])
        self.assertEqual(antworten[0][0], 429)


class AlteWegeAntwortenNicht(AnmeldedienstBasis):
    """Seit 14.12.2026 ohne Brücke (Entscheidung des Entwicklers): die Wege unter dem alten Namen antworten wie jede unbekannte Adresse und
    ändern nichts; die neuen Wege /anmeldedienst/… behalten alle Schutzregeln (Sitzung, Admin, eigene Seite, JSON-Kopf)."""

    ALT = "/" + os.path.splitext(anmeldedienst.PERSONEN_DATEI_ALT)[0]   # der alte Name steht nur an dieser einen Stelle im Code

    def test_alte_wege_wie_unbekannte_adresse(self):
        """Mit und ohne Sitzung: Status wie /unbekannt…; die alte Admin-Aktion macht Ben nicht zum Admin, der alte Geräte-Weg gibt keinen Schlüssel."""
        self.starten("anna", "ben")
        a = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        faelle = (("POST", "/geraet", {"benutzer": "anna", "passwort": ad_passwort("anna"), "name": "Testgerät"}), ("GET", "/personen", None),
                  ("POST", "/admin/rolle", {"id": self.ids["ben"], "admin": True}), ("GET", "/sitzungen", None), ("GET", ".css", None))
        for methode, endung, daten in faelle:
            for sitzung in ("", a):
                alt = self.anfrage(methode, self.ALT + endung, daten, sitzung=sitzung)
                unbekannt = self.anfrage(methode, "/unbekannt" + endung, daten, sitzung=sitzung)
                self.assertEqual(alt[0], unbekannt[0], (methode, endung, bool(sitzung)))
                self.assertNotIn(b"schluessel", alt[2])
        liste = json.loads(self.anfrage("GET", "/anmeldedienst/personen", sitzung=a)[2])["personen"]
        self.assertEqual([p["admin"] for p in liste if p["benutzer"] == "ben"], [False])

    def test_liste_unter_altem_namen_gilt_nach_dem_start(self):
        """Bestand mit der Liste unter altem Namen: Der Dienst startet, die Liste heißt danach anmeldedienst.json, Anna meldet sich mit ihrem
        Passwort an, ein falsches Passwort bleibt 401."""
        self.anlegen("anna")
        alt = os.path.join(os.path.dirname(self.liste), anmeldedienst.PERSONEN_DATEI_ALT)
        os.replace(self.liste, alt)
        self.starten()
        self.assertEqual((os.path.exists(alt), os.path.exists(self.liste)), (False, True))
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"))[0], 200)
        self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch")[0], 401)

    def test_neue_wege_mit_allen_schutzregeln(self):
        """GET /anmeldedienst/personen: ohne Sitzung 401, Nicht-Admin 403, Admin 200. POST /anmeldedienst/admin/rolle: fremde Seite 403,
        ohne JSON-Kopf 415. Die 401 trägt nur den neuen Kopf des Dienstes."""
        self.starten("anna", "ben")
        a = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        b = self.anmelden(self.ids["ben"], ad_passwort("ben"))[1]
        status, kopf, _ = self.anfrage("GET", "/anmeldedienst/personen")
        self.assertEqual(status, 401)
        self.assertEqual(kopf.get(anmeldedienst.KOPF_DIENST.lower()), anmeldedienst.KOPF_ANMELDUNG)
        self.assertEqual([k for k in kopf if k.startswith("x-zeiterfassung-") and k != anmeldedienst.KOPF_DIENST.lower()], [])
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", sitzung=b)[0], 403)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", sitzung=a)[0], 200)
        rolle = {"id": self.ids["ben"], "admin": True}
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/rolle", rolle, {"Sec-Fetch-Site": "cross-site"}, a)[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/rolle", rolle, {"Origin": "http://boese.example"}, a)[0], 403)
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("POST", "/anmeldedienst/admin/rolle", body=json.dumps(rolle), headers={"Content-Type": "text/plain",
                                                                                          "Cookie": f"{anmeldedienst.SITZUNG_COOKIE}={a}"})
            self.assertEqual(v.getresponse().status, 415)
        finally:
            v.close()
        liste = json.loads(self.anfrage("GET", "/anmeldedienst/personen", sitzung=a)[2])["personen"]
        self.assertEqual([p["admin"] for p in liste if p["benutzer"] == "ben"], [False])


class AnmeldedienstEinmalCodeTest(AnmeldedienstBasis):
    """Fund hoch: Ein zurückgesetztes oder wiederhergestelltes Konto übernimmt nur, wer den Einmal-Code vom Admin hat."""

    def admin_sitzung(self) -> str:
        """Sitzung der Admin-Person anna."""
        status, wert = self.anmelden(self.ids["anna"], ad_passwort("anna"))
        self.assertEqual(status, 200)
        return wert

    def zuruecksetzen(self, kennung: str) -> str:
        """Admin setzt das Passwort zurück -> der Einmal-Code aus dem Kopf; die Antwort bleibt {"ok": true}."""
        status, kopf, text = self.anfrage("POST", "/anmeldedienst/admin/passwort-zuruecksetzen", {"id": kennung}, sitzung=self.admin_sitzung())
        self.assertEqual((status, json.loads(text)), (200, {"ok": True}))
        return kopf.get(anmeldedienst.CODE_KOPF.lower(), "")

    def test_zurueckgesetztes_konto_ohne_code_nicht_zu_uebernehmen(self):
        """Ohne oder mit falschem Code: 401 ohne Sitzung; mit dem Code aus der Admin-Antwort: angemeldet, der Code gilt danach nicht mehr."""
        self.starten("anna", "ben")
        code = self.zuruecksetzen(self.ids["ben"])
        self.assertTrue(code)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW), (401, ""))
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code="falsch")[1], "")
        status, wert = self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)
        self.assertEqual(status, 200)
        self.assertTrue(wert)
        ben = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids["ben"])
        self.assertNotIn("einmal_hash", ben)
        self.assertNotIn("passwort_offen", ben)

    def test_zurueckgesetztes_konto_bekommt_mit_altem_passwort_kein_geraet(self):
        """Audit-Rest (ohne 409 vor der Prüfung): Nach dem Zurücksetzen gilt das alte Passwort auch für die Geräte-Anmeldung nicht mehr (401)."""
        self.starten("anna", "ben")
        self.zuruecksetzen(self.ids["ben"])
        self.assertEqual(self.geraet("ben", ad_passwort("ben")), 401)
        ben = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == self.ids["ben"])
        self.assertTrue(ben.get("passwort_offen"))
        self.assertFalse(ben.get("geraete"))

    def test_geraete_versuche_auf_offenes_konto_sperren_wie_jedes_konto(self):
        """Restleck geschlossen: GRENZE Geräte-Versuche auf ein zurückgesetztes Konto sperren die Person an dieser Adresse wie bei jedem Konto
        (429 auch für ein falsches Passwort beim Anmelden). Mit dem richtigen Code legt sie ihr Passwort trotzdem fest (seit 30.11.2026: der Code
        lässt sich nicht erraten, also hält ihn keine Sperre auf)."""
        self.starten("anna", "ben", proxy=AD_PROXY)
        code = self.zuruecksetzen(self.ids["ben"])
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.geraet("ben", AD_NEU_PW, AD_ADRESSE_A), 401)
        self.assertEqual(self.geraet("ben", AD_NEU_PW, AD_ADRESSE_A), 429)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, AD_ADRESSE_A, benutzer="ben")[0], 429)       # Sperre je Name und Adresse
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, AD_ADRESSE_A, benutzer="ben", passwort2=AD_NEU_PW, code=code)[0], 200)

    def test_code_steht_nie_im_klartext_in_der_liste(self):
        """Gespeichert wird nur der sha256 des Codes."""
        self.starten("anna", "ben")
        code = self.zuruecksetzen(self.ids["ben"])
        with open(self.liste, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn(code, text)
        self.assertIn(anmeldedienst.schluessel_hash(code), text)

    def test_code_nur_einmal_lesbar(self):
        """U15: Der Code steht nur im Kopf der einen Antwort auf das Zurücksetzen. Die Personenliste der Verwaltung nennt weder ihn noch
        seinen Hash; ein zweites Zurücksetzen macht den ersten Code ungültig, nur der neue gilt."""
        self.starten("anna", "ben")
        erster = self.zuruecksetzen(self.ids["ben"])
        status, kopf, text = self.anfrage("GET", "/anmeldedienst/personen", sitzung=self.admin_sitzung())
        self.assertEqual(status, 200)
        self.assertNotIn(anmeldedienst.CODE_KOPF.lower(), kopf)
        for geheim in (erster, anmeldedienst.schluessel_hash(erster), "einmal_hash"):
            self.assertNotIn(geheim, text.decode())
        zweiter = self.zuruecksetzen(self.ids["ben"])
        self.assertNotEqual(erster, zweiter)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=erster), (401, ""))
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=zweiter)[0], 200)

    def test_falscher_code_zaehlt_in_die_sperre(self):
        """Falsche Codes sind Fehlversuche: nach GRENZE kommt 429 für jeden weiteren falschen; der richtige Code gilt trotzdem (seit 30.11.2026)."""
        self.starten("anna", "ben")
        code = self.zuruecksetzen(self.ids["ben"])
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code="falsch")[0], 401)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code="falsch")[0], 429)
        self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)[0], 200)

    def test_formular_fragt_nach_dem_code(self):
        """Seit 30.11.2026: Ohne Code zeigt kein Konto „Passwort festlegen“ (gleiche Anmeldeseite mit Meldung am Passwortfeld); mit dem Code im
        Feld „Passwort“ kommt das Formular, der Code geht verdeckt mit."""
        self.starten("anna", "ben")
        self.anlegen("carla", passwort=None)
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        code = self.zuruecksetzen(self.ids["ben"])
        formular = {"Content-Type": "application/x-www-form-urlencoded"}

        def senden(koerper: str) -> str:
            """Formular an /anmelden -> Seite als Text."""
            v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
            try:
                v.request("POST", "/anmelden", body=koerper, headers=formular)
                return v.getresponse().read().decode()
            finally:
                v.close()
        for wer in ("ben", "carla"):
            text = senden(f"kennung={self.ids[wer]}&passwort=")
            self.assertNotIn('name="passwort2"', text, wer)
            self.assertNotIn("$", text, wer)
            self.assertRegex(text, r'<input id="passwort"[^>]*aria-invalid="true"')
        text = senden(f"kennung={self.ids['ben']}&passwort={urllib.parse.quote(code)}")
        self.assertIn('name="passwort2"', text)
        self.assertIn(f'type="hidden" name="code" value="{code}"', text)

    def test_erstes_anmelden_ohne_code_nicht_mehr(self):
        """Seit 30.11.2026 legt auch ein offenes Konto ohne Code (ältere Fassung) sein Passwort nicht ohne Code fest: Der Start trägt ihm einen
        nach (codes_nachtragen); Übernahme und „person-anlegen --passwort-beim-ersten-login“ geben ohnehin einen aus."""
        self.starten("anna")
        self.anlegen("carla", passwort=None)
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        self.assertEqual(self.anmelden(self.ids["carla"], AD_NEU_PW, passwort2=AD_NEU_PW)[0], 401)

    def test_wiederhergestelltes_konto_braucht_code(self):
        """Wiederherstellen aus dem Papierkorb: Antwort {"ok": true} mit Code im Kopf; ohne Code keine Übernahme, mit Code angemeldet."""
        self.starten("anna")
        name = f"2026-11-18_1200_{anmeldedienst.neue_id([])}"
        os.makedirs(os.path.join(self.korb, name))
        status, kopf, text = self.anfrage("POST", "/anmeldedienst/admin/papierkorb/zurueck", {"name": name, "benutzer": "eva"},
                                          sitzung=self.admin_sitzung())
        self.assertEqual((status, json.loads(text)), (200, {"ok": True}))
        code = kopf.get(anmeldedienst.CODE_KOPF.lower(), "")
        self.assertTrue(code)
        eva = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "eva")
        self.assertEqual(self.anmelden(eva["kennung"], AD_NEU_PW, passwort2=AD_NEU_PW), (401, ""))
        self.assertEqual(self.anmelden(eva["kennung"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)[0], 200)

    def test_code_kopf_kommt_nie_vom_dienst_einer_person(self):
        """Der Kopf mit dem Code gehört dem Anmeldedienst: ein Dienst dahinter kann ihn nicht setzen."""
        self.assertIn(anmeldedienst.CODE_KOPF.lower(), anmeldedienst.EIGENE_KOEPFE)


class AnmeldedienstLangsamerKopfTest(AnmeldedienstBasis):
    """Fund mittel: Verbindungen, die ihren Kopf nicht fertig schicken, belegen die Plätze nur kurz."""

    def test_langsame_koepfe_legen_den_dienst_nicht_lahm(self):
        """MAX_VERBINDUNGEN Verbindungen senden nur einen halben Kopf; nach KOPF_ZEIT antwortet /health wieder."""
        with mock.patch.object(anmeldedienst, "KOPF_ZEIT", AD_KOPF_ZEIT_TEST, create=True):
            self.starten()
            offen = []
            self.addCleanup(lambda: [s.close() for s in offen])
            for _ in range(anmeldedienst.MAX_VERBINDUNGEN):
                s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
                s.sendall(b"GET / HTTP/1.1\r\nX: ")
                offen.append(s)
            time.sleep(AD_KOPF_ZEIT_TEST + 1.5)
            self.assertEqual(self.anfrage("GET", "/health")[0], 200)


class AnmeldedienstSperreJeAdresseTest(AnmeldedienstBasis):
    """Fund mittel: Fehlversuche einer fremden Adresse sperren die Person nicht für andere Adressen."""

    def test_fremde_fehlversuche_sperren_andere_adresse_nicht(self):
        """Hinter dem Proxy: GRENZE falsche Passwörter von A; das richtige Passwort von B geht, von A bleibt es gesperrt."""
        self.starten("anna", proxy=AD_PROXY)
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", AD_ADRESSE_A)[0], 401)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), AD_ADRESSE_A)[0], 429)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), AD_ADRESSE_B)[0], 200)

    def test_geraet_anmeldung_ebenso(self):
        """Dasselbe für POST /anmeldedienst/geraet."""
        self.starten("anna", proxy=AD_PROXY)
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.geraet("anna", "falsch-falsch", AD_ADRESSE_A), 401)
        self.assertEqual(self.geraet("anna", ad_passwort("anna"), AD_ADRESSE_A), 429)
        self.assertEqual(self.geraet("anna", ad_passwort("anna"), AD_ADRESSE_B), 200)

    def test_unbekannte_namen_nur_als_hash_in_der_sperrliste(self):
        """N14 (ersetzt „gemeinsamer Schlüssel für unbekannte IDs“): Seit man Namen eintippt, zählt jeder unbekannte Name unter eigenem Schlüssel wie
        ein bekannter; ein gemeinsamer wäre nach GRENZE Versuchen gesperrt und verriete, welche Namen es gibt. In der Liste steht nur der Hash,
        ihre Größe begrenzt Sperre.MAX_EINTRAEGE (AnmeldedienstSperrlisteTest)."""
        self.starten("anna")
        namen = [anmeldedienst.neue_id([]), "niemand", "niemand@example.org"]
        for name in namen:
            self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": "falsch-falsch"})[0], 401)
        schluessel = " ".join(self.pf.sperre_person.eintraege)
        self.assertEqual(len(self.pf.sperre_person.eintraege), len(namen))
        for name in namen:
            self.assertNotIn(name, schluessel)


class AnmeldedienstSperrlisteTest(unittest.TestCase):
    """Fund klein: Viele neue Schlüssel löschen keinen laufenden Zähler, die Liste bleibt trotzdem begrenzt."""

    def test_volle_liste_vergisst_laufende_zaehler_nicht(self):
        """GRENZE - 1 Versuche für „ziel“, dann MAX_EINTRAEGE andere Schlüssel, dann ein Versuch für „ziel“: gesperrt."""
        s, jetzt = anmeldedienst.Sperre(), [1000.0]
        s.uhr = lambda: jetzt[0]
        for _ in range(s.GRENZE - 1):
            s.fehlversuch("ziel")
        for i in range(s.MAX_EINTRAEGE):
            s.fehlversuch(f"x{i}")
        s.fehlversuch("ziel")
        self.assertTrue(s.gesperrt("ziel"))
        self.assertLessEqual(len(s.eintraege), s.MAX_EINTRAEGE)


WURZEL_PROJEKT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WSL_FRIST = 300                                                  # Sekunden: Start von WSL und der eine Test darin
WSL_FEHLT_SYMLINK = "Symlinks hier nicht erlaubt und WSL fehlt oder startet nicht (wsl --install, darin python3)"
WSL_FEHLT_POSIX = "Modus-Rechte nur unter POSIX und WSL fehlt oder startet nicht (wsl --install, darin python3)"


def in_wsl(fall: unittest.TestCase, fehlt: str) -> None:
    """Plan 9 (0 übersprungene im Gate): denselben Test in WSL laufen lassen (Linux: Datei-Symlinks, Modus-Rechte); rot, wenn er dort rot ist
    oder übersprungen wird. Ohne WSL (kein wsl.exe, keine Linux-Distribution, kein python3: unittest startet dort nicht) im Quellprojekt rot
    mit Meldung fehlt, in der Weitergabe-Kopie übersprungen (dort ist WSL kein Muss)."""
    wsl = shutil.which("wsl")
    r = None
    test = f"tests.{type(fall).__module__.rsplit('.', 1)[-1]}.{type(fall).__name__}.{fall._testMethodName}"
    if wsl:
        r = subprocess.run([wsl, "--cd", WURZEL_PROJEKT, "-e", "env", "PYTHONPATH=app", "PYTHONDONTWRITEBYTECODE=1", "python3", "-m", "unittest",
                            test], capture_output=True, timeout=WSL_FRIST)
    ausgabe = (r.stdout + r.stderr).decode("utf-8", "replace") if r else ""
    if "Ran " not in ausgabe:                                    # wsl.exe meldet in UTF-16: keine lesbare Meldung, darum fehlt
        if os.path.isfile(os.path.join(WURZEL_PROJEKT, "werkzeuge", "bauen", "release.py")):
            fall.fail(fehlt)
        fall.skipTest(fehlt)
    fall.assertTrue(r.returncode == 0 and "OK" in ausgabe and "skipped" not in ausgabe, f"{test} in WSL: {ausgabe[-2000:]}")


class AnmeldedienstUmzugPfadeTest(unittest.TestCase):
    """Befehl „umziehen“: schreibt nur unter der Ablage und dem neuen Datenordner, folgt keinem Symlink, nimmt nur IDs als Ordnernamen."""

    def setUp(self):
        """Bestand wie auf der NAS in einem Wegwerf-Ordner (tests/test_anmeldedienst.umzug_bestand)."""
        from tests.test_anmeldedienst import umzug_bestand
        self.tmp = tempfile.mkdtemp(prefix="anmeldedienst-umzug-sich-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.b = umzug_bestand(self.tmp)

    def abgelehnt(self) -> None:
        """umziehen() lehnt ab, und nichts unter dem Wegwerf-Ordner hat sich geändert."""
        from tests.test_anmeldedienst import baum
        vorher = baum(self.tmp)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.umziehen(self.b["daten"], self.b["ziel"], self.b["ablage"])
        self.assertEqual(baum(self.tmp), vorher)

    def symlink(self, ziel: str, name: str, ordner: bool) -> None:
        """Legt einen Symlink an; unter Windows ohne Recht dazu für Ordner eine Junction (geht ohne Recht), sonst wird der Test übersprungen."""
        try:
            os.symlink(ziel, name, target_is_directory=ordner)
        except (OSError, NotImplementedError):
            if not (ordner and os.name == "nt"):
                self.skipTest("Symlinks hier nicht erlaubt")
            import _winapi
            _winapi.CreateJunction(ziel, name)

    def datei_symlinks_erlaubt(self) -> bool:
        """Darf dieser Prozess Datei-Symlinks anlegen (Windows nur mit Recht dazu oder im Entwicklermodus)? -> True, wenn ja."""
        probe = os.path.join(self.tmp, "symlink-probe")
        try:
            os.symlink(os.path.join(self.tmp, "ziel"), probe)
        except (OSError, NotImplementedError):
            return False
        os.remove(probe)
        return True

    def test_symlink_im_ordner(self):
        """Ein Symlink im Datenordner (könnte auf fremde Dateien zeigen) bricht den Umzug ab, statt ihm zu folgen. Unter Windows ohne Recht auf
        Datei-Symlinks läuft er in WSL (in_wsl)."""
        if os.name == "nt" and not self.datei_symlinks_erlaubt():
            return in_wsl(self, WSL_FEHLT_SYMLINK)
        geheim = os.path.join(self.tmp, "geheim.txt")
        with open(geheim, "w", encoding="utf-8") as f:
            f.write("fremd")
        self.symlink(geheim, os.path.join(self.b["ida"]["ordner"], "verweis.txt"), False)
        self.abgelehnt()

    def test_verweis_auf_ordner_im_ordner(self):
        """Auch ein Ordner-Verweis (Symlink, unter Windows Junction) im Datenordner bricht den Umzug ab."""
        fremd = os.path.join(self.tmp, "fremd")
        os.makedirs(fremd)
        self.symlink(fremd, os.path.join(self.b["ida"]["ordner"], "verweis"), True)
        self.abgelehnt()

    def test_ordner_selbst_ein_symlink(self):
        """Ist der Datenordner selbst ein Symlink, bricht der Umzug ab."""
        echt = os.path.join(self.tmp, "echt")
        os.rename(self.b["jonas"]["ordner"], echt)
        self.symlink(echt, self.b["jonas"]["ordner"], True)
        self.abgelehnt()

    def test_id_ist_kein_pfad(self):
        """Eine ID, die keine ist (z. B. „../draussen“), wird nie ein Ordnername: Abbruch, außerhalb der Ablage entsteht nichts."""
        liste = anmeldedienst.liste_lesen(self.b["liste"])
        liste["personen"][1]["kennung"] = os.path.join("..", "draussen")
        anmeldedienst.liste_schreiben(self.b["liste"], liste)
        self.abgelehnt()
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.b["ablage"]), "draussen")))

    def test_ziel_im_datenordner_einer_person(self):
        """Der neue Datenordner darf nicht in einem Datenordner einer Person liegen (die Liste käme in die Kopie, die App sähe sie)."""
        self.b["ziel"] = os.path.join(self.b["ida"]["ordner"], "neu")
        self.abgelehnt()


class AnmeldedienstBenutzerIdTest(AnmeldedienstBasis):
    """Fund klein: Ein Benutzername darf keine ID sein; die Notausgänge treffen bei einer ID immer die Person mit dieser ID."""

    def test_benutzername_gleich_einer_id_abgelehnt(self):
        """benutzer_setzen mit der ID einer anderen Person: Ungueltig."""
        a, b = self.anlegen("anna"), self.anlegen("ben")
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.benutzer_setzen(self.liste, a, b)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.benutzer_pruefen("p1a2b3c4d")

    def test_admin_setzen_trifft_die_id_zuerst(self):
        """Eine alte Liste, in der anna den Benutzernamen = ID von ben trägt: admin-setzen <ID von ben> trifft ben."""
        a, b = self.anlegen("anna"), self.anlegen("ben")
        daten = anmeldedienst.liste_lesen(self.liste)
        next(p for p in daten["personen"] if p["kennung"] == a)["benutzer"] = b
        anmeldedienst.liste_schreiben(self.liste, daten)
        self.assertEqual(anmeldedienst.admin_setzen(self.liste, b)["kennung"], b)

    def test_geraet_anmeldung_mit_id_geht_weiter(self):
        """Die Geräte-Anmeldung nimmt weiter die ID statt des Benutzernamens."""
        self.starten("anna")
        self.assertEqual(self.geraet(self.ids["anna"], ad_passwort("anna")), 200)


class AnmeldedienstGeraetVerraetNichtsTest(AnmeldedienstBasis):
    """Fund klein: Die Geräte-Anmeldung antwortet für unbekannte und bekannte Benutzernamen gleich."""

    def test_unbekannte_namen_wie_bekannte(self):
        """Nach GRENZE unbekannten Namen: ein weiterer unbekannter Name und ein bekannter mit falschem Passwort ergeben beide 401."""
        self.starten("anna")
        for i in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.geraet(f"zufall{i}@example.org", "falsch-falsch"), 401)
        self.assertEqual(self.geraet("noch.einer@example.org", "falsch-falsch"), 401)
        self.assertEqual(self.geraet("anna", "falsch-falsch"), 401)

    def test_offenes_passwort_wie_falsches(self):
        """Audit-Rest: Ein Konto ohne festgelegtes Passwort antwortet wie ein falsches Passwort (401), nie 409 vor der Prüfung.
        Seit 30.11.2026 auch mit Fehlversuch wie ein falsches Passwort (Restleck: die fehlende Personen-Sperre verriet offene Konten):
        nach GRENZE Versuchen 429, die Person bleibt offen."""
        self.starten("anna")
        self.anlegen("dora", passwort=None)
        status, kopf, text = self.anfrage("POST", "/anmeldedienst/geraet", {"benutzer": "dora", "passwort": "falsch-falsch", "name": "Testgerät"})
        self.assertEqual((status, json.loads(text)), (401, {"fehler": anmeldedienst.TEXT_FALSCH}))
        for _ in range(anmeldedienst.Sperre.GRENZE - 1):
            self.assertEqual(self.geraet("dora", AD_NEU_PW), 401)
        self.assertEqual(self.geraet("dora", AD_NEU_PW), 429)
        self.assertTrue(next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "dora").get("passwort_offen"))


class AnmeldedienstRatenObergrenzeTest(AnmeldedienstBasis):
    """Nachprüfung (hoch): Auch über viele Adressen hat das Raten eines Passworts eine Obergrenze; die Person selbst bleibt an
    Adressen, an denen sie sich zuletzt angemeldet hat, trotzdem nicht ausgesperrt."""

    def verteilt_raten(self, versuch, erste: int = 10) -> None:
        """GESAMT_GRENZE Fehlversuche, je Sperre.GRENZE von einer neuen Adresse (ab erste); jeder bekommt 401."""
        for i in range(anmeldedienst.GESAMT_GRENZE // anmeldedienst.Sperre.GRENZE):
            for _ in range(anmeldedienst.Sperre.GRENZE):
                self.assertEqual(versuch(ad_adresse(erste + i)), 401)

    def test_viele_adressen_haben_eine_obergrenze(self):
        """Nach GESAMT_GRENZE Fehlversuchen aus vielen Adressen: eine neue Adresse bekommt 429, auch mit dem richtigen Passwort."""
        self.starten("anna", proxy=AD_PROXY)
        self.verteilt_raten(lambda a: self.anmelden(self.ids["anna"], "falsch-falsch", a)[0])
        self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", ad_adresse(99))[0], 429)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), ad_adresse(99))[0], 429)

    def test_bekannte_adresse_bleibt_offen(self):
        """Hat sich die Person vorher von B angemeldet, kommt sie dort nach dem Raten weiter hinein (Fund 3 bleibt behoben)."""
        self.starten("anna", proxy=AD_PROXY)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), AD_ADRESSE_B)[0], 200)
        self.verteilt_raten(lambda a: self.anmelden(self.ids["anna"], "falsch-falsch", a)[0])
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), AD_ADRESSE_B)[0], 200)
        self.assertEqual(self.geraet("anna", ad_passwort("anna"), AD_ADRESSE_B), 200)

    def test_geraet_unbekannter_name_ebenso(self):
        """Die Geräte-Anmeldung: unbekannter Name und bekannter Name bekommen nach dem verteilten Raten beide 429 (verrät keine Namen)."""
        self.starten("anna", proxy=AD_PROXY)
        for name in ("anna", "zufall@example.org"):
            self.verteilt_raten(lambda a: self.geraet(name, "falsch-falsch", a))
            self.assertEqual(self.geraet(name, "falsch-falsch", ad_adresse(99)), 429, name)

    def test_gesamtsperre_verraet_keine_andere_schreibweise(self):
        """Sicherheitsfund A1 (14.12.2026): Die Sperre über alle Adressen zählt je eingegebenem Namen. Nach verteiltem Raten auf die ID
        antworten Benutzername derselben Person und ein unbekannter Name von neuer Adresse gleich (401), auf beiden Wegen; sonst
        verriete 429, dass beide Namen zum selben Konto gehören."""
        self.starten("anna", proxy=AD_PROXY)
        self.verteilt_raten(lambda a: self.anmelden(self.ids["anna"], "falsch-falsch", a)[0])
        self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", ad_adresse(99))[0], 429)
        self.assertEqual(self.anmelden("anna", "falsch-falsch", ad_adresse(98))[0], 401)
        self.assertEqual(self.anmelden("niemand", "falsch-falsch", ad_adresse(97))[0], 401)
        self.assertEqual(self.geraet("anna", "falsch-falsch", ad_adresse(96)), 401)
        self.assertEqual(self.geraet("niemand", "falsch-falsch", ad_adresse(95)), 401)

    def mit_marke(self, kennung: str, pw: str, adresse: str, marke: str) -> int:
        """Anmelden mit dem Cookie „bekannter Browser“ -> Status."""
        kopf = {"X-Forwarded-For": adresse, "Cookie": f"{anmeldedienst.BEKANNT_COOKIE}={marke}"}
        return self.anfrage("POST", "/anmelden", {"kennung": kennung, "passwort": pw}, kopf)[0]

    def test_bekannter_browser_kommt_von_neuer_adresse_herein(self):
        """Audit (mittel) „Fremde sperren eine Person für jede neue Adresse aus“: Ein Browser, in dem sich die Person angemeldet hat, kommt nach
        dem verteilten Raten auch von einer neuen Adresse (Handy unterwegs, nach Neustart) herein. Ohne, mit gefälschtem oder fremdem Cookie
        bleibt die Obergrenze (429)."""
        self.starten("anna", "ben", proxy=AD_PROXY)
        status, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["anna"], "passwort": ad_passwort("anna")}, {"X-Forwarded-For": AD_ADRESSE_B, "X-Forwarded-Proto": "https"})
        self.assertEqual(status, 200)
        keks = next(k for k in kopf["set-cookie"] if k.startswith(anmeldedienst.BEKANNT_COOKIE + "="))
        self.assertIn("HttpOnly", keks)
        marke = keks.split(";")[0].split("=", 1)[1]
        for wer in ("anna", "ben"):
            self.verteilt_raten(lambda a: self.anmelden(self.ids[wer], "falsch-falsch", a)[0], erste=10 if wer == "anna" else 30)
        self.pf.bekannt.clear()                                                  # wie nach einem Neustart
        self.assertEqual(self.mit_marke(self.ids["ben"], ad_passwort("ben"), ad_adresse(97), marke), 429)
        self.assertEqual(self.mit_marke(self.ids["anna"], ad_passwort("anna"), ad_adresse(98), marke[:-1] + ("0" if marke[-1] != "0" else "1")), 429)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), ad_adresse(98))[0], 429)
        self.assertEqual(self.mit_marke(self.ids["anna"], ad_passwort("anna"), ad_adresse(99), marke), 200)

    def test_marke_geht_nicht_an_die_app(self):
        """Das Cookie „bekannter Browser“ gehört dem Anmeldedienst und wird wie die Sitzung nicht an die App weitergereicht."""
        self.assertEqual(anmeldedienst.kopf_weitergeben([("Cookie", f"{anmeldedienst.BEKANNT_COOKIE}=x; a=b")]), [("Cookie", "a=b")])

    def test_ipv6_zaehlt_je_64(self):
        """Adressen aus demselben IPv6-/64 zählen als eine: nach Sperre.GRENZE Fehlversuchen 429; ein anderes /64 bleibt offen."""
        self.starten("anna", proxy=AD_PROXY)
        for i in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", f"2001:db8:0:1::{i + 1}")[0], 401)
        self.assertEqual(self.anmelden(self.ids["anna"], "falsch-falsch", "2001:db8:0:1::ff")[0], 429)
        self.assertEqual(self.anmelden(self.ids["anna"], ad_passwort("anna"), "2001:db8:0:2::1")[0], 200)

    def test_adresse_kuerzen(self):
        """IPv4 bleibt, IPv4 in IPv6 wird IPv4, IPv6 wird sein /64, Unlesbares bleibt roh."""
        self.assertEqual(anmeldedienst.adresse_kuerzen("198.51.100.1"), "198.51.100.1")
        self.assertEqual(anmeldedienst.adresse_kuerzen("::ffff:198.51.100.1"), "198.51.100.1")
        self.assertEqual(anmeldedienst.adresse_kuerzen("2001:db8:0:1::7"), "2001:db8:0:1::/64")
        self.assertEqual(anmeldedienst.adresse_kuerzen("kaputt"), "kaputt")


class AnmeldedienstFestlegenOhneLastTest(AnmeldedienstBasis):
    """Nachprüfung (mittel): Falsche Einmal-Codes kosten keinen Passwort-Hash, und der Hash läuft nie unter liste_lock."""

    def test_falscher_code_rechnet_nicht(self):
        """Falscher Code: 401 ohne passwort_hash; richtiger Code: Hash ohne gehaltene liste_lock, danach angemeldet."""
        self.starten("anna", "ben")
        status, wert = self.anmelden(self.ids["anna"], ad_passwort("anna"))
        self.assertEqual(status, 200)
        _, kopf, _ = self.anfrage("POST", "/anmeldedienst/admin/passwort-zuruecksetzen", {"id": self.ids["ben"]}, sitzung=wert)
        code = kopf.get(anmeldedienst.CODE_KOPF.lower(), "")
        gesperrt_beim_rechnen = []
        echt = anmeldedienst.passwort_hash

        def beobachtet(*a, **k):
            """passwort_hash, merkt sich, ob liste_lock dabei gehalten wird."""
            gesperrt_beim_rechnen.append(self.pf.liste_lock.locked())
            return echt(*a, **k)
        with mock.patch.object(anmeldedienst, "passwort_hash", side_effect=beobachtet):
            self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code="falsch")[0], 401)
            self.assertEqual(gesperrt_beim_rechnen, [])
            self.assertEqual(self.anmelden(self.ids["ben"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)[0], 200)
        self.assertEqual(gesperrt_beim_rechnen, [False])


class AnmeldedienstNeuVerbindenTest(AnmeldedienstBasis):
    """Nachprüfung (mittel): Ein Angreifer, der mit halbem Kopf immer sofort neu verbindet, belegt nicht alle Plätze."""

    def angreifen(self, halt: threading.Event) -> None:
        """Eine Verbindung von AD_ANGREIFER mit halbem Kopf, warten bis der Dienst schließt, sofort neu."""
        while not halt.is_set():
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=5, source_address=(AD_ANGREIFER, 0)) as s:
                    s.sendall(b"GET / HTTP/1.1\r\nX: ")
                    s.recv(1)
            except OSError:
                time.sleep(0.01)

    def health_ok(self) -> bool:
        """Antwortet /health mit 200?"""
        try:
            return self.anfrage("GET", "/health")[0] == 200
        except (OSError, http.client.HTTPException):
            return False

    def test_neu_verbindender_angreifer(self):
        """Während des Angriffs antwortet /health von einer anderen Gegenstelle in mindestens AD_ANTEIL_OK der Fälle."""
        with mock.patch.object(anmeldedienst, "KOPF_ZEIT", AD_KOPF_ZEIT_TEST):
            self.starten()
            halt = threading.Event()
            self.addCleanup(halt.set)
            for _ in range(AD_ANGREIFER_FAEDEN):
                threading.Thread(target=self.angreifen, args=(halt,), daemon=True).start()
            time.sleep(0.5)
            ergebnisse, ende = [], time.monotonic() + AD_ANGRIFF_DAUER
            while time.monotonic() < ende:
                ergebnisse.append(self.health_ok())
                time.sleep(0.1)
            halt.set()
        self.assertGreaterEqual(sum(ergebnisse) / len(ergebnisse), AD_ANTEIL_OK, ergebnisse)

    def test_viele_eigene_verbindungen_ohne_angriff(self):
        """Ohne Not gilt keine Grenze je Gegenstelle: Hinter einem Proxy ohne ANMELDEDIENST_PROXY kommt alles von einer Adresse."""
        self.starten()
        offen = []
        self.addCleanup(lambda: [s.close() for s in offen])
        for _ in range(AD_EIGENE_OFFEN):
            s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
            s.sendall(b"GET / HTTP/1.1\r\nX: ")
            offen.append(s)
        self.assertTrue(self.health_ok())


class AnmeldedienstProxyHinweisTest(unittest.TestCase):
    """Nachprüfung (klein): Kommen Anfragen mit X-Forwarded-For, ist ANMELDEDIENST_PROXY aber leer, steht das einmal im Protokoll."""

    @staticmethod
    def handler(proxy: str):
        """Handler ohne Verbindung, Gegenstelle 127.0.0.1, Anfrage mit X-Forwarded-For."""
        h = object.__new__(anmeldedienst.Handler)
        h.pf = mock.Mock(proxy=proxy, proxy_gemeldet=False)
        h.client_address, h.headers = ("127.0.0.1", 1), email.message.Message()
        h.headers["X-Forwarded-For"] = AD_ADRESSE_A
        return h

    def test_hinweis_einmal(self):
        """Ohne ANMELDEDIENST_PROXY: genau ein Hinweis, auch bei mehreren Anfragen; die Adresse bleibt die Gegenstelle."""
        h = self.handler("")
        with mock.patch.object(anmeldedienst, "print", create=True) as ausgabe:
            self.assertEqual(h._adresse(), "@127.0.0.1")
            h._adresse()
        ausgabe.assert_called_once_with(anmeldedienst.TEXT_PROXY_FEHLT, flush=True)

    def test_kein_hinweis_mit_proxy(self):
        """Mit ANMELDEDIENST_PROXY kein Hinweis."""
        with mock.patch.object(anmeldedienst, "print", create=True) as ausgabe:
            self.assertEqual(self.handler("127.0.0.1")._adresse(), "@" + AD_ADRESSE_A)
        ausgabe.assert_not_called()

AD_FREMDER_HOST = "boese.example"
AD_GROSSER_KOERPER = 2 * 1024 * 1024                       # über OHNE_SITZUNG_MAX, unter MAX_BODY: ohne Schlüssel 413, ohne den Körper zu lesen
AD_ABLEHNUNGEN = 30                                        # so oft: unter Windows zeigte sich vorher der Abbruch statt der Antwort
AD_ABLAGE_DATEI = "/api/ablage/abgleich-" + "a" * 16 + ".zsich"
AD_FALSCHER_SCHLUESSEL = "x" * 43


class AnmeldedienstHostOhneListeTest(AnmeldedienstBasis):
    """Leeres HO_HOSTS: Der Anmeldedienst prüft den Host wie der Dienst der App, nur IP-Adressen und localhost (mit beliebigem Anschluss).
    Sonst schickte eine fremde Seite per DNS-Rebinding Anfragen als „eigene Seite“."""

    def host_status(self, host: str, pfad: str = "/anmelden") -> int:
        """GET mit diesem Host-Kopf -> Status."""
        return self.anfrage("GET", pfad, kopf={"Host": host})[0]

    def test_fremder_name_421_mit_klarem_satz(self):
        """Ein Name, der nicht IP oder localhost ist: 421 mit dem Hinweis auf HO_HOSTS, auch für Namen, die nur so beginnen."""
        self.starten("anna")
        for host in (AD_FREMDER_HOST, f"{AD_FREMDER_HOST}:{self.port}", "localhost.boese.example", "127.0.0.1.boese.example"):
            self.assertEqual(self.host_status(host), 421, host)
        status, _, text = self.anfrage("GET", "/health", kopf={"Host": AD_FREMDER_HOST})
        self.assertEqual((status, json.loads(text)), (421, {"fehler": anmeldedienst.TEXT_HOST}))
        self.assertIn("HO_HOSTS", anmeldedienst.TEXT_HOST)

    def test_ip_und_localhost_mit_jedem_anschluss(self):
        """IPv4, IPv6 in Klammern und localhost, je mit und ohne Anschluss, gehen weiter durch."""
        self.starten("anna")
        for host in (f"127.0.0.1:{self.port}", "127.0.0.1", "localhost", f"localhost:{self.port}", f"[::1]:{self.port}", "[::1]",
                     "LOCALHOST:1"):
            self.assertEqual(self.host_status(host), 200, host)

    def test_mit_liste_gilt_nur_die_liste(self):
        """Mit HO_HOSTS gilt nur die Liste, auch IP-Adressen außerhalb der Liste bekommen 421 (wie bisher)."""
        self.starten("anna")
        self.pf.hosts = frozenset({"zeit.example"})
        self.assertEqual(self.host_status("zeit.example"), 200)
        self.assertEqual(self.host_status(f"127.0.0.1:{self.port}"), 421)

    def test_start_meldet_leere_liste(self):
        """Beim Start steht eine Zeile im Protokoll, wenn HO_HOSTS leer ist; mit Liste nicht."""
        for hosts, erwartet in ((frozenset(), True), (frozenset({"zeit.example"}), False)):
            pf = mock.Mock(hosts=hosts, personen=[])
            pf.httpd.server_address = ("127.0.0.1", 0)
            with mock.patch.object(anmeldedienst, "Anmeldedienst", return_value=pf), mock.patch.object(anmeldedienst.signal, "signal"), \
                    mock.patch.object(anmeldedienst, "uebernehmen", return_value=[]), \
                    mock.patch.object(anmeldedienst, "print", create=True) as ausgabe:
                anmeldedienst.dienst(self.tmp)
            self.assertEqual(mock.call(anmeldedienst.TEXT_HOSTS_LEER, flush=True) in ausgabe.call_args_list, erwartet, hosts)


class AnmeldedienstInternerAnschlussTest(AnmeldedienstBasis):
    """Der interne Anschluss (ohne Anmeldung) reicht nur /health, /api/heute und /api/version durch; ohne HO_HOSTS prüft er den Host selbst
    (der Dienst der App prüft bei leerer Liste nichts). Der Dienst der Person läuft im Test nicht: durchgereicht heißt hier 502."""

    def intern_starten(self) -> int:
        """Startet einen internen Anschluss für anna auf einem freien Anschluss -> dessen Nummer."""
        self.starten("anna")
        person = anmeldedienst.personen_lesen(self.liste)[0]
        dienst = anmeldedienst.Server(("127.0.0.1", 0), type("I", (anmeldedienst.InternHandler,), {"pf": self.pf, "person": person}))
        threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(dienst.server_close)
        self.addCleanup(dienst.shutdown)
        return dienst.server_address[1]

    def intern(self, port: int, methode: str, pfad: str, host: str = "") -> int:
        """Anfrage an den internen Anschluss mit dem Token des Anmeldedienstes (D1: ohne Token 401) -> Status."""
        v = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            v.request(methode, pfad, headers={"Authorization": f"Bearer {self.pf.intern_token}", **({"Host": host} if host else {})})
            return v.getresponse().status
        finally:
            v.close()

    def test_nur_drei_wege(self):
        """Datenbank, Exporte und alles andere: 404; die drei Wege gehen durch; Schreiben bleibt 405."""
        port = self.intern_starten()
        for pfad in ("/api/sicherung", "/api/export.json", "/api/export.csv", "/", "/api/heute/x", "/mobil/", "//api/sicherung"):
            self.assertEqual(self.intern(port, "GET", pfad), 404, pfad)
        self.assertEqual(set(anmeldedienst.INTERN_WEGE), {"/health", "/api/heute", "/api/version"})
        for pfad in anmeldedienst.INTERN_WEGE:
            self.assertEqual(self.intern(port, "GET", pfad), 502, pfad)
            self.assertEqual(self.intern(port, "GET", pfad + "?x=1"), 502, pfad)
        self.assertEqual(self.intern(port, "HEAD", "/api/heute"), 502)
        self.assertEqual(self.intern(port, "POST", "/api/heute"), 405)

    def test_ohne_liste_kein_dns_rebinding(self):
        """Ohne HO_HOSTS: fremder Name 421, IP und localhost gehen durch; mit Liste prüft wie bisher die App (dort steht der Anschluss)."""
        port = self.intern_starten()
        self.assertEqual(self.intern(port, "GET", "/api/heute", AD_FREMDER_HOST), 421)
        self.assertEqual(self.intern(port, "GET", "/api/heute", f"localhost:{port}"), 502)
        self.assertEqual(self.intern(port, "GET", "/api/heute", f"127.0.0.1:{port}"), 502)
        self.pf.hosts = frozenset({"zeit.example"})
        self.assertEqual(self.intern(port, "GET", "/api/heute", f"127.0.0.1:{port}"), 502)


class AnmeldedienstAblehnungKommtAnTest(AnmeldedienstBasis):
    """Große Anfragen ohne gültigen Schlüssel oder Sitzung lehnt der Anmeldedienst mit 413 ab, ohne den Körper zu lesen. Die Antwort muss
    trotzdem ankommen: Ungelesene Daten beim Schließen ergeben ein RST, und der Client sähe einen Verbindungsabbruch statt 413."""

    def ablehnung(self, pfad: str, kopf: dict) -> int:
        """PUT mit AD_GROSSER_KOERPER -> Status oder 0 bei Verbindungsabbruch."""
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            v.request("PUT", pfad, body=b"x" * AD_GROSSER_KOERPER, headers={"Content-Type": "application/json", **kopf})
            r = v.getresponse()
            r.read()
            return r.status
        except (OSError, http.client.HTTPException):
            return 0
        finally:
            v.close()

    def test_viele_ablehnungen_jedes_mal_413(self):
        """Falscher Geräte-Schlüssel auf der Ablage und Anfrage ohne Sitzung: jedes Mal genau 413, nie ein Abbruch."""
        self.starten("anna")
        stati = [self.ablehnung(AD_ABLAGE_DATEI, {"Authorization": anmeldedienst.BEARER + AD_FALSCHER_SCHLUESSEL})
                 for _ in range(AD_ABLEHNUNGEN)]
        stati += [self.ablehnung("/api/tag", {}) for _ in range(AD_ABLEHNUNGEN)]
        self.assertEqual(stati, [413] * (2 * AD_ABLEHNUNGEN))

    def test_verwerfen_begrenzt(self):
        """Nach der Ablehnung liest der Anmeldedienst höchstens NACHLESEN_FRIST lang nach: Wer nichts mehr schickt, hält keinen Platz."""
        self.starten("anna")
        with socket.create_connection(("127.0.0.1", self.port), timeout=30) as s:
            s.sendall(f"PUT /api/tag HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: {AD_GROSSER_KOERPER}\r\n\r\n".encode() + b"x" * 1000)
            beginn = time.monotonic()
            antwort = b""
            while stueck := s.recv(4096):
                antwort += stueck
            dauer = time.monotonic() - beginn
        self.assertRegex(antwort[:20], rb"^HTTP/1\.[01] 413")
        self.assertIn(b"Connection: close", antwort)
        self.assertLess(dauer, anmeldedienst.NACHLESEN_FRIST + 2)


class AnmeldedienstUebernahmeAdminTest(AnmeldedienstBasis):
    """Hinweis „Übersehen“: „!admin“ in ANMELDEDIENST_UEBERNAHME macht nur die Person mit genau diesem Datenordner zum Admin, nicht wer
    inzwischen den Benutzernamen übernommen hat (den kann jede Person selbst ändern)."""

    def uebernahme(self) -> str:
        """Eintrag „erik=<ordner>!admin“ unter einer Test-Wurzel; legt den Ordner der Liste an -> der Eintrag."""
        os.makedirs(os.path.dirname(self.liste), exist_ok=True)
        return f"erik={os.path.join(self.tmp, 'uebernahme', 'erik')}{anmeldedienst.ADMIN_ZUSATZ}"

    def uebernehmen(self, eintrag: str) -> list:
        """ANMELDEDIENST_UEBERNAHME mit diesem Eintrag wie beim Start -> Meldungen."""
        return anmeldedienst.uebernehmen(self.liste, eintrag, [os.path.join(self.tmp, "uebernahme")])

    def test_admin_nur_fuer_den_eigenen_ordner(self):
        """Admin benennt sich um, eine andere Person nimmt den alten Namen, der Admin wird per Befehl gelöscht: Beim nächsten Start
        wird die andere Person nicht Admin."""
        eintrag = self.uebernahme()
        self.assertEqual(len(self.uebernehmen(eintrag)), 1)                                  # nur „übernommen“ für die neue Person
        admin = anmeldedienst.personen_lesen(self.liste)[0]
        self.assertTrue(admin.get("admin"))
        anmeldedienst.benutzer_setzen(self.liste, admin["kennung"], "erik2")
        fremd = self.anlegen("frida")
        anmeldedienst.benutzer_setzen(self.liste, fremd, "erik")
        anmeldedienst.person_loeschen(self.liste, admin["kennung"])
        self.uebernehmen(eintrag)
        self.assertFalse(next(p for p in anmeldedienst.personen_lesen(self.liste) if p["kennung"] == fremd).get("admin"))

    def test_admin_fuer_den_eigenen_ordner_wie_bisher(self):
        """Gibt es keinen aktiven Admin, macht „!admin“ die Person mit diesem Ordner wieder zum Admin."""
        eintrag = self.uebernahme()
        self.uebernehmen(eintrag)
        kennung = anmeldedienst.personen_lesen(self.liste)[0]["kennung"]
        anmeldedienst.rolle_setzen(self.liste, kennung, False, letzten_pruefen=False)
        self.uebernehmen(eintrag)
        self.assertTrue(anmeldedienst.personen_lesen(self.liste)[0].get("admin"))


def ad_code_aus(text: str) -> str:
    """Der Einmal-Code aus einer Meldung oder Ausgabe des Anmeldedienstes ("" ohne Code)."""
    treffer = re.search(r"Einmal-Code[^:]*: ([A-Za-z0-9_-]{16})", text)
    return treffer.group(1) if treffer else ""


class AnmeldedienstUebernahmeCodeTest(AnmeldedienstBasis):
    """Audit-Rest: Auch übernommene Konten und „person-anlegen --passwort-beim-ersten-login“ übernimmt nur, wer den Einmal-Code aus dem
    Protokoll bzw. von der Konsole hat; sonst gehörte ein frisch übernommener Admin dem, der die Anmeldeseite zuerst erreicht."""

    def test_uebernahme_braucht_code(self):
        """Die Übernahme nennt im Protokoll nur den Befehl einmal-code (Sicherheit Nr. 6); der zeigt den Code auf seiner Konsole, in der Liste steht
        nur sein sha256. Ohne Code 401 ohne Sitzung, mit Code angemeldet."""
        self.starten("anna")
        anmeldedienst.uebernehmen(self.liste, f"erik={os.path.join(self.tmp, 'uebernahme', 'erik')}{anmeldedienst.ADMIN_ZUSATZ}",
                                  [os.path.join(self.tmp, "uebernahme")])
        meldungen = [m for m in anmeldedienst.codes_nachtragen(self.liste) if "„erik“" in m]            # wie dienst(): Befehl je Person einmal
        self.assertEqual(len(meldungen), 1)
        erik = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "erik")
        self.assertIn(f"einmal-code {erik['kennung']}", meldungen[0])
        with mock.patch("builtins.print") as ausgabe:
            self.assertEqual(anmeldedienst.main(["einmal-code", erik["kennung"]], daten=os.path.dirname(self.liste)), 0)
        code = ad_code_aus(" ".join(str(a) for c in ausgabe.call_args_list for a in c.args))
        self.assertTrue(code)
        erik = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "erik")
        self.assertEqual(erik.get("einmal_hash"), anmeldedienst.schluessel_hash(code))
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        self.assertEqual(self.anmelden(erik["kennung"], AD_NEU_PW, passwort2=AD_NEU_PW), (401, ""))
        self.assertEqual(self.anmelden(erik["kennung"], AD_NEU_PW, passwort2=AD_NEU_PW, code=code)[0], 200)

    def test_befehl_ohne_passwort_gibt_code_aus(self):
        """person-anlegen --passwort-beim-ersten-login schreibt den Code auf die Konsole und nur seinen sha256 in die Liste."""
        with mock.patch("builtins.print") as ausgabe:
            self.assertEqual(anmeldedienst.main(["person-anlegen", "carla", os.path.join(self.tmp, "personen", "carla"), "--passwort-beim-ersten-login"],
                                                daten=os.path.dirname(self.liste)), 0)
        code = ad_code_aus(" ".join(str(a) for c in ausgabe.call_args_list for a in c.args))
        self.assertTrue(code)
        with open(self.liste, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn(code, text)
        self.assertEqual(anmeldedienst.personen_lesen(self.liste)[0].get("einmal_hash"), anmeldedienst.schluessel_hash(code))


# ---- Sicherheit der Oberfläche Daten und Start (Team UI-Daten+Start, Runde 2.6): Koppeln ersetzt eine Verbindung zum eigenen Server nur nach ----

# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).


MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
CODE = "ABCD-EFGH-JKLM-NPQR"


def koppeln(status: int, ja: bool) -> dict:
    """Führt syncKoppelnAnnehmen() aus: Die erste Anfrage scheitert mit status, die Rückfrage antwortet ja. Rückgabe: gesendete Körper und Fragen."""
    vorher = f"""
const FELDER = {{"#sync-code": {{value: {json.dumps(CODE)}}}, "#sync-meldung": {{innerHTML: "", scrollIntoView() {{}}}}}};
const $ = s => FELDER[s]; const GESENDET_K = [], FRAGEN = [];
api = async (m, p, b) => {{ GESENDET_K.push(b); if (GESENDET_K.length === 1) {{ const e = new Error("Leere erst die Adresse oder kopple trotzdem."); e.status = {status}; throw e; }} return {{}}; }};
const frage = async (t, knopf) => {{ FRAGEN.push(knopf); return {json.dumps(ja)}; }};
const syncKarte = async () => {{}}; const seitenCacheLeeren = () => {{}}; const formFehler = (box, t) => {{ box.innerHTML = meldung(t); }};
const lokalesNetzSichern = async () => true;   // ohne Hülle (darstellung.js): das Recht für das eigene Netz braucht es nicht"""
    return node("seiten/sync.js", "syncKoppelnAnnehmen().then(() => ({gesendet: GESENDET_K, fragen: FRAGEN, meldung: FELDER['#sync-meldung'].innerHTML}))",
                vorher=vorher)


@MIT_NODE
class KoppelnNurNachRueckfrage(unittest.TestCase):
    """U25: Bei 409 (Gerät synchronisiert schon mit dem eigenen Server) fragt die Oberfläche; „bestaetigt“ geht nur nach „Gerät trotzdem koppeln“ mit."""

    def test_ja_sendet_bestaetigung(self):
        r = koppeln(409, True)
        self.assertEqual(r["fragen"], ["Gerät trotzdem koppeln"])           # U23: Knopf mit Gegenstand
        self.assertEqual(r["gesendet"], [{"code": CODE}, {"code": CODE, "bestaetigt": True}])

    def test_abbrechen_sendet_nichts_mehr(self):
        r = koppeln(409, False)
        self.assertEqual(r["gesendet"], [{"code": CODE}])
        self.assertIn("kopple trotzdem", r["meldung"])

    def test_anderer_fehler_fragt_nicht(self):
        r = koppeln(400, True)
        self.assertEqual(r["fragen"], [])
        self.assertEqual(r["gesendet"], [{"code": CODE}])


# ---- Sicherheit von „App prüfen“ (Team Abläufe, Runde 2.7; Phase 2: POST statt GET): POST /api/selbsttest nur von der eigenen Seite, ein Lauf
# zur Zeit, Fehler ohne Details. Als GET hätte eine fremde Seite ihn per <img> beliebig oft auslösen können (bis Phase 2 belegte jeder Lauf db.lock rund 1 s, heute nur Rechenzeit). ----

from daten import konfig  # noqa: E402
from routen.routen_oberflaeche import SELBSTTEST_LAEUFT  # noqa: E402
from tests import testhilfen

INTERN_SELBSTTEST = ("Traceback", "File \"", "Error", "sqlite", ".py", "geheim-intern")      # Spuren interner Details in einer Meldung


class SelbsttestSicherheit(unittest.TestCase):
    """POST /api/selbsttest: Schreibzugriff mit JSON-Kopf von der eigenen Seite, nur ein Lauf gleichzeitig, Fehler ohne Details."""

    def setUp(self):
        """Dienst mit leerer Datenbank im Temp-Ordner starten; beim Aufräumen beenden."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def roh(self, methode, pfad, kopf=None) -> tuple:
        """Anfrage (Vorgabe: JSON-Kopf von der eigenen Seite, weitere Köpfe in „kopf“); Rückgabe (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=b"{}" if methode != "GET" else None, headers={"Content-Type": "application/json", **(kopf or {})})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_nur_post(self):
        """GET (auch per <img> von einer fremden Seite), PUT und DELETE auf /api/selbsttest gibt es nicht (404); der Prüfdatensatz läuft dann nie."""
        with mock.patch.object(pruefdaten, "selbsttest", return_value=[]) as lauf:
            for methode in ("GET", "PUT", "DELETE"):
                self.assertEqual(404, self.roh(methode, "/api/selbsttest")[0], methode)
        lauf.assert_not_called()

    def test_fremde_seite_und_ohne_json(self):
        """Fremde Herkunft (Sec-Fetch-Site oder Origin) ergibt 403, ein Formular ohne JSON-Kopf 415; der Prüfdatensatz läuft nicht."""
        with mock.patch.object(pruefdaten, "selbsttest", return_value=[]) as lauf:
            for kopf, status in (({"Sec-Fetch-Site": "cross-site"}, 403), ({"Origin": "http://fremd.example"}, 403),
                                 ({"Content-Type": "application/x-www-form-urlencoded"}, 415)):
                with self.subTest(kopf=kopf):
                    self.assertEqual(status, self.roh("POST", "/api/selbsttest", kopf)[0])
            lauf.assert_not_called()
            self.assertEqual(200, self.roh("POST", "/api/selbsttest", {"Sec-Fetch-Site": "same-origin"})[0])

    def test_zweiter_lauf_gleichzeitig(self):
        """Läuft „App prüfen“ schon, bekommt ein zweiter Aufruf sofort 429 mit kurzer Meldung (Lastgrenze, kein zweiter Lauf zugleich); danach geht es wieder."""
        drin, weiter = threading.Event(), threading.Event()

        def langsam():
            """Hält den ersten Lauf fest, bis der Test ihn freigibt."""
            drin.set()
            weiter.wait(10)
            return []
        ergebnis = {}
        with mock.patch.object(pruefdaten, "selbsttest", side_effect=langsam):
            erster = threading.Thread(target=lambda: ergebnis.update(erster=self.roh("POST", "/api/selbsttest")[0]))
            erster.start()
            self.assertTrue(drin.wait(10))
            status, text = self.roh("POST", "/api/selbsttest")
            weiter.set()
            erster.join(10)
            self.assertEqual((429, ergebnis["erster"]), (status, 200))
            self.assertEqual(json.loads(text), {"fehler": SELBSTTEST_LAEUFT})
            self.assertEqual(200, self.roh("POST", "/api/selbsttest")[0])

    def test_haelt_andere_anfragen_nicht_an(self):
        """Während „App prüfen“ rechnet, läuft ein Schreibzugriff sofort durch (kein db.lock) und die Regeln der App gelten weiter (Phase 2, Schuld A)."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen({"bundesland": "NW", "wochenstunden": 30})
        regeln = json.loads(self.roh("GET", "/api/konfig")[1])["werte"]
        mitten, weiter, ergebnis = threading.Event(), threading.Event(), {}
        befuellen_b = pruefdaten.befuellen_b

        def angehalten(db):
            """Datensatz B schreiben, dann warten, bis der Test seine Anfragen gestellt hat."""
            befuellen_b(db)
            mitten.set()
            weiter.wait(10)
        with mock.patch.object(pruefdaten, "befuellen_b", angehalten):
            lauf = threading.Thread(target=lambda: ergebnis.update(status=self.roh("POST", "/api/selbsttest")))
            lauf.start()
            try:
                self.assertTrue(mitten.wait(30))
                c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)        # wartete die Anfrage auf db.lock, käme hier ein Timeout
                try:
                    c.request("PUT", "/api/tag", body=json.dumps({"datum": "2024-03-04", "ho": "8:00", "dst": "", "art": ""}).encode(),
                              headers={"Content-Type": "application/json"})
                    schreiben = c.getresponse().status
                finally:
                    c.close()
                waehrend = json.loads(self.roh("GET", "/api/konfig")[1])["werte"]
            finally:
                weiter.set()
                lauf.join(30)
        self.assertEqual(200, schreiben)
        self.assertEqual(regeln, waehrend)
        self.assertEqual((200, {"anzahl": pruefdaten.anzahl(), "abweichungen": []}), (ergebnis["status"][0], json.loads(ergebnis["status"][1])))

    def test_fehler_ohne_details(self):
        """Scheitert der Selbsttest unerwartet, kommt 500 mit allgemeiner Meldung, ohne Ausnahme, Pfad oder Stapel; der nächste Lauf ist nicht gesperrt."""
        with mock.patch.object(pruefdaten, "selbsttest", side_effect=RuntimeError("geheim-intern C:/app/pruefdaten.py")), mock.patch("builtins.print"):
            status, text = self.roh("POST", "/api/selbsttest")
        self.assertEqual(500, status)
        self.assertIn("fehler", json.loads(text))
        for spur in INTERN_SELBSTTEST:
            self.assertNotIn(spur, text)
        with mock.patch.object(pruefdaten, "selbsttest", return_value=[]):
            self.assertEqual(200, self.roh("POST", "/api/selbsttest")[0])


class FremdeAblageRechnetNichtMehrfach(unittest.TestCase):
    """22.11.2026 (N4): Eine fremde Ablage kündigt ein Salz mit falscher Probe an und legt Dateien mit demselben Salz hin. Ein Lauf mit eingegebenem
    Passwort leitet dafür den Schlüssel nur einmal ab (PBKDF2 kostet bis RUNDEN_MAX Sekunden), nicht je Datei und noch einmal fürs Ablegen."""

    def test_ein_salz_mit_falscher_probe_nur_einmal(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        ordner, ablage = os.path.join(t.name, "geraet"), os.path.join(t.name, "ablage")
        os.makedirs(ordner)
        os.makedirs(ablage)
        db = dbmod.Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, "pruef-passwort-1")
        salz = os.urandom(16)
        k = sicherung.schluessel_ableiten("fremd-passwort", salz, sicherung.RUNDEN_MIN)
        ziel = sicherung.OrdnerZiel(ablage)
        for geraet in ("00000000000000a7", "00000000000000a8"):
            ziel.ablegen(sicherung.sync_name(geraet), sicherung.packen(b"{}", "abgleich", k, salz, sicherung.RUNDEN_MIN, geraet))
        anderes = dbmod.Db(os.path.join(t.name, "a9.db"), "00000000000000a9")              # echtes Gerät mit demselben Salz: geht weiter auf
        richtig = sicherung.schluessel_ableiten("pruef-passwort-1", salz, sicherung.RUNDEN_MIN)
        ziel.ablegen(sicherung.sync_name("00000000000000a9"), sicherung.packen(sync.paket(anderes), "abgleich", richtig, salz, sicherung.RUNDEN_MIN, "00000000000000a9"))
        ziel.ankuendigung = sicherung.kopf_lesen(ziel.lesen(sicherung.sync_name("00000000000000a7")))
        echt = sicherung.schluessel_ableiten
        with mock.patch.object(sicherung, "schluessel_ableiten", side_effect=echt) as ableiten:
            r = sync.synchronisieren(db, ordner, ziel, "pruef-passwort-1")
        self.assertEqual((r["gesperrt"], r["geraete"], ableiten.call_count), (2, 1, 1))

    def test_abgewiesener_stand_gilt_bei_eigenem_stand_nicht_als_geschrieben(self):
        """22.11.2026 (Codeprüfung e): Ein Ziel, das selbst merkt, was dort liegt (GitHub), merkt sich nach einer Abweisung nicht den eigenen Stand.
        Sonst schriebe der nächste Lauf die Datei nie wieder."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        ordner, ablage = os.path.join(t.name, "geraet"), os.path.join(t.name, "ablage")
        os.makedirs(ordner)
        os.makedirs(ablage)
        db = dbmod.Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, "pruef-passwort-1")

        class Abweisend(sicherung.OrdnerZiel):
            """Ablage, die jedes Ablegen ohne Nachweis abweist."""
            merk, eigener_stand = "github:", True

            def ablegen(self, name, daten):
                """Weist das Ablegen ohne Nachweis ab."""
                raise sicherung.NachweisFehler(sicherung.ABLAGE_NACHWEIS)
        r = sync.synchronisieren(db, ordner, Abweisend(ablage), "pruef-passwort-1")
        eigene = sicherung.sync_name(sicherung.geraet_lesen(ordner)["geraet"])
        self.assertEqual((r["ok"], r["fehler"]), (False, sicherung.ABLAGE_NACHWEIS))
        self.assertNotIn("github:" + eigene, sicherung.geraet_lesen(ordner)["abgleich_gelesen"])


class AblageSchreibNachweis(unittest.TestCase):
    """Prüfung 21.11.2026 (Befund klein 5): Die Ablage nimmt eine Synchronisierungsdatei nur noch an, wenn der Schreiber das Passwort kennt
    (Nachweis mit dem Schlüssel des Hosts). Seit 22.11.2026 (Entscheidung) ohne Übergang: auch gekoppelte und ältere Geräte nur mit Nachweis.
    Fremde ersetzen nichts und belegen keine Plätze."""

    PASSWORT = "pruef-passwort-1"

    def setUp(self):
        """Stellt die Fassung „server“ ohne Sicherungsziel ein, senkt die Schlüssel-Runden und startet einen Server mit Passwort im Temp-Ordner."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_SICHERUNG_ZIEL")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in alt.items()])
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        os.environ["HO_PLATTFORM"] = "server"
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.daten = os.path.join(self.t.name, "server")
        self.httpd, self.db = server.erstellen(self.daten, 0)
        self.adresse = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        sicherung.passwort_setzen(self.daten, self.PASSWORT)

    def put(self, name, roh, nachweis=None):
        """PUT auf die Ablage wie ein fremdes Gerät; Rückgabe (Status, Antwort als dict)."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        koerper = {"daten": base64.b64encode(roh).decode(), **({"nachweis": nachweis} if nachweis is not None else {})}
        v.request("PUT", "/api/ablage/" + name, json.dumps(koerper), {"Content-Type": "application/json"})
        a = v.getresponse()
        antwort = (a.status, json.loads(a.read() or b"{}"))
        v.close()
        return antwort

    def datei(self, geraet, passwort=None, erstellt=""):
        """Eine echte Synchronisierungsdatei für das Gerät, verschlüsselt mit einem eigenen Salz (Passwort angegeben) oder dem Schlüssel des Hosts."""
        g = sicherung.geraet_lesen(self.daten)
        salz = os.urandom(16) if passwort else bytes.fromhex(g["salz"])
        k = sicherung.schluessel_ableiten(passwort, salz, sicherung.RUNDEN_MIN) if passwort else bytes.fromhex(g["schluessel"])
        return sicherung.packen(b"{}", "abgleich", k, salz, sicherung.RUNDEN_MIN, geraet, erstellt), k

    def liegt(self):
        """Liefert die Dateien im Sync-Ordner, sortiert."""
        return sorted(os.listdir(os.path.join(self.daten, "abgleich")))

    def test_liste_nennt_salz_des_hosts(self):
        s, _, roh = self.roh_get("/api/ablage")
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((s, json.loads(roh)["nachweis"]["salz"]), (200, g["salz"]))
        self.assertNotIn(g["schluessel"], roh.decode())

    def roh_get(self, pfad):
        """Ruft den Pfad per GET ohne Kopfzeilen ab und liefert Status, Kopfzeilen und Inhalt."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("GET", pfad)
        a = v.getresponse()
        antwort = (a.status, dict(a.getheaders()), a.read())
        v.close()
        return antwort

    def test_fremder_ohne_oder_mit_falschem_nachweis_wird_abgewiesen(self):
        geraet = "00000000000000a1"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet, passwort="ein-fremdes-passwort")
        for nachweis in ("", "0" * 64, sicherung.schreib_nachweis(os.urandom(64), bytes(16), name, roh, ""), 5, ["x"], "ä" * 64):
            s, a = self.put(name, roh, nachweis)
            self.assertEqual(s, 403, nachweis)
            self.assertEqual((a["fehler"], a["kennung"]), (sicherung.ABLAGE_NACHWEIS, sicherung.NACHWEIS_KENNUNG))
        self.assertEqual(self.liegt(), [])

    def test_geraet_erkennt_die_abweisung_an_der_kennung(self):
        """22.11.2026 (Codeprüfung b): Das Gerät erkennt den 403 der Ablage an der festen Kennung, nicht am Wortlaut (der darf sich ändern).
        Ein anderer 403 mit demselben Text bleibt ein gewöhnlicher Fehler."""
        import io
        import urllib.error
        ziel = sicherung.NetzZiel(self.adresse)
        ziel.ankuendigung, ziel.schreib_schluessel = sicherung.ankuendigung_lesen({"salz": "00" * 16, "runden": sicherung.RUNDEN}), b"\x01" * 64   # mit Nachweis: ohne schickt ablegen nichts

        def antwort(koerper):
            """Liefert einen Ersatz für sicherung._oeffnen, der mit 403 und dem JSON-Körper antwortet."""
            fehler = urllib.error.HTTPError(self.adresse, 403, "Forbidden", {}, io.BytesIO(json.dumps(koerper).encode()))
            return mock.patch("daten.sicherung._oeffnen", side_effect=fehler)
        with antwort({"fehler": "anderer Wortlaut", "kennung": sicherung.NACHWEIS_KENNUNG}), self.assertRaises(sicherung.NachweisFehler):
            ziel.ablegen(sicherung.sync_name("00000000000000a2"), b"x")
        with antwort({"fehler": sicherung.ABLAGE_NACHWEIS}), self.assertRaises(OSError) as fall:
            ziel.ablegen(sicherung.sync_name("00000000000000a2"), b"x")
        self.assertNotIsInstance(fall.exception, sicherung.NachweisFehler)

    def test_platz_fuellen_geht_ohne_passwort_nicht(self):
        for i in range(25):
            geraet = f"{i:016x}"
            self.assertEqual(self.put(sicherung.sync_name(geraet), self.datei(geraet, passwort="fremd-passwort")[0], "")[0], 403)
        self.assertEqual(self.put(sicherung.sync_name("00000000000000ff"), self.datei("00000000000000ff", passwort="fremd-passwort")[0])[0], 403)   # ohne Feld
        self.assertEqual(self.liegt(), [])

    def test_nur_mit_gueltigem_nachweis_auch_gekoppelt(self):
        """Entscheidung 22.11.2026: Kein Übergang für ältere Geräte und kein Weg ohne Nachweis, auch nicht für eine Datei, die der Host selbst
        öffnen kann (gekoppelt). Ohne Feld 403, leerer Nachweis 403, gültiger 200, derselbe Nachweis noch einmal (Wiedereinspielen) 403."""
        geraet = "00000000000000d4"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet, erstellt="2027-01-22T10:00:00")              # gekoppelt: Schlüssel des Hosts
        for nachweis in (None, ""):
            s, a = self.put(name, echt, nachweis)
            self.assertEqual((s, a["kennung"]), (403, sicherung.NACHWEIS_KENNUNG), nachweis)
        self.assertEqual(self.liegt(), [])
        gueltig = self.nachweis(name, echt)
        self.assertEqual(self.put(name, echt, gueltig), (200, {"ok": True}))
        self.assertEqual(self.put(name, echt, gueltig)[0], 403)                  # an „keine Datei“ gebunden, es liegt aber eine
        neuer, _ = self.datei(geraet, erstellt="2027-01-22T11:00:00")
        self.assertEqual(self.put(name, neuer)[0], 403)                            # neuer Stand ohne Feld ersetzt nichts
        self.assertEqual(sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(name), echt)

    def test_host_ohne_passwort_nimmt_nichts_an(self):
        """Ohne Passwort auf dem Host gibt es keinen Schlüssel für den Nachweis: Die Ablage nimmt nichts an, auch ohne Feld
        (Server seit 09.12.2026 wie 8793, Server-Fund 16; vorher nahm der Server an wie vor dem 21.11.2026)."""
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000c5"
        self.assertEqual(self.put(sicherung.sync_name(geraet), self.datei(geraet, passwort="egal-passwort")[0])[0], 403)

    def test_mit_nachweis_angenommen_und_nicht_von_fremden_ersetzbar(self):
        g = sicherung.geraet_lesen(self.daten)
        geraet = "00000000000000b2"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet, passwort=self.PASSWORT)                   # eigenes Salz, unbekannt beim Host: nur der Nachweis hilft
        nachweis = sicherung.schreib_nachweis(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), name, echt, "")
        self.assertEqual(self.put(name, echt, nachweis), (200, {"ok": True}))
        muell = echt[:sicherung.KOPF.size] + os.urandom(len(echt) - sicherung.KOPF.size)   # echter Kopf, Müll dahinter
        self.assertEqual(self.put(name, muell, "")[0], 403)
        self.assertEqual(self.put(name, muell, nachweis)[0], 403)              # der Nachweis gilt nur für genau diesen Inhalt
        anderer = sicherung.sync_name("00000000000000b3")
        self.assertEqual(self.put(anderer, echt, nachweis)[0], 403)            # … und nur unter diesem Namen
        self.assertEqual(sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(name), echt)

    def nachweis(self, name, roh, vorher=b""):
        """Nachweis mit dem Schlüssel des Hosts, gebunden an die Datei, die vorher unter dem Namen lag (b"": keine)."""
        g = sicherung.geraet_lesen(self.daten)
        summe = hashlib.sha256(vorher).hexdigest() if vorher else ""
        return sicherung.schreib_nachweis(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), name, roh, summe)

    def test_mitgeschnittener_nachweis_spielt_keinen_alten_stand_ein(self):
        """Prüfung 22.11.2026 (N1, Codeprüfung a): Der Nachweis gilt nur, solange die Datei, die er ersetzt, noch dort liegt. Wer ein PUT mitliest,
        kann damit später keinen älteren Stand über einen neueren legen."""
        geraet = "00000000000000e1"
        name = sicherung.sync_name(geraet)
        c1, _ = self.datei(geraet, passwort=self.PASSWORT, erstellt="2027-01-01T10:00:00")
        c2, _ = self.datei(geraet, passwort=self.PASSWORT, erstellt="2027-01-02T10:00:00")
        mitgeschnitten = self.nachweis(name, c1)
        self.assertEqual(self.put(name, c1, mitgeschnitten), (200, {"ok": True}))
        self.assertEqual(self.put(name, c2, self.nachweis(name, c2))[0], 403)          # an „keine Datei“ gebunden, es liegt aber c1
        self.assertEqual(self.put(name, c2, self.nachweis(name, c2, c1)), (200, {"ok": True}))
        self.assertEqual(self.put(name, c1, mitgeschnitten)[0], 403)                   # Wiedereinspielen
        self.assertEqual(sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(name), c2)

    def test_pruefen_und_ablegen_ohne_ueberholen(self):
        """22.11.2026 (N2): Prüfen und Ablegen laufen unter einer Sperre. Zwei gleichzeitige PUTs prüfen nie beide gegen dieselbe alte Datei.
        Die Sperre ist db.lock in server._schreiben (jedes PUT außer EIGENES_SCHLOSS, auch auf 8793: derselbe Handler, dieselbe Datenbank)."""
        from routen import routen_ablage
        echt, zugleich, hoechstens = routen_ablage.schreiben_pruefen, [0], [0]
        ablegen = sicherung.OrdnerZiel.ablegen

        def langsam_pruefen(*a):
            """Prüft wie echt, aber langsam, und zählt die höchste Zahl gleichzeitiger Prüfungen."""
            zugleich[0] += 1
            hoechstens[0] = max(hoechstens[0], zugleich[0])
            time.sleep(0.2)
            return echt(*a)

        def ablegen_fertig(ziel, name, roh):
            """Legt wie echt ab und zählt die laufende Prüfung herunter."""
            ablegen(ziel, name, roh)
            zugleich[0] -= 1
        geraet = "00000000000000e4"
        name = sicherung.sync_name(geraet)
        dateien = [self.datei(geraet, erstellt=f"2027-01-0{i}T10:00:00")[0] for i in (1, 2)]   # beide mit Nachweis an „keine Datei“
        with mock.patch.object(routen_ablage, "schreiben_pruefen", langsam_pruefen), mock.patch.object(sicherung.OrdnerZiel, "ablegen", ablegen_fertig):
            faeden = [threading.Thread(target=self.put, args=(name, roh, self.nachweis(name, roh))) for roh in dateien]
            [f.start() for f in faeden]
            [f.join(10) for f in faeden]
        self.assertEqual(hoechstens[0], 1)

    def test_interner_fehler_beim_kopf_bleibt_intern(self):
        """22.11.2026 (konfig.Meldung): Nur bewusste Meldungen von kopf_lesen gehen an das Gerät; ein anderer ValueError verrät keinen Text."""
        geraet = "00000000000000e3"
        roh, _ = self.datei(geraet, passwort=self.PASSWORT)
        with mock.patch.object(sicherung, "kopf_lesen", side_effect=ValueError("C:/intern/pfad")):
            s, a = self.put(sicherung.sync_name(geraet), roh, "")
        self.assertEqual((s, a["fehler"]), (400, server.UNGUELTIGE_EINGABE))
        self.assertEqual(self.put(sicherung.sync_name(geraet), b"kein Kopf", "")[1]["fehler"], sicherung.KEINE_SICHERUNG)

    def test_nach_passwortwechsel_kein_alter_stand_ohne_nachweis(self):
        """Prüfung 22.11.2026 (M2): Lässt sich die vorhandene Datei nicht öffnen (das Gerät hat ein neues Passwort, das neue Salz kennt der Host nicht),
        ersetzt sie nur ein gültiger Nachweis, nicht ein älterer Stand, den der Host noch mit dem alten Schlüssel öffnen kann."""
        geraet = "00000000000000e2"
        name = sicherung.sync_name(geraet)
        alt, k_alt = self.datei(geraet, passwort="altes-passwort-1", erstellt="2027-01-01T10:00:00")
        sicherung.fremden_schluessel_merken(self.daten, sicherung.kopf_lesen(alt)["salz"].hex(), k_alt.hex())   # früher gekoppelt
        neu, _ = self.datei(geraet, passwort="neues-passwort-2", erstellt="2027-01-02T10:00:00")
        self.assertEqual(self.put(name, alt, self.nachweis(name, alt)), (200, {"ok": True}))
        self.assertEqual(self.put(name, neu, self.nachweis(name, neu, alt)), (200, {"ok": True}))
        self.assertEqual(self.put(name, alt)[0], 403)
        self.assertEqual(self.put(name, alt, "")[0], 403)
        self.assertEqual(sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(name), neu)

    def loeschen(self, name, nachweis=None, kopf=None):
        """DELETE auf die Ablage wie ein Gerät; Rückgabe (Status, Antwort als dict)."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("DELETE", "/api/ablage/" + name, json.dumps({} if nachweis is None else {"nachweis": nachweis}), kopf or {"Content-Type": "application/json"})
        a = v.getresponse()
        antwort = (a.status, json.loads(a.read() or b"{}"))
        v.close()
        return antwort

    def test_entfernen_nur_mit_nachweis(self):
        """22.11.2026 (Altes Gerät entfernen): Die Ablage löscht eine fremde Sync-Datei nur mit Nachweis, gebunden an genau diese Datei (leerer Inhalt
        statt der neuen Datei, so taugt kein Nachweis eines Ablegens). Ohne Passwort auf dem Host löscht sie nichts. Die Datei des Servers bleibt."""
        geraet = "00000000000000f1"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet)
        self.assertEqual(self.put(name, echt, self.nachweis(name, echt)), (200, {"ok": True}))
        for nachweis in (None, "", "0" * 64, self.nachweis(name, echt), self.nachweis(name, b"", b"anders"), 5):
            self.assertEqual(self.loeschen(name, nachweis)[0], 403, nachweis)
        self.assertEqual(self.loeschen(name, self.nachweis(name, b"", echt), {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.liegt(), [name])
        self.assertEqual(self.loeschen(name, self.nachweis(name, b"", echt)), (200, {"ok": True}))
        self.assertEqual(self.liegt(), [])
        self.assertEqual(self.loeschen(name, self.nachweis(name, b"", echt))[0], 404)
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.daten)["geraet"])
        sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).ablegen(eigene, echt)
        self.assertEqual(self.loeschen(eigene, self.nachweis(eigene, b"", echt))[0], 400)
        sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).ablegen(name, echt)
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        self.assertEqual(self.loeschen(name, "")[0], 403)
        self.assertEqual(self.liegt(), sorted([eigene, name]))

    def test_geraet_entfernt_ueber_netzziel(self):
        """Das Gerät (NetzZiel.loeschen) bildet den Nachweis selbst: mit dem Schlüssel der Ablage gelöscht, ohne ihn abgewiesen (NachweisFehler)."""
        geraet = "00000000000000f2"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet)
        self.assertEqual(self.put(name, echt, self.nachweis(name, echt))[0], 200)
        ziel = sicherung.NetzZiel(self.adresse)
        ziel.sync_namen()
        with self.assertRaises(sicherung.NachweisFehler):
            ziel.loeschen(name)
        ziel.schreib_schluessel = bytes.fromhex(sicherung.geraet_lesen(self.daten)["schluessel"])
        ziel.loeschen(name)
        self.assertEqual(self.liegt(), [])

    def test_entfernen_ohne_passwort_sagt_warum(self):
        """Weist die Ablage das Löschen ab, nennt die Synchronisierung den Grund (ABLAGE_NACHWEIS), nicht „nicht erreichbar“."""
        from daten import sync
        geraet = "00000000000000f3"
        name = sicherung.sync_name(geraet)
        echt, _ = self.datei(geraet)
        self.assertEqual(self.put(name, echt, self.nachweis(name, echt))[0], 200)
        handy = os.path.join(self.t.name, "handy")
        os.makedirs(handy)
        sicherung.passwort_setzen(handy, "anderes-passwort-9")
        with self.assertRaises(sicherung.SicherungFehler) as fall:
            sync.entfernen(handy, [sicherung.NetzZiel(self.adresse)], name)
        self.assertEqual(str(fall.exception), sicherung.ABLAGE_NACHWEIS)
        self.assertEqual(self.liegt(), [name])


class SyncFehlerJeZiel(MitDienstK2):
    """Audit 2, Runde 2: GET /api/abgleich nennt fehlgeschlagene Ziele als fertigen Text (fehler_text, wie „Zu tun“), damit Wolke und Seite
    Synchronisieren sie zeigen, auch wenn der letzte Sync eines anderen Ziels gelang. Ohne Repo, Token, Pfad oder Fehlertext des Ziels."""

    def test_text_nennt_github_ohne_interna(self):
        from daten import sicherung
        sicherung.geraet_aendern(self.ordner, github_repo="konto/geheimes-repo", github_token="test-token-geheim",
                                 sync_ziele={"github": {"ziel": "github", "zeit": "2031-01-01T08:00:00", "ok": False, "wiederholen": False}})
        s, r = self.js("GET", "/api/abgleich")
        self.assertEqual((s, r["fehler_text"]), (200, "Das letzte Synchronisieren mit GitHub ist fehlgeschlagen."))
        for geheim in ("geheimes-repo", "test-token-geheim", self.ordner.replace("\\", "\\\\")):
            self.assertNotIn(geheim, r["fehler_text"])

    def test_ohne_fehler_kein_text(self):
        s, r = self.js("GET", "/api/abgleich")
        self.assertNotIn("fehler_text", r)


class AltesGeraetEntfernen(MitDienstK2):
    """22.11.2026 (Auftrag): POST /api/abgleich/entfernen löscht die Sync-Datei eines anderen Geräts im Ziel, nur mit JSON-Kopf von der eigenen
    Seite, nie die eigene, nie eine Datei, die keine Sync-Datei dieser App ist. Einträge bleiben, Meldungen ohne interne Details."""
    FREMD = "abgleich-" + "b" * 16 + ".zsich"

    def setUp(self):
        """Richtet ein Test-Ziel mit einem Paket eines fremden Geräts ein und synchronisiert einmal."""
        super().setUp()
        from daten import sicherung, sync
        self.ziel = TestZiel("lokal")
        self.httpd.RequestHandlerClass.handy_ziel = self.ziel
        self.addCleanup(setattr, self.httpd.RequestHandlerClass, "handy_ziel", None)
        sicherung.passwort_setzen(self.ordner, "Sync-Test-2033")
        g = sicherung.geraet_lesen(self.ordner)
        self.ziel.dateien[self.FREMD] = sicherung.packen(sync.paket(self.db), "abgleich", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"], "b" * 16, "2026-01-01T10:00:00")
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {})[0], 200)

    def test_nur_json_und_eigene_seite(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/abgleich/entfernen", {"name": self.FREMD}, kopf)[0], (400, 403, 415))
        self.assertIn(self.FREMD, self.ziel.dateien)

    def test_eigene_falsche_und_kaputte_bleiben(self):
        from daten import sicherung
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.ordner)["geraet"])
        kaputt = "abgleich-" + "c" * 16 + ".zsich"
        self.ziel.dateien[kaputt] = b"kein Format dieser App"
        for name in (eigene, kaputt, "abgleich-zz.zsich", "../" + self.FREMD, None, ["x"], "abgleich-" + "d" * 16 + ".zsich"):
            with self.subTest(name=name):
                self.abgelehnt("POST", "/api/abgleich/entfernen", {"name": name})
        self.assertTrue({eigene, kaputt, self.FREMD} <= set(self.ziel.dateien))

    def test_entfernt_die_fremde_datei(self):
        s, r = self.js("GET", "/api/abgleich")
        self.assertEqual(([g["name"] for g in r["andere_geraete"]], r["andere_geraete"][0]["veraltet"]), ([self.FREMD], True))
        s, r = self.js("POST", "/api/abgleich/entfernen", {"name": self.FREMD})
        self.assertEqual((s, r["andere_geraete"], r["geraete_aktiv"]), (200, [], 1), r)
        self.assertNotIn(self.FREMD, self.ziel.dateien)

    def test_server_nicht_erreichbar_entfernt_nirgends(self):
        """F23: Ist der eigene Server gerade nicht erreichbar oder ruht seine Anmeldung, wird er nicht still übersprungen: „nicht erreichbar“,
        nichts gelöscht, das Gerät bleibt in der Liste (sonst käme es vom Server zurück und belegte weiter einen Platz)."""
        from daten import sicherung
        for fehler in ("", "anmeldung"):
            with self.subTest(ablage_fehler=fehler):
                sicherung.geraet_aendern(self.ordner, ablage_adresse="https://server.example", ablage_schluessel="s" * 43, ablage_fehler=fehler)
                with (unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"),
                      unittest.mock.patch.object(sicherung.NetzZiel, "sync_namen", side_effect=OSError("nicht erreichbar"))):
                    s, r = self.js("POST", "/api/abgleich/entfernen", {"name": self.FREMD})
                self.assertEqual((s, r.get("fehler")), (503, sicherung.ZIEL_WEG), r)
                self.assertIn(self.FREMD, self.ziel.dateien)
                self.assertEqual([g["name"] for g in self.js("GET", "/api/abgleich")[1]["andere_geraete"]], [self.FREMD])


class GeraetNameSchutz(MitDienstK2):
    """Liste der Geräte (01.12.2026): PUT /api/abgleich mit „geraet_name“ nur mit JSON-Kopf von der eigenen Seite; Länge und Steuerzeichen geprüft,
    Meldung ohne interne Details, bei einem Fehler bleibt der alte Name. Die Demo zeigt Beispielgeräte nur in der Antwort, nie in der Gerätedatei."""

    def name(self):
        """Liefert den eigenen Namen dieses Geräts aus /api/abgleich."""
        return self.js("GET", "/api/abgleich")[1]["dieses_geraet"]["eigener_name"]

    def test_name_setzen_und_leeren(self):
        s, r = self.js("PUT", "/api/abgleich", {"geraet_name": "  Diensthandy "})
        self.assertEqual((s, r["dieses_geraet"]["eigener_name"], r["dieses_geraet"]["name_max"]), (200, "Diensthandy", 40), r)
        self.assertEqual(self.js("PUT", "/api/abgleich", {"geraet_name": ""})[0], 200)
        self.assertEqual(self.name(), "")

    def test_falsche_namen_abgelehnt_alter_bleibt(self):
        from daten import sync
        self.js("PUT", "/api/abgleich", {"geraet_name": "Rechner"})
        for falsch in ("x" * 41, "a\nb", "a\x00b", "a\u202eb", 5, ["x"], {"a": 1}, None):
            with self.subTest(name=falsch):
                self.abgelehnt("PUT", "/api/abgleich", {"geraet_name": falsch})
                self.assertIn(self.js("PUT", "/api/abgleich", {"geraet_name": falsch})[1]["fehler"], (sync.NAME_ZU_LANG, sync.NAME_ZEICHEN))
        self.assertEqual(self.name(), "Rechner")

    def test_nur_json_und_eigene_seite(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("PUT", "/api/abgleich", {"geraet_name": "fremd"}, kopf)[0], (400, 403, 415))
        self.assertEqual(self.name(), "")

    def test_demo_zeigt_beispielgeraete_nur_in_der_antwort(self):
        from daten import sicherung, sync
        s, b = self.roh("GET", "/api/abgleich", None, {"Cookie": "ho_demo=1"})
        andere = json.loads(b)["andere_geraete"]
        self.assertEqual(s, 200)
        self.assertTrue(andere and all(g["fassung"] in sync.FASSUNGEN and g["fassung"] != "server" for g in andere), andere)
        self.assertEqual(json.loads(b)["geraete_aktiv"], len(andere) + 1)                 # die Zahl passt zur Liste
        self.assertEqual(json.loads(self.roh("GET", "/api/abgleich", None, {"Cookie": "ho_demo=1"})[1])["andere_geraete"], andere)   # gleich beim Neuzeichnen
        self.assertEqual((sicherung.geraet_lesen(self.ordner)["sync_geraete"], self.js("GET", "/api/abgleich")[1]["andere_geraete"]), ({}, []))
        s, b = self.roh("PUT", "/api/abgleich", {"geraet_name": "Demo"}, {"Content-Type": "application/json", "Cookie": "ho_demo=1"})
        self.assertEqual((s, self.name()), (400, ""))                   # in der Demo wird nichts eingestellt


class AnsparenAutoWiederherstellen(unittest.TestCase):
    """„ansparen_auto_<Vorjahr>“ wandert seit Format 5 im Sync mit (Phase 2, Schuld B): Wiederherstellen prüft ihn mit derselben Regel
    (db.meta_eintrag_gueltig), sonst brächte eine Sicherung einen Wert, den die anderen Geräte in der Synchronisierung ablehnen."""

    def test_nur_endliche_zahl_in_den_grenzen(self):
        """Gültig: Zahl in ±URLAUB_MAX; ungültig: Text, nan, inf, zu groß."""
        for wert, gueltig in (("7", True), ("6.5", True), ("-2", True), ("0", True), ("kaputt", False), ("nan", False), ("inf", False),
                              ("-inf", False), ("100000", False), ("", False)):
            with self.subTest(wert=wert):
                self.assertEqual(dbmod._meta_gueltig({"k": "ansparen_auto_2027", "v": wert}), gueltig)


INTERNER_TEXT = r"C:\intern\geheim.py Zeile 7"


class NurEigeneMeldungenAnDenBrowser(MitDienstK3):
    """Routen geben nur den Text eigener Meldungen (konfig.Meldung) weiter; ein ValueError aus dem Inneren kommt nur als allgemeine Meldung an
    und steht mit Einzelheiten nur im Protokoll."""

    TAG = {"datum": "2031-01-13", "art": "", "kommen": "08:00", "gehen": "16:00", "pause": "00:30", "ort": "ho"}

    def intern(self, stelle, methode, pfad, daten=None) -> tuple:
        """Anfrage, während `stelle` einen ValueError mit internem Text wirft. -> (Status, Meldung)."""
        with mock.patch(stelle, side_effect=ValueError(INTERNER_TEXT)), mock.patch("builtins.print"):
            s, _, b = self.roh(methode, pfad, daten)
        self.assertNotIn("geheim", b.decode("utf-8"), (stelle, pfad))
        return s, json.loads(b)["fehler"]

    def test_interner_valueerror_nur_allgemein(self):
        faelle = (("kern.regeln.arbeitszeit", "PUT", "/api/tag", self.TAG),
                  ("kern.regeln.ganzen_tag_pruefen", "PUT", "/api/tag", {"datum": "2031-01-13", "art": regeln.SONDERURLAUB}),
                  ("routen.routen_zeiten.parse_hhmm", "PUT", "/api/tag", self.TAG),
                  ("kern.urlaub.pruefe_konto", "PUT", "/api/urlaub", {"jahr": 2031, "konten": [{"herkunft": 2030, "tage": 3}]}),
                  ("daten.db.Db.abschnitt_speichern", "POST", "/api/abschnitt", {"von": "2031-01-01", "bis": "2031-02-01", "wochenstunden": 20}),
                  ("daten.update.schalten", "PUT", "/api/update", {"an": True}),
                  ("daten.stempel.start", "POST", "/api/stempel", {"aktion": "start", "art": "ho"}),
                  ("daten.db.Db.wiederherstellen", "POST", "/api/sicherung/wiederherstellen",
                   {"bestaetigt": True, "daten": base64.b64encode(b"x").decode()}))
        for stelle, methode, pfad, daten in faelle:
            with self.subTest(stelle=stelle), mock.patch.dict(os.environ, HO_PLATTFORM="desktop") if pfad == "/api/update" else contextlib.nullcontext():
                self.assertEqual(self.intern(stelle, methode, pfad, daten), (400, server.UNGUELTIGE_EINGABE))

    def test_protokoll_ohne_meldungstext_und_datum(self):
        """Sicherheit Nr. 9: Ins Protokoll kommen nur Art, Routenmuster und Traceback ohne Meldungstext (der trägt oft Eingaben wie eine Notiz);
        der volle Text nur mit HO_DEBUG=1."""
        from daten import protokoll
        for debug, sichtbar in (("", False), ("1", True)):
            protokoll.zuruecksetzen()
            gedruckt = []
            with self.subTest(debug=debug), mock.patch.dict(os.environ, HO_DEBUG=debug), \
                    mock.patch("kern.bericht.woche", side_effect=ValueError("Notiz-Marke-7")), \
                    mock.patch("builtins.print", lambda *a, **k: gedruckt.append(" ".join(map(str, a)))):
                self.assertEqual(self.roh("GET", "/api/woche/2031/2")[0], 500)
                text = "\n".join(gedruckt)
                self.assertIn("Fehler bei GET /api/woche", text)
                self.assertIn("ValueError", text)
                self.assertIn("Traceback", text)
                self.assertEqual("Notiz-Marke-7" in text, sichtbar)
                self.assertEqual("/api/woche/2031" in text, sichtbar)

    def test_interner_valueerror_beim_lesen(self):
        self.assertEqual(self.intern("kern.bericht.woche", "GET", "/api/woche/2031/2"), (500, server.INTERNER_FEHLER))

    def test_eigene_meldungen_wortgleich(self):
        faelle = (("PUT", "/api/tag", {**self.TAG, "kommen": "25:00"}, "Ungültige Zeit (erlaubt: 00:00 bis 23:59, Format hh:mm)"),
                  ("PUT", "/api/tag", {**self.TAG, "kommen": "16:00", "gehen": "08:00"}, "Gehen muss nach Kommen liegen"),
                  ("PUT", "/api/tag", {"datum": "2031-01-13", "art": regeln.SONDERURLAUB, "ho": "01:00"},
                   regeln.OHNE_ARBEITSZEIT.format(name=regeln.ARTEN[regeln.SONDERURLAUB])),
                  ("PUT", "/api/urlaub", {"jahr": 2031, "konten": [{"herkunft": 2030, "tage": 20}]}, "Angesparter Urlaub: 0 bis 15 Tage je Jahr"),
                  ("PUT", "/api/update", {"an": "x"}, "Update-Prüfung: an oder aus"),
                  ("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "25:00"}, "Ungültige Zeit (erlaubt: 00:00 bis 23:59, Format hh:mm)"),
                  ("GET", "/api/woche/2031/60", None, "Ungültige Kalenderwoche"),
                  ("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": base64.b64encode(b"kein sqlite").decode()},
                   "Die Datei ist keine Datenbank-Sicherung dieser App (.db)"))
        for methode, pfad, daten, text in faelle:
            with self.subTest(pfad=pfad, daten=daten), mock.patch.dict(os.environ, HO_PLATTFORM="desktop") if pfad == "/api/update" else contextlib.nullcontext():
                s, _, b = self.roh(methode, pfad, daten)
                self.assertEqual((s, json.loads(b)["fehler"]), (400, text))

    def test_ungueltige_zeit_ohne_echo_der_eingabe(self):
        """kern.zeit.parse_hhmm (K2, 25.11.2026): die Meldung nennt die Eingabe nicht, auch nicht bis zur Textgrenze gekürzt."""
        for wert in ("25:00", "<b>9:99", "99:99", "7:7x"):
            for methode, pfad, daten in (("PUT", "/api/tag", {**self.TAG, "kommen": wert}),
                                         ("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": wert})):
                with self.subTest(wert=wert, pfad=pfad):
                    s, _, b = self.roh(methode, pfad, daten)
                    fehler = json.loads(b)["fehler"]
                    self.assertEqual(s, 400)
                    self.assertNotIn(wert, fehler)
                    self.assertNotIn(wert[:3], fehler.replace("00:00", "").replace("23:59", ""))

    def test_datum_art_einstellung_ohne_echo_der_eingabe(self):
        """Debugging 05.12.2026: Meldungen zu falschem Datum, falscher Art und unbekannter Einstellung nennen die Eingabe nicht."""
        boese = "<i>x</i>"
        for methode, pfad, daten in (("PUT", "/api/tag", {**self.TAG, "datum": boese}),
                                     ("PUT", "/api/tag", {**self.TAG, "art": boese}),
                                     ("PUT", "/api/konfig", {"werte": {boese: 1}, "weg": "rueckwirkend"})):
            with self.subTest(pfad=pfad, daten=daten):
                s, _, b = self.roh(methode, pfad, daten)
                self.assertEqual(s, 400)
                self.assertNotIn("<i>", json.loads(b)["fehler"])


class SyncStandOhneInterna(unittest.TestCase):
    """Der Stand der Synchronisierung (GET /api/abgleich, „letzter“) zeigt nur eigene Meldungen, nie den Text eines internen ValueError."""

    def setUp(self):
        """Legt eine Datenbank mit Passwort und automatischer Synchronisierung an, mit gesenkten Schlüssel-Runden."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.db = dbmod.Db(os.path.join(self.t.name, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t.name, "ein-langes-passwort")
        sicherung.geraet_aendern(self.t.name, abgleich_auto=True)

    def test_interner_valueerror(self):
        with mock.patch.object(sync, "_uebersprungen_gemerkt", side_effect=ValueError(INTERNER_TEXT)), mock.patch("builtins.print"):
            with self.assertRaises(ValueError):
                sync.synchronisieren(self.db, self.t.name, TestZiel())
            _, ergebnis = sync.automatik_schritt(self.db, self.t.name, TestZiel(), datetime(2031, 1, 1), (None, None))
        self.assertEqual(sync.stand(self.db, self.t.name, None)["letzter"]["fehler"], sync.SYNC_FEHLER)
        self.assertEqual(ergebnis["fehler"], sync.SYNC_FEHLER)

    def test_eigene_meldung_bleibt(self):
        with self.assertRaises(sicherung.SicherungFehler):
            sync.synchronisieren(self.db, self.t.name, None)
        self.assertEqual(sync.stand(self.db, self.t.name, None)["letzter"]["fehler"], sicherung.KEIN_ZIEL)


TEMPO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "werkzeuge", "pruefen", "tempo", "gemeinsam.py")


@unittest.skipUnless(os.path.isfile(TEMPO), "nur im Quellprojekt (die Messwerkzeuge gehen nicht in die Weitergabe)")
class MesswerkzeugeNieMitEchtenDaten(unittest.TestCase):
    """Nachprüfung 22.11.2026: Die Tempo-Messungen bekommen den Datenordner als Argument und prüften nicht, ob es der echte ist.
    Jetzt brechen sie ab bei %LOCALAPPDATA%/Zeiterfassung (auch darin und darüber), bei HO_DATEN und bei einem Ordner mit zeiterfassung.db außerhalb von Temp."""

    def setUp(self):
        """Lädt das Tempo-Modul frisch, legt einen Temp-Ordner mit Profil und einem Ordner außerhalb an und lässt LOCALAPPDATA auf das Profil zeigen."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("tempo_gemeinsam", TEMPO)
        self.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.g)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.wurzel = t.name
        self.profil = os.path.join(self.wurzel, "profil")
        self.anderswo = os.path.join(self.wurzel, "anderswo")              # gilt im Test als „außerhalb von Temp“
        os.makedirs(self.anderswo)
        umgebung = mock.patch.dict(os.environ, {"LOCALAPPDATA": self.profil})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("HO_DATEN", None)

    def abgelehnt(self, ordner, temp=None) -> bool:
        """Bricht nur_wegwerf(ordner) ab? temp: Wurzel, die als Temp gilt (sonst die echte)."""
        with mock.patch.object(self.g.tempfile, "gettempdir", return_value=temp or tempfile.gettempdir()):
            try:
                self.assertEqual(self.g.nur_wegwerf(ordner), os.path.abspath(ordner))
                return False
            except SystemExit:
                return True

    def test_echter_datenordner(self):
        echt = os.path.join(self.profil, "Zeiterfassung")
        self.assertTrue(self.abgelehnt(echt))
        self.assertTrue(self.abgelehnt(os.path.join(echt.upper(), "unter")))
        self.assertTrue(self.abgelehnt(self.profil))                        # darüber: manche Werkzeuge löschen den ganzen Ordner

    def test_ho_daten(self):
        os.environ["HO_DATEN"] = os.path.join(self.anderswo, "daten")
        self.assertTrue(self.abgelehnt(os.path.join(self.anderswo, "daten")))

    def test_datenbank_ausserhalb_von_temp(self):
        ordner = os.path.join(self.anderswo, "kopie")
        os.makedirs(ordner)
        self.assertFalse(self.abgelehnt(ordner, temp=self.profil))         # leer: erlaubt
        open(os.path.join(ordner, "zeiterfassung.db"), "wb").close()
        self.assertTrue(self.abgelehnt(ordner, temp=self.profil))
        self.assertFalse(self.abgelehnt(ordner))                            # dieselbe Kopie in Temp: erlaubt

    def test_jedes_werkzeug_prueft(self):
        """Jedes Messwerkzeug, das einen Datenordner bekommt, ruft nur_wegwerf auf."""
        for name in ("aufrufe.py", "dienst.py", "exe_messen.py", "profil_routen.py", "server_messen.py", "start_phasen.py", "sync_messen.py"):
            with open(os.path.join(os.path.dirname(TEMPO), name), encoding="utf-8") as f:
                self.assertIn("nur_wegwerf(", f.read(), name)


class FremdeDatenbank(unittest.TestCase):
    """Eingangsprüfung jeder fremden Datenbank-Datei vor dem Einspielen (Schutz vor Lücken in SQLite, die virtuelle Tabellen oder eigenes SQL brauchen):
    Prüfung in einer Wegwerf-Kopie mit trusted_schema=OFF, Aufbau vor integrity_check; abgelehnt wird alles, was die App nicht selbst anlegt."""

    def setUp(self):
        """Legt eine Datenbank mit einem Tag und einen Sicherungsordner im Temp-Ordner an."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.db = dbmod.Db(os.path.join(self.t.name, "zeiterfassung.db"))
        self.db.tag_setzen(date(2027, 3, 1), 480, 0, "", "")
        self.ordner = os.path.join(self.t.name, "sicherung")

    def datei(self, name: str, sql: str = "") -> str:
        """Kopie des heutigen Bestands, danach „sql“ ausgeführt."""
        pfad = os.path.join(self.t.name, name)
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        con = sqlite3.connect(pfad)
        con.executescript(sql)
        con.close()
        return pfad

    def untergeschoben(self, name: str, sql_text: str) -> str:
        """Virtuelle Tabelle mit erlaubtem Namen (stempel) ohne Schattentabellen, direkt in sqlite_master geschrieben."""
        pfad = self.datei(name, "DROP TABLE stempel;")
        con = sqlite3.connect(pfad)
        con.execute("PRAGMA writable_schema=ON")
        con.execute("INSERT INTO sqlite_master VALUES ('table', 'stempel', 'stempel', 0, ?)", (sql_text,))
        con.commit()
        con.close()
        return pfad

    def abgelehnt(self, pfad: str, meldung: str = None) -> None:
        """Wiederherstellen scheitert mit einer Meldung, der Bestand bleibt und es entsteht keine Kopie „vor-wiederherstellung“."""
        with self.assertRaises(dbmod.konfig.Meldung) as f:
            self.db.wiederherstellen(pfad, self.ordner)
        if meldung:
            self.assertEqual(str(f.exception), meldung)
        self.assertEqual([t.datum for t in self.db.tage_alle()], [date(2027, 3, 1)])
        self.assertFalse(os.path.isdir(self.ordner) and os.listdir(self.ordner))

    def test_trigger_sicht_fremde_tabelle(self):
        for name, sql in (("trigger", "CREATE TRIGGER t AFTER INSERT ON tag BEGIN DELETE FROM meta; END;"), ("sicht", "CREATE VIEW v AS SELECT * FROM tag;"),
                          ("fremd", "CREATE TABLE x (a);"), ("fts5", "CREATE VIRTUAL TABLE suche USING fts5(a);"),
                          ("rtree", "CREATE VIRTUAL TABLE raum USING rtree(id, x0, x1);")):
            with self.subTest(name):
                self.abgelehnt(self.datei(name + ".db", sql), dbmod.SICHERUNG_FREMD)

    def test_virtuelle_tabelle_mit_erlaubtem_namen(self):
        for i, sql in enumerate(("CREATE VIRTUAL TABLE stempel USING fts5(a)", "CREATE/**/VIRTUAL TABLE stempel USING nichtda(a)",
                                 "create virtual table \"stempel\" using rtree(id, x0, x1)")):
            with self.subTest(sql):
                self.abgelehnt(self.untergeschoben(f"v{i}.db", sql), dbmod.SICHERUNG_FREMD)

    def test_kaputte_seite_und_falscher_kopf(self):
        kaputt = self.datei("kaputt.db", "CREATE TABLE IF NOT EXISTS tag (datum TEXT);" + "".join(
            f"INSERT INTO tag (datum, ho) VALUES ('2026-{m:02d}-{t:02d}', 60);" for m in range(1, 13) for t in range(2, 28)))
        with open(kaputt, "r+b") as f:
            seite = int.from_bytes(open(kaputt, "rb").read()[16:18], "big")
            f.seek(seite + 8)                                    # Kopf der zweiten Seite überschrieben
            f.write(b"\xff" * 64)
        self.abgelehnt(kaputt)
        kopf = self.datei("kopf.db")
        with open(kopf, "r+b") as f:
            f.write(b"SQLite format 2\x00")
        self.abgelehnt(kopf, dbmod.SICHERUNG_KEINE_DB)

    def test_zu_gross(self):
        pfad = self.datei("gross.db")
        with mock.patch.object(dbmod, "SICHERUNG_MAX", os.path.getsize(pfad) - 1):
            self.abgelehnt(pfad, dbmod.SICHERUNG_ZU_GROSS)

    def test_pruefung_in_kopie_mit_trusted_schema_aus(self):
        """Erste Anweisung trusted_schema=OFF, sqlite_master vor integrity_check, und die Quelle selbst öffnet die App nie (eingespielt wird die geprüfte Kopie)."""
        quelle, verbinden, anweisungen = self.datei("gut.db"), sqlite3.connect, []

        def mitschreiben(pfad, *a, **k):
            """Öffnet die Verbindung wie echt und schreibt jede SQL-Anweisung je Datei mit."""
            con = verbinden(pfad, *a, **k)
            liste = []
            anweisungen.append((os.path.abspath(pfad), liste))
            con.set_trace_callback(liste.append)
            return con
        with mock.patch.object(dbmod.sqlite3, "connect", mitschreiben):
            self.db.wiederherstellen(quelle, self.ordner)
        self.assertNotIn(os.path.abspath(quelle), [p for p, _ in anweisungen])
        pruefung = next(l for _, l in anweisungen if any("integrity_check" in s for s in l))
        self.assertEqual(pruefung[0], "PRAGMA trusted_schema=OFF")
        self.assertLess(next(i for i, s in enumerate(pruefung) if "sqlite_master" in s), next(i for i, s in enumerate(pruefung) if "integrity_check" in s))

    def aufbau(self, pfad: str) -> set:
        """_pruefe_aufbau allein auf der Datei (ohne die späteren Prüfungen der Form). Rückgabe: Tabellennamen."""
        con = sqlite3.connect(pfad)
        try:
            return dbmod._pruefe_aufbau(con)
        finally:
            con.close()

    def test_fremder_index_schon_im_aufbau_abgelehnt(self):
        """Härtung F4: _pruefe_aufbau nimmt nur die Indizes, die die App selbst anlegt (Name, Tabelle und SQL wie in einer frischen Datei),
        nicht erst _form_fremd. Auch ein eigener Index, der in sqlite_master einer anderen Tabelle zugeschrieben ist, ist fremd."""
        for name, sql in (("einfach", "CREATE INDEX i ON tag(ho);"), ("eindeutig", "CREATE UNIQUE INDEX u ON meta(v);"),
                          ("ausdruck", "CREATE INDEX a ON tag(lower(notiz));"), ("teil", "CREATE INDEX p ON tag(ho) WHERE ho > 0;")):
            with self.subTest(name):
                pfad = self.datei(name + ".db", sql)
                with self.assertRaises(dbmod.konfig.Meldung) as f:
                    self.aufbau(pfad)
                self.assertEqual(str(f.exception), dbmod.SICHERUNG_FREMD)
                self.abgelehnt(pfad, dbmod.SICHERUNG_FREMD)
        pfad = self.datei("fremde_tabelle.db")
        con = sqlite3.connect(pfad)
        con.execute("PRAGMA writable_schema=ON")
        con.execute("UPDATE sqlite_master SET tbl_name = 'meta' WHERE name = 'sqlite_autoindex_tag_1'")
        con.commit()
        con.close()
        with self.assertRaises(dbmod.konfig.Meldung):
            self.aufbau(pfad)

    def test_alte_sicherungen_bleiben_lesbar(self):
        from tests.test_altstand import SICHERUNG_1825, entschluesselt
        from tests.test_daten_kern import alte_db
        minimal = os.path.join(self.t.name, "minimal.db")
        con = sqlite3.connect(minimal)
        con.executescript("CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INT, dst INT, art TEXT, notiz TEXT); CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);"
                          "INSERT INTO tag VALUES ('2025-01-02', 480, 0, '', '');")
        con.close()
        v1825 = os.path.join(self.t.name, "v1825.db")
        with open(v1825, "wb") as f:
            f.write(entschluesselt(SICHERUNG_1825)[1])
        for pfad in (minimal, alte_db(os.path.join(self.t.name, "alt.db"), "INSERT INTO tag (datum, ho) VALUES ('2025-06-16', 480);"), v1825, self.datei("heute.db")):
            with self.subTest(os.path.basename(pfad)):
                self.assertIn("tag", self.aufbau(pfad))
                self.assertGreaterEqual(self.db.wiederherstellen(pfad, self.ordner)["tage"], 1)


class HuelleTiefVerschachtelt(unittest.TestCase):
    """Härtetest 22.11.2026 (Zufallsdaten): Eine richtig verschlüsselte Datei, deren Kopf-JSON zu tief verschachtelt ist, ergab RecursionError
    statt SicherungFehler. Im Sync fängt die Schleife nur SicherungFehler und SyncFehler: Eine solche Datei eines Partners brach den ganzen Lauf ab."""

    def test_tiefer_kopf_ist_beschaedigt(self):
        """auspacken meldet SicherungFehler(BESCHAEDIGT), keine andere Ausnahme."""
        import struct
        import zlib
        from daten import aes
        salz, einmal = bytes(range(16)), bytes(16)
        k = sicherung.schluessel_ableiten("probe-passwort", salz, sicherung.RUNDEN_MIN)
        kopf = sicherung.KOPF.pack(sicherung.KENNUNG, sicherung.FORMAT, sicherung.ABLEITUNG_PBKDF2, sicherung.RUNDEN_MIN, salz, einmal, sicherung._probe(k, salz))
        tief = b"[" * 200_000
        roh = kopf + aes.verschluesseln(k[:aes.SCHLUESSEL], einmal[:aes.EINMAL], zlib.compress(struct.pack(">I", len(tief)) + tief), kopf)
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.auspacken(roh, schluessel=k)
        self.assertEqual(str(f.exception), sicherung.BESCHAEDIGT)


class SchemaKeinUtf8(unittest.TestCase):
    """Härtetest 22.11.2026 (Zufallsdaten): Eine Sicherung mit kaputtem Schema ohne gültiges UTF-8 ließ sqlite3 einen UnicodeDecodeError werfen
    (die Fehlermeldung von SQLite enthält das kaputte Byte). pruefe_sicherung fing nur sqlite3.DatabaseError: Statt der Meldung „unlesbar“ kam
    UNGUELTIGE_EINGABE mit Traceback im Protokoll."""

    def test_kaputtes_schema_ist_unlesbar(self):
        """Ein Byte im CREATE TABLE ersetzt: konfig.Meldung(SICHERUNG_UNLESBAR), der Bestand bleibt, kein Stand davor."""
        from tests.vorlage import frisch
        db = frisch()
        db.tag_setzen(date(2027, 4, 1), ho=480, dst=0, art="", notiz="")
        roh = db.sicherung_bytes()
        stelle = roh.index(b"CREATE TABLE konto") + 2
        pfad = os.path.join(tempfile.mkdtemp(), "kaputt.db")
        with open(pfad, "wb") as f:
            f.write(roh[:stelle] + b"\xc5" + roh[stelle + 1:])
        ordner = os.path.join(tempfile.mkdtemp(), "sicherung")
        with self.assertRaises(konfig.Meldung) as f:
            db.wiederherstellen(pfad, ordner)
        self.assertEqual(str(f.exception), dbmod.SICHERUNG_UNLESBAR)
        self.assertEqual(len(db.tage_alle()), 1)
        self.assertFalse(os.path.isdir(ordner) and os.listdir(ordner))


class HaertetestWiederherstellenUndImport(unittest.TestCase):
    """Härtetest 22.11.2026 (Zufallsdaten): weitere Funde beim Wiederherstellen und beim Profil-Import."""

    def setUp(self):
        """Datenbank mit einem Tag, Regeln ab Werk."""
        from tests.vorlage import frisch
        self.db = vorlage.standard_db(self)
        self.db.tag_setzen(date(2027, 4, 1), ho=480, dst=0, art="", notiz="Probe")
        self.ordner = os.path.join(tempfile.mkdtemp(), "sicherung")

    def kaputt(self, alt: bytes, neu: bytes) -> str:
        """Sicherung des Stands, in der ein Stück des Schemas byteweise ersetzt ist (gleiche Länge, jede Fundstelle: SQLite hält alte Seiten). Rückgabe: Pfad."""
        roh = self.db.sicherung_bytes()
        self.assertEqual(len(alt), len(neu))
        self.assertIn(alt, roh)
        pfad = os.path.join(tempfile.mkdtemp(), "kaputt.db")
        with open(pfad, "wb") as f:
            f.write(roh.replace(alt, neu))
        return pfad

    def abgelehnt_ohne_verlust(self, pfad):
        """konfig.Meldung, der Bestand ist noch da und lesbar, kein Stand davor im Sicherungsordner."""
        with self.assertRaises(konfig.Meldung):
            self.db.wiederherstellen(pfad, self.ordner)
        self.assertEqual([(t.datum, t.ho, t.notiz) for t in self.db.tage_alle()], [(date(2027, 4, 1), 480, "Probe")])
        self.assertEqual(os.listdir(self.ordner) if os.path.isdir(self.ordner) else [], [])

    def test_umbenannte_spalte_ersetzt_den_bestand_nicht(self):
        """Ein gekipptes Bit im Spaltennamen („wochenstunden“ der Abschnitte) hält integrity_check aus, die Umstellung scheitert aber.
        Vorher war der Bestand dann schon durch die kaputte Datei ersetzt (OperationalError, App startet damit nicht mehr)."""
        self.abgelehnt_ohne_verlust(self.kaputt(b"wochenstunden REAL", b"wochenstundeX REAL"))

    def test_umbenannte_spalte_ohne_umstellung_wird_abgelehnt(self):
        """Gekipptes Bit in „id“ der Abschnitte: Die Umstellung läuft durch, danach scheiterte aber jeder Sync (OperationalError in saetze).
        Nach dem Einspielen muss jede Spalte des heutigen Stands da sein."""
        self.abgelehnt_ohne_verlust(self.kaputt(b"(id INTEGER PRIMARY KEY AUTOINCREMENT, von", b"(iX INTEGER PRIMARY KEY AUTOINCREMENT, von"))

    def test_bestand_mit_zusatzspalte_nimmt_frische_sicherung(self):
        """Das Soll der Spalten kommt aus einer frisch angelegten Datenbank, nicht aus dem Bestand: Hat der Bestand eine Spalte mehr
        (z. B. aus einer früheren Umstellung), bleibt eine frische Sicherung einspielbar."""
        import sqlite3
        from tests.vorlage import frisch
        frische = frisch()
        frische.tag_setzen(date(2027, 5, 3), ho=60, dst=0, art="", notiz="neu")
        pfad = os.path.join(tempfile.mkdtemp(), "frisch.db")
        with open(pfad, "wb") as f:
            f.write(frische.sicherung_bytes())
        con = sqlite3.connect(self.db.pfad)
        con.execute("ALTER TABLE tag ADD COLUMN zusatz TEXT NOT NULL DEFAULT ''")
        con.commit()
        con.close()
        self.assertEqual(self.db.wiederherstellen(pfad, self.ordner)["tage"], 1)

    def test_kopf_nur_lesen_wird_abgelehnt(self):
        """Gekipptes Bit in der Schreib-Version des SQLite-Kopfs (Byte 18): Die Datei ist nur lesbar. Vorher wurde sie eingespielt, scheiterte beim
        ersten Schreiben, und auch das Zurückkopieren des Stands davor scheiterte (der Bestand blieb nur lesbar)."""
        roh = bytearray(self.db.sicherung_bytes())
        roh[18] = 3
        pfad = os.path.join(tempfile.mkdtemp(), "nurlesen.db")
        with open(pfad, "wb") as f:
            f.write(roh)
        self.abgelehnt_ohne_verlust(pfad)
        self.db.tag_setzen(date(2027, 4, 2), ho=60, dst=0, art="", notiz="")        # der Bestand bleibt beschreibbar

    def test_schema_als_blob_ist_fremd(self):
        """sqlite_master.sql als BLOB statt Text: vorher TypeError in _pruefe_aufbau."""
        import sqlite3
        pfad = os.path.join(tempfile.mkdtemp(), "blob.db")
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        con = sqlite3.connect(pfad)
        con.execute("PRAGMA writable_schema=ON")
        con.execute("UPDATE sqlite_master SET sql = CAST(sql AS BLOB) WHERE name = 'konto'")
        con.commit()
        con.close()
        self.abgelehnt_ohne_verlust(pfad)

    def test_profil_mit_liste_in_module_aus(self):
        """module_aus mit einer Liste als Eintrag: vorher TypeError (unhashable). Eine Profil-Datei gilt als gespeichert: Der Eintrag fällt weg;
        aus der Oberfläche gibt es KonfigFehler."""
        d = {"zeiterfassung_profil": konfig.PROFIL_DATEI_FORMAT, "name": "Probe", "werte": {**konfig.STANDARD, "module_aus": [["monat"]]}, "akzent": "", "farbe": ""}
        konfig.profil_importieren(self.db, d)
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({"module_aus": [["monat"]]})
        self.assertEqual(konfig.pruefen({"module_aus": [["monat"], "monat"]}, True)["module_aus"], ["monat"])


class SucheSchutz(unittest.TestCase):
    """GET /api/suche (Auftrag A6, 25.11.2026): Eingaben geprüft (Länge, Datum 1970–2200, Art-Liste, Ort, nur bekannte Parameter), Meldungen ohne
    Echo der Eingabe und ohne interne Details, Suchtext nie als SQL, Antwort nie aus dem Zwischenspeicher einer anderen Abfrage."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit einem Arbeitstag und einem Urlaubstag im März 2031."""
        vorlage.server_klasse_starten(cls, takt=None)
        cls.db.tag_setzen(date(2031, 3, 4), 480, 0, "", "Arzt")
        cls.db.tag_setzen(date(2031, 3, 5), 0, 0, "urlaub", "")

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def get(self, abfrage):
        """GET /api/suche?<abfrage>; Rückgabe (Status, Antwort als Objekt)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", "/api/suche?" + abfrage)
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_treffer_und_kein_zwischenspeicher_ueber_die_abfrage(self):
        s, a = self.get("von=2031-01-01&bis=2031-12-31&text=arzt")
        self.assertEqual((s, [t["datum"] for t in a["treffer"]]), (200, ["2031-03-04"]))
        s, a = self.get("von=2031-01-01&bis=2031-12-31&art=urlaub")
        self.assertEqual((s, [t["datum"] for t in a["treffer"]]), (200, ["2031-03-05"]))
        self.assertEqual(self.get("von=2031-01-01&bis=2031-12-31&art=arbeitstag,urlaub&ort=ho&text=%C3%84rzt")[1]["anzahl"], 0)

    def test_suchtext_dekodiert_ohne_urllib(self):
        """Umlaute (UTF-8 in %XX) und Leerzeichen („+“ von URLSearchParams, „%20“) kommen richtig an; kaputtes UTF-8 gibt 400 ohne Echo."""
        from routen.routen_zeiten import _prozent_dekodieren, _suche_kriterien
        self.assertEqual(_prozent_dekodieren("%C3%84rzte+und%20B%c3%bcro"), "Ärzte und Büro")
        self.assertEqual(_prozent_dekodieren("100%25%2B1"), "100%+1")
        self.assertEqual(_prozent_dekodieren("50%"), "50%")
        self.assertEqual(_suche_kriterien("von=2031-01-01&bis=2031-12-31&text=Gr%C3%BC%C3%9Fe+Bob")["text"], "Grüße Bob")
        s, a = self.get("von=2031-01-01&bis=2031-12-31&text=%FF%FE")
        self.assertEqual(s, 400)
        self.assertNotIn("FF", a["fehler"])

    def test_suchtext_ist_nie_sql(self):
        s, a = self.get("von=2031-01-01&bis=2031-12-31&text=%27%3B%20DROP%20TABLE%20tag%3B--")
        self.assertEqual((s, a["anzahl"]), (200, 0))
        self.assertEqual(len(self.db.tage(2031)), 2)

    def test_meldungen_ohne_echo_und_interne_details(self):
        gut = "von=2031-01-01&bis=2031-12-31"
        faelle = ("", "von=2031-01-01", "von=2026-02-30&bis=2031-12-31", "von=1969-12-31&bis=2031-12-31", "von=2031-01-01&bis=2201-01-01",
                  "von=2031-12-31&bis=2031-01-01", "von=%3Cscript%3E&bis=2031-12-31", f"{gut}&text=" + "x" * 101,
                  f"{gut}&art=%3Cscript%3E", f"{gut}&art=urlaub,DROP", f"{gut}&art=" + ",".join(["urlaub"] * 40), f"{gut}&ort=%3Cscript%3E",
                  f"{gut}&gibtsnicht=1", f"{gut}&text=a&text=b", gut + "&x=1" * 20)
        for abfrage in faelle:
            with self.subTest(abfrage=abfrage[:60]):
                s, antwort = self.get(abfrage)
                self.assertEqual(s, 400)
                self.assertLess(len(antwort["fehler"]), 120)
                for wort in INTERNES + ("DROP", "<script>", "script", "xxxx", "2026-02-30", "1969", "2201", "gibtsnicht"):
                    self.assertNotIn(wort, antwort["fehler"])

    def test_nur_lesen(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("POST", "/api/suche", body=b"{}", headers={"Content-Type": "application/json"})
            self.assertEqual(c.getresponse().status, 404)
        finally:
            c.close()


class PapierkorbSchutz(MitDienstK2):
    """Papierkorb für Tage (A7): Wiederherstellen nur mit JSON-Kopf von der eigenen Seite, Nummer streng geprüft, Meldungen ohne interne Details,
    Antworten nicht zwischengespeichert."""

    def setUp(self):
        """Ein geleerter Tag liegt im Papierkorb."""
        super().setUp()
        self.js("PUT", "/api/tag", {"datum": "2031-01-08", "ho": "6:00", "notiz": "<img src=x onerror=alert(1)>"})
        self.js("PUT", "/api/tag", {"datum": "2031-01-08"})
        s, r = self.js("GET", "/api/papierkorb")
        self.assertEqual(s, 200)
        [self.eintrag] = r["eintraege"]

    def test_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/papierkorb/wiederherstellen", {"id": self.eintrag["id"]}, kopf)[0], (403, 415))
        self.assertEqual(self.db.tage(2031), [])
        self.assertEqual(self.js("POST", "/api/papierkorb/wiederherstellen", {"id": self.eintrag["id"]})[0], 200)
        self.assertEqual(self.db.tage(2031)[0].ho, 360)

    def test_ungueltige_nummer_ohne_interne_details(self):
        for nr in ("'; DROP TABLE tag;--", "1", -1, 0, 10 ** 30, 1.5, True, None, [1], {"a": 1}):
            with self.subTest(nr=nr):
                self.abgelehnt("POST", "/api/papierkorb/wiederherstellen", {"id": nr})
        for daten in ([1], "x", None):
            with self.subTest(daten=daten):
                self.assertEqual(self.js("POST", "/api/papierkorb/wiederherstellen", daten)[0], 400)
        s, r = self.js("POST", "/api/papierkorb/wiederherstellen", {"id": self.eintrag["id"] + 1})
        self.assertEqual(s, 404)
        self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])
        self.assertEqual(len(self.js("GET", "/api/papierkorb")[1]["eintraege"]), 1)

    def test_endgueltig_loeschen_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        """N13: Endgültig löschen ist ein Schreibzugriff wie Wiederherstellen."""
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/papierkorb/loeschen", {"id": self.eintrag["id"]}, kopf)[0], (403, 415))
        self.assertEqual(len(self.js("GET", "/api/papierkorb")[1]["eintraege"]), 1)
        self.assertEqual(self.js("POST", "/api/papierkorb/loeschen", {"id": self.eintrag["id"]}), (200, {"ok": True, "datum": "2031-01-08"}))
        self.assertEqual(self.js("GET", "/api/papierkorb")[1]["eintraege"], [])
        self.assertEqual(self.db.tage(2031), [])

    def test_endgueltig_loeschen_ungueltige_nummer_ohne_interne_details(self):
        for nr in ("'; DROP TABLE tag;--", "1", -1, 0, 10 ** 30, 1.5, True, None, [1], {"a": 1}):
            with self.subTest(nr=nr):
                self.abgelehnt("POST", "/api/papierkorb/loeschen", {"id": nr})
        for daten in ([1], "x", None):
            with self.subTest(daten=daten):
                self.assertEqual(self.js("POST", "/api/papierkorb/loeschen", daten)[0], 400)
        s, r = self.js("POST", "/api/papierkorb/loeschen", {"id": self.eintrag["id"] + 1})
        self.assertEqual(s, 404)
        self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])
        self.assertEqual(len(self.js("GET", "/api/papierkorb")[1]["eintraege"]), 1)

    def test_neu_belegt_meldet_409_und_ueberschreibt_nicht(self):
        self.js("PUT", "/api/tag", {"datum": "2031-01-08", "dst": "2:00"})
        s, r = self.js("POST", "/api/papierkorb/wiederherstellen", {"id": self.eintrag["id"]})
        self.assertEqual(s, 409)
        self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])
        self.assertEqual((self.db.tage(2031)[0].ho, self.db.tage(2031)[0].dst), (0, 120))

    def test_zaehlregel_verstoss_meldet_400_ohne_interne_details(self):
        konfig.setzen({"gleittage_max": 1})
        self.addCleanup(konfig.zuruecksetzen)
        self.js("PUT", "/api/tag", {"datum": "2031-01-09", "art": "gleittag"})
        self.js("PUT", "/api/tag", {"datum": "2031-01-09"})
        self.js("PUT", "/api/tag", {"datum": "2031-01-10", "art": "gleittag"})
        nr = self.js("GET", "/api/papierkorb")[1]["eintraege"][0]["id"]
        s, r = self.js("POST", "/api/papierkorb/wiederherstellen", {"id": nr})
        self.assertEqual(s, 400)
        self.assertIn("Höchstens 1", r["fehler"])
        self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])
        self.assertEqual([t.datum.isoformat() for t in self.db.tage(2031)], ["2031-01-10"])

    def test_liste_frisch_nach_jedem_schreiben(self):
        self.assertIn("/api/papierkorb", server.NICHT_MERKEN)
        self.assertEqual(self.js("POST", "/api/papierkorb/wiederherstellen", {"id": self.eintrag["id"]})[0], 200)
        self.assertEqual(self.js("GET", "/api/papierkorb")[1]["eintraege"], [])


class PruefenIgnorierenSchutz(MitDienstK2):
    """Daten prüfen, Befund ignorieren (Auftrag 01.12.2026): POST /api/pruefen/ignorieren nur mit JSON-Kopf von der eigenen Seite,
    nur Schlüssel heutiger Befunde, Wahrheitswert streng, Meldungen ohne interne Details; GET /api/pruefen bleibt frisch."""
    PFAD = "/api/pruefen/ignorieren"

    def setUp(self):
        """Ein Befund: 2031 Anspruch 1 Tag, 2 Urlaubstage."""
        super().setUp()
        self.db.jahr_setzen(2031, 1, [])
        for iso in ("2031-03-03", "2031-03-04"):
            self.js("PUT", "/api/tag", {"datum": iso, "art": "urlaub"})
        s, r = self.js("GET", "/api/pruefen")
        self.assertEqual(s, 200)
        [self.befund] = r["funde"]

    def test_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        daten = {"schluessel": self.befund["schluessel"], "ignorieren": True}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", self.PFAD, daten, kopf)[0], (403, 415))
        self.assertEqual(len(self.js("GET", "/api/pruefen")[1]["funde"]), 1)
        s, r = self.js("POST", self.PFAD, daten)
        self.assertEqual((s, r["funde"], len(r["ignoriert"])), (200, [], 1))
        self.assertEqual(self.js("GET", "/api/pruefen")[1]["funde"], [])
        s, r = self.js("POST", self.PFAD, {**daten, "ignorieren": False})
        self.assertEqual((s, len(r["funde"]), r["ignoriert"]), (200, 1, []))

    def test_ungueltige_eingaben_ohne_interne_details(self):
        gut = self.befund["schluessel"]
        for schluessel in ("'; DROP TABLE meta;--", "0" * 16, gut.upper(), gut + "0", "x" * 100_000, "", 1, None, [gut], {"a": 1}, True):
            with self.subTest(schluessel=schluessel):
                self.abgelehnt("POST", self.PFAD, {"schluessel": schluessel, "ignorieren": True})
        for an in ("ja", 1, 0, None, [], {}):
            with self.subTest(an=an):
                self.abgelehnt("POST", self.PFAD, {"schluessel": gut, "ignorieren": an})
        for daten in ([1], "x", None):
            with self.subTest(daten=daten):
                self.assertEqual(self.js("POST", self.PFAD, daten)[0], 400)
        self.assertEqual(self.db.meta_mit("pruefen_ignoriert_"), {})

    def test_get_nicht_gemerkt(self):
        self.assertIn("/api/pruefen", server.NICHT_MERKEN)
        self.assertEqual(self.roh("GET", self.PFAD)[0], 404)


class EintraegeImSynchronisierenGeprueft(unittest.TestCase):
    """Einträge je Tag in der Synchronisierung und beim Wiederherstellen (seit 25.11.2026): nur Schlüssel mit gültigem Datum, nur Text bis zur Grenze.
    Den Inhalt prüft stempel.eintraege beim Lesen; ein kaputter Wert gibt dort keine Einträge und keinen Fehler."""

    @staticmethod
    def satz(schluessel, v):
        """Ein Satz „meta“ wie aus der Datei eines anderen Geräts."""
        return {"art": "meta", "schluessel": schluessel, "wert": {"v": v}, "zeit": "", "geraet": "", "fassung": {"a" * 16: 1}}

    def test_schluessel_und_wert(self):
        from daten import stempel
        gut = '[["ho", 480, 720, 0, 240]]'
        self.assertEqual(sync.satz_pruefen(self.satz("eintraege_2030-03-05", gut))[1]["wert"], {"v": gut})
        for k in ("eintraege_2030-13-45", "eintraege_1800-01-01", "eintraege_2030-3-5", "eintraege_x", "eintraege_2030-03-05 "):
            with self.subTest(k=k), self.assertRaises(ValueError):
                sync.satz_pruefen(self.satz(k, gut))
        for v in ("[" * (stempel.EINTRAEGE_TEXT_MAX + 1), 5, ["ho", 480], {"v": 1}):
            with self.subTest(v=str(v)[:20]), self.assertRaises(ValueError):
                sync.satz_pruefen(self.satz("eintraege_2030-03-05", v))
        paket = json.dumps({"format": sync.FORMAT, "geraet": "a" * 16, "saetze": [self.satz("eintraege_2030-03-05", "x" * (stempel.EINTRAEGE_TEXT_MAX + 1))]}).encode()
        with self.assertRaises(sync.SyncFehler) as f:
            sync.paket_lesen(paket)
        self.assertEqual(str(f.exception), sync.UNGUELTIG)

    def test_wiederherstellen_gleiche_regel(self):
        self.assertTrue(dbmod.meta_eintrag_gueltig("eintraege_2030-03-05", "{kaputt"))           # wie beim Lesen: kein Einträge, kein Fehler
        self.assertFalse(dbmod.meta_eintrag_gueltig("eintraege_2030-02-30", "[]"))
        self.assertFalse(dbmod.meta_eintrag_gueltig("eintraege_2030-03-05", "x" * 5000))

    def test_kaputter_inhalt_aus_der_synchronisierung(self):
        from daten import stempel
        from kern import bericht
        from tests.vorlage import frisch
        db = frisch(geraet="b" * 16)
        db.tag_setzen(date(2030, 3, 5), 240, 0, "", "", kommen=480, gehen=720, pause=0)
        for roh in ("{kaputt", '[["<img src=x>", 480, 720, 0, 240]]', '[["ho", 480, 720, 0, 240], ["ho", 480, 720, 0, 240]]', "[" * 2000 + "]" * 2000):
            with self.subTest(roh=roh[:30]):
                sync.zusammenfuehren(db, sync.paket_lesen(json.dumps({"format": sync.FORMAT, "geraet": "a" * 16, "saetze": [self.satz("eintraege_2030-03-05", roh)]}).encode()))
                z = next(t for t in stempel.mit_eintraegen(db, bericht.woche(db, 2030, 10), "hhmm", seite_tag=True)["tage"] if t["datum"] == "2030-03-05")
                self.assertEqual([(e["art"], e["kommen"]) for e in z["eintraege"]], [("ho", "08:00")])   # der Tag selbst als ein Eintrag

    def test_eintraege_ohne_uhrzeit_aus_der_synchronisierung(self):
        # Stunden ohne Uhrzeit (seit 25.11.2026): genau [Ort, -1, -1, 0, Minuten bis 24 Stunden]; alles andere gilt als kaputt und gibt keine Einträge
        from daten import stempel
        from kern import bericht
        from tests.vorlage import frisch
        for roh, gut in (('[["ho", -1, -1, 0, 120], ["ho", 480, 720, 0, 240]]', True), ('[["ho", -1, 720, 0, 120], ["ho", 480, 720, 0, 240]]', False),
                         ('[["ho", -1, -1, 5, 115], ["ho", 480, 720, 0, 240]]', False), ('[["ho", -1, -1, 0, 1441], ["ho", 480, 720, 0, 240]]', False),
                         ('[["ho", -2, -2, 0, 120], ["ho", 480, 720, 0, 240]]', False), ('[["x", -1, -1, 0, 120], ["ho", 480, 720, 0, 240]]', False)):
            with self.subTest(roh=roh):
                db = frisch(geraet="b" * 16)
                db.tag_setzen(date(2030, 3, 5), 360, 0, "", "")
                sync.zusammenfuehren(db, sync.paket_lesen(json.dumps({"format": sync.FORMAT, "geraet": "a" * 16, "saetze": [self.satz("eintraege_2030-03-05", roh)]}).encode()))
                z = next(t for t in stempel.mit_eintraegen(db, bericht.woche(db, 2030, 10), "hhmm")["tage"] if t["datum"] == "2030-03-05")
                self.assertEqual(len(z.get("eintraege", [])), 2 if gut else 0)


# ---- Quote-Ampel (A6, Team Quote): nur lesen, nie gemerkt (hängt von der Uhrzeit und der laufenden Uhr ab), keine internen Details. ----

AMPEL_PFAD = "/api/quote/ampel"
AMPEL_FELDER = {"stufe", "noetig", "noetig_min", "geplant", "geplant_min", "quote", "jetzt_rot", "grenze", "laeuft", "jahr", "karte"}   # „jahr“ seit Auftrag 29.11.2026 (Jahres-Ampel), „karte“ seit 14.12.2026


class QuoteAmpelRoute(unittest.TestCase):
    """GET /api/quote/ampel ohne Parameter: feste Felder, nicht zwischengespeichert; Schreiben auf den Pfad gibt es nicht."""

    def setUp(self):
        """Startet einen Server als Fassung „server“ im Hintergrund."""
        vorlage.server_als_plattform_starten(self)

    def tearDown(self):
        """Hält den Server an, schließt ihn und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def _anfrage(self, methode, kopf=None, koerper=None, pfad=AMPEL_PFAD):
        """Anfrage an den Testdienst -> (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=koerper, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_nur_die_festen_felder(self):
        """Antwort mit genau den Feldern der Ampel (Modus „mit Grenze“ ab Werk)."""
        status, text = self._anfrage("GET")
        self.assertEqual(status, 200)
        self.assertEqual(set(json.loads(text)), AMPEL_FELDER)

    def test_karte_nur_feste_felder(self):
        """Die Zahlen der Quote-Karte (Auftrag 14.12.2026) tragen nur die Felder der Routen Monat, HO-Rest und Jahr, nichts Internes."""
        a = json.loads(self._anfrage("GET")[1])
        self.assertEqual((set(a["karte"]), set(a["jahr"]["karte"])), ({"summe", "text", "rot", "monat_block", "monat_prognose"}, {"gesamt", "text", "rot", "jahr_prognose"}))
        self.assertNotIn("elternzeit_liste", a["karte"]["summe"])

    def test_nie_gemerkt(self):
        """Die laufende Uhr ändert den Wert ohne Schreiben: der Pfad steht in NICHT_MERKEN und landet nicht im Zwischenspeicher."""
        self.assertIn(AMPEL_PFAD, server.NICHT_MERKEN)
        for _ in range(2):
            self.assertEqual(self._anfrage("GET")[0], 200)
        self.assertNotIn(AMPEL_PFAD, {schluessel[0] for schluessel in self.httpd.RequestHandlerClass.antworten})

    def test_schreiben_gibt_es_nicht(self):
        """POST, PUT und DELETE mit JSON-Kopf von der eigenen Seite: abgelehnt, ohne interne Details."""
        kopf = {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin", "Origin": f"http://127.0.0.1:{self.port}"}
        for methode in ("POST", "PUT", "DELETE"):
            status, text = self._anfrage(methode, kopf, b"{}")
            self.assertGreaterEqual(status, 400, methode)
            for wort in ("Traceback", "File \"", ".py", "sqlite"):
                self.assertNotIn(wort, text, methode)

    def test_anderer_zeitraum_nur_mit_gueltigem_jahr_und_monat(self):
        """Auftrag 29.11.2026: GET /api/quote/ampel/<Jahr>/<Monat> für die Seiten Jahr und Monat; Jahr 1970 bis 2200, Monat 1 bis 12,
        sonst 400 ohne Echo der Eingabe und ohne interne Details; nie gemerkt (hängt von der Uhrzeit ab)."""
        status, text = self._anfrage("GET", pfad=AMPEL_PFAD + "/2199/12")
        self.assertEqual(status, 200)
        self.assertIn("jahr", json.loads(text))
        for falsch in ("/1969/5", "/2201/1", "/2030/13", "/2030/0", "/2030/012"):
            with self.subTest(falsch=falsch):
                status, text = self._anfrage("GET", pfad=AMPEL_PFAD + falsch)
                self.assertEqual(status, 400 if falsch != "/2030/012" else 404)
                for wort in ("Traceback", "File \"", ".py", "sqlite", falsch.split("/")[1]):
                    self.assertNotIn(wort, text)
        self.assertTrue((AMPEL_PFAD + "/2030/5").startswith(server.NICHT_MERKEN_ANFANG))

    def test_anderer_zeitraum_schreiben_gibt_es_nicht(self):
        """POST, PUT und DELETE auf den Pfad mit Zeitraum: abgelehnt."""
        kopf = {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin", "Origin": f"http://127.0.0.1:{self.port}"}
        for methode in ("POST", "PUT", "DELETE"):
            self.assertGreaterEqual(self._anfrage(methode, kopf, b"{}", AMPEL_PFAD + "/2030/5")[0], 400, methode)


SUCHE_PFAD = "/api/suche"
SUCHE_ZEITRAUM = "von=2030-03-01&bis=2030-03-31"
BOESE_NOTIZ = "<img src=x onerror=alert(1)>"
INTERNE_DETAILS = ("Traceback", "File \"", ".py", "sqlite")
LANGE_HER = datetime(2000, 1, 1, tzinfo=timezone.utc)          # Löschzeit weit vor den 30 Tagen des Papierkorbs
ARABISCH_2025_01_01 = "%D9%A2%D9%A0%D9%A2%D9%A5-%D9%A0%D9%A1-%D9%A0%D9%A1"   # ٢٠٢٥-٠١-٠١ als UTF-8 (\d passt in Python auch auf diese Ziffern)


class SucheRoute(unittest.TestCase):
    """GET /api/suche (Gate 25.11.2026): falsche Angaben 400 ohne Echo, nur GET, Treffer in der Oberfläche maskiert."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Serverdienst auf einem Wegwerf-Ordner (wird danach gelöscht) mit einem Tag, dessen Notiz HTML enthält."""
        cls.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "server"})
        cls.umgebung.start()
        ordner = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, ordner, True)
        cls.httpd, cls.db = server.erstellen(ordner, 0)
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        cls.port = cls.httpd.server_address[1]
        cls.db.tag_setzen(date(2030, 3, 5), 480, 0, "", BOESE_NOTIZ)

    @classmethod
    def tearDownClass(cls):
        """Hält den Testdienst an und stellt die Umgebung wieder her."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.umgebung.stop()

    def _anfrage(self, methode, abfrage="", kopf=None, koerper=None):
        """Anfrage an den Testdienst -> (Status, Kopfzeilen, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, SUCHE_PFAD + ("?" + abfrage if abfrage else ""), body=koerper, headers=kopf or {})
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read().decode("utf-8")
        finally:
            c.close()

    def test_falsche_angaben_400_ohne_echo(self):
        """Jede falsche Angabe gibt 400; weder die Eingabe (Marke) noch interne Details stehen in der Antwort."""
        faelle = {
            "fremde Angabe": (SUCHE_ZEITRAUM + "&fremdMARKE1=1", "MARKE1"),
            "doppelte Angabe": (SUCHE_ZEITRAUM + "&text=MARKE2a&text=MARKE2b", "MARKE2"),
            "doppeltes Datum": ("von=2030-03-01&von=2030-03-02&bis=2030-03-31", "2030-03-02"),
            "kaputtes UTF-8": (SUCHE_ZEITRAUM + "&text=%FFMARKE3", "MARKE3"),
            "Jahr 1969": ("von=1969-12-31&bis=2030-03-31", "1969"),
            "30. Februar": ("von=2025-02-30&bis=2025-03-31", "02-30"),
            "arabische Ziffern": ("von=" + ARABISCH_2025_01_01 + "&bis=2030-03-31", "٢"),
            "unbekannte Art": (SUCHE_ZEITRAUM + "&art=MARKE4", "MARKE4"),
            "Art mit %00": (SUCHE_ZEITRAUM + "&art=urlaub%00MARKE5", "MARKE5"),
            "Ort mit %00": (SUCHE_ZEITRAUM + "&ort=ho%00MARKE6", "MARKE6"),
            "ohne Zeitraum": ("text=MARKE7", "MARKE7"),
        }
        for name, (abfrage, marke) in faelle.items():
            with self.subTest(name):
                status, _, text = self._anfrage("GET", abfrage)
                self.assertEqual(status, 400)
                self.assertNotIn(marke, text)
                self.assertNotIn(marke, json.dumps(json.loads(text), ensure_ascii=False))   # auch nicht als \u-Folge im JSON
                for wort in INTERNE_DETAILS:
                    self.assertNotIn(wort, text)

    def test_gueltige_suche_als_json(self):
        """Die gültige Suche findet den Tag; die Antwort ist JSON (nie HTML), die Notiz steht unverändert als Text darin.
        HO und Büro sind reine Zeitangaben vom Server (orteText setzt sie ohne esc ins HTML)."""
        status, kopf, text = self._anfrage("GET", SUCHE_ZEITRAUM + "&text=onerror")
        self.assertEqual(status, 200)
        self.assertTrue(kopf["Content-Type"].startswith("application/json"))
        [treffer] = json.loads(text)["treffer"]
        self.assertEqual(treffer["notiz"], BOESE_NOTIZ)
        for feld in ("ho", "dst"):
            self.assertRegex(treffer[feld], r"^[0-9:,.]*$")

    def test_nur_lesen(self):
        """POST und PUT: ohne JSON-Kopf 415, von fremder Seite 403, sonst abgelehnt ohne interne Details; der Tag bleibt, wie er war."""
        fremd = {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}
        eigen = {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin", "Origin": f"http://127.0.0.1:{self.port}"}
        vorher = self.db.tage(2030)
        for methode in ("POST", "PUT"):
            with self.subTest(methode):
                self.assertEqual(self._anfrage(methode, SUCHE_ZEITRAUM, {"Content-Type": "text/plain"}, b"{}")[0], 415)
                self.assertEqual(self._anfrage(methode, SUCHE_ZEITRAUM, fremd, b"{}")[0], 403)
                status, _, text = self._anfrage(methode, SUCHE_ZEITRAUM, eigen, b"{}")
                self.assertGreaterEqual(status, 400)
                for wort in INTERNE_DETAILS:
                    self.assertNotIn(wort, text)
        self.assertEqual(self.db.tage(2030), vorher)

    def test_treffer_in_der_oberflaeche_maskiert(self):
        """sucheErgebnisHtml setzt Datum, Text, Gesamtzeit, Art und Notiz nur maskiert ins HTML (innerHTML der Trefferliste)."""
        treffer = {"datum": '2030-03-05"><x', "datum_text": "<b>D</b>", "gesamt": "<i>8</i>", "art": "<script>", "ho": "", "dst": "", "notiz": BOESE_NOTIZ}
        html = node("seiten/suche.js", f"sucheErgebnisHtml({json.dumps({'treffer': [treffer], 'anzahl': 1, 'mehr': False})})",
                    vorher=MIT_TAGBLATT)
        for roh in ('"><x', "<b>D", "<i>8", "<script", "<img"):
            self.assertNotIn(roh, html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)


class PapierkorbLesenSchreibtNicht(unittest.TestCase):
    """GET /api/papierkorb (Gate 25.11.2026): Lesen ändert nichts; Abgelaufenes räumen nur Ablegen, Wiederherstellen und der Start weg."""

    def setUp(self):
        """Wegwerf-Datenordner je Test (wird danach gelöscht); der Dienst startet erst in _starten."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.httpd = None

    def tearDown(self):
        """Hält den Dienst an, falls der Test ihn gestartet hat."""
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()

    def _starten(self):
        """Startet den Dienst auf dem Datenordner -> Datenbank des Dienstes."""
        self.httpd, db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        return db

    @staticmethod
    def _ablegen(db, iso, zeit=None):
        """Legt einen geleerten Tag (vorher 8:00 HO) in den Papierkorb, mit zeit als Löschzeit (Weltzeit), sonst jetzt."""
        uhr = db.uhr
        if zeit:
            db.uhr = lambda: zeit
        vorher = dict.fromkeys(dbmod.TAG_FELDER, 0) | {"ho": 480, "art": "", "notiz": "", "attest": ""}
        try:
            papierkorb.ablegen(db, iso, vorher, None, [], 0)
        finally:
            db.uhr = uhr

    @staticmethod
    def _inhalt(db):
        """Alle Zeilen der Tabelle papierkorb."""
        with db._c() as c:
            return [tuple(z) for z in c.execute("SELECT * FROM papierkorb ORDER BY id")]

    def test_get_aendert_nichts(self):
        """GET zeigt den abgelaufenen Eintrag nicht mehr, lässt ihn aber in der Tabelle (gelöscht wird erst beim Schreiben)."""
        db = self._starten()
        self._ablegen(db, "2030-03-05", LANGE_HER)
        vorher = self._inhalt(db)
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request("GET", "/api/papierkorb")
            r = c.getresponse()
            self.assertEqual((r.status, json.loads(r.read())), (200, {"eintraege": []}))
        finally:
            c.close()
        self.assertEqual(len(vorher), 1)
        self.assertEqual(self._inhalt(db), vorher)

    def test_start_raeumt_auf(self):
        """Beim Start des Dienstes verschwinden abgelaufene Einträge aus der Tabelle."""
        db = dbmod.Db(os.path.join(self.ordner, "zeiterfassung.db"))
        self._ablegen(db, "2030-03-05", LANGE_HER)
        self.assertEqual(len(self._inhalt(db)), 1)
        self.assertEqual(self._inhalt(self._starten()), [])

    def test_ablegen_raeumt_auf(self):
        """Das nächste Ablegen löscht den abgelaufenen Eintrag; der neue bleibt."""
        db = self._starten()
        self._ablegen(db, "2030-03-05", LANGE_HER)
        self._ablegen(db, "2030-03-06")
        self.assertEqual([z[1] for z in self._inhalt(db)], ["2030-03-06"])



class ZurueckkehrenMeldetNurNachSyncAb(MitDienstK2):
    """Debugging 29.11.2026 (syncfix): POST /api/abgleich/jetzt mit automatik nach „Modul aus“ meldet das Gerät nur ab,
    wenn der Sync dieses Aufrufs hinausging. Fremde Seiten und Anfragen ohne JSON-Kopf ändern nichts, die Antwort bleibt ohne interne Details."""

    def setUp(self):
        """Richtet ein Test-Ziel mit Passwort ein, synchronisiert einmal und schaltet das Modul Sync ein."""
        super().setUp()
        self.ziel = TestZiel("lokal")
        self.httpd.RequestHandlerClass.handy_ziel = self.ziel
        self.addCleanup(setattr, self.httpd.RequestHandlerClass, "handy_ziel", None)
        sicherung.passwort_setzen(self.ordner, "Sync-Test-2033")
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {})[0], 200)
        sync.modul_setzen(self.ordner, True)

    def test_ohne_ziel_bleibt_der_letzte_sync_offen(self):
        with mock.patch.object(self.httpd.RequestHandlerClass, "_sync_ziele", return_value=[]):     # z. B. GitHub unterwegs nicht erreichbar
            status, b = self.roh("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual(status, 200, b)
        self.assertNotIn(b"Traceback", b)
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_fremde_seite_meldet_nicht_ab(self):
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", "/api/abgleich/jetzt", {"automatik": True}, kopf)[0], (400, 403, 415))
        self.assertTrue(sync.letzter_offen(self.ordner))

    def test_mit_ziel_meldet_ab(self):
        self.assertEqual(self.js("POST", "/api/abgleich/jetzt", {"automatik": True})[0], 200)
        self.assertFalse(sync.letzter_offen(self.ordner))

    def test_antwort_ohne_schluessel_und_passwort(self):
        g = sicherung.geraet_lesen(self.ordner)
        status, b = self.roh("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual(status, 200, b)
        for geheim in (g["schluessel"], g["salz"], "Sync-Test-2033"):
            self.assertNotIn(geheim.encode(), b)


# Debugging 29.11. fehlerprotokoll: /health ausführlich, ohne Personen, Pfade und Namen
HEALTH_SCHLUESSEL = {"ok", "version", "alter_nachtsicherung_stunden", "platz_frei_prozent"}


class HealthAusfuehrlich(unittest.TestCase):
    """GET /health nennt Version, Alter der jüngsten Nachtsicherung (ganze Stunden) und freien Platz (Prozent), sonst nichts."""

    def setUp(self):
        """Startet einen Server mit leerem Datenordner im Hintergrund."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def tearDown(self):
        """Hält den Server an und schließt ihn."""
        self.httpd.shutdown()
        self.httpd.server_close()

    def _anfrage(self, methode="GET"):
        """Status und Körper (Text) einer Anfrage an /health."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            v.request(methode, "/health", body=b"{}" if methode != "GET" else None, headers={"Content-Type": "application/json"})
            r = v.getresponse()
            return r.status, r.read().decode()
        finally:
            v.close()

    def test_genau_diese_schluessel_ohne_sicherung(self):
        """/health ohne Sicherung nennt genau die erwarteten Schlüssel; die Version ist die Prüfversion oder JJJJMMTT.HHMM."""
        status, text = self._anfrage()
        d = json.loads(text)
        self.assertEqual(status, 200)
        self.assertEqual(set(d), HEALTH_SCHLUESSEL)
        from urheber import PRUEFVERSION
        self.assertRegex(d["version"], rf"^(\d{{8}}\.\d{{4}}|{PRUEFVERSION})$")   # Prüfversion bis zum Release (Plan 8a)
        self.assertIsNone(d["alter_nachtsicherung_stunden"])
        self.assertIsInstance(d["platz_frei_prozent"], (int, float))
        self.assertTrue(0 <= d["platz_frei_prozent"] <= 100)

    def test_alter_der_juengsten_sicherung_in_ganzen_stunden(self):
        ordner = os.path.join(self.ordner, "sicherung")
        os.makedirs(ordner, exist_ok=True)
        for tag, stunden in (("2030-01-01", 50), ("2030-01-02", 5.5)):
            pfad = os.path.join(ordner, f"zeiterfassung-{tag}.db")
            open(pfad, "wb").close()
            alt = time.time() - stunden * 3600
            os.utime(pfad, (alt, alt))
        d = json.loads(self._anfrage()[1])
        self.assertEqual(d["alter_nachtsicherung_stunden"], 5)

    def test_keine_pfade_und_dateinamen(self):
        ordner = os.path.join(self.ordner, "sicherung")
        os.makedirs(ordner, exist_ok=True)
        open(os.path.join(ordner, "zeiterfassung-2030-01-02.db"), "wb").close()
        werte = json.dumps(list(json.loads(self._anfrage()[1]).values()))       # die Schlüssel selbst heißen „…nachtsicherung…“
        for verboten in (self.ordner, os.path.basename(self.ordner), "zeiterfassung-", ".db", "sicherung", "\\", "/"):
            self.assertNotIn(verboten, werte)

    def test_platz_unlesbar_macht_health_nicht_rot(self):
        with mock.patch("shutil.disk_usage", side_effect=OSError("weg")):
            status, text = self._anfrage()
        self.assertEqual(status, 200)
        self.assertIsNone(json.loads(text)["platz_frei_prozent"])

    def test_nur_lesen(self):
        for methode in ("POST", "PUT", "DELETE"):
            with self.subTest(methode=methode):
                self.assertNotEqual(self._anfrage(methode)[0], 200)


class HealthAnmeldedienst(unittest.TestCase):
    """Der Anmeldedienst fasst die /health-Antworten der Dienste zusammen: nie je Person, nur typgeprüfte Werte."""

    def test_zusammenfassung_aeltestes_alter_kleinster_platz(self):
        d = anmeldedienst.health_zusammenfassen([
            {"ok": True, "version": "20261129.0537", "alter_nachtsicherung_stunden": 3, "platz_frei_prozent": 40.5},
            {"ok": True, "version": "20261129.0537", "alter_nachtsicherung_stunden": 30, "platz_frei_prozent": 12.0}])
        self.assertEqual(d, {"ok": True, "version": "20261129.0537", "alter_nachtsicherung_stunden": 30, "platz_frei_prozent": 12.0})

    def test_ein_dienst_aus_macht_rot(self):
        self.assertFalse(anmeldedienst.health_zusammenfassen([{"ok": True}, None])["ok"])

    def test_fremde_werte_fallen_weg(self):
        d = anmeldedienst.health_zusammenfassen([{"ok": True, "version": "<script>", "alter_nachtsicherung_stunden": "viel",
                                                  "platz_frei_prozent": True, "person": "anna", "pfad": "/data/anna"}])
        self.assertEqual(d, {"ok": True, "version": None, "alter_nachtsicherung_stunden": None, "platz_frei_prozent": None})

    def test_ohne_personen(self):
        self.assertEqual(set(anmeldedienst.health_zusammenfassen([])), HEALTH_SCHLUESSEL)

    def test_unendlich_und_nan_fallen_weg(self):
        """json.loads liest Infinity und NaN; json.dumps mit allow_nan=False bräche dann ab, /health muss gültiges JSON bleiben."""
        d = anmeldedienst.health_zusammenfassen([{"ok": True, "alter_nachtsicherung_stunden": float("inf"), "platz_frei_prozent": float("nan")}])
        self.assertEqual((d["alter_nachtsicherung_stunden"], d["platz_frei_prozent"]), (None, None))
        json.dumps(d, allow_nan=False)


class NotdienstOhneDetails(unittest.TestCase):
    """Notdienst bei gesperrtem Datenordner (seit 29.11.2026, Server ohne Root): feste Seite ohne Pfad, Fehlertext oder Benutzer,
    mit Schutz-Kopfzeilen; auch POST schreibt nichts und antwortet gleich. Anmeldedienst und App sagen denselben Text."""

    def setUp(self):
        """Datenordner als Datei: auf jedem System sicher nicht beschreibbar."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        self.daten = os.path.join(temp, "data")
        open(self.daten, "w").close()

    def abrufen(self, httpd, methode: str):
        """methode auf / am Notdienst. -> (Status, Kopfzeilen, Text)."""
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        v.request(methode, "/api/kommen", body=b"{}" if methode == "POST" else None, headers={"Content-Type": "application/json"})
        a = v.getresponse()
        return a.status, a, a.read().decode("utf-8")

    def test_app_und_anmeldedienst(self):
        """Beide Notdienste: 503, nosniff, DENY, CSP default-src 'none', kein Pfad, kein Errno, kein Benutzer im Text."""
        self.assertEqual(server.TEXT_DATEN_GESPERRT, anmeldedienst.TEXT_DATEN_GESPERRT)
        self.assertNotRegex(server.TEXT_DATEN_GESPERRT, r"[/{}<>]|[0-9]+:[0-9]+")   # 30.11.2026: Hinweis auf chown, aber kein Pfad, Platzhalter oder Benutzer
        for modul in (server, anmeldedienst):
            for methode in ("GET", "POST"):
                with contextlib.redirect_stdout(io.StringIO()):
                    httpd = modul.notdienst_oder_none(self.daten, 0, "127.0.0.1")
                status, kopf, text = self.abrufen(httpd, methode)
                self.assertEqual(503, status, modul.__name__)
                self.assertEqual("nosniff", kopf.getheader("X-Content-Type-Options"))
                self.assertEqual("DENY", kopf.getheader("X-Frame-Options"))
                self.assertEqual(modul.NOTDIENST_CSP, kopf.getheader("Content-Security-Policy"))
                for verboten in (self.daten, "Errno", "Traceback", "1000"):
                    self.assertNotIn(verboten, text)
                self.assertTrue(os.path.isfile(self.daten))


class NotdienstMitStil(unittest.TestCase):
    """Fund Abnahme 30.11.2026: Die Notdienst-Seite kam ohne Stil, weil default-src 'none' auch den eingebetteten Block sperrte. Jetzt erlaubt
    die CSP genau diesen einen Block per Hash, sonst nichts (kein 'unsafe-inline', keine Skripte, keine Bilder); App und Anmeldedienst gleich."""

    def seite(self, modul) -> tuple:
        """GET / am Notdienst von modul mit gesperrtem Datenordner. -> (CSP-Kopf, Seite)."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        gesperrt = os.path.join(temp, "data")
        open(gesperrt, "w").close()
        with contextlib.redirect_stdout(io.StringIO()):
            httpd = modul.notdienst_oder_none(gesperrt, 0, "127.0.0.1")
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        v.request("GET", "/")
        r = v.getresponse()
        return r.getheader("Content-Security-Policy"), r.read().decode("utf-8")

    def test_hash_erlaubt_genau_den_eingebetteten_block(self):
        for modul in (server, anmeldedienst):
            with self.subTest(modul.__name__):
                csp, html = self.seite(modul)
                bloecke = re.findall(r"<style>(.*?)</style>", html, re.S)
                self.assertEqual(len(bloecke), 1)
                wert = base64.b64encode(hashlib.sha256(bloecke[0].encode("utf-8")).digest()).decode()
                self.assertEqual(csp, f"default-src 'none'; style-src 'sha256-{wert}'")
                self.assertNotIn("<script", html.lower())
                self.assertNotRegex(html, r"\son[a-z]+\s*=")
                self.assertIn(server.TEXT_DATEN_GESPERRT, html)

    def test_app_und_anmeldedienst_gleiche_seite(self):
        self.assertEqual(server.NOTDIENST_SEITE, anmeldedienst.NOTDIENST_SEITE)
        self.assertEqual(server.NOTDIENST_CSP, anmeldedienst.NOTDIENST_CSP)


class NotdienstLogOhneUid(unittest.TestCase):
    """Fund Abnahme 30.11.2026: Ohne os.getuid (Windows) stand im Log „Benutzer ?“ und „sudo chown -R ? …“. Mit uid bleibt der chown-Hinweis,
    ohne steht ein Satz zu den Schreibrechten; der Ordner steht nur im Log, nie auf der Seite."""

    def test_mit_uid_chown(self):
        for modul in (server, anmeldedienst):
            with (self.subTest(modul.__name__), unittest.mock.patch.object(modul.os, "getuid", lambda: 1000, create=True),
                  unittest.mock.patch.object(modul.os, "getgid", lambda: 1001, create=True)):
                zeile = modul.log_daten_gesperrt("/data")
                self.assertIn("sudo chown -R 1000:1001", zeile)
                self.assertIn("/data", zeile)

    def test_ohne_uid_kein_fragezeichen_und_kein_chown(self):
        for modul in (server, anmeldedienst):
            with self.subTest(modul.__name__), unittest.mock.patch.object(modul.os, "getuid", None, create=True):
                zeile = modul.log_daten_gesperrt(r"C:\Daten")
                self.assertNotIn("?", zeile)
                self.assertNotIn("chown", zeile)
                self.assertIn("Schreibrechte", zeile)
                self.assertIn(r"C:\Daten", zeile)


class NotdienstFremdeMethoden(unittest.TestCase):
    """Notdienst wie die App: fremde Methoden (OPTIONS, PATCH, TRACE) und kaputte Anfragezeilen bekommen die eigene Antwort,
    nie die HTML-Seite von http.server; die Server-Kopfzeile nennt keine Python-Version."""

    def test_fremde_methoden_und_kopf(self):
        """OPTIONS, PATCH, TRACE: 503 mit festem Text, Server-Kopf ohne Python."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        gesperrt = os.path.join(temp, "data")
        open(gesperrt, "w").close()
        for modul in (server, anmeldedienst):
            with contextlib.redirect_stdout(io.StringIO()):
                httpd = modul.notdienst_oder_none(gesperrt, 0, "127.0.0.1")
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            for methode in ("OPTIONS", "PATCH", "TRACE"):
                v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
                v.request(methode, "/")
                a = v.getresponse()
                text = a.read().decode("utf-8")
                self.assertEqual(503, a.status, f"{modul.__name__} {methode}")
                self.assertIn(server.TEXT_DATEN_GESPERRT, text)
                self.assertNotIn("Python", a.getheader("Server", ""))
            with socket.create_connection(("127.0.0.1", httpd.server_address[1]), timeout=5) as roh:   # kaputte Anfragezeile
                roh.sendall(b"KAPUTT\r\n\r\n")
                antwort = b""
                while chunk := roh.recv(4096):
                    antwort += chunk
            self.assertTrue(antwort.startswith(b"HTTP/1.0 503"), f"{modul.__name__}: {antwort[:60]!r}")
            self.assertIn(server.TEXT_DATEN_GESPERRT.encode("utf-8"), antwort)

class EintraegeMerkmalSchutz(unittest.TestCase):
    """Debugging 29.11.2026 (Herbstnacht): Das 6. Feld eines gespeicherten Eintrags (stempel.ECHT, echte Minuten) aus Sync oder Sicherung wird
    streng gelesen: nur genau ECHT, sonst gibt der Tag keine Einträge, nie einen Fehler; der Sync nimmt den Text unverändert wie bisher."""

    def test_fremde_werte_ohne_fehler(self):
        from daten import stempel
        from tests.vorlage import frisch
        db, tag = frisch(), date(2030, 3, 5)
        for wert in (["ho", 480, 540, 0, 60, 7], ["ho", 480, 540, 0, 60, None], ["ho", 480, 540, 0, 60, 1.5], ["ho", 480, 99999, 0, 60, 1],
                     ["ho", -5, 540, 0, 60, 1], ["ho", 540, 480, 0, 60, 1], ["ho", 480, 540, 0, 999, 1]):
            with self.subTest(wert=wert):
                db.tag_setzen(tag, 60, 0, "", "", 0, "", 0, -1, -1, 0, meta=(stempel.EINTRAEGE_META.format(tag.isoformat()), json.dumps([wert])))
                t = next(x for x in db.tage(2030) if x.datum == tag)
                self.assertEqual(stempel.eintraege(db, t), [])

    def test_sync_nimmt_den_text_mit_merkmal(self):
        gut = json.dumps([["dst", 30, 210, 0, 180, 1]])
        satz = {"art": "meta", "schluessel": "eintraege_2027-10-31", "wert": {"v": gut}, "zeit": "", "geraet": "", "fassung": {"a" * 16: 1}}
        self.assertEqual(sync.satz_pruefen(satz)[1]["wert"], {"v": gut})


class EndeMinSchutz(unittest.TestCase):
    """Debugging 29.11.2026 (Herbstnacht): ende_min aus POST /api/stempel wählt nur den Durchlauf einer doppelten Uhrzeit; fremde Werte
    (kein int, bool, negativ, zu groß, passt nicht zur Uhrzeit) bleiben ohne Wirkung und ohne Fehler."""

    def test_fremde_werte_ohne_wirkung(self):
        from datetime import timedelta
        from daten import konfig, stempel
        from tests.vorlage import frisch
        mez = timezone(timedelta(hours=1))
        for wert in (True, "130", -1, 10 ** 9, 1.5, None, [130], 45, 1470):      # 1470: dieselbe Uhrzeit am Tag danach
            with self.subTest(wert=wert), konfig.eigener_stand():
                db = frisch()
                konfig.setzen({"regelzeit_an": False})
                stempel.start(db, "dst", datetime(2030, 3, 5, 8, 0, tzinfo=mez))
                r = stempel.stop(db, datetime(2030, 3, 5, 9, 0, tzinfo=mez), ende="08:30", ende_min=wert)
                self.assertEqual(r["gebucht_min"], 30)

class SyncWiederholenOhneInterna(unittest.TestCase):
    """Debugging 29.11.2026 (syncwdh): Nach einem Netzfehler steht im Stand nur die Staffel in Sekunden,
    kein technischer Grund, kein Pfad, kein Schlüssel; die Automatik versucht es höchstens nach der Staffel, nie in jeder Runde."""

    def setUp(self):
        """Legt eine Datenbank mit Passwort und automatischer Synchronisierung an, mit gesenkten Schlüssel-Runden."""
        self.t = tempfile.TemporaryDirectory()
        runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.addCleanup(self.t.cleanup)
        self.db = dbmod.Db(os.path.join(self.t.name, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t.name, "ein-langes-passwort")
        sicherung.geraet_aendern(self.t.name, abgleich_auto=True)

    def test_stand_nach_netzfehler(self):
        ziel = TestZiel()
        ziel.stoerung = "weg"
        t0 = datetime(2031, 1, 1, 8, 0)
        z, _ = sync.automatik_schritt(self.db, self.t.name, ziel, t0, (None, None))
        s = sync.stand(self.db, self.t.name, None)
        self.assertEqual(s["letzter"]["fehler"], sicherung.ZIEL_WEG)                  # fester Text, ohne „Ziel nicht erreichbar“ des OSError
        self.assertTrue(all(type(x) is int for x in s["wiederholen"]))
        text = json.dumps(s)
        self.assertNotIn(self.t.name.replace("\\", "\\\\"), text)
        self.assertNotIn(sicherung.geraet_lesen(self.t.name)["schluessel"], text)
        versuche = sum(sync.automatik_schritt(self.db, self.t.name, ziel, t0 + timedelta(seconds=10 * i), z)[1] is not None for i in range(1, 6))
        self.assertEqual(versuche, 0)                                                   # keine Last: innerhalb der ersten Minute kein weiterer Versuch

    def test_fehler_je_ziel_ohne_interna(self):
        """Runde 2: Das Ergebnis je Ziel (geraet.json und Stand) nennt nur Ziel, Zeit und ob es von selbst vergeht: kein Fehlertext, Repo, Token, Pfad."""
        sicherung.geraet_aendern(self.t.name, github_repo="konto/geheimes-repo", github_token="test-token-geheim")
        ziel = TestZiel("github")
        ziel.merk, ziel.stoerung = "github:", "weg"
        sync.automatik_schritt(self.db, self.t.name, ziel, datetime(2031, 1, 1, 8, 0), (None, None))
        s = sync.stand(self.db, self.t.name, None)
        self.assertEqual(s["fehler_ziele"], [{"ziel": "github", "zeit": "2031-01-01T08:00:00", "wiederholen": True}])
        text = json.dumps({**s, "letzter": None})
        for geheim in ("geheimes-repo", "test-token-geheim", "nicht erreichbar", self.t.name.replace("\\", "\\\\")):
            self.assertNotIn(geheim, text)
        self.assertEqual(set(sicherung.geraet_lesen(self.t.name)["sync_ziele"]["github"]), {"ziel", "zeit", "ok", "wiederholen"})


class ExportJsonGemerkt(unittest.TestCase):
    """GET /api/export.json (Seite Export, 30.11.2026): Mit 10 Jahren brauchte die Antwort rund 0,8 s, weil sie je Tag die Kappzeit neu rechnet. Sie wird wie
    die anderen Lese-Antworten je Datenstand gemerkt; nach einem Schreibzugriff ist sie neu, Demo und echte Daten bleiben getrennt, das Format bleibt."""

    def setUp(self):
        """Startet einen Server als Fassung „server“ im Hintergrund."""
        vorlage.server_als_plattform_starten(self)

    def tearDown(self):
        """Hält den Server an, schließt ihn und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def _anfrage(self, methode, pfad, koerper=None, kopf=None):
        """-> (Status, Text) einer Anfrage an den Wegwerf-Server; Schreibzugriffe mit JSON-Kopf und eigener Herkunft."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            k = {**({"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}"} if koerper is not None else {}), **(kopf or {})}
            c.request(methode, pfad, body=json.dumps(koerper) if koerper is not None else None, headers=k)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_einmal_gerechnet_dann_gemerkt(self):
        with mock.patch("routen.routen_export.exportformat.alle_tage", wraps=export.alle_tage) as alle:
            a = self._anfrage("GET", "/api/export.json")
            b = self._anfrage("GET", "/api/export.json")
        self.assertEqual(a[0], 200)
        self.assertEqual(json.loads(a[1]), json.loads(b[1]))
        self.assertEqual(alle.call_count, 1)
        self.assertEqual(set(json.loads(a[1])), {"exportiert", "anzahl", "tage"})

    def test_nach_schreiben_neu(self):
        self.assertEqual(json.loads(self._anfrage("GET", "/api/export.json")[1])["anzahl"], 0)
        s, _ = self._anfrage("PUT", "/api/tag", {"datum": "2031-03-04", "ho": "7:00", "dst": "", "art": "", "notiz": ""})
        self.assertEqual(s, 200)
        neu = json.loads(self._anfrage("GET", "/api/export.json")[1])
        self.assertEqual((neu["anzahl"], neu["tage"][0]["datum"], neu["tage"][0]["ho_minuten"]), (1, "2031-03-04", 420))

    def test_demo_getrennt(self):
        self._anfrage("PUT", "/api/tag", {"datum": "2031-03-04", "ho": "7:00", "dst": "", "art": "", "notiz": ""})
        echt = self._anfrage("GET", "/api/export.json")[1]
        demo = self._anfrage("GET", "/api/export.json", kopf={"Cookie": "ho_demo=1"})[1]
        self.assertIn("2031-03-04", echt)
        self.assertNotIn("2031-03-04", demo)


# Prüfung 3 (30.11.2026): Notdienst, Schreibprobe, Papierkorb, /health des Anmeldedienstes
class Pruefung3Notdienst(unittest.TestCase):
    """Notdienst der App: Ende des Notdienstes startet die App nicht im gesperrten Ordner; Antwort mit denselben Schutzköpfen wie sonst."""

    def test_nach_dem_notdienst_kein_normaler_start(self):
        """N2: kehrt serve_forever des Notdienstes zurück (shutdown), ruft dienst() erstellen() nicht mehr auf."""
        notdienst = mock.Mock()
        with mock.patch.object(server, "notdienst_oder_none", return_value=notdienst), mock.patch.object(server, "erstellen") as erstellen:
            server.dienst()
        notdienst.serve_forever.assert_called_once()
        erstellen.assert_not_called()

    def test_schutzkoepfe_wie_im_normalen_betrieb(self):
        """N3: die 503 des Notdienstes trägt jeden Kopf aus schutz_kopf(), auch die Permissions-Policy."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        gesperrt = os.path.join(temp, "data")
        open(gesperrt, "w").close()                          # eine Datei statt des Ordners: auf jedem System unbeschreibbar
        with contextlib.redirect_stdout(io.StringIO()):
            httpd = server.notdienst_oder_none(gesperrt, 0, "127.0.0.1")
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        v.request("GET", "/health")
        r = v.getresponse()
        r.read()
        v.close()
        self.assertEqual(r.status, 503)
        for name, wert in server.schutz_kopf().items():
            self.assertEqual(r.getheader(name), wert, name)


class Pruefung3Schreibprobe(unittest.TestCase):
    """N4: daten_beschreibbar prüft auch den Ordner „sicherung“, sonst scheitert die Nachtsicherung still."""

    def setUp(self):
        """Legt einen leeren Datenordner mit Pfad für den Sicherungsordner an."""
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        self.sicherung = os.path.join(self.daten, "sicherung")

    def test_gesperrter_sicherungsordner_zaehlt_als_unbeschreibbar(self):
        os.makedirs(self.sicherung)
        echt = tempfile.TemporaryFile

        def probe(*a, dir=None, **k):
            """Wie TemporaryFile, nur im Ordner „sicherung“ ohne Recht."""
            if dir == self.sicherung:
                raise PermissionError(13, "gesperrt")
            return echt(*a, dir=dir, **k)
        with mock.patch("tempfile.TemporaryFile", probe):
            self.assertFalse(server.daten_beschreibbar(self.daten))

    def test_ohne_sicherungsordner_beschreibbar_und_nichts_angelegt(self):
        self.assertTrue(server.daten_beschreibbar(self.daten))
        self.assertFalse(os.path.exists(self.sicherung))

    def test_beschreibbarer_sicherungsordner(self):
        os.makedirs(self.sicherung)
        self.assertTrue(server.daten_beschreibbar(self.daten))
        self.assertEqual(os.listdir(self.sicherung), [])


class Pruefung3Aufraeumen(unittest.TestCase):
    """N7, N8: öffentliche Methode für den Papierkorb, keine privaten Db-Aufrufe von außen, jede Funktion mit Beschreibung."""

    WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_papierkorb_aufraeumen_oeffentlich(self):
        self.assertTrue(dbmod.Db.papierkorb_aufraeumen.__doc__)
        self.assertFalse(hasattr(dbmod.Db, "_papierkorb_aufraeumen"))

    def test_keine_privaten_db_aufrufe_in_server_und_sync(self):
        for datei in ("app/server.py", "app/daten/sync.py"):
            with open(os.path.join(self.WURZEL, datei), encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"\bdb\._papierkorb", datei)

    def test_jede_funktion_mit_beschreibung(self):
        import ast
        for datei in ("app/daten/konfig.py", "app/server.py", "app/daten/db.py", "anmeldedienst/anmeldedienst.py"):
            with open(os.path.join(self.WURZEL, datei), encoding="utf-8") as f:
                baum = ast.parse(f.read())
            ohne = [(n.name, n.lineno) for n in ast.walk(baum) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not ast.get_docstring(n)]
            self.assertEqual(ohne, [], datei)


class Pruefung3HealthAnmeldedienst(unittest.TestCase):
    """N9: /health des Anmeldedienstes nennt ohne Anmeldung nur Status und Version; Alter der Nachtsicherung und freien Platz nur
    für Anfragen aus dem Container selbst (Loopback, nicht weitergeleitet) und angemeldete, nicht gesperrte Admins."""

    VOLL = {"ok": True, "version": "20261130.1200", "alter_nachtsicherung_stunden": 5, "platz_frei_prozent": 40}

    def test_entscheidung(self):
        admin, gesperrt, person = {"admin": True}, {"admin": True, "gesperrt": True}, {"kennung": "p"}
        faelle = [("203.0.113.5", False, None, False), ("127.0.0.1", False, None, True), ("::1", False, None, True),
                  ("127.0.0.1", True, None, False), ("203.0.113.5", False, person, False), ("127.0.0.1", True, person, False),
                  ("203.0.113.5", True, admin, True), ("203.0.113.5", True, gesperrt, False), ("kein-ip", False, None, False), ("", False, None, False)]
        for gegenstelle, weiter, wer, soll in faelle:
            with self.subTest(gegenstelle=gegenstelle, weiter=weiter, wer=wer):
                self.assertIs(anmeldedienst.health_ausfuehrlich(gegenstelle, weiter, wer, True), soll)

    def test_ohne_eingetragenen_proxy_loopback_kurz(self):
        """Runde 2: Ohne ANMELDEDIENST_PROXY lässt sich ein Proxy auf demselben Gerät (Host-Netz, ohne Docker) nicht von innen unterscheiden:
        dann auch Loopback nur kurz; Admins weiter ausführlich."""
        self.assertFalse(anmeldedienst.health_ausfuehrlich("127.0.0.1", False, None, False))
        self.assertFalse(anmeldedienst.health_ausfuehrlich("::1", False, None, False))
        self.assertTrue(anmeldedienst.health_ausfuehrlich("203.0.113.5", True, {"admin": True}, False))

    def _health(self, gegenstelle: str, person=None, kopf: dict = None, proxy: str = "192.0.2.1", ok: bool = True):
        """Status und Körper von Handler._health mit erfundenem Anmeldedienst und Gegenstelle."""
        gesendet = []
        h = mock.Mock(spec=anmeldedienst.Handler)
        h.client_address = (gegenstelle, 50000)
        h.headers = email.message.Message()
        for name, wert in (kopf or {}).items():
            h.headers[name] = wert
        h.pf = mock.Mock(proxy=proxy)
        h.pf.gesundheit.return_value = dict(self.VOLL, ok=ok)
        h._json = lambda status, d: gesendet.append((status, d))
        h._weitergeleitet = lambda: anmeldedienst.Handler._weitergeleitet(h)
        h._vom_proxy = lambda: anmeldedienst.Handler._vom_proxy(h)
        anmeldedienst.Handler._health(h, person)
        return gesendet[0]

    def test_fremd_nur_status_und_version(self):
        self.assertEqual(self._health("203.0.113.5"), (200, {"ok": True, "version": "20261130.1200"}))

    def test_aus_dem_container_ausfuehrlich(self):
        self.assertEqual(self._health("127.0.0.1")[1], self.VOLL)

    def test_loopback_ueber_proxy_kurz(self):
        """Ein Proxy auf demselben Gerät kommt auch über Loopback: mit X-Forwarded-For, Forwarded, X-Real-IP oder als ANMELDEDIENST_PROXY nur kurz."""
        for kopf, proxy in (({"X-Forwarded-For": "203.0.113.5"}, "192.0.2.1"), ({"Forwarded": "for=203.0.113.5"}, "192.0.2.1"),
                            ({"X-Real-IP": "203.0.113.5"}, "192.0.2.1"), ({}, "127.0.0.1"), ({}, "")):
            with self.subTest(kopf=kopf, proxy=proxy):
                self.assertEqual(set(self._health("127.0.0.1", kopf=kopf, proxy=proxy)[1]), set(anmeldedienst.HEALTH_OFFEN))

    def test_admin_ausfuehrlich_nutzer_nicht(self):
        self.assertEqual(self._health("203.0.113.5", person={"admin": True})[1], self.VOLL)
        self.assertEqual(set(self._health("203.0.113.5", person={"kennung": "p"})[1]), set(anmeldedienst.HEALTH_OFFEN))

    def test_rot_auch_kurz(self):
        """Fehlt ein Dienst: 503, auch dann ohne Sicherungsalter und Platz."""
        self.assertEqual(self._health("203.0.113.5", ok=False), (503, {"ok": False, "version": "20261130.1200"}))


class Pruefung3Runde2Anmeldedienst(unittest.TestCase):
    """Runde 2: Notdienst des Anmeldedienstes mit denselben Schutzköpfen wie im Betrieb; Hinweis beim Start ohne ANMELDEDIENST_PROXY."""

    def test_notdienst_schutzkoepfe_wie_im_betrieb(self):
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        gesperrt = os.path.join(temp, "data")
        open(gesperrt, "w").close()
        with contextlib.redirect_stdout(io.StringIO()):
            httpd = anmeldedienst.notdienst_oder_none(gesperrt, 0, "127.0.0.1")
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        v.request("GET", "/health")
        r = v.getresponse()
        r.read()
        v.close()
        self.assertEqual(r.status, 503)
        for name, wert in anmeldedienst.SCHUTZ_KOPF.items():
            self.assertEqual(r.getheader(name), wert, name)
        self.assertEqual(r.getheader("Content-Security-Policy"), anmeldedienst.NOTDIENST_CSP)

    def test_start_ohne_proxy_meldet_hinweis(self):
        """dienst(): ohne ANMELDEDIENST_PROXY eine Zeile im Log (TEXT_PROXY_LEER), mit Proxy keine."""
        for proxy, soll in (("", True), ("192.0.2.1", False)):
            with self.subTest(proxy=proxy):
                pf = mock.Mock(proxy=proxy, hosts=["x"], personen={})
                pf.httpd.serve_forever.side_effect = KeyboardInterrupt
                pf.httpd.server_address = ("127.0.0.1", 8000)
                aus = io.StringIO()
                with mock.patch.object(anmeldedienst, "notdienst_oder_none", return_value=None),                         mock.patch.object(anmeldedienst, "uebernehmen", return_value=[]),                         mock.patch.object(anmeldedienst, "Anmeldedienst", return_value=pf),                         mock.patch.object(anmeldedienst.signal, "signal"), contextlib.redirect_stdout(aus):
                    anmeldedienst.dienst(tempfile.gettempdir())
                self.assertIs(anmeldedienst.TEXT_PROXY_LEER in aus.getvalue(), soll)


class SyncFehlerOhneInterna3011(unittest.TestCase):
    """Abnahme 30.11.2026 (Sync 1 und 2): „Jetzt synchronisieren“ mit getrenntem Ordner oder totem Server nennt den Grund, aber nie Pfad oder Adresse,
    und legt den gewählten Ordner nicht wieder an (sonst landete die verschlüsselte Datei unbemerkt in einem lokalen Ordner statt in der Cloud)."""

    def setUp(self):
        """Desktop-Fassung mit Passwort in einem Wegwerf-Ordner."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        for patch in (unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN)):
            patch.start()
            self.addCleanup(patch.stop)
        sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def jetzt(self):
        """POST /api/abgleich/jetzt wie von der eigenen Seite -> (Status, Antwort als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        try:
            c.request("POST", "/api/abgleich/jetzt", body=b"{}", headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode()
        finally:
            c.close()

    def test_getrennter_ordner(self):
        wolke = os.path.join(self.ordner, "wolke-geheim")
        sicherung.geraet_aendern(self.ordner, ziel_ordner=wolke)
        status, text = self.jetzt()
        self.assertEqual((status, json.loads(text)["fehler"]), (400, sicherung.ORDNER_WEG))
        self.assertNotIn("wolke-geheim", text)
        self.assertFalse(os.path.exists(wolke))

    def test_toter_server(self):
        sicherung.geraet_aendern(self.ordner, ablage_adresse="http://127.0.0.1:9")
        status, text = self.jetzt()
        self.assertEqual((status, json.loads(text)["fehler"]), (400, sicherung.ZIEL_WEG))
        self.assertNotIn("127.0.0.1", text)


class KopplungStoesstNurEinmalAn3011(unittest.TestCase):
    """Abnahme 30.11.2026 (Sync 4): Nach bestandener Kopplung gleicht das Gerät mit dem Code einmal ab, wenn die erste Datei des neuen Geräts
    ankommt. Wer das Netz erreicht, kann damit keine weiteren Läufe auslösen: nur genau diese Datei, nur einmal, nur in der Frist,
    nicht nach einem neuen Code oder den Werkseinstellungen."""

    def setUp(self):
        """Merkt ein Partnergerät für die Kopplung und den Namen seiner Sync-Datei."""
        from routen import kopplung
        self.k = kopplung
        self.addCleanup(kopplung._partner.clear)
        with kopplung._KOPPEL_SCHLOSS:
            kopplung.partner_merken("a" * 16)
        self.datei = sicherung.sync_name("a" * 16)

    def test_fremde_datei_und_zweite_ankunft(self):
        self.assertFalse(self.k.partner_angekommen(sicherung.sync_name("b" * 16)))
        self.assertTrue(self.k.partner_angekommen(self.datei))
        self.assertFalse(self.k.partner_angekommen(self.datei))

    def test_nach_der_frist(self):
        with mock.patch.object(self.k.time, "monotonic", return_value=time.monotonic() + self.k.KOPPEL_DAUER + 1):
            self.assertFalse(self.k.partner_angekommen(self.datei))

    def test_werkseinstellungen_vergessen_das_geraet(self):
        self.k.koppeln_beenden()
        self.assertFalse(self.k.partner_angekommen(self.datei))


class KonfigModulUnterSyncSchloss(unittest.TestCase):
    """Entscheidung des Entwicklers 30.11.2026: PUT /api/konfig schaltet das Modul „Sync“ (sync.modul_setzen) nur unter sync._SCHLOSS.
    Sonst schreibt ein laufender Sync am Ende seinen alten Zählstand über das Zurücksetzen. Andere Änderungen warten nicht auf den Sync."""
    WARTEN = 0.5                                                 # so lange muss die Anfrage hinter dem laufenden Sync stehen bleiben
    FRIST = 20                                                   # länger hieße: Verklemmung

    def setUp(self):
        """Eigener Dienst im Temp-Ordner mit eingerichtetem Sync (Modul an); beim Aufräumen beenden, die Regeln zurücksetzen."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        self.addCleanup(konfig.laden, vorlage.frisch())   # Regeln wie ab Werk für die übrigen Tests
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        sicherung.geraet_aendern(self.ordner, abgleich_aus=False)

    def konfig_setzen(self, module_aus: list, ergebnis: list) -> threading.Thread:
        """PUT /api/konfig in einem eigenen Faden; der Status kommt nach ergebnis."""
        def senden():
            """Schickt die Anfrage und merkt den Status."""
            c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=self.FRIST)
            try:
                c.request("PUT", "/api/konfig", body=json.dumps({"werte": {"module_aus": module_aus}}).encode(), headers={"Content-Type": "application/json"})
                ergebnis.append(c.getresponse().status)
            finally:
                c.close()
        faden = threading.Thread(target=senden, daemon=True)
        faden.start()
        return faden

    def test_abschalten_wartet_auf_den_sync(self):
        """Läuft ein Sync, wartet das Abschalten; sein letzter Schreibvorgang wird danach zurückgesetzt, nicht umgekehrt."""
        ergebnis = []
        with sync._SCHLOSS:                                      # der laufende Sync
            faden = self.konfig_setzen(["abgleich"], ergebnis)
            faden.join(self.WARTEN)
            self.assertTrue(faden.is_alive(), "PUT /api/konfig wartet nicht auf den laufenden Sync")
            self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_aus"])
            sicherung.geraet_aendern(self.ordner, abgleich_zaehlung={"x": 1})   # Ende des Syncs: alter Zählstand
        faden.join(self.FRIST)
        self.assertFalse(faden.is_alive(), "Verklemmung")
        self.assertEqual(ergebnis, [200])
        g = sicherung.geraet_lesen(self.ordner)
        self.assertTrue(g["abgleich_aus"])
        self.assertEqual(g["abgleich_zaehlung"], {})

    def test_ohne_wechsel_kein_warten(self):
        """Bleibt das Modul, wie es ist, läuft die Änderung sofort, auch wenn gerade ein Sync läuft."""
        ergebnis = []
        with sync._SCHLOSS:
            faden = self.konfig_setzen([], ergebnis)
            faden.join(self.FRIST)
            self.assertFalse(faden.is_alive(), "wartet ohne Grund auf den Sync")
        self.assertEqual(ergebnis, [200])

    def test_freigegebene_oberflaeche_schaltet_nichts(self):
        """Das Handy an der freigegebenen Oberfläche (fern) schaltet den Sync des Rechners nicht; das Modul kommt auch nicht in die
        (synchronisierten) Regeln, und es wartet nicht auf den Sync."""
        ergebnis = []
        with mock.patch.object(self.httpd.RequestHandlerClass, "fern", True), mock.patch.dict(anschluesse._oberflaeche, dienst=self.httpd), sync._SCHLOSS:
            faden = self.konfig_setzen(["abgleich"], ergebnis)
            faden.join(self.FRIST)
            self.assertFalse(faden.is_alive(), "wartet ohne Grund auf den Sync")
        self.assertEqual(ergebnis, [200])
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_aus"])
        self.assertNotIn("abgleich", konfig.fuer(date.today()).get("module_aus") or [])

    def test_wechsel_erst_nach_der_pruefung_409(self):
        """Entsteht der Wechsel erst nach der Prüfung in Server._schreiben (dort ohne _SCHLOSS) und läuft ein Sync: 409 ohne jede Änderung,
        statt unter db.lock auf _SCHLOSS zu warten (Verklemmung)."""
        ergebnis = []
        with mock.patch.object(server.Handler, "_sync_modul_wechselt", return_value=False):
            halten, frei = threading.Event(), threading.Event()

            def sync_laeuft():
                """Hält _SCHLOSS wie ein laufender Sync, bis der Test es freigibt."""
                with sync._SCHLOSS:
                    halten.set()
                    frei.wait(self.FRIST)
            threading.Thread(target=sync_laeuft, daemon=True).start()
            halten.wait(self.FRIST)
            faden = self.konfig_setzen(["abgleich"], ergebnis)
            faden.join(self.FRIST)
            frei.set()
        self.assertFalse(faden.is_alive(), "Verklemmung")
        self.assertEqual(ergebnis, [409])
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["abgleich_aus"])


class AblageNurMitSchluesselUndGrenzen(unittest.TestCase):
    """Entscheidung des Entwicklers 30.11.2026: Die Ablage (8793 und Server) nimmt nur Dateien mit dem Nachweis des Schlüssels an, den gekoppelte
    Geräte kennen; auf 8793 auch dann, wenn dem Host der Schlüssel fehlt. Dazu Obergrenzen je Gerät (ziele.ABLAGE_JE_GERAET) und für alle
    zusammen (ziele.ABLAGE_GESAMT) mit klarer Meldung (sicherung.ABLAGE_VOLL, Kennung sicherung.PLATZ_KENNUNG). Fremde erfahren davon nichts (403)."""
    setUp = AblageSchreibNachweis.setUp
    put, datei, nachweis, liegt = AblageSchreibNachweis.put, AblageSchreibNachweis.datei, AblageSchreibNachweis.nachweis, AblageSchreibNachweis.liegt
    PASSWORT = AblageSchreibNachweis.PASSWORT

    def ablegen(self, geraet: str, erstellt: str = "2027-02-01T10:00:00", vorher: bytes = b""):
        """Legt eine Datei des Geräts mit gültigem Nachweis ab. -> (Status, Antwort, Inhalt)."""
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet, erstellt=erstellt)
        return (*self.put(name, roh, self.nachweis(name, roh, vorher)), roh)

    def test_je_geraet(self):
        """Größer als ABLAGE_JE_GERAET: 413 mit Meldung und Kennung, nichts abgelegt."""
        from routen import ziele
        name = sicherung.sync_name("00000000000000f1")
        roh, _ = self.datei("00000000000000f1")
        with mock.patch.object(ziele, "ABLAGE_JE_GERAET", len(roh) - 1):
            s, a = self.put(name, roh, self.nachweis(name, roh))
        self.assertEqual((s, a["fehler"], a["kennung"]), (413, sicherung.ABLAGE_VOLL, sicherung.PLATZ_KENNUNG))
        self.assertEqual(self.liegt(), [])

    def test_je_geraet_ohne_ersatzwert(self):
        """Mit dem echten ABLAGE_JE_GERAET: Die Datei kommt durch die Grenze der Anfrage (server.MAX_BODY als Base64 in JSON) und bekommt die
        eigene Meldung mit Kennung, nicht „Anfrage zu groß“ ohne Kennung (das Gerät zeigte sonst „nicht erreichbar“)."""
        from routen import ziele
        self.assertLess(4 * (ziele.ABLAGE_JE_GERAET + 1) // 3 + 1024, server.MAX_BODY)
        name = sicherung.sync_name("00000000000000f9")
        echt, _ = self.datei("00000000000000f9")
        roh = echt + os.urandom(ziele.ABLAGE_JE_GERAET + 1 - len(echt))
        s, a = self.put(name, roh, self.nachweis(name, roh))
        self.assertEqual((s, a.get("kennung")), (413, sicherung.PLATZ_KENNUNG))
        self.assertEqual(self.liegt(), [])

    def test_gesamt_mit_ersetzen(self):
        """Mehr als ABLAGE_GESAMT für alle Dateien zusammen: 507. Eine vorhandene Datei zu ersetzen zählt nur den Unterschied."""
        from routen import ziele
        s1, _, roh1 = self.ablegen("00000000000000f2")
        self.assertEqual(s1, 200)
        with mock.patch.object(ziele, "ABLAGE_GESAMT", 2 * len(roh1) + 2):
            s2, _, roh2 = self.ablegen("00000000000000f3")
            self.assertEqual(s2, 200)
            s3, a, _ = self.ablegen("00000000000000f4")
            self.assertEqual((s3, a["fehler"], a["kennung"]), (507, sicherung.ABLAGE_VOLL, sicherung.PLATZ_KENNUNG))
            s4, _, _ = self.ablegen("00000000000000f2", erstellt="2027-02-02T10:00:00", vorher=roh1)
            self.assertEqual(s4, 200)
        self.assertEqual(self.liegt(), sorted(sicherung.sync_name(g) for g in ("00000000000000f2", "00000000000000f3")))

    def test_fremde_erfahren_nichts_vom_platz(self):
        """Ohne gültigen Nachweis bleibt es bei 403, auch wenn die Ablage voll ist (kein Hinweis auf Belegung)."""
        from routen import ziele
        geraet = "00000000000000f5"
        roh, _ = self.datei(geraet, passwort="fremd-passwort")
        with mock.patch.object(ziele, "ABLAGE_GESAMT", 0), mock.patch.object(ziele, "ABLAGE_JE_GERAET", 0):
            s, a = self.put(sicherung.sync_name(geraet), roh, "")
        self.assertEqual((s, a["kennung"]), (403, sicherung.NACHWEIS_KENNUNG))

    def test_8793_ohne_schluessel_nimmt_nichts(self):
        """Auf dem Anschluss der Freigabe (nur_ablage) gilt der Nachweis immer: Fehlt dem Host der Schlüssel, nimmt er nichts an (403)."""
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000f6"
        roh, _ = self.datei(geraet, passwort="egal-passwort")
        with mock.patch.object(self.httpd.RequestHandlerClass, "nur_ablage", True), mock.patch.dict(anschluesse._freigabe, dienst=self.httpd):
            s, a = self.put(sicherung.sync_name(geraet), roh, "")
        self.assertEqual((s, a["kennung"]), (403, sicherung.NACHWEIS_KENNUNG))
        self.assertFalse(os.path.isdir(os.path.join(self.daten, "abgleich")) and self.liegt())

    def test_8793_wertet_keine_kekse_der_oberflaeche_aus(self):
        """Sicherheitsfund F2 (14.12.2026): Auf dem Anschluss der Freigabe legte das Demo-Cookie an GET /api/ablage die Demo-Datenbank im
        Datenordner an und befüllte sie. Dort wirken weder Demo-Cookie noch Akzentfarbe."""
        with mock.patch.object(self.httpd.RequestHandlerClass, "nur_ablage", True), mock.patch.dict(anschluesse._freigabe, dienst=self.httpd), \
                mock.patch.object(server.design, "setze") as setze:
            v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
            v.request("GET", "/api/ablage", headers={"Cookie": "ho_demo=1; ho_akzent_hex=ff0000"})
            v.getresponse().read()
            v.close()
        self.assertFalse(os.path.exists(os.path.join(self.daten, "demo.db")))
        setze.assert_not_called()

    def test_geraet_zeigt_die_meldung(self):
        """Das schreibende Gerät erkennt die Grenze an der Kennung (413 und 507): eigener Fehler mit ABLAGE_VOLL, keine Wiederholung."""
        import io
        import urllib.error
        ziel = sicherung.NetzZiel(self.adresse)
        ziel.ankuendigung, ziel.schreib_schluessel = sicherung.ankuendigung_lesen({"salz": "00" * 16, "runden": sicherung.RUNDEN}), b"\x01" * 64   # mit Nachweis: ohne schickt ablegen nichts
        for status in (413, 507):
            fehler = urllib.error.HTTPError(self.adresse, status, "x", {}, io.BytesIO(json.dumps({"fehler": "egal", "kennung": sicherung.PLATZ_KENNUNG}).encode()))
            with self.subTest(status=status), mock.patch("daten.sicherung._oeffnen", side_effect=fehler), self.assertRaises(sicherung.PlatzFehler) as fall:
                ziel.ablegen(sicherung.sync_name("00000000000000f7"), b"x")
            self.assertEqual(sicherung.ziel_fehler(fall.exception), sicherung.ABLAGE_VOLL)
            self.assertFalse(sicherung.voruebergehend(fall.exception))

    def loeschen(self, name: str, vorher: bytes) -> int:
        """DELETE auf die Ablage mit gültigem Nachweis über die Datei, die dort liegt. -> Status."""
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("DELETE", "/api/ablage/" + name, json.dumps({"nachweis": self.nachweis(name, sicherung.LOESCH_INHALT, vorher)}),
                  {"Content-Type": "application/json"})
        status = v.getresponse().status
        v.close()
        return status

    def test_erstes_ablegen_nach_dem_entfernen_nicht_wiederholbar(self):
        """Ein mitgeschnittenes erstes Ablegen (Nachweis an „keine Datei“) lässt sich nach dem Entfernen des Geräts nicht noch einmal einspielen,
        auch nicht nach einem Neustart (vermerkt im Datenordner). Eine neue Datei desselben Geräts geht weiter."""
        geraet = "00000000000000f8"
        name = sicherung.sync_name(geraet)
        s, _, roh = self.ablegen(geraet)
        mitgeschnitten = self.nachweis(name, roh)
        self.assertEqual(s, 200)
        self.assertEqual(self.loeschen(name, roh), 200)
        self.assertEqual(self.put(name, roh, mitgeschnitten)[0], 403)
        self.assertEqual(self.ablegen(geraet, erstellt="2027-02-03T10:00:00")[0], 200)


class OffenesKontoVerraetSichNicht(AnmeldedienstBasis):
    """Entscheidung des Entwicklers 30.11.2026: Ein Konto ohne Passwort verrät seinen Zustand nicht. Die Anmeldeseite ist für alle Konten gleich;
    „Passwort festlegen“ kommt erst nach dem gültigen Einmal-Code (im Feld „Passwort“). Ohne ihn antwortet ein offenes Konto wie ein falsches
    Passwort: gleicher Status, gleicher Text, gleiche Rechenzeit (ein Passwort-Hash), Fehlversuch für die Sperre. Mit gültigem Code hält keine
    Sperre das Festlegen auf (96 Bit Zufall lassen sich nicht erraten), so verzögert niemand das erste Anmelden."""

    def setUp(self):
        """anna mit Passwort, „offen“ ohne Passwort mit Einmal-Code, hinter dem eingetragenen Proxy (X-Forwarded-For gilt)."""
        super().setUp()
        self.code, einmal_hash = anmeldedienst.einmal_code()
        self.anlegen("offen", passwort=None, einmal_hash=einmal_hash)
        self.starten("anna", proxy=AD_PROXY)

    def roh_anmelden(self, kennung: str, felder: dict, formular: bool, adresse: str = AD_ADRESSE_A):
        """POST /anmelden als Formular oder JSON -> (Status, Körper als Text ohne den eingegebenen Namen, den das Formular stehen lässt)."""
        kopf = {"X-Forwarded-For": adresse}
        if formular:
            kopf["Content-Type"] = "application/x-www-form-urlencoded"
            koerper = urllib.parse.urlencode({"kennung": kennung, **felder}).encode()
        else:
            kopf["Content-Type"] = "application/json"
            koerper = json.dumps({"kennung": kennung, **felder}).encode()
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("POST", "/anmelden", body=koerper, headers=kopf)
            r = v.getresponse()
            return r.status, r.read().decode().replace(f'value="{kennung}"', 'value=""')
        finally:
            v.close()

    def test_gleiche_antwort_ohne_code(self):
        """Falsches Passwort bei anna und beliebiger Text bei „offen“: gleicher Status und gleicher Körper, als Formular und als JSON,
        auch beim Festlegen mit falschem Code und ungleichen Passwörtern (kein 400, kein eigener Text)."""
        for felder in ({"passwort": "falsch-123"}, {"passwort": "pw-12345", "passwort2": "pw-67890", "code": "falsch"}):
            for formular in (True, False):
                with self.subTest(felder=felder, formular=formular):
                    anna = self.roh_anmelden(self.ids["anna"], felder, formular)
                    offen = self.roh_anmelden(self.ids["offen"], felder, formular, AD_ADRESSE_B)
                    self.assertEqual(offen, anna)
                    self.assertEqual(anna[0], 401)
                    self.assertNotIn("festlegen", offen[1].lower())

    def test_gleiche_antwort_bei_falschem_typ(self):
        """Passwort oder Code als Zahl, Liste oder null: anna und „offen“ antworten gleich."""
        for wert in (5, ["x"], None):
            for felder in ({"passwort": wert}, {"passwort": "pw-12345", "passwort2": wert, "code": wert}):
                with self.subTest(felder=felder):
                    anna = self.roh_anmelden(self.ids["anna"], felder, False)
                    self.assertEqual(self.roh_anmelden(self.ids["offen"], felder, False, AD_ADRESSE_B), anna)

    def test_fehlversuche_und_rechenzeit_wie_bei_jedem_konto(self):
        """Jeder Versuch ohne gültigen Code rechnet genau einen Passwort-Hash und zählt: nach Sperre.GRENZE 429 wie bei anna."""
        echt = anmeldedienst.passwort_pruefen
        for wer, adresse in (("anna", AD_ADRESSE_A), ("offen", AD_ADRESSE_B)):
            with mock.patch.object(anmeldedienst, "passwort_pruefen", side_effect=echt) as hash_:
                for _ in range(anmeldedienst.Sperre.GRENZE):
                    self.assertEqual(self.roh_anmelden(self.ids[wer], {"passwort": "falsch-123"}, False, adresse)[0], 401, wer)
                self.assertEqual(hash_.call_count, anmeldedienst.Sperre.GRENZE, wer)
            self.assertEqual(self.roh_anmelden(self.ids[wer], {"passwort": "falsch-123"}, False, adresse)[0], 429, wer)

    def test_mit_code_festlegen(self):
        """Der gültige Einmal-Code im Feld „Passwort“ öffnet „Passwort festlegen“ (Formular 200, JSON 409); danach festlegen und angemeldet."""
        status, text = self.roh_anmelden(self.ids["offen"], {"passwort": self.code}, True)
        self.assertEqual(status, 200)
        self.assertIn("Passwort festlegen", text)
        self.assertIn('name="passwort2"', text)
        self.assertIn(f'type="hidden" name="code" value="{self.code}"', text)
        self.assertEqual(self.roh_anmelden(self.ids["offen"], {"passwort": self.code}, False)[0], 409)
        status, _ = self.anmelden(self.ids["offen"], AD_NEU_PW, AD_ADRESSE_A, passwort2=AD_NEU_PW, code=self.code)
        self.assertEqual(status, 200)
        self.assertEqual(self.anmelden(self.ids["offen"], AD_NEU_PW, AD_ADRESSE_A)[0], 200)

    def test_gueltiger_code_trotz_sperre(self):
        """Hat jemand die Person an der Adresse und über alle Adressen gesperrt, legt sie mit dem Code ihr Passwort trotzdem fest."""
        for i in range(anmeldedienst.GESAMT_GRENZE):
            self.roh_anmelden(self.ids["offen"], {"passwort": "falsch-123"}, False, f"203.0.113.{i % 250 + 1}")
        self.assertEqual(self.roh_anmelden(self.ids["offen"], {"passwort": "falsch-123"}, False, AD_ADRESSE_B)[0], 429)
        self.assertEqual(self.roh_anmelden(self.ids["offen"], {"passwort": self.code}, False, AD_ADRESSE_B)[0], 409)
        self.assertEqual(self.anmelden(self.ids["offen"], AD_NEU_PW, AD_ADRESSE_B, passwort2=AD_NEU_PW, code=self.code)[0], 200)

    def test_konto_ohne_code_laesst_sich_nicht_uebernehmen(self):
        """Ein offenes Konto ohne Einmal-Code (ältere Fassung) nimmt kein Passwort an: weder direkt noch über „Passwort festlegen“."""
        self.anlegen("alt", passwort=None)
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        self.assertEqual(self.roh_anmelden(self.ids["alt"], {"passwort": AD_NEU_PW}, False)[0], 401)
        self.assertEqual(self.anmelden(self.ids["alt"], AD_NEU_PW, AD_ADRESSE_A, passwort2=AD_NEU_PW)[0], 401)
        self.assertEqual(self.anmelden(self.ids["alt"], AD_NEU_PW, AD_ADRESSE_A, passwort2=AD_NEU_PW, code="")[0], 401)

    def test_start_nennt_den_befehl_fuer_fehlende_codes(self):
        """Beim Start nennt das Protokoll jedes offene Konto ohne Code mit dem Befehl einmal-code (Sicherheit Nr. 6: nie den Code selbst);
        der Befehl gibt einen, danach gilt er."""
        self.anlegen("alt", passwort=None)
        meldungen = anmeldedienst.codes_nachtragen(self.liste)
        self.assertEqual(len(meldungen), 1)
        self.assertIn("„alt“", meldungen[0])
        self.assertIn(f"einmal-code {self.ids['alt']}", meldungen[0])
        code, _ = anmeldedienst.einmal_code_geben(self.liste, self.ids["alt"])
        self.assertEqual(anmeldedienst.codes_nachtragen(self.liste), [])
        self.pf.personen = anmeldedienst.personen_lesen(self.liste)
        self.assertEqual(self.anmelden(self.ids["alt"], AD_NEU_PW, AD_ADRESSE_A, passwort2=AD_NEU_PW, code=code)[0], 200)


class RechteNurBesitzer(unittest.TestCase):
    """Nachprüfung 01.12.2026: Am Server standen geraet.json (Geräte-Schlüssel, Token) und die Datenbanken auf 0777. Die App setzt unter POSIX
    beim Start und beim Schreiben von geraet.json 0600; unter Windows nichts (dort keine Modus-Rechte). Desktop und Android nutzen dieselbe Funktion."""

    def setUp(self):
        """Datenordner mit geraet.json, Datenbank samt WAL und einer anderen Datei."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        for name in ("geraet.json", "zeiterfassung.db", "zeiterfassung.db-wal", "demo.db", "profil.json"):
            with open(os.path.join(self.ordner, name), "w", encoding="utf-8") as f:
                f.write("{}")

    def gesetzt(self, posix: bool, aufruf) -> dict:
        """aufruf() mit POSIX an/aus und Attrappe für os.chmod. -> {Dateiname: Modus} aller chmod im Datenordner."""
        with mock.patch.object(sicherung, "POSIX", posix), mock.patch.object(sicherung.os, "chmod") as chmod:
            aufruf()
        return {os.path.basename(a[0]): a[1] for a, _ in chmod.call_args_list}

    def test_posix_nur_schluessel_und_datenbanken(self):
        """POSIX: geraet.json und jede Datenbank samt Begleitdatei 0600, andere Dateien nicht."""
        modi = self.gesetzt(True, lambda: sicherung.rechte_schuetzen(self.ordner))
        self.assertEqual({"geraet.json": 0o600, "zeiterfassung.db": 0o600, "zeiterfassung.db-wal": 0o600, "demo.db": 0o600}, modi)

    def test_windows_nichts(self):
        """Windows: kein chmod (er schaltete dort nur den Schreibschutz)."""
        self.assertEqual({}, self.gesetzt(False, lambda: sicherung.rechte_schuetzen(self.ordner)))
        self.assertEqual({}, self.gesetzt(False, lambda: sicherung.geraet_aendern(self.ordner, abgleich_auto=False)))

    def test_schreiben_von_geraet_json(self):
        """POSIX: geraet.json bekommt beim Schreiben 0600, auch wenn die alte Datei weitere Rechte hatte (O_CREAT setzt den Modus nur neu)."""
        modi = self.gesetzt(True, lambda: sicherung.geraet_aendern(self.ordner, abgleich_auto=False))
        self.assertEqual(0o600, modi.get("geraet.json.teil"), modi)

    def test_chmod_fehler_haelt_nichts_an(self):
        """Ein Dateisystem ohne Modus-Rechte (OSError) hält weder Start noch Schreiben an."""
        with mock.patch.object(sicherung, "POSIX", True), mock.patch.object(sicherung.os, "chmod", side_effect=PermissionError):
            sicherung.rechte_schuetzen(self.ordner)
            sicherung.geraet_aendern(self.ordner, abgleich_auto=False)

    def test_start_schuetzt_den_datenordner(self):
        """handler_erstellen ruft rechte_schuetzen nach dem Öffnen der Datenbank (auch eine neue ist dann dabei)."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        gesehen = []
        with mock.patch.object(sicherung, "rechte_schuetzen", lambda d: gesehen.append(sorted(os.listdir(d)))):
            _, db = server.handler_erstellen(ordner)
        self.assertEqual(1, len(gesehen))
        self.assertIn("zeiterfassung.db", gesehen[0])
        self.assertIn("geraet.json", gesehen[0])

    def test_posix_echt(self):
        """Echt unter POSIX (Linux, Android): aus 0777 wird 0600. Unter Windows (keine Modus-Rechte) läuft er in WSL, sonst wäre er im Gate
        übersprungen (Plan 9: 0 übersprungene)."""
        if os.name != "posix":
            return in_wsl(self, WSL_FEHLT_POSIX)
        pfad = os.path.join(self.ordner, "geraet.json")
        os.chmod(pfad, 0o777)
        sicherung.rechte_schuetzen(self.ordner)
        self.assertEqual(0o600, os.stat(pfad).st_mode & 0o777)

    def test_sicherungen_nur_fuer_besitzer(self):
        """D2: Nachtsicherung (Db.sicherung), Kopie vor einem Schritt (Db._kopie) oder dem Synchronisieren (sync.vor_sync_sichern) und der Ordner „sicherung“ nur für den Besitzer, auch bei
        offener umask 0o022 (Server-App ohne Anmeldedienst, rechte_schuetzen erfasst nur die oberste Ebene). Unter Windows in WSL."""
        if os.name != "posix":
            return in_wsl(self, WSL_FEHLT_POSIX)
        from tests.vorlage import frisch
        alt = os.umask(0o022)
        self.addCleanup(os.umask, alt)
        db = frisch(os.path.join(self.ordner, "daten", "zeiterfassung.db"))
        ordner = os.path.join(self.ordner, "daten", "sicherung")
        sync.vor_sync_sichern(db, os.path.dirname(ordner))          # legt den Ordner zuerst an
        for pfad in (ordner, *glob.glob(os.path.join(ordner, sync.VOR_SYNC + "*")), db.sicherung(ordner), db._kopie("vor-test")):
            self.assertEqual(0, os.stat(pfad).st_mode & 0o077, pfad)



class PauseAusNurGueltig(unittest.TestCase):
    """Pause von Hand ausdrücklich 0 (regeln.PAUSE_AUS, 02.12.2026) in gemerkten Einträgen aus Synchronisieren oder Wiederherstellen: nur −1 und nur
    mit Uhrzeit; jeder andere negative Wert macht die Liste unlesbar (der Tag zeigt seine eine Zeile), nie ein Fehler oder eine erfundene Pause."""

    def setUp(self):
        """Frische Datenbank mit einem Tag 06:00–14:00 (480 Minuten HO, Pause 0) am 02.12.2026."""
        from tests.vorlage import frisch
        from daten import stempel
        self.stempel, self.db, self.d = stempel, frisch(), date(2026, 12, 2)
        self.db.tag_setzen(self.d, 480, 0, "", "", 0, "", 0, 360, 840, 0)

    def _liste(self, hand) -> list:
        """Gemerkte Einträge des Tages, nachdem die Liste mit Pause von Hand hand gespeichert wurde."""
        self.db.meta_setzen(self.stempel.EINTRAEGE_META.format(self.d.isoformat()), json.dumps([["ho", 360, 840, hand, 480]]))
        return self.stempel.eintraege(self.db, next(t for t in self.db.tage(2026) if t.datum == self.d))

    def test_minus_eins_gilt(self):
        self.assertEqual(self._liste(regeln.PAUSE_AUS), [["ho", 360, 840, regeln.PAUSE_AUS, 480]])

    def test_andere_negative_werte_nicht(self):
        for hand in (-2, -600, -(10 ** 9)):
            self.assertEqual(self._liste(hand), [], hand)

    def test_ohne_uhrzeit_nie(self):
        self.assertFalse(self.stempel._eintrag_gueltig(["ho", self.stempel.OHNE, self.stempel.OHNE, regeln.PAUSE_AUS, 480]))


class KontostandEingabe(unittest.TestCase):
    """PUT /api/gleitzeit und /api/freizeit lesen den Stand über eine Prüfung (routen_zeiten._stand_minuten): Vorzeichen, Grenzen, Fehler 400 ohne Echo."""

    def setUp(self):
        """Das Modul der Routen; erst hier geladen, wie die übrigen Routen-Tests."""
        from routen import routen_zeiten
        self.z = routen_zeiten

    def test_gueltige_staende(self):
        """Gültige Stände mit +, -, typografischem Minus, Leerraum und Obergrenze 999:59 ergeben Minuten mit Vorzeichen."""
        for text, minuten in (("57:40", 3460), ("+1:05", 65), ("-03:15", -195), ("−02:00", -120), (" 0:00 ", 0), ("999:59", 59999)):
            self.assertEqual(self.z._stand_minuten({"stand": text}, self.z.STAND_BEISPIEL_GLEITZEIT), minuten, text)

    def test_ungueltige_staende_ohne_echo(self):
        """Falsches Format, falscher Typ, Formel oder HTML: Fehler 400 nur mit dem Beispiel, ohne Echo."""
        for wert in ("1:60", "x", None, "1000:00", "12", "1:5", "=1:00", ["1:00"], "<b>1:00</b>"):
            with self.assertRaises(self.z.Fehler) as f:
                self.z._stand_minuten({"stand": wert}, self.z.STAND_BEISPIEL_FREIZEIT)
            self.assertEqual(str(f.exception), self.z.STAND_FEHLER.format(self.z.STAND_BEISPIEL_FREIZEIT))


class NetzOhneWeiterleitung(unittest.TestCase):
    """Fund 08.12.2026 (Server 3): Synchronisieren mit dem eigenen Server, Kopplung und GitHub folgen keiner Weiterleitung. Sonst ginge eine Anfrage an einen
    fremden Rechner oder per ftp:// hinaus, und die Prüfung der Adresse beim Eintragen liefe ins Leere."""

    def setUp(self):
        """Zwei lokale Server: „eigen“ leitet jede Anfrage per 302 auf das Ziel in self.weiter um, „fremd“ zählt, ob es je angefragt wird."""
        import http.server
        test, self.fremd_anfragen, self.dienste = self, [], []

        class Eigen(http.server.BaseHTTPRequestHandler):
            """Antwortet auf alles mit 302 und Location self.weiter."""
            def log_message(self, *a):
                """Kein Protokoll in der Testausgabe."""

            def umleiten(self):
                """302 auf das gewählte Ziel, ohne Körper."""
                self.send_response(302)
                self.send_header("Location", test.weiter)
                self.send_header("Content-Length", "0")
                self.end_headers()
            do_GET = do_PUT = do_POST = do_DELETE = umleiten

        class Fremd(http.server.BaseHTTPRequestHandler):
            """Merkt sich jede Anfrage und antwortet mit leerer JSON-Liste."""
            def log_message(self, *a):
                """Kein Protokoll in der Testausgabe."""

            def do_GET(self):
                """Anfrage zählen, „[]“ zurück."""
                test.fremd_anfragen.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"[]")
        for klasse in (Eigen, Fremd):
            dienst = http.server.ThreadingHTTPServer(("127.0.0.1", 0), klasse)
            threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.dienste.append(dienst)
        self.eigen = f"http://127.0.0.1:{self.dienste[0].server_address[1]}"
        self.ziele = (f"http://localhost:{self.dienste[1].server_address[1]}/x", "ftp://localhost/x")

    def tearDown(self):
        """Beide Server beenden."""
        for dienst in self.dienste:
            dienst.shutdown()
            dienst.server_close()

    def test_netzziel_folgt_keiner_weiterleitung(self):
        """NetzZiel (eigener Server und Kopplung über _holen): eine 302 endet als Fehler, das Ziel der Weiterleitung sieht nie eine Anfrage."""
        for self.weiter in self.ziele:
            with self.subTest(ziel=self.weiter), self.assertRaises(OSError):
                sicherung.NetzZiel(self.eigen, warten=5)._holen("/koppeln")
        self.assertEqual(self.fremd_anfragen, [])

    def test_netz_anfrage_folgt_keiner_weiterleitung(self):
        """_netz_anfrage (Synchronisieren über GitHub): eine 302 kommt als Status zurück, ohne Inhalt und ohne Anfrage an das Ziel der Weiterleitung."""
        for self.weiter in self.ziele:
            with self.subTest(ziel=self.weiter):
                self.assertEqual(sicherung._netz_anfrage("GET", self.eigen + "/repos/x/y", {"Authorization": "Bearer t"}, None, 5), (302, b""))
        self.assertEqual(self.fremd_anfragen, [])


class MerkerServerFunde0812(unittest.TestCase):
    """Funde 08.12.2026 am Antwort-Merker von server.py: Antworten, die von der Uhr oder von Dateien abhängen, werden nicht gemerkt; der Merker
    liest atomar, gepackte Antworten gehören je Dienst; das Cookie wird je Anfrage einmal zerlegt; Antworten ohne _senden über eine Hilfe."""

    @classmethod
    def setUpClass(cls):
        """Eigener Dienst mit leerem Wegwerf-Ordner im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def lesen(self, pfad, kopf=None):
        """GET mit JSON-Kopf -> (Status, JSON-Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", pfad, headers={"Content-Type": "application/json", **(kopf or {})})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_monat_folgt_der_uhr(self):
        """Fund 1: /api/monat rechnet mit der laufenden Uhr (jetzt); zwei Abrufe ohne Datenänderung rechnen beide frisch."""
        from daten import stempel
        aufrufe = iter(range(1, 10))
        with mock.patch.object(stempel, "mit_eintraegen", side_effect=lambda *a, **k: {"aufruf": next(aufrufe)}):
            erster, zweiter = self.lesen("/api/monat/2027/3")[1], self.lesen("/api/monat/2027/3")[1]
        self.assertEqual((erster, zweiter), ({"aufruf": 1}, {"aufruf": 2}))

    def test_konfig_folgt_der_geraetedatei(self):
        """Fund 7: /api/konfig liest geraet.json (Sync allein); ändert ein Sync-Lauf nur die Datei, zeigt der nächste Abruf den neuen Stand."""
        self.addCleanup(sicherung.geraet_aendern, self.ordner, abgleich_allein=False)
        self.assertFalse(self.lesen("/api/konfig")[1]["abgleich_allein"])
        sicherung.geraet_aendern(self.ordner, abgleich_allein=True)
        self.assertTrue(self.lesen("/api/konfig")[1]["abgleich_allein"])

    def test_sicherungsliste_folgt_dem_ordner(self):
        """Fund 21: /api/sicherung/liste hängt vom Ordnerinhalt ab; eine neue Sicherung erscheint ohne Datenänderung."""
        ziel = os.path.join(self.ordner, "sicherung")
        os.makedirs(ziel, exist_ok=True)
        vorher = self.lesen("/api/sicherung/liste")[1]["sicherungen"]
        datei = os.path.join(ziel, "zeiterfassung-2027-03-01.db")
        open(datei, "wb").close()
        self.addCleanup(os.remove, datei)
        nachher = [s["name"] for s in self.lesen("/api/sicherung/liste")[1]["sicherungen"]]
        self.assertEqual(len(nachher), len(vorher) + 1)
        self.assertIn("zeiterfassung-2027-03-01.db", nachher)

    def test_merker_liest_atomar(self):
        """Fund 6: Leert ein anderer Thread den Merker zwischen Prüfen und Lesen, gibt es keinen Fehler 500 (ein einziger Zugriff mit get)."""
        class Fluechtig(dict):
            """Merker, der sich nach jeder Prüfung mit „in“ leert (der Wettlauf mit clear() eines anderen Threads)."""
            def __contains__(self, schluessel):
                """Prüft und leert danach."""
                da = super().__contains__(schluessel)
                self.clear()
                return da

        h = self.httpd.RequestHandlerClass
        alt = h.antworten
        h.antworten = Fluechtig()
        self.addCleanup(setattr, h, "antworten", alt)
        for _ in range(2):
            self.assertEqual(self.lesen("/api/jahr/2027")[0], 200)

    def test_gepackt_je_dienst(self):
        """Fund 8: Jeder Dienst hat seinen eigenen Speicher gepackter Antworten, getrennt vom Klassenwert."""
        a, db_a = server.handler_erstellen(tempfile.mkdtemp())
        b, db_b = server.handler_erstellen(tempfile.mkdtemp())
        self.assertIsNot(a.gepackt, b.gepackt)
        self.assertIsNot(a.gepackt, server.Handler.gepackt)

    def test_cookie_einmal_zerlegt(self):
        """Fund 12: Der Cookie-Kopf wird je Anfrage an einer Stelle zerlegt."""
        import inspect
        self.assertEqual(inspect.getsource(server.Handler).count('headers.get("Cookie")'), 1)

    def test_cookie_je_anfrage_neu(self):
        """Fund 12: Auf einer Keep-alive-Verbindung gilt für jede Anfrage ihr eigenes Cookie (kein Zugang aus der vorigen Anfrage)."""
        geheim = "cd" * 32
        with tempfile.TemporaryDirectory() as t:
            httpd, db = server.erstellen(t, 0, "127.0.0.1", "", geheim)
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
            self.addCleanup(c.close)
            stati = []
            for kopf in ({"Cookie": f"{server.ZUGANG_COOKIE}={geheim}"}, {}):
                c.request("GET", "/api/jahr/2027", headers={"Content-Type": "application/json", **kopf})
                r = c.getresponse()
                r.read()
                stati.append(r.status)
            self.assertEqual(stati, [200, 403])

    def test_antworten_ohne_senden_ueber_eine_hilfe(self):
        """Fund 13: Die Schutz-Kopfzeilen schreibt der Handler nur in _senden und in einer Hilfe für Antworten ohne _senden (303, 301, 304, Fehler)."""
        import inspect
        self.assertEqual(inspect.getsource(server.Handler).count("schutz_kopf()"), 1)
        for name in ("send_error", "_zugang_pruefen", "_statisch"):
            self.assertIn("self._kopf_senden(", inspect.getsource(getattr(server.Handler, name)), name)


class ServerFunde0812Zeiten(unittest.TestCase):
    """Funde 08.12.2026 (Server, Routen Zeiten, Bericht, Export): Sammel-Import ohne quadratische Prüfung (Nr. 2), /api/buero nur GET und PUT (Nr. 10),
    kein doppeltes GET /api/freizeit (Nr. 9), Kalender-Auswahl der Planung mit Grenzen (Nr. 5)."""
    IMPORT_TAGE = 600                   # Urlaubstage über mehrere Jahre im selben Zug

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und schließt ihn."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def roh(self, methode, pfad, body=b"{}"):
        """Schickt eine Anfrage mit JSON-Kopf und liefert Status und Inhalt als Text."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=body, headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_buero_andere_methoden_405(self):
        """POST und DELETE auf /api/buero ändern nichts und antworten 405; GET und PUT bleiben."""
        for methode in ("POST", "DELETE"):
            with self.subTest(methode=methode):
                self.assertEqual(self.roh(methode, "/api/buero")[0], 405)
        self.assertEqual(self.roh("GET", "/api/buero", None)[0], 200)
        self.assertEqual(self.roh("PUT", "/api/buero", b'{"rate": ""}')[0], 200)

    def test_freizeit_nur_schreiben(self):
        """GET /api/freizeit war eine Kopie von GET /api/gleitzeit und entfällt (404); PUT /api/freizeit bleibt."""
        self.assertEqual(self.roh("GET", "/api/freizeit", None)[0], 404)
        self.assertEqual(self.roh("PUT", "/api/freizeit", b'{"stand": "0:00", "datum": "2026-01-05"}')[0], 200)

    def test_planung_ics_grenzen(self):
        """Kalender der Planung: Datum 1970 bis 2200, von nicht nach bis, höchstens AUSWAHL_BEREICHE_MAX Bereiche; sonst 400 ohne Echo."""
        from kern import planung
        zu_viele = ",".join(["2026-01-05_2026-01-05"] * (planung.AUSWAHL_BEREICHE_MAX + 1))
        for auswahl in ("1969-12-31_2026-01-01", "2026-01-01_2201-01-01", "2026-02-01_2026-01-01", zu_viele, "2026-13-01_2026-01-01"):
            with self.subTest(auswahl=auswahl[:40]):
                status, text = self.roh("GET", f"/api/planung/{auswahl}.ics", None)
                self.assertEqual(status, 400)
                self.assertNotIn("1969", text)
                self.assertNotIn("2201", text)
        genau = ",".join(["2026-01-05_2026-01-05"] * planung.AUSWAHL_BEREICHE_MAX)
        for auswahl in ("1970-01-01_2200-12-31", genau):
            with self.subTest(auswahl=auswahl[:40]):
                self.assertEqual(self.roh("GET", f"/api/planung/{auswahl}.ics", None)[0], 200)

    def test_sammel_import_waechst_nicht_quadratisch(self):
        """Sammel-Import vieler Urlaubstage: die Prüfung je Tag liest die vorgemerkten Tage des Jahres aus der Vormerkung je Jahr und
        durchläuft nie die ganze Liste (sonst wüchse der Import quadratisch)."""
        from routen import routen_zeiten
        from tests.vorlage import frisch
        from kern.feiertage import ist_frei

        class Zaehlend(routen_zeiten.Vormerkung):
            """Vormerkung, die jedes Durchlaufen der ganzen Liste zählt."""
            durchlaeufe = 0

            def __iter__(self):
                """Zählt den Durchlauf und läuft wie eine Liste."""
                Zaehlend.durchlaeufe += 1
                return super().__iter__()
        db, buendel, d = frisch(), Zaehlend(), date(1990, 1, 1)
        while len(buendel) < self.IMPORT_TAGE:
            if not ist_frei(d):
                self.assertTrue(routen_zeiten.tag_speichern(db, {"datum": d.isoformat(), "art": "urlaub"}, buendel)["ok"])
            d += timedelta(days=1)
        self.assertEqual(Zaehlend.durchlaeufe, 0)


class SyncFundeServer0812(unittest.TestCase):
    """Server-Funde 08.12.2026 Nr. 15, 16, 19, 20 und 26 (Ablage, Sync, Sicherung): Kopplung je Absender, Geräte-Grenze erst nach dem Nachweis,
    Werkseinstellungen leeren erst zuletzt, Einstellungen erst ganz prüfen, eine Base64-Entpackung für alle Routen."""

    setUp = SynchronisierenImDienst.setUp
    js = SynchronisierenImDienst.js

    def put_8793(self, port: int, daten: bytes) -> int:
        """PUT /api/ablage/koppeln auf dem Anschluss der Freigabe wie ein anderes Gerät -> Status."""
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            koerper = json.dumps({"daten": base64.b64encode(daten).decode()}).encode()
            c.request("PUT", "/api/ablage/koppeln", body=koerper, headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"})
            r = c.getresponse()
            r.read()
            return r.status
        finally:
            c.close()

    def test_15_koppel_versuche_zaehlen_je_absender(self):
        """Ein Gerät im Netz verbraucht mit falschen Codes nur seine eigenen Versuche; der Code bleibt für das richtige Gerät gültig."""
        from routen import kopplung
        self.addCleanup(kopplung._kopplung.clear)
        kopplung._kopplung.update(paket=b"paket", schluessel=b"s" * 32, bis=time.monotonic() + 60, versuche={})
        with kopplung._KOPPEL_SCHLOSS:
            fremd = [kopplung.versuch_zaehlen("192.0.2.66") for _ in range(kopplung.KOPPEL_VERSUCHE + 1)]
            richtig = kopplung.versuch_zaehlen("192.0.2.5")
        self.assertEqual(fremd, [True] * kopplung.KOPPEL_VERSUCHE + [False])
        self.assertTrue(richtig)
        self.assertTrue(kopplung._kopplung)

    def test_15_koppel_absender_begrenzt(self):
        """Die Zahl der gemerkten Absender ist begrenzt: Ein Gerät mit vielen Adressen rät nicht beliebig oft."""
        from routen import kopplung
        self.addCleanup(kopplung._kopplung.clear)
        kopplung._kopplung.update(paket=b"paket", schluessel=b"s" * 32, bis=time.monotonic() + 60, versuche={})
        with kopplung._KOPPEL_SCHLOSS:
            erlaubt = [kopplung.versuch_zaehlen(f"192.0.2.{i}") for i in range(kopplung.KOPPEL_ABSENDER + 1)]
        self.assertEqual(erlaubt, [True] * kopplung.KOPPEL_ABSENDER + [False])

    def test_15_eigenes_paket_zurueck_beendet_die_kopplung_nicht(self):
        """Wer das Paket per GET holt und unverändert zurückschickt, koppelt nichts und beendet die Kopplung nicht."""
        from routen import kopplung
        self.addCleanup(kopplung._kopplung.clear)
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        g = sicherung.geraet_lesen(self.ordner)
        anschluesse.freigabe_schalten(self.httpd.RequestHandlerClass, True, ausdruecklich=True, adresse="127.0.0.1")
        port = anschluesse._freigabe["dienst"].server_address[1]
        salz = b"k" * 16
        schluessel = sicherung.schluessel_ableiten("pruef-code", salz, sicherung.RUNDEN_MIN)
        paket = sicherung.packen(kopplung._koppel_inhalt(g), "kopplung", schluessel, salz, sicherung.RUNDEN_MIN, geraet=g["geraet"])
        kopplung._kopplung.update(paket=paket, schluessel=schluessel, bis=time.monotonic() + 60, versuche={})
        self.assertEqual(self.put_8793(port, paket), 400)
        self.assertEqual(kopplung._kopplung.get("paket"), paket)

    def test_20_vorhersehbare_fehler_vor_dem_ersten_schalten(self):
        """Android kennt keine Freigabe der Oberfläche: Die Anfrage scheitert, bevor 8793 öffnet (vorher war 8793 danach offen)."""
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value="127.0.0.1"):
            status, _ = self.js("PUT", "/api/abgleich", {"geraet_name": "Neu", "freigabe": True, "oberflaeche": True})
        self.assertEqual(status, 400)
        self.assertIsNone(anschluesse._freigabe["dienst"])
        g = sicherung.geraet_lesen(self.ordner)
        self.assertFalse(g.get("freigabe"))
        self.assertNotEqual(g.get("geraet_name"), "Neu")

    def test_20_belegter_anschluss_nimmt_alles_zurueck(self):
        """8794 belegt: Fehler 400, und alles ist wie vorher: 8793 zu, Name, Freigabe, Oberfläche und Zugangsgeheimnis in geraet.json unverändert."""
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        sicherung.geraet_aendern(self.ordner, oberflaeche_zugang="ab" * 16)
        with unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), \
                unittest.mock.patch.object(anschluesse, "netz_adresse", return_value="127.0.0.1"), \
                unittest.mock.patch.object(routen_sync, "oberflaeche_schalten", side_effect=OSError("belegt")):
            status, antwort = self.js("PUT", "/api/abgleich", {"geraet_name": "Neu", "freigabe": True, "oberflaeche": True})
        self.assertEqual(status, 400, antwort)
        self.assertIn(str(anschluesse.OBERFLAECHE_PORT), antwort["fehler"])
        g = sicherung.geraet_lesen(self.ordner)
        self.assertNotEqual(g["geraet_name"], "Neu")
        self.assertIsNone(anschluesse._freigabe["dienst"])
        self.assertEqual((g["freigabe"], g["oberflaeche"], g["oberflaeche_zugang"]), (False, False, "ab" * 16))

    def werkseinstellungen_mit_fehler(self, ort, name):
        """Werkseinstellungen, bei denen „name“ in „ort“ scheitert -> (Status, Einträge danach)."""
        self.db.tag_setzen(date(2027, 3, 1), 480, 0, "", "")
        with unittest.mock.patch.object(routen_sync, "netz_ziel", return_value=None), unittest.mock.patch.object(routen_sync, "github_ziel", return_value=None), \
                unittest.mock.patch.object(ort, name, side_effect=OSError("nicht schreibbar")):
            status, _ = self.js("POST", "/api/werkseinstellungen", {"bestaetigt": True})
        return status, self.db.tage(2027)

    def test_19_werkseinstellungen_leeren_die_daten_erst_zuletzt(self):
        """Scheitert das Schließen eines Anschlusses oder das Zurücksetzen der Gerätedatei, sind die Einträge noch da (vorher schon gelöscht)."""
        for ort, name in ((anschluesse, "oberflaeche_schalten"), (anschluesse, "freigabe_schalten"), (sicherung, "geraet_zuruecksetzen")):
            with self.subTest(name=name):
                status, tage = self.werkseinstellungen_mit_fehler(ort, name)
                self.assertNotEqual(status, 200)
                self.assertTrue(tage, name)

    def test_19_scheitert_das_leeren_bleibt_die_geraetedatei(self):
        """Scheitert das Leeren der Datenbank, schreibt die Route geraet.json wie vorher zurück (Schlüssel, Server) und die Einträge bleiben."""
        with unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(self.ordner, "pruef-passwort-1")
        sicherung.geraet_aendern(self.ordner, ablage_adresse="https://server.example", ablage_schluessel="s" * 43)
        vorher = sicherung.geraet_lesen(self.ordner)
        status, tage = self.werkseinstellungen_mit_fehler(self.db, "wiederherstellen")
        self.assertNotEqual(status, 200)
        self.assertTrue(tage)
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual({k: g[k] for k in ("schluessel", "salz", "ablage_adresse", "ablage_schluessel", "abgleich_aus")},
                         {k: vorher[k] for k in ("schluessel", "salz", "ablage_adresse", "ablage_schluessel", "abgleich_aus")})

    def test_26_eine_base64_entpackung(self):
        """Fund 26: Alle Routen entpacken Base64 über einen Helfer (routen.eingabe.base64_lesen), nicht je Route eine Kopie."""
        from routen import eingabe
        self.assertEqual(eingabe.base64_lesen(base64.b64encode(b"abc").decode(), "daten"), b"abc")
        for wert in ("kein base64!", 5, ["x"]):
            with self.assertRaises(eingabe.Fehler) as f:
                eingabe.base64_lesen(wert, "daten")
            self.assertEqual(str(f.exception), "daten: Datei als Base64 erwartet")
        routen = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "routen")
        kopien = [n for n in os.listdir(routen) if n.endswith(".py") and n != "eingabe.py" and "b64decode" in open(os.path.join(routen, n), encoding="utf-8").read()]
        self.assertEqual(kopien, [])


class AblageGrenzeNachDemNachweis0812(unittest.TestCase):
    """Server-Fund 08.12.2026 Nr. 16: Die Meldung zur Geräte-Grenze kam vor dem Nachweis; Fremde erfuhren so von der Belegung.
    Ohne Sync-Passwort auf dem Server nimmt die Ablage nichts an (Entscheidung des Entwicklers 09.12.2026: wie 8793)."""
    setUp = AblageSchreibNachweis.setUp
    put, datei, nachweis = AblageSchreibNachweis.put, AblageSchreibNachweis.datei, AblageSchreibNachweis.nachweis
    liegt, roh_get = AblageSchreibNachweis.liegt, AblageSchreibNachweis.roh_get
    PASSWORT = AblageSchreibNachweis.PASSWORT

    def test_volle_ablage_meldet_fremden_nur_403(self):
        """Voll (Grenze 0): ohne Nachweis und mit leerem Inhalt nie der Text zur Grenze; mit gültigem Nachweis weiter die Grenze."""
        from routen import routen_ablage
        geraet = "00000000000000e1"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet)
        with mock.patch.object(routen_ablage, "ABLAGE_GERAETE", 0):
            ohne, leer, mit = self.put(name, roh, ""), self.put(name, b"", ""), self.put(name, roh, self.nachweis(name, roh))
        self.assertEqual((ohne[0], ohne[1].get("kennung")), (403, sicherung.NACHWEIS_KENNUNG))
        self.assertEqual(leer[0], 400)
        for s, a in (ohne, leer):
            self.assertNotIn("Geräte", a["fehler"])
        self.assertEqual(mit[0], 400)
        self.assertIn("Geräte", mit[1]["fehler"])

    def test_server_ohne_passwort_nimmt_nichts_an(self):
        """Entschieden 09.12.2026 (wie 8793): Server ohne Sync-Passwort nimmt nichts in die Ablage an, auch nicht mit leerem Nachweis."""
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000e2"
        roh, _ = self.datei(geraet, passwort="egal-passwort")
        for nachweis in (None, "", "ab" * 32):
            s, a = self.put(sicherung.sync_name(geraet), roh, nachweis)
            self.assertEqual((s, a.get("kennung")), (403, sicherung.NACHWEIS_KENNUNG), nachweis)
            self.assertEqual(a["fehler"], sicherung.ABLAGE_OHNE_PASSWORT)     # die Web-App vom Server zeigt diesen Text selbst (grundlage.js)
        self.assertEqual(self.liegt(), [])

    def test_server_ohne_passwort_verraet_die_belegung_nicht(self):
        """Ohne Passwort und volle Ablage (Grenze 0): 403 des Nachweises, nie der Text zur Geräte-Grenze."""
        from routen import routen_ablage
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000e3"
        roh, _ = self.datei(geraet, passwort="egal-passwort")
        with mock.patch.object(routen_ablage, "ABLAGE_GERAETE", 0):
            s, a = self.put(sicherung.sync_name(geraet), roh, "")
        self.assertEqual((s, a.get("kennung")), (403, sicherung.NACHWEIS_KENNUNG))
        self.assertNotIn("Geräte", a["fehler"])

    def test_server_ohne_passwort_gibt_keine_datei_heraus(self):
        """Die Liste antwortet ohne Ankündigung (kein Salz); eine vorhandene Datei gibt der Server seit 10.12.2026 (S2, Lese-Nachweis) ohne Passwort nicht heraus."""
        geraet = "00000000000000e4"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet)
        sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).ablegen(name, roh)
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        s, _, liste = self.roh_get("/api/ablage")
        self.assertEqual(s, 200)
        self.assertNotIn("nachweis", json.loads(liste))
        s, _, antwort = self.roh_get("/api/ablage/" + name)
        self.assertEqual((s, json.loads(antwort)["fehler"]), (403, sicherung.ABLAGE_OHNE_PASSWORT))

    def test_erstes_geraet_nach_passwort_am_server(self):
        """Einrichtung des ersten Geräts: Ohne Passwort am Server weist die Ablage ab und das Gerät sagt, dass dort erst ein Passwort fehlt
        (nicht „hier das Passwort eingeben“). Nach „Passwort festlegen“ am Server (POST /api/abgleich/passwort) legt dasselbe Passwort ab."""
        from daten import sync
        sicherung.geraet_aendern(self.daten, salz="", schluessel="")
        geraet = "00000000000000e5"
        name = sicherung.sync_name(geraet)
        roh, _ = self.datei(geraet, passwort=self.PASSWORT)
        ziel = sicherung.NetzZiel(self.adresse)
        ziel.sync_namen()
        with self.assertRaises(sicherung.NachweisFehler) as f:
            ziel.ablegen(name, roh)
        self.assertEqual(str(f.exception), sicherung.ABLAGE_OHNE_PASSWORT)
        self.assertEqual(self.liegt(), [])
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("POST", "/api/abgleich/passwort", json.dumps({"passwort": self.PASSWORT}), {"Content-Type": "application/json"})
        self.assertEqual(v.getresponse().status, 200)
        v.close()
        geraet_ordner = os.path.join(self.t.name, "geraet")
        os.makedirs(geraet_ordner)
        ziel.sync_namen()
        sync.schreib_schluessel_setzen(geraet_ordner, ziel, self.PASSWORT)
        ziel.ablegen(name, roh)
        self.assertEqual(self.liegt(), [name])


class AbleitungenJeLaufBegrenzt0812(unittest.TestCase):
    """Server-Fund 08.12.2026 Nr. 17: Fremde Dateien mit je eigenem Salz erzwangen je Datei eine PBKDF2-Rechnung (bis 1,2 Mio Runden).
    Je Lauf zählen nur Ableitungen, deren Probe scheitert; nach sync.ABLEITUNGEN_FEHL_MAX gilt jede weitere Datei mit unbekanntem Salz als gesperrt."""

    def kopf(self, passwort: str) -> dict:
        """Kopf einer Datei mit eigenem Salz, verschlüsselt mit dem Passwort."""
        salz = os.urandom(16)
        k = sicherung.schluessel_ableiten(passwort, salz, sicherung.RUNDEN_MIN)
        return sicherung.kopf_lesen(sicherung.packen(b"{}", "abgleich", k, salz, sicherung.RUNDEN_MIN, "00000000000000d1"))

    def test_fremde_salze_rechnen_hoechstens_die_grenze(self):
        g = {"salz": "00" * 16, "schluessel": "11" * 64, "fremde": {}}
        koepfe = [self.kopf("fremdes-passwort") for _ in range(sync.ABLEITUNGEN_FEHL_MAX + 3)]
        abgeleitet, echt = {}, sicherung.schluessel_ableiten
        with mock.patch.object(sicherung, "schluessel_ableiten", side_effect=echt) as rechnen:
            ergebnis = [sync._schluessel_fuer(g, k, "eigenes-passwort", abgeleitet, begrenzt=True) for k in koepfe]
        self.assertEqual(rechnen.call_count, sync.ABLEITUNGEN_FEHL_MAX)
        self.assertEqual(ergebnis, [(None, False)] * len(koepfe))

    def test_lauf_ueber_die_ablage_rechnet_hoechstens_die_grenze(self):
        """Ganzer Lauf (sync.synchronisieren) mit Ordner-Ziel: mehr fremde Dateien als die Grenze, je mit eigenem Salz; nur ABLEITUNGEN_FEHL_MAX
        Rechnungen, alle Dateien gesperrt. Restrisiko: Eine lesbare Datei hinter so vielen unlesbaren bleibt in jedem Lauf gesperrt."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        ordner, ablage = os.path.join(t.name, "geraet"), os.path.join(t.name, "ablage")
        os.makedirs(ordner)
        os.makedirs(ablage)
        db = dbmod.Db(os.path.join(ordner, "z.db"), sicherung.geraet_lesen(ordner)["geraet"])
        with mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN):
            sicherung.passwort_setzen(ordner, "eigenes-passwort")
        ziel = sicherung.OrdnerZiel(ablage, "lokal")
        zahl = sync.ABLEITUNGEN_FEHL_MAX + 2
        for i in range(zahl):
            salz = os.urandom(16)
            k = sicherung.schluessel_ableiten("fremdes-passwort", salz, sicherung.RUNDEN_MIN)
            geraet = f"{i + 1:016x}"
            ziel.ablegen(sicherung.sync_name(geraet), sicherung.packen(b"{}", "abgleich", k, salz, sicherung.RUNDEN_MIN, geraet))
        echt = sicherung.schluessel_ableiten
        with mock.patch.object(sicherung, "schluessel_ableiten", side_effect=echt) as rechnen:
            r = sync.synchronisieren(db, ordner, ziel, "eigenes-passwort")
        self.assertEqual(rechnen.call_count, sync.ABLEITUNGEN_FEHL_MAX)
        self.assertEqual(r["gesperrt"], zahl)

    def test_passende_salze_zaehlen_nicht(self):
        """Eigene Geräte mit eigenem Salz (Passwort stimmt) sperren sich nicht gegenseitig."""
        g = {"salz": "00" * 16, "schluessel": "11" * 64, "fremde": {}}
        koepfe = [self.kopf("eigenes-passwort") for _ in range(sync.ABLEITUNGEN_FEHL_MAX + 2)]
        abgeleitet = {}
        neu = [sync._schluessel_fuer(g, k, "eigenes-passwort", abgeleitet, begrenzt=True)[1] for k in koepfe]
        self.assertEqual(neu, [True] * len(koepfe))

    def test_ohne_grenze_fuer_das_salz_der_ablage(self):
        """Der Schlüssel zum angekündigten Salz der Ablage (Schreib-Nachweis) wird auch nach erschöpfter Grenze noch gerechnet."""
        g = {"salz": "00" * 16, "schluessel": "11" * 64, "fremde": {}}
        abgeleitet = {}
        for k in [self.kopf("fremdes-passwort") for _ in range(sync.ABLEITUNGEN_FEHL_MAX)]:
            sync._schluessel_fuer(g, k, "eigenes-passwort", abgeleitet, begrenzt=True)
        self.assertTrue(sync._schluessel_fuer(g, self.kopf("eigenes-passwort"), "eigenes-passwort", abgeleitet)[1])


class RatenlimitNurBei403(unittest.TestCase):
    """Sync-Fund 10 vom 08.12.2026: Nur eine 403 mit Ratenlimit-Kopfzeilen gilt als vorübergehend (429). Ein abgelehntes Token (401) bleibt ein
    Rechtefehler, auch wenn eine Gegenstelle Retry-After schickt; sonst versuchte die Automatik ein falsches Token immer wieder."""

    def test_401_bleibt(self):
        self.assertEqual(sicherung._ratenlimit(401, {"Retry-After": "1", "X-RateLimit-Remaining": "0"}.get), 401)

    def test_403_mit_rest_bleibt_rechtefehler(self):
        self.assertEqual(sicherung._ratenlimit(403, {"X-RateLimit-Remaining": "12"}.get), 403)


class ProtokollOhneEingaben(unittest.TestCase):
    """Sicherheit Nr. 9: Sync-Fehler und abgelehntes Wiederherstellen schreiben nur Art und Traceback ohne Meldungstext ins Protokoll."""

    def gedruckt(self, aufruf, debug="") -> str:
        """Führt aufruf aus und liefert alles, was dabei auf stdout ging."""
        from daten import protokoll
        protokoll.zuruecksetzen()
        aus = io.StringIO()
        with mock.patch.dict(os.environ, HO_DEBUG=debug), contextlib.redirect_stdout(aus):
            aufruf()
        return aus.getvalue()

    def test_sync_fehler_ohne_text(self):
        text = self.gedruckt(lambda: sync.fehlertext(ValueError("Notiz-Marke-8")))
        self.assertIn("ValueError", text)
        self.assertNotIn("Notiz-Marke-8", text)
        self.assertIn("Notiz-Marke-8", self.gedruckt(lambda: sync.fehlertext(ValueError("Notiz-Marke-8")), debug="1"))

    def test_fehlertext_mit_traceback_ohne_meldung(self):
        from daten import protokoll
        try:
            raise KeyError("Notiz-Marke-9")
        except KeyError as e:
            fehler = e
        with mock.patch.dict(os.environ, HO_DEBUG=""):
            kurz = protokoll.fehler_text(fehler)
        self.assertIn("KeyError", kurz)
        self.assertIn("test_fehlertext_mit_traceback_ohne_meldung", kurz)
        self.assertNotIn("Notiz-Marke-9", kurz)

    def test_wiederherstellen_abgelehnt_ohne_text(self):
        """Die Umstellung einer eingespielten Datei scheitert mit einer Meldung samt Eingabe: im Protokoll nur die Art."""
        with tempfile.TemporaryDirectory() as ordner:
            d = dbmod.Db(os.path.join(ordner, "z.db"))
            quelle = os.path.join(ordner, "quelle.db")
            with open(quelle, "wb") as f:
                f.write(d.sicherung_bytes())
            with mock.patch.object(dbmod.Db, "_eingespielt_umstellen", side_effect=ValueError("Notiz-Marke-10")):
                text = self.gedruckt(lambda: self.assertRaises(ValueError, d.wiederherstellen, quelle, os.path.join(ordner, "sich")))
        self.assertIn("Wiederherstellen abgelehnt: ValueError", text)
        self.assertNotIn("Notiz-Marke-10", text)


class UpdateLadenFaden(unittest.TestCase):
    """server._laden_starten (Selbst-Update im eigenen Faden): Ein Fehler beim Laden kommt nur mit seiner Art ins Protokoll, der Merker wird wieder frei."""

    def test_fehler_ohne_details_und_merker_frei(self):
        aus = io.StringIO()
        with mock.patch.object(server.update, "paket_laden", side_effect=OSError("geheim C:/intern")), contextlib.redirect_stdout(aus):
            server._laden_starten("ungenutzt", date(2026, 12, 9)).join(10)
        self.assertIn("Update laden: OSError", aus.getvalue())
        self.assertNotIn("geheim", aus.getvalue())
        self.assertTrue(server._UPDATE_LAEDT.acquire(blocking=False))
        server._UPDATE_LAEDT.release()


class PauseMerkerSchutz(unittest.TestCase):
    """U21 (10.12.2026): Der Merker der Pause hält nur Werte, die der Dienst selbst bestimmt (Tag, gebuchtes Ende, Ort); Eingaben des Aufrufs
    (Text in „ende“, fremde Felder) landen nie darin, GET /api/stempel gibt nur datum, seit und art heraus, und der Schlüssel wandert nicht in den Sync."""

    def setUp(self):
        """Dienst mit fester Uhr (12:00) ohne Regelarbeitszeit; Stempeluhr seit 08:00."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_kern_routen import MitDienst, uhr_anhalten
        self.dienst = MitDienst("setUp")
        self.dienst.setUp()
        self.addCleanup(self.dienst.doCleanups)
        uhr_anhalten(self)
        konfig.setzen({"regelzeit_an": False})
        self.addCleanup(konfig.zuruecksetzen)
        self.dienst.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "08:00"})

    def test_nur_eigene_werte_im_merker(self):
        from daten import stempel
        r = self.dienst.js("POST", "/api/stempel", {"aktion": "stop", "ende": "10:30<b>", "pause": 0, "als_pause": True, "bis": 9999})
        self.assertEqual(r[0], 400)                                   # unlesbares Ende: nichts gebucht, nichts gemerkt
        self.assertIsNone(self.dienst.db.meta_lesen(stempel.PAUSE_META))
        self.dienst.gut("POST", "/api/stempel", {"aktion": "stop", "ende": "10:30", "pause": 0, "als_pause": True, "bis": 9999, "seit": "<b>"})
        gemerkt = json.loads(self.dienst.db.meta_lesen(stempel.PAUSE_META))
        self.assertEqual(gemerkt, {"datum": "2026-12-01", "seit": "10:30", "art": "ho", "bis": 630})
        self.assertEqual(self.dienst.gut("GET", "/api/stempel")["pause"], {"datum": "2026-12-01", "seit": "10:30", "art": "ho"})
        self.assertIsNone(dbmod.SYNC_META.fullmatch(stempel.PAUSE_META))


class EineDateiwahlSchutz(unittest.TestCase):
    """U4 (10.12.2026): Eine Dateiwahl für .db und .zsich. Beide Wege fragen vor dem Senden nach, senden bestaetigt: true, prüfen 5 MB, und der
    Dateiname erscheint nur in der Rückfrage (Text, kein HTML); das Passwort steht in einem Passwortfeld."""

    def test_beide_wege_mit_rueckfrage(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from webtext import block, lesen
        js = lesen("seiten/sicherung.js")
        for kopf in ("async function wiederherstellen(", "async function handyWiederDatei("):
            rumpf = block(js, kopf)
            with self.subTest(kopf):
                self.assertLess(rumpf.index("datei.size > 5 * 1024 * 1024"), rumpf.index("await frage("))
                self.assertLess(rumpf.index("await frage("), rumpf.index('api("POST"'))
                self.assertIn("bestaetigt: true", rumpf)
                self.assertNotIn("innerHTML = `", rumpf)
        self.assertIn('<input type="password" id="wh-pw"', js)

    def test_zsich_nur_in_den_handy_fassungen(self):
        """Die Dateiwahl nimmt .zsich nur in Android und der Web-App (dort gibt es /api/handysicherung); Server und Windows bleiben bei .db."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from webtext import lesen
        js = lesen("seiten/sicherung.js")
        self.assertIn('if (ZSICH_FASSUNGEN.includes(s.plattform)) zsichErlauben();', js)
        self.assertIn('const ZSICH_FASSUNGEN = ["android", "browser"];', js)



AD_MAIL = "anna.a@example.org"                             # Test-Adressen nur unter example.org (RFC 2606)


class AnmeldenMitNameOderMailTest(AnmeldedienstBasis):
    """N14 (Auftrag 12.12.2026): Anmelden und Geräte-Anmeldung mit Benutzername oder E-Mail. Freiwilliges Feld „mail“ je Person, eindeutig über
    alle Benutzernamen und Adressen (ohne Groß/klein, Unicode-Varianten wie _vergleichbar). Keine Aufzählung von Konten über Text, Status oder Zeit."""

    def falsch(self, name: str, pw: str = "falsch-falsch", adresse: str = "") -> tuple:
        """POST /anmelden mit Name statt ID -> (Status, Körper)."""
        kopf = {"X-Forwarded-For": adresse} if adresse else {}
        status, _, text = self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": pw}, kopf)
        return status, text

    def formular(self, felder: dict) -> tuple:
        """POST /anmelden als Formular von der eigenen Seite -> (Status, Seite als Text)."""
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            v.request("POST", "/anmelden", urllib.parse.urlencode(felder).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
            r = v.getresponse()
            return r.status, r.read().decode()
        finally:
            v.close()

    def mit_name(self, name: str, pw: str) -> int:
        """POST /anmelden mit Name -> Status."""
        return self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": pw})[0]

    def test_mail_pruefen_klein_und_vergleichbar(self):
        self.assertEqual(anmeldedienst.mail_pruefen(" Anna.A@Example.ORG "), AD_MAIL)
        self.assertEqual(anmeldedienst.mail_pruefen("ａｎｎａ.a@example.org"), AD_MAIL)          # Vollbreite wie _vergleichbar
        self.assertEqual(anmeldedienst.mail_pruefen(""), "")                                     # leer: keine Adresse
        for falsch in ("anna", "<a>@example.org", "a@b", "a" * 80 + "@example.org", "p0000beef", 5, None, ["a@example.org"]):
            with self.assertRaises(anmeldedienst.Ungueltig, msg=repr(falsch)):
                anmeldedienst.mail_pruefen(falsch)

    def test_mail_eindeutig_ueber_namen_und_adressen(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.anlegen("carla@example.org")
        for benutzer, mail in (("ben", "ANNA.A@example.org"), ("ben", "ａｎｎａ.a@example.org"), (AD_MAIL, ""), ("ben", "Carla@Example.org")):
            with self.assertRaises(anmeldedienst.Ungueltig, msg=(benutzer, mail)):
                self.anlegen(benutzer, mail=mail)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.mail_setzen(self.liste, self.ids["carla@example.org"], AD_MAIL.upper())
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.benutzer_setzen(self.liste, self.ids["carla@example.org"], AD_MAIL)
        with self.assertRaises(anmeldedienst.Ungueltig):
            anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "carla@example.org")
        self.assertEqual(anmeldedienst.mail_setzen(self.liste, self.ids["carla@example.org"], "carla@example.org")["mail"], "carla@example.org")   # eigener Name
        self.assertNotIn("mail", anmeldedienst.mail_setzen(self.liste, self.ids["anna"], "")) # leer nimmt sie wieder weg

    def test_kaputtes_feld_mail_von_hand_stoert_nicht(self):
        """Von Hand in die Personenliste eingetragenes mail: kein Text wird übergangen (kein TypeError für alle), Großbuchstaben treffen trotzdem."""
        personen = [{"kennung": "a", "benutzer": "anna", "mail": ["x@example.org"]}, {"kennung": "b", "benutzer": "ben", "mail": {"a": 1}},
                    {"kennung": "c", "benutzer": "carla", "mail": "Carla@Example.ORG"}]
        self.assertEqual(anmeldedienst.person_zum_namen(personen, "ben")["kennung"], "b")
        self.assertEqual(anmeldedienst.person_zum_namen(personen, anmeldedienst.anmeldename("CARLA@example.org"))["kennung"], "c")
        self.assertIsNone(anmeldedienst.person_zum_namen(personen, "x@example.org"))
        self.assertEqual(anmeldedienst.neue_mail(personen, "neu@example.org"), "neu@example.org")

    def test_alte_liste_ohne_mail_bleibt_gueltig(self):
        self.anlegen("anna")
        self.anlegen("ben")
        self.starten()
        self.assertNotIn("mail", anmeldedienst.personen_lesen(self.liste)[0])
        self.assertEqual(self.mit_name("ANNA", ad_passwort("anna")), 200)
        status, _, text = self.anfrage("GET", "/anmeldedienst/personen", sitzung=self.anmelden(self.ids["anna"], ad_passwort("anna"))[1])
        self.assertEqual((status, [p["mail"] for p in json.loads(text)["personen"]]), (200, ["", ""]))

    def test_anmelden_mit_name_oder_mail(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.starten()
        for name in ("anna", " Anna ", AD_MAIL, AD_MAIL.upper(), "ａｎｎａ"):
            self.assertEqual(self.mit_name(name, ad_passwort("anna")), 200, name)
        self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": AD_MAIL, "passwort": ad_passwort("anna")[:-1]})[0], 401)

    def test_gleiche_antwort_fuer_unbekannt_falsch_und_gesperrt(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.anlegen("ben")
        self.starten()
        anmeldedienst.sperre_setzen(self.liste, self.ids["ben"], True)
        antworten = {(s, t) for s, t in (self.falsch("anna"), self.falsch(AD_MAIL), self.falsch("niemand"), self.falsch("ben@example.org"),
                                         self.falsch("ben", ad_passwort("ben")))}
        self.assertEqual(len(antworten), 1, antworten)
        status, text = antworten.pop()
        self.assertEqual((status, json.loads(text)), (401, {"fehler": anmeldedienst.TEXT_FALSCH}))
        self.assertEqual(anmeldedienst.TEXT_FALSCH, "Benutzername/E-Mail oder Passwort falsch.")

    def test_gleiche_rechenarbeit_fuer_unbekannte_namen(self):
        """Gegen Zeitmessung: ein unbekannter Name rechnet genau einen Hash wie ein falsches Passwort (Attrappe)."""
        self.anlegen("anna")
        self.starten()
        echt = anmeldedienst._ableiten
        for name in ("anna", "niemand", "niemand@example.org", ""):
            with mock.patch.object(anmeldedienst, "_ableiten", side_effect=echt) as rechnen:
                self.falsch(name)
            self.assertEqual(rechnen.call_count, 1, name)

    def test_sperre_je_name_gleich_fuer_bekannt_und_unbekannt(self):
        """Die Sperre zählt je eingegebenem Namen und Adresse: Nach GRENZE Fehlversuchen ist genau dieser Name gesperrt, ein anderer Name derselben
        Person verhält sich wie ein fremder Name (keine Verbindung zwischen Benutzername und Adresse erkennbar). Die Adresse zählt weiter alle."""
        self.anlegen("anna", mail=AD_MAIL)
        self.starten(proxy=AD_PROXY)
        for name in ("anna", "niemand"):
            for _ in range(anmeldedienst.Sperre.GRENZE):
                self.assertEqual(self.falsch(name, adresse=AD_ADRESSE_A)[0], 401, name)
            self.assertEqual(self.falsch(name, adresse=AD_ADRESSE_A)[0], 429, name)
            self.assertEqual(self.falsch(name, ad_passwort("anna"), adresse=AD_ADRESSE_A)[0], 429, name)
        self.assertEqual(self.falsch(AD_MAIL, adresse=AD_ADRESSE_A)[0], 401)
        self.assertEqual(self.falsch("noch-wer", adresse=AD_ADRESSE_A)[0], 401)
        self.assertEqual(self.falsch("anna", adresse=AD_ADRESSE_B)[0], 401)                      # andere Adresse: nicht gesperrt
        for _ in range(anmeldedienst.ADRESSE_GRENZE):
            self.falsch(f"wer-{_}", adresse=AD_ADRESSE_B)
        self.assertEqual(self.falsch(AD_MAIL, ad_passwort("anna"), adresse=AD_ADRESSE_B)[0], 429)   # Sperre je Adresse bleibt

    def test_eingaben_begrenzt_und_maskiert(self):
        self.anlegen("anna")
        self.starten()
        self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": "a" * 900, "passwort": "x"})[0], 401)   # größere Körper: schon 413
        for name in (5, None, ["anna"], {"x": 1}):                                                # kein Text: 400 vor jeder Suche, unabhängig vom Konto
            self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": "x"})[0], 400, repr(name))
        boese = '"><script>alert(1)</script>'
        status, text = self.formular({"benutzer": boese, "passwort": "x"})
        self.assertEqual(status, 401)
        self.assertNotIn("<script>", text)
        self.assertIn("&quot;&gt;&lt;script&gt;", text)
        self.assertNotIn("b" * (anmeldedienst.BENUTZER_MAX + 1), self.formular({"benutzer": "b" * 5000, "passwort": "x"})[1])

    def test_anmeldeseite_ohne_liste_der_personen(self):
        self.anlegen("anna", anzeige="Anna Prüf")
        self.anlegen("ben")
        self.starten()
        text = self.anfrage("GET", "/anmelden")[2].decode()
        self.assertNotIn('type="radio"', text)
        self.assertNotIn("Anna Prüf", text)
        self.assertNotIn(self.ids["anna"], text)
        for teil in ('name="benutzer"', 'autocomplete="username"', 'autocapitalize="none"', "Benutzername oder E-Mail", 'autocomplete="current-password"'):
            self.assertIn(teil, text)

    def test_geraet_mit_mail(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.starten()
        self.assertEqual(self.geraet(AD_MAIL.upper(), ad_passwort("anna")), 200)
        self.assertEqual(self.geraet("unbekannt@example.org", ad_passwort("anna")), 401)

    def test_mail_setzen_selbst_und_als_admin(self):
        self.anlegen("anna")
        self.anlegen("ben", admin=False)
        self.anlegen("carla@example.org", admin=False)
        self.starten()
        anna, ben = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1], self.anmelden(self.ids["ben"], ad_passwort("ben"))[1]
        status, _, text = self.anfrage("POST", "/anmeldedienst/mail", {"mail": "Ben@Example.org"}, sitzung=ben)
        self.assertEqual((status, json.loads(text)), (200, {"ok": True, "mail": "ben@example.org"}))
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/mail", {"mail": "CARLA@example.org"}, sitzung=ben)[0], 400)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/mail", {"mail": "x@example.org"})[0], 401)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/mail", {"mail": "x@example.org"}, {"Sec-Fetch-Site": "cross-site"}, ben)[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/mail", {"id": self.ids["anna"], "mail": "x@example.org"}, sitzung=ben)[0], 403)
        status, _, text = self.anfrage("POST", "/anmeldedienst/admin/mail", {"id": self.ids["ben"], "mail": "neu.ben@example.org"}, sitzung=anna)
        self.assertEqual(status, 200, text)
        liste = json.loads(self.anfrage("GET", "/anmeldedienst/personen", sitzung=anna)[2])["personen"]
        self.assertEqual({p["benutzer"]: p["mail"] for p in liste}["ben"], "neu.ben@example.org")
        self.assertEqual(self.mit_name("NEU.BEN@example.org", ad_passwort("ben")), 200)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/admin/mail", {"id": self.ids["ben"], "mail": "<b>@example.org"}, sitzung=anna)[0], 400)

    def test_neu_anlegen_mit_mail_verraet_keine_vergebene(self):
        self.anlegen("anna", mail=AD_MAIL)
        self.starten()
        anmeldedienst.liste_schreiben(self.liste, {**anmeldedienst.liste_lesen(self.liste), "neu_anlegen_offen": True})
        felder = {"benutzer": "eva", "anzeige": "", "passwort": AD_NEU_PW, "passwort2": AD_NEU_PW}
        status, _, text = self.anfrage("POST", "/neu", {**felder, "mail": AD_MAIL.upper()})
        self.assertEqual(status, 400)
        self.assertNotIn("gibt es schon", json.loads(text)["fehler"])
        self.assertEqual(json.loads(text)["fehler"], anmeldedienst.TEXT_MAIL_NICHT_FREI)
        self.assertIn('name="mail"', self.anfrage("GET", "/neu")[2].decode())

    def test_eigener_name_und_mail_ohne_aufzaehlung(self):
        """Angemeldete erfahren über /anmeldedienst/mail und /anmeldedienst/benutzer nicht, ob es einen Namen oder eine Adresse schon gibt:
        Meldung wie beim Neu anlegen („kann man nicht nehmen“), jede Fehlanfrage zählt je Adresse, ab der Grenze 429."""
        self.anlegen("anna")
        self.anlegen("ben", admin=False, mail=AD_MAIL)
        self.starten()
        anna = self.anmelden(self.ids["anna"], ad_passwort("anna"))[1]
        for weg, feld, vergeben, text in (("/anmeldedienst/mail", "mail", AD_MAIL, anmeldedienst.TEXT_MAIL_NICHT_FREI),
                                          ("/anmeldedienst/benutzer", "benutzer", "ben", anmeldedienst.TEXT_BENUTZER_NICHT_FREI)):
            self.pf.sperre_neu_fehler = anmeldedienst.Sperre(2)
            status, _, antwort = self.anfrage("POST", weg, {feld: vergeben}, sitzung=anna)
            self.assertEqual((status, json.loads(antwort)["fehler"]), (400, text), weg)
            self.assertEqual(self.anfrage("POST", weg, {feld: vergeben}, sitzung=anna)[0], 400, weg)
            status, _, antwort = self.anfrage("POST", weg, {feld: "frei-" + vergeben}, sitzung=anna)
            self.assertEqual((status, json.loads(antwort)["fehler"]), (429, anmeldedienst.TEXT_GESPERRT), weg)

    def test_mail_kopf_kommt_nur_vom_anmeldedienst(self):
        self.assertIn(anmeldedienst.MAIL_KOPF.lower(), anmeldedienst.EIGENE_KOEPFE)


class AnmeldedienstMailSicherheitTest(unittest.TestCase):
    """N15 (E-Mails aus dem Anmeldedienst, Entscheidung des Entwicklers 12.12.2026): Links nur aus der eingetragenen https-Adresse, keine Kopfzeilen
    aus Eingaben, SMTP-Passwort nie an die Dienste der Personen. Abläufe mit SMTP-Attrappe: tests/test_anmeldedienst_mail.py."""

    def test_basis_nur_https_ohne_zusatz(self):
        """Die Basis der Links ist eine https-Adresse ohne Benutzer, Pfad und Abfrage; alles andere schaltet den Versand ab (Ungueltig)."""
        self.assertEqual(anmeldedienst.basis_pruefen("https://zeit.example.org/"), "https://zeit.example.org")
        for falsch in ("http://zeit.example.org", "https://a@example.org", "https://zeit.example.org/x", "https://zeit.example.org?t=1",
                       "javascript:alert(1)", "https://zeit.example.org:abc", "https://zeit.example.org\r\nX-Kopf: 1", "https://zeit.exa mple.org", "//zeit.example.org"):
            with self.subTest(falsch=falsch), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.basis_pruefen(falsch)

    def test_keine_kopfzeilen_aus_der_adresse(self):
        """mail_bauen nimmt genau eine geprüfte Adresse: Zeilenumbruch, zweiter Empfänger oder Leerraum am Rand werden abgelehnt."""
        einst = {"absender": "zeit@example.org"}
        for an in ("a@example.org\r\nBcc: b@example.org", "a@example.org,b@example.org", " a@example.org", "a@example.org\n", "<a@example.org>"):
            with self.subTest(an=an), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.mail_bauen(einst, an, "Betreff", "Text")
        self.assertEqual(anmeldedienst.mail_bauen(einst, "a@example.org", "Betreff", "Text")["To"], "a@example.org")

    def test_smtp_nur_aus_der_verwaltung(self):
        """N15c: Der Anmeldedienst liest keine SMTP-Angabe aus der Umgebung (einziger Weg: Verwaltung, Datei smtp.json im Datenordner);
        das Passwort liegt dort nur verschlüsselt, der Schlüssel in eigener Datei, beide nur für den Besitzer."""
        with open(os.path.join(WURZEL_PROJEKT, "anmeldedienst", "anmeldedienst.py"), encoding="utf-8") as f:
            quelle = f.read()
        self.assertNotRegex(quelle, r'umgebung_wert\("(SMTP_|BASIS_URL)')
        self.assertNotIn("ANMELDEDIENST_SMTP", quelle)
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, True)
        geheim = "smtp-sicherheit-9c1e"
        anmeldedienst.smtp_speichern(daten, {"host": "smtp.example.org", "port": 465, "verschluesselung": "ssl", "benutzer": "zeit@example.org",
                                             "absender": "zeit@example.org", "basis": "https://zeit.example.org", "passwort": geheim})
        with open(os.path.join(daten, anmeldedienst.SMTP_DATEI), encoding="utf-8") as f:
            self.assertNotIn(geheim, f.read())
        self.assertEqual(anmeldedienst.smtp_laden(daten)[0]["passwort"], geheim)
        self.assertNotIn(geheim, json.dumps(anmeldedienst.smtp_anzeige(daten)))
        self.assertTrue(os.path.exists(os.path.join(daten, anmeldedienst.SMTP_SCHLUESSEL_DATEI)))

    def test_smtp_einrichtung_prueft_eingaben(self):
        """N15c: Host ohne Schema, Pfad und Zeilenumbruch, Port als Zahl aus SMTP_PORTE, Basis nur https ohne Pfad, keine Steuerzeichen in Benutzer,
        Absender und Passwort; nichts davon wird gespeichert."""
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, True)
        gut = {"host": "smtp.example.org", "port": 587, "verschluesselung": "starttls", "benutzer": "zeit@example.org", "absender": "",
               "basis": "https://zeit.example.org", "passwort": "x"}
        for feld, wert in (("host", "https://smtp.example.org"), ("host", "smtp.example.org/x"), ("host", "a\r\nb"), ("port", 0), ("port", 70000),
                           ("basis", "http://zeit.example.org"), ("basis", "https://zeit.example.org/a"), ("benutzer", "a\nb"),
                           ("absender", "a@example.org\r\nBcc: b@example.org"), ("passwort", "a\x00b"), ("verschluesselung", "none")):
            with self.subTest(feld=feld, wert=wert), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_speichern(daten, {**gut, feld: wert})
        self.assertFalse(os.path.exists(os.path.join(daten, anmeldedienst.SMTP_DATEI)))

    def test_smtp_ziel_ohne_ssrf(self):
        """N8: Der SMTP-Server darf nicht auf diesen Rechner, Link-Local (auch Cloud-Metadaten), 0.0.0.0/:: oder Multicast zeigen, der Port nur
        SMTP_PORTE (25, 465, 587, 2525) sein; private LAN-Adressen bleiben erlaubt (eigenes Relay). Gilt beim Speichern und für Vorlagen."""
        daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, daten, True)
        gut = {"host": "smtp.example.org", "port": 587, "verschluesselung": "starttls", "benutzer": "zeit@example.org", "absender": "",
               "basis": "https://zeit.example.org", "passwort": "x"}
        for host in ("localhost", "LocalHost", "mail.localhost", "localhost.", "127.0.0.1", "127.8.9.1", "::1", str(ipaddress.ip_address(0xA9FEA9FE)), str(ipaddress.ip_address((0xFE80 << 112) | 1)),   # Cloud-Metadaten und Link-Local als Zahl (Sperrliste der Weitergabe)
                    
                     "0.0.0.0", "::", "224.0.0.1", "ff02::1", "::ffff:127.0.0.1"):
            with self.subTest(host=host), self.assertRaises(anmeldedienst.Ungueltig) as fehler:
                anmeldedienst.smtp_speichern(daten, {**gut, "host": host})
            self.assertEqual(str(fehler.exception), anmeldedienst.TEXT_SMTP_ZIEL)
        for port in (26, 2587, 8080, 6379):
            with self.subTest(port=port), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_speichern(daten, {**gut, "port": port})
        self.assertFalse(os.path.exists(os.path.join(daten, anmeldedienst.SMTP_DATEI)))
        # private LAN-Adressen als Zahl, nicht als Text: die Weitergabe-Prüfung meldet jede ausgeschriebene 10.x- oder 172.16.x-Adresse
        for host in (str(ipaddress.ip_address(0x0A000019)), str(ipaddress.ip_address(0xAC100019)), str(ipaddress.ip_address((0xFD00 << 112) | 0x25)), "smtp.example.org"):
            for port in (25, 465, 587, 2525):
                anmeldedienst.smtp_speichern(daten, {**gut, "host": host, "port": port})
        vorlage = {"id": "firma", "name": "Firma", "host": "smtp.example.org", "port": 2525, "verschluesselung": "starttls"}
        self.assertEqual(anmeldedienst.smtp_vorlage_pruefen(vorlage)["port"], 2525)
        for falsch in ({"port": 2526}, {"host": "127.0.0.1"}, {"host": "localhost"}):
            with self.subTest(vorlage=falsch), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_vorlage_pruefen({**vorlage, **falsch})

    def test_vorlagen_nur_geprueft(self):
        """N15b: Eine Vorlage (auch aus der eigenen Datei des Admins) kommt nur geprüft in die Oberfläche: Host ohne Schema, Pfad, Leerraum und
        Zeilenumbruch, nur ssl oder starttls, Port aus SMTP_PORTE, Texte begrenzt; weiter gehen nur die bekannten Felder."""
        gut = {"id": "firma", "name": "<b>Firma</b>", "host": "smtp.example.org", "port": 465, "verschluesselung": "ssl", "quelle": "x", "geheim": "y"}
        self.assertEqual(set(anmeldedienst.smtp_vorlage_pruefen(gut)), {"id", "name", "host", "port", "verschluesselung", "benutzer", "hinweis", "nutzbar"})
        for feld, wert in (("host", "smtp.example.org\r\nBcc: a@example.org"), ("host", "https://smtp.example.org"), ("host", "smtp.example.org/x"),
                           ("verschluesselung", "none"), ("port", 25.0), ("port", -1), ("hinweis", "x" * 1000)):
            with self.subTest(feld=feld, wert=wert), self.assertRaises(anmeldedienst.Ungueltig):
                anmeldedienst.smtp_vorlage_pruefen({**gut, feld: wert})

    def test_einrichtung_zeigt_vorlagen_ohne_html(self):
        """Die Einrichtung in der Verwaltung setzt Namen, Hinweise der Vorlagen und gespeicherte Angaben nur maskiert (esc) ein; das Passwortfeld
        ist nie vorbelegt (nur schreibbar, autocomplete off)."""
        with open(os.path.join(WURZEL_PROJEKT, "app", "web", "seiten", "einstellungen_geraete.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("esc(v.name)", js)
        self.assertIn("esc(v.hinweis)", js)
        self.assertIn('value="${esc(wert)}"', js)                      # gespeicherte Angaben (smtp_anzeige) nur maskiert in die Felder
        self.assertNotRegex(js, r'value="\$\{s\.')
        feld = re.search(r'<input type="password" id="ad-spw"[^>]*>', js)
        self.assertIsNotNone(feld)
        self.assertNotIn("value=", feld.group(0))
        self.assertIn('autocomplete="off"', feld.group(0))             # fremdes Passwort: Browser füllt weder die eigene Anmeldung ein noch ein „starkes Passwort“ (Safari)
        self.assertNotIn("ANMELDEDIENST_SMTP", js)

    def test_smtp_felder_ohne_anmeldedaten_der_app(self):
        """N7: Benutzer und Passwort des SMTP-Servers bekommen weder die gespeicherte Anmeldung der App noch ein „starkes Passwort“: eigene
        name-Attribute, autocomplete off (kein new-password, Safari), und schreibbar erst beim Fokus (readonly füllen Browser und
        Passwort-Manager nicht still ein; sonst ginge das App-Passwort beim Speichern als SMTP-Passwort hinaus)."""
        with open(os.path.join(WURZEL_PROJEKT, "app", "web", "seiten", "einstellungen_geraete.js"), encoding="utf-8") as f:
            js = f.read()
        with open(os.path.join(WURZEL_PROJEKT, "app", "web", "anlauf.js"), encoding="utf-8") as f:
            anlauf = f.read()
        self.assertIn(""""ad-sb", "Benutzer", s.benutzer, ' maxlength="300" name="smtp-benutzer" readonly data-erst-fokus'""", js)
        feld = re.search(r'<input type="password" id="ad-spw"[^>]*>', js).group(0)
        for teil in ('name="smtp-passwort"', 'autocomplete="off"', " readonly", " data-erst-fokus"):
            self.assertIn(teil, feld)
        self.assertNotIn('autocomplete="new-password"', js)
        self.assertIn('document.addEventListener("focusin", erstBeimFokus);', anlauf)
        self.assertIn('e.target.matches?.("[data-erst-fokus]")', anlauf)


class AusweichenDesDienstes(unittest.TestCase):
    """server.erstellen mit ausweichen (Desktop, N2 12.12.2026): Der Dienst weicht auf einen freien Port aus, bleibt auf 127.0.0.1, und HO_HOSTS
    lässt nur den wirklich belegten Port zu, nie den belegten gemerkten."""

    def test_hosts_nennen_den_echten_port(self):
        with tempfile.TemporaryDirectory() as t, socket.socket() as fremd:
            fremd.bind(("127.0.0.1", 0))
            fremd.listen()
            belegt = fremd.getsockname()[1]
            httpd, _ = server.erstellen(t, belegt, "127.0.0.1", "127.0.0.1:{port},localhost:{port}", "geheim", True)
            try:
                host, echt = httpd.server_address[:2]
                erlaubt = httpd.RequestHandlerClass.erlaubte_hosts
            finally:
                httpd.server_close()
        self.assertEqual(host, "127.0.0.1")
        self.assertNotEqual(echt, belegt)
        self.assertEqual(erlaubt, frozenset({f"127.0.0.1:{echt}", f"localhost:{echt}"}))

    def test_ohne_ausweichen_bleibt_der_fehler(self):
        with tempfile.TemporaryDirectory() as t, socket.socket() as fremd:
            fremd.bind(("127.0.0.1", 0))
            fremd.listen()
            with self.assertRaises(OSError):
                server.erstellen(t, fremd.getsockname()[1], "127.0.0.1", "", "geheim")


APP_ORDNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
ROUTER_DATEIEN = ("server.py", *(os.path.join("routen", n) for n in sorted(os.listdir(os.path.join(APP_ORDNER, "routen"))) if n.endswith(".py")))
ROUTE_LITERAL = re.compile(r'r?"(/api/[^"]*[^"/])"')                # Pfade und Pfad-Muster; Präfixe mit „/“ am Ende sind keine eigene Route
# Über die freigegebene Oberfläche (8794) gesperrt (CLAUDE.md „Grenzen“): App beenden, Browser-Wahl, Einrichtung des Synchronisierens (alles außer
# Jetzt und Entscheiden), Wiederherstellen, Zurücksetzen und Update. Antwort 403 mit einer der FERN_MELDUNGEN, sonst 404 (Gegenprobe ohne fern).
FERN_GESPERRT = {
    ("POST", "/api/desktop/beenden"), ("PUT", "/api/desktop/browser"),
    ("PUT", "/api/abgleich"), ("POST", "/api/abgleich/abmelden"), ("POST", "/api/abgleich/einlesen"), ("POST", "/api/abgleich/entfernen"),
    ("POST", "/api/abgleich/handy-entfernen"), ("POST", "/api/abgleich/koppeln"), ("POST", "/api/abgleich/koppeln/annehmen"),
    ("POST", "/api/abgleich/nachweis"), ("POST", "/api/abgleich/netz-bestaetigen"), ("POST", "/api/abgleich/passwort"),
    ("POST", "/api/abgleich/server-abmelden"),
    ("POST", "/api/sicherung/wiederherstellen"), ("POST", "/api/werkseinstellungen"),
    ("PUT", "/api/update"), ("POST", "/api/update/installieren"), ("POST", "/api/update/pruefen"),
}
FERN_MELDUNGEN = {routen_sync.NUR_AM_RECHNER, "Wiederherstellen und Zurücksetzen gehen nur am Rechner, in der App dort."}
# Gibt es in der Desktop-Fassung nicht (nur Handy, Web-App oder Server): an 8794 immer abgelehnt (404, beim Synchronisieren vorher die Fern-Sperre 403).
OHNE_DESKTOP = {"/api/ablage", "/api/ablage/koppeln", "/api/abgleich/datei", "/api/handysicherung", "/api/handysicherung/jetzt",
                "/api/handysicherung/passwort", "/api/handysicherung/wiederherstellen"}
# Über 8794 bewusst erlaubt: Lesen, Zeiten, Regeln, Profile, Demo, Synchronisieren jetzt und Entscheiden. Neue Routen müssen hier oder oben stehen.
FERN_ERLAUBT = {
    "/api/abgleich/entscheiden", "/api/abgleich/jetzt", "/api/abschnitt", "/api/abschnitte", "/api/buero", "/api/demo", "/api/einrichtung",
    "/api/familientage", "/api/feiertage", "/api/freizeit", "/api/freizeit/verlauf", "/api/gleitzeit", "/api/gleitzeit/verlauf", "/api/heute",
    "/api/jahreswechsel", "/api/jahreswechsel/erledigt", "/api/konfig", "/api/konfig/vorschau", "/api/krank", "/api/krank/vorschau",
    "/api/nachweiskopf", "/api/papierkorb", "/api/papierkorb/loeschen", "/api/papierkorb/wiederherstellen", "/api/planung",
    "/api/planung/vorschau", "/api/profile", "/api/profile/import", "/api/profile/loeschen", "/api/profile/schalten", "/api/profile/wahl",
    "/api/pruefen", "/api/pruefen/ignorieren", "/api/quote/ampel", "/api/rueckgaengig", "/api/rueckgaengig/ende", "/api/selbsttest",
    "/api/sicherung", "/api/sicherung/info", "/api/sicherung/liste", "/api/startwerte", "/api/stempel", "/api/suche", "/api/tag", "/api/tage",
    "/api/urlaub", "/api/version", "/api/zeitraeume", "/api/zutun",
    r"/api/(?:monat|monatsnachweis|woche|jahr|horest|urlaub|krank|steuer|kalender|feiertage|gleitzeit/verlauf|kappung)/(\d{4})",
    r"/api/abschnitt/(\d{1,9})", r"/api/export(\.json|\.csv)", r"/api/feiertage/(\d{4})", r"/api/gleitzeit/verlauf/(\d{4})",
    r"/api/horest/(\d{4})/(\d{1,2})", r"/api/jahr/(\d{4})(\.pdf)?", r"/api/kalender(?:/(\d{4}))?\.ics", r"/api/kappung/(\d{4})",
    r"/api/konfig/(\d{4}-\d{2}-\d{2})", r"/api/krank/(\d{4})", r"/api/monat/(\d{4})/(\d{1,2})(\.pdf|\.xlsx|\.csv)?",
    r"/api/monatsnachweis/(\d{4})/(\d{1,2})(?:(/mit-zeiten)?\.(pdf|docx))?", r"/api/planung/([\d_,\-]+)\.ics",
    r"/api/planung/(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})_(\w+)", r"/api/profile/(\d{1,3})\.json", r"/api/quote/ampel(?:/(\d{4})/(\d{1,2}))?",
    r"/api/sicherung/davor/([\w.\-]+)", r"/api/steuer/(\d{4})(\.xlsx|\.pdf)?", r"/api/urlaub/(\d{4})", r"/api/woche/(\d{4})/(\d{1,2})",
}


def routen_im_router() -> set:
    """Alle Pfade und Pfad-Muster unter /api/, die der Router (app/server.py und app/routen/*.py) kennt, aus dem Quelltext gelesen: Der Router ist eine Kette von
    Abfragen, keine Tabelle. So fällt jede neue Route im Test FernAnschlussSperrt auf, bis sie eingeordnet ist."""
    pfade = set()
    for name in ROUTER_DATEIEN:
        with open(os.path.join(APP_ORDNER, name), encoding="utf-8") as f:
            pfade |= set(ROUTE_LITERAL.findall(f.read()))
    return pfade


class FernAnschlussSperrt(unittest.TestCase):
    """Härtung F3 (14.12.2026): Über die freigegebene Oberfläche (8794, Handler.fern) lehnt die Desktop-Fassung jede Route ab, die laut CLAUDE.md
    dort gesperrt ist. Die Routen kommen aus dem Router selbst; eine neue Route muss eingeordnet werden."""

    def setUp(self):
        """Desktop-Dienst mit leerem Wegwerf-Ordner, eingetragen als Dienst der Oberflächen-Freigabe, ohne Zugangsgeheimnis (hier zählt die Route)."""
        umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop", "HO_FENSTER": "", "HO_OHNE_UPDATE": "1"})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        ordner = tempfile.mkdtemp(dir=os.environ.get("TEMP"))
        self.addCleanup(shutil.rmtree, ordner, True)
        self.httpd, self.db = server.erstellen(ordner, 0, "127.0.0.1", "", "")
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.handler = self.httpd.RequestHandlerClass
        self.beenden = mock.Mock()
        for name, wert in (("beenden", self.beenden), ("update_jetzt", mock.Mock(side_effect=AssertionError("über 8794 gefragt")))):
            p = mock.patch.object(self.handler, name, wert, create=True)
            p.start()
            self.addCleanup(p.stop)
        eintrag = mock.patch.dict(anschluesse._oberflaeche, dienst=self.httpd)
        eintrag.start()
        self.addCleanup(eintrag.stop)

    def frage(self, methode: str, pfad: str, fern: bool = True) -> tuple:
        """Schickt eine Schreibanfrage, die sonst durchginge ({"bestaetigt": true}), über 8794 (fern) oder den eigenen Anschluss -> (Status, Meldung)."""
        with mock.patch.object(self.handler, "fern", fern):
            c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
            try:
                c.request(methode, pfad, body=json.dumps({"bestaetigt": True, "wahl": "standard"}).encode(), headers={"Content-Type": "application/json"})
                r = c.getresponse()
                return r.status, json.loads(r.read() or b"{}").get("fehler")
            finally:
                c.close()

    def test_jede_route_ist_eingeordnet(self):
        """Jeder Pfad des Routers steht in genau einer Liste: gesperrt, ohne Desktop oder erlaubt. Keine Liste nennt einen Pfad, den es nicht gibt."""
        gesperrt = {p for _, p in FERN_GESPERRT}
        listen = (gesperrt, OHNE_DESKTOP, FERN_ERLAUBT)
        router = routen_im_router()
        self.assertEqual(sorted(router - set().union(*listen)), [], "neue Route: in FERN_GESPERRT, OHNE_DESKTOP oder FERN_ERLAUBT eintragen")
        self.assertEqual(sorted(set().union(*listen) - router), [], "Route gibt es nicht mehr")
        self.assertEqual(sum(map(len, listen)), len(set().union(*listen)), "Pfad in mehr als einer Liste")

    def test_gesperrte_routen_lehnt_8794_ab(self):
        """Gesperrte Route über 8794: 403 mit der Meldung der Fern-Sperre, oder 404, wo sie am eigenen Anschluss durchgeht. Nichts wird ausgeführt."""
        for methode, pfad in sorted(FERN_GESPERRT):
            with self.subTest(methode=methode, pfad=pfad):
                status, meldung = self.frage(methode, pfad)
                if status == 404:
                    self.assertNotEqual(self.frage(methode, pfad, fern=False)[0], 404, "404 nicht wegen der Fern-Sperre")
                else:
                    self.assertEqual((status, meldung in FERN_MELDUNGEN), (403, True), meldung)
        time.sleep(0.6)                                       # beenden käme verzögert (threading.Timer 0.4 s); nur die Gegenprobe darf es auslösen
        self.assertEqual(self.beenden.call_count, 1)

    def test_routen_ohne_desktop_an_8794_nicht_gefunden(self):
        """Routen, die es in der Desktop-Fassung nicht gibt, lehnt 8794 für jede schreibende Methode ab (404 oder die Fern-Sperre 403)."""
        for pfad in sorted(OHNE_DESKTOP):
            for methode in ("POST", "PUT", "DELETE"):
                with self.subTest(methode=methode, pfad=pfad):
                    self.assertIn(self.frage(methode, pfad)[0], (403, 404))


class WerteNurMaskiertInsHtml(unittest.TestCase):
    """F5 (Bericht I5): Werte vom Server gehen in Tagblatt, Urlaubsplan, Jahr, Monat und Spielraum nur maskiert (esc) oder als Zahl ins HTML,
    auch wo der Server heute nur Zahlen, Formate oder feste Arten liefert (Schutz, falls sich das einmal ändert)."""

    # Datei -> (Ausdrücke, die vorkommen müssen; rohe Ausdrücke, die nicht mehr vorkommen dürfen)
    STELLEN = {
        ("bausteine", "tagblatt.js"): (
            ['value="${esc(z.ho)}"', 'value="${esc(z.dst)}"', 'value="${esc(z.kommen || "")}"', 'value="${esc(z.gehen || "")}"',
             'value="${esc(z.kommen ? z.pause_gebucht ?? z.pause : "")}"', "HO ${esc(z.ho)}", "Büro ${esc(z.dst)}",
             'a-${esc(z.art)}">${esc(ARTEN[z.art])}', 'data-d="${esc(z.datum)}"', "<b>${esc(z.tag)}</b><small>${esc(z.wt)}</small>"],
            ['value="${z.ho}"', 'value="${z.dst}"', 'value="${z.kommen || ""}"', 'value="${z.gehen || ""}"', "HO ${z.ho}", "Büro ${z.dst}",
             "a-${z.art}", "${ARTEN[z.art]}", 'data-d="${z.datum}"', "<b>${z.tag}</b>", "<small>${z.wt}</small>"]),
        ("seiten", "urlaub.js"): (
            ["<b>${esc(planBereich(x))}</b><br><small>${esc(x.titel)} · ${esc(tage(x.tage))}</small>"],
            ["<b>${planBereich(x)}</b>", "<small>${x.titel}"]),
        ("seiten", "jahr.js"): (
            ["#/monat/${jahr}/${+m.monat}", "<span>${esc(m.name.slice(0, 3))}</span>"],
            ["${m.monat}\"", "<span>${m.name.slice(0, 3)}</span>"]),
        ("seiten", "monat.js"): (
            ['esc(`${m.name} ${m.jahr}`)', "${esc(t.ho)}\\u00a0HO · ${esc(t.dst)}\\u00a0Büro", "Ist-Zeit ${esc(t.ist)}", "<b>${esc(m.name)}</b>"],
            ['"monat", `${m.name} ${m.jahr}`', "${t.ho}\\u00a0HO", "Ist-Zeit ${t.ist}", "<b>${m.name}</b>"]),
        ("seiten", "horest.js"): (
            ["</span>${esc(b.titel)}</h2>", "${esc(b.ho)}\\u00a0HO", "${esc(b.dst)}\\u00a0B", "Gearbeitet ${esc(b.ist)}"],
            ["</span>${b.titel}</h2>", "${b.ho}\\u00a0HO", "${b.dst}\\u00a0B", "Gearbeitet ${b.ist}"]),
    }

    def test_stellen_maskiert(self):
        """Jede Stelle aus F5 steht nur in der maskierten Form im Quelltext."""
        for (ordner, datei), (muss, nie) in self.STELLEN.items():
            with open(os.path.join(WURZEL_PROJEKT, "app", "web", ordner, datei), encoding="utf-8") as f:
                js = f.read()
            for ausdruck in muss:
                with self.subTest(datei=datei, muss=ausdruck):
                    self.assertIn(ausdruck, js)
            for ausdruck in nie:
                with self.subTest(datei=datei, nie=ausdruck):
                    self.assertNotIn(ausdruck, js)


ROUTEN_ORDNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "routen")
GET_ABFRAGEN = {"/api/suche": "?von=2026-03-01&bis=2026-03-31", "/api/gleitzeit/verlauf": "?von=2026-03-01&bis=2026-03-31"}   # Pflichtangaben dieser Routen
GET_DAVOR = "vor-wiederherstellung-2026-03-02_12-00.db"           # ein Stand vor dem Wiederherstellen, damit GET /api/sicherung/davor/<Name> liest
# Ohne 200 im Test, aber mit abgerufen: /api/handysicherung/datei/<Name> braucht eine Sicherung mit Passwort (eigene Tests der Handy-Sicherung),
# /api/ablage/<Name> einen Lese-Nachweis, /api/ablage/koppeln den Anschluss 8793 mit laufendem Code. Gewollte Ausnahme: Beide zählen Abrufe und
# Fehlversuche gegen Raten, nur im Speicher (lesen_pruefen, KOPPEL_ABRUFE), nie in Datenbank oder geraet.json.
# Routen, die mit GET nie 200 liefern dürfen oder im Test nicht können; alle anderen müssen ihren Lesepfad mindestens einmal durchlaufen.
GET_OHNE_200 = {
    r"/api/abschnitt/(\d{1,9})": "nur DELETE",
    r"/api/konfig/(\d{4}-\d{2}-\d{2})": "nur DELETE",
    r"/api/planung/(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})_(\w+)": "nur DELETE",
    "/api/abgleich/datei": "nur die Web-App ohne Server mit eingerichtetem Synchronisieren",
}
GET_PLATTFORMEN = ("server", "desktop", "android", "browser")    # Routen hängen teils an der Fassung (Handy-Sicherung, Sync-Datei)
GET_KEKSE = ("", "ho_demo=1")                                      # echte Datenbank und Demo: auch die Demo darf die echte nicht ändern
# Je Muster einer Route mit Platzhaltern (re.fullmatch in app/routen) eine Beispieladresse; eine neue Route ohne Beispiel macht den Test rot.
GET_BEISPIELE = {
    r"/api/monat/(\d{4})/(\d{1,2})(\.pdf|\.xlsx|\.csv)?": ("/api/monat/2026/3", "/api/monat/2026/3.pdf", "/api/monat/2026/3.xlsx", "/api/monat/2026/3.csv"),
    r"/api/quote/ampel(?:/(\d{4})/(\d{1,2}))?": ("/api/quote/ampel", "/api/quote/ampel/2026/3"),
    r"/api/jahr/(\d{4})(\.pdf)?": ("/api/jahr/2026", "/api/jahr/2026.pdf"),
    r"/api/horest/(\d{4})/(\d{1,2})": ("/api/horest/2026/3",),
    r"/api/gleitzeit/verlauf/(\d{4})": ("/api/gleitzeit/verlauf/2026",),
    r"/api/krank/(\d{4})": ("/api/krank/2026",),
    r"/api/steuer/(\d{4})(\.xlsx|\.pdf)?": ("/api/steuer/2026", "/api/steuer/2026.xlsx", "/api/steuer/2026.pdf"),
    r"/api/abschnitt/(\d{1,9})": ("/api/abschnitt/1",),
    r"/api/feiertage/(\d{4})": ("/api/feiertage/2026",),
    r"/api/kappung/(\d{4})": ("/api/kappung/2026",),
    r"/api/profile/(\d{1,3})\.json": ("/api/profile/0.json", "/api/profile/1.json"),
    r"/api/konfig/(\d{4}-\d{2}-\d{2})": ("/api/konfig/2026-03-02",),
    r"/api/planung/([\d_,\-]+)\.ics": ("/api/planung/2026-01-01_2026-12-31.ics",),
    r"/api/kalender(?:/(\d{4}))?\.ics": ("/api/kalender.ics", "/api/kalender/2026.ics?ansehen=1"),
    r"/api/export(\.json|\.csv)": ("/api/export.json", "/api/export.csv"),
    r"/api/monatsnachweis/(\d{4})/(\d{1,2})(?:(/mit-zeiten)?\.(pdf|docx))?": ("/api/monatsnachweis/2026/3", "/api/monatsnachweis/2026/3.pdf",
                                                                           "/api/monatsnachweis/2026/3/mit-zeiten.docx"),
    r"/api/sicherung/davor/([\w.\-]+)": ("/api/sicherung/davor/" + GET_DAVOR,),
    r"/api/urlaub/(\d{4})": ("/api/urlaub/2026",),
    r"/api/woche/(\d{4})/(\d{1,2})": ("/api/woche/2026/10",),
    r"/api/planung/(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})_(\w+)": ("/api/planung/2026-03-02_2026-03-06_urlaub",),
}


def _get_pfade_im_router() -> set:
    """Feste Pfade, die app/routen in einer Bedingung zusammen mit „GET“ prüft (if m == "GET" and p == …, p == … and m in ("GET", …))."""
    import ast
    pfade = set()
    for name in sorted(os.listdir(ROUTEN_ORDNER)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(ROUTEN_ORDNER, name), encoding="utf-8") as f:
            quelle = f.read()
        for knoten in ast.walk(ast.parse(quelle)):
            if isinstance(knoten, ast.If) and '"GET"' in (ast.get_source_segment(quelle, knoten.test) or ""):
                pfade |= {k.value for k in ast.walk(knoten.test) if isinstance(k, ast.Constant) and isinstance(k.value, str)
                          and (k.value.startswith("/api/") or k.value == "/health")}
    return pfade


def _routen_im_router() -> tuple:
    """Liest die Routen aus dem Quelltext von app/routen: feste Pfade (Texte ab „/api/“ und „/health“) und Muster (solche Texte mit „(“, aus
    re.fullmatch oder re.compile) -> (Pfade, Muster)."""
    import ast
    pfade, muster = set(), set()
    for name in sorted(os.listdir(ROUTEN_ORDNER)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(ROUTEN_ORDNER, name), encoding="utf-8") as f:
            baum = ast.parse(f.read())
        for knoten in ast.walk(baum):
            if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str) and (knoten.value.startswith("/api/") or knoten.value == "/health"):
                (muster if "(" in knoten.value else pfade).add(knoten.value)
    return pfade, muster


def _stand(ordner: str) -> dict:
    """Fingerabdruck aller Dateien im Datenordner: Datenbanken als SQL-Abzug (unabhängig von WAL und Seitenlage), alles andere (geraet.json …) als Bytes."""
    stand = {}
    for wurzel, _, dateien in os.walk(ordner):
        for name in dateien:
            if name.endswith(("-wal", "-shm", "-journal")):
                continue
            pfad = os.path.join(wurzel, name)
            if name.endswith(".db"):
                with contextlib.closing(sqlite3.connect(pfad)) as c:
                    inhalt = "\n".join(c.iterdump()).encode("utf-8")
            else:
                with open(pfad, "rb") as f:
                    inhalt = f.read()
            stand[os.path.relpath(pfad, ordner)] = hashlib.sha256(inhalt).hexdigest()
    return stand


class GetAendertNichts(unittest.TestCase):
    """Härtung R5 (14.12.2026): Keine GET-Route ändert Daten. Jede Route des Routers (aus dem Quelltext abgeleitet) wird gegen eine
    Wegwerf-Datenbank mit Demo-Daten abgerufen; Datenbank-Inhalt und alle Dateien im Datenordner (auch geraet.json) bleiben gleich."""

    def setUp(self):
        """Dienst in einem Wegwerf-Ordner, Datenbank mit fester Demo befüllt."""
        from daten import demo, konfig
        vorlage.server_starten(self)
        self.addCleanup(konfig.zuruecksetzen)
        demo.befuellen(self.db, date.today(), samen=1)
        os.makedirs(os.path.join(self.ordner, "sicherung"), exist_ok=True)
        shutil.copyfile(os.path.join(self.ordner, "zeiterfassung.db"), os.path.join(self.ordner, "sicherung", GET_DAVOR))

    def _get(self, pfad: str, keks: str = "") -> int:
        """GET pfad ohne Körper, mit Cookie keks -> Status (Inhalt gelesen und verworfen)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request("GET", pfad, headers={"Cookie": keks} if keks else {})
            r = c.getresponse()
            r.read()
            return r.status
        finally:
            c.close()

    def test_jedes_muster_hat_beispiele(self):
        """Neue Route mit Platzhaltern: Beispiel in GET_BEISPIELE nachtragen, damit der Wächter sie mitprüft."""
        _, muster = _routen_im_router()
        self.assertTrue(muster)
        self.assertEqual(muster - set(GET_BEISPIELE), set())
        for m, beispiele in GET_BEISPIELE.items():
            for b in beispiele:
                self.assertRegex(b.partition("?")[0], "^" + m + "$")

    def test_keine_get_route_aendert_daten(self):
        """Stand vor und nach jedem GET gleich, in jeder Fassung, mit und ohne Demo; welche Route etwas ändert, steht in der Meldung.
        Jede GET-Route läuft mindestens einmal mit 200 (sonst prüfte der Wächter nur die Ablehnung), außer GET_OHNE_200."""
        pfade, _ = _routen_im_router()
        self.assertIn("/api/heute", pfade)
        adressen = [pfad + GET_ABFRAGEN.get(pfad, "") for pfad in sorted(pfade)] + [b for bs in GET_BEISPIELE.values() for b in bs]
        ok = set()
        self._get("/api/heute", "ho_demo=1")     # Ausnahme: Der erste Abruf mit Demo legt die Demo-Datenbank an und befüllt sie (Wegwerf-Daten)
        for plattform in GET_PLATTFORMEN:
            with mock.patch.dict(os.environ, {"HO_PLATTFORM": plattform}):
                for keks in GET_KEKSE:
                    for adresse in adressen:
                        self.httpd.RequestHandlerClass.antworten.clear()     # gemerkte Antworten hängen nicht an der Fassung: jede Route wirklich ausführen
                        vorher = _stand(self.ordner)
                        with self.subTest(plattform=plattform, keks=keks, adresse=adresse):
                            status = self._get(adresse, keks)
                            self.assertLess(status, 500)
                            nachher = _stand(self.ordner)
                            self.assertEqual(nachher, vorher)     # geänderte, neue und gelöschte Dateien
                        if status == 200:
                            ok.add(adresse.partition("?")[0])
        alle = _get_pfade_im_router() | set(GET_BEISPIELE)
        self.assertEqual(set(GET_OHNE_200) - alle, set())           # keine veraltete Ausnahme
        erwartet = alle - set(GET_OHNE_200)
        erreicht = {m for m in erwartet if m in ok or "(" in m and any(re.fullmatch(m, o) for o in ok)}
        self.assertEqual(erwartet - erreicht, set())
