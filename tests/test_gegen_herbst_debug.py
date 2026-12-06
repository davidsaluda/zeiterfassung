# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, Team herbst (unabhängig vom Team geschrieben): In der Herbstnacht zählt die Stempeluhr die tatsächlich
gearbeitete Zeit (Weltzeit-Differenz), auch bei Beginn vor 01:00 und in der doppelten Stunde; die Regelarbeitszeit gilt nach der Wanduhr; die
Live-Werte zeigen, was „Gehen“ in dem Moment bucht. Deutsche Ortszeit erfunden (tests.test_gegen_jahreswechsel_debug): Sommerzeit endet 25.10.2026
und 31.10.2027 um 03:00 MESZ (01:00 UTC), beginnt 29.03.2026 und 28.03.2027 um 02:00 MEZ (01:00 UTC). Erwartungen von Hand in UTC gerechnet.
Nur Wegwerf-Datenbanken."""
import unittest
from datetime import date, datetime

from daten import konfig, stempel
from tests.test_gegen_jahreswechsel_debug import MESZ, MEZ, Uhr

HERBST_26, HERBST_27 = date(2026, 10, 25), date(2027, 10, 31)
SAMSTAG_27 = date(2027, 10, 30)
OHNE = {"regelzeit_an": False}
UEBER_NACHT = {konfig.MITTERNACHT_REGEL: True}


def zeit(tag: date, stunde: int, minute: int, zone) -> datetime:
    """Wanduhr stunde:minute am Tag tag mit Versatz zone."""
    return datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=zone)


def abgelesen(antwort: dict) -> int:
    """Zuwachs des Tagesist, den die Oberfläche aus den Live-Stücken von status für die vergangene Minute abliest."""
    i = antwort["sekunden"] // 60
    von, wert, steigung = [x for x in antwort["live"] if x[0] <= i][-1]
    return wert + steigung * (i - von)


class HerbstGebucht(Uhr):
    """„Gehen“ bucht in der Herbstnacht echte Minuten; die Regelarbeitszeit-Regel bleibt."""

    def test_2026_eine_minute_vor_ein_uhr_bis_nach_drei(self):
        # 00:59 MESZ = 22:59 UTC bis 03:01 MEZ = 02:01 UTC = 182, unter 6 h keine Pause, 2026 ohne Regelarbeitszeit (vor KAPPZEIT_AB)
        self.assertEqual(self.dauer(zeit(HERBST_26, 0, 59, MESZ), zeit(HERBST_26, 3, 1, MEZ))["gebucht_min"], 182)

    def test_2026_ab_mitternacht_mit_pflichtpause(self):
        # 00:00 MESZ = 22:00 UTC bis 06:30 MEZ = 05:30 UTC = 450, über 6 h Pause 30 = 420
        self.assertEqual(self.dauer(zeit(HERBST_26, 0, 0, MESZ), zeit(HERBST_26, 6, 30, MEZ))["gebucht_min"], 420)

    def test_2027_ende_am_beginn_der_doppelten_stunde(self):
        # 00:15 MESZ = 22:15 UTC bis 02:00 MEZ = 01:00 UTC = 165
        self.assertEqual(self.dauer(zeit(HERBST_27, 0, 15, MESZ), zeit(HERBST_27, 2, 0, MEZ), **OHNE)["gebucht_min"], 165)

    def test_2027_regelarbeitszeit_ab_zwei_uhr(self):
        # Regelarbeitszeit ab 02:00 (erstes Mal, MESZ) = 00:00 UTC bis 04:00 MEZ = 03:00 UTC = 180; 00:30–02:00 MESZ ist Kappzeit
        self.assertEqual(self.dauer(zeit(HERBST_27, 0, 30, MESZ), zeit(HERBST_27, 4, 0, MEZ), regelzeit=[120, 1200])["gebucht_min"], 180)

    def test_2027_ab_werk_mit_freigabe_nur_ab_sechs(self):
        # Regelarbeitszeit 06:00–20:00, Freigabe gilt nur für die Tagesgrenze: 00:30 MESZ bis 06:30 MEZ zählt 06:00–06:30 = 30
        konfig.setzen({})
        stempel.start(self.db, "dst", zeit(HERBST_27, 0, 30, MESZ))
        self.assertEqual(stempel.stop(self.db, zeit(HERBST_27, 6, 30, MEZ), freigabe=True)["gebucht_min"], 30)

    def test_2027_tagesgrenze_ohne_freigabe(self):
        # ohne Regelarbeitszeit: 00:00 MESZ = 22:00 UTC bis 11:00 MEZ = 10:00 UTC = 720, Pause 30 = 690 netto, ohne Freigabe höchstens 600
        self.assertEqual(self.dauer(zeit(HERBST_27, 0, 0, MESZ), zeit(HERBST_27, 11, 0, MEZ), **OHNE)["gebucht_min"], 600)

    def test_2027_tagesgrenze_mit_freigabe(self):
        # wie oben mit Freigabe: 690
        konfig.setzen(OHNE)
        stempel.start(self.db, "dst", zeit(HERBST_27, 0, 0, MESZ))
        self.assertEqual(stempel.stop(self.db, zeit(HERBST_27, 11, 0, MEZ), freigabe=True)["gebucht_min"], 690)

    def test_ueber_mitternacht_ohne_regelarbeitszeit(self):
        # Sa 30.10.2027 23:30 MESZ = 21:30 UTC bis So 02:30 MEZ = 01:30 UTC = 240, gebucht auf den Samstag
        r = self.dauer(zeit(SAMSTAG_27, 23, 30, MESZ), zeit(HERBST_27, 2, 30, MEZ), **OHNE, **UEBER_NACHT)
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (240, "2027-10-30"))

    def test_ueber_mitternacht_mit_regelarbeitszeit(self):
        # Regelarbeitszeit des Samstags 06:00–20:00: 19:00 MESZ bis So 03:00 MEZ zählt nur 19:00–20:00 = 60
        self.assertEqual(self.dauer(zeit(SAMSTAG_27, 19, 0, MESZ), zeit(HERBST_27, 3, 0, MEZ), **UEBER_NACHT)["gebucht_min"], 60)

    def test_fruehjahr_2026_gegenprobe(self):
        # 29.03.2026 00:30 MEZ = 23:30 UTC bis 03:30 MESZ = 01:30 UTC = 120
        self.assertEqual(self.dauer(zeit(date(2026, 3, 29), 0, 30, MEZ), zeit(date(2026, 3, 29), 3, 30, MESZ))["gebucht_min"], 120)

    def test_fruehjahr_2027_gegenprobe(self):
        # 28.03.2027 01:00 MEZ = 00:00 UTC bis 04:00 MESZ = 02:00 UTC = 120
        self.assertEqual(self.dauer(zeit(date(2027, 3, 28), 1, 0, MEZ), zeit(date(2027, 3, 28), 4, 0, MESZ), **OHNE)["gebucht_min"], 120)


class HerbstZweiteUhr(Uhr):
    """Nach einem Eintrag über die Rückstellung darf eine zweite Uhr ab dem echten Ende beginnen."""

    def test_zweite_uhr_nach_dem_echten_ende(self):
        # 00:30 MESZ bis 02:30 MEZ (= 01:30 UTC, 180) gebucht; neue Uhr 02:45 MEZ (= 01:45 UTC, danach) bis 03:45 MEZ = 60.
        self.assertEqual(self.dauer(zeit(HERBST_27, 0, 30, MESZ), zeit(HERBST_27, 2, 30, MEZ), **OHNE)["gebucht_min"], 180)
        stempel.start(self.db, "dst", zeit(HERBST_27, 2, 45, MEZ))
        self.assertEqual(stempel.stop(self.db, zeit(HERBST_27, 3, 45, MEZ))["gebucht_min"], 60)

    def test_zweite_uhr_nach_der_wanduhr_des_eintrags(self):
        # 01:00 MESZ bis 03:00 MEZ = 23:00 bis 02:00 UTC = 180; neue Uhr ab 03:00 MEZ berührt nur, bis 04:00 MEZ = 60
        self.assertEqual(self.dauer(zeit(HERBST_27, 1, 0, MESZ), zeit(HERBST_27, 3, 0, MEZ), **OHNE)["gebucht_min"], 180)
        stempel.start(self.db, "dst", zeit(HERBST_27, 3, 0, MEZ))
        self.assertEqual(stempel.stop(self.db, zeit(HERBST_27, 4, 0, MEZ))["gebucht_min"], 60)


class HerbstLiveGegen(Uhr):
    """Live-Werte der laufenden Uhr gleich dem, was „Gehen“ jetzt bucht."""

    def live_und_gebucht(self, beginn: datetime, jetzt: datetime, **regel) -> tuple:
        """(abgelesener Live-Wert, Sekunden seit Beginn, gebuchte Minuten) einer Uhr ab beginn, abgefragt und gestoppt bei jetzt."""
        konfig.setzen(regel)
        stempel.start(self.db, "dst", beginn)
        antwort = stempel.status(self.db, jetzt)
        return abgelesen(antwort), antwort["sekunden"], stempel.stop(self.db, jetzt)["gebucht_min"]

    def test_beginn_in_der_ersten_doppelten_stunde(self):
        # 01:45 MESZ = 23:45 UTC, jetzt 02:15 MEZ = 01:15 UTC: 90 Minuten, 5400 Sekunden
        self.assertEqual(self.live_und_gebucht(zeit(HERBST_27, 1, 45, MESZ), zeit(HERBST_27, 2, 15, MEZ), **OHNE), (90, 5400, 90))

    def test_regelarbeitszeit_ab_ein_uhr(self):
        # Regelarbeitszeit ab 01:00 MESZ = 23:00 UTC, Uhr ab 00:30 MESZ, jetzt 02:30 MEZ = 01:30 UTC: 150
        self.assertEqual(self.live_und_gebucht(zeit(HERBST_27, 0, 30, MESZ), zeit(HERBST_27, 2, 30, MEZ), regelzeit=[60, 1200])[::2], (150, 150))

    def test_null_minuten_in_der_doppelten_stunde(self):
        # Kommen und jetzt in derselben Minute 02:10 MEZ: 0
        self.assertEqual(self.live_und_gebucht(zeit(HERBST_27, 2, 10, MEZ), zeit(HERBST_27, 2, 10, MEZ), **OHNE)[::2], (0, 0))

    def test_ueber_mitternacht(self):
        # Sa 23:30 MESZ bis So 02:30 MEZ = 240
        self.assertEqual(self.live_und_gebucht(zeit(SAMSTAG_27, 23, 30, MESZ), zeit(HERBST_27, 2, 30, MEZ), **OHNE, **UEBER_NACHT)[::2],
                         (240, 240))

    def test_grenze_10h_2026(self):
        # 25.10.2026 ab 00:00 MESZ = 22:00 UTC: 600 netto + 30 Pause = 630 echte Minuten = 08:30 UTC = 09:30 MEZ
        stempel.start(self.db, "dst", zeit(HERBST_26, 0, 0, MESZ))
        self.assertEqual(stempel.status(self.db, zeit(HERBST_26, 3, 0, MEZ))["grenze_10h_um"], "2026-10-25T09:30:00")

    def test_fruehjahr_live_gegenprobe(self):
        # 28.03.2027 01:00 MEZ bis 04:00 MESZ = 120
        self.assertEqual(self.live_und_gebucht(zeit(date(2027, 3, 28), 1, 0, MEZ), zeit(date(2027, 3, 28), 4, 0, MESZ), **OHNE)[::2], (120, 120))


if __name__ == "__main__":
    unittest.main()
