# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Datenteil der Phase 2 (Team K2): Spalte abschnitt.tagesminuten (R4), eigene freie Tage mit Namen und Feiertags-Regeln (R4b),
neue Regeln und Module für Sonderurlaub und Kind krank (R5). Die Spalten tag.vermerk und tag.geprueft (Phase 2) liest die App seit 26.11.2026 nicht mehr.
Alle Daten sind erfunden. Erwartete Werte sind von Hand hergeleitet (Kommentar je Fall)."""
import contextlib
import glob
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import unittest.mock
from datetime import date, datetime, timedelta, timezone

from daten import sync
from daten import db as dbmod
from kern import feiertage
from daten import konfig
from kern import regeln
from daten import stempel
from daten.db import Db, pruefe_sicherung
from kern.regeln import Abschnitt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.…“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402

# Stand der Tabellen vor Phase 2 (App bis 19.11.2026): ohne abschnitt.tagesminuten; eigene freie Tage als Texte
ALT_SCHEMA = """
CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '',
                  notiz TEXT NOT NULL DEFAULT '', konto INTEGER NOT NULL DEFAULT 0, attest TEXT NOT NULL DEFAULT '', freigabe INTEGER NOT NULL DEFAULT 0,
                  kommen INTEGER NOT NULL DEFAULT -1, gehen INTEGER NOT NULL DEFAULT -1, pause INTEGER NOT NULL DEFAULT 0);
CREATE TABLE jahr (jahr INTEGER PRIMARY KEY, anspruch REAL NOT NULL, eigene_frei TEXT NOT NULL DEFAULT '[]', uebertrag REAL);
CREATE TABLE abschnitt (id INTEGER PRIMARY KEY AUTOINCREMENT, von TEXT NOT NULL, bis TEXT NOT NULL, wochenstunden REAL NOT NULL, art TEXT NOT NULL, arbeitstage TEXT NOT NULL);
CREATE TABLE konto (herkunft INTEGER PRIMARY KEY, tage REAL NOT NULL);
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE stempel (id INTEGER PRIMARY KEY CHECK (id = 1), art TEXT NOT NULL, start TEXT NOT NULL);
CREATE TABLE stand (art TEXT NOT NULL, schluessel TEXT NOT NULL, zeit TEXT NOT NULL, geraet TEXT NOT NULL, fassung TEXT NOT NULL,
                    geloescht INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (art, schluessel));
CREATE TABLE konflikt (art TEXT NOT NULL, schluessel TEXT NOT NULL, fremd TEXT NOT NULL, PRIMARY KEY (art, schluessel));
"""
NEUE_ARTEN_DA = "kind_krank" in regeln.ARTEN and "sonderurlaub_tag" in regeln.ARTEN
OHNE_NEUE_ARTEN = "wartet auf Team K1: regeln.ARTEN mit sonderurlaub_tag und kind_krank (R5)"
# sync.py ist für diesen Strang gesperrt: Die Tests laufen von selbst, sobald sync._wert_meta die Regel db.meta_eintrag_gueltig nutzt (Übergabe)
KOPF_IM_SYNC = hasattr(sync, "meta_eintrag_gueltig")
OHNE_KOPF_IM_SYNC = "wartet auf die Übergabe an sync._wert_meta: meta_eintrag_gueltig vor _text(v, 40) (Bedingung fürs Zusammenführen)"


def meta_satz(schluessel, v):
    """Ein Satz „meta“ wie aus der Datei eines anderen Geräts."""
    return {"art": "meta", "schluessel": schluessel, "wert": {"v": v}, "zeit": "", "geraet": "", "fassung": {"a" * 16: 1}}


def alte_db(pfad, sql=""):
    """Legt eine Datenbank im Stand vor Phase 2 an und führt danach „sql“ aus (Beispielzeilen)."""
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    con = sqlite3.connect(pfad)
    con.executescript(ALT_SCHEMA + sql)
    con.commit()
    con.close()
    return pfad


def spalten(pfad, tabelle):
    """Spaltennamen einer Tabelle direkt aus der Datei."""
    con = sqlite3.connect(pfad)
    try:
        return [r[1] for r in con.execute(f"PRAGMA table_info({tabelle})")]
    finally:
        con.close()


def roh(pfad, sql, *werte):
    """Alle Zeilen einer Abfrage direkt aus der Datei (ohne die App)."""
    con = sqlite3.connect(pfad)
    try:
        return con.execute(sql, werte).fetchall()
    finally:
        con.close()


def kopien(pfad):
    """Sicherungen „vor-umstellung-…“ neben der Datenbank."""
    ordner = os.path.join(os.path.dirname(pfad), "sicherung")
    return [n for n in os.listdir(ordner) if n.startswith("vor-umstellung-")] if os.path.isdir(ordner) else []


class Basis(unittest.TestCase):
    """Wegwerf-Ordner und eingebaute Regeln je Test."""
    def setUp(self):
        """Legt einen Wegwerf-Ordner an und setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def pfad(self, name="z.db"):
        """Liefert den Pfad einer Datenbank im Unterordner daten des Wegwerf-Ordners."""
        return os.path.join(self.t.name, "daten", name)


class TagesminutenSpalte(Basis):
    """R4: Spalte abschnitt.tagesminuten (Stunden je Tag, Weg 3) in Datenbank, Umstellung und Sicherung."""

    def test_neue_db_hat_spalte(self):
        self.assertIn("tagesminuten", spalten(Db(self.pfad()).pfad, "abschnitt"))

    def test_schreiben_und_lesen(self):
        # Mo 8 h, Di 6 h, Mi 4 h als Minuten: 8·60 = 480, 6·60 = 360, 4·60 = 240 (Summe 1080 = 18:00, Beispiel R4-1)
        db = Db(self.pfad())
        a = Abschnitt(date(2025, 9, 1), date(2025, 12, 31), 18, "teilzeit", "Mo,Di,Mi")
        a.tagesminuten = "Mo:480,Di:360,Mi:240"
        aid = db.abschnitt_speichern(a)
        self.assertEqual(db.abschnitte()[0].tagesminuten, "Mo:480,Di:360,Mi:240")
        b = db.abschnitte()[0]
        b.tagesminuten, b.arbeitstage = "Mo:480,Di:360", "Mo,Di"                              # Weg 3 speichert die Tage mit Minuten als Arbeitstage
        db.abschnitt_speichern(b)
        self.assertEqual(Db(db.pfad).abschnitte()[0].tagesminuten, "Mo:480,Di:360")         # aus der Datei, nicht aus dem Zwischenspeicher
        self.assertEqual(db.abschnitte()[0].id, aid)

    def test_ohne_feld_leer(self):
        # Abschnitt ohne Stunden je Tag (Weg 1 und 2, alle heutigen Aufrufer): gespeichert wird ""
        db = Db(self.pfad())
        db.abschnitt_speichern(Abschnitt(date(2025, 10, 1), date(2025, 10, 31), 30, "teilzeit", ""))
        self.assertEqual(db.abschnitte()[0].tagesminuten, "")

    def test_jahreswechsel_und_schaltjahr(self):
        # Abschnitt 01.12.2031–31.01.2032 gehört zu beiden Jahren; ein Abschnitt ab Di 29.02.2028 (Schaltjahr) trägt seine Minuten ebenso
        db = Db(self.pfad())
        for von, bis, tm, tage in ((date(2031, 12, 1), date(2032, 1, 31), "Mo:480,Di:360,Mi:240", "Mo,Di,Mi"), (date(2028, 2, 29), date(2028, 3, 31), "Di:360", "Di")):
            db.abschnitt_speichern(Abschnitt(von, bis, 0, "elternteilzeit", tage, tagesminuten=tm))
        self.assertEqual([a.tagesminuten for a in db.abschnitte(2031)], ["Mo:480,Di:360,Mi:240"])
        self.assertEqual([a.tagesminuten for a in db.abschnitte(2032)], ["Mo:480,Di:360,Mi:240"])
        self.assertEqual([a.tagesminuten for a in db.abschnitte(2028)], ["Di:360"])

    def test_speichern_tage_passen_zu_stunden(self):
        # Stunden je Tag für Mo und Di bei Arbeitstagen Mo,Di,Mi: Andere Geräte lehnten den Abschnitt im Sync ab, der Sync stünde still. Nichts gespeichert.
        db = Db(self.pfad())
        with self.assertRaises(ValueError):
            db.abschnitt_speichern(Abschnitt(date(2025, 9, 1), date(2025, 12, 31), 14, "teilzeit", "Mo,Di,Mi", tagesminuten="Mo:480,Di:360"))
        self.assertEqual((db.abschnitte(), db.saetze()), ([], {}))

    def test_db_umstellung_legt_sicherung_an(self):
        pfad = alte_db(self.pfad(), "INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage) VALUES ('2025-09-01','2025-12-31',21,'teilzeit','Mo,Di,Mi');")
        db = Db(pfad)
        self.assertEqual(len(kopien(pfad)), 1)
        kopie = os.path.join(os.path.dirname(pfad), "sicherung", kopien(pfad)[0])
        self.assertNotIn("tagesminuten", spalten(kopie, "abschnitt"))                       # die Kopie ist der Stand davor
        self.assertEqual(db.abschnitte()[0].tagesminuten, "")
        self.assertEqual(db.abschnitte()[0].arbeitstage, "Mo,Di,Mi")                         # Weg 2 bleibt unverändert
        Db(pfad)
        self.assertEqual(len(kopien(pfad)), 1)                                              # zweiter Start: keine weitere Kopie

    def test_umstellung_ohne_abschnitte_und_tage_ohne_sicherung(self):
        pfad = alte_db(self.pfad())
        Db(pfad)
        self.assertEqual(kopien(pfad), [])
        self.assertIn("tagesminuten", spalten(pfad, "abschnitt"))

    def test_umstellung_meldet_weg1(self):
        # R4: Abschnitte mit Wochenstunden > 0 und arbeitstage "" rechnen jetzt nach Weg 1 (Arbeitstage der Regeln). Die Umstellung nennt ihre Zahl
        # genau einmal im Protokoll des Dienstes: 30 h und 20 h ohne Tage = 2. Elternzeit mit 0 h (kein Soll, Weg 1 greift nicht) und Weg 2 (Mo,Di,Mi) zählen nicht.
        pfad = alte_db(self.pfad(), "INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage) VALUES "
                                    "('2025-10-01','2025-10-31',30,'teilzeit',''), ('2026-01-01','2026-03-31',20,'teilzeit',''), "
                                    "('2026-04-01','2026-06-30',0,'elternzeit',''), ('2026-07-01','2026-12-31',21,'teilzeit','Mo,Di,Mi');")
        with contextlib.redirect_stdout(aus := io.StringIO()):
            Db(pfad)
        self.assertEqual(aus.getvalue(), "2 Abschnitte ohne Arbeitstage rechnen jetzt mit den Arbeitstagen der Regeln\n")
        with contextlib.redirect_stdout(zweiter := io.StringIO()):
            Db(pfad)
        self.assertEqual(zweiter.getvalue(), "")                                                # zweiter Start: Spalte da, keine Meldung
        self.assertEqual([a.arbeitstage for a in Db(pfad).abschnitte()], ["", "", "", "Mo,Di,Mi"])   # Daten unverändert

    def test_umstellung_ohne_weg1_stumm(self):
        # nur Weg 2 (Mo,Di,Mi) und eine neue Datenbank: nichts zu melden
        pfad = alte_db(self.pfad(), "INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage) VALUES ('2025-09-01','2025-12-31',21,'teilzeit','Mo,Di,Mi');")
        with contextlib.redirect_stdout(aus := io.StringIO()):
            Db(pfad)
            Db(self.pfad("neu.db"))
        self.assertEqual(aus.getvalue(), "")

    def test_alte_sicherung_ohne_spalte_lesbar(self):
        pfad = alte_db(self.pfad("alt.db"), "INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage) VALUES ('2025-09-01','2025-12-31',21,'teilzeit','Mo,Di,Mi');"
                                            "INSERT INTO tag (datum, ho) VALUES ('2025-09-01', 420);")
        pruefe_sicherung(pfad)
        db = Db(self.pfad())
        db.wiederherstellen(pfad, os.path.join(self.t.name, "sicherung"))
        self.assertEqual(db.abschnitte()[0].tagesminuten, "")

    def test_sicherung_mit_tagesminuten(self):
        # gültig: Weg 3 wie Beispiel R4-1, ein Tag mit 0 Minuten (über Sync möglich, gilt als kein Arbeitstag), leer;
        # ungültig: Sa, über 600 Minuten an einem Tag, Tag doppelt, kein Doppelpunkt, Komma-Zahl, negativ, falscher Trenner, vierstellig, klein geschrieben
        for i, gut in enumerate(("Mo:480,Di:360,Mi:240", "Mo:480,Di:0,Mi:240", "")):
            with self.subTest(gut=gut):
                pruefe_sicherung(self.sicherung_mit(gut, f"g{i}.db"))
        for i, schlecht in enumerate(("Sa:480", "Mo:601", "Mo:480,Mo:60", "Mo480", "Mo:4,5", "Mo:-1", "Mo:480;Di:360", "Mo:0480", "mo:480", "Mo:480,Di:360")):   # zuletzt: Mi fehlt
            with self.subTest(schlecht=schlecht):
                with self.assertRaisesRegex(ValueError, "ungültigen Abschnitt"):
                    pruefe_sicherung(self.sicherung_mit(schlecht, f"s{i}.db"))

    def sicherung_mit(self, tagesminuten, name):
        """Sicherung im heutigen Format mit einem Abschnitt, dessen Stunden je Tag „tagesminuten“ sind."""
        pfad = self.pfad(name)
        db = Db(pfad)
        db.abschnitt_speichern(Abschnitt(date(2025, 9, 1), date(2025, 12, 31), 18, "teilzeit", "Mo,Di,Mi"))
        con = sqlite3.connect(pfad)
        con.execute("UPDATE abschnitt SET tagesminuten=?", (tagesminuten,))
        con.commit()
        con.close()
        return pfad


class TagesminutenLesen(unittest.TestCase):
    """R4: Format der Stunden je Tag „Mo:480,Di:360“ (Minuten je Wochentag), gemeinsam für Sicherung, Synchronisierung und Rechenkern."""

    def test_lesen(self):
        self.assertEqual(konfig.tagesminuten_lesen("Mo:480,Di:360,Mi:240"), {"Mo": 480, "Di": 360, "Mi": 240})
        self.assertEqual(konfig.tagesminuten_lesen(""), {})
        self.assertEqual(konfig.tagesminuten_lesen("Fr:0"), {"Fr": 0})                       # 0 aus Sync oder Sicherung: kein Arbeitstag, kein Fehler
        self.assertEqual(konfig.tagesminuten_lesen("Mo:600,Di:600,Mi:600,Do:600,Fr:600"), {t: 600 for t in konfig.WERKTAGE})   # 5 × 600 = 3000 ≤ 3600

    def test_pruefen_mit_arbeitstagen(self):
        # eine Prüfung für Speichern, Sicherung und Sync: Format wie lesen, Text bis 60 Zeichen, Tage genau die Arbeitstage (auch mit 0 Minuten)
        self.assertEqual(konfig.tagesminuten_pruefen("Mo:480,Di:0,Mi:240", "Mo,Di,Mi"), {"Mo": 480, "Di": 0, "Mi": 240})
        self.assertEqual(konfig.tagesminuten_pruefen("Di:360,Mo:480", "Mo,Di"), {"Di": 360, "Mo": 480})   # Reihenfolge egal
        self.assertEqual(konfig.tagesminuten_pruefen("", ""), {})                            # Weg 1
        self.assertEqual(konfig.tagesminuten_pruefen("", "Mo,Di"), {})                       # Weg 2
        for text, tage in (("Mo:480,Di:360", "Mo,Di,Mi"), ("Mo:480,Di:360,Mi:240", ""), ("Mo:480,Di:360,Mi:240", "Mo,Di"), ("Mo:480," * 10 + "Di:360", "Mo,Di"), ("Sa:480", "Sa")):
            with self.subTest(text=text, tage=tage), self.assertRaises(ValueError):
                konfig.tagesminuten_pruefen(text, tage)

    def test_fehler(self):
        for schlecht in ("Sa:480", "So:1", "Mo:601", "Mo:1,Mo:2", "Mo", "Mo:", ":480", "Mo:4,5", "Mo:-1", "Mo:480,", ",Mo:480", "Mo: 480", "Mo:0480", None, 480, ["Mo:480"]):
            with self.subTest(schlecht=schlecht):
                with self.assertRaises(ValueError):
                    konfig.tagesminuten_lesen(schlecht)


