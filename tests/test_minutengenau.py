# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Zählregel minutengenau ohne Runden (Entscheidung des Entwicklers vom 25.11.2026, K4/K4b): Die Minute, in der ein- oder ausgebucht wird, gilt;
Sekunden fallen bei Beginn und Ende weg, Dauer = Ende-Minute − Beginn-Minute. Live (Stempeluhr, Tagesziel, Quote-Ampel) zählt wie gebucht.
Alte Tage bleiben, wie sie sind (K4c)."""
import unittest
from datetime import date, datetime, time, timedelta

from daten import stempel
from kern import bericht
from tests.vorlage import frisch

TAG = date(2030, 3, 12)                                 # ein Dienstag ohne Feiertag, Regeln ab Werk: 8 Stunden Soll, Pause 30 Minuten über 6 Stunden


def um(stunde: int, minute: int = 0, sekunde: int = 0) -> datetime:
    """Zeitpunkt am TAG (Wanduhr ohne Versatz)."""
    return datetime.combine(TAG, time(stunde, minute, sekunde))


class SekundenFallenWeg(unittest.TestCase):
    """Start und Gehen der Stempeluhr: gebuchte Minuten, Kommen, Gehen und Pause."""

    def setUp(self):
        """Legt eine frische Testdatenbank an."""
        self.db = frisch()

    def buchen(self, beginn: datetime, ende: datetime, art: str = "dst") -> dict:
        """Startet um beginn, geht um ende; Rückgabe: Antwort von stempel.stop."""
        stempel.start(self.db, art, beginn)
        return stempel.stop(self.db, ende)

    def tag(self):
        """Der gebuchte TAG aus der Datenbank."""
        return next(t for t in self.db.tage(TAG.year) if t.datum == TAG)

    def test_beginn_mit_sekunden_ende_mit_wenigen(self):
        """08:00:50 bis 12:00:10 = 240 Minuten (nicht 239 und nicht gerundet)."""
        self.assertEqual(self.buchen(um(8, 0, 50), um(12, 0, 10))["gebucht_min"], 240)

    def test_ende_mit_sekunden(self):
        """08:00:00 bis 12:00:40 = 240 Minuten (gerundet wären es 241)."""
        self.assertEqual(self.buchen(um(8, 0, 0), um(12, 0, 40))["gebucht_min"], 240)

    def test_kommen_gehen_und_pause_ohne_toleranz(self):
        """07:59:31 bis 12:00:29: Kommen 07:59, Gehen 12:00, 241 Minuten, Pause 0 (früher 08:00/12:00 mit 241 und Pause −1 geduldet)."""
        self.assertEqual(self.buchen(um(7, 59, 31), um(12, 0, 29))["gebucht_min"], 241)
        t = self.tag()
        self.assertEqual((t.kommen, t.gehen, t.pause, t.dst), (479, 720, 0, 241))

    def test_beginn_wird_ohne_sekunden_gemerkt(self):
        """Die laufende Uhr beginnt in der Minute des Starts: Anzeige und Sekunden zählen ab 07:59:00."""
        stempel.start(self.db, "ho", um(7, 59, 31))
        s = stempel.status(self.db, um(7, 59, 45))
        self.assertEqual((s["start"], s["sekunden"]), ("2030-03-12T07:59:00", 45))

    def test_laufende_uhr_von_vor_dem_update_mit_sekunden(self):
        """Eine Uhr, die noch mit Sekunden gespeichert ist (vor diesem Release gestartet), bucht ebenfalls ab der Minute: 240."""
        self.db.stempel_setzen("dst", um(8, 0, 50))
        self.assertEqual(stempel.stop(self.db, um(12, 0, 10))["gebucht_min"], 240)

    def test_live_wie_gebucht(self):
        """Bei laufender Uhr (07:59:31, jetzt 12:00:29): Sekunden der Uhr, Tagesziel-Uhr und Buchung ergeben dieselben 241 Minuten."""
        stempel.start(self.db, "dst", um(7, 59, 31))
        jetzt = um(12, 0, 29)
        live_uhr = stempel.status(self.db, jetzt)["sekunden"] // 60
        beginn, live_tag, _ = stempel.tagesziel(self.db, jetzt, TAG)
        self.assertEqual((beginn.hour * 60 + beginn.minute, live_uhr, live_tag), (479, 241, 241))
        self.assertEqual(stempel.stop(self.db, jetzt)["gebucht_min"], 241)

    def test_soll_erreicht_ab_der_minute_des_beginns(self):
        """Start 07:59:31: 8 Stunden Soll plus 30 Minuten Pause ab 07:59:00 = 16:29:00."""
        stempel.start(self.db, "ho", um(7, 59, 31))
        self.assertEqual(stempel.status(self.db, um(8, 0))["soll_erreicht_um"], "2030-03-12T16:29:00")


class PauseUndWeiter(unittest.TestCase):
    """K4 gilt auch für „Pause“ (Gehen) und „Weiter“ (Kommen): Sekunden fallen weg, die Lücke zählt in ganzen Minuten auf die Pflichtpause an."""

    def test_beispiel_e_mit_sekunden(self):
        db = frisch()
        stempel.start(db, "dst", um(6, 0, 30))
        stempel.stop(db, um(10, 0, 50))                                  # Pause: 06:00–10:00 = 240
        stempel.start(db, "dst", um(10, 10, 10))                         # Weiter: Lücke 10
        stempel.stop(db, um(14, 30, 20))
        t = next(t for t in db.tage(TAG.year) if t.datum == TAG)
        self.assertEqual((t.dst, t.kommen, t.gehen, t.pause), (480, 360, 870, 30))   # wie E: Rest 20 vom zweiten Eintrag, Ist 8:00


class AlteTageBleiben(unittest.TestCase):
    """K4c: gespeicherte Tage werden nicht umgerechnet."""

    def test_alter_tag_mit_einer_minute_rundung(self):
        """Ein alter Tag 08:00–12:00 mit 241 Minuten (früher gerundet, Pause −1 geduldet) bleibt mit 241 Minuten, Kommen und Gehen stehen."""
        db = frisch()
        db.tag_setzen(TAG, 0, 241, "", "", kommen=480, gehen=720, pause=0)
        t = next(t for t in db.tage(TAG.year) if t.datum == TAG)
        self.assertEqual((t.dst, t.kommen, t.gehen), (241, 480, 720))
        z = next(z for z in bericht.woche(db, 2030, 11)["tage"] if z["datum"] == TAG.isoformat())
        self.assertEqual(z["ist_min"], 241)

    def test_alter_tag_mit_pause_minus_1_und_neuem_block(self):
        """K4c: Ein Tag vor regeln.KAPPZEIT_AB mit Pause −1 (Kommen–Gehen eine Minute kürzer als die gerundete Arbeitszeit) behält beim nächsten „Gehen“
        Kommen und Gehen; ab KAPPZEIT_AB gilt K4 streng, dort bleibt so ein Tag ohne Eintrag (Stunden ohne Uhrzeit)."""
        from kern import regeln
        alt = regeln.KAPPZEIT_AB - timedelta(days=6)                 # ein Freitag vor dem Stichtag
        for d, mit_uhrzeit in ((alt, True), (TAG, False)):
            with self.subTest(d=d):
                db = frisch()
                db.tag_setzen(d, 241, 0, "", "", kommen=480, gehen=720, pause=-1)
                stempel.start(db, "ho", datetime.combine(d, time(13, 0)))
                stempel.stop(db, datetime.combine(d, time(14, 0)))
                t = next(t for t in db.tage(d.year) if t.datum == d)
                self.assertEqual((t.kommen, t.gehen) if mit_uhrzeit else t.kommen, (480, 840) if mit_uhrzeit else -1)
                self.assertEqual(len(stempel.bestand(db, t)), 2)


if __name__ == "__main__":
    unittest.main()
