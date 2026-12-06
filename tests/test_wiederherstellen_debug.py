# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wiederherstellen (Debugging 29.11.2026): Sicherungen aus jeder Zeit der App bleiben lesbar und rechnen gleich, manipulierte oder fremde Dateien
werden abgelehnt, ohne den Bestand zu verändern.

Die alten Datenbankformate sind aus der Geschichte nachgebaut (SCHEMA der Fassungen vom 15.11.2026 ab, ALTER-Schritte aus Db._schema; vor dem
Neuanfang der Geschichte am 18.11.2026 im Vorgänger-Repo). Sollwerte: dieselben Tage über die heutige Schnittstelle in eine frische Datenbank
geschrieben, dazu wenige von Hand gerechnete Festwerte. Verschlüsselte Sicherung in Format 1 (HMAC, bis 20261116.0410) und 2 (AES-GCM).
Nur Wegwerf-Datenbanken, alle Daten erfunden."""
import hmac
import json
import os
import sqlite3
import struct
import tempfile
import unittest
from unittest import mock
import zlib
from datetime import date

from daten import konfig, sicherung
from daten.db import Db, SICHERUNG_FREMD, SICHERUNG_BESCHAEDIGT, SICHERUNG_KEINE_DB, SICHERUNG_UNLESBAR, SICHERUNG_ZU_GROSS, SICHERUNG_MAX
from kern import bericht, regeln
from kern.regeln import Abschnitt

PASSWORT = "Nur-ein-Test-2038"
ZEITFORMAT = "hhmm"

# Tabellen je Stand: (Name, Spalten mit Typ). Reihenfolge der Stände wie in der Geschichte; jeder Stand hat alles des vorigen.
TAG_GRUND = "datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT ''"
JAHR_GRUND = "jahr INTEGER PRIMARY KEY, anspruch REAL NOT NULL, eigene_frei TEXT NOT NULL DEFAULT '[]'"
ABSCHNITT = ("id INTEGER PRIMARY KEY AUTOINCREMENT, von TEXT NOT NULL, bis TEXT NOT NULL, wochenstunden REAL NOT NULL, art TEXT NOT NULL, "
             "arbeitstage TEXT NOT NULL")
KONTO = "herkunft INTEGER PRIMARY KEY, tage REAL NOT NULL"
META = "k TEXT PRIMARY KEY, v TEXT NOT NULL"
STEMPEL = "id INTEGER PRIMARY KEY CHECK (id = 1), art TEXT NOT NULL, start TEXT NOT NULL"
STAND = ("art TEXT NOT NULL, schluessel TEXT NOT NULL, zeit TEXT NOT NULL, geraet TEXT NOT NULL, fassung TEXT NOT NULL, "
         "geloescht INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (art, schluessel)")
KONFLIKT = "art TEXT NOT NULL, schluessel TEXT NOT NULL, fremd TEXT NOT NULL, PRIMARY KEY (art, schluessel)"
TAG_SPALTEN_NEU = {"konto": "INTEGER NOT NULL DEFAULT 0", "attest": "TEXT NOT NULL DEFAULT ''", "freigabe": "INTEGER NOT NULL DEFAULT 0",
                   "kommen": "INTEGER NOT NULL DEFAULT -1", "gehen": "INTEGER NOT NULL DEFAULT -1", "pause": "INTEGER NOT NULL DEFAULT 0",
                   "vermerk": "TEXT NOT NULL DEFAULT ''", "geprueft": "INTEGER NOT NULL DEFAULT 0"}


def _stand(tag_zusatz=(), uebertrag=False, tabellen=()) -> dict:
    """Ein Datenbankstand: Spalten der Tabelle tag über die Grundform hinaus, Übertrag im Jahr, weitere Tabellen {Name: Spalten}."""
    tag = TAG_GRUND + "".join(f", {s} {TAG_SPALTEN_NEU[s]}" for s in tag_zusatz)
    jahr = JAHR_GRUND + (", uebertrag REAL" if uebertrag else "")
    return {"tag": tag, "jahr": jahr, "meta": META, **dict(tabellen)}


S1 = {"abschnitt": ABSCHNITT, "konto": KONTO}
S3 = {**S1, "stempel": STEMPEL}
S4 = {**S3, "stand": STAND, "konflikt": KONFLIKT}
STAENDE = {
    "minimal ohne Konto-Spalte": _stand(),                                                             # wie der Nachweis altdb.py
    "15.11.2026 erste Fassung": _stand(("konto",), tabellen=S1),
    "15.11.2026 Urlaub-Übertrag": _stand(("konto",), True, S1),
    "15.11.2026 Attest und Stempeluhr": _stand(("konto", "attest"), True, S3),
    "15.11.2026 Sync": _stand(("konto", "attest"), True, S4),
    "18.11.2026 (1825) Freigabe und Uhrzeiten": _stand(("konto", "attest", "freigabe", "kommen", "gehen", "pause"), True, S4),
    "19. bis 26.11.2026 mit Vermerk": _stand(("konto", "attest", "freigabe", "kommen", "gehen", "pause", "vermerk", "geprueft"), True, S4),
}

# Tage mit Grenzfällen: Schaltjahr, Jahreswechsel, Feiertag, 0 Minuten, HO und Büro an einem Tag, alle ganzen Tage, Uhrzeiten
TAGE = [
    {"datum": "2024-02-29", "ho": 480},
    {"datum": "2024-12-31", "dst": 300, "notiz": "Jahreswechsel =1+1"},
    {"datum": "2025-01-02", "ho": 240, "dst": 240},
    {"datum": "2025-03-03", "art": "urlaub"},
    {"datum": "2025-03-04", "art": "angespart", "konto": 2024},
    {"datum": "2025-03-05", "art": "gleittag"},
    {"datum": "2025-03-06", "art": regeln.KRANK_ATTEST, "attest": "2025-03-06"},
    {"datum": "2025-03-07", "art": regeln.SONDERURLAUB},
    {"datum": "2025-03-10", "art": regeln.KIND_KRANK},
    {"datum": "2025-03-11", "ho": 200, "art": regeln.KRANK_IM_DIENST},
    {"datum": "2025-05-01", "ho": 120},                                    # Feiertag
    {"datum": "2025-06-02", "notiz": "nur Anmerkung, 0 Minuten"},
    {"datum": "2025-12-31", "ho": 1},
    {"datum": "2026-11-26", "ho": 490, "kommen": 480, "gehen": 1000, "pause": 30, "freigabe": 1},
]
JAHRE = [(2024, 30.0, ["2024-12-24"]), (2025, 28.0, [])]
KONTEN = [(2024, 5.0)]
ABSCHNITTE = [("2025-07-01", "2025-12-31", 30.0, "teilzeit", "Mo,Di,Mi,Do,Fr"), ("2026-01-01", "2026-02-28", 0.0, "elternzeit", "")]
GLEITZEIT_START = 60


def tage_im_stand(spalten_tag: str) -> list:
    """Die Tage, die der Stand speichern kann (ein Tag mit einem Feld, das es damals nicht gab, fehlt ganz)."""
    return [t for t in TAGE if all(f in spalten_tag for f in t if f != "datum")]


def alte_sicherung(pfad: str, stand: dict) -> list:
    """Sicherung im Format „stand“ unter „pfad“ anlegen, wie die damalige App sie geschrieben hätte. Rückgabe: die gespeicherten Tage."""
    con = sqlite3.connect(pfad)
    try:
        for name, spalten in stand.items():
            con.execute(f"CREATE TABLE {name} ({spalten})")
        tage = tage_im_stand(stand["tag"])
        for t in tage:
            felder = {"ho": 0, "dst": 0, "art": "", "notiz": "", **t}
            con.execute(f"INSERT INTO tag ({', '.join(felder)}) VALUES ({', '.join('?' * len(felder))})", tuple(felder.values()))
        for j, anspruch, frei in JAHRE:
            con.execute("INSERT INTO jahr (jahr, anspruch, eigene_frei) VALUES (?, ?, ?)", (j, anspruch, json.dumps(frei)))   # damals Datumstexte
        if "konto" in stand:
            con.executemany("INSERT INTO konto VALUES (?, ?)", KONTEN)
        if "abschnitt" in stand:
            con.executemany("INSERT INTO abschnitt (von, bis, wochenstunden, art, arbeitstage) VALUES (?, ?, ?, ?, ?)", ABSCHNITTE)
        con.execute("INSERT INTO meta VALUES ('gleitzeit_start_min', ?)", (str(GLEITZEIT_START),))
        con.commit()
    finally:
        con.close()
    return tage


def bezug(pfad: str, stand: dict) -> Db:
    """Dieselben Daten über die heutige Schnittstelle in eine frische Datenbank (der Sollwert, unabhängig von der Umstellung)."""
    db = Db(pfad)
    for t in tage_im_stand(stand["tag"]):
        f = {"ho": 0, "dst": 0, "art": "", "notiz": "", **t}
        db.tag_setzen(date.fromisoformat(f["datum"]), f["ho"], f["dst"], f["art"], f["notiz"], f.get("konto", 0), f.get("attest", ""),
                      f.get("freigabe", 0), f.get("kommen", -1), f.get("gehen", -1), f.get("pause", 0))
    for j, anspruch, frei in JAHRE:
        db.jahr_setzen(j, anspruch, [date.fromisoformat(d) for d in frei])
    if "konto" in stand:
        for herkunft, tage in KONTEN:
            db.konto_setzen(herkunft, tage)
    if "abschnitt" in stand:
        for von, bis, ws, art, at in ABSCHNITTE:
            db.abschnitt_speichern(Abschnitt(date.fromisoformat(von), date.fromisoformat(bis), ws, art, at))
    db.meta_setzen("gleitzeit_start_min", GLEITZEIT_START)
    return db


def zaehler(db) -> dict:
    """Was die Person sieht: Jahr (mit Quote), Urlaub und Gleitzeit, mit den Regeln dieser Datenbank."""
    konfig.laden(db)
    jahre = sorted({t.datum.year for t in db.tage_alle()})
    return {"jahre": {j: bericht.jahr(db, j, ZEITFORMAT) for j in jahre}, "urlaub": {j: bericht.urlaub_stand(db, j) for j in jahre},
            "gleitzeit": bericht.gleitzeit(db, ZEITFORMAT)}


def tabellen(pfad: str) -> dict:
    """Rohinhalt aller Tabellen (zum Nachweis „Bestand unverändert“)."""
    con = sqlite3.connect(pfad)
    try:
        namen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {n: sorted(con.execute(f"SELECT * FROM {n}").fetchall(), key=repr) for n in namen}
    finally:
        con.close()


def format1(nutzdaten: bytes, schluessel: bytes, salz: bytes, runden: int) -> bytes:
    """Verschlüsselte Sicherung im alten Format 1 (Schlüsselstrom aus HMAC, Prüfsumme HMAC-SHA-256), wie bis 20261116.0410 geschrieben."""
    kopf_json = json.dumps({"art": "sqlite", "erstellt": "2026-11-15T20:00:00", "app": "20261115.2000", "geraet": ""}).encode()
    klar = zlib.compress(struct.pack(">I", len(kopf_json)) + kopf_json + nutzdaten, 6)
    einmal = bytes(range(16))
    kopf = sicherung.KOPF.pack(sicherung.KENNUNG, sicherung.FORMAT_HMAC, sicherung.ABLEITUNG_PBKDF2, runden, salz, einmal, sicherung._probe(schluessel, salz))
    rumpf = kopf + sicherung._strom(schluessel, einmal, klar)
    return rumpf + hmac.digest(schluessel[32:], rumpf, "sha256")


class Grundlage(unittest.TestCase):
    """Wegwerf-Ordner, schnelle Schlüsselableitung (RUNDEN_MIN) und ein Ziel-Gerät mit eigenem Bestand."""

    def setUp(self):
        """Senkt die Schlüssel-Runden und legt eine Datenbank mit einem Tag als Bestand und einen Sicherungsordner an."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.ordner = os.path.join(self.t.name, "ziel")
        os.makedirs(self.ordner)
        self.db = Db(os.path.join(self.ordner, "zeiterfassung.db"))
        self.db.tag_setzen(date(2027, 1, 4), 300, 60, "", "Bestand")
        self.sicherungsordner = os.path.join(self.ordner, "sicherung")

    def tearDown(self):
        """Stellt die Schlüssel-Runden wieder her, setzt die Einstellungen zurück und entfernt den Temp-Ordner."""
        sicherung.RUNDEN = self.runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def pfad(self, name: str) -> str:
        """Datei im Wegwerf-Ordner."""
        return os.path.join(self.t.name, name)


