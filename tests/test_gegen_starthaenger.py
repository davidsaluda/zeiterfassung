# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box, Browser) zu den Starthängern der Web-App ohne Server (Analyse 23.11.2026): geschrieben nur aus der Beschreibung,
ohne den Code der Korrekturen zu kennen. Nachgestellt wird jeweils ein Netz, das nie antwortet:

(a) Synchronisierung mit GitHub eingerichtet (Testwerte, nie ein echtes Token), api.github.com antwortet nie: Die Übersicht erscheint binnen 25 s
    nach dem Öffnen, und der Rechenkern beantwortet danach wieder Anfragen (api/version).
(b) Folgestart, der Abruf von sw.js hängt (Update-Prüfung des Browsers): Der Start ist binnen 8 s fertig (Starttafel weg, Übersicht da).
    Gemessen wird der zweite Start nach dem Hänger: Erst dann reiht sich die Anmeldung des Dienst-Skripts hinter den offenen Update-Auftrag
    (beim ersten Start mit hängendem sw.js startet die App auch heute).
(c) Erster Start, der Rechenkern (pyodide/pyodide.asm.wasm) kommt nie an: Binnen 30 s steht auf der Starttafel ein Text mit Knopf „Neu laden“.
(d) Synchronisieren mit GitHub läuft (POST /abgleich/jetzt offen), die Aktion des Knopfs „Neu laden“ (neuLaden): Die Seite lädt binnen 7 s neu.
Dazu ein Kontrollfall ohne Hänger, der auch auf main grün ist: Rot in (a)–(d) heißt dann Hänger, nicht kaputter Prüfaufbau.

