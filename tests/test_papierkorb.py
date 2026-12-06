# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Papierkorb für Tage (A7, 25.11.2026): Ein geleerter Tag oder ein gelöschter Eintrag kommt 30 Tage in den Papierkorb und lässt sich
wiederherstellen, solange der Tag inzwischen nicht neu belegt ist. Der Papierkorb bleibt auf dem Gerät (nicht in der Synchronisierung, nicht aus einer Sicherung)."""
import contextlib
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import konfig, papierkorb, rueckgaengig, stempel  # noqa: E402
from daten.db import Db  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

TAG = date(2030, 3, 5)                       # ein Dienstag
JETZT = datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc)


def speichern(db, **werte) -> dict:
    """PUT /api/tag wie die Oberfläche (mit Papierkorb und Rückgängig)."""
    return routen_zeiten.tag_mit_rueckgaengig(db, {"datum": TAG.isoformat(), **werte})


def tag(db, d: date = TAG):
    """Der gespeicherte Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


class Ablegen(unittest.TestCase):
    """Prüft das Ablegen geleerter Tage im Papierkorb, das Zurückholen und das Entfernen nach 30 Tagen."""
    def setUp(self):
        """Legt eine frische Testdatenbank mit fester Uhr an."""
        self.db = frisch()
        self.db.uhr = lambda: JETZT

    def test_geleerter_tag_kommt_in_den_papierkorb_und_zurueck(self):
        for d in (TAG, date(2030, 12, 31), date(2028, 2, 29), date(2031, 1, 1)):       # auch Jahreswechsel und Schalttag
            with self.subTest(d=d):
                routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat(), "ho": "6:00", "dst": "1:30", "notiz": "Akte"})
                routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat()})
                self.assertIsNone(tag(self.db, d))
                eintrag = next(e for e in papierkorb.liste(self.db) if e["datum"] == d.isoformat())
                self.assertEqual((eintrag["ho"], eintrag["dst"], eintrag["notiz"]), (360, 90, "Akte"))
                self.assertEqual(papierkorb.wiederherstellen(self.db, eintrag["id"]), {"ok": True, "datum": d.isoformat()})
                t = tag(self.db, d)
                self.assertEqual((t.ho, t.dst, t.notiz), (360, 90, "Akte"))
                self.assertFalse(any(e["datum"] == d.isoformat() for e in papierkorb.liste(self.db)))

    def test_aendern_ohne_entfernen_legt_nichts_ab(self):
        speichern(self.db, ho="6:00")
        speichern(self.db, ho="7:00")
        speichern(self.db, ho="0:00", art="urlaub")
        self.assertEqual(papierkorb.liste(self.db), [])

    def test_leerer_tag_geleert_legt_nichts_ab(self):
        speichern(self.db)
        self.assertEqual(papierkorb.liste(self.db), [])

    def test_geloeschter_eintrag_kommt_mit_allen_eintraegen_zurueck(self):
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 7, 0))
        stempel.stop(self.db, datetime(2030, 3, 5, 9, 0))
        stempel.start(self.db, "dst", datetime(2030, 3, 5, 10, 0))
        stempel.stop(self.db, datetime(2030, 3, 5, 12, 0))
        self.assertEqual(len(stempel.eintraege(self.db, tag(self.db))), 2)
        speichern(self.db, eintraege=[{"art": "ho", "kommen": "7:00", "gehen": "9:00", "pause": "0:00"}])
        self.assertEqual(len(stempel.eintraege(self.db, tag(self.db))), 1)
        [eintrag] = papierkorb.liste(self.db)
        self.assertEqual(eintrag["eintraege"], 2)
        papierkorb.wiederherstellen(self.db, eintrag["id"])
        t = tag(self.db)
        self.assertEqual((t.ho, t.dst, t.kommen, t.gehen), (120, 120, 420, 720))
        self.assertEqual(len(stempel.eintraege(self.db, t)), 2)

    def test_mitternacht_bleibt_erhalten(self):
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})   # Nachtarbeit ohne Regelarbeitszeit (sonst Kappzeit nach 20:00); über Mitternacht nur mit der Regel (ab Werk aus)
        self.addCleanup(konfig.zuruecksetzen)
        speichern(self.db, eintraege=[{"art": "dst", "kommen": "22:00", "gehen": "26:00", "pause": "0:00"}])
        speichern(self.db)
        [eintrag] = papierkorb.liste(self.db)
        papierkorb.wiederherstellen(self.db, eintrag["id"])
        self.assertEqual((tag(self.db).kommen, tag(self.db).gehen), (1320, 1560))

    def test_neu_belegter_tag_wird_nicht_ueberschrieben(self):
        speichern(self.db, ho="6:00")
        speichern(self.db)
        speichern(self.db, dst="2:00")
        [eintrag] = papierkorb.liste(self.db)
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, eintrag["id"])
        self.assertEqual(f.exception.status, 409)
        self.assertEqual((tag(self.db).ho, tag(self.db).dst), (0, 120))
        self.assertEqual(len(papierkorb.liste(self.db)), 1)                       # bleibt liegen, bis die Person den Tag wieder frei macht

    def test_nach_30_tagen_weg(self):
        speichern(self.db, ho="6:00")
        speichern(self.db)
        [eintrag] = papierkorb.liste(self.db, JETZT + timedelta(days=30) - timedelta(seconds=1))
        self.assertEqual(papierkorb.liste(self.db, JETZT + timedelta(days=30, seconds=1)), [])
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, eintrag["id"], JETZT + timedelta(days=30, seconds=1))   # Lesen löscht nicht mehr, erst das Schreiben
        self.assertEqual(f.exception.status, 404)

    def test_sicherungen_ohne_abgelaufene_eintraege(self):
        """Download (sicherung_bytes) und Nachtsicherung (sicherung) räumen vorher auf: ein abgelaufener Eintrag steht in keiner Sicherung."""
        speichern(self.db, ho="6:00")
        speichern(self.db)
        self.db.uhr = lambda: JETZT + timedelta(days=30, seconds=1)
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        pfad = os.path.join(ordner, "download.db")
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        for datei in (pfad, self.db.sicherung(os.path.join(ordner, "nacht"))):
            with self.subTest(datei=datei), contextlib.closing(sqlite3.connect(datei)) as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM papierkorb").fetchone()[0], 0)

    def test_sicherung_behaelt_frische_eintraege(self):
        """Gegenprobe: ein Eintrag innerhalb der 30 Tage bleibt in der Sicherung."""
        speichern(self.db, ho="6:00")
        speichern(self.db)
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        with contextlib.closing(sqlite3.connect(self.db.sicherung(ordner))) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM papierkorb").fetchone()[0], 1)

    def test_rueckgaengig_raeumt_den_papierkorb(self):
        speichern(self.db, ho="6:00")
        r = speichern(self.db)
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(papierkorb.liste(self.db), [])
        with self.db._c() as c:                                              # gelöscht, nicht nur ausgeblendet: sonst käme er nach der nächsten Änderung wieder
            self.assertEqual(c.execute("SELECT COUNT(*) FROM papierkorb").fetchone()[0], 0)
        self.assertEqual(tag(self.db).ho, 360)

    def test_hoechstens_max_eintraege(self):
        alt = papierkorb.MAX
        papierkorb.MAX = 2
        self.addCleanup(setattr, papierkorb, "MAX", alt)
        for d in (date(2030, 3, 4), date(2030, 3, 5), date(2030, 3, 6)):
            routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat(), "ho": "1:00"})
            routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat()})
        self.assertEqual(sorted(e["datum"] for e in papierkorb.liste(self.db)), ["2030-03-05", "2030-03-06"])

    def test_ungueltige_nummer(self):
        for nr in (None, "1", 1.5, True, -1, 0, 10 ** 30, [1], {"a": 1}):
            with self.subTest(nr=nr):
                with self.assertRaises(papierkorb.PapierkorbFehler) as f:
                    papierkorb.wiederherstellen(self.db, nr)
                self.assertEqual(f.exception.status, 400)
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, 999)
        self.assertEqual(f.exception.status, 404)


