# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 4, Web-App ohne Server, in echtem Chrome (Fehlersuche 26.12.2026): Zeitzonen und Umstellungstage, zehn Jahre Daten,
Tastaturwege und der Tageswechsel bei offener App.

(zeit_*) Fremde Zeitzone (Europe/Berlin, America/New_York, Asia/Tokyo, UTC) an den Tagen 25.10.2026 und 28.03.2027, Uhr verstellt
         (Emulation.setTimezoneOverride, Date im Fenster und im Rechenkern): Heute, Kommen und Gehen, Eintrag über Mitternacht, Monatsraster.
(gross)  Zehn Jahre Tage: Antwortzeiten, Heap nach erzwungener Speicherbereinigung und Zahl der Listener und Knoten nach 100 Seitenwechseln.
(tastatur) Urlaub, Krank und Regeln nur mit der Tastatur; Escape gibt den Fokus an den Auslöser zurück.
(wechsel) Tageswechsel bei offener App auf den Seiten Woche, Jahr, Urlaub, Monat und mit offener Eingabe.
Bau, Dateiserver und Chrome-Steuerung kommen aus tests/test_gegen_starthaenger.py (wie test_gegen_dbg2_2512_webapp)."""
import concurrent.futures
import datetime
import os
import shutil
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_starthaenger import GRUND, LAGER, TREIBER, _lauf, web_bauen  # noqa: E402

ZONEN = {"zeit_berlin": "Europe/Berlin", "zeit_ny": "America/New_York", "zeit_tokio": "Asia/Tokyo", "zeit_utc": "UTC"}
FAELLE = (*ZONEN, "gross", "tastatur", "wechsel", "absturz")
ANTWORT_MAX_MS = 20000                                      # gemessen 5 bis 2000 ms; die Grenze fängt Verhalten wie 100-fache Zeit, auch unter Volllast des Rechners
ANFANG = "const FAELLE = {"
ABSTUFUNG_ALT = 'await cdp("Runtime.runIfWaitingForDebugger", {}, s).catch(() => {});'
ABSTUFUNG_NEU = 'await vorStart(s, art);\n        ' + ABSTUFUNG_ALT
HELFER = r"""
let zone = "", uhrVersatz = 0, uhrSkript = null;                  // Zeitzone der Fälle, Versatz der Uhr (ms) und das Skript, das sie in jede neue Seite bringt
const arbeiter = new Set();
const meldungen = [];                                             // Fehler und Konsolenmeldungen aus Fenster und Arbeitsfäden (nur Fehler)
lauscher.push(m => {
  if (m.method === "Runtime.exceptionThrown") meldungen.push(String(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 300));
  if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") meldungen.push(m.params.args.map(a => a.value ?? a.description ?? "").join(" ").slice(0, 300));
});                                       // Sitzungen der Arbeitsfäden (Rechenkern)
// Date mit Versatz: new Date() und Date.now() gehen um uhrVersatz vor; Date.UTC und Date.parse bleiben unberührt.
const uhrText = v => `globalThis.__off = ${v}; if (!globalThis.__RD) { globalThis.__RD = Date; globalThis.Date = class extends __RD { constructor(...a) { if (a.length) super(...a); else super(__RD.now() + __off); } static now() { return __RD.now() + __off; } }; }`;
// Vor dem Start eines Arbeitsfadens oder der Seite: Zeitzone und Uhr setzen, damit der Rechenkern dieselbe Zeit sieht wie das Fenster.
async function vorStart(s, art) {
  if (zone && art !== "service_worker") await cdp("Emulation.setTimezoneOverride", {timezoneId: zone}, s).catch(() => {});
  cdp("Runtime.enable", {}, s).catch(() => {});
  if (art === "worker") { arbeiter.add(s); await cdp("Runtime.evaluate", {expression: uhrText(uhrVersatz)}, s).catch(() => {}); }
}
// Uhrzeit (ms) zu einem Ortszeitpunkt in der Zeitzone tz, ohne Hilfspakete: zweimal um den Versatz der Zone nachgezogen.
function lokal(tz, J, M, T, h, mi) {
  const ziel = Date.UTC(J, M - 1, T, h, mi);
  const versatz = t => { const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", {timeZone: tz, hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric"}).formatToParts(t).map(x => [x.type, +x.value])); return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute) - Math.floor(t / 60000) * 60000; };
  let t = ziel; t = ziel - versatz(t); t = ziel - versatz(t);
  return t;
}
// Stellt die Zeitzone ein (Fenster und alle künftigen Arbeitsfäden).
async function zoneSetzen(tz) { zone = tz; await cdp("Emulation.setTimezoneOverride", {timezoneId: tz}, seite); }
// Stellt die Uhr so, dass jetzt der Zeitpunkt ms ist (läuft weiter); gilt in der Seite jetzt und nach jedem Neuladen, im Rechenkern jetzt und beim nächsten Start.
async function uhrStellen(ms) {
  uhrVersatz = ms - Date.now();
  if (uhrSkript) await cdp("Page.removeScriptToEvaluateOnNewDocument", {identifier: uhrSkript}, seite);
  uhrSkript = (await cdp("Page.addScriptToEvaluateOnNewDocument", {source: uhrText(uhrVersatz)}, seite)).identifier;
  await js(`globalThis.__off !== undefined && (globalThis.__off = ${uhrVersatz}, true)`);
  for (const a of arbeiter) await cdp("Runtime.evaluate", {expression: uhrText(uhrVersatz)}, a).catch(() => {});
}
// Lässt die Uhr (Fenster und Rechenkern) um ms vorgehen.
async function uhrVor(ms) {
  uhrVersatz += ms;
  await js(`globalThis.__off = ${uhrVersatz}; true`);
  for (const a of arbeiter) await cdp("Runtime.evaluate", {expression: `globalThis.__off = ${uhrVersatz}`}, a).catch(() => {});
}
// Antwort einer Anfrage an den Rechenkern: {status, body} (Text, wenn kein JSON).
const ant = (m, p, k) => js(`fetch(${JSON.stringify(p)}, {method: "${m}", ${k === undefined ? "" : `headers: {"Content-Type": "application/json"}, body: ${JSON.stringify(JSON.stringify(k))}`}}).then(async r => { const t = await r.text(); let b; try { b = JSON.parse(t); } catch { b = t; } return {status: r.status, body: b}; })`);
// Öffnet die App und wartet auf die Übersicht, sonst Fehler mit Starttext.
async function starten() {
  await oeffnen();
  if (await bis(() => js(UEBERSICHT), 60000) === null) throw new Error("Die App startet nicht: " + await js(STARTTEXT) + " | " + JSON.stringify(meldungen.slice(0, 5)));
}
// Wartet, bis die Seite zum Wert der Adresse gezeichnet ist (kein Ladekreis, Adresse = zuletzt gezeigt); Rückgabe ms oder null.
const seiteDa = frist => bis(() => js(`zeigen.letzte === location.hash && !document.querySelector("#inhalt .lade") && !document.querySelector("#inhalt .fehler")`), frist);
// Geht zur Adresse hash und wartet auf die Seite.
async function gehZu(hash) { await js(`location.hash = ${JSON.stringify(hash)}; true`); await warte(50); return seiteDa(30000); }
const pad2 = n => String(n).padStart(2, "0");
const isoTag = (J, M, T) => `${J}-${pad2(M)}-${pad2(T)}`;
// Alle Tage des Monats als ISO-Daten, ohne Date (Zeitzone).
const monatsTage = (J, M) => { const n = new Date(Date.UTC(J, M, 0)).getUTCDate(); return Array.from({length: n}, (_, i) => isoTag(J, M, i + 1)); };
const naechster = (J, M, T) => { const d = new Date(Date.UTC(J, M - 1, T + 1)); return isoTag(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate()); };
"""

GROSS = r"""
// Alle Werktage von 2017-01-02 bis 2026-12-24 (zehn Jahre) als Tage für POST api/tage: Mo bis Do Homeoffice, Fr Büro, am Ersten eine Anmerkung.
function zehnJahre() {
  const tage = [];
  for (let t = Date.UTC(2017, 0, 2); t <= Date.UTC(2026, 11, 24); t += 864e5) {
    const d = new Date(t), wt = d.getUTCDay();
    if (wt === 0 || wt === 6) continue;
    tage.push({datum: d.toISOString().slice(0, 10), ho: wt === 5 ? "" : "08:00", dst: wt === 5 ? "08:00" : "", art: "", notiz: d.getUTCDate() === 1 ? "Projekt Alpha" : ""});
  }
  return tage;
}
// Zeit einer Anfrage (ms) und Größe der Antwort.
async function zeitAnfrage(m, p) {
  const t0 = Date.now(), a = await js(`fetch(${JSON.stringify(p)}, {method: "${m}"}).then(async r => ({status: r.status, n: (await r.text()).length}))`);
  return {...a, ms: Date.now() - t0};
}
// Zählwerte nach erzwungener Speicherbereinigung: Heap des Fensters (Bytes), Knoten, Listener, Dokumente; Heap des Rechenkerns (JS-Heap des Arbeitsfadens).
async function zaehlenEinmal() {
  await cdp("HeapProfiler.collectGarbage", {}, seite);
  await warte(300);
  await cdp("HeapProfiler.collectGarbage", {}, seite);
  const heap = (await cdp("Runtime.getHeapUsage", {}, seite)).usedSize, z = await cdp("Memory.getDOMCounters", {}, seite);
  let kern = null;
  const a = [...arbeiter].at(-1);
  if (a) { await cdp("HeapProfiler.collectGarbage", {}, a).catch(() => {}); kern = (await cdp("Runtime.getHeapUsage", {}, a).catch(() => ({}))).usedSize ?? null; }
  return {heap, kern, knoten: z.nodes, listener: z.jsEventListeners, dokumente: z.documents};
}
// Zählt, bis zwei Messungen hintereinander dieselbe Knoten- und Listenerzahl nennen (die Seite zeichnet unter Last noch nach), höchstens sechsmal.
async function zaehlen() {
  let m = await zaehlenEinmal();
  for (let i = 0; i < 6; i++) {
    await warte(700);
    const n = await zaehlenEinmal(), gleich = n.knoten === m.knoten && n.listener === m.listener;
    m = n;
    if (gleich) break;
  }
  return m;
}
const MESSSEITE = "#/export";                                   // ruhige Seite, deren Knotenzahl vor und nach den Wechseln vergleichbar ist
const WECHSEL_SEITEN = ["#/start", "#/tag/2026-12-24", "#/woche/2026/52", "#/monat/2026/12", "#/jahr/2026", "#/urlaub/2026", "#/suche", "#/export"];
async function grossFall() {
  const r = {};
  await starten();
  const tage = zehnJahre();
  r.tage = tage.length;
  r.import = [];
  const t0 = Date.now();
  for (let i = 0; i < tage.length; i += 400) r.import.push((await ant("POST", "api/tage", {tage: tage.slice(i, i + 400)})).status);
  r.importMs = Date.now() - t0;
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000);
  r.monat = await zeitAnfrage("GET", "api/monat/2026/12");
  r.jahr = await zeitAnfrage("GET", "api/jahr/2026");
  r.suche = await zeitAnfrage("GET", "api/suche?text=Alpha&von=2017-01-01&bis=2026-12-31");
  r.export = await zeitAnfrage("GET", "api/export.json");
  r.jahre = [];
  for (let j = 2017; j <= 2026; j += 3) r.jahre.push((await zeitAnfrage("GET", `api/jahr/${j}`)).ms);
  r.seiten = {};
  for (const h of WECHSEL_SEITEN) { const t = Date.now(); const ok = await gehZu(h); r.seiten[h] = ok === null ? null : Date.now() - t; }
  await gehZu(MESSSEITE); await warte(1500);
  r.vorher = await zaehlen();
  r.hinweis = [];
  for (let i = 0; i < 100; i++) {
    const h = WECHSEL_SEITEN[i % WECHSEL_SEITEN.length];
    if (await gehZu(h) === null) { r.hinweis.push("Seite " + h + " beim Wechsel " + i + " nicht gezeichnet"); break; }
  }
  r.wechselMs = Date.now() - t0;
  await gehZu(MESSSEITE); await warte(1500);
  r.nachher = await zaehlen();
  for (let i = 0; i < 100; i++) if (await gehZu(WECHSEL_SEITEN[i % WECHSEL_SEITEN.length]) === null) { r.hinweis.push("zweite Runde: Seite nicht gezeichnet bei " + i); break; }
  await gehZu(MESSSEITE); await warte(1500);
  r.nachher2 = await zaehlen();                                    // Wachstum der zweiten hundert Wechsel: stetig = Leck, einmalig (Zwischenspeicher) = nicht
  r.sucheSeite = await js(`(async () => { location.hash = "#/suche"; await new Promise(ok => setTimeout(ok, 500)); $("#s-text").value = "Alpha"; const t = performance.now(); sucheStarten(); while (!$("#s-zahl")) { if (performance.now() - t > 20000) return null; await new Promise(ok => setTimeout(ok, 50)); } return Math.round(performance.now() - t); })()`);
  r.meldungen = meldungen.slice(0, 5);
  return r;
}
"""
WECHSEL = r"""
// Zustand der Zeit-Seiten nach dem Tageswechsel: Adresse, gewählter Tag, Jahr, Monat, Titel und Anfang des Inhalts.
const wechselStand = () => js(`({hash: location.hash, heute: zeitHeuteIso(), zeitDatum, jahr, monat, titel: $("#titel").textContent, text: $("#inhalt").innerText.slice(0, 160), neuerStand: !!$("#inhalt .neuer-stand")})`);
// Öffnet die Seite hash am Tag [J, M, T] (ab Werk 31.12.2026) um 23:58 (Berlin), lässt die Uhr über Mitternacht gehen und liest den Zustand vorher und nachher.
async function wechselFall(hash, vorbereiten, [J, M, T] = [2026, 12, 31]) {
  const tz = "Europe/Berlin", r = {hash}, neu = naechster(J, M, T);
  await zoneSetzen(tz);
  await uhrStellen(lokal(tz, J, M, T, 23, 58));
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000);
  await gehZu(hash);
  if (vorbereiten) r.vorbereitet = await vorbereiten();
  r.vorher = await wechselStand();
  await uhrVor(3 * 60000);
  r.gewechselt = await bis(async () => await js("zeitHeuteIso()") === neu, 8000);
  await warte(1200);
  r.nachher = await wechselStand();
  r.meldungen = meldungen.slice(0, 5);
  return r;
}
async function wechselFaelle() {
  const r = {seiten: []};
  for (const h of ["#/start", "#/tag", "#/woche", "#/monat", "#/jahr", "#/urlaub", "#/krank", "#/suche"]) r.seiten.push(await wechselFall(h));
  r.woche = await wechselFall("#/woche", null, [2026, 12, 27]);                     // Sonntag auf Montag: neue Kalenderwoche
  r.monat = await wechselFall("#/monat", null, [2026, 11, 30]);                      // Monatswechsel ohne Jahreswechsel
  r.schalt = await wechselFall("#/monat", null, [2028, 2, 28]);                      // Schaltjahr: der 29.02. folgt
  // mit offener Eingabe: Text im Suchfeld bleibt, danach zeigt der Monat den neuen
  r.eingabe = await wechselFall("#/suche", async () => { await js(`$("#s-text").focus(); $("#s-text").value = "Probe"; $("#s-text").dispatchEvent(new Event("input", {bubbles: true})); true`); return true; });
  r.eingabe.feld = await js(`$("#s-text")?.value ?? null`);
  r.eingabe.danach = await gehZu("#/monat") !== null && await js(`({jahr, monat, text: $("#inhalt").innerText.slice(0, 60), titel: $("#titel").textContent})`);
  return r;
}
"""
TASTATUR = r"""
// Tasten für Input.dispatchKeyEvent: key, code, Tastencode und das Zeichen, das sie tippt.
const TASTEN = {Tab: {key: "Tab", code: "Tab", vk: 9}, Enter: {key: "Enter", code: "Enter", vk: 13, text: "\r"}, Escape: {key: "Escape", code: "Escape", vk: 27},
  Space: {key: " ", code: "Space", vk: 32, text: " "}, ArrowRight: {key: "ArrowRight", code: "ArrowRight", vk: 39}, ArrowLeft: {key: "ArrowLeft", code: "ArrowLeft", vk: 37},
  ArrowDown: {key: "ArrowDown", code: "ArrowDown", vk: 40}, ArrowUp: {key: "ArrowUp", code: "ArrowUp", vk: 38}};
