# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Team zufallstests (Debugging 29.11.2026): feste, von Hand gerechnete Grenzfälle des Rechenkerns, unabhängig von den
Zufallstests. Regeln ab Werk: Regelarbeitszeit 06:00–20:00, Tagesgrenze 10:00, Pausenregel über 6 Stunden 30 Minuten (anteilig), 40 h Mo–Fr,
Bayern, 24.12. und 31.12. frei, 20 Gleittage, HO-Grenze 80 %. Geprüft: Tagesrechnung (Mitternacht, 0 Minuten, Schwelle der Pausenregel, Kappzeit,
Tage vor KAPPZEIT_AB), Quote, Büro-Tag, Krank im Dienst, Jahreswechsel, KW 53, Schaltjahr, Feiertage, Teilzeit und Elternzeit, Jahreslimits
mit Startwerten, dazu der behobene Fehler der Pflichtpause mit einem Eintrag ganz außerhalb der Regelarbeitszeit."""
import unittest
from datetime import date

from daten import konfig
from kern import regeln
from kern.regeln import Abschnitt, Tag

TAG = date(2030, 3, 12)          # Dienstag nach KAPPZEIT_AB, kein Feiertag
VOR_KAPPZEIT = date(2026, 11, 25)


def stunde(h: int, m: int = 0) -> int:
    """Minuten ab Mitternacht (h über 24 = Folgetag)."""
    return h * 60 + m


def rechnen(eintraege, d=TAG, freigabe=False):
    """(Summe netto, Kappzeit je Grund) von regeln.tag_rechnen für Einträge (Ort, Kommen, Gehen, Pause von Hand)."""
    aus, kapp = regeln.tag_rechnen([[o, k, g, p, 0] for o, k, g, p in eintraege], d, freigabe)
    return sum(e[4] for e in aus), kapp


class MitRegeln(unittest.TestCase):
    """Jeder Test mit eigenem Regelstand ab Werk."""

    def setUp(self):
        """Eigener Regelstand ab Werk."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        konfig.zuruecksetzen()

    def tearDown(self):
        """Regelstand freigeben."""
        self._stand.__exit__(None, None, None)


