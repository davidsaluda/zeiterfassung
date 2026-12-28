# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sync-Format 14 (26.12.2026): Der Urlaubsanspruch in jahr darf leer sein, leer heißt Regel „Urlaubstage pro Jahr“. Umstellung alter Datenbanken
(Sicherung davor, Ende des Prozesses, Wiederholung), Sicherungen, Geräte mit gemischten Fassungen, „Wieder nach Regel“ mit Rückgängig,
gleiche Werte auf allen Seiten. Das Verhalten je Eingabeweg prüft test_gegen_dbg8_2612_reste.py. Nur Wegwerf-Datenbanken, von Hand gerechnet."""
import contextlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
import test_ui_abwesenheit  # noqa: E402
from ausgabe import dokument, export  # noqa: E402
from daten import demo, konfig, rueckgaengig, sync  # noqa: E402
from daten.db import Db  # noqa: E402
from kern import bericht, planung, zutun  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from routen.routen_urlaub import urlaub_speichern  # noqa: E402
from tests import test_gegen_dbg_2512_kern as g1  # noqa: E402  (als Module: sonst liefen ihre Testklassen hier doppelt)
from tests import test_gegen_dbg4_2612_kern as g4  # noqa: E402
from tests import test_gegen_dbg8_2612_reste as g8  # noqa: E402
from tests.test_gegen_resturlaub import heute_ist  # noqa: E402
from tests.vorlage import server_starten, standard_db  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
JAHR, FREI = g8.JAHR, g8.FREI
AB_WERK, NEU, EIGEN = g8.AB_WERK, g8.NEU, g8.EIGEN
regel, anspruch, freier_tag, eintragen = g8.regel, g8.anspruch, g8.freier_tag, g8.eintragen
ALTES_FORMAT = 13
# Tabelle jahr, wie sie jede Fassung bis Format 13 anlegt (Spalte uebertrag kam per ALTER TABLE dazu)
JAHR_BIS_13 = "CREATE TABLE jahr (jahr INTEGER PRIMARY KEY, anspruch REAL NOT NULL, eigene_frei TEXT NOT NULL DEFAULT '[]', uebertrag REAL)"
ALTE_ZEILEN = [(2026, 30.0, "[]", None), (2027, 27.5, '[{"datum": "2027-05-07", "name": "Brücke"}]', 4.0), (2028, 0.0, "[]", -2.0)]


def alt_machen(pfad: str) -> None:
    """Baut die Tabelle jahr einer heutigen Datenbank auf den Stand bis Format 13 zurück und füllt sie mit ALTE_ZEILEN."""
    with contextlib.closing(sqlite3.connect(pfad)) as c, c:
        c.execute("DROP TABLE jahr")
        c.execute(JAHR_BIS_13)
        c.executemany("INSERT INTO jahr (jahr, anspruch, eigene_frei, uebertrag) VALUES (?,?,?,?)", ALTE_ZEILEN)


def zeilen(pfad: str) -> list:
    """Die Zeilen der Tabelle jahr direkt aus der Datei."""
    with contextlib.closing(sqlite3.connect(pfad)) as c:
        return c.execute("SELECT jahr, anspruch, eigene_frei, uebertrag FROM jahr ORDER BY jahr").fetchall()


def pflicht(pfad: str) -> bool:
    """True, solange die Datei für den Anspruch einen Wert verlangt."""
    with contextlib.closing(sqlite3.connect(pfad)) as c:
        return any(name == "anspruch" and notnull for _, name, _, notnull, *_ in c.execute("PRAGMA table_info(jahr)"))


class Umstellung(unittest.TestCase):
    """Alte Datenbank: Anspruch darf danach leer sein, kein Wert ändert sich, davor liegt eine Kopie."""

    def setUp(self):
        """Datenbank bis Format 13 mit einem Tag und drei Jahren."""
        db = standard_db(self)
        db.tag_setzen(date(2027, 6, 7), 480, 0, "", "")
        self.pfad, self.stand = db.pfad, db.saetze()
        alt_machen(self.pfad)

    def kopien(self) -> list:
        """Pfade der Kopien vor der Umstellung."""
        ordner = os.path.join(os.path.dirname(self.pfad), "sicherung")
        return [os.path.join(ordner, f) for f in (os.listdir(ordner) if os.path.isdir(ordner) else []) if f.startswith("vor-umstellung-")]

    def test_werte_bleiben_und_kopie_liegt_davor(self):
        Db(self.pfad)
        self.assertFalse(pflicht(self.pfad))
        self.assertEqual(zeilen(self.pfad), ALTE_ZEILEN)
        kopien = self.kopien()
        self.assertEqual(len(kopien), 1)
        self.assertTrue(pflicht(kopien[0]))
        self.assertEqual(zeilen(kopien[0]), ALTE_ZEILEN)

    def test_zweiter_start_stellt_nichts_mehr_um(self):
        Db(self.pfad)
        kopien = self.kopien()
        with open(self.pfad, "rb") as f:
            vorher = f.read()
        Db(self.pfad)
        with open(self.pfad, "rb") as f:
            self.assertEqual(f.read(), vorher)
        self.assertEqual(self.kopien(), kopien)

    def test_kein_vermerk_im_protokoll(self):
        """Zwei Geräte mit denselben alten Daten bleiben gleich: Die Umstellung ist keine Änderung der Person."""
        self.assertEqual({k: s for k, s in Db(self.pfad).saetze().items() if k[0] != "jahr"}, self.stand)
        self.assertEqual([s["fassung"] for k, s in Db(self.pfad).saetze().items() if k[0] == "jahr"], [{"alt": 1}] * len(ALTE_ZEILEN))

    def test_ende_nach_jeder_anweisung(self):
        """Nach dem Ende an jeder Stelle steht die Tabelle ganz alt oder ganz neu da; der nächste Start vollendet."""
        with open(self.pfad, "rb") as f:
            roh = f.read()
        for nummer in range(1, 1000):
            with open(self.pfad, "wb") as f:
                f.write(roh)
            beendet = False
            with g4.ende_nach(nummer):
                try:
                    Db(self.pfad)
                except g4.Beendet:
                    beendet = True
            with self.subTest(anweisung=nummer):
                self.assertEqual(zeilen(self.pfad), ALTE_ZEILEN)
                Db(self.pfad)
                self.assertEqual((zeilen(self.pfad), pflicht(self.pfad)), (ALTE_ZEILEN, False))
            if not beendet:
                break
        self.assertGreater(nummer, 20)

    def test_echtes_prozess_ende_mitten_im_umbau(self):
        """Der Prozess endet ohne jedes Aufräumen (os._exit), sobald die alte Tabelle weg ist: SQLite rollt beim nächsten Öffnen zurück."""
        prog = ("import os, sqlite3, sys, functools\n"
                "class V(sqlite3.Connection):\n"
                "    def execute(self, sql, *w):\n"
                "        r = super().execute(sql, *w)\n"
                "        if sql.startswith('DROP TABLE jahr'):\n"
                "            super().execute('PRAGMA cache_spill=1'); os._exit(7)\n"
                "        return r\n"
                "sqlite3.connect = functools.partial(sqlite3.connect, factory=V)\n"
                "from daten.db import Db\n"
                "Db(sys.argv[1])\n")
        r = subprocess.run([sys.executable, "-c", prog, self.pfad], env={**os.environ, "PYTHONPATH": APP}, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 7, r.stderr)
        self.assertEqual((zeilen(self.pfad), pflicht(self.pfad)), (ALTE_ZEILEN, True))
        Db(self.pfad)
        self.assertEqual((zeilen(self.pfad), pflicht(self.pfad)), (ALTE_ZEILEN, False))

    def test_scheitert_die_kopie_wird_nichts_umgestellt(self):
        with mock.patch.object(Db, "_kopieren", side_effect=OSError("voll")), self.assertRaises(OSError):
            Db(self.pfad)
        self.assertEqual((zeilen(self.pfad), pflicht(self.pfad)), (ALTE_ZEILEN, True))


class Sicherungen(unittest.TestCase):
    """Alte Sicherungen bleiben lesbar, neue tragen das leere Feld; Ungültiges wird weiter abgelehnt."""

    def setUp(self):
        """Eine Quelle mit einem Tag und der Ordner für den Stand davor."""
        self.quelle, self.db = standard_db(self), standard_db(self)
        self.quelle.tag_setzen(date(2027, 6, 7), 480, 0, "", "")
        self.davor = os.path.join(os.path.dirname(self.db.pfad), "davor")

    def einspielen(self) -> None:
        """Spielt die Quelle ein und lädt ihre Regeln."""
        self.db.wiederherstellen(self.quelle.pfad, self.davor, neuester_stand=True)
        konfig.laden(self.db)

    def test_alte_sicherung_behaelt_ihre_werte(self):
        alt_machen(self.quelle.pfad)
        self.einspielen()
        self.assertEqual((zeilen(self.db.pfad), pflicht(self.db.pfad)), (ALTE_ZEILEN, False))
        regel(self.db, NEU)
        self.assertEqual([anspruch(self.db, j) for j in (2026, 2027, 2028)], [30, 27.5, 0])

    def test_neue_sicherung_mit_leerem_anspruch(self):
        freier_tag(self.quelle, FREI)
        eintragen(self.db, EIGEN)
        self.einspielen()
        regel(self.db, NEU)
        self.assertEqual((anspruch(self.db), self.db.eigene_frei_tage(JAHR)), (NEU, {date.fromisoformat(FREI)}))

    def test_ungueltiger_anspruch_wird_abgelehnt(self):
        for wert in (-1, 5000, "viel"):
            with self.subTest(anspruch=wert):
                with contextlib.closing(sqlite3.connect(self.quelle.pfad)) as c, c:
                    c.execute("INSERT OR REPLACE INTO jahr (jahr, anspruch) VALUES (?,?)", (JAHR, wert))
                with self.assertRaises(konfig.Meldung):
                    self.einspielen()


class WiederNachRegel(unittest.TestCase):
    """PUT /api/urlaub mit anspruch null: Das Jahr folgt wieder der Regel, Rückgängig holt den eigenen Wert zurück."""

    def setUp(self):
        """Eigener Anspruch 25, ein freier Tag und ein Übertrag von Hand."""
        self.db = standard_db(self)
        urlaub_speichern(self.db, {"jahr": JAHR, "anspruch": EIGEN, "eigene_frei": [{"datum": FREI, "name": "Brücke"}], "uebertrag": 4})

    def stand(self) -> tuple:
        """Anspruch, ob er eingetragen ist, und der Wert der Regel, wie die Seite Urlaub sie bekommt."""
        u = bericht.urlaub_stand(self.db, JAHR)
        return u["erholung"], u["anspruch_hand"], u["anspruch_regel"]

    def nach_regel(self) -> dict:
        """Der Knopf „Wieder nach Regel“."""
        return urlaub_speichern(self.db, {"jahr": JAHR, "anspruch": None})

    def test_folgt_wieder_und_rest_bleibt(self):
        self.assertEqual(self.stand(), (EIGEN, True, AB_WERK))
        self.assertIn("rueckgaengig", self.nach_regel())
        self.assertEqual(self.stand(), (AB_WERK, False, AB_WERK))
        regel(self.db, NEU)
        self.assertEqual(self.stand(), (NEU, False, NEU))
        e = self.db.jahr_einstellung(JAHR)
        self.assertEqual((e["uebertrag"], self.db.eigene_feiertage(JAHR)), (4, [{"datum": date.fromisoformat(FREI), "name": "Brücke"}]))

    def test_rueckgaengig(self):
        kennung = self.nach_regel()["rueckgaengig"]["id"]
        self.assertTrue(rueckgaengig.offen(self.db))                          # so lange wartet das Synchronisieren
        rueckgaengig.anwenden(self.db, kennung)
        regel(self.db, NEU)
        self.assertEqual(self.stand(), (EIGEN, True, NEU))
        self.assertEqual((self.db.jahr_einstellung(JAHR)["uebertrag"], self.db.eigene_feiertage(JAHR)), (4, [{"datum": date.fromisoformat(FREI), "name": "Brücke"}]))

    def test_rueckgaengig_behaelt_spaetere_eingaben(self):
        """Ein freier Tag nach dem Knopf bleibt; ein neuer eigener Anspruch wird nicht überschrieben (409)."""
        kennung = self.nach_regel()["rueckgaengig"]["id"]
        freier_tag(self.db)
        rueckgaengig.anwenden(self.db, kennung)
        self.assertEqual((self.stand()[0], self.db.eigene_frei_tage(JAHR)), (EIGEN, set()))
        kennung = self.nach_regel()["rueckgaengig"]["id"]
        eintragen(self.db, 27)
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, kennung)
        self.assertEqual((f.exception.status, self.stand()[0]), (409, 27))

    def test_ohne_eigenen_wert_aendert_der_knopf_nichts(self):
        self.nach_regel()
        vorher = self.db.saetze()
        self.assertEqual(self.nach_regel(), {"ok": True})
        self.assertEqual(self.db.saetze(), vorher)
        urlaub_speichern(self.db, {"jahr": 2031, "anspruch": None})
        self.assertNotIn(("jahr", "2031"), self.db.saetze())

    def test_leeres_feld_ist_kein_knopf(self):
        for wert in ("", " ", False):
            with self.subTest(anspruch=wert), self.assertRaises(Fehler):
                urlaub_speichern(self.db, {"jahr": JAHR, "anspruch": wert})
        self.assertEqual(self.stand(), (EIGEN, True, AB_WERK))

    def test_konto_und_resturlaub_behalten_beruehren_das_jahr_nicht(self):
        """Kein Satz des Jahres ohne Angabe zum Jahr: Sonst brauchten ältere Geräte das Update ohne Not."""
        urlaub_speichern(self.db, {"jahr": 2031, "konten": [{"herkunft": 2030, "tage": 3}], "resturlaub_behalten": True})
        self.assertNotIn(("jahr", "2031"), self.db.saetze())
        self.assertEqual((self.db.konten()[0].tage, bericht.resturlaub_behalten(self.db, 2031)), (3, True))
        urlaub_speichern(self.db, {"jahr": JAHR, "konten": [{"herkunft": 2026, "tage": 2}], "resturlaub_behalten": True})
        self.assertEqual(self.stand(), (EIGEN, True, AB_WERK))


class WiederNachRegelImDienst(unittest.TestCase):
    """Der Weg über HTTP: Knopf, Leiste und Rückgängig."""

    def setUp(self):
        """Startet einen Dienst mit leerer Datenbank."""
        server_starten(self)
        self.addCleanup(konfig.zuruecksetzen)

    senden = g4.Gleichzeitig.senden

    def test_knopf_und_rueckgaengig(self):
        self.assertEqual(self.senden("PUT", "/api/urlaub", {"jahr": JAHR, "anspruch": EIGEN})[0], 200)
        status, text = self.senden("PUT", "/api/urlaub", {"jahr": JAHR, "anspruch": None})
        self.assertEqual(status, 200, text)
        u = json.loads(self.senden("GET", f"/api/urlaub/{JAHR}")[1])
        self.assertEqual((u["erholung"], u["anspruch_hand"], u["anspruch_regel"]), (AB_WERK, False, AB_WERK))
        self.assertEqual(self.senden("POST", "/api/rueckgaengig", {"id": json.loads(text)["rueckgaengig"]["id"]})[0], 200)
        u = json.loads(self.senden("GET", f"/api/urlaub/{JAHR}")[1])
        self.assertEqual((u["erholung"], u["anspruch_hand"]), (EIGEN, True))


class GemischteFassungen(g1.Geraete):
    """Geräte a und c haben Format 14, b läuft mit Format 13 und prüft den Anspruch streng wie bisher."""

    def setUp(self):
        """Drei Geräte; b ist alt, bis aktualisieren() es umstellt."""
        konfig.zuruecksetzen()
        super().setUp()
        self.o["c"] = os.path.join(self.t.name, "c")
        self.jetzt["c"] = self.jetzt["a"]
        self.db["c"] = self.neu("c")
        self.alt, self.antwort = {"b"}, {}

    @staticmethod
    def wert_jahr_13(schluessel, w):
        """Prüfung des Jahres bis Format 13: Der Anspruch ist eine Zahl."""
        if w["anspruch"] is None:
            raise ValueError("Zahl")
        return sync._wert_jahr(schluessel, w)

    def lauf(self, n: str) -> dict:
        """Ein Sync-Lauf von n, für ein altes Gerät mit Format 13. Merkt die Antwort je Gerät."""
        with contextlib.ExitStack() as alt:
            if n in self.alt:
                alt.enter_context(mock.patch.object(sync, "FORMAT", ALTES_FORMAT))
                alt.enter_context(mock.patch.dict(sync.WERT_PRUEFEN, jahr=self.wert_jahr_13))
            self.antwort[n] = super().lauf(n)
        return self.antwort[n]

    def format(self, n: str) -> int:
        """Format der Sync-Datei, die Gerät n heute schriebe."""
        return json.loads(sync.paket(self.db[n]))["format"]

    def auf(self, n: str) -> float:
        """Anspruch auf Gerät n mit dessen eigenen Regeln."""
        konfig.laden(self.db[n])
        return anspruch(self.db[n])

    def test_ohne_leeren_anspruch_bleibt_die_datei_fuer_alle_lesbar(self):
        eintragen(self.a, EIGEN)
        self.a.konto_setzen(2026, 3)
        self.alle_runden()
        self.assertEqual({n: (self.format(n), self.antwort[n]["ok"], self.auf(n)) for n in "abc"}, dict.fromkeys("abc", (ALTES_FORMAT, True, EIGEN)))

    def test_altes_geraet_wartet_und_verliert_nichts(self):
        """b meldet „bitte aktualisieren“, behält seine Eingaben und bekommt nach dem Update alles; seine Eingaben kommen dann auch an."""
        self.a.tag_setzen(date(2027, 6, 7), 480, 0, "", "von a")
        freier_tag(self.a, FREI)
        self.db["c"].tag_setzen(date(2027, 6, 9), 0, 300, "", "von c")
        self.lauf("a")
        self.b.tag_setzen(date(2027, 6, 8), 0, 420, "", "von b")
        self.alle_runden()
        self.assertEqual(self.format("a"), sync.FORMAT)
        self.assertEqual((self.antwort["b"]["ok"], self.antwort["b"]["fehler"]), (False, sync.ZU_NEU))
        self.assertEqual([t.notiz for t in self.b.tage(JAHR)], ["von b"])
        self.assertNotIn(("jahr", str(JAHR)), self.b.saetze())
        self.assertTrue(self.antwort["a"]["ok"] and self.antwort["c"]["ok"])          # die neuen Geräte tauschen untereinander weiter aus
        self.assertEqual([t.notiz for t in self.db["c"].tage(JAHR)], ["von a", "von c"])
        self.alt.clear()                                                              # b bekommt das Update
        self.alle_runden()
        for n, db in self.db.items():
            with self.subTest(geraet=n):
                self.assertEqual([t.notiz for t in db.tage(JAHR)], ["von a", "von b", "von c"])
                self.assertEqual((self.antwort[n]["ok"], db.konflikte(), db.eigene_frei_tage(JAHR)), (True, {}, {date.fromisoformat(FREI)}))
        konfig.laden(self.b)
        self.spaeter()
        regel(self.b, NEU)
        self.alle_runden()
        self.assertEqual({n: self.auf(n) for n in "abc"}, dict.fromkeys("abc", NEU))

    def test_datei_wird_wieder_lesbar_sobald_der_wert_eingetragen_ist(self):
        freier_tag(self.a, FREI)
        self.assertEqual(self.format("a"), sync.FORMAT)
        eintragen(self.a, AB_WERK)
        self.assertEqual(self.format("a"), ALTES_FORMAT)
        self.alle_runden()
        self.assertEqual((self.antwort["b"]["ok"], self.auf("b")), (True, AB_WERK))

    def test_eigener_wert_des_alten_geraets_und_leeres_jahr_sind_ein_konflikt(self):
        """b trägt 25 ein, ohne den freien Tag von a zu kennen: Nach dem Update entscheidet die Person, nichts geht still verloren."""
        freier_tag(self.a, FREI)
        self.lauf("a")
        eintragen(self.b, EIGEN)
        self.alt.clear()
        self.alle_runden()
        schluessel = ("jahr", str(JAHR))
        self.assertIn(schluessel, self.b.konflikte())
        texte = {sync.inhalt_text(*schluessel, s["wert"]) for s in (self.b.saetze()[schluessel], self.b.konflikte()[schluessel])}
        self.assertEqual(texte, {"Anspruch 25 Tage, Übertrag automatisch, 0 eigene freie Tage", "Anspruch nach Regel, Übertrag automatisch, 1 eigene freie Tage"})
        self.assertEqual(self.auf("b"), EIGEN)
        sync.entscheiden(self.b, *schluessel, sync.HIER)
        self.alle_runden()
        self.assertEqual(({n: self.auf(n) for n in "abc"}, [len(db.konflikte()) for db in self.db.values()]), (dict.fromkeys("abc", EIGEN), [0, 0, 0]))

    def test_eingabe_und_neue_regel_zugleich(self):
        """a trägt 25 ein, c ändert zugleich die Regel: verschiedene Sätze, kein Konflikt, der eigene Wert gilt überall."""
        self.alt.clear()
        freier_tag(self.a, FREI)
        self.alle_runden()
        self.spaeter()
        eintragen(self.a, EIGEN)
        konfig.laden(self.db["c"])
        regel(self.db["c"], NEU)
        self.alle_runden()
        self.assertEqual({n: (self.auf(n), db.konflikte()) for n, db in self.db.items()}, dict.fromkeys("abc", (EIGEN, {})))

    def test_wieder_nach_regel_kommt_ueberall_an(self):
        self.alt.clear()
        eintragen(self.a, EIGEN)
        self.alle_runden()
        self.spaeter()
        urlaub_speichern(self.db["c"], {"jahr": JAHR, "anspruch": None})
        rueckgaengig.verwerfen(self.db["c"])
        self.alle_runden()
        self.assertEqual({n: (self.auf(n), db.konflikte()) for n, db in self.db.items()}, dict.fromkeys("abc", (AB_WERK, {})))

    def test_fremder_anspruch_wird_streng_geprueft(self):
        for wert in ("", "30", True, -1, 10 ** 9, [], {}):
            with self.subTest(anspruch=wert), self.assertRaises(ValueError):
                sync._wert_jahr(str(JAHR), {"anspruch": wert, "eigene_frei": [], "uebertrag": None})
        self.assertIsNone(sync._wert_jahr(str(JAHR), {"anspruch": None, "eigene_frei": [], "uebertrag": None})["anspruch"])


class GleicheWerteUeberall(unittest.TestCase):
    """Ein Jahr nach Regel und eines mit eingetragenem gleichem Wert zeigen auf allen Seiten und in allen Exporten dasselbe."""

    HEUTE = date(2027, 2, 10)

    def bild(self, eingetragen: bool) -> dict:
        """2026 mit freiem Tag, Elternzeit, Zusatzurlaub und 4 Urlaubstagen bei 28 Tagen Anspruch; Rückgabe: alles, was Urlaub zeigt."""
        db = standard_db(self)
        konfig.aendern({"elternzeit_kuerzen": True, "zusatzurlaub_art": "eigen", "zusatzurlaub_tage": 2}, "rueckwirkend")
        db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 3, 31), 0, "elternzeit"))
        for j, tag in ((2026, "2026-05-15"), (2027, FREI)):
            urlaub_speichern(db, {"jahr": j, "eigene_frei": [tag], **({"anspruch": NEU} if eingetragen else {})})
        for n in range(4):
            db.tag_setzen(date(2026, 6, 8) + timedelta(days=n), 0, 0, "urlaub", "")
        regel(db, NEU)
        with heute_ist(self.HEUTE):
            staende = {j: {k: v for k, v in bericht.urlaub_stand(db, j).items() if k != "anspruch_hand"} for j in (2026, 2027, 2028)}
            return {"urlaub": staende, "monat": bericht.monat(db, 2026, 6), "woche": bericht.woche(db, 2026, 24), "jahr": bericht.jahr(db, 2026)["gesamt"],
                    "zutun": zutun.eintraege(db, self.HEUTE, {}), "csv": export.tage_csv(export.alle_tage(db)),
                    "rueckblick": dokument.jahr_dokument(db, 2026, heute=self.HEUTE), "nachweis": dokument.nachweis_daten(db, 2026, 6),
                    "planung": planung.vorschau(db, "urlaub", date(2027, 6, 7), date(2027, 6, 11), self.HEUTE)}

    def test_nach_regel_wie_eingetragen(self):
        """Von Hand: 28 − 28 × 3/12 = 21, dazu 2 Zusatztage = 23; 4 genommen, 19 gehen ins Jahr 2027."""
        nach_regel, eingetragen = self.bild(False), self.bild(True)
        self.assertEqual(nach_regel, eingetragen)
        u = nach_regel["urlaub"]
        self.assertEqual((u[2026]["erholung"], u[2026]["anspruch"], u[2026]["rest"], u[2027]["uebertrag"]), (28, 23, 19, 19))

    def test_ansparen_hoechstens_die_haelfte_des_anspruchs_nach_regel(self):
        """Regel 20 Tage, nichts genommen: Nach der Frist werden 10 Tage angespart (Hälfte von 20, nicht von 30), 10 verfallen."""
        db = standard_db(self)
        konfig.aendern({"dienstverhaeltnis": "beamte_by"}, "rueckwirkend")
        db.tag_setzen(date(2026, 1, 7), 480, 0, "", "")
        freier_tag(db, "2026-05-15", jahr=2026)
        regel(db, 20)
        with heute_ist(date(2028, 1, 10)):
            u = bericht.urlaub_stand(db, 2027)
        self.assertEqual((u["uebertrag"], u["frist_angespart"], u["frist_verfallen"]), (20, 10, 10))


class DemoNachRegel(unittest.TestCase):
    """Die Demo trägt keinen eigenen Anspruch ein: Ihr Jahr folgt der Regel des Profils."""

    def test_demo(self):
        db = standard_db(self)
        konfig.aendern({"urlaub_tage": 24}, "rueckwirkend")
        demo.befuellen(db, date(2027, 6, 15), samen=1)
        self.assertIsNone(db.eigener_anspruch(2027))
        self.assertEqual(anspruch(db), 24)


class SeiteUrlaub(unittest.TestCase):
    """Seite Urlaub: Der Anspruch geht nur nach einer Eingabe mit; Knopf „Wieder nach Regel“ nur bei eigenem Wert."""

    def karte(self, **mehr) -> str:
        """HTML der erweiterten Ansicht."""
        antwort = {"GET /urlaub/2026": test_ui_abwesenheit.urlaub_antwort(erholung=30, **mehr)}
        return test_ui_abwesenheit.node("seiten/urlaub.js", "urlaubKarten()", antwort, vorher="speicher.l = () => 'erweitert';")

    def test_herkunft_und_knopf(self):
        nach_regel, eingetragen = self.karte(anspruch_hand=False, anspruch_regel=30), self.karte(anspruch_hand=True, anspruch_regel=28)
        self.assertIn("Jahresanspruch<small>nach Regel</small>", nach_regel)
        self.assertNotIn("Wieder nach Regel", nach_regel)
        self.assertIn("Jahresanspruch<small>von Hand</small>", eingetragen)
        self.assertIn("Nach Regel wären 28 Tage", eingetragen)
        self.assertIn('data-klick="anspruchNachRegel" data-arg="[2026]"', eingetragen.replace("&quot;", '"'))

    def test_nur_die_eingabe_geht_hinaus(self):
        for aufruf, erwartet in (("urlaubPut({uebertrag: 2})", {"uebertrag": 2}), ("urlaubPut({resturlaub_behalten: true})", {"resturlaub_behalten": True}),
                                 ("urlaubPut({anspruch: 30})", {"anspruch": 30}), ("anspruchNachRegel(2026)", {"anspruch": None})):
            with self.subTest(aufruf=aufruf):
                r = test_ui_abwesenheit.node("seiten/urlaub.js", f"(async () => {{ await {aufruf}; return GESENDET; }})()", {"PUT /urlaub": {"ok": True}},
                                             vorher="const zeigen = () => {}; const rueckgaengigZeigen = () => true;")
                self.assertEqual(r, [["PUT", "/urlaub", {"jahr": 2026, **erwartet}]])


if __name__ == "__main__":
    unittest.main()
