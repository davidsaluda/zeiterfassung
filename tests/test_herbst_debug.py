# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team herbst: In der Herbstnacht zählt die Stempeluhr die tatsächlich gearbeitete Zeit (Weltzeit-Differenz), auch bei
Beginn vor 01:00 und in der doppelten Stunde; die Regelarbeitszeit gilt weiter nach der Wanduhr. Die Live-Werte der laufenden Uhr (GET /api/stempel,
Kacheln, Quote) zeigen dasselbe, was „Gehen“ in dem Moment bucht. Deutsche Ortszeit erfunden (unabhängig vom Testrechner): Sommerzeit endet
25.10.2026 und 31.10.2027 um 03:00 MESZ (die Uhr springt auf 02:00 MEZ), beginnt 28.03.2027 um 02:00 MEZ. Erwartungen von Hand gerechnet.
Nur Wegwerf-Datenbanken."""
import calendar
import json
import shutil
import subprocess
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from daten import konfig, stempel
from tests.test_gegen_jahreswechsel_debug import MESZ, MEZ, Uhr, deutsche_ortszeit
from tests.test_webapp import js_auszug, lesen

HERBST_2026, HERBST_2027, FRUEHJAHR_2027 = date(2026, 10, 25), date(2027, 10, 31), date(2027, 3, 28)
OHNE_REGELZEIT = {"regelzeit_an": False}


def letzter_sonntag(jahr: int, monat: int) -> date:
    """Letzter Sonntag des Monats (Tag der Zeitumstellung in Mitteleuropa)."""
    tag = max(w[calendar.SUNDAY] for w in calendar.monthcalendar(jahr, monat))
    return date(jahr, monat, tag)


def um(tag: date, stunde: int, minute: int, zone) -> datetime:
    """Zeitpunkt am Tag tag zur Wanduhr stunde:minute mit Versatz zone."""
    return datetime(tag.year, tag.month, tag.day, stunde, minute, tzinfo=zone)


def live_wert(antwort: dict) -> int:
    """Zuwachs des Tagesist aus den Live-Stücken von status bei der vergangenen Minute, so wie die Oberfläche ihn abliest (stempeluhr.js)."""
    i = antwort["sekunden"] // 60
    von, wert, steigung = [x for x in antwort["live"] if x[0] <= i][-1]
    return wert + steigung * (i - von)


class Umstellungstage(unittest.TestCase):
    """Die festen Tage der Tests sind wirklich die Umstellungstage."""

    def test_tage(self):
        self.assertEqual((letzter_sonntag(2026, 10), letzter_sonntag(2027, 10), letzter_sonntag(2027, 3)), (HERBST_2026, HERBST_2027, FRUEHJAHR_2027))


class HerbstGehen(Uhr):
    """„Gehen“ in der Herbstnacht bucht die echten Minuten."""

    def test_2026_beginn_vor_ein_uhr(self):
        # 25.10.2026 liegt vor regeln.KAPPZEIT_AB (keine Regelarbeitszeit): 00:30 MESZ = 22:30 UTC, 04:00 MEZ = 03:00 UTC = 270, unter 6 h keine Pause
        self.assertEqual(self.dauer(um(HERBST_2026, 0, 30, MESZ), um(HERBST_2026, 4, 0, MEZ))["gebucht_min"], 270)

    def test_2026_beginn_um_mitternacht(self):
        # 00:00 MESZ = 22:00 UTC, 03:30 MEZ = 02:30 UTC = 270 (bisher 210: die ganze erste Stunde fiel weg)
        self.assertEqual(self.dauer(um(HERBST_2026, 0, 0, MESZ), um(HERBST_2026, 3, 30, MEZ))["gebucht_min"], 270)

    def test_2026_ende_im_zweiten_durchlauf_der_doppelten_stunde(self):
        # 00:30 MESZ = 22:30 UTC, 02:30 MEZ = 01:30 UTC = 180
        self.assertEqual(self.dauer(um(HERBST_2026, 0, 30, MESZ), um(HERBST_2026, 2, 30, MEZ))["gebucht_min"], 180)

    def test_2026_ende_im_ersten_durchlauf_unveraendert(self):
        # 00:30 bis 02:30 MESZ, beide vor der Rückstellung = 120
        self.assertEqual(self.dauer(um(HERBST_2026, 0, 30, MESZ), um(HERBST_2026, 2, 30, MESZ))["gebucht_min"], 120)

    def test_2027_ohne_regelarbeitszeit(self):
        # 31.10.2027, Regelarbeitszeit aus: 00:30 MESZ bis 04:00 MEZ = 270
        self.assertEqual(self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 4, 0, MEZ), **OHNE_REGELZEIT)["gebucht_min"], 270)

    def test_2027_regelarbeitszeit_ab_mitternacht(self):
        # Regelarbeitszeit 00:00 bis 20:00: nichts ist Kappzeit, also 270 wie ohne
        self.assertEqual(self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 4, 0, MEZ), regelzeit=[0, 1200])["gebucht_min"], 270)

    def test_2027_regelarbeitszeit_ab_werk_ohne_freigabe(self):
        # Regelarbeitszeit 06:00 bis 20:00 nach der Wanduhr: 00:30 MESZ bis 07:00 MEZ, es zählt nur 06:00–07:00 MEZ = 60
        self.assertEqual(self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 7, 0, MEZ))["gebucht_min"], 60)

    def test_2027_regelarbeitszeit_ab_werk_mit_freigabe(self):
        # die Freigabe gilt nur für die Tagesgrenze; Zeit vor 06:00 bleibt Kappzeit = 60
        konfig.setzen({})
        stempel.start(self.db, "dst", um(HERBST_2027, 0, 30, MESZ))
        self.assertEqual(stempel.stop(self.db, um(HERBST_2027, 7, 0, MEZ), freigabe=True)["gebucht_min"], 60)

    def test_2027_regelarbeitszeit_ab_ein_uhr(self):
        # Regelarbeitszeit ab 01:00: 00:30–01:00 MESZ ist Kappzeit (30), 01:00 MESZ = 23:00 UTC bis 04:00 MEZ = 03:00 UTC zählt = 240
        self.assertEqual(self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 4, 0, MEZ), regelzeit=[60, 1200])["gebucht_min"], 240)

    def test_2027_regelarbeitszeit_ab_halb_eins(self):
        # Regelarbeitszeit ab 00:45: 00:30–00:45 MESZ ist Kappzeit (15), 00:45 MESZ = 22:45 UTC bis 04:00 MEZ = 03:00 UTC zählt = 255
        self.assertEqual(self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 4, 0, MEZ), regelzeit=[45, 1200])["gebucht_min"], 255)

    def test_2026_gebucht_mit_gehen_nach_der_wanduhr(self):
        # 01:00 MESZ bis 04:00 MEZ = 240: der Eintrag steht in echten Minuten (Gehen 04:00 MEZ = 300 ab Mitternacht), so stößt eine zweite Uhr ab 04:00 MEZ nicht an
        self.dauer(um(HERBST_2026, 1, 0, MESZ), um(HERBST_2026, 4, 0, MEZ))
        t = next(x for x in self.db.tage(2026) if x.datum == HERBST_2026)
        self.assertEqual((t.dst, [e[2] for e in stempel.eintraege(self.db, t)]), (240, [300]))
        self.assertEqual(self.dauer(um(HERBST_2026, 4, 0, MEZ), um(HERBST_2026, 5, 0, MEZ))["gebucht_min"], 60)

    def test_null_minuten_vor_ein_uhr(self):
        # Kommen und Gehen in derselben Minute 00:30 MESZ = 0
        self.assertEqual(self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 0, 30, MESZ), **OHNE_REGELZEIT)["gebucht_min"], 0)

    def test_ueber_mitternacht_in_die_herbstnacht(self):
        # Sa 30.10.2027 23:00 MESZ = 21:00 UTC bis So 31.10. 04:00 MEZ = 03:00 UTC = 360, genau 6 h: keine Pause; gebucht auf den Samstag
        r = self.dauer(um(date(2027, 10, 30), 23, 0, MESZ), um(HERBST_2027, 4, 0, MEZ), **OHNE_REGELZEIT, **{konfig.MITTERNACHT_REGEL: True})
        self.assertEqual((r["gebucht_min"], r["gebucht_datum"]), (360, "2027-10-30"))

    def test_fruehjahr_gegenprobe_ohne_regelarbeitszeit(self):
        # 28.03.2027 01:30 MEZ = 00:30 UTC bis 03:30 MESZ = 01:30 UTC = 60 (die Wanduhr zeigt 2 Stunden)
        self.assertEqual(self.dauer(um(FRUEHJAHR_2027, 1, 30, MEZ), um(FRUEHJAHR_2027, 3, 30, MESZ), **OHNE_REGELZEIT)["gebucht_min"], 60)

    def test_fruehjahr_gegenprobe_mit_regelarbeitszeit(self):
        # 01:30 MEZ bis 07:00 MESZ: es zählt 06:00–07:00 MESZ nach der Wanduhr = 60
        self.assertEqual(self.dauer(um(FRUEHJAHR_2027, 1, 30, MEZ), um(FRUEHJAHR_2027, 7, 0, MESZ))["gebucht_min"], 60)


class HerbstLive(Uhr):
    """Die Live-Werte der laufenden Uhr zeigen in jeder Minute, was „Gehen“ jetzt bucht, auch in der Umstellungsnacht."""

    def vergleich(self, beginn: datetime, jetzt: datetime, **regel) -> tuple:
        """(Live-Wert bei jetzt, was „Gehen“ jetzt bucht) für eine Uhr ab beginn unter den Regeln regel."""
        konfig.setzen(regel)
        stempel.start(self.db, "dst", beginn)
        live = live_wert(stempel.status(self.db, jetzt))
        return live, stempel.stop(self.db, jetzt)["gebucht_min"]

    def test_herbst_ohne_regelarbeitszeit_an_jeder_stelle(self):
        # vor der Rückstellung, beide Durchläufe der doppelten Stunde, nach 03:00 und nach 06:00
        for jetzt, erwartet in ((um(HERBST_2027, 1, 30, MESZ), 60), (um(HERBST_2027, 2, 30, MESZ), 120), (um(HERBST_2027, 2, 30, MEZ), 180),
                                (um(HERBST_2027, 4, 0, MEZ), 270), (um(HERBST_2027, 7, 0, MEZ), 420)):
            with self.subTest(jetzt=jetzt.isoformat()):
                self.setUp()
                live, gebucht = self.vergleich(um(HERBST_2027, 0, 30, MESZ), jetzt, **OHNE_REGELZEIT)
                self.assertEqual((live, gebucht), (erwartet, erwartet))

    def test_herbst_mit_regelarbeitszeit(self):
        # Regelarbeitszeit ab Werk: vor 06:00 MEZ nichts, 07:00 MEZ = 60
        for jetzt, erwartet in ((um(HERBST_2027, 2, 30, MEZ), 0), (um(HERBST_2027, 7, 0, MEZ), 60)):
            with self.subTest(jetzt=jetzt.isoformat()):
                self.setUp()
                self.assertEqual(self.vergleich(um(HERBST_2027, 0, 30, MESZ), jetzt), (erwartet, erwartet))

    def test_fruehjahr_gegenprobe(self):
        # 01:30 MEZ bis 03:30 MESZ = 60; mit Regelarbeitszeit 01:30 MEZ bis 07:00 MESZ = 60
        self.assertEqual(self.vergleich(um(FRUEHJAHR_2027, 1, 30, MEZ), um(FRUEHJAHR_2027, 3, 30, MESZ), **OHNE_REGELZEIT), (60, 60))
        self.setUp()
        self.assertEqual(self.vergleich(um(FRUEHJAHR_2027, 1, 30, MEZ), um(FRUEHJAHR_2027, 7, 0, MESZ)), (60, 60))

    def test_beginn_im_zweiten_durchlauf_der_doppelten_stunde(self):
        # Uhr ab 02:30 MEZ (die Wanduhr zeigt die Stunde zum zweiten Mal), Regelarbeitszeit ab 03:00: um 02:50 MEZ zählt noch nichts
        self.assertEqual(self.vergleich(um(HERBST_2027, 2, 30, MEZ), um(HERBST_2027, 2, 50, MEZ), regelzeit=[180, 1200]), (0, 0))

    def test_ueber_mitternacht_in_die_herbstnacht(self):
        # Sa 30.10.2027 23:00 MESZ bis So 04:00 MEZ = 360 echte Minuten, live wie gebucht
        self.assertEqual(self.vergleich(um(date(2027, 10, 30), 23, 0, MESZ), um(HERBST_2027, 4, 0, MEZ), **OHNE_REGELZEIT,
                                        **{konfig.MITTERNACHT_REGEL: True}), (360, 360))

    def test_fruehjahr_luecke_wie_python(self):
        # Ortszeit wie CPython unter Windows: die fehlende Wanduhr 02:30 kommt als 03:30 MESZ zurück. Uhr ab 01:30 MEZ, Regelarbeitszeit ab 03:30:
        # um 03:45 MESZ zählt 03:30–03:45 = 15, live wie gebucht
        def wie_python(wand):
            """Rechnet die Wanduhr wie Python um: in der Lücke der Frühjahrsnacht eine Stunde vor, sonst deutsche Ortszeit."""
            luecke = datetime(2027, 3, 28, 2) <= wand.replace(tzinfo=None, fold=0) < datetime(2027, 3, 28, 3)
            return (wand + timedelta(hours=1)).replace(tzinfo=MESZ, fold=0) if luecke else deutsche_ortszeit(wand)
        with mock.patch.object(stempel, "_ortszeit", wie_python):
            self.assertEqual(self.vergleich(um(FRUEHJAHR_2027, 1, 30, MEZ), um(FRUEHJAHR_2027, 3, 45, MESZ), regelzeit=[210, 1200]), (15, 15))

    def test_tagesgrenze_erreicht_nach_der_wanduhr(self):
        # ohne Regelarbeitszeit, Tagesgrenze 10 h netto: 600 + 30 Pause = 630 echte Minuten ab 22:30 UTC = 09:00 UTC = 10:00 MEZ
        konfig.setzen(OHNE_REGELZEIT)
        stempel.start(self.db, "dst", um(HERBST_2027, 0, 30, MESZ))
        antwort = stempel.status(self.db, um(HERBST_2027, 4, 0, MEZ))
        self.assertEqual((antwort["start"], antwort["grenze_10h_um"]), ("2027-10-31T00:30:00", "2027-10-31T10:00:00"))

    def test_gehen_jetzt_und_tagesziel(self):
        # Kacheln und Quote fragen mit der Wanduhr ohne Versatz: 04:00 (MEZ) nach Beginn 00:30 MESZ = 270 echte Minuten
        konfig.setzen(OHNE_REGELZEIT)
        stempel.start(self.db, "dst", um(HERBST_2027, 0, 30, MESZ))
        jetzt = datetime(2027, 10, 31, 4, 0)
        self.assertEqual(stempel.gehen_jetzt(self.db, jetzt, HERBST_2027), (0, 270))
        self.assertEqual(stempel.tagesziel(self.db, jetzt, HERBST_2027)[1], 270)

    def test_normaler_tag_unveraendert(self):
        # Mo 01.11.2027 08:00 bis 12:00 MEZ = 240, live wie gebucht; ohne Versatz ebenso
        self.assertEqual(self.vergleich(um(date(2027, 11, 1), 8, 0, MEZ), um(date(2027, 11, 1), 12, 0, MEZ)), (240, 240))
        self.setUp()
        self.assertEqual(self.vergleich(datetime(2027, 11, 2, 8, 0), datetime(2027, 11, 2, 12, 0)), (240, 240))


AZOREN_SOMMER, AZOREN_WINTER = timezone(timedelta(0)), timezone(timedelta(hours=-1))
AZOREN_AUS = datetime(2027, 10, 31, 1, 0)                   # erfunden wie die Azoren: 01:00 Sommerzeit springt auf 00:00, doppelt ist 00:00 bis 01:00


def azoren_ortszeit(wand: datetime) -> datetime:
    """Wanduhr ohne Versatz in einer Zone, die im Herbst um 01:00 auf 00:00 zurückstellt (nicht Mitteleuropa); in der doppelten Stunde fold=1 Winterzeit."""
    w = wand.replace(tzinfo=None, fold=0)
    doppelt = AZOREN_AUS - timedelta(hours=1) <= w < AZOREN_AUS
    return w.replace(tzinfo=AZOREN_WINTER if w >= AZOREN_AUS or (doppelt and wand.fold) else AZOREN_SOMMER)


class HerbstEchteAchse(Uhr):
    """Runde 2: Einträge in echten Minuten, Anzeige in der Wanduhr, Regelarbeitszeit (erster Durchlauf) auf derselben Achse."""

    def tag(self, d: date):
        """Der gespeicherte Tag d."""
        return next(x for x in self.db.tage(d.year) if x.datum == d)

    def angezeigt(self, d: date) -> list:
        """[(Kommen, Gehen)] der Einträge des Tages d, wie die Seite Tag sie zeigt."""
        z = stempel.mit_eintraegen(self.db, {"tage": [{"datum": d.isoformat()}]}, "hhmm", seite_tag=True)["tage"][0]
        return [(e["kommen"], e["gehen"]) for e in z["eintraege"]]

    def test_kommen_vor_ein_uhr_steht_als_echte_zeit(self):
        # 00:30 MESZ bis 02:30 MEZ = 180; angezeigt wird die Wanduhr 00:30–02:30, nicht 00:00–03:00
        self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 2, 30, MEZ), **OHNE_REGELZEIT)
        self.assertEqual((self.tag(HERBST_2027).dst, self.angezeigt(HERBST_2027)), (180, [("00:30", "02:30")]))

    def test_formular_unveraendert_speichern_behaelt_die_minuten(self):
        # derselbe Eintrag unverändert im Formular gespeichert: weiter 180 (der zweite Durchlauf von 02:30 bleibt)
        self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 2, 30, MEZ), **OHNE_REGELZEIT)
        bisher = stempel.einzeln(self.db, self.tag(HERBST_2027))
        r = stempel.bloecke([{"art": "dst", "kommen": "00:30", "gehen": "02:30", "pause": ""}], HERBST_2027, bisher=bisher)
        self.assertEqual(r[3] + r[4], 180)

    def test_formular_unveraendert_in_der_doppelten_stunde(self):
        # 02:45 Sommerzeit bis 02:15 Winterzeit (30, die Wanduhr läuft rückwärts), danach 02:20 bis 03:20 Winterzeit (60): unverändert gespeichert bleibt beides
        konfig.setzen(OHNE_REGELZEIT)
        stempel.start(self.db, "dst", um(HERBST_2027, 2, 45, MESZ))
        stempel.stop(self.db, um(HERBST_2027, 2, 15, MEZ))
        stempel.start(self.db, "ho", um(HERBST_2027, 2, 20, MEZ))
        stempel.stop(self.db, um(HERBST_2027, 3, 20, MEZ))
        bisher = stempel.einzeln(self.db, self.tag(HERBST_2027))
        r = stempel.bloecke([{"art": "dst", "kommen": "02:45", "gehen": "02:15", "pause": ""}, {"art": "ho", "kommen": "02:20", "gehen": "03:20", "pause": ""}],
                            HERBST_2027, bisher=bisher)
        self.assertEqual((r[3], r[4]), (60, 30))

    def test_formular_eine_stunde_bei_gleicher_wanduhr(self):
        # 02:15 Sommerzeit bis 02:15 Winterzeit = 60, unverändert gespeichert bleibt 60
        self.dauer(um(HERBST_2027, 2, 15, MESZ), um(HERBST_2027, 2, 15, MEZ), **OHNE_REGELZEIT)
        bisher = stempel.einzeln(self.db, self.tag(HERBST_2027))
        r = stempel.bloecke([{"art": "dst", "kommen": "02:15", "gehen": "02:15", "pause": ""}], HERBST_2027, bisher=bisher)
        self.assertEqual(r[4], 60)

    def test_kommen_gehen_von_hand_ueber_die_umstellung_behaelt_die_zeiten(self):
        # PUT /api/tag mit Kommen 01:00 und Gehen 05:00 (erster Durchlauf): echt 01:00 MESZ bis 05:00 MEZ = 300, unter 6 h keine Pause;
        # Kommen und Gehen bleiben sichtbar (als Eintrag), auch wenn die Tageszeile ohne Uhrzeit steht
        from routen import routen_zeiten
        konfig.setzen(OHNE_REGELZEIT)
        routen_zeiten.tag_speichern(self.db, {"datum": HERBST_2027.isoformat(), "art": "", "kommen": "01:00", "gehen": "05:00", "pause": "", "ort": "dst"})
        self.assertEqual((self.tag(HERBST_2027).dst, self.angezeigt(HERBST_2027)), (300, [("01:00", "05:00")]))

    def test_kappzeit_vor_ab_werk_in_echten_minuten(self):
        # Regelarbeitszeit ab Werk 06:00: 00:30 MESZ = 22:30 UTC bis 06:00 MEZ = 05:00 UTC = 390 Kappzeit vor, gezählt 06:00–06:30 = 30
        konfig.setzen({})
        stempel.start(self.db, "dst", um(HERBST_2027, 0, 30, MESZ))
        self.assertEqual(stempel.stop(self.db, um(HERBST_2027, 6, 30, MEZ), freigabe=True)["gebucht_min"], 30)
        self.assertEqual(stempel.kappzeit(self.db, self.tag(HERBST_2027))["vor"], 390)

    def test_regelarbeitszeit_in_der_doppelten_stunde_meint_den_ersten_durchlauf(self):
        # Regelarbeitszeit ab 02:30 = 02:30 MESZ = 00:30 UTC; Uhr 02:00 MESZ bis 04:00 MEZ = 03:00 UTC: gezählt 150, Kappzeit vor 30
        self.dauer(um(HERBST_2027, 2, 0, MESZ), um(HERBST_2027, 4, 0, MEZ), regelzeit=[150, 1200])
        t = self.tag(HERBST_2027)
        self.assertEqual((t.dst, stempel.kappzeit(self.db, t)["vor"]), (150, 30))

    def test_beginn_im_zweiten_durchlauf_nach_dem_regelbeginn(self):
        # Regelarbeitszeit ab 02:30 (erster Durchlauf); Uhr 02:10 MEZ (zweiter Durchlauf, danach) bis 03:10 MEZ: nichts ist Kappzeit = 60
        self.assertEqual(self.dauer(um(HERBST_2027, 2, 10, MEZ), um(HERBST_2027, 3, 10, MEZ), regelzeit=[150, 1200])["gebucht_min"], 60)

    def test_regelarbeitszeit_ab_zwei_uhr_mit_arbeit_bis_kurz_davor(self):
        # Regelarbeitszeit 01:00 bis 02:00 (erster Durchlauf): Uhr 00:30 MESZ bis 02:55 MEZ zählt 01:00–02:00 MESZ = 60
        self.assertEqual(self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 2, 55, MEZ), regelzeit=[60, 120])["gebucht_min"], 60)

    def test_gehen_von_hand_in_der_doppelten_stunde(self):
        # Beginn 02:10 MEZ, um 02:50 MEZ „Gehen 02:40“ von Hand: der zuletzt vergangene Durchlauf, 02:40 MEZ = 30
        konfig.setzen(OHNE_REGELZEIT)
        stempel.start(self.db, "dst", um(HERBST_2027, 2, 10, MEZ))
        self.assertEqual(stempel.stop(self.db, um(HERBST_2027, 2, 50, MEZ), ende="02:40")["gebucht_min"], 30)

    def test_vorschlag_im_ersten_durchlauf_bucht_ihn(self):
        # Uhr ab 00:30 Sommerzeit; Vorschlag 02:40 im ersten Durchlauf (130 echte Minuten), gebucht erst um 03:10 Winterzeit:
        # mit ende_min 130 zählt der erste Durchlauf (130), ohne den Hinweis der zuletzt vergangene (02:40 Winterzeit = 190)
        konfig.setzen(OHNE_REGELZEIT)
        stempel.start(self.db, "dst", um(HERBST_2027, 0, 30, MESZ))
        self.assertEqual(stempel.stop(self.db, um(HERBST_2027, 3, 10, MEZ), ende="02:40", ende_min=130)["gebucht_min"], 130)
        stempel.start(self.db, "dst", um(HERBST_2027, 4, 0, MEZ))
        self.assertEqual(stempel.stop(self.db, um(HERBST_2027, 5, 0, MEZ), ende="04:30", ende_min=45)["gebucht_min"], 30)   # passt nicht zum Text: gilt der Text

    def test_kommen_von_hand_nach_dem_echten_ende(self):
        # 00:30 MESZ bis 02:30 MEZ gebucht; um 03:10 MEZ „Kommen 02:45“ von Hand meint 02:45 MEZ (vergangen, nach dem Eintrag) bis 03:10 = 25
        self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 2, 30, MEZ), **OHNE_REGELZEIT)
        stempel.start(self.db, "dst", um(HERBST_2027, 3, 10, MEZ), beginn="02:45")
        self.assertEqual(stempel.stop(self.db, um(HERBST_2027, 3, 10, MEZ))["gebucht_min"], 25)

    def test_wanduhr_sprung_fuer_den_vorschlag(self):
        # Uhr ab 00:30 MESZ: ab echter Minute 150 (03:00 MESZ = 02:00 MEZ) zeigt die Wanduhr 60 Minuten weniger
        konfig.setzen(OHNE_REGELZEIT)
        stempel.start(self.db, "dst", um(HERBST_2027, 0, 30, MESZ))
        self.assertEqual(stempel.status(self.db, um(HERBST_2027, 1, 0, MESZ))["sprung"], [150, -60])

    def test_ohne_umstellung_kein_sprung(self):
        stempel.start(self.db, "dst", datetime(2027, 11, 2, 8, 0, tzinfo=MEZ))
        self.assertNotIn("sprung", stempel.status(self.db, datetime(2027, 11, 2, 9, 0, tzinfo=MEZ)))   # Form der Antwort wie bisher


class AndereZone(Uhr):
    """Die doppelte Stunde folgt der Zone (hier Rückstellung 01:00 auf 00:00), nicht einer festen Uhrzeit."""

    def setUp(self):
        """Rechnet mit der Ortszeit der Azoren statt der deutschen."""
        super().setUp()
        p = mock.patch.object(stempel, "_ortszeit", azoren_ortszeit)
        p.start()
        self.addCleanup(p.stop)

    def test_regelarbeitszeit_nach_der_doppelten_stunde(self):
        # 00:30 Sommer = 00:30 UTC bis 02:00 Winter = 03:00 UTC; Regelarbeitszeit ab 01:30 (nur einmal, Winter) = 02:30 UTC: gezählt 30
        d = AZOREN_AUS.date()
        self.assertEqual(self.dauer(um(d, 0, 30, AZOREN_SOMMER), um(d, 2, 0, AZOREN_WINTER), regelzeit=[90, 1200])["gebucht_min"], 30)

    def test_ohne_regelarbeitszeit_echte_minuten(self):
        # 00:30 Sommer bis 00:30 Winter = 60
        d = AZOREN_AUS.date()
        self.assertEqual(self.dauer(um(d, 0, 30, AZOREN_SOMMER), um(d, 0, 30, AZOREN_WINTER), **OHNE_REGELZEIT)["gebucht_min"], 60)


class GespeichertesFormat(Uhr):
    """Runde 2: gespeicherte Einträge. Am Umstellungstag und am Tag davor (wandsprung) mit Merkmal ECHT (echte Minuten), sonst fünf Felder wie ältere Fassungen; alte Listen
    (fünf Felder, Wanduhr) gelten im ersten Durchlauf; ein kaputtes Merkmal gibt keine Einträge, nie einen Fehler."""

    def roh(self, d: date) -> list:
        """Gespeicherte Einträge des Tages d, wie sie im Sync und in der Sicherung stehen."""
        return json.loads(self.db.meta_lesen(stempel.EINTRAEGE_META.format(d.isoformat()), "[]"))

    def test_umstellungstag_mit_merkmal(self):
        self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 2, 30, MEZ), **OHNE_REGELZEIT)
        self.assertEqual(self.roh(HERBST_2027), [["dst", 30, 210, 0, 180, stempel.ECHT]])

    def test_anderer_tag_wie_aeltere_fassungen(self):
        self.dauer(datetime(2027, 11, 2, 8, 0, tzinfo=MEZ), datetime(2027, 11, 2, 9, 0, tzinfo=MEZ), **OHNE_REGELZEIT)
        self.assertEqual(self.roh(date(2027, 11, 2)), [["dst", 480, 540, 0, 60]])

    def test_alte_liste_am_umstellungstag_in_der_wanduhr(self):
        # ältere Fassung: 08:00–09:00 als Wanduhr, ohne Merkmal; auf der Achse 08:00 MEZ = 540 echte Minuten, gezeigt weiter 08:00–09:00
        self.db.tag_setzen(HERBST_2027, 0, 60, "", "", 0, "", 0, 480, 540, 0, meta=(stempel.EINTRAEGE_META.format(HERBST_2027.isoformat()),
                                                                                   json.dumps([["dst", 480, 540, 0, 60]])))
        t = next(x for x in self.db.tage(2027) if x.datum == HERBST_2027)
        self.assertEqual(stempel.eintraege(self.db, t), [["dst", 540, 600, 0, 60]])
        z = stempel.mit_eintraegen(self.db, {"tage": [{"datum": HERBST_2027.isoformat()}]}, "hhmm", seite_tag=True)["tage"][0]
        self.assertEqual([(e["kommen"], e["gehen"]) for e in z["eintraege"]], [("08:00", "09:00")])

    def test_kaputtes_merkmal_keine_eintraege(self):
        for wert in (["dst", 30, 210, 0, 180, 2], ["dst", 30, 210, 0, 180, "1"], ["dst", 30, 210, 0, 180, 1, 1]):
            with self.subTest(wert=wert):
                self.db.tag_setzen(HERBST_2027, 0, 180, "", "", 0, "", 0, -1, -1, 0,
                                   meta=(stempel.EINTRAEGE_META.format(HERBST_2027.isoformat()), json.dumps([wert])))
                t = next(x for x in self.db.tage(2027) if x.datum == HERBST_2027)
                self.assertEqual(stempel.eintraege(self.db, t), [])

    def test_papierkorb_behaelt_die_echten_minuten(self):
        # Eintrag 00:30 MESZ–02:30 MEZ, Tag geleert, aus dem Papierkorb zurück: wieder 180 Minuten auf der Achse
        from daten import papierkorb
        self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 2, 30, MEZ), **OHNE_REGELZEIT)
        t = next(x for x in self.db.tage(2027) if x.datum == HERBST_2027)
        vorher = stempel.eintraege(self.db, t)
        self.assertTrue(papierkorb.ablegen(self.db, HERBST_2027.isoformat(), {"art": ""}, None, vorher, 0))
        with self.db._c() as c:
            gespeichert = json.loads(c.execute("SELECT eintraege FROM papierkorb").fetchone()[0])
        self.assertEqual((gespeichert, stempel.gelesen(HERBST_2027, gespeichert)), ([["dst", 30, 210, 0, 180, stempel.ECHT]], vorher))


class RegelnAchse(unittest.TestCase):
    """regeln.tag_rechnen mit achse: die Grenzen der Regelarbeitszeit (Wanduhr) kommen auf die Achse der Einträge; ohne achse wie bisher."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_mit_und_ohne_achse(self):
        from kern import regeln
        tag = HERBST_2027                                    # Regeln ab Werk: Regelarbeitszeit 06:00–20:00
        eintrag = [["ho", 30, 450, 0, 0]]                   # 00:30 bis 06:30 Winterzeit auf der Achse (06:00 Winterzeit = 420)
        liste, kapp = regeln.tag_rechnen(eintrag, tag, False, lambda w: w + 60 if w >= 180 else w)
        self.assertEqual((liste[0][4], kapp["vor"]), (30, 390))
        liste, kapp = regeln.tag_rechnen(eintrag, tag, False)
        self.assertEqual((liste[0][4], kapp["vor"]), (90, 330))


