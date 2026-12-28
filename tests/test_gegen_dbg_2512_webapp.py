# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche in der Web-App ohne Server (Auftrag 25.12.2026), unabhängig vom Bauteam geschrieben.

kern.js, start.js und sw.js laufen als ganze Dateien in Node mit Attrappen des Browsers, damit nur das Verhalten zählt und nicht der Aufbau:
Speicher voll, Verbindung zum Browser-Speicher nach dem Hintergrund weg, Rechenkern stürzt ab, zweiter Tab, Update bei offener Seite, offline.
Dazu GitHub-Fehler auf dem Weg des Browsers und das Wiederherstellen per Datei über web_start."""
import base64
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.join(HIER, "..")
sys.path[:0] = [os.path.join(WURZEL, "app"), os.path.join(WURZEL, "mobil", "web"), WURZEL, HIER]
import web_start  # noqa: E402
from daten import konfig, sicherung  # noqa: E402
from tests import testhilfen, vorlage  # noqa: E402
from webtext import lesen  # noqa: E402

MOBIL = os.path.join(WURZEL, "mobil", "web")
MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
JSON = "application/json"
IMPORT_ZEILE = 'import { loadPyodide } from "./pyodide/pyodide.mjs";'

# Gemeinsamer Anfang: aus(wert) gibt das Ergebnis aus und beendet Node (offene Fristen und Kanäle hielten es sonst am Leben).
VORSPANN = """
const vm = require("vm");
const aus = w => { console.log(JSON.stringify(w)); process.exit(0); };
const pause = ms => new Promise(ok => setTimeout(ok, ms));
const bis = async (bedingung, ms = 5000) => { const ende = Date.now() + ms; while (!bedingung() && Date.now() < ende) await pause(5); return !!bedingung(); };
const still = { log() {}, warn() {}, error() {} };
process.on("unhandledRejection", () => {});                // der Browser meldet sie nur in der Konsole, Node bräche ab
"""

# Attrappe für Pyodide: MEM ist der Stand in Python, GERAET der dauerhafte Stand. IDBFS merkt sich die Verbindung wie das echte in dbs
# (pyodide.asm.mjs, getDB): Trennt der Browser sie (iPhone im Hintergrund), wirft jeder Zugriff darauf, bis jemand sie neu öffnet.
KERN_ATTRAPPEN = """
let MEM = "start", GERAET = "alt", VOLL = false, NACHRICHTEN = [], NETZ = [], ORDNER = "";
const IDBFS = { dbs: {}, quit() { for (const v of Object.values(IDBFS.dbs)) v.close(); IDBFS.dbs = {}; } };
const syncfs = (laden, fertig) => setTimeout(() => {
  const db = IDBFS.dbs[ORDNER] = IDBFS.dbs[ORDNER] || { tot: false, close() { this.tot = true; } };
  if (db.tot) return fertig(new DOMException("The database connection is closing.", "InvalidStateError"));
  if (laden) return fertig(null);
  if (VOLL) return fertig(new DOMException("voll", "QuotaExceededError"));
  GERAET = MEM; fertig(null);
}, 1);
const anfrage = (methode, pfad) => {
  if (pfad === "/api/kaputt") throw new Error("Traceback geheim.py");
  if (methode !== "GET") MEM = pfad;
  return { toJs: () => [200, [["Content-Type", "application/json"]], new TextEncoder().encode(JSON.stringify(MEM))], destroy() {} };
};
const py = { FS: { syncfs, mkdirTree(o) { ORDNER = ORDNER || o; }, mount() {}, unmount() {}, filesystems: { IDBFS } }, loadPackage: async () => {}, unpackArchive() {},
             runPython: t => t.startsWith("lambda") ? anfrage : t.includes("selbsttest") ? "ok" : undefined };
class XHR { open(...a) { NETZ.push(a[1]); } }
const self = { location: new URL(ADRESSE), fetch: async z => { NETZ.push(String(z.url || z)); return new Response("zip"); },
               postMessage: d => NACHRICHTEN.push({ ...d, geraet: GERAET, text: d.koerper ? new TextDecoder().decode(d.koerper) : d.text, koerper: undefined }) };