class AlteStaende(Grundlage):
    """Jeder Stand seit Beginn: in einen vollen Bestand einspielen, danach dieselben Zähler wie die frisch geschriebenen Sollwerte."""

    def test_jeder_stand_rechnet_wie_heute(self):
        for name, stand in STAENDE.items():
            with self.subTest(stand=name):
                quelle = self.pfad(f"{len(name)}-{abs(hash(name))}.db")
                tage = alte_sicherung(quelle, stand)
                r = self.db.wiederherstellen(quelle, self.sicherungsordner)
                self.assertEqual(r["tage"], len(tage))
                soll = bezug(self.pfad(f"bezug-{abs(hash(name))}.db"), stand)
                self.assertEqual(zaehler(self.db), zaehler(soll))
                self.assertEqual(self.db.jahr_einstellung(2024)["eigene_frei"], [date(2024, 12, 24)])     # Datumstext zum Objekt umgestellt
                self.assertEqual(self.db.startkonto("gleitzeit"), GLEITZEIT_START)
                self.db.tag_setzen(date(2027, 1, 5), 60, 0, "", "")                                          # danach schreibfähig

    def test_festwerte_von_hand(self):
        """Stand 15.11.2026, von Hand gezählt: Januar 2025 ein Büro-Tag (HO und Büro je 4:00, Quote 50 %), März 2025 je ein Tag jeder ganzen Art (Krank mit Attest kannte dieser Stand noch nicht)."""
        quelle = self.pfad("s1.db")
        alte_sicherung(quelle, STAENDE["15.11.2026 erste Fassung"])
        self.db.wiederherstellen(quelle, self.sicherungsordner)
        konfig.laden(self.db)
        self.assertEqual(bericht.urlaub_stand(self.db, 2025)["genommen"], 1)       # nur der Erholungsurlaub, der angesparte Tag zählt eigen
        januar = bericht.monat(self.db, 2025, 1, ZEITFORMAT)["summe"]
        self.assertEqual((januar["ho_tage"], januar["dst_tage"], januar["ho_min"], januar["dst_min"], januar["quote"]), (0, 1, 240, 240, 0.5))
        maerz = bericht.monat(self.db, 2025, 3, ZEITFORMAT)["summe"]
        self.assertEqual([maerz[k] for k in ("urlaub", "angespart", "gleittage", "sonderurlaub", "kind_krank", "krank_dienst")], [1] * 6)

    def test_heutige_sicherung_und_zsich_beide_formate(self):
        """Heutige .db, verschlüsselt in Format 2 und im alten Format 1: alle drei kommen gleich an."""
        quelle = self.pfad("quelle.db")
        alte_sicherung(quelle, STAENDE["18.11.2026 (1825) Freigabe und Uhrzeiten"])
        heute = Db(quelle)                                     # öffnen stellt auf den heutigen Stand um
        roh = heute.sicherung_bytes()
        soll = zaehler(heute)
        salz = bytes(16)
        schluessel = sicherung.schluessel_ableiten(PASSWORT, salz, sicherung.RUNDEN_MIN)
        for art, datei in (("db", roh), ("zsich Format 2", sicherung.packen(roh, "sqlite", schluessel, salz, sicherung.RUNDEN_MIN)),
                           ("zsich Format 1", format1(roh, schluessel, salz, sicherung.RUNDEN_MIN))):
            with self.subTest(art=art):
                if art == "db":
                    with open(self.pfad("heute.db"), "wb") as f:
                        f.write(datei)
                    self.db.wiederherstellen(self.pfad("heute.db"), self.sicherungsordner)
                else:
                    sicherung.wiederherstellen(self.db, self.ordner, datei, PASSWORT)
                self.assertEqual(zaehler(self.db), soll)

    def test_handy_sicherung_eigenes_und_fremdes_geraet(self):
        """Eigenes Gerät ohne Passwort (Schlüssel in geraet.json), fremdes Gerät nur mit dem richtigen Passwort; eine Sync-Datei ist keine Sicherung."""
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        g = sicherung.geraet_lesen(self.ordner)
        schluessel, salz = bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"])
        datei = sicherung.packen(self.db.sicherung_bytes(), "sqlite", schluessel, salz, g["runden"])
        self.db.tag_setzen(date(2027, 1, 4), 0, 0, "", "")
        self.assertEqual(sicherung.wiederherstellen(self.db, self.ordner, datei)["tage"], 1)
        fremd = os.path.join(self.t.name, "fremd")
        os.makedirs(fremd)
        db_fremd = Db(os.path.join(fremd, "zeiterfassung.db"))
        for passwort, text in ((None, sicherung.PASSWORT_NOETIG), ("falsch-1234", sicherung.FALSCHES_PASSWORT)):
            with self.assertRaises(sicherung.SicherungFehler) as e:
                sicherung.wiederherstellen(db_fremd, fremd, datei, passwort)
            self.assertEqual(str(e.exception), text)
        self.assertEqual(sicherung.wiederherstellen(db_fremd, fremd, datei, PASSWORT)["tage"], 1)
        sync_datei = sicherung.packen(b"{}", "abgleich", schluessel, salz, g["runden"])
        with self.assertRaises(sicherung.SicherungFehler):
            sicherung.wiederherstellen(self.db, self.ordner, sync_datei)

    def test_echte_sicherung_von_1825(self):
        """Die verschlüsselte Sicherung der Fassung 20261118.1825 aus tests/altstand (Passwort dort in der README)."""
        import base64
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "altstand", "zeiterfassung-2026-11-18_182500-000000.zsich.b64")) as f:
            datei = base64.b64decode(f.read())
        r = sicherung.wiederherstellen(self.db, self.ordner, datei, "altstand-passwort-1")
        self.assertGreater(r["tage"], 0)
        self.assertEqual(r["tage"], len(self.db.tage_alle()))


