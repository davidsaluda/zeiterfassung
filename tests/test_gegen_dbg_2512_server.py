# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche in Routen, Import, Export und Anmeldedienst (25.12.2026): gleichzeitige und wiederholte Anfragen, abgebrochener
Upload, Sammel-Import mit ungewöhnlicher Kodierung, Exporte über Jahreswechsel, Schaltjahr und Elternzeit, Sitzungsende während des Speicherns.
Nur lokale Prüfstände mit leerer Datenbank."""
import csv
import http.client
import io
import json
import socket
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from unittest import mock

from daten import konfig
from tests import test_sicherheit, testhilfen, vorlage

GLEICHZEITIG = 12                                            # Anfragen zugleich
MARKE = "GEHEIM<b>4711"                                      # steht in jeder falschen Eingabe und darf in keiner Meldung wiederkommen
INTERN = ("Traceback", "File \"", "sqlite", ".py", "Exception")
FRIST_S = 10
KEIN_JSON_OBJEKT = (b"null", b"[]", b"7", b'"text"')
IMPORT_MAX = 20000                                           # Tage je Sammel-Import (Meldung der Route)

# Schreibende Routen mit gültigem Körper; die Tests ersetzen je ein Feld
SCHREIBEND = (
    ("PUT", "/api/tag", {"datum": "2027-03-01", "art": "", "ho": "8:00", "dst": "", "attest": "", "befreit": ""}),
    ("PUT", "/api/tag", {"datum": "2027-03-01", "art": "", "kommen": "08:00", "gehen": "16:00", "pause": "0:30", "ort": "ho"}),
    ("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": ""}),
    ("POST", "/api/planung", {"art": "urlaub", "von": "2027-03-01", "bis": "2027-03-02", "angespart": 0}),
    ("POST", "/api/krank", {"von": "2027-03-01", "bis": "2027-03-02", "attest": ""}),
    ("PUT", "/api/gleitzeit", {"stand": "1:00", "datum": "2026-12-01"}),
    ("PUT", "/api/freizeit", {"stand": "1:00", "datum": "2026-12-01"}),
    ("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "uebertrag": 0, "eigene_frei": [], "konten": []}),
    ("POST", "/api/abschnitt", {"von": "2027-01-01", "bis": "2027-06-30", "art": "normal", "arbeitstage": "Mo", "wochenstunden": 8}),
    ("PUT", "/api/startwerte", {"ab": "2026-02-02", "ho": "1:00", "dst": "1:00", "urlaub": 0, "gleitzeit": "0:00"}),
    ("PUT", "/api/kappung/2026", {"uebernahme": "5:00"}),
    ("PUT", "/api/buero", {"zeitraum": "jahr", "rate": 2}),
    ("POST", "/api/zutun/ausblenden", {"id": "x", "art": "spaeter"}),
    ("POST", "/api/rueckgaengig", {"id": "x"}),
    ("POST", "/api/papierkorb/wiederherstellen", {"id": 1}),
    ("POST", "/api/papierkorb/loeschen", {"id": 1}),
    ("POST", "/api/pruefen/ignorieren", {"schluessel": "x", "ignorieren": True}),
    ("PUT", "/api/konfig", {"werte": {}, "modus": "ab_heute", "ab": ""}),
    ("POST", "/api/sicherung/wiederherstellen", {"pruefen": True, "daten": "", "datei": ""}),
)
LESEND_FALSCH = (
    f"/api/suche?von={MARKE}&bis=2027-01-01", f"/api/suche?von=2027-01-01&bis=2027-01-02&art={MARKE}",
    f"/api/suche?von=2027-01-01&bis=2027-01-02&{MARKE}=1", f"/api/kalender.ics?arten={MARKE}",
    f"/api/monatsnachweis/2027/1.pdf?datum={MARKE}", f"/api/gleitzeit/verlauf?von={MARKE}&bis=2027-01-01", f"/api/startwerte?ab={MARKE}")


class MitDienst(unittest.TestCase):
    """Grundlage: je Test ein eigener Dienst mit leerer Datenbank."""

    def setUp(self):
        """Dienst im Temp-Ordner starten."""
        vorlage.server_starten(self)

    def js(self, methode, pfad, daten=None, kopf=None) -> tuple:
        """Anfrage mit JSON-Kopf; Rückgabe (Status, Antwort als Objekt)."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten, kopf, timeout=FRIST_S)

    def gut(self, methode, pfad, daten=None) -> dict:
        """Wie js, erwartet 200 und gibt nur die Antwort zurück."""
        status, antwort = self.js(methode, pfad, daten)
        self.assertEqual(status, 200, antwort)
        return antwort

    def roh(self, methode, pfad, koerper=None, kopf=None) -> tuple:
        """Anfrage mit Bytes als Körper; Rückgabe (Status, Körper als Bytes)."""
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=FRIST_S)
        try:
            v.request(methode, pfad, koerper, testhilfen.JSON_KOPF if kopf is None else kopf)
            r = v.getresponse()
            return r.status, r.read()
        finally:
            v.close()

    def csv_zeilen(self, pfad) -> list:
        """CSV-Export als Liste von Wörterbüchern (Kopfzeile als Schlüssel)."""
        status, daten = self.roh("GET", pfad)
        self.assertEqual(status, 200)
        return list(csv.DictReader(io.StringIO(daten.decode("utf-8-sig"), newline=""), delimiter=";"))

    def termine(self, pfad) -> list:
        """Kalender-Export als Liste (Beginn, Ende, Titel)."""
        status, daten = self.roh("GET", pfad)
        self.assertEqual(status, 200)
        aus = []
        for block in daten.decode("utf-8").split("BEGIN:VEVENT\r\n")[1:]:
            felder = dict(z.split(":", 1) for z in block.split("\r\n") if ":" in z)
            aus.append((felder["DTSTART;VALUE=DATE"], felder["DTEND;VALUE=DATE"], felder["SUMMARY"]))
        return aus

    def tage(self) -> dict:
        """{iso: Tag} aller gespeicherten Tage."""
        return {t.datum.isoformat(): t for t in self.db.tage_alle()}

    def zugleich(self, *anfragen) -> list:
        """Schickt alle Anfragen (Methode, Pfad, Körper) gleichzeitig; Rückgabe: Liste (Status, Antwort) in ihrer Reihenfolge."""
        start = threading.Barrier(len(anfragen))

        def senden(anfrage):
            """Wartet auf alle und sendet dann."""
            start.wait(FRIST_S)
            return self.js(*anfrage)
        with ThreadPoolExecutor(len(anfragen)) as faeden:
            return list(faeden.map(senden, anfragen))