const welt = { self, loadPyodide: async () => py, XMLHttpRequest: XHR, Request, URL, TextEncoder, TextDecoder, performance, console: still, setTimeout, clearTimeout };
Object.defineProperty(welt, "fetch", { get: () => self.fetch });
vm.runInNewContext(QUELLE, welt);
const bereit = () => bis(() => NACHRICHTEN.some(d => d.art));
let nr = 0;
const fragen = async (methode, pfad) => { const n = ++nr; self.onmessage({ data: { nr: n, methode, pfad } }); await bis(() => NACHRICHTEN.some(d => d.nr === n)); return NACHRICHTEN.find(d => d.nr === n) || null; };
"""


def js_lauf(werte: dict, attrappen: str, ablauf: str) -> object:
    """Setzt werte als Konstanten, dann attrappen und ablauf (JavaScript, endet mit aus(…)) in Node; Rückgabe das ausgegebene Ergebnis.
    Wirft das Programm, ist das Ergebnis {"geworfen": Text}."""
    return testhilfen.node_json("\n".join([VORSPANN, *(f"const {k} = {json.dumps(v)};" for k, v in werte.items()), "(async () => {", attrappen, ablauf,
                                           "})().catch(e => aus({geworfen: e.message}));"]))


def kern(ablauf: str, adresse: str = "https://app.invalid/kern.js?v=1") -> object:
    """Führt kern.js unter adresse mit KERN_ATTRAPPEN aus, danach ablauf."""
    quelle = lesen("kern.js", MOBIL)
    if IMPORT_ZEILE not in quelle:
        raise AssertionError("Import von Pyodide in kern.js nicht gefunden")
    return js_lauf({"ADRESSE": adresse, "QUELLE": quelle.replace(IMPORT_ZEILE, "")}, KERN_ATTRAPPEN, ablauf)


@MIT_NODE
class RechenkernSpeichert(unittest.TestCase):
    """kern.js: Eine Buchung gilt erst als gespeichert, wenn sie dauerhaft im Gerät liegt."""

    def test_antwort_erst_nach_dem_festschreiben(self):
        """Wird der Tab direkt nach der Antwort geschlossen, ist die Buchung schon im Gerät; zwei schnelle Buchungen bleiben in Reihenfolge."""
        r = kern("await bereit(); const [a, b] = await Promise.all([fragen('PUT', '/api/eins'), fragen('PUT', '/api/zwei')]);"
                 "aus([a.status, a.geraet, b.status, b.geraet]);")
        self.assertEqual(r, [200, "/api/eins", 200, "/api/zwei"])

    def test_voller_speicher_beim_start_sperrt_die_daten_nicht_aus(self):
        """Ist der Speicher schon beim Start voll (dort entsteht auch die Tagessicherung), sind die Einträge gelesen und müssen erreichbar bleiben:
        Sonst käme die Person weder an ihre Zeiten noch an den Download der Sicherung, und die Tafel riete zu einer Internet-Verbindung."""
        r = kern("VOLL = true; await bereit(); aus({start: NACHRICHTEN[0], lesen: await fragen('GET', '/api/monat/2026/12')});")
        self.assertEqual(r["start"]["art"], "bereit", r["start"])
        self.assertEqual(r["lesen"]["status"], 200)

    def test_verbindung_zum_speicher_nach_dem_hintergrund_neu_oeffnen(self):
        """iPhone: Im Hintergrund trennt Safari die Verbindung zu IndexedDB. Die nächste Buchung muss über eine neue Verbindung ins Gerät,
        sonst scheitert jedes Speichern bis zum Neuladen, und das Neuladen verwirft alles seit dem Hintergrund."""
        r = kern("await bereit(); await fragen('PUT', '/api/vorher'); for (const db of Object.values(IDBFS.dbs)) db.tot = true;"
                 "const a = await fragen('PUT', '/api/nachher'); aus([a.status, GERAET]);")
        self.assertEqual(r, [200, "/api/nachher"])

    def test_nach_vollem_speicher_holt_das_naechste_speichern_alles_nach(self):
        r = kern("await bereit(); const vor = GERAET; VOLL = true; const a = await fragen('PUT', '/api/eins'); const mitte = GERAET; VOLL = false;"
                 "const l = await fragen('GET', '/x'); const b = await fragen('POST', '/api/zwei'); aus([a.status, vor === mitte, l.status, b.status, GERAET]);")
        self.assertEqual(r, [507, True, 200, 200, "/api/zwei"])

    def test_fehler_in_python_haelt_die_naechste_anfrage_nicht_auf(self):
        r = kern("await bereit(); const a = await fragen('PUT', '/api/kaputt'); const b = await fragen('PUT', '/api/danach'); aus([a.fehler, b.status, GERAET]);")
        self.assertEqual(r[1:], [200, "/api/danach"])
        self.assertNotIn("geheim.py", r[0])                       # keine Technik an die Seite

    def test_ungueltige_person_startet_nie(self):
        """Eine ungültige ID darf nie im gemeinsamen Ordner landen; eine gültige bekommt ihren eigenen."""
        for person in ("../x", "A", "a_b", "a" * 41, "a%0Ab"):
            with self.subTest(person=person):
                self.assertEqual(kern("aus(ORDNER);", "https://app.invalid/kern.js?p=" + person), {"geworfen": "Ungültige Person"})
        self.assertEqual(kern("await bereit(); aus(ORDNER);", "https://app.invalid/kern.js?p=ab-1"), "/daten-ab-1")

    def test_nur_eigene_adresse_und_github(self):
        r = kern("""await bereit(); NETZ = []; const gut = [], gesperrt = [];
