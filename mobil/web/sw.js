"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Dienst-Skript der eigenständigen Web-App. Zwei Aufgaben:
// 1. Alle Programmdateien im Gerät behalten, damit die App ohne Internet startet. Geladen wird nur von der eigenen Adresse.
// 2. Anfragen der Oberfläche („api/…“) nicht ins Netz schicken, sondern an die Seite geben; dort rechnet Python im Gerät (start.js, kern.js).
// VERSION und DATEIEN setzt web_bauen.py ein (Datei -> Kurzform ihrer SHA-256-Summe).
const VERSION = "__VERSION__";
const DATEIEN = __DATEIEN__;
const LAGER = "zeiterfassung-" + VERSION;
const BASIS = new URL("./", self.location.href).pathname;
const NICHT_BEREIT = "Die App ist nicht bereit. Bitte die Seite neu laden.";
const LAGER_LUECKE = "<!doctype html><html lang=de><meta charset=utf-8><meta name=viewport content=\"width=device-width\"><title>Zeiterfassung</title><p style=\"font:1rem system-ui;margin:2rem\">Die App ist unvollständig im Gerät gespeichert und es gibt keine Verbindung. Bitte mit Internet verbinden und die Seite neu laden.</p>";   // fester Text: Der Browser zeigte sonst nur seine Fehlerseite
const WARTEN_MS = 120000;                    // Schreibzugriffe und Anfragen, während der Rechenkern noch lädt (erster Start, rund 9 MB)
const WARTEN_GET_MS = 20000;                 // Lesen bei laufendem Rechenkern: Hängt er, erscheint bald „Neu laden“ statt zwei Minuten nichts
const WARTET = "wartet";                     // Meldung der Seite (start.js): Der Rechenkern lädt noch, die Anfrage wartet zu Recht länger
const FENSTER_TAKT_MS = 1000;                // so oft prüft eine wartende Anfrage, ob ihr Fenster noch da ist
const GLEICHZEITIG = 4;                       // Dateien, die einlagern() zugleich holt: Über HTTP/1.1 reiht der Browser ab sechs je Adresse ein, die Frist liefe dann schon
const KOPF_WARTEN_MS = 15000;                // Netz-Abruf: höchstens so lange bis zur Antwort (Kopf); der Körper darf länger dauern
// Ganzes Einlagern höchstens so lange wie eine Anfrage, während der Rechenkern lädt (WARTEN_MS): Gemessen dauert der erste Start bei 9 Mbit/s rund 18 s
// (doku/messwerte.md, 17,6 MB), 120 s reichen bis rund 1,2 Mbit/s (mit gzip rund 0,6). Langsamer scheitert die Installation, die schon eingelagerten Dateien bleiben im Lager,
// und der nächste Versuch setzt dort fort.
const EINLAGERN_HOECHSTENS_MS = WARTEN_MS;

// Name, unter dem eine Datei im Lager liegt (Pfad plus Kurzsumme).
const lagerName = datei => BASIS + datei + "?h=" + DATEIEN[datei];

// Lädt aus dem Netz mit Zeitlimit nur bis zur Antwort (Kopf): Ein Netz ohne Antwort hängt nicht ewig, der Download großer Dateien
// (Rechenkern, Mobilfunk) wird danach nicht abgebrochen, weil die Frist mit der Antwort endet.
// Ältere WebKit- und Chrome-Fassungen lehnen einen Seitenaufruf mit Zusatzangaben ab (TypeError „navigate mode“): dann ohne Frist wie früher.
async function holen(anfrage, optionen) {
  const ab = new AbortController(), zeit = setTimeout(() => ab.abort(), KOPF_WARTEN_MS);
  try { return await fetch(anfrage, { ...optionen, signal: ab.signal }); }
  catch (e) { if (e instanceof TypeError && anfrage.mode === "navigate") return fetch(anfrage); throw e; }
  finally { clearTimeout(zeit); }
}

// Nur einlagern, was zur Summe aus dem Bau passt: weder eine beschädigte Übertragung noch ein fremder Eintrag im Lager dieser Adresse wird Teil der App.
// Ausnahme Startseite: Schutzprogramme auf dem Rechner (Virenschutz mit Web-Schutz) schreiben in HTML-Seiten hinein; die App ließe sich dort sonst nie einrichten.
async function passt(datei, antwort) {
  if (datei === "index.html") return (await antwort.clone().text()).includes("start.js?v=" + VERSION);   // keine Summe (siehe oben), aber sie muss zu dieser Version gehören
  const summe = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", await antwort.clone().arrayBuffer())), b => b.toString(16).padStart(2, "0")).join("");
  return summe.startsWith(DATEIEN[datei]);
}