class Gleichzeitig(MitDienst):
    """Prüfen und Speichern gehören zusammen, auch wenn viele Anfragen zugleich kommen."""

    def test_kommen_gelingt_genau_einmal(self):
        antworten = self.zugleich(*[("POST", "/api/stempel", {"aktion": "start", "art": "ho"})] * GLEICHZEITIG)
        self.assertEqual(sorted(s for s, _ in antworten), [200] + [400] * (GLEICHZEITIG - 1))
        self.assertTrue(self.gut("GET", "/api/stempel")["laeuft"])

    def test_kind_krank_haelt_das_jahreslimit(self):
        grenze = konfig.fuer("2027-03-01")["kind_krank_max"]
        werktage = [d for d in (date(2027, 3, 1) + timedelta(i) for i in range(60)) if d.weekday() < 5 and d < date(2027, 3, 25)]
        self.assertGreater(len(werktage), grenze)
        antworten = self.zugleich(*[("PUT", "/api/tag", {"datum": d.isoformat(), "art": "kind_krank"}) for d in werktage])
        self.assertEqual(sum(s == 200 for s, _ in antworten), grenze)
        self.assertEqual(len(self.tage()), grenze)

    def test_rueckgaengig_und_papierkorb_nur_einmal(self):
        self.gut("PUT", "/api/tag", {"datum": "2027-03-01", "art": "", "ho": "8:00"})
        kennung = self.gut("PUT", "/api/tag", {"datum": "2027-03-01", "art": "", "ho": ""})["rueckgaengig"]["id"]
        antworten = self.zugleich(*[("POST", "/api/rueckgaengig", {"id": kennung})] * GLEICHZEITIG)
        self.assertEqual(sorted(s for s, _ in antworten), [200] + [410] * (GLEICHZEITIG - 1))
        self.assertEqual(self.tage()["2027-03-01"].ho, 480)

    def test_lesen_waehrend_des_schreibens_liefert_nie_alten_stand_danach(self):
        """Gemerkte Antworten (server.antworten): Nach jeder bestätigten Änderung zeigt der Export sie, auch wenn andere Anfragen ihn zugleich lesen."""
        for stunde in range(1, 9):
            anfragen = [("GET", "/api/export.json", None)] * 6 + [("PUT", "/api/tag", {"datum": "2027-03-01", "art": "", "ho": f"{stunde}:00"})]
            self.assertEqual({s for s, _ in self.zugleich(*anfragen)}, {200})
            self.assertEqual(self.gut("GET", "/api/export.json")["tage"][0]["ho_minuten"], stunde * 60)