class EigeneFreiMitNamen(Basis):
    """R4b: einmalige eigene freie Tage je Jahr als Objekte {datum, name}; Leser der Tage bekommen weiter Daten."""

    def test_namen_speichern_und_lesen(self):
        db = Db(self.pfad())
        tage = [date(2027, 5, 7), date(2027, 12, 30)]
        db.jahr_setzen(2027, 30, tage, {date(2027, 12, 30): "Betriebsruhe"})
        self.assertEqual(db.eigene_feiertage(2027), [{"datum": date(2027, 5, 7), "name": ""}, {"datum": date(2027, 12, 30), "name": "Betriebsruhe"}])
        self.assertEqual(db.jahr_einstellung(2027)["eigene_frei"], tage)                    # bisherige Leser: Liste von Daten
        self.assertEqual(db.eigene_frei_tage(2027), set(tage))
        self.assertEqual(json.loads(roh(db.pfad, "SELECT eigene_frei FROM jahr")[0][0]),
                         [{"datum": "2027-05-07", "name": ""}, {"datum": "2027-12-30", "name": "Betriebsruhe"}])

    def test_ohne_namen_bleiben_vorhandene_namen(self):
        # Die Urlaub-Seite speichert ohne Namen: Namen bleibender Tage gehen nicht verloren, entfernte Tage verschwinden mit ihrem Namen
        db = Db(self.pfad())
        db.jahr_setzen(2027, 30, [date(2027, 5, 7), date(2027, 12, 30)], {date(2027, 5, 7): "Brückentag", date(2027, 12, 30): "Betriebsruhe"})
        db.jahr_setzen(2027, 28, [date(2027, 12, 30), date(2027, 12, 31)])
        self.assertEqual(db.eigene_feiertage(2027), [{"datum": date(2027, 12, 30), "name": "Betriebsruhe"}, {"datum": date(2027, 12, 31), "name": ""}])
        self.assertEqual(db.jahr_einstellung(2027)["anspruch"], 28.0)

    def test_jahr_ohne_zeile(self):
        db = Db(self.pfad())
        self.assertEqual(db.eigene_feiertage(2030), [])
        self.assertEqual(db.eigene_frei_tage(2030), set())

    def test_schaltjahr_und_jahreswechsel(self):
        # 29.02.2028 als einmaliger Tag; 31.12.2031 und 01.01.2032 gehören zu getrennten Jahren
        db = Db(self.pfad())
        db.jahr_setzen(2028, 30, [date(2028, 2, 29)], {date(2028, 2, 29): "Schalttag"})
        db.jahr_setzen(2031, 30, [date(2031, 12, 31)], {date(2031, 12, 31): "Silvester frei"})
        db.jahr_setzen(2032, 30, [date(2032, 1, 2)])
        self.assertEqual(db.eigene_feiertage(2028), [{"datum": date(2028, 2, 29), "name": "Schalttag"}])
        self.assertEqual(db.eigene_frei_tage(2031), {date(2031, 12, 31)})
        self.assertEqual(db.eigene_frei_tage(2032), {date(2032, 1, 2)})

    def test_db_umstellung_namen_legt_sicherung_an(self):
        pfad = alte_db(self.pfad(), """INSERT INTO jahr (jahr, anspruch, eigene_frei) VALUES (2023, 30, '["2023-05-19","2023-06-09"]');""")
        db = Db(pfad, "a" * 16)
        self.assertEqual(len(kopien(pfad)), 1)
        self.assertEqual(json.loads(roh(pfad, "SELECT eigene_frei FROM jahr")[0][0]), [{"datum": "2023-05-19", "name": ""}, {"datum": "2023-06-09", "name": ""}])
        self.assertEqual(roh(pfad, "SELECT * FROM stand"), [])                             # ohne Protokoll: zwei Geräte mit denselben alten Daten bleiben gleich
        self.assertEqual(db.jahr_einstellung(2023)["eigene_frei"], [date(2023, 5, 19), date(2023, 6, 9)])
        Db(pfad)
        self.assertEqual(len(kopien(pfad)), 1)

    def test_kaputtes_json_stoppt_den_start_nicht(self):
        pfad = alte_db(self.pfad(), "INSERT INTO jahr (jahr, anspruch, eigene_frei) VALUES (2023, 30, '[\"2023-05-19\"'), (2024, 30, '[\"2024-05-10\"]');")
        Db(pfad)
        self.assertEqual(roh(pfad, "SELECT eigene_frei FROM jahr WHERE jahr=2023")[0][0], '["2023-05-19"')   # bleibt, wie es ist
        self.assertEqual(json.loads(roh(pfad, "SELECT eigene_frei FROM jahr WHERE jahr=2024")[0][0]), [{"datum": "2024-05-10", "name": ""}])

    def test_alte_sicherung_eigene_frei_als_text(self):
        alt = alte_db(self.pfad("alt.db"), """INSERT INTO jahr (jahr, anspruch, eigene_frei) VALUES (2023, 30, '["2023-05-19"]');
                                             INSERT INTO tag (datum, ho) VALUES ('2023-05-22', 480);""")
        pruefe_sicherung(alt)
        db = Db(self.pfad())
        db.wiederherstellen(alt, os.path.join(self.t.name, "sicherung"))
        self.assertEqual(db.eigene_feiertage(2023), [{"datum": date(2023, 5, 19), "name": ""}])
        self.assertEqual(json.loads(roh(db.pfad, "SELECT eigene_frei FROM jahr")[0][0]), [{"datum": "2023-05-19", "name": ""}])

    def test_sicherung_mit_objekten(self):
        gut = [[{"datum": "2027-12-30", "name": "Betriebsruhe"}], [{"datum": "2027-12-30", "name": ""}], ["2027-12-30", {"datum": "2027-12-31", "name": "x" * 40}]]
        schlecht = [[{"datum": "2027-12-30", "name": "x" * 41}], [{"datum": "2027-12-30", "name": "Zeile\nzwei"}], [{"datum": "2027-12-30"}],
                    [{"datum": "2027-12-30", "name": "a", "mehr": 1}], [{"datum": "2027-02-30", "name": "a"}], [{"datum": "2027-12-30", "name": 5}],
                    [["2027-12-30", "a"]], [{"datum": {"datum": "2027-12-30"}, "name": "a"}], {"datum": "2027-12-30", "name": "a"}]
        for i, liste in enumerate(gut):
            with self.subTest(gut=liste):
                pruefe_sicherung(self.sicherung_mit(liste, f"g{i}.db"))
        for i, liste in enumerate(schlecht):
            with self.subTest(schlecht=liste):
                with self.assertRaisesRegex(ValueError, "ungültiges Urlaubsjahr"):
                    pruefe_sicherung(self.sicherung_mit(liste, f"s{i}.db"))

    def sicherung_mit(self, eigene_frei, name):
        """Sicherung im heutigen Format mit einem Jahr 2027, dessen eigene freie Tage „eigene_frei“ sind."""
        db = Db(self.pfad(name))
        db.jahr_setzen(2027, 30, [])
        con = sqlite3.connect(db.pfad)
        con.execute("UPDATE jahr SET eigene_frei=?", (json.dumps(eigene_frei),))
        con.commit()
        con.close()
        return db.pfad

    def test_sync_jahr_text_und_objekt(self):
        # Format 5: Die Namen wandern mit. Ein Gerät mit Format 4 schickt Texte, sie gelten als Objekte ohne Namen. Ergebnis immer Objekte nach Datum:
        # 02.01.2028 vor 29.02.2028 (Schaltjahr).
        from daten import sync
        a, b = Db(self.pfad("a.db"), "a" * 16), Db(self.pfad("b.db"), "b" * 16)
        a.jahr_setzen(2027, 30, [date(2027, 12, 30)], {date(2027, 12, 30): "Betriebsruhe"})
        self.assertEqual(a.saetze()[("jahr", "2027")]["wert"]["eigene_frei"], [{"datum": "2027-12-30", "name": "Betriebsruhe"}])
        sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(a)))
        self.assertEqual(b.eigene_feiertage(2027), [{"datum": date(2027, 12, 30), "name": "Betriebsruhe"}])
        self.assertEqual(b.jahr_einstellung(2027)["eigene_frei"], [date(2027, 12, 30)])
        wert = {"anspruch": 30, "eigene_frei": ["2028-02-29", {"datum": "2028-01-02", "name": "Brückentag"}], "uebertrag": None}
        self.assertEqual(sync._wert_jahr("2028", wert)["eigene_frei"], [{"datum": "2028-01-02", "name": "Brückentag"}, {"datum": "2028-02-29", "name": ""}])
        for falsch in ([{"datum": "2027-12-30", "name": "x" * 41}], [{"datum": "2027-12-30", "name": "Zeile\nzwei"}], [{"datum": "2027-12-30"}],
                       [{"datum": "2027-12-30", "name": "a", "mehr": 1}], [{"datum": "2027-02-30", "name": "a"}], [{"datum": "2027-12-30", "name": 5}],
                       [["2027-12-30", "a"]], [{"datum": {"datum": "2027-12-30"}, "name": "a"}]):
            with self.subTest(falsch=falsch), self.assertRaises((ValueError, TypeError)):          # beides: paket_lesen meldet „ungültig“
                sync._wert_jahr("2027", {**wert, "eigene_frei": falsch})


class AlteVermerkSpalten(Basis):
    """Spalten tag.vermerk und tag.geprueft (Phase 2 bis 26.11.2026): eine neue Datenbank legt sie nicht mehr an, eine alte behält sie ungelesen,
    und eine Sicherung mit beliebigem Inhalt darin lässt sich prüfen (der Vermerk fällt still weg)."""

    def tag(self, db, d):
        """Liefert den gespeicherten Tag zum Datum."""
        return next(t for t in db.tage(d.year) if t.datum == d)

    def test_neue_db_ohne_spalten(self):
        s = spalten(Db(self.pfad()).pfad, "tag")
        self.assertNotIn("vermerk", s)
        self.assertNotIn("geprueft", s)

    def test_db_umstellung_legt_sicherung_an(self):
        pfad = alte_db(self.pfad(), "INSERT INTO tag (datum, ho) VALUES ('2025-06-16', 480);")
        db = Db(pfad)
        self.assertEqual(len(kopien(pfad)), 1)
        self.assertEqual(self.tag(db, date(2025, 6, 16)).ho, 480)
        Db(pfad)
        self.assertEqual(len(kopien(pfad)), 1)

    def test_sicherung_mit_alten_spalten(self):
        alt = alte_db(self.pfad("alt.db"), "INSERT INTO tag (datum, ho) VALUES ('2025-06-16', 480);")
        pruefe_sicherung(alt)                                                               # alte Sicherung ohne die Spalten
        for vermerk, geprueft in (("dienstreise", 1), ("fortbildung", 0), ("", 0), ("urlaub", 0), ("", -1)):
            with self.subTest(vermerk=vermerk, geprueft=geprueft):
                pfad = self.pfad(f"v-{vermerk}-{geprueft}.db")
                db = Db(pfad)
                db.tag_setzen(date(2025, 6, 16), 480, 0, "", "")
                con = sqlite3.connect(pfad)
                con.execute("ALTER TABLE tag ADD COLUMN vermerk TEXT NOT NULL DEFAULT ''")
                con.execute("ALTER TABLE tag ADD COLUMN geprueft INTEGER NOT NULL DEFAULT 0")
                con.execute("UPDATE tag SET vermerk=?, geprueft=?", (vermerk, geprueft))
                con.commit()
                con.close()
                pruefe_sicherung(pfad)

    def test_mitternacht_und_schaltjahr(self):
        # Schicht am Di 29.02.2028 von 20:00 bis 26:00 (2 Uhr am Folgetag) bleibt ein Eintrag des Starttags
        db = Db(self.pfad())
        db.tag_setzen(date(2028, 2, 29), 360, 0, "", "", 0, "", 0, 20 * 60, 26 * 60, 0)
        t = self.tag(db, date(2028, 2, 29))
        self.assertEqual((t.kommen, t.gehen), (1200, 1560))
        self.assertEqual(db.tage(2028), [t])

    def test_sync_saetze_ohne_vermerk(self):
        db = Db(self.pfad(), "a" * 16)
        db.tag_setzen(date(2025, 6, 16), 480, 0, "", "")
        wert = db.saetze()[("tag", "2025-06-16")]["wert"]
        self.assertEqual(set(wert), set(dbmod.TAG_FELDER))
        self.assertFalse({"vermerk", "geprueft"} & set(wert))


class UhrSatzUmstellung(Basis):
    """Update mit laufender Uhr (Sync-Format 13, 16.12.2026): Der Start schreibt den Satz stempel_laufend bzw. löscht ungültige Uhr-Sätze
    nur nach einer Sicherung „vor-umstellung-…“ mit dem Stand davor; ohne solche Umstellung keine Kopie."""

    def alter_stand(self, uhr=True, satz=None):
        """Datenbank wie aus der Fassung vor Format 13: ein Tag, auf Wunsch eine heute laufende Uhr (nur Tabelle) und ein roher Uhr-Satz."""
        pfad = Db(self.pfad()).pfad
        with contextlib.closing(sqlite3.connect(pfad)) as c, c:
            c.execute("INSERT INTO tag (datum, ho) VALUES ('2026-12-14', 480)")
            if uhr:
                c.execute("INSERT INTO stempel (id,art,start) VALUES (1,'ho',?)", (datetime.now().replace(second=0, microsecond=0).isoformat(timespec="seconds"),))
            if satz is not None:
                c.execute("INSERT INTO meta (k,v) VALUES (?,?)", (stempel.UHR_META, satz))
        return pfad

    def satz(self, pfad):
        """Wert von stempel_laufend in der Datei pfad oder None."""
        r = roh(pfad, "SELECT v FROM meta WHERE k=?", stempel.UHR_META)
        return r[0][0] if r else None

    def test_satz_nachtragen_sichert_vorher(self):
        pfad = self.alter_stand()
        Db(pfad)
        self.assertIsNotNone(self.satz(pfad))
        self.assertEqual(len(kopien(pfad)), 1)
        self.assertIsNone(self.satz(os.path.join(os.path.dirname(pfad), "sicherung", kopien(pfad)[0])))   # die Kopie ist der Stand davor
        Db(pfad)
        self.assertEqual(len(kopien(pfad)), 1)                                              # zweiter Start: Satz da, keine weitere Kopie

    def test_ungueltiger_satz_sichert_vorher(self):
        pfad = self.alter_stand(uhr=False, satz="kaputt")
        Db(pfad)
        self.assertIsNone(self.satz(pfad))
        self.assertEqual(len(kopien(pfad)), 1)
        self.assertEqual(self.satz(os.path.join(os.path.dirname(pfad), "sicherung", kopien(pfad)[0])), "kaputt")

    def test_ungueltiger_satz_bei_laufender_uhr_wird_ersetzt(self):
        pfad = self.alter_stand(satz="kaputt")
        Db(pfad)
        self.assertTrue(stempel.satz_gueltig(self.satz(pfad)))
        self.assertEqual(len(kopien(pfad)), 1)

    def test_ohne_uhr_keine_sicherung(self):
        pfad = self.alter_stand(uhr=False)
        Db(pfad)
        self.assertEqual(kopien(pfad), [])

    def test_alte_uhr_ohne_satz_keine_sicherung(self):
        # eine Uhr von gestern bekommt keinen Satz (Db._uhr_satz_faellig), also ändert sich nichts
        pfad = self.alter_stand(uhr=False)
        with contextlib.closing(sqlite3.connect(pfad)) as c, c:
            c.execute("INSERT INTO stempel (id,art,start) VALUES (1,'ho',?)", ((datetime.now() - timedelta(days=2)).replace(microsecond=0).isoformat(),))
        Db(pfad)
        self.assertEqual((kopien(pfad), self.satz(pfad)), ([], None))


class SyncNeueFelder(Basis):
    """Format 5 (rechenkern.md 0, R4, R4b, funktionen.md 0.2): Namen der freien Tage und Stunden je Tag wandern in der Synchronisierung mit.
    Dateien älterer Geräte (bis Format 4) tragen sie nicht: Dann gelten Name "" und "" (wie kommen/gehen/pause bei Format 1). Vermerk und geprüft am Tag
    (Format 5 bis 8) fallen seit 26.11.2026 still weg (tests/test_ohne_vermerk.py)."""

    def setUp(self):
        """Legt zwei Datenbanken a und b an; a bekommt einen Tag, einen eigenen freien Tag mit Namen und einen Abschnitt mit Stunden je
        Tag."""
        super().setUp()
        from daten import sync
        self.sync = sync
        self.a, self.b = Db(self.pfad("a.db"), "a" * 16), Db(self.pfad("b.db"), "b" * 16)
        self.a.tag_setzen(date(2025, 6, 16), 480, 0, "", "")
        self.a.jahr_setzen(2025, 30, [date(2025, 12, 30)])
        self.a.abschnitt_speichern(Abschnitt(date(2025, 9, 1), date(2025, 12, 31), 18, "teilzeit", "Mo,Di,Mi"))
        self.holen(self.b, self.a)                                                             # B kennt jetzt denselben Stand
        # danach nur auf A: Name des freien Tags, Stunden je Tag
        self.a.jahr_setzen(2025, 30, [date(2025, 12, 30)], {date(2025, 12, 30): "Betriebsruhe"})
        a = self.a.abschnitte()[0]
        a.tagesminuten = "Mo:480,Di:360,Mi:240"
        self.a.abschnitt_speichern(a)

    def holen(self, nach, von):
        """„nach“ liest den Stand von „von“ über die Sync-Datei (paket, paket_lesen)."""
        return self.sync.zusammenfuehren(nach, self.sync.paket_lesen(self.sync.paket(von)))

    def pruefen(self, db):
        """Prüft, dass die Datenbank den Namen des freien Tages und die Stunden je Tag aus a trägt."""
        self.assertEqual(db.eigene_feiertage(2025), [{"datum": date(2025, 12, 30), "name": "Betriebsruhe"}])
        self.assertEqual(db.abschnitte()[0].tagesminuten, "Mo:480,Di:360,Mi:240")

    def test_format_11(self):
        # rechenkern.md 0: Geräte mit Format 10 bis 3 melden „bitte aktualisieren“ statt „ungültig“ (6: Unterschrift des Monatsnachweises, 7: Resturlaub behalten und Kappung der Gleitzeit, Zusatzurlaub, 8: Einträge je Tag, 9: Kürzung bei Elternzeit, 10: ignorierte Befunde von „Daten prüfen“, 11: Pause von Hand 0 je Eintrag, 12: Dienstbefreiung, 13: laufende Stempeluhr, 14: Urlaubsanspruch nach Regel, nur mit so einem Jahr in der Datei)
        self.assertEqual(self.sync.FORMAT, 14)
        self.assertEqual(json.loads(self.sync.paket(self.a))["format"], 13)

    def test_felder_wandern_mit(self):
        # Weg 3 auf B: Mi 03.09.2025 (kein Feiertag) Soll 240 = Mi 4 Stunden. Ginge tagesminuten verloren, rechnete B Weg 2: 18 h × 60 / 3 Tage = 360.
        self.holen(self.b, self.a)
        self.pruefen(self.b)
        self.assertEqual(regeln.tagessoll_min(date(2025, 9, 3), self.b.abschnitte()), 240)

    def test_gleicher_inhalt_fassungen_vereint(self):
        self.holen(self.a, self.b)                                                             # B ist älter: A behält alles
        self.pruefen(self.a)

    def test_fremder_eintrag_gewinnt_mit_seinen_feldern(self):
        # B übernimmt den Stand von A und ändert dieselben Einträge (HO 420 statt 480, Anspruch 28, Abschnitt bis 30.11. statt 31.12.),
        # die neuen Felder schreibt B mit. A übernimmt die Einträge von B samt Feldern.
        self.holen(self.b, self.a)
        self.b.tag_setzen(date(2025, 6, 16), 420, 0, "", "")
        self.b.jahr_setzen(2025, 28, [date(2025, 12, 30)])                                     # ohne Namen: B behält „Betriebsruhe“
        b = self.b.abschnitte()[0]
        self.b.abschnitt_speichern(Abschnitt(b.von, date(2025, 11, 30), 18, "teilzeit", "Mo,Di,Mi", b.id, b.tagesminuten))
        self.holen(self.a, self.b)
        self.assertEqual((self.a.tage(2025)[0].ho, self.a.jahr_einstellung(2025)["anspruch"], self.a.abschnitte()[0].bis), (420, 28.0, date(2025, 11, 30)))
        self.pruefen(self.a)

    def test_andere_arbeitstage_ohne_stunden_je_tag(self):
        # B speichert den Abschnitt mit Mo,Di und ohne Stunden je Tag (Weg 2): A übernimmt genau das
        self.holen(self.b, self.a)
        b = self.b.abschnitte()[0]
        self.b.abschnitt_speichern(Abschnitt(b.von, b.bis, 18, "teilzeit", "Mo,Di", b.id))
        self.holen(self.a, self.b)
        self.assertEqual((self.a.abschnitte()[0].arbeitstage, self.a.abschnitte()[0].tagesminuten), ("Mo,Di", ""))

    def datei(self, von, aendern, art):
        """Inhalt der Sync-Datei von „von“, in dem „aendern“ den Wert jedes Eintrags der Art „art“ ändert."""
        d = json.loads(self.sync.paket(von))
        for s in d["saetze"]:
            if s["art"] == art:
                aendern(s["wert"])
        return d

    def test_sync_ohne_feld_angenommen(self):
        # Datei eines Geräts mit Format 4 (neuere Fassung als A): ohne tagesminuten, freie Tage als Texte.
        # Die Datei gilt; die fehlenden Felder sind Name "" und "". Mi 03.09.2025 rechnet dann Weg 2: 18 h × 60 / 3 = 360.
        self.holen(self.b, self.a)
        self.b.tag_setzen(date(2025, 6, 16), 420, 0, "", "")
        self.b.jahr_setzen(2025, 28, [date(2025, 12, 30)])
        b = self.b.abschnitte()[0]
        self.b.abschnitt_speichern(Abschnitt(b.von, date(2025, 11, 30), 18, "teilzeit", "Mo,Di,Mi", b.id))
        d = json.loads(self.sync.paket(self.b))
        d["format"] = 4
        for s in d["saetze"]:
            w = s["wert"]
            if s["art"] == "jahr":
                w["eigene_frei"] = [x["datum"] for x in w["eigene_frei"]]
            elif s["art"] == "abschnitte":
                for a in w["liste"]:
                    del a["tagesminuten"]
        self.sync.zusammenfuehren(self.a, self.sync.paket_lesen(json.dumps(d).encode()))
        self.assertEqual(self.a.tage(2025)[0].ho, 420)
        self.assertEqual(self.a.eigene_feiertage(2025), [{"datum": date(2025, 12, 30), "name": ""}])
        self.assertEqual((self.a.abschnitte()[0].bis, self.a.abschnitte()[0].tagesminuten), (date(2025, 11, 30), ""))
        self.assertEqual(regeln.tagessoll_min(date(2025, 9, 3), self.a.abschnitte()), 360)

    def test_sync_null_minuten_angenommen(self):
        # 0 Minuten an einem gewählten Tag (R4: aus Sync oder Sicherung kein Arbeitstag): Mo 01.09.2025 Soll 480, Di 02.09.2025 Soll 0
        d = self.datei(self.a, lambda w: w["liste"][0].update(tagesminuten="Mo:480,Di:0,Mi:240"), "abschnitte")
        self.sync.zusammenfuehren(self.b, self.sync.paket_lesen(json.dumps(d).encode()))
        self.assertEqual(self.b.abschnitte()[0].tagesminuten, "Mo:480,Di:0,Mi:240")
        self.assertEqual([regeln.tagessoll_min(date(2025, 9, t), self.b.abschnitte()) for t in (1, 2)], [480, 0])

    def test_alter_konflikt_anderes_geraet(self):
        # Offene Konflikte aus der Zeit vor Format 5 tragen die neuen Felder nicht. „Anderes Gerät“ nimmt den Eintrag ganz: HO 420, Weg 2.
        f = {"zeit": "2025-06-16T08:00:00+00:00", "geraet": "c" * 16, "fassung": {"c" * 16: 1}}
        tag = self.a.saetze()[("tag", "2025-06-16")]["wert"]
        liste = [{k: v for k, v in a.items() if k != "tagesminuten"} for a in self.a.saetze()[dbmod.ABSCHNITTE]["wert"]["liste"]]
        self.a.konflikte_aendern({("tag", "2025-06-16"): {**f, "wert": {**tag, "ho": 420}}, dbmod.ABSCHNITTE: {**f, "wert": {"liste": liste}}})
        for art, schluessel in (("tag", "2025-06-16"), dbmod.ABSCHNITTE):
            self.sync.entscheiden(self.a, art, schluessel, self.sync.DORT)
        self.assertEqual((self.a.tage(2025)[0].ho, self.a.abschnitte()[0].tagesminuten), (420, ""))

    def test_sync_falsches_format_abgelehnt(self):
        # Stunden je Tag: falsches Format, Sa, über 600, doppelter Tag, andere Tage als arbeitstage (Mo,Di,Mi), kein Text, zu lang.
        falsch = [("abschnitte", lambda w, x=x: w["liste"][0].update(tagesminuten=x))
                  for x in ("Mo480", "Sa:480", "Mo:601", "Mo:480,Mo:60", "Mo:480,Di:360", "Mo:480,Di:360,Mi:240,Do:60", 480, None, "Mo:480," * 10 + "Di:360,Mi:240")]
        for art, aendern in falsch:
            d = self.datei(self.a, aendern, art)
            with self.subTest(d=[s["wert"] for s in d["saetze"] if s["art"] == art]):
                with self.assertRaises(self.sync.SyncFehler) as f:
                    self.sync.paket_lesen(json.dumps(d).encode())
                self.assertEqual(str(f.exception), self.sync.UNGUELTIG)


