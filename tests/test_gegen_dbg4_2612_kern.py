# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche 26.12.2026, Durchgang 4 (unabhängig vom Bauteam geschrieben): Regelwechsel aus Sicht einer lesenden Anfrage,
zurückgenommene Änderungen mit späteren Versionen, kaputte Regeln; Umstellung alter Datenbanken mit Ende der App nach jeder einzelnen Anweisung;
gleichzeitige Anfragen; Stempeluhr mit Beginn in der Zukunft. Erwartungen von Hand gerechnet, nur Wegwerf-Datenbanken."""
import base64
import contextlib
import functools
import http.client
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from daten import konfig, stempel
from daten.db import Db
from kern import regeln, woche, zutun
from tests import test_gegen_dbg_2512_kern as g1  # als Modul: sonst liefen seine Testklassen hier doppelt
from tests.test_daten_kern import ALT_SCHEMA
from tests.test_gegen_resturlaub import heute_ist
from tests.vorlage import server_starten, standard_db

TAG = g1.TAG                                              # Di 02.03.2027 ohne Feiertag
SCHALTTAG = date(2028, 2, 29)                             # Dienstag
WARTEN_S = 60


# ---- Regeln

class _Beobachtet(konfig._Stand):
    """Regelstand, der nach jeder einzelnen Zuweisung nachsieht, was eine Anfrage genau dann läse. Der Wechsel mit einem dict.update löst nichts
    aus; der Test wird rot, sobald wieder einzeln zugewiesen wird."""
    nachsehen = None

    def __setattr__(self, name, wert):
        """Weist zu und sieht danach nach."""
        super().__setattr__(name, wert)
        if _Beobachtet.nachsehen:
            _Beobachtet.nachsehen()


class RegelwechselVonAussen(unittest.TestCase):
    """GET-Anfragen lesen ohne Schloss: Zu jedem Zeitpunkt eines Wechsels gelten überall die alten oder überall die neuen Regeln."""

    def setUp(self):
        """80 % (ab Werk), ein Tag schon gemerkt, ein anderer noch nie gelesen."""
        self.db = standard_db(self)
        konfig.fuer(TAG)
        self.gesehen = set()
        konfig._PROZESS.__class__ = _Beobachtet
        self.addCleanup(setattr, konfig._PROZESS, "__class__", konfig._Stand)
        self.addCleanup(setattr, _Beobachtet, "nachsehen", None)

    def lesen(self) -> None:
        """Merkt die HO-Grenze aus Liste der Versionen, heutigen Werten und Tagesregeln, wie eine Antwort sie nebeneinander zeigt."""
        ueber = konfig.uebersicht()
        self.gesehen.add((ueber["versionen"][-1]["werte"]["ho_grenze"], ueber["werte"]["ho_grenze"], konfig.fuer(TAG)["ho_grenze"]))

    def test_nie_gemischt(self):
        _Beobachtet.nachsehen = self.lesen
        konfig.aendern_und_speichern(self.db, lambda: konfig.aendern({"ho_grenze": 60}, "rueckwirkend"))
        _Beobachtet.nachsehen = None
        self.lesen()
        self.assertLessEqual(self.gesehen, {(80, 80, 80), (60, 60, 60)})
        self.assertIn((60, 60, 60), self.gesehen)

    def test_kein_gemerkter_wert_ueberlebt_den_wechsel(self):
        """Ein Leser zwischen einzelnen Zuweisungen (_Beobachtet) darf keinen alten Tageswert im neuen Zwischenspeicher hinterlassen."""
        _Beobachtet.nachsehen = self.lesen
        konfig.aendern_und_speichern(self.db, lambda: konfig.aendern({"ho_grenze": 60}, "rueckwirkend"))
        _Beobachtet.nachsehen = None
        self.assertEqual([konfig.fuer(d)["ho_grenze"] for d in (TAG, SCHALTTAG, date.today())], [60, 60, 60])


class ZurueckgenommenMitSpaeterenVersionen(unittest.TestCase):
    """Ändern und zurücknehmen lässt Text und Sync-Satz so, wie sie waren, auch neben einer späteren Version und Werten einer neueren Fassung."""

    SPAETER = "2029-01-01"

    def setUp(self):
        """35 Std. ab 2029, dazu ein Feld, das diese Fassung nicht kennt."""
        self.db = standard_db(self)
        konfig.aendern({"wochenstunden": 35.0}, "ab_datum", self.SPAETER)
        konfig.speichern(self.db)
        d = json.loads(self.db.meta_lesen("konfig"))
        for v in d["versionen"]:
            v["werte"]["feld_von_morgen"] = 7
        self.db.meta_setzen("konfig", json.dumps(d, ensure_ascii=False))
        konfig.laden(self.db)
        self.text = self.db.meta_lesen("konfig")

    def aendern(self, werte: dict, modus: str, ab=None) -> None:
        """Wie PUT /api/konfig."""
        konfig.aendern_und_speichern(self.db, lambda: konfig.aendern(werte, modus, ab))

    def test_zurueckgenommen(self):
        """Am Schalttag und an Silvester, „ab heute“ und „ab diesem Datum und folgende“."""
        for heute, modus, ab in ((SCHALTTAG, "ab_heute", None), (date(2028, 12, 31), "ab_heute", None), (SCHALTTAG, "ab_datum_folgend", "2028-07-01")):
            with self.subTest(heute=heute, modus=modus), heute_ist(heute):
                konfig.laden(self.db)
                self.aendern({"ho_grenze": 60}, modus, ab)
                self.assertEqual(konfig.fuer(ab or heute)["ho_grenze"], 60)
                self.aendern({"ho_grenze": 80}, modus, ab)
                self.assertEqual(json.loads(self.db.meta_lesen("konfig")), json.loads(self.text))
                self.assertEqual(konfig.fuer(self.SPAETER)["wochenstunden"], 35.0)

    def test_neustart_rechnet_wie_vorher(self):
        """Nach der Änderung zeigt der Speicher dasselbe wie ein Neustart."""
        with heute_ist(SCHALTTAG):
            self.aendern({"ho_grenze": 60}, "ab_heute")
            vorher = json.dumps([konfig.VERSIONEN, konfig.UNBEKANNT, konfig.CFG], sort_keys=True)
            konfig.laden(self.db)
            self.assertEqual(json.dumps([konfig.VERSIONEN, konfig.UNBEKANNT, konfig.CFG], sort_keys=True), vorher)


class KaputteRegeln(unittest.TestCase):
    """Unlesbare Regeln: Es gelten die eingebauten statt der vorherigen, und das Laden überschreibt den gespeicherten Text nicht."""

    def test_eingebaute_regeln(self):
        db = standard_db(self)
        for text in ("{", "null", "5", "[]", '{"versionen": null}', '{"versionen": []}', '{"versionen": [5]}', '{"versionen": [{"ab": "2027-02-29", "werte": {}}]}',
                     '{"versionen": [{"ab": "2027-01-01", "werte": null}]}', '{"versionen": [{"ab": "2027-01-01"}]}'):
            with self.subTest(text=text):
                konfig.aendern({"wochenstunden": 35.0}, "rueckwirkend")
                db.meta_setzen("konfig", text)
                konfig.laden(db)
                self.assertEqual((konfig.fuer(TAG), konfig.CFG, konfig.UNBEKANNT.get(konfig.BEGINN, {})), (konfig.STANDARD, konfig.STANDARD, {}))
                self.assertEqual(db.meta_lesen("konfig"), text)


# ---- Alte Datenbanken

ERSTE_FASSUNG = """
CREATE TABLE tag (datum TEXT PRIMARY KEY, ho INTEGER NOT NULL DEFAULT 0, dst INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '',
                  notiz TEXT NOT NULL DEFAULT '');
