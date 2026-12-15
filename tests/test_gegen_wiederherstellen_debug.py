# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Debugging Wiederherstellen (29.11.2026), unabhängig vom Team geschrieben.

Prüft die neue Formprüfung (_pruefe_form) von außen: Eine Sicherung mit den Tabellennamen der App, aber fremdem Aufbau, darf nicht
angenommen werden, wenn danach das Speichern oder das Rechnen scheitert. Dazu die Rundreise der eigenen Sicherung mit Grenzfällen
(Schaltjahr, Jahreswechsel, Feiertag, Teilzeit/Elternzeit, 0 Minuten, Arbeit bis kurz vor Mitternacht) und die Schutzregeln der
beiden Routen (JSON-Kopf, eigene Seite, Bestätigung, Namen statt Pfade, Fehler ohne Echo). Nur Wegwerf-Datenbanken, alle Daten erfunden."""
import base64
import http.client
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from datetime import date
from unittest import mock

import server
from daten import konfig, sicherung
from daten.db import Db, SICHERUNG_FREMD
from kern import bericht
from kern.regeln import Abschnitt
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)

TAG = ("datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '', "
       "notiz TEXT NOT NULL DEFAULT ''")
META = "CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);"
ZEITFORMAT = "hhmm"
PASSWORT = "Nur-ein-Test-2037"
GEHEIM = "geheimer-dateiname-<script>"           # darf in keiner Antwort wieder auftauchen

# Erlaubte Tabellennamen, aber eine Spalte mit anderem Typ (andere Affinität): Mit einer leeren Tabelle geht die Zeilenprüfung durch,
# danach speichert SQLite neue Zahlen als Text, und jede Rechnung bricht ab.
FREMDER_TYP = {
    "tag.ho als TEXT": f"CREATE TABLE tag ({TAG.replace('ho INTEGER', 'ho TEXT')}); {META}",
    "tag.dst als TEXT": f"CREATE TABLE tag ({TAG.replace('dst INTEGER', 'dst TEXT')}); {META}",
    "jahr.anspruch als TEXT": f"CREATE TABLE tag ({TAG}); {META} CREATE TABLE jahr (jahr INTEGER PRIMARY KEY, anspruch TEXT NOT NULL, "
                              "eigene_frei TEXT NOT NULL DEFAULT '[]');",
    "konto.tage als TEXT": f"CREATE TABLE tag ({TAG}); {META} CREATE TABLE konto (herkunft INTEGER PRIMARY KEY, tage TEXT NOT NULL);",
    "abschnitt.wochenstunden als TEXT": f"CREATE TABLE tag ({TAG}); {META} CREATE TABLE abschnitt (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                                        "von TEXT NOT NULL, bis TEXT NOT NULL, wochenstunden TEXT NOT NULL, art TEXT NOT NULL, arbeitstage TEXT NOT NULL);",
}

# Versteckte Regeln, die die Formprüfung trotz Tarnung finden muss
GETARNT = {
    "CHECK in einem Kommentar versteckt": f"CREATE TABLE tag ({TAG}, CHECK/**/(ho < 100)); {META}",
    "CHECK mit Klammern darin": f"CREATE TABLE tag ({TAG}, CHECK (length(datum) = 10)); {META}",
    "benannte CHECK-Regel": f"CREATE TABLE tag ({TAG}, CONSTRAINT x CHECK (ho >= 0)); {META}",
    "CHECK der Stempeluhr an fremder Tabelle": f"CREATE TABLE tag ({TAG}, id INTEGER CHECK (id = 1)); {META}",
    "eindeutiger Teil-Index": f"CREATE TABLE tag ({TAG}); {META} CREATE UNIQUE INDEX u ON tag (art) WHERE art <> '';",
    "Index über einen Ausdruck": f"CREATE TABLE tag ({TAG}); {META} CREATE INDEX a ON tag (ho + dst);",
    "Schlüssel aus zwei Spalten": f"CREATE TABLE tag (datum TEXT, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, "
                                  f"art TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '', PRIMARY KEY (datum, ho)); {META}",
    "Schlüssel auf einer anderen Spalte": f"CREATE TABLE tag (datum TEXT, ho INTEGER PRIMARY KEY, dst INTEGER NOT NULL DEFAULT 0, "
                                          f"art TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT ''); {META}",
    # SQLite speichert den Zeilenkommentar im Schema mit: der Text endet dann mit „)“ und Zeilenumbruch
    "WITHOUT ROWID mit Zeilenkommentar dahinter": f"CREATE TABLE tag ({TAG}) WITHOUT ROWID --)\n; {META}",
    "STRICT mit Zeilenkommentar dahinter": f"CREATE TABLE tag ({TAG}) STRICT --)\n; {META}",
    "erzeugte gespeicherte Spalte": f"CREATE TABLE tag ({TAG}, s INTEGER GENERATED ALWAYS AS (ho + dst) STORED); {META}",
}


def datei(pfad: str, sql: str) -> str:
    """SQLite-Datei mit dem Aufbau „sql“ unter „pfad“."""
    con = sqlite3.connect(pfad)
    try:
        con.executescript(sql)
        con.commit()
    finally:
        con.close()
    return pfad


def inhalt(pfad: str) -> dict:
    """Rohinhalt aller Tabellen (Nachweis „Bestand unverändert“)."""
    con = sqlite3.connect(pfad)
    try:
        namen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {n: sorted(con.execute(f"SELECT * FROM {n}").fetchall(), key=repr) for n in namen}
    finally:
        con.close()


def alles_schreiben(db: Db):
    """Schreibt über die Schnittstelle in jede Tabelle, die die Rechnung braucht."""
    db.tag_setzen(date(2026, 3, 2), 480, 60, "", "")
    db.jahr_setzen(2026, 30.0, [])
    db.konto_setzen(2025, 5.0)
    db.abschnitt_speichern(Abschnitt(date(2026, 7, 1), date(2026, 12, 31), 30.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
    db.meta_setzen("gleitzeit_start_min", 60)


def rechnen(db: Db) -> dict:
    """Was die Person sieht: Jahr mit Quote, Urlaub und Gleitzeit."""
    konfig.laden(db)
    jahre = sorted({t.datum.year for t in db.tage_alle()})
    return {"jahre": {j: bericht.jahr(db, j, ZEITFORMAT) for j in jahre}, "urlaub": {j: bericht.urlaub_stand(db, j) for j in jahre},
            "gleitzeit": bericht.gleitzeit(db, ZEITFORMAT)}


class Grundlage(unittest.TestCase):
    """Wegwerf-Ordner mit einer Ziel-Datenbank, die schon einen Tag hat."""

    def setUp(self):
        """Legt einen Wegwerf-Ordner mit einer Datenbank an, die schon einen Tag hat, und merkt den Ordner der Sicherungen."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(self.t.name, "zeiterfassung.db"))
        self.db.tag_setzen(date(2027, 1, 4), 300, 60, "", "Bestand")
        self.sicherungsordner = os.path.join(self.t.name, "sicherung")

    def pfad(self, name: str) -> str:
        """Datei im Wegwerf-Ordner."""
        return os.path.join(self.t.name, name)


