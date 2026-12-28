# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit der Eingaben und Routen (aus tests/test_sicherheit.py geteilt, 16.12.2026): Grenzen und Prüfungen je Feld, neue Routen, Selbst-Update, Jahreswechsel, Suche, Papierkorb, Daten prüfen, Ampel, Meldungen ohne Interna, maskierte Werte, GET ändert nichts."""
import contextlib
import base64
import hashlib
import http.client
import io
import json
import os
import tempfile
import threading
import time
import re
import sqlite3
import sys
import unittest
import unittest.mock
from datetime import date, datetime, timedelta, timezone
from daten import db as dbmod
import server
import buendel
from daten import papierkorb, sicherung
from kern import regeln, zutun
from unittest import mock
from routen import routen_urlaub
import shutil
import pruefdaten
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
from test_sicherheit import INTERN, INTERNER_TEXT, INTERNES, MitDienstK2, MitDienstK3, WURZEL_PROJEKT  # noqa: E402  (Grundlagen und gemeinsame Werte, ohne eigene Tests)
from test_ui_abwesenheit import node  # noqa: E402
from test_ui_zeit import MIT_TAGBLATT  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests import vorlage  # noqa: E402
from daten import konfig  # noqa: E402
from routen.routen_oberflaeche import SELBSTTEST_LAEUFT  # noqa: E402
from tests import testhilfen  # noqa: E402


class RegelnBeiSpeicherfehler(unittest.TestCase):
    """Dauer-Debug 25.12.2026: Scheitert das Schreiben der Regeln (Speicher voll), meldet der Dienst 503 und rechnet mit den alten Regeln
    weiter. Vorher galten die neuen bis zum nächsten Start, obwohl sie nicht gespeichert waren."""

    def setUp(self):
        """Eigener Dienst mit einer zweiten Regel-Version ab 2031."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(server.konfig.zuruecksetzen)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.assertEqual(self.js("PUT", "/api/konfig", {"werte": {"wochenstunden": 30}, "modus": "ab_datum", "ab": "2031-01-01"})[0], 200)

    def js(self, methode, pfad, daten=None):
        """Anfrage mit JSON -> (Status, Antwort)."""
        return testhilfen.json_anfrage(self.port, methode, pfad, daten, timeout=10)

    def test_alte_regeln_gelten_weiter(self):
        """Ändern und Löschen einer Version: 503, danach dieselben Regeln im Speicher und in der Antwort; ein neuer Versuch gelingt."""
        vorher, echt = json.dumps(konfig.VERSIONEN), self.db.meta_setzen

        def voll(schluessel, *args, **kw):
            """Nur das Schreiben der Regeln scheitert."""
            if schluessel == "konfig":
                raise sqlite3.OperationalError("database or disk is full")
            return echt(schluessel, *args, **kw)
        aendern = {"werte": {"wochenstunden": 20}, "modus": "rueckwirkend"}
        for methode, pfad, daten in (("PUT", "/api/konfig", aendern), ("DELETE", "/api/konfig/2031-01-01", None)):
            with self.subTest(methode):
                antwort = self.js("GET", "/api/konfig")
                with mock.patch.object(self.db, "meta_setzen", voll), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(self.js(methode, pfad, daten)[0], 503)
                self.assertEqual(json.dumps(konfig.VERSIONEN), vorher)
                self.assertEqual(self.js("GET", "/api/konfig"), antwort)
        self.assertEqual(self.js("DELETE", "/api/konfig/2031-01-01")[0], 200)
        self.assertEqual(len(konfig.VERSIONEN), 1)
        self.assertEqual(len(json.loads(self.db.meta_lesen("konfig"))["versionen"]), 1)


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


INTERN_SELBSTTEST = ("Traceback", "File \"", "Error", "sqlite", ".py", "geheim-intern")      # Spuren interner Details in einer Meldung


class SelbsttestSicherheit(unittest.TestCase):
    """POST /api/selbsttest: Schreibzugriff mit JSON-Kopf von der eigenen Seite, nur ein Lauf gleichzeitig, Fehler ohne Details."""

    def setUp(self):
        """Dienst mit leerer Datenbank im Temp-Ordner starten; beim Aufräumen beenden."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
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


