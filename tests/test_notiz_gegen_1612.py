# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Notiz in der Karte Heute“ (Auftrag 16.12.2026), nach der Vorgabe geschrieben, nicht nach dem Code des Entwicklungsteams:
Die Karte „Heute“ (heuteKarte in seiten/start.js) hat einen Textknopf „Notiz“ bzw. zeigt die vorhandene Anmerkung gekürzt. Ein Tipp öffnet ein Eingabefeld
IN der Karte (kein Tag-Blatt, kein blatt()-Aufruf). „Speichern“ sendet einen PUT /tag für heute mit notiz = Eingabe; die übrigen Felder des Tages (Stunden,
Art, Kommen/Gehen) bleiben, denn die Route ersetzt den ganzen Tag. Abbrechen und Escape senden nichts; ein Fehler der Route lässt die Eingabe stehen. Das gilt
mit laufender Uhr und ohne. Das Feld und der Knopf haben einen Namen für Screenreader; eine Anmerkung mit <script> erscheint maskiert.

Prüfweg: Die Skripte der Oberfläche bis seiten/start.js laufen in Node (vm) mit Platzhaltern für den Dienst (api) und einem kleinen DOM aus Text (Baum,
Selektoren, Ereignisse mit Aufstieg), denn das Feld entsteht erst durch den Klick. Klick wie im Browser über data-klick (AKTIONEN in anlauf.js, hier nach Namen
aufgelöst). Elemente werden über Text und Rolle gefunden, nicht über IDs des Entwicklungsteams; wo nötig, stehen die Namen als Konstanten oben.
Nur erfundene Zeiten. Erwartung bis zum Merge: rot."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, skripte  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
GELADEN = [d for d in skripte()[:skripte().index("seiten/start.js") + 1]]   # anlauf.js nicht: es startet beim Laden die App

# Namen, die die Leitung beim Merge an das Ergebnis des Entwicklungsteams anpasst (Elemente sonst über Text gesucht)
KARTE = ".heute-karte"                                  # Wurzel der Karte „Heute“ (heuteKarte)
KNOPF_NOTIZ = "Notiz"                                   # Text des Knopfes ohne Anmerkung
KNOPF_SPEICHERN, KNOPF_ABBRECHEN = "Speichern", "Abbrechen"
EINGABE = "textarea, input"                             # das Eingabefeld der Notiz in der Karte (die Karte hat sonst keine Felder)
KUERZEN = ".hk-notiz>#hk-notiz-knopf>span"             # Regel in seiten/start.css, die eine lange Anmerkung auf dem Knopf mit … kürzt (nach Breite, nicht nach Zeichen)
BINDEN = "heuteNotizBinden"                             # bindet Knopf und Feld nach dem Zeichnen (die Seite ruft es über window.nachher)
NAME_FELD = r"notiz|anmerkung"                          # der Name von Knopf und Feld für Screenreader nennt eines davon
HEUTE = "2030-03-06"                                    # fester Tag der Prüfung (Mittwoch)
ZEITEN = ("07:30", "12:00")                             # Kommen und Gehen des heutigen Tages mit Eintrag: dürfen nicht verloren gehen
KURZ = "Arzt um 9"
LANG = "Besprechung mit dem Team über die neue Planung des Quartals, danach Termin beim Amt wegen der Unterlagen und Rückruf der Werkstatt am Nachmittag"
SKRIPT_NOTIZ = "<script>alert(1)</script>"
EINGABE_NEU = "Neue Anmerkung 42"

# Node-Programm: kleines DOM aus Text, lädt die Skripte, zeichnet die Karte, klickt, trägt ein und meldet alles als JSON.
PROGRAMM = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const [web, dateienJson, fallJson, konfigJson] = process.argv.slice(1), fall = JSON.parse(fallJson), K = JSON.parse(konfigJson);
const leer = () => new Proxy(function () {}, {get: (z, k) => k === Symbol.toPrimitive ? () => "" : k === "then" ? undefined : leer(), apply: () => leer(), construct: () => leer()});

