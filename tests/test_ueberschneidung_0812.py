# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Plan 08.12.2026 A1 (Entscheidung des Entwicklers E5): Überschneidung mit der laufenden Stempeluhr nach Synchronisieren und Wiederherstellen.

Sammel-Import, Papierkorb und Rückgängig lehnen schon ab (tests/test_restapp_2911.py). Synchronisieren und Wiederherstellen übernehmen den Tag,
„Daten prüfen“ meldet ihn dann als Befund „laufende-uhr“ und die Karte „Zu tun“ als roten Eintrag. Grenzfälle: Berühren, keine Uhr, Mitternacht,
Herbst-Zeitumstellung. Erfundene Tage, keine echten Daten."""
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import demo, konfig, papierkorb, rueckgaengig, stempel, sync  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from kern import eintraege_pruefen, zutun  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

TAG = date(2030, 3, 5)                                   # ein Dienstag
HERBST = date(2027, 10, 31)                              # Ende der Sommerzeit: 02:00–03:00 doppelt


def wand(stunde: int, minute: int = 0, tag: date = TAG, fold: int = 0) -> datetime:
    """Wanduhrzeit ohne Versatz (so rechnen Stempeluhr und PUT /api/tag)."""
    return datetime.combine(tag, datetime.min.time()).replace(hour=stunde, minute=minute, fold=fold)


def mit_uhr(db, jetzt: datetime):
    """Die Uhr der Datenbank (db.uhr) zeigt die Wanduhrzeit jetzt, in Weltzeit wie im Betrieb (Db.uhr)."""
    db.uhr = lambda: jetzt.astimezone(timezone.utc)
    return db


def buchen(db, tag: date, kommen: int, gehen: int):
    """Ein Tag Homeoffice von kommen bis gehen (Minuten ab Mitternacht, Gehen bis 48:00), so wie Synchronisieren ihn schreibt (tag_setzen)."""
    db.tag_setzen(tag, gehen - kommen, 0, "", "", 0, "", 0, kommen, gehen, 0)


def uhr_funde(db) -> list:
    """Die Befunde „laufende-uhr“ von „Daten prüfen“."""
    return [f for f in eintraege_pruefen.funde(db) if f["id"] == eintraege_pruefen.LAUFENDE_UHR_ID]


def uhr_zutun(db, jetzt: datetime) -> list:
    """Die Einträge „laufende-uhr“ der Karte Zu tun zur Wanduhr jetzt."""
    return [e for e in zutun.eintraege(db, jetzt, {}) if e["id"] == zutun.LAUFENDE_UHR_ID]


class EineKennung(unittest.TestCase):
    """Die Kennung „laufende-uhr“ steht an einer Stelle (stempel), Zu tun und Daten prüfen verweisen darauf."""
    def test_eine_stelle(self):
        """Beide Module führen keinen eigenen Text, sondern den von stempel."""
        self.assertEqual(stempel.LAUFENDE_UHR_ID, "laufende-uhr")
        self.assertIs(zutun.LAUFENDE_UHR_ID, stempel.LAUFENDE_UHR_ID)
        self.assertIs(eintraege_pruefen.LAUFENDE_UHR_ID, stempel.LAUFENDE_UHR_ID)
        for datei in ("kern/zutun.py", "kern/eintraege_pruefen.py"):
            with open(os.path.join(os.path.dirname(__file__), "..", "app", datei), encoding="utf-8") as f:
                self.assertNotIn('"laufende-uhr"', f.read(), datei)


class NachDemSynchronisieren(unittest.TestCase):
    """Ein anderes Gerät bucht 08:00–10:00, hier läuft die Uhr seit 09:00: Synchronisieren übernimmt, Daten prüfen meldet den Tag."""
    def setUp(self):
        """Gerät a bucht den Tag, Gerät b hat die laufende Uhr und holt sich die Datei von a."""
        a, self.b = frisch(), mit_uhr(frisch(geraet="b"), wand(12))
        buchen(a, TAG, 8 * 60, 10 * 60)
        self.b.stempel_setzen("ho", wand(9))
        self.ergebnis = sync.zusammenfuehren(self.b, sync.paket_lesen(sync.paket(a)))

    def test_uebernimmt_den_tag(self):
        self.assertTrue(self.ergebnis["uebernommen"])
        self.assertEqual(next(t for t in self.b.tage(TAG.year) if t.datum == TAG).kommen, 8 * 60)

    def test_befund_mit_sprung_zum_tag(self):
        [f] = uhr_funde(self.b)
        self.assertEqual((f["datum"], f["ziel"], f["schwere"]), (TAG.isoformat(), f"#/tag/{TAG.isoformat()}", "fehler"))
        self.assertIn("08:00–10:00", f["text"])
        self.assertIn("laufenden Stempeluhr (seit 09:00 Uhr)", f["text"])

    def test_befund_bleibt_gleich_waehrend_die_uhr_laeuft(self):
        """Der Schlüssel kommt aus dem Text: ändert er sich mit jeder Minute, hielte „Nicht mehr anzeigen“ nicht."""
        vorher = uhr_funde(self.b)[0]["schluessel"]
        mit_uhr(self.b, wand(13, 7))
        self.assertEqual(uhr_funde(self.b)[0]["schluessel"], vorher)

    def test_zutun_rot_mit_sprung_zum_tag(self):
        [e] = uhr_zutun(self.b, wand(12))
        self.assertEqual((e["stufe"], e["ziel"]), ("rot", zutun.ZIEL_TAG.format(TAG.isoformat())))
        self.assertIn("05.03.2030", e["text"])

    def test_zutun_schweigt_ohne_modul_stempel(self):
        konfig.setzen({"module_aus": ["stempel"]})
        self.addCleanup(konfig.laden, self.b)
        self.assertEqual(uhr_zutun(self.b, wand(12)), [])


class NachDemWiederherstellen(unittest.TestCase):
    """Wiederherstellen übernimmt die Sicherung ganz und hält die laufende Uhr an (db._eingespielt_umstellen, auch eine Uhr aus der Sicherung):
    Ein Tag der Sicherung 08:00–10:00 neben einer Uhr seit 09:00 wird übernommen, danach gibt es keine Uhr mehr, also keinen Befund."""
    def test_einspielen_geht_ohne_befund(self):
        quelle = frisch()
        buchen(quelle, TAG, 8 * 60, 10 * 60)
        quelle.stempel_setzen("ho", wand(9))
        db = mit_uhr(frisch(), wand(12))
        db.stempel_setzen("ho", wand(9))
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        self.assertEqual(db.wiederherstellen(quelle.pfad, ordner)["tage"], 1)
        self.assertIsNone(db.stempel_lesen())
        self.assertEqual((uhr_funde(db), uhr_zutun(db, wand(12))), ([], []))


class Grenzfaelle(unittest.TestCase):
    """Berühren, keine Uhr, Uhr erst später, Mitternacht und Herbst-Zeitumstellung."""
    def setUp(self):
        """Frische Datenbank, jetzt 12:00."""
        self.db = mit_uhr(frisch(), wand(12))

    def test_beruehren_ist_kein_befund(self):
        buchen(self.db, TAG, 6 * 60, 9 * 60)
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual((uhr_funde(self.db), uhr_zutun(self.db, wand(12))), ([], []))

    def test_ohne_laufende_uhr_kein_befund(self):
        buchen(self.db, TAG, 8 * 60, 10 * 60)
        self.assertEqual((uhr_funde(self.db), uhr_zutun(self.db, wand(12))), ([], []))

    def test_eintrag_nach_jetzt_ist_kein_befund(self):
        """Die Uhr zählt bis jetzt; ein Eintrag später am Tag (geplant oder vom anderen Gerät vorgebucht) schneidet sie noch nicht."""
        buchen(self.db, TAG, 13 * 60, 14 * 60)
        self.db.stempel_setzen("ho", wand(9))
        self.assertEqual(uhr_funde(self.db), [])

    def test_vortag_ueber_mitternacht(self):
        """Vortag 22:00–24:45 (Gehen über 24:00), Uhr seit 00:15: Befund am Vortag."""
        vortag = TAG - timedelta(days=1)
        buchen(self.db, vortag, 22 * 60, 24 * 60 + 45)
        self.db.stempel_setzen("ho", wand(0, 15))
        mit_uhr(self.db, wand(1))
        self.assertEqual([f["datum"] for f in uhr_funde(self.db)], [vortag.isoformat()])

    def test_uhr_seit_gestern_schneidet_heute(self):
        """Uhr seit gestern 22:00 (über Mitternacht), heute 00:30–01:00 gebucht: Befund heute."""
        buchen(self.db, TAG, 30, 60)
        self.db.stempel_setzen("ho", wand(22, 0, TAG - timedelta(days=1)))
        mit_uhr(self.db, wand(2))
        self.assertEqual([f["datum"] for f in uhr_funde(self.db)], [TAG.isoformat()])

    def test_kurz_nach_mitternacht_zaehlt_der_tag_der_ortszeit(self):
        """Uhr seit gestern 22:00, heute 00:10–00:20 gebucht, jetzt 00:40 Ortszeit: In Weltzeit ist noch gestern, der Befund gilt trotzdem heute."""
        buchen(self.db, TAG, 10, 20)
        self.db.stempel_setzen("ho", wand(22, 0, TAG - timedelta(days=1)))
        mit_uhr(self.db, wand(0, 40))
        self.assertEqual([f["datum"] for f in uhr_funde(self.db)], [TAG.isoformat()])

    def test_herbst_doppelte_stunde(self):
        """31.10.2027: Uhr seit 01:30 Sommerzeit, jetzt 02:20 Winterzeit (zweiter Durchlauf). Gebucht 02:30–02:50 im ersten Durchlauf liegt in der
        laufenden Zeit, 00:30–01:30 berührt sie nur."""
        self.db.stempel_setzen("ho", wand(1, 30, HERBST))
        mit_uhr(self.db, wand(2, 20, HERBST, fold=1))
        buchen(self.db, HERBST - timedelta(days=1), 10 * 60, 11 * 60)
        self.db.tag_setzen(HERBST, 60, 0, "", "", 0, "", 0, 30, 90, 0)
        self.assertEqual(uhr_funde(self.db), [])
        self.db.tag_setzen(HERBST, 20, 0, "", "", 0, "", 0, 150, 170, 0)
        self.assertEqual([f["datum"] for f in uhr_funde(self.db)], [HERBST.isoformat()])


class AblehnenGrenzfaelle(unittest.TestCase):
    """Import, Papierkorb und Rückgängig lehnen ab (tests/test_restapp_2911.py); hier die fehlenden Grenzfälle je Weg:
    Mitternacht (Vortag bis 24:45, Uhr seit 00:15), Berühren (Vortag bis 24:15) und die Herbst-Zeitumstellung."""
    VORTAG = TAG - timedelta(days=1)

    def setUp(self):
        """Frische Datenbank, Uhr der Datenbank 01:00, Gehen über Mitternacht erlaubt (Regel stempel_mitternacht)."""
        self.db = mit_uhr(frisch(), wand(1))
        konfig.setzen({konfig.MITTERNACHT_REGEL: True})
        self.addCleanup(konfig.laden, self.db)

    def im_papierkorb(self, gehen: str) -> int:
        """Vortag 22:00 bis gehen speichern und löschen; Nummer des Papierkorb-Eintrags."""
        speichern = routen_zeiten.tag_mit_rueckgaengig
        speichern(self.db, {"datum": self.VORTAG.isoformat(), "kommen": "22:00", "gehen": gehen, "ort": "ho"})
        speichern(self.db, {"datum": self.VORTAG.isoformat()})
        return papierkorb.liste(self.db)[0]["id"]

    def rueckgaengig_auf(self, gehen: str) -> str:
        """Vortag 22:00 bis gehen speichern, dann auf 22:00–23:00 ändern; Kennung des Rückgängig (gilt bis 01:01)."""
        speichern = routen_zeiten.tag_mit_rueckgaengig
        speichern(self.db, {"datum": self.VORTAG.isoformat(), "kommen": "22:00", "gehen": gehen, "ort": "ho"})
        r = speichern(self.db, {"datum": self.VORTAG.isoformat(), "kommen": "22:00", "gehen": "23:00", "ort": "ho"})
        self.db._rueckgaengig["bis"] = wand(1, 1).astimezone()
        return r["rueckgaengig"]["id"]

    def test_papierkorb_ueber_mitternacht_abgelehnt(self):
        nr = self.im_papierkorb("24:45")
        self.db.stempel_setzen("ho", wand(0, 15))
        with self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, nr, wand(1).astimezone())
        self.assertEqual(f.exception.status, 400)
        self.assertIn("laufenden Stempeluhr", str(f.exception))

    def test_papierkorb_beruehrt_um_mitternacht(self):
        nr = self.im_papierkorb("24:15")
        self.db.stempel_setzen("ho", wand(0, 15))
        self.assertTrue(papierkorb.wiederherstellen(self.db, nr, wand(1).astimezone())["ok"])

    def test_rueckgaengig_ueber_mitternacht_abgelehnt(self):
        kennung = self.rueckgaengig_auf("24:45")
        self.db.stempel_setzen("ho", wand(0, 15))
        with self.assertRaises(rueckgaengig.RueckgaengigFehler) as f:
            rueckgaengig.anwenden(self.db, kennung, wand(1).astimezone())
        self.assertIn("laufenden Stempeluhr", str(f.exception))

    def test_rueckgaengig_beruehrt_um_mitternacht(self):
        kennung = self.rueckgaengig_auf("24:15")
        self.db.stempel_setzen("ho", wand(0, 15))
        self.assertTrue(rueckgaengig.anwenden(self.db, kennung, wand(1).astimezone())["ok"])

    def test_import_herbst_doppelte_stunde(self):
        """Uhr seit 01:30 Sommerzeit, jetzt 02:20 Winterzeit: 02:30–02:50 (erster Durchlauf) schneidet sie, 00:30–01:30 berührt sie nur."""
        self.db.stempel_setzen("ho", wand(1, 30, HERBST).astimezone())
        jetzt = wand(2, 20, HERBST, fold=1).astimezone()
        with self.assertRaises(Fehler):
            routen_zeiten.tage_import(self.db, {"tage": [{"datum": HERBST.isoformat(), "kommen": "02:30", "gehen": "02:50", "ort": "ho"}]}, jetzt)
        tage = {"tage": [{"datum": HERBST.isoformat(), "kommen": "00:30", "gehen": "01:30", "ort": "ho"}]}
        self.assertEqual(routen_zeiten.tage_import(self.db, tage, jetzt)["tage"], 1)


class DemoOhneBefund(unittest.TestCase):
    """Die Demo baut nie einen Tag neben die laufende Uhr: nach „Kommen“ mit Beginn am Morgen (wenn angenommen) kein Befund."""
    def test_demo_und_kommen(self):
        for samen in (1, 2, 3):
            with self.subTest(samen=samen):
                db = mit_uhr(frisch(), wand(12))
                demo.zuruecksetzen(db, TAG, samen)
                self.addCleanup(konfig.laden, db)
                try:
                    stempel.start(db, "ho", wand(12), beginn="07:00")
                except stempel.StempelFehler:
                    continue                                 # Kommen lehnt die Überschneidung selbst ab
                self.assertEqual(uhr_funde(db), [])


if __name__ == "__main__":
    unittest.main()
