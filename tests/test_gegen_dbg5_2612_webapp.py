# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 5, Web-App ohne Server, in echtem Chrome (Fehlersuche 26.12.2026, nur erfundene Daten, nur lokale Attrappen).

(zukunft) Uhr mit Beginn an einem künftigen Tag: Blatt nennt den Beginn, „Beginn korrigieren“, danach normales „Gehen“.
(speicher) Schreiben in die IndexedDB scheitert (Transaktion bricht ab wie bei vollem Speicher): Meldung, Eingabe bleibt, nächster Versuch klappt, Neustart direkt nach dem Speichern.
(sync) Attrappe von GitHub mit Störungen (401, 403, 404, 409, 429, 5xx, Abbruch, halbe Antwort, Antwort nach dem Ablegen verloren): Meldung, nächster Versuch klappt, nichts doppelt.
(haengt) GitHub antwortet nie: das Speichern wartet hinter dem Sync höchstens die Frist des Rechenkerns (15 s).
(update, update_abbruch) Neue Fassung (zweiter Bau mit anderer Version): offene Eingabe, laufende Uhr, ohne Netz, alter Zwischenspeicher, halb geladene Datei.
(tabs) Zweiter Tab: gesperrt mit Meldung und Knopf, nach dem Schließen des ersten startet er mit allen Daten; Werkseinstellungen danach.
Bau, Dateiserver und Chrome-Steuerung kommen aus tests/test_gegen_starthaenger.py, Uhr und Hilfen aus test_gegen_dbg4_2612_webapp."""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg4_2612_webapp import ABSTUFUNG_ALT, ABSTUFUNG_NEU, HELFER  # noqa: E402
from test_gegen_starthaenger import BROWSER, GRUND, LAGER, TREIBER, web_bauen  # noqa: E402

ANFANG = "const FAELLE = {"
WEB_ALT = "const [WEB, FALL, CHROME] = process.argv.slice(2);"
WEB_NEU = "let [WEB, FALL, CHROME, WEB_B] = process.argv.slice(2);\nconst abschneiden = new Set();"
SERVER_ALT = 'const server = http.createServer((anf, ant) => {\n'
SERVER_NEU = SERVER_ALT + """  if (SERVER_AUS.an) { anf.socket.destroy(); return; }
  { const pfad0 = decodeURIComponent(new URL(anf.url, "http://x").pathname).replace(/^\\/+/, "") || "index.html";
    if (abschneiden.has(pfad0)) { const d = readFileSync(normalize(join(WEB, pfad0))); ant.writeHead(200, {"Content-Type": TYP[extname(pfad0)] || "application/octet-stream", "Cache-Control": "no-store"}); ant.write(d.subarray(0, d.length >> 1)); setTimeout(() => ant.destroy(), 100); return; } }
