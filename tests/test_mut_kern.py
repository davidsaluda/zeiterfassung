# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Mutationstest des Rechenkerns (Härtetest 22.11.2026, werkzeuge/pruefen/mutation.py): Tests für Mutanten, die die Tests des Rechenkerns
überlebt haben und eine Zählregel betreffen. Je Test steht die Kennung der Mutante (Datei:Zeile:Spalte:Art, Stand 3ef84fe) im Docstring.
Kalender März 2027: Mo 01., Di 02., Mi 03., Do 04., Fr 05., Mo 08."""
import unittest
from datetime import date

from daten import konfig
from kern import bericht, regeln, urlaub, woche, zutun
from kern.regeln import Abschnitt, Tag, an_grenze, ist_soll_tag, limit_bisher, summe, tageszeit_gueltig, ueber_grenze, zeitraeume_bilden

from tests.vorlage import frisch

LEER = frozenset()
MO, DI, MI, DO, FR, SA, SO, MO2 = (date(2027, 3, t) for t in (1, 2, 3, 4, 5, 6, 7, 8))
TEILZEIT_MO_MI = [Abschnitt(date(2027, 1, 1), date(2027, 12, 31), 24.0, "teilzeit", "Mo,Di,Mi")]


class MitRegelnAbWerk(unittest.TestCase):
    """Regeln ab Werk, auch nach dem Test."""

    def setUp(self):
        """Regeln zurücksetzen und nach dem Test wieder."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)


class SollTage(MitRegelnAbWerk):
    """Zählregel Arbeitstage ohne und mit Abschnitt (R4)."""

    def test_arbeitstage_der_regeln_ohne_abschnitt(self):
        """regeln.py:226:51:und_oder: Ohne Abschnitt zählt nur ein Wochentag aus „arbeitstage“ der Regeln, nicht jeder Werktag."""
        konfig.setzen({"arbeitstage": "Mo,Di,Mi,Do"})
        self.assertEqual([ist_soll_tag(d, LEER, []) for d in (DO, FR)], [True, False])

    def test_abschnitt_mit_einer_stunde(self):
        """regeln.py:227:29:konstante_plus: Ein Abschnitt mit 1 Stunde je Woche hat Soll-Tage (über 0, nicht über 1)."""
        eine_stunde = [Abschnitt(date(2027, 3, 1), date(2027, 3, 31), 1.0, "teilzeit", "Mo")]
        self.assertEqual([ist_soll_tag(d, LEER, eine_stunde) for d in (MO, DI)], [True, False])


class GanzeTageOhneMinuten(unittest.TestCase):
    """Zählregel R5: Sonderurlaub und Kind krank sind ganze Tage ohne Minuten, auch in Sync und Sicherung (tageszeit_gueltig)."""

    def test_gleich_viel_ho_und_buero_ist_auch_minuten(self):
        """regeln.py:91:41:rechnen: 60 Minuten HO und 60 Minuten Büro an einem Tag Sonderurlaub sind ungültig (Summe, nicht Differenz)."""
        self.assertFalse(tageszeit_gueltig(60, 60, regeln.SONDERURLAUB))
        self.assertTrue(tageszeit_gueltig(0, 0, regeln.SONDERURLAUB))


class Jahreslimit(MitRegelnAbWerk):
    """Zählregel Jahreslimit: Kind krank nach Arbeitstagen laut Abschnitt, Gleittage nach Werktagen."""

    def test_kind_krank_nur_an_arbeitstagen_gleittag_an_werktagen(self):
        """regeln.py:301:11:vergleich: Teilzeit Mo–Mi. Kind krank am Do (kein Arbeitstag) zählt nicht, ein Gleittag am Do (Werktag) zählt."""
        arten = {MO: regeln.KIND_KRANK, DO: regeln.KIND_KRANK}
        self.assertEqual(limit_bisher(MO2, regeln.KIND_KRANK, arten, LEER, TEILZEIT_MO_MI), 1)
        self.assertEqual(limit_bisher(MO2, "gleittag", {DO: "gleittag"}, LEER, TEILZEIT_MO_MI), 1)


