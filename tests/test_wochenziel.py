# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wochenziel (Wunsch 22.11.2026) und Tagesziel (Entscheidung des Entwicklers vom 24.11.2026). Wochenziel: Balken Ist von Soll der ganzen Woche mit Marke
„Soll bis heute“ (woche.wochenziel_balken, Feld „wochenziel“ von GET /api/woche; einen Satz gibt es dort nicht mehr). Tagesziel: der Satz der Kachel
„Heute“ (woche.tagesziel_satz, Feld „tagesziel“): Uhr läuft „Bis 16:12 für dein Tagessoll“, erreicht „Tagessoll erreicht (+00:20)“, Uhr aus
„Noch 03:12 bis Tagessoll“, ohne Soll leer. Gerechnet mit der Tagesrechnung (Pflichtpause, Regelarbeitszeit 06:00–20:00, Tagesgrenze 10:00 ab Werk)."""
import unittest
from datetime import date, datetime

from daten import konfig
from kern import bericht, woche
from kern.regeln import Abschnitt
from tests.vorlage import frisch

FR = date(2038, 3, 5)                                   # Freitag der KW 9/2038 (01.03. bis 07.03., ohne Feiertag)
LEER = {"satz": "", "gehen": "", "saldo_heute": "", "saldo_heute_min": 0, "soll_tag": "", "soll_tag_min": 0, "freizeit": False}


def satz(fehlt, lauf=0, gehen="15:00", zeitformat="hhmm"):
    """Nur der Satz von woche.tagesziel_satz (gehen leer: die Uhr läuft nicht oder das Soll ist heute nicht mehr erreichbar)."""
    return woche.tagesziel_satz(fehlt, lauf, gehen, zeitformat)["satz"]


def bis(uhr):
    """Der Satz bei laufender Uhr, wenn das Tagessoll heute erreichbar ist."""
    return f"Bis {uhr} für dein Tagessoll"


def noch(dauer):
    """Der Satz, wenn noch Zeit bis zum Tagessoll fehlt (Uhr aus oder heute nicht mehr erreichbar)."""
    return f"Noch {dauer} bis Tagessoll"


class Rechnung(unittest.TestCase):
    """Der Satz aus dem Fehlenden, dem, was „Gehen“ jetzt dazubuchen würde, und der Uhrzeit aus der Tagesrechnung (daten.stempel.tagesziel)."""

    def test_offen(self):
        self.assertEqual(satz(300), bis("15:00"))
        self.assertEqual(satz(300, lauf=120, gehen="13:00"), bis("13:00"))

    def test_laufende_uhr_deckt_es(self):
        self.assertEqual(satz(60, lauf=120), "Tagessoll erreicht (+01:00)")

    def test_erreicht(self):
        self.assertEqual(satz(-20, gehen=""), "Tagessoll erreicht (+00:20)")
        self.assertEqual(satz(0, gehen=""), "Tagessoll erreicht (+00:00)")          # 0 Minuten fehlen
        self.assertEqual(satz(1, gehen=""), noch("00:01"))                           # 1 Minute fehlt: noch nicht erreicht
        self.assertEqual(satz(-60, zeitformat="dezimal"), "Tagessoll erreicht (+1,00)")

    def test_uhr_aus_oder_nicht_erreichbar(self):
        self.assertEqual(satz(192, gehen=""), noch("03:12"))
        self.assertEqual(satz(192, gehen="", zeitformat="dezimal"), noch("3,20"))
        self.assertEqual(satz(300, lauf=60, gehen=""), noch("04:00"))

    def test_gehen_nur_wenn_offen(self):
        gehen = lambda fehlt, uhr="15:00": woche.tagesziel_satz(fehlt, 0, uhr)["gehen"]   # noqa: E731
        self.assertEqual((gehen(300), gehen(-60), gehen(300, "")), ("15:00", "", ""))

    def test_balken(self):
        z = woche.wochenziel_balken(2400, 1200, 1440)
        self.assertEqual((z["soll_min"], z["ist_min"], z["prozent"], z["soll"], z["ist"], z["soll_heute_min"], z["soll_heute"], z["marke"]),
                         (2400, 1200, 50, "40:00", "20:00", 1440, "24:00", 60))
        self.assertEqual(woche.wochenziel_balken(2400, 3000, 2400)["prozent"], 100)
        leer = woche.wochenziel_balken(0, 0, 0)
        self.assertEqual((leer["prozent"], leer["marke"]), (0, 0))                     # 0-Minuten-Soll: keine Teilung durch 0


class InDerWoche(unittest.TestCase):
    """Die Felder „wochenziel“ und „tagesziel“ von bericht.woche mit festem jetzt."""

    def setUp(self):
        """Legt eine frische Testdatenbank an und setzt die Einstellungen nach dem Test zurück."""
        self.db = frisch()
        self.addCleanup(konfig.zuruecksetzen)

    def tage(self, *eintraege):
        """Tage eintragen: (Datum, HO-Minuten, Büro-Minuten, Art)."""
        for d, ho, dst, art in eintraege:
            self.db.tag_setzen(d, ho, dst, art, "")

    def woche_(self, j, kw, jetzt):
        """Die Antwort von bericht.woche zum Zeitpunkt jetzt."""
        return bericht.woche(self.db, j, kw, jetzt=jetzt)

    def ziel(self, j, kw, jetzt):
        """Das Tagesziel der KW zum Zeitpunkt jetzt."""
        return self.woche_(j, kw, jetzt)["tagesziel"]

    def test_wochenziel_ohne_satz(self):
        z = self.woche_(2038, 9, datetime(2038, 3, 1, 8, 0))["wochenziel"]
        self.assertEqual((z["soll_min"], z["soll_heute_min"], z["marke"]), (2400, 480, 20))
        self.assertFalse({"satz", "gehen"} & set(z))

    def test_montag_uhr_aus(self):
        self.assertEqual(self.ziel(2038, 9, datetime(2038, 3, 1, 8, 0)),
                         {"satz": noch("08:00"), "gehen": "", "saldo_heute": "−08:00", "saldo_heute_min": -480, "soll_tag": "08:00", "soll_tag_min": 480, "freizeit": False})

    def test_nur_der_heutige_tag_zaehlt(self):
        self.tage((date(2038, 3, 1), 540, 0, ""), (date(2038, 3, 2), 300, 0, ""))      # Plus und Minus der Woche ändern das Tagesziel nicht
        self.assertEqual(self.ziel(2038, 9, datetime(2038, 3, 3, 10, 0))["satz"], noch("08:00"))

    def test_vormittag_gebucht(self):
        self.tage((FR, 180, 0, ""))
        z = self.ziel(2038, 9, datetime(2038, 3, 5, 12, 0))
        self.assertEqual((z["satz"], z["saldo_heute"], z["saldo_heute_min"]), (noch("05:00"), "−05:00", -300))

    def test_erreicht(self):
        self.tage((FR, 500, 0, ""))
        z = self.ziel(2038, 9, datetime(2038, 3, 5, 18, 0))
        self.assertEqual((z["satz"], z["saldo_heute"], z["saldo_heute_min"]), ("Tagessoll erreicht (+00:20)", "+00:20", 20))

    def test_laufende_stempeluhr(self):
        self.db.stempel_setzen("ho", datetime(2038, 3, 5, 8, 0))
        z = self.ziel(2038, 9, datetime(2038, 3, 5, 10, 0))
        self.assertEqual((z["satz"], z["gehen"], z["saldo_heute_min"]), (bis("16:30"), "16:30", -480))   # Saldo ohne die laufende Uhr

    def test_laufende_uhr_nach_gebuchtem_block(self):
        self.tage((FR, 120, 0, ""))
        self.db.stempel_setzen("dst", datetime(2038, 3, 5, 14, 0))
        self.assertEqual(self.ziel(2038, 9, datetime(2038, 3, 5, 14, 30))["satz"], bis("20:00"))     # 6:00 fehlen, genau 6:00: keine Pause

    def test_pause_und_weiter(self):
        """06:00–10:00 gestempelt, Weiter um 10:10: die Lücke zählt auf die Pflichtpause an, es fehlen noch 20 Minuten; Soll 8:00 um 14:30."""
        from daten import stempel
        stempel.start(self.db, "dst", datetime(2038, 3, 5, 6, 0))
        stempel.stop(self.db, datetime(2038, 3, 5, 10, 0))
        stempel.start(self.db, "dst", datetime(2038, 3, 5, 10, 10))
        z = self.ziel(2038, 9, datetime(2038, 3, 5, 13, 0))
        self.assertEqual((z["satz"], z["gehen"]), (bis("14:30"), "14:30"))

    def test_laufende_uhr_ueber_mitternacht(self):
        self.db.stempel_setzen("ho", datetime(2038, 3, 5, 20, 0))
        self.assertEqual(self.ziel(2038, 9, datetime(2038, 3, 5, 21, 0))["satz"], noch("08:00"))     # nach 20:00 Kappzeit: die Uhr bringt heute nichts

    def test_uhr_seit_gestern_zaehlt_nicht_fuer_heute(self):
        self.db.stempel_setzen("ho", datetime(2038, 3, 4, 20, 0))
        z = self.ziel(2038, 9, datetime(2038, 3, 5, 10, 0))
        self.assertEqual((z["satz"], z["gehen"]), (noch("08:00"), ""))

    def test_ueber_10_stunden_soll(self):
        self.db.abschnitt_speichern(Abschnitt(date(2038, 3, 1), date(2038, 12, 31), 55.0, "normal", "Mo,Di,Mi,Do,Fr"))   # 11:00 je Tag
        self.db.stempel_setzen("ho", datetime(2038, 3, 5, 7, 0))
        z = self.ziel(2038, 9, datetime(2038, 3, 5, 7, 0))
        self.assertEqual((z["satz"], z["gehen"], z["soll_tag"]), (noch("11:00"), "", "11:00"))

    def test_teilzeit_ab_mittwoch(self):
        self.db.abschnitt_speichern(Abschnitt(date(2038, 3, 3), date(2038, 12, 31), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        z = self.ziel(2038, 9, datetime(2038, 3, 3, 9, 0))
        self.assertEqual((z["satz"], z["soll_tag"], z["soll_tag_min"]), (noch("04:00"), "04:00", 240))

    def test_elternzeit_0_minuten_soll(self):
        self.db.abschnitt_speichern(Abschnitt(date(2038, 3, 1), date(2038, 3, 31), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.tage((FR, 60, 0, ""))                                          # Arbeit an einem Werktag ohne Soll zählt zur Gleitzeit, nicht zum Freizeitkonto
        z = self.ziel(2038, 9, datetime(2038, 3, 5, 9, 0))
        self.assertEqual((z["satz"], z["soll_tag_min"], z["freizeit"], z["saldo_heute"], z["saldo_heute_min"]), ("", 0, False, "+01:00", 60))

    def test_krank_im_dienst_heute_ist_aufgefuellt(self):
        self.tage((FR, 0, 180, "krank_dienst"))
        self.assertEqual(self.ziel(2038, 9, datetime(2038, 3, 5, 11, 0))["satz"], "Tagessoll erreicht (+00:00)")

    def test_gleittag_ohne_satz(self):
        self.tage((FR, 0, 0, "gleittag"))
        z = self.ziel(2038, 9, datetime(2038, 3, 5, 9, 0))
        self.assertEqual((z["satz"], z["soll_tag_min"], z["saldo_heute_min"], z["freizeit"]), ("", 0, -480, False))   # Saldo: der Gleittag kostet sein Soll

    def test_samstag_und_feiertag(self):
        self.assertEqual(self.ziel(2038, 9, datetime(2038, 3, 6, 12, 0)), {**LEER, "soll_tag": "00:00"})
        self.assertEqual(self.ziel(2024, 18, datetime(2024, 5, 1, 12, 0))["satz"], "")

    def test_freizeit_bei_arbeit_am_wochenende(self):
        self.tage((date(2038, 3, 6), 120, 0, ""))
        z = self.ziel(2038, 9, datetime(2038, 3, 6, 12, 0))
        self.assertEqual((z["satz"], z["freizeit"], z["saldo_heute"]), ("", True, ""))
        self.db.stempel_setzen("ho", datetime(2038, 3, 7, 9, 0))           # Sonntag: die Uhr läuft, noch nichts gebucht
        self.assertTrue(self.ziel(2038, 9, datetime(2038, 3, 7, 10, 0))["freizeit"])

    def test_andere_wochen_ohne_tagesziel(self):
        self.tage((date(2038, 3, 1), 480, 0, ""))
        self.assertEqual(self.ziel(2038, 9, datetime(2038, 3, 10, 9, 0)), LEER)
        self.assertEqual(self.ziel(2038, 9, datetime(2038, 2, 20, 9, 0)), LEER)
        vergangen = self.woche_(2038, 9, datetime(2038, 3, 10, 9, 0))["wochenziel"]
        self.assertEqual((vergangen["ist_min"], vergangen["soll_min"], vergangen["soll_heute_min"]), (480, 2400, 2400))

    def test_ueber_den_jahreswechsel(self):
        """KW 53/2026: 28.12.2026 bis 03.01.2027; Do 31.12. ist ab Werk frei, Fr 01.01. Feiertag."""
        self.tage((date(2026, 12, 28), 420, 0, ""))
        self.assertEqual(self.ziel(2026, 53, datetime(2026, 12, 29, 8, 0))["satz"], noch("08:00"))
        self.assertEqual(self.ziel(2026, 53, datetime(2026, 12, 31, 8, 0))["satz"], "")
        self.assertEqual(self.ziel(2026, 53, datetime(2027, 1, 1, 8, 0))["satz"], "")

    def test_schaltjahr_29_februar(self):
        """Di 29.02.2028 ist Faschingsdienstag (Soll ab Werk 4:00)."""
        z = self.ziel(2028, 9, datetime(2028, 2, 29, 8, 0))
        self.assertEqual((z["satz"], z["soll_tag"]), (noch("04:00"), "04:00"))

    def test_dezimal(self):
        z = bericht.woche(self.db, 2038, 9, "dezimal", jetzt=datetime(2038, 3, 5, 8, 0))["tagesziel"]
        self.assertEqual((z["satz"], z["saldo_heute"], z["soll_tag"]), (noch("8,00"), "−8,00", "8,00"))


if __name__ == "__main__":
    unittest.main()