"""
SIM_ALT = 'if (github === "halten") { githubGehalten++; return; }'
SIM_NEU = 'if (github === "sim") { simBehandeln(m); return; }\n      ' + SIM_ALT
FAELLE = ("zukunft", "speicher", "sync", "haengt", "update", "update_abbruch", "tabs")
ZUKUNFT = r"""
// Ortszeit des Browsers (Zone des Rechners), ohne feste Zone.
const ZONE_HIER = Intl.DateTimeFormat().resolvedOptions().timeZone;
async function zukunftFall() {
  await starten();
  const jetzt = new Date(), morgen = new Date(jetzt.getTime() + 24 * 3600e3);
  await uhrStellen(lokal(ZONE_HIER, morgen.getFullYear(), morgen.getMonth() + 1, morgen.getDate(), 23, 30));    // der Rechenkern denkt, es sei morgen Abend
  const start = await ant("POST", "api/stempel", {aktion: "start", art: "ho", beginn: "23:10"});
  await uhrStellen(Date.now());                                                                      // zurück in die Gegenwart
  await js("stempelLaden().then(() => 1)");
  const vorher = await js(`({laeuft: stempelDaten?.laeuft, start: stempelDaten?.start_datum, heute: zeitHeuteIso(), kuenftig: beginnKuenftig(), band: !!document.querySelector("#b-korrektur")})`);
  await js("stempelBlatt(); 1"); await warte(300);
  const blatt1 = await js(`({text: document.querySelector("#blatt")?.innerText || "", ende: document.querySelector("#s-ende")?.value, korr: !!document.querySelector("#blatt [data-klick=beginnKorrigieren]")})`);
  // Gehen ohne vorher zu korrigieren (Ende von Hand eingetragen): der Dienst lehnt ab, das Blatt bleibt mit Meldung und Eingabe stehen.
  await js(`{ const f = document.querySelector("#s-ende"); f.value = "12:00"; f.dispatchEvent(new Event("input", {bubbles: true})); document.querySelector("#s-stop").click(); } 1`); await warte(1500);
  const ohneKorrektur = await js(`({fehler: document.querySelector("#s-fehler")?.innerText || "", blattOffen: blattOffen(), ende: document.querySelector("#s-ende")?.value, laeuft: stempelDaten?.laeuft})`);
  await js(`document.querySelector("#blatt [data-klick=beginnKorrigieren]")?.click(); 1`); await warte(300);
  const blatt2 = await js(`({text: document.querySelector("#blatt")?.innerText || "", feld: document.querySelector("#bk-beginn")?.value})`);
  const nun = new Date(Date.now() - 5 * 60e3), hhmm = String(nun.getHours()).padStart(2, "0") + ":" + String(nun.getMinutes()).padStart(2, "0");
  await js(`{ const f = document.querySelector("#bk-beginn"); f.value = ${JSON.stringify(hhmm)}; f.dispatchEvent(new Event("input", {bubbles: true})); document.querySelector("#bk-ok").click(); } 1`);
  await bis(() => js("!beginnKuenftig()"), 30000);
  const nachKorrektur = await js(`({fehler: document.querySelector("#s-fehler")?.innerText || "", feld: document.querySelector("#bk-beginn")?.value, start: stempelDaten?.start_datum, startText: stempelDaten?.start_text, kuenftig: beginnKuenftig(), blattOffen: blattOffen(), rueck: document.querySelector("#rueck")?.innerText || ""})`);
  await js("blattZuOhneFrage(); 1"); await warte(200);
  await js("stempelBlatt(); 1"); await warte(300);
  const blatt3 = await js(`({text: document.querySelector("#blatt")?.innerText.slice(0, 160) || "", ende: document.querySelector("#s-ende")?.value})`);
  await js(`document.querySelector("#s-stop")?.click(); 1`);
  await bis(() => js("stempelDaten?.laeuft === false"), 30000);
  const gehen = await js(`({laeuft: stempelDaten?.laeuft, blattOffen: blattOffen(), text: document.querySelector("#rueck")?.innerText || ""})`);
  const heute = await js("zeitHeuteIso()"), monat = await ant("GET", "api/monat/" + heute.slice(0, 4) + "/" + +heute.slice(5, 7));
  const tag = monat.body.tage.find(t => t.datum === heute);
  return {start: start.status, vorher, blatt1, ohneKorrektur, blatt2, nachKorrektur, blatt3, gehen, tag: tag && {ho: tag.ho, dst: tag.dst}, meldungen: meldungen.slice(0, 5)};
}
"""

SIM = r"""
import {createHash} from "node:crypto";
// Attrappe von GitHub im Speicher (nur lokal: Anfragen an api.github.com fängt der Treiber ab, nichts verlässt den Rechner). Fehlerplan sim.fehler:
// {wenn: (Methode, Pfad) => bool, art, code, rest}; art: "status" (Antwort mit code), "abbruch" (Verbindung reißt), "halten" (nie eine Antwort),
// "abgeschnitten" (halbe Antwort), "nach_speichern" (Datei wird abgelegt, die Antwort geht verloren).
const sim = {dateien: new Map(), log: [], getroffen: 0, fehler: [], halten: []};
const blobKennung = daten => createHash("sha1").update(Buffer.concat([Buffer.from(`blob ${daten.length}\0`), daten])).digest("hex");
const SIM_KOPF = herkunft => [["Access-Control-Allow-Origin", herkunft], ["Access-Control-Allow-Methods", "GET, PUT, DELETE"], ["Content-Type", "application/json"],
  ["Access-Control-Allow-Headers", "Authorization, Accept, X-GitHub-Api-Version, If-None-Match, Content-Type"],
  ["Access-Control-Expose-Headers", "ETag, Retry-After, X-RateLimit-Remaining"]].map(([name, value]) => ({name, value}));