// ---- kleines DOM aus Text: Baum, Selektoren, Ereignisse mit Aufstieg (genug für „Feld in der Karte öffnen und speichern“)
const VOID = new Set(["input", "br", "img", "hr", "meta", "link"]);
const dec = s => s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&");
const encT = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const encA = s => encT(s).replace(/"/g, "&quot;");
class Ev { constructor(type, init = {}) { Object.assign(this, {type, bubbles: true, defaultPrevented: false}, init); } preventDefault() { this.defaultPrevented = true; } stopPropagation() { this.gestoppt = true; } stopImmediatePropagation() { this.gestoppt = true; } }
class Txt { constructor(t) { this.text = t; this.parentNode = null; } }
const kebab = k => k.replace(/[A-Z]/g, c => "-" + c.toLowerCase());
const teile = s => { const l = []; let tiefe = 0, a = ""; for (const c of s) { if (c === "(" || c === "[") tiefe++; if (c === ")" || c === "]") tiefe--; if (c === "," && !tiefe) { l.push(a); a = ""; } else a += c; } l.push(a); return l.map(x => x.trim()).filter(Boolean); };
function kette(sel) {                                      // "a > b c" -> [[" ", "a"], [">", "b"], [" ", "c"]]
  const r = []; let komb = " ", aktuell = "", tiefe = 0;
  for (const c of sel.trim()) {
    if (c === "[" || c === "(") tiefe++; if (c === "]" || c === ")") tiefe--;
    if (!tiefe && (c === " " || c === ">")) { if (aktuell) { r.push([komb, aktuell]); aktuell = ""; komb = " "; } if (c === ">") komb = ">"; }
    else aktuell += c;
  }
  if (aktuell) r.push([komb, aktuell]);
  return r;
}
function passt(el, comp) {
  const m = comp.match(/^([a-zA-Z][\w-]*|\*)?((?:[#.][\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?)*)$/);
  if (!m) return false;
  if (m[1] && m[1] !== "*" && el.tagName !== m[1].toUpperCase()) return false;
  for (const t of (m[2].match(/[#.][\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?/g) || [])) {
    if (t[0] === "#") { if (el.id !== t.slice(1)) return false; }
    else if (t[0] === ".") { if (!el.classList.contains(t.slice(1))) return false; }
    else if (t[0] === "[") {
      const a = t.slice(1, -1).match(/^([\w-]+)(?:([~^$*|]?=)["']?([^"']*)["']?)?$/); if (!a) return false;
      const w = el.getAttribute(a[1]); if (w === null) return false;
      if (a[2] === "=" && w !== a[3]) return false; if (a[2] === "^=" && !w.startsWith(a[3])) return false; if (a[2] === "*=" && !w.includes(a[3])) return false;
    } else if (t.startsWith(":not(")) { if (passt(el, t.slice(5, -1))) return false; }
  }
  return true;
}
function kettePasst(el, k, i) {
  if (!el || !el.tagName || !passt(el, k[i][1])) return false;
  if (i === 0) return true;
  if (k[i][0] === ">") return kettePasst(el.parentNode, k, i - 1);
  for (let p = el.parentNode; p; p = p.parentNode) if (p.tagName && kettePasst(p, k, i - 1)) return true;
  return false;
}
class El {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.attrs = new Map(); this.knoten = []; this.parentNode = null; this.hoerer = {}; this._v = undefined; this._ch = undefined; this.style = {setProperty() {}, removeProperty() {}}; this.scrollTop = 0; }
  get children() { return this.knoten.filter(k => k instanceof El); }
  get firstElementChild() { return this.children[0] || null; }
  get parentElement() { return this.parentNode instanceof El ? this.parentNode : null; }
  get isConnected() { return true; }
  get offsetParent() { return this.parentNode; }
  get nextElementSibling() { const l = this.parentNode ? this.parentNode.children : []; return l[l.indexOf(this) + 1] || null; }
  get id() { return this.attrs.get("id") || ""; } set id(v) { this.attrs.set("id", String(v)); }
  get className() { return this.attrs.get("class") || ""; } set className(v) { this.attrs.set("class", String(v)); }
  get classList() { const s = this, l = () => (s.attrs.get("class") || "").split(/\s+/).filter(Boolean), z = a => s.attrs.set("class", a.join(" "));
    return {contains: c => l().includes(c), add: (...c) => z([...new Set([...l(), ...c])]), remove: (...c) => z(l().filter(x => !c.includes(x))), toggle: (c, f) => { const h = l().includes(c), w = f === undefined ? !h : f; z(w ? [...new Set([...l(), c])] : l().filter(x => x !== c)); return w; }}; }
  get dataset() { const s = this; return new Proxy({}, {get: (z, k) => typeof k === "string" ? (s.attrs.has("data-" + kebab(k)) ? s.attrs.get("data-" + kebab(k)) : undefined) : undefined, set: (z, k, v) => { s.attrs.set("data-" + kebab(k), String(v)); return true; }, has: (z, k) => s.attrs.has("data-" + kebab(k))}); }
  get hidden() { return this.attrs.has("hidden"); } set hidden(v) { v ? this.attrs.set("hidden", "") : this.attrs.delete("hidden"); }
  get disabled() { return this.attrs.has("disabled"); } set disabled(v) { v ? this.attrs.set("disabled", "") : this.attrs.delete("disabled"); }
  get open() { return this.attrs.has("open"); } set open(v) { v ? this.attrs.set("open", "") : this.attrs.delete("open"); }
  get checked() { return this._ch ?? this.attrs.has("checked"); } set checked(v) { this._ch = !!v; }
  get type() { return this.attrs.get("type") || (this.tagName === "BUTTON" ? "submit" : "text"); } set type(v) { this.attrs.set("type", v); }
  get title() { return this.attrs.get("title") || ""; } set title(v) { this.attrs.set("title", v); }
  get value() { if (this._v !== undefined) return this._v; return this.tagName === "TEXTAREA" ? this.textContent : this.attrs.get("value") || ""; } set value(v) { this._v = String(v ?? ""); }
  get textContent() { return this.knoten.map(k => k instanceof El ? k.textContent : k.text).join(""); }
  set textContent(t) { this.knoten = [new Txt(String(t))]; this.knoten[0].parentNode = this; }
  get innerHTML() { return this.knoten.map(k => k instanceof El ? k.outerHTML : encT(k.text)).join(""); }
  set innerHTML(h) { this.knoten = []; parse(h, this); }
  get outerHTML() {
    const a = [...this.attrs].filter(([n]) => !(this.tagName === "INPUT" && n === "value" && this._v !== undefined)).map(([n, v]) => ` ${n}="${encA(v)}"`).join("") + (this.tagName === "INPUT" && this._v !== undefined ? ` value="${encA(this._v)}"` : "");
    return VOID.has(this.tagName.toLowerCase()) ? `<${this.tagName.toLowerCase()}${a}>` : `<${this.tagName.toLowerCase()}${a}>${this.innerHTML}</${this.tagName.toLowerCase()}>`;
  }
  getAttribute(n) { return this.attrs.has(n) ? this.attrs.get(n) : null; }
  setAttribute(n, v) { this.attrs.set(n, String(v)); } removeAttribute(n) { this.attrs.delete(n); } hasAttribute(n) { return this.attrs.has(n); }
  toggleAttribute(n, f) { const w = f === undefined ? !this.attrs.has(n) : f; w ? this.attrs.set(n, "") : this.attrs.delete(n); return w; }
  matches(sel) { return teile(sel).some(s => { const k = kette(s); return kettePasst(this, k, k.length - 1); }); }
  closest(sel) { for (let e = this; e instanceof El; e = e.parentNode) if (e.matches(sel)) return e; return null; }
  contains(x) { for (let e = x; e; e = e.parentNode) if (e === this) return true; return false; }
  querySelectorAll(sel) { const r = []; const gehe = e => { for (const k of e.children) { if (k.matches(sel)) r.push(k); gehe(k); } }; gehe(this); return r; }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  appendChild(k) { k.parentNode?.entfernen?.(k); this.knoten.push(k); k.parentNode = this; return k; } append(...l) { l.forEach(k => this.appendChild(typeof k === "string" ? new Txt(k) : k)); }
  entfernen(k) { this.knoten = this.knoten.filter(x => x !== k); }
  remove() { this.parentNode?.entfernen(this); this.parentNode = null; }
  insertAdjacentHTML(pos, h) { const t = new El("div"); parse(h, t); const l = [...t.knoten]; l.forEach(k => k.parentNode = pos === "beforeend" || pos === "afterbegin" ? this : this.parentNode);
    if (pos === "beforeend") this.knoten.push(...l); else if (pos === "afterbegin") this.knoten.unshift(...l); else { const p = this.parentNode, i = p.knoten.indexOf(this); p.knoten.splice(pos === "beforebegin" ? i : i + 1, 0, ...l); } }
  replaceWith(...l) { const p = this.parentNode, i = p.knoten.indexOf(this); l.forEach(k => k.parentNode = p); p.knoten.splice(i, 1, ...l); this.parentNode = null; }
  replaceChildren(...l) { this.knoten = []; l.forEach(k => this.appendChild(k)); }
  addEventListener(t, f) { (this.hoerer[t] ||= []).push(f); } removeEventListener(t, f) { this.hoerer[t] = (this.hoerer[t] || []).filter(x => x !== f); }
  dispatchEvent(ev) {
    ev.target ||= this;
    for (let e = this; e && !ev.gestoppt; e = ev.bubbles ? e.parentNode : null) { ev.currentTarget = e; for (const f of [...(e.hoerer?.[ev.type] || [])]) f.call(e, ev); if (typeof e["on" + ev.type] === "function") e["on" + ev.type](ev); }
    return !ev.defaultPrevented;
  }
  click() { this.dispatchEvent(new Ev("click")); }
  focus() { doc.activeElement = this; this.dispatchEvent(new Ev("focus", {bubbles: false})); } blur() { if (doc.activeElement === this) doc.activeElement = doc.body; }
  select() {} setSelectionRange() {} scrollIntoView() {} getBoundingClientRect() { return {top: 0, left: 0, width: 0, height: 0, right: 0, bottom: 0}; }
}
function parse(h, wurzel) {
  const stapel = [wurzel], re = /<!--[\s\S]*?-->|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:\s+[^\s=>\/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>|([^<]+|<)/g;
  for (let m; (m = re.exec(h));) {
    const oben = stapel[stapel.length - 1];
    if (m[1]) { const i = stapel.map(e => e.tagName).lastIndexOf(m[1].toUpperCase()); if (i > 0) stapel.length = i; }
    else if (m[2]) {
      const e = new El(m[2]); for (const a of m[3].matchAll(/([^\s=>\/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) e.attrs.set(a[1], dec(a[2] ?? a[3] ?? a[4] ?? ""));
      e.parentNode = oben; oben.knoten.push(e); if (!VOID.has(m[2].toLowerCase()) && !m[4]) stapel.push(e);
    } else if (m[5]) { const t = new Txt(dec(m[5])); t.parentNode = oben; oben.knoten.push(t); }
  }
}
const doc = new El("html"); doc.body = new El("body"); doc.body.parentNode = doc; doc.knoten.push(doc.body); doc.activeElement = doc.body;
doc.documentElement = doc; doc.createElement = t => new El(t); doc.getElementById = i => doc.body.querySelector("#" + i);
doc.createTextNode = t => new Txt(t); doc.hasFocus = () => true; doc.readyState = "complete";

const FEST = new Date(2030, 2, 6, 10, 15, 20).getTime();          // Mittwoch 06.03.2030, 10:15
class FestDatum extends Date { constructor(...a) { a.length ? super(...a) : super(FEST); } static now() { return FEST; } }
const ctx = vm.createContext({console, Date: FestDatum, setTimeout: (f, ms) => { if (ms <= 50) setImmediate(f); return 0; }, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: f => { setImmediate(() => f(0)); return 0; }, addEventListener() {}, removeEventListener() {}, getComputedStyle: leer(), ResizeObserver: leer(), CSS: leer(), performance: {now: () => 0},
  document: doc, window: leer(), navigator: leer(), localStorage: leer(), sessionStorage: leer(), location: leer(), history: leer(), matchMedia: leer(), fetch: leer()});
for (const d of JSON.parse(dateienJson)) vm.runInContext(fs.readFileSync(path.join(web, d), "utf8"), ctx, {filename: d});
const log = [];
ctx.__log = log; ctx.__fall = fall;
vm.runInContext(`
  KONFIG.ho_modus = "kein";
  const __tag = v => { const d = new Date(Date.now() - v * 86400000); return iso(d.getFullYear(), d.getMonth() + 1, d.getDate()); };
  stempelDaten = __fall.laeuft
    ? {laeuft: true, art: "dst", start_datum: __tag(0), start_text: "07:30", sekunden: 9900, t0: Date.now(), heute: {ho: "", dst: ""}}
    : {laeuft: false, letzter_ort: "dst", heute: {ho: "", dst: ""}};
  // der heutige Tag: ohne Uhr mit einem Eintrag 07:30 bis 12:00 (4:30 Homeoffice), mit laufender Uhr noch leer
  var __heute = __fall.laeuft ? {datum: __tag(0), ho: "", dst: "", art: "", notiz: __fall.notiz, konto: 0, eintraege: []}
    : {datum: __tag(0), ho: "04:30", dst: "", art: "", notiz: __fall.notiz, konto: 0, kommen: "07:30", gehen: "12:00", pause: "", eintraege: [{art: "ho", kommen: "07:30", gehen: "12:00", hand: ""}]};
  api = async (methode, pfad, body) => {
    __log.push({was: "api", methode, pfad, body: body || null});
    const schreibt = methode !== "GET" && /^\\/tag(\\/|$)/.test(pfad);
    if (schreibt && __fall.api_fehler) throw new Error("Tag gesperrt");
    if (schreibt) return {ok: true};
    if (methode === "GET" && /^\\/tag(\\/|$)/.test(pfad)) return JSON.parse(JSON.stringify(__heute));
    if (methode === "GET" && /^\\/woche/.test(pfad)) return {tage: [JSON.parse(JSON.stringify(__heute))]};
    return stempelDaten;
  };
  const __blatt = () => { __log.push({was: "blatt"}); };
  blatt = __blatt; stempelBlatt = async () => __blatt(); tagBearbeiten = async () => __blatt(); heuteEintragen = async () => __blatt(); eintragNeu = async () => __blatt();
  rueckgaengigZeigen = () => false;
  stempelUebernehmen = daten => { stempelDaten = daten; stempelDaten.t0 = Date.now(); };
  vorschauMeldet = () => false;
  zeigen = async () => {};
  toastFehler = t => { __log.push({was: "fehler", text: String(t)}); };
  formFehler = (box, t) => { __log.push({was: "fehler", text: String(t)}); };
  meldungOben = t => { __log.push({was: "meldung", text: String(t)}); };
  toast = t => { __log.push({was: "meldung", text: String(t)}); };
`, ctx);
const warte = async () => { for (let i = 0; i < 8; i++) await new Promise(r => setImmediate(r)); await new Promise(r => setTimeout(r, 15)); };
const text = e => e.textContent.replace(/\s+/g, " ").trim();
const karte = () => doc.body.querySelector(K.karte);
const alle = sel => (karte() || doc.body).querySelectorAll(sel);
const knopfMit = pruefung => alle("button").find(b => pruefung(text(b)));
// Name für Screenreader: aria-label, aria-labelledby, label[for], umgebendes label, sonst bei Knöpfen der Text
function name(e) {
  if (!e) return "";
  const l = e.getAttribute("aria-label"); if (l && l.trim()) return l.trim();
  const b = e.getAttribute("aria-labelledby"); if (b) { const t = b.split(/\s+/).map(i => doc.getElementById(i)).filter(Boolean).map(text).join(" ").trim(); if (t) return t; }
  if (e.id) { const lab = doc.body.querySelector(`label[for="${e.id}"]`); if (lab && text(lab)) return text(lab); }
  const um = e.closest("label"); if (um && text(um)) return text(um);
  return e.tagName === "BUTTON" ? text(e) : "";
}
async function klick(e) {                                          // wie der Browser: Ereignis mit Aufstieg, dann die Aktion aus data-klick (AKTIONEN, hier nach Namen)
  e.dispatchEvent(new Ev("click"));
  const k = e.closest("[data-klick]");
  if (k && !k.disabled) await vm.runInContext(k.dataset.klick, ctx)(...(k.dataset.arg ? JSON.parse(k.dataset.arg) : []));
  await warte();
}
// sichtbar: weder das Feld noch ein Vorfahr trägt hidden (ein verborgenes Feld ist für die Person zu)
const sichtbar = e => { for (let x = e; x instanceof El; x = x.parentNode) if (x.hidden) return false; return true; };
const feld = () => alle(K.eingabe).find(e => !["checkbox", "radio", "button", "hidden", "submit"].includes(e.type) && sichtbar(e));
(async () => {
  const aus = {log};
  try {
    const st = vm.runInContext("stempelDaten", ctx), heute = vm.runInContext("__heute", ctx);
    const html = vm.runInContext("heuteKarte", ctx)(st, {soll_tag: 480}, heute, "Mi 06.03.2030");
    doc.body.innerHTML = `<div id="inhalt">${html}</div><div id="blatt"><div id="blatt-inh"></div></div>`;
    aus.html = html;
    vm.runInContext(K.binden, ctx)();                               // wie window.nachher nach dem Zeichnen der Seite
    const vorn = fall.notiz ? fall.notiz.slice(0, 10) : K.knopf_notiz;
    const knopf = knopfMit(t => t.includes(vorn));
    aus.knopf = !!knopf; aus.knopf_text = knopf ? text(knopf) : ""; aus.knopf_name = name(knopf); aus.knopf_klasse = knopf ? knopf.className : "";
    aus.script_vorher = !!doc.body.querySelector("script");
    aus.ereignis_attr = alle("*").some(e => [...e.attrs.keys()].some(n => /^on/i.test(n)));
    if (knopf && fall.oeffnen !== false) {
      await klick(knopf);
      const f = feld();
      aus.feld = !!f; aus.feld_in_karte = !!(f && karte() && karte().contains(f)); aus.feld_wert = f ? f.value : null; aus.feld_name = name(f);
      aus.script_offen = !!doc.body.querySelector("script");
      aus.html_offen = karte() ? karte().innerHTML : "";
      if (f && fall.eingabe !== undefined) { f.value = fall.eingabe; f.dispatchEvent(new Ev("input")); f.dispatchEvent(new Ev("change")); }
      const mit = n => knopfMit(t => t === n);
      if (fall.aktion === "speichern") { const b = mit(K.speichern); aus.speichern_da = !!b; if (b) await klick(b); }
      if (fall.aktion === "abbrechen") { const b = mit(K.abbrechen); aus.abbrechen_da = !!b; if (b) await klick(b); }
      if (fall.aktion === "escape" && f) { f.dispatchEvent(new Ev("keydown", {key: "Escape", code: "Escape"})); await warte(); }
      const nach = feld();
      aus.feld_danach = !!nach; aus.feld_wert_danach = nach ? nach.value : null; aus.karte_text_danach = karte() ? text(karte()) : "";
    }
    if (fall.gegenprobe) { const b = knopfMit(t => t === "Heute eintragen"); if (b) await klick(b); }
  } catch (e) { aus.fehler = String(e && e.stack || e); }
  console.log(JSON.stringify(aus));
})();
"""


def lauf(laeuft: bool = False, notiz: str = "", **fall) -> dict:
    """Führt das Node-Programm für einen Fall aus: Uhr läuft oder steht (laeuft), Anmerkung des heutigen Tages (notiz); weitere Schlüssel: oeffnen (False:
    nur zeichnen), eingabe (Text ins Feld), aktion (speichern, abbrechen, escape), api_fehler (die Tag-Route schlägt fehl), gegenprobe.
    Rückgabe: Befunde des Knopfes und des Feldes, Protokoll der Aufrufe; Fehler im JS stehen in „fehler“."""
    fall.update(laeuft=laeuft, notiz=notiz)
    konfig = {"karte": KARTE, "knopf_notiz": KNOPF_NOTIZ, "speichern": KNOPF_SPEICHERN, "abbrechen": KNOPF_ABBRECHEN, "eingabe": EINGABE, "binden": BINDEN}
    aus = subprocess.run(["node", "-e", PROGRAMM, "--", WEB, json.dumps(GELADEN), json.dumps(fall), json.dumps(konfig)],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    if aus.returncode:
        raise AssertionError(f"Node brach ab: {aus.stderr[-800:]}")
    return json.loads(aus.stdout.strip().splitlines()[-1])


def schreibzugriffe(e: dict) -> list:
    """Alle schreibenden Aufrufe (nicht GET) an die Tag-Route aus dem Protokoll."""
    return [x for x in e["log"] if x["was"] == "api" and x["methode"] != "GET" and x["pfad"].split("/")[1:2] == ["tag"]]


def hat(e: dict, was: str) -> bool:
    """Steht ein Eintrag der Art was (blatt, fehler, meldung) im Protokoll?"""
    return any(x["was"] == was for x in e["log"])


def ohne_fehler(test: unittest.TestCase, e: dict, knopf: bool = True, feld: bool = False) -> dict:
    """Der Prüfweg lief ohne Fehler im JS (sonst hängt die Meldung am Test); knopf: der Knopf der Karte ist gefunden, feld: danach steht ein Eingabefeld
    (so scheitern Folgetests mit einer klaren Meldung statt mit einem fehlenden Schlüssel). Rückgabe e."""
    test.assertNotIn("fehler", e)
    if knopf:
        test.assertTrue(e.get("knopf"), "kein Knopf „Notiz“ bzw. mit der Anmerkung in der Karte Heute")
    if feld:
        test.assertTrue(e.get("feld"), "nach dem Tipp steht kein Eingabefeld")
    return e


def der_eine_put(test: unittest.TestCase, e: dict) -> dict:
    """Genau ein Schreibzugriff PUT/POST an die Tag-Route, für heute, ohne Blatt und ohne Stempel-Aufruf; Rückgabe sein Rumpf."""
    test.assertFalse(hat(e, "blatt"), "Speichern öffnet ein Blatt")
    test.assertEqual([x for x in e["log"] if x["was"] == "api" and x["pfad"] == "/stempel"], [], "Notiz berührt die Stempeluhr")
    w = schreibzugriffe(e)
    test.assertEqual(len(w), 1, f"erwartet genau einen Schreibzugriff an /tag, gefunden: {w}")
    test.assertIn(w[0]["methode"], ("PUT", "POST"))
    test.assertEqual((w[0]["body"] or {}).get("datum") or w[0]["pfad"].rsplit("/", 1)[-1], HEUTE)
    return w[0]["body"]


@MIT_NODE
class Gegenprobe(unittest.TestCase):
    """Der Prüfweg selbst trägt: Das kleine DOM zeichnet die Karte, ein Klick über data-klick erreicht die Aktion. Ist das rot, sagen die anderen nichts."""

    def test_heute_eintragen_erreicht_die_aktion_im_pruefweg(self):
        """Der Klick auf „Heute eintragen“ ruft über data-klick die Blatt-Aktion: Das Protokoll zeigt blatt, ohne Fehler und ohne Schreibzugriff."""
        e = ohne_fehler(self, lauf(gegenprobe=True, oeffnen=False), knopf=False)
        self.assertTrue(hat(e, "blatt"))
        self.assertEqual(schreibzugriffe(e), [])


@MIT_NODE
class Knopf(unittest.TestCase):
    """Der Knopf der Karte: „Notiz“ ohne Anmerkung, sonst die Anmerkung gekürzt; mit Namen für Screenreader."""

    def test_ohne_anmerkung_leiser_textknopf_notiz(self):
        """Ohne Anmerkung steht ein Knopf „Notiz“ in der Karte, mit und ohne laufende Uhr; er ist ein leiser Textknopf, nicht der Hauptknopf (prim)."""
        for laeuft in (False, True):
            with self.subTest(laeuft=laeuft):
                e = ohne_fehler(self, lauf(laeuft, oeffnen=False))
                self.assertTrue(e["knopf"], "kein Knopf „Notiz“ in der Karte Heute")
                self.assertNotIn("prim", e["knopf_klasse"].split())

    def test_kurze_anmerkung_steht_ganz_im_knopf(self):
        """Eine kurze Anmerkung erscheint vollständig auf dem Knopf."""
        for laeuft in (False, True):
            with self.subTest(laeuft=laeuft):
                e = ohne_fehler(self, lauf(laeuft, KURZ, oeffnen=False))
                self.assertTrue(e["knopf"], "kein Knopf mit der Anmerkung")
                self.assertIn(KURZ, e["knopf_text"])

    def test_lange_anmerkung_wird_gekuerzt(self):
        """Eine lange Anmerkung steht gekürzt auf dem Knopf: Anfang sichtbar, der Rest einzeilig mit … abgeschnitten. Gekürzt wird in start.css nach der
        Breite der Karte (so nutzt die breite Ansicht den Platz, die schmale bricht nicht um), deshalb prüft der Test die Regel statt der Zeichenzahl."""
        e = ohne_fehler(self, lauf(False, LANG, oeffnen=False))
        self.assertTrue(e["knopf"], "kein Knopf mit der Anmerkung")
        self.assertIn(LANG[:10], e["knopf_text"])
        css = open(os.path.join(WEB, "seiten", "start.css"), encoding="utf-8").read().replace(" ", "")
        regel = re.search(re.escape(KUERZEN.replace(" ", "")) + r"\{([^}]*)\}", css)
        self.assertIsNotNone(regel, f"keine Regel {KUERZEN} in start.css")
        for teil in ("text-overflow:ellipsis", "white-space:nowrap", "overflow:hidden"):
            self.assertIn(teil, regel.group(1), f"die lange Anmerkung wird nicht gekürzt ({teil} fehlt)")

    def test_knopf_hat_namen_fuer_screenreader(self):
        """Der Knopf hat einen nicht leeren Namen (Text oder aria-label), ohne und mit Anmerkung."""
        for notiz in ("", KURZ, LANG):
            with self.subTest(notiz=notiz[:12]):
                e = ohne_fehler(self, lauf(False, notiz, oeffnen=False))
                self.assertTrue(e["knopf"])
                self.assertTrue(e["knopf_name"].strip())

    def test_name_nennt_notiz_oder_anmerkung(self):
        """Der Name des Knopfes sagt, worum es geht (Notiz oder Anmerkung), auch wenn der sichtbare Text nur die gekürzte Anmerkung ist."""
        e = ohne_fehler(self, lauf(False, LANG, oeffnen=False))
        self.assertRegex(e["knopf_name"].lower(), NAME_FELD)


@MIT_NODE
class Oeffnen(unittest.TestCase):
    """Der Tipp öffnet ein Eingabefeld in der Karte, kein Blatt, ohne etwas zu senden."""

    def test_tipp_oeffnet_feld_in_der_karte(self):
        """Tipp auf den Knopf: ein Feld steht in der Karte Heute, ohne Blatt und ohne Schreibzugriff, mit und ohne laufende Uhr."""
        for laeuft in (False, True):
            with self.subTest(laeuft=laeuft):
                e = ohne_fehler(self, lauf(laeuft))
                self.assertTrue(e["knopf"], "kein Knopf Notiz")
                self.assertFalse(hat(e, "blatt"), "der Tipp öffnet ein Blatt statt eines Feldes in der Karte")
                self.assertTrue(e["feld"], "kein Eingabefeld nach dem Tipp")
                self.assertTrue(e["feld_in_karte"], "das Feld steht nicht in der Karte Heute")
                self.assertEqual(schreibzugriffe(e), [])

    def test_feld_zeigt_vorhandene_anmerkung_ganz(self):
        """Mit einer langen Anmerkung zeigt das Feld sie vollständig, nicht gekürzt."""
        e = ohne_fehler(self, lauf(False, LANG), feld=True)
        self.assertEqual(e["feld_wert"], LANG)

    def test_feld_ohne_anmerkung_ist_leer(self):
        """Ohne Anmerkung ist das Feld leer."""
        e = ohne_fehler(self, lauf(False), feld=True)
        self.assertEqual(e["feld_wert"], "")

    def test_feld_hat_namen_fuer_screenreader(self):
        """Das Feld hat einen Namen (aria-label, aria-labelledby oder Label), der Notiz oder Anmerkung nennt."""
        e = ohne_fehler(self, lauf(False), feld=True)
        self.assertTrue(e["feld"])
        self.assertRegex(e["feld_name"].lower(), NAME_FELD)


@MIT_NODE
class Speichern(unittest.TestCase):
    """Speichern sendet die Notiz an die Tag-Route für heute und lässt den übrigen Tag stehen."""

    def test_speichern_sendet_notiz_fuer_heute(self):
        """Eingabe plus „Speichern“: genau ein PUT/POST an /tag mit datum heute und notiz = Eingabe, ohne Blatt und ohne Stempel-Aufruf."""
        for laeuft in (False, True):
            with self.subTest(laeuft=laeuft):
                e = ohne_fehler(self, lauf(laeuft, eingabe=EINGABE_NEU, aktion="speichern"))
                self.assertTrue(e.get("speichern_da"), "kein Knopf „Speichern“ in der Karte")
                self.assertEqual(der_eine_put(self, e)["notiz"], EINGABE_NEU)

    def test_speichern_ersetzt_vorhandene_anmerkung(self):
        """Mit vorhandener Anmerkung ersetzt die geänderte Eingabe sie."""
        e = ohne_fehler(self, lauf(False, KURZ, eingabe=EINGABE_NEU, aktion="speichern"))
        self.assertEqual(der_eine_put(self, e)["notiz"], EINGABE_NEU)

    def test_leeres_feld_loescht_anmerkung(self):
        """Leeres Feld plus „Speichern“ sendet eine leere Notiz (die Anmerkung ist weg)."""
        e = ohne_fehler(self, lauf(False, KURZ, eingabe="", aktion="speichern"))
        self.assertEqual(der_eine_put(self, e)["notiz"], "")

    def test_sonderzeichen_gehen_unveraendert_hinaus(self):
        """Zeichen wie < > & \" werden als Text gesendet, nicht vorab maskiert (die Maskierung gehört in die Anzeige)."""
        roh = 'a < b & "c" > d'
        e = ohne_fehler(self, lauf(False, eingabe=roh, aktion="speichern"))
        self.assertEqual(der_eine_put(self, e)["notiz"], roh)

    def test_tag_ohne_uhr_behaelt_stunden_art_und_zeiten(self):
        """Der Tag mit Eintrag (4:30 Homeoffice, 07:30 bis 12:00): Stunden, Art und Zeiten stehen unverändert im Rumpf, sonst löscht die Route sie."""
        e = ohne_fehler(self, lauf(False, KURZ, eingabe=EINGABE_NEU, aktion="speichern"))
        body = der_eine_put(self, e)
        if body.get("kommen"):      # ein Kommen–Gehen geht wie im Tag-Blatt als Uhrzeiten mit Ort; die Route rechnet die Stunden daraus
            self.assertEqual((body["kommen"], body.get("gehen"), body.get("ort")), (*ZEITEN, "ho"), "Kommen, Gehen oder Ort weichen ab")
        else:
            self.assertEqual(body.get("ho"), "04:30", "Homeoffice-Stunden fehlen oder weichen ab")
        self.assertEqual(body.get("dst"), "")
        self.assertEqual(body.get("art", ""), "")
        gesendet = json.dumps(body)
        for zeit in ZEITEN:
            self.assertIn(zeit, gesendet, f"{zeit} geht verloren: die Route ersetzt den ganzen Tag")

    def test_tag_mit_laufender_uhr_bleibt_ohne_stunden(self):
        """Mit laufender Uhr ist der Tag noch leer: der Rumpf trägt keine erfundenen Stunden, Kommen oder Gehen, und die Uhr läuft weiter (kein Stempel-Aufruf)."""
        e = ohne_fehler(self, lauf(True, eingabe=EINGABE_NEU, aktion="speichern"))
        body = der_eine_put(self, e)
        self.assertEqual(body.get("ho", ""), "")
        self.assertEqual(body.get("dst", ""), "")
        self.assertEqual(body.get("art", ""), "")
        for zeit in ZEITEN + ("10:15",):
            self.assertNotIn(zeit, json.dumps(body))

    def test_fehler_der_route_laesst_eingabe_stehen(self):
        """Lehnt die Route ab, bleibt das Feld mit der Eingabe offen in der Karte und der Fehler wird gezeigt (Meldung oder Text in der Karte)."""
        for laeuft in (False, True):
            with self.subTest(laeuft=laeuft):
                e = ohne_fehler(self, lauf(laeuft, KURZ, eingabe=EINGABE_NEU, aktion="speichern", api_fehler=True))
                self.assertEqual(len(schreibzugriffe(e)), 1)
                self.assertTrue(e["feld_danach"], "das Feld ist nach dem Fehler weg, die Eingabe ging verloren")
                self.assertEqual(e["feld_wert_danach"], EINGABE_NEU)
                self.assertTrue(hat(e, "fehler") or hat(e, "meldung") or "Tag gesperrt" in e["karte_text_danach"], "der Fehler wird nicht gezeigt")


@MIT_NODE
class Abbrechen(unittest.TestCase):
    """Abbrechen und Escape verwerfen die Eingabe, ohne etwas zu senden."""

    def test_abbrechen_sendet_nichts_und_schliesst(self):
        """Eingabe, dann „Abbrechen“: kein Schreibzugriff, kein Blatt, das Feld ist zu."""
        for laeuft in (False, True):
            with self.subTest(laeuft=laeuft):
                e = ohne_fehler(self, lauf(laeuft, KURZ, eingabe=EINGABE_NEU, aktion="abbrechen"))
                self.assertTrue(e.get("abbrechen_da"), "kein Knopf „Abbrechen“ in der Karte")
                self.assertEqual(schreibzugriffe(e), [])
                self.assertFalse(hat(e, "blatt"))
                self.assertFalse(e["feld_danach"], "das Feld bleibt nach Abbrechen offen")

    def test_escape_sendet_nichts(self):
        """Eingabe, dann Escape im Feld: kein Schreibzugriff und kein Blatt."""
        for laeuft in (False, True):
            with self.subTest(laeuft=laeuft):
                e = ohne_fehler(self, lauf(laeuft, KURZ, eingabe=EINGABE_NEU, aktion="escape"), feld=True)
                self.assertTrue(e["feld"], "kein Feld zum Verwerfen")
                self.assertEqual(schreibzugriffe(e), [])
                self.assertFalse(hat(e, "blatt"))

    def test_escape_schliesst_das_feld(self):
        """Escape im Feld schließt es (die Eingabe ist verworfen)."""
        e = ohne_fehler(self, lauf(False, KURZ, eingabe=EINGABE_NEU, aktion="escape"), feld=True)
        self.assertFalse(e["feld_danach"], "Escape lässt das Feld offen")


@MIT_NODE
class Maskierung(unittest.TestCase):
    """Eine Anmerkung mit Auszeichnung wird nie als Code in die Seite gesetzt, weder auf dem Knopf noch im Feld."""

    def test_script_wird_als_text_gezeigt(self):
        """Anmerkung <script>alert(1)</script>: kein script-Element in der Karte, der Knopf zeigt die Zeichen als Text, das Feld hat sie unverändert."""
        for laeuft in (False, True):
            with self.subTest(laeuft=laeuft):
                e = ohne_fehler(self, lauf(laeuft, SKRIPT_NOTIZ))
                self.assertTrue(e["knopf"], "kein Knopf mit der Anmerkung")
                self.assertFalse(e["script_vorher"], "script-Element in der Karte")
                self.assertNotIn("<script", e["html"])
                self.assertIn("&lt;script&gt;", e["html"])
                self.assertIn("<script>", e["knopf_text"])
                self.assertFalse(e["script_offen"], "script-Element im geöffneten Feld")
                self.assertNotIn("<script", e["html_offen"])
                self.assertEqual(e["feld_wert"], SKRIPT_NOTIZ)

    def test_anfuehrungszeichen_brechen_kein_merkmal_auf(self):
        """Eine Anmerkung mit Anführungszeichen und Ereignis-Text (x" onfocus="alert(1)) erzeugt kein Ereignis-Merkmal."""
        e = ohne_fehler(self, lauf(False, 'x" onfocus="alert(1)'))
        self.assertTrue(e["knopf"])
        self.assertFalse(e["ereignis_attr"], "die Anmerkung hat ein Merkmal aufgebrochen")


if __name__ == "__main__":
    unittest.main()
