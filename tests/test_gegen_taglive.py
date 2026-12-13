# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Wunsch vom 23.11.2026 (Seite Tag mit laufender Stempeluhr, Kachel „Gleitzeit“ der Übersicht), unabhängig vom Bau geschrieben.

(1) Die Seite „Tag“ zeigt heute die laufende Stempeluhr mit: Karte „Heute“ mit Ist und Saldo samt laufender Zeit (Pausenregel wie beim Gehen),
    im Takt der Uhr nachgeführt; in der Liste eine Zeile „HO seit 17:36 · läuft“, die zur Stempeluhr führt und nicht wie ein fertiger Eintrag
    bearbeitet wird. Ein anderer Tag bleibt unverändert.
(2) Die Kachel „Gleitzeit“ der Übersicht springt auf der Seite Woche zur Karte „Gleitzeit-Verlauf“ (scrollt hin, Fokus auf die Überschrift);
    „Diese Woche“ bleibt bei #/woche.

Die Oberfläche läuft in Node: alle Skripte aus index.html außer anlauf.js (Start der App), dazu der Sekundentakt aus anlauf.js. Ein kleines
Ersatz-DOM baut den Baum aus dem HTML der Seite, beantwortet querySelector mit einfachen Selektoren und merkt sich textContent, innerHTML,
focus und scrollIntoView. Erfundene Antworten, keine Datenbank, keine echten Daten.

Handrechnung (Fall aus dem Wunsch, Mo 23.11.2026 18:15): Eintrag 06:03–12:13 = 06:10 (370 Minuten, so geliefert von /woche),
laufend HO seit 17:36 = 00:39 (unter 6 Stunden, keine Pause) -> Ist 06:49, Soll 08:00, Saldo −01:11. Eine Minute später: 06:50 und −01:10.
Pause über der Schwelle: Uhr seit 11:50 = 06:25, Regel 6:00/0:30 anteilig -> 25 Minuten Pause, Ist 06:00, Saldo −02:00 (wie „Gehen“ es bucht)."""
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from datetime import datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen, skripte  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from daten import konfig, stempel  # noqa: E402

# ---- Namen und Muster: an den Bau anpassen ------------------------------------------------------------------------------------
ZUSTAND_TAG = "tag/stempel-laeuft-live"            # Design-Zustand der Seite Tag mit laufender Uhr
ZUSTAND_START = "start/gleitzeit-sprung"           # Design-Zustand der Übersicht: Kachel „Gleitzeit“ antippen
LISTE_TAG = "tag-stempel-laeuft-live"              # derselbe Zustand, wie pruef_design.mjs --liste ihn nennt (Dateiname, Bindestrich)
LISTE_START = "start-gleitzeit-sprung"
STEMPEL_AKTION = "stempelBlatt"                    # Aktion, die das Blatt der Stempeluhr öffnet (data-klick)
STEMPEL_ZIELE = ("#/start/stempel",)               # oder ein Link, der die Stempeluhr öffnet
BEARBEITEN_AKTION = "tagBearbeiten"                # Aktion „fertigen Eintrag bearbeiten“
LAUF_KLASSE = re.compile(r"lauf|puls")             # Kennzeichen „läuft“ (Punkt/Puls) als Klasse in der Zeile
VERLAUF_TITEL = "Gleitzeit-Verlauf"                # Überschrift der Karte, zu der „Gleitzeit“ springt
ZEIT_TAKT_MS = 1000                                # Sekundentakt der Uhr (anlauf.js)
# ---------------------------------------------------------------------------------------------------------------------------------

HEUTE = "2026-11-23"                               # Montag, KW 48
PAUSEN = [[360, 30]]                               # Pausenregel ab Werk: über 6 Stunden 30 Minuten, anteilig

ERSATZ_DOM = r"""
const __leer = () => new Proxy(function () {}, {get: (z, k) => k === Symbol.toPrimitive ? () => "" : k === "then" ? undefined : k === "length" ? 0 : __leer(),
  apply: () => __leer(), set: () => true, construct: () => __leer()});