class UmstellungGleichzeitig(Basis):
    """Zwei Db-Objekte öffnen dieselbe alte Datei gleichzeitig (z. B. Server-Thread und Nachtsicherung): jede Umstellung läuft fehlerfrei."""

    def test_zwei_db_objekte(self):
        for runde in range(8):
            pfad = alte_db(self.pfad(f"r{runde}.db"), """INSERT INTO tag (datum, ho) VALUES ('2025-06-16', 480);
                INSERT INTO jahr (jahr, anspruch, eigene_frei) VALUES (2025, 30, '["2025-12-30"]');
                INSERT INTO abschnitt (von,bis,wochenstunden,art,arbeitstage) VALUES ('2025-09-01','2025-12-31',30,'teilzeit','');""")
            start, fehler = threading.Barrier(2), []

            def oeffnen():
                """Wartet auf das Startsignal, öffnet die Datenbank und merkt jeden Fehler."""
                start.wait()
                try:
                    Db(pfad)
                except Exception as e:                                                       # jeder Fehler eines Fadens zählt
                    fehler.append(e)
            faeden = [threading.Thread(target=oeffnen) for _ in range(2)]
            for f in faeden:
                f.start()
            for f in faeden:
                f.join()
            with self.subTest(runde=runde):
                self.assertEqual(fehler, [])
                db = Db(pfad)
                self.assertEqual(db.eigene_feiertage(2025), [{"datum": date(2025, 12, 30), "name": ""}])
                self.assertEqual((db.abschnitte()[0].tagesminuten, db.tage(2025)[0].ho), ("", 480))
                self.assertLessEqual(1, len(kopien(pfad)))


    def test_spalte_kommt_dazwischen(self):
        # erzwungene Reihenfolge des Wettlaufs: Diese Verbindung sieht die Spalte noch nicht, ein anderes Db-Objekt legt sie genau vor dem
        # eigenen ALTER TABLE an. Ohne Duldung bräche der Start mit „duplicate column name“ ab.
        pfad = alte_db(self.pfad())

        class Dazwischen(sqlite3.Connection):
            """Verbindung, die vor jedem ALTER TABLE dieselbe Spalte über eine zweite Verbindung anlegt."""
            def execute(self, sql, *werte):
                """Lässt vor jedem ALTER TABLE eine zweite Verbindung denselben Befehl ausführen, dann den eigenen."""
                if sql.startswith("ALTER TABLE"):
                    andere = sqlite3.connect(pfad)
                    andere.execute(sql)
                    andere.commit()
                    andere.close()
                return super().execute(sql, *werte)
        con = sqlite3.connect(pfad, factory=Dazwischen)
        try:
            name, typ = dbmod.TAGESMINUTEN_SPALTE
            dbmod._spalte_ergaenzen(con, "abschnitt", name, typ)                                # von der anderen Verbindung angelegt: kein Fehler
            self.assertIn(name, spalten(pfad, "abschnitt"))
        finally:
            con.close()
        con = sqlite3.connect(pfad)
        try:
            with self.assertRaises(sqlite3.OperationalError):                                 # andere Fehler bleiben Fehler
                dbmod._spalte_ergaenzen(con, "fehlt", "x", "TEXT")
        finally:
            con.close()

    def test_fruehe_sicherung_ohne_spalten_im_wettlauf(self):
        # Fund 16: Eine frühe Sicherung ohne uebertrag, konto, attest, freigabe und Uhrzeiten öffnet auch, wenn ein anderes Db-Objekt jede Spalte
        # genau vor dem eigenen ALTER TABLE anlegt. Die Werte bleiben, die neuen Spalten tragen ihre Vorgaben.
        fehlend = (("jahr", "uebertrag"), ("tag", "konto"), ("tag", "attest"), ("tag", "freigabe"), ("tag", "kommen"), ("tag", "gehen"), ("tag", "pause"))
        pfad = alte_db(self.pfad(), "INSERT INTO tag (datum, ho) VALUES ('2025-06-16', 480); INSERT INTO jahr (jahr, anspruch) VALUES (2025, 30);"
                       + "".join(f"ALTER TABLE {t} DROP COLUMN {s};" for t, s in fehlend))
        verbinden = sqlite3.connect

        class Dazwischen(sqlite3.Connection):
            """Verbindung, die vor jedem ALTER TABLE dieselbe Spalte über eine zweite Verbindung anlegt."""
            def execute(self, sql, *werte):
                """Lässt vor jedem ALTER TABLE eine zweite Verbindung denselben Befehl ausführen, dann den eigenen."""
                if sql.startswith("ALTER TABLE"):
                    andere = verbinden(pfad)
                    andere.execute(sql)
                    andere.commit()
                    andere.close()
                return super().execute(sql, *werte)
        with unittest.mock.patch.object(dbmod.sqlite3, "connect", lambda p, *a, **k: verbinden(p, *a, factory=Dazwischen, **k)):
            Db(pfad)
        for tabelle, spalte in fehlend:
            self.assertIn(spalte, spalten(pfad, tabelle))
        self.assertEqual(roh(pfad, "SELECT ho, konto, attest, freigabe, kommen, gehen, pause FROM tag"), [(480, 0, "", 0, -1, -1, 0)])
        self.assertEqual(roh(pfad, "SELECT anspruch, uebertrag FROM jahr"), [(30.0, None)])

    def test_fruehe_sicherung_ohne_spalten_wiederherstellen(self):
        # Fund 16: Dieselbe frühe Sicherung lässt sich einspielen; Spalten und Werte wie beim Öffnen.
        fehlend = (("jahr", "uebertrag"), ("tag", "konto"), ("tag", "attest"), ("tag", "freigabe"), ("tag", "kommen"), ("tag", "gehen"), ("tag", "pause"))
        alt = alte_db(self.pfad("alt.db"), "INSERT INTO tag (datum, ho) VALUES ('2025-06-16', 480); INSERT INTO jahr (jahr, anspruch) VALUES (2025, 30);"
                      + "".join(f"ALTER TABLE {t} DROP COLUMN {s};" for t, s in fehlend))
        db = Db(self.pfad())
        db.wiederherstellen(alt, os.path.join(self.t.name, "sicherung"))
        for tabelle, spalte in fehlend:
            self.assertIn(spalte, spalten(db.pfad, tabelle))
        self.assertEqual(roh(db.pfad, "SELECT ho, konto, attest, freigabe, kommen, gehen, pause FROM tag"), [(480, 0, "", 0, -1, -1, 0)])
        self.assertEqual(roh(db.pfad, "SELECT anspruch, uebertrag FROM jahr"), [(30.0, None)])


class KonfigNeueRegeln(Basis):
    """R4b und R5: Regeln kind_krank_max, feiertage_eigen, feiertage_aus, Modus ab_datum_folgend, neue Module."""

    def test_kind_krank_max(self):
        # Regelwert 10 (§ 45 Abs. 2 SGB V, Grundregel), Grenzen 0 bis 70; das Limit folgt im leeren Profil dem Gesetz (N5): 2026 gilt 15
        self.assertEqual(konfig.STANDARD["kind_krank_max"], konfig.KIND_KRANK_GESETZ_GRUND)
        self.assertEqual(konfig.CFG["kind_krank_max"], 10)
        self.assertEqual(regeln.kind_krank_max(2026), 15)
        self.assertEqual(konfig.pruefen({"kind_krank_max": 0}), {"kind_krank_max": 0})
        self.assertEqual(konfig.pruefen({"kind_krank_max": "15"}), {"kind_krank_max": 15})
        self.assertEqual(konfig.pruefen({"kind_krank_max": 70}), {"kind_krank_max": 70})
        for schlecht in (71, -1, "zehn", None):
            with self.subTest(schlecht=schlecht):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.pruefen({"kind_krank_max": schlecht})

    def test_kind_krank_vorgabe_gesetzlich_je_jahr(self):
        # Belegt (Stand 19.11.2026): § 45 Abs. 2 SGB V 10 Tage je Kind und Elternteil; Abs. 2a befristet 15 für 2026, laut BMG auch 2024 und 2025.
        # 2027 ist keine Verlängerung beschlossen: wieder 10. Jahre außerhalb der Tabelle (2023, 2028) = Grundregel, kein belegter Rechtsstand.
        # Schaltjahr 2024 und Jahreswechsel 2026/2027 als Grenzen.
        erwartet = {2023: 10, 2024: 15, 2025: 15, 2026: 15, 2027: 10, 2028: 10}
        self.assertEqual({j: konfig.kind_krank_vorgabe(j, "gesetzlich") for j in erwartet}, erwartet)
        self.assertTrue(all(0 <= konfig.kind_krank_vorgabe(j, "gesetzlich") <= konfig.GRENZEN["kind_krank_max"][1] for j in range(1970, 2201)))   # immer innerhalb der Regel

    def test_kind_krank_max_je_jahr(self):
        # 2026 gilt die befristete Erhöhung (15), ab 2027 wieder 10: über Regel-Versionen ab dem 01.01.
        konfig.aendern({"kind_krank_max": 15}, "ab_datum", "2026-01-01")
        konfig.aendern({"kind_krank_max": 10}, "ab_datum", "2027-01-01")
        self.assertEqual((konfig.fuer(date(2025, 12, 31))["kind_krank_max"], konfig.fuer(date(2026, 1, 1))["kind_krank_max"],
                          konfig.fuer(date(2026, 12, 31))["kind_krank_max"], konfig.fuer(date(2027, 1, 1))["kind_krank_max"]), (10, 15, 15, 10))

    def test_module(self):
        self.assertEqual((konfig.MODULE["sonderurlaub"], konfig.MODULE["kind_krank"], konfig.MODULE["monatsnachweis"]),
                         ("Sonderurlaub", "Kind krank", "Monatsnachweis"))
        self.assertEqual(konfig.pruefen({"module_aus": ["kind_krank", "monatsnachweis", "sonderurlaub"]})["module_aus"],
                         [m for m in konfig.MODULE if m in ("kind_krank", "monatsnachweis", "sonderurlaub")])
        for name, p in konfig.PROFILE_FEST.items():                                          # ab Werk in allen mitgelieferten Profilen an
            with self.subTest(profil=name):                                                  # Monatsnachweis nur bei „Nur Büro“ (MonatsnachweisNurBuero)
                self.assertFalse({"sonderurlaub", "kind_krank", "dienstbefreiung"} & set(p["werte"]["module_aus"]))

    def test_feiertag_namen_gleich_feiertage(self):
        # alle Namen, die feiertage._feiertage in irgendeinem Bundesland und Jahr liefert (Frauentag in MV erst ab 2023), plus Mariä Himmelfahrt (Bayern-Schalter)
        namen = {n for bl in konfig.BUNDESLAENDER for j in (2022, 2024, 2025) for n in feiertage._feiertage(j, bl).values()} | {"Mariä Himmelfahrt"}
        self.assertEqual(set(konfig.FEIERTAG_NAMEN), namen)
        self.assertEqual(len(konfig.FEIERTAG_NAMEN), 18)                                     # 9 bundesweit + 9 je Land (von Hand gezählt)

    def test_feiertage_eigen_gueltig(self):
        self.assertEqual(konfig.STANDARD["feiertage_eigen"], [])
        self.assertEqual(konfig.pruefen({"feiertage_eigen": [["12-30", "Betriebsruhe"], ["02-29", " Schalttag "]]}),
                         {"feiertage_eigen": [["02-29", "Schalttag"], ["12-30", "Betriebsruhe"]]})   # 29.02. erlaubt (gilt nur in Schaltjahren), nach Tag sortiert
        self.assertEqual(konfig.pruefen({"feiertage_eigen": [("05-20", "x" * 40)]}), {"feiertage_eigen": [["05-20", "x" * 40]]})
        zwanzig = [[f"01-{t:02d}", f"Tag {t}"] for t in range(1, 21)]
        self.assertEqual(len(konfig.pruefen({"feiertage_eigen": zwanzig})["feiertage_eigen"]), 20)

    def test_feiertage_eigen_fehler(self):
        einundzwanzig = [[f"01-{t:02d}", f"Tag {t}"] for t in range(1, 22)]
        for schlecht in (einundzwanzig, [["13-01", "a"]], [["02-30", "a"]], [["00-10", "a"]], [["1-5", "a"]], [["12-30", "x" * 41]], [["12-30", ""]], [["12-30", "   "]],
                         [["12-30", "Zeile\nzwei"]], [["12-30", "a"], ["12-30", "b"]], [["12-30"]], [["12-30", "a", "b"]], ["12-30"], [[["12-30"], "a"]],
                         [["12-30", ["a"]]], "12-30", {"12-30": "a"}, None, [[1230, "a"]]):
            with self.subTest(schlecht=schlecht):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.pruefen({"feiertage_eigen": schlecht})

    def test_feiertage_eigen_fehler_ohne_echo(self):
        """Fehlermeldungen ohne Echo: Ein falscher Tag (bis 8 MB aus Import oder Anfrage) steht nicht in der Meldung, nur die Nummer des Eintrags."""
        with self.assertRaises(konfig.KonfigFehler) as fehler:
            konfig.pruefen({"feiertage_eigen": [["12-30", "a"], ["<x>" * 1000, "a"]]})
        self.assertNotIn("<x>", str(fehler.exception))
        self.assertIn("Eintrag 2", str(fehler.exception))

    def test_feiertage_aus(self):
        self.assertEqual(konfig.STANDARD["feiertage_aus"], [])
        # gespeichert in der Reihenfolge von FEIERTAG_NAMEN (Lauf durchs Jahr): gleiche Wahl ergibt auf zwei Geräten denselben Text
        self.assertEqual(konfig.pruefen({"feiertage_aus": ["Allerheiligen", "Fronleichnam"]}), {"feiertage_aus": ["Fronleichnam", "Allerheiligen"]})
        for schlecht in (["Fasching"], ["Fronleichnam", "Fronleichnam"], "Fronleichnam", [["Fronleichnam"]], [None], None):
            with self.subTest(schlecht=schlecht):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.pruefen({"feiertage_aus": schlecht})
        # gespeichert (Datenbank, anderes Gerät mit neuerer Version): unbekannte Namen überspringen statt alle Regeln zu verwerfen
        self.assertEqual(konfig.pruefen({"feiertage_aus": ["Fasching", "Fronleichnam"]}, gespeichert=True), {"feiertage_aus": ["Fronleichnam"]})

    def test_ab_datum_folgend(self):
        # Version ab 01.07.2027 (Wochenstunden 30) besteht schon; „12-30“ ab 2027 gilt auch dort, deren Wochenstunden bleiben, die Zeit davor bleibt ohne
        konfig.aendern({"wochenstunden": 30}, "ab_datum", "2027-07-01")
        konfig.aendern({"feiertage_eigen": [["12-30", "Betriebsruhe"]]}, "ab_datum_folgend", "2027-01-01")
        self.assertEqual(konfig.fuer(date(2026, 12, 30))["feiertage_eigen"], [])
        self.assertEqual(konfig.fuer(date(2027, 1, 1))["feiertage_eigen"], [["12-30", "Betriebsruhe"]])
        self.assertEqual(konfig.fuer(date(2027, 12, 30))["feiertage_eigen"], [["12-30", "Betriebsruhe"]])
        self.assertEqual((konfig.fuer(date(2027, 1, 1))["wochenstunden"], konfig.fuer(date(2027, 12, 30))["wochenstunden"]), (40.0, 30.0))
        # eine spätere Version mit eigenem Wert wird überschrieben (Abwahl gilt ab dem Jahr für alle Folgejahre)
        konfig.aendern({"feiertage_aus": ["Allerheiligen"]}, "ab_datum", "2028-01-01")
        konfig.aendern({"feiertage_aus": ["Fronleichnam"]}, "ab_datum_folgend", "2027-01-01")
        self.assertEqual(konfig.fuer(date(2028, 6, 1))["feiertage_aus"], ["Fronleichnam"])
        self.assertEqual(konfig.fuer(date(2028, 6, 1))["wochenstunden"], 30.0)
        self.assertEqual(konfig.fuer(date(2026, 6, 1))["feiertage_aus"], [])
        with self.assertRaises(konfig.KonfigFehler):
            konfig.aendern({"feiertage_aus": ["Fronleichnam"]}, "ab_datum_folgend", None)

    def test_regeln_wandern_ueber_die_datenbank(self):
        # gespeichert und neu geladen (Weg der Synchronisierung über meta „konfig“)
        db = Db(self.pfad())
        konfig.aendern({"feiertage_eigen": [["12-30", "Betriebsruhe"]], "feiertage_aus": ["Fronleichnam"], "kind_krank_max": 15}, "ab_datum_folgend", "2027-01-01")
        konfig.speichern(db)
        konfig.zuruecksetzen()
        konfig.laden(db)
        w = konfig.fuer(date(2027, 5, 27))
        self.assertEqual((w["feiertage_eigen"], w["feiertage_aus"], w["kind_krank_max"]), ([["12-30", "Betriebsruhe"]], ["Fronleichnam"], 15))


