# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Paket P2 der Design-Einheitlichkeit (Übersicht, Einrichtung, Tag, Woche, Monat, Suche), unabhängig vom Bauteam geschrieben.

Geprüft wird das Verhalten der Seiten in Node mit den echten Helfern (stepper, formFehler, tagZeileHtml) und einer kleinen Attrappe des DOM:
Rollen und Beschriftungen, Fokus und aria-invalid bei Fehlern, keine verlorenen Eingaben, maskierte Treffer der Suche und die Rückgängig-Leiste,
die die Knopfreihe des Tages unter ihrem neuen Namen finden muss. Keine Datenbank, keine API (Antworten erfunden)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import _helfer  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
P2_JS = ("seiten/start.js", "seiten/tag.js", "seiten/woche.js", "seiten/monat.js", "seiten/suche.js")
DARSTELLUNG = lesen("darstellung.js")
ECHTE_HELFER = "\n".join(block(DARSTELLUNG, k) for k in ("const STEPPER_WENIGER", "function formFehler("))   # const davor: stepper nutzt STEPPER_WENIGER/STEPPER_MEHR
# Kleine Attrappe des DOM: Elemente nach Selektor in DOM, Fokus über document.activeElement, Attribute als Wörterbuch.
ATTRAPPE = r"""
class El {
  constructor(id, o = {}) { this.id = id; this.tagName = o.tag || "INPUT"; this.value = o.value ?? ""; this.max = o.max; this.dataset = o.dataset || {};
    this.checked = !!o.checked; this.attrs = {}; this.innerHTML = ""; this.lauscher = {}; }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return this.attrs[k] ?? null; } removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(t, f) { (this.lauscher[t] ||= []).push(f); } focus() { document.activeElement = this; } scrollIntoView() {}
  closest(s) { return s === "button" && this.tagName === "BUTTON" ? this : null; }
}
const DOM = {}, ALLE = {};
const document = {activeElement: null, querySelectorAll: s => ALLE[s] || [], getElementById: id => DOM["#" + id] || null};
const $ = s => DOM[s] ?? null;
// var statt const: das Tag-Blatt deklariert einige dieser Namen selbst als function; die Zuweisung hier läuft danach und gewinnt
var zahlVorProzentFest = () => {}, toast = () => {}, zeigen = () => { GEZEIGT++; }, GEZEIGT = 0;
var BESCHRIFTET = 0, GESPRUNGEN = 0, beschriften = () => { BESCHRIFTET++; }, zeitTagSprung = () => { GESPRUNGEN++; };
"""
STUBS = "const saldoKlasse = m => m < 0 ? 'minus' : (m > 0 ? 'plus' : ''); const minuten = t => 0; const uhrText = z => '';"
VORHER_EINRICHTUNG = ("const BUNDESLAENDER = {BY: 'Bayern', BE: 'Berlin'}; KONFIG = {...KONFIG, bundesland: 'BY', wochenstunden: 40, "
                      "arbeitstage: 'Mo,Di,Mi,Do,Fr', urlaub_tage: 30}; const weg = () => 'Einstellungen';")
PROFILE = {"gewaehlt": "", "profile": [{"name": "A", "fest": True, "aktiv": True}, {"name": "B", "fest": True, "aktiv": True}]}