class QuoteGrenze(MitRegelnAbWerk):
    """Zählregel Quote: genau auf der Grenze erlaubt, minutengenau, auch bei einer Grenze knapp unter 100 % und bei 1 Minute."""

    def test_genau_auf_99_prozent(self):
        """regeln.py:371:36:konstante_minus: Grenze 99 %, 99 von 100 Minuten HO liegt genau auf der Grenze, nicht darüber."""
        self.assertTrue(an_grenze(99, 100, 99))
        self.assertFalse(ueber_grenze(99, 100, 99))
        self.assertTrue(ueber_grenze(100, 100, 99))

    def test_quote_bei_einer_minute(self):
        """regeln.py:448:44:konstante_plus: 1 Minute HO ergibt die Quote 100 %, nicht „keine Quote“."""
        self.assertEqual(summe([Tag(MO, ho=1)], LEER, [], MO, MO)["quote"], 1.0)


class Geplant(MitRegelnAbWerk):
    """Noch geplante Arbeitszeit: Soll-Tage ab dem Stichtag ohne Zeiteintrag."""

    def test_tag_nur_mit_homeoffice_ist_nicht_geplant(self):
        """regeln.py:439:54:und_oder: Ein Tag mit HO und ohne Büro ist schon gearbeitet; geplant bleiben die anderen vier Tage zu je 8 Stunden."""
        r = summe([Tag(DI, ho=240)], LEER, [], MO, FR, stichtag=MO)
        self.assertEqual(r["geplant_min"], 4 * 480)


class AngesparterUrlaub(unittest.TestCase):
    """Zählregel angesparter Urlaub: nutzbar im Herkunftsjahr und drei Folgejahren, bis 31.12. des dritten Folgejahres."""

    def test_verfaellt_am_ende_des_dritten_folgejahres(self):
        """urlaub.py:50:11:return_none, :50:25:rechnen, :50:41 und :50:45 (Konstanten ±1): Konto 2024 gilt bis 31.12.2027, wie angespart_verfuegbar."""
        self.assertEqual(urlaub.verfaellt_am(2024), date(2027, 12, 31))
        konten = [urlaub.Konto(2024, 5)]
        self.assertEqual([bool(urlaub.angespart_verfuegbar(konten, j, {})) for j in (2027, 2028)], [True, False])


class Krankheitsphasen(unittest.TestCase):
    """zeitraeume_bilden: ein Tag dazwischen, der unterbricht, trennt zwei Zeiträume."""

    def test_ein_tag_dazwischen_trennt(self):
        """regeln.py:388:105:konstante_plus und regeln.py:388:128:konstante_plus: Mo und Mi, Di unterbricht: zwei Zeiträume; ohne Unterbrechung einer."""
        self.assertEqual(zeitraeume_bilden([MO, MI], lambda d: d == DI), [[MO], [MI]])
        self.assertEqual(zeitraeume_bilden([MO, MI], lambda d: False), [[MO, MI]])


class Konten(MitRegelnAbWerk):
    """Zählregeln Gleitzeit- und Freizeitkonto: Stand setzen, Startwerte vorbelegen und löschen (R6)."""

    def setUp(self):
        """Datenbank mit 4 Stunden Arbeit am Samstag (Freizeitkonto +4:00)."""
        super().setUp()
        self.db = frisch()
        self.db.tag_setzen(SA, 240, 0, "", "")

    def test_freizeitstand_setzen(self):
        """woche.py:129:47:rechnen: Stand 0:00 am Sonntag setzen ergibt am Sonntag genau 0:00."""
        woche.freizeit_stand_setzen(self.db, 0, SO)
        self.assertEqual(woche.freizeit_konto(self.db, SO), 0)

    def test_konten_ohne_startwerte_freizeit(self):
        """woche.py:136:61:rechnen: Ohne Startwerte ist der Startstand, der den heutigen Stand hält, 0 (Konto minus Summe der Tage)."""
        self.assertEqual(woche.konten_ohne_startwerte(self.db, SO)["freizeit_start_min"], 0)

    def test_konten_am_vortag(self):
        """woche.py:152:33:konstante_plus: Vorbelegung für ab = Mi zeigt den Stand am Ende von Di (zwei Tage mit je +1:00), nicht von Mo."""
        self.db.tag_setzen(MO, 540, 0, "", "")
        self.db.tag_setzen(DI, 540, 0, "", "")
        self.assertEqual(woche.konten_am_vortag(self.db, MI)["gleitzeit_min"], woche.konto(self.db, DI))
        self.assertEqual(woche.konto(self.db, DI), 120)

    def test_stand_am_tag_von_ab(self):
        """woche.py:105:20:vergleich: Am Tag „ab“ selbst lässt sich der Stand setzen, erst davor nicht."""
        self.db.startwerte_setzen({**{f: 0 for f in konfig.STARTWERTE_NAMEN}, "ab": MI.isoformat()}, sichern=False)
        woche.stand_setzen(self.db, 60, MI)
        self.assertEqual(woche.konto(self.db, MI), 60)
        with self.assertRaises(konfig.KonfigFehler):
            woche.stand_setzen(self.db, 60, DI)


