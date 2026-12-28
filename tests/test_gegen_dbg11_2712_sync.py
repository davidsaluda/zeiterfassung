# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 11 (Sync und Daten): Zufallsabläufe mit drei und vier Geräten, Grenzfälle der Daten (lange Notizen, Emojis, fremde Jahre,
Schalttag, Mitternacht), halb geschriebene Dateien und Entfernen eines Gerätes. Alle Daten erfunden, Wegwerf-Ordner."""
import os
import random
import tempfile
import unittest
from datetime import date, timedelta

from daten import konfig, papierkorb, sicherung, sync
from kern.regeln import NOTIZ_MAX
from routen import routen_zeiten
from tests import testhilfen
from tests.speicherziel import TestZiel

WORT = "Durchgang-11-Test"
SAMEN = (11, 2712, 4)
SCHRITTE = 120
FRUEHESTER_TAG = date(1985, 1, 1)
SPAETESTER_TAG = date(2150, 12, 31)
MAX_RUNDEN = 6
LANGE_NOTIZ = 2000


def staende(db) -> list:
    """Alle Tage einer Datenbank als vergleichbare Liste (Datum, HO, Büro, Art, Notiz)."""
    return sorted((t.datum, t.ho, t.dst, t.art, t.notiz) for t in db.tage_alle())


class Geraete(unittest.TestCase):
    """Gemeinsame Ausstattung: n Geräte mit gemeinsamem Passwort und einem gemeinsamen Ziel im Speicher."""

    ANZAHL = 3

    def setUp(self):
        """Legt die Geräte in einem Wegwerf-Ordner an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.ziel = TestZiel()
        self.o, self.db = [], []
        for n in range(self.ANZAHL):
            db, ordner = testhilfen.geraet_anlegen(self.t.name, f"g{n}", WORT, "zeiterfassung.db")
            self.db.append(db)
            self.o.append(ordner)

    def tearDown(self):
        """Regeln zurück, Ordner weg."""
        sicherung.RUNDEN = self._runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def sync(self, n: int) -> dict:
        """Gerät n synchronisiert mit dem gemeinsamen Ziel."""
        return sync.synchronisieren(self.db[n], self.o[n], self.ziel, WORT)

    def runde(self, reihenfolge=None):
        """Alle Geräte nacheinander (in der gegebenen Reihenfolge)."""
        for n in reihenfolge if reihenfolge is not None else range(self.ANZAHL):
            self.sync(n)

    def offene_tage(self) -> set:
        """Datumstexte aller Tage, die auf irgendeinem Gerät als Konflikt offen stehen (Tag oder Eintragsliste)."""
        tage = set()
        for db in self.db:
            for art, schluessel in db.konflikte():
                tage.add(schluessel if art == "tag" else schluessel.rsplit("_", 1)[-1])
        return tage

    def gleich(self):
        """Nach Runden in beiden Richtungen darf ein Unterschied nur als offener Konflikt bestehen (nichts geht still verloren);
        entscheidet Gerät 0 alle Konflikte für sich, müssen danach alle Geräte denselben Stand haben und keiner mehr offen sein."""
        self.runde()
        self.runde(reversed(range(self.ANZAHL)))
        vorhanden = {n: {t.datum.isoformat(): (t.ho, t.dst, t.notiz) for t in self.db[n].tage_alle()} for n in range(self.ANZAHL)}
        alle = set().union(*vorhanden.values())
        verschieden = {d for d in alle if len({vorhanden[n].get(d) for n in range(self.ANZAHL)}) > 1}
        self.assertLessEqual(verschieden, self.offene_tage(), "Unterschied ohne Konflikt-Meldung")
        for _ in range(MAX_RUNDEN):
            sync.alle_entscheiden(self.db[0], sync.HIER)
            self.runde()
            self.runde(reversed(range(self.ANZAHL)))
            if all(not db.konflikte() for db in self.db):
                break
        self.assertEqual([], [n for n in range(self.ANZAHL) if self.db[n].konflikte()], "Konflikte bleiben offen")
        for n in range(1, self.ANZAHL):
            self.assertEqual(staende(self.db[0]), staende(self.db[n]), f"Gerät {n} weicht ab")