class NeueArtenDaten(Basis):
    """R5: Tage der Arten „Sonderurlaub“ und „Kind krank“ in Datenbank und Sicherung (ganzer Tag, Prüfung gegen regeln.ARTEN)."""

    @unittest.skipUnless(NEUE_ARTEN_DA, OHNE_NEUE_ARTEN)
    def test_sicherung_mit_neuen_arten(self):
        # Kind krank Di 29.02.2028 (Schaltjahr, Faschingsdienstag ist Arbeitstag), Sonderurlaub Mi 31.12.2031 vor dem Jahreswechsel
        pfad = self.pfad("neu.db")
        db = Db(pfad)
        db.tag_setzen(date(2028, 2, 29), 0, 0, "kind_krank", "")
        db.tag_setzen(date(2031, 12, 31), 0, 0, "sonderurlaub_tag", "")
        pruefe_sicherung(pfad)
        self.assertEqual([t.art for t in db.tage_alle()], ["kind_krank", "sonderurlaub_tag"])

    def test_unbekannte_art_abgelehnt(self):
        # die Abschnitt-Art „sonderurlaub“ (ohne Bezüge, 0 h) ist keine Tag-Art
        pfad = self.pfad("alt.db")
        db = Db(pfad)
        db.tag_setzen(date(2025, 6, 16), 0, 0, "urlaub", "")
        con = sqlite3.connect(pfad)
        con.execute("UPDATE tag SET art='sonderurlaub'")
        con.commit()
        con.close()
        with self.assertRaisesRegex(ValueError, "ungültigen Tag"):
            pruefe_sicherung(pfad)



# Datensatz B aus rechenkern.md 10 (R6): ab Mo 16.06.2025, HO 300:00, Büro 240:00, Urlaub 12, Gleittage 3, Krank 4, Kind krank 0, Gleitzeit +12:30
START_B = {"ab": "2025-06-16", "ho_min": 18000, "dst_min": 14400, "urlaub": 12, "gleittage": 3, "krank": 4, "kind_krank": 0, "gleitzeit_min": 750, "freizeit_min": 0}
NULL_START = {"ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}


def startwerte(**werte):
    """Startwerte mit lauter 0 und den genannten Feldern."""
    return {**NULL_START, **werte}


class StartwerteSpeicher(Basis):
    """R6, Speicher: Meta-Schlüssel „startwerte“ (neun Felder als JSON), Prüfung der Grenzen beim Setzen, gilt nur im Jahr von „ab“,
    Startstände von Gleitzeit- und Freizeitkonto mit und ohne „ab“, Sicherung vorher, eine Transaktion."""

    def setUp(self):
        """Legt eine leere Datenbank an."""
        super().setUp()
        self.db = Db(self.pfad())

    def test_ohne_startwerte(self):
        # ohne Schlüssel: keine Startwerte, Konten wie heute aus gleitzeit_start_min / freizeit_start_min (fehlend = 0)
        self.assertIsNone(self.db.startwerte_lesen())
        self.assertIsNone(self.db.startwerte_jahr(2025))
        self.assertEqual((self.db.startkonto("gleitzeit"), self.db.startkonto("freizeit")), (0, 0))

    def test_setzen_und_lesen_datensatz_b(self):
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        sw = self.db.startwerte_lesen()
        self.assertEqual(sw.ab, date(2025, 6, 16))
        self.assertEqual((sw.ho_min, sw.dst_min, sw.urlaub, sw.gleittage, sw.krank, sw.kind_krank, sw.gleitzeit_min, sw.freizeit_min),
                         (18000, 14400, 12, 3, 4, 0, 750, 0))
        text = self.db.meta_lesen(konfig.STARTWERTE)
        self.assertEqual(json.loads(text), START_B)                                           # genau die neun Felder
        self.assertLessEqual(len(text), konfig.STARTWERTE_TEXT_MAX)
        self.assertEqual(text, json.dumps(START_B, sort_keys=True, separators=(",", ":")))    # gleiche Werte ergeben auf jedem Gerät denselben Text

    def test_ab_heute_erlaubt_zukunft_fehler(self):
        self.db.startwerte_setzen(startwerte(ab="2025-06-16"), heute=date(2025, 6, 16))
        with self.assertRaises(konfig.KonfigFehler) as f:
            self.db.startwerte_setzen(startwerte(ab="2025-06-17"), heute=date(2025, 6, 16))
        self.assertEqual(str(f.exception), konfig.STARTWERTE_ZUKUNFT)                         # ein Text für db und bericht (Fund Doppeltes, Stufe c)
        self.assertEqual(konfig.STARTWERTE_ZUKUNFT, "Erfassung gültig ab: nicht in der Zukunft")
        self.assertEqual(self.db.startwerte_lesen().ab, date(2025, 6, 16))                   # nichts geschrieben

    def test_ohne_heute_keine_pruefung_gegen_die_uhr(self):
        # Sync und Sicherung prüfen nur 1970–2200 (fremde Uhr): ein Datum nach heute ist dort kein Fehler
        self.db.startwerte_setzen(startwerte(ab="2199-12-31"))
        self.assertEqual(self.db.startwerte_lesen().ab, date(2199, 12, 31))

    def test_gilt_nur_im_jahr_des_datums(self):
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        self.assertEqual(self.db.startwerte_jahr(2025).urlaub, 12)
        self.assertIsNone(self.db.startwerte_jahr(2024))
        self.assertIsNone(self.db.startwerte_jahr(2026))                                    # Jahreswechsel: 2026 ohne Startwerte

    def test_jahreswechsel_ab_31_12(self):
        # ab Mi 31.12.2025: Stand bis 30.12. gilt nur 2025; Werktage 01.01.–30.12.2025 reichen weit über 30 Tage
        self.db.startwerte_setzen(startwerte(ab="2025-12-31", urlaub=30), heute=date(2026, 1, 2))
        self.assertEqual(self.db.startwerte_jahr(2025).urlaub, 30)
        self.assertIsNone(self.db.startwerte_jahr(2026))

    def test_start_am_01_01_nur_gleitzeit(self):
        # ab 01.01.: kein Tag davor, also alle Felder 0; der Gleitzeit-Saldo (Übertrag aus dem Vorjahr, auch negativ) ist erlaubt
        self.db.startwerte_setzen(startwerte(ab="2026-01-01", gleitzeit_min=-300), heute=date(2026, 1, 1))
        self.assertEqual(self.db.startkonto("gleitzeit"), -300)
        for feld in ("ho_min", "dst_min", "urlaub", "gleittage", "krank", "kind_krank"):
            with self.subTest(feld=feld), self.assertRaisesRegex(konfig.KonfigFehler, "01.01."):
                self.db.startwerte_setzen(startwerte(ab="2026-01-01", **{feld: 1}), heute=date(2026, 1, 1))

    def test_schaltjahr_29_februar(self):
        # ab Di 29.02.2028 (Faschingsdienstag). Kalendertage davor 31 + 28 = 59, also HO + Büro ≤ 59 × 1440 = 84960.
        # Werktage 01.01.–28.02.2028: Januar Mo–Fr 21 (03.–07., 10.–14., 17.–21., 24.–28., 31.), Februar 20 (01.–04., 07.–11., 14.–18., 21.–25., 28.)
        # = 41, ohne Heilige Drei Könige (Do 06.01.; Neujahr ist ein Samstag) = 40 als Obergrenze für Urlaub + Gleittage + Krank + Kind krank
        heute = date(2028, 3, 1)
        self.db.startwerte_setzen(startwerte(ab="2028-02-29", ho_min=42480, dst_min=42480, urlaub=20, gleittage=10, krank=10), heute=heute)
        with self.assertRaisesRegex(konfig.KonfigFehler, "1416"):                              # 84960 Minuten = 1416 Stunden
            self.db.startwerte_setzen(startwerte(ab="2028-02-29", ho_min=42481, dst_min=42480), heute=heute)
        with self.assertRaisesRegex(konfig.KonfigFehler, "höchstens 40 Tage"):
            self.db.startwerte_setzen(startwerte(ab="2028-02-29", urlaub=21, gleittage=10, krank=10), heute=heute)
        self.assertEqual(self.db.startwerte_lesen().urlaub, 20)                               # der Fehler hat nichts geändert

    def test_eigener_freier_tag_senkt_die_obergrenze(self):
        # wie oben, dazu ein eigener freier Tag Mo 10.01.2028 (Werktag): 40 − 1 = 39
        self.db.jahr_setzen(2028, 30, [date(2028, 1, 10)])
        heute = date(2028, 3, 1)
        self.db.startwerte_setzen(startwerte(ab="2028-02-29", urlaub=39), heute=heute)
        with self.assertRaisesRegex(konfig.KonfigFehler, "höchstens 39 Tage"):
            self.db.startwerte_setzen(startwerte(ab="2028-02-29", urlaub=40), heute=heute)

    def test_teilzeit_und_elternzeit_aendern_die_obergrenze_nicht(self):
        # Werktage zählen unabhängig von Teilzeit-Arbeitstagen und Elternzeit (regeln.ist_werktag): wieder 40 wie oben
        self.db.abschnitt_speichern(Abschnitt(date(2028, 1, 1), date(2028, 1, 31), 20, "teilzeit", "Mo,Di"))
        self.db.abschnitt_speichern(Abschnitt(date(2028, 2, 1), date(2028, 2, 28), 0, "elternzeit", ""))
        self.db.startwerte_setzen(startwerte(ab="2028-02-29", urlaub=40), heute=date(2028, 3, 1))
        self.assertEqual(self.db.startwerte_lesen().urlaub, 40)

    def test_gleittage_und_kind_krank_grenze_des_jahres(self):
        # Voreinstellungen: gleittage_max 20, Kind krank 2025 gesetzlich 15 (N5); ab 01.12.2025 hat genug Werktage davor
        heute = date(2025, 12, 2)
        self.db.startwerte_setzen(startwerte(ab="2025-12-01", gleittage=20, kind_krank=15), heute=heute)
        with self.assertRaisesRegex(konfig.KonfigFehler, "Gleittage: höchstens 20"):
            self.db.startwerte_setzen(startwerte(ab="2025-12-01", gleittage=21), heute=heute)
        with self.assertRaisesRegex(konfig.KonfigFehler, "Kind krank: höchstens 15"):
            self.db.startwerte_setzen(startwerte(ab="2025-12-01", kind_krank=16), heute=heute)

    def test_format_fehler_nichts_geschrieben(self):
        falsch = {"Bool": {**START_B, "urlaub": True}, "Kommazahl": {**START_B, "ho_min": 1.5}, "Text": {**START_B, "krank": "4"},
                  "negativ": {**START_B, "krank": -1}, "Feld fehlt": {k: v for k, v in START_B.items() if k != "krank"},
                  "Feld zu viel": {**START_B, "x": 0}, "Datum kurz": {**START_B, "ab": "2025-6-16"}, "1969": {**START_B, "ab": "1969-12-31"},
                  "2201": {**START_B, "ab": "2201-01-01"}, "Konto zu groß": {**START_B, "gleitzeit_min": 60000},
                  "Konto zu klein": {**START_B, "freizeit_min": -60000}, "kein Objekt": ["2025-06-16"]}
        for name, werte in falsch.items():
            with self.subTest(name), self.assertRaises(konfig.KonfigFehler):
                self.db.startwerte_setzen(werte)
        self.assertIsNone(self.db.meta_lesen(konfig.STARTWERTE))
        self.db.startwerte_setzen({**START_B, "gleitzeit_min": 59999, "freizeit_min": -59999})   # 999:59 ist die Grenze
        self.assertEqual(self.db.startkonto("freizeit"), -59999)

    def test_lesen_text_ueber_300_zeichen(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.startwerte_lesen(json.dumps(START_B) + " " * 300)
        with self.assertRaises(konfig.KonfigFehler):
            konfig.startwerte_lesen("[" * 140 + "]" * 140)                                      # verschachtelt, aber kürzer als 300: Fehler, kein Absturz

    def test_unlesbarer_text_gilt_als_ohne(self):
        self.db.meta_setzen(konfig.STARTWERTE, "{kaputt")
        self.assertIsNone(self.db.startwerte_lesen())

    def test_loeschen_schreibt_konten_in_einem_schritt(self):
        # Löschen: der Aufrufer (woche) rechnet die Startstände so, dass die Konten heute gleich bleiben; db schreibt sie mit dem Löschen zusammen
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        self.db.startwerte_setzen(None, konten={"gleitzeit_start_min": 510, "freizeit_start_min": -60})
        self.assertIsNone(self.db.startwerte_lesen())
        self.assertEqual((self.db.startkonto("gleitzeit"), self.db.startkonto("freizeit")), (510, -60))
        self.assertTrue(self.db.saetze()[("meta", konfig.STARTWERTE)]["geloescht"])           # die Löschung wandert zu den anderen Geräten

    def test_konten_nur_bekannte_schluessel(self):
        with self.assertRaises(konfig.KonfigFehler):
            self.db.startwerte_setzen(None, konten={"konfig": 1})
        with self.assertRaises(konfig.KonfigFehler):
            self.db.startwerte_setzen(None, konten={"gleitzeit_start_min": True})

    def test_uebertrag_wird_mit_festgeschrieben(self):
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20), uebertrag=(2025, 5))
        self.assertEqual(self.db.jahr_einstellung(2025)["uebertrag"], 5.0)

    def test_eine_transaktion(self):
        # ein Fehler in den Konten lässt auch Startwerte und Übertrag ungeschrieben
        with self.assertRaises(konfig.KonfigFehler):
            self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20), uebertrag=(2025, 5), konten={"gleitzeit_start_min": "x"})
        self.assertIsNone(self.db.startwerte_lesen())
        self.assertIsNone(self.db.jahr_einstellung(2025)["uebertrag"])

    def test_sicherung_vorher(self):
        ordner = os.path.join(os.path.dirname(self.db.pfad), "sicherung")
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        self.db.startwerte_setzen(startwerte(ab="2025-07-01"), heute=date(2025, 7, 2))      # in derselben Sekunde: keine Kopie überschrieben
        kopien = sorted(n for n in os.listdir(ordner) if n.startswith("vor-startwerte-"))
        self.assertEqual(len(kopien), 2)
        staende = [roh(os.path.join(ordner, n), "SELECT v FROM meta WHERE k=?", konfig.STARTWERTE) for n in kopien]
        self.assertIn([], staende)                                                           # die erste Kopie ist der Stand vor allen Startwerten

    def test_gemerkte_summen_nach_sync(self):
        # Startwerte von einem anderen Gerät: ebenfalls ALLES (Frage K1, Stufe c; Wiederherstellen ruft _geaendert() ohne Tag)
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        satz = self.db.saetze()[("meta", konfig.STARTWERTE)]
        ziel = Db(self.pfad("ziel.db"))
        gen = ziel.gen
        ziel.saetze_schreiben({("meta", konfig.STARTWERTE): satz})
        self.assertEqual(ziel.geaendert_seit(gen), dbmod.ALLES)

    def test_gemerkte_summen_nach_aenderung(self):
        # Startwerte ändern, was vor „ab“ zählt: alle gemerkten Summen gelten nicht mehr (ALLES), anders als meta_setzen (KEIN_TAG)
        gen = self.db.gen
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        self.assertEqual(self.db.geaendert_seit(gen), dbmod.ALLES)

    def test_startkonto_mit_und_ohne_ab(self):
        self.db.meta_setzen("gleitzeit_start_min", 510)
        self.assertEqual(self.db.startkonto("gleitzeit"), 510)
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        self.assertEqual(self.db.startkonto("gleitzeit"), 750)                               # mit „ab“ gilt der Wert im JSON, nicht der alte Schlüssel
        self.db.startkonto_setzen("gleitzeit", 780)
        self.db.startkonto_setzen("freizeit", 120)
        sw = self.db.startwerte_lesen()
        self.assertEqual((sw.gleitzeit_min, sw.freizeit_min, sw.ab), (780, 120, date(2025, 6, 16)))
        self.assertEqual(self.db.meta_lesen("gleitzeit_start_min"), "510")                    # der alte Schlüssel bleibt unberührt
        with self.assertRaises(konfig.KonfigFehler):
            self.db.startkonto_setzen("gleitzeit", 60000)                                       # über 999:59
        with self.assertRaises(KeyError):
            self.db.startkonto("urlaub")

    def test_startkonto_setzen_ohne_ab(self):
        self.db.startkonto_setzen("freizeit", -45)
        self.assertEqual((self.db.meta_lesen("freizeit_start_min"), self.db.startwerte_lesen()), ("-45", None))

    def test_sync_startwerte_rundlauf(self):
        # Gerät B übernimmt „ab“ und gleitzeit_min aus einem Satz; ein älterer gleitzeit_start_min von B wirkt nicht mehr
        from daten import sync
        b = Db(self.pfad("b.db"), "b" * 16)
        b.meta_setzen("gleitzeit_start_min", 999)
        self.db.geraet = "a" * 16
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(self.db)))
        self.assertEqual(b.startwerte_lesen(), self.db.startwerte_lesen())
        self.assertEqual(b.startkonto("gleitzeit"), 750)

    def test_sync_startwerte_ungueltig(self):
        from daten import sync

        def satz(v):
            """Liefert einen Sync-Satz für den Meta-Schlüssel startwerte mit dem Wert v."""
            return {"art": "meta", "schluessel": "startwerte", "wert": {"v": v}, "zeit": "", "geraet": "", "fassung": {"a" * 16: 1}}
        gut = json.dumps(START_B)
        self.assertEqual(sync.satz_pruefen(satz(gut))[1]["wert"], {"v": gut})                # länger als 40 Zeichen und trotzdem gültig
        for name, v in {"über 300 Zeichen": gut + " " * 300, "Feld fehlt": json.dumps({k: w for k, w in START_B.items() if k != "krank"}),
                        "Feld zu viel": json.dumps({**START_B, "x": 1}), "Text statt Zahl": json.dumps({**START_B, "urlaub": "12"}),
                        "Bool": json.dumps({**START_B, "urlaub": True}), "kein Text": 5}.items():
            with self.subTest(name), self.assertRaises(ValueError):
                sync.satz_pruefen(satz(v))
        paket = json.dumps({"format": sync.FORMAT, "geraet": "a" * 16, "saetze": [satz(gut + " " * 300)]}).encode()
        with self.assertRaises(sync.SyncFehler):                                    # die ganze Datei wird abgelehnt, die App läuft weiter
            sync.paket_lesen(paket)

    def test_sicherung_mit_startwerten(self):
        self.db.tag_setzen(date(2025, 6, 16), 480, 0, "", "")
        self.db.startwerte_setzen(START_B, heute=date(2025, 6, 20))
        pruefe_sicherung(self.db.pfad)
        con = sqlite3.connect(self.db.pfad)
        con.execute("UPDATE meta SET v=? WHERE k='startwerte'", (json.dumps({**START_B, "x": 1}),))
        con.commit()
        con.close()
        with self.assertRaisesRegex(ValueError, "ungültige Einstellung"):
            pruefe_sicherung(self.db.pfad)