const ziele = ["./app.zip", "https://api.github.com/repos/x/y", "http://api.github.com/", "https://api.github.com.evil.invalid/",
  "https://api.github.com" + "@evil.invalid/", "//evil.invalid/x", "https://api.github.com:444/", "data:text/plain,x"];
for (const z of ziele) { try { await self.fetch(z); gut.push(z); } catch (e) { gesperrt.push(z); } try { new XHR().open("GET", z, false); } catch (e) {} }
let anfrageGesperrt = false; try { await self.fetch(new Request("https://evil.invalid/")); } catch (e) { anfrageGesperrt = true; }
aus({gut, gesperrt: gesperrt.length, netz: NETZ.length, anfrageGesperrt});""")
        self.assertEqual(r, {"gut": ["./app.zip", "https://api.github.com/repos/x/y"], "gesperrt": 6, "netz": 4, "anfrageGesperrt": True})


# Attrappe der Seite für start.js: ein Dienst-Skript, das die Seite schon steuert (Folgestart), ein Arbeitsfaden, der „bereit“ meldet, wenn KERN_BEREIT.
SEITE = """
const P = { kern: [], neuGeladen: 0, wartend: [], texte: [], skripte: 0 };
const horcher = {}, speicherInhalt = LOKAL;
const horchen = { addEventListener: (art, f) => (horcher[art] = horcher[art] || []).push(f), startMessages() {} };
const element = () => { const kinder = {}; return { classList: { add() {}, remove() {} }, dataset: {}, style: {}, setAttribute() {}, focus() {}, remove() {}, append() {}, addEventListener() {},
  replaceChildren() {}, set textContent(t) { P.texte.push(t); }, querySelector: s => kinder[s] = kinder[s] || element(),
  appendChild(k) { if (k.src) { P.skripte++; setTimeout(() => k.onload(), 1); } } }; };
const body = element(); body.dataset.skripte = "buendel.js"; body.children = [];   // seiteSperren (start.js) läuft über die Kinder des Körpers
const lokal = {}, sitzung = {};
Object.defineProperties(lokal, { getItem: { value: k => k in speicherInhalt ? speicherInhalt[k] : null }, setItem: { value: (k, v) => { speicherInhalt[k] = v; } },
  removeItem: { value: k => delete speicherInhalt[k] } });
const document = { readyState: "complete", currentScript: { src: "https://app.invalid/start.js?v=1" }, body, documentElement: { dataset: {} }, cookie: COOKIE, createElement: element, getElementById: () => null };
const wartend = WARTEND ? { postMessage: d => { P.wartend.push(d); setTimeout(() => horcher.controllerchange.forEach(f => f()), 1); } } : null;
const reg = { installing: null, waiting: wartend, addEventListener() {} };
const navigator = { serviceWorker: { ...horchen, controller: { scriptURL: "https://app.invalid/sw.js" }, register: async () => reg, getRegistration: async () => reg, ready: Promise.resolve(reg) },
  locks: { request: (n, o, f) => f(FREI ? {} : null) }, storage: { persist: async () => true } };
let FADEN = null, STUMM = false;
class Worker {
  constructor(url) { P.kern.push(url); FADEN = this; this.post = []; this.hoerer = {}; if (KERN_BEREIT) setTimeout(() => this.senden({ art: "bereit", ms: 1 }), 5); }
  addEventListener(art, f) { this.hoerer[art] = f; }
  senden(d) { this.onmessage?.({ data: d }); this.hoerer.message?.({ data: d }); }
  abstuerzen() { const e = { message: "RuntimeError: memory access out of bounds", preventDefault() {} }; this.onerror?.(e); this.hoerer.error?.(e); }
  postMessage(d) { this.post.push(d); if (!STUMM) setTimeout(() => this.senden({ nr: d.nr, status: 200, kopf: [], koerper: null }), 1); }
  terminate() {}
}
const location = { href: "https://app.invalid/", pathname: "/", protocol: "https:", search: "", reload() { P.neuGeladen++; } };
const window = { isSecureContext: true, WebAssembly: {}, indexedDB: {}, addEventListener() {} }; window.top = window.self = window;
vm.runInNewContext(QUELLE, { window, document, navigator, location, localStorage: lokal, sessionStorage: { getItem: k => k in sitzung ? sitzung[k] : null, setItem: (k, v) => { sitzung[k] = String(v); }, removeItem: k => delete sitzung[k] }, Worker, URL,
  console: still, setTimeout, clearTimeout, performance });
