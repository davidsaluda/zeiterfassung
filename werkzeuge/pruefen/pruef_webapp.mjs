// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Prüfwerkzeug (gehört nicht zur App): prüft die eigenständige Web-App (dist/web) in einem Chrome ohne Fenster, der sich als iPhone ausgibt.
// Vorher: python werkzeuge/bauen/web_bauen.py; python -m http.server 8766 --bind 127.0.0.1 --directory dist/web
// Aufruf: node werkzeuge/pruefen/pruef_webapp.mjs [Adresse]        Vorgabe: http://127.0.0.1:8766
//        node werkzeuge/pruefen/pruef_webapp.mjs [Adresse] --daten <kopie.db> --jahre JJJJ:JJJJ [--druck]
// Arbeitet in einem frischen Browser-Profil mit erfundenen Tagen. Ersetzt nicht die Prüfung am echten iPhone (Safari, Home-Bildschirm, Teilen-Menü).
// Mit --daten (Release-Gate): stellt die Kopie des Prüfdatensatzes (werkzeuge/pruefen/testdaten.py) wieder her und öffnet jede Seite jedes Jahres
// ohne Fehlermeldung und ohne Konsolenfehler; mit --druck stattdessen nur die Druckseiten und je Zeile „Druck <Seite> <Breite> px: N Seiten“ (die Grenzen prüft ablauf_pruefen.py).
import {spawn} from "node:child_process";
import {chromeSchalter} from "./chrome_schalter.mjs";
import {existsSync, mkdtempSync, readFileSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {chromeAnschluss} from "./chrome_anschluss.mjs";

const ARG = process.argv.slice(2), wert = name => ARG.includes(name) ? ARG[ARG.indexOf(name) + 1] : "";
const DATEN = wert("--daten"), JAHRE = wert("--jahre").split(":").map(Number), DRUCK = ARG.includes("--druck");
const adresse = ARG.find((a, i) => !a.startsWith("--") && !ARG[i - 1]?.startsWith("--")) || "http://127.0.0.1:8766";
if (DATEN && !(JAHRE[0] >= 1970 && JAHRE[1] >= JAHRE[0])) { console.error("--daten braucht --jahre JJJJ:JJJJ."); process.exit(2); }
// Druckseiten (Monat, Jahr, Urlaub, Woche mit dem Gleitzeit-Verlauf) im letzten Jahr des Datensatzes.
const DRUCK_SEITEN = () => [`monat/${JAHRE[1]}/3`, `jahr/${JAHRE[1]}`, `urlaub/${JAHRE[1]}`, `woche/${JAHRE[1]}/10`];
const DRUCK_BREITEN = [1280, 390];
const A4 = {paperWidth: 8.27, paperHeight: 11.69, printBackground: false};
if (!["127.0.0.1", "localhost", "[::1]"].includes(new URL(adresse).hostname)) { console.error("Nur gegen eine Adresse auf diesem Rechner (127.0.0.1): Das Werkzeug schaltet die Demo ein bzw. schreibt Prüfdaten."); process.exit(2); }
const BROWSER = [process.env.CHROME, "C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/chromium", "/usr/bin/google-chrome"].find(p => p && existsSync(p));
if (!BROWSER) { console.error("Kein Chrome oder Edge gefunden (Umgebungsvariable CHROME setzen)."); process.exit(2); }
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1";
const PROFIL = mkdtempSync(join(tmpdir(), "pruef-"));
const warte = ms => new Promise(r => setTimeout(r, ms));
const chrome = spawn(BROWSER, chromeSchalter(PROFIL), {stdio: "ignore"});

let ws, nr = 0, gut = 0;
const offen = new Map(), fehler = [];
const cdp = (method, params = {}) => new Promise((ok, nein) => {
  const id = ++nr, zeit = setTimeout(() => { offen.delete(id); nein(new Error(`Chrome antwortet nicht (${method}).`)); }, 60000);   // abgestürzter Browser: melden statt hängen
  offen.set(id, {ok: w => { clearTimeout(zeit); ok(w); }, nein: f => { clearTimeout(zeit); nein(f); }});
  ws.send(JSON.stringify({id, method, params}));
});
const js = async text => { const r = await cdp("Runtime.evaluate", {expression: text, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const pruefe = (name, ok, ist = "") => { if (ok) gut++; else fehler.push(`${name}${ist === "" ? "" : " (ist: " + ist + ")"}`); };
const HOLEN = `var holen = (m, p, k) => fetch(p, {method: m, headers: k ? {"Content-Type": "application/json"} : {}, body: k ? JSON.stringify(k) : undefined}).then(async r => [r.status, r.headers.get("Content-Type")?.includes("json") ? await r.json() : new Uint8Array(await r.arrayBuffer())]);`;
// Seite neu laden und warten, bis der Rechenkern läuft und die Oberfläche steht.
async function laden(seite) {
  await cdp("Page.navigate", {url: `${adresse}/?n=${Date.now()}#/${seite}`});
  for (let i = 0; i < 60; i++) { await warte(500); if (await js(`!document.getElementById("start") && !!document.querySelector("#inhalt .card")`)) return; }
  throw new Error("Die Web-App startet nicht: " + await js(`document.getElementById("start-text")?.textContent || ""`));
}
const text = () => js(`document.querySelector("#inhalt").innerText`);
// Wartet, bis ein Teil erscheint, den die Seite erst nach weiteren Anfragen an den Rechenkern zeichnet (sonst liest die Prüfung zu früh).
async function warteAuf(wahl) {
  for (let i = 0; i < 60; i++) { if (await js(`!!document.querySelector(${JSON.stringify(wahl)})`)) return; await warte(250); }
  throw new Error("Erscheint nicht: " + wahl);
}

try {
  const cport = await chromeAnschluss(PROFIL);
  for (let i = 0; i < 50 && !ws; i++) {
    try {
      const tab = (await (await fetch(`http://127.0.0.1:${cport}/json`)).json()).find(t => t.type === "page");
      if (tab) { ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise((ok, nein) => { ws.onopen = ok; ws.onerror = nein; }); }
    } catch { ws = undefined; }
    if (!ws) await warte(200);
  }
  if (!ws) throw new Error("Chrome antwortet nicht.");
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) { const o = offen.get(m.id); offen.delete(m.id); m.error ? o.nein(new Error(m.error.message)) : o.ok(m.result); return; }
    if (m.method === "Runtime.exceptionThrown") fehler.push("Konsole: " + (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text));
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error" && !/favicon|wiederherstellen/.test(m.params.entry.url || "")) fehler.push(`Konsole: ${m.params.entry.text} ${m.params.entry.url || ""}`);
  };
  for (const d of ["Runtime", "Log", "Page"]) await cdp(d + ".enable");
  await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 1, mobile: true});
  await cdp("Emulation.setUserAgentOverride", {userAgent: IPHONE, platform: "iPhone"});

  await laden("start");
  const version = await js(`${HOLEN} holen("GET", "api/version").then(a => a[1])`);
  if (version.plattform !== "browser") throw new Error("Nur gegen die eigenständige Web-App (dist/web): Die Prüfung schreibt Tage und stellt eine Sicherung wieder her.");
  pruefe("Plattform browser", true);
  if (DATEN) await mitDaten(); else await leer();
  console.log(`Web-App ${version.version}: ${gut} in Ordnung, ${fehler.length} Fehler`);
  fehler.forEach(f => console.log("  " + f));
  process.exitCode = fehler.length ? 1 : 0;
} finally {
  try { ws && ws.close(); } catch { /* schon zu */ }
  chrome.kill();
  await warte(500); try { rmSync(PROFIL, {recursive: true, force: true}); } catch { /* Chrome hält noch Dateien: bleibt im Temp-Ordner */ }
}