def node(seite: str, aufruf: str, api: dict = None, vorher: str = "", konfig: dict = None) -> object:
    """Helfer der Grundlage, echte stepper/formFehler, Attrappe, dauer.js, optional das Tag-Blatt und die Seite in Node; api beantwortet
    „METHODE /pfad“ (Wert „FEHLER:text“ wirft). Rückgabe: Ergebnis von aufruf (await erlaubt) als JSON."""
    prog = "\n".join([f"let KONFIG = {json.dumps({'ho_grenze': 80, 'ho_modus': 'grenze', **(konfig or {})})};",
                      "const window = globalThis; let jahr = 2026, monat = 11, heute = new Date(2026, 10, 26); const speicher = {l: (k, v) => v, s() {}};",
                      "const hoModus = () => KONFIG.ho_modus; const mitGrenze = () => hoModus() === 'grenze';",
                      "const einOrt = () => ({kein: 'dst', nur: 'ho'})[hoModus()] || ''; const sym = n => `<i class=\"sym-${n}\"></i>`;",
                      f"const ANTWORT = {json.dumps(api or {})}; const GESENDET = [];",
                      "async function api(m, p, b) { GESENDET.push([m, p, b]); const a = ANTWORT[m + ' ' + p];"
                      " if (a === undefined) throw new Error('keine Antwort: ' + m + ' ' + p);"
                      " if (typeof a === 'string' && a.startsWith('FEHLER:')) throw new Error(a.slice(7)); return a; }",
                      _helfer(), ATTRAPPE, ECHTE_HELFER, lesen("bausteine/dauer.js"), STUBS, vorher, lesen(seite),
                      f"(async () => console.log(JSON.stringify(await ({aufruf}))))();"])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


TAGBLATT = lesen("bausteine/tagblatt.js")


def suche(aufruf: str, api: dict = None, konfig: dict = None) -> object:
    """Seite Suche mit dem echten Tag-Blatt (tagZeileHtml)."""
    return node("seiten/suche.js", aufruf, api, vorher=TAGBLATT + "\nconst zeitTagSprungEcht = 0; var hashTeile = () => [\"suche\"];", konfig=konfig)


class RueckgaengigFindetTagKnoepfe(unittest.TestCase):
    """Die Rückgängig-Leiste rollt am Handy den Tag und seine Knöpfe frei; sie muss die Reihe unter ihrem neuen Namen suchen."""

    def test_tagblatt_sucht_die_reihe_des_tags(self):
        aufruf = re.search(r"rueckFreiRollen\(tag, document\.querySelector\(\"([^\"]+)\"\)\)", TAGBLATT)
        self.assertIsNotNone(aufruf, "rueckFreiRollen(tag, …) im Tag-Blatt fehlt")
        self.assertEqual(aufruf.group(1), "#tag-knoepfe", "Selektor findet die Knopfreihe des Tages nicht mehr (Reihe heißt jetzt #tag-knoepfe)")

    def test_tag_seite_liefert_die_gesuchte_kennung(self):
        self.assertIn('id="tag-knoepfe"', lesen("seiten/tag.js"))

    def test_kein_skript_sucht_eine_schnell_reihe_der_zeitseiten(self):
        """Nach P2 erzeugen Tag und Monat keine .schnell-Reihe mehr; ein Selektor „#inhalt .schnell“ fände dort nichts."""
        for datei in ("bausteine/tagblatt.js", "bausteine/rueckgaengig.js", "bausteine/zeitnavi.js", "darstellung.js"):
            with self.subTest(datei=datei):
                self.assertNotIn("#inhalt .schnell", lesen(datei))


class KlassenDerZeitseiten(unittest.TestCase):
    """Abnahme P2: keine .schnell-Reihen, keine eigenen treffer-Klassen; Knopfreihen heißen .knoepfe."""

    def test_keine_schnell_reihe(self):
        for datei in P2_JS:
            with self.subTest(datei=datei):
                self.assertIsNone(re.search(r'class="[^"]*(?<![\w-])schnell(?![\w-])', lesen(datei)))

    def test_keine_treffer_klassen_in_js_und_css(self):
        self.assertNotRegex(lesen("seiten/suche.js"), r'class="[^"]*treffer')
        self.assertNotIn("treffer", lesen("seiten/suche.css"))

    def test_kacheln_ohne_doppelpunkt_im_etikett(self):
        start = lesen("seiten/start.js")
        self.assertNotRegex(start, r'class="etikett">[^<]*:</span>')
        for alt in ("Gleittage: ", "Familientage: "):
            self.assertNotIn(f"`{alt}", start)