// Schickt eine Anfrage wie das Dienst-Skript; liefert die Liste aller Antworten auf ihrem Kanal.
const anfragen = pfad => { const antworten = [];
  horcher.message.forEach(f => f({ data: { art: "anfrage", methode: "GET", pfad, typ: "", koerper: null }, ports: [{ postMessage: a => antworten.push(a) }] })); return antworten; };
const endgueltig = l => l.some(a => a !== "wartet");
const laeuft = async () => { await bis(() => P.skripte && horcher.message); await pause(30); };
"""


def seite(ablauf: str, *, frei=True, wartend=False, bereit=True, cookie="", lokal=None) -> object:
    """Führt start.js mit der Attrappe SEITE aus, danach ablauf. frei: Sperre für die Daten; wartend: ein neues Dienst-Skript wartet;
    bereit: der Rechenkern meldet sich; cookie und lokal: Cookies und Speicher der Seite."""
    return js_lauf({"QUELLE": lesen("start.js", MOBIL), "FREI": frei, "WARTEND": wartend, "KERN_BEREIT": bereit, "COOKIE": cookie, "LOKAL": lokal or {}}, SEITE, ablauf)


@MIT_NODE
class SeiteUndRechenkern(unittest.TestCase):
    """start.js: Absturz des Rechenkerns, zweiter Tab, Update beim Start und Wechsel der Person."""

    def test_anfrage_kommt_beantwortet_zurueck(self):
        """Gegenprobe der Attrappe: Ein gesunder Start beantwortet Anfragen und lädt nicht neu."""
        r = seite("await laeuft(); const a = anfragen('/api/version'); await bis(() => endgueltig(a)); aus([a.at(-1).status, P.neuGeladen]);")
        self.assertEqual(r, [200, 0])

    def test_absturz_des_rechenkerns_beantwortet_die_wartende_anfrage(self):
        """Stürzt der Arbeitsfaden nach dem Start ab, bekommt die wartende Anfrage bald eine Antwort (oder die Seite lädt neu). Sonst dreht sich
        die Anzeige bis zur Frist im Dienst-Skript, und jede weitere Anfrage meldet nur „wartet“ (zwei Minuten statt 20 s)."""
        r = seite("await laeuft(); STUMM = true; const a = anfragen('/api/heute'); await bis(() => FADEN.post.length);"
                  "FADEN.abstuerzen(); await bis(() => endgueltig(a) || P.neuGeladen, 1000); aus([endgueltig(a), P.neuGeladen]);")
        self.assertTrue(any(r), "Anfrage bleibt nach dem Absturz ohne Antwort")

    def test_absturz_beim_start_meldet_statt_zu_warten(self):
        r = seite("await bis(() => FADEN && horcher.message); const a = anfragen('/api/heute'); FADEN.abstuerzen(); await bis(() => endgueltig(a), 1000);"
                  "aus({a: a.at(-1), texte: P.texte});", bereit=False)
        self.assertIn("neu laden", r["a"]["fehler"])
        self.assertNotIn("memory", json.dumps(r))                 # keine Technik für die Person

    def test_zweiter_absturz_binnen_30_s_zeigt_meldung_statt_schleife(self):
        """Ein Fehler, der nach „bereit“ bei jedem Start wiederkommt, darf keine Neuladeschleife bauen: höchstens einmal je 30 s neu laden, danach Meldung."""
        r = seite("await laeuft(); FADEN.abstuerzen(); const erst = P.neuGeladen; FADEN.abstuerzen(); FADEN.abstuerzen(); aus([erst, P.neuGeladen, P.texte.at(-1)]);")
        self.assertEqual(r[:2], [1, 1])
        self.assertIn("neu laden", r[2].lower())
        self.assertNotIn("memory", json.dumps(r))

    def test_absturz_nach_der_frist_laedt_wieder_einmal_neu(self):
        r = seite("await laeuft(); sitzung.ho_kern_absturz = String(Date.now() - 31000); FADEN.abstuerzen(); aus(P.neuGeladen);")
        self.assertEqual(r, 1)

    def test_zweiter_tab_laesst_update_und_daten_in_ruhe(self):
        """Zweiter Tab bei offener App mit wartendem Update: kein zweiter Rechenkern (Datenverlust) und kein Wechsel des Dienst-Skripts unter dem ersten."""
        r = seite("await bis(() => P.texte.length); await pause(60); aus(P);", frei=False, wartend=True)
        self.assertEqual((r["kern"], r["wartend"], r["neuGeladen"], r["skripte"]), ([], [], 0, 0))
        self.assertIn("anderen Fenster", " ".join(r["texte"]))

    def test_wartendes_update_uebernimmt_vor_dem_rechenkern(self):
        r = seite("await bis(() => P.neuGeladen); await pause(30); aus(P);", wartend=True)
        self.assertEqual((r["wartend"], r["neuGeladen"], r["kern"]), (["weiter"], 1, []))

    def test_andere_person_im_anderen_tab_bekommt_nichts(self):
        """Meldet sich in einem anderen Tab eine andere Person an, erreicht keine Anfrage mehr den Rechenkern der ersten."""
        r = seite("await laeuft(); document.cookie = 'ho_person=person-b'; const a = anfragen('/api/heute');"
                  "await bis(() => endgueltig(a)); aus({kern: P.kern, post: FADEN.post.length, a: a.at(-1), neu: P.neuGeladen});", cookie="ho_person=person-a")
        self.assertEqual((r["kern"], r["post"], r["neu"]), (["kern.js?v=1&p=person-a"], 0, 1))
        self.assertIn("fehler", r["a"])

    def test_abgelaufene_anmeldung_startet_nicht_im_gemeinsamen_ordner(self):
        for merker in ("ho_mit_anmeldung", "ho_person"):
            with self.subTest(merker=merker):
                self.assertEqual(seite("await bis(() => P.texte.length); await pause(60); aus(P.kern);", lokal={merker: "1"}), [])


# Attrappen für sw.js: Lager (caches) im Speicher, NETZ (Name -> Text), Fenster der App. Dateien tragen die echte Kurzsumme ihres Inhalts.
DIENST = """
const { createHash } = require("crypto");
const kurz = t => createHash("sha256").update(t).digest("hex").slice(0, 16);
const LAGER = new Map(); let NETZ = {}, OFFLINE = false, PLATZ = Infinity, ABRUFE = [], FENSTER = [], GESEHEN = [];
const voll = x => new URL(x.url || x, "https://app.invalid/"), pfadVon = x => voll(x).pathname + voll(x).search;
const lagerObjekt = m => ({ match: async n => m.get(pfadVon(n))?.clone(), put: async (n, a) => { if (PLATZ-- <= 0) throw new DOMException("voll", "QuotaExceededError"); m.set(pfadVon(n), a); } });
const caches = { open: async n => { if (!LAGER.has(n)) LAGER.set(n, new Map()); return lagerObjekt(LAGER.get(n)); }, keys: async () => [...LAGER.keys()], delete: async n => LAGER.delete(n),
  match: async n => { for (const m of LAGER.values()) if (m.has(pfadVon(n))) return m.get(pfadVon(n)).clone(); } };