class GleitzeitVerlauf(MitRegelnAbWerk):
    """Verlauf des Gleitzeitkontos: Sonntage ab dem Beginn und der letzte Tag."""

    def test_beginn_ist_heute(self):
        """woche.py:171:32:vergleich: Beginn und heute am selben Tag ergeben einen Punkt, keinen leeren Verlauf."""
        db = frisch()
        db.tag_setzen(MO, 480, 0, "", "")
        self.assertEqual([p["datum"] for p in woche.verlauf(db, 2027, heute=MO)], ["2027-03-01"])

    def test_neujahr_am_sonntag(self):
        """woche.py:170:39:konstante_plus: Beginn 2022, 01.01.2023 ist ein Sonntag und der erste Punkt des Jahres 2023."""
        db = frisch()
        db.tag_setzen(date(2022, 12, 30), 480, 0, "", "")
        self.assertEqual([p["datum"] for p in woche.verlauf(db, 2023, heute=date(2023, 1, 1))], ["2023-01-01"])


class Umrechnung(MitRegelnAbWerk):
    """Übliches Tagessoll (tag_min) und Rest-Tage der Prognose."""

    def test_tagessoll_eines_tages_und_der_haeufigste_wert(self):
        """bericht.py:165:119:rechnen, :165:121 (Konstanten ±1): Teilzeit 6 Stunden am Di und Mi. Ein Tag allein zählt (6:00 am Di);
        Mo und Di zusammen sind ein Gleichstand, es gilt der erste (8:00), der Mi außerhalb zählt nicht mit."""
        teilzeit = [Abschnitt(DI, MI, 30.0, "teilzeit")]
        self.assertEqual(bericht.tag_min({}, DI, DI, LEER, teilzeit), 360)
        self.assertEqual(bericht.tag_min({}, MO, DI, LEER, teilzeit), 480)

    def test_rest_tage_ohne_tag_mit_homeoffice(self):
        """bericht.py:212:138:und_oder: Ein Tag nur mit HO ist schon gearbeitet; Rest-Tage der Woche sind Mo, Mi, Do, Fr."""
        wochen = bericht._rest_wochen([Tag(DI, ho=240)], LEER, [], MO, FR, MO)
        self.assertEqual([len(w.rest) for w in wochen], [4])


class UrlaubsStand(MitRegelnAbWerk):
    """Zählregeln Urlaub, Gleittage, Familientage, angesparter Urlaub im Stand des Jahres (bericht.urlaub_stand) und die Jahresprognose."""

    def test_rest_null_bei_grenze_null_und_ohne_startwerte(self):
        """bericht.py:399:105, :401:37 (Rest höchstens bis 0), :404:95 und :404:143 (Startwerte ohne ab): Grenzen 0 ergeben Rest 0, ohne Startwerte
        sind Start-Gleittage und Start-Kind-krank 0."""
        konfig.setzen({"gleittage_max": 0, "familientage_max": 0})
        u = bericht.urlaub_stand(frisch(), 2027)
        self.assertEqual((u["gleittage_rest"], u["familientage_rest"], u["gleittage_start"], u["kind_krank_start"]), (0, 0, 0, 0))

    def test_konto_ohne_genommene_tage(self):
        """bericht.py:387:91:konstante_plus: Ein angespartes Konto, von dem nichts genommen ist, zeigt genommen 0 und den vollen Rest."""
        db = frisch()
        db.konto_setzen(2026, 5)
        self.assertEqual([(k["genommen"], k["rest"]) for k in bericht.urlaub_stand(db, 2027)["konten"]], [(0, 5)])

    def test_jahresprognose_vom_ersten_bis_zum_letzten_tag(self):
        """bericht.py:295:92, :295:95 und :295:111: Die Jahresprognose zählt 01.01. und 31.12. mit (je 1 Stunde, dazu 8 Stunden geplant am 30.12.)."""
        db = frisch()
        db.tag_setzen(date(2027, 1, 1), 60, 0, "", "")
        db.tag_setzen(date(2027, 12, 31), 0, 60, "", "")
        self.assertEqual(bericht.prognose(db, 2027, heute=date(2027, 12, 30))["gesamt"], "10:00")


