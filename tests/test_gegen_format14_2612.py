# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Sync-Format 14, 26.12.2026 (unabhängig vom Bauteam geschrieben, nur gegen das Verhalten): Der Urlaubsanspruch eines Jahres folgt
der Regel „Urlaubstage pro Jahr“, bis ihn die Person einträgt; Umstellung alter Datenbanken mit Prozess-Ende an jeder Stelle, „Wieder nach Regel“,
Sicherungen, Geräte mit gemischten Fassungen, Konflikte, Fristen und Kürzungen, Route und Seite Urlaub. Ergänzt test_gegen_dbg8_2612_reste.
Erwartungen von Hand gerechnet, nur Wegwerf-Datenbanken.

Angenommene Schnittstelle: PUT /api/urlaub mit „anspruch“: null heißt „wieder nach Regel“ (wie „uebertrag“: null = automatisch)."""
import contextlib
import glob
import hashlib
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
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
import test_ui_abwesenheit  # noqa: E402
from daten import demo, konfig, sync  # noqa: E402
from daten.db import Db, wiederherstell_probe  # noqa: E402
from kern import bericht, eintraege_pruefen, zutun  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from routen.routen_urlaub import urlaub_speichern  # noqa: E402
from tests import test_gegen_dbg_2512_kern as g1  # noqa: E402  (als Modul: sonst liefen seine Testklassen hier doppelt)
from tests.test_gegen_resturlaub import heute_ist  # noqa: E402
from tests.vorlage import frisch, server_starten, standard_db  # noqa: E402

JAHR, SCHALTJAHR = 2027, 2028
FREI, SCHALTTAG = "2027-05-07", "2028-02-29"              # Freitag nach Himmelfahrt und der Schalttag, beide Arbeitstage
AB_WERK, NEU, EIGEN = 30, 28, 25                          # Regel ab Werk, geänderte Regel, von der Person eingetragener Anspruch
ALTES_FORMAT = 13                                         # letztes Sync-Format, das keinen leeren Anspruch kennt
ALTE_TABELLE = "CREATE TABLE jahr (jahr INTEGER PRIMARY KEY, anspruch REAL NOT NULL, eigene_frei TEXT NOT NULL DEFAULT '[]')"
ALTE_JAHRE = {2026: (AB_WERK, 4.0), JAHR: (EIGEN, None), SCHALTJAHR: (0.0, 2.5)}   # Jahr: (Anspruch, Übertrag); 30 gleicht der Regel, 0 ist nicht leer
KNOPF = "Wieder nach Regel"


def regel(db, tage: float, modus: str = "rueckwirkend", ab: str = None, **werte) -> None:
    """Ändert und speichert die Regel „Urlaubstage pro Jahr“ (und werte) wie die Einstellungen."""
    konfig.aendern_und_speichern(db, lambda: konfig.aendern({"urlaub_tage": tage, **werte}, modus, ab))


def anspruch(db, jahr: int = JAHR) -> float:
    """Der geltende Erholungsurlaub des Jahres, wie ihn die Seite Urlaub zeigt (ungekürzt)."""
    return bericht.urlaub_stand(db, jahr)["erholung"]


def freier_tag(db, *tage: str, jahr: int = JAHR) -> None:
    """Speichert die Liste der eigenen freien Tage, ohne einen Anspruch einzutragen."""
    urlaub_speichern(db, {"jahr": jahr, "eigene_frei": list(tage)})


def eintragen(db, wert, jahr: int = JAHR) -> None:
    """Die Person trägt den Anspruch des Jahres ein; None = wieder nach Regel."""
    urlaub_speichern(db, {"jahr": jahr, "anspruch": wert})


def urlaub_nehmen(db, erster: date, tage: int) -> None:
    """Trägt ab erster an tage aufeinanderfolgenden Tagen Erholungsurlaub ein (der Aufrufer wählt Werktage ohne Feiertag)."""
    for t in range(tage):
        db.tag_setzen(erster + timedelta(days=t), 0, 0, "urlaub", "")


def folgt(test, db, jahr: int) -> None:
    """Das Jahr folgt der Regel: Zwei verschiedene Regeln ergeben zwei verschiedene Ansprüche."""
    for tage in (NEU, AB_WERK):
        regel(db, tage)
        test.assertEqual(anspruch(db, jahr), tage)


# ---- Alte Datenbanken

def in_alte_form(pfad: str) -> None:
    """Baut die Tabelle jahr so um, wie sie bis Format 13 angelegt wurde (Anspruch Pflicht, Übertrag nachträglich angefügt)."""
    with contextlib.closing(sqlite3.connect(pfad)) as c:
        zeilen = c.execute("SELECT jahr, anspruch, eigene_frei, uebertrag FROM jahr").fetchall()
        c.executescript(f"DROP TABLE jahr; {ALTE_TABELLE}; ALTER TABLE jahr ADD COLUMN uebertrag REAL;")
        c.executemany("INSERT INTO jahr VALUES (?,?,?,?)", zeilen)
        c.commit()


def zeilen_roh(pfad: str) -> dict:
    """Die Tabelle jahr ohne die App gelesen: {Jahr: (Anspruch, Übertrag)}."""
    with contextlib.closing(sqlite3.connect(pfad)) as c:
        return {j: (a, u) for j, a, u in c.execute("SELECT jahr, anspruch, uebertrag FROM jahr")}


def aufbau(pfad: str) -> tuple:
    """(Tabellennamen, Ergebnis von integrity_check) der Datei."""
    with contextlib.closing(sqlite3.connect(pfad)) as c:
        return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}, c.execute("PRAGMA integrity_check").fetchone()[0]


@contextlib.contextmanager
def abbild_vor_jedem_befehl(pfad: str, ordner: str):
    """Kopiert Datenbank samt Journal vor jedem SQL-Befehl auf dieser Datei nach ordner (gleiche Stände nur einmal). Jede Kopie ist genau das, was
    nach einem Prozess-Ende an dieser Stelle auf der Platte läge. Ergibt die Liste der Kopien."""
    kopien, gesehen, echt = [], set(), sqlite3.connect

    def abbilden(_befehl) -> None:
        """Eine Kopie des jetzigen Stands."""
        teile = {}
        for endung in ("", "-journal", "-wal"):
            with contextlib.suppress(FileNotFoundError), open(pfad + endung, "rb") as f:
                teile[endung] = f.read()
        kennung = hashlib.sha256(repr(sorted(teile.items())).encode()).digest()
        if kennung in gesehen:
            return
        gesehen.add(kennung)
        ziel = os.path.join(ordner, f"{len(kopien):03}", "zeiterfassung.db")
        os.makedirs(os.path.dirname(ziel))
        for endung, inhalt in teile.items():
            with open(ziel + endung, "wb") as f:
                f.write(inhalt)
        kopien.append(ziel)

    def verbinden(datei, *a, **k):
        """Wie sqlite3.connect, meldet jeden Befehl auf pfad an abbilden."""
        con = echt(datei, *a, **k)
        if os.path.abspath(str(datei)) == os.path.abspath(pfad):
            con.set_trace_callback(abbilden)
        return con

    with mock.patch.object(sqlite3, "connect", verbinden):
        yield kopien
    abbilden("Ende")


class MitOrdner(unittest.TestCase):
    """Grundlage: Regeln ab Werk und ein Wegwerf-Ordner."""

    def setUp(self):
        """Leere Datenbank self.db, Ordner self.ordner."""
        self.db = standard_db(self)
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)

    def alte_datenbank(self, name: str = "alt", mit_tag: bool = True) -> str:
        """Datenbank einer Fassung mit Format 13: ALTE_JAHRE, je ein freier Tag 2027 und am Schalttag, auf Wunsch ein Urlaubstag. Rückgabe: Pfad."""
        pfad = os.path.join(self.ordner, name, "zeiterfassung.db")
        db = frisch(pfad, "00000000000000a1")
        for jahr, (wert, uebertrag) in ALTE_JAHRE.items():
            frei = {JAHR: [FREI], SCHALTJAHR: [SCHALTTAG]}.get(jahr, [])
            urlaub_speichern(db, {"jahr": jahr, "anspruch": wert, "eigene_frei": [{"datum": d, "name": "Brücke"} for d in frei], "uebertrag": uebertrag})
        if mit_tag:
            urlaub_nehmen(db, date(2027, 6, 7), 1)
        in_alte_form(pfad)
        return pfad

    def sicherung(self, db, name: str = "sicherung.db") -> str:
        """Legt eine Sicherung von db als Datei ab."""
        pfad = os.path.join(self.ordner, name)
        with open(pfad, "wb") as f:
            f.write(db.sicherung_bytes())
        return pfad


class Umstellung(MitOrdner):
    """Alte Datenbanken: Sicherung davor, Werte unverändert, wiederholbar, abbruchsicher."""

    def kopien_davor(self, pfad: str) -> list:
        """Die Sicherungen, die die Umstellung neben pfad angelegt hat."""
        return glob.glob(os.path.join(os.path.dirname(pfad), "sicherung", "vor-umstellung-*.db"))

    def heil(self, pfad: str) -> None:
        """Nach dem Start mit pfad: alte Werte fest, neue Jahre nach Regel, keine Reste der Umstellung."""
        konfig.zuruecksetzen()
        db = Db(pfad, "00000000000000a1")
        freier_tag(db, "2029-05-11", jahr=2029)
        folgt(self, db, 2029)
        regel(db, NEU)
        self.assertEqual({j: (anspruch(db, j), db.jahr_einstellung(j)["uebertrag"]) for j in ALTE_JAHRE}, ALTE_JAHRE)
        self.assertEqual(db.eigene_feiertage(SCHALTJAHR), [{"datum": date(2028, 2, 29), "name": "Brücke"}])
        self.assertEqual(aufbau(pfad), (aufbau(self.db.pfad)[0], "ok"))

    def test_werte_bleiben_und_neue_jahre_folgen(self):
        self.heil(self.alte_datenbank())

    def test_sicherung_davor_genau_einmal(self):
        for mit_tag in (True, False):                        # auch ohne Tage: Jahre und freie Tage sind Einträge der Person
            with self.subTest(mit_tag=mit_tag):
                pfad = self.alte_datenbank(f"alt-{mit_tag}", mit_tag)
                Db(pfad)
                kopien = self.kopien_davor(pfad)
                self.assertEqual(len(kopien), 1)
                self.assertEqual(zeilen_roh(kopien[0]), ALTE_JAHRE)
                Db(pfad)
                Db(pfad)
                self.assertEqual(self.kopien_davor(pfad), kopien)

    def test_kein_vermerk_im_protokoll(self):
        """Die Umstellung ist keine Änderung der Person: Sonst gälte der alte Stand eines lange stehenden Geräts beim Synchronisieren als der neueste."""
        pfad = self.alte_datenbank()
        with contextlib.closing(sqlite3.connect(pfad)) as c:
            vorher = sorted(c.execute("SELECT * FROM stand"))
        Db(pfad)
        with contextlib.closing(sqlite3.connect(pfad)) as c:
            self.assertEqual(sorted(c.execute("SELECT * FROM stand")), vorher)

    def test_prozess_ende_an_jeder_stelle(self):
        pfad = self.alte_datenbank()
        with abbild_vor_jedem_befehl(pfad, os.path.join(self.ordner, "abbilder")) as kopien:
            Db(pfad)
        self.assertGreater(len(kopien), 1, "Die Umstellung hat nichts geschrieben: Der Test prüft nichts")
        for kopie in kopien:
            with self.subTest(stand=os.path.basename(os.path.dirname(kopie))):
                self.assertEqual(zeilen_roh(kopie), ALTE_JAHRE)   # auch ohne die App stehen immer alle Jahre in der Datei
                self.heil(kopie)

    def test_mehrere_starts_zugleich(self):
        pfad, fehler = self.alte_datenbank(), []

        def starten() -> None:
            """Ein Start der App; merkt sich einen Fehler."""
            try:
                Db(pfad)
            except Exception as e:                           # noqa: BLE001  jeder Fehler zählt
                fehler.append(repr(e))

        faeden = [threading.Thread(target=starten) for _ in range(6)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        self.assertEqual(fehler, [])
        self.heil(pfad)

    def test_sehr_alte_tabelle_ohne_uebertrag_und_mit_datumstexten(self):
        pfad = self.alte_datenbank()
        with contextlib.closing(sqlite3.connect(pfad)) as c:
            c.executescript(f"DROP TABLE jahr; {ALTE_TABELLE};")
            c.execute("INSERT INTO jahr VALUES (?,?,?)", (SCHALTJAHR, AB_WERK, json.dumps([SCHALTTAG])))
            c.commit()
        db = Db(pfad)
        regel(db, NEU)
        self.assertEqual(db.jahr_einstellung(SCHALTJAHR), {"anspruch": AB_WERK, "eigene_frei": [date(2028, 2, 29)], "uebertrag": None})
        freier_tag(db, FREI)
        folgt(self, db, JAHR)


class WiederNachRegel(MitOrdner):
    """„Wieder nach Regel“ leert nur den Anspruch dieses Jahres."""

    def test_folgt_wieder_und_alles_andere_bleibt(self):
        for wert in (EIGEN, AB_WERK, 0):
            with self.subTest(eigener_wert=wert):
                urlaub_speichern(self.db, {"jahr": JAHR, "anspruch": wert, "eigene_frei": [{"datum": FREI, "name": "Brücke"}], "uebertrag": 4,
                                           "resturlaub_behalten": True, "konten": [{"herkunft": 2026, "tage": 6}]})
                eintragen(self.db, EIGEN, SCHALTJAHR)
                eintragen(self.db, None)
                folgt(self, self.db, JAHR)
                self.assertEqual(self.db.eigene_feiertage(JAHR), [{"datum": date(2027, 5, 7), "name": "Brücke"}])
                self.assertEqual(self.db.jahr_einstellung(JAHR)["uebertrag"], 4)
                self.assertTrue(bericht.resturlaub_behalten(self.db, JAHR))
                self.assertEqual([(k.herkunft, k.tage) for k in self.db.konten()], [(2026, 6)])
                self.assertEqual(anspruch(self.db, SCHALTJAHR), EIGEN)

    def test_rueckgaengig_und_noch_einmal(self):
        """Rückgängig trägt den alten Wert wieder ein; er bleibt fest, auch wenn er der Regel gleicht."""
        for wert in (EIGEN, AB_WERK, 0):
            with self.subTest(eigener_wert=wert):
                eintragen(self.db, wert)
                eintragen(self.db, None)
                eintragen(self.db, wert)
                regel(self.db, NEU)
                self.assertEqual(anspruch(self.db), wert)
                eintragen(self.db, None)
                folgt(self, self.db, JAHR)

    def test_jahr_ohne_eintrag(self):
        eintragen(self.db, None)
        folgt(self, self.db, JAHR)

    def test_uebertrag_des_folgejahrs_rechnet_sofort_neu(self):
        """Drei Tage genommen: 25 − 3 = 22, wieder nach Regel 30 − 3 = 27 (der gemerkte Rest darf nicht stehen bleiben)."""
        urlaub_nehmen(self.db, date(2027, 6, 7), 3)          # Mo bis Mi ohne Feiertag
        eintragen(self.db, EIGEN)
        with heute_ist(date(2028, 1, 1)):
            self.assertEqual(bericht.urlaub_stand(self.db, SCHALTJAHR)["uebertrag"], 22)
            eintragen(self.db, None)
            self.assertEqual(bericht.urlaub_stand(self.db, SCHALTJAHR)["uebertrag"], 27)

    def test_mit_ungueltigem_feld_bleibt_alles(self):
        eintragen(self.db, EIGEN)
        for schlecht in ({"uebertrag": 999}, {"eigene_frei": [SCHALTTAG]}, {"konten": [{"herkunft": 2026, "tage": 16}]}):
            with self.subTest(eingabe=schlecht):
                with self.assertRaises(Fehler):
                    urlaub_speichern(self.db, {"jahr": JAHR, "anspruch": None, **schlecht})
                self.assertEqual(anspruch(self.db), EIGEN)

    def test_stand_sagt_ob_eigener_wert(self):
        """Bei gleicher Zahl unterscheidet sich die Antwort von GET /api/urlaub/<Jahr>: Nur so kennt die Seite Herkunft und Knopf."""
        freier_tag(self.db, FREI)
        nach_regel = bericht.urlaub_stand(self.db, JAHR)
        eintragen(self.db, AB_WERK)
        eigen = bericht.urlaub_stand(self.db, JAHR)
        self.assertEqual(nach_regel["erholung"], eigen["erholung"])
        self.assertNotEqual(nach_regel, eigen)


class AndereWege(MitOrdner):
    """Jeder Weg außer der Eingabe des Anspruchs lässt das Jahr der Regel folgen."""

    def test_konten_und_resturlaub_behalten(self):
        for extra in ({"konten": [{"herkunft": 2026, "tage": 5}]}, {"konten": [{"herkunft": 2026, "tage": 0}]}, {"resturlaub_behalten": True}, {}):
            with self.subTest(eingabe=extra):
                urlaub_speichern(self.db, {"jahr": JAHR, **extra})
                folgt(self, self.db, JAHR)

    def test_freie_tage_um_den_jahreswechsel(self):
        """Regel 28 ab 01.01.2028; Silvester 2027, Neujahr und Schalttag 2028 sind eigene freie Tage."""
        freier_tag(self.db, "2027-12-31")
        freier_tag(self.db, "2028-01-01", SCHALTTAG, "2028-12-31", jahr=SCHALTJAHR)
        regel(self.db, NEU, "ab_datum", "2028-01-01")
        for heute in (date(2027, 12, 31), date(2028, 1, 1), date(2028, 2, 29)):
            with self.subTest(heute=heute), heute_ist(heute):
                self.assertEqual((anspruch(self.db), anspruch(self.db, SCHALTJAHR)), (AB_WERK, NEU))

    def test_demo_folgt_der_regel(self):
        """Mit 24 Tagen im Profil zeigt die Demo 24, nach einer Regeländerung die neue Zahl; auch an Neujahr, Schalttag und Silvester."""
        for heute in (date(2028, 1, 1), date(2028, 2, 29), date(2027, 12, 31)):
            with self.subTest(heute=heute), heute_ist(heute):
                konfig.zuruecksetzen()
                regel(self.db, 24)
                demo.zuruecksetzen(self.db, heute, 1)
                stand = bericht.urlaub_stand(self.db, heute.year)
                self.assertEqual(stand["erholung"], 24)
                self.assertLessEqual(stand["genommen"], 24)
                folgt(self, self.db, heute.year)


class GleicheWerteUeberall(MitOrdner):
    """Urlaub, Jahr, Zu tun, Daten prüfen und Konten rechnen mit demselben Anspruch, nach Regel und mit eigenem Wert."""

    def test_ansparen_hoechstens_die_haelfte(self):
        """Beamte Bayern, drei Tage 2027 genommen. Regel 20: Übertrag 17, angespart 10, verfallen 7. Eigener Wert 25: 22, 12 (halber Tag fällt weg), 10."""
        konfig.aendern({"dienstverhaeltnis": "beamte_by"}, "rueckwirkend")
        freier_tag(self.db, FREI)
        urlaub_nehmen(self.db, date(2027, 6, 7), 3)
        regel(self.db, 20)
        for eigener, uebertrag, angespart in ((None, 17, 10), (EIGEN, 22, 12)):
            with self.subTest(eigener_wert=eigener):
                if eigener is not None:
                    eintragen(self.db, eigener)
                with heute_ist(date(2028, 6, 1)) as heute:
                    text = next(e["text"] for e in zutun.eintraege(self.db, heute, {}) if e["id"] == f"resturlaub-frist-{JAHR}")
                    self.assertIn(f"noch {uebertrag} Tage", text)
                with heute_ist(date(2028, 7, 1)):
                    stand = bericht.urlaub_stand(self.db, SCHALTJAHR)
                    self.assertEqual((stand["uebertrag"], stand["frist_angespart"], stand["frist_verfallen"]), (uebertrag, angespart, uebertrag - angespart))
                    self.assertEqual([(k["herkunft"], k["tage"]) for k in stand["konten"]], [(JAHR, angespart)])
                    self.assertEqual(bericht.jahr(self.db, SCHALTJAHR)["urlaub"], stand)

    def test_resturlaub_angestellte_behalten(self):
        """Regel 20, drei Tage genommen: Am 01.04.2028 sind 17 Tage weg; mit „Resturlaub behalten“ (ohne Anspruch gespeichert) bleiben sie."""
        freier_tag(self.db, FREI)
        urlaub_nehmen(self.db, date(2027, 6, 7), 3)
        regel(self.db, 20)
        with heute_ist(date(2028, 4, 1)):
            self.assertEqual(bericht.urlaub_stand(self.db, SCHALTJAHR)["rest"], 20)
            urlaub_speichern(self.db, {"jahr": SCHALTJAHR, "resturlaub_behalten": True})
            self.assertEqual(bericht.urlaub_stand(self.db, SCHALTJAHR)["rest"], 37)
            regel(self.db, 10)                               # beide Jahre folgen: 10 + (10 − 3)
            self.assertEqual(bericht.urlaub_stand(self.db, SCHALTJAHR)["rest"], 17)

    def test_daten_pruefen_meldet_nach_kleinerer_regel(self):
        freier_tag(self.db, FREI)
        urlaub_nehmen(self.db, date(2027, 6, 7), 3)
        regel(self.db, 2)
        self.assertEqual([f["datum"] for f in eintraege_pruefen.funde(self.db)], ["2027-06-09"])
        eintragen(self.db, 3)
        self.assertEqual(eintraege_pruefen.funde(self.db), [])

    def test_elternzeit_kuerzt_eigenen_wert_nur_einmal(self):
        """Sechs volle Monate Elternzeit: 25 × 6/12 = 12,5, aufgerundet 13; ein freier Tag speichert nie den gekürzten Wert. Nach Regel 30: 15."""
        konfig.aendern({"elternzeit_kuerzen": True}, "rueckwirkend")
        self.db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 6, 30), 0, "elternzeit"))
        eintragen(self.db, EIGEN)
        for _ in range(2):
            freier_tag(self.db, "2027-08-06")
            stand = bericht.urlaub_stand(self.db, JAHR)
            self.assertEqual((stand["erholung"], stand["anspruch"]), (EIGEN, 13))
        eintragen(self.db, None)
        stand = bericht.urlaub_stand(self.db, JAHR)
        self.assertEqual((stand["erholung"], stand["anspruch"]), (AB_WERK, 15))

    def test_teilzeit_und_zusatzurlaub(self):
        """Zusatzurlaub 5 Tage kommt zur Regel dazu und wird nie mitgespeichert; ein Teilzeit-Abschnitt ändert den Anspruch nicht."""
        konfig.aendern({"zusatzurlaub_art": "eigen", "zusatzurlaub_tage": 5}, "rueckwirkend")
        self.db.abschnitt_speichern(Abschnitt(date(2027, 7, 1), date(2028, 2, 29), 20, "teilzeit", "Mo,Di,Mi"))
        for _ in range(2):
            freier_tag(self.db, FREI)
        for tage in (NEU, 0):
            regel(self.db, tage)
            stand = bericht.urlaub_stand(self.db, JAHR)
            self.assertEqual((stand["erholung"], stand["anspruch"]), (tage, tage + 5))


class Sicherungen(MitOrdner):
    """Alte und neue Sicherungen lassen sich einspielen; ungültige werden abgelehnt."""

    def test_neue_sicherung_mit_leerem_anspruch(self):
        freier_tag(self.db, FREI)
        eintragen(self.db, 0, SCHALTJAHR)
        quelle = self.sicherung(self.db)
        Db.sicherung_pruefen(quelle)
        wiederherstell_probe(quelle)
        ziel = frisch()
        ziel.wiederherstellen(quelle, os.path.join(self.ordner, "davor"))
        konfig.laden(ziel)
        folgt(self, ziel, JAHR)
        self.assertEqual(anspruch(ziel, SCHALTJAHR), 0)

    def test_alte_sicherung_behaelt_ihre_werte(self):
        for neuester in (False, True):
            with self.subTest(neuester_stand=neuester):
                ziel = frisch()
                freier_tag(ziel, FREI)
                ziel.wiederherstellen(self.alte_datenbank(f"alt-{neuester}"), os.path.join(self.ordner, "davor"), neuester_stand=neuester)
                konfig.laden(ziel)
                freier_tag(ziel, "2029-05-11", jahr=2029)
                folgt(self, ziel, 2029)
                regel(ziel, NEU)
                self.assertEqual({j: (anspruch(ziel, j), ziel.jahr_einstellung(j)["uebertrag"]) for j in ALTE_JAHRE}, ALTE_JAHRE)

    def test_ungueltiger_anspruch_abgelehnt(self):
        freier_tag(self.db, FREI)
        eintragen(self.db, EIGEN, SCHALTJAHR)
        for wert in ("x", "", -1, 367, float("inf"), b"\x00"):
            with self.subTest(anspruch=wert):
                quelle = self.sicherung(self.db)
                with contextlib.closing(sqlite3.connect(quelle)) as c:
                    c.execute("UPDATE jahr SET anspruch=? WHERE jahr=?", (wert, SCHALTJAHR))
                    c.commit()
                with self.assertRaises(konfig.Meldung):
                    frisch().wiederherstellen(quelle, os.path.join(self.ordner, "davor"))


# ---- Synchronisieren

@contextlib.contextmanager
def alte_fassung():
    """Das Gerät läuft mit der Fassung von Format 13: Es lehnt neuere Dateien ab und nimmt für ein Jahr nur eine Zahl als Anspruch."""
    pruefen = sync.WERT_PRUEFEN["jahr"]

    def nur_zahl(schluessel, w):
        """Wie die Prüfung der alten Fassung."""
        if w["anspruch"] is None:
            raise ValueError("Zahl")
        return pruefen(schluessel, w)

    with mock.patch.object(sync, "FORMAT", ALTES_FORMAT), mock.patch.dict(sync.WERT_PRUEFEN, {"jahr": nur_zahl}):
        yield


class SyncDatei(MitOrdner):
    """Form der eigenen Sync-Datei und strenge Prüfung fremder."""

    def paket(self) -> dict:
        """Die eigene Sync-Datei als Wörterbuch."""
        return json.loads(sync.paket(self.db))

    def test_leerer_anspruch_nur_mit_neuem_format(self):
        """Steht ein Jahr nach Regel in der Datei, trägt sie null und mindestens Format 14; die alte Fassung bittet um das Update."""
        freier_tag(self.db, FREI)
        d = self.paket()
        wert = next(s["wert"] for s in d["saetze"] if s["art"] == "jahr")
        self.assertIsNone(wert["anspruch"])
        self.assertGreater(d["format"], ALTES_FORMAT)
        self.assertIsNone(sync.paket_lesen(sync.paket(self.db))[("jahr", str(JAHR))]["wert"]["anspruch"])
        roh = sync.paket(self.db)
        with alte_fassung(), self.assertRaises(sync.SyncFehler) as f:
            sync.paket_lesen(roh)
        self.assertEqual(str(f.exception), sync.ZU_NEU)

    def test_ohne_leeren_anspruch_nie_ungueltig_fuer_aeltere(self):
        """Nur eigene Werte: Die alte Fassung liest die Datei oder bittet um das Update, meldet sie aber nie als kaputt."""
        eintragen(self.db, EIGEN)
        roh = sync.paket(self.db)
        with alte_fassung():
            try:
                self.assertEqual(sync.paket_lesen(roh)[("jahr", str(JAHR))]["wert"]["anspruch"], EIGEN)
            except sync.SyncFehler as e:
                self.assertEqual(str(e), sync.ZU_NEU)

    def test_dateien_aelterer_fassungen_bleiben_lesbar(self):
        eintragen(self.db, AB_WERK)
        d = self.paket()
        for nummer in range(1, ALTES_FORMAT + 1):
            with self.subTest(format=nummer):
                gelesen = sync.paket_lesen(json.dumps({**d, "format": nummer}).encode())
                self.assertEqual(gelesen[("jahr", str(JAHR))]["wert"]["anspruch"], AB_WERK)

    def test_ungueltiger_anspruch_macht_datei_ungueltig(self):
        """Nur null heißt Regel: Fehlt das Feld oder steht Unsinn darin, wird nichts übernommen und nichts davon wiederholt."""
        freier_tag(self.db, FREI)
        roh = self.paket()
        satz = next(s for s in roh["saetze"] if s["art"] == "jahr")
        gut = satz["wert"]
        ohne = {k: v for k, v in gut.items() if k != "anspruch"}
        for wert in (ohne, *({**gut, "anspruch": w} for w in ("", "<b>echo</b>", True, False, -1, 367, float("nan"), [], {}))):
            with self.subTest(wert=str(wert)[:60]):
                satz["wert"] = wert
                with self.assertRaises(sync.SyncFehler) as f:
                    sync.paket_lesen(json.dumps(roh).encode())
                self.assertEqual(str(f.exception), sync.UNGUELTIG)

    def test_konfliktliste_nennt_die_regel(self):
        """Der Text eines Jahres nach Regel ist lesbar und unterscheidet sich von einem eingetragenen Wert."""
        wert = {"anspruch": None, "eigene_frei": [], "uebertrag": None}
        text = sync.inhalt_text("jahr", str(JAHR), wert)
        self.assertIn("Regel", text)
        self.assertNotIn("None", text)
        self.assertNotEqual(text, sync.inhalt_text("jahr", str(JAHR), {**wert, "anspruch": float(AB_WERK)}))


class ZweiGeraete(g1.Geraete):
    """Zwei Geräte mit der neuen Fassung."""

    def setUp(self):
        """Beide mit den Regeln ab Werk."""
        konfig.zuruecksetzen()
        super().setUp()

    def auf(self, n: str, jahr: int = JAHR) -> float:
        """Anspruch auf Gerät n mit dessen eigenen, gespeicherten Regeln."""
        konfig.laden(self.db[n])
        return anspruch(self.db[n], jahr)

    def regel_auf(self, n: str, tage: float) -> None:
        """Gerät n ändert die Regel; danach tauschen alle aus."""
        konfig.laden(self.db[n])
        self.spaeter()
        regel(self.db[n], tage)
        self.alle_runden()

    def alle(self, erwartet: float, jahr: int = JAHR) -> None:
        """Alle zeigen erwartet, ohne offenen Konflikt."""
        self.assertEqual({n: (self.auf(n, jahr), db.konflikte()) for n, db in self.db.items()}, {n: (erwartet, {}) for n in self.db})

    def test_wieder_nach_regel_kommt_an(self):
        eintragen(self.a, EIGEN)
        self.alle_runden()
        self.alle(EIGEN)
        self.spaeter()
        eintragen(self.b, None)
        self.alle_runden()
        self.regel_auf("a", NEU)
        self.alle(NEU)

    def test_eigene_null_bleibt_null(self):
        """0 Tage eingetragen ist nicht „leer“."""
        eintragen(self.a, 0)
        self.alle_runden()
        self.regel_auf("b", NEU)
        self.alle(0)

    def test_anspruch_hier_regel_dort_ohne_konflikt(self):
        """a trägt 2027 ein, b ändert zugleich die Regel: beides gilt, 2027 bleibt bei 25, 2028 folgt der neuen Regel."""
        freier_tag(self.a, FREI)
        freier_tag(self.a, SCHALTTAG, jahr=SCHALTJAHR)
        self.alle_runden()
        self.spaeter()
        eintragen(self.a, EIGEN)
        self.regel_auf("b", NEU)
        self.alle(EIGEN)
        self.alle(NEU, SCHALTJAHR)

    def test_anspruch_hier_freier_tag_dort_wird_gefragt(self):
        """a trägt einen Anspruch ein, b zugleich nur einen freien Tag: Der eingetragene Wert geht nie still verloren, die gewählte Fassung gilt überall."""
        for wahl, erwartet in ((sync.HIER, AB_WERK), (sync.DORT, NEU)):
            with self.subTest(wahl_auf_a=wahl):
                self.tearDown()
                self.setUp()
                eintragen(self.a, AB_WERK)
                freier_tag(self.b, FREI)
                self.runde()
                self.assertIn(("jahr", str(JAHR)), self.a.konflikte())
                self.assertIn(("jahr", str(JAHR)), self.b.konflikte())
                fremd = self.a.konflikte()[("jahr", str(JAHR))]
                self.assertTrue(sync.inhalt_text("jahr", str(JAHR), fremd["wert"]))
                self.spaeter()
                sync.alle_entscheiden(self.a, wahl)
                self.alle_runden()
                self.regel_auf("b", NEU)
                self.alle(erwartet)

    def test_gleicher_freier_tag_auf_beiden_ist_kein_konflikt(self):
        """Verschiedene Regeln (b hat seine noch nicht verschickt) machten den Satz bisher verschieden; nach Regel gleichen sich beide."""
        freier_tag(self.a, FREI)
        regel(self.b, NEU)
        freier_tag(self.b, FREI)
        self.alle_runden()
        self.alle(NEU)


class GemischteFassungen(ZweiGeraete):
    """Drei Geräte: zuerst alle mit der alten Fassung, dann bekommen a und b das Update, zuletzt c."""

    test_wieder_nach_regel_kommt_an = test_eigene_null_bleibt_null = test_anspruch_hier_regel_dort_ohne_konflikt = None   # laufen in ZweiGeraete
    test_anspruch_hier_freier_tag_dort_wird_gefragt = test_gleicher_freier_tag_auf_beiden_ist_kein_konflikt = None

    def setUp(self):
        """Legt Gerät c dazu; alt nennt die Geräte, die noch die alte Fassung haben."""
        super().setUp()
        self.alt = set("abc")
        self.o["c"], self.jetzt["c"] = os.path.join(self.t.name, "c"), self.jetzt["a"]
        self.db["c"] = self.neu("c")

    def lauf(self, n: str) -> dict:
        """Ein Sync-Lauf mit der Fassung, die Gerät n gerade hat."""
        with alte_fassung() if n in self.alt else contextlib.nullcontext():
            return super().lauf(n)

    def test_altes_geraet_wartet_und_verliert_nichts(self):
        c = self.db["c"]
        eintragen(c, AB_WERK, SCHALTJAHR)                    # die alte Fassung kennt nur Zahlen; der Wert gleicht der Regel
        in_alte_form(c.pfad)
        self.alle_runden()
        self.assertEqual({n: self.auf(n, SCHALTJAHR) for n in self.db}, dict.fromkeys(self.db, AB_WERK))
        self.alt = {"c"}                                     # Update auf a und b
        self.spaeter()
        freier_tag(self.a, FREI)
        self.alle_runden()
        self.spaeter()
        urlaub_nehmen(c, date(2027, 6, 7), 1)                # c arbeitet weiter, obwohl es nicht mehr synchronisieren kann
        vorher = c.saetze()
        ergebnis = self.lauf("c")
        self.assertEqual((ergebnis["ok"], ergebnis["fehler"]), (False, sync.ZU_NEU))
        self.assertEqual(c.saetze(), vorher)
        self.regel_auf("b", NEU)                             # a und b gleichen untereinander weiter ab
        self.assertEqual((self.auf("a"), self.auf("b"), self.auf("a", SCHALTJAHR)), (NEU, NEU, AB_WERK))
        self.alt = set()                                     # Update auf c
        self.db["c"] = Db(c.pfad, c.geraet)
        self.db["c"].uhr = c.uhr
        self.spaeter()
        self.alle_runden()
        self.alle(NEU)
        self.alle(AB_WERK, SCHALTJAHR)
        for n, db in self.db.items():
            self.assertEqual(g1.tag_am(db, date(2027, 6, 7)).art, "urlaub", n)


class Route(unittest.TestCase):
    """PUT /api/urlaub mit null und die Werkseinstellungen über den Dienst."""

    def setUp(self):
        """Startet einen Dienst mit leerer Datenbank; das Jahr hat einen eigenen Wert."""
        server_starten(self)
        self.addCleanup(konfig.zuruecksetzen)
        eintragen(self.db, EIGEN)

    def anfrage(self, methode: str, pfad: str, daten=None, **koepfe) -> tuple:
        """Schickt daten mit JSON-Kopf (koepfe ersetzen oder ergänzen ihn). Rückgabe: (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(c.close)
        c.request(methode, pfad, None if daten is None else json.dumps(daten), {"Content-Type": "application/json", **koepfe})
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")

    def test_null_ohne_json_kopf_und_von_fremder_seite_abgelehnt(self):
        for koepfe in ({"Content-Type": "text/plain"}, {"Origin": "https://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(koepfe=koepfe):
                self.assertIn(self.anfrage("PUT", "/api/urlaub", {"jahr": JAHR, "anspruch": None}, **koepfe)[0], (400, 403, 415))
                self.assertEqual(anspruch(self.db), EIGEN)

    def test_null_stellt_auf_die_regel(self):
        vorher = json.loads(self.anfrage("GET", f"/api/urlaub/{JAHR}")[1])
        self.assertEqual(self.anfrage("PUT", "/api/urlaub", {"jahr": JAHR, "anspruch": None})[0], 200)
        nachher = json.loads(self.anfrage("GET", f"/api/urlaub/{JAHR}")[1])   # die Antwort darf nicht aus dem Zwischenspeicher kommen
        self.assertEqual((vorher["erholung"], nachher["erholung"]), (EIGEN, AB_WERK))
        folgt(self, self.db, JAHR)

    def test_nur_null_heisst_regel(self):
        """Ein falscher Wert löscht den eigenen Anspruch nie, und die Meldung wiederholt ihn nicht."""
        for wert in ("null", "<b>echo</b>", "None", [], {}, False):
            with self.subTest(anspruch=wert):
                status, text = self.anfrage("PUT", "/api/urlaub", {"jahr": JAHR, "anspruch": wert})
                self.assertEqual(status, 400, text)
                self.assertNotIn("echo", text)
                self.assertNotIn("Traceback", text)
                self.assertEqual(anspruch(self.db), EIGEN)

    def test_null_mit_ungueltigem_jahr(self):
        for jahr in (1969, 2201, "<b>echo</b>", None):
            with self.subTest(jahr=jahr):
                status, text = self.anfrage("PUT", "/api/urlaub", {"jahr": jahr, "anspruch": None})
                self.assertEqual(status, 400, text)
                self.assertNotIn("echo", text)

    def test_nach_werkseinstellungen_folgt_das_jahr(self):
        self.assertEqual(self.anfrage("POST", "/api/werkseinstellungen", {"bestaetigt": True})[0], 200)
        self.assertEqual(anspruch(self.db), AB_WERK)
        freier_tag(self.db, FREI)
        folgt(self, self.db, JAHR)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class SeiteUrlaub(MitOrdner):
    """Die Seite Urlaub mit echten Antworten des Kerns; was sie schickt, geht in den echten Speicherweg."""

    FELDER = {"#u-anspruch": "30", "#u-uebertrag": "4", "#k-jahr": "2026", "#k-tage": "6"}

    def seite(self, aufruf: str, ansicht: str = "erweitert", **felder):
        """Führt aufruf auf der Seite des Jahres aus; felder ersetzen den Inhalt der Eingaben."""
        stand = {**bericht.urlaub_stand(self.db, JAHR), "brueckentage": [], "kind_krank_vorgaben": {}}
        inhalt = {**self.FELDER, **{f"#{k.replace('_', '-')}": v for k, v in felder.items()}}
        vorher = (f"jahr = {JAHR}; speicher.l = () => '{ansicht}'; const zeigen = () => {{}}, toast = () => {{}}, kastenFehler = () => {{}}, "
                  f"frage = async () => true; const $ = s => ({{value: {json.dumps(inhalt)}[s] ?? '', checked: true}});")
        return test_ui_abwesenheit.node("seiten/urlaub.js", aufruf, {f"GET /urlaub/{JAHR}": stand, "PUT /urlaub": {"ok": True}}, vorher=vorher)

    def klick(self, aufruf: str, **felder) -> list:
        """Zeichnet die Karten, führt aufruf aus und speichert, was die Seite schickt. Rückgabe: die gesendeten Inhalte."""
        gesendet = self.seite(f"(async () => {{ await urlaubKarten(); try {{ await {aufruf}; }} catch {{}} return GESENDET.filter(g => g[0] !== 'GET'); }})()", **felder)
        for methode, pfad, inhalt in gesendet:
            self.assertEqual((methode, pfad), ("PUT", "/urlaub"))
            urlaub_speichern(self.db, inhalt)
        return [g[2] for g in gesendet]

    def test_andere_eingaben_schreiben_den_anspruch_nicht_fest(self):
        for aufruf in (f"uebertragSpeichern({JAHR})", f"uebertragAuto({JAHR})", f"kontoSpeichern({JAHR})", f"kontoLoeschen(2026, {JAHR})", "resturlaubBehalten(true)"):
            with self.subTest(klick=aufruf):
                self.assertEqual(len(self.klick(aufruf)), 1)
                folgt(self, self.db, JAHR)

    def test_konto_ohne_tage_wird_nicht_gesendet(self):
        """Leeres oder 0 Tage-Feld löscht kein Konto: Die Seite sendet nichts (Löschen nur über ✕ mit Rückfrage)."""
        for tage in ("", "0", "abc"):
            with self.subTest(tage=tage):
                self.assertEqual(self.klick(f"kontoSpeichern({JAHR})", k_tage=tage), [])

    def test_andere_eingaben_lassen_eigenen_wert_stehen(self):
        eintragen(self.db, AB_WERK)
        for aufruf in (f"uebertragSpeichern({JAHR})", f"kontoSpeichern({JAHR})", "resturlaubBehalten(true)"):
            with self.subTest(klick=aufruf):
                self.assertEqual(len(self.klick(aufruf)), 1)
                regel(self.db, NEU)
                self.assertEqual(anspruch(self.db), AB_WERK)

    def test_eingabe_gleich_der_regel_gilt_fest(self):
        freier_tag(self.db, FREI)
        self.assertEqual(len(self.klick(f"anspruchSpeichern({JAHR})")), 1)
        regel(self.db, NEU)
        self.assertEqual(anspruch(self.db), AB_WERK)

    def test_leeres_feld_ist_keine_eingabe_von_null_tagen(self):
        freier_tag(self.db, FREI)
        with self.assertRaisesRegex(Fehler, "Anspruch: keine Zahl"):         # die Seite schickt den Text roh, der Dienst lehnt ihn ab
            self.klick(f"anspruchSpeichern({JAHR})", u_anspruch="")
        self.assertEqual(anspruch(self.db), AB_WERK)

    def test_knopf_nur_bei_eigenem_wert_und_herkunft_erkennbar(self):
        def ohne_knoepfe(html: str) -> str:
            """Der sichtbare Text ohne Schaltflächen."""
            return re.sub(r"<[^>]+>", " ", re.sub(r"<button.*?</button>", "", html, flags=re.S))

        freier_tag(self.db, FREI)
        nach_regel = self.seite("urlaubKarten()")
        self.assertNotIn(KNOPF, nach_regel)
        eintragen(self.db, AB_WERK)                          # gleiche Zahl: nur die Herkunft ist anders
        eigen = self.seite("urlaubKarten()")
        self.assertEqual(eigen.count(KNOPF), 1)
        self.assertNotEqual(ohne_knoepfe(nach_regel), ohne_knoepfe(eigen))

    def test_knopf_stellt_auf_die_regel(self):
        eintragen(self.db, EIGEN)
        freier_tag(self.db, FREI)
        knopf = re.search(rf'<button[^>]*data-klick="(\w+)"[^>]*>\s*{KNOPF}', self.seite("urlaubKarten()"))
        self.assertIsNotNone(knopf, "Knopf fehlt")
        self.klick(f"{knopf[1]}({JAHR})")
        folgt(self, self.db, JAHR)
        self.assertEqual(self.db.jahr_einstellung(JAHR)["eigene_frei"], [date(2027, 5, 7)])


if __name__ == "__main__":
    unittest.main()
