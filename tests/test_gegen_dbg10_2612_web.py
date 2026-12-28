# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 10 (Web-App, 26.12.2026): Speichern eines offenen Tags darf eine fremde Änderung nicht still überschreiben.

Angenommene Schnittstelle (vom Bauteam anzupassen, falls sie anders heißt): PUT /api/tag nimmt das optionale Feld STAND_FELD mit dem Stand des Tages
beim Öffnen des Blatts (routen_zeiten.tag_stand(db, datum) wenn vorhanden, sonst der gespeicherte Tag als Wörterbuch). Weicht der gespeicherte Tag davon ab,
lehnt der Dienst mit Fehler 409 und der Kennung KENNUNG ab, ohne etwas zu schreiben. Ohne das Feld gilt der Aufruf wie bisher.
Rot, solange das Bauteam fehlt: alle Tests der Klasse FremdeAenderung ausser den „alter Aufruf“-Tests."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, os.path.join(HIER, ".."))
from daten import papierkorb, stempel  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

STAND_FELD = "stand"
KENNUNG = "tag_geaendert"
STATUS = 409
TAG = date(2030, 3, 5)                       # Dienstag
JETZT = datetime(2030, 3, 6, 9, 0, tzinfo=timezone.utc)
EIGENE = [{"art": "ho", "kommen": "08:00", "gehen": "10:00"}]
FREMDE = [{"art": "dst", "kommen": "08:00", "gehen": "12:30"}]


def tagstand(db, d: date):
    """Der Stand des Tages d, wie ihn das Blatt beim Öffnen merkt (Feld „stand“ der Tageszeile, stempel.tag_stand)."""
    return stempel.tag_stand(db, d, routen_zeiten._tag_von(db, d))