Technik: Die Web-App wird aus diesem Quellstand gebaut (web_bauen.bauen, ohne Tests und Design-Prüfung davor) und von einem eigenen Dateiserver in node
auf 127.0.0.1 ausgeliefert, der ausgewählte Dateien nie beantwortet. Chrome ohne Fenster wird über das DevTools-Protokoll gesteuert; Anfragen an
api.github.com aus Seite und Rechenkern (Arbeitsfaden, Target.setAutoAttach) fängt Fetch.requestPaused ab: beim Einrichten mit erfundenen Antworten,
danach ohne Antwort. Chrome löst keinen Namen auf (--host-resolver-rules), nichts verlässt den Rechner. Jeder Fall meldet, ob sein Hänger wirklich
eintrat („hergestellt“); sonst ist der Test rot, nie grün. Ohne node, Chrome, Python 3.14 oder das Pyodide-Lager (build/pyodide-…,
Umgebung HO_PYODIDE_LAGER) wird übersprungen. Diese Tests dürfen auf main rot sein."""
import concurrent.futures
import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
QUELLE = os.path.dirname(HIER)
sys.path.insert(0, QUELLE)
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(QUELLE, "werkzeuge", "bauen"))
from test_pruef_design import BROWSER  # noqa: E402

try:
    import web_bauen  # noqa: E402
    from werkzeuge.workflow_neu import haupt_wurzel  # noqa: E402
except ImportError:                                          # Weitergabe-Kopie ohne Bauwerkzeuge
    web_bauen = None

FAELLE = ("kontrolle", "a", "b", "c", "d")
LAUF_MAX_S = 240                                            # ein Fall braucht höchstens rund 90 s (zwei Starts plus Frist); danach gilt er als hängend
# Arbeitskopien (git worktree) haben kein eigenes Lager: dann gilt das im Haupt-Repo, sonst liefen dort alle Browser-Tests still nicht
LAGER = os.environ.get("HO_PYODIDE_LAGER") or (web_bauen and os.path.join(haupt_wurzel(QUELLE), "build", "pyodide-" + web_bauen.PYODIDE)) or ""


def _fehlt() -> str:
    """Grund zum Überspringen, "" wenn alles da ist (node, Chrome, Bauwerkzeug, Python 3.14, vollständiges Pyodide-Lager: nie aus dem Netz laden)."""
    if not shutil.which("node"):
        return "node fehlt"
    if not BROWSER:
        return "Chrome oder Edge fehlt"
    if web_bauen is None:
        return "Bauwerkzeug web_bauen fehlt"
    try:
        if not web_bauen.lager_vollstaendig(LAGER):
            return "Pyodide-Lager unvollständig: " + LAGER
    except OSError:
        return "Pyodide-Lager fehlt: " + LAGER
    if not web_bauen.python_fuer_pyodide():
        return "Python " + web_bauen.PYTHON_FUER_PYODIDE + " fehlt"
    return ""


GRUND = _fehlt()


def _lauf(treiber: str, web: str, fall: str) -> dict:
    """Ein Fall im eigenen node-Prozess (eigener Chrome, eigener Dateiserver); Zeitüberschreitung oder fehlende Ausgabe werden zum Fehler-Eintrag."""
    try:
        aus = subprocess.run([shutil.which("node"), treiber, web, fall, BROWSER], capture_output=True, text=True, encoding="utf-8", timeout=LAUF_MAX_S)
    except subprocess.TimeoutExpired:
        return {"fall": fall, "fehler": f"Treiber nach {LAUF_MAX_S} s abgebrochen"}
    zeilen = [z for z in aus.stdout.splitlines() if z.startswith("{")]
    return json.loads(zeilen[-1]) if zeilen else {"fall": fall, "fehler": "keine Ausgabe: " + aus.stderr[-500:]}


@functools.lru_cache(maxsize=None)
def ergebnisse() -> dict:
    """Baut die Web-App einmal aus diesem Quellstand und spielt alle Fälle parallel durch. Rückgabe: {Fall: JSON des Treibers}."""
    ordner = tempfile.mkdtemp(prefix="pruef-starthaenger-")
    try:
        web = os.path.join(ordner, "web")
        web_bauen.bauen(web, LAGER)
        treiber = os.path.join(ordner, "treiber.mjs")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(TREIBER)
        with concurrent.futures.ThreadPoolExecutor(len(FAELLE)) as pool:
            return dict(zip(FAELLE, pool.map(lambda fall: _lauf(treiber, web, fall), FAELLE)))
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


@unittest.skipIf(GRUND, GRUND)
class Starthaenger(unittest.TestCase):
    """Die Web-App startet und bleibt bedienbar, auch wenn ein Teil des Netzes nie antwortet."""

    @classmethod
    def setUpClass(cls):
        """Baut und spielt alle Fälle einmal für die ganze Klasse: Mit setUpClass startet tests_laufen sie als Ganzes statt je Methode in einem
        eigenen Prozess, der den ganzen Lauf wiederholt (29.11.2026: 5 Prozesse, zusammen 291 s statt rund 65 s)."""
        ergebnisse()

    def pruefen(self, fall: str) -> None:
        """Fall wurde hergestellt (sein Hänger trat ein) und das Ziel war binnen der Frist erreicht."""
        e = ergebnisse()[fall]
        self.assertNotIn("fehler", e, e)
        self.assertTrue(e["hergestellt"], f"Szenario nicht hergestellt: {e}")
        self.assertIsNotNone(e["ms"], f"Frist {e['grenze']} ms verstrichen: {e}")
        self.assertLessEqual(e["ms"], e["grenze"], e)

    def test_kontrolle_ohne_haenger(self):
        """Ohne Hänger kommt die frisch gebaute App bis zur Übersicht (sonst sagt Rot in a–d nichts)."""
        self.pruefen("kontrolle")

    def test_a_github_antwortet_nie(self):
        """(a) GitHub verbunden, api.github.com antwortet nie: Übersicht und Antwort auf api/version binnen 25 s nach dem Öffnen."""
        self.pruefen("a")

    def test_b_folgestart_sw_haengt(self):
        """(b) Folgestart, Abruf von sw.js hängt: Starttafel weg und Übersicht da binnen 8 s."""
        self.pruefen("b")

    def test_c_erststart_kern_haengt(self):
        """(c) Erster Start, pyodide/pyodide.asm.wasm kommt nie an: binnen 30 s Starttafel mit Knopf „Neu laden“."""
        self.pruefen("c")

    def test_d_neu_laden_bei_offener_synchronisierung(self):
        """(d) POST /abgleich/jetzt hängt an GitHub, „Neu laden“: Die Seite lädt binnen 7 s neu."""
        self.pruefen("d")


# Treiber in node (Dateiserver mit Hängern, Chrome über das DevTools-Protokoll); wird je Lauf in einen Zeitordner geschrieben.
TREIBER = r"""// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Treiber für tests/test_gegen_starthaenger.py: liefert die gebaute Web-App von 127.0.0.1 aus, hält ausgewählte Dateien und GitHub-Anfragen ohne Antwort fest
// und misst in Chrome ohne Fenster, ob die App trotzdem startet. Aufruf: node treiber.mjs <Web-Ordner> <Fall> <Chrome>; Ausgabe: eine Zeile JSON.
import {spawn} from "node:child_process";
import {mkdtempSync, readFileSync, rmSync, statSync} from "node:fs";
import http from "node:http";
import {tmpdir} from "node:os";
import {extname, join, normalize} from "node:path";

