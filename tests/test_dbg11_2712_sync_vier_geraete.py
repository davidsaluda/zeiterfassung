# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Durchgang 11, Sync: vier Geräte, Zufallsabläufe mit festem Samen über echte Sync-Dateien im Speicher-Ziel. Alle Daten erfunden."""
import os
import random
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

from daten import konfig, sicherung, sync
from daten import papierkorb, rueckgaengig
from kern.regeln import Abschnitt
from routen import routen_zeiten
from routen.eingabe import Fehler
from tests.speicherziel import TestZiel
from tests.vorlage import frisch

PASSWORT = "Nur-ein-Test-2044"
T0 = datetime(2044, 3, 1, 8, 0, 0, tzinfo=timezone.utc)
SAMEN = (20271227, 4, 11)
GERAETE = "abcd"
TAGE = [date(2043, 12, 29) + timedelta(days=i) for i in range(8)]       # über den Jahreswechsel
SCHRITTE = 160
MAX_RUNDEN = 10


class Grundlage(unittest.TestCase):
    """Vier Geräte mit eigener Kennung, gemeinsamem Ziel und gemeinsamer, stellbarer Uhr (VERSATZ: so viel geht die Uhr eines Geräts vor oder nach)."""

    VERSATZ = {n: timedelta(0) for n in GERAETE}

    def setUp(self):
        """Senkt die Schlüsselrunden und legt a bis d an."""
        self.runden = sicherung.RUNDEN
        self.addCleanup(setattr, sicherung, "RUNDEN", self.runden)
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(konfig.zuruecksetzen)
        self.uhr = T0
        self.ziel = TestZiel("drive")
        self.ordner = {n: os.path.join(self.t.name, n) for n in GERAETE}
        self.db = {n: self.neu(n) for n in GERAETE}
        self.sicherungen = {}

    def neu(self, n: str):
        """Gerät n mit Passwort und gemeinsamer Uhr."""
        os.makedirs(self.ordner[n])
        db = frisch(os.path.join(self.ordner[n], "zeiterfassung.db"), n * 16)
        db.uhr = lambda: self.uhr + self.VERSATZ[n]
        sicherung.passwort_setzen(self.ordner[n], PASSWORT)
        return db

    def lauf(self, n: str) -> dict:
        """Ein Sync-Lauf von Gerät n."""
        return sync.synchronisieren(self.db[n], self.ordner[n], self.ziel, PASSWORT, self.uhr + self.VERSATZ[n])

    def inhalt(self, n: str) -> dict:
        """Alle Sätze (Wert, gelöscht, Fassung) eines Geräts: gleich heißt auch, dass jedes Gerät jede Änderung kennt."""
        return {k: (s["wert"], s["geloescht"], s["fassung"]) for k, s in self.db[n].saetze().items()}

    def aendern(self, z: random.Random, db) -> None:
        """Eine zufällige Eingabe auf einem Gerät."""
        wurf = z.random()
        if wurf < 0.55:
            db.tag_setzen(z.choice(TAGE), z.choice((0, 0, 240, 480)), z.choice((0, 0, 300)), z.choice(("", "", "urlaub", "krank")), z.choice(("", "x", "Notiz 😀")))
        elif wurf < 0.65:
            db.jahr_setzen(z.choice((2043, 2044)), z.choice((None, 28, 30)), [date(z.choice((2043, 2044)), 5, z.randint(1, 20)) for _ in range(z.randint(0, 2))])
        elif wurf < 0.75:
            von = date(2043, 1, 1) + timedelta(days=30 * z.randint(0, 20))
            db.abschnitt_speichern(Abschnitt(von, von + timedelta(days=20), z.choice((20.0, 30.0)), "normal", "Mo,Di,Mi"))
        elif wurf < 0.8 and db.abschnitte():
            db.abschnitt_loeschen(z.choice(db.abschnitte()).id)
        elif wurf < 0.9:
            db.meta_setzen("gleitzeit_start_min", z.randint(-90, 90))
        elif wurf < 0.95:
            db.konto_setzen(z.choice((2041, 2042)), z.choice((0, 3, 5)))
        else:
            self.einlesen(z, db)

    def einlesen(self, z: random.Random, db) -> None:
        """Import mehrerer Tage auf einmal (wie die Importwege) und zufällig das Wiederherstellen eines älteren eigenen Stands."""
        n = next(k for k in GERAETE if self.db[k] is db)
        if z.random() < 0.5 or n not in self.sicherungen:
            db.tage_setzen([(t, z.choice((0, 300)), 0, "", "Import") for t in z.sample(TAGE, 3)])
            self.sicherungen[n] = os.path.join(self.ordner[n], "alt.db")
            db._kopieren(db.pfad, self.sicherungen[n])
        else:
            db.wiederherstellen(self.sicherungen[n], os.path.join(self.ordner[n], "sicherung"), neuester_stand=True)
            sicherung.sync_neu_lesen(self.ordner[n])

    def entfernen(self, n: str, m: str) -> None:
        """Gerät n nimmt Gerät m aus dem Synchronisieren (dessen Datei im Ziel fällt weg, es schreibt später wieder)."""
        name = sicherung.sync_name(self.db[m].geraet)
        if name in self.ziel.dateien:
            sync.entfernen(self.ordner[n], [self.ziel], name, PASSWORT)

    def gleichziehen(self) -> int:
        """Alle Geräte reihum, Konflikte vom Gerät a entscheiden lassen, bis alle gleich sind. Liefert die Rundenzahl."""
        for runde in range(MAX_RUNDEN):
            for n in GERAETE:
                self.lauf(n)
            if not any(self.db[n].konflikte() for n in GERAETE) and len({repr(sorted(self.inhalt(n).items(), key=str)) for n in GERAETE}) == 1:
                return runde
            self.uhr += timedelta(minutes=1)
            sync.alle_entscheiden(self.db["a"], sync.HIER)
        return MAX_RUNDEN