// Drückt eine Taste (shift: mit Umschalt) im Fenster und lässt sie los; wartet kurz, damit die Seite reagiert.
async function taste(name, shift = false) {
  const t = TASTEN[name], g = {modifiers: shift ? 8 : 0, key: t.key, code: t.code, windowsVirtualKeyCode: t.vk};
  await cdp("Input.dispatchKeyEvent", {type: t.text ? "keyDown" : "rawKeyDown", ...g, ...(t.text ? {text: t.text} : {})}, seite);
  await cdp("Input.dispatchKeyEvent", {type: "keyUp", ...g}, seite);
  await warte(120);
}
// Tippt Text ins fokussierte Feld (wie die Tastatur).
const tippen = text => cdp("Input.insertText", {text}, seite);
// Beschreibt das fokussierte Element: Name für Screenreader (aria-label, sonst Beschriftung, sonst Text), Tag, Id, Lage im Blatt.
const FOKUS = `(() => { const e = document.activeElement; if (!e || e === document.body) return null;
  const bez = e.labels?.[0]?.textContent || (e.getAttribute("aria-labelledby") && document.getElementById(e.getAttribute("aria-labelledby"))?.textContent) || "";
  return {tag: e.tagName, id: e.id, name: (e.getAttribute("aria-label") || bez || e.innerText || e.value || e.title || "").trim().replace(/\\s+/g, " ").slice(0, 60), blatt: !!e.closest("#blatt"), klasse: String(e.className).slice(0, 30)}; })()`;