@MIT_NODE
class SucheErgebnis(unittest.TestCase):
    """Treffer als Tageszeilen in einer beschrifteten Karte; Felder des Dienstes kommen nie roh in die Seite."""

    TREFFER = {"datum": "2026-11-17", "datum_text": "Di 17.11.2026", "art": "", "ho": "04:00", "dst": "03:30", "gesamt": "07:30", "gesamt_min": 450, "notiz": "Team"}

    def html(self, treffer, anzahl=None, mehr=False):
        """Rendert das Suchergebnis aus den Treffern und liefert das HTML."""
        e = {"treffer": treffer, "anzahl": len(treffer) if anzahl is None else anzahl, "mehr": mehr}
        return suche(f"sucheErgebnisHtml({json.dumps(e)})")

    def test_karte_mit_titel_ueber_aria_labelledby(self):
        html = self.html([self.TREFFER])
        kennung = re.search(r'<section class="card" aria-labelledby="([^"]+)"><h2 id="([^"]+)">', html)
        self.assertIsNotNone(kennung)
        self.assertEqual(kennung.group(1), kennung.group(2))
        self.assertEqual(html.count("<h2"), 1)

    def test_jede_zeile_ist_ein_antippbarer_tag(self):
        html = self.html([self.TREFFER, {**self.TREFFER, "datum": "2026-11-16", "datum_text": "Mo 16.11.2026"}])
        self.assertEqual(re.findall(r'class="tag [^"]*" data-d="([^"]*)"', html), ["2026-11-17", "2026-11-16"])

    def test_zwischenzeile_nur_bei_neuem_monat(self):
        html = self.html([self.TREFFER, {**self.TREFFER, "datum": "2026-11-02"}, {**self.TREFFER, "datum": "2025-11-30"}])
        self.assertEqual(html.count("November 2026"), 1)
        self.assertEqual(html.count("November 2025"), 1)          # gleicher Monat, anderes Jahr: eigene Zwischenzeile

    def test_ungueltiges_datum_kommt_nicht_in_data_d(self):
        html = self.html([{**self.TREFFER, "datum": '2026-11-17" onclick="x'}])
        self.assertNotIn("onclick", html)
        self.assertIn('data-d=""', html)

    def test_wochentag_und_zeiten_maskiert(self):
        html = self.html([{**self.TREFFER, "datum_text": "<img src=x> 17.11.", "ho": "<b>1</b>", "dst": "<i>"}])
        for roh in ("<img", "<b>1</b>", "<i>"):
            self.assertNotIn(roh, html)
        self.assertIn("&lt;img", html)

    def test_fremde_art_erzeugt_keinen_chip(self):
        for art in ("__proto__", "toString", "x\" onmouseover=\"y"):
            with self.subTest(art=art):
                html = self.html([{**self.TREFFER, "art": art, "ho": "", "dst": ""}])
                self.assertNotIn("chip art", html)
                self.assertNotIn("onmouseover", html)

    def test_zeile_zeigt_rechts_die_gesamtzeit(self):
        """Wie vor P2 steht rechts die Zeit des Tages (HO plus Büro); fremde Werte statt Minuten zeigen nichts."""
        self.assertIn('<div class="ist">07:30</div>', self.html([self.TREFFER]))
        for falsch in ("<b>", -5, 1.5, None):
            with self.subTest(falsch=falsch):
                self.assertIn('<div class="ist"></div>', self.html([{**self.TREFFER, "gesamt_min": falsch}]))

    def test_notiz_maskiert(self):
        self.assertNotIn("<script>", self.html([{**self.TREFFER, "notiz": "<script>alert(1)</script>"}]))

    def test_hinweis_wenn_nicht_alle_gezeigt(self):
        html = self.html([self.TREFFER], anzahl=250, mehr=True)
        self.assertIn(">250 Tage gefunden</h2>", html)
        self.assertIn('<p class="hinweis">Gezeigt sind die neuesten 1.', html)

    def test_leer_mit_lupe(self):
        html = self.html([], anzahl=0)
        self.assertIn('<div class="card leer"><i class="sym-suche"></i>', html)
        self.assertNotIn("<section", html)