class TagesrechnungGrenzfaelle(MitRegeln):
    """regeln.tag_rechnen an festen, von Hand gerechneten Fällen."""

    def test_genau_sechs_stunden_ohne_pause(self):
        """08:00–14:00 = 6:00: Pausenregel greift erst darüber, netto 360."""
        self.assertEqual(rechnen([("dst", stunde(8), stunde(14), 0)])[0], 360)

    def test_eine_minute_ueber_sechs_stunden_eine_minute_pause(self):
        """08:00–14:01: anteilig 1 Minute Pause, netto bleibt 360."""
        self.assertEqual(rechnen([("dst", stunde(8), stunde(14, 1), 0)])[0], 360)

    def test_acht_stunden_volle_pflichtpause(self):
        """08:00–16:00 ohne Pause von Hand (0 schaltet nicht aus): 480 − 30 = 450."""
        self.assertEqual(rechnen([("ho", stunde(8), stunde(16), 0)])[0], 450)

    def test_pause_von_hand_groesser_als_pflichtpause(self):
        """08:00–16:00 mit 45 Minuten von Hand: keine weitere Pflichtpause, netto 435."""
        self.assertEqual(rechnen([("ho", stunde(8), stunde(16), 45)])[0], 435)

    def test_luecke_zaehlt_als_pause(self):
        """08:00–12:00 und 12:30–16:30: Lücke 30 Minuten deckt die Pflichtpause, netto 480."""
        self.assertEqual(rechnen([("dst", stunde(8), stunde(12), 0), ("ho", stunde(12, 30), stunde(16, 30), 0)])[0], 480)

    def test_reihenfolge_egal(self):
        """Dieselben Einträge umgekehrt geben dieselbe Summe und Kappzeit."""
        liste = [("dst", stunde(5), stunde(9), 0), ("ho", stunde(10), stunde(21), 15)]
        self.assertEqual(rechnen(liste), rechnen(list(reversed(liste))))

    def test_eintrag_teils_vor_beginn(self):
        """05:00–14:00: 60 Minuten Kappzeit vor 06:00, innen 8:00, Pflichtpause 30, netto 450."""
        netto, kapp = rechnen([("dst", stunde(5), stunde(14), 0)])
        self.assertEqual((netto, kapp), (450, {"vor": 60, "nach": 0, "ueber": 0}))

    def test_ueber_tagesgrenze_ohne_freigabe(self):
        """06:00–17:00 = 11:00, Pause 30, netto 630, ohne Freigabe auf 600 gekappt (30 über der Grenze)."""
        netto, kapp = rechnen([("dst", stunde(6), stunde(17), 0)])
        self.assertEqual((netto, kapp["ueber"]), (600, 30))

    def test_ueber_tagesgrenze_mit_freigabe(self):
        """Wie oben mit Freigabe: 630 netto, keine Kappzeit über der Grenze."""
        netto, kapp = rechnen([("dst", stunde(6), stunde(17), 0)], freigabe=True)
        self.assertEqual((netto, kapp["ueber"]), (630, 0))

    def test_ausserhalb_auch_mit_freigabe_gekappt(self):
        """19:00–21:00 mit Freigabe: nach 20:00 bleibt Kappzeit (60), netto 60."""
        netto, kapp = rechnen([("ho", stunde(19), stunde(21), 0)], freigabe=True)
        self.assertEqual((netto, kapp["nach"]), (60, 60))

    def test_ueber_mitternacht(self):
        """18:00–02:00 (Folgetag): innen 18:00–20:00 = 120, 360 Minuten Kappzeit nach 20:00, keine Pause."""
        netto, kapp = rechnen([("ho", stunde(18), stunde(26), 0)])
        self.assertEqual((netto, kapp), (120, {"vor": 0, "nach": 360, "ueber": 0}))

    def test_silvesternacht_ueber_jahreswechsel_ganz_ausserhalb(self):
        """31.12.2026 22:00–01:00: ganz außerhalb, netto 0, 180 Minuten Kappzeit nach 20:00."""
        netto, kapp = rechnen([("ho", stunde(22), stunde(25), 0)], d=date(2026, 12, 31))
        self.assertEqual((netto, kapp["nach"]), (0, 180))

    def test_null_minuten(self):
        """Kommen = Gehen (08:00–08:00): netto 0, keine Kappzeit."""
        self.assertEqual(rechnen([("dst", stunde(8), stunde(8), 0)]), (0, {"vor": 0, "nach": 0, "ueber": 0}))

    def test_vor_kappzeit_ab_ohne_kappzeit(self):
        """25.11.2026 (vor KAPPZEIT_AB) 05:00–17:00: keine Regelarbeitszeit und keine Kappzeit, nur Pause 30, netto 690."""
        netto, kapp = rechnen([("dst", stunde(5), stunde(17), 0)], d=VOR_KAPPZEIT)
        self.assertEqual((netto, kapp), (690, {"vor": 0, "nach": 0, "ueber": 0}))

    def test_erster_tag_mit_kappzeit(self):
        """26.11.2026 (KAPPZEIT_AB) 05:00–17:00: 60 vor 06:00, innen 660, Pause 30 = 630, gekappt auf 600."""
        netto, kapp = rechnen([("dst", stunde(5), stunde(17), 0)], d=regeln.KAPPZEIT_AB)
        self.assertEqual((netto, kapp), (600, {"vor": 60, "nach": 0, "ueber": 30}))

    def test_bekannt_pflichtpause_frueher_eintrag_ganz_ausserhalb(self):
        """Behobener Fehler (Fund „Pflichtpause zählt Lücke zu Einträgen ganz außerhalb der Regelarbeitszeit als Pause“, regeln._pflichtpause,
        Debugging 29.11.2026): 04:00–05:00 plus 13:00–19:30 ist innen 6:30, Pflichtpause 30, also 360 netto (vorher 390, weil 06:00–13:00
        als Lücke zählte)."""
        self.assertEqual(rechnen([("dst", stunde(4), stunde(5), 0), ("dst", stunde(13), stunde(19, 30), 0)])[0], 360)


