# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 6, Web-App ohne Server, in echtem Chrome (Fehlersuche 26.12.2026, nur erfundene Daten, nur lokale Attrappen).

(einrichtung_375, einrichtung_1280) Erster Start einer neuen Person: vor und zurück, Seite mittendrin neu laden, Vorlage, Fertig, Rundgang, erste Buchung bis zur ersten Woche.
(ueberspringen) Einrichtung überspringen (auch nach Neuladen mitten drin): kommt nie wieder, die Regeln der Voreinstellung gelten.
(demo) Demo an und aus: danach keine Demo-Tage in den eigenen Daten.
(umzug) Sicherung aus der Server-/Desktop-Fassung (.db, plain und verschlüsselt .zsich) in der Web-App wiederherstellen und die Sicherung der Web-App zurück: gleiche Summen, Regeln, Urlaub, Papierkorb; falsches Passwort, leere und abgeschnittene Datei.
(lang) 200 Schritte (Stempeln, Bearbeiten, Rückgängig, Seitenwechsel) ohne Neuladen, danach neu laden: Daten gleich, keine Konsolenfehler.
(koppeln) drei Teilnehmer über die GitHub-Attrappe: Konflikt, Gerät entfernen, Trennen und neu koppeln, abgelaufenes Token, Repo voll (422, 507).
(update_erste) fehlgeschlagenes Update in der ersten Sitzung zeigt die Leiste.
Bau, Dateiserver und Chrome-Steuerung kommen aus tests/test_gegen_starthaenger.py und test_gegen_dbg5_2612_webapp.py."""
import base64
import concurrent.futures
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import konfig, sicherung  # noqa: E402
from daten.db import Db  # noqa: E402
from kern import bericht  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from routen.routen_zeiten import tag_mit_rueckgaengig  # noqa: E402
from test_gegen_dbg5_2612_webapp import _bauen_zwei, _lauf_zwei, _treiber as _treiber_dbg5  # noqa: E402
from test_gegen_starthaenger import GRUND, LAGER, web_bauen  # noqa: E402

ANFANG = "const FAELLE = {"
SCHRITTE_LANG = 200
TAGE_LANG = 28                                                # Tage 2027-03-01 bis 2027-03-28, die der lange Lauf bearbeitet
FAELLE = ("einrichtung_375", "einrichtung_1280", "ueberspringen", "demo", "lang", "umzug", "koppeln", "update_erste")
ENDPUNKTE = ("api/jahr/2024", "api/jahr/2025", "api/jahr/2026", "api/monat/2024/2", "api/monat/2025/1", "api/monat/2025/8", "api/monat/2026/11", "api/gleitzeit",
             "api/papierkorb", "api/konfig")
PASSWORT_UMZUG = "Umzug-Test-Passwort-1"                     # erfunden; darf in keiner Antwort stehen
TOKEN_PRUEF = "github_pat_"                                # so beginnt das erfundene Token der Prüfung; in keiner Meldung darf es stehen
RUNDEN_UMZUG = 100_000                                        # sicherung.RUNDEN_MIN: schnell genug für die Prüfung

HELFER6 = r"""
const klick = name => js(`(() => { const e = document.querySelector('[data-klick="${name}"]'); if (!e) return "fehlt"; e.click(); return "ok"; })()`);
const einr = () => js(`({karte: !!document.querySelector("#einrichtung"), schritt: typeof EINRICHTUNG !== "undefined" && EINRICHTUNG ? EINRICHTUNG.schritt : null,
  titel: document.querySelector("#ei-titel")?.innerText || "", zaehler: document.querySelector("#einrichtung .hinweis")?.innerText || "",
  breit: document.documentElement.scrollWidth, innen: innerWidth, fehler: document.querySelector("#ei-fehler")?.innerText || ""})`);
