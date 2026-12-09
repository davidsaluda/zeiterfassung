# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Lücken aus der Mutationsprobe des Release-Gates (26.11.2026): je überlebendem Mutanten in stempel.py, regeln.py und papierkorb.py ein Test,
der ihn tötet. Grenzwerte stehen hier als Zahlen (nie die Konstante der App), sonst überlebt eine veränderte Konstante den Vergleich.
Erwartete Werte von Hand gerechnet (Regeln ab Werk: 06:00–20:00, Tagesgrenze 10:00, über 6:00 anteilig bis 30 Minuten, keine zweite Stufe); nur Wegwerf-Datenbanken."""
import unittest
from datetime import date, datetime, time, timedelta, timezone
from unittest import mock

from daten import konfig, papierkorb, stempel
from daten.db import TAG_FELDER
from kern import regeln
from kern.regeln import Tag
from tests.vorlage import frisch, standard_db

TAG = date(2030, 3, 12)                                  # Dienstag nach regeln.KAPPZEIT_AB, kein Feiertag
STICHTAG = date(2026, 11, 26)                            # regeln.KAPPZEIT_AB als Zahl
VORTAG_STICHTAG = date(2026, 11, 25)
OHNE = -1                                                # regeln.OHNE_UHRZEIT als Zahl
WINTER, SOMMER = timezone(timedelta(hours=1)), timezone(timedelta(hours=2))
MITTERNACHT_AN = mock.patch.object(stempel, "ueber_mitternacht", return_value=True)
OHNE_GRENZEN = {"regelzeit_an": False, "tagesgrenze_an": False}   # Kappzeit aus: jede Minute zählt bis Mitternacht


def um(stunde: int, minute: int = 0, sekunde: int = 0, tag: date = TAG) -> datetime:
    """Zeitpunkt am Tag „tag“ ohne Versatz (Wanduhr)."""
    return datetime.combine(tag, time(stunde, minute, sekunde))


class MitRegelnAbWerk(unittest.TestCase):
    """Je Test eine leere Datenbank und die Regeln ab Werk."""

    def setUp(self):
        """Leere Datenbank und Regeln ab Werk, danach wieder zurückgesetzt."""
        self.db = standard_db(self)

    def buchen(self, art: str, beginn: datetime, ende: datetime, **kw) -> dict:
        """Startet die Uhr um beginn und bucht „Gehen“ um ende."""
        stempel.start(self.db, art, beginn)
        return stempel.stop(self.db, ende, **kw)

    def tag(self, d: date = TAG):
        """Der gespeicherte Tag d."""
        return next(t for t in self.db.tage(d.year) if t.datum == d)


class StopGrenzen(MitRegelnAbWerk):
    """stempel.stop: Pause von Hand bis 600 Minuten und nie länger als die Spanne; Sekunden am Beginn (K4)."""

    def test_pause_laenger_als_die_spanne(self):
        """08:00 bis 08:30 mit 31 Minuten Pause: abgelehnt, die Uhr läuft weiter."""
        stempel.start(self.db, "ho", um(8))
        with self.assertRaisesRegex(stempel.StempelFehler, "^Die Pause ist länger als die Zeit$"):
            stempel.stop(self.db, um(8, 30), pause_min=31)
        self.assertIsNotNone(self.db.stempel_lesen())

    def test_pause_gleich_der_spanne(self):
        """08:00 bis 08:30 mit 30 Minuten Pause: erlaubt, 0 Minuten."""
        self.assertEqual(self.buchen("ho", um(8), um(8, 30), pause_min=30)["gebucht_min"], 0)

    def test_pause_von_hand_600_erlaubt_601_nicht(self):
        """Grenze der Pause von Hand: 600 Minuten gehen (06:00–20:00 = 840, bleiben 240), 601 nicht."""
        stempel.start(self.db, "dst", um(6))
        with self.assertRaisesRegex(stempel.StempelFehler, "^Pause: 0 bis 600 Minuten$"):
            stempel.stop(self.db, um(20), pause_min=601)
        self.assertEqual(stempel.stop(self.db, um(20), pause_min=600)["gebucht_min"], 240)

    def test_sekunden_am_beginn_gleiche_minute(self):
        """K4: Kommen 08:00:30, Gehen 08:00:45 in derselben Minute: 0 Minuten, kein Fehler „Ende vor dem Beginn“, die Uhr ist aus."""
        self.assertEqual(self.buchen("ho", um(8, 0, 30), um(8, 0, 45))["gebucht_min"], 0)
        self.assertIsNone(self.db.stempel_lesen())

    def test_zeitumstellung_ohne_pause(self):
        """Frühjahr 01:30 MEZ bis 03:30 MESZ: 60 Minuten, Pause 0; seit 30.11.2026 (Herbstnacht Runde 3) trägt die Tageszeile die Wanduhr 01:30–03:30."""
        konfig.setzen(OHNE_GRENZEN)
        d = date(2027, 3, 28)
        stempel.start(self.db, "dst", datetime(2027, 3, 28, 1, 30, tzinfo=WINTER))
        stempel.stop(self.db, datetime(2027, 3, 28, 3, 30, tzinfo=SOMMER))
        t = self.tag(d)
        self.assertEqual((t.dst, t.kommen, t.gehen, t.pause), (60, 90, 210, 0))


class TagPruefen(unittest.TestCase):
    """stempel.tag_pruefen: ein Tag hat höchstens 1440 Minuten, auch mit Freigabe."""

    def test_24_stunden_erlaubt_eine_minute_mehr_nicht(self):
        """Mutant an der 1440-Grenze: 24:00 mit Freigabe erlaubt, 24:01 abgelehnt."""
        stempel.tag_pruefen(TAG, 1440, True)
        with self.assertRaisesRegex(stempel.StempelFehler, "24:01"):
            stempel.tag_pruefen(TAG, 1441, True)


class GehenJetzt(MitRegelnAbWerk):
    """stempel.gehen_jetzt: genaue (HO, Büro)-Minuten wie stop, mit und ohne Freigabe am gespeicherten Tag."""

    def test_ohne_gespeicherten_tag(self):
        """Uhr seit 08:00, jetzt 09:00, noch kein Tag gespeichert: (60, 0) wie stop."""
        stempel.start(self.db, "ho", um(8))
        self.assertEqual(stempel.gehen_jetzt(self.db, um(9), TAG), (60, 0))
        self.assertEqual(stempel.stop(self.db, um(9))["gebucht_min"], 60)

    def test_ohne_freigabe_gekappt(self):
        """Büro 06:00–12:00 gespeichert (ohne Freigabe), HO ab 12:00, jetzt 18:00: 12 Stunden minus 30 Pause, gekappt auf 600 (360 + 240)."""
        self.buchen("dst", um(6), um(12))
        stempel.start(self.db, "ho", um(12))
        self.assertEqual(stempel.gehen_jetzt(self.db, um(18), TAG), (240, 360))

    def test_mit_freigabe_am_tag(self):
        """Derselbe Tag mit Freigabe: nichts gekappt, die Pflichtpause geht vom letzten Eintrag ab (360 + 330)."""
        self.buchen("dst", um(6), um(12), freigabe=True)
        stempel.start(self.db, "ho", um(12))
        self.assertEqual(stempel.gehen_jetzt(self.db, um(18), TAG), (330, 360))


class ZuwachsUndLive(MitRegelnAbWerk):
    """stempel._zuwachs und das Tagesziel: bis zur letzten Minute (23:59, mit Regel stempel_mitternacht 47:59) und minutengenau wie stop."""

    def test_bis_23_59(self):
        """Beginn 08:00: ein Wert je Minute von 08:00 bis 23:59 = 960 Werte."""
        zuwachs, gebucht = stempel._zuwachs(self.db, um(8), "ho")
        self.assertEqual((len(zuwachs), gebucht), (960, 0))

    def test_mit_mitternacht_bis_47_59(self):
        """Mit der Regel stempel_mitternacht bis 23:59 des Folgetags: 2880 − 480 = 2400 Werte."""
        with MITTERNACHT_AN:
            self.assertEqual(len(stempel._zuwachs(self.db, um(8), "ho")[0]), 2400)

    def test_beginn_nach_dem_ende_ein_wert(self):
        """Beginn 23:59 ohne Regel: genau ein Wert (0)."""
        self.assertEqual(stempel._zuwachs(self.db, um(23, 59), "ho")[0], [0])

    def test_minutengenau_wie_stop(self):
        """Ohne Kappzeit: der Zuwachs jeder Prüfminute ist genau, was „Gehen“ in dieser Minute bucht, auch in der letzten (23:59)."""
        konfig.setzen(OHNE_GRENZEN)
        zuwachs, _ = stempel._zuwachs(self.db, um(8), "ho")
        self.assertEqual([zuwachs[i] for i in (0, 1, 60, 360, 361, 389, 390, 391, 540, 541, 959)],
                         [0, 1, 60, 360, 360, 360, 360, 361, 510, 511, 929])
        for i in (1, 361, 391, 959):
            with self.subTest(minute=i):
                db = frisch()
                stempel.start(db, "ho", um(8))
                self.assertEqual(stempel.stop(db, um(8) + timedelta(minutes=i))["gebucht_min"], zuwachs[i])

    def test_tagesziel_im_flachen_stueck(self):
        """Uhr seit 08:00, jetzt 14:10 (Minute 370): im flachen Stück der Pflichtpause bleibt der Zuwachs bei 360."""
        stempel.start(self.db, "ho", um(8))
        self.assertEqual(stempel.tagesziel(self.db, um(14, 10), TAG)[1], 360)


class Stuecke(unittest.TestCase):
    """stempel._stuecke: neues Stück, wo sich die Steigung ändert, das letzte Element mit Steigung 0."""

    def test_gleichmaessig_dann_ende(self):
        """Gleichmäßiger Anstieg bleibt ein Stück; das letzte Element hat Steigung 0."""
        self.assertEqual(stempel._stuecke([0, 1, 2, 3]), [[0, 0, 1], [3, 3, 0]])

    def test_steigung_aendert_sich_ohne_sprung(self):
        """Mutant am Steigungsvergleich: Wechsel von 1 auf 0 ohne Sprung beginnt ein neues Stück."""
        self.assertEqual(stempel._stuecke([0, 1, 2, 2]), [[0, 0, 1], [2, 2, 0]])


class ErreichtUm(unittest.TestCase):
    """stempel._erreicht_um: fehlt nichts, gilt der Beginn samt Sekunden; sonst die volle Minute, in der der Zuwachs reicht."""
    BEGINN = um(8, 0, 30)

    def test_fehlt_null(self):
        """Fehlt nichts: Beginn samt Sekunden."""
        self.assertEqual(stempel._erreicht_um(self.BEGINN, [0, 1, 2], 0), "2030-03-12T08:00:30")

    def test_fehlt_eine_minute(self):
        """Eine Minute fehlt: volle Minute nach dem Beginn, Sekunden fallen weg."""
        self.assertEqual(stempel._erreicht_um(self.BEGINN, [0, 1, 2], 1), "2030-03-12T08:01:00")

    def test_nie(self):
        """Der Zuwachs reicht nie: leerer Text statt eines Zeitpunkts."""
        self.assertEqual(stempel._erreicht_um(self.BEGINN, [0, 1, 2], 3), "")


class Ueberschneidung(MitRegelnAbWerk):
    """beginn_korrigieren gegen schon gebuchte Einträge des Tages (stempel._gebucht)."""

    def test_beginn_in_gebuchter_zeit(self):
        """Gebucht 08:00–12:00, Uhr seit 13:00, Beginn 11:00: Fehler nennt genau die gebuchte Spanne; die Uhr bleibt bei 13:00."""
        self.buchen("ho", um(8), um(12))
        stempel.start(self.db, "dst", um(13))
        with self.assertRaisesRegex(stempel.StempelFehler, r"\(08:00 bis 12:00 Uhr\)$"):
            stempel.beginn_korrigieren(self.db, um(13, 30), "11:00")
        self.assertEqual(self.db.stempel_lesen()["start"], um(13))

    def test_beruehren_erlaubt(self):
        """Beginn genau am Ende der gebuchten Zeit (12:00): erlaubt."""
        self.buchen("ho", um(8), um(12))
        stempel.start(self.db, "dst", um(13))
        self.assertEqual(stempel.beginn_korrigieren(self.db, um(13, 30), "12:00")["start_text"], "12:00")

    def test_gebucht_ohne_stunden_ohne_uhrzeit(self):
        """Die Spannen des Tages: nur Einträge mit Uhrzeit, als (Kommen, Gehen)."""
        self.db.tag_setzen(TAG, 60, 0, "", "", meta=(stempel.EINTRAEGE_META.format(TAG.isoformat()), "[]"))
        self.buchen("dst", um(8), um(9))
        self.assertEqual(stempel._gebucht(self.db, TAG), [(480, 540)])


class Tageszeiten(unittest.TestCase):
    """stempel.tageszeiten: ohne Einträge oder mit Stunden ohne Uhrzeit ohne Uhrzeit."""
    KAPP = {"vor": 0, "nach": 0, "ueber": 0}

    def test_ohne_eintraege(self):
        """Ohne Einträge: keine Uhrzeit, keine Pause."""
        self.assertEqual(stempel.tageszeiten([], self.KAPP), (OHNE, OHNE, 0))

    def test_mit_stunden_ohne_uhrzeit(self):
        """Ein Eintrag ohne Uhrzeit macht den ganzen Tag ohne Uhrzeit."""
        self.assertEqual(stempel.tageszeiten([["ho", OHNE, OHNE, 0, 60], ["dst", 480, 540, 0, 60]], self.KAPP), (OHNE, OHNE, 0))

    def test_zwei_eintraege_mit_luecke(self):
        """Zwei Einträge mit Lücke: frühestes Kommen, spätestes Gehen, Lücke als Pause."""
        self.assertEqual(stempel.tageszeiten([["ho", 480, 540, 0, 60], ["dst", 600, 660, 0, 60]], self.KAPP), (480, 660, 60))


class EintragGueltig(unittest.TestCase):
    """stempel._eintrag_gueltig: jeder Rand einzeln, Rückgabe immer True oder False."""

    def test_faelle(self):
        """Jeder Rand von _eintrag_gueltig einzeln, Ergebnis immer genau True oder False."""
        faelle = [
            (["ho", 480, 540, 0, 60], True),
            (["dst", 480, 480, 0, 0], True),                  # Kommen = Gehen
            (["ho", OHNE, OHNE, 0, 1], True),
            (["ho", OHNE, OHNE, 0, 1440], True),
            (["ho", 0, 2880, 600, 2881], True),               # alle oberen Grenzen
            (["ho", 480, 540, 0, 61], True),                  # eine Minute mehr als die Spanne (Rundung alter Fassungen)
            (["ho", 480, 540, 0, 62], False),
            (["ho", OHNE, OHNE, 0, 0], False),
            (["ho", OHNE, OHNE, 0, 1441], False),
            (["ho", OHNE, OHNE, 5, 60], False),               # ohne Uhrzeit mit Pause
            (["ho", OHNE, 480, 0, 60], False),
            (["ho", 480, OHNE, 0, 60], False),
            (["ho", -5, 480, 0, 0], False),
            (["ho", 600, 480, 0, 0], False),
            (["ho", 0, 2881, 0, 0], False),
            (["ho", 480, 540, 601, 0], False),
            (["ho", 480, 540, -1, 0], True),               # regeln.PAUSE_AUS: ausdrücklich 0 (02.12.2026)
            (["ho", 480, 540, -2, 0], False),
            (["ho", OHNE, OHNE, -1, 60], False),
            (["ho", 480, 540, 0, -1], False),
            (["ho", 480, 540, 0], False),
            (["xx", 480, 540, 0, 60], False),
            (["ho", 480, 540, True, 60], False),
            ("ho", False),
        ]
        for e, gueltig in faelle:
            with self.subTest(e=e):
                self.assertIs(stempel._eintrag_gueltig(e), gueltig)


class ListeText(unittest.TestCase):
    """stempel.liste_text_gueltig: Text bis 4096 Zeichen."""

    def test_grenze(self):
        """4096 Zeichen erlaubt, 4097 und Nicht-Text abgelehnt."""
        self.assertIs(stempel.liste_text_gueltig("x" * 4096), True)
        self.assertIs(stempel.liste_text_gueltig("x" * 4097), False)
        self.assertIs(stempel.liste_text_gueltig(["x"]), False)


class TagAlsEintrag(unittest.TestCase):
    """_passt, _aus_dem_tag und _ohne_uhrzeit an ihren Rändern (Kommen 00:00, beide Orte, Stichtag KAPPZEIT_AB)."""

    def test_passt_prueft_die_spanne_auch_ab_00_00(self):
        """Tag 00:00–01:00 HO 60: eine Liste 00:10–01:10 mit 60 Minuten passt nicht, 00:00–01:00 schon."""
        t = Tag(TAG, ho=60, kommen=0, gehen=60)
        self.assertIs(stempel._passt([["ho", 10, 70, 0, 60]], t), False)
        self.assertIs(stempel._passt([["ho", 0, 60, 0, 60]], t), True)

    def test_passt_prueft_die_minuten(self):
        """Tag ohne Uhrzeit mit 60 HO: eine Liste mit 30 Minuten passt nicht."""
        self.assertIs(stempel._passt([["ho", OHNE, OHNE, 0, 30]], Tag(TAG, ho=60)), False)

    def test_aus_dem_tag(self):
        """Nur Tage mit genau einem Ort und Uhrzeit werden ein Eintrag; Stichtag KAPPZEIT_AB für die alte Rundung."""
        faelle = [
            (Tag(TAG, ho=60, kommen=0, gehen=60), [["ho", 0, 60, 0, 60]]),
            (Tag(TAG, dst=60, kommen=480, gehen=540), [["dst", 480, 540, 0, 60]]),
            (Tag(TAG, ho=30, dst=30, kommen=480, gehen=540), []),
            (Tag(TAG, ho=60), []),
            (Tag(TAG, kommen=480, gehen=540), []),
            (None, []),
            (Tag(VORTAG_STICHTAG, dst=61, kommen=480, gehen=540, pause=-1), [["dst", 480, 540, 0, 61]]),   # K4c: alte Rundung geduldet
            (Tag(STICHTAG, dst=61, kommen=480, gehen=540, pause=-1), []),                                 # ab dem Stichtag streng
        ]
        for t, erwartet in faelle:
            with self.subTest(t=t):
                self.assertEqual(stempel._aus_dem_tag(t), erwartet)

    def test_ohne_uhrzeit(self):
        """Stunden ohne Uhrzeit je Ort, nichts bei Uhrzeit oder ohne Tag."""
        self.assertEqual(stempel._ohne_uhrzeit(Tag(TAG, ho=60, dst=30)), [["ho", OHNE, OHNE, 0, 60], ["dst", OHNE, OHNE, 0, 30]])
        self.assertEqual(stempel._ohne_uhrzeit(Tag(TAG, ho=60, kommen=0, gehen=60)), [])
        self.assertEqual(stempel._ohne_uhrzeit(None), [])

    def test_uhr(self):
        """OHNE als leerer Text, Mitternacht als 00:00."""
        self.assertEqual((stempel._uhr(TAG, OHNE), stempel._uhr(TAG, 0), stempel._uhr(TAG, 480)), ("", "00:00", "08:00"))


class Bloecke(MitRegelnAbWerk):
    """stempel.bloecke: Stunden ohne Uhrzeit, Pause leer = 0, Pause länger als der Block."""

    def test_stunden_ohne_uhrzeit(self):
        """Ein Block nur mit Dauer wird ein Eintrag ohne Uhrzeit."""
        self.assertEqual(stempel.bloecke([{"art": "ho", "dauer": "1:00"}], TAG)[5], [["ho", OHNE, OHNE, 0, 60]])

    def test_dauer_nur_allein_und_als_text(self):
        """Dauer nur allein (ohne Kommen) und nur als Text über 0:00, sonst Fehler mit Blocknummer."""
        for block in ({"art": "ho", "dauer": "1:00", "kommen": "08:00"}, {"art": "ho", "dauer": 60}, {"art": "ho", "dauer": "0:00"}):
            with self.subTest(block=block), self.assertRaisesRegex(stempel.StempelFehler, "^Block 1: Stunden ohne Uhrzeit"):
                stempel.bloecke([block], TAG)

    def test_pause_leer_ist_null(self):
        """Leere Pause zählt als 0 Minuten."""
        self.assertEqual(stempel.bloecke([{"art": "dst", "kommen": "08:00", "gehen": "09:00"}], TAG)[5], [["dst", 480, 540, 0, 60]])

    def test_pause_laenger_als_der_block(self):
        """Pause länger als der Block: Fehler mit Blocknummer."""
        with self.assertRaisesRegex(stempel.StempelFehler, "^Block 1: "):
            stempel.bloecke([{"art": "dst", "kommen": "08:00", "gehen": "08:20", "pause": "0:30"}], TAG)

    def test_eine_minute_ohne_pause(self):
        """Ein Block von einer Minute ohne Pause ist gültig."""
        self.assertEqual(stempel.bloecke([{"art": "dst", "kommen": "08:00", "gehen": "08:01"}], TAG)[5], [["dst", 480, 481, 0, 1]])


class MitEintraegen(MitRegelnAbWerk):
    """stempel.mit_eintraegen: Monat ab zwei Einträgen, Seite Tag ab einem; Tage ohne Einträge bleiben, wie sie sind."""

    def setUp(self):
        """Drei Tage: einer mit einem Eintrag, einer mit zwei, ein Urlaubstag ohne Einträge."""
        super().setUp()
        self.eins, self.zwei, self.urlaub = TAG, TAG + timedelta(days=1), TAG + timedelta(days=2)
        self.buchen("ho", um(8, tag=self.eins), um(9, tag=self.eins))
        self.buchen("ho", um(8, tag=self.zwei), um(9, tag=self.zwei))
        self.buchen("dst", um(10, tag=self.zwei), um(11, 30, tag=self.zwei))
        self.db.tag_setzen(self.urlaub, 0, 0, "urlaub", "")

    def zeilen(self, seite_tag: bool) -> dict:
        """Die drei Tage nach mit_eintraegen, je Datum."""
        antwort = {"tage": [{"datum": d.isoformat()} for d in (self.eins, self.zwei, self.urlaub)]}
        return {z["datum"]: z for z in stempel.mit_eintraegen(self.db, antwort, "hhmm", seite_tag)["tage"]}

    def test_monat(self):
        """Monat: Einträge nur ab zwei, mit Summe; Tage mit einem oder keinem Eintrag ohne Liste."""
        z = self.zeilen(False)
        self.assertNotIn("eintraege", z[self.eins.isoformat()])
        self.assertNotIn("eintraege", z[self.urlaub.isoformat()])
        self.assertEqual((len(z[self.zwei.isoformat()]["eintraege"]), z[self.zwei.isoformat()]["eintraege_summe"]), (2, "02:30"))

    def test_seite_tag(self):
        """Seite Tag: Einträge schon ab einem, Urlaubstag ohne Liste."""
        z = self.zeilen(True)
        self.assertEqual(z[self.eins.isoformat()]["eintraege"],
                         [{"art": "ho", "kommen": "08:00", "gehen": "09:00", "dauer": "01:00", "pause": "", "hand": ""}])
        self.assertNotIn("eintraege", z[self.urlaub.isoformat()])


class RegelnRaender(unittest.TestCase):
    """regeln.tagesgrenze am Stichtag, Pflichtpause ohne Regelarbeitszeit ab 00:00, Einträge, die sich überlappen."""

    def setUp(self):
        """Regeln ab Werk, danach wieder zurückgesetzt."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_tagesgrenze_am_stichtag_nach_den_regeln(self):
        """Am Stichtag gelten schon die Regeln: 9:00 eingestellt -> 540, abgeschaltet -> keine Grenze; am Vortag noch 600."""
        konfig.setzen({"tagesgrenze_min": 540})
        self.assertEqual((regeln.tagesgrenze(VORTAG_STICHTAG), regeln.tagesgrenze(STICHTAG)), (600, 540))
        konfig.setzen({"tagesgrenze_an": False})
        self.assertIsNone(regeln.tagesgrenze(STICHTAG))

    def test_pflichtpause_ohne_regelzeit_ab_mitternacht(self):
        """Regelarbeitszeit aus, 00:00–06:01 (361 Minuten): 1 Minute Pflichtpause, 360 bleiben."""
        konfig.setzen({"regelzeit_an": False})
        liste, _ = regeln.tag_rechnen([["ho", 0, 361, 0, 0]], TAG, False)
        self.assertEqual([e[4] for e in liste], [360])

    def test_ueberlappende_eintraege_ab_dem_fruehesten_kommen(self):
        """Reine Rechnung mit überlappenden Einträgen 08:00–15:00 und darin 10:00–11:40: die gemeinsame Zeit zählt einmal (K4, vorher [420, 70]),
        die Pflichtpause über 08:00–15:00 (30 Minuten) geht vom Eintrag davor ab, weil der darin liegende nichts mehr zählt. Seit der Endprüfung vom 26.11.2026 entsteht so ein Tag nicht mehr: Kommen, Gehen und Speichern
        lehnen die Überschneidung ab (tests/test_stempel_grenzen.py, UeberschneidungMitDerUhr); die Rechnung bleibt für ältere Daten bestimmt."""
        liste, _ = regeln.tag_rechnen([["ho", 480, 900, 0, 0], ["dst", 600, 700, 0, 0]], TAG, False)
        self.assertEqual([e[4] for e in liste], [390, 0])