class FremderSpaltentyp(Grundlage):
    """Wird eine Sicherung angenommen, muss danach Speichern und Rechnen gehen; sonst muss sie abgelehnt werden, ohne den Bestand zu ändern."""

    def test_fremder_spaltentyp_abgelehnt_oder_rechnet_danach(self):
        for name, sql in FREMDER_TYP.items():
            with self.subTest(fall=name):
                vorher = inhalt(self.db.pfad)
                quelle = datei(self.pfad(f"typ-{abs(hash(name))}.db"), sql)
                try:
                    self.db.wiederherstellen(quelle, self.sicherungsordner)
                except konfig.Meldung as e:
                    self.assertEqual(str(e), SICHERUNG_FREMD)
                    self.assertEqual(inhalt(self.db.pfad), vorher)
                    continue
                alles_schreiben(self.db)
                try:
                    rechnen(self.db)
                except TypeError as e:
                    self.fail(f"angenommen, danach bricht die Rechnung ab: {e!r}")

    def test_heutiger_typ_mit_leeren_tabellen_geht_durch(self):
        """Gegenprobe: dieselben Tabellen mit den Typen der App, leer, werden angenommen und rechnen."""
        sql = (f"CREATE TABLE tag ({TAG}); {META} CREATE TABLE jahr (jahr INTEGER PRIMARY KEY, anspruch REAL NOT NULL, "
               "eigene_frei TEXT NOT NULL DEFAULT '[]'); CREATE TABLE konto (herkunft INTEGER PRIMARY KEY, tage REAL NOT NULL);")
        self.db.wiederherstellen(datei(self.pfad("leer.db"), sql), self.sicherungsordner)
        alles_schreiben(self.db)
        self.assertIn(2026, rechnen(self.db)["jahre"])


