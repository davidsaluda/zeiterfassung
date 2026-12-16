# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Grenzfälle der Stempeluhr und der Blöcke des Bearbeiten-Formulars (aus der Mutationsprobe vom 24.11.2026): genau an jeder Grenze gilt
die Regel noch, eine Minute (oder Sekunde) darüber nicht mehr, und die Meldungen nennen den richtigen Block, die richtigen Uhrzeiten und Summen."""
import json
import types
import unittest
from datetime import date, datetime, time, timedelta
from unittest import mock

from daten import konfig, stempel
from routen import routen_zeiten
from tests.vorlage import frisch

TAG = date(2030, 3, 5)                                  # ein Dienstag ohne Feiertag
MORGEN = TAG + timedelta(days=1)
MITTERNACHT_AN = mock.patch.object(stempel, "ueber_mitternacht", return_value=True)


def um(stunde: int, minute: int = 0, sekunde: int = 0, tag: date = TAG) -> datetime:
    """Zeitpunkt am Tag „tag“ (ohne Zeitzonen-Versatz, wie die Wanduhr)."""
    return datetime.combine(tag, time(stunde, minute, sekunde))


def block(art: str, kommen: str, gehen: str, pause: str = "") -> dict:
    """Ein Block, wie das Formular ihn schickt (Pause leer = nach Regel)."""
    return {"art": art, "kommen": kommen, "gehen": gehen, "pause": pause}


def hhmm(minuten: int) -> str:
    """Minuten ab Mitternacht als „hh:mm“ für die Blöcke."""
    return f"{minuten // 60:02d}:{minuten % 60:02d}"


class MitDb(unittest.TestCase):
    """Grundlage: je Test eine leere Datenbank und Regeln ab Werk."""

    def setUp(self):
        """Legt eine frische Testdatenbank an und setzt die Einstellungen zurück."""
        self.db = frisch()
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def tag(self, d: date = TAG):
        """Der gespeicherte Tag d oder None."""
        return next((t for t in self.db.tage(d.year) if t.datum == d), None)

    def fehler(self, aufruf, *args, **kwargs) -> str:
        """Meldung des StempelFehlers, den aufruf(*args, **kwargs) wirft."""
        with self.assertRaises(stempel.StempelFehler) as f:
            aufruf(*args, **kwargs)
        return str(f.exception)


class ZukunftToleranz(MitDb):
    """Uhren weichen ab: bis genau 3 Minuten voraus gilt eine Uhrzeit als „jetzt“, eine Sekunde mehr ist Zukunft."""

    def test_beginn_genau_3_minuten_voraus_gilt_als_jetzt(self):
        stempel.start(self.db, "ho", um(10), "10:03")
        self.assertEqual(self.db.stempel_lesen()["start"], um(10))

    def test_beginn_3_minuten_und_1_sekunde_voraus_abgelehnt(self):
        self.assertIn("Zukunft", self.fehler(stempel.start, self.db, "ho", um(9, 59, 59), "10:03"))
        self.assertIsNone(self.db.stempel_lesen())

    def test_ende_genau_3_minuten_voraus_angenommen(self):
        stempel.start(self.db, "ho", um(8))
        self.assertEqual(stempel.stop(self.db, um(10), ende="10:03")["gebucht_min"], 123)

    def test_ende_3_minuten_und_1_sekunde_voraus_abgelehnt(self):
        stempel.start(self.db, "ho", um(8))
        self.assertIn("Zukunft", self.fehler(stempel.stop, self.db, um(9, 59, 59), ende="10:03"))
        self.assertIsNotNone(self.db.stempel_lesen())


class BeginnKorrigieren(MitDb):
    """beginn_korrigieren: Länge der Eingabe und Überschneidung mit gebuchter Zeit genau an der Grenze."""

    def test_sechs_zeichen_ohne_echo(self):
        stempel.start(self.db, "ho", um(8))
        self.assertEqual(self.fehler(stempel.beginn_korrigieren, self.db, um(9), "07:300"), stempel.BEGINN_FORMAT)
        self.assertEqual(self.db.stempel_lesen()["start"], um(8))

    def test_gebuchter_tag_ab_mitternacht_zaehlt_als_spanne(self):
        self.db.tag_setzen(TAG, 120, 0, "", "", kommen=0, gehen=120, pause=0)       # Kommen 00:00 ohne gemerkte Einträge
        stempel.start(self.db, "ho", um(3))
        self.assertEqual(self.fehler(stempel.beginn_korrigieren, self.db, um(4), "01:00"),
                         stempel.UEBERSCHNEIDUNG.format(von="00:00", bis="02:00"))
        self.assertEqual(self.db.stempel_lesen()["start"], um(3))

    def test_beruehren_am_ende_der_laufenden_zeit_erlaubt(self):
        self.db.tag_setzen(TAG, 60, 0, "", "", kommen=600, gehen=660, pause=0)       # von Hand gebucht ab genau jetzt (10:00)
        stempel.start(self.db, "ho", um(8))
        stempel.beginn_korrigieren(self.db, um(10), "07:00")
        self.assertEqual(self.db.stempel_lesen()["start"], um(7))


class GehenUeberMitternacht(MitDb):
    """Gehen ohne Ende von Hand seit gestern: mit Regel bis genau 10 Stunden, danach braucht es das Ende; Ende gleich Beginn ist 0 Minuten."""

    def test_genau_10_stunden_seit_gestern_gebucht(self):
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})       # Nachtarbeit: ohne Regelarbeitszeit (sonst Kappzeit nach 20:00)
        stempel.start(self.db, "ho", um(22))
        r = stempel.stop(self.db, um(8, tag=MORGEN))
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"]), (TAG.isoformat(), 570))     # 10:00 minus 30 Minuten Pause

    def test_10_stunden_und_1_minute_braucht_das_ende(self):
        konfig.setzen({"stempel_mitternacht": True})
        stempel.start(self.db, "ho", um(22))
        self.assertIn("Bitte das Ende als Uhrzeit eintragen", self.fehler(stempel.stop, self.db, um(8, 1, tag=MORGEN)))
        self.assertIsNotNone(self.db.stempel_lesen())

    def test_ende_gleich_beginn_ohne_regel_null_minuten_am_starttag(self):
        stempel.start(self.db, "ho", um(22))
        r = stempel.stop(self.db, um(8, tag=MORGEN), ende="22:00")
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"]), (TAG.isoformat(), 0))

    def test_ende_gleich_beginn_mit_regel_null_minuten_am_starttag(self):
        konfig.setzen({"stempel_mitternacht": True})
        stempel.start(self.db, "ho", um(22))
        r = stempel.stop(self.db, um(8, tag=MORGEN), ende="22:00")
        self.assertEqual((r["gebucht_datum"], r["gebucht_min"]), (TAG.isoformat(), 0))


class ZehnUndVierundzwanzigStunden(MitDb):
    """Grenzen beim Gehen: genau 10 Stunden netto ohne Freigabe gehen, HO und Büro zählen zusammen, darüber Kappzeit (seit 25.11.2026 statt Fehler),
    die Meldung über 24 Stunden nennt die Tagessumme. Pause von Hand 0 schaltet die Pflichtpause nicht aus."""

    def test_genau_10_stunden_ohne_freigabe(self):
        stempel.start(self.db, "ho", um(7))
        self.assertEqual(stempel.stop(self.db, um(17, 30), pause_min=0)["gebucht_min"], 600)

    def test_ho_und_buero_zusammen_ueber_10_stunden_gekappt(self):
        stempel.start(self.db, "ho", um(6))
        stempel.stop(self.db, um(11), pause_min=0)
        stempel.start(self.db, "dst", um(12))
        self.assertEqual(stempel.stop(self.db, um(18), pause_min=0)["gebucht_min"], 300)
        self.assertEqual((self.tag().ho, self.tag().dst), (300, 300))
        self.assertEqual(stempel.kappzeit(self.db, self.tag())["ueber"], 60)

    def test_tag_voll_nennt_die_summe_aus_ho_und_buero(self):
        self.db.tag_setzen(TAG, 800, 0, "", "", freigabe=1)
        stempel.start(self.db, "dst", um(8))
        self.assertIn("das wären 24:30", self.fehler(stempel.stop, self.db, um(19, 40)))
        self.assertEqual((self.tag().ho, self.tag().dst), (800, 0))

    def test_meldung_ueber_der_grenze_nennt_die_eingestellte_grenze(self):
        """A2: Stunden ohne Uhrzeit plus Stempeluhr über der Tagesgrenze (nicht kappbar) nennen Grenze und Haken nach der Einstellung."""
        for grenze_min, text in ((540, "9"), (570, "9:30")):
            with self.subTest(grenze=text):
                konfig.setzen({"tagesgrenze_min": grenze_min})
                self.db = frisch()
                self.db.tag_setzen(TAG, 600, 0, "", "")
                stempel.start(self.db, "ho", um(8))
                meldung = self.fehler(stempel.stop, self.db, um(9), pause_min=0)
                self.assertTrue(meldung.startswith(f"Mehr als {text} Stunden an einem Tag gehen nur mit Freigabe („Über {text} Stunden freigegeben“"), meldung)
                self.assertNotIn("10", meldung.split("Eingetragen")[0])

    def test_erstes_gehen_ohne_freigabe_nicht_freigegeben(self):
        stempel.start(self.db, "ho", um(8))
        stempel.stop(self.db, um(12))
        t = self.tag()
        self.assertEqual((t.freigabe, t.konto), (0, 0))


class BloeckeGrenzen(unittest.TestCase):
    """stempel.bloecke: Grenzen der Blöcke des Bearbeiten-Formulars und die genauen Meldungen."""

    def setUp(self):
        """Setzt die Einstellungen auf den Werkszustand zurück, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def fehler(self, roh) -> str:
        """Meldung des StempelFehlers für die Blöcke roh am Testtag."""
        with self.assertRaises(stempel.StempelFehler) as f:
            stempel.bloecke(roh, TAG)
        return str(f.exception)

    def test_gehen_bis_47_59_mit_regel(self):
        with MITTERNACHT_AN:
            for gehen, minuten in (("47:59", 2879), ("46:30", 2790)):
                with self.subTest(gehen=gehen):
                    self.assertEqual(stempel.bloecke([block("ho", "23:30", gehen)], TAG)[5][0][2], minuten)

    def test_gehen_48_00_abgelehnt(self):
        with MITTERNACHT_AN:
            self.assertIn("Block 1: Ungültige Zeit", self.fehler([block("ho", "23:00", "48:00")]))

    def test_nur_kommen_oder_nur_gehen(self):
        for kommen, gehen in (("08:00", ""), ("", "12:00")):
            with self.subTest(kommen=kommen, gehen=gehen):
                self.assertEqual(self.fehler([block("ho", kommen, gehen)]), "Block 1: Kommen und Gehen bitte zusammen eintragen")

    def test_regelpause_zieht_die_luecke_ab(self):
        # 8:15 Stunden in zwei Blöcken, Lücke 15 Minuten: die Regel verlangt 30, also 15 vom letzten Block
        k, g, pause, ho, dst, liste = stempel.bloecke([block("ho", "07:00", "11:00"), block("ho", "11:15", "15:30")], TAG)
        self.assertEqual(([e[3:] for e in liste], ho, pause), ([[0, 240], [0, 240]], 480, 30))     # gemerkt wird nur die Pause von Hand

    def test_regelpause_zieht_die_eigene_pause_ab(self):
        # 8:30 Stunden ohne Lücke, 10 Minuten eigene Pause im ersten Block: vom letzten Block gehen noch 20 Minuten ab
        liste = stempel.bloecke([block("ho", "07:00", "11:00", "00:10"), block("ho", "11:00", "15:30")], TAG)[5]
        self.assertEqual([(e[3], e[4]) for e in liste], [(10, 230), (0, 250)])

    def test_kurzer_tag_ohne_regelpause(self):
        # 3:50 Stunden in zwei Blöcken: unter 6 Stunden keine Pause
        liste = stempel.bloecke([block("ho", "07:00", "09:00"), block("ho", "09:10", "11:00")], TAG)[5]
        self.assertEqual([(e[3], e[4]) for e in liste], [(0, 120), (0, 110)])

    def test_rest_genau_so_lang_wie_der_block(self):
        # 6:50 Stunden ohne Lücke: 30 Minuten Pause gehen ganz vom letzten Block (30 Minuten) ab
        liste = stempel.bloecke([block("ho", "07:00", "13:20", "00:00"), block("ho", "13:20", "13:50")], TAG)[5]
        self.assertEqual(liste[1][3:], [0, 0])

    def test_rest_laenger_als_der_block_geht_rueckwaerts(self):
        # 6:40 ohne Lücke: 30 Minuten Pause, 10 vom letzten Block, 20 vom Block davor (kein Fehler mehr, Pausenregel Punkt 5)
        liste = stempel.bloecke([block("ho", "07:00", "13:30"), block("ho", "13:30", "13:40")], TAG)[5]      # leer: Regel (ausdrücklich 0 nähme nichts ab)
        self.assertEqual([e[4] for e in liste], [370, 0])

    def test_falscher_ort_nennt_den_block(self):
        self.assertEqual(self.fehler([block("ho", "07:00", "08:00"), block("x", "09:00", "10:00")]), "Block 2: Ort Homeoffice oder Büro")

    def test_genau_48_bloecke_angenommen_49_abgelehnt(self):
        roh = [block("ho", hhmm(20 * i), hhmm(20 * i + 10)) for i in range(stempel.EINTRAEGE_MAX + 1)]
        self.assertEqual(len(stempel.bloecke(roh[:-1], TAG)[5]), stempel.EINTRAEGE_MAX)
        self.assertEqual(self.fehler(roh), stempel.BLOECKE_LISTE)

    def test_gespeicherte_48_eintraege_gelesen_49_verworfen(self):
        # Lesen der gemerkten Einträge (stempel.eintraege) hat dieselbe Grenze wie die Eingabe: 48 gelten, 49 gelten als kaputter Wert
        for anzahl, erwartet in ((stempel.EINTRAEGE_MAX, stempel.EINTRAEGE_MAX), (stempel.EINTRAEGE_MAX + 1, 0)):
            with self.subTest(anzahl=anzahl):
                liste = [["ho", 20 * i, 20 * i + 10, 0, 10] for i in range(anzahl)]
                tag = types.SimpleNamespace(datum=TAG, kommen=0, gehen=liste[-1][2], ho=10 * anzahl, dst=0)
                db = types.SimpleNamespace(meta_lesen=lambda schluessel, vorgabe, w=json.dumps(liste): w)
                self.assertEqual(len(stempel.eintraege(db, tag)), erwartet)

    def test_ueberschneidung_nennt_beide_bloecke(self):
        self.assertEqual(self.fehler([block("ho", "08:00", "12:00"), block("dst", "11:00", "13:00")]),
                         "Die Blöcke 08:00–12:00 und 11:00–13:00 überschneiden sich.")

    def test_ueberschneidung_eingebetteter_block_nach_beginn_sortiert(self):
        self.assertEqual(self.fehler([block("ho", "09:00", "10:00"), block("ho", "08:00", "12:00")]),
                         "Die Blöcke 08:00–12:00 und 09:00–10:00 überschneiden sich.")

    def test_lange_luecke_ohne_uhrzeit_und_ohne_pause(self):
        self.assertEqual(stempel.bloecke([block("ho", "06:00", "07:00"), block("ho", "19:00", "20:00")], TAG)[:5], (-1, -1, 0, 120, 0))