class Krankphase(unittest.TestCase):
    """Zählregel Attest: ohne Attest bis zu 3 Kranktage in Folge, ab dem 4. Tag „Attest fehlt“, solange die Phase läuft."""

    @staticmethod
    def eintraege(*tage):
        """Einträge der Krank-Liste, wie bericht.krank sie baut, ohne Attest."""
        return [{"zaehlt": True, "attest": "", "art": regeln.ARTEN["krank"], "notiz": "", "iso": d.isoformat(), "datum": f"{d:%d.%m.%Y}", "wt": "Mo"}
                for d in tage]

    def test_attest_ab_dem_vierten_tag(self):
        """bericht.py:459:34:vergleich und :459:52 (Konstanten ±1): drei Tage „ohne“, vier Tage „fehlt“."""
        self.assertEqual(bericht._krank_phase(self.eintraege(MO, DI, MI))["status"], "ohne")
        self.assertEqual(bericht._krank_phase(self.eintraege(MO, DI, MI, DO))["status"], "fehlt")

    def test_phase_laeuft_bis_heute(self):
        """bericht.py:447:31:rechnen, :447:67 und :447:91 (Konstanten): Letzter Krank-Tag Mo, heute Mi. Ein trennender Tag am Di beendet die Phase,
        einer am So davor oder am Do danach nicht."""
        self.assertFalse(bericht._laeuft_noch(MO, MI, lambda d: d == DI))
        self.assertTrue(bericht._laeuft_noch(MO, MI, lambda d: d in (date(2027, 2, 28), DO)))
        self.assertTrue(bericht._laeuft_noch(MO, DI, lambda d: d == MI))


class ZeitraeumeUeberDenJahreswechsel(MitRegelnAbWerk):
    """Krank- und Elternzeit-Zeiträume der Homeoffice-Übersicht über die Jahresgrenze: geladen werden Vorjahr und Folgejahr, gekappt aufs Jahr.
    31.12. (Silvester frei) und 01.01. trennen nicht; Kalender: 28.–30.12.2026 Mo–Mi, 04.01.2027 Mo, 30.12.2027 Do, 03.01.2028 Mo."""

    def db_mit(self, art, *tage):
        """Wegwerf-Datenbank mit ganzen Tagen der Art."""
        db = frisch()
        for d in tage:
            db.tag_setzen(d, 0, 0, art, "")
        return db

    def flaggen(self, db, schluessel, j=2027):
        """(ab_vorjahr, ins_folgejahr, Tage im Jahr) je Zeitraum des Jahres j."""
        return [(z["ab_vorjahr"], z["ins_folgejahr"], z["tage"]) for z in bericht._zeitraeume(db, j)[schluessel]]

    def test_krank_aus_dem_vorjahr_und_ins_folgejahr(self):
        """bericht.py:493 (Nachbarjahre laden, alle Konstanten und Rechenzeichen) und :520:38: Krank 30.12.2026 bis 04.01.2027 beginnt im Vorjahr,
        30.12.2027 bis 03.01.2028 geht ins Folgejahr."""
        db = self.db_mit("krank", date(2026, 12, 30), date(2027, 1, 4), date(2027, 12, 30), date(2028, 1, 3))
        self.assertEqual(self.flaggen(db, "krank_zeitraeume"), [(True, False, 1), (False, True, 1)])

    def test_elternzeit_aus_dem_vorjahr_und_ins_folgejahr(self):
        """bericht.py:498:48 (Vorjahr) und :498:84 (Folgejahr): Elternzeit-Tage über beide Jahresgrenzen."""
        db = self.db_mit(regeln.ELTERNZEIT, date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30), date(2027, 1, 4), date(2027, 1, 5),
                         date(2027, 12, 30), date(2028, 1, 3))
        self.assertEqual(self.flaggen(db, "elternzeit_zeitraeume"), [(True, False, 2), (False, True, 1)])

    def test_zeitraum_im_jahr_ohne_hinweis(self):
        """bericht.py:520:30:vergleich: Ein Zeitraum ganz im Jahr beginnt nicht im Vorjahr."""
        self.assertEqual(self.flaggen(self.db_mit("krank", MO, DI), "krank_zeitraeume"), [(False, False, 2)])


