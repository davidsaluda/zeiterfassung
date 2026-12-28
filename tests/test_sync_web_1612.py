# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Web-Sync und Anzeige (Prüfung 16.12.2026): Änderungen gehen vor dem Verbergen hinaus (H1), abgelaufene Anmeldung an der Ablage wird gemeldet (H2),
ein Auslöser während eines Laufs geht nicht verloren (M4), sichtbare Oberfläche prüft alle 90 s die Liste (M2), Seite nur bei neuem HTML neu
zeichnen (Leistung 3), laufende Werte nur beim Minutenwechsel (Leistung 4), Zeit der letzten Synchronisierung an der Wolke (Bedienung 2),
Ergebnis nach dem Sync (Bedienung 3), „zählt live mit“ (Bedienung 11). Die Funktionen laufen in Node mit erfundenen Helfern statt DOM."""
import json
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import lesen  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def funktion(js: str, name: str) -> str:
    """Quelltext der Funktion name samt „async“ bis zur schließenden Klammer in Spalte 0."""
    start = js.index(f"function {name}(")
    if js[start - 6:start] == "async ":
        start -= 6
    return js[start:js.index("\n}", start) + 2]


def zeile(js: str, kopf: str) -> str:
    """Die Zeile, die mit kopf beginnt (Konstante oder einzeilige Funktion)."""
    return next(z for z in js.splitlines() if z.startswith(kopf))


def lauf(*teile: str) -> dict:
    """Führt die Teile als ein async-Programm in Node aus; das letzte Teil gibt mit console.log(JSON) das Ergebnis aus."""
    return node_json("(async () => {\n" + "\n".join(teile) + "\n})().catch(e => { console.error(e); process.exit(1); });", letzte_zeile=True)


class VorDemVerbergen(unittest.TestCase):
    """H1: Wird die Web-App verborgen, während eine Änderung wartet oder Rückgängig offen ist, geht sie sofort hinaus."""

    def setUp(self):
        """Liest grundlage.js."""
        self.g = lesen("grundlage.js")

    def programm(self, plattform="browser", bald=7, rueck="r1", hidden=True, typ="visibilitychange", auto=True, ausstehend=False):
        """Ruft vorDemVerbergen mit Attrappen auf und liefert Aufrufe und BALD danach."""
        return lauf(f"const aufrufe = []; let PLATTFORM = {json.dumps(plattform)}, BALD = {bald}, rueckId = {json.dumps(rueck)}, AUSSTEHEND = {json.dumps(ausstehend)};",
                    f"const document = {{hidden: {json.dumps(hidden)}}}; const autoLokal = () => {json.dumps(auto)};",
                    "const clearTimeout = () => aufrufe.push('stopp');",
                    "const rueckSchliessen = async m => { aufrufe.push('ende:' + m); rueckId = null; };",
                    "const syncNachAenderung = v => aufrufe.push('sync:' + v);",
                    funktion(self.g, "vorDemVerbergen"),
                    f"await vorDemVerbergen({{type: {json.dumps(typ)}}});", "console.log(JSON.stringify({aufrufe, BALD}));")

    @MIT_NODE
    def test_wartende_aenderung_und_rueckgaengig_gehen_sofort(self):
        self.assertEqual(self.programm(), {"aufrufe": ["stopp", "ende:true", "sync:true"], "BALD": 0})

    @MIT_NODE
    def test_uebersprungene_aenderung_geht_vor_dem_verbergen_hinaus(self):
        """Eine Änderung, die ein laufender oder wartender Sync nicht trug (AUSSTEHEND), geht vor dem Verbergen sofort hinaus."""
        self.assertEqual(self.programm(bald=0, rueck=None, ausstehend=True)["aufrufe"], ["stopp", "sync:true"])

    @MIT_NODE
    def test_nur_wartende_aenderung(self):
        self.assertEqual(self.programm(rueck=None)["aufrufe"], ["stopp", "sync:true"])

    @MIT_NODE
    def test_pagehide_auch_wenn_noch_sichtbar(self):
        self.assertEqual(self.programm(hidden=False, typ="pagehide")["aufrufe"], ["stopp", "ende:true", "sync:true"])

    @MIT_NODE
    def test_nichts_ohne_grund(self):
        for fall in ({"bald": 0, "rueck": None, "ausstehend": False}, {"hidden": False}, {"plattform": "server"}, {"auto": False}):
            with self.subTest(fall=fall):
                self.assertEqual(self.programm(**fall)["aufrufe"], [])

    @MIT_NODE
    def test_github_sync_trotz_verborgen(self):
        r = lauf("const aufrufe = []; const document = {hidden: true}; let LETZTER_OFFEN = false, NETZ = false;",
                 "const syncErlaubt = () => true, autoLokal = () => true, ohneNetz = () => false, uebernommenZeigen = () => {}, syncSymbol = () => {};",
                 "const githubNochmal = () => {}, STAFFEL = [], syncOk = () => true, SERVERFEHLER_AB = 500, WIEDERHOLEN_KENNUNG = 'w';",
                 "const api = async (m, p) => { aufrufe.push(m + ' ' + p); return {github: true, passwort: true}; };",
                 funktion(self.g, "githubSync"),
                 "await githubSync(); const still = aufrufe.length; await githubSync(false, true);",
                 "console.log(JSON.stringify({still, aufrufe}));")
        self.assertEqual(r, {"still": 0, "aufrufe": ["GET /abgleich", "POST /abgleich/jetzt"]})

    @MIT_NODE
    def test_sync_nach_aenderung_reicht_verborgen_durch(self):
        r = lauf("const aufrufe = []; let BALD = 9, rueckId = null, KEINE_ABLAGE = false, GITHUB_AUTO = null, AUSSTEHEND = false;",
                 "const githubNochmal = {wartet: () => false}; const githubSync = async (m, v) => { aufrufe.push(['github', m, v]); }; const netzSync = () => aufrufe.push(['netz']); const syncBald = () => aufrufe.push(['bald']);",
                 funktion(self.g, "syncNachAenderung"), funktion(self.g, "githubAutomatisch"),
                 "syncNachAenderung(true); console.log(JSON.stringify({aufrufe, BALD}));")
        self.assertEqual(r, {"aufrufe": [["github", False, True], ["netz"]], "BALD": 0})

    def test_angemeldet_fuer_beide_ereignisse(self):
        a = lesen("anlauf.js")
        self.assertIn("beimSichtwechsel(vorDemVerbergen)", a)
        self.assertIn('addEventListener("pagehide", vorDemVerbergen)', a)


# Attrappen für netzSync: fetch der Ablage nach Vorgabe, api mit festem Stand
NETZ_ATTRAPPEN = """
const aufrufe = []; let NETZ = false, KEINE_ABLAGE = false, ABLAGE_FEHLER = "", netzLaeuft = false, NETZ_NOCHMAL = false, NETZ_LISTE = "", NETZ_EIGENE = "", rueckId = null, LETZTER_OFFEN = false;
const PLATTFORM = "browser", EIGEN = "x", STAFFEL = [], SERVERFEHLER_AB = 500, ABLAGE = "../api/ablage";
let syncErlaubt = () => true; const ohneNetz = () => false, aufPages = () => false, netzFrist = () => undefined, autoLokal = () => true;
const netzNochmal = () => {}; const syncSymbol = s => aufrufe.push(["symbol", s]); const syncSymbolLaden = async () => aufrufe.push(["symbol-laden"]);
const speicher = {l: (k, v) => v, s: () => {}};
const uebernommenZeigen = () => aufrufe.push(["neu"]);
const kopf = h => ({get: k => h[k] ?? null});
"""


class AnmeldungAbgelaufen(unittest.TestCase):
    """H2: 401 des Anmeldedienstes an der Ablage wird gemeldet statt still übergangen."""

    def setUp(self):
        """Liest grundlage.js."""
        self.g = lesen("grundlage.js")

    def netz(self, status, koepfe):
        """netzSync mit einer Ablage, die mit status und koepfe antwortet."""
        return lauf(NETZ_ATTRAPPEN, zeile(self.g, "const KOPF_DIENST"), zeile(self.g, "const ABLAGE_ANMELDUNG"), zeile(self.g, "const ablageAbgelaufen"),
                    "const api = async () => ({passwort: true});",
                    f"const fetch = async () => {{ aufrufe.push(['fetch']); return {{ok: false, status: {status}, headers: kopf({json.dumps(koepfe)})}}; }};",
                    funktion(self.g, "netzSync"),
                    "const r = await netzSync(); console.log(JSON.stringify({r, NETZ, ABLAGE_FEHLER, KEINE_ABLAGE, laden: aufrufe.some(a => a[0] === 'symbol-laden')}));")

    @MIT_NODE
    def test_401_des_anmeldedienstes(self):
        r = self.netz(401, {"X-Zeiterfassung-Anmeldedienst": "anmeldung"})
        self.assertEqual(r["ABLAGE_FEHLER"], "Anmeldung beim Server abgelaufen. Bitte neu anmelden.")
        self.assertTrue(r["NETZ"])
        self.assertTrue(r["laden"])

    @MIT_NODE
    def test_401_ohne_kopf_bleibt_still(self):
        r = self.netz(401, {})
        self.assertEqual((r["ABLAGE_FEHLER"], r["NETZ"]), ("", False))

    @MIT_NODE
    def test_stand_ohne_letzten_lauf_wird_rot(self):
        r = lauf(zeile(self.g, "const ABLAGE_ANMELDUNG"), 'let ABLAGE_FEHLER = ABLAGE_ANMELDUNG;', funktion(self.g, "mitAblageFehler"),
                 lesen("darstellung.js")[lesen("darstellung.js").index("function syncRot("):].split("\n}\n")[0] + "\n}",
                 "const s = mitAblageFehler({konflikte: []}); console.log(JSON.stringify({rot: syncRot(s), text: s.fehler_text, anmelden: s.ablage_anmeldung}));")
        self.assertEqual(r, {"rot": True, "text": "Anmeldung beim Server abgelaufen. Bitte neu anmelden.", "anmelden": True})

    def test_sync_seite_zeigt_anmelden(self):
        d = funktion(lesen("darstellung.js"), "syncKarte")
        self.assertIn("s.ablage_anmeldung ?", d)
        self.assertIn('href="${ANMELDE_SEITE}"', d)
        self.assertIn('const ANMELDE_SEITE = "../";', lesen("grundlage.js"))


class AusloeserNichtVerlieren(unittest.TestCase):
    """M4: Ein Auslöser während eines laufenden netzSync wird danach einmal nachgeholt, nicht bei offenem Rückgängig."""

    @MIT_NODE
    def test_nachholen(self):
        g = lesen("grundlage.js")
        for rueck, erwartet in ((None, 2), ("r1", 1)):
            with self.subTest(rueck=rueck):
                r = lauf(NETZ_ATTRAPPEN, zeile(g, "const KOPF_DIENST"), zeile(g, "const ABLAGE_ANMELDUNG"), zeile(g, "const ablageAbgelaufen"),
                         f"rueckId = {json.dumps(rueck)}; let frei; const tor = new Promise(ok => {{ frei = ok; }}); let n = 0;",
                         "const fetch = async () => { n++; if (n === 1) await tor; return {ok: false, status: 503, headers: kopf({})}; };",
                         funktion(g, "netzSync"),
                         "const erster = netzSync(); await null; const zweiter = await netzSync(); frei(); await erster;",
                         "for (let i = 0; i < 20; i++) await null; console.log(JSON.stringify({n, zweiter, NETZ_NOCHMAL}));")
                self.assertEqual(r, {"n": erwartet, "zweiter": None, "NETZ_NOCHMAL": False})


class ListeAlle90Sekunden(unittest.TestCase):
    """M2: Bei sichtbarer Oberfläche alle 90 s nur die Liste prüfen; synchronisiert wird nur bei einer Änderung."""

    def setUp(self):
        """Liest grundlage.js."""
        self.g = lesen("grundlage.js")

    def test_takt_90_sekunden(self):
        self.assertIn("const SEITE_TAKT = 90000;", self.g)
        self.assertIn("setInterval(ablageListePruefen, SEITE_TAKT)", funktion(self.g, "netzAutomatik"))

    @MIT_NODE
    def test_nur_bei_geaenderter_liste(self):
        for liste, erwartet in (([{"name": "a", "summe": "1"}, {"name": "ich", "summe": "9"}], 0), ([{"name": "a", "summe": "2"}], 1),
                                ([{"name": "a", "summe": "1"}, {"name": "b", "summe": "3"}], 1)):
            with self.subTest(liste=liste):
                r = lauf(NETZ_ATTRAPPEN, zeile(self.g, "const KOPF_DIENST"), zeile(self.g, "const ABLAGE_ANMELDUNG"), zeile(self.g, "const ablageAbgelaufen"),
                         zeile(self.g, "const ablageAbdruck"), "const document = {hidden: false}; let n = 0; const netzSync = () => n++;",
                         "NETZ_EIGENE = 'ich'; NETZ_LISTE = ablageAbdruck([{name: 'a', summe: '1'}], 'ich');",
                         f"const fetch = async () => ({{ok: true, status: 200, headers: kopf({{}}), json: async () => ({{dateien: {json.dumps(liste)}}})}});",
                         funktion(self.g, "ablageListePruefen"), "await ablageListePruefen(); console.log(JSON.stringify({n}));")
                self.assertEqual(r["n"], erwartet)

    @MIT_NODE
    def test_server_gleicht_bei_neuer_datei_sofort_ab(self):
        """Server-Oberfläche: erster Blick nur merken, gleiche Liste nichts, neue Datei eines Geräts sofort POST /abgleich/jetzt."""
        r = lauf(zeile(self.g, "const ablageAbdruck"), zeile(self.g, "let SERVER_LISTE"),
                 zeile(self.g, "let SERVER_OHNE_LISTE"), "const PLATTFORM = 'server', document = {hidden: false}, DEMO = null, SERVERFEHLER_AB = 500; const syncErlaubt = () => true, ohneNetz = () => false, netzFrist = () => undefined, modulAn = () => true;",
                 "let liste = [{name: 'a', summe: '1'}]; const aufrufe = []; const syncSymbol = () => {};",
                 "const fetch = async () => ({ok: true, json: async () => ({dateien: liste})}); const api = async (m, p, b) => { aufrufe.push([m, p, b]); return {}; };",
                 funktion(self.g, "serverListePruefen"),
                 "await serverListePruefen(); await serverListePruefen(); liste = [...liste, {name: 'b', summe: '2'}]; await serverListePruefen();",
                 "console.log(JSON.stringify(aufrufe));")
        self.assertEqual(r, [["POST", "/abgleich/jetzt", {"automatik": True}]])

    @MIT_NODE
    def test_server_ohne_ablage_fragt_nicht_weiter(self):
        """Lehnt die Ablage ab (Sync aus: 403), fragt die Seite bis zum Neuladen nicht mehr (kein Fehler alle 90 s in der Konsole)."""
        r = lauf(zeile(self.g, "const ablageAbdruck"), zeile(self.g, "let SERVER_LISTE"), zeile(self.g, "let SERVER_OHNE_LISTE"),
                 "const PLATTFORM = 'server', document = {hidden: false}, DEMO = null, SERVERFEHLER_AB = 500; const syncErlaubt = () => true, ohneNetz = () => false, netzFrist = () => undefined, modulAn = () => true;",
                 "let n = 0; const fetch = async () => { n++; return {ok: false, status: 403}; }; const api = async () => ({}), syncSymbol = () => {};",
                 funktion(self.g, "serverListePruefen"), "await serverListePruefen(); await serverListePruefen(); console.log(JSON.stringify({n}));")
        self.assertEqual(r, {"n": 1})

    def test_server_takt_nutzt_die_liste(self):
        self.assertIn("setInterval(seiteNeuPruefen, SEITE_TAKT)", funktion(self.g, "syncStart"))
        self.assertIn("await serverListePruefen(); seiteAktuellHalten();", funktion(self.g, "seiteNeuPruefen"))

    @MIT_NODE
    def test_verborgen_oder_ohne_ersten_lauf_nichts(self):
        for vorher in ("document.hidden = true;", "NETZ_EIGENE = '';", "syncErlaubt = () => false;"):   # Modul während der Sitzung aus
            with self.subTest(vorher=vorher):
                r = lauf(NETZ_ATTRAPPEN, zeile(self.g, "const KOPF_DIENST"), zeile(self.g, "const ABLAGE_ANMELDUNG"), zeile(self.g, "const ablageAbgelaufen"),
                         zeile(self.g, "const ablageAbdruck"), "const document = {hidden: false}; let n = 0, f = 0; const netzSync = () => n++;",
                         "NETZ_EIGENE = 'ich';", vorher, "const fetch = async () => { f++; return {ok: true, json: async () => ({dateien: [{name: 'z', summe: '1'}]})}; };",
                         funktion(self.g, "ablageListePruefen"), "await ablageListePruefen(); console.log(JSON.stringify({n, f}));")
                self.assertEqual(r, {"n": 0, "f": 0})


# Attrappe für #inhalt: innerHTML setzen zählt, firstChild wechselt bei jedem Schreiben
INHALT_ATTRAPPE = """
let geschrieben = 0;
const inhalt = {_h: "", firstChild: null, get innerHTML() { return this._h; }, set innerHTML(v) { this._h = v; this.firstChild = {}; geschrieben++; }};
const $ = () => inhalt; const beschriften = () => {}; const document = {activeElement: null};
"""


class NurBeiNeuemHtml(unittest.TestCase):
    """Leistung 3: Hintergrund-Neuzeichnen schreibt die Seite nur, wenn sich ihr HTML geändert hat oder jemand den Inhalt ersetzt hat."""

    @MIT_NODE
    def test_gleiches_html_bleibt_stehen(self):
        g = lesen("grundlage.js")
        r = lauf(INHALT_ATTRAPPE, funktion(g, "fokusMarke"), funktion(g, "fokusZurueck"), funktion(g, "inhaltSetzen"),
                 "const a = inhaltSetzen('<p>1</p>', true), b = inhaltSetzen('<p>1</p>', true), c = inhaltSetzen('<p>2</p>', true);",
                 "inhalt.firstChild = {}; const d = inhaltSetzen('<p>2</p>', true); const e = inhaltSetzen('<p>2</p>', false);",
                 "console.log(JSON.stringify({a, b, c, d, e, geschrieben}));")
        self.assertEqual(r, {"a": True, "b": False, "c": True, "d": True, "e": True, "geschrieben": 4})

    @MIT_NODE
    def test_fokus_bleibt_beim_neuzeichnen_am_gegenstueck(self):
        """Der Fokus in #inhalt geht an das neu gezeichnete Gegenstück (Kennung oder Aktion), sonst an die Überschrift, im Hintergrund an keine."""
        g = lesen("grundlage.js")
        attrappe = """
const CSS = {escape: s => String(s)}; const TEXTFELD = "textfeld";
const gesucht = []; let fokus = [];
const el = (extra = {}) => ({dataset: {}, id: "", classList: [], tagName: "DIV", focus() { if (!this.verborgen) { fokus.push(this.name); document.activeElement = this; } }, ...extra});
const titel = el({name: "titel"}); const ziel = el({name: "ziel", matches: () => ziel.textfeld}), verborgen = el({name: "verborgen", verborgen: true});
const inhalt2 = {contains: e => e && e.im, querySelectorAll: s => s === "#mehrfach" ? [1, 2] : [1], querySelector(s) { gesucht.push(s); return s === "#ok" || s === "button.prim.pl-neu" || s === '[data-klick="plan"][data-arg="[1]"]' ? ziel : s === "#leiste" ? verborgen : null; }};
"""
        lauf_ = lambda aktiv, hintergrund, vorher="": lauf(attrappe, funktion(g, "fokusMarke"), funktion(g, "fokusZurueck"),
            f"const $ = s => s === '#titel' ? titel : inhalt2; const document = {{activeElement: {aktiv}}}; {vorher} const m = fokusMarke(inhalt2); fokusZurueck(inhalt2, m, {hintergrund});"
            "console.log(JSON.stringify({m, fokus, gesucht}));")
        self.assertEqual(lauf_("el({im: true, id: 'ok'})", "false")["fokus"], ["ziel"])                                 # Kennung
        r = lauf_("el({im: true, dataset: {klick: 'plan', arg: '[1]'}})", "false")
        self.assertEqual((r["m"], r["fokus"]), ('[data-klick="plan"][data-arg="[1]"]', ["ziel"]))                          # Aktion mit Wert
        r = lauf_("el({im: true, tagName: 'BUTTON', classList: ['prim', 'pl-neu']})", "false")
        self.assertEqual((r["m"], r["fokus"]), ("button.prim.pl-neu", ["ziel"]))                                           # nur Art und Klassen (Knopf ohne Kennung)
        self.assertEqual(lauf_("el({im: true, id: 'mehrfach'})", "false")["m"], "")                                        # mehrdeutig: kein Ausdruck
        self.assertEqual(lauf_("el({im: true, id: 'weg'})", "false")["fokus"], ["titel"])                                  # Gegenstück fehlt: Überschrift
        self.assertEqual(lauf_("el({im: true, id: 'leiste'})", "false")["fokus"], ["titel"])                              # Gegenstück verborgen: Überschrift
        self.assertEqual(lauf_("el({im: true, id: 'weg'})", "true")["fokus"], [])                                          # Hintergrund: nie Fokus nehmen
        self.assertEqual(lauf_("el({im: true, id: 'ok'})", "true")["fokus"], ["ziel"])                                     # Hintergrund, Knopf: Fokus bleibt am Gegenstück
        self.assertEqual(lauf_("el({im: true, id: 'ok'})", "true", "ziel.textfeld = true;")["fokus"], [])                  # Hintergrund, Textfeld: Einfügemarke ginge verloren, nichts anfassen
        self.assertEqual(lauf_("el({im: true, id: 'ok'})", "false", "ziel.textfeld = true;")["fokus"], ["ziel"])          # bei Bedienung: Textfeld bekommt den Fokus
        self.assertEqual(lauf_("el({im: true})", "false")["fokus"], ["titel"])                                             # Element ohne Kennung und Aktion: Überschrift
        self.assertEqual(lauf_("el({im: false})", "false")["fokus"], [])                                                   # Fokus außerhalb von #inhalt

    def test_neu_zeichnen_nutzt_es(self):
        g = lesen("grundlage.js")
        self.assertIn("zeigen(false, true)", funktion(g, "neuZeichnen"))
        self.assertIn("inhaltSetzen(", funktion(g, "zeigen"))

    @MIT_NODE
    def test_suche_bindet_bei_gleichem_dom_nicht_doppelt(self):
        """Bleibt der DOM stehen, läuft window.nachher trotzdem: Zuhörer dürfen sich nicht ansammeln (ein Enter, eine Suche)."""
        from test_ui_abwesenheit import node as seite_node
        vorher = """var hashTeile = () => ["suche"]; const artBinden = () => {}; zeitTagSprung = () => {};
const EL = {}; const $ = sel => EL[sel] ??= {zu: {}, addEventListener(t, f) { (this.zu[t] ??= new Set()).add(f); }};
const feuern = (sel, t, ev) => { const e = $(sel); for (const f of e.zu[t] || []) f(ev); e["on" + t]?.(ev); };
const N = {suche: 0, markieren: 0, waehlen: 0}; sucheStarten = () => N.suche++; sucheZeitraumMarkieren = () => N.markieren++;
sucheZeitraumWaehlen = () => N.waehlen++;"""
        r = seite_node("seiten/suche.js", """(async () => { await seiteSuche(); window.nachher(); window.nachher();
  feuern("#s-text", "keydown", {key: "Enter", preventDefault() {}}); feuern("#s-von", "change", {});
  const knopf = {target: {closest: () => ({dataset: {v: "x"}})}};
  feuern("#s-ort", "click", knopf); feuern("#s-zeitraum", "click", knopf); feuern("#s-ergebnis", "click", knopf); return N; })()""", vorher=vorher)
        self.assertEqual(r, {"suche": 2, "markieren": 1, "waehlen": 2})