# Texte, die eine Ablehnung zeigen darf (keine Pfade, keine Technik)
ERLAUBTE_MELDUNGEN = {SICHERUNG_FREMD, SICHERUNG_BESCHAEDIGT, SICHERUNG_KEINE_DB, SICHERUNG_UNLESBAR, SICHERUNG_ZU_GROSS, sicherung.KEINE_SICHERUNG,
                      sicherung.BESCHAEDIGT, sicherung.FALSCHES_PASSWORT, sicherung.PASSWORT_NOETIG, sicherung.ZU_NEU,
                      "Diese Datei ist keine Sicherung des Datenbestands."}
MELDUNG_VORSILBE = "Die Sicherung enthält "                  # die Zeilenprüfung nennt, was nicht stimmt (Art und Datum, nie Werte)
VERRAET = ("sqlite", "Traceback", "Error", "\\", "/", ".py", "SELECT", "pruefung.db")


class Ablehnung(Grundlage):
    """Hilfen: eine gültige Sicherung „gut“, Einspielen, Ablehnung samt unverändertem Bestand und Sicherungsordner prüfen."""

    def setUp(self):
        """Legt eine alte, gültige Sicherung (19. bis 26.11.2026 mit Vermerk) an und öffnet sie einmal."""
        super().setUp()
        self.gut = self.pfad("gut.db")
        alte_sicherung(self.gut, STAENDE["19. bis 26.11.2026 mit Vermerk"])
        Db(self.gut)

    def bestand(self) -> tuple:
        """Tabellen der Datenbank und Dateien im Sicherungsordner."""
        dateien = sorted(os.listdir(self.sicherungsordner)) if os.path.isdir(self.sicherungsordner) else []
        return tabellen(self.db.pfad), dateien

    def abgelehnt(self, roh: bytes, verschluesselt=False, passwort=None):
        """roh einspielen: abgelehnt mit erlaubter Meldung, nichts geändert."""
        vorher = self.bestand()
        with self.assertRaises(konfig.Meldung) as e:
            self.einspielen(roh, verschluesselt, passwort)
        self.meldung_ok(str(e.exception))
        self.assertEqual(self.bestand(), vorher)

    def einspielen(self, roh: bytes, verschluesselt=False, passwort=None):
        """roh als .db oder .zsich einspielen."""
        if verschluesselt:
            return sicherung.wiederherstellen(self.db, self.ordner, roh, passwort)
        p = self.pfad("hoch.db")
        with open(p, "wb") as f:
            f.write(roh)
        return self.db.wiederherstellen(p, self.sicherungsordner)

    def meldung_ok(self, text: str):
        """Nur bekannte Texte, nichts Internes."""
        self.assertTrue(text in ERLAUBTE_MELDUNGEN or text.startswith(MELDUNG_VORSILBE), text)
        for wort in VERRAET:
            self.assertNotIn(wort, text)

    def fremde_db(self, sql: str) -> bytes:
        """SQLite-Datei mit dem Aufbau „sql“."""
        p = self.pfad(f"fremd-{abs(hash(sql))}.db")
        con = sqlite3.connect(p)
        con.executescript(sql)
        con.commit()
        con.close()
        with open(p, "rb") as f:
            return f.read()