class VierGeraete(Grundlage):
    """Zufallsläufe über Gerätewerte (Tage, Jahr, Abschnitte, Einstellungen, Konten, Import, Wiederherstellen)."""

    def test_zufall_alle_vier_gleich(self):
        """Zufällige Eingaben und Läufe in wechselnder Reihenfolge: am Ende derselbe Stand und keine offenen Konflikte."""
        for samen in SAMEN:
            with self.subTest(samen=samen):
                self.setUp()
                z = random.Random(samen)
                for _ in range(SCHRITTE):
                    self.uhr += timedelta(minutes=z.choice((0, 1, 1, 7, 600)))
                    n = z.choice(GERAETE)
                    wurf = z.random()
                    if wurf < 0.6:
                        self.aendern(z, self.db[n])
                    elif wurf < 0.63:
                        self.entfernen(n, z.choice([m for m in GERAETE if m != n]))
                    else:
                        self.lauf(n)
                self.assertLess(self.gleichziehen(), MAX_RUNDEN)
                for n in GERAETE[1:]:
                    self.assertEqual(self.inhalt(n), self.inhalt("a"), n)


class UhrenGehenFalsch(VierGeraete):
    """Dieselben Zufallsläufe, aber die Uhren gehen Stunden vor und nach (ein Gerät um einen Monat vor): Der Stand muss trotzdem überall gleich werden."""

    VERSATZ = {"a": timedelta(0), "b": timedelta(hours=5), "c": timedelta(hours=-7), "d": timedelta(days=30)}


