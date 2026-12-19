# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Quote-Ampel gelb, Seite Monat rot (Auftrag 19.12.2026). Ursache: zwei Signale in derselben Farbe. Die Ampel (bericht.quote_ampel) bewertet das
Ende des Zeitraums, rot (summe.quote_rot) den Stand jetzt. Jetzt über der Grenze, mit Büro aber noch zu halten, ergibt Ampel gelb und rot zugleich.
Seitdem folgt die Farbe von Chip, Ring und Prognosen der Ampel, wo eine steht; der Chip nennt den Stand jetzt („Gerade über der 80-%-Grenze“).
Ohne Ampel (vergangener Zeitraum, Modus ohne Grenze) bleibt es wie bisher."""
import json
import os
import re
import shutil
import sys
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from kern import bericht  # noqa: E402
from kern import regeln  # noqa: E402
from tests.vorlage import standard_db  # noqa: E402
from test_design_prognose import PROGNOSE  # noqa: E402
from test_ui_abwesenheit import block, node, prognose  # noqa: E402
from test_webapp import js_ausfuehren  # noqa: E402
import webtext  # noqa: E402

GELB = {"stufe": "gelb", "jahr": {"stufe": "gelb"}}
ROT = {"stufe": "rot", "jahr": {"stufe": "rot"}}
VERGANGEN = {"stufe": "", "jahr": {"stufe": ""}}                  # vergangener Zeitraum oder Modus ohne Grenze: keine Ampel
UEBER = {**PROGNOSE, "status": "ueber", "auto_rot": True, "quote_ende": "84,00 %"}
VORAB = ("const KONFIG = {ho_grenze: 80}; let jpOffen = false; const mitGrenze = () => true; const einOrt = () => '';"
         "const ring = (q, t, rot) => `<i class=\"ring ${rot ? 'rot' : ''}\"></i>`; const quoteAmpelHtml = () => ''; const auffuellZeile = () => '';")
MONAT = {"name": "Dezember", "summe": {"quote": 1, "an_grenze": False}, "text": {"quote": "100,00 %", "ho": "112:00", "dst": "00:00", "ist": "112:00"},
         "rot": True, "monat_prognose": None}
JAHR = {"jahr": 2026, "gesamt": {"quote": 0.9}, "text": {"quote": "90,00 %", "ho": "9:00", "dst": "1:00", "ist": "10:00"}, "rot": True, "jahr_prognose": None}


class UrsacheNachgestellt(unittest.TestCase):
    """Mo 16.03.2037 nach 10 Tagen nur HO: jetzt 100 % (rot), mit Büro an den 12 Rest-Tagen noch zu halten (Ampel gelb), im Monat wie im Jahr."""

    def test_gelb_und_rot_zugleich(self):
        db = standard_db(self)
        for t in list(range(2, 7)) + list(range(9, 14)):
            db.tag_setzen(date(2037, 3, t), 480, 0, "", "")
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))
        self.assertEqual((a["stufe"], a["jahr"]["stufe"]), (regeln.AMPEL_GELB, regeln.AMPEL_GELB))
        self.assertEqual((bericht.monat(db, 2037, 3)["rot"], bericht.jahr(db, 2037)["rot"]), (True, True))


def klassen(html: str, teil: str) -> list:
    """Klassen aller Elemente, deren class-Attribut mit teil beginnt."""
    return re.findall(rf'class="({re.escape(teil)}[^"]*)"', html)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class MonatKopf(unittest.TestCase):
    """Chip und Ring im Kopf der Monatsübersicht (monatKopfHtml)."""

    def kopf(self, qa, rot=True):
        """Kopf des Monats MONAT (mit rot) neben der Ampel-Antwort qa als HTML."""
        teile = ("letztesWortAmStueck", "monatBewertung", "quoteKopfHtml", "monatKopfHtml")
        return js_ausfuehren(teile, VORAB, f"monatKopfHtml({json.dumps({**MONAT, 'rot': rot})}, {json.dumps(qa)})")

    def test_ampel_gelb_jetzt_ueber(self):
        html = self.kopf(GELB)
        self.assertIn('<span class="chip gelb">Gerade über der <span class="am-stueck">80-%-Grenze</span></span>', html)
        self.assertEqual(klassen(html, "ring"), ["ring "])

    def test_ampel_gelb_jetzt_unter(self):
        html = self.kopf(GELB, rot=False)
        self.assertIn('<span class="chip gelb">Gerade unter der <span class="am-stueck">80-%-Grenze</span></span>', html)

    def test_ampel_rot_bleibt_rot(self):
        html = self.kopf(ROT)
        self.assertIn('<span class="chip rot">Über der <span class="am-stueck">80-%-Grenze</span></span>', html)
        self.assertEqual(klassen(html, "ring"), ["ring rot"])

    def test_ohne_ampel_wie_bisher(self):
        """Vergangener Monat (Stufe leer) oder keine Antwort: rot nach dem Stand, Wortlaut wie bisher."""
        for qa in (VERGANGEN, None):
            with self.subTest(qa=qa):
                html = self.kopf(qa)
                self.assertIn('<span class="chip rot">Über der <span class="am-stueck">80-%-Grenze</span></span>', html)
                self.assertEqual(klassen(html, "ring"), ["ring rot"])
        self.assertIn('<span class="chip ">Unter der', self.kopf(VERGANGEN, rot=False))

    def test_ohne_quote_neutral(self):
        """Künftiger Monat ohne Zeiten: die Ampel ist gelb (alles HO ginge über die Grenze), der Chip „Noch keine Zeiten“ bleibt neutral."""
        html = js_ausfuehren(("letztesWortAmStueck", "monatBewertung", "quoteKopfHtml", "monatKopfHtml"), VORAB,
                             f"monatKopfHtml({json.dumps({**MONAT, 'rot': False, 'summe': {'quote': None}})}, {json.dumps(GELB)})")
        self.assertIn('<span class="chip ">Noch keine <span class="am-stueck">Zeiten</span></span>', html)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Prognosen(unittest.TestCase):
    """Prognose-Kasten des Monats und Jahres-Prognose (aufgeklappt und Zeile darüber): über der Grenze bei gelber Ampel gelb („knapp“)."""
    TEILE = ("bueroWahlHtml", "jahresPrognoseHtml", "prognoseHtml", "jahresPrognoseAufklapp")

    def js(self, aufruf, qa):
        """Ergebnis von aufruf(UEBER, qa): Prognose über der Grenze neben der Ampel-Antwort qa."""
        return js_ausfuehren(self.TEILE, VORAB, f"{aufruf}({json.dumps(UEBER)}, {json.dumps(qa)})")

    def test_monat_gelb(self):
        html = self.js("prognoseHtml", GELB)
        self.assertIn('class="prognose knapp oben"', html)
        self.assertIn('Bei diesem Tempo: <b class="gelb">', html)

    def test_jahr_gelb(self):
        html = self.js("jahresPrognoseAufklapp", GELB)
        self.assertIn('<b class="gelb">84,00 %</b></summary>', html)
        self.assertIn('class="prognose knapp"', html)
        self.assertIn('<b class="gelb">84,00 %</b> am Jahresende', html)

    def test_ampel_rot_und_ohne_ampel_rot(self):
        for qa in (ROT, VERGANGEN, None):
            with self.subTest(qa=qa):
                monat, jahr = self.js("prognoseHtml", qa), self.js("jahresPrognoseAufklapp", qa)
                self.assertIn('class="prognose ueber oben"', monat)
                self.assertIn('Bei diesem Tempo: <b class="rot">', monat)
                self.assertIn('<b class="rot">84,00 %</b></summary>', jahr)
                self.assertIn('class="prognose ueber"', jahr)

    def test_jahr_folgt_der_jahres_ampel(self):
        """Monat vergangen, Jahr läuft (gelb): die Jahres-Prognose folgt der Ampel des Jahres, der Monat bleibt rot."""
        qa = {"stufe": "", "jahr": {"stufe": "gelb"}}
        self.assertIn('class="prognose ueber oben"', self.js("prognoseHtml", qa))
        self.assertIn('<b class="gelb">84,00 %</b></summary>', self.js("jahresPrognoseAufklapp", qa))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class JahrUndUebersicht(unittest.TestCase):
    """Ring der Jahreskarte und der beiden Quote-Karten der Übersicht, „Prognose Jahresende“ der Übersicht."""

    def test_jahr_ring(self):
        teile = ("quoteKopfHtml", "jahrKopfHtml")
        for qa, rot in ((GELB, ""), (ROT, "rot"), (VERGANGEN, "rot")):
            with self.subTest(qa=qa):
                self.assertEqual(klassen(js_ausfuehren(teile, VORAB, f"jahrKopfHtml({json.dumps(JAHR)}, {json.dumps(qa)})"), "ring"), [f"ring {rot}"])

    def uebersicht(self, qa):
        """Ring-Werte (rot) von Monat und Jahr und die Zeilen der Jahreskarte aus startQuoteDaten."""
        mo = {**MONAT, "monat_block": {"rest": "0:00", "rest_tage": 0, "rest_tage_std": "0:00"}}
        ja = {**JAHR, "jahr_prognose": UEBER}
        teile = ("einheitFest", "quoteZahlenMonat", "quoteZahlenJahr", "startQuoteDaten")
        aufruf = f"(d => [d.monat[2][2], d.jahr[2][2], d.jahr[1][0][0]])(startQuoteDaten({json.dumps(qa)}, {json.dumps(mo)}, {json.dumps(mo)}, {json.dumps(ja)}))"
        return js_ausfuehren(teile, VORAB, aufruf)

    def test_uebersicht_gelb(self):
        rot_monat, rot_jahr, ende = self.uebersicht(GELB)
        self.assertEqual((rot_monat, rot_jahr), (False, False))
        self.assertIn('<b class="gelb">', ende)

    def test_uebersicht_rot_und_ohne_ampel(self):
        for qa in (ROT, VERGANGEN):
            with self.subTest(qa=qa):
                rot_monat, rot_jahr, ende = self.uebersicht(qa)
                self.assertEqual((rot_monat, rot_jahr), (True, True))
                self.assertIn('<b class="rot">', ende)


def dezember_2037(test, urlaub: bool):
    """Dezember 2037, heute Mo 14.12. 8:00, Januar bis November leer: an den 9 Arbeitstagen bis 11.12. nur HO. Ohne Urlaub reicht Büro an den
    restlichen Arbeitstagen (Feiertage 24. bis 26. und 31. frei) noch (gelb); mit Urlaub 14. bis 29. bleibt nur der 30. (rot). Rückgabe: Db und Ampel."""
    db = standard_db(test)
    for t in range(1, 32):
        d = date(2037, 12, t)
        if d.weekday() < 5 and t <= 11:
            db.tag_setzen(d, 480, 0, "", "")
        if urlaub and d.weekday() < 5 and 14 <= t <= 29:
            db.tag_setzen(d, 0, 0, "urlaub", "")
    return db, bericht.quote_ampel(db, datetime(2037, 12, 14, 8, 0))


class UrlaubNichtZuHalten(unittest.TestCase):
    """Vorgabe des Entwicklers 19.12.2026: Ist die Quote wegen Urlaub (Feiertagen, Abschnitten) nicht mehr zu halten, ist sie rot: Ampel, Chip,
    Ring und Prognosen, mit den echten Antworten des Kerns in den Bausteinen der Oberfläche."""

    def test_urlaub_kuerzt_die_restzeit(self):
        _, ohne = dezember_2037(self, urlaub=False)
        db, a = dezember_2037(self, urlaub=True)
        self.assertEqual((ohne["stufe"], ohne["jahr"]["stufe"]), (regeln.AMPEL_GELB, regeln.AMPEL_GELB))
        self.assertEqual((a["stufe"], a["jahr"]["stufe"]), (regeln.AMPEL_ROT, regeln.AMPEL_ROT))
        self.assertEqual((a["geplant_min"], a["jahr"]["geplant_min"]), (480, 480))     # nur der 30.12. bleibt
        self.assertEqual(bericht.monat(db, 2037, 12)["summe"]["ist_min"], 9 * 480)      # Urlaub verdünnt die Ist-Zeit der Quote nicht
        self.assertTrue(a["karte"]["rot"])
        self.assertTrue(a["karte"]["monat_prognose"]["buero_reicht_nicht"])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_oberflaeche_bleibt_rot(self):
        _, a = dezember_2037(self, urlaub=True)
        km, kj = a["karte"], a["jahr"]["karte"]
        kopf = js_ausfuehren(("letztesWortAmStueck", "monatBewertung", "quoteKopfHtml", "monatKopfHtml"), VORAB,
                             f"monatKopfHtml({json.dumps({**km, 'name': 'Dezember'})}, {json.dumps(a)})")
        self.assertIn('<span class="chip rot">Über der', kopf)
        self.assertEqual(klassen(kopf, "ring"), ["ring rot"])
        monat = js_ausfuehren(Prognosen.TEILE, VORAB, f"prognoseHtml({json.dumps(km['monat_prognose'])}, {json.dumps(a)})")
        self.assertIn('class="prognose ueber oben"', monat)
        self.assertIn('Bei diesem Tempo: <b class="rot">', monat)
        jahr = js_ausfuehren(Prognosen.TEILE, VORAB, f"jahresPrognoseAufklapp({json.dumps(kj['jahr_prognose'])}, {json.dumps(a)})")
        self.assertIn('class="prognose ueber"', jahr)
        self.assertNotIn('class="gelb"', jahr)
        self.assertEqual(klassen(js_ausfuehren(("quoteKopfHtml", "jahrKopfHtml"), VORAB,
                                               f"jahrKopfHtml({json.dumps({**kj, 'jahr': 2037})}, {json.dumps(a)})"), "ring"), ["ring rot"])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Spielraum(unittest.TestCase):
    """Seite Homeoffice › Spielraum (Bildschirmfotos des Entwicklers, Release 20261217.1629): Ring und „Bei diesem Tempo“ folgen der Ampel wie auf
    Monat und Übersicht. Ampel gelb, jetzt über der Grenze: gelb statt rot; Ampel rot (auch wegen Urlaub): rot; ohne Ampel wie bisher."""
    TEILE = ("hilfe", "tageText", "quoteKopfHtml", "restKarte")             # ring, einOrt und mitGrenze als Platzhalter aus VORAB
    VORAB = VORAB + "const modulAn = () => true;"

    def karte(self, b, p, qa, art="m"):
        """HTML von restKarte für Block b und Prognose p neben der Ampel-Antwort qa (art „m“ Monat, „j“ Jahr)."""
        return js_ausfuehren(self.TEILE, self.VORAB, f"restKarte({json.dumps(b)}, {json.dumps(art)}, {json.dumps(p)}, false, {json.dumps(qa)})")

    @staticmethod
    def tempo(html):
        """Klasse des Werts in der Zeile „Bei diesem Tempo“."""
        return re.search(r'Bei diesem Tempo.*?<b class="([^"]*)">', html, re.S).group(1)

    def test_gelb_statt_rot(self):
        _, a = dezember_2037(self, urlaub=False)
        km = a["karte"]
        self.assertTrue(km["monat_block"]["rot"])
        html = self.karte(km["monat_block"], {**km["monat_prognose"], "auto_rot": True}, a)
        self.assertEqual(klassen(html, "ring"), ["ring "])
        self.assertEqual(klassen(html, "card spiel"), ["card spiel ring-gelb"])     # ohne Ampel im Kopf färbt erst ring-gelb den Ring gelb (sonst grün)
        self.assertEqual(self.tempo(html), "gelb")
        self.assertNotIn('class="rot"', html)

    def test_rot_bei_urlaub(self):
        _, a = dezember_2037(self, urlaub=True)
        km = a["karte"]
        html = self.karte(km["monat_block"], {**km["monat_prognose"], "auto_rot": True}, a)
        self.assertEqual(klassen(html, "ring"), ["ring rot"])
        self.assertEqual(klassen(html, "card spiel"), ["card spiel"])
        self.assertEqual(self.tempo(html), "rot")
        self.assertIn('class="spiel-kern ueber"', html)
        self.assertNotIn("gelb", html)

    def test_ohne_ampel_wie_bisher(self):
        b = {**block(rot=True), "quote_zahl": 0.9}
        for qa in (ROT, VERGANGEN, None):
            with self.subTest(qa=qa):
                html = self.karte(b, prognose(auto_rot=True, auto_quote="84,00 %"), qa)
                self.assertEqual((klassen(html, "ring"), klassen(html, "card spiel"), self.tempo(html)), (["ring rot"], ["card spiel"], "rot"))

    def test_jahr_karte_folgt_der_jahres_ampel(self):
        """Monat vergangen (keine Ampel), Jahr gelb: die Jahr-Karte ist gelb, die Monat-Karte bleibt rot."""
        qa, b, p = {"stufe": "", "jahr": {"stufe": "gelb"}}, {**block(rot=True), "quote_zahl": 0.9}, prognose(auto_rot=True)
        self.assertEqual(self.tempo(self.karte(b, p, qa, "j")), "gelb")
        self.assertEqual(self.tempo(self.karte(b, p, qa, "m")), "rot")

    def seite(self, ampel):
        """Seite Spielraum mit roten Blöcken und Prognosen über der Grenze; ampel: Antwort von /quote/ampel/2026/11 oder None (Fehler)."""
        p = prognose(status="ueber", auto_rot=True, jahr=2026, quote_ende="84,00 %", rate=1, rate_auto=1, rate_hand=False, restwochen=6, reserve="10:00",
                     reserve_tage=1)
        antwort = {"GET /horest/2026/11": {"monat_block": block(rot=True), "jahr_block": block(titel="Jahr 2026", rot=True), "monat_prognose": p, "jahr_prognose": p}}
        if ampel:
            antwort["GET /quote/ampel/2026/11"] = ampel
        return node("seiten/horest.js", "seiteHoRest().then(h => [h, GESENDET.map(g => g[1])])", antwort)

    def test_seite_laedt_die_ampel_einmal(self):
        html, pfade = self.seite(GELB)
        self.assertEqual(sorted(pfade), ["/horest/2026/11", "/quote/ampel/2026/11"])
        self.assertNotIn('class="rot"', html)
        self.assertEqual(html.count('<b class="gelb">'), 2)

    def test_seite_ohne_ampel_bei_fehler(self):
        html, _ = self.seite(None)
        self.assertEqual(html.count('<b class="rot">'), 2)

    def test_gelb_im_stil(self):
        css = webtext.lesen("seiten/horest.css")
        self.assertIn(".spiel .zeile b.gelb{", css)
        self.assertIn(":where(.spiel.ring-gelb) .ring .fort{stroke:var(--gelb)}", css)   # :where: der Kontrast-Modus (:root .ring .fort) gewinnt weiter


class HilfeUmbruch(unittest.TestCase):
    """Hilfe quote_ampel: „…-%-Grenze“ bleibt am Stück (Design-Prüfung Schrift 130 %: Zahl und Einheit durch Umbruch getrennt)."""

    def test_grenze_am_stueck(self):
        text = webtext.lesen("seiten/hilfe.js")
        self.assertIn('Gerade über der <span class="am-stueck">{grenze}-%-Grenze</span>', text)
        self.assertNotIn("der {grenze}-%-Grenze", text)


if __name__ == "__main__":
    unittest.main()
