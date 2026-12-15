# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Debugging 29.11.2026, einhändig): unabhängig vom Team geschrieben, prüfen das Verhalten von außen.

Tastenkürzel K, G, P und ? (Grenzfälle der Tasten, Schalter je Gerät, Reihenfolge im keydown-Handler, Übersicht ohne Stempeluhr)
und die Stempel-Taste in der Pause (Pause von gestern, Jahreswechsel, Schaltjahr, kaputter Merker). Die Funktionen laufen in Node
mit erfundenen Helfern statt DOM; keine Routen, kein Server, keine Datenbank."""
import json
import shutil
import sys
import os
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def node(programm: str):
    """Führt programm in Node aus und gibt die letzte Zeile der Ausgabe als JSON zurück; AssertionError mit stderr bei Fehler."""
    return node_json(programm, letzte_zeile=True)


def zeile(js: str, kopf: str) -> str:
    """Die eine Zeile in Spalte 0, die mit kopf beginnt (einzeilige Konstante oder Funktion); ValueError, wenn sie fehlt."""
    for z in js.splitlines():
        if z.startswith(kopf):
            return z
    raise ValueError(f"keine Zeile mit {kopf!r}")


def anweisung(js: str, kopf: str) -> str:
    """Anweisung ab kopf bis zum ersten Semikolon am Zeilenende (auch über mehrere Zeilen); ValueError, wenn kopf fehlt."""
    ab = js.index(kopf)
    return js[ab:js.index(";\n", ab) + 1]


def stempeluhr() -> str:
    """Quelltext von stempeluhr.js."""
    return lesen("stempeluhr.js")


def speicher_js(werte: dict, gesperrt: bool = False) -> str:
    """Der echte speicher aus grundlage.js über einem erfundenen localStorage mit werte; gesperrt: jeder Zugriff wirft (privates Fenster)."""
    g = lesen("grundlage.js")
    zugriff = "() => { throw new Error('gesperrt'); }" if gesperrt else None
    ls = (f"const localStorage = {{getItem: {zugriff}, setItem: {zugriff}}};" if gesperrt else
          f"const __ls = {json.dumps(werte)}; const localStorage = {{getItem: k => k in __ls ? __ls[k] : null, setItem: (k, v) => {{ __ls[k] = String(v); }}}};")
    return "\n".join([ls, 'const EIGEN = "";', block(g, "const speicher = {")])


def aktion(ereignis: dict, an: bool = True):
    """kuerzelAktion für ein erfundenes keydown-Ereignis; fehlende Felder sind false, key darf fehlen."""
    js = stempeluhr()
    e = {"repeat": False, "ctrlKey": False, "altKey": False, "metaKey": False, "shiftKey": False, **ereignis}
    return node("\n".join([zeile(js, "const KUERZEL_UEBERSICHT"), zeile(js, "const STEMPEL_TASTEN"), block(js, "function kuerzelAktion("),
                           f"console.log(JSON.stringify(kuerzelAktion({json.dumps(e)}, {json.dumps(an)})));"]))


@MIT_NODE
class KuerzelTastenGrenzen(unittest.TestCase):
    """Welche Taste ein Kürzel ist: auch bei seltenen Ereignissen ohne Absturz, nie mit AltGr, Großbuchstabe wie klein."""

    def test_ereignis_ohne_key_ist_kein_kuerzel_und_wirft_nicht(self):
        # Chrome schickt beim automatischen Ausfüllen keydown ohne key; ein Fehler im Handler landete in der Konsole
        self.assertEqual(aktion({}), "")

    def test_unbekannte_und_tote_tasten(self):
        for taste in ("Unidentified", "Dead", "Process", "ß", "ä", "Shift", "Control"):
            self.assertEqual(aktion({"key": taste}), "", taste)

    def test_altgr_ist_kein_kuerzel(self):
        # AltGr meldet Strg und Alt zugleich
        self.assertEqual(aktion({"key": "?", "ctrlKey": True, "altKey": True}), "")
        self.assertEqual(aktion({"key": "k", "ctrlKey": True, "altKey": True}), "")

    def test_grossbuchstabe_ohne_umschalt_feststelltaste(self):
        self.assertEqual(aktion({"key": "G"}), "g")
        self.assertEqual(aktion({"key": "P"}), "p")

    def test_fragezeichen_ohne_umschalt_andere_tastatur(self):
        self.assertEqual(aktion({"key": "?"}), "uebersicht")

    def test_gehaltenes_fragezeichen(self):
        self.assertEqual(aktion({"key": "?", "shiftKey": True, "repeat": True}), "")

    def test_n_und_t_bleiben_bei_ihren_handlern(self):
        for taste in ("n", "N", "t", "T"):
            self.assertEqual(aktion({"key": taste}), "", taste)


# Erfundener Link „Tastenkürzel“ der Fußzeile: merkt sich title und aria-keyshortcuts (kuerzelLinkSetzen).
LINK_JS = ("const link = {a: {title: 'alt', 'aria-keyshortcuts': 'alt'}, set title(t) { this.a.title = t; }, setAttribute(n, w) { this.a[n] = w; },"
           " removeAttribute(n) { delete this.a[n]; }}; const $ = s => s === '.fuss-kuerzel button' ? link : null;")


def schalter(programm: str, werte: dict, gesperrt: bool = False):
    """Läuft programm mit kuerzelAn und kuerzelLinkSetzen (stempeluhr.js), kuerzelSchalten (einstellungen_aussehen.js) und dem echten speicher."""
    js, aus = stempeluhr(), lesen("seiten/einstellungen_aussehen.js")
    return node("\n".join([speicher_js(werte, gesperrt), LINK_JS, zeile(js, "const KUERZEL = "), zeile(js, "const KUERZEL_LINK_TITEL"),
                           zeile(js, "const kuerzelAn"), block(js, "function kuerzelLinkSetzen("), block(aus, "function kuerzelSchalten("), programm]))


@MIT_NODE
class KuerzelSchalter(unittest.TestCase):
    """Schalter je Gerät: ab Werk an, nur „aus“ schaltet ab, gesperrter Speicher lässt sie an."""

    def test_ab_werk_an(self):
        self.assertTrue(schalter("console.log(JSON.stringify(kuerzelAn()));", {}))

    def test_aus_gespeichert(self):
        self.assertFalse(schalter("console.log(JSON.stringify(kuerzelAn()));", {"ho_kuerzel": "aus"}))

    def test_unbekannter_wert_gilt_als_an(self):
        self.assertTrue(schalter("console.log(JSON.stringify(kuerzelAn()));", {"ho_kuerzel": "vielleicht"}))

    def test_aus_und_wieder_an(self):
        self.assertEqual(schalter("const r = []; kuerzelSchalten(false); r.push(kuerzelAn()); kuerzelSchalten(true); r.push(kuerzelAn());"
                                  "console.log(JSON.stringify(r));", {}), [False, True])

    def test_fusszeilen_link_folgt_dem_schalter(self):
        """Aus: Link ohne title und aria-keyshortcuts (kein angekündigtes Kürzel, das nicht wirkt); an: „?“ wieder da."""
        self.assertEqual(schalter("const r = []; kuerzelSchalten(false); r.push({...link.a}); kuerzelSchalten(true); r.push({...link.a});"
                                  "console.log(JSON.stringify(r));", {}),
                         [{}, {"title": "Tastenkürzel (?)", "aria-keyshortcuts": "?"}])

    def test_gesperrter_speicher_wirft_nicht(self):
        self.assertTrue(schalter("kuerzelSchalten(false); console.log(JSON.stringify(kuerzelAn()));", {}, gesperrt=True))


def taste(lage: dict):
    """kuerzelTaste mit erfundenen Helfern; lage = {key, shiftKey, an, stempel, einrichtung}. Rückgabe {ergebnis, verhindert, aufruf}."""
    js = stempeluhr()
    e = {"key": lage.get("key", ""), "shiftKey": lage.get("shiftKey", False), "repeat": False, "ctrlKey": False, "altKey": False, "metaKey": False}
    return node("\n".join([
        zeile(js, "const KUERZEL_UEBERSICHT"), zeile(js, "const STEMPEL_TASTEN"), block(js, "function kuerzelAktion("),
        f"const L = {json.dumps(lage)}; let aufruf = null, verhindert = false;",
        "const kuerzelAn = () => L.an !== false, modulAn = n => n === 'stempel' ? L.stempel !== false : true;",
        "const $ = s => s === '#einrichtung' && L.einrichtung ? {} : null;",
        "const kuerzelUebersicht = () => { aufruf = 'uebersicht'; }, stempelKuerzel = t => { aufruf = t; };",
        block(js, "function kuerzelTaste("),
        f"const e = {json.dumps(e)}; e.preventDefault = () => {{ verhindert = true; }};",
        "const ergebnis = kuerzelTaste(e); console.log(JSON.stringify({ergebnis, verhindert, aufruf}));"]))


@MIT_NODE
class KuerzelTaste(unittest.TestCase):
    """Ein Kürzel greift nur, wenn es passt; sonst bleibt die Taste unberührt (kein preventDefault, nichts geöffnet)."""

    def test_k_oeffnet_stempeluhr(self):
        self.assertEqual(taste({"key": "k"}), {"ergebnis": True, "verhindert": True, "aufruf": "k"})

    def test_in_der_einrichtung_nichts(self):
        self.assertEqual(taste({"key": "g", "einrichtung": True}), {"ergebnis": False, "verhindert": False, "aufruf": None})
        self.assertEqual(taste({"key": "?", "shiftKey": True, "einrichtung": True}), {"ergebnis": False, "verhindert": False, "aufruf": None})

    def test_ohne_stempeluhr_kein_kgp(self):
        for t in "kgp":
            self.assertEqual(taste({"key": t, "stempel": False}), {"ergebnis": False, "verhindert": False, "aufruf": None}, t)

    def test_ohne_stempeluhr_uebersicht_geht(self):
        self.assertEqual(taste({"key": "?", "shiftKey": True, "stempel": False}), {"ergebnis": True, "verhindert": True, "aufruf": "uebersicht"})

    def test_abgeschaltet_nichts(self):
        self.assertEqual(taste({"key": "p", "an": False}), {"ergebnis": False, "verhindert": False, "aufruf": None})


def handler(lage: dict) -> dict:
    """Der echte keydown-Handler aus anlauf.js mit erfundenem DOM; lage = {key, fokus (tagName), blatt (offen), ctrlKey}.
    Rückgabe: {kuerzel: kuerzelTaste aufgerufen, n: heuteEintragen-Weg erreicht}."""
    a = lesen("anlauf.js")
    return node("\n".join([
        f"const L = {json.dumps(lage)}; let kuerzel = false, n = false, h = null;",
        "const fokus = {tagName: L.fokus || 'BUTTON', matches: () => false, closest: () => null};",
        "const document = {activeElement: fokus, addEventListener: (typ, f) => { if (typ === 'keydown') h = f; }};",
        "const $ = s => s === '#blatt' ? {classList: {contains: k => k === 'auf' && !!L.blatt}} : null;",
        "const TIPPBAR = 'button', blattZu = () => {}, rueckTaste = () => false, rasterTaste = () => false, zeitTaste = () => false;",
        "const enterImBlatt = () => false;",                              # Enter im Blatt prüft test_tagblatt_bedienen
        "const seitenName = () => 'start', zuHeute = () => {}, heuteEintragen = () => {};",
        "const zeitVerwerfenOk = () => { n = true; return Promise.resolve(false); };",
        "const kuerzelTaste = e => { kuerzel = true; return /^[kgp?]$/i.test(e.key); };",
        block(a, 'document.addEventListener("keydown", e => {'),
        "h({key: L.key, repeat: false, ctrlKey: !!L.ctrlKey, altKey: false, metaKey: false, shiftKey: false, preventDefault() {}});",
        "console.log(JSON.stringify({kuerzel, n}));"]))


@MIT_NODE
class KeydownReihenfolge(unittest.TestCase):
    """Im Eingabefeld und bei offenem Blatt erreicht keine Taste die Kürzel; ein Kürzel beendet den Handler vor N."""

    def test_eingabefelder_schuetzen(self):
        for feld in ("INPUT", "TEXTAREA", "SELECT"):
            self.assertEqual(handler({"key": "k", "fokus": feld}), {"kuerzel": False, "n": False}, feld)

    def test_offenes_blatt_schuetzt(self):
        self.assertEqual(handler({"key": "g", "blatt": True}), {"kuerzel": False, "n": False})

    def test_auf_einem_knopf_greift_das_kuerzel(self):
        self.assertEqual(handler({"key": "p"}), {"kuerzel": True, "n": False})

    def test_n_kommt_weiter_an(self):
        self.assertEqual(handler({"key": "n"}), {"kuerzel": True, "n": True})


def fokus(vorhanden: list, t: str):
    """stempelKuerzel(t) mit erfundenem Blatt, in dem nur die Knöpfe vorhanden stehen; Rückgabe: Selektor des fokussierten Knopfs oder None."""
    js = stempeluhr()
    return node("\n".join([
        zeile(js, "const STEMPEL_TASTEN"), f"const da = {json.dumps(vorhanden)}; let fokus = null, offen = false;",
        "const stempelBlatt = async () => { offen = true; };",
        "const $ = s => { const k = s.replace('#blatt.auf ', ''); return offen && da.includes(k) ? {focus: () => { fokus = k; }} : null; };",
        block(js, "async function stempelKuerzel("),
        f"stempelKuerzel({json.dumps(t)}).then(() => console.log(JSON.stringify(fokus)));"]))


@MIT_NODE
class KuerzelFokus(unittest.TestCase):
    """Der Fokus landet erst nach dem Öffnen des Blatts auf dem passenden Knopf; gebucht wird nicht."""

    def test_k_ohne_pause_auf_kommen(self):
        self.assertEqual(fokus(["#s-start", "#s-hand"], "k"), "#s-start")

    def test_k_in_der_pause_auf_weiter(self):
        self.assertEqual(fokus(["#w-ok"], "k"), "#w-ok")

    def test_p_bei_laufender_uhr_auf_pause(self):
        self.assertEqual(fokus(["#s-stop", "#s-pausieren", "#s-weg"], "p"), "#s-pausieren")

    def test_p_in_der_pause_auf_weiter(self):
        self.assertEqual(fokus(["#w-ok"], "p"), "#w-ok")

    def test_g_ohne_laufende_uhr_ohne_ziel_wirft_nicht(self):
        self.assertIsNone(fokus(["#s-start"], "g"))

    def test_p_bei_vergessenem_gehen_ohne_pause_knopf(self):
        # „Gehen vergessen“: das Blatt hat kein #s-pausieren; der Fokus bleibt, nichts wird gebucht
        self.assertIsNone(fokus(["#s-stop", "#s-weg"], "p"))


def uebersicht(stempel: bool, weg_text: str = "Einstellungen › Aussehen") -> str:
    """HTML des Blatts „Tastenkürzel“ mit echtem esc und erfundenem weg/blatt."""
    js, g = stempeluhr(), lesen("grundlage.js")
    return node("\n".join([
        zeile(g, "const esc = "), anweisung(js, "const KUERZEL_LISTE"),
        f"let html = ''; const blatt = h => {{ html = h; }}, modulAn = () => {json.dumps(stempel)}, weg = () => {json.dumps(weg_text)}, kl = a => `data-klick=\"${{a}}\"`;",
        block(js, "function kuerzelUebersicht("), "kuerzelUebersicht(); console.log(JSON.stringify(html));"]))


@MIT_NODE
class KuerzelUebersicht(unittest.TestCase):
    """Die Übersicht zeigt nur Kürzel, die wirken, und den Weg zum Abschalten maskiert."""

    def test_mit_stempeluhr_alle_kuerzel(self):
        h = uebersicht(True)
        for t in ("<b>K</b>", "<b>G</b>", "<b>P</b>", "<b>N</b>", "<b>T</b>", "<b>Esc</b>", "<b>?</b>"):
            self.assertIn(t, h)
        self.assertEqual(h.count('<div class="zeile">'), 8)

    def test_ohne_stempeluhr_ohne_kgp(self):
        h = uebersicht(False)
        for t in ("<b>K</b>", "<b>G</b>", "<b>P</b>"):
            self.assertNotIn(t, h)
        self.assertIn("<b>N</b>", h)
        self.assertIn("<b>?</b>", h)
        self.assertEqual(h.count('<div class="zeile">'), 5)

    def test_schliessen_knopf_und_ueberschrift(self):
        h = uebersicht(True)
        self.assertIn("<h3>Tastenkürzel</h3>", h)
        self.assertIn('id="ku-zu"', h)
        self.assertIn('data-klick="blattZu"', h)

    def test_weg_wird_maskiert(self):
        h = uebersicht(True, '<img src=x onerror="x">')
        self.assertNotIn("<img", h)
        self.assertIn("&lt;img", h)


def plus(lage: dict, gemerkt, heute: str) -> str:
    """plusTaste mit echtem pauseHeute und pauseGemerkt; lage = {stempel, laeuft (None: Stand ohne „laeuft“)}.
    gemerkt: Feld „pause“ im Stand des Dienstes (U21; Objekt, Text oder None), heute: ISO-Datum. Rückgabe: Name der aufgerufenen Aktion."""
    js = stempeluhr()
    pause = {} if gemerkt is None else {"pause": gemerkt}
    daten = json.dumps(pause or None) if lage.get("laeuft") is None else json.dumps({"laeuft": lage["laeuft"], **pause})
    return node("\n".join([
        f"let stempelDaten = {daten}; const zeitHeuteIso = () => {json.dumps(heute)};",
        f"const modulAn = () => {json.dumps(lage.get('stempel', True))};",
        zeile(js, "const PAUSE_MERKER"), zeile(js, "function pauseGemerkt()"), zeile(js, "const pauseHeute"),
        "const heuteEintragen = () => 'heuteEintragen', schnellGehen = () => 'schnellGehen', schnellKommen = () => 'schnellKommen', weiterMachen = () => 'weiterMachen';",
        "const vorschauMeldet = () => false;", block(js, "function plusTaste("), "console.log(JSON.stringify(plusTaste()));"]))


@MIT_NODE
class StempelTastePause(unittest.TestCase):
    """Stempel-Taste unten: „Weiter“ nur bei einer Pause von heute; Pausen anderer Tage starten ein neues Kommen."""

    def test_pause_heute_ohne_stempeldaten(self):
        self.assertEqual(plus({}, {"datum": "2026-11-29", "seit": "12:00", "art": "dst"}, "2026-11-29"), "weiterMachen")

    def test_pause_von_gestern_nach_mitternacht(self):
        self.assertEqual(plus({"laeuft": False}, {"datum": "2026-11-28", "seit": "23:50", "art": "ho"}, "2026-11-29"), "schnellKommen")

    def test_pause_ueber_jahreswechsel(self):
        self.assertEqual(plus({"laeuft": False}, {"datum": "2026-12-31", "seit": "16:00", "art": "ho"}, "2027-01-01"), "schnellKommen")

    def test_pause_am_schalttag(self):
        self.assertEqual(plus({"laeuft": False}, {"datum": "2028-02-29", "seit": "12:00", "art": "ho"}, "2028-02-29"), "weiterMachen")

    def test_laufende_uhr_schlaegt_alten_merker(self):
        self.assertEqual(plus({"laeuft": True}, {"datum": "2026-11-29", "seit": "12:00", "art": "ho"}, "2026-11-29"), "schnellGehen")

    def test_kaputter_merker_ist_keine_pause(self):
        self.assertEqual(plus({"laeuft": False}, "{kaputt", "2026-11-29"), "schnellKommen")

    def test_leerer_merker_nach_weiter(self):
        self.assertEqual(plus({"laeuft": False}, "", "2026-11-29"), "schnellKommen")

    def test_ohne_stempeluhr_immer_heute_eintragen(self):
        self.assertEqual(plus({"stempel": False, "laeuft": True}, {"datum": "2026-11-29", "seit": "12:00", "art": "ho"}, "2026-11-29"), "heuteEintragen")


class HilfeTastatur(unittest.TestCase):
    """Ohne Stempeluhr nennt die Hilfe K, G und P nicht: sie stehen im Abschnitt [[stempel]]."""

    def test_kgp_nur_mit_stempeluhr(self):
        h = block(lesen("seiten/hilfe.js"), "const HILFE_TEXTE = {")
        tastatur = zeile("\n".join(z.strip() for z in h.splitlines()), "tastatur:")
        teil = tastatur[tastatur.index("[[stempel]]"):]
        teil = teil[:teil.index("[[/]]")]
        for t in ("<b>K</b>", "<b>G</b>", "<b>P</b>"):
            self.assertIn(t, teil)
        ohne = tastatur.replace(teil, "")
        self.assertNotIn("<b>K</b>", ohne)


if __name__ == "__main__":
    unittest.main()