const [WEB, FALL, CHROME] = process.argv.slice(2);
const TYP = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".wasm": "application/wasm", ".zip": "application/zip", ".whl": "application/zip", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json"};
const REPO = "pruef-konto/pruef-daten", TOKEN = "github_pat_" + "0".repeat(36);   // Testwerte, nie ein echtes Token
const warte = ms => new Promise(r => setTimeout(r, ms));
const halten = new Set(), gesehen = new Set(), festgehalten = [];
let github = "falsch", githubGehalten = 0;                                        // falsch: erfundene Antworten (Einrichten); halten: nie antworten

// Eigener Dateiserver: Pfade in halten bekommen nie eine Antwort (der Hänger), alles andere ohne Zwischenspeicher.
const server = http.createServer((anf, ant) => {
  const pfad = decodeURIComponent(new URL(anf.url, "http://x").pathname).replace(/^\/+/, "") || "index.html";
  for (const h of halten) if (pfad === h) { gesehen.add(h); festgehalten.push(ant); return; }
  const datei = normalize(join(WEB, pfad));
  try {
    if (!datei.startsWith(normalize(WEB)) || !statSync(datei).isFile()) throw 0;
    ant.writeHead(200, {"Content-Type": TYP[extname(datei)] || "application/octet-stream", "Cache-Control": "no-store"});
    ant.end(readFileSync(datei));
  } catch { ant.writeHead(404); ant.end(); }
});
await new Promise(ok => server.listen(0, "127.0.0.1", ok));
const ADRESSE = `http://127.0.0.1:${server.address().port}/`;