@MIT_NODE
class SucheFormular(unittest.TestCase):
    """Formular: Ort als beschriftete Gruppe, gemerkte Kriterien bleiben stehen, Ergebnisbereich ist eine Live-Region."""

    def test_ort_gruppe_mit_existierender_beschriftung(self):
        html = suche("seiteSuche()")
        self.assertIn('<label id="s-ort-titel">Ort</label>', html)
        self.assertIn('id="s-ort" role="group" aria-labelledby="s-ort-titel"', html)
        self.assertEqual(re.findall(r'aria-pressed="(true|false)" data-v="([^"]*)"', html), [("true", ""), ("false", "ho"), ("false", "dst")])

    def test_gemerkte_kriterien_bleiben_stehen(self):
        """Zurück vom Tag: Text, Art, Ort und Zeitraum stehen wieder im Formular (keine verlorene Eingabe)."""
        wahl = {"text": 'Team "A"', "art": "urlaub", "ort": "dst", "von": "2026-02-01", "bis": "2026-03-31"}
        html = suche(f"(suchWahl = {json.dumps(wahl)}, seiteSuche())")
        self.assertIn('value="Team &quot;A&quot;"', html)
        self.assertIn('<option value="urlaub" selected>', html)
        self.assertIn('class="on" aria-pressed="true" data-v="dst"', html)
        self.assertIn('value="2026-02-01"', html)
        self.assertIn('value="2026-03-31"', html)

    def test_letztes_ergebnis_wieder_da(self):
        e = {"treffer": [SucheErgebnis.TREFFER], "anzahl": 1, "mehr": False}
        html = suche(f"(suchErgebnis = {json.dumps(e)}, seiteSuche())")
        self.assertIn(">1 Tag gefunden</h2>", html)

    def test_ergebnis_ist_live_region_ohne_eigene_karte(self):
        html = suche("seiteSuche()")
        self.assertIn('<div id="s-ergebnis" aria-live="polite"><div class="card leer">', html)

    def test_nur_ein_ort_ohne_ortswahl(self):
        self.assertNotIn('id="s-ort"', suche("seiteSuche()", konfig={"ho_modus": "nur"}))


SUCHE_DOM = """
const ergebnis = new El("s-ergebnis", {tag: "DIV"});
for (const [id, v] of Object.entries({"s-text": "  Team  ", "s-art": "", "s-von": "2026-01-01", "s-bis": "2026-12-31"})) DOM["#" + id] = new El(id, {value: v});
DOM["#s-ergebnis"] = ergebnis;
const ortKnopf = v => (DOM["#s-ort button.on"] = new El("", {tag: "BUTTON", dataset: {v}}));
"""