// Beantwortet eine abgefangene Anfrage an GitHub aus dem Speicher oder nach Fehlerplan.
function simBehandeln(m) {
  const req = m.params.request, id = m.params.requestId, s = m.sessionId, pfad = new URL(req.url).pathname.replace("/repos/" + REPO, "") || "/";
  const kopf = SIM_KOPF(ADRESSE.slice(0, -1));
  let stumm = false;                                                                // Datei abgelegt, Antwort geht verloren
  const antwort = (code, obj, extra = []) => stumm ? cdp("Fetch.failRequest", {requestId: id, errorReason: "ConnectionReset"}, s).catch(() => {}) : cdp("Fetch.fulfillRequest", {requestId: id, responseCode: code, responseHeaders: [...kopf, ...extra.map(([name, value]) => ({name, value}))],
    body: Buffer.from(typeof obj === "string" ? obj : JSON.stringify(obj)).toString("base64")}, s).catch(() => {});
  if (req.method === "OPTIONS") return antwort(204, "");
  sim.log.push(`${req.method} ${pfad}`);
  const body = req.postData ? JSON.parse(req.postData) : null;
  const liste = () => [...sim.dateien].map(([name, d]) => ({name, type: "file", sha: d.sha, size: d.daten.length}));
  const normal = () => {
    if (req.method === "GET" && pfad === "/") return antwort(200, {private: true, permissions: {push: true}});
    if (req.method === "GET" && pfad === "/contents/") return antwort(200, liste());
    if (req.method === "GET" && pfad.startsWith("/git/blobs/")) {
      const d = [...sim.dateien.values()].find(x => x.sha === pfad.slice(11));
      return d ? antwort(200, {content: d.daten.toString("base64"), encoding: "base64"}) : antwort(404, {message: "Not Found"});
    }
    const name = pfad.replace("/contents/", "");
    if (req.method === "PUT") {
      const alt = sim.dateien.get(name);
      if (alt && !body.sha) return antwort(422, {message: "sha wasn't supplied"});
      if (alt && body.sha !== alt.sha) return antwort(409, {message: "does not match"});
      const daten = Buffer.from(body.content, "base64"), sha = blobKennung(daten);
      sim.dateien.set(name, {daten, sha});
      return antwort(alt ? 200 : 201, {content: {name, sha}});
    }
    if (req.method === "DELETE") { sim.dateien.delete(name); return antwort(200, {}); }
    return antwort(404, {message: "Not Found"});
  };
  const f = sim.fehler.find(x => x.rest !== 0 && x.wenn(req.method, pfad));
  if (!f) return normal();
  f.rest--; sim.getroffen++;
  if (f.art === "status") return antwort(f.code, {message: "Fehler"}, f.kopf || []);
  if (f.art === "abbruch") return cdp("Fetch.failRequest", {requestId: id, errorReason: "ConnectionReset"}, s).catch(() => {});
  if (f.art === "halten") { sim.halten.push(id); return; }
  if (f.art === "abgeschnitten") return antwort(200, '{"content": {"na');
  if (f.art === "nach_speichern") { stumm = true; return normal(); }
}
const gleich = (methode, teil) => (m, p) => m === methode && p.includes(teil);
"""
UPDATE = r"""
// Zwei Fassungen der App (A läuft, B kommt): WEB_B ist der zweite Bau; der Dateiserver wechselt mit WEB = WEB_B. aus: Server antwortet nicht (Netz weg).
const SERVER_AUS = {an: false};
const version = () => js(`[...document.scripts].map(s => s.src).find(u => u.includes("/start.js?v="))?.split("?v=")[1] || ""`);
const lagerNamen = () => js(`caches.keys()`);
// Wie ant, aber wartet, bis die Seite nach einem Neuladen wieder antwortet (null heißt: Seite lädt gerade).
async function antWart(...a) { let r = null; await bis(async () => (r = await ant(...a)) !== null, 30000); return r || {body: null}; }
// Wartet, bis das Dienst-Skript die Seite steuert (erster Start fertig).
const gesteuert = () => bis(() => js(UEBERSICHT + ` && !!navigator.serviceWorker.controller`), 60000);
async function updateVorbereiten() {
  await starten();
  if (await gesteuert() === null) throw new Error("Erster Start: kein Dienst-Skript");
  await js(`caches.open("zeiterfassung-20200101.0000").then(c => c.put("/alt", new Response("alt"))).then(() => caches.open("fremd-lager")).then(c => c.put("/x", new Response("x"))).then(() => 1)`);
  const nun = new Date(Date.now() - 5 * 60e3), hhmm = String(nun.getHours()).padStart(2, "0") + ":" + String(nun.getMinutes()).padStart(2, "0");
  return {daten: await tagPut("2027-02-01"), uhr: (await ant("POST", "api/stempel", {aktion: "start", art: "ho", beginn: hhmm})).status, versionA: await version()};
}
async function updateFall() {
  const a = await updateVorbereiten();
  await js(`tagBearbeiten("2027-02-05"); 1`); await warte(500);
  await js(`{ const f = document.querySelector("#e-notiz"); f.value = "Nachtrag offen"; f.dispatchEvent(new Event("input", {bubbles: true})); window.__vor = true; } 1`);
  WEB = WEB_B;
  const gefunden = await js(`versionJetzt()`);
  const band = await bis(() => js(`NEUE_VERSION === true`), 30000);
  await warte(2500);
  const offen = await js(`({blatt: blattOffen(), notiz: document.querySelector("#e-notiz")?.value, gleicheSeite: window.__vor === true, band: !!document.querySelector("#neu-band, .neu-band, [data-neu]"), leiste: !!document.getElementById("neu-leiste")})`);
  await js("blattZuOhneFrage(); 1");
  SERVER_AUS.an = true;                                                                // Netz weg, bevor die neue Version übernommen wird
  await js("window.__alt = true; neuLaden(); 1");
  const da = await bis(async () => (await version()) === a.versionA ? false : await js(UEBERSICHT), 60000);
  SERVER_AUS.an = false;
  await warte(1500); await bis(() => js(UEBERSICHT), 30000);
  const tage = await tageLesen(), uhr = await antWart("GET", "api/stempel");
  return {a, gefunden, band, offen, da, versionB: await version(), tage, laeuft: uhr.body?.laeuft, lager: await lagerNamen(), meldungen: meldungen.slice(0, 5)};
}
async function updateAbbruchFall() {
  const a = await updateVorbereiten();
  await oeffnen();                                                                     // Folgestart: erst dann beobachtet start.js das Update
  if (await gesteuert() === null) throw new Error("Folgestart: kein Dienst-Skript");
  WEB = WEB_B;
  abschneiden.add("index.html");                                                       // die Datei kommt zur Hälfte an, dann reißt die Verbindung
  // Läuft die Update-Prüfung des Starts noch (alte Dateien), hängt sich Chrome an sie an und findet nichts: dann noch einmal fragen.
  let gefunden = false;
  await bis(async () => (gefunden = await js(`!!document.getElementById("neu-leiste") || versionJetzt().catch(e => "fehler:" + e.message)`)) === true, 30000);
  const leiste = await bis(() => js(`!!document.getElementById("neu-leiste")`), 20000);
  const zustand = await js(`navigator.serviceWorker.getRegistration().then(r => ({installing: r.installing?.state, waiting: r.waiting?.state, active: r.active?.state, neu: NEUE_VERSION}))`);
  const text = await js(`document.getElementById("neu-leiste")?.innerText || ""`);
  const weiter = await js(`!!document.querySelector("#inhalt .card")`);
  const tagNochMal = await tagPut("2027-02-02");
  abschneiden.clear();
  await js("window.__alt = true; document.querySelector('#neu-leiste button').click(); 1");                  // „Erneut versuchen“
  const bereit = await bis(() => js(UEBERSICHT + ` && NEUE_VERSION === true`), 60000);              // nach „Erneut versuchen“ lädt das Update und meldet sich als neue Version
  await js("window.__alt = true; neuLaden(); 1");
  const da = await bis(async () => (await version()) !== a.versionA && await js(UEBERSICHT), 60000);
  return {a, gefunden, leiste, zustand, text, weiter, tagNochMal, bereit, da, versionB: await version(), tage: await tageLesen(), lager: await lagerNamen(), meldungen: meldungen.slice(0, 5)};
}
"""
TABS = r"""
// Zweiter Tab neben dem ersten (gleiche Adresse, gleicher Speicher): Sitzung des Tabs und Auswertung in ihm.
async function tabOeffnen(url) {
  const {targetId} = await cdp("Target.createTarget", {url: "about:blank"});
  const sitzung = (await cdp("Target.attachToTarget", {targetId, flatten: true})).sessionId;
  await cdp("Page.enable", {}, sitzung); await cdp("Runtime.enable", {}, sitzung);
  await cdp("Page.navigate", {url}, sitzung);
  return {targetId, sitzung};
}
const jsIn = async (sitzung, text) => { try { const r = await cdp("Runtime.evaluate", {expression: text, awaitPromise: true, returnByValue: true}, sitzung); return r.exceptionDetails ? null : r.result.value; } catch { return null; } };
const MELDUNG_SCHON_OFFEN = `document.getElementById("start-text")?.textContent || ""`;
async function tabsFall() {
  await starten();
  const nun = new Date(Date.now() - 5 * 60e3), hhmm = String(nun.getHours()).padStart(2, "0") + ":" + String(nun.getMinutes()).padStart(2, "0");
  const erst = {tag: await tagPut("2027-02-01"), uhr: (await ant("POST", "api/stempel", {aktion: "start", art: "ho", beginn: hhmm})).status};
  const ersterId = (await cdp("Target.getTargets")).targetInfos.find(t => t.type === "page").targetId;
  const zwei = await tabOeffnen(ADRESSE + "?zwei=1#/start");
  await bis(async () => (await jsIn(zwei.sitzung, MELDUNG_SCHON_OFFEN)).includes("anderen Fenster"), 60000);
  const sperre = await jsIn(zwei.sitzung, `({text: document.getElementById("start-text").textContent, knopf: document.querySelector("#start button")?.textContent, fokus: document.activeElement === document.querySelector("#start button")})`);
  // Der erste Tab arbeitet weiter: Bearbeiten und Stempeln im Wechsel, der zweite bleibt gesperrt und ändert nichts.
  const weiter = [await tagPut("2027-02-02"), (await ant("POST", "api/stempel", {aktion: "stop", art: "ho", ende: hhmm.replace(/..$/, m => String(Math.min(59, +m + 4)).padStart(2, "0"))})).status, await tagPut("2027-02-03")];
  const zweiterNochGesperrt = await jsIn(zwei.sitzung, MELDUNG_SCHON_OFFEN);
  // Erster Tab zu, zweiter sofort „Neu laden“ (Sperre wird frei): startet mit allen Daten.
  const ersterZu = await Promise.race([cdp("Target.closeTarget", {targetId: ersterId}), warte(10000).then(() => ({success: "zeit"}))]);
  seite = zwei.sitzung;
  await jsIn(zwei.sitzung, `document.querySelector("#start button").click(); 1`);
  const startet = await bis(() => js(UEBERSICHT), 60000);
  const tage = startet === null ? null : await tageLesen();
  const stand = startet === null ? null : (await ant("GET", "api/stempel")).body?.laeuft;
  // Werkseinstellungen im einzigen Tab: danach startet die App leer und ohne „schon offen“.
  const werk = await ant("POST", "api/werkseinstellungen", {bestaetigt: true});
  await oeffnen();
  const leer = await bis(() => js(UEBERSICHT), 60000);
  return {erst, sperre, weiter, zweiterNochGesperrt, ersterZu, startet, tage, laeuftNoch: stand, werk: werk.status, leer, tageNachWerk: leer === null ? null : await tageLesen(), text: await js(STARTTEXT), meldungen: meldungen.slice(0, 5)};
}
"""
SPEICHER = r"""
const tagPut = datum => anfrage("PUT", "api/tag", {datum, ho: "8:00", dst: "", art: "", notiz: ""});
const tageLesen = () => js(`fetch("api/monat/2027/2").then(r => r.json()).then(m => m.tage.filter(t => t.ho && t.ho !== "00:00").map(t => t.datum))`);
const kernFaden = () => [...arbeiter][0];
// Lässt jedes Schreiben in die IndexedDB des Rechenkerns scheitern (Transaktion bricht ab wie bei vollem Speicher) oder hebt das wieder auf.
const speicherSperren = an => cdp("Runtime.evaluate", {expression: an
  ? `globalThis.__put ||= IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (...a) { const r = globalThis.__put.apply(this, a); this.transaction.abort(); return r; }; 1`
  : `if (globalThis.__put) IDBObjectStore.prototype.put = globalThis.__put; 1`}, kernFaden());