class ZutunAusblendenSchutz(MitDienstK2):
    """„Zu tun“ › Ausblenden (Auftrag 16.12.2026): POST /api/zutun/ausblenden nur mit JSON-Kopf von der eigenen Seite, Kennung und Wahl streng,
    Meldungen ohne interne Details, im Demo-Modus abgelehnt (die Merker gehören zu den echten Daten); GET /api/zutun bleibt frisch."""
    PFAD = "/api/zutun/ausblenden"

    def test_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        daten = {"id": "saldo-grenze", "art": "aus"}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.roh("POST", self.PFAD, daten, kopf)[0], (403, 415))
        self.assertEqual(self.db.meta_mit("zutun_"), {})
        self.assertEqual(self.js("POST", self.PFAD, daten), (200, {"ok": True}))
        self.assertEqual(self.db.meta_mit("zutun_"), {"zutun_aus_saldo-grenze": "1"})

    def test_ungueltige_eingaben_ohne_interne_details(self):
        for kennung in ("'; DROP TABLE meta;--", "../x", "X", "", "x" * 100_000, 1, None, ["x"], {"a": 1}, True):
            with self.subTest(kennung=kennung):
                self.abgelehnt("POST", self.PFAD, {"id": kennung, "art": "aus"})
        for art in ("immer", "", None, 1, ["aus"], {}):
            with self.subTest(art=art):
                self.abgelehnt("POST", self.PFAD, {"id": "x", "art": art})
        for daten in ([1], "x", None):
            with self.subTest(daten=daten):
                self.assertEqual(self.js("POST", self.PFAD, daten)[0], 400)
        self.assertEqual(self.db.meta_mit("zutun_"), {})

    def test_bis_ungueltig_ohne_interne_details(self):
        """Feld bis (Übernahme alter Merker „Später“, update.md Befund 3): nur JJJJ-MM-TT von 1970 bis 2200, sonst abgelehnt, nichts geschrieben."""
        for bis in ("2026-13-01", "1969-12-31", "2201-01-01", "2026-12-21T00:00:00Z", "'; DROP TABLE meta;--", "x" * 100_000, "", 1, True, ["x"], {}):
            with self.subTest(bis=bis):
                self.abgelehnt("POST", self.PFAD, {"id": "x", "art": "spaeter", "bis": bis})
        self.assertEqual(self.db.meta_mit("zutun_"), {})

    def test_bis_hoechstens_spaeter_tage(self):
        """Ein bis aus einer fremden Hand versteckt nie länger als zutun.SPAETER_TAGE; ein früheres bleibt."""
        heute = date.today()
        self.assertEqual(self.js("POST", self.PFAD, {"id": "x", "art": "spaeter", "bis": "2200-01-01"}), (200, {"ok": True}))
        self.assertEqual(self.js("POST", self.PFAD, {"id": "y", "art": "spaeter", "bis": (heute + timedelta(days=2)).isoformat()}), (200, {"ok": True}))
        self.assertEqual(self.db.meta_mit("zutun_spaeter_"), {"zutun_spaeter_x": (heute + timedelta(days=zutun.SPAETER_TAGE)).isoformat(),
                                                             "zutun_spaeter_y": (heute + timedelta(days=2)).isoformat()})

    def test_demo_lehnt_ab(self):
        s, r = self.roh("POST", self.PFAD, {"id": "x", "art": "spaeter"}, {"Content-Type": "application/json", "Cookie": "ho_demo=1"})
        self.assertEqual(s, 400)
        self.assertFalse(any(x in json.loads(r)["fehler"] for x in INTERN), r)
        self.assertEqual(self.db.meta_mit("zutun_"), {})

    def test_liste_frisch_nach_jedem_schreiben(self):
        self.assertIn("/api/zutun", server.NICHT_MERKEN)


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


class PauseMerkerSchutz(unittest.TestCase):
    """U21 (10.12.2026): Der Merker der Pause hält nur Werte, die der Dienst selbst bestimmt (Tag, gebuchtes Ende, Ort); Eingaben des Aufrufs
    (Text in „ende“, fremde Felder) landen nie darin, GET /api/stempel gibt nur datum, seit und art heraus; seit Sync-Format 13 wandert er mit und besteht die strenge Prüfung des Syncs."""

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
        self.assertTrue(stempel.pause_text_gueltig(self.dienst.db.meta_lesen(stempel.PAUSE_META)))   # wandert seit Format 13: die anderen Geräte nehmen ihn an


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


if __name__ == "__main__":
    unittest.main()