// Seite über die Adresse zeigen, ohne neu zu laden (der Rechenkern bleibt geladen); wartet, bis zeigen() den Inhalt ersetzt hat (Merker weg).
async function zeigeSeite(seite) {
  await js(`(() => { const m = document.createElement("i"); m.id = "pruef-alt"; document.querySelector("#inhalt").append(m); location.hash = "#/${seite}"; return 1; })()`);
  for (let i = 0; i < 240; i++) {
    await warte(250);
    if (await js(`!document.getElementById("pruef-alt") && !!document.querySelector("#inhalt .card, #inhalt .fehler")`)) return;
  }
  throw new Error("Seite erscheint nicht: " + seite);
}
// Die Seiten mit Daten: je Jahr die Jahresseiten und eine Woche, im letzten Jahr jeder Monat, dazu die Seiten ohne Jahr.
function datenSeiten() {
  const seiten = ["horest", "export", "sicherung", "sync", "einstellungen", "hilfe", "suche", "monatsnachweis"];   // die Übersicht hat laden() schon gezeigt
  for (let j = JAHRE[0]; j <= JAHRE[1]; j++) seiten.push(...["jahr", "urlaub", "krank", "steuer", "sondertage"].map(s => `${s}/${j}`), `woche/${j}/10`, `monat/${j}/1`);
  for (let m = 2; m <= 12; m++) seiten.push(`monat/${JAHRE[1]}/${m}`);
  return seiten;
}
// Seitenzahl des PDFs, das Chrome aus der gezeigten Seite druckt (Medium print, A4).
async function druckSeitenzahl() {
  const pdf = Buffer.from((await cdp("Page.printToPDF", A4)).data, "base64").toString("latin1");
  return (pdf.match(/\/Type\s*\/Page(?!s)/g) || []).length;
}
// Release-Gate mit dem Prüfdatensatz: wiederherstellen, dann jede Seite ohne Fehlermeldung (Konsolenfehler sammelt ws.onmessage) und ohne
// Überlauf bei 390 px; mit --druck nur die Seitenzahlen der Druckseiten.
async function mitDaten() {
  const daten = readFileSync(DATEN).toString("base64");
  const s = await js(`${HOLEN} holen("POST", "api/sicherung/wiederherstellen", {bestaetigt: true, daten: ${JSON.stringify(daten)}}).then(a => a[0])`);
  pruefe("Prüfdatensatz wiederhergestellt", s === 200, s);
  // Monatsnachweis ab Werk nur bei „Nur Büro“ (16.12.2026): eingeschaltet, sonst landet seine Seite still auf der Übersicht und bleibt ungeprüft
  const an = await js(`${HOLEN} holen("GET", "api/konfig").then(a => holen("PUT", "api/konfig", {modus: "ueberall", werte: {module_aus: a[1].werte.module_aus.filter(m => m !== "monatsnachweis")}})).then(a => a[0])`);
  pruefe("Monatsnachweis eingeschaltet", an === 200, an);
  await laden("start");
  const tage = await js(`${HOLEN} holen("GET", "api/monat/${JAHRE[1]}/3").then(a => (a[1].tage || []).filter(t => t.ho || t.dst).length)`);
  pruefe(`Daten da (März ${JAHRE[1]} mit Tagen)`, tage > 0, tage);
  pruefe("start: ohne Fehlermeldung", !(await js(`!!document.querySelector("#inhalt .fehler[role=alert]")`)));
  if (DRUCK) {
    for (const breite of DRUCK_BREITEN) {
      await cdp("Emulation.setDeviceMetricsOverride", {width: breite, height: 900, deviceScaleFactor: 1, mobile: breite < 700});
      for (const seite of DRUCK_SEITEN()) {
        await zeigeSeite(seite);
        const n = await druckSeitenzahl();
        console.log(`Druck ${seite.split("/")[0]} ${breite} px: ${n} ${n === 1 ? "Seite" : "Seiten"}`);
      }
    }
    return;
  }
  for (const seite of datenSeiten()) {
    await zeigeSeite(seite);
    const meldung = await js(`document.querySelector("#inhalt .fehler[role=alert]")?.textContent || ""`);
    pruefe(`${seite}: ohne Fehlermeldung`, !meldung, meldung);
    const ueber = await js(`Math.max(document.documentElement.scrollWidth, innerWidth) - 390`);
    pruefe(`${seite}: kein Überlauf bei 390 px`, ueber <= 1, ueber);
  }
}

