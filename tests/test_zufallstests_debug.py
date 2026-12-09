# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gezielte Tests gegen Mutanten, die den Zählfunktionen-Tests und den Zufallstests entgingen (Mutationsprobe 29.11.2026, Team zufallstests,
werkzeuge/pruefen/mutation.py auf regeln.py, urlaub.py, woche.py). Jeder Test nennt die Stelle, deren Mutante er tötet; von Hand gerechnet."""
import unittest
from datetime import date

from daten import konfig
from kern import regeln, urlaub, woche
from kern.regeln import OHNE_UHRZEIT, Abschnitt, Tag

DI = date(2030, 3, 12)                     # Dienstag, nach KAPPZEIT_AB, kein Feiertag in Bayern, Tagessoll 8:00 bei 40 Wochenstunden
FR, SA, SO = date(2030, 3, 15), date(2030, 3, 16), date(2030, 3, 17)
OHNE = {"vor": 0, "nach": 0, "ueber": 0}


class MitRegeln(unittest.TestCase):
    """Jeder Test mit eigenem Regelstand ab Werk."""

    def setUp(self):
        """Eigener Regelstand, ab Werk."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        konfig.zuruecksetzen()

    def tearDown(self):
        """Regelstand wieder freigeben."""
        self._stand.__exit__(None, None, None)


class TagesrechnungOhneUhrzeit(MitRegeln):
    """regeln._rechnen und pausen_je_eintrag (Mutanten regeln.py:205 und :210)."""

    def test_nur_eintraege_ohne_uhrzeit_ohne_kappzeit_und_pause(self):
        """Ein Tag nur mit Stunden ohne Uhrzeit hat keine Kappzeit und keine Pause, die Minuten bleiben."""
        liste = [["ho", OHNE_UHRZEIT, OHNE_UHRZEIT, 0, 300], ["dst", OHNE_UHRZEIT, OHNE_UHRZEIT, 0, 120]]
        aus, kapp = regeln.tag_rechnen(liste, DI, False)
        self.assertEqual(kapp, OHNE)
        self.assertEqual([e[4] for e in aus], [300, 120])
        self.assertEqual(regeln.pausen_je_eintrag(liste, DI, False), [0, 0])

    def test_pause_je_eintrag_mit_und_ohne_uhrzeit(self):
        """08:00–15:00 (7 Stunden) mit 15 Minuten Pause von Hand: Pause 30 (15 von Hand plus 15 Pflichtpause); der Eintrag ohne Uhrzeit hat Pause 0."""
        liste = [["dst", 480, 900, 15, 0], ["ho", OHNE_UHRZEIT, OHNE_UHRZEIT, 0, 60]]
        self.assertEqual(regeln.pausen_je_eintrag(liste, DI, False), [30, 0])
        self.assertEqual([e[4] for e in regeln.tag_rechnen(liste, DI, False)[0]], [390, 60])


class PausenregelJeTag(MitRegeln):
    """pause_auto nimmt die Regeln des Tages, nicht die von heute (Mutante regeln.py:126)."""

    def test_pausenregel_ab_einem_datum(self):
        """Ab 01.01.2030 über 6 Stunden 45 Minuten: 6:40 Anwesenheit am 12.03.2030 ergibt 40 Minuten (anteilig), davor nach Werk 30."""
        konfig.aendern({"pausen": [[360, 45]]}, "ab_datum", ab="2030-01-01")
        self.assertEqual(regeln.pause_auto(400, DI), 40)
        self.assertEqual(regeln.pause_auto(400, date(2029, 3, 13)), 30)


class Werktag(MitRegeln):
    """ist_werktag und ganzen_tag_pruefen (Mutanten regeln.py:363, :382, :385)."""

    def test_samstag_und_sonntag_sind_keine_werktage(self):
        """Freitag ist Werktag, Samstag und Sonntag nicht."""
        self.assertTrue(regeln.ist_werktag(FR, set()))
        self.assertFalse(regeln.ist_werktag(SA, set()))
        self.assertFalse(regeln.ist_werktag(SO, set()))

    def test_urlaub_am_samstag_abgelehnt_am_dienstag_erlaubt(self):
        """Urlaub nur an Werktagen: Samstag wird abgelehnt, Dienstag nicht."""
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(SA, "urlaub", 0, set(), [], {})
        regeln.ganzen_tag_pruefen(DI, "urlaub", 0, set(), [], {})

    def test_kind_krank_am_freien_teilzeittag_abgelehnt(self):
        """Kind krank nur an Arbeitstagen laut Abschnitt: Teilzeit Mo–Do, Freitag wird abgelehnt, Dienstag nicht."""
        teilzeit = [Abschnitt(date(2030, 1, 1), date(2030, 12, 31), wochenstunden=32.0, art="teilzeit", arbeitstage="Mo,Di,Mi,Do")]
        with self.assertRaises(konfig.Meldung):
            regeln.ganzen_tag_pruefen(FR, regeln.KIND_KRANK, 0, set(), teilzeit, {})
        regeln.ganzen_tag_pruefen(DI, regeln.KIND_KRANK, 0, set(), teilzeit, {})