class Quote(MitRegeln):
    """Quote = HO / Ist minutengenau, rot erst über 80 %; Tag mit HO und Büro ist Büro-Tag; Krank im Dienst nicht in der Quote."""

    def summe(self, tage, von=date(2030, 3, 11), bis=date(2030, 3, 15)):
        """summe ohne eigene freie Tage und Abschnitte, Stichtag nach dem Zeitraum."""
        return regeln.summe(tage, set(), [], von, bis, stichtag=date(2031, 1, 1))

    def test_genau_80_prozent_erlaubt(self):
        """384 HO zu 96 Büro = 80 %: an der Grenze, nicht rot."""
        self.assertEqual((regeln.ueber_grenze(384, 480, 80), regeln.an_grenze(384, 480, 80)), (False, True))

    def test_eine_minute_ueber_80_prozent_rot(self):
        """385 HO von 480 = 80,2 %: rot."""
        self.assertTrue(regeln.ueber_grenze(385, 480, 80))

    def test_minutengenau_ohne_rundung(self):
        """401 HO von 501 = 80,04 %: rot, obwohl gerundet 80 %."""
        self.assertTrue(regeln.ueber_grenze(401, 501, 80))

    def test_quote_ist_ho_durch_ist(self):
        """HO 300 + 200, Büro 100: Quote 500 / 600."""
        r = self.summe([Tag(date(2030, 3, 11), ho=300), Tag(date(2030, 3, 12), ho=200, dst=100)])
        self.assertAlmostEqual(r["quote"], 500 / 600)

    def test_ho_und_buero_ist_buero_tag(self):
        """Ein Tag mit 300 HO und 1 Minute Büro zählt als Büro-Tag, nicht als HO-Tag."""
        r = self.summe([Tag(date(2030, 3, 11), ho=300, dst=1)])
        self.assertEqual((r["dst_tage"], r["ho_tage"]), (1, 0))

    def test_null_minuten_keine_quote(self):
        """Nur ein Tag mit 0 Minuten: kein HO- oder Büro-Tag, Quote None, nicht rot."""
        r = self.summe([Tag(date(2030, 3, 11))])
        self.assertEqual((r["ho_tage"], r["dst_tage"], r["quote"], r["quote_rot"]), (0, 0, None, False))

    def test_krank_im_dienst_auffuellen_nicht_in_quote(self):
        """Krank im Dienst mit 200 HO: Rest 280 bis zum Soll aufgefüllt, Quote nur aus 200 HO, kein Kranktag."""
        r = self.summe([Tag(date(2030, 3, 11), ho=200, art=regeln.KRANK_IM_DIENST)], bis=date(2030, 3, 11))
        self.assertEqual((r["aufgefuellt_min"], r["ist_min"], r["ist_soll_min"], r["krank"], r["krank_dienst"]), (280, 200, 480, 0, 1))


class Kalender(MitRegeln):
    """Jahreswechsel, KW 53, Schaltjahr, Feiertage (Bayern) im Soll."""

    def soll_tage(self, von, bis, abschnitte=()):
        """Soll-Tage von bis bis ohne Einträge."""
        return regeln.summe([], set(), list(abschnitte), von, bis, stichtag=date(2040, 1, 1))["soll_tage"]

    def test_kw53_2026_ueber_jahreswechsel(self):
        """KW 53 2026 (Mo 28.12.2026–So 03.01.2027): Soll nur 28., 29., 30.12. (31.12. frei, 01.01. Feiertag), geteilt gleich wie am Stück."""
        self.assertEqual(self.soll_tage(date(2026, 12, 28), date(2027, 1, 3)), 3)
        self.assertEqual(self.soll_tage(date(2026, 12, 28), date(2026, 12, 31)) + self.soll_tage(date(2027, 1, 1), date(2027, 1, 3)), 3)

    def test_schaltjahr_februar(self):
        """Februar 2028 hat 21 Werktage (29.02. ist Dienstag), Februar 2029 hat 20."""
        self.assertEqual((self.soll_tage(date(2028, 2, 1), date(2028, 2, 29)), self.soll_tage(date(2029, 2, 1), date(2029, 2, 28))), (21, 20))

    def test_heiligabend_und_drei_koenige_frei(self):
        """24.12.2026 (Do) und 06.01.2031 (Mo, Bayern) sind kein Werktag: Urlaub dort abgelehnt."""
        for d in (date(2026, 12, 24), date(2031, 1, 6)):
            with self.subTest(d=d), self.assertRaises(konfig.Meldung):
                regeln.ganzen_tag_pruefen(d, "urlaub", 0, set(), [], {})

    def test_urlaub_am_schalttag_erlaubt(self):
        """Urlaub am 29.02.2028 (Dienstag) ist erlaubt."""
        self.assertIsNone(regeln.ganzen_tag_pruefen(date(2028, 2, 29), "urlaub", 0, set(), [], {}))


