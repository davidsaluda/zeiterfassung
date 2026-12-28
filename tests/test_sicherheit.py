# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Schutzfunktionen am laufenden Server (Prüfung 15.11.2026): fremde Seiten, Eingabegrenzen, Kopfzeilen, Fehlertexte, Routen je Bereich, /health;
dazu die gemeinsamen Grundlagen (MitDienstK2, MitDienstK3, AnmeldedienstBasis) und Werte der Teile. Seit 16.12.2026 nach Bereich geteilt:
test_sicherheit_anmeldedienst, _sync_dienst, _wiederherstellen, _export, _betrieb, _bau, _eingaben."""
import base64
import http.client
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
from datetime import date, datetime, timedelta, timezone

from routen import anschluesse
from daten import db as dbmod
import server
import buendel
from daten import papierkorb, sicherung
from kern import regeln, zutun
from unittest import mock
import io
import zipfile
import shutil
import socket
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.test_sicherheit“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "anmeldedienst"))
import anmeldedienst  # noqa: E402
from tests import apptext  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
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

    def test_tag_speichern_mit_altem_stand_gibt_409_ohne_interna(self):
        """Durchgang 10 (26.12.2026): PUT /api/tag mit „stand“ eines inzwischen geänderten Tages: 409, Kennung, neuer Stand, Text ohne Interna, nichts
        überschrieben; ein ungültiges Feld ist 400; ohne das Feld gilt der alte Weg."""
        tag = "2033-06-07"
        self.addCleanup(self.js, "PUT", "/api/tag", {"datum": tag})
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag, "ho": "4:00"})[0], 200)
        monat = lambda: next(z for z in self.js("GET", "/api/monat/2033/6")[1]["tage"] if z["datum"] == tag)   # noqa: E731
        alt = monat()["stand"]
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag, "ho": "5:00"})[0], 200)      # fremde Änderung
        s, antwort = self.js("PUT", "/api/tag", {"datum": tag, "ho": "7:00", "stand": alt})
        self.assertEqual((s, antwort["kennung"], antwort["stand"]), (409, "tag_geaendert", monat()["stand"]))
        for interna in ("Traceback", "sqlite", ".py"):
            self.assertNotIn(interna, antwort["fehler"])
        self.assertEqual(monat()["ist_min"], 300)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag, "ho": "7:00", "stand": ["x"]})[0], 400)
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": tag, "ho": "6:00"})[0], 200)

    def test_fehlende_tage_fuer_das_tagesblatt(self):
        """Fund 6 (16.12.2026): GET /api/zutun/fehlend liefert dem Tag-Blatt die fehlenden Tage aus zutun.fehlende_tage (ISO, ältester zuerst),
        nur lesend; der Browser rechnet sie nicht selbst. Hängt vom Datum ab, also nie aus dem Zwischenspeicher."""
        alt = (date.today() - timedelta(days=20)).isoformat()
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": alt, "ho": "8:00"})[0], 200)
        self.addCleanup(self.js, "PUT", "/api/tag", {"datum": alt})
        s, r = self.js("GET", "/api/zutun/fehlend")
        self.assertEqual(s, 200)
        self.assertEqual(r, {"tage": [d.isoformat() for d in zutun.fehlende_tage(self.db, date.today())]})
        self.assertTrue(r["tage"])                                             # 20 Tage zurück liegen sicher fehlende Arbeitstage
        self.assertIn("/api/zutun/fehlend", server.NICHT_MERKEN)
        self.assertNotEqual(self.js("POST", "/api/zutun/fehlend", {})[0], 200)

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
        self.assertIn('((window.monatDaten || {}).tage || []).find(x => x.datum === datum)', text)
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
            self.assertEqual(h["Content-Disposition"], 'attachment; filename="Zeiterfassung-Jahresrueckblick-2025.pdf"')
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
        self.assertIn('inhaltSetzen(baender() + reiterHuelle(html), nurBeiAenderung)', text)   # seit 16.12.2026 über inhaltSetzen (schreibt nur bei neuem HTML im Hintergrund)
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

    def test_monats_csv_feste_spalten_ohne_formel(self):
        """Feste Spalten der Monats-CSV (16.12.2026): auch ohne Hinweis stehen kappzeit und hinweis da, jede Zeile hat so viele Zellen wie der Kopf,
        und keine Zelle beginnt mit = + - @ (Notiz „=1+1“ an einem Werktag)."""
        self.db.tag_setzen(date(2043, 2, 3), 0, 480, "", "=1+1")
        s, _, roh = self.roh("GET", "/api/monat/2043/2.csv")
        self.assertEqual(s, 200)
        zeilen = [z.split(";") for z in roh.decode("utf-8-sig").split("\r\n") if z]
        self.assertEqual(zeilen[0][-2:], ["kappzeit", "hinweis"])
        self.assertTrue(all(len(z) == len(zeilen[0]) for z in zeilen))
        self.assertFalse([c for z in zeilen for c in z if c[:1] in ("=", "+", "-", "@")])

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
        """Fehlt anspruch, gilt der Wert des Jahres (eigener oder Regel), nie ein eingebauter. Nur null (seit 26.12.2026) heißt „wieder nach Regel“;
        alles andere, was keine Zahl ist, bleibt ein Fehler ohne interne Details und ändert nichts."""
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2092, "anspruch": 12})[0], 200)
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2092, "uebertrag": 1})[0], 200)
        self.assertEqual(self.db.jahr_einstellung(2092)["anspruch"], 12.0)
        for schlecht in ("", "nach Regel", False, [], {}, -1, 1e9, "NaN", "Infinity"):
            with self.subTest(anspruch=schlecht):
                s, d = self.js("PUT", "/api/urlaub", {"jahr": 2092, "anspruch": schlecht})
                self.assertEqual((s, "Traceback" in json.dumps(d)), (400, False))
                self.assertEqual(self.db.eigener_anspruch(2092), 12.0)
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):      # der Knopf ist ein Schreibzugriff wie jeder andere
            self.assertIn(self.js("PUT", "/api/urlaub", {"jahr": 2092, "anspruch": None}, kopf)[0], (403, 415))
        self.assertEqual(self.db.eigener_anspruch(2092), 12.0)
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2092, "anspruch": None})[0], 200)
        self.assertEqual((self.db.eigener_anspruch(2092), self.db.jahr_einstellung(2092)["uebertrag"]), (None, 1.0))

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

    def test_server_automatik_ab_werk_an_schalter_bleibt_beachtet(self):
        """Notfall 16.12.2026: Am Server (Docker) gleicht die eigene Ablage ab Werk von selbst ab, sobald der Sync eingerichtet ist (Passwort gesetzt;
        Entscheidung der Leitung). Ohne Passwort meldet GET /api/abgleich auto false, sonst schickte die Oberfläche beim Zurückkommen einen Sync,
        der mit 400 scheitert. Schaltet die Person über PUT /api/abgleich aus, bleibt es aus; ein Wert, der kein Wahrheitswert ist, ändert nichts."""
        from daten import sicherung, sync
        g = sicherung.geraet_lesen(self.ordner)
        sicherung.geraet_aendern(self.ordner, abgleich_auto=False, sync_auto_gewaehlt=False, schluessel="")    # wie ab Werk (andere Tests bedienen den Schalter)
        os.environ["HO_PLATTFORM"] = "server"
        try:
            self.assertFalse(sync.automatisch(sicherung.geraet_lesen(self.ordner)))
            self.assertFalse(json.loads(self.roh("GET", "/api/abgleich")[2])["auto"])
            sicherung.geraet_aendern(self.ordner, schluessel="k" * 44)                         # Sync eingerichtet
            self.assertTrue(sync.automatisch(sicherung.geraet_lesen(self.ordner)))
            self.assertEqual(self.roh("PUT", "/api/abgleich", json.dumps({"auto": "aus"}).encode())[0], 400)
            self.assertTrue(sync.automatisch(sicherung.geraet_lesen(self.ordner)))
            self.assertEqual(self.roh("PUT", "/api/abgleich", json.dumps({"auto": False}).encode())[0], 200)
            self.assertFalse(sync.automatisch(sicherung.geraet_lesen(self.ordner)))
        finally:
            os.environ.pop("HO_PLATTFORM", None)
            sicherung.geraet_aendern(self.ordner, abgleich_auto=False, sync_auto_gewaehlt=False, schluessel=g["schluessel"])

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

    def test_wiederherstellen_leere_datei_sagt_leer(self):
        """Eine leere Datei heißt „leer“, nicht „Keine Datei gewählt“ (deren Name stand ja daneben)."""
        for daten, meldung in (("", "Die Datei ist leer"), (None, "Keine Datei gewählt")):
            with self.subTest(daten=daten):
                s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
                self.assertEqual((400, meldung), (s, r["fehler"]))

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

    def test_wiederherstellen_leert_pause_merker_und_alte_funde(self):
        """Uhr-Sync 16.12.2026: POST /api/sicherung/wiederherstellen mit einer Sicherung, die Pause-Merker und verdrängte Uhren trägt: 200,
        beide sind danach weg (sie gehören zur alten Uhr und gingen sonst als neuester Stand an alle Geräte)."""
        import base64
        from daten import stempel
        self.db.meta_setzen(stempel.PAUSE_META, "08:30")
        self.db.meta_setzen(stempel.VERWORFEN_META, stempel.verworfen_text([{"art": "ho", "start": datetime(2033, 5, 2, 8, 10), "gemeldet": datetime(2033, 5, 2, 7, 0, tzinfo=timezone.utc)}]))
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        self.addCleanup(self.db.meta_loeschen, stempel.VERWORFEN_META)
        self.addCleanup(self.db.meta_loeschen, stempel.PAUSE_META)
        s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
        self.assertEqual(s, 200, r)
        self.assertIsNone(self.db.meta_lesen(stempel.PAUSE_META))
        self.assertIsNone(self.db.meta_lesen(stempel.VERWORFEN_META))

    def test_abgelehntes_wiederherstellen_fasst_den_bestand_nie_an(self):
        """Debug-Lauf 25.12.2026: Scheitert die Umstellung der eingespielten Datei, ist die Datenbank Byte für Byte die alte und im Ordner „sicherung“
        liegt kein Stand davor: Umgestellt wird die Wegwerf-Kopie, erst dann ersetzt sie den Bestand. Antwort 400 ohne Einzelheiten."""
        import base64
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        with open(self.db.pfad, "rb") as f:
            vorher = f.read()
        ordner = os.path.join(os.path.dirname(self.db.pfad), "sicherung")
        kopien = sorted(os.listdir(ordner)) if os.path.isdir(ordner) else []
        with mock.patch.object(dbmod.Db, "_neu_stempeln", side_effect=ValueError("geheim-marke")), \
                mock.patch.object(dbmod.Db, "_eingespielt_umstellen", side_effect=ValueError("geheim-marke")):
            s, r = self.js("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
        self.assertEqual(s, 400, r)
        self.assertNotIn("geheim-marke", json.dumps(r))
        with open(self.db.pfad, "rb") as f:
            self.assertEqual(f.read(), vorher)
        self.assertEqual(sorted(os.listdir(ordner)) if os.path.isdir(ordner) else [], kopien)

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
        self.assertIn("`Zeiterfassung-Homeoffice-Uebersicht-${s[1]}.pdf`", webtext.lesen("grundlage.js"))
        s, h, b = self.roh("GET", "/api/steuer/2026.pdf")
        self.assertIn('filename="Zeiterfassung-Homeoffice-Uebersicht-2026.pdf"', h["Content-Disposition"])
        s, h, b = self.roh("GET", "/api/monat/2026/3.pdf")
        self.assertIn('filename="Zeiterfassung-2026-03.pdf"', h["Content-Disposition"])

    def test_dateinamen_fest_und_einheitlich(self):
        """Abnahme 16.12.2026: Downloads schlagen einheitlich „Zeiterfassung-…“ vor, nur aus festen Teilen (Wort, Jahr, Datum), nie aus der Anfrage."""
        sicher = re.compile(r'^(attachment|inline); filename="Zeiterfassung-[A-Za-z0-9-]+\.(ics|csv|db|pdf|docx|xlsx)"$')
        for pfad in ("/api/kalender.ics", "/api/kalender/2026.ics", "/api/kalender.ics?arten=urlaub&ansehen=1", "/api/export.csv", "/api/sicherung",
                     "/api/monat/2026/3.pdf", "/api/monat/2026/3.xlsx", "/api/monatsnachweis/2026/3.pdf", "/api/monatsnachweis/2026/3/mit-zeiten.pdf",
                     "/api/monatsnachweis/2026/3.docx", "/api/jahr/2025.pdf", "/api/steuer/2026.pdf", "/api/steuer/2026.xlsx"):
            s, h, b = self.roh("GET", pfad)
            self.assertEqual(s, 200, pfad)
            self.assertRegex(h["Content-Disposition"], sicher)

    def test_pdf_name_wie_der_server(self):
        """pdfName (grundlage.js) schlägt im Speichern-Dialog denselben Namen vor wie der Server (Abnahme 16.12.2026, Nachbesserung 2)."""
        quelle = re.search(r"function pdfName\(url\) \{.*?\n\}\n", webtext.lesen("grundlage.js"), re.S)[0]
        for url in ("api/monatsnachweis/2026/3.pdf", "api/monatsnachweis/2026/3/mit-zeiten.pdf", "api/monat/2026/3.pdf", "api/jahr/2025.pdf", "api/steuer/2026.pdf"):
            lauf = subprocess.run(["node", "-e", quelle + f'console.log(pdfName("{url}"))'], capture_output=True, text=True, encoding="utf-8")
            s, h, b = self.roh("GET", "/" + url)
            self.assertEqual(f'attachment; filename="{lauf.stdout.strip()}"', h["Content-Disposition"], url)

    def test_nachweis_mit_zeiten_eigener_name(self):
        """Abnahme 16.12.2026 (Exporte): Monatsnachweis mit Beginn und Ende trägt „-mit-Zeiten“ im Namen, sonst überschreibt er die Fassung ohne Zeiten."""
        for endung in ("pdf", "docx"):
            s, h, b = self.roh("GET", f"/api/monatsnachweis/2026/3/mit-zeiten.{endung}")
            self.assertEqual(h["Content-Disposition"], f'attachment; filename="Zeiterfassung-Monatsnachweis-2026-03-mit-Zeiten.{endung}"')
            s, h, b = self.roh("GET", f"/api/monatsnachweis/2026/3.{endung}")
            self.assertEqual(h["Content-Disposition"], f'attachment; filename="Zeiterfassung-Monatsnachweis-2026-03.{endung}"')

    def test_meldung_ohne_verbindung_ist_verstaendlich(self):
        text = webtext.lesen("app.js")
        self.assertIn('const KEINE_VERBINDUNG = "Keine Verbindung zur App.', text)
        self.assertIn("const e = new Error(schreibt ? KEINE_VERBINDUNG : KEINE_VERBINDUNG_LADEN); e.ohneNetz = true; throw e; }", text)   # davor setzt Sofort-Sync seinen Merker zurück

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


BOESE_PROFILNAMEN = ("a<b", "a>b", "a\nb", "a\x00b", "a\x7fb", 'a"b', "x" * 200, "")
VERSCHACHTELT = "[" * 30000 + "]" * 30000                  # unter 64 KB: erreicht json.loads (RecursionError), nicht nur die L\u00e4ngengrenze
GUTES_PROFIL = '{"akzent": "", "farbe": "", "werte": {"ho_grenze": 70}}'
UNGUELTIGE_PROFILTEXTE = ("kein json", VERSCHACHTELT, '{"werte": {}, "akzent": "rot", "farbe": ""}', '{"werte": [], "akzent": "", "farbe": ""}',
                          json.dumps({"werte": {}, "akzent": "", "farbe": "", "x": "a" * 70000}))
INTERNES = ("Traceback", "Recursion", "sqlite", "Error", "File ")


class StrengeFormen(unittest.TestCase):
    """Eingaben nur in der Form, die die Meldung verspricht: Datum nur JJJJ-MM-TT (nicht 20260101 oder Wochendatum, nicht als Zahl),
    Adresse des eigenen Servers nur mit ASCII-Ziffern im Port und Port bis 65535."""

    def test_datum_nur_jjjj_mm_tt(self):
        from routen.eingabe import Fehler, _datum
        self.assertEqual(_datum("2026-01-01"), date(2026, 1, 1))
        for falsch in ("20260101", "2026-W01-1", 20260101, "2026-1-1", " 2026-01-01", "2026-01-01\n", "２０２６-０１-０１"):
            with self.subTest(falsch=falsch), self.assertRaises(Fehler):
                _datum(falsch)

    def test_server_adresse_port_ascii_und_im_bereich(self):
        from routen.ziele import ADRESSE
        for gut in ("https://server.example", "http://192.0.2.10:8099", "http://a.de:65535/"):
            with self.subTest(gut=gut):
                self.assertTrue(ADRESSE.fullmatch(gut))
        for falsch in ("http://a.de:８０", "http://a.de:65536", "http://a.de:99999", "http://a.de:0"):
            with self.subTest(falsch=falsch):
                self.assertFalse(ADRESSE.fullmatch(falsch))

    def test_server_adresse_ports_an_den_grenzen(self):
        """Ports 1, 50000, 59999, 60000, 64999 gelten, 65535 ist die Obergrenze, 65536 und 69999 nicht."""
        from routen.ziele import ADRESSE
        for port in (1, 50000, 59999, 60000, 64999, 65535):
            with self.subTest(port=port):
                self.assertTrue(ADRESSE.fullmatch(f"http://a.de:{port}"))
        for port in (65536, 69999, 100000):
            with self.subTest(port=port):
                self.assertFalse(ADRESSE.fullmatch(f"http://a.de:{port}"))

    def test_xlsx_zelle_nan_und_inf_ergeben_kein_ungueltiges_xml(self):
        """Nicht endliche Zahlen (nan, inf) werden leere Zellen, nie <v>nan</v>, das Excel als beschädigt meldet."""
        from ausgabe import xlsx
        import xml.dom.minidom
        for wert in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(wert=wert):
                z = xlsx._zelle(1, 0, wert, 0)
                self.assertNotIn("<v>", z)
                xml.dom.minidom.parseString(f"<r>{z}</r>")


if __name__ == "__main__":
    unittest.main()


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


# ---- Rumpf des Dienstes für Phase 2 (Runde 2.0, Leitung): Jahresprüfung und Zwischenspeicher für die neuen Schnittstellen. ----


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


# ---- Sicherheit der Ausgabe (Team K3, Runde 2.5): Monatsnachweis und sein Kopf, Übersicht als CSV/XLSX mit Startwerten und neuen Arten. ----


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


# ---- Sicherheitstests des Anmeldedienstes (Funde der Prüfung vom 19.11.2026): Einmal-Code nach Zurücksetzen und Wiederherstellen, ----

AD_RUNDEN = 1000                                           # schnelle Hashes nur im Test
AD_PROXY = "127.0.0.1"
AD_ADRESSE_A, AD_ADRESSE_B = "198.51.100.1", "198.51.100.2"   # Dokumentations-Adressen (RFC 5737)
AD_ERSATZ_APP = "import time\ntime.sleep(600)\n"           # Dienst einer Person, der nie antwortet: die Tests brauchen ihn nicht


def ad_passwort(benutzer: str) -> str:
    """Passwort einer Test-Person."""
    return f"Passwort-{benutzer}-123"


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
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_sitzungen, "ATTRAPPE", {**anmeldedienst.ATTRAPPE, "runden": AD_RUNDEN}))   # wie die Personen: volle Runden prüft AttrappeTest
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_betrieb, "START_WARTEN", 0))   # keine Unterprozesse: das Anlegen wartete sonst je Person 30 s auf einen Dienst, den es hier nie gibt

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


WURZEL_PROJEKT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WSL_FRIST = 300                                                  # Sekunden: Start von WSL und der eine Test darin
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


# ---- Sicherheit der Oberfläche Daten und Start (Team UI-Daten+Start, Runde 2.6): Koppeln ersetzt eine Verbindung zum eigenen Server nur nach ----

# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).


# ---- Sicherheit von „App prüfen“ (Team Abläufe, Runde 2.7; Phase 2: POST statt GET): POST /api/selbsttest nur von der eigenen Seite, ein Lauf
# zur Zeit, Fehler ohne Details. Als GET hätte eine fremde Seite ihn per <img> beliebig oft auslösen können (bis Phase 2 belegte jeder Lauf db.lock rund 1 s, heute nur Rechenzeit). ----

from daten import konfig  # noqa: E402


INTERNER_TEXT = r"C:\intern\geheim.py Zeile 7"


# ---- Quote-Ampel (A6, Team Quote): nur lesen, nie gemerkt (hängt von der Uhrzeit und der laufenden Uhr ab), keine internen Details. ----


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

    def _sicherungen(self, *stunden_je_tag):
        """Legt leere Tagessicherungen an, jede so viele Stunden alt wie angegeben."""
        ordner = os.path.join(self.ordner, "sicherung")
        os.makedirs(ordner, exist_ok=True)
        for tag, stunden in stunden_je_tag:
            pfad = os.path.join(ordner, f"zeiterfassung-{tag}.db")
            open(pfad, "wb").close()
            alt = time.time() - stunden * 3600
            os.utime(pfad, (alt, alt))

    def test_alter_der_juengsten_sicherung_in_ganzen_stunden(self):
        self.db.tag_setzen(date(2030, 1, 2), 0, 480, "", "")
        self._sicherungen(("2030-01-01", 50), ("2030-01-02", 5.5))
        d = json.loads(self._anfrage()[1])
        self.assertEqual(d["alter_nachtsicherung_stunden"], 5)

    def test_ohne_tage_zaehlt_alte_sicherung_nicht(self):
        """Live-Fund 17.12.2026: Ohne Tage schreibt die Nachtsicherung nichts (sichern_wenn_tage), die alte veraltete und der Container blieb unhealthy."""
        self._sicherungen(("2030-01-01", 385))
        d = json.loads(self._anfrage()[1])
        self.assertIsNone(d["alter_nachtsicherung_stunden"])
        self.assertTrue(anmeldedienst.gesund_urteil(d))

    def test_mit_tagen_und_alter_sicherung_ungesund(self):
        """Gegenprobe: Mit Tagen meldet eine Sicherung älter als 36 h weiter Alarm."""
        self.db.tag_setzen(date(2030, 1, 2), 0, 480, "", "")
        self._sicherungen(("2030-01-01", 40))
        d = json.loads(self._anfrage()[1])
        self.assertEqual(d["alter_nachtsicherung_stunden"], 40)
        self.assertFalse(anmeldedienst.gesund_urteil(d))

    def test_ohne_tage_und_leerer_ordner_gesund(self):
        os.makedirs(os.path.join(self.ordner, "sicherung"), exist_ok=True)
        d = json.loads(self._anfrage()[1])
        self.assertIsNone(d["alter_nachtsicherung_stunden"])
        self.assertTrue(anmeldedienst.gesund_urteil(d))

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



class NetzListeJedeMinute(unittest.TestCase):
    """server._sync_netz (Befund 3, 16.12.2026): Die Liste jede Minute geht nur an die eingetragene Adresse; ohne Adresse oder bei ruhender
    Anmeldung (sicherung.ANMELDUNG_RUHT) öffnet die Automatik keine Verbindung."""

    def setUp(self):
        """Gerät mit Passwort und eingeschalteter Automatik im Temp-Ordner, Desktop-Fassung."""
        self._runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.db = dbmod.Db(os.path.join(self.t, "zeiterfassung.db"))
        sicherung.passwort_setzen(self.t, "Sicher-Testpasswort-2034")
        sicherung.geraet_aendern(self.t, abgleich_auto=True)
        umgebung = mock.patch.dict(os.environ, HO_PLATTFORM="desktop")
        umgebung.start()
        self.addCleanup(umgebung.stop)

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her."""
        sicherung.RUNDEN = self._runden

    def durchgaenge(self, n=5):
        """n Durchgänge im Minutenabstand (über den Jahreswechsel). -> Zahl der geöffneten Verbindungen."""
        zustand, liste, t0 = (-1, None), None, datetime(2034, 12, 31, 23, 58)
        with mock.patch.object(sicherung, "_oeffnen", side_effect=OSError("kein Netz im Test")) as oeffnen:
            for m in range(n):
                zustand, liste = server._sync_netz(self.db, self.t, t0 + timedelta(minutes=m), zustand, liste)
        return oeffnen.call_count

    def test_ohne_adresse_keine_verbindung(self):
        self.assertEqual(self.durchgaenge(), 0)

    def test_ruhende_anmeldung_keine_verbindung(self):
        sicherung.geraet_aendern(self.t, ablage_adresse="https://server.test")
        sicherung.geraet_aendern(self.t, ablage_fehler=sicherung.ANMELDUNG_RUHT[0])
        self.assertEqual(sicherung.geraet_lesen(self.t)["ablage_fehler"], sicherung.ANMELDUNG_RUHT[0])
        self.assertEqual(self.durchgaenge(), 0)

    def test_nicht_erreichbar_nur_staffel(self):
        sicherung.geraet_aendern(self.t, ablage_adresse="https://server.test")
        self.assertEqual(self.durchgaenge(7), 3)                                     # Minute 0, 1, 6 (Staffel), nicht jede Minute