class Zaehlregeln(unittest.TestCase):
    """Wiederherstellen prüft die Zählregeln wie das Speichern (Jahreslimits); bei einem Verstoß 400 und nichts ändert sich."""

    def setUp(self):
        """Legt eine frische Testdatenbank mit fester Uhr an."""
        self.db = frisch()
        self.db.uhr = lambda: JETZT
        self.addCleanup(konfig.zuruecksetzen)

    def _abgelehnt(self, d: date, text: str):
        """Wiederherstellen von d scheitert mit 400 und text; der Tag bleibt leer, der Eintrag im Papierkorb."""
        nr = next(e["id"] for e in papierkorb.liste(self.db) if e["datum"] == d.isoformat())
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, nr)
        self.assertEqual(f.exception.status, 400)
        self.assertIn(text, str(f.exception))
        self.assertIsNone(tag(self.db, d))
        self.assertTrue(any(e["id"] == nr for e in papierkorb.liste(self.db)))

    def test_gleittage_grenze(self):
        konfig.setzen({"gleittage_max": 1})
        speichern(self.db, art="gleittag")
        speichern(self.db)
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": "2030-03-06", "art": "gleittag"})
        self._abgelehnt(TAG, "Höchstens 1")

    def test_einziger_gleittag_kommt_zurueck(self):
        konfig.setzen({"gleittage_max": 1})
        speichern(self.db, art="gleittag")
        speichern(self.db)
        papierkorb.wiederherstellen(self.db, papierkorb.liste(self.db)[0]["id"])
        self.assertEqual(tag(self.db).art, "gleittag")

    def test_kind_krank_grenze(self):
        konfig.setzen({"kind_krank_dienst": "eigen", "kind_krank_max": 1})
        speichern(self.db, art="kind_krank")
        speichern(self.db)
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": "2030-03-06", "art": "kind_krank"})
        self._abgelehnt(TAG, "2030")

    def test_angespartes_konto_ohne_freien_tag(self):
        self.db.konto_setzen(2029, 1)
        speichern(self.db, art="angespart", konto=2029)
        speichern(self.db)
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": "2030-03-06", "art": "angespart", "konto": 2029})
        self._abgelehnt(TAG, "Konto 2029")