// Leere App (Erststart): Bänder, Tag speichern, Sicherung und Synchronisieren über Dateien, Neustart, Überlauf je Breite, Synchronisieren mit dem Server.
async function leer() {
  pruefe("Band „Als App ablegen“ am iPhone im Tab", (await text()).includes("Als App ablegen"));
  pruefe("leere App: noch kein Sicherungs-Band", !(await text()).includes("nicht gesichert") && !(await text()).includes("Noch nie gesichert"));

  pruefe("Tag speichern", (await js(`${HOLEN} holen("PUT", "api/tag", {datum: "2027-02-01", ho: "8:00", dst: "", art: "", notiz: ""}).then(a => a[0])`)) === 200);
  await laden("start");
  await warteAuf("#sichern-band");                            // unter Last zeichnet die Startseite das Band später
  pruefe("Band „Noch nie gesichert“", (await text()).includes("Noch nie gesichert"));
  await js(`localStorage.setItem((o => o === "/" ? "" : o)(location.pathname.replace(/[^/]*$/, "")) + "ho_gesichert", new Date(Date.now() - 61 * 864e5).toISOString()); 1`);
  await laden("start");
  await warteAuf("#sichern-band");
  pruefe("Band „Seit 61 Tagen nicht gesichert“", (await text()).includes("Seit 61\u00a0Tagen nicht gesichert"));
  await laden("sicherung");
  await warteAuf("#hs-meldung");
  const exp = await text();
  pruefe("Sicherung: Karte „Verschlüsselte Sicherung“", /Verschlüsselte Sicherung/i.test(exp));
  pruefe("Sicherung: kein Sicherungs-Band auf der Sicherungsseite", !exp.includes("Seit 8\u00a0Tagen nicht gesichert"));
  await laden("hilfe");
  // textContent statt innerText: die Gruppen der Hilfe sind ab Werk zugeklappt (23.11.2026), ihr Inhalt zählt trotzdem
  pruefe("Hilfe: Eintrag „Web-App ohne Server“", (await js(`document.querySelector("#inhalt").textContent`)).includes("Web-App ohne Server"));

  // Verschlüsselte Sicherung als Datei und zurück (im Browser, mit dem echten Rechenkern und dem echten Speicher)
  const rund = await js(`${HOLEN} (async () => {
    const aus = {};
    aus.passwort = (await holen("POST", "api/handysicherung/passwort", {passwort: "pruef-passwort-1"}))[0];
    const [s, stand] = await holen("POST", "api/handysicherung/jetzt", {});
    aus.jetzt = s; const name = stand.sicherungen[0].name;
    const [sd, datei] = await holen("GET", "api/handysicherung/datei/" + name);
    aus.datei = sd; aus.kennung = new TextDecoder().decode(datei.slice(0, 8)); aus.lesbar = new TextDecoder("latin1").decode(datei).includes("SQLite format");
    await holen("PUT", "api/tag", {datum: "2027-02-01", ho: "1:00", dst: "", art: "", notiz: ""});
    let b = ""; for (const z of datei) b += String.fromCharCode(z);
    const hoch = {bestaetigt: true, daten: btoa(b), passwort: "pruef-passwort-1"};
    aus.falsch = (await holen("POST", "api/handysicherung/wiederherstellen", {...hoch, passwort: "falsches-passwort"}))[0];
    aus.zurueck = (await holen("POST", "api/handysicherung/wiederherstellen", hoch))[0];
    aus.ho = (await holen("GET", "api/monat/2027/2"))[1].tage[0].ho;
    const [sa, ab] = await holen("POST", "api/abgleich/jetzt", {});       // Synchronisieren über Dateien: eigene Datei entsteht und lässt sich abholen
    aus.sync = sa + " " + (ab.letzter && ab.letzter.ok);
    aus.abDatei = new TextDecoder().decode((await holen("GET", "api/abgleich/datei"))[1].slice(0, 8));
    return aus;
  })()`);
  pruefe("Passwort festlegen", rund.passwort === 200, rund.passwort);
  pruefe("Sicherung erstellen", rund.jetzt === 200, rund.jetzt);
  pruefe("Sicherungsdatei abholen, verschlüsselt", rund.datei === 200 && rund.kennung === "ZEITSICH" && !rund.lesbar, `${rund.datei} ${rund.kennung}`);
  pruefe("Wiederherstellen mit falschem Passwort abgelehnt", rund.falsch === 400, rund.falsch);
  pruefe("Wiederherstellen aus der Datei", rund.zurueck === 200 && rund.ho === "08:00", `${rund.zurueck} ${rund.ho}`);

  pruefe("Synchronisieren: eigene Datei erstellt und verschlüsselt abholbar", rund.sync === "200 true" && rund.abDatei === "ZEITSICH", `${rund.sync} ${rund.abDatei}`);
  await laden("sync");
  pruefe("Synchronisieren: Karte mit Gerätezahl", /\b\d+ Geräte?\b|Geräte beim Synchronisieren/.test(await js(`document.querySelector("#sync-karte")?.innerText || ""`)));   // eingerichtet in der Statuszeile
  pruefe("Synchronisieren: Karte mit Datei-Knöpfen", (await text()).includes("Meine Sync-Datei speichern") && (await text()).includes("Datei eines anderen Geräts einlesen"));
  await laden("start");                                       // Neustart: Daten bleiben im Gerät
  pruefe("Daten nach Neustart noch da", (await js(`${HOLEN} holen("GET", "api/monat/2027/2").then(a => a[1].tage[0].ho)`)) === "08:00");
  for (const breite of [375, 430, 768, 1280]) {
    await cdp("Emulation.setDeviceMetricsOverride", {width: breite, height: 900, deviceScaleFactor: 1, mobile: breite < 700});
    for (const seite of ["export", "sicherung", "sync", "einstellungen"]) {
      await laden(seite);
      const ueber = await js(`Math.max(document.documentElement.scrollWidth, innerWidth) - ${breite}`);   // am Handy wächst innerWidth bei Überlauf mit
      pruefe(`kein Überlauf bei ${breite} px (${seite})`, ueber <= 1, ueber);
    }
  }
  // Kommt die Web-App von einem Server (…/mobil), synchronisiert sie selbst mit dessen Ablage. Dieser Teil schreibt auch auf den Server: nur gegen einen
  // lokalen Server mit Wegwerf-Daten laufen lassen (HO_DATEN in einen Temp-Ordner, HO_WEBAPP=dist/web).
  if (await js(`location.pathname.length > 1 && fetch("../api/ablage").then(r => r.ok && r.headers.get("Content-Type").includes("json"), () => false)`)) {
    await cdp("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 1, mobile: true});
    await laden("start");
    const netz = await js(`${HOLEN} (async () => {
      const aus = {}, ablage = () => fetch("../api/ablage").then(r => r.json()).then(d => d.dateien.map(x => x.name));
      const server = (m, p, k) => fetch("../api/" + p, {method: m, headers: {"Content-Type": "application/json"}, body: JSON.stringify(k)}).then(r => r.status);
      // ohne Sync-Passwort am Server nimmt die Ablage nichts an (Server-Fund 16, 09.12.2026): erst dort festlegen (eigenes Salz), dann die App
      aus.serverPw = await server("POST", "abgleich/passwort", {passwort: "pruef-passwort-1"});
      aus.app = !!(await netzSync("pruef-passwort-1"));
      const eigene = /filename="([^"]+)"/.exec((await fetch("api/abgleich/datei")).headers.get("Content-Disposition"))[1];
      aus.oben = (await ablage()).includes(eigene);
      // der Server als zweites Gerät: eigener Tag, Synchronisieren; danach holt die App seinen Tag
      aus.serverTag = await server("PUT", "tag", {datum: "2027-03-01", ho: "6:30", dst: "", art: "", notiz: "vom Server"});
      aus.serverAb = await server("POST", "abgleich/jetzt", {passwort: "pruef-passwort-1"});
      aus.zwei = (await ablage()).length;
      await netzSync("pruef-passwort-1");
      aus.geholt = (await holen("GET", "api/monat/2027/3"))[1].tage[0].ho;
      aus.serverHat = await fetch("../api/monat/2027/2").then(r => r.json()).then(d => d.tage[0].ho);
      return aus;
    })()`);
    pruefe("Server: App synchronisiert selbst, eigene Datei liegt in der Ablage", netz.app && netz.oben, JSON.stringify(netz));
    pruefe("Server: synchronisiert als Gerät (Passwort, Tag, Synchronisieren)", netz.serverPw === 200 && netz.serverTag === 200 && netz.serverAb === 200 && netz.zwei === 2, JSON.stringify(netz));
    pruefe("Server → App: Tag des Servers kommt in der App an", netz.geholt === "06:30", netz.geholt);
    pruefe("App → Server: Tag der App steht auf dem Server", netz.serverHat === "08:00", netz.serverHat);
  }
}
