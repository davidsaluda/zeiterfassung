# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Quote-Ampel (A6): Büro-Zeit, die im laufenden Monat noch nötig ist, damit die HO-Quote am Monatsende die Grenze einhält.
Zählregel wie die Quote (R1): HO-Minuten geteilt durch Ist-Minuten (HO + Büro), minutengenau, genau auf der Grenze erlaubt. Restzeit = geplant_min
aus regeln.summe (Soll-Tage ab heute ohne Eintrag; Urlaub, Feiertage und Abschnitte zählen dort schon). Jeder Wert ist von Hand gerechnet."""
import unittest
from datetime import date, datetime

from daten import konfig
from daten import stempel
from kern import bericht
from kern import regeln
from kern.regeln import Abschnitt
from tests.vorlage import standard_db as _db  # noqa: E402

TAG = 480                                                  # Tagessoll bei 40 Stunden an 5 Tagen


def _tage(db, jahr, monat, tage, ho=TAG, dst=0):
    """Trägt an den Tagen „tage“ des Monats je ho und dst Minuten ein."""
    for t in tage:
        db.tag_setzen(date(jahr, monat, t), ho, dst, "", "")


MAERZ_2037_VOR_16 = list(range(2, 7)) + list(range(9, 14))        # Mo 02.–Fr 13.03.2037: 10 Arbeitstage


class BueroNoetigRein(unittest.TestCase):
    """regeln.buero_noetig und regeln.quote_ampel ohne Datenbank."""

    def test_noetig_von_hand(self):
        """HO 4800, Ist 4800, geplant 5760: gesamt 10560, Grenze 80 % = 8448; nötig 4800 + 5760 − 8448 = 2112. Jetzt 100 %: gelb."""
        self.assertEqual(regeln.buero_noetig(4800, 4800, 5760, 80), 2112)
        self.assertEqual(regeln.quote_ampel(4800, 4800, 5760, 80), regeln.AMPEL_GELB)

    def test_genau_auf_der_grenze_gruen(self):
        """HO 800, Ist 1000, geplant 0: 80,00 % genau, nötig 0, grün (rot erst darüber, R1)."""
        self.assertEqual((regeln.buero_noetig(800, 1000, 0, 80), regeln.quote_ampel(800, 1000, 0, 80)), (0, regeln.AMPEL_GRUEN))

    def test_eine_minute_drueber_ohne_restzeit_rot(self):
        """HO 801, Ist 1000, geplant 0: über der Grenze und nichts mehr geplant, also rot; nötig höchstens die Restzeit 0."""
        self.assertEqual((regeln.buero_noetig(801, 1000, 0, 80), regeln.quote_ampel(801, 1000, 0, 80)), (0, regeln.AMPEL_ROT))

    def test_buero_noetig_gelb_auch_wenn_jetzt_auf_der_grenze(self):
        """HO 1600, Ist 2000 (genau 80 %), geplant 480: nötig 1600 + 480 − 1984 = 96 Büro, erreichbar: gelb (K3, grün nur ohne nötige Büro-Zeit)."""
        self.assertEqual((regeln.buero_noetig(1600, 2000, 480, 80), regeln.quote_ampel(1600, 2000, 480, 80)), (96, regeln.AMPEL_GELB))

    def test_gruen_nur_ohne_noetige_buero_zeit(self):
        """HO 1200, Ist 2000 (60 %), geplant 480: 1200 + 480 = 1680 ≤ 1984, nötig 0: grün."""
        self.assertEqual((regeln.buero_noetig(1200, 2000, 480, 80), regeln.quote_ampel(1200, 2000, 480, 80)), (0, regeln.AMPEL_GRUEN))

    def test_null_minuten_gruen(self):
        """Nichts gearbeitet, nichts geplant: keine Quote, nichts nötig."""
        self.assertEqual((regeln.buero_noetig(0, 0, 0, 80), regeln.quote_ampel(0, 0, 0, 80)), (0, regeln.AMPEL_GRUEN))

    def test_nicht_mehr_auszugleichen_rot(self):
        """HO 4000, Ist 4000, geplant 480: auch mit Büro am letzten Tag 4000 / 4480 = 89,3 % > 80 %, rot; nötig = ganze Restzeit 480."""
        self.assertEqual((regeln.buero_noetig(4000, 4000, 480, 80), regeln.quote_ampel(4000, 4000, 480, 80)), (480, regeln.AMPEL_ROT))

    def test_ohne_grenze_nie_noetig(self):
        """Grenze 100 %: nie Büro nötig, immer grün."""
        self.assertEqual((regeln.buero_noetig(9000, 9000, 480, 100), regeln.quote_ampel(9000, 9000, 480, 100)), (0, regeln.AMPEL_GRUEN))

    def test_hochrechnung_rechnet_dasselbe(self):
        """Die Prognose nutzt dieselbe Rechnung: noetig der Monatsprognose = buero_noetig (2112 = 35:12)."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        h = bericht.hochrechnung(db.tage(2037), set(), [], date(2037, 3, 1), date(2037, 3, 31), heute=date(2037, 3, 16))
        self.assertEqual(h["noetig"], "35:12")


