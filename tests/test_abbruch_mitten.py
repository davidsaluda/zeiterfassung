# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abbruch mitten im Schreiben (25.12.2026): Endet der Prozess nach irgendeinem Schritt (Android beendet die App, Stromausfall), muss der Bestand
nach dem Neustart entweder der alte oder der ganze neue sein. Jeder Test bricht nach jedem einzelnen Datenbank-Schritt einmal ab."""
import itertools
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, os.path.join(HIER, ".."))
from daten import db as db_modul  # noqa: E402
from daten import papierkorb, stempel  # noqa: E402
from daten.db import Db  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

TAG = date(2030, 3, 5)                       # ein Dienstag
JETZT = datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc)
EINTRAEGE = [{"art": "ho", "kommen": "08:00", "gehen": "10:00"}, {"art": "dst", "kommen": "11:00", "gehen": "14:00"}]


class Absturz(BaseException):
    """Ende des Prozesses: keine Fehlerbehandlung der App (except Exception) fängt ihn."""


def abbrechen_nach(schritt: int):
    """Zwei Kontexte (Transaktion, Kopie der Datei), zusammen zu benutzen: brechen nach dem Ende des Datenbank-Schritts Nummer „schritt“ ab (ab 0)."""
    zaehler, ende, kopieren = itertools.count(), db_modul._Ctx.__exit__, Db._kopieren

    def nach_transaktion(self, *args):
        """Die Transaktion wie sonst beenden, dann abbrechen, wenn sie an der Reihe ist."""
        ende(self, *args)
        if args[0] is None and next(zaehler) == schritt:
            raise Absturz

    def nach_kopie(self, von, nach):
        """Die Datei wie sonst kopieren, dann abbrechen, wenn sie an der Reihe ist."""
        kopieren(self, von, nach)
        if next(zaehler) == schritt:
            raise Absturz
    return mock.patch.multiple(db_modul._Ctx, __exit__=nach_transaktion), mock.patch.object(Db, "_kopieren", nach_kopie)


class AbbruchMitten(unittest.TestCase):
    """Papierkorb und Wiederherstellen überstehen das Ende des Prozesses nach jedem Schritt."""
    def setUp(self):
        """Ordner mit einer Datenbank, die vor jedem Abbruch frisch kopiert wird."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.vorlage = os.path.join(self.ordner, "vorlage.db")

    def oeffnen(self, pfad: str) -> Db:
        """Die Datenbank wie nach einem Start der App, mit fester Uhr."""
        db = frisch(pfad, "a" * 8)
        db.uhr = lambda: JETZT
        return db

    def abbrueche(self, aktion):
        """Führt aktion(db) mit Abbruch nach Schritt 0, 1, 2 … aus, bis sie durchläuft; liefert je Abbruch (Schritt, neu geöffnete Datenbank)."""
        for schritt in itertools.count():
            pfad = os.path.join(self.ordner, f"{schritt}.db")
            shutil.copyfile(self.vorlage, pfad)
            db = self.oeffnen(pfad)
            transaktion, kopie = abbrechen_nach(schritt)
            try:
                with transaktion, kopie:
                    aktion(db)
                self.assertGreater(schritt, 2, "die Aktion hat zu wenige Schritte, der Abbruch greift nicht")
                return
            except Absturz:
                yield schritt, self.oeffnen(pfad)

    def test_papierkorb_verliert_keine_eintraege(self):
        db = self.oeffnen(self.vorlage)
        routen_zeiten.tag_mit_rueckgaengig(db, {"datum": TAG.isoformat(), "eintraege": EINTRAEGE})
        tag = db.tage(TAG.year)[0]
        self.assertEqual((tag.ho, tag.dst), (120, 180))
        eintraege = stempel.eintraege(db, tag)
        routen_zeiten.tag_mit_rueckgaengig(db, {"datum": TAG.isoformat()})
        nr = papierkorb.liste(db)[0]["id"]
        for schritt, danach in self.abbrueche(lambda d: papierkorb.wiederherstellen(d, nr, JETZT)):
            with self.subTest(schritt=schritt):
                tage = danach.tage(TAG.year)
                if tage:                                   # zurück im Bestand: dann samt den Einträgen
                    self.assertEqual(stempel.eintraege(danach, tage[0]), eintraege)
                else:
                    self.assertEqual([e["eintraege"] for e in papierkorb.liste(danach)], [2])

    def test_papierkorb_setzt_das_attest_fuer_die_ganze_phase(self):
        """Der Kranktag liegt noch im Papierkorb, oder er ist zurück und alle Tage der Phase tragen sein Attest."""
        db, attest, folgetag = self.oeffnen(self.vorlage), TAG.isoformat(), date(2030, 3, 6)
        db.tag_setzen(TAG, 0, 0, "krank_attest", "", attest=attest)
        routen_zeiten.tag_mit_rueckgaengig(db, {"datum": TAG.isoformat()})
        db.tag_setzen(folgetag, 0, 0, "krank", "")
        nr = papierkorb.liste(db)[0]["id"]
        for schritt, danach in self.abbrueche(lambda d: routen_zeiten.aus_papierkorb(d, nr)):
            with self.subTest(schritt=schritt):
                stand = [(t.datum, t.attest) for t in danach.tage_alle()], len(papierkorb.liste(danach))
                self.assertIn(stand, (([(folgetag, "")], 1), ([(TAG, attest), (folgetag, attest)], 0)))

    def test_zeitraum_loeschen_verliert_keinen_tag(self):
        """Alle Tage stehen noch da, oder alle liegen im Papierkorb."""
        db, tage = self.oeffnen(self.vorlage), [TAG, date(2030, 3, 6)]
        for d in tage:
            db.tag_setzen(d, 0, 0, "urlaub", "")
        for schritt, danach in self.abbrueche(lambda d: routen_zeiten.zeitraum_loeschen(d, *tage, "urlaub")):
            with self.subTest(schritt=schritt):
                da, weg = [t.datum for t in danach.tage_alle()], sorted(date.fromisoformat(e["datum"]) for e in papierkorb.liste(danach))
                self.assertIn((da, weg), ((tage, []), ([], tage)))

    def test_fehler_in_der_aufnahme_nimmt_alles_zurueck(self):
        """Scheitert die Aktion nach einem Schreiben, gilt überall der alte Stand, auch im Zwischenspeicher; danach schreibt die Datenbank wieder."""
        db = self.oeffnen(self.vorlage)
        db.tag_setzen(TAG, 60, 0, "", "")
        with self.assertRaises(ValueError), db.aufnahme():
            db.tag_setzen(TAG, 120, 0, "", "")
            self.assertEqual(db.tage_alle()[0].ho, 120)
            raise ValueError
        self.assertEqual([[t.ho for t in d.tage_alle()] for d in (db, self.oeffnen(self.vorlage))], [[60], [60]])
        db.tag_setzen(TAG, 90, 0, "", "")
        self.assertEqual(self.oeffnen(self.vorlage).tage_alle()[0].ho, 90)

    def test_wiederherstellen_ganz_oder_gar_nicht(self):
        def stand(d: Db):
            """Alle Tage und die Fassungen aller Sätze (sie entscheiden beim Synchronisieren, welcher Stand gewinnt)."""
            return [(t.datum, t.ho) for t in d.tage_alle()], {k: s["fassung"] for k, s in d.saetze().items()}

        db = self.oeffnen(self.vorlage)
        db.tag_setzen(TAG, 60, 0, "", "")
        sicherung = os.path.join(self.ordner, "sicherung.db")
        shutil.copyfile(self.vorlage, sicherung)
        db.tag_setzen(TAG, 120, 0, "", "")
        db.tag_setzen(date(2030, 3, 6), 90, 0, "", "")
        alt = stand(db)

        def aktion(d: Db):
            """Wiederherstellen mit eingeschaltetem Synchronisieren."""
            d.wiederherstellen(sicherung, os.path.join(self.ordner, "davor"), neuester_stand=True)
        ganz = os.path.join(self.ordner, "ganz.db")
        shutil.copyfile(self.vorlage, ganz)
        fertig = self.oeffnen(ganz)
        aktion(fertig)
        neu = stand(fertig)
        self.assertEqual(neu[0], [(TAG, 60)])
        for schritt, danach in self.abbrueche(aktion):
            with self.subTest(schritt=schritt):
                self.assertIn(stand(danach), (alt, neu))


if __name__ == "__main__":
    unittest.main()