const fetch = async z => { const p = voll(z).pathname.slice(1) || "index.html"; ABRUFE.push(p); if (OFFLINE) throw new TypeError("offline");
  return p in NETZ ? new Response(NETZ[p]) : new Response("", { status: 404 }); };
// Startet eine Fassung des Dienst-Skripts; uebernommen zählt skipWaiting().
const dienst = (version, dateien) => {
  const h = {}, zustand = { uebernommen: 0 };
  const self = { location: new URL("https://app.invalid/sw.js"), addEventListener: (art, f) => { h[art] = f; }, skipWaiting() { zustand.uebernommen++; },
    clients: { claim: async () => {}, get: async id => FENSTER.find(f => f.id === id), matchAll: async () => FENSTER } };
  vm.runInNewContext(QUELLE.replace("__VERSION__", version).replace("__DATEIEN__", JSON.stringify(Object.fromEntries(Object.entries(dateien).map(([n, t]) => [n, kurz(t)])))),
    { self, caches, fetch, URL, Response, Headers, crypto: globalThis.crypto, AbortController, MessageChannel, TypeError, Uint8Array, setTimeout, clearTimeout, setInterval, clearInterval, console: still });
  const warten = async (art, mehr = {}) => { let p; h[art]({ waitUntil: x => { p = x; }, respondWith: x => { p = x; }, ...mehr }); return p; };
  return Object.assign(zustand, { installieren: () => warten("install"), aktivieren: () => warten("activate"), nachricht: data => h.message({ data }),
    holen: (pfad, { methode = "GET", mode = "cors", clientId = "", koerper = "" } = {}) => warten("fetch", { clientId, request: { url: "https://app.invalid" + pfad, method: methode, mode,
      headers: new Headers({ "Content-Type": "application/json" }), arrayBuffer: async () => new TextEncoder().encode(koerper).buffer } }) });
};
const alt = { "index.html": "<script src=start.js?v=1.0>", "kern.js": "kern1", "icon.svg": "bild" }, neu = { "index.html": "<script src=start.js?v=2.0>", "kern.js": "kern2", "icon.svg": "bild" };
const text = async a => (await a).text();
const fenster = (id, antwort) => ({ id, postMessage(n, [port]) { GESEHEN.push([id, n.methode, n.pfad]); if (antwort) port.postMessage(antwort); } });
const gut = { status: 200, kopf: [["Content-Type", "application/pdf"], ["Set-Cookie", "x=1"], ["Location", "https://evil.invalid"]], koerper: new TextEncoder().encode("ok").buffer };
NETZ = alt; const a = dienst("1.0", alt); await a.installieren(); await a.aktivieren();    // die bisherige Fassung läuft
"""


def dienst(ablauf: str) -> object:
    """Führt sw.js mit den Attrappen DIENST aus (Fassung 1.0 als a eingerichtet), danach ablauf."""
    return js_lauf({"QUELLE": lesen("sw.js", MOBIL)}, DIENST, ablauf)


@MIT_NODE
class DienstSkript(unittest.TestCase):
    """sw.js: Update bei offener Seite, offline, voller Speicher und Schutz der Anfragen."""

    def test_update_bei_offener_seite_wartet_und_alte_fassung_laeuft_weiter(self):
        r = dienst("""NETZ = neu; ABRUFE = []; const b = dienst("2.0", neu); await b.installieren(); const geladen = [...ABRUFE].sort(); OFFLINE = true;