class NurAufDiesemGeraet(unittest.TestCase):
    """Prüft, dass der Papierkorb nur auf diesem Gerät liegt und weder synchronisiert noch mit einer Sicherung eingespielt wird."""
    def setUp(self):
        """Legt eine frische Testdatenbank an und speichert einen Tag zweimal (erst mit 6 Stunden Homeoffice, dann leer)."""
        self.db = frisch()
        speichern(self.db, ho="6:00")
        speichern(self.db)

    def test_nicht_in_der_synchronisierung(self):
        self.assertFalse(any("papierkorb" in str(k) for k in self.db.saetze()))

    def test_eingespielte_sicherung_bringt_keinen_papierkorb_mit(self):
        ordner = tempfile.mkdtemp()
        quelle = os.path.join(ordner, "quelle.db")
        with open(quelle, "wb") as f:
            f.write(self.db.sicherung_bytes())
        ziel = frisch()
        ziel.wiederherstellen(quelle, os.path.join(ordner, "sicherung"))
        self.assertEqual(papierkorb.liste(ziel), [])


class Umstellung(unittest.TestCase):
    """Prüft, dass eine alte Datenbank den Papierkorb bekommt und vorher gesichert wird."""
    def test_alte_datenbank_bekommt_papierkorb_und_wird_vorher_gesichert(self):
        ordner = tempfile.mkdtemp()
        pfad = os.path.join(ordner, "alt.db")
        Db(pfad).tag_setzen(TAG, 480, 0, "", "alt")
        con = sqlite3.connect(pfad)
        con.execute("DROP TABLE papierkorb")
        con.commit()
        con.close()
        db = Db(pfad)
        self.assertTrue(any(n.startswith("vor-umstellung-") for n in os.listdir(os.path.join(ordner, "sicherung"))))
        self.assertEqual(tag(db).notiz, "alt")
        speichern(db)
        self.assertEqual(len(papierkorb.liste(db)), 1)