const konfigLesen = () => js(`fetch("api/konfig").then(r => r.json()).then(k => k.werte)`);
const einrichtungStand = () => js(`fetch("api/einrichtung").then(r => r.json())`);
const warteKarte = () => bis(() => js(`!!document.querySelector("#einrichtung") && document.activeElement !== null && !document.querySelector("#inhalt .lade")`), 30000);
const ansicht = async breite => cdp("Emulation.setDeviceMetricsOverride", {width: breite, height: breite < 500 ? 812 : 900, deviceScaleFactor: 1, mobile: breite < 500}, seite);
const wartePause = () => warte(250);
// Die Seite lebt: die gemerkte Vorschau (inert, mit Band) ist weg und die Einrichtungskarte kommt aus dem Rechenkern.
const LEBT = `document.body.dataset.vorschau === undefined && !!document.querySelector("#einrichtung") && typeof EINRICHTUNG !== "undefined" && EINRICHTUNG !== null`;
"""

EINRICHTUNG = r"""
async function einrichtungFall(breite) {
  await ansicht(breite);
  await starten();
  const a = {};
  a.start = await einr();
  a.vorlagenAnzahl = await js(`einrichtungVorlagen().length`);
  a.nein = await klick("einrichtungWeiter"); await wartePause();
  a.s1 = await einr();
  a.zurueck = await klick("einrichtungZurueck"); await wartePause();
  a.zurueckSchritt = await einr();
  // Vorlage wählen (wenn es welche gibt), dann Bundesland und Arbeitszeit mit Eingaben, vor und zurück: Eingaben bleiben.
  await klick("einrichtungWeiter"); await wartePause();
  if (a.vorlagenAnzahl >= 2) {
    const name = await js(`einrichtungVorlagen()[0].name`);
    a.vorlage = {name, ergebnis: await js(`profilWaehlen(${JSON.stringify(name)}).then(() => 1)`)}; await wartePause();
    a.nachVorlage = await einr();
  }
  await js(`{ const f = document.querySelector("#ei-bl"); f.value = "BY"; f.dispatchEvent(new Event("change", {bubbles: true})); } 1`);
  await klick("einrichtungWeiter"); await wartePause();
  a.arbeit = await einr();
  await js(`einrichtungVorlage("Teilzeit 20 Std."); 1`); await wartePause();
  a.nachTeilzeit = await js(`({ws: document.querySelector("#ei-ws")?.value, tage: [...document.querySelectorAll("#ei-tage input:checked")].map(x => x.value).join(",")})`);
  await klick("einrichtungZurueck"); await wartePause();
  a.bundeslandZurueck = await js(`document.querySelector("#ei-bl")?.value`);
  await klick("einrichtungWeiter"); await wartePause();
  a.teilzeitDanach = await js(`document.querySelector("#ei-ws")?.value`);
  // Neu laden mitten in der Einrichtung: nichts ist gespeichert außer der Vorlagenwahl; die Karte kommt wieder (Schritt 0).
  const konfigVorher = await konfigLesen();
  await oeffnen(); if (await bis(() => js(LEBT), 60000) === null) throw new Error("nach Neuladen keine Karte");
  a.nachNeuladen = await einr();
  a.konfigNachNeuladen = await konfigLesen();
  a.konfigVorNeuladen = konfigVorher;
  // Wieder bis zum letzten Schritt, Urlaub 28, seit Jahresbeginn, Fertig.
  await klick("einrichtungWeiter"); await wartePause();
  for (let i = 0; i < 12 && (await einr()).titel !== "Wie viel arbeitest du?"; i++) { await klick("einrichtungWeiter"); await wartePause(); }
  await js(`einrichtungVorlage("Teilzeit 20 Std."); 1`); await wartePause();            // nach dem Neuladen sind die Eingaben weg (so gewollt): neu wählen
  for (let i = 0; i < 12 && (await einr()).titel !== "Wie viele Urlaubstage hast du im Jahr?"; i++) { await klick("einrichtungWeiter"); await wartePause(); }
  a.urlaubSchritt = await einr();
  await js(`{ const f = document.querySelector("#ei-ut"); f.value = "28"; f.dispatchEvent(new Event("input", {bubbles: true})); } 1`);
  await klick("einrichtungWeiter"); await wartePause();
  a.seitSchritt = await einr();
  await js(`{ const r = document.querySelector('#ei-seit input[value="jahresbeginn"]'); r.checked = true; r.dispatchEvent(new Event("change", {bubbles: true})); } 1`);
  // Der Hauptknopf „Fertig“ (ohne Argument); „Fertig, dann zu den Startwerten“ trägt „startwerte“ und geht zu den Einstellungen.
  a.fertigKnopf = await js(`(() => { const e = document.querySelector('[data-klick="einrichtungFertig"]:not([data-arg])'); if (!e) return "fehlt"; e.click(); return "ok"; })()`);
  await bis(() => js(`!document.querySelector("#einrichtung")`), 15000);
  a.nachFertig = {karte: await js(`!!document.querySelector("#einrichtung")`), stand: await einrichtungStand(), konfig: await konfigLesen()};
  // Rundgang: Angebot, starten, durch alle Seiten und beenden.
  await bis(() => js(`blattOffen()`), 10000);
  a.angebot = await js(`document.querySelector("#blatt")?.innerText || ""`);
  a.rundgangStart = await klick("rundgangStart"); await wartePause();
  a.rundgangSeiten = await js(`rundgangSeiten().length`);
  for (let i = 1; i < a.rundgangSeiten; i++) { await js(`document.querySelector("#blatt .prim")?.click(); 1`); await wartePause(); }
  a.rundgangEnde = await js(`document.querySelector("#blatt .hinweis")?.innerText || ""`);
  await klick("blattZu"); await wartePause();
  a.blattNachRundgang = await js(`typeof blattOffen === "function" ? blattOffen() : null`);
  // Erste Buchung bis zur ersten Woche.
  const nun = new Date(Date.now() - 20 * 60e3), hhmm = String(nun.getHours()).padStart(2, "0") + ":" + String(nun.getMinutes()).padStart(2, "0");
  a.kommen = (await ant("POST", "api/stempel", {aktion: "start", art: "ho", beginn: hhmm})).status;
  a.gehen = (await ant("POST", "api/stempel", {aktion: "stop", art: "ho"})).status;
  a.woche = await gehZu("#/woche");
  a.wocheText = await js(`document.querySelector("#inhalt")?.innerText.slice(0, 300) || ""`);
  a.start2 = await gehZu("#/start");
  a.demoKarte = await js(`!!document.querySelector("#einrichtung")`);
  a.meldungen = meldungen.slice(0, 5);
  return a;
}
async function ueberspringenFall() {
  await ansicht(375);
  await starten();
  const a = {start: await einr()};
  await klick("einrichtungWeiter"); await wartePause();
  await oeffnen(); a.lebt = await bis(() => js(LEBT), 60000);
  a.nachNeuladen = await einr();
  a.zustandVorKlick = await js(`({einr: typeof EINRICHTUNG !== "undefined" && EINRICHTUNG === null ? "null" : "gesetzt", demo: JSON.stringify(DEMO), ladeband: !!document.querySelector("#inhalt .lade")})`);
  a.knopf = await klick("einrichtungUeberspringen");
  a.weg = await bis(() => js(`!document.querySelector("#einrichtung")`), 15000);
  a.toast = await js(`document.querySelector("#toast")?.innerText || ""`);
  a.stand = await einrichtungStand();
  a.karteWeg = await js(`!document.querySelector("#einrichtung")`);
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000); await warte(3000);
  a.nachNeuStart = await einr();
  a.konfig = await konfigLesen();
  a.meldungen = meldungen.slice(0, 5);
  return a;
}
"""

UMZUG_JS = r"""
const UMZUG = __UMZUG__;
const hole = pfad => js(`fetch(${JSON.stringify(pfad)}).then(r => r.status === 200 ? r.json() : r.status)`);
async function endpunkte() { const e = {}; for (const p of UMZUG.endpunkte) e[p] = await hole(p); return e; }
const sicherungHerunter = () => js(`fetch("api/sicherung").then(r => r.arrayBuffer()).then(b => { let s = ""; const u = new Uint8Array(b); for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192)); return btoa(s); })`);
async function umzugFall() {
  await ansicht(375);
  await starten();
  await klick("einrichtungUeberspringen"); await bis(() => js(`!document.querySelector("#einrichtung")`), 15000);
  const r = {leer: await endpunkte()};
  const wiederher = (pfad, extra) => ant("POST", pfad, {bestaetigt: true, ...extra});
  // Fehlerfälle auf der leeren App: nichts ändert sich, die Antwort nennt weder Passwort noch Dateiinhalt.
  r.fehlfaelle = {};
  r.fehlfaelle.leer = await wiederher("api/sicherung/wiederherstellen", {daten: ""});
  r.fehlfaelle.keinBase64 = await wiederher("api/sicherung/wiederherstellen", {daten: "***kein-base64***"});
  r.fehlfaelle.abgeschnitten = await wiederher("api/sicherung/wiederherstellen", {daten: UMZUG.plain_abgeschnitten});
  r.fehlfaelle.keineDb = await wiederher("api/sicherung/wiederherstellen", {daten: UMZUG.text});
  r.fehlfaelle.zsichFalsch = await wiederher("api/handysicherung/wiederherstellen", {daten: UMZUG.zsich, passwort: "falsch-" + UMZUG.passwort});
  r.fehlfaelle.zsichOhnePasswort = await wiederher("api/handysicherung/wiederherstellen", {daten: UMZUG.zsich, passwort: ""});
  r.fehlfaelle.zsichAbgeschnitten = await wiederher("api/handysicherung/wiederherstellen", {daten: UMZUG.zsich_abgeschnitten, passwort: UMZUG.passwort});
  r.fehlfaelle.zsichLeer = await wiederher("api/handysicherung/wiederherstellen", {daten: "", passwort: UMZUG.passwort});
  r.fehlfaelle.ohneBestaetigung = await ant("POST", "api/sicherung/wiederherstellen", {daten: UMZUG.plain});
  r.nachFehlern = await endpunkte();
  // Prüfen ersetzt nichts, dann wirklich wiederherstellen (.db ohne Passwort).
  r.pruefen = await ant("POST", "api/sicherung/wiederherstellen", {pruefen: true, daten: UMZUG.plain});
  r.nachPruefen = await endpunkte();
  r.plain = await wiederher("api/sicherung/wiederherstellen", {daten: UMZUG.plain});
  r.nachPlain = await endpunkte();
  r.zurueck = await sicherungHerunter();                       // die Sicherung der Web-App geht zurück in die andere Fassung
  // Zurücksetzen und mit Passwort wiederherstellen (.zsich).
  r.werk = (await ant("POST", "api/werkseinstellungen", {bestaetigt: true})).status;
  r.nachWerk = await endpunkte();
  r.zsich = await wiederher("api/handysicherung/wiederherstellen", {daten: UMZUG.zsich, passwort: UMZUG.passwort});
  r.nachZsich = await endpunkte();
  r.meldungen = meldungen.slice(0, 5);
  return r;
}
"""

KOPPELN_JS = r"""
// Ein weiteres Gerät: eigener Browser-Kontext (eigener Speicher, wie ein zweites Browser-Profil), mit demselben Abfangen von GitHub wie die erste Seite.
async function geraetNeu() {
  const {browserContextId} = await cdp("Target.createBrowserContext", {disposeOnDetach: false});
  const {targetId} = await cdp("Target.createTarget", {url: "about:blank", browserContextId});
  const sitzung = (await cdp("Target.attachToTarget", {targetId, flatten: true})).sessionId;
  await cdp("Fetch.enable", {patterns: [{urlPattern: "*api.github.com*"}]}, sitzung);
  await cdp("Target.setAutoAttach", {autoAttach: true, waitForDebuggerOnStart: true, flatten: true}, sitzung);
  await cdp("Page.enable", {}, sitzung); await cdp("Runtime.enable", {}, sitzung);
  return {sitzung, targetId, browserContextId};
}
// Führt fn mit der Seite des Geräts g aus (die Hilfen js, ant, oeffnen, starten gelten für die gerade gewählte Seite).
async function an(g, fn) { const alt = seite; seite = g.sitzung; try { return await fn(); } finally { seite = alt; } }
async function geraetEinrichten(g, token = TOKEN) {
  await an(g, async () => {
    await starten();
    await klick("einrichtungUeberspringen"); await bis(() => js(`!document.querySelector("#einrichtung")`), 15000);
    const pw = await anfrage("POST", "api/abgleich/passwort", {passwort: SYNC_PW});
    const gh = await anfrage("PUT", "api/abgleich", {github: {repo: REPO, token}});
    if (pw !== 200 || gh !== 200) throw new Error(`Einrichten: Passwort ${pw}, GitHub ${gh}`);
  });
}
const syncen = g => an(g, async () => { const r = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}); return {status: r.status, fehler: r.body?.fehler || "", konflikte: (r.body?.konflikte || []).length}; });
const tagSetzen = (g, datum, ho, notiz = "") => an(g, () => ant("PUT", "api/tag", {datum, ho, dst: "", art: "", notiz}).then(r => r.status));
const marz = g => an(g, () => js(`fetch("api/monat/2027/3").then(r => r.json()).then(m => Object.fromEntries(m.tage.filter(t => (t.ho && t.ho !== "00:00") || t.notiz).map(t => [t.datum, t.ho + "|" + (t.notiz || "")])))`));
const syncStand = g => an(g, () => js(`fetch("api/abgleich").then(r => r.json()).then(s => ({konflikte: (s.konflikte || []).length, andere: (s.andere_geraete || []).map(x => x.name || x.datei || JSON.stringify(Object.keys(x))), letzter: s.letzter}))`));
async function koppelnFall() {
  github = "sim";
  const A = {sitzung: seite};
  await ansicht(1280);
  await geraetEinrichten(A);
  const B = await geraetNeu(), C = await geraetNeu();
  const r = {schritte: []};
  const merke = (name, wert) => r.schritte.push({name, ...wert});
  merke("A legt Tag 1 an", {tag: await tagSetzen(A, "2027-03-01", "8:00", "von A"), sync: await syncen(A), dateien: sim.dateien.size});
  await geraetEinrichten(B); await geraetEinrichten(C);
  merke("B und C holen ihn", {b: await syncen(B), c: await syncen(C), bTage: await marz(B), cTage: await marz(C)});
  // Gleichzeitige Änderungen: derselbe Tag (03-02) in A und B mit anderem Wert, dazu je eigene Tage.
  r.gleichzeitig = {a2: await tagSetzen(A, "2027-03-02", "5:00", "A"), a3: await tagSetzen(A, "2027-03-03", "7:00"), b2: await tagSetzen(B, "2027-03-02", "6:00", "B"),
    b4: await tagSetzen(B, "2027-03-04", "4:00"), c5: await tagSetzen(C, "2027-03-05", "3:00"), c1: await tagSetzen(C, "2027-03-01", "8:00", "von A, C ergänzt Notiz")};
  r.runde1 = [await syncen(A), await syncen(B), await syncen(C)];
  r.runde2 = [await syncen(A), await syncen(B), await syncen(C)];
  r.stand1 = {A: await syncStand(A), B: await syncStand(B), C: await syncStand(C)};
  r.tage1 = {A: await marz(A), B: await marz(B), C: await marz(C)};
  // Konflikt wählen: B behält seine Fassung („hier“) für alle Konflikte; nach dem Synchronisieren gilt das auf allen Geräten, ohne dass A und C noch einmal wählen.
  r.entscheiden = await an(B, () => ant("POST", "api/abgleich/entscheiden", {alle: "hier"}).then(x => ({status: x.status, fehler: x.body?.fehler || ""})));
  await syncen(B);
  r.runde3 = [await syncen(A), await syncen(C), await syncen(B), await syncen(A), await syncen(C)];
  r.stand2 = {A: await syncStand(A), B: await syncStand(B), C: await syncStand(C)};
  r.tage2 = {A: await marz(A), B: await marz(B), C: await marz(C)};
  // Gerät entfernen: A nimmt die Datei eines anderen Geräts aus der Synchronisierung.
  const vorher = [...sim.dateien.keys()];
  const eigene = await an(A, () => js(`fetch("api/abgleich").then(r => r.json()).then(s => JSON.stringify(s.andere_geraete))`));
  r.andereVonA = eigene;
  const kandidat = JSON.parse(eigene).map(x => x.name || x.datei || x.id).find(n => typeof n === "string" && sim.dateien.has(n));
  r.entfernen = kandidat ? {name: kandidat, status: await an(A, () => ant("POST", "api/abgleich/entfernen", {name: kandidat, passwort: SYNC_PW}).then(x => ({status: x.status, fehler: x.body?.fehler || ""}))), dateienVorher: vorher.length, dateienNachher: sim.dateien.size} : {fehlt: true, vorher};
  // B trennt sich von GitHub und koppelt neu (gleiches Repo): Daten bleiben.
  r.trennen = {status: await an(B, () => anfrage("PUT", "api/abgleich", {github: null})), stand: await syncStand(B), tage: await marz(B)};
  r.neuKoppeln = {status: await an(B, () => anfrage("PUT", "api/abgleich", {github: {repo: REPO, token: TOKEN}})), sync: await syncen(B), tage: await marz(B)};
  // Abgelaufenes Token (GitHub antwortet 401): verständliche Meldung ohne Token, neues Token, danach klappt es.
  sim.fehler = [{wenn: () => true, art: "status", code: 401, rest: -1}];
  await tagSetzen(A, "2027-03-10", "2:00");
  r.abgelaufen = await syncen(A);
  sim.fehler = [];
  await an(A, () => anfrage("PUT", "api/abgleich", {github: {repo: REPO, token: TOKEN + "x"}}));
  r.nachNeuemToken = await syncen(A);
  // Repo voll (GitHub lehnt das Ablegen ab, 422 und 507): verständliche Meldung ohne Token, nichts geht verloren, nach dem Aufräumen klappt es.
  const voll = code => { sim.fehler = [{wenn: m => m === "PUT", art: "status", code, rest: -1}]; };
  await tagSetzen(A, "2027-03-11", "2:00");
  r.repoVoll = {};
  for (const code of [422, 507]) { voll(code); r.repoVoll[code] = await syncen(A); }
  sim.fehler = [];
  r.nachRepoVoll = await syncen(A);
  r.schluss = [await syncen(A), await syncen(B), await syncen(C), await syncen(A)];
  r.tageSchluss = {A: await marz(A), B: await marz(B), C: await marz(C)};
  r.standSchluss = {A: await syncStand(A), B: await syncStand(B), C: await syncStand(C)};
  r.meldungen = meldungen.slice(0, 6);
  r.simLog = sim.log.length;
  return r;
}
"""

UPDATE_ERSTE_JS = r"""
// Neue Fassung kommt, während die App noch in ihrer ERSTEN Sitzung offen ist (kein Folgestart seit dem Einrichten des Dienst-Skripts), und die Datei wird halb geladen.
async function updateErsteFall() {
  const a = await updateVorbereiten();
  WEB = WEB_B;
  abschneiden.add("index.html");
  const gefunden = await js(`versionJetzt().catch(e => "fehler:" + e.message)`);
  const leiste = await bis(() => js(`!!document.getElementById("neu-leiste")`), 20000);
  const text = await js(`document.getElementById("neu-leiste")?.innerText || ""`);
  const weiter = await js(`!!document.querySelector("#inhalt .card")`);
  return {a, gefunden, leiste, text, weiter, meldungen: meldungen.slice(0, 5)};
}
"""

DEMO = r"""
async function demoFall() {
  await ansicht(1280);
  await starten();
  await klick("einrichtungUeberspringen"); await bis(() => js(`!document.querySelector("#einrichtung")`), 15000);
  const tage = () => js(`fetch("api/jahr/" + new Date().getFullYear()).then(r => r.json()).then(j => JSON.stringify(j).length)`);
  const tageListe = async () => { const h = await js(`zeitHeuteIso()`); const m = await ant("GET", "api/monat/" + h.slice(0, 4) + "/" + +h.slice(5, 7)); return m.body.tage.filter(t => (t.ho && t.ho !== "00:00") || (t.dst && t.dst !== "00:00") || t.art).map(t => t.datum); };
  const a = {vorher: await js(`fetch("api/demo").then(r => r.json())`), tageVorher: await tageListe()};
  a.start = await js(`demoStart().then(() => 1)`);
  await warte(500); await bis(() => js(UEBERSICHT), 60000);
  a.demoAn = await js(`fetch("api/demo").then(r => r.json())`);
  a.tageInDemo = (await tageListe()).length;
  a.cookie = await js(`document.cookie`);
  await js(`demoEnde(); 1`); await warte(500); await bis(() => js(UEBERSICHT), 60000);
  a.demoAus = await js(`fetch("api/demo").then(r => r.json())`);
  a.tageNachher = await tageListe();
  const jahr = await js(`new Date().getFullYear()`);
  a.jahrNachher = await js(`fetch("api/jahr/${jahr}").then(r => r.json()).then(j => JSON.stringify(j))`);
  a.papierkorb = await js(`fetch("api/papierkorb").then(r => r.json()).then(p => p.eintraege.length)`);
  a.meldungen = meldungen.slice(0, 5);
  return a;
}
"""

LANG = r"""
const LANG_SCHRITTE = %(schritte)d, LANG_TAGE = %(tage)d;
const seitenListe = ["#/start", "#/woche", "#/monat", "#/jahr", "#/urlaub", "#/suche", "#/export", "#/einstellungen", "#/sync"];
const pad = n => String(n).padStart(2, "0");
async function langFall() {
  await ansicht(375);
  await starten();
  await klick("einrichtungUeberspringen"); await bis(() => js(`!document.querySelector("#einrichtung")`), 15000);
  const modell = new Map(), datum = (i, art) => "2027-03-" + pad(1 + ((Math.floor(i / 8) * 3 + art) %% LANG_TAGE));
  const hm = min => pad(Math.floor(min / 60)) + ":" + pad(min %% 60);
  let letzter = null, fehler = [], stempel = 0;
  for (let i = 0; i < LANG_SCHRITTE; i++) {
    const art = i %% 8, d = datum(i, i %% 8);
    if (art <= 2) {                                         // Tag speichern oder bearbeiten
      const min = 60 + (i * 37) %% 420, r = await ant("PUT", "api/tag", {datum: d, ho: hm(min), dst: "", art: "", notiz: "Schritt " + i});
      if (r.status !== 200) fehler.push({i, art: "tag", status: r.status, body: r.body});
      else { letzter = {d, vorher: modell.get(d) ?? null, id: r.body.rueckgaengig?.id}; modell.set(d, hm(min)); }
    } else if (art === 3 && letzter && letzter.id) {         // Rückgängig
      const r = await ant("POST", "api/rueckgaengig", {id: letzter.id});
      if (r.status !== 200) fehler.push({i, art: "rueckgaengig", status: r.status, body: r.body});
      else { letzter.vorher === null ? modell.delete(letzter.d) : modell.set(letzter.d, letzter.vorher); letzter = null; }
    } else if (art === 4) {                                  // Stempeln: Kommen und Gehen mit Abstand (Beginn 10 Minuten zurück)
      const von = 1 + 4 * (i / 8 | 0), jetztMin = new Date().getHours() * 60 + new Date().getMinutes();
      if (von + 3 >= jetztMin) continue;                        // nur Zeiten in der Vergangenheit, ohne Überschneidung (3 Minuten je Stempeln, 4 Minuten Abstand)
      const k = await ant("POST", "api/stempel", {aktion: "start", art: "ho", beginn: hm(von)});
      const g = k.status === 200 ? await ant("POST", "api/stempel", {aktion: "stop", art: "ho", ende: hm(von + 3)}) : k;
      if (g.status !== 200) fehler.push({i, art: "stempel", status: g.status, body: g.body}); else stempel++;
    } else if (art >= 5) {                                   // Seitenwechsel über die Adresse
      const h = seitenListe[(i * 5) %% seitenListe.length];
      await js(`location.hash = ${JSON.stringify(h)}; true`); await warte(30);
      if (i %% 25 === 0) await seiteDa(30000);
    }
  }
  await gehZu("#/start");
  const lesen = async () => { const r = await ant("GET", "api/monat/2027/3"); return Object.fromEntries(r.body.tage.filter(t => t.ho && t.ho !== "00:00").map(t => [t.datum, t.ho])); };
  const erwartet = Object.fromEntries([...modell].filter(([, v]) => v !== "00:00").map(([d, v]) => [d, v]));
  const knoten = await js(`document.getElementsByTagName("*").length`);
  const vorNeu = await lesen();
  const uebrig = await js(`fetch("api/stempel").then(r => r.json()).then(s => s.laeuft)`);
  await oeffnen(); if (await bis(() => js(UEBERSICHT), 60000) === null) throw new Error("nach Neuladen keine Übersicht");
  const nachNeu = await lesen();
  const heute = await js(`zeitHeuteIso()`), tageHeute = (await ant("GET", "api/monat/" + heute.slice(0, 4) + "/" + +heute.slice(5, 7))).body.tage.filter(t => t.datum === heute).length;
  return {fehlschlaege: fehler, stempel, erwartet, vorNeu, nachNeu, knoten, uebrig, meldungen: meldungen.slice(0, 8), tageHeute};
}
""" % {"schritte": SCHRITTE_LANG, "tage": TAGE_LANG}

NEUE_FAELLE = ANFANG + r"""
  einrichtung_375: () => einrichtungFall(375),
  einrichtung_1280: () => einrichtungFall(1280),
  ueberspringen: () => ueberspringenFall(),
  demo: () => demoFall(),
  lang: () => langFall(),
  umzug: () => umzugFall(),
  koppeln: () => koppelnFall(),
  update_erste: () => updateErsteFall(),