class Runde3(Uhr):
    """Runde 3: Tageszeile mit Uhrzeiten (Wanduhr) über die Umstellung, Sammel-Import auf der Achse, Achse und echte Minuten für die Vorschau."""

    def tag(self, d: date):
        """Der gespeicherte Tag d."""
        return next(x for x in self.db.tage(d.year) if x.datum == d)

    def test_tageszeile_zeigt_die_wanduhr(self):
        # 00:30 MESZ bis 02:30 MEZ: Tageszeile 00:30–02:30, Pause 0 (180 Minuten Arbeit), die Einträge passen weiter
        self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 2, 30, MEZ), **OHNE_REGELZEIT)
        t = self.tag(HERBST_2027)
        self.assertEqual((t.kommen, t.gehen, t.pause, t.dst), (30, 150, 0, 180))
        self.assertEqual(stempel.eintraege(self.db, t), [["dst", 30, 210, 0, 180]])

    def test_tageszeile_fruehjahr(self):
        # 28.03.2027 01:30 MEZ bis 07:00 MESZ = 270 echt: Tageszeile 01:30–07:00, Pause 0
        self.dauer(um(FRUEHJAHR_2027, 1, 30, MEZ), um(FRUEHJAHR_2027, 7, 0, MESZ), **OHNE_REGELZEIT)
        t = self.tag(FRUEHJAHR_2027)
        self.assertEqual((t.kommen, t.gehen, t.pause, t.dst), (90, 420, 0, 270))

    def test_sammel_import_auf_der_achse(self):
        # Import 01:00–05:00 am 31.10.2027 (erster Durchlauf): 01:00 MESZ bis 05:00 MEZ = 300, Tageszeile 01:00–05:00
        from routen import routen_zeiten
        konfig.setzen(OHNE_REGELZEIT)
        routen_zeiten.tage_import(self.db, {"tage": [{"datum": HERBST_2027.isoformat(), "art": "", "kommen": "01:00", "gehen": "05:00", "pause": "", "ort": "ho"}]})
        t = self.tag(HERBST_2027)
        self.assertEqual((t.kommen, t.gehen, t.pause, t.ho), (60, 300, 0, 300))

    def test_tagesantwort_mit_achse_und_echten_minuten(self):
        # die Oberfläche bekommt den Wanduhr-Sprung des Tages [ab Wanduhr-Minute, Minuten] und je Eintrag die echten Minuten
        self.dauer(um(HERBST_2027, 0, 30, MESZ), um(HERBST_2027, 2, 30, MEZ), **OHNE_REGELZEIT)
        z = stempel.mit_eintraegen(self.db, {"tage": [{"datum": HERBST_2027.isoformat()}, {"datum": "2027-11-02"}]}, "hhmm", seite_tag=True)["tage"]
        self.assertEqual((z[0]["achse"], z[0]["eintraege"][0]["echt"]), ([180, 60], [30, 210]))
        self.assertNotIn("achse", z[1])