class NurBeimMinutenwechsel(unittest.TestCase):
    """Leistung 4: Die laufenden Werte zeichnet der Sekundentakt nur beim Wechsel der Minute; der Pausen-Hinweis zählt jede Sekunde."""

    @MIT_NODE
    def test_takt(self):
        """Gezählt wird die Minute seit dem Beginn, nicht der Wert: Er steht bei Kappzeit oder einer Uhr seit gestern still, gezeichnet wird trotzdem."""
        a = lesen("anlauf.js")
        r = lauf("const aufrufe = []; let min = 5; const document = {hidden: false}; const stempelDaten = {laeuft: true};",
                 "const tagWechselPruefen = () => {}, regelzeitPruefen = () => {}, uhr = () => '', $ = () => null;",
                 "let sek = 300, lm = 0; const stempelSekunden = () => sek++; const laufendeMinuten = () => lm, laufendesKonto = () => 0;",
                 "const gleitzeitLaufend = () => aufrufe.push('alles'), pflichtHinweisLaufend = () => aufrufe.push('pause');",
                 zeile(lesen("grundlage.js"), "let LAUFEND_STAND"), funktion(a, "sekundenTakt"),
                 "sekundenTakt(); sekundenTakt(); sekundenTakt(); sek = 360; sekundenTakt(); LAUFEND_STAND = ''; sekundenTakt(); lm = 1; sekundenTakt();",
                 "console.log(JSON.stringify(aufrufe));")
        self.assertEqual(r, ["alles", "pause", "pause", "alles", "alles", "alles"])   # zuletzt: Wert kippt ohne neue Minute seit Beginn

    def test_neue_seite_setzt_zurueck(self):
        self.assertIn('LAUFEND_STAND = ""', funktion(lesen("grundlage.js"), "zeigen"))


