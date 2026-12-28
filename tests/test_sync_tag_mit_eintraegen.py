# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tag und Einträge gehören beim Synchronisieren zusammen (25.12.2026): Steht der Tag im Konflikt, kommen auch die Einträge des anderen Geräts nicht
still dazu, sondern warten mit auf die Wahl. Sonst löschte eine Eingabe hier die Einträge des anderen Geräts überall, ohne zu fragen."""
import os
import sys
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, os.path.join(HIER, ".."))
from daten import konfig, stempel, sync  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

TAG = date(2030, 3, 5)                       # ein Dienstag
EINTRAEGE = [{"art": "ho", "kommen": "08:00", "gehen": "10:00"}, {"art": "dst", "kommen": "11:00", "gehen": "14:00"}]
LISTE = ("meta", stempel.EINTRAEGE_META.format(TAG.isoformat()))


def speichern(db, **werte) -> None:
    """PUT /api/tag wie die Oberfläche."""
    routen_zeiten.tag_mit_rueckgaengig(db, {"datum": TAG.isoformat(), **werte})


def tag(db):
    """Der gespeicherte Tag oder None."""
    return next(iter(db.tage(TAG.year)), None)


class TagMitEintraegen(unittest.TestCase):
    """Zwei Geräte: hier (a) nur eine Notiz, dort (b) derselbe Tag mit zwei Einträgen an zwei Orten."""
    def setUp(self):
        """Zwei leere Geräte, die denselben Tag verschieden eintragen; a holt danach den Stand von b."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.a, self.b = frisch(geraet="a" * 8), frisch(geraet="b" * 8)
        speichern(self.a, notiz="Termin")
        speichern(self.b, eintraege=EINTRAEGE)
        self.liste = stempel.eintraege(self.b, tag(self.b))
        self.assertEqual(len(self.liste), 2)
        sync.zusammenfuehren(self.a, self.b.saetze())

    def synchronisieren(self) -> None:
        """Beide Geräte holen den Stand des anderen, bis alles angekommen ist."""
        for _ in range(2):
            sync.zusammenfuehren(self.b, self.a.saetze())
            sync.zusammenfuehren(self.a, self.b.saetze())

    def test_eintraege_warten_mit_dem_tag(self):
        self.assertEqual(set(self.a.konflikte()), {("tag", TAG.isoformat()), LISTE})
        self.assertIsNone(self.a.meta_lesen(LISTE[1]))

    def test_eingabe_waehrend_des_konflikts_loescht_dort_nichts(self):
        speichern(self.a)                                  # der Tag wird hier geleert, der Konflikt ist noch offen
        self.synchronisieren()
        self.assertEqual(stempel.eintraege(self.b, tag(self.b)), self.liste)
        sync.entscheiden(self.b, "tag", TAG.isoformat(), sync.HIER)
        self.synchronisieren()
        for db in (self.a, self.b):
            self.assertEqual(stempel.eintraege(db, tag(db)), self.liste)
            self.assertEqual(db.konflikte(), {})

    def test_wahl_gilt_fuer_tag_und_eintraege(self):
        for wahl, zahl in ((sync.HIER, 0), (sync.DORT, 2)):
            with self.subTest(wahl=wahl):
                self.setUp()
                sync.entscheiden(self.a, "tag", TAG.isoformat(), wahl)
                self.synchronisieren()
                for db in (self.a, self.b):
                    self.assertEqual(db.konflikte(), {})
                    self.assertEqual(len(stempel.eintraege(db, tag(db))), zahl)
                    self.assertEqual(db.meta_lesen(LISTE[1]) is None, zahl == 0)

    def aeltere_liste(self) -> None:
        """a übernimmt den Tag von b; danach trägt a eine Notiz ein, und b ändert die Einträge: b kennt die Liste von a und hat eine neuere."""
        sync.entscheiden(self.a, "tag", TAG.isoformat(), sync.DORT)
        self.synchronisieren()
        t = tag(self.a)
        self.a.tag_setzen(TAG, t.ho, t.dst, t.art, "Termin", kommen=t.kommen, gehen=t.gehen, pause=t.pause)
        speichern(self.b, eintraege=[{"art": "dst", "kommen": "09:00", "gehen": "10:00"}, {"art": "ho", "kommen": "12:00", "gehen": "16:00"}])
        sync.zusammenfuehren(self.b, self.a.saetze())

    def test_aeltere_eintraege_warten_bis_der_tag_entschieden_ist(self):
        """Auch die ältere Liste gehört zum Tag des anderen Geräts; ein weiterer Lauf mit einem dritten Gerät nimmt sie nicht weg."""
        self.aeltere_liste()
        self.assertEqual(set(self.b.konflikte()), {("tag", TAG.isoformat()), LISTE})
        c = frisch(geraet="c" * 8)
        c.tag_setzen(date(2030, 3, 6), 60, 0, "", "")
        sync.zusammenfuehren(self.b, c.saetze())
        self.assertEqual(set(self.b.konflikte()), {("tag", TAG.isoformat()), LISTE})
        sync.entscheiden(self.b, "tag", TAG.isoformat(), sync.DORT)
        self.synchronisieren()
        for db in (self.a, self.b):
            self.assertEqual((tag(db).notiz, stempel.eintraege(db, tag(db)), db.konflikte()), ("Termin", self.liste, {}))

    def test_wahl_auf_dem_anderen_geraet_raeumt_beide_konflikte(self):
        self.aeltere_liste()
        sync.zusammenfuehren(self.a, self.b.saetze())
        sync.entscheiden(self.a, "tag", TAG.isoformat(), sync.HIER)
        self.synchronisieren()
        for db in (self.a, self.b):
            self.assertEqual((tag(db).notiz, stempel.eintraege(db, tag(db)), db.konflikte()), ("Termin", self.liste, {}))

    def test_neuer_konflikt_am_tag_verwirft_die_alte_liste(self):
        """Ein drittes Gerät mit denselben Einträgen wie b, aber eigener Notiz: Der gemerkte Tag ist jetzt seiner, die Liste von a gehört nicht dazu."""
        self.aeltere_liste()
        c = frisch(geraet="c" * 8)
        sync.zusammenfuehren(c, self.b.saetze())
        t = tag(self.b)
        c.tag_setzen(TAG, t.ho, t.dst, t.art, "von c", kommen=t.kommen, gehen=t.gehen, pause=t.pause)
        self.b.tag_setzen(TAG, t.ho, t.dst, t.art, "von b", kommen=t.kommen, gehen=t.gehen, pause=t.pause)
        neu = stempel.eintraege(self.b, t)
        sync.zusammenfuehren(self.b, c.saetze())
        self.assertEqual(set(self.b.konflikte()), {("tag", TAG.isoformat())})
        sync.entscheiden(self.b, "tag", TAG.isoformat(), sync.DORT)
        self.assertEqual((tag(self.b).notiz, stempel.eintraege(self.b, tag(self.b))), ("von c", neu))

    def test_ohne_konflikt_kommen_beide(self):
        c = frisch(geraet="c" * 8)
        sync.zusammenfuehren(c, self.b.saetze())
        self.assertEqual(c.konflikte(), {})
        self.assertEqual(stempel.eintraege(c, tag(c)), self.liste)


if __name__ == "__main__":
    unittest.main()