// Neue Version: nur geänderte Dateien laden, alle anderen aus dem Lager der alten Version übernehmen (der Rechenkern ist rund 9 MB groß).
// GLEICHZEITIG Dateien zugleich: Der erste Start wartet darauf, bevor der Rechenkern lädt. Scheitert eine, scheitert die Installation wie zuvor.
// Immer aus dem Netz, nie aus dem Lager der alten Version: die Startseite (keine Summe, ein fremder Eintrag wäre nicht zu erkennen) und der Rechenkern
// (unter …/mobil/ trägt seine Antwort die eigene Sicherheitsrichtlinie als Kopf; eine alte Kopie ohne ihn bliebe sonst, solange sich kern.js nicht ändert).
async function einlagern() {
  const IMMER_FRISCH = ["index.html", "kern.js"];   // immer aus dem Netz, siehe oben
  const neu = await caches.open(LAGER), offen = Object.keys(DATEIEN);
  // Lagert eine Datei ein: aus dem alten Lager, wenn der Inhalt stimmt, sonst aus dem Netz; Fehler, wenn sie fehlt oder die Summe nicht passt.
  const eine = async datei => {
    const name = lagerName(datei);
    if (await neu.match(name)) return;
    // aus dem Lager der alten Version, wenn der Inhalt stimmt (außer IMMER_FRISCH)
    let antwort = IMMER_FRISCH.includes(datei) ? null : await caches.match(name);
    let gut = !!antwort && await passt(datei, antwort);
    if (!gut) {
      antwort = await holen(BASIS + (datei === "index.html" ? "" : datei), { cache: "no-cache" });
      if (!antwort.ok) throw new Error("Datei fehlt: " + datei);
      gut = await passt(datei, antwort);
    }
    if (!gut) throw new Error("Prüfsumme stimmt nicht: " + datei);
    await neu.put(name, antwort);
  };
  await Promise.all(Array.from({ length: GLEICHZEITIG }, async () => { while (offen.length) await eine(offen.shift()); }));
}

const WEITER = "weiter";
// Installation: Dateien einlagern. Scheitert das Einlagern, bleibt die alte Version. Die erste Version läuft sofort; eine neue wartet, bis die Person
// „Neu laden“ tippt oder die App neu startet (start.js schickt dann WEITER): Mitten in der Arbeit wechselt nie das Dienst-Skript unter der offenen Seite.
// Einlagern mit Gesamtfrist: holen() begrenzt nur den Kopf; stockt danach ein Körper (Rechenkern über Mobilfunk), hinge die Installation sonst ewig und
// start.js meldete nie etwas. Nach der Frist scheitert sie, start.js meldet dann wie bei jeder gescheiterten Installation.
function einlagernMitFrist() {
  let zeit = 0;
  const frist = new Promise((_, fehler) => { zeit = setTimeout(() => fehler(new Error("Die App wurde nicht rechtzeitig geladen.")), EINLAGERN_HOECHSTENS_MS); });
  return Promise.race([einlagern(), frist]).finally(() => clearTimeout(zeit));
}
self.addEventListener("install", ev => ev.waitUntil(einlagernMitFrist()));
// Nur die Bitte WEITER der eigenen Seite (Nachrichten kommen nur von Fenstern dieser Adresse) übernimmt die wartende Version.
self.addEventListener("message", ev => { if (ev.data === WEITER) self.skipWaiting(); });
// Aktivierung: alte Lager dieser App löschen und offene Seiten übernehmen.
self.addEventListener("activate", ev => ev.waitUntil((async () => {
  for (const name of await caches.keys()) if (/^zeiterfassung-\d/.test(name) && name !== LAGER) await caches.delete(name);   // nur die eigenen (zeiterfassung-<Version>): Unter derselben Adresse hat die Server-Oberfläche ihr Lager „zeiterfassung-oberflaeche“
  await self.clients.claim();
})()));

// Fehlerantwort als JSON, nicht zwischenspeichern.
const jsonAntwort = (status, text) => new Response(JSON.stringify({ fehler: text }), { status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });

// Gibt es das Fenster nicht mehr? Nur wenn beide Wege es nicht kennen und keiner scheitert: Ein Irrtum bräche ein laufendes Speichern ab.
async function fensterWeg(id) {
  try { return !await self.clients.get(id) && !(await self.clients.matchAll({ type: "window", includeUncontrolled: true })).some(f => f.id === id); }
  catch (e) { return false; }
}

