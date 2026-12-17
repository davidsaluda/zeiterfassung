# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests 16.12.2026 (Notfall, Entscheidung des Entwicklers): Die laufende Stempeluhr wandert beim Synchronisieren auf alle Geräte.

Schnittstelle: Meta-Satz „stempel_laufend“ (JSON {art, start} oder leer = keine Uhr), Sync-Format 13. Konfliktregel: Laufen auf zwei Geräten
vor dem Synchronisieren je eine Uhr, gilt das frühere Kommen; die andere steht mit Uhrzeit unter „Daten prüfen“ und „Zu tun“. Ein Stopp, der neuer
ist als der Start der eigenen Uhr, beendet sie. Geschrieben ohne Kenntnis der Umsetzung: geprüft wird nur, was die Geräte danach zeigen.
Zwei Geräte mit eigenem Ordner und eigener Kennung, nur erfundene Tage, das Passwort gilt nur hier."""
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from unittest import mock
from datetime import date, datetime, timedelta, timezone

from daten import demo, konfig, sicherung, stempel, sync
from daten.db import Db
from kern import eintraege_pruefen, zutun
from kern.regeln import Abschnitt
from tests.speicherziel import TestZiel
from tests.vorlage import frisch

PASSWORT = "Sync-Test-2030"
SATZ = ("meta", "stempel_laufend")
TAG = date(2030, 3, 5)                                   # ein Dienstag
SILVESTER = date(2030, 12, 31)
SCHALTTAG = date(2032, 2, 29)
WEIHNACHTEN = date(2030, 12, 25)                         # bundesweiter Feiertag
KAPPZEIT_AB_STUNDE = 20                                  # Ende der Regelarbeitszeit ab Werk


def wand(stunde: int, minute: int = 0, tag: date = TAG, sekunde: int = 0) -> datetime:
    """Wanduhrzeit ohne Versatz, wie die Stempeluhr sie bekommt."""
    return datetime.combine(tag, datetime.min.time()).replace(hour=stunde, minute=minute, second=sekunde)


def stellen(db, jetzt: datetime):
    """Die Uhr der Datenbank (Zeit der Sync-Sätze) zeigt jetzt, in Weltzeit wie im Betrieb."""
    db.uhr = lambda: jetzt.astimezone(timezone.utc)
    return db


def einspielen(von, nach) -> dict:
    """Synchronisieren in eine Richtung: die Datei von „von“ wie aus der Ablage lesen und bei „nach“ einspielen."""
    return sync.zusammenfuehren(nach, sync.paket_lesen(sync.paket(von)))


def tag_von(db, d: date):
    """Der gespeicherte Tag d oder None."""
    return next((t for t in db.tage(d.year) if t.datum == d), None)


def uhr(db):
    """(Ort, Beginn) der laufenden Uhr oder None."""
    s = db.stempel_lesen()
    return (s["art"], s["start"]) if s else None


def texte(db, jetzt: datetime) -> list:
    """Alle Texte aus „Daten prüfen“ und „Zu tun“."""
    return [f["text"] for f in eintraege_pruefen.funde(db)] + [e["text"] for e in zutun.eintraege(db, jetzt, {})]


class ZweiGeraete(unittest.TestCase):
    """Geräte a und b mit eigenem Datenordner und eigener Kennung (sonst sagt der Vergleich der Fassungen nichts)."""

    def setUp(self):
        """Senkt die Schlüsselrunden und legt beide Geräte an."""
        self.runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.TemporaryDirectory()
        self.oa, self.ob = (os.path.join(self.t.name, n) for n in "ab")
        self.a, self.b = (self.geraet(o) for o in (self.oa, self.ob))
        self.assertNotEqual(self.a.geraet, self.b.geraet)

    def tearDown(self):
        """Stellt die Schlüsselrunden wieder her und räumt auf."""
        sicherung.RUNDEN = self.runden
        konfig.zuruecksetzen()
        self.t.cleanup()

    def geraet(self, ordner: str):
        """Legt ein Gerät mit Passwort an und liefert seine Datenbank."""
        os.makedirs(ordner)
        db = frisch(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, PASSWORT)
        return db

    def kommen(self, db, jetzt: datetime, art: str = "ho", beginn: str = ""):
        """Kommen auf dem Gerät db um jetzt (Satz-Zeit = jetzt)."""
        return stempel.start(stellen(db, jetzt), art, jetzt, beginn)

    def gehen(self, db, jetzt: datetime, **kw):
        """Gehen auf dem Gerät db um jetzt."""
        return stempel.stop(stellen(db, jetzt), jetzt, **kw)


class Format13(unittest.TestCase):
    """Sync-Format 13 trägt die laufende Uhr."""

    def test_satz_ist_ein_sync_schluessel(self):
        from daten.db import SYNC_META
        self.assertTrue(SYNC_META.fullmatch("stempel_laufend"))


class UhrWandert(ZweiGeraete):
    """Kommen, Gehen, Verwerfen, Beginn korrigieren und Pause erscheinen auf dem anderen Gerät."""

    def test_kommen_erscheint_mit_ort_und_beginn(self):
        self.kommen(self.a, wand(8, 0, sekunde=41), "dst")
        einspielen(self.a, stellen(self.b, wand(8, 5)))
        self.assertEqual(uhr(self.b), ("dst", wand(8, 0)))

    def test_paket_traegt_den_satz(self):
        self.kommen(self.a, wand(8))
        self.assertIn(SATZ, sync.paket_lesen(sync.paket(self.a)))

    def test_gehen_beendet_die_uhr_ueberall_und_bringt_den_tag(self):
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(8, 5)))
        self.assertIsNotNone(uhr(self.b))                 # erst muss die Uhr dort sein, sonst sagt „keine Uhr“ nichts
        self.gehen(self.a, wand(12))
        einspielen(self.a, stellen(self.b, wand(12, 5)))
        self.assertIsNone(uhr(self.b))
        self.assertEqual(tag_von(self.b, TAG).ho, tag_von(self.a, TAG).ho)
        self.assertEqual(stempel.eintraege(self.b, tag_von(self.b, TAG)), stempel.eintraege(self.a, tag_von(self.a, TAG)))

    def test_gehen_auf_b_beendet_die_uhr_auf_a(self):
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(8, 5)))
        self.assertIsNotNone(uhr(self.b))
        self.gehen(self.b, wand(11))
        einspielen(self.b, stellen(self.a, wand(11, 5)))
        self.assertEqual((uhr(self.a), tag_von(self.a, TAG).ho), (None, 180))

    def test_verwerfen_beendet_die_uhr_ohne_tag(self):
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(8, 5)))
        self.assertIsNotNone(uhr(self.b))
        stempel.verwerfen(stellen(self.a, wand(9)), wand(9))
        einspielen(self.a, stellen(self.b, wand(9, 5)))
        self.assertEqual((uhr(self.b), tag_von(self.b, TAG)), (None, None))

    def test_beginn_korrigieren_wandert(self):
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(8, 5)))
        stempel.beginn_korrigieren(stellen(self.a, wand(8, 20)), wand(8, 20), "07:45")
        einspielen(self.a, stellen(self.b, wand(8, 25)))
        self.assertEqual(uhr(self.b), ("ho", wand(7, 45)))

    def test_null_minuten_beendet_die_uhr_ohne_tag(self):
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(8, 0, sekunde=20)))
        self.assertIsNotNone(uhr(self.b))
        r = self.gehen(self.a, wand(8, 0, sekunde=50))
        self.assertTrue(r["leer"])
        einspielen(self.a, stellen(self.b, wand(8, 1)))
        self.assertEqual((uhr(self.b), tag_von(self.b, TAG)), (None, None))

    def test_pause_merker_wandert(self):
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(8, 5)))
        self.gehen(self.a, wand(12), als_pause=True)
        einspielen(self.a, stellen(self.b, wand(12, 5)))
        pause_a = stempel.status(self.a, wand(12, 5)).get("pause")
        self.assertIsNotNone(pause_a)
        self.assertEqual(stempel.status(self.b, wand(12, 5)).get("pause"), pause_a)

    def test_weiter_auf_b_erscheint_auf_a(self):
        self.kommen(self.a, wand(8))
        self.gehen(self.a, wand(12), als_pause=True)
        einspielen(self.a, stellen(self.b, wand(12, 5)))
        self.kommen(self.b, wand(12, 30))
        einspielen(self.b, stellen(self.a, wand(12, 35)))
        self.assertEqual(uhr(self.a), ("ho", wand(12, 30)))
        self.assertNotIn("pause", stempel.status(self.a, wand(12, 35)))

    def test_stabil_nach_hin_und_her(self):
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(8, 5)))
        einspielen(self.b, self.a)
        einspielen(self.a, self.b)
        self.assertEqual((einspielen(self.a, self.b)["uebernommen"], einspielen(self.b, self.a)["uebernommen"]), (0, 0))
        self.assertEqual(sync.konfliktliste(self.a) + sync.konfliktliste(self.b), [])


class Konfliktregel(ZweiGeraete):
    """Zwei Uhren vor dem Synchronisieren: das frühere Kommen gilt (nicht der frühere Klick), die andere wird mit Uhrzeit gemeldet."""

    def beide(self):
        """b kommt um 08:00, a erst um 08:10, trägt aber 07:30 als Beginn ein."""
        self.kommen(self.b, wand(8), "dst")
        self.kommen(self.a, wand(8, 10), "ho", "07:30")

    def test_frueheres_kommen_gilt_a_nach_b_zuerst(self):
        self.beide()
        einspielen(self.a, stellen(self.b, wand(8, 15)))
        einspielen(self.b, stellen(self.a, wand(8, 15)))
        self.assertEqual((uhr(self.a), uhr(self.b)), (("ho", wand(7, 30)), ("ho", wand(7, 30))))

    def test_frueheres_kommen_gilt_b_nach_a_zuerst(self):
        self.beide()
        einspielen(self.b, stellen(self.a, wand(8, 15)))
        einspielen(self.a, stellen(self.b, wand(8, 15)))
        self.assertEqual((uhr(self.a), uhr(self.b)), (("ho", wand(7, 30)), ("ho", wand(7, 30))))

    def test_kein_offener_konflikt_zum_entscheiden(self):
        self.beide()
        einspielen(self.a, stellen(self.b, wand(8, 15)))
        self.assertNotIn(SATZ, self.b.konflikte())

    def test_verdraengte_uhr_wird_mit_uhrzeit_gemeldet(self):
        self.beide()
        einspielen(self.a, stellen(self.b, wand(8, 15)))
        self.assertTrue(any("08:00" in t for t in texte(self.b, wand(8, 15))), texte(self.b, wand(8, 15)))


class StoppGegenStart(ZweiGeraete):
    """Ein Stopp beendet die eigene Uhr nur, wenn er neuer ist als ihr Start und dieselbe Uhr meint (Kennung); fehlt der Satz, ist das kein Stopp."""

    def test_aelterer_stopp_laesst_die_eigene_uhr_laufen(self):
        self.kommen(self.a, wand(8))
        self.gehen(self.a, wand(9))
        self.kommen(self.b, wand(10))
        einspielen(self.a, stellen(self.b, wand(10, 5)))
        self.assertEqual(uhr(self.b), ("ho", wand(10)))
        self.assertEqual(tag_von(self.b, TAG).ho, 60)
        einspielen(self.b, stellen(self.a, wand(10, 10)))
        self.assertEqual(uhr(self.a), ("ho", wand(10)))

    def test_neuerer_stopp_einer_anderen_uhr_laesst_die_eigene_laufen(self):
        self.kommen(self.b, wand(8, 30))
        self.kommen(self.a, wand(8))
        self.gehen(self.a, wand(12))
        einspielen(self.a, stellen(self.b, wand(12, 5)))
        self.assertEqual(uhr(self.b), ("ho", wand(8, 30)))

    def test_datei_ohne_satz_beendet_keine_uhr(self):
        """Wächter: Format 12 ohne den Satz bleibt gültig und ist kein Stopp."""
        self.a.tag_setzen(date(2030, 3, 4), 480, 0, "", "")
        d = json.loads(sync.paket(self.a))
        d["format"] = 12
        d["saetze"] = [s for s in d["saetze"] if (s["art"], s["schluessel"]) != SATZ]
        self.kommen(self.b, wand(8))
        sync.zusammenfuehren(stellen(self.b, wand(8, 5)), sync.paket_lesen(json.dumps(d).encode()))
        self.assertEqual(uhr(self.b), ("ho", wand(8)))
        self.assertEqual(tag_von(self.b, date(2030, 3, 4)).ho, 480)


class Ueberschneidung(ZweiGeraete):
    """Die übernommene Uhr schneidet gebuchte Zeit: übernehmen und als „laufende-uhr“ melden (README „Alle Wege“)."""

    def test_uebernehmen_und_melden(self):
        stellen(self.b, wand(7)).tag_setzen(TAG, 60, 0, "", "", 0, "", 0, 8 * 60 + 30, 9 * 60 + 30, 0)
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(10)))
        self.assertEqual(uhr(self.b), ("ho", wand(8)))
        ids = [f["id"] for f in eintraege_pruefen.funde(self.b)] + [e["id"] for e in zutun.eintraege(self.b, wand(10), {})]
        self.assertEqual(ids.count(stempel.LAUFENDE_UHR_ID), 2)


class Grenzfaelle(ZweiGeraete):
    """Mitternacht, Jahreswechsel, Schalttag, Feiertag, Teilzeit: Uhr und gebuchter Tag kommen gleich an."""

    def rund(self, tag: date, k: tuple, g: tuple, ende: str = ""):
        """Kommen um k, Synchronisieren, Gehen um g (Uhrzeit oder datetime), Synchronisieren; prüft Uhr und Tag auf b."""
        start = wand(*k, tag=tag)
        self.kommen(self.a, start)
        einspielen(self.a, stellen(self.b, start + timedelta(minutes=1)))
        self.assertEqual(uhr(self.b), ("ho", start))
        jetzt = g if isinstance(g, datetime) else wand(*g, tag=tag)
        self.gehen(self.a, jetzt, ende=ende)
        einspielen(self.a, stellen(self.b, jetzt + timedelta(minutes=1)))
        self.assertIsNone(uhr(self.b))
        self.assertEqual(tag_von(self.b, tag), tag_von(self.a, tag))
        self.assertEqual(tag_von(self.b, tag).kommen, k[0] * 60 + k[1])
        if k[0] < KAPPZEIT_AB_STUNDE:                    # später ist Kappzeit (Regelarbeitszeit ab Werk 06–20 Uhr), der Tag zählt 0
            self.assertGreater(tag_von(self.b, tag).ho, 0)

    def test_ueber_mitternacht_bleibt_der_tag_des_beginns(self):
        self.kommen(self.a, wand(23, 50))
        einspielen(self.a, stellen(self.b, wand(0, 10, tag=TAG + timedelta(days=1))))
        self.assertEqual(uhr(self.b), ("ho", wand(23, 50)))
        self.gehen(self.a, wand(0, 15, tag=TAG + timedelta(days=1)), ende="23:59")
        einspielen(self.a, stellen(self.b, wand(0, 20, tag=TAG + timedelta(days=1))))
        b = tag_von(self.b, TAG)                         # 23:50–23:59 ist Kappzeit, darum HO 0
        self.assertEqual((uhr(self.b), b.kommen, b.gehen, b.ho), (None, 23 * 60 + 50, 23 * 60 + 59, 0))

    def test_jahreswechsel(self):
        self.rund(SILVESTER, (23, 40), (23, 59))

    def test_jahreswechsel_gehen_im_neuen_jahr(self):
        self.rund(SILVESTER, (23, 40), wand(0, 5, tag=date(2031, 1, 1)), ende="23:59")

    def test_schalttag(self):
        self.rund(SCHALTTAG, (8, 0), (12, 0))

    def test_feiertag(self):
        self.rund(WEIHNACHTEN, (9, 0), (11, 0))

    def test_teilzeit_und_elternzeit_abschnitt(self):
        self.a.abschnitt_speichern(Abschnitt(date(2030, 1, 1), date(2030, 6, 30), 20.0, "teilzeit"))
        self.a.abschnitt_speichern(Abschnitt(date(2030, 7, 1), date(2030, 12, 31), 0.0, "elternzeit"))
        self.rund(TAG, (8, 0), (12, 0))
        self.rund(date(2030, 9, 3), (8, 0), (9, 0))


class UngueltigerSatz(ZweiGeraete):
    """Ein Format-13-Satz mit ungültigem Wert: ganze Datei abgelehnt, Meldung ohne die Eingabe, b bleibt unverändert."""

    BOESE = [json.dumps({"art": "x", "start": "2030-03-05T08:00"}),
             json.dumps({"art": "<img onerror=1>", "start": "2030-03-05T08:00"}),
             json.dumps({"art": "ho\u0007", "start": "2030-03-05T08:00"}),
             json.dumps({"art": "ho", "start": "1969-12-31T08:00"}),
             json.dumps({"art": "ho", "start": "2201-01-01T08:00"}),
             json.dumps({"art": "ho", "start": "kein-datum-GEHEIM"}),
             json.dumps({"art": "ho", "start": 5}),
             json.dumps({"art": "ho"}),
             json.dumps(["ho", "2030-03-05T08:00"]),
             "{GEHEIM",
             "[" * 5000 + "]" * 5000,
             json.dumps({"art": "ho", "start": "2030-03-05T08:00", "x": "y" * 300_000})]

    def test_echte_datei_wird_angenommen(self):
        """Gegenprobe: ohne Änderung nimmt b die Datei an (sonst prüft der Test unten nur „unbekannt“)."""
        self.kommen(self.a, wand(8))
        self.assertIn(SATZ, sync.paket_lesen(sync.paket(self.a)))

    def test_boeser_wert_wird_abgelehnt(self):
        self.kommen(self.a, wand(8))
        self.b.tag_setzen(date(2030, 3, 4), 480, 0, "", "")
        vorher = (uhr(self.b), self.b.saetze())
        echt = json.loads(sync.paket(self.a))
        self.assertIn(list(SATZ), [[s["art"], s["schluessel"]] for s in echt["saetze"]])
        for wert in self.BOESE:
            with self.subTest(wert=wert[:40]):
                d = json.loads(json.dumps(echt))
                [s] = [s for s in d["saetze"] if (s["art"], s["schluessel"]) == SATZ]
                s["wert"]["v"] = wert
                with self.assertRaises(sync.SyncFehler) as f:
                    sync.zusammenfuehren(self.b, sync.paket_lesen(json.dumps(d).encode()))
                self.assertEqual(str(f.exception), sync.UNGUELTIG)
                self.assertNotIn("GEHEIM", str(f.exception))
                self.assertEqual((uhr(self.b), self.b.saetze()), vorher)


class UeberDieAblage(ZweiGeraete):
    """Ende zu Ende über ein gemeinsames Ziel (wie Ablage, Ordner, GitHub), auch mit der Automatik."""

    def einrichten(self):
        """Beide Geräte kennen sich und haben die Automatik an."""
        self.ziel = TestZiel("drive")
        sync.synchronisieren(self.b, self.ob, self.ziel)
        sync.synchronisieren(self.a, self.oa, self.ziel, PASSWORT)
        sync.synchronisieren(self.b, self.ob, self.ziel, PASSWORT)
        for o in (self.oa, self.ob):
            sicherung.geraet_aendern(o, **{"abgleich_auto": True})

    def test_hand_sync_in_beide_richtungen(self):
        self.einrichten()
        self.kommen(self.a, wand(8))
        sync.synchronisieren(self.a, self.oa, self.ziel)
        sync.synchronisieren(stellen(self.b, wand(8, 5)), self.ob, self.ziel)
        self.assertEqual(uhr(self.b), ("ho", wand(8)))
        self.gehen(self.b, wand(12))
        sync.synchronisieren(self.b, self.ob, self.ziel)
        sync.synchronisieren(stellen(self.a, wand(12, 5)), self.oa, self.ziel)
        self.assertEqual((uhr(self.a), tag_von(self.a, TAG).ho), (None, 240))

    def test_automatik_erkennt_die_uhr_als_aenderung(self):
        self.einrichten()
        zustand, _ = sync.automatik_schritt(self.a, self.oa, self.ziel, wand(7), (-1, None))
        self.kommen(self.a, wand(8))
        self.assertTrue(sync.faellig(zustand, self.a.gen, wand(8, 0, sekunde=5)))
        _, r = sync.automatik_schritt(self.a, self.oa, self.ziel, wand(8, 0, sekunde=5), zustand)
        self.assertTrue(r and r["ok"])
        _, r = sync.automatik_schritt(stellen(self.b, wand(8, 1)), self.ob, self.ziel, wand(8, 1), (-1, None))
        self.assertTrue(r and r["ok"])
        self.assertEqual(uhr(self.b), ("ho", wand(8)))


class TabelleUndSatzStimmen(ZweiGeraete):
    """Tabelle stempel und Satz „stempel_laufend“ sagen dasselbe: nach Wiederherstellen, Demo und nach einem Update mit laufender Uhr."""

    def test_wiederherstellen_beendet_die_uhr_auch_auf_den_anderen(self):
        self.kommen(self.a, wand(8))
        einspielen(self.a, stellen(self.b, wand(8, 5)))
        self.assertIsNotNone(uhr(self.b))
        leer = os.path.join(self.t.name, "leer", "sicherung.db")
        os.makedirs(os.path.dirname(leer))
        shutil.copyfile(frisch().pfad, leer)
        stellen(self.b, wand(9)).wiederherstellen(leer, os.path.join(self.ob, "sicherung"), neuester_stand=True)
        self.assertIsNone(uhr(self.b))
        einspielen(self.b, stellen(self.a, wand(9, 5)))
        self.assertIsNone(uhr(self.a))

    def test_demo_hat_satz_passend_zur_tabelle(self):
        db = stellen(self.a, wand(10))
        demo.zuruecksetzen(db, TAG, samen=1)
        s, satz = db.stempel_lesen(), sync.paket_lesen(sync.paket(db)).get(SATZ)
        laufend = json.loads(satz["wert"]["v"]) if satz and satz["wert"] and satz["wert"]["v"] else None
        self.assertEqual(bool(s), bool(laufend))
        if s:
            self.assertEqual((laufend["art"], datetime.fromisoformat(laufend["start"])), (s["art"], s["start"]))

    def test_uhr_vom_update_wandert_mit(self):
        """Eine Uhr, die schon vor dem Update lief (nur in der Tabelle), wandert nach dem Neustart ebenfalls, wenn sie heute begann
        (eine ältere gilt als vergessen und bleibt auf dem Gerät, Db._uhr_satz_faellig)."""
        with sqlite3.connect(self.a.pfad) as c:
            c.execute("INSERT OR REPLACE INTO stempel (id,art,start) VALUES (1,'dst',?)", (wand(8).isoformat(timespec="seconds"),))
        c.close()

        class Heute(datetime):
            """Die Uhr des Neustarts steht auf dem Tag der Uhr."""
            @classmethod
            def now(cls, tz=None):
                """08:05 am Tag der Uhr, in Ortszeit umgerechnet nach tz."""
                return wand(8, 5).astimezone(tz)
        with mock.patch("daten.db.datetime", Heute):
            neu = Db(self.a.pfad, self.a.geraet)
        einspielen(neu, stellen(self.b, wand(8, 5)))
        self.assertEqual(uhr(self.b), ("dst", wand(8)))


if __name__ == "__main__":
    unittest.main()