class TeilzeitElternzeit(MitRegeln):
    """Teilzeit mit gewählten Tagen und Elternzeit mit 0 h in Soll und Kind krank."""

    TEILZEIT = Abschnitt(date(2030, 3, 1), date(2030, 3, 31), wochenstunden=20, art="teilzeit", arbeitstage="Mo,Di,Mi")
    ELTERNZEIT = Abschnitt(date(2030, 3, 1), date(2030, 3, 31), wochenstunden=0, art="elternzeit")

    def test_teilzeit_soll_nur_an_gewaehlten_tagen(self):
        """Woche 11.–15.03.2030 mit Teilzeit Mo, Di, Mi: 3 Soll-Tage."""
        r = regeln.summe([], set(), [self.TEILZEIT], date(2030, 3, 11), date(2030, 3, 15), stichtag=date(2040, 1, 1))
        self.assertEqual(r["soll_tage"], 3)

    def test_kind_krank_nur_an_teilzeit_arbeitstag(self):
        """Kind krank am Mo 11.03.2030 erlaubt, am Do 14.03.2030 (kein Arbeitstag) abgelehnt."""
        self.assertIsNone(regeln.ganzen_tag_pruefen(date(2030, 3, 11), regeln.KIND_KRANK, 0, set(), [self.TEILZEIT], {}))
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(date(2030, 3, 14), regeln.KIND_KRANK, 0, set(), [self.TEILZEIT], {})

    def test_elternzeit_kein_soll_kein_kind_krank(self):
        """Elternzeit mit 0 h: keine Soll-Tage, Kind krank abgelehnt."""
        r = regeln.summe([], set(), [self.ELTERNZEIT], date(2030, 3, 11), date(2030, 3, 15), stichtag=date(2040, 1, 1))
        self.assertEqual(r["soll_tage"], 0)
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(date(2030, 3, 11), regeln.KIND_KRANK, 0, set(), [self.ELTERNZEIT], {})

    def test_sonderurlaub_mit_minuten_abgelehnt(self):
        """Sonderurlaub ist ein ganzer Tag ohne Arbeitszeit: mit 1 Minute abgelehnt."""
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(TAG, regeln.SONDERURLAUB, 1, set(), [], {})


def werktage(jahr: int, n: int) -> list:
    """Die ersten n Werktage (Regeln ab Werk, Bayern) ab dem 10.01. des Jahres."""
    tage, d = [], date(jahr, 1, 10)
    while len(tage) < n:
        if regeln.ist_werktag(d, set()):
            tage.append(d)
        d = d.fromordinal(d.toordinal() + 1)
    return tage


def startwerte(ab: date, gleittage=0, kind_krank=0):
    """Startwerte mit Gleittagen und Kind krank, sonst 0."""
    return konfig.Startwerte(ab=ab, ho_min=0, dst_min=0, urlaub=0, gleittage=gleittage, krank=0, kind_krank=kind_krank, gleitzeit_min=0, freizeit_min=0)


class Jahreslimits(MitRegeln):
    """Kind krank nach Jahr, Gleittage mit Startwerten und über den Jahreswechsel (regeln.ganzen_tag_pruefen)."""

    def test_kind_krank_gesetzlich_nach_jahr(self):
        """Gesetzlich versichert: 2024 bis 2026 je 15 Tage, 2023 und 2027 je 10."""
        self.assertEqual([regeln.kind_krank_max(j) for j in (2023, 2024, 2026, 2027)], [10, 15, 15, 10])

    def test_gleittag_20_im_jahr_der_21_abgelehnt(self):
        """20 Gleittage 2030 eingetragen: der 21. wird abgelehnt."""
        arten = {d: "gleittag" for d in werktage(2030, 20)}
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(date(2030, 6, 4), "gleittag", 0, set(), [], arten)

    def test_gleittage_vorjahr_zaehlen_nicht(self):
        """20 Gleittage 2029: am 02.01.2030 ist ein Gleittag wieder erlaubt."""
        arten = {d: "gleittag" for d in werktage(2029, 20)}
        self.assertIsNone(regeln.ganzen_tag_pruefen(date(2030, 1, 2), "gleittag", 0, set(), [], arten))

    def test_gleittage_startwert_zaehlt_mit(self):
        """Startwert 19 Gleittage ab 01.03.2030 und ein eingetragener: der nächste wird abgelehnt."""
        sw = startwerte(date(2030, 3, 1), gleittage=19)
        arten = {date(2030, 3, 4): "gleittag"}
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(date(2030, 3, 5), "gleittag", 0, set(), [], arten, sw)

    def test_startwert_gilt_nicht_im_folgejahr(self):
        """Startwert 20 Gleittage ab 01.03.2030: im Jahr 2031 zählt er nicht, ein Gleittag ist erlaubt."""
        sw = startwerte(date(2030, 3, 1), gleittage=20)
        self.assertIsNone(regeln.ganzen_tag_pruefen(date(2031, 3, 4), "gleittag", 0, set(), [], {}, sw))

    def test_kind_krank_startwert_bis_limit(self):
        """2030 (Limit 10): Startwert 9 erlaubt noch einen Tag, Startwert 10 keinen."""
        self.assertIsNone(regeln.ganzen_tag_pruefen(date(2030, 3, 5), regeln.KIND_KRANK, 0, set(), [], {}, startwerte(date(2030, 3, 1), kind_krank=9)))
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(date(2030, 3, 5), regeln.KIND_KRANK, 0, set(), [], {}, startwerte(date(2030, 3, 1), kind_krank=10))


if __name__ == "__main__":
    unittest.main()