async function speicherFall() {
  await starten();
  const erst = await tagPut("2027-02-01");
  await speicherSperren(true);
  await js(`tagBearbeiten("2027-02-02"); 1`); await warte(500);
  await js(`{ const f = document.querySelector("#e-ho"); f.value = "8:00"; f.dispatchEvent(new Event("input", {bubbles: true})); document.querySelector("#e-ok").click(); } 1`);
  await bis(() => js(`!!document.querySelector("#e-fehler")?.innerText`), 10000);
  const voll = await js(`({fehler: document.querySelector("#e-fehler")?.innerText || "", blattOffen: blattOffen(), ho: document.querySelector("#e-ho")?.value})`);
  await speicherSperren(false);
  await js(`document.querySelector("#e-ok").click(); 1`);
  await bis(() => js(`!blattOffen()`), 10000);
  const nochmal = await js(`({blattOffen: blattOffen(), fehler: document.querySelector("#e-fehler")?.innerText || ""})`);
  const dritter = await tagPut("2027-02-03");
  await oeffnen();                                                                // gleich nach dem Speichern schließen und neu öffnen
  if (await bis(() => js(UEBERSICHT), 60000) === null) throw new Error("Neustart: " + await js(STARTTEXT));
  return {erst, voll, nochmal, dritter, tage: await tageLesen(), meldungen: meldungen.slice(0, 5)};
}
"""
SYNC = r"""
const SYNC_PW = "pruef-passwort-1";
// Eine Stufe der Störungsprobe: Fehlerplan setzen, einen Tag ändern, synchronisieren; liefert Antwort und Zustand der Attrappe.
async function syncStufe(name, plan, tag) {
  sim.fehler = plan; sim.getroffen = 0; sim.log = [];
  const speichern = await tagPut(tag);
  const jetzt = await Promise.race([ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}), warte(40000).then(() => ({status: "zeit"}))]);
  return {name, speichern, status: jetzt.status, text: jetzt.body?.fehler || jetzt.body?.hinweis || JSON.stringify(jetzt.body).slice(0, 200), getroffen: sim.getroffen,
    dateien: [...sim.dateien.keys()].length, puts: sim.log.filter(z => z.startsWith("PUT")).length};
}
async function syncFall() {
  github = "sim";
  await starten();
  const pw = await anfrage("POST", "api/abgleich/passwort", {passwort: SYNC_PW});
  const gh = await anfrage("PUT", "api/abgleich", {github: {repo: REPO, token: TOKEN}});
  const stufen = [await syncStufe("ok", [], "2027-03-01")];
  const nr = (a, b) => gleich(a, b);
  for (const [name, art, code, kopf] of [["401", "status", 401], ["403", "status", 403], ["404", "status", 404], ["409", "status", 409], ["429", "status", 429], ["403-limit", "status", 403, [["Retry-After", "60"]]], ["500", "status", 500], ["502", "status", 502], ["503", "status", 503],
      ["abbruch", "abbruch"], ["abgeschnitten", "abgeschnitten"], ["nach_speichern", "nach_speichern"]]) {
    const tag = "2027-03-" + String(2 + stufen.length).padStart(2, "0");
    stufen.push(await syncStufe(name, [{wenn: nr("PUT", "/contents/abgleich-"), art, code, kopf, rest: 1}], tag));
    stufen.push(await syncStufe(name + "-neu", [], tag));                         // nächster Versuch ohne Störung
  }
  stufen.push(await syncStufe("listenfehler", [{wenn: nr("GET", "/contents/"), art: "status", code: 500, rest: 1}], "2027-03-30"));
  stufen.push(await syncStufe("liste-abgeschnitten", [{wenn: nr("GET", "/contents/"), art: "abgeschnitten", rest: 1}], "2027-03-31"));
  // Dieselben Störungen über die Oberfläche: Knopf „Jetzt synchronisieren“ auf der Seite Synchronisieren.
  const ui = [];
  const sicht = await gehZu("#/sync");
  for (const [name, plan] of [["500", [{wenn: nr("PUT", "/contents/abgleich-"), art: "status", code: 500, rest: 1}]], ["ohne", []]]) {
    sim.fehler = plan; await tagPut("2027-04-0" + (ui.length + 1));
    await js(`document.querySelector("[data-klick=syncJetzt]")?.click(); 1`);
    await warte(3000);
    ui.push({name, text: await js(`document.querySelector("#sync-meldung")?.innerText || ""`), toast: await js(`document.querySelector("#toast")?.innerText || ""`)});
  }
  const heil = await js(`fetch("api/monat/2027/3").then(r => r.json()).then(m => m.tage.filter(t => t.ho && t.ho !== "00:00").length)`);
  return {pw, gh, stufen, ui, sicht, tageMitHo: heil, meldungen: meldungen.slice(0, 5)};
}
"""
HAENGT = r"""
// GitHub antwortet nie: wie lange hängt ein Tippen (Speichern), das während des Syncs kommt, und was meldet der Sync?
async function haengtFall() {
  github = "sim";
  await starten();
  await anfrage("POST", "api/abgleich/passwort", {passwort: SYNC_PW});
  await anfrage("PUT", "api/abgleich", {github: {repo: REPO, token: TOKEN}});
  await syncStufe("ok", [], "2027-03-01");
  sim.fehler = [{wenn: gleich("GET", "/contents/"), art: "halten", rest: -1}]; sim.getroffen = 0;
  const t0 = Date.now();
  const jetzt = ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}).then(a => ({...a, ms: Date.now() - t0}));
  await warte(1000);
  const t1 = Date.now(), speichern = await tagPut("2027-03-02"), speichernMs = Date.now() - t1;
  const sync = await jetzt;
  sim.fehler = [];
  const t2 = Date.now(), nochmal = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  return {speichern, speichernMs, sync: {status: sync.status, ms: sync.ms, text: sync.body?.fehler || ""}, nochmal: nochmal.status, nochmalMs: Date.now() - t2, gehalten: sim.halten.length};
}
"""
NEUE_FAELLE = ANFANG + r"""
  tabs: () => tabsFall(),
  update: () => updateFall(),
  update_abbruch: () => updateAbbruchFall(),
  haengt: () => haengtFall(),
  sync: () => syncFall(),
  zukunft: () => zukunftFall(),
  speicher: () => speicherFall(),