@MIT_NODE
class SucheStarten(unittest.TestCase):
    """Suchen: Ort aus der gedrückten Taste, Laden/Ergebnis/Fehler in der Live-Region, Eingaben bleiben, Tage werden antippbar."""

    def lauf(self, ort, antwort):
        """Startet die Suche mit dem Ort und den Antworten des Dienstes und liefert Gesendetes, HTML, Wahl, Beschriftung und Sprung."""
        aufruf = (f"(async () => {{ {SUCHE_DOM} ortKnopf({json.dumps(ort)}); await sucheStarten();"
                  " return {gesendet: GESENDET, html: ergebnis.innerHTML, wahl: suchWahl, beschriftet: BESCHRIFTET, gesprungen: GESPRUNGEN}; })()")
        r = suche(aufruf, {"GET " + p: a for p, a in antwort.items()})
        return {**r, "html": r["html"].replace(" ", " ")}     # festText: feste Leerzeichen in Angaben

    def test_ort_buero_kommt_in_die_abfrage(self):
        r = self.lauf("dst", {"/suche?text=Team&ort=dst&von=2026-01-01&bis=2026-12-31": {"treffer": [], "anzahl": 0, "mehr": False}})
        self.assertEqual(r["gesendet"][0][1], "/suche?text=Team&ort=dst&von=2026-01-01&bis=2026-12-31")
        self.assertEqual(r["wahl"]["ort"], "dst")

    def test_alle_orte_ohne_ort_in_der_abfrage(self):
        r = self.lauf("", {"/suche?text=Team&von=2026-01-01&bis=2026-12-31": {"treffer": [SucheErgebnis.TREFFER], "anzahl": 1, "mehr": False}})
        self.assertNotIn("ort=", r["gesendet"][0][1])
        self.assertIn('data-d="2026-11-17"', r["html"])
        self.assertGreaterEqual(r["beschriftet"], 1)              # Zeilen per Tab erreichbar (role=button)
        self.assertGreaterEqual(r["gesprungen"], 1)               # Tippen/Enter öffnet den Tag

    def test_fehler_als_meldung_und_eingaben_bleiben(self):
        r = self.lauf("ho", {"/suche?text=Team&ort=ho&von=2026-01-01&bis=2026-12-31": "FEHLER:Zeitraum: höchstens 10 Jahre"})
        self.assertIn('role="alert"', r["html"])
        self.assertIn("Zeitraum: höchstens 10 Jahre", r["html"])
        self.assertEqual(r["wahl"], {"text": "Team", "art": "", "ort": "ho", "von": "2026-01-01", "bis": "2026-12-31"})

    def test_laden_als_kleiner_status(self):
        laden = block(lesen("seiten/suche.js"), "async function sucheStarten(")
        self.assertRegex(laden, r'<div class="lade klein" role="status" aria-busy="true" aria-label="[^"]+">')