class Rueckgaengig(Basis):
    """funktionen.md 1, Datenteil: Rekorder Db.aufnahme, Db.zuruecksetzen in einer Transaktion und das Modul rueckgaengig (eine Stufe, 60 s)."""
    T0 = datetime(2025, 6, 16, 12, 0, tzinfo=timezone.utc)

    def setUp(self):
        """Lädt das Modul rueckgaengig und legt eine Datenbank mit fester Gerätekennung an."""
        super().setUp()
        from daten import rueckgaengig
        self.r = rueckgaengig
        self.db = Db(self.pfad(), "a" * 16)

    def aktion(self, schreiben, text="Gespeichert.", stempel=None):
        """Führt „schreiben“ unter dem Rekorder aus und merkt das Rückgängig (Zeit T0)."""
        with self.db.aufnahme() as auf:
            schreiben()
        return self.r.merken(self.db, text, auf, stempel=stempel, jetzt=self.T0)

    def zurueck(self, m, sekunden=5):
        """Nimmt die Änderung m zurück, sekunden nach T0, und liefert das Ergebnis."""
        return self.r.anwenden(self.db, m["id"], jetzt=self.T0 + timedelta(seconds=sekunden))

    def zeile(self, d):
        """Liefert die Felder des Tages als Wörterbuch oder None, wenn er fehlt."""
        return next(({f: getattr(t, f) for f in dbmod.TAG_FELDER} for t in self.db.tage(d.year) if t.datum == d), None)

    def test_neuer_tag_und_zurueck(self):
        d = date(2025, 6, 16)
        m = self.aktion(lambda: self.db.tag_setzen(d, 480, 0, "", ""))
        self.assertRegex(m["id"], r"^[0-9a-f]{16}$")
        self.assertEqual(m["text"], "Gespeichert.")
        self.assertEqual(self.zurueck(m), {"ok": True, "tage": 1})
        self.assertIsNone(self.zeile(d))

    def test_geaenderter_tag_alter_stand_mit_allen_feldern(self):
        d = date(2025, 6, 17)
        self.db.tag_setzen(d, 300, 180, "", "Notiz", 0, "", 0, 480, 1020, 30)
        vorher = self.zeile(d)
        m = self.aktion(lambda: self.db.tag_setzen(d, 480, 0, "", ""))
        self.zurueck(m)
        self.assertEqual(self.zeile(d), vorher)                                               # Kommen, Gehen, Pause wieder da

    def test_leeren_und_zurueck(self):
        d = date(2025, 6, 18)
        self.db.tag_setzen(d, 0, 0, "urlaub", "")                                             # 0 Minuten: ein ganzer Tag Urlaub
        m = self.aktion(lambda: self.db.tag_setzen(d, 0, 0, "", ""), "Tag geleert.")
        self.assertIsNone(self.zeile(d))
        self.zurueck(m)
        self.assertEqual(self.zeile(d)["art"], "urlaub")

    def test_wiederherstellen_verwirft_das_rueckgaengig(self):
        # Fund F20: geleerter Tag fehlt auch in der Sicherung („nachher“ = None passt), Rückgängig schrieb ihn sonst in den eingespielten Bestand
        d = date(2025, 12, 31)
        self.db.tag_setzen(d, 0, 0, "urlaub", "")
        m = self.aktion(lambda: self.db.tag_setzen(d, 0, 0, "", ""), "Tag geleert.")
        leer = self.pfad("leer.db")
        Db(leer)
        self.db.wiederherstellen(leer, os.path.join(self.t.name, "sicherung"))
        with self.assertRaises(self.r.RueckgaengigFehler) as f:
            self.zurueck(m)
        self.assertEqual(f.exception.status, 410)
        self.assertIsNone(self.zeile(d))

    def test_planen_ueber_den_jahreswechsel_eine_transaktion(self):
        # Urlaub Di 30.12.2025 bis Fr 02.01.2026 in einem Bündel: gen steigt beim Planen und beim Zurücknehmen um genau 1
        tage = [date(2025, 12, 30), date(2025, 12, 31), date(2026, 1, 1), date(2026, 1, 2)]
        gen = self.db.gen
        m = self.aktion(lambda: self.db.tage_setzen([(d, 0, 0, "urlaub", "") for d in tage]), "4 Tage Urlaub eingetragen.")
        self.assertEqual(self.db.gen, gen + 1)
        self.assertEqual(self.zurueck(m)["tage"], 4)
        self.assertEqual(self.db.gen, gen + 2)
        self.assertEqual(self.db.tage_alle(), [])

    def test_schaltjahr_29_februar(self):
        d = date(2028, 2, 29)
        m = self.aktion(lambda: self.db.tag_setzen(d, 240, 0, "", ""))
        self.zurueck(m)
        self.assertIsNone(self.zeile(d))

    def test_zeitraum_loeschen_und_zurueck(self):
        tage = [date(2025, 8, 4), date(2025, 8, 5)]
        self.db.tage_setzen([(d, 0, 0, "urlaub", "Reise") for d in tage])
        m = self.aktion(lambda: self.db.tage_setzen([(d, 0, 0, "", "") for d in tage]), "Zeitraum gelöscht.")
        self.zurueck(m)
        self.assertEqual([(t.art, t.notiz) for t in self.db.tage_alle()], [("urlaub", "Reise")] * 2)

    def test_mehrere_schreibvorgaenge_erster_stand_zaehlt(self):
        # wie Attest für eine Krank-Phase: mehrere Schreibvorgänge in einer Aktion, zurück geht es auf den Stand vor dem ersten
        d1, d2 = date(2025, 3, 3), date(2025, 3, 4)
        self.db.tage_setzen([(d1, 0, 0, "krank", ""), (d2, 0, 0, "krank", "")])

        def schreiben():
            """Schreibt zwei Krank-Tage und ändert den ersten danach noch einmal."""
            self.db.tag_setzen(d1, 0, 0, "krank_attest", "", attest="2025-03-03")
            self.db.tag_setzen(d2, 0, 0, "krank_attest", "", attest="2025-03-03")
            self.db.tag_setzen(d1, 0, 0, "krank_attest", "neu", attest="2025-03-03")
        m = self.aktion(schreiben)
        self.assertEqual(self.zurueck(m)["tage"], 2)
        self.assertEqual([(t.art, t.attest, t.notiz) for t in self.db.tage_alle()], [("krank", "", "")] * 2)

    def test_tag_ueber_mitternacht(self):
        # Schicht Mo 22:00 bis Di 02:00, gebucht am Starttag (Gehen 26:00 = 1560): zurück nimmt nur diesen Tag
        d = date(2025, 6, 16)
        m = self.aktion(lambda: self.db.tag_setzen(d, 240, 0, "", "", kommen=1320, gehen=1560))
        self.assertEqual(self.zurueck(m)["tage"], 1)
        self.assertEqual(self.db.tage_alle(), [])

    def test_gehen_und_zurueck(self):
        start = datetime(2025, 6, 16, 8, 0)
        self.db.stempel_setzen("ho", start)
        m = self.aktion(lambda: stempel.stop(self.db, datetime(2025, 6, 16, 16, 30)), "Ausgebucht.", stempel={"art": "ho", "start": start})
        self.assertIsNone(self.db.stempel_lesen())
        self.zurueck(m)
        self.assertIsNone(self.zeile(date(2025, 6, 16)))
        self.assertEqual(self.db.stempel_lesen(), {"art": "ho", "start": start})               # die Uhr läuft mit altem Start und alter Art weiter

    def test_gehen_zurueck_neue_uhr_laeuft_409(self):
        start = datetime(2025, 6, 16, 8, 0)
        self.db.stempel_setzen("ho", start)
        m = self.aktion(lambda: stempel.stop(self.db, datetime(2025, 6, 16, 16, 30)), stempel={"art": "ho", "start": start})
        self.db.stempel_setzen("dst", datetime(2025, 6, 16, 17, 0))
        with self.assertRaises(self.r.RueckgaengigFehler) as f:
            self.zurueck(m)
        self.assertEqual(f.exception.status, 409)
        self.assertEqual(self.zeile(date(2025, 6, 16))["ho"], 480)                            # nichts geändert: 8:30 − 0:30 Pause bleibt gebucht
        self.assertEqual(self.db.stempel_lesen()["art"], "dst")

    def test_inzwischen_geaendert_durch_sync_409(self):
        from daten import sync
        d = date(2025, 6, 16)
        b = Db(self.pfad("b.db"), "b" * 16)
        m = self.aktion(lambda: self.db.tag_setzen(d, 480, 0, "", ""))
        sync.zusammenfuehren(b, self.db.saetze())
        b.tag_setzen(d, 420, 0, "", "")
        sync.zusammenfuehren(self.db, b.saetze())
        with self.assertRaises(self.r.RueckgaengigFehler) as f:
            self.zurueck(m)
        self.assertEqual(f.exception.status, 409)
        self.assertIn("inzwischen geändert", str(f.exception))
        self.assertEqual(self.zeile(d)["ho"], 420)

    def test_abgelaufen_410(self):
        m = self.aktion(lambda: self.db.tag_setzen(date(2025, 6, 16), 480, 0, "", ""))
        with self.assertRaises(self.r.RueckgaengigFehler) as f:
            self.zurueck(m, sekunden=61)
        self.assertEqual((f.exception.status, str(f.exception)), (410, "Rückgängig ist abgelaufen."))
        self.assertEqual(len(self.db.tage_alle()), 1)

    def test_grenze_60_sekunden_gilt_noch(self):
        m = self.aktion(lambda: self.db.tag_setzen(date(2025, 6, 16), 480, 0, "", ""))
        self.assertEqual(self.zurueck(m, sekunden=60)["tage"], 1)

    def test_nur_eine_stufe(self):
        m1 = self.aktion(lambda: self.db.tag_setzen(date(2025, 6, 16), 480, 0, "", ""))
        m2 = self.aktion(lambda: self.db.tag_setzen(date(2025, 6, 17), 480, 0, "", ""))
        with self.assertRaises(self.r.RueckgaengigFehler) as f:
            self.zurueck(m1)
        self.assertEqual(f.exception.status, 410)
        self.zurueck(m2)
        with self.assertRaises(self.r.RueckgaengigFehler):                                    # schon verbraucht
            self.zurueck(m2)
        self.assertEqual([t.datum for t in self.db.tage_alle()], [date(2025, 6, 16)])

    def test_fremde_und_kaputte_kennung(self):
        self.aktion(lambda: self.db.tag_setzen(date(2025, 6, 16), 480, 0, "", ""))
        for kennung, status in (("0" * 16, 410), ("xyz", 400), ("A" * 16, 400), ("0" * 17, 400), (None, 400), ("../" * 6, 400)):
            with self.subTest(kennung), self.assertRaises(self.r.RueckgaengigFehler) as f:
                self.r.anwenden(self.db, kennung, jetzt=self.T0)
            self.assertEqual(f.exception.status, status)

    def test_rueckgaengig_ist_neue_fassung(self):
        # zurück ist eine neue Änderung: die Fassung dieses Geräts steigt, ein anderes Gerät übernimmt sie ohne Konflikt
        from daten import sync
        d = date(2025, 6, 16)
        b = Db(self.pfad("b.db"), "b" * 16)
        self.db.tag_setzen(d, 300, 0, "", "")
        m = self.aktion(lambda: self.db.tag_setzen(d, 480, 0, "", ""))
        sync.zusammenfuehren(b, self.db.saetze())
        fassung = self.db.saetze()[("tag", d.isoformat())]["fassung"]["a" * 16]
        self.zurueck(m)
        self.assertEqual(self.db.saetze()[("tag", d.isoformat())]["fassung"]["a" * 16], fassung + 1)
        self.assertEqual(sync.zusammenfuehren(b, self.db.saetze())["konflikte"], 0)
        self.assertEqual(b.tage(2025)[0].ho, 300)

    def test_offen_ende_und_verwerfen(self):
        self.assertFalse(self.r.offen(self.db, self.T0))
        m = self.aktion(lambda: self.db.tag_setzen(date(2025, 6, 16), 480, 0, "", ""))
        self.assertTrue(self.r.offen(self.db, self.T0 + timedelta(seconds=60)))
        self.assertFalse(self.r.offen(self.db, self.T0 + timedelta(seconds=61)))            # nach der Grenze wartet die Synchronisierung nicht mehr
        self.r.ende(self.db, "0" * 16)                                                        # fremde Kennung: nichts geschlossen
        self.assertTrue(self.r.offen(self.db, self.T0))
        self.r.ende(self.db, m["id"])
        self.assertFalse(self.r.offen(self.db, self.T0))
        m = self.aktion(lambda: self.db.tag_setzen(date(2025, 6, 17), 480, 0, "", ""))
        self.r.verwerfen(self.db)
        self.assertFalse(self.r.offen(self.db, self.T0))
        with self.assertRaises(self.r.RueckgaengigFehler):
            self.zurueck(m)

    def test_ohne_aenderung_kein_rueckgaengig(self):
        self.assertIsNone(self.aktion(lambda: None))

    def test_aufnahme_haelt_das_schloss(self):
        # ein anderer Faden schreibt erst nach der Aufnahme: seine Änderung landet nicht im Rückgängig
        fremd = threading.Thread(target=lambda: self.db.tag_setzen(date(2025, 6, 20), 60, 0, "", ""))
        with self.db.aufnahme() as auf:
            self.db.tag_setzen(date(2025, 6, 16), 480, 0, "", "")
            fremd.start()
            fremd.join(0.3)
            self.assertTrue(fremd.is_alive())
        fremd.join(5)
        self.assertEqual(list(auf), ["2025-06-16"])
        self.assertEqual(len(self.db.tage_alle()), 2)