class Manipuliert(Ablehnung):
    """Veränderte, abgeschnittene, fremde und übergroße Dateien: abgelehnt mit einer erlaubten Meldung, Bestand und Sicherungsordner unverändert."""

    def test_gekippte_bytes_abgelehnt_oder_sauber(self):
        """Nicht jedes gekippte Byte ist erkennbar (SQLite hat keine Prüfsumme). Dann muss die Datei aber gültig sein: danach schreib- und rechenfähig."""
        with open(self.gut, "rb") as f:
            gut = f.read()
        for stelle in list(range(0, 100)) + list(range(100, len(gut), 401)):
            roh = bytearray(gut)
            roh[stelle] ^= 0xFF
            with self.subTest(stelle=stelle):
                vorher = self.bestand()
                try:
                    self.einspielen(bytes(roh))
                except konfig.Meldung as e:
                    self.meldung_ok(str(e))
                    self.assertEqual(self.bestand(), vorher)
                    continue
                zaehler(self.db)
                self.db.tag_setzen(date(2027, 2, 1), 60, 0, "", "")
                self.db.wiederherstellen(self.gut, self.sicherungsordner)          # wieder sauberer Bestand für die nächste Stelle

    def test_abgeschnitten(self):
        """Abgeschnitten wird abgelehnt. Fehlen am Ende nur Nullen der letzten Seite (SQLite liest sie als Nullen), ist der Inhalt derselbe."""
        with open(self.gut, "rb") as f:
            gut = f.read()
        for laenge in (0, 15, 16, 99, 100, 512, 4096, len(gut) // 2, len(gut) - 4096, len(gut) - 4095):
            with self.subTest(laenge=laenge):
                self.abgelehnt(gut[:laenge])
        nullen = len(gut) - len(gut.rstrip(b"\0"))
        if nullen:
            self.einspielen(gut[:-nullen])
            self.assertEqual(tabellen(self.db.pfad)["tag"], tabellen(self.gut)["tag"])

    def test_fremde_sqlite_mit_schadteilen(self):
        grund = f"CREATE TABLE tag ({TAG_GRUND}); CREATE TABLE meta ({META});"
        for sql in (grund + "CREATE TABLE fremd (a);",
                    grund + "CREATE VIEW sicht AS SELECT * FROM tag;",
                    grund + "CREATE TRIGGER boese AFTER INSERT ON tag BEGIN DELETE FROM meta; END;",
                    grund + "CREATE TRIGGER boese2 BEFORE UPDATE ON meta BEGIN SELECT 1; END;",
                    "CREATE TABLE tag (datum TEXT); CREATE TABLE meta (k, v);",                       # Tabellen der App, aber zu schmal
                    f"CREATE TABLE tag ({TAG_GRUND});",                                                    # meta fehlt
                    "CREATE TABLE kunden (id INTEGER PRIMARY KEY, name TEXT); INSERT INTO kunden VALUES (1, 'x');"):   # Datei eines anderen Programms
            with self.subTest(sql=sql[-60:]):
                self.abgelehnt(self.fremde_db(sql))

    def test_falsche_werte(self):
        """Riesige Werte, Datum außerhalb 1970 bis 2200, falsche Typen, nan."""
        grund = f"CREATE TABLE tag ({TAG_GRUND}); CREATE TABLE meta ({META}); CREATE TABLE jahr ({JAHR_GRUND}); "
        for werte in ("INSERT INTO tag (datum, ho) VALUES ('2026-03-02', 9223372036854775807)",
                      "INSERT INTO tag (datum, ho) VALUES ('2026-03-02', -1)",
                      "INSERT INTO tag (datum, ho) VALUES ('2026-03-02', '8:00')",
                      "INSERT INTO tag (datum, ho) VALUES ('2026-03-02', 4.5)",
                      "INSERT INTO tag (datum, ho) VALUES ('2026-03-02', x'00')",
                      "INSERT INTO tag (datum, ho) VALUES ('1969-12-31', 60)",
                      "INSERT INTO tag (datum, ho) VALUES ('2201-01-01', 60)",
                      "INSERT INTO tag (datum, ho) VALUES ('2026-3-2', 60)",
                      "INSERT INTO tag (datum, art) VALUES ('2026-03-02', 'ferien')",
                      "INSERT INTO jahr VALUES (2026, 1e308, '[]')",
                      "INSERT INTO jahr VALUES (2026, 30, '[\"2401-01-01\"]')",
                      "INSERT INTO jahr VALUES (1969, 30, '[]')",
                      "INSERT INTO meta VALUES ('gleitzeit_start_min', '1e999')",
                      "INSERT INTO meta VALUES ('eintraege_2201-01-01', '[]')"):
            with self.subTest(werte=werte):
                self.abgelehnt(self.fremde_db(grund + werte + ";"))

    def test_zu_gross(self):
        self.abgelehnt(b"SQLite format 3\x00" + b"\x00" * SICHERUNG_MAX)

    def test_dateien_anderer_programme(self):
        for roh in (b"\x89PNG\r\n\x1a\n" + bytes(200), b"PK\x03\x04" + bytes(200), b"%PDF-1.7\n" + bytes(200), "Datum;HO\n".encode(),
                    b"ZEITSICH", b"\xef\xbb\xbf{\"tage\": []}"):
            with self.subTest(roh=roh[:8]):
                self.abgelehnt(roh)
                self.abgelehnt(roh, verschluesselt=True, passwort=PASSWORT)

    def test_zsich_veraendert_abgeschnitten_falsches_passwort(self):
        """Verschlüsselte Sicherung: jedes gekippte Byte und jedes Abschneiden wird erkannt (Prüfsumme), falsches Passwort klar gemeldet."""
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        g = sicherung.geraet_lesen(self.ordner)
        with open(self.gut, "rb") as f:
            datei = sicherung.packen(f.read(), "sqlite", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"])
        kopf = sicherung.KOPF.size
        for stelle in list(range(0, kopf + 8)) + list(range(kopf + 8, len(datei), 211)) + [len(datei) - 1]:
            if 13 <= stelle < 29:                              # Salz: ohne Passwort gilt die Datei dann als fremd; mit Passwort hier zu langsam
                continue
            roh = bytearray(datei)
            roh[stelle] ^= 0x01
            with self.subTest(stelle=stelle):
                self.abgelehnt(bytes(roh), verschluesselt=True)
        for laenge in (0, 8, kopf, kopf + 16, len(datei) - 1):
            with self.subTest(laenge=laenge):
                self.abgelehnt(datei[:laenge], verschluesselt=True)
        self.abgelehnt(datei, verschluesselt=True, passwort="falsch-1234")

    def test_zsich_mit_gueltigem_umschlag_und_schadinhalt(self):
        """Richtig verschlüsselt, innen aber eine Datenbank mit Trigger: die Prüfung der Datenbank greift auch hier."""
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        g = sicherung.geraet_lesen(self.ordner)
        innen = self.fremde_db(f"CREATE TABLE tag ({TAG_GRUND}); CREATE TABLE meta ({META}); CREATE TRIGGER t AFTER INSERT ON tag BEGIN DELETE FROM meta; END;")
        datei = sicherung.packen(innen, "sqlite", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"])
        self.abgelehnt(datei, verschluesselt=True)
        self.abgelehnt(sicherung.packen(b"kein sqlite", "sqlite", bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"]), g["runden"]), verschluesselt=True)


# Tabellen mit den Namen der App, aber fremdem Aufbau: Die Datei wäre lesbar, danach stünden Tage doppelt oder das Schreiben schlüge fehl
FREMDER_AUFBAU = {
    "tag ohne Schlüssel, Datum doppelt": f"CREATE TABLE tag (datum TEXT, ho INTEGER, dst INTEGER, art TEXT, notiz TEXT); CREATE TABLE meta ({META}); "
                                         "INSERT INTO tag VALUES ('2026-03-02', 60, 0, '', ''), ('2026-03-02', 120, 0, '', '');",
    "meta ohne Schlüssel": f"CREATE TABLE tag ({TAG_GRUND}); CREATE TABLE meta (k TEXT, v TEXT NOT NULL);",
    "Schlüssel mit anderem Typ": f"CREATE TABLE tag ({TAG_GRUND}); CREATE TABLE meta ({META}); CREATE TABLE abschnitt (id TEXT PRIMARY KEY, von TEXT NOT NULL, "
                                 "bis TEXT NOT NULL, wochenstunden REAL NOT NULL, art TEXT NOT NULL, arbeitstage TEXT NOT NULL);",
    "Pflichtspalte ohne Vorgabe": f"CREATE TABLE tag ({TAG_GRUND}, x TEXT NOT NULL); CREATE TABLE meta ({META});",
    "eigene CHECK-Regel": f"CREATE TABLE tag ({TAG_GRUND}, CHECK (ho < 100)); CREATE TABLE meta ({META});",
    "CHECK an einer Spalte": f"CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0 CHECK (ho < 100), dst INTEGER NOT NULL DEFAULT 0, "
                             f"art TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT ''); CREATE TABLE meta ({META});",
    "UNIQUE an einer Spalte": f"CREATE TABLE tag ({TAG_GRUND}, UNIQUE (ho)); CREATE TABLE meta ({META});",
    "eigener Index": f"CREATE TABLE tag ({TAG_GRUND}); CREATE TABLE meta ({META}); CREATE UNIQUE INDEX u ON tag (ho);",
    "erzeugte Spalte": f"CREATE TABLE tag ({TAG_GRUND}, y INTEGER GENERATED ALWAYS AS (ho * 2)); CREATE TABLE meta ({META});",
    "Fremdschlüssel": f"CREATE TABLE tag ({TAG_GRUND}); CREATE TABLE meta ({META}, FOREIGN KEY (k) REFERENCES tag (datum));",
    "ohne rowid": f"CREATE TABLE tag ({TAG_GRUND}) WITHOUT ROWID; CREATE TABLE meta ({META});",
    "STRICT": f"CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INTEGER, dst INTEGER, art TEXT, notiz TEXT) STRICT; CREATE TABLE meta ({META});",
    # SQLite speichert einen Zeilenkommentar im Schema mit: Der Text endet dann trotz Zusatz mit „)“
    "ohne rowid, Kommentar dahinter": f"CREATE TABLE tag ({TAG_GRUND}) WITHOUT ROWID --)\n; CREATE TABLE meta ({META});",
    "STRICT, Kommentar dahinter": f"CREATE TABLE tag ({TAG_GRUND}) STRICT --)\n; CREATE TABLE meta ({META});",
    # Leere Tabelle mit anderem Spaltentyp: Danach stünden neue Zahlen als Text, und jede Rechnung bräche ab
    "Zahlspalte als Text": f"CREATE TABLE tag ({TAG_GRUND.replace('ho INTEGER', 'ho TEXT')}); CREATE TABLE meta ({META});",
    "Urlaubskonto als Text": f"CREATE TABLE tag ({TAG_GRUND}); CREATE TABLE meta ({META}); CREATE TABLE konto (herkunft INTEGER PRIMARY KEY, tage TEXT NOT NULL);",
}


class FremderAufbau(Ablehnung):
    """Erlaubte Tabellennamen mit fremdem Aufbau werden abgelehnt (Debugging 29.11.2026: vorher angenommen, danach Tage doppelt oder Schreiben gescheitert)."""

    def test_fremder_aufbau_abgelehnt(self):
        for name, sql in FREMDER_AUFBAU.items():
            with self.subTest(fall=name):
                self.abgelehnt(self.fremde_db(sql))

    def test_alle_alten_staende_bestehen_die_formpruefung(self):
        """Gegenprobe: die Stände der Geschichte (auch mit den alten Spalten vermerk und geprueft) gehen weiter durch."""
        for name, stand in STAENDE.items():
            with self.subTest(stand=name):
                quelle = self.pfad(f"g-{abs(hash(name))}.db")
                alte_sicherung(quelle, stand)
                self.db.wiederherstellen(quelle, self.sicherungsordner)
                self.db.tag_setzen(date(2027, 2, 1), 480, 0, "", "")

    def test_alte_sqlite_ohne_pragma_table_list(self):
        """SQLite vor 3.37 (Pyodide, Chaquopy) kennt pragma_table_list nicht: Der Schema-Text entscheidet, mit demselben Ergebnis."""
        from daten import db as db_modul
        with mock.patch.object(db_modul, "_zusatz_aus_pragma", side_effect=sqlite3.OperationalError("no such table: pragma_table_list")):
            self.test_fremder_aufbau_abgelehnt()
            self.test_alle_alten_staende_bestehen_die_formpruefung()


class HilfeWiederherstellen(unittest.TestCase):
    """Die Hilfe führt Schritt für Schritt durch das Wiederherstellen und zeigt, wie man es gefahrlos übt (nur mit dem Modul Sicherung)."""

    def test_anleitung_in_schritten(self):
        from tests import test_hilfe
        for plattform in ("server", "desktop", "android", "browser"):
            with self.subTest(plattform=plattform):
                seite = test_hilfe.hilfe(plattform=plattform)
                self.assertIn("wiederherstellen", seite["schluessel"])
                teil = seite["html"].split('data-abschnitt="wiederherstellen"')[1].split("data-abschnitt=")[0]
                self.assertGreaterEqual(teil.count("<li>"), 5)
                for wort in ("Sicherung herunterladen", "Datei auswählen", "Alles ersetzen", "Stand davor", "Üben"):
                    self.assertIn(wort, teil)
        self.assertNotIn("wiederherstellen", test_hilfe.hilfe(konfig={"module_aus": ["sicherung"]})["schluessel"])


if __name__ == "__main__":
    unittest.main()