class Nacharbeit(unittest.TestCase):
    """Zusammenführen release-2511: Aufräumen liest je Jahr einmal, Zeitraum löschen legt ab, Kranktage holen das Attest der Phase mit zurück."""

    def setUp(self):
        """Legt eine frische Testdatenbank mit fester Uhr an."""
        self.db = frisch()
        self.db.uhr = lambda: JETZT

    def test_aufraeumen_laedt_tage_je_jahr_nur_einmal(self):
        for d in (date(2030, 3, 2), date(2030, 3, 3), date(2030, 3, 4), date(2031, 1, 1), date(2031, 1, 2)):
            routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat(), "ho": "1:00"})
            routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat()})
        geladen = []
        original = self.db.tage
        self.db.tage = lambda jahr: geladen.append(jahr) or original(jahr)
        self.assertEqual(len(papierkorb.liste(self.db)), 5)
        self.assertEqual(sorted(geladen), [2030, 2031])

    def test_zeitraum_loeschen_legt_geleerte_tage_ab(self):
        routen_zeiten.planen(self.db, "urlaub", {"neu": ["2030-03-04", "2030-03-05"], "uebersprungen": []})
        r = routen_zeiten.zeitraum_loeschen(self.db, date(2030, 3, 4), date(2030, 3, 5), "urlaub")
        self.assertEqual(r["geloescht"], 2)
        eintraege = papierkorb.liste(self.db)
        self.assertEqual(sorted(e["datum"] for e in eintraege), ["2030-03-04", "2030-03-05"])
        for e in eintraege:
            papierkorb.wiederherstellen(self.db, e["id"])
        self.assertEqual([tag(self.db, d).art for d in (date(2030, 3, 4), date(2030, 3, 5))], ["urlaub", "urlaub"])

    def test_zeitraum_loeschen_legt_auch_die_art_eines_tages_mit_notiz_ab(self):
        """Ein Tag mit Notiz bleibt beim Löschen des Zeitraums ohne Art stehen; die Art war bisher nur per Rückgängig zurückzuholen.
        Jetzt liegt auch sein alter Stand im Papierkorb: Wiederherstellen setzt die Art zurück, die Notiz bleibt."""
        routen_zeiten.planen(self.db, "urlaub", {"neu": ["2030-03-04"], "uebersprungen": []})
        speichern(self.db, art="urlaub", notiz="Ostsee")
        r = routen_zeiten.zeitraum_loeschen(self.db, date(2030, 3, 4), date(2030, 3, 5), "urlaub")
        self.assertEqual(r["geloescht"], 2)
        t = tag(self.db)
        self.assertEqual((t.art, t.notiz), ("", "Ostsee"))
        eintraege = {e["datum"]: e for e in papierkorb.liste(self.db)}
        self.assertEqual(sorted(eintraege), ["2030-03-04", "2030-03-05"])
        self.assertEqual((eintraege["2030-03-05"]["art"], eintraege["2030-03-05"]["notiz"]), ("urlaub", "Ostsee"))
        papierkorb.wiederherstellen(self.db, eintraege["2030-03-05"]["id"])
        t = tag(self.db)
        self.assertEqual((t.art, t.notiz), ("urlaub", "Ostsee"))

    def test_tag_mit_notiz_per_put_ohne_art_bleibt_wie_bisher(self):
        """Nur das Löschen eines Zeitraums legt die verlorene Art ab; wer am Tag selbst die Art wegnimmt und die Notiz behält, ändert den Tag (wie bisher)."""
        speichern(self.db, art="urlaub", notiz="Ostsee")
        speichern(self.db, notiz="Ostsee")
        self.assertEqual(papierkorb.liste(self.db), [])

    def test_krank_mit_attest_holt_das_attest_der_phase_zurueck(self):
        for d in ("2030-03-04", "2030-03-05"):
            routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d, "art": "krank"})
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": "2030-03-05", "art": "krank", "attest": "2030-03-04"})
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": "2030-03-05"})
        routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": "2030-03-06", "art": "krank"})     # später nachgetragen, ohne Attest
        self.assertEqual(tag(self.db, date(2030, 3, 6)).attest, "")
        [eintrag] = papierkorb.liste(self.db)
        routen_zeiten.aus_papierkorb(self.db, eintrag["id"])
        for d in (date(2030, 3, 4), date(2030, 3, 5), date(2030, 3, 6)):
            t = tag(self.db, d)
            self.assertEqual((t.art, t.attest), ("krank_attest", "2030-03-04"), d)


class PapierkorbAufDemHandy(unittest.TestCase):
    """Prüft, dass die Zeilen des Papierkorbs auf dem Handy ohne eigene Einrückung stehen."""
    def test_zeilen_ohne_eigene_einrueckung(self):
        """Handy: Die Karte rückt ihre Liste schon um 16 px ein; die Zeilen des Papierkorbs stehen bündig mit Überschrift und Text."""
        with open(os.path.join(HIER, "..", "app", "web", "seiten", "sicherung.css"), encoding="utf-8") as f:
            css = f.read().replace(" ", "")
        self.assertIn("body[data-design=handy]#papierkorb-liste.zeile{padding-left:0;padding-right:0}", css)


if __name__ == "__main__":
    unittest.main()