class TagessollUndAuffuellung(MitRegeln):
    """tagessoll_min Weg 3 und aufgefuellt_min (Mutanten regeln.py:344, :456, :458)."""

    def test_wochentag_ohne_stunden_im_weg_je_tag_hat_soll_null(self):
        """Stunden je Tag nur Mo und Mi: Dienstag hat Tagessoll 0, Montag 8:00."""
        a = [Abschnitt(date(2030, 1, 1), date(2030, 12, 31), wochenstunden=16.0, art="teilzeit", arbeitstage="", tagesminuten="Mo:480,Mi:480")]
        self.assertEqual(regeln.tagessoll_min(DI, a), 0)
        self.assertEqual(regeln.tagessoll_min(date(2030, 3, 11), a), 480)

    def test_krank_im_dienst_fuellt_bis_zum_tagessoll_auf(self):
        """8:00 Soll, 2:00 HO und 1:00 Büro: 5:00 aufgefüllt; mehr als das Soll gearbeitet: 0."""
        self.assertEqual(regeln.aufgefuellt_min(DI, Tag(DI, ho=120, dst=60, art=regeln.KRANK_IM_DIENST), set(), []), 300)
        self.assertEqual(regeln.aufgefuellt_min(DI, Tag(DI, ho=500, art=regeln.KRANK_IM_DIENST), set(), []), 0)

    def test_auffuellung_am_tag_ab_zaehlt(self):
        """„Erfassung gültig ab“ ist der erste gezählte Tag: an ab selbst wird aufgefüllt, am Tag davor nicht."""
        t = Tag(DI, ho=60, art=regeln.KRANK_IM_DIENST)
        self.assertEqual(regeln.aufgefuellt_min(DI, t, set(), [], ab=DI), 420)
        self.assertEqual(regeln.aufgefuellt_min(DI, t, set(), [], ab=date(2030, 3, 13)), 0)


class QuoteGrenze100(MitRegeln):
    """an_grenze ohne Grenze (Mutanten regeln.py:470)."""

    def test_ohne_grenze_nie_an_der_grenze(self):
        """Grenze 100 (ohne Grenze, nur HO): nie „an der Grenze“ und nie rot, auch bei 100 % HO."""
        self.assertFalse(regeln.an_grenze(480, 480, 100))
        self.assertFalse(regeln.ueber_grenze(480, 480, 100))


class Zaehler(MitRegeln):
    """Zähler von summe (Mutanten regeln.py:513, :528, :531, :534, :535, :538, :566)."""

    def summe(self, tage, stichtag=DI):
        """summe über März 2030 ohne eigene freie Tage und Abschnitte."""
        return regeln.summe(tage, set(), [], date(2030, 3, 1), date(2030, 3, 31), stichtag=stichtag)

    def test_ganzer_tag_ohne_minuten_ist_kein_ho_tag(self):
        """Ein Urlaubstag mit 0 Minuten zählt weder als HO- noch als Büro-Tag."""
        r = self.summe([Tag(DI, art="urlaub")])
        self.assertEqual((r["ho_tage"], r["dst_tage"]), (0, 0))

    def test_jede_art_im_eigenen_zaehler(self):
        """Familientag, Krank mit Attest, Sonderurlaub und Kind krank je einmal, Krank ohne Attest zweimal: je Zähler 1, Krank 3, davon 1 mit Attest."""
        tage = [Tag(date(2030, 3, 4), art="familientag"), Tag(date(2030, 3, 5), art=regeln.KRANK_ATTEST), Tag(date(2030, 3, 6), art="krank"),
                Tag(date(2030, 3, 7), art=regeln.SONDERURLAUB), Tag(date(2030, 3, 8), art=regeln.KIND_KRANK), Tag(date(2030, 3, 11), art="krank")]
        r = self.summe(tage)
        self.assertEqual((r["familientage"], r["krank"], r["krank_attest"], r["sonderurlaub"], r["kind_krank"]), (1, 3, 1, 1, 1))

    def test_geplant_nur_soll_tage_ohne_zeit(self):
        """Ab dem Stichtag zählt das Tagessoll als geplant, außer der Tag hat Zeit oder ist „Krank im Dienst“ (auch ohne Minuten).
        Stichtag Do 28.03.2030: offen sind Do 28. und Fr 29. (Sa 30. und So 31. frei), also 2 × 8:00."""
        stichtag = date(2030, 3, 28)
        leer = self.summe([], stichtag)["geplant_min"]
        self.assertEqual(leer, 2 * 480)
        self.assertEqual(self.summe([Tag(date(2030, 3, 28), art=regeln.KRANK_IM_DIENST)], stichtag)["geplant_min"], 480)
        self.assertEqual(self.summe([Tag(date(2030, 3, 28), ho=60)], stichtag)["geplant_min"], 480)

    def test_ohne_startwerte_kein_krank_start(self):
        """Ohne Startwerte ist krank_start 0."""
        self.assertEqual(self.summe([])["krank_start"], 0)


