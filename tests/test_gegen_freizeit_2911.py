# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (unabhängig vom Team) zu Auftrag 29.11.2026, Punkt 15: Karte „Freizeitkonto“ unter Sondertage.
Geprüft wird von außen: woche.freizeit_verlauf muss mit dem Konto woche.freizeit_konto Tag für Tag übereinstimmen (eine Quelle),
Grenzfälle (Schaltjahr, Feiertag mit Freizeitausgleich, eigener freier Tag, Teilzeit-/Elternzeit-Abschnitte, Faschingsdienstag,
heute als Grenze, Jahreswechsel), die Route GET /api/freizeit/verlauf (nur lesend, Host-, Herkunfts- und Kopfprüfung, Fehler ohne Echo)
und die Demo (nur Tage, die das Profil kennt). Erwartungswerte von Hand: Vollzeit 40 Stunden Mo–Fr = 480 Minuten, Bayern."""
import http.client
import json
import tempfile
import threading
import unittest
from datetime import date, timedelta
from unittest import mock

import server
from daten import demo
from daten import konfig
from kern import feiertage, regeln, woche
from kern.regeln import Abschnitt
from tests.vorlage import SERVER_TAKT, frisch

HEUTE = date(2025, 12, 31)


def _db(test):
    """Leere Datenbank mit Standardregeln, danach wieder Standard."""
    konfig.zuruecksetzen()
    test.addCleanup(konfig.zuruecksetzen)
    return frisch()


def _paare(liste):
    """[(ISO-Datum, Minuten)] einer Liste der Antwort."""
    return [(z["datum"], z["min"]) for z in liste]


class GegenKern(unittest.TestCase):
    """woche.freizeit_verlauf gegen woche.freizeit_konto und von Hand gerechnete Grenzfälle."""

    def setUp(self):
        """Legt die Testdatenbank an."""
        self.db = _db(self)

    def verlauf(self, heute=HEUTE, zeitformat="hhmm"):
        """Liefert den Freizeit-Verlauf bis heute im gewählten Zeitformat."""
        return woche.freizeit_verlauf(self.db, heute, zeitformat)

    def test_jede_zeile_ist_genau_die_aenderung_des_kontos(self):
        """Jede Zeile = Konto am Tag minus Konto am Vortag (+ geleistet, − genommen), und Tage ohne Zeile ändern das Konto nicht."""
        for d, ho, dst, art in ((date(2024, 12, 28), 200, 0, ""), (date(2024, 12, 31), 0, 0, "freizeit"), (date(2025, 1, 1), 60, 30, ""),
                                (date(2025, 1, 2), 500, 0, ""), (date(2025, 3, 9), 0, 75, ""), (date(2025, 4, 18), 120, 0, "")):
            self.db.tag_setzen(d, ho, dst, art, "")
        v = self.verlauf()
        zeilen = {date.fromisoformat(z["datum"]): z["min"] for z in v["geleistet"]} | {date.fromisoformat(z["datum"]): -z["min"] for z in v["genommen"]}
        d = date(2024, 12, 28)
        while d <= HEUTE:
            delta = woche.freizeit_konto(self.db, d) - woche.freizeit_konto(self.db, d - timedelta(days=1))
            self.assertEqual(delta, zeilen.get(d, 0), d)
            d += timedelta(days=1)

    def test_summen_ergeben_den_stand(self):
        """Startsaldo + Summe geleistet − Summe genommen = Verfügbar (heute), auch mit Startsaldo im Minus."""
        self.db.startkonto_setzen("freizeit", -45)
        self.db.tag_setzen(date(2025, 6, 7), 330, 0, "", "")
        self.db.tag_setzen(date(2025, 6, 13), 0, 0, "freizeit", "")
        v = self.verlauf()
        self.assertEqual(v["start_min"] + v["geleistet_min"] - v["genommen_min"], v["verfuegbar_min"])
        self.assertEqual(v["verfuegbar_min"], -45 + 330 - 480)
        self.assertEqual(v["verfuegbar"], "−03:15")

    def test_schaltjahr_29_februar(self):
        """Sa 29.02.2020 gearbeitet (geleistet), Do 29.02.2024 Freizeitausgleich (genommen, 480 Minuten)."""
        self.db.tag_setzen(date(2020, 2, 29), 300, 0, "", "")
        self.db.tag_setzen(date(2024, 2, 29), 0, 0, "freizeit", "")
        v = self.verlauf()
        self.assertEqual([(z["text"], z["min"]) for z in v["geleistet"]], [("Sa, 29.02.2020", 300)])
        self.assertEqual([(z["text"], z["min"]) for z in v["genommen"]], [("Do, 29.02.2024", 480)])

    def test_freizeitausgleich_am_feiertag_kostet_nichts(self):
        """Art Freizeitausgleich auf dem 01.05.2025 (Feiertag): Der Tag ist ohnehin frei, also kein Eintrag „Genommen“."""
        self.db.tag_setzen(date(2025, 5, 1), 0, 0, "freizeit", "")
        v = self.verlauf()
        self.assertEqual((v["genommen"], v["verfuegbar_min"]), ([], 0))

    def test_arbeit_am_eigenen_freien_tag_ist_geleistet(self):
        """Eigener freier Tag Mi 30.07.2025: Arbeit dort geht aufs Freizeitkonto, am Mi davor (normaler Tag) nicht."""
        self.db.jahr_setzen(2025, 30, [date(2025, 7, 30)])
        self.db.tag_setzen(date(2025, 7, 30), 90, 0, "", "")
        self.db.tag_setzen(date(2025, 7, 23), 600, 0, "", "")
        self.assertEqual(_paare(self.verlauf()["geleistet"]), [("2025-07-30", 90)])

    def test_heiligabend_ist_frei(self):
        """24.12.2025 (Mi) ist ab Werk frei: Arbeit dort ist geleistet."""
        self.db.tag_setzen(date(2025, 12, 24), 0, 180, "", "")
        self.assertEqual(_paare(self.verlauf()["geleistet"]), [("2025-12-24", 180)])

    def test_homeoffice_und_buero_am_sonntag_zusammen(self):
        """Sonntag mit 100 Minuten HO und 50 Minuten Büro: eine Zeile mit 150 Minuten."""
        self.db.tag_setzen(date(2025, 3, 9), 100, 50, "", "")
        self.assertEqual(_paare(self.verlauf()["geleistet"]), [("2025-03-09", 150)])

    def test_abschnittwechsel_teilzeit_im_jahr(self):
        """Bis 30.06. Vollzeit, ab 01.07. Teilzeit 20 Stunden: Fr 27.06. kostet 480, Fr 04.07. kostet 240 Minuten."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 7, 1), date(2025, 12, 31), 20.0, "teilzeit"))
        self.db.tag_setzen(date(2025, 6, 27), 0, 0, "freizeit", "")
        self.db.tag_setzen(date(2025, 7, 4), 0, 0, "freizeit", "")
        v = self.verlauf()
        self.assertEqual(_paare(v["genommen"]), [("2025-07-04", 240), ("2025-06-27", 480)])
        self.assertEqual((v["genommen_min"], v["genommen_summe"]), (720, "12:00"))

    def test_elternzeit_ohne_stunden_kostet_nichts(self):
        """Elternzeit mit 0 Wochenstunden: Tagessoll 0, ein Freizeitausgleich dort steht nicht in „Genommen“."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 9, 1), date(2025, 11, 30), 0.0, "elternzeit"))
        self.db.tag_setzen(date(2025, 10, 10), 0, 0, "freizeit", "")
        v = self.verlauf()
        self.assertEqual((v["genommen"], v["verfuegbar_min"]), ([], woche.freizeit_konto(self.db, HEUTE)))

    def test_faschingsdienstag_kostet_nur_sein_tagessoll(self):
        """Faschingsdienstag 04.03.2025: Freizeitausgleich kostet das gekürzte Tagessoll (ab Werk 4 Stunden), nicht 480 Minuten."""
        d = date(2025, 3, 4)
        self.assertTrue(feiertage.ist_faschingsdienstag(d))
        self.db.tag_setzen(d, 0, 0, "freizeit", "")
        self.assertEqual(_paare(self.verlauf()["genommen"]), [("2025-03-04", 240)])

    def test_heute_selbst_zaehlt_morgen_nicht(self):
        """Heute ist Samstag 06.12.2025: die Arbeit von heute steht drin, die von morgen (Sonntag) noch nicht."""
        heute = date(2025, 12, 6)
        self.db.tag_setzen(heute, 120, 0, "", "")
        self.db.tag_setzen(heute + timedelta(days=1), 60, 0, "", "")
        v = self.verlauf(heute)
        self.assertEqual(_paare(v["geleistet"]), [("2025-12-06", 120)])
        self.assertEqual(v["verfuegbar_min"], 120)

    def test_heute_vor_dem_ersten_eintrag(self):
        """Heute liegt vor allen Einträgen: leere Listen, Stand = Startsaldo."""
        self.db.startkonto_setzen("freizeit", 30)
        self.db.tag_setzen(date(2025, 3, 8), 240, 0, "", "")
        v = self.verlauf(date(2025, 3, 1))
        self.assertEqual((v["geleistet"], v["genommen"], v["verfuegbar_min"], v["start_min"]), ([], [], 30, 30))

    def test_listen_absteigend_ohne_doppelte_tage(self):
        """Viele Tage über drei Jahre: beide Listen streng absteigend nach Datum, jedes Datum höchstens einmal."""
        d = date(2023, 1, 7)
        while d < date(2025, 12, 1):
            self.db.tag_setzen(d, 60 + d.day, 0, "", "")
            self.db.tag_setzen(d + timedelta(days=6), 0, 0, "freizeit", "")
            d += timedelta(days=35)
        v = self.verlauf()
        for art in ("geleistet", "genommen"):
            daten = [z["datum"] for z in v[art]]
            self.assertEqual(daten, sorted(set(daten), reverse=True), art)
        self.assertGreater(len(v["geleistet"]), 20)

    def test_dezimal_saldo_negativ(self):
        """Zeitformat dezimal: Verfügbar −8,00 nach einem Freizeitausgleich ohne Guthaben, Summe genommen 8,00."""
        self.db.tag_setzen(date(2025, 6, 13), 0, 0, "freizeit", "")
        v = self.verlauf(zeitformat="dezimal")
        self.assertEqual((v["verfuegbar"], v["genommen_summe"], v["genommen"][0]["dauer"]), ("−8,00", "8,00", "8,00"))

    def test_modul_aus_mit_daten_leer(self):
        """Modul Freizeitkonto aus, aber Tage vorhanden: an False, keine Zeilen, Summen 0."""
        self.db.tag_setzen(date(2025, 6, 7), 330, 0, "", "")
        self.db.tag_setzen(date(2025, 6, 13), 0, 0, "freizeit", "")
        with mock.patch.dict(konfig.CFG, {"module_aus": ["sonderurlaub", "freizeit"]}):
            v = self.verlauf()
        self.assertEqual((v["an"], v["geleistet"], v["genommen"], v["geleistet_min"], v["genommen_min"]), (False, [], [], 0, 0))

    def test_andere_module_aus_lassen_das_konto_an(self):
        """Nur Sonderurlaub und Kind krank aus: das Freizeitkonto rechnet weiter."""
        self.db.tag_setzen(date(2025, 6, 7), 330, 0, "", "")
        with mock.patch.dict(konfig.CFG, {"module_aus": ["sonderurlaub", "kind_krank"]}):
            v = self.verlauf()
        self.assertEqual((v["an"], _paare(v["geleistet"])), (True, [("2025-06-07", 330)]))

    def test_normale_werktage_und_abwesenheit_am_wochenende_fehlen(self):
        """Mehrarbeit an einem Werktag, Urlaub und Krank am Samstag ohne Arbeitszeit: keine Zeile."""
        self.db.tag_setzen(date(2025, 6, 10), 700, 0, "", "")
        self.db.tag_setzen(date(2025, 6, 14), 0, 0, "krank", "")
        v = self.verlauf()
        self.assertEqual((v["geleistet"], v["genommen"]), ([], []))


class GegenRoute(unittest.TestCase):
    """GET /api/freizeit/verlauf von außen: Daten, nur lesend, Host- und Herkunftsprüfung, keine Echos."""

    @classmethod
    def setUpClass(cls):
        """Setzt die Voreinstellungen zurück, startet einen Server mit leerer Datenbank und merkt den letzten Samstag vor heute."""
        konfig.zuruecksetzen()
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        heute = date.today()
        cls.samstag = heute - timedelta(days=(heute.weekday() - 5) % 7 or 7)   # letzter Samstag vor heute
        cls.db.tag_setzen(cls.samstag, 135, 0, "", "")

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server und setzt die Voreinstellungen zurück."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        konfig.zuruecksetzen()

    def anfrage(self, methode, pfad, kopf=None, koerper=None):
        """Anfrage an den Testdienst -> (Status, Kopfzeilen, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=koerper, headers=kopf or {})
            r = c.getresponse()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_liefert_den_samstag(self):
        status, kopf, text = self.anfrage("GET", "/api/freizeit/verlauf")
        self.assertEqual(status, 200)
        self.assertIn("application/json", kopf.get("content-type", ""))
        v = json.loads(text)
        self.assertIn((self.samstag.isoformat(), 135), _paare(v["geleistet"]))
        self.assertEqual(v["verfuegbar_min"], v["start_min"] + v["geleistet_min"] - v["genommen_min"])

    def test_schutzkoepfe_und_kein_cors(self):
        """Antwort mit nosniff und no-store, ohne Access-Control-Allow-Origin (fremde Seiten lesen die Liste nicht)."""
        _, kopf, _ = self.anfrage("GET", "/api/freizeit/verlauf", {"Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(kopf.get("x-content-type-options"), "nosniff")
        self.assertIn("no-store", kopf.get("cache-control", ""))
        self.assertNotIn("access-control-allow-origin", kopf)

    def test_fremder_host_abgelehnt(self):
        """Host-Kopf einer fremden Adresse (DNS-Rebinding): abgelehnt, keine Daten."""
        status, _, text = self.anfrage("GET", "/api/freizeit/verlauf", {"Host": "boese.example"})
        self.assertGreaterEqual(status, 400)
        self.assertNotIn("geleistet", text)

    def test_abfrageteil_ohne_echo(self):
        """Ein Abfrageteil mit Skript stört nicht und taucht in der Antwort nicht auf."""
        status, _, text = self.anfrage("GET", "/api/freizeit/verlauf?x=%3Cscript%3Ealert(1)%3C/script%3E")
        self.assertEqual(status, 200)
        self.assertNotIn("script", text.lower())

    def test_schreiben_von_fremder_seite_abgelehnt(self):
        """POST mit JSON-Kopf, aber von einer fremden Seite: 403 bzw. abgelehnt, die Daten bleiben."""
        status, _, text = self.anfrage("POST", "/api/freizeit/verlauf", {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}, b'{"x": 1}')
        self.assertGreaterEqual(status, 400)
        self.assertNotIn("Traceback", text)
        self.assertIn((self.samstag.isoformat(), 135), _paare(json.loads(self.anfrage("GET", "/api/freizeit/verlauf")[2])["geleistet"]))

    def test_schreiben_ohne_json_kopf_abgelehnt(self):
        status, _, _ = self.anfrage("PUT", "/api/freizeit/verlauf", {"Content-Type": "text/plain"}, b"x")
        self.assertGreaterEqual(status, 400)

    def test_langer_unterpfad_ohne_echo(self):
        """Unterpfad mit 3000 Zeichen und Steuerzeichen: Fehler, kein Echo des Pfads, keine internen Details."""
        status, _, text = self.anfrage("GET", "/api/freizeit/verlauf/" + "A%0D%0A" * 500)
        self.assertGreaterEqual(status, 400)
        for wort in ("AAAA", "A\r\n", "Traceback", "woche.py", "File \""):
            self.assertNotIn(wort, text)


class GegenDemo(unittest.TestCase):
    """Demo: Arbeit nur an freien Tagen, Ausgleich nur an Arbeitstagen, zufällig je Samen, ohne Modul nichts davon."""

    HEUTE = date(2026, 11, 18)

    def befuellt(self, samen, **regel):
        """Demo-Datenbank mit Samen und geänderten Regeln."""
        db = _db(self)
        if regel:
            konfig.aendern(regel, "rueckwirkend")
        demo.befuellen(db, self.HEUTE, samen)
        return db

    def test_geleistet_nur_an_freien_tagen_genommen_nur_an_arbeitstagen(self):
        for samen in range(6):
            with self.subTest(samen=samen):
                db = self.befuellt(samen)
                v = woche.freizeit_verlauf(db, self.HEUTE, "hhmm")
                for z in v["geleistet"]:
                    self.assertTrue(feiertage.ist_frei(date.fromisoformat(z["datum"])), z)
                for z in v["genommen"]:
                    d = date.fromisoformat(z["datum"])
                    self.assertFalse(feiertage.ist_frei(d), z)
                    self.assertEqual(z["min"], regeln.tagessoll_min(d, db.abschnitte()))

    def test_demo_konto_nicht_im_minus(self):
        """Der Freizeitausgleich der Demo hat Guthaben: Verfügbar (heute) nie unter 0."""
        for samen in range(6):
            with self.subTest(samen=samen):
                self.assertGreaterEqual(woche.freizeit_verlauf(self.befuellt(samen), self.HEUTE, "hhmm")["verfuegbar_min"], 0)

    def test_zufall_kein_festes_muster(self):
        """Verschiedene Samen ergeben nicht immer dieselben Tage „Geleistet“."""
        listen = {tuple(_paare(woche.freizeit_verlauf(self.befuellt(s), self.HEUTE, "hhmm")["geleistet"])) for s in range(6)}
        self.assertGreater(len(listen), 1)

    def test_ohne_modul_kein_freizeitausgleich_und_keine_wochenendarbeit(self):
        """Profil ohne Modul freizeit: kein Tag mit Art freizeit, keine Arbeit an freien Tagen."""
        for samen in range(4):
            with self.subTest(samen=samen):
                db = self.befuellt(samen, module_aus=["freizeit"])
                with mock.patch.dict(konfig.CFG, {"module_aus": []}):
                    v = woche.freizeit_verlauf(db, self.HEUTE, "hhmm")
                self.assertEqual((v["geleistet"], v["genommen"]), ([], []))

    def test_teilzeit_profil_ausgleich_kostet_teilzeit_soll(self):
        """Profil 20 Stunden Mo–Fr: jeder Freizeitausgleich der Demo kostet 240 Minuten."""
        for samen in range(4):
            with self.subTest(samen=samen):
                db = self.befuellt(samen, wochenstunden=20.0)
                v = woche.freizeit_verlauf(db, self.HEUTE, "hhmm")
                self.assertTrue(v["genommen"])
                self.assertEqual({z["min"] for z in v["genommen"]}, {240})


if __name__ == "__main__":
    unittest.main()