CREATE TABLE jahr (jahr INTEGER PRIMARY KEY, anspruch REAL NOT NULL, eigene_frei TEXT NOT NULL DEFAULT '[]');
CREATE TABLE abschnitt (id INTEGER PRIMARY KEY AUTOINCREMENT, von TEXT NOT NULL, bis TEXT NOT NULL, wochenstunden REAL NOT NULL, art TEXT NOT NULL,
                        arbeitstage TEXT NOT NULL);
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""                                                       # nur die Grundspalten aus db_schema.SCHEMA, ohne alles aus NEUE_SPALTEN
ANWEISUNGEN_MIN = 20                                      # so viele Anweisungen hat jede Umstellung mindestens (sonst greift der Abbruch nicht)
STUFEN = {"Grundspalten": ERSTE_FASSUNG, "vor Phase 2": ALT_SCHEMA}
TEILZEIT_TAG = date(2024, 2, 29)                          # Donnerstag, Schalttag im Teilzeit-Abschnitt mit 20 Std. an 5 Tagen: Soll 4:00
FREIER_TAG = date(2024, 12, 30)                           # Montag, eigener freier Tag


class Beendet(BaseException):
    """Die App endet. Kein Exception, damit kein except der App ihn abfängt."""


class _Verbindung(sqlite3.Connection):
    """Verbindung, die nach einer gezählten Anweisung endet; ein Skript läuft Anweisung für Anweisung wie bei SQLite."""
    uebrig = None

    def execute(self, sql, *werte):
        """Führt aus und endet danach, wenn die Zahl erreicht ist (die App rollt eine offene Transaktion zurück, wie SQLite nach dem Ende)."""
        r = super().execute(sql, *werte)
        if _Verbindung.uebrig is not None:
            _Verbindung.uebrig -= 1
            if _Verbindung.uebrig <= 0:
                raise Beendet
        return r

    def executescript(self, skript):
        """Das Skript als einzelne Anweisungen."""
        for teil in skript.split(";"):
            if teil.strip():
                self.execute(teil)