class QuoteAmpelMonat(unittest.TestCase):
    """bericht.quote_ampel(db, jetzt): laufender Monat aus der Datenbank, Grenzfälle."""

    def test_monatsanfang_ohne_eintraege_gelb(self):
        """So 01.03.2037: Rest Mo 02.–Di 31.03. = 22 Tage x 480 = 10560, noch keine Zeit; als HO gerechnet nötig
        10560 − 8448 = 2112 Büro (20 %), erreichbar: gelb (K3)."""
        a = bericht.quote_ampel(_db(self), datetime(2037, 3, 1, 9, 0))
        self.assertEqual((a["stufe"], a["noetig_min"], a["geplant_min"], a["jetzt_rot"]), (regeln.AMPEL_GELB, 2112, 10560, False))

    def test_mitte_ueber_der_grenze_aber_auszugleichen_gelb(self):
        """Mo 16.03.2037, 10 Tage HO (4800), jetzt 100 % HO über der Grenze; Rest 12 Tage = 5760, nötig 2112 = 35:12, gelb."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))
        self.assertEqual((a["stufe"], a["noetig_min"], a["noetig"], a["jetzt_rot"], a["grenze"]), (regeln.AMPEL_GELB, 2112, "35:12", True, 80))

    def test_monatsende_gelb(self):
        """Di 31.03.2037: 17 Tage HO (8160), 4 Tage Büro (1920), heute 480 geplant; gesamt 10560, Grenze 8448; nötig 8160 + 480 − 8448 = 192."""
        db = _db(self)
        tage = [2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 23, 24, 25, 26, 27, 30]
        _tage(db, 2037, 3, tage[:17])
        _tage(db, 2037, 3, tage[17:], ho=0, dst=TAG)
        a = bericht.quote_ampel(db, datetime(2037, 3, 31, 7, 0))
        self.assertEqual((a["stufe"], a["noetig_min"], a["noetig"], a["geplant_min"]), (regeln.AMPEL_GELB, 192, "03:12", TAG))

    def test_monatsende_nicht_mehr_auszugleichen_rot(self):
        """Di 31.03.2037: 21 Tage HO (10080), heute 480 geplant; auch mit Büro heute 10080 / 10560 = 95,5 %: rot, nötig die Restzeit 480."""
        db = _db(self)
        _tage(db, 2037, 3, [2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 23, 24, 25, 26, 27, 30])
        a = bericht.quote_ampel(db, datetime(2037, 3, 31, 7, 0))
        self.assertEqual((a["stufe"], a["noetig_min"]), (regeln.AMPEL_ROT, TAG))

    def test_keine_resttage(self):
        """Di 31.03.2037, heute schon eingetragen: geplant 0. 2 Tage HO, 1 Tag Büro = 66,67 %: grün; 3 Tage HO: rot."""
        db = _db(self)
        _tage(db, 2037, 3, [30, 31])
        _tage(db, 2037, 3, [27], ho=0, dst=TAG)
        a = bericht.quote_ampel(db, datetime(2037, 3, 31, 18, 0))
        self.assertEqual((a["stufe"], a["geplant_min"], a["noetig_min"]), (regeln.AMPEL_GRUEN, 0, 0))
        _tage(db, 2037, 3, [27])
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 3, 31, 18, 0))["stufe"], regeln.AMPEL_ROT)

    def test_null_minuten(self):
        """Sa 28.02.2037 (kein Arbeitstag mehr im Monat), nichts eingetragen: Quote ohne Wert, nichts nötig, grün."""
        a = bericht.quote_ampel(_db(self), datetime(2037, 2, 28, 12, 0))
        self.assertEqual((a["stufe"], a["noetig_min"], a["geplant_min"], a["quote"]), (regeln.AMPEL_GRUEN, 0, 0, "–"))

    def test_jahreswechsel_zaehlt_nur_den_neuen_monat(self):
        """Fr 01.01.2038 (Neujahr): 21 Tage HO im Dezember 2037 zählen nicht; Januar 2038 hat noch keine Zeit, gelb (Büro nötig).
        Rest: Mo 04.–Fr 29.01. ohne Mi 06.01. (Heilige Drei Könige) = 19 Tage = 9120; nötig 9120 − 7296 = 1824."""
        db = _db(self)
        _tage(db, 2037, 12, [1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 21, 22, 23, 28, 29, 30, 31])
        a = bericht.quote_ampel(db, datetime(2038, 1, 1, 10, 0))
        self.assertEqual((a["stufe"], a["noetig_min"], a["geplant_min"]), (regeln.AMPEL_GELB, 1824, 9120))

    def test_feiertage_und_urlaub_kuerzen_die_restzeit(self):
        """Mo 04.05.2037: Rest ohne Fr 01.05., Do 14.05. (Himmelfahrt), Mo 25.05. (Pfingstmontag) = 18 Tage = 8640;
        mit Urlaub Mo 18.–Fr 22.05. 13 Tage = 6240."""
        db = _db(self)
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 5, 4, 8, 0))["geplant_min"], 8640)
        for t in range(18, 23):
            db.tag_setzen(date(2037, 5, t), 0, 0, "urlaub", "")
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 5, 4, 8, 0))["geplant_min"], 6240)

    def test_teilzeit_und_elternzeit_abschnitt(self):
        """Mo 16.03.2037, 10 Tage HO (4800). Teilzeit 20 h ab 16.03.: Rest 12 x 240 = 2880, gesamt 7680, Grenze 6144, nötig 1536.
        Elternzeit mit 0 h ab 16.03.: keine Restzeit, 100 % HO und nichts mehr geplant: rot."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        aid = db.abschnitt_speichern(Abschnitt(date(2037, 3, 16), date(2037, 12, 31), 20.0, "teilzeit"))
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))
        self.assertEqual((a["stufe"], a["geplant_min"], a["noetig_min"]), (regeln.AMPEL_GELB, 2880, 1536))
        db.abschnitt_loeschen(aid)
        db.abschnitt_speichern(Abschnitt(date(2037, 3, 16), date(2037, 12, 31), 0.0, "elternzeit"))
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))
        self.assertEqual((a["stufe"], a["geplant_min"]), (regeln.AMPEL_ROT, 0))

    def test_ohne_modus_grenze_keine_ampel(self):
        """Modus „ohne Grenze“: die Ampel bleibt leer (stufe "")."""
        db = _db(self)
        konfig.setzen({"ho_modus": "ohne"})
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))["stufe"], "")