@MIT_NODE
class EinrichtungFelder(unittest.TestCase):
    """Einrichtung mit dem echten stepper: jedes Label zeigt auf ein Feld, − und + sind benannt, Eingaben überleben Zurück und Weiter."""

    def karte(self, schritt, werte=None, konfig=None):
        """Rendert die Karte „Erster Start“ für den Schritt mit Werten und Regeln und liefert das HTML."""
        aufruf = f"(EINRICHTUNG = {{schritt: {schritt}, pr: {json.dumps(PROFILE)}, werte: {json.dumps(werte or {})}}}, einrichtungKarte())"
        return node("seiten/start.js", aufruf, vorher=VORHER_EINRICHTUNG, konfig=konfig)

    def test_jedes_label_for_hat_ein_feld(self):
        for schritt in (2, 3, 4, 5):
            html = self.karte(schritt)
            with self.subTest(schritt=schritt):
                ziele = re.findall(r'<label for="([^"]+)"', html)
                self.assertTrue(ziele)
                for z in ziele:
                    self.assertRegex(html, rf'<(input|select)[^>]* id="{z}"|<(input|select) id="{z}"')

    def test_stepper_knoepfe_benannt(self):
        for schritt in (3, 4, 5):
            with self.subTest(schritt=schritt):
                html = self.karte(schritt)
                self.assertIn('aria-label="weniger">−</button>', html)
                self.assertIn('aria-label="mehr">+</button>', html)

    def test_eingaben_bleiben_beim_zurueckblaettern(self):
        self.assertIn('id="ei-ws" type="number" inputmode="decimal" step="0.5" min="1" value="37.5"', self.karte(3, {"wochenstunden": "37.5"}))
        self.assertIn('id="ei-grenze" type="number" inputmode="decimal" step="1" min="1" value="60"', self.karte(4, {"ho_grenze": 60}))
        self.assertIn('value="0"', self.karte(5, {"urlaub_tage": 0}))   # 0 Urlaubstage sind eine Eingabe, kein „leer“

    def test_arbeitstage_gruppe_und_haken(self):
        html = self.karte(3, {"arbeitstage": "Mo,Mi"})
        self.assertIn('<label id="ei-tage-titel">Arbeitstage</label>', html)
        self.assertIn('role="group" aria-labelledby="ei-tage-titel"', html)
        self.assertEqual(re.findall(r'value="(\w\w)" checked', html), ["Mo", "Mi"])

    def test_titel_genau_ein_h2_und_fokusziel(self):
        html = self.karte(3)
        self.assertEqual(html.count("<h2"), 1)
        self.assertIn('aria-labelledby="ei-kopf"><h2 id="ei-kopf">', html)
        self.assertIn('id="ei-titel" tabindex="-1"', html)          # einrichtungZeigen setzt den Fokus dorthin

    def test_schritt_0_ohne_schrittzahl(self):
        self.assertNotIn("Schritt ", self.karte(0))

    def test_letzter_schritt_fertig_vorn(self):
        html = self.karte(5)
        knoepfe = re.findall(r'data-klick="(einrichtung\w+)"', html)
        self.assertEqual(knoepfe, ["einrichtungFertig", "einrichtungZurueck", "einrichtungUeberspringen"])
        self.assertIn('class="prim" data-klick="einrichtungFertig"', html)

    def test_ohne_grenze_vier_schritte(self):
        self.assertIn("Schritt 3 von 4", self.karte(3, konfig={"ho_modus": "frei"}))

    def test_merken_und_neu_zeichnen_verliert_nichts(self):
        """einrichtungMerken liest die Felder; die neu gezeichnete Karte zeigt dieselben Werte."""
        dom = ('DOM["#ei-ws"] = new El("ei-ws", {value: " 32.5 "}); ALLE["#ei-tage input:checked"] = [new El("", {value: "Di"}), new El("", {value: "Do"})];'
               f'EINRICHTUNG = {{schritt: 3, pr: {json.dumps(PROFILE)}, werte: {{}}}}; einrichtungMerken();')
        r = node("seiten/start.js", f"(() => {{ {dom} return [EINRICHTUNG.werte, einrichtungKarte()]; }})()", vorher=VORHER_EINRICHTUNG)
        self.assertEqual(r[0], {"wochenstunden": "32.5", "arbeitstage": "Di,Do"})
        self.assertIn('value="32.5"', r[1])
        self.assertEqual(re.findall(r'value="(\w\w)" checked', r[1]), ["Di", "Do"])


JW_DOM = ('const feld = DOM["#jw-tage"] = new El("jw-tage", {value: WERT, max: 15}), box = DOM["#jw-fehler"] = new El("jw-fehler", {tag: "DIV"});'
          'await jahreswechselAnsparen();'
          'return {box: box.innerHTML, ungueltig: feld.getAttribute("aria-invalid"), beschrieben: feld.getAttribute("aria-describedby"),'
          ' fokus: document.activeElement === feld, wert: feld.value, gesendet: GESENDET, gezeigt: GEZEIGT};')


@MIT_NODE
class JahreswechselFehlerAmFeld(unittest.TestCase):
    """Ansparen: Fehler stehen als Alarm am Feld (aria-invalid, aria-describedby), der Fokus geht ins Feld, die Eingabe bleibt."""

    def lauf(self, wert, antwort=None):
        """Lässt das Ansparen mit dem Wert und der Antwort des Dienstes laufen und liefert das Ergebnis mit dem Meldungskasten."""
        dom = JW_DOM.replace("WERT", json.dumps(wert))
        r = node("seiten/start.js", f"(async () => {{ {dom} }})()", {"POST /jahreswechsel/ansparen": antwort} if antwort else {})
        return {**r, "box": r["box"].replace(" ", " ")}       # festText hält Angaben mit festen Leerzeichen zusammen

    def test_keine_zahl(self):
        r = self.lauf("3,5")
        self.assertIn('role="alert"', r["box"])
        self.assertIn("ganze Zahl von 0 bis 15", r["box"])
        self.assertEqual((r["ungueltig"], r["beschrieben"], r["fokus"], r["wert"]), ("true", "jw-fehler", True, "3,5"))
        self.assertEqual(r["gesendet"], [])

    def test_fehler_des_dienstes(self):
        r = self.lauf("40", "FEHLER:Höchstens 15 Tage ansparen")
        self.assertIn("Höchstens 15 Tage ansparen", r["box"])
        self.assertEqual((r["ungueltig"], r["beschrieben"], r["fokus"], r["wert"]), ("true", "jw-fehler", True, "40"))
        self.assertEqual(r["gezeigt"], 0)                          # Seite nicht neu gezeichnet: Eingabe und Meldung bleiben

    def test_erfolg_ohne_fehler(self):
        r = self.lauf("5", {"ok": True})
        self.assertEqual(r["box"], "")
        self.assertEqual(r["gesendet"][0][2], {"tage": 5})
        self.assertEqual(r["gezeigt"], 1)