"""


def _treiber() -> str:
    """Der Treiber aus test_gegen_starthaenger mit Uhr und Zone der Hilfen aus Durchgang 4 und den Fällen dieser Datei."""
    if ANFANG not in TREIBER or ABSTUFUNG_ALT not in TREIBER:
        raise AssertionError("Treiber umgebaut: Anfang der Fälle oder Start der Fäden fehlt")
    if SIM_ALT not in TREIBER or WEB_ALT not in TREIBER or SERVER_ALT not in TREIBER:
        raise AssertionError("Treiber umgebaut: Behandlung der GitHub-Anfragen, Bau-Ordner oder Dateiserver fehlt")
    # Update-Fälle ohne Anhalten beim Start: Startet Chrome ein Dienst-Skript neu, bliebe es sonst angehalten (kein neues „attachedToTarget“) und die Seite 5 min leer.
    treiber = TREIBER.replace("waitForDebuggerOnStart: true", "waitForDebuggerOnStart: !FALL.startsWith('update')")
    return treiber.replace(WEB_ALT, WEB_NEU, 1).replace(SERVER_ALT, SERVER_NEU, 1).replace(SIM_ALT, SIM_NEU, 1).replace(ABSTUFUNG_ALT, ABSTUFUNG_NEU, 1).replace(ANFANG, HELFER + ZUKUNFT + SIM + SPEICHER + SYNC + HAENGT + UPDATE + TABS + NEUE_FAELLE, 1)


VERSION_B = "20300101.0001"                                   # erfundene zweite Fassung für die Update-Fälle
TOKEN_VORSILBE = "github_pat_"                                # so beginnt das erfundene Token der Prüfung; in keiner Meldung darf es stehen
FRIST_GITHUB_S = 15                                           # Zeitlimit des Rechenkerns je Anfrage an GitHub (GitHubZiel.warten)


def _bauen_zwei(ordner: str) -> tuple:
    """Baut die Web-App zweimal (Fassung A mit der Prüfversion, Fassung B mit VERSION_B); Rückgabe: (Ordner A, Ordner B)."""
    a, b = os.path.join(ordner, "web-a"), os.path.join(ordner, "web-b")
    web_bauen.bauen(a, LAGER)
    alt = web_bauen.VERSION
    web_bauen.VERSION = VERSION_B
    try:
        web_bauen.bauen(b, LAGER)
    finally:
        web_bauen.VERSION = alt
    return a, b


LAUF_ZWEI_MAX_S = 480                                         # unter Last (parallele Testläufe) braucht ein Fall mit Neustarts länger als die 240 s des Grundtreibers


def _lauf_zwei(treiber: str, web: str, web_b: str, fall: str) -> dict:
    """Ein Fall im eigenen node-Prozess mit beiden Fassungen (wie _lauf, dazu der zweite Bau-Ordner)."""
    try:
        aus = subprocess.run([shutil.which("node"), treiber, web, fall, BROWSER, web_b], capture_output=True, text=True, encoding="utf-8", timeout=LAUF_ZWEI_MAX_S)
    except subprocess.TimeoutExpired:
        return {"fall": fall, "fehler": f"Treiber nach {LAUF_ZWEI_MAX_S} s abgebrochen"}
    zeilen = [z for z in aus.stdout.splitlines() if z.startswith("{")]
    return json.loads(zeilen[-1]) if zeilen else {"fall": fall, "fehler": "keine Ausgabe: " + aus.stderr[-500:]}


@unittest.skipIf(GRUND, GRUND)
class WebAppImBrowser(unittest.TestCase):
    """Uhr in der Zukunft, voller Speicher, gestörter Sync, Tabs und neue Version der Web-App ohne Server in Chrome."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App zweimal und spielt alle Fälle parallel durch."""
        ordner = tempfile.mkdtemp(prefix="pruef-dbg5-")
        try:
            web, web_b = _bauen_zwei(ordner)
            treiber = os.path.join(ordner, "treiber.mjs")
            with open(treiber, "w", encoding="utf-8") as f:
                f.write(_treiber())
            with concurrent.futures.ThreadPoolExecutor(len(FAELLE)) as pool:
                cls.ergebnis = dict(zip(FAELLE, pool.map(lambda fall: _lauf_zwei(treiber, web, web_b, fall), FAELLE)))
        finally:
            shutil.rmtree(ordner, ignore_errors=True)

    def _fall(self, name: str) -> dict:
        """Ergebnis des Falls; rot, wenn der Treiber selbst scheiterte."""
        e = self.ergebnis[name]
        self.assertNotIn("fehler", e, e)
        return e

    def test_beginn_in_der_zukunft_wird_korrigiert_und_gehen_klappt(self):
        e = self._fall("zukunft")
        self.assertEqual(e["start"], 200, e)
        self.assertTrue(e["vorher"]["kuenftig"], e["vorher"])
        self.assertIn("in der Zukunft", e["blatt1"]["text"])
        self.assertEqual(e["blatt1"]["ende"], "", "Ende bleibt leer, jetzt läge vor dem Beginn")
        self.assertTrue(e["blatt1"]["korr"], "Knopf „Beginn korrigieren“ fehlt")
        self.assertIn("Beginn korrigieren", e["ohneKorrektur"]["fehler"], "Gehen vor der Korrektur: Meldung statt Buchung")
        self.assertEqual((e["ohneKorrektur"]["blattOffen"], e["ohneKorrektur"]["ende"], e["ohneKorrektur"]["laeuft"]), (True, "12:00", True), "Blatt und Eingabe bleiben")
        self.assertEqual(e["blatt2"]["feld"], "23:10", e["blatt2"])
        self.assertFalse(e["nachKorrektur"]["kuenftig"], e["nachKorrektur"])
        self.assertEqual(e["nachKorrektur"]["start"], e["vorher"]["heute"], e["nachKorrektur"])
        self.assertFalse(e["nachKorrektur"]["blattOffen"], e["nachKorrektur"])
        self.assertNotIn("vergessen", e["blatt3"]["text"], e["blatt3"])
        self.assertNotEqual(e["blatt3"]["ende"], "", "nach der Korrektur ist das Ende wieder „jetzt“")
        self.assertFalse(e["gehen"]["laeuft"], e["gehen"])
        self.assertTrue(e["gehen"]["text"].startswith("Gehen um"), e["gehen"])
        self.assertEqual(e["meldungen"], [], e)

    def test_voller_speicher_meldet_und_nichts_geht_verloren(self):
        e = self._fall("speicher")
        self.assertEqual((e["erst"], e["dritter"]), (200, 200), e)
        self.assertIn("dauerhaft gespeichert", e["voll"]["fehler"], e)
        self.assertTrue(e["voll"]["blattOffen"], "Das Blatt bleibt offen, die Eingabe geht nicht verloren")
        self.assertEqual(e["voll"]["ho"], "8:00", e)
        self.assertFalse(e["nochmal"]["blattOffen"], "Nach Platz schaffen klappt dasselbe Speichern")
        self.assertEqual(e["tage"], ["2027-02-01", "2027-02-02", "2027-02-03"], e)

    def test_gestoerter_sync_meldet_verstaendlich_und_der_naechste_versuch_klappt(self):
        e = self._fall("sync")
        self.assertEqual((e["pw"], e["gh"]), (200, 200), e)
        erwartet = {"401": "Token", "403": "Token", "404": "Token", "429": "Fehler 429", "403-limit": "Fehler 429", "500": "Fehler 500", "502": "Fehler 502", "503": "Fehler 503",
                    "abbruch": "nicht erreichbar", "abgeschnitten": "nicht erreichbar", "nach_speichern": "nicht erreichbar"}
        nach_name = {x["name"]: x for x in e["stufen"]}
        for name, text in erwartet.items():
            with self.subTest(stoerung=name):
                self.assertEqual(nach_name[name]["status"], 400, nach_name[name])
                self.assertIn(text, nach_name[name]["text"])
                self.assertNotIn(TOKEN_VORSILBE, nach_name[name]["text"])
                self.assertEqual(nach_name[name + "-neu"]["status"], 200, nach_name[name + "-neu"])
        self.assertEqual(nach_name["409"]["status"], 200, "409 (Stand veraltet): die App holt die Liste neu und legt genau einmal erneut ab")
        self.assertEqual(nach_name["409"]["puts"], 2, nach_name["409"])
        for stufe in e["stufen"]:
            self.assertEqual(stufe["dateien"], 1, f"nichts doppelt: {stufe}")
            self.assertLessEqual(stufe["puts"], 2, stufe)
        for name in ("listenfehler", "liste-abgeschnitten"):
            self.assertEqual(nach_name[name]["status"], 400, nach_name[name])
        self.assertIn("Fehler 500", e["ui"][0]["text"], e["ui"])
        self.assertIn("Synchronisiert", e["ui"][1]["text"], e["ui"])
        self.assertGreaterEqual(e["tageMitHo"], 15, "nichts verloren")
        self.assertEqual(e["meldungen"], [], e)

    def test_github_antwortet_nie_haelt_hoechstens_die_frist(self):
        e = self._fall("haengt")
        self.assertEqual((e["speichern"], e["sync"]["status"], e["nochmal"]), (200, 400, 200), e)
        self.assertLess(e["sync"]["ms"], (FRIST_GITHUB_S + 10) * 1000, e)
        self.assertLess(e["speichernMs"], (FRIST_GITHUB_S + 10) * 1000, "Speichern wartet höchstens die Frist hinter dem hängenden Sync")

    def test_neue_version_bei_offener_eingabe_laufender_uhr_und_ohne_netz(self):
        e = self._fall("update")
        self.assertTrue(e["gefunden"], e)
        self.assertIsNotNone(e["band"], "Hinweis auf die neue Version fehlt")
        self.assertEqual((e["offen"]["blatt"], e["offen"]["notiz"], e["offen"]["gleicheSeite"]), (True, "Nachtrag offen", True), "offene Eingabe bleibt, kein Neuladen von selbst")
        self.assertIsNotNone(e["da"], "neue Version startet aus dem Gerät ohne Netz")
        self.assertEqual(e["versionB"], VERSION_B, e)
        self.assertEqual(e["tage"], ["2027-02-01"], e)
        self.assertTrue(e["laeuft"], "die laufende Uhr läuft nach dem Wechsel weiter")
        self.assertIn("zeiterfassung-" + VERSION_B, e["lager"])
        self.assertIn("fremd-lager", e["lager"], "fremde Lager bleiben")
        self.assertNotIn("zeiterfassung-20200101.0000", e["lager"], "alter Zwischenspeicher wird geräumt")

    def test_abgebrochener_download_meldet_und_zweiter_versuch_klappt(self):
        e = self._fall("update_abbruch")
        self.assertIsNotNone(e["leiste"], e)
        self.assertIn("ließ sich nicht laden", e["text"])
        self.assertTrue(e["weiter"] and e["tagNochMal"] == 200, "die App läuft in der alten Fassung weiter")
        self.assertIsNotNone(e["bereit"], e)
        self.assertEqual(e["versionB"], VERSION_B, e)
        self.assertEqual(e["tage"], ["2027-02-01", "2027-02-02"], e)

    def test_zweiter_tab_stoert_nicht_und_startet_nach_dem_ersten(self):
        e = self._fall("tabs")
        self.assertIn("anderen Fenster", e["sperre"]["text"])
        self.assertEqual(e["sperre"]["knopf"], "Neu laden")
        self.assertTrue(e["sperre"]["fokus"], e["sperre"])
        self.assertEqual(e["weiter"], [200, 200, 200], e)
        self.assertIn("anderen Fenster", e["zweiterNochGesperrt"])
        self.assertEqual(e["tage"], ["2027-02-01", "2027-02-02", "2027-02-03"], "der zweite Tab sieht alle Einträge des ersten")
        self.assertEqual((e["werk"], e["tageNachWerk"]), (200, []), e)
        self.assertEqual(e["text"], "", "nach Werkseinstellungen kein „schon offen“")


def _ergebnis_holen(fall: str) -> dict:
    """Baut die Web-App (zweimal) und spielt genau einen Fall durch (zum Untersuchen von Hand)."""
    ordner = tempfile.mkdtemp(prefix="pruef-dbg5-")
    try:
        web, web_b = _bauen_zwei(ordner)
        treiber = os.path.join(ordner, "treiber.mjs")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(_treiber())
        return _lauf_zwei(treiber, web, web_b, fall)
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(_ergebnis_holen(sys.argv[1]), indent=1, ensure_ascii=False))
    else:
        unittest.main()