class Server3Pruefung(unittest.TestCase):
    """Prüfung Team server3 (20.12.2026): Einmal-Token, Herkunftsprüfung und Eingaben der Routen Ablage, Synchronisieren, Update, Desktop und Koppeln,
    jeweils am laufenden Dienst; Fehlertexte ohne interne Angaben."""

    def test_einmal_token_mit_riesiger_zeit_wird_abgelehnt(self):
        """Ein Einmal-Token mit übergroßer Zeitangabe (Hex, mehr als 308 Stellen) löste OverflowError aus (int zu groß für float): unbekannte Aufrufer
        bekamen 500 statt 403. Jetzt gilt er schlicht als ungültig."""
        from daten import einmal
        for zeit in ("f" * 400, "-" + "f" * 400, "9" * 5000):
            with self.subTest(stellen=len(zeit)):
                self.assertFalse(einmal.einmal_einloesen("geheim", f"{zeit}.a.b"))

    def test_einmal_token_mit_riesiger_zeit_gibt_403_nicht_500(self):
        """GET /?z=<riesige Zeit> an der Desktop-Fassung: 403 „Kein Zugang“ statt „Interner Fehler“, ohne Eintrag im Protokoll."""
        geheim = "cd" * 32
        with tempfile.TemporaryDirectory() as t, unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"):
            httpd, _ = server.erstellen(t, 0, "127.0.0.1", "", geheim)
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            try:
                c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
                c.request("GET", "/?z=" + "f" * 400 + ".a.b")
                r = c.getresponse()
                text = r.read().decode()
                c.close()
                self.assertEqual(r.status, 403)
                self.assertNotIn("Interner Fehler", text)
            finally:
                httpd.shutdown()
                httpd.server_close()

    def _roh(self, methode, pfad, body, kopf):
        """Schickt eine Anfrage an den Dienst dieser Klasse -> (Status, Text der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=body, headers=kopf)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_herkunft_same_site_und_origin_mit_fremdem_anschluss(self):
        """Schreibzugriffe: auch „same-site“ (ein anderes Programm auf demselben Rechner, anderer Port; Cookies kennen keine Ports) und eine Origin mit
        fremdem Port oder Namen werden abgelehnt (403); „same-origin“, „none“ und die eigene Origin kommen durch (hier an der Eingabeprüfung: 400)."""
        vorlage.server_klasse_starten(type(self))
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        json_kopf = {"Content-Type": "application/json"}
        for kopf in ({"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "cross-site", "Origin": f"http://127.0.0.1:{self.port}"},
                     {"Origin": f"http://127.0.0.1:{self.port + 1}"}, {"Origin": f"http://127.0.0.1:{self.port}.fremd.example"}, {"Origin": "null"}):
            with self.subTest(kopf=kopf):
                self.assertEqual(self._roh("PUT", "/api/tag", b"{}", {**json_kopf, **kopf})[0], 403)
        for kopf in ({"Sec-Fetch-Site": "same-origin"}, {"Sec-Fetch-Site": "none"}, {"Origin": f"http://127.0.0.1:{self.port}"}, {}):
            with self.subTest(kopf=kopf):
                self.assertEqual(self._roh("PUT", "/api/tag", b"{}", {**json_kopf, **kopf})[0], 400)

    def test_abgewiesener_import_laesst_die_eintraege_stehen(self):
        """Sammel-Import ohne Uhrzeit nimmt die alten Einträge eines Tages weg: nie von fremder Seite (403), nie, wenn ein anderer Tag abgelehnt ist (400)."""
        vorlage.server_klasse_starten(type(self))
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        kopf = {"Content-Type": "application/json"}
        block = {"art": "ho", "kommen": "07:13", "gehen": "10:13", "pause": ""}
        self.assertEqual(self._roh("PUT", "/api/tag", json.dumps({"datum": "2024-03-05", "art": "", "eintraege": [block]}).encode(), kopf)[0], 200)
        neu, kaputt = {"datum": "2024-03-05", "art": "", "ho": "3:00"}, {"datum": "2024-03-06", "art": "gibt es nicht"}
        for tage, zusatz, erwartet, bleibt in (([neu], {"Sec-Fetch-Site": "cross-site"}, 403, True), ([neu, kaputt], {}, 400, True), ([neu], {}, 200, False)):
            with self.subTest(erwartet=erwartet):
                self.assertEqual(self._roh("POST", "/api/tage", json.dumps({"tage": tage}).encode(), {**kopf, **zusatz})[0], erwartet)
                self.assertEqual("07:13" in self._roh("GET", "/api/woche/2024/10", None, {})[1], bleibt)

    def test_ablage_mit_kaputten_dateien_ohne_internes(self):
        """Server: Ablage und Koppeln mit Dateien, die nur wie die App beginnen, mit kaputtem Base64, falschen Typen und übergroßen Zeitangaben
        ergeben 4xx mit festem Text, nie 500 und nie Angaben wie Traceback, Error, Pfade."""
        vorlage.server_als_plattform_starten(self)
        self.addCleanup(self.umgebung.stop)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        name = "abgleich-0123456789abcdef.zsich"
        kopf = {"Content-Type": "application/json"}
        kaputt = base64.b64encode(sicherung.KENNUNG + b"\x02" * 80).decode()
        for methode, pfad, body in (
                ("PUT", f"/api/ablage/{name}", {"daten": kaputt}), ("PUT", f"/api/ablage/{name}", {"daten": ["x"]}), ("PUT", f"/api/ablage/{name}", {"daten": "%%%"}),
                ("PUT", f"/api/ablage/{name}", {"daten": kaputt, "nachweis": 5}), ("DELETE", f"/api/ablage/{name}", {"nachweis": ["x"]}),
                ("GET", f"/api/ablage/{name}?zufall={'f' * 17}-{'a' * 16}-{'b' * 32}&nachweis=ab", None), ("GET", "/api/ablage/warten?seit=" + "9" * 400, None),
                ("GET", "/api/ablage/warten?seit=%", None), ("PUT", "/api/ablage/koppeln", {"daten": kaputt}), ("GET", "/api/ablage/koppeln?zufall=x", None)):
            with self.subTest(methode=methode, pfad=pfad[:50]):
                status, text = self._roh(methode, pfad, json.dumps(body).encode() if body is not None else None, kopf)
                self.assertIn(status, (400, 403, 404), text)
                for wort in INTERNES + ("\\\\", "/tmp"):
                    self.assertNotIn(wort, text)