class AttestImZeitraum(unittest.TestCase):
    """Attest-Text eines Krank-Zeitraums (Homeoffice-Übersicht, Exporte): mit, teilweise oder ohne; Attest über die Art oder das Abgabedatum."""

    def test_mit_teilweise_ohne(self):
        """bericht.py:532:40, :532:63, :534:29 und :534:42: Mo „krank mit Attest“, Di „krank“ mit Abgabedatum, Mi „krank“ ohne."""
        im = {MO: Tag(MO, art=regeln.KRANK_ATTEST), DI: Tag(DI, art="krank", attest=DI.isoformat()), MI: Tag(MI, art="krank")}
        self.assertEqual(bericht._attest(im, [MO, DI])["attest_text"], bericht.ATTEST_MIT)
        self.assertEqual(bericht._attest(im, [MO, MI])["attest_text"], bericht.ATTEST_TEILWEISE.format(mit=1, alle=2))
        self.assertEqual(bericht._attest(im, [MI])["attest_text"], bericht.ATTEST_OHNE)


class Wochenansicht(MitRegelnAbWerk):
    """Saldo der Woche (Gleitzeit) und Konto am Anfang der Woche, in einer vergangenen Woche (das Soll zählt nur bis heute): KW 10/2026 = 02.–08.03."""

    def test_saldo_und_konto_am_anfang(self):
        """bericht.py:655:45:rechnen und :656:149, :656:166:konstante_minus: Fr 27.02. 9:00 (+1:00), Mo 02.03. 9:00, sonst nichts.
        Saldo der Woche 9:00 − 40:00; Konto am Anfang ist der Stand am So davor (+1:00), nicht der vom Mo (+2:00)."""
        db = frisch()
        db.tag_setzen(date(2026, 2, 27), 540, 0, "", "")
        db.tag_setzen(date(2026, 3, 2), 540, 0, "", "")
        w = bericht.woche(db, 2026, 10)
        self.assertEqual((w["saldo_min"], w["saldo"]), (540 - 5 * 480, woche.fmt_saldo(540 - 5 * 480)))
        self.assertEqual(w["konto_anfang"], woche.fmt_saldo(60))
        self.assertEqual(woche.konto(db, date(2026, 3, 2)), 120)


class StartwerteAmHeutigenTag(MitRegelnAbWerk):
    """Zählregel R6: „Erfassung gültig ab“ darf heute sein, nicht später."""

    def test_ab_heute_erlaubt_morgen_nicht(self):
        """bericht.py:684:14:vergleich."""
        db = frisch()
        self.assertEqual(bericht.startwerte_stand(db, ab=MI, heute=MI)["ab"], MI.isoformat())
        with self.assertRaises(konfig.KonfigFehler):
            bericht.startwerte_stand(db, ab=DO, heute=MI)


class UhrzeitenUmMitternacht(MitRegelnAbWerk):
    """Ist-Zeit aus Kommen, Gehen und Pause (regeln.arbeitszeit): Grenzen um Mitternacht, Gehen bis 48:00, Pause bis 10 Stunden."""

    def test_kommen_von_mitternacht_bis_2359(self):
        """regeln.py:97:95, :97:97, :97:107 und :97:109: Kommen 00:00 und 23:59 gehen, 24:00 nicht."""
        self.assertEqual(regeln.arbeitszeit(0, 480, 0), (0, 480))
        self.assertEqual(regeln.arbeitszeit(1439, 1500, 0), (0, 61))
        with self.assertRaises(konfig.Meldung):
            regeln.arbeitszeit(1440, 1500, 0)

    def test_gehen_bis_48_uhr(self):
        """regeln.py:99:26, :71:16 und :71:20: Gehen genau 48:00 (2 Uhr am übernächsten Tag nach Mitternacht gezählt) geht, eine Minute mehr nicht."""
        self.assertEqual(regeln.arbeitszeit(0, 2880, 600), (600, 2280))
        with self.assertRaises(konfig.Meldung):
            regeln.arbeitszeit(0, 2881, 600)

    def test_pause_grenzen(self):
        """regeln.py:103:30, :103:67, :105:9 und :69:21: Pause genau 10 Stunden und Pause gleich der Spanne gehen; 10:01 und True nicht."""
        self.assertEqual(regeln.arbeitszeit(0, 1200, 600), (600, 600))
        self.assertEqual(regeln.arbeitszeit(0, 30, 30), (30, 0))
        for pause in (601, True):
            with self.assertRaises(konfig.Meldung):
                regeln.arbeitszeit(0, 1200, pause)