class NachAbbruch(MitDienst):
    """Abgebrochene und wiederholte Anfragen: nichts halb gespeichert, nichts doppelt."""

    def test_halber_upload_speichert_nichts_und_die_wiederholung_gelingt(self):
        koerper = json.dumps({"datum": "2027-03-01", "art": "", "ho": "8:00"}).encode()
        kopf = f"PUT /api/tag HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: {len(koerper) + 1}\r\n\r\n"
        with socket.create_connection(("127.0.0.1", self.port), timeout=FRIST_S) as s:
            s.sendall(kopf.encode() + koerper)               # der Körper ist gültiges JSON, aber ein Byte fehlt
            s.shutdown(socket.SHUT_WR)
            self.assertEqual(s.recv(1), b"")
        self.assertEqual(self.tage(), {})
        self.gut("PUT", "/api/tag", json.loads(koerper))
        self.assertEqual(self.tage()["2027-03-01"].ho, 480)

    def test_planung_zweimal_traegt_nichts_doppelt_ein(self):
        plan = {"art": "urlaub", "von": "2027-12-23", "bis": "2028-01-10"}
        erste, zweite = self.gut("POST", "/api/planung", plan), self.gut("POST", "/api/planung", plan)
        self.assertEqual((erste["eingetragen"], zweite["eingetragen"]), (10, 0))     # ohne 24., 31.12., 1. und 6.1. sowie Wochenenden
        self.assertIsNone(zweite["rueckgaengig"])
        self.assertEqual(len(self.tage()), 10)

    def test_gehen_zweimal_bucht_einmal(self):
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        self.gut("POST", "/api/stempel", {"aktion": "stop"})
        vorher = self.tage()
        status, antwort = self.js("POST", "/api/stempel", {"aktion": "stop"})
        self.assertEqual((status, antwort), (400, {"fehler": "Es läuft keine Zeit"}))
        self.assertEqual(self.tage(), vorher)

    def test_tag_zweimal_geleert_liegt_einmal_im_papierkorb(self):
        self.gut("PUT", "/api/tag", {"datum": "2028-02-29", "art": "", "ho": "4:00", "notiz": "Schalttag"})
        for _ in range(2):
            self.gut("PUT", "/api/tag", {"datum": "2028-02-29", "art": "", "ho": "", "notiz": ""})
        korb = self.gut("GET", "/api/papierkorb")["eintraege"]
        self.assertEqual([(e["datum"], e["ho"], e["notiz"]) for e in korb], [("2028-02-29", 240, "Schalttag")])
        stati = [self.js("POST", "/api/papierkorb/wiederherstellen", {"id": korb[0]["id"]})[0] for _ in range(2)]
        self.assertEqual(stati, [200, 404])
        self.assertEqual(self.tage()["2028-02-29"].ho, 240)