// Fragt das Fenster der App über einen eigenen Kanal und wartet auf die Antwort: bei GET der Oberfläche höchstens WARTEN_GET_MS; bei Schreibzugriffen,
// Downloads (Seitenaufruf, z. B. Jahres-PDF, rechnet länger) und solange die Seite WARTET meldet (Rechenkern lädt noch oder ist belegt) höchstens WARTEN_MS.
// Ist das Fenster weg (neu geladen, geschlossen), endet das Warten gleich: Eine neue Version übernimmt erst, wenn hier nichts mehr offen ist, der Start bliebe sonst bis
// zu WARTEN_MS leer oder liefe mit der alten Version (Fund 27.12.2026).
function fragen(fenster, nachricht) {
  return new Promise((ok, fehler) => {
    const kanal = new MessageChannel();
    let zeit = 0;
    const takt = setInterval(async () => { if (await fensterWeg(fenster.id)) ende(() => fehler(new Error("Fenster weg"))); }, FENSTER_TAKT_MS);
    // Beendet das Warten und meldet das Ergebnis.
    const ende = melden => { clearTimeout(zeit); clearInterval(takt); melden(); };
    // Stellt die Frist neu auf ms.
    const frist = ms => { clearTimeout(zeit); zeit = setTimeout(() => ende(() => fehler(new Error("Zeit"))), ms); };
    frist(nachricht.methode === "GET" && !nachricht.navigate ? WARTEN_GET_MS : WARTEN_MS);
    kanal.port1.onmessage = ev => {
      if (ev.data === WARTET) return frist(WARTEN_MS);
      ende(() => ev.data && !ev.data.fehler ? ok(ev.data) : fehler(new Error("Fehler")));
    };
    fenster.postMessage(nachricht, [kanal.port2]);
  });
}

// Beantwortet eine „api/…“-Anfrage nicht aus dem Netz, sondern über das offene Fenster, in dem Python rechnet.
// Nur GET, PUT, POST, DELETE; Seitenaufrufe nur lesend. Von der Antwort kommen nur bekannte Kopfzeilen durch, dazu eine strenge Richtlinie (nichts darf laufen).
async function anPython(ev, pfad) {
  const anfrage = ev.request;
  if (!["GET", "PUT", "POST", "DELETE"].includes(anfrage.method)) return jsonAntwort(405, "Nicht erlaubt");
  // Ein Seitenaufruf hat kein eigenes Fenster und kann von einer fremden Seite kommen (Formular): nur lesen, dann reicht der Download
  if (anfrage.mode === "navigate" && anfrage.method !== "GET") return jsonAntwort(405, "Nicht erlaubt");
  const koerper = anfrage.method === "GET" ? null : await anfrage.arrayBuffer();
  const eigenes = ev.clientId ? await self.clients.get(ev.clientId) : null;
  // Ein Download ist eine neue Seite ohne eigenes Fenster: dann antwortet das offene Fenster der App.
  const fenster = eigenes ? [eigenes] : await self.clients.matchAll({ type: "window" });
  if (!fenster.length) return jsonAntwort(503, NICHT_BEREIT);
  const nachricht = { art: "anfrage", methode: anfrage.method, navigate: anfrage.mode === "navigate", pfad, typ: anfrage.headers.get("Content-Type") || "", koerper };
  try {
    const a = await Promise.any(fenster.map(f => fragen(f, nachricht)));
    const kopf = new Headers();
    for (const [name, wert] of a.kopf) if (["content-type", "content-disposition", "x-version", "cache-control", "x-content-type-options"].includes(name.toLowerCase())) kopf.set(name, wert);
    kopf.set("Content-Security-Policy", "default-src 'none'; sandbox");   // als Seite geöffnet (Download, Kalender) läuft darin nie etwas
    return new Response([204, 304].includes(a.status) ? null : a.koerper, { status: a.status, headers: kopf });
  } catch (e) { return jsonAntwort(503, NICHT_BEREIT); }
}

// Startseite aus dem Lager. Fehlt dort ein Skript der App, muss das Netz da sein (Fehler ohne Netz: dann kommt LAGER_LUECKE), sonst bliebe ein leeres Gerüst ohne Meldung.
async function startseite(lager, anfrage) {
  const da = new Set((await lager.keys()).map(r => { const u = new URL(r.url); return u.pathname + u.search; }));
  if (Object.keys(DATEIEN).some(d => d.endsWith(".js") && !da.has(lagerName(d)))) await holen(BASIS, { cache: "no-store" });
  return await lager.match(lagerName("index.html")) || holen(anfrage);
}

// Jede Anfrage: „api/…“ geht an Python, bekannte Programmdateien kommen aus dem Lager, alles andere wird nicht angefasst.
self.addEventListener("fetch", ev => {
  const url = new URL(ev.request.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith(BASIS)) return;
  const datei = url.pathname.slice(BASIS.length);
  if (datei.startsWith("api/") || datei === "health") return ev.respondWith(anPython(ev, "/" + datei + url.search));
  const name = datei || "index.html";
  if (ev.request.method === "GET" && Object.prototype.hasOwnProperty.call(DATEIEN, name))
    ev.respondWith(caches.open(LAGER).then(l => name === "index.html" && ev.request.mode === "navigate" ? startseite(l, ev.request) : l.match(lagerName(name)).then(a => a || holen(ev.request))).catch(() => ev.request.mode === "navigate"
      ? new Response(LAGER_LUECKE, { status: 503, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } }) : Response.error()));
});