# ---------------------------------------------------------------- Mutationsprobe 23.11.2026 (neue Rechenteile, Stand 24a0c1c)
KEINER, EIGEN, SCHWER = konfig.ZUSATZ_KEINER, konfig.ZUSATZ_EIGEN, konfig.ZUSATZ_SCHWER


class ZusatzurlaubMonateUndWoche(MitRegelnAbWerk):
    """Zusatzurlaub nach § 208 SGB IX (urlaub._schwer_monate): voller Monat heißt erster und letzter Tag; die größte Woche im Monat zählt."""

    def test_beginn_am_zweiten_ist_kein_voller_monat(self):
        """urlaub.py:63:30: Beginn Di 02.03.2027, März nicht voll; April bis Dezember 9 Monate → 25 · 9 / 60 = 3,75 → 4."""
        konfig.aendern({"zusatzurlaub_art": SCHWER}, "ab_datum", "2027-03-02")
        self.assertEqual(urlaub.zusatzurlaub(2027, []), 4)

    def test_letzter_tag_im_monat_zaehlt_fuer_die_woche(self):
        """urlaub.py:65:69, :65:79, :65:88, :65:90 und :66:21: Teilzeit Mo–Mi bis 30.12.2027, am Fr 31.12. wieder 5 Tage; die größere Woche
        des Dezembers zählt → 5 (ohne den letzten Tag nur 3)."""
        konfig.aendern({"zusatzurlaub_art": SCHWER}, "rueckwirkend")
        teilzeit = [Abschnitt(date(2027, 1, 1), date(2027, 12, 30), 24.0, "teilzeit", "Mo,Di,Mi")]
        self.assertEqual(urlaub.zusatzurlaub(2027, teilzeit), 5)


class ZusatzurlaubEigenerWert(MitRegelnAbWerk):
    """Eigener Zusatzurlaub (urlaub._eigen_tage): Wert am 01.01. oder einer Version im Jahr, der höchste zählt."""

    def test_wert_am_01_01_zaehlt(self):
        """urlaub.py:73:23 und :73:26: eigen 3 bis 01.01.2027, ab Sa 02.01. keiner → 3 (der 01.01. zählt, nicht der 02.01. oder 01.02.)."""
        konfig.aendern({"zusatzurlaub_art": EIGEN, "zusatzurlaub_tage": 3}, "rueckwirkend")
        konfig.aendern({"zusatzurlaub_art": KEINER}, "ab_datum", "2027-01-02")
        self.assertEqual(urlaub.zusatzurlaub(2027, []), 3)

    def test_hoechster_wert_im_jahr(self):
        """urlaub.py:74:11: eigen 3 ab Jahresbeginn, 7 ab 01.06.2027 → 7 für das ganze Jahr."""
        konfig.aendern({"zusatzurlaub_art": EIGEN, "zusatzurlaub_tage": 3}, "rueckwirkend")
        konfig.aendern({"zusatzurlaub_art": EIGEN, "zusatzurlaub_tage": 7}, "ab_datum", "2027-06-01")
        self.assertEqual(urlaub.zusatzurlaub(2027, []), 7)


