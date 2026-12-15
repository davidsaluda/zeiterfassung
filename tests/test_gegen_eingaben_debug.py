# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Team Eingabegrenzen-Sicherung (Debugging 29.11.2026), unabhängig von den Team-Tests geschrieben:
eigene freie Tage nur im gewählten Jahr (Jahreswechsel, Schaltjahr), Grenzen der Abschnitt-Nummer, Rückgängig neben gebuchter Zeit
(Berühren, über Mitternacht), Nachtsicherung nur mit Tagen. Routen über einen eigenen Dienst mit Schutzprüfung (JSON-Kopf, Origin,
feste Meldungen ohne Echo). Nur Wegwerf-Datenbanken in Temp-Ordnern."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, time, timedelta
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
import server  # noqa: E402
from daten import konfig, rueckgaengig  # noqa: E402
from daten.db import Db  # noqa: E402
from routen import routen_zeiten as rz  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)

INTERNES = ("Traceback", "sqlite", "Error", "File ", "Overflow")
TAKT = {"poll_interval": 0.05}
ABSCHNITT = {"von": "2026-01-01", "bis": "2026-12-31", "wochenstunden": 40, "art": "normal", "arbeitstage": "Mo,Di,Mi,Do,Fr"}


class Dienst(unittest.TestCase):
    """Eigener Dienst je Testklasse in einem Wegwerf-Ordner."""

    @classmethod
    def setUpClass(cls):
        """Startet den Dienst auf einem freien Anschluss."""
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an und räumt den Ordner weg."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.ordner, ignore_errors=True)

    def roh(self, methode, pfad, body=None, kopf=None):
        """Eine Anfrage mit rohem Körper; Rückgabe (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=body, headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def js(self, methode, pfad, daten=None, kopf=None):
        """Eine JSON-Anfrage; Rückgabe (Status, Antwort als dict)."""
        s, b = self.roh(methode, pfad, json.dumps(daten).encode() if daten is not None else None, kopf)
        return s, json.loads(b)

    def ohne_internes(self, text, *dazu):
        """Die Fehlermeldung nennt nichts Internes und keine der übergebenen Eingaben (kein Echo)."""
        for wort in INTERNES + dazu:
            self.assertNotIn(wort, text)


class EigeneFreiNurImJahr(Dienst):
    """PUT /api/urlaub: eigene freie Tage nur aus dem Jahr der Anfrage."""

    def frei(self, jahr):
        """Die gespeicherten eigenen freien Tage des Jahres als sortierte Liste."""
        return sorted(self.db.eigene_frei_tage(jahr))

    def test_jahreswechsel_erster_und_letzter_tag_des_jahres_erlaubt(self):
        """1.1. und 31.12. liegen im Jahr und werden gespeichert."""
        s, _ = self.js("PUT", "/api/urlaub", {"jahr": 2030, "anspruch": 30, "eigene_frei": ["2030-01-01", "2030-12-31"]})
        self.assertEqual(s, 200)
        self.assertEqual(self.frei(2030), [date(2030, 1, 1), date(2030, 12, 31)])

    def test_jahreswechsel_nachbartage_abgelehnt_ohne_echo(self):
        """31.12. des Vorjahres und 1.1. des Folgejahres: 400, feste Meldung ohne das Datum, nichts gespeichert (auch nicht der gültige Tag daneben)."""
        for fremd in ("2031-12-31", "2033-01-01", {"datum": "2033-01-01", "name": "Neujahr"}):
            with self.subTest(fremd=fremd):
                s, a = self.js("PUT", "/api/urlaub", {"jahr": 2032, "anspruch": 30, "eigene_frei": ["2032-06-01", fremd]})
                self.assertEqual(s, 400)
                self.ohne_internes(a["fehler"], "2031", "2033", "Neujahr")
        self.assertEqual(self.frei(2032), [])
        self.assertEqual(self.frei(2033), [])

    def test_schaltjahr_29_februar(self):
        """29.2.2028 gilt im Jahr 2028; derselbe Tag in einer Anfrage für 2027 ist 400, 29.2.2027 gibt es nicht (400)."""
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2028, "anspruch": 30, "eigene_frei": ["2028-02-29"]})[0], 200)
        self.assertEqual(self.frei(2028), [date(2028, 2, 29)])
        for tag in ("2028-02-29", "2027-02-29"):
            with self.subTest(tag=tag):
                self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2027, "anspruch": 30, "eigene_frei": [tag]})[0], 400)
        self.assertEqual(self.frei(2027), [])

    def test_fehler_laesst_gespeicherte_tage_stehen(self):
        """Ein fremdes Jahr in der Liste: die schon gespeicherten Tage samt Namen bleiben unverändert."""
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2034, "anspruch": 30, "eigene_frei": [{"datum": "2034-05-02", "name": "Brückentag"}]})[0], 200)
        vorher = self.db.eigene_feiertage(2034)
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2034, "anspruch": 30, "eigene_frei": ["2034-05-02", "2035-05-02"]})[0], 400)
        self.assertEqual(self.db.eigene_feiertage(2034), vorher)
        self.assertEqual(self.frei(2035), [])

    def test_ohne_eigene_frei_bleiben_tage(self):
        """Fehlt „eigene_frei“, bleiben die gespeicherten Tage (die neue Prüfung greift nur auf die gesendete Liste)."""
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2036, "anspruch": 30, "eigene_frei": ["2036-03-03"]})[0], 200)
        self.assertEqual(self.js("PUT", "/api/urlaub", {"jahr": 2036, "anspruch": 28})[0], 200)
        self.assertEqual(self.frei(2036), [date(2036, 3, 3)])

    def test_jahr_ausserhalb_und_unendlich_400(self):
        """Jahr 0, 99999 und Infinity im Körper: 400 mit fester Meldung, kein 500."""
        for jahr in ("0", "99999", "1e400", "Infinity", "-Infinity", "NaN"):
            with self.subTest(jahr=jahr):
                s, b = self.roh("PUT", "/api/urlaub", ('{"jahr": %s, "anspruch": 30}' % jahr).encode())
                self.assertEqual(s, 400)
                self.ohne_internes(b, "99999")

    def test_schreiben_ohne_json_kopf_oder_von_fremder_seite_abgelehnt(self):
        """Schutz bleibt: ohne JSON-Kopf und mit fremdem Origin wird nichts gespeichert."""
        body = json.dumps({"jahr": 2037, "anspruch": 30, "eigene_frei": ["2037-04-04"]}).encode()
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "http://fremd.example"},
                     {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                s, _ = self.roh("PUT", "/api/urlaub", body, kopf)
                self.assertIn(s, (400, 403, 415))
        self.assertEqual(self.frei(2037), [])


class AbschnittNummerGrenzen(Dienst):
    """POST /api/abschnitt: die Nummer „id“ nur als ganze Zahl von 0 bis 2**63-1."""

    def abschnitte(self):
        """Alle Abschnitte über die Route."""
        return self.js("GET", "/api/abschnitte")[1]["abschnitte"]

    def test_ungueltige_nummern_400_ohne_aenderung(self):
        """Zu groß, negativ, Kommazahl, ja/nein, Liste, Objekt, Text mit Komma, Text mit 5000 Ziffern: 400, feste Meldung ohne Echo, nichts geändert."""
        vorher = self.abschnitte()
        for aid in (2 ** 63, -(2 ** 63), -1, 1.5, 0.5, True, False, [], {}, [1], "1.5", "1e3", "abc", "9" * 25, "9" * 5000):
            with self.subTest(id=str(aid)[:20]):
                s, a = self.js("POST", "/api/abschnitt", {**ABSCHNITT, "id": aid})
                self.assertEqual(s, 400)
                self.ohne_internes(a["fehler"], "99999", "abc")
        self.assertEqual(self.abschnitte(), vorher)

    def test_groesste_nummer_kein_500(self):
        """2**63-1 liegt an der Grenze: kein 500; den Abschnitt gibt es nicht: 409, es entsteht keiner."""
        vorher = self.abschnitte()
        s, _ = self.js("POST", "/api/abschnitt", {**ABSCHNITT, "id": 2 ** 63 - 1})
        self.assertEqual(s, 409)
        self.assertEqual(self.abschnitte(), vorher)

    def test_null_und_leer_legen_neu_an_ganze_kommazahl_aendert(self):
        """id 0, null oder fehlend legt an; 2.0 und "2" (Text) gelten als Nummer 2 und ändern diesen Abschnitt."""
        for aid in (0, None):
            with self.subTest(id=aid):
                s, a = self.js("POST", "/api/abschnitt", {**ABSCHNITT, "id": aid})
                self.assertEqual(s, 200)
                self.assertGreater(a["id"], 0)
        neu = self.js("POST", "/api/abschnitt", ABSCHNITT)[1]["id"]
        for form in (float(neu), str(neu)):
            with self.subTest(form=form):
                s, a = self.js("POST", "/api/abschnitt", {**ABSCHNITT, "id": form, "wochenstunden": 30})
                self.assertEqual((s, a["id"]), (200, neu))
        self.assertEqual([x["wochenstunden"] for x in self.abschnitte() if x["id"] == neu], [30])


GESTERN = date.today() - timedelta(days=1)                   # Rückgängig rechnet mit der echten Uhr: die Uhr läuft seit gestern bis jetzt


class RueckgaengigNebenGebuchtemGegen(unittest.TestCase):
    """Rückgängig nach „Beginn korrigieren“: dieselbe Überschneidungsregel wie bei Kommen (Berühren erlaubt, Schneiden 409, nichts geändert)."""

    def setUp(self):
        """Wegwerf-Datenbank mit Regeln ab Werk."""
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.db = Db(os.path.join(self.ordner.name, "wegwerf.db"))
        konfig.laden(self.db)

    def buchen(self, kommen, gehen, jetzt):
        """Bucht gestern einen HO-Block kommen–gehen per Sammel-Import."""
        h = (datetime.combine(GESTERN, time.fromisoformat(gehen)) - datetime.combine(GESTERN, time.fromisoformat(kommen))).seconds // 60
        rz.tage_import(self.db, {"tage": [{"datum": GESTERN.isoformat(), "art": "", "ho": f"{h // 60}:{h % 60:02d}", "dst": "",
                                           "kommen": kommen, "gehen": gehen}]}, jetzt)

    def test_beruehren_des_alten_beginns_bleibt_erlaubt(self):
        """Uhr 10:00, Beginn 11:00, dann 08:00–10:00 gebucht: Rückgängig auf 10:00 berührt nur, also erlaubt (Beginn wieder 10:00)."""
        jetzt = datetime.combine(GESTERN, time(14, 0))
        rz.einbuchen(self.db, {"art": "ho", "beginn": "10:00"}, jetzt)
        r = rz.beginn_korrigieren(self.db, {"beginn": "11:00"}, jetzt)
        self.buchen("08:00", "10:00", jetzt)
        self.assertTrue(rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])["ok"])
        self.assertEqual(self.db.stempel_lesen()["start"].time(), time(10, 0))

    def test_eine_minute_schnitt_409_tag_und_uhr_unveraendert(self):
        """08:00–10:01 gebucht schneidet 10:00 um eine Minute: 409 mit fester Meldung, Uhr bleibt 11:00, gebuchter Tag bleibt."""
        jetzt = datetime.combine(GESTERN, time(14, 0))
        rz.einbuchen(self.db, {"art": "ho", "beginn": "10:00"}, jetzt)
        r = rz.beginn_korrigieren(self.db, {"beginn": "11:00"}, jetzt)
        self.buchen("08:00", "10:01", jetzt)
        tage = self.db.tage_alle()
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(f.exception.status, 409)
        for wort in INTERNES:
            self.assertNotIn(wort, str(f.exception))
        self.assertEqual(self.db.stempel_lesen()["start"].time(), time(11, 0))
        self.assertEqual(self.db.tage_alle(), tage)

    def test_uhr_ueber_mitternacht_spaet_abends(self):
        """Uhr gestern 22:00, Beginn 22:30, dann 21:00–22:15 gebucht; die Uhr läuft bis heute (über Mitternacht): Rückgängig auf 22:00 schnitte, 409."""
        jetzt = datetime.combine(GESTERN, time(23, 0))
        rz.einbuchen(self.db, {"art": "ho", "beginn": "22:00"}, jetzt)
        r = rz.beginn_korrigieren(self.db, {"beginn": "22:30"}, jetzt)
        self.buchen("21:00", "22:15", jetzt)
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(f.exception.status, 409)
        self.assertEqual(self.db.stempel_lesen()["start"].time(), time(22, 30))

    def test_nach_rueckgaengig_ist_es_verbraucht(self):
        """Ein abgelehntes Rückgängig (409) bleibt offen; ein erfolgreiches ist verbraucht (zweites Mal 410)."""
        jetzt = datetime.combine(GESTERN, time(14, 0))
        rz.einbuchen(self.db, {"art": "ho", "beginn": "10:00"}, jetzt)
        r = rz.beginn_korrigieren(self.db, {"beginn": "11:00"}, jetzt)
        kennung = r["rueckgaengig"]["id"]
        self.assertTrue(rueckgaengig.anwenden(self.db, kennung)["ok"])
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, kennung)
        self.assertEqual(f.exception.status, 410)


class NachtsicherungNurMitTagen(unittest.TestCase):
    """_sicherung_schleife: nachts nur sichern, wenn die Datenbank Tage hat; mit Tagen weiter jede Nacht."""

    class Halt(Exception):
        """Beendet die Endlosschleife nach der ersten Nacht."""

    def nacht(self, db, ordner):
        """Lässt Start und eine Nacht der Schleife laufen; Rückgabe: Zahl der Aufrufe von db.sicherung."""
        aufrufe = []

        def warten(_):
            """Ersatz für das Warten bis zur nächsten Nacht: zählt mit und hält die Schleife beim zweiten Aufruf an."""
            aufrufe.append(1)
            if len(aufrufe) > 1:
                raise self.Halt

        with mock.patch.object(db, "sicherung", wraps=db.sicherung) as spion:
            with self.assertRaises(self.Halt):
                server._sicherung_schleife(db, ordner, warten)
        return spion.call_count

    def setUp(self):
        """Wegwerf-Ordner für Datenbank und Sicherungen."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)

    def test_mit_tagen_sichert_start_und_nacht(self):
        """Datenbank mit einem Tag (Schaltjahr 29.2.2028): beim Start und in der Nacht je eine Sicherung, höchstens sieben Dateien."""
        db = Db(os.path.join(self.ordner, "z.db"))
        db.tag_setzen(date(2028, 2, 29), 480, 0, "", "")
        self.assertEqual(self.nacht(db, self.ordner), 2)
        dateien = os.listdir(os.path.join(self.ordner, "sicherung"))
        self.assertIn(f"zeiterfassung-{date.today().isoformat()}.db", dateien)
        self.assertLessEqual(len(dateien), 7)

    def test_leer_sichert_weder_beim_start_noch_nachts(self):
        """Leere Datenbank: keine Sicherung, kein Ordner angelegt, alte Sicherungen bleiben."""
        db = Db(os.path.join(self.ordner, "leer.db"))
        self.assertEqual(self.nacht(db, self.ordner), 0)
        self.assertFalse(os.path.exists(os.path.join(self.ordner, "sicherung")))

    def test_tag_mit_null_minuten_zaehlt_als_daten(self):
        """Ein Tag mit 0 Minuten (z. B. nur Urlaub) ist ein Tag: die Nacht sichert."""
        db = Db(os.path.join(self.ordner, "u.db"))
        db.tag_setzen(date(2026, 12, 31), 0, 0, "urlaub", "")
        self.assertEqual(self.nacht(db, self.ordner), 2)

    def test_fehler_der_nacht_stoppt_die_schleife_nicht(self):
        """Wirft die Nachtsicherung, meldet die Schleife nur den Fehlertyp und wartet auf die nächste Nacht."""
        db = Db(os.path.join(self.ordner, "f.db"))
        db.tag_setzen(date(2026, 1, 1), 480, 0, "", "")
        aufrufe = []

        def warten(_):
            """Ersatz für das Warten bis zur nächsten Nacht: zählt mit und hält die Schleife beim dritten Aufruf an."""
            aufrufe.append(1)
            if len(aufrufe) > 2:
                raise self.Halt

        with mock.patch.object(db, "sicherung", side_effect=OSError("geheim/pfad")), mock.patch("builtins.print") as druck:
            with self.assertRaises(self.Halt):
                server._sicherung_schleife(db, self.ordner, warten)
        self.assertEqual(len(aufrufe), 3)
        for aufruf in druck.call_args_list:
            self.assertNotIn("geheim", " ".join(map(str, aufruf.args)))


if __name__ == "__main__":
    unittest.main()