class SammelImport(MitDienst):
    """POST /api/tage mit ungewöhnlichen Körpern und Tagen an den Grenzen."""

    def test_bom_utf16_und_leerzeilen(self):
        text = json.dumps({"tage": [{"datum": "2027-01-04", "art": "", "ho": "4:00", "notiz": "Büro"}]}, ensure_ascii=False)
        for name, koerper in (("bom", text.encode("utf-8-sig")), ("utf16", text.encode("utf-16")), ("leerzeilen", b"\r\n\n" + text.encode() + b"\n\r\n")):
            with self.subTest(name):
                status, antwort = self.roh("POST", "/api/tage", koerper)
                self.assertEqual((status, json.loads(antwort)), (200, {"ok": True, "tage": 1}))
                self.assertEqual(self.tage()["2027-01-04"].notiz, "Büro")

    def test_windows_1252_ist_ein_eingabefehler(self):
        status, antwort = self.roh("POST", "/api/tage", '{"tage":[{"datum":"2027-01-04","notiz":"Büro"}]}'.encode("cp1252"))
        self.assertEqual((status, json.loads(antwort)), (400, {"fehler": "Ungültiges JSON"}))
        self.assertEqual(self.tage(), {})

    def test_kein_objekt(self):
        for koerper in KEIN_JSON_OBJEKT:
            with self.subTest(koerper):
                self.assertEqual(self.roh("POST", "/api/tage", koerper)[0], 400)

    def test_zahl_der_gespeicherten_tage_stimmt_auch_bei_doppeltem_datum(self):
        """Steht ein Datum zweimal in der Liste, bleibt ein Tag; die Antwort darf nicht zwei gespeicherte Tage melden."""
        status, antwort = self.js("POST", "/api/tage", {"tage": [{"datum": "2027-01-04", "art": "", "ho": "8:00"}, {"datum": "2027-01-04", "art": "", "ho": "2:00"}]})
        if status == 200:
            self.assertEqual(antwort["tage"], len(self.tage()))
        else:
            self.assertEqual((status, self.tage()), (400, {}))

    def test_ein_falscher_tag_verwirft_alle(self):
        gut = [{"datum": "2027-12-30", "art": "", "ho": "8:00"}, {"datum": "2028-02-29", "art": "", "ho": "4:00"}]
        for name, falsch in (("kein schaltjahr", {"datum": "2027-02-29", "art": "", "ho": "1:00"}), ("bom im datum", {"datum": "\ufeff2027-01-04", "art": ""}),
                             ("komma statt hh:mm", {"datum": "2027-01-04", "art": "", "ho": "8,5"}), ("mitternacht leer", {"datum": "2027-01-04", "art": "", "kommen": "00:00", "gehen": "00:00"}),
                             ("feiertag", {"datum": "2028-01-06", "art": "urlaub"})):
            with self.subTest(name):
                status, antwort = self.js("POST", "/api/tage", {"tage": [*gut, falsch]})
                self.assertEqual((status, antwort["anzahl_abgelehnt"], antwort["abgelehnt"][0]["nr"]), (400, 1, 2))
                self.assertEqual(self.tage(), {})

    def test_obergrenze(self):
        self.assertEqual(self.js("POST", "/api/tage", {"tage": [{}] * (IMPORT_MAX + 1)})[0], 400)
        self.assertEqual(self.gut("POST", "/api/tage", {"tage": []}), {"ok": True, "tage": 0})