class UpdatePruefung(Basis):
    """funktionen.md 8.1: Abfrage der neuesten Release-Version (CLAUDE.md „Update-Prüfung“): genau eine Adresse, nur GET, ohne Token,
    nur tag_name, alle 30 Tage, abschaltbar, kein Download. Alle Antworten kommen von Spionen oder einem Server auf diesem Rechner."""

    def setUp(self):
        """Lädt die Module sicherung und update und legt den Datenordner an."""
        super().setUp()
        from daten import sicherung
        from daten import update
        self.u, self.s = update, sicherung
        self.daten = os.path.join(self.t.name, "daten")
        os.makedirs(self.daten)
        self.anfragen = []
        version = unittest.mock.patch.object(update, "VERSION", "20261201.1742")   # echte Version: unabhängig von der Prüfversion im Arbeitsbaum
        version.start()
        self.addCleanup(version.stop)

    def spion(self, status=200, koerper=b"", fehler=None):
        """Anfrage-Ersatz: merkt sich die Adresse, antwortet mit status/koerper oder wirft „fehler“."""
        def anfrage(adresse):
            """Merkt die Adresse und liefert (status, koerper) oder wirft den vorgegebenen Fehler."""
            self.anfragen.append(adresse)
            if fehler:
                raise fehler
            return status, koerper
        return anfrage

    def g(self):
        """Liefert die Geräte-Datei aus dem Datenordner."""
        return self.s.geraet_lesen(self.daten)

    def test_vorgabe_an_und_leer(self):
        g = self.g()
        self.assertEqual((g["update_pruefen"], g["update_zuletzt"], g["update_versuch"], g["update_neueste"]), (True, "", "", ""))

    def test_nur_get_auf_genau_eine_adresse(self):
        gesehen = []

        class Oeffner:
            """Ersatz für den URL-Öffner: merkt Anfrage und Frist und liefert eine feste Release-Antwort."""
            def open(self, anfrage, timeout=None):
                """Merkt Anfrage und Frist und liefert eine feste Release-Antwort."""
                gesehen.append((anfrage, timeout))
                return io.BytesIO(b'{"tag_name": "v20990101.0000"}')
        import urllib.request
        alt = urllib.request.build_opener
        urllib.request.build_opener = lambda *h: Oeffner()
        try:
            self.assertEqual(self.u._anfrage(self.u.RELEASE_API), (200, b'{"tag_name": "v20990101.0000"}'))
        finally:
            urllib.request.build_opener = alt
        anfrage, zeitlimit = gesehen[0]
        self.assertEqual(self.u.RELEASE_API, "https://api.github.com/repos/davidsaluda/zeiterfassung-app/releases/latest")
        self.assertEqual((anfrage.get_method(), anfrage.full_url, anfrage.data, zeitlimit), ("GET", self.u.RELEASE_API, None, 10))
        self.assertEqual({k.lower(): v for k, v in anfrage.header_items()}, {"accept": "application/vnd.github+json", "user-agent": "Zeiterfassung"})

    def test_keine_weiterleitung_und_http_fehler(self):
        # Server nur auf diesem Rechner: /weiter antwortet 302 auf eine andere Adresse, /fehlt 404. Keine zweite Anfrage, beides zählt als Antwort.
        import http.server
        pfade = []

        class Antwort(http.server.BaseHTTPRequestHandler):
            """Testdienst: leitet /weiter um (302) und beantwortet alles andere mit 404."""
            def do_GET(self):
                """Merkt den Pfad und antwortet mit 302 nach /ziel für /weiter, sonst mit 404."""
                pfade.append(self.path)
                self.send_response(302 if self.path == "/weiter" else 404)
                self.send_header("Location", "/ziel")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                """Schaltet das Protokoll des Testdienstes stumm."""
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Antwort)
        threading.Thread(target=server.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        basis = f"http://127.0.0.1:{server.server_port}"
        self.assertEqual(self.u._anfrage(basis + "/weiter"), (302, b""))
        self.assertEqual(self.u._anfrage(basis + "/fehlt"), (404, b""))
        self.assertEqual(pfade, ["/weiter", "/fehlt"])

    def test_tag_formate(self):
        faelle = {b'{"tag_name": "v20261118.1825"}': "20261118.1825", b'{"tag_name": "20261118.1825"}': "20261118.1825",
                  b'{"tag_name": "v1.0"}': None, b'{"tag_name": "<script>"}': None, b'{"tag_name": "v20261118.1825\\n"}': None,
                  b'{"tag_name": 20261118.1825}': None, b'["v20261118.1825"]': None, b"\xff\xfe": None, b"[" * 5000: None,
                  b'{"tag_name": "v20261118.1825", "x": "' + b"a" * (256 * 1024) + b'"}': None}         # über 256 KB: unlesbar
        for koerper, erwartet in faelle.items():
            with self.subTest(koerper[:40]):
                self.assertEqual(self.u.tag_lesen(koerper), erwartet)

    def test_nur_tag_name_gemerkt(self):
        koerper = json.dumps({"tag_name": "v20990101.0000", "body": "Text", "assets": [{"browser_download_url": "https://example.invalid/a.exe"}]}).encode()
        vorher = self.g()
        self.u.pruefen(self.daten, date(2026, 11, 19), self.spion(koerper=koerper))
        nachher = self.g()
        self.assertEqual({k for k in nachher if nachher[k] != vorher[k]}, {"update_versuch", "update_zuletzt", "update_neueste"})   # update_versuch: vor der Anfrage
        self.assertEqual((nachher["update_neueste"], nachher["update_zuletzt"]), ("20990101.0000", "2026-11-19"))
        self.assertEqual(self.anfragen, [self.u.RELEASE_API])

    def test_alle_dreissig_tage(self):
        """Auftrag 19.11.2026: alle 30 statt 7 Tage. 29 Tage nein, 30 und 31 ja; eine Antwort in der Zukunft (Uhr zurückgestellt) gilt als fällig."""
        heute = date(2026, 11, 19)
        for zuletzt, faellig in (("", True), ("2026-11-12", False), ("2026-10-21", False), ("2026-10-20", True), ("2026-10-19", True),
                                 ("2026-11-20", True), ("2027-01-01", True), ("unsinn", True)):
            with self.subTest(zuletzt):
                self.assertEqual(self.u.faellig({"update_pruefen": True, "update_zuletzt": zuletzt, "update_versuch": ""}, heute), faellig)

    def test_jahreswechsel_und_schaltjahr(self):
        g = {"update_pruefen": True, "update_versuch": ""}
        self.assertFalse(self.u.faellig({**g, "update_zuletzt": "2025-12-10"}, date(2026, 1, 8)))    # 29 Tage über den Jahreswechsel
        self.assertTrue(self.u.faellig({**g, "update_zuletzt": "2025-12-10"}, date(2026, 1, 9)))     # 30 Tage (21 im Dezember + 9 im Januar)
        self.assertFalse(self.u.faellig({**g, "update_zuletzt": "2028-02-01"}, date(2028, 3, 1)))    # 29 Tage, der 29.02. zählt mit
        self.assertTrue(self.u.faellig({**g, "update_zuletzt": "2028-02-01"}, date(2028, 3, 2)))     # 30 Tage
        self.assertFalse(self.u.faellig({**g, "update_zuletzt": "2027-02-01"}, date(2027, 3, 2)))    # ohne Schalttag: 29 Tage

    def test_ohne_verbindung_morgen_wieder(self):
        heute = date(2026, 11, 19)
        self.u.pruefen(self.daten, heute, self.spion(fehler=OSError("kein Netz")))
        g = self.g()
        self.assertEqual((g["update_versuch"], g["update_zuletzt"]), ("2026-11-19", ""))
        self.u.pruefen(self.daten, heute, self.spion())
        self.assertEqual(len(self.anfragen), 1)                                                 # heute nicht noch einmal
        self.u.pruefen(self.daten, date(2026, 11, 20), self.spion(koerper=b'{"tag_name": "v20990101.0000"}'))
        self.assertEqual(len(self.anfragen), 2)

    def test_unvollstaendige_antwort_morgen_wieder(self):
        # Fehler, die keine OSError sind (http.client: abgebrochene Antwort, zu lange Kopfzeile), dürfen die Regel „höchstens alle 30 Tage,
        # ohne Antwort einmal am Tag“ nicht aushebeln: Der Versuch ist vor der Anfrage gemerkt, heute keine zweite Anfrage, morgen wieder.
        import http.client
        heute = date(2026, 11, 19)
        for fehler in (http.client.IncompleteRead(b""), http.client.LineTooLong("Kopf")):
            with self.subTest(type(fehler).__name__):
                self.s.geraet_aendern(self.daten, update_zuletzt="", update_versuch="")
                self.anfragen.clear()
                with self.assertRaises(type(fehler)):
                    self.u.pruefen(self.daten, heute, self.spion(fehler=fehler))
                self.assertEqual((self.g()["update_versuch"], self.g()["update_zuletzt"]), ("2026-11-19", ""))
                self.assertFalse(self.u.faellig(self.g(), heute))
                self.u.pruefen(self.daten, heute, self.spion())
                self.assertEqual(len(self.anfragen), 1)
                self.assertTrue(self.u.faellig(self.g(), date(2026, 11, 20)))

    def test_http_fehler_morgen_erneut(self):
        """Fehlantwort: zählt nicht als Abfrage, am nächsten Tag fragt die App wieder (Debugging 29.11.2026, vorher erst nach 30 Tagen)."""
        for status in (403, 404, 500, 302):
            with self.subTest(status):
                self.s.geraet_aendern(self.daten, update_zuletzt="", update_versuch="", update_neueste="20990101.0000")
                self.anfragen.clear()
                self.u.pruefen(self.daten, date(2026, 11, 19), self.spion(status=status, koerper=b'{"tag_name": "v20990202.0000"}'))
                self.u.pruefen(self.daten, date(2026, 11, 19), self.spion())
                self.assertEqual(len(self.anfragen), 1)
                self.assertEqual((self.g()["update_zuletzt"], self.g()["update_neueste"]), ("", "20990101.0000"))
                self.u.pruefen(self.daten, date(2026, 11, 20), self.spion())
                self.assertEqual(len(self.anfragen), 2)

    def test_aus_keine_abfrage(self):
        self.s.geraet_aendern(self.daten, update_neueste="20990101.0000")
        self.u.schalten(self.daten, False)
        self.assertIsNone(self.u.pruefen(self.daten, date(2026, 11, 19), self.spion()))
        self.assertEqual((self.anfragen, self.g()["update_neueste"], self.g()["update_pruefen"]), ([], "20990101.0000", False))
        for unsinn in (1, 0, "an", None):
            with self.subTest(unsinn), self.assertRaises(ValueError):
                self.u.schalten(self.daten, unsinn)
        self.u.schalten(self.daten, True)
        self.assertTrue(self.g()["update_pruefen"])

    def test_aelter_oder_gleich_kein_hinweis(self):
        """Gleiche, ältere oder unlesbare Version: kein Hinweis; eine neuere nur mit eingeschalteter Prüfung."""
        VERSION = self.u.VERSION
        g = {"update_pruefen": True}
        self.assertIsNone(self.u.hinweis({**g, "update_neueste": VERSION}))
        self.assertIsNone(self.u.hinweis({**g, "update_neueste": "20000101.0000"}))
        self.assertIsNone(self.u.hinweis({**g, "update_neueste": ""}))
        self.assertIsNone(self.u.hinweis({**g, "update_neueste": "<script>"}))
        self.assertEqual(self.u.hinweis({**g, "update_neueste": "20990101.0000"}), "20990101.0000")
        self.assertIsNone(self.u.hinweis({"update_pruefen": False, "update_neueste": "20990101.0000"}))

    def test_pruefversion_kein_hinweis(self):
        """Plan 8a: Ein Stand vor dem Release (Prüfversion) ist neuer als jedes Release: nie „Neue Version“. Gewollt und nicht zufällig:
        „p“ liegt als Text über jeder Ziffer. Der Stand für die Update-Karte kommt trotzdem vollständig (eigene = Prüfversion, neuer = False)."""
        from urheber import PRUEFVERSION
        with unittest.mock.patch.object(self.u, "VERSION", PRUEFVERSION):
            self.assertIsNone(self.u.hinweis({"update_pruefen": True, "update_neueste": "29991231.2359"}))
            self.u.pruefen(self.daten, date(2026, 11, 19), self.spion(koerper=b'{"tag_name": "v29991231.2359"}'))
            stand = self.u.stand(self.daten, True)
        self.assertEqual((stand["eigene"], stand["neueste"], stand["neuer"]), (PRUEFVERSION, "29991231.2359", False))

    def test_stand_fuer_die_oberflaeche(self):
        """Stand für die Oberfläche nennt neueste und eigene Version und ob eine neuere da ist."""
        VERSION = self.u.VERSION
        self.u.pruefen(self.daten, date(2026, 11, 19), self.spion(koerper=b'{"tag_name": "v20990101.0000"}'))
        self.assertEqual(self.u.stand(self.daten, True), {"verfuegbar": True, "an": True, "zuletzt": "2026-11-19", "neueste": "20990101.0000",
                                                         "eigene": VERSION, "neuer": True, "auto": True, "bereit": None, "fehler": "", "installiert": "",
                                                         "art": "link"})
        self.assertFalse(self.u.stand(self.daten, False)["verfuegbar"])

    def test_nur_erlaubte_module(self):
        # funktionen.md 8.1: update.py bindet nur diese Module ein (seit 08.12.2026 mit Selbst-Update: Laden, Prüfen, Entpacken; Liste wie test_keine_verbindung_nach_aussen)
        import ast
        baum = ast.parse(open(self.u.__file__, encoding="utf-8").read())
        module = {a.name for k in ast.walk(baum) if isinstance(k, ast.Import) for a in k.names}
        module |= {k.module for k in ast.walk(baum) if isinstance(k, ast.ImportFrom)}
        self.assertLessEqual(module, {"base64", "hashlib", "json", "os", "re", "shutil", "stat", "sys", "tempfile", "time", "zipfile", "datetime",
                                      "urllib.parse", "urllib.request", "urllib.error", "http.client", "daten", "urheber"})



class NachweisKopf(Basis):
    """funktionen.md 0.1 und 3 (Datenteil): Kopf des Monatsnachweises in meta nachweis_name, nachweis_arbeitgeber, nachweis_personalnummer.
    Text ohne Steuerzeichen (wie notiz_bereinigen), je höchstens 80 Zeichen, ab Werk leer; wandert in der Synchronisierung mit."""
    LEER = {"name": "", "arbeitgeber": "", "personalnummer": "", "ort": "", "datum": "", "zweite": "", "vorgesetzt": ""}

    def setUp(self):
        """Legt eine Datenbank mit fester Gerätekennung an."""
        super().setUp()
        self.db = Db(self.pfad(), "a" * 16)

    def test_ab_werk_leer(self):
        self.assertEqual(self.db.nachweis_kopf(), self.LEER)

    def test_setzen_und_lesen(self):
        kopf = {"name": "Erika Muster", "arbeitgeber": "Beispiel-Arbeitgeber", "personalnummer": "12345"}
        self.assertEqual(self.db.nachweis_kopf_setzen(kopf), {**self.LEER, **kopf})
        self.assertEqual(self.db.nachweis_kopf(), {**self.LEER, **kopf})
        self.assertEqual(roh(self.pfad(), "SELECT v FROM meta WHERE k='nachweis_arbeitgeber'"), [("Beispiel-Arbeitgeber",)])

    def test_bereinigt(self):
        # notiz_bereinigen: \x07, \t und \n werden zu Leerzeichen, dann strip: "\x07 Erika\tMuster " -> "  Erika Muster " -> "Erika Muster"; " " -> ""
        self.db.nachweis_kopf_setzen({"name": "\x07 Erika\tMuster ", "arbeitgeber": " ", "personalnummer": "\n12\n"})
        self.assertEqual(self.db.nachweis_kopf(), {**self.LEER, "name": "Erika Muster", "personalnummer": "12"})

    def test_grenze_80_zeichen(self):
        self.db.nachweis_kopf_setzen({"name": "a" * 80})                                   # genau die Grenze: erlaubt
        self.assertEqual(self.db.nachweis_kopf()["name"], "a" * 80)
        self.db.nachweis_kopf_setzen({"name": " " + "b" * 80 + " "})                       # 82 Zeichen, nach dem Bereinigen 80: erlaubt
        with self.assertRaisesRegex(konfig.KonfigFehler, "80"):
            self.db.nachweis_kopf_setzen({"arbeitgeber": "neu", "name": "c" * 81})          # 81: abgelehnt, auch das gültige Feld bleibt ungeschrieben
        self.assertEqual(self.db.nachweis_kopf(), {**self.LEER, "name": "b" * 80})

    def test_falsche_eingaben(self):
        for falsch in ({"name": 5}, {"name": None}, {"name": True}, {"name": ["x"]}, {"vorname": "x"}, {"nachweis_name": "x"}, [], "Erika", None):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler):
                    self.db.nachweis_kopf_setzen(falsch)
        self.assertEqual(self.db.nachweis_kopf(), self.LEER)

    def test_fehlendes_feld_bleibt(self):
        self.db.nachweis_kopf_setzen({"name": "Erika Muster"})
        self.db.nachweis_kopf_setzen({"personalnummer": "7"})
        self.assertEqual(self.db.nachweis_kopf(), {**self.LEER, "name": "Erika Muster", "personalnummer": "7"})

    def test_gleicher_wert_kein_neuer_stand(self):
        # Ohne Änderung keine neue Fassung: sonst gäbe es zwischen zwei Geräten mit gleichem Kopf unnötige Konflikte
        self.db.nachweis_kopf_setzen({"name": "Erika Muster"})
        vorher = self.db.saetze()[("meta", "nachweis_name")]["fassung"]
        self.db.nachweis_kopf_setzen({"name": " Erika Muster"})
        self.assertEqual(self.db.saetze()[("meta", "nachweis_name")]["fassung"], vorher)

    def test_lesen_bereinigt_fremde_werte(self):
        # Wert direkt in der Datei (z. B. aus einem älteren Stand): Steuerzeichen raus, höchstens 80 Zeichen
        con = sqlite3.connect(self.pfad())
        con.executemany("INSERT INTO meta (k, v) VALUES (?, ?)", [("nachweis_name", "\x1bX"), ("nachweis_arbeitgeber", "z" * 90)])
        con.commit()
        con.close()
        db = Db(self.pfad())
        self.assertEqual(db.nachweis_kopf(), {**self.LEER, "name": "X", "arbeitgeber": "z" * 80})

    def test_unterschrift_felder(self):
        # Ort, Datumswahl, zweite Unterschrift und Name der/des Vorgesetzten: gemerkt wie der Kopf; ein eigenes Datum gilt nur für einen Nachweis
        werte = {"ort": "Musterstadt", "datum": "letzter", "zweite": "1", "vorgesetzt": "Anna Chefin"}
        self.assertEqual(self.db.nachweis_kopf_setzen(werte), {**self.LEER, **werte})
        for wahl in ("", "heute", "letzter"):
            self.assertEqual(self.db.nachweis_kopf_setzen({"datum": wahl})["datum"], wahl)
        for falsch in ({"datum": "morgen"}, {"datum": "2027-01-29"}, {"zweite": "ja"}, {"zweite": "0"}, {"ort": "x" * 81}, {"vorgesetzt": 1}):
            with self.subTest(falsch=falsch), self.assertRaises(konfig.KonfigFehler):
                self.db.nachweis_kopf_setzen(falsch)
        self.assertEqual(self.db.nachweis_kopf()["zweite"], "1")

    def test_schluessel_wandern_mit(self):
        for k in ("nachweis_name", "nachweis_arbeitgeber", "nachweis_personalnummer", "nachweis_ort", "nachweis_datum", "nachweis_zweite", "nachweis_vorgesetzt"):
            self.assertTrue(dbmod.SYNC_META.fullmatch(k), k)
        for k in ("nachweis_", "nachweis_vorname", "nachweis_name_2"):
            self.assertIsNone(dbmod.SYNC_META.fullmatch(k), k)

    def test_zweites_geraet_bekommt_den_kopf(self):
        # Namen bis 40 Zeichen: sync._wert_meta (gesperrt) prüft andere Einstellungen noch mit _text(v, 40); 41 bis 80 erst mit der Übergabe
        from daten import sync
        b = Db(self.pfad("b.db"), "b" * 16)
        kopf = {"name": "Erika Muster", "arbeitgeber": "Beispiel-Arbeitgeber", "personalnummer": "12345", "ort": "Musterstadt", "datum": "heute",
                "zweite": "1", "vorgesetzt": "Anna Chefin"}
        self.db.nachweis_kopf_setzen(kopf)
        r = sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(self.db)))
        self.assertEqual((b.nachweis_kopf(), r["konflikte"]), (kopf, 0))

    @unittest.skipUnless(KOPF_IM_SYNC, OHNE_KOPF_IM_SYNC)
    def test_sync_kopf_bis_80_zeichen(self):
        # Fund der Prüfung, Stufe c: Ein Arbeitgeber mit 41 oder 80 Zeichen ließ das zweite Gerät die ganze Datei ablehnen, kein Tag kam an.
        # Grenze ist NACHWEIS_MAX = 80 wie beim Speichern und Wiederherstellen: 41 und 80 Zeichen kommen an, der Tag aus derselben Datei auch.
        self.db.tag_setzen(date(2025, 6, 16), 480, 0, "", "")
        for i, laenge in enumerate((41, 80)):
            with self.subTest(laenge=laenge):
                b = Db(self.pfad(f"b{i}.db"), "b" * 16)
                self.db.nachweis_kopf_setzen({"arbeitgeber": "B" * laenge})
                r = sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(self.db)))
                self.assertEqual((b.nachweis_kopf()["arbeitgeber"], r["konflikte"]), ("B" * laenge, 0))
                self.assertEqual([(t.datum, t.ho) for t in b.tage(2025)], [(date(2025, 6, 16), 480)])

    @unittest.skipUnless(KOPF_IM_SYNC, OHNE_KOPF_IM_SYNC)
    def test_sync_kopf_grenzen(self):
        # dieselbe Regel wie test_wiederherstellen_prueft_den_kopf: 80 Zeichen und leer gelten, 81 Zeichen, Steuerzeichen und Nicht-Text nicht
        for wert in ("a" * 80, ""):
            self.assertEqual(sync.satz_pruefen(meta_satz("nachweis_personalnummer", wert))[1]["wert"], {"v": wert})
        for wert in ("a" * 81, "Erika\x07", "Zeile\nzwei", 5, None):
            with self.subTest(wert=wert), self.assertRaises(ValueError):
                sync.satz_pruefen(meta_satz("nachweis_personalnummer", wert))
        paket = json.dumps({"format": sync.FORMAT, "geraet": "a" * 16, "saetze": [meta_satz("nachweis_name", "a" * 81)]}).encode()
        with self.assertRaises(sync.SyncFehler) as f:                                   # 81 Zeichen: die Datei gilt als ungültig
            sync.paket_lesen(paket)
        self.assertEqual(str(f.exception), sync.UNGUELTIG)

    @unittest.skipUnless(KOPF_IM_SYNC, OHNE_KOPF_IM_SYNC)
    def test_konfliktliste_nennt_den_kopf(self):
        # ohne eigenen Namen hieße der Eintrag „Familientage arbeitgeber“, ein leerer Kopf „automatisch“
        self.assertEqual([sync.titel("meta", "nachweis_" + f) for f in ("name", "arbeitgeber", "personalnummer")],
                         ["Monatsnachweis: Name", "Monatsnachweis: Arbeitgeber", "Monatsnachweis: Personalnummer"])
        self.assertEqual([sync.inhalt_text("meta", "nachweis_name", {"v": v}) for v in ("Erika Muster", "", "1")], ["Erika Muster", "leer", "1"])

    def test_wiederherstellen_prueft_den_kopf(self):
        # Eine Sicherung mit 81 Zeichen oder Steuerzeichen brächte einen Wert ins Gerät, den die anderen im Sync ablehnen
        for i, (wert, gut) in enumerate((("a" * 80, True), ("", True), ("a" * 81, False), ("Erika\x07", False), ("Zeile\nzwei", False))):
            with self.subTest(wert=wert):
                pfad = self.pfad(f"s{i}.db")
                Db(pfad)
                con = sqlite3.connect(pfad)
                con.execute("INSERT INTO meta (k, v) VALUES ('nachweis_personalnummer', ?)", (wert,))
                con.commit()
                con.close()
                if gut:
                    pruefe_sicherung(pfad)
                else:
                    with self.assertRaisesRegex(ValueError, "ungültige Einstellung"):
                        pruefe_sicherung(pfad)


