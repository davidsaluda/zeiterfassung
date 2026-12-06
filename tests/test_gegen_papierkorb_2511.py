# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Papierkorb für Tage (A7, Zweig papierkorb-2511), unabhängig vom bauenden Team geschrieben.
Prüft Grenzfälle, die tests/test_papierkorb.py nicht abdeckt: alle Felder kommen unverändert zurück, Feiertag, Elternzeit, 0 Minuten,
30-Tage-Grenze über Jahreswechsel und Schaltjahr, mehrfach geleerter Tag, Wiederherstellen als neue Änderung der Synchronisierung,
Zählregeln (Gleittage-Grenze) beim Wiederherstellen und die Route über HTTP (JSON-Kopf, Origin, 8 MB, Fehler ohne Echo)."""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import konfig, papierkorb, rueckgaengig, stempel  # noqa: E402
from daten.db import TAG_FELDER  # noqa: E402
from kern import regeln  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402

JETZT = datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc)
INTERN = ("Traceback", "File \"", "Error", "sqlite", ".py")


def speichern(db, d: date, **werte) -> dict:
    """PUT /api/tag wie die Oberfläche (mit Papierkorb und Rückgängig)."""
    return routen_zeiten.tag_mit_rueckgaengig(db, {"datum": d.isoformat(), **werte})


def zeile(db, d: date):
    """Alle TAG_FELDER des gespeicherten Tages d als Wörterbuch, None ohne Tag."""
    t = next((t for t in db.tage(d.year) if t.datum == d), None)
    return {f: getattr(t, f) for f in TAG_FELDER} if t else None


def nummer(db, d: date) -> int:
    """Nummer des neuesten Papierkorb-Eintrags zum Tag d."""
    return next(e["id"] for e in papierkorb.liste(db) if e["datum"] == d.isoformat())


class Rundreise(unittest.TestCase):
    """Leeren und Wiederherstellen bringt den Tag in allen Feldern genau zurück."""

    def setUp(self):
        """Legt eine frische Datenbank mit fester Uhr an."""
        self.db = frisch()
        self.db.uhr = lambda: JETZT

    def rundreise(self, d: date, **werte):
        """Speichert d, leert ihn, holt ihn zurück; prüft alle Felder gegen den Stand vor dem Leeren."""
        speichern(self.db, d, **werte)
        vorher = zeile(self.db, d)
        self.assertIsNotNone(vorher)
        speichern(self.db, d)
        self.assertIsNone(zeile(self.db, d))
        papierkorb.wiederherstellen(self.db, nummer(self.db, d))
        self.assertEqual(zeile(self.db, d), vorher)

    def test_alle_felder_mit_kommen_gehen_pause_vermerkfrei(self):
        self.rundreise(date(2030, 3, 5), ho="4:00", dst="3:30", kommen="7:00", gehen="15:00", pause="0:30", notiz="Akte 12")

    def test_ueber_zehn_stunden_mit_freigabe(self):
        self.rundreise(date(2030, 3, 5), ho="6:00", dst="5:00", freigabe=True)

    def test_feiertag(self):
        self.rundreise(date(2030, 12, 25), dst="3:00", notiz="Bereitschaft")

    def test_silvester_und_neujahr(self):
        self.rundreise(date(2030, 12, 31), ho="8:00")
        self.rundreise(date(2031, 1, 1), dst="2:00")

    def test_schalttag(self):
        self.rundreise(date(2032, 2, 29), ho="2:00", dst="2:00")

    def test_null_minuten_urlaub(self):
        self.rundreise(date(2030, 3, 5), art="urlaub")

    def test_null_minuten_nur_notiz(self):
        self.rundreise(date(2030, 3, 5), notiz="nur ein Vermerk")

    def test_elternzeit(self):
        self.rundreise(date(2030, 3, 5), art=regeln.ELTERNZEIT)

    def test_krank_im_dienst(self):
        self.rundreise(date(2030, 3, 5), art="krank_dienst", ho="3:00")


class Liste(unittest.TestCase):
    """Reihenfolge, Mehrfachlöschen und die 30-Tage-Grenze."""

    def setUp(self):
        """Legt eine frische Datenbank an, deren Uhr der Test verstellen kann."""
        self.db = frisch()
        self.zeit = JETZT
        self.db.uhr = lambda: self.zeit

    def test_mehrfach_geleerter_tag_neuester_zuerst_und_aelterer_dann_belegt(self):
        d = date(2030, 3, 5)
        speichern(self.db, d, ho="1:00")
        speichern(self.db, d)
        speichern(self.db, d, ho="2:00")
        speichern(self.db, d)
        neu, alt = papierkorb.liste(self.db)
        self.assertGreater(neu["id"], alt["id"])
        self.assertEqual((neu["ho"], alt["ho"]), (120, 60))
        papierkorb.wiederherstellen(self.db, alt["id"])
        self.assertEqual(zeile(self.db, d)["ho"], 60)
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, neu["id"])
        self.assertEqual(f.exception.status, 409)
        self.assertEqual(zeile(self.db, d)["ho"], 60)

    def test_wiederherstellen_legt_nichts_neu_ab_und_erneutes_leeren_schon(self):
        d = date(2030, 3, 5)
        speichern(self.db, d, ho="1:00")
        speichern(self.db, d)
        erste = nummer(self.db, d)
        papierkorb.wiederherstellen(self.db, erste)
        self.assertEqual(papierkorb.liste(self.db), [])
        speichern(self.db, d)
        self.assertGreater(nummer(self.db, d), erste)

    def test_genau_30_tage_noch_da(self):
        speichern(self.db, date(2030, 3, 5), ho="1:00")
        speichern(self.db, date(2030, 3, 5))
        self.assertEqual(len(papierkorb.liste(self.db, JETZT + timedelta(days=30))), 1)

    def test_grenze_ueber_jahreswechsel(self):
        self.zeit = datetime(2030, 12, 20, 22, 0, tzinfo=timezone.utc)
        speichern(self.db, date(2030, 12, 31), ho="1:00")
        speichern(self.db, date(2030, 12, 31))
        self.assertEqual(len(papierkorb.liste(self.db, datetime(2031, 1, 19, 21, 59, tzinfo=timezone.utc))), 1)
        self.assertEqual(papierkorb.liste(self.db, datetime(2031, 1, 19, 22, 0, 1, tzinfo=timezone.utc)), [])

    def test_grenze_im_schaltjahr_februar(self):
        self.zeit = datetime(2032, 2, 10, 12, 0, tzinfo=timezone.utc)
        speichern(self.db, date(2032, 2, 29), ho="1:00")
        speichern(self.db, date(2032, 2, 29))
        self.assertEqual(len(papierkorb.liste(self.db, datetime(2032, 3, 11, 11, 59, tzinfo=timezone.utc))), 1)     # 29 Tage im Februar 2032
        self.assertEqual(papierkorb.liste(self.db, datetime(2032, 3, 11, 12, 0, 1, tzinfo=timezone.utc)), [])

    def test_aelter_als_30_tage_kommt_nicht_mehr_zurueck(self):
        speichern(self.db, date(2030, 3, 5), ho="1:00")
        speichern(self.db, date(2030, 3, 5))
        nr = nummer(self.db, date(2030, 3, 5))
        self.zeit = JETZT + timedelta(days=31)
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, nr)
        self.assertEqual(f.exception.status, 404)
        self.assertIsNone(zeile(self.db, date(2030, 3, 5)))


class Zusammenspiel(unittest.TestCase):
    """Rückgängig, Einträge der Stempeluhr, Synchronisierung und Zählregeln."""

    def setUp(self):
        """Legt eine frische Datenbank mit fester Uhr an und merkt den Testtag 05.03.2030."""
        self.db = frisch()
        self.db.uhr = lambda: JETZT
        self.d = date(2030, 3, 5)

    def test_rueckgaengig_nach_wiederherstellen_greift_nicht_doppelt(self):
        speichern(self.db, self.d, ho="6:00")
        r = speichern(self.db, self.d)
        papierkorb.wiederherstellen(self.db, nummer(self.db, self.d))
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(f.exception.status, 409)
        self.assertEqual(zeile(self.db, self.d)["ho"], 360)

    def test_wiederherstellen_ist_neue_aenderung_fuer_die_synchronisierung(self):
        speichern(self.db, self.d, ho="6:00")
        speichern(self.db, self.d)
        geloescht = self.db.saetze()[("tag", self.d.isoformat())]
        self.assertTrue(geloescht["geloescht"])
        papierkorb.wiederherstellen(self.db, nummer(self.db, self.d))
        neu = self.db.saetze()[("tag", self.d.isoformat())]
        self.assertFalse(neu["geloescht"])
        self.assertEqual(neu["wert"]["ho"], 360)
        self.assertNotEqual(neu["fassung"], geloescht["fassung"])
        self.assertFalse(any("papierkorb" in str(k) for k in self.db.saetze()))

    def test_eintrag_geloescht_dann_neuer_eintrag_gibt_409(self):
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 7, 0))
        stempel.stop(self.db, datetime(2030, 3, 5, 9, 0))
        stempel.start(self.db, "dst", datetime(2030, 3, 5, 10, 0))
        stempel.stop(self.db, datetime(2030, 3, 5, 12, 0))
        speichern(self.db, self.d, eintraege=[{"art": "ho", "kommen": "7:00", "gehen": "9:00", "pause": "0:00"}])
        nr = nummer(self.db, self.d)
        speichern(self.db, self.d, eintraege=[{"art": "ho", "kommen": "7:00", "gehen": "9:00", "pause": "0:00"},
                                              {"art": "dst", "kommen": "13:00", "gehen": "14:00", "pause": "0:00"}])
        vorher = zeile(self.db, self.d)
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, nr)
        self.assertEqual(f.exception.status, 409)
        self.assertEqual(zeile(self.db, self.d), vorher)
        self.assertEqual(len(stempel.eintraege(self.db, next(t for t in self.db.tage(2030) if t.datum == self.d))), 2)

    def test_gleittage_grenze_gilt_auch_beim_wiederherstellen(self):
        """Zählregel: höchstens gleittage_max Gleittage im Jahr. Inzwischen ist die Grenze mit anderen Tagen erreicht."""
        konfig.setzen({"gleittage_max": 1})
        self.addCleanup(konfig.zuruecksetzen)
        speichern(self.db, self.d, art="gleittag")
        speichern(self.db, self.d)
        speichern(self.db, date(2030, 3, 6), art="gleittag")
        try:
            papierkorb.wiederherstellen(self.db, nummer(self.db, self.d))
        except papierkorb.PapierkorbFehler:
            pass
        gleittage = [t.datum for t in self.db.tage(2030) if t.art == "gleittag"]
        self.assertLessEqual(len(gleittage), 1, gleittage)


class RouteUeberHttp(unittest.TestCase):
    """POST /api/papierkorb/wiederherstellen und GET /api/papierkorb über einen echten Dienst."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank und trägt den Schalttag 29.02.2032 ein."""
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.js("PUT", "/api/tag", {"datum": "2032-02-29", "ho": "6:00", "notiz": "Schalttag"})
        self.js("PUT", "/api/tag", {"datum": "2032-02-29"})
        self.nr = self.js("GET", "/api/papierkorb")[1]["eintraege"][0]["id"]

    def roh(self, methode, pfad, body=None, kopf=None):
        """Anfrage -> (Status, Körper als Bytes); Vorgabe JSON-Kopf ohne Origin."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            c.request(methode, pfad, body=body, headers={"Content-Type": "application/json"} if kopf is None else kopf)
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def js(self, methode, pfad, daten=None, kopf=None):
        """Wie roh mit JSON hin und zurück."""
        s, b = self.roh(methode, pfad, json.dumps(daten).encode() if daten is not None else None, kopf)
        return s, json.loads(b)

    def nichts_geaendert(self):
        """Tag weiter leer, Eintrag weiter im Papierkorb."""
        self.assertEqual(self.db.tage(2032), [])
        self.assertEqual([e["id"] for e in self.js("GET", "/api/papierkorb")[1]["eintraege"]], [self.nr])

    def test_ohne_content_type_abgelehnt(self):
        s, _ = self.roh("POST", "/api/papierkorb/wiederherstellen", json.dumps({"id": self.nr}).encode(), {})
        self.assertIn(s, (403, 415))
        self.nichts_geaendert()

    def test_fremde_origin_mit_json_kopf_abgelehnt(self):
        for origin in ("http://127.0.0.1.boese.example", "null", "http://localhost:1"):
            with self.subTest(origin=origin):
                s, _ = self.roh("POST", "/api/papierkorb/wiederherstellen", json.dumps({"id": self.nr}).encode(),
                                {"Content-Type": "application/json", "Origin": origin})
                self.assertEqual(s, 403)
        self.nichts_geaendert()

    def test_zu_grosse_anfrage_413(self):
        koerper = json.dumps({"id": self.nr, "x": "a" * (8 * 1024 * 1024)}).encode()
        try:
            s, _ = self.roh("POST", "/api/papierkorb/wiederherstellen", koerper)
        except (ConnectionError, OSError):
            s = 413                                     # Dienst darf die Verbindung nach der Ablehnung schließen
        self.assertEqual(s, 413)
        self.nichts_geaendert()

    def test_fehler_ohne_echo_der_eingabe(self):
        for nr in ("<script>alert(1)</script>", "9999999999999999999999", {"$gt": 0}):
            with self.subTest(nr=nr):
                s, r = self.js("POST", "/api/papierkorb/wiederherstellen", {"id": nr})
                self.assertEqual(s, 400)
                self.assertNotIn("script", r["fehler"])
                self.assertNotIn("99999", r["fehler"])
                self.assertNotIn("$gt", r["fehler"])
                self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])
        self.nichts_geaendert()

    def test_kaputtes_json_400(self):
        s, b = self.roh("POST", "/api/papierkorb/wiederherstellen", b"{id: 1")
        self.assertEqual(s, 400)
        self.assertFalse(any(x.encode() in b for x in INTERN), b)
        self.nichts_geaendert()

    def test_falsche_methode_aendert_nichts(self):
        for m, p in (("GET", "/api/papierkorb/wiederherstellen"), ("DELETE", "/api/papierkorb"), ("PUT", "/api/papierkorb")):
            with self.subTest(m=m, p=p):
                s, _ = self.roh(m, p, json.dumps({"id": self.nr}).encode())
                self.assertGreaterEqual(s, 400)
        self.nichts_geaendert()

    def test_liste_zeigt_notiz_als_daten_und_ohne_innere_spalten(self):
        [e] = self.js("GET", "/api/papierkorb")[1]["eintraege"]
        self.assertEqual(set(e), {"id", "datum", "zeit", "weg", "ho", "dst", "art", "notiz", "eintraege"})
        self.assertEqual((e["datum"], e["ho"], e["notiz"]), ("2032-02-29", 360, "Schalttag"))

    def test_wiederherstellen_ueber_http_und_zweimal_404(self):
        self.assertEqual(self.js("POST", "/api/papierkorb/wiederherstellen", {"id": self.nr}), (200, {"ok": True, "datum": "2032-02-29"}))
        self.assertEqual(self.db.tage(2032)[0].ho, 360)
        s, r = self.js("POST", "/api/papierkorb/wiederherstellen", {"id": self.nr})
        self.assertEqual(s, 404)
        self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])


if __name__ == "__main__":
    unittest.main()
