# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026 (Team AMPEL): zweite Quote-Ampel für das Jahr (P23), Ampeln über ihren Ringen (P2), Jahreswarnung weg, Titel „Jahr …“
und „Jahr … – Ist“ (P11/P12). Jahres-Ampel = Büro-Zeit, die bis 31.12. noch nötig ist, damit die Jahresquote die Grenze einhält (gleiche Zählregel
wie die Monats-Ampel: regeln.buero_noetig und regeln.quote_ampel über summe vom 1.1. bzw. „ab“ bis 31.12., Stichtag heute, laufende Uhr zählt).
Jeder Erwartungswert ist von Hand gerechnet (Standardregeln: Bayern, Mo–Fr, 40 h, Grenze 80 %)."""
import json
import os
import re
import sys
import unittest
from datetime import date, datetime

from daten import konfig
from daten import stempel
from kern import bericht
from kern import regeln
from kern.regeln import Abschnitt

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_uebersicht_anordnen import MIT_NODE, STANDARD_REIHE, node  # noqa: E402
from tests.vorlage import standard_db as _db  # noqa: E402

TAG = 480                                                  # Tagessoll bei 40 Stunden an 5 Tagen
MONAT_FELDER = {"stufe", "noetig", "noetig_min", "geplant", "geplant_min", "quote", "jetzt_rot", "grenze", "laeuft"}   # wie bisher (Golden Master)
JAHR_FELDER = MONAT_FELDER - {"laeuft"}


def _tage(db, jahr, monat, tage, ho=TAG, dst=0, art=""):
    """Trägt an den Tagen „tage“ des Monats je ho und dst Minuten ein."""
    for t in tage:
        db.tag_setzen(date(jahr, monat, t), ho, dst, art, "")


class JahresAmpelKern(unittest.TestCase):
    """bericht.quote_ampel liefert zusätzlich „jahr“: dieselbe Rechnung über das ganze Jahr bis 31.12."""

    def test_felder_monat_bleiben_jahr_kommt_dazu(self):
        """Die Felder des Monats bleiben oben (alte Antwort-Form), das Jahr steht unter „jahr“ mit denselben Feldern ohne laeuft; je Zeitraum
        kommt „karte“ dazu (Auftrag 14.12.2026, E2: additiv)."""
        a = bericht.quote_ampel(_db(self), datetime(2037, 3, 16, 8, 0))
        self.assertEqual(set(a), MONAT_FELDER | {"jahr", "karte"})
        self.assertEqual(set(a["jahr"]), JAHR_FELDER | {"karte"})

    def test_letzter_arbeitstag_des_jahres(self):
        """Mi 30.12.2037 morgens (Silvester ist ab Werk frei), HO am 28. und 29.12. (960): Rest nur der 30. = 480; gesamt 1440, Grenze 1152;
        nötig 960 + 480 − 1152 = 288."""
        db = _db(self)
        _tage(db, 2037, 12, [28, 29])
        j = bericht.quote_ampel(db, datetime(2037, 12, 30, 8, 0))["jahr"]
        self.assertEqual((j["geplant_min"], j["noetig_min"], j["stufe"], j["quote"]), (TAG, 288, regeln.AMPEL_GELB, "100,00 %"))

    def test_stichtag_1_januar_jahreswechsel(self):
        """Fr 01.01.2038 (Neujahr): HO im Dezember 2037 zählt nicht. Ohne Eintrag ist der ganze Rest geplant = Soll des Jahres 2038 (Neujahr ohne Soll),
        nötig = geplant − 80 % davon (abgeschnitten)."""
        db = _db(self)
        _tage(db, 2037, 12, [28, 29, 30, 31])
        j = bericht.quote_ampel(db, datetime(2038, 1, 1, 10, 0))["jahr"]
        soll = bericht.jahr_summe(db, 2038)["soll_min"]
        self.assertEqual((j["geplant_min"], j["noetig_min"], j["stufe"], j["quote"]), (soll, soll - soll * 80 // 100, regeln.AMPEL_GELB, "–"))

    def test_schaltjahr_29_februar_zaehlt(self):
        """Di 29.02.2028 (Faschingsdienstag, Soll 4 Std.): die Jahres-Restzeit am 29.02. ist um genau 240 größer als am Mi 01.03."""
        db = _db(self)
        am_29 = bericht.quote_ampel(db, datetime(2028, 2, 29, 7, 0))["jahr"]["geplant_min"]
        am_1_3 = bericht.quote_ampel(db, datetime(2028, 3, 1, 7, 0))["jahr"]["geplant_min"]
        self.assertEqual(am_29 - am_1_3, 240)

    def test_feiertage_kuerzen_die_restzeit(self):
        """Mo 21.12.2037: Rest Mo 21.–Mi 23. und Mo 28.–Mi 30.12.; Heiligabend und Silvester (ab Werk frei), Fr 25. und Sa 26. (Weihnachten)
        zählen nicht: 6 Tage = 2880."""
        j = bericht.quote_ampel(_db(self), datetime(2037, 12, 21, 8, 0))["jahr"]
        self.assertEqual(j["geplant_min"], 6 * TAG)

    def test_teilzeit_abschnitt_im_rest(self):
        """Mo 21.12.2037, Teilzeit 20 h ab Mo 28.12.: Rest 3 x 480 + 3 x 240 = 2160."""
        db = _db(self)
        db.abschnitt_speichern(Abschnitt(date(2037, 12, 28), date(2037, 12, 31), 20.0, "teilzeit"))
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 12, 21, 8, 0))["jahr"]["geplant_min"], 2160)

    def test_elternzeit_ohne_restzeit_ist_rot(self):
        """Mo 21.12.2037, HO an 4 Tagen vorher (1920), Elternzeit 0 h ab 21.12.: nichts mehr geplant, 100 % HO: rot."""
        db = _db(self)
        _tage(db, 2037, 12, [14, 15, 16, 17])
        db.abschnitt_speichern(Abschnitt(date(2037, 12, 21), date(2037, 12, 31), 0.0, "elternzeit"))
        j = bericht.quote_ampel(db, datetime(2037, 12, 21, 8, 0))["jahr"]
        self.assertEqual((j["geplant_min"], j["stufe"]), (0, regeln.AMPEL_ROT))

    def test_null_minuten(self):
        """So 31.12.2034, nichts eingetragen: kein Ist, nichts geplant, nichts nötig: grün, Quote ohne Wert."""
        j = bericht.quote_ampel(_db(self), datetime(2034, 12, 31, 12, 0))["jahr"]
        self.assertEqual((j["stufe"], j["noetig_min"], j["geplant_min"], j["quote"]), (regeln.AMPEL_GRUEN, 0, 0, "–"))

    def test_laufende_uhr_zaehlt_im_jahr(self):
        """Mi 30.12.2037 (letzter Arbeitstag): HO-Uhr seit 08:00, jetzt 10:00 (120, keine Pause): heute nicht mehr geplant; HO 120 = Ist 120: rot.
        Ohne die Uhr wäre der Tag noch geplant (480) und die Ampel gelb."""
        db = _db(self)
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 12, 30, 7, 0))["jahr"]["stufe"], regeln.AMPEL_GELB)
        stempel.start(db, "ho", datetime(2037, 12, 30, 8, 0))
        a = bericht.quote_ampel(db, datetime(2037, 12, 30, 10, 0))
        self.assertTrue(a["laeuft"])
        self.assertEqual((a["jahr"]["geplant_min"], a["jahr"]["quote"], a["jahr"]["stufe"]), (0, "100,00 %", regeln.AMPEL_ROT))

    def test_buero_im_jahr_gleicht_aus(self):
        """Mo 21.12.2037: 4 Tage HO (1920) und 4 Tage Büro (1920) vorher: Rest 2880, gesamt 6720, Grenze 5376; 1920 + 2880 < 5376: grün."""
        db = _db(self)
        _tage(db, 2037, 12, [7, 8, 9, 10])
        _tage(db, 2037, 12, [14, 15, 16, 17], ho=0, dst=TAG)
        j = bericht.quote_ampel(db, datetime(2037, 12, 21, 8, 0))["jahr"]
        self.assertEqual((j["stufe"], j["noetig_min"]), (regeln.AMPEL_GRUEN, 0))

    def test_startwerte_und_ab_wie_der_ring_im_jahr(self):
        """Erfassung ab 01.07.2037 mit Startwerten (HO 6000, Büro 1000) und zwei HO-Tagen im September: Quote und „jetzt rot“ der Jahres-Ampel
        sind dieselben wie die des Rings auf der Seite Jahr (bericht.jahr), am Stichtag Di 15.09.2037."""
        db = _db(self)
        db.startwerte_setzen({"ab": "2037-07-01", "ho_min": 6000, "dst_min": 1000, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                              "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        _tage(db, 2037, 9, [7, 8])
        j, ring = bericht.quote_ampel(db, datetime(2037, 9, 15, 8, 0))["jahr"], bericht.jahr(db, 2037)
        self.assertEqual((j["quote"], j["jetzt_rot"]), (ring["text"]["quote"], ring["rot"]))

    def test_prognose_ueber_der_grenze_nie_gruen(self):
        """Begründung für den Wegfall der Warnkarte: Liegt die Jahres-Prognose über der Grenze, ist die Jahres-Ampel nie grün.
        Startwerte ab 01.03.2037 nur HO (60000), Stichtag Mo 07.12.2037."""
        db = _db(self)
        db.startwerte_setzen({"ab": "2037-03-01", "ho_min": 60000, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                              "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.assertEqual(bericht.jahr(db, 2037)["jahr_prognose"]["status"], "ueber")
        self.assertNotEqual(bericht.quote_ampel(db, datetime(2037, 12, 7, 8, 0))["jahr"]["stufe"], regeln.AMPEL_GRUEN)

    def test_ohne_modus_grenze_bleibt_leer(self):
        """Modus ohne Grenze: keine Ampel-Stufe, weder im Monat noch im Jahr; seit Auftrag 14.12.2026 (E2) nur die Zahlen der Karten."""
        db = _db(self)
        konfig.setzen({"ho_modus": "ohne"})
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))
        self.assertEqual((set(a), a["stufe"], set(a["jahr"]), a["jahr"]["stufe"]), ({"stufe", "karte", "jahr"}, "", {"stufe", "karte"}, ""))


class AmpelAndererZeitraum(unittest.TestCase):
    """Seite Jahr und Monat für ein anderes Jahr bzw. einen anderen Monat: vergangen ohne Ampel, künftig mit der Restzeit des ganzen Zeitraums."""

    def test_vergangen_ohne_ampel(self):
        """Mo 16.03.2037: Mai 2036 und das Jahr 2036 sind vorbei, nichts mehr zu steuern."""
        a = bericht.quote_ampel(_db(self), datetime(2037, 3, 16, 8, 0), jahr=2036, monat=5)
        self.assertEqual(a, {"stufe": "", "jahr": {"stufe": ""}})

    def test_vergangener_monat_im_laufenden_jahr(self):
        """Mo 16.03.2037, Februar 2037: Monat ohne Ampel, das laufende Jahr mit."""
        a = bericht.quote_ampel(_db(self), datetime(2037, 3, 16, 8, 0), jahr=2037, monat=2)
        self.assertEqual(a["stufe"], "")
        self.assertIn(a["jahr"]["stufe"], (regeln.AMPEL_GRUEN, regeln.AMPEL_GELB, regeln.AMPEL_ROT))

    def test_kuenftiges_jahr_ganze_restzeit(self):
        """Do 31.12.2037: Jahr 2038 und Februar 2038 noch ohne Eintrag: geplant = Soll des ganzen Zeitraums, laufende Uhr zählt dort nicht."""
        db = _db(self)
        stempel.start(db, "ho", datetime(2037, 12, 31, 8, 0))
        a = bericht.quote_ampel(db, datetime(2037, 12, 31, 10, 0), jahr=2038, monat=2)
        tage, eigene, abschnitte, _ = bericht._kontext(db, 2038)
        feb = regeln.summe(tage, eigene, abschnitte, date(2038, 2, 1), date(2038, 2, 28))["soll_min"]
        self.assertEqual((a["geplant_min"], a["laeuft"]), (feb, False))
        self.assertEqual(a["jahr"]["geplant_min"], bericht.jahr_summe(db, 2038)["soll_min"])

    def test_ohne_angabe_wie_laufender_monat(self):
        """Ohne jahr und monat: dasselbe wie mit dem laufenden Monat."""
        db = _db(self)
        _tage(db, 2037, 3, [2, 3, 4])
        jetzt = datetime(2037, 3, 16, 8, 0)
        self.assertEqual(bericht.quote_ampel(db, jetzt), bericht.quote_ampel(db, jetzt, jahr=2037, monat=3))


class SpielraumTitel(unittest.TestCase):
    """P12 (Entscheidung „Tauschen“): Die Jahreskarte auf HO-Spielraum heißt nur „Jahr 2037“."""

    def test_jahr_block_titel(self):
        self.assertEqual(bericht.horest(_db(self), 2037, 3)["jahr_block"]["titel"], "Jahr 2037")


class Oberflaeche(unittest.TestCase):
    """Ausschnitte der Oberfläche: Jahr-Seite mit Titel „Jahr … – Ist“ und Ampel, Warnkarte weg, jede Ampel mit eigenem Wert."""

    def test_homeoffice_jahr_titel(self):
        """P11: Kartentitel der Seite Homeoffice › Jahr „Jahr … – Ist“ statt „Jahresübersicht …“."""
        js = lesen("seiten/jahr.js")
        self.assertIn("`Jahr ${jahr} – Ist`", js)
        self.assertNotIn("`Jahresübersicht ${jahr}`", js)

    def test_jahreswarnung_weg(self):
        """Die Warnkarte „Jahres-Prognose über … %“ der Übersicht entfällt samt Resten."""
        start = lesen("seiten/start.js")
        for rest in ("Jahres-Prognose über", "warnung_jahr", "WARNUNG_HINTER", "warnungKarte", "QUOTE_RINGE"):
            self.assertNotIn(rest, start, rest)

    def test_ampel_steht_ueber_dem_ring_auf_monat_und_jahr(self):
        """Seiten Monat und Jahr: seit Plan 09.12.2026 (D2) steht die Ampel im Kopf neben dem Ring (Titel-Teil von quoteKopfHtml)."""
        monat = block(lesen("seiten/monat.js"), "function monatKopfHtml(")   # Kopf eigene Funktion, auch für den Takt (Auftrag 14.12.2026)
        self.assertLess(monat.index("quoteKopfHtml("), monat.index("quoteAmpelHtml("))
        jahr = block(lesen("seiten/jahr.js"), "const jahrKopfHtml =")
        self.assertLess(jahr.index("quoteKopfHtml("), jahr.index("quoteAmpelHtml("))

    def test_jede_ampel_bekommt_ihren_wert(self):
        """Jede Ampel trägt Art und Zeitraum (data-ampel, data-zeitraum); seit Auftrag 14.12.2026 zeichnet der Takt die Teile der Seite neu
        (quoteLiveZeichnen), jede Ampel aus quoteAmpelHtml mit ihrer Art."""
        js = lesen("bausteine/quote_ampel.js")
        self.assertIn("data-ampel=", js)
        self.assertIn("data-zeitraum=", js)
        self.assertIn("quoteLiveZeichnen()", block(js, "async function quoteAmpelLaufend("))


@MIT_NODE
class UebersichtFolge(unittest.TestCase):
    """P2/P23: neue Standardfolge mit Ampel Monat, Quote Monat, Ampel Jahr, Quote Jahr; alte gemerkte ID „quote“ wird ohne Fehler umgestellt."""

    NEU = ["tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "quotekarte_monat", "quotekarte_jahr", "urlaub", "krank", "freizeit"]   # seit Plan 09.12.2026 Ampel und Ring je eine Karte

    def test_standardfolge(self):
        self.assertEqual(node("uebersichtLesen()")["r"], {"folge": self.NEU, "aus": []})

    def test_alte_id_quote_wird_umgestellt(self):
        """Gemerkte Folge von früher (Ampel hinter den Quoten): je Zeitraum eine Karte am Platz ihres Rings, „quote“ fällt weg."""
        alt = json.dumps({"folge": ["tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "monat", "jahr", "quote", "urlaub", "krank", "freizeit"], "aus": []})
        self.assertEqual(node("uebersichtLesen()", alt)["r"], {"folge": self.NEU, "aus": []})

    def test_ausgeblendete_alte_ampel_bleibt_aus(self):
        """„quote“ war ausgeblendet, die Ringe sichtbar: die Karten bleiben (ein sichtbarer Teil geht nie verloren, Plan 09.12.2026)."""
        alt = json.dumps({"folge": ["krank", "monat", "jahr", "quote"], "aus": ["quote", "woche"]})
        r = node("uebersichtLesen()", alt)["r"]
        self.assertEqual(r["folge"][:3], ["krank", "quotekarte_monat", "quotekarte_jahr"])
        self.assertEqual(r["aus"], ["woche"])

    def test_alte_warnung_jahr_ohne_luecke(self):
        """Eine gemerkte Folge mit „warnung_jahr“ (kein Fehler, keine Lücke): der Name fällt still weg."""
        alt = json.dumps({"folge": ["warnung_jahr", *self.NEU], "aus": ["warnung_jahr"]})
        self.assertEqual(node("uebersichtLesen()", alt)["r"], {"folge": self.NEU, "aus": []})

    def test_kacheln_anpassen_zeigt_beide(self):
        namen = node("uebersichtListe().map(k => k.name)")["r"]
        self.assertIn("Quote Monat", namen)
        self.assertIn("Quote Jahr", namen)

    def test_reihe_ohne_warnungen(self):
        teile = "Object.fromEntries(UEBERSICHT_KACHELN.map(k => k.id).map(id => [id, `<${id}>`]))"
        r = node(f"uebersichtReihe({teile}, uebersichtLesen())")["r"]
        self.assertEqual(r, STANDARD_REIHE)   # Ampel über Ring je Spalte (Entscheidung des Entwicklers 02.12.2026)


class Hilfe(unittest.TestCase):
    """Hilfe-Einträge spielraum und quote_ampel nennen die Jahres-Ampel und den neuen Titel."""

    def test_ampel_text_nennt_jahr(self):
        eintrag = re.search(r"\n  quote_ampel: \{titel:.*", lesen("seiten/hilfe.js")).group(0)
        self.assertIn("31.12.", eintrag)


if __name__ == "__main__":
    unittest.main()