class JahreswechselMerker(Basis):
    """funktionen.md 0.1 und 4 (Datenteil): je erledigtem Schritt meta jahreswechsel_<Vorjahr>_<id> = "1", id aus ansparen, gleitzeit, steuer,
    sicherung, aus. Ein Schlüssel je Schritt, damit zwei Geräte ohne Konflikt verschiedene Schritte abhaken."""

    def setUp(self):
        """Legt eine Datenbank mit fester Gerätekennung an."""
        super().setUp()
        self.db = Db(self.pfad(), "a" * 16)

    def test_abhaken_und_lesen(self):
        self.assertEqual(self.db.jahreswechsel_erledigt(2026), set())
        self.db.jahreswechsel_abhaken(2026, "gleitzeit")
        self.db.jahreswechsel_abhaken(2026, "aus")
        self.assertEqual(self.db.jahreswechsel_erledigt(2026), {"gleitzeit", "aus"})
        self.assertEqual(roh(self.pfad(), "SELECT v FROM meta WHERE k='jahreswechsel_2026_gleitzeit'"), [("1",)])

    def test_jahre_getrennt(self):
        # Jahreswechsel 2026 -> 2027: die Merker für das Vorjahr 2026 gelten nicht für 2027 und umgekehrt; Schaltjahr 2028 wie jedes andere
        self.db.jahreswechsel_abhaken(2026, "steuer")
        self.db.jahreswechsel_abhaken(2028, "ansparen")
        self.assertEqual((self.db.jahreswechsel_erledigt(2025), self.db.jahreswechsel_erledigt(2026), self.db.jahreswechsel_erledigt(2027),
                          self.db.jahreswechsel_erledigt(2028)), (set(), {"steuer"}, set(), {"ansparen"}))

    def test_alle_schritte(self):
        for s in dbmod.JAHRESWECHSEL_SCHRITTE:
            self.db.jahreswechsel_abhaken(1970, s)
            self.db.jahreswechsel_abhaken(2200, s)
        self.assertEqual(dbmod.JAHRESWECHSEL_SCHRITTE, ("ansparen", "gleitzeit", "steuer", "sicherung", "aus"))
        self.assertEqual(self.db.jahreswechsel_erledigt(1970), set(dbmod.JAHRESWECHSEL_SCHRITTE))
        self.assertEqual(self.db.jahreswechsel_erledigt(2200), set(dbmod.JAHRESWECHSEL_SCHRITTE))

    def test_falsche_eingaben(self):
        for jahr, schritt in ((2026, "x"), (2026, ""), (2026, None), (2026, "Aus"), ("2026", "aus"), (True, "aus"), (1969, "aus"), (2201, "aus"),
                              (2026.0, "aus"), (None, "aus")):
            with self.subTest(jahr=jahr, schritt=schritt):
                with self.assertRaises(konfig.KonfigFehler):
                    self.db.jahreswechsel_abhaken(jahr, schritt)
        self.assertEqual(self.db.meta_mit("jahreswechsel_"), {})

    def test_nur_eins_zaehlt(self):
        con = sqlite3.connect(self.pfad())
        con.executemany("INSERT INTO meta (k, v) VALUES (?, ?)", [("jahreswechsel_2026_steuer", "0"), ("jahreswechsel_2026_gleitzeit", "1"),
                                                                     ("jahreswechsel_2026_unbekannt", "1")])
        con.commit()
        con.close()
        self.assertEqual(Db(self.pfad()).jahreswechsel_erledigt(2026), {"gleitzeit"})

    def test_doppelt_abhaken_kein_neuer_stand(self):
        self.db.jahreswechsel_abhaken(2026, "steuer")
        vorher = self.db.saetze()[("meta", "jahreswechsel_2026_steuer")]["fassung"]
        self.db.jahreswechsel_abhaken(2026, "steuer")
        self.assertEqual(self.db.saetze()[("meta", "jahreswechsel_2026_steuer")]["fassung"], vorher)

    def test_schluessel_wandern_mit(self):
        for k in ("jahreswechsel_2026_ansparen", "jahreswechsel_1970_aus", "jahreswechsel_2200_sicherung"):
            self.assertTrue(dbmod.SYNC_META.fullmatch(k), k)
        for k in ("jahreswechsel_26_aus", "jahreswechsel_2026_x", "jahreswechsel_2026_", "jahreswechsel_2026_aus_1"):
            self.assertIsNone(dbmod.SYNC_META.fullmatch(k), k)

    def test_zwei_geraete_ohne_konflikt(self):
        # funktionen.md 4: A hakt „gleitzeit“ ab, B „steuer“, beide offline; nach dem Sync in beide Richtungen kennen beide beide, 0 Konflikte
        from daten import sync
        b = Db(self.pfad("b.db"), "b" * 16)
        self.db.jahreswechsel_abhaken(2026, "gleitzeit")
        b.jahreswechsel_abhaken(2026, "steuer")
        r1 = sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(self.db)))
        r2 = sync.zusammenfuehren(self.db, sync.paket_lesen(sync.paket(b)))
        self.assertEqual((r1["konflikte"], r2["konflikte"]), (0, 0))
        self.assertEqual((self.db.jahreswechsel_erledigt(2026), b.jahreswechsel_erledigt(2026)), ({"gleitzeit", "steuer"}, {"gleitzeit", "steuer"}))

    def test_wiederherstellen_nur_eins(self):
        for i, (wert, gut) in enumerate((("1", True), ("0", False), ("", False), ("ja", False))):
            with self.subTest(wert=wert):
                pfad = self.pfad(f"s{i}.db")
                Db(pfad)
                con = sqlite3.connect(pfad)
                con.execute("INSERT INTO meta (k, v) VALUES ('jahreswechsel_2026_aus', ?)", (wert,))
                con.commit()
                con.close()
                if gut:
                    pruefe_sicherung(pfad)
                else:
                    with self.assertRaisesRegex(ValueError, "ungültige Einstellung"):
                        pruefe_sicherung(pfad)

    @unittest.skipUnless(KOPF_IM_SYNC, OHNE_KOPF_IM_SYNC)
    def test_sync_nur_eins(self):
        # Fund der Prüfung, Stufe c: Der Sync nahm "0" an, das Wiederherstellen lehnte denselben Wert ab. Eine Regel für beide: genau "1".
        # Schaltjahr und Jahreswechsel im Schlüssel (Vorjahr 2028, Vorjahr 2026) ändern daran nichts.
        for schluessel in ("jahreswechsel_2026_steuer", "jahreswechsel_2028_aus"):
            self.assertEqual(sync.satz_pruefen(meta_satz(schluessel, "1"))[1]["wert"], {"v": "1"})
            for wert in ("0", "", "ja", 1, None):
                with self.subTest(schluessel=schluessel, wert=wert), self.assertRaises(ValueError):
                    sync.satz_pruefen(meta_satz(schluessel, wert))

    @unittest.skipUnless(KOPF_IM_SYNC, OHNE_KOPF_IM_SYNC)
    def test_konfliktliste_nennt_den_jahreswechsel(self):
        # ohne eigenen Namen hieße der Eintrag „Familientage steuer“ mit dem Inhalt „an“
        self.assertEqual(sync.titel("meta", "jahreswechsel_2026_steuer"), "Jahreswechsel 2026")
        self.assertEqual(sync.inhalt_text("meta", "jahreswechsel_2026_steuer", {"v": "1"}), "Schritt erledigt")

    def test_eintrag_gueltig(self):
        # eine Regel für Wiederherstellen und Sync (Übergabe an sync._wert_meta); U+2028 ist seit 14.12.2026 ein Steuerzeichen im Sinn von STEUERZEICHEN
        g = dbmod.meta_eintrag_gueltig
        self.assertEqual([g("jahreswechsel_2026_aus", v) for v in ("1", "0", "", 1, None)], [True, False, False, False, False])
        self.assertEqual([g("nachweis_name", v) for v in ("", "a" * 80, "a" * 81, "a\x00", "a\u2028b", 5)], [True, True, False, False, False, False])
        self.assertTrue(g("konfig", "{}"))                                                    # andere Schlüssel prüfen andere Stellen


class EinrichtungMerker(Basis):
    """funktionen.md 6.1 (Datenteil): meta einrichtung = "fertig" oder "uebersprungen", fehlt = offen. Nur dieses Gerät (nicht in der Synchronisierung);
    Werkseinstellungen (Wiederherstellen einer leeren Datenbank) löschen es."""

    def setUp(self):
        """Legt eine Datenbank mit fester Gerätekennung an."""
        super().setUp()
        self.db = Db(self.pfad(), "a" * 16)

    def test_offen_ab_werk(self):
        self.assertEqual(self.db.einrichtung_stand(), "")

    def test_setzen(self):
        for stand in ("fertig", "uebersprungen"):
            self.db.einrichtung_setzen(stand)
            self.assertEqual(self.db.einrichtung_stand(), stand)

    def test_falsche_werte(self):
        for falsch in ("", "offen", "Fertig", None, 1, True, ["fertig"]):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler):
                    self.db.einrichtung_setzen(falsch)
        self.assertEqual(self.db.einrichtung_stand(), "")

    def test_unbekannter_wert_gilt_als_offen(self):
        self.db.meta_setzen("einrichtung", "kaputt")
        self.assertEqual(self.db.einrichtung_stand(), "")

    def test_nicht_im_sync(self):
        self.db.einrichtung_setzen("fertig")
        self.assertIsNone(dbmod.SYNC_META.fullmatch("einrichtung"))
        self.assertNotIn(("meta", "einrichtung"), self.db.saetze())

    def test_beginn_ab_heute_gemerkt(self):
        """U5: „ab heute“ merkt den Tag der Einrichtung für den Hinweis auf die Startwerte, auch am 29.02."""
        self.db.einrichtung_setzen("fertig", "heute", heute=date(2031, 6, 18))
        self.assertEqual(self.db.einrichtung_ab(), date(2031, 6, 18))
        self.db.einrichtung_setzen("fertig", "heute", heute=date(2032, 2, 29))
        self.assertEqual(self.db.einrichtung_ab(), date(2032, 2, 29))

    def test_ueberspringen_ohne_antwort_merkt_keinen_tag(self):
        self.db.einrichtung_setzen("uebersprungen", heute=date(2031, 6, 18))
        self.assertIsNone(self.db.einrichtung_ab())

    def test_seit_jahresbeginn_merkt_keinen_tag(self):
        self.db.einrichtung_setzen("fertig", "heute", heute=date(2031, 6, 18))
        self.db.einrichtung_setzen("fertig", "jahresbeginn", heute=date(2031, 6, 18))
        self.assertIsNone(self.db.einrichtung_ab())

    def test_beginn_falsche_werte(self):
        for falsch in ("", "Heute", 1, ["heute"]):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler):
                    self.db.einrichtung_setzen("fertig", falsch)
        self.assertEqual((self.db.einrichtung_stand(), self.db.einrichtung_ab()), ("", None))

    def test_beginn_unlesbar_gilt_als_keiner(self):
        self.db.meta_setzen("einrichtung_ab", "2031-02-30")
        self.assertIsNone(self.db.einrichtung_ab())

    def test_beginn_nicht_im_sync(self):
        self.db.einrichtung_setzen("fertig", heute=date(2031, 6, 18))
        self.assertIsNone(dbmod.SYNC_META.fullmatch("einrichtung_ab"))
        self.assertNotIn(("meta", "einrichtung_ab"), self.db.saetze())

    def test_werkseinstellungen_loeschen_es(self):
        self.db.einrichtung_setzen("fertig")
        leer = self.pfad("leer.db")
        Db(leer)
        self.db.wiederherstellen(leer, os.path.join(self.t.name, "sicherung"))
        self.assertEqual(self.db.einrichtung_stand(), "")


class ZeitformatRegel(Basis):
    """funktionen.md 0.8 (nur die Regel): zeitformat hhmm (7:30) oder dezimal (7,50) in meta konfig, Vorgabe hhmm. Gerechnet wird in Minuten."""

    def test_vorgabe(self):
        self.assertEqual(konfig.STANDARD["zeitformat"], "hhmm")
        self.assertEqual(konfig.CFG["zeitformat"], "hhmm")
        self.assertEqual(set(konfig.ZEITFORMATE), {"hhmm", "dezimal"})

    def test_pruefen(self):
        self.assertEqual(konfig.pruefen({"zeitformat": "dezimal"}), {"zeitformat": "dezimal"})
        for falsch in ("HHMM", "", "7,50", 1, None, True, ["hhmm"]):
            with self.subTest(falsch=falsch):
                with self.assertRaises(konfig.KonfigFehler):
                    konfig.pruefen({"zeitformat": falsch})

    def test_unbekanntes_format_einer_neueren_version(self):
        # gespeichert (Datenbank, Sync): ein Format, das erst eine neuere Version kennt, wird übersprungen, statt alle Regeln zu verwerfen
        self.assertEqual(konfig.pruefen({"zeitformat": "industrie", "wochenstunden": 38}, gespeichert=True), {"wochenstunden": 38.0})

    def test_ab_heute_und_gespeichert(self):
        db = Db(self.pfad())
        konfig.laden(db)
        konfig.aendern({"zeitformat": "dezimal"}, "ab_heute")
        konfig.speichern(db)
        self.assertEqual(konfig.CFG["zeitformat"], "dezimal")
        self.assertEqual(konfig.fuer(date(2020, 1, 1))["zeitformat"], "hhmm")                # ältere Version unverändert (gelesen wird die von heute)
        konfig.zuruecksetzen()
        konfig.laden(db)
        self.assertEqual(konfig.CFG["zeitformat"], "dezimal")

    def test_alte_regeln_ohne_zeitformat(self):
        # gespeicherte Regeln aus der Zeit vor Phase 2 kennen die Regel nicht: es gilt hhmm
        db = Db(self.pfad())
        db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": konfig.BEGINN, "werte": {"wochenstunden": 38}}]}))
        konfig.laden(db)
        self.assertEqual((konfig.CFG["zeitformat"], konfig.CFG["wochenstunden"]), ("hhmm", 38.0))


class SicherungsErinnerung(Basis):
    """funktionen.md 9 (Datenteil): Regel zutun_sicherung_tage = Gelb-Grenze, 0 = 60 Tage auf allen Fassungen; Rot ab max(180, 3 × Gelb)."""

    def test_vorgabe_60_tage(self):
        self.assertEqual((konfig.SICHERUNG_TAGE, konfig.SICHERUNG_ROT_TAGE), (60, 180))
        self.assertEqual(konfig.STANDARD["zutun_sicherung_tage"], 0)
        self.assertEqual(konfig.sicherung_tage({"zutun_sicherung_tage": 0}), 60)
        self.assertEqual([konfig.sicherung_rot_tage({"zutun_sicherung_tage": w}) for w in (0, 14, 60, 61, 70, 3)], [180, 180, 180, 183, 210, 180])
        self.assertEqual(konfig.sicherung_tage({"zutun_sicherung_tage": 1}), 1)
        self.assertEqual(konfig.sicherung_tage({"zutun_sicherung_tage": 365}), 365)

    def test_oberflaeche_nimmt_den_wert_vom_kern(self):
        """Die Oberfläche hat keine eigene Vorgabe: Sie zeigt, was der Kern liefert (0 wird dort zur Vorgabe)."""
        quelltext = webtext.lesen(webtext.GESAMT_SKRIPT)
        self.assertIn("const zutunSicherungTage = k => k.zutun_sicherung_tage;", quelltext)
        self.assertNotIn("SICHERUNG_VORGABE", quelltext)
        self.assertEqual(konfig.uebersicht()["werte"]["zutun_sicherung_tage"], konfig.SICHERUNG_TAGE)       # Vorgabe 0 -> 60
        konfig.aendern({"zutun_sicherung_tage": 20}, "rueckwirkend")
        self.assertEqual(konfig.uebersicht()["werte"]["zutun_sicherung_tage"], 20)