class Nacheinander(Grundlage):
    """Eingaben ohne Gleichzeitigkeit."""

    def test_einzeln_nacheinander_gewinnt_die_letzte_eingabe(self):
        """Ohne Gleichzeitigkeit (nach jeder Eingabe alle synchronisieren) gilt überall die zuletzt gemachte Eingabe, nichts geht verloren und es gibt keinen Konflikt."""
        z = random.Random(SAMEN[0])
        for _ in range(40):
            self.uhr += timedelta(minutes=1)
            n = z.choice(GERAETE)
            tag = z.choice(TAGE)
            ho = z.choice((60, 240, 480))
            self.db[n].tag_setzen(tag, ho, 0, "", "")
            self.assertLess(self.gleichziehen(), MAX_RUNDEN)
            for m in GERAETE:
                self.assertEqual(self.db[m].konflikte(), {}, m)
                gefunden = next(t for t in self.db[m].tage(tag.year) if t.datum == tag)
                self.assertEqual(gefunden.ho, ho, m)


EINTRAEGE = ([{"art": "ho", "kommen": "08:00", "gehen": "10:30"}], [{"art": "ho", "kommen": "08:00", "gehen": "10:00"}, {"art": "dst", "kommen": "11:00", "gehen": "14:00"}],
             [{"art": "dst", "kommen": "22:30", "gehen": "23:59"}])
ARBEITSTAGE = [date(2044, 3, 7) + timedelta(days=i) for i in range(5)]          # Montag bis Freitag


class UeberDieRouten(Grundlage):
    """Drei Geräte wie im Alltag: Tag mit Einträgen speichern, leeren, Rückgängig, Papierkorb, dazwischen Synchronisieren in wechselnder Reihenfolge."""

    def alltag(self, z: random.Random, db) -> None:
        """Eine Eingabe über die Routen (Tag mit Einträgen oder geleert, Rückgängig, aus dem Papierkorb); abgelehnte Eingaben sind erlaubt."""
        wurf = z.random()
        try:
            if wurf < 0.5:
                routen_zeiten.tag_mit_rueckgaengig(db, {"datum": z.choice(ARBEITSTAGE).isoformat(), "eintraege": z.choice(EINTRAEGE), "notiz": z.choice(("", "Büro", "😀"))})
            elif wurf < 0.7:
                routen_zeiten.tag_mit_rueckgaengig(db, {"datum": z.choice(ARBEITSTAGE).isoformat()})
            elif wurf < 0.8 and db._rueckgaengig:
                rueckgaengig.anwenden(db, db._rueckgaengig["id"])
            elif wurf < 0.88 and papierkorb.liste(db):
                routen_zeiten.aus_papierkorb(db, z.choice(papierkorb.liste(db))["id"])
            elif wurf < 0.96:
                routen_zeiten.tage_import(db, {"tage": [{"datum": d.isoformat(), "ho": z.choice(("", "02:00")), "dst": z.choice(("", "01:30")), "art": "", "notiz": "Import"} for d in z.sample(ARBEITSTAGE, 3)]})
            else:
                routen_zeiten.tag_mit_rueckgaengig(db, {"datum": z.choice(ARBEITSTAGE).isoformat(), "ho": "04:00", "art": z.choice(("", "urlaub"))})
        except (Fehler, papierkorb.PapierkorbFehler, rueckgaengig.RueckgaengigFehler):
            pass

    def test_alltag_ueber_routen(self):
        """Am Ende haben alle Geräte denselben Stand, und jeder Tag mit Einträgen hat eine passende Liste."""
        for samen in SAMEN:
            with self.subTest(samen=samen):
                self.setUp()
                z = random.Random(samen)
                for _ in range(SCHRITTE):
                    self.uhr += timedelta(minutes=z.choice((1, 1, 7, 600)))
                    n = z.choice(GERAETE[:3])
                    if z.random() < 0.65:
                        self.alltag(z, self.db[n])
                    else:
                        self.lauf(n)
                self.assertLess(self.gleichziehen(), MAX_RUNDEN)
                for n in GERAETE[1:]:
                    self.assertEqual(self.inhalt(n), self.inhalt("a"), n)


if __name__ == "__main__":
    unittest.main()