const PROFIL = mkdtempSync(join(tmpdir(), "pruef-haenger-"));
// Kein Name wird aufgelöst: nichts verlässt den Rechner, auch nicht, wenn das Abfangen versagt.
const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${PROFIL}`, "--no-first-run", "--no-default-browser-check",
  "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "about:blank"], {stdio: "ignore"});

let ws, nr = 0, seite;
const offen = new Map(), lauscher = [];
// CDP-Befehl, optional an eine Sitzung (flatten); 60 s Frist, damit ein abgestürzter Browser gemeldet wird statt zu hängen.
const cdp = (method, params = {}, sessionId) => new Promise((ok, nein) => {
  const id = ++nr, zeit = setTimeout(() => { offen.delete(id); nein(new Error("Chrome antwortet nicht: " + method)); }, 60000);
  offen.set(id, {ok: w => { clearTimeout(zeit); ok(w); }, nein: f => { clearTimeout(zeit); nein(f); }});
  ws.send(JSON.stringify({id, method, params, ...(sessionId ? {sessionId} : {})}));
});
// Wertet text in der Seite aus (mit await); null, wenn die Seite gerade neu lädt.
const js = async text => {
  try { const r = await cdp("Runtime.evaluate", {expression: text, awaitPromise: true, returnByValue: true}, seite); return r.exceptionDetails ? null : r.result.value; }
  catch { return null; }
};
// Wartet bis frist (ms ab jetzt), bis bedingung() wahr ist; Rückgabe: vergangene ms oder null.
async function bis(bedingung, frist) {
  const t0 = Date.now();
  while (Date.now() - t0 < frist) { if (await bedingung()) return Date.now() - t0; await warte(100); }
  return null;
}
const UEBERSICHT = `!window.__alt && !document.getElementById("start") && !!document.querySelector("#inhalt .card")`;
const STARTTEXT = `document.getElementById("start-text")?.textContent || ""`;
const NEU_LADEN_KNOPF = `!window.__alt && [...document.querySelectorAll("#start button")].some(b => b.textContent.trim() === "Neu laden" && b.getClientRects().length > 0)`;
// Öffnet die App neu (alte Seite markiert, damit keine Prüfung die alte Seite liest).
const oeffnen = async () => { await js("window.__alt = true"); await cdp("Page.navigate", {url: ADRESSE + "?n=" + Date.now() + "#/start"}, seite); };
// Antwort an die Kern-Anfrage api/… über fetch der Seite (Status).
const anfrage = (m, p, k) => js(`fetch(${JSON.stringify(p)}, {method: "${m}", headers: {"Content-Type": "application/json"}, body: ${JSON.stringify(JSON.stringify(k))}}).then(r => r.status)`);

// Antwort an GitHub beim Einrichten: CORS-Vorabfrage, das Repo (privat, Schreibrecht), sonst 404.
function githubAntwort(req) {
  const herkunft = ADRESSE.slice(0, -1);
  const kopf = [["Access-Control-Allow-Origin", herkunft], ["Access-Control-Allow-Methods", "GET, PUT, DELETE"], ["Content-Type", "application/json"],
    ["Access-Control-Allow-Headers", req.headers["Access-Control-Request-Headers"] || req.headers["access-control-request-headers"] || "Authorization, Accept, X-GitHub-Api-Version, If-None-Match, Content-Type"]];
  if (req.method === "OPTIONS") return {responseCode: 204, responseHeaders: kopf.map(([name, value]) => ({name, value}))};
  const repo = new URL(req.url).pathname === "/repos/" + REPO;
  const body = Buffer.from(repo ? JSON.stringify({private: true, permissions: {push: true}}) : "{}").toString("base64");
  return {responseCode: repo ? 200 : 404, responseHeaders: kopf.map(([name, value]) => ({name, value})), body};
}

// Verbindet mit Chrome (Browser-Sitzung), hängt sich an die Seite und an jeden Arbeitsfaden, den sie startet, und fängt dort alle Anfragen an api.github.com ab.
async function verbinden() {
  let port;
  for (let i = 0; i < 300 && !port; i++) { try { port = readFileSync(join(PROFIL, "DevToolsActivePort"), "utf-8").split("\n")[0]; } catch { await warte(100); } }
  if (!port) throw new Error("Chrome nennt seinen Anschluss nicht");
  const browser = (await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()).webSocketDebuggerUrl;
  ws = new WebSocket(browser);
  await new Promise((ok, nein) => { ws.onopen = ok; ws.onerror = nein; });
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) { const o = offen.get(m.id); offen.delete(m.id); if (o) m.error ? o.nein(new Error(m.error.message)) : o.ok(m.result); return; }
    for (const l of lauscher) l(m);
    if (m.method === "Target.attachedToTarget") {             // Seite, Arbeitsfaden (Rechenkern) und Dienst-Skript: GitHub-Anfragen abfangen, dann weiterlaufen lassen
      const s = m.params.sessionId, art = m.params.targetInfo.type;
      (async () => {
        if (["worker", "page", "service_worker"].includes(art)) await cdp("Fetch.enable", {patterns: [{urlPattern: "*api.github.com*"}]}, s).catch(() => {});
        await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: true, flatten: true}, s).catch(() => {});
        await cdp("Runtime.runIfWaitingForDebugger", {}, s).catch(() => {});
      })();
    }
    if (m.method === "Fetch.requestPaused") {
      if (github === "halten") { githubGehalten++; return; }   // keine Antwort: wie eine Verbindung, die nie zurückkommt
      cdp("Fetch.fulfillRequest", {requestId: m.params.requestId, ...githubAntwort(m.params.request)}, m.sessionId).catch(() => {});
    }
  };
  const ziel = (await cdp("Target.getTargets")).targetInfos.find(t => t.type === "page");
  seite = (await cdp("Target.attachToTarget", {targetId: ziel.targetId, flatten: true})).sessionId;
  await cdp("Fetch.enable", {patterns: [{urlPattern: "*api.github.com*"}]}, seite);
  await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: true, flatten: true}, seite);
  await cdp("Page.enable", {}, seite);
  await cdp("Runtime.enable", {}, seite);
}

// Erster Start bis zur Übersicht, dann Passwort und GitHub-Verbindung (Testwerte, erfundene Antworten von GitHub) einrichten.
async function einrichten() {
  await oeffnen();
  if (await bis(() => js(UEBERSICHT), 60000) === null) throw new Error("Erster Start ohne Hänger kommt nicht bis zur Übersicht");
  const pw = await anfrage("POST", "api/abgleich/passwort", {passwort: "pruef-passwort-1"});
  const gh = await anfrage("PUT", "api/abgleich", {github: {repo: REPO, token: TOKEN}});
  const stand = await js(`fetch("api/abgleich").then(r => r.json()).then(s => !!(s.github && s.passwort))`);
  if (pw !== 200 || gh !== 200 || !stand) throw new Error(`Synchronisierung mit GitHub ließ sich nicht einrichten (Passwort ${pw}, GitHub ${gh}, Stand ${stand})`);
}

// Die Fälle (Name -> Ablauf): Rückgabe {hergestellt, ms (null = Frist verstrichen), grenze, text}.
const FAELLE = {
  async kontrolle() {                                         // ohne Hänger: Der Harness selbst bringt die App bis zur Übersicht
    await oeffnen();
    return {hergestellt: true, grenze: 60000, ms: await bis(() => js(UEBERSICHT), 60000)};
  },
  async a() {                                                 // GitHub verbunden, api.github.com antwortet nie
    await einrichten();
    github = "halten"; githubGehalten = 0;
    await oeffnen();
    const grenze = 25000, t0 = Date.now();
    const ms = await bis(async () => await js(UEBERSICHT) && await js(`Promise.race([fetch("api/version").then(r => r.ok), new Promise(ok => setTimeout(() => ok(false), 1000))])`), grenze);
    if (!githubGehalten) await bis(() => githubGehalten > 0, Math.max(0, grenze - (Date.now() - t0)));
    return {hergestellt: githubGehalten > 0, grenze, ms, text: await js(`document.getElementById("start-text")?.textContent || document.querySelector("#inhalt")?.innerText.slice(0, 200) || ""`)};
  },
  async b() {                                                 // Folgestart: Das Dienst-Skript ist eingerichtet, der Abruf von sw.js hängt
    await oeffnen();
    if (await bis(() => js(UEBERSICHT + ` && !!navigator.serviceWorker.controller`), 60000) === null) throw new Error("Erster Start kommt nicht bis zur Übersicht");
    halten.add("sw.js");
    // Erster Folgestart: Der Browser prüft sw.js auf ein Update, der Abruf hängt (der Update-Auftrag bleibt offen).
    // Gemessen wird der nächste Start: Seine Anmeldung reiht sich hinter den offenen Update-Auftrag (so öffnet die Person die App ein zweites Mal).
    await oeffnen();
    await bis(() => gesehen.has("sw.js"), 15000);
    await bis(() => js(UEBERSICHT), 15000);
    await oeffnen();
    const grenze = 8000;
    const ms = await bis(() => js(UEBERSICHT), grenze);
    return {hergestellt: gesehen.has("sw.js"), grenze, ms, text: await js(STARTTEXT)};
  },
  async c() {                                                 // Erster Start: Der Rechenkern (Pyodide) kommt nie an
    halten.add("pyodide/pyodide.asm.wasm");
    await oeffnen();
    const grenze = 30000;
    const ms = await bis(() => js(NEU_LADEN_KNOPF), grenze);
    return {hergestellt: gesehen.has("pyodide/pyodide.asm.wasm"), grenze, ms, text: await js(STARTTEXT)};
  },
  async d() {                                                 // Synchronisieren mit GitHub läuft (POST /abgleich/jetzt offen), die Person tippt „Neu laden“
    await einrichten();
    github = "halten"; githubGehalten = 0;
    await oeffnen();
    if (await bis(async () => githubGehalten > 0 && await js(`typeof neuLaden === "function" && SCHREIBEN_OFFEN > 0`), 30000) === null)
      return {hergestellt: false, grenze: 7000, ms: null};
    let neu = 0;
    lauscher.push(m => { if (m.sessionId === seite && m.method === "Page.frameStartedLoading") neu = neu || Date.now(); });
    const t0 = Date.now();
    await js(`neuLaden(); true`);                              // die Aktion des Knopfs „Neu laden“ (Band „Neue Version bereit“)
    const grenze = 7000;
    await bis(() => neu > 0, grenze);
    return {hergestellt: true, grenze, ms: neu ? neu - t0 : null};
  },
};

let aus;
try {
  await verbinden();
  aus = {fall: FALL, ...(await FAELLE[FALL]())};
} catch (e) {
  aus = {fall: FALL, fehler: String(e && e.message || e)};
}
console.log(JSON.stringify(aus));
for (const a of festgehalten) a.destroy();
chrome.kill();
server.close();
await warte(500);
try { rmSync(PROFIL, {recursive: true, force: true, maxRetries: 5}); } catch { /* Chrome gibt das Profil noch frei */ }
process.exit(0);
"""


if __name__ == "__main__":
    unittest.main()