const LEER_TAGE = new Set(["br", "hr", "img", "input", "meta", "link", "circle", "line", "polyline", "path", "rect", "use", "source", "wbr"]);
const LOG = {fokus: [], scroll: [], geaendert: []};
function entities(s) { return s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, "\u00a0").replace(/&amp;/g, "&"); }
class El {
  constructor(tag, attrs, eltern) { this.tag = tag; this.attrs = attrs; this.parentElement = eltern; this.kinder = []; }
  get id() { return this.attrs.id || ""; }
  get className() { return this.attrs.class || ""; }
  get dataset() { const d = {}; for (const [k, v] of Object.entries(this.attrs)) if (k.startsWith("data-")) d[k.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase())] = v; return d; }
  get classList() { const el = this; return {contains: c => el.className.split(/\s+/).includes(c), add() {}, remove() {}, toggle() {}}; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k) { return k in this.attrs; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  removeAttribute(k) { delete this.attrs[k]; }
  get textContent() { return this.kinder.map(k => typeof k === "string" ? entities(k) : k.textContent).join(""); }
  set textContent(t) { const vorher = this.textContent; this.kinder = [String(t)]; LOG.geaendert.push([this, vorher, this.textContent]); }
  set innerText(t) { this.textContent = t; }
  get innerText() { return this.textContent; }
  set innerHTML(h) { const vorher = this.textContent; this.kinder = []; baue(String(h), this); LOG.geaendert.push([this, vorher, this.textContent]); }
  get innerHTML() { return this.kinder.map(k => typeof k === "string" ? k : k.outerHTML).join(""); }
  get outerHTML() { const a = Object.entries(this.attrs).map(([k, v]) => ` ${k}="${v}"`).join(""); return `<${this.tag}${a}>${this.innerHTML}</${this.tag}>`; }
  set hidden(v) {} get hidden() { return false; }
  get style() { return __leer(); }
  focus(o) { LOG.fokus.push([this, o || {}]); }
  scrollIntoView(o) { LOG.scroll.push(this); }
  closest(s) { for (let e = this; e instanceof El; e = e.parentElement) if (passt(e, s)) return e; return null; }
  querySelector(s) { return suche(this, s)[0] || null; }
  querySelectorAll(s) { return suche(this, s); }
  addEventListener() {} removeEventListener() {} append() {} appendChild() {} insertBefore() {} remove() {}
  getBoundingClientRect() { return {top: 0, bottom: 0, left: 0, right: 0, height: 0, width: 0}; }
  alle() { return this.kinder.filter(k => k instanceof El).flatMap(k => [k, ...k.alle()]); }
}
function baue(html, wurzel) {
  let akt = wurzel;
  for (const m of html.matchAll(/<!--[\s\S]*?-->|<\/([a-zA-Z0-9]+)\s*>|<([a-zA-Z0-9]+)((?:\s+[^\s=>\/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>|([^<]+)/g)) {
    if (m[5] !== undefined) { akt.kinder.push(m[5]); continue; }
    if (m[1]) { for (let e = akt; e !== wurzel && e; e = e.parentElement) if (e.tag === m[1].toLowerCase()) { akt = e.parentElement; break; } continue; }
    if (!m[2]) continue;
    const attrs = {};
    for (const a of (m[3] || "").matchAll(/([^\s=>\/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) attrs[a[1]] = entities(a[2] ?? a[3] ?? a[4] ?? "");
    const el = new El(m[2].toLowerCase(), attrs, akt); akt.kinder.push(el);
    if (!m[4] && !LEER_TAGE.has(el.tag)) akt = el;
  }
}
function teilPasst(e, s) {
  const m = /^([a-zA-Z0-9*]*)((?:#[\w-]+|\.[\w-]+|\[[^\]]+\])*)$/.exec(s); if (!m) return null;
  if (m[1] && m[1] !== "*" && e.tag !== m[1].toLowerCase()) return false;
  for (const t of m[2].match(/#[\w-]+|\.[\w-]+|\[[^\]]+\]/g) || []) {
    if (t[0] === "#" && e.id !== t.slice(1)) return false;
    if (t[0] === "." && !e.className.split(/\s+/).includes(t.slice(1))) return false;
    if (t[0] === "[") { const a = /^\[([\w-]+)(?:([~^*]?=)["']?([^"']*)["']?)?\]$/.exec(t); if (!a) return null;
      if (!(a[1] in e.attrs)) return false;
      if (a[2] === "=" && e.attrs[a[1]] !== a[3]) return false; }
  }
  return true;
}
function passt(e, sel) {
  return sel.split(",").some(s => { const teile = s.trim().split(/\s+/); if (teilPasst(e, teile.at(-1)) !== true) return false;
    let p = e.parentElement; for (let i = teile.length - 2; i >= 0; i--) { while (p instanceof El && teilPasst(p, teile[i]) !== true) p = p.parentElement; if (!(p instanceof El)) return false; p = p.parentElement; } return true; });
}
function suche(wurzel, sel) { return wurzel.alle().filter(e => passt(e, sel)); }
const BODY = new El("body", {}, null);
BODY.attrs["data-design"] = "handy";
const document = new Proxy({body: BODY, documentElement: BODY, hidden: false, activeElement: null, currentScript: null,
  querySelector: s => { const r = suche(BODY, s); return r[0] || (/^#(inhalt|huelle)$/.test(s) ? null : (/^[#.\[\w]/.test(s) && teilPasst(BODY, s.trim().split(/\s+/).at(-1)) !== null ? null : __leer())); },
  querySelectorAll: s => suche(BODY, s), getElementById: id => suche(BODY, "#" + id)[0] || null,
  createElement: t => new El(t, {}, null), addEventListener() {}, removeEventListener() {}}, {get: (z, k) => k in z ? z[k] : __leer()});
"""

VORAB = r"""
const FEST = new Date(__FEST__).getTime();
const _D = Date;
globalThis.Date = class extends _D { constructor(...a) { if (a.length) super(...a); else super(FEST + (globalThis.__plus || 0)); } static now() { return FEST + (globalThis.__plus || 0); } };
globalThis.window = globalThis; globalThis.localStorage = __leer(); globalThis.sessionStorage = {getItem: () => null, setItem() {}, removeItem() {}};
globalThis.location = {hash: __HASH__, search: "", href: "http://localhost/", origin: "http://localhost", pathname: "/"};
globalThis.history = {state: null, replaceState(s, t, u) { if (u && String(u).startsWith("#")) location.hash = String(u); }, pushState() {}};
globalThis.matchMedia = () => __leer(); globalThis.addEventListener = () => {}; globalThis.removeEventListener = () => {};
for (const n of ["MutationObserver", "ResizeObserver", "IntersectionObserver", "CustomEvent", "Event", "BroadcastChannel", "Worker"]) globalThis[n] = class { observe() {} disconnect() {} addEventListener() {} postMessage() {} };
const TAKTE = [], SPAETER = [];
globalThis.setInterval = (f, ms) => { if (ms <= 60000) TAKTE.push(f); return 0; }; globalThis.clearInterval = () => {};
globalThis.setTimeout = (f) => { if (typeof f === "function") SPAETER.push(f); return 0; }; globalThis.clearTimeout = () => {};
globalThis.requestAnimationFrame = f => { SPAETER.push(f); return 0; }; globalThis.scrollTo = () => {}; globalThis.scrollBy = () => {};
globalThis.fetch = () => new Promise(() => {}); globalThis.navigator = __leer();
"""


def sekundentakt() -> str:
    """Alle Anweisungen setInterval(…) in Spalte 0 von anlauf.js (darunter der Sekundentakt der Uhr) samt der Funktion sekundenTakt, ohne den Rest
    des App-Starts. Grenze: ein Takt, der nur über setTimeout-Ketten oder innerhalb einer anderen Funktion von anlauf.js entsteht, wird nicht ausgeführt."""
    js = lesen("anlauf.js")
    takte = [m.group(0) for m in re.finditer(r"\nsetInterval\([^\n]*\);(?=\n)|\nsetInterval\([^\n]*\n(?:[ \t][^\n]*\n)*?\}[^\n]*\);(?=\n)", js)]
    if not any(f"setInterval(sekundenTakt, {ZEIT_TAKT_MS});" in t for t in takte):
        raise AssertionError("Sekundentakt in anlauf.js nicht gefunden")
    # Tageswechsel als Attrappe: eigener Test (test_heute_mitternacht_1212)
    return "\n".join(["const tagWechselPruefen = () => {};", block(js, "function sekundenTakt("), *takte])


def oberflaeche(aufruf: str, fest: str, hash_: str, stempel_: dict, antworten: dict, konfig_: dict = None) -> dict:
    """Lädt alle Skripte (ohne anlauf.js, mit dessen Sekundentakt) in Node mit Ersatz-DOM, fester Uhrzeit fest (lokal, „JJJJ-MM-TTThh:mm:ss“)
    und api aus antworten („GET /pfad“). aufruf ist der Leib einer async-Funktion und gibt ein JSON-fähiges Ergebnis zurück."""
    konf = {"pausen": PAUSEN, "module_aus": [], "ho_modus": "grenze", "zeitformat": "hhmm", **(konfig_ or {})}
    prog = "\n".join([
        ERSATZ_DOM, VORAB.replace("__FEST__", json.dumps(fest)).replace("__HASH__", json.dumps(hash_)),
        *(lesen(n) for n in skripte() if n != "anlauf.js"), sekundentakt(),
        f"KONFIG = Object.assign(KONFIG, {json.dumps(konf)}); DEMO = {{aktiv: false}};",
        f"const ANTWORT = {json.dumps(antworten)};",
        "api = async (m, p) => { const a = ANTWORT[m + ' ' + p]; if (a === undefined) throw new Error('keine Antwort: ' + m + ' ' + p); return JSON.parse(JSON.stringify(a)); };",
        f"stempelDaten = {json.dumps(stempel_)}; if (stempelDaten) stempelDaten.t0 = Date.now();",
        "async function seiteZeichnen(fn) { const html = await fn(); BODY.kinder = []; baue(`<div id=\"huelle\"><main id=\"inhalt\">${html}</main></div>`, BODY);"
        "  SPAETER.length = 0; if (typeof window.nachher === 'function') { const n = window.nachher; window.nachher = null; await n(); }"
        "  for (let i = 0; i < 50 && SPAETER.length; i++) await SPAETER.shift()(); return html; }",
        "function takt(sek) { globalThis.__plus = (globalThis.__plus || 0) + sek * 1000; LOG.geaendert.length = 0; TAKTE.forEach(f => f()); }",
        "const text = e => (e ? e.textContent : '').replace(/\\s+/g, ' ').trim();",
        f"(async () => {{ const r = await (async () => {{ {aufruf} }})(); console.log(JSON.stringify(r)); }})().catch(e => {{ console.error(e && e.stack || e); process.exit(1); }});",
    ])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr[-3000:])
    return json.loads(lauf.stdout)


def tag(datum: str, wt: str, **mehr) -> dict:
    """Ein Tag wie in GET /api/woche: Arbeitstag mit 08:00 Soll ohne Eintrag; mehr ersetzt Felder."""
    return {"datum": datum, "tag": int(datum[8:]), "wt": wt, "frei": False, "soll": True, "soll_zeit": "08:00", "ho": "", "dst": "", "art": "", "notiz": "",
            "feiertag": "", "ist_min": 0, "ist_soll_min": 0, "aufgefuellt": "", "aufgefuellt_min": 0, "soll_min": 480,
            "arbeit_min": 480, "soll_konto_min": 480, "saldo": "−08:00", "saldo_min": -480, "freizeit": "", "freizeit_min": 0, "kommen": "", "gehen": "",
            "pause": "", "attest": "", "konto": 0, "freigabe": 0, "zukunft": False, "vor_beginn": False, "monat": int(datum[5:7]), "jahr": int(datum[:4]), **mehr}


def woche_antwort(heute_tag: dict, zukunft_ab: str = "2026-11-24") -> dict:
    """GET /api/woche/2026/48 (Mo 23. bis So 29.11.2026); heute_tag ersetzt den Montag. Vor dem 23. liegt nichts, ab zukunft_ab ist Zukunft."""
    namen = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    tage = []
    for i, wt in enumerate(namen):
        d = f"2026-11-{23 + i}"
        frei = wt in ("Sa", "So")
        t = tag(d, wt, zukunft=d >= zukunft_ab, frei=frei, soll=not frei, soll_min=0 if frei else 480, arbeit_min=0 if frei else 480,
                saldo="" if frei or d >= zukunft_ab else "−08:00", saldo_min=0 if frei or d >= zukunft_ab else -480)
        tage.append(t)
    tage[0] = heute_tag
    return {"jahr": 2026, "kw": 48, "von": "2026-11-23", "bis": "2026-11-29", "tage": tage, "familientage_aktiv": False, "heute_in_woche": True,
            "ist_min": heute_tag["ist_min"], "ist_soll_min": heute_tag["ist_soll_min"], "soll_woche": "40:00", "soll_woche_min": 2400, "saldo_woche_min": -2400,
            "saldo": heute_tag["saldo"], "saldo_min": heute_tag["saldo_min"], "konto": "+03:00", "konto_min": 180, "konto_anfang": "+04:50",
            "freizeit_woche_min": 0, "kappung": None,
            "wochenziel": None, "vor": [2026, 47], "nach": [2026, 49]}


def woche_vorher_antwort() -> dict:
    """GET /api/woche/2026/47 (Mo 16. bis So 22.11.2026), für einen anderen Tag in der Vorwoche; Fr 20.11. mit 07:30 HO."""
    namen = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    tage = []
    for i, wt in enumerate(namen):
        d = f"2026-11-{16 + i}"
        frei = wt in ("Sa", "So")
        tage.append(tag(d, wt, frei=frei, soll=not frei, soll_min=0 if frei else 480, arbeit_min=0 if frei else 480,
                        saldo="" if frei else "−08:00", saldo_min=0 if frei else -480))
    tage[4] = tag("2026-11-20", "Fr", ho="07:30", kommen="08:00", gehen="16:00", pause="00:30", ist_min=450, ist_soll_min=450, saldo="−00:30", saldo_min=-30)
    w = woche_antwort(tage[0])
    w.update({"kw": 47, "von": "2026-11-16", "bis": "2026-11-22", "tage": tage, "heute_in_woche": False})
    return w


HEUTE_MIT_EINTRAG = tag(HEUTE, "Mo", ho="06:10", kommen="06:03", gehen="12:13", pause="00:00", ist_min=370, ist_soll_min=370, saldo="−01:50", saldo_min=-110)
HEUTE_LEER = tag(HEUTE, "Mo")


@functools.lru_cache(maxsize=None)
def live(datum: str, beginn: str, art: str = "ho") -> list:
    """Stücke „live“ von GET /api/stempel für eine Uhr seit beginn am datum an einem sonst leeren Tag (Tagesrechnung des Dienstes)."""
    from daten import stempel
    from tests.vorlage import frisch
    db, b = frisch(), datetime.fromisoformat(f"{datum}T{beginn}")
    stempel.start(db, art, b)
    return stempel.status(db, b)["live"]


def uhr(start_datum: str, start_text: str, sekunden: int, art: str = "ho", heute_ho: str = "") -> dict:
    """Stand der laufenden Stempeluhr wie GET /api/stempel."""
    return {"laeuft": True, "art": art, "start": f"{start_datum}T{start_text}:00", "start_text": start_text, "start_datum": start_datum,
            "sekunden": sekunden, "heute": {"ho": heute_ho, "dst": ""}, "live": live(start_datum, start_text, art)}


KEINE_UHR = {"laeuft": False, "heute": {"ho": "", "dst": ""}}

# Karte „Heute“ (Überschrift „Heute, …“) und ihr Text; Zeile(n) mit „seit <Beginn>“: die nächste Fläche, die etwas auslöst, und ihre Klassen
KARTE_UND_ZEILE = r"""
const karte = () => { const h = [...BODY.querySelectorAll("h2")].find(e => /^Heute\b/.test(text(e))); return h ? text(h.closest(".card") || h.parentElement) : ""; };
function laufZeile(beginn) {
  const e = BODY.alle().filter(x => text(x).includes("seit " + beginn) && !x.alle().some(k => text(k).includes("seit " + beginn))).find(x => x.closest("#inhalt"));
  if (!e) return null;
  let aktiv = null; for (let p = e; p instanceof El && p.id !== "inhalt"; p = p.parentElement) if (p.attrs["data-klick"] || p.attrs.href || p.tag === "button") { aktiv = p; break; }
  let zeile = e; for (let p = e; p instanceof El && p.id !== "inhalt"; p = p.parentElement) { if (p.className.split(/\s+/).includes("card")) break; zeile = p; }
  const klassen = [zeile, ...zeile.alle()].map(x => x.className).join(" ");
  let imTag = false; for (let p = e; p instanceof El; p = p.parentElement) if (passt(p, ZEIT_TAGE)) imTag = true;     // ZEIT_TAGE: Zeilen, deren Tippen das Bearbeiten öffnet
  const bearbeiten = imTag || [zeile, ...zeile.alle()].some(x => x.attrs["data-klick"] === "__BEARBEITEN__");
  return {text: text(zeile), klassen, klick: aktiv ? (aktiv.attrs["data-klick"] || "") : "", href: aktiv ? (aktiv.attrs.href || "") : "", bearbeiten};
}
""".replace("__BEARBEITEN__", BEARBEITEN_AKTION)


def tag_seite(datum: str, fest: str, uhr_: dict, woche: dict, schluessel: str = "GET /woche/2026/48", vorher: str = "", danach: str = "") -> dict:
    """Zeichnet die Seite Tag für datum; liefert Karte „Heute“, Zeile der laufenden Uhr, ganzes HTML und was vorher/danach ergänzt."""
    return oberflaeche(f"""{KARTE_UND_ZEILE}
      {vorher}
      const html = await seiteZeichnen(seiteTag);
      const r = {{html, karte: karte(), zeile: laufZeile({json.dumps(uhr_.get("start_text", ""))}), seite: text(BODY.querySelector("#inhalt"))}};
      {danach}
      return r;""", fest, f"#/tag/{datum}", uhr_, {schluessel: woche, "GET /stempel": uhr_})


def ohne_kachel_ids(html: str) -> str:
    """HTML ohne die fortlaufenden Kachel-IDs (k1, k2 …), damit zwei Läufe vergleichbar sind."""
    return re.sub(r"\bk\d+(-[wz])?\b", "k", html)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class TagZeigtLaufendeUhr(unittest.TestCase):
    """(1) Seite Tag, heute, Stempeluhr läuft."""

    def test_ist_und_saldo_mit_eintrag_und_laufender_zeit(self):
        """06:10 Eintrag + 00:39 laufend = Ist 06:49; Soll 08:00; Saldo −01:11."""
        r = tag_seite(HEUTE, "2026-11-23T18:15:00", uhr(HEUTE, "17:36", 39 * 60, heute_ho="06:10"), woche_antwort(HEUTE_MIT_EINTRAG))
        self.assertIn("06:49", r["karte"], r["karte"])
        self.assertIn("−01:11", r["karte"], r["karte"])
        self.assertIn("08:00", r["karte"], r["karte"])

    def test_ohne_laufende_uhr_bleibt_die_karte_beim_wert_vom_server(self):
        """Gegenprobe: ohne Uhr Ist 06:10 und Saldo −01:50, keine Zeile „läuft“."""
        r = tag_seite(HEUTE, "2026-11-23T18:15:00", KEINE_UHR, woche_antwort(HEUTE_MIT_EINTRAG))
        self.assertIn("06:10", r["karte"])
        self.assertIn("−01:50", r["karte"])
        self.assertNotIn("läuft", r["seite"])

    def test_pause_nach_regel_wie_beim_gehen(self):
        """Uhr seit 11:50, jetzt 18:15 = 06:25; Regel 6:00/0:30 anteilig = 25 Minuten -> Ist 06:00, Saldo −02:00 (nicht 06:25 / −01:35)."""
        r = tag_seite(HEUTE, "2026-11-23T18:15:00", uhr(HEUTE, "11:50", 385 * 60), woche_antwort(HEUTE_LEER))
        self.assertIn("06:00", r["karte"], r["karte"])
        self.assertIn("−02:00", r["karte"], r["karte"])

    def test_takt_fuehrt_ist_und_saldo_nach(self):
        """Eine Minute später (Sekundentakt der App): Ist 06:50, Saldo −01:10, ohne die Seite neu zu laden."""
        r = tag_seite(HEUTE, "2026-11-23T18:15:00", uhr(HEUTE, "17:36", 39 * 60, heute_ho="06:10"), woche_antwort(HEUTE_MIT_EINTRAG),
                      danach="takt(60); r.nachher = karte();")
        self.assertIn("06:50", r["nachher"], r["nachher"])
        self.assertIn("−01:10", r["nachher"], r["nachher"])

    def test_zeile_fuer_den_laufenden_eintrag(self):
        """Zeile „HO seit 17:36 · läuft“ mit Kennzeichen (Punkt/Puls), führt zur Stempeluhr, kein „Bearbeiten“ wie bei einem fertigen Eintrag."""
        r = tag_seite(HEUTE, "2026-11-23T18:15:00", uhr(HEUTE, "17:36", 39 * 60, heute_ho="06:10"), woche_antwort(HEUTE_MIT_EINTRAG))
        z = r["zeile"]
        self.assertIsNotNone(z, "keine Zeile mit „seit 17:36“ auf der Seite Tag")
        self.assertRegex(z["text"], r"\b(HO|Homeoffice)\b")
        self.assertIn("läuft", z["text"])                            # auch für den Screenreader als Text
        self.assertRegex(z["klassen"], LAUF_KLASSE)
        self.assertTrue(z["klick"] == STEMPEL_AKTION or z["href"] in STEMPEL_ZIELE, z)
        self.assertFalse(z["bearbeiten"], "laufende Zeile öffnet das Bearbeiten eines fertigen Eintrags")

    def test_fertiger_eintrag_bleibt_daneben_sichtbar(self):
        """Der Eintrag 06:03–12:13 steht weiter in der Liste, die laufende Zeile kommt dazu."""
        r = tag_seite(HEUTE, "2026-11-23T18:15:00", uhr(HEUTE, "17:36", 39 * 60, heute_ho="06:10"), woche_antwort(HEUTE_MIT_EINTRAG))
        self.assertIn("06:03–12:13", r["seite"])
        self.assertIn("seit 17:36", r["seite"])

    def test_buero_zeile(self):
        """Uhr im Büro: Zeile nennt „Büro“, Karte zeigt 00:39 laufend ohne Eintrag davor."""
        r = tag_seite(HEUTE, "2026-11-23T18:15:00", uhr(HEUTE, "17:36", 39 * 60, art="dst"), woche_antwort(HEUTE_LEER))
        self.assertIsNotNone(r["zeile"])
        self.assertIn("Büro", r["zeile"]["text"])
        self.assertIn("00:39", r["karte"])

    def test_aria_live_meldet_nicht_jede_sekunde(self):
        """Ein Takt von 1 Sekunde in derselben Minute ändert keinen Text in einer aria-live-Fläche; dort steht keine Sekundenuhr."""
        r = tag_seite(HEUTE, "2026-11-23T18:15:00", uhr(HEUTE, "17:36", 39 * 60, heute_ho="06:10"), woche_antwort(HEUTE_MIT_EINTRAG), danach="""
          const live = e => { for (let p = e; p instanceof El; p = p.parentElement) if (p.attrs["aria-live"] && p.attrs["aria-live"] !== "off") return true; return false; };
          takt(1);
          r.geaendert = LOG.geaendert.filter(([e, a, b]) => live(e) && a !== b).map(([e, a, b]) => [a, b]);
          r.sekunden = BODY.alle().filter(e => e.attrs["aria-live"] && e.attrs["aria-live"] !== "off" && /\\d\\d:\\d\\d:\\d\\d/.test(text(e))).map(text);""")
        self.assertEqual(r["geaendert"], [])
        self.assertEqual(r["sekunden"], [])

    def test_mitternacht_uhr_seit_gestern_zaehlt_nicht_heute(self):
        """Uhr seit So 22.11. 23:30, jetzt Mo 00:20: Die Zeit bucht „Gehen“ auf den 22.11.; die Seite von heute zeigt kein Live-Ist und keine Zeile."""
        r = tag_seite(HEUTE, "2026-11-23T00:20:00", uhr("2026-11-22", "23:30", 50 * 60), woche_antwort(HEUTE_LEER, zukunft_ab="2026-11-24"))
        self.assertIsNone(r["zeile"])
        self.assertNotIn("läuft", r["seite"])
        self.assertNotIn("23:30", r["seite"])
        self.assertNotIn("00:50", r["karte"])
        self.assertIn("−08:00", r["karte"])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class AndererTagUnveraendert(unittest.TestCase):
    """(1) Nur heute: ein anderer Tag sieht mit laufender Uhr genauso aus wie ohne."""

    def test_vortag_wie_ohne_uhr(self):
        """Fr 20.11. bei laufender Uhr (seit heute 17:36) gleich wie ohne Uhr, ohne Zeile „läuft“."""
        w = woche_vorher_antwort()
        mit = tag_seite("2026-11-20", "2026-11-23T18:15:00", uhr(HEUTE, "17:36", 39 * 60), w, schluessel="GET /woche/2026/47")
        ohne = tag_seite("2026-11-20", "2026-11-23T18:15:00", KEINE_UHR, w, schluessel="GET /woche/2026/47")
        self.assertEqual(ohne_kachel_ids(mit["html"]), ohne_kachel_ids(ohne["html"]))
        self.assertNotIn("läuft", mit["seite"])
        self.assertNotIn("seit 17:36", mit["seite"])


class GehenBuchtWieDerLiveWert(unittest.TestCase):
    """Anker für die Handrechnung: „Gehen“ bucht dieselben Minuten, die die Seite Tag live zeigt (Pausenregel auf den Block der Uhr)."""

    def setUp(self):
        """Regeln ab Werk (Pausenregel 6:00/0:30), danach wieder ab Werk."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_unter_der_schwelle_ohne_pause(self):
        """17:36 bis 18:15: 39 Minuten, keine Pause."""
        db = frisch()
        stempel.start(db, "ho", datetime(2026, 11, 23, 17, 36))
        r = stempel.stop(db, datetime(2026, 11, 23, 18, 15))
        self.assertEqual((r["gebucht_min"], r["pause_min"]), (39, 0))

    def test_ueber_der_schwelle_anteilige_pause(self):
        """11:50 bis 18:15 = 385 Minuten: 25 Minuten Pause, 360 gebucht."""
        db = frisch()
        stempel.start(db, "ho", datetime(2026, 11, 23, 11, 50))
        r = stempel.stop(db, datetime(2026, 11, 23, 18, 15))
        self.assertEqual((r["gebucht_min"], r["pause_min"]), (360, 25))


def kachel_ziel(schluessel: str, titel: str) -> str:
    """Ziel (Adresse ohne „#/“) der Kachel titel im Teil schluessel von seiteStart; ein Name statt Text wird in den Skripten nachgeschlagen."""
    js = lesen("seiten/start.js")
    m = re.search(rf"\n\s*(?:{schluessel}: |return )kachel\(\"{re.escape(titel)}\",(.*)\n", js)   # im Teil oder in seinem Bauer (wocheKachel …)
    if not m:
        raise AssertionError(f"Kachel {titel} nicht gefunden")
    zeile = m.group(1)
    ende = zeile.rstrip().rstrip(",;").rstrip()
    argumente = re.search(r",\s*(\"[^\"]*\"|`[^`]*`|[A-Z_][A-Z0-9_]*)\s*,\s*\"[^\"]*\"\s*,\s*\"[^\"]*\"\s*(?:,\s*[a-z]\w*\s*)?\)$", ende)   # danach höchstens der Verlauf
    if not argumente:
        raise AssertionError("Ziel der Kachel nicht lesbar: " + zeile[-200:])
    ziel = argumente.group(1)
    if ziel[0] in "\"`":
        return ziel[1:-1]
    k = re.search(rf"\b{ziel}\s*=\s*\"([^\"]*)\"", lesen("app.js"))
    if not k:
        raise AssertionError(f"Konstante {ziel} nicht gefunden")
    return k.group(1)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class GleitzeitSpringtZumVerlauf(unittest.TestCase):
    """(2) Kachel „Gleitzeit“ -> Woche, Karte „Gleitzeit-Verlauf“; „Diese Woche“ bleibt #/woche."""

    VERLAUF = {"jahr": 2026, "punkte": [{"datum": "2026-01-02", "saldo_min": 0}, {"datum": "2026-11-23", "saldo_min": 180}], "plus_min": 0, "minus_min": 0}

    def sprung(self, ziel: str) -> dict:
        """Öffnet die Woche unter #/ziel, führt nachher aus; Rückgabe: Fokus, Scroll, Überschrift des Verlaufs."""
        antworten = {"GET /woche/2026/48": woche_antwort(HEUTE_MIT_EINTRAG), "GET /gleitzeit/verlauf/2026": self.VERLAUF, "GET /gleitzeit/verlauf?von=2026-11-09&bis=2026-11-23": {**self.VERLAUF, "von": "2026-11-09", "bis": "2026-11-23"}, "GET /stempel": KEINE_UHR}
        return oberflaeche(f"""
          await seiteZeichnen(seiteWoche);
          const h = [...BODY.querySelectorAll("h2, h3")].find(e => text(e).startsWith({json.dumps(VERLAUF_TITEL)}));
          const karte = h && (h.closest(".card") || h.parentElement);
          return {{verlauf: !!h, fokus: LOG.fokus.map(([e, o]) => ({{h: e === h, ohne_scroll: !!o.preventScroll}})),
                   scroll: LOG.scroll.map(e => e === h || e === karte), tabindex: h ? (h.getAttribute("tabindex") ?? h.tabIndex ?? null) : null, kw: text(BODY.querySelector(".kw-nr"))}};""",
            "2026-11-23T18:15:00", "#/" + ziel, KEINE_UHR, antworten)

    def test_diese_woche_bleibt_bei_woche(self):
        """Kachel „Diese Woche“ führt weiter zu #/woche."""
        self.assertEqual(kachel_ziel("woche", "Diese Woche"), "woche")

    def test_gleitzeit_hat_eigenes_ziel_auf_der_woche(self):
        """Kachel „Gleitzeit“ führt auf die Woche, aber mit eigenem Ziel, nicht nur #/woche."""
        z = kachel_ziel("gleitzeit", "Gleitzeit")
        self.assertNotEqual(z, "woche")
        self.assertTrue(z.startswith("woche"), z)
        self.assertIn("gleitzeit", z.lower())

    def test_gleitzeit_scrollt_und_fokussiert_die_ueberschrift(self):
        """Unter dem Ziel der Kachel: laufende Woche, Fokus auf „Gleitzeit-Verlauf“ (fokussierbar), dorthin gescrollt."""
        r = self.sprung(kachel_ziel("gleitzeit", "Gleitzeit"))
        self.assertTrue(r["verlauf"], "Karte „Gleitzeit-Verlauf“ fehlt")
        self.assertIn("KW 48", r["kw"])                                         # die laufende Woche, nicht eine aus der Adresse gelesene
        self.assertTrue(any(x["h"] for x in r["fokus"]), f"Fokus nicht auf der Überschrift: {r}")
        self.assertTrue(any(r["scroll"]) or any(x["h"] and not x["ohne_scroll"] for x in r["fokus"]), f"scrollt nicht zum Verlauf: {r}")   # focus() ohne preventScroll scrollt selbst
        self.assertIsNotNone(r["tabindex"], "Überschrift ohne tabindex lässt sich nicht fokussieren")

    def test_diese_woche_springt_nicht(self):
        """#/woche ohne Ziel: kein Fokus und kein Scrollen zum Verlauf."""
        r = self.sprung("woche")
        self.assertFalse(any(x["h"] for x in r["fokus"]), r)
        self.assertFalse(any(r["scroll"]), r)


class DesignZustaende(unittest.TestCase):
    """Neue Zustände der Design-Prüfung, je der richtigen Seite zugeordnet und in der Phasenliste von test_pruef_design."""

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_zustaende_gehoeren_zur_seite(self):
        """pruef_design.mjs --liste ordnet die neuen Zustände den Seiten tag und start zu."""
        aus = subprocess.run([shutil.which("node"), os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs"), "--liste"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        z = json.loads(aus.stdout)["zustaende"]
        self.assertEqual(z.get(LISTE_TAG), "tag")
        self.assertEqual(z.get(LISTE_START), "start")

    def test_phasenliste_nennt_beide(self):
        """PHASEN_VOR_DER_TEILUNG (test_pruef_design) enthält beide neuen Zustände."""
        from tests.test_pruef_design import PHASEN_VOR_DER_TEILUNG
        namen = [n for phase in PHASEN_VOR_DER_TEILUNG.values() for n in phase]
        self.assertTrue(ZUSTAND_TAG in namen, f"{ZUSTAND_TAG} fehlt in PHASEN_VOR_DER_TEILUNG")
        self.assertTrue(ZUSTAND_START in namen, f"{ZUSTAND_START} fehlt in PHASEN_VOR_DER_TEILUNG")


if __name__ == "__main__":
    unittest.main()