class SyncZeitAnDerWolke(unittest.TestCase):
    """Bedienung 2 und 3: Ein Tipp auf die Wolke öffnet die Seite; danach sagt die Seite das Ergebnis."""

    def setUp(self):
        """Liest grundlage.js."""
        self.g = lesen("grundlage.js")

    def test_keine_zeit_an_der_wolke(self):
        """Seit 20.12.2026 steht keine Zeit unter der Wolke (verwirrte); der Stand steht nur im Namen des Knopfs."""
        for rest in ("syncZeitAnzeige", "syncZeitEinpassen", "SYNC_ALT_MS", "sync-zeit", "textBreite"):
            with self.subTest(rest=rest):
                self.assertNotIn(rest, self.g)
                self.assertNotIn(rest, lesen("grundlage.css"))
        self.assertIn("Synchronisiert ${zeitpunktText(l.zeit)}, antippen für den Stand", funktion(self.g, "wolkeFaerben"))

    def test_tipp_oeffnet_die_seite(self):
        tippen = zeile(self.g, "function syncSymbolTippen")
        self.assertIn('location.hash = "#/sync"', tippen)
        self.assertNotIn("/abgleich/jetzt", tippen)
        self.assertNotIn("antippen zum Synchronisieren", self.g)

    @MIT_NODE
    def test_ergebnis_text(self):
        from webtext import block
        r = lauf("const anzahlText = (n, eins, viele) => n === 1 ? eins : `${n} ${viele}`;", block(lesen("darstellung.js"), "function syncErgebnisText("),
                 "const f = n => syncErgebnisText({ok: true, uebernommen: n});",
                 "console.log(JSON.stringify([f(0), f(1), f(2), f(undefined)]));")
        self.assertEqual(r, ["Synchronisiert. Nichts Neues.", "Synchronisiert. Eine Änderung übernommen.", "Synchronisiert. 2 Änderungen übernommen.",
                             "Synchronisiert. Nichts Neues."])

    def test_seite_nutzt_ergebnis(self):
        s = funktion(lesen("seiten/sync.js"), "syncJetzt")
        self.assertIn("syncErgebnisText", s)
        self.assertNotIn('"Synchronisiert."', s)