class Export(MitDienst):
    """CSV und Kalender über Jahreswechsel, Schaltjahr, Elternzeit und in leeren Zeiträumen."""

    def test_urlaub_ueber_den_jahreswechsel(self):
        self.gut("POST", "/api/planung", {"art": "urlaub", "von": "2027-12-23", "bis": "2028-01-10"})
        self.assertEqual(self.termine("/api/kalender.ics"), [("20271223", "20280111", "Erholungsurlaub")])
        self.assertEqual(self.termine("/api/kalender/2027.ics"), [("20271223", "20271231", "Erholungsurlaub")])     # letzter Urlaubstag 30.12.
        self.assertEqual(self.termine("/api/kalender/2028.ics"), [("20280103", "20280111", "Erholungsurlaub")])
        self.assertEqual(self.termine("/api/planung/2027-12-23_2028-01-10.ics"), [("20271223", "20280111", "Erholungsurlaub")])

    def test_schaltmonat_und_mitternacht_in_der_csv(self):
        self.gut("POST", "/api/tage", {"tage": [{"datum": "2028-02-28", "art": "", "kommen": "18:00", "gehen": "24:00", "ort": "dst"},
                                                {"datum": "2028-02-29", "art": "", "ho": "3:20", "notiz": '=1+1;"x"\nzwei'}]})
        monat = {z["datum"]: z for z in self.csv_zeilen("/api/monat/2028/2.csv")}
        self.assertEqual(len(monat), 29)
        self.assertEqual((monat["2028-02-28"]["buero"], monat["2028-02-28"]["gehen"], monat["2028-02-28"]["kappzeit"]), ("02:00", "24:00", "04:00"))
        self.assertEqual((monat["2028-02-29"]["ho"], monat["2028-02-29"]["notiz"]), ("03:20", '\'=1+1;"x" zwei'))
        self.assertEqual([z["datum"] for z in self.csv_zeilen("/api/export.csv")], ["2028-02-28", "2028-02-29"])

    def test_bloecke_ergeben_in_der_csv_die_monatssumme(self):
        bloecke = [{"art": "ho", "kommen": "06:00", "gehen": "10:00", "pause": ""}, {"art": "dst", "kommen": "11:00", "gehen": "15:30", "pause": "0:10"}]
        self.gut("PUT", "/api/tag", {"datum": "2027-12-30", "art": "", "eintraege": bloecke})
        zeilen = [z for z in self.csv_zeilen("/api/monat/2027/12.csv") if z["ho"] or z["buero"]]
        self.assertEqual([(z["datum"], z["ho"], z["buero"], z["notiz"]) for z in zeilen], [("2027-12-30", "04:00", "", ""), ("", "", "04:20", "Summe 08:20")])

    def test_elternzeit_ohne_stunden(self):
        self.gut("PUT", "/api/tag", {"datum": "2027-05-03", "art": "urlaub"})
        self.gut("PUT", "/api/tag", {"datum": "2027-07-01", "art": "urlaub"})
        self.gut("POST", "/api/abschnitt", {"von": "2027-05-01", "bis": "2027-06-30", "art": "elternzeit", "arbeitstage": "", "wochenstunden": 0})
        self.assertEqual(self.termine("/api/kalender/2027.ics"), [("20270701", "20270702", "Erholungsurlaub")])     # in der Elternzeit zählt er nicht
        mai = self.csv_zeilen("/api/monat/2027/5.csv")
        self.assertEqual({z["arbeitstag"] for z in mai}, {"nein"})
        self.assertIn("Zählt nicht", next(z["hinweis"] for z in mai if z["datum"] == "2027-05-03"))
        self.assertEqual(self.js("PUT", "/api/tag", {"datum": "2027-05-04", "art": "urlaub"})[0], 400)

    def test_teilzeit_nur_gewaehlte_tage(self):
        self.gut("POST", "/api/abschnitt", {"von": "2027-06-01", "bis": "2027-06-30", "art": "normal", "arbeitstage": "Mo,Mi",
                                            "stunden_je_tag": {"Mo": "6:30", "Mi": "4"}})
        soll = {(z["wochentag"], z["soll"]) for z in self.csv_zeilen("/api/monat/2027/6.csv") if z["arbeitstag"] == "ja"}
        self.assertEqual(soll, {("Mo", "06:30"), ("Mi", "04:00")})

    def test_leere_zeitraeume(self):
        self.assertEqual(self.gut("GET", "/api/zeitraeume"), {"monate": []})
        self.assertEqual(self.csv_zeilen("/api/export.csv"), [])
        self.assertEqual(self.termine("/api/kalender/2028.ics"), [])
        for pfad, anfang in (("/api/monat/2028/2.pdf", b"%PDF"), ("/api/monat/2028/2.xlsx", b"PK"), ("/api/jahr/1970.pdf", b"%PDF"), ("/api/steuer/2200.xlsx", b"PK"),
                             ("/api/monatsnachweis/2200/12.docx", b"PK"), ("/api/monatsnachweis/1970/1/mit-zeiten.pdf", b"%PDF")):
            with self.subTest(pfad):
                status, daten = self.roh("GET", pfad)
                self.assertEqual((status, daten[:len(anfang)]), (200, anfang))