class ZusatzImUebertrag(MitRegelnAbWerk):
    """bericht.zusatz_im_uebertrag: Anspruch und Zusatzurlaub stammen aus dem Herkunftsjahr j − 1."""

    def test_anspruch_und_zusatz_des_vorjahres(self):
        """bericht.py:381:62, :381:64 und :381:99, :381:101 (je −1 → +1, 0, 2): nur 2026 Schwerbehinderung (5 Tage) und Anspruch 28;
        Übertrag 33 ins Jahr 2027 → min(5, 33 − 28) = 5 (mit Anspruch 30 oder ohne Zusatz anderer Jahre weniger)."""
        konfig.aendern({"zusatzurlaub_art": SCHWER}, "ab_datum", "2026-01-01")
        konfig.aendern({"zusatzurlaub_art": KEINER}, "ab_datum", "2027-01-01")
        db = frisch()
        db.jahr_setzen(2026, 28, [])
        self.assertEqual(bericht.zusatz_im_uebertrag(db, 2027, 33), 5)


class DienstverhaeltnisAm0101(MitRegelnAbWerk):
    """Resturlaub-Frist: es gilt das Dienstverhältnis am 01.01. des Urlaubsjahres; die Frist gibt es für Überträge ab Herkunft 2025."""

    def test_behalten_nach_dienst_am_01_01(self):
        """bericht.py:390:11, :390:31 und :390:34: 01.01.2027 Angestellte, ab 02.01. Beamte Bayern → „Resturlaub behalten“ möglich."""
        konfig.aendern({"dienstverhaeltnis": "beamte_by"}, "ab_datum", "2027-01-02")
        self.assertTrue(bericht._behalten_moeglich(2027))

    def test_behalten_erst_fuer_herkunft_2025(self):
        """bericht.py:395:13, :395:15 und :395:17: Übertrag 2025 → 2026 hat die Wahl, 2024 → 2025 nicht."""
        self.assertEqual((bericht._behalten_moeglich(2025), bericht._behalten_moeglich(2026)), (False, True))

    def test_frist_nach_dienst_am_01_01(self):
        """bericht.py:405:28 und :405:31: 01.01.2027 Beamte Bayern, ab 02.01. Angestellte → Frist 30.06.2027, Verfall sicher."""
        konfig.aendern({"dienstverhaeltnis": "beamte_by"}, "rueckwirkend")
        konfig.aendern({"dienstverhaeltnis": "angestellt"}, "ab_datum", "2027-01-02")
        f, _, sicher = bericht._frist_regel(frisch(), 2027)
        self.assertEqual((f, sicher), (date(2027, 6, 30), True))

    def test_urlaub_im_januar_zaehlt_vor_der_frist(self):
        """bericht.py:429:56: Urlaub Mo 04.01.2027 verbraucht den Übertrag 5 vor der Frist 31.03. → offen 4."""
        db = frisch()
        db.tag_setzen(date(2027, 1, 4), 0, 0, "urlaub", "")
        self.assertEqual(bericht._frist(db, 2027, 5.0)["offen"], 4.0)

def ho_werktage(db, von: date, bis: date, minuten: int = 480) -> None:
    """HO an jedem Werktag (Mo–Fr) von „von“ bis „bis“, ab Werk 8:00 (Saldo 0 an Soll-Tagen)."""
    for n in range((bis - von).days + 1):
        d = date.fromordinal(von.toordinal() + n)
        if d.weekday() < 5:
            db.tag_setzen(d, minuten, 0, "", "")


