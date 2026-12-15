# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag 29.11.2026 (Team AMPEL), unabhängig vom bauenden Team geschrieben: Grenzfälle der Jahres-Ampel und der Monats-Ampel
für andere Zeiträume (Jahreswechsel, Stichtag 31.12., Schaltjahr, Feiertage, Elternzeit, 0 Minuten, Mitternacht, Kappzeit der laufenden Uhr),
das Verhalten von quote_ampel.js (jede Ampel ihr eigener Wert, Pfad je Zeitraum, Escaping) und die Route mit Zeitraum (Grenzen, kein Echo,
nie gemerkt, kein Schreiben). Erwartungswerte von Hand gerechnet (Standardregeln: Bayern, Mo–Fr, 40 h, Grenze 80 %, 24.12. und 31.12. frei)."""
import http.client
import json
import os
import shutil
import subprocess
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
from tests.vorlage import standard_db as _db  # noqa: E402
from tests import vorlage  # noqa: E402

TAG = 480
MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
QA_DATEI = os.path.join(HIER, "..", "app", "web", "bausteine", "quote_ampel.js")


def _ohne_laeuft(a: dict) -> dict:
    """Ampel ohne Feld laeuft, ohne Unterfeld jahr und ohne die Zahlen der Karte (zum Vergleich der Ampel von Monat und Jahr)."""
    return {k: v for k, v in a.items() if k not in ("laeuft", "jahr", "karte")}


class GegenJahresAmpel(unittest.TestCase):
    """Rechenkern bericht.quote_ampel: Jahres-Ampel und Monats-Ampel anderer Zeiträume an Grenzfällen."""

    def test_dezember_stichtag_31_12_monat_gleich_jahr(self):
        """Do 31.12.2037 (Silvester frei), HO nur im Dezember (28.–30.): im Dezember stehen Monat und Jahr gleich, beide ohne Restzeit: rot."""
        db = _db(self)
        for t in (28, 29, 30):
            db.tag_setzen(date(2037, 12, t), TAG, 0, "", "")
        a = bericht.quote_ampel(db, datetime(2037, 12, 31, 9, 0))
        self.assertEqual(_ohne_laeuft(a), _ohne_laeuft(a["jahr"]))
        self.assertEqual((a["jahr"]["geplant_min"], a["jahr"]["stufe"]), (0, regeln.AMPEL_ROT))

    def test_kuenftiger_dezember_ganze_restzeit(self):
        """Mo 16.03.2037, Dezember 2037: 23 Werktage ohne 24., 25. und 31.12. = 20 Tage = 9600; nötig 9600 − 7680 = 1920, gelb, Quote ohne Wert."""
        a = bericht.quote_ampel(_db(self), datetime(2037, 3, 16, 8, 0), jahr=2037, monat=12)
        self.assertEqual((a["geplant_min"], a["noetig_min"], a["stufe"], a["quote"], a["laeuft"]), (9600, 1920, regeln.AMPEL_GELB, "–", False))

    def test_kuenftiger_februar_im_schaltjahr(self):
        """Mo 16.03.2037, Februar 2028 ist vergangen: keine Ampel; Februar 2040 (Schaltjahr) ab Mo 16.03.2037 künftig: der 29.02.2040 (Mi) zählt mit.
        Feb 2040: 1.2. Mi, 21 Werktage (1.–28. = 20, dazu Mi 29.); Faschingsdienstag 14.02.2040 halber Tag (240): 20 x 480 + 240 = 9840."""
        db = _db(self)
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0), jahr=2028, monat=2)["stufe"], "")
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0), jahr=2040, monat=2)["geplant_min"], 9840)

    def test_elternzeit_ganzes_kuenftiges_jahr_null_minuten(self):
        """Elternzeit 0 h über das ganze Jahr 2038, Stichtag Mi 16.12.2037: nichts geplant, kein Ist, nichts nötig: grün."""
        db = _db(self)
        db.abschnitt_speichern(Abschnitt(date(2038, 1, 1), date(2038, 12, 31), 0.0, "elternzeit"))
        j = bericht.quote_ampel(db, datetime(2037, 12, 16, 8, 0), jahr=2038, monat=1)["jahr"]
        self.assertEqual((j["geplant_min"], j["noetig_min"], j["stufe"]), (0, 0, regeln.AMPEL_GRUEN))

    def test_uhr_ueber_mitternacht_zaehlt_nicht(self):
        """HO-Uhr seit Do 31.12.2037 22:00, jetzt Fr 01.01.2038 00:30: seit einem früheren Tag, zählt nicht; Jahr 2038 wie ohne Uhr."""
        db = _db(self)
        ohne = bericht.quote_ampel(db, datetime(2038, 1, 1, 0, 30))
        stempel.start(db, "ho", datetime(2037, 12, 31, 22, 0))
        mit = bericht.quote_ampel(db, datetime(2038, 1, 1, 0, 30))
        self.assertFalse(mit["laeuft"])
        self.assertEqual(mit["jahr"], ohne["jahr"])

    def test_laufende_uhr_vor_regelarbeitszeit_ist_kappzeit(self):
        """Mi 30.12.2037 (letzter Arbeitstag), Büro am 28.12. 240, HO-Uhr seit 05:00, jetzt 07:00: nur 06:00–07:00 zählt (Kappzeit davor):
        HO 60, Ist 300, Quote 20,00 % (ohne Kappzeit wären es 120/360 = 33,33 %); nichts mehr geplant, unter der Grenze: grün."""
        db = _db(self)
        db.tag_setzen(date(2037, 12, 28), 0, 240, "", "")
        stempel.start(db, "ho", datetime(2037, 12, 30, 5, 0))
        a = bericht.quote_ampel(db, datetime(2037, 12, 30, 7, 0))
        self.assertTrue(a["laeuft"])
        j = a["jahr"]
        self.assertEqual((j["geplant_min"], j["quote"], j["stufe"], j["noetig_min"]), (0, "20,00 %", regeln.AMPEL_GRUEN, 0))

    def test_laufende_buero_uhr_gleicht_im_jahr_aus(self):
        """Mi 30.12.2037, Büro-Uhr seit 08:00, jetzt 10:00, vorher 2 HO-Tage (960): HO 960, Ist 1080, Quote 88,89 % (Anzeige gerundet), nichts mehr geplant: rot;
        ohne die Büro-Uhr wäre der Tag noch geplant (1440, Grenze 1152, nötig 960 + 480 − 1152 = 288): gelb."""
        db = _db(self)
        for t in (28, 29):
            db.tag_setzen(date(2037, 12, t), TAG, 0, "", "")
        self.assertEqual(bericht.quote_ampel(db, datetime(2037, 12, 30, 7, 0))["jahr"]["noetig_min"], 288)
        stempel.start(db, "dst", datetime(2037, 12, 30, 8, 0))
        j = bericht.quote_ampel(db, datetime(2037, 12, 30, 10, 0))["jahr"]
        self.assertEqual((j["geplant_min"], j["quote"], j["stufe"]), (0, "88,89 %", regeln.AMPEL_ROT))

    def test_monat_mit_zeitraum_wie_ohne_im_laufenden_monat_mit_uhr(self):
        """Laufender Monat mit ausdrücklichem Zeitraum (Seite Jahr im laufenden Jahr): laufende Uhr zählt dort genauso (laeuft wahr)."""
        db = _db(self)
        stempel.start(db, "ho", datetime(2037, 3, 16, 8, 0))
        jetzt = datetime(2037, 3, 16, 10, 0)
        mit = bericht.quote_ampel(db, jetzt, jahr=2037, monat=3)
        self.assertTrue(mit["laeuft"])
        self.assertEqual(mit, bericht.quote_ampel(db, jetzt))

    def test_kuenftiges_jahr_monat_januar_mit_neujahr(self):
        """Mo 16.03.2037, Januar 2038: 1.1. Fr Neujahr, 6.1. Mi Hl. Drei Könige frei; Werktage Jan 2038 = 21, ohne 2 = 19 Tage = 9120."""
        self.assertEqual(bericht.quote_ampel(_db(self), datetime(2037, 3, 16, 8, 0), jahr=2038, monat=1)["geplant_min"], 19 * TAG)

    def test_teilzeit_ab_mitte_des_kuenftigen_monats(self):
        """Mo 16.03.2037, Dezember 2037, Teilzeit 20 h ab Mo 14.12.: 1.–11.12. 9 Tage x 480 = 4320, ab 14.12. 11 Tage x 240 = 2640 (24., 25., 31. frei):
        6960; jahr bis 31.12. um dieselben 11 x 240 kleiner als ohne Teilzeit."""
        db = _db(self)
        ohne = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0), jahr=2037, monat=12)["jahr"]["geplant_min"]
        db.abschnitt_speichern(Abschnitt(date(2037, 12, 14), date(2037, 12, 31), 20.0, "teilzeit"))
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0), jahr=2037, monat=12)
        self.assertEqual(a["geplant_min"], 6960)
        self.assertEqual(ohne - a["jahr"]["geplant_min"], 11 * 240)

    def test_geplanter_urlaub_kuerzt_die_restzeit(self):
        """Mo 16.03.2037, Urlaub am Di 01.12.2037 eingetragen: Dezember 9600 − 480 = 9120, nötig 9120 − 7296 = 1824."""
        db = _db(self)
        db.tag_setzen(date(2037, 12, 1), 0, 0, "urlaub", "")
        a = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0), jahr=2037, monat=12)
        self.assertEqual((a["geplant_min"], a["noetig_min"]), (9120, 1824))

    def test_kuenftiges_jahr_mit_neuer_grenze(self):
        """Grenze 60 % ab 01.01.2038 (Version), Stichtag Mi 16.12.2037: die Ampel für 2038 rechnet mit 60, die für 2037 mit 80."""
        db = _db(self)
        konfig.aendern({"ho_grenze": 60}, "ab_datum", ab=date(2038, 1, 1))
        kuenftig = bericht.quote_ampel(db, datetime(2037, 12, 16, 8, 0), jahr=2038, monat=1)
        jetzt = bericht.quote_ampel(db, datetime(2037, 12, 16, 8, 0))
        self.assertEqual((kuenftig["grenze"], kuenftig["jahr"]["grenze"], jetzt["jahr"]["grenze"]), (60, 60, 80))
        g = kuenftig["jahr"]["geplant_min"]
        self.assertEqual(kuenftig["jahr"]["noetig_min"], g - g * 60 // 100)

    def test_stichtag_vor_beginn_der_erfassung(self):
        """Erfassung ab Mi 01.07.2037 (Startwerte 0), Stichtag Mo 16.03.2037: die Jahres-Restzeit beginnt erst am 01.07., also gleich wie am 01.07."""
        db = _db(self)
        db.startwerte_setzen({"ab": "2037-07-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                              "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        frueh = bericht.quote_ampel(db, datetime(2037, 3, 16, 8, 0))["jahr"]["geplant_min"]
        self.assertEqual(frueh, bericht.quote_ampel(db, datetime(2037, 7, 1, 5, 0))["jahr"]["geplant_min"])

    def test_demo_zeigt_beide_ampeln(self):
        """Demo mit festem Samen an mehreren Tagen: Monat und Jahr haben je eine Stufe (Auftrag: beide Ampeln mit Demo-Daten sichtbar)."""
        from daten import demo
        stufen = (regeln.AMPEL_GRUEN, regeln.AMPEL_GELB, regeln.AMPEL_ROT)
        for samen, heute in ((1, date(2037, 3, 16)), (2, date(2037, 11, 9)), (3, date(2037, 6, 1))):
            with self.subTest(samen=samen, heute=heute):
                db = _db(self)
                demo.befuellen(db, heute, samen)
                a = bericht.quote_ampel(db, datetime.combine(heute, datetime.min.time()).replace(hour=12))
                self.assertIn(a["stufe"], stufen)
                self.assertIn(a["jahr"]["stufe"], stufen)


@MIT_NODE
class GegenUebersichtLesen(unittest.TestCase):
    """uebersichtLesen mit ungewöhnlichen gemerkten Werten aus älteren Fassungen: nie ein Fehler, nie eine Lücke."""

    STANDARD = ["tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "quotekarte_monat", "quotekarte_jahr", "urlaub", "krank", "freizeit"]   # Plan 09.12.2026

    def _lesen(self, gemerkt, **kw):
        """Führt uebersichtLesen mit den gemerkten Werten in Node aus und liefert das Ergebnis."""
        from test_uebersicht_anordnen import node
        return node("uebersichtLesen()", json.dumps(gemerkt), **kw)["r"]

    def test_aus_kein_feld_von_liste(self):
        self.assertEqual(self._lesen({"folge": ["quote", "tag"], "aus": "quote"})["aus"], [])

    def test_aus_mit_namen_von_object(self):
        """„constructor“ und „__proto__“ in aus (gebastelter Speicher): fallen weg; „quote“ (beide Ampeln) allein blendet keine Quote-Karte aus."""
        r = self._lesen({"folge": [], "aus": ["constructor", "__proto__", "toString", "quote"]})
        self.assertEqual(r["aus"], [])
        self.assertEqual(r["folge"], self.STANDARD)

    def test_alte_quote_ohne_ringe_in_der_folge(self):
        """Gemerkte Folge nur „tag“ und „quote“: keine Lücke, alle Karten da, die Quote-Karten am Platz der alten Ampel."""
        r = self._lesen({"folge": ["tag", "quote"], "aus": []})["folge"]
        self.assertEqual(sorted(r), sorted(self.STANDARD))
        self.assertEqual(r[:3], ["tag", "quotekarte_monat", "quotekarte_jahr"])

    def test_umgestellte_folge_mit_ring_vorn(self):
        """Gemerkt: Quote im Jahr ganz vorn, alte Ampel hinten: die Quote-Karte des Jahres steht ganz vorn (Platz des Rings)."""
        r = self._lesen({"folge": ["jahr", "tag", "monat", "quote"], "aus": []})["folge"]
        self.assertEqual(r[:3], ["quotekarte_jahr", "tag", "quotekarte_monat"])
        self.assertNotIn("quote", r)

    def test_ohne_grenze_keine_ampel_in_der_liste(self):
        from test_uebersicht_anordnen import node
        namen = node("uebersichtListe().map(k => k.id)", ho_modus="ohne")["r"]
        self.assertNotIn("quote_monat", namen)
        self.assertNotIn("quote_jahr", namen)
        self.assertIn("quotekarte_jahr", namen)   # ohne Grenze die Karte mit dem Ring allein


def _qa_node(ausdruck: str, antworten: dict, stempel_an: bool = True, elemente=()) -> object:
    """Führt ausdruck (asynchron, Ergebnis per await) mit quote_ampel.js und kachel() aus. Heute ist Mo 16.03.2037; api antwortet aus antworten
    (Pfad -> Antwort) und merkt die Pfade; elemente: [(art, zeitraum)] als falsche .quote-ampel-Elemente. Rückgabe: {r, pfade, el}."""
    kennzahl = lesen("bausteine/kennzahl.js")
    with open(QA_DATEI, encoding="utf-8") as f:
        qa = f.read()
    esc = next(z for z in lesen("grundlage.js").splitlines() if z.startswith("const esc ="))
    prog = "\n".join([
        f"const ANTW = {json.dumps(antworten)}; const PFADE = []; const heute = new Date(2037, 2, 16);",
        "const api = async (m, p) => { PFADE.push(p); if (!(p in ANTW)) throw new Error('x'); return ANTW[p]; };",
        f"const mitGrenze = () => true; const stempelHeute = () => {json.dumps(stempel_an)}; const md = () => '';",
        "const machEl = ([art, z]) => { const kl = new Set(); const kind = () => ({innerHTML: ''});",
        "  const k = {'.qa-wert': kind(), '.qa-satz': kind()};",
        "  return {dataset: {ampel: art, zeitraum: z}, classList: {add: c => kl.add(c), remove: (...c) => c.forEach(x => kl.delete(x)), kl}, querySelector: s => k[s], k}; };",
        f"const EL = {json.dumps([list(e) for e in elemente])}.map(machEl);",
        "const document = {querySelectorAll: () => EL, hidden: false, activeElement: null}; const einOrt = () => '';",
        esc, block(kennzahl, "let kNr"), block(kennzahl, "function kachelKopf("), block(kennzahl, "function kachel("),
        qa.replace('"use strict";', ""),
        f"(async () => {{ const r = await (async () => {ausdruck})(); console.log(JSON.stringify({{r, pfade: PFADE,"
        " el: EL.map(e => ({kl: [...e.classList.kl], wert: e.k['.qa-wert'].innerHTML, satz: e.k['.qa-satz'].innerHTML}))})); })();"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def _takt_node(antworten: dict, stempel_an: bool = True, aufrufe: int = 1, ausdruck: str = "quoteAmpelLaufend()", mit_teilen: bool = True,
               ohne_start: bool = False) -> dict:
    """Seite mit beiden Ampeln (#m Monat, #j Jahr) live: quoteLiveSetzen mit grünen Ampeln für März 2037 (ohne_start: ohne Antwort, wie nach einer
    fehlgeschlagenen ersten Abfrage), dann aufrufe-mal ausdruck (der Takt).
    Rückgabe: {pfade (Abrufe), html (je Auswahl das Geschriebene), schreib (Zahl der Schreibvorgänge)}."""
    start = {**GRUEN, "jahr": GRUEN}
    teile = "q => ({m: ['#m', quoteAmpelHtml(q, 'monat')], j: ['#j', quoteAmpelHtml(q, 'jahr')]})" if mit_teilen else "null"
    prog = (f"const START = {json.dumps(start)}; let SCHREIB = 0; globalThis.beschriften = () => {{}}; const EL = {{}}; const rahmen = {{querySelectorAll: () => []}};"
            "globalThis.$ = w => EL[w] || (EL[w] = {parentElement: rahmen, contains: () => false, _h: '', get innerHTML() { return this._h; }, set innerHTML(h) { SCHREIB++; this._h = h; }});"
            f"quoteLiveSetzen(2037, 3, {'null' if ohne_start else "{...START, zeitraum: '2037/3'}"}, {teile});"
            f"for (let i = 0; i < {aufrufe}; i++) await {ausdruck};"
            "return {html: Object.fromEntries(Object.entries(EL).map(([w, e]) => [w, e._h])), schreib: SCHREIB};")
    aus = _qa_node(f"(async () => {{ {prog} }})()", antworten, stempel_an)
    return {**aus["r"], "pfade": aus["pfade"]}


GELB = {"stufe": "gelb", "noetig": "8:00", "noetig_min": 480, "geplant": "16:00", "geplant_min": 960, "quote": "90,00 %", "jetzt_rot": True, "grenze": 80}
ROT = {**GELB, "stufe": "rot"}
GRUEN = {**GELB, "stufe": "gruen", "noetig": "0:00", "noetig_min": 0}


@MIT_NODE
class GegenQuoteAmpelJs(unittest.TestCase):
    """quote_ampel.js: Pfad je Zeitraum, jede Ampel ihr eigener Wert im Takt, vergangene Zeiträume ohne Ampel, Werte des Dienstes escaped."""

    def test_pfad_laufender_monat_ohne_zeitraum(self):
        r = _qa_node("[quoteAmpelPfad(2037, 3), quoteAmpelPfad(2037, 2), quoteAmpelPfad(2038, 1)]", {})["r"]
        self.assertEqual(r, ["/quote/ampel", "/quote/ampel/2037/2", "/quote/ampel/2038/1"])

    def test_takt_gibt_jeder_ampel_ihren_eigenen_wert(self):
        """Monat gelb, Jahr rot aus einer Antwort: die Monats-Ampel wird gelb mit „Monatsende“, die Jahres-Ampel rot; ein Abruf je Takt."""
        aus = _takt_node({"/quote/ampel": {**GELB, "jahr": ROT}})
        self.assertEqual(aus["pfade"], ["/quote/ampel"])
        self.assertIn('class="quote-ampel ampel-gelb"', aus["html"]["#m"])
        self.assertIn('class="quote-ampel ampel-rot"', aus["html"]["#j"])
        self.assertIn("Monatsende", aus["html"]["#m"])
        self.assertNotIn("Monatsende", aus["html"]["#j"])

    def test_takt_jahresampel_gelb_nennt_31_12(self):
        aus = _takt_node({"/quote/ampel": {**GRUEN, "jahr": GELB}})
        self.assertIn("ampel-gelb", aus["html"]["#j"])
        self.assertIn("31.12.", aus["html"]["#j"])

    def test_takt_ohne_laufende_uhr_fragt_nicht(self):
        aus = _takt_node({"/quote/ampel": {**GELB, "jahr": ROT}}, stempel_an=False)
        self.assertEqual((aus["pfade"], aus["schreib"]), ([], 0))

    def test_takt_immer_fragt_auch_ohne_uhr(self):
        """Nach Verwerfen oder „Beginn korrigieren“ (immer = true) holt der Takt den Stand auch ohne laufende Uhr."""
        aus = _takt_node({"/quote/ampel": {**GELB, "jahr": ROT}}, stempel_an=False, ausdruck="quoteAmpelLaufend(true)")
        self.assertEqual(aus["pfade"], ["/quote/ampel"])

    def test_takt_schreibt_nur_bei_aenderung(self):
        """Zweimal dieselbe Antwort: geschrieben wird nur beim ersten Mal (Monat und Jahr je einmal); ohne Änderung gar nicht."""
        geaendert = _takt_node({"/quote/ampel": {**GELB, "jahr": ROT}}, aufrufe=2)
        gleich = _takt_node({"/quote/ampel": {**GRUEN, "jahr": GRUEN}}, aufrufe=2)
        self.assertEqual((geaendert["schreib"], gleich["schreib"]), (2, 0))

    def test_takt_holt_nach_fehlgeschlagener_erster_abfrage(self):
        """Lieferte die Abfrage beim Zeichnen nichts (qa null), holt der nächste Takt den Stand nach und zeichnet die Ampeln."""
        aus = _takt_node({"/quote/ampel": {**GELB, "jahr": ROT}}, ohne_start=True)
        self.assertEqual(aus["pfade"], ["/quote/ampel"])
        self.assertIn("ampel-gelb", aus["html"]["#m"])

    def test_takt_ohne_live_stand_fragt_nicht(self):
        """Eine Seite, die nichts live zeigt (quoteLiveSetzen ohne teile, etwa ein vergangener Zeitraum), fragt nie."""
        aus = _takt_node({"/quote/ampel": {**GELB, "jahr": ROT}}, mit_teilen=False)
        self.assertEqual(aus["pfade"], [])

    def test_takt_kein_aria_live(self):
        """Kein Attribut aria-live im Baustein: Screenreader und Fokus bleiben in Ruhe."""
        with open(QA_DATEI, encoding="utf-8") as f:
            self.assertNotIn("aria-live=", f.read())

    def test_vergangener_zeitraum_ohne_ampel_und_kachel(self):
        a = {"stufe": "", "jahr": {"stufe": ""}, "zeitraum": "2036/1"}
        r = _qa_node(f"[quoteAmpelHtml({json.dumps(a)}, 'monat'), quoteAmpelHtml({json.dumps(a)}, 'jahr')]", {})["r"]
        self.assertEqual(r, ["", ""])

    def test_nur_monat_vergangen_jahr_bleibt(self):
        """Vergangener Monat im laufenden Jahr: Monats-Ampel leer, Jahres-Ampel da."""
        a = {"stufe": "", "jahr": GELB, "zeitraum": "2037/2"}
        r = _qa_node(f"[quoteAmpelHtml({json.dumps(a)}, 'monat'), quoteAmpelHtml({json.dumps(a)}, 'jahr')]", {})["r"]
        self.assertEqual(r[0], "")
        self.assertIn('data-ampel="jahr"', r[1])

    def test_ampel_jahr_mit_merkmalen(self):
        """Ampel im Kopf der Quote-Karte (Plan 09.12.2026): Art, Zeitraum und Stufe für den Takt, Wort mit Zeichen."""
        a = {**GRUEN, "jahr": ROT, "zeitraum": "2037/3"}
        r = _qa_node(f"quoteAmpelHtml({json.dumps(a)}, 'jahr')", {})["r"]
        for teil in ('data-ampel="jahr"', 'data-zeitraum="2037/3"', "ampel-rot", "Nicht zu halten"):
            self.assertIn(teil, r)
        self.assertTrue(r.startswith('<div class="quote-ampel ampel-rot" data-ampel="jahr"'), r[:60])

    def test_werte_des_dienstes_escaped(self):
        """Dauer und Grenze kommen vom Dienst: ein Tag-Zeichen darin wird nie zu HTML."""
        a = {**GELB, "noetig": "<img src=x>", "jahr": {**ROT, "grenze": "<b>"}, "zeitraum": "2037/3"}
        r = _qa_node(f"quoteAmpelHtml({json.dumps(a)}, 'monat') + quoteAmpelHtml({json.dumps(a)}, 'jahr')", {})["r"]
        self.assertNotIn("<img", r)
        self.assertNotIn("<b>", r.replace('<b class="qa-wert">', ""))

    def test_fehler_des_dienstes_laesst_ampeln_weg(self):
        self.assertIsNone(_qa_node("quoteAmpelLaden(2037, 2)", {})["r"])

    def test_stufe_nie_nur_farbe(self):
        """Jede Stufe hat ein Wort und ein eigenes Zeichen neben der Farbe (WCAG: Farbe nicht das einzige Zeichen)."""
        zeichen = set()
        for stufe, wort in (("gruen", "Im Rahmen"), ("gelb", "Büro-Zeit nötig"), ("rot", "Nicht zu halten")):
            with self.subTest(stufe=stufe):
                a = {**GELB, "stufe": stufe, "jahr": {**GELB, "stufe": stufe}, "zeitraum": "2037/3"}
                r = _qa_node(f"quoteAmpelHtml({json.dumps(a)}, 'jahr')", {})["r"]
                self.assertIn(f"<span>{wort}</span>", r)
                zeichen.add(r[r.index("<svg"):r.index("</svg>")])
        self.assertEqual(len(zeichen), 3)


class GegenAmpelRoute(unittest.TestCase):
    """GET /api/quote/ampel/<Jahr>/<Monat>: Grenzen 1970 und 2200, kein Echo, nie gemerkt, nur GET."""

    def setUp(self):
        """Setzt die Plattform auf Server und startet einen Server mit leerer Datenbank auf einem freien Port."""
        vorlage.server_als_plattform_starten(self)

    def tearDown(self):
        """Stoppt den Server und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def _get(self, pfad, methode="GET", kopf=None, koerper=None):
        """Schickt eine rohe Anfrage an den Server und liefert (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=koerper, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_grenzjahre_1970_und_2200(self):
        """1970/1 ist vergangen (keine Ampel), 2200/12 künftig (mit Ampel und Jahr)."""
        s, t = self._get("/api/quote/ampel/1970/1")
        self.assertEqual((s, json.loads(t)), (200, {"stufe": "", "jahr": {"stufe": ""}}))
        s, t = self._get("/api/quote/ampel/2200/12")
        self.assertEqual(s, 200)
        self.assertIn(json.loads(t)["jahr"]["stufe"], (regeln.AMPEL_GRUEN, regeln.AMPEL_GELB, regeln.AMPEL_ROT))

    def test_monat_einstellig_und_zweistellig_gleich(self):
        self.assertEqual(self._get("/api/quote/ampel/2199/5"), self._get("/api/quote/ampel/2199/05"))

    def test_falsche_formen_ohne_echo(self):
        """Ohne Monat, mit Buchstaben, mit Schrägstrich am Ende oder Monat 99: Fehler, die Eingabe steht nie in der Antwort."""
        for pfad in ("/api/quote/ampel/2030", "/api/quote/ampel/2030/5x", "/api/quote/ampel/2030/5/", "/api/quote/ampel/abcd/5",
                     "/api/quote/ampel/2030/99", "/api/quote/ampel/9999/1", "/api/quote/ampel/2030/-1"):
            with self.subTest(pfad=pfad):
                s, t = self._get(pfad)
                self.assertGreaterEqual(s, 400)
                for teil in pfad.removeprefix("/api/quote/ampel/").split("/"):
                    if teil not in ("", "1", "5"):                    # kurze Ziffern stünden auch in jedem Fehlertext („1 bis 12“)
                        self.assertNotIn(teil, t)
                for wort in ("Traceback", "File \"", ".py", "sqlite"):
                    self.assertNotIn(wort, t)

    def test_mit_zeitraum_nie_gemerkt(self):
        for _ in range(2):
            self.assertEqual(self._get("/api/quote/ampel/2199/5")[0], 200)
        self.assertFalse(any("/api/quote/ampel" in str(k) for k in self.httpd.RequestHandlerClass.antworten))

    def test_lesen_ohne_json_kopf_und_origin(self):
        """Nur-Lese-Route: GET braucht weder JSON-Kopf noch Origin (die Schutzregel gilt für Schreibzugriffe, die es hier nicht gibt)."""
        self.assertEqual(self._get("/api/quote/ampel/2199/5")[0], 200)


class GegenSeitenUndAufraeumen(unittest.TestCase):
    """Seiten: Jahr-Seite fragt die Ampel des richtigen Zeitraums, Jahreswarnung samt Stil weg, Titel getauscht."""

    def test_seite_jahr_fragt_laufenden_monat_sonst_januar(self):
        """Quelltext-Prüfung: im laufenden Jahr der laufende Monat (Pfad ohne Zeitraum, Uhr von jetzt), sonst Januar."""
        rumpf = block(lesen("seiten/jahr.js"), "async function seiteJahr(")
        self.assertIn("jahr === heute.getFullYear() ? heute.getMonth() + 1 : 1", rumpf)
        self.assertIn("quoteAmpelLaden(jahr, ampelMonat)", rumpf)
        self.assertIn("jahrKopfHtml(jl, qa)", rumpf)                                   # Kopf mit der Ampel, auch im Takt (Auftrag 14.12.2026)
        self.assertIn('quoteAmpelHtml(qa, "jahr")', block(lesen("seiten/jahr.js"), "const jahrKopfHtml ="))

    def test_keine_warnkarte_mehr_im_stil(self):
        """Die Warnkarte der Übersicht (.warnungen) hat keine Stile mehr; WARN_ZEICHEN ist weg."""
        self.assertNotIn(".warnungen", lesen("seiten/start.css"))
        self.assertNotIn("WARN_ZEICHEN", lesen("app.js"))

    def test_spielraum_karte_ohne_ist(self):
        self.assertEqual(bericht.horest(_db(self), 2040, 2)["jahr_block"]["titel"], "Jahr 2040")


if __name__ == "__main__":
    unittest.main()