class UeberschneidungMitDerUhr(MitDb):
    """Endprüfung 26.11.2026 (Rechenfehler): Lief die Uhr über einem schon gebuchten Eintrag, zählte „Gehen“ die Zeit doppelt (Büro ab 06:00,
    HO 08:00–09:00 im Blatt, Gehen 14:30 -> Ist 9:00). Jetzt lehnen Gehen, Kommen und das Speichern eines Tages die Überschneidung ab;
    Berühren an der Kante bleibt erlaubt, die Uhr läuft nach einer Ablehnung weiter."""

    def ho_eintrag(self, kommen: int = 480, gehen: int = 540, d: date = TAG):
        """Ein von Hand gebuchter Eintrag im Homeoffice (Minuten ab Mitternacht), wie vor dem Fehler möglich."""
        self.db.tag_setzen(d, gehen - kommen, 0, "", "", kommen=kommen, gehen=gehen, pause=0)

    def speichern(self, jetzt: datetime, *bloecke, d: date = TAG) -> dict:
        """Speichert den Tag d mit den Blöcken wie die Seite Tag (PUT /api/tag) zum Zeitpunkt jetzt."""
        return routen_zeiten.tag_speichern(self.db, {"datum": d.isoformat(), "art": "", "eintraege": list(bloecke)}, jetzt=jetzt)

    def test_gehen_ueber_gebuchtem_eintrag_abgelehnt_uhr_laeuft_weiter(self):
        self.ho_eintrag()
        stempel.start(self.db, "dst", um(6))
        self.assertEqual(self.fehler(stempel.stop, self.db, um(14, 30)), stempel.GEHEN_UEBERSCHNEIDUNG.format(von="08:00", bis="09:00"))
        self.assertEqual(self.db.stempel_lesen()["start"], um(6))
        self.assertEqual((self.tag().ho, self.tag().dst, self.tag().kommen), (60, 0, 480))

    def test_pause_von_hand_aendert_nichts_an_der_ueberschneidung(self):
        self.ho_eintrag()
        stempel.start(self.db, "dst", um(6))
        self.assertEqual(self.fehler(stempel.stop, self.db, um(14, 30), pause_min=60), stempel.GEHEN_UEBERSCHNEIDUNG.format(von="08:00", bis="09:00"))

    def test_ende_von_hand_vor_dem_eintrag_bucht(self):
        self.ho_eintrag()
        stempel.start(self.db, "dst", um(6))
        self.assertEqual(stempel.stop(self.db, um(14, 30), ende="08:00")["gebucht_min"], 120)
        self.assertEqual((self.tag().ho, self.tag().dst), (60, 120))

    def test_beruehren_an_der_kante_und_null_minuten(self):
        self.ho_eintrag()
        stempel.start(self.db, "dst", um(9))
        self.assertEqual(stempel.stop(self.db, um(9))["gebucht_min"], 0)
        stempel.start(self.db, "dst", um(9))
        self.assertEqual(stempel.stop(self.db, um(10))["gebucht_min"], 60)

    def test_kommen_mitten_in_gebuchter_zeit_abgelehnt(self):
        self.ho_eintrag()
        self.assertEqual(self.fehler(stempel.start, self.db, "dst", um(10), "08:30"), stempel.UEBERSCHNEIDUNG.format(von="08:00", bis="09:00"))
        self.assertIsNone(self.db.stempel_lesen())

    def test_ho_und_buero_in_einer_spanne_danach_gestempelt(self):
        """HO und Büro von Hand in 08:00–16:00, danach 17:00–18:00 gestempelt: die Spanne zählt weiter als gebucht."""
        self.db.tag_setzen(TAG, 240, 240, "", "", kommen=480, gehen=960, pause=0)
        stempel.start(self.db, "ho", um(17))
        stempel.stop(self.db, um(18))
        self.assertEqual(self.fehler(stempel.start, self.db, "dst", um(10), "09:00"), stempel.UEBERSCHNEIDUNG.format(von="08:00", bis="18:00"))

    def test_tag_ohne_uhrzeit_hat_keine_spanne(self):
        self.db.tag_setzen(TAG, 120, 60, "", "")
        stempel.start(self.db, "ho", um(8))
        self.assertEqual(stempel.stop(self.db, um(12))["gebucht_min"], 240)

    def test_mitternacht_eintrag_am_naechsten_tag(self):
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
        self.ho_eintrag(30, 60, MORGEN)
        stempel.start(self.db, "ho", um(22))
        self.assertEqual(self.fehler(stempel.stop, self.db, um(2, tag=MORGEN)), stempel.GEHEN_UEBERSCHNEIDUNG.format(von="00:30", bis="01:00"))
        self.assertEqual(stempel.stop(self.db, um(2, tag=MORGEN), ende="00:30")["gebucht_min"], 150)

    def test_mitternacht_eintrag_vom_vortag_reicht_in_den_tag(self):
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
        self.ho_eintrag(22 * 60, 25 * 60)
        self.assertEqual(self.fehler(stempel.start, self.db, "ho", um(0, 30, tag=MORGEN)), stempel.UEBERSCHNEIDUNG.format(von="22:00", bis="01:00"))
        stempel.start(self.db, "ho", um(1, tag=MORGEN))

    def test_blatt_lehnt_eintrag_in_der_laufenden_zeit_ab(self):
        stempel.start(self.db, "dst", um(6))
        with self.assertRaises(routen_zeiten.Fehler) as f:
            self.speichern(um(10), block("ho", "08:00", "09:00"))
        self.assertEqual(str(f.exception), stempel.LAUFENDE_UHR.format(von="08:00", bis="09:00", beginn="06:00"))
        self.assertIsNone(self.tag())

    def test_blatt_einzelnes_kommen_gehen_ebenso(self):
        stempel.start(self.db, "dst", um(6))
        with self.assertRaises(routen_zeiten.Fehler):
            routen_zeiten.tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "05:00", "gehen": "07:00", "ort": "ho"}, jetzt=um(10))
        self.assertIsNone(self.tag())

    def test_blatt_beruehren_und_nach_jetzt_erlaubt(self):
        stempel.start(self.db, "dst", um(8))
        self.speichern(um(10), block("ho", "07:00", "08:00"), block("ho", "11:00", "12:00"))
        self.assertEqual(self.tag().ho, 120)

    def test_blatt_ohne_uhrzeit_erlaubt(self):
        stempel.start(self.db, "dst", um(6))
        self.speichern(um(10), {"art": "ho", "dauer": "02:00"})
        self.assertEqual(self.tag().ho, 120)

    def test_blatt_am_tag_nach_mitternacht(self):
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
        stempel.start(self.db, "ho", um(22))
        with self.assertRaises(routen_zeiten.Fehler):
            self.speichern(um(2, tag=MORGEN), block("ho", "00:30", "01:00"), d=MORGEN)
        self.speichern(um(2, tag=MORGEN), block("ho", "02:00", "03:00"), d=MORGEN)


if __name__ == "__main__":
    unittest.main()


class StatusOhneSekunden(MitDb):
    """Die Oberfläche zählt die Minute der laufenden Uhr als Sekunden geteilt durch 60, abgeschnitten (stempeluhr.js stempelMinuten). Das stimmt nur,
    weil der Dienst den Beginn ohne Sekunden liefert und die Sekunden ab dessen Minute zählt; dann gilt dieselbe Minute wie bei „Gehen“ (K4)."""

    def test_beginn_ohne_sekunden_sekunden_ab_minute(self):
        stempel.start(self.db, "ho", um(18, 29, 40))
        s = stempel.status(self.db, um(18, 33, 10))
        self.assertEqual((s["start"], s["start_text"], s["sekunden"]), ("2030-03-05T18:29:00", "18:29", 250))
        self.assertEqual(s["sekunden"] // 60, stempel.tagesziel(self.db, um(18, 33, 10), TAG)[1])   # 4 Minuten wie die Oberfläche