class ZaehltLiveMit(unittest.TestCase):
    """Bedienung 11: sichtbarer Text „zählt live mit“ statt „läuft mit“."""

    def test_text(self):
        self.assertIn(">zählt live mit<", lesen("index.html"))
        self.assertNotIn("läuft mit", lesen("index.html"))
        self.assertIn("„zählt live mit“", lesen("seiten/hilfe.js"))


class HilfeSyncSymbol(unittest.TestCase):
    """Bedienung 2 und 3, H2, M2 in der Hilfe: eigener kurzer Abschnitt zum Sync-Symbol statt einer Semikolon-Kette im Abschnitt „sync“."""

    def test_eigener_abschnitt(self):
        from test_hilfe import abschnitt, hilfe
        html = hilfe(plattform="browser")["html"]
        neu, alt = abschnitt(html, "sync_symbol"), abschnitt(html, "sync")
        for satz in ("Antippen öffnet die Seite Synchronisieren", "Nichts Neues", "Web-App vom eigenen Server zeigen Neues anderer Geräte nach wenigen Sekunden", "Anmelden",
                     "Gelb heißt: „Automatisch synchronisieren“ ist an, der letzte Sync ist länger als 15 Minuten her"):
            with self.subTest(satz=satz):
                self.assertIn(satz, neu)
                self.assertNotIn(satz, alt)
        self.assertEqual(abschnitt(hilfe(plattform="browser", konfig={"module_aus": ["abgleich"]})["html"], "sync_symbol"), "")