class Vorlagen(Basis):
    """funktionen.md 6.1 Schritt 1 (Festlegung 19.11.2026, 00:38): drei Vorlagen ab Werk in fester Reihenfolge; „Nur Büro“ und „Nur Homeoffice“ bleiben als Dateien,
    stehen aber nicht mehr zur Wahl (aktiv False). Name „Büro + Homeoffice“ bleibt (Schlüssel in meta profil_wahl)."""
    NUR_ZEIT, MIT_GRENZE, BUERO_HO, NUR_BUERO, NUR_HO = "Nur Zeiterfassung", "Mit Homeoffice-Grenze", "Büro + Homeoffice", "Nur Büro", "Nur Homeoffice"

    def test_reihenfolge_und_aktiv(self):
        db = Db(self.pfad())
        fest = [(p["name"], p["aktiv"]) for p in konfig.profile(db) if p["fest"]]
        self.assertEqual(fest, [(self.NUR_ZEIT, True), (self.MIT_GRENZE, True), (self.BUERO_HO, True), (self.NUR_BUERO, False), (self.NUR_HO, False)])
        self.assertEqual(konfig.voreinstellung(), self.BUERO_HO)

    def test_werte_nur_zeiterfassung(self):
        p = konfig.PROFILE_FEST[self.NUR_ZEIT]
        self.assertEqual(p["werte"], {**konfig.STANDARD, "ho_modus": "ohne", "fasching_std": None, "heiligabend_frei": False, "silvester_frei": False,
                                      "module_aus": ["horest", "familientage", "angespart", "monatsnachweis"]})
        self.assertEqual(p["beschreibung"], "Arbeitszeit, Urlaub und Gleitzeit. Ohne Homeoffice-Grenze.")
        self.assertFalse(p["voreinstellung"])

    def test_werte_mit_grenze(self):
        p = konfig.PROFILE_FEST[self.MIT_GRENZE]
        self.assertEqual(p["werte"], {**konfig.STANDARD, "fasching_std": None, "heiligabend_frei": False, "silvester_frei": False,
                                      "module_aus": ["familientage", "angespart", "monatsnachweis"]})
        self.assertEqual((p["werte"]["ho_modus"], p["werte"]["ho_grenze"]), ("grenze", 80))
        self.assertEqual(p["beschreibung"], "Arbeitszeit, Urlaub und Gleitzeit. Mit Homeoffice-Grenze, Quote und Spielraum.")
        self.assertFalse(p["voreinstellung"])

    def test_beschreibung_steht_fuer_sich(self):
        # Fund der Prüfung, Stufe c: Unter Einstellungen sind Profile einzeln schaltbar; ein Text mit Bezug auf die Vorlage davor („Wie oben“) hinge dann in der Luft
        for name, p in konfig.PROFILE_FEST.items():
            self.assertNotRegex(p["beschreibung"], r"(?i)\boben\b|\bunten\b|\bwie die\b", name)

    def test_buero_homeoffice_neue_beschreibung(self):
        p = konfig.PROFILE_FEST[self.BUERO_HO]
        self.assertEqual(p["beschreibung"], "Mit Homeoffice-Grenze 80 %, Bayern: Faschingsdienstag 4 Stunden, Heiligabend und Silvester frei, "
                                            "Gleit- und Familientage.")
        self.assertEqual(p["werte"], konfig.STANDARD)
        self.assertTrue(p["voreinstellung"])

    def test_alte_wahl_bleibt(self):
        # eine Datenbank, in der beim ersten Start „Nur Büro“ gewählt wurde, rechnet weiter damit
        db = Db(self.pfad())
        db.meta_setzen(konfig.PROFIL_WAHL, self.NUR_BUERO)
        self.assertEqual((konfig.gewaehlt(db), konfig.voreinstellung(db)), (self.NUR_BUERO, self.NUR_BUERO))

    def test_angespart_bleibt_bei_alter_wahl(self):
        # Seit 22.11.2026 ist „Angesparter Urlaub“ in zwei Vorlagen ab Werk aus; gespeicherte Regeln einer früheren Wahl bleiben unverändert
        db = Db(self.pfad())
        konfig.laden(db)
        konfig.profil_waehlen(db, self.NUR_ZEIT)
        alt = json.loads(db.meta_lesen("konfig"))
        for v in alt["versionen"]:
            v["werte"]["module_aus"] = ["horest", "familientage"]
        db.meta_setzen("konfig", json.dumps(alt))
        konfig.laden(db)
        self.assertEqual(konfig.CFG["module_aus"], ["horest", "familientage"])
        self.assertEqual(json.loads(db.meta_lesen("konfig")), alt)

    def test_wahl_nur_zeiterfassung_ohne_grenze(self):
        # ho_modus „ohne“: HO und Büro erfassbar, keine Grenze (regeln.ho_grenze 100 = nie eine Überschreitung), auch am 29.02. im Schaltjahr
        db = Db(self.pfad())
        konfig.laden(db)
        konfig.profil_waehlen(db, self.NUR_ZEIT)
        self.assertEqual((konfig.CFG["ho_modus"], regeln.ho_grenze(date(2028, 2, 29))), ("ohne", 100))
        self.assertEqual(konfig.gewaehlt(db), self.NUR_ZEIT)

    def test_keine_heimnetz_angaben(self):
        try:
            from werkzeuge.bauen import weitergabe_bauen
        except ImportError:                                  # die Kopie für GitHub hat das Werkzeug nicht (es trüge die Sperrliste selbst hinein)
            self.skipTest("weitergabe_bauen fehlt (Kopie für GitHub)")
        ordner = os.path.dirname(konfig.__file__)
        for datei in ("profil_nur_zeiterfassung.py", "profil_mit_grenze.py", "profil_buero_homeoffice.py"):
            with open(os.path.join(ordner, datei), encoding="utf-8") as f:
                self.assertIsNone(weitergabe_bauen.VERBOTEN.search(f.read()), datei)


WINTER, SOMMER = timezone(timedelta(hours=1)), timezone(timedelta(hours=2))   # Mitteleuropa: MEZ und MESZ


def berlin(wand):
    """Erfundene Ortszeit für 2026 wie in Deutschland: Sommerzeit vom 29.03. 02:00 (Uhr springt auf 03:00) bis 25.10. 03:00 (Uhr springt auf 02:00)."""
    sommer = datetime(2026, 3, 29, 2) <= wand < datetime(2026, 10, 25, 3)
    return wand.replace(tzinfo=SOMMER if sommer else WINTER)


class StempelZeitumstellung(Basis):
    """Fund rechenkern-code (sicherheit-vorab.md): Die Stempeluhr rechnet über die Zeitumstellung mit echten Minuten, nicht mit der Wanduhr.
    Letzter Sonntag im März 2026 = 29.03., im Oktober = 25.10. Pausenregel ab Werk erst über 6 Stunden, hier also immer 0 Minuten Pause."""
    def setUp(self):
        """Legt eine Datenbank an, erlaubt Stempeln über Mitternacht ohne Regelarbeitszeit und rechnet mit Berliner Ortszeit."""
        super().setUp()
        self.db = Db(self.pfad())
        konfig.laden(self.db)
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})   # Nachtarbeit ohne Regelarbeitszeit (sonst Kappzeit nach 20:00); über Mitternacht nur mit der Regel (ab Werk aus, Entscheidung des Entwicklers vom 24.11.2026)
        self.addCleanup(konfig.zuruecksetzen)
        ort = unittest.mock.patch.object(stempel, "_ortszeit", berlin)     # Ortszeit des Rechners unabhängig vom Testrechner
        ort.start()
        self.addCleanup(ort.stop)

    def gehen(self, start, ende, **k):
        """Startet die Stempeluhr zur Zeit start und stoppt sie zur Zeit ende; Rückgabe von stempel.stop."""
        stempel.start(self.db, "dst", start)
        return stempel.stop(self.db, ende, **k)

    def tag(self, d):
        """Der gespeicherte Tag d aus der Datenbank."""
        return next(t for t in self.db.tage(d.year) if t.datum == d)

    def test_fruehjahr_eine_stunde_weniger(self):
        # 01:30 MEZ = 00:30 UTC, 03:30 MESZ = 01:30 UTC: gearbeitet 60 min (die Wanduhr zeigt 2 Stunden)
        r = self.gehen(datetime(2026, 3, 29, 1, 30, tzinfo=WINTER), datetime(2026, 3, 29, 3, 30, tzinfo=SOMMER))
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (60, "2026-03-29"))
        t = self.tag(date(2026, 3, 29))
        self.assertEqual((t.dst, t.kommen, t.gehen, t.pause), (60, 90, 210, 0))   # seit 30.11.2026: Wanduhr 1:30–3:30, Pause in echten Minuten 0

    def test_herbst_gehen_in_der_doppelten_stunde(self):
        # 02:40 MESZ = 00:40 UTC, 02:10 MEZ = 01:10 UTC: 30 min, kein Fehler „Ende vor dem Beginn“
        r = self.gehen(datetime(2026, 10, 25, 2, 40, tzinfo=SOMMER), datetime(2026, 10, 25, 2, 10, tzinfo=WINTER))
        self.assertEqual(r["gebucht_min"], 30)
        self.assertIsNone(self.db.stempel_lesen())

    def test_herbst_nach_drei_uhr(self):
        # 01:00 MESZ = 23:00 UTC (Vortag), 04:00 MEZ = 03:00 UTC: 4 Stunden = 240 min (die Wanduhr zeigt 3)
        r = self.gehen(datetime(2026, 10, 25, 1, 0, tzinfo=SOMMER), datetime(2026, 10, 25, 4, 0, tzinfo=WINTER))
        self.assertEqual(r["gebucht_min"], 240)

    def test_fruehjahr_ueber_mitternacht(self):
        # Sa 28.03. 23:30 MEZ = 22:30 UTC, So 29.03. 03:30 MESZ = 01:30 UTC: 3 Stunden = 180 min, gebucht auf den Tag des Beginns
        r = self.gehen(datetime(2026, 3, 28, 23, 30, tzinfo=WINTER), datetime(2026, 3, 29, 3, 30, tzinfo=SOMMER))
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (180, "2026-03-28"))

    def test_herbst_ueber_mitternacht(self):
        # Sa 24.10. 23:00 MESZ = 21:00 UTC, So 25.10. 02:30 MEZ = 01:30 UTC: 4:30 Stunden = 270 min
        r = self.gehen(datetime(2026, 10, 24, 23, 0, tzinfo=SOMMER), datetime(2026, 10, 25, 2, 30, tzinfo=WINTER))
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (270, "2026-10-24"))

    def test_ende_von_hand_nach_der_umstellung(self):
        # Ende „3:30“ am 29.03. ist 03:30 MESZ = 01:30 UTC, Beginn 01:30 MEZ = 00:30 UTC: 60 min
        stempel.start(self.db, "dst", datetime(2026, 3, 29, 1, 30, tzinfo=WINTER))
        r = stempel.stop(self.db, datetime(2026, 3, 29, 5, 0, tzinfo=SOMMER), ende="3:30")
        self.assertEqual(r["gebucht_min"], 60)

    def test_ende_von_hand_ueber_mitternacht(self):
        # Beginn Sa 24.10. 22:00 MESZ = 20:00 UTC, Ende „3:30“ liegt davor, also So 25.10. 03:30 MEZ = 02:30 UTC:
        # Wanduhr 22:00 bis 03:30 = 5:30, dazu die Stunde der Rückstellung = 6:30 Stunden = 390 min, abzüglich 30 Min. Pflichtpause
        # (Pause leer = Regel) = 360
        stempel.start(self.db, "dst", datetime(2026, 10, 24, 22, 0, tzinfo=SOMMER))
        r = stempel.stop(self.db, datetime(2026, 10, 25, 4, 0, tzinfo=WINTER), ende="3:30")
        self.assertEqual(r["gebucht_min"], 360)

    def test_beginn_von_hand_vor_der_umstellung(self):
        # „Kommen“ um 04:00 MESZ mit Beginn „1:30“ = 01:30 MEZ = 00:30 UTC; Gehen 04:00 MESZ = 02:00 UTC: 90 min
        jetzt = datetime(2026, 3, 29, 4, 0, tzinfo=SOMMER)
        stempel.start(self.db, "dst", jetzt, beginn="1:30")
        self.assertEqual(stempel.status(self.db, jetzt)["sekunden"], 90 * 60)
        self.assertEqual(stempel.stop(self.db, jetzt)["gebucht_min"], 90)

    def test_alter_start_ohne_versatz(self):
        # Start aus einer App vor dieser Änderung (Wanduhr ohne Versatz) gilt als Ortszeit: 01:30 = 01:30 MEZ, Gehen 03:30 MESZ: 60 min
        self.db.stempel_setzen("dst", datetime(2026, 3, 29, 1, 30))
        self.assertEqual(stempel.stop(self.db, datetime(2026, 3, 29, 3, 30, tzinfo=SOMMER))["gebucht_min"], 60)

    def test_ohne_versatz_wie_bisher(self):
        # Aufrufer ohne Zeitzone (heutiger Server): Wanduhr wie bisher, 08:00 bis 12:15 = 255 min; Kommen und Gehen bleiben 480 und 735
        r = self.gehen(datetime(2026, 3, 29, 8, 0), datetime(2026, 3, 29, 12, 15))
        self.assertEqual(r["gebucht_min"], 255)
        t = self.tag(date(2026, 3, 29))
        self.assertEqual((t.kommen, t.gehen, t.pause), (480, 735, 0))

    def test_uhr_zurueckgestellt_ohne_ende(self):
        # „Gehen“ mit einer Uhr, die vor dem Beginn am Vortag steht: Fehler „Beginn in der Zukunft“ mit dem Weg zur Korrektur, kein Absturz; die Zeit läuft weiter
        stempel.start(self.db, "dst", datetime(2026, 3, 29, 10, 0, tzinfo=SOMMER))
        with self.assertRaisesRegex(stempel.StempelFehler, "Bitte den Beginn korrigieren"):
            stempel.stop(self.db, datetime(2026, 3, 28, 10, 0, tzinfo=WINTER))
        self.assertIsNotNone(self.db.stempel_lesen())

    def test_gleicher_versatz_mit_uhrzeiten(self):
        # normaler Tag mit Versatz: 07:00 bis 07:00 + 0 min = 0 Minuten gebucht, Kommen und Gehen 420
        r = self.gehen(datetime(2026, 6, 1, 7, 0, tzinfo=SOMMER), datetime(2026, 6, 1, 7, 0, tzinfo=SOMMER))
        self.assertEqual(r["gebucht_min"], 0)


class FehlertexteOhneSchluessel(unittest.TestCase):
    """Fehlertexte der Regeln gehen an die Seite: Sie nennen den sichtbaren Namen, nie den internen Schlüssel (Design-Lauf 2.8-d4c)."""
    SCHLUESSEL = __import__("re").compile(r"[a-z]+_[a-z_]+")
    FALSCH = ("x", -1000, 100000, 1e400, None, [], {}, 0.5)

    def test_kein_fehler_nennt_einen_schluessel(self):
        for k in konfig.STANDARD:
            for falsch in self.FALSCH:
                try:
                    konfig.pruefen({k: falsch})
                except konfig.KonfigFehler as f:
                    with self.subTest(feld=k, wert=falsch):
                        self.assertIsNone(self.SCHLUESSEL.search(str(f)), str(f))

    def test_grenzen_nennen_den_namen_der_seite(self):
        with self.assertRaises(konfig.KonfigFehler) as f:
            konfig.pruefen({"zutun_saldo_minus": 1000})
        self.assertEqual(str(f.exception), "Hinweis ab Minus (Stunden): zwischen 0 und 999")


class FeldPruefungenVollstaendig(unittest.TestCase):
    """konfig.pruefen prüft je Feld über FELD_PRUEFUNGEN, alle anderen Felder sind ganze Zahlen mit Grenzen: Eine neue Regel ohne beides fiele mit KeyError durch."""

    def test_jede_regel_hat_eine_pruefung(self):
        ohne = [k for k in konfig.STANDARD if k not in konfig.FELD_PRUEFUNGEN and k not in konfig.GRENZEN]
        self.assertEqual(ohne, [])

    def test_gespeichert_ungueltig_wird_uebersprungen_statt_als_wert_gemerkt(self):
        self.assertEqual(konfig.pruefen({"zeitformat": "neu", "regelzeit": "x", "stempel_mitternacht": 1, "urlaub_tage": 5}, gespeichert=True), {"urlaub_tage": 5})


class EinstellungNamenInDerOberflaeche(unittest.TestCase):
    """Die Namen in Fehlermeldungen (EINSTELLUNG_NAMEN) stehen so auch in den Einstellungen der Oberfläche; Ausnahmen nennen die Kernwörter."""
    KERNWOERTER = {"kind_krank_max": ("Kind krank", "Tage pro Jahr"), "zusatzurlaub_tage": ("Zusatzurlaub", "Eigener Wert (Tage pro Jahr)")}

    def test_name_steht_in_der_oberflaeche(self):
        from daten import konfig
        pfade = glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web", "seiten", "einstellungen*.js"))
        quelle = "".join(open(p, encoding="utf-8").read() for p in pfade)
        for schluessel, name in konfig.EINSTELLUNG_NAMEN.items():
            for wort in self.KERNWOERTER.get(schluessel, (name,)):
                self.assertIn(wort, quelle, schluessel)

    def test_feste_namen_kommen_aus_der_tabelle(self):
        from daten import konfig
        for schluessel in ("fasching_std", "wochenstunden"):
            with self.assertRaises(konfig.KonfigFehler) as f:
                konfig.pruefen({schluessel: 99999})
            self.assertTrue(str(f.exception).startswith(konfig.EINSTELLUNG_NAMEN[schluessel] + ":"))


class MonatsnachweisNurBuero(Basis):
    """Entscheidung des Entwicklers 16.12.2026: Modul Monatsnachweis ab Werk nur im Profil „Nur Büro“. Ältere Regeln (ohne die Kennung
    konfig.MONATSNACHWEIS_UMGESTELLT) schalten es beim Laden einmal aus, wenn das gewählte Profil nicht „Nur Büro“ ist; nur im Speicher,
    damit ein späteres Wiedereinschalten auf einem anderen Gerät im Sync gewinnt."""
    MODUL = "monatsnachweis"

    def _alt(self, module_aus=()):
        """Regeln einer älteren Fassung: ohne die Kennung, Monatsnachweis an (module_aus wie angegeben)."""
        return {**{k: v for k, v in konfig.STANDARD.items() if k != konfig.MONATSNACHWEIS_UMGESTELLT}, "module_aus": list(module_aus)}

    def _laden(self, werte, profil=""):
        """Legt die Regeln als alte Fassung in einer neuen Datenbank ab (wahlweise mit gewähltem Profil), lädt sie und gibt die Datenbank zurück."""
        db = Db(self.pfad())
        db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": konfig.BEGINN, "werte": werte}]}))
        if profil:
            db.meta_setzen(konfig.PROFIL_WAHL, profil)
        konfig.laden(db)
        return db

    def test_profile_ab_werk(self):
        for name, p in konfig.PROFILE_FEST.items():
            with self.subTest(profil=name):
                self.assertEqual(self.MODUL in p["werte"]["module_aus"], name != konfig.profil_nur_buero.NAME)

    def test_eingebaute_regeln_ohne_monatsnachweis(self):
        self.assertIn(self.MODUL, konfig.STANDARD["module_aus"])

    def test_alte_regeln_ohne_profil_aus(self):
        db = self._laden(self._alt(["gleittage"]))
        self.assertEqual(konfig.CFG["module_aus"], [m for m in konfig.MODULE if m in ("gleittage", self.MODUL)])
        self.assertIs(konfig.CFG[konfig.MONATSNACHWEIS_UMGESTELLT], True)
        self.assertNotIn(konfig.MONATSNACHWEIS_UMGESTELLT, db.meta_lesen("konfig"))   # nur im Speicher, nicht als eigene Änderung gespeichert

    def test_alte_regeln_anderes_profil_aus(self):
        self._laden(self._alt(), konfig.profil_mit_grenze.NAME)
        self.assertIn(self.MODUL, konfig.CFG["module_aus"])

    def test_alte_regeln_nur_buero_bleibt_an(self):
        self._laden(self._alt(), konfig.profil_nur_buero.NAME)
        self.assertNotIn(self.MODUL, konfig.CFG["module_aus"])

    def test_alte_regeln_kein_homeoffice_ohne_profil_bleibt_an(self):
        # „Nur Büro“ ist ab Werk nicht aktiv und damit beim ersten Start kaum wählbar; wer es später angewendet hat, hat ho_modus „kein“
        self.assertEqual(konfig.HO_NUR_BUERO, konfig.PROFILE_FEST[konfig.profil_nur_buero.NAME]["werte"]["ho_modus"])
        self._laden({**self._alt(), "ho_modus": konfig.HO_NUR_BUERO})
        self.assertNotIn(self.MODUL, konfig.CFG["module_aus"])

    def test_wieder_eingeschaltet_bleibt_an(self):
        db = self._laden(self._alt())
        konfig.aendern({"module_aus": []}, "rueckwirkend")
        konfig.speichern(db)
        for _ in range(2):
            konfig.laden(db)
            self.assertNotIn(self.MODUL, konfig.CFG["module_aus"])

    def test_kennung_nur_true(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.pruefen({konfig.MONATSNACHWEIS_UMGESTELLT: False})
        self.assertEqual(konfig.pruefen({konfig.MONATSNACHWEIS_UMGESTELLT: False}, True), {})


if __name__ == "__main__":
    unittest.main()