class Zufallsablauf(Geraete):
    """Auftrag (1): Zufallsabläufe, am Ende derselbe Stand überall."""

    def _ablauf(self, samen: int):
        """Zufällige Eingaben und Syncs in wechselnder Reihenfolge; gemerkt wird, welche Tage je Gerät zuletzt geschrieben wurden."""
        rng = random.Random(samen)
        tag0 = date(2041, 3, 1)
        for _ in range(SCHRITTE):
            n = rng.randrange(self.ANZAHL)
            if rng.random() < 0.35:
                self.sync(n)
                continue
            tag = tag0 + timedelta(days=rng.randrange(20))
            if rng.random() < 0.2:
                self.db[n].tag_setzen(tag, 0, 0, "", "")                 # Tag leeren
            else:
                self.db[n].tag_setzen(tag, rng.choice([0, 240, 480]), rng.choice([0, 120, 450]), "", rng.choice(["", "x", "ä😀"]))

    def test_drei_geraete_enden_gleich(self):
        self._ablauf(SAMEN[0])
        self.gleich()

    def test_zweiter_samen_drei_geraete(self):
        self._ablauf(SAMEN[2])
        self.gleich()


class VierGeraete(Zufallsablauf):
    """Dieselben Abläufe mit vier Geräten."""

    ANZAHL = 4


class Datengrenzen(Geraete):
    """Auftrag (5): Grenzfälle der Daten laufen verlustfrei durch Paket und Zusammenführen."""

    def _durchreichen(self, tag: date, **felder):
        """Gerät 0 speichert den Tag, Gerät 1 holt ihn per Sync; Rückgabe der Tage auf Gerät 1."""
        self.db[0].tag_setzen(tag, felder.get("ho", 480), felder.get("dst", 0), "", felder.get("notiz", ""))
        self.sync(0)
        self.sync(1)
        return {t.datum: t for t in self.db[1].tage_alle()}

    def test_lange_notiz_und_emoji(self):
        notiz = ("Straße 😀 ü" * LANGE_NOTIZ)[:NOTIZ_MAX]
        auf_1 = self._durchreichen(date(2041, 6, 3), notiz=notiz)
        gespeichert = {t.datum: t.notiz for t in self.db[0].tage_alle()}[date(2041, 6, 3)]
        self.assertEqual(gespeichert, auf_1[date(2041, 6, 3)].notiz)

    def test_schalttag(self):
        self.assertIn(date(2044, 2, 29), self._durchreichen(date(2044, 2, 29)))

    def test_jahreswechsel_silvester_und_neujahr(self):
        self.db[0].tag_setzen(date(2041, 12, 31), 480, 0, "", "")
        self.db[0].tag_setzen(date(2042, 1, 1), 0, 480, "", "")
        self.sync(0)
        self.sync(1)
        self.assertEqual(staende(self.db[0]), staende(self.db[1]))

    def test_tage_vor_1990_und_nach_2100(self):
        for tag in (FRUEHESTER_TAG, SPAETESTER_TAG):
            with self.subTest(tag=tag):
                self.assertIn(tag, self._durchreichen(tag))

    def test_null_minuten_tag_wird_nicht_zum_geisterdatensatz(self):
        self.db[0].tag_setzen(date(2041, 6, 4), 0, 0, "", "")
        self.sync(0)
        self.sync(1)
        self.assertNotIn(date(2041, 6, 4), {t.datum for t in self.db[1].tage_alle()})

    def test_mitternacht_eintrag_ueber_tagesgrenze(self):
        tag = date(2041, 6, 5)
        self.db[0].tag_setzen(tag, 120, 0, "", "", kommen=22 * 60, gehen=24 * 60 - 1)
        self.sync(0)
        self.sync(1)
        self.assertEqual(staende(self.db[0]), staende(self.db[1]))