@MIT_NODE
class VorlageFehler(unittest.TestCase):
    """Vorlage wählen schlägt fehl: Meldung im Kasten, der gedrückte Knopf behält den Fokus und verweist auf sie, der Schritt bleibt."""

    def test_fehler_haengt_am_knopf(self):
        dom = ('const box = DOM["#ei-fehler"] = new El("ei-fehler", {tag: "DIV"}), knopf = new El("", {tag: "BUTTON"}); knopf.focus();'
               f'EINRICHTUNG = {{schritt: 1, pr: {json.dumps(PROFILE)}, werte: {{}}}};'
               'await profilWaehlen("A");'
               'return {box: box.innerHTML, beschrieben: knopf.getAttribute("aria-describedby"), fokus: document.activeElement === knopf, schritt: EINRICHTUNG.schritt};')
        r = node("seiten/start.js", f"(async () => {{ {dom} }})()", {"POST /profile/wahl": "FEHLER:Vorlage unbekannt"}, vorher=VORHER_EINRICHTUNG)
        self.assertIn('role="alert"', r["box"])
        self.assertIn("Vorlage unbekannt", r["box"])
        self.assertEqual((r["beschrieben"], r["fokus"], r["schritt"]), ("ei-fehler", True, 1))


class MonatKnopfreihe(unittest.TestCase):
    """Monat: PDF als Hauptknopf vorn, nur mit Modul; am Handy bleibt ohne PDF keine leere Reihe stehen."""

    def test_pdf_vorn_und_prim(self):
        seite = block(lesen("seiten/monat.js"), "async function seiteMonat(")
        reihe = re.search(r'<div class="knoepfe monat-schnell">(.*?)</div>', seite).group(1)
        self.assertLess(reihe.index("Monats-PDF"), reihe.index("Stempeluhr"))
        self.assertIn('class="btn prim pdf"', reihe)
        self.assertNotIn('class="prim"', reihe.split("Monats-PDF", 1)[1])   # nur ein Hauptknopf

    def test_handy_ohne_pdf_keine_leere_reihe(self):
        """Am Handy sind alle Knöpfe außer PDF verborgen. Ist das Modul PDF aus, bliebe sonst eine leere Reihe mit Abstand stehen."""
        css = lesen("seiten/monat.css").replace(" ", "")
        self.assertRegex(css, r"body\[data-design=handy\]\.monat-schnell:not\(:has\(\.pdf\)\)\{display:none\}")


class HilfeSucheNachP2(unittest.TestCase):
    """Die Hilfe beschreibt die Treffer so, wie die Seite sie zeigt: Tageszeilen mit Zeit, unter Monats-Zwischenzeilen."""

    def test_hilfe_nennt_zeit_und_monate(self):
        text = re.search(r"suche_tage: \{.*", lesen("seiten/hilfe.js")).group(0)
        self.assertIn("Je Tag steht eine Zeile mit Datum, Art oder Ort, Zeit und Anmerkung, nach Monaten gruppiert; ein Tipp darauf öffnet den Tag.", text)


if __name__ == "__main__":
    unittest.main()