class KappungHinweisUndJahr(MitRegelnAbWerk):
    """Kappung der Gleitzeit: Hinweis „gekappt am …“ bis 364 Tage nach dem Stichtag, die letzte Kappung zählt; kappung_jahr mit Stichtag."""

    def test_hinweis_endet_nach_365_tagen(self):
        """bericht.py:847:97: Kappung 30.09.2027 (Plus 51:00); Hinweis am 28.09.2028 (364 Tage) noch da, am 29.09.2028 (365) nicht mehr."""
        konfig.setzen({"gleitzeit_kappung": "an"})
        db = frisch()
        ho_werktage(db, date(2027, 9, 27), date(2027, 9, 30))
        db.startkonto_setzen("gleitzeit", 3060)
        self.assertIsNotNone(bericht.kappung_hinweis(db, date(2028, 9, 28)))
        self.assertIsNone(bericht.kappung_hinweis(db, date(2028, 9, 29)))

    def test_hinweis_nennt_die_letzte_kappung(self):
        """bericht.py:850:12: Stichtag 30.09., ab 2028 31.03.: Kappungen 30.09.2027 (5000 → 2000 verfallen) und 31.03.2028 (+2:00 an einem
        Tag → 120 verfallen); am 01.04.2028 nennt der Hinweis den 31.03.2028."""
        konfig.setzen({"gleitzeit_kappung": "an"})
        konfig.aendern({"kappung_stichtag": "03-31"}, "ab_datum", "2028-01-01")
        db = frisch()
        ho_werktage(db, date(2027, 9, 27), date(2028, 3, 31))
        db.tag_setzen(date(2028, 3, 1), 600, 0, "", "")
        db.startkonto_setzen("gleitzeit", 5000)
        self.assertEqual(bericht.kappung_hinweis(db, date(2028, 4, 1))["datum"], "2028-03-31")

    def test_stichtag_01_01_zaehlt_im_jahr(self):
        """bericht.py:857:38 und :857:41: Stichtag 01.01. → kappung_jahr 2028 ist an, Stichtag 01.01.2028."""
        konfig.setzen({"gleitzeit_kappung": "an", "kappung_stichtag": "01-01"})
        k = bericht.kappung_jahr(frisch(), 2028)
        self.assertEqual((k["an"], k["stichtag"]), (True, "2028-01-01"))

    def test_zwei_stichtage_im_jahr_der_letzte_zaehlt(self):
        """bericht.py:858:21: Stichtag 30.06., ab 01.07.2028 31.12. → zwei Kappungen 2028, kappung_jahr nennt den 31.12.2028."""
        konfig.setzen({"gleitzeit_kappung": "an", "kappung_stichtag": "06-30"})
        konfig.aendern({"kappung_stichtag": "12-31"}, "ab_datum", "2028-07-01")
        self.assertEqual(bericht.kappung_jahr(frisch(), 2028)["stichtag"], "2028-12-31")

class ResturlaubFristAmJahresrand(MitRegelnAbWerk):
    """Zu tun (zutun._resturlaub): eine eigene Frist am 01.01. des Folgejahres meldet sich genau FRIST_WARNEN_TAGE (42) Tage vorher."""

    def test_frist_01_01_meldet_sich_42_tage_vorher(self):
        """zutun.py:301:32 und :301:49: Eigene Frist 01.01., Rest 2027 = 29; am 20.11.2027 (42 Tage vor dem 01.01.2028) Eintrag, am 19.11. noch nicht."""
        konfig.setzen({"dienstverhaeltnis": "eigen", "resturlaub_frist": "01-01"})
        db = frisch()
        db.tag_setzen(date(2027, 6, 1), 0, 0, "urlaub", "")
        kennungen = [[e["id"] for e in zutun._resturlaub(db, h)] for h in (date(2027, 11, 19), date(2027, 11, 20))]
        self.assertEqual(kennungen, [[], ["resturlaub-frist-2027"]])

    def test_hinweise_beider_jahre_aelteres_zuerst(self):
        """zutun.py:300:21: Frist 31.12., ab 2027 05.01.; am 10.01.2027 stehen die Hinweise zu 2025 und 2026 (beide „info“) in dieser Reihenfolge."""
        konfig.setzen({"dienstverhaeltnis": "eigen", "resturlaub_frist": "12-31"})
        konfig.aendern({"resturlaub_frist": "01-05"}, "ab_datum", "2027-01-01")
        db = frisch()
        db.tag_setzen(date(2025, 7, 1), 0, 0, "urlaub", "")
        self.assertEqual([e["id"] for e in zutun._resturlaub(db, date(2027, 1, 10))], ["resturlaub-2025", "resturlaub-2026"])

class AnsparenOhneRest(MitRegelnAbWerk):
    """Jahreswechsel-Karte, Schritt „ansparen“ (zutun._ansparen_erledigt): erledigt erst, wenn kein Rest mehr da ist (ein halber Tag zählt)."""

    def test_halber_tag_ist_noch_offen(self):
        """zutun.py:483:20: Rest 0 erledigt, Rest 0,5 nicht (ohne Merker, Konto, Übertrag von Hand)."""
        db, heute = frisch(), date(2027, 1, 10)
        self.assertEqual((zutun._ansparen_erledigt(db, heute, 0, set()), zutun._ansparen_erledigt(db, heute, 0.5, set())), (True, False))


if __name__ == "__main__":
    unittest.main()