"""


TAGE_UMZUG = (
    (date(2024, 2, 29), 480, 0, ""),          # Schaltjahr
    (date(2024, 12, 31), 0, 300, ""),         # Jahreswechsel
    (date(2025, 1, 1), 120, 0, ""),           # Feiertag mit Arbeit
    (date(2025, 1, 2), 240, 240, ""),         # HO und Büro an einem Tag
    (date(2025, 6, 2), 0, 0, "gleittag"),     # 0 Minuten Arbeit
    (date(2025, 8, 4), 0, 0, "urlaub"),
    (date(2025, 12, 31), 1, 0, ""),           # eine Minute
)


def _quelle_bauen(pfad: str) -> Db:
    """Wegwerf-Datenbank der Server-/Desktop-Fassung mit Grenzfällen: Schaltjahr, Jahreswechsel, Feiertag, Teilzeit und Elternzeit, 0 Minuten, bis kurz vor
    Mitternacht, Urlaubskonto, ein Papierkorb-Eintrag."""
    db = Db(pfad)
    for d, ho, dst, art in TAGE_UMZUG:
        db.tag_setzen(d, ho, dst, art, "")
    db.tag_setzen(date(2026, 11, 26), 659, 0, "", "", 0, "", 1, 20 * 60, 23 * 60 + 59, 0)
    db.jahr_setzen(2025, 30.0, [date(2025, 12, 24)])
    db.konto_setzen(2024, 5.0)
    db.abschnitt_speichern(Abschnitt(date(2025, 7, 1), date(2025, 12, 31), 30.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
    db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 2, 28), 0.0, "elternzeit", ""))
    tag_mit_rueckgaengig(db, {"datum": "2025-03-03", "ho": "3:00", "dst": "", "art": "", "notiz": "geloescht"})
    tag_mit_rueckgaengig(db, {"datum": "2025-03-03", "ho": "", "dst": "", "art": "", "notiz": ""})        # leeren: der Stand davor liegt im Papierkorb
    return db


def _zsich(inhalt: bytes) -> bytes:
    """Verschlüsselte Sicherung (.zsich, wie sie die Server-/Desktop-Fassung ablegt) mit PASSWORT_UMZUG."""
    salz = b"\x07" * 16
    return sicherung.packen(inhalt, "sqlite", sicherung.schluessel_ableiten(PASSWORT_UMZUG, salz, RUNDEN_UMZUG), salz, RUNDEN_UMZUG, "pruefgeraet", "2026-12-26T10:00:00")


def _abfragen(db: Db, ordner: str) -> dict:
    """Die Antworten der Endpunkte ENDPUNKTE aus einem Wegwerf-Dienst (Server-Fassung) über die echten Routen, nach Wiederherstellen aus db."""
    httpd, ziel = server.erstellen(ordner, 0)
    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    try:
        quelle = os.path.join(ordner, "quelle.db")
        with open(quelle, "wb") as f:
            f.write(db.sicherung_bytes())
        ziel.wiederherstellen(quelle, os.path.join(ordner, "sicherung"), neuester_stand=True)
        konfig.laden(ziel)
        ergebnis = {}
        for pfad in ENDPUNKTE:
            c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=30)
            try:
                c.request("GET", "/" + pfad)
                r = c.getresponse()
                ergebnis[pfad] = json.loads(r.read()) if r.status == 200 else r.status
            finally:
                c.close()
        return ergebnis
    finally:
        httpd.shutdown()
        httpd.server_close()
        konfig.zuruecksetzen()


def _umzug_vorbereiten(ordner: str) -> tuple:
    """(Daten für den Treiber, Soll-Antworten der Server-Fassung, Soll-Rechnung der Quelle)."""
    quelle = _quelle_bauen(os.path.join(ordner, "quelle-orig.db"))
    plain = quelle.sicherung_bytes()
    zsich = _zsich(plain)
    soll = _abfragen(quelle, os.path.join(ordner, "ref"))
    b64 = lambda b: base64.b64encode(b).decode()
    daten = {"plain": b64(plain), "plain_abgeschnitten": b64(plain[:len(plain) // 2]), "zsich": b64(zsich), "zsich_abgeschnitten": b64(zsich[:len(zsich) - 40]),
             "text": b64(b"das ist keine Datenbank"), "passwort": PASSWORT_UMZUG, "endpunkte": list(ENDPUNKTE)}
    return daten, soll, _rechnen_quelle(quelle)


def _rechnen_quelle(db: Db) -> dict:
    """Was die Person sieht (Jahr, Urlaub, Gleitzeit) aus einer Datenbank: für den Vergleich der Sicherung, die die Web-App zurückgibt."""
    konfig.laden(db)
    try:
        jahre = sorted({t.datum.year for t in db.tage_alle()})
        return json.loads(json.dumps({"jahre": {j: bericht.jahr(db, j, "hhmm") for j in jahre}, "urlaub": {j: bericht.urlaub_stand(db, j) for j in jahre},
                                      "gleitzeit": bericht.gleitzeit(db, "hhmm")}, default=str))
    finally:
        konfig.zuruecksetzen()


def _treiber(umzug: dict = None) -> str:
    """Treiber aus Durchgang 5 (Uhr, Zone, GitHub-Attrappe) plus die Fälle dieser Datei."""
    t = _treiber_dbg5()
    if t.count(ANFANG) != 1:
        raise AssertionError("Treiber umgebaut: Anfang der Fälle fehlt")
    return t.replace(ANFANG, HELFER6 + EINRICHTUNG + UMZUG_JS.replace("__UMZUG__", json.dumps(umzug or {})) + KOPPELN_JS + UPDATE_ERSTE_JS + DEMO + LANG + NEUE_FAELLE, 1)


def _lauf(fall: str, web: str, web_b: str, treiber: str) -> dict:
    """Ein Fall in eigenem node-Prozess (Fassung A, dazu B für Update-Fälle)."""
    return _lauf_zwei(treiber, web, web_b, fall)


def _ergebnisse(faelle) -> dict:
    """Baut die Web-App einmal und spielt die Fälle parallel durch."""
    ordner = tempfile.mkdtemp(prefix="pruef-dbg6-")
    try:
        web, web_b = _bauen_zwei(ordner)
        treiber = os.path.join(ordner, "treiber.mjs")
        umzug, soll, rechnung = _umzug_vorbereiten(ordner)
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(_treiber(umzug))
        with concurrent.futures.ThreadPoolExecutor(len(faelle)) as pool:
            ergebnis = dict(zip(faelle, pool.map(lambda fall: _lauf(fall, web, web_b, treiber), faelle)))
        zurueck = ergebnis.get("umzug", {}).get("zurueck")
        if zurueck:                                           # die Sicherung der Web-App, in Python gelesen (die Gegenrichtung des Umzugs)
            pfad = os.path.join(ordner, "aus-web.db")
            with open(pfad, "wb") as f:
                f.write(base64.b64decode(zurueck))
            ergebnis["umzug"]["zurueck_rechnung"] = _rechnen_quelle(Db(pfad))
        ergebnis["_soll"], ergebnis["_rechnung"] = soll, rechnung
        return ergebnis
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


@unittest.skipIf(GRUND, GRUND)
class WebAppDurchgang6(unittest.TestCase):
    """Erster Start, Demo und lange Sitzung der Web-App ohne Server in Chrome."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App einmal und spielt alle Fälle parallel durch."""
        cls.ergebnis = _ergebnisse(FAELLE)

    def _fall(self, name: str) -> dict:
        """Ergebnis des Falls; rot, wenn der Treiber selbst scheiterte."""
        e = self.ergebnis[name]
        self.assertNotIn("fehler", e, e)
        return e

    def _einrichtung_pruefen(self, name: str):
        """Gemeinsame Erwartung an den ersten Start (Handy und Rechner)."""
        e = self._fall(name)
        self.assertTrue(e["start"]["karte"], "Karte „Erster Start“ fehlt beim ersten Start")
        self.assertEqual(e["start"]["schritt"], 0, e["start"])
        self.assertLessEqual(e["start"]["breit"], e["start"]["innen"], "waagerechtes Scrollen in der Einrichtung")
        self.assertEqual(e["nein"], "ok", e)
        self.assertEqual(e["zurueckSchritt"]["schritt"], 0, "Zurück vom ersten Schritt geht zu Schritt 0")
        self.assertEqual(e["bundeslandZurueck"], "BY", "Eingabe Bundesland bleibt beim Zurückgehen")
        self.assertEqual(e["nachTeilzeit"]["ws"], "20", e["nachTeilzeit"])
        self.assertEqual(e["teilzeitDanach"], "20", "Teilzeit-Vorlage bleibt nach Vor und Zurück")
        self.assertTrue(e["nachNeuladen"]["karte"], "Nach dem Neuladen mitten drin kommt die Einrichtung wieder")
        self.assertEqual(e["nachNeuladen"]["schritt"], 0, e["nachNeuladen"])
        self.assertEqual(e["konfigNachNeuladen"].get("bundesland"), e["konfigVorNeuladen"].get("bundesland"), "Neuladen speichert nichts nebenbei")
        self.assertFalse(e["nachFertig"]["karte"], e["nachFertig"])
        self.assertEqual(e["nachFertig"]["stand"].get("zeigen"), False, e["nachFertig"])
        self.assertEqual(e["nachFertig"]["konfig"].get("urlaub_tage"), 28, e["nachFertig"]["konfig"])
        self.assertEqual(e["nachFertig"]["konfig"].get("bundesland"), "BY", e["nachFertig"]["konfig"])
        self.assertEqual(float(e["nachFertig"]["konfig"].get("wochenstunden")), 20.0, e["nachFertig"]["konfig"])
        self.assertIn("Rundgang", e["angebot"])
        self.assertEqual(e["rundgangStart"], "ok")
        self.assertIn("Seite " + str(e["rundgangSeiten"]) + " von " + str(e["rundgangSeiten"]), e["rundgangEnde"].replace("\xa0", " "))
        self.assertEqual((e["kommen"], e["gehen"]), (200, 200), e)
        self.assertNotEqual(e["wocheText"], "", e)
        self.assertEqual(e["meldungen"], [], e["meldungen"])

    def test_erster_start_handybreite(self):
        self._einrichtung_pruefen("einrichtung_375")

    def test_erster_start_rechnerbreite(self):
        self._einrichtung_pruefen("einrichtung_1280")

    def test_ueberspringen_auch_nach_neuladen_kommt_nie_wieder(self):
        e = self._fall("ueberspringen")
        self.assertTrue(e["start"]["karte"], e)
        self.assertTrue(e["nachNeuladen"]["karte"], e)
        self.assertEqual(e["knopf"], "ok")
        self.assertTrue(e["karteWeg"], e)
        self.assertEqual(e["stand"].get("zeigen"), False, e)
        self.assertFalse(e["nachNeuStart"]["karte"], "nach Überspringen kein zweites Mal")
        self.assertEqual(e["meldungen"], [], e["meldungen"])

    def test_demo_an_und_aus_laesst_keine_demo_tage_zurueck(self):
        e = self._fall("demo")
        self.assertEqual(e["tageVorher"], [], e)
        self.assertTrue(e["demoAn"]["aktiv"], e)
        self.assertGreater(e["tageInDemo"], 0, "Demo bringt Beispieltage")
        self.assertFalse(e["demoAus"]["aktiv"], e)
        self.assertEqual(e["tageNachher"], [], "keine Demo-Tage in den eigenen Daten")
        self.assertEqual(e["papierkorb"], 0, e)
        self.assertEqual(e["meldungen"], [], e["meldungen"])

    def test_umzug_aus_server_und_desktop_in_die_web_app_und_zurueck(self):
        e = self._fall("umzug")
        soll = self.ergebnis["_soll"]
        for name, schluessel in (("ohne Passwort (.db)", "nachPlain"), ("mit Passwort (.zsich)", "nachZsich")):
            for pfad in ENDPUNKTE:
                with self.subTest(weg=name, endpunkt=pfad):
                    self.assertEqual(_ohne_zeit(e[schluessel][pfad]), _ohne_zeit(soll[pfad]))
        self.assertEqual(e["pruefen"]["status"], 200, e["pruefen"])
        self.assertEqual((e["plain"]["status"], e["zsich"]["status"], e["werk"]), (200, 200, 200), e)
        self.assertEqual(e["nachPruefen"], e["leer"], "Prüfen ersetzt nichts")
        self.assertEqual(e["nachWerk"], e["leer"], "Werkseinstellungen leeren alles")
        self.assertEqual(e["zurueck_rechnung"], self.ergebnis["_rechnung"], "die Sicherung der Web-App rechnet in der anderen Fassung gleich")
        self.assertEqual(e["meldungen"], [], e["meldungen"])

    def test_umzug_fehlerfaelle_aendern_nichts_und_verraten_nichts(self):
        e = self._fall("umzug")
        self.assertEqual(e["nachFehlern"], e["leer"], "nach allen Fehlversuchen ist die App unverändert")
        for name, antwort in e["fehlfaelle"].items():
            with self.subTest(fall=name):
                self.assertEqual(antwort["status"], 400, antwort)
                text = json.dumps(antwort["body"], ensure_ascii=False)
                self.assertNotIn(PASSWORT_UMZUG, text)
                self.assertNotIn("falsch-" + PASSWORT_UMZUG, text)
                self.assertNotIn("Traceback", text)
                self.assertNotIn("sqlite", text.lower().replace("sqlite-", ""))
        self.assertIn("Passwort", e["fehlfaelle"]["zsichFalsch"]["body"]["fehler"], e["fehlfaelle"]["zsichFalsch"])

    def test_drei_geraete_gleichzeitig_konflikt_entfernen_trennen_token(self):
        e = self._fall("koppeln")
        self.assertEqual([x["status"] for x in e["runde1"] + e["runde2"] + e["runde3"]], [200] * 11, "jede Synchronisierung klappt")
        for g in "ABC":
            tage = e["tage1"][g]
            self.assertEqual({d: tage[d] for d in ("2027-03-03", "2027-03-04", "2027-03-05")}, {"2027-03-03": "07:00|", "2027-03-04": "04:00|", "2027-03-05": "03:00|"}, "Tage ohne Streit sind überall da")
            self.assertEqual(tage["2027-03-01"], "08:00|von A, C ergänzt Notiz")
        self.assertEqual(e["stand1"]["B"]["konflikte"], 1, "derselbe Tag in A und B: genau ein Konflikt, nichts still überschrieben")
        self.assertEqual(e["entscheiden"]["status"], 200, e["entscheiden"])
        for g in "ABC":
            self.assertEqual(e["stand2"][g]["konflikte"], 0, f"nach der Entscheidung von B ist bei {g} kein Konflikt mehr offen")
        self.assertEqual(e["tage2"]["A"], e["tage2"]["B"])
        self.assertEqual(e["tage2"]["C"], e["tage2"]["B"])
        self.assertEqual(e["tage2"]["B"]["2027-03-02"], "06:00|B", "die gewählte Fassung gilt")
        self.assertEqual(e["entfernen"]["status"], {"status": 200, "fehler": ""}, e["entfernen"])
        self.assertEqual(e["entfernen"]["dateienNachher"], e["entfernen"]["dateienVorher"] - 1)
        self.assertEqual((e["trennen"]["status"], e["neuKoppeln"]["status"], e["neuKoppeln"]["sync"]["status"]), (200, 200, 200), e)
        self.assertEqual(e["trennen"]["tage"], e["tage2"]["B"], "Trennen löscht keine Einträge")
        self.assertEqual(e["neuKoppeln"]["tage"], e["tage2"]["B"], "Neu koppeln verdoppelt und verliert nichts")
        self.assertEqual(e["abgelaufen"]["status"], 400, e["abgelaufen"])
        self.assertIn("Token", e["abgelaufen"]["fehler"])
        self.assertNotIn(TOKEN_PRUEF, e["abgelaufen"]["fehler"])
        self.assertEqual(e["nachNeuemToken"]["status"], 200, e["nachNeuemToken"])
        for code in ("422", "507"):
            voll = e["repoVoll"][code]
            self.assertEqual(voll["status"], 400, voll)
            self.assertIn(code, voll["fehler"], "die Meldung nennt den Fehler von GitHub")
            self.assertNotIn(TOKEN_PRUEF, voll["fehler"])
        self.assertEqual(e["nachRepoVoll"]["status"], 200, e["nachRepoVoll"])
        self.assertIn("2027-03-11", e["tageSchluss"]["C"], "der Tag, der bei vollem Repo nicht ankam, kam danach an")
        self.assertEqual(e["tageSchluss"]["A"], e["tageSchluss"]["B"], "am Ende auf allen gleiche Daten")
        self.assertEqual(e["tageSchluss"]["C"], e["tageSchluss"]["B"])
        self.assertIn("2027-03-10", e["tageSchluss"]["C"], "die Änderung mit neuem Token kam an")
        for g in "ABC":
            self.assertEqual(e["standSchluss"][g]["konflikte"], 0, g)

    def test_fehlgeschlagenes_update_in_der_ersten_sitzung_zeigt_die_leiste(self):
        e = self._fall("update_erste")
        self.assertTrue(e["weiter"], "die App läuft weiter")
        self.assertIsNotNone(e["leiste"], "Leiste „Das Update ließ sich nicht laden“ fehlt in der ersten Sitzung")
        self.assertIn("ließ sich nicht laden", e["text"])

    def test_lange_sitzung_daten_gleich_nach_neuladen(self):
        e = self._fall("lang")
        self.assertEqual(e["fehlschlaege"], [], e["fehlschlaege"][:3])
        self.assertEqual({d: v for d, v in e["vorNeu"].items()}, {d: _hhmm(v) for d, v in e["erwartet"].items()}, "Stand nach 200 Schritten gleich dem Modell")
        self.assertEqual(e["nachNeu"], e["vorNeu"], "nach Neuladen gleiche Daten")
        self.assertFalse(e["uebrig"], "die Uhr läuft nicht mehr")
        self.assertEqual(e["meldungen"], [], e["meldungen"])


def _ohne_zeit(wert):
    """Antwort ohne Felder, die je Gerät oder je Aufruf anders sind (Zeitstempel, Gerätekennungen, Papierkorb-Nummern)."""
    if isinstance(wert, dict):
        return {k: _ohne_zeit(v) for k, v in wert.items() if k not in ("id", "zeit", "stand", "geloescht_am", "angelegt", "version_nr")}
    if isinstance(wert, list):
        return [_ohne_zeit(v) for v in wert]
    return wert


def _hhmm(text: str) -> str:
    """„H:MM“ oder „HH:MM“ als „HH:MM“."""
    h, m = text.split(":")
    return f"{int(h):02d}:{m}"


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(_ergebnisse(sys.argv[1:]), indent=1, ensure_ascii=False))
    else:
        unittest.main()