class VortagDerUmstellung(Uhr):
    """Audit 2, M1: Einträge des Samstags vor der Zeitumstellung, die über Mitternacht in die Umstellungsnacht reichen, stehen in echten Minuten
    und werden mit dem Merkmal ECHT gespeichert; sonst schob das Lesen sie ein zweites Mal, die Liste ging verloren und die Lücke galt als gebucht."""

    REGEL = {"regelzeit_an": False, "stempel_mitternacht": True, "tagesgrenze_an": False}

    def roh(self, d: date) -> list:
        """Gespeicherte Einträge des Tages d, wie sie im Sync und in der Sicherung stehen."""
        return json.loads(self.db.meta_lesen(stempel.EINTRAEGE_META.format(d.isoformat()), "[]"))

    def tag(self, d: date):
        """Der gespeicherte Tag d."""
        return next(x for x in self.db.tage(d.year) if x.datum == d)

    def buchen(self, art: str, von: datetime, bis: datetime):
        """Kommen um von, Gehen um bis unter REGEL."""
        konfig.setzen(self.REGEL)
        stempel.start(self.db, art, von)
        stempel.stop(self.db, bis)

    def test_herbst_eintraege_bleiben_und_luecke_frei(self):
        # Sa 30.10.2027 HO 08:00–12:00 MESZ (480–720), Büro 22:00 MESZ bis So 03:30 MEZ: 22:00→1320, So 03:30 MEZ = 1440+210 = 1650 echt
        # plus 60 (doppelte Stunde) = 1710; 390 Minuten
        sa = HERBST_2027 - timedelta(days=1)
        self.buchen("ho", um(sa, 8, 0, MESZ), um(sa, 12, 0, MESZ))
        self.buchen("dst", um(sa, 22, 0, MESZ), um(HERBST_2027, 3, 30, MEZ))
        erwartet = [["ho", 480, 720, 0, 240], ["dst", 1320, 1710, 0, 390]]
        self.assertEqual(self.roh(sa), [e + [stempel.ECHT] for e in erwartet])
        self.assertEqual(stempel.eintraege(self.db, self.tag(sa)), erwartet)
        stempel.start(self.db, "ho", um(sa, 13, 0, MESZ))           # Lücke 12:00–22:00 ist frei
        self.assertTrue(self.db.stempel_lesen())

    def test_fruehjahr_eintraege_bleiben(self):
        # Sa 27.03.2027 22:00 MEZ (1320) bis So 03:30 MESZ: So 03:30 MESZ = 02:30 MEZ = 1440+150 = 1590 echt; 270 Minuten
        sa = FRUEHJAHR_2027 - timedelta(days=1)
        self.buchen("ho", um(sa, 22, 0, MEZ), um(FRUEHJAHR_2027, 3, 30, MESZ))
        self.assertEqual(self.roh(sa), [["ho", 1320, 1590, 0, 270, stempel.ECHT]])
        self.assertEqual(stempel.eintraege(self.db, self.tag(sa)), [["ho", 1320, 1590, 0, 270]])

    def test_alte_liste_vom_samstag_wird_gelesen(self):
        # ältere Fassung, fünf Felder in der Wanduhr: 08:00–12:00 am Samstag bleibt (vor dem Sprung ist Wanduhr = Achse)
        sa = HERBST_2027 - timedelta(days=1)
        self.db.tag_setzen(sa, 240, 0, "", "", 0, "", 0, 480, 720, 0, meta=(stempel.EINTRAEGE_META.format(sa.isoformat()),
                                                                          json.dumps([["ho", 480, 720, 0, 240]])))
        self.assertEqual(stempel.eintraege(self.db, self.tag(sa)), [["ho", 480, 720, 0, 240]])

    def test_alte_liste_ueber_mitternacht_in_der_wanduhr(self):
        # ältere Fassung, fünf Felder, Sa 22:00–03:30 als Wanduhr [1320, 1650]: Herbst So 03:30 MEZ = 1440 + 210 + 60 = 1710 echt (390 Min.),
        # Frühjahr So 03:30 MESZ = 1440 + 150 = 1590 echt (270 Min.)
        for sonntag, gehen, minuten in ((HERBST_2027, 1710, 390), (FRUEHJAHR_2027, 1590, 270)):
            sa = sonntag - timedelta(days=1)
            with self.subTest(tag=sa):
                self.db.tag_setzen(sa, 0, minuten, "", "", 0, "", 0, 1320, 1650, 0, meta=(stempel.EINTRAEGE_META.format(sa.isoformat()),
                                                                                      json.dumps([["dst", 1320, 1650, 0, minuten]])))
                self.assertEqual(stempel.eintraege(self.db, self.tag(sa)), [["dst", 1320, gehen, 0, minuten]])

    def test_tage_ohne_umstellung_bleiben_fuenf_felder(self):
        # Freitag davor (bis Sonntag 00:00 kein Sprung) und Montag danach wie ältere Fassungen
        for d in (HERBST_2027 - timedelta(days=2), HERBST_2027 + timedelta(days=1)):
            with self.subTest(tag=d):
                self.assertEqual(json.loads(stempel.liste_text(d, [["ho", 1320, 1500, 0, 180]])), [["ho", 1320, 1500, 0, 180]])

    def test_papierkorb_vom_samstag(self):
        from daten import papierkorb
        sa = HERBST_2027 - timedelta(days=1)
        self.buchen("dst", um(sa, 22, 0, MESZ), um(HERBST_2027, 3, 30, MEZ))
        vorher = stempel.eintraege(self.db, self.tag(sa))
        self.assertEqual(vorher, [["dst", 1320, 1710, 0, 360]])     # 390 echte Minuten über 6 h: 30 Pflichtpause gehen ab
        self.assertTrue(papierkorb.ablegen(self.db, sa.isoformat(), {"art": ""}, None, vorher, 0))
        with self.db._c() as c:
            gespeichert = json.loads(c.execute("SELECT eintraege FROM papierkorb").fetchone()[0])
        self.assertEqual(stempel.gelesen(sa, gespeichert), vorher)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class NachRegelzeitUmstellung(Uhr):
    """Audit 2, N1: „Gehen vergessen?“ nach dem Ende der Regelarbeitszeit (20:00 Wanduhr) rechnet den Wandsprung der Uhr ein, die vor der
    Zeitumstellung begann (sprung aus status, wie gehenVorschlag). Zustand der Uhr aus stempel.status, Funktionen aus app.js mit node."""

    def nach_regelzeit(self, beginn: datetime, jetzt: datetime) -> bool:
        """nachRegelzeit() der Oberfläche für die Uhr ab beginn zum Zeitpunkt jetzt."""
        stempel.start(self.db, "ho", beginn)
        zustand = stempel.status(self.db, jetzt)
        stempel.verwerfen(self.db, jetzt)
        teile = [js_auszug(lesen("app.js"), n) for n in ("pad", "minuten", "KAPPZEIT_AB", "REGELZEIT_VORGABE", "TAGESGRENZE_VORGABE", "kappRegeln", "stempelSekunden", "regelzeitEnde", "nachRegelzeit")]
        prog = "\n".join(["const KONFIG = {};", "Date.now = () => 0;", "const stempelFrueher = () => false;",
                           f"let stempelDaten = {json.dumps({**zustand, 't0': 0})};", *teile, "console.log(JSON.stringify(nachRegelzeit()));"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    def test_herbst(self):
        # Beginn 02:30 MESZ, nach 30 echten Minuten springt die Wanduhr um −60: 20:00 MEZ = 150 + 1110 − 60 = 1200, Ende einschließlich
        beginn = um(HERBST_2027, 2, 30, MESZ)
        for wand, erwartet in (((19, 1), False), ((20, 0), False), ((20, 1), True)):
            with self.subTest(wand=wand):
                self.assertIs(self.nach_regelzeit(beginn, um(HERBST_2027, *wand, MEZ)), erwartet)

    def test_fruehjahr(self):
        # Beginn 01:30 MEZ, Sprung +60 nach 30 Minuten: 20:01 MESZ = 90 + 1051 + 60 = 1201
        beginn = um(FRUEHJAHR_2027, 1, 30, MEZ)
        for wand, erwartet in (((20, 0), False), ((20, 1), True)):
            with self.subTest(wand=wand):
                self.assertIs(self.nach_regelzeit(beginn, um(FRUEHJAHR_2027, *wand, MESZ)), erwartet)

    def test_tag_ohne_umstellung(self):
        tag = date(2027, 11, 2)
        self.assertIs(self.nach_regelzeit(um(tag, 8, 0, MEZ), um(tag, 20, 0, MEZ)), False)
        self.assertIs(self.nach_regelzeit(um(tag, 8, 0, MEZ), um(tag, 20, 1, MEZ)), True)


class NachweisZeitumstellung(Uhr):
    """Audit 2, Runde 2: Monatsnachweis, Monat-PDF/Excel und Monats-CSV vermerken „Zeitumstellung“ an jedem Umstellungstag mit Uhrzeiten und am
    Vortag, dessen Zeit über die Umstellungsnacht reicht; so ist Kommen–Gehen–Pause in der Wanduhr nachvollziehbar. Andere Tage ohne Vermerk."""

    REGEL = {"regelzeit_an": False, "stempel_mitternacht": True, "tagesgrenze_an": False}

    def buchen(self, art: str, von: datetime, bis: datetime):
        """Kommen um von, Gehen um bis unter REGEL."""
        konfig.setzen(self.REGEL)
        stempel.start(self.db, art, von)
        stempel.stop(self.db, bis)

    def vermerke(self, j: int, m: int) -> dict:
        """{Datum: (Anmerkung im Nachweis, Hinweis im Monat-PDF/Excel, Hinweis in der CSV)} der Tage mit Uhrzeit."""
        from ausgabe import dokument, export
        from kern import bericht
        nachweis = {t["datum"]: t["anmerkung"] for t in dokument.nachweis_daten(self.db, j, m)["tage"] if t["kommen"]}
        tabelle = dokument.monat_dokument(self.db, j, m)[-1][2]
        pdf = {f"{j}-{m:02d}-{int(z[0].split('.')[0]):02d}": z[-1] for z in tabelle}
        md = stempel.mit_eintraegen(self.db, bericht.monat(self.db, j, m), "hhmm")
        csv = dokument.hinweise_monat(md)
        if csv:
            self.assertIn(dokument.ZEITUMSTELLUNG, export.tage_csv_monat(export.monat_zeilen(md, csv)).decode("utf-8-sig"))
        return {d: (a, pdf[d], csv.get(d, "")) for d, a in nachweis.items()}

    def test_herbst_vortag_und_sonntag(self):
        sa, mo = HERBST_2027 - timedelta(days=1), HERBST_2027 + timedelta(days=1)
        self.buchen("dst", um(sa, 22, 0, MESZ), um(HERBST_2027, 3, 30, MEZ))
        self.buchen("ho", um(HERBST_2027, 8, 0, MEZ), um(HERBST_2027, 12, 0, MEZ))
        self.buchen("ho", um(date(2027, 10, 29), 8, 0, MESZ), um(date(2027, 10, 29), 12, 0, MESZ))
        v = self.vermerke(2027, 10)
        self.assertEqual(v[sa.isoformat()], ("Zeitumstellung",) * 3)
        self.assertEqual(v[HERBST_2027.isoformat()], ("Zeitumstellung",) * 3)
        self.assertEqual(v["2027-10-29"], ("", "", ""))
        self.assertNotIn(mo.isoformat(), v)

    def test_fruehjahr_vortag_ohne_nacht_kein_vermerk(self):
        sa = FRUEHJAHR_2027 - timedelta(days=1)
        self.buchen("ho", um(sa, 8, 0, MEZ), um(sa, 12, 0, MEZ))                   # Samstag endet vor Mitternacht: kein Vermerk
        self.buchen("dst", um(FRUEHJAHR_2027, 1, 30, MEZ), um(FRUEHJAHR_2027, 7, 0, MESZ))
        v = self.vermerke(2027, 3)
        self.assertEqual(v[sa.isoformat()], ("", "", ""))
        self.assertEqual(v[FRUEHJAHR_2027.isoformat()], ("Zeitumstellung",) * 3)


if __name__ == "__main__":
    unittest.main()