const vorher = [await text(a.holen("/")), await text(a.holen("/kern.js?v=1.0"))]; b.nachricht("anders"); b.nachricht({ art: "weiter" }); const ungefragt = b.uebernommen;
b.nachricht("weiter"); LAGER.set("zeiterfassung-oberflaeche", new Map()); await b.aktivieren();
aus({ geladen, vorher, ungefragt, gefragt: b.uebernommen, kern: await text(b.holen("/kern.js?v=2.0")), lager: [...LAGER.keys()].sort() });""")
        self.assertEqual(r, {"geladen": ["index.html", "kern.js"], "vorher": ["<script src=start.js?v=1.0>", "kern1"], "ungefragt": 0, "gefragt": 1, "kern": "kern2",
                             "lager": ["zeiterfassung-2.0", "zeiterfassung-oberflaeche"]})

    def test_gescheitertes_update_laesst_die_alte_fassung_offline_starten(self):
        """Speicher voll, Datei verändert oder kein Netz: Die neue Fassung wird nicht eingerichtet, die alte startet weiter ohne Netz."""
        for stoerung in ("PLATZ = 1;", "NETZ = {...neu, 'kern.js': 'verändert'};", "OFFLINE = true;"):
            with self.subTest(stoerung=stoerung):
                r = dienst("NETZ = neu;" + stoerung + "let fehler = false; await dienst('2.0', neu).installieren().catch(() => { fehler = true; }); OFFLINE = true;"
                           "aus([fehler, await text(a.holen('/')), await text(a.holen('/kern.js')), await text(a.holen('/icon.svg'))]);")
                self.assertEqual(r, [True, "<script src=start.js?v=1.0>", "kern1", "bild"])

    def test_vom_browser_geraeumtes_lager_laedt_aus_dem_netz(self):
        self.assertEqual(dienst("LAGER.clear(); aus(await text(a.holen('/icon.svg')));"), "bild")

    def test_download_mit_zweitem_stummen_tab(self):
        """Der Download hat kein eigenes Fenster: Das Fenster mit dem Rechenkern antwortet, ein zweiter Tab („schon offen“) stört nicht. Nur bekannte Kopfzeilen."""
        r = dienst("FENSTER = [fenster('b', null), fenster('a', gut)]; const x = await a.holen('/api/monat/2024/2.pdf', {mode: 'navigate'});"
                   "aus([x.status, await x.text(), x.headers.get('Content-Type'), x.headers.get('Location'), x.headers.get('Content-Security-Policy')]);")
        self.assertEqual(r, [200, "ok", "application/pdf", None, "default-src 'none'; sandbox"])

    def test_schreiben_nur_von_der_eigenen_seite(self):
        """Ein Formular einer fremden Seite (Seitenaufruf mit POST) und unbekannte Methoden erreichen Python nie; ohne Fenster kommt 503 statt eines Netzaufrufs."""
        r = dienst("""FENSTER = [fenster("a", gut)]; ABRUFE = [];