class QuoteAmpelLaufendeUhr(unittest.TestCase):
    """Die laufende Uhr zählt mit, so wie „Gehen“ jetzt buchen würde: Wert live = Wert nach stempel.stop zum selben Zeitpunkt."""

    def _live_gleich_gebucht(self, art, beginn, jetzt):
        """Mo 16.03.2037 nach 10 Tagen HO: Ampel bei laufender Uhr, dann Gehen zur selben Zeit; beide gleich bis auf laeuft. Gibt die Ampel (ohne laeuft) zurück."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        stempel.start(db, art, beginn)
        live = bericht.quote_ampel(db, jetzt)
        stempel.stop(db, jetzt)
        gebucht = bericht.quote_ampel(db, jetzt)
        self.assertEqual((live.pop("laeuft"), gebucht.pop("laeuft")), (True, False))
        self.assertEqual(live, gebucht)
        return live

    def test_buero_laeuft(self):
        """Büro 08:00–12:00 = 240: HO 4800, Ist 5040, Rest 11 Tage = 5280, gesamt 10320, Grenze 8256; nötig 4800 + 5280 − 8256 = 1824."""
        a = self._live_gleich_gebucht("dst", datetime(2037, 3, 16, 8, 0), datetime(2037, 3, 16, 12, 0))
        self.assertEqual(a["noetig_min"], 1824)

    def test_ho_mit_pause_laeuft(self):
        """HO 07:00–14:00 = 420 − Pause 30 = 390: HO 5190, Rest 5280, gesamt 10470, Grenze 8376; nötig 5190 + 5280 − 8376 = 2094."""
        a = self._live_gleich_gebucht("ho", datetime(2037, 3, 16, 7, 0), datetime(2037, 3, 16, 14, 0))
        self.assertEqual(a["noetig_min"], 2094)

    def test_uhr_seit_frueherem_tag_zaehlt_nicht(self):
        """Uhr läuft seit Fr 13.03.2037 20:00: sie bucht auf jenen Tag, heute zählt sie nicht (wie die Kacheln)."""
        db = _db(self)
        _tage(db, 2037, 3, MAERZ_2037_VOR_16)
        stempel.start(db, "dst", datetime(2037, 3, 13, 20, 0))
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 9, 0))
        self.assertEqual((a["noetig_min"], a["laeuft"]), (2112, False))


class GrenzeDesZeitraums(unittest.TestCase):
    """Fund K1: Jahressicht, Prognose und Ampel lesen die HO-Grenze am selben Stichtag wie konfig.fuer_jahr:
    vergangener Zeitraum am Ende, laufender heute, künftiger am Anfang. Tag mit 300 min HO und 180 min Büro = 62,5 %."""

    JAHR = (date(2037, 1, 1), date(2037, 12, 31))
    TAGE = [regeln.Tag(date(2037, 1, 5), ho=300, dst=180)]

    def setUp(self):
        """Standardregeln (Grenze 80 %), danach wieder Standard."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def _rot(self, stichtag, von=None, bis=None):
        """quote_rot von regeln.summe für den Zeitraum (Standard: Jahr 2037) mit diesem Stichtag."""
        return regeln.summe(self.TAGE, set(), [], von or self.JAHR[0], bis or self.JAHR[1], stichtag=stichtag)["quote_rot"]

    def test_kuenftiges_jahr_mit_neuer_grenze(self):
        konfig.aendern({"ho_grenze": 60}, "ab_datum_folgend", "2037-01-01")
        self.assertTrue(self._rot(date(2036, 12, 1)))

    def test_regel_mitten_im_jahr(self):
        konfig.aendern({"ho_grenze": 60}, "ab_datum_folgend", "2037-07-01")
        self.assertFalse(self._rot(date(2036, 12, 1)))             # künftiges Jahr: Regel vom 01.01. (80 %)
        self.assertTrue(self._rot(date(2037, 8, 1)))               # laufendes Jahr: heutige Regel (60 %)
        self.assertTrue(self._rot(date(2038, 3, 1)))               # vergangenes Jahr: Regel vom 31.12. (60 %)

    def test_jahreswechsel_im_zeitraum(self):
        konfig.aendern({"ho_grenze": 60}, "ab_datum_folgend", "2037-01-01")
        self.assertFalse(self._rot(date(2036, 12, 15), date(2036, 12, 1), date(2037, 1, 31)))   # läuft noch: heute 80 %

    def test_prognose_und_ampel_gleiche_grenze(self):
        konfig.aendern({"ho_grenze": 60}, "ab_datum_folgend", "2037-01-01")
        heute = date(2036, 12, 1)
        s = regeln.summe(self.TAGE, set(), [], *self.JAHR, stichtag=heute)
        self.assertEqual(s["grenze_min"], s["plan_min"] * 60 // 100)
        h = bericht.hochrechnung(self.TAGE, set(), [], *self.JAHR, heute=heute)
        self.assertEqual(h["grenze80"], bericht.fmt_dauer(s["grenze_min"]))
        a = bericht._ampel(self.TAGE, set(), [], heute, None, "hhmm", *self.JAHR)
        self.assertEqual(a["grenze"], 60)

    def test_prognose_nennt_grenze_des_jahres(self):
        """Der Text der Prognose („HO-Luft bis … %“) nimmt die Grenze aus der Antwort, nicht die heutige."""
        konfig.aendern({"ho_grenze": 60}, "ab_datum_folgend", "2037-01-01")
        h = bericht.hochrechnung(self.TAGE, set(), [], *self.JAHR, heute=date(2036, 12, 1))
        self.assertEqual(h["grenze"], 60)


if __name__ == "__main__":
    unittest.main()