const fokus = () => js(FOKUS);
// Name des Elements für Screenreader: aria-label, sonst sein Text.
const NAME_VON = `(e => (e.getAttribute("aria-label") || e.textContent).trim().replace(/\\s+/g, " "))`;
// Tab bis zu dem Element, das mit name heißt (Anfang des Namens genügt).
const tabZu = (name, max) => tabBis(`${NAME_VON}(e).startsWith(${JSON.stringify(name)})`, max);
// Drückt Tab (höchstens max mal), bis das fokussierte Element die Bedingung bed (Ausdruck über e) erfüllt; Rückgabe: Schritte und der Weg, null ohne Treffer.
async function tabBis(bed, max = 60) {
  const weg = [];
  for (let i = 1; i <= max; i++) {
    await taste("Tab");
    if (await js(`(e => !!e && (${bed}))(document.activeElement)`)) return {schritte: i, weg};
    weg.push(await fokus());
  }
  return {schritte: null, weg};
}
"""
TASTATUR_FALL = r"""
// Namen aller bedienbaren Elemente ohne Namen im Barrierebaum (Rolle und Kennung), nur im Teil des Dokuments, den sel umfasst.
async function namenlose(sel) {
  await cdp("Accessibility.enable", {}, seite);
  const doc = await cdp("DOM.getDocument", {depth: 0}, seite).catch(() => null);
  const {nodes} = await cdp("Accessibility.getFullAXTree", {}, seite);
  const rollen = ["button", "textbox", "combobox", "checkbox", "radio", "link", "spinbutton", "tab", "switch", "searchbox", "slider"];
  const leer = nodes.filter(n => !n.ignored && rollen.includes(n.role?.value) && !(n.name?.value || "").trim());
  const ids = [];
  for (const n of leer) {
    try { const k = (await cdp("DOM.describeNode", {backendNodeId: n.backendDOMNodeId}, seite)).node; ids.push(`${k.nodeName.toLowerCase()}#${(k.attributes || []).join("=").slice(0, 60)}`); }
    catch { ids.push("?" + n.role.value); }                        // nicht beschreibbar zählt trotzdem: leer heißt dann wirklich keiner ohne Namen
  }
  return ids;
}
// Wählt mit der Tastatur Tage im Planungsblatt: zum Raster, zwei Pfeile, Enter (erster Tag), ein Pfeil, Enter (letzter Tag), „Eintragen“, Enter.
async function planenPerTastatur(r, vor) {
  r[vor + "Raster"] = await tabBis(`e.closest(".plan-raster")`);
  await taste("ArrowRight"); await taste("ArrowRight"); await taste("Enter");
  await taste("ArrowRight"); await taste("Enter");
  r[vor + "Wahl"] = await js(`$("#pl-wahl")?.textContent`);
  r[vor + "Ok"] = (await tabBis(`e.id === "pl-ok"`)).schritte;
  r[vor + "Namenlos"] = await namenlose("#blatt");
  await taste("Enter"); await warte(1500);
  r[vor + "FokusDanach"] = await fokus(); r[vor + "BlattZu"] = !(await js("blattOffen()"));
  r[vor + "Tiefe"] = await js(`document.activeElement?.outerHTML.slice(0, 160)`);
}
async function tastaturFall() {
  const r = {};
  await uhrStellen(lokal("Europe/Berlin", 2026, 12, 26, 12, 0));               // feste Uhr: das Raster beginnt bei heute, sonst wandern die gewählten Tage mit dem Kalender
  await starten(); await cdp("Emulation.setFocusEmulationEnabled", {enabled: true}, seite);
  // Urlaub planen, löschen (erst Esc, dann ja)
  await gehZu("#/urlaub/2027"); await bis(() => js(`!!document.querySelector("#inhalt .pl-neu")`), 30000);   // erst tabben, wenn die Seite fertig steht (unter Last zeichnet sie nach)
  r.urlaubKnopf = (await tabZu("Urlaub planen")).schritte;
  await taste("Enter"); await warte(800);
  r.urlaubBlattFokus = await fokus();
  await planenPerTastatur(r, "urlaub");
  r.urlaubPlanung = (await ant("GET", "api/planung")).body.zeitraeume.length;
  r.loeschenKnopf = (await tabZu("Zeitraum löschen")).schritte;
  await taste("Enter"); await warte(600);
  r.frageFokus = await fokus();
  await taste("Escape"); await warte(500);
  r.nachEsc = await fokus(); r.nachEscPlanung = (await ant("GET", "api/planung")).body.zeitraeume.length;
  await taste("Enter"); await warte(500);
  r.frageTasten = [];
  await taste("Tab", true); r.frageTasten.push((await fokus())?.name);          // Umschalt+Tab vom sicheren Knopf zum Löschen
  await taste("Enter"); await warte(1500);
  r.loeschenFokusDanach = await fokus(); r.loeschenPlanung = (await ant("GET", "api/planung")).body.zeitraeume.length;
  // Urlaub ändern heißt löschen und neu planen: danach wieder planen, nur mit der Tastatur
  r.neuKnopf = (await tabZu("Urlaub planen")).schritte;
  await taste("Enter"); await warte(800);
  await planenPerTastatur(r, "urlaub2");
  r.urlaub2Planung = (await ant("GET", "api/planung")).body.zeitraeume.length;
  await tabZu("Zeitraum löschen"); await taste("Enter"); await warte(600);              // wieder frei räumen: Krank soll dieselben Tage belegen können
  await taste("Tab", true); await taste("Enter"); await warte(1500);
  r.urlaub2Weg = (await ant("GET", "api/planung")).body.zeitraeume.length;
  // Krank eintragen
  await gehZu("#/krank/2027"); await bis(() => js(`!!document.querySelector("#inhalt .kr-neu")`), 30000);
  r.krankKnopf = (await tabZu("Krank eintragen")).schritte;
  await taste("Enter"); await warte(800);
  await planenPerTastatur(r, "krank");
  r.krankTage = (await ant("GET", "api/krank/2026")).body;
  // Regeln ändern und speichern
  await gehZu("#/einstellungen/arbeitszeit"); await bis(() => js(`!!document.querySelector("#r-ws, #inhalt .regeln-leiste")`), 30000);
  r.regelAuf = (await tabZu("Arbeitszeit")).schritte;                           // der Abschnitt ist zugeklappt: mit Enter öffnen
  await taste("Enter"); await warte(500);
  const regelWeg = await tabBis(`e.id === "r-ws"`, 120);
  r.regelFeld = regelWeg.schritte;
  const vorher = await js(`$("#r-ws").value`);
  await taste("ArrowUp");
  r.regelWert = [vorher, await js(`$("#r-ws").value`)];
  r.regelNamenlos = await namenlose("#inhalt");
  r.regelSpeichern = (await tabBis(`/^(Regeln )?speichern/i.test(${NAME_VON}(e)) && !e.id`, 200)).schritte;
  r.regelKnopf = await fokus();
  await taste("Enter"); await warte(1500);
  r.regelFokusDanach = await fokus();
  r.regelKonfig = (await ant("GET", "api/konfig")).body?.werte?.wochenstunden;
  // Escape schließt ein Blatt ohne Eingabe, der Fokus geht an den Auslöser zurück
  await gehZu("#/start");
  r.stempelKnopf = (await tabBis(`e.id === "fab"`, 80)).schritte;
  await taste("Enter"); await warte(700);
  r.stempelBlatt = await js("blattOffen()");
  await taste("Escape"); await warte(500);
  r.stempelNachEsc = await fokus(); r.stempelBlattZu = !(await js("blattOffen()"));
  // Stempeluhr nur mit der Tastatur: Kommen über den Knopf im Blatt, das Band der laufenden Uhr lesen, Gehen mit der mittleren Taste
  await taste("Enter"); await warte(700);
  r.kommenKnopf = (await tabBis(`e.id === "k-ho"`, 40)).schritte;
  await taste("Enter"); await warte(1500);
  r.laeuftNachKommen = (await ant("GET", "api/stempel")).body.laeuft;
  r.band = await js(`document.querySelector("#stempel-banner")?.innerText.trim().replace(/\\s+/g, " ")`);
  r.gehenKnopf = (await tabBis(`e.id === "fab"`, 80)).schritte;                        // auf dem Live-Stand ist das Band verborgen: die mittlere Taste ist der Weg
  await taste("Enter"); await warte(1500);                                            // mit einem Ort bucht die Taste Gehen sofort
  r.laeuftNachGehen = (await ant("GET", "api/stempel")).body.laeuft;
  r.bandNachGehen = await js(`!!document.querySelector("#stempel-banner")`);
  r.stempelFokusDanach = await fokus();
  r.meldungen = meldungen.slice(0, 5);
  return r;
}
"""
ABSTURZ = r"""
// Zweiter Absturz des Rechenkerns binnen 30 s: Meldung mit Knopf. Danach Tab und Umschalt+Tab: Bleibt der Fokus auf der Meldung oder erreicht er die verdeckte Seite?
async function absturzFokus() {
  const r = {};
  await starten(); await cdp("Emulation.setFocusEmulationEnabled", {enabled: true}, seite);
  const abstuerzen = () => cdp("Runtime.evaluate", {expression: `setTimeout(() => { throw new Error("pruef-absturz"); }, 0)`}, [...arbeiter].at(-1));
  await abstuerzen();
  r.neuGeladen = await bis(() => js(UEBERSICHT), 60000) !== null;
  await cdp("Emulation.setFocusEmulationEnabled", {enabled: true}, seite);
  await warte(1000);
  await abstuerzen();
  r.meldung = await bis(() => js(NEU_LADEN_KNOPF), 20000) !== null;
  const imStart = () => js(`(e => ({in: !!e?.closest("#start"), name: e && e !== document.body ? (e.getAttribute("aria-label") || e.textContent || e.tagName).trim().slice(0, 30) : null}))(document.activeElement)`);
  r.anfang = await imStart();
  r.tasten = [];
  for (const [name, shift] of [["Tab", true], ["Tab", false], ["Tab", false], ["Tab", false]]) { await taste(name, shift); r.tasten.push(await imStart()); }
  return r;
}
"""
NEUE_FAELLE = ANFANG + r"""
  zeit_berlin: () => zeitFall("Europe/Berlin"),
  zeit_ny: () => zeitFall("America/New_York"),
  zeit_tokio: () => zeitFall("Asia/Tokyo"),
  zeit_utc: () => zeitFall("UTC"),
  gross: () => grossFall(),
  tastatur: () => tastaturFall(),
  wechsel: () => wechselFaelle(),
  absturz: () => absturzFokus(),
