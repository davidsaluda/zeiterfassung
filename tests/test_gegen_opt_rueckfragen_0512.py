# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Rückfragen: Schließen verwirft nie, eindeutige Knöpfe“ (Auftrag 05.12.2026), unabhängig vom Bauteam geschrieben.

Geprüft wird nur Sichtbares, keine Namen der Umsetzung: Knopftexte, Rolle, Fokus, Antwort der Rückfrage, ob ein offenes Blatt samt Eingaben
zurückkommt. Dafür laufen das echte frage(), blatt() und blattZu() aus bausteine/blatt.js in Node mit einem kleinen Ersatz-DOM und einer
eigenen Uhr (setTimeout, Date.now, performance.now und der Zeitstempel des Klicks gehen gemeinsam vor). Jeder Aufruf von frage( in der
Oberfläche wird mit seinen echten Argumenten ausgeführt; unbekannte Variablen ersetzt ein Platzhalter „X“.

Die Route POST /api/stempel {aktion: verwerfen} (Daten weg) wird mit eigenem Dienst und leerer Datenbank im Temp-Ordner geprüft: nur mit
JSON-Kopf und von der eigenen Seite, Fehler ohne Echo, nach dem Verwerfen ist nichts gebucht (Jahreswechsel, Schaltjahr, Feiertag,
Mitternacht, 0 Minuten)."""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from webtext import WEB, block, lesen, ohne_kommentare, skripte  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
ZUSTAENDE = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen", "zustaende")
PRUEF_DESIGN = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen", "pruef_design.mjs")
SPERRE_MIN_MS, SPERRE_MAX_MS = 300, 400                      # Auftrag: Tippsperre des zerstörenden Knopfs 300–400 ms
NACH_SPERRE_MS = SPERRE_MAX_MS + 50
VOR_SPERRE_MS = SPERRE_MIN_MS - 100
BLOSSES_VERB = {"Verwerfen", "Löschen", "Entfernen", "Leeren", "Ersetzen", "Abbrechen"}
SICHER_BEI_EINGABEN = ("Weiter bearbeiten", "Zurück")         # Auftrag: statt „Abbrechen“, wo ungesicherte Eingaben im Spiel sind
AUFRUF = re.compile(r"(?<![\w.$])frage\(")
KONSTANTE = re.compile(r"^const [A-ZÄÖÜ_][A-ZÄÖÜ0-9_]*\s*=")

# ---- Ersatz-DOM und eigene Uhr für Node. Absichtlich ohne "use strict": frage-Aufrufe laufen in with(), damit fremde Variablen „X“ werden.
VORSPANN = r"""globalThis.ResizeObserver = class { observe() {} disconnect() {} };
const SOFORT = setImmediate;
const ruhe = async () => { for (let i = 0; i < 5; i++) await new Promise(r => SOFORT(r)); };
let JETZT = 1000000, UHR_NR = 0; const UHREN = [];
globalThis.setTimeout = (f, ms = 0, ...a) => { const id = ++UHR_NR; UHREN.push({id, wann: JETZT + Math.max(0, +ms || 0), f: () => f(...a)}); return id; };
globalThis.clearTimeout = id => { const i = UHREN.findIndex(u => u.id === id); if (i >= 0) UHREN.splice(i, 1); };
globalThis.requestAnimationFrame = f => setTimeout(() => f(JETZT), 16);
globalThis.cancelAnimationFrame = id => clearTimeout(id);
Date.now = () => JETZT;
Object.defineProperty(globalThis, "performance", {value: {now: () => JETZT, timeOrigin: 0}, configurable: true, writable: true});
async function spulen(ms) {
  const ziel = JETZT + ms;
  for (;;) {
    await ruhe(); UHREN.sort((a, b) => a.wann - b.wann);
    const u = UHREN[0]; if (!u || u.wann > ziel) break;
    UHREN.shift(); JETZT = u.wann; u.f();
  }
  JETZT = ziel; await ruhe();
}
let AKTIV = null, REG = {}, KNOEPFE = [];
const ENT = {"&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&nbsp;": " "};
const reinText = h => h.replace(/<[^>]*>/g, "").replace(/&[a-z#0-9]+;/g, m => ENT[m] ?? m).replace(/ /g, " ").replace(/\s+/g, " ").trim();
function knoten(id, tag = "div") {
  const e = {id, tagName: tag.toUpperCase(), dataset: {}, style: {}, hidden: false, disabled: false, checked: false, value: "", textContent: "", _attr: {}, _hoerer: {},
    classList: {_s: new Set(), add(...k) { k.forEach(x => this._s.add(x)); }, remove(...k) { k.forEach(x => this._s.delete(x)); }, contains(k) { return this._s.has(k); },
      toggle(k, an) { if (an === undefined) an = !this._s.has(k); an ? this._s.add(k) : this._s.delete(k); return an; }},
    setAttribute(k, v) { this._attr[k] = String(v); if (k === "disabled") this.disabled = true; },
    getAttribute(k) { return k in this._attr ? this._attr[k] : null; },
    removeAttribute(k) { delete this._attr[k]; if (k === "disabled") this.disabled = false; },
    hasAttribute(k) { return k in this._attr; },
    toggleAttribute(k, an) { if (an === undefined) an = !(k in this._attr); an ? this.setAttribute(k, "") : this.removeAttribute(k); return an; },
    addEventListener(t, f) { (this._hoerer[t] ||= []).push(f); },
    removeEventListener(t, f) { this._hoerer[t] = (this._hoerer[t] || []).filter(g => g !== f); },
    style: {setProperty() {}, removeProperty() {}},
    focus() { AKTIV = this; }, blur() { if (AKTIV === this) AKTIV = null; }, click() { klick(this); },
    get isConnected() { return istDa(this); },
    closest() { return null; }, matches() { return false; }, contains(x) { return x === this; },
    querySelector(s) { return suchen(s); }, querySelectorAll(s) { return /button/.test(s) ? [...KNOEPFE] : []; },
    scrollIntoView() {}, getBoundingClientRect() { return {top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0}; }};
  return e;
}
const FEST = {"blatt": knoten("blatt"), "tag-daneben": knoten("tag-daneben"), "rueck": knoten("rueck"), "toast": knoten("toast")};
FEST["tag-daneben"].hidden = true;
let HTML = "";
const INH = knoten("blatt-inh");
FEST["blatt-inh"] = INH;
INH.setAttribute("role", "dialog");
function zeichnen(html) {
  HTML = html; REG = {}; KNOEPFE = [];
  for (const m of html.matchAll(/<(\w+)\b([^>]*)>/g)) {
    const tag = m[1].toLowerCase(), attr = {};
    for (const a of m[2].matchAll(/([\w:-]+)(?:="([^"]*)")?/g)) attr[a[1]] = a[2] ?? "";
    if (tag !== "button" && !attr.id) continue;
    const e = knoten(attr.id || "", tag);
    for (const [k, v] of Object.entries(attr)) e._attr[k] = v;
    if ("class" in attr) attr.class.split(/\s+/).filter(Boolean).forEach(k => e.classList.add(k));
    e.disabled = "disabled" in attr; e.value = attr.value || "";
    if (attr.id) REG[attr.id] = e;
    if (tag === "button") KNOEPFE.push(e);
  }
  const texte = [...html.matchAll(/<button\b[^>]*>([\s\S]*?)<\/button>/g)].map(m => reinText(m[1]));
  KNOEPFE.forEach((k, i) => { k.textContent = texte[i] || ""; });
}
Object.defineProperty(INH, "innerHTML", {get: () => HTML, set: zeichnen});
Object.defineProperty(INH, "childNodes", {get: () => [{_html: HTML, _reg: {...REG}, _knoepfe: [...KNOEPFE]}]});
INH.replaceChildren = (...n) => { if (n[0] && "_html" in n[0]) { HTML = n.map(x => x._html).join(""); REG = {...n[0]._reg}; KNOEPFE = [...n[0]._knoepfe]; } else { HTML = ""; REG = {}; KNOEPFE = []; } };
function suchen(s) {
  if (typeof s !== "string") return null;
  if (s === "h3") { const m = HTML.match(/<h3\b[^>]*>([\s\S]*?)<\/h3>/); return m ? {textContent: reinText(m[1])} : null; }
  const m = s.match(/#([\w-]+)\s*$/);
  if (!m) return null;
  return FEST[m[1]] || REG[m[1]] || null;
}
const istDa = e => e && (Object.values(FEST).includes(e) || REG[e.id] === e || KNOEPFE.includes(e));
globalThis.$ = suchen;
globalThis.document = {body: {children: [], dataset: {}, classList: knoten("body").classList}, documentElement: knoten("html"), get activeElement() { return AKTIV; },
  querySelector: suchen, querySelectorAll: () => [], getElementById: id => suchen("#" + id), addEventListener() {}, removeEventListener() {}, createElement: t => knoten("", t)};
globalThis.window = globalThis;
globalThis.location = {href: "http://127.0.0.1/#/tag", hash: "#/tag"};
globalThis.history = {state: null, pushState(s) { this.state = s; }, replaceState(s) { this.state = s; }, back() {}};
globalThis.matchMedia = () => ({matches: false, addEventListener() {}, removeEventListener() {}});
globalThis.addEventListener = () => {};
globalThis.esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
globalThis.beschriften = () => {};
globalThis.rueckNachBlatt = () => {};
// Klick wie im Browser: Ein gesperrter (disabled) Knopf löst nichts aus; Zeitstempel kommt von der eigenen Uhr.
function klick(e) {
  if (!e || e.disabled) return false;
  const ev = {type: "click", target: e, currentTarget: e, timeStamp: JETZT, isTrusted: true, detail: 1, preventDefault() {}, stopPropagation() {}, stopImmediatePropagation() {}};
  if (typeof e.onclick === "function") e.onclick.call(e, ev);
  for (const f of e._hoerer.click || []) f.call(e, ev);
  return true;
}
// Was die Rückfrage gerade zeigt: Titel, Knöpfe (Text, id, gefährlich), Fokus, Rolle, ob das Blatt offen ist.
function bild() {
  return {titel: suchen("h3")?.textContent || "", knoepfe: KNOEPFE.map(k => ({id: k.id, text: k.textContent, gef: k.classList.contains("gef"), gesperrt: !!k.disabled})),
    fokus: AKTIV ? (AKTIV.id || (KNOEPFE.includes(AKTIV) ? "#" + KNOEPFE.indexOf(AKTIV) : "?")) : null, fokusText: AKTIV?.textContent || "",
    rolle: INH.getAttribute("role"), offen: FEST.blatt.classList.contains("auf"), html: HTML};
}
// Der zerstörende bzw. bestätigende Knopf (id frage-ja) und der sichere (der andere Knopf der Rückfrage).
const jaKnopf = () => REG["frage-ja"] || null;
const sicherKnopf = () => KNOEPFE.find(k => k !== jaKnopf()) || null;
// Startet eine Rückfrage und merkt die Antwort, sobald sie kommt.
function starten(versprechen) { const z = {fertig: false, wert: undefined}; Promise.resolve(versprechen).then(w => { z.fertig = true; z.wert = w; }); return z; }
// Platzhalter für Variablen, die ein frage-Aufruf nennt, die hier aber fehlen (Namen, Dateien, Fehlermeldungen): wird überall zu „X“.
const PLATZ = new Proxy(function () {}, {get: (t, k) => k === Symbol.toPrimitive ? () => "X" : k === Symbol.iterator ? function* () { yield "X"; } : (k === "toString" || k === "valueOf") ? () => "X" : PLATZ, apply: () => PLATZ});
// Fremd ist nur, was global nicht auflösbar ist; const/let auf oberster Ebene (z. B. in blatt.js) sind keine Eigenschaft von globalThis.
const auffindbar = k => { try { (0, eval)(k); return true; } catch (e) { return false; } };
const UMGEBUNG = new Proxy({}, {has: (t, k) => typeof k === "string" && !auffindbar(k), get: (t, k) => k === Symbol.unscopables ? undefined : PLATZ});
"""


def _konstanten(ausser: set) -> str:
    """Einzeilige Konstanten der Oberfläche (GROSS geschrieben) als globale var, außer den Zeilen in ausser (die lädt ihre Datei selbst).
    Was sich so nicht auswerten lässt (mehrzeilig, braucht DOM), fällt still weg: Ein Test, der sie bräuchte, scheitert dann an seiner Prüfung."""
    zeilen = [z for z in lesen("app.js").splitlines() if KONSTANTE.match(z) and z.strip() not in ausser]
    return "\n".join(f"try {{ (0, eval)({json.dumps('var ' + z[len('const '):])}); }} catch (e) {{}}" for z in zeilen)


def node(koerper: str, extra: str = "") -> dict:
    """Führt koerper (async, setzt ERG) nach Vorspann, Konstanten, ganzer blatt.js und extra in Node aus; liefert ERG.
    AssertionError mit der Meldung von Node, wenn das Gerüst oder die Oberfläche scheitert (nicht still grün)."""
    blatt = lesen("bausteine/blatt.js")
    ausser = {z.strip() for z in blatt.splitlines()} | {z.strip() for z in extra.splitlines()}
    prog = "\n".join([VORSPANN, _konstanten(ausser), blatt, extra,
                      "let ERG = {};",
                      f"(async () => {{ try {{ {koerper}\n console.log(JSON.stringify(ERG)); }} catch (e) {{ console.log(JSON.stringify({{gerüstfehler: String(e && e.stack || e)}})); }} }})();"])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if lauf.returncode or not lauf.stdout.strip():
        raise AssertionError("Node scheitert: " + (lauf.stderr or lauf.stdout)[-1500:])
    erg = json.loads(lauf.stdout.strip().splitlines()[-1])
    if "gerüstfehler" in erg:
        raise AssertionError("Gerüst/Oberfläche wirft: " + erg["gerüstfehler"][:1500])
    return erg


# ---- Aufrufe von frage( im Quelltext finden und ihre Argumente zerlegen (Zeichenketten, Vorlagen mit ${…}, Klammern)
def _ende_zeichenkette(t: str, j: int) -> int:
    """Index hinter dem Ende der Zeichenkette, die bei j mit ' oder " beginnt."""
    q, j = t[j], j + 1
    while t[j] != q:
        j += 2 if t[j] == "\\" else 1
    return j + 1


def _ende_ausdruck(t: str, j: int) -> int:
    """Index hinter der schließenden } eines ${…} ab j (Inhalt nach „${“)."""
    tiefe = 0
    while True:
        c = t[j]
        if c in "\"'":
            j = _ende_zeichenkette(t, j)
            continue
        if c == "`":
            j = _ende_vorlage(t, j)
            continue
        if c == "{":
            tiefe += 1
        elif c == "}":
            if tiefe == 0:
                return j + 1
            tiefe -= 1
        j += 1


def _ende_vorlage(t: str, j: int) -> int:
    """Index hinter dem Ende der Vorlage (Backtick), die bei j beginnt."""
    j += 1
    while t[j] != "`":
        if t[j] == "\\":
            j += 2
        elif t.startswith("${", j):
            j = _ende_ausdruck(t, j + 2)
        else:
            j += 1
    return j + 1


def argumente(t: str, j: int) -> list:
    """Argumente eines Aufrufs als Quelltext; j zeigt hinter die öffnende Klammer."""
    tiefe, start, args = 0, j, []
    while True:
        c = t[j]
        if c in "\"'":
            j = _ende_zeichenkette(t, j)
            continue
        if c == "`":
            j = _ende_vorlage(t, j)
            continue
        if c in "([{":
            tiefe += 1
        elif c in ")]}":
            if tiefe == 0:
                args.append(t[start:j].strip())
                return [a for a in args if a]
            tiefe -= 1
        elif c == "," and tiefe == 0:
            args.append(t[start:j].strip())
            start = j + 1
        j += 1


def aufrufe() -> list:
    """Alle Aufrufe von frage( in der Oberfläche: [{datei, zeile, args}] (ohne die Definition selbst)."""
    gefunden = []
    for datei in skripte():
        text = lesen(datei)
        for m in AUFRUF.finditer(text):
            if text[max(0, m.start() - 9):m.start()].endswith("function "):
                continue
            gefunden.append({"datei": datei, "zeile": text.count("\n", 0, m.start()) + 1, "args": argumente(text, m.end())})
    return gefunden


def _alle_aufrufe_zeigen() -> list:
    """Führt jeden Aufruf von frage( mit echten Argumenten aus, liest Bild und Antwort nach dem sicheren Knopf; Liste wie aufrufe() plus bild, antwort."""
    liste = aufrufe()
    koerper = f"""
      const LISTE = {json.dumps(liste)}; ERG.liste = [];
      for (const a of LISTE) {{
        let b = null, w = null, fehler = "";
        try {{
          const z = starten(new Function("U", "with (U) {{ return frage(" + a.args.join(",") + "); }}")(UMGEBUNG));
          await ruhe(); b = bild();
          klick(sicherKnopf()); await spulen(10); w = z.fertig ? z.wert : "offen";
          if (FEST.blatt.classList.contains("auf")) blattZu();
          await spulen({NACH_SPERRE_MS * 2});
        }} catch (e) {{ fehler = String(e); }}
        ERG.liste.push({{...a, bild: b, antwort: w, fehler}});
      }}"""
    return node(koerper)["liste"]


_CACHE = {}


def alle_aufrufe() -> list:
    """Wie _alle_aufrufe_zeigen, einmal je Testlauf berechnet (ein Node-Lauf für alle Aufrufer)."""
    if "liste" not in _CACHE:
        _CACHE["liste"] = _alle_aufrufe_zeigen()
    return _CACHE["liste"]


def _wort_ja(a: dict) -> str:
    """Text des bestätigenden Knopfs (id frage-ja) im Bild eines Aufrufs."""
    return next((k["text"] for k in a["bild"]["knoepfe"] if k["id"] == "frage-ja"), "")


def _wort_sicher(a: dict) -> str:
    """Text des sicheren Knopfs (der andere Knopf) im Bild eines Aufrufs."""
    return next((k["text"] for k in a["bild"]["knoepfe"] if k["id"] != "frage-ja"), "")


def _gefahr(a: dict) -> bool:
    """Zeigt die Rückfrage den bestätigenden Knopf als gefährlich (rot, Klasse gef)? Aus dem Bild, nicht aus der Lage der Argumente."""
    return any(k["gef"] for k in a["bild"]["knoepfe"] if k["id"] == "frage-ja")


def _helfer(a: dict) -> bool:
    """Reicht der Aufruf den Knopftext nur als Variable weiter (Helfer wie vorAbmeldenFragen)? Dann steht der Text beim Aufrufer des Helfers."""
    return len(a["args"]) > 1 and bool(re.fullmatch(r"[a-zäöü]\w*", a["args"][1]))


@MIT_NODE
class AlleAufrufer(unittest.TestCase):
    """Auftrag 1–3 für jeden Aufrufer von frage(: eindeutige Knöpfe mit Gegenstand, sicherer Knopf vorgewählt, sicherer Knopf heißt nein."""

    def test_aufrufer_gefunden_und_ausfuehrbar(self):
        """Jeder Aufruf lässt sich mit seinen echten Argumenten zeigen; die Rückfrage hat genau zwei Knöpfe, einer davon frage-ja."""
        liste = alle_aufrufe()
        self.assertGreaterEqual(len(liste), 20, "zu wenige Aufrufer gefunden: Suche kaputt?")
        for a in liste:
            with self.subTest(ort=f"{a['datei']}:{a['zeile']}"):
                self.assertEqual(a["fehler"], "")
                self.assertEqual(len(a["bild"]["knoepfe"]), 2, a["bild"]["html"][:300])
                self.assertTrue(any(k["id"] == "frage-ja" for k in a["bild"]["knoepfe"]))
                if not _helfer(a):
                    self.assertNotEqual(_wort_ja(a), "X", "Knopftext nicht aufgelöst: Konstante nicht geladen?")

    def test_mindestzahl_gefaehrlicher_rueckfragen(self):
        """Heute 18 gefährliche Rückfragen; fällt die Zahl, prüft der Gegenstand-Test still weniger (Signatur geändert?)."""
        self.assertGreaterEqual(sum(_gefahr(a) for a in alle_aufrufe()), 15)

    def test_konstanten_in_blatt_js_werden_aufgeloest(self):
        """Gerüst-Probe: Eine const auf oberster Ebene (wie sie blatt.js für Knopftexte haben könnte) erscheint als Text, nicht als „X“."""
        erg = node("""
          const z = starten(new Function("U", "with (U) { return frage('Probe?', PROBE, true); }")(UMGEBUNG)); await ruhe();
          ERG.ja = jaKnopf()?.textContent; blattZu();""", 'const PROBE = "Probe löschen";')
        self.assertEqual(erg["ja"], "Probe löschen")

    def test_sicherer_knopf_vorgewaehlt_und_rolle_alertdialog(self):
        """Fokus auf dem sicheren Knopf (Enter aus Versehen zerstört nichts), Rolle alertdialog; der sichere Knopf liefert nein."""
        for a in alle_aufrufe():
            with self.subTest(ort=f"{a['datei']}:{a['zeile']}"):
                self.assertEqual(a["bild"]["rolle"], "alertdialog")
                self.assertNotEqual(a["bild"]["fokus"], "frage-ja")
                self.assertEqual(a["bild"]["fokusText"], _wort_sicher(a))
                self.assertIs(a["antwort"], False)

    def test_knoepfe_unterscheidbar(self):
        """Bestätigen und Nein tragen verschiedene Texte; der gefährliche Knopf ist rot (Klasse gef), der sichere nie."""
        for a in alle_aufrufe():
            with self.subTest(ort=f"{a['datei']}:{a['zeile']}"):
                self.assertNotEqual(_wort_ja(a).casefold(), _wort_sicher(a).casefold())
                self.assertFalse(any(k["gef"] for k in a["bild"]["knoepfe"] if k["id"] != "frage-ja"))

    def test_kein_blosses_verwerfen(self):
        """Rot vor dem Bau: „Verwerfen“ allein heißt für Nutzer auch „dieses Fenster weg“; der Knopf nennt, was verworfen wird."""
        for a in alle_aufrufe():
            with self.subTest(ort=f"{a['datei']}:{a['zeile']}", ja=_wort_ja(a)):
                self.assertNotEqual(_wort_ja(a).strip().casefold(), "verwerfen")
                if "verwerf" in _wort_ja(a).casefold():
                    self.assertGreaterEqual(len(_wort_ja(a).split()), 2)

    def test_zerstoerende_knoepfe_nennen_den_gegenstand(self):
        """Rot vor dem Bau: Jeder gefährliche Knopf nennt seinen Gegenstand (z. B. „Eintrag löschen“, „Konto löschen“), kein bloßes Verb."""
        for a in alle_aufrufe():
            if not _gefahr(a) or _helfer(a):
                continue
            with self.subTest(ort=f"{a['datei']}:{a['zeile']}", ja=_wort_ja(a)):
                self.assertNotIn(_wort_ja(a).strip(), BLOSSES_VERB)
                self.assertGreaterEqual(len(_wort_ja(a).split()), 2)

    def test_verwerfen_rueckfragen_haben_sicheren_knopf_ohne_abbrechen(self):
        """Rot vor dem Bau: Wo Eingaben oder laufende Zeit verworfen werden, heißt der sichere Knopf „Weiter bearbeiten“ oder „Zurück“,
        nicht „Abbrechen“ (das lesen Nutzer als „Eintrag abbrechen“)."""
        verwerfen = [a for a in alle_aufrufe() if "verwerf" in _wort_ja(a).casefold() or "verwerf" in a["bild"]["titel"].casefold()]
        self.assertGreaterEqual(len(verwerfen), 2, "zeitVerwerfenOk und Stempeluhr fragen beide vor dem Verwerfen")
        for a in verwerfen:
            with self.subTest(ort=f"{a['datei']}:{a['zeile']}", sicher=_wort_sicher(a)):
                self.assertIn(_wort_sicher(a), SICHER_BEI_EINGABEN)


@MIT_NODE
class Tippsperre(unittest.TestCase):
    """Auftrag 2: Der zerstörende Knopf nimmt kurz nach dem Öffnen keinen Tipp an (Doppeltipp, Durchtippen); der sichere Knopf wirkt sofort."""

    def _lauf(self, gefahr: bool, wartezeiten: list) -> dict:
        """Öffnet eine Rückfrage, tippt nach jeder Wartezeit (ms seit dem letzten Tipp) auf frage-ja; liefert je Tipp, ob die Antwort da ist."""
        return node(f"""
          const z = starten(frage("Eintrag löschen?\\n\\nDer Eintrag ist danach weg.", "Eintrag löschen", {json.dumps(gefahr)}));
          await ruhe(); ERG.tipps = [];
          for (const ms of {json.dumps(wartezeiten)}) {{ await spulen(ms); klick(jaKnopf()); await ruhe(); ERG.tipps.push({{fertig: z.fertig, wert: z.wert ?? null}}); }}""")

    def test_sofortiger_tipp_auf_zerstoerend_bleibt_ohne_wirkung(self):
        """Rot vor dem Bau: Ein Tipp gleich beim Öffnen (0 ms) löscht nichts."""
        self.assertFalse(self._lauf(True, [0])["tipps"][0]["fertig"])

    def test_tipp_vor_ablauf_der_sperre_bleibt_ohne_wirkung(self):
        """Rot vor dem Bau: Auch knapp vor 300 ms nimmt der zerstörende Knopf nichts an."""
        self.assertFalse(self._lauf(True, [VOR_SPERRE_MS])["tipps"][0]["fertig"])

    def test_nach_der_sperre_wirkt_der_zerstoerende_knopf(self):
        """Nach 400 ms gilt der Tipp: Antwort true. Auch nach einem gesperrten ersten Tipp (die Sperre endet, sie verlängert sich nicht ewig)."""
        self.assertEqual(self._lauf(True, [NACH_SPERRE_MS])["tipps"][0], {"fertig": True, "wert": True})
        self.assertEqual(self._lauf(True, [0, NACH_SPERRE_MS])["tipps"][-1], {"fertig": True, "wert": True})

    def test_harmlose_rueckfrage_ohne_sperre(self):
        """Auftrag: Sperre nur für den zerstörenden Knopf. Eine nicht gefährliche Bestätigung wirkt sofort."""
        self.assertEqual(self._lauf(False, [0])["tipps"][0], {"fertig": True, "wert": True})

    def test_sicherer_knopf_wirkt_sofort(self):
        """Der sichere Knopf schließt die Rückfrage gleich beim Öffnen (nein); nichts wird bestätigt."""
        erg = node("""
          const z = starten(frage("Eintrag löschen?", "Eintrag löschen", true)); await ruhe();
          klick(sicherKnopf()); await ruhe(); ERG.z = {fertig: z.fertig, wert: z.wert}; ERG.offen = FEST.blatt.classList.contains("auf");""")
        self.assertEqual(erg["z"], {"fertig": True, "wert": False})
        self.assertFalse(erg["offen"])


@MIT_NODE
class SchliessenVerwirftNie(unittest.TestCase):
    """Auftrag 3 (Bestand sichern): Esc, Tipp daneben, Zurück-Taste und der sichere Knopf heißen nein; ein offenes Blatt kommt samt Eingaben zurück."""

    STEMPELBLATT = """
      blatt('<h3>Stempeluhr läuft</h3><input id="s-ende" value="17:00"><input id="s-pause"><div class="knoepfe"><button class="prim" id="s-stop">Gehen</button></div>');
      REG["s-ende"].value = "17:05"; REG["s-pause"].value = "0:30"; REG["s-pause"].focus(); await ruhe();"""

    def _ueber_blatt(self, schliessen: str) -> dict:
        """Öffnet das Stempeluhr-Blatt mit Eingaben, darüber eine zerstörende Rückfrage, schließt sie per schliessen (JS); liefert den Zustand danach."""
        return node(self.STEMPELBLATT + f"""
          const vorher = REG["s-ende"];
          const z = starten(frage("Laufende Zeit verwerfen?\\n\\nEs wird nichts gebucht.", "Laufende Zeit verwerfen", true)); await ruhe();
          ERG.rolleOffen = INH.getAttribute("role");
          {schliessen}; await spulen({NACH_SPERRE_MS});
          ERG.z = {{fertig: z.fertig, wert: z.wert}}; ERG.offen = FEST.blatt.classList.contains("auf"); ERG.rolle = INH.getAttribute("role");
          ERG.ende = REG["s-ende"]?.value ?? null; ERG.pause = REG["s-pause"]?.value ?? null; ERG.gleich = REG["s-ende"] === vorher;
          ERG.fokus = AKTIV?.id || null; ERG.titel = suchen("h3")?.textContent;""")

    def _pruefen(self, erg: dict):
        """Gemeinsame Erwartung: nein, Blatt offen, Eingaben unverändert, Fokus zurück, Rolle wieder dialog."""
        self.assertEqual(erg["rolleOffen"], "alertdialog")
        self.assertEqual(erg["z"], {"fertig": True, "wert": False})
        self.assertTrue(erg["offen"])
        self.assertEqual((erg["ende"], erg["pause"], erg["gleich"]), ("17:05", "0:30", True))
        self.assertEqual(erg["titel"], "Stempeluhr läuft")
        self.assertEqual(erg["fokus"], "s-pause")
        self.assertEqual(erg["rolle"], "dialog")

    def test_esc_und_tipp_daneben(self):
        """Esc und Tipp neben das Blatt rufen blattZu (anlauf.js): nein, das Stempeluhr-Blatt mit „17:05“ und „0:30“ bleibt."""
        self._pruefen(self._ueber_blatt("blattZu()"))

    def test_zurueck_taste(self):
        """Zurück-Taste, Wischgeste, Android-Taste (popstate, gleiche Adresse): nein, das Blatt bleibt samt Eingaben."""
        self._pruefen(self._ueber_blatt("blattVerlauf()"))

    def test_sicherer_knopf(self):
        """Der sichere Knopf: nein, das Blatt bleibt samt Eingaben."""
        self._pruefen(self._ueber_blatt("klick(sicherKnopf())"))

    def test_doppeltipp_auf_die_stelle_des_vorigen_knopfs(self):
        """Rot vor dem Bau: Wer im Blatt „Verwerfen“ tippt und 80 ms später noch einmal, trifft womöglich den zerstörenden Knopf der Rückfrage
        (die Lage ist hier unbekannt, darum wird frage-ja getippt); die laufende Zeit darf dadurch nicht verworfen werden."""
        erg = node(self.STEMPELBLATT + """
          const z = starten(frage("Laufende Zeit verwerfen?", "Laufende Zeit verwerfen", true)); await ruhe();
          await spulen(80); klick(jaKnopf()); await ruhe();
          ERG.z = {fertig: z.fertig, wert: z.wert ?? null};""")
        self.assertNotEqual(erg["z"], {"fertig": True, "wert": True})

    def test_haken_merkt_nur_bei_ja(self):
        """„Nicht mehr fragen“ angekreuzt, dann Esc: nichts gemerkt, Antwort nein."""
        erg = node("""
          let gemerkt = 0;
          const z = starten(frage("Wirklich abmelden?", "Abmelden", false, {text: "Nicht mehr fragen", merken: () => gemerkt++})); await ruhe();
          REG["frage-haken"].checked = true; blattZu(); await ruhe();
          ERG.z = {fertig: z.fertig, wert: z.wert}; ERG.gemerkt = gemerkt;""")
        self.assertEqual((erg["z"], erg["gemerkt"]), ({"fertig": True, "wert": False}, 0))

    def test_seitenwechsel_beendet_die_rueckfrage_mit_nein(self):
        """hashchange (anlauf.js): erst die Antwort der Rückfrage (nein), dann schließt das Blatt; nie ja."""
        erg = node(self.STEMPELBLATT + """
          const z = starten(frage("Laufende Zeit verwerfen?", "Laufende Zeit verwerfen", true)); await ruhe();
          if (blattZuRueck) { const r = blattZuRueck; blattZuRueck = null; r(); } blattZu(); await ruhe();
          ERG.z = {fertig: z.fertig, wert: z.wert};""")
        self.assertEqual(erg["z"], {"fertig": True, "wert": False})


@MIT_NODE
class AenderungenVerwerfen(unittest.TestCase):
    """zeitVerwerfenOk (Spalte daneben mit ungesicherten Änderungen): eindeutiger Text, sicherer Knopf vorgewählt, nein lässt die Änderungen stehen."""

    def _lauf(self, datum: str, aktion: str, versteckt: bool = False, geaendert: bool = True) -> dict:
        """Spalte mit Datum datum; aktion (JS) beantwortet die Rückfrage; liefert Bild, Antwort und ob die Spalte noch als geändert gilt."""
        navi = block(lesen("bausteine/zeitnavi.js"), "function zeitVerwerfenFrage(") + block(lesen("bausteine/zeitnavi.js"), "async function zeitVerwerfenOk(")
        return node(f"""
          const s = FEST["tag-daneben"]; s.hidden = {json.dumps(versteckt)}; s.dataset.d = {json.dumps(datum)};
          if ({json.dumps(geaendert)}) s.dataset.geaendert = "1";
          const z = starten(zeitVerwerfenOk()); await ruhe(); ERG.bild = bild();
          {aktion}; await spulen({NACH_SPERRE_MS});
          ERG.z = {{fertig: z.fertig, wert: z.wert}}; ERG.geaendert = "geaendert" in s.dataset;""", navi)

    def test_jahreswechsel_titel_und_knoepfe(self):
        """Rot vor dem Bau: 31.12. im Titel; Knopf „… verwerfen“ mit Gegenstand und rot, sicherer Knopf „Weiter bearbeiten“/„Zurück“ und vorgewählt."""
        erg = self._lauf("2026-12-31", "klick(sicherKnopf())")
        b = erg["bild"]
        self.assertIn("31.12.", b["titel"])
        ja = next(k["text"] for k in b["knoepfe"] if k["id"] == "frage-ja")
        sicher = next(k["text"] for k in b["knoepfe"] if k["id"] != "frage-ja")
        self.assertIn("verwerf", ja.casefold())
        self.assertGreaterEqual(len(ja.split()), 2)
        self.assertIn(sicher, SICHER_BEI_EINGABEN)
        self.assertEqual(b["fokusText"], sicher)
        self.assertTrue(next(k["gef"] for k in b["knoepfe"] if k["id"] == "frage-ja"), "Änderungen verwerfen ist zerstörend: rot und mit Tippsperre")

    def test_nein_laesst_aenderungen_stehen(self):
        """Sicherer Knopf: Antwort false, die Spalte bleibt als geändert markiert (Eingaben bleiben)."""
        erg = self._lauf("2026-12-31", "klick(sicherKnopf())")
        self.assertEqual(erg["z"], {"fertig": True, "wert": False})
        self.assertTrue(erg["geaendert"])

    def test_esc_laesst_aenderungen_stehen(self):
        """Esc / Tipp daneben: wie nein."""
        erg = self._lauf("2028-02-29", "blattZu()")
        self.assertEqual(erg["z"], {"fertig": True, "wert": False})
        self.assertTrue(erg["geaendert"])

    def test_schaltjahr_ja_nach_der_sperre_verwirft(self):
        """29.02. im Titel; nach der Tippsperre bestätigt der zerstörende Knopf und die Markierung fällt weg."""
        erg = self._lauf("2028-02-29", f"await spulen({NACH_SPERRE_MS}); klick(jaKnopf())")
        self.assertIn("29.02.", erg["bild"]["titel"])
        self.assertEqual(erg["z"], {"fertig": True, "wert": True})
        self.assertFalse(erg["geaendert"])

    def test_ohne_aenderungen_keine_rueckfrage(self):
        """Versteckte Spalte oder keine Änderung: weiter ohne Rückfrage (kein Blatt)."""
        for versteckt, geaendert in ((True, True), (False, False)):
            with self.subTest(versteckt=versteckt, geaendert=geaendert):
                erg = self._lauf("2027-01-01", "", versteckt, geaendert)
                self.assertEqual(erg["z"], {"fertig": True, "wert": True})
                self.assertFalse(erg["bild"]["offen"])


def _konstante_aufloesen(text: str, alles: str) -> str:
    """Ersetzt ${NAME} in text durch den Wert einer einzeiligen Konstante NAME = "…" aus alles (sonst bleibt es stehen)."""
    def wert(m):
        """Liefert den Wert der Konstante aus dem Treffer m, sonst den Treffer selbst."""
        k = re.search(rf'\b{re.escape(m[1])}\s*=\s*"([^"]*)"', alles)
        return k[1] if k else m[0]
    return re.sub(r"\$\{\s*([A-ZÄÖÜ_][A-ZÄÖÜ0-9_]*)\s*\}", wert, text)


class StempeluhrBlatt(unittest.TestCase):
    """Auftrag 4: Im Stempeluhr-Blatt heißt der Knopf „Laufende Zeit verwerfen“ und steht nicht in der Reihe der Hauptknöpfe (Gehen, Pause)."""

    def setUp(self):
        """Liest stempeluhr.js und alle Skripte (für Konstanten)."""
        self.stempel = lesen("stempeluhr.js")
        self.alles = lesen("app.js")

    def _verwerfen_knoepfe(self) -> list:
        """Knöpfe im Quelltext der Stempeluhr, deren (aufgelöster) Text „verwerfen“ enthält: [(Merkmale, Text)]."""
        knoepfe = re.findall(r"<button\b([^>]*)>([\s\S]*?)</button>", self.stempel)
        return [(m, _konstante_aufloesen(t, self.alles)) for m, t in knoepfe if "verwerf" in _konstante_aufloesen(t, self.alles).casefold()]

    def test_knopf_heisst_laufende_zeit_verwerfen(self):
        """Rot vor dem Bau: Der Knopf nennt den Gegenstand; kein bloßes „Verwerfen“ mehr in der Stempeluhr."""
        knoepfe = self._verwerfen_knoepfe()
        self.assertTrue(knoepfe, "Knopf zum Verwerfen der laufenden Zeit fehlt")
        for _, text in knoepfe:
            self.assertIn("laufende zeit verwerfen", re.sub(r"<[^>]*>", "", text).casefold())
        self.assertEqual(re.findall(r">\s*Verwerfen\s*<", self.stempel), [])

    def test_nicht_in_der_reihe_der_hauptknoepfe(self):
        """Rot vor dem Bau: Die Knopfreihe mit „Gehen“ (s-stop) enthält den Verwerfen-Knopf nicht."""
        reihe = re.search(r'<div class="knoepfe">(?:(?!</div>)[\s\S])*?id="s-stop"(?:(?!</div>)[\s\S])*</div>', self.stempel)
        self.assertIsNotNone(reihe, "Knopfreihe mit Gehen nicht gefunden")
        self.assertNotIn("verwerf", _konstante_aufloesen(reihe[0], self.alles).casefold())
        self.assertNotIn('id="s-weg"', reihe[0])


class OberflaecheOhneBlossesVerwerfen(unittest.TestCase):
    """Kein Knopf der Oberfläche heißt nur „Verwerfen“; die Hilfe nennt keinen solchen Knopf."""

    def test_kein_knopf_nur_verwerfen(self):
        """Rot vor dem Bau: weder als Knopftext noch als Zeichenkette "Verwerfen" in den Skripten."""
        alles = lesen("app.js")
        self.assertEqual(re.findall(r">\s*Verwerfen\s*<", alles), [])
        self.assertEqual(re.findall(r"[\"'`]Verwerfen[\"'`]", alles), [])

    def test_hilfe_nennt_kein_blosses_verwerfen(self):
        """Die Hilfe und die Texte der Oberfläche (ohne Kommentare) sprechen nie von einem Knopf „Verwerfen“ allein."""
        text = ohne_kommentare(lesen("app.js"))
        fund = [text[max(0, i - 60):i + 20] for i in [m.start() for m in re.finditer("„Verwerfen“", text)]]
        self.assertEqual(fund, [])


def _datei(pfad: str) -> str:
    """Text einer Datei (UTF-8)."""
    with open(pfad, encoding="utf-8") as f:
        return f.read()


class DesignZustaende(unittest.TestCase):
    """Auftrag: Design-Zustände für die Rückfragen am Handy (Stempeluhr und Änderungen der Spalte daneben)."""

    def _alle(self) -> str:
        """Text aller Zustandsdateien und von pruef_design.mjs."""
        teile = [_datei(PRUEF_DESIGN)]
        for d in sorted(os.listdir(ZUSTAENDE)):
            if d.endswith(".mjs"):
                teile.append(_datei(os.path.join(ZUSTAENDE, d)))
        return "\n".join(teile)

    def test_zustand_rueckfrage_laufende_zeit(self):
        """Rot vor dem Bau: Ein Zustand öffnet die Rückfrage „Laufende Zeit verwerfen“ und prüft den Knopf."""
        alle = self._alle()
        self.assertTrue("Laufende Zeit verwerfen" in alle, "kein Zustand mit " + "Laufende Zeit verwerfen")
        self.assertRegex(alle, r"#frage-(ja|nein)")

    def test_zustand_rueckfrage_aenderungen(self):
        """Rot vor dem Bau: Ein Zustand öffnet die Rückfrage vor dem Verwerfen ungesicherter Änderungen."""
        self.assertTrue("Änderungen verwerfen" in self._alle(), "kein Zustand mit " + "Änderungen verwerfen")


# ---- Route: POST /api/stempel {aktion: verwerfen}
class VerwerfenRoute(unittest.TestCase):
    """Die Route, die laufende Zeit verwirft: nur mit JSON-Kopf und von der eigenen Seite, Fehler ohne Echo, nichts gebucht."""

    def setUp(self):
        """Eigener Dienst mit leerer Datenbank im Temp-Ordner (nie die echte Datenbank)."""
        import server
        from daten import stempel
        self.stempel = stempel
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def _uhr(self, wann: datetime):
        """Hält die Uhr der Route auf wann (Ortszeit)."""
        fest = self.stempel._ortszeit(wann)
        p = mock.patch.object(self.stempel, "jetzt", lambda: fest)
        p.start()
        self.addCleanup(p.stop)

    def _anfrage(self, daten, kopf=None) -> tuple:
        """POST /api/stempel mit kopf (ab Werk JSON von der eigenen Seite); liefert (Status, Antworttext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("POST", "/api/stempel", body=json.dumps(daten).encode(), headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        """Ohne JSON-Kopf, von fremder Seite oder mit fremdem Origin: abgelehnt, die laufende Zeit bleibt."""
        self._uhr(datetime(2026, 12, 1, 12, 0))
        self.db.stempel_setzen("ho", datetime(2026, 12, 1, 8, 0))
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                s, text = self._anfrage({"aktion": "verwerfen", "x": "<script>boese()</script>"}, kopf)
                self.assertIn(s, (403, 415))
                self.assertNotIn("<script>", text)
                self.assertIsNotNone(self.db.stempel_lesen())

    def test_unbekannte_aktion_ohne_echo(self):
        """Eine erfundene Aktion: Fehler ohne Echo der Eingabe und ohne interne Details; die Zeit bleibt."""
        self._uhr(datetime(2026, 12, 1, 12, 0))
        self.db.stempel_setzen("ho", datetime(2026, 12, 1, 8, 0))
        s, text = self._anfrage({"aktion": "<img src=x onerror=boese()>verwerfen"})
        self.assertEqual(s, 400)
        self.assertNotIn("onerror", text)
        self.assertNotIn("Traceback", text)
        self.assertIsNotNone(self.db.stempel_lesen())

    def test_verwerfen_bucht_nichts_an_grenzen(self):
        """Jahreswechsel, Schaltjahr, Feiertag, über Mitternacht und 0 Minuten: nach dem Verwerfen keine Uhr und kein Tag."""
        faelle = [(datetime(2026, 12, 31, 23, 50), datetime(2027, 1, 1, 0, 10)),      # Jahreswechsel über Mitternacht
                  (datetime(2028, 2, 29, 8, 0), datetime(2028, 2, 29, 16, 0)),        # Schalttag
                  (datetime(2028, 2, 28, 23, 0), datetime(2028, 2, 29, 0, 30)),       # Mitternacht in den Schalttag
                  (datetime(2026, 12, 25, 9, 0), datetime(2026, 12, 25, 11, 0)),      # Feiertag
                  (datetime(2026, 12, 1, 12, 0), datetime(2026, 12, 1, 12, 0))]       # 0 Minuten
        for start, jetzt in faelle:
            with self.subTest(start=start.isoformat()):
                p = mock.patch.object(self.stempel, "jetzt", lambda j=jetzt: self.stempel._ortszeit(j))
                p.start()
                try:
                    self.db.stempel_setzen("ho", start)
                    s, text = self._anfrage({"aktion": "verwerfen"})
                    self.assertEqual(s, 200, text)
                    self.assertIsNone(self.db.stempel_lesen())
                    self.assertEqual(list(self.db.tage_alle()), [])
                finally:
                    p.stop()


if __name__ == "__main__":
    unittest.main()