class GetarnteRegeln(Grundlage):
    """Versteckte CHECK-Regeln, Indizes, Schlüssel und Zusätze: abgelehnt mit dem Text ohne Technik, Bestand und Sicherungsordner unverändert."""

    def test_getarnte_regeln_abgelehnt(self):
        for name, sql in GETARNT.items():
            with self.subTest(fall=name):
                vorher = inhalt(self.db.pfad), sorted(os.listdir(self.sicherungsordner)) if os.path.isdir(self.sicherungsordner) else []
                quelle = datei(self.pfad(f"tarn-{abs(hash(name))}.db"), sql)
                with self.assertRaises(konfig.Meldung) as e:
                    self.db.wiederherstellen(quelle, self.sicherungsordner)
                self.assertEqual(str(e.exception), SICHERUNG_FREMD)
                nachher = inhalt(self.db.pfad), sorted(os.listdir(self.sicherungsordner)) if os.path.isdir(self.sicherungsordner) else []
                self.assertEqual(nachher, vorher)

    def test_abschnitt_ohne_rowid_getarnt_abgelehnt_oder_speichern_geht(self):
        """Folge des getarnten WITHOUT ROWID: id ist dann kein Zeilenzähler mehr, jedes neue Arbeitszeit-Modell scheiterte (NOT NULL)."""
        sql = (f"CREATE TABLE tag ({TAG}); {META} CREATE TABLE abschnitt (id INTEGER PRIMARY KEY, von TEXT NOT NULL, bis TEXT NOT NULL, "
               "wochenstunden REAL NOT NULL, art TEXT NOT NULL, arbeitstage TEXT NOT NULL) WITHOUT ROWID --)\n;")
        quelle = datei(self.pfad("ohne-rowid.db"), sql)
        try:
            self.db.wiederherstellen(quelle, self.sicherungsordner)
        except konfig.Meldung as e:
            self.assertEqual(str(e), SICHERUNG_FREMD)
            return
        try:
            self.db.abschnitt_speichern(Abschnitt(date(2026, 7, 1), date(2026, 12, 31), 30.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        except sqlite3.DatabaseError as e:
            self.fail(f"angenommen, danach scheitert das Speichern: {e!r}")

    def test_kommentare_und_leerraum_der_app_bleiben_erlaubt(self):
        """Gegenprobe: Der Aufbau der App mit anderem Leerraum und Großschreibung ist keine fremde Form."""
        sql = ("create table tag (datum text primary key, ho integer not null default 0, dst integer not null default 0,\n"
               "   art text not null default '', notiz text not null default '');\n"
               "CREATE TABLE stempel (id INTEGER PRIMARY KEY CHECK(id=1), art TEXT NOT NULL, start TEXT NOT NULL);" + META)
        r = self.db.wiederherstellen(datei(self.pfad("leerraum.db"), sql), self.sicherungsordner)
        self.assertEqual(r["tage"], 0)


class RundreiseGrenzfaelle(Grundlage):
    """Die eigene Sicherung mit Grenzfällen: eingespielt in einen anderen Bestand rechnet sie genau wie das Original."""

    TAGE = [
        (date(2024, 2, 29), 480, 0, ""),          # Schaltjahr
        (date(2024, 12, 31), 0, 300, ""),         # Jahreswechsel
        (date(2025, 1, 1), 120, 0, ""),           # Feiertag mit Arbeit
        (date(2025, 1, 2), 240, 240, ""),         # HO und Büro an einem Tag
        (date(2025, 6, 2), 0, 0, "gleittag"),     # 0 Minuten Arbeit (ein ganz leerer Tag wird gar nicht gespeichert)
        (date(2025, 8, 4), 0, 0, "urlaub"),
        (date(2025, 12, 31), 1, 0, ""),
    ]

    def test_eigene_sicherung_rechnet_gleich(self):
        quelle_db = Db(self.pfad("original.db"))
        for d, ho, dst, art in self.TAGE:
            quelle_db.tag_setzen(d, ho, dst, art, "")
        quelle_db.tag_setzen(date(2026, 11, 26), 659, 0, "", "", 0, "", 1, 20 * 60, 23 * 60 + 59, 0)   # bis kurz vor Mitternacht
        quelle_db.jahr_setzen(2025, 30.0, [date(2025, 12, 24)])
        quelle_db.konto_setzen(2024, 5.0)
        quelle_db.abschnitt_speichern(Abschnitt(date(2025, 7, 1), date(2025, 12, 31), 30.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        quelle_db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 2, 28), 0.0, "elternzeit", ""))
        soll = rechnen(quelle_db)
        konfig.zuruecksetzen()
        with open(self.pfad("download.db"), "wb") as f:
            f.write(quelle_db.sicherung_bytes())
        r = self.db.wiederherstellen(self.pfad("download.db"), self.sicherungsordner)
        self.assertEqual(r["tage"], len(self.TAGE) + 1)
        self.assertEqual(rechnen(self.db), soll)
        self.assertNotIn(date(2027, 1, 4), [t.datum for t in self.db.tage_alle()])

    def test_stand_davor_liegt_im_sicherungsordner_und_ist_lesbar(self):
        quelle = datei(self.pfad("leer.db"), f"CREATE TABLE tag ({TAG}); {META}")
        r = self.db.wiederherstellen(quelle, self.sicherungsordner)
        davor = Db(os.path.join(self.sicherungsordner, r["davor"]))
        self.assertEqual([(t.datum, t.ho, t.dst) for t in davor.tage_alle()], [(date(2027, 1, 4), 300, 60)])


class Routen(unittest.TestCase):
    """Beide Routen zum Wiederherstellen: nur mit JSON-Kopf, von der eigenen Seite und bestätigt; Fehler ohne Echo, Bestand unverändert."""

    WEGE = ("/api/sicherung/wiederherstellen", "/api/handysicherung/wiederherstellen")

    def setUp(self):
        """Startet einen Server mit leerer Datenbank und räumt nach dem Test auf."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(konfig.zuruecksetzen)
        self.db.tag_setzen(date(2031, 2, 3), 480, 0, "", "Bestand")
        runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "gut.db")
            Db(p).tag_setzen(date(2024, 2, 29), 480, 0, "", "")
            with open(p, "rb") as f:
                self.gut = base64.b64encode(f.read()).decode()

    def senden(self, pfad: str, daten, kopf=None):
        """POST an den eigenen Dienst: (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        try:
            body = daten if isinstance(daten, bytes) else json.dumps(daten).encode()
            c.request("POST", pfad, body=body, headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def bestand(self):
        """Tage der Datenbank."""
        return [(t.datum, t.ho) for t in self.db.tage_alle()]

    def test_fremde_seite_und_ohne_json_kopf_abgelehnt(self):
        vorher = self.bestand()
        for weg in self.WEGE:
            for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                         {"Content-Type": "application/json", "Origin": "https://boese.example"}):
                with self.subTest(weg=weg, kopf=kopf), mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}):
                    s, _ = self.senden(weg, {"bestaetigt": True, "daten": self.gut, "passwort": PASSWORT}, kopf)
                    self.assertIn(s, (403, 415))
        self.assertEqual(self.bestand(), vorher)

    def test_ohne_bestaetigung_abgelehnt(self):
        vorher = self.bestand()
        for bestaetigt in (False, "true", 1, None):
            with self.subTest(bestaetigt=bestaetigt):
                s, _ = self.senden(self.WEGE[0], {"bestaetigt": bestaetigt, "daten": self.gut})
                self.assertEqual(s, 400)
        self.assertEqual(self.bestand(), vorher)

    def test_dateiname_als_pfad_abgelehnt_ohne_echo(self):
        vorher = self.bestand()
        for name in ("../zeiterfassung.db", "..\\zeiterfassung.db", os.path.join(self.ordner, "zeiterfassung.db"), GEHEIM):
            with self.subTest(name=name):
                s, antwort = self.senden(self.WEGE[0], {"bestaetigt": True, "datei": name})
                self.assertEqual(s, 400)
                self.assertNotIn(name, antwort)
                self.assertNotIn(self.ordner, antwort)
        self.assertEqual(self.bestand(), vorher)

    def test_kaputte_daten_ohne_echo_und_ohne_technik(self):
        vorher = self.bestand()
        faelle = {"kein Base64": GEHEIM, "leer": "", "Text statt Datenbank": base64.b64encode(GEHEIM.encode()).decode(),
                  "Liste": [GEHEIM], "Zahl": 10 ** 30}
        for weg in self.WEGE:
            for name, daten in faelle.items():
                with self.subTest(weg=weg, fall=name), mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}):
                    s, antwort = self.senden(weg, {"bestaetigt": True, "daten": daten, "passwort": PASSWORT})
                    self.assertEqual(s, 400)
                    for wort in (GEHEIM, "Traceback", "sqlite", "Error", self.ordner, ".py"):
                        self.assertNotIn(wort, antwort)
        self.assertEqual(self.bestand(), vorher)

    def test_kein_json_ergibt_400_ohne_aenderung(self):
        vorher = self.bestand()
        for roh in (b"{", b"[]", b"\xff\xfe", b"null"):
            with self.subTest(roh=roh):
                s, antwort = self.senden(self.WEGE[0], roh)
                self.assertEqual(s, 400)
                self.assertNotIn("Traceback", antwort)
        self.assertEqual(self.bestand(), vorher)

    def test_gute_sicherung_geht_ueber_die_route(self):
        """Gegenprobe: dieselbe Route nimmt eine gültige Sicherung an."""
        s, antwort = self.senden(self.WEGE[0], {"bestaetigt": True, "daten": self.gut})
        self.assertEqual(s, 200, antwort)
        self.assertEqual(self.bestand(), [(date(2024, 2, 29), 480)])


if __name__ == "__main__":
    unittest.main()
