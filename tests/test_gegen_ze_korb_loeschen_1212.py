# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu N13 (Auftrag 12.12.2026): Einträge im Papierkorb einzeln sofort und unwiderruflich löschen, unabhängig vom bauenden Team geschrieben.
Kern papierkorb.endgueltig_loeschen(db, nr), Route POST /api/papierkorb/loeschen, Knopf „Endgültig löschen“ mit Rückfrage in sicherung.js.
Grenzfälle: Jahreswechsel, Schalttag, Feiertag, 0 Minuten, Mitternacht, Nummern ohne Sinn, Synchronisieren und Sicherung bringen nichts zurück,
Schreibzugriff nur mit JSON-Kopf und von der eigenen Seite, Fehler ohne Echo und ohne Interna."""
import contextlib
import http.client
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import konfig, papierkorb  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402

JETZT = datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc)
ROUTE = "/api/papierkorb/loeschen"
INTERN = ("Traceback", "File \"", "Error", "sqlite", ".py", "SELECT")
UNSINN = (None, "1", 1.5, True, False, -1, 0, 2 ** 63, 10 ** 30, [1], {"a": 1})


def texte_einsetzen(js: str) -> str:
    """Setzt die Text-Konstanten (const NAME = "…";) einer JS-Datei an ihren Verwendungen ein, damit die Prüfung den sichtbaren Text sieht;
    Texte stehen nach CLAUDE.md als Konstanten, nicht im Aufruf."""
    werte = dict(re.findall(r'^const ([A-Z][A-Z0-9_]*) = ("(?:[^"\x5c]|\x5c.)*");', js, re.M))
    for name, wert in werte.items():
        js = re.sub(r"\$\{" + name + r"\}", lambda _: wert[1:-1], js)
        js = re.sub(r"(?<!const )\b" + name + r"\b", lambda _: wert, js)
    return js


def speichern(db, d: date, **werte) -> dict:
    """PUT /api/tag wie die Oberfläche (mit Papierkorb und Rückgängig)."""
    return routen_zeiten.tag_mit_rueckgaengig(db, {"datum": d.isoformat(), **werte})


def ablegen(db, d: date, **werte) -> int:
    """Speichert den Tag d mit werte, leert ihn und liefert die Nummer des neuen Papierkorb-Eintrags."""
    speichern(db, d, **werte)
    speichern(db, d)
    return next(e["id"] for e in papierkorb.liste(db) if e["datum"] == d.isoformat())


def zeilen_in_tabelle(db) -> int:
    """Zahl der Zeilen in der Tabelle papierkorb (auch ausgeblendete)."""
    with db._c() as c:
        return c.execute("SELECT COUNT(*) FROM papierkorb").fetchone()[0]


class Kern(unittest.TestCase):
    """papierkorb.endgueltig_loeschen: löscht genau einen Eintrag, sofort und aus der Tabelle."""

    def setUp(self):
        """Frische Datenbank mit fester Uhr."""
        self.db = frisch()
        self.db.uhr = lambda: JETZT

    def test_grenztage_einzeln_endgueltig_weg(self):
        tage = {date(2030, 12, 31): {"ho": "6:00"}, date(2031, 1, 1): {"notiz": "Neujahr (Feiertag)"},
                date(2032, 2, 29): {"dst": "7:30", "notiz": "Schalttag"}, date(2030, 10, 3): {"ho": "2:00", "notiz": "Feiertag"},
                date(2030, 3, 5): {"ho": "0:00", "notiz": "0 Minuten"}, date(2030, 3, 7): {"art": "urlaub"}}
        for d, werte in tage.items():
            with self.subTest(d=d):
                nr = ablegen(self.db, d, **werte)
                vorher = zeilen_in_tabelle(self.db)
                papierkorb.endgueltig_loeschen(self.db, nr)
                self.assertFalse(any(e["id"] == nr for e in papierkorb.liste(self.db)))
                self.assertEqual(zeilen_in_tabelle(self.db), vorher - 1)       # gelöscht, nicht nur ausgeblendet

    def test_mitternacht_eintrag_endgueltig_weg(self):
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
        self.addCleanup(konfig.zuruecksetzen)
        d = date(2030, 12, 31)                                              # Nachtdienst über Silvester
        nr = ablegen(self.db, d, eintraege=[{"art": "dst", "kommen": "22:00", "gehen": "26:00", "pause": "0:00"}])
        papierkorb.endgueltig_loeschen(self.db, nr)
        self.assertEqual(papierkorb.liste(self.db), [])
        self.assertEqual(self.db.tage(2031), [])                            # der Folgetag bekommt nichts

    def test_nur_dieser_eintrag_andere_bleiben(self):
        d = date(2030, 3, 5)
        erster = ablegen(self.db, d, ho="6:00")
        zweiter = ablegen(self.db, d, ho="3:00")                            # derselbe Tag zweimal geleert
        dritter = ablegen(self.db, date(2030, 3, 4), dst="4:00")
        papierkorb.endgueltig_loeschen(self.db, zweiter)
        self.assertEqual(sorted(e["id"] for e in papierkorb.liste(self.db)), sorted([erster, dritter]))

    def test_tag_selbst_bleibt_unberuehrt(self):
        d = date(2030, 3, 5)
        nr = ablegen(self.db, d, ho="6:00")
        speichern(self.db, d, dst="2:00")                                   # inzwischen neu belegt
        papierkorb.endgueltig_loeschen(self.db, nr)
        [t] = [t for t in self.db.tage(2030) if t.datum == d]
        self.assertEqual((t.ho, t.dst), (0, 120))

    def test_danach_kein_wiederherstellen_und_kein_zweites_loeschen(self):
        nr = ablegen(self.db, date(2030, 3, 5), ho="6:00")
        papierkorb.endgueltig_loeschen(self.db, nr)
        for aufruf in (papierkorb.wiederherstellen, papierkorb.endgueltig_loeschen):
            with self.subTest(aufruf=aufruf.__name__), self.assertRaises(papierkorb.PapierkorbFehler) as f:
                aufruf(self.db, nr)
            self.assertEqual(f.exception.status, 404)
        self.assertEqual(self.db.tage(2030), [])

    def test_ungueltige_nummer_400_unbekannte_404(self):
        nr = ablegen(self.db, date(2030, 3, 5), ho="6:00")
        for unsinn in UNSINN:
            with self.subTest(nr=unsinn), self.assertRaises(papierkorb.PapierkorbFehler) as f:
                papierkorb.endgueltig_loeschen(self.db, unsinn)
            self.assertEqual(f.exception.status, 400)
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.endgueltig_loeschen(self.db, nr + 999)
        self.assertEqual(f.exception.status, 404)
        self.assertEqual([e["id"] for e in papierkorb.liste(self.db)], [nr])   # nichts verloren

    def test_nach_30_tagen_wie_nicht_da(self):
        nr = ablegen(self.db, date(2030, 3, 5), ho="6:00")
        self.db.uhr = lambda: JETZT + timedelta(days=papierkorb.TAGE, seconds=1)
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.endgueltig_loeschen(self.db, nr)
        self.assertEqual(f.exception.status, 404)

    def test_hat_beschreibung(self):
        doc = papierkorb.endgueltig_loeschen.__doc__ or ""
        for wort in ("400", "404"):
            self.assertIn(wort, doc)


class SyncUndSicherung(unittest.TestCase):
    """Endgültig gelöscht bleibt weg: keine Änderung für das Synchronisieren, nichts kommt über Sync oder Sicherung zurück."""

    def setUp(self):
        """Frische Datenbank mit fester Uhr und einem endgültig gelöschten Eintrag zum 29.02.2032."""
        self.db = frisch()
        self.db.uhr = lambda: JETZT
        self.d = date(2032, 2, 29)
        self.nr = ablegen(self.db, self.d, ho="6:00")
        self.saetze_vorher = self.db.saetze()
        papierkorb.endgueltig_loeschen(self.db, self.nr)

    def test_keine_neue_aenderung_fuer_das_synchronisieren(self):
        self.assertEqual(self.db.saetze(), self.saetze_vorher)
        self.assertFalse(any("papierkorb" in str(k) for k in self.db.saetze()))

    def test_fremder_stand_bringt_den_eintrag_nicht_zurueck(self):
        anderes = frisch()
        anderes.uhr = lambda: JETZT
        speichern(anderes, self.d, ho="6:00")
        speichern(anderes, self.d)                                          # dort liegt derselbe Tag noch im Papierkorb
        self.db.saetze_schreiben(anderes.saetze())
        self.assertEqual(papierkorb.liste(self.db), [])
        self.assertEqual(zeilen_in_tabelle(self.db), 0)

    def test_nicht_in_der_sicherung(self):
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        pfad = os.path.join(ordner, "download.db")
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        for datei in (pfad, self.db.sicherung(os.path.join(ordner, "nacht"))):
            with self.subTest(datei=datei), contextlib.closing(sqlite3.connect(datei)) as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM papierkorb").fetchone()[0], 0)


class RouteUeberHttp(unittest.TestCase):
    """POST /api/papierkorb/loeschen über einen echten Dienst. Der Körper trägt die Nummer als „id“ und „nr“, weil der Auftrag {nr} nennt,
    das Wiederherstellen aber {id} liest; so prüft der Test das Verhalten, nicht den Feldnamen."""

    def setUp(self):
        """Startet einen Server mit leerer Datenbank und legt den Schalttag 29.02.2032 in den Papierkorb."""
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

    def koerper(self, nr) -> bytes:
        """Anfrage-Körper mit der Nummer unter beiden Namen."""
        return json.dumps({"id": nr, "nr": nr}).encode()

    def noch_da(self):
        """Eintrag liegt weiter im Papierkorb."""
        self.assertEqual([e["id"] for e in self.js("GET", "/api/papierkorb")[1]["eintraege"]], [self.nr])

    def test_loescht_und_liste_ist_leer(self):
        s, r = self.js("POST", ROUTE, {"id": self.nr, "nr": self.nr})
        self.assertEqual(s, 200, r)
        self.assertEqual(self.js("GET", "/api/papierkorb")[1]["eintraege"], [])
        self.assertEqual(self.db.tage(2032), [])                            # der Tag bleibt leer
        s, r = self.js("POST", ROUTE, {"id": self.nr, "nr": self.nr})
        self.assertEqual(s, 404)
        self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])

    def test_ohne_json_kopf_abgelehnt(self):
        for kopf in ({}, {"Content-Type": "text/plain"}, {"Content-Type": "application/x-www-form-urlencoded"}):
            with self.subTest(kopf=kopf):
                s, _ = self.roh("POST", ROUTE, self.koerper(self.nr), kopf)
                self.assertIn(s, (403, 415))
        self.noch_da()

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({"Origin": "http://127.0.0.1.boese.example"}, {"Origin": "null"}, {"Origin": "http://localhost:1"},
                     {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                s, _ = self.roh("POST", ROUTE, self.koerper(self.nr), {"Content-Type": "application/json", **kopf})
                self.assertEqual(s, 403)
        self.noch_da()

    def test_ungueltige_nummer_400_ohne_echo(self):
        for nr in ("<script>alert(1)</script>", "9999999999999999999999", {"$gt": 0}, -1, 0, True, None, 1.5):
            with self.subTest(nr=nr):
                s, r = self.js("POST", ROUTE, {"id": nr, "nr": nr})
                self.assertEqual(s, 400)
                for echo in ("script", "99999", "$gt"):
                    self.assertNotIn(echo, r["fehler"])
                self.assertFalse(any(x in r["fehler"] for x in INTERN), r["fehler"])
        self.noch_da()

    def test_kaputtes_json_und_zu_gross(self):
        s, b = self.roh("POST", ROUTE, b"{nr: 1")
        self.assertEqual(s, 400)
        self.assertFalse(any(x.encode() in b for x in INTERN), b)
        try:
            s, _ = self.roh("POST", ROUTE, json.dumps({"id": self.nr, "nr": self.nr, "x": "a" * (8 * 1024 * 1024)}).encode())
        except (ConnectionError, OSError):
            s = 413                                                         # Dienst darf die Verbindung nach der Ablehnung schließen
        self.assertEqual(s, 413)
        self.noch_da()

    def test_get_loescht_nicht(self):
        s, _ = self.roh("GET", ROUTE)
        self.assertGreaterEqual(s, 400)
        self.noch_da()


class Oberflaeche(unittest.TestCase):
    """Knopf „Endgültig löschen“ je Zeile, Rückfrage über frage(..., true), Hilfe nennt es. Nur Quelltext; Aussehen prüft pruef_design."""

    @classmethod
    def setUpClass(cls):
        """Liest sicherung.js und hilfe.js."""
        with open(os.path.join(WURZEL, "app", "web", "seiten", "sicherung.js"), encoding="utf-8") as f:
            cls.sicherung = texte_einsetzen(f.read())
        with open(os.path.join(WURZEL, "app", "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            cls.hilfe = f.read()

    def test_knopf_route_und_rueckfrage(self):
        self.assertIn("Endgültig löschen", self.sicherung)
        self.assertIn('"/papierkorb/loeschen"', self.sicherung)
        self.assertTrue(re.search(r"frage\([^;]*nicht rückgängig[^;]*,\s*true\)", self.sicherung), "Rückfrage frage(..., true) mit „nicht rückgängig“ fehlt")

    def test_knopf_ist_gefahr_und_traegt_datum_fuer_screenreader(self):
        """Leitlinie katalog.md: Gefahr als Textknopf (gef oder knopf-weg), nicht Hauptknopf; Name für Screenreader mit Datum."""
        zeile = self.sicherung[self.sicherung.index("function papierkorbZeile"):]
        zeile = zeile[:zeile.index("\n}")]
        self.assertIn("Endgültig löschen", zeile)
        self.assertTrue(re.search(r'class="leise gef"[^>]*data-korb-weg', zeile), "Knopf nicht als Textknopf mit Gefahr-Klasse (leise gef)")
        self.assertTrue(re.search(r'aria-label="[^"]*de\(e\.datum\)[^"]*endgültig löschen"', zeile), "aria-label ohne Datum")

    def test_meldung_als_konstante(self):
        """Texte als Konstanten (CLAUDE.md): die Meldung nach dem Löschen steht nicht als Literal im Aufruf."""
        self.assertIn('const PAPIERKORB_GELOESCHT = "Eintrag vom {datum} endgültig gelöscht.";', self.sicherung)
        self.assertNotIn("toast(`Eintrag vom", self.sicherung)

    def test_hilfe_nennt_endgueltig_loeschen(self):
        self.assertTrue(re.search(r"Papierkorb[^`]*[Ee]ndgültig löschen", self.hilfe), "Hilfe nennt „Endgültig löschen“ beim Papierkorb nicht")


if __name__ == "__main__":
    unittest.main()
