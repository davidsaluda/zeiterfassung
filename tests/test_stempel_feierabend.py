# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Feierabend-Angaben der laufenden Stempeluhr (GET /api/stempel, Felder soll_erreicht_um und grenze_10h_um): ab wann das Tagessoll und
die 10-Stunden-Grenze erreicht sind, mit schon gebuchter Zeit, Pausenregel (Sprung bei 6 Stunden), Teilzeit, freiem Tag und Mitternacht."""
import unittest
from datetime import date, datetime, time
from unittest import mock

from daten import konfig, stempel
from kern.regeln import Abschnitt
from tests.vorlage import frisch

TAG = date(2030, 3, 12)                                 # ein Dienstag ohne Feiertag, Regeln ab Werk: 8 Stunden Soll, Pause 30 Minuten über 6 Stunden
SAMSTAG = date(2030, 3, 16)
FASCHING = date(2030, 3, 5)                             # Faschingsdienstag: Soll ab Werk 4 Stunden
MITTERNACHT_AN = mock.patch.object(stempel, "ueber_mitternacht", return_value=True)
OHNE_REGELZEIT = {"regelzeit_an": False}                 # Nachtarbeit: sonst endet die Arbeitszeit um 20:00 (Kappzeit seit 25.11.2026)


def um(stunde: int, minute: int = 0, tag: date = TAG) -> datetime:
    """Zeitpunkt am Tag „tag“ (ohne Zeitzonen-Versatz, wie die Wanduhr)."""
    return datetime.combine(tag, time(stunde, minute))


def iso(stunde: int, minute: int = 0, tag: date = TAG) -> str:
    """Zeitpunkt als ISO-Text, wie status ihn liefert."""
    return um(stunde, minute, tag).isoformat(timespec="seconds")


class Feierabend(unittest.TestCase):
    """Je Test eine leere Datenbank und Regeln ab Werk."""

    def setUp(self):
        """Legt eine frische Testdatenbank an und setzt die Einstellungen zurück."""
        self.db = frisch()
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def laeuft(self, beginn: datetime, jetzt: datetime = None) -> dict:
        """Startet die Uhr um beginn und gibt den Zustand zum Zeitpunkt jetzt (ohne: eine Minute nach dem Beginn) zurück."""
        stempel.start(self.db, "ho", beginn)
        return stempel.status(self.db, jetzt or beginn.replace(minute=beginn.minute + 1))

    def test_ohne_laufende_uhr_keine_angaben(self):
        s = stempel.status(self.db, um(9))
        self.assertNotIn("soll_erreicht_um", s)
        self.assertNotIn("grenze_10h_um", s)

    def test_pausenregel_springt_bei_6_stunden(self):
        s = self.laeuft(um(8))
        self.assertEqual(s["soll_erreicht_um"], iso(16, 30))      # 8 Stunden Arbeit + 30 Minuten Pause
        self.assertEqual(s["grenze_10h_um"], iso(18, 30))

    def test_teilzeit_genau_6_stunden_ohne_pause(self):
        self.db.abschnitt_speichern(Abschnitt(date(2030, 1, 1), date(2030, 12, 31), 30.0, "teilzeit"))
        self.assertEqual(self.laeuft(um(8))["soll_erreicht_um"], iso(14))

    def test_teilzeit_eine_minute_ueber_6_stunden_mit_pause(self):
        self.db.abschnitt_speichern(Abschnitt(date(2030, 1, 1), date(2030, 12, 31), 30.0, "teilzeit", tagesminuten="Mo:361,Di:361,Mi:361,Do:361,Fr:361"))
        self.assertEqual(self.laeuft(um(8))["soll_erreicht_um"], iso(14, 31))   # 6:31 Block = 6:01 Arbeit nach 30 Minuten Pause

    def test_faschingsdienstag_kuerzeres_soll(self):
        self.assertEqual(self.laeuft(um(8, tag=FASCHING))["soll_erreicht_um"], iso(12, tag=FASCHING))

    def test_gebuchte_bloecke_zaehlen_mit(self):
        stempel.start(self.db, "dst", um(8))
        stempel.stop(self.db, um(12))                             # 4 Stunden ohne Pause gebucht
        s = self.laeuft(um(13))
        self.assertEqual(s["soll_erreicht_um"], iso(17))
        self.assertEqual(s["grenze_10h_um"], iso(19))

    def test_soll_schon_erreicht_gilt_ab_beginn(self):
        stempel.start(self.db, "dst", um(6))
        stempel.stop(self.db, um(14, 30))                         # 8 Stunden nach Pause
        self.assertEqual(self.laeuft(um(15))["soll_erreicht_um"], iso(15))

    def test_freier_tag_nur_10_stunden_grenze(self):
        s = self.laeuft(um(9, tag=SAMSTAG))
        self.assertEqual(s["soll_erreicht_um"], "")
        self.assertEqual(s["grenze_10h_um"], iso(19, 30, SAMSTAG))

    def test_soll_0_im_abschnitt_nur_10_stunden_grenze(self):
        self.db.abschnitt_speichern(Abschnitt(date(2030, 1, 1), date(2030, 12, 31), 0.0, "elternzeit"))
        s = self.laeuft(um(9))
        self.assertEqual(s["soll_erreicht_um"], "")
        self.assertEqual(s["grenze_10h_um"], iso(19, 30))

    def test_ende_der_regelarbeitszeit(self):
        """Nach 20:00 wächst das Ist nicht mehr (Kappzeit): ab 15:00 ist das Soll von 8 Stunden nicht mehr erreichbar, die Live-Minuten bleiben stehen."""
        s = self.laeuft(um(15))
        self.assertEqual((s["soll_erreicht_um"], s["grenze_10h_um"]), ("", ""))
        self.assertEqual(s["live"], [[0, 0, 1], [300, 300, 0]])

    def test_ohne_start_sekunde(self):
        """Die Sekunde des Beginns nutzt keine Oberfläche (Minuten nach K4 abgeschnitten): der Stand nennt sie nicht."""
        self.assertNotIn("start_sekunde", self.laeuft(um(9)))

    def test_pause_und_weiter_rechnen_ein(self):
        """Kommen 06:00 ohne Pause: Grenze netto 10:00 um 16:30. Nach Pause 10:00–10:10 fehlen 20 Minuten Pflichtpause: Soll 8:00 um 14:30, Grenze wieder 16:30 (die Lücke zählt als Pause), danach wächst das Ist nicht mehr (Kappzeit)."""
        self.assertEqual(self.laeuft(um(6))["grenze_10h_um"], iso(16, 30))
        stempel.stop(self.db, um(10))
        s = self.laeuft(um(10, 10))
        self.assertEqual((s["soll_erreicht_um"], s["grenze_10h_um"]), (iso(14, 30), iso(16, 30)))
        self.assertEqual(s["live"], [[0, 0, 1], [120, 120, 0], [140, 120, 1], [380, 360, 0]])

    def test_ohne_mitternacht_regel_nichts_nach_23_59(self):
        konfig.setzen(OHNE_REGELZEIT)
        s = self.laeuft(um(15))
        self.assertEqual(s["soll_erreicht_um"], iso(23, 30))
        self.assertEqual(s["grenze_10h_um"], "")

    def test_mit_mitternacht_regel_am_tag_danach(self):
        konfig.setzen(OHNE_REGELZEIT)
        with MITTERNACHT_AN:
            s = self.laeuft(um(20))
        self.assertEqual(s["soll_erreicht_um"], iso(4, 30, date(2030, 3, 13)))
        self.assertEqual(s["grenze_10h_um"], iso(6, 30, date(2030, 3, 13)))

    def test_mitternacht_regel_gilt_am_tag_des_beginns(self):
        """Nach Mitternacht zählt die Regel am Tag des Beginns, nicht die von heute (Befund der Prüfung 25.11.2026)."""
        konfig.setzen(OHNE_REGELZEIT)
        with mock.patch.object(stempel, "ueber_mitternacht", side_effect=lambda tag: tag == TAG):
            s = self.laeuft(um(20), um(0, 30, date(2030, 3, 13)))
        self.assertEqual(s["soll_erreicht_um"], iso(4, 30, date(2030, 3, 13)))
        self.assertEqual(s["grenze_10h_um"], iso(6, 30, date(2030, 3, 13)))

    def test_mitternacht_regel_erst_ab_heute_gilt_nicht_rueckwirkend(self):
        with mock.patch.object(stempel, "ueber_mitternacht", side_effect=lambda tag: tag == date(2030, 3, 13)):
            s = self.laeuft(um(20), um(0, 30, date(2030, 3, 13)))
        self.assertEqual(s["soll_erreicht_um"], "")
        self.assertEqual(s["grenze_10h_um"], "")

    def test_jahreswechsel_mit_regel(self):
        konfig.setzen(OHNE_REGELZEIT)
        with MITTERNACHT_AN:
            s = self.laeuft(um(22, tag=date(2030, 12, 31)))
        self.assertEqual(s["grenze_10h_um"], iso(8, 30, date(2031, 1, 1)))

    def test_schaltjahr_29_februar(self):
        s = self.laeuft(um(7, tag=date(2024, 2, 29)))
        self.assertEqual(s["soll_erreicht_um"], iso(15, 30, date(2024, 2, 29)))



class FeierabendText(unittest.TestCase):
    """Text der Grenze im Band der laufenden Uhr (Befund 26.11.2026, Handy 375 px bei Schrift 130 %: „10-Stunden- | Grenze“ brach am Bindestrich)."""

    def test_zahl_und_wort_bleiben_zusammen(self):
        """Im Quelltext normaler Bindestrich (Suche, Kopieren); festText setzt den Wortverbinder U+2011 nur in der Anzeige (09.12.2026, Band und
        Kachel liegen außerhalb der Seitenbehandlung); zusammen hält am-stueck (white-space: nowrap) im Band und in der Kachel Heute."""
        from tests.webtext import lesen
        js = lesen("stempeluhr.js")
        self.assertIn('`${h}-Stunden-Grenze`', js)                                   # Name folgt der Tagesgrenze (R3 29.11., A2 08.12.2026)
        self.assertNotIn("\u2011", js)
        self.assertIn('<span class="am-stueck">${esc(festText(t))}</span>', js)

    def test_kachel_bricht_vor_um(self):
        """Kachel Heute am Handy 375 px (Sichtung 26.11.2026): „10-Stunden-Grenze um 18:30“ ganz am Stück lief über den Kachelrand. Zusammen bleiben nur
        das Wort und „um 18:30“, umgebrochen wird davor; auch beim Wechsel auf „seit“ (feierabendLaufend) bleibt der Aufbau."""
        from tests.webtext import lesen
        js = lesen("stempeluhr.js")
        self.assertNotIn('<span id="hk-grenze" class="am-stueck">', js)
        self.assertIn('<span id="hk-grenze">${grenzeKachelHtml(text)}</span>', js)
        self.assertIn('<span class="am-stueck">${esc(festText(name))}</span> <span class="am-stueck">', js)
        self.assertIn("grenze.innerHTML = grenzeKachelHtml(grenzeText)", js)


if __name__ == "__main__":
    unittest.main()