class Grundlage(unittest.TestCase):
    """Wegwerf-Datenbank mit fester Uhr."""
    def setUp(self):
        """Neue Datenbank im Wegwerf-Ordner."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.db = frisch(os.path.join(self.ordner, "t.db"), "a" * 8)
        self.db.uhr = lambda: JETZT

    def speichern(self, eintraege, d: date = TAG, **zusatz):
        """PUT /api/tag mit Blöcken."""
        return routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat(), "eintraege": eintraege, **zusatz})

    def leeren(self, d: date = TAG, **zusatz):
        """PUT /api/tag mit 0 Minuten ohne Blöcke: leert den Tag."""
        return routen_zeiten.tag_mit_rueckgaengig(self.db, {"datum": d.isoformat(), "art": "", "ho": "0:00", "dst": "0:00", **zusatz})

    def tag_text(self, d: date = TAG):
        """Der gespeicherte Tag als Text zum Vergleichen."""
        return repr(routen_zeiten._tag_von(self.db, d))


class AlterAufruf(Grundlage):
    """Alte Aufrufe ohne das Feld bleiben gültig (muss vor und nach der Änderung grün sein)."""
    def test_ohne_feld_speichert_und_ueberschreibt_wie_bisher(self):
        self.speichern(FREMDE)
        antwort = self.speichern(EIGENE)
        self.assertTrue(antwort["ok"])
        self.assertIn("rueckgaengig", antwort)

    def test_null_minuten_ohne_feld(self):
        self.speichern(EIGENE)
        self.assertTrue(self.leeren()["ok"])
        self.assertIsNone(routen_zeiten._tag_von(self.db, TAG))

    def test_schaltjahr_tag_und_jahreswechsel(self):
        for d in (date(2028, 2, 29), date(2026, 12, 31), date(2027, 1, 1)):
            self.assertTrue(self.speichern(EIGENE, d)["ok"], d)

    def test_mitternacht_ende_2400_wird_abgelehnt_ohne_echo(self):
        with self.assertRaises(Fehler) as f:
            self.speichern([{"art": "ho", "kommen": "23:00", "gehen": "<b>x</b>"}])
        self.assertNotIn("<b>", str(f.exception))


class FremdeAenderung(Grundlage):
    """Speichern mit Stand beim Öffnen erkennt eine fremde Änderung."""
    def test_unveraenderter_tag_speichert_ohne_rueckfrage(self):
        self.speichern(FREMDE)
        stand = tagstand(self.db, TAG)
        antwort = self.speichern(EIGENE, **{STAND_FELD: stand})
        self.assertTrue(antwort["ok"])

    def test_leerer_tag_beim_oeffnen_und_leer_beim_speichern_ohne_rueckfrage(self):
        antwort = self.speichern(EIGENE, **{STAND_FELD: tagstand(self.db, TAG)})
        self.assertTrue(antwort["ok"])

    def test_fremde_aenderung_lehnt_ab_und_schreibt_nichts(self):
        self.speichern(FREMDE)
        stand = tagstand(self.db, TAG)
        self.speichern([{"art": "ho", "kommen": "09:00", "gehen": "11:00"}])         # anderes Fenster oder Sync
        vorher = self.tag_text()
        with self.assertRaises(Fehler) as f:
            self.speichern(EIGENE, **{STAND_FELD: stand})
        self.assertEqual((f.exception.status, f.exception.kennung), (STATUS, KENNUNG))
        self.assertEqual(self.tag_text(), vorher)

    def test_fremd_neu_angelegter_tag_wird_erkannt(self):
        stand = tagstand(self.db, TAG)                                                # beim Öffnen leer
        self.speichern(FREMDE)
        with self.assertRaises(Fehler) as f:
            self.speichern(EIGENE, **{STAND_FELD: stand})
        self.assertEqual(f.exception.kennung, KENNUNG)

    def test_fremd_geleerter_tag_wird_erkannt(self):
        self.speichern(FREMDE)
        stand = tagstand(self.db, TAG)
        self.leeren()                                                                 # anderswo geleert
        with self.assertRaises(Fehler) as f:
            self.speichern(EIGENE, **{STAND_FELD: stand})
        self.assertEqual(f.exception.kennung, KENNUNG)

    def test_meldung_ohne_echo_und_ohne_interne_details(self):
        self.speichern(FREMDE)
        stand = tagstand(self.db, TAG)
        self.speichern(EIGENE)
        with self.assertRaises(Fehler) as f:
            self.speichern(FREMDE, notiz="<script>alert(1)</script>", **{STAND_FELD: stand})
        text = str(f.exception)
        for verboten in ("<script>", "Traceback", ".py", "sqlite", "SELECT"):
            self.assertNotIn(verboten, text)

    def test_unsinniger_stand_wird_abgelehnt_nicht_ignoriert(self):
        self.speichern(FREMDE)
        for schlecht in ("x" * 100000, ["a"], 123, {"ho": {"a": []}}):
            with self.subTest(schlecht=str(schlecht)[:20]):
                with self.assertRaises(Fehler) as f:
                    self.speichern(EIGENE, **{STAND_FELD: schlecht})
                self.assertLess(len(str(f.exception)), 300)

    def test_ablehnung_merkt_kein_rueckgaengig_und_keinen_papierkorb(self):
        self.speichern(FREMDE)
        stand = tagstand(self.db, TAG)
        self.speichern(EIGENE)
        vorher = (len(papierkorb.liste(self.db)) if hasattr(papierkorb, "liste") else None)
        with self.assertRaises(Fehler):
            self.leeren(**{STAND_FELD: stand})                                        # Löschen des Tags mit altem Stand
        if vorher is not None:
            self.assertEqual(len(papierkorb.liste(self.db)), vorher)
        self.assertIsNotNone(routen_zeiten._tag_von(self.db, TAG))

    def test_speichern_mit_neuem_stand_nach_ablehnung_geht(self):
        self.speichern(FREMDE)
        stand = tagstand(self.db, TAG)
        self.speichern(EIGENE)
        with self.assertRaises(Fehler):
            self.speichern(FREMDE, **{STAND_FELD: stand})
        neu = tagstand(self.db, TAG)                                                  # „eigene Eingabe speichern“ nach Rückfrage
        self.assertTrue(self.speichern(FREMDE, **{STAND_FELD: neu})["ok"])

    def test_aenderung_zwischen_pruefung_und_schreiben(self):
        """Der Vergleich liegt in derselben Aufnahme (Schloss und Transaktion) wie das Schreiben, sonst könnte ein anderer Faden dazwischen schreiben.
        Annahme früher falsch: ein Schreiben im selben Faden vor tag_speichern liegt noch in der Prüfung, nicht dahinter."""
        self.speichern(FREMDE)
        stand = tagstand(self.db, TAG)
        original, gesehen = routen_zeiten._stand_pruefen, []
        def pruefen(db, p, d):
            """Merkt, ob die Prüfung in der Aufnahme läuft."""
            gesehen.append(db._aufnahme is not None)
            return original(db, p, d)
        routen_zeiten._stand_pruefen = pruefen
        self.addCleanup(setattr, routen_zeiten, "_stand_pruefen", original)
        self.assertTrue(self.speichern(EIGENE, **{STAND_FELD: stand})["ok"])
        self.assertEqual(gesehen, [True])

    def test_jahreswechsel_schaltjahr_feiertag_am_wochenende(self):
        for d in (date(2026, 12, 31), date(2027, 1, 1), date(2028, 2, 29), date(2027, 12, 25)):     # 25.12.2027 ist ein Samstag
            with self.subTest(d=d):
                self.speichern(FREMDE, d)
                stand = tagstand(self.db, d)
                self.speichern(EIGENE, d)
                with self.assertRaises(Fehler) as f:
                    self.speichern(FREMDE, d, **{STAND_FELD: stand})
                self.assertEqual(f.exception.kennung, KENNUNG)

    def test_mitternacht_einzeitiger_tag_ohne_fremde_aenderung(self):
        spaet = [{"art": "ho", "kommen": "00:00", "gehen": "01:00"}]
        self.speichern(spaet)
        self.assertTrue(self.speichern(EIGENE, **{STAND_FELD: tagstand(self.db, TAG)})["ok"])


class HilfeUndBlattText(unittest.TestCase):
    """Hilfe und Blatt sagen dasselbe wie die Oberfläche: Speichern fragt nach, statt still zu überschreiben."""

    def test_hilfe_nennt_die_rueckfrage_und_blatt_widerspricht_nicht(self):
        hilfe = open(os.path.join(HIER, "..", "app", "web", "seiten", "hilfe.js"), encoding="utf-8").read()
        blatt = open(os.path.join(HIER, "..", "app", "web", "bausteine", "blatt.js"), encoding="utf-8").read()
        self.assertIn("Meine Eingabe speichern", hilfe)
        self.assertIn("Zurück zum Blatt", hilfe)
        self.assertNotIn("überschreiben", blatt)


class SpeicherVollStatus(unittest.TestCase):
    """tagblatt.js führt den Status „Speicher voll“ doppelt (kern.js liegt nur in der mobilen Fassung): beide Werte müssen gleich bleiben."""

    def test_status_in_tagblatt_gleich_kern(self):
        kern = open(os.path.join(HIER, "..", "mobil", "web", "kern.js"), encoding="utf-8").read()
        blatt = open(os.path.join(HIER, "..", "app", "web", "bausteine", "tagblatt.js"), encoding="utf-8").read()
        wert = re.search(r"SPEICHER_VOLL_STATUS = (\d+)", kern).group(1)
        self.assertEqual(re.search(r"STATUS_SPEICHER_VOLL = (\d+)", blatt).group(1), wert)


if __name__ == "__main__":
    unittest.main()