"""
# Ein Tag der Zeitzonen-Fälle: Uhr auf 01:30 Ortszeit, App öffnen, Kommen, 90 Minuten später Gehen, Eintrag über Mitternacht, Monatsraster.
ZEIT_TAG = r"""
async function zeitTag(tz, J, M, T) {
  const r = {datum: isoTag(J, M, T), tz};
  await zoneSetzen(tz);
  await uhrStellen(lokal(tz, J, M, T, 1, 30));
  await starten();
  r.seiteHeute = await js("zeitHeuteIso()");
  r.seiteUhr = await js("jetztZeit()");
  const erwartet = await js(`new Date(Date.UTC(${J}, ${M - 1}, ${T})).toLocaleDateString("de-DE", {weekday: "long", day: "numeric", month: "long", timeZone: "UTC"})`);
  const startText = await js(`document.querySelector("#inhalt").innerText`);
  r.startZeigtHeute = startText.replace(/\u00a0/g, " ").includes(erwartet.replace(/\u00a0/g, " "));       // geschütztes Leerzeichen zwischen Tag und Monat   // Kopf der Startseite nennt den Tag der Ortszeit
  r.kernHeute = (await ant("GET", "api/heute")).body;
  r.regel = (await ant("PUT", "api/konfig", {modus: "ab_heute", werte: {stempel_mitternacht: true}})).status;   // Eintrag über Mitternacht erlauben
  r.kommen = await ant("POST", "api/stempel", {aktion: "start", art: "ho", beginn: await js("jetztZeit()")});
  await uhrVor(90 * 60000);
  r.gehenZeit = await js("jetztZeit()");
  r.gehen = await ant("POST", "api/stempel", {aktion: "stop", art: "ho", ende: r.gehenZeit, pause: null, freigabe: false});
  r.tag = ((await ant("GET", `api/monat/${J}/${M}`)).body.tage || []).find(t => t.datum === r.datum) || null;
  // Innerhalb der Regelarbeitszeit (06:00 bis 20:00, sonst Kappzeit): Kommen 09:30, 90 Minuten später Gehen zählt 01:30
  await uhrStellen(lokal(tz, J, M, T, 9, 30));
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000);
  r.kommenTags = await ant("POST", "api/stempel", {aktion: "start", art: "ho", beginn: await js("jetztZeit()")});
  await uhrVor(90 * 60000);
  r.gehenTags = (await ant("POST", "api/stempel", {aktion: "stop", art: "ho", ende: await js("jetztZeit()"), pause: null, freigabe: false}));
  // Eintrag über Mitternacht: Kommen 23:30, zwei Stunden später Gehen
  await uhrStellen(lokal(tz, J, M, T, 23, 30));
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000);
  r.kommen2 = await ant("POST", "api/stempel", {aktion: "start", art: "dst", beginn: await js("jetztZeit()")});
  await uhrVor(120 * 60000);
  r.tagWechsel = await bis(async () => await js("zeitHeuteIso()") === naechster(J, M, T), 8000);
  r.seiteHeute2 = await js("zeitHeuteIso()");
  r.gehen2 = await ant("POST", "api/stempel", {aktion: "stop", art: "dst", ende: await js("jetztZeit()"), pause: null, freigabe: false});
  r.status2 = (await ant("GET", "api/stempel")).body;
  const m2 = (await ant("GET", `api/monat/${J}/${M}`)).body;
  r.tage2 = (m2.tage || []).filter(t => [r.datum, naechster(J, M, T)].includes(t.datum)).map(t => ({datum: t.datum, ho: t.ho, dst: t.dst, kommen: t.kommen, gehen: t.gehen, eintraege: t.eintraege}));
  // Monatsraster: jeder Tag genau einmal, in Reihenfolge
  r.raster = [];
  for (const [j, m] of [[J, M], [M === 12 ? J + 1 : J, M === 12 ? 1 : M + 1]]) {
    await gehZu(`#/monat/${j}/${m}`);
    const zellen = await js(`[...document.querySelectorAll("#inhalt .kz[data-d]")].map(z => z.dataset.d)`);
    r.raster.push({monat: `${j}-${pad2(m)}`, ok: JSON.stringify(zellen) === JSON.stringify(monatsTage(j, m)), n: zellen && zellen.length});
  }
  return r;
}
async function zeitFall(tz) {
  const tage = [];
  const eigene = tz === "America/New_York" ? [[2026, 11, 1], [2027, 3, 14]] : [];                 // Umstellungstage der Zone selbst
  for (const [J, M, T] of [[2026, 10, 25], [2027, 3, 28], ...eigene]) tage.push(await zeitTag(tz, J, M, T));
  return {tage};
}
"""


def _treiber() -> str:
    """Der Treiber aus test_gegen_starthaenger mit Zeitzone und Uhr vor dem Start der Fäden und den Fällen dieser Datei."""
    if ANFANG not in TREIBER or ABSTUFUNG_ALT not in TREIBER:
        raise AssertionError("Treiber umgebaut: Anfang der Fälle oder Start der Fäden fehlt")
    return TREIBER.replace(ABSTUFUNG_ALT, ABSTUFUNG_NEU, 1).replace(ANFANG, HELFER + ZEIT_TAG + GROSS + WECHSEL + TASTATUR + TASTATUR_FALL + ABSTURZ + NEUE_FAELLE, 1)


@unittest.skipIf(GRUND, GRUND)
class WebAppImBrowser(unittest.TestCase):
    """Zeitzonen, große Bestände, Tastatur und Tageswechsel der Web-App ohne Server in Chrome."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App einmal und spielt alle Fälle parallel durch."""
        ordner = tempfile.mkdtemp(prefix="pruef-dbg4-")
        try:
            web, treiber = os.path.join(ordner, "web"), os.path.join(ordner, "treiber.mjs")
            web_bauen.bauen(web, LAGER)
            with open(treiber, "w", encoding="utf-8") as f:
                f.write(_treiber())
            with concurrent.futures.ThreadPoolExecutor(len(FAELLE)) as pool:
                cls.ergebnis = dict(zip(FAELLE, pool.map(lambda fall: _lauf(treiber, web, fall), FAELLE)))
        finally:
            shutil.rmtree(ordner, ignore_errors=True)

    def _fall(self, name: str) -> dict:
        """Ergebnis des Falls; rot, wenn der Treiber selbst scheiterte."""
        e = self.ergebnis[name]
        self.assertNotIn("fehler", e, e)
        return e

    def test_zeitzonen_und_umstellungstage(self):
        """Heute, Kommen und Gehen, Eintrag über Mitternacht und Monatsraster stimmen in jeder Zone an beiden Umstellungstagen."""
        for fall in ZONEN:
            for t in self._fall(fall)["tage"]:
                with self.subTest(fall=fall, tag=t["datum"]):
                    self.assertEqual(t["seiteHeute"], t["datum"])
                    self.assertEqual(t["kernHeute"]["datum"], t["datum"])           # Fenster und Rechenkern sehen denselben Tag
                    self.assertTrue(t["startZeigtHeute"], t["datum"])
                    self.assertEqual((t["kommen"]["status"], t["gehen"]["status"], t["gehenTags"]["status"], t["gehen2"]["status"]), (200,) * 4, t)
                    if t["datum"] < "2026-11-26":                                   # davor keine Kappzeit: 01:30 bis 90 echte Minuten später zählt 90
                        self.assertEqual(t["gehen"]["body"]["gebucht_min"], 90, t["gehen"])
                    self.assertEqual(t["gehenTags"]["body"]["gebucht"], "01:30", t["gehenTags"])
                    self.assertIsNotNone(t["tagWechsel"], "Tageswechsel bei laufender Uhr nicht erkannt")
                    self.assertEqual(t["seiteHeute2"], naechster_tag(t["datum"]))
                    self.assertEqual([r["ok"] for r in t["raster"]], [True, True], t["raster"])

    def test_zehn_jahre_daten_bleiben_flott_und_ohne_leck(self):
        """2604 Tage: Antworten in Sekunden, die zweiten hundert Seitenwechsel lassen Heap, Knoten und Listener nicht mehr wachsen."""
        e = self._fall("gross")
        self.assertEqual(e["import"], [200] * 7, e)
        for name in ("monat", "jahr", "suche", "export"):
            self.assertEqual(e[name]["status"], 200, e[name])
            self.assertLess(e[name]["ms"], ANTWORT_MAX_MS, e[name])
        self.assertTrue(all(ms is not None and ms < ANTWORT_MAX_MS for ms in e["seiten"].values()), e["seiten"])
        self.assertEqual(e["hinweis"], [], e)
        self.assertLess(e["nachher"]["heap"] - e["vorher"]["heap"], 2 * 2**20, e)
        self.assertLess(e["nachher2"]["heap"] - e["nachher"]["heap"], 2**20, e)        # stetiges Wachstum wäre ein Leck
        self.assertLessEqual(e["nachher2"]["listener"] - e["nachher"]["listener"], 2, e)       # die ersten hundert füllen Zwischenspeicher, die zweiten nichts mehr
        self.assertLessEqual(e["nachher2"]["knoten"] - e["nachher"]["knoten"], 20, e)
        self.assertEqual(e["meldungen"], [], e)

    def test_tastatur_urlaub_krank_regeln(self):
        """Urlaub planen und löschen, Krank eintragen und Regeln speichern gehen nur mit der Tastatur; Namen stehen im Barrierebaum."""
        e = self._fall("tastatur")
        self.assertEqual((e["urlaubWahl"], e["krankWahl"]), ("28.12.2026\xa0bis\xa029.12.2026",) * 2, e)
        self.assertEqual((e["urlaubPlanung"], e["loeschenPlanung"], e["nachEscPlanung"]), (1, 0, 1), e)
        self.assertEqual(e["krankTage"]["kranktage"], 2, e)
        self.assertEqual((e["urlaub2Wahl"], e["urlaub2Planung"], e["urlaub2Weg"], e["urlaub2BlattZu"]), ("28.12.2026\xa0bis\xa029.12.2026", 1, 0, True), e)     # „ändern“: löschen, neu planen
        self.assertEqual((e["laeuftNachKommen"], e["laeuftNachGehen"], e["bandNachGehen"]), (True, False, False), e)               # Stempeluhr nur per Tastatur
        self.assertIn("HO seit", e["band"], e)
        self.assertIsNotNone(e["gehenKnopf"], e)
        self.assertIsNotNone(e["stempelFokusDanach"], "Fokus nach Gehen verloren")
        self.assertEqual(e["urlaub2Namenlos"], [], e)
        self.assertEqual(e["regelWert"], ["40", "40.5"], e)
        self.assertEqual(e["regelKonfig"], 40.5, e)
        self.assertEqual((e["urlaubNamenlos"], e["krankNamenlos"], e["regelNamenlos"]), ([], [], []), e)
        self.assertTrue(e["urlaubBlattZu"] and e["krankBlattZu"], e)
        self.assertEqual(e["frageFokus"]["name"], "Abbrechen", e)           # die Rückfrage beginnt auf dem sicheren Knopf
        self.assertEqual(e["nachEsc"]["name"], "Zeitraum löschen", e)       # Escape: Fokus am Auslöser
        self.assertEqual(e["stempelNachEsc"]["name"], "Kommen buchen", e)
        self.assertTrue(e["stempelBlatt"] and e["stempelBlattZu"], e)

    def test_nach_dem_speichern_bleibt_der_fokus_auf_der_seite(self):
        """Nach Eintragen, Löschen und Speichern zeichnet die Seite neu: Der Fokus darf nicht auf den Seitenkörper fallen (Tab finge oben an)."""
        e = self._fall("tastatur")
        for schluessel in ("urlaubFokusDanach", "loeschenFokusDanach", "krankFokusDanach", "regelFokusDanach"):
            self.assertIsNotNone(e[schluessel], f"{schluessel}: Fokus verloren")
        self.assertEqual(e["urlaubFokusDanach"]["name"], "Urlaub planen", e)
        self.assertEqual(e["krankFokusDanach"]["name"], "Krank eintragen", e)
        self.assertEqual(e["regelFokusDanach"]["id"], "titel", e)            # die Leiste „Regeln speichern“ ist danach verborgen: Fokus an die Überschrift

    def test_absturzmeldung_sperrt_die_seite_dahinter(self):
        """Hinter der Absturzmeldung liegt die Seite: Tab und Umschalt+Tab dürfen sie nie erreichen (Enter bediente sonst „Abwesenheit“ unter der Meldung)."""
        e = self._fall("absturz")
        self.assertTrue(e["neuGeladen"] and e["meldung"], e)
        self.assertTrue(e["anfang"]["in"], e)
        for taste in e["tasten"]:
            self.assertTrue(taste["in"] or taste["name"] is None, f"Fokus auf der verdeckten Seite: {taste}")   # null: der Fokus hat das Dokument verlassen

    def test_tageswechsel_bei_offener_app(self):
        """Über Mitternacht rücken Tag, Woche, Monat und Jahr auf allen Zeit-Seiten mit; eine offene Eingabe bleibt."""
        e = self._fall("wechsel")
        titel = {"#/tag": "Fr 01.01.2027", "#/woche": "KW 53", "#/monat": "Januar 2027", "#/jahr": "Jahr 2027", "#/urlaub": "Erholungsurlaub 2027",
                 "#/krank": "Kranktage 2027"}
        for s in e["seiten"]:
            with self.subTest(seite=s["hash"]):
                self.assertIsNotNone(s["gewechselt"], s)
                self.assertEqual((s["nachher"]["hash"], s["nachher"]["zeitDatum"], s["nachher"]["jahr"], s["nachher"]["monat"]), (s["hash"], "2027-01-01", 2027, 1), s)
                if s["hash"] in titel:
                    self.assertIn(titel[s["hash"]], s["nachher"]["text"], s)
                self.assertEqual(s["meldungen"], [], s)
        self.assertIn("KW 53", e["woche"]["nachher"]["text"])
        self.assertEqual(e["woche"]["nachher"]["zeitDatum"], "2026-12-28")
        self.assertIn("Dezember 2026", e["monat"]["nachher"]["text"])
        self.assertEqual(e["schalt"]["nachher"]["zeitDatum"], "2028-02-29")
        self.assertIn("Februar 2028", e["schalt"]["nachher"]["text"])
        self.assertEqual(e["eingabe"]["feld"], "Probe", e["eingabe"])
        self.assertIn("Januar 2027", e["eingabe"]["danach"]["text"], e["eingabe"])


def naechster_tag(iso: str) -> str:
    """Der Tag nach dem ISO-Datum iso."""
    return (datetime.date.fromisoformat(iso) + datetime.timedelta(days=1)).isoformat()


def _ergebnis_holen(fall: str) -> dict:
    """Baut die Web-App und spielt genau einen Fall durch (zum Untersuchen von Hand)."""
    ordner = tempfile.mkdtemp(prefix="pruef-dbg4-")
    try:
        web, treiber = os.path.join(ordner, "web"), os.path.join(ordner, "treiber.mjs")
        web_bauen.bauen(web, LAGER)
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(_treiber())
        return _lauf(treiber, web, fall)
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        import json
        print(json.dumps(_ergebnis_holen(sys.argv[1]), indent=1, ensure_ascii=False))
    else:
        unittest.main()