class Schutz(MitDienst):
    """JSON-Kopf, Herkunft und Meldungen ohne Echo für die schreibenden Routen."""

    def test_ohne_json_kopf_und_von_fremder_seite(self):
        for methode, pfad, daten in SCHREIBEND:
            koerper = json.dumps(daten).encode()
            for status, kopf in ((415, {"Content-Type": "text/plain"}), (415, {}), (403, {**testhilfen.JSON_KOPF, "Origin": "http://fremd.example"}),
                                 (403, {**testhilfen.JSON_KOPF, "Origin": "null"}), (403, {**testhilfen.JSON_KOPF, "Sec-Fetch-Site": "cross-site"})):
                with self.subTest(pfad=pfad, kopf=kopf):
                    self.assertEqual(self.roh(methode, pfad, koerper, kopf)[0], status)
        self.assertEqual((self.tage(), self.db.stempel_lesen(), self.db.abschnitte()), ({}, None, []))

    def test_falsche_felder_ohne_echo_und_ohne_interne_details(self):
        for methode, pfad, daten in SCHREIBEND:
            for feld in daten:
                for wert in (MARKE, [MARKE], {MARKE: MARKE}):
                    with self.subTest(pfad=pfad, feld=feld, form=type(wert).__name__):
                        status, antwort = self.js(methode, pfad, {**daten, feld: wert})
                        self.assertIn(status, (400, 404, 409), antwort)
                        text = json.dumps(antwort, ensure_ascii=False)
                        self.assertFalse([x for x in (MARKE, *INTERN) if x in text], text)

    def test_falsche_abfragen_ohne_echo(self):
        for pfad in LESEND_FALSCH:
            with self.subTest(pfad):
                status, antwort = self.js("GET", pfad)
                self.assertEqual(status, 400)
                self.assertNotIn("GEHEIM", json.dumps(antwort))