const s = [(await a.holen("/api/tag", { methode: "POST", mode: "navigate" })).status, (await a.holen("/api/tag", { methode: "PATCH", clientId: "a" })).status];
const vorher = GESEHEN.length; s.push((await a.holen("/api/tag", { methode: "PUT", clientId: "a", koerper: "{}" })).status); FENSTER = [];
s.push((await a.holen("/api/heute")).status); aus({ s, vorher, GESEHEN, ABRUFE });""")
        self.assertEqual(r, {"s": [405, 405, 200, 503], "vorher": 0, "GESEHEN": [["a", "PUT", "/api/tag"]], "ABRUFE": []})

    def test_fehler_der_seite_ohne_echo(self):
        r = dienst("FENSTER = [fenster('a', {fehler: 'Traceback geheim'})]; const x = await a.holen('/api/tag?x=<b>', {clientId: 'a'}); aus([x.status, await x.text()]);")
        self.assertEqual(r[0], 503)
        self.assertNotIn("geheim", r[1])
        self.assertNotIn("<b>", r[1])


NAME = "abgleich-00000000000000aa.zsich"
TOKEN = "t" * 40
INHALT = b"ZEITSICH-Test"


class GitHubImBrowser(unittest.TestCase):
    """GitHubZiel auf dem Weg der Web-App (_browser_anfrage mit nachgebautem XMLHttpRequest): 401, 403, 409, 422, Ratenbegrenzung."""

    LISTE = (200, [{"name": NAME, "sha": "neu1", "type": "file"}], {})
    GELUNGEN = (200, {"content": {"sha": "neu2"}}, {})

    def ablegen(self, *antworten) -> list:
        """Legt INHALT ab; antworten: (Status, JSON, Kopfzeilen) je Anfrage in Folge. Rückgabe die gesendeten [(Methode, Körper)], auch in
        self.gesendet, falls das Ziel einen Fehler wirft (er geht durch)."""
        gesendet, offen = [], list(antworten)
        self.gesendet = gesendet

        class Anfrage:
            """Ersatz für XMLHttpRequest."""
            timeout = 0

            def open(self, methode, *_):
                """Merkt die Methode."""
                self.methode = methode

            def setRequestHeader(self, *_):
                """Ohne Wirkung."""

            def send(self, koerper):
                """Schreibt mit und übernimmt die nächste Antwort."""
                gesendet.append((self.methode, json.loads(koerper) if koerper else None))
                self.status, inhalt, self.kopf = offen.pop(0)
                self.responseText = json.dumps(inhalt)

            def getResponseHeader(self, name):
                """Kopfzeile der Antwort oder None."""
                return self.kopf.get(name.lower())
        js = types.SimpleNamespace(XMLHttpRequest=types.SimpleNamespace(new=Anfrage))
        with mock.patch.dict(sys.modules, {"js": js}), mock.patch.object(sys, "platform", "emscripten"), mock.patch.dict(sicherung._GITHUB_LISTEN, clear=True):
            sicherung.GitHubZiel("konto/repo", TOKEN).ablegen(NAME, INHALT)
        return gesendet

    def test_veraltete_kennung_holt_die_liste_und_wiederholt_einmal(self):
        """Abbruch nach dem Commit, Antwort verloren: 409 oder 422, dann mit frischer Kennung gespeichert."""
        for status in (409, 422):
            with self.subTest(status=status):
                gesendet = self.ablegen((status, {"message": "sha"}, {}), self.LISTE, self.GELUNGEN)
                self.assertEqual([m for m, _ in gesendet], ["PUT", "GET", "PUT"])
                self.assertEqual((gesendet[2][1]["sha"], gesendet[2][1]["content"]), ("neu1", base64.b64encode(INHALT).decode()))

    def test_bleibender_konflikt_endet_nach_zwei_versuchen(self):
        for status in (409, 422):
            with self.subTest(status=status):
                with self.assertRaises(sicherung.GitHubFehler):
                    self.ablegen((status, {}, {}), self.LISTE, (status, {}, {}))
                self.assertEqual([m for m, _ in self.gesendet], ["PUT", "GET", "PUT"])

    def test_token_abgelehnt_ohne_wiederholung_und_ohne_echo(self):
        for status in (401, 403):
            with self.subTest(status=status):
                with self.assertRaises(sicherung.GitHubFehler) as f:
                    self.ablegen((status, {"message": "geheim " + TOKEN}, {"x-ratelimit-remaining": "4999"}))
                self.assertEqual(str(f.exception), sicherung.GITHUB_TOKEN_NEIN)
                self.assertFalse(sicherung.voruebergehend(f.exception))
                self.assertEqual(len(self.gesendet), 1)

    def test_ratenbegrenzung_ist_voruebergehend_und_kein_token_fehler(self):
        for status, kopf in ((403, {"x-ratelimit-remaining": "0"}), (403, {"retry-after": "60"}), (429, {})):
            with self.subTest(status=status, kopf=kopf):
                with self.assertRaises(sicherung.GitHubFehler) as f:
                    self.ablegen((status, {"message": "limit"}, kopf))
                self.assertTrue(sicherung.voruebergehend(f.exception))
                self.assertNotEqual(str(f.exception), sicherung.GITHUB_TOKEN_NEIN)
                self.assertEqual(len(self.gesendet), 1)           # nicht sofort noch einmal, das verlängerte die Sperre


# Grenztage: Schalttag, 0 Minuten, Mitternacht, Teilzeit, Elternzeit, Feiertag, Jahreswechsel
ABSCHNITTE = ({"von": "2024-04-01", "bis": "2024-06-30", "art": "teilzeit", "wochenstunden": 20},
              {"von": "2024-07-01", "bis": "2024-09-30", "art": "elternzeit", "wochenstunden": 0})
TAGE = ({"datum": "2024-02-29", "ho": "8:00", "dst": "", "art": ""}, {"datum": "2024-02-28", "ho": "0:00", "dst": "", "art": ""},
        {"datum": "2024-03-05", "kommen": "00:00", "gehen": "00:01", "pause": "0:00"}, {"datum": "2024-04-03", "ho": "4:00", "dst": "", "art": ""},
        {"datum": "2024-07-03", "ho": "2:00", "dst": "", "art": ""}, {"datum": "2024-05-01", "ho": "3:00", "dst": "", "art": ""},
        {"datum": "2024-12-31", "ho": "4:00", "dst": "", "art": ""}, {"datum": "2025-01-01", "ho": "", "dst": "2:00", "art": ""})
SICHTEN = ("/api/monat/2024/2", "/api/monat/2024/3", "/api/monat/2024/4", "/api/monat/2024/5", "/api/monat/2024/7", "/api/monat/2024/12",
           "/api/monat/2025/1", "/api/jahr/2024", "/api/jahr/2025", "/api/abschnitte")
WIEDERHERSTELLEN = "/api/sicherung/wiederherstellen"


class WiederherstellenPerDatei(unittest.TestCase):
    """Herunterladen und Wiederherstellen in der Web-App: Grenztage überstehen den Weg auf ein leeres Gerät, falsche Dateien ändern nichts."""

    def setUp(self):
        """Startet die Web-App leer; Umgebung und Regeln werden danach zurückgestellt."""
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.addCleanup(konfig.laden, vorlage.frisch())
        self.addCleanup(web_start.beenden)
        self.neues_geraet()

    def neues_geraet(self):
        """Wechselt auf ein neues, leeres Gerät (eigener Ordner)."""
        web_start.beenden()
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        web_start.starten(ordner)

    def js(self, methode, pfad, daten=None):
        """Anfrage mit JSON-Kopf; Rückgabe (Status, Antwort)."""
        status, _, inhalt = web_start.anfrage(methode, pfad, JSON if daten is not None else "", "", json.dumps(daten).encode() if daten is not None else b"")
        return status, json.loads(inhalt)

    def fuellen(self) -> list:
        """Trägt ABSCHNITTE und TAGE ein; Rückgabe alle SICHTEN."""
        for a in ABSCHNITTE:
            self.assertEqual(self.js("POST", "/api/abschnitt", a)[0], 200, a)
        for t in TAGE:
            self.assertEqual(self.js("PUT", "/api/tag", t)[0], 200, t)
        return self.sichten()

    def sichten(self) -> list:
        """Antworten aller SICHTEN."""
        return [self.js("GET", p) for p in SICHTEN]

    def test_grenztage_kommen_auf_dem_neuen_geraet_an(self):
        vorher = self.fuellen()
        self.assertEqual(vorher[0][1]["tage"][28]["ho"], "08:00")   # Gegenprobe: Der Schalttag steht wirklich da
        datei = web_start.anfrage("GET", "/api/sicherung")[2]
        self.neues_geraet()
        self.assertNotEqual(self.sichten(), vorher)
        self.assertEqual(self.js("POST", WIEDERHERSTELLEN, {"bestaetigt": True, "daten": base64.b64encode(datei).decode()})[0], 200)
        self.assertEqual(self.sichten(), vorher)

    def test_falsche_datei_aendert_nichts_und_kommt_nicht_zurueck(self):
        vorher = self.fuellen()
        datei = web_start.anfrage("GET", "/api/sicherung")[2]
        geheim = b"Zz25Echo<script>"
        for name, inhalt in (("leer", b""), ("Text", geheim), ("abgeschnitten", datei[:len(datei) // 2]), ("nur Kopf", datei[:16] + geheim * 50)):
            with self.subTest(name):
                status, antwort = self.js("POST", WIEDERHERSTELLEN, {"bestaetigt": True, "daten": base64.b64encode(inhalt).decode()})
                self.assertEqual(status, 400)
                self.assertNotIn("Zz25Echo", json.dumps(antwort))
                self.assertEqual(self.sichten(), vorher)

    def test_ohne_json_kopf_oder_bestaetigung_abgelehnt(self):
        vorher = self.fuellen()
        koerper = {"daten": base64.b64encode(web_start.anfrage("GET", "/api/sicherung")[2]).decode()}
        self.assertEqual(web_start.anfrage("POST", WIEDERHERSTELLEN, "text/plain", "", json.dumps({**koerper, "bestaetigt": True}).encode())[0], 415)
        for wert in (None, False, "true", 1):
            with self.subTest(bestaetigt=wert):
                self.assertEqual(self.js("POST", WIEDERHERSTELLEN, {**koerper, "bestaetigt": wert})[0], 400)
        self.assertEqual(self.sichten(), vorher)


if __name__ == "__main__":
    unittest.main()