@contextlib.contextmanager
def ende_nach(anweisungen: int):
    """Die App endet nach so vielen Anweisungen an die Datenbank."""
    _Verbindung.uebrig = anweisungen
    try:
        with mock.patch.object(sqlite3, "connect", functools.partial(sqlite3.connect, factory=_Verbindung)):
            yield
    finally:
        _Verbindung.uebrig = None


class AlteDatenbank(unittest.TestCase):
    """Umstellung jeder Stufe: danach Rechnen, Synchronisieren und Sicherung; Ende der App nach jeder einzelnen Anweisung."""

    def setUp(self):
        """Wegwerf-Ordner und eingebaute Regeln."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ordner = t.name

    def alt(self, name: str, schema: str) -> str:
        """Legt eine alte Datenbank an: Teilzeittag 5:00, Tag mit Zeilenumbruch in der Anmerkung, freier Tag als Text. Gibt den Pfad zurück."""
        pfad = os.path.join(self.ordner, name, "zeiterfassung.db")
        os.makedirs(os.path.dirname(pfad))
        with contextlib.closing(sqlite3.connect(pfad)) as c, c:
            c.executescript(schema)
            c.executemany("INSERT INTO tag (datum, ho, dst, art, notiz) VALUES (?,?,?,?,?)",
                          [(TEILZEIT_TAG.isoformat(), 180, 120, "", "alt"), ("2025-01-02", 0, 480, "", "erste\nzweite"), ("2024-12-31", 0, 0, "urlaub", "")])
            c.execute("INSERT INTO jahr (jahr, anspruch, eigene_frei) VALUES (2024, 30, ?)", (json.dumps([FREIER_TAG.isoformat()]),))
            c.execute("INSERT INTO abschnitt (von, bis, wochenstunden, art, arbeitstage) VALUES ('2024-01-01', '2024-06-30', 20, 'teilzeit', 'Mo,Di,Mi,Do,Fr')")
        return pfad

    @staticmethod
    def inhalt(db: Db) -> list:
        """Alles, was die Seiten und das Synchronisieren aus der Datenbank lesen (ohne Zeiten des Protokolls)."""
        return [[vars(t) if hasattr(t, "__dict__") else t for t in db.tage_alle()], db.abschnitte(), db.eigene_feiertage(2024), db.jahr_einstellung(2024),
                {k: s["wert"] for k, s in db.saetze().items()}]

    def test_rechnen_nach_der_umstellung(self):
        """29.02.2024: 5:00 gearbeitet bei 4:00 Soll = +60 Minuten; der eigene freie Tag hat kein Soll."""
        for stufe, schema in STUFEN.items():
            with self.subTest(stufe=stufe):
                db = Db(self.alt(stufe, schema))
                t = g1.tag_am(db, TEILZEIT_TAG)
                self.assertEqual((t.ho, t.dst, t.kommen, t.gehen, t.pause, t.befreit), (180, 120, -1, -1, 0, 0))
                self.assertEqual(woche.saldo_tag(TEILZEIT_TAG, t, db.eigene_frei_tage(2024), db.abschnitte()), 60)
                self.assertFalse(regeln.ist_soll_tag(FREIER_TAG, db.eigene_frei_tage(2024), db.abschnitte()))
                self.assertEqual(stempel.eintraege(db, t), [])
                self.assertNotIn("\n", g1.tag_am(db, date(2025, 1, 2)).notiz)

    def test_ende_nach_jeder_anweisung(self):
        """Der nächste Start vollendet die Umstellung zum selben Stand, und eine Kopie mit dem Stand davor liegt im Ordner „sicherung“."""
        for stufe, schema in STUFEN.items():
            ziel = self.inhalt(Db(self.alt(f"{stufe}-ganz", schema)))
            for nummer in range(1, 1000):
                pfad, beendet = self.alt(f"{stufe}-{nummer}", schema), False
                with ende_nach(nummer):
                    try:
                        Db(pfad)
                    except Beendet:
                        beendet = True
                with self.subTest(stufe=stufe, anweisung=nummer):
                    self.assertEqual(self.inhalt(Db(pfad)), ziel)
                    self.davor_gesichert(pfad)
                if not beendet:
                    break
            self.assertFalse(beendet, "Die Umstellung endet nicht")
            self.assertGreater(nummer, ANWEISUNGEN_MIN, "Es wurde kaum etwas unterbrochen")

    def davor_gesichert(self, pfad: str) -> None:
        """Mindestens eine Kopie „vor-umstellung-…“ trägt noch die ursprüngliche Anmerkung."""
        ordner = os.path.join(os.path.dirname(pfad), "sicherung")
        notizen = []
        for f in os.listdir(ordner):
            with contextlib.closing(sqlite3.connect(os.path.join(ordner, f))) as c:
                notizen += [r[0] for r in c.execute("SELECT notiz FROM tag WHERE datum='2025-01-02'")]
        self.assertIn("erste\nzweite", notizen)

    def test_sicherung_und_wiederherstellen(self):
        """Eine umgestellte und eine nie umgestellte alte Datei lassen sich einspielen, mit demselben Ergebnis; die Quelle bleibt unverändert."""
        for stufe, schema in STUFEN.items():
            with self.subTest(stufe=stufe):
                roh = self.alt(f"{stufe}-roh", schema)
                with open(roh, "rb") as f:
                    vorher = f.read()
                neu = Db(self.alt(f"{stufe}-neu", schema))
                kopie = os.path.join(self.ordner, f"{stufe}.db")
                with open(kopie, "wb") as f:
                    f.write(neu.sicherung_bytes())
                staende = []
                for quelle in (roh, kopie):
                    db = standard_db(self)
                    db.wiederherstellen(quelle, os.path.join(self.ordner, "davor"), neuester_stand=True)
                    staende.append(self.inhalt(db)[:4])
                self.assertEqual(staende[0], staende[1])
                self.assertEqual(staende[0], self.inhalt(neu)[:4])
                with open(roh, "rb") as f:
                    self.assertEqual(f.read(), vorher)


class AlteDatenbankSync(g1.Geraete):
    """Zwei Geräte stellen dieselbe alte Datenbank um und synchronisieren danach."""

    def test_kein_konflikt(self):
        """Auch die bereinigte Anmerkung und der freie Tag sind auf beiden gleich; eine spätere Änderung kommt an."""
        for stufe, schema in STUFEN.items():
            with self.subTest(stufe=stufe):
                for n in "ab":
                    pfad = self.db[n].pfad
                    os.remove(pfad)
                    with contextlib.closing(sqlite3.connect(pfad)) as c, c:
                        c.executescript(schema)
                        c.execute("INSERT INTO tag (datum, ho, dst, art, notiz) VALUES ('2024-02-29', 180, 120, '', 'erste\nzweite')")
                        c.execute("INSERT INTO jahr (jahr, anspruch, eigene_frei) VALUES (2024, 30, '[\"2024-12-30\"]')")
                    self.db[n] = Db(pfad, self.db[n].geraet)
                    self.db[n].uhr = lambda n=n: self.jetzt[n].astimezone(g1.timezone.utc)
                self.alle_runden()
                self.assertEqual([len(db.konflikte()) for db in self.db.values()], [0, 0])
                self.spaeter()
                g1.speichern(self.db["a"], TAG, g1.ZWEI_BLOECKE)
                self.alle_runden()
                self.assertEqual(g1.eintraege_am(self.db["b"], TAG), g1.ZWEI_EINTRAEGE)
                self.assertEqual([len(db.konflikte()) for db in self.db.values()], [0, 0])


# ---- Gleichzeitige Anfragen

class Gleichzeitig(unittest.TestCase):
    """Mehrere Fenster und Geräte sprechen denselben Dienst zur selben Zeit an."""

    GERN = date.today() - timedelta(days=400)              # vergangener Tag, den die laufende Uhr nie berührt

    def setUp(self):
        """Dienst mit leerer Datenbank."""
        konfig.zuruecksetzen()
        server_starten(self)
        self.addCleanup(konfig.zuruecksetzen)

    def senden(self, methode: str, weg: str, koerper=None, **koepfe) -> tuple:
        """Eine Anfrage mit JSON-Kopf. Rückgabe: (Status, Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=WARTEN_S)
        try:
            c.request(methode, weg, json.dumps(koerper) if koerper is not None else None, {"Content-Type": "application/json", **koepfe})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def zugleich(self, *anfragen) -> list:
        """Schickt alle Anfragen im selben Augenblick; Rückgabe: Status je Anfrage in ihrer Reihenfolge."""
        start, status = threading.Barrier(len(anfragen)), [None] * len(anfragen)

        def einer(i, anfrage):
            """Wartet auf alle und sendet."""
            start.wait(WARTEN_S)
            status[i] = self.senden(*anfrage)[0]
        faeden = [threading.Thread(target=einer, args=x) for x in enumerate(anfragen)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join(WARTEN_S)
        return status

    def tag(self, bloecke) -> tuple:
        """PUT /api/tag für GERN."""
        return "PUT", "/api/tag", {"datum": self.GERN.isoformat(), "art": "", "eintraege": bloecke}

    def test_kommen_doppelt(self):
        """Nur ein Kommen gilt, die anderen bekommen 400; das eine Gehen danach ebenso."""
        orte = ["ho", "dst"] * 4
        status = self.zugleich(*[("POST", "/api/stempel", {"aktion": "start", "art": ort}) for ort in orte])
        self.assertEqual(sorted(status), [200] + [400] * 7)
        self.assertEqual(self.db.stempel_lesen()["art"], orte[status.index(200)])
        status = self.zugleich(*[("POST", "/api/stempel", {"aktion": "verwerfen"})] * 2, *[("GET", "/api/stempel")] * 4)
        self.assertEqual(status, [200] * 6)
        self.assertIsNone(self.db.stempel_lesen())

    def test_derselbe_tag_aus_zwei_fenstern(self):
        """Es gilt ein Fenster ganz: Stunden und Einträge gehören zusammen, Lesen daneben scheitert nie."""
        jahr, kw, _ = self.GERN.isocalendar()
        status = self.zugleich(*[self.tag(g1.ZWEI_BLOECKE), self.tag(g1.ANDERE_BLOECKE), ("GET", f"/api/woche/{jahr}/{kw}")] * 5)
        self.assertEqual(status, [200] * 15)
        t = g1.tag_am(self.db, self.GERN)
        self.assertIn((t.ho, t.dst, g1.eintraege_am(self.db, self.GERN)), ((120, 60, g1.ZWEI_EINTRAEGE), (90, 180, g1.ANDERE_EINTRAEGE)))

    def test_import_neben_stempeln(self):
        """Weder das Kommen noch ein Tag des Imports geht verloren."""
        tage = [{"datum": (self.GERN + timedelta(days=n)).isoformat(), "ho": "1:00"} for n in range(60)]
        status = self.zugleich(("POST", "/api/tage", {"tage": tage[:30]}), ("POST", "/api/stempel", {"aktion": "start", "art": "ho"}),
                               ("POST", "/api/tage", {"tage": tage[30:]}), self.tag(g1.ZWEI_BLOECKE))
        self.assertEqual(status, [200] * 4)
        self.assertEqual(len(self.db.tage_alle()), 60)
        self.assertIsNotNone(self.db.stempel_lesen())

    def test_nachtsicherung_neben_schreiben(self):
        """Jede Kopie ist heil, und Stunden und Einträge des Tages passen darin zusammen."""
        g1.speichern(self.db, self.GERN, g1.ZWEI_BLOECKE)
        fertig, status = threading.Event(), []

        def schreiben():
            """Speichert abwechselnd zwei Fassungen des Tages."""
            while not fertig.is_set():
                status.extend(self.senden(*self.tag(b))[0] for b in (g1.ANDERE_BLOECKE, g1.ZWEI_BLOECKE))
        faden = threading.Thread(target=schreiben)
        faden.start()
        try:
            with tempfile.TemporaryDirectory() as ordner:
                for _ in range(10):
                    with contextlib.closing(sqlite3.connect(self.db.sicherung(ordner))) as c:
                        self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                        ho, dst = c.execute("SELECT ho, dst FROM tag").fetchone()
                        liste = json.loads(c.execute("SELECT v FROM meta WHERE k=?", (stempel.EINTRAEGE_META.format(self.GERN.isoformat()),)).fetchone()[0])
                        self.assertEqual([sum(e[4] for e in liste if e[0] == ort) for ort in ("ho", "dst")], [ho, dst])
        finally:
            fertig.set()
            faden.join(WARTEN_S)
        self.assertEqual(set(status), {200})

    def test_wiederherstellen_neben_regeln(self):
        """Danach rechnet der Dienst mit genau den Regeln, die in der Datenbank stehen, auch wenn beides zugleich kam."""
        daten = base64.b64encode(self.db.sicherung_bytes()).decode()
        zurueck = ("POST", "/api/sicherung/wiederherstellen", {"bestaetigt": True, "daten": daten})
        for grenze in (60, 50, 40):
            status = self.zugleich(zurueck, ("PUT", "/api/konfig", {"werte": {"ho_grenze": grenze}, "modus": "rueckwirkend"}), ("GET", "/api/konfig"))
            with self.subTest(grenze=grenze):
                self.assertEqual(status, [200] * 3)
                im_speicher = json.dumps([konfig.VERSIONEN, konfig.CFG], sort_keys=True)
                self.assertIn(konfig.CFG["ho_grenze"], (80, grenze))
                konfig.laden(self.db)
                self.assertEqual(json.dumps([konfig.VERSIONEN, konfig.CFG], sort_keys=True), im_speicher)

    def test_kopf_herkunft_und_kein_echo(self):
        """Kommen und Speichern nur mit JSON-Kopf und von der eigenen Seite; Fehler nennen die Eingabe nicht."""
        kommen = ("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        for koepfe in ({"Content-Type": "text/plain"}, {"Origin": "https://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            for anfrage in (kommen, self.tag(g1.ZWEI_BLOECKE)):
                with self.subTest(koepfe=koepfe, weg=anfrage[1]):
                    self.assertIn(self.senden(*anfrage, **koepfe)[0], (400, 403, 415))
        for weg, koerper in (("/api/stempel", {"aktion": "<b>echo</b>"}), ("/api/stempel", {"aktion": "start", "art": "echo"}),
                             ("/api/stempel", {"aktion": "start", "beginn": "echo"}), ("/api/tage", {"tage": "echo"}), ("/api/tage", {"tage": [{"datum": "echo"}]})):
            with self.subTest(koerper=koerper):
                status, text = self.senden("POST", weg, koerper)
                self.assertEqual(status, 400)
                self.assertNotIn("echo", text)
        self.assertIsNone(self.db.stempel_lesen())
        self.assertEqual(self.db.tage_alle(), [])

    def test_uhr_von_morgen(self):
        """Uhr eines Geräts mit falschem Datum: Alle Seiten antworten, Gehen bucht nicht, Verwerfen hält sie an."""
        self.db.stempel_setzen("ho", datetime.combine(date.today() + timedelta(days=1), datetime.min.time()).replace(hour=8))
        jahr, kw, _ = date.today().isocalendar()
        for weg in ("/api/stempel", "/api/zutun", "/api/gleitzeit", f"/api/woche/{jahr}/{kw}"):
            with self.subTest(weg=weg):
                self.assertEqual(self.senden("GET", weg)[0], 200)
        self.assertEqual(json.loads(self.senden("GET", "/api/stempel")[1])["sekunden"], 0)
        for ende in ("", "08:30", "23:59", "00:00"):
            with self.subTest(ende=ende):
                self.assertEqual(self.senden("POST", "/api/stempel", {"aktion": "stop", "ende": ende})[0], 400)
        self.assertEqual(self.db.tage_alle(), [])
        self.assertEqual(self.senden("POST", "/api/stempel", {"aktion": "verwerfen"})[0], 200)
        self.assertIsNone(self.db.stempel_lesen())


# ---- Uhr mit Beginn in der Zukunft

class UhrInDerZukunft(unittest.TestCase):
    """Die Gerätezeit wurde zurückgestellt, oder die Uhr kommt von einem Gerät, dessen Zeit vorgeht. Es ist 10:00."""

    JETZT = datetime(2027, 3, 2, 10, 0)

    def setUp(self):
        """Leere Datenbank mit den eingebauten Regeln."""
        self.db = standard_db(self)

    def lage(self, beginn: datetime, jetzt: datetime = JETZT) -> dict:
        """Setzt die Uhr auf beginn und liefert den Live-Stand um jetzt."""
        self.db.stempel_setzen("ho", beginn)
        return stempel.status(self.db, jetzt)

    def test_live_zaehlt_nichts(self):
        """Weder Sekunden noch Tageszeit zählen, solange der Beginn nicht erreicht ist; auch über Silvester und in den Schalttag."""
        for beginn, jetzt in ((datetime(2027, 3, 2, 14, 0), self.JETZT), (datetime(2027, 3, 3, 8, 0), self.JETZT),
                              (datetime(2028, 1, 1, 8, 0), datetime(2027, 12, 31, 23, 59)), (datetime(2028, 2, 29, 8, 0), datetime(2028, 2, 28, 12, 0))):
            with self.subTest(beginn=beginn):
                s = self.lage(beginn, jetzt)
                self.assertEqual((s["laeuft"], s["sekunden"]), (True, 0))
                self.assertIn(stempel.gehen_jetzt(self.db, jetzt, jetzt.date()), (None, (0, 0)))
                self.assertEqual(stempel.tagesziel(self.db, jetzt, jetzt.date())[1], 0)
                self.assertNotIn("stempel-offen", [e["id"] for e in zutun.eintraege(self.db, jetzt, {})])

    def test_gehen_bucht_keine_kuenftige_zeit(self):
        """Ohne und mit Uhrzeit, auch mit genauen Minuten; die Uhr bleibt stehen, bis die Person sie korrigiert."""
        for beginn in (datetime(2027, 3, 2, 14, 0), datetime(2027, 3, 3, 8, 0)):
            for ende, ende_min in (("", None), ("14:30", None), ("14:30", 30), ("08:30", 30), ("23:59", None)):
                with self.subTest(beginn=beginn, ende=ende, ende_min=ende_min):
                    self.lage(beginn)
                    with self.assertRaises(stempel.StempelFehler):
                        stempel.stop(self.db, self.JETZT, ende, ende_min=ende_min)
                    self.assertEqual((self.db.tage_alle(), self.db.stempel_lesen()["start"]), ([], beginn))

    def test_beginn_korrigieren_und_gehen(self):
        """14:00 steht falsch, es war 09:00: Nach der Korrektur bucht Gehen um 10:00 eine Stunde."""
        self.lage(datetime(2027, 3, 2, 14, 0))
        stempel.beginn_korrigieren(self.db, self.JETZT, "09:00")
        self.assertEqual(stempel.stop(self.db, self.JETZT)["gebucht_min"], 60)

    def test_gebuchter_vormittag_bleibt_aenderbar(self):
        """Die Uhr ab 14:00 schneidet den Eintrag 08:00–09:30 nicht: Speichern gelingt, Zu tun meldet nichts."""
        self.lage(datetime(2027, 3, 2, 14, 0))
        self.assertIsNone(stempel.neben_der_uhr(self.db, TAG, [(480, 570)], self.JETZT))
        self.db.tag_setzen(TAG, 90, 0, "", "", kommen=480, gehen=570)
        self.assertEqual(stempel.tage_an_der_uhr(self.db, self.JETZT), [])


if __name__ == "__main__":
    unittest.main()