def _vorher(ho: int = 480) -> dict:
    """Ein Tag vorher (TAG_FELDER) mit ho Minuten Homeoffice."""
    return {**dict.fromkeys(TAG_FELDER, 0), "ho": ho, "art": "", "notiz": "", "attest": ""}


class PapierkorbRaender(unittest.TestCase):
    """papierkorb: höchstens 500 Einträge, Nummer bis 2**63 − 1, Status 400 ohne Prüfung, Rückgabe von ablegen."""

    def setUp(self):
        """Leere Datenbank je Test."""
        self.db = frisch()

    def test_ablegen_gibt_wahr_oder_falsch(self):
        """Mutant an der Rückgabe: True nur, wenn wirklich abgelegt wurde."""
        self.assertIs(papierkorb.ablegen(self.db, "2030-03-12", _vorher(), None, [], 0), True)
        self.assertIs(papierkorb.ablegen(self.db, "2030-03-12", _vorher(), _vorher(60), [], 0), False)
        self.assertIs(papierkorb.ablegen(self.db, "2030-03-12", None, None, [], 0), False)

    def test_hoechstens_500_die_aeltesten_gehen(self):
        """501 Einträge: der älteste fällt heraus, 500 bleiben."""
        for n in range(501):
            papierkorb.ablegen(self.db, "2030-03-12", _vorher(n + 1), None, [], 0)
        eintraege = papierkorb.liste(self.db)
        self.assertEqual(len(eintraege), 500)
        self.assertEqual(min(e["ho"] for e in eintraege), 2)

    def test_nummer_grenzen(self):
        """Nummer 1 und 2**63 − 1 gültig, 2**63, 0, bool und Text 400."""
        self.assertEqual(papierkorb._nummer(2 ** 63 - 1), 2 ** 63 - 1)
        self.assertEqual(papierkorb._nummer(1), 1)
        for nr in (2 ** 63, 0, True, "1"):
            with self.subTest(nr=nr), self.assertRaises(papierkorb.PapierkorbFehler) as f:
                papierkorb._nummer(nr)
            self.assertEqual(f.exception.status, 400)

    def test_ohne_angemeldete_pruefung_400(self):
        """Ohne angemeldete Prüfung lehnt Wiederherstellen mit 400 ab, der Eintrag bleibt."""
        papierkorb.ablegen(self.db, "2030-03-12", _vorher(), None, [], 0)
        [eintrag] = papierkorb.liste(self.db)
        with mock.patch.object(papierkorb, "_pruefung", papierkorb._ungeprueft), self.assertRaises(papierkorb.PapierkorbFehler) as f:
            papierkorb.wiederherstellen(self.db, eintrag["id"])
        self.assertEqual(f.exception.status, 400)
        self.assertEqual(len(papierkorb.liste(self.db)), 1)


if __name__ == "__main__":
    unittest.main()