MIN = 60000


class WolkeWartet(unittest.TestCase):
    """Entscheidung des Entwicklers 20.12.2026: Takt 10 Minuten, die Wolke wird gelb („wartet“), wenn der letzte erfolgreiche Sync länger her ist
    als ein Takt plus Toleranz (1,5 × Takt = 15 Minuten). Nie gelb bei ausgeschalteter Automatik, ohne Lauf, bei nachgehender Uhr und kurz nach dem
    Öffnen oder Zurückkehren (der Sync dabei läuft gerade)."""

    def setUp(self):
        """Liest grundlage.js."""
        self.g = lesen("grundlage.js")

    def wartet(self, alter_min, ok=True, auto=True, sichtbar_min=60, zeit=None) -> bool:
        """syncWartet für einen Lauf vor alter_min Minuten (jetzt fest), sichtbar seit sichtbar_min Minuten."""
        letzter = "undefined" if alter_min is None else json.dumps({"ok": ok, "zeit": zeit or f"__ZEIT__"})
        return lauf(zeile(self.g, "const SYNC_TAKT"), zeile(self.g, "const ZURUECK_ABSTAND_MS"), zeile(self.g, "const SYNC_WARTET_MS"),
                    zeile(self.g, "const WOLKE_RUHE_MS"), funktion(self.g, "syncWartet"),
                    "const jetzt = Date.UTC(2033, 4, 2, 9, 0);",
                    f"const l = {letzter}; if (l && l.zeit === '__ZEIT__') l.zeit = new Date(jetzt - {alter_min or 0} * {MIN}).toISOString();",
                    f"console.log(JSON.stringify(syncWartet(l, {json.dumps(auto)}, jetzt, jetzt - {sichtbar_min} * {MIN})));")

    def test_konstanten(self):
        """Takt 10 Minuten, Gelb-Schwelle aus dem Takt abgeleitet (nicht doppelt festgelegt), Ruhe nach dem Öffnen eine Minute."""
        self.assertEqual(zeile(self.g, "const SYNC_TAKT").split("=")[1].split(";")[0].strip(), "600000")
        self.assertIn("SYNC_TAKT * 1.5", zeile(self.g, "const SYNC_WARTET_MS"))
        self.assertIn("ZURUECK_ABSTAND_MS", zeile(self.g, "const WOLKE_RUHE_MS"))

    @MIT_NODE
    def test_grenzfaelle(self):
        """Genau 10 und 15 Minuten grün, 16 Minuten gelb; kein Lauf, Fehlschlag, Automatik aus, nachgehende Uhr und kurz nach dem Zurückkehren grün."""
        faelle = {"10 min": (self.wartet(10), False), "15 min": (self.wartet(15), False), "15:01": (self.wartet(15.02), True),
                  "16 min": (self.wartet(16), True), "1 Tag": (self.wartet(24 * 60), True), "kein Lauf": (self.wartet(None), False),
                  "fehlgeschlagen": (self.wartet(16, ok=False), False), "Automatik aus": (self.wartet(16, auto=False), False),
                  "Uhr geht nach": (self.wartet(-30), False), "kaputte Zeit": (self.wartet(16, zeit="kaputt"), False),
                  "eben zurück": (self.wartet(40, sichtbar_min=0.5), False), "seit 1 min zurück": (self.wartet(40, sichtbar_min=1), True)}
        for name, (ist, soll) in faelle.items():
            with self.subTest(fall=name):
                self.assertIs(ist, soll)

    def test_minutentakt_faerbt_ohne_netz(self):
        """Die offene App wird ohne neuen Sync gelb: der Minutentakt färbt nur (kein Neuzeichnen, kein Flackern), nicht bei verborgener App."""
        takt = funktion(self.g, "syncWolkeLaufend")
        self.assertIn("document.hidden", takt)
        self.assertIn("wolkeFaerben(", takt)
        self.assertNotIn("innerHTML", takt)
        self.assertIn("setInterval(syncWolkeLaufend, SYNC_STATUS_TAKT)", lesen("anlauf.js"))

    def test_gelb_sagt_wartet(self):
        """Gelb nennt im Namen der Wolke den letzten Sync und dass der nächste bald läuft (keine Zeit unter der Wolke); CSS-Farbe über --gelb."""
        f = funktion(self.g, "wolkeFaerben")
        self.assertIn("Letzter Sync ${zeitpunktText(l.zeit)}, wartet auf den nächsten Sync, antippen für den Stand", f)
        self.assertIn('"sync-alt"', f)
        self.assertIn("#sync-symbol.sync-alt::after{background:var(--gelb)}", lesen("grundlage.css"))


if __name__ == "__main__":
    unittest.main()