class SitzungWaehrendDesSpeicherns(test_sicherheit.AnmeldedienstBasis):
    """Anmeldedienst: Endet die Sitzung, während die App speichert, kommt eine 401 für die App, und nichts geht an den Dienst der Person."""

    def setUp(self):
        """Eine angemeldete Person."""
        super().setUp()
        self.starten("anna")
        self.sitzung = self.anmelden("anna", test_sicherheit.ad_passwort("anna"))[1]
        self.weiter = self.enterContext(mock.patch.object(test_sicherheit.anmeldedienst.Handler, "_weiterleiten", autospec=True))

    def test_ende_waehrend_der_koerper_noch_kommt(self):
        koerper = b'{"datum":"2027-03-01","art":"","ho":"8:00"}'
        kopf = (f"PUT /api/tag HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nCookie: {test_sicherheit.anmeldedienst.SITZUNG_COOKIE}={self.sitzung}\r\n"
                f"Content-Length: {len(koerper)}\r\nConnection: close\r\n\r\n")
        geprueft = threading.Event()
        echt = self.pf.sitzung_person

        def sitzung_person(wert):
            """Wie das Original; meldet die erste Prüfung, damit der Test erst danach abmeldet."""
            person = echt(wert)
            geprueft.set()
            return person
        with mock.patch.object(self.pf, "sitzung_person", sitzung_person), socket.create_connection(("127.0.0.1", self.port), timeout=FRIST_S) as s:
            s.sendall(kopf.encode() + koerper[:10])
            self.assertTrue(geprueft.wait(FRIST_S))
            self.pf.sitzung_beenden(self.sitzung)
            s.sendall(koerper[10:])
            antwort = b""
            while stueck := s.recv(65536):
                antwort += stueck
        self.assertIn(b" 401 ", antwort.split(b"\r\n", 1)[0])
        self.assertIn(b"x-zeiterfassung-anmeldedienst: anmeldung", antwort.lower())
        self.assertIn("fehler", json.loads(antwort.split(b"\r\n\r\n", 1)[1]))
        self.weiter.assert_not_called()

    def test_abgelaufene_sitzung_speichert_nicht(self):
        dauer = test_sicherheit.anmeldedienst.anmelde_sitzungen.SITZUNG_DAUER
        spaeter = time.time() + dauer + 1
        with mock.patch.object(test_sicherheit.anmeldedienst.anmelde_sitzungen.time, "time", return_value=spaeter):
            status, kopf, koerper = self.anfrage("PUT", "/api/tag", {"datum": "2027-03-01"}, sitzung=self.sitzung)
        self.assertEqual((status, kopf["x-zeiterfassung-anmeldedienst"]), (401, "anmeldung"))
        self.assertIn("application/json", kopf["content-type"])
        self.assertNotIn(self.sitzung.encode(), koerper)
        self.weiter.assert_not_called()

    def test_fremde_seite_meldet_niemanden_ab(self):
        status, _, _ = self.anfrage("POST", "/abmelden", {}, {"Origin": "http://fremd.example"}, self.sitzung)
        self.assertEqual(status, 403)
        self.assertIsNotNone(self.pf.sitzung_person(self.sitzung))


class SperreAnDerGrenze(unittest.TestCase):
    """Fristen der Anmeldesperre auf die Sekunde: ab dem fünften Versuch, verdoppelt bis höchstens, nach der Vergessensfrist von vorn."""

    def setUp(self):
        """Sperre mit fester Uhr."""
        self.jetzt = 1000.0
        self.sperre = test_sicherheit.anmeldedienst.anmelde_sitzungen.Sperre()
        self.sperre.uhr = lambda: self.jetzt

    def versuche(self, anzahl: int) -> None:
        """Zählt anzahl Fehlversuche."""
        for _ in range(anzahl):
            self.sperre.fehlversuch("a")

    def test_grenze_und_ende(self):
        self.versuche(self.sperre.grenze - 1)
        self.assertFalse(self.sperre.gesperrt("a"))
        self.versuche(1)
        self.jetzt += self.sperre.basis - 0.001
        self.assertTrue(self.sperre.gesperrt("a"))
        self.jetzt += 0.001
        self.assertFalse(self.sperre.gesperrt("a"))
        self.versuche(1)
        self.assertEqual(self.sperre.gesperrt_bis("a") - self.jetzt, 2 * self.sperre.basis)

    def test_hoechstdauer_und_vergessen(self):
        self.versuche(60)
        self.assertEqual(self.sperre.gesperrt_bis("a") - self.jetzt, self.sperre.hoechstens)
        self.jetzt += self.sperre.vergessen + 1
        self.versuche(1)
        self.assertFalse(self.sperre.gesperrt("a"))


if __name__ == "__main__":
    unittest.main()