class AngesparterZuschlag(unittest.TestCase):
    """Zuschlag des angesparten Urlaubs (Mutanten urlaub.py:120, :130)."""

    KONTO = urlaub.Konto(2029, 3, zuschlag=2, zuschlag_ab=date(2030, 4, 1))

    def test_zuschlag_ab_dem_tag_buchbar(self):
        """Vor zuschlag_ab ist nur der Teil ohne Zuschlag buchbar (1 Tag), ab zuschlag_ab alles (3 Tage)."""
        self.assertEqual(urlaub.buchbar([self.KONTO], date(2030, 3, 31), {}), {2029: 1})
        self.assertEqual(urlaub.buchbar([self.KONTO], date(2030, 4, 1), {}), {2029: 3})

    def test_erst_ab_nennt_das_konto_nur_wenn_der_zuschlag_sperrt(self):
        """erst_ab: Ist nur noch der Zuschlag übrig (1 Tag genommen), nennt es vor zuschlag_ab das Konto, ab zuschlag_ab nicht mehr;
        ohne Zuschlag oder ohne Rest nie."""
        self.assertEqual(urlaub.erst_ab([self.KONTO], date(2030, 3, 31), {2029: 1}), self.KONTO)
        self.assertIsNone(urlaub.erst_ab([self.KONTO], date(2030, 4, 1), {2029: 1}))
        self.assertIsNone(urlaub.erst_ab([urlaub.Konto(2029, 3)], date(2030, 3, 31), {2029: 1}))
        self.assertIsNone(urlaub.erst_ab([self.KONTO], date(2030, 3, 31), {2029: 3}))
        genau_ein_tag = urlaub.Konto(2029, 2, zuschlag=1, zuschlag_ab=date(2030, 4, 1))
        self.assertEqual(urlaub.erst_ab([genau_ein_tag], date(2030, 3, 31), {2029: 1}), genau_ein_tag)


class Freizeitkonto(MitRegeln):
    """woche.freizeit_tag (Mutanten woche.py:44 bis :49)."""

    def test_freizeit_tag(self):
        """Ohne Eintrag 0; Arbeit am Samstag zählt HO plus Büro; Freizeitausgleich am Dienstag kostet das Tagessoll; sonst 0."""
        self.assertEqual(woche.freizeit_tag(SA, None, set(), []), 0)
        self.assertEqual(woche.freizeit_tag(SA, Tag(SA, ho=90, dst=30), set(), []), 120)
        self.assertEqual(woche.freizeit_tag(DI, Tag(DI, art="freizeit"), set(), []), -480)
        self.assertEqual(woche.freizeit_tag(DI, Tag(DI, ho=60), set(), []), 0)

    def test_freizeitausgleich_nur_an_soll_tagen(self):
        """Fund K3: Wird der Tag nachträglich durch einen Teilzeit- oder Elternzeit-Abschnitt frei, kostet ein Freizeitausgleich dort nichts
        (der Monatsnachweis zählt ihn auch nicht); an einem Arbeitstag des Abschnitts kostet er dessen Tagessoll."""
        mo = date(2030, 3, 11)
        teilzeit = [Abschnitt(mo, FR, 16.0, "teilzeit", "Mo,Mi")]
        elternzeit = [Abschnitt(mo, FR, 0.0, "elternzeit", "")]
        self.assertEqual(woche.freizeit_tag(DI, Tag(DI, art="freizeit"), set(), teilzeit), 0)
        self.assertEqual(woche.freizeit_tag(DI, Tag(DI, art="freizeit"), set(), elternzeit), 0)
        self.assertEqual(woche.freizeit_tag(mo, Tag(mo, art="freizeit"), set(), teilzeit), -480)


class Kappungstage(MitRegeln):
    """woche.kappungstage (Mutanten woche.py:124)."""

    def stichtage(self, modus, ab_jahr, bis):
        """Kappungstage 2027 bis „bis“ mit Kappung modus und erster Kappung im Jahr ab_jahr."""
        konfig.setzen({"gleitzeit_kappung": modus, "kappung_ab_jahr": ab_jahr})
        return woche.kappungstage(date(2027, 1, 1), bis)

    def test_nur_im_zeitraum_nur_wenn_an_nur_ab_dem_jahr(self):
        """Stichtag 30.09.: im Zeitraum bis 30.09.2027 dabei, bis 29.09. nicht; mit Kappung aus oder erster Kappung 2030 nie."""
        self.assertEqual(self.stichtage("an", 2020, date(2027, 9, 30)), [date(2027, 9, 30)])
        self.assertEqual(self.stichtage("an", 2020, date(2027, 9, 29)), [])
        self.assertEqual(self.stichtage("aus", 2020, date(2027, 12, 31)), [])
        self.assertEqual(self.stichtage("an", 2030, date(2027, 12, 31)), [])


if __name__ == "__main__":
    unittest.main()