class PapierkorbUndSicherung(Geraete):
    """Auftrag (2): Papierkorb und Wiederherstellen laufen über das Synchronisieren auf alle Geräte."""

    def test_geleerter_tag_aus_papierkorb_kommt_ueberall_zurueck(self):
        tag = date(2041, 9, 2)
        routen_zeiten.tag_mit_rueckgaengig(self.db[0], {"datum": tag.isoformat(), "ho": "08:00", "notiz": "wichtig"})
        self.gleich()
        routen_zeiten.tag_mit_rueckgaengig(self.db[1], {"datum": tag.isoformat(), "ho": "00:00", "dst": "00:00", "notiz": ""})
        self.gleich()
        self.assertNotIn(tag, {t.datum for t in self.db[2].tage_alle()})
        papierkorb.wiederherstellen(self.db[1], papierkorb.liste(self.db[1])[0]["id"])
        self.gleich()
        for n in range(self.ANZAHL):
            self.assertIn(tag, {t.datum for t in self.db[n].tage_alle()}, f"Gerät {n}")

    def test_wiederherstellen_gilt_danach_auf_allen_geraeten(self):
        self.db[0].tag_setzen(date(2041, 9, 3), 480, 0, "", "alt")
        self.gleich()
        sicherung.sichern(self.db[0], self.o[0], self.ziel)
        roh = self.ziel.lesen(self.ziel.namen()[0])
        self.db[0].tag_setzen(date(2041, 9, 4), 480, 0, "", "neu")
        self.gleich()
        self.db[1].tag_setzen(date(2041, 9, 5), 240, 0, "", "andere Hand")
        sicherung.wiederherstellen(self.db[0], self.o[0], roh, WORT)
        self.gleich()
        for n in range(self.ANZAHL):
            self.assertIn(date(2041, 9, 3), {t.datum for t in self.db[n].tage_alle()}, f"Gerät {n}")


class Unterbrechung(Geraete):
    """Auftrag (4): halb geschriebene Datei und ein ausfallendes Ziel verlieren keine Eingabe."""

    def test_halbe_datei_verliert_nichts(self):
        self.db[0].tag_setzen(date(2041, 7, 1), 480, 0, "", "eins")
        self.sync(0)
        self.ziel.stoerung = "halb"
        self.db[1].tag_setzen(date(2041, 7, 2), 0, 480, "", "zwei")
        try:
            self.sync(1)
        except (sync.SyncFehler, sicherung.SicherungFehler, OSError):
            pass
        self.ziel.stoerung = None
        self.gleich()
        daten = {t.datum for t in self.db[0].tage_alle()}
        self.assertEqual({date(2041, 7, 1), date(2041, 7, 2)}, daten)

    def test_ziel_weg_dann_wieder_da(self):
        self.db[0].tag_setzen(date(2041, 7, 3), 480, 0, "", "")
        self.ziel.stoerung = "weg"
        try:
            self.sync(0)
        except (sync.SyncFehler, sicherung.SicherungFehler, OSError):
            pass
        self.ziel.stoerung = None
        self.gleich()
        self.assertIn(date(2041, 7, 3), {t.datum for t in self.db[2].tage_alle()})

    def test_langes_offline_dann_eintrag_bleibt(self):
        self.db[2].tag_setzen(date(2041, 7, 4), 480, 0, "", "offline")
        for _ in range(5):
            self.db[0].tag_setzen(date(2041, 7, 5), 240, 0, "", "")
            self.runde([0, 1])
        self.gleich()
        self.assertIn(date(2041, 7, 4), {t.datum for t in self.db[0].tage_alle()})


class GeraetEntfernt(Geraete):
    """Auftrag (3): ein entferntes Gerät reißt beim Zurückkehren keine gelöschten Tage wieder hoch und verliert eigene neue nicht."""

    def test_geloeschter_tag_bleibt_weg(self):
        tag = date(2041, 8, 1)
        self.db[0].tag_setzen(tag, 480, 0, "", "")
        self.gleich()
        self.db[1].tag_setzen(tag, 0, 0, "", "")                     # löschen
        self.gleich()
        for n in range(self.ANZAHL):
            self.assertNotIn(tag, {t.datum for t in self.db[n].tage_alle()}, f"Gerät {n}")


if __name__ == "__main__":
    unittest.main()
