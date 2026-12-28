"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// ---- grundlage.js ----
"use strict";
const ARTEN = {"": "–", urlaub: "Erholungsurlaub", angespart: "Angesparter Urlaub", gleittag: "Gleittag", krank: "Krank",
  krank_attest: "Krank mit Attest", krank_dienst: "Krank im Dienst", elternzeit: "Elternzeit", familientag: "Familientag", freizeit: "Freizeitausgleich",
  sonderurlaub_tag: "Sonderurlaub", kind_krank: "Kind krank", dienstbefreiung_tag: "Dienstbefreiung"};
const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
const $ = s => document.querySelector(s);
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const dateiNameAmStueck = name => String(name).replace(/(\d)-(?=\d)/g, "$1\u2011");
const kl = (name, ...args) => `data-klick="${name}"` + (args.length ? ` data-arg="${esc(JSON.stringify(args))}"` : "");
let ZEIT_VERSATZ = null;
function versatzMerken(antwort) {
  if (Number.isFinite(antwort?.versatz_min)) ZEIT_VERSATZ = {min: antwort.versatz_min, wechsel: antwort.versatz_wechsel || null};
}
function wanduhrVersatz(jetzt = new Date()) {
  const v = ZEIT_VERSATZ;
  return !v ? null : v.wechsel && jetzt.getTime() >= v.wechsel[0] ? v.wechsel[1] : v.min;
}
function wanduhr(jetzt = new Date()) {
  const dienst = wanduhrVersatz(jetzt);
  const abstand = dienst === null ? 0 : dienst + jetzt.getTimezoneOffset();   // Minuten, um die die Wanduhr des Dienstes vor der des Browsers liegt
  return abstand ? new Date(jetzt.getTime() + abstand * 60000) : jetzt;
}
function wanduhrAbweichung() {
  const v = wanduhrVersatz();
  return v === null || v === -new Date().getTimezoneOffset() ? null : v;
}
function wandZeitpunkt(text) {
  const v = wanduhrAbweichung();
  return v === null ? Date.parse(text) : Date.parse(`${text}${v < 0 ? "-" : "+"}${pad(Math.floor(Math.abs(v) / MINUTEN_JE_STUNDE))}:${pad(Math.abs(v) % MINUTEN_JE_STUNDE)}`);
}
const heute = wanduhr();
function heuteNachziehen(jetzt = wanduhr()) {
  if (jetzt.toDateString() === heute.toDateString()) return false;
  heute.setTime(jetzt.getTime());
  return true;
}
let KONFIG = {ho_grenze: 80, gleittage_max: 20, familientage_max: 10, fasching_std: 4, bundesland: "BY", heiligabend_frei: true, silvester_frei: true, wochenstunden: 40, arbeitstage: "Mo,Di,Mi,Do,Fr", pausen: [[360, 30]], urlaub_tage: 30, zutun_sicherung_tage: 60, sicherung_rot_tage: 180, zutun_saldo_grenze: 40, zutun_saldo_minus: 40, kind_krank_dienst: "gesetzlich", dienstverhaeltnis: "angestellt", zusatzurlaub_art: "keiner", zusatzurlaub_tage: 0, elternzeit_kuerzen: false, zeitformat: "hhmm"};
let jahr = heute.getFullYear(), monat = heute.getMonth() + 1;
const ORT = location.pathname.replace(/[^/]*$/, ""), EIGEN = ORT === "/" ? "" : ORT;
const OHNE_COOKIE = !!document.body?.dataset.skripte;
const KEKS_SPEICHER = "keks_";                // Vorsilbe dieser Einstellungen im Speicher der Web-App; start.js liest dieselbe
const KEKS_DAUER_S = 31536000;                // ein Jahr
const speicher = {
  l(k, v) { try { return localStorage.getItem(EIGEN + k) ?? v; } catch (e) { return v; } },
  s(k, v) { try { localStorage.setItem(EIGEN + k, v); } catch (e) {} }
};
const FEHLER_SPEICHER = "ho_fehlerprotokoll", FEHLER_MAX = 50, FEHLER_TEXT_MAX = 160, SERVERFEHLER_AB = 500, FEHLER_SKRIPT = "Skriptfehler";
const FEHLER_FILTER = [
  [/\bfile:\/\/[^,;'"()]*/gi, "[Pfad]"],                              // Pfade dürfen Leerzeichen enthalten: bis Komma, Klammer oder Anführungszeichen
  [/\b[a-z][a-z0-9+.-]*:\/\/[^\s'"()]+/gi, m => { const n = m.split(/[?#]/)[0].split("/").pop(); return /^[\w-]+\.(js|css|html|mjs)$/.test(n) ? n : "[Adresse]"; }],   // Skript-Adresse: nur der Dateiname
  [/[^\s@'"()]+@[^\s@'"()]+/g, "[Mail]"],
  [/\b\d{1,3}(\.\d{1,3}){3}\b/g, "[Adresse]"],                       // IP-Adresse ohne Schema (vor den Datumsmustern)
  [/\b[A-Za-z]:[\\/][^,;'"()]*/g, "[Pfad]"],
  [/\\\\[^,;'"()]*/g, "[Pfad]"],                                     // Netzwerkpfad: zwei Backslashes, Rechner, Freigabe
  [/(^|[\s(=])\.{1,2}[\\/][^,;'"()]*/g, "$1[Pfad]"],                // relativer Pfad ./… oder ..\…
  [/(^|[\s(=])\/[^,;'"()]*/g, "$1[Pfad]"],
  [/"[^"]*"|'[^']*'|„[^“”]*[“”]|«[^»]*»/g, "[Text]"],
  [/\d{4}-\d{2}-\d{2}(T[\d:.]+Z?)?/g, "[Datum]"],
  [/\b\d{1,2}\.\d{1,2}\.(\d{2,4})?/g, "[Datum]"],
  [/\b\d{1,4}:\d{2}(:\d{2})?\b/g, "[Zeit]"],                         // auch Summen wie 1701:54
  [/[A-Za-z0-9_+/=-]{20,}/g, "[Schlüssel]"]
];
const fehlerBereinigen = t => FEHLER_FILTER.reduce((s, [muster, ersatz]) => s.replace(muster, ersatz), String(t ?? "")).replace(/\s+/g, " ").trim().slice(0, FEHLER_TEXT_MAX);
const fehlerSeite = h => { const s = String(h ?? "").replace(/^#\/?/, "").split("/")[0] || "start"; return /^[a-z]{1,20}$/.test(s) ? s : ""; };
function fehlerListe() {
  try { const l = JSON.parse(speicher.l(FEHLER_SPEICHER, "[]")); return Array.isArray(l) ? l.filter(e => e && typeof e === "object" && !Array.isArray(e)) : []; } catch (e) { return []; }
}
function fehlerMerken(text) {
  try {
    const eintrag = {zeit: new Date().toISOString(), seite: fehlerSeite(location.hash), text: fehlerBereinigen(text), version: APP_VERSION || GELADEN, fassung: PLATTFORM};
    const alt = fehlerListe(), gleich = alt[0]?.text === eintrag.text && alt[0]?.seite === eintrag.seite;
    speicher.s(FEHLER_SPEICHER, JSON.stringify([eintrag, ...alt.slice(gleich ? 1 : 0)].slice(0, FEHLER_MAX)));
  } catch (e) {}                                                     // das Protokoll selbst darf nie einen weiteren Fehler auslösen
}
window.addEventListener("error", e => fehlerMerken(e.message || FEHLER_SKRIPT));
window.addEventListener("unhandledrejection", e => { if (!e.reason?.status && !e.reason?.ohneNetz) fehlerMerken(e.reason?.message || FEHLER_SKRIPT); });

const KEINE_VERBINDUNG = "Keine Verbindung zur App. Deine Eingabe ist nicht gespeichert. Bitte die Verbindung prüfen und es noch einmal versuchen.";
const ANTWORT_UNLESBAR = "Die Antwort der App war unvollständig. Ob deine Eingabe gespeichert wurde, ist unklar. Bitte die Seite neu laden und nachsehen.";   // Schreibzugriff: nie ein stiller Erfolg ohne Beleg
const KEINE_VERBINDUNG_LADEN = "Keine Verbindung zur App. Die Seite lässt sich gerade nicht laden. Bitte die Verbindung prüfen und es noch einmal versuchen.";   // Lesen: es ging keine Eingabe verloren
const GELADEN = ((document.querySelector('script[src*="?v="]') || {}).src || "").split("v=")[1] || "";
let SCHREIBEN_OFFEN = 0;                                                // Schreibzugriffe, deren Antwort noch aussteht
let NEUE_VERSION = false, PLATTFORM = "server", FERN = false, KONFLIKTE = 0, OHNE_NETZ = false;
const MIT_SYNC = ["desktop", "android", "browser", "server"];  // die eigenständige Web-App („browser“) hat keinen Cloud-Ordner: Dort tauscht die Person die Sync-Dateien selbst aus
const KOPF_DIENST = "X-Zeiterfassung-Anmeldedienst", DIENST_ANMELDUNG = "anmeldung";
const RUECKGAENGIG_ENDE = "/rueckgaengig/ende";                      // läuft von selbst, wenn der Rückgängig-Hinweis abläuft: speichert keine Eingabe
const VORSCHAU_ENDE = "/vorschau";                                    // POST …/vorschau rechnet nur (Regeln, Planung, Krank): speichert keine Eingabe
function eingabeGespeichert() {
  delete $("#inhalt").dataset.geaendert;
}
async function api(methode, pfad, body) {
  let r;
  const schreibt = methode !== "GET";
  const speichert = schreibt && !pfad.startsWith("/abgleich") && pfad !== RUECKGAENGIG_ENDE && !pfad.endsWith(VORSCHAU_ENDE);   // Sync, Ende von Rückgängig und Vorschau speichern keine Eingabe
  if (schreibt && globalThis.document?.body?.dataset.vorschau !== undefined) throw new Error(VORSCHAU_SPERRE);
  if (schreibt) SCHREIBEN_OFFEN++;                                   // „Neu laden“ wartet darauf (neuLaden)
  const eigeneVorher = speichert ? EIGENE_AENDERUNG_BIS : 0;        // bei Ablehnung zurück: ein eben gespeicherter eigener Stand bleibt eigen (kein Band „Neuer Stand“)
  const eigeneZurueck = () => { if (speichert && EIGENE_AENDERUNG_BIS === Infinity) EIGENE_AENDERUNG_BIS = eigeneVorher; };
  if (speichert) EIGENE_AENDERUNG_BIS = Infinity;                    // schon vor der Antwort: Die Warte-Route meldet den neuen Stand womöglich früher
  try { r = await fetch("api" + pfad, {method: methode, headers: {"Content-Type": "application/json"}, body: body ? JSON.stringify(body) : undefined}); }
  catch (x) { eigeneZurueck(); const e = new Error(schreibt ? KEINE_VERBINDUNG : KEINE_VERBINDUNG_LADEN); e.ohneNetz = true; throw e; }   // der Browser meldet hier nur englische Technik („Failed to fetch“)
  finally { if (schreibt) SCHREIBEN_OFFEN--; }
  const person = r.headers.get("X-Zeiterfassung-Person");          // nur hinter dem Anmeldedienst (Anmeldung auf der NAS)
  if (person) abmeldenKnopf(person);
  if (person) ADMIN = r.headers.get("X-Zeiterfassung-Admin") === "1";   // nur Anzeige: jede Admin-Aktion prüft der Anmeldedienst selbst
  const benutzer = r.headers.get("X-Zeiterfassung-Benutzer");      // Anmeldename beim Anmeldedienst (in der Karte „Person“ änderbar)
  if (benutzer && !BENUTZER) { try { BENUTZER = decodeURIComponent(benutzer); } catch (e) { BENUTZER = benutzer; } }
  const mail = r.headers.get("X-Zeiterfassung-Mail");              // E-Mail-Adresse zum Anmelden, nur wenn gesetzt (Karte „Person“)
  if (person) { try { MAIL = mail ? decodeURIComponent(mail) : ""; } catch (e) { MAIL = mail; } }   // jede Antwort, damit eine geänderte oder entfernte Adresse sofort gilt
  const version = r.headers.get("X-Version");
  if (version && GELADEN && version !== GELADEN && !NEUE_VERSION) neueVersionMelden();
  let unlesbar = false;
  const d = await r.json().catch(() => { unlesbar = true; return {}; });
  if (r.status >= SERVERFEHLER_AB && r.status !== NICHT_BEREIT_STATUS) fehlerMerken(`Serverfehler ${r.status} bei ${methode} ${pfad.split(/[/?]/)[1] || ""}`);   // nie der Text des Dienstes, nur Status und Bereich
  if (!r.ok) {
    eigeneZurueck();
    const e = new Error(d.fehler || ("Fehler " + r.status)); e.status = r.status; e.kennung = d.kennung; e.stand = d.stand; e.uebernommen = d.uebernommen || 0;                   // Status für Rückfragen (409 beim Koppeln)
    e.anmelden = r.status === 401 && r.headers.get(KOPF_DIENST) === DIENST_ANMELDUNG;               // Anmeldung abgelaufen: die Fehlerseite führt zur Anmeldung
    if (e.uebernommen) uebernommenZeigen();                                                         // Stand der anderen Geräte ist schon da, nur das Hochladen scheiterte
    throw e;
  }
  if (unlesbar && schreibt) { eigeneZurueck(); throw new Error(ANTWORT_UNLESBAR); }
  if (pfad === "/stempel") versatzMerken(d);
  if (methode !== "GET" && !pfad.startsWith("/abgleich")) syncBald();
  if (speichert) { eingabeGespeichert(); EIGENE_AENDERUNG_BIS = Date.now() + EIGENE_GILT_MS; }
  return d;
}
const COOKIE_SICHER = location.protocol === "https:" ? "; Secure" : "";
function einstellungKeks(name, wert) {
  if (OHNE_COOKIE) return speicher.s(KEKS_SPEICHER + name, wert);
  document.cookie = name + "=" + wert + "; path=" + ORT + "; SameSite=Lax; max-age=" + (wert ? KEKS_DAUER_S : 0) + COOKIE_SICHER;
}
const NAME_START = "Live-Stand";
const NOTIZ_MAX = 300;                                              // Zeichen einer Anmerkung, wie regeln.NOTIZ_MAX (der Dienst schneidet den Rest ab)
const NAMEN = {start: NAME_START, tag: "Tag", monat: "Monat", woche: "Woche", horest: "HO-Spielraum", jahr: "Jahresübersicht", urlaub: "Urlaub & Gleittage", krank: "Krankmeldungen", steuer: "Homeoffice-Übersicht", export: "Export & Auswertung", sicherung: "Sicherung", sync: "Synchronisieren", einstellungen: "Einstellungen", hilfe: "Hilfe"};
const HANDY_NAV = ["start", "zeit", "+", "homeoffice", "abwesenheit"];   // Bereiche der Tableiste (Entscheidung 19.11.2026); die übrigen stehen hinter „Menü“
const TEILEN_MIME = {pdf: "application/pdf", docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", csv: "text/csv", json: "application/json", ics: "text/calendar", db: "application/octet-stream",
  zsich: "application/octet-stream"};
const ANSEHEN = "?ansehen=1";
function teilenMoeglich() {
  try { return !!(navigator.share && navigator.canShare && navigator.canShare({files: [new File(["x"], "x.txt", {type: "text/plain"})]})); } catch (e) { return false; }
}
const amHandy = () => /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
const MELDUNG_APP_OHNE_TEILEN = "Dieses Gerät kann aus dieser Ansicht keine Dateien weitergeben. Speichern geht hier deshalb nicht.";
const MELDUNG_IM_BROWSER = " Öffne die Zeiterfassung dazu im Browser.";
function alsApp() { try { return amHandy() && (navigator.standalone === true || window.matchMedia("(display-mode: standalone)").matches); } catch (e) { return false; } }
function teilenAn() { try { return alsApp() || localStorage.getItem(EIGEN + "ho_teilen") === "1"; } catch (e) { return false; } }
async function dateiTeilen(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).fehler || "Fehler " + r.status);
  const ext = url.split("?")[0].split(".").pop().toLowerCase();
  const m = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "");
  const name = m ? m[1] : "Zeiterfassung." + ext;
  const datei = new File([await r.blob()], name, {type: TEILEN_MIME[ext] || r.headers.get("Content-Type") || "application/octet-stream"});
  await navigator.share({files: [datei]});                       // ohne Titel: iOS legt ihn bei „In Dateien sichern“ sonst als zweite Datei (.txt) neben die PDF
}
function pdfName(url) {                                              // derselbe Name, den der Server beim Herunterladen vorschlägt
  const n = url.split("?")[0].match(/monatsnachweis\/(\d{4})\/(\d{1,2})(\/mit-zeiten)?\.pdf$/);
  if (n) return `Zeiterfassung-Monatsnachweis-${n[1]}-${n[2].padStart(2, "0")}${n[3] ? "-mit-Zeiten" : ""}.pdf`;
  const m = url.match(/monat\/(\d{4})\/(\d{1,2})\.pdf$/), s = url.match(/steuer\/(\d{4})\.pdf$/), j = url.match(/jahr\/(\d{4})\.pdf$/);
  if (j) return `Zeiterfassung-Jahresrueckblick-${j[1]}.pdf`;
  return m ? `Zeiterfassung-${m[1]}-${m[2].padStart(2, "0")}.pdf` : s ? `Zeiterfassung-Homeoffice-Uebersicht-${s[1]}.pdf` : "Zeiterfassung.pdf";
}
async function pdfSpeichern(url) {
  if (amHandy() && teilenMoeglich()) return dateiTeilen(url);          // am Handy: Teilen-Menü; am Rechner (auch im Handy-Design): „Speichern unter“
  if (!window.showSaveFilePicker || PLATTFORM === "android") { location.href = url; return; }   // Download: der Server liefert die Datei als Anhang
  const r = await fetch(url);                                           // erst laden: nach einem Fehler entsteht keine leere Datei
  if (!r.ok) { const e = new Error((await r.json().catch(() => ({}))).fehler || "Fehler " + r.status); e.name = "LadeFehler"; throw e; }
  const inhalt = await r.blob();
  const ziel = await window.showSaveFilePicker({suggestedName: pdfName(url), types: [{description: "PDF", accept: {"application/pdf": [".pdf"]}}]});
  const s = await ziel.createWritable();
  await s.write(inhalt);
  await s.close();
}
let pdfLaeuft = false;
async function pdfKlick(url) {
  if (pdfLaeuft) return;
  pdfLaeuft = true;
  try { await pdfSpeichern(url); }
  catch (e) { if (e.name === "LadeFehler" || (alsApp() && e.name !== "AbortError")) toastFehler(e.message); else if (e.name !== "AbortError") location.href = url; }
  finally { pdfLaeuft = false; }
}
let exportWahl = null;                             // Auswahl auf der Export-Seite, unabhängig von der Jahresauswahl oben
function dateiBase64(datei) {
  return new Promise((ok, fehler) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1] || ""); r.onerror = () => fehler(new Error("Datei nicht lesbar")); r.readAsDataURL(datei); });
}
function handGesichert() { speicher.s("ho_gesichert", new Date().toISOString()); sichInfo(); }
const SERVER_ANMELDUNG_FEHLER = {
  anmeldung: "Der Server verlangt eine Anmeldung: Benutzername oder E-Mail und Passwort eintragen und „Adresse speichern“ wählen.",
  "geraet-ungueltig": "Dieses Gerät ist beim Server abgemeldet (Passwort geändert oder unter „Angemeldete Geräte“ abgemeldet). Bitte mit Benutzername oder E-Mail und Passwort neu anmelden.",
  gesperrt: "Zu viele Anmeldeversuche. Bitte später noch einmal versuchen.",
  zertifikat: "Dem Zertifikat des Servers vertraut dieses Gerät nicht. Adresse prüfen oder das Zertifikat auf diesem Gerät einrichten.",
};
const SYNC_TAKT = 600000;
const SYNC_BALD_MS = 5000;                                           // so lange nach der letzten Änderung warten
const SEITE_TAKT = 90000;                                            // sichtbare Seite: Datenstand (Server, Desktop, Android) bzw. Liste der Ablage (Web-App) prüfen
const ZURUECK_ABSTAND_MS = 60000;                                    // beim Zurückkehren höchstens einmal je Minute synchronisieren
const SYNC_WARTET_MS = SYNC_TAKT * 1.5;
const WOLKE_RUHE_MS = ZURUECK_ABSTAND_MS;                            // nach dem Öffnen oder Zurückkehren so lange nie gelb: der Sync dabei läuft gerade
const NACH_ZEICHNEN_MS = 1500;                                       // Sync und Update-Prüfung erst so lange nach dem ersten Zeichnen (Befund „Start hängt“)
const WARTEN_FRIST_MS = 35000;                                       // Sofort-Sync: eine Warte-Anfrage höchstens so lange (der Server antwortet nach spätestens 25 s, wecker.WARTE_FRIST)
const WARTEN_ABSTAND_MS = 2000;                                      // mindestens so viel Abstand zwischen zwei Warte-Anfragen: sofortige Antworten kreisen nicht
let WARTEN_LAEUFT = false;                                           // höchstens eine Warte-Anfrage je Seite
let WARTEN_AUS = false;                                              // die Route lehnt ab (Sync aus, alte App, Anmeldung weg): bis zum Neuladen nicht mehr fragen
let WARTEN_VERLASSEN = false;                                       // nach pagehide keine neue Warte-Anfrage (Neuladen), bis pageshow aus dem bfcache
let WARTEN_ABBRUCH = null;                                           // AbortController der offenen Warte-Anfrage (wartenAbbrechen)
const WARTEN_ENDE = "warten-ende";                                   // Grund eines gewollten Abbruchs: kein Fehler, kein Rückfall auf SEITE_TAKT
const ZU_VIELE = 429;                                                // alle Plätze des Servers belegt (wecker.WARTE_PLAETZE): später wieder
const NETZ_WARTEN_MS = 15000;                                        // Abruf bei der Ablage des Servers: höchstens so lange (Netz ohne Antwort)
const netzFrist = () => AbortSignal.timeout?.(NETZ_WARTEN_MS);
const ohneNetz = () => navigator.onLine === false;
let plattformGemeldet;
const PLATTFORM_DA = new Promise(ok => { plattformGemeldet = ok; });   // erfüllt anlauf.js, sobald api/version geantwortet hat (oder gescheitert ist)
let ersteSeiteGezeichnet;
const ERSTE_SEITE = new Promise(ok => { ersteSeiteGezeichnet = ok; });   // erfüllt anlauf.js nach dem ersten zeigen()
const nachErsterSeite = aufgabe => ERSTE_SEITE.then(() => setTimeout(aufgabe, NACH_ZEICHNEN_MS));
function glasVorwaermen() {
  const flaeche = document.createElement("div");
  flaeche.className = "glas-vorwaermen";
  flaeche.setAttribute("aria-hidden", "true");
  document.body.append(flaeche);
  requestAnimationFrame(() => requestAnimationFrame(() => flaeche.remove()));
}
function zurueckGedrosselt(aufgabe) {
  let zuletzt = Date.now();
  beimSichtwechsel(() => {
    if (document.hidden || ohneNetz() || Date.now() - zuletzt < ZURUECK_ABSTAND_MS) return;
    zuletzt = Date.now();
    aufgabe();
  });
}
const SICHT_AUFGABEN = [];
function beimSichtwechsel(aufgabe) {
  if (!SICHT_AUFGABEN.length) document.addEventListener("visibilitychange", ev => SICHT_AUFGABEN.forEach(f => { try { f(ev); } catch (e) { setTimeout(() => { throw e; }); } }));
  SICHT_AUFGABEN.push(aufgabe);
}
let STAND = null;
let EIGENE_AENDERUNG_BIS = 0;
const EIGENE_GILT_MS = 10000;                                         // nach der Antwort: über WARTEN_ABSTAND_MS und der Laufzeit von seiteNeuPruefen
const NEUER_STAND_BAND = `<div class="demo-band neuer-stand" role="status"><span><b>Neuer Stand</b><span class="band-lang"> · Erst speichern, was noch offen ist, dann neu laden</span></span><button ${kl("zeigen")}>Neu laden</button></div>`;
function eingabeOffen() {
  return blattOffen() || /INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName || "") || !!$("#inhalt").dataset.geaendert;
}
function feldAbweichend(f) {
  if (f.matches(OHNE_MERKER) || f.type === "hidden") return false;
  if (f.type === "checkbox" || f.type === "radio") return f.checked !== f.defaultChecked;
  if (f.tagName === "SELECT") return [...f.options].some(o => o.selected !== o.defaultSelected);
  return f.value !== (f.dataset.gespeichert ?? f.defaultValue);
}
function eingabeAbweichend() {
  const inhalt = $("#inhalt");
  return !!inhalt.dataset.geaendert && [...inhalt.querySelectorAll("input, select, textarea")].some(feldAbweichend);
}
function neuerStandHinweis() {
  const imBlatt = blattOffen() && blattStandHinweis();
  const alt = $("#inhalt .ohne-netz"); alt?.remove();
  if ((imBlatt || alt || $("#inhalt").dataset.geaendert) && !$("#inhalt .neuer-stand")) $("#inhalt").insertAdjacentHTML("afterbegin", NEUER_STAND_BAND);
}
function blattStandHinweis() {
  const bereich = $("#blatt-inh .blatt-stand");
  if (blattZuRueck) blattStandGemeldet = true;                          // Rückfrage über einem Blatt: der Satz steht dort, sobald es zurückkommt (frage in blatt.js)
  if (!bereich) return false;
  if (!blattStandGemeldet || !bereich.textContent) bereich.innerHTML = BLATT_STAND_TEXT;   // nicht erneut setzen: Screenreader sagen den Bereich sonst bei jedem Sync wieder an
  blattStandGemeldet = true;
  return true;
}
const regelnHolen = () => api("GET", "/konfig").then(k => { KONFIG = k.werte; }).catch(() => {});
function neuZeichnen() {
  seitenCacheLeeren();
  const regeln = regelnHolen();
  if (["export", "sicherung", "sync"].includes(seitenName())) { regeln.finally(() => navAnpassen()); return; }
  if (eingabeOffen()) { const plan = planBlattNachziehen(); plan ? plan.then(neuerStandHinweis) : neuerStandHinweis(); regeln.finally(() => navAnpassen()); return; }   // ein offenes Planen-Blatt rechnet seine Vorschau mit dem neuen Stand
  regeln.finally(() => zeigen(false, true)); return true;
}
const uebernommenZeigen = () => { if (modulAn("stempel")) stempelAuffrischen(); return neuZeichnen(); };
let AB_ROT = false;
async function syncModulPruefen(s) {
  if (!s || s.modul_aus === undefined || s.modul_aus === !modulAn("abgleich")) return;
  try { KONFIG = (await api("GET", "/konfig")).werte; } catch (e) { return; }
  seitenCacheLeeren(); navAnpassen();
  if (s.allein) toast("Synchronisieren abgeschaltet: Kein anderes Gerät synchronisiert mehr.");
  if (!navWeg(seitenName()) && seitenName() === "einstellungen") zeigen();
}
function sicherungSyncMerken(s) {
  if (typeof s?.sync_eingerichtet !== "boolean") return;
  SYNC_EINGERICHTET = s.sync_eingerichtet;
  if (SYNC_EINGERICHTET) $("#sichern-band")?.remove();
}
function syncEingerichtet(s) {
  return !!(s.ziel?.eingerichtet || s.server || s.freigabe || s.github);
}
let SICHTBAR_SEIT = Date.now();                                      // seit wann die App sichtbar ist (Öffnen oder Zurückkehren), für WOLKE_RUHE_MS
beimSichtwechsel(() => { if (!document.hidden) SICHTBAR_SEIT = Date.now(); });
let WOLKE = null;                                                     // [Stand, läuft] der zuletzt gezeichneten Wolke, für den Minutentakt syncWolkeLaufend
function syncWartet(l, auto, jetzt, sichtbarSeit) {
  if (!auto || !l?.ok || jetzt - sichtbarSeit < WOLKE_RUHE_MS) return false;
  return jetzt - new Date(l.zeit) > SYNC_WARTET_MS;                  // NaN (kaputte Zeit) ist nie größer
}
const syncAutoAn = s => PLATTFORM === "browser" ? autoLokal() : !!s.auto;
function syncSymbol(s, laeuft) {
  s = mitAblageFehler(s);
  if (Array.isArray(s?.wiederholen)) STAFFEL = s.wiederholen;
  sicherungSyncMerken(s);
  syncModulPruefen(s);
  const b = $("#sync-symbol"); if (!b || !s) return;
  const da = modulAn("abgleich") && !s.fern && (syncEingerichtet(s) || (PLATTFORM === "browser" && NETZ));
  b.hidden = !da; if (!da) return;
  AB_ROT = syncRot(s);                                            // ein anderes Ziel schlug fehl (Text fehler_text vom Dienst): auch rot
  b.innerHTML = sym("wolke");
  WOLKE = [s, laeuft];
  wolkeFaerben(b, s, laeuft);
}
function wolkeFaerben(b, s, laeuft) {
  const l = s.letzter, anmeldung = s.server_anmeldung?.fehler;
  const wartet = !AB_ROT && !laeuft && syncWartet(l, syncAutoAn(s), Date.now(), SICHTBAR_SEIT);
  b.classList.toggle("sync-rot", AB_ROT); b.classList.toggle("sync-ok", !AB_ROT && !!l && !wartet); b.classList.toggle("sync-alt", wartet); b.classList.toggle("sync-laeuft", !!laeuft);
  b.title = laeuft ? "Synchronisieren läuft" : anmeldung ? `Synchronisieren: ${SERVER_ANMELDUNG_FEHLER[anmeldung] || SERVER_ANMELDUNG_FEHLER.anmeldung}` : s.konflikte.length ? `Synchronisieren: ${anzahl(s.konflikte.length, "Konflikt", "Konflikte")}, antippen zum Entscheiden`
    : l && l.gesperrt ? "Synchronisieren: Passwort nötig" : l && !l.ok ? "Synchronisieren fehlgeschlagen, antippen für Einzelheiten"
    : s.fehler_ziele?.length ? `${s.fehler_text || "Synchronisieren fehlgeschlagen."} Antippen für Einzelheiten`
    : wartet ? `Letzter Sync ${zeitpunktText(l.zeit)}, wartet auf den nächsten Sync, antippen für den Stand`
    : l ? `Synchronisiert ${zeitpunktText(l.zeit)}, antippen für den Stand` : "Noch nicht synchronisiert, antippen für den Stand";
  b.setAttribute("aria-label", b.title);
}
function syncWolkeLaufend() {
  const b = $("#sync-symbol");
  if (WOLKE && b && !b.hidden && !document.hidden) wolkeFaerben(b, ...WOLKE);
}
async function syncSymbolLaden() { try { syncSymbol(await api("GET", "/abgleich")); } catch (e) {} }
function syncSymbolTippen() { location.hash = "#/sync"; }
let ZURUECK_ZULETZT = 0;
async function beimZurueckkommen(stand = null) {
  if (document.hidden) return;
  let s = stand;
  if (syncErlaubt() && Date.now() - ZURUECK_ZULETZT >= ZURUECK_ABSTAND_MS) {
    ZURUECK_ZULETZT = Date.now();
    try {
      s ??= await api("GET", "/abgleich");
      if (s.auto && s.passwort && s.sync_eingerichtet && !s.fern && !(DEMO || await api("GET", "/demo")).aktiv) { s = null; syncSymbol(await api("POST", "/abgleich/jetzt", {automatik: true})); }   // Stand danach neu holen: neu zeichnet seiteAktuellHalten, wenn er sich geändert hat
    } catch (e) { /* ohne Verbindung: später noch einmal */ }
  }
  seiteAktuellHalten(s);
  if (seitenName() !== "start") zutunZahlLaden();          // Zahl am Symbol; der Live-Stand fragt selbst
}
function syncKarteAuffrischen(s) {
  const box = seitenName() === "sync" && $("#sync-karte"), alt = syncStatusStand;
  if (!box || karteInArbeit(box) || (alt && alt.letzter?.zeit === s.letzter?.zeit && alt.konflikte.length === s.konflikte.length && alt.geraete_aktiv === s.geraete_aktiv)) return;
  syncKarte(s);
}
async function seiteAktuellHalten(stand = null) {
  if (document.hidden || !modulAn("abgleich")) return;
  try {
    const s = stand || await api("GET", "/abgleich"); syncSymbol(s); syncKarteAuffrischen(s);
    const neu = STAND !== null && s.stand !== STAND, eigene = Date.now() < EIGENE_AENDERUNG_BIS;
    if (s.stand !== STAND) EIGENE_AENDERUNG_BIS = 0;
    if (neu && !eigene && !uebernommenZeigen()) return;                            // auch bei offenem Blatt: „Gehen“ auf einem anderen Gerät löscht die Erinnerung der Android-Hülle; erst als gesehen merken, wenn neu gezeichnet ist
    STAND = s.stand;
  } catch (e) { /* ohne Verbindung: später noch einmal */ }
}
let SERVER_LISTE = null;                                                // Abdruck der Liste der eigenen Ablage beim letzten Blick (serverListePruefen)
let SERVER_OHNE_LISTE = false;                                          // die Ablage lehnt ab (Sync aus, 4xx): bis zum Neuladen nicht mehr fragen
async function serverListePruefen() {
  if (PLATTFORM !== "server" || SERVER_OHNE_LISTE || document.hidden || DEMO?.aktiv || !modulAn("abgleich") || !syncErlaubt() || ohneNetz()) return;
  try {
    const r = await fetch("api/ablage", {cache: "no-store", signal: netzFrist()});
    if (!r.ok) { SERVER_OHNE_LISTE = r.status < SERVERFEHLER_AB; return; }   // sonst stünde alle 90 s ein Fehler in der Konsole
    const abdruck = ablageAbdruck((await r.json()).dateien, ""), neu = SERVER_LISTE !== null && abdruck !== SERVER_LISTE;
    SERVER_LISTE = abdruck;
    if (neu) syncSymbol(await api("POST", "/abgleich/jetzt", {automatik: true}));
  } catch (e) { /* ohne Verbindung oder ohne Ablage: der nächste Takt */ }
}
async function sofortWarten(pfad, beiAenderung, erlaubt = () => true) {
  if (WARTEN_LAEUFT) return;
  WARTEN_LAEUFT = true;
  let stand = null;
  try {
    while (!WARTEN_AUS && !WARTEN_VERLASSEN && !document.hidden && !ohneNetz() && modulAn("abgleich") && erlaubt()) {
      const beginn = Date.now();
      let pause = WARTEN_ABSTAND_MS;
      WARTEN_ABBRUCH?.abort(WARTEN_ENDE);
      const abbruch = WARTEN_ABBRUCH = new AbortController(), frist = AbortSignal.timeout?.(WARTEN_FRIST_MS);
      frist?.addEventListener("abort", () => abbruch.abort(frist.reason), {once: true});   // statt AbortSignal.any: fehlt in älteren WebViews
      try {
        const r = await fetch(stand === null ? pfad : pfad + "?seit=" + encodeURIComponent(stand), {cache: "no-store", signal: abbruch.signal});
        if (!r.ok && r.status < SERVERFEHLER_AB && r.status !== ZU_VIELE) { WARTEN_AUS = true; return; }
        if (!r.ok) pause = SEITE_TAKT;
        else { const neu = (await r.json()).stand; if (stand !== null && neu !== stand) await beiAenderung(); stand = neu; }
      } catch (e) { if (abbruch.signal.reason === WARTEN_ENDE) break; pause = SEITE_TAKT; }
      await new Promise(ok => setTimeout(ok, Math.max(0, pause - (Date.now() - beginn))));
    }
  } finally { WARTEN_LAEUFT = false; }
}
function wartenAbbrechen() { WARTEN_ABBRUCH?.abort(WARTEN_ENDE); }
function wartenVerlassen() { WARTEN_VERLASSEN = true; wartenAbbrechen(); }
function sofortWartenAn(pfad, beiAenderung, erlaubt) {
  sofortWarten(pfad, beiAenderung, erlaubt);
  addEventListener("pagehide", wartenVerlassen);
  addEventListener("pageshow", e => { if (e.persisted) { WARTEN_VERLASSEN = false; sofortWarten(pfad, beiAenderung, erlaubt); } });
  beimSichtwechsel(() => document.hidden ? wartenAbbrechen() : sofortWarten(pfad, beiAenderung, erlaubt));
}
async function seiteNeuPruefen() { await serverListePruefen(); seiteAktuellHalten(); }
let STAFFEL = [];
function wiederholer(aufgabe) {
  let n = 0, zeitgeber = 0;
  const plan = (fehlgeschlagen, staffel) => {
    clearTimeout(zeitgeber); zeitgeber = 0;
    if (!fehlgeschlagen) { n = 0; return; }
    if (n < staffel.length) zeitgeber = setTimeout(() => { zeitgeber = 0; aufgabe(); }, staffel[n++] * 1000);
  };
  plan.wartet = () => zeitgeber !== 0;
  return plan;
}
const githubNochmal = wiederholer(() => githubAutomatisch());                 // ohne Argument: gilt als Automatik
const WIEDERHOLEN_KENNUNG = "wiederholen";
const autoLokal = () => speicher.l("ho_abgleich_auto", "1") !== "0";
async function githubSync(manuell, verborgen) {
  manuell = manuell === true;
  if ((document.hidden && !LETZTER_OFFEN && verborgen !== true) || NETZ || !syncErlaubt() || (!manuell && (!autoLokal() || ohneNetz()))) return;
  try {
    const s = await api("GET", "/abgleich");
    if (!s.github || !s.passwort) return;
    const n = await api("POST", "/abgleich/jetzt", manuell ? {} : {automatik: true});
    if (n.letzter && n.letzter.uebernommen) uebernommenZeigen();
    syncSymbol(n);
    githubNochmal(n.unerreicht === true, STAFFEL);                       // GitHub gerade nicht erreichbar (die Automatik bleibt dann still)
    return syncOk(n);
  } catch (e) { githubNochmal(e.status >= SERVERFEHLER_AB || e.kennung === WIEDERHOLEN_KENNUNG, STAFFEL); return false; /* vergeht von selbst: nach der Staffel noch einmal */ }
}
const syncOk = s => !!s && !(s.letzter && s.letzter.ok === false);
let BALD = 0;
let LAUFEND_STAND = "";                                                 // laufende Minuten/Konto beim letzten Zeichnen der laufenden Werte (sekundenTakt, anlauf.js)
function syncBald() {
  if (PLATTFORM !== "browser" || !autoLokal()) return;
  clearTimeout(BALD);
  BALD = setTimeout(syncNachAenderung, SYNC_BALD_MS);
}
let GITHUB_AUTO = null, AUSSTEHEND = false;
function syncNachAenderung(verborgen = false) {
  BALD = 0;
  if (rueckId) return syncBald();
  if (verborgen !== true && (githubNochmal.wartet() || GITHUB_AUTO)) AUSSTEHEND = true;
  else { AUSSTEHEND = false; githubAutomatisch(verborgen === true); }
  if (!KEINE_ABLAGE) netzSync();
}
function githubAutomatisch(verborgen) {
  const vorher = AUSSTEHEND; AUSSTEHEND = false;
  const dieser = GITHUB_AUTO = githubSync(false, verborgen).then(ok => { if (ok !== true) AUSSTEHEND = AUSSTEHEND || vorher; }).finally(() => {
    if (GITHUB_AUTO !== dieser) return;
    GITHUB_AUTO = null;
    if (AUSSTEHEND && !githubNochmal.wartet()) syncBald();
  });
}
async function vorDemVerbergen(ev) {
  if (PLATTFORM !== "browser" || !autoLokal() || !(ev?.type === "pagehide" || document.hidden) || !(BALD || rueckId || AUSSTEHEND)) return;
  clearTimeout(BALD); BALD = 0;
  if (rueckId) await rueckSchliessen(true);
  syncNachAenderung(true);
}
function githubAutomatik() {
  if (PLATTFORM !== "browser") return;
  githubAutomatisch();
  setInterval(githubAutomatisch, SYNC_TAKT);                             // setInterval übergibt kein Argument: githubAutomatisch gilt immer als Automatik
  zurueckGedrosselt(githubAutomatisch);                                  // ruft ohne Argument: Das Ereignis gälte sonst als „manuell“
}
const ABLAGE = "../api/ablage";
const SYNC_PASSWORT_MIN = 12;                                   // neue Sync-Passwörter (wie sicherung.SYNC_PASSWORT_MIN)
const SYNC_PASSWORT_ALT_MIN = 8;                                // bis 10.12.2026 (wie sicherung.PASSWORT_ALT_MIN): 8 bis 11 Zeichen entscheidet der Kern
const KURZ_PRUEFEN_MAX = 4;                                    // so viele Sync-Dateien prüft der Kern für ein kurzes Passwort (wie sicherung.KURZ_PRUEFEN_MAX)
const HANDY_CODE_MINUTEN = 10;                                 // Code im QR für 8794 (wie anschluesse.HANDY_CODE_DAUER), für die Hilfe
const HANDY_TAGE = 7;                                          // Handy-Zugang gleitend (wie anschluesse.HANDY_COOKIE_DAUER), für die Hilfe
const HANDY_HOECHST_TAGE = 30;                                 // Handy-Zugang höchstens ab dem Scannen (wie anschluesse.HANDY_HOECHSTDAUER), für die Hilfe
let NETZ = false, netzLaeuft = false, KEINE_ABLAGE = false, ABLAGE_FEHLER = "";
let NETZ_NOCHMAL = false;                                       // ein Auslöser kam, während netzSync lief: danach einmal nachholen
let NETZ_EIGENE = "", NETZ_LISTE = "";                          // Name der eigenen Sync-Datei und Abdruck der fremden nach dem letzten Lauf (ablageListePruefen)
const ABLAGE_ABGELEHNT = "Der Speicherort hat die Datei abgelehnt. Bitte das Passwort prüfen.";
const ABLAGE_ANMELDUNG = "Anmeldung beim Server abgelaufen. Bitte neu anmelden.";
const ANMELDE_SEITE = "../";
const ablageAbgelaufen = r => r.status === 401 && !!r.headers.get(KOPF_DIENST);
const ablageAbdruck = (liste, eigene) => (liste || []).filter(d => d.name !== eigene).map(d => d.name + ":" + d.summe).sort().join("|");
const ablageFehlerText = async antwort => { const f = (await antwort.json().catch(() => ({}))).fehler; return typeof f === "string" && f ? f : ABLAGE_ABGELEHNT; };
function mitAblageFehler(s) {
  if (!ABLAGE_FEHLER || !s) return s;
  const mehr = ABLAGE_FEHLER === ABLAGE_ANMELDUNG ? {ablage_anmeldung: true} : {};
  return s.letzter ? {...s, ...mehr, letzter: {...s.letzter, ok: false, fehler: ABLAGE_FEHLER}} : {...s, ...mehr, fehler_text: ABLAGE_FEHLER, fehler_ziele: ["ablage"]};
}
const hexSumme = async blob => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", await blob.arrayBuffer())), b => b.toString(16).padStart(2, "0")).join("");
const ablageDatei = (name, zufall, nachweis) => fetch(ABLAGE + "/" + encodeURIComponent(name)
  + (zufall ? `?zufall=${encodeURIComponent(zufall)}` + (nachweis ? `&nachweis=${encodeURIComponent(nachweis)}` : "") : ""), {cache: "no-store", signal: netzFrist()});
async function netzBelege(passwort) {
  const belege = [];
  if (PLATTFORM !== "browser" || !EIGEN || aufPages() || passwort.length >= SYNC_PASSWORT_MIN || ohneNetz()) return belege;
  try {
    const ablage = await (await fetch(ABLAGE, {cache: "no-store", signal: netzFrist()})).json(), zufall = ablage.nachweis?.zufall;
    const namen = (ablage.dateien || []).slice(0, KURZ_PRUEFEN_MAX).map(d => d.name);
    if (!namen.length) return belege;
    const lese = zufall ? (await api("POST", "/abgleich/nachweis", {ablage: ablage.nachweis, passwort, lesen: namen})).nachweise : {};
    for (const name of namen) {
      const roh = await ablageDatei(name, zufall, lese[name]);
      if (!roh.ok) break;
      belege.push(await dateiBase64(await roh.blob()));
    }
  } catch (e) { /* ohne Verbindung: die Belege bis hier */ }
  return belege;
}
async function netzSync(passwort) {
  if (PLATTFORM !== "browser" || !EIGEN || !syncErlaubt() || ohneNetz()) return null;
  if (aufPages()) return null;                                 // GitHub Pages hat keine Ablage: nie fragen, auch nicht beim ersten Mal (sonst 404)
  if (netzLaeuft) { NETZ_NOCHMAL = true; return null; }
  netzLaeuft = true;
  try {
    const r = await fetch(ABLAGE, {cache: "no-store", signal: netzFrist()});
    if (ablageAbgelaufen(r)) { NETZ = true; ABLAGE_FEHLER = ABLAGE_ANMELDUNG; syncSymbolLaden(); return null; }   // vorher still: Die Wolke blieb grün
    if (!r.ok) { NETZ = false; KEINE_ABLAGE = r.status === 404; netzNochmal(r.status >= SERVERFEHLER_AB, STAFFEL); return null; }
    const ablage = await r.json(), liste = ablage.dateien;
    NETZ = true;
    if (ABLAGE_FEHLER === ABLAGE_ANMELDUNG) ABLAGE_FEHLER = "";                  // wieder angemeldet
    if (!(await api("GET", "/abgleich")).passwort) return null;                  // erst das Passwort festlegen
    const pw = passwort || "", gesehen = JSON.parse(speicher.l("ho_ablage", "{}"));
    let s = await api("POST", "/abgleich/jetzt", {passwort: pw});               // die eigene Datei auf den neuesten Stand bringen
    const eigene = await fetch("api/abgleich/datei"), name = (/filename="([^"]+)"/.exec(eigene.headers.get("Content-Disposition") || "") || [])[1];
    if (!eigene.ok || !name) return null;
    let neues = 0, leseFehler = "";
    NETZ_EIGENE = name;
    const offen = liste.filter(d => d.name !== name && gesehen[d.name] !== d.summe);
    const zufall = ablage.nachweis?.zufall, lese = zufall && offen.length ? (await api("POST", "/abgleich/nachweis", {ablage: ablage.nachweis, passwort: pw, lesen: offen.map(d => d.name)})).nachweise : {};
    for (const d of offen) {
      try {
        const roh = await ablageDatei(d.name, zufall, lese[d.name]);
        if (roh.status === 403) { leseFehler = await ablageFehlerText(roh); break; }   // Passwort fehlt oder passt nicht: die anderen scheitern genauso
        if (!roh.ok) continue;
        s = await api("POST", "/abgleich/einlesen", {name: d.name, daten: await dateiBase64(await roh.blob()), passwort: pw});
        neues += s.letzter.uebernommen || 0;
        if (!s.letzter.gesperrt) gesehen[d.name] = d.summe;
      } catch (e) { /* eine kaputte Datei hält die anderen nicht auf */ }
    }
    const meine = await (await fetch("api/abgleich/datei")).blob();
    const vorher = (liste.find(d => d.name === name) || {}).summe || "";
    if (vorher !== await hexSumme(meine)) {
      const nachweis = ablage.nachweis ? (await api("POST", "/abgleich/nachweis", {ablage: ablage.nachweis, passwort: pw, vorher})).nachweis : "";
      const antwort = await fetch(ABLAGE + "/" + encodeURIComponent(name), {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({daten: await dateiBase64(meine), nachweis}), signal: netzFrist()});
      ABLAGE_FEHLER = antwort.status === 403 ? await ablageFehlerText(antwort) : "";
    } else ABLAGE_FEHLER = "";
    ABLAGE_FEHLER = ABLAGE_FEHLER || leseFehler;
    speicher.s("ho_ablage", JSON.stringify(gesehen));
    NETZ_LISTE = ablageAbdruck(liste, name);
    if (neues) uebernommenZeigen();
    if (s.letzter_offen && !LETZTER_OFFEN) s = await api("POST", "/abgleich/abmelden", {});   // allein übrig: Die Abmeldung liegt jetzt in der Ablage
    s = mitAblageFehler(s);
    syncSymbol(s);
    netzNochmal(false, STAFFEL);
    return {...s, neu: neues};
  } catch (e) { netzNochmal(true, STAFFEL); return null; }                        // ohne Verbindung: nach der Staffel noch einmal
  finally {
    netzLaeuft = false;
    if (NETZ_NOCHMAL) { NETZ_NOCHMAL = false; if (autoLokal() && !rueckId) netzSync(); }   // wie der Takt: nicht bei offenem Rückgängig
  }
}
const ablageWartenErlaubt = () => !!NETZ_EIGENE && syncErlaubt() && autoLokal();
async function ablageListePruefen() {
  if (document.hidden || netzLaeuft || !NETZ_EIGENE || !syncErlaubt() || !autoLokal() || rueckId || ohneNetz()) return;
  try {
    const r = await fetch(ABLAGE, {cache: "no-store", signal: netzFrist()});
    const anders = ablageAbgelaufen(r) ? ABLAGE_FEHLER !== ABLAGE_ANMELDUNG : r.ok && ablageAbdruck((await r.json()).dateien, NETZ_EIGENE) !== NETZ_LISTE;
    if (anders) netzSync();
  } catch (e) { /* ohne Verbindung: der nächste Takt */ }
}
function netzZurueck() {
  if (PLATTFORM !== "browser") { ZURUECK_ZULETZT = 0; beimZurueckkommen(); return; }
  if (!modulAn("abgleich")) { letzterNachholen(); return; }
  if (!autoLokal() || rueckId) return;                                   // wie der Takt: nicht bei offenem Rückgängig
  githubAutomatisch(); if (!KEINE_ABLAGE) netzSync();
}
const netzNochmal = wiederholer(() => { if (autoLokal() && !rueckId) netzSync(); });   // wie der Takt: nicht bei offenem Rückgängig
async function netzAutomatik() {
  if (PLATTFORM !== "browser" || !EIGEN) return;
  KEINE_ABLAGE = KEINE_ABLAGE || aufPages();                   // Pages: Automatik gar nicht erst einrichten (netzSync prüft aufPages selbst)
  if (!modulAn("abgleich")) return;
  if (autoLokal() && !KEINE_ABLAGE) await netzSync();
  if (KEINE_ABLAGE) return;                                    // von GitHub Pages geladen: Dort gibt es keine Ablage, also auch nichts zu fragen
  setInterval(() => { if (autoLokal() && !rueckId) netzSync(); }, SYNC_TAKT);            // netzSync schließt sonst ein offenes Rückgängig
  setInterval(ablageListePruefen, SEITE_TAKT);                 // sichtbar: nur die Liste, abgeglichen wird bei einer Änderung
  sofortWartenAn(ABLAGE + "/warten", ablageListePruefen, ablageWartenErlaubt);   // sofort, Rückfall: der Takt
  zurueckGedrosselt(() => { if (autoLokal() && !rueckId) netzSync(); });
}
let ZUTUN_IDS = [];                                                     // Einträge der letzten Antwort: Der Live-Stand lässt weg, was die Karte schon sagt
let zeigenZaehler = 0;
let DEMO = null, APP_VERSION = "", APP_NAME = "";   // APP_NAME: Anzeigename der eigenen Version aus api/version (urheber.VERSIONSNAME)
const PRUEFVERSION = "pruefversion", PRUEFVERSION_TEXT = "Prüfversion (vor dem Release)";
function versionText(v) {
  const text = v === PRUEFVERSION ? PRUEFVERSION_TEXT : v;
  return APP_NAME && v && v === APP_VERSION ? APP_NAME + " " + text : text;
}
async function syncStart() {
  let s = null;
  try {
    s = await api("GET", "/abgleich"); syncSymbol(s); STAND = s.stand; letzterNachholen(s);
    if (modulAn("abgleich") && s.konflikte.length !== KONFLIKTE) { KONFLIKTE = s.konflikte.length; if (seitenName() === "start") zeigen(); }
  } catch (e) { /* ohne Verbindung: später noch einmal */ }
  if (PLATTFORM !== "browser") { setInterval(seiteNeuPruefen, SEITE_TAKT); sofortWartenAn("api/stand/warten", seiteNeuPruefen); beimSichtwechsel(() => beimZurueckkommen()); beimZurueckkommen(s); }
}
function personPruefen(person) {
  const vorher = speicher.l("ho_person", "");
  if (vorher === person) return;
  speicher.s("ho_person", person);
  if (vorher) seitenCacheLeeren();
}
let PERSON = "", BENUTZER = "", MAIL = "", ADMIN = false;
function abmeldenKnopf(roh) {
  if (PERSON || !$("#menue")) return;
  try { PERSON = decodeURIComponent(roh); } catch (e) { PERSON = roh; }
  const text = `Abmelden (${esc(PERSON)})`;
  $("#menue").insertAdjacentHTML("beforebegin", `<button id="abmelden-knopf" class="rund leiste" type="button" ${kl("personAbmelden")} aria-label="${text}" title="${text}">${sym("abmelden")}</button>`);
  $("#seitennav").insertAdjacentHTML("beforeend", `<button type="button" id="nav-abmelden" ${kl("personAbmelden")}>${navAbmeldenInhalt(text)}</button>`);
}
const navAbmeldenInhalt = text => `${sym("abmelden")}<span title="${text}">${text}</span>`;
const ABMELDE_FRAGE = "ho_abmeldefrage", ABMELDE_FRAGE_AUS = "aus", ABMELDE_FRAGE_AN = "an";
const NICHT_MEHR_FRAGEN = "Nicht mehr fragen";
async function vorAbmeldenFragen(text, ja) {
  if (speicher.l(ABMELDE_FRAGE, ABMELDE_FRAGE_AN) === ABMELDE_FRAGE_AUS) return true;
  return frage(text, ja, false, {text: NICHT_MEHR_FRAGEN, merken: () => speicher.s(ABMELDE_FRAGE, ABMELDE_FRAGE_AUS)});
}
async function personAbmelden() {
  if (!(await vorAbmeldenFragen("Wirklich abmelden?\n\nDanach kommt die Anmeldeseite.", "Abmelden"))) return;
  try { await fetch("abmelden", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"}); } catch (e) { toastFehler(KEINE_VERBINDUNG); return; }
  seitenCacheLeeren(); location.reload();
}
function beendenKnopf() {
  document.documentElement.dataset.plattform = "desktop";
  const f = $(".fuss"); if (!f || $("#app-beenden")) return;
  f.insertAdjacentHTML("beforeend", `<span class="fuss-strich"> · </span><button type="button" id="app-beenden" class="link" ${kl("appBeenden")}>App beenden</button>`);
  $("#seitennav").insertAdjacentHTML("beforeend", `<button type="button" id="nav-beenden" ${kl("appBeenden")}>App beenden</button>`);
}
function aufPages() {
  return PLATTFORM === "browser" && location.hostname.endsWith(".github.io");
}
const DATENSCHUTZ_SEITE = "datenschutz.html";     // Datenschutzerklärung der Pages-Seite (weitergabe_bauen.py)
function datenschutzLink() {
  const a = $("#datenschutz-link"); if (aufPages() && a) { a.href = DATENSCHUTZ_SEITE; a.removeAttribute("data-modul"); }
}
async function appBeenden() {
  if (!(await vorAbmeldenFragen("Die Zeiterfassung beenden?\n\nAlle Eingaben sind gespeichert.", "App beenden"))) return;
  try { await api("POST", "/desktop/beenden", {}); } catch (e) { toastFehler(e.message); return; }
  document.body.innerHTML = `<main class="beendet"><h1>Zeiterfassung beendet</h1><p>Alle Eingaben sind gespeichert. Dieses Fenster kannst du schließen.</p></main>`;
}
const SEITEN_MERKER = "ho_seite_", SEITEN_LISTE = SEITEN_MERKER + "liste", SEITEN_MERKER_MAX = 30;
const SEITEN_MERKER_STAND = "<!--stand ", SEITEN_MERKER_STAND_ENDE = "-->";
function seitenCacheLeeren() { try { Object.keys(localStorage).filter(k => k.startsWith(EIGEN + SEITEN_MERKER)).forEach(k => localStorage.removeItem(k)); } catch (e) {} }
function seiteMerken(merk, html) {
  try {
    const alt = JSON.parse(speicher.l(SEITEN_LISTE, "[]"));
    let liste = [...(Array.isArray(alt) ? alt : []).filter(k => k !== merk), merk];
    liste.splice(0, liste.length - SEITEN_MERKER_MAX).forEach(k => localStorage.removeItem(EIGEN + k));
    const mitStand = SEITEN_MERKER_STAND + Date.now() + SEITEN_MERKER_STAND_ENDE + html;
    try { localStorage.setItem(EIGEN + merk, mitStand); }
    catch (e) { seitenCacheLeeren(); liste = [merk]; localStorage.setItem(EIGEN + merk, mitStand); }
    localStorage.setItem(EIGEN + SEITEN_LISTE, JSON.stringify(liste));
  } catch (e) { /* kein Speicher: ohne gemerkte Seite */ }
}
function vorschauHolen(merk, jetzt = heute) {
  const html = speicher.l(merk, "");
  if (!html.startsWith(SEITEN_MERKER_STAND)) return null;
  const ms = Number(html.slice(SEITEN_MERKER_STAND.length, html.indexOf(SEITEN_MERKER_STAND_ENDE)));
  const stand = new Date(ms);
  return Number.isFinite(ms) && ms > 0 && stand.toDateString() === jetzt.toDateString() ? {html, stand} : null;
}
const KERN_LAEDT = "laedt";
const VORSCHAU_SPERRE = "Einen Moment, die App wird noch aktualisiert.";
const kernLaedt = () => document.documentElement.dataset.kern === KERN_LAEDT;
function vorschauBand(stand) {
  const zeit = `${pad(stand.getHours())}:${pad(stand.getMinutes())}`;
  return `<div class="demo-band vorschau-band" role="status"><span><b>Wird aktualisiert …</b> <span>Stand von ${zeit}</span><span class="band-lang">, Eintragen geht gleich wieder</span></span></div>`;
}
function vorschauSperren() {
  [...$("#inhalt").children].forEach(k => { if (!k.classList.contains("vorschau-band")) k.inert = true; });
  document.body.dataset.vorschau = "";
}
function vorschauMeldet() {
  if (document.body.dataset.vorschau === undefined) return false;
  toast(VORSCHAU_SPERRE);
  return true;
}
function vorschauEnde() { delete document.body.dataset.vorschau; }
async function neuLaden() {
  const bis = Date.now() + NEU_LADEN_HOECHSTENS_MS;
  while ((netzLaeuft || SCHREIBEN_OFFEN > 0) && Date.now() < bis) await new Promise(ok => setTimeout(ok, NEU_LADEN_WARTEN_MS));
  if (rueckId) rueckSchliessen(true);
  seitenCacheLeeren(); location.reload();
}
const MIT_VERSIONSPRUEFUNG = ["server", "browser"];
const VERSION_TAKT = 900000;
const NEU_LADEN_WARTEN_MS = 200;
const NEU_LADEN_HOECHSTENS_MS = 5000;                   // länger wartet niemand auf einen Knopf; ein normaler Sync ist binnen weniger Sekunden fertig
const NEUE_VERSION_MELDUNG = "Es gibt eine neue Version der App. Bitte neu laden.";
function neueVersionMelden() {
  if (NEUE_VERSION) return;
  NEUE_VERSION = true;
  toast(NEUE_VERSION_MELDUNG);
  $("#inhalt")?.insertAdjacentHTML("afterbegin", neueVersionBand());
}
function versionBeobachten() {
  if (!MIT_VERSIONSPRUEFUNG.includes(PLATTFORM)) return;
  setInterval(versionPruefen, VERSION_TAKT);
  zurueckGedrosselt(versionPruefen);
  if (PLATTFORM === "browser") navigator.serviceWorker?.getRegistration().then(wartendeBeobachten).catch(() => {});
}
async function versionPruefen() {
  if (document.hidden || NEUE_VERSION || ohneNetz()) return;
  try { await versionJetzt(); } catch (e) { /* ohne Verbindung: später noch einmal */ }
}
const OHNE_DIENST_SKRIPT = "ohne Dienst-Skript";               // Fehlerkennung für versionJetzt, damit der Knopf den privaten Modus eigens benennt
async function versionJetzt() {
  if (PLATTFORM !== "browser") { await api("GET", "/version"); return NEUE_VERSION; }
  const reg = await navigator.serviceWorker?.getRegistration();
  if (!reg) throw new Error(OHNE_DIENST_SKRIPT);             // privater Modus oder ohne Service Worker: nichts gefragt, also nicht „aktuell“
  await reg.update();
  return NEUE_VERSION || !!(reg.installing || reg.waiting);
}
function wartendeBeobachten(reg) {
  if (!reg) return;
  const pruefen = () => { if (reg.waiting && navigator.serviceWorker.controller) neueVersionMelden(); };
  const folgen = w => w?.addEventListener("statechange", pruefen);
  folgen(reg.installing);
  reg.addEventListener("updatefound", () => folgen(reg.installing));
  pruefen();
}
let SYNC_EINGERICHTET = false;                                         // aus dem Stand des Synchronisierens (Maßstab des Kerns); dann erinnert das Synchronisieren
function tageSeitSicherung() { const t = Date.parse(speicher.l("ho_gesichert", "")); return isNaN(t) ? null : Math.floor((Date.now() - t) / 864e5); }
function sichernFaellig() {
  if (PLATTFORM !== "browser" || SYNC_EINGERICHTET || !DEMO || DEMO.aktiv || DEMO.leer) return false;
  const tage = tageSeitSicherung();
  return tage === null || tage >= zutunSicherungTage(KONFIG);
}
const JAHRESSEITEN = ["jahr", "urlaub", "krank", "sondertage", "steuer"];        // nur diese Seiten zeigen ein ganzes Jahr; alle anderen blättern selbst (Monat, Woche) oder wählen im Formular (Export)
const PLAN_VORLAUF_MONAT = 11;                                                    // ab diesem Monat bieten Brückentage und Einstellungen auch das Folgejahr an (wie zutun.PLAN_VORLAUF_MONAT)
const planungsjahre = d => d.getMonth() + 1 >= PLAN_VORLAUF_MONAT ? [d.getFullYear(), d.getFullYear() + 1] : [d.getFullYear()];
const adressJahr = (name, teil) => JAHRESSEITEN.includes(name) && /^\d{4}$/.test(teil || "") && +teil >= ZEIT_JAHR_MIN && +teil <= ZEIT_JAHR_MAX ? +teil : null;
const JAHR_PLANUNG = "planung";                                                   // gültiger zweiter Teil ohne Jahr: #/urlaub/planung
const adressJahrWahl = (name, teil, aktuell) => adressJahr(name, teil) ?? (JAHRESSEITEN.includes(name) && teil && teil !== JAHR_PLANUNG ? heute.getFullYear() : aktuell);
function jahrLeiste(name, unter) {
  const arbeitszeit = name === "einstellungen" && unter === "arbeitszeit", bis = planungsjahre(heute).at(-1);
  if (arbeitszeit) jahr = Math.min(jahr, bis);
  $("#j-anzeige").textContent = jahr;
  document.querySelector(".jahr").style.display = JAHRESSEITEN.includes(name) || arbeitszeit ? "" : "none";
  $("#j-vor").disabled = arbeitszeit && jahr >= bis;
  $("#j-heute").classList.toggle("anderes-jahr", jahr !== heute.getFullYear());
}
const hashTeile = () => (location.hash.replace(/^#\/?/, "") || "start").split("/");
const seitenName = () => Object.hasOwn(SEITEN, hashTeile()[0]) && !navWeg(hashTeile()[0]) ? hashTeile()[0] : "start";   // abgeschaltete Seite: Live-Stand (start)
function demoVorLaden(name) {
  return DEMO || name === "start" ? null : api("GET", "/demo").then(d => { DEMO = d; }, () => { DEMO = {}; });
}
function fokusMarke(inhalt) {
  const e = document.activeElement;
  if (!e || e === inhalt || !inhalt.contains(e)) return null;
  const aktion = e.dataset.klick, klassen = [...e.classList].map(k => "." + CSS.escape(k)).join("");
  const attribut = (name, wert) => "[" + name + '="' + CSS.escape(wert) + '"]';      // keine Vorlage: ein Selektor ist kein HTML (Wächter test_innerhtml_esc)
  const kandidaten = [e.id && "#" + CSS.escape(e.id), aktion && attribut("data-klick", aktion) + (e.dataset.arg ? attribut("data-arg", e.dataset.arg) : ""),
    klassen && e.tagName.toLowerCase() + klassen];
  return kandidaten.find(k => k && inhalt.querySelectorAll(k).length === 1) || "";
}
function fokusZurueck(inhalt, marke, hintergrund) {
  if (marke === null) return;
  const ziel = marke ? inhalt.querySelector(marke) : null;
  if (hintergrund && ziel?.matches(TEXTFELD)) return;                    // Einfügemarke und Auswahl des neuen Felds wären leer: dann lieber nichts anfassen
  ziel?.focus({preventScroll: true});
  if (document.activeElement !== ziel && !hintergrund) $("#titel").focus({preventScroll: true});   // Gegenstück fehlt oder ist verborgen (Leiste „Regeln speichern“)
}
function inhaltSetzen(html, nurBeiAenderung) {
  const inhalt = $("#inhalt");
  if (nurBeiAenderung && html === inhaltSetzen.html && inhaltSetzen.erstes && inhalt.firstChild === inhaltSetzen.erstes) return false;
  const marke = fokusMarke(inhalt);
  inhalt.innerHTML = html; beschriften(inhalt);
  inhaltSetzen.html = html; inhaltSetzen.erstes = inhalt.firstChild;
  fokusZurueck(inhalt, marke, nurBeiAenderung);
  return true;
}
async function zeigen(nurVorschau = false, nurBeiAenderung = false) {
  adresseUmstellen();
  nachtragVergessen(location.hash);
  const demoLaden = nurVorschau ? null : demoVorLaden(seitenName());
  const teile = hashTeile(), name = seitenName();
  if (name !== "export") exportWahl = null;                           // Export: beim Öffnen heute, aus dem Monat dessen Monat (#/export/JJJJ/M)
  else if (teile[1] && !exportWahl) exportWahl = {j: +teile[1], m: Math.min(12, Math.max(1, +teile[2] || 1)), nj: +teile[1]};
  if (location.hash !== zeigen.letzte) jahr = adressJahrWahl(name, teile[1], jahr);   // nur beim Ankommen: ‹ › blättern danach frei
  jahrLeiste(name, teile[1]);
  const b = bereichVon(name)[0];
  reiterZeichnen(name);
  $("#titel").textContent = kopfTitel(name, teile[1]);
  hilfeKnopfSetzen(name);
  document.body.dataset.seite = name;
  zeitSpalteAnpassen();
  document.title = fensterTitel(name) + " · Zeiterfassung";
  const eltern = elternSeite(name, teile[1]);
  $("#zurueck").classList.toggle("da", zurueckDa(name));
  $("#zurueck").classList.toggle("unter", !!eltern);                 // Unterseite: Pfeil auch in der Web-Darstellung, sonst fehlt der Weg zur Liste
  $("#zurueck").setAttribute("aria-label", zurueckName(eltern));
  const aktiv = (a, an) => { a.classList.toggle("on", an); an ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"); };
  document.querySelectorAll("#nav a").forEach(a => aktiv(a, a.dataset.t === b));
  document.querySelectorAll("#seitennav a").forEach(a => aktiv(a, a.dataset.t === b));
  navAnpassen();
  const mein = ++zeigenZaehler;                                       // nur die jüngste Anforderung darf die Seite füllen (schnelles Wechseln)
  const merk = SEITEN_MERKER + location.hash;                          // zuletzt gezeigte Seite sofort anzeigen, dann mit frischen Daten ersetzen
  if (zeigen.letzte !== location.hash) {                              // Seitenwechsel: gemerkte Fassung oder Platzhalter, nie die alte Seite unter dem neuen Titel
    const vorschau = kernLaedt() ? vorschauHolen(merk) : null;      // Web-App beim Start: auch den Live-Stand, aber nur von heute
    const alt = kernLaedt() ? vorschau?.html : name !== "start" || OHNE_NETZ ? speicher.l(merk, "") : "";   // beim Laden nichts Älteres ohne Band
    $("#inhalt").innerHTML = (vorschau ? vorschauBand(vorschau.stand) : "") + reiterHuelle(alt || `<div class="lade" role="status" aria-busy="true" aria-label="Lädt …"></div>`);
    if (vorschau) { beschriften($("#inhalt")); vorschauSperren(); window.startEnde?.(); }   // gemerkte Seite steht: Kopf zeigen
    zeigen.y = scrollGemerkt();                                       // zurück aus der Hilfe: Position der Seite wie vor dem „?“
    if (zeigen.letzte !== undefined) scrollTo(0, zeigen.y || 0);
    const seite = name + "/" + unterseiteName(name, teile[1]);
    if (zeigen.letzte !== undefined && seite !== zeigen.letzteSeite && !document.activeElement?.closest("[role=tablist]")) $("#titel").focus({preventScroll: true});
    zeigen.vorige = zeigen.letzte; zeigen.letzte = location.hash; zeigen.letzteSeite = seite;   // vorige: Ziel des Zurück-Pfeils einer Unterseite
  }
  quoteLiveStand = null;                                             // jede Seite meldet selbst, was sie live zeigt (bausteine/quote_ampel.js)
  if (nurVorschau) return;
  try { if (demoLaden) await demoLaden; window.nachher = null; const html = await SEITEN[name](), nachher = window.nachher; window.nachher = null; if (mein !== zeigenZaehler) return; OHNE_NETZ = false; const y = zeigen.y ?? scrollY; zeigen.y = null; vorschauEnde(); if (inhaltSetzen(baender() + reiterHuelle(html), nurBeiAenderung)) { delete $("#inhalt").dataset.geaendert; LAUFEND_STAND = ""; scrollTo(0, y); seiteMerken(merk, demoBanner() + html); } else if (!speicher.l(merk, "")) seiteMerken(merk, demoBanner() + html); if (nachher) { nachher(); window.nachher = null; } }
  catch (e) {
    if (mein !== zeigenZaehler) return;
    if (!e.ohneNetz && !e.status) fehlerMerken(e.message);          // Fehler beim Zeichnen der Seite (Meldungen des Dienstes tragen einen Status)
    const alt = e.ohneNetz ? speicher.l(merk, "") : "";               // ohne Verbindung: die zuletzt gesehene Fassung bleibt stehen, klar gekennzeichnet
    OHNE_NETZ = !!e.ohneNetz; delete $("#inhalt").dataset.geaendert; vorschauEnde();
    $("#inhalt").innerHTML = alt ? OHNE_NETZ_BAND + reiterHuelle(alt) : reiterHuelle(fehlerTitel() + meldung(seitenFehlerText(e)) + fehlerKnoepfe(e, name));
    if (alt) beschriften($("#inhalt"));
  }
  document.body.classList.add("gestartet"); window.startEnde?.();   // erste Seite steht: der Ladekreis gilt nur bis hierher, Kopf und Leisten ab hier (browserpruefung.js)
}
const FEHLER_SEITE_TEXT = "Die Seite ließ sich gerade nicht anzeigen. Bitte „Neu versuchen“ tippen.";
const FEHLER_SEITE_TITEL = "Seite nicht angezeigt";
function fehlerTitel() {
  return `<h2 class="sr">${FEHLER_SEITE_TITEL}</h2>`;
}
function seitenFehlerText(e) {
  if (e.status || e.ohneNetz) return e.message;
  console.error(e);
  return FEHLER_SEITE_TEXT;
}
const NICHT_BEREIT_STATUS = 503;
const neuLadenKnopf = e => e.status === NICHT_BEREIT_STATUS ? `<button class="btn" ${kl("neuLaden")}>Neu laden</button>` : "";
function fehlerKnoepfe(e, name) {
  const weiter = e.anmelden ? `<button class="btn" ${kl("neuLaden")}>Anmelden</button>` : neuLadenKnopf(e) || `<button class="btn" ${kl("zeigen")}>Neu versuchen</button>`;
  return `<div class="knoepfe">${weiter}${name === "start" ? "" : `<a class="btn" href="#/start">Zum ${NAME_START}</a>`}</div>`;
}
const OHNE_NETZ_BAND =`<div class="demo-band ohne-netz" role="status"><span><b>Keine Verbindung</b><span class="band-lang"> · Anzeige vom letzten Stand, Eintragen geht erst wieder mit Verbindung</span></span><button ${kl("zeigen")}>Neu versuchen</button></div>`;
function setJahr(j) { jahr = j; zeigen(); }
function monatWechsel(d) { monat += d; if (monat < 1) { monat = 12; jahr--; } if (monat > 12) { monat = 1; jahr++; } }


const HO_MODI = {grenze: "mit Grenze", ohne: "ohne Grenze", kein: "kein Homeoffice", nur: "nur Homeoffice"};
const KIND_KRANK_DIENSTE = {"gesetzlich": "Gesetzlich (§ 45 SGB V)", "beamte_by": "Beamte Bayern (UrlMV)", "eigen": "Eigener Wert"};   // wie konfig.KIND_KRANK_DIENSTE
const ZUSATZURLAUB_ARTEN = {"keiner": "Keiner", "schwerbehinderung": "Schwerbehinderung", "eigen": "Eigener Wert"};   // wie konfig.ZUSATZURLAUB_ARTEN
const DIENSTVERHAELTNISSE = {"angestellt": "Angestellte und andere", "beamte_by": "Beamte Bayern", "eigen": "Eigene Frist"};   // wie konfig.DIENSTVERHAELTNISSE (Frist des Resturlaubs)
const VORLAGEN = {"Vollzeit 40 Std.": {"wochenstunden": 40, "arbeitstage": "Mo,Di,Mi,Do,Fr"}, "Vollzeit 40,5 Std.": {"wochenstunden": 40.5, "arbeitstage": "Mo,Di,Mi,Do,Fr"}, "Teilzeit 30 Std.": {"wochenstunden": 30, "arbeitstage": "Mo,Di,Mi,Do,Fr"}, "Teilzeit 20 Std.": {"wochenstunden": 20, "arbeitstage": "Mo,Di,Mi,Do,Fr"}};
const vorlagenKnoepfe = klick => `<div class="knoepfe vorlagen" role="group" aria-label="Arbeitszeit-Vorlagen">${Object.keys(VORLAGEN).map(n => `<button type="button" ${kl(klick, n)}>${esc(n)}</button>`).join("")}</div>`;
const UMZUG_TITEL = "Auf ein anderes Gerät umziehen";
const UMZUG_SYNC = () => `<h4>Beide Geräte weiter nutzen: Synchronisieren</h4><ol><li>Am alten Gerät unter ${weg("sync")} einen Speicherort und ein Sync-Passwort wählen, oder dort „Code anzeigen“.</li>
  <li>Am neuen Gerät denselben Speicherort mit demselben Passwort wählen, oder den Code mit „Koppeln“ eingeben.</li><li>Einträge und Regeln kommen von selbst, danach bleiben beide Geräte gleich.</li></ol>
  <div class="knoepfe"><a class="btn" href="#/sync">Zum Synchronisieren</a></div>`;
const UMZUG_SICHERUNG = () => `<h4>Einmal umziehen: Sicherung</h4><ol><li>Am alten Gerät unter ${weg("sicherung")} eine Sicherung erstellen und die Datei speichern.</li>
  <li>Die Datei auf das neue Gerät bringen, etwa per Mail, USB-Stick oder Cloud-Ordner.</li><li>Am neuen Gerät unter ${weg("sicherung")} die Datei mit „Wiederherstellen“ einspielen.</li></ol>
  <div class="knoepfe"><a class="btn" href="#/sicherung">Zur Sicherung</a></div>`;
const UMZUG_KEIN_WEG = () => `<p class="hinweis">Synchronisieren und Sicherung sind ausgeschaltet. Schalte eins davon unter ${weg("einstellungen", "module")} ein.</p>
  <div class="knoepfe"><a class="btn" href="#/einstellungen/module">Zu den Modulen</a></div>`;
const UMZUG_NUR_AM_GERAET = () => `<p class="hinweis">Synchronisieren lässt sich hier nicht einrichten. Öffne die App direkt am Gerät oder schalte die Sicherung unter ${weg("einstellungen", "module")} ein.</p>
  <div class="knoepfe"><a class="btn" href="#/einstellungen/module">Zu den Modulen</a></div>`;
function umzugBlatt() {
  const wege = [modulAn("abgleich") && !FERN ? UMZUG_SYNC() : "", modulAn("sicherung") ? UMZUG_SICHERUNG() : ""].join("");
  blatt(`<h3>${UMZUG_TITEL}</h3><p class="hinweis">Deine Daten liegen nur auf deinen Geräten. So kommen sie auf ein neues:</p>${wege || (modulAn("abgleich") ? UMZUG_NUR_AM_GERAET() : UMZUG_KEIN_WEG())}
    <div class="knoepfe"><button type="button" ${kl("blattZu")}>Schließen</button></div>`);
}
const modulAn = n => !(KONFIG.module_aus || []).includes(n);
let LETZTER_OFFEN = false;
const syncErlaubt = () => modulAn("abgleich") || LETZTER_OFFEN;
async function letzterSync() {
  LETZTER_OFFEN = true;
  try {
    if (PLATTFORM === "browser") {                             // abmelden nur, wenn GitHub (falls verbunden) und die Ablage (falls da) den Stand haben
      const github = await githubSync(true) !== false, netz = KEINE_ABLAGE || !EIGEN ? null : await netzSync();
      const ablage = KEINE_ABLAGE || !EIGEN || syncOk(netz) || !(await api("GET", "/abgleich")).passwort;
      if (github && ablage) await api("POST", "/abgleich/abmelden", {});
    }
    else await api("POST", "/abgleich/jetzt", {});             // gelingt er nicht (keine Verbindung), versucht es die Automatik weiter
  } catch (e) {}
  LETZTER_OFFEN = false;
}
async function letzterNachholen(stand) {
  if (PLATTFORM !== "browser" || modulAn("abgleich") || LETZTER_OFFEN || rueckId) return;
  KEINE_ABLAGE = KEINE_ABLAGE || aufPages();
  try { if ((stand || await api("GET", "/abgleich")).letzter_offen && !LETZTER_OFFEN) await letzterSync(); } catch (e) { /* ohne Verbindung: beim nächsten Mal */ }
}
const md = n => ` data-modul="${n}"`;
const ART_MODUL = {gleittag: "gleittage", familientag: "familientage", angespart: "angespart", freizeit: "freizeit", krank: "krank", krank_attest: "krank", krank_dienst: "krank", sonderurlaub_tag: "sonderurlaub", kind_krank: "kind_krank", dienstbefreiung_tag: "dienstbefreiung"};
const artAn = k => !ART_MODUL[k] || modulAn(ART_MODUL[k]);
const SEITE_MODUL = {monat: "monat", woche: "woche", horest: "horest", jahr: "jahr", urlaub: "urlaub", krank: "krank", steuer: "nachweis", export: "export", sicherung: "sicherung", sync: "abgleich", hilfe: "hilfe", monatsnachweis: "monatsnachweis"};
const SONDERTAGE_MODULE = ["sonderurlaub", "kind_krank", "dienstbefreiung", "freizeit"];   // Reiter Sondertage, solange eines davon an ist
const hoModus = () => KONFIG.ho_modus || "grenze";
const mitGrenze = () => hoModus() === "grenze";
const einOrt = () => ({kein: "dst", nur: "ho"})[hoModus()] || "";                 // nur ein Arbeitsort: nichts zu wählen, keine Quote
const orteText = (ho, dst) => einOrt() ? `Arbeitszeit ${(einOrt() === "ho" ? ho : dst) || "–"}` : [ho && `HO\u00a0${ho}`, dst && `Büro\u00a0${dst}`].filter(Boolean).join(" · ") || "HO\u00a0– · Büro\u00a0–";   // Ort und Wert je eine Angabe
const ortVersteckt = (ort, wert) => einOrt() && einOrt() !== ort && !wert ? ' data-stil="display:none"' : "";   // ein alter Wert am anderen Ort bleibt sichtbar
const festerOrt = id => `<div class="seg" id="${id}" data-stil="display:none"><button type="button" data-v="${einOrt()}" class="on"></button></div>`;
const segHtml = (wahl, akt, o = {}) => `<div class="seg${o.klasse ? " " + o.klasse : ""}"${o.id ? ` id="${o.id}"` : ""}${o.name ? ` data-n="${o.name}"` : ""} role="group"${o.label ? ` aria-label="${o.label}"` : ""}${o.beschriftet ? ` aria-labelledby="${o.beschriftet}"` : ""}>${wahl.map(([k, t]) => `<button type="button"${o.knopfId ? ` id="${o.knopfId}${k}"` : ""} class="${k === akt ? "on" : ""}" aria-pressed="${k === akt}" ${o.klick ? kl(o.klick, k) : `data-v="${k}"`}>${t}</button>`).join("")}</div>`;
const wertZeile = (name, wert, klasse = "", zeile = "zeile gr", id = "", mehr = "") => `<div class="${zeile}"${id ? ` id="${id}"` : ""}${mehr}><span>${name}</span><b${klasse ? ` class="${klasse}"` : ""}>${wert}</b></div>`;
const karteMitTitel = (id, titel, inhalt, o = {}) => `<section class="card${o.klasse ? " " + o.klasse : ""}" aria-labelledby="${id}"${o.mehr || ""}><h2 id="${id}">${titel}</h2>${inhalt}</section>`;
const tabelleHtml = (kopf, zeilen, o = {}) => `<div class="tbl${o.huelle ? " " + o.huelle : ""}"><table${o.klasse ? ` class="${o.klasse}"` : ""}${o.label ? ` aria-label="${o.label}"` : ""}><thead><tr>${kopf.map(k => [].concat(k)).map(([t, a = ""]) => `<th scope="col"${a}>${t}</th>`).join("")}</tr></thead><tbody>${zeilen}</tbody></table>${o.nach || ""}</div>`;
const KONTO_TITEL = {gleitzeit: "Gleitzeit-Konto", freizeit: "Freizeitkonto"};
const kontoKarte = (modul, inhalt) => `<div class="card"${md(modul)}><h2>${KONTO_TITEL[modul]}</h2>${inhalt}</div>`;
let tastaturZuletzt = false;
addEventListener("keydown", () => { tastaturZuletzt = true; }, true);
addEventListener("pointerdown", () => { tastaturZuletzt = false; }, true);
const TASTATUR_ANTEIL = 0.75;
const TEXTFELD = "input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=button]):not([type=submit]):not([type=file]):not([type=color]), textarea, [contenteditable=true]";
function tastaturOffen(textfeld, hoehe, bildschirm, touch) {
  return textfeld && touch && hoehe < bildschirm * TASTATUR_ANTEIL;
}
function tastaturBeobachten() {
  const pruefen = () => document.body.classList.toggle("tastatur-offen", tastaturOffen(!!document.activeElement?.matches?.(TEXTFELD),
    window.visualViewport?.height ?? innerHeight, screen.height, navigator.maxTouchPoints > 0));
  for (const e of ["focusin", "focusout"]) document.addEventListener(e, () => setTimeout(pruefen));   // focusout: der Fokus steht erst danach fest
  addEventListener("resize", pruefen);
  window.visualViewport?.addEventListener("resize", pruefen);
}
function ueberschriftFokus(h, o = {}) { h?.focus({...o, focusVisible: tastaturZuletzt}); }
const leerHtml = (text, tag = "div") => `<${tag} class="leer">${text}</${tag}>`;
const VOR_ERFASSUNG_SATZ = "Vor dem Erfassungsbeginn ({datum}) – hier gibt es noch nichts zu zählen.";
const vorErfassungHtml = ab => leerHtml(esc(VOR_ERFASSUNG_SATZ.replace("{datum}", de(ab))));
const auswahlHeute = (id, etikett, werte, gewaehlt, wechsel, heute, was, mehr = "") => `<label for="${id}">${esc(etikett)}</label><div class="feld-heute"><select id="${id}" data-wechsel="${wechsel}"${mehr}>${werte.map(([w, t]) => `<option value="${w}"${w === gewaehlt ? " selected" : ""}>${esc(t)}</option>`).join("")}</select><button type="button" class="heute-knopf" ${heute}>${esc(was.charAt(0).toUpperCase() + was.slice(1))}</button></div>`;
const auffuellZeile = m => (m.summe.aufgefuellt_min > 0 ? `<br>davon Krank im Dienst aufgefüllt ${esc(m.text.aufgefuellt)}` : "")
  + (m.summe.befreit_min > 0 ? `<br>davon ${BEFREIT_NAME} ${esc(m.text.befreit)}` : "");   // stundenweise Dienstbefreiung zählt im Ist, nicht in der Quote
const BEFREIT_NAME = "Dienstbefreiung";                // Wortwahl der stundenweisen Dienstbefreiung in Zeile, Formular, Monat und Jahr
const quoteKopfHtml = (q, quote, rot, titel, werte, zusatz = "", mitRing = true, grenze = undefined) => `<div class="hero">${mitRing ? ring(q, quote, rot, grenze) : ""}<div class="txt">${titel}${werte}${zusatz}</div></div>`;
const KOPF_ZEIT = {blaettern: r => kl("zeitBlaettern", r), heute: "zeitHeute", datum: "zeitKalenderDatum", kuerzel: "T"};
const KOPF_SPIELRAUM = {blaettern: r => kl("monatBlaettern", r, false), heute: "zuHeute", datum: "monatDatum", kuerzel: "T"};
const KOPF_NAMEN = {tag: ["Vorheriger Tag", "Nächster Tag", "Tag", ""], woche: ["Vorherige Woche", "Nächste Woche", "Woche", "kw-kopf"], monat: ["Vorheriger Monat", "Nächster Monat", "Monat", ""]};
const kopfHtml = (einheit, titel, kalId, wert, a = KOPF_ZEIT) => { const [zurueck, vor, kal, klasse] = KOPF_NAMEN[einheit]; return `<div class="kopf"><button ${a.blaettern(-1)} aria-label="${zurueck}">‹</button><h2${klasse ? ` class="${klasse}"` : ""}>${titel}</h2>
    <div class="kopf-rechts"><span class="kal-wahl"><button type="button" ${kl("zeitKalender", "#" + kalId)} aria-label="${kal} im Kalender wählen">${sym("monat")}</button><input id="${kalId}" type="date" value="${wert}" ${ZEIT_KAL_GRENZEN} data-wechsel="${a.datum}" data-navigation tabindex="-1" aria-hidden="true"></span><button class="heute-knopf" ${kl(a.heute)}${a.kuerzel ? ` title="Zu heute springen (${a.kuerzel})" aria-keyshortcuts="${a.kuerzel}"` : ""}>Heute</button><button ${a.blaettern(1)} aria-label="${vor}">›</button></div></div>`; };
const navWeg = n => (n === "horest" && !mitGrenze()) || (n === "steuer" && hoModus() === "kein") || !modulAn(SEITE_MODUL[n] || "") || (n === "sync" && !MIT_SYNC.includes(PLATTFORM)) || (n === "sondertage" && !SONDERTAGE_MODULE.some(modulAn));
function navAnpassen() {
  document.body.dataset.ohne = (KONFIG.module_aus || []).join(" ");
  stempelAnzeige();                                                   // Symbol und Beschriftung der Stempel-Taste
  document.querySelectorAll("#seitennav a[data-t], #nav a[data-t]").forEach(a => { a.style.display = bereichWeg(a.dataset.t) ? "none" : ""; navBeschriften(a); });
  navPasst();
}

function sperren(knopf, ergebnis) {
  if (!(ergebnis instanceof Promise)) return ergebnis;
  knopf.setAttribute("aria-busy", "true"); knopf.setAttribute("aria-disabled", "true");
  const frei = () => { knopf.removeAttribute("aria-busy"); knopf.removeAttribute("aria-disabled"); };
  ergebnis.then(frei, frei);
  return ergebnis;
}
const beschaeftigt = knopf => knopf.getAttribute("aria-busy") === "true";
const gesperrt = f => ev => beschaeftigt(ev.currentTarget) ? undefined : sperren(ev.currentTarget, f(ev));
function nachDemLaden(text) { try { sessionStorage.setItem(EIGEN + "ho_meldung", text); } catch (e) {} location.reload(); }
let jpOffen = false;
const KLEBE_LUFT = 12;
function monatKlebt() {
  const g = document.querySelector("#inhalt .monat-grid"), l = g?.querySelector(".links");
  if (!l) return;
  const vorher = getComputedStyle(l).position === "sticky", klebt = g.getBoundingClientRect().top + scrollY + l.offsetHeight + KLEBE_LUFT <= innerHeight;
  l.classList.toggle("klebt", klebt);
  if (vorher && !klebt) l.querySelector("details.jp-auf")?.scrollIntoView({block: "nearest"});   // die klebende Spalte springt an ihre Stelle zurück: das gerade Aufgeklappte bleibt im Bild (schmal klebt sie nie, monat.css)
}
function zuHeute() {
  jahr = heute.getFullYear(); monat = heute.getMonth() + 1;
  const seite = location.hash.replace(/^#\/?/, "").split("/")[0];
  if (seite === "monat" || seite === "") {
    window.scrollHeute = true;                    // nur seiteMonat liest das Zeichen; sonst bliebe es für das nächste Öffnen des Monats stehen
    const ziel = `#/monat/${jahr}/${monat}`;
    if (location.hash === ziel) zeigen(); else location.hash = ziel;
  } else zeigen();
}
const BUNDESLAENDER = {BW: "Baden-Württemberg", BY: "Bayern", BE: "Berlin", BB: "Brandenburg", HB: "Bremen", HH: "Hamburg", HE: "Hessen", MV: "Mecklenburg-Vorpommern",
  NI: "Niedersachsen", NW: "Nordrhein-Westfalen", RP: "Rheinland-Pfalz", SL: "Saarland", SN: "Sachsen", ST: "Sachsen-Anhalt", SH: "Schleswig-Holstein", TH: "Thüringen"};
const ZUTUN_RELEASE = "https://github.com/davidsaluda/zeiterfassung-app/releases/latest";   // einzige fremde Adresse (update.RELEASE_SEITE), nur als Link
const ZUTUN_RELEASE_DATEIEN = [ZUTUN_RELEASE + "/download/Zeiterfassung-Windows.zip", ZUTUN_RELEASE + "/download/Zeiterfassung-Android.apk", ZUTUN_RELEASE + "/download/Zeiterfassung-Server-Docker.zip"];
const ZUTUN_ZIEL = /^#\/[\w\/-]*$/;
const WIKI = "https://github.com/davidsaluda/zeiterfassung-app/wiki";   // Anleitung mit Bildern; nur ein Link (neues Fenster), die App lädt von dort nichts (Hilfe und Zu tun)
const ISSUES = "https://github.com/davidsaluda/zeiterfassung-app/issues";   // Fehler melden (Hilfe, nur Android); nur ein Link (neues Fenster), die App lädt von dort nichts
const QUELLTEXT = "https://github.com/davidsaluda/zeiterfassung";   // öffentlicher Quelltext (Source Available, PolyForm Noncommercial), Hilfe „Über diese App“; nur ein Link (neues Fenster), die App lädt von dort nichts
const wikiLink = (text, seite = "", mehr = "") => `<a href="${WIKI}${seite}" target="_blank" rel="noopener"${mehr}>${text}</a>`;
const zutunSicherungTage = k => k.zutun_sicherung_tage;
const zutunSaldoGrenze = k => k.zutun_saldo_grenze ?? 40;
const zutunSaldoMinus = k => k.zutun_saldo_minus ?? zutunSaldoGrenze(k);
function monatBlaettern(richtung, mitAdresse) { monatWechsel(richtung); if (mitAdresse) location.hash = "#/monat/" + jahr + "/" + monat; else zeigen(); }
function kalenderOeffnen(feld) { const k = $(feld); try { k.showPicker(); } catch (e) { k.focus(); k.click(); } }
function monatDatum(iso) {
  if (!iso) return;
  jahr = +iso.slice(0, 4); monat = +iso.slice(5, 7);
  if ((location.hash.replace(/^#\/?/, "").split("/")[0] || "monat") === "monat") location.hash = "#/monat/" + jahr + "/" + monat; else zeigen();
}
// ---- darstellung.js ----
"use strict";
const meldung = t => `<div class="fehler" role="alert">${esc(festText(t))}</div>`;   // Angaben („1970 bis 2200“, „11:30–13:00“) bleiben je eine Zeile
const fehlerKastenDa = box => !!box && box.isConnected !== false && (!box.closest("#blatt") || blattOffen());
function kastenFehler(box, text) { if (fehlerKastenDa(box)) box.innerHTML = meldung(text); else toastFehler(text); }
function formFehler(box, text, {feld = null, felder = [], zeitfelder = "", knopf = null} = {}) {
  if (!fehlerKastenDa(box)) { toastFehler(text); return; }
  const treffer = (felder.find(([anfang]) => text.startsWith(anfang)) || [])[1], zeitfeld = !treffer && zeitfelder && text.startsWith(ZEIT_UNGUELTIG_ANFANG) ? zeitFeldFalsch(document, zeitfelder) : null;
  if (zeitfeld) text = mitKurzform(zeitfeld, mitFeldName(zeitfeld, text));
  else if (treffer) text = kurzformBeiFormat($(treffer), text);
  box.innerHTML = meldung(text); zahlVorProzentFest(box); box.scrollIntoView({block: "nearest"});   // Zeitspanne der Meldung („00:00 bis 23:59“) bleibt eine Zeile
  const f = feld || (treffer && $(treffer)) || zeitfeld, ziel = f || document.activeElement?.closest("button") || knopf;
  if (!ziel) return;
  ziel.setAttribute("aria-describedby", box.id);
  if (f) {
    f.closest("details")?.setAttribute("open", "");                // sonst bekäme ein Feld im zugeklappten Teil keinen Fokus
    f.setAttribute("aria-invalid", "true"); f.addEventListener("input", () => f.removeAttribute("aria-invalid"), {once: true}); f.focus(); f.scrollIntoView({block: "nearest"});   // hatte f den Fokus schon, rollt focus() nicht. Nach dem Kasten: passen beide nicht zusammen ins Bild (Tag-Spalte bei großer Schrift), bleibt das Feld mit Fokus sichtbar (WCAG 2.4.11)
  } else if (document.activeElement !== ziel) { ziel.focus({preventScroll: true}); ziel.scrollIntoView({block: "nearest"}); }
}
function feldName(f) {
  const name = ([...(f.labels?.[0]?.childNodes || [])].filter(n => n.nodeType === TEXT_KNOTEN).map(n => n.textContent).join("").trim() || f.getAttribute("aria-label") || "").trim(),
    gruppe = f.closest("#e-liste") && f.closest("[role=group][aria-label]")?.getAttribute("aria-label");
  return gruppe && name ? `${gruppe}, ${name}` : name;
}
const mitFeldName = (f, text) => { const n = feldName(f); return n && !text.startsWith(n.split(", ").pop()) ? `${n}: ${text}` : text; };
const ZEIT_FORM = /^([01]?\d|2[0-3]):[0-5]\d$/;
const ZEIT_FORM_GEHEN = /^([0-3]?\d|4[0-7]):[0-5]\d$/;
const GEHEN_FELD = /gehen|^e-[hd]b$/;                              // Gehen, im Block und „Homeoffice/Büro bis“ (werden zu Gehen)
const TEXT_KNOTEN = 3;                                             // Node.TEXT_NODE
const ZEIT_UNGUELTIG_ANFANG = "Ungültige Zeit";                   // Anfang von zeit.ZEIT_UNGUELTIG im Kern: die Meldung nennt kein Feld
const zeitFeldFalsch = (wurzel, auswahl) => [...wurzel.querySelectorAll(auswahl)].find(f => f.value.trim() && !(GEHEN_FELD.test(f.id) ? ZEIT_FORM_GEHEN : ZEIT_FORM).test(feldWert(f))) || null;
const stilSetzen = e => { e.style.cssText = e.dataset.stil; };
const TIPPBAR = ".tag[data-d], .kz[data-d], tr.klick, #stempel-banner";          // Zeilen, Kacheln und das Band der Stempeluhr, die sich antippen lassen
function linksAufAbgeschaltetes(wurzel) {
  wurzel.querySelectorAll('a[href^="#/"]').forEach(a => {
    if (!navWeg(a.getAttribute("href").slice(2).split("/")[0])) return;
    if (a.classList.contains("btn")) a.remove(); else a.removeAttribute("href");
  });
}
function beschriften(wurzel) {
  linksAufAbgeschaltetes(wurzel);
  wurzel.querySelectorAll(TIPPBAR).forEach(e => {                 // auch mit der Tastatur erreichbar (Tab, dann Enter oder Leertaste)
    if (e.tabIndex >= 0) return;
    e.tabIndex = 0;
    if (e.tagName === "DIV") e.setAttribute("role", "button");    // Tabellenzeilen behalten ihre Rolle
  });
  wurzel.querySelectorAll("label:not([for])").forEach(l => {
    if (l.querySelector("input,select")) return;
    const n = l.nextElementSibling; if (!n) return;
    const felder = n.matches("input,select") ? [n] : [...n.querySelectorAll("input,select")];
    if (felder.length === 1 && !felder[0].closest("label")) { if (!felder[0].getAttribute("aria-label")) felder[0].setAttribute("aria-label", l.textContent.trim()); }
    else if (n.querySelectorAll("input,select,button").length > 1 && !n.hasAttribute("role")) {
      n.setAttribute("role", n.querySelector("input[type=radio]") ? "radiogroup" : "group"); n.setAttribute("aria-label", l.textContent.trim());
    }
  });
  stepperBenennen(wurzel);
  wurzel.querySelectorAll(GEWAEHLT).forEach(gewaehltMelden);
  wurzel.querySelectorAll(SCHALTER).forEach(e => e.setAttribute("role", "switch"));   // an/aus meldet das Kästchen selbst (checked), ein aria-checked veraltete
  zahlVorProzentFest(wurzel);
}
function stepperBenennen(wurzel) {
  wurzel.querySelectorAll(".stepper").forEach(s => {
    const feld = s.querySelector("input"), [weniger, mehr] = s.querySelectorAll("button");
    const name = (feld?.getAttribute("aria-label") || feld?.labels?.[0]?.textContent || "").split(" (")[0].trim();   // ohne Zusatz in Klammern
    if (!name || !weniger || !mehr) return;
    weniger.setAttribute("aria-label", `${name}: ${STEPPER_WENIGER}`);
    mehr.setAttribute("aria-label", `${name}: ${STEPPER_MEHR}`);
  });
}
const ZAHL_VOR_PROZENT = /(\d) %/g;
const ZAHL_VOR_EINHEIT = /(?<=\d) (?=(?:Std\.|h|Stunden?|Min\.|Minuten?|Uhr|\p{L}*[tT]age?n?|Wochen?|Monate?n?|Jahre?n?)(?![\p{L}\d]))/gu;
const WERTPAAR = /(?<=\d) (von|bis|aus) (?=[+−]?\d)/g;
const SPANNE = /(?<=\d)–(?=\d)/g;
const ORDNUNGSZAHL = /(?<=(?<![\d.])\d{1,2}\.) (?=\p{L})/gu;
const STUNDEN_GRENZE = /(\d)-(Stunden)-(Grenze)/g;
const festText = t => String(t).replace(ZAHL_VOR_PROZENT, "$1\u00a0%").replace(ZAHL_VOR_EINHEIT, "\u00a0").replace(WERTPAAR, "\u00a0$1\u00a0").replace(SPANNE, "–\u2060").replace(ORDNUNGSZAHL, "\u00a0").replace(STUNDEN_GRENZE, "$1\u2011$2\u2011$3");
function zahlVorProzentFest(wurzel) {
  const gang = document.createTreeWalker(wurzel, NodeFilter.SHOW_TEXT);
  for (let n = gang.nextNode(); n; n = gang.nextNode()) {
    const fest = festText(n.data);
    if (fest !== n.data) n.data = fest;
  }
}
const GEWAEHLT = ".seg > button:not([role=tab]), .farben > button, .varianten > button, .auto-knopf";   // Reiter melden aria-selected, nicht aria-pressed
const SCHALTER = ".zeile > input[type=checkbox]";
const gewaehltMelden = b => b.setAttribute("aria-pressed", String(b.classList.contains("on") || b.classList.contains("gew")));
const pad = n => String(n).padStart(2, "0");
const komma = n => String(n).replace(".", ",");
const anzahl = (n, eins, viele) => `${komma(n)} ${n === 1 ? eins : viele}`;
const tage = n => anzahl(n, "Tag", "Tage");
const minusHinweis = u => u.rest < 0 ? `<p class="hinweis ur-minus">Im Minus: ${tage(-u.rest)} mehr Urlaub eingetragen als verfügbar. Das geht, zum Beispiel als Vorgriff. Kläre es mit deinem Arbeitgeber.</p>` : "";
const iso = (j, m, t) => `${j}-${pad(m)}-${pad(t)}`;
const minuten = t => { const m = /^(\d+):(\d\d)$/.exec(t || ""); return m ? +m[1] * 60 + +m[2] : 0; };
const saldoKlasse = m => m < 0 ? "minus" : (m > 0 ? "plus" : "");                   // Saldo und Konten: minus rot, plus grün, null neutral
const hhmm = (m, vorz) => { const a = Math.abs(m); return (m < 0 ? "−" : (vorz && m > 0 ? "+" : "")) + pad(Math.floor(a / 60)) + ":" + pad(a % 60); };
const LAUFEND_PAUSE_HINWEIS = " (Uhr läuft)";
const uhrText = (z, einzeln) => einzeln && z.eintraege?.length ? (z.kommen ? `${z.kommen}–${z.gehen} · ` : "") + `${z.eintraege.length} ${z.eintraege.length === 1 ? "Eintrag" : "Einträge"}` : !z.kommen ? "" : `${z.kommen}–${z.gehen} · Pause ${z.eintraege?.length ? z.eintraege_pause || hhmm(0) : z.pause}${z.laufend_ausgleich_min ? LAUFEND_PAUSE_HINWEIS : ""}`;
const pauseAuto = dauer => (KONFIG.pausen || []).reduce(([p, vorher], [ab, pause]) => [dauer > ab ? Math.max(p, Math.min(pause, dauer - ab + vorher)) : p, pause], [0, 0])[0];
const KAPPZEIT_AB = "2026-11-26";
const REGELZEIT_VORGABE = [360, 1200];
const TAGESGRENZE_VORGABE = 600;
const PAUSE_AUS = -1;
const handEintrag = text => !text ? 0 : minuten(text) === 0 ? PAUSE_AUS : minuten(text);
const kappRegeln = datum => !datum || datum < KAPPZEIT_AB ? [null, null] : [KONFIG.regelzeit_an === false ? null : KONFIG.regelzeit || REGELZEIT_VORGABE, KONFIG.tagesgrenze_an === false ? null : KONFIG.tagesgrenze_min || TAGESGRENZE_VORGABE];
const ACHSE_TAGE = {};
function achseMerken(z) {
  if (z && z.achse) ACHSE_TAGE[z.datum] = z.achse;
}
function aufAchse(b, datum) {
  const [ab, um] = ACHSE_TAGE[datum] || [Infinity, 0], achse = w => w >= ab ? w + um : w;
  b.forEach(x => {
    if (x.echt) { [x.k, x.g] = x.echt; return; }
    const k = achse(x.k), g = achse(x.g), doppelt = um > 0 && x.g >= ab - um && x.g < ab;
    [x.k, x.g] = [k, g > k || !doppelt ? g : x.g + um];
  });
  const ort = x => x.art || "";
  b.sort((a, c) => a.k - c.k || c.g - a.g || c.p - a.p || (ort(a) < ort(c) ? -1 : ort(a) > ort(c) ? 1 : 0));
  return achse;
}
function tagRechnen(b, ohneMin, datum, freigabe) {
  const achse = aufAchse(b, datum), [rz, grenze] = kappRegeln(datum), [von, bis] = (rz || [0, 2880]).map(achse), summe = f => b.reduce((s, x) => s + f(x), 0);
  let bisher = b.length ? b[0].k : 0;
  b.forEach(x => { const ab = Math.max(x.k, bisher); x.s = [ab, Math.max(ab, x.g)]; bisher = Math.max(bisher, x.g); });
  const innen = x => Math.max(0, Math.min(x.s[1], bis) - Math.max(x.s[0], von)), hand = x => Math.max(0, x.p);
  const abziehen = (n, bloecke = b) => [...bloecke].reverse().forEach(x => { const weg = Math.min(n, x.m); x.m -= weg; n -= weg; });
  b.forEach(x => { x.m = Math.max(0, innen(x) - hand(x)); });
  if (!b.length) return {kapp: 0, pause: 0};
  const drin = b.filter(x => innen(x) || (von <= x.k && x.k < bis));
  if (drin.some(x => x.p !== PAUSE_AUS)) {
    const gesamt = Math.min(Math.max(...drin.map(x => x.g)), bis) - Math.max(drin[0].k, von);
    abziehen(Math.max(0, pauseAuto(gesamt) - Math.max(0, gesamt - summe(innen)) - summe(x => Math.min(hand(x), innen(x)))), b.filter(x => x.p !== PAUSE_AUS));   // Überlappung ist keine negative Lücke
  }
  const pause = summe(innen) - summe(x => x.m), vorGrenze = summe(x => x.m);
  if (grenze && !freigabe) abziehen(Math.max(0, vorGrenze + ohneMin - grenze));
  return {kapp: summe(x => x.s[1] - x.s[0] - innen(x)) + vorGrenze - summe(x => x.m), pause};
}
const pausenText = (stufen = KONFIG.pausen || []) => stufen.length ? stufen.map(([ab, p]) => `über ${zeitText(ab)} Std. ${zeitText(p)} Pause`).join(", ") : "keine Pause";
const de = d => `${d.slice(8)}.${d.slice(5, 7)}.${d.slice(0, 4)}`;
const kappungTag = mt => `${String(mt).slice(3)}.${String(mt).slice(0, 2)}.`;

const SYM = {
  start: '<path d="M4 11.5 12 4l8 7.5V20H4z"/><path d="M10 20v-6h4v6"/>',
  monat: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17"/>',
  wolke: '<path d="M7 18.5h10.2a4.3 4.3 0 0 0 .6-8.56A6.2 6.2 0 0 0 5.9 9.6 4.5 4.5 0 0 0 7 18.5z"/>',
  sonne: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/>',
  mond: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
  heute: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17"/><circle cx="12" cy="15" r="2.2" fill="currentColor"/>',
  horest: '<circle cx="12" cy="13" r="8"/><path d="M12 13V8.5M9.5 2.5h5"/>',
  jahr: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  urlaub: '<path d="M3 20h18M12 20V9"/><path d="M12 9c-4-1-7 1-8 4 3-1 6 0 8-4zM12 9c4-1 7 1 8 4-3-1-6 0-8-4zM12 9c0-3 2-5 5-5-1 3-3 5-5 5z"/>',
  krank: '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><path d="M12 8v8M8 12h8"/>',
  steuer: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  einstellungen: '<circle cx="12" cy="12" r="3"/><path d="M18.7 10.4 20.9 10.7 20.9 13.3 18.7 13.6 17.9 15.7 19.2 17.4 17.4 19.2 15.7 17.9 13.6 18.7 13.3 20.9 10.7 20.9 10.4 18.7 8.3 17.9 6.6 19.2 4.8 17.4 6.1 15.7 5.3 13.6 3.1 13.3 3.1 10.7 5.3 10.4 6.1 8.3 4.8 6.6 6.6 4.8 8.3 6.1 10.4 5.3 10.7 3.1 13.3 3.1 13.6 5.3 15.7 6.1 17.4 4.8 19.2 6.6 17.9 8.3z" stroke-linejoin="round"/>',
  woche: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 14h8"/>',
  planung: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17M8 15l2.5 2.5L16 13"/>',
  export: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 16v4h16v-4"/>',
  sync: '<path d="M7 18.5h10.2a4.3 4.3 0 0 0 .6-8.56A6.2 6.2 0 0 0 5.9 9.6 4.5 4.5 0 0 0 7 18.5z"/>',
  sicherung: '<path d="M12 3l8 3v6c0 4.5-3.2 7.8-8 9-4.800-1.200-8-4.500-8-9V6z"/><path d="M8.500 12l2.500 2.500 4.500-4.500"/>',
  darstellung: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor" stroke="none"/>',
  hilfe: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.6 2.2c-.8.4-1.1 1-1.1 1.8M12 17h.01"/>',
  mehr: '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
  abmelden: '<path d="M14 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 8l-4 4 4 4M6 12h9"/>',
  suche: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20.5 20.5"/>',
};
const sym = n => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${SYM[n]}</svg>`;
const MENUE_OFT = [["monatsnachweis", "Monatsnachweis", "monat"], ["sicherung", "Sicherung", "sicherung"], ["sync", "Synchronisieren", "sync"]];
const MENUE_GRUPPEN = [["oft", "Oft"], ["mehr", "Mehr"], ["ansicht", "Ansicht und Hilfe"]];   // [Kennung, Titel]
function menueBlatt() {
  const oft = MENUE_OFT.filter(([s]) => !seiteWeg(s)), inOft = s => oft.some(([o]) => o === s);
  const zeile = (ziel, symbol, name, unter = "") => `<a href="#/${ziel}" data-zu="1">${sym(symbol)}<span>${name}${unter ? `<small>${unter}</small>` : ""}</span><i>›</i></a>`;
  const ziel = b => reiterSichtbar(b).some(([s]) => inOft(s)) ? reiterSichtbar(b).find(([s]) => !inOft(s))[0] : b;
  const mehr = menueBereiche().filter(b => b !== "hilfe" && !reiterSichtbar(b).every(([s]) => inOft(s))).map(b => zeile(ziel(b), BEREICH_SYM[b], bereichName(b))).join("")
    + ($("#app-beenden") ? `<button type="button" data-zu="1" ${kl("appBeenden")}><span>App beenden</span></button>` : "")
    + (PERSON ? `<button type="button" data-zu="1" ${kl("personAbmelden")}>${sym("abmelden")}<span>Abmelden (${esc(PERSON)})</span></button>` : "");
  const knopf = (aktion, symbol, name, pfeil = "<i>›</i>") => `<button type="button" data-zu="1" ${kl(aktion)}>${sym(symbol)}<span>${name}</span>${pfeil}</button>`;
  const ansicht = knopf("farbeUmschalten", istDunkel() ? "sonne" : "mond", istDunkel() ? "Helle Darstellung" : "Dunkle Darstellung", "") + knopf("zumHeutigenTag", "heute", "Zum heutigen Tag")
    + (seiteWeg("hilfe") || seitenName() === "hilfe" ? "" : `<button type="button" data-zu="1" id="menue-hilfe">${sym("hilfe")}<span>Hilfe zu ${esc(fensterTitel(seitenName()))}</span><i>›</i></button>`);
  const gruppe = (k, inhalt) => !inhalt ? "" : oft.length ? `<h4 class="menue-gruppe" id="menue-${k}">${MENUE_GRUPPEN.find(([g]) => g === k)[1]}</h4><div class="menue" role="group" aria-labelledby="menue-${k}">${inhalt}</div>` : `<div class="menue">${inhalt}</div>`;
  blatt(`<h3>Menü</h3>${gruppe("oft", oft.map(([s, n, y]) => zeile(s, y, n, s === "sicherung" ? menueGesichert() : "")).join(""))}${gruppe("mehr", mehr)}${gruppe("ansicht", ansicht)}
    <div class="knoepfe"><button type="button" ${kl("blattZu")}>Schließen</button></div>`);   // VoiceOver und TalkBack haben kein Escape, und den Bereich neben dem Blatt finden sie nicht
  document.querySelectorAll("#blatt-inh [data-zu]").forEach(a => a.addEventListener("click", blattZu));
  $("#menue-hilfe")?.addEventListener("click", () => $("#titel-hilfe").click());   // wie das „?“ im Kopf (index.html): die Hilfe zur Seite gehört zur Seite Hilfe
  if (PLATTFORM === "android" && oft.some(([s]) => s === "sicherung")) menueGesichertNachladen();
}
const gesichertText = t => t === null ? "Noch nie gesichert" : t === 0 ? "Zuletzt gesichert heute" : t === 1 ? "Zuletzt gesichert gestern" : `Zuletzt gesichert vor ${t} Tagen`;
const menueGesichert = () => PLATTFORM === "browser" ? gesichertText(tageSeitSicherung()) : "";
async function menueGesichertNachladen() {
  const l = await api("GET", "/handysicherung").then(s => s?.letzte, () => null);
  const span = $('#blatt-inh a[href="#/sicherung"] span'), zeit = Date.parse(l?.ok ? l.zeit : "");
  if (span && !span.querySelector("small") && !isNaN(zeit)) span.insertAdjacentHTML("beforeend", `<small>${gesichertText(Math.max(0, Math.floor((Date.now() - zeit) / 864e5)))}</small>`);
}
const AKZENTE = {blau: "#007aff", gruen: "#30a14e", orange: "#ff9500", rot: "#ff3b30", violett: "#af52de", graphit: "#8e8e93"}, AKZENT_VORGABE = "blau";
const AKZENT_NAMEN = {blau: "Blau", gruen: "Grün", orange: "Orange", rot: "Rot", violett: "Violett", graphit: "Graphit"};   // sichtbarer Name je Farbe
const FARBE_VORGABE = "auto", GRUND_DUNKEL = "#050608", GRUND_HELL = "#f2f3f7";
const AKZENT_BEZUG = {dunkel: ["#0b0d14", 0.06, "#bcc1ca"], hell: ["#e8eaf0", 0.72, "#3c414d"]};
const HINTERGRUENDE = {verlauf: "Verlauf", aurora: "Aurora", uni: "Uni"}, HINTERGRUND_VORGABE = "aurora";   // ab Werk seit 03.12.2026
const NACHBAR_DREHUNG = 40;   // Grad Farbton: Nachbarton des Akzents (--acc-2), Ende des Verlaufs und zweiter Fleck von „Aurora“
const GEGEN_DREHUNG = 180;    // Grad Farbton: Gegenfarbe des Akzents (--acc-3), dritter Fleck von „Aurora“ (29.11.2026)
const AURORA_BEZUG = {dunkel: 0.14, hell: 0.14}, AURORA_MAX = 40;
const VERLAUF_BEZUG = {dunkel: 0.12, hell: 0.14}, VERLAUF_MAX = {dunkel: 25, hell: AURORA_MAX};
const AKZENT_TOENUNG = 0.14, AKZENT_ZIEL = 4.6, BEDIEN_ZIEL = 3.1;   // stärkste Tönung (--acc-bg); Ziele mit Zuschlag über WCAG 4,5 (Text) und 3 (Bedienelement)
const BEDIEN_GRUND_ZIEL = 3;   // --acc-ui gegen den getönten Seitengrund: WCAG 3 ohne Zuschlag, sonst würden auch Akzente dunkler, die 3:1 schon halten
function akzentName(a) {
  if (Object.hasOwn(AKZENTE, a)) return a;
  const hex = String(a).toLowerCase();
  return Object.keys(AKZENTE).find(k => AKZENTE[k] === hex) || AKZENT_VORGABE;
}
const akzentFarbe = a => AKZENTE[akzentName(a)];
function leuchtdichte(c) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const kontrast = (a, b) => { const x = leuchtdichte(a), y = leuchtdichte(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
const farbMix = (c, mit, t) => "#" + [1, 3, 5].map(i => Math.round(parseInt(c.slice(i, i + 2), 16) * (1 - t) + parseInt(mit.slice(i, i + 2), 16) * t).toString(16).padStart(2, "0")).join("");
function lesbar(c, gegen, zu, ziel = 4.5) { let r = c; for (let t = 0.03; kontrast(r, gegen) < ziel && t <= 1; t += 0.03) r = farbMix(c, zu, t); return r; }
function knopfFarbe(c) { const weiss = schriftAufFarbe(c) === "#fff"; return lesbar(c, weiss ? "#ffffff" : "#111318", weiss ? "#000000" : "#ffffff"); }
const farbHell = c => leuchtdichte(c) > 0.75;                    // sehr helle Farben brauchen einen Rand, sonst verschwinden Symbol und Knöpfe
function schimmerAnteil(c, dunkel, grenze = bezugGrenze(dunkel), hoechstens = VERLAUF_MAX[dunkel ? "dunkel" : "hell"]) {
  const grund = AKZENT_BEZUG[dunkel ? "dunkel" : "hell"][0];
  const passt = p => { const L = leuchtdichte(farbMix(grund, c, p / 100)); return dunkel ? L <= grenze : L >= grenze; };
  let p = 0;
  while (p < hoechstens && passt(p + 1)) p++;
  return p;
}
function bezugGrenze(dunkel, bezug = VERLAUF_BEZUG[dunkel ? "dunkel" : "hell"]) {
  return leuchtdichte(farbMix(AKZENT_BEZUG[dunkel ? "dunkel" : "hell"][0], dunkel ? "#ffffff" : "#000000", bezug));
}
const auroraAnteil = (c, dunkel) => schimmerAnteil(c, dunkel, bezugGrenze(dunkel, AURORA_BEZUG[dunkel ? "dunkel" : "hell"]), AURORA_MAX);
function akzentNachbar(c, drehung = NACHBAR_DREHUNG) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255), max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min, l = (max + min) / 2;
  if (!d) return c;
  const s = d / (1 - Math.abs(2 * l - 1)), h = (max === r ? (g - b) / d + 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4) * 60 + drehung;
  const kanal = n => { const k = (n + h / 30) % 12; return Math.round(255 * (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1)))); };
  return "#" + [0, 8, 4].map(n => kanal(n).toString(16).padStart(2, "0")).join("");
}
const akzentGegen = c => akzentNachbar(c, GEGEN_DREHUNG);
function nachbarAnteil(c, dunkel, ton = akzentNachbar(c), anteil = auroraAnteil(c, dunkel), hoechstens = AURORA_MAX) {
  const grund = AKZENT_BEZUG[dunkel ? "dunkel" : "hell"][0];
  return schimmerAnteil(ton, dunkel, leuchtdichte(farbMix(grund, c, anteil / 100)), hoechstens);
}
const hintergrundName = h => Object.hasOwn(HINTERGRUENDE, h) ? h : HINTERGRUND_VORGABE;
const grundAnteil = (c, dunkel, h) => h === "aurora" ? auroraAnteil(c, dunkel) : schimmerAnteil(c, dunkel);
function akzentFlaeche(c, dunkel, h = HINTERGRUND_VORGABE) {
  const [grund, glas, text2] = AKZENT_BEZUG[dunkel ? "dunkel" : "hell"], anteil = grundAnteil(c, dunkel, h);
  const neutral = farbMix(farbMix(farbMix(grund, c, anteil / 100), "#ffffff", glas), text2, AKZENT_TOENUNG), getoent = farbMix(neutral, c, AKZENT_TOENUNG);
  return (leuchtdichte(getoent) > leuchtdichte(neutral)) === dunkel ? getoent : neutral;
}
function akzentSchrift(c, dunkel = istDunkel(), h = HINTERGRUND_VORGABE) {
  const L = leuchtdichte(c);
  if (!dunkel && L > 0.55) return "#2c2c2e";
  if (dunkel && L < 0.06) return "#e5e5ea";
  return lesbar(c, akzentFlaeche(c, dunkel, h), dunkel ? "#ffffff" : "#000000", AKZENT_ZIEL);
}
function akzentBedien(c, dunkel = istDunkel(), h = HINTERGRUND_VORGABE) {
  const zu = dunkel ? "#ffffff" : "#000000", getoent = farbMix(AKZENT_BEZUG[dunkel ? "dunkel" : "hell"][0], c, grundAnteil(c, dunkel, h) / 100);
  const r = lesbar(lesbar(c, akzentFlaeche(c, dunkel, h), zu, BEDIEN_ZIEL), dunkel ? GRUND_DUNKEL : "#ffffff", zu, BEDIEN_ZIEL);
  return lesbar(r, getoent, zu, BEDIEN_GRUND_ZIEL);
}
const akzentRand = (c, dunkel) => farbHell(c) ? "color-mix(in srgb, #000 28%, transparent)" : dunkel ? knopfFarbe(c) : c;
function schriftAufFarbe(c) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.4 ? "#111318" : "#fff";
}
const weitMq = window.matchMedia(window.DESIGN_WEIT);            // Grenze Handy/Web aus browserpruefung.js (setzt data-design schon vor dem ersten Bild)
const GLAS_VORGABE = "an";                                      // Schalter „Glaseffekt“ ab Werk (ho_glas, nur auf dem Gerät)
const GLAS_WERTE = ["an", "aus"];                               // gültige Werte von ho_glas
const glasName = g => GLAS_WERTE.includes(g) ? g : GLAS_VORGABE;
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (speicher.l("ho_farbe", FARBE_VORGABE) === "auto") { darstellung(); seitenCacheLeeren(); zeigen(); } });
function darstellung() {
  const a = speicher.l("ho_akzent", AKZENT_VORGABE), dunkel = istDunkel();
  document.body.dataset.design = weitMq.matches ? "web" : "handy";
  zeitSpalteAnpassen();
  if (glasName(speicher.l("ho_glas", GLAS_VORGABE)) === "aus") document.documentElement.dataset.glas = "aus"; else document.documentElement.removeAttribute("data-glas");
  const h = hintergrundName(speicher.l("ho_hintergrund", HINTERGRUND_VORGABE));   // Vorgabe ohne Attribut: gilt schon vor dem ersten Zeichnen
  if (h === HINTERGRUND_VORGABE) document.documentElement.removeAttribute("data-hintergrund"); else document.documentElement.dataset.hintergrund = h;
  document.documentElement.dataset.theme = dunkel ? "dark" : "light";   // auch bei „Automatisch“: der Dunkel-Satz steht nur unter data-theme
  const c = akzentFarbe(a);
  document.documentElement.style.setProperty("--acc", c);
  document.documentElement.style.setProperty("--acc-t", schriftAufFarbe(c));
  document.documentElement.style.setProperty("--acc-k", knopfFarbe(c));
  document.documentElement.style.setProperty("--acc-fg", akzentSchrift(c, dunkel, h));
  document.documentElement.style.setProperty("--acc-ui", akzentBedien(c, dunkel, h));
  document.documentElement.style.setProperty("--acc-rand", akzentRand(c, dunkel));
  document.documentElement.style.setProperty("--acc-bg", `color-mix(in srgb, ${c} 14%, var(--card))`);
  document.documentElement.style.setProperty("--schimmer", schimmerAnteil(c, dunkel) + "%");
  document.documentElement.style.setProperty("--acc-2", akzentNachbar(c));
  document.documentElement.style.setProperty("--aurora", auroraAnteil(c, dunkel) + "%");
  document.documentElement.style.setProperty("--aurora-2", nachbarAnteil(c, dunkel) + "%");
  document.documentElement.style.setProperty("--schimmer-2", nachbarAnteil(c, dunkel, akzentNachbar(c), schimmerAnteil(c, dunkel), VERLAUF_MAX[dunkel ? "dunkel" : "hell"]) + "%");
  document.documentElement.style.setProperty("--acc-3", akzentGegen(c));
  document.documentElement.style.setProperty("--aurora-3", nachbarAnteil(c, dunkel, akzentGegen(c)) + "%");
  document.querySelectorAll("meta[name=theme-color]").forEach(m => m.content = dunkel ? GRUND_DUNKEL : GRUND_HELL);
  try { window.ZeiterfassungHuelle?.themaMelden?.(dunkel ? "dunkel" : "hell"); } catch (e) { /* Hülle ohne Themen-Meldung */ }   // Android-Hülle: Symbole der Leisten nach der Wahl in der App
  einstellungKeks("ho_akzent_hex", c.replace("#", ""));      // der Server färbt damit die Exportdateien
  symbolFarbe(c);
  const fk = $("#farb-knopf");
  if (fk) { fk.innerHTML = sym(dunkel ? "sonne" : "mond"); fk.title = dunkel ? "Helle Darstellung" : "Dunkle Darstellung"; fk.setAttribute("aria-label", fk.title); }
}
function istDunkel() { const f = speicher.l("ho_farbe", FARBE_VORGABE); return f === "dunkel" || (f === "auto" && window.matchMedia("(prefers-color-scheme: dark)").matches); }
function farbeUmschalten() { speicher.s("ho_farbe", istDunkel() ? "hell" : "dunkel"); darstellung(); seitenCacheLeeren(); zeigen(); }
function symbolSvg(c) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180"><rect width="180" height="180" rx="40" fill="${c}"/><rect x="77" y="26" width="26" height="11" rx="4" fill="#fff"/><rect x="85" y="36" width="10" height="12" fill="#fff"/><circle cx="90" cy="102" r="48" fill="none" stroke="#fff" stroke-width="10"/><path d="M90 102V72" stroke="#fff" stroke-width="10" stroke-linecap="round"/><path d="M90 102l17 12" stroke="#fff" stroke-width="10" stroke-linecap="round"/><path d="M131 61l9-9" stroke="#fff" stroke-width="9" stroke-linecap="round"/></svg>`;
}
function symbolRand(svg, c) {
  return farbHell(c) ? svg.replace("</svg>", '<rect x="2" y="2" width="176" height="176" rx="38" fill="none" stroke="#000" stroke-opacity=".3" stroke-width="4"/></svg>') : svg;
}
function symbolFarbe(c) {
  try {
    const url = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(symbolRand(symbolSvg(knopfFarbe(c)).replace(/(["'])#fff\1/g, `$1${schriftAufFarbe(c)}$1`), knopfFarbe(c)));
    const logo = document.querySelector(".marke img"); if (logo) logo.src = url;
    const fav = document.querySelector('link[rel=icon]'); if (fav) fav.href = url;
    touchSymbolPlanen(url);
  } catch (e) {}
}
const OHNE_TOUCH_SYMBOL = ["android", "desktop"];             // Hüllen ohne „Zum Home-Bildschirm“: dort nie ein PNG zeichnen
let touchSymbolUrl = "";
function touchSymbolPlanen(url) {
  touchSymbolUrl = url;
  Promise.all([PLATTFORM_DA, ERSTE_SEITE]).then(() => setTimeout(() => {
    if (url === touchSymbolUrl && (FERN || !OHNE_TOUCH_SYMBOL.includes(PLATTFORM))) touchSymbolZeichnen(url);
  }, NACH_ZEICHNEN_MS));
}
function touchSymbolZeichnen(url) {
  const img = new Image();
  img.onload = () => {
    try {
      const cv = document.createElement("canvas"); cv.width = cv.height = 180; cv.getContext("2d").drawImage(img, 0, 0, 180, 180);
      const ap = document.querySelector('link[rel=apple-touch-icon]'); if (ap) ap.href = cv.toDataURL("image/png");
    } catch (e) {}
  };
  img.src = url;
}
const STEPPER_WENIGER = "weniger", STEPPER_MEHR = "mehr";
function stepper(id, wert, schritt, min, name = "") {
  return `<span class="stepper"><button type="button" ${kl("schritt", String(id), -(schritt), min)} aria-label="${STEPPER_WENIGER}">−</button><input id="${id}" type="number" inputmode="decimal" step="${schritt}" min="${min}" value="${wert}"${name ? ` aria-label="${esc(name)}"` : ""}><button type="button" ${kl("schritt", String(id), schritt, min)} aria-label="${STEPPER_MEHR}">+</button></span>`;
}
function schritt(id, d, min) {
  const e = document.getElementById(id), v = Math.max(min, Math.round(((parseFloat(String(e.value).replace(",", ".")) || 0) + d) * 100) / 100);
  e.value = v; e.dispatchEvent(new Event("input", {bubbles: true}));
}

const zahlFeld = sel => { const t = String($(sel).value).trim().replace(",", "."); return t === "" || isNaN(+t) ? t : +t; };
const HANDY_ZIEL = {drive: "Google Drive", lokal: "Ordner auf diesem Gerät", browser: "Speicher dieser App im Browser"};
const zeitpunktText = t => t ? new Date(t).toLocaleString("de-DE", {day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit"}) : "noch nie";
const SYNC_GERAET_NEU = "Nach einer Neuinstallation (zum Beispiel der Web-App am iPhone) zählt das Gerät als neues Gerät mit neuer Kennung. Die alte Kennung bleibt hier stehen, bis du sie entfernst.";
const FASSUNG_NAMEN = {desktop: "Windows-App", android: "Android-App", browser: "Web-App", server: "Server (Docker)"};   // auch Synchronisieren, Einstellungen › Geräte und Über die App
const GERAET_ALT = "Gerät mit älterer App-Version";   // Sync-Datei ohne Angaben (App vor dem 01.12.2026)
const geraetVorgabe = g => [FASSUNG_NAMEN[g.fassung], g.modell].filter(Boolean).join(" · ");
function geraetName(g) {
  if (g.alt) return GERAET_ALT;
  return g.eigener_name || geraetVorgabe(g) || `Gerät ${g.kurz}`;
}
function syncGeraeteHtml(liste, tage, eigenes) {
  if (!liste.length && !eigenes) return "";
  const zeile = g => {
    const name = geraetName(g), vorgabe = g.eigener_name && !g.alt ? geraetVorgabe(g) : "";   // mit eigenem Namen steht die Vorgabe (Fassung, Gerät) darunter
    return `<div class="zeile sync-eintrag"><p class="sync-geraet"><b>${esc(name)}</b><br><small>${vorgabe ? esc(vorgabe) + "<br>" : ""}${g.erstellt ? "zuletzt synchronisiert " + esc(zeitpunktText(g.erstellt)) : "Stand unbekannt"}${geraetStandText(g) ? "<br>" + esc(geraetStandText(g)) : ""}<br>Kennung ${esc(g.kurz)}${g.app ? `, Version <span class="geraet-version">${esc(versionText(g.app))}</span>` : ""}${g.abgemeldet ? ", abgemeldet" : ""}${g.veraltet ? `, <b>seit über ${esc(tage)} Tagen nichts Neues: entfernen?</b>` : ""}</small></p>
    ${DEMO?.aktiv ? "" : `<div class="knoepfe"><button type="button" class="gef" ${kl("syncGeraetEntfernen", g.name, name, g.kurz)} aria-label="${esc(name)} (${esc(g.kurz)}) entfernen">Gerät entfernen</button></div>`}</div>`;
  };
  return `<h3 class="unter">Geräte</h3>${DEMO?.aktiv && liste.length ? `<p class="hinweis">${SYNC_BEISPIEL}</p>` : ""}${eigenes ? syncEigenesHtml(eigenes, !DEMO?.aktiv) : ""}${liste.map(zeile).join("")}${liste.length ? `<p class="hinweis">${SYNC_GERAET_NEU}</p>` : ""}`;
}
function syncHandysHtml(liste) {
  const zeile = h => `<div class="zeile sync-eintrag"><p class="sync-geraet"><b>${esc(h.name)}</b><br><small>verbunden seit ${esc(zeitpunktText(h.seit))}<br>zuletzt benutzt ${esc(zeitpunktText(h.zuletzt))}</small></p>
    <div class="knoepfe"><button type="button" class="gef" ${kl("syncHandyEntfernen", h.id, h.name)} aria-label="${esc(h.name)}, verbunden seit ${esc(zeitpunktText(h.seit))}, abmelden">Handy abmelden</button></div></div>`;
  return `<h3 class="unter">Verbundene Handys</h3>${liste.length ? liste.map(zeile).join("") : `<p class="hinweis">Noch kein Handy verbunden.</p>`}`;
}
const SYNC_GRUND_ORT = "Erst oben einen Speicherort einrichten.", SYNC_GRUND_PW = "Erst oben das Passwort festlegen.";
const SYNC_GRUND_PW_SICHERUNG = "Erst das oben genannte Passwort festlegen.";   // der Hinweis darüber nennt schon den Weg zur Sicherung
const SYNC_GRUND_FERN = "Das Synchronisieren richtest du an dem Gerät selbst ein, nicht über diesen Zugang.";
function syncSperrGrund(s, felder, ortKarte) {
  if (s.fern) return SYNC_GRUND_FERN;
  if (!syncEingerichtet(s)) return ortKarte ? SYNC_GRUND_ORT : `Erst unter ${weg("einstellungen", "module")} das Modul GitHub einschalten.`;
  if (!s.passwort) return felder ? SYNC_GRUND_PW : SYNC_GRUND_PW_SICHERUNG;
  return "";
}
const QR_TAKT = 30000;                                         // ms: so oft lädt die Karte bei offenem QR (8794) neu
let qrTakt = 0;
const karteInArbeit = box => (box.contains(document.activeElement) && document.activeElement.matches("input, select, textarea")) || [...box.querySelectorAll("input, textarea")].some(e => e.value !== e.defaultValue)
  || !!box.querySelector("details[open]:not(#sync-andere), [id$=-meldung] .fehler");
function qrTaktStellen(offen) {
  clearTimeout(qrTakt);
  if (!offen) return;
  qrTakt = setTimeout(() => {
    const box = $("#sync-karte");
    if (!box) return;
    if (document.hidden || karteInArbeit(box)) qrTaktStellen(true);
    else syncKarte();
  }, QR_TAKT);
}
async function syncKarte(stand, hinweis) {
  const box = $("#sync-karte"); if (!box) return;
  let s = mitAblageFehler(stand);
  try { s = mitAblageFehler(s || await api("GET", "/abgleich")); }
  catch (e) { box.innerHTML = `<div class="card"><h2>Mit anderen Geräten synchronisieren</h2>${meldung(e.message)}</div>`; return; }
  if (!$("#sync-karte")) return;
  syncSymbol(s);
  qrTaktStellen(!!s.oberflaeche?.qr);
  if (!SYNC_ALLE && syncFuehren(s)) { syncFuehrungZeigen($("#sync-karte"), s); syncZumGeraet(); return; }   // noch nichts eingerichtet: geführt (M6)
  const l = s.letzter, fern = !!s.fern, desktop = s.plattform === "desktop" && !fern, browser = s.plattform === "browser", server = s.plattform === "server", bereit = syncEingerichtet(s) && s.passwort;
  const lokal = desktop || s.plattform === "android";                // Fassungen mit eigenem Speicherort (Server, dieses Gerät)
  KONFLIKTE = s.konflikte.length;
  const letzter = !l ? "noch nie" : zeitpunktText(l.zeit);   // „fehlgeschlagen“ steht in der Beschriftung: Datum und Wort zusammen sprengten bei 375 px die Zeile
  const geraete = fern ? "" : syncGeraeteHtml(s.andere_geraete || [], s.veraltet_tage, s.dieses_geraet), grund = bereit ? "" : syncSperrGrund(s, desktop || server, !browser || modulAn("github"));
  const orte = syncOrte(s, desktop, lokal, fern), vorn = !syncEingerichtet(s), status = !vorn && !fern;
  syncStatusStand = status ? s : null;
  syncStatusGeraeteAlt = status && syncGeraeteAlt(s);
  const wege = wegeHtml(PERSON ? "anmeldedienst" : fern ? "fern" : browser && NETZ ? "netz" : s.plattform, browser && NETZ), andereOffen = !!$("#sync-andere")?.open;
  const meldungen = `<div id="sync-meldung" role="status">${lokalesNetzHinweisZeigen(s) ? lokalesNetzHinweis() : ""}${hinweis ? `<p class="hinweis">${esc(hinweis)}</p>` : ""}</div>`;
  const aktiv = orte.filter(o => o[0]).map(o => o[1]).join(""), andere = orte.filter(o => !o[0]).map(o => o[1]).join("");
  $("#sync-karte").innerHTML = `${vorn ? aktiv + andere : ""}<div class="card"><h2>Mit anderen Geräten synchronisieren</h2>
      ${status ? syncStatusHtml(s, bereit) + meldungen : wege}
      ${fern ? "" : server ? `<p class="hinweis">Handy und Windows-App legen ihre Einträge verschlüsselt hier ab. Mit dem Passwort synchronisiert auch diese Seite selbst und zeigt dann denselben Stand wie die Geräte.</p>
      ${window.isSecureContext ? `<div class="zeile"><span>Web-App fürs Handy (läuft auch ohne Verbindung)</span><a class="btn" href="mobil/">Öffnen</a></div>`
        : `<p class="hinweis"><b>Web-App fürs Handy:</b> Sie braucht eine https-Adresse, der das Handy vertraut. Diese Seite ist über http geöffnet (zum Beispiel mit IP und Port). So geht es trotzdem: am iPhone diese Seite hier benutzen (mit Verbindung, auch über VPN) und zum Home-Bildschirm hinzufügen. Die Android-App und die Windows-App synchronisieren auch über IP und Port und laufen ohne Verbindung weiter.</p>`}` : browser && NETZ ? `<p class="hinweis">Diese App synchronisiert von selbst mit dem Server, von dem sie kommt: beim Öffnen, beim Zurückkehren in die App, alle 10 Minuten, sobald ein anderes Gerät etwas Neues hat (geöffnet nach wenigen Sekunden; nach Kommen, Pause oder Gehen erst, wenn Rückgängig vorbei ist), vor dem Sperren des Handys und mit „Jetzt synchronisieren“. Ohne Verbindung arbeitest du normal weiter, die App synchronisiert es später.</p>` : browser ? `<p class="hinweis">Hält dieses Gerät und deine anderen Geräte auf demselben Stand. Die Web-App kann nicht selbst in einen Cloud-Ordner schreiben. Deshalb tauschst du die verschlüsselten Sync-Dateien von Hand aus:</p>
      <ol class="hinweis"><li>„Jetzt synchronisieren“ wählen, dann „Meine Sync-Datei speichern“ und die Datei in den Sync-Ordner der anderen Geräte legen (zum Beispiel in iCloud Drive; eine ältere Datei ersetzen).</li>
      <li>Aus demselben Ordner die Datei des anderen Geräts wählen („Datei eines anderen Geräts einlesen“).</li></ol>` : `<p class="hinweis">Hält deine Geräte auf demselben Stand: Jedes Gerät legt seine Einträge verschlüsselt am gemeinsamen Speicherort ab (Cloud-Ordner, eigener Server oder GitHub) und liest die der anderen.</p>
      <div class="zeile"><span>Ordner</span><b>${s.ziel.eingerichtet ? esc(HANDY_ZIEL[s.ziel.art]) : "nicht eingerichtet"}</b></div>`}
      ${status ? "" : `<div class="zeile"><span>Geräte beim Synchronisieren<br><small>dieses mitgezählt${s.geraete_weg ? `, ${anzahlText(s.geraete_weg, "ein Gerät hat", "Geräte haben")} sich abgemeldet` : ""}</small></span><b>${s.geraete_aktiv}</b></div>`}
      ${bereit && !fern ? syncGesundheitHtml(s.andere_geraete || []) + geraete : ""}
      ${status ? "" : `<div class="zeile"><span class="bez">Zuletzt synchronisiert${l ? `<small>${syncLaufText(l)}</small>` : ""}</span><b>${esc(letzter)}</b></div>`}
      ${l && !l.ok ? meldung(l.fehler) : ""}
      ${s.fehler_text ? meldung(s.fehler_text) : ""}
      ${s.ablage_anmeldung ? `<div class="knoepfe"><a class="btn prim" href="${ANMELDE_SEITE}">Anmelden</a></div>` : ""}
      ${l && l.uebersprungen ? `<p class="hinweis" id="sync-uebersprungen">${uebersprungenText(l.uebersprungen)}</p>` : ""}
      ${!l && !fern ? `<p class="hinweis"><b>Vor dem ersten Synchronisieren:</b> Einträge, die nur auf einem Gerät stehen, kommen ohne Rückfrage auf alle anderen. Gefragt wirst du nur, wenn derselbe Tag auf zwei Geräten verschieden ist. Deshalb vorher auf jedem Gerät nachsehen, ob dort nur echte Einträge stehen.</p>` : ""}
      ${l && l.gesperrt ? `<p class="hinweis"><b>Ein anderes Gerät wartet:</b> Um seine Einträge zu lesen, hier einmal das Passwort eingeben (dasselbe wie dort).</p>` : ""}
      ${fern ? "" : s.passwort ? `${pwForm(`<label for="sync-pw">Passwort (nur nötig, wenn ein neues Gerät dazukommt)</label><input type="password" id="sync-pw" autocomplete="current-password">`)}${desktop || server ? `
      <details class="auf"><summary>Passwort neu festlegen (auch wenn das alte vergessen ist)</summary>
      <p class="hinweis">Das neue Passwort gilt ab sofort fürs Synchronisieren und für neue Sicherungen. Danach auf jedem anderen Gerät dasselbe neue Passwort festlegen. Ältere Sicherungen öffnet weiter nur das alte Passwort. Deine Einträge bleiben unberührt.</p>
      ${pwForm(`<label for="sync-pw1">Neues Passwort (mindestens ${SYNC_PASSWORT_MIN} Zeichen)</label><input type="password" id="sync-pw1" autocomplete="current-password">`)}
      ${pwForm(`<label for="sync-pw2">Neues Passwort wiederholen</label><input type="password" id="sync-pw2" autocomplete="current-password">`)}
      <div class="knoepfe"><button ${kl("syncPasswort")}>Neues Passwort festlegen</button></div></details>` : ""}` : desktop || server ? `${pwForm(`<label for="sync-pw1">Passwort für Synchronisieren und Sicherung (mindestens ${SYNC_PASSWORT_MIN} Zeichen, auf allen Geräten dasselbe)</label><input type="password" id="sync-pw1" autocomplete="current-password">`)}
      ${pwForm(`<label for="sync-pw2">Passwort wiederholen</label><input type="password" id="sync-pw2" autocomplete="current-password">`)}
      <div class="knoepfe"><button ${kl("syncPasswort")}>Passwort festlegen</button></div>
      <p class="hinweis"><b>Ohne dieses Passwort sind die ${server ? "Dateien am Speicherort" : "Dateien im Cloud-Ordner"} nicht lesbar.</b> Es wird nirgends gespeichert. Ein vergessenes Passwort kann niemand auslesen. Du kannst aber jederzeit ein neues festlegen; ältere Sicherungen öffnet weiter nur das alte.</p>` : `<p class="hinweis">Erst unter ${esc(weg("sicherung"))}, Kachel „Sichern“, Abschnitt „Passwort der Sicherung“, ein Passwort festlegen. Auf allen Geräten dasselbe Passwort verwenden.</p>`}
      ${fern ? "" : `<div class="zeile"><span>Automatisch synchronisieren<br><small>nach jeder Änderung, beim Öffnen und alle 10 Minuten${!browser || NETZ ? "; die offene Seite zeigt Neues von anderen Geräten sofort (Rückfall: alle 90 Sekunden)" : ""}${browser ? ", solange die App offen ist. Aus: nur mit „Jetzt synchronisieren“" : ""}</small></span><input type="checkbox" ${(browser ? autoLokal() : s.auto) ? "checked" : ""}${bereit || browser ? "" : " disabled"} data-wechsel="syncAuto" aria-label="Automatisch synchronisieren"></div>`}
      ${status && !(browser && bereit) ? "" : `<div class="knoepfe">${status ? "" : syncJetztKnopf(bereit)}
        ${browser && bereit && l && l.ok ? `<a class="btn" href="api/abgleich/datei">Meine Sync-Datei speichern</a>` : ""}
        ${browser && bereit ? `<button type="button" ${kl("syncDateiWaehlen")}>Datei eines anderen Geräts einlesen</button><input type="file" id="sync-datei" accept=".zsich,application/octet-stream" hidden data-wechsel="syncEinlesen">` : ""}</div>`}
      ${grund ? `<p class="hinweis" id="sync-grund">${esc(grund)}</p>` : ""}${bereit ? "" : geraete}
      ${status ? "" : meldungen}</div>
    ${vorn ? "" : aktiv}${syncKonflikteKarte(s)}${status && (wege || andere) ? `<details class="auf sync-andere" id="sync-andere"${andereOffen ? " open" : ""}><summary>${SYNC_ANDERE}</summary>${wege ? `<div class="sync-wege">${wege}</div>` : ""}${andere}</details>` : vorn ? "" : andere}
    ${server || browser || fern || !modulAn("koppeln") ? "" : syncKoppelnKarte(s)}`;
  beschriften($("#sync-karte")); syncZumGeraet();
}
const PW_KONTO = "Zeiterfassung";                                // Name im versteckten Benutzerfeld von pwForm, unter dem der Passwort-Manager das Passwort ablegt
const pwForm = (inhalt, konto = true) => `<form class="pw-form">${konto ? `<input type="text" autocomplete="username" value="${PW_KONTO}" aria-label="Konto" hidden readonly>` : ""}${inhalt}</form>`;
const anzahlText = (n, eins, viele) => n === 1 ? eins : `${n} ${viele}`;
function syncKonflikteKarte(s) {
  const seite = (k, wo, name) => `<button type="button" class="${k.neuer === wo ? "prim" : ""}" ${kl("syncWahl", k.art, k.schluessel, wo)}>${name}: ${esc(k[wo].text)}<br><small>${k[wo].zeit ? "geändert " + esc(zeitpunktText(k[wo].zeit)) : "ohne Zeitangabe"}${k.neuer === wo ? " · neuer" : ""}</small></button>`;
  const konflikte = s.konflikte.map(k => `<div class="konflikt"><b>${esc(k.titel)}</b><div class="knoepfe">${seite(k, "hier", "Dieses Gerät")}${seite(k, "dort", "Anderes Gerät")}</div></div>`).join("");
  return `<div class="card"><h2>Konflikte${s.konflikte.length ? ` (${s.konflikte.length})` : ""}</h2>
      ${konflikte ? `<p class="hinweis">Diese Einträge wurden auf zwei Geräten verschieden geändert. Bis du entscheidest, gilt hier der Eintrag dieses Geräts. Die App überschreibt nichts von selbst.</p>${konflikte}
      <p class="hinweis" id="sync-alle">Alle auf einmal</p><div class="knoepfe" role="group" aria-labelledby="sync-alle"><button ${kl("syncAlle", "hier")}>Überall dieses Gerät</button><button ${kl("syncAlle", "dort")}>Überall das andere Gerät</button></div>` : `<p class="hinweis">Keine. Wird derselbe Tag auf zwei Geräten verschieden geändert, erscheint er hier, und du entscheidest, welcher Eintrag gilt.</p>`}
      <div id="sync-k-meldung" role="status"></div></div>`;
}
function syncOrte(s, desktop, lokal, fern) {
  return [desktop && [!!s.ordner, syncOrdnerKarte(s)], lokal && [!!s.server, syncServerKarte(s)], lokal && [!!(s.freigabe || s.oberflaeche), syncNetzKarte(s, desktop)],
    !fern && modulAn("github") && !(s.plattform === "browser" && NETZ && !s.github) && [!!s.github, syncGithubKarte(s)]].filter(Boolean);
}
const SYNC_ANDERE = "Anderen Speicherort einrichten";
const SYNC_AMPEL = {ok: ["✓", "Alles auf dem Stand"], alt: ["!", "Länger nicht synchronisiert"], wartet: ["!", "Wartet auf den nächsten Sync"], rot: ["!", "Bitte prüfen"], offen: ["–", "Noch nicht synchronisiert"],
  geraete: ["!", "Synchronisiert, aber nicht alle Geräte auf dem Stand"]};
const SYNC_TAG_MS = 864e5;                                       // ein Kalendertag zwischen zwei UTC-Mitternächten
const SYNC_TAG_MIN = 24 * 60;                                      // ab einem Tag nennt „zuletzt“ das Datum statt „vor … Std.“
function syncRot(s) {
  const l = s.letzter;
  return !!(l && (!l.ok || l.gesperrt)) || s.konflikte.length > 0 || !!s.server_anmeldung?.fehler || !!s.fehler_ziele?.length;
}
function syncVorText(t) {
  const min = Math.max(0, Math.floor((Date.now() - new Date(t)) / 60000));
  return min < 1 ? "gerade eben" : min < 60 ? `vor ${min} Min.` : min < SYNC_TAG_MIN ? `vor ${Math.floor(min / 60)} Std.` : `am ${zeitpunktText(t)}`;
}
function syncTageSeit(t, jetzt = new Date()) {
  return Math.round((Date.UTC(jetzt.getFullYear(), jetzt.getMonth(), jetzt.getDate()) - Date.parse(String(t).slice(0, 10))) / SYNC_TAG_MS);
}
function syncLage(s, geraeteAlt) {
  const l = s.letzter;
  return syncRot(s) ? "rot" : !l ? "offen" : syncTageSeit(l.zeit) >= s.alt_tage ? "alt" : syncWartet(l, syncAutoAn(s), Date.now(), SICHTBAR_SEIT) ? "wartet" : geraeteAlt ? "geraete" : "ok";
}
const syncGeraeteAlt = s => !!s.passwort && standLage(s.andere_geraete || []) === "alt";
const SYNC_WARTET = "Ein anderes Gerät wartet: Gib hier einmal das Sync-Passwort ein (dasselbe wie dort), dann kommen seine Einträge.";
const SYNC_NICHT = "Nicht synchronisiert:";                       // vor dem Grund eines gescheiterten Laufs
const syncLaufText = l => l.ok ? `${anzahlText(l.geraete, "ein anderes Gerät", "andere Geräte")} gelesen, ${anzahlText(l.uebernommen, "eine Änderung", "Änderungen")} übernommen${l.gesperrt ? `, ${anzahlText(Number(l.gesperrt), "ein Gerät wartet", "Geräte warten")} auf das Passwort` : ""}` : "fehlgeschlagen";
function syncErgebnisText(l) {
  if (!l) return "Synchronisiert.";
  if (!l.ok) return SYNC_NICHT + " " + l.fehler;                  // Text, kein HTML: die Aufrufer maskieren
  if (l.gesperrt) return SYNC_WARTET;
  const n = Number(l.uebernommen) || 0;
  return `Synchronisiert. ${n ? anzahlText(n, "Eine Änderung", "Änderungen") + " übernommen." : "Nichts Neues."}`;
}
const syncStatusTeile = s => [s.letzter ? `zuletzt ${syncVorText(s.letzter.zeit)}` : "", anzahl(s.geraete_aktiv, "Gerät", "Geräte"),
  s.geraete_weg ? `${anzahlText(s.geraete_weg, "ein Gerät hat", "Geräte haben")} sich abgemeldet` : "", s.letzter ? syncLaufText(s.letzter) : ""].filter(Boolean).join(" · ");
const SYNC_STATUS_TAKT = 60000;                                    // „zuletzt vor … Min.“ folgt bei offener Seite der Uhr; die Karte zeichnet nur der Sync neu
let syncStatusStand = null;                                         // Antwort von GET /abgleich der zuletzt gezeichneten Statuszeile
let syncStatusGeraeteAlt = false;                                   // syncGeraeteAlt dazu, beim Zeichnen gemerkt (der Minutentakt erreicht seiten/sync.js nicht)
function syncStatusLaufend() {
  const zeile = syncStatusStand && !document.hidden && $("#sync-status small");
  if (!zeile) return;
  const text = syncStatusTeile(syncStatusStand);
  if (zeile.textContent !== text) zeile.textContent = text;
  const ampel = $("#sync-status .sync-ampel"), wort = $("#sync-status b"), lage = syncLage(syncStatusStand, syncStatusGeraeteAlt);
  if (!ampel || !wort || ampel.classList.contains(lage)) return;
  ampel.className = "sync-ampel " + lage;
  [ampel.textContent, wort.textContent] = SYNC_AMPEL[lage];
}
const syncJetztKnopf = bereit => `<button class="prim" ${kl("syncJetzt")}${bereit ? "" : ' disabled aria-describedby="sync-grund"'}>Jetzt synchronisieren</button>`;
function syncStatusHtml(s, bereit) {
  const lage = syncLage(s, syncGeraeteAlt(s)), [zeichen, wort] = SYNC_AMPEL[lage], teile = syncStatusTeile(s);
  return `<div class="sync-status" id="sync-status"><p class="sync-stand"><span class="sync-ampel ${esc(lage)}" aria-hidden="true">${zeichen}</span><span><b>${wort}</b><small>${esc(teile)}</small></span></p>
      <div class="knoepfe">${syncJetztKnopf(bereit)}</div></div>`;
}
function syncOrdnerKarte(s) {
  return `<div class="card"><h2>Cloud-Ordner</h2>
      <label for="sync-ordner">Ganzer Pfad</label><input type="text" id="sync-ordner" autocomplete="off" spellcheck="false" value="${esc(s.ordner || "")}">
      <p class="hinweis">Zum Beispiel der Ordner „Zeiterfassung“ in iCloud Drive oder Google Drive.</p>
      <div id="sync-ordner-meldung" role="status"></div><div class="knoepfe"><button class="prim" ${kl("syncOrdner")}>Ordner speichern</button></div></div>`;
}
const LOKALES_NETZ_FEHLT = "Ohne das Recht „Geräte in der Nähe“ erreicht die App deinen Server und deine Geräte im eigenen Netz nicht. Erlaube es hier oder in den Einstellungen der App unter Berechtigungen.";
let lokalesNetzWartet = [];        // Abschlüsse der offenen Frage nach dem Recht (eine Frage für alle); die Hülle antwortet mit lokalesNetzAntwort
function lokalesNetzHinweisZeigen(s) {
  return !!(s.freigabe || s.server && (adresseImEigenenNetz(s.server) || (s.fehler_ziele || []).some(z => z.ziel === "netz"))) && lokalesNetzFehlt();
}
function lokalesNetzFehlt() {
  const huelle = window.ZeiterfassungHuelle;
  try { return !!huelle?.lokalesNetzFrei && !huelle.lokalesNetzFrei(); } catch (e) { return false; }
}
function lokalesNetzSichern() {
  if (!lokalesNetzFehlt()) return Promise.resolve(true);
  return new Promise(fertig => { if (lokalesNetzWartet.push(fertig) === 1) window.ZeiterfassungHuelle.lokalesNetzFragen(); });
}
function lokalesNetzAntwort(erteilt) {
  const alle = lokalesNetzWartet;
  lokalesNetzWartet = [];
  alle.forEach(fertig => fertig(erteilt === true));
}
function lokalesNetzHinweis() {
  return `<div class="lokales-netz">${meldung(LOKALES_NETZ_FEHLT)}<div class="knoepfe"><button type="button" ${kl("lokalesNetzErlauben")}>Erlauben</button></div></div>`;
}
function lokalesNetzHinweiseWeg() { document.querySelectorAll(".lokales-netz").forEach(e => e.remove()); }
function lokalesNetzPruefen() { if (!document.hidden && !lokalesNetzFehlt()) lokalesNetzHinweiseWeg(); }

const ALARM_RECHT_HINWEIS = "Damit die Erinnerung auch bei schlafendem Handy pünktlich kommt, erlaube der Zeiterfassung „Alarme und Erinnerungen“. Ohne die Erlaubnis kommt sie später.";
const ALARM_RECHT_KNOPF = "Pünktlich erinnern erlauben";
function alarmRechtFehlt() { return window.ZeiterfassungHuelle?.alarmRechtFehlt?.() === true; }
function alarmRechtHinweis() {
  if (!alarmRechtFehlt()) return "";
  return `<div class="alarm-recht"><p class="hinweis">${ALARM_RECHT_HINWEIS}</p><div class="knoepfe"><button type="button" ${kl("alarmRechtOeffnen")}>${ALARM_RECHT_KNOPF}</button></div></div>`;
}
function alarmRechtOeffnen() { window.ZeiterfassungHuelle?.alarmRechtOeffnen?.(); }
function alarmRechtPruefen() { if (!document.hidden && !alarmRechtFehlt()) document.querySelectorAll(".alarm-recht").forEach(e => e.remove()); }

const UPDATE_ERLAUBNIS_FEHLT = "Für automatische Updates einmal „Unbekannte Apps installieren“ für die Zeiterfassung erlauben.";
const UPDATE_SEITE = "#/einstellungen/ueber";   // dort steht die Karte „Neue Version“ mit dem Fehler des letzten Versuchs (U11, 09.12.2026)
const UPDATE_NICHT_INSTALLIERT = "Update nicht installiert. Mehr unter";   // danach weg() zu „Über die App“
function updateErlaubnisFehlt() { return window.ZeiterfassungHuelle?.updateErlaubt?.() === false; }
function updateErlaubnisHinweis(u) {
  if (u?.art === "link" || u?.auto === false || !updateErlaubnisFehlt()) return "";
  return `<p class="hinweis update-erlaubnis">${UPDATE_ERLAUBNIS_FEHLT}</p><div class="knoepfe update-erlaubnis"><button type="button" ${kl("updateErlaubnisOeffnen")}>Einstellung öffnen</button></div>`;
}
function updateErlaubnisOeffnen() { window.ZeiterfassungHuelle?.updateErlaubnisOeffnen?.(); }
function updateErlaubnisPruefen() { if (!document.hidden && !updateErlaubnisFehlt()) document.querySelectorAll(".update-erlaubnis").forEach(e => e.remove()); }
function updateAntwort(ok) {
  if (location.hash.startsWith(UPDATE_SEITE)) zeigen();
  else if (ok !== true) toast(`${UPDATE_NICHT_INSTALLIERT} ${weg("einstellungen", "ueber")}.`);
}
function lokalesNetzEinstellungen() { window.ZeiterfassungHuelle?.einstellungenOeffnen?.(); }
async function lokalesNetzErlauben() {
  if (await lokalesNetzSichern()) { lokalesNetzHinweiseWeg(); return; }
  lokalesNetzEinstellungen();
}
function syncServerKarte(s) {
  const anm = s.server_anmeldung || {};
  return `<div class="card"><h2>Eigener Server als Speicherort</h2>
      <label for="sync-server">Adresse des Servers</label><input type="url" id="sync-server" autocomplete="off" spellcheck="false" placeholder="Adresse wie im Browser" value="${esc(s.server || "")}">
      <p class="hinweis">Optional: Adresse der Zeiterfassung im Heimnetz, so wie im Browser. Geht auch mit IP und Port, auch über VPN.</p>
      ${pwForm(`<label for="sync-s-benutzer">Benutzername oder E-Mail (nur bei einem Server mit Anmeldung)</label><input type="text" id="sync-s-benutzer" autocomplete="username" autocapitalize="none" spellcheck="false">
      <label for="sync-s-passwort">Passwort beim Server (wird nicht gespeichert)</label><input type="password" id="sync-s-passwort" autocomplete="current-password">`, false)}
      ${anm.fehler ? meldung(SERVER_ANMELDUNG_FEHLER[anm.fehler] || SERVER_ANMELDUNG_FEHLER.anmeldung) : ""}
      <div id="sync-srv-meldung" role="status"></div><div class="knoepfe"><button class="prim" ${kl("syncServer")}>Adresse speichern</button></div>
      ${anm.angemeldet ? `<div class="zeile"><span>Beim Server angemeldet als Gerät<br><small>${esc(anm.geraet)}</small></span><button type="button" ${kl("syncServerAbmelden")}>Abmelden</button></div>` : ""}</div>`;
}
function syncNetzKarte(s, desktop) {
  return `<div class="card"><h2>Im selben Netz</h2>
      <div class="zeile"><span>Dieses Gerät als Speicherort<br><small>ohne eigenen Server und ohne Cloud: Die anderen Geräte im selben WLAN oder VPN synchronisieren direkt mit diesem, solange die App hier läuft</small></span><input type="checkbox" ${s.freigabe ? "checked" : ""} data-wechsel="syncFreigabe" aria-label="Dieses Gerät als Speicherort"></div>
      ${s.freigabe_pausiert && !s.netz_frage ? `<p class="hinweis">${SYNC_PAUSIERT}</p>` : ""}
      ${s.netz_frage ? `<p class="hinweis"><b>Ist das dein Heimnetz?</b> ${SYNC_NETZ_FRAGE}</p><div class="knoepfe"><button type="button" ${kl("syncNetzBestaetigen")}>Ja, mein Heimnetz</button></div>` : ""}
      ${s.freigabe ? `<p class="hinweis">Auf den anderen Geräten unter „Eigener Server als Speicherort“ eintragen: <b>${s.freigabe_adressen.map(esc).join("</b> oder <b>") || "die IP-Adresse dieses Geräts mit :8793"}</b> (die IP, kein Gerätename). Erreichbar sind nur die verschlüsselten Sync-Dateien, nicht die App. ${SYNC_IM_NETZ} Fragt Windows nach dem Netzzugriff: für private Netze erlauben.</p>` : ""}
      ${desktop ? `<div class="zeile"><span>Diese Zeiterfassung am iPhone oder iPad bedienen<br><small>ohne Server und ohne Synchronisieren: Das Handy öffnet im selben WLAN oder VPN die Oberfläche dieses Rechners, solange die App hier läuft</small></span><input type="checkbox" ${s.oberflaeche ? "checked" : ""} data-wechsel="syncOberflaeche" aria-label="Diese Zeiterfassung am iPhone oder iPad bedienen"></div>
      ${s.oberflaeche ? (s.oberflaeche.qr ? `<div class="koppel-qr">${s.oberflaeche.qr}</div><p class="hinweis">Am Handy die Kamera auf den Code halten und den Link öffnen (iPhone: Safari). Als Lesezeichen sichern oder über Teilen → „Zum Home-Bildschirm“ ablegen. Das Handy zeigt und ändert dann die Daten dieses Rechners. <b>Den Code niemandem zeigen:</b> Wer ihn hat, kann im selben Netz deine Zeiten lesen und ändern. Die Verbindung ist nicht verschlüsselt, deshalb nur im eigenen WLAN oder VPN nutzen. Der Code gilt ${esc(s.oberflaeche.code_minuten)} Minuten und nur für ein Handy. Danach zeigt die Kachel von selbst einen neuen. Am Handy gilt der Zugang ${esc(s.oberflaeche.tage)} Tage nach der letzten Nutzung, danach den Code noch einmal scannen. Aus- und wieder Einschalten meldet alle Handys ab. Fragt Windows nach dem Netzzugriff: für private Netze erlauben.</p>${syncHandysHtml(s.oberflaeche.handys || [])}` : `<p class="hinweis">Dieser Rechner ist gerade in keinem Netz. Bitte WLAN oder Netzwerkkabel prüfen.</p>`) : ""}` : ""}
      <div id="sync-netz-meldung" role="status"></div></div>`;
}
function syncGithubKarte(s) {
  return `<div class="card"><h2>GitHub als Speicherort</h2>${s.github ? `<div class="zeile"><span>Verbunden mit<br><b>${esc(s.github.repo)}</b><br><small>${s.github.privat ? "privates Repo" : "öffentliches Repo"}</small></span></div>
      ${s.github.privat ? "" : `<p class="hinweis"><b>Dieses Repo ist öffentlich.</b> Jeder kann deine verschlüsselten Sync-Dateien abrufen. Stelle es bei GitHub auf privat; neu verbinden geht nur mit einem privaten Repo.</p>`}
      ${s.plattform === "browser" && NETZ ? `<p class="hinweis">${SYNC_GITHUB_NUR_SERVER}</p>` : ""}
      <div id="sync-gh-meldung" role="status"></div><div class="knoepfe"><button type="button" class="gef" ${kl("syncGithubTrennen")}>Verbindung trennen</button></div>` : `<p class="hinweis">Von überall erreichbar, ohne eigenen Server und ohne VPN: Jedes Gerät legt seine Einträge verschlüsselt in ein eigenes Repo bei GitHub. ${GITHUB_PRIVAT} So richtest du es ein:</p>
      <ol class="hinweis"><li>Bei GitHub ein leeres, privates Repo nur zum Synchronisieren anlegen.</li><li>Unter Settings → Developer settings → Fine-grained tokens ein Token anlegen: nur für dieses Repo, Berechtigung „Contents: Read and write“.</li><li>Repo und Token hier eintragen. Weitere Geräte bekommen beides beim Koppeln per Code von selbst.</li></ol>
      ${pwForm(`<label for="sync-gh-repo">Repo (konto/name)</label><input type="text" id="sync-gh-repo" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="konto/name">
      <label for="sync-gh-token">Token</label><input type="password" id="sync-gh-token" autocomplete="off">`, false)}
      <div id="sync-gh-meldung" role="status"></div><div class="knoepfe"><button type="button" class="prim" ${kl("syncGithub")}>Mit GitHub verbinden</button></div>`}</div>`;
}
function syncKoppelnKarte(s) {
  return `<div class="card"><h2>Geräte koppeln</h2>
      <p class="hinweis">Ohne Adresse und Passwort zu tippen: Beide Geräte müssen im selben WLAN oder VPN sein. Auf dem einen Gerät „Code anzeigen“, auf dem anderen den Code eingeben. Danach synchronisieren beide von selbst miteinander, in beide Richtungen. ${SYNC_IM_NETZ}</p>
      ${s.kopplung ? `<div class="koppel-qr">${s.kopplung.qr}</div><p class="koppel-code" aria-label="Kopplungs-Code">${esc(s.kopplung.code)}</p><p class="hinweis">Diesen Code am anderen Gerät scannen (Android-App: „QR-Code scannen“) oder eingeben. Er gilt noch ${Math.ceil(s.kopplung.sekunden / 60)} Minuten und für genau ein Gerät.</p>` : ""}
      <div class="knoepfe"><button type="button" ${kl("syncKoppeln")}${s.passwort ? "" : " disabled"}>${s.kopplung ? "Neuen Code anzeigen" : "Code anzeigen"}</button></div>
      ${s.passwort ? "" : `<p class="hinweis">Zum Anzeigen eines Codes erst ein Passwort festlegen. Zum Eingeben eines Codes ist keines nötig.</p>`}
      <label for="sync-code">Code vom anderen Gerät</label><input type="text" id="sync-code" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="XXXX-XXXX-XXXX-XXXX" maxlength="24">
      <div id="sync-kp-meldung" role="status"></div><div class="knoepfe"><button type="button" class="prim" ${kl("syncKoppelnAnnehmen")}>Koppeln</button>${s.plattform === "android" ? `<button type="button" ${kl("syncScannen")}>QR-Code scannen</button>` : ""}</div>
      <video id="sync-video" class="koppel-video" playsinline muted hidden></video></div>`;
}
const WEGE = {
  desktop: ["<b>Per Code</b> mit der Android-App oder einer anderen Windows-App im selben WLAN oder VPN", "<b>Cloud-Ordner</b>, den alle Geräte sehen (zum Beispiel iCloud Drive, Google Drive, OneDrive)", "<b>Eigener Server</b> als Speicherort (auch für iPhone und iPad mit der Web-App)", "<b>Dieses Gerät als Speicherort</b> für die anderen im selben WLAN oder VPN (Schalter unten)", "<b>iPhone und iPad ohne Server:</b> Synchronisieren über GitHub, oder das Handy bedient diese Zeiterfassung im WLAN (Schalter unten)"],
  android: ["<b>Per Code oder QR-Code</b> mit der Windows-App oder einem anderen Android-Handy im selben WLAN oder VPN", "<b>Cloud-Ordner</b>, den alle Geräte sehen (zum Beispiel Google Drive)", "<b>Eigener Server</b> als Speicherort", "<b>Dieses Gerät als Speicherort</b> für die anderen im selben WLAN oder VPN (Schalter unten)"],
  netz: ["<b>Von selbst mit dem Server</b>, von dem diese App kommt. Über ihn bleiben auch die Windows-App und die Android-App auf demselben Stand, wenn dort seine Adresse eingetragen ist"],
  browser: ["<b>Sync-Dateien von Hand</b> austauschen, zum Beispiel über iCloud Drive"],
  server: ["<b>Dieser Server ist der Speicherort:</b> Windows-App, Android-App und die Web-App fürs Handy synchronisieren über ihn"],
  fern: [],
  anmeldedienst: ["<b>Windows-App und Android-App</b> synchronisieren mit diesem Server: dort unter „Synchronisieren“ Adresse, Benutzername oder E-Mail und Passwort eintragen. Die Geräte stehen in den Einstellungen unter „Geräte und Anmeldung“, Kachel „Angemeldete Geräte“", "<b>iPhone und iPad</b>: in Safari die Adresse dieses Servers mit <b>/mobil/</b> am Ende öffnen, anmelden und „Zum Home-Bildschirm“ wählen. Diese Web-App synchronisiert über diesen Server"],
};
const WEGE_NICHT = {netz: "Direkt mit der Windows-App oder per Code geht es in der Web-App nicht: Der Browser lässt das nicht zu.", browser: "Per Code, Cloud-Ordner oder direkt mit der Windows-App geht es in der Web-App nicht: Der Browser lässt das nicht zu.",
  fern: "Du bedienst hier die Zeiterfassung auf deinem Rechner. Alles, was du einträgst, steht sofort dort: Es gibt nichts zu synchronisieren. Das Synchronisieren mit weiteren Geräten richtest du am Rechner ein."};
const WEG_GITHUB = "<b>GitHub</b>: ein eigenes Repo als Speicherort, von überall erreichbar.";
function wegeHtml(art, ohneGithub) {
  const wege = art === "fern" ? [] : [...(WEGE[art] || []), ...(modulAn("github") && !ohneGithub ? [`${WEG_GITHUB} ${GITHUB_PRIVAT}`] : [])];
  return `${wege.length ? `<p class="hinweis"><b>So synchronisiert diese Fassung:</b></p><ul class="hinweis">${wege.map(w => `<li>${w}</li>`).join("")}</ul>` : ""}${WEGE_NICHT[art] ? `<p class="hinweis">${WEGE_NICHT[art]}</p>` : ""}`;
}
async function browserWahlHtml(erstesMal) {
  let b;
  try { b = await api("GET", "/desktop/browser"); } catch (e) { return ""; }
  if (!b.desktop || (erstesMal && (b.wahl || b.vorhanden.length < 2))) return "";
  const namen = {edge: "Microsoft Edge", chrome: "Google Chrome", firefox: "Firefox", standard: "Standardbrowser (als Tab)"};
  return `<div class="card"><h2>${erstesMal ? "Welchen Browser bevorzugst du?" : "Browser für das Fenster der App"}</h2>
    <p class="hinweis">Die App zeigt ihr Fenster in einem Browser, der auf diesem Gerät installiert ist. Edge und Chrome öffnen ein eigenes Fenster ohne Adresszeile, Firefox ein gewöhnliches Fenster. Die Wahl gilt ab dem nächsten Start${erstesMal ? ` und lässt sich später unter „${weg("einstellungen", "aussehen")}“ ändern` : ""}.</p>
    <div class="knoepfe">${[...b.vorhanden, "standard"].map(k => `<button type="button" class="${b.wahl === k ? "prim" : ""}" ${kl("browserWaehlen", k)}>${namen[k]}</button>`).join("")}</div></div>`;
}
async function browserWaehlen(k) {
  try { await api("PUT", "/desktop/browser", {wahl: k}); } catch (e) { toastFehler(e.message); return; }
  seitenCacheLeeren(); toast("Gespeichert. Gilt ab dem nächsten Start der App."); zeigen();
}
function sichernBand() {
  if (!sichernFaellig() || seitenName() === "sicherung" || !modulAn("sicherung")) return "";
  if (seitenName() === "start" && ZUTUN_IDS.some(id => String(id).startsWith("sicherung-"))) return "";   // auf dem Live-Stand sagt es die Karte „Zu tun“
  const tage = tageSeitSicherung(), rot = tage !== null && tage >= KONFIG.sicherung_rot_tage;
  return `<div class="demo-band${rot ? " rot" : ""}" id="sichern-band" role="status"><span><b>${tage === null ? "Noch nie gesichert" : `Seit ${tage} Tagen nicht gesichert`}</b><span class="band-lang"> · Deine Daten liegen nur auf diesem Gerät</span></span><a class="btn" href="#/sicherung">Jetzt sichern</a></div>`;
}
function heimBand() {
  if (PLATTFORM !== "browser" || alsApp() || !/iPhone|iPad|iPod/.test(navigator.userAgent) && !(/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1)) return "";
  return `<div class="demo-band" role="status"><span><b>Als App ablegen</b> · Teilen-Symbol, dann „Zum Home-Bildschirm“. Erst dort eintragen: Die App hat einen eigenen Speicher, und nur ihn behält das Gerät auf Dauer.</span></div>`;
}
function neueVersionBand() {
  return `<div class="demo-band" id="neu-version"><span><b>Neue Version bereit</b><span class="band-lang"> · In diesem Fenster läuft noch die alte Fassung</span></span><button ${kl("neuLaden")}>Neu laden</button></div>`;
}
function baender() {
  return demoBanner() + heimBand() + sichernBand()
    + (NEUE_VERSION ? neueVersionBand() : "")
    + (KONFLIKTE && seitenName() !== "sync" && !navWeg("sync") ? `<div class="demo-band"><span><b>${KONFLIKTE === 1 ? "Ein Konflikt" : KONFLIKTE + " Konflikte"} nach dem Synchronisieren</b><span class="band-lang"> · auf zwei Geräten verschieden geändert</span></span><a class="btn" href="#/sync">Entscheiden</a></div>` : "");
}
const aufzaehlung = (teile, bindewort = "und") => { const t = teile.filter(Boolean); return t.length > 1 ? t.slice(0, -1).join(", ") + ` ${bindewort} ` + t.at(-1) : t.join(""); };
const RUNDGANG_SEITEN = [
  {get titel() { return NAME_START; }, text: () => `Der ${NAME_START} zeigt ${aufzaehlung(["heute", modulAn("gleitzeit") && "Gleitzeit", modulAn("urlaub") && "Urlaub", modulAn("zutun") && "was zu tun ist"])} auf einen Blick. ${rundgangStempeln()}${hoModus() === "grenze" ? " Über den Quoten zeigen zwei Ampeln, wie viel Büro-Zeit bis Monatsende und bis Jahresende noch nötig ist." : ""}`},
  {titel: "Zeit", text: () => "Unter Zeit siehst du Tag, Woche und Monat. Tippe auf einen Tag, um ihn zu ändern; ist er leer, trägst du ihn mit „Für diesen Tag eintragen“ ein. „Heute“ oben in der Leiste öffnet den heutigen Tag."},
  {titel: "Homeoffice", text: () => ({nur: "Hier steht deine Jahresübersicht. Du arbeitest nur im Homeoffice, darum gibt es keine Grenze.",
    ohne: "Hier stehen deine Homeoffice-Quote (nur zur Info) und die Jahresübersicht. Eine Grenze gibt es bei dir nicht."})[hoModus()]
    || `Hier stehen deine Homeoffice-Quote und die Jahresübersicht. Der Spielraum zeigt, wie viel Homeoffice bis zu deiner Grenze von ${Number(KONFIG.ho_grenze)} % noch geht.`, nur: () => hoModus() !== "kein"},
  {titel: "Abwesenheit und Auswertung", text: () => {
    const krank = modulAn("krank"), urlaub = modulAn("urlaub") && (modulAn("planung") ? "planst du Urlaub" + (krank ? " und trägst Krankheit ein" : "") : "trägst du Urlaub" + (krank ? " und Krankheit" : "") + " ein");
    const ab = urlaub || (krank ? "trägst du Krankheit ein" : "");
    const aus = aufzaehlung([modulAn("export") && "Export", (modulAn("monatsnachweis") || modulAn("nachweis")) && "Nachweise"]);
    return `${ab ? `Unter Abwesenheit ${ab}. ` : ""}${aus ? `Unter Auswertung findest du ${aus}.` : "Die Auswertung ist bei dir abgeschaltet."}${modulAn("freizeit") ? " Dein Freizeitkonto steht bei den Sondertagen." : ""}`;
  }},
  {titel: "Daten, Einstellungen, Hilfe", text: () => `Unter Daten sicherst du deine Einträge${modulAn("abgleich") ? " und richtest das Synchronisieren ein" : ""}. In den Einstellungen stehen Regeln, Aussehen und Module. Die Hilfe zur Seite öffnest du am Handy mit „Hilfe zu …“ im Menü, am Rechner mit „Hilfe“ in der Seitenleiste; die Lupe oben sucht Tage; Schritt für Schritt mit Bildern steht es im Wiki.`},
];
function rundgangStempeln() {
  const handy = document.body.dataset.design === "handy";
  if (modulAn("stempel")) return handy ? "Mit der Stempel-Taste startest und beendest du die Stempeluhr." : "Mit „Kommen“ und „Gehen“ in der Hauptkachel startest und beendest du die Stempeluhr.";
  return handy ? "Mit der Stempel-Taste trägst du den heutigen Tag ein." : "Mit „Heute eintragen“ in der Hauptkachel trägst du den heutigen Tag ein.";
}
function rundgangSeiten() {
  return RUNDGANG_SEITEN.filter(s => !s.nur || s.nur()).map(s => ({titel: s.titel, text: s.text()}));
}
function rundgangBlatt(seiten, i, aktion) {
  const s = seiten[i];
  blatt(`<h3 tabindex="-1">${s.titel}</h3><p class="hinweis">Seite ${i + 1} von ${seiten.length}</p><p>${s.text}</p>
    <div class="knoepfe">${i > 0 ? `<button ${kl(aktion, i - 1)}>Zurück</button>` : ""}${i < seiten.length - 1 ? `<button class="prim" ${kl(aktion, i + 1)}>Weiter</button>` : ""}<button ${kl("blattZu")}>Beenden</button></div>`);
  ueberschriftFokus($("#blatt-inh h3"));
}
function rundgang(i) { rundgangBlatt(rundgangSeiten(), i, "rundgang"); }
function rundgangStart() { rundgang(0); }

const NEU_ZEIGEN = "ho_neu_zeigen", NEU_AUS = "aus", NEU_WIKI = "/Neuigkeiten", NEU_VERSION = "ho_neu_version";   // NEU_VERSION: zuletzt gezeigte Version
let neuVorher = "";                                     // Version, die dieses Gerät vor dem Laden kannte (leer: neues Gerät)
function neuErsterStart(alteVersion) {
  if (alteVersion && !speicher.l(NEU_VERSION, "")) speicher.s(NEU_VERSION, alteVersion);
  neuVorher = speicher.l(NEU_VERSION, "");
}
function neuFaellig() {
  return !!neuVorher && !!APP_VERSION && neuVorher !== APP_VERSION && speicher.l(NEU_ZEIGEN, "") !== NEU_AUS && !DEMO?.aktiv && !blattOffen();
}
function neuAnbieten() {
  if (!neuFaellig()) return;
  neuVorher = APP_VERSION;
  speicher.s(NEU_VERSION, APP_VERSION);
  $("#titel").focus({preventScroll: true});
  neuHinweis();
}
function neuHinweis() {
  blatt(`<h3 tabindex="-1">Neu in dieser Version</h3><p>Die App wurde aktualisiert. Was sich geändert hat, steht im Wiki.</p>
    <div class="knoepfe">${wikiLink("Neuigkeiten im Wiki", NEU_WIKI, ' class="btn prim"')}<button ${kl("neuNichtMehr")}>Nicht mehr zeigen</button><button ${kl("blattZu")}>Schließen</button></div>`);
  ueberschriftFokus($("#blatt-inh h3"));
}
function neuNichtMehr() {
  speicher.s(NEU_ZEIGEN, NEU_AUS);
  blattZu();
  toast(`Wird nicht mehr gezeigt. Einschalten unter ${weg("einstellungen", "aussehen")}.`);
}
function neuSchalten(an) { speicher.s(NEU_ZEIGEN, an ? "" : NEU_AUS); }
function neuKarte() {
  const an = speicher.l(NEU_ZEIGEN, "") !== NEU_AUS;
  return `<div class="card"><h2>Neu in dieser Version</h2><div class="zeile"><span>Nach einem Update zeigen<br><small>kurzer Hinweis auf die Neuigkeiten, gilt nur auf diesem Gerät</small></span><input type="checkbox" ${an ? "checked" : ""} data-wechsel="neuSchalten" data-nur-geraet aria-label="Neu in dieser Version nach einem Update zeigen"></div><div class="knoepfe">${wikiLink("Neuigkeiten im Wiki", NEU_WIKI, ' class="btn"')}</div></div>`;
}
function artWahl(id, wert, frage) {
  if (einOrt()) return festerOrt(id);
  return `<label id="${id}-name">${frage}</label>${segHtml([["ho", "Homeoffice"], ["dst", "Büro"]], wert, {id, beschriftet: `${id}-name`})}`;
}
function artBinden(id) {
  document.querySelectorAll(`#${id} button`).forEach(b => b.onclick = () => document.querySelectorAll(`#${id} button`).forEach(x => x.classList.toggle("on", x === b)));
}
const artWert = id => (document.querySelector(`#${id} button.on`) || {dataset: {v: "ho"}}).dataset.v;
const TOAST_MIN_MS = 3200, TOAST_MS_JE_ZEICHEN = 60;
const TOAST_AUSBLENDEN_MS = 200;                        // wie --dauer-2 in grundlage.css: erst nach dem Ausblenden ist der Text weg
function toastFeld() { let t = $("#toast"); if (!t) { t = document.createElement("div"); t.id = "toast"; t.setAttribute("role", "status"); document.body.appendChild(t); } return t; }
async function updateInstalliertMelden() {
  const u = await api("GET", "/update").catch(() => null);
  if (!u?.installiert) return;
  toast(`Neue Version installiert: ${versionText(u.installiert)}.`, 8000);
  api("PUT", "/update", {gemeldet: u.installiert}).catch(() => {});
}
function meldungOben(text) { toast(text, undefined, true); }
const toastDauer = text => Math.max(TOAST_MIN_MS, String(text).length * TOAST_MS_JE_ZEICHEN);
function toast(text, dauer = toastDauer(text), oben = false, dringend = false) {
  const t = toastFeld();
  t.classList.toggle("oben", oben);
  t.setAttribute("role", dringend ? "alert" : "status");               // vor dem Text: die Rolle entscheidet, wie dringend der Screenreader ihn ansagt
  t.textContent = festText(text); t.classList.add("an"); clearTimeout(t._z);
  t._z = setTimeout(() => { t.classList.remove("an"); t._z = setTimeout(() => { t.textContent = ""; }, TOAST_AUSBLENDEN_MS); }, dauer);
}
function toastFehler(text) { toast(text, 2 * toastDauer(text), false, true); }
const PROGNOSE_OHNE_WERT = "–";
const tempoQuote = p => p.ohne_daten ? PROGNOSE_OHNE_WERT : p.auto_quote;
const endeOffen = p => p.ende_offen;
const endeQuote = p => endeOffen(p) ? PROGNOSE_OHNE_WERT : p.quote_ende;
const quoteFarbe = (qa, art, rot) => !rot ? "" : (art === "jahr" ? qa?.jahr : qa)?.stufe === "gelb" ? "gelb" : "rot";
const prognoseKlasse = (p, qa, art) => endeOffen(p) ? "offen" : p.status === "ueber" && quoteFarbe(qa, art, true) === "gelb" ? "knapp" : p.status;
const PROGNOSE_OHNE_TEMPO = "Noch kein gearbeiteter Tag, darum noch keine Prognose nach deinem Tempo.";
const AUTO_OHNE_TEMPO = "noch kein Tempo";
function jahresPrognoseHtml(p, qa) {
  if (!p) return "";
  const offen = endeOffen(p);
  let satz;
  if (offen) satz = PROGNOSE_OHNE_TEMPO;
  else if (p.status === "ueber") satz = `<b class="${esc(quoteFarbe(qa, "jahr", true))}">${p.quote_ende}</b> am Jahresende, <b>${p.reserve} Std.</b> zu viel HO. ${p.buero_reicht_nicht
    ? `Auch mit Büro an allen restlichen Tagen bleibt es über ${p.grenze ?? KONFIG.ho_grenze} % (dann ${p.varianten.at(-1).quote}).`
    : `Es fehlen noch mindestens ${tage(p.noetig_tage)} Büro (etwa ${komma(p.noetig_je_woche)} pro Woche).`}`;
  else satz = `<b>${p.quote_ende}</b> am Jahresende. Noch <b>${p.reserve} Std.</b> (${tage(p.reserve_tage)}) HO-Luft bis ${p.grenze ?? KONFIG.ho_grenze} %.`;
  if (!offen) satz += `<br><small>Annahme: ${anzahl(p.restwochen, "Woche", "Wochen")} Rest, ${tage(p.rate)} Büro pro Woche${p.rate_hand ? "" : " (automatisch)"}, Rest Homeoffice.</small>`;
  return `<div class="prognose ${esc(prognoseKlasse(p, qa, "jahr"))}"><span>Jahr ${p.jahr}</span><div>${satz}
    <span class="var-titel">Büro pro Woche (antippen, um die Annahme zu wählen):</span>${bueroWahlHtml(p)}</div></div>`;
}
const bueroWahlHtml = p => `<div class="varianten">${p.varianten.map(v => `<button type="button" class="${v.rot ? "rot" : ""} ${v.rate === p.rate && !endeOffen(p) ? "gew" : ""}" ${kl("bueroSetzen", String(v.rate))} aria-label="${tage(v.rate)} Büro pro Woche annehmen, Quote ${v.quote}${v.rot ? ", über der Grenze" : ""}"><b>${v.quote}</b><small>${tage(v.rate)}</small></button>`).join("")}</div><button type="button" class="auto-knopf ${p.rate_hand ? "" : "gew"}" ${kl("bueroSetzen", "")}>Automatisch (${p.ohne_daten ? AUTO_OHNE_TEMPO : `${tage(p.rate_auto)} Büro, nach deinem Jahr`})</button>`;
async function bueroSetzen(w) { try { await api("PUT", "/buero", {rate: w}); zeigen(); } catch (e) { toastFehler(e.message); } }

function ring(q, text, rot, grenze = KONFIG.ho_grenze) {
  const RING_R = 48, RING_SPITZE = 54, RING_BASIS = 63, RING_BASIS_HALB = 4;
  const U = 2 * Math.PI * RING_R, p = q === null ? 0 : Math.min(1, q);
  const phi = (grenze / 100) * 2 * Math.PI, sx = Math.sin(phi), sy = -Math.cos(phi), nx = -sy, ny = sx;       // Richtung nach außen (sx, sy), quer dazu (nx, ny)
  const pt = (r, q2 = 0) => `${(64 + r * sx + q2 * nx).toFixed(1)},${(64 + r * sy + q2 * ny).toFixed(1)}`;
  const RING_ZAHL_HALB = 15, RING_ZAHL_HOCH = 11, RING_ZAHL_LUFT = 3, RING_ECKEN = [[1, 1, "start"], [127, 1, "end"], [1, 127, "start"], [127, 127, "end"]];
  const oben = e => e[1] < 64;
  const dreieck = [[RING_SPITZE, 0], [RING_BASIS, RING_BASIS_HALB], [RING_BASIS, -RING_BASIS_HALB]].map(([r, q2]) => [64 + r * sx + q2 * nx, 64 + r * sy + q2 * ny]);
  const mitte = ([x, , anker]) => x + (anker === "start" ? RING_ZAHL_HALB : -RING_ZAHL_HALB);   // am Rand ausgerichtet: ragt nie seitlich aus dem Quadrat
  const [vonY, bisY] = [e => e[1] - (oben(e) ? RING_ZAHL_LUFT : RING_ZAHL_HOCH), e => e[1] + (oben(e) ? RING_ZAHL_HOCH : RING_ZAHL_LUFT)];   // Höhe der Zahl in der Ecke
  const frei = e => !dreieck.some(([px, py]) => Math.abs(px - mitte(e)) <= RING_ZAHL_HALB && py >= vonY(e) && py <= bisY(e));
  const naehe = e => Math.hypot(mitte(e) - 64 - RING_BASIS * sx, e[1] - 64 - RING_BASIS * sy);
  const ecken = [...RING_ECKEN].sort((a, b) => naehe(a) - naehe(b)), ecke = ecken.find(frei) ?? ecken[0], [tx, ty, anker] = ecke;
  return `<div class="ring ${rot ? "rot" : ""}"><svg viewBox="0 0 128 128" aria-hidden="true"><circle class="bahn" cx="64" cy="64" r="${RING_R}"/>
    ${p > 0 ? `<circle class="fort" cx="64" cy="64" r="${RING_R}" stroke-dasharray="${(U * p).toFixed(1)} ${U.toFixed(1)}"/>` : ""}</svg>
    ${mitGrenze() ? `<svg class="m80" viewBox="0 0 128 128" aria-hidden="true"><polygon points="${pt(RING_SPITZE)} ${pt(RING_BASIS, RING_BASIS_HALB)} ${pt(RING_BASIS, -RING_BASIS_HALB)}"/><text x="${tx.toFixed(1)}" y="${ty.toFixed(1)}" text-anchor="${anker}" dominant-baseline="text-${oben(ecke) ? "before" : "after"}-edge">${grenze} %</text></svg>` : ""}
    <div class="mitte"><b>${text}</b><small>HO-Quote</small>${mitGrenze() ? `<span class="sr">, Grenze ${grenze} %</span>` : ""}</div></div>`;
}
function heuteEintragen() {
  if (jahr !== heute.getFullYear() || monat !== heute.getMonth() + 1) { jahr = heute.getFullYear(); monat = heute.getMonth() + 1; location.hash = `#/monat/${jahr}/${monat}`; setTimeout(() => tagBearbeiten(iso(jahr, monat, heute.getDate())), 500); }
  else tagBearbeiten(iso(jahr, monat, heute.getDate()));
}
// ---- demo.js ----
"use strict";
function demoCookie(an) { seitenCacheLeeren(); einstellungKeks("ho_demo", an ? "1" : ""); }
async function demoStart() {
  try { await api("POST", "/demo"); demoCookie(true); location.hash = "#/start"; location.reload(); } catch (e) { toastFehler(e.message); }
}
function demoEnde() { demoCookie(false); location.hash = "#/start"; location.reload(); }
function demoBanner() {
  return DEMO && DEMO.aktiv ? `<div class="demo-band"><span><b>Demo-Modus</b><span class="band-lang"> · Beispieldaten, deine echten Daten bleiben unberührt</span></span><button ${kl("demoEnde")}>Demo beenden</button></div>` : "";
}
// ---- stempeluhr.js ----
"use strict";
const uhr = s => { s = Math.max(0, Math.floor(s)); return `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`; };

let stempelDaten = null;
const STEMPEL_KOMMEN = "Kommen", STEMPEL_GEHEN = "Gehen", STEMPEL_PAUSE = "Pause", STEMPEL_WEITER = "Weiter";
const STEMPEL_VERWERFEN = "Laufende Zeit verwerfen";
const STEMPEL_VERWERFEN_FRAGE = "Laufende Zeit verwerfen?\n\nEs wird nichts gebucht.", STEMPEL_VERWORFEN = "Verworfen. Es wurde nichts gebucht.";
const STEMPEL_ZEITFELDER = "#s-beginn, #s-ende, #s-pause, #gv-ende, #bk-beginn";
const STEMPEL_WEITER_NAME = "Weiter (Kommen buchen)";                  // Name der Knöpfe „Weiter“ für Screenreader (Band, Stempel-Taste)
const stempelKnopf = d => d && d.laeuft ? `${STEMPEL_GEHEN} (${jetztZeit()})` : pauseHeute() ? STEMPEL_WEITER : STEMPEL_KOMMEN;
const stempelKnopfName = d => d && d.laeuft ? `${STEMPEL_GEHEN}, jetzt ${jetztZeit()}, Stempeluhr öffnen` : stempelKnopf(d);
const gehenSofortName = () => stempelFrueher() ? stempelKnopfName(stempelDaten) : `${STEMPEL_GEHEN} jetzt buchen, ${jetztZeit()}`;
const stempelTasteName = () => stempelDaten?.laeuft ? gehenSofortName() : !modulAn("stempel") ? "Heute eintragen" : pauseHeute() ? STEMPEL_WEITER_NAME : "Kommen buchen";
const hauptKnopfAktion = () => einOrt() ? "plusTaste" : "stempelBlatt";
const hauptKnopfName = d => einOrt() ? stempelTasteName() : stempelKnopfName(d);
function gehenLaufend() {
  if (!stempelDaten?.laeuft) return;
  const text = stempelKnopf(stempelDaten), name = stempelKnopfName(stempelDaten), karte = $("#hk-gehen");
  if (karte && karte.textContent !== text) { karte.textContent = text; karte.setAttribute("aria-label", hauptKnopfName(stempelDaten)); }
  for (const [e, n] of [[$("#fab"), gehenSofortName()], [$("#b-gehen"), name]]) if (e && e.getAttribute("aria-label") !== n) e.setAttribute("aria-label", n);
}
const PAUSE_MERKER = "ho_pause";
const PAUSE_OFFEN = "Pause seit {seit} Uhr am {tag} nicht beendet. Nachtragen?";
function pauseGemerkt() { const p = stempelDaten?.pause; return p && typeof p === "object" && typeof p.datum === "string" ? p : null; }
const pauseHeute = () => !(stempelDaten && stempelDaten.laeuft) && pauseGemerkt()?.datum === zeitHeuteIso();
async function pauseMachen({art = stempelDaten.art, ende = jetztZeit(), freigabe = false} = {}) {
  try {
    const r = await api("POST", "/stempel", {aktion: "stop", art, ende, pause: null, freigabe, als_pause: true});   // Dienst merkt „Pause um …“
    stempelUebernehmen(r, true);
    const text = gehenText(r, STEMPEL_PAUSE);
    rueckgaengigZeigen(r, text) || toast(text);
  } catch (e) { formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER}); }
}
function weiterMachen() { return einOrt() ? kommenMit(einOrt()) : weiterBlatt(); }
function weiterBlatt() {
  const p = pauseGemerkt() || {}, art = p.art || "ho";
  blatt(`<h3>${STEMPEL_WEITER}</h3><p class="hinweis mitte">Pause seit ${esc(p.seit || "")} Uhr. Beginn jetzt (${jetztZeit()} Uhr).</p>
    ${artWahl("w-art", art, "Wo arbeitest du weiter?")}<div id="s-fehler"></div>
    <div class="knoepfe"><button class="prim" id="w-ok">${STEMPEL_WEITER}</button></div>`);
  artBinden("w-art");
  $("#w-ok").onclick = gesperrt(() => kommenMit(artWert("w-art")));
}
function pauseBand(b) {
  const seit = esc(pauseGemerkt().seit);
  b.dataset.pause = 1;
  b.innerHTML = `<button type="button" id="b-korrektur" aria-label="${STEMPEL_PAUSE} seit ${seit} Uhr. ${STEMPEL_WEITER}"><i></i><span>${STEMPEL_PAUSE} seit\u00a0${seit}</span></button>`
    + `<button type="button" id="b-gehen" aria-label="${STEMPEL_WEITER_NAME}"><u>${STEMPEL_WEITER} ›</u></button>`;
  for (const id of ["#b-korrektur", "#b-gehen"]) $(id).onclick = gesperrt(weiterMachen);
}
async function pauseOffenPruefen() {
  const p = pauseOffen();
  if (!p || blattOffen()) return;
  try { if ((DEMO || await api("GET", "/demo")).aktiv) return; } catch (e) { return; }
  blatt(`<h3>${STEMPEL_PAUSE} nicht beendet</h3><p id="pause-offen">${esc(PAUSE_OFFEN.replace("{seit}", p.seit).replace("{tag}", de(p.datum)))}</p>
    <div class="knoepfe"><a class="btn prim" id="po-tag" href="#/tag/${esc(p.datum)}">Nachtragen</a><button id="po-aus">Nicht mehr zeigen</button></div>`);
  for (const id of ["#po-tag", "#po-aus"]) $(id).onclick = () => { speicher.s(PAUSE_MERKER, pauseSchluessel(p)); blattZu(); };
}
const pauseSchluessel = p => `${p.datum} ${p.seit}`;
function pauseOffen() {
  const p = pauseGemerkt();
  return p && p.datum < zeitHeuteIso() && speicher.l(PAUSE_MERKER, "") !== pauseSchluessel(p) ? p : null;
}
const STEMPEL_NEU_ZEICHNEN = ["start", "woche"];
let stempelStandNr = 0;   // zählt jeden neuen Stand der Uhr: eine späte Antwort mit älterer Nummer wird verworfen
function stempelUebernehmen(daten, tagGeaendert) {
  stempelStandNr++; stempelDaten = daten; stempelDaten.t0 = Date.now();
  blattZuOhneFrage(); stempelAnzeige();
  if (tagGeaendert) zeigen().then(tagSpalteAuffrischen);            // die Spalte am Rechner zeigt sonst den Stand vor der Buchung
  else if (STEMPEL_NEU_ZEICHNEN.includes(seitenName())) zeigen();
  else quoteAmpelLaufend(true);                                     // Monat und Jahr: Quote-Karte gleich mit dem neuen Stand der Uhr, nicht erst im 60-s-Takt
}
async function stempelLaden() {
  try { stempelDaten = await api("GET", "/stempel"); stempelDaten.t0 = Date.now(); } catch (e) { stempelDaten = null; }
  stempelAnzeige();
}
const STEMPEL_VERGESSEN_S = 10 * 3600;
const GEHEN_HINWEIS_VORGABE_MIN = 9 * 60 + 55;   // wie konfig.STANDARD[GEHEN_HINWEIS_MIN]: erste Frage 09:55, letzte um 10:00
const gehenGrenzeS = () => (KONFIG.gehen_hinweis_min || GEHEN_HINWEIS_VORGABE_MIN) * 60;
function stempelFrueher() {
  const h = wanduhr(), d = stempelDaten;
  return !!(d && d.laeuft && d.start_datum && d.start_datum !== iso(h.getFullYear(), h.getMonth() + 1, h.getDate()));
}
const beginnKuenftig = () => stempelFrueher() && stempelDaten.start_datum > zeitHeuteIso();
const stempelTag = () => stempelDaten.start_datum.split("-").reverse().join(".");
const stempelSeit = () => stempelFrueher() ? `${stempelTag().slice(0, 6)}, ${stempelDaten.start_text}` : stempelDaten.start_text;
function stempelSekunden() { return stempelDaten && stempelDaten.laeuft ? stempelDaten.sekunden + (Date.now() - stempelDaten.t0) / 1000 : 0; }
const stempelMinuten = () => Math.floor(stempelSekunden() / 60);
const stempelHeute = () => !!(stempelDaten && stempelDaten.laeuft) && !stempelFrueher();
const stempelOrt = () => stempelDaten.art === "ho" ? "HO" : "Büro";
function laufendeMinuten() { return stempelHeute() ? stueckWert(stempelDaten.live) : 0; }
const laufendesKonto = () => stempelHeute() && stempelDaten.konto_live ? stueckWert(stempelDaten.konto_live) : 0;
const laufendeFreizeit = () => stempelHeute() && stempelDaten.freizeit_live ? stueckWert(stempelDaten.freizeit_live) : 0;
function stueckWert(stuecke) {
  const i = stempelMinuten(), [von, wert, steigung] = (stuecke || []).reduce((s, x) => x[0] <= i ? x : s, [0, 0, 1]);
  return wert + steigung * (i - von);
}
function uhrZaehltInWoche(tage) {
  const heute = tage.find(t => t.datum === zeitHeuteIso());
  return !!heute && !heute.frei && !heute.vor_beginn;
}
function gleitzeitLaufend() {
  [$("#gz-tag"), $("#gz-kw")].forEach(e => { if (e) e.textContent = zeitText(+e.dataset.min + laufendeMinuten()); });
  uebersichtLaufend();
  gzKachelLaufend();
  freizeitLaufend();
  fortschrittLaufend();
  tagLaufend();
  wocheLaufend();
  quoteLiveZeichnen(`${laufendeMinuten()}/${laufendesKonto()}`);
  feierabendLaufend();
  gehenLaufend();
  pflichtHinweisLaufend();
  livePunktLaufend();
}
function livePunktLaufend() {
  const p = $("#live-punkt"), weg = !stempelHeute();
  if (p && p.hidden !== weg) p.hidden = weg;
}
const ZIEL_ERREICHT_JS = "Tagessoll erreicht ()";
const zielErreicht = plus => ZIEL_ERREICHT_JS.replace("()", `(+${zeitText(plus)})`);
const ZIEL_NOCH_JS = "Noch () bis Tagessoll";
const zielNoch = rest => ZIEL_NOCH_JS.replace("()", zeitText(rest));
function uebersichtLaufend() {
  for (const e of [$("#gz-saldo-tag"), $("#gz-saldo-kw")]) {
    const m = e ? +e.dataset.min + laufendeMinuten() : 0, txt = zeitText(m, true);
    if (e && e.zuletzt !== txt) { e.textContent = txt; e.className = `saldo ${saldoKlasse(m)}`; e.zuletzt = txt; }
  }
  const z = $("#gz-ziel-tag"), plus = z ? +z.dataset.min + laufendeMinuten() : 0;
  const satz = !z || laufendeMinuten() <= 0 ? "" : plus >= 0 ? zielErreicht(plus) : "noch" in z.dataset ? zielNoch(-plus) : "";
  if (satz && z.zuletzt !== satz) { z.textContent = satz; z.zuletzt = satz; }
  const l = $("#hk-lauf"), lauf = laufText();
  if (l && l.zuletzt !== lauf) { l.textContent = lauf; l.zuletzt = lauf; }
}
function freizeitStand(min, text) {
  const m = Number(min) + laufendeFreizeit();
  return `<span id="fz-konto" class="saldo ${saldoKlasse(m)}" data-min="${Number(min)}" data-gezeigt="${m}">${laufendeFreizeit() ? gzSaldo(m) : esc(text)}</span>`;
}
function saldoLaufend(e, m) {
  if (!e || (e.zuletzt ?? +e.dataset.gezeigt) === m) return false;
  e.zuletzt = m; e.textContent = gzSaldo(m); e.className = `saldo ${saldoKlasse(m)}`;
  return true;
}
function freizeitLaufend() {
  const e = $("#fz-konto");
  if (e) saldoLaufend(e, +e.dataset.min + laufendeFreizeit());
}
const fortschrittBreite = (min, soll) => `width:round(down,${Math.min(100, Math.max(0, min / soll * 100)).toFixed(2)}%,1px)`;
function fortschrittLaufend() {
  document.querySelectorAll(".k-balken[data-live]>i").forEach(i => {
    const stil = fortschrittBreite(+i.parentElement.dataset.min + laufendeMinuten(), +i.parentElement.dataset.soll);
    if (i.zuletzt !== stil) { i.style.cssText = stil; i.zuletzt = stil; }
  });
}
const laufText = () => hhmm(stempelMinuten());
const FEIERABEND_SOLL = "Soll erreicht";
function grenzeName(datum) {
  const g = freigabeGrenze(datum), h = Math.floor(g / 60), m = g % 60;
  if (!g) return "";
  return m ? `Tagesgrenze ${h}:${String(m).padStart(2, "0")} h` : `${h}-Stunden-Grenze`;
}
const feierabendGrenze = () => grenzeName(stempelDaten?.start_datum || "");
function feierabendTeil(name, zeitpunkt) {
  if (!name || !zeitpunkt || !stempelDaten?.laeuft) return "";
  const erreicht = (Date.parse(zeitpunkt) - Date.parse(stempelDaten.start)) / 1000 <= stempelSekunden();
  return `${name} ${erreicht ? "seit" : "um"} ${zeitpunkt.slice(11, 16)}`;
}
const feierabendTeile = () => [feierabendTeil(FEIERABEND_SOLL, stempelDaten?.soll_erreicht_um), feierabendTeil(feierabendGrenze(), stempelDaten?.grenze_10h_um)].filter(Boolean);
const feierabendText = () => feierabendTeile().join(" · ");
const feierabendHtml = () => feierabendTeile().map(t => `<span class="am-stueck">${esc(festText(t))}</span>`).join(" · ");
const grenzeKachelHtml = (text, name = feierabendGrenze()) => `<span class="am-stueck">${esc(festText(name))}</span> <span class="am-stueck">${esc(festText(text.slice(name.length + 1)))}</span>`;
function feierabendKachel(datum) {
  const text = stempelDaten?.start_datum === datum ? feierabendTeil(feierabendGrenze(), stempelDaten.grenze_10h_um) : "";
  return text ? `<span id="hk-grenze">${grenzeKachelHtml(text)}</span>` : "";
}
function feierabendLaufend() {
  const ziel = $("#b-ziel"), text = feierabendText(), grenze = $("#hk-grenze"), grenzeText = feierabendTeil(feierabendGrenze(), stempelDaten?.grenze_10h_um);
  if (ziel && text && ziel.textContent !== festText(text)) ziel.innerHTML = feierabendHtml();
  if (grenze && grenzeText && grenze.textContent !== festText(grenzeText)) grenze.innerHTML = grenzeKachelHtml(grenzeText);
}
const FAB_PLUS = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>`;     // ohne Stempeluhr-Modul: „Heute eintragen“
const FAB_KOMMEN = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 5.2v13.6L19.5 12z" fill="currentColor" stroke="none"/></svg>`;
const FAB_GEHEN = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="6.2" y="6.2" width="11.6" height="11.6" rx="2.2" fill="currentColor" stroke="none"/></svg>`;
function plusTaste() {
  if (vorschauMeldet()) return;
  if (!modulAn("stempel")) return heuteEintragen();
  if (stempelDaten && stempelDaten.laeuft) return schnellGehen();
  return pauseHeute() ? weiterMachen() : schnellKommen();
}
function schnellKommen() {
  if (einOrt()) return kommenMit(einOrt());
  blatt(`<h3>Kommen</h3><p class="hinweis mitte">Beginn jetzt (${jetztZeit()} Uhr). Wo arbeitest du?</p>
    <div class="knoepfe gross"><button class="prim" id="k-ho">Homeoffice</button><button class="prim" id="k-dst">Büro</button></div>
    <div id="s-fehler"></div>
    <div class="knoepfe"><button id="k-mehr">Beginn ändern oder nachtragen</button></div>`);
  $("#k-ho").onclick = gesperrt(() => kommenMit("ho"));
  $("#k-dst").onclick = gesperrt(() => kommenMit("dst"));
  $("#k-mehr").onclick = () => stempelBlatt();
}
async function kommenMit(art, tipp = wanduhr()) {
  if (vorschauMeldet()) return;
  try {
    const r = await api("POST", "/stempel", {aktion: "start", art, beginn: erneutZeit(tipp) || jetztZeit()});
    stempelUebernehmen(r, false);
    const text = `Kommen um ${r.start_text} Uhr gebucht · ${art === "ho" ? "Homeoffice" : "Büro"}.`;
    rueckgaengigZeigen(r, text) || meldungOben(text);
  } catch (e) {
    if (!blattOffen()) await stempelBlatt();                          // ein offenes Blatt bleibt samt Eingaben; #s-fehler eines geschlossenen steht noch im Dokument
    formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER});
    if (e.ohneNetz) erneutAnbieten(art, tipp);
  }
}
function erneutZeit(tipp, jetzt = wanduhr()) {
  return tipp.toDateString() === jetzt.toDateString() && tipp <= jetzt ? uhrzeitVon(tipp) : "";
}
function erneutAnbieten(art, tipp) {
  const zeit = erneutZeit(tipp), box = $("#s-fehler");
  if (!zeit || !box) return;
  box.insertAdjacentHTML("beforeend", `<div class="knoepfe"><button type="button" class="prim" id="k-erneut">Mit ${zeit} erneut versuchen</button></div>`);
  $("#k-erneut").onclick = gesperrt(() => kommenMit(art, tipp));
}
async function schnellGehen() {
  if (vorschauMeldet()) return;
  if (stempelFrueher()) return stempelBlatt();
  try {
    const r = await api("POST", "/stempel", {aktion: "stop", art: stempelDaten.art, ende: jetztZeit(), pause: null, freigabe: false});
    stempelUebernehmen(r, true);
    const text = gehenText(r);
    rueckgaengigZeigen(r, text) || meldungOben(`${text} Ändern: oben auf „Heute“ tippen und den Tag öffnen.`);   // ohne Rückgängig: Hinweis, wie man es ändert
  } catch (e) { await stempelBlatt(); formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER}); }
}
const KURZBEFEHL_ORT = new Map([["kommen_ho", "ho"], ["kommen_dst", "dst"]]);
const KURZBEFEHL_AKTIONEN = ["gehen", "pause", "weiter"];
const STEMPEL_AUS = "Die Stempeluhr ist ausgeschaltet. Einschalten: ";
async function kurzbefehl(kennung) {
  if (!KURZBEFEHL_AKTIONEN.includes(kennung) && !KURZBEFEHL_ORT.has(kennung)) return;
  try { KONFIG = (await api("GET", "/konfig")).werte; } catch (e) { /* ohne Verbindung gelten die zuletzt geladenen Regeln */ }
  if (!modulAn("stempel")) return meldungOben(STEMPEL_AUS + weg("einstellungen", "module") + ".");
  if (blattWache && !(await eingabenVerwerfenFrage())) return;   // Buchen und Blatt der Stempeluhr ersetzen das offene Blatt: ungespeicherte Eingaben darin nie ungefragt verwerfen
  await stempelLaden();
  const laeuft = !!(stempelDaten && stempelDaten.laeuft), ort = KURZBEFEHL_ORT.get(kennung);
  if (kennung === "gehen") return laeuft ? schnellGehen() : stempelBlatt();
  if (kennung === "pause") return laeuft && !gehenNachtragen() ? pauseMachen() : stempelBlatt();
  if (kennung === "weiter") return pauseHeute() ? weiterMachen() : stempelBlatt();
  if (laeuft || (einOrt() && einOrt() !== ort)) return stempelBlatt();
  return kommenMit(ort);
}
const UHR_MELDUNG = "ho_uhr_meldung", UHR_MELDUNG_AN = "an", UHR_MELDUNG_AUS = "aus";
const uhrMeldungAn = () => speicher.l(UHR_MELDUNG, UHR_MELDUNG_AN) !== UHR_MELDUNG_AUS;
function widgetMelden(l) {
  const p = !l && pauseHeute() ? pauseGemerkt() : null, soll = l ? wandZeitpunkt(stempelDaten.soll_erreicht_um || "") : 0, zone = wanduhrAbweichung();
  try {
    window.ZeiterfassungHuelle?.uhrZone?.(zone !== null, zone ?? 0);   // vor uhrMelden: Meldung und Widget zeigen die Uhrzeit der Buchung wie die App (Reise)
    window.ZeiterfassungHuelle?.uhrMelden?.(l ? Math.round(Date.now() - stempelSekunden() * 1000) : 0, l ? stempelDaten.art : "",
      p ? wandZeitpunkt(p.datum + "T" + p.seit) || 0 : 0, soll || 0, uhrMeldungAn());
  } catch (e) { /* Hülle ohne Widget */ }
}
function widgetTagMelden(t) {
  const soll = tagAbwesend(t) ? -1 : t.soll_min ? t.arbeit_min : 0, ist = stempelDaten?.laeuft ? -1 : t.ist_min || 0;
  try { window.ZeiterfassungHuelle?.tagMelden?.(soll, ist); } catch (e) { /* Hülle ohne Widget */ }
}
const FREMDE_UHR_MERKER = "ho_fremde_uhr", FREMDES_GERAET = "einem anderen Gerät";
const fremdeUhrText = (seit, name) => "Uhr läuft seit " + seit + " (von " + (name || FREMDES_GERAET) + ")";   // Text für toast (textContent), kein HTML
function fremdeUhrMelden(d) { const f = d?.laeuft && d.fremd; if (!f || speicher.l(FREMDE_UHR_MERKER, "") === f.kennung) return; speicher.s(FREMDE_UHR_MERKER, f.kennung); toast(fremdeUhrText(d.start_text, f.name)); try { window.ZeiterfassungHuelle?.uhrFremdMelden?.(d.start_text, f.name || ""); } catch (e) { /* Hülle ohne Meldung */ } }
function stempelAnzeige() {
  const l = !!(stempelDaten && stempelDaten.laeuft), fab = $("#fab");
  widgetMelden(l);
  fremdeUhrMelden(stempelDaten);
  erinnerungMelden();
  if (fab) {
    fab.classList.toggle("laeuft", l); fab.innerHTML = !modulAn("stempel") ? FAB_PLUS : l ? FAB_GEHEN : FAB_KOMMEN;
    fab.setAttribute("aria-label", stempelTasteName());
  }
  gleitzeitLaufend();                                              // Kacheln des Live-Stands gleich mit der Uhr, nicht erst im nächsten Sekundentakt
  let b = $("#stempel-banner");
  if (!l && !pauseHeute()) { if (b) b.remove(); return; }
  if (!b) {
    b = document.createElement("div"); b.id = "stempel-banner";
    $("#huelle").insertBefore(b, $("#inhalt"));
  }
  if (!l) return pauseBand(b);
  delete b.dataset.pause;
  const ort = stempelDaten.art === "ho" ? "Homeoffice" : "Büro", korrektur = beginnKorrigierbar();
  b.innerHTML = `<button type="button" id="b-korrektur" aria-label="${esc(`Stempeluhr läuft: ${ort} seit ${stempelSeit()}. ${korrektur ? "Beginn korrigieren" : "Öffnen"}`)}"><i></i><span>${stempelOrt()} seit\u00a0${esc(stempelSeit())}</span><b id="b-uhr">${uhr(stempelSekunden())}</b></button>`
    + `<button type="button" id="b-gehen" aria-label="${esc(stempelKnopfName(stempelDaten))}"><u>${STEMPEL_GEHEN} ›</u></button>`
    + (feierabendText() ? `<small id="b-ziel">${feierabendHtml()}</small>` : "");
  $("#b-korrektur").onclick = korrektur ? beginnKorrigieren : stempelBlatt;
  $("#b-gehen").onclick = stempelBlatt;
}
const kommenOrt = d => ["ho", "dst"].includes(d?.letzter_ort) ? d.letzter_ort : "ho";
async function stempelBlatt() {
  if (vorschauMeldet()) return;
  const d = stempelDaten || {laeuft: false, heute: {}};
  const heuteText = `Heute schon: ${orteText(d.heute.ho, d.heute.dst)}`;
  const jetzt = jetztZeit();                                  // ein Wert für value und data-jetzt, sonst fallen sie über eine Minutengrenze auseinander
  if (!d.laeuft && pauseHeute()) return weiterBlatt();
  if (!d.laeuft) {
    blatt(`<h3>Stempeluhr</h3><p class="hinweis mitte">${heuteText}</p>
      ${artWahl("s-art", kommenOrt(d), "Wo arbeitest du?")}
      <label for="s-beginn">Beginn <small>(jetzt vorbelegt, lässt sich ändern)</small></label><input id="s-beginn" data-zeit="uhr" inputmode="numeric" placeholder="hh:mm, zum Beispiel 07:45" value="${esc(jetzt)}" data-jetzt="${esc(jetzt)}">
      <div id="s-fehler"></div>
      <div class="knoepfe"><button class="prim" id="s-start">${STEMPEL_KOMMEN}</button><button id="s-hand">Heute von Hand eintragen</button></div>
      <p class="hinweis">Ganzen Tag oder einen früheren Tag nachtragen: im Monat den Tag öffnen und „Kommen – Gehen – Pause“ nutzen. Dort kannst du Zeiten auch direkt eintippen.</p>`);
    artBinden("s-art"); blattWachen(eingabenVerwerfenFrage);   // Schließen, Esc, Tipp daneben und Zurück fragen nach der ersten Eingabe erst
    $("#s-hand").onclick = () => { blattZuOhneFrage(); heuteEintragen(); };
    $("#s-start").onclick = gesperrt(async () => {
      try {
        const r = await api("POST", "/stempel", {aktion: "start", art: artWert("s-art"), beginn: jetztOderFeld($("#s-beginn"))});
        stempelUebernehmen(r, false);
        rueckgaengigZeigen(r) || toast("Gestartet. Gute Arbeit!");
      } catch (e) { formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER}); }
    });
  } else {
    const vergessen = gehenNachtragen();
    blatt(`<h3>Stempeluhr läuft</h3><div class="uhr" id="s-uhr">${uhr(stempelSekunden())}</div>
      <p class="hinweis mitte">Kommen ${esc(stempelSeit())}\u00a0Uhr · ${d.art === "ho" ? "Homeoffice" : "Büro"}<br>${heuteText}${pflichtHinweisHtml("<br>")}</p>
      ${nachtragenHinweisHtml()}
      ${artWahl("s-art", d.art, "Wo hast du gearbeitet?")}
      <div class="reihe"><div><label for="s-ende">${vergessen ? "Ende <small>(Uhrzeit)</small>" : "Ende <small>(jetzt vorbelegt)</small>"}</label><input id="s-ende" data-zeit="uhr" inputmode="numeric" placeholder="hh:mm" value="${esc(vergessen ? "" : jetzt)}" data-jetzt="${esc(vergessen ? "" : jetzt)}"></div>
      <div><label for="s-pause">Pause von Hand <small>(leer: nur Pflichtpause)</small></label><input id="s-pause" data-zeit="dauer" inputmode="numeric" placeholder="hh:mm"></div></div>
      <div class="zeile"><span>${esc(freigabeText(d.start_datum))}</span><input type="checkbox" id="s-frei" aria-label="${esc(freigabeText(d.start_datum))}"></div>
      <div id="s-fehler"></div>
      <div class="knoepfe"><button class="prim" id="s-stop">${STEMPEL_GEHEN}</button>${vergessen ? "" : `<button id="s-pausieren">${STEMPEL_PAUSE}</button>`}${beginnKorrigierbar() ? `<button ${kl("beginnKorrigieren")}>Beginn korrigieren</button>` : ""}</div>
      <p class="hinweis">„Gehen“ zählt die Zeit zum Tag des Beginns dazu, „Pause“ ebenso; danach geht es mit „Weiter“ weiter. Die Pflichtpause (${pausenText()}, anteilig, unter ${esc(weg("einstellungen", "arbeitszeit"))} einstellbar) rechnet die App über den ganzen Tag, Lücken und Pausen von Hand zählen an. Zeit außerhalb der Regelarbeitszeit und über der Tagesgrenze ohne Freigabe verfällt als Kappzeit.</p>
      <button type="button" class="leise gef knopf-weg" id="s-weg">${STEMPEL_VERWERFEN}</button>`);
    artBinden("s-art"); blattWachen(eingabenVerwerfenFrage);   // Schließen, Esc, Tipp daneben und Zurück fragen nach der ersten Eingabe erst
    if ($("#s-pausieren")) $("#s-pausieren").onclick = gesperrt(() => pauseMachen({art: artWert("s-art"), ende: jetztOderFeld($("#s-ende")), freigabe: $("#s-frei").checked}));
    $("#s-stop").onclick = gesperrt(() => {
      const pause = pauseMinuten($("#s-pause").value);
      if (Number.isNaN(pause)) { formFehler($("#s-fehler"), PAUSE_UNLESBAR, {feld: $("#s-pause")}); return; }   // nie als 0 senden: das hieße „keine Pflichtpause“
      return gehenSenden({art: artWert("s-art"), ende: jetztOderFeld($("#s-ende")), pause, freigabe: $("#s-frei").checked});
    });
    $("#s-weg").onclick = gesperrt(async () => {
      if (!(await frage(STEMPEL_VERWERFEN_FRAGE, STEMPEL_VERWERFEN, true, null, FRAGE_ZURUECK))) return;
      $("#rueck").hidden = true;
      try { const r = await api("POST", "/stempel", {aktion: "verwerfen"}); stempelUebernehmen(r, false); if (!rueckgaengigZeigen(r)) { rueckSchliessen(true); toast(STEMPEL_VERWORFEN); } }
      catch (e) { $("#rueck").hidden = !rueckId; toastFehler(e.message); }
    });
  }
}
const gehenNachtragen = () => stempelFrueher() && (beginnKuenftig() || !KONFIG.stempel_mitternacht || stempelSekunden() > STEMPEL_VERGESSEN_S);
function nachtragenHinweisHtml() {
  if (!gehenNachtragen()) return "";
  const tag = esc(stempelTag());
  return `<p class="hinweis" role="status">${beginnKuenftig() ? `Der Beginn liegt am ${tag}, also in der Zukunft. Bitte den Beginn korrigieren.`
    : `<b>„Gehen“ vergessen?</b> Die Zeit läuft seit dem ${tag}. Trage ein, wann du aufgehört hast. Gebucht wird auf den ${tag}.`}</p>`;
}
async function gehenSenden(angaben) {
  try {
    const r = await api("POST", "/stempel", {aktion: "stop", ...angaben});
    stempelUebernehmen(r, true);
    const text = gehenText(r);
    rueckgaengigZeigen(r, text) || toast(text);
  } catch (e) { formFehler($("#s-fehler"), e.message, {zeitfelder: STEMPEL_ZEITFELDER}); }
}
const STEMPEL_NICHTS = "Nichts gebucht: Kommen und Gehen in derselben Minute.";   // wie routen_zeiten.NICHTS_GEBUCHT
const gehenText = (r, wort = STEMPEL_GEHEN) => r.leer ? STEMPEL_NICHTS : `${wort} um ${r.ende.slice(11, 16)} Uhr gebucht · ${zeitText(minuten(r.gebucht))} Std.${r.pause_min && wort === STEMPEL_GEHEN ? ` (Pause ${zeitText(r.pause_min)}).` : ""}`;

const beginnKorrigierbar = () => !!(stempelDaten && stempelDaten.laeuft) && (!stempelFrueher() || beginnKuenftig() || !!KONFIG.stempel_mitternacht);
function beginnKorrigieren() {
  if (!beginnKorrigierbar()) return stempelBlatt();
  blatt(`<h3>Beginn korrigieren</h3><p class="hinweis">Die Stempeluhr läuft seit ${esc(stempelSeit())} Uhr (${stempelDaten.art === "ho" ? "Homeoffice" : "Büro"}).</p>
    <label for="bk-beginn">Beginn <small>(Uhrzeit)</small></label><input id="bk-beginn" data-zeit="uhr" inputmode="numeric" placeholder="hh:mm" value="${esc(stempelDaten.start_text)}">
    <div id="s-fehler"></div>
    <div class="knoepfe"><button class="prim" id="bk-ok">Beginn speichern</button><button ${kl("blattZu")}>Abbrechen</button></div>`);
  blattWachen(eingabenVerwerfenFrage);
  $("#bk-ok").onclick = gesperrt(() => beginnSenden(zeitNorm($("#bk-beginn").value)));
}
async function beginnSenden(beginn) {
  try {
    const r = await api("POST", "/stempel", {aktion: "beginn", beginn});
    stempelUebernehmen(r, false);
    const text = `Beginn auf ${r.start_text} Uhr geändert.`;
    rueckgaengigZeigen(r, text) || toast(text);
  } catch (e) { formFehler($("#s-fehler"), e.message, {feld: $("#bk-beginn"), zeitfelder: STEMPEL_ZEITFELDER}); }
}

const GEHEN_SPAETER = "ho_gehen_spaeter";                          // Beginn der Uhr, zu der „Später“ gewählt wurde
const MODUL_GEHEN = "gehen_vergessen";                              // eigenes Modul seit 24.12.2026: aus heißt keine Frage, keine Erinnerung der Android-Hülle
const LETZTE_MINUTE = 23 * 60 + 59;
const GEHEN_UM = "Gehen um", GEHEN_FEHLT = "Bitte eintragen, wann du gegangen bist.";
let gehenGefragt = "";                                             // Beginn der Uhr, zu der seit dem Öffnen oder Zurückkehren schon gefragt wurde
const sitzung = {l(k) { try { return sessionStorage.getItem(EIGEN + k) || ""; } catch (e) { return ""; } }, s(k, v) { try { sessionStorage.setItem(EIGEN + k, v); } catch (e) {} }};
const gehenStufe = () => gehenGrenzeS() < STEMPEL_VERGESSEN_S && stempelSekunden() > STEMPEL_VERGESSEN_S ? 2 : 1;
const gehenSchluessel = () => stempelDaten.start + "#" + gehenStufe();
function gehenSpaeter() {
  sitzung.s(GEHEN_SPAETER, stempelDaten.start);
  blattZu();
  if (seitenName() === "start") zeigen(); else zutunZahlLaden();
}
function gehenVergessen() { return !!(stempelDaten && stempelDaten.laeuft) && !beginnKuenftig() && (stempelFrueher() || stempelSekunden() > gehenGrenzeS() || nachRegelzeit()); }
function regelzeitEnde() {
  const d = stempelDaten;
  if (!(d && d.laeuft) || stempelFrueher() || KONFIG.gehen_hinweis_regelzeit === false) return null;
  const regelzeit = kappRegeln(d.start_datum)[0];
  return regelzeit && minuten(d.start_text) < regelzeit[1] ? regelzeit[1] : null;
}
function nachRegelzeit() {
  const ende = regelzeitEnde();
  if (ende === null) return false;
  const i = stempelMinuten(), sprung = stempelDaten.sprung || [];
  return minuten(stempelDaten.start_text) + i + (sprung.length && i >= sprung[0] ? sprung[1] : 0) > ende;
}
function erinnerungMelden() {
  if (KONFIG.gehen_hinweis_regelzeit === undefined || !DEMO) return;
  const ende = modulAn("stempel") && modulAn(MODUL_GEHEN) && !DEMO?.aktiv ? regelzeitEnde() : null, [j, m, t] = ende === null ? [] : stempelDaten.start_datum.split("-");
  try { window.ZeiterfassungHuelle?.erinnerungMelden?.(ende === null ? 0 : wandZeitpunkt(new Date(Date.UTC(+j, m - 1, +t, 0, ende + 1)).toISOString().slice(0, 19))); } catch (e) { /* Hülle ohne Erinnerung */ }
}
function liveErreicht(live, ziel) {
  for (let j = 0; j < live.length; j++) {
    const [von, wert, steigung] = live[j], bis = j + 1 < live.length ? live[j + 1][0] : Infinity, i = von + Math.ceil((ziel - wert) / (steigung || 1));
    if (wert >= ziel) return von;
    if (steigung > 0 && i < bis) return i;
  }
  return live.length ? live[live.length - 1][0] : 0;
}
function gehenVorschlag(beginnMin, sollMin, bisMin, live = [], sprung = []) {
  if (!(sollMin > 0) || !live.length) return "";
  const i = liveErreicht(live, sollMin);
  return hhmm(Math.min(beginnMin + i + (sprung.length && i >= sprung[0] ? sprung[1] : 0), bisMin));
}
async function gehenSoll() {
  const t = stempelDaten.start_datum;
  try {
    const z = (await api("GET", `/monat/${+t.slice(0, 4)}/${+t.slice(5, 7)}`)).tage.find(x => x.datum === t);
    return z ? Math.max(0, z.soll_konto_min - z.ist_min) : 0;
  } catch (e) { return 0; }
}
async function gehenVergessenPruefen() {
  if (modulAn("stempel") && !(stempelDaten && stempelDaten.laeuft)) return pauseOffenPruefen();
  if (!modulAn("stempel") || !modulAn(MODUL_GEHEN) || !gehenVergessen() || $("#einrichtung") || hashTeile()[1] === "stempel") return;
  const start = stempelDaten.start, schluessel = gehenSchluessel();
  if (gehenGefragt === schluessel || sitzung.l(GEHEN_SPAETER) === start) return;
  try { if ((DEMO || await api("GET", "/demo")).aktiv) return; } catch (e) { return; }
  const soll = await gehenSoll();
  if (blattOffen() || !gehenVergessen() || stempelDaten.start !== start || gehenGefragt === schluessel) return;   // währenddessen geöffnet oder gebucht
  gehenGefragt = schluessel;
  gehenVergessenBlatt(soll);
}
let regelzeitPrueft = false;
async function regelzeitPruefen() {
  if (regelzeitPrueft || !(nachRegelzeit() || gehenVergessen()) || blattOffen()) return;
  regelzeitPrueft = true;
  try { await gehenVergessenPruefen(); } finally { regelzeitPrueft = false; }
}
async function stempelZurueck() {
  gehenGefragt = "";
  await stempelAuffrischen();
  await gehenVergessenPruefen();
}
async function stempelAuffrischen(wiederholt = false) {
  const nr = ++stempelStandNr;
  try {
    const daten = await api("GET", "/stempel");
    if (nr !== stempelStandNr) return;                    // inzwischen gebucht oder neuer abgerufen: die späte Antwort zeigte einen alten Stand
    stempelDaten = daten; stempelDaten.t0 = Date.now(); stempelAnzeige();
  } catch (e) { if (!wiederholt && nr === stempelStandNr) return stempelAuffrischen(true); /* sonst bleibt der alte Stand */ }
}
function gehenVergessenBuchen(art) {
  const feld = $("#gv-ende"), ende = zeitNorm(feld.value), v = feld.dataset || {};
  if (!ende) return formFehler($("#s-fehler"), GEHEN_FEHLT, {feld});
  return gehenSenden({art, ende, pause: null, freigabe: false, ...(v.vorschlag && v.vorschlag === ende ? {ende_min: +v.minuten} : {})});
}
function gehenAm(ende) {
  const d = new Date(stempelDaten.start_datum + "T12:00");
  if (KONFIG.stempel_mitternacht && stempelFrueher() && ende && minuten(ende) < minuten(stempelDaten.start_text)) d.setDate(d.getDate() + 1);
  return d.toLocaleDateString("de-DE", {day: "2-digit", month: "2-digit", year: "numeric"});
}
const nachRegelzeitHtml = () => nachRegelzeit() ? `<p class="hinweis" role="status">Nach ${hhmm(kappRegeln(stempelDaten.start_datum)[0][1])} Uhr (Ende der Regelarbeitszeit) zählt jede weitere Minute als Kappzeit.</p>` : "";
function gehenVergessenBlatt(sollMin) {
  const d = stempelDaten, h = wanduhr(), frueher = stempelFrueher();
  const bis = frueher ? LETZTE_MINUTE : h.getHours() * 60 + h.getMinutes();
  const vorschlag = gehenVorschlag(minuten(d.start_text), sollMin, bis, d.live || [], d.sprung || []);
  const am = ende => frueher ? ` <small id="gv-am">(am ${esc(gehenAm(ende))})</small>` : "";
  blatt(`<h3>Gehen vergessen?</h3>
    <p class="hinweis">Die Stempeluhr läuft seit ${esc(stempelTag())}, ${esc(d.start_text)} Uhr (${d.art === "ho" ? "Homeoffice" : "Büro"}). Wann hast du aufgehört?</p>${nachRegelzeitHtml()}
    <label for="gv-ende">${GEHEN_UM}${am(vorschlag)}</label><input id="gv-ende" data-zeit="uhr" inputmode="numeric" placeholder="hh:mm" value="${vorschlag}">
    <p class="hinweis">Die Pause zieht die App nach der Pausenregel ab (${pausenText()}). Gebucht wird auf den ${esc(stempelTag())}.</p>
    <div id="s-fehler"></div>
    <div class="knoepfe"><button class="prim" id="gv-buchen">Gehen buchen</button><button id="gv-mehr">Mehr</button><button class="leise" id="gv-spaeter">Später</button></div>`);
  blattWachen(eingabenVerwerfenFrage);                // eine getippte Uhrzeit verwirft Esc oder ein Tipp daneben nie ungefragt
  if (d.sprung && vorschlag) Object.assign($("#gv-ende").dataset, {vorschlag, minuten: liveErreicht(d.live, sollMin)});   // Durchlauf für gehenVergessenBuchen
  $("#gv-ende").onblur = e => {                       // das Datum folgt der Uhrzeit; der Name fürs Vorlesen kommt über label for mit
    if (frueher) $("#gv-am").textContent = `(am ${gehenAm(e.target.value)})`;
  };
  $("#gv-buchen").onclick = gesperrt(() => gehenVergessenBuchen(d.art));
  $("#gv-spaeter").onclick = gehenSpaeter;
  $("#gv-mehr").onclick = async () => {               // die getippte Uhrzeit wandert als Ende ins ausführliche Blatt
    const ende = $("#gv-ende").value;
    await stempelBlatt();
    if (ende && $("#s-ende")) $("#s-ende").value = ende;
  };
}
const KUERZEL = "ho_kuerzel", KUERZEL_AN = "an", KUERZEL_AUS = "aus";
const KUERZEL_UEBERSICHT = "uebersicht";
const KUERZEL_LINK_TITEL = "Tastenkürzel (?)";
const STEMPEL_TASTEN = {k: ["#s-start", "#w-ok"], g: ["#s-stop"], p: ["#s-pausieren", "#w-ok"]};
const KUERZEL_LISTE = [["K", "Kommen", true], ["G", "Gehen", true], ["P", "Pause oder Weiter", true], ["N", "Heute eintragen", false],
  ["T", "Zu heute springen", false], ["Esc", "Blatt schließen", false], ["Strg+Z", "Rückgängig, solange die Leiste zu sehen ist", false], ["?", "Diese Liste", false]];
const kuerzelAn = () => speicher.l(KUERZEL, KUERZEL_AN) !== KUERZEL_AUS;
function kuerzelAktion(e, an) {
  if (!an || e.repeat || e.ctrlKey || e.altKey || e.metaKey) return "";
  if (e.key === "?") return KUERZEL_UEBERSICHT;
  const taste = (e.key || "").toLowerCase();                                  // ohne key (z. B. keydown beim Autofill des Browsers): kein Kürzel
  return !e.shiftKey && STEMPEL_TASTEN[taste] ? taste : "";
}
function kuerzelTaste(e) {
  const a = kuerzelAktion(e, kuerzelAn());
  if (!a || $("#einrichtung") || (a !== KUERZEL_UEBERSICHT && !modulAn("stempel"))) return false;
  e.preventDefault();
  if (a === KUERZEL_UEBERSICHT) kuerzelUebersicht(); else stempelKuerzel(a);
  return true;
}
async function stempelKuerzel(taste) {
  await stempelBlatt();
  const knopf = STEMPEL_TASTEN[taste].map(s => $(`#blatt.auf ${s}`)).find(Boolean);
  if (knopf) knopf.focus();
}
function kuerzelLinkSetzen() {
  const knopf = $(".fuss-kuerzel button");
  if (!knopf) return;
  if (kuerzelAn()) { knopf.title = KUERZEL_LINK_TITEL; knopf.setAttribute("aria-keyshortcuts", "?"); }
  else { knopf.removeAttribute("title"); knopf.removeAttribute("aria-keyshortcuts"); }
}
function kuerzelUebersicht() {
  const zeilen = KUERZEL_LISTE.filter(([, , stempel]) => !stempel || modulAn("stempel")).map(([t, was]) => `<div class="zeile"><span>${was}</span><b>${t}</b></div>`).join("");
  blatt(`<h3>Tastenkürzel</h3>${zeilen}
    <p class="hinweis">Gilt, solange kein Eingabefeld und kein Blatt offen ist. Abschalten: ${esc(weg("einstellungen", "aussehen"))}.</p>
    <div class="knoepfe"><button class="prim" id="ku-zu" ${kl("blattZu")}>Schließen</button></div>`);
}
function jetztZeit() { return uhrzeitVon(wanduhr()); }
function jetztOderFeld(feld) {
  return feld.dataset.jetzt && feld.value === feld.dataset.jetzt ? jetztZeit() : zeitNorm(feld.value);
}
const PAUSE_UNLESBAR = "Pause von Hand: bitte als hh:mm eintragen (zum Beispiel 00:30) oder leer lassen.";
function pauseMinuten(text) {
  const s = String(text || "").trim();
  if (!s) return null;
  const norm = dauerNorm(s);
  return /^\d{1,2}:[0-5]\d$/.test(norm) ? minuten(norm) : NaN;
}
const uhrzeitVon = d => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

// ---- bausteine/bereiche.js ----
"use strict";
const BEREICHE = [["start", "Live-Stand", [["start", "Live-Stand"]]],
  ["zeit", "Zeit", [["tag", "Tag"], ["woche", "Woche"], ["monat", "Monat"], ["suche", "Suche"]]],
  ["homeoffice", "Homeoffice", [["horest", "Spielraum"], ["jahr", "Jahr"]]],
  ["abwesenheit", "Abwesenheit", [["urlaub", "Urlaub"], ["krank", "Krank"], ["sondertage", "Sondertage"]]],
  ["auswertung", "Auswertung", [["monatsnachweis", "Monatsnachweis"], ["export", "Export"], ["steuer", "Steuer"]]],
  ["daten", "Daten", [["sicherung", "Sicherung"], ["sync", "Synchronisieren"]]],
  ["einstellungen", "Einstellungen", [["einstellungen", "Einstellungen"]]],
  ["hilfe", "Hilfe", [["hilfe", "Hilfe"]]]];
const BEREICH_START = {zeit: "woche"};
const BEREICH_KURZ = {homeoffice: "HO", abwesenheit: "Abwesend"};
const BEREICH_SYM = {start: "start", zeit: "woche", homeoffice: "horest", abwesenheit: "urlaub", auswertung: "export", daten: "sicherung", einstellungen: "einstellungen", hilfe: "hilfe"};
const UNTERSEITEN = {einstellungen: [["arbeitszeit", "Arbeitszeit und Regeln"], ["person", "Person und Startwerte"], ["aussehen", "Aussehen"], ["module", "Module und Profile"], ["geraete", "Geräte und Anmeldung"], ["ueber", "Über die App"]]};
const ALTE_ADRESSEN = {planung: "urlaub/planung", darstellung: "einstellungen/aussehen", abgleich: "sync", mehr: "start", admin: "einstellungen/geraete"};
const REITER_ZULETZT = {};
const ADRESSE_START = "#/start";
const NAME_OHNE_HOMEOFFICE = "Jahr";                                   // Festlegung A4: ohne Homeoffice gibt es weder Quote noch Spielraum
const MENUE_WEG = "Menü";                                             // Kopf-Knopf #menue am Handy, Anfang eines Wegs zu Bereichen außerhalb der Leiste
const WEG_TRENNER = " → ";

function bereichVon(seite) {
  return BEREICHE.find(([, , reiter]) => reiter.some(([s]) => s === seite)) || BEREICHE[0];
}
const bereichEintrag = b => BEREICHE.find(([k]) => k === b) || BEREICHE[0];
const seiteWeg = s => !Object.hasOwn(SEITEN, s) || navWeg(s);
const reiterSichtbar = b => bereichEintrag(b)[2].filter(([s]) => !seiteWeg(s));
const bereichWeg = b => !reiterSichtbar(b).length;
function bereichZiel(b) {
  const sichtbar = reiterSichtbar(b).map(([s]) => s);
  const ziel = [REITER_ZULETZT[b], BEREICH_START[b]].find(s => sichtbar.includes(s)) || sichtbar[0];
  return ziel ? seitenAdresse(ziel) : ADRESSE_START;
}
const seitenAdresse = s => ZEIT_SEITEN.includes(s) ? zeitAdresse(s, zeitDatum) : "#/" + s;
function bereichName(b) {
  return b === "homeoffice" && hoModus() === "kein" ? NAME_OHNE_HOMEOFFICE : bereichEintrag(b)[1];
}
const bereichKurz = b => bereichName(b) === bereichEintrag(b)[1] ? BEREICH_KURZ[b] || "" : "";
const menueBereiche = () => BEREICHE.map(([b]) => b).filter(b => !HANDY_NAV.includes(b) && !bereichWeg(b));
const zurueckDa = s => !HANDY_NAV.includes(bereichVon(s)[0]);
const elternSeite = (seite, unter) => unterseiteName(seite, unter) ? seite : "";
const ZURUECK_NAME = "Zurück";
const zurueckName = eltern => eltern ? `${ZURUECK_NAME} zu ${bereichVon(eltern)[2].find(([s]) => s === eltern)[1]}` : ZURUECK_NAME;
const unterseiteName = (seite, unter) => ((Object.hasOwn(UNTERSEITEN, seite) ? UNTERSEITEN[seite] : []).find(([u]) => u === unter) || [])[1] || "";
function weg(seite, unterseite = "") {
  const [b, , reiter] = bereichVon(seite), teile = [bereichName(b)];
  if (reiter.filter(([s]) => !navWeg(s)).length > 1) teile.push(reiter.find(([s]) => s === seite)[1]);   // wie fensterTitel: nur bei mehreren sichtbaren Reitern
  if (unterseiteName(seite, unterseite)) teile.push(unterseiteName(seite, unterseite));
  if (document.body.dataset.design === "handy" && !HANDY_NAV.includes(b)) teile.unshift(MENUE_WEG);
  return teile.join(WEG_TRENNER);
}
function wegLink(von, ziel) {
  const [b, , reiter] = bereichVon(ziel), gleich = bereichVon(von)[0] === b;
  return `${gleich ? "im Reiter" : "unter"} <a href="#/${ziel}">${esc(gleich && reiter.find(([s]) => s === ziel)?.[1] || weg(ziel))}</a>`;
}
const kopfTitel = (seite, unter) => unterseiteName(seite, unter) || bereichName(bereichVon(seite)[0]);
function fensterTitel(seite) {
  const [b, , reiter] = bereichVon(seite);
  return unterseiteName(seite, hashTeile()[1]) || (reiterSichtbar(b).length > 1 ? reiter.find(([s]) => s === seite)[1] : bereichName(b));
}
const navLink = b => `<a href="#/${b}" data-t="${b}">${sym(BEREICH_SYM[b])}<span class="nav-lang"></span><span class="nav-kurz" aria-hidden="true"></span></a>`;
function navBeschriften(a) {
  const b = a.dataset.t, kurz = bereichKurz(b);
  a.querySelector(".nav-lang").textContent = bereichName(b);
  a.querySelector(".nav-kurz").textContent = kurz;
  if (kurz) a.setAttribute("aria-label", bereichName(b));
  else if (b !== "start") a.removeAttribute("aria-label");
}
function navPasst() {
  const nav = document.getElementById("nav");
  if (!nav) return;
  nav.classList.remove("nur-symbole");
  nav.classList.toggle("nur-symbole", nav.scrollWidth > nav.clientWidth + 1);
  nav.querySelectorAll("a[data-t]").forEach(a => { navBeschriften(a); navVorlesername(a); });
}
function navVorlesername(a) {
  if (a.closest("#nav")?.classList.contains("nur-symbole") && !a.hasAttribute("aria-label")) a.setAttribute("aria-label", bereichName(a.dataset.t));
}

function neueAdresse([schluessel, ...rest]) {
  if (Object.hasOwn(ALTE_ADRESSEN, schluessel)) return "#/" + [ALTE_ADRESSEN[schluessel], ...rest].join("/");
  if (BEREICHE.some(([b, , reiter]) => b === schluessel && !reiter.some(([s]) => s === schluessel))) return bereichZiel(schluessel);
  if (Object.hasOwn(UNTERSEITEN, schluessel) && rest.length && !unterseiteName(schluessel, rest[0])) return "#/" + schluessel;
  return "";
}
function ueberschriftZeigen(h) {
  if (!h) return;
  h.tabIndex = -1; h.scrollIntoView({block: "start"}); ueberschriftFokus(h, {preventScroll: true});
}
function adresseUmstellen() {
  const ziel = neueAdresse(hashTeile());
  if (ziel) history.replaceState(history.state, "", ziel);
}

const ZUTUN_STUFEN = {rot: "Dringend", gelb: "Bald erledigen", info: "Hinweis"};
const zutunGemerkt = (schluessel, leer) => { try { return JSON.parse(speicher.l(schluessel, "")) || leer; } catch (e) { return leer; } };
const zutunAn = () => modulAn("zutun") && !uebersichtLesen().aus.includes("zutun");
function zutunLaden() {
  if (!zutunAn()) return Promise.resolve(null);
  const sicherung = PLATTFORM === "browser" ? "?letzte_sicherung=" + encodeURIComponent(speicher.l("ho_gesichert", "")) : "";
  return zutunMerkerUebernehmen().then(() => api("GET", "/zutun" + sicherung)).catch(() => null);
}
const ZUTUN_KENNUNG = /^[a-z0-9-]{1,60}$/;
async function zutunMerkerUebernehmen() {
  const spaeter = Object.entries(zutunGemerkt("ho_zutun_spaeter", {})).filter(([, bis]) => Date.parse(bis) > Date.now()).map(([id, bis]) => ({id, art: "spaeter", bis: datumZuIso(new Date(bis))}));
  const aus = [].concat(zutunGemerkt("ho_zutun_aus", [])).map(id => ({id, art: "aus"}));
  const alle = [...spaeter, ...aus].filter(m => typeof m.id === "string" && ZUTUN_KENNUNG.test(m.id));
  if (!alle.length) return;
  try {
    if ((DEMO || await api("GET", "/demo")).aktiv) return;
    for (const m of alle) await api("POST", "/zutun/ausblenden", m);
  } catch (e) { return; }
  speicher.s("ho_zutun_spaeter", ""); speicher.s("ho_zutun_aus", "");
}
const zutunSichtbar = antwort => (antwort?.eintraege || []).filter(e => e && ZUTUN_STUFEN[e.stufe] && typeof e.id === "string" && !e.ausgeblendet);
function zutunZahl(antwort) { zutunZahlSetzen(zutunSichtbar(antwort).length); }
const ZUTUN_AMPEL = {"quote-monat": "monat", "quote-grenze": "jahr"};
function zutunOhneAmpel(antwort, ampeln) {
  if (!antwort) return antwort;
  return {...antwort, eintraege: (antwort.eintraege || []).filter(e => !ampeln.includes(ZUTUN_AMPEL[e?.id]))};
}
const ampelnWarnend = (qa, aus) => ["monat", "jahr"].filter(art => ["gelb", "rot"].includes(quoteAmpelWahl(qa, art)?.stufe) && !aus.includes("quotekarte_" + art));
const einrichtungOffen = () => api("GET", "/einrichtung").then(e => !!e?.zeigen, () => false);
async function zutunZahlLaden() {
  const zt = await zutunLaden();
  if (!zt || await einrichtungOffen()) { zutunZahlSetzen(0); return; }
  const qa = zt.eintraege?.some(e => ZUTUN_AMPEL[e?.id]) ? await quoteAmpelLaden(heute.getFullYear(), heute.getMonth() + 1) : null;
  zutunZahl(zutunOhneAmpel(zt, ampelnWarnend(qa, uebersichtLesen().aus)));
}
function zutunZahlSetzen(n) { zahlAmSymbol(zutunAn() ? n : 0); }
function zahlAmSymbol(n) {
  const zahl = Number(n) > 0 ? Number(n) : 0;
  document.querySelectorAll("#nav a[data-t=start], #seitennav a[data-t=start]").forEach(a => {
    a.querySelector(".zahl")?.remove();
    if (!zahl) { a.removeAttribute("aria-label"); navVorlesername(a); return; }
    a.insertAdjacentHTML("beforeend", `<span class="zahl" aria-hidden="true">${zahl}</span>`);
    a.setAttribute("aria-label", `${bereichName("start")}, ${zahl} ${zahl === 1 ? "Hinweis" : "Hinweise"}`);
  });
}

const UEBERSICHT_SPEICHER = "ho_uebersicht";
const UEBERSICHT_KACHELN = [
  {id: "tag", name: "Heute", da: () => true},
  {id: "woche", name: "Diese Woche", da: () => modulAn("woche")},
  {id: "gleitzeit", name: "Gleitzeit", da: () => modulAn("gleitzeit")},
  {id: "zutun", name: "Zu tun", da: () => modulAn("zutun")},
  {id: "jahreswechsel", name: "Jahreswechsel (im Januar)", da: () => true},
  {id: "quotekarte_monat", name: "Quote Monat", da: () => !einOrt()},
  {id: "quotekarte_jahr", name: "Quote Jahr", da: () => !einOrt()},
  {id: "urlaub", name: "Urlaub", da: () => modulAn("urlaub")},
  {id: "krank", name: "Krank", da: () => modulAn("krank")},
  {id: "freizeit", name: "Freizeitkonto", da: () => modulAn("freizeit")},
];
const UEBERSICHT_VOR = {tag: "woche"};
const UEBERSICHT_ALT = {quote: ["quote_monat", "quote_jahr"]};
const UEBERSICHT_TEILE = {quotekarte_monat: {ampel: "quote_monat", ring: "monat"}, quotekarte_jahr: {ampel: "quote_jahr", ring: "jahr"}};
function uebersichtLesen() {
  let w = null;
  try { w = JSON.parse(speicher.l(UEBERSICHT_SPEICHER, "")); } catch (e) {}
  const ids = UEBERSICHT_KACHELN.map(k => k.id);
  const bekannt = x => [...new Set(x.filter(id => ids.includes(id)))];
  const alt = x => Array.isArray(x) ? x.flatMap(id => Object.hasOwn(UEBERSICHT_ALT, id) ? UEBERSICHT_ALT[id] : [id]) : [];
  const karte = id => Object.keys(UEBERSICHT_TEILE).find(k => Object.values(UEBERSICHT_TEILE[k]).includes(id)) || id;
  const folge = bekannt(alt(w?.folge).map(karte));
  for (const [neu, vor] of Object.entries(UEBERSICHT_VOR)) if (!folge.includes(neu) && folge.includes(vor)) folge.splice(folge.indexOf(vor), 0, neu);
  const aus = alt(w?.aus), teilAus = (id, gab) => aus.includes(id) || !gab;
  const ganzAus = Object.keys(UEBERSICHT_TEILE).filter(k => {
    const {ampel, ring} = UEBERSICHT_TEILE[k];
    return (aus.includes(ampel) || aus.includes(ring)) && teilAus(ampel, mitGrenze()) && teilAus(ring, !einOrt());
  });
  return {folge: [...new Set([...folge, ...ids])], aus: bekannt([...aus, ...ganzAus])};
}
function uebersichtListe() {
  return uebersichtLesen().folge.map(id => UEBERSICHT_KACHELN.find(k => k.id === id)).filter(k => k.da());
}
function uebersichtSchieben(id, schritt) {
  const stand = uebersichtLesen(), da = uebersichtListe().map(k => k.id);
  const i = da.indexOf(id), j = i + schritt;
  if (i < 0 || j < 0 || j >= da.length) return false;
  const a = stand.folge.indexOf(id), b = stand.folge.indexOf(da[j]);
  [stand.folge[a], stand.folge[b]] = [stand.folge[b], stand.folge[a]];
  speicher.s(UEBERSICHT_SPEICHER, JSON.stringify(stand));
  return true;
}
function uebersichtFolgeSetzen(ids) {
  const stand = uebersichtLesen(), da = uebersichtListe().map(k => k.id);
  if (ids.length !== da.length || !da.every(id => ids.includes(id))) return false;
  da.map(id => stand.folge.indexOf(id)).sort((x, y) => x - y).forEach((platz, i) => { stand.folge[platz] = ids[i]; });
  speicher.s(UEBERSICHT_SPEICHER, JSON.stringify(stand));
  return true;
}
// ---- bausteine/blatt.js ----
"use strict";
let blattVon = null;
const BLATT_AUSLOESER = "button, a[href], summary, [role=button]";
let blattGeklickt = null;
function blattKlickMerken(e) { blattGeklickt = e.target?.closest?.(BLATT_AUSLOESER) || null; }
function blattFokusGewechselt() { blattGeklickt = null; }
const blattAusloeser = () => blattGeklickt?.isConnected ? blattGeklickt : document.activeElement;
const BLATT_FREI = ["blatt", "toast", "rueck"];
const TAFEL_FEHLER = "fehler";
function blattSperre(offen) { if (document.querySelector("#start." + TAFEL_FEHLER)) return; for (const k of document.body.children) if (!BLATT_FREI.includes(k.id)) k.inert = offen; }
const BLATT_X_NAME = "Schließen";
const BLATT_X_SVG = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
function blattVorlage(inh) {
  const titel = inh.querySelector(":scope>h3"), fuss = inh.lastElementChild;
  if (titel) {
    const kopf = document.createElement("div");
    kopf.className = "blatt-kopf";
    titel.before(kopf);
    kopf.append(titel);
    if (kopf.nextElementSibling?.classList.contains("blatt-unter")) kopf.append(kopf.nextElementSibling);
    kopf.append(...inh.querySelectorAll(":scope>.blatt-kopf-knopf"));   // Knöpfe neben dem Titel (‹ › im Tag-Blatt) kleben mit ihm oben
    if (!inh.querySelector(":scope>.frage-knoepfe")) {
      const x = document.createElement("button");
      x.type = "button"; x.className = "blatt-x"; x.setAttribute("aria-label", BLATT_X_NAME); x.innerHTML = BLATT_X_SVG; x.onclick = () => blattZu();
      kopf.append(x);
    }
  }
  if (fuss?.classList.contains("knoepfe")) fuss.classList.add("blatt-fuss");
  if (fuss?.querySelector(".prim") && !fuss.classList.contains("frage-knoepfe")) (inh.querySelector(":scope>.blatt-kopf") || inh.firstChild)?.after(blattStandBereich());   // schon da, damit Screenreader den späteren Text ansagen; nicht in einer Rückfrage
}
const BLATT_STAND_TEXT = "<b>Neuer Stand</b> · Ein anderes Gerät hat etwas geändert. Beim Speichern fragt die App nach.";
let blattStandGemeldet = false;
function blattStandBereich() {
  const p = document.createElement("p"); p.className = "blatt-stand"; p.setAttribute("role", "status");
  if (blattStandGemeldet) p.innerHTML = BLATT_STAND_TEXT;
  return p;
}
let verlauf = {adresse: location.href, blatt: false, tiefe: 0};
function verlaufMerken() { verlauf = {adresse: location.href, blatt: !!history.state?.blatt, tiefe: history.state?.tiefe || 0}; }
function seiteImVerlauf() {
  if (!history.state) history.replaceState({tiefe: seiteStand.tiefe + 1}, "");   // nicht verlauf: Chrome meldet auch hier popstate, da steht schon der neue Eintrag ohne Tiefe
  verlaufMerken();
}
let seiteStand = {adresse: location.href, tiefe: history.state?.tiefe || 0};
let seiteZurueck = null;                                   // wartet auf das hashchange des eigenen Schritts zurück (zeichnet nichts)
const SEITE_ZURUECK_WARTE_MS = 1000;                        // der Browser meldet den Schritt zurück zügig; danach geht es auch ohne Meldung weiter
function seiteZurueckGehen() {
  const neu = history.state?.tiefe, schritt = neu === undefined ? -1 : seiteStand.tiefe - neu;
  return new Promise(fertig => {
    if (!schritt) { history.replaceState(history.state, "", seiteStand.adresse); return fertig(); }
    const frist = setTimeout(() => { seiteZurueck = null; fertig(); }, SEITE_ZURUECK_WARTE_MS);
    seiteZurueck = () => { clearTimeout(frist); fertig(); };
    history.go(schritt);
  });
}
async function seiteVerlassenFragen() {
  const ziel = location.hash, fokus = document.activeElement;
  await seiteZurueckGehen();
  if (!(await eingabenVerwerfenFrage())) { if (fokus?.isConnected) fokus.focus({preventScroll: true}); return; }
  delete $("#inhalt").dataset.geaendert;
  location.hash = ziel;
}
async function blattBehalten() {
  await seiteZurueckGehen();
  blattZu(); if (blattOffen()) blattEintrag();
}
function seiteGewechselt() {
  if (seiteZurueck) { const r = seiteZurueck; seiteZurueck = null; r(); return; }
  if (blattOffen() && (blattWache || blattZuRueck) && history.state?.tiefe < seiteStand.tiefe) { blattBehalten(); return; }
  if (eingabeAbweichend()) { seiteVerlassenFragen(); return; }
  if (blattZuRueck) { const r = blattZuRueck; blattZuRueck = null; r(); }
  blattZuOhneFrage(); seiteImVerlauf(); seiteStand = {adresse: location.href, tiefe: history.state?.tiefe || 0}; zeigen();
}
function blattEintrag() { history.pushState({blatt: true, tiefe: verlauf.tiefe}, ""); verlaufMerken(); }
const blattOffen = () => $("#blatt").classList.contains("auf");
function blattVerlauf() {
  const vorher = verlauf;
  verlaufMerken();
  if (location.href !== vorher.adresse) return;
  if (blattOffen()) { blattZu(); if (blattOffen()) blattEintrag(); }
  else if (vorher.blatt) history.back();
}
const ENTER_FELD = ":is(#blatt, #tag-daneben) input:not([type=checkbox])", STRG_ENTER_FELD = ":is(#blatt, #tag-daneben) :is(input, select, textarea)";
const ENTER_ZIELE = "input:not([type=checkbox]):not([type=hidden])";
function naechstesFeld(wurzel, feld) {
  const felder = [...wurzel.querySelectorAll(ENTER_ZIELE)].filter(f => f === feld || (!f.disabled && !f.readOnly && f.getClientRects().length));
  return felder[felder.indexOf(feld) + 1] || null;
}
function enterImBlatt(e) {
  const feld = document.activeElement, strg = e.ctrlKey || e.metaKey;
  if (e.key !== "Enter" || e.repeat || !feld?.matches(strg ? STRG_ENTER_FELD : ENTER_FELD)) return false;
  const wurzel = feld.closest("#blatt.auf, #tag-daneben"), prim = wurzel?.querySelector(".knoepfe button.prim");
  if (!prim) return false;
  e.preventDefault();
  const weiter = !strg && wurzel.querySelector("#e-ok") && naechstesFeld(wurzel, feld);
  if (weiter) weiter.focus(); else { feld.blur(); prim.click(); }
  return true;
}
const blattRandBeobachter = new ResizeObserver(() => {
  const inh = $("#blatt-inh"), mass = e => e ? e.offsetHeight + "px" : "";
  inh.style.setProperty("--blatt-fuss-hoehe", mass(inh.querySelector(".blatt-fuss")));
  inh.style.setProperty("--blatt-kopf-hoehe", mass(inh.querySelector(".blatt-kopf")));
});
function blattRandMerken() {
  blattRandBeobachter.disconnect();
  ["--blatt-fuss-hoehe", "--blatt-kopf-hoehe"].forEach(n => $("#blatt-inh").style.removeProperty(n));   // ohne Kopf oder Fuß gilt wieder die Schätzung im CSS
  $("#blatt-inh").querySelectorAll(".blatt-kopf, .blatt-fuss").forEach(e => blattRandBeobachter.observe(e));
}
function blatt(html) {
  rueckfrageBeenden();
  const inh = $("#blatt-inh"), warOffen = $("#blatt").classList.contains("auf");
  if (!warOffen) blattVon = blattAusloeser();
  inh.innerHTML = html; blattVorlage(inh); beschriften(inh);
  blattWache = null; inh.oninput = null;                    // neuer Inhalt: wer Eingaben schützt, meldet sich danach mit blattWachen an
  inh.setAttribute("aria-label", inh.querySelector("h3")?.textContent || "Eingabe");
  $("#blatt").classList.add("auf"); blattSperre(true); blattRandMerken();
  if (!warOffen && !verlauf.blatt) blattEintrag();          // ein per Knopf geschlossenes Blatt hinterlässt seinen Eintrag: wieder benutzen
  if (!inh.contains(document.activeElement)) inh.focus({preventScroll: true});
}
let blattWache = null;
function blattWachen(fragen) { $("#blatt-inh").oninput = () => { if (!blattZuRueck) blattWache = fragen; }; }
function blattZuOhneFrage() { blattWache = null; blattZu(); }
let blattZuRueck = null;
const FRAGE_NEIN = "Abbrechen";
const FRAGE_ZURUECK = "Zurück";   // sicherer Knopf einer Rückfrage aus einem Blatt mit Eingaben: „Abbrechen“ läse sich wie „Bearbeiten abbrechen“
const FRAGE_SPERRE_MS = 350;
function frage(text, ja, gefahr = false, haken = null, nein = FRAGE_NEIN, blattBleibt = false) {
  rueckfrageBeenden();                                      // vor dem Merken: sonst käme bei nein die alte Rückfrage statt des Blatts darunter zurück
  return new Promise(ok => {
    const inh = $("#blatt-inh"), vorher = $("#blatt").classList.contains("auf") ? {knoten: [...inh.childNodes], name: inh.getAttribute("aria-label"), fokus: document.activeElement, wache: blattWache, eingabe: inh.oninput} : null;
    const [titel, ...rest] = text.split("\n\n");
    blatt(`<h3>${esc(titel)}</h3>${rest.map((x, i) => `<p class="frage-text" id="frage-text-${i}">${esc(x).replace(/\n/g, "<br>")}</p>`).join("")}${haken ? `<label class="frage-haken"><input type="checkbox" id="frage-haken">${esc(haken.text)}</label>` : ""}
      <div class="knoepfe frage-knoepfe"><button type="button" class="${gefahr ? "gef" : "prim"}" id="frage-ja">${esc(ja)}</button><button type="button" id="frage-nein">${esc(nein)}</button></div>`);
    inh.setAttribute("role", "alertdialog");
    if (rest.length) inh.setAttribute("aria-describedby", rest.map((x, i) => "frage-text-" + i).join(" "));   // mit dem Titel liest der Screenreader auch die Folgen vor
    const ende = antwort => {
      blattZuRueck = null; inh.setAttribute("role", "dialog"); inh.removeAttribute("aria-describedby");
      const zurueck = !!vorher && (!antwort || blattBleibt);
      if (zurueck) {
        inh.replaceChildren(...vorher.knoten); inh.setAttribute("aria-label", vorher.name || "Eingabe"); blattWache = vorher.wache; inh.oninput = vorher.eingabe;
        blattRandMerken();                                               // der Beobachter hing an Kopf und Fuß der Rückfrage
        if (blattStandGemeldet) blattStandHinweis();                      // „Neuer Stand“ kam, während die Rückfrage offen war (grundlage.js)
        if (vorher.fokus?.isConnected) vorher.fokus.focus({preventScroll: true});
      }
      ok(antwort);
      return zurueck;                                                     // true: das Blatt bleibt offen
    };
    blattZuRueck = () => ende(false);
    const frei = Date.now() + (gefahr ? FRAGE_SPERRE_MS : 0);
    $("#frage-ja").onclick = e => { if (e?.detail && Date.now() < frei) return; if (haken && $("#frage-haken").checked) haken.merken(); if (!ende(true)) blattZu(); };
    $("#frage-nein").onclick = () => blattZu();
    $("#frage-nein").focus({preventScroll: true});
  });
}
function rueckfrageBeenden() { const r = blattZuRueck; blattZuRueck = null; return !!r && r(); }
function blattZu() {
  if (!$("#blatt").classList.contains("auf")) return;
  if (rueckfrageBeenden()) return;
  if (blattWache) { blattWache(); return; }                // die Rückfrage schließt bei ja selbst (blattZu ohne Wache), bei nein kommt die Wache zurück
  $("#blatt").classList.remove("auf"); blattSperre(false); blattStandGemeldet = false;
  if (blattVon?.isConnected) blattVon.focus({preventScroll: true});
  blattVon = blattGeklickt = null;                         // ein Tipp im Blatt gilt nie als Auslöser des nächsten
  rueckNachBlatt();
}
function hilfeOeffnen(ziel, name) {
  history.replaceState({...history.state, y: Math.round(scrollY)}, "");
  history.pushState({tiefe: verlauf.tiefe + 1, hilfeVon: name}, "", ziel);
  dispatchEvent(new HashChangeEvent("hashchange"));         // pushState meldet keinen Seitenwechsel, anlauf.js zeichnet auf hashchange
}
const hilfeRueckName = () => history.state?.hilfeVon || "";
const hilfeZurueck = () => history.back();
function scrollGemerkt() {
  const {y, ...rest} = history.state || {};
  if (typeof y !== "number") return null;
  history.replaceState(rest, "");
  verlaufMerken();
  return y;
}

const HILFE_ZU_SEITE = {start: "uebersicht_karten", tag: "tag_blatt", woche: "buchen", monat: "monat_raster", suche: "suche_tage", horest: "spielraum", jahr: "jahresrueckblick", urlaub: "urlaub", krank: "krank", sondertage: "sondertage", monatsnachweis: "monatsnachweis", export: "exporte", steuer: "uebersicht", sicherung: "sicherung", sync: "sync", einstellungen: "gueltigkeit", "einstellungen/arbeitszeit": "abschnitte", "einstellungen/person": "startwerte", "einstellungen/aussehen": "aussehen", "einstellungen/module": "module", "einstellungen/geraete": "sync", "einstellungen/ueber": "update"};
const HILFE_ERSATZ = {steuer: ["quote"], horest: ["quote"], jahr: ["quote"], woche: ["tag_blatt"], "einstellungen/geraete": ["personen", "umzug"], "einstellungen/ueber": ["fehlerprotokoll"]};
const HILFE_GRUND = "aufbau";                                        // letzter Ersatz: wie die App aufgebaut ist (immer sichtbar)
function hilfeZiel(seite, unter = "") {
  const schluessel = unterseiteName(seite, unter) ? seite + "/" + unter : seite;
  return [HILFE_ZU_SEITE[schluessel] || HILFE_ZU_SEITE[seite], ...(HILFE_ERSATZ[schluessel] || [])].find(s => s && hilfeSichtbar(s)) || HILFE_GRUND;
}
function hilfeKnopfSetzen(seite) {
  const k = $("#titel-hilfe");
  k.hidden = seiteWeg("hilfe");
  k.classList.toggle("leer-platz", seite === "hilfe");
  k.setAttribute("aria-label", "Hilfe zu " + fensterTitel(seite));
}
function hilfeZuSeite() {
  const seite = seitenName();
  hilfeOeffnen("#/hilfe/" + hilfeZiel(seite, hashTeile()[1] || ""), fensterTitel(seite));
}
function navHilfe(e) {
  if (seitenName() === "hilfe" || e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  $("#titel-hilfe").click();   // über die Aktion des „?“ wie #menue-hilfe: die Grundlage erreicht keinen Code der Seite Hilfe (Seiten-Regel)
}
// ---- bausteine/dauer.js ----
"use strict";
const ZEITFORMAT_DEZIMAL = "dezimal";
const MINUTEN_JE_STUNDE = 60;
const HUNDERTSTEL = 100;
function zeitText(m, vorz) {
  if (KONFIG.zeitformat !== ZEITFORMAT_DEZIMAL) return hhmm(m, vorz);
  const h = Math.round(Math.abs(m) * HUNDERTSTEL / MINUTEN_JE_STUNDE);     // ganze Zahlen: Math.round rundet .5 auf, also wie ROUND_HALF_UP
  return (m < 0 ? "−" : (vorz && m > 0 ? "+" : "")) + Math.floor(h / HUNDERTSTEL) + "," + pad(h % HUNDERTSTEL);
}
function dauerMinuten(t) {
  const m = /^(\d{1,2}):([0-5]\d)$/.exec(t);
  if (m) return +m[1] * 60 + +m[2];
  return /^\d{1,2}([.,]\d+)?$/.test(t) ? Math.round(parseFloat(t.replace(",", ".")) * 60) : NaN;
}

const UHR_HOECHSTENS = 47;                     // Gehen nach Mitternacht bis 47:59 (wie parse_hhmm mit max_std 47)
const ZEIT_KURZFORM = " Kurz geht auch: 830 für 08:30, 8 für 08:00.";
const DAUER_KURZFORM = " Kurz geht auch: 30 für 00:30, 130 oder 1,5 für 01:30.";
const uhrAus = (h, m) => +m < MINUTEN_JE_STUNDE && +h <= UHR_HOECHSTENS ? pad(+h) + ":" + pad(+m) : null;
function zeitNorm(t) {
  const s = String(t || "").trim(), m = /^(\d{1,2})[:.,](\d{2})$/.exec(s) || /^(\d{1,2})(\d{2})$/.exec(s) || /^(\d{1,2})()$/.exec(s);
  return !s ? "" : (m && uhrAus(m[1], m[2] || 0)) || s;
}
function dauerNorm(t) {
  const s = String(t || "").trim();
  if (!s) return "";
  const hm = /^(\d{1,2}):(\d{2})$/.exec(s) || /^(\d{1,2})(\d{2})$/.exec(s), dez = dezimalStunden(s);
  if (hm) return uhrAus(hm[1], hm[2]) || s;
  if (dez) return dez;
  return /^\d{1,2}$/.test(s) ? hhmm(+s) : s;
}
function dezimalStunden(s) {
  const dez = /^(\d{1,2})[.,](\d)$/.exec(s);
  return dez ? hhmm(+dez[1] * MINUTEN_JE_STUNDE + +dez[2] * MINUTEN_JE_STUNDE / 10) : null;
}
const ZWEI_NACHKOMMASTELLEN = /^\d{1,2}[.,]\d{2}$/;
function stundenNorm(t) {
  const s = String(t || "").trim();
  return ZWEI_NACHKOMMASTELLEN.test(s) ? s : dezimalStunden(s) || zeitNorm(s);
}
const istDauerFeld = f => f.dataset?.zeit === "dauer";
const NORM_JE_ART = {dauer: dauerNorm, stunden: stundenNorm};
const feldWert = f => (NORM_JE_ART[f.dataset?.zeit] || zeitNorm)(f.value);
const mitKurzform = (f, text) => text + (istDauerFeld(f) ? DAUER_KURZFORM : ZEIT_KURZFORM);
const ZEIT_FORMAT = "hh:mm";                   // Meldungen des Dienstes zum Format nennen es („Pausenregel: Arbeitszeit als hh:mm“, konfig._minuten)
const kurzformBeiFormat = (f, text) => f?.dataset?.zeit && text.includes(ZEIT_FORMAT) ? mitKurzform(f, text) : text;
// ---- bausteine/formate.js ----
"use strict";
const FORMATE_UEBERSICHT = [["PDF", "pdf"], ["Excel", "xlsx"]];
const UEBERSICHT_ZEILEN = [["ho_tage", "Tage im Homeoffice (nur HO, ohne Büro)"], ["dst_tage", "Tage im Büro (auch mit HO am selben Tag)"], ["ho_stunden", "HO-Stunden"], ["dst_stunden", "Büro-Stunden"], ["quote", "HO-Quote"]];
const ENDUNG_MODUL = {pdf: "ex_pdf", docx: "ex_office", xlsx: "ex_office", csv: "ex_daten", ics: "ex_kalender"};   // Word (docx) nur beim Monatsnachweis
const linkAn = u => modulAn(ENDUNG_MODUL[u.split("?")[0].split(".").pop()] || "");
function exportKnoepfe(links, titel) {
  const an = links.filter(([, u]) => linkAn(u));
  return an.length ? `<div class="knoepfe">${an.map(([n, u], i) => `<a class="btn${i ? "" : " prim"}" href="${u}" aria-label="${esc(`${titel}: ${n}`)}">${esc(n)}</a>`).join("")}</div>` : "";
}
// ---- bausteine/gleitzeit_verlauf.js ----
"use strict";
const GZ_BREITE = 360, GZ_SKALA = 4 / 3, GZ_HOEHE = 152, GZ_OBEN = 16, GZ_UNTEN = 37, GZ_KW_ABSTAND = 5, GZ_LINKS = 40, GZ_STRICH = "6 4", GZ_PUNKT_R = 3;
const GZ_GRENZE_LUECKE = 4;                        // px zwischen Grenzlinie und ihrem Text
const GZ_PFEIL_OBEN = "↑", GZ_PFEIL_UNTEN = "↓";   // Grenze außerhalb der Achse (gzAchse)
const GZ_OBERLAENGE = 1.1, GZ_UNTERLAENGE = 0.3;
const GZ_ABSCHNITTE = 5, GZ_SCHRITTE = [1, 2, 5], GZ_KW_SCHRITT = 5, GZ_KW_GROB = 10, GZ_KW_RAND = 8, GZ_KW_ZEILE = 13, MIN_JE_STUNDE = 60;
const GZ_TAGE_ZURUECK = 9, GZ_WOCHEN_ZURUECK = 2, GZ_MONATE_ZURUECK = 2, GZ_TAG_MS = 86400000;
const GZ_ZEITRAUM_TEXT = {tag: "Letzte 10 Tage", woche: "Letzte 3 Wochen", monat: "Letzte 3 Monate"};
const GZ_ZUKUNFT_TEXT = "Dieser Zeitraum liegt noch in der Zukunft.";
const GZ_SCHRIFT = 12, GZ_ZIFFER_EM = 0.5, GZ_ZEICHEN_EM = 0.6, GZ_LUECKE = 4, GZ_MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const GZ_KACHEL_SKALA = 1, GZ_KACHEL_BREITE = 150;
const GZ_KACHEL_HOEHE = GZ_HOEHE - GZ_KW_ZEILE;
function gzKachelSvg(roh, breite, schrift = GZ_SCHRIFT, pfeilSchrift = schrift) {
  return gzBildSvg(gzMitLaufend(roh), breite, schrift, pfeilSchrift, true)
    .replace(`viewBox="0 0 ${breite} ${GZ_HOEHE}" width="${breite}" height="${GZ_HOEHE}"`, `viewBox="0 0 ${breite} ${GZ_KACHEL_HOEHE}" width="${breite}" height="${GZ_KACHEL_HOEHE}"`);
}
function gzKachelStufen(werte, y, schrift) {
  const gewaehlt = [];
  for (const h of [0, werte.at(-1), werte[0]]) {
    if (!gewaehlt.includes(h) && gewaehlt.every(g => Math.abs(y(h * MIN_JE_STUNDE) - y(g * MIN_JE_STUNDE)) >= schrift + GZ_LUECKE)) gewaehlt.push(h);
  }
  return werte.filter(h => gewaehlt.includes(h));
}
const gzSaldo = m => (m < 0 ? "" : "+") + zeitText(m);
const gzTag = d => esc(`${String(d).slice(8, 10)}.${String(d).slice(5, 7)}.`);
const gzDatum = d => `${d.slice(8, 10)}.${d.slice(5, 7)}.${d.slice(0, 4)}`;
function gzWoche(d) {
  const [von, bis] = zeitZeitraum("woche", d), sr = t => `<span class="sr">${t}</span>`, still = t => `<span aria-hidden="true">${t}</span>`;
  return esc(`KW ${kwJahr(isoZuDatum(d))[1]}`) + still(" · ") + sr(", ") + `<span class="gz-zeit">${esc(gzDatum(von))}${still("–")}${sr(" bis ")}${esc(gzDatum(bis))}</span>`;
}
const GZ_DATEN_ANTEIL = 1 / 3, GZ_SPANNE_MIN = MIN_JE_STUNDE;
function gzAchse(werte, plus, minus) {
  let unten = Math.min(...werte, 0), oben = Math.max(...werte, 0);
  const daten = Math.max(oben - unten, GZ_SPANNE_MIN), drin = g => !!g && (Math.max(oben, g) - Math.min(unten, g)) * GZ_DATEN_ANTEIL <= daten;
  const plusDrin = drin(plus), minusDrin = drin(minus);
  if (plusDrin) oben = Math.max(oben, plus);
  if (minusDrin) unten = Math.min(unten, minus);
  return {unten, oben, plusDrin, minusDrin};
}
function gzStufen(untenMin, obenMin, abschnitte = GZ_ABSCHNITTE) {
  const spanne = (obenMin - untenMin) / MIN_JE_STUNDE;
  const kandidaten = [0, 1, 2, 3, 4, 5].flatMap(e => GZ_SCHRITTE.map(f => f * 10 ** e));
  const schritt = kandidaten.find(k => spanne / k <= abschnitte) ?? kandidaten.at(-1);
  const von = Math.floor(untenMin / MIN_JE_STUNDE / schritt), bis = Math.max(Math.ceil(obenMin / MIN_JE_STUNDE / schritt), von + 1);
  const werte = Array.from({length: bis - von + 1}, (_, i) => (von + i) * schritt);
  return {schritt, werte, unten: werte[0] * MIN_JE_STUNDE, oben: werte.at(-1) * MIN_JE_STUNDE};
}
function gzKwMarken(jahr) {
  const neujahr = new Date(jahr, 0, 1, 12), d = new Date(neujahr), marken = [];
  d.setDate(d.getDate() - (d.getDay() + 6) % 7);
  for (; d.getFullYear() <= jahr; d.setDate(d.getDate() + 7)) {
    const [kj, kw] = kwJahr(d);
    if (kj === jahr && (kw - 1) % GZ_KW_SCHRITT === 0) marken.push({kw, text: `KW ${kw}`, erste: kw === 1, datum: datumZuIso(d < neujahr ? neujahr : d), grob: (kw - 1) % GZ_KW_GROB === 0});
  }
  return marken;
}
function gzFreieTexte(marken, bereich) {
  let ende = -Infinity;
  return new Set(marken.filter(m => {
    if (m.erste) return true;
    if (!m.grob) return false;
    const [l, r] = bereich(m);
    if (l < ende + GZ_LUECKE) return false;
    ende = r;
    return true;
  }));
}
function gzZeitraum(art, d, heute) {
  const t = isoZuDatum(d);
  let von = new Date(t), bis = new Date(t);
  if (art === "tag") von.setDate(von.getDate() - GZ_TAGE_ZURUECK);
  else if (art === "woche") { von.setDate(von.getDate() - (von.getDay() + 6) % 7 - 7 * GZ_WOCHEN_ZURUECK); bis = new Date(von); bis.setDate(bis.getDate() + 7 * (GZ_WOCHEN_ZURUECK + 1) - 1); }
  else { von = new Date(t.getFullYear(), t.getMonth() - GZ_MONATE_ZURUECK, 1, 12); bis = new Date(t.getFullYear(), t.getMonth() + 1, 0, 12); }
  const b = datumZuIso(bis);
  return [datumZuIso(von), b < heute ? b : heute];
}
function gzZeitraumMarken(art, von, bis) {
  const d = isoZuDatum(von), ende = isoZuDatum(bis), marken = [];
  for (; d <= ende; d.setDate(d.getDate() + 1)) {
    const iso = datumZuIso(d), text = art === "tag" ? gzTag(iso) : art === "woche" && d.getDay() === 1 ? `KW ${kwJahr(d)[1]}` : art === "monat" && d.getDate() === 1 ? GZ_MONATE[d.getMonth()] : "";
    if (text) marken.push({text, datum: iso, grob: true});
  }
  return marken;
}
const gzArt = v => Object.hasOwn(GZ_ZEITRAUM_TEXT, v?.art) ? v.art : "jahr";
const gzGrenzen = v => [String(v.von || `${Number(v.jahr)}-01-01`), String(v.bis || `${Number(v.jahr)}-12-31`)];
const gzStunden = h => `${h < 0 ? "−" : ""}${Math.abs(h)} h`;
const gzTextBreite = (text, schrift, em = GZ_ZEICHEN_EM) => text.length * em * schrift;
function gzLinieImBand(linie, l, r, [oben, unten]) {
  const hoehe = x => { const i = linie.findIndex(p => p[0] >= x); if (i < 0) return null; if (i === 0) return x === linie[0][0] ? linie[0][1] : null;
    const [a, b] = [linie[i - 1], linie[i]]; return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]); };
  const hoehen = [hoehe(l), ...linie.filter(p => p[0] > l && p[0] < r).map(p => p[1]), hoehe(r)].filter(h => h !== null);
  return hoehen.some(h => h > oben && h < unten) || hoehen.some((h, i) => i && (h - oben) * (hoehen[i - 1] - oben) < 0);
}
const gzAnker = (x, links, breite) => x < links + GZ_KW_RAND ? "start" : x > breite - GZ_KW_RAND ? "end" : "middle";
const gzPunkte = v => v.punkte.map(p => ({datum: String(p.datum), m: Number(p.saldo_min) || 0}));
function gzBildSvg(v, breite, schrift = GZ_SCHRIFT, pfeilSchrift = schrift, kachel = false) {
  const art = gzArt(v), [von, bis] = gzGrenzen(v), punkte = gzPunkte(v), letzt = punkte.at(-1);
  const plus = Number(v.plus_min) || 0, minus = -(Number(v.minus_min) || 0), werte = punkte.map(p => p.m);
  const achse = gzAchse(werte, plus, minus), stufen = gzStufen(achse.unten, achse.oben), {oben, unten} = stufen, spanne = oben - unten;
  const links = Math.max(GZ_LINKS, Math.ceil(Math.max(...stufen.werte.map(h => gzTextBreite(gzStunden(h), schrift, GZ_ZIFFER_EM))) + GZ_LUECKE));
  const anfang = Date.parse(von), dauer = Date.parse(bis) + GZ_TAG_MS - anfang, flaeche = breite - links;
  const xZahl = d => links + ((Date.parse(d) - anfang) / dauer * flaeche || 0), x = d => xZahl(d).toFixed(1);
  const y = m => (GZ_OBEN + (oben - m) / spanne * (GZ_HOEHE - GZ_OBEN - GZ_UNTEN)).toFixed(1);
  const linie = (m, klasse, strich = "") => `<line class="${klasse}" x1="${links}" x2="${breite}" y1="${y(m)}" y2="${y(m)}"${strich ? ` stroke-dasharray="${strich}"` : ""}/>`;
  const stunden = (kachel ? gzKachelStufen(stufen.werte, y, schrift) : stufen.werte).map(h => (h ? linie(h * MIN_JE_STUNDE, "raster") : "") +
    `<text class="stunde" x="${links - GZ_LUECKE}" y="${y(h * MIN_JE_STUNDE)}" text-anchor="end" dominant-baseline="middle">${gzStunden(h)}</text>`).join("");
  const lage = m => { const xm = xZahl(m.datum), w = gzTextBreite(m.text, schrift), anker = gzAnker(xm, links, breite);
    const x = anker === "middle" ? Math.min(Math.max(xm, Math.ceil(w * 5) / 10), Math.floor((breite - w / 2) * 10) / 10) : xm;   // auf 0,1 nach innen: toFixed(1) rundet sonst hinaus
    const l = anker === "start" ? x : anker === "end" ? x - w : x - w / 2;
    return {xm, x, anker, l, r: l + w}; };
  const zeile = GZ_HOEHE - GZ_UNTEN + GZ_KW_ABSTAND + GZ_KW_ZEILE;   // Grundlinie der KW-Texte
  const ueberKw = s => zeile - schrift * GZ_OBERLAENGE - GZ_LUECKE - s * GZ_UNTERLAENGE;
  const kwText = (m, mitText) => { const {xm, x, anker} = lage(m);
    return `<g class="kw${m.grob ? " grob" : ""}${m.erste ? " erste" : ""}"><line x1="${xm.toFixed(1)}" x2="${xm.toFixed(1)}" y1="${GZ_OBEN}" y2="${GZ_HOEHE - GZ_UNTEN}"/>${mitText ? `<text x="${x.toFixed(1)}" y="${zeile}" text-anchor="${anker}">${esc(m.text)}</text>` : ""}</g>`; };
  const bereich = m => { const {l, r} = lage(m); return [l, r]; };
  const passt = ms => ms.map(bereich).every(([l], i, b) => !i || l > b[i - 1][1] + GZ_LUECKE);
  const alle = art === "jahr" ? gzKwMarken(Number(v.jahr)) : gzZeitraumMarken(art, von, bis);
  let marken = alle;
  if (art !== "jahr") for (let n = 2; marken.length > 1 && !passt(marken); n++) marken = alle.filter((_, i) => i % n === 0);
  const texte = art === "jahr" ? gzFreieTexte(marken, bereich) : new Set(marken);
  const kw = marken.map(m => kwText(m, texte.has(m))).join("");
  const dicht = achse.plusDrin && achse.minusDrin && y(minus) - y(plus) < schrift + GZ_GRENZE_LUECKE;
  const grenze = (m, text, darunter = false) => !m ? "" : `${linie(m, "grenze", GZ_STRICH)}<text class="grenze-text" x="${breite}" y="${(darunter ? +y(m) + schrift : Math.min(y(m) - GZ_GRENZE_LUECKE, ueberKw(schrift))).toFixed(1)}" text-anchor="end">${esc(text)}</text>`;
  const kurve = punkte.map(p => [xZahl(p.datum), +y(p.m)]), px = xZahl(letzt.datum), py = +y(letzt.m);
  const pfeil = (m, text, oberhalb) => { if (!m) return "";
    const inhalt = `${oberhalb ? GZ_PFEIL_OBEN : GZ_PFEIL_UNTEN} ${text}`, ty = oberhalb ? GZ_OBEN - GZ_GRENZE_LUECKE : Math.min(GZ_HOEHE - GZ_UNTEN - GZ_GRENZE_LUECKE, ueberKw(pfeilSchrift));
    const w = gzTextBreite(inhalt, pfeilSchrift), band = [ty - pfeilSchrift * GZ_OBERLAENGE - GZ_LUECKE, ty + pfeilSchrift * GZ_UNTERLAENGE + GZ_LUECKE];
    const punktImWeg = r => py + GZ_PUNKT_R > band[0] && py - GZ_PUNKT_R < band[1] && px + GZ_PUNKT_R + GZ_LUECKE > r - w && px - GZ_PUNKT_R - GZ_LUECKE < r;
    const frei = r => !punktImWeg(r) && !gzLinieImBand(kurve, r - w, r, band);
    let tx = breite;
    while (tx > links + w && !frei(tx)) tx--;
    if (!frei(tx)) tx = punktImWeg(breite) ? Math.max(links + w, px - GZ_PUNKT_R - GZ_LUECKE) : breite;   // Linie überall im Weg (Konto an der Nulllinie): wie vorher
    return `<text class="grenze-pfeil" x="${tx.toFixed(1)}" y="${ty}" text-anchor="end">${esc(inhalt)}</text>`; };
  const plusText = "Grenze " + gzSaldo(plus), minusText = "Grenze " + zeitText(minus);
  const grenzen = (achse.plusDrin ? grenze(plus, plusText) : pfeil(plus, plusText, true)) + (achse.minusDrin ? grenze(minus, minusText, dicht) : pfeil(minus, minusText, false));
  const linienPunkte = punkte.map(p => `${x(p.datum)},${y(p.m)}`).join(" ");
  return `<svg class="gz-verlauf${breite !== GZ_BREITE ? " " + GZ_EINGEPASST : ""}" viewBox="0 0 ${breite} ${GZ_HOEHE}" width="${breite}" height="${GZ_HOEHE}" data-links="${links}" data-gz="${esc(gzSchluessel(v))}" data-schrift="${Number(schrift)}" data-pfeil-schrift="${Number(pfeilSchrift)}" aria-hidden="true" focusable="false">${kw}${stunden}<polygon class="flaeche" points="${linienPunkte} ${x(letzt.datum)},${y(0)} ${x(punkte[0].datum)},${y(0)}"/>${linie(0, "null")}${grenzen}
    <polyline class="linie" points="${linienPunkte}"/><circle class="heute" cx="${x(letzt.datum)}" cy="${y(letzt.m)}" r="${GZ_PUNKT_R}"/></svg>`;
}
const gzSchluessel = v => `${gzArt(v)}/${gzGrenzen(v).join("/")}`;
function gzSatz(v) {
  const punkte = gzPunkte(v), letzt = punkte.at(-1), [von, bis] = gzGrenzen(v);
  const [hoch, tief] = v.hoch && v.tief ? gzPunkte({punkte: [v.hoch, v.tief]})
    : [punkte.reduce((a, p) => p.m > a.m ? p : a), punkte.reduce((a, p) => p.m < a.m ? p : a)];
  const name = gzArt(v) === "jahr" ? `Gleitzeit-Konto ${Number(v.jahr)}` : `Gleitzeit-Konto vom ${esc(gzDatum(von))} bis ${esc(gzDatum(bis))}`;
  return `${name}: Stand ${gzSaldo(letzt.m)}, höchster Stand ${gzSaldo(hoch.m)} am ${esc(gzDatum(hoch.datum))}, niedrigster Stand ${gzSaldo(tief.m)} am ${esc(gzDatum(tief.datum))}.${gzGrenzenWeit(v, punkte)}`;
}
function gzGrenzenWeit(v, punkte) {
  const plus = Number(v.plus_min) || 0, minus = -(Number(v.minus_min) || 0), achse = gzAchse(punkte.map(p => p.m), plus, minus);
  const weit = [plus && !achse.plusDrin ? "Grenze " + gzSaldo(plus) : "", minus && !achse.minusDrin ? "Grenze " + zeitText(minus) : ""].filter(Boolean);
  return weit.length ? ` ${weit.join(" und ")} weit entfernt.` : "";
}
function gleitzeitVerlaufHtml(v, breite = GZ_BREITE) {
  const art = gzArt(v), jahr = Number(v.jahr), [von, bis] = gzGrenzen(v), zukunft = bis < von;
  const zeitraum = art === "jahr" || zukunft ? "" : `<p class="hinweis">${GZ_ZEITRAUM_TEXT[art]}: ${esc(gzDatum(von))} bis ${esc(gzDatum(bis))}</p>`;
  const kopf = `<h2 id="gz-verlauf-titel">Gleitzeit-Verlauf${art === "jahr" ? ` ${jahr}` : ""}</h2>${zeitraum}`;
  if (zukunft) return `<div class="card"${md("gleitzeit")}>${kopf}${leerHtml(GZ_ZUKUNFT_TEXT, "p")}</div>`;
  if (!v.punkte?.length) return `<div class="card"${md("gleitzeit")}>${kopf}${leerHtml(art === "jahr" ? `Noch keine Werte in ${jahr}.` : "Noch keine Werte in diesem Zeitraum.", "p")}</div>`;
  const zeilen = gzPunkte(v).map(p => `<tr><td>${art === "jahr" ? gzWoche(p.datum) : esc(gzDatum(p.datum))}</td><td>${gzSaldo(p.m)}</td></tr>`).join("");
  const kappung = (v.kappungen || []).map(k => `<p class="hinweis kappung">${esc(k.text)}</p>`).join("");   // Sprung im Bild: Stand vor und nach der Kappung am selben Tag
  return `<div class="card"${md("gleitzeit")}>${kopf}${gzBildSvg(v, breite)}<p class="sr">${gzSatz(v)}</p>${kappung}
    <details class="auf keindruck"><summary>Werte als Tabelle</summary><table class="tbl gz-tabelle"><thead><tr><th scope="col">${art === "jahr" ? "Woche" : "Tag"}</th><th scope="col">Stand</th></tr></thead><tbody>${zeilen}</tbody></table></details></div>`;
}
function gzMitLaufend(v) {
  const m = laufendesKonto(), punkte = v?.punkte || [], letzt = punkte.at(-1);
  if (!m || letzt?.datum !== zeitHeuteIso()) return v;
  return {...v, punkte: [...punkte.slice(0, -1), {...letzt, saldo_min: (Number(letzt.saldo_min) || 0) + m}]};
}
function gzKachelBild(v) {
  if (!v?.punkte?.length) return ["", ""];
  gzZuletzt = v;
  return [gzKachelSvg(v, GZ_BREITE), gzSatz(gzMitLaufend(v))];
}
function gzKachelLaufend() {
  const e = $("#gz-konto"), svg = $("#gz-kachel")?.querySelector("svg.gz-verlauf"), m = e ? +e.dataset.min + laufendesKonto() : 0;
  if (!saldoLaufend(e, m)) return;       // erster Aufruf: Vergleich mit dem Stand, den gleitzeitKachel gezeichnet hat (data-gezeigt)
  if (!svg || !gzZuletzt?.punkte?.length) return;
  const schrift = Number(svg.dataset.schrift) || GZ_SCHRIFT;      // Breite und Schrift wie zuletzt eingepasst (gzEinpassen)
  svg.outerHTML = gzKachelSvg(gzZuletzt, Number(svg.viewBox.baseVal.width), schrift, Number(svg.dataset.pfeilSchrift) || schrift);
  gzTexteEntzerren($("#gz-kachel").querySelector("svg.gz-verlauf"));    // wie nach gzEinpassen: KW-Texte mit echter Lage
  const satz = $("#gz-kachel-satz");
  if (satz) satz.textContent = gzSatz(gzMitLaufend(gzZuletzt));
}
const gzBildBreite = (px, min = GZ_BREITE, skala = GZ_SKALA) => Math.max(min, Math.round((Number(px) || 0) / skala));
const GZ_EINGEPASST = "eingepasst";
let gzBeobachter = null, gzZuletzt = null;
const gzSchrift = (svg, klasse = "stunde") => parseFloat(getComputedStyle(svg.querySelector(`text.${klasse}`) ?? svg).fontSize) || GZ_SCHRIFT;
function gzEinpassen(karte, v) {
  const svg = karte.querySelector("svg.gz-verlauf");
  if (!svg || !karte.isConnected) return;
  svg.classList.add(GZ_EINGEPASST);
  const kachel = karte.classList?.contains("mv"), px = svg.getBoundingClientRect().width, breite = kachel ? gzBildBreite(px, GZ_KACHEL_BREITE, GZ_KACHEL_SKALA) : gzBildBreite(px);
  const schrift = gzSchrift(svg), pfeilSchrift = svg.querySelector("text.grenze-pfeil") ? gzSchrift(svg, "grenze-pfeil") : schrift;   // ohne Pfeil kein Neuzeichnen deswegen
  if (breite !== svg.viewBox.baseVal.width || schrift !== Number(svg.dataset.schrift) || pfeilSchrift !== Number(svg.dataset.pfeilSchrift)) {
    svg.outerHTML = kachel ? gzKachelSvg(v, breite, schrift, pfeilSchrift) : gzBildSvg(v, breite, schrift, pfeilSchrift);
  }
  gzTexteEntzerren(karte.querySelector("svg.gz-verlauf"));
}
function gzTexteEntzerren(svg) {
  const zeilen = {};
  for (const t of svg.querySelectorAll(".kw text")) {
    const b = t.getBoundingClientRect();
    if (b.width) (zeilen[Math.round(b.top)] ??= []).push([b.left, b.right, t]);
  }
  for (const reihe of Object.values(zeilen)) {
    let ende = -Infinity;
    for (const [l, r, t] of reihe.sort((a, b) => a[0] - b[0])) {
      if (l < ende + GZ_LUECKE) t.remove(); else ende = r;
    }
  }
}
function gzVerlaufEinpassen() {
  gzBeobachter?.disconnect();
  const v = gzZuletzt, svg = document.querySelector("svg.gz-verlauf"), karte = svg?.parentElement;
  if (!v?.punkte?.length || !karte || svg.dataset.gz !== gzSchluessel(v)) return;
  gzEinpassen(karte, v);
  const beobachter = new ResizeObserver(() => requestAnimationFrame(() => { if (karte.isConnected) gzEinpassen(karte, v); else beobachter.disconnect(); }));
  gzBeobachter = beobachter;
  beobachter.observe(karte.closest(".card") ?? karte);
}
async function gleitzeitVerlauf(art, d, roh = false) {
  gzZuletzt = null;
  if (!modulAn("gleitzeit")) return roh ? null : "";
  const [von, bis] = art === "jahr" ? [] : gzZeitraum(art, d, zeitHeuteIso());
  try {
    const v = art === "jahr" ? await api("GET", `/gleitzeit/verlauf/${d}`) : bis < von ? {von, bis, punkte: []} : await api("GET", `/gleitzeit/verlauf?von=${von}&bis=${bis}`);
    gzZuletzt = art === "jahr" ? v : {...v, art};
    return roh ? gzZuletzt : gleitzeitVerlaufHtml(gzZuletzt);
  } catch (e) { return roh ? null : ""; }
}
const WOCHE_GLEITZEIT = "woche/gleitzeit";
function wocheGleitzeitZeigen(d) {
  history.replaceState(history.state, "", zeitAdresse("woche", d));
  ueberschriftZeigen($("#gz-verlauf-titel"));
}

// ---- bausteine/kennzahl.js ----
"use strict";
let kNr = 0;                                                           // fortlaufend je Kachel: IDs für Wert und Zusatz (aria-describedby)
function kachelKopf(titel, ziel, id = "", name = "") {
  return `<span class="kachel-kopf"><a class="kachel-link" href="#/${ziel}"${id ? ` aria-describedby="${id}-w ${id}-z"` : ""}${name ? ` aria-label="${esc(name)}"` : ""}>${titel}</a></span>`;
}
function kachel(titel, wert, sub, ziel, klasse = "", modul = "", verlauf = "") {
  const id = "k" + (++kNr);
  return `<div class="card kachel klickbar ${klasse}"${modul && md(modul)}>${kachelKopf(titel, ziel, id)}<b id="${id}-w">${wert}</b><small id="${id}-z">${sub}</small>${verlauf}</div>`;
}
// ---- bausteine/pausenleiste.js ----
"use strict";
const PL_PROZENT = 100, PL_STELLEN = 100;                           // Lage in Prozent, auf zwei Nachkommastellen
const PL_KLASSE = {ho: "ho", dst: "ds", pflicht: "pflicht", kapp: "kapp", luecke: "luecke"};
const PL_NAME = {ho: "Homeoffice", ds: "Büro", luecke: "Lücke", pflicht: "Pflichtpause", kapp: "Kappzeit"};
const PL_TITEL = "Pausen und Kappzeit";
const plProzent = (p, x) => Math.round((Number(x) - p.von) * PL_PROZENT * PL_STELLEN / (p.bis - p.von)) / PL_STELLEN;
function plTeil(p, a, b, k) {
  const links = plProzent(p, a), breite = Math.round((plProzent(p, b) - links) * PL_STELLEN) / PL_STELLEN;
  return `<i class="pl-t ${k}" data-stil="left:${links}%;width:${breite}%"></i>`;
}
const plKlassen = (art, k) => k === "pflicht" ? `pflicht ${PL_KLASSE[art] || "ho"}` : PL_KLASSE[k] || "ho";
function pausenleisteHtml(p) {
  if (!p || !(p.bis > p.von)) return "";
  const luecken = (p.luecken || []).map(([a, b]) => plTeil(p, a, b, PL_KLASSE.luecke));
  const stuecke = (p.bloecke || []).flatMap(b => (b.stuecke || []).map(([a, c, k]) => plTeil(p, a, c, plKlassen(b.art, k))));
  const arten = [...new Set([...(p.bloecke || []).flatMap(b => (b.stuecke || []).map(([, , k]) => PL_KLASSE[k] || "ho")), ...(luecken.length ? [PL_KLASSE.luecke] : [])])];
  const marken = (p.marken || []).map(([x, t]) => `<span data-stil="left:${plProzent(p, x)}%">${esc(t)}</span>`).join("");
  const legende = arten.map(a => `<li><i class="pl-t ${a}"></i>${PL_NAME[a]}</li>`).join("");
  return `<figure class="pl" aria-label="${PL_TITEL}"><div class="pl-leiste" aria-hidden="true">${luecken.join("")}${stuecke.join("")}</div>
    <div class="pl-marken" aria-hidden="true">${marken}</div><ul class="pl-legende" aria-hidden="true">${legende}</ul>
    <figcaption class="pl-text">${esc(p.text || "")}</figcaption></figure>`;
}
const PP_VOR = "Noch {noch} bis zum Abzug von {insgesamt}{abzug} min Pflichtpause";
const PP_INSGESAMT = "insgesamt ";                                  // abzug je Stufe ist die Summe; nach einer erreichten Stufe sonst als Zusatz gelesen
const PP_NACH = "{abzug} min werden abgezogen, außer du machst Pause";
let ppStufe;                                                         // zuletzt gesehener Stand der Stufen; ändert er sich, sagt der Screenreader es an
function pflichtStand() {
  const d = stempelDaten;
  if (!d?.laeuft || !d.pflichtpause?.length || stempelFrueher()) return null;
  const mit = d.pflichtpause.filter(x => x.min != null).map(x => ({...x, rest: x.min * 60 - stempelSekunden()}));
  return {vorbei: mit.filter(x => x.rest <= 0).pop() || null, naechste: mit.find(x => x.rest > 0) || null};
}
function pflichtHinweisText() {
  const s = pflichtStand();
  if (!s) return "";
  const nach = s.vorbei && PP_NACH.replace("{abzug}", s.vorbei.abzug);
  const vor = s.naechste && PP_VOR.replace("{noch}", hhmm(Math.ceil(s.naechste.rest / 60))).replace("{insgesamt}", s.vorbei ? PP_INSGESAMT : "")
    .replace("{abzug}", s.naechste.abzug);
  return [nach, vor].filter(Boolean).join(" · ");
}
function pflichtHinweisHtml(trenner = "") {
  const text = pflichtHinweisText();
  return text ? `${trenner}<small class="pp-hinweis">${esc(text)}</small>` : "";
}
function pflichtHinweisLaufend() {
  const text = pflichtHinweisText(), s = pflichtStand(), stufe = s ? `${s.vorbei?.ab}|${s.naechste?.ab}` : "";
  document.querySelectorAll(".pp-hinweis").forEach(e => { if (e.textContent !== text) e.textContent = text; });
  const ansage = pflichtAnsage();                                     // leer angelegt vor der ersten Ansage, sonst überhört der Screenreader sie
  if (ansage && ppStufe !== undefined && stufe !== ppStufe && s?.vorbei) ansage.textContent = PP_NACH.replace("{abzug}", s.vorbei.abzug);
  if (ansage && !s) ansage.textContent = "";                         // nach Gehen oder Stopp kein veralteter Satz beim Durchlesen
  ppStufe = stufe;
}
function pflichtAnsage() {
  let a = $("#pp-ansage");
  if (!a && pflichtStand()) { a = document.createElement("p"); a.id = "pp-ansage"; a.className = "sr"; a.setAttribute("role", "status"); document.body.append(a); }
  return a;
}
// ---- bausteine/planblatt.js ----
"use strict";
let planNeuOffen = false, planArt = "urlaub", planAttest = "", planAngespart = 0, planTimer = 0, planVon = "", planBis = "", planMonat = "", planFamilie = false, planMonate = {}, planWahlOffen = false, planWahlJahr = 0;
const PLAN_WT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const PLAN_MONAT_SPALTEN = 3;                                                          // Monatswahl: 4 Reihen à 3 Monate, Pfeil hoch/runter springt eine Reihe
const PLAN_SCHRITT = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7};        // Pfeiltasten im Raster: ein Tag, eine Woche
const PLAN_KRANK = "krank", KRANK_VORAUS = 7;
const KRANK_SCHON_ATTEST = "Das Attest für schon eingetragene Kranktage trägst du am Tag ein.";   // das Attest-Feld des Blatts wirkt nur auf neue Kranktage
const KRANK_HINWEIS = "Tage mit Arbeitszeit, Urlaub oder „Krank im Dienst“ und die Tage der laufenden Uhr bleiben, wie sie sind. Das Attest gilt für die ganze Phase.";
const planDatum = d => `${d.slice(8)}.${d.slice(5, 7)}.`;
const planBereich = z => z.von === z.bis ? de(z.von) : `${planDatum(z.von)}–${de(z.bis)}`;
const planHeute = () => datumZuIso(wanduhr());   // frisch gelesen, nicht der Merker heute: das Blatt öffnet im Monat von jetzt, auch direkt nach einem Tageswechsel
const planTagPlus = (iso, n) => new Date(Date.parse(iso) + n * 864e5).toISOString().slice(0, 10);
const planGesperrt = (iso, heute) => planArt === PLAN_KRANK ? iso > planTagPlus(heute, KRANK_VORAUS) : iso < heute;
const planAnfrage = vorschau => planArt === PLAN_KRANK
  ? [`/krank${vorschau ? "/vorschau" : ""}`, {von: planVon, bis: planBis || planVon, attest: vorschau ? "" : planAttest}]
  : [`/planung${vorschau ? "/vorschau" : ""}`, {art: planArt, von: planVon, bis: planBis || planVon, angespart: planAngespart}];
const planAttestHtml = () => `<div class="reihe pl-attest"><div><label for="pl-attest">Attest abgegeben am <small>(optional, gilt für die ganze Phase)</small></label><input id="pl-attest" type="date" min="1970-01-01" max="2200-12-31" value="${esc(planAttest)}"></div></div>`;
const planArten = familie => [["urlaub", "Erholungsurlaub"], ["angespart", "Angesparter Urlaub"], ["gleittag", "Gleittag"], ["sonderurlaub_tag", "Sonderurlaub"]]
  .concat(familie ? [["familientag", "Familientag"]] : []).filter(a => artAn(a[0]));
const planArbeitstage = (tage, von, bis) => tage.filter(t => t.tagessoll_zeit && t.datum >= von && t.datum <= (bis || von)).length;
function planTipp(iso) {
  if (!planVon || planBis) { planVon = iso; planBis = ""; }
  else if (iso < planVon) { planBis = planVon; planVon = iso; }
  else planBis = iso;
}
const planFeiertag = t => !!t.feiertag && t.frei;
const PLAN_FEIERTAG_LEGENDE = '<span><i class="p feiertag" aria-hidden="true"></i>Feiertag oder freier Tag</span>';
const planArtLegende = tage => Object.keys(ARTEN).filter(a => a && tage.some(t => t.art === a)).map(a => `<span><i class="p a-${a}" aria-hidden="true"></i>${ARTEN[a]}</span>`);
const planLegende = tage => { const l = [...planArtLegende(tage), ...(tage.some(planFeiertag) ? [PLAN_FEIERTAG_LEGENDE] : []), ...alterTagLegende(tage)]; return l.length ? `<div class="legende">${l.join("")}</div>` : ""; };
function planRaster(m) {
  const bis = planBis || planVon, heute = planHeute();
  const fokus = m.tage.find(t => t.datum === planVon)?.datum || m.tage.find(t => t.datum >= heute)?.datum || m.tage[0].datum;
  const vorne = (new Date(Date.UTC(m.jahr, m.monat - 1, 1)).getUTCDay() + 6) % 7;
  const zellen = [...Array(vorne).fill('<span role="gridcell"></span>'), ...m.tage.map(t => {
    const alt = alterTagHinweis(t), ende = t.datum === planVon || t.datum === bis, drin = !!planVon && t.datum >= planVon && t.datum <= bis;
    const ansage = [`${t.wt} ${de(t.datum)}`, t.feiertag, ARTEN[t.art], alt, t.datum === planVon ? "erster Tag" : "", planBis && planBis !== planVon && t.datum === planBis ? "letzter Tag" : ""].filter(Boolean).join(", ");
    const klasse = [t.tagessoll_zeit ? "" : "frei", planFeiertag(t) ? "feiertag" : "", alt ? "kein-werktag" : "", drin ? "im-zeitraum" : "", ende ? "gewaehlt" : ""].filter(Boolean).join(" ");
    return `<span role="gridcell"><button type="button" class="${klasse}" data-tag="${t.datum}"${planFeiertag(t) ? ` title="${esc(t.feiertag)}"` : ""} aria-pressed="${ende}" aria-label="${esc(ansage)}" tabindex="${t.datum === fokus ? 0 : -1}"${planGesperrt(t.datum, heute) ? " disabled" : ""}>${t.tag}${t.art ? `<i class="p a-${esc(t.art)}"></i>` : ""}${alt ? `<small aria-hidden="true">${ALTER_TAG_ZEICHEN}</small>` : ""}</button></span>`;
  })];
  const zeilen = [];
  for (let i = 0; i < zellen.length; i += PLAN_WT.length) zeilen.push(`<div role="row">${zellen.slice(i, i + PLAN_WT.length).join("")}</div>`);
  return `<div class="plan-raster" role="grid" aria-label="${MONATE[m.monat - 1]} ${m.jahr}"><div role="row" class="plan-kopf">${PLAN_WT.map(w => `<span role="columnheader">${w}</span>`).join("")}</div>${zeilen.join("")}</div>${planLegende(m.tage)}`;
}
function planTaste(e) {
  const schritt = PLAN_SCHRITT[e.key]; if (!schritt) return;
  const knoepfe = [...e.currentTarget.querySelectorAll("button[data-tag]")], i = knoepfe.indexOf(document.activeElement), ziel = knoepfe[i + schritt];
  e.preventDefault();
  if (i < 0 || !ziel || ziel.disabled) return;
  knoepfe[i].tabIndex = -1; ziel.tabIndex = 0; ziel.focus();
}
async function planMonatLaden(jm) { return (planMonate[jm] ||= await api("GET", `/monat/${+jm.slice(0, 4)}/${+jm.slice(5, 7)}`)); }
async function planArbeitstageLaden(von, bis) {
  const monate = [];
  for (let d = new Date(von.slice(0, 7) + "-01T00:00:00Z"); d.toISOString().slice(0, 7) <= bis.slice(0, 7); d.setUTCMonth(d.getUTCMonth() + 1)) monate.push(d.toISOString().slice(0, 7));
  const alle = (await Promise.all(monate.map(planMonatLaden))).flatMap(m => m.tage);
  return planArbeitstage(alle, von, bis);
}
const planWahlText = () => !planVon ? "Tippe auf den ersten Tag." : planBis && planBis !== planVon ? `${de(planVon)} bis ${de(planBis)}` : `${de(planVon)}. Tippe auf den letzten Tag oder trage nur diesen Tag ein.`;
function planBlattOeffnen(krank) {
  const art = krank === true ? PLAN_KRANK : planArt === PLAN_KRANK ? "urlaub" : planArt;
  if ((art === PLAN_KRANK) !== (planArt === PLAN_KRANK)) { planVon = planBis = planAttest = ""; planAngespart = 0; }
  planArt = art; planMonate = {}; planWahlOffen = false; planMonat = (planVon || planHeute()).slice(0, 7); return planBlattZeichnen();
}
function planMonatWechseln(r) {
  const d = new Date(Date.UTC(+planMonat.slice(0, 4), +planMonat.slice(5, 7) - 1 + r, 1));
  planMonat = d.toISOString().slice(0, 7); planWahlJahr = d.getUTCFullYear(); planBlattZeichnen();
}
function planMonateHtml() {
  if (!planWahlOffen) return "";
  return `<div id="pl-monate" class="plan-monate" role="group" aria-label="Monat wählen"><div class="plan-jahr"><button type="button" id="pl-jahr-zurueck" aria-label="Vorheriges Jahr">‹</button><b aria-live="polite">${esc(planWahlJahr)}</b><button type="button" id="pl-jahr-vor" aria-label="Nächstes Jahr">›</button></div><div class="plan-monate-raster">${planMonateKnoepfeHtml()}</div></div>`;
}
function planMonateKnoepfeHtml() {
  const heute = planHeute(), jahrZahl = planWahlJahr, ersterTag = n => jahrZahl + "-" + (n < 10 ? "0" : "") + n + "-01";
  return MONATE.map((name, i) => {
    const von = ersterTag(i + 1), bis = planTagPlus(i < 11 ? ersterTag(i + 2) : (jahrZahl + 1) + "-01-01", -1), jm = von.slice(0, 7);
    const gesperrt = planGesperrt(von, heute) && planGesperrt(bis, heute);
    return `<button type="button" data-monat="${esc(jm)}" aria-pressed="${esc(jm === planMonat)}" aria-label="${esc(name)} ${esc(jahrZahl)}"${gesperrt ? " disabled" : ""}>${esc(name.slice(0, 3))}</button>`;
  }).join("");
}
function planMonateUmschalten() {
  planWahlOffen = !planWahlOffen; planNeuOffen = planWahlOffen; planWahlJahr = +planMonat.slice(0, 4); planBlattZeichnen();
}
function planMonatWaehlen(jm) { planMonat = jm; planWahlOffen = false; planBlattZeichnen().then(() => $("#pl-titel")?.focus({preventScroll: true})); }
function planMonateWachen() {
  $("#pl-titel").onclick = planMonateUmschalten;
  const box = $("#pl-monate"); if (!box) return;
  box.onclick = e => {
    const b = e.target.closest("button"); if (!b || b.disabled) return;
    if (b.dataset.monat) planMonatWaehlen(b.dataset.monat);
    else { planWahlJahr += b.id === "pl-jahr-vor" ? 1 : -1; planBlattZeichnen(); }
  };
  box.onkeydown = e => {
    if (e.key === "Escape") { e.stopPropagation(); planWahlOffen = false; planBlattZeichnen().then(() => $("#pl-titel")?.focus({preventScroll: true})); return; }
    const schritt = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -PLAN_MONAT_SPALTEN, ArrowDown: PLAN_MONAT_SPALTEN}[e.key]; if (!schritt) return;
    const knoepfe = [...box.querySelectorAll("button[data-monat]")], i = knoepfe.indexOf(document.activeElement), ziel = knoepfe[i + schritt];
    e.preventDefault(); if (i >= 0 && ziel && !ziel.disabled) ziel.focus();
  };
}
async function planBlattZeichnen() {
  const fokus = document.activeElement?.dataset?.tag, fokusId = document.activeElement?.id;
  let m;
  try { m = await planMonatLaden(planMonat); } catch (e) { toastFehler(e.message); return; }
  const krank = planArt === PLAN_KRANK, arten = krank ? [] : planArten(planFamilie);
  if (!krank && !arten.some(a => a[0] === planArt)) planArt = arten[0]?.[0] || "urlaub";
  blatt(`<h3>${krank ? "Krank eintragen" : "Urlaub planen"}</h3>
    ${krank ? "" : `<span class="feld-titel" id="pl-art-titel">Art</span>${segHtml(arten, planArt, {id: "pl-art", beschriftet: "pl-art-titel", klick: "planArtWaehlen"})}${planAufteilungHtml()}`}
    <div class="plan-monat"><button type="button" id="pl-zurueck" aria-label="Vorheriger Monat">‹</button><button type="button" id="pl-titel" class="pl-titel" aria-expanded="${esc(planWahlOffen)}" aria-label="Monat wählen, ${esc(MONATE[m.monat - 1])} ${esc(m.jahr)}">${esc(MONATE[m.monat - 1])} ${esc(m.jahr)}</button><button type="button" id="pl-vor" aria-label="Nächster Monat">›</button></div>
    ${planMonateHtml()}${planRaster(m)}<p class="hinweis" id="pl-wahl">${planWahlText()}</p>
    <div id="pl-vorschau" class="plan-vorschau" aria-live="polite"></div>${krank ? planAttestHtml() : ""}
    <p class="hinweis">Wochenenden, Feiertage und freie Tage überspringt die App. ${krank ? KRANK_HINWEIS : "Geplante Tage zählen genauso wie genommene."}</p><div id="pl-fehler"></div>
    <div class="knoepfe"><button class="prim" id="pl-ok" ${kl("planEintragen")} disabled>Eintragen</button><button type="button" ${kl("planZuruecksetzen")}>Zurücksetzen</button><button type="button" id="pl-zu">Abbrechen</button></div>`);
  planWachen();
  const raster = $("#blatt-inh .plan-raster");
  raster.onclick = e => { const b = e.target.closest("button[data-tag]"); if (b && !b.disabled) { planTipp(b.dataset.tag); planBlattZeichnen(); } };
  raster.onkeydown = planTaste;
  const ang = $("#pl-angespart"); if (ang) ang.oninput = () => { planAngespart = Math.max(0, parseInt(ang.value, 10) || 0); planVorschau(); };
  const att = $("#pl-attest"); if (att) att.oninput = () => { planAttest = att.value; };
  planMonateWachen();
  $("#pl-zurueck").onclick = () => planMonatWechseln(-1); $("#pl-vor").onclick = () => planMonatWechseln(1); $("#pl-zu").onclick = blattZu;
  if (fokus) raster.querySelector(`[data-tag="${fokus}"]`)?.focus({preventScroll: true});
  else if (fokusId?.startsWith("pl-") && !planNeuOffen) document.getElementById(fokusId)?.focus({preventScroll: true});
  if (planNeuOffen) { planNeuOffen = false; $("#pl-monate [aria-pressed=true]")?.focus({preventScroll: true}); }
  planVorschau();
}
function planBlattNachziehen() {
  if (!$("#blatt #pl-ok")) return;
  planMonate = {}; return planBlattZeichnen();   // das Versprechen endet nach dem Neuzeichnen; der Hinweis „Neuer Stand“ kommt erst danach (grundlage.js)
}
function planWachen() {
  const fragen = async () => { if (await eingabenVerwerfenFrage()) { planVon = planBis = planAttest = ""; planAngespart = 0; } };
  blattWachen(fragen);
  if (planVon || planAttest) blattWache = fragen;
}
const planAufteilungHtml = () => planArt !== "urlaub" || !artAn("angespart") || !window.urlaubDaten?.naechstes_konto ? "" : `<div class="reihe pl-aufteilung"><div><label for="pl-angespart">Davon Angesparter Urlaub (Tage am Anfang, 0 = alles Erholungsurlaub)</label>${stepper("pl-angespart", planAngespart, 1, 0)}</div></div>`;
function planArtWaehlen(k) { planArt = k; planAngespart = 0; return planBlattZeichnen(); }
const planBleibenHtml = j => !(j.bleiben >= 0) ? "" : `<p class="hinweis pl-bleiben">Danach bleiben ${tage(j.bleiben)} ${esc(j.bezeichnung)}.</p>`;
const planHerkunftHtml = j => j.aus_konten ? `<p class="hinweis pl-herkunft">Aus den Konten: ${esc(j.aus_konten)}</p>` : "";
const planKeineNeuenHtml = v => `<p class="hinweis">Keine neuen Tage im Zeitraum.${planArt === PLAN_KRANK && v.schon ? " " + KRANK_SCHON_ATTEST : ""}</p>`;
function planVorschau() {
  clearTimeout(planTimer); $("#pl-vorschau")?.removeAttribute("data-fertig");
  planTimer = setTimeout(async () => {
    const box = $("#pl-vorschau"), ok = $("#pl-ok"), fehler = $("#pl-fehler"); if (!box) return;   // vor dem Warten merken: die Seite kann inzwischen neu gezeichnet sein
    const von = planVon, bis = planBis || planVon;
    try {
      if (!von) { box.innerHTML = ""; ok.disabled = true; }
      else {
        const v = await api("POST", ...planAnfrage(true)), n = await planArbeitstageLaden(von, bis);
        const zeilen = v.jahre.map(j => `${wertZeile(`${esc(j.bezeichnung)} ${j.jahr}`, `${j.vor} → ${j.nach}`, j.nach < 0 ? "rot" : "")}${planBleibenHtml(j)}${planHerkunftHtml(j)}${j.warnung ? `<p class="hinweis rot">${esc(j.warnung)}</p>` : ""}`).join("");
        const sk = v.uebersprungen.length ? `<p class="hinweis">Übersprungen: ${v.uebersprungen.map(x => `${planDatum(x.datum)} (${esc(x.grund)})`).join(", ")}</p>` : "";
        const bereits = v.schon ? `<p class="hinweis">${anzahl(v.schon, "Tag ist", "Tage sind")} schon so eingetragen.</p>` : "";
        const neuKrank = planArt === PLAN_KRANK && v.neu.length ? wertZeile("Neue Kranktage", anzahl(v.neu.length, "Tag", "Tage")) : "";
        box.innerHTML = `${wertZeile("Im Zeitraum", anzahl(n, "Arbeitstag", "Arbeitstage"))}${v.neu.length ? neuKrank + zeilen : planKeineNeuenHtml(v)}${sk}${bereits}`;
        ok.disabled = !v.neu.length || v.gesperrt;
      }
      fehler.innerHTML = "";
    } catch (e) { box.innerHTML = ""; ok.disabled = true; fehler.innerHTML = meldung(e.message); }
    box.dataset.fertig = "1";   // Kennzeichen für Prüfwerkzeuge: Vorschau ist gezeichnet
  }, 150);
}
function planErgebnis(r) {
  rueckgaengigZeigen(r);                                    // nichts geändert (rueckgaengig null): keine Leiste
  zeigen();
}
async function planEintragen() {
  try {
    const r = await api("POST", ...planAnfrage(false));
    planVon = planBis = planAttest = ""; planAngespart = 0; blattZuOhneFrage(); planErgebnis(r);
  } catch (e) { kastenFehler($("#pl-fehler"), e.message); }
}
function planZuruecksetzen() { planVon = planBis = planAttest = ""; planArt = planArt === PLAN_KRANK ? PLAN_KRANK : "urlaub"; planAngespart = 0; return planBlattZeichnen(); }
// ---- bausteine/quote_ampel.js ----
"use strict";
const QUOTE_AMPEL_PFAD = "/quote/ampel";
const QUOTE_AMPEL_TAKT = 60000;                  // bei laufender Uhr je Minute neu fragen: der Dienst kennt die Uhr und rechnet sie mit
const QUOTE_AMPEL_ARTEN = {
  monat: {bis: "Monatsende", rest: "in diesem Monat"},
  jahr: {bis: "31.12.", rest: "in diesem Jahr"},
};
const QA_SVG = inhalt => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${inhalt}</svg>`;
const QUOTE_AMPEL_STUFEN = {
  gruen: {zeichen: QA_SVG('<circle cx="12" cy="12" r="9"/><path d="m8 12.5 3 3 5-6"/>'), wort: "Im Rahmen"},
  gelb: {zeichen: QA_SVG('<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.2v.3"/>'), wort: "Büro-Zeit nötig"},
  rot: {zeichen: QA_SVG('<path d="M8.3 3h7.4L21 8.3v7.4L15.7 21H8.3L3 15.7V8.3z"/><path d="m9 9 6 6M15 9l-6 6"/>'), wort: "Nicht zu halten"},
};

const quoteAmpelPfad = (jahr, monat) => jahr === heute.getFullYear() && monat === heute.getMonth() + 1 ? QUOTE_AMPEL_PFAD : `${QUOTE_AMPEL_PFAD}/${jahr}/${monat}`;
async function quoteAmpelLaden(jahr, monat) {
  if (einOrt()) return null;
  const a = await api("GET", quoteAmpelPfad(jahr, monat)).catch(() => null);
  return a ? {...a, zeitraum: `${jahr}/${monat}`} : null;
}
const quoteAmpelWahl = (a, art) => {
  const e = art === "jahr" ? a?.jahr : a;
  return e && QUOTE_AMPEL_STUFEN[e.stufe] ? e : null;
};
function quoteAmpelSatz(e, art) {
  const noetig = esc(e.noetig), grenze = esc(e.grenze), {bis, rest} = QUOTE_AMPEL_ARTEN[art];
  if (e.stufe === "rot") return e.geplant_min ? `Auch mit Büro an allen restlichen Tagen über ${grenze} % HO` : `Über ${grenze} % HO, keine Arbeitstage mehr ${rest}`;
  return e.stufe === "gelb" ? `Bis ${bis} noch ${noetig} Std. im Büro nötig` : "Keine Büro-Zeit mehr nötig";
}
const quoteAmpelWert = e => `${QUOTE_AMPEL_STUFEN[e.stufe].zeichen}<span>${QUOTE_AMPEL_STUFEN[e.stufe].wort}</span>`;
const quoteAmpelMerkmale = (a, art) => `data-ampel="${art}" data-zeitraum="${a.zeitraum}"`;
function quoteAmpelHtml(a, art = "monat") {
  const e = quoteAmpelWahl(a, art);
  return e ? `<div class="quote-ampel ampel-${e.stufe}" ${quoteAmpelMerkmale(a, art)}><b class="qa-wert">${quoteAmpelWert(e)}</b><small class="qa-satz">${quoteAmpelSatz(e, art)}</small></div>` : "";
}
const LIVE_FOKUS = "[data-d], tr.klick, summary, a[href], button, [tabindex]";   // was in den live geschriebenen Teilen den Fokus haben kann
let quoteLiveStand = null;                      // {zeitraum, qa, teile, zuletzt} der gezeichneten Seite; null, wenn sie nichts live zeigt
function quoteLiveSetzen(jahr, monat, qa, teile) {
  quoteLiveStand = teile ? {zeitraum: [jahr, monat], qa, teile, zuletzt: Object.fromEntries(Object.entries(teile(qa)).map(([k, [, html]]) => [k, html]))} : null;
}
function liveSchreiben(e, html, aussen) {
  const rahmen = e.parentElement, a = document.activeElement, fokus = !!a && e.contains(a), platz = fokus ? [...rahmen.children].indexOf(e) : -1;
  const tag = fokus ? a.closest("[data-d]")?.dataset.d : undefined, stelle = fokus ? [...e.querySelectorAll(LIVE_FOKUS)].indexOf(a) : -1;
  if (aussen) e.outerHTML = html; else e.innerHTML = html;
  beschriften(rahmen);
  if (!fokus) return;
  const neu = aussen ? (html ? rahmen.children[platz] : null) : e;
  const ziel = tag ? [...rahmen.querySelectorAll("[data-d]")].find(x => x.dataset.d === tag) : stelle >= 0 ? neu?.querySelectorAll(LIVE_FOKUS)[stelle] : neu;
  ziel?.focus({preventScroll: true});
}
function quoteLiveZeichnen(minute) {
  const s = quoteLiveStand;
  if (!s || (minute !== undefined && minute === s.minute)) return;
  s.minute = minute;
  for (const [k, [wahl, html, aussen]] of Object.entries(s.teile(s.qa))) {
    const e = $(wahl);
    if (!e || s.zuletzt[k] === html) continue;
    liveSchreiben(e, html, aussen);
    s.zuletzt[k] = html;
  }
}
async function quoteAmpelLaufend(immer = false) {
  const s = quoteLiveStand;
  if (document.hidden || einOrt() || !s || !(immer || stempelHeute())) return;
  const qa = await quoteAmpelLaden(...s.zeitraum);
  if (!qa || quoteLiveStand !== s) return;
  s.qa = qa;
  quoteLiveZeichnen();                           // ohne Minute: die neue Antwort zeichnet immer
}
function quoteLiveSumme(basis, karte, plus, feld = "summe") {
  if (!karte && !plus) return basis;
  const ist = basis[feld].ist_soll_min + plus;
  return {...basis, rot: karte ? karte.rot : basis.rot, [feld]: {...(karte?.[feld] || basis[feld]), ist_soll_min: ist},
    text: {...(karte?.text || basis.text), ist: plus ? zeitText(ist) : basis.text.ist}};
}
// ---- bausteine/reiter.js ----
"use strict";
const REITER_ID = "reiter-";
function reiterZeichnen(seite) {
  const leiste = $("#reiter"), [b] = bereichVon(seite), reiter = reiterSichtbar(b);
  const kennung = b + ":" + reiter.map(([s]) => s).join(",");
  if (reiter.length < 2) { leiste.hidden = true; leiste.innerHTML = ""; leiste.dataset.kennung = ""; return; }
  if (leiste.dataset.kennung !== kennung) {
    leiste.innerHTML = reiter.map(([s, text]) => `<button type="button" role="tab" id="${REITER_ID}${s}" aria-controls="reiter-inhalt">${text}</button>`).join("");
    leiste.dataset.kennung = kennung;
  }
  leiste.setAttribute("aria-label", bereichName(b));
  leiste.hidden = false;
  leiste.querySelectorAll("[role=tab]").forEach(k => {
    const an = k.id === REITER_ID + seite;
    k.setAttribute("aria-selected", an); k.tabIndex = an ? 0 : -1; k.classList.toggle("on", an);
  });
}
function reiterHuelle(html) {
  const leiste = $("#reiter");
  return leiste.hidden ? html : `<div role="tabpanel" id="reiter-inhalt" aria-labelledby="${leiste.querySelector("[aria-selected=true]")?.id || ""}">${html}</div>`;
}
function reiterWaehlen(knopf) {
  if (knopf.getAttribute("aria-selected") === "true") return;
  const seite = knopf.id.slice(REITER_ID.length);
  REITER_ZULETZT[bereichVon(seite)[0]] = seite;
  location.hash = seitenAdresse(seite);
}
function reiterKlick(e) {
  const knopf = e.target.closest("[role=tab]");
  if (knopf) reiterWaehlen(knopf);
}
function reiterTaste(e) {
  const reiter = [...$("#reiter").querySelectorAll("[role=tab]")], i = reiter.indexOf(document.activeElement);
  if (i < 0) return;
  const ziel = {ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: reiter.length - 1}[e.key];
  if (ziel !== undefined) reiter[(ziel + reiter.length) % reiter.length].focus();
  else if (e.key === "Enter" || e.key === " ") reiterWaehlen(reiter[i]);
  else return;
  e.preventDefault(); e.stopPropagation();
}
// ---- bausteine/rueckgaengig.js ----
"use strict";
const RUECK_MS = 15000, RUECK_NACH_MS = 5000, RUECK_NACH_BLATT_MS = 15000, RUECK_HOECHSTENS_MS = 55000;
const RUECK_LUFT = 8;                                                     // px zwischen einem frei gerollten Tag und der Leiste
const RUECK_ANSAGE_TOUCH = "Rückgängig über den Knopf „Rückgängig“ möglich.";
const RUECK_ANSAGE = "Rückgängig mit Strg+Z möglich.", RUECK_ABGELAUFEN = "Rückgängig ist abgelaufen.", RUECK_GEMACHT = "Rückgängig gemacht.";
const RUECK_KORB = "Papierkorb öffnen";                                 // U12: nach Leeren und Löschen der Weg zu „Gelöschte Tage (Papierkorb)“, steht neben Rückgängig
const rueckAnsage = () => window.matchMedia?.("(any-pointer: fine)").matches ? RUECK_ANSAGE : RUECK_ANSAGE_TOUCH;
let rueckId = null, rueckUhr = null, rueckEnde = 0, rueckBeobachter = null;

function rueckgaengigZeigen(antwort, text, korb = false) {
  if (!antwort?.rueckgaengig) return false;
  rueckSchliessen(false);
  const leiste = $("#rueck"), t = document.createElement("span"), sr = document.createElement("span"), knopf = document.createElement("button");
  t.textContent = festText(text || antwort.rueckgaengig.text);                 // „08:00 bis 10:30 Uhr“, „02:00 Std.“ je eine Zeile
  sr.className = "sr"; sr.textContent = " " + rueckAnsage();
  knopf.type = "button"; knopf.className = "leise"; knopf.dataset.klick = "rueckgaengig"; knopf.textContent = "Rückgängig";
  leiste.hidden = false;                                                  // erst sichtbar, dann der Text: sonst sagt VoiceOver ihn nicht immer an
  rueckId = antwort.rueckgaengig.id; rueckEnde = Date.now() + RUECK_HOECHSTENS_MS;
  const teile = korb && !navWeg("sicherung") ? [t, sr, rueckKorbLink(), knopf] : [t, sr, knopf];
  const id = rueckId; requestAnimationFrame(() => { if (rueckId === id) leiste.replaceChildren(...teile); });
  rueckHoeheVerfolgen(leiste);
  rueckWarten(RUECK_MS);
  return true;
}
function rueckKorbLink() {
  const a = document.createElement("a");
  a.href = "#/sicherung"; a.className = "rueck-korb"; a.textContent = RUECK_KORB;
  return a;
}
function rueckHoeheVerfolgen(leiste) {
  rueckBeobachter ??= new ResizeObserver(() => leiste.hidden ? document.body.style.removeProperty("--rueck-h") : document.body.style.setProperty("--rueck-h", leiste.offsetHeight + "px"));
  rueckBeobachter.observe(leiste);
}
function rueckWarten(ms) {
  clearTimeout(rueckUhr);
  rueckUhr = setTimeout(() => {
    if (Date.now() >= rueckEnde) { rueckSchliessen(true); toast(RUECK_ABGELAUFEN); return; }
    if (blattOffen()) { rueckWarten(rueckEnde - Date.now()); return; }
    if ($("#rueck").matches(":hover, :focus-within")) rueckWarten(Math.min(RUECK_NACH_MS, rueckEnde - Date.now()));
    else rueckSchliessen(true);
  }, ms);
}
function rueckNachBlatt() { if (rueckId) rueckWarten(Math.min(RUECK_NACH_BLATT_MS, rueckEnde - Date.now())); }
function rueckSchliessen(melden) {
  clearTimeout(rueckUhr);
  const id = rueckId;
  rueckId = null; $("#rueck").hidden = true; $("#rueck").replaceChildren();
  return melden && id ? api("POST", "/rueckgaengig/ende", {id}).catch(() => {}) : Promise.resolve();
}
function rueckFreiRollen(...elemente) {
  if (document.body.dataset.design !== "handy") return;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const leiste = $("#rueck"), da = elemente.filter(e => e?.isConnected);
    if (!da.length || leiste.hidden) return;
    const ueber = Math.max(...da.map(e => e.getBoundingClientRect().bottom)) + RUECK_LUFT - leiste.getBoundingClientRect().top;
    if (ueber > 0) scrollBy(0, ueber);
  }));
}
async function rueckgaengig() {
  const id = rueckId;
  if (!id) return;
  rueckSchliessen(false);
  try { await api("POST", "/rueckgaengig", {id}); }
  catch (e) { toastFehler(e.message); return; }
  toast(RUECK_GEMACHT);
  if (seitenName() !== "start") await stempelLaden();                          // der Live-Stand holt die Uhr in zeigen() selbst
  await zeigen();
  const s = $("#tag-daneben");
  if (zeitDaneben() && !s.hidden) await tagBearbeiten(s.dataset.d);              // die Spalte zeigt den zurückgestellten Stand
  [...document.querySelectorAll(`#inhalt [data-d="${zeitDatum}"]`)].find(e => e.offsetParent)?.focus({preventScroll: true});
}
function rueckTaste(e) {
  if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== "z" || $("#rueck").hidden || blattOffen()) return false;
  e.preventDefault(); rueckgaengig();
  return true;
}
// ---- bausteine/tagblatt.js ----
"use strict";
const SCHNELLWAHL = [["ho", "Homeoffice", "ho"], ["dst", "Büro", "ds"], ["krank", "Krank", "a-krank"]];
const SCHNELL_ORT = ["ho", "dst"];
const KRANK_ARTEN = ["krank", "krank_attest"];   // wie regeln.KRANK: Kranktage (Schnellwahl „Krank“, Attest-Zeile, Attest der Seite Krank)
const ART_MIT_ZEIT = ["", "krank_dienst"];   // Arten mit gearbeiteter Zeit; alle übrigen sind ganze Tage
const KD_AUFGEFUELLT = "Krank im Dienst aufgefüllt";   // Wortwahl der Auffüllung in Zeile, Formular und Kachel (Kachel und Monat mit „davon“ davor)
const TAG_LEEREN = "Tag leeren", TAG_SCHLIESSEN = "Schließen";
const zaehltNichtSatz = grund => `Zählt nicht: ${grund}.`;
const zaehltNichtHinweis = grund => `${zaehltNichtSatz(grund)} Bitte ändern oder leeren.`;
const KEIN_WERKTAG = "kein Werktag";
const ALTER_TAG_HINWEIS = zaehltNichtHinweis(KEIN_WERKTAG), ALTER_TAG_KNOPF = "Ändern oder leeren";
const ohneStundenHinweis = name => zaehltNichtHinweis(esc(name));
const alterTagHinweis = z => z.kein_werktag ? ALTER_TAG_HINWEIS : (z.ohne_stunden_urlaub ? ohneStundenHinweis(z.ohne_stunden_urlaub) : "");
const alterTagGrund = z => z.kein_werktag ? KEIN_WERKTAG : (z.ohne_stunden_urlaub || "");
const ALTER_TAG_ZEICHEN = "!";
const alterTagLegende = tage => [...new Set(tage.filter(alterTagHinweis).map(alterTagGrund))].map(g => `<span><b>${ALTER_TAG_ZEICHEN}</b> zählt nicht: ${esc(g)}</span>`);
const KD_SATZ = "Die fehlende Zeit bis zur Sollzeit des Tages füllt die App auf. Für die Quote zählt nur die gearbeitete Zeit.";
function tagblattUnter(z, heuteIso) {
  const soll = z.soll_konto_min ?? z.arbeit_min ?? 0, ist = z.ist_soll_min || 0, saldoMin = z.saldo_konto_min ?? z.saldo_min ?? 0;
  if (!soll && !ist) return "";
  const saldo = soll && z.datum <= heuteIso ? ` · Saldo <span class="saldo ${saldoKlasse(saldoMin)}">${zeitText(saldoMin, true)}</span>` : "";
  return `Soll ${zeitText(soll)} · Ist ${zeitText(ist)}${saldo}`;
}
const ZEHN_STUNDEN_MIN = 600;          // vor KAPPZEIT_AB gilt die feste Grenze von 10 Stunden (wie regeln.MAX_TAG_MIN)
const TAG_FEHLER_FELD = [["Block", "#e-liste input"], ["Die Blöcke", "#e-liste input"], ["Kommen und Gehen", "#e-kommen"],["Mehr Homeoffice", "#e-ho"], ["Mehr als ", "#e-frei"], ["Konto", "#e-konto"],
  ["In der ", "#e-art"], ["Im ", "#e-art"], ["In einem ", "#e-art"], ["Stunden Dienstbefreiung", "#e-befreit"]];   // Sperre „… wird kein Urlaub gebraucht“ (regeln.ABSCHNITT_IM) betrifft die Art
const TAG_ZEITFELDER = "#e-ho, #e-dst, #e-befreit, #e-kommen, #e-gehen, #e-pause, #e-hv, #e-hb, #e-dv, #e-db, #e-liste input";
const pauseVonHand = f => !!f.value && (!!f.dataset.eigen || dauerNorm(f.value) !== f.dataset.regel);
const befreitZeileHtml = z => `<div id="befreit-zeile"${z.befreit_eingetragen ? "" : md("dienstbefreiung")}><label for="e-befreit">${BEFREIT_NAME} <small>${befreitEtikett()}</small></label><input id="e-befreit" data-zeit="stunden" inputmode="numeric" placeholder="hh:mm" value="${z.befreit_eingetragen ? hhmm(z.befreit_eingetragen) : ""}"></div>`;
const befreitEtikett = () => `(Stunden frei vom Dienst; zählen im Ist${["grenze", "ohne"].includes(hoModus()) ? ", nicht in der Quote" : ""})`;
const schnellwahlAn = a => SCHNELL_ORT.includes(a) ? !einOrt() || einOrt() === a : artAn(a);
function schnellwahlHtml(offen) {
  const knoepfe = SCHNELLWAHL.filter(([a]) => schnellwahlAn(a)).map(([a, t, p]) => `<button type="button" data-schnell="${a}" aria-pressed="false"><i class="p ${p}" aria-hidden="true"></i>${t}</button>`);
  return `<div class="schnellwahl" role="group" aria-label="Art wählen">${knoepfe.join("")}<button type="button" class="leise" data-schnell="mehr" aria-expanded="${!!offen}" aria-controls="e-mehr">Mehr</button></div>`;
}
const mehrOffen = art => !!art && !KRANK_ARTEN.includes(art);
const schnellGewaehlt = (art, ort) => KRANK_ARTEN.includes(art) ? "krank" : art ? "" : ort;
function schnellVorbelegung(art, f, soll, attest) {
  if (!SCHNELL_ORT.includes(art)) return {ho: "", dst: "", art: art === "krank" && attest ? "krank_attest" : art, uhrLeeren: true};
  const anderer = art === "ho" ? "dst" : "ho";
  if (f.uhr || (f.ho && f.dst)) return {ho: f.ho, dst: f.dst, art: ""};
  return {[art]: f.ho || f.dst || (soll > 0 ? hhmm(soll) : ""), [anderer]: "", art: ""};
}
function freigabeNoetig(datum, summe, gesetzt) {
  const grenze = freigabeGrenze(datum);
  return !!gesetzt || (!!grenze && summe >= grenze);
}
function freigabeGrenze(datum) { return datum < KAPPZEIT_AB ? ZEHN_STUNDEN_MIN : kappRegeln(datum)[1]; }
function freigabeText(datum) {
  const g = freigabeGrenze(datum) || ZEHN_STUNDEN_MIN, h = Math.floor(g / 60), m = g % 60;
  return `Über ${m ? `${h}:${String(m).padStart(2, "0")}` : h} Stunden freigegeben`;
}
const BLOCK_ORTE = [["ho", "Homeoffice"], ["dst", "Büro"]];
const BLOCK_ZEIT_FEHLER = "Bei jedem Block muss „Gehen“ nach „Kommen“ liegen";
const BLOCK_NACHT_BEISPIEL = " (nach Mitternacht zum Beispiel 26:00).";
const blockEndeAmTag = () => `, spätestens um 23:59. Über Mitternacht unter ${weg("einstellungen", "arbeitszeit")} erlauben.`;   // Weg erst beim Aufruf: am Handy mit „Menü“
const BLOCK_TAG_MIN = 1440;   // Minuten eines Tages: ab hier liegt „Gehen“ nach Mitternacht
const BLOCK_PAUSE_FEHLER = "Die Pause von Hand ist länger als ein Block.";
const BLOCK_DAUER_FEHLER = "Stunden ohne Uhrzeit: 00:01 bis 23:59 (hh:mm).";
const BLOCK_PAUSE_FEHLER_FORM = "Die Pause von Hand bitte als hh:mm eintragen (zum Beispiel 00:30) oder leer lassen.", BLOCK_PAUSE_FORM = /^\d{1,2}:[0-5]\d$/;   // minuten() gäbe für Unlesbares 0 (= keine Pflichtpause)
const blockPauseLesbar = t => !t || BLOCK_PAUSE_FORM.test(t);
function bloeckeRechnen(liste, datum = "", freigabe = false) {
  const ohne = liste.filter(x => "dauer" in x);
  if (ohne.some(x => !(minuten(x.dauer) > 0 && minuten(x.dauer) < BLOCK_TAG_MIN))) return {fehler: BLOCK_DAUER_FEHLER};
  if (!liste.every(x => blockPauseLesbar(x.pause))) return {fehler: BLOCK_PAUSE_FEHLER_FORM};
  const b = liste.filter(x => !("dauer" in x)).map(x => ({...x, k: minuten(x.kommen), g: minuten(x.gehen), p: handEintrag(x.pause)})).sort((a, c) => a.k - c.k);
  const nachts = !!KONFIG.stempel_mitternacht, grenze = nachts ? Infinity : BLOCK_TAG_MIN;
  const sprung = ACHSE_TAGE[datum], ohneUmstellung = !datum || !sprung || sprung[0] >= BLOCK_TAG_MIN;   // der Tag davor trägt den Sprung der Nacht (nach 24:00): er zählt noch als gewöhnlicher Tag
  if (b.some(x => !x.kommen || !x.gehen || x.k >= BLOCK_TAG_MIN || (ohneUmstellung && x.g <= x.k) || x.g >= grenze)) return {fehler: BLOCK_ZEIT_FEHLER + (nachts ? BLOCK_NACHT_BEISPIEL : blockEndeAmTag())};
  const ueber = ohneUmstellung ? b.findIndex((x, i) => i && x.k < b[i - 1].g) : -1;
  if (ueber > 0) { const [a, c] = [b[ueber - 1], b[ueber]]; return {fehler: `Die Blöcke ${a.kommen}–${a.gehen} und ${c.kommen}–${c.gehen} überschneiden sich.`}; }
  if (ohneUmstellung && b.some(x => x.p > x.g - x.k)) return {fehler: BLOCK_PAUSE_FEHLER};
  const ohneMin = art => ohne.reduce((s, x) => s + (!art || x.art === art ? minuten(x.dauer) : 0), 0);
  const {kapp, pause} = tagRechnen(b, ohneMin(), datum, freigabe), ort = art => b.reduce((s, x) => s + (x.art === art ? x.m : 0), 0) + ohneMin(art);
  return {hoMin: ort("ho"), dstMin: ort("dst"), pause, kapp};
}
function beidesRechnen(h, d, eigen, datum = "", freigabe = false) {
  if (h[1] <= h[0] || d[1] <= d[0]) return {fehler: "Bei jedem Block muss „bis“ nach „von“ liegen."};
  const [erst, dann] = h[0] <= d[0] ? [h, d] : [d, h];
  if (dann[0] < erst[1]) return {fehler: "Homeoffice und Büro überschneiden sich."};
  const luecke = dann[0] - erst[1], hand = eigen ?? luecke;
  if (hand < luecke) return {fehler: `Die Pause muss mindestens die Zeit zwischen den Blöcken sein (${zeitText(luecke)}).`};
  if (hand - luecke >= dann[1] - dann[0]) return {fehler: "Die Pause ist länger als ein Block."};
  const aus = eigen === 0 ? PAUSE_AUS : null;          // ausdrücklich 0 wie der Dienst (stempel.hand_eintrag): keine Pflichtpause
  const spanne = {k: erst[0], g: dann[1], p: aus ?? hand}, {kapp, pause} = tagRechnen([spanne], 0, datum, freigabe);
  const zwei = [{k: erst[0], g: erst[1], p: aus ?? 0}, {k: dann[0], g: dann[1], p: aus ?? hand - luecke}];
  tagRechnen(zwei, 0, datum, freigabe);
  const hoMin = Math.min(zwei[dann === h ? 1 : 0].m, spanne.m);
  return {kommen: hhmm(spanne.k), gehen: hhmm(spanne.g), pause, hoMin, dstMin: spanne.m - hoMin, kapp};
}
function bloeckeAusTag(z) {
  return (z.eintraege || []).map(e => e.kommen ? {art: e.art, kommen: e.kommen, gehen: e.gehen, pause: e.hand || "", ...(e.echt ? {echt: e.echt} : {})} : {art: e.art, dauer: hhmm(dauerMinuten(e.dauer))});
}
function blockZeileHtml(b, i, vor = "e") {
  const id = `${vor}-b${i}`;
  const ort = einOrt() ? "" : `<div><label for="${id}-art">Ort</label><select id="${id}-art" data-feld="art">${BLOCK_ORTE.map(([k, t]) => `<option value="${k}"${k === b.art ? " selected" : ""}>${t}</option>`).join("")}</select></div>`;
  const feld = (f, name, platz) => `<div><label for="${id}-${f}">${name}</label><input id="${id}-${f}" data-feld="${f}" data-zeit="${f === "kommen" || f === "gehen" ? "uhr" : f === "dauer" ? "stunden" : "dauer"}" inputmode="numeric" placeholder="${platz}" value="${esc(b[f] || "")}"></div>`;
  const felder = "dauer" in b ? feld("dauer", "Stunden ohne Uhrzeit", "02:00") : feld("kommen", "Kommen", "07:30") + feld("gehen", "Gehen", "12:00") + feld("pause", "Pause", "Regel");
  const echt = b.echt ? ` data-echt="${b.echt.join(",")},${esc(b.kommen)},${esc(b.gehen)}"` : "";   // echte Minuten am Tag einer Zeitumstellung (aufAchse)
  return `<div class="e-block" role="group" aria-label="Block ${i + 1}"${echt}><div class="e-kopf">${ort}<button type="button" class="leise gef" data-weg="${i}" aria-label="Block ${i + 1} löschen">Löschen</button></div>
    <div class="reihe">${felder}</div></div>`;
}
function blockLesen(r) {
  const f = n => r.querySelector(`[data-feld="${n}"]`), art = f("art")?.value || einOrt() || "ho";
  if (f("dauer")) return {art, dauer: feldWert(f("dauer"))};
  const b = {art, kommen: feldWert(f("kommen")), gehen: feldWert(f("gehen")), pause: feldWert(f("pause"))};
  const [k, g, kommen, gehen] = (r.dataset?.echt || "").split(",");          // die echten Minuten gelten nur, solange die Uhrzeiten unverändert sind
  return kommen && kommen === b.kommen && gehen === b.gehen ? {...b, echt: [+k, +g]} : b;
}
let nachtragTage = null;                       // gemerkte fehlende Tage (ISO) oder null; gilt nur für das nächste Öffnen
const NACHTRAG_KNOPF = "Speichern und weiter";            // kurz: steht im Fuß des Blatts in einer Zeile (Fund D5); das Ziel nennt der Name
const NACHTRAG_ZIEL = "zum nächsten fehlenden Tag";
const NACHTRAG_ADRESSE = /^#\/tag\/\d{4}-\d{2}-\d{2}\/bearbeiten$/;   // nur auf dem Weg zum Öffnen eines Tages gilt der Merker noch
const nachtragVergessen = adresse => { if (!NACHTRAG_ADRESSE.test(adresse)) nachtragTage = null; };
const nachtragKnopf = rest => rest.length ? `<button type="button" id="e-weiter" aria-label="${NACHTRAG_KNOPF} (noch ${rest.length}), ${NACHTRAG_ZIEL}">${NACHTRAG_KNOPF} (noch ${rest.length})</button>` : "";
const nachtragNaechster = (rest, datum) => rest.find(t => t > datum) || rest[0];
function nachtragNehmen(datum) {
  const liste = nachtragTage || [];
  nachtragTage = null;
  return liste.includes(datum) ? liste.filter(t => t !== datum) : [];
}
const NACHTRAG_PFAD = "/zutun/fehlend";
const NACHTRAG_TAG = /^\d{4}-\d{2}-\d{2}$/;              // nur so wird ein Wert Teil der Adresse #/tag/<datum>/bearbeiten
const nachtragLaden = datum => api("GET", NACHTRAG_PFAD).then(r => (r?.tage || []).filter(t => typeof t === "string" && NACHTRAG_TAG.test(t) && t !== datum), () => []);
function nachtragWeiter(datum, rest) {
  nachtragTage = rest;
  location.hash = `#/tag/${nachtragNaechster(rest, datum)}/bearbeiten`;
}
const TAG_VOR = "Vortag", TAG_NACH = "Folgetag";
function blaetternHtml(datum) {
  return blaetterKnopf(datum, -1, "e-vor", TAG_VOR, "‹") + blaetterKnopf(datum, 1, "e-nach", TAG_NACH, "›");
}
function blaetterKnopf(datum, r, id, name, zeichen) {
  const folgetag = de(zeitBlaetternDatum("tag", datum, r));
  return `<button type="button" class="blatt-kopf-knopf" id="${esc(id)}" aria-label="${esc(name)}: ${esc(folgetag)}">${esc(zeichen)}</button>`;
}
function spalteLeisteMessen([{target}]) {
  const karte = target.parentElement.style, hoehe = Math.ceil(target.getBoundingClientRect().height) + "px";
  if (hoehe !== karte.getPropertyValue("--leiste-hoehe")) requestAnimationFrame(() => karte.setProperty("--leiste-hoehe", hoehe));
}
let spalteLeiste = null;                                 // Beobachter für spalteLeisteMessen, erst beim ersten Öffnen der Spalte angelegt
async function tagBlaettern(datum, r) {
  if (blattWache && !(await zeitVerwerfenFrage(datum))) return;
  const neu = zeitBlaetternDatum("tag", datum, r);
  if (hashTeile()[0] !== "tag") { await tagBearbeiten(neu); formularFokus(); return; }
  blattZuOhneFrage();
  location.hash = "#/tag/" + neu + "/bearbeiten";
}
function nachtragKnopfNachreichen(restLaden, ok, datum, speichern) {
  restLaden.then(rest => {
    if (!rest.length) return;
    if (ok.nextElementSibling?.id !== "e-weiter") ok.insertAdjacentHTML("afterend", nachtragKnopf(rest));
    ok.nextElementSibling.onclick = gesperrt(async () => { if (await speichern()) nachtragWeiter(datum, rest); });
  });
}
function tagArtOptionen(z) {
  return Object.entries(ARTEN).filter(([k]) => (artAn(k) || z.art === k) && (k !== "familientag" || z.art === "familientag" || window.famAktiv) && (k !== "freizeit" || z.art === "freizeit" || !z.frei)).map(([k, v]) => `<option value="${k}" ${z.art === k ? "selected" : ""}>${v}</option>`).join("");
}
function tagFormularHtml(z, datum, ziel, nachtrag) {
  const optArt = tagArtOptionen(z);
  const mehr = mehrOffen(z.art);
  const leeren = `<button type="button" class="leise gef knopf-weg${ziel ? "" : " ueber"}" id="e-leer">${TAG_LEEREN}</button>`;
  const unter = tagblattUnter(z, zeitHeuteIso());
  return `<h3>${z.wt} ${esc(de(datum))}</h3>${unter ? `<p class="blatt-unter">${unter}</p>` : ""}${ziel ? "" : blaetternHtml(datum)}${alterTagHinweis(z) ? `<div class="fehler" role="status">${alterTagHinweis(z)}</div>` : ""}${z.feiertag ? `<div class="hinweis">${esc(z.feiertag)}</div>` : ""}${z.frei ? `<p class="hinweis">Arbeitszeit an diesem freien Tag kommt aufs <b>Freizeitkonto</b>, nicht in die Gleitzeit.</p>` : ""}
    <section class="tb-karte" aria-labelledby="e-art-titel"><h4 id="e-art-titel">Art des Tages</h4>
    ${schnellwahlHtml(mehr)}
    <div id="e-mehr"${mehr ? "" : " hidden"}><label for="e-art">Weitere Arten</label><select id="e-art">${optArt}</select></div>
    <div id="ur-minus-zeile"></div>
    <div id="kd-hinweis" hidden><p class="hinweis">${KD_SATZ}</p>${z.aufgefuellt_min > 0 ? `<p class="hinweis">${KD_AUFGEFUELLT} ${esc(z.aufgefuellt)} Std.</p>` : ""}</div>
    <div id="attest-zeile" data-stil="display:none"><label for="e-attest">Attest abgegeben am <small>(gilt für alle zusammenhängenden Kranktage; Datum löschen entfernt es für die ganze Folge)</small></label><input id="e-attest" type="date" value="${esc(z.attest || "")}"></div>
    <div id="konto-zeile" data-stil="display:none"><label for="e-konto">Konto (Angesparter Urlaub)</label><select id="e-konto"></select></div></section>
    <section class="tb-karte" aria-labelledby="e-zeiten-titel"><h4 id="e-zeiten-titel">Zeiten</h4>
    <details class="auf e-tages" open><summary>Tageserfassung</summary>
    <div class="reihe"><div${ortVersteckt("ho", z.ho)}><label for="e-ho">Stunden HO</label><input id="e-ho" data-zeit="stunden" inputmode="numeric" placeholder="hh:mm" value="${esc(z.ho)}"></div>
    <div${ortVersteckt("dst", z.dst)}><label for="e-dst">Stunden Büro</label><input id="e-dst" data-zeit="stunden" inputmode="numeric" placeholder="hh:mm" value="${esc(z.dst)}"></div></div></details>
    <details class="auf" id="e-einzel" ${z.kommen || z.eintraege?.length ? "open" : ""}><summary>Einzelerfassung</summary>
      <div id="e-klassisch">${einOrt() ? festerOrt("e-ort") : `<label id="e-ort-titel">Wo?</label>${segHtml([["ho", "Homeoffice"], ["dst", "Büro"], ["beides", "Beides"]], z.ho && z.dst ? "beides" : z.dst ? "dst" : "ho", {id: "e-ort", beschriftet: "e-ort-titel"})}`}
      <div id="e-bloecke" data-stil="display:none"><div class="reihe"><div><label for="e-hv">Homeoffice von</label><input id="e-hv" data-zeit="uhr" inputmode="numeric" placeholder="07:30"></div><div><label for="e-hb">Homeoffice bis</label><input id="e-hb" data-zeit="uhr" inputmode="numeric" placeholder="11:00"></div></div>
      <div class="reihe"><div><label for="e-dv">Büro von</label><input id="e-dv" data-zeit="uhr" inputmode="numeric" placeholder="12:00"></div><div><label for="e-db">Büro bis</label><input id="e-db" data-zeit="uhr" inputmode="numeric" placeholder="16:00"></div></div></div>
      <div class="reihe"><div class="e-kg-feld"><label for="e-kommen">Kommen</label><input id="e-kommen" data-zeit="uhr" inputmode="numeric" placeholder="07:30" value="${esc(z.kommen || "")}"></div><div class="e-kg-feld"><label for="e-gehen">Gehen</label><input id="e-gehen" data-zeit="uhr" inputmode="numeric" placeholder="16:00" value="${esc(z.gehen || "")}"></div>
      <div><label for="e-pause">Pause</label><input id="e-pause" data-zeit="dauer" inputmode="numeric" placeholder="hh:mm" value="${esc(z.kommen ? z.pause_gebucht ?? z.pause : "")}" data-eigen="${z.kommen && minuten(z.pause_gebucht ?? z.pause) !== pauseAuto(minuten(z.gehen) - minuten(z.kommen)) ? 1 : ""}"></div></div></div>
      <div id="e-liste"></div><button type="button" class="leise" id="e-plus">+ Block</button>
      <div id="e-kg" class="hinweis">Die Pause wird nach der Pausenregel vorbelegt (${pausenText()}, unter ${esc(weg("einstellungen", "arbeitszeit"))} einstellbar) und lässt sich ändern.</div></details>
    ${befreitZeileHtml(z)}
    <div id="frei-zeile"${freigabeNoetig(datum, z.ist_min || 0, z.freigabe) ? "" : " hidden"}><div class="zeile"><span>${freigabeText(datum)}<br><small>sonst verfällt Arbeitszeit über der Tagesgrenze als Kappzeit</small></span><input type="checkbox" id="e-frei" ${z.freigabe ? "checked" : ""} aria-label="${freigabeText(datum)}"></div></div>
    <label for="e-notiz">Notiz</label><input id="e-notiz" value="${esc(z.notiz)}" maxlength="${NOTIZ_MAX}"></section>
    <div id="e-fehler"></div>
    ${ziel ? "" : leeren}<div class="knoepfe"><button class="prim" id="e-ok">Speichern</button>${nachtragKnopf(nachtrag)}<button id="e-zu">${ziel ? ZEIT_VERWERFEN_JA : TAG_SCHLIESSEN}</button></div>${ziel ? leeren : ""}`;
}
function uhrFelderLeeren($) {
  ["#e-kommen", "#e-gehen", "#e-pause", "#e-hv", "#e-hb", "#e-dv", "#e-db"].forEach(id => { $(id).value = ""; });
  $("#e-pause").dataset.eigen = $("#e-pause").dataset.regel = "";
}
function blocklisteBinden($, w, datum, kg, geaendert) {
  let blockModus = false;
  const blockZeilen = () => [...w.querySelectorAll(".e-block")].map(blockLesen);
  const bloeckeVoll = () => blockZeilen().filter(b => b.kommen || b.gehen || b.dauer);
  const blockHinweis = () => {
    const l = bloeckeVoll(), r = l.length ? bloeckeRechnen(l, datum, $("#e-frei").checked) : null;
    if (!r) {   // ohne ausgefüllte Zeile folgen die gesperrten Stunden der leeren Liste, sonst bliebe ein gelöschter Block als Stunden ohne Uhrzeit stehen
      $("#e-ho").value = $("#e-dst").value = "";
      $("#e-kg").textContent = "Trag je Block Kommen und Gehen ein. Die Lücke zwischen den Blöcken ist keine Pause."; return;
    }
    if (r.fehler) { $("#e-kg").innerHTML = meldung(r.fehler); return; }
    $("#e-ho").value = r.hoMin ? hhmm(r.hoMin) : ""; $("#e-dst").value = r.dstMin ? hhmm(r.dstMin) : "";
    $("#e-kg").textContent = `Arbeitszeit ${zeitText(r.hoMin + r.dstMin)} Std. in ${l.length} ${l.length === 1 ? "Block" : "Blöcken"}, Pause ${zeitText(r.pause)} (Lücken zählen an)${r.kapp ? `, Kappzeit ${zeitText(r.kapp)} Std.` : ""}`;
  };
  const blockZeigen = liste => {
    blockModus = liste.length > 0;
    $("#e-liste").innerHTML = liste.map((b, i) => blockZeileHtml(b, i)).join("");
    if (!blockModus) { $("#e-ho").value = $("#e-dst").value = ""; }
    $("#e-liste").querySelectorAll("input").forEach(e => e.onblur = kg);
    $("#e-liste").querySelectorAll("select").forEach(e => e.onchange = kg);
    $("#e-liste").querySelectorAll("[data-weg]").forEach(b => b.onclick = () => {
      const l = blockZeilen(); l.splice(+b.dataset.weg, 1); blockZeigen(l); geaendert();
      (w.querySelector(".e-block input") || $("#e-plus")).focus();
    });
    kg();
  };
  const blockAn = () => {
    const ort = artWert("e-ort"), oben = ort === "beides"
      ? [["ho", "#e-hv", "#e-hb"], ["dst", "#e-dv", "#e-db"]].map(([art, v, b]) => ({art, kommen: zeitNorm($(v).value), gehen: zeitNorm($(b).value), pause: ""})).filter(b => b.kommen)
      : $("#e-kommen").value ? [{art: ort, kommen: zeitNorm($("#e-kommen").value), gehen: zeitNorm($("#e-gehen").value), pause: $("#e-pause").dataset.eigen ? dauerNorm($("#e-pause").value) : ""}]
      : [["ho", "#e-ho"], ["dst", "#e-dst"]].map(([art, id]) => ({art, dauer: stundenNorm($(id).value)})).filter(b => minuten(b.dauer) > 0);
    uhrFelderLeeren($);
    return oben;
  };
  $("#e-plus").onclick = () => {
    const l = blockModus ? blockZeilen() : blockAn();
    blockZeigen([...l, {art: l.length ? l[l.length - 1].art : einOrt() || "ho", kommen: "", gehen: "", pause: ""}]);
    w.querySelector(`#e-b${l.length}-kommen`).focus(); geaendert();
  };
  const blockDaten = () => {
    if (!blockModus) return {};
    const liste = bloeckeVoll(), [b] = liste;
    return liste.length > 1 || b?.dauer ? {eintraege: liste} : b ? {kommen: b.kommen, gehen: b.gehen, pause: b.pause, ort: b.art} : {kommen: "", gehen: "", pause: ""};
  };
  return {aktiv: () => blockModus, hinweis: blockHinweis, zeigen: blockZeigen, an: blockAn, daten: blockDaten};
}
async function tagSpalteAuffrischen() {
  const s = document.querySelector("#tag-daneben");
  if (zeitDaneben() && s && !s.hidden && !s.dataset.geaendert) await tagBearbeiten(s.dataset.d);
}
async function tagBearbeiten(datum, neu, nachtrag = []) {
  const ziel = zeitDaneben() ? document.querySelector("#tag-daneben") : null, w = ziel || document.querySelector("#blatt-inh");
  const restLaden = nachtrag.length ? Promise.resolve(nachtrag) : nachtragLaden(datum);
  if (!ziel && document.querySelector("#tag-daneben")?.dataset.geparkt) zeitDanebenZu();   // das Blatt ersetzt eine am Handy geparkte Spalte, sonst käme deren älterer Stand am Rechner zurück
  const $ = s => w.querySelector(s);                     // alle Feldzugriffe über die Wurzel des Formulars: Spalte und Blatt stören sich nie
  let z = SEITEN_MIT_TAGEN.includes(document.body.dataset.seite) ? ((window.monatDaten || {}).tage || []).find(x => x.datum === datum) : null;   // andere Seiten (Start …) lassen window.monatDaten alt
  if (!z) {
    try { const m = await api("GET", `/monat/${+datum.slice(0, 4)}/${+datum.slice(5, 7)}`); window.famAktiv = m.familientage_aktiv; z = m.tage.find(x => x.datum === datum); }
    catch (e) { toastFehler(e.message); return; }
  }
  z = z || {datum, tag: +datum.slice(8), wt: "", ho: "", dst: "", art: "", notiz: "", konto: 0, feiertag: "", soll_zeit: "", tagessoll_zeit: ""};
  achseMerken(z);                                       // Vorschau am Tag einer Zeitumstellung auf der Achse des Dienstes
  zeigenIn(tagFormularHtml(z, datum, ziel, nachtrag));
  function zeigenIn(html) {
    if (!ziel) { blatt(html); blattWachen(() => zeitVerwerfenFrage(datum)); return; }
    ziel.innerHTML = `<div class="card">${html}</div>`; beschriften(ziel); ziel.hidden = false;
    spalteLeiste ||= new ResizeObserver(spalteLeisteMessen); spalteLeiste.disconnect(); { const leiste = ziel.querySelector(".card > .knoepfe"); if (leiste) spalteLeiste.observe(leiste); }
    ziel.dataset.d = datum; delete ziel.dataset.geaendert;
    zeitDatum = datum; zeitMarkieren();                  // auch „Heute eintragen“: gemeinsames Datum und Markierung folgen der Spalte
    ziel.oninput = () => { ziel.dataset.geaendert = 1; };
  }
  async function kontoZeigen() {
    const an = $("#e-art").value === "angespart";
    $("#konto-zeile").style.display = an ? "" : "none";
    $("#attest-zeile").style.display = KRANK_ARTEN.includes($("#e-art").value) ? "" : "none";
    $("#kd-hinweis").hidden = $("#e-art").value !== "krank_dienst";
    $("#befreit-zeile").hidden = !ART_MIT_ZEIT.includes($("#e-art").value);   // stundenweise Dienstbefreiung nur an einem Tag mit Arbeitszeit
    urlaubMinusZeigen();
    if (!an || $("#e-konto").dataset.geladen) return;
    let u; try { u = await api("GET", `/urlaub/${datum.slice(0, 4)}`); } catch (e) { toastFehler(e.message); return; }   // ohne await aufgerufen: sonst unbehandelt
    $("#e-konto").dataset.geladen = 1;
    $("#e-konto").innerHTML = `<option value="0">ältestes zuerst</option>` + u.konten.filter(k => k.nutzbar && (k.rest >= 1 || k.herkunft === z.konto))
      .map(k => `<option value="${k.herkunft}" ${k.herkunft === z.konto ? "selected" : ""}>aus ${k.herkunft}: ${komma(k.rest)} frei</option>`).join("");
  }
  let restNachher = null;
  async function urlaubMinusZeigen() {
    const zeile = $("#ur-minus-zeile");
    if ($("#e-art").value !== "urlaub") { zeile.innerHTML = ""; return; }
    try { if (restNachher === null) restNachher = Number((await api("GET", `/urlaub/${datum.slice(0, 4)}`)).rest) - (z.art === "urlaub" ? 0 : 1); }
    catch { return; }
    if ($("#e-art").value === "urlaub") zeile.innerHTML = minusHinweis({rest: restNachher});
  }
  let ortWahl = z.art ? "" : z.ho && !z.dst ? "ho" : z.dst && !z.ho ? "dst" : "";
  const knopfWahlZeigen = () => { const g = schnellGewaehlt($("#e-art").value, ortWahl); w.querySelectorAll("[data-schnell]:not([data-schnell=mehr])").forEach(b => b.setAttribute("aria-pressed", b.dataset.schnell === g)); };
  $("#e-art").onchange = () => {
    if (!ART_MIT_ZEIT.includes($("#e-art").value)) { uhrLeeren(); $("#e-ho").value = ""; $("#e-dst").value = ""; $("#e-befreit").value = ""; kg(); }
    kontoZeigen(); knopfWahlZeigen();
  };
  kontoZeigen(); knopfWahlZeigen();
  $("#e-zu").onclick = async () => { if (!ziel) blattZu(); else if (await zeitVerwerfenOk()) await tagBearbeiten(datum); };   // die Spalte fragt vor dem Zurücksetzen
  artBinden("e-ort");
  const bloecke = () => {
    const w = id => zeitNorm($(id).value), hv = w("#e-hv"), hb = w("#e-hb"), dv = w("#e-dv"), db = w("#e-db");
    if (!(hv && hb && dv && db)) return null;
    const eigen = !!$("#e-pause").dataset.eigen, pause = dauerNorm($("#e-pause").value); if (eigen && !blockPauseLesbar(pause)) return {fehler: BLOCK_PAUSE_FEHLER_FORM, eigen};
    return {...beidesRechnen([minuten(hv), minuten(hb)], [minuten(dv), minuten(db)], eigen ? minuten(pause) : null, datum, $("#e-frei").checked), eigen};
  };
  const freiPruefen = () => { if (freigabeNoetig(datum, minuten(stundenNorm($("#e-ho").value)) + minuten(stundenNorm($("#e-dst").value)), $("#e-frei").checked)) $("#frei-zeile").hidden = false; };
  const kg = () => { kgRechnen(); freiPruefen(); };
  const gehenUngueltig = an => {
    const g = $("#e-gehen");
    if (an) { g.setAttribute("aria-invalid", "true"); g.setAttribute("aria-describedby", "e-kg"); return; }
    g.removeAttribute("aria-invalid");
    if (g.getAttribute("aria-describedby") === "e-kg") g.removeAttribute("aria-describedby");
  };
  const kgRechnen = () => {
    gehenUngueltig(false);
    $("#e-klassisch").hidden = blockliste.aktiv();
    $("#e-ho").readOnly = $("#e-dst").readOnly = blockliste.aktiv();          // mit Blockliste rechnet die App die Stunden
    if (blockliste.aktiv()) { blockliste.hinweis(); return; }
    const mitBloecken = artWert("e-ort") === "beides";
    $("#e-bloecke").style.display = mitBloecken ? "" : "none";
    w.querySelectorAll(".e-kg-feld").forEach(e => e.style.display = mitBloecken ? "none" : "");
    if (mitBloecken) {
      const b = bloecke();
      if (!b) { $("#e-kg").textContent = "Trag die Zeiten im Homeoffice und im Büro ein. Die Lücke dazwischen zählt als Pause."; return; }
      if (b.fehler) { $("#e-kg").innerHTML = meldung(b.fehler); return; }
      $("#e-kommen").value = b.kommen; $("#e-gehen").value = b.gehen;
      if (!b.eigen) $("#e-pause").value = $("#e-pause").dataset.regel = hhmm(b.pause);
      $("#e-ho").value = hhmm(b.hoMin); $("#e-dst").value = hhmm(b.dstMin);
      $("#e-kg").textContent = `Arbeitszeit ${zeitText(b.hoMin + b.dstMin)} Std. (HO ${zeitText(b.hoMin)}, Büro ${zeitText(b.dstMin)}), ${b.kommen}–${b.gehen}, Pause ${zeitText(b.pause)} ${b.eigen ? "(selbst eingetragen)" : "(Lücke und Pausenregel)"}${b.kapp ? `, Kappzeit ${zeitText(b.kapp)} Std.` : ""}`;
      return;
    }
    const k = $("#e-kommen").value, g = $("#e-gehen").value;
    if (!k || !g) return;
    const block = {k: minuten(zeitNorm(k)), g: minuten(zeitNorm(g)), p: $("#e-pause").dataset.eigen ? handEintrag(dauerNorm($("#e-pause").value)) : 0};
    const spanne = block.g - block.k, eigen = !!$("#e-pause").dataset.eigen, ort = artWert("e-ort");
    const {kapp, pause} = spanne > 0 && block.p < spanne ? tagRechnen([block], 0, datum, $("#e-frei").checked) : {kapp: 0, pause: Math.max(0, block.p)}, arbeit = spanne > 0 ? block.m : 0;
    if (!eigen && spanne > 0) $("#e-pause").value = $("#e-pause").dataset.regel = hhmm(pause);
    if (spanne <= 0 || block.p >= spanne) { gehenUngueltig(true); $("#e-kg").innerHTML = meldung("„Gehen“ muss nach „Kommen“ liegen, und die Pause muss kürzer sein als die Zeit dazwischen (nach Mitternacht zum Beispiel 26:00)."); return; }
    if (ort === "ho") { $("#e-ho").value = hhmm(arbeit); $("#e-dst").value = ""; }
    else if (ort === "dst") { $("#e-dst").value = hhmm(arbeit); $("#e-ho").value = ""; }
    else $("#e-dst").value = hhmm(Math.max(0, arbeit - minuten(stundenNorm($("#e-ho").value))));
    $("#e-kg").textContent = `Arbeitszeit ${zeitText(arbeit)} Std., Pause ${zeitText(pause)} ${block.p === PAUSE_AUS ? "(selbst eingetragen: keine Pflichtpause)" : eigen ? "(selbst eingetragen, mindestens nach Pausenregel)" : "(nach Pausenregel)"}${kapp ? `, Kappzeit ${zeitText(kapp)} Std.` : ""}${ort === "beides" ? " · „Stunden HO“ ist der HO-Anteil, der Rest zählt als Büro" : ""}`;
  };
  ["#e-kommen", "#e-gehen"].forEach(id => $(id).onblur = kg);     // hh:mm schreibt feldNormieren (anlauf.js) schon davor
  $("#e-pause").onblur = e => { e.target.dataset.eigen = pauseVonHand(e.target) ? 1 : ""; kg(); };     // leeren: wieder nach Regel
  $("#e-ho").addEventListener("blur", kg);
  $("#e-dst").addEventListener("blur", freiPruefen);
  $("#e-frei").addEventListener("change", kg);
  ["#e-hv", "#e-hb", "#e-dv", "#e-db"].forEach(id => $(id).onblur = kg);
  w.querySelectorAll("#e-ort button").forEach(b => b.addEventListener("click", kg));
  const geaendert = () => w.oninput?.();                // auch Änderungen ohne Eingabe-Ereignis (Knöpfe, Blöcke) merken Spalte und Blatt
  const blockliste = blocklisteBinden($, w, datum, kg, geaendert);
  if ((z.eintraege?.length || 0) > 1 && z.eintraege.some(e => e.kommen)) { blockliste.an(); blockliste.zeigen(bloeckeAusTag(z)); } else kg();
  if (neu && (z.ho || z.dst)) { $("#e-einzel").open = true; $("#e-plus").click(); if (ziel) delete ziel.dataset.geaendert; else blattWache = null; }   // der leere Block ist weder im Blatt noch in der Spalte eine Änderung
  const senden = async (daten, text = "Gespeichert.", knopf = $("#e-ok"), korb = false) => {
    const seite = location.hash;                                           // wer währenddessen die Seite wechselt, bekommt dort keine Spalte und kein Blatt
    try {
      const r = await tagPut(datum, daten, z); if (!ziel) blattZuOhneFrage();
      rueckgaengigZeigen(r, text, korb) || toast(text); await zeigen();
      if (ziel && location.hash === seite) await tagBearbeiten(datum);   // die Spalte zeigt den gespeicherten Stand
      const tag = [...document.querySelectorAll(`#inhalt [data-d="${datum}"]`)].find(e => e.offsetParent);
      tag?.focus({preventScroll: true}); rueckFreiRollen(tag, document.querySelector("#tag-knoepfe"));   // Tastatur und Screenreader bleiben beim Tag, die Leiste verdeckt weder ihn noch seine Knöpfe
      vorBeginnFragen(r, datum);
      return true;
    } catch (e) { fehlerZeigen(e.message); formFehler($("#e-fehler"), e.message, {felder: TAG_FEHLER_FELD, zeitfelder: TAG_ZEITFELDER, knopf}); }
  };
  const fehlerZeigen = text => {
    const f = $((TAG_FEHLER_FELD.find(([anfang]) => text.startsWith(anfang)) || [])[1] || "#e-fehler");
    if (f?.closest("details")) f.closest("details").open = true;
    if (f?.closest("#frei-zeile")) $("#frei-zeile").hidden = false;
  };
  const formWerte = () => {
    let art = $("#e-art").value; const attest = $("#e-attest").value;
    if (attest && art === "krank") art = "krank_attest";
    return {ho: stundenNorm($("#e-ho").value), dst: stundenNorm($("#e-dst").value), kommen: zeitNorm($("#e-kommen").value), gehen: zeitNorm($("#e-gehen").value), pause: $("#e-pause").dataset.eigen || (artWert("e-ort") === "beides" && $("#e-kommen").value) ? dauerNorm($("#e-pause").value) : "", ort: artWert("e-ort"), art, notiz: $("#e-notiz").value, konto: +($("#e-konto").value || 0), freigabe: $("#e-frei").checked, attest: KRANK_ARTEN.includes(art) ? attest : "", befreit: ART_MIT_ZEIT.includes(art) ? stundenNorm($("#e-befreit").value) : "", ...blockliste.daten()};
  };
  $("#e-ok").onclick = gesperrt(() => senden(formWerte()));
  if (!ziel) { $("#e-vor").onclick = () => tagBlaettern(datum, -1); $("#e-nach").onclick = () => tagBlaettern(datum, 1); }
  nachtragKnopfNachreichen(restLaden, $("#e-ok"), datum, () => senden(formWerte()));
  $("#e-leer").onclick = gesperrt(() => senden({ho: "", dst: "", art: "", notiz: ""}, "Tag geleert.", $("#e-leer"), true));
  const mehrSchalten = () => {
    const auf = $("#e-mehr").hidden;
    $("#e-mehr").hidden = !auf; $('[data-schnell="mehr"]').setAttribute("aria-expanded", auf);
    if (auf) $("#e-art").focus();
  };
  const uhrLeeren = () => {
    uhrFelderLeeren($);
    if (blockliste.aktiv()) blockliste.zeigen([]);
  };
  const schnellWaehlen = art => {
    if (art === "mehr") { mehrSchalten(); return; }
    const f = {ho: stundenNorm($("#e-ho").value), dst: stundenNorm($("#e-dst").value), uhr: blockliste.aktiv() || !!$("#e-kommen").value};
    const v = schnellVorbelegung(art, f, dauerMinuten(z.tagessoll_zeit) || 0, $("#e-attest").value);   // Tagessoll, nicht Soll fürs Konto (an Urlaub 0), auch vor dem Erfassungsbeginn
    if (v.uhrLeeren) uhrLeeren();
    $("#e-art").value = v.art; $("#e-ho").value = v.ho; $("#e-dst").value = v.dst;
    if (SCHNELL_ORT.includes(art)) { ortWahl = art; if (!(f.ho && f.dst)) w.querySelector(`#e-ort button[data-v="${art}"]`)?.click(); }
    kontoZeigen(); knopfWahlZeigen(); kg(); geaendert();
  };
  w.querySelectorAll("[data-schnell]").forEach(b => b.onclick = () => schnellWaehlen(b.dataset.schnell));
}
const kappzeitZeile = t => t.kappzeit_min > 0 ? wertZeile("Kappzeit", `${esc(t.kappzeit)} <small>(${esc(t.kappzeit_grund)})</small>`, "", "zeile gr", "tag-kappzeit") : "";
const BEFREIT_GEKAPPT = "Sie zählt nur bis zum Tagessoll.";   // U19: Kappung auf Tagessoll minus Arbeit (regeln.befreit_min)
function befreitHinweis(t) {
  if (t.befreit_gekappt) return `<p class="hinweis">${BEFREIT_NAME} ${zeitText(t.befreit_min)} gezählt, ${zeitText(t.befreit_eingetragen)} eingetragen. ${BEFREIT_GEKAPPT}</p>`;
  return t.befreit_min > 0 ? `<p class="hinweis">davon ${BEFREIT_NAME} ${esc(t.befreit)}</p>` : "";
}
const VOR_ERFASSUNG = "Vor dem Erfassungsbeginn";   // Arbeitstag vor dem Beginn des Kontos (bericht._zeile vor_konto): kein Soll, aber kein freier Tag
const ohneSollName = t => t.feiertag ? t.feiertag : t.vor_konto && !t.frei ? VOR_ERFASSUNG : "Freier Tag";
function tagKarteHtml(t, vorz, titel) {
  if (!t) return "";
  const kopf = `<h2>${esc(titel)}</h2>`;
  if (t.soll_min === 0 && t.arbeit_min === 0) return `<div class="card">${kopf}${wertZeile("Ist", zeitText(t.ist_min || 0))}
    ${wertZeile(esc(ohneSollName(t)), t.freizeit ? `<span class="saldo ${vorz(t.freizeit_min)}">Freizeit ${t.freizeit}</span>` : "kein Soll")}${kappzeitZeile(t)}</div>`;
  const saldo = t.ist_soll_min - t.arbeit_min;                 // Ist mit Auffüllung bei „Krank im Dienst“ (zählt für Soll und Ist, U3a); ein Tag nach heute zählt im Kern noch nicht zum Saldo
  const zahl = (name, wert, klasse = "") => wertZeile(name, wert, klasse, "zahl");
  return `<div class="card">${kopf}<div class="tag-zahlen">${zahl("Ist", zeitText(t.ist_soll_min))}${zahl("Soll", zeitText(t.arbeit_min))}${t.zukunft ? "" : zahl("Saldo", zeitText(saldo, true), `saldo ${vorz(saldo)}`)}</div>
    ${t.aufgefuellt_min > 0 ? `<p class="hinweis">davon ${KD_AUFGEFUELLT} ${esc(t.aufgefuellt)}</p>` : ""}
    ${befreitHinweis(t)}
    ${kappzeitZeile(t)}
    ${t.art ? wertZeile("Art", ARTEN[t.art]) : ""}</div>`;
}
let tagLiveStand = null;                                             // {t, titel, einzeln} des zuletzt gezeichneten Tages, für den Sekundentakt
const tagMitLaufend = (t, m) => m > 0 ? {...t, ist_min: (t.ist_min || 0) + m, ist_soll_min: (t.ist_soll_min || 0) + m} : t;
function laufendZeileHtml(m) {
  return `<button type="button" class="tag laufend"${md("stempel")} ${kl("stempelBlatt")}><span class="dat"><i aria-hidden="true"></i></span>
    <span class="mitte"><span class="zeiten"><span class="chip ${stempelDaten.art === "ho" ? "ho" : "ds"}">${stempelOrt()} seit ${esc(stempelDaten.start_text)}</span></span>
    <span class="info">läuft<span class="sr">, Stempeluhr öffnen</span></span></span><span class="ist">${zeitText(m)}</span></button>`;
}
function tagLaufendHtml(t, titel, einzeln = false) {
  const laeuft = !!t && t.datum === zeitHeuteIso() && stempelHeute(), m = laeuft ? laufendeMinuten() : 0;
  return {karte: tagKarteHtml(tagMitLaufend(t, m), saldoKlasse, titel), zeile: laeuft ? laufendZeileHtml(Math.max(0, m - (einzeln && t.laufend_ausgleich_min || 0))) : ""};
}
function tagLaufend() {
  const k = $("#tag-karte"), z = $("#tag-laufend");
  if (!z || !tagLiveStand) return;
  const {karte, zeile} = tagLaufendHtml(tagLiveStand.t, tagLiveStand.titel, tagLiveStand.einzeln);
  if (zeile) $("#inhalt .zeit-leer")?.remove();   // Kommen auf dieser Seite: der Tag ist nicht mehr leer (zeitLeerHtml)
  if (zeile) $("#inhalt .tag.heute .leer-tag")?.remove();   // ebenso der Satz in der Zeile von heute (Uhr erst nach dem Zeichnen da, tagLeerHtml)
  if (k && k.zuletzt !== karte) { k.innerHTML = karte; k.zuletzt = karte; }
  if (z.zuletzt !== zeile) {
    const a = document.activeElement, fokus = !!a && !!a.closest("#tag-laufend");   // der Knopf wird ersetzt: Fokus von Tastatur oder Screenreader mitnehmen, nicht nach body fallen lassen
    z.innerHTML = zeile; z.zuletzt = zeile;
    const knopf = fokus && z.querySelector(".laufend");
    if (knopf) knopf.focus({preventScroll: true});
  }
}
const PROZENT_VOLL = 100;                                            // Balken voll (wie woche.PROZENT im Kern)
const WZ_ETIKETT = "Soll", PROZENT_HALB = 50;
function wochenzielHtml(z, laufend) {
  if (!z || !(Number(z.soll_min) > 0)) return "";
  const prozent = Math.min(PROZENT_VOLL, Math.max(0, Number(z.prozent) || 0)), marke = Math.min(PROZENT_VOLL, Math.max(0, Number(z.marke) || 0));
  const bisHeute = laufend ? `Soll bis heute ${esc(z.soll_heute)}` : "", text = `${esc(z.ist)} von ${esc(z.soll)}`;
  return `<div class="wz" role="progressbar" aria-label="Ist der Woche" aria-valuemin="0" aria-valuemax="${PROZENT_VOLL}" aria-valuenow="${prozent}" aria-valuetext="${text}, ${prozent} %${bisHeute ? `, ${bisHeute}` : ""}">
      <i data-stil="width:${prozent}%"></i>${bisHeute ? `<b class="wz-marke"${marke > PROZENT_HALB ? " data-rechts" : ""} data-stil="left:${marke}%"><span class="wz-etikett" aria-hidden="true">${WZ_ETIKETT}</span></b>` : ""}</div>
    ${wertZeile(text, `${prozent} %`, "", "zeile klein")}`;
}
let wocheLiveStand = null;                                           // Antwort von GET /woche der laufenden Woche, für den Sekundentakt; sonst null
function wocheMitLaufend(w, m) {
  if (!(m > 0) || !w.heute_in_woche || !uhrZaehltInWoche(w.tage)) return w;
  const z = w.wochenziel, ist = z ? z.ist_min + m : 0;
  const ziel = z && {...z, ist_min: ist, ist: zeitText(ist), prozent: Math.min(PROZENT_VOLL, Math.floor(Math.max(0, ist) * PROZENT_VOLL / z.soll_min))};   // abgerundet wie woche._anteil
  return {...w, ist_soll_min: w.ist_soll_min + m, saldo_woche_min: w.saldo_woche_min + m, wochenziel: ziel};
}
function wocheKarteHtml(w) {
  return `<h2>${w.heute_in_woche ? "Diese Woche" : `Woche ${w.kw}`}</h2>${wochenzielHtml(w.wochenziel, w.heute_in_woche)}${wertZeile("Ist", zeitText(w.ist_soll_min))}${wertZeile("Soll der ganzen Woche", zeitText(w.soll_woche_min))}
      ${wertZeile("Saldo der ganzen Woche", zeitText(w.saldo_woche_min, true), `saldo ${saldoKlasse(w.saldo_woche_min)}`)}`;
}
const WOCHENENDE = "Wochenende", FREIE_TAGE = "Freie Tage", WOCHENENDE_WT = ["Sa", "So"];
const sammelbar = (z, heuteIso) => z.frei && !z.feiertag && z.datum !== heuteIso && !tagHatEintrag(z);
function sammelZeileHtml(tage) {
  const [a, b] = [tage[0], tage.at(-1)], name = tage.every(z => WOCHENENDE_WT.includes(z.wt)) ? WOCHENENDE : FREIE_TAGE;
  return `<div class="tag frei sammel" data-d="${a.datum}" data-bis="${b.datum}" aria-label="${name}, ${a.wt} ${a.tag}. bis ${b.wt} ${b.tag}., frei"><div class="dat"><b>${a.tag}–${b.tag}</b><small>${a.wt}–${b.wt}</small></div>
      <div class="mitte"><div class="zeiten"><span class="sammel-name">${name}</span></div></div><div class="ist"></div></div>`;
}
function wocheZeilenHtml(tage, heuteIso) {
  const gruppen = [];
  for (const z of tage) {
    const letzte = gruppen.at(-1);
    if (sammelbar(z, heuteIso) && letzte?.sammel) letzte.tage.push(z); else gruppen.push({sammel: sammelbar(z, heuteIso), tage: [z]});
  }
  return gruppen.map(g => g.sammel && g.tage.length > 1 ? sammelZeileHtml(g.tage)
    : g.tage.map(z => tagZeileHtml(z, heuteIso, saldoKlasse) + (z.datum === heuteIso ? '<div id="tag-laufend"></div>' : "")).join("")).join("");
}
function wocheLaufend() {
  const k = $("#woche-karte");
  if (!k || !wocheLiveStand) return;
  const html = wocheKarteHtml(wocheMitLaufend(wocheLiveStand, laufendeMinuten()));
  if (k.zuletzt !== html) { k.innerHTML = html; k.zuletzt = html; }
}
const EINTRAG_ORT = {ho: ["ho", "HO"], dst: ["ds", "Büro"]};
const EINTRAG_OHNE_UHRZEIT = "ohne Uhrzeit";
function tagEintraegeHtml(t) {
  return (t.eintraege || []).map((e, i) => { const [klasse, ort] = EINTRAG_ORT[e.art] || EINTRAG_ORT.ho, zeit = e.kommen ? `${esc(e.kommen)}–${esc(e.gehen)}` : EINTRAG_OHNE_UHRZEIT;
    return `<button type="button" class="tag einzel" data-eintrag="${i}" aria-label="${ort} ${zeit}, ${esc(e.dauer)}. Ändern oder löschen"><span class="dat"></span><span class="mitte"><span class="zeiten"><span class="chip ${klasse}">${ort} ${zeit}</span></span>${e.pause ? `<span class="info">Pause ${esc(e.pause)}</span>` : ""}</span><span class="ist">${esc(e.dauer)}</span></button>`; }).join("");
}
const eintragNeuHtml = d => `<button type="button" class="leise eintrag-neu" ${kl("eintragNeu", d)}>+ neuer Eintrag</button>`;
async function eintragNeu(datum) {
  if (!(await zeitVerwerfenOk())) return;
  await tagBearbeiten(datum, true);
  formularFokus();
}
function eintraegeBinden(d) {
  document.querySelectorAll("#inhalt [data-eintrag]").forEach(b => b.onclick = () => eintragBearbeiten(d, +b.dataset.eintrag));
}
function eintragDaten(z, i, block) {
  const liste = bloeckeAusTag(z);
  liste.splice(i, 1, ...(block ? [block] : []));
  const tag = {art: z.art || "", notiz: z.notiz || "", attest: z.attest || "", konto: z.konto || 0, freigabe: z.freigabe || 0, befreit: z.befreit_eingetragen ? hhmm(z.befreit_eingetragen) : ""};
  return liste.length ? {...tag, eintraege: liste} : {...tag, ho: "", dst: "", kommen: "", gehen: "", pause: ""};
}
const EINTRAG_FEHLER_FELD = [["Block", "#blatt-inh .e-block input"], ["Die Blöcke", "#blatt-inh .e-block input"], ["Mehr als ", "#blatt-inh .e-block input"]];
async function eintragBearbeiten(datum, i) {
  if (!(await zeitVerwerfenOk())) return;
  const z = ((window.monatDaten || {}).tage || []).find(x => x.datum === datum);
  if (!z) return;
  achseMerken(z);
  if (z.ist_min > 0 && !z.eintraege?.length) return tagBearbeiten(datum);
  const b = bloeckeAusTag(z)[i];
  blatt(`<h3>Eintrag · ${z.wt} ${datum.slice(8)}.${datum.slice(5, 7)}.</h3>${blockZeileHtml(b, 0, "ei")}
    ${"dauer" in b ? "" : `<p class="hinweis" id="ei-pause-hinweis"${b.pause ? " hidden" : ""}>Pause leer: nur die Pflichtpause (${pausenText()}). Die App rechnet sie über den ganzen Tag, Lücken zählen an.</p>`}<div id="ei-fehler"></div>
    <div class="knoepfe"><button class="prim" id="ei-ok">Speichern</button><button id="ei-zu">${TAG_SCHLIESSEN}</button></div>`);
  blattWachen(() => zeitVerwerfenFrage(datum));
  const w = $("#blatt-inh"), zeile = w.querySelector(".e-block"), weg = zeile.querySelector("[data-weg]");
  zeile.querySelectorAll("input").forEach(e => e.onblur = () => {
    if (e.dataset.feld === "pause" && $("#ei-pause-hinweis")) $("#ei-pause-hinweis").hidden = !!e.value;   // der Hinweis gilt nur für eine leere Pause
  });
  const senden = async (block, text, korb = false) => {
    const daten = eintragDaten(z, i, block), fehler = daten.eintraege && bloeckeRechnen(daten.eintraege, datum).fehler;   // wie im Formular: Fehler schon vor dem Senden
    if (fehler) { formFehler($("#ei-fehler"), fehler, {feld: zeile.querySelector("input")}); return; }
    try {
      const r = await tagPut(datum, daten, z); blattZuOhneFrage();
      rueckgaengigZeigen(r, text, korb) || toast(text); await zeigen();
      if (zeitDaneben()) await tagBearbeiten(datum);                       // die Spalte daneben zeigt den gespeicherten Stand
      vorBeginnFragen(r, datum);
    } catch (e) { formFehler($("#ei-fehler"), e.message, {felder: EINTRAG_FEHLER_FELD, zeitfelder: "#blatt-inh .e-block input"}); }
  };
  $("#ei-ok").onclick = gesperrt(() => senden(blockLesen(zeile), "Eintrag gespeichert."));
  weg.onclick = gesperrt(() => senden(null, "Eintrag gelöscht.", true));
  $("#ei-zu").onclick = blattZu;
}
const SEITEN_MIT_TAGEN = ["monat", "woche", "tag"];   // Seiten, die window.monatDaten bei jedem Besuch neu laden
const TAG_GEAENDERT_KENNUNG = "tag_geaendert";
const TAG_GEAENDERT_FRAGE = "Der Tag hat sich geändert\n\nSeit das Blatt offen ist, wurde dieser Tag woanders geändert, zum Beispiel beim Synchronisieren. Speichern ersetzt diese Änderung durch deine Eingabe.\n\nFür den neuen Stand: zurück zum Blatt, es schließen und den Tag neu öffnen.";
const STATUS_SPEICHER_VOLL = 507;              // Antwort der Web-App ohne Server, wenn der Browser nicht dauerhaft speichern kann (mobil/web/kern.js)
const TAG_GEAENDERT_JA = "Meine Eingabe speichern", TAG_GEAENDERT_NEIN = "Zurück zum Blatt";
async function tagPut(datum, daten, z) {
  let stand = z.stand;
  for (;;) {
    try { return await api("PUT", "/tag", {datum, ...daten, ...(stand ? {stand} : {})}); }
    catch (e) {
      if (e.status === STATUS_SPEICHER_VOLL) z.stand = "";      // der Arbeitsspeicher hat den Tag schon, nur das Festschreiben fehlte: der Stand beim Öffnen gilt nicht mehr, die Wiederholung wäre sonst ein falscher Streit
      if (e.kennung !== TAG_GEAENDERT_KENNUNG || !e.stand || !(await frage(TAG_GEAENDERT_FRAGE, TAG_GEAENDERT_JA, false, null, TAG_GEAENDERT_NEIN, true))) throw e;
      stand = e.stand;
    }
  }
}
const VOR_BEGINN_FRAGE = "Der {tag} liegt vor dem Erfassungsbeginn ({ab}) und zählt nicht.\n\nGespeichert ist er trotzdem. Beginn vorverlegen?";
const VOR_BEGINN_JA = "Zu den Startwerten", VOR_BEGINN_NEIN = "Nicht jetzt";
async function vorBeginnFragen(r, datum) {
  if (r?.vor_beginn && await frage(VOR_BEGINN_FRAGE.replace("{tag}", de(datum)).replace("{ab}", de(r.vor_beginn)), VOR_BEGINN_JA, false, null, VOR_BEGINN_NEIN)) location.hash = EI_STARTWERTE_ZIEL;
}
function zeitTagSprung() {
  document.querySelectorAll(ZEIT_TAGE).forEach(e => e.onclick = async () => { if (await zeitVerwerfenOk()) location.hash = zeitAdresse("tag", e.dataset.d); });
}
const tagChips = z => [z.ho ? `<span class="chip ho">HO ${esc(z.ho)}</span>` : "", z.dst ? `<span class="chip ds">Büro ${esc(z.dst)}</span>` : "",
  z.art ? `<span class="chip art a-${esc(z.art)}">${esc(ARTEN[z.art])}</span>` : "",
  z.befreit_min > 0 ? `<span class="chip art a-dienstbefreiung_tag">${BEFREIT_NAME} ${esc(z.befreit)}</span>` : ""].join("");
const tagInfo = (z, einzeln) => [z.feiertag, z.zeitumstellung ? ZEITUMSTELLUNG_HINWEIS : "", uhrText(z, einzeln), z.notiz].filter(Boolean).join(" · ");
const ZEITUMSTELLUNG_HINWEIS = "Zeitumstellung";                      // wie dokument.ZEITUMSTELLUNG
const inLaufenderWoche = (d, heuteIso) => String(kwJahr(isoZuDatum(d))) === String(kwJahr(isoZuDatum(heuteIso)));
function tagLeerHtml(z, wocheVon) {
  if (wocheVon && z.datum === wocheVon && stempelHeute()) return "";        // die Uhr läuft seit heute: darunter steht die Zeile „läuft“ (laufendZeileHtml)
  if (z.zukunft) return z.soll_min > 0 ? `<span class="leer-tag soll-spaeter">Soll ${zeitText(z.soll_min)}</span>` : "";
  return z.tagessoll_zeit && !z.kappzeit_min && !z.befreit_eingetragen && (!wocheVon || inLaufenderWoche(z.datum, wocheVon)) ? '<span class="leer-tag">noch nichts eingetragen</span>' : "";
}
const kdZeileHtml = z => z.aufgefuellt_min > 0 ? `<div class="info kd-aufgefuellt">${KD_AUFGEFUELLT} ${esc(z.aufgefuellt)}</div>` : "";
function tagZeileHtml(z, heuteIso, vorz, einzeln, rechtsSoll) {
  if (rechtsSoll) z = {...z, zukunft: z.datum > heuteIso, soll_min: z.soll_konto_min};
  const chips = tagChips(z), info = tagInfo(z, einzeln);
  const rechts = rechtsSoll ? (z.soll_konto_min > 0 && (chips || !z.zukunft) ? `<small>Soll ${zeitText(z.soll_konto_min)}</small>` : "") : tagSaldoHtml(z, vorz);
  return `<div class="tag ${z.frei ? "frei" : ""} ${z.datum === heuteIso ? "heute" : ""}" data-d="${esc(z.datum)}"><div class="dat"><b>${esc(z.tag)}</b><small>${esc(z.wt)}</small></div>
      <div class="mitte"><div class="zeiten">${chips || tagLeerHtml(z, rechtsSoll ? "" : heuteIso)}</div>${info ? `<div class="info">${esc(info)}</div>` : ""}${kdZeileHtml(z)}${alterTagHinweis(z) && !einzeln ? `<div class="info kein-werktag">${alterTagHinweis(z)}</div>` : ""}</div>
      <div class="ist">${z.ist_soll_min ? zeitText(z.ist_soll_min) : ""}${rechts}</div></div>`;
}
const tagSaldoHtml = (z, vorz) => (z.saldo && !z.zukunft ? `<small class="saldo ${vorz(z.saldo_min)}">${z.saldo}</small>` : "")
  + (z.freizeit && !z.zukunft ? `<small class="saldo ${vorz(z.freizeit_min)}"${md("freizeit")}>Freizeit ${z.freizeit}</small>` : "");
const tagHatEintrag = z => !!(z.ho || z.dst || z.art || z.notiz || z.kappzeit_min || z.befreit_min || z.befreit_eingetragen);
const LEER_HEUTE = "Heute eintragen", LEER_DIESER_TAG = "Für diesen Tag eintragen";
function zeitLeerHtml(tage, d, heuteIso, zweiter = "") {
  if (tage.some(z => tagHatEintrag(z) || (z.datum === heuteIso && stempelHeute()))) return "";   // die seit heute laufende Uhr zählt schon im Ist
  const haupt = `<button type="button" class="prim" ${kl("eintragNeu", d)}>${d === heuteIso ? LEER_HEUTE : LEER_DIESER_TAG}</button>`;
  return `<div class="card leer zeit-leer">${sym("monat")}<p>Noch nichts eingetragen.</p>${zweiter ? `<div class="knoepfe">${haupt}${zweiter}</div>` : haupt}</div>`;
}
const RASTER_SCHRITT = {"ArrowLeft": -1, "ArrowRight": 1, "ArrowUp": -7, "ArrowDown": 7};   // Pfeile im Raster: ein Tag bzw. eine Woche
function rasterTaste(e) {
  const tag = document.activeElement?.closest?.("#inhalt .kz[data-d]"), schritt = RASTER_SCHRITT[e.key];
  if (!tag || !schritt || e.altKey || e.ctrlKey || e.metaKey) return false;
  const tage = [...document.querySelectorAll("#inhalt .kz[data-d]")];
  e.preventDefault(); tage[tage.indexOf(tag) + schritt]?.focus();
  return true;
}
// ---- bausteine/zeitnavi.js ----
"use strict";
const ZEIT_SEITEN = ["tag", "woche", "monat"];
const ZEIT_JAHR_MIN = 1970, ZEIT_JAHR_MAX = 2200, ZEIT_BEARBEITEN = "bearbeiten";
const ZEIT_KAL_GRENZEN = `min="${ZEIT_JAHR_MIN}-01-01" max="${ZEIT_JAHR_MAX}-12-31"`;   // Datumsfeld im Kopf: nur, was zeitParameter annimmt
const ZEIT_VERWERFEN_JA = "Änderungen verwerfen", ZEIT_VERWERFEN_NEIN = "Weiter bearbeiten";   // Rückfrage vor dem Tageswechsel mit ungesicherten Eingaben
const ZEIT_TAGE = "#inhalt .tag[data-d], #inhalt .kz[data-d]";        // antippbare Tage in Tag, Woche und Monat
const WISCH_STRECKE = 60, WISCH_DAUER_MS = 600, WISCH_RAND = 24;
const WISCH_NICHT = "input, select, textarea, [contenteditable], .tbl, [role=tablist], #tag-daneben";

function isoZuDatum(t) {
  return new Date(+t.slice(0, 4), +t.slice(5, 7) - 1, +t.slice(8, 10), 12);
}
function datumZuIso(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function kwJahr(d) {
  const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())), n = t.getUTCDay() || 7;
  t.setUTCDate(t.getUTCDate() + 4 - n);
  return [t.getUTCFullYear(), Math.ceil(((t - Date.UTC(t.getUTCFullYear(), 0, 1)) / 864e5 + 1) / 7)];
}
function zeitZeitraum(seite, t) {
  const d = isoZuDatum(t);
  if (seite === "tag") return [t, t];
  if (seite === "woche") {
    d.setDate(d.getDate() - ((d.getDay() || 7) - 1));
    const bis = new Date(d); bis.setDate(bis.getDate() + 6);
    return [datumZuIso(d), datumZuIso(bis)];
  }
  return [datumZuIso(new Date(d.getFullYear(), d.getMonth(), 1, 12)), datumZuIso(new Date(d.getFullYear(), d.getMonth() + 1, 0, 12))];
}
function zeitParameter(teile, heuteIso) {
  const [seite, a, b, rest] = teile, ganz = (x, min, max) => /^\d{1,4}$/.test(x || "") && +x >= min && +x <= max;
  const art = seite === "monatsnachweis" ? "monat" : seite;
  let start = null, bearbeiten = false;
  if (art === "tag" && /^\d{4}-\d\d-\d\d$/.test(a || "") && (b === undefined || b === ZEIT_BEARBEITEN) && rest === undefined && datumZuIso(isoZuDatum(a)) === a && ganz(a.slice(0, 4), ZEIT_JAHR_MIN, ZEIT_JAHR_MAX) && kwJahr(isoZuDatum(a))[0] <= ZEIT_JAHR_MAX) {
    start = a; bearbeiten = b === ZEIT_BEARBEITEN;
  } else if (art === "monat" && rest === undefined && ganz(a, ZEIT_JAHR_MIN, ZEIT_JAHR_MAX) && ganz(b, 1, 12)) {
    start = `${a}-${b.padStart(2, "0")}-01`;
  } else if (art === "woche" && rest === undefined && ganz(a, ZEIT_JAHR_MIN, ZEIT_JAHR_MAX) && ganz(b, 1, 53) && (+b < 53 || kwJahr(new Date(+a, 11, 28))[1] === 53)) {
    const vierter = new Date(+a, 0, 4, 12);                                     // der 4. Januar liegt immer in KW 1
    vierter.setDate(vierter.getDate() - ((vierter.getDay() || 7) - 1) + (+b - 1) * 7);
    start = datumZuIso(vierter);
  }
  const [von, bis] = zeitZeitraum(art, start || heuteIso);
  return {gueltig: !!start, bearbeiten, von, bis};
}
function zeitDatumFuer(teile, altIso, heuteIso) {
  if (teile.length < 2) return altIso;
  const p = zeitParameter(teile, heuteIso), drin = t => t >= p.von && t <= p.bis;
  if (!p.gueltig) return heuteIso;
  if (teile[0] === "tag") return p.von;
  return drin(altIso) ? altIso : drin(heuteIso) ? heuteIso : p.von;
}
function zeitBlaetternDatum(seite, t, r) {
  const d = isoZuDatum(t);
  let neu;
  if (seite === "monat") {
    const ende = new Date(d.getFullYear(), d.getMonth() + r + 1, 0, 12);
    neu = new Date(ende.getFullYear(), ende.getMonth(), Math.min(d.getDate(), ende.getDate()), 12);
  } else {
    d.setDate(d.getDate() + r * (seite === "woche" ? 7 : 1));
    neu = d;
  }
  const jahre = [neu.getFullYear(), seite === "monat" ? neu.getFullYear() : kwJahr(neu)[0]];
  return jahre.some(j => j < ZEIT_JAHR_MIN || j > ZEIT_JAHR_MAX) ? t : datumZuIso(neu);
}
function isoKw(d) {
  return kwJahr(d)[1];
}

function zeitHeuteIso() { return iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate()); }
let zeitDatum = zeitHeuteIso();
function zeitNachziehen(bisherHeuteIso) {
  if (zeitDatum === bisherHeuteIso) zeitDatum = zeitHeuteIso();
  if (adressJahr(seitenName(), hashTeile()[1]) === null && jahr === +bisherHeuteIso.slice(0, 4) && monat === +bisherHeuteIso.slice(5, 7)) { jahr = heute.getFullYear(); monat = heute.getMonth() + 1; }
}
function zeitAdresse(seite, t) {
  if (seite === "tag") return `#/tag/${t}`;
  if (seite === "woche") return "#/woche/" + kwJahr(isoZuDatum(t)).join("/");
  return `#/monat/${+t.slice(0, 4)}/${+t.slice(5, 7)}`;
}
function zeitAnkommen() {
  zeitDatum = zeitDatumFuer(hashTeile(), zeitDatum, zeitHeuteIso());
  jahr = +zeitDatum.slice(0, 4); monat = +zeitDatum.slice(5, 7);
  return zeitDatum;
}
async function zeitBearbeitenOeffnen(d) {
  history.replaceState(history.state, "", zeitAdresse("tag", d));
  await tagBearbeiten(d, false, nachtragNehmen(d));
  formularFokus();
}
function formularFokus() {
  const wurzel = document.querySelector(zeitDaneben() ? "#tag-daneben" : "#blatt-inh"), h3 = wurzel?.querySelector("h3");
  if (!h3 || wurzel !== document.activeElement && wurzel.contains(document.activeElement)) return;
  if (wurzel.id === "blatt-inh") wurzel.scrollTop = 0;   // ein ersetztes Blatt behält seinen Bildlauf; die klebende Überschrift ist immer sichtbar, rollt also nie
  const r = h3.getBoundingClientRect();
  if (r.top < 0 || r.bottom > innerHeight) (h3.closest(".card") || h3).scrollIntoView({block: "start"});   // die ganze Karte, nicht die Überschrift am Fensterrand
  h3.tabIndex = -1; ueberschriftFokus(h3, {preventScroll: true});
}

async function zeitBlaettern(r) {
  const seite = document.body.dataset.seite;
  if (!ZEIT_SEITEN.includes(seite) || !(await zeitVerwerfenOk())) return;
  zeitDatum = zeitBlaetternDatum(seite, zeitDatumFuer(hashTeile(), zeitDatum, zeitHeuteIso()), r);   // vom gezeigten Zeitraum aus: bei offener Eingabe zog zeitNachziehen zeitDatum schon weiter
  zeitGehen(seite);
}
async function zeitHeute() {
  const seite = document.body.dataset.seite;
  if (!ZEIT_SEITEN.includes(seite) || !(await zeitVerwerfenOk())) return;
  zeitDatum = zeitHeuteIso();
  if (seite === "monat") window.scrollHeute = true;
  zeitGehen(seite);
}
function zeitKalender(feld) { kalenderOeffnen(feld); }
async function zeitKalenderDatum(t) {
  const seite = document.body.dataset.seite;
  if (!ZEIT_SEITEN.includes(seite) || !zeitParameter(["tag", t], zeitHeuteIso()).gueltig || !(await zeitVerwerfenOk())) return;
  zeitDatum = t;
  zeitGehen(seite);
}
function zeitGehen(seite) {
  const ziel = zeitAdresse(seite, zeitDatum);
  if (location.hash === ziel) zeigen(); else location.hash = ziel;
}
function zeitTaste(e) {
  if (!ZEIT_SEITEN.includes(document.body.dataset.seite) || e.altKey || e.ctrlKey || e.metaKey || document.activeElement?.closest("[role=tablist], #tag-daneben")) return false;
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") { zeitBlaettern(e.key === "ArrowLeft" ? -1 : 1); return true; }
  if (e.key === "t" || e.key === "T") { zeitHeute(); return true; }
  return false;
}

let wischAnfang = null;
function wischRolltSelbst(ziel) {
  for (let e = ziel; e && e.id !== "inhalt"; e = e.parentElement) if (e.scrollWidth > e.clientWidth && /auto|scroll/.test(getComputedStyle(e).overflowX)) return true;
  return false;
}
function wischStart(e) {
  wischAnfang = e.isPrimary && ZEIT_SEITEN.includes(document.body.dataset.seite) && ["touch", "pen"].includes(e.pointerType) && !$("#blatt").classList.contains("auf")
    && !e.target.closest(WISCH_NICHT) && !wischRolltSelbst(e.target) && e.clientX >= WISCH_RAND && e.clientX <= innerWidth - WISCH_RAND
    ? {x: e.clientX, y: e.clientY, t: e.timeStamp, id: e.pointerId, auswahl: String(getSelection() || "")} : null;
}
function wischRichtung(a, e) {
  const dx = e.clientX - a.x, dy = e.clientY - a.y;
  return Math.abs(dx) >= WISCH_STRECKE && Math.abs(dx) > 2 * Math.abs(dy) && e.timeStamp - a.t < WISCH_DAUER_MS ? (dx < 0 ? 1 : -1) : 0;
}
function wischEnde(e) {
  const a = wischAnfang;
  if (!a || e.pointerId !== a.id) return;
  wischAnfang = null;
  const auswahl = String(getSelection() || "");
  const r = auswahl && auswahl !== a.auswahl ? 0 : wischRichtung(a, e);
  if (r) zeitBlaettern(r);
}
function zeitWischen(feld) {
  feld.addEventListener("pointerdown", wischStart);
  feld.addEventListener("pointerup", wischEnde);
  feld.addEventListener("pointercancel", () => { wischAnfang = null; });
}

function zeitDaneben() { return document.body.dataset.design === "web" && document.body.dataset.seite === "tag"; }
function zeitDanebenZu() {
  const s = $("#tag-daneben");
  s.hidden = true; s.innerHTML = ""; delete s.dataset.geaendert; delete s.dataset.d; delete s.dataset.geparkt;
}
function zeitSpalteAnpassen() {
  const s = $("#tag-daneben");
  if (zeitDaneben()) {
    if (s.dataset.geparkt && s.dataset.d !== zeitDatum) zeitDanebenZu();      // am Handy weitergeblättert: das Formular gehört zu einem anderen Tag
    else if (s.dataset.geparkt) { delete s.dataset.geparkt; s.hidden = false; }
    return;
  }
  if (document.body.dataset.seite === "tag" && (s.dataset.geparkt || !s.hidden && s.dataset.geaendert)) { s.hidden = true; s.dataset.geparkt = 1; return; }
  zeitDanebenZu();
}
function zeitVerwerfenFrage(d) {
  return frage(`Änderungen am ${d.slice(8)}.${d.slice(5, 7)}. verwerfen?\n\nSie sind noch nicht gespeichert.`, ZEIT_VERWERFEN_JA, true, null, ZEIT_VERWERFEN_NEIN);
}
const EINGABEN_VERWERFEN_FRAGE = "Änderungen verwerfen?\n\nSie sind noch nicht gespeichert.";
const eingabenVerwerfenFrage = () => frage(EINGABEN_VERWERFEN_FRAGE, ZEIT_VERWERFEN_JA, true, null, ZEIT_VERWERFEN_NEIN);
async function zeitVerwerfenOk() {
  const s = $("#tag-daneben");
  if (s.hidden || !s.dataset.geaendert) return true;
  const ok = await zeitVerwerfenFrage(s.dataset.d);
  if (ok) delete s.dataset.geaendert;
  return ok;
}
function zeitMarkieren() {
  document.querySelectorAll(ZEIT_TAGE).forEach(e => {
    const an = zeitDaneben() && e.dataset.d === zeitDatum && !e.classList.contains("einzel");
    e.classList.toggle("gew", an);
    if (an) e.setAttribute("aria-current", "date"); else e.removeAttribute("aria-current");
  });
}
function zeitSpalte() {
  document.querySelectorAll(ZEIT_TAGE).forEach(e => e.onclick = () => zeitTagWaehlen(e.dataset.d));
  zeitMarkieren();
  const s = $("#tag-daneben");
  if (zeitDaneben() && (s.hidden || s.dataset.d !== zeitDatum)) tagBearbeiten(zeitDatum);
}
async function zeitTagWaehlen(d) {
  if (!zeitDaneben()) return tagBearbeiten(d);
  if (d === zeitDatum && !$("#tag-daneben").hidden) return;
  if (!(await zeitVerwerfenOk())) return;
  zeitDatum = d; zeitMarkieren();
  return tagBearbeiten(d);
}
// ---- seiten/start.js ----
"use strict";
const einheitFest = s => String(s).replace(/ /g, "\u00a0");
const ZUTUN_VERSION = /^\d{8}\.\d{4}$/;   // Form der Versionsnummer (update.VERSION_FORM): nur so wird sie Teil der Wiki-Adresse
const ZUTUN_TAG_ISO = /^\d{4}-\d{2}-\d{2}$/;   // nur so wird ein Wert aus „fehlend“ Teil der Adresse #/tag/<datum>/bearbeiten
const ZUTUN_TAG_WT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const ZUTUN_TAGE_SICHTBAR = 8;   // mehr fehlende Tage machen die Karte am Handy sehr hoch (22 Tage = 11 Zeilen); die älteren klappt „Alle Tage“ auf
function zutunTage(e) {
  const tage = (Array.isArray(e.fehlend) ? e.fehlend : []).filter(t => typeof t === "string" && ZUTUN_TAG_ISO.test(t));
  if (!tage.length) return "";
  const verborgen = Math.max(0, tage.length - ZUTUN_TAGE_SICHTBAR);
  const link = (t, i) => { const [j, m, d] = t.split("-"), wt = ZUTUN_TAG_WT[(new Date(Date.UTC(j, m - 1, d)).getUTCDay() + 6) % 7];
    return `<a ${i < verborgen ? "hidden " : ""}class="btn" href="#/tag/${t}/bearbeiten" data-klick="nachtragMerken" data-tag="${t}" aria-label="${wt} ${d}.${m}.${j} nachtragen">${wt} ${d}.${m}.</a>`; };
  const alle = verborgen ? `<button type="button" class="btn zt-alle" data-klick="zutunAlleTage" aria-label="Alle ${tage.length} fehlenden Tage zeigen">Alle Tage (${tage.length})</button>` : "";
  return `<div class="knoepfe zt-tage" role="group" aria-label="Fehlende Tage">${tage.map(link).join("")}${alle}</div>`;
}
function nachtragMerken() { nachtragTage = [...document.querySelectorAll("#zutun .zt-tage [data-tag]")].map(a => a.dataset.tag); }
function zutunAlleTage() {
  const gruppe = $("#zutun .zt-tage");
  if (!gruppe) return;
  gruppe.querySelectorAll("a[hidden]").forEach(a => { a.hidden = false; });
  gruppe.querySelector(".zt-alle")?.remove();
  gruppe.querySelector("a")?.focus();
}
function zutunKnopf(e, haupt) {
  if (!e.knopf) return "";
  const art = haupt ? "btn prim" : "btn";
  const neu = "version" in e ? wikiLink("Was ist neu?", "/" + (typeof e.version === "string" && ZUTUN_VERSION.test(e.version) ? "Neu-in-" + e.version : "Neuigkeiten"), ' class="btn"') : "";
  const fremd = [ZUTUN_RELEASE, ...ZUTUN_RELEASE_DATEIEN].find(z => z === e.ziel);
  if (fremd) return `<a class="${art}" href="${fremd}" target="_blank" rel="noopener noreferrer">${esc(e.knopf)}</a>` + neu;
  const merken = Array.isArray(e.fehlend) && e.fehlend.length ? ' data-klick="nachtragMerken"' : "";   // „Nachtragen“ öffnet einen fehlenden Tag (U3)
  return (ZUTUN_ZIEL.test(e.ziel || "") ? `<a class="${art}" href="${esc(e.ziel)}"${merken}>${esc(e.knopf)}</a>` : "") + neu;
}
function zutunMehr(e) {
  return `<details class="zt-mehr"><summary aria-label="Ausblenden: ${esc(e.text)}">Ausblenden</summary><div class="knoepfe">`
    + `<button ${kl("zutunSpaeter", e.id)}>Später</button>${e.stufe !== "rot" ? `<button ${kl("zutunAus", e.id)}>Nicht mehr zeigen</button>` : ""}</div></details>`;
}
function zutunStufe(stufe) {
  return stufe === "info" ? `<span class="sr">${ZUTUN_STUFEN.info}: </span>` : `<span class="zt-stufe">${ZUTUN_STUFEN[stufe]}<span class="sr">:</span></span> `;
}
const ZUTUN_DRINGEND = ["rot", "gelb"], ZUTUN_ID = "zutun", ZUTUN_HINWEISE_ID = "zutun-hinweise", ZUTUN_TITEL = "Zu tun", ZUTUN_HINWEISE_TITEL = "Hinweise";
function zutunTeilen(antwort) {
  const liste = zutunSichtbar(antwort), dringend = e => ZUTUN_DRINGEND.includes(e.stufe);
  return {dringend: {eintraege: liste.filter(dringend)}, hinweise: {eintraege: liste.filter(e => !dringend(e))}};
}
function zutunKarte(antwort, id = ZUTUN_ID) {
  const liste = zutunSichtbar(antwort);
  if (!liste.length) return "";
  const erstRot = liste.find(e => e.stufe === "rot");
  const zeile = e => `<li class="zt-${e.stufe}" data-zutun="${esc(e.id)}"${zutunMitVersion(e) ? " data-version" : ""}><p>${zutunStufe(e.stufe)}${esc(e.text)}</p>${zutunTage(e)}<div class="knoepfe">`
    + `${zutunKnopf(e, e === erstRot)}${zutunMehr(e)}</div></li>`;
  return `<section class="card kachel breit zutun" id="${esc(id)}" aria-labelledby="${esc(id)}-titel"><h2 id="${esc(id)}-titel">${id === ZUTUN_ID ? ZUTUN_TITEL : ZUTUN_HINWEISE_TITEL}</h2><ul>${liste.map(zeile).join("")}${zutunErlaubnis(liste)}</ul></section>`;
}
function zutunMitVersion(e) { return "version" in e && e.auto !== false; }
function zutunErlaubnis(liste) {
  if (!liste.some(zutunMitVersion) || !updateErlaubnisFehlt()) return "";
  return `<li class="zt-info update-erlaubnis"><p>${zutunStufe("info")}${UPDATE_ERLAUBNIS_FEHLT}</p>`
    + `<div class="knoepfe"><button type="button" ${kl("updateErlaubnisOeffnen")}>Einstellung öffnen</button></div></li>`;
}
function zutunWeg(id) {
  const li = [...document.querySelectorAll(".zutun li[data-zutun]")].find(x => x.dataset.zutun === id); if (!li) return;
  const nachbar = li.nextElementSibling || li.previousElementSibling, karte = li.closest(".zutun");
  li.remove();
  if (!karte.querySelector("li[data-version]")) karte.querySelector(".update-erlaubnis")?.remove();
  zutunZahlSetzen(document.querySelectorAll(".zutun li[data-zutun]").length);
  const naechster = nachbar?.isConnected ? nachbar : karte.querySelector("li[data-zutun]");
  if (naechster) naechster.querySelector("a, button, summary").focus(); else { karte.remove(); $("#titel").focus({preventScroll: true}); }
}
async function zutunAusblenden(id, art) {
  try { await api("POST", "/zutun/ausblenden", {id, art}); } catch (e) { toastFehler(e.message); return; }
  zutunWeg(id);
}
function zutunSpaeter(id) { return zutunAusblenden(id, "spaeter"); }
function zutunAus(id) { return zutunAusblenden(id, "aus"); }

const JW_STEUER = /^api\/steuer\/\d{4}\.pdf$/;                        // einziges Ziel außerhalb der Seiten: die eigene Homeoffice-Übersicht als PDF
function jahreswechselAktion(x) {
  if (x.id === "gleitzeit") return `<div class="knoepfe"><button class="prim" ${kl("jahreswechselErledigt", "gleitzeit")}>${esc(x.knopf)}</button>${ZUTUN_ZIEL.test(x.ziel) ? `<a class="btn" href="${esc(x.ziel)}">Stand ändern</a>` : ""}</div>`;
  if (x.id === "steuer") return JW_STEUER.test(x.ziel) ? `<div class="knoepfe"><a class="btn prim" href="${esc(x.ziel)}" download ${kl("jahreswechselErledigt", "steuer")}>${esc(x.knopf)}</a></div>` : "";
  return ZUTUN_ZIEL.test(x.ziel) ? `<div class="knoepfe"><a class="btn prim" href="${esc(x.ziel)}">${esc(x.knopf)}</a></div>` : "";
}
function jahreswechselKarte(jw) {
  if (!jw) return "";
  const schritt = x => `<li class="${x.erledigt ? "jw-erledigt" : ""}"><p>${x.erledigt ? `<span class="jw-haken" aria-hidden="true">✓</span><span class="sr">Erledigt: </span>` : ""}${esc(x.text)}</p>${x.erledigt ? "" : jahreswechselAktion(x)}</li>`;
  return `<section class="card kachel breit jahreswechsel" id="jahreswechsel" aria-labelledby="jw-titel"><h2 id="jw-titel">Jahreswechsel ${Number(jw.jahr)}/${Number(jw.jahr) + 1}</h2>
    <ul>${jw.schritte.map(schritt).join("")}</ul><div class="knoepfe"><button ${kl("jahreswechselErledigt", "aus")}>Ausblenden</button></div></section>`;
}
async function jahreswechselErledigt(id) {
  try { await api("POST", "/jahreswechsel/erledigt", {id}); } catch (e) { toastFehler(e.message); return; }
  zeigen();
}

const HEUTE_KEIN_DIENST = "Heute abwesend", KEIN_ARBEITSTAG = "Kein Arbeitstag", HEUTE_FREI = "Frei", ZAEHLT_FREIZEIT = "zählt zum Freizeitkonto", FREIZEIT_TEXT = "Arbeit an Wochenende und Feiertag";
const saldoLive = (id, min) => `<span id="${id}" class="saldo ${saldoKlasse(min + laufendeMinuten())}" data-min="${min}">${zeitText(min + laufendeMinuten(), true)}</span>`;
const istLive = (id, min) => `<span id="${id}" data-min="${min}">${zeitText(min + laufendeMinuten())}</span>`;
const laengstesStueck = art => Math.max(...ARTEN[art].replace(ART_FUGE, "$1- $2").split(/\s+/).map(w => w.length));
const ART_FUGE = /(Erholungs|Freizeit|Sonder|Familien|Dienst|Ange)(urlaub|ausgleich|tag|befreiung|sparter)/;
const artGross = art => esc(ARTEN[art]).replace(ART_FUGE, "$1\u00ad$2");
const tagAbwesend = t => !!t.art && t.art !== "krank_dienst" && t.art in ARTEN;
const saldoHeute = t => `<span class="etikett">Saldo heute</span> ${saldoLive("gz-saldo-tag", t.saldo_min || 0)}`;
const zielSatz = (t, z) => z?.satz ? `<span${z.gehen ? "" : " data-noch"} id="gz-ziel-tag" data-min="${t.saldo_min || 0}">${esc(z.satz)}</span>` : "";
function fortschritt(ist, soll, live) {
  if (!(soll > 0)) return "";
  return `<div class="k-balken" aria-hidden="true" data-min="${ist}" data-soll="${soll}"${live ? " data-live" : ""}><i data-stil="${fortschrittBreite(ist + (live ? laufendeMinuten() : 0), soll)}"></i></div>`;
}
const naechsterZeile = z => z?.naechster ? `Nächster Arbeitstag<br><span class="am-stueck">${esc(z.naechster.tag)} · Soll ${esc(z.naechster.soll)}</span>` : "";
const freiOhneArbeit = t => !t.ist_min && !(stempelDaten?.laeuft && stempelDaten.start_datum === t.datum);
function heuteKachel(t, z) {
  widgetTagMelden(t);
  const gz = modulAn("gleitzeit");
  let wert, zeilen;
  if (tagAbwesend(t)) [wert, zeilen] = [`<span class="k-art" data-stil="--zeichen:${laengstesStueck(t.art)}">${artGross(t.art)}</span>`, [z?.abwesend_bis ? `bis ${esc(z.abwesend_bis)}` : "", naechsterZeile(z)]];
  else if (!t.soll_min && freiOhneArbeit(t)) [wert, zeilen] = [HEUTE_FREI, [t.feiertag ? esc(t.feiertag) : "", naechsterZeile(z) || KEIN_ARBEITSTAG]];
  else if (!t.soll_min) [wert, zeilen] = [istLive("gz-tag", t.ist_min || 0), [modulAn("freizeit") && z?.freizeit ? `${KEIN_ARBEITSTAG} · ${ZAEHLT_FREIZEIT}` : KEIN_ARBEITSTAG, gz && !t.frei && !t.vor_beginn && t.ist_min ? saldoHeute(t) : ""]];
  else [wert, zeilen] = [istLive("gz-tag", t.ist_min || 0), [`von ${einheitFest(zeitText(t.arbeit_min || 0))} Tagessoll`, gz ? saldoHeute(t) : "", zielSatz(t, z)]];
  const balken = !tagAbwesend(t) && t.soll_min ? fortschritt(t.ist_soll_min ?? t.ist_min ?? 0, t.arbeit_min, true) : "";
  return kachel("Heute", wert, [...zeilen, feierabendKachel(t.datum)].filter(Boolean).join("<br>"), `tag/${t.datum}`, "k-tag", "", balken);
}
function wocheKachel(wo, kw) {
  const gz = modulAn("gleitzeit"), live = uhrZaehltInWoche(wo.tage);
  const saldo = live ? saldoLive("gz-saldo-kw", wo.saldo_min) : `<span class="saldo ${saldoKlasse(wo.saldo_min)}">${zeitText(wo.saldo_min, true)}</span>`;
  const zeilen = [`von ${einheitFest(wo.soll_woche)} in KW\u00a0${kw}`, gz ? `<span class="etikett">Saldo bis heute</span> ${saldo}` : ""];
  const balken = fortschritt(wo.wochenziel?.ist_min ?? wo.ist_min, wo.wochenziel?.soll_min, live);
  return kachel("Diese Woche", live ? istLive("gz-kw", wo.ist_min) : zeitText(wo.ist_min), zeilen.filter(Boolean).join("<br>"), "woche", "k-woche", "woche", balken);
}
function gleitzeitKachel(gz, gv) {
  const [bild, text] = gv ? gzKachelBild(gv) : ["", ""];
  const [verlauf, satz] = bild ? [`<div class="mv" id="gz-kachel">${bild}</div>`, `<span class="sr" id="gz-kachel-satz">${text}</span>`] : ["", ""];
  const konto = gz.konto_min + laufendesKonto();                  // läuft mit der Uhr wie „Heute“ (gzKachelLaufend)
  return kachel("Gleitzeit", `<span id="gz-konto" class="saldo ${saldoKlasse(konto)}" data-min="${Number(gz.konto_min)}" data-gezeigt="${Number(konto)}">${laufendesKonto() ? gzSaldo(konto) : esc(gz.konto)}</span>`, `Stand heute${gz.kappung ? `<br>${esc(gz.kappung.text)}` : ""}${satz}`, WOCHE_GLEITZEIT, "k-gleitzeit", "gleitzeit", verlauf);
}
function urlaubKachel(u) {
  const zeilen = [`von ${komma(u.anspruch + u.uebertrag)} übrig`, modulAn("gleittage") ? `Gleittage ${u.gleittage_rest} von ${u.gleittage_max}` : "",
    u.familientage_aktiv && modulAn("familientage") ? `Familientage ${u.familientage_rest} von ${u.familientage_max}` : ""];
  return kachel("Urlaub", einheitFest(tage(u.rest)), zeilen.filter(Boolean).join("<br>"), "urlaub", "", "urlaub");
}
function heuteLage(st, he, t, artInKachel) {
  if (st.laeuft) return `<b class="gross">${st.art === "ho" ? "Homeoffice" : "Büro"} seit ${esc(stempelSeit())} Uhr</b><span>Läuft seit <span id="hk-lauf">${laufText()}</span>\u00a0Std.</span>`;
  if (st.heute.ho || st.heute.dst) return `<b class="gross">Heute eingetragen</b><span>${orteText(st.heute.ho, st.heute.dst)}</span>`;
  if (tagAbwesend(t)) return `<b class="gross">${artInKachel ? HEUTE_KEIN_DIENST : artGross(t.art)}</b><span>Für heute eingetragen.</span>`;
  if (he.soll_tag) return `<b class="gross">Noch nichts eingetragen</b><span>${modulAn("stempel") ? "Starte die Stempeluhr oder trage die Zeit nach." : "Trage die Zeit ein."}</span>`;
  return `<b class="gross">Heute ist frei</b><span>Kein Arbeitstag.</span>`;
}
const HEUTE_NOTIZ = "Notiz", HEUTE_NOTIZ_NAME = "Notiz zu heute", HEUTE_NOTIZ_GESPEICHERT = "Notiz gespeichert.";
const NOTIZ_SYMBOL = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16v4zM13 7l4 4"/></svg>`;
const HEUTE_NOTIZ_IM_BLATT = "Diesen Tag mit Homeoffice und Büro in einem Kommen–Gehen änderst du im Tag-Blatt.";
function heuteWocheLaden(tag = heute) {
  const [kwJ, kw] = kwJahr(tag);
  return api("GET", `/woche/${kwJ}/${kw}`);
}
function heuteNotizDaten(z, notiz) {
  const {eintraege = [], ...tag} = eintragDaten(z, z.eintraege?.length || 0, null), [erster] = eintraege;
  const summe = art => hhmm(eintraege.filter(b => b.art === art).reduce((s, b) => s + dauerMinuten(b.dauer), 0));
  const zeit = eintraege.length === 1 && erster.kommen && !erster.echt ? {ho: "", dst: "", kommen: erster.kommen, gehen: erster.gehen, pause: erster.pause, ort: erster.art}
    : eintraege.some(b => b.kommen) ? {eintraege} : eintraege.length ? {ho: summe("ho"), dst: summe("dst"), kommen: "", gehen: "", pause: ""} : {};
  return {datum: z.datum, ...tag, ...zeit, notiz};
}
const notizNurImBlatt = z => z.ist_min > 0 && !z.eintraege?.length;
function heuteNotizHtml(t) {
  const notiz = t.notiz || "", kurz = notiz.split("\n")[0].trim();
  const name = kurz ? `${HEUTE_NOTIZ_NAME}: ${esc(kurz)}. Ändern` : `${HEUTE_NOTIZ_NAME} schreiben`;
  return `<div class="hk-notiz"><button type="button" class="leise" id="hk-notiz-knopf"${notizNurImBlatt(t) ? " data-blatt" : ""} aria-label="${name}">${NOTIZ_SYMBOL}<span>${kurz ? esc(kurz) : HEUTE_NOTIZ}</span></button>
      <div id="hk-notiz-form" role="group" aria-labelledby="hk-notiz-titel" hidden><label for="hk-notiz-text" id="hk-notiz-titel">${HEUTE_NOTIZ_NAME}</label><input type="text" id="hk-notiz-text" autocomplete="off" maxlength="${NOTIZ_MAX}" value="${esc(notiz)}" data-gespeichert="${esc(notiz)}" data-datum="${esc(t.datum)}">
      <div id="hk-notiz-fehler"></div><div class="knoepfe"><button id="hk-notiz-ok">Speichern</button><button type="button" class="leise" id="hk-notiz-zu">Abbrechen</button></div></div></div>`;
}
function heuteNotizBinden() {
  const knopf = $("#hk-notiz-knopf");
  if (!knopf) return;
  knopf.onclick = () => knopf.dataset.blatt !== undefined ? tagBearbeiten(zeitHeuteIso()) : heuteNotizZeigen(true);
  $("#hk-notiz-ok").onclick = gesperrt(heuteNotizSpeichern);
  $("#hk-notiz-zu").onclick = () => heuteNotizZeigen(false);
  $("#hk-notiz-text").onkeydown = e => {
    if (e.key === "Enter") { e.preventDefault(); $("#hk-notiz-ok").click(); }
    else if (e.key === "Escape") heuteNotizZeigen(false);
  };
}
function heuteNotizZeigen(auf, fokus = true) {
  const knopf = $("#hk-notiz-knopf"), feld = $("#hk-notiz-text");
  knopf.hidden = auf; $("#hk-notiz-form").hidden = !auf;
  if (auf) { if (fokus) feld.focus(); return; }
  feld.value = feld.dataset.gespeichert; $("#hk-notiz-fehler").replaceChildren(); delete $("#inhalt").dataset.geaendert;
  knopf.focus();
}
function heuteNotizOffen() {
  const feld = $("#hk-notiz-text");
  return feld && !$("#hk-notiz-form").hidden && feld.value !== feld.dataset.gespeichert ? {datum: feld.dataset.datum, text: feld.value, fokus: document.activeElement === feld} : null;
}
function heuteNotizWiederOeffnen(offen) {
  if (!offen || $("#hk-notiz-text")?.dataset.datum !== offen.datum) return;
  heuteNotizZeigen(true, offen.fokus); $("#hk-notiz-text").value = offen.text; $("#inhalt").dataset.geaendert = 1;   // Neuzeichnen löschte das Merkmal, kein Eingabeereignis setzt es neu
}
async function heuteNotizSpeichern() {
  const feld = $("#hk-notiz-text"), {datum} = feld.dataset;
  try {
    const z = (await heuteWocheLaden(isoZuDatum(datum))).tage.find(x => x.datum === datum);
    if (notizNurImBlatt(z)) { formFehler($("#hk-notiz-fehler"), HEUTE_NOTIZ_IM_BLATT, {feld}); return false; }
    const r = await api("PUT", "/tag", heuteNotizDaten(z, feld.value));
    rueckgaengigZeigen(r, HEUTE_NOTIZ_GESPEICHERT) || toast(HEUTE_NOTIZ_GESPEICHERT);
    feld.dataset.gespeichert = feld.value; // sonst hielte das Neuzeichnen die Notiz für ungespeichert und öffnete das Feld wieder
    await zeigen();
    $("#hk-notiz-knopf")?.focus({preventScroll: true});
    return true;
  } catch (e) { formFehler($("#hk-notiz-fehler"), e.message, {feld}); return false; }
}
function heuteKarte(st, he, t, datum, artInKachel = false, mitNotiz = true) {
  const korrektur = st.laeuft && beginnKorrigierbar() ? `<button class="leise"${md("stempel")} ${kl("beginnKorrigieren")}>Beginn korrigieren</button>` : "";
  const blattKnopf = einOrt() && modulAn("stempel") ? `<button class="leise" id="hk-blatt" ${kl("stempelBlatt")}>Stempeluhr</button>` : "";   // der Hauptknopf bucht dann sofort
  const pause = st.laeuft && !gehenNachtragen() ? `<button class="leise"${md("stempel")} id="hk-pause" ${kl("pauseMachen")}>${STEMPEL_PAUSE}</button>` : "";
  return `<div class="card kachel heute-karte"><span>${datum}</span><div>${heuteLage(st, he, t, artInKachel)}</div>
      <div class="knoepfe"><button class="prim"${md("stempel")} id="hk-gehen" ${kl(hauptKnopfAktion())} aria-label="${esc(hauptKnopfName(st))}">${esc(stempelKnopf(st))}</button>${pause}${korrektur}${blattKnopf}<button class="${modulAn("stempel") ? "leise" : "prim"}" ${kl("heuteEintragen")} title="Heute eintragen (N)" aria-keyshortcuts="N">Heute eintragen</button></div>${mitNotiz ? heuteNotizHtml(t) : ""}${st.laeuft ? pflichtHinweisHtml() : ""}</div>`;
}

const QUOTE_KACHELN = ["quotekarte_monat", "quotekarte_jahr"];
const QUOTE_KACHEL_NAME = "HO-Quote";                                   // Name des Links: „HO-Quote November“ (enthält das sichtbare „Quote November“)
const QUOTE_TRENNER = " · ";
function quoteKarte(art, [titel, ziel, name], ampel, zahlen, [q, quote, rot, grenze]) {
  if (einOrt()) return "";
  const id = `qk-${art}`, kopf = `${kachelKopf(titel, ziel, id, name)}<div id="${id}-w">${ampel}</div>`;
  return `<div class="card kachel klickbar quote q-${art}">${quoteKopfHtml(q, quote, rot, kopf, `<small id="${id}-z">${quoteZeilen(zahlen)}</small>`, "", true, grenze)}</div>`;
}
const quoteZeilen = zeilen => zeilen.map(z => z.filter(Boolean).join(QUOTE_TRENNER)).filter(Boolean).join("<br>");
function quoteZahlenMonat(mo, ho) {
  const rest = mitGrenze() ? `noch ${einheitFest(ho.monat_block.rest)} HO möglich (${einheitFest(tage(ho.monat_block.rest_tage))} und ${einheitFest(ho.monat_block.rest_tage_std)})` : "";
  return [einOrt() ? [] : [`${einheitFest(mo.text.ho)} HO`, `${einheitFest(mo.text.dst)} Büro`], [rest]];
}
function quoteZahlenJahr(ja, qa) {
  const jp = ja.jahr_prognose;
  if (!jp || !mitGrenze() || endeOffen(jp)) return [einOrt() ? [] : [`${einheitFest(ja.text.ho)} HO`, `${einheitFest(ja.text.dst)} Büro`]];
  const ende = [`Prognose Jahresende <b class="${esc(quoteFarbe(qa, "jahr", jp.status === "ueber"))}">${einheitFest(jp.quote_ende)}</b>`];
  if (jp.status === "ueber") return [ende, [`${einheitFest(jp.reserve + " Std.")} zu viel HO`]];
  return [ende, [`${einheitFest(jp.reserve + " Std.")} (${einheitFest(tage(jp.reserve_tage))})`, `Luft bis ${jp.grenze ?? KONFIG.ho_grenze}\u00a0%`]];
}
function startQuoteDaten(qa, mo, ho, ja) {
  const km = qa?.karte, jl = qa?.jahr?.karte || ja, ml = km || mo;
  return {monat: [quoteAmpelHtml(qa, "monat"), quoteZahlenMonat(ml, km || ho), [ml.summe.quote, ml.text.quote, quoteFarbe(qa, "monat", ml.rot) === "rot"]],
    jahr: [quoteAmpelHtml(qa, "jahr"), quoteZahlenJahr(jl, qa), [jl.gesamt.quote, jl.text.quote, quoteFarbe(qa, "jahr", jl.rot) === "rot", jl.jahr_prognose?.grenze]]};
}
const startQuoteTeile = qd => Object.fromEntries(Object.entries(qd).flatMap(([art, [ampel, zahlen, werte]]) => [
  [art + "-ring", [`#inhalt .quote.q-${art} .ring`, ring(...werte), true]], [art + "-ampel", [`#qk-${art}-w`, ampel]], [art + "-zeilen", [`#qk-${art}-z`, quoteZeilen(zahlen)]]]));
const UEBERSICHT_GRUPPEN = {kennzahlen: ["tag", "woche", "gleitzeit"], quote: QUOTE_KACHELN, konten: ["urlaub", "krank", "freizeit"]};
const GRUPPE_KARTE = {konten: "card kachel"};                         // Gruppen, die selbst als eine Karte erscheinen (ihre Kacheln ohne eigenen Rahmen)
const gruppeVon = id => Object.keys(UEBERSICHT_GRUPPEN).find(g => UEBERSICHT_GRUPPEN[g].includes(id));
const kachelDa = id => UEBERSICHT_KACHELN.find(k => k.id === id)?.da() ?? true;
function uebersichtReihe(teile, stand) {
  const ids = stand.folge.filter(id => !stand.aus.includes(id) && teile[id] && kachelDa(id)), html = [];
  for (let i = 0; i < ids.length; i++) {
    const g = gruppeVon(ids[i]);
    if (!g) { html.push(teile[ids[i]]); continue; }
    let ende = i;
    while (ende < ids.length && gruppeVon(ids[ende]) === g) ende++;
    const teil = ids.slice(i, ende);
    html.push(`<div class="${[GRUPPE_KARTE[g], "kachelreihe", "kachelreihe-" + g].filter(Boolean).join(" ")}" data-stil="--anzahl:${ende - i}">${teil.map(id => teile[id]).join("")}</div>`);
    i = ende - 1;
  }
  return html.join("");
}

let EINRICHTUNG = null;                                               // {schritt, pr: Antwort von GET /api/profile, werte: Eingaben der Schritte}
const EI_WERKTAGE = ["Mo", "Di", "Mi", "Do", "Fr"];
const EI_SEIT = [["heute", "Ab heute"], ["jahresbeginn", "Seit Jahresbeginn"]], EI_SEIT_VORGABE = "heute";   // Werte wie db.EINRICHTUNG_SEIT; „ab heute“ ändert nichts an den Daten
const EI_ZU_STARTWERTEN = "startwerte", EI_STARTWERTE_ZIEL = "#/einstellungen/person";   // „Fertig, dann zu den Startwerten“: erst speichern, dann dorthin
const EI_WOCHENSTUNDEN = 40, EI_GRENZE = 80, EI_URLAUBSTAGE = 30, EI_DIENST = "angestellt", EI_DIENST_BEAMTE = "beamte_by";   // Vorgaben, wenn weder Eingabe noch Regel einen Wert haben (wie konfig.STANDARD)
const EI_FEHLER_FELD = [["Bundesland", 2, "#ei-bl"], ["Wochenstunden", 3, "#ei-ws"], ["Arbeitstage", 3, "#ei-tage"], ["HO-Grenze", 4, "#ei-grenze"], ["Urlaubstage", 5, "#ei-ut"]];
function einrichtungSchritte() {
  return [...(einrichtungVorlagen().length >= 2 ? [1] : []), 2, 3, ...(hoModus() === "grenze" ? [4] : []), 5, 6];
}
const einrichtungVorlagen = () => (EINRICHTUNG?.pr?.profile || []).filter(x => x.fest && x.aktiv);
const einrichtungWert = k => EINRICHTUNG.werte[k] ?? KONFIG[k];
function einrichtungInhalt(schritt) {
  const w = einrichtungWert;
  if (schritt === 0) return ["Nutzt du die App schon auf einem anderen Gerät?", `<small>Dann holst du deine Daten per Synchronisieren oder aus einer Sicherung, Regeln inklusive.</small>
    <div class="knoepfe"><button type="button" ${kl("umzugBlatt")}>Ja, Daten holen</button><button class="prim" ${kl("einrichtungWeiter")}>Nein, neu beginnen</button></div>`];
  const g = EINRICHTUNG.pr?.gewaehlt;            // schon gewählt (nur einmal möglich, konfig.profil_waehlen): gedrückt, die anderen gesperrt
  if (schritt === 1) return ["Wie arbeitest du?", `<small>Die App stellt Regeln und Seiten darauf ein. Ändern kannst du das später unter ${weg("einstellungen", "module")}.</small>
    <div class="profil-wahl">${einrichtungVorlagen().map(x => `<button type="button" class="${x.name === g ? "gew" : ""}"${g ? ` aria-pressed="${x.name === g}"` : ""}${g && x.name !== g ? " disabled" : ""} ${kl("profilWaehlen", x.name)}><b>${esc(x.name)}</b><small>${esc(x.beschreibung || "")}</small></button>`).join("")}</div>`];
  if (schritt === 2) return ["In welchem Bundesland arbeitest du?", `<label for="ei-bl">Bundesland (für die Feiertage)</label><select id="ei-bl">${Object.entries(BUNDESLAENDER).map(([c, n]) => `<option value="${c}"${c === w("bundesland") ? " selected" : ""}>${n}</option>`).join("")}</select>`];
  if (schritt === 3) return ["Wie viel arbeitest du?", `<p class="hinweis">Vorlage wählen oder selbst eintragen:</p>${vorlagenKnoepfe("einrichtungVorlage")}<label for="ei-ws">Stunden pro Woche</label>${stepper("ei-ws", Number(w("wochenstunden")) || EI_WOCHENSTUNDEN, 0.5, 1)}
    <label id="ei-tage-titel">Arbeitstage</label><div class="tage-wahl" id="ei-tage" role="group" aria-labelledby="ei-tage-titel">${EI_WERKTAGE.map(t => `<label><input type="checkbox" value="${t}"${String(w("arbeitstage")).split(",").includes(t) ? " checked" : ""}>${t}</label>`).join("")}</div>
    <label for="ei-dv">Dienstverhältnis (Frist für den Resturlaub)</label><select id="ei-dv">${Object.entries(DIENSTVERHAELTNISSE).map(([c, n]) => `<option value="${c}"${c === (w("dienstverhaeltnis") || EI_DIENST) ? " selected" : ""}>${n}</option>`).join("")}</select>
    <p class="hinweis">Teilzeit mit Stunden je Tag stellst du später unter ${weg("einstellungen", "arbeitszeit")} ein.</p>`];
  if (schritt === 4) return ["Wie hoch ist deine Homeoffice-Grenze?", `<label for="ei-grenze">Höchstens so viel Prozent der Arbeitszeit im Homeoffice</label>${stepper("ei-grenze", Number(w("ho_grenze")) || EI_GRENZE, 1, 1)}`];
  if (schritt === 6) return ["Seit wann erfasst du hier?", einrichtungSeitHtml(w("seit") || EI_SEIT_VORGABE)];
  return ["Wie viele Urlaubstage hast du im Jahr?", `<label for="ei-ut">Urlaubstage pro Jahr</label>${stepper("ei-ut", w("urlaub_tage") === "" ? "" : Number(w("urlaub_tage") ?? EI_URLAUBSTAGE), 1, 0)}`];
}
const EI_STARTWERTE_TEILE = [["", "Zeiten"], ["urlaub", "Urlaub"], ["krank", "Kranktage"]];
function einrichtungStartwerteTeile() {
  return EI_STARTWERTE_TEILE.filter(([modul]) => !modul || modulAn(modul)).map(([, name]) => name).join(", ");
}
function einrichtungSeitHtml(wahl) {
  return `<div class="tage-wahl" id="ei-seit" role="radiogroup" aria-labelledby="ei-titel">${EI_SEIT.map(([v, t]) => `<label><input type="radio" name="ei-seit" value="${v}"${v === wahl ? " checked" : ""}>${t}</label>`).join("")}</div>
    <p class="hinweis">Ab heute: Deinen Stand dieses Jahres bis gestern (${einrichtungStartwerteTeile()}) trägst du als Startwerte ein (${esc(weg("einstellungen", "person"))}). Seit Jahresbeginn: Du trägst die Tage seit dem 01.01. selbst nach.</p>
    <div class="knoepfe"><button type="button" ${kl("einrichtungFertig", EI_ZU_STARTWERTEN)}>Fertig, dann zu den Startwerten</button></div>`;
}
function einrichtungKarte() {
  const s = EINRICHTUNG.schritt, folge = einrichtungSchritte(), nr = folge.indexOf(s) + 1, [titel, felder] = einrichtungInhalt(s);
  const weiter = s === 1 && !EINRICHTUNG.pr?.gewaehlt ? "" : s === folge.at(-1) ? `<button class="prim" ${kl("einrichtungFertig")}>Fertig</button>` : `<button class="prim" ${kl("einrichtungWeiter")}>Weiter</button>`;
  return `<section class="card kachel breit einrichtung" id="einrichtung" aria-labelledby="ei-kopf"><h2 id="ei-kopf">Erster Start</h2>${nr ? `<p class="hinweis">Schritt ${nr} von ${folge.length}</p>` : ""}
    <div><p id="ei-titel" tabindex="-1">${titel}</p>${felder}</div><div id="ei-fehler"></div>
    <div class="knoepfe">${nr > 0 ? `<button class="leise" ${kl("einrichtungZurueck")}>Zurück</button>` : ""}<button class="leise" ${kl("einrichtungUeberspringen")}>Überspringen</button>${nr > 0 ? weiter : ""}</div></section>`;
}
async function einrichtungHtml() {
  if (!DEMO?.leer || DEMO.aktiv) return "";
  if (!await einrichtungOffen()) { EINRICHTUNG = null; return ""; }
  EINRICHTUNG ??= {schritt: 0, pr: await api("GET", "/profile").catch(() => null), werte: {}};
  return einrichtungKarte();
}
function einrichtungMerken() {
  const w = EINRICHTUNG.werte;
  if ($("#ei-bl")) w.bundesland = $("#ei-bl").value;
  if ($("#ei-ws")) { w.wochenstunden = $("#ei-ws").value.trim(); w.arbeitstage = [...document.querySelectorAll("#ei-tage input:checked")].map(x => x.value).join(","); }
  if ($("#ei-dv")) w.dienstverhaeltnis = $("#ei-dv").value;
  if ($("#ei-grenze")) w.ho_grenze = zahlFeld("#ei-grenze");
  if ($("#ei-ut")) w.urlaub_tage = zahlFeld("#ei-ut");
  if ($("#ei-seit")) w.seit = $("#ei-seit input:checked")?.value || EI_SEIT_VORGABE;
}
function einrichtungZeigen(schritt) {
  einrichtungMerken(); EINRICHTUNG.schritt = schritt; einrichtungZeichnen();
}
function einrichtungZeichnen() {
  const k = $("#einrichtung"); if (!k) return;
  k.outerHTML = einrichtungKarte(); beschriften($("#einrichtung")); ueberschriftFokus($("#ei-titel"));
}
function einrichtungWeiter() { const f = einrichtungSchritte(); einrichtungZeigen(f[f.indexOf(EINRICHTUNG.schritt) + 1] ?? f[0]); }
function einrichtungZurueck() { const f = einrichtungSchritte(); einrichtungZeigen(f[f.indexOf(EINRICHTUNG.schritt) - 1] ?? 0); }
async function einrichtungEnde(text) {
  EINRICHTUNG = null; DEMO = await api("GET", "/demo").catch(() => DEMO);
  if (text) toast(text);
  seitenCacheLeeren(); zeigen();
}
async function einrichtungFertig(ziel) {
  einrichtungMerken();
  const {seit = EI_SEIT_VORGABE, ...eingaben} = EINRICHTUNG.werte;         // „seit“ ist keine Regel, es geht nur an PUT /einrichtung
  const werte = {...eingaben, ...(eingaben.dienstverhaeltnis === EI_DIENST_BEAMTE && {kind_krank_dienst: EI_DIENST_BEAMTE})};
  try {
    KONFIG = (await api("PUT", "/konfig", {werte, modus: "rueckwirkend"})).werte;
    await api("PUT", "/einrichtung", {stand: "fertig", seit});
  } catch (e) { einrichtungFehler(e.message); return; }
  darstellung(); await einrichtungEnde("Eingerichtet.");
  if (ziel === EI_ZU_STARTWERTEN) location.hash = EI_STARTWERTE_ZIEL; else rundgangAngebot();
}
function einrichtungFehler(text) {
  const [, schritt, feld] = EI_FEHLER_FELD.find(([anfang]) => text.startsWith(anfang)) || [];
  if (schritt !== EINRICHTUNG.schritt && einrichtungSchritte().includes(schritt)) einrichtungZeigen(schritt);
  formFehler($("#ei-fehler"), text, {feld: feld && $(feld)});
}
async function einrichtungUeberspringen() {
  try { await api("PUT", "/einrichtung", {stand: "uebersprungen"}); } catch (e) { toastFehler(e.message); return; }
  einrichtungEnde("");
}
async function profilWaehlen(name) {
  if (name === EINRICHTUNG.pr?.gewaehlt) { einrichtungWeiter(); return; }    // schon gewählt: ein zweites POST würde nur „schon gewählt“ melden
  let r;
  try { r = await api("POST", "/profile/wahl", {name}); } catch (e) { formFehler($("#ei-fehler"), e.message); return; }
  const x = r.profile.find(p => p.name === name) || {};
  if (x.akzent) speicher.s("ho_akzent", x.akzent);
  if (x.farbe) speicher.s("ho_farbe", x.farbe);
  KONFIG = (await api("GET", "/konfig")).werte; darstellung(); navAnpassen();
  EINRICHTUNG.pr = {...EINRICHTUNG.pr, gewaehlt: name}; EINRICHTUNG.werte = {};   // die Vorlage bringt eigene Werte mit
  einrichtungWeiter();
}
function einrichtungVorlage(name) {
  einrichtungMerken();
  Object.assign(EINRICHTUNG.werte, VORLAGEN[name]);
  einrichtungZeichnen();
  toast(`Vorlage „${name}“ eingetragen.`);
}
function rundgangAngebot() {
  blatt(`<h3>Kurzer Rundgang?</h3><p class="hinweis">In ein paar kurzen Seiten zeigt die App, wo was steht.</p>
    <div class="knoepfe"><button class="prim" ${kl("rundgangStart")}>Rundgang starten</button><button ${kl("blattZu")}>Später</button></div>`);
}

const ANPASSEN_SYMBOL = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg>`;
const krankKachelZusatz = kr => [kr.krank_start > 0 ? `${kr.krank_start} aus Startwerten` : "", `${kr.attest} mit Attest`, `${kr.im_dienst} im Dienst`]
  .filter(Boolean).map(t => `<span class="am-stueck">${t}</span>`).join("<br>") + ' <span class="am-stueck">(kein Kranktag)</span>';
async function seiteStart() {
  const mein = zeigenZaehler;                                         // Anforderung von zeigen(): eine überholte setzt DEMO nicht mehr
  let notizOffen = heuteNotizOffen();
  const notizMerken = () => { notizOffen = heuteNotizOffen(); };   // nach jedem Warten neu lesen: was bis dahin getippt wurde, geht mit
  const j = heute.getFullYear(), m = heute.getMonth() + 1;
  const kw = kwJahr(heute)[1];
  const qaLaden = quoteAmpelLaden(j, m);
  const [mo, ja, ho, wo, gz, kr, st, he, zt, jwAntwort, gv, dm] = await Promise.all([api("GET", `/monat/${j}/${m}`), api("GET", `/jahr/${j}`), api("GET", `/horest/${j}/${m}`),
    heuteWocheLaden(), api("GET", "/gleitzeit"), api("GET", `/krank/${j}`), api("GET", "/stempel"), api("GET", "/heute"), zutunLaden(),
    api("GET", "/jahreswechsel").catch(() => null), gleitzeitVerlauf("woche", zeitHeuteIso(), true),   // nur Zusatz: ohne sie bleibt der Live-Stand
    api("GET", "/demo").catch(() => DEMO)]);   // jedes Mal neu: nach dem ersten Eintrag stimmen Demo-Karte und Einrichtung
  if (mein !== zeigenZaehler) return "";                              // zeigen() verwirft die Seite ohnehin
  notizMerken();
  DEMO = dm;
  const stempelZiel = hashTeile()[1] === "stempel";                    // Ziel „Gehen nachtragen“ aus „Zu tun“
  const nachherSeite = () => { gzVerlaufEinpassen(); heuteNotizBinden(); heuteNotizWiederOeffnen(notizOffen); if (stempelZiel) { history.replaceState(history.state, "", "#/start"); stempelBlatt(); } };
  stempelStandNr++; stempelDaten = st; stempelDaten.t0 = Date.now(); stempelAnzeige();   // ein neuer Stand: eine späte Antwort von stempelAuffrischen darf ihn nicht überschreiben
  const wahl = await einrichtungHtml();
  notizMerken();
  const stand = uebersichtLesen();
  const tagHeute = wo.tage.find(x => x.datum === iso(j, m, heute.getDate())) || {datum: iso(j, m, heute.getDate())};   // Kachel und Karte Heute
  const langes = heute.toLocaleDateString("de-DE", {weekday: "long", day: "numeric", month: "long"});
  const heuteOben = heuteKarte(st, he, tagHeute, langes, stand.folge.includes("tag") && !stand.aus.includes("tag"), !wahl);
  ZUTUN_IDS = (zt?.eintraege || []).map(e => e?.id);
  const angebot = dm?.angebot ? `<div class="card kachel breit demo-angebot"><span>Noch keine Einträge</span><div><b class="gross">Erst einmal ausprobieren?</b><small>Die Demo füllt eine getrennte Beispiel-Datenbank mit zufälligen Beispieltagen, passend zu deinen Regeln. Deine echten Daten bleiben leer und unberührt.</small></div>
      <div class="knoepfe"><button class="prim" ${kl("demoStart")}>Mit Beispieldaten ausprobieren</button><a class="btn" href="#/einstellungen/arbeitszeit">Eigene Regeln einrichten</a></div></div>` : "";
  if (wahl) { zutunZahlSetzen(0); window.nachher = nachherSeite; return `<div class="dash">${wahl}${angebot}${heuteOben}</div>`; }
  const qa = await qaLaden, qd = startQuoteDaten(qa, mo, ho, ja);
  notizMerken();
  window.nachher = () => { nachherSeite(); if (!einOrt() && mein === zeigenZaehler) quoteLiveSetzen(j, m, qa, q => startQuoteTeile(startQuoteDaten(q, mo, ho, ja))); };
  const ztSicht = zutunOhneAmpel(zt, ampelnWarnend(qa, stand.aus));
  zutunZahl(ztSicht);
  const {dringend, hinweise} = zutunTeilen(ztSicht);
  const zutunOben = zutunAn() ? zutunKarte(dringend) : "";
  gehenVergessenPruefen();                                            // nicht neben der Karte „Erster Start“ (die Grundlage sieht sie erst nach dem Zeichnen)
  const u = ja.urlaub;
  const teile = {
    quotekarte_monat: quoteKarte("monat", [`Quote ${MONATE[m - 1]}`, mitGrenze() ? "horest" : "monat", `${QUOTE_KACHEL_NAME} ${MONATE[m - 1]}`], ...qd.monat),
    quotekarte_jahr: quoteKarte("jahr", [`Quote ${j}`, "jahr", `${QUOTE_KACHEL_NAME} ${j}`], ...qd.jahr),
    zutun: zutunKarte(hinweise, zutunOben ? ZUTUN_HINWEISE_ID : ZUTUN_ID),                               // nur Hinweise; „Attest fehlt“ (rot) steht oben unter Heute
    jahreswechsel: jahreswechselKarte(jwAntwort),
    tag: heuteKachel(tagHeute, wo.tagesziel),
    woche: wocheKachel(wo, kw),
    gleitzeit: gleitzeitKachel(gz, gv),
    urlaub: urlaubKachel(u),
    freizeit: kachel("Freizeitkonto", freizeitStand(gz.freizeit_min, gz.freizeit), FREIZEIT_TEXT, "sondertage", "", "freizeit"),
    krank: kachel("Krank " + j, einheitFest(tage(kr.kranktage)), krankKachelZusatz(kr), "krank", "", "krank"),
  };
  return `<div class="dash">
    ${angebot}
    ${heuteOben}
    ${zutunOben}
    ${uebersichtReihe(teile, stand)}
    <div class="anordnen-link"><a href="#/einstellungen/aussehen/anordnen">${ANPASSEN_SYMBOL}Kacheln anpassen</a></div>
  </div>`;
}

// ---- seiten/monat.js ----
"use strict";
const ART_K = {ho: "H", ds: "B", urlaub: "U", angespart: "U", gleittag: "G", krank: "K", krank_attest: "K", krank_dienst: "KD", elternzeit: "E", freizeit: "F",
  familientag: "FT", sonderurlaub_tag: "S", kind_krank: "KK", dienstbefreiung_tag: "DB"};
const ORT_NAME = {ho: "Homeoffice", ds: "Büro"};
const WT_KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
function prognoseHtml(p, qa) {
  if (!p) return "";
  const satz = p.buero_reicht_nicht
    ? `Schon jetzt zu viel Homeoffice. Auch mit Büro an allen restlichen Tagen bleibt es über ${KONFIG.ho_grenze} % (dann ${p.varianten.at(-1).quote}).`
    : p.noetig_tage
    ? `Damit es unter ${KONFIG.ho_grenze} % bleibt, brauchst du noch mindestens <b>${p.noetig} Std.</b> Büro (etwa ${tage(p.noetig_tage)}).`
    : `Alle restlichen Tage im Homeoffice wären möglich (dann ${p.varianten[0].quote}).`;
  return `<div class="prognose ${esc(prognoseKlasse(p, qa, "monat"))} oben"><span>Prognose</span><div><p>Bei diesem Tempo: <b class="${esc(quoteFarbe(qa, "monat", !p.ohne_daten && p.auto_rot))}">${esc(tempoQuote(p))}</b></p><p>${satz}</p></div></div>`;
}

function jahresPrognoseAufklapp(p, qa) {
  if (!p) return "";
  return `<details class="jp-auf"${jpOffen ? " open" : ""}><summary><span class="am-stueck">Jahres-Prognose ${p.jahr}</span><b class="${esc(quoteFarbe(qa, "jahr", !endeOffen(p) && p.status === "ueber"))}">${esc(endeQuote(p))}</b></summary>${jahresPrognoseHtml(p, qa)}</details>`;
}
async function seiteMonat() {
  const d = zeitAnkommen(), mein = zeigenZaehler;                    // eine überholte Anforderung meldet nichts live (quoteLiveSetzen)
  const [m, verlauf, qa] = await Promise.all([api("GET", `/monat/${jahr}/${monat}`), gleitzeitVerlauf("monat", d), quoteAmpelLaden(jahr, monat)]);   // Verlauf: letzte 3 Monate (Wunsch 25.11.2026)
  const heuteIso = zeitHeuteIso(), heuteZ = m.tage.find(z => z.datum === heuteIso);
  const ansicht = speicher.l("ho_monat_ansicht", "kalender");
  tagLiveStand = heuteZ ? {t: heuteZ, titel: "Heute"} : null;
  const live = (q, ganz = true) => monatLive(m, q, heuteIso, ansicht, ganz);
  const {ml, liste, raster, kopf, prognose} = live(qa);
  window.monatDaten = m; window.famAktiv = m.familientage_aktiv;
  window.nachher = () => {
    zeitSpalte(); zeitTagSprung(); monatKlebt(); gzVerlaufEinpassen(); tagLaufend();
    if (heuteZ && mein === zeigenZaehler) quoteLiveSetzen(jahr, monat, qa, q => monatLiveTeile(live(q, false), m, heuteZ));
    if (window.scrollHeute) { window.scrollHeute = false; const h = document.querySelector(".tag.heute, .kz.heute"); if (h) h.scrollIntoView({block: "center", behavior: "smooth"}); else window.scrollTo({top: 0, behavior: "smooth"}); }
  };
  const umschalter = segHtml([["kalender", "Raster"], ["liste", "Liste"]], ansicht, {klasse: "segmitte keindruck", label: "Ansicht", klick: "monatAnsicht"});
  const pdf = `api/monat/${jahr}/${monat}.pdf`, vor = m.vor_erfassung_ab;
  return `${kopfHtml("monat", esc(`${m.name} ${m.jahr}`), "m-kal", d)}${vor ? `<div class="card">${vorErfassungHtml(vor)}</div>` : ""}
    <div class="monat-grid${vor ? " vor-erfassung" : ""}"><div class="rechts">${umschalter}<div class="card">${ansicht === "kalender" ? raster : liste}</div></div>${vor ? "" : `
    <div class="links"><div class="card"><h2>Monatsübersicht</h2>${kopf}</div>${monatPrognoseKarte(prognose)}
    <section class="card monat-zaehler" aria-labelledby="monat-zaehler-t"><div class="karte-kopf"><h2 id="monat-zaehler-t">${MONAT_ZAEHLER}</h2>${linkAn(pdf) ? `<a class="leise pdf keindruck" href="${pdf}">Monatsübersicht als PDF</a>` : ""}</div>${monatZaehlerHtml(ml.summe)}
    <div class="knoepfe monat-schnell">${nachweisKnopf(jahr, monat)}<button${md("stempel")} ${kl("stempelBlatt")}>Stempeluhr</button></div></section></div>${verlauf}`}</div>`;
}
function monatLive(m, qa, heuteIso, ansicht, ganz) {
  const heuteZ = m.tage.find(z => z.datum === heuteIso), zaehlt = !!heuteZ && !heuteZ.vor_beginn, plus = zaehlt ? laufendeMinuten() : 0, ml = quoteLiveSumme(m, qa?.karte, plus);
  const tage = m.tage.map(z => z === heuteZ ? tagMitLaufend(z, plus) : z);
  const mp = qa?.karte ? qa.karte.monat_prognose : m.monat_prognose, jp = qa?.jahr?.karte ? qa.jahr.karte.jahr_prognose : m.jahr_prognose;   // null: keine Prognose mehr
  return {ml, heute: heuteZ && tagMitLaufend(heuteZ, plus), kontoPlus: zaehlt ? laufendesKonto() : 0, kopf: monatKopfHtml(ml, qa),
    prognose: mitGrenze() ? prognoseHtml(mp, qa) + jahresPrognoseAufklapp(jp, qa) : "",
    raster: ganz && ansicht === "kalender" ? rasterHtml({...m, tage}, heuteIso) : "", liste: ganz && ansicht !== "kalender" ? monatListeHtml(m.tage, heuteIso, zaehlt ? laufendesKonto() : 0) : ""};
}
function monatLiveTeile(l, m, heuteZ) {
  return {kopf: ["#inhalt .monat-grid .links .hero", l.kopf, true], prognose: ["#inhalt .monat-prognose", monatPrognoseKarte(l.prognose), true], zaehler: ["#inhalt .monat-zaehler .zaehler", monatZaehlerHtml(l.ml.summe), true],
    zelle: ["#inhalt .kz.heute", rasterZelle(l.heute, m, heuteZ.datum), true], kw: ["#inhalt .kw.kw-heute", kwInhalt(kwTage(m.tage, heuteZ), l.kontoPlus)]};
}
const monatPrognoseKarte = p => `<div class="card monat-prognose"${p ? "" : " hidden"}>${p}</div>`;
function monatKopfHtml(m, qa) {
  const t = m.text, s = m.summe, rot = m.rot, gelb = s.quote !== null && quoteFarbe(qa, "monat", true) === "gelb";
  return quoteKopfHtml(s.quote, t.quote, quoteFarbe(qa, "monat", rot) === "rot", `<b>${esc(m.name)}</b>${quoteAmpelHtml(qa)}`, `<span>${einOrt() ? "" : `${esc(t.ho)}\u00a0HO · ${esc(t.dst)}\u00a0Büro<br>`}Ist-Zeit ${esc(t.ist)}${auffuellZeile(m)}</span>`,
    mitGrenze() ? `<span class="chip ${esc(gelb ? "gelb" : quoteFarbe(qa, "monat", rot))}">${letztesWortAmStueck(monatBewertung(s, rot, gelb))}</span>` : "", !einOrt(), m.monat_prognose?.grenze);
}
const kwVon = z => isoKw(new Date(+z.datum.slice(0, 4), +z.datum.slice(5, 7) - 1, z.tag));
const kwTage = (tage, z) => tage.filter(x => kwVon(x) === kwVon(z));
function kwInhalt(woche, plus = 0) {
  const summe = feld => woche.reduce((a, z) => a + z[feld], 0);
  const soll = summe("soll_konto_min"), saldoKw = summe("saldo_konto_min") + plus, ist = soll + saldoKw;
  const saldo = soll ? `Soll ${zeitText(soll)} · <span class="saldo ${saldoKlasse(saldoKw)}">${zeitText(saldoKw, true)}</span>` : "";
  return `<span>KW ${kwVon(woche[0])}</span><span>${ist ? "Ist " + zeitText(ist) : ""}</span><span>${saldo}</span>`;
}
function monatListeHtml(tage, heuteIso, kontoPlus) {
  const wochen = [];
  for (const z of tage) { if (!wochen.length || kwVon(wochen.at(-1)[0]) !== kwVon(z)) wochen.push([]); wochen.at(-1).push(z); }
  return wochen.map(w => { const hier = w.some(z => z.datum === heuteIso);
    return `<div class="kw${hier ? " kw-heute" : ""}">${kwInhalt(w, hier ? kontoPlus : 0)}</div>` + w.map(z => tagZeileHtml(z, heuteIso, saldoKlasse, false, true) + (z.datum === heuteIso ? '<div id="tag-laufend"></div>' : "")).join(""); }).join("");
}
const MONAT_ZAEHLER = "Im Monat";
function monatZaehlerHtml(s) {
  const reihe = (name, wert, modul = "") => modul && !modulAn(modul) ? "" : wertZeile(name, wert, "", "zeile");
  return `<div class="zaehler">${einOrt() ? "" : reihe("Tage Homeoffice", s.ho_tage) + reihe("Tage Büro", s.dst_tage)}${reihe("Arbeitstage (Soll)", s.soll_tage)}${reihe("Erholungsurlaub", s.urlaub)}${reihe("Krank", s.krank, "krank")}${reihe("Gleittage", s.gleittage, "gleittage")}</div>`;
}
const nachweisKnopf = (j, m) => navWeg("monatsnachweis") ? "" : `<a class="btn nachweis" href="#/monatsnachweis/${+j}/${+m}">Monatsnachweis</a>`;
const letztesWortAmStueck = s => s.replace(/ (\S+)$/, ' <span class="am-stueck">$1</span>');
function monatBewertung(s, rot, gelb = false) {
  if (s.quote === null) return "Noch keine Zeiten";
  if (s.an_grenze) return `An der ${KONFIG.ho_grenze}-%-Grenze`;
  return `${gelb ? (rot ? "Gerade über" : "Gerade unter") : rot ? "Über" : "Unter"} der ${KONFIG.ho_grenze}-%-Grenze`;
}
function monatAnsicht(a) { speicher.s("ho_monat_ansicht", a); zeigen(); }
const rasterArt = z => z.dst ? "ds" : z.ho ? "ho" : ART_K[z.art] ? z.art : z.befreit_min > 0 ? "dienstbefreiung_tag" : "";   // nur Stunden Dienstbefreiung: wie der ganze Tag (DB)
const istFeiertag = z => !!z.feiertag && z.frei;
const FEIERTAG_LEGENDE = '<span><i class="p feiertag" aria-hidden="true"></i>Feiertag oder freier Tag</span>';
const rasterName = a => ORT_NAME[a] || ARTEN[a];
const rasterWas = z => [z.ho ? "Homeoffice " + z.ho : "", z.dst ? "Büro " + z.dst : "", z.art ? ARTEN[z.art] || z.art : "", z.befreit_eingetragen ? [BEFREIT_NAME, z.befreit].filter(Boolean).join(" ") : "",   // gespeichert, gezählt mit Stunden
  z.feiertag ? "Feiertag " + z.feiertag : "", alterTagHinweis(z)].filter(Boolean).join(", ") || "kein Eintrag";
function rasterHtml(m, heuteIso) {
  const vorne = (new Date(m.jahr, m.monat - 1, 1).getDay() + 6) % 7;
  return `<div class="kal"><div class="kk" aria-hidden="true">${WT_KURZ.map(x => `<span>${x}</span>`).join("")}</div><div class="kg">${'<div class="kz leer"></div>'.repeat(vorne)}${m.tage.map(z => rasterZelle(z, m, heuteIso)).join("")}</div></div>${legendeHtml(m.tage)}`;
}
function rasterZelle(z, m, heuteIso) {
  const a = rasterArt(z), k = z.ho && z.dst ? "H/B" : ART_K[a] || "", istHeute = z.datum === heuteIso;
  const klasse = ["kz", a ? "t-" + a : (z.frei ? "frei" : ""), istHeute ? "heute" : "", !a && !z.frei && z.datum > heuteIso ? "zukunft" : "", istFeiertag(z) ? "feiertag" : "", alterTagHinweis(z) ? "kein-werktag" : ""].filter(Boolean).join(" ");
  const name = `${z.wt} ${z.tag}. ${MONATE[m.monat - 1]}${istHeute ? ", heute" : ""}${z.frei ? ", frei" : ""}: ${rasterWas(z)}`;
  return `<div class="${klasse}" data-d="${z.datum}"${istFeiertag(z) ? ` title="${esc(z.feiertag)}"` : ""} aria-label="${esc(name)}"><b>${z.tag}</b>${k ? `<small class="art-k" aria-hidden="true">${k}${alterTagHinweis(z) ? ALTER_TAG_ZEICHEN : ""}</small>` : ""}${z.ist_soll_min ? `<small>${zeitText(z.ist_soll_min)}</small>` : ""}</div>`;
}
function legendeHtml(tage) {
  const arten = Object.keys(ART_K).filter(a => tage.some(z => rasterArt(z) === a));
  const punkte = arten.map(a => `<span><i class="p ${ORT_NAME[a] ? a : "a-" + a}" aria-hidden="true"></i><b>${ART_K[a]}</b> ${rasterName(a)}</span>`)
    .concat(tage.some(istFeiertag) ? [FEIERTAG_LEGENDE] : [], alterTagLegende(tage));
  return punkte.length ? `<div class="legende">${punkte.join("")}</div>` : "";
}
// ---- seiten/woche.js ----
"use strict";
const WOCHE_ERKLAERUNG = "So zählt die Woche";   // Erklärtext einklappbar (D19): vier Zeilen Fließtext standen direkt auf der Karte
async function seiteWoche() {
  const d = zeitAnkommen(), [kj, kw] = kwJahr(isoZuDatum(d));
  const w = await api("GET", `/woche/${kj}/${kw}`), vor = !!w.vor_erfassung_ab, verlauf = vor ? "" : await gleitzeitVerlauf("woche", d);   // letzte 3 Wochen (Wunsch 25.11.2026), das Jahr steht auf der Seite Jahr
  window.monatDaten = {tage: w.tage}; window.famAktiv = w.familientage_aktiv;
  const zumVerlauf = hashTeile()[1] === "gleitzeit";
  wocheLiveStand = w.heute_in_woche ? w : null;
  window.nachher = () => { zeitSpalte(); zeitTagSprung(); tagLaufend(); wocheLaufend(); gzVerlaufEinpassen(); if (zumVerlauf) wocheGleitzeitZeigen(d); };
  const heuteIso = zeitHeuteIso();
  tagLiveStand = {t: w.tage.find(z => z.datum === heuteIso), titel: "Heute"};   // unter der Zeile von heute die Zeile der laufenden Uhr wie auf Tag (Auftrag 29.11.2026)
  const zeilen = wocheZeilenHtml(w.tage, heuteIso);   // Wochenende ohne Eintrag als eine Zeile (D19)
  const zeitraumText = (von, bis) => `${von.slice(8)}.${von.slice(5, 7)}.${von.slice(0, 4) === bis.slice(0, 4) ? "" : von.slice(0, 4)} – ${bis.slice(8)}.${bis.slice(5, 7)}.${bis.slice(0, 4)}`;   // Jahr nur einmal, außer über den Jahreswechsel
  return `${kopfHtml("woche", `<span class="kw-nr">KW ${w.kw}</span> <span class="kw-zeit">${zeitraumText(w.von, w.bis)}</span>`, "w-kal", d)}
    ${w.heute_in_woche ? zeitLeerHtml(w.tage, heuteIso, heuteIso) : ""}
    ${vor ? `<div class="card">${vorErfassungHtml(w.vor_erfassung_ab)}</div>` : `<div class="card" id="woche-karte">${wocheKarteHtml(wocheMitLaufend(w, laufendeMinuten()))}</div>`}
    <div class="card">${zeilen}<details class="auf woche-erklaerung"><summary>${WOCHE_ERKLAERUNG}</summary><p class="hinweis">Soll zählt an Arbeitstagen, außer bei Urlaub und Krank. Ein Gleittag bucht das Tagessoll vom Gleitzeit-Konto ab. Arbeit am Wochenende oder an Feiertagen zählt zum Freizeitkonto, nicht zur Gleitzeit. Abgebaut wird es mit der Art „Freizeitausgleich“. Den Startstand beider Konten setzt du unter „${esc(weg("einstellungen", "person"))}“, den Verlauf des Freizeitkontos siehst du unter „${esc(weg("sondertage"))}“.</p></details></div>
    ${verlauf}`;
}
// ---- seiten/horest.js ----
"use strict";
function tageText(t, std) { return t ? `etwa ${tage(t)} und ${std} Std.` : "weniger als 1 Tag"; }
function hilfe(id, text, thema) {
  return `<span class="am-wort">&#8288;<button type="button" class="hilfe-knopf" popovertarget="h-${id}" aria-label="Erklärung zu ${thema}">?</button>
    <div id="h-${id}" popover class="hilfe-pop" role="dialog" aria-label="Erklärung: ${thema}"><p>${text}</p><button type="button" popovertarget="h-${id}" popovertargetaction="hide">Schließen</button></div></span>`;
}
function restKarte(b, id, p, wahl = false, qa = null) {
  const ueber = b.ueberschritten_min > 0, g = p?.grenze ?? KONFIG.ho_grenze, art = id === "j" ? "jahr" : "monat", farbe = quoteFarbe(qa, art, b.rot);
  const thema = t => `${t} (${esc(b.titel)})`;                    // Thema eines „?“ mit Zeitraum: Monat und Jahr stehen auf einer Seite
  const zeile = (name, wert, h, klasse = "") => `<div class="zeile"><span class="mit-hilfe">${name}${h ? hilfe(id + "-" + h[0], h[1], thema(name)) : ""}</span><b class="${klasse}">${wert}</b></div>`;
  const kopf = quoteKopfHtml(b.quote_zahl, b.quote, farbe === "rot", `<h2 id="rest-${id}-t"><span class="sr">Spielraum </span>${esc(b.titel)}</h2>`,
    `<span>${einOrt() ? "" : `${esc(b.ho)}\u00a0HO \u00b7 ${esc(b.dst)}\u00a0B\u00fcro<br>`}Gearbeitet ${esc(b.ist)}${hilfe(id + "-quote", "Der Ring zeigt die Quote bis heute: HO-Zeit geteilt durch die ganze gearbeitete Zeit (HO + Büro), minutengenau.", thema("HO-Quote"))}</span>`, "", !einOrt(), g);
  return `<section class="card spiel${farbe === "gelb" ? " ring-gelb" : ""}" aria-labelledby="rest-${id}-t">${kopf}
    <div class="spiel-kern ${ueber ? "ueber" : b.rot ? "knapp" : ""}"><span class="mit-hilfe">${ueber ? "Über der Grenze um" : "Noch möglich im Homeoffice"}${hilfe(id + "-kern", ueber
      ? `So viel HO-Zeit ist schon mehr als ${g} % der Gesamtzeit. Mehr Tage im Büro senken die Quote wieder.`
      : `So viel HO-Zeit kannst du noch dazunehmen, ohne über ${g} % zu kommen, wenn du an den restlichen Tagen wie geplant (Soll) arbeitest.`,
      thema(ueber ? "Über der Grenze" : "Noch möglich im Homeoffice"))}</span>
      <b>${ueber ? b.ueberschritten : b.rest} Std.</b><small>${tageText(ueber ? b.ueber_tage : b.rest_tage, ueber ? b.ueber_tage_std : b.rest_tage_std)} (1 Tag = ${b.tag_laenge})</small>${!ueber && b.rot ? "<small>Die Quote liegt gerade über der Grenze. Der Wert gilt für den ganzen Monat und stimmt nur, wenn die Zeit aus „Büro noch nötig“ noch dazukommt.</small>" : ""}</div>
    ${p ? zeile("Bei diesem Tempo", tempoQuote(p), ["tempo", "Die Quote am Ende mit „Automatisch“: so viele Büro-Tage pro Woche wie bisher im Schnitt (bei Teilzeit bezogen auf deine Arbeitstage). Wochen mit Feiertag oder Urlaub zählen anteilig. Ohne gearbeiteten Tag im Monat zählt der Schnitt des Jahres, ohne gearbeiteten Tag im Jahr gibt es noch kein Tempo."], quoteFarbe(qa, art, !p.ohne_daten && p.auto_rot))
      + (p.buero_reicht_nicht
        ? zeile("Büro noch nötig", "nicht mehr möglich", ["dst", `Auch mit Büro an allen restlichen Tagen bleibt die Quote über ${g} %.`], "rot")
        : zeile("Büro noch nötig", `${p.noetig} · ${tage(p.noetig_tage)}`, ["dst", `So viel Zeit im Büro braucht es mindestens noch, damit die Quote unter ${g} % bleibt.`]))
      + zeile("Wenn alles Restliche HO wäre", p.varianten[0].quote, ["nurho", "Die Quote am Ende, wenn du an allen restlichen Soll-Tagen im Homeoffice arbeitest."]) : ""}
    ${p && wahl ? `<div class="buero-wahl" role="group" aria-labelledby="rest-${id}-buero"><h3 class="unter" id="rest-${id}-buero">Büro pro Woche</h3>
      <p class="hinweis">Quote am Jahresende, wenn du in den restlichen ${anzahl(p.restwochen, "Woche", "Wochen")} so oft im Büro bist. Antippen, um die Annahme zu wählen.</p>${bueroWahlHtml(p)}</div>` : ""}
    <details class="auf"><summary>So wird gerechnet</summary>
      <div class="zeile"><span>bisher gearbeitet (HO + Büro)</span><b>${b.ist}</b></div>
      <div class="zeile"><span>noch geplant (Soll der restlichen Tage)</span><b>${b.geplant}</b></div>
      <div class="zeile"><span>Gesamtzeit</span><b>${b.gesamt}</b></div>
      <div class="zeile"><span>davon ${g} % (so viel darf HO sein)</span><b>${b.grenze80}</b></div>
      <div class="zeile"><span>bisher HO</span><b>${b.ho}</b></div>
      <p class="hinweis">Soll-Tage sind deine Arbeitstage (${esc(String(KONFIG.arbeitstage).replace(/,/g, ", "))}, bei einem Abschnitt dessen Tage) ohne ${aufzaehlung(["Feiertage", "freie Tage", modulAn("urlaub") && "Urlaub", modulAn("gleittage") && "Gleittage", modulAn("krank") && "Krank"])}, im Stundenumfang deines Abschnitts (zum Beispiel Teilzeit).</p></details></section>`;
}
async function seiteHoRest() {
  const [r, qa] = await Promise.all([api("GET", `/horest/${jahr}/${monat}`), quoteAmpelLaden(jahr, monat)]);
  return `${kopfHtml("monat", `${MONATE[monat - 1]} ${jahr}`, "h-kal", `${jahr}-${pad(monat)}-01`, KOPF_SPIELRAUM)}
    <div class="gitter paar">${restKarte(r.monat_block, "m", r.monat_prognose, false, qa)}${restKarte(r.jahr_block, "j", r.jahr_prognose, true, qa)}</div>`;
}

// ---- seiten/jahr.js ----
"use strict";
const VOR_BEGINN = "vor Beginn der Erfassung";       // gleicher Text wie bericht.VOR_BEGINN
const TAG_MS = 864e5;
const standBis = ab => de(new Date(Date.parse(ab + "T00:00:00Z") - TAG_MS).toISOString().slice(0, 10));
function jahrBalken(j) {
  const ab = j.monate.some(m => !m.vor_beginn) ? j.monate.filter(m => !m.vor_beginn) : j.monate;
  const saeulen = ab.map(m => {
    const q = m.vor_beginn ? null : m.summe.quote;
    return `<a href="#/monat/${jahr}/${+m.monat}" aria-label="${esc(`${m.name}: Quote ${q === null ? "keine" : m.text.quote}${m.vor_beginn ? ", " + VOR_BEGINN : ""}${m.rot ? ", über der Grenze" : ""}`)}"><i class="${q === null ? "nix" : (m.rot ? "rot" : "")}" data-stil="height:${q === null ? 3 : Math.max(3, Math.min(130, q * 130))}px"></i><span>${esc(m.name.slice(0, 3))}</span></a>`;
  }).join("");
  return `<div class="balken">${mitGrenze() ? `<div class="linie" data-stil="bottom:${Math.round(155 * KONFIG.ho_grenze / 100)}px"><small>${KONFIG.ho_grenze} %</small></div>` : ""}${saeulen}</div>`;
}
async function seiteJahr() {
  const ampelMonat = jahr === heute.getFullYear() ? heute.getMonth() + 1 : 1, mein = zeigenZaehler;
  const [j, verlauf, qa] = await Promise.all([api("GET", `/jahr/${jahr}`), gleitzeitVerlauf("jahr", jahr), quoteAmpelLaden(jahr, ampelMonat)]);
  if (j.vor_erfassung_ab) return karteMitTitel("jahr-t", `Jahr ${esc(jahr)}`, vorErfassungHtml(j.vor_erfassung_ab), {klasse: "jahr-karte"});
  const live = q => jahrLive(j, q, ampelMonat);
  window.nachher = () => { gzVerlaufEinpassen(); if (jahr === heute.getFullYear() && mein === zeigenZaehler) quoteLiveSetzen(jahr, ampelMonat, qa, q => jahrLiveTeile(live(q), q)); };
  const jl = live(qa);
  const start = j.gesamt.start ? `<p class="hinweis">Stand bis ${standBis(j.gesamt.start.ab)} (Startwerte)</p>` : "";
  const kopf = ["Monat", ...(einOrt() ? ["Ist"] : ["Quote", "HO", "Büro", ["T <br>HO", ' class="t"'], ["T <br>Büro", ' class="t"']]), ["Url", ' class="u"'], "Soll"];
  const erklaerung = `<p class="hinweis">${einOrt() ? "Ist = gearbeitete Stunden." : 'HO und Büro = Stunden im Homeoffice und im Büro. <span class="t">T HO = Tage nur im Homeoffice, T Büro = Tage im Büro (auch mit HO am selben Tag).</span>'} Soll = Arbeitstage laut Abschnitt.</p>`;
  return karteMitTitel("jahr-t", `Jahr ${jahr} – Ist`, `${jahrKopfHtml(jl, qa)}${start}
    ${jahrRasterHtml(jl)}
    ${einOrt() ? "" : jahrBalken(jl)}`, {klasse: "jahr-karte"})
    + karteMitTitel("jahr-monate-t", `Monate ${jahr}`, tabelleHtml(kopf, jahrTabelleZeilen(jl), {klasse: "jahr-tab", label: `Monate ${jahr}`, huelle: "jahr-tbl", nach: erklaerung})
      + exportKnoepfe([["Jahres-PDF", `api/jahr/${jahr}.pdf`]], `Jahresrückblick ${jahr}`)) + verlauf;
}
function jahrLive(j, qa, monatNr) {
  const ab = j.gesamt.start?.ab, laufend = j.jahr === heute.getFullYear() && !j.monate[monatNr - 1].vor_beginn && (!ab || ab <= zeitHeuteIso());
  const plus = laufend ? laufendeMinuten() : 0;
  return {...quoteLiveSumme(j, qa?.jahr?.karte, plus, "gesamt"), monate: j.monate.map(m => m.monat === monatNr && laufend ? quoteLiveSumme(m, qa?.karte, plus) : m)};
}
const jahrLiveTeile = (j, qa) => ({kopf: ["#inhalt .jahr-karte .hero", jahrKopfHtml(j, qa), true], raster: ["#inhalt .jahr-karte .raster", jahrRasterHtml(j), true],
  balken: ["#inhalt .jahr-karte .balken", einOrt() ? "" : jahrBalken(j), true], tabelle: ["#inhalt .jahr-tab tbody", jahrTabelleZeilen(j)]});
const jahrKopfHtml = (j, qa) => quoteKopfHtml(j.gesamt.quote, j.text.quote, quoteFarbe(qa, "jahr", j.rot) === "rot", `<b>${j.jahr} gesamt</b>${quoteAmpelHtml(qa, "jahr")}`, `<span>${einOrt() ? "" : `${j.text.ho} HO · ${j.text.dst} Büro<br>`}Ist-Zeit ${j.text.ist}${auffuellZeile({summe: j.gesamt, text: j.text})}</span>`, "", !einOrt(), j.jahr_prognose?.grenze);
const jahrRasterHtml = j => `<div class="raster">${einOrt() ? "" : `<div class="ho"><b>${j.gesamt.ho_tage}</b><span>Tage HO</span></div><div class="ds"><b>${j.gesamt.dst_tage}</b><span>Tage Büro</span></div>`}<div><b>${j.gesamt.urlaub}</b><span>Erholungsurlaub</span></div><div${md("krank")}><b>${j.gesamt.krank}</b><span>Krank</span></div></div>`;
function jahrTabelleZeilen(j) {
  const werte = (s, t, rot) => einOrt() ? `<td>${t.ist}</td>` : `<td class="${rot ? "rot" : ""}">${t.quote}${rot ? '<span class="sr"> über der Grenze</span>' : ""}</td><td>${t.ho}</td><td>${t.dst}</td><td class="t">${s.ho_tage}</td><td class="t">${s.dst_tage}</td>`;
  const zeile = (name, s, t, rot, m) => `<tr class="${m ? "klick" : ""}" ${m ? kl("monatOeffnen", m) : ""}><td>${name}</td>${werte(s, t, rot)}<td class="u">${s.urlaub}</td><td>${s.soll_tage}</td></tr>`;
  return jahrMonatsZeilen(j.monate, zeile) + startZeile(j.gesamt.start) + zeile("<b>Summe</b>", j.gesamt, j.text, j.rot, 0);
}

function jahrMonatsZeilen(monate, zeile) {
  const kurz = m => m.name.slice(0, 3), vor = monate.filter(m => m.vor_beginn), spalten = einOrt() ? 4 : 8;
  const name = vor.length > 1 ? `${kurz(vor[0])}–${kurz(vor.at(-1))}` : vor.length ? kurz(vor[0]) : "";
  const sammel = vor.length ? `<tr class="vor-beginn"><td colspan="${spalten}">${name}: ${VOR_BEGINN}</td></tr>` : "";
  return sammel + monate.filter(m => !m.vor_beginn).map(m => zeile(kurz(m), m.summe, m.text, m.rot, m.monat)).join("");
}
function startZeile(st) {
  if (!st) return "";
  const name = `Startwerte bis ${standBis(st.ab)}`, OHNE = "<td>–</td>", OHNE_T = '<td class="t">–</td>';
  return einOrt() ? `<tr class="start-zeile"><td>${name}</td><td>${zeitText(st.ho_min + st.dst_min)}</td><td>${st.urlaub}</td>${OHNE}</tr>`
    : `<tr class="start-zeile"><td colspan="2">${name}</td><td>${zeitText(st.ho_min)}</td><td>${zeitText(st.dst_min)}</td>${OHNE_T}${OHNE_T}<td class="u">${st.urlaub}</td>${OHNE}</tr>`;
}
function monatOeffnen(m) { monat = m; location.hash = "#/monat/" + jahr + "/" + m; }
// ---- seiten/urlaub.js ----
"use strict";
function kartenFehler(feld, text) {
  const karte = $(feld)?.closest(".card"); if (!karte) { toast(text); return; }
  let box = karte.querySelector(".karten-fehler"); if (!box) { box = document.createElement("div"); box.className = "karten-fehler"; karte.appendChild(box); }
  box.id ||= "kf-" + ($(feld).id || "feld");
  formFehler(box, text, {feld: $(feld)});
}
async function familientageSchalten(an) {
  try { await api("PUT", "/familientage", {jahr, aktiv: an}); zeigen(); }
  catch (e) { const haken = $("[data-wechsel=familientageSchalten]"); if (haken) haken.checked = !an; kastenFehler($("#fam-fehler"), e.message); }
}
function planenZeigen() {
  if (history.state?.planungGezeigt) return;
  history.replaceState({...history.state, planungGezeigt: true}, "");
  const knopf = $("#inhalt .pl-neu");
  knopf?.scrollIntoView({block: "center"}); knopf?.focus();
}
function urlaubZiel() {
  const ziel = hashTeile().at(-1);
  if (ziel === "planung") planenZeigen();
}
async function seiteUrlaub() {
  const html = await urlaubKarten();
  if (window.urlaubDaten.vor_erfassung_ab) return html;      // vor dem Beginn nur der Satz: nichts zu binden, keine Planung
  window.nachher = () => { urlaubBinden(); urlaubZiel(); };
  if (!modulAn("planung")) return html;
  window.nachher = async () => {
    urlaubBinden();
    urlaubZiel();
    const mein = zeigenZaehler, ziel = $("#planung");
    try {
      const h = await seitePlanung(), binden = window.nachher;
      window.nachher = null;
      if (mein !== zeigenZaehler || !ziel?.isConnected) return;
      ziel.innerHTML = h; beschriften(ziel); if (binden) binden();
    } catch (e) { if (ziel?.isConnected) ziel.innerHTML = meldung(e.message); }
  };
  return html + `<section id="planung" aria-label="Urlaubsplanung"><div class="lade" role="status" aria-busy="true" aria-label="Urlaubsplanung lädt …"></div></section>`;
}
const zusatzZeile = (u, z) => u.zusatzurlaub ? z("davon Zusatzurlaub", komma(u.zusatzurlaub)) : "";
const kuerzungZeile = (u, z) => u.elternzeit_kuerzung ? z("gekürzt wegen Elternzeit", "−" + komma(u.elternzeit_kuerzung)) : "";
function fristZeilen(u, z) {
  if (!u.frist || !u.frist_offen) return "";
  const vorjahr = jahr - 1, bis = de(u.frist).slice(0, 6);
  if (!u.frist_vorbei) return z(`Resturlaub ${vorjahr} bis ${bis}`, komma(u.frist_offen));
  return (u.frist_angespart ? z(`Angespart aus ${vorjahr}`, komma(u.frist_angespart)) : "")
    + (u.frist_verfallen ? z(u.frist_sicher ? "Verfallen" : "Verfallen (voraussichtlich)", komma(u.frist_verfallen)) : "");
}
function fristHinweis(u) {
  if (!u.frist) return "";
  const bis = de(u.frist).slice(0, 6), vorjahr = jahr - 1;
  if (u.frist_ansparen) return `<p class="hinweis">Resturlaub aus ${vorjahr} gilt bis ${bis}, danach spart die App ihn automatisch an (höchstens die Hälfte des Anspruchs ${vorjahr}${u.zusatzurlaub ? " ohne Zusatzurlaub" : ""}, höchstens 15 Tage), der Rest verfällt.</p>`;
  if (u.frist_sicher) return `<p class="hinweis">Resturlaub aus ${vorjahr} gilt bis ${bis}, danach verfällt er.</p>`;
  return `<p class="hinweis">Resturlaub aus ${vorjahr} gilt bis ${bis}, danach verfällt er voraussichtlich (nur, wenn dein Arbeitgeber vorher darauf hingewiesen hat).</p>`;
}
const SEITE_LAEDT_NOCH = "Seite lädt noch, bitte gleich noch einmal.";
const bezUnter = (titel, unter) => `<span class="bez">${titel}<small>${unter}</small></span>`;
const restKlasse = n => n < 0 ? "rot" : "";
function kontoNutzbarHinweis(k, j) {
  if (k.nutzbar) return "";
  return "in " + j + (+k.herkunft > j ? " noch nicht" : " nicht mehr") + " nutzbar";
}
async function urlaubKarten() {
  const u = await api("GET", `/urlaub/${jahr}`);
  window.urlaubDaten = u;
  if (u.vor_erfassung_ab) return karteMitTitel("ur-erh-t", `Urlaub ${esc(jahr)}`, vorErfassungHtml(u.vor_erfassung_ab));
  const bruecken = brueckenKarte(jahr, u.brueckentage);
  const auto = k => k.automatisch ? ` <small>(${komma(k.automatisch)} automatisch, ab ${de(k.automatisch_ab)})</small>` : "";
  const konten = u.konten.map(k => `<div class="zeile"><span>aus ${k.herkunft}: ${tage(k.tage)}, genommen ${komma(k.genommen)}${auto(k)}${k.nutzbar ? "" : ` <small>(${esc(kontoNutzbarHinweis(k, jahr))})</small>`}</span>
    <span><b>${komma(k.rest)}</b>${k.von_hand ? ` <button ${kl("kontoLoeschen", k.herkunft, jahr)} class="gef" aria-label="Konto aus ${k.herkunft} löschen">✕</button>` : ""}</span></div>`).join("") || leerHtml("Noch kein Angesparter Urlaub eingetragen.");
  const ansicht = speicher.l("ho_urlaub_ansicht", "einfach");
  const umschalter = segHtml([["einfach", "Einfach"], ["erweitert", "Erweitert"]], ansicht, {klasse: "segmitte keindruck", label: "Ansicht", klick: "urlaubAnsicht"});
  if (ansicht === "einfach") {
    return `${umschalter}<div class="gitter paar">${karteMitTitel("ur-tage-t", `Erholungsurlaub ${jahr}`, `${wertZeile(`<span class="bez">Gesamt<small>Jahresanspruch ${komma(u.anspruch)} + Übertrag ${komma(u.uebertrag)} aus ${jahr - 1}</small></span>`, komma(u.anspruch + u.uebertrag))}${zusatzZeile(u, wertZeile)}${kuerzungZeile(u, wertZeile)}
      ${wertZeile("Verbraucht", komma(u.genommen))}${fristZeilen(u, wertZeile)}${wertZeile("Verfügbar", komma(u.rest), restKlasse(u.rest))}${minusHinweis(u)}${planenKnopf(jahr)}`)}
      ${karteMitTitel("ur-gleit-t", `Gleittage ${jahr}`, `${wertZeile("Verbraucht", u.gleittage)}${wertZeile("Verfügbar", `${u.gleittage_rest} von ${u.gleittage_max}`, u.gleittage_rest === 0 ? "rot" : "")}`, {mehr: md("gleittage")})}
      ${u.familientage_aktiv ? karteMitTitel("ur-fam-t", `Familientage ${jahr}`, `${wertZeile("Verbraucht", u.familientage)}${wertZeile("Verfügbar", `${u.familientage_rest} von ${u.familientage_max}`, u.familientage_rest === 0 ? "rot" : "")}`, {mehr: md("familientage")}) : ""}</div>
      <p class="hinweis nach-karten">Anspruch, Übertrag und „Angesparter Urlaub“ änderst du unter „Erweitert“.</p>${bruecken}`;
  }
  const verlauf = u.verlauf.map(v => `<tr><td>${v.monat.slice(0, 3)}</td><td>${v.genommen || ""}</td><td${md("angespart")}>${v.angespart || ""}</td><td${md("gleittage")}>${v.gleittage || ""}</td><td>${komma(v.rest_nach)}</td></tr>`).join("");
  return `${umschalter}${karteMitTitel("ur-erh-t", `Erholungsurlaub ${jahr}`, `
    <div class="zeile"><span class="bez">Jahresanspruch<small>${u.anspruch_hand ? "von Hand" : "nach Regel"}</small></span><span class="eingabe">${stepper("u-anspruch", u.erholung, 1, 0, "Jahresanspruch in Tagen")}<button ${kl("anspruchSpeichern", jahr)}>Speichern</button></span></div>
    ${u.anspruch_hand ? `<div class="zeile"><span><small>Nach Regel wären ${esc(tage(u.anspruch_regel))}</small></span><button ${kl("anspruchNachRegel", jahr)}>Wieder nach Regel</button></div>` : ""}
    ${zusatzZeile(u, (t, v) => wertZeile(bezUnter("Zusatzurlaub", "aus den Regeln, zählt zum Anspruch"), v))}
    <div class="zeile"><span class="bez">Übertrag aus ${jahr - 1}<small>${u.uebertrag_hand ? "von Hand" : "automatisch"}</small></span>
      <span class="eingabe">${stepper("u-uebertrag", u.uebertrag, 1, 0, "Resturlaub aus dem Vorjahr in Tagen")}<button ${kl("uebertragSpeichern", jahr)}>Speichern</button></span></div>
    ${u.uebertrag_hand ? `<div class="zeile"><span><small>Automatisch wären ${tage(u.uebertrag_auto)}</small></span><button ${kl("uebertragAuto", jahr)}>Automatisch</button></div>` : ""}
    ${wertZeile("Verbraucht", komma(u.genommen))}${fristZeilen(u, wertZeile)}
    ${wertZeile(bezUnter("Resturlaub", `Anspruch + Übertrag − Verbraucht${u.frist_vorbei ? " − nach der Frist weggefallen" : ""}`), komma(u.rest), restKlasse(u.rest))}${minusHinweis(u)}
    <p class="hinweis">Der Resturlaub eines Jahres wird automatisch ins nächste Jahr übernommen (nie unter 0). Stimmt der Wert nicht, trage ihn hier von Hand ein. Die Folgejahre rechnen dann damit weiter.</p>${fristHinweis(u)}
    ${u.behalten_moeglich ? `<div class="zeile">${bezUnter(`Resturlaub ${jahr - 1} behalten`, `kein Verfall am ${u.frist ? de(u.frist).slice(0, 6) : "31.03."}, zum Beispiel ohne Hinweis des Arbeitgebers`)}
      <input type="checkbox" ${u.resturlaub_behalten ? "checked" : ""} id="u-behalten" aria-label="Resturlaub ${jahr - 1} behalten"></div>` : ""}
    ${wertZeile(bezUnter("Gleittage verbraucht", `höchstens ${u.gleittage_max} pro Jahr`), `${u.gleittage} von ${u.gleittage_max}`, "", "zeile gr", "", md("gleittage"))}
    ${wertZeile("Angesparter Urlaub verbraucht", u.angespart_genommen_jahr, "", "zeile gr", "", md("angespart"))}${planenKnopf(jahr)}`)}
  ${karteMitTitel("ur-fam-t", `Familientage ${jahr}`, `
    <div class="zeile">${bezUnter("Familientage nutzen", "10 % der Arbeitszeit gegen zusätzliche Familientage getauscht, separat beantragt")}
      <input type="checkbox" ${u.familientage_aktiv ? "checked" : ""} data-wechsel="familientageSchalten" aria-label="Familientage nutzen"></div>
    ${u.familientage_aktiv ? wertZeile("Verbraucht", `${u.familientage} von ${u.familientage_max}`) : ""}
    <div id="fam-fehler"></div>
    <p class="hinweis">Standardmäßig aus. Ist es eingeschaltet, erscheint „Familientag“ im Tag unter „Mehr“ (höchstens ${u.familientage_max} pro Jahr, ohne Sollzeit wie Urlaub).</p>`, {mehr: md("familientage")})}
  ${karteMitTitel("ur-verlauf-t", `Verlauf ${jahr}`, tabelleHtml(["Monat", "Url.", ["Angespart", md("angespart")], ["Gleittag", md("gleittage")], "Rest"], verlauf, {label: `Urlaub je Monat ${jahr}`}))}
  ${karteMitTitel("ur-konten-t", "Angesparter Urlaub (Konten)", `${konten}
    <div class="reihe"><div><label for="k-jahr">Herkunftsjahr</label>${stepper("k-jahr", jahr - 1, 1, 2000)}</div><div><label for="k-tage">Tage (max. 15)</label>${stepper("k-tage", 0, 1, 0, "Angesparter Urlaub, Tage (max. 15)")}</div></div>
    <div id="k-fehler"></div><div class="knoepfe"><button class="prim" ${kl("kontoSpeichern", jahr)}>Konto speichern</button></div>
    <p class="hinweis">Je Herkunftsjahr höchstens 15 Tage, nutzbar im Herkunftsjahr und in den drei Folgejahren. Trägst du einen Tag „Angesparter Urlaub“ ein, schlägt die App das älteste Konto vor.</p>`, {mehr: md("angespart")})}
  ${karteMitTitel("ur-frei-t", "Freie Tage", `<p class="hinweis">Freie Tage wie Brückentage legst du unter Einstellungen bei den Feiertagen an. Sie zählen wie Feiertage und senken die Soll-Arbeitstage.</p>
    <div class="knoepfe"><a class="btn" href="#/einstellungen/arbeitszeit/${jahr}">Zu den Feiertagen</a></div>`)}${bruecken}`;
}
const BRUECKE_TOP = 3;                                    // so viele beste Vorschläge stehen oben, der Rest eingeklappt (Auftrag 05.12.2026: am Handy ~27 Blöcke)
const BRUECKE_ALLE = "ho_bruecken_alle";                // Speicher: Liste „Alle Vorschläge“ aufgeklappt ("1") oder zu
const BRUECKE_STERNE_MAX = 3;                             // höchste Bewertung, gleich der obersten Stufe von urlaub.BRUECKE_STERNE
const BRUECKE_STATUS = {ueber_rest: ["!", "mehr als dein Rest an Erholungsurlaub (Angesparter Urlaub nicht mitgezählt)"]};
function brueckenKarte(j, liste) {
  const plan = modulAn("planung") && artAn("urlaub");
  const top = brueckeTop(liste);
  const zeilen = nums => nums.map(i => brueckeZeile(liste[i], plan)).join("");
  const oben = top.length ? zeilen(top) : liste.length ? "" : leerHtml(`Keine Brückentage mehr in ${j}.`);
  const alle = liste.length > top.length ? `<details class="auf br-alle" data-merken="${BRUECKE_ALLE}"${speicher.l(BRUECKE_ALLE, "") === "1" ? " open" : ""}><summary>Alle ${liste.length} Vorschläge</summary>${brueckeMonate(liste, zeilen)}</details>` : "";
  return karteMitTitel(`ur-br-${j}-t`, `Brückentage ${j}`, `${oben}${plan && top.length ? `<p class="hinweis">Wähle einen Vorschlag, um den Urlaub einzutragen.</p>` : ""}${alle}`, {klasse: "keindruck"});   // Vorschläge sind Bedienung, kein Stand: im Druck füllten sie Seiten (Abnahme 30.11.2026)
}
function brueckeTop(liste) {
  return liste.map((b, i) => i).filter(i => liste[i].beste).sort((a, b) => liste[a].rang - liste[b].rang).slice(0, BRUECKE_TOP);
}
function brueckeMonate(liste, zeilen) {
  const monate = new Map();
  for (const i of liste.map((b, i) => i).sort((a, b) => liste[a].urlaub[0].slice(0, 7).localeCompare(liste[b].urlaub[0].slice(0, 7)))) {
    const m = liste[i].urlaub[0].slice(0, 7);
    monate.set(m, [...(monate.get(m) || []), i]);
  }
  return [...monate].map(([m, nums]) => `<h3 class="unter br-monat">${MONATE[+m.slice(5) - 1]} ${m.slice(0, 4)}</h3>${zeilen(nums)}`).join("");
}
function brueckeZeile(b, plan) {
  const [zeichen, statusText] = BRUECKE_STATUS[b.status] || [];
  const sterne = `<span class="br-sterne" aria-hidden="true">${"★".repeat(b.sterne)}${"☆".repeat(Math.max(0, BRUECKE_STERNE_MAX - b.sterne))}</span><span class="sr">, ${b.sterne} von ${BRUECKE_STERNE_MAX} Sternen</span>`;
  const status = statusText ? `<span class="br-status ${b.status}">${zeichen ? `<span aria-hidden="true">${zeichen}</span> ` : ""}${statusText}</span>` : "";
  const inhalt = `<span class="br-kopf"><b>${esc(b.name || b.zeitraum)}</b>${sterne}</span>${b.name ? `<span class="br-zeit">${esc(b.zeitraum)}</span>` : ""}
    <span class="br-ertrag">${b.tage} Urlaubstag${b.tage > 1 ? "e" : ""} · ${b.frei} Tage am Stück</span>${b.geschenkt_text ? `<span class="br-geschenkt">${esc(b.geschenkt_text)}</span>` : ""}${status}`;
  return plan ? `<button type="button" class="zeile bruecke" ${kl("brueckeEintragen", b.urlaub[0], b.urlaub.at(-1))}>${inhalt}</button>` : `<div class="zeile bruecke">${inhalt}</div>`;
}
function brueckeEintragen(von, bis) {
  planArt = "urlaub"; planAngespart = 0; planVon = von; planBis = bis;
  return planBlattOeffnen();
}
let planZeiten = [];
const planenKnopf = j => modulAn("planung") && j >= +planHeute().slice(0, 4) ? `<div class="knoepfe"><button type="button" class="prim pl-neu">Urlaub planen</button></div>` : "";
async function seitePlanung() {
  const j = +planHeute().slice(0, 4), u0 = window.urlaubDaten?.jahr === j ? window.urlaubDaten : null;   // eben von urlaubKarten geholt: nicht noch einmal
  const [u, p] = await Promise.all([u0 || api("GET", `/urlaub/${j}`), api("GET", "/planung")]);
  planZeiten = p.zeitraeume; planFamilie = u.familientage_aktiv;
  window.nachher = planKalenderLink;
  return karteMitTitel("ur-plan-t", "Geplant", planListe());
}
function planListe() {
  const sichtbar = planZeiten.map((x, i) => [x, i]).filter(([x]) => artAn(x.art));
  if (!sichtbar.length) return leerHtml("Noch nichts geplant.");
  const nz = sichtbar.map(([x, i]) => `<div class="zeile plan-zeile"><label class="plan-wahl"><input type="checkbox" class="pl-haken" data-i="${i}" checked data-wechsel="planKalenderLink"><span><b>${esc(planBereich(x))}</b><br><small>${esc(x.titel)} · ${esc(tage(x.tage))}</small></span></label>
    <button class="gef" ${kl("planLoeschen", i)} aria-label="Zeitraum löschen">✕</button></div>`).join("");
  return `${nz}<div class="knoepfe"><a class="btn prim" id="pl-kal" href="#">In Kalender übernehmen</a><a class="btn" id="pl-ics" href="#">Kalender (.ics)</a><button ${kl("planAlle", true)}>Alle</button><button ${kl("planAlle", false)}>Keine</button></div>
    <p class="hinweis">Nur die angehakten Zeiträume kommen in die Kalenderdatei. Vergangene Tage sind nie dabei.</p>`;
}
function planAlle(an) { document.querySelectorAll(".pl-haken").forEach(c => { c.checked = an; }); planKalenderLink(); }
function planKalenderLink() {
  const a = $("#pl-ics"), k = $("#pl-kal"); if (!a) return;
  const z = [...document.querySelectorAll(".pl-haken:checked")].map(c => `${planZeiten[+c.dataset.i].von}_${planZeiten[+c.dataset.i].bis}`);
  a.setAttribute("href", z.length ? `api/planung/${z.join(",")}.ics` : "#"); a.classList.toggle("aus", !z.length);
  k.setAttribute("href", z.length ? `api/planung/${z.join(",")}.ics${ANSEHEN}` : "#"); k.classList.toggle("aus", !z.length);
}
async function planLoeschen(i) {
  const x = planZeiten[i];
  if (!(await frage(`${x.titel} ${planBereich(x)} (${tage(x.tage)}) löschen?`, "Zeitraum löschen", true))) return;
  try { planErgebnis(await api("DELETE", `/planung/${x.von}_${x.bis}_${x.art}`)); } catch (e) { toastFehler(e.message); }
}
const resturlaubBehalten = an => urlaubSetzen("#u-uebertrag", {resturlaub_behalten: an});
function urlaubBinden() {
  const e = $("#u-behalten"); if (e) e.onchange = () => resturlaubBehalten(e.checked);
  document.querySelectorAll(".pl-neu").forEach(b => { b.onclick = planBlattOeffnen; });
}
function urlaubAnsicht(a) { speicher.s("ho_urlaub_ansicht", a); zeigen(); }
async function urlaubPut(extra, kartenJahr = jahr) {
  if (kartenJahr !== jahr) throw new Error(SEITE_LAEDT_NOCH);
  const r = await api("PUT", "/urlaub", {jahr, ...extra}); zeigen();
  return r;
}
const urlaubSetzen = async (feld, extra, gespeichert = "Gespeichert.", kartenJahr = jahr) => { try { await urlaubPut(extra, kartenJahr); toast(gespeichert); } catch (e) { kartenFehler(feld, e.message); } };
const uebertragSpeichern = j => urlaubSetzen("#u-uebertrag", {uebertrag: $("#u-uebertrag").value}, undefined, j);
const uebertragAuto = j => urlaubSetzen("#u-uebertrag", {uebertrag: null}, undefined, j);
const anspruchSpeichern = j => urlaubSetzen("#u-anspruch", {anspruch: $("#u-anspruch").value}, undefined, j);
async function anspruchNachRegel(j) {
  try { const r = await urlaubPut({anspruch: null}, j); if (!rueckgaengigZeigen(r)) toast("Gespeichert."); } catch (e) { kartenFehler("#u-anspruch", e.message); }
}
const KONTO_TAGE_FEHLER = "Tage: mehr als 0 bis 15";
async function kontoSpeichern(j) {
  const tage = zahlFeld("#k-tage");
  if (!(tage > 0)) return kastenFehler($("#k-fehler"), KONTO_TAGE_FEHLER);
  try { await urlaubPut({konten: [{herkunft: zahlFeld("#k-jahr"), tage}]}, j); toast("Gespeichert."); } catch (e) { kastenFehler($("#k-fehler"), e.message); }
}
async function kontoLoeschen(h, j) { if ((await frage(`Konto aus ${h} löschen?`, "Konto löschen", true))) await urlaubSetzen("#k-jahr", {konten: [{herkunft: h, tage: 0}]}, "Konto gelöscht.", j); }
// ---- seiten/krank.js ----
"use strict";
const krankZeitraum = p => p.von === p.bis ? p.von_text : `${p.von_text.slice(0, 6)}–${p.bis_text}`;
function krankTag(d) {
  const text = `${esc(d.wt)} ${esc(d.datum)}`;
  if (d.dienst) return `<span class="dienst">${text} <small>im Dienst</small><span class="sr">, kein Kranktag</span></span>`;
  return d.zaehlt ? `<span>${text}</span>` : `<span class="aus">${text}<span class="sr">, zählt nicht</span></span>`;
}
function krankPhaseInfo(p) {
  const teile = [p.tage ? tage(p.tage) + " krank" : "", p.im_dienst ? p.im_dienst + " im Dienst" : "", p.notiz ? esc(p.notiz) : ""].filter(Boolean);
  return teile.length ? `<div class="phase-info">${teile.join(" · ")}</div>` : "";
}
const ATTEST_NACHTRAGEN = ["fehlt", "ohne"], ATTEST_KNOPF = "Attest-Datum eintragen";
const attestKnopfId = von => `kr-attest-${von}`;
function krankPhase(p, [txt, klasse]) {
  const karte = `<a class="phase" href="#/monat/${+p.von.slice(0, 4)}/${+p.von.slice(5, 7)}"><div class="phase-kopf"><b>${esc(krankZeitraum(p))}</b><span class="chip-s ${klasse}">${txt}${p.status === "attest" ? " " + esc(p.attest.slice(0, 6)) : ""}</span></div>
    ${krankPhaseInfo(p)}<div class="phase-tage">${p.tage_liste.map(krankTag).join("")}</div></a>`;
  if (!ATTEST_NACHTRAGEN.includes(p.status)) return karte;
  return `<div class="phase-mit-attest">${karte}<div class="knoepfe"><button type="button" class="leise" id="${attestKnopfId(esc(p.von))}" ${kl("attestBlatt", p.von, p.bis)} aria-label="${ATTEST_KNOPF}: ${esc(krankZeitraum(p))}">${ATTEST_KNOPF}</button></div></div>`;
}
function krankWarnung(k) {
  const erste = k.phasen.find(p => p.status === "fehlt");
  const knopf = erste ? `<div class="knoepfe"><button type="button" ${kl("krankPhaseZeigen", erste.von)}>Zur Phase ${esc(krankZeitraum(erste))}</button></div>` : "";
  return karteMitTitel("kr-warn-t", "Attest fehlt", `<p class="hinweis rot">${tage(k.attest_fehlt)} ohne Attest nach den ersten 3 Kranktagen. Bitte Attest-Datum eintragen.</p>${knopf}`, {klasse: "warnungen"});
}
function krankPhaseZeigen(von) {
  const k = document.getElementById(attestKnopfId(von));
  k?.scrollIntoView({block: "center"}); k?.focus({preventScroll: true});
}
function attestBlatt(von, bis) {
  blatt(`<h3>${ATTEST_KNOPF}</h3><p class="hinweis">Gilt für alle Tage der Krankheitsphase ab ${esc(de(von))}.</p>
    <label for="at-datum">Attest abgegeben am</label><input id="at-datum" type="date">
    <div id="at-fehler"></div><div class="knoepfe"><button class="prim" id="at-ok">Speichern</button><button id="at-zu">${TAG_SCHLIESSEN}</button></div>`);
  blattWachen(eingabenVerwerfenFrage);
  $("#at-zu").onclick = blattZu;
  $("#at-ok").onclick = gesperrt(() => attestSpeichern(von, bis, $("#at-datum").value));
}
const ATTEST_OHNE_DATUM = "Bitte das Datum des Attests wählen.", ATTEST_KEIN_KRANKTAG = "Die Phase hat keinen Kranktag mehr. Bitte die Seite neu laden.";
async function phaseTage(von, bis) {
  const tage = [];
  for (let j = +von.slice(0, 4), m = +von.slice(5, 7); j * 100 + m <= +bis.slice(0, 4) * 100 + +bis.slice(5, 7); m === 12 ? (j++, m = 1) : m++)
    tage.push(...(await api("GET", `/monat/${j}/${m}`)).tage.filter(t => t.datum >= von && t.datum <= bis));
  return tage;
}
function attestTage(tage) {
  let neu = true;
  return tage.filter(t => {
    const erster = neu && KRANK_ARTEN.includes(t.art);
    if (erster) neu = false;
    else if (t.art === "krank_dienst") neu = true;
    return erster;
  });
}
async function attestSpeichern(von, bis, attest) {
  const box = $("#at-fehler");
  if (!attest) { formFehler(box, ATTEST_OHNE_DATUM, {feld: $("#at-datum")}); return false; }
  try {
    const ziele = attestTage(await phaseTage(von, bis));
    if (!ziele.length) { formFehler(box, ATTEST_KEIN_KRANKTAG, {knopf: $("#at-ok")}); return false; }   // sonst würde PUT einen anderen Tag zu Krank machen
    for (const z of ziele)
      await api("PUT", "/tag", {datum: z.datum, ho: z.ho, dst: z.dst, art: "krank_attest", notiz: z.notiz, konto: z.konto, freigabe: z.freigabe, attest});
    blattZuOhneFrage(); toast("Attest eingetragen."); await zeigen();
    return true;
  } catch (e) { formFehler(box, e.message, {knopf: $("#at-ok")}); return false; }
}
function krankVorBeginn(liste) {
  const vor = liste.filter(e => e.vor_beginn);
  if (!vor.length) return "";
  return karteMitTitel("kr-vor-t", esc(vor[0].hinweis), `<div class="phase-tage">${vor.map(e => `<span class="aus">${esc(e.wt)} ${esc(e.datum)}<span class="sr">, zählt nicht</span></span>`).join("")}</div>
    <p class="hinweis">Sie zählen nicht mit. Kranktage vor Beginn gehören in den Startwert.</p>`, {klasse: "vor-beginn"});
}
const KRANK_KNOPF = `<div class="knoepfe"><button type="button" class="prim kr-neu" ${kl("krankEintragen")}>Krank eintragen</button></div>`;
const krankEintragen = () => planBlattOeffnen(true);
const krankZahlen = k => wertZeile("Kranktage", k.kranktage) + (k.krank_start > 0 ? wertZeile("aus Startwerten", k.krank_start) : "")
  + wertZeile("mit Attest", k.attest) + wertZeile("ohne Attest", k.ohne_attest) + wertZeile("Krank im Dienst <small>(kein Kranktag)</small>", k.im_dienst);
const KRANK_IM_DIENST_ERKLAERT = `<p class="hinweis">„im Dienst“ heißt Krank im Dienst: Du hast gearbeitet, der Tag ist kein Kranktag.</p>`;

async function seiteKrank() {
  const k = await api("GET", `/krank/${jahr}`);
  if (k.vor_erfassung_ab) return karteMitTitel("kr-zahlen-t", `Kranktage ${esc(jahr)}`, vorErfassungHtml(k.vor_erfassung_ab));   // Jahr ganz vor dem Erfassungsbeginn (16.12.2026): nur der Satz
  const STATUS = {attest: ["Attest abgegeben", "ok"], ohne: ["ohne Attest (bis 3 Tage)", "mut"], fehlt: ["Attest fehlt", "rot"], dienst: ["Krank im Dienst", "mut"], frei: ["zählt nicht (kein Arbeitstag)", "mut"]};
  const karten = k.phasen.map(p => krankPhase(p, STATUS[p.status])).join("") || leerHtml(k.liste.length ? "Seit Beginn der Erfassung keine Krankmeldungen." : `Keine Krankmeldungen in ${jahr}.`);
  const warn = k.attest_fehlt ? krankWarnung(k) : "";
  return karteMitTitel("kr-zahlen-t", `Kranktage ${jahr}`, krankZahlen(k) + KRANK_KNOPF)
    + warn + karteMitTitel("kr-phasen-t", `Krankheitsphasen ${jahr}`, `${k.phasen.some(p => p.im_dienst) ? KRANK_IM_DIENST_ERKLAERT : ""}<div class="phasen">${karten}</div>
    <p class="hinweis">Eine Phase sind zusammenhängende Kranktage. Wochenenden und freie Tage unterbrechen sie nicht. Bis 3 Tage gehen ohne Attest. Tippe auf eine Phase, um den Monat zu öffnen. Mehrere Kranktage am Stück trägst du über „Krank eintragen“ ein. Das Attest-Datum gilt für die ganze Phase.</p>`)
    + krankVorBeginn(k.liste);
}
// ---- seiten/steuer.js ----
"use strict";
const steuerZeile = (t, v) => wertZeile(esc(t), esc(v));
const STEUER_MODUL = {krank_attest: "krank", krank_dienst: "krank", befreit_tage: "dienstbefreiung"};
const steuerZutreffend = (feld, wert) => wert > 0 && modulAn(STEUER_MODUL[feld] || feld);
const steuerWenn = (feld, t, wert) => steuerZutreffend(feld, wert) ? steuerZeile(t, wert) : "";
function steuerZeitraum(z) {
  const unter = [z.attest_datum ? `Attest abgegeben am ${esc(z.attest_datum)}` : "", esc(z.hinweis)].filter(Boolean).join(" · ");
  return `<div class="zeile zeitraum"><span>${esc(z.von)} bis ${esc(z.bis)} <span class="am-stueck">(${anzahl(z.tage, "Tag", "Tage")})</span>${unter ? `<br><small>${unter}</small>` : ""}</span>${z.attest_text ? `<b>${esc(z.attest_text)}</b>` : ""}</div>`;
}
const steuerZeitraeume = (id, titel, liste) => liste.length ? karteMitTitel(id, `${titel} ${jahr}`, liste.map(steuerZeitraum).join("")) : "";
function steuerStart(s) {
  const st = s.start;
  return !st ? "" : karteMitTitel("st-start-t", esc(`Stand bis ${s.stand_bis} (Startwerte)`), `
    ${steuerZeile("HO-Stunden", zeitText(st.ho_min))}${steuerZeile("Büro-Stunden", zeitText(st.dst_min))}${steuerWenn("urlaub", "Erholungsurlaub (Tage)", st.urlaub)}
    ${steuerWenn("gleittage", "Gleittage", st.gleittage)}${steuerWenn("krank", "Kranktage", st.krank)}${steuerWenn("kind_krank", "Kind krank (Tage)", st.kind_krank)}`);
}
function steuerAbwesenheit(s, kern) {
  const zeilen = `${steuerWenn("angespart", "Angesparter Urlaub (Tage)", s.angespart)}${steuerWenn("gleittage", "Gleittage", s.gleittage)}
      ${steuerWenn("sonderurlaub", "Sonderurlaub (Tage)", s.sonderurlaub)}
      ${steuerWenn("krank", "Kranktage (ohne „Krank im Dienst“)", s.krank)}${steuerZutreffend("krank", s.start?.krank) ? steuerZeile("davon vor Beginn der Erfassung", s.start.krank) : ""}${steuerWenn("krank_attest", "davon mit Attest", s.krank_attest)}
      ${steuerWenn("kind_krank", "Kind krank (Tage)", s.kind_krank)}${steuerWenn("dienstbefreiung", "Dienstbefreiung (Tage)", s.dienstbefreiung)}
      ${steuerWenn("befreit_tage", "Dienstbefreiung stundenweise (Tage)", s.befreit_tage)}${steuerZutreffend("dienstbefreiung", s.befreit_min) ? steuerZeile("Dienstbefreiung stundenweise (Stunden)", esc(s.befreit_stunden)) : ""}
      ${steuerWenn("krank_dienst", "Krank im Dienst (nur aufgeführt)", s.krank_dienst)}${steuerWenn("elternzeit_tage", "Tage in Elternzeit", s.elternzeit_tage)}`;
  const urlaub = steuerZutreffend("urlaub", s.urlaub) ? kern("Erholungsurlaub (Tage)", s.urlaub) : "";
  return urlaub || zeilen.trim() ? karteMitTitel("st-abw-t", `Abwesenheit ${jahr}`, `
      ${urlaub}
      ${zeilen}`, {klasse: "spiel"}) : "";
}
async function seiteSteuer() {
  const s = await api("GET", `/steuer/${jahr}`);
  if (s.vor_erfassung_ab) return karteMitTitel("st-ho-t", `Homeoffice ${esc(jahr)}`, vorErfassungHtml(s.vor_erfassung_ab));   // Jahr ganz vor dem Erfassungsbeginn (16.12.2026): nur der Satz
  const knoepfe = exportKnoepfe(FORMATE_UEBERSICHT.map(([n, e]) => [n, `api/steuer/${jahr}.${e}`]), `Homeoffice-Übersicht ${jahr}`);
  const kern = (titel, wert) => `<div class="spiel-kern neutral"><span>${titel}</span><b>${esc(wert)}</b></div>`;
  return `<div class="gitter paar">${karteMitTitel("st-ho-t", `Homeoffice ${jahr}`, `
      ${UEBERSICHT_ZEILEN.map(([feld, text]) => feld === "quote" ? kern(text, s[feld]) : steuerZeile(text, s[feld])).join("")}`, {klasse: "spiel"})}
    ${steuerAbwesenheit(s, kern)}</div>
    ${steuerStart(s)}
    ${knoepfe ? karteMitTitel("st-laden-t", `Übersicht ${jahr} herunterladen`, knoepfe) : ""}
    ${steuerZeitraeume("st-krank-t", "Kranktage", modulAn("krank") ? s.krank_zeitraeume : [])}${steuerZeitraeume("st-ez-t", "Elternzeit", s.elternzeit_zeitraeume)}`;
}
// ---- seiten/export.js ----
"use strict";
const EXPORT_VORSCHAU = 5;                                       // Zeilen der Vorschau je Karte
const EXPORT_ARBEITSTAG = "Arbeitstag";                           // Name der Art "" wie in der Suche (gewöhnlicher Arbeitstag)
const EXPORT_HEUTE = {monat: ["j", "m"], nj: ["nj"]};
const FORMATE_MONAT = [["PDF", "pdf"], ["Excel", "xlsx"], ["CSV", "csv"]];
const EXPORT_OHNE_TEILEN = {android: "Die Dateien speicherst du über den Speichern-Dialog deines Geräts.", sonst: "Dieser Browser hat kein Teilen-Menü. Die Dateien werden heruntergeladen."};
const KALENDER_OHNE = ["", "krank_dienst"];                    // Arten ohne Termin im Kalender (export.ICS_ARTEN)
function teilenSchalten(an) { try { localStorage.setItem(EIGEN + "ho_teilen", an ? "1" : "0"); } catch (e) {} }
function exportMonatWaehlen(w) { const [j, m] = w.split("-").map(Number); if (j && m) { exportWahl.j = j; exportWahl.m = m; zeigen(); } }
function exportJahrWaehlen(w) { exportWahl.nj = +w; zeigen(); }
function exportHeute(feld) { if (exportWahl) (EXPORT_HEUTE[feld] || Object.keys(exportWahl)).forEach(k => delete exportWahl[k]); zeigen(); }
function exportWahlPruefen(w, mit, jahre) {
  const hm = `${heute.getFullYear()}-${pad(heute.getMonth() + 1)}`, vm = mit.includes(hm) ? hm : mit[0];
  const vj = jahre.includes(heute.getFullYear()) ? heute.getFullYear() : jahre[0], alt = w || {}, monatOk = mit.includes(`${alt.j}-${pad(alt.m)}`);
  return {j: monatOk ? alt.j : +vm.slice(0, 4), m: monatOk ? alt.m : +vm.slice(5), nj: jahre.includes(alt.nj) ? alt.nj : vj};
}
const vorschauTabelle = (kopf, zeilen) => tabelleHtml(kopf.map(esc), zeilen.map(z => `<tr>${z.map(w => `<td>${esc(w)}</td>`).join("")}</tr>`).join(""));
const exportAuswahl = (id, etikett, wechsel, feld, werte, gewaehlt, was) => auswahlHeute(id, etikett, werte, gewaehlt, wechsel, kl("exportHeute", feld), was);
function exportKarte(id, titel, vorschau, knoepfe) {
  return knoepfe ? karteMitTitel(`${id}-t`, esc(titel), `<p class="vorschau-titel">Vorschau</p>${vorschau}${knoepfe}`) : "";
}
function monatVorschau(tage) {
  const zeilen = tage.filter(z => z.art || z.ho || z.dst).slice(0, EXPORT_VORSCHAU)
    .map(z => [`${z.tag}. ${z.wt}`, ...(einOrt() ? [] : [z.ho, z.dst]), z.ist_soll_min ? zeitText(z.ist_soll_min) : ARTEN[z.art] || ""]);
  return vorschauTabelle(einOrt() ? ["Tag", "Ist"] : ["Tag", "HO", "Büro", "Ist"], zeilen);
}
function uebersichtVorschau(s) {
  return vorschauTabelle(["Angabe", "Wert"], UEBERSICHT_ZEILEN.map(([feld, text]) => [text, s[feld]]));
}
function kalenderZeilen(tage, nj) {
  const zahl = {};
  tage.filter(t => +t.datum.slice(0, 4) === nj && !KALENDER_OHNE.includes(t.art)).forEach(t => { zahl[t.art] = (zahl[t.art] || 0) + 1; });
  return Object.keys(ARTEN).filter(a => zahl[a]).map(a => [ARTEN[a], zahl[a]]);
}
function kalenderKarte(nj, tage) {
  const alleJahre = ["ICS alle Jahre", "api/kalender.ics"];
  const knoepfe = exportKnoepfe([[`${nj} in Kalender übernehmen`, `api/kalender/${nj}.ics${ANSEHEN}`], [`ICS ${nj}`, `api/kalender/${nj}.ics`], alleJahre], "Kalender");
  const zeilen = kalenderZeilen(tage, nj);
  if (!knoepfe || zeilen.length) return exportKarte("ex-kal", "Kalender (Abwesenheiten)", vorschauTabelle(["Art", "Tage"], zeilen), knoepfe);
  const gesamt = tage.some(t => !KALENDER_OHNE.includes(t.art)) ? exportKnoepfe([alleJahre], "Kalender") : "";
  return karteMitTitel("ex-kal-t", "Kalender (Abwesenheiten)", leerHtml(`Keine Abwesenheiten in ${Number(nj)}.`) + gesamt);
}
function alleVorschau(tage) {
  return vorschauTabelle(["Datum", "Art", "Stunden"], tage.slice(0, EXPORT_VORSCHAU).map(t => [de(t.datum), t.art ? ARTEN[t.art] || "" : EXPORT_ARBEITSTAG, t.ho_minuten + t.dienststelle_minuten ? zeitText(t.ho_minuten + t.dienststelle_minuten) : ""]));
}
function teilenKarte() {
  const teilen = teilenMoeglich() ? `<div class="zeile"><span>Teilen statt Herunterladen<br><small>öffnet das Teilen-Menü deines Geräts</small></span><input type="checkbox" ${teilenAn() ? "checked" : ""}${alsApp() ? " disabled" : ""} data-wechsel="teilenSchalten" aria-label="Teilen statt Herunterladen"></div>${alsApp() ? `<p class="hinweis">Als App vom Home-Bildschirm gilt immer das Teilen-Menü („In Dateien sichern“).</p>` : ""}` : `<p class="hinweis">${globalThis.ZeiterfassungHuelle ? EXPORT_OHNE_TEILEN.android : EXPORT_OHNE_TEILEN.sonst}</p>`;
  const nachweis = seiteWeg("monatsnachweis") ? "" : `<p class="hinweis">Den Nachweis für deinen Arbeitgeber erstellst du ${wegLink("export", "monatsnachweis")}.</p>`;
  return `<section class="card" aria-label="Teilen">${teilen}${nachweis}</section>`;
}
async function seiteExport() {
  const mit = (await api("GET", "/zeitraeume")).monate, jahre = [...new Set(mit.map(x => +x.slice(0, 4)))];   // nur Monate und Jahre mit Einträgen, neueste zuerst
  if (!mit.length) return karteMitTitel("ex-leer-t", "Export", leerHtml("Noch keine Einträge. Sobald Tage erfasst sind, stehen hier die Auswertungen der Monate und Jahre mit Einträgen."));
  exportWahl = exportWahlPruefen(exportWahl, mit, jahre);
  const {j: ej, m: em, nj} = exportWahl, mo = `api/monat/${ej}/${em}`;
  const brauchtTage = linkAn("x.ics") || linkAn("x.csv");
  const [monatDaten, s, alle] = await Promise.all([api("GET", `/monat/${ej}/${em}`), modulAn("nachweis") && hoModus() !== "kein" ? api("GET", `/steuer/${nj}`) : null,
    brauchtTage ? api("GET", "/export.json") : {tage: []}]);
  const monatKarte = exportKarte("ex-monat", `Monat ${MONATE[em - 1]} ${ej}`, monatVorschau(monatDaten.tage), exportKnoepfe(FORMATE_MONAT.map(([n, e]) => [n, `${mo}.${e}`]), `Monat ${MONATE[em - 1]} ${ej}`));
  const jahrKarten = (s ? exportKarte("ex-jahr", `Homeoffice-Übersicht ${nj}`, uebersichtVorschau(s), exportKnoepfe(FORMATE_UEBERSICHT.map(([n, e]) => [n, `api/steuer/${nj}.${e}`]), `Homeoffice-Übersicht ${nj}`)) : "")
    + kalenderKarte(nj, alle.tage);
  const wahl = (monatKarte ? exportAuswahl("ex-monat", "Monat (nur Monate mit Einträgen)", "exportMonatWaehlen", "monat", mit.map(x => [x, `${MONATE[+x.slice(5) - 1]} ${x.slice(0, 4)}`]), `${ej}-${pad(em)}`, "aktueller Monat") : "")
    + (jahrKarten ? exportAuswahl("ex-jahr", "Jahr (nur Jahre mit Einträgen)", "exportJahrWaehlen", "nj", jahre.map(x => [x, String(x)]), nj, "aktuelles Jahr") : "");
  return teilenKarte() + (wahl ? karteMitTitel("ex-wahl-t", "Zeitraum", wahl, {klasse: "export-wahl"}) : "") + monatKarte + jahrKarten
    + exportKarte("ex-alle", "Alle erfassten Tage", alleVorschau(alle.tage), exportKnoepfe([["CSV", "api/export.csv"]], "Alle Tage"));
}
// ---- seiten/sicherung.js ----
"use strict";
const SICHERUNG_ERSETZEN_JA = "Alles ersetzen";
const WIEDERHERSTELLEN_FOLGEN = "Der jetzige Stand wird vorher gesichert. Mit Synchronisieren gilt dieser Stand danach auf allen Geräten.";
const uhrBeendetText = start => start ? ` Die laufende Stempeluhr (seit ${start.slice(0, 10) === zeitHeuteIso() ? start.slice(11, 16) + " Uhr" : zeitpunktText(start)}) ist beendet. Bitte die Zeit seit dem Kommen nachtragen.` : "";
const wiederhergestelltText = r => `Wiederhergestellt: ${tage(r.tage)}.${uhrBeendetText(r.uhr_beendet)} Der Stand davor ist gesichert. Du kannst ihn unter „Wiederherstellen“ herunterladen.`;
const ZSICH_FASSUNGEN = ["android", "browser"];                       // nur dort gibt es /api/handysicherung
const WH_ARTEN_DB = ".db,application/octet-stream", WH_ARTEN_ALLE = ".db,.zsich,application/octet-stream", WH_ZSICH = ".zsich";
const HANDY_DB_TITEL = "Datenbank als Datei";                      // trennt in „Sichern“ die verschlüsselte Sicherung von der Datei .db
const HANDY_ORDNER_SYNC = "Derselbe Ordner dient auch zum Synchronisieren mit deinen anderen Geräten.";
const HANDY_ZIEL_TITEL = "Sicherung aus dem Ziel";                   // Teil der Karte „Wiederherstellen“, kein zweites „… wiederherstellen“
const DATUM_BINDESTRICH = /(\d)-(?=\d)/g;                            // Bindestrich zwischen Ziffern: im Dateinamen nicht umbrechen (U+2011)
const WH_LABEL_DB = "Sicherungsdatei von diesem Gerät (.db)", WH_LABEL_ALLE = "Sicherungsdatei (.db oder .zsich)";
const WH_ZSICH_TEXT = "Für ein neues Gerät oder nachdem der Speicher der App geleert wurde: die gespeicherte Datei (.zsich) wählen und das Passwort eingeben.";
const SICHERUNG_WARTEN = "Bitte warten. Synchronisiert die App gerade, kann das bis zu 45 Sekunden dauern.";
const PRUEFEN_SCHWERE = {fehler: ["✕", "Fehler"], hinweis: ["!", "Hinweis"]};
const PRUEFEN_LAEDT = "Prüfe …";
const PRUEFEN_WEG = ["Nicht mehr anzeigen", "Befund ausgeblendet."];
const PRUEFEN_ZURUECK = ["Wieder anzeigen", "Befund wird wieder angezeigt."];
const PRUEFEN_IGNORIERT = "{n} ignoriert – anzeigen";
let pruefenStand = null;                                            // letzte Antwort von /pruefen: Liste bleibt stehen, wenn Ignorieren scheitert
const APP_PRUEFEN_OK = "Alle Werte stimmen.";
const PRUEFEN_LAUFENDE_UHR = "Einträge in der Zeit der laufenden Stempeluhr, ";   // Fund von Daten prüfen, nur mit Modul Stempeluhr
const PAPIERKORB_TEXT = "Geleerte Tage und gelöschte Einträge bleiben hier 30 Tage, danach löscht die App sie von selbst. Der Papierkorb gilt nur auf diesem Gerät.";
const PAPIERKORB_LEER = "Der Papierkorb ist leer.";
const PAPIERKORB_WEG = "wird am {datum} entfernt";                  // je Eintrag: der Tag, ab dem die App ihn endgültig löscht (Feld weg)
const PAPIERKORB_LOESCHEN = "Endgültig löschen";
const PAPIERKORB_LOESCHEN_JA = "Eintrag endgültig löschen";       // Knopf der Rückfrage: Verb und Gegenstand (U23)
const PAPIERKORB_GELOESCHT = "Eintrag vom {datum} endgültig gelöscht.";
const PAPIERKORB_LOESCHEN_FRAGE = "Eintrag vom {datum} endgültig löschen?\n\nDer Eintrag verschwindet aus dem Papierkorb. Das lässt sich nicht rückgängig machen.";
const SICHERUNG_NUR_AM_RECHNER = "Sicherungsdateien gibt es nur am Rechner, in der App dort.";
function seiteSicherung() {
  window.nachher = () => { sichInfo(); papierkorbLaden(); };
  const verdeckt = ZSICH_FASSUNGEN.includes(PLATTFORM) ? " hidden" : "";
  return `${verdeckt ? `<div class="lade" id="sich-lade" role="status" aria-busy="true" aria-label="Lädt …"></div>` : ""}<div class="card" id="sichern-karte"${verdeckt}><h2>Sichern</h2>
      <p class="hinweis" id="sich-db">Die komplette Datenbank (alle Tage, Urlaub, Regeln, Einstellungen) als Datei. Damit lässt sich alles wiederherstellen.</p>
      ${FERN ? `<p class="hinweis">${SICHERUNG_NUR_AM_RECHNER}</p>` : `<div class="knoepfe"><a class="btn prim" id="sich-dl" href="api/sicherung">Sicherung herunterladen</a></div>`}
      <div id="sich-info"></div></div>
    <div class="card" id="wiederherstellen-karte"${verdeckt}><h2>Wiederherstellen</h2>
      <p class="hinweis">Ersetzt alle Einträge und Einstellungen durch den Stand einer Sicherung. Der jetzige Stand wird vorher automatisch gesichert.</p>
      ${FERN ? `<p class="hinweis">Wiederherstellen geht nur am Rechner, in der App dort.</p>` : `<p class="hinweis" id="wh-zsich" hidden>${WH_ZSICH_TEXT}</p>
      <label for="wh-datei" id="wh-label">${WH_LABEL_DB}</label>
      <input type="file" id="wh-datei" accept="${WH_ARTEN_DB}" hidden data-wechsel="dateiNameZeigen">
      <div class="knoepfe dateiwahl"><button type="button" ${kl("dateiWaehlen")}>Datei auswählen</button><span id="wh-name">keine Datei gewählt</span></div>
      ${pwForm(`<label for="wh-pw" class="wh-pw" hidden>Passwort der Sicherung</label><input type="password" id="wh-pw" class="wh-pw" autocomplete="current-password" hidden>`)}
      <div class="knoepfe"><button class="gef" ${kl("wiederherstellen")}>Wiederherstellen …</button></div>`}
      <div id="wh-fehler"></div>
      <div id="wh-davor"></div>
      <p class="hinweis">Exporte (PDF, Excel, CSV) enthalten nur die Tage, keine Einstellungen. Sie lassen sich hier nicht einspielen.</p></div>
    <div class="card" id="pruefen-karte"${verdeckt}><h2>Prüfen</h2>
      <h3 class="unter">Daten prüfen</h3>
      <p class="hinweis">Sucht in allen Tagen nach Unstimmigkeiten: Gehen vor Kommen, Urlaub und Arbeitszeit am selben Tag, ${modulAn("stempel") ? PRUEFEN_LAUFENDE_UHR : ""}Arbeitszeit an Feiertagen, mehr Urlaub als Anspruch. Die Prüfung ändert nichts.</p>
      <div class="knoepfe"><button id="pruefen-knopf" ${kl("datenPruefen")}>Daten prüfen</button></div>
      <div id="pruefen-ergebnis" role="status"></div>
      <h3 class="unter" id="papierkorb-karte">Gelöschte Tage (Papierkorb)</h3>
      <p class="hinweis">${PAPIERKORB_TEXT}</p>
      <div id="papierkorb-liste" aria-live="polite"><div class="lade klein" role="status" aria-busy="true" aria-label="Lädt …"></div></div>
      <details class="auf" id="app-pruefen-karte"><summary>Erweitert</summary><h3 class="unter">App prüfen</h3>
      <p class="hinweis">Rechnet einen festen Satz erfundener Tage durch und vergleicht mit Werten, die von Hand gerechnet sind. Deine Daten fasst die Prüfung nicht an.</p>
      <div class="knoepfe"><button id="app-pruefen-knopf" ${kl("appPruefen")}>App prüfen</button></div>
      <div id="app-pruefen-ergebnis" role="status"></div></details></div>`;
}
async function datenPruefen() {
  await pruefLauf("#pruefen-knopf", "#pruefen-ergebnis", "GET", "/pruefen", a => { pruefenStand = a; return pruefenListeHtml(a); });
  const box = $("#pruefen-ergebnis"); if (!box) return;
  box.onclick = ev => { const b = ev.target.closest("button[data-befund]"); if (b) befundSetzen(b.dataset.befund, b.dataset.an === "1", b); };
}
async function befundSetzen(schluessel, an, knopf) {
  knopf.disabled = true;
  const box = $("#pruefen-ergebnis"), offen = !an || Boolean(box.querySelector("details[open]"));
  let html;
  try {
    pruefenStand = await api("POST", "/pruefen/ignorieren", {schluessel, ignorieren: an});
    html = pruefenListeHtml(pruefenStand, offen); toast((an ? PRUEFEN_WEG : PRUEFEN_ZURUECK)[1]);
  } catch (e) { html = meldung(e.message) + (pruefenStand ? pruefenListeHtml(pruefenStand, offen) : ""); }
  box.innerHTML = html; beschriften(box);
  (box.querySelector(".pf-ignoriert summary") || $("#pruefen-knopf") || box).focus();
}
function appPruefen() { return pruefLauf("#app-pruefen-knopf", "#app-pruefen-ergebnis", "POST", "/selbsttest", selbsttestHtml); }
async function pruefLauf(knopfWahl, boxWahl, methode, pfad, alsHtml) {
  const knopf = $(knopfWahl);
  knopf.disabled = true; $(boxWahl).innerHTML = `<p class="hinweis">${PRUEFEN_LAEDT}</p>`;
  let html;
  try { html = alsHtml(await api(methode, pfad, methode === "GET" ? undefined : {})); } catch (e) { html = meldung(e.message); }
  const box = $(boxWahl); if (box) { box.innerHTML = html; beschriften(box); }          // die Seite kann inzwischen gewechselt sein
  knopf.disabled = false;
}
function selbsttestHtml(a) {
  if (!a.abweichungen.length) return `<p class="hinweis">${APP_PRUEFEN_OK}</p>`;
  const [zeichen, name] = PRUEFEN_SCHWERE.fehler;
  const zeile = x => `<li class="pf-fehler"><span class="pf-zeichen" aria-hidden="true">${zeichen}</span><span><span class="sr">${name}: </span>${esc(x.name)}: erwartet ${esc(x.erwartet)}, gerechnet ${esc(x.gerechnet)}</span></li>`;
  return `${meldung(`${a.anzahl - a.abweichungen.length} von ${a.anzahl} Werten stimmen.`)}<ul class="pruef-liste">${a.abweichungen.map(zeile).join("")}</ul>`;
}
function pruefenListeHtml(a, offen = false) {
  const tage = `${a.tage.toLocaleString("de-DE")} ${a.tage === 1 ? "Tag" : "Tagen"}`, weg = a.ignoriert || [];   // mit Tausenderpunkt
  const kopf = a.funde.length ? `<ul class="pruef-liste">${a.funde.map(f => pruefZeile(f, PRUEFEN_WEG[0], 1)).join("")}</ul>`
    : `<p class="hinweis">${weg.length ? `Keine offenen Auffälligkeiten in ${tage}. ${weg.length === 1 ? "1 Befund ist" : `${weg.length} Befunde sind`} ausgeblendet.`
      : `Keine Auffälligkeiten in ${tage}.`}</p>`;
  const mehr = a.mehr ? `<p class="hinweis">und ${a.mehr.toLocaleString("de-DE")} weitere</p>` : "";
  const ignoriert = weg.length ? `<details class="auf pf-ignoriert"${offen ? " open" : ""}><summary>${PRUEFEN_IGNORIERT.replace("{n}", weg.length.toLocaleString("de-DE"))}</summary>`
    + `<ul class="pruef-liste">${weg.map(f => pruefZeile(f, PRUEFEN_ZURUECK[0], 0)).join("")}</ul></details>` : "";
  return kopf + mehr + ignoriert;
}
function pruefZeile(f, knopfText, an) {
  const [zeichen, name] = PRUEFEN_SCHWERE[f.schwere] || PRUEFEN_SCHWERE.fehler;
  const text = `<span class="sr">${name}: </span>${esc(f.text)}`;
  return `<li class="pf-${f.schwere === "hinweis" ? "hinweis" : "fehler"}"><span class="pf-zeichen" aria-hidden="true">${zeichen}</span>`
    + `${ZUTUN_ZIEL.test(f.ziel || "") ? `<a href="${esc(f.ziel)}">${text}</a>` : `<span>${text}</span>`}`
    + `<button type="button" class="leise pf-knopf" data-befund="${esc(f.schluessel)}" data-an="${an}" aria-label="${knopfText}: ${esc(f.text)}">${knopfText}</button></li>`;
}
const tagText = t => new Date(t).toLocaleDateString("de-DE", {day: "2-digit", month: "2-digit", year: "numeric"});
async function papierkorbLaden(fehler = null) {
  let html, vorne = fehler ? meldung(fehler.text) : "";
  try {
    const r = await api("GET", "/papierkorb");
    const zeile = e => papierkorbZeile(e) + (fehler?.id === Number(e.id) ? meldung(`${de(e.datum)}: ${fehler.text}`) : "");
    if (r.eintraege.some(e => Number(e.id) === fehler?.id)) vorne = "";
    html = r.eintraege.length ? r.eintraege.map(zeile).join("") : leerHtml(PAPIERKORB_LEER);
  } catch (e) { html = meldung(e.message); }
  const box = $("#papierkorb-liste"); if (!box) return;            // die Seite kann inzwischen gewechselt sein
  box.innerHTML = vorne + html; beschriften(box);
  box.onclick = ev => {
    const b = ev.target.closest("button[data-korb]"), w = ev.target.closest("button[data-korb-weg]");
    if (b) papierkorbZurueck(Number(b.dataset.korb), b);
    if (w) papierkorbLoeschen(Number(w.dataset.korbWeg), w.dataset.datum, w);
  };
}
function papierkorbZeile(e) {
  const zeit = m => m ? zeitText(m) : "";
  const was = [e.art && ARTEN[e.art], e.ho || e.dst ? orteText(zeit(e.ho), zeit(e.dst)) : "", e.eintraege > 1 ? `${e.eintraege} Einträge` : "", e.notiz]
    .filter(Boolean).join(" · ");
  return `<div class="zeile"><span class="bez">${esc(de(e.datum))}<small>${esc(was ? was + " · " : "")}gelöscht ${esc(zeitpunktText(e.zeit))} · ${esc(PAPIERKORB_WEG.replace("{datum}", tagText(e.weg)))}</small></span>
    <span class="knoepfe"><button type="button" data-korb="${Number(e.id)}" aria-label="${esc(de(e.datum))} wiederherstellen">Wiederherstellen</button>
    <button type="button" class="leise gef" data-korb-weg="${Number(e.id)}" data-datum="${esc(e.datum)}" aria-label="${esc(de(e.datum))} endgültig löschen">${PAPIERKORB_LOESCHEN}</button></span></div>`;
}
async function papierkorbZurueck(id, knopf) {
  knopf.disabled = true;
  try {
    const r = await api("POST", "/papierkorb/wiederherstellen", {id});
    seitenCacheLeeren(); toast(`${de(r.datum)} wiederhergestellt.`); papierkorbLaden();
  } catch (e) { papierkorbLaden({id, text: e.message}); }
}
async function papierkorbLoeschen(id, datum, knopf) {
  if (!await frage(PAPIERKORB_LOESCHEN_FRAGE.replace("{datum}", de(datum)), PAPIERKORB_LOESCHEN_JA, true)) return;
  knopf.disabled = true;
  try {
    const r = await api("POST", "/papierkorb/loeschen", {id});
    toast(PAPIERKORB_GELOESCHT.replace("{datum}", de(r.datum))); papierkorbLaden();
  } catch (e) { papierkorbLaden({id, text: e.message}); }
}
function wartenZeigen(box) { box.innerHTML = `<p class="hinweis" role="status">${SICHERUNG_WARTEN}</p>`; }
async function wiederherstellen() {
  const box = $("#wh-fehler"), datei = $("#wh-datei").files[0]; box.innerHTML = "";
  if (istZsich(datei)) return handyWiederDatei();
  if (!datei) { box.innerHTML = meldung("Erst eine Sicherungsdatei wählen."); return; }
  if (datei.size > 5 * 1024 * 1024) { box.innerHTML = meldung("Die Datei ist zu groß (höchstens 5 MB)."); return; }
  const daten = await dateiVorpruefen(box, datei, "/sicherung/wiederherstellen");
  if (daten === null) return;
  if (!(await frage(`Alle Einträge und Einstellungen ersetzen?\n\nDatei: „${dateiNameAmStueck(datei.name)}“\n\n${WIEDERHERSTELLEN_FOLGEN}`, SICHERUNG_ERSETZEN_JA, true))) return;
  wartenZeigen(box);
  try {
    const r = await api("POST", "/sicherung/wiederherstellen", {bestaetigt: true, daten});
    seitenCacheLeeren();
    nachDemLaden(wiederhergestelltText(r));
  } catch (e) { box.innerHTML = meldung(e.message); }
}
const istZsich = datei => !!datei && datei.name.toLowerCase().endsWith(WH_ZSICH) && $("#wh-datei").accept.includes(WH_ZSICH);
const nachtFehler = zeit => zeit ? meldung(`Nachtsicherung am ${zeitpunktText(zeit)} fehlgeschlagen. Ordner „sicherung“ im Datenordner prüfen (Rechte, freier Platz).`) : "";
const probeZeile = p => !p ? "" : p.ok ? `<div class="zeile"><span>Letzte Probe der Sicherung</span><b>${esc(zeitpunktText(p.zeit))}, in Ordnung</b></div>`
  : meldung(`Letzte Probe der Sicherung am ${zeitpunktText(p.zeit)} fehlgeschlagen: Die Sicherung ließ sich nicht fehlerfrei einspielen. Bitte „Daten prüfen“ starten. Die App probt erneut beim nächsten Start und nach der nächsten Nachtsicherung.`);

async function sichInfo() {
  const box = $("#sich-info"); if (!box) return;
  const zeit = zeitpunktText;
  let html = "", davor = null;
  try {
    const i = await api("GET", "/sicherung/info");
    davor = i.davor;
    html += nachtFehler(i.nacht_fehler) + probeZeile(i.probe);
    if (ZSICH_FASSUNGEN.includes(i.plattform)) await handySicherung();
  } catch (e) {}
  sicherungAufdecken();
  html += `<div class="zeile"><span>Zuletzt von Hand gesichert (dieses Gerät)</span><b>${zeit(speicher.l("ho_gesichert", ""))}</b></div>`;
  if ($("#sich-info")) $("#sich-info").innerHTML = html;
  if ($("#wh-davor")) $("#wh-davor").innerHTML = davor && !FERN ? `<div class="zeile"><span class="bez">Stand vor dem letzten Wiederherstellen<small>${esc(zeit(davor.zeit))}</small></span>
    <a class="btn" href="api/sicherung/davor/${encodeURIComponent(davor.name)}">Herunterladen</a></div>` : "";
}

const HANDY_RHYTHMUS = [["taeglich", "täglich"], ["woechentlich", "wöchentlich"], ["aenderung", "bei jeder Änderung"]];
function sicherungAufdecken() {
  $("#sich-lade")?.remove();
  document.querySelectorAll("#sichern-karte,#wiederherstellen-karte,#pruefen-karte").forEach(k => { k.hidden = false; });
}
function teilSetzen(vor, name, html) {
  if (!vor) return;
  vor.parentNode.querySelectorAll(`:scope>[data-teil="${name}"]`).forEach(e => e.remove());
  const t = document.createElement("template"); t.innerHTML = html;
  for (const e of t.content.children) e.dataset.teil = name;
  vor.before(t.content); beschriften(vor.parentNode);
}
async function handySicherung(stand, hinweis) {
  if (!$("#sich-db")) return;
  let s = stand;
  try { s = s || await api("GET", "/handysicherung"); }
  catch (e) { teilSetzen($("#sich-db"), "handy", `<h3 class="unter">Verschlüsselte Sicherung</h3>${meldung(e.message)}`); return; }
  if (!$("#sich-db")) return;
  teilSetzen($("#sich-db"), "handy", handySichernHtml(s, hinweis));
  teilSetzen($("#wh-davor"), "ziel", handyZielHtml(s));
  $("#sich-dl")?.classList.remove("prim");                          // Hauptknopf der Karte ist dann „Jetzt sichern“
  if (ZSICH_FASSUNGEN.includes(s.plattform)) zsichErlauben();
}
function handySichernHtml(s, hinweis) {
  const ziel = !s.ziel.eingerichtet ? "nicht eingerichtet" : HANDY_ZIEL[s.ziel.art] + (s.ziel.erreichbar ? "" : " (gerade nicht erreichbar)");
  const l = s.letzte, bereit = s.ziel.eingerichtet && s.passwort, imBrowser = s.plattform === "browser";
  const fest = speicher.l("ho_speicher_fest", "") === "1";
  const letzte = !l ? "noch nie" : zeitpunktText(l.zeit);   // „fehlgeschlagen“ steht in der Beschriftung: Wort und Datum zusammen sprengten bei 375 px die Zeile
  return `<h3 class="unter">Verschlüsselte Sicherung</h3>
      <p class="hinweis">${imBrowser ? "Die App erstellt eine verschlüsselte Kopie aller Daten. <b>Speichere die Datei danach außerhalb der App</b> (am iPhone „In Dateien sichern“, zum Beispiel in iCloud Drive): Deine Daten liegen sonst nur im Speicher dieses Browsers, und den kann das Gerät leeren." : "Die App legt eine verschlüsselte Kopie aller Daten in deinen Cloud-Speicher."} Lesen kann sie nur, wer das Passwort kennt.</p>
      <div class="zeile"><span>Ziel</span><b>${esc(ziel)}</b></div>
      ${imBrowser ? `<div class="zeile"><span class="bez">Speicher im Gerät<small>${fest ? "Das Gerät hat zugesagt, ihn nicht von selbst zu leeren." : "Das Gerät darf ihn leeren, zum Beispiel bei Platzmangel oder wenn die App lange nicht benutzt wird."}</small></span><b>${fest ? "dauerhaft" : "nicht zugesagt"}</b></div>
      <div class="zeile"><span>Zuletzt als Datei gespeichert</span><b>${esc(zeitpunktText(speicher.l("ho_gesichert", "")))}</b></div>` : ""}
      <div class="zeile"><span class="bez">Letzte Sicherung${s.geprueft && l && l.ok && s.geprueft !== l.zeit ? `<small>zuletzt geprüft ${esc(zeitpunktText(s.geprueft))}, nichts Neues</small>` : l && !l.ok ? "<small>fehlgeschlagen</small>" : ""}</span><b>${esc(letzte)}</b></div>
      ${l && !l.ok ? meldung(l.fehler) : ""}
      <div class="zeile"><span>Sicherungen im Ziel</span><b>${s.sicherungen.length}</b></div>
      ${s.plattform === "android" ? `<div class="knoepfe"><a class="btn" href="zeiterfassung://ordner">${s.ziel.eingerichtet ? "Anderen Ordner wählen" : "Cloud-Ordner wählen"}</a></div><p class="hinweis">Es öffnet sich die Ordnerauswahl deines Geräts. Wähle dort einen Ordner in Google Drive (oder einen anderen Ordner). Die App darf nur in diesen einen Ordner schreiben.${modulAn("abgleich") ? " " + HANDY_ORDNER_SYNC : ""}</p>` : ""}
      ${imBrowser ? "" : `<div class="zeile"><span>Automatisch sichern</span><input type="checkbox" ${s.auto ? "checked" : ""}${s.passwort ? "" : " disabled"} data-wechsel="handyAuto" aria-label="Automatisch sichern"></div>
      <label for="hs-rhythmus">Wie oft</label><select id="hs-rhythmus" data-wechsel="handyRhythmus">${HANDY_RHYTHMUS.map(([w, n]) => `<option value="${w}"${w === s.rhythmus ? " selected" : ""}>${n}</option>`).join("")}</select>`}
      <label for="hs-behalten">Aufbewahren</label><select id="hs-behalten" data-wechsel="handyBehalten">${[3, 7, 14, 30].concat([3, 7, 14, 30].includes(s.behalten) ? [] : [s.behalten]).sort((a, b) => a - b).map(n => `<option value="${n}"${n === s.behalten ? " selected" : ""}>die letzten ${n} Sicherungen</option>`).join("")}</select>
      <h3 class="unter">Passwort der Sicherung</h3>
      <p class="hinweis"><b>Ohne dieses Passwort ist die Sicherung nicht lesbar.</b> Es wird nirgends gespeichert. Ein vergessenes Passwort kann niemand auslesen. Du kannst aber jederzeit ein neues festlegen; ältere Sicherungen öffnet weiter nur das alte. Bewahre es getrennt vom Handy auf, zum Beispiel in einem Passwort-Tresor.</p>
      <div class="zeile"><span>Passwort</span><b>${s.passwort ? "festgelegt" : "noch keines"}</b></div>
      ${pwForm(`<label for="hs-pw1">${s.passwort ? "Neues Passwort" : "Passwort"} (mindestens ${SYNC_PASSWORT_MIN} Zeichen)</label><input type="password" id="hs-pw1" autocomplete="current-password">`)}
      ${pwForm(`<label for="hs-pw2">Passwort wiederholen</label><input type="password" id="hs-pw2" autocomplete="current-password">`)}
      <div class="knoepfe"><button ${kl("handyPasswort")}>${s.passwort ? "Passwort ändern" : "Passwort festlegen"}</button></div>
      ${s.passwort ? `<p class="hinweis">Nach einer Änderung gilt das neue Passwort für neue Sicherungen. Ältere Sicherungen öffnet weiter das alte Passwort.</p>` : ""}
      <div id="hs-pw-meldung" role="status"></div>
      <div class="knoepfe"><button class="prim" ${kl("handyJetzt")}${bereit ? "" : " disabled"}>${imBrowser ? "Sicherung erstellen" : "Jetzt sichern"}</button>
        ${imBrowser && s.sicherungen.length ? `<a class="btn${hinweis ? " prim" : ""}" id="hs-dl" href="api/handysicherung/datei/${encodeURIComponent(s.sicherungen[0].name)}">Neueste Sicherung als Datei speichern</a>` : ""}</div>
      <div id="hs-meldung" role="status">${hinweis ? `<p class="hinweis">${esc(hinweis)}</p>` : ""}</div>
      <p class="hinweis">${imBrowser ? "Gesichert wird die Datenbank der App. Erst die gespeicherte Datei schützt dich: Bewahre sie an einem Ort auf, den dein Gerät selbst sichert (iCloud Drive, „Dateien“)." : `Gesichert wird nur die Datenbank der App. Zusätzlich nimmt die Sicherung deines Geräts (Android-Sicherung im Google-Konto) die Daten mit, wenn sie eingeschaltet ist.`}</p>
      <h3 class="unter">${HANDY_DB_TITEL}</h3>`;
}
function handyZielHtml(s) {
  const wahl = s.sicherungen.map(x => `<option value="${esc(x.name)}">${esc(zeitpunktText(x.zeit))}${x.eigene ? "" : " (anderes Gerät)"}, ${Math.max(1, Math.round(x.bytes / 1024))} KB</option>`).join("");
  return `<h3 class="unter">${HANDY_ZIEL_TITEL}</h3>
      <p class="hinweis">Ersetzt alle Einträge und Einstellungen. Der jetzige Stand wird vorher automatisch gesichert.</p>
      ${wahl ? `<label for="hs-datei">Sicherung</label><select id="hs-datei">${wahl}</select>
      ${pwForm(`<label for="hs-pw3">Passwort der Sicherung (nur nötig bei Sicherungen von einem anderen Gerät oder mit einem früheren Passwort)</label><input type="password" id="hs-pw3" autocomplete="current-password">`)}
      <div class="knoepfe"><button class="gef" ${kl("handyWieder")}>Aus Sicherung wiederherstellen …</button></div>` : `<p class="hinweis">Im Ziel liegt noch keine Sicherung.</p>`}
      <div id="hs-wh-meldung"></div>`;
}
function zsichErlauben() {
  const f = $("#wh-datei"); if (!f) return;
  f.accept = WH_ARTEN_ALLE; $("#wh-label").textContent = WH_LABEL_ALLE; $("#wh-zsich").hidden = false;
}
async function handySetzen(werte) {
  try { handySicherung(await api("PUT", "/handysicherung", werte)); }
  catch (e) { await handySicherung(); kastenFehler($("#hs-meldung"), e.message); }
}
function handyAuto(an) { handySetzen({auto: an}); }
function handyRhythmus(wert) { handySetzen({rhythmus: wert}); }
function handyBehalten(wert) { handySetzen({behalten: +wert}); }
async function handyJetzt() {
  const box = $("#hs-meldung"); box.innerHTML = `<p class="hinweis">Sicherung läuft …</p>`;
  try { const s = await api("POST", "/handysicherung/jetzt", {}); handySicherung(s, s.plattform === "browser" ? "Sicherung erstellt. Jetzt als Datei speichern." : "Gesichert."); }
  catch (e) { await handySicherung(); if ($("#hs-meldung")) $("#hs-meldung").innerHTML = ""; }      // der Fehler steht unter „Letzte Sicherung“
}
async function handyPasswort() {
  const box = $("#hs-pw-meldung"), a = $("#hs-pw1").value, b = $("#hs-pw2").value;
  if (a.length < SYNC_PASSWORT_ALT_MIN) { formFehler(box, `Das Passwort braucht mindestens ${SYNC_PASSWORT_MIN} Zeichen.`, {feld: $("#hs-pw1")}); return; }
  if (a !== b) { formFehler(box, "Die beiden Eingaben sind verschieden.", {feld: $("#hs-pw2")}); return; }
  wartenZeigen(box);
  try { await handySicherung(await api("POST", "/handysicherung/passwort", {passwort: a, belege: await netzBelege(a)})); syncKarte();
    $("#hs-pw-meldung").innerHTML = `<p class="hinweis">Passwort festgelegt. Notiere es jetzt an einem sicheren Ort.</p>`; $("#hs-pw-meldung").scrollIntoView({block: "center"}); }
  catch (e) { formFehler(box, e.message); }
}
async function handyWieder() {
  const box = $("#hs-wh-meldung"), wahl = $("#hs-datei"), text = wahl.options[wahl.selectedIndex].textContent;
  if (!(await frage(`Alle Einträge und Einstellungen durch die Sicherung vom ${text} ersetzen?\n\n${WIEDERHERSTELLEN_FOLGEN}`, SICHERUNG_ERSETZEN_JA, true))) return;
  wartenZeigen(box);
  try {
    const r = await api("POST", "/handysicherung/wiederherstellen", {bestaetigt: true, datei: wahl.value, passwort: $("#hs-pw3").value});
    seitenCacheLeeren();
    nachDemLaden(wiederhergestelltText(r));
  } catch (e) { box.innerHTML = meldung(e.message); }
}

async function dateiVorpruefen(box, datei, pfad, mehr = {}) {
  wartenZeigen(box);
  try {
    const daten = await dateiBase64(datei);
    await api("POST", pfad, {pruefen: true, daten, ...mehr});
    box.innerHTML = "";
    return daten;
  } catch (e) { box.innerHTML = meldung(e.message); return null; }
}
async function handyWiederDatei() {
  const box = $("#wh-fehler"), datei = $("#wh-datei").files[0]; box.innerHTML = "";
  if (datei.size > 5 * 1024 * 1024) { box.innerHTML = meldung("Die Datei ist zu groß (höchstens 5 MB)."); return; }
  const passwort = $("#wh-pw").value, daten = await dateiVorpruefen(box, datei, "/handysicherung/wiederherstellen", {passwort});
  if (daten === null) return;
  if (!(await frage(`Alle Einträge und Einstellungen ersetzen?\n\nDatei: „${dateiNameAmStueck(datei.name)}“\n\n${WIEDERHERSTELLEN_FOLGEN}`, SICHERUNG_ERSETZEN_JA, true))) return;
  wartenZeigen(box);
  try {
    const r = await api("POST", "/handysicherung/wiederherstellen", {bestaetigt: true, daten, passwort});
    seitenCacheLeeren();
    nachDemLaden(wiederhergestelltText(r));
  } catch (e) { box.innerHTML = meldung(e.message); }
}

function dateiWaehlen() { $("#wh-datei").click(); }
function dateiNameZeigen(wert, feld) {
  const d = feld.files[0];
  $("#wh-fehler").innerHTML = "";                                   // Meldung zur vorigen Datei gilt nicht mehr
  $("#wh-name").textContent = d ? d.name.replace(DATUM_BINDESTRICH, "$1\u2011") : "keine Datei gewählt";   // Datum „2026-11-18“ bleibt zusammen
  document.querySelectorAll(".wh-pw").forEach(e => { e.hidden = !istZsich(d); });
}
// ---- seiten/sync.js ----
"use strict";
const SYNC_KONFLIKT = 409, SYNC_GEKOPPELT = "Gekoppelt. Die Geräte synchronisieren jetzt miteinander.";
const SYNC_PAUSIERT = "Pausiert: Der Speicherort ist gerade zu. Im Netz, in dem du ihn eingeschaltet hast, öffnet er meist von selbst wieder. Bist du schon dort (zum Beispiel nach einem Update der App oder wenn das Gerät eine neue Adresse bekommen hat), schalte ihn hier einmal neu ein. Dann gilt ab jetzt dieses Netz.";
const SYNC_NETZ_FRAGE = "Die Freigabe ist für die Adresse eingeschaltet, die dieses Gerät gerade hat, aber dieses Netz hast du noch nicht bestätigt. Ein fremdes WLAN kann dieselbe Adresse vergeben. Nur wenn du gerade zu Hause (oder in deinem VPN) bist: bestätigen. Sonst bleibt die Freigabe hier zu.";
const SYNC_GITHUB_NUR_SERVER = "Diese Web-App vom eigenen Server synchronisiert nur mit diesem Server, nicht mehr über GitHub. Bitte die Verbindung trennen.";
const SYNC_SERVER_WEG = "Der Server ist gerade nicht erreichbar. Bitte später noch einmal versuchen.";
const SYNC_IM_NETZ = "Nach dem Koppeln bleibt dieses Gerät Speicherort, aber nur in diesem Netz und ohne Anmeldung. In einem anderen Netz schließt er, zu Hause öffnet er wieder.";
function uebersprungenText(n) {
  return `Beim Synchronisieren hat dieses Gerät ${n} ${n === 1 ? "Änderung" : "Änderungen"} eines anderen Geräts nicht übernommen. ${n === 1 ? "Sie passt" : "Sie passen"} nicht zum Stand dieses Geräts. Vergleiche im Zweifel deine Tage auf beiden Geräten.`;
}
async function lokalesNetzOderHinweis(feld) {
  if (await lokalesNetzSichern()) return true;
  syncBox(feld).innerHTML = lokalesNetzHinweis();
  return false;
}
const EIGENES_NETZ_IP = /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|\[f[cd][0-9a-f]{0,2}:|\[fe[89ab][0-9a-f]:|\[::ffff:(a[0-9a-f]{2}|c0a8|a9fe|ac1[0-9a-f]):)/i;   // privat, Link-Local, IPv6 ULA, fe80 und IPv4-gemappt (URL schreibt sie hex)
const EIGENES_NETZ_NAME = /(^[^.]+|\.(local|home\.arpa|lan|home|internal|localdomain|fritz\.box))$/i;   // ohne Punkt oder mit Endung für das Heimnetz
const ADRESSE_OHNE_PROTOKOLL = "http:";   // nur zum Zerlegen einer Adresse ohne Protokoll, keine Verbindung
function adresseImEigenenNetz(adresse) {
  let host;
  try { host = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(adresse) ? adresse : ADRESSE_OHNE_PROTOKOLL + "//" + adresse).hostname; } catch (e) { return true; }
  return EIGENES_NETZ_IP.test(host) || !host.startsWith("[") && EIGENES_NETZ_NAME.test(host);   // IPv6-Literal hat keinen Punkt, ist aber kein Name
}
const GITHUB_PRIVAT ="Lege dafür ein privates Repo an.";           // Empfehlung bei jedem Weg zu GitHub (Auftrag 29.11.2026)
const SYNC_ZUM_GERAET = "geraet";   // Abschnitt der Adresse #/sync/geraet: Sprung aus Einstellungen › Geräte und Anmeldung auf den Eintrag dieses Geräts
let SYNC_ZUM_GERAET_OFFEN = false;   // beim Aufruf der Seite mit #/sync/geraet gesetzt, nach dem einen Sprung wieder aus
function syncEigenesHtml(e, mitName = false) {
  const vorgabe = geraetVorgabe(e);
  return `<div class="zeile sync-eintrag"><p id="sync-dieses-geraet" class="sync-eigenes sync-geraet"><b>${esc(geraetName(e))} · dieses Gerät</b><br><small>${e.eigener_name && vorgabe ? esc(vorgabe) + "<br>" : ""}Kennung ${esc(e.kurz)}, Sync-Datei ${esc(e.name)}</small></p>
    ${mitName && e.name_max ? `<label for="sync-geraet-name">Name dieses Geräts (so sehen ihn deine anderen Geräte${vorgabe ? `; ohne Namen: ${esc(vorgabe)}` : ""})</label>
    <input type="text" id="sync-geraet-name" maxlength="${esc(e.name_max)}" autocomplete="off" value="${esc(e.eigener_name)}">
    <div id="sync-name-meldung" role="status"></div><div class="knoepfe"><button type="button" ${kl("syncGeraetName")}>Name speichern</button></div>` : ""}</div>`;
}
const STAND_GLEICH = "Alle Geräte auf demselben Stand", STAND_OFFEN = "Noch nicht alle Geräte auf demselben Stand. Das gleicht sich beim nächsten Synchronisieren an.";
const STAND_UNBEKANNT = "Der Stand eines Geräts ist unbekannt: Seine Sync-Datei ist hier noch nicht gelesen.";   // gesperrt (anderes Passwort) oder nie gelesen
function standSaetze(liste) {
  const hinkt = liste.filter(g => g.hinkt_seit).sort((a, b) => a.hinkt_seit < b.hinkt_seit ? -1 : 1);
  return [...hinkt.map(g => geraetName(g) + " hinkt seit " + de(g.hinkt_seit.slice(0, 10)) + " hinterher"), ...liste.filter(g => g.alte_version).map(g => geraetName(g) + " benutzt eine ältere App-Version")];
}
const standAktiv = liste => liste.filter(g => !g.abgemeldet && "gleich" in g);
function standLage(liste) {
  const aktiv = standAktiv(liste);
  return !aktiv.length ? "" : standSaetze(aktiv).length ? "alt" : aktiv.every(g => g.gleich === true) ? "ok" : "offen";
}
function syncGesundheitHtml(liste) {
  const lage = standLage(liste);
  if (!lage) return "";
  const aktiv = standAktiv(liste), gelb = standSaetze(aktiv);
  const satz = lage === "ok" ? STAND_GLEICH : aktiv.some(g => g.gleich === false) ? STAND_OFFEN : STAND_UNBEKANNT;
  const zeilen = gelb.length ? gelb.map(t => `<b>${esc(t)}</b>`).join("<br>") : `<b>${esc(satz)}</b>`;
  return `<h3 class="unter">Stand der Geräte</h3><div id="sync-gesundheit" role="status"><p class="sync-stand"><span class="sync-ampel ${esc(lage)}" aria-hidden="true">${esc(SYNC_AMPEL[lage][0])}</span><span>${zeilen}</span></p></div>`;
}
function geraetStandText(g) {
  if (!("gleich" in g) || g.abgemeldet) return "";
  const stand = g.hinkt_seit ? "hinkt seit " + de(g.hinkt_seit.slice(0, 10)) + " hinterher" : g.gleich ? "gleicher Stand wie dieses Gerät" : g.gleich === false ? "Stand weicht noch ab" : "";
  return [stand, g.alte_version ? "ältere App-Version" : ""].filter(Boolean).join(", ");
}
function syncGeraetName() {
  return syncSenden("PUT", "/abgleich", {geraet_name: $("#sync-geraet-name").value}, "Name gespeichert. Deine anderen Geräte sehen ihn nach dem nächsten Synchronisieren.", "#sync-name-meldung", "#sync-geraet-name");
}
function syncZumGeraet() {
  const eintrag = $("#sync-dieses-geraet");
  if (!SYNC_ZUM_GERAET_OFFEN || !eintrag) return;
  SYNC_ZUM_GERAET_OFFEN = false;
  eintrag.classList.add("markiert");
  requestAnimationFrame(() => requestAnimationFrame(() => ueberschriftZeigen(eintrag)));
  history.replaceState(history.state, "", "#/sync");
}
function seiteSync() {
  SYNC_ZUM_GERAET_OFFEN = hashTeile()[1] === SYNC_ZUM_GERAET;
  window.nachher = () => { syncKarte(); };
  return `<div id="sync-karte"></div>`;
}
async function syncSenden(methode, pfad, werte, hinweis, feld, eingabe) {
  try {
    const antwort = await api(methode, pfad, werte);
    hinweis = antwort?.hinweis || (typeof hinweis === "function" ? hinweis(antwort) : hinweis);   // der Dienst nennt einen eigenen (z. B. GitHub beim Koppeln nicht übernommen)
    await syncKarte(antwort, feld ? "" : hinweis);
    const box = feld && syncBox(feld);
    if (box) { box.innerHTML = `<p class="hinweis">${esc(hinweis)}</p>`; box.scrollIntoView({block: "nearest"}); }
    seitenCacheLeeren(); return true;
  }
  catch (e) {                                                         // Karte nicht neu zeichnen: getippte Eingaben (Token, Adresse, Code) blieben sonst nicht stehen
    if (PLATTFORM === "browser" && e.kennung === WIEDERHOLEN_KENNUNG) githubNochmal(true, STAFFEL);   // „Jetzt synchronisieren“ gescheitert, vergeht von selbst: Staffel
    const karte = $("#sync-karte");
    if (e.uebernommen && karte && !karteInArbeit(karte)) await syncKarte();   // übernommen, nur das Hochladen scheiterte: der neue Stand steht in der Karte, getippte Eingaben bleiben
    const box = syncBox(feld);
    if (!box) { await syncKarte(); return false; }
    formFehler(box, e.message, {feld: eingabe && $(eingabe)}); return false;
  }
}
const syncBox = feld => (feld && $(feld)) || $("#sync-meldung");
function syncDateiWaehlen() { const feld = $("#sync-datei"); feld.value = ""; feld.click(); }
async function syncEinlesen() {
  const datei = $("#sync-datei").files[0]; if (!datei) return;
  const pw = $("#sync-pw") ? $("#sync-pw").value : "";
  $("#sync-meldung").innerHTML = `<p class="hinweis">Datei wird eingelesen …</p>`;
  syncSenden("POST", "/abgleich/einlesen", {name: datei.name, daten: await dateiBase64(datei), passwort: pw}, "Eingelesen und synchronisiert. Jetzt „Meine Sync-Datei speichern“, damit die anderen Geräte deinen Stand bekommen.");
}
function syncAuto(an) {
  if (PLATTFORM === "browser") { speicher.s("ho_abgleich_auto", an ? "1" : "0"); toast(an ? "Automatisch synchronisieren: an." : "Automatisch synchronisieren: aus. Synchronisieren nur noch mit „Jetzt synchronisieren“."); return; }
  syncSenden("PUT", "/abgleich", {auto: an});
}
function syncOberflaeche(an) { syncSenden("PUT", "/abgleich", {oberflaeche: an}, an ? "Freigegeben. Jetzt den Code mit dem Handy scannen." : "Freigabe beendet. Der alte Code gilt nicht mehr.", "#sync-netz-meldung"); }
async function syncFreigabe(an) {
  if (an && !(await lokalesNetzOderHinweis("#sync-netz-meldung"))) { const schalter = $("[data-wechsel=syncFreigabe]"); if (schalter) schalter.checked = false; return false; }
  return syncSenden("PUT", "/abgleich", {freigabe: an}, an ? "Dieses Gerät ist jetzt der Speicherort." : "Freigabe beendet.", "#sync-netz-meldung");
}
async function syncServer() {
  const adresse = $("#sync-server").value.trim();
  if (adresse && adresseImEigenenNetz(adresse) && !(await lokalesNetzOderHinweis("#sync-srv-meldung"))) return false;
  const benutzer = $("#sync-s-benutzer")?.value.trim() || "", passwort = $("#sync-s-passwort")?.value || "";
  return syncSenden("PUT", "/abgleich", {server: $("#sync-server").value.trim(), ...(benutzer || passwort ? {benutzer, passwort} : {})}, benutzer ? "Angemeldet und Adresse gespeichert." : "Adresse gespeichert.", "#sync-srv-meldung", "#sync-server");
}
async function syncServerAbmelden() {
  try { await api("POST", "/abgleich/server-abmelden", {}); await syncKarte(null, "Abgemeldet. Zum Synchronisieren mit dem Server neu anmelden."); }
  catch (e) { syncBox("#sync-srv-meldung").innerHTML = meldung(e.message); }
}
function syncNetzBestaetigen() { return syncSenden("POST", "/abgleich/netz-bestaetigen", {}, "Bestätigt. In diesem Netz ist die Freigabe jetzt offen.", "#sync-netz-meldung"); }
async function syncHandyEntfernen(id, name) {
  if (!(await frage(`„${name}“ abmelden?\n\nDas Handy kommt erst mit einem neuen QR-Code wieder herein.`, "Handy abmelden", true))) return;
  return syncSenden("POST", "/abgleich/handy-entfernen", {id}, `„${name}“ abgemeldet.`, "#sync-netz-meldung");
}
function syncGithub() {
  syncBox("#sync-gh-meldung").innerHTML = `<p class="hinweis">GitHub wird gefragt …</p>`;
  return syncSenden("PUT", "/abgleich", {github: {repo: $("#sync-gh-repo").value.trim(), token: $("#sync-gh-token").value.trim()}}, "Mit GitHub verbunden. Weiter mit „Jetzt synchronisieren“.", "#sync-gh-meldung", "#sync-gh-repo");
}
function syncGithubTrennen() { syncSenden("PUT", "/abgleich", {github: null}, "Verbindung getrennt. Die Dateien im Repo bleiben liegen.", "#sync-gh-meldung"); }
async function syncGeraetEntfernen(name, anzeige, kurz) {
  if (!(await frage(`„${anzeige}“ (Kennung ${kurz}) entfernen?\n\nNur seine Sync-Datei am Speicherort wird gelöscht. Deine Einträge bleiben auf allen Geräten. Synchronisiert das Gerät später wieder, ist es wieder dabei.`, "Gerät entfernen", true))) return;
  const pw = $("#sync-pw") ? $("#sync-pw").value : "";
  if (PLATTFORM === "browser" && NETZ) {                                 // erst in der Ablage des Servers, sonst käme die Datei beim nächsten Sync wieder
    const fehler = await netzEntfernen(name, pw);
    if (fehler) { $("#sync-meldung").innerHTML = meldung(fehler); return; }
  }
  return syncSenden("POST", "/abgleich/entfernen", {name, passwort: pw}, `„${anzeige}“ (Kennung ${kurz}) entfernt. Deine Einträge bleiben.`);
}
async function netzEntfernen(name, passwort) {
  try {
    const r = await fetch(ABLAGE, {cache: "no-store", signal: netzFrist()});
    if (!r.ok) return SYNC_SERVER_WEG;
    const ablage = await r.json(), d = (ablage.dateien || []).find(x => x.name === name);
    if (!d) return "";
    const nachweis = ablage.nachweis ? (await api("POST", "/abgleich/nachweis", {ablage: ablage.nachweis, passwort, vorher: d.summe, loeschen: name})).nachweis : "";
    const antwort = await fetch(ABLAGE + "/" + encodeURIComponent(name), {method: "DELETE", headers: {"Content-Type": "application/json"}, body: JSON.stringify({nachweis}), signal: netzFrist()});
    return antwort.ok || antwort.status === 404 ? "" : await ablageFehlerText(antwort);
  } catch (e) { return e.status ? e.message : SYNC_SERVER_WEG; }          // Meldung der App (z. B. Passwort) oder keine Verbindung
}
const SYNC_ORDNER_WEG = "Ordner entfernt. Dieses Gerät synchronisiert nicht mehr über den Cloud-Ordner.";
function syncOrdner() {
  const ordner = $("#sync-ordner").value.trim();
  return syncSenden("PUT", "/abgleich", {ordner}, ordner ? "Ordner gespeichert." : SYNC_ORDNER_WEG, "#sync-ordner-meldung", "#sync-ordner");
}
async function syncJetzt() {
  const pw = $("#sync-pw")?.value || SYNC_PW_FUEHRUNG;
  if (DEMO?.aktiv) { $("#sync-meldung").innerHTML = syncDemoHinweis(); return; }   // bekannter Zustand, kein Fehler: neutral statt roter Meldung des Dienstes (D37)
  $("#sync-meldung").innerHTML = `<p class="hinweis">Synchronisiere …</p>`;
  if (PLATTFORM === "browser" && EIGEN) {
    const s = await netzSync(pw), text = s?.letzter?.ok ? syncErgebnisText({...s.letzter, uebernommen: s.neu}) : "";
    if (s) { await syncKarte(s, text); if (text) toast(text); return; }
    if (ABLAGE_FEHLER === ABLAGE_ANMELDUNG) { await syncKarte(); return; }   // Anmeldung abgelaufen: die Karte nennt es, kein „Nichts Neues“ daneben
  }
  let text = "";                                                       // Ergebnis zusätzlich als Meldung: die neu gezeichnete Karte sagt der Screenreader nicht sicher an
  const ergebnis = a => { const t = syncErgebnisText(a?.letzter); text = a?.letzter?.ok === false ? "" : t; return t; };
  if (await syncSenden("POST", "/abgleich/jetzt", {passwort: pw}, ergebnis) && text) toast(text);
}
let scanStrom = null;
const SCAN_FALSCH = "Das ist kein Code dieser App. Bitte den Code am anderen Gerät neu anzeigen oder eintippen.";   // gelesen, aber keine 16 Zeichen
const SCAN_ZEIT = "Es wurde kein Code erkannt. Bitte den Code eintippen.";                                         // 60 Sekunden ohne Treffer
function scanStop() { if (scanStrom) { scanStrom.getTracks().forEach(t => t.stop()); scanStrom = null; } const v = $("#sync-video"); if (v) v.hidden = true; }
async function syncScannen() {
  const box = syncBox("#sync-kp-meldung");
  if (scanStrom) { scanStop(); return; }
  if (!window.ZeiterfassungHuelle || !navigator.mediaDevices) { box.innerHTML = meldung("Dieses Gerät kann hier keinen QR-Code lesen. Bitte den Code eintippen."); return; }
  try { scanStrom = await navigator.mediaDevices.getUserMedia({video: {facingMode: "environment"}}); }
  catch (e) { box.innerHTML = meldung("Ohne Zugriff auf die Kamera geht das Scannen nicht. Bitte den Code eintippen."); return; }
  const v = $("#sync-video"), bild = document.createElement("canvas"), stift = bild.getContext("2d", {willReadFrequently: true}), ende = Date.now() + 60000;
  v.srcObject = scanStrom; v.hidden = false;
  try { await v.play(); } catch (e) {}
  while (scanStrom && Date.now() < ende && $("#sync-video") === v) {           // endet auch, wenn die Seite gewechselt wird
    let code = "";
    const b = Math.min(640, v.videoWidth || 0), h = b ? Math.round(v.videoHeight * b / v.videoWidth) : 0;
    if (b && h) {
      bild.width = b; bild.height = h; stift.drawImage(v, 0, 0, b, h);
      const px = stift.getImageData(0, 0, b, h).data, grau = new Uint8Array(b * h);
      for (let i = 0; i < grau.length; i++) grau[i] = (px[4 * i] * 77 + px[4 * i + 1] * 150 + px[4 * i + 2] * 29) >> 8;
      let text = "";
      for (let i = 0; i < grau.length; i += 8192) text += String.fromCharCode.apply(null, grau.subarray(i, i + 8192));
      try { code = window.ZeiterfassungHuelle.qrLesen(b, h, btoa(text)) || ""; } catch (e) {}
    }
    if (code.replace(/[^A-Za-z0-9]/g, "").length === 16) { scanStop(); $("#sync-code").value = code; syncKoppelnAnnehmen(); return; }
    if (code) { scanStop(); box.innerHTML = meldung(SCAN_FALSCH); return; }
    await new Promise(r => setTimeout(r, 250));
  }
  const abgelaufen = !!scanStrom && $("#sync-video") === v;               // nicht, wenn die Person das Lesen selbst beendet oder die Seite gewechselt hat
  scanStop();
  if (abgelaufen) box.innerHTML = meldung(SCAN_ZEIT);
}
async function syncKoppeln() {
  if (!(await lokalesNetzOderHinweis("#sync-kp-meldung"))) return;
  syncSenden("POST", "/abgleich/koppeln", {}, "Code angezeigt. Jetzt am anderen Gerät eingeben.", "#sync-kp-meldung");
}
async function syncKoppelnAnnehmen() {
  const code = $("#sync-code").value.trim();
  if (code.replace(/[^A-Za-z0-9]/g, "").length !== 16) { formFehler(syncBox("#sync-kp-meldung"), "Der Code hat 16 Zeichen.", {feld: $("#sync-code")}); return; }
  if (!(await lokalesNetzOderHinweis("#sync-kp-meldung"))) return;
  let antwort;
  try { antwort = await api("POST", "/abgleich/koppeln/annehmen", {code}); }
  catch (e) {
    if (e.status !== SYNC_KONFLIKT || !(await frage(e.message, "Gerät trotzdem koppeln", true))) { formFehler(syncBox("#sync-kp-meldung"), e.message, {feld: $("#sync-code")}); return; }
    return syncSchrittNach(SYNC_ERSTER_LAUF, () => syncSenden("POST", "/abgleich/koppeln/annehmen", {code, bestaetigt: true}, SYNC_GEKOPPELT, "#sync-kp-meldung"));
  }
  if (SYNC_SCHRITT) SYNC_SCHRITT = SYNC_ERSTER_LAUF;                    // geführt: Gekoppelt bringt Speicherort und Passwort mit
  await syncKarte(null, antwort?.hinweis || SYNC_GEKOPPELT); seitenCacheLeeren();   // GitHub nicht mitgenommen: der Grund statt „gekoppelt“
}
async function syncPasswort() {
  const a = $("#sync-pw1").value, b = $("#sync-pw2")?.value ?? a;
  if (a.length < SYNC_PASSWORT_ALT_MIN) { formFehler($("#sync-meldung"), `Das Passwort braucht mindestens ${SYNC_PASSWORT_MIN} Zeichen.`, {feld: $("#sync-pw1")}); return; }
  if (a !== b) { formFehler($("#sync-meldung"), "Die beiden Eingaben sind verschieden.", {feld: $("#sync-pw2")}); return; }
  return syncSenden("POST", "/abgleich/passwort", {passwort: a, belege: await netzBelege(a)}, "Passwort festgelegt. Notiere es jetzt an einem sicheren Ort.");
}
function syncWahl(art, schluessel, wahl) { syncSenden("POST", "/abgleich/entscheiden", {art, schluessel, wahl}, "", "#sync-k-meldung"); }
async function syncAlle(wahl) {
  if (!(await frage(wahl === "hier" ? "Bei allen Konflikten den Eintrag dieses Geräts behalten?" : "Bei allen Konflikten den Eintrag des anderen Geräts übernehmen?", wahl === "hier" ? "Einträge hier behalten" : "Einträge übernehmen", true))) return;
  syncSenden("POST", "/abgleich/entscheiden", {alle: wahl}, "", "#sync-k-meldung");
}


let SYNC_DATEIEN_DA = false;                                          // am gewählten Speicherort liegen schon Sync-Dateien (Antwort „dateien_da“ auf Schritt 2)
const SYNC_PW_FESTLEGEN = "Sync-Passwort festlegen", SYNC_PW_EINGEBEN = "Sync-Passwort eingeben";
let SYNC_SCHRITT = null, SYNC_WEG = "", SYNC_GEZEIGT = null;           // null: nicht geführt (Leerzustand oder heutige Karten)
let SYNC_ALLE = false;                                                    // „Alle Einstellungen zeigen“ gilt bis zum Neuladen
let SYNC_PW_FUEHRUNG = "";
const SYNC_SCHRITTE = 4, SYNC_PASSWORT_SCHRITT = 3, SYNC_ERSTER_LAUF = 4;
const SYNC_FUEHRT = ["desktop", "android"];
const SYNC_BEISPIEL = "Beispiel: So sieht die Liste deiner Geräte aus.";   // über der Liste der Geräte im Demo-Modus (syncGeraeteHtml)
const SYNC_DEMO = "Im Demo-Modus wird nichts synchronisiert. Einrichten geht nach „Demo beenden“ mit deinen echten Daten.";   // gleich beim Öffnen, nicht erst als Fehler in Schritt 2
function syncDemoHinweis() { return DEMO?.aktiv ? `<p class="hinweis">${SYNC_DEMO}</p>` : ""; }                            // Server, Web-App und freigegebene Oberfläche haben keine Wahl des Speicherorts
const SYNC_WEGE = [["ordner", "Cloud-Ordner", "Ein Ordner, den alle Geräte sehen, zum Beispiel in Google Drive oder iCloud Drive.", ""],
  ["server", "Eigener Server", "Die Zeiterfassung auf deinem Server im Heimnetz, auch über VPN. Lege dort zuerst das Sync-Passwort fest.", ""],
  ["koppeln", "Per Code mit einem anderen Gerät", "Im selben WLAN oder VPN: Das andere Gerät zeigt einen Code, du gibst ihn hier ein.", "koppeln"],
  ["freigabe", "Dieses Gerät als Speicherort", "Die anderen Geräte im selben WLAN oder VPN synchronisieren direkt mit diesem.", ""],
  ["github", "GitHub", `Ein eigenes Repo bei GitHub, von überall erreichbar. ${GITHUB_PRIVAT}`, "github"]];
function syncFuehren(s) {
  if (!SYNC_FUEHRT.includes(s.plattform) || s.fern || PERSON) return false;
  return SYNC_SCHRITT !== null || (!syncEingerichtet(s) && !s.letzter);
}
function syncAngabenHtml(s) {
  if (SYNC_WEG === "ordner") return s.plattform === "android"
    ? `<p class="hinweis">Es öffnet sich die Ordnerauswahl deines Geräts. Wähle dort einen Ordner in Google Drive (oder einen anderen Ordner).</p><div class="knoepfe"><a class="btn" href="zeiterfassung://ordner">Cloud-Ordner wählen</a></div>`
    : `<label for="sync-ordner">Ordner zum Synchronisieren (ganzer Pfad)</label><input type="text" id="sync-ordner" autocomplete="off" spellcheck="false" value="${esc(s.ordner || "")}">`;
  if (SYNC_WEG === "server") return `<label for="sync-server">Adresse des eigenen Servers, so wie im Browser (auch mit IP und Port)</label><input type="url" id="sync-server" autocomplete="off" spellcheck="false" value="${esc(s.server || "")}">
    ${pwForm(`<label for="sync-s-benutzer">Benutzername oder E-Mail (nur bei einem Server mit Anmeldung)</label><input type="text" id="sync-s-benutzer" autocomplete="username" autocapitalize="none" spellcheck="false">
    <label for="sync-s-passwort">Passwort beim Server (wird nicht gespeichert)</label><input type="password" id="sync-s-passwort" autocomplete="current-password">`, false)}`;
  if (SYNC_WEG === "github") return `<p class="hinweis">${GITHUB_PRIVAT} Es sollte leer sein. Dazu kommt ein Token nur für dieses Repo mit „Contents: Read and write“.</p>
    ${pwForm(`<label for="sync-gh-repo">Repo (konto/name)</label><input type="text" id="sync-gh-repo" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="konto/name">
    <label for="sync-gh-token">Token</label><input type="password" id="sync-gh-token" autocomplete="off">`, false)}`;
  if (SYNC_WEG === "koppeln") return `<p class="hinweis">Am anderen Gerät unter „Synchronisieren“ „Code anzeigen“ wählen. ${SYNC_IM_NETZ}</p>
    <label for="sync-code">Code vom anderen Gerät</label><input type="text" id="sync-code" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="XXXX-XXXX-XXXX-XXXX" maxlength="24">${s.plattform === "android" ? `<video id="sync-video" class="koppel-video" playsinline muted hidden></video>` : ""}`;
  return `<p class="hinweis">Die anderen Geräte tragen danach die Adresse dieses Geräts als eigenen Server ein. Erreichbar sind nur die verschlüsselten Sync-Dateien, nicht die App. ${SYNC_IM_NETZ}</p>`;
}
function syncSchrittInhalt(s) {
  if (s.dateien_da === true) SYNC_DATEIEN_DA = true;
  const wege = SYNC_WEGE.filter(([, , , modul]) => !modul || modulAn(modul));
  if (SYNC_SCHRITT === 1) return ["Wo sollen die Daten liegen?", `<div class="profil-wahl">${wege.map(([k, name, satz]) => `<button type="button" ${kl("syncWegWaehlen", k)}><b>${name}</b><small>${satz}</small></button>`).join("")}</div>`, ""];
  if (SYNC_SCHRITT === 2) return [SYNC_WEGE.find(([k]) => k === SYNC_WEG)[1], syncAngabenHtml(s),
    SYNC_WEG === "koppeln" ? `<button class="prim" ${kl("syncKoppelnAnnehmen")}>Koppeln</button>${s.plattform === "android" ? `<button type="button" ${kl("syncScannen")}>QR-Code scannen</button>` : ""}` : `<button class="prim" ${kl("syncWeiter")}>Weiter</button>`];
  if (SYNC_SCHRITT === SYNC_PASSWORT_SCHRITT) return [SYNC_DATEIEN_DA ? SYNC_PW_EINGEBEN : SYNC_PW_FESTLEGEN, `${pwForm(`<label for="sync-pw1">Sync-Passwort (mindestens ${SYNC_PASSWORT_MIN} Zeichen, auf allen Geräten dasselbe)</label><input type="password" id="sync-pw1" autocomplete="current-password">`)}
    ${SYNC_DATEIEN_DA ? "" : pwForm(`<label for="sync-pw2">Sync-Passwort wiederholen</label><input type="password" id="sync-pw2" autocomplete="current-password">`)}
    <p class="hinweis"><b>Ohne dieses Passwort sind die Sync-Dateien nicht lesbar.</b> Es wird nirgends gespeichert. Bewahre es getrennt vom Gerät auf.</p>`, `<button class="prim" ${kl("syncWeiter")}>Weiter</button>`];
  const l = s.letzter;
  return ["Zum ersten Mal synchronisieren", `<p class="hinweis">Einträge, die nur auf einem Gerät stehen, kommen ohne Rückfrage auf alle anderen. Gefragt wirst du nur, wenn derselbe Tag auf zwei Geräten verschieden ist.</p>
    ${!l ? "" : l.ok ? `<p class="hinweis">${esc(syncErgebnisText(l))}</p>` : meldung(l.fehler)}${l && (!l.ok || l.gesperrt) ? syncPwFeldFuehrung() : ""}`,
    `<button class="${l?.ok ? "" : "prim"}" ${kl("syncJetzt")}>Jetzt synchronisieren</button><button class="${l?.ok ? "prim" : ""}" ${kl("syncFertig")}>Fertig</button>`];
}
function syncPwFeldFuehrung() {
  return pwForm(`<label for="sync-pw">Sync-Passwort (dasselbe wie auf deinen anderen Geräten)</label><input type="password" id="sync-pw" autocomplete="current-password">`);
}
function syncEinrichtenKarte(s) {
  const beispiel = DEMO?.aktiv && s.andere_geraete?.length;          // die Demo zeigt Beispielgeräte (demo.geraete_fuer), gespeichert ist nichts
  if (SYNC_SCHRITT === null) return `<div class="card leer"><h2>Synchronisieren</h2><p>Noch kein Gerät verbunden.</p>
    <p class="hinweis">Hält deine Geräte auf demselben Stand, verschlüsselt und ohne fremden Dienst.</p>${syncDemoHinweis()}${beispiel ? syncGeraeteHtml(s.andere_geraete, s.veraltet_tage, s.dieses_geraet)
      : s.dieses_geraet ? syncEigenesHtml(s.dieses_geraet) : ""}
    <div class="knoepfe"><button class="prim" ${kl("syncEinrichten")}>Einrichten</button><button ${kl("syncAlleWege")}>Alle Einstellungen zeigen</button></div></div>`;
  if (SYNC_SCHRITT === SYNC_PASSWORT_SCHRITT && s.passwort) SYNC_SCHRITT = SYNC_ERSTER_LAUF;   // Passwort schon da (zum Beispiel vom Koppeln)
  const [titel, felder, aktion] = syncSchrittInhalt(s);
  return `<div class="card sync-schritt"><h2>Synchronisieren einrichten</h2><p class="hinweis">Schritt ${SYNC_SCHRITT} von ${SYNC_SCHRITTE}</p>
    <p id="sync-schritt-titel" tabindex="-1">${esc(titel)}</p>${syncDemoHinweis()}${felder}
    <div class="knoepfe">${SYNC_SCHRITT > 1 ? `<button class="leise" ${kl("syncZurueck")}>Zurück</button>` : `<button class="leise" ${kl("syncAbbrechen")}>Abbrechen</button>`}${aktion}</div>
    <div id="sync-meldung" role="status"></div></div>`;
}
function syncFuehrungZeigen(box, s) {
  box.innerHTML = syncEinrichtenKarte(s); beschriften(box);
  if (SYNC_SCHRITT !== SYNC_GEZEIGT && SYNC_SCHRITT !== null) ueberschriftFokus($("#sync-schritt-titel"));
  SYNC_GEZEIGT = SYNC_SCHRITT;
}
async function syncSchrittNach(n, aktion) {
  const vorher = SYNC_SCHRITT; if (SYNC_SCHRITT) SYNC_SCHRITT = n;
  const ok = await aktion();
  if (!ok) SYNC_SCHRITT = vorher;
  return ok;
}
async function syncOrdnerGewaehlt() {
  const s = await api("GET", "/abgleich").catch(() => null);
  if (!s?.ziel?.eingerichtet) { $("#sync-meldung").innerHTML = meldung("Erst einen Cloud-Ordner wählen."); return false; }
  await syncKarte(s); return true;
}
function syncWegSpeichern() {
  if (SYNC_WEG === "ordner") return $("#sync-ordner") ? syncOrdner() : syncOrdnerGewaehlt();
  return {server: syncServer, github: syncGithub, freigabe: syncFreigabeWeg}[SYNC_WEG]();
}
async function syncFreigabeWeg() {
  const s = await api("GET", "/abgleich").catch(() => null);
  if (s && !s.passwort) { await syncKarte(s); return true; }
  return syncFreigabe(true);
}
async function syncPasswortSchritt() {
  const pw = $("#sync-pw1").value;
  if ((await syncPasswort()) !== true) return false;
  SYNC_PW_FUEHRUNG = pw;
  return SYNC_WEG !== "freigabe" || syncFreigabe(true);
}
function syncWeiter() {
  if (SYNC_SCHRITT === 2) SYNC_DATEIEN_DA = false;                     // die Antwort auf das Speichern sagt neu, ob am Speicherort Dateien liegen
  return SYNC_SCHRITT === 2 ? syncSchrittNach(SYNC_PASSWORT_SCHRITT, syncWegSpeichern) : syncSchrittNach(SYNC_ERSTER_LAUF, syncPasswortSchritt);
}
function syncEinrichten() { SYNC_SCHRITT = 1; SYNC_DATEIEN_DA = false; syncKarte(); }
function syncWegWaehlen(weg) { SYNC_WEG = weg; SYNC_SCHRITT = 2; SYNC_DATEIEN_DA = false; syncKarte(); }
function syncZurueck() { SYNC_SCHRITT = SYNC_SCHRITT === SYNC_ERSTER_LAUF ? 2 : SYNC_SCHRITT - 1; syncKarte(); }
function syncAbbrechen() { SYNC_PW_FUEHRUNG = ""; SYNC_SCHRITT = null; syncKarte(); }
function syncFertig() { SYNC_PW_FUEHRUNG = ""; SYNC_SCHRITT = null; syncKarte(); }
function syncAlleWege() { SYNC_PW_FUEHRUNG = ""; SYNC_SCHRITT = null; SYNC_ALLE = true; syncKarte(); }
// ---- seiten/einstellungen.js ----
"use strict";
const EINST_TEILE = {arbeitszeit: [() => einstArbeitszeit(), "woche", "Regeln, Abschnitte, Feiertage"], person: [() => einstPerson(), "start", "Startwerte, Konten, Monatsnachweis"],
  aussehen: [() => einstAussehen(), "darstellung", "Design, Farbe, Zeitformat"], module: [() => einstModule(), "einstellungen", "Module, Profile, Werkseinstellungen"],
  geraete: [() => einstGeraete(), "sync", "Anmeldung, Geräte"], ueber: [() => einstUeber(), "hilfe", "Version, neue Version, Fehlerprotokoll"]};
const demoAngeboten = d => !!d && (d.aktiv || d.angebot);
async function seiteEinstellungen() {
  const unter = hashTeile()[1];
  if (!unter) return einstListe();
  if (!Object.hasOwn(EINST_TEILE, unter)) { history.replaceState(history.state, "", "#/einstellungen"); return einstListe(); }
  return EINST_TEILE[unter][0]();   // die Überschrift oben (#titel) trägt den Namen der Unterseite
}
function einstListe() {
  const zeile = ([k, name]) => `<a href="#/einstellungen/${k}">${sym(EINST_TEILE[k][1])}<b>${name}<small>${EINST_TEILE[k][2]}</small></b><span aria-hidden="true">›</span></a>`;
  return `<nav class="card liste einst-liste" aria-label="Einstellungen">${UNTERSEITEN.einstellungen.map(zeile).join("")}</nav>${demoAngeboten(DEMO) ? demoKarte() : ""}`;
}
function demoKarte() {
  return `<div class="card"><h2>Demo-Modus</h2>
    <p class="hinweis">${DEMO.aktiv ? "Die Demo ist an: Du siehst Beispieldaten in einer eigenen Datenbank. Eingaben landen nur dort." : "Zum Ausprobieren mit zufälligen Beispieltagen, passend zu deinen Regeln (Profil). Jede Demo sieht etwas anders aus. Deine echten Daten bleiben getrennt und unberührt. Die Regeln lassen sich in der Demo nicht ändern."}</p>
    <div class="knoepfe">${DEMO.aktiv ? `<button class="prim" ${kl("demoEnde")}>Demo beenden</button><button ${kl("demoStart")}>Beispieldaten neu laden</button>` : `<button class="prim" ${kl("demoStart")}>Demo starten</button>`}</div></div>`;
}
function einstBinden(tabelle) {
  const vorher = window.nachher;
  window.nachher = () => {
    if (vorher) vorher();
    Object.entries(tabelle).forEach(([id, [ereignis, f]]) => { const e = document.getElementById(id), g = ev => f(ev.currentTarget, ev); if (e) e["on" + ereignis] = ereignis === "click" ? gesperrt(g) : g; });   // ein zweiter Tipp während des Speicherns zählt nicht
  };
}
// ---- seiten/einstellungen_arbeitszeit.js ----
"use strict";
const ABSCHNITT_ART = {normal: "Normal (Vollzeit)", teilzeit: "Teilzeit", elternzeit: "Elternzeit (0 Std.)", elternteilzeit: "Elternteilzeit", altersteilzeit: "Altersteilzeit (Arbeitsphase)", altersteilzeit_frei: "Altersteilzeit (frei, 0 Std.)", pflegezeit: "Pflegezeit / Familienpflegezeit", sonderurlaub: "Unbezahlter Urlaub (0 Std.)", mutterschutz: "Mutterschutz (0 Std.)"};
const ABSCHNITT_OHNE_STUNDEN = ["elternzeit", "altersteilzeit_frei", "sonderurlaub", "mutterschutz"];
const NULL_STD = "0 Std.";
const ABSCHNITT_LOESCHEN = "Abschnitt löschen";   // abgesetzt unter der Reihe, nicht neben „Abbrechen“
function ohneStundenName(art) {
  const text = ABSCHNITT_ART[art === "normal" ? "teilzeit" : art];
  if (text.includes(NULL_STD)) return text;
  return text.endsWith(")") ? `${text.slice(0, -1)}, ${NULL_STD})` : `${text} (${NULL_STD})`;
}
const FEIERTAGE_STAND = "gesetzliche Feiertage der 16 Länder, geprüft am 16.11.2026 (zuletzt neu: Frauentag in Mecklenburg-Vorpommern seit 2023)";   // bei Änderungen in app/feiertage.py mitziehen
const WERKTAGE = ["Mo", "Di", "Mi", "Do", "Fr"];
const tageWahl = (id, tage) => `<div class="tage-wahl" id="${id}" role="group" aria-labelledby="${id}-name">${WERKTAGE.map(t => `<label><input type="checkbox" id="${id}-${t}" value="${t}" ${tage.split(",").includes(t) ? "checked" : ""}>${t}</label>`).join("")}</div>`;
const REGELN_FEHLER_FELD = [["Bundesland", "#r-bl"], ["Homeoffice", "#r-hm"], ["HO-Grenze", "#r-ho"], ["Arbeitstage", "#r-tage-Mo"], ["Urlaubstage", "#r-ut"],
  ["Zusatzurlaub (Tage", "#r-zt"], ["Zusatzurlaub", "#r-za"], ["Gleittage", "#r-gt"], ["Familientage", "#r-ft"], ["Faschingsdienstag", "#r-fa"], ["Wochenstunden", "#r-ws"],
  ["Erinnerung an Sicherung", "#r-zs"], ["Hinweis ab Plus", "#r-zg"], ["Hinweis ab Minus", "#r-zm"], ["Kappung der Gleitzeit: Stichtag", "#r-ks"], ["Kappung der Gleitzeit", "#r-kp"],
  ["Grenze (Stunden)", "#r-kg"], ["Erste Kappung", "#r-ka"], ["Pausenregel", "#r-pa0"], ["Regelarbeitszeit", "#r-rb"], ["Tagesgrenze", "#r-tm"], ["Gehen vergessen nach", "#r-gm"], ["Gültig ab", "#r-ab"], ["Datum", "#r-ab"], ["Stempeluhr", "#r-sm"]];
const KIND_KRANK_FEHLER_FELD = [["Kind krank (Tage", "#kk-max"], ["Kind krank", "#kk-dienst"]];
const DIENST_FEHLER_FELD = [["Frist", "#dv-frist"], ["Rest nach", "#dv-ansparen"], ["Dienstverhältnis", "#dv-wahl"]];
const FEIERTAG_FEHLER_FELD = [["Bitte ein Datum", "#ft-datum"], ["Am ", "#ft-datum"], ["Eigene Feiertage: Name", "#ft-name"], ["Eigene Feiertage", "#ft-datum"]];
const hoText = w => !w.ho_modus || w.ho_modus === "grenze" ? `${w.ho_grenze} % HO` : HO_MODI[w.ho_modus];
function hoRegel(modus, grenze) {
  if (modus === "grenze" && grenze === "") return {ho_modus: modus, ho_grenze: grenze};   // leer ist keine 0: der Dienst nennt das Feld, das Homeoffice bleibt an
  if (modus === "grenze" && grenze <= 0) modus = "kein";
  else if (modus === "grenze" && grenze >= 100) modus = "ohne";
  return {ho_modus: modus, ho_grenze: Math.min(100, Math.max(1, Math.round(grenze) || KONFIG.ho_grenze))};
}
function hoModusWahl(v) { $("#r-ho-feld").style.display = v === "grenze" ? "" : "none"; }
function regelnTeile(w) {
  return [["bl", BUNDESLAENDER[w.bundesland]], ["zeit", `${komma(w.wochenstunden)} Std. ${w.arbeitstage.replace(/,/g, "/")}`], ["ho", hoText(w)], ["ut", `${w.urlaub_tage ?? 30} Urlaubstage`],
    ["gt", anzahl(w.gleittage_max, "Gleittag", "Gleittage")], ["ft", `Familientage höchstens ${w.familientage_max} (nur wenn eingeschaltet)`], ["kp", `Kappung ${kappungKurz(w)}`],
    ["za", zusatzText(w)], ["ek", w.elternzeit_kuerzen ? "Urlaub bei Elternzeit gekürzt" : ""], ["ha", `24.12. ${w.heiligabend_frei ? "frei" : "Arbeitstag"}`],
    ["sy", `31.12. ${w.silvester_frei ? "frei" : "Arbeitstag"}`], ["mh", w.himmelfahrt_frei ? "15.8. Feiertag" : ""], ["fa", `Fasching ${w.fasching_std === null ? "normal" : komma(w.fasching_std) + " Std."}`],
    ["pa", pausenText(w.pausen || [])], ["kz", kappzeitKurz(w)]].filter(([, t]) => t);
}
const regelnWerte = w => regelnTeile(w).map(([, t]) => t).join(" · ");
const NUR_ANDERE = "Nur andere Einstellungen geändert";
function regelnAenderung(w, davor) {
  const alt = Object.fromEntries(regelnTeile(davor));
  return regelnTeile(w).filter(([k, t]) => alt[k] !== t).map(([, t]) => t).join(" · ") || NUR_ANDERE;
}
const zusatzText = w => !w.zusatzurlaub_art || w.zusatzurlaub_art === "keiner" ? "" : `Zusatzurlaub: ${w.zusatzurlaub_art === "eigen" ? anzahl(w.zusatzurlaub_tage, "Tag", "Tage") : ZUSATZURLAUB_ARTEN[w.zusatzurlaub_art]}`;
const zusatzFelder = k => `<div${md("urlaub")}><div class="reihe zusatzurlaub"><div><label for="r-za">Zusatzurlaub</label><select id="r-za">${Object.entries(ZUSATZURLAUB_ARTEN).map(([w, n]) => `<option value="${w}"${w === (k.zusatzurlaub_art || "keiner") ? " selected" : ""}>${n}</option>`).join("")}</select></div>
      <div><label for="r-zt">Eigener Wert (Tage pro Jahr)</label>${stepper("r-zt", k.zusatzurlaub_tage ?? 0, 1, 0, "Zusatzurlaub, eigener Wert (Tage pro Jahr)")}</div></div>
      <p class="hinweis">Kommt zum Urlaub dazu. Schwerbehinderung: 5 Tage bei 5 Arbeitstagen pro Woche, sonst anteilig; beginnt sie im Jahr, 1/12 je vollem Monat, jeder Bruchteil zu deinen Gunsten aufgerundet. Der eigene Wert gilt nur bei „Eigener Wert“ (0 bis 30 Tage). Beginnt oder endet sie im Laufe des Jahres, speichere die Regel mit „Ab diesem Datum“.</p></div>
    <div class="zeile"${md("urlaub")}><span>${EZ_KUERZEN}<br><small>${EZ_KUERZEN_TEXT}</small></span><input type="checkbox" id="r-ek" aria-label="${EZ_KUERZEN}"${k.elternzeit_kuerzen ? " checked" : ""}></div>`;
const EZ_KUERZEN = "Urlaub bei Elternzeit kürzen (§ 17 BEEG)";
const EZ_KUERZEN_TEXT = "1/12 weniger Urlaub je vollem Kalendermonat Elternzeit (Abschnitt mit 0 Std.), zu deinen Gunsten auf ganze Tage aufgerundet. Elternteilzeit kürzt nicht.";
const pausenZeilen = stufen => [...stufen, null].slice(0, 4).map((st, i) => `<input id="r-pa${i}" data-zeit="stunden" inputmode="numeric" placeholder="${i ? "09:00" : "06:00"}" value="${st ? hhmm(st[0]) : ""}" aria-label="Stufe ${i + 1}: Kommen bis Gehen länger als (hh:mm)"><input id="r-pp${i}" data-zeit="dauer" inputmode="numeric" placeholder="${i ? "00:45" : "00:30"}" value="${st ? hhmm(st[1]) : ""}" aria-label="Stufe ${i + 1}: Pause insgesamt (hh:mm)">`).join("");
const regelnGruppe = (name, kurz, inhalt, attr = "") => `<details class="einst-gruppe"${attr}><summary><span>${name}</span><small>${esc(kurz)}</small></summary>${inhalt}</details>`;
function tageKurz(tage) {
  const l = tage.split(",").filter(Boolean), i = WERKTAGE.indexOf(l[0]);
  return l.length > 2 && l.every((t, n) => WERKTAGE[i + n] === t) ? `${l[0]}–${l[l.length - 1]}` : l.join("/");
}
function kappzeitKurz(k) {
  const [beginn, ende] = k.regelzeit || REGELZEIT_VORGABE;
  return [k.regelzeit_an !== false ? `${hhmm(beginn)}–${hhmm(ende)}` : "", k.tagesgrenze_an !== false ? `höchstens ${hhmm(k.tagesgrenze_min || TAGESGRENZE_VORGABE)} Std.` : ""].filter(Boolean).join(" · ");
}
function arbeitszeitGruppe(k) {
  return regelnGruppe("Arbeitszeit", `${komma(k.wochenstunden)} Std. ${tageKurz(k.arbeitstage)} · ${BUNDESLAENDER[k.bundesland]}`, `
    <label for="r-bl">Bundesland (Feiertage)</label><select id="r-bl">${Object.entries(BUNDESLAENDER).map(([c, n]) => `<option value="${c}"${c === k.bundesland ? " selected" : ""}>${n}</option>`).join("")}</select><p class="hinweis">Die Feiertage werden berechnet (die beweglichen aus dem Osterdatum) und nicht aus einer Liste gelesen. Sie sind deshalb für jedes Jahr vorhanden, ohne Enddatum. Stand der Regeln: ${FEIERTAGE_STAND}. Führt ein Land einen Feiertag neu ein oder schafft einen ab, braucht es eine neue Version der App.</p>
    <div class="zeile"><span>24.12. (Heiligabend) ist frei</span><input type="checkbox" id="r-ha" aria-label="24.12. (Heiligabend) ist frei"${k.heiligabend_frei ? " checked" : ""}></div>
    <div class="zeile"><span>31.12. (Silvester) ist frei</span><input type="checkbox" id="r-sy" aria-label="31.12. (Silvester) ist frei"${k.silvester_frei ? " checked" : ""}></div>
    <div class="zeile"><span>15.8. (Mariä Himmelfahrt) ist Feiertag<br><small>nur Bayern: in Gemeinden mit überwiegend katholischer Bevölkerung</small></span><input type="checkbox" id="r-mh" aria-label="15.8. (Mariä Himmelfahrt) ist Feiertag"${k.himmelfahrt_frei ? " checked" : ""}></div>
    <p class="hinweis">Arbeitszeit-Vorlage: trägt nur Stunden und Tage ein, das Dienstverhältnis bleibt. Gespeichert wird erst mit den Knöpfen.</p>${vorlagenKnoepfe("regelnVorlage")}
    <label for="r-ws">Standard-Wochenstunden</label>${stepper("r-ws", String(k.wochenstunden), 0.5, 1)}
    <label id="r-tage-name">Standard-Arbeitstage</label>${tageWahl("r-tage", k.arbeitstage)}
    <label for="r-fa">Faschingsdienstag: Soll höchstens (Stunden, leer = normaler Tag)</label><input id="r-fa" inputmode="decimal" value="${k.fasching_std === null ? "" : komma(k.fasching_std)}">`);
}
function homeofficeGruppe(k) {
  return regelnGruppe("Homeoffice", hoText(k), `
    <label for="r-hm">Homeoffice</label><select id="r-hm" data-wechsel="hoModusWahl">${Object.entries(HO_MODI).map(([c, n]) => `<option value="${c}"${c === hoModus() ? " selected" : ""}>${n}</option>`).join("")}</select>
    <div id="r-ho-feld"${mitGrenze() ? "" : ' data-stil="display:none"'}><label for="r-ho">HO-Grenze (% der Gesamtzeit)</label>${stepper("r-ho", k.ho_grenze, 1, 0)}<p class="hinweis">Ohne Grenze oder ohne Homeoffice wählst du oben bei „Homeoffice“ den Modus. 100 % stellt auch auf „ohne Grenze“, 0 % auf „kein Homeoffice“.</p></div>`);
}
function urlaubGruppe(k) {
  return regelnGruppe("Urlaub und Gleittage", `${k.urlaub_tage ?? 30} Urlaubstage · ${anzahl(k.gleittage_max, "Gleittag", "Gleittage")}`, `
    <label for="r-ut">Urlaubstage pro Jahr <small>(für Jahre ohne eigenen Wert unter „${weg("urlaub")} → Erweitert“)</small></label>${stepper("r-ut", k.urlaub_tage ?? 30, 1, 0)}
    ${zusatzFelder(k)}
    <div class="reihe"><div${md("gleittage")}><label for="r-gt">Gleittage pro Jahr (höchstens)</label>${stepper("r-gt", k.gleittage_max, 1, 0)}</div><div${md("familientage")}><label for="r-ft">Familientage pro Jahr (höchstens, falls eingeschaltet)</label>${stepper("r-ft", k.familientage_max, 1, 0)}</div></div>`);
}
function pauseGruppe(k) {
  return regelnGruppe("Pause und Kappzeit", kappzeitKurz(k) || pausenText(k.pausen || []), `
    <label id="r-pausen-name" for="r-pa0">Pausenregel <small>(je Stufe hh:mm; leere Zeile zählt nicht)</small></label>
    <div class="pausen-stufen" id="r-pausen" role="group" aria-labelledby="r-pausen-name"><small>Kommen bis Gehen länger als</small><small>Pause insgesamt</small>${pausenZeilen(k.pausen || [])}</div>
    <p class="hinweis">Lücken zwischen Einträgen und Pausen von Hand zählen an, nur der Rest geht vom letzten Eintrag ab.</p>
    ${kappzeitTeil(k)}
    <div class="zeile"${md("stempel")}><span>Stempeluhr über Mitternacht erlauben<br><small>Aus: Ende spätestens 23:59 am Starttag</small></span><input type="checkbox" data-wechsel="mitternachtKappHinweis" id="r-sm" aria-label="Stempeluhr über Mitternacht erlauben"${k.stempel_mitternacht ? " checked" : ""}></div>
    <p class="hinweis"${md("stempel")}>Läuft die Uhr ohne Haken über 0 Uhr, trägst du beim nächsten Gehen das Ende von Hand ein<span data-modul="gehen_vergessen"> (beim nächsten Öffnen fragt die App „Gehen vergessen?“)</span>; gebucht wird nichts von selbst. Mit Haken zählt Gehen nach Mitternacht für den Tag des Kommens.</p>
    <div${md("stempel")}><p class="hinweis" id="r-sm-kapp" role="status"${k.stempel_mitternacht && k.regelzeit_an !== false ? "" : " hidden"}>${mitternachtKappText(hhmm((k.regelzeit || REGELZEIT_VORGABE)[1]))}</p></div>`);
}
function hinweiseGruppe(k) {
  return regelnGruppe("Hinweise", `Sicherung nach ${zutunSicherungTage(k)} Tagen`, `
    <label for="r-zs">Erinnerung an Sicherung nach … Tagen</label>${stepper("r-zs", zutunSicherungTage(k), 1, 1)}
    <p class="hinweis">Gelb nach so vielen Tagen ohne Sicherung, rot nach der dreifachen Zeit, mindestens nach 180 Tagen.</p>
    <div class="reihe"><div><label for="r-zg">Hinweis ab Plus (Stunden)</label>${stepper("r-zg", zutunSaldoGrenze(k), 1, 0)}</div><div><label for="r-zm">Hinweis ab Minus (Stunden)</label>${stepper("r-zm", zutunSaldoMinus(k), 1, 0)}</div></div>
    <p class="hinweis">Gleitzeit-Konto: Ab diesen Stunden im Plus oder im Minus steht ein Hinweis unter „Zu tun“. 0 = kein Hinweis.</p>`, md("zutun"));
}
const UNGESPEICHERT = "Ungespeicherte Änderungen";
const gueltigkeitZeile = (x, i, v) => `<div class="zeile"><span>${x.ab === "0001-01-01" ? "Von Anfang an" : "Ab " + de(x.ab)}<br><small>${i ? regelnAenderung(x.werte, v[i - 1].werte) : regelnWerte(x.werte)}</small></span>${x.ab === "0001-01-01" ? "" : `<button class="gef" ${kl("regelnVersionWeg", String(x.ab))} aria-label="Version löschen">✕</button>`}</div>`;
function regelnKarte(kf, u, kj) {
  const k = KONFIG, v = kf.versionen;
  window.konfigStandard = kf.standard;
  const heuteIso = datumZuIso(wanduhr());
  regelnTag = heuteIso;
  return `<div class="card" id="regeln-karte"><h2>Regeln</h2>
    ${arbeitszeitGruppe(k)}${homeofficeGruppe(k)}${urlaubGruppe(k)}${regelnGruppe("Kappung der Gleitzeit", kappungKurz(k), kappungTeil(k), md("gleitzeit"))}${pauseGruppe(k)}${hinweiseGruppe(k)}
    <label id="r-modus-name">Wann soll die Änderung gelten?</label>
    <div class="modus" role="radiogroup" aria-labelledby="r-modus-name">
      <label><input type="radio" name="r-modus" id="r-modus-heute" value="ab_heute" checked> Ab heute (bisherige Tage bleiben unverändert)</label>
      <label><input type="radio" name="r-modus" value="ab_datum"> Ab diesem Datum: <input type="date" id="r-ab" value="${heuteIso}" aria-label="Datum, ab dem die Änderung gilt"></label>
      <label><input type="radio" name="r-modus" value="rueckwirkend"> Rückwirkend für alle Zeiträume (ersetzt auch frühere Regeln)</label>
    </div>
    <p class="hinweis">„Ab heute“ ändert heute und künftige Tage. Vergangene Tage, ihr Gleitzeit-Stand und ihre Auswertungen bleiben, wie sie sind. Bei „Rückwirkend“ oder einem Datum in der Vergangenheit ändern sich Soll und Feiertage auch für vergangene Tage; vor dem Speichern zeigt die App, wie viele Tage und wie viel Gleitzeit das betrifft. Trage danach den Gleitzeit-Stand unter „Person und Startwerte“ neu ein. Die HO-Grenze und die Höchstzahlen gelten für das Jahr, in dem du sie änderst, und für die folgenden.</p>
    <div id="r-fehler"></div>
    <div class="knoepfe"><button type="button" ${kl("regelnStandard")}>Voreinstellung laden</button></div>
    <div class="regeln-leiste" hidden><span role="status">${UNGESPEICHERT}</span><button class="prim" ${kl("regelnSpeichern")}>Regeln speichern</button></div></div>
    <div class="card" id="dienst-karte"><h2>Dienstverhältnis</h2>
    <label for="dv-wahl">Dienstverhältnis (Frist für den Resturlaub, Kappung der Gleitzeit)</label><select id="dv-wahl" data-wechsel="dienstEigenWahl">${Object.entries(DIENSTVERHAELTNISSE).map(([w, n]) => `<option value="${w}"${w === u.dienstverhaeltnis ? " selected" : ""}>${n}</option>`).join("")}</select>
    <div id="dv-eigen"${u.dienstverhaeltnis === "eigen" ? "" : ' data-stil="display:none"'}><label for="dv-frist">Frist für den Resturlaub (TT.MM. im Folgejahr)</label><input id="dv-frist" inputmode="decimal" placeholder="31.03." value="${kappungTag(u.resturlaub_frist)}">
      <div class="zeile"${md("angespart")}><span>Rest nach der Frist ansparen<br><small>wie Beamte Bayern, sonst verfällt er</small></span><input type="checkbox" id="dv-ansparen" aria-label="Rest nach der Frist ansparen"${u.resturlaub_ansparen ? " checked" : ""}></div></div>
    <p class="hinweis">Beamte Bayern: Resturlaub bis 30.06., der Rest wird angespart. Angestellte und andere: bis 31.03. Eigene Frist (zum Beispiel Beamte im Bund oder in anderen Ländern): Tag selbst wählen, danach verfällt der Rest oder wird angespart. Gilt ab 1.1. des Jahres.</p><div id="dv-fehler"></div>
    <div class="knoepfe"><button type="button" class="prim" id="dv-speichern">Dienstverhältnis ab ${jahr} speichern</button></div></div>
    <div class="card"${md("kind_krank")}><h2>Kind krank</h2>
      <div class="reihe kind-krank"><div><label for="kk-dienst">Vorgabe</label><select id="kk-dienst">${Object.entries(KIND_KRANK_DIENSTE).map(([w, n]) => `<option value="${w}"${w === u.kind_krank_dienst ? " selected" : ""}>${n}</option>`).join("")}</select></div>
        <div><label for="kk-max">Eigener Wert (Tage pro Jahr)</label>${stepper("kk-max", u.kind_krank_max, 1, 0, "Kind krank, eigener Wert (Tage pro Jahr)")}</div></div>
      <p class="hinweis" id="kk-gilt">${kindKrankText(u)}</p><div id="kk-fehler"></div>
      <div class="knoepfe"><button type="button" class="prim" id="kk-speichern">Kind krank ab ${jahr} speichern</button></div></div>
    ${uebernahmeKarte(kj)}
    <div class="card"><h2>Gültigkeit der Regeln</h2>${v.map(gueltigkeitZeile).join("")}<p class="hinweis">Jede Zeile gilt ab ihrem Datum bis zur nächsten. Löschst du eine Zeile, gilt wieder die vorherige Regel.</p></div>`;
}
function kappzeitTeil(k) {
  const [beginn, ende] = k.regelzeit || REGELZEIT_VORGABE;
  return `<h3 class="unter" id="kappzeit-regeln">Regelarbeitszeit und Tagesgrenze</h3>
    <div class="zeile"><span>Regelarbeitszeit<br><small>Zeit davor und danach verfällt als Kappzeit, auch mit Freigabe</small></span><input type="checkbox" id="r-rz" aria-label="Regelarbeitszeit" data-wechsel="mitternachtKappHinweis"${k.regelzeit_an !== false ? " checked" : ""}></div>
    <div class="reihe"><div><label for="r-rb">Beginn</label><input id="r-rb" data-zeit="uhr" inputmode="numeric" placeholder="06:00" value="${hhmm(beginn)}"></div><div><label for="r-re">Ende (einschließlich)</label><input id="r-re" data-zeit="uhr" inputmode="numeric" placeholder="20:00" value="${hhmm(ende)}" data-wechsel="mitternachtKappHinweis"></div></div>
    <div${md("stempel")}><div data-modul="gehen_vergessen"><div class="zeile"><span>${GEHEN_HINWEIS_NAME}<br><small>Läuft die Stempeluhr nach dem Ende, fragt die App „Gehen vergessen?“</small></span><input type="checkbox" id="r-gh" aria-label="${GEHEN_HINWEIS_NAME}" data-wechsel="alarmRechtZeigen"${k.gehen_hinweis_regelzeit !== false ? " checked" : ""}></div>
    <label for="r-gm">Gehen vergessen nach (Stunden)</label><input id="r-gm" data-zeit="stunden" inputmode="numeric" placeholder="09:55" value="${esc(hhmm(k.gehen_hinweis_min || GEHEN_HINWEIS_VORGABE))}">
      <p class="hinweis">So lange darf die Stempeluhr laufen, bevor die App „Gehen vergessen?“ fragt (ab Werk 09:55). Liegt die Dauer unter 10:00, fragt sie nach 10:00 ein letztes Mal. Nach „Später“ fragt sie für diese Uhr nicht mehr; unter „Zu tun“ steht der Hinweis ab dieser Dauer, spätestens ab Mitternacht. Seit einem früheren Tag fragt sie immer. Ganz abschalten: Modul „Gehen vergessen?“.</p><div id="alarm-recht-zeile"${k.gehen_hinweis_regelzeit !== false ? "" : " hidden"}>${alarmRechtHinweis()}</div></div></div>
    <div class="zeile"><span>Tagesgrenze<br><small>Arbeitszeit netto darüber verfällt ohne Freigabe am Tag</small></span><input type="checkbox" id="r-tg" aria-label="Tagesgrenze"${k.tagesgrenze_an !== false ? " checked" : ""}></div>
    <label for="r-tm">Tagesgrenze (Stunden netto)</label><input id="r-tm" data-zeit="stunden" inputmode="numeric" placeholder="10:00" value="${hhmm(k.tagesgrenze_min || TAGESGRENZE_VORGABE)}">`;
}
function alarmRechtZeigen(an) { $("#alarm-recht-zeile").hidden = !an; }
const GEHEN_HINWEIS_VORGABE = 9 * 60 + 55;   // wie konfig.STANDARD[GEHEN_HINWEIS_MIN]
const GEHEN_HINWEIS_NAME = "Nach der Regelarbeitszeit an Gehen erinnern";   // wie konfig.EINSTELLUNG_NAMEN
const mitternachtKappText = ende => `Mit Regelarbeitszeit verfällt Zeit nach ${ende} Uhr als Kappzeit, auch über Mitternacht. Regelarbeitszeit anpassen oder abschalten.`;
function mitternachtKappHinweis() {
  const h = $("#r-sm-kapp");
  if (!h) return;
  h.hidden = !($("#r-sm").checked && $("#r-rz").checked);
  h.textContent = mitternachtKappText($("#r-re").value);
}
const kappzeitWerte = () => ({regelzeit_an: $("#r-rz").checked, regelzeit: [zeitNorm($("#r-rb").value), zeitNorm($("#r-re").value)],
  tagesgrenze_an: $("#r-tg").checked, tagesgrenze_min: minuten(stundenNorm($("#r-tm").value)), gehen_hinweis_regelzeit: $("#r-gh").checked,
  gehen_hinweis_min: minuten(stundenNorm($("#r-gm").value))});
function kappzeitFelder(s) {
  $("#r-rz").checked = s.regelzeit_an !== false; $("#r-rb").value = hhmm(s.regelzeit[0]); $("#r-re").value = hhmm(s.regelzeit[1]);
  $("#r-tg").checked = s.tagesgrenze_an !== false; $("#r-tm").value = hhmm(s.tagesgrenze_min); $("#r-gh").checked = s.gehen_hinweis_regelzeit !== false;
  $("#r-gm").value = hhmm(s.gehen_hinweis_min || GEHEN_HINWEIS_VORGABE);
}
function regelnFormWerte() {
  const fa = $("#r-fa").value.trim();
  return {bundesland: $("#r-bl").value, heiligabend_frei: $("#r-ha").checked, silvester_frei: $("#r-sy").checked, himmelfahrt_frei: $("#r-mh").checked, urlaub_tage: zahlFeld("#r-ut"), zusatzurlaub_art: $("#r-za").value, zusatzurlaub_tage: zahlFeld("#r-zt"), elternzeit_kuerzen: $("#r-ek").checked,
    wochenstunden: $("#r-ws").value, arbeitstage: [...document.querySelectorAll("#r-tage input:checked")].map(e => e.value).join(","),
    fasching_std: fa === "" ? null : fa, ...hoRegel($("#r-hm").value, zahlFeld("#r-ho")), gleittage_max: zahlFeld("#r-gt"), familientage_max: zahlFeld("#r-ft"),
    ...kappungWerte(), ...kappzeitWerte(), zutun_sicherung_tage: zahlFeld("#r-zs"), zutun_saldo_grenze: zahlFeld("#r-zg"), zutun_saldo_minus: zahlFeld("#r-zm"), stempel_mitternacht: $("#r-sm").checked,
    pausen: [0, 1, 2, 3].filter(i => $(`#r-pa${i}`)).map(i => [stundenNorm($(`#r-pa${i}`).value), dauerNorm($(`#r-pp${i}`).value)]).filter(([a, b]) => a || b)};
}
const regelnRueckwirkend = (modus, ab) => modus === "rueckwirkend" || (modus === "ab_datum" && ab < datumZuIso(wanduhr()));
function regelnFolgeText(koerper, v) {
  const ab = koerper.modus === "rueckwirkend" ? "rückwirkend für alle Zeiträume" : `ab ${de(koerper.ab)}`;
  const konto = v.gleitzeit_min ? `ändert sich um ${v.gleitzeit} Stunden` : "bleibt, wie es ist";
  return `Regeln ${ab} ändern?\n\nDie Gleitzeit ändert sich an ${anzahl(v.tage, "Tag", "Tagen")} bis heute. Das Gleitzeit-Konto ${konto}.\nGespeicherte Zeiten bleiben, wie sie sind.`;
}
async function regelnFolgeFragen(koerper) {
  const v = await api("POST", "/konfig/vorschau", koerper);
  return frage(regelnFolgeText(koerper, v), "Regeln rückwirkend speichern");
}
let regelnTag = "";
const REGELN_NEUER_TAG = "Neuer Tag seit dem Öffnen\n\nHeute können andere Regeln gelten als beim Öffnen. „Ab heute“ ersetzt sie durch die Werte hier. Deine Eingaben bleiben stehen, wenn du abbrichst.";
async function regelnSpeichern() {
  const modus = document.querySelector("input[name=r-modus]:checked").value;
  try {
    if (modus === "ab_heute" && regelnTag && regelnTag !== datumZuIso(wanduhr()) && !(await frage(REGELN_NEUER_TAG, "Trotzdem speichern"))) return;
    const koerper = {modus, ab: modus === "ab_datum" ? $("#r-ab").value : "", werte: regelnFormWerte()};
    if (regelnRueckwirkend(modus, koerper.ab) && !(await regelnFolgeFragen(koerper))) return;
    const r = await api("PUT", "/konfig", koerper);
    KONFIG = r.werte; toast("Regeln gespeichert."); zeigen();
  } catch (e) { formFehler($("#r-fehler"), e.message, {felder: REGELN_FEHLER_FELD}); }
}
function regelnGeaendert() {
  const leiste = $("#regeln-karte .regeln-leiste");
  if (leiste) leiste.hidden = false;
}
async function regelnStandard() {
  let s;
  try { s = window.konfigStandard ?? (await api("GET", "/konfig")).standard; } catch (e) { formFehler($("#r-fehler"), e.message); return; }
  $("#r-bl").value = s.bundesland; $("#r-ha").checked = s.heiligabend_frei; $("#r-sy").checked = s.silvester_frei; $("#r-mh").checked = s.himmelfahrt_frei; $("#r-ut").value = s.urlaub_tage; $("#r-za").value = s.zusatzurlaub_art; $("#r-zt").value = s.zusatzurlaub_tage; $("#r-ek").checked = s.elternzeit_kuerzen; $("#r-ws").value = s.wochenstunden;
  document.querySelectorAll("#r-tage input").forEach(e => { e.checked = s.arbeitstage.split(",").includes(e.value); });
  $("#r-fa").value = s.fasching_std === null ? "" : komma(s.fasching_std); $("#r-ho").value = s.ho_grenze; $("#r-hm").value = s.ho_modus; hoModusWahl(s.ho_modus); $("#r-gt").value = s.gleittage_max; $("#r-ft").value = s.familientage_max;
  kappungFelder(s); kappzeitFelder(s); $("#r-zs").value = zutunSicherungTage(s); $("#r-zg").value = zutunSaldoGrenze(s); $("#r-zm").value = zutunSaldoMinus(s); $("#r-sm").checked = s.stempel_mitternacht; mitternachtKappHinweis();
  $("#r-pausen").innerHTML = `<small>Kommen bis Gehen länger als</small><small>Pause insgesamt</small>${pausenZeilen(s.pausen)}`;
  regelnGeaendert(); toast("Voreinstellung eingetragen, noch nicht gespeichert.");
}
function regelnVorlage(name) {
  const v = VORLAGEN[name];
  $("#r-ws").value = v.wochenstunden;
  document.querySelectorAll("#r-tage input").forEach(e => { e.checked = v.arbeitstage.split(",").includes(e.value); });
  regelnGeaendert(); toast(`Vorlage „${name}“ eingetragen, noch nicht gespeichert.`);
}
async function regelnVersionWeg(ab) {
  if (!(await frage(`Regeln ab ${de(ab)} löschen?`, "Regeln löschen", true))) return;
  try { KONFIG = (await api("DELETE", `/konfig/${ab}`)).werte; zeigen(); } catch (e) { toastFehler(e.message); }
}
const KIND_KRANK_EIGEN = "eigen";                                // wie konfig.KIND_KRANK_EIGEN: dann gilt die eigene Zahl
const kindKrankText = (u, tage = u.kind_krank_max, offen = false) => `Gilt ${u.jahr}: ${anzahl(tage, "Tag", "Tage")} „Kind krank“${offen ? " (noch nicht gespeichert)" : ""}. Die Vorgabe folgt dem Gesetz des Jahres; beim eigenen Wert gilt die Zahl daneben.`;
function kindKrankSatz() {
  const u = feiertagDaten.u, dienst = $("#kk-dienst").value, eingabe = zahlFeld("#kk-max"), tage = eingabe === "" ? u.kind_krank_max : eingabe;   // leeres Feld: Satz bleibt beim Gespeicherten
  $("#kk-gilt").textContent = kindKrankText(u, tage, dienst !== u.kind_krank_dienst || tage !== u.kind_krank_max);
}
function kindKrankWahl() {
  const dienst = $("#kk-dienst").value;
  if (dienst !== KIND_KRANK_EIGEN) $("#kk-max").value = feiertagDaten.u.kind_krank_vorgaben[dienst];
  kindKrankSatz();
}
function kindKrankZahl() { $("#kk-dienst").value = KIND_KRANK_EIGEN; kindKrankSatz(); }
async function kindKrankSpeichern() {
  try {
    KONFIG = (await api("PUT", "/konfig", {modus: "ab_datum_folgend", ab: `${jahr}-01-01`, werte: {kind_krank_dienst: $("#kk-dienst").value, kind_krank_max: zahlFeld("#kk-max")}})).werte;
    toast(`Kind krank ab ${jahr} gespeichert.`); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#kk-fehler"), e.message, {felder: KIND_KRANK_FEHLER_FELD}); }
}
function dienstEigenWahl(v) { $("#dv-eigen").style.display = v === "eigen" ? "" : "none"; }
function dienstWerte() {
  const d = $("#dv-wahl").value;
  return d === "eigen" ? {dienstverhaeltnis: d, resturlaub_frist: kappungStichtag($("#dv-frist").value), resturlaub_ansparen: $("#dv-ansparen").checked} : {dienstverhaeltnis: d};
}
async function dienstverhaeltnisSpeichern() {
  try {
    KONFIG = (await api("PUT", "/konfig", {modus: "ab_datum_folgend", ab: `${jahr}-01-01`, werte: dienstWerte()})).werte;
    toast(`Dienstverhältnis ab ${jahr} gespeichert.`); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#dv-fehler"), e.message, {felder: DIENST_FEHLER_FELD}); }
}

const KAPPUNG_MODI = {dienst: "Dienstverhältnis", an: "An", aus: "Aus"};
function kappungStichtag(t) { const m = /^(\d{1,2})\.(\d{1,2})\.?$/.exec(t.trim()); return m ? `${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}` : ""; }
const kappungKurz = w => w.gleitzeit_kappung === "aus" ? "aus" : `${w.gleitzeit_kappung === "an" ? "an" : "nach Dienstverhältnis"} (${kappungTag(w.kappung_stichtag)}, ${zeitText(w.kappung_grenze_min)} Std.)`;
const kappungSatz = kj => kj.an ? `Am ${de(kj.stichtag)} verfällt das Plus über ${zeitText(kj.grenze_min)} Std. plus Übernahme; ein Minus bleibt.` : `In ${kj.jahr} wird nicht gekappt.`;
function kappungTeil(k) {
  return `<div id="kappung">
      <label for="r-kp">Kappung der Gleitzeit</label><select id="r-kp">${Object.entries(KAPPUNG_MODI).map(([w, n]) => `<option value="${w}"${w === k.gleitzeit_kappung ? " selected" : ""}>${n}</option>`).join("")}</select>
      <div class="reihe"><div><label for="r-ks">Stichtag (TT.MM.)</label><input id="r-ks" inputmode="decimal" placeholder="30.09." value="${kappungTag(k.kappung_stichtag)}"></div>
        <div><label for="r-kg">Grenze (Stunden)</label>${stepper("r-kg", Math.round(k.kappung_grenze_min / 60), 1, 0, "Kappung der Gleitzeit, Grenze (Stunden)")}</div></div>
      <label for="r-ka">Erste Kappung im Jahr</label>${stepper("r-ka", k.kappung_ab_jahr, 1, 1970)}
      <p class="hinweis">Mit Ablauf des Stichtags verfällt das Plus über der Grenze, ein Minus nie. Das Freizeitkonto bleibt. „Dienstverhältnis“ heißt: an bei „Beamte Bayern“ (Kachel Dienstverhältnis), sonst aus. Ab Werk zum ersten Mal 2027, nicht rückwirkend.</p></div>`;
}
function uebernahmeKarte(kj) {
  return `<div class="card"${md("gleitzeit")} id="uebernahme-karte"><h2>Übernahme der Gleitzeit ${jahr}</h2>
      <label for="kp-ue">Genehmigte Übernahme (Stunden)</label><input id="kp-ue" inputmode="decimal" placeholder="0:00" value="${kj.uebernahme_min ? esc(kj.uebernahme) : ""}">
      <p class="hinweis" id="kp-gilt">${kappungSatz(kj)} Die Übernahme bleibt zusätzlich erhalten, höchstens bis zu deinem Plus.</p><div id="kp-fehler"></div>
      <div class="knoepfe"><button type="button" class="prim" id="kp-speichern">Übernahme ${jahr} speichern</button></div></div>`;
}
const stundenInMinuten = h => typeof h === "number" ? Math.round(h * 60) : h;
const kappungWerte = () => ({gleitzeit_kappung: $("#r-kp").value, kappung_stichtag: kappungStichtag($("#r-ks").value), kappung_grenze_min: stundenInMinuten(zahlFeld("#r-kg")), kappung_ab_jahr: zahlFeld("#r-ka")});
function kappungFelder(s) { $("#r-kp").value = s.gleitzeit_kappung; $("#r-ks").value = kappungTag(s.kappung_stichtag); $("#r-kg").value = Math.round(s.kappung_grenze_min / 60); $("#r-ka").value = s.kappung_ab_jahr; }
async function kappungSpeichern() {
  try {
    await api("PUT", `/kappung/${jahr}`, {uebernahme: $("#kp-ue").value.trim() || "0"});
    toast(`Übernahme ${jahr} gespeichert.`); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#kp-fehler"), e.message, {feld: $("#kp-ue")}); }
}

const TEILZEIT_ARTEN = ["teilzeit", "elternteilzeit", "altersteilzeit", "pflegezeit"];
const WEG1_HINWEIS = "verteilt auf die Arbeitstage der Regeln";   // Weg 1: nur Wochenstunden, keine eigenen Arbeitstage
const tagDanach = iso => { const d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };
const neuerAbschnittAb = a => a.length ? tagDanach(a.map(x => x.bis).sort().pop()) : `${jahr}-01-01`;
const jeTagText = x => Object.entries(x.stunden_je_tag || {}).map(([t, m]) => `${t} ${hhmm(m)}`).join(" · ");
function abschnitteKarte(a) {
  const zeile = x => `<button type="button" class="zeile abschnitt-zeile" ${kl("abschnittBearbeiten", x.id)}><span>${de(x.von)} – ${de(x.bis)}<br>
    <small>${[x.wochenstunden ? ABSCHNITT_ART[x.art] : ohneStundenName(x.art), `Sollzeit pro Woche: ${x.wochensoll} Std.`, x.weg === 1 ? WEG1_HINWEIS : esc(jeTagText(x) || x.arbeitstage)].filter(Boolean).join(" · ")}</small></span><span aria-hidden="true">›</span></button>`;
  const liste = [...a].sort((a, b) => a.von.localeCompare(b.von)).map(zeile).join("") || leerHtml("Keine Abschnitte.");
  return `<div class="card"><h2>Arbeitszeit-Abschnitte</h2>${liste}<div class="knoepfe"><button class="prim" ${kl("abschnittBearbeiten", 0)}>Neuer Abschnitt ab ${de(neuerAbschnittAb(a))}</button></div>
    <p class="hinweis">Ohne Abschnitt gilt die Standardarbeitszeit (${komma(KONFIG.wochenstunden)} Stunden, ${KONFIG.arbeitstage.replace(/,/g, ", ")}; unter „Regeln“ einstellbar). Abschnitte beschreiben abweichende Arbeitszeiten für einen Zeitraum, zum Beispiel Teilzeit, Elternzeit oder Elternteilzeit. Bei Teilzeit lassen sich die Stunden je Tag einzeln eintragen.</p></div>`;
}
function wochenstundenNurAnzeige() {
  const werte = WERKTAGE.map(t => $(`#a-t-${t}`).value.trim()).filter(Boolean), feld = $("#a-std");
  feld.readOnly = werte.length > 0;
  const summe = werte.reduce((s, t) => s + dauerMinuten(stundenNorm(t)), 0);
  if (werte.length && !Number.isNaN(summe)) feld.value = Math.round(summe / 60 * 100) / 100;
}
function abschnittArtWahl() {
  const art = $("#a-art").value;
  $("#a-je-tag").hidden = !TEILZEIT_ARTEN.includes(art);
  if (ABSCHNITT_OHNE_STUNDEN.includes(art)) $("#a-std").value = 0;
}
async function abschnittBearbeiten(id) {
  let a;
  try { a = window.abschnittDaten ?? (await api("GET", "/abschnitte")).abschnitte; } catch (e) { toastFehler(e.message); return; }
  const x = a.find(v => v.id === id) || {id: 0, von: neuerAbschnittAb(a), bis: `${jahr}-12-31`, wochenstunden: KONFIG.wochenstunden, art: "normal", arbeitstage: KONFIG.arbeitstage, stunden_je_tag: {}};
  const jeTag = x.stunden_je_tag || {};
  blatt(`<h3>${id ? "Abschnitt bearbeiten" : "Neuer Abschnitt"}</h3>
    <div class="reihe"><div><label for="a-von">Von</label><input id="a-von" type="date" value="${x.von}"></div><div><label for="a-bis">Bis</label><input id="a-bis" type="date" value="${x.bis}"></div></div>
    <label for="a-art">Art</label><select id="a-art">${Object.entries(ABSCHNITT_ART).map(([k, v]) => `<option value="${k}" ${x.art === k ? "selected" : ""}>${v}</option>`).join("")}</select>
    <label for="a-std">Wochenstunden</label>${stepper("a-std", x.wochenstunden, 0.5, 0)}
    <label id="a-tage-name">Arbeitstage</label>${tageWahl("a-tage", x.arbeitstage)}
    <div id="a-je-tag"${TEILZEIT_ARTEN.includes(x.art) ? "" : " hidden"}><label for="a-t-Mo">Stunden je Tag <small>(leer: Wochenstunden gleich verteilt)</small></label>
      <div class="je-tag">${WERKTAGE.map(t => `<div><label for="a-t-${t}">${t}</label><input id="a-t-${t}" data-zeit="stunden" inputmode="decimal" placeholder="6:30" value="${jeTag[t] ? hhmm(jeTag[t]) : ""}"></div>`).join("")}</div></div>
    <div id="a-fehler"></div><div class="knoepfe"><button class="prim" id="a-ok">Speichern</button><button id="a-zu">Abbrechen</button></div>
    ${id ? `<button type="button" class="leise gef knopf-weg" id="a-del">${ABSCHNITT_LOESCHEN}</button>` : ""}`);
  blattWachen(eingabenVerwerfenFrage);                  // Schließen, Esc, Tipp daneben und Zurück fragen nach der ersten Eingabe erst
  $("#a-zu").onclick = blattZu;
  $("#a-art").onchange = abschnittArtWahl;
  WERKTAGE.forEach(t => { $(`#a-t-${t}`).oninput = wochenstundenNurAnzeige; });
  wochenstundenNurAnzeige();
  $("#a-ok").onclick = gesperrt(() => abschnittSpeichern(id));
  if (id) $("#a-del").onclick = async () => { if (await frage(`${ABSCHNITT_LOESCHEN}?`, ABSCHNITT_LOESCHEN, true, null, FRAGE_ZURUECK)) { try { await api("DELETE", `/abschnitt/${id}`); zeigen(); } catch (e) { toastFehler(e.message); } } };
}
async function abschnittSpeichern(id) {
  const art = $("#a-art").value, jeTag = TEILZEIT_ARTEN.includes(art) ? Object.fromEntries(WERKTAGE.map(t => [t, stundenNorm($(`#a-t-${t}`).value)])) : undefined;
  try {
    await api("POST", "/abschnitt", {id, von: $("#a-von").value, bis: $("#a-bis").value, art, wochenstunden: $("#a-std").value, stunden_je_tag: jeTag,
      arbeitstage: [...document.querySelectorAll("#a-tage input:checked")].map(e => e.value).join(",")});
    blattZuOhneFrage(); zeigen();
  } catch (e) {
    const tag = stundenFeldFalsch(e.message);
    formFehler($("#a-fehler"), tag ? mitKurzform(tag, e.message) : e.message, {feld: tag, felder: [["Wochenstunden", "#a-std"]]});
  }
}
const STUNDEN_JE_TAG_ANFANG = "Stunden je Tag:";             // Anfang der Meldungen des Dienstes zu den Stunden je Tag (routen_einstellungen.STUNDEN_JE_TAG …)
const stundenFeldFalsch = text => text.startsWith(STUNDEN_JE_TAG_ANFANG) ? zeitFeldFalsch(document, "#a-je-tag input") : null;

const FEIERTAG_QUELLE = {gesetzlich: "gesetzlicher Feiertag", jaehrlich: "eigener, jedes Jahr", einmalig: "eigener, nur in diesem Jahr", abgewaehlt: "abgewählt, Arbeitstag"};
const EIGENER_FREIER_TAG = "Eigener freier Tag";               // wie feiertage.EIGENER_FREIER_TAG
let feiertagDaten = null;                                      // {liste, u, versionen} der gezeigten Seite
const regelnImJahr = () => (feiertagDaten.versionen.filter(v => v.ab <= `${jahr}-01-01`).pop() || {werte: KONFIG}).werte;
function feiertagZeile(f, i) {
  const aktion = f.quelle === "gesetzlich" || f.quelle === "abgewaehlt"
    ? `<input type="checkbox" data-ft="${i}" ${f.frei ? "checked" : ""} aria-label="${esc(f.name)} ist frei">`
    : `<button type="button" class="gef" data-ft="${i}" aria-label="${esc(f.name)} löschen">✕</button>`;
  return `<div class="zeile"><span>${de(f.datum)} · ${esc(f.name)}<br><small>${FEIERTAG_QUELLE[f.quelle]}</small></span>${aktion}</div>`;
}
function feiertageKarte(liste) {
  return `<div class="card" id="feiertage"><h2>Feiertage ${jahr}</h2><div id="ft-liste">${liste.map(feiertagZeile).join("")}</div>
    <h3 class="unter">Eigener Feiertag</h3>
    <div class="reihe"><div><label for="ft-datum">Datum</label><input type="date" id="ft-datum" min="${jahr}-01-01" max="${jahr}-12-31"></div>
      <div><label for="ft-name">Name</label><input type="text" id="ft-name" maxlength="40" placeholder="${EIGENER_FREIER_TAG}" autocomplete="off"></div></div>
    <div class="modus"><label><input type="radio" name="ft-art" value="einmalig" checked> Nur ${jahr}</label><label><input type="radio" name="ft-art" value="jaehrlich"> Jedes Jahr ab ${jahr}</label></div>
    <div id="ft-fehler"></div><div class="knoepfe"><button type="button" class="prim" id="ft-anlegen">Feiertag anlegen</button></div>
    <p class="hinweis">Die gesetzlichen Feiertage berechnet die App aus dem Bundesland (${FEIERTAGE_STAND}). Ohne Haken ist der Tag ein Arbeitstag, ab ${jahr} auch in den folgenden Jahren. 24.12. und 31.12. stellst du oben unter „Regeln“ ein.</p></div>`;
}
async function feiertageRegelSetzen(werte) {
  KONFIG = (await api("PUT", "/konfig", {modus: "ab_datum_folgend", ab: `${jahr}-01-01`, werte})).werte;
}
async function einmaligSetzen(liste) {
  const u = feiertagDaten.u;
  await api("PUT", "/urlaub", {jahr: u.jahr, eigene_frei: liste});
}
async function feiertagAendern(schritt, text) {
  try { await schritt(); toast(text); seitenCacheLeeren(); zeigen(); }
  catch (e) { kastenFehler($("#ft-fehler"), e.message); }
}
async function feiertagAnlegen() {
  const {liste, u} = feiertagDaten, datum = $("#ft-datum").value, name = $("#ft-name").value.trim() || EIGENER_FREIER_TAG;
  const jaehrlich = document.querySelector("input[name=ft-art]:checked").value === "jaehrlich", da = liste.find(f => f.datum === datum && f.frei);
  try {
    if (!datum.startsWith(`${jahr}-`)) throw new Error(`Bitte ein Datum im Jahr ${jahr} wählen.`);
    if (da) throw new Error(`Am ${de(datum).slice(0, 6)} ist schon ein Feiertag (${da.name})`);
    if (jaehrlich) await feiertageRegelSetzen({feiertage_eigen: [...regelnImJahr().feiertage_eigen, [datum.slice(5), name]]});
    else await einmaligSetzen([...u.eigene_frei, {datum, name}]);
    toast(`${name} angelegt.`); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#ft-fehler"), e.message, {felder: FEIERTAG_FEHLER_FELD}); }
}
function feiertagListe(box, ev) {
  const e = ev.target.closest("[data-ft]"); if (!e || (ev.type === "click" && e.type === "checkbox")) return;
  const f = feiertagDaten.liste[+e.dataset.ft], w = regelnImJahr();
  if (f.quelle === "einmalig") return feiertagAendern(() => einmaligSetzen(feiertagDaten.u.eigene_frei.filter(d => d !== f.datum)), `${f.name} gelöscht`);
  if (f.quelle === "jaehrlich") return feiertagAendern(() => feiertageRegelSetzen({feiertage_eigen: w.feiertage_eigen.filter(([t]) => t !== f.datum.slice(5))}), `${f.name} gelöscht`);
  const aus = w.feiertage_aus.filter(n => n !== f.name).concat(e.checked ? [] : [f.name]);
  feiertagAendern(() => feiertageRegelSetzen({feiertage_aus: aus}), e.checked ? `${f.name} ist wieder frei` : `${f.name} ist ab ${jahr} ein Arbeitstag`);
}

const folgejahrHinweis = () => jahr > planungsjahre(heute)[0] ? `<div class="card" id="folgejahr-hinweis"><p class="hinweis">Gewählt ist ${jahr}: Was du für Dienstverhältnis, Kind krank, Feiertage und Übernahme speicherst, gilt ab 1.1.${jahr}.</p></div>` : "";
async function einstArbeitszeit() {
  const j = +hashTeile()[2];                                          // „Zu tun“ → Übernahme eintragen: #/einstellungen/arbeitszeit/<Jahr des Stichtags>
  if (j >= 1970 && j <= 2200) { jahr = j; jahrLeiste("einstellungen", "arbeitszeit"); history.replaceState(history.state, "", "#/einstellungen/arbeitszeit"); }
  const [kf, ab, liste, u, kj] = await Promise.all([api("GET", "/konfig"), api("GET", "/abschnitte"), api("GET", `/feiertage/${jahr}`), api("GET", `/urlaub/${jahr}`), api("GET", `/kappung/${jahr}`)]);
  KONFIG = kf.werte;
  window.abschnittDaten = ab.abschnitte;
  feiertagDaten = {liste, u, versionen: kf.versionen};
  einstBinden({"kk-max": ["input", kindKrankZahl], "kk-dienst": ["change", kindKrankWahl], "kk-speichern": ["click", kindKrankSpeichern], "dv-speichern": ["click", dienstverhaeltnisSpeichern], "kp-speichern": ["click", kappungSpeichern], "ft-anlegen": ["click", feiertagAnlegen], "ft-liste": ["click", feiertagListe],
    "regeln-karte": ["input", regelnGeaendert]});
  const binden = window.nachher;
  window.nachher = () => { binden(); $("#ft-liste").onchange = ev => feiertagListe(ev.currentTarget, ev); };
  return folgejahrHinweis() + regelnKarte(kf, u, kj) + feiertageKarte(liste) + abschnitteKarte(ab.abschnitte);
}
// ---- seiten/einstellungen_person.js ----
"use strict";
async function freizeitSetzen() {
  try { await api("PUT", "/freizeit", {stand: $("#fz-stand").value, datum: $("#fz-datum").value}); toast("Freizeitkonto gesetzt."); zeigen(); }
  catch (e) { formFehler($("#fz-fehler"), e.message, {felder: [["Stand", "#fz-stand"], ["Datum", "#fz-datum"]]}); }
}
async function gleitzeitSetzen() {
  try { await api("PUT", "/gleitzeit", {stand: $("#g-stand").value, datum: $("#g-datum").value}); toast("Gleitzeit-Konto gesetzt."); zeigen(); }
  catch (e) { formFehler($("#g-fehler"), e.message, {felder: [["Stand", "#g-stand"], ["Datum", "#g-datum"]]}); }
}
const STARTWERTE_JAHRESFELDER = ["sw-ho", "sw-dst", "sw-urlaub", "sw-gleittage", "sw-krank", "sw-kind_krank"];
const startwertFeld = (id, name, wert, zahl, modul = "", versteckt = false) => `<div${modul ? md(modul) : ""}${versteckt ? " hidden" : ""}><label for="sw-${id}">${name}</label><input id="sw-${id}" value="${esc(String(wert))}"${zahl ? ' type="number" min="0" step="1" inputmode="numeric"' : ' inputmode="decimal" placeholder="z. B. 300:00 oder 300,5"'}></div>`;
function startwerteKarte(s) {
  return `<div class="card" id="startwerte"><h2>Erfassung gültig ab</h2>
    <p class="hinweis">Ab diesem Tag erfasst du in der App. Was davor im Jahr war, trägst du hier als Stand bis zum Vortag ein. Stunden als „8:30“ oder „8,5“.</p>
    <label for="sw-ab">Erfassung gültig ab</label><input type="date" id="sw-ab" value="${esc(s.ab || s.vorschlag || "")}" min="${STARTWERTE_FRUEHESTENS}" max="${zeitHeuteIso()}">
    <h3 class="unter" id="sw-bis">Stand bis ${s.stand_bis ? esc(s.stand_bis) : "zum Vortag"}</h3>
    <div class="reihe">${startwertFeld("ho", "HO-Zeit (Stunden)", s.ho, false, "", einOrt() === "dst")}${startwertFeld("dst", "Büro-Zeit (Stunden)", s.dst, false, "", einOrt() === "ho")}</div>
    <div class="reihe">${startwertFeld("urlaub", "Urlaub genommen (Tage)", s.urlaub, true, "urlaub")}${startwertFeld("gleittage", "Gleittage genommen", s.gleittage, true, "gleittage")}</div>
    <div class="reihe">${startwertFeld("krank", "Kranktage", s.krank, true, "krank")}${startwertFeld("kind_krank", "Kind krank (Tage)", s.kind_krank, true, "kind_krank")}</div>
    <div${md("gleitzeit")}><label for="sw-gleitzeit">Gleitzeit-Saldo (hh:mm, auch −03:15)</label><input id="sw-gleitzeit" value="${esc(s.gleitzeit)}" placeholder="leer = Stand der App am Vortag"></div>
    <p class="hinweis">Angesparten Urlaub als Rest am Beginn bei den Konten eintragen.</p>
    <div id="sw-fehler"></div><div class="knoepfe"><button type="button" class="prim" id="sw-speichern">Startwerte speichern</button>${s.ab ? `<button type="button" class="gef" id="sw-loeschen">Startwerte löschen</button>` : ""}</div></div>`;
}
function startwerteSperren(ab, bisText = "") {
  const gesperrt = String(ab).endsWith("-01-01");
  STARTWERTE_JAHRESFELDER.forEach(id => { const e = document.getElementById(id); if (e) e.disabled = gesperrt; });
  if (bisText) $("#sw-bis").textContent = `Stand bis ${bisText}`;
}
const STARTWERTE_FRUEHESTENS = "1970-01-01";                    // wie die Datumsgrenze des Dienstes
const STARTWERTE_ZUKUNFT = "Erfassung gültig ab: nicht in der Zukunft";   // wie konfig.STARTWERTE_ZUKUNFT
async function startwerteDatum(feld) {
  $("#sw-fehler").innerHTML = "";
  if (!feld.value) return startwerteSperren("");
  if (feld.value < feld.min) return;
  if (feld.value > feld.max) return formFehler($("#sw-fehler"), STARTWERTE_ZUKUNFT, {feld});
  try { const s = await api("GET", `/startwerte?ab=${encodeURIComponent(feld.value)}`); $("#sw-gleitzeit").value = s.gleitzeit; startwerteSperren(s.ab, s.stand_bis); }
  catch (e) { formFehler($("#sw-fehler"), e.message, {feld}); }
}
const STARTWERTE_FEHLER_FELD = [["Erfassung gültig ab", "#sw-ab"], ["HO", "#sw-ho"], ["Büro-Zeit", "#sw-dst"], ["Urlaub", "#sw-urlaub"], ["Gleittage", "#sw-gleittage"],
  ["Kranktage", "#sw-krank"], ["Kind krank", "#sw-kind_krank"], ["Gleitzeit-Saldo", "#sw-gleitzeit"]];
const startwertWert = id => { const e = $("#sw-" + id); return !e || e.disabled ? "" : e.value.trim(); };
async function startwerteSpeichern() {
  const tage = f => +startwertWert(f) || 0, zeit = f => startwertWert(f) || "0:00";
  try {
    const r = await api("PUT", "/startwerte", {ab: $("#sw-ab").value, ho: zeit("ho"), dst: zeit("dst"), urlaub: tage("urlaub"), gleittage: tage("gleittage"),
      krank: tage("krank"), kind_krank: tage("kind_krank"), gleitzeit: $("#sw-gleitzeit").value.trim()});
    toast((r.hinweise || []).join(" ") || "Startwerte gespeichert."); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#sw-fehler"), e.message, {felder: STARTWERTE_FEHLER_FELD}); }
}
async function startwerteLoeschen() {
  if (!(await frage("Startwerte löschen?\n\nDie App rechnet dann wieder mit allen erfassten Tagen. Gleitzeit- und Freizeitkonto zeigen heute denselben Stand.", "Startwerte löschen", true))) return;
  try { await api("PUT", "/startwerte", {ab: ""}); toast("Startwerte gelöscht."); seitenCacheLeeren(); zeigen(); }
  catch (e) { kastenFehler($("#sw-fehler"), e.message); }
}
const NACHWEIS_KOPF = [["name", "Name", "name"], ["arbeitgeber", "Arbeitgeber", "organization"], ["personalnummer", "Personalnummer", "off"], ["ort", "Ort", "address-level2"]];
const NACHWEIS_KOPF_MAX = 80;                                  // wie db.NACHWEIS_MAX
function nachweisKopfKarte(kopf) {
  const feld = ([f, name, auto]) => `<label for="nk-${f}">${name}</label><input type="text" id="nk-${f}" maxlength="${NACHWEIS_KOPF_MAX}" autocomplete="${auto}" value="${esc(kopf[f] || "")}">`;
  return `<div class="card"${md("monatsnachweis")}><h2>Kopf des Monatsnachweises</h2>
    <p class="hinweis">Steht nur im Monatsnachweis, der Ort vor dem Datum der Unterschrift. Bleibt auf deinen Geräten und in den verschlüsselten Sync-Dateien.</p>
    ${NACHWEIS_KOPF.map(feld).join("")}
    <div id="nk-fehler"></div><div class="knoepfe"><button type="button" class="prim" id="nk-speichern">Speichern</button></div></div>`;
}
async function nachweisKopfSpeichern() {
  try { await api("PUT", "/nachweiskopf", Object.fromEntries(NACHWEIS_KOPF.map(([f]) => [f, $("#nk-" + f).value]))); $("#nk-fehler").innerHTML = ""; toast("Gespeichert."); }
  catch (e) { formFehler($("#nk-fehler"), e.message); }
}
function kontenKarten(gz) {
  const heute = zeitHeuteIso();
  return `${kontoKarte("gleitzeit", `${wertZeile("Stand heute", gz.konto, `gross saldo ${saldoKlasse(gz.konto_min)}`, "zeile")}
      <div class="reihe"><div><label for="g-stand">Stand (hh:mm)</label><input id="g-stand" placeholder="z. B. −03:15"></div><div><label for="g-datum">am Ende von</label><input id="g-datum" type="date" value="${heute}"></div></div>
      <div id="g-fehler"></div><div class="knoepfe"><button class="prim" ${kl("gleitzeitSetzen")}>Stand festlegen</button></div>
      <p class="hinweis">Das Konto rechnet Ist minus Soll aller erfassten Tage (Gleittag = −Tagessoll, Urlaub und Krank ohne Soll). Wenn es von deinem bisherigen Stand abweicht, lege hier den richtigen Stand zu einem Tag fest. Die App rechnet ab dort weiter.</p>`)}
    ${kontoKarte("freizeit", `${wertZeile("Stand heute", gz.freizeit, `gross saldo ${saldoKlasse(gz.freizeit_min)}`, "zeile")}
      <div class="reihe"><div><label for="fz-stand">Stand (hh:mm)</label><input id="fz-stand" placeholder="z. B. −02:00"></div><div><label for="fz-datum">am Ende von</label><input id="fz-datum" type="date" value="${heute}"></div></div>
      <div id="fz-fehler"></div><div class="knoepfe"><button class="prim" ${kl("freizeitSetzen")}>Stand festlegen</button></div>
      <p class="hinweis">Das Freizeitkonto ist unabhängig von der Gleitzeit: Arbeitszeit an Samstagen, Sonntagen und Feiertagen kommt dazu, die Art „Freizeitausgleich“ bucht das Tagessoll ab.</p>`)}`;
}
async function einstPerson() {
  const [sw, gz, kopf] = await Promise.all([api("GET", "/startwerte"), api("GET", "/gleitzeit"), api("GET", "/nachweiskopf")]);
  const html = startwerteKarte(sw) + kontenKarten(gz) + nachweisKopfKarte(kopf);
  window.nachher = () => sw.ab || !sw.vorschlag ? startwerteSperren(sw.ab) : startwerteDatum($("#sw-ab"));   // Vorschlag nach „Ab heute“: Stand bis zum Vortag gleich mit vorbelegen
  einstBinden({"sw-ab": ["change", startwerteDatum], "sw-speichern": ["click", startwerteSpeichern], "sw-loeschen": ["click", startwerteLoeschen], "nk-speichern": ["click", nachweisKopfSpeichern]});
  return html;
}
// ---- seiten/einstellungen_aussehen.js ----
"use strict";
const AUSSEHEN_ADRESSE = "#/einstellungen/aussehen";
const GLAS_WAHL = [["an", "An"], ["aus", "Aus"]];   // Schalter „Glaseffekt“ (ho_glas)
const hintergrundWahl = () => Object.entries(HINTERGRUENDE).map(([k, t]) => [k, `<i class="hg-probe" data-hg="${k}" aria-hidden="true"></i>${t}`]);
const wahlZeigen = (g, v) => g?.querySelectorAll("button").forEach(x => x.classList.toggle("on", x.dataset.v === v));
function akzentStandard() { speicher.s("ho_akzent", AKZENT_VORGABE); darstellung(); wahlZeigen($("#inhalt [data-n=akzent]"), AKZENT_VORGABE); }
function seiteDarstellung() {
  const f = speicher.l("ho_farbe", FARBE_VORGABE), a = akzentName(speicher.l("ho_akzent", AKZENT_VORGABE));
  const glasWahl = glasName(speicher.l("ho_glas", GLAS_VORGABE)), h = hintergrundName(speicher.l("ho_hintergrund", HINTERGRUND_VORGABE));
  window.nachher = () => document.querySelectorAll("#inhalt [data-n]").forEach(g => g.querySelectorAll("button").forEach(b => b.onclick = () => {
    speicher.s("ho_" + g.dataset.n, b.dataset.v); darstellung(); wahlZeigen(g, b.dataset.v);
  }));
  return `<div class="card"><h2>Aussehen</h2>
    <label id="as-farbe">Farbe</label>${segHtml([["auto", "Automatisch"], ["hell", "Hell"], ["dunkel", "Dunkel"]], f, {name: "farbe", beschriftet: "as-farbe"})}
    <p class="hinweis">Automatisch folgt der Einstellung deines Geräts.</p>
    <label id="as-glas">Glaseffekt</label>${segHtml(GLAS_WAHL, glasWahl, {name: "glas", beschriftet: "as-glas"})}
    <p class="hinweis">Durchscheinende, weiche Flächen. Aus macht sie deckend und spart Leistung. Ist am Gerät „Transparenz reduzieren“ an, ist er immer aus.</p>
    <label id="as-hintergrund">Hintergrund</label>${segHtml(hintergrundWahl(), h, {name: "hintergrund", klasse: "hintergrund", beschriftet: "as-hintergrund"})}
    <p class="hinweis">Aurora ist der Standard. Der Hintergrund gilt nur auf diesem Gerät; gedruckt wird immer schlicht und hell.</p>
    <label id="as-akzent">Akzentfarbe</label><div class="farben" data-n="akzent" role="group" aria-labelledby="as-akzent">${Object.entries(AKZENTE).map(([k, c]) => `<button data-v="${k}" class="${a === k ? "on" : ""}" data-stil="background:${c}" aria-label="${AKZENT_NAMEN[k]}" title="${AKZENT_NAMEN[k]}"></button>`).join("")}</div>
    <div class="akzent-demo" id="akz-demo"><small>Vorschau</small><span class="demo-knopf">Knopf</span><span class="demo-chip">Aktiv</span><span class="demo-schalter" aria-hidden="true"></span><span class="demo-text">Hervorhebung</span><span class="demo-umriss">Umriss</span></div>
    <div class="knoepfe"><button ${kl("akzentStandard")}>Zurück zum Standard</button></div>
    <p class="hinweis">Die Akzentfarbe gilt für Knöpfe, Hervorhebungen und das App-Symbol. Blau ist der Standard.</p></div>`;
}
const ZEITFORMATE = [["hhmm", "07:30"], ["dezimal", "7,50"]];
function zeitformatKarte(k) {
  const akt = k.zeitformat || "hhmm";
  return `<div class="card"><h2>Zeitformat</h2><label id="zf-name">7:30 oder 7,50</label>
    ${segHtml(ZEITFORMATE, akt, {beschriftet: "zf-name", knopfId: "zf-"})}
    <p class="hinweis">Gilt für Stunden in der App und in den Exporten.</p><div id="zf-fehler"></div></div>`;
}
async function zeitformatSetzen(knopf) {
  try {
    KONFIG = (await api("PUT", "/konfig", {modus: "ueberall", werte: {zeitformat: knopf.dataset.v}})).werte; seitenCacheLeeren();
    wahlZeigen(knopf.closest(".seg"), knopf.dataset.v); $("#zf-fehler").textContent = "";
  }
  catch (e) { kastenFehler($("#zf-fehler"), e.message); }
}
function abmeldeFrageKarte() {
  if (!PERSON && !$("#app-beenden")) return "";
  const was = PERSON ? "Abmelden" : "Beenden", an = speicher.l(ABMELDE_FRAGE, ABMELDE_FRAGE_AN) !== ABMELDE_FRAGE_AUS;
  return `<div class="card"><h2>Rückfrage</h2><div class="zeile"><span>Vor dem ${was} fragen<br><small>Gilt nur auf diesem Gerät</small></span><input type="checkbox" ${an ? "checked" : ""} data-wechsel="abmeldeFrageSchalten" data-nur-geraet aria-label="Vor dem ${was} fragen"></div></div>`;
}
function abmeldeFrageSchalten(an) {
  speicher.s(ABMELDE_FRAGE, an ? ABMELDE_FRAGE_AN : ABMELDE_FRAGE_AUS);
}
function kuerzelKarte() {
  return `<div class="card"><h2>Tastenkürzel</h2><div class="zeile"><span>Kommen (K), Gehen (G), Pause oder Weiter (P), Liste der Kürzel (?)<br><small>Gilt nur auf diesem Gerät</small></span><input type="checkbox" ${kuerzelAn() ? "checked" : ""} data-wechsel="kuerzelSchalten" data-nur-geraet aria-label="Tastenkürzel (K, G, P und Fragezeichen)"></div></div>`;
}
function kuerzelSchalten(an) {
  speicher.s(KUERZEL, an ? KUERZEL_AN : KUERZEL_AUS);
  kuerzelLinkSetzen();
}
function uhrMeldungKarte() {
  if (PLATTFORM !== "android" || !modulAn("stempel")) return "";
  return `<div class="card"><h2>Benachrichtigung</h2><div class="zeile"><span>${UHR_MELDUNG_NAME}<br><small>Leise, mit Gehen und Pause. Gilt nur auf diesem Gerät</small></span><input type="checkbox" ${uhrMeldungAn() ? "checked" : ""} data-wechsel="uhrMeldungSchalten" data-nur-geraet aria-label="${UHR_MELDUNG_NAME}"></div></div>`;
}
const UHR_MELDUNG_NAME = "Benachrichtigung, solange die Uhr läuft";
function uhrMeldungSchalten(an) {
  speicher.s(UHR_MELDUNG, an ? UHR_MELDUNG_AN : UHR_MELDUNG_AUS);
  widgetMelden(!!stempelDaten?.laeuft);
}
const GRIFF = `<span class="griff" data-ziehen="uebersichtZiehen" aria-hidden="true"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01"/></svg></span>`;
const PFEIL_HOCH = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg>`, PFEIL_RUNTER = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>`;
function uebersichtKarte() {
  const liste = uebersichtListe(), aus = uebersichtLesen().aus;
  const zeile = (k, i) => `<li class="zeile nur-schalter" data-kachel="${k.id}">${GRIFF}<span>${esc(k.name)}</span><span class="pfeile">
    <button type="button" id="ua-${k.id}-hoch" ${kl("uebersichtHoch", k.id)} aria-label="${k.name} nach oben"${i ? "" : " disabled"}>${PFEIL_HOCH}</button>
    <button type="button" id="ua-${k.id}-runter" ${kl("uebersichtRunter", k.id)} aria-label="${k.name} nach unten"${i < liste.length - 1 ? "" : " disabled"}>${PFEIL_RUNTER}</button></span>
    <input type="checkbox" ${aus.includes(k.id) ? "" : "checked"} data-wechsel="uebersichtZeigen" data-nur-geraet data-kachel="${k.id}" aria-label="${k.name} zeigen"></li>`;
  return `<div class="card" id="uebersicht-anordnen"><h2>Kacheln anpassen</h2>
    <p class="hinweis">Welche Kacheln der Live-Stand zeigt und in welcher Folge. Gilt nur auf diesem Gerät. Die Hauptkachel steht immer oben. Ist „Zu tun“ aus, zeigt der Live-Stand nichts daraus.</p>
    <ol class="anordnen">${liste.map(zeile).join("")}</ol>
    <div class="knoepfe"><button type="button" id="ua-standard" ${kl("uebersichtStandard")}>Standard</button></div></div>`;
}
function uebersichtNeu(fokusId) {
  seitenCacheLeeren();
  const k = $("#uebersicht-anordnen"); if (!k) return;
  k.outerHTML = uebersichtKarte(); beschriften($("#uebersicht-anordnen"));
  const ziel = document.getElementById(fokusId);
  (ziel && !ziel.disabled ? ziel : ziel?.closest(".pfeile").querySelector("button:not([disabled])"))?.focus();
}
function uebersichtZiehen(e, griff) {
  const zeile = griff.closest("li"), liste = zeile.parentElement, folge = () => [...liste.children].map(z => z.dataset.kachel), vorher = folge().join();
  e.preventDefault(); zeile.classList.add("zieht");
  try { griff.setPointerCapture(e.pointerId); } catch (_) {}   // nachgestellte Ereignisse (Prüfung) haben keinen echten Zeiger
  const bewegen = ev => {
    const ziel = [...liste.children].find(z => { const r = z.getBoundingClientRect(); return z !== zeile && ev.clientY >= r.top && ev.clientY < r.bottom; });
    if (ziel) liste.insertBefore(zeile, [...liste.children].indexOf(ziel) > [...liste.children].indexOf(zeile) ? ziel.nextSibling : ziel);
  };
  const ende = ev => {
    griff.removeEventListener("pointermove", bewegen); griff.removeEventListener("pointerup", ende); griff.removeEventListener("pointercancel", ende);
    document.removeEventListener("keydown", taste);
    zeile.classList.remove("zieht");
    if (ev.type === "pointerup" && folge().join() !== vorher) uebersichtFolgeSetzen(folge());
    uebersichtNeu(null);
  };
  const taste = ev => { if (ev.key === "Escape") ende(ev); };
  griff.addEventListener("pointermove", bewegen); griff.addEventListener("pointerup", ende); griff.addEventListener("pointercancel", ende);
  document.addEventListener("keydown", taste);
}
function uebersichtHoch(id) { if (uebersichtSchieben(id, -1)) uebersichtNeu(`ua-${id}-hoch`); }
function uebersichtRunter(id) { if (uebersichtSchieben(id, 1)) uebersichtNeu(`ua-${id}-runter`); }
function uebersichtZeigen(an, e) {
  const stand = uebersichtLesen(), id = e.dataset.kachel;
  stand.aus = an ? stand.aus.filter(x => x !== id) : [...new Set([...stand.aus, id])];
  speicher.s(UEBERSICHT_SPEICHER, JSON.stringify(stand)); seitenCacheLeeren(); zutunZahlLaden();   // „Zu tun“ aus oder an: Zahl am Symbol gleich mit
}
function uebersichtStandard() { speicher.s(UEBERSICHT_SPEICHER, ""); uebersichtNeu("ua-standard"); zutunZahlLaden(); toast(`${NAME_START} wie ab Werk.`); }
function uebersichtAnordnenZeigen() {
  history.replaceState(history.state, "", AUSSEHEN_ADRESSE); zeigen.letzte = location.hash;
  ueberschriftZeigen($("#uebersicht-anordnen h2"));
}
async function einstAussehen() {
  const [kf, browser] = await Promise.all([api("GET", "/konfig"), browserWahlHtml(false)]);
  KONFIG = kf.werte;
  const html = `<section id="aussehen" aria-label="Aussehen">${seiteDarstellung()}${uebersichtKarte()}${zeitformatKarte(KONFIG)}${abmeldeFrageKarte()}${kuerzelKarte()}${uhrMeldungKarte()}${neuKarte()}${browser}</section>`;
  einstBinden(Object.fromEntries(ZEITFORMATE.map(([w]) => [`zf-${w}`, ["click", zeitformatSetzen]])));
  if (hashTeile()[2] === "anordnen") { const vorher = window.nachher; window.nachher = () => { vorher?.(); uebersichtAnordnenZeigen(); }; }   // nach dem Binden der Knöpfe
  return html;
}
// ---- seiten/einstellungen_module.js ----
"use strict";
const MODUL_GRUPPEN = [["Live-Stand", ["zutun"]], ["Zeit", ["woche", "monat", "stempel", "gehen_vergessen", "gleitzeit", "freizeit"]], ["Homeoffice", ["horest", "jahr"]],
  ["Abwesenheit", ["urlaub", "gleittage", "familientage", "angespart", "planung", "krank", "sonderurlaub", "kind_krank", "dienstbefreiung"]],
  ["Auswertung", ["monatsnachweis", "export", "nachweis"]], ["Dateiformate", ["ex_pdf", "ex_office", "ex_daten", "ex_kalender"]],
  ["Daten", ["sicherung", "abgleich", "github", "koppeln"]], ["Hilfe", ["hilfe"]]];
const DATEIFORMATE_TEXT = "Schaltet die Formate unter „Export“ und im Monatsnachweis. Ohne ein Format fehlt nur dessen Knopf, die Daten bleiben.";
const MODUL_VORLAGEN = {Einfach: ["horest", "nachweis", "monatsnachweis", "ex_office", "ex_daten", "ex_kalender"], "Üblich": ["monatsnachweis", "ex_kalender"], Alles: []};   // Monatsnachweis ab Werk nur bei „Nur Büro“ (16.12.2026)
const VORLAGE_HO_TEXT = "Die Voreinstellung schaltet auch die Homeoffice-Seiten. Passend zu deinem Homeoffice-Modus stellt sie ein Profil unter „Vorbelegung (Profile)“ wieder ein. Umgekehrt setzt auch ein Profil die Module: „Büro + Homeoffice“ schaltet wieder alles außer dem Monatsnachweis ein, „Nur Büro“ und „Nur Homeoffice“ blenden nicht Gebrauchtes aus.";
const DATEN_TEXT = "Die Auswahl wird auch synchronisiert. Ohne „Sicherung“ erinnert die App auch nicht mehr ans Sichern. Ist „Synchronisieren“ aus, synchronisiert dieses Gerät nicht mehr: nicht von Hand, nicht automatisch und nicht als Speicherort für andere. „Synchronisieren“ gilt als einziges Modul nur für das Gerät, an dem du es schaltest. Beim Abschalten meldet sich das Gerät mit einem letzten Synchronisieren ab. Die anderen zählen mit: Solange noch mindestens zwei Geräte synchronisieren, geht das Synchronisieren dort weiter. Ist ein Gerät allein übrig, schaltet es das Synchronisieren von selbst ab.";
const MODUL_SYNC = "abgleich";
const MODUL_BLEIBT = [MODUL_SYNC, "github", "koppeln"];
function modulVorlageGewaehlt() {
  const aus = (KONFIG.module_aus || []).filter(n => !MODUL_BLEIBT.includes(n)).sort().join();
  return Object.keys(MODUL_VORLAGEN).find(v => [...MODUL_VORLAGEN[v]].sort().join() === aus) || "";
}
const modulZaehler = liste => `${liste.filter(modulAn).length} von ${liste.length} an`;
const GRUPPEN_TEXTE = {Dateiformate: DATEIFORMATE_TEXT, Daten: DATEN_TEXT};   // Satz unter dem Kopf einer Gruppe
function modulGruppe([g, l], namen, allein) {
  const zeile = n => `<div class="zeile"><span>${esc(namen[n] || n)}${n === MODUL_SYNC && allein && !modulAn(n) ? "<br><small>von selbst abgeschaltet: kein anderes Gerät synchronisiert mehr</small>" : ""}</span><input type="checkbox" ${modulAn(n) ? "checked" : ""} data-wechsel="modulSchalten" data-name="${n}" aria-label="${esc(namen[n] || n)}"></div>`;
  return `<details class="einst-gruppe" data-gruppe="${esc(g)}"><summary><span>${esc(g)}</span><small class="mo-zaehler">${modulZaehler(l)}</small></summary>`
    + (GRUPPEN_TEXTE[g] ? `<p class="hinweis">${GRUPPEN_TEXTE[g]}</p>` : "") + l.map(zeile).join("") + "</details>";
}
function modulVorlagenKnoepfe() {
  const namen = Object.keys(MODUL_VORLAGEN).map(v => [v, v]);
  return `<p class="hinweis" id="mo-vorlage-name">Voreinstellung: schaltet nur, was die App zeigt. Einträge zählen weiter.</p>`
    + segHtml(namen, modulVorlageGewaehlt(), {klasse: "mo-vorlagen", beschriftet: "mo-vorlage-name", klick: "modulVorlage"}) + `<p class="hinweis">${VORLAGE_HO_TEXT}</p>`;
}
function moduleKarte(namen, allein) {
  return `<div class="card" id="module-karte"><h2>Module</h2><p class="hinweis">Was du abschaltest, zeigt die App nirgends mehr an. Gerechnet wird unverändert, vorhandene Einträge bleiben erhalten. Die Auswahl gilt sofort und für alle Zeiträume. Jeder Reiter ist ein Modul, nur ${NAME_START}, Tag und Einstellungen bleiben immer.</p>
    ${modulVorlagenKnoepfe()}${MODUL_GRUPPEN.map(gr => modulGruppe(gr, namen, allein)).join("")}<div id="mo-fehler"></div></div>`;
}
function modulStandZeigen() {
  document.querySelectorAll("#module-karte details.einst-gruppe").forEach(d => {
    const l = (MODUL_GRUPPEN.find(([g]) => g === d.dataset.gruppe) || [, []])[1];
    d.querySelector(".mo-zaehler").textContent = modulZaehler(l);
  });
  const gewaehlt = modulVorlageGewaehlt();
  document.querySelectorAll("#module-karte .mo-vorlagen button").forEach(b => { b.setAttribute("aria-pressed", String(b.textContent === gewaehlt)); b.classList.toggle("on", b.textContent === gewaehlt); });
}
async function modulSchalten(an, e) {
  const n = e.dataset.name, aus = (KONFIG.module_aus || []).filter(x => x !== n).concat(an ? [] : [n]);
  try { KONFIG = (await api("PUT", "/konfig", {modus: "ueberall", werte: {module_aus: aus}})).werte; seitenCacheLeeren(); navAnpassen(); modulStandZeigen(); if (n === MODUL_SYNC && !an && MIT_SYNC.includes(PLATTFORM)) await letzterSync(); syncSymbolLaden(); }
  catch (err) { e.checked = !an; kastenFehler($("#mo-fehler"), err.message); }
}
async function modulVorlage(name) {
  const aus = MODUL_VORLAGEN[name].concat(MODUL_BLEIBT.filter(n => !modulAn(n)));
  try { KONFIG = (await api("PUT", "/konfig", {modus: "ueberall", werte: {module_aus: aus}})).werte; }
  catch (err) { kastenFehler($("#mo-fehler"), err.message); return; }
  seitenCacheLeeren(); navAnpassen(); toast(`Voreinstellung „${name}“ angewendet.`); zeigen();
}
let PROFILE = [];
async function profilAnwenden(i) {
  const x = PROFILE[i]; if (!x) return;
  if (!(await frage(`Profil „${x.name}“ anwenden?\n\nDie Regeln gelten dann ab heute. Frühere Tage bleiben, wie sie sind.${x.akzent || x.farbe ? "\nDie Darstellung (Akzentfarbe, Hell oder Dunkel) wird auf die des Profils gestellt." : ""}`, "Profil anwenden"))) return;
  try { const r = await api("PUT", "/konfig", {modus: "ab_heute", werte: x.werte}); KONFIG = r.werte; } catch (e) { kastenFehler($("#pf-meldung"), e.message); return; }
  if (x.akzent) speicher.s("ho_akzent", x.akzent);
  if (x.farbe) speicher.s("ho_farbe", x.farbe);
  if (x.akzent || x.farbe) darstellung();
  seitenCacheLeeren(); toast(`Profil „${x.name}“ angewendet.`); zeigen();
}
async function profilSenden(pfad, werte, text) {
  try { await api("POST", pfad, werte); } catch (e) { kastenFehler($("#pf-meldung"), e.message); return; }
  seitenCacheLeeren(); toast(text); zeigen();
}
function profilSpeichern() {
  const name = $("#pf-name").value.trim();
  if (!name) { formFehler($("#pf-meldung"), "Bitte einen Namen für das Profil eingeben.", {feld: $("#pf-name")}); return; }
  profilSenden("/profile", {name, akzent: $("#pf-farbe").checked ? akzentFarbe(speicher.l("ho_akzent", "blau")) : "", farbe: $("#pf-farbe").checked ? speicher.l("ho_farbe", FARBE_VORGABE) : ""}, `Profil „${name}“ gespeichert`);
}
function profilSchalten(an, feld) { const x = PROFILE[+feld.dataset.i]; if (x) profilSenden("/profile/schalten", {name: x.name, aktiv: an}, an ? `Profil „${x.name}“ eingeblendet` : `Profil „${x.name}“ ausgeblendet`); }
function profilDateiWaehlen() { $("#pf-datei").click(); }
async function profilImport(wert, feld) {
  const datei = feld.files[0]; feld.value = ""; if (!datei) return;
  let inhalt;
  try { inhalt = JSON.parse(await datei.text()); } catch (e) { $("#pf-meldung").innerHTML = meldung("Die Datei ist kein Profil dieser App."); return; }
  profilSenden("/profile/import", inhalt, `Profil „${typeof inhalt.name === "string" ? inhalt.name : ""}“ übernommen`);
}
async function profilLoeschen(i) {
  const x = PROFILE[i]; if (!x || !(await frage(`Eigenes Profil „${x.name}“ löschen?\n\nDie geltenden Regeln ändern sich dadurch nicht.`, "Profil löschen", true))) return;
  profilSenden("/profile/loeschen", {name: x.name}, `Profil „${x.name}“ gelöscht`);
}
function profilKarte(bundeslaender) {
  const std = h => komma(h).replace(/,0$/, ""), zeit = m => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  const kurz = w => [bundeslaender[w.bundesland] || w.bundesland, `${std(w.wochenstunden)} Std. ${w.arbeitstage.replace(/,/g, "/")}`, hoText(w), `${w.urlaub_tage ?? 30} Urlaubstage`, anzahl(w.gleittage_max, "Gleittag", "Gleittage"),
    `Familientage höchstens ${w.familientage_max}`, w.heiligabend_frei ? "24.12. frei" : "24.12. Arbeitstag", w.silvester_frei ? "31.12. frei" : "31.12. Arbeitstag", w.fasching_std === null ? "Fasching normaler Tag" : `Fasching ${std(w.fasching_std)} Std.`, w.himmelfahrt_frei ? "15.8. Feiertag" : "", (w.module_aus || []).length ? `${w.module_aus.length} Module aus` : "",
    ...w.pausen.map(([ab, p]) => `über ${zeit(ab)} Std. ${zeit(p)} Pause`)].filter(Boolean).join(" · ");
  return `<div class="card"><h2>Vorbelegung (Profile)</h2>
    <p class="hinweis">Ein Profil ist ein fertiger Satz Regeln, wahlweise mit einer Darstellung (Akzentfarbe, Hell oder Dunkel). „Anwenden“ setzt die Regeln ab heute; frühere Tage bleiben, wie sie sind. Die Darstellung lässt sich danach unter „Aussehen“ weiter ändern.</p>
    ${PROFILE.map((x, i) => `<div class="profil${x.aktiv ? "" : " aus"}"><div class="zeile nur-schalter"><span><b>${esc(x.name)}</b>${x.fest ? " <small>(fest)</small>" : ""}${x.voreinstellung ? " <small>(Voreinstellung)</small>" : ""}${x.akzent ? ` <span class="profil-farbe" data-stil="background:${akzentFarbe(x.akzent)}" title="Akzentfarbe ${AKZENT_NAMEN[akzentName(x.akzent)]}"></span>` : ""}${x.farbe ? ` <small>${({hell: "hell", dunkel: "dunkel", auto: "wie das Gerät"})[x.farbe]}</small>` : ""}<br><small>${x.aktiv ? esc(kurz(x.werte)) : "ausgeblendet"}</small></span>
      <input type="checkbox" ${x.aktiv ? "checked" : ""} data-i="${i}" data-wechsel="profilSchalten" aria-label="Profil ${esc(x.name)} zur Auswahl anbieten"></div>
      ${x.aktiv ? `<div class="knoepfe"><button type="button" ${kl("profilAnwenden", i)}>Anwenden</button><a class="btn" href="api/profile/${i}.json" aria-label="Profil ${esc(x.name)} als Datei laden">Datei</a>${x.fest ? "" : `<button type="button" class="gef" ${kl("profilLoeschen", i)}>Löschen</button>`}</div>` : ""}</div>`).join("")}
    <label for="pf-name">Aktuelle Regeln als eigenes Profil speichern (vorhandener Name wird überschrieben)</label><input type="text" id="pf-name" maxlength="40" placeholder="Name des Profils" autocomplete="off">
    <div class="zeile"><span>Aktuelle Darstellung mitspeichern<br><small>Akzentfarbe, Hell oder Dunkel</small></span><input type="checkbox" id="pf-farbe" aria-label="Aktuelle Darstellung mitspeichern" checked></div>
    <div class="knoepfe"><button type="button" class="prim" ${kl("profilSpeichern")}>Profil speichern</button></div>
    ${FERN ? "" : `<input type="file" id="pf-datei" accept=".json,application/json" hidden data-wechsel="profilImport">
    <div class="knoepfe"><button type="button" ${kl("profilDateiWaehlen")}>Profil aus Datei übernehmen …</button></div>`}
    <p class="hinweis">Der Schalter blendet ein Profil auf diesem Gerät aus der Auswahl aus; angewendete Regeln bleiben. Eigene Profile kommen beim Synchronisieren auf deine anderen Geräte. Weitergeben lassen sie sich über „Datei“ und „Profil aus Datei übernehmen“.</p>
    <div id="pf-meldung" role="status"></div></div>`;
}
const WERK_TEXT = "Alle Einträge und Einstellungen werden gelöscht, auch Passwort und Einstellungen zum Synchronisieren auf diesem Gerät. Der jetzige Stand wird vorher gesichert.";
const WERK_ANDERE = "Die anderen Geräte behalten ihre Einträge. Verbindest du dieses Gerät wieder, kommen sie zurück.";
function werkKarte() {
  return `${(DEMO && DEMO.aktiv) || FERN ? "" : `<div class="card"><h2>Werkseinstellungen</h2>
    <p class="hinweis">Setzt die App auf Anfang. ${WERK_TEXT} ${WERK_ANDERE} Danach gelten wieder die Regeln der Voreinstellung und alle Module außer dem Monatsnachweis.</p>
    <div id="ws-fehler"></div><div class="knoepfe"><button class="gef" ${kl("werkseinstellungen")}>Alles zurücksetzen</button></div></div>`}`;
}
async function werkseinstellungen() {
  if (!(await frage(`Wirklich alles zurücksetzen?\n\n${WERK_TEXT}\n${WERK_ANDERE}`, "Alles zurücksetzen", true))) return;
  $("#ws-fehler").innerHTML = `<p class="hinweis" role="status">Bitte warten …</p>`;
  try {
    await api("POST", "/werkseinstellungen", {bestaetigt: true});
    try { Object.keys(localStorage).filter(k => ["ho_", KEKS_SPEICHER + "ho_"].some(v => k.startsWith(EIGEN + v))).forEach(k => localStorage.removeItem(k)); } catch (e) {}   // auch Demo und Akzent der Web-App (einstellungKeks)
    seitenCacheLeeren();
    location.hash = "#/start";
    nachDemLaden(`Zurückgesetzt. Der Stand davor ist gesichert. Du kannst ihn unter ${weg("sicherung")} → Wiederherstellen herunterladen.`);
  } catch (e) { kastenFehler($("#ws-fehler"), e.message); }
}
async function einstModule() {
  const [kf, pr] = await Promise.all([api("GET", "/konfig"), api("GET", "/profile")]);
  KONFIG = kf.werte;
  PROFILE = pr.profile;
  return (FERN ? "" : moduleKarte(kf.module || {}, kf["abgleich_allein"])) + profilKarte(kf.bundeslaender) + werkKarte();
}
// ---- seiten/einstellungen_geraete.js ----
"use strict";
const ZUGANG_LOESCHEN = "Zugang löschen";   // Knopf und Rückfrage: eigener Zugang und Zugang einer Person
const BENUTZER_HINWEIS = "Verschickt dein Server E-Mails, ohne @. Deine E-Mail-Adresse gehört ins Feld darunter.";
function personKarte() {
  if (!PERSON) return "";
  return `<div class="card"><h2>Person</h2>
    <label for="ps-name">Angezeigter Name (bei „Abmelden“ und in der Verwaltung)</label><input type="text" id="ps-name" maxlength="80" autocomplete="name" value="${esc(PERSON)}">
    <div class="knoepfe"><button type="button" class="prim" ${kl("personUmbenennen")}>Namen speichern</button></div>
    <label for="ps-benutzer">Benutzername</label><input type="text" id="ps-benutzer" aria-describedby="ps-benutzer-hinweis" maxlength="80" autocomplete="username" autocapitalize="none" spellcheck="false" value="${esc(BENUTZER)}">
    <p class="hinweis" id="ps-benutzer-hinweis">${BENUTZER_HINWEIS}</p>
    <div class="knoepfe"><button type="button" ${kl("benutzerAendern")}>Benutzernamen speichern</button></div>
    <label for="ps-mail">E-Mail-Adresse zum Anmelden (freiwillig)</label><input type="email" id="ps-mail" aria-describedby="ps-mail-hinweis" maxlength="80" autocomplete="email" autocapitalize="none" spellcheck="false" value="${esc(MAIL)}">
    <p class="hinweis" id="ps-mail-hinweis">Zusätzlich zum Benutzernamen. Leer lassen und speichern nimmt die Adresse weg.</p>
    <div class="knoepfe"><button type="button" ${kl("mailAendern")}>E-Mail speichern</button></div>
    <div class="knoepfe"><button type="button" ${kl("personAbmelden")}>Abmelden</button></div>
    <div id="ps-meldung" role="status"></div>
    <details class="auf"><summary>Meinen Zugang löschen</summary>
      <p class="hinweis">Dein Zugang verschwindet. Deine Daten liegen danach auf dem Server unter „Gelöschte Personen“; ein Admin kann sie dort wiederherstellen oder endgültig löschen.</p>
      <label for="ps-loeschen-pw">Zur Bestätigung dein Passwort</label><input type="password" id="ps-loeschen-pw" autocomplete="current-password">
      <div class="knoepfe"><button type="button" class="gef" ${kl("selbstLoeschen")}>${ZUGANG_LOESCHEN}</button></div></details></div>`;
}
async function personUmbenennen() {
  const name = $("#ps-name").value.trim();
  const d = await anAnmeldedienst("anmeldedienst/name", {name}, "Bitte einen Namen eingeben.", "Der Name ließ sich nicht ändern.", "#ps-name");
  if (!d) return;
  PERSON = d.name || name;
  const text = `Abmelden (${PERSON})`, k = $("#abmelden-knopf"), n = $("#nav-abmelden");
  if (k) { k.setAttribute("aria-label", text); k.title = text; }
  if (n) n.innerHTML = navAbmeldenInhalt(esc(text));
  toast("Name gespeichert.");
}
async function anAnmeldedienst(pfad, daten, leerText, fehlerText, feld) {
  const box = $("#ps-meldung");
  if (leerText && !Object.values(daten)[0]) { formFehler(box, leerText, {feld: $(feld)}); return null; }
  let r, d;
  try { r = await fetch(pfad, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(daten)}); d = await r.json().catch(() => ({})); }
  catch (e) { formFehler(box, KEINE_VERBINDUNG); return null; }
  if (!r.ok) { formFehler(box, d.fehler || fehlerText, {feld: $(feld)}); return null; }
  eingabeGespeichert();   // eigenes fetch statt api(): sonst bliebe der Merker und der nächste Sync meldete „Neuer Stand“ ohne Grund
  box.innerHTML = ""; return d;
}
async function benutzerAendern() {
  const benutzer = $("#ps-benutzer").value.trim().toLowerCase();
  const d = await anAnmeldedienst("anmeldedienst/benutzer", {benutzer}, "Bitte einen Benutzernamen eingeben.", "Der Benutzername ließ sich nicht ändern.", "#ps-benutzer");
  if (!d) return;
  BENUTZER = d.benutzer || benutzer; $("#ps-benutzer").value = BENUTZER;
  toast("Benutzername gespeichert.");
}
async function mailAendern() {
  const mail = $("#ps-mail").value.trim().toLowerCase();
  const d = await anAnmeldedienst("anmeldedienst/mail", {mail}, "", "Die E-Mail-Adresse ließ sich nicht ändern.", "#ps-mail");
  if (!d) return;
  MAIL = d.mail || ""; $("#ps-mail").value = MAIL;
  if (d.ausstehend) toast(`Mail an ${d.ausstehend} geschickt. Die neue Adresse gilt nach dem Klick auf den Link darin.`);
  else toast(MAIL ? "E-Mail-Adresse gespeichert." : "E-Mail-Adresse entfernt.");
}
async function selbstLoeschen() {
  if (!await frage("Deinen Zugang wirklich löschen? Du wirst abgemeldet.", ZUGANG_LOESCHEN, true)) return;
  const d = await anAnmeldedienst("anmeldedienst/selbst-loeschen", {passwort: $("#ps-loeschen-pw").value}, "Bitte dein Passwort eingeben.", "Der Zugang ließ sich nicht löschen.", "#ps-loeschen-pw");
  if (!d) return;
  seitenCacheLeeren(); location.reload();
}
const PERSONEN_KORB_LEER = "Keine gelöschten Personen.";       // Papierkorb des Servers (gelöschte Personen), nicht der Tage auf diesem Gerät
const PW_REGELN_WERK = {min: 12, gross: true, klein: true, zahl: true, sonder: true};
const PW_LAENGE_MAX = 128;
const PW_ARTEN = [["gross", "Mindestens ein Großbuchstabe"], ["klein", "Mindestens ein Kleinbuchstabe"], ["zahl", "Mindestens eine Zahl"], ["sonder", "Mindestens ein Sonderzeichen"]];
const PW_REGELN_HINWEIS = "Gilt für neue Passwörter beim Anlegen, Festlegen und Zurücksetzen. Bestehende Passwörter bleiben gültig.";
function passwortRegeln(r) {
  const regeln = {...PW_REGELN_WERK, ...(r || {})};
  const art = ([k, name]) => `<div class="zeile"><span>${name}</span><input type="checkbox" id="ad-pw-${k}" aria-label="${name}"${regeln[k] ? " checked" : ""}></div>`;
  return `<h3 class="unter">Passwort-Regeln</h3><p class="hinweis" id="ad-pw-hinweis">${PW_REGELN_HINWEIS}</p>
    <label for="ad-pw-min">Mindestlänge (Zeichen)</label><input type="number" id="ad-pw-min" min="1" max="${PW_LAENGE_MAX}" step="1" inputmode="numeric" aria-describedby="ad-pw-hinweis" value="${esc(String(regeln.min))}">
    ${PW_ARTEN.map(art).join("")}
    <div class="knoepfe"><button type="button" ${kl("adminPasswortRegeln")}>Regeln speichern</button></div>`;
}
const ANMELDESPERREN_HINWEIS = "Nach zu vielen falschen Passwörtern sperrt der Anmeldedienst einen Namen eine Weile. Sperren einzelner Adressen enden von selbst.";
const ANMELDESPERREN_LEER = "Gerade ist kein Name wegen zu vieler Fehlversuche gesperrt.";
const ANMELDESPERREN_FEHLER = "Die Anmeldesperren ließen sich nicht laden.";
const ANMELDESPERRE_FOLGE = "Die Person kann sich sofort wieder anmelden. Sperren einzelner Adressen bleiben bestehen.";   // Rückfrage vor dem Aufheben
const NEU_ANLEGEN_OFFEN = "Offen: Wer die Anmeldeseite erreicht, kann sich selbst anlegen. Sperre das, wenn alle Personen angelegt sind.";   // U14
const NEU_ANLEGEN_ZUSTAND = {zu: "gesperrt", einladung: "nur mit Einladung", offen: "für alle frei"};
const NEU_ANLEGEN_EINLADUNG = "Nur mit Einladung: Neu anlegen geht nur mit einem Einladungs-Code von hier. Jeder Code gilt einmal und 7 Tage. Die Anmeldeseite zeigt keinen Weg zum Neu anlegen.";
const EINLADUNG_TEXT = "Gib ihn der Person zusammen mit der Adresse. Er gilt einmal und 7 Tage. Nach dem Schließen zeigt die App den Code nicht noch einmal.";
const MAIL_VERSAND_AN = "Eingerichtet: Neue Personen bestätigen ihre Adresse per Link, „Passwort vergessen“ schickt einen Link an die bestätigte Adresse.";
const MAIL_VERSAND_AUS = "Nicht eingerichtet: Es gehen keine E-Mails hinaus. Ein neues Passwort gibt es nur über „Passwort zurücksetzen“ mit Einmal-Code.";
const SMTP_PASSWORT_JA = "Passwort gespeichert. Feld leer lassen behält es.";
const SMTP_PASSWORT_NEIN = "Noch kein Passwort gespeichert.";
const SMTP_PASSWORT_HINWEIS = "Das Passwort liegt verschlüsselt nur auf diesem Server und wird nie angezeigt.";
const SMTP_BASIS_HINWEIS = "Die https-Adresse, unter der man diesen Server von außen erreicht. Sie steht in den Links der Mails.";
let SMTP_VORLAGEN = [];
const SMTP_EIGEN = "Angaben deines Mail-Anbieters von Hand eintragen.";
const SMTP_ARTEN = [["ssl", "SSL/TLS (SMTPS)"], ["starttls", "STARTTLS"]];
const SMTP_PORT_VORGABE = {ssl: 465, starttls: 587};
const SMTP_LEER = {eingerichtet: false, host: "", port: 0, verschluesselung: "", benutzer: "", absender: "", basis: "", passwort_gesetzt: false, fehler: ""};
function smtpEinrichtung(vorlagen, s = SMTP_LEER) {
  SMTP_VORLAGEN = Array.isArray(vorlagen) ? vorlagen : [];
  s = {...SMTP_LEER, ...(s || {})};
  const art = s.verschluesselung || "ssl";
  const optionen = SMTP_VORLAGEN.map(v => `<option value="${esc(v.id)}"${v.nutzbar ? "" : " disabled"}>${esc(v.name)}</option>`).join("");
  const nicht = SMTP_VORLAGEN.filter(v => !v.nutzbar).map(v => `<b>${esc(v.name)}</b>: ${esc(v.hinweis)}`).join(" ");
  const feld = (id, name, wert, extra = "") => `<label for="${id}">${name}</label><input type="text" id="${id}" value="${esc(wert)}" autocomplete="off" autocapitalize="none" spellcheck="false"${extra}>`;
  return `<details class="auf"${s.fehler ? " open" : ""}><summary>E-Mail-Versand einrichten</summary>${s.fehler ? meldung(s.fehler) : ""}
      <label for="ad-sv">Anbieter</label><select id="ad-sv" data-wechsel="smtpVorlageWahl" aria-describedby="ad-sv-hinweis"><option value="">Eigener Server</option>${optionen}</select>
      <p class="hinweis" id="ad-sv-hinweis">${SMTP_EIGEN}</p>${nicht ? `<p class="hinweis">Nicht nutzbar: ${nicht}</p>` : ""}
      ${feld("ad-sh", "SMTP-Server", s.host, ' maxlength="253"')}
      <label for="ad-sa">Verschlüsselung</label><select id="ad-sa">${SMTP_ARTEN.map(([w, n]) => `<option value="${w}"${w === art ? " selected" : ""}>${n}</option>`).join("")}</select>
      <label for="ad-sp">Port</label><input type="text" id="ad-sp" inputmode="numeric" maxlength="5" value="${esc(String(s.port || SMTP_PORT_VORGABE[art]))}">
      ${feld("ad-sb", "Benutzer", s.benutzer, ' maxlength="300" name="smtp-benutzer" readonly data-erst-fokus')}
      ${feld("ad-sab", "Absender (leer: der Benutzer)", s.absender, ' maxlength="80" inputmode="email"')}
      ${feld("ad-su", "Öffentliche Adresse dieses Servers", s.basis, ' maxlength="300" inputmode="url" aria-describedby="ad-su-hinweis"')}<p class="hinweis" id="ad-su-hinweis">${SMTP_BASIS_HINWEIS}</p>
      <label for="ad-spw">Passwort</label><input type="password" id="ad-spw" name="smtp-passwort" maxlength="256" autocomplete="off" readonly data-erst-fokus aria-describedby="ad-spw-hinweis">
      <p class="hinweis" id="ad-spw-hinweis">${s.passwort_gesetzt ? SMTP_PASSWORT_JA : SMTP_PASSWORT_NEIN} ${SMTP_PASSWORT_HINWEIS}</p>
      <div class="knoepfe"><button type="button" class="prim" ${kl("smtpSpeichern")}>Speichern</button>${s.passwort_gesetzt ? `<button type="button" ${kl("smtpPasswortEntfernen")}>Passwort entfernen</button>` : ""}${s.eingerichtet ? `<button type="button" class="gef" ${kl("smtpAus")}>E-Mail-Versand ausschalten</button>` : ""}</div>
      <div id="ad-smtp-meldung" role="status"></div></details>`;
}
function smtpVorlageWahl(id) {
  const v = SMTP_VORLAGEN.find(x => x.id === id);
  $("#ad-sv-hinweis").textContent = v ? v.hinweis : SMTP_EIGEN;
  $("#ad-sb").placeholder = v ? v.benutzer : "";
  if (!v) return;
  $("#ad-sh").value = v.host; $("#ad-sa").value = v.verschluesselung; $("#ad-sp").value = String(v.port);
}
const SMTP_FEHLER_FELD = [["Port", "#ad-sp"], ["Verschlüsselung", "#ad-sa"], ["Benutzer", "#ad-sb"], ["Absender", "#ad-sab"], ["öffentliche Adresse", "#ad-su"], ["Passwort", "#ad-spw"]];
function smtpSpeichern() {
  const wert = id => $(id).value.trim();
  const daten = {host: wert("#ad-sh"), port: Number(wert("#ad-sp")) || 0, verschluesselung: $("#ad-sa").value, benutzer: wert("#ad-sb"),
    absender: wert("#ad-sab").toLowerCase(), basis: wert("#ad-su"), passwort: $("#ad-spw").value};
  adminSenden("anmeldedienst/admin/smtp", daten, "E-Mail-Versand gespeichert", "#ad-smtp-meldung", "", smtpFehlerFeld);
}
function smtpFehlerFeld(text) { return (SMTP_FEHLER_FELD.find(([w]) => String(text).includes(w)) || [, "#ad-sh"])[1]; }
async function smtpPasswortEntfernen() {
  if (await frage("Gespeichertes Passwort des Mail-Kontos löschen?", "Passwort löschen", true)) adminSenden("anmeldedienst/admin/smtp/passwort-entfernen", {}, "Passwort entfernt", "#ad-smtp-meldung");
}
async function smtpAus() {
  if (await frage("E-Mail-Versand ausschalten? Die Einrichtung samt Passwort wird gelöscht. Neue Personen brauchen dann keine Bestätigung per Mail mehr.", "E-Mail-Versand ausschalten", true)) adminSenden("anmeldedienst/admin/smtp/aus", {}, "E-Mail-Versand ausgeschaltet", "#ad-smtp-meldung");
}
async function adminKarte() {
  if (!PERSON || !ADMIN) return "";
  let d;
  try { const r = await fetch("anmeldedienst/personen", {headers: {"Accept": "application/json"}}); if (!r.ok) return ""; d = await r.json(); } catch (e) { return ""; }
  const zeile = (p, i) => `<div class="profil"><div class="zeile"><span>${esc(p.anzeige)} <small>${esc(p.benutzer)}${p.mail && p.mail !== p.benutzer ? ` · ${esc(p.mail)}` : ""}${p.admin ? " · Admin" : ""}${p.gesperrt ? " · gesperrt" : ""}${p.passwort_offen ? " · Passwort offen" : ""}${d.mail_versand && p.mail && !p.mail_bestaetigt ? " · E-Mail unbestätigt" : ""}${Number(p.geraete) ? ` · ${anzahl(Number(p.geraete), "Gerät", "Geräte")}` : ""}</small></span></div>
    <div class="knoepfe"><button type="button" ${kl("adminSperren", p.id, !p.gesperrt)}>${p.gesperrt ? "Entsperren" : "Sperren"}</button><button type="button" ${kl("adminPasswort", p.id, p.anzeige)}>Passwort zurücksetzen</button>
    <button type="button" ${kl("adminRolle", p.id, !p.admin)}>${p.admin ? "Admin-Recht nehmen" : "Zum Admin machen"}</button><button type="button" ${kl("adminSitzungenBeenden", p.id, p.anzeige)}>Überall abmelden</button><button type="button" class="gef" ${kl("adminLoeschen", p.id, p.anzeige)}>Löschen</button></div>
    <details class="auf"><summary>E-Mail-Adresse zum Anmelden</summary><label for="ad-m-${i}">E-Mail-Adresse (leer: keine)</label><input type="email" id="ad-m-${i}" maxlength="80" autocomplete="off" autocapitalize="none" spellcheck="false" value="${esc(p.mail || "")}">
      <div class="knoepfe"><button type="button" ${kl("adminMail", p.id, i)}>E-Mail speichern</button></div></details></div>`;
  const korb = (d.papierkorb || []).map((k, i) => `<div class="profil"><div class="zeile"><span>${esc(dateiNameAmStueck(k.name))} <small>${esc(korbDatum(k.datum))} · ${esc(korbGroesse(k.groesse))}</small></span></div>
    <label for="pk-b-${i}">Benutzername beim Wiederherstellen</label><input type="text" id="pk-b-${i}" maxlength="80" autocapitalize="none" spellcheck="false">
    <div class="knoepfe"><button type="button" ${kl("adminPapierkorbZurueck", k.name, i)}>Wiederherstellen</button><button type="button" class="gef" ${kl("adminPapierkorbLeeren", k.name, k.datum)}>Endgültig löschen</button></div></div>`).join("");
  return `<div class="card"><h2>Personen verwalten</h2>
    ${(d.personen || []).map(zeile).join("")}
    ${anmeldesperren(d.anmeldesperren)}
    ${neuAnlegen(d)}
    ${d.neu_anlegen_offen ? `<p class="hinweis">${NEU_ANLEGEN_OFFEN}</p>` : ""}
    ${d.neu_anlegen_grund ? `<p class="hinweis" role="status">${esc(d.neu_anlegen_grund)}</p>` : ""}
    <div class="zeile"><span>E-Mail-Versand</span>${d.mail_versand ? `<button type="button" ${kl("adminTestMail")}>Test-Mail an mich</button>` : ""}</div>
    <p class="hinweis">${d.mail_versand ? MAIL_VERSAND_AN : MAIL_VERSAND_AUS}</p>
    ${smtpEinrichtung(d.smtp_vorlagen, d.smtp)}
    ${passwortRegeln(d.passwort_regeln)}
    <h3 class="unter">Gelöschte Personen</h3>${korb || leerHtml(PERSONEN_KORB_LEER)}
    <div id="ad-meldung" role="status"></div></div>`;
}
function neuAnlegen(d) {
  const zustand = d.neu_anlegen_offen ? "offen" : d.neu_anlegen_einladung ? "einladung" : "zu";
  return `<div class="neu-anlegen"><div class="zeile"><span>„Neu anlegen“ auf der Anmeldeseite</span><b>${esc(NEU_ANLEGEN_ZUSTAND[zustand])}</b></div>
    <div class="knoepfe">${neuAnlegenKnopf(zustand, "zu", "Sperren")}${neuAnlegenKnopf(zustand, "einladung", "Nur mit Einladung")}${neuAnlegenKnopf(zustand, "offen", "Für alle freigeben")}</div></div>
    ${zustand === "einladung" ? `<p class="hinweis">${NEU_ANLEGEN_EINLADUNG} Offen: ${anzahl(Number(d.einladungen) || 0, "Code", "Codes")}.</p>
    <div class="knoepfe"><button type="button" ${kl("adminEinladung")}>Einladungs-Code erzeugen</button></div>` : ""}`;
}
function neuAnlegenKnopf(zustand, ziel, text) {
  return zustand === ziel ? "" : `<button type="button" ${kl("adminNeuAnlegen", ziel === "offen", ziel === "einladung")}>${esc(text)}</button>`;
}
const sperreBis = s => { const d = new Date(Number(s) * 1000), z = n => String(n).padStart(2, "0"); return `${z(d.getDate())}.${z(d.getMonth() + 1)}.${d.getFullYear()} ${z(d.getHours())}:${z(d.getMinutes())}`; };
function anmeldesperren(s) {
  const titel = `<h3 class="unter">Anmeldesperren</h3><p class="hinweis">${ANMELDESPERREN_HINWEIS}</p>`;
  if (!s) return titel + meldung(ANMELDESPERREN_FEHLER);
  const art = n => [n.name && "Name", n.gesamt && "alle Adressen"].filter(Boolean).join(" und ");
  const zeilen = (s.namen || []).map(n => `<div class="zeile"><span>${esc(n.anzeige)} <small>${esc(n.benutzer)} · gesperrt bis ${esc(sperreBis(n.bis))} · ${art(n)}</small></span>
    <button type="button" aria-label="Sperre von ${esc(n.anzeige)} aufheben" ${kl("adminSperreAufheben", n.id, n.anzeige)}>Sperre aufheben</button></div>`).join("");
  const rest = [Number(s.unbekannt) ? anzahl(Number(s.unbekannt), "unbekannter Name", "unbekannte Namen") : "", Number(s.adressen) ? anzahl(Number(s.adressen), "Adresse", "Adressen") : ""].filter(Boolean);
  return titel + (zeilen || leerHtml(ANMELDESPERREN_LEER)) + (rest.length ? `<p class="hinweis">Außerdem gesperrt: ${rest.join(", ")}.</p>` : "");
}
async function geraeteKarte() {
  if (!PERSON) return "";
  let d, fehler = "";
  try { const r = await fetch("anmeldedienst/sitzungen", {headers: {"Accept": "application/json"}}); d = await r.json().catch(() => ({})); if (!r.ok) fehler = d.fehler || GERAETE_FEHLER; }
  catch (e) { fehler = KEINE_VERBINDUNG_LADEN; }
  const eintraege = fehler ? [] : d.sitzungen || [], andere = eintraege.some(e => !e.dieses);
  const liste = fehler ? meldung(fehler) : eintraege.map(sitzungZeile).join("") + (eintraege.some(e => e.typ === "app") ? "" : leerHtml(GERAETE_KEINS));
  return `<div class="card"><h2>Angemeldete Geräte</h2><p class="hinweis">${GERAETE_HINWEIS}</p>${liste}
    ${andere ? `<div class="knoepfe"><button type="button" class="gef" ${kl("ueberallAbmelden")}>${UEBERALL_ABMELDEN}</button></div>` : ""}<div id="gr-meldung" role="status"></div></div>`;
}
function sitzungZeile(e) {
  const titel = e.typ === "app" ? `${e.name} (${e.art})` : e.art;
  const zeit = `angemeldet seit ${esc(geraetSeit(e.seit))}<br>zuletzt aktiv ${esc(geraetSeit(e.zuletzt))}`;   // zwei Zeilen: am Handy sonst mitten im Wort umbrochen
  const knopf = e.dieses ? "" : `<button type="button" class="gef" aria-label="${esc(titel)} abmelden" ${kl("geraetEntfernen", e.id, titel)}>Abmelden</button>`;
  return `<div class="zeile geraet"><span>${esc(titel)}<br><small>${e.dieses ? `<b>${DIESES_GERAET}</b> · ` : ""}${zeit}</small></span>${knopf}</div>`;
}
const GERAETE_HINWEIS = "Hier bist du angemeldet: Browser und Apps, die mit diesem Server synchronisieren. Ein neues Passwort meldet alle ab.";
const GERAETE_FEHLER = "Die angemeldeten Geräte ließen sich nicht laden.";
const GERAETE_KEINS = "Noch keine App angemeldet. In der Windows- oder Android-App unter Daten → Synchronisieren die Adresse dieses Servers mit Benutzername oder E-Mail und Passwort eintragen.";
const DIESES_GERAET = "Dieses Gerät";
const UEBERALL_ABMELDEN = "Alle anderen Geräte abmelden";
const geraetSeit = d => { const m = /^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d:\d\d))?/.exec(String(d)); return m ? `${m[3]}.${m[2]}.${m[1]}${m[4] ? " " + m[4] : ""}` : String(d); };
async function geraetEntfernen(id, name) {
  if (await frage(`${name} abmelden? Dort ist danach eine neue Anmeldung mit Passwort nötig.`, "Gerät abmelden", true)) adminSenden("anmeldedienst/sitzung-beenden", {id}, "Abgemeldet", "#gr-meldung");
}
async function ueberallAbmelden() {
  if (await frage("Alle anderen Geräte abmelden? Alle anderen Browser und alle Apps brauchen danach eine neue Anmeldung mit Passwort. Dieses Gerät bleibt angemeldet.", UEBERALL_ABMELDEN, true)) adminSenden("anmeldedienst/sitzungen-beenden", {}, "Alle anderen Geräte abgemeldet", "#gr-meldung");
}
const korbDatum = d => { const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(String(d)); return m ? `${m[3]}.${m[2]}.${m[1]} ${m[4]}` : String(d); };
const korbGroesse = b => { const n = Number(b) || 0; return n >= 1048576 ? `${komma((n / 1048576).toFixed(1))} MB` : `${Math.max(1, Math.round(n / 1024))} KB`; };
async function adminSenden(pfad, daten, erfolg, box = "#ad-meldung", wer = "", feld = "", einladung = false) {
  let r, d;
  try { r = await fetch(pfad, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(daten)}); d = await r.json().catch(() => ({})); }
  catch (e) { $(box).innerHTML = meldung(KEINE_VERBINDUNG); return; }
  const fehler = d.fehler || "Das ging nicht.", ziel = typeof feld === "function" ? feld(fehler) : feld;
  if (!r.ok) { if (ziel) formFehler($(box), fehler, {feld: $(ziel)}); else $(box).innerHTML = meldung(fehler); return; }
  const code = r.headers.get(CODE_KOPF);
  toast(d.hinweis ? `${erfolg}. ${d.hinweis}` : erfolg); await zeigen();
  if (code) codeBlatt(erfolg, wer, code, einladung);
}
const CODE_KOPF = "X-Zeiterfassung-Code";
function codeBlatt(titel, wer, code, einladung = false) {
  blatt(`<h3>${esc(titel)}</h3>${wer ? `<p class="hinweis">${esc(wer)}</p>` : ""}<p>${einladung ? "Einladungs-Code:" : "Einmal-Code für die Person:"}</p><p class="ad-code" id="ad-code"></p>
    ${einladung ? `<p>Adresse: <b id="ad-code-adresse"></b></p><p>${EINLADUNG_TEXT}</p>`
      : "<p>Sie braucht ihn beim nächsten Anmelden, spätestens in 72 Stunden. Danach hier noch einmal „Passwort zurücksetzen“. Nach dem Schließen zeigt die App den Einmal-Code nicht noch einmal.</p>"}
    <div class="knoepfe"><button type="button" class="prim" id="ad-code-kopieren" aria-label="Code kopieren">Kopieren</button><button type="button" id="ad-code-fertig">Fertig</button></div>`);
  $("#ad-code").textContent = code;
  if (einladung) $("#ad-code-adresse").textContent = new URL("neu", document.baseURI).href;
  $("#ad-code-kopieren").onclick = codeKopieren;
  $("#ad-code-fertig").onclick = blattZu;
  blattZuRueck = () => { $("#blatt-inh").replaceChildren(); return false; };
}
async function codeKopieren() {
  try { await navigator.clipboard.writeText($("#ad-code").textContent); toast("Code kopiert."); }
  catch (e) { getSelection().selectAllChildren($("#ad-code")); toast("Kopieren ging nicht. Der Code ist markiert, bitte selbst kopieren."); }
}
async function adminLoeschen(id, name) {
  if (await frage(`${name} löschen? Der Zugang verschwindet, die Daten liegen danach unter „Gelöschte Personen“.`, ZUGANG_LOESCHEN, true)) adminSenden("anmeldedienst/admin/loeschen", {id}, "Gelöscht");
}
async function adminPasswort(id, wer) { adminSenden("anmeldedienst/admin/passwort-zuruecksetzen", {id}, "Passwort zurückgesetzt", undefined, wer); }
async function adminSitzungenBeenden(id, name) {
  if (await frage(`${name} überall abmelden? Alle Browser und Apps dieser Person brauchen danach eine neue Anmeldung mit Passwort.`, "Überall abmelden", true)) adminSenden("anmeldedienst/admin/sitzungen-beenden", {id}, "Überall abgemeldet");
}
async function adminSperreAufheben(id, name) {
  if (await frage(`Anmeldesperre von ${name} aufheben?\n\n${ANMELDESPERRE_FOLGE}`, "Sperre aufheben")) adminSenden("anmeldedienst/admin/anmeldesperre-aufheben", {id}, "Sperre aufgehoben");
}
async function adminSperren(id, gesperrt) { adminSenden("anmeldedienst/admin/sperren", {id, gesperrt}, gesperrt ? "Gesperrt" : "Entsperrt"); }
async function adminMail(id, i) { adminSenden("anmeldedienst/admin/mail", {id, mail: $(`#ad-m-${i}`).value.trim().toLowerCase()}, "E-Mail-Adresse gespeichert", undefined, "", `#ad-m-${i}`); }
async function adminTestMail() { adminSenden("anmeldedienst/admin/test-mail", {}, "Test-Mail verschickt"); }
async function adminRolle(id, admin) { adminSenden("anmeldedienst/admin/rolle", {id, admin}, admin ? "Ist jetzt Admin" : "Admin-Recht genommen"); }
async function adminNeuAnlegen(offen, einladung) {
  adminSenden("anmeldedienst/admin/neu-anlegen", {offen, einladung}, offen ? "Neu anlegen ist frei" : einladung ? "Neu anlegen nur mit Einladung" : "Neu anlegen ist gesperrt");
}
async function adminEinladung() { adminSenden("anmeldedienst/admin/einladung", {}, "Einladungs-Code erzeugt", undefined, "", "", true); }
async function adminPasswortRegeln() {
  const regeln = {min: zahlFeld("#ad-pw-min")};
  for (const [k] of PW_ARTEN) regeln[k] = $(`#ad-pw-${k}`).checked;
  adminSenden("anmeldedienst/admin/passwort-regeln", regeln, "Passwort-Regeln gespeichert", undefined, "", "#ad-pw-min");
}
async function adminPapierkorbLeeren(name, datum) {
  if (await frage(`Person aus dem Papierkorb endgültig löschen?\n\nGelöscht am ${korbDatum(datum)}. Das lässt sich nicht rückgängig machen.`, "Person endgültig löschen", true)) adminSenden("anmeldedienst/admin/papierkorb/leeren", {name}, "Endgültig gelöscht");
}
async function adminPapierkorbZurueck(name, i) {
  const benutzer = ($(`#pk-b-${i}`).value || "").trim().toLowerCase();
  if (!benutzer) { formFehler($("#ad-meldung"), "Bitte einen Benutzernamen eingeben.", {feld: $(`#pk-b-${i}`)}); return; }
  adminSenden("anmeldedienst/admin/papierkorb/zurueck", {name, benutzer}, "Wiederhergestellt", undefined, benutzer);
}
const SYNC_GERAET_ADRESSE = "#/sync/geraet";   // Eintrag dieses Geräts auf der Seite Synchronisieren (dort Abschnitt SYNC_ZUM_GERAET)
const FASSUNG_FERN = "Windows-App, vom Handy bedient";   // freigegebene Oberfläche: Die Daten gehören dem Rechner, eine eigene Kennung hat das Handy hier nicht
function eigenesGeraetKarte(s) {
  const e = s?.dieses_geraet, anm = s?.server_anmeldung;
  const fassung = s?.fern ? FASSUNG_FERN : FASSUNG_NAMEN[s?.plattform || PLATTFORM] || FASSUNG_NAMEN.browser;
  const name = e?.eigener_name || (anm?.angemeldet && anm.geraet) || (e ? geraetName(e) : "");   // eigener Name (Seite Synchronisieren) vor dem Namen beim Server
  const id = !e ? "" : navWeg("sync") ? `<div class="zeile"><span>Geräte-ID</span><b>${esc(e.kurz)}</b></div>`
    : `<a class="zeile ziel" href="${SYNC_GERAET_ADRESSE}" aria-label="Geräte-ID ${esc(e.kurz)}: auf der Seite Synchronisieren zeigen"><span>Geräte-ID</span><b>${esc(e.kurz)}</b></a>`;
  return `<div class="card"><h2>Dieses Gerät</h2>
    ${id}${name ? `<div class="zeile"><span>Name</span><b>${esc(name)}</b></div>` : ""}
    <div class="zeile"><span>Fassung</span><b>${esc(fassung)}</b></div></div>`;
}
const GERAETE_LEER = "Anmeldung und Geräteliste gibt es nur, wenn die App über einen Server mit Anmeldung läuft.";   // A11: die Unterseite bleibt in der Liste
const umzugKarte = () => `<div class="card"><h2>${UMZUG_TITEL}</h2><p class="hinweis">Neues Handy, neuer Rechner oder Web-App: Synchronisieren oder Sicherung führt dich hin.</p>
  <div class="knoepfe"><button type="button" ${kl("umzugBlatt")}>Umzug starten</button></div></div>`;
async function einstGeraete() {
  const sync = await api("GET", "/abgleich").catch(() => null);
  const html = personKarte() + await geraeteKarte() + await adminKarte();
  return eigenesGeraetKarte(sync) + (html || `<div class="card">${leerHtml(GERAETE_LEER)}</div>`) + umzugKarte();
}
// ---- seiten/einstellungen_ueber.js ----
"use strict";
const FEHLER_HINWEIS = "Hier merkt sich die App die letzten " + FEHLER_MAX + " unerwarteten Fehler, nur auf diesem Gerät. Sie sendet nichts. Zeiten, Daten, Pfade, Adressen und zitierte Texte fallen vorher weg. Zum Melden eines Fehlers „Kopieren“ wählen und den Text weitergeben.";
const FEHLER_LEER = "Keine Fehler aufgezeichnet.", FEHLER_LEEREN_FRAGE = "Fehlerprotokoll leeren? Die Liste lässt sich danach nicht wiederherstellen.";
const UPDATE_JETZT_KNOPF = "Jetzt auf Update prüfen", UPDATE_AKTUELL = "Aktuell. Du hast die neueste Version.";
const UPDATE_GITHUB_FEHLT = "GitHub war nicht erreichbar. Bitte später noch einmal.", UPDATE_WEB_FEHLT = "Keine Verbindung. Bitte später noch einmal.";
const UPDATE_WEB_HINWEIS = "Die App holt neue Versionen von ihrer eigenen Adresse, nicht von GitHub.";
const UPDATE_WEB_PRIVAT = "In diesem Browser-Fenster lässt sich nicht nach Updates fragen (privater Modus?).";
const UPDATE_WEB_NEU = "Neue Version gefunden. Oben steht gleich „Neue Version bereit“; „Neu laden“ holt sie.";
const UPDATE_SERVER_ZIP = ZUTUN_RELEASE_DATEIEN[2];          // Server (Docker, nur Admins): die Zip im neuesten Release, nur als Link
let updateMitDienst = false;                                  // fragt der Dienst bei GitHub (Karte mit Schaltern) oder die Web-App ihre eigene Adresse?
async function einstUeber() {
  const u = await api("GET", "/update").catch(() => null);   // die Web-App ohne Datenordner kennt /update nicht
  einstBinden({"up-an": ["change", updateSchalten], "up-auto": ["change", updateAutoSchalten]});
  updateMitDienst = !!u?.verfuegbar;
  return `<div class="card"><h2>Version</h2>
    <div class="zeile"><span>Versionsnummer</span><b class="app-version">${esc(versionText(APP_VERSION) || "–")}</b></div>
    <div class="zeile"><span>Fassung</span><b>${esc(FASSUNG_NAMEN[PLATTFORM] || PLATTFORM)}</b></div></div>${updateKarte(u)}${fehlerKarte(fehlerListe())}`;
}
function updateKarte(u) {
  if (!u || !u.verfuegbar) return updateWebKarte();
  const selbst = u.art === "still" || u.art === "dialog";
  const stand = u.zuletzt ? `Zuletzt gefragt am ${esc(geraetSeit(u.zuletzt))}${u.neueste ? `, neueste Version ${esc(u.neueste)}` : ""}.` : "Noch nicht gefragt.";
  const neu = !u.neuer || (selbst && u.bereit) ? "" : selbst && u.auto && !u.fehler ? " Die App lädt die neue Version im Hintergrund."
    : " Es gibt eine neuere Version. Der Live-Stand zeigt den Hinweis unter „Zu tun“.";   // bereit: steht darunter; nach einem Fehler gilt der Hinweis
  const auto = !selbst ? "" : `<div class="zeile"><span>Updates automatisch installieren<br><small>lädt die neue Version von GitHub, prüft ihre Signatur und installiert sie beim nächsten Start</small></span><input type="checkbox" id="up-auto" ${u.auto ? "checked" : ""} aria-label="Updates automatisch installieren"></div>`;
  const bereit = !selbst || !u.bereit ? "" : `<p class="hinweis">Version ${esc(u.bereit)} ist geladen und geprüft. Sie wird beim nächsten Start installiert.</p>
    <div class="knoepfe"><button type="button" ${kl("updateInstallieren")}>Jetzt installieren</button></div>`;
  return `<div class="card"><h2>Neue Version</h2>
    <div class="zeile"><span>Nach einer neuen Version fragen<br><small>bei GitHub, ${selbst ? "täglich, solange Updates automatisch installiert werden, sonst alle 30 Tage" : "alle 30 Tage, ohne Download"}; diese Version: ${esc(versionText(u.eigene))}</small></span><input type="checkbox" id="up-an" ${u.an ? "checked" : ""} aria-label="Nach einer neuen Version fragen"></div>
    ${auto}<p class="hinweis">${stand}${neu}</p>${bereit}<div id="up-fehler">${u.fehler ? meldung(u.fehler) : ""}</div>${updateErlaubnisHinweis(u)}${updateJetztHtml()}</div>`;
}
function updateWebKarte() {
  if (!MIT_VERSIONSPRUEFUNG.includes(PLATTFORM)) return "";
  return `<div class="card"><h2>Neue Version</h2><p class="hinweis">${UPDATE_WEB_HINWEIS}</p>${updateJetztHtml()}</div>`;
}
function updateJetztHtml() {
  return `<div id="up-ergebnis" role="status"></div><div class="knoepfe"><button type="button" ${kl("updateJetzt")}>${UPDATE_JETZT_KNOPF}</button></div>`;
}
async function updateJetzt() {
  let html;
  if (updateMitDienst) {
    try { html = updateGithubErgebnis(await api("POST", "/update/pruefen", {})); await zeigen(); }
    catch (e) { html = meldung(e.message); }
  } else {
    try { html = updateWebErgebnis(await versionJetzt()); }
    catch (e) { html = meldung(e.message === OHNE_DIENST_SKRIPT ? UPDATE_WEB_PRIVAT : UPDATE_WEB_FEHLT); }
  }
  const ziel = $("#up-ergebnis");
  if (ziel) ziel.innerHTML = html;
}
const updateWebErgebnis = neu => `<p class="hinweis">${neu ? UPDATE_WEB_NEU : UPDATE_AKTUELL}</p>`;
function updateGithubErgebnis(r) {
  if (r.ergebnis === "aktuell") return `<p class="hinweis">${UPDATE_AKTUELL}</p>`;
  if (r.ergebnis !== "neu") return meldung(UPDATE_GITHUB_FEHLT);
  if (r.art === "link") return `<p class="hinweis"><a href="${UPDATE_SERVER_ZIP}" target="_blank" rel="noopener">Jetzt aktualisieren</a></p>`;
  return `<p class="hinweis">Version ${esc(versionText(r.neueste))} verfügbar.</p>`;
}
async function updateSchalten(feld) {
  const an = feld.checked;
  try { await api("PUT", "/update", {an}); toast(an ? "Update-Prüfung an." : "Update-Prüfung aus."); zeigen(); }
  catch (e) { feld.checked = !an; kastenFehler($("#up-fehler"), e.message); }
}
async function updateAutoSchalten(feld) {
  const auto = feld.checked;
  try { await api("PUT", "/update", {auto}); toast(auto ? "Updates werden automatisch installiert." : "Updates nur mit Hinweis."); zeigen(); }
  catch (e) { feld.checked = !auto; kastenFehler($("#up-fehler"), e.message); }
}
async function updateInstallieren() {
  try {
    const r = await api("POST", "/update/installieren", {});
    if (r.huelle) window.ZeiterfassungHuelle?.updateInstallieren?.();
    else toast("Die App beendet sich und startet gleich in der neuen Version.");
  } catch (e) { kastenFehler($("#up-fehler"), e.message); }
}
function fehlerKarte(liste) {
  return `<div class="card" id="fehler-karte"><h2>Fehlerprotokoll</h2><p class="hinweis">${FEHLER_HINWEIS}</p>
    ${liste.length ? `<div id="fehler-liste">${liste.map(fehlerZeile).join("")}</div>
    <div class="knoepfe"><button ${kl("fehlerKopieren")}>Kopieren</button><button ${kl("fehlerLeeren")}>Leeren</button></div>` : `<p class="leer">${FEHLER_LEER}</p>`}</div>`;
}
function fehlerZeile(f) {
  return `<div class="zeile"><span class="bez">${esc(f.text)}<small>${esc(zeitpunktText(f.zeit))} · Seite ${esc(NAMEN[f.seite] || f.seite || "–")} · Version ${esc(versionText(f.version) || "–")} · ${esc(FASSUNG_NAMEN[f.fassung] || f.fassung)}</small></span></div>`;
}
const fehlerText = liste => liste.map(f => [zeitpunktText(f.zeit), f.seite, f.text, versionText(f.version), f.fassung].join(" · ")).join("\n");
async function fehlerKopieren() {
  try { await navigator.clipboard.writeText(fehlerText(fehlerListe())); toast("Fehlerprotokoll kopiert."); }
  catch (e) { getSelection().selectAllChildren($("#fehler-liste")); toast("Kopieren ging nicht. Die Liste ist markiert, bitte selbst kopieren."); }
}
async function fehlerLeeren() {
  if (!await frage(FEHLER_LEEREN_FRAGE, "Protokoll leeren", true)) return;
  speicher.s(FEHLER_SPEICHER, "[]"); toast("Fehlerprotokoll geleert."); zeigen();
}
// ---- seiten/tag.js ----
"use strict";
const TAG_WOCHENTAG = {Mo: "Montag", Di: "Dienstag", Mi: "Mittwoch", Do: "Donnerstag", Fr: "Freitag", Sa: "Samstag", So: "Sonntag"};
async function seiteTag() {
  const d = zeitAnkommen(), [kj, kw] = kwJahr(isoZuDatum(d)), bearbeiten = zeitParameter(hashTeile(), zeitHeuteIso()).bearbeiten;
  const [w, verlauf] = await Promise.all([api("GET", `/woche/${kj}/${kw}`), gleitzeitVerlauf("tag", d)]);   // Verlauf: letzte 10 Tage (Wunsch 25.11.2026)
  window.monatDaten = {tage: w.tage}; window.famAktiv = w.familientage_aktiv;   // tagBearbeiten liest den Tag von hier
  window.nachher = () => { zeitSpalte(); eintraegeBinden(d); tagLaufend(); gzVerlaufEinpassen(); if (bearbeiten) zeitBearbeitenOeffnen(d); };
  const t = w.tage.find(z => z.datum === d), heuteIso = zeitHeuteIso(), istHeute = d === heuteIso;
  const titel = istHeute ? "Heute" : TAG_WOCHENTAG[t.wt] || t.wt;
  tagLiveStand = {t, titel, einzeln: true};
  const stempel = istHeute ? `<button${md("stempel")} ${kl("stempelBlatt")}>Stempeluhr</button>` : "";
  const leer = zeitLeerHtml([t], d, heuteIso, stempel);
  const alt = alterTagHinweis(t) ? `<div class="fehler kein-werktag-karte" role="status"><p>${alterTagHinweis(t)}</p><button class="prim" ${kl("zeitBearbeitenOeffnen", d)}>${ALTER_TAG_KNOPF}</button></div>` : "";
  const knoepfe = zeitDaneben() ? "" : `<div class="knoepfe" id="tag-knoepfe"><button class="prim" ${kl("tagBearbeiten", d)}>Bearbeiten</button>${stempel}</div>`;
  return `${kopfHtml("tag", `${t.wt} ${d.slice(8)}.${d.slice(5, 7)}.${d.slice(0, 4)}`, "t-kal", d)}
    ${leer}${alt}<div id="tag-karte">${tagKarteHtml(t, saldoKlasse, titel)}</div>
    <div class="card" id="tag-eintraege">${tagHatEintrag(t) ? tagZeileHtml(t, heuteIso, saldoKlasse, true) : ""}${tagEintraegeHtml(t)}<div id="tag-laufend"></div>${pausenleisteHtml(t.pausen)}${eintragNeuHtml(d)}</div>${knoepfe}${verlauf}`;
}
// ---- seiten/sondertage.js ----
"use strict";
const LIMIT_WEG = "#/einstellungen/arbeitszeit";                 // mit „/<Jahr>“: die Einstellungen öffnen im Jahr der Seite
const STAND_WEG = "#/einstellungen/person";
const FREIZEIT_LISTE_MAX = 20;                                    // so viele Tage je Liste sofort, der Rest hinter „Alle zeigen“
const FREIZEIT_LEER = {geleistet: "Noch keine Arbeit an freien Tagen.", genommen: "Noch kein Freizeitausgleich genommen."};
function sondertageKarten(u) {
  const start = u.kind_krank_start ? `<p class="hinweis">davon ${u.kind_krank_start} aus Startwerten</p>` : "";
  const voll = u.kind_krank_rest === 0 ? `<p class="hinweis">Das Limit für ${jahr} ist erreicht.</p>` : "";
  return [modulAn("sonderurlaub") ? karteMitTitel("so-urlaub-t", `Sonderurlaub ${jahr}`, `${wertZeile("Verbraucht", u.sonderurlaub)}
      <p class="hinweis">Sonderurlaub trägst du am Tag unter „Mehr“ ein oder planst ihn unter Urlaub.</p>`, {mehr: md("sonderurlaub")}) : "",
    modulAn("kind_krank") ? karteMitTitel("so-kind-t", `Kind krank ${jahr}`, `${wertZeile("Verbraucht", u.kind_krank)}${start}
      ${wertZeile("Verfügbar", `noch ${u.kind_krank_rest} von ${u.kind_krank_max}`, u.kind_krank_rest === 0 ? "rot" : "")}${voll}
      <div class="knoepfe"><a class="btn" href="${LIMIT_WEG}/${jahr}">Limit ändern</a></div>`, {mehr: md("kind_krank")}) : "", befreitKarte(u)].join("");
}
const befreitKarte = u => !modulAn("dienstbefreiung") ? "" : karteMitTitel("so-befreit-t", `${BEFREIT_NAME} ${jahr}`, `${wertZeile("Ganze Tage", u.dienstbefreiung)}
    ${wertZeile("Stundenweise", `${zeitText(u.befreit_min)} an ${anzahl(u.befreit_tage, "Tag", "Tagen")}`)}
    <p class="hinweis">Einen ganzen Tag trägst du am Tag unter „Mehr“ ein, Stunden (z. B. Feuerwehreinsatz, Ehrenamt) im Feld „${BEFREIT_NAME}“ bei den Zeiten. Es gibt kein Limit.</p>`, {mehr: md("dienstbefreiung")});
const freizeitTabelle = (zeilen, name) => tabelleHtml(["Tag", "Dauer"], zeilen.map(z => `<tr><td>${esc(z.text)}</td><td>${esc(z.dauer)}</td></tr>`).join(""), {label: name});
function freizeitListe(f, art, titel) {
  const zeilen = f[art], kopf = `<h3 class="unter" id="so-frei-${art}">${titel}</h3>`;
  if (!zeilen.length) return `${kopf}${leerHtml(FREIZEIT_LEER[art], "p")}`;
  const rest = zeilen.slice(FREIZEIT_LISTE_MAX);
  return `${kopf}${wertZeile("Summe", esc(f[art + "_summe"]))}${freizeitTabelle(zeilen.slice(0, FREIZEIT_LISTE_MAX), titel)}
    ${rest.length ? `<details class="auf"><summary>Alle zeigen (${rest.length} weitere)</summary>${freizeitTabelle(rest, `${titel}, weitere`)}</details>` : ""}`;
}
function freizeitKarte(f) {
  return karteMitTitel("so-frei-t", "Freizeitkonto", `${wertZeile("Verfügbar (heute)", freizeitStand(f.verfuegbar_min, f.verfuegbar))}
    ${wertZeile("Startsaldo", esc(f.start))}
    <div class="knoepfe"><a class="btn" href="${STAND_WEG}">Stand festlegen</a></div>
    <p class="hinweis">Arbeit an Samstagen, Sonntagen und Feiertagen kommt aufs Freizeitkonto. Abbauen kannst du es mit der Art „Freizeitausgleich“. Die Listen zeigen alles seit Beginn der Erfassung.</p>
    ${freizeitListe(f, "geleistet", "Geleistet")}${freizeitListe(f, "genommen", "Genommen")}`, {klasse: "freizeitkonto", mehr: md("freizeit")});
}
async function seiteSondertage() {
  const frei = modulAn("freizeit");
  const [u, f] = await Promise.all([api("GET", `/urlaub/${jahr}`), frei ? api("GET", "/freizeit/verlauf") : null]);
  const paar = sondertageKarten(u);
  const vor = u.vor_erfassung_ab && paar ? karteMitTitel("so-vor-t", `Sondertage ${esc(jahr)}`, vorErfassungHtml(u.vor_erfassung_ab)) : "";
  return vor + (paar && !vor ? `<div class="gitter paar">${paar}</div>` : "") + (frei ? freizeitKarte(f) : "");
}
// ---- seiten/monatsnachweis.js ----
"use strict";
const NACHWEIS_ZEITEN = "ho_nachweis_zeiten";                     // Schalter je Gerät (Speicher), ab Werk aus
const NACHWEIS_ANGABEN = [["name", "Name"], ["arbeitgeber", "Arbeitgeber"], ["personalnummer", "Personalnummer"]];        // dokument.NACHWEIS_ANGABEN
const NACHWEIS_ORT_DATUM = "Ort, Datum", NACHWEIS_UNTERSCHRIFT = "Unterschrift", NACHWEIS_VORGESETZT = "Vorgesetzter/Vorgesetzte";   // dokument.NACHWEIS_…
const NACHWEIS_DATUM_WAHL = [["", "leer (von Hand)"], ["heute", "heute"], ["letzter", "letzter Arbeitstag"], ["eigen", "eigenes Datum"]];   // db.NACHWEIS_WAHL, dazu „eigen“
const NACHWEIS_TEXT_MAX = 80;
const NACHWEIS_VORMONAT_BIS_TAG = 10;                              // bis zu diesem Tag des Monats öffnet der Nachweis ohne Monat den offenen Vormonat
const NACHWEIS_ERINNERUNG = /^monatsnachweis-(\d{4})-(\d{2})$/;     // Kennung der Erinnerung in „Zu tun“ (zutun._monatsnachweis), trägt den Vormonat
const NACHWEIS_SUMMEN_TAGE = [["Erholungsurlaub (Tage)", "urlaub"], ["Angesparter Urlaub (Tage)", "angespart"], ["Gleittage", "gleittage"], ["Freizeitausgleich (Tage)", "freizeit"], ["Dienstbefreiung (Tage)", "dienstbefreiung"]];                                         // wie db.NACHWEIS_MAX
let nachweisEinmal = {monat: "", name: null, datum: "", eigen: false, offen: {}};
function nachweisZeitenSchalten(an) { speicher.s(NACHWEIS_ZEITEN, an ? "1" : ""); zeigen(); }
function nachweisMonatWaehlen(w) { if (w) location.hash = `#/monatsnachweis/${+w.slice(0, 4)}/${+w.slice(5, 7)}`; }
function nachweisNachbar(j, m, r) { const d = new Date(j, m - 1 + r, 1, 12); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`; }
const nachweisKopfAktionen = (j, m) => ({blaettern: r => kl("nachweisMonatWaehlen", nachweisNachbar(j, m, r)), heute: "nachweisHeute", datum: "nachweisMonatWaehlen"});
function nachweisHeute() {
  const ziel = "#/monatsnachweis/" + heute.getFullYear() + "/" + (heute.getMonth() + 1);
  if (location.hash === ziel) zeigen(); else location.hash = ziel;
}
async function nachweisStartMonat() {
  const heuteIso = zeitHeuteIso();
  if (+heuteIso.slice(8) > NACHWEIS_VORMONAT_BIS_TAG) return heuteIso;
  const offen = zutunSichtbar(await zutunLaden()).map(e => NACHWEIS_ERINNERUNG.exec(e.id)).find(Boolean);
  return offen ? [offen[1], offen[2], "01"].join("-") : heuteIso;
}
function nachweisAbfrage() {
  const q = new URLSearchParams();
  if (nachweisEinmal.name !== null) q.set("name", nachweisEinmal.name);
  if (nachweisEinmal.eigen) q.set("datum", nachweisEinmal.datum);    // eigenes Datum noch leer: Linie zum Ausfüllen
  for (const [k, v] of Object.entries(nachweisEinmal.offen)) if (!q.has(k)) q.set(k, v);
  const text = q.toString();
  return text ? "?" + text : "";
}
function nachweisLinksSetzen() {
  for (const a of document.querySelectorAll('a.btn[href^="api/monatsnachweis/"]')) a.setAttribute("href", a.getAttribute("href").split("?")[0] + nachweisAbfrage());
}
async function nachweisUnterschrift(wert, e) {
  const feld = e.dataset.feld;
  if (feld === "name" || feld === "eigen" || (feld === "datum" && wert === "eigen")) {
    if (feld === "name") nachweisEinmal.name = wert;
    else if (feld === "eigen") nachweisEinmal.datum = wert;
    else nachweisEinmal.eigen = true;
    nachweisLinksSetzen();
  } else {
    const neu = feld === "zweite" ? (wert ? "1" : "") : wert;
    if (feld === "datum") nachweisEinmal.eigen = false;
    nachweisEinmal.offen[feld] = neu;
    nachweisLinksSetzen();
    try { await api("PUT", "/nachweiskopf", {[feld]: neu}); }
    catch (x) { formFehler($("#mn-u-fehler"), x.message, {feld: e}); return; }
    delete nachweisEinmal.offen[feld];
    nachweisLinksSetzen();
  }
  await zeigen();
  document.getElementById(e.id)?.focus();
}
function nachweisUnterschriftKarte(kopf) {
  const wahl = nachweisEinmal.eigen ? "eigen" : kopf.datum || "", zweite = kopf.zweite === "1";
  const text = (id, feld, name, wert, hilfe, auto = "off") => `<label for="${id}">${name}</label><input type="text" id="${id}" data-feld="${feld}" data-wechsel="nachweisUnterschrift" maxlength="${NACHWEIS_TEXT_MAX}" autocomplete="${auto}" value="${esc(wert)}"${hilfe ? ` aria-describedby="${id}-h"` : ""}>${hilfe ? `<p class="hinweis" id="${id}-h">${hilfe}</p>` : ""}`;
  return `<section class="card keindruck" aria-labelledby="mn-u-titel"><h2 id="mn-u-titel">Unterschrift</h2>
    ${text("mn-u-ort", "ort", "Ort", kopf.ort || "", "steht vor dem Datum; gemerkt für alle Nachweise", "address-level2")}
    <label for="mn-u-datum">Datum</label><select id="mn-u-datum" data-feld="datum" data-wechsel="nachweisUnterschrift">${NACHWEIS_DATUM_WAHL.map(([w, n]) => `<option value="${w}"${w === wahl ? " selected" : ""}>${n}</option>`).join("")}</select>
    ${wahl === "eigen" ? `<label for="mn-u-eigen">Eigenes Datum</label><input type="date" id="mn-u-eigen" data-feld="eigen" data-wechsel="nachweisUnterschrift" min="1970-01-01" max="2200-12-31" value="${esc(nachweisEinmal.datum)}" aria-describedby="mn-u-eigen-h"><p class="hinweis" id="mn-u-eigen-h">nur für diesen Nachweis</p>` : ""}
    ${text("mn-u-name", "name", "Name unter der Unterschrift", nachweisEinmal.name ?? kopf.name ?? "", "nur für diesen Nachweis; steht in Großbuchstaben unter der Linie", "name")}
    <div class="zeile"><span><span id="mn-u-zweite-n">Zweite Unterschrift</span><br><small id="mn-u-zweite-h">für ${NACHWEIS_VORGESETZT}</small></span>
      <input type="checkbox" id="mn-u-zweite" data-feld="zweite" data-wechsel="nachweisUnterschrift" aria-labelledby="mn-u-zweite-n" aria-describedby="mn-u-zweite-h"${zweite ? " checked" : ""}></div>
    ${zweite ? text("mn-u-vorgesetzt", "vorgesetzt", `Name ${NACHWEIS_VORGESETZT}`, kopf.vorgesetzt || "", "darf leer bleiben") : ""}
    <div id="mn-u-fehler"></div></section>`;
}
function nachweisWahl(j, m, mz, kopfLeer) {
  const pfad = `api/monatsnachweis/${j}/${m}${mz ? "/mit-zeiten" : ""}`, titel = `Monatsnachweis ${MONATE[m - 1]} ${j}`, q = nachweisAbfrage();
  const knoepfe = [["PDF", "pdf", "ex_pdf"], ["Word", "docx", "ex_office"]].filter(([, , mod]) => modulAn(mod));
  return `<section class="card keindruck" aria-labelledby="mn-titel"><h2 id="mn-titel">Monatsnachweis</h2>
    <div class="zeile"><span><span id="mn-zeiten-n">mit Beginn und Ende</span><br><small id="mn-zeiten-h">nimmt Kommen, Gehen und Pause dazu</small></span>
      <input type="checkbox" id="mn-zeiten" aria-labelledby="mn-zeiten-n" aria-describedby="mn-zeiten-h" data-wechsel="nachweisZeitenSchalten"${mz ? " checked" : ""}></div>
    ${kopfLeer ? `<p class="hinweis">Name, Arbeitgeber und Personalnummer trägst du unter <a href="#/einstellungen/person">${esc(weg("einstellungen", "person"))}</a> ein.</p>` : ""}
    ${knoepfe.length ? `<div class="knoepfe">${knoepfe.map(([n, e], i) => `<a class="btn${i ? "" : " prim"}" href="${esc(`${pfad}.${e}${q}`)}" aria-label="${esc(`${titel} als ${n}`)}">${n}</a>`).join("")}</div>` : ""}</section>`;
}
function nachweisUnterschriften(u) {
  const spalte = (oben, klein, name) => `<div class="nu-spalte"><span class="nu-wert">${esc(oben)}</span><small>${klein}</small><b>${esc(name)}</b></div>`;
  return `<div class="nachweis-unterschrift${u.zweite ? " drei" : ""}" role="group" aria-label="Unterschrift">${spalte(u.ort_datum, NACHWEIS_ORT_DATUM, "")}${spalte("", NACHWEIS_UNTERSCHRIFT, u.name)}${u.zweite ? spalte("", NACHWEIS_VORGESETZT, u.vorgesetzt) : ""}</div>`;
}
function nachweisVorschau(n, mz) {
  const spalten = mz ? ["Tag", "Kommen", "Gehen", "Pause", "Stunden", "Anmerkung"] : ["Tag", "Stunden", "Anmerkung"];   // dokument.NACHWEIS_SPALTEN(_ZEITEN)
  const zeile = (t, name, z) => `<tr${t.frei ? ' class="frei"' : ""}><td>${name}</td>${mz ? `<td>${esc(z.kommen)}</td><td class="geh">${esc(z.gehen)}</td><td>${esc(z.pause)}</td>` : ""}<td>${esc(z.stunden)}</td><td class="anm">${esc(z.anmerkung)}</td></tr>`;
  const tag = t => mz && t.bloecke?.length ? t.bloecke.map((b, i) => zeile(t, i ? "" : `${+t.tag}. ${esc(t.wt)}`, b)).join("") : zeile(t, `${+t.tag}. ${esc(t.wt)}`, t);
  const s = n.summe, summen = [["Arbeitsstunden gesamt", s.stunden], ...NACHWEIS_SUMMEN_TAGE.filter(([, k]) => s[k] > 0 && modulAn(k)).map(([t, k]) => [t, s[k]]),
    ...(s.befreit_min > 0 && modulAn("dienstbefreiung") ? [["Dienstbefreiung stundenweise (Stunden)", s.befreit]] : [])];   // wie dokument.NACHWEIS_SUMMEN
  const tabelle = (name, kopf, zeilen, extra = "") => tabelleHtml(kopf.map(k => [k, k === "Anmerkung" || k === "Wert" ? ' class="anm"' : ""]), zeilen, {klasse: "nachweis" + extra, label: esc(name)});
  return `<section class="card" aria-labelledby="mn-vorschau"><h2 id="mn-vorschau">Vorschau</h2>
    <h3 class="nachweis-titel">Monatsnachweis ${MONATE[n.monat - 1]} ${n.jahr}</h3><p class="nachweis-datum">Erstellt am ${pad(heute.getDate())}.${pad(heute.getMonth() + 1)}.${heute.getFullYear()}</p>
    ${tabelle("Angaben", ["Angabe", "Wert"], NACHWEIS_ANGABEN.map(([k, t]) => `<tr><td>${t}</td><td class="anm">${esc(n.kopf[k])}</td></tr>`).join(""))}
    ${tabelle(`Tage ${MONATE[n.monat - 1]} ${n.jahr}`, spalten, n.tage.map(tag).join(""), mz ? " mit-zeiten" : "")}
    ${tabelle("Summen", ["Summe", "Wert"], summen.map(([t, w]) => `<tr><td>${t}</td><td class="anm">${esc(w)}</td></tr>`).join(""))}
    ${nachweisUnterschriften(n.unterschrift)}</section>`;
}
async function seiteMonatsnachweis() {
  const teile = hashTeile(), von = zeitParameter(teile, teile.length > 1 ? zeitHeuteIso() : await nachweisStartMonat()).von, j = +von.slice(0, 4), m = +von.slice(5, 7), mz = speicher.l(NACHWEIS_ZEITEN, "") === "1";
  if (nachweisEinmal.monat !== `${j}-${m}`) nachweisEinmal = {monat: `${j}-${m}`, name: null, datum: "", eigen: false, offen: {}};
  const [{monate}, n, kopf] = await Promise.all([api("GET", "/zeitraeume"), api("GET", `/monatsnachweis/${j}/${m}${nachweisAbfrage()}`), api("GET", "/nachweiskopf")]);
  const wahl = kopfHtml("monat", `${MONATE[m - 1]} ${j}`, "mn-kal", `${j}-${pad(m)}-01`, nachweisKopfAktionen(j, m)) + nachweisWahl(j, m, mz, NACHWEIS_ANGABEN.every(([k]) => !kopf[k]));
  if (!monate.includes(`${j}-${pad(m)}`)) return wahl + `<section class="card">${leerHtml("Noch keine Einträge in diesem Monat.")}<div class="knoepfe"><a class="btn prim" href="#/monat/${j}/${m}">Tag eintragen</a></div></section>`;
  return wahl + nachweisUnterschriftKarte(kopf) + nachweisVorschau(n, mz);
}
// ---- seiten/suche.js ----
"use strict";
const SUCHE_ARBEITSTAG = "arbeitstag";                                  // wie suche.ARBEITSTAG im Kern: die Art „" (gewöhnlicher Arbeitstag)
const SUCHE_TEXT_MAX = 100;                                             // wie suche.TEXT_MAX
const SUCHE_ORTE = [["", "Alle"], ["ho", "Homeoffice"], ["dst", "Büro"]];
const SUCHE_START = "Suchtext eingeben oder Filter wählen, die Suche startet von selbst. Hast du Von oder Bis selbst geändert, tippe „Suchen“.";
const SUCHE_LEER = "Keine Tage gefunden. Ändere den Suchtext, die Filter oder den Zeitraum.";
const SUCHE_LEER_ZEITRAUM = "Keine Tage im Zeitraum {von}–{bis}. Ändere den Suchtext oder die Filter oder such in allen Jahren.";
const SUCHE_ALLE_JAHRE = "In allen Jahren suchen";
const SUCHE_ZEITRAEUME = [["jahr", "Dieses Jahr"], ["zwoelf", "Letzte 12 Monate"], ["alle", "Alle Jahre"]];
const SUCHE_ZEITRAUM_VORGABE = "zwoelf", SUCHE_ALLE = "alle";
const SUCHE_TIPP_MS = 400;                                              // Pause beim Tippen, nach der die Suche von selbst startet
const SUCHE_ISO = /^\d{4}-\d{2}-\d{2}$/;                                // nur so wird ein Datum Teil von data-d und der Adresse des Tages
let suchWahl = null, suchErgebnis = null, suchAdresse = "";
let suchTimer = 0, suchNr = 0;
function sucheZeitraum(k) {
  const j = heute.getFullYear(), m = heute.getMonth(), jahresende = `${j}-12-31`;
  if (k === SUCHE_ALLE) return {von: "", bis: ""};
  if (k !== SUCHE_ZEITRAUM_VORGABE) return {von: `${j}-01-01`, bis: jahresende};
  const von = new Date(j - 1, m, Math.min(heute.getDate(), new Date(j - 1, m + 1, 0).getDate()) + 1);
  return {von: `${von.getFullYear()}-${pad(von.getMonth() + 1)}-${pad(von.getDate())}`, bis: jahresende};
}
const sucheVorgabe = () => ({text: "", art: "", ort: "", zeitraum: SUCHE_ZEITRAUM_VORGABE, ...sucheZeitraum(SUCHE_ZEITRAUM_VORGABE)});

const sucheAuswahl = (id, paare, gewaehlt) => `<select id="${id}">${paare.map(([w, t]) => `<option value="${w}"${w === gewaehlt ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
const sucheArten = () => [["", "Alle Arten"], [SUCHE_ARBEITSTAG, "Arbeitstag"], ...Object.entries(ARTEN).filter(([k]) => k && artAn(k))];
function sucheTag(t) {
  const datum = SUCHE_ISO.test(t.datum) ? t.datum : "";
  return {datum, tag: datum ? +datum.slice(8) : "", wt: String(t.datum_text || "").split(" ")[0], ho: String(t.ho || ""), dst: String(t.dst || ""),
    art: Object.hasOwn(ARTEN, t.art) ? t.art : "", notiz: t.notiz || "", ist_soll_min: Number.isInteger(t.gesamt_min) && t.gesamt_min > 0 ? t.gesamt_min : 0,
    befreit: String(t.befreit || ""), befreit_min: Number.isInteger(t.befreit_min) && t.befreit_min > 0 ? t.befreit_min : 0};
}
const sucheMonat = datum => datum ? `${MONATE[+datum.slice(5, 7) - 1]} ${datum.slice(0, 4)}` : "";
function sucheZeilen(treffer) {
  let vorher = null;
  return treffer.map(sucheTag).map(z => {
    const m = sucheMonat(z.datum), kopf = m && m !== vorher ? `<div class="kw"><span>${m}</span></div>` : "";
    vorher = m;
    return kopf + tagZeileHtml(z, "", saldoKlasse);
  }).join("");
}
function sucheErgebnisHtml(e) {
  if (!e.anzahl) return sucheLeerHtml(...sucheLeerText(suchWahl));
  const mehr = e.mehr ? `<p class="hinweis">Gezeigt sind die neuesten ${e.treffer.length}. Grenze den Zeitraum ein, um die übrigen zu sehen.</p>` : "";
  return `<section class="card" aria-labelledby="s-zahl"><h2 id="s-zahl">${e.anzahl === 1 ? "1 Tag" : `${e.anzahl} Tage`} gefunden</h2>${sucheZeilen(e.treffer)}${mehr}</section>`;
}
const sucheLeerHtml = (text, knopf = false) => `<div class="card leer">${sym("suche")}<p>${text}</p>${knopf ? `<button type="button" id="s-alle">${SUCHE_ALLE_JAHRE}</button>` : ""}</div>`;
function sucheLeerText(w) {
  if (!w || w.zeitraum === SUCHE_ALLE || !w.von || !w.bis) return [SUCHE_LEER, !!w && w.zeitraum !== SUCHE_ALLE];
  return [SUCHE_LEER_ZEITRAUM.replace("{von}", esc(de(w.von))).replace("{bis}", esc(de(w.bis))), true];
}
const sucheKarte = inhalt => `<div class="card">${inhalt}</div>`;
function sucheAdressText() {
  try { return decodeURIComponent(hashTeile().slice(1).join("/")).trim().slice(0, SUCHE_TEXT_MAX); } catch (e) { return ""; }
}
async function seiteSuche() {
  const adresse = sucheAdressText(), neu = adresse && adresse !== suchAdresse;
  if (!adresse) suchAdresse = "";
  if (neu) { suchWahl = {...sucheVorgabe(), text: adresse}; suchErgebnis = null; }
  suchWahl ??= sucheVorgabe();
  const w = suchWahl;
  window.nachher = () => {
    const feld = $("#s-text");
    if (feld) { feld.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); sucheStarten(); } }; feld.oninput = sucheNachPause; }
    if ($("#s-art")) $("#s-art").onchange = sucheStarten;
    for (const id of ["s-von", "s-bis"]) if ($("#" + id)) $("#" + id).onchange = () => sucheZeitraumMarkieren("");
    if ($("#s-ort")) { artBinden("s-ort"); $("#s-ort").onclick = e => { if (e.target.closest("button")) sucheStarten(); }; }
    if ($("#s-zeitraum")) $("#s-zeitraum").onclick = e => { const b = e.target.closest("button"); if (b) sucheZeitraumWaehlen(b.dataset.v); };
    if ($("#s-ergebnis")) $("#s-ergebnis").onclick = e => { if (e.target.closest("#s-alle")) sucheZeitraumWaehlen(SUCHE_ALLE); };
    zeitTagSprung();
    if (neu) { suchAdresse = adresse; sucheStarten(); }       // erst hier merken: Eine überholte Seite (zeigen) kommt nie bis nachher
  };
  return `<div class="card suche"><h2>Tage suchen</h2>
    <label for="s-text">Text in der Notiz</label><input id="s-text" type="search" maxlength="${SUCHE_TEXT_MAX}" value="${esc(w.text)}" autocomplete="off">
    <label for="s-art">Art</label>${sucheAuswahl("s-art", sucheArten(), w.art)}
    ${einOrt() ? "" : `<label id="s-ort-titel">Ort</label>${segHtml(SUCHE_ORTE, w.ort, {id: "s-ort", beschriftet: "s-ort-titel"})}`}
    <label id="s-zeitraum-titel">Zeitraum</label>${segHtml(SUCHE_ZEITRAEUME, w.zeitraum, {id: "s-zeitraum", beschriftet: "s-zeitraum-titel"})}
    <div class="reihe"><div><label for="s-von">Von</label><input id="s-von" type="date" ${ZEIT_KAL_GRENZEN} value="${esc(w.von)}"></div>
      <div><label for="s-bis">Bis</label><input id="s-bis" type="date" ${ZEIT_KAL_GRENZEN} value="${esc(w.bis)}"></div></div>
    <div class="knoepfe"><button type="button" class="prim" ${kl("sucheStarten")}>Suchen</button></div></div>
    <div id="s-ergebnis" aria-live="polite">${suchErgebnis ? sucheErgebnisHtml(suchErgebnis) : sucheLeerHtml(SUCHE_START)}</div>`;
}
function sucheZeigen(html) {
  const ziel = $("#s-ergebnis");
  ziel.innerHTML = html; beschriften(ziel); zeitTagSprung();
}
function sucheZeitraumMarkieren(k) {
  document.querySelectorAll("#s-zeitraum button").forEach(b => { b.classList.toggle("on", b.dataset.v === k); b.setAttribute("aria-pressed", b.dataset.v === k); });
}
function sucheZeitraumWaehlen(k) {
  const z = sucheZeitraum(k);
  $("#s-von").value = z.von; $("#s-bis").value = z.bis; sucheZeitraumMarkieren(k);
  sucheStarten();
}
function sucheNachPause() {
  clearTimeout(suchTimer);
  suchTimer = setTimeout(() => { if ($("#s-text")) sucheStarten(); }, SUCHE_TIPP_MS);
}
function sucheAbfrage(w) {
  const grenzen = {...w, von: w.von || `${ZEIT_JAHR_MIN}-01-01`, bis: w.bis || `${ZEIT_JAHR_MAX}-12-31`};
  return new URLSearchParams(Object.entries(grenzen).filter(([k, v]) => v && k !== "zeitraum"));
}
async function sucheStarten() {
  clearTimeout(suchTimer);
  const feld = id => $("#" + id).value, nr = ++suchNr;
  suchWahl = {text: feld("s-text").trim(), art: feld("s-art"), ort: einOrt() ? "" : $("#s-ort button.on")?.dataset.v ?? "", von: feld("s-von"), bis: feld("s-bis"),
    zeitraum: $("#s-zeitraum button.on")?.dataset.v ?? ""};
  const abfrage = sucheAbfrage(suchWahl);
  sucheZeigen(sucheKarte(`<div class="lade klein" role="status" aria-busy="true" aria-label="Sucht …"></div>`));
  try {
    const antwort = await api("GET", "/suche?" + abfrage);
    if (nr !== suchNr || !$("#s-ergebnis")) return;
    suchErgebnis = antwort; sucheZeigen(sucheErgebnisHtml(suchErgebnis));
  } catch (e) {
    if (nr !== suchNr || !$("#s-ergebnis")) return;
    suchErgebnis = null;
    sucheZeigen(sucheKarte(meldung(e.message)));
  }
}
// ---- seiten/hilfe.js ----
"use strict";
function appsLink() {
  const [ziel, text] = globalThis.ZeiterfassungHuelle ? [ZUTUN_RELEASE_DATEIEN[1], "Neueste Version herunterladen"] : [ZUTUN_RELEASE, "Neueste Version auf der Release-Seite"];
  return `<br><a href="${ziel}" target="_blank" rel="noopener noreferrer">${text}</a><br>${wikiLink("Was ist neu?", "/Neuigkeiten")}`;
}
const HILFE_URHEBER = '<p class="hinweis" data-stil="margin-bottom:16px">© 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE).<br>Erstellt mit Unterstützung von KI (Claude, Anthropic).</p>';
const QUELLTEXT_HINWEIS = `<b>Quelltext öffentlich (Source Available)</b><br>Die Zeiterfassung steht unter der Lizenz PolyForm Noncommercial 1.0.0: Nutzen, Ändern und Weitergeben sind nur für nicht-gewerbliche Zwecke erlaubt. Den Quelltext findest du auf GitHub.<br><a href="${QUELLTEXT}" target="_blank" rel="noopener noreferrer">Quelltext auf GitHub</a>`;
const HILFE_DEMO = "Die Zahlen hier sind die Regeln der Demo.";      // Satz oben, solange die Demo läuft
const HILFE_KEIN_WERT = "–";                                  // steht für eine Zahl, die die API nicht geliefert hat
const HILFE_GRUPPEN = [
  ["haeufige_fragen", "Häufige Fragen", ["faq_quote", "faq_gleittag", "faq_sync_passwort", "faq_urlaub_uebertragen", "faq_krank_dienst", "faq_kappzeit", "faq_geraet_wechseln", "faq_sicherung_zurueck", "faq_update", "faq_daten_loeschen"]],
  ["erste_schritte", "Erste Schritte", ["zweck", "anfang", "aufbau", "uebersicht_karten", "uebersicht_heute", "uebersicht_anordnen", "startwerte", "demo", "rueckgaengig", "tastatur", "andere_rechner", "fehler_melden"]],
  ["zeiten_buchen", "Zeiten buchen", ["buchen", "plus_taste", "beginn_korrigieren", "gehen_vergessen", "gehen_meldung", "laufende_uhr", "kurzbefehle", "widget", "uhr_meldung", "tag_blatt", "notiz", "zeit_kurz", "kein_werktag", "monat_raster", "suche_tage", "wochenziel", "pause", "pausenleiste", "kappzeit", "gleitzeit", "freizeitkonto", "gleitzeit_verlauf", "kappung", "zutun"]],
  ["abwesenheit", "Abwesenheit", ["urlaub", "zusatzurlaub", "elternzeit_kuerzen", "resturlaub", "angespart", "familientage", "sondertage", "dienstbefreiung", "dienstbefreiung_einsatz", "planung", "brueckentage", "feiertage", "eigene_feiertage", "jahreswechsel", "krank", "attest_nachtragen"]],
  ["auswertung", "Auswertung", ["homeoffice_modus", "quote", "quote_ampel", "spielraum", "uebersicht", "jahresrueckblick", "monatsnachweis", "unterschrift", "export", "exporte"]],
  ["daten_sync", "Daten & Sync", ["sicherung", "handy_sicherung", "wiederherstellen", "daten_pruefen", "app_pruefen", "fehlerprotokoll", "update", "neue_version", "web_ohne_server", "vorschau_start", "umzug", "sync", "sync_symbol", "github", "anmeldedienst", "angemeldete_geraete", "sync_aus", "geraet_entfernen", "stand_geraete"]],
  ["einstellungen", "Einstellungen", ["aussehen", "zeitformat", "abschnitte", "gueltigkeit", "stand_anders", "profile", "module", "zuruecksetzen", "personen", "admin"]],
  ["datenschutz", "Datenschutz", ["datenschutz"]]
];
const HILFE_REIHE = HILFE_GRUPPEN.flatMap(([, , abschnitte]) => abschnitte);
const HILFE_WIKI = {
  zweck: "Bedienung-Erste-Schritte#wofür-die-app-gedacht-ist",
  anfang: "Bedienung-Erste-Schritte#erster-start",
  aufbau: "Bedienung-Erste-Schritte#so-ist-die-app-aufgebaut",
  uebersicht_karten: "Bedienung-Erste-Schritte#so-ist-die-app-aufgebaut",
  uebersicht_heute: "Bedienung-Erste-Schritte#so-ist-die-app-aufgebaut",
  uebersicht_anordnen: "Bedienung-Erste-Schritte#kacheln-anpassen",
  startwerte: "Bedienung-Erste-Schritte#mitten-im-jahr-anfangen",
  demo: "Bedienung-Erste-Schritte#mit-beispieldaten-ausprobieren-demo",
  rueckgaengig: "Bedienung-Erste-Schritte#rückgängig",
  tastatur: "Bedienung-Erste-Schritte#bedienung-mit-der-tastatur",
  andere_rechner: "Home#welcher-weg-passt-zu-mir",
  fehler_melden: "Android#fehler-melden",
  buchen: "Bedienung-Zeiten-und-Stempeluhr#stempeluhr",
  plus_taste: "Bedienung-Zeiten-und-Stempeluhr#stempel-taste",
  gehen_vergessen: "Bedienung-Zeiten-und-Stempeluhr#gehen-vergessen",
  beginn_korrigieren: "Bedienung-Zeiten-und-Stempeluhr#beginn-korrigieren",
  kurzbefehle: "Bedienung-Zeiten-und-Stempeluhr#kurzbefehle-android",
  gehen_meldung: "Bedienung-Zeiten-und-Stempeluhr#benachrichtigung-gehen-vergessen-android",
  laufende_uhr: "Bedienung-Zeiten-und-Stempeluhr#stempeluhr",
  widget: "Bedienung-Zeiten-und-Stempeluhr#widget-android",
  uhr_meldung: "Bedienung-Zeiten-und-Stempeluhr#benachrichtigung-solange-die-uhr-läuft-android",
  tag_blatt: "Bedienung-Zeiten-und-Stempeluhr#tag-schnell-eintragen",
  notiz: "Bedienung-Zeiten-und-Stempeluhr#notiz-zum-tag",
  zeit_kurz: "Bedienung-Zeiten-und-Stempeluhr#tag-schnell-eintragen",
  monat_raster: "Bedienung-Zeiten-und-Stempeluhr#woche-und-monat",
  kein_werktag: "Bedienung-Zeiten-und-Stempeluhr#woche-und-monat",
  suche_tage: "Bedienung-Zeiten-und-Stempeluhr#tage-suchen",
  wochenziel: "Bedienung-Zeiten-und-Stempeluhr#wochenziel",
  pause: "Bedienung-Zeiten-und-Stempeluhr#pause",
  pausenleiste: "Bedienung-Zeiten-und-Stempeluhr#pausen-auf-einen-blick",
  kappzeit: "Bedienung-Zeiten-und-Stempeluhr#kappzeit",
  gleitzeit: "Bedienung-Zeiten-und-Stempeluhr#gleitzeit-konto-und-freizeitkonto",
  freizeitkonto: "Bedienung-Zeiten-und-Stempeluhr#gleitzeit-konto-und-freizeitkonto",
  gleitzeit_verlauf: "Bedienung-Zeiten-und-Stempeluhr#gleitzeit-verlauf",
  kappung: "Bedienung-Zeiten-und-Stempeluhr#kappung-wann-verfällt-gleitzeit",
  zutun: "Bedienung-Zu-tun#die-einträge",
  urlaub: "Bedienung-Urlaub#urlaub",
  zusatzurlaub: "Bedienung-Urlaub#zusatzurlaub-z-b-bei-schwerbehinderung",
  elternzeit_kuerzen: "Bedienung-Urlaub#urlaub-in-der-elternzeit",
  resturlaub: "Bedienung-Urlaub#resturlaub-und-fristen",
  angespart: "Bedienung-Urlaub#angesparter-urlaub",
  familientage: "Bedienung-Urlaub#familientage",
  sondertage: "Bedienung-Urlaub#sonderurlaub-und-kind-krank",
  dienstbefreiung: "Bedienung-Urlaub#dienstbefreiung",
  dienstbefreiung_einsatz: "Bedienung-Urlaub#dienstbefreiung",
  planung: "Bedienung-Urlaub#urlaub-planen",
  brueckentage: "Bedienung-Urlaub#brückentage",
  feiertage: "Bedienung-Urlaub#feiertage",
  eigene_feiertage: "Bedienung-Urlaub#eigene-freie-tage",
  jahreswechsel: "Bedienung-Urlaub#jahreswechsel",
  krank: "Bedienung-Krank#krankheit-und-attest",
  attest_nachtragen: "Bedienung-Krank#krankheit-und-attest",
  homeoffice_modus: "Bedienung-Homeoffice-Quote#homeoffice-modus",
  quote: "Bedienung-Homeoffice-Quote#so-rechnet-die-app-die-quote",
  quote_ampel: "Bedienung-Homeoffice-Quote#quote-ampel",
  spielraum: "Bedienung-Homeoffice-Quote#ho-spielraum",
  uebersicht: "Bedienung-Homeoffice-Quote#homeoffice-übersicht",
  jahresrueckblick: "Bedienung-Homeoffice-Quote#jahresrückblick",
  monatsnachweis: "Bedienung-Exporte#monatsnachweis",
  unterschrift: "Bedienung-Exporte#unterschrift-im-monatsnachweis",
  export: "Bedienung-Exporte#export-und-teilen",
  exporte: "Bedienung-Exporte#formate",
  sicherung: "Bedienung-Daten-und-Sync#sicherung",
  handy_sicherung: "Bedienung-Daten-und-Sync#verschlüsselte-sicherung-android-und-web-app",
  wiederherstellen: "Bedienung-Daten-und-Sync#wiederherstellen-schritt-für-schritt",
  daten_pruefen: "Bedienung-Daten-und-Sync#daten-prüfen",
  app_pruefen: "Bedienung-Daten-und-Sync#app-prüfen",
  fehlerprotokoll: "Bedienung-Daten-und-Sync#fehlerprotokoll",
  update: "Bedienung-Daten-und-Sync#neue-version-installieren-windows-und-android",
  neue_version: "Bedienung-Daten-und-Sync#neue-version-web-app",
  web_ohne_server: "iPhone-iPad-Browser#installieren",
  vorschau_start: "iPhone-iPad-Browser#bedienen",
  sync: "Synchronisieren#welcher-weg-passt-zu-mir",
  sync_symbol: "Synchronisieren#wann-synchronisiert-wird",
  github: "GitHub-Synchronisieren#so-funktioniert-es",
  anmeldedienst: "Server-Docker-Synchronisieren#windows-und-android-mit-dem-server-verbinden",
  sync_aus: "Synchronisieren#abschalten",
  angemeldete_geraete: "Server-Docker-Synchronisieren#geräte-verwalten",
  geraet_entfernen: "Synchronisieren#aus-der-synchronisierung-entfernen",
  stand_geraete: "Synchronisieren#stand-der-geräte",
  umzug: "Synchronisieren#welcher-weg-passt-zu-mir",
  aussehen: "Bedienung-Einstellungen#aussehen",
  zeitformat: "Bedienung-Einstellungen#zeitformat",
  abschnitte: "Bedienung-Einstellungen#teilzeit-und-abschnitte",
  gueltigkeit: "Bedienung-Einstellungen#ab-wann-regeln-gelten",
  stand_anders: "Bedienung-Einstellungen#gleitzeit-stand-plötzlich-anders",
  profile: "Bedienung-Einstellungen#module-und-profile",
  module: "Bedienung-Einstellungen#module-und-profile",
  zuruecksetzen: "Bedienung-Einstellungen#module-und-profile",
  personen: "Server-Docker#anmelden",
  admin: "Server-Docker-Admin#personen",
  faq_quote: "Häufige-Fragen#wie-rechnet-die-app-die-quote",
  faq_gleittag: "Häufige-Fragen#wie-nehme-ich-einen-gleittag",
  faq_sync_passwort: "Häufige-Fragen#ich-habe-das-sync-passwort-vergessen",
  faq_urlaub_uebertragen: "Häufige-Fragen#wird-mein-resturlaub-ins-neue-jahr-übertragen",
  faq_krank_dienst: "Häufige-Fragen#was-heißt-krank-im-dienst",
  faq_kappzeit: "Häufige-Fragen#warum-zählt-ein-teil-meiner-zeit-nicht-kappzeit",
  faq_geraet_wechseln: "Häufige-Fragen#wie-ziehe-ich-auf-ein-neues-gerät-um",
  faq_sicherung_zurueck: "Häufige-Fragen#wie-spiele-ich-eine-sicherung-zurück",
  faq_update: "Häufige-Fragen#wie-bekomme-ich-eine-neue-version",
  faq_daten_loeschen: "Häufige-Fragen#wie-lösche-ich-alle-meine-daten",
  datenschutz: "Datenschutz#wann-verlässt-etwas-mein-gerät"
};
const HILFE_WIKI_TEXT = "Schritt für Schritt mit Bildern im Wiki";
const hilfeWikiZeile = s => `<p class="hilfe-wiki">${wikiLink(HILFE_WIKI_TEXT, "/" + HILFE_WIKI[s], ` aria-describedby="hf-${s}"`)}</p>`;

const HILFE_TEXTE = {
  zweck: {titel: "Wofür ist die App gedacht?", weg: "", text: `Sie hält fest, [[zwei_orte]]wann du im Homeoffice (HO) und wann im Büro gearbeitet hast[[/]][[kein]]wann du gearbeitet hast[[/]][[nur]]wann du im Homeoffice gearbeitet hast[[/]]. Daraus rechnet sie {rechnet}. Alles liegt in deiner eigenen Datenbank. Die App braucht kein Konto beim Hersteller der App und keine fremde Cloud.`},
  anfang: {titel: "Wie fange ich an?", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Beim ersten Start fragt die Kachel <b>Erster Start</b>, ob du die App schon auf einem anderen Gerät nutzt.</p><ul><li>Ja: Du holst deine Daten per Synchronisieren oder aus einer Sicherung.</li><li>Nein: Du richtest die App in Schritten ein.</li></ul><p>Nach der Einrichtung bietet die App einen kurzen Rundgang an. Nach „Später“ kannst du ihn hier jederzeit starten.</p><div class="knoepfe"><button type="button" data-klick="rundgangStart">Rundgang starten</button></div><p>Das fragt die Einrichtung:</p><ul><li>ein Profil und dein Bundesland</li><li>die Arbeitszeit, auch mit Arbeitszeit-Vorlagen (etwa Vollzeit 40 Std. oder Teilzeit 20 Std.). Sie setzen nur Stunden und Tage.</li><li>daneben dein Dienstverhältnis, ab Werk Angestellte und andere.[[kind_krank]] „Beamte Bayern“ stellt hier auch Kind krank auf Beamte Bayern um.[[/]]</li>[[grenze]]<li>deine Homeoffice-Grenze</li>[[/]]<li>den Erholungsurlaub in Tagen</li><li>zuletzt „Seit wann erfasst du hier?“. „Ab heute“ ist ab Werk gewählt und ändert nichts an den Daten.</li></ul><p>Gut zu wissen:</p><ul><li>Wählst du „Ab heute“, trägst du die Zeit davor als Startwerte ein. „Fertig, dann zu den Startwerten“ speichert und öffnet sie.</li><li>Bei „Seit Jahresbeginn“ trägst du die Tage seit dem 01.01. selbst nach.</li><li>Alles änderst du später in den Einstellungen.</li><li>Bis die Einrichtung fertig ist, zeigt der Live-Stand nur sie, das Angebot der Demo und die Hauptkachel.</li><li>Meldet „Fertig“ einen Fehler, springt die Einrichtung in den Schritt mit dem betroffenen Feld.</li><li>Die App zeigt nach einem Update einen kurzen Hinweis mit Link auf die Neuigkeiten im Wiki. Abschalten kannst du ihn unter {weg_einstellungen_aussehen}.</li></ul>`},
  aufbau: {titel: "Wie ist die App aufgebaut?", weg: "", text: `<p>Bei dir hat die App {bereiche_zahl} Bereiche, manche mit Reitern oben:</p><ul>{bereiche}</ul><p>Am Handy:</p><ul><li>Unten stehen Live-Stand, Zeit, die Stempel-Taste, {bereich_homeoffice} und Abwesenheit.</li><li>Den Rest öffnest du über das Menü oben. Es zeigt zuerst „Oft“, danach „Mehr“.</li><li>„Oft“ enthält Monatsnachweis, Sicherung und Synchronisieren, soweit eingeschaltet.</li><li>In der Web-App und in der Android-App steht bei Sicherung, wann du zuletzt gesichert hast.</li><li>Oben rechts stehen Suche, Synchronisieren und das Menü.</li><li>Im Menü stehen auch Hell/Dunkel, „Zum heutigen Tag“ und die Hilfe zur gezeigten Seite.</li></ul><p>Am Rechner:</p><ul><li>Oben rechts stehen Suche, Synchronisieren, Hell/Dunkel und Heute.</li><li>Die Bereiche stehen in der Seitenleiste.</li><li>Die Hilfe steht dort einmal, abgesetzt mit Daten und Einstellungen. Sie öffnet den Abschnitt zur gezeigten Seite.</li></ul><p>[[kein]]Ohne Homeoffice heißt der Bereich Homeoffice bei dir „Jahr“. [[/]]Ein abgeschaltetes Modul fehlt ganz.</p>`},
  uebersicht_karten: {titel: "Was zeigt der Live-Stand?", suchwort: "Übersicht", weg: "{weg_start}", text: `<p>Oben steht die <b>Hauptkachel</b> über die volle Breite. Ihr Hauptknopf heißt [[stempel]]bei laufender Uhr Gehen, sonst Kommen[[sonst]]Heute eintragen[[/]].</p><ul>[[stempel]][[einort]]<li>Der Hauptknopf bucht sofort wie die Stempel-Taste, mit Rückgängig.</li>[[sonst]]<li>Der Hauptknopf öffnet das Blatt der Stempeluhr mit der Wahl des Orts.</li>[[/]]<li>Textknöpfe sind <b>Pause</b>, <b>Beginn korrigieren</b>[[einort]], <b>Stempeluhr</b>[[/]] und <b>Heute eintragen</b>.</li>[[/]]<li>Darunter öffnet <b>Notiz</b> ein Feld in der Hauptkachel. Hat der Tag schon eine Notiz, steht ihre erste Zeile da.</li><li><b>Speichern</b> oder Enter schreibt die Notiz (höchstens 300 Zeichen) wie im Tag-Blatt, mit Rückgängig.</li><li><b>Abbrechen</b> oder Escape verwirft die Eingabe.</li><li>Bei Homeoffice und Büro in einem Kommen–Gehen öffnet der Knopf das Tag-Blatt. Während der Einrichtung fehlt er.</li></ul><p>Darunter stehen Kacheln.[[uebersicht_kacheln]] Das sind etwa {uebersicht_kacheln}.[[/]]</p><ul><li>Am Rechner stehen Heute, Woche und Gleitzeit in einer Reihe.</li><li>Am Handy stehen Heute und Woche nebeneinander, Gleitzeit darunter.</li>[[urlaub+krank]]<li>Urlaub[[freizeit]], Krank und Freizeitkonto[[sonst]] und Krank[[/]] bilden eine Kachel mit Spalten.</li>[[/]][[quote]][[grenze]]<li>Monat und Jahr haben je eine Quote-Kachel. Links steht der Ring in der Farbe der Ampel, mit der Spitze für deine Grenze von {grenze} %.</li><li>Rechts stehen Ampel-Wort, Satz, Zahlen und die Prognose zum Jahresende mit „Luft bis {grenze} %“.</li>[[sonst]]<li>Monat und Jahr zeigen deine Homeoffice-Quote als Ring.</li>[[/]][[/]]<li>Ein Tipp auf eine Kachel öffnet ihre Seite.[[gleitzeit]] „Gleitzeit“ öffnet die Woche gleich beim Gleitzeit-Verlauf.[[/]]</li><li>Folge und Auswahl änderst du mit „Kacheln anpassen“.</li><li>Bei größerer Schrift wachsen die Zahlen der Kacheln mit.</li>[[stempel]]<li>Läuft die Uhr seit heute, steht beim Titel ein kleiner pulsierender Punkt „zählt live mit“.</li><li>Die Zahlen der Seite zählen dann mit der Uhr mit, ebenso auf den Seiten Woche, Monat und Jahr.</li>[[/]]</ul>`},
  uebersicht_anordnen: {titel: "Kann ich die Kacheln anpassen?", weg: "{weg_einstellungen_aussehen} → Kacheln anpassen", text: `<p>Du wählst, welche Kacheln der Live-Stand zeigt und in welcher Folge.</p><ul><li>Die Folge änderst du mit den Pfeilen, am Rechner auch durch Ziehen am Griff links.</li><li>Das gilt nur auf diesem Gerät.</li><li>Die Wahl älterer Versionen bleibt gültig, auch wo zwei frühere Kacheln jetzt eine Kachel sind.</li><li>Die Quote-Ampel steckt in der Quote-Kachel.</li><li>Die Hauptkachel steht immer oben. Ab Werk folgen die Kacheln Heute, Diese Woche und Gleitzeit.</li><li>Danach kommen was zu tun ist[[quote]] und die Quote für Monat und Jahr[[/]].</li>[[zutun]]<li>Blendest du „Zu tun“ aus, ist es ganz aus. Dann stehen keine Einträge auf dem Live-Stand, auch keine dringenden.</li><li>Auch die Zahl am Symbol fehlt dann.</li>[[/]]</ul><p>Schneller hin geht es mit <b>Kacheln anpassen</b> unten auf dem Live-Stand.</p>`},
  uebersicht_heute: {titel: "Was zeigt die Kachel „Heute“?", weg: "{weg_start}", text: `<p>Die Kachel „Heute“ unter der Hauptkachel zeigt, was du heute gearbeitet hast, und dein Tagessoll[[gleitzeit]], dazu den Saldo heute[[/]].</p><ul><li>Darunter steht, wann dein Tagessoll erreicht ist („Bis 16:12“) oder wie viel noch fehlt.</li>[[stempel+tagesgrenze]]<li>Bei laufender Uhr steht dort auch die <span class="am-stueck">{grenze_name}</span>. Pause und gebuchte Zeit sind eingerechnet.</li><li>Das Band der Uhr auf den anderen Seiten nennt beides: „Soll erreicht um 16:30 · {grenze_name} um 18:30“.</li>[[/]]<li>An freien Tagen (Wochenende, Feiertag, freier Teilzeit-Tag) steht „Frei“. Darunter steht der nächste Arbeitstag mit seinem Tagessoll.</li><li>Mit Arbeit oder laufender Uhr steht dort die gearbeitete Zeit mit „Kein Arbeitstag“[[freizeit]] und „zählt zum Freizeitkonto“[[/]].</li><li>An Abwesenheitstagen steht die Art, bis wann sie dauert („bis Fr 18.12.“), und der nächste Arbeitstag.</li></ul>[[woche]]<p>Die Kachel „Diese Woche“ zeigt Ist und den Saldo bis heute mit einem Fortschrittsbalken.</p>[[/]][[gleitzeit]]<p>Die Kachel „Gleitzeit“ zeigt dein Konto und darunter den Gleitzeit-Verlauf der letzten 3 Wochen.</p><ul><li>Links stehen Stunden: Nulllinie, oberste und unterste Stufe, wo Platz ist.</li><li>Unten steht der Zeitraum.</li>[[stempel]]<li>Läuft die Uhr, zählt die Kachel mit.</li>[[/]]</ul>[[/]]`},
  beginn_korrigieren: {titel: "Wie korrigiere ich den Beginn der Stempeluhr?", weg: "", text: `<p>Läuft die Uhr, ändert <b>Beginn korrigieren</b> nur den Beginn. Den Knopf gibt es in der Hauptkachel, im Blatt der Stempeluhr und im Band oben.</p><ul><li>Der Beginn geht früher oder später, nie in die Zukunft.</li><li>Beginnt die Uhr an einem künftigen Tag (etwa nach einer falschen Gerätezeit), setzt Beginn korrigieren den Beginn auf heute.</li><li>Er darf sich nicht mit anderen Einträgen überschneiden.</li><li><b>Rückgängig</b> stellt ihn wieder her.</li><li>Gehen ist ab Werk bis 23:59 am Tag des Beginns möglich.</li><li>Läuft die Uhr über Mitternacht, fragt die App beim nächsten Öffnen, wann du gegangen bist.</li><li>Wer über Mitternacht stempelt, schaltet unter {weg_einstellungen_arbeitszeit} „Stempeluhr über Mitternacht erlauben“ ein.</li></ul>`},
  startwerte: {titel: "Ich fange mitten im Jahr an. Was trage ich ein?", weg: "{weg_einstellungen_person}", text: `<p>Unter „Erfassung gültig ab“ trägst du das Datum ein, ab dem du mit der App erfasst. Dazu kommt dein Stand des Jahres bis zum Tag davor:</p><ul>[[zwei_orte]]<li>„HO-Zeit“ und „Büro-Zeit“</li>[[/]][[kein]]<li>„Büro-Zeit“</li>[[/]][[nur]]<li>„HO-Zeit“</li>[[/]][[start_tage]]<li>schon genommene Tage ({start_tage})</li>[[/]][[gleitzeit]]<li>den „Gleitzeit-Saldo“</li>[[/]]</ul><p>Dann tippst du auf „Startwerte speichern“.</p><ul><li>Soll, Ist und Gleitzeit zählen erst ab dem Datum.</li><li>Tage davor bleiben sichtbar („Vor dem Erfassungsbeginn“), zählen aber nicht.</li><li>Speicherst du so einen Tag, bietet die App an, den Beginn vorzuverlegen („Zu den Startwerten“).</li><li>Jahr, Urlaub, Sondertage, Krank und Steuer zeigen für Zeiträume ganz davor nur „Vor dem Erfassungsbeginn“.[[freizeit]] Auf der Seite Sondertage bleibt das Freizeitkonto.[[/]]</li><li>Monat und Woche zeigen den Hinweis über den Tagen. Diese Tage kannst du dort nachtragen.</li><li>Die Startwerte gelten nur im Jahr des Datums.</li><li>Die Einrichtung fragt am Ende danach.</li><li>Im Einrichtungsjahr erinnert dich außerdem einmal die Kachel „Zu tun“ (abschaltbar).</li></ul>`},
  demo: {titel: "Demo-Modus", weg: "{weg_einstellungen} → Demo-Modus", text: `<p>Mit Beispieldaten probierst du die App aus, ohne deine echten Daten anzufassen. Die Demo nutzt eine eigene Datenbank. Die Beispieltage sind zufällig und passen zu deinen Regeln.</p><ul><li>Die Kachel dafür gibt es nur, solange die App leer ist und nicht synchronisiert.</li><li>„Demo beenden“ führt zurück.</li></ul>`},
  rueckgaengig: {titel: "Kann ich etwas rückgängig machen?", weg: "", text: `<p>Nach dem Speichern zeigt unten eine Leiste {rueck_sekunden} Sekunden lang <b>Rückgängig</b>. Am Rechner geht auch <b>Strg+Z</b> (Mac: ⌘+Z).</p><ul><li>Das gilt für Tage[[planung]] und geplanten Urlaub[[/]].</li>[[stempel]]<li>Es gilt auch für Kommen mit der Stempel-Taste, Gehen, Beginn korrigieren und <b>Laufende Zeit verwerfen</b>.</li>[[/]]<li>Es gibt nur eine Stufe. Der nächste Schritt ersetzt den vorigen.</li>[[sicherung]]<li>Geleerte Tage und gelöschte Einträge holst du 30 Tage lang zurück. Sie liegen unter {weg_sicherung} in <b>Gelöschte Tage (Papierkorb)</b>.</li><li>Nach dem Leeren oder Löschen bringt dich „Papierkorb öffnen“ in der Leiste unten direkt dorthin.</li>[[/]]</ul>`},
  tastatur: {titel: "Bedienung mit der Tastatur", weg: "", text: `<ul><li>Mit <b>Tab</b> erreichst du alle Knöpfe, Felder und Tage. <b>Enter</b> oder die <b>Leertaste</b> öffnet sie.</li><li><b>Esc</b> schließt ein Blatt. Solange es offen ist, bleibt <b>Tab</b> im Blatt.</li><li>Die <b>Pfeiltasten</b> blättern, <b>T</b> springt zu heute, <b>N</b> trägt heute ein.</li>[[stempel]]<li><b>K</b>, <b>G</b> und <b>P</b> öffnen die Stempeluhr für Kommen, Gehen und Pause oder Weiter.</li><li>Gebucht wird erst mit <b>Enter</b> im Blatt.</li>[[/]]<li>Das Fragezeichen (<b>?</b>) zeigt alle Kürzel. Am Rechner tut das auch der Link „Tastenkürzel“ in der Fußzeile.</li><li>Nur bei „Heute“ und „Heute eintragen“ steht das Kürzel im Hinweis am Knopf.</li><li>[[stempel]]K, G, P und [[/]]das Fragezeichen schaltest du unter {weg_einstellungen_aussehen} in der Kachel „Tastenkürzel“ ab.</li><li>Das gilt nur auf diesem Gerät.</li></ul><p>Der erste Druck auf Tab zeigt oben links „Zum Inhalt springen“. Damit überspringst du das Menü.</p>`},
  andere_rechner: {titel: "Gibt es die App auch für andere Rechner?", weg: "", text: `Als eigenes Programm gibt es die App für Windows und Android. Auf allen anderen Rechnern nimmst du die Web-App im Browser. Oder du betreibst sie selbst als Server (Docker), zum Beispiel auf einer NAS.`},
  fehler_melden: {titel: "Wo melde ich Fehler (Android)?", weg: "", text: `Die Android-App kann ich nicht auf echten Geräten testen, nur im Emulator. Fehler, Probleme und Wünsche meldest du bitte als Issue: <a href="${ISSUES}" target="_blank" rel="noopener noreferrer">Issue auf GitHub melden</a>. Issues sind öffentlich, schreib dort bitte keine Zeiten und keine persönlichen Angaben hinein.`},
  buchen: {titel: "Wie buche ich meine Zeit?", weg: "[[monat]]{weg_monat}[[sonst]]{weg_woche}[[/]]", text: `[[stempel]]<p>Mit der <b>Stempeluhr</b>: Kommen beim Anfangen, Gehen am Ende.</p><ul><li>Am Handy stempelst du mit der Stempel-Taste unten, sonst mit „Kommen“ auf dem Live-Stand.</li>[[einort]]<li>„Kommen“ bucht sofort, mit Rückgängig.</li>[[sonst]]<li>„Kommen“ ist dort mit dem Ort vorbelegt, an dem du zuletzt gebucht hast.</li>[[/]]<li>Gebucht wird auf den Tag des Beginns. Über Mitternacht steht unten.</li><li>Auf Reisen in eine andere Zeitzone zeigt die laufende Uhr die Uhrzeit, mit der du sie gestartet hast. Die Minuten zählen echt.</li></ul><p>Mehrere Einträge an einem Tag:</p><ul><li>Jedes Kommen und Gehen steht unter {weg_tag} einzeln mit Ort, von–bis und Dauer, auch auf deinen anderen Geräten.</li><li>Im Bearbeiten-Formular stehen sie als Blöcke („+ Block“).</li><li>Die Lücke dazwischen zählt auf die Pflichtpause an.</li><li>Der Monatsnachweis mit Beginn und Ende und die CSV haben je Block eine Zeile. Die letzte trägt die Tagessumme.</li></ul><p>Solange die Uhr läuft:</p><ul><li>Der heutige Tag unter {weg_tag} zählt sie in Ist und Saldo mit.</li><li>Die laufende Woche unter {weg_woche} zählt sie genauso mit.</li><li>Sie zählen so, wie „Gehen“ jetzt buchen würde, mit Pflichtpause und Kappzeit.</li><li>An freien Tagen zählt sie zum Freizeitkonto. Eine Uhr seit einem früheren Tag zählt erst nach „Gehen“.</li><li>Unter heute steht eine Zeile „läuft“. Ein Tipp darauf öffnet die Stempeluhr.</li></ul><p>Vergessenes trägst du im Kalender nach, auf einem leeren Tag mit „Für diesen Tag eintragen“. „Heute eintragen“ auf dem Live-Stand öffnet den heutigen Tag.</p>[[sonst]]Die Stempeluhr ist bei dir aus. Du trägst deine Zeit im Tag ein, auf einem leeren Tag mit „Für diesen Tag eintragen“. „Heute eintragen“ auf dem Live-Stand öffnet den heutigen Tag.[[/]]`},
  plus_taste: {titel: "Was macht die Stempel-Taste?", weg: "", text: `[[stempel]]<p>Am Handy steht die Stempel-Taste unten in der Mitte. Ihr Symbol zeigt, was als Nächstes kommt. Am Rechner stempelst du mit Kommen und Gehen in der Hauptkachel des Live-Stands.</p><ul>[[einort]]<li>Bei Kommen stempelt schon der erste Tipp, weil es bei dir nur einen Ort gibt.</li>[[sonst]]<li>Bei Kommen zeigt ein Tipp die Wahl Homeoffice oder Büro, der zweite stempelt.</li>[[/]]<li>Ohne Verbindung bucht danach „Mit 07:30 erneut versuchen“ mit der Uhrzeit deines ersten Tipps. Das geht nur am selben Tag.</li><li>Gehen bucht sofort aus. Der Knopf nennt die Uhrzeit von jetzt, etwa „Gehen (14:32)“.</li><li>Seit wann die Uhr läuft, steht in der Hauptkachel, etwa „Homeoffice seit 07:30“. Im Band oben steht kurz „HO seit 07:30“.</li><li>Die Pause kommt aus deiner Pausenregel ({pausenregel}).</li><li>Läuft die Uhr seit einem früheren Tag, öffnet die Taste das Blatt der Stempeluhr. Dort trägst du die echte Endzeit ein.</li><li>Nach einer Pause von heute macht die Taste <b>Weiter</b> wie die Hauptkachel.</li>[[einort]]<li>Kommen und Gehen in der Hauptkachel buchen genauso sofort, weil es nur einen Ort gibt.</li><li>Das Blatt der Stempeluhr (andere Zeit, Verwerfen) öffnet der Textknopf <b>Stempeluhr</b> daneben.</li>[[sonst]]<li>In der Hauptkachel öffnet „Gehen“ das Blatt der Stempeluhr. Die Stempel-Taste bucht sofort aus.</li>[[/]]<li>Bei laufender Uhr hat die Hauptkachel dazu einen Knopf <b>Pause</b>.</li></ul>[[sonst]]Am Handy steht die Stempel-Taste unten in der Mitte. Ihr Symbol zeigt, was als Nächstes kommt. Die Stempeluhr ist bei dir aus, darum öffnet die Taste „Heute eintragen“.[[/]]`},
  gehen_vergessen: {titel: "Ich habe vergessen zu gehen", weg: "", text: `<p>Läuft die Stempeluhr noch von einem früheren Tag oder länger als 09:55 Stunden (einstellbar), fragt die App beim Öffnen nach. Dann trägst du ein, wann du gegangen bist.</p><ul><li>Die Dauer stellst du in den Einstellungen unter „Arbeitszeit“ ein („Gehen vergessen nach“). Liegt sie unter 10:00, fragt die App kurz nach 10:00 ein letztes Mal. Das gilt, wenn du die erste Frage nur geschlossen hast.</li><li>Nach „Später“ fragt sie für diese Uhr nicht mehr, bis du die App neu öffnest. Unter „Zu tun“ steht der Hinweis ab der eingestellten Dauer, spätestens ab Mitternacht. Er verschwindet, sobald du Gehen buchst.</li><li>Nach dem Ende der Regelarbeitszeit (ab Werk 20:00) fragt sie auch bei offener App. Das gilt, wenn die Uhr vor diesem Ende begann.</li><li>Wer erst danach kommt, wird nicht gefragt. Die Zeit nach dem Ende zählt als Kappzeit.</li><li>Die Frage nach der Regelarbeitszeit schaltest du unter {weg_einstellungen_arbeitszeit} ab.</li><li>Ganz abschalten: Modul „Gehen vergessen?“ unter {weg_einstellungen_module}. Dann fragt die App nicht mehr und „Zu tun“ meldet nichts dazu.</li><li>Ohne die Einstellung „Stempeluhr über Mitternacht erlauben“ gilt als Ende höchstens 23:59 am Tag des Beginns.</li><li>Die Uhrzeit ist nach deinem Tagessoll vorbelegt.</li></ul>`},
  kurzbefehle: {titel: "Was machen die Kurzbefehle am App-Symbol (Android)?", weg: "", text: `<p>Drück lange auf das Symbol der App. Es erscheinen <b>Kommen Homeoffice</b>, <b>Kommen Büro</b>, <b>Gehen</b>, <b>Pause</b> und <b>Weiter</b>.</p><ul><li>Das geht ab Android 7.1. Manche Startbildschirme zeigen nur die ersten vier.</li><li>Ein Tipp stempelt wie die Stempel-Taste.</li><li>Passt der Kurzbefehl gerade nicht, bucht die App nichts und öffnet die Stempeluhr.</li></ul>`},
  gehen_meldung: {titel: "Erinnert mich das Handy, wenn ich das Gehen vergesse (Android)?", weg: "", text: `<p>Ja. Läuft die Stempeluhr nach dem Ende der Regelarbeitszeit (ab Werk 20:00), kommt die Benachrichtigung „Gehen vergessen?“. Das gilt, wenn die Uhr vor diesem Ende begonnen hat, auch bei geschlossener App.</p><ul><li>Ein Tipp öffnet die App zum Nachtragen.</li><li>Beim ersten Kommen fragt Android, ob die App Benachrichtigungen zeigen darf.</li><li>Pünktlich kommt sie bei schlafendem Handy mit der Erlaubnis „Alarme und Erinnerungen“ (Android 12 oder neuer).</li><li>Ohne die Erlaubnis kommt sie später, bis zu etwa einer Stunde.</li><li>Den Knopf „Pünktlich erinnern erlauben“ findest du unter {weg_einstellungen_arbeitszeit}.</li><li>Die App fragt nicht von selbst.</li><li>Aus geht sie mit dem Schalter unter {weg_einstellungen_arbeitszeit}.</li><li>Ganz aus ist sie mit dem Modul „Gehen vergessen?“ unter {weg_einstellungen_module}.</li><li>Sie kommt auch nach einem Neustart des Handys.</li><li>Sie kommt nicht, wenn du auf einem anderen Gerät „Gehen“ gebucht hast.</li><li>Ist der Sync ohne Eingabe eingerichtet, synchronisiert die App dafür vorher kurz, auch wenn sie geschlossen war.</li><li>Nach „Beenden erzwingen“ in den Android-Einstellungen kommt sie erst wieder, wenn du die App einmal öffnest.</li></ul>`},
  laufende_uhr: {titel: "Warum lehnt die App einen Eintrag ab, der in die Zeit der laufenden Stempeluhr fällt?", weg: "", text: `<p>Ein Eintrag darf nicht in der Zeit liegen, in der die Uhr schon läuft. Sonst zählte die Zeit doppelt.</p><ul><li>Speichern, Import, Wiederherstellen aus dem Papierkorb und Rückgängig lehnen ihn deshalb ab.</li><li>Die Meldung heißt „überschneidet sich mit der laufenden Stempeluhr“. Deine Eingabe bleibt stehen.</li><li>Bringt das Synchronisieren so einen Tag oder eine dort gestartete Uhr von einem anderen Gerät, übernimmt die App ihn.</li><li>Sie meldet ihn dann unter <b>Zu tun</b> und in <b>Daten prüfen</b>.</li><li>Ändere dann den Tag, sonst lehnt <b>Gehen</b> die doppelte Zeit ab.</li><li>Nach dem Wiederherstellen aus einer Sicherung läuft keine Stempeluhr mehr. Eine Überschneidung kann es dann nicht geben.</li></ul>`},
  widget: {titel: "Wie nutze ich das Widget am Startbildschirm (Android)?", weg: "", text: `<p>Drück lange auf eine freie Stelle des Startbildschirms. Tipp auf <b>Widgets</b> und zieh <b>Stempeluhr</b> auf den Bildschirm.</p><ul><li>Es sieht aus wie die Kachel „Heute“. Oben steht klein „Zeiterfassung“ mit dem Zustand („läuft“ oder „Pause“). Darunter stehen Ort, Beginn und Dauer.</li><li>Mit laufender Uhr steht unten „Soll 08:00 · erreicht um 16:30“. Ohne Uhr steht dort „Heute 04:12 von 08:00“, an einem freien Tag „Kein Arbeitstag“. Hast du die App heute noch nicht geöffnet, kann die Zeile fehlen.</li><li>In einem niedrigen Widget fällt zuerst die obere, dann die untere Zeile weg. Bei sehr großer Systemschrift fehlen beide.</li><li>Zum Kommen bietet es <b>Homeoffice</b> und <b>Büro</b>, bei laufender Uhr <b>Pause</b> und <b>Gehen</b>.</li><li>In einer Pause zeigt es „Pause seit 12:00“ und <b>Weiter</b>.</li><li>Ein Tipp öffnet die App und bucht wie ein Kurzbefehl.</li><li>Den Stand nimmt das Widget aus der App. Wurde auf einem anderen Gerät gebucht, stimmt er erst nach dem Öffnen der App.</li><li>Es braucht kein Netz und weckt das Handy nicht.</li></ul>`},
  uhr_meldung: {titel: "Zeigt das Handy die laufende Uhr als Benachrichtigung (Android)?", weg: "{weg_einstellungen_aussehen}", text: `<p>Ja. Solange die Stempeluhr läuft, zeigt die App eine leise <b>Benachrichtigung, solange die Uhr läuft</b>.</p><ul><li>Sie zeigt Ort, laufende Zeit, „Soll um“ und die Knöpfe <b>Gehen</b> und <b>Pause</b>.</li><li>Auch in einer anderen Zeitzone zeigt sie dieselbe Uhrzeit wie die App.</li><li>Ein Tipp öffnet die App und bucht wie ein Kurzbefehl.</li><li>Sie kommt nur, wenn die App Benachrichtigungen zeigen darf. Android fragt beim ersten Kommen.</li><li>Sie verschwindet mit Gehen oder Pause. Wegwischen lässt sie sich erst ab Android 14.</li><li>Übernimmt der Sync eine Uhr von einem anderen Gerät, kommt dazu einmal eine Meldung.</li><li>Sie lautet etwa „Kommen um 07:45 auf Laptop – die Uhr läuft auch hier“.</li><li>Ohne Gerätenamen steht dort „einem anderen Gerät“.</li><li>Aus geht sie in der Kachel „Benachrichtigung“, nur auf diesem Gerät.</li></ul>`},
  tag_blatt: {titel: "Wie trage ich einen Tag schnell ein?", weg: "{weg_tag}", text: `<p>Ein Tipp auf einen Tag in Woche oder Monat öffnet die Seite Tag. Am Rechner steht der Tag dort rechts daneben, am Handy öffnet ein Tipp auf den Tag das Blatt.</p><ul><li>Oben steht das Datum, darunter Soll, Ist und Saldo des Tages. Rechts steht das X zum Schließen.</li><li><b>‹</b> und <b>›</b> neben dem Datum blättern zum Vortag und Folgetag. Mit nicht gespeicherten Eingaben fragt die App vorher nach.</li><li><b>Schließen</b> und <b>Speichern</b> bleiben unten immer sichtbar. <b>Tag leeren</b> steht abgesetzt darüber.</li><li>Fehlen weitere Arbeitstage ohne Eintrag, gibt es <b>Speichern und weiter</b> mit ihrer Zahl. Es öffnet gleich den nächsten fehlenden Tag.</li><li>Wurde ein Tag geändert, während sein Blatt offen ist (zum Beispiel beim Synchronisieren), fragt die App beim Speichern nach: <b>Meine Eingabe speichern</b> oder <b>Zurück zum Blatt</b>. Deine Eingaben bleiben dabei stehen.</li></ul><p>Einträge am Tag:</p><ul><li>Jeder Eintrag steht für sich. Antippen ändert oder löscht nur diesen.</li><li>„+ neuer Eintrag“ öffnet dasselbe Formular wie <b>Bearbeiten</b> am Handy, mit einem leeren Block dazu.</li><li>Das geht auch an einem Tag mit Zeit, nie über schon gebuchte Zeit oder die laufende Stempeluhr.</li><li>Stunden ohne Uhrzeit sind ein eigener Eintrag.</li><li>Ein leerer Tag zeigt als Hauptknopf „Für diesen Tag eintragen“, auch vorab oder rückwirkend.</li><li>Heute heißt er „Heute eintragen“[[stempel]], daneben steht „Stempeluhr“[[/]].</li><li>„+ neuer Eintrag“ erscheint erst, wenn der Tag einen Eintrag hat[[stempel]] oder die Stempeluhr läuft[[/]].</li></ul><p><b>Bearbeiten</b> öffnet am Handy den ganzen Tag:</p><ul><li>Im Abschnitt <b>Art des Tages</b> füllt ein Tipp auf {schnellwahl} das Formular nur vor.</li><li>Arbeit füllt es mit deinem Tagessoll.</li><li>„Mehr“ klappt die Liste aller Arten auf. Ein ganzer Tag wie Urlaub leert dabei Stunden und Uhrzeiten.</li><li>„–“ darin nimmt eine Art weg. Gespeichert wird erst mit „Speichern“.</li><li>Der Abschnitt <b>Zeiten</b> hat die Tageserfassung (Stunden) und die Einzelerfassung (Kommen, Gehen, Pause[[zwei_orte]], der gemischte Tag[[/]]).</li><li>Dazu kommt das Feld <b>Notiz</b>.</li><li>Der Haken „Über … Stunden freigegeben“ erscheint erst an der Tagesgrenze und heißt wie sie. Ab Werk heißt er „Über 10 Stunden freigegeben“.</li></ul><p>Am Rechner steht der Tag rechts daneben.</p><ul><li>Enter springt zum nächsten Feld und speichert im letzten. Strg+Enter speichert immer.</li><li>Sind Eingaben noch nicht gespeichert, fragen <b>Schließen</b>, Esc, Tipp daneben und Zurück erst nach.</li><li>Am Rechner heißt der Knopf dafür <b>Änderungen verwerfen</b>.</li><li>In der Herbstnacht der Zeitumstellung zählt die doppelte Stunde mit.</li></ul>`},
  notiz: {titel: "Wozu dient die Notiz?", weg: "{weg_start}", text: `<p>Die Notiz ist ein freier Text zu einem Tag, höchstens 300 Zeichen. Damit hältst du fest, was den Tag besonders macht. Beispiele sind „Schulung in München“, „Feuerwehreinsatz 10–12 Uhr“, „Dienstreise“ oder „Besprechung beim Kunden“.</p><p>Hier schreibst du sie:</p><ul><li><b>Für heute:</b> auf dem <b>Live-Stand</b> in der Hauptkachel mit dem Knopf <b>Notiz</b>. Steht schon eine Notiz da, zeigt der Knopf ihre erste Zeile. <b>Speichern</b> oder Enter speichert, <b>Abbrechen</b> oder Escape verwirft die Eingabe. Bei Homeoffice und Büro in einem Kommen–Gehen öffnet der Knopf das Tag-Blatt. Während der Einrichtung fehlt er.</li><li><b>Für jeden Tag:</b> im Tag-Blatt im Feld <b>Notiz</b>.</li></ul><p>Hier steht sie:</p><ul><li>in den Tageszeilen der Seiten <b>Tag</b>, <b>Woche</b> und <b>Monat</b>, hinter Feiertag und Kommen–Gehen</li><li>in der <b>Suche</b>: Notizen sind durchsuchbar</li>[[krank]]<li>auf der Seite Krank in der Zeile der Krankheitsphase</li>[[/]][[ex_pdf]]<li>in der <b>Monatsübersicht als PDF</b> in der Spalte „Hinweis“</li>[[/]][[ex_office]]<li>in der Monatsübersicht als Excel-Datei, ebenfalls in der Spalte „Hinweis“</li>[[/]][[monatsnachweis]]<li>im <b>Monatsnachweis</b> in der Spalte „Anmerkung“. Den gibst du vielleicht beim Arbeitgeber ab. An Kranktagen, bei Kind krank und bei Krank im Dienst steht die Notiz dort nie (Schutz deiner Gesundheitsdaten).</li>[[/]][[ex_daten]]<li>in der CSV-Datei in der Spalte „notiz“</li>[[/]][[ex_kalender]]<li>nicht in der Kalender-Datei (.ics)</li>[[/]]</ul><p>Außerdem gilt:</p><ul>[[sync]]<li>Die Notiz wird mit deinen anderen Geräten synchronisiert.</li>[[/]]<li>Rückgängig nimmt das Speichern wieder zurück.</li><li>Die Zeiten des Tages ändert sie nie.</li><li>An einem Tag mit Abwesenheit speichert die App keine Notiz, die nur Art, Monat oder Datum wiederholt.</li><li>Ein Beispiel dafür ist „Urlaub Oktober“.</li></ul>`},
  kein_werktag: {titel: "Ein Tag zeigt „Zählt nicht: kein Werktag“", weg: "{weg_tag}", text: `<p>Erholungsurlaub[[angespart]], Angesparter Urlaub[[/]], Gleittag und Familientag zählen nur an Werktagen. Am Wochenende, an Feiertagen oder freien Tagen lässt sich so ein Tag nicht neu eintragen.</p><ul><li>Ein älterer Eintrag dort bleibt stehen, zählt aber nirgends. Das gilt auch für einen Tag, der später frei wurde.</li><li>Er zeigt <b>Zählt nicht: kein Werktag. Bitte ändern oder leeren.</b></li><li>Öffne ihn mit <b>Ändern oder leeren</b>.</li><li>Wähle eine andere Art (zum Beispiel Krank) oder <b>Tag leeren</b>.</li></ul>`},
  monat_raster: {titel: "Wie lese ich den Monat?", weg: "{weg_monat}", text: `<p>Der Monat öffnet als Kalender. Jeder Tag hat eine zarte Farbfläche und einen Buchstaben.</p><ul><li>Heute ist unterstrichen. Kommende Tage ohne Eintrag sind ohne Farbe.</li><li>Die Legende darunter nennt alles als kleine Chips.</li><li>Rot umrandet mit „!“ ist ein älterer Eintrag, der nicht zählt. Die Legende nennt den Grund.</li><li>Gründe sind kein Werktag oder ein Abschnitt mit 0 Std.</li><li>Rot gestrichelt sind Feiertage und eigene freie Tage[[planung]], beides auch im Blatt „Urlaub planen“[[/]].</li><li>Mit <b>Raster | Liste</b> wechselst du zur Liste. Die App merkt sich die Wahl auf diesem Gerät.</li><li>In der Liste zeigt ein späterer Tag ohne Eintrag blass sein Soll.</li><li>Ein Tipp auf einen Tag öffnet ihn auf der Seite Tag. Im breiten Fenster steht er dort gleich zum Eintragen rechts daneben.</li><li>Am Handy blätterst du in Tag, Woche und Monat auch durch Wischen nach links oder rechts.</li></ul><p>Zur Seite gehören diese Kacheln:</p><ul><li><b>Monatsübersicht</b></li>[[grenze]]<li><b>Prognose</b></li>[[/]]<li><b>Im Monat</b> mit den Zählern als Reihen. Abgeschaltete Module fehlen dort.</li>[[ex_pdf]]<li>Im Kopf der Kachel <b>Im Monat</b> speichert der Textknopf <b>Monatsübersicht als PDF</b> den Monat als PDF.</li>[[/]][[monatsnachweis]]<li>Darunter öffnet der Knopf <b>Monatsnachweis</b> den Nachweis des Monats.</li>[[/]]</ul>[[ex_pdf]]<p><b>Monatsübersicht als PDF</b> arbeitet wie die übrigen PDF-Knöpfe:</p><ul><li>Am Handy öffnet der Knopf das Teilen-Menü, auch als App vom Home-Bildschirm.</li><li>Die Android-App öffnet ihr Fenster zum Speichern.</li><li>Am Rechner fragt der Knopf mit „Speichern unter“ nach dem Ordner, wo der Browser das kann.</li><li>Sonst lädt er die Datei herunter.</li></ul>[[/]]`},
  suche_tage: {titel: "Wie finde ich einen Tag wieder?", weg: "{weg_suche}", text: `<p>Tippe oben auf die <b>Lupe</b> oder wähle {weg_suche}.</p><ul><li>Du suchst nach Text in der Notiz, nach Art[[zwei_orte]], Ort[[/]] und Zeitraum.</li><li>Schnellwahl für den Zeitraum: „Dieses Jahr“, „Letzte 12 Monate“ (ab Werk) oder „Alle Jahre“.</li><li>Die Suche startet nach kurzer Tipp-Pause von selbst.</li><li>Findet sie nichts, nennt die Meldung den Zeitraum mit dem Knopf „In allen Jahren suchen“.</li><li>Je Tag steht eine Zeile mit Datum, Art oder Ort, Zeit und Notiz, nach Monaten gruppiert.</li><li>Ein Tipp darauf öffnet den Tag.</li>[[zwei_orte]]<li>Ein Tag mit Homeoffice und Büro gilt als Büro-Tag.</li>[[/]]</ul>`},
  wochenziel: {titel: "Was zeigt das Wochenziel?", weg: "{weg_woche}", text: `<p>Die Kachel <b>Diese Woche</b> zeigt Ist, Soll der ganzen Woche und den Saldo der ganzen Woche. Die Kachel „Diese Woche“ auf dem Live-Stand nennt den Saldo bis heute.</p><ul><li>Ein Balken zeigt, wie viel vom Wochensoll geschafft ist.</li><li>Der beschriftete Strich markiert das Soll bis heute.</li><li>Darunter steht je Tag eine Zeile.</li><li>Freie Tage ohne Eintrag am Stück stehen als eine Zeile „Wochenende“ oder „Freie Tage“.</li><li><b>So zählt die Woche</b> klappt die Erklärung auf.</li><li>Das <b>Tagesziel</b> steht in der Kachel „Heute“ des Live-Stands, etwa „Bis 16:12 für dein Tagessoll“.</li><li>Die Pause ist eingerechnet[[tagesgrenze]], höchstens bis zur {grenze_name}[[/]].[[stempel]] Bei laufender Uhr wechselt das Tagesziel mit der Uhrzeit.[[/]]</li>[[gleitzeit]]<li>Die Woche zählt Soll und Saldo wie das Gleitzeit-Konto erst ab seinem Beginn. Tage davor zählen nicht.</li><li>Der Beginn sind die Startwerte, sonst der erste Eintrag, spätestens heute.</li>[[/]]</ul>`},
  pause: {titel: "Pause und Tagesgrenze", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Die Pflichtpause kommt aus deiner Pausenregel: <b>{pausenregel}</b>.[[!pausen]] Bei dir gilt keine Pausenregel, die App zieht keine Pause ab.[[/]]</p><ul>[[pausen]]<li>Lücken zwischen deinen Einträgen und Pausen von Hand zählen an.</li><li>Nur der Rest geht vom letzten Eintrag ab.</li><li>Ein Eintrag mit Pause 00:00 bekommt keine Pflichtpause. Leer heißt: nach Regel.</li><li>Die Pause von Hand trägst du als hh:mm ein, zum Beispiel 00:30. Etwas anderes lehnt die App ab.</li><li>Jede Stufe zählt anteilig. Über {pause_ab} Std. sind es {pause_dauer}.</li><li>Bei {pause_zwischen} sind es genau {pause_zwischen_min} Minuten, ab {pause_voll} die volle Pause.</li>[[/]][[stempel]]<li>„Pause“ an der Stempeluhr bucht Gehen, „Weiter“ wieder Kommen. Den Knopf gibt es auch in der Hauptkachel.</li><li>Die Lücke dazwischen ist deine Pause.</li><li>„Weiter“ zeigt jede Oberfläche, die mit denselben Daten arbeitet. Das gilt auch für jedes Gerät, das mit dir synchronisiert.</li><li>Solche Oberflächen sind die Seite des Servers in einem anderen Browser oder die freigegebene Oberfläche der Windows-App.</li><li>„Pause nicht beendet“ meldet die App nur, wenn danach an diesem Tag noch nichts gebucht ist.</li>[[/]]<li>Mehr als 24 Stunden nimmt die App nie an. Zur Zeit über der Tagesgrenze siehe Kappzeit.</li></ul>`},
  zeit_kurz: {titel: "Wie tippe ich Zeiten kurz und wie speichere ich schnell?", weg: "{weg_tag}", text: `<p>Uhrzeit und Dauer tippst du kurz. Beim Verlassen des Felds macht die App daraus eine Zeit:</p><ul><li>„830“, „8.30“ oder „8,30“ wird 08:30, „8“ wird 08:00 und „1745“ wird 17:45.</li><li>In Feldern für eine Pause wird „30“ zu 00:30, „1,5“ oder „130“ zu 01:30.</li><li>Drei Ziffern sind Stunden und Minuten: „120“ ist 01:20, nicht 120 Minuten.</li><li>Bei Stunden und Dienstbefreiung wird „8“ zu 08:00 und „7,5“ zu 07:30.</li><li>Was sich nicht eindeutig lesen lässt, lehnt die App ab und nennt die Kurzform.</li></ul><p>Schnell speichern:</p><ul><li>Im Blatt eines Tages springt <b>Enter</b> zum nächsten Feld und speichert im letzten.</li><li>In den anderen Blättern speichert Enter gleich. <b>Strg+Enter</b> speichert immer.</li><li>Fehlen weitere Arbeitstage ohne Eintrag, speichert <b>Speichern und weiter (noch 3)</b> und öffnet den nächsten.</li><li>Fehlt kein weiterer Tag, gibt es den Knopf nicht. Ein Fehler beim Speichern bleibt im Blatt.</li></ul>`},
  pausenleiste: {titel: "Pausen auf einen Blick", weg: "{weg_tag}", text: `<p>Unter {weg_tag} steht oben die Kachel <b>Heute</b>, an anderen Tagen der Wochentag. An Arbeitstagen zeigt sie Ist, Soll und Saldo als drei Zahlen, künftige Tage ohne Saldo.</p><p>Darunter zeigt eine Leiste den Tag über die Regelarbeitszeit:</p><ul><li>Homeoffice und Büro in ihren Farben</li><li>Lücken schraffiert</li><li>die abgezogene Pflichtpause gestreift am Ende ihres Eintrags</li><li>Kappzeit grau</li></ul><ul><li>Darunter steht als Text, woraus die Pause besteht: Lücke, Pause von Hand, Pflichtpause.</li><li>Dort steht auch, von welchem Eintrag sie abgeht.</li><li>Keine Leiste haben Tage nur mit Stunden ohne Uhrzeiten und Tage vor dem 26.11.2026.</li><li>Auch Tage, die mit anderen Regeln gespeichert wurden, haben keine Leiste.</li>[[stempel]]<li>Läuft die Uhr, nennen Live-Stand und Stempeluhr, ab wann die Pflichtpause abgeht und wie viel noch fehlt.</li>[[/]]</ul>`},
  kappzeit: {titel: "Was ist Kappzeit?", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Kappzeit ist gearbeitete Zeit, die nicht zählt:</p><ul><li>vor dem Beginn und nach dem Ende der Regelarbeitszeit (ab Werk 06:00 bis 20:00), auch mit Freigabe</li><li>ohne Freigabe am Tag alles über der Tagesgrenze (ab Werk 10 Stunden nach der Pause)</li></ul><p>Der Haken für die Freigabe heißt wie die Grenze, etwa „Über 9 Stunden freigegeben“.</p><p>Hier siehst du sie:</p><ul><li>Die Seite Tag zeigt sie unter Soll und Ist mit dem Grund.</li><li>Die Monatsdatei (PDF, Excel), der Monatsnachweis mit Zeiten und die CSV „Alle Tage“ haben dann eine Spalte Kappzeit.</li><li>Die CSV des Monats hat die Spalte immer, leer an Tagen ohne.</li></ul><p>Beides stellst du unter {weg_einstellungen_arbeitszeit} ein oder ab, mit „gilt ab“ wie die anderen Regeln. Tage vor dem 26.11.2026 rechnen wie bisher.</p>`},
  gleitzeit: {titel: "[[gleittage+gleitzeit]]Was ist der Unterschied zwischen Gleittagen und Gleitzeit-Konto?[[/]][[gleittage+!gleitzeit]]Was sind Gleittage?[[/]][[!gleittage+gleitzeit]]Was ist das Gleitzeit-Konto?[[/]]", weg: "[[gleitzeit]]{weg_einstellungen_person}[[/]]", text: `[[gleittage]][[keine_gleittage]]<b>Gleittage</b> sind ganze freie Tage; bei dir sind keine vorgesehen.[[sonst]]<b>Gleittage</b> sind ganze freie Tage, höchstens <b>{gleittage_max}</b> im Jahr.[[/]][[/]][[gleittage+gleitzeit]] [[/]][[gleitzeit]]Das <b>Gleitzeit-Konto</b> ist Ist minus Soll über alle Tage plus dein Anfangsstand. Stimmt der Stand nicht, trägst du ihn mit Datum neu ein.[[/]]`},
  freizeitkonto: {titel: "Freizeitkonto und Wochenendarbeit", weg: "{weg_sondertage}", text: `<p>Arbeit an einem Samstag, Sonntag oder Feiertag zählt nicht zur Gleitzeit, sondern zum <b>Freizeitkonto</b>. Abgebaut wird es mit der Art <b>Freizeitausgleich</b> an einem Arbeitstag.</p><ul>[[stempel]]<li>Läuft die Stempeluhr an so einem freien Tag, zählt das Freizeitkonto auf dem Live-Stand und unter {weg_sondertage} mit.</li><li>Pflichtpause und Kappzeit sind dabei schon abgezogen. Die Gleitzeit bleibt stehen.</li>[[/]]<li>Unter {weg_sondertage} siehst du den Stand von heute.</li><li>Dort steht seit Beginn der Erfassung jeder Tag, an dem du es aufgebaut („Geleistet“) oder genommen hast.</li><li>Den Startstand legst du unter {weg_einstellungen_person} fest.</li></ul>`},
  gleitzeit_verlauf: {titel: "Was zeigt der Gleitzeit-Verlauf?", weg: "{weg_woche}", text: `<p>Die Kachel <b>Gleitzeit-Verlauf</b> zeigt den Stand deines Gleitzeit-Kontos:</p><ul><li>auf der Seite Tag die letzten 10 Tage</li><li>in der Woche die letzten 3 Wochen</li><li>im Monat die letzten 3 Monate</li><li>auf der Seite Jahr das ganze Jahr</li></ul><ul>[[gleitzeit_grenzen]]<li>Grenzlinien stehen bei {gleitzeit_linien}. Sie sind dünn und gedämpft.</li>[[/]]<li>Links stehen die Stunden, die Nulllinie ist kräftiger.</li><li>Deine Werte sind die kräftige Linie mit leichter Fläche.</li>[[gleitzeit_grenzen]]<li>Die Achse folgt deinen Werten. Eine Grenze weit davon steht als Pfeil mit ihrem Wert am Rand.</li>[[/]]<li>Unten stehen Tage, Kalenderwochen oder Monate.</li><li>Die laufende Uhr zählt hier nicht mit.</li>[[zutun]][[gleitzeit_grenzen]]<li>Liegt das Konto darüber, steht ein Hinweis in „Zu tun“.</li>[[/]]<li>Die Grenzen stellst du bei den Regeln ein. 0 heißt kein Hinweis.</li>[[sonst]]<li>Die Kachel „Zu tun“ ist bei dir aus, darum gibt es keinen Hinweis.</li>[[/]]</ul>`},
  kappung: {titel: "Was ist die Kappung der Gleitzeit?", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Ist die <b>Kappung der Gleitzeit</b> an, verfällt mit Ablauf des Stichtags ({kappung_stichtag}) das Plus über der Grenze ({kappung_grenze} Std.). </p><ul><li>Ein Minus bleibt, das Freizeitkonto auch.</li><li>Eine <b>genehmigte Übernahme</b> trägst du je Jahr in der Kachel „Übernahme der Gleitzeit“ ein, sie bleibt zusätzlich.</li><li>Ab Werk ist die Kappung nur bei „Beamte Bayern“ an, zum ersten Mal 2027.</li>[[zutun]]<li>Vier Wochen vorher warnt „Zu tun“.</li>[[/]]</ul>`},
  zutun: {titel: "Was zeigt die Kachel „Zu tun“?", weg: "{weg_start}", text: `<p>Die Kachel auf dem Live-Stand sammelt, worum du dich kümmern solltest: <b>rot</b> ist dringend, <b>gelb</b> bald.</p><ul><li>Rote und gelbe Einträge stehen direkt unter der Hauptkachel.</li><li>Reine Hinweise stehen als Kachel „Hinweise“ an ihrem Platz.</li><li>Je Eintrag führt ein Knopf zum Ziel.</li><li>Unter „Ausblenden“ blendet „Später“ einen Eintrag 7 Tage aus.</li><li>„Nicht mehr zeigen“ blendet ihn für immer aus, nicht für rote Einträge.</li><li>Beides gilt auch auf deinen anderen Geräten, sobald sie synchronisieren.</li>[[monatsnachweis]]<li>Beim Monatsnachweis hakt es nur den einen Monat ab.</li><li>Ganz aus ist diese Erinnerung ohne Namen und Arbeitgeber im Nachweis.</li>[[/]]</ul><p>Das meldet die Kachel:</p><ul>[[monat]]<li>Fehlen mehrere Arbeitstage, öffnet je Tag ein Knopf den Tag zum Nachtragen.</li><li>Bei mehr als 8 stehen erst die letzten 8 da.</li><li>„Alle Tage (N)“ zeigt alle (N ist ihre Zahl, etwa „Alle Tage (12)“).</li>[[/]][[sicherung]]<li>Nach {sicherung_tage} Tagen ohne Sicherung erinnert sie dich.</li><li>Mit eingerichtetem Synchronisieren meldet sie stattdessen, wenn es lange nicht lief.</li>[[!im_browser]]<li>Ist die Nachtsicherung oder ihre Probe fehlgeschlagen, steht das sofort rot da, auch mit Synchronisieren („Zur Sicherung“).</li>[[/]][[/]]<li>War die Gerätedatei beschädigt, meldet die Kachel 30 Tage lang rot, dass die App sie neu angelegt hat.</li><li>Passwort, Synchronisieren und Anmeldungen richtest du dann neu ein („Zum Synchronisieren“).</li>[[sync]]<li>Hinkt ein anderes Gerät seit mehr als 7 Tagen hinterher, steht das gelb da.</li><li>Welches Gerät es ist, zeigt {weg_sync} → Stand der Geräte.</li>[[/]][[sync+freigabe]]<li>Fragt die App „Ist das dein Heimnetz?“, bleibt die Freigabe für andere Geräte bis zu deiner Antwort zu.</li><li>„Bestätigen“ führt zur Frage.</li>[[/]][[gleitzeit+gleitzeit_grenzen]]<li>Liegt dein Gleitzeit-Konto über {gleitzeit_grenzen}, meldet sie das.</li>[[/]][[gleitzeit]]<li>Ist die Kappung der Gleitzeit an und verfällt am Stichtag ein Plus, warnt die Kachel vier Wochen vorher.</li><li>Ab 7 Tagen vorher ist die Warnung rot („Übernahme eintragen“).</li>[[/]][[monatsnachweis]]<li>Ab dem ersten Arbeitstag erinnert sie an den Monatsnachweis für den Vormonat.</li><li>Das gilt, wenn der Vormonat Einträge hat und Name oder Arbeitgeber in den Einstellungen stehen.</li>[[/]]<li>Hast du bei der Einrichtung „Ab heute“ gewählt, erinnert sie dich im selben Jahr einmal an die Startwerte.</li>[[in_android]]<li>Steht eine neue Version an, fehlt vielleicht die Erlaubnis „Unbekannte Apps installieren“.</li><li>„Updates automatisch installieren“ braucht sie. Eine eigene Zeile mit „Einstellung öffnen“ führt dorthin.</li>[[/]]</ul>[[grenze]]<p>Warnt die Quote-Ampel auf dem Live-Stand schon, fehlt derselbe Hinweis hier.</p>[[/]]`},
  urlaub: {titel: "Wie funktioniert der Urlaub?", weg: "{weg_urlaub} → Erweitert", text: `<p>Dein Anspruch an Erholungsurlaub: <b>{urlaub_tage} Tage</b> im Jahr. Er folgt deiner Regel „Urlaubstage pro Jahr“, solange du für ein Jahr keinen eigenen Wert einträgst.</p><ul><li>Neben dem Jahresanspruch steht „nach Regel“ oder „von Hand“.</li><li>Mit <b>Wieder nach Regel</b> fällt der eigene Wert weg. Hat eine ältere Version der App für ein Jahr schon einen Anspruch gespeichert, steht es auf „von Hand“.</li><li>Der Resturlaub geht von selbst ins nächste Jahr, mit Frist (siehe unten).</li><li>Den Übertrag kannst du von Hand korrigieren.</li><li>Urlaub trägst du nur als ganzen Tag ein.</li><li>Das geht auch über das Verfügbare hinaus, zum Beispiel als Vorgriff. Dann steht „Im Minus“.</li>[[angespart]]<li>Erholungsurlaub und Angesparter Urlaub sind getrennte Konten.</li>[[/]]</ul>`},
  zusatzurlaub: {titel: "Zusatzurlaub (z. B. bei Schwerbehinderung)", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Zusatzurlaub erhöht den Jahresanspruch. Die Seite Urlaub zeigt ihn als „davon Zusatzurlaub“. Ab Werk gibt es keinen. Bei <b>Schwerbehinderung</b> sind es 5 Tage bei 5 Arbeitstagen pro Woche, sonst anteilig.</p><ul><li>Das regelt § 208 SGB IX, für Beamte Bayern genauso.</li><li>Beginnt oder endet die Schwerbehinderung im Jahr, gibt es 1/12 je vollem Monat.</li><li>Jeder Bruchteil wird zu deinen Gunsten aufgerundet (4,17 auf 5).</li><li>Wechseln deine Arbeitstage, zählt die Woche mit mehr Tagen.</li><li>Der <b>eigene Wert</b> (0 bis 30 Tage) gilt für das ganze Jahr.</li><li>Genommen wird erst ein Rest aus dem Vorjahr, dann der Zusatzurlaub, dann der normale Urlaub.</li><li>Ein Rest an Zusatzurlaub wird nicht angespart. Bei <b>Beamten Bayern</b> verfällt er am 30.06.</li><li>Gleichgestellte (GdB 30/40 mit Gleichstellung) haben keinen Zusatzurlaub.</li></ul>`},
  elternzeit_kuerzen: {titel: "Urlaub in der Elternzeit", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>In der Elternzeit brauchst du keinen Urlaub. Das gilt für jeden Abschnitt mit 0 Std.:</p><ul><li>etwa Altersteilzeit (frei), Unbezahlter Urlaub, Mutterschutz, auch Teilzeit mit 0 Std.</li><li>Erholungsurlaub, Angesparter Urlaub, Gleittag und Familientag lassen sich dort nicht eintragen.</li><li>Ältere Einträge bleiben stehen, zählen aber nicht.</li><li>Sie zeigen „Zählt nicht: Elternzeit (0 Std.). Bitte ändern oder leeren.“</li><li>Bei anderen Abschnitten steht dort ihre Art wie in der Auswahl, etwa „Teilzeit (0 Std.)“.</li></ul><p>Urlaub kürzen:</p><ul><li>Dafür gibt es <b>Urlaub bei Elternzeit kürzen (§ 17 BEEG)</b> in den Regeln, ab Werk aus.</li><li>Dann sinkt der Erholungsurlaub je vollem Kalendermonat Elternzeit um 1/12.</li><li>Die App rundet zu deinen Gunsten auf ganze Tage auf (30 Tage, 3 Monate: 23).</li><li>Elternteilzeit und Zusatzurlaub kürzt die App nicht.</li>[[angespart]]<li>Die Grenze fürs Ansparen rechnet mit dem gekürzten Erholungsurlaub.</li>[[/]]</ul>`},
  resturlaub: {titel: "Bis wann gilt mein Resturlaub?", weg: "{weg_urlaub} → Erweitert", text: `<p>Resturlaub aus 2025 und späteren Jahren gilt nur bis zu einer Frist (erste Frist 2026). Sie hängt vom <b>Dienstverhältnis</b> ab.</p><ul><li>Das Dienstverhältnis wählst du unter {weg_einstellungen_arbeitszeit}. Es gilt ab 01.01. des Jahres.</li><li>Urlaub vor der Frist nimmt zuerst den Resturlaub.</li><li>„Zu tun“ erinnert sechs Wochen vorher.</li></ul><p>Die Fristen:</p><ul><li><b>Beamte Bayern:</b> Er gilt bis 30.06. Danach spart die App ihn selbst an, nutzbar ab 01.07.</li><li>Angespart wird höchstens die Hälfte des Jahresurlaubs ohne Zusatzurlaub in ganzen Tagen, höchstens 15 Tage.</li><li>Was darüber liegt oder ohne das Modul „Angesparter Urlaub“ übrig ist, verfällt.</li><li><b>Eigene Frist</b> (andere Beamte, etwa im Bund oder in anderen Ländern): Er gilt bis zu dem Tag, den du einträgst.</li><li>Der 29.02. geht dabei nicht.</li><li>Danach wird er wie bei Beamten in Bayern angespart, wenn du das wählst. Sonst verfällt er.</li><li>Ansparen geht nur mit dem Modul „Angesparter Urlaub“.</li><li>Bei „Eigene Frist“ ist die Kappung der Gleitzeit ab Werk aus.</li><li><b>Angestellte und andere:</b> Er gilt bis 31.03. und verfällt danach voraussichtlich.</li><li>Das gilt nur, wenn dein Arbeitgeber vorher darauf hingewiesen hat. Sonst setzt du „Resturlaub behalten“.</li></ul>`},
  angespart: {titel: "Wie funktioniert Angesparter Urlaub?", weg: "{weg_urlaub} → Erweitert", text: `<p>Angesparter Urlaub gilt nur für Beamte. Für Angestellte gilt die gesetzliche Regel ohne Ansparen.</p><ul><li>Beamte sind hier das Dienstverhältnis „Beamte Bayern“ nach UrlMV oder „Eigene Frist“ mit „Rest nach der Frist ansparen“.</li><li>Er ist ein eigenes Konto neben dem Erholungsurlaub und wird je Herkunftsjahr geführt.</li><li>Du nimmst ihn mit der Art „Angesparter Urlaub“, das älteste Konto zuerst.</li>[[zutun]]<li>90 Tage vor dem Verfall erinnert „Zu tun“ mit Datum.</li>[[/]]<li>Für Beamte Bayern legt die App das Konto nach dem 30.06. selbst an.</li></ul><p>Brauchst du ihn nicht, schalte das Modul unter <b>{weg_einstellungen_module}</b> ab.</p>`},
  familientage: {titel: "Familientage", weg: "{weg_urlaub} → Erweitert", text: `Familientage gelten vor allem für Beamte, zum Beispiel in Bayern. Du tauschst 10 % der Arbeitszeit gegen bis zu {familientage_max} freie Tage im Jahr. Sie sind ab Werk aus, du schaltest sie je Jahr ein (lehnt die App ab, springt der Schalter zurück). Brauchst du sie nicht, schalte das Modul unter <b>{weg_einstellungen_module}</b> ab.`},
  sondertage: {titel: "[[sonderurlaub+kind_krank]]Was sind Sonderurlaub und Kind krank?[[/]][[sonderurlaub+!kind_krank]]Was ist Sonderurlaub?[[/]][[!sonderurlaub+kind_krank]]Was ist Kind krank?[[/]]", weg: "{weg_sondertage}", text: `<p>[[sonderurlaub+kind_krank]]Sonderurlaub und Kind krank sind eigene Arten[[sonst]][[sonderurlaub]]Sonderurlaub ist eine eigene Art[[sonst]]Kind krank ist eine eigene Art[[/]][[/]] für einen ganzen Arbeitstag. Ein solcher Tag gilt als erfüllt wie Urlaub. Vom Erholungsurlaub geht nichts ab.</p><ul>[[sonderurlaub]]<li>Sonderurlaub, etwa mit Bezügen, hat einen eigenen Zähler und lässt sich wie Urlaub planen.</li><li>Einen längeren Zeitraum ohne Bezüge legst du als Abschnitt „Unbezahlter Urlaub (0 Std.)“ an.</li><li>Das geht unter {weg_einstellungen_arbeitszeit}.</li>[[/]][[kind_krank]][[kk_eigen]]<li>Für Kind krank hast du {kind_krank_max} Tage im Jahr selbst eingetragen.</li>[[sonst]]<li>Kind krank hat ein Jahreslimit. Bei dir: {kind_krank_dienst}, also {kind_krank_max} Tage im Jahr {jahr}.</li>[[/]]<li>Die Zahlen folgen dem Gesetz (Stand 19.11.2026) und können sich ändern. Sie sind keine Rechtsauskunft.</li><li>Die Vorgabe wählst du unter {weg_einstellungen_arbeitszeit}. Dann zeigt das Feld ihre Tage für das gezeigte Jahr.</li><li>Bei „Eigener Wert“ bleibt die Zahl.</li>[[/]]</ul>`},
  planung: {titel: "Urlaub planen", weg: "{weg_urlaub} → Urlaub planen", text: `<p>Hier trägst du kommende Tage ein ({plan_arten}). Das Blatt „Urlaub planen“ öffnet der Knopf in der Kachel „Erholungsurlaub“.</p><ul><li>Wähle die Art, tippe im Monat den ersten und dann den letzten Tag an und bestätige mit „Eintragen“.</li><li>Die Vorschau zeigt, wie viele Tage abgehen. Wochenenden und Feiertage zählen nicht.</li><li>Sie zeigt auch je Konto, wie viele Tage danach bleiben.</li><li>Bei Erholungsurlaub bucht <b>Davon Angesparter Urlaub</b> die ersten Tage vom Angesparten Urlaub, ältestes Konto zuerst.</li><li>Urlaub und Sondertage springen nicht von selbst ins Folgejahr. Sie zeigen das laufende oder das zuletzt gewählte Jahr.</li><li>Ins Folgejahr blätterst du mit „›“. Oder du tippst auf den Titel („Dezember 2026“) und wählst den Monat.</li><li>Dort steht das Jahr mit ‹ ›, darunter die zwölf Monate.</li><li>Escape schließt die Wahl, deine Auswahl bleibt.</li><li>Im Dezember erinnert „Zu tun“ an die Planung des Folgejahres und führt dich dorthin.</li><li><b>In Kalender übernehmen</b> gibt die Zeiträume an den Kalender deines Geräts.</li></ul>`},
  brueckentage: {titel: "Wo lohnt sich ein Brückentag?", weg: "{weg_urlaub} → Brückentage", text: `<p>Die Kachel „Brückentage“ zeigt für das gewählte Jahr oben die 3 besten Vorschläge, je Feiertag nur einen. Darum sind es auch mal weniger.</p><ul><li>Darunter stehen eingeklappt unter „Alle N Vorschläge“ (N ist ihre Zahl, etwa „Alle 12 Vorschläge“) alle nach Monat und Datum.</li><li>Dort stehen auch weitere für denselben Feiertag, bis zu 25 je Jahr und nur künftige.</li><li>Ein Vorschlag hat bis zu 6 Urlaubstage und bringt mindestens doppelt so viele freie Tage.</li><li>Die Zeile nennt Urlaubstage und Tage am Stück, etwa „3 Urlaubstage · 10 Tage am Stück“.</li><li>Darunter steht, was der Feiertag schenkt, etwa „+1 Tag geschenkt durch Mo 01.11. (Allerheiligen)“.</li><li>Geschenkt sind Feiertage an Tagen, an denen du sonst arbeitest.</li><li>Ein Feiertag am Wochenende oder an deinem freien Teilzeit-Tag schenkt nichts.</li><li>Die Sterne zeigen, wie viel er bringt.</li><li>3 Sterne bei mindestens einem geschenkten Tag je Urlaubstag, 2 bei einem je zwei Urlaubstage, sonst 1.</li><li>Ist an einem seiner Urlaubstage schon etwas eingetragen, auch geplanter Urlaub, verschwindet der Vorschlag.</li><li>Das gilt auch, wenn nur ein Tag belegt ist.</li><li>Ein Ausrufezeichen heißt: mehr als dein Rest an Erholungsurlaub (ohne Angesparten Urlaub), planen kannst du trotzdem.</li><li>In einer Elternzeit oder einem anderen Abschnitt ohne Stunden schlägt die App keinen Tag vor.</li><li>Ein Vorschlag direkt davor oder danach zählt nur die freien Tage außerhalb.</li></ul><p>[[planung]]Antippen öffnet das Blatt „Urlaub planen“ mit diesen Tagen. Eingetragen wird erst mit „Eintragen“.[[sonst]]Den Urlaub trägst du dann selbst im Kalender ein.[[/]]</p>`},
  feiertage: {titel: "Feiertage, freie Tage und Faschingsdienstag", weg: "{weg_einstellungen_arbeitszeit}", text: `Feiertage gelten für <b>{bundesland}</b>, die App rechnet sie selbst aus. Der 24.12. ist {heiligabend}, der 31.12. {silvester}, der Faschingsdienstag {fasching}.[[by]] Der 15.08. (Mariä Himmelfahrt) ist bei dir {himmelfahrt}.[[/]] Eigene Feiertage legst du bei den Regeln an.`},
  eigene_feiertage: {titel: "Kann ich eigene Feiertage anlegen?", weg: "{weg_einstellungen_arbeitszeit}", text: `In der Kachel <b>Feiertage</b> legst du eigene freie Tage an, einmalig oder jedes Jahr, sie wirken wie gesetzliche Feiertage. Einen berechneten Feiertag kannst du dort auch abwählen, dann ist er ein normaler Arbeitstag. Die App lädt dafür keinen Kalender aus dem Internet. Der 01.05. heißt „Tag der Arbeit“, ein eigener Feiertag am selben Tag ist eine Doppelung und wird abgewiesen.`},
  jahreswechsel: {titel: "Was passiert beim Jahreswechsel?", weg: "{weg_start}", text: `Im Januar führt die Kachel <b>Jahreswechsel</b> auf dem Live-Stand durch das alte Jahr: Gleitzeit-Stand prüfen, Homeoffice-Übersicht laden und sichern. Jeder Schritt erscheint nur mit seinem Modul, erledigte merkt sich die App auf allen Geräten. Ab Februar ist die Kachel weg.`},
  krank: {titel: "Krankheit und Attest", weg: "{weg_krank}", text: `<p>Mehrere Tage am Stück trägst du mit <b>Krank eintragen</b> ein, rückwirkend und bis 7 Tage im Voraus.</p><ul><li>Tippe im Kalender auf den ersten und den letzten Tag.</li><li>Das Attest-Datum ist freiwillig.</li><li>Mit „Rückgängig“ in der Leiste nimmst du danach alles zurück.</li><li>Kranktage zählen nur an Arbeitstagen. Wochenenden, Feiertage und freie Tage lässt die App aus.</li><li>Tage mit Arbeitszeit, Urlaub oder „Krank im Dienst“ bleiben, wie sie sind. Die Vorschau nennt sie.</li><li>Kranktage am Stück bilden eine Phase. Nach 3 Tagen trägst du das Attest-Datum ein.</li><li>Ein Tag mit der Art „Krank mit Attest“ zählt auch ohne Datum als Attest.</li></ul><p><b>Krank im Dienst</b> ist kein Kranktag:</p><ul><li>Die gearbeitete Zeit zählt als {ort_arbeit}.</li><li>Die fehlende Zeit bis zum Tagessoll füllt die App auf.</li>[[quote]]<li>Für die Quote zählt nur die gearbeitete Zeit.</li>[[/]]</ul>`},
  homeoffice_modus: {titel: "Homeoffice: mit Grenze, ohne Grenze, kein oder nur Homeoffice", weg: "{weg_einstellungen_arbeitszeit}", text: `Bei den Regeln stellst du ein, was für dich gilt, jetzt: <b>{ho_modus}</b>. <b>Mit Grenze</b> rechnet die App die Quote und warnt, <b>ohne Grenze</b> steht die Quote nur zur Info da. Bei <b>kein Homeoffice</b> gibt es nur Büro, bei <b>nur Homeoffice</b> keine Quote. Schon eingetragene Zeiten bleiben erhalten.`},
  attest_nachtragen: {titel: "Wie trage ich das Attest-Datum nach?", weg: "{weg_krank}", text: `<p>Fehlt einer Krankheitsphase das Attest („Attest fehlt“ oder „ohne Attest“), steht unten in ihrer Kachel der Knopf <b>Attest-Datum eintragen</b>.</p><ul><li>Im kleinen Blatt wählst du das Datum.</li><li>Es gilt für alle Tage der Phase. Sie zählen dann als „Krank mit Attest“.</li><li>Das gilt auch über ein Monatsende hinweg.</li><li>Tage mit „Krank im Dienst“ in der Phase bleiben, wie sie sind.</li><li>Der Knopf „Zur Phase …“ in der Kachel „Attest fehlt“ führt zur ersten Phase, der das Datum fehlt.</li></ul>`},
  quote: {titel: "[[grenze]]Was bedeutet die Homeoffice-Quote und die Grenze?[[sonst]]Was bedeutet die Homeoffice-Quote?[[/]]", weg: "[[grenze]]{weg_horest}[[sonst]]{weg_jahr}[[/]]", text: `Die Quote ist die Homeoffice-Zeit geteilt durch die ganze Arbeitszeit, minutengenau. [[grenze]]Die Grenze liegt bei <b>{grenze} %</b>: Genau {grenze} % sind erlaubt, rot wird es erst darüber.[[sonst]]Bei dir gibt es keine Grenze, die Quote steht nur zur Info da.[[stempel]] Läuft die Stempeluhr seit heute, rechnet die App die Quote jede Minute neu.[[/]][[/]] Ein Tag mit Homeoffice und Büro zählt als Büro-Tag.[[krank]] Bei „Krank im Dienst“ zählt nur die gearbeitete Zeit.[[/]]`},
  quote_ampel: {titel: "Was zeigt die Quote-Kachel?", weg: "{weg_monat}", text: `<p>Die Quote-Kacheln <b>Quote Monat</b> und <b>Quote Jahr</b> stehen auf dem Live-Stand und auf den Seiten Monat und Jahr. Auf dem Live-Stand blendest du sie unter „Kacheln anpassen“ aus.</p><ul><li>Links steht der Ring mit deiner Quote in der Farbe der Ampel.</li><li>Die kleine Spitze außen am Ring zeigt deine Grenze.</li><li>Rechts stehen Ampel-Wort mit Zeichen, Satz und Zahlen.</li><li>Die Ampel gibt es nur für den laufenden oder einen künftigen Zeitraum.</li><li>Sie zeigt, wie viel Büro-Zeit du bis Monatsende bzw. bis 31.12. noch brauchst.</li><li>Dann liegt die Quote nicht über {grenze} %.</li><li>Gerechnet wird mit dem Soll der restlichen Arbeitstage, ohne Urlaub und Feiertage.</li></ul><p>Die Ampel:</p><ul><li><b>Im Rahmen</b> (grün, Häkchen): keine Büro-Zeit mehr nötig</li><li><b>Büro-Zeit nötig</b> (gelb, Dreieck): mit der genannten Büro-Zeit noch zu schaffen</li><li><b>Nicht zu halten</b> (rot, Achteck): auch mit Büro an allen restlichen Tagen nicht mehr zu schaffen</li></ul><p>Die Farbe zeigt immer das Ende des Zeitraums.</p><ul><li>Ring, Prognose und das Kästchen neben dem Ring auf der Seite Monat haben die Farbe der Ampel.</li><li>Das Kästchen sagt, wo deine Quote gerade steht, etwa „Gerade über der <span class="am-stueck">{grenze}-%-Grenze</span>“.</li><li>Gelb heißt: Bis zum Ende ist noch Büro-Zeit nötig, egal wo die Quote gerade steht.</li><li>Ohne Ampel (vergangener Zeitraum) ist rot, was über der Grenze liegt.</li></ul><p>Läuft die Stempeluhr seit heute, rechnet die App jede Minute neu, nach Kommen oder Gehen sofort.</p><ul><li>Das gilt für Ring, Prozent, Zahlen und Ampel des laufenden Monats und Jahres.</li><li>Auf den Seiten Monat und Jahr gilt es auch für die Summen.</li><li>Dort gilt es auch für die Zeile von heute bzw. des laufenden Monats.</li></ul>`},
  spielraum: {titel: "Was zeigt „HO-Spielraum“?", weg: "{weg_horest}", text: `<p>Der Spielraum zeigt, wie viel Homeoffice du noch dazunehmen kannst, ohne über {grenze} % zu kommen. Dabei arbeitest du an den restlichen Tagen nach Soll.</p><ul><li>Oben in den Kacheln für Monat und Jahr zeigt ein Ring die Quote bis heute.</li><li>Daneben steht „Gearbeitet“: Homeoffice und Büro, die Basis der Quote.</li>[[krank]]<li>Die „Ist-Zeit“ auf Monat und Jahr enthält dazu die bei „Krank im Dienst“ aufgefüllte Zeit.</li>[[/]]<li>Unter <b>Büro pro Woche</b> nimmst du eine feste Zahl Büro-Tage pro Woche an und siehst die Quote zum Jahresende.</li><li>Die Zahl ist 0 bis 5 oder „Automatisch“ nach dem Schnitt deiner gebuchten Wochen.</li></ul>`},
  uebersicht: {titel: "Was steht in der Homeoffice-Übersicht?", weg: "{weg_steuer}", text: `<p>Pro Jahr stehen darin die Tage im Homeoffice und im Büro, die Stunden[[quote]] und die Quote[[/]]. [[krank]] Die Kranktage stehen zusätzlich als Zeiträume mit Attest-Datum.[[/]] Dazu kommt die Zahl dieser Tage:</p><ul>{uebersicht_tage}</ul><ul><li>Seite und Dateien zeigen nur, was im Jahr vorkommt.</li><li>Zeilen mit 0 fallen weg, etwa Tage in Elternzeit.</li><li>Tage im Homeoffice und im Büro, Stunden[[quote]] und Quote[[/]] stehen immer da.</li></ul>`},
  jahresrueckblick: {titel: "Was zeigt der Jahresrückblick?", weg: "{weg_jahr}", text: `Die Seite Jahr zeigt [[quote]]Quote, [[/]]Stunden[[krank]], Kranktage[[/]][[gleitzeit]] und den Verlauf des Gleitzeit-Kontos[[/]]. Darunter stehen alle Monate als Tabelle.[[ex_pdf]] „Jahres-PDF“ speichert den Rückblick mit allen Monaten.[[/]][[quote]] Am breiten Bildschirm stehen der Ring links und die Zahlen rechts daneben.[[/]]`},
  monatsnachweis: {titel: "Was steht im Monatsnachweis?", weg: "{weg_monatsnachweis}", text: `<p>Der Nachweis für deinen Arbeitgeber ist eine Datei[[ex_pdf]] als PDF[[/]][[ex_pdf+ex_office]] oder[[/]][[ex_office]] für Word[[/]]. Ab Werk ist er nur im Profil „Nur Büro“ an, sonst schaltest du ihn unter Module ein.</p><p>Das steht darin:</p><ul><li>oben Name, Arbeitgeber und Personalnummer aus den Einstellungen</li><li>jeder Tag mit Stunden und der Spalte „Anmerkung“</li><li>mit dem Schalter „mit Beginn und Ende“ auch Kommen, Gehen und Pause</li><li>die Summen: Arbeitsstunden immer, freie Tage nur, wenn es sie im Monat gibt</li><li>Erholungsurlaub[[angespart]] und Angesparter Urlaub getrennt[[/]], gezählt wie auf der Seite Urlaub, also nicht in der Elternzeit</li><li>ein älterer Eintrag, der nicht zählt, mit „Zählt nicht“</li></ul><p>Zeitumstellung:</p><ul><li>Reicht die Zeit eines Tages über die Zeitumstellung, steht „Zeitumstellung“ in der Spalte „Anmerkung“. Ein Beispiel ist 22:00 bis 04:00 (+1) in der Herbstnacht.</li><li>In der App steht der Hinweis in der Zeile des Tages.</li><li>Dann ergibt Kommen bis Gehen minus Pause eine Stunde mehr oder weniger als die Stunden.</li></ul><p>Was nicht darin steht:</p><ul><li>Quote, Homeoffice und Büro stehen nicht darin. Kranktage stehen nur als „abwesend“ da.</li><li>Deine Notiz steht wörtlich in der Spalte „Anmerkung“. Schreib dort nichts, was dein Arbeitgeber nicht lesen soll.</li><li>An Kranktagen, bei Kind krank und bei Krank im Dienst lässt die App die Notiz weg.</li></ul><p>So öffnest du ihn:</p><ul><li>Auf der Seite Monat öffnet ihn der Knopf „Monatsnachweis“ in der Kachel „Im Monat“ für den gezeigten Monat.</li><li>Über das Menü ohne Monat öffnet er bis zum zehnten Tag den Vormonat, solange „Zu tun“ an dessen Nachweis erinnert.</li><li>Sonst öffnet er den laufenden Monat. „Heute“ springt immer zum laufenden Monat.</li></ul>`},
  unterschrift: {titel: "Unterschrift im Monatsnachweis", weg: "{weg_monatsnachweis}", text: `Ab Werk stehen am Ende des Nachweises zwei Spalten: links „Ort, Datum“, rechts „Unterschrift“ mit deinem Namen in Großbuchstaben. Mit dem Schalter „Zweite Unterschrift“ kommt eine dritte Spalte für „Vorgesetzter/Vorgesetzte“ dazu. Der Ort ist ab Werk leer, das Datum steht ab Werk auf „leer (von Hand)“.`},
  export: {titel: "Export und Teilen", weg: "{weg_export}", text: `<p>Hier erstellst du Dateien und gibst sie weiter. „Teilen statt Herunterladen“ öffnet das Teilen-Menü deines Geräts für Mail, Nachrichten oder andere Apps. Am Handy als App vom Home-Bildschirm öffnet es immer.</p><ul><li>Freie Tage und Abwesenheiten stehen in den Dateien nur, wenn es sie im Zeitraum gibt.</li><li>Ein älterer Eintrag, der nicht zählt, steht mit „Zählt nicht“ darin. In der CSV steht das in der Spalte „hinweis“.</li><li>Im Kalender steht so ein Eintrag gar nicht.</li><li>Eine ungültige Zahl steht in der Excel-Datei als leere Zelle.</li><li>Die CSV des Monats hat feste Spalten. Kappzeit und Hinweis stehen hinten, leer, wenn nichts. So passen mehrere Monate untereinander.</li>[[dienstbefreiung]]<li>Hat ein Tag stundenweise Dienstbefreiung, kommen dahinter zwei Spalten dazu.</li>[[/]]</ul>[[sicherung]]<p>Die ganze Datenbank lädst du unter <b>{weg_sicherung}</b> mit „Sicherung herunterladen“.</p>[[/]]`},
  exporte: {titel: "Welche Formate gibt es?", weg: "{weg_export}", text: `Es gibt {export_formate}. [[ex_pdf]]PDF eignet sich zum Lesen und Drucken. [[/]][[ex_office]]{office_formate} öffnest du im Office-Programm. [[/]][[ex_daten]]CSV ist für andere Programme.[[/]]`},
  sicherung: {titel: "Wie sichere ich meine Daten?", weg: "{weg_sicherung}", text: `<p>Sobald Tage eingetragen sind, [[am_server]]sichert der Server jede Nacht um 03:10 Uhr in seinen Datenordner. Fällt eine Sicherung aus, holt er sie beim Start nach. Er[[sonst]][[im_browser]]sichert die Web-App beim ersten Start eines Tages in den Speicher des Browsers[[sonst]]sichert die App beim ersten Start eines Tages in den Datenordner. Bleibt sie über Mitternacht offen, sichert sie am neuen Tag[[/]]. Sie[[/]] behält die letzten sieben Sicherungen.</p><ul>[[zutun]]<li>[[sync]]Ohne Synchronisieren erinnert[[sonst]]Bei dir erinnert[[/]] „Zu tun“ nach {sicherung_tage} Tagen ohne Sicherung.</li>[[sonst]]<li>Die Kachel „Zu tun“ ist bei dir aus, die App erinnert dich nicht.</li>[[/]]</ul>[[im_browser]][[sonst]]<p>Nach jeder automatischen Sicherung (beim Start[[am_server]] und nachts[[/]]) prüft die App sie:</p><ul><li>Sie spielt die Sicherung zur Probe in eine Wegwerf-Datenbank ein, ohne deine Daten anzufassen.</li><li>Die Seite nennt die letzte Probe.</li><li>Scheitert eine Sicherung oder ihre Probe, zeigt die Seite das in Rot[[zutun]], und „Zu tun“ meldet es sofort[[/]].</li></ul>[[/]]<p>Die Seite hat drei Abschnitte in der Reihenfolge der Tätigkeit:</p><ul><li><b>Sichern</b> ([[am_rechner]]Sicherung herunterladen[[sonst]][[am_server]]Sicherung herunterladen[[sonst]]verschlüsselte Sicherung mit Ziel und Passwort, dazu die Datenbank als Datei[[/]][[/]])</li><li><b>Wiederherstellen</b> (eine Kachel, eine Dateiwahl): Hier spielst du eine Sicherung wieder ein. Vorher sichert die App den alten Stand.</li><li><b>Prüfen</b> (Daten prüfen, Gelöschte Tage)</li></ul>`},
  handy_sicherung: {titel: "Verschlüsselte Sicherung", weg: "{weg_sicherung}", text: `<p>[[im_browser]]In der Kachel <b>Sichern</b> erstellt die Web-App mit „Sicherung erstellen“ eine <b>verschlüsselte</b> Kopie deiner Daten (AES-256). Das Passwort legst du dort fest.[[sonst]]In der Kachel <b>Sichern</b> legt die Android-App eine <b>verschlüsselte</b> Kopie deiner Daten (AES-256) in deinen Cloud-Speicher. Das Passwort legst du fest.[[/]] <b>Ohne das Passwort ist die Sicherung nicht lesbar</b>, niemand kann es zurücksetzen.</p><ul>[[im_browser]]<li>Mit „Neueste Sicherung als Datei speichern“ legst du sie außerhalb der App ab, etwa in iCloud Drive.</li>[[sonst]]<li>Du wählst, wie oft gesichert wird und wie viele Sicherungen bleiben.</li>[[sync]]<li>Derselbe Cloud-Ordner dient auch zum Synchronisieren mit deinen anderen Geräten.</li>[[/]][[/]]</ul>`},
  wiederherstellen: {titel: "Wiederherstellen Schritt für Schritt", weg: "{weg_sicherung} → Wiederherstellen", text: `<ol><li>Lade mit <b>Sicherung herunterladen</b> den jetzigen Stand als Datei (.db) herunter. So hast du einen Weg zurück, den du selbst in der Hand hast.</li><li>Tippe in der Kachel <b>Wiederherstellen</b> auf <b>Datei auswählen</b>. Wähle die Sicherung, die du einspielen willst[[am_rechner]][[sonst]][[am_server]][[sonst]] (.db oder verschlüsselt .zsich, die App erkennt die Art selbst)[[/]][[/]].</li><li>Tippe auf <b>Wiederherstellen …</b> und bestätige mit <b>Alles ersetzen</b>. Alle Einträge und Einstellungen kommen dann aus der Sicherung.</li><li>Die App prüft die Datei vorher. Ist sie beschädigt, abgeschnitten oder keine Sicherung dieser App, lehnt sie ab. Deine Daten bleiben dann, wie sie sind. Dateien über 5&nbsp;MB nimmt sie nicht an („Die Datei ist zu groß (höchstens 5&nbsp;MB).“).</li><li>Danach meldet die App, wie viele Tage sie eingespielt hat. Sieh dir einen bekannten Tag und die Seite Jahr an[[sicherung]] und starte <b>Daten prüfen</b>[[/]].</li>[[sync]]<li>Mit Synchronisieren gilt dieser Stand danach auf allen Geräten. Beim nächsten Synchronisieren übernehmen die anderen Geräte ihn. Tage, die es in der Sicherung nicht gibt, verschwinden auch dort. Hat ein anderes Gerät inzwischen etwas geändert, das dieses Gerät nicht kannte, erscheint ein Konflikt. Du entscheidest selbst.</li>[[/]]<li>Lief gerade eine Stempeluhr, beendet das Wiederherstellen sie. Die App meldet dann: „Die laufende Stempeluhr (seit hh:mm Uhr) ist beendet. Bitte die Zeit seit dem Kommen nachtragen.“</li><li>Falsche Sicherung erwischt? Unter <b>Stand vor dem letzten Wiederherstellen</b> lädst du den Stand davor herunter. Den spielst du genauso wieder ein.</li></ol><p>Zum <b>Üben</b> spielst du die Sicherung aus Schritt 1 gleich wieder ein. Es ändert sich nichts, und du kennst den Weg, wenn es darauf ankommt.</p><ul><li>Eine verschlüsselte Sicherung (.zsich) spielst du in der Android- und der Web-App in derselben Kachel ein, mit ihrem Passwort.</li><li>Die Kachel nimmt auch eine Sicherung aus dem Ziel.</li><li>In der Demo und über die freigegebene Oberfläche gibt es das Wiederherstellen nicht.</li></ul>`},
  daten_pruefen: {titel: "Was macht „Daten prüfen“?", weg: "{weg_sicherung}", text: `<p>Im Abschnitt „Prüfen“ sucht <b>Daten prüfen</b> Fehler in deinen Einträgen und ändert nichts. Je Fund steht ein Link zum Tag da. Das findet die Prüfung:</p><ul><li>Gehen vor Kommen</li><li>doppelt belegte Tage</li>[[stempel]]<li>Einträge, die die laufende Stempeluhr schneiden (nach dem Synchronisieren)</li><li>eine Stempeluhr, die beim Synchronisieren beendet wurde</li>[[/]]<li>Arbeit an Feiertagen</li><li>Urlaub an Feiertagen oder in Zeiten ohne Stunden (etwa Elternzeit)</li><li>mehr Urlaub als Anspruch, auch mehr Angesparter Urlaub als vorhanden</li>[[dienstbefreiung]]<li>Dienstbefreiung an freien Tagen oder über das Tagessoll</li>[[/]][[sync]]<li>Tage, die nach dem Synchronisieren in zwei Fassungen vorliegen</li>[[/]]</ul><ul><li>Ist ein Fund in Ordnung, blendet <b>Nicht mehr anzeigen</b> ihn aus, auf allen Geräten und auch in der Sicherung.</li><li>Unter <b>… ignoriert – anzeigen</b> holst du ihn mit <b>Wieder anzeigen</b> zurück.</li><li>Ändert sich seine Zahl, zum Beispiel die Urlaubstage, erscheint er von selbst wieder.</li></ul>`},
  app_pruefen: {titel: "Wie prüfe ich, ob die App richtig rechnet?", weg: "{weg_sicherung} → Prüfen → Erweitert", text: `<b>App prüfen</b> rechnet einen festen Satz erfundener Tage durch und vergleicht mit Werten, die von Hand gerechnet sind. Die Prüfung läuft in einer eigenen Datenbank im Speicher und fasst deine Daten nicht an. Jede Fassung der App liefert dasselbe Ergebnis.`},
  fehlerprotokoll: {titel: "Wo sehe ich Fehler der App?", weg: "{weg_einstellungen_ueber}", text: `Das <b>Fehlerprotokoll</b> zeigt die letzten 50 unerwarteten Fehler dieses Geräts mit Zeit, Seite, kurzem Text, Version und Fassung. Es bleibt auf diesem Gerät, die App sendet nichts. Zeiten, Daten, Pfade, Adressen und zitierte Texte fallen vorher weg. „Kopieren“ legt die Liste in die Zwischenablage, „Leeren“ löscht sie.`},
  update: {titel: "Wie erfahre ich von einer neuen Version?", weg: "", text: `[[am_server]]<p>Der Server (Docker, nur für Admins) fragt bei GitHub nach der Nummer der neuesten Version.</p><ul><li>Er fragt alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut).</li><li>Auf <b>Jetzt auf Update prüfen</b> fragt er sofort.</li>[[zutun]]<li>Eine neuere Version steht in „Zu tun“. <b>Jetzt aktualisieren</b> öffnet die Zip im Browser.</li>[[/]]<li>Der Server lädt und installiert nichts, das machst du selbst. Deine Daten bleiben.</li></ul>[[sonst]]<p>Die Windows- und die Android-App fragen bei GitHub nach der Nummer der neuesten Version:</p><ul><li>alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut)</li><li>mit „Updates automatisch installieren“ (ab Werk an) täglich</li><li>auf <b>Jetzt auf Update prüfen</b> sofort</li></ul><p>So kommt die neue Version:</p><ul><li>Die App lädt sie still im Hintergrund. Sie prüft Größe, Prüfsumme und die Signatur des Entwicklers.</li><li>Installiert wird beim nächsten Start. „Jetzt installieren“ geht sofort.</li><li>Danach steht einmal „Neue Version installiert“, deine Daten bleiben.</li>[[am_rechner]]<li>Startet die neue Windows-Version nicht, kehrt die App zur alten zurück.</li><li>Ist der Ordner der App nicht beschreibbar, installiert sie nichts.</li>[[sonst]]<li>Android fragt ab Version 12 nicht nach, darunter einmal je Update.</li><li>Dafür erlaubst du der App einmal „Unbekannte Apps installieren“.</li>[[/]][[zutun]]<li>Klappt das Installieren nicht, öffnet <b>Jetzt aktualisieren</b> in „Zu tun“ die Datei im Browser.</li>[[/]]</ul>[[/]]<p>{update_stand} {update_aus}</p>`},
  neue_version: {titel: "Neue Version der Web-App", weg: "", text: `<p>Die Web-App fragt nur bei ihrer eigenen Adresse nach einer neuen Version:</p><ul><li>beim Zurückkehren in die App, höchstens einmal je Minute und nicht ohne Netz</li><li>alle {version_minuten} Minuten</li><li>sofort mit <b>Jetzt auf Update prüfen</b> ({weg_einstellungen_ueber})</li></ul><ul><li>Dann steht oben „Neue Version bereit“. Tippe auf „Neu laden“, wenn es passt, vorher geht nichts verloren.</li><li>Ohne Verbindung bleibt die zuletzt gesehene Seite stehen, oben steht „Keine Verbindung“.</li><li>„Deine Eingabe ist nicht gespeichert“ meldet die App nur, wenn ein Speichern scheitert.</li></ul>`},
  web_ohne_server: {titel: "Web-App ohne Server (iPhone, iPad, Browser)", weg: "{weg_sicherung}", text: `<p>Die Web-App läuft ganz im Browser deines Geräts (Safari ab 17.2, Chrome ab 125). Kein Server sieht deine Daten.</p><ul><li>Öffne ihre Adresse in Safari und wähle <b>Teilen → Zum Home-Bildschirm</b>.</li><li>Starte sie danach nur noch über dieses Symbol.</li><li><b>Deine Daten liegen nur im Speicher des Browsers.</b></li><li>Darum erinnert die App nach {sicherung_tage} Tagen an eine Sicherung.</li><li>Das Band oben wird rot ab der dreifachen Zeit, frühestens nach 180 Tagen.</li><li>Ist Synchronisieren eingerichtet, erinnert sie nicht. Dann synchronisiert sie von selbst.</li><li>Hängt der Start, erscheint nach kurzer Zeit „Neu laden“.</li><li>Synchronisieren und die Suche nach einer neuen Version beginnen erst, wenn der Live-Stand steht. Ohne Netz beginnen sie gar nicht.</li></ul>`},
  vorschau_start: {titel: "Was heißt „Wird aktualisiert …“?", weg: "", text: `<p>Beim Start zeigt die Web-App sofort die geöffnete Seite so, wie du sie heute zuletzt gesehen hast. Darüber steht das Band <b>Wird aktualisiert …</b> mit der Uhrzeit dieses Stands.</p><ul><li>Hast du die Seite heute noch nicht gesehen, erscheint sie erst, wenn der Rechenkern bereit ist.</li><li>Bis das Band verschwindet, siehst du die Werte von damals. Meist dauert das wenige Sekunden.</li><li>Eingaben gehen erst, wenn der Rechenkern bereit ist.</li></ul>`},
  umzug: {titel: "Auf ein anderes Gerät umziehen", weg: "{weg_einstellungen_geraete}", text: `<p>Neues Handy, neuer Rechner oder die Web-App: Deine Daten liegen nur auf deinen Geräten. Also bringst du sie selbst hinüber.</p><ul><li><b>Synchronisieren</b> passt, wenn beide Geräte weiterlaufen sollen.</li><li>Am neuen Gerät wählst du denselben Speicherort mit demselben Sync-Passwort oder koppelst per Code.</li><li>Für einen einmaligen Umzug erstellst du am alten Gerät eine <b>Sicherung</b>.</li><li>Am neuen Gerät spielst du sie unter Sicherung mit „Wiederherstellen“ ein.</li><li>Beim ersten Start öffnet „Ja, Daten holen“ dieselbe Anleitung.</li></ul><div class="knoepfe"><button type="button" data-klick="umzugBlatt">Umzug starten</button></div>`},
  sync: {titel: "Wie synchronisiere ich mehrere Geräte?", weg: "{weg_sync}", text: `<p>Synchronisieren heißt: Alle deine Geräte haben denselben Stand.</p>[[freigabe]]<ul><li>Ist noch nichts eingerichtet, führt dich die Kachel in vier Schritten durch die Einrichtung.</li><li>Die Schritte unter <b>Einrichten</b> sind Speicherort, Angaben, Sync-Passwort und erster Lauf.</li><li><b>Alle Einstellungen zeigen</b> zeigt stattdessen alle Wege auf einmal.</li></ul>[[/]]<p>Du wählst einen Speicherort und ein Sync-Passwort.</p><ul><li>Zur Wahl stehen ein Ordner, ein eigener Server, GitHub, dieses Gerät als Speicherort oder ein anderes Gerät per Code.</li><li>Das Sync-Passwort ist auf allen Geräten gleich. Damit sind die Dateien verschlüsselt.</li><li>Beim eigenen Server legst du es zuerst dort fest.</li><li>Die Adresse des eigenen Servers darf einen Port von 1 bis 65535 haben, zum Beispiel :8000.</li><li>Ein neues Passwort braucht mindestens {sync_passwort_min} Zeichen.</li><li>Ein älteres, kürzeres nimmt die App an, wenn es zu den vorhandenen Sync-Dateien passt.</li></ul><p>Ist es eingerichtet:</p><ul><li>Oben steht eine Statuszeile mit Ampel, Stand, „zuletzt vor …“ und der Zahl der Geräte.</li><li>Gelb mit „Wartet auf den nächsten Sync“ heißt: Die Automatik ist an und der letzte Sync ist länger als {sync_wartet_min} Minuten her.</li><li>Daneben steht der Knopf <b>Jetzt synchronisieren</b>.</li><li>Den aktiven Speicherort zeigt die Seite zuerst. Die anderen Wege stehen unter <b>Anderen Speicherort einrichten</b>.</li><li>Danach läuft es von selbst. Verschieden geänderte Tage entscheidest du unter „Konflikte“.</li><li>Kommt ein neuer Stand, während du etwas eingibst, bleibt die Seite stehen. Oben steht dann <b>Neuer Stand</b>. Bei einem offenen Blatt steht er im Blatt.</li><li>Speichere, schließe gegebenenfalls das Blatt und tippe danach auf <b>Neu laden</b>.</li></ul>[[stempel]]<p>Die laufende Stempeluhr:</p><ul><li>Sie wandert mit, auch Pause, Weiter, Gehen, Verwerfen und „Beginn korrigieren“.</li><li>Mit „Automatisch synchronisieren“ wandert sie sofort beim Öffnen oder Zurückkehren, sonst spätestens nach {sync_takt_min} Minuten.</li><li>Windows und Android holen Änderungen vom eigenen Server binnen etwa einer Minute.</li><li>Ohne die Automatik wandert sie erst nach „Jetzt synchronisieren“.</li><li>Liefen auf zwei Geräten Uhren, gilt das frühere Kommen.</li><li>Die andere Uhr nennen „Daten prüfen“ und „Zu tun“ mit Uhrzeit, bis du ihre Zeit nachgetragen hast.</li><li>Gehen oder Verwerfen beendet nur die Uhr, die du dort beendest.</li><li>Eine Uhr, die inzwischen auf einem anderen Gerät läuft, beendet es nie.</li><li>Übernimmt der Sync eine Uhr von einem anderen Gerät, sagt die App das einmal je Uhr.</li><li>Das gilt auch, wenn ein anderes Gerät die Uhr zuletzt geändert hat.</li><li>Die Meldung lautet etwa „Uhr läuft seit 07:45 (von Laptop)“, mit dem Namen aus der Liste der Geräte.</li>[[in_android]]<li>Auf dem Handy kommt sie dazu als leise Benachrichtigung, wenn die Benachrichtigung zur laufenden Uhr an ist.</li>[[/]]<li>Ein Gerät mit älterer Version sagt „bitte aktualisieren“.</li></ul>[[/]]<p>Wenn etwas nicht klappt:</p><ul><li>Meldet ein Gerät „bitte aktualisieren“, aktualisiere die App auf diesem Gerät. Ein anderes hat schon eine neuere Version. Daten gehen dabei nicht verloren.</li><li>Ist das Netz oder der Speicherort gerade weg (auch Google Drive), versucht es die App erneut.</li><li>Sie versucht es nach 1, 5 und 15 Minuten, auch nach „Jetzt synchronisieren“.</li><li>Ist das Netz zurück, versucht sie es sofort.</li><li>Ist deine Datei im Speicherort beschädigt, legt die App sie neu ab.</li><li>Ging die Uhr eines Geräts vor und wurde dann zurückgestellt, hält das die Sicherung und das Synchronisieren nicht an.</li><li>Bei falschem Passwort, abgelehntem Token, nötiger Anmeldung oder einem Konflikt wartet sie auf dich.</li><li>Die Warnung unter „Zu tun“ nennt den Speicherort.</li><li>Sie bleibt wie das rote Sync-Symbol oben und der Hinweis auf der Seite Synchronisieren.</li><li>Das gilt, bis es dort wieder klappt, auch wenn ein anderer Speicherort gerade geklappt hat.</li>[[vom_server]]<li>Die Web-App vom eigenen Server synchronisiert nur mit dem Server. GitHub erreicht sie über den Server.</li>[[/]]</ul>`},
  sync_symbol: {titel: "Was zeigt das Sync-Symbol oben?", weg: "{weg_sync}", text: `<p>Das Sync-Symbol ist grün, gelb, rot oder grau. Der Zeitpunkt des letzten Syncs steht im Namen des Knopfs. Antippen öffnet die Seite Synchronisieren. Dort nennt <b>Jetzt synchronisieren</b> die übernommenen Änderungen oder „Nichts Neues“.</p><ul><li>Gelb heißt: „Automatisch synchronisieren“ ist an, der letzte Sync ist länger als {sync_wartet_min} Minuten her, der nächste läuft bald. Rot geht vor.</li><li>Die App synchronisiert alle {sync_takt_min} Minuten und sofort, wenn du sie öffnest oder zu ihr zurückkehrst.</li><li>Server und Web-App vom eigenen Server zeigen Neues anderer Geräte nach wenigen Sekunden, solange sie offen sind.</li><li>Nach Kommen, Pause oder Gehen kommt es erst, wenn Rückgängig vorbei ist, höchstens nach 1 Minute.</li><li>Ohne Verbindung zum Server kommt es spätestens nach 90 Sekunden.</li><li>Die Web-App schickt deine Änderung sofort, wenn du das Handy sperrst oder die App wechselst.</li><li>Ist die Anmeldung beim Server abgelaufen, wird das Symbol rot. Die Seite bietet dann <b>Anmelden</b>.</li></ul>`},
  github: {titel: "Synchronisieren über GitHub", weg: "{weg_sync}", text: `<p>Alle Geräte legen ihre Einträge verschlüsselt in <b>ein privates Repo in deinem GitHub-Konto</b>. GitHub sieht nur verschlüsselte Dateien.</p><ul><li>Ein öffentliches Repo lehnt die App ab.</li><li>Du brauchst ein fein abgestuftes Token (<b>github_pat_…</b>) mit „Contents: Read and write“ nur für dieses Repo.</li><li>Ein klassisches Token (<b>ghp_…</b>) lehnt die App ab.</li><li>In der App trägst du Repo und Token ein und wählst <b>Mit GitHub verbinden</b>.</li><li>Die Web-App vom eigenen Server (…/mobil/) synchronisiert nur mit diesem Server. GitHub erreicht sie über den Server.</li></ul>`},
  anmeldedienst: {titel: "Synchronisieren mit einem Server mit Anmeldung", weg: "{weg_sync}", text: `<p>Verlangt dein eigener Server (Docker) eine Anmeldung, melden sich die Windows- und die Android-App dort einmal als Gerät an. Dazu brauchen sie Benutzername oder E-Mail-Adresse und Passwort.</p><ul><li>Das Passwort speichert die App nicht. Sie behält nur einen Schlüssel für dieses Gerät.</li><li>Die E-Mail-Adresse legst du im Browser am Server unter <b>{weg_einstellungen_geraete}</b> in der Kachel „Person“ fest.</li><li>Sie gilt auch auf der Anmeldeseite.</li><li>Hat der Admin den E-Mail-Versand eingerichtet, gilt sie erst nach dem Link in einer Mail.</li><li>Dein Benutzername enthält dann kein @. Auf der Anmeldeseite hilft dann <b>Passwort vergessen</b>.</li><li>Der Server nimmt Sync-Dateien erst an, wenn dort ein Sync-Passwort steht.</li><li>Das legst du auf der Seite Synchronisieren mit <b>Passwort festlegen</b> fest: erst am Server, dann am Gerät dasselbe.</li><li>Sonst meldet das Gerät „Der Server nimmt Sync-Dateien erst an …“. Ältere Versionen fragen nach dem Passwort.</li><li><b>iPhone und iPad</b> öffnen in Safari die Adresse des Servers mit <b>/mobil/</b> am Ende.</li></ul>`},
  sync_aus: {titel: "Synchronisieren abschalten und Geräte zählen", weg: "{weg_sync}", text: `<p>Die Seite Synchronisieren zeigt, wie viele Geräte gerade mitmachen (eingerichtet oben in der Statuszeile).</p><ul><li>In der Liste „Geräte“ steht oben dieses Gerät mit seiner Kennung.</li><li>Ein Tipp auf die Geräte-ID unter <b>{weg_einstellungen_geraete}</b> führt hierher.</li><li>Unter <b>{weg_einstellungen_module}</b> schaltest du „Synchronisieren“ nur für dieses Gerät ab.</li><li>Es meldet sich dann mit einem letzten Synchronisieren ab.</li><li>Das gilt erst, wenn es jeden eingerichteten Speicherort erreicht hat. Bis dahin versucht es die App weiter.</li><li>Einen Speicherort, den du nicht mehr nutzt, trägst du unter Synchronisieren aus.</li><li>Ist ein Gerät allein übrig, schaltet es das Synchronisieren selbst ab.</li></ul>`},
  angemeldete_geraete: {titel: "Wo bin ich am Server angemeldet?", weg: "{weg_einstellungen_geraete}", text: `<p>Am Server mit Anmeldung (Browser) siehst du alle Geräte, an denen du angemeldet bist.</p><ul><li>Je Gerät stehen die grobe Art (Browser, Android-App, Windows-App), „angemeldet seit“ und „zuletzt aktiv“.</li><li>Dein aktuelles Gerät ist markiert.</li><li>Jedes andere Gerät meldest du einzeln mit <b>Abmelden</b> ab, alle mit <b>Alle anderen Geräte abmelden</b>.</li><li>Beides geht nach einer Rückfrage.</li><li>Dieses Gerät meldest du mit „Abmelden“ im Menü oder in der Seitenleiste ab.</li><li>Ein abgemeldetes Gerät meldet sich neu mit dem Passwort an.</li><li>Ein neues Passwort meldet ohnehin alle ab.</li></ul>`},
  geraet_entfernen: {titel: "Altes Gerät entfernen", weg: "{weg_sync} → Geräte", text: `<p>Die Liste zeigt je Gerät Name, Fassung, Gerät, wann es zuletzt synchronisiert hat und seine Kennung. Den Namen dieses Geräts legst du dort selbst fest.</p><ul><li>Eine neu installierte App oder ein geleerter Browser-Speicher ist ein neues Gerät.</li><li>Die Sync-Datei des alten bleibt dann liegen.</li><li>Mit <b>Gerät entfernen</b> löschst du sie. Deine Einträge bleiben auf allen Geräten.</li><li>Hat ein Gerät seit über 30 Tagen nichts geschrieben, schlägt die App das selbst vor.</li></ul>`},
  stand_geraete: {titel: "Stand der Geräte", weg: "{weg_sync} → Stand der Geräte", text: `<p>Über der Liste steht, ob alle Geräte denselben Stand haben. Dort steht auch, welches Gerät eine ältere Version der App benutzt. Nach einem Update muss das Gerät einmal synchronisieren, dann verschwindet dieser Hinweis.</p><ul><li>„Bitte die App auf diesem Gerät aktualisieren“: Bis zu seinem Update synchronisiert das Gerät nicht, seine Einträge bleiben erhalten.</li><li>Haken: „Alle Geräte auf demselben Stand“.</li><li>„Noch nicht alle Geräte auf demselben Stand“ gleicht sich beim nächsten Synchronisieren an.</li><li>„Der Stand eines Geräts ist unbekannt“: Seine Sync-Datei ist hier noch nicht gelesen.</li></ul><p>In der Liste steht je Gerät:</p><ul><li>„gleicher Stand wie dieses Gerät“</li><li>„Stand weicht noch ab“</li><li><b>hinkt seit …</b>: Eine Änderung dieses Geräts ist seit mindestens einem Tag noch nicht bei ihm angekommen.</li><li>Genannt wird der Tag der Änderung.</li></ul><ul><li>Hinkt ein Gerät oder hat es eine ältere Version, steht oben auf der Kachel gelb eine Warnung.</li><li>Sie lautet „Synchronisiert, aber nicht alle Geräte auf dem Stand“.</li><li>Hinkt es seit mehr als 7 Tagen, meldet „Zu tun“ das gelb, ohne Namen.</li><li>Die Meldung blendest du mit „Nicht mehr zeigen“ aus. Welches Gerät es ist, zeigt Stand der Geräte.</li><li>Grundlage sind nur Zeiten, Versionen und Namen aus den Sync-Dateien.</li><li>Inhalte liest die App dafür nicht, und sie baut keine zusätzliche Verbindung auf.</li></ul>`},
  aussehen: {titel: "Aussehen und Handy", weg: "{weg_einstellungen_aussehen}", text: `<p>Die Darstellung folgt der Fensterbreite: schmal mit Tableiste unten, breit mit Seitenleiste. Du wählst:</p><ul><li>Farbe (Hell, Dunkel, Automatisch)</li><li>Glaseffekt (An, Aus)</li><li>Hintergrund (Verlauf, Aurora, Uni)</li><li>Akzentfarbe (Blau, Grün, Orange, Rot, Violett, Graphit)</li><li>Zeitformat</li></ul><ul><li>Die Farbe folgt ab Werk dem System (Automatisch). Die Akzentfarbe ist Blau, der Hintergrund Aurora.</li><li>Eine gespeicherte Wahl bleibt.</li><li>Glaseffekt Aus macht die Flächen deckend und spart Leistung.</li><li>Farbe, Glaseffekt, Hintergrund und Akzentfarbe gelten nur auf diesem Gerät, das Zeitformat auf allen.</li><li>Gedruckt wird immer schlicht und hell, ohne Menü, Leisten und Knöpfe, vom Monatsnachweis nur die Vorschau.</li><li>Im Browser legst du die Seite über „Zum Home-Bildschirm“ als App ab.</li>[[am_rechner]]<li>Am Windows-Rechner öffnet die App ihr eigenes Fenster.</li><li>Nur wenn das nicht geht, öffnet sie einen Browser. Den wählst du hier unter „Browser für das Fenster der App“.</li>[[/]]</ul>`},
  zeitformat: {titel: "Stunden als 07:30 oder 7,50?", weg: "{weg_einstellungen_aussehen}", text: `Stunden erscheinen als „07:30“ (Stunden und Minuten) oder „7,50“ (mit Komma), eingestellt ist {zeitformat}. Das gilt für alle Anzeigen und Exporte und auf allen deinen Geräten. Gerechnet wird immer in Minuten. Beim Eintippen nimmt die App beides an.`},
  abschnitte: {titel: "Teilzeit, Elternzeit und andere Arbeitszeiten", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Ohne Abschnitt gilt deine Standard-Arbeitszeit ({wochenstunden} Stunden, {arbeitstage}). Mit „Neuer Abschnitt ab …“ legst du einen Zeitraum mit eigenen Wochenstunden an, etwa Teilzeit, Elternzeit oder Altersteilzeit.</p><ul><li>Arten mit „0 Std.“ haben kein Soll, etwa Elternzeit, „Altersteilzeit (frei, 0 Std.)“ oder „Unbezahlter Urlaub (0 Std.)“.</li><li>Urlaub, Gleittag und Familientag lassen sich dort nicht eintragen. Das gilt für jeden Abschnitt mit 0 Std.</li><li>Bei Teilzeit verteilst du die Stunden gleichmäßig oder trägst Stunden je Tag ein, höchstens 10 je Tag.</li><li>Trägst du Stunden je Tag ein, zählt ihre Summe für die Woche, nicht das Feld Wochenstunden.</li></ul>`},
  gueltigkeit: {titel: "Ab wann gelten geänderte Regeln?", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Geänderte Regeln gelten ab Werk <b>ab heute</b>. Vergangene Tage und das Gleitzeit-Konto bleiben, wie sie sind.</p><ul><li>Du kannst stattdessen ein Datum wählen oder rückwirkend für alle Zeiträume ändern.</li><li>Vorher fragt die App nach. Sie zeigt, an wie vielen Tagen und um wie viel sich die Gleitzeit ändert.</li><li>Die Liste „Gültigkeit der Regeln“ zeigt, ab wann was gilt, je Eintrag nur die geänderten Werte.</li><li>Die Regeln selbst stehen in eingeklappten Gruppen mit den Kurzwerten in der Kopfzeile.</li><li>„Regeln speichern“ erscheint erst nach einer Änderung.</li><li>Die meisten Zahlen in den Regeln sind ganze Zahlen, eine Kommazahl lehnt die App mit einer Meldung ab. Nur Wochenstunden und die Stunden am Faschingsdienstag dürfen ein Komma haben.</li><li>Frist und Stichtag trägst du als TT.MM. ein. Alle anderen Daten wählst du im Datumsfeld.</li><li>Ab 01.11. wählst du oben auf der Seite auch das Folgejahr.</li><li>Dienstverhältnis, Kind krank, Feiertage und Übernahme gelten dann ab 01.01. dieses Jahres.</li></ul>`},
  stand_anders: {titel: "Mein Gleitzeit-Stand oder die Soll-Zeiten sind plötzlich anders", weg: "{weg_einstellungen_person}", text: `Das passiert, wenn sich Regeln, Feiertage oder Abschnitte auch für vergangene Tage ändern. Trag danach den Gleitzeit-Stand mit Datum neu ein, damit das Konto wieder stimmt. Ohne Startwerte beginnt das Gleitzeit-Konto am Tag deines ersten Eintrags, Tage davor haben dort kein Soll. Trägst du einen früheren Tag nach, beginnt das Konto ab diesem Tag.`},
  profile: {titel: "Profile: fest, eigene, ein- und ausschalten", weg: "{weg_einstellungen_module} → Vorbelegung (Profile)", text: `<p>Ein Profil ist ein fertiger Satz Regeln, wahlweise mit Akzentfarbe und Hell oder Dunkel. „Anwenden“ setzt es ab heute.</p><ul><li>Fest dabei sind etwa „Nur Zeiterfassung“, „Mit Homeoffice-Grenze“ und „Büro + Homeoffice“.</li><li>Eigene legst du dazu an. Sie kommen beim Synchronisieren auf deine Geräte.</li><li>Die Urlaubstage eines Profils gelten für Jahre ohne eigenen Anspruch, bei dir {urlaub_tage} Tage.</li><li>Die Arbeitszeit-Vorlagen (Vollzeit 40 Std., Vollzeit 40,5 Std., Teilzeit 30 Std., Teilzeit 20 Std.) sind keine Profile.</li><li>Sie setzen nur Wochenstunden und Arbeitstage.</li></ul>`},
  module: {titel: "Module: Teile der App ein- und ausschalten", weg: "{weg_einstellungen_module}", text: `<p>Bei den Modulen schaltest du ab, was du nicht brauchst. Sie stehen in eingeklappten Gruppen mit Zähler, z. B. „Abwesenheit: 6 von 9 an“.</p><ul><li>Die Voreinstellung Einfach, Üblich oder Alles oben schaltet nur Module, nie deine Einträge.</li><li>Abgeschaltetes erscheint nirgends mehr, auch nicht in dieser Hilfe.</li><li>Deine Einträge bleiben und sind nach dem Einschalten wieder da.</li><li>„Synchronisieren“ gilt als einziges Modul nur für dieses Gerät.</li><li>Der Monatsnachweis ist ab Werk nur im Profil „Nur Büro“ an. In den anderen Profilen schaltest du ihn hier ein.</li></ul>`},
  zuruecksetzen: {titel: "Alles zurücksetzen (Werkseinstellungen)", weg: "{weg_einstellungen_module} → Werkseinstellungen", text: `<p>„Alles zurücksetzen“ löscht auf diesem Gerät alle Einträge und Einstellungen, auch Passwort und Einstellungen zum Synchronisieren.</p><ul><li>Danach gelten wieder die Voreinstellung und alle Module außer dem Monatsnachweis.</li><li>Den Stand davor sichert die App. Du lädst ihn unter <b>{weg_sicherung}</b> bei „Wiederherstellen“ herunter.</li><li>Vorher meldet sich die App vom Synchronisieren ab.</li><li>Die anderen Geräte behalten ihre Einträge.</li><li>Eine laufende Stempeluhr läuft dort weiter, bis du sie dort beendest.</li><li>In der Demo und über die freigegebene Oberfläche gibt es die Funktion nicht.</li></ul>`},
  personen: {titel: "Mehrere Personen auf dem Server", weg: "{weg_einstellungen_geraete}", text: `<p>Auf einem Server mit Anmeldung hat jede Person ihren eigenen Datenordner. Niemand sieht die Daten der anderen.</p><ul><li>Du meldest dich mit Namen und Passwort an.</li><li>„Neu anlegen“ legt einen Zugang an.</li><li>Stellt der Admin auf „nur mit Einladung“, brauchst du dafür die Adresse und den Einladungs-Code von ihm.</li><li>„Abmelden“ steht im Menü, im breiten Fenster in der Seitenleiste und unter <b>{weg_einstellungen_geraete}</b>.</li><li>Ein neues Passwort braucht ab Werk mindestens 12 Zeichen.</li><li>Es braucht Groß- und Kleinbuchstaben, Zahl und Sonderzeichen. Die Regeln stehen über dem Passwortfeld.</li><li>Die Rückfrage vor dem Abmelden schaltest du mit „Nicht mehr fragen“ ab.</li><li>Namen ändern und „Meinen Zugang löschen“ findest du in den Einstellungen.</li></ul>`},
  admin: {titel: "Personen verwalten (nur Admins)", weg: "{weg_einstellungen_geraete} → Personen verwalten", text: `<p>Das können Admins:</p><ul><li>Personen sperren und Zugänge löschen. Wenn du eine Person sperrst, gelten ihre offenen Links aus Mails nicht mehr.</li><li>unter <b>Anmeldesperren</b> eine Sperre nach zu vielen falschen Passwörtern aufheben (mit „gesperrt bis“). Ist die Uhr des Servers zurückgestellt worden, dauern Sperren und Wartezeiten nicht länger als vorgesehen.</li><li>ein Passwort zurücksetzen</li><li>das Admin-Recht geben oder nehmen</li><li>mit <b>Überall abmelden</b> alle Anmeldungen einer Person beenden</li></ul><ul><li>Gelöschte Personen liegen auf dem Server unter <b>Gelöschte Personen</b>. Dort lassen sie sich wiederherstellen.</li><li>Du siehst nie ein Passwort. Es bleibt immer mindestens ein Admin.</li></ul><p><b>E-Mail-Versand einrichten</b>:</p><ul><li>Du wählst den <b>Anbieter</b> oder „Eigener Server“. Dazu trägst du Benutzer, Passwort und die <b>Öffentliche Adresse dieses Servers</b> (https) ein.</li><li>SMTP-Server, Verschlüsselung und Port füllt der Anbieter aus. Bei „Eigener Server“ trägst du sie selbst ein.</li><li>Erlaubt sind Port 25, 465, 587 oder 2525.</li><li>Nicht erlaubt sind localhost, Link-Local oder Multicast. Ein Mail-Server im eigenen Netz geht.</li><li><b>Speichern</b> gilt sofort. <b>Test-Mail an mich</b> prüft es.</li><li>Das Passwort liegt verschlüsselt nur auf deinem Server.</li></ul><p>Weitere Regeln:</p><ul><li>Unter <b>Passwort-Regeln</b> stellst du Mindestlänge und Zeichenarten neuer Passwörter ein. Bestehende bleiben gültig.</li><li>„Neu anlegen“ stellst du auf gesperrt, <b>Nur mit Einladung</b> oder für alle frei.</li><li>Den Code gibt es über <b>Einladungs-Code erzeugen</b>. Er gilt einmal und 7 Tage.</li><li>Gib ihn mit der angezeigten Adresse weiter.</li></ul>`},
  faq_quote: {titel: "Wie rechnet die App die Quote?", weg: "[[grenze]]{weg_horest}[[sonst]]{weg_jahr}[[/]]", text: `Homeoffice-Zeit geteilt durch die ganze Arbeitszeit, minutengenau. Ein Tag mit Homeoffice und Büro zählt als Büro-Tag. [[grenze]]Bis {grenze} % ist alles in Ordnung, rot wird es erst darüber.[[sonst]]Bei dir gibt es keine Grenze, die Quote steht nur zur Info da.[[/]]`},
  faq_gleittag: {titel: "Wie nehme ich einen Gleittag?", weg: "{weg_tag}", text: `<p>Ein Gleittag ist ein ganzer freier Tag mit eigener Art, er geht nicht vom Urlaub ab.</p><ul><li>Öffne den Tag in Woche oder Monat. Am Handy tippst du auf <b>Bearbeiten</b>.</li><li>Wähle im Abschnitt „Art des Tages“ unter „Mehr“ den Gleittag.</li>[[planung]]<li>Mehrere Tage im Voraus trägst du unter „Urlaub planen“ ein.</li>[[/]][[!keine_gleittage]]<li>Höchstens <b>{gleittage_max}</b> im Jahr.</li>[[/]]</ul>`},
  faq_sync_passwort: {titel: "Ich habe das Sync-Passwort vergessen", weg: "{weg_sync}", text: `Es lässt sich nicht zurückholen, von niemandem. Richte das Synchronisieren auf einem Gerät an einem neuen, leeren Speicherort mit neuem Sync-Passwort ein. Gib auf allen anderen Geräten denselben Speicherort und dasselbe Passwort ein.`},
  faq_urlaub_uebertragen: {titel: "Wird mein Resturlaub ins neue Jahr übertragen?", weg: "{weg_urlaub} → Erweitert", text: `Ja, der Resturlaub geht von selbst ins nächste Jahr, den Übertrag kannst du von Hand korrigieren. Er gilt nur bis zu einer Frist, die vom Dienstverhältnis abhängt[[zutun]], und „Zu tun“ erinnert sechs Wochen vorher[[/]].[[angespart]] Beamte in Bayern: Was am 30.06. übrig ist, spart die App selbst an, höchstens die Hälfte des Jahresurlaubs und 15 Tage. Der Rest verfällt.[[/]]`},
  dienstbefreiung: {titel: "Was ist Dienstbefreiung?", weg: "{weg_tag}", text: `<p>Dienstbefreiung ist bezahlte Freistellung vom Dienst. Beispiele sind ein Feuerwehreinsatz, ein Ehrenamt, Schöffe oder ein Behördengang.</p><ul><li>Einen ganzen Tag wählst du am Tag unter „Mehr“. Er gilt als erfüllt wie Sonderurlaub, vom Urlaub geht nichts ab.</li><li>Stunden trägst du an Arbeitstagen im Feld „Dienstbefreiung“ bei den Zeiten ein.</li><li>Es zählt höchstens so viel, wie bis zum Tagessoll noch fehlt.</li><li>Die Stunden zählen für Ist und Gleitzeit wie gearbeitet[[quote]], aber nicht in die Quote[[/]].</li><li>Der Zähler unter {weg_sondertage} hat kein Limit.</li></ul><p>Beispiel Feuerwehreinsatz bei 8 Stunden Tagessoll, Alarm um 10:30, zurück um 13:30:</p><ul><li>Kommen 08:00, Gehen 10:30, Kommen 13:30, Gehen 16:00 und Dienstbefreiung 3:00 Std.</li><li>Die Lücke zählt als Pause, die Pflichtpause ist damit erfüllt.</li><li>Mit 5:00 Std. Arbeit und 3:00 Std. Dienstbefreiung ist der Tag voll.</li></ul>`},
  dienstbefreiung_einsatz: {titel: "Ich war mitten am Tag im Einsatz. Was trage ich ein?", weg: "{weg_tag}", text: `<p>Trag die Arbeit vor und nach dem Einsatz als zwei Einträge ein. Die Lücke von 3:00 Std. zählt als Pause und deckt die Pflichtpause. Das Beispiel steht unter „Was ist Dienstbefreiung?“.</p><ul><li>Gehst du erst um 17:00, hast du 6:00 Std. gearbeitet.</li><li>Von der Dienstbefreiung zählen dann nur 2:00 Std. bis zum Tagessoll, die dritte Stunde des Einsatzes nicht.</li><li>Trägst du mehr ein, als bis zum Tagessoll fehlt, nimmt die App es nicht an und nennt den Höchstwert.</li><li>An einem freien Tag nimmt die App keine Stunden Dienstbefreiung an. Frei bleibt frei.</li><li>Den Einsatz kannst du in der Notiz des Tages festhalten.</li></ul>`},
  faq_krank_dienst: {titel: "Was heißt Krank im Dienst?", weg: "{weg_tag}", text: `<p>Du hast gearbeitet und gehst krank nach Hause.</p><ul><li>Die gearbeitete Zeit zählt als {ort_arbeit}.</li><li>Die fehlende Zeit bis zum Tagessoll füllt die App als „Krank im Dienst“ auf.</li><li>Der Tag ist kein Kranktag[[quote]], und in die Quote geht nur die gearbeitete Zeit[[/]].</li><li>Monat und Jahr nennen die aufgefüllte Zeit unter der Ist-Zeit („davon Krank im Dienst aufgefüllt“).</li></ul>`},
  faq_kappzeit: {titel: "Warum zählt ein Teil meiner Zeit nicht (Kappzeit)?", weg: "{weg_einstellungen_arbeitszeit}", text: `<p>Kappzeit ist Zeit, die nicht zählt:</p><ul><li>Zeit außerhalb der Regelarbeitszeit (ab Werk 06:00 bis 20:00)</li><li>ohne Freigabe alles über der Tagesgrenze (ab Werk 10 Stunden nach der Pause)</li></ul><p>Die Seite Tag zeigt sie unter Soll und Ist mit dem Grund. Beides stellst du in den Regeln ein oder ab. Tage vor dem 26.11.2026 rechnen wie bisher.</p>`},
  faq_geraet_wechseln: {titel: "Wie ziehe ich auf ein neues Gerät um?", weg: "[[sync]]{weg_sync}[[sonst]]{weg_sicherung}[[/]]", text: `[[sync]]Richte auf dem neuen Gerät das Synchronisieren mit demselben Speicherort und Sync-Passwort ein, dann holt es sich alle Einträge. Das alte Gerät entfernst du danach unter „Geräte“.[[sonst]]Lade auf dem alten Gerät die Sicherung herunter und spiele sie auf dem neuen mit „Wiederherstellen“ ein. Ist die Sicherung verschlüsselt, brauchst du ihr Passwort.[[/]]`},
  faq_sicherung_zurueck: {titel: "Wie spiele ich eine Sicherung zurück?", weg: "{weg_sicherung}", text: `Unter „Wiederherstellen“ wählst du die Sicherungsdatei. Ist sie verschlüsselt, gibst du ihr Passwort ein. Vorher sichert die App den alten Stand, du kannst also zurück.`},
  faq_update: {titel: "Wie bekomme ich eine neue Version?", weg: "", text: `<ul><li>Die Windows- und die Android-App laden eine neuere Version selbst. Sie installieren sie beim nächsten Start.</li><li>Das ist ab Werk an und abschaltbar unter {weg_einstellungen_ueber}. Dort steht auch „Jetzt auf Update prüfen“.</li><li>Dafür fragen sie täglich bei GitHub, ohne Selbst-Installation alle 30 Tage. Nach einer Fehlantwort fragen sie am nächsten Tag erneut.</li><li>Der Server (Docker, nur für Admins) meldet sie[[zutun]] in „Zu tun“ mit „Jetzt aktualisieren“[[/]]. Dort installierst du sie selbst.</li><li>Die Web-App holt neue Versionen von ihrer eigenen Adresse. Oben steht dann „Neue Version bereit“. „Neu laden“ holt sie, vorher geht nichts verloren.</li></ul>`},
  faq_daten_loeschen: {titel: "Wie lösche ich alle meine Daten?", weg: "{weg_einstellungen_module} → Werkseinstellungen", text: `„Alles zurücksetzen“ löscht auf diesem Gerät alle Einträge und Einstellungen, auch die zum Synchronisieren. Den Stand davor sichert die App, du findest ihn unter <b>{weg_sicherung}</b> bei „Wiederherstellen“. Die anderen Geräte behalten ihre Einträge[[sync]], dort setzt du sie genauso zurück[[/]].`},
  datenschutz: {titel: "Wann spricht die App mit anderen Geräten oder dem Internet?", weg: "", text: `<p>Die App sendet keine Daten an Dritte und misst nichts. Sie lädt nichts von fremden Adressen, außer beim Update unten. Es gibt genau diese Ausnahmen:</p><ul><li><b>Synchronisieren über GitHub</b>, nur wenn du es einrichtest: Die App spricht nur mit <b>api.github.com</b> und deinem eigenen Repo. Dorthin gehen nur verschlüsselte Sync-Dateien. GitHub sieht deine Zeiten nicht, wohl aber, wann ein Gerät synchronisiert. Das Token bleibt auf deinen Geräten. Beim Koppeln geht es nur verschlüsselt im Koppel-Paket an dein anderes Gerät.</li><li><b>Synchronisieren mit deinem eigenen Server</b> (Windows- und Android-App), nur mit der Adresse, die du einträgst. Bei einem Server mit Anmeldung holt die App mit Benutzername oder E-Mail-Adresse und Passwort einmal einen Schlüssel für dieses Gerät. Das Passwort speichert sie nicht.</li><li><b>Mails vom Server mit Anmeldung</b>, nur wenn der Admin deines Servers einen eigenen Mail-Server (SMTP) einträgt: Dein Server schickt dir dann eine Mail, um deine Adresse zu bestätigen oder dein Passwort zurückzusetzen. Dazu kommt die Test-Mail, die ein Admin an sich selbst schickt. Das geht nur verschlüsselt und nur über den Mail-Server, den der Admin eingetragen hat. Die Adresse wird nur dafür und zum Anmelden gespeichert. Das Passwort des Mail-Kontos liegt nur auf deinem eigenen Server, dort verschlüsselt. Die Apps selbst verschicken nie Mails.</li><li><b>Ein Gerät als Speicherort</b>, nur wenn du es einschaltest: Andere Geräte im selben Netz erreichen dann auf Port 8793 nur die verschlüsselten Sync-Dateien, nicht die App. Auch zum Lesen braucht ein Gerät den Nachweis, dass es das Sync-Passwort kennt. Ohne ihn bekommt es keine Datei, nur die Liste mit Namen und Prüfsummen. Die Freigabe öffnet sich von selbst nur in einem Netz, das du einmal bestätigt hast („Ist das dein Heimnetz?“). Für die Rückfrage merkt sich die App die Adresse und unter Windows die Kennung des Routers, nur auf diesem Gerät. Eine Windows- oder Android-App mit einer älteren Version als dieser kann hier nichts mehr lesen. Sie bittet dann immer wieder, hier einmal das Passwort einzugeben, auch wenn es stimmt. Darum alle Geräte zuerst aktualisieren.</li><li><b>Windows-App am iPhone oder iPad bedienen</b>, nur wenn du es einschaltest: Die Oberfläche ist dann im eigenen Netz auf Port 8794 erreichbar, nur mit dem Zugang aus dem QR-Code. Er gilt nur einmal und höchstens {handy_code_minuten} Minuten. Beim Scannen bekommt das Handy einen eigenen Schlüssel. Er läuft {handy_tage} Tage nach der letzten Nutzung ab, spätestens {handy_hoechst_tage} Tage nach dem Scannen. Dann scannst du den QR-Code neu. Die Verbindung im eigenen Netz läuft unverschlüsselt (http): Wer im selben WLAN mitlesen kann, sieht auch den Schlüssel. Schalte die Freigabe darum nur in einem Netz ein, dem du vertraust. Unter „Verbundene Handys“ siehst du alle und entfernst jedes einzeln. Wie beim Speicherort im selben Netz öffnet auch diese Freigabe von selbst nur in einem bestätigten Netz. „App beenden“ und das Einrichten des Synchronisierens gehen dort nicht.</li><li><b>Update</b> (Windows- und Android-App, Server (Docker) nur für Admins): Alle 30 Tage (nach einer Fehlantwort am nächsten Tag erneut) fragt die App bei GitHub die neueste Versionsnummer ab. Sie fragt nur <b>api.github.com</b>, ohne Anmeldung, ohne Token. Dabei sieht GitHub die IP-Adresse deines Geräts, beim Server die des Servers. Die App sendet keine Daten von dir. Die Windows- und die Android-App laden eine neuere Version zusätzlich selbst, solange „Updates automatisch installieren“ an ist. Das ist ab Werk so, dann fragen sie täglich. Sie laden nur die Datei ihrer Fassung aus dem neuesten Release. Die kommt nur von <b>github.com</b> und den Datei-Servern von GitHub: <b>release-assets.<wbr>githubusercontent.<wbr>com</b>, <b>objects.<wbr>githubusercontent.<wbr>com</b>. Die Datei hat höchstens 64&nbsp;MB. Vor dem Installieren prüft die App Größe, Prüfsumme und die Signatur des Entwicklers und nimmt nur eine neuere Version. Der Server (Docker) und die Web-App laden nichts herunter und installieren nichts. Wo die App nicht selbst installiert, gilt: <b>Jetzt aktualisieren</b> öffnet die Datei der neuesten Version im Browser. Das Laden und Installieren machen dann Browser und Gerät, erst wenn du tippst. Auf „Jetzt auf Update prüfen“ stellt die App dieselbe Abfrage sofort, höchstens einmal je Minute. Das geht auch, wenn die Prüfung ausgeschaltet ist. {update_stand} {update_aus}</li><li><b>Web-App ohne Server:</b> Sie spricht nur mit dem Server, der sie ausliefert, und, wenn du es einrichtest, mit GitHub (siehe oben). Vor dem Synchronisieren fragt sie bei <b>api.github.com</b> ohne Token und ohne Daten nach, ob GitHub antwortet. Ihre Programmdateien kommen beim ersten Start und bei einer neuen Version von dieser Adresse. Der Betreiber dieser Adresse sieht dabei deine IP-Adresse, aber keine Eingaben.</li></ul><p>In jeder Sync-Datei stehen auch der Name dieses Geräts, die Fassung und grob das Gerät (Modell oder Browser und System). Sie sind verschlüsselt wie deine Einträge. So zeigen deine anderen Geräte es in ihrer Liste. Eine Seriennummer oder IP-Adresse steht nicht darin.</p><p><b>Eingebaute Bibliotheken</b></p><ul><li><b>ZXing</b> (Android-App) liest den QR-Code beim Koppeln. Die Bibliothek baut keine Verbindung auf.</li><li><b>pycryptodome</b> (Web-App ohne Server) verschlüsselt Sicherung und Sync-Dateien, weil ihr Python im Browser keine eigene mitbringt. Die Bibliothek rechnet nur und baut keine Verbindung auf. Die Windows-App, die Android-App und der Server (Docker) nutzen dafür OpenSSL.</li><li><b>Python-Kern</b> (Web-App ohne Server) ist ein eigener Bau von Pyodide mit einer neueren Datenbank (SQLite 3.55.0). Er baut keine Verbindung auf und lädt nichts nach.</li></ul><p><b>Android</b></p><ul><li>Die Kamera nutzt die App nur zum Scannen des QR-Codes beim Koppeln. Android fragt erst beim ersten Scannen. Ohne Kamera geht alles andere weiter.</li><li>Die Android-App legt ihre verschlüsselte Sicherung in den Cloud-Ordner deines eigenen Kontos. Die Verbindung dorthin macht dein Gerät, nicht die App.</li><li>Außerdem nimmt die Gerätesicherung von Google die Datenbank mit. Die App verschlüsselt sie dafür nicht eigens. Ab Android 9 geschieht das nur, wenn das Gerät die Sicherung verschlüsselt (mit gesetzter Bildschirmsperre). Passwort-Schlüssel und GitHub-Token sind davon ausgenommen. Wer das nicht möchte, schaltet in den Android-Einstellungen die Google-Sicherung für Apps aus. Android 7 und 8 sichern die App gar nicht, auch nicht beim Umzug per Kabel. Nutze dort eine Sicherungsdatei.</li><li>Ab Android 17 fragt die App nach dem Recht „Geräte in der Nähe“. Sie fragt erst, wenn du einen dieser Wege nutzt: Eigener Server im eigenen Netz, Koppeln per Code oder „Dieses Gerät als Speicherort“. Android verlangt es für jede Verbindung im eigenen Netz. Die App sucht damit keine Geräte und verbindet sich nur wie oben beschrieben. Ohne das Recht gehen diese Wege nicht. Zeigt der Name deines Servers zu Hause auf eine Adresse im eigenen Netz, braucht auch er das Recht. Scheitert das Synchronisieren mit deinem Server und fehlt das Recht, bittet die App deshalb auch dann darum. GitHub, der Cloud-Ordner und ein Server mit öffentlicher Adresse brauchen es nicht.</li>{gehen_android_datenschutz}</ul><p><b>Eigener Server</b></p><ul><li>Die App hat ohne Anmeldedienst keine Anmeldung. Betreibe einen Server nur in einem privaten Netz oder hinter einem geschützten Zugang.</li><li>Für die Liste deiner Anmeldungen merkt sich der Anmeldedienst je Anmeldung nur grob die Art. Beispiele sind „Browser · Chrome · Windows“ oder „Android-App“. Bei Apps merkt er sich dazu den Gerätenamen. Er merkt sich auch, seit wann sie besteht und wann sie zuletzt aktiv war. Nie merkt er sich die IP-Adresse oder den ganzen Browser-Kennsatz. Das bleibt nur so lange, wie die Anmeldung gilt. Eine Sicherung des Servers enthält es, solange sie aufbewahrt wird. Unter {weg_einstellungen_geraete}, Kachel „Angemeldete Geräte“, siehst du alle und meldest einzeln oder überall sonst ab.</li><li>Gegen Raten und Missbrauch zählt der Anmeldedienst je Adresse falsche Passwörter und Links, Anfragen bei „Passwort vergessen“ und neue Konten. Bei IPv6 zählt er nur den Netzanteil, den eingegebenen Namen nur als Prüfsumme. Nach einer Anmeldung merkt er sich 30 Tage lang, von welcher Adresse du dich angemeldet hast. Das liegt nur im Arbeitsspeicher. Ein Neustart des Servers löscht es. Nur eine laufende Sperre (höchstens eine Stunde) steht auch in einer Datei auf dem Server, damit sie einen Neustart übersteht.</li></ul><p><b>Fehlerprotokoll</b></p><ul><li>Die App merkt sich die letzten 50 unerwarteten Fehler nur auf diesem Gerät ({weg_einstellungen_ueber}). Sie sendet sie nie, weitergeben kannst nur du sie mit „Kopieren“. Das Protokoll des Servers (Docker) nennt bei einem Fehler nur Art, Bereich der App (ohne Datum) und Stelle im Programm. Deine Eingaben nennt es nie.</li></ul><p><b>Gelöschte Tage (Papierkorb)</b></p><ul><li>Geleerte Tage und gelöschte Einträge bleiben 30 Tage im Papierkorb, nur auf diesem Gerät. Bei jedem Eintrag steht, an welchem Tag er entfernt wird („wird am … entfernt“). So lange stehen sie auch in Sicherungsdateien aus dieser Zeit. Mit <b>Endgültig löschen</b> entfernst du einen Eintrag früher, nach einer Rückfrage. Das lässt sich nicht rückgängig machen. In Sicherungsdateien, die du vorher gemacht hast, steht er weiter. Beim Einspielen einer Sicherung kommt der Papierkorb nicht mit.</li><li>Wenn Endgültig löschen nicht klappt, nennt die Meldung das Datum des Eintrags.</li></ul>{datenschutz_seite}${HILFE_URHEBER}`}
};
const HILFE_GILT = {
  faq_quote: () => HILFE_GILT.quote(),
  faq_gleittag: () => modulAn("gleittage"),
  faq_sync_passwort: () => HILFE_GILT.sync(),
  faq_urlaub_uebertragen: () => HILFE_GILT.urlaub(),
  faq_krank_dienst: () => HILFE_GILT.krank(),
  faq_geraet_wechseln: () => modulAn("abgleich") || modulAn("sicherung"),
  faq_sicherung_zurueck: () => HILFE_GILT.sicherung(),
  faq_daten_loeschen: () => HILFE_GILT.zuruecksetzen(),
  monat_raster: () => modulAn("monat"),
  urlaub: () => modulAn("urlaub"),
  zusatzurlaub: () => modulAn("urlaub"),
  elternzeit_kuerzen: () => modulAn("urlaub"),
  resturlaub: () => modulAn("urlaub"),
  gleitzeit: () => modulAn("gleittage") || modulAn("gleitzeit"),
  sicherung: () => modulAn("sicherung"),
  sondertage: () => modulAn("sonderurlaub") || modulAn("kind_krank"),
  dienstbefreiung: () => modulAn("dienstbefreiung"),
  dienstbefreiung_einsatz: () => HILFE_GILT.dienstbefreiung(),
  monatsnachweis: () => modulAn("monatsnachweis"),
  unterschrift: () => modulAn("monatsnachweis"),
  kurzbefehle: () => PLATTFORM === "android",
  gehen_meldung: () => PLATTFORM === "android" && modulAn("stempel") && modulAn("gehen_vergessen"),
  laufende_uhr: () => modulAn("stempel"),
  widget: () => PLATTFORM === "android",
  uhr_meldung: () => PLATTFORM === "android" && modulAn("stempel"),
  fehler_melden: () => PLATTFORM === "android",
  wiederherstellen: () => modulAn("sicherung"),
  daten_pruefen: () => modulAn("sicherung"),
  gleitzeit_verlauf: () => modulAn("gleitzeit"),
  kappung: () => modulAn("gleitzeit"),
  update: () => updateHier(),
  neue_version: () => WEB_PLATTFORMEN.includes(PLATTFORM),
  vorschau_start: () => PLATTFORM === "browser",                 // nur die Web-App ohne Server zeigt beim Start die gemerkte Seite (start.js)
  zutun: () => modulAn("zutun"),
  quote: () => HILFE_BEDINGUNG.quote(),
  krank: () => modulAn("krank"),
  sync: () => modulAn("abgleich"),
  sync_symbol: () => modulAn("abgleich"),
  anmeldedienst: () => modulAn("abgleich"),
  angemeldete_geraete: () => PERSON,
  quote_ampel: () => mitGrenze(),
  spielraum: () => mitGrenze(),
  familientage: () => modulAn("familientage"),
  angespart: () => modulAn("angespart"),
  uebersicht: () => hoModus() !== "kein" && modulAn("nachweis"),
  freizeitkonto: () => modulAn("freizeit"),
  planung: () => modulAn("planung") && modulAn("urlaub"),           // die Planung ist ein Abschnitt der Seite Urlaub
  handy_sicherung: () => ["android", "browser"].includes(PLATTFORM) && modulAn("sicherung"),   // wie sichInfo in sicherung.js
  zuruecksetzen: () => !DEMO?.aktiv && !FERN,                   // wie werkKarte in einstellungen_module.js
  brueckentage: () => modulAn("urlaub"),
  export: () => modulAn("export"),
  exporte: () => modulAn("export"),
  personen: () => PERSON,
  admin: () => PERSON && ADMIN,
  sync_aus: () => modulAn("abgleich"),
  github: () => modulAn("abgleich") && modulAn("github"),
  gehen_vergessen: () => modulAn("stempel") && modulAn("gehen_vergessen"),
  beginn_korrigieren: () => modulAn("stempel"),
  wochenziel: () => modulAn("woche"),
  jahresrueckblick: () => modulAn("jahr")
};
const hilfeSichtbar = s => !HILFE_GILT[s] || !!HILFE_GILT[s]();
const WEB_PLATTFORMEN = ["browser", "server"];                  // Web-App: lädt neue Versionen selbst von ihrer Adresse (Band „Neue Version bereit“)

async function hilfeKindKrank() {
  try { return (await api("GET", `/urlaub/${heute.getFullYear()}`)).kind_krank_max; } catch (e) { return HILFE_KEIN_WERT; }
}
async function hilfeUpdateAn() {
  if (!updateHier()) return null;
  try { const u = await api("GET", "/update"); return typeof u?.an === "boolean" ? u.an : null; } catch (e) { return null; }
}
const UPDATE_PLATTFORMEN = ["desktop", "android"];              // diese Fassungen fragen bei GitHub nach einer neuen Version, der Server nur für Admins
const updateHier = () => UPDATE_PLATTFORMEN.includes(PLATTFORM) || (PLATTFORM === "server" && !!PERSON && ADMIN);
const HILFE_UPDATE_STAND = {true: "Bei dir ist die Abfrage an.", false: "Bei dir ist die Abfrage aus. Die App fragt nicht von selbst bei GitHub nach und lädt nichts.", null: "Die Abfrage ist ab Werk an."};
const HILFE_ARBEITSTAG = "ein normaler Arbeitstag";
const hilfeNurAn = paare => paare.filter(([, an]) => an).map(([n]) => n);
const hilfeRechnet = () => aufzaehlung(hilfeNurAn([["die Quote", hoModus() === "grenze" || hoModus() === "ohne"], ["Gleitzeit", modulAn("gleitzeit")],
  ["Urlaub", modulAn("urlaub")], ["Krankheit", modulAn("krank")], ["die Homeoffice-Übersicht", hoModus() !== "kein" && modulAn("nachweis")]])) || "deine Arbeitszeit";
const hilfeSchnellwahl = () => aufzaehlung(hilfeNurAn([["Homeoffice", einOrt() !== "dst"], ["Büro", einOrt() !== "ho"], ["Krank", modulAn("krank")]]));
const hilfePlanArten = () => aufzaehlung(hilfeNurAn([["Erholungsurlaub", true], ["Gleittage", modulAn("gleittage")], ["Angesparten Urlaub", modulAn("angespart")],
  ["Familientage", modulAn("familientage")], ["Sonderurlaub", modulAn("sonderurlaub")]]), "oder");
const hilfeKacheln = () => aufzaehlung(hilfeNurAn([["„Heute“ (gearbeitet gegen das Tagessoll)", true], ["„Diese Woche“ (Ist und Saldo bis heute)", modulAn("woche")], ["Gleitzeit", modulAn("gleitzeit")],
  ["Urlaub", modulAn("urlaub")], ["Freizeitkonto", modulAn("freizeit")], ["Krank", modulAn("krank")]]));
const hilfeStartTage = () => aufzaehlung(hilfeNurAn([["Urlaub", modulAn("urlaub")], ["Gleittage", modulAn("gleittage")], ["Kranktage", modulAn("krank")],
  ["„Kind krank“", modulAn("kind_krank")]]));
const hilfeUebersichtTage = () => hilfeNurAn([["Tage Erholungsurlaub", modulAn("urlaub")], ["Tage Angesparter Urlaub", modulAn("angespart")], ["Gleittage", modulAn("gleittage")], ["Tage Sonderurlaub", modulAn("sonderurlaub")], ["Kranktage", modulAn("krank")],
  ["Tage Kind krank", modulAn("kind_krank")], ["Tage Dienstbefreiung (ganztags und stundenweise)", modulAn("dienstbefreiung")], ["Tage Krank im Dienst (nur aufgeführt)", modulAn("krank")], ["Elternzeit-Tage", true]]);
const HILFE_WORD = "Word (nur Monatsnachweis)";
const HILFE_EXPORT_FORMATE = [["ex_pdf", ["PDF"]], ["ex_office", ["Excel", HILFE_WORD]], ["ex_daten", ["CSV"]]];
const HILFE_KEINE_FORMATE = "keine Formate, sie sind alle abgeschaltet";
const HILFE_KALENDER = "einen Kalender (.ics) mit deinen Abwesenheiten";   // export.ICS_ARTEN: alle ganztägigen Arten
const hilfeFormate = m => HILFE_EXPORT_FORMATE.find(([k]) => k === m)[1].filter(n => n !== HILFE_WORD || modulAn("monatsnachweis"));
function hilfeExportFormate() {
  const formate = HILFE_EXPORT_FORMATE.filter(([m]) => modulAn(m)).flatMap(([m]) => hilfeFormate(m));
  return aufzaehlung(modulAn("ex_kalender") ? [...formate, HILFE_KALENDER] : formate) || HILFE_KEINE_FORMATE;
}
function hilfeBereiche() {
  return BEREICHE.map(([b, , reiter]) => [bereichName(b), reiter.filter(([s]) => !navWeg(s)).map(([, n]) => n)]).filter(([, r]) => r.length)
    .map(([name, r]) => `<li><b>${esc(name)}</b>${r.length > 1 || r[0] !== name ? ": " + esc(r.join(", ")) : ""}</li>`);
}
function hilfePause(stufen) {
  if (!stufen.length) return {};
  const [ab, p] = stufen[0], zw = p > PAUSE_BEISPIEL_MIN ? PAUSE_BEISPIEL_MIN : Math.floor(p / 2);
  return {pause_ab: zeitText(ab), pause_dauer: zeitText(p), pause_zwischen: zeitText(ab + zw), pause_zwischen_min: zw, pause_voll: zeitText(ab + p)};
}
const PAUSE_BEISPIEL_MIN = 25;                                  // Zwischenwert im Beispiel, solange die Pause länger ist
function hilfeUpdateAus() {
  return {update_aus: HILFE_GILT.update() ? `Ein- und ausschalten: ${weg("einstellungen", "ueber")} → Neue Version.`
    : "Die Web-App fragt nicht bei GitHub, nur bei ihrer eigenen Adresse."};
}
const hilfeGleitzeitGrenzen = (k, wort = "oder") => [[zutunSaldoGrenze(k), "Plus"], [zutunSaldoMinus(k), "Minus"]].filter(([n]) => n).map(([n, r]) => `${n} Std. im ${r}`).join(` ${wort} `);
async function hilfeWerte(k) {
  const kind = modulAn("sonderurlaub") || modulAn("kind_krank") ? await hilfeKindKrank() : HILFE_KEIN_WERT, updateAn = await hilfeUpdateAn();
  return {grenze: k.ho_grenze, ho_modus: HO_MODI[hoModus()], gleittage_max: k.gleittage_max, familientage_max: k.familientage_max, kind_krank_max: kind,
    kind_krank_dienst: KIND_KRANK_DIENSTE[k.kind_krank_dienst] || "", jahr: heute.getFullYear(), urlaub_tage: k.urlaub_tage,
    sicherung_tage: zutunSicherungTage(k), gleitzeit_grenzen: hilfeGleitzeitGrenzen(k), gleitzeit_linien: hilfeGleitzeitGrenzen(k, "und"),
    kappung_stichtag: kappungTag(k.kappung_stichtag), kappung_grenze: komma(Math.round(k.kappung_grenze_min / 6) / 10),
    wochenstunden: komma(k.wochenstunden), arbeitstage: String(k.arbeitstage).replace(/,/g, ", "), bundesland: BUNDESLAENDER[k.bundesland] || k.bundesland,
    heiligabend: k.heiligabend_frei ? "frei" : HILFE_ARBEITSTAG, silvester: k.silvester_frei ? "frei" : HILFE_ARBEITSTAG,
    himmelfahrt: k.himmelfahrt_frei ? "ein Feiertag" : HILFE_ARBEITSTAG,
    fasching: k.fasching_std === null || k.fasching_std === undefined ? "ist " + HILFE_ARBEITSTAG : "hat höchstens " + komma(k.fasching_std) + " Std. Soll",
    pausenregel: pausenText(), ...hilfePause(k.pausen || []), update_an: updateAn, update_stand: HILFE_GILT.update() ? HILFE_UPDATE_STAND[updateAn] : "",
    ort_arbeit: {kein: "Büro", nur: "Homeoffice"}[hoModus()] || "Homeoffice oder Büro", rechnet: hilfeRechnet(), schnellwahl: hilfeSchnellwahl(),
    plan_arten: hilfePlanArten(), uebersicht_kacheln: hilfeKacheln(), start_tage: hilfeStartTage(), export_formate: hilfeExportFormate(), office_formate: aufzaehlung(hilfeFormate("ex_office")), bereich_homeoffice: bereichName("homeoffice"), bereiche_zahl: hilfeBereiche().length,
    zeitformat: k.zeitformat === "dezimal" ? "7,50" : "07:30", rueck_sekunden: Math.round(RUECK_MS / 1000),
    sync_passwort_min: SYNC_PASSWORT_MIN, handy_code_minuten: HANDY_CODE_MINUTEN, handy_tage: HANDY_TAGE, handy_hoechst_tage: HANDY_HOECHST_TAGE,
    version_minuten: Math.round(VERSION_TAKT / 60000), sync_wartet_min: Math.round(SYNC_WARTET_MS / 60000), sync_takt_min: Math.round(SYNC_TAKT / 60000), grenze_name: grenzeName(datumZuIso(heute)), ...hilfeUpdateAus()};
}
const HILFE_HTML = {bereiche: () => hilfeBereiche().join(""), uebersicht_tage: () => hilfeUebersichtTage().map(n => `<li>${esc(n)}</li>`).join(""),
  gehen_android_datenschutz: () => PLATTFORM === "android" ? "<li>Die Benachrichtigung „Gehen vergessen?“ entsteht nur im Gerät. Dafür fragt die App einmal nach dem Recht für Benachrichtigungen. Abgelehnt bleibt sie aus. Für eine pünktliche Erinnerung kannst du zusätzlich „Alarme und Erinnerungen“ erlauben. Das ist freiwillig. Die App fragt nie von selbst. Damit sie auch nach einem Neustart kommt, startet Android die App dafür kurz im Hintergrund. Verbindungen gehen dabei nur zu deinem eigenen Sync-Ziel, wenn du eines eingerichtet hast (vor der Erinnerung einmal synchronisieren).</li><li>Auch die Benachrichtigung, solange die Uhr läuft, und das Widget entstehen nur im Gerät, ohne Verbindung.</li>" : "",
  datenschutz_seite: () => aufPages() ? '<p>Diese Web-App läuft bei GitHub Pages. Dafür gibt es eine eigene <a href="datenschutz.html">Datenschutzerklärung dieser Seite</a>. Dort steht auch, an wen du dich wendest, wenn du den Protokollen bei GitHub widersprechen willst (Art. 21 DSGVO). Kontakt: <a href="mailto:zeiterfassung.app@icloud.com">zeiterfassung.app@icloud.com</a>.</p>' : ""};   // nur dort liegt die Seite (grundlage.js)
const HILFE_BEDINGUNG = {
  grenze: () => mitGrenze(), ohne: () => hoModus() === "ohne", kein: () => hoModus() === "kein", nur: () => hoModus() === "nur",
  sync: () => modulAn("abgleich"), zwei_orte: () => !einOrt(), einort: () => !!einOrt(), quote: () => hoModus() === "grenze" || hoModus() === "ohne", by: () => KONFIG.bundesland === "BY",
  pausen: () => (KONFIG.pausen || []).length > 0, kk_eigen: () => KONFIG.kind_krank_dienst === "eigen", keine_gleittage: () => !KONFIG.gleittage_max,
  update_an: w => updateHier() && w.update_an !== false, start_tage: w => !!w.start_tage, uebersicht_kacheln: w => !!w.uebersicht_kacheln,
  gleitzeit_grenzen: w => !!w.gleitzeit_grenzen, tagesgrenze: w => !!w.grenze_name,
  am_server: () => PLATTFORM === "server", im_browser: () => PLATTFORM === "browser", am_rechner: () => PLATTFORM === "desktop", in_android: () => PLATTFORM === "android",
  vom_server: () => PLATTFORM === "browser" && NETZ,   // Web-App vom eigenen Server (…/mobil/): synchronisiert nur mit ihm (server.WORKER_CSP)
  freigabe: () => PLATTFORM === "desktop" || PLATTFORM === "android"   // nur dort gibt es die Freigabe für andere Geräte und die Frage nach dem Heimnetz
};
const hilfeGilt = (bed, w) => bed.split("+").every(t => t.startsWith("!") !== (HILFE_BEDINGUNG[t.replace("!", "")] || (() => modulAn(t.replace("!", ""))))(w));
const HILFE_BAUSTEIN = /\[\[(?!sonst\]\])(!?\w+(?:\+!?\w+)*)\]\]((?:(?!\[\[)[\s\S])*?)(?:\[\[sonst\]\]((?:(?!\[\[)[\s\S])*?))?\[\[\/\]\]/g;
function hilfeBausteine(text, werte) {
  for (let vorher = ""; vorher !== text;) {
    vorher = text;
    text = text.replace(HILFE_BAUSTEIN, (_, bed, ja, nein = "") => hilfeGilt(bed, werte) ? ja : nein);
  }
  return text;
}
function hilfeFuellen(text, werte) {
  return hilfeBausteine(text, werte).replace(/\{(\w+)\}/g, (_, name) => {
    if (HILFE_HTML[name]) return HILFE_HTML[name]();
    const [vorsatz, seite, unter = ""] = name.split("_");
    return esc(vorsatz === "weg" && seite ? weg(seite, unter) : werte[name] ?? "");
  });
}
const LIZENZ_ORDNER = "lizenzen/";                              // relativ: gilt auch unter /mobil/ und bei GitHub Pages
const LIZENZ_UEBERSICHT = "DRITTLIZENZEN.md";
const LIZENZ_DATEI = /`([\w.-]+\.txt)`/g;                       // Lizenztexte, die eine Zelle „Text“ nennt
const LIZENZ_NAME = /^[\w-][\w.-]*\.txt$/;                      // nur Dateien direkt im Ordner, nie ein Weg nach oben
const LIZENZ_SPALTEN = {name: "Teil", version: "Version", lizenz: "Lizenz", wofuer: "Wofür", text: "Text"};
const LIZENZ_FEHLT = "Der Text ließ sich nicht laden. Bitte später noch einmal versuchen.";
const LIZENZ_SERVER = "Server (Docker): Er enthält nur den eigenen Code. Python kommt dort aus dem Abbild, das du selbst lädst.";
const LIZENZ_OHNE = "–";                                       // Zelle ohne Angabe
const LIZENZ_KEIN_TEXT = "Kein Lizenztext nötig";
const LIZENZ_GELADEN = new Map();                               // Datei -> Versprechen des Textes: Apache-2.0 und MPL-2.0 nennen mehrere Zeilen, geladen wird einmal
function lizenzLaden(name) {
  if (!LIZENZ_NAME.test(name) && name !== LIZENZ_UEBERSICHT) return Promise.resolve(LIZENZ_FEHLT);
  if (!LIZENZ_GELADEN.has(name)) LIZENZ_GELADEN.set(name, fetch(LIZENZ_ORDNER + name).then(r => r.ok ? r.text() : Promise.reject()).catch(() => { LIZENZ_GELADEN.delete(name); return LIZENZ_FEHLT; }));
  return LIZENZ_GELADEN.get(name);
}
const lizenzZellen = zeile => zeile.trim().replace(/^\||\|$/g, "").split("|").map(z => z.trim());
function lizenzGruppen(md) {
  const gruppen = [];
  let gruppe = null, spalten = null;
  for (const zeile of md.split(/\r?\n/)) {
    if (zeile.startsWith("## ")) { gruppe = {titel: zeile.slice(3).trim(), teile: []}; gruppen.push(gruppe); spalten = null; continue; }
    if (!gruppe || !zeile.startsWith("|")) continue;
    const zellen = lizenzZellen(zeile);
    if (!spalten) { spalten = Object.fromEntries(Object.entries(LIZENZ_SPALTEN).map(([k, t]) => [k, zellen.indexOf(t)])); continue; }
    if (zellen.every(z => /^-+$/.test(z))) continue;          // Trennzeile unter dem Kopf
    const wert = k => (zellen[spalten[k]] ?? "").replace(/`/g, "");
    const texte = [...new Set(Array.from((zellen[spalten.text] ?? "").matchAll(LIZENZ_DATEI), m => m[1]).filter(d => LIZENZ_NAME.test(d)))];
    gruppe.teile.push({name: wert("name"), version: wert("version"), lizenz: wert("lizenz"), wofuer: wert("wofuer"), texte});
  }
  return gruppen.filter(g => g.teile.length);
}
function lizenzKnoten(tag, klasse, text = "") {
  const k = document.createElement(tag);
  if (klasse) k.className = klasse;
  k.textContent = text;
  return k;
}
function lizenzKnopf(name, datei, i, n) {
  const k = lizenzKnoten("button", "lizenz-knopf", n > 1 ? `Lizenztext ${i + 1}` : "Lizenztext");
  k.type = "button";
  k.dataset.klick = "lizenzText";
  k.dataset.arg = JSON.stringify([datei, name]);
  k.setAttribute("aria-label", `Lizenztext von ${name}` + (n > 1 ? ` (${i + 1} von ${n})` : ""));
  return k;
}
function lizenzTeil(t) {
  const zeile = lizenzKnoten("li", "lizenz-teil"), angaben = lizenzKnoten("div", "lizenz-angaben"), knoepfe = lizenzKnoten("div", "lizenz-knoepfe");
  const version = t.version && t.version !== LIZENZ_OHNE ? `Version ${t.version} · ` : "";
  angaben.append(lizenzKnoten("b", "", t.name), lizenzKnoten("span", "hinweis", version + t.lizenz), lizenzKnoten("span", "", t.wofuer));
  knoepfe.append(...(t.texte.length ? t.texte.map((d, i) => lizenzKnopf(t.name, d, i, t.texte.length)) : [lizenzKnoten("span", "hinweis", LIZENZ_KEIN_TEXT)]));
  zeile.append(angaben, knoepfe);
  return zeile;
}
const lizenzListeBauen = gruppen => [...gruppen.flatMap(g => {
  const liste = lizenzKnoten("ul", "lizenz-liste");
  liste.append(...g.teile.map(lizenzTeil));
  return [lizenzKnoten("h3", "lizenz-gruppe", g.titel), liste];
}), lizenzKnoten("p", "hinweis", LIZENZ_SERVER)];
async function lizenzListe() {
  const ort = $("#lizenz-liste");
  if (!ort || ort.dataset.geladen) return;
  ort.dataset.geladen = "1";
  const md = await lizenzLaden(LIZENZ_UEBERSICHT), gruppen = md === LIZENZ_FEHLT ? [] : lizenzGruppen(md);
  if (!gruppen.length) { delete ort.dataset.geladen; ort.replaceChildren(lizenzKnoten("p", "", LIZENZ_FEHLT)); ort.firstChild.setAttribute("role", "status"); return; }
  ort.replaceChildren(...lizenzListeBauen(gruppen));
}
async function lizenzText(datei, name) {
  blatt(`<div class="lizenz-oben"><h3>${esc(name)}</h3><div class="knoepfe"><button type="button" ${kl("blattZu")}>Schließen</button></div></div>
    <pre class="lizenz-text" tabindex="0" aria-label="${esc("Lizenztext von " + name)}">Wird geladen …</pre>`);
  const text = await lizenzLaden(datei), feld = $("#blatt.auf .lizenz-text");
  if (feld) feld.textContent = text;
}
const lizenzAbschnitt = () => `<details class="faq lizenzen" data-abschnitt="lizenzen" data-auf="lizenzListe"><summary>Fremde Bausteine und Lizenzen</summary><div>
      <p>Die App selbst steht unter der Lizenz PolyForm Noncommercial 1.0.0 (erste Zeile). Sie nutzt fremde Bausteine, zum Beispiel Python. Hier stehen sie je Fassung mit Version, Lizenz und Zweck. Ihren Lizenztext öffnest du in der Zeile.</p>
      <div id="lizenz-liste" class="lizenz-uebersicht"><p role="status">Wird geladen …</p></div></div></details>`;
let hilfeSuchwort = "";
const HILFE_KEINE_TREFFER = "Nichts gefunden. Versuch ein anderes Wort.";
const HILFE_UMLAUTE = {"ä": ["ae", "a"], "ö": ["oe", "o"], "ü": ["ue", "u"], "ß": ["ss", "ss"]};
const HILFE_FALTUNGEN = [0, 1];
const hilfeFalten = (t, i) => t.toLocaleLowerCase("de").replace(/[äöüß]/g, c => HILFE_UMLAUTE[c][i]);
function hilfeTrifft(text, suchwort) {
  const formen = HILFE_FALTUNGEN.map(i => hilfeFalten(text, i));
  return suchwort.split(/\s+/).filter(Boolean).every(w => HILFE_FALTUNGEN.some(i => formen[i].includes(hilfeFalten(w, i))));
}
const hilfeSuchText = d => [...[...d.querySelectorAll("summary, details > div > :not(.hilfe-weg):not(.hilfe-wiki)")].map(e => e.textContent), d.dataset.suchwort || ""].join(" ");
function hilfeFiltern() {
  const feld = $("#hilfe-suche");
  if (!feld) return;
  const war = hilfeSuchwort.trim(), wort = feld.value.trim(), treffer = new Set();
  hilfeSuchwort = feld.value;
  let anzahl = 0;
  document.querySelectorAll("#hilfe-liste .hilfe-gruppe").forEach(g => {
    let da = 0;
    g.querySelectorAll("details.faq").forEach(d => {
      const trifft = hilfeTrifft(hilfeSuchText(d), wort);
      d.hidden = !trifft;
      if (wort) d.open = trifft; else if (war) d.open = false;
      if (trifft && wort) treffer.add(d.dataset.abschnitt);
      da += trifft;
    });
    g.hidden = !da;
    if (wort) g.open = da > 0; else if (war) g.open = false;   // ohne vorheriges Wort bleibt die Gruppe des Sprungziels offen
    anzahl += da;
  });
  hilfeTrefferListe(treffer);
  $("#hilfe-leer").textContent = anzahl ? "" : HILFE_KEINE_TREFFER;
}
function hilfeTrefferListe(treffer) {
  const liste = $("#hilfe-treffer");
  liste.hidden = !treffer.size;
  liste.querySelectorAll("li").forEach(li => { li.hidden = !treffer.has(li.dataset.treffer); });
  $(HILFE_ZAHL).textContent = treffer.size ? `${treffer.size} Treffer` : "";
}
function hilfeTrefferKlick(e) {
  const a = e.target.closest("a");
  if (!a || a.getAttribute("href") !== location.hash) return;
  e.preventDefault();
  hilfeSuchwort = $("#hilfe-suche").value = "";
  hilfeFiltern();
  hilfeSpringen(a.parentElement.dataset.treffer);
}
function hilfeSuchTaste(e) {
  if (e.key === "Escape" && e.target.value) {
    e.preventDefault(); e.stopPropagation();
    e.target.value = "";
    hilfeFiltern();
  }
}
const HILFE_SUCHE = `<label for="hilfe-suche">Hilfe durchsuchen</label><input type="search" id="hilfe-suche" autocomplete="off" enterkeyhint="search" placeholder="z. B. Urlaub, Pause, Sync" aria-controls="hilfe-treffer">`;
const HILFE_ZAHL = ".hilfe-suche > p.sr";                         // Zahl der Treffer für Screenreader (ohne id: die Prüfung erlaubt .sr nur ohne)
const hilfeTrefferHtml = (abschnitte, werte) => `<p class="sr" role="status"></p><nav id="hilfe-treffer" class="hilfe-treffer" aria-label="Treffer der Suche" hidden><ul>`
  + abschnitte.map(s => `<li data-treffer="${s}" hidden><a href="#/hilfe/${s}">${hilfeFuellen(HILFE_TEXTE[s].titel, werte)}</a></li>`).join("") + "</ul></nav>";

function hilfeAdressZiel() {
  const s = hashTeile()[1] || "";
  return Object.hasOwn(HILFE_TEXTE, s) && hilfeSichtbar(s) ? s : "";
}
function hilfeAbschnitt(s, werte, offen) {
  const {titel, suchwort, weg, text} = HILFE_TEXTE[s], inhalt = hilfeFuellen(text, werte), wegText = hilfeFuellen(weg, werte).trim();
  return `<details class="faq" data-abschnitt="${s}"${suchwort ? ` data-suchwort="${esc(suchwort)}"` : ""}${s === offen ? " open" : ""}><summary id="hf-${s}">${hilfeFuellen(titel, werte)}</summary><div>`
    + `${inhalt.startsWith("<") ? inhalt : `<p>${inhalt}</p>`}${wegText ? `<p class="hilfe-weg"><b>${wegText}</b></p>` : ""}${hilfeWikiZeile(s)}</div></details>`;
}
const hilfeGruppe = ([id, titel, abschnitte], werte, offen) =>
  `<details class="hilfe-gruppe" data-gruppe="${id}"${abschnitte.includes(offen) ? " open" : ""}><summary><h3 id="hg-${id}">${esc(titel)}</h3>`
  + `<span class="hilfe-anzahl"><span aria-hidden="true">· </span>${abschnitte.length}<span class="sr"> ${abschnitte.length === 1 ? "Frage" : "Fragen"}</span></span></summary>`
  + `${abschnitte.map(s => hilfeAbschnitt(s, werte, offen)).join("")}</details>`;
function hilfeNachher(ziel) {
  const vorher = window.nachher;
  window.nachher = () => {
    if (vorher) vorher();
    const feld = $("#hilfe-suche");
    if (!feld) return;
    const springen = ziel && !history.state?.gesprungen;
    if (springen) hilfeSuchwort = "";
    feld.value = hilfeSuchwort; feld.oninput = hilfeFiltern; feld.onkeydown = hilfeSuchTaste;
    $("#hilfe-treffer").onclick = hilfeTrefferKlick;
    hilfeFiltern();
    if (!springen) return;
    history.replaceState({...history.state, gesprungen: true}, "");
    hilfeSpringen(ziel);
  };
}
function hilfeSpringen(ziel) {
  const d = document.querySelector(`details[data-abschnitt="${ziel}"]`);
  d.parentElement.closest("details.hilfe-gruppe").open = d.open = true;
  d.scrollIntoView({block: "start"});
  d.querySelector("summary").focus({preventScroll: true});
}
async function seiteHilfe() {
  const werte = await hilfeWerte(KONFIG), ziel = hilfeAdressZiel(), rueck = hilfeRueckName();
  const gruppen = HILFE_GRUPPEN.map(([id, titel, abschnitte]) => [id, titel, abschnitte.filter(hilfeSichtbar)]).filter(([, , a]) => a.length);
  hilfeNachher(ziel);
  return `<div class="card hilfe">${rueck ? `<div class="knoepfe hilfe-rueck"><button type="button" ${kl("hilfeZurueck")}>‹ Zurück zu ${esc(rueck)}</button></div>` : ""}
    <h2>Hilfe &amp; häufige Fragen</h2><p class="hinweis">${wikiLink("Ausführliche Anleitung mit Bildern im Wiki")}. Wähle einen Bereich zum Aufklappen. ${DEMO?.aktiv ? HILFE_DEMO : "Die Zahlen und Regeln hier folgen deinen Einstellungen."}</p>${HILFE_URHEBER}
    <div class="hilfe-suche">${HILFE_SUCHE}${hilfeTrefferHtml(gruppen.flatMap(([, , a]) => a), werte)}</div><div id="hilfe-liste">${gruppen.map(g => hilfeGruppe(g, werte, ziel)).join("")}<p id="hilfe-leer" class="leer" role="status"></p></div></div>
    <div class="card"><h2>Über diese App</h2>
      <p class="ueber-app"><b>Zeiterfassung</b><br>Version <span class="app-version">${esc(versionText(APP_VERSION) || "–")}</span>${appsLink()}</p>
      <p class="ueber-app">${QUELLTEXT_HINWEIS}</p>
      <div class="ueber-app">${lizenzAbschnitt()}</div></div>`;
}
// ---- anlauf.js ----
"use strict";
new MutationObserver(liste => liste.forEach(m => m.addedNodes.forEach(k => {
  if (k.nodeType !== 1) return;
  if (k.dataset.stil !== undefined) stilSetzen(k);
  k.querySelectorAll("[data-stil]").forEach(stilSetzen);
}))).observe(document.documentElement, {childList: true, subtree: true});
new MutationObserver(liste => liste.forEach(m => { if (m.target.matches?.(GEWAEHLT)) gewaehltMelden(m.target); }))
  .observe(document.documentElement, {attributes: true, attributeFilter: ["class"], subtree: true});
$("#seitennav").innerHTML = BEREICHE.map(([b]) => navLink(b)).join("");
$("#seitennav a[data-t=hilfe]")?.addEventListener("click", navHilfe);   // ?.: das Bündel unter node (Gegentests Sicherung) hat keine echte Seitenleiste
const FAB = `<button class="fab" id="fab" aria-label="Stempeluhr"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg></button>`;
const NAV_MITTE = HANDY_NAV.indexOf("+");
const navHaelfte = bs => `<div class="nav-haelfte">${bs.map(navLink).join("")}</div>`;
$("#nav").innerHTML = navHaelfte(HANDY_NAV.slice(0, NAV_MITTE)) + FAB + navHaelfte(HANDY_NAV.slice(NAV_MITTE + 1));
$("#reiter").onclick = reiterKlick;
$("#reiter").onkeydown = reiterTaste;
$("#fab").onclick = gesperrt(plusTaste);
$("#menue").onclick = menueBlatt;
const KOPF = "#huelle > header";
function kopfEndeMerken() { const k = $(KOPF); if (k) document.body.style.setProperty("--kopf-unten", Math.ceil(k.getBoundingClientRect().bottom + scrollY) + "px"); }
new ResizeObserver(kopfEndeMerken).observe($(KOPF));
function kopfleisteHoeheMerken() {
  const leiste = $(".kopfleiste");
  if (!leiste) return;                                               // nach „App beenden“ (wie kopfEndeMerken)
  const wurzel = document.documentElement.style, hoehe = Math.ceil(leiste.getBoundingClientRect().height) + "px";
  if (hoehe !== wurzel.getPropertyValue("--kopfleiste-hoehe")) requestAnimationFrame(() => wurzel.setProperty("--kopfleiste-hoehe", hoehe));
}
new ResizeObserver(kopfleisteHoeheMerken).observe($(".kopfleiste"));

weitMq.addEventListener("change", darstellung);
$("#zurueck").onclick = () => {
  const eltern = elternSeite(seitenName(), hashTeile()[1]);
  if (eltern) zeigen.vorige === "#/" + eltern ? history.back() : location.replace("#/" + eltern);
  else if (verlauf.tiefe > 0) history.back(); else location.hash = ADRESSE_START;
};
personPruefen((document.cookie.match(/(?:^|; )ho_person=([^;]*)/) || [])[1] || "");
darstellung();
toastFeld();
tastaturBeobachten();
try { const m = sessionStorage.getItem(EIGEN + "ho_meldung"); if (m) { sessionStorage.removeItem(EIGEN + "ho_meldung"); setTimeout(() => toast(m, 8000), 300); } } catch (e) {}


document.addEventListener("click", async ev => {
  const a = ev.target.closest && ev.target.closest("a[href^='api/']"), ziel = a ? a.getAttribute("href").split("?")[0] : "";   // ohne Abfrage (Monatsnachweis ?name=…); auch Textlinks (Monatsübersicht als PDF), sonst öffnet die App am iPhone die Datei ohne Weg zurück
  if (a && (a.id === "sich-dl" || a.id === "hs-dl")) handGesichert();   // Sicherung von Hand (Herunterladen oder Teilen): Zeitpunkt merken
  if (!a || /[?&]ansehen=1/.test(a.getAttribute("href")) || !/(\.(pdf|docx|xlsx|csv|json|ics|db|zsich)|api\/sicherung|api\/abgleich\/datei)$/i.test(ziel)) return;   // „ansehen“: Kalender öffnen statt laden (wie bisher)
  if (alsApp() && !teilenMoeglich()) {                               // App-Ansicht ohne Teilen-Menü: nicht in die Datei hineinlaufen (auch PDF: pdfSpeichern fiele auf location.href zurück)
    ev.preventDefault();
    toast(MELDUNG_APP_OHNE_TEILEN + (PLATTFORM === "browser" ? "" : MELDUNG_IM_BROWSER));
    return;
  }
  if (/\.pdf$/i.test(ziel) && !(teilenAn() && teilenMoeglich())) {
    ev.preventDefault();
    await pdfKlick(a.getAttribute("href"));
    return;
  }
  if (!teilenAn() || !teilenMoeglich()) return;
  ev.preventDefault();
  try { await dateiTeilen(a.getAttribute("href")); }
  catch (e) {
    if (e.name === "AbortError") return;
    if (alsApp()) { toast("Teilen nicht möglich (" + e.message + ")."); return; }
    toast("Teilen nicht möglich (" + e.message + "). Die Datei wird heruntergeladen."); location.href = a.getAttribute("href");
  }
});
function versionZeigen() { if (!APP_VERSION) return; $("#app-version").textContent = versionText(APP_VERSION); $("#fuss-version").hidden = false; }
const SEITEN = {start: async () => (await Promise.all([browserWahlHtml(true), seiteStart()])).join(""), tag: seiteTag, monat: seiteMonat, woche: seiteWoche, horest: seiteHoRest, jahr: seiteJahr, urlaub: seiteUrlaub, krank: seiteKrank, steuer: seiteSteuer, export: seiteExport, sicherung: seiteSicherung, sync: seiteSync, einstellungen: seiteEinstellungen, hilfe: seiteHilfe, sondertage: seiteSondertage, monatsnachweis: seiteMonatsnachweis, suche: seiteSuche};
window.addEventListener("scroll", () => document.body.classList.toggle("gescrollt", window.scrollY > 6), {passive: true});
kuerzelLinkSetzen();                                        // Kürzel „?“ am Fußzeilen-Link nur, wenn die Kürzel an sind (stempeluhr.js)
neuErsterStart(speicher.l("ho_appv", ""));                  // vor dem Merken der Version: ein neues Gerät sieht „Neu in dieser Version“ nie (darstellung.js)
{ const v = document.currentScript ? new URL(document.currentScript.src).searchParams.get("v") : "";
  if (v && speicher.l("ho_appv", "") !== v) { seitenCacheLeeren(); speicher.s("ho_appv", v); } }
if (kernLaedt()) zeigen(true).catch(() => {});
nachErsterSeite(glasVorwaermen);   // nach der ersten echten Seite wie Sync und Update-Prüfung: der Start (sichtbar, bedienbar) bleibt frei
fetch("api/version").then(r => r.json()).then(d => { if (speicher.l("ho_appv", "") !== d.version) { seitenCacheLeeren(); speicher.s("ho_appv", d.version); } APP_VERSION = d.version; APP_NAME = d.name || ""; speicher.s("ho_appn", APP_NAME); versionZeigen(); if (d.plattform === "desktop" && !d.fern) beendenKnopf();
  PLATTFORM = d.plattform || "server"; FERN = !!d.fern; if (MIT_SYNC.includes(PLATTFORM)) syncStart(); voreinstellungUebernehmen();
  nachErsterSeite(() => { netzAutomatik().finally(githubAutomatik); versionBeobachten(); });
  nachErsterSeite(neuAnbieten);                         // „Neu in dieser Version“ erst, wenn die Version bekannt und die Seite gezeichnet ist
  if (["desktop", "android"].includes(PLATTFORM) && !FERN) nachErsterSeite(updateInstalliertMelden);   // einmal „Neue Version installiert“ nach einem Selbst-Update
  if (PLATTFORM === "server" && "serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  if (PLATTFORM === "browser" && seitenName() === "start" && sichernFaellig()) zeigen();
  datenschutzLink();                                     // nur auf GitHub Pages (aufPages)
}).catch(() => { APP_VERSION = speicher.l("ho_appv", ""); APP_NAME = speicher.l("ho_appn", ""); versionZeigen(); }).finally(() => plattformGemeldet());
async function voreinstellungUebernehmen() {
  if (speicher.l("ho_akzent", "") || speicher.l("ho_farbe", "")) return;
  try {
    const v = (await api("GET", "/profile")).voreinstellung;
    if (!v || speicher.l("ho_akzent", "") || speicher.l("ho_farbe", "")) return;
    if (v.akzent) speicher.s("ho_akzent", v.akzent);
    if (v.farbe) speicher.s("ho_farbe", v.farbe);
    darstellung(); if (seitenName() === "einstellungen") zeigen();
  } catch (e) { /* ohne Verbindung: beim nächsten Start */ }
}
window.addEventListener("online", () => { OHNE_NETZ = false; if (!eingabeOffen()) zeigen(); else if ($("#inhalt .ohne-netz")) neuerStandHinweis(); netzZurueck(); });   // Netz wieder da: gleich synchronisieren (grundlage.js); einen neuen Stand meldet dann neuZeichnen
window.addEventListener("offline", () => { if (PLATTFORM !== "browser" && !eingabeOffen()) zeigen(); });      // die eigenständige Web-App rechnet im Gerät und braucht kein Netz
const OHNE_MERKER = "[type=search], [type=file], [data-nur-geraet], [data-navigation]";   // data-navigation: Datumsfeld im Kopf, das nur zur Seite springt
function eingabeMerken(ev) {
  if (seitenName() !== "suche" && !ev.target.matches(OHNE_MERKER)) $("#inhalt").dataset.geaendert = 1;
}
$("#inhalt").addEventListener("input", eingabeMerken);
$("#inhalt").addEventListener("click", vorschauMeldet);
$("#j-zurueck").onclick = () => setJahr(jahr - 1);
$("#j-vor").onclick = () => setJahr(jahr + 1);
$("#j-heute").onclick = () => setJahr(heute.getFullYear());
function zumHeutigenTag() {
  zeitDatum = zeitHeuteIso(); jahr = heute.getFullYear(); monat = heute.getMonth() + 1;
  const ziel = `#/tag/${zeitDatum}`;
  if (location.hash === ziel) zeigen(); else location.hash = ziel;
}
$("#zu-heute").innerHTML = sym("heute");
$("#suche-knopf").innerHTML = sym("suche");
$("#suche-knopf").onclick = () => { location.hash = "#/suche"; };   // Lupe: Tage suchen (Auftrag A6)
$("#farb-knopf").onclick = farbeUmschalten; darstellung();
$("#sync-symbol").onclick = syncSymbolTippen;
$("#zu-heute").onclick = zumHeutigenTag;
window.addEventListener("hashchange", seiteGewechselt);
window.addEventListener("popstate", blattVerlauf);
document.addEventListener("click", blattKlickMerken, true);     // Auslöser eines Blatts auch ohne Fokus (Safari, bausteine/blatt.js)
document.addEventListener("focusin", blattFokusGewechselt);
if (!history.state) history.replaceState({tiefe: 0}, "");          // erster Eintrag der App in diesem Tab
verlaufMerken();
const OHNE_SPERRE = ["syncScannen"];                                // derselbe Knopf beendet das Lesen des QR-Codes
function tagWechselPruefen() {
  if (document.hidden) return;
  const gestern = zeitHeuteIso();
  if (!heuteNachziehen()) return;
  zeitNachziehen(gestern);
  seitenCacheLeeren();
  stempelAnzeige();
  planBlattNachziehen();
  regelnHolen().then(() => eingabeOffen() ? navAnpassen() : zeigen());   // erst danach prüfen: Inzwischen kann eine Eingabe begonnen haben
}
function sekundenTakt() {
  tagWechselPruefen();
  if (!stempelDaten || !stempelDaten.laeuft) return;
  regelzeitPruefen();
  if (document.hidden) return;
  const minute = Math.floor(stempelSekunden() / 60) + "/" + laufendeMinuten() + "/" + laufendesKonto();   // Minute seit Beginn und die Werte: ein Wert, der stillsteht (Kappzeit), oder einer, der nicht im selben Takt kippt, zählt beides
  if (minute !== LAUFEND_STAND) { LAUFEND_STAND = minute; gleitzeitLaufend(); } else pflichtHinweisLaufend();
  const s = uhr(stempelSekunden());
  [$("#b-uhr"), $("#s-uhr")].forEach(e => { if (e) e.textContent = s; });
}
setInterval(sekundenTakt, 1000);
setInterval(quoteAmpelLaufend, QUOTE_AMPEL_TAKT);                    // Quote-Ampel mit der laufenden Uhr (bausteine/quote_ampel.js)
setInterval(syncStatusLaufend, SYNC_STATUS_TAKT);                  // Statuszeile der Seite Synchronisieren (darstellung.js)
setInterval(syncWolkeLaufend, SYNC_STATUS_TAKT);                   // Wolke gelb, wenn der letzte Sync zu lange her ist (grundlage.js)
if (seitenName() !== "start") stempelLaden().then(gehenVergessenPruefen);     // der Live-Stand fragt den Stand selbst ab
beimSichtwechsel(() => { if (!document.hidden) { tagWechselPruefen(); quoteAmpelLaufend(); if (modulAn("stempel")) stempelZurueck(); } });   // die Ampel ruht, solange die App verborgen ist
beimSichtwechsel(lokalesNetzPruefen);          // zurück aus den Einstellungen: Hinweis zum Recht fürs eigene Netz weg (darstellung.js)
beimSichtwechsel(alarmRechtPruefen);            // zurück aus der Systemseite „Alarme und Erinnerungen“: Hinweis zur Erinnerung weg (darstellung.js)
beimSichtwechsel(updateErlaubnisPruefen);      // zurück aus der Systemeinstellung: Hinweis zum Selbst-Update weg (darstellung.js)
beimSichtwechsel(vorDemVerbergen);             // Web-App: wartende Änderung vor dem Verbergen hinaus (grundlage.js)
addEventListener("pagehide", vorDemVerbergen);

document.addEventListener("toggle", ev => { const d = ev.target, k = d.dataset?.merken, f = d.open && AKTIONEN[d.dataset?.auf]; if (d.classList?.contains("jp-auf")) { jpOffen = d.open; monatKlebt(); } if (k) speicher.s(k, d.open ? "1" : ""); if (f) f(); }, true);
addEventListener("resize", monatKlebt);
addEventListener("resize", navPasst);
$("#blatt-inh").addEventListener("focusin", e => {                     // nur das Blatt scrollen, nie die Seite dahinter
  const inh = e.currentTarget; if (e.target === inh) return;
  const f = e.target.getBoundingClientRect(), r = inh.getBoundingClientRect(), unten = Math.min(r.bottom, innerHeight) - 12;
  if (f.bottom > unten) inh.scrollTop += f.bottom - unten; else if (f.top < r.top + 12) inh.scrollTop -= r.top + 12 - f.top;
});
const FELDER = "input, select, textarea";
function feldFreiHolen(e) {
  if (e.target.matches?.(FELDER) && !e.target.closest("#blatt")) e.target.scrollIntoView({block: "nearest", inline: "nearest"});
}
document.addEventListener("focusin", feldFreiHolen);
function erstBeimFokus(e) {
  if (e.target.matches?.("[data-erst-fokus]")) e.target.readOnly = false;
}
document.addEventListener("focusin", erstBeimFokus);
function feldNormieren(e) {
  if (e.target.matches?.("input[data-zeit]")) e.target.value = feldWert(e.target);
}
document.addEventListener("blur", feldNormieren, true);
document.addEventListener("submit", ev => ev.preventDefault());   // Formulare gibt es nur um Passwortfelder (pwForm); abgeschickt wird nie, die Knöpfe senden selbst
$("#sprung").onclick = () => $("#inhalt").focus();   // Tastatur: am Menü vorbei direkt zum Inhalt (kein Link: #inhalt wäre für die Seitenwahl eine Adresse)
zeitWischen($("#inhalt"));                                    // Tag, Woche, Monat: waagrecht wischen blättert (bausteine/zeitnavi.js)
$("#blatt").onclick = e => { if (e.target.id === "blatt") blattZu(); };
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { blattZu(); return; }
  if (enterImBlatt(e)) return;                                                       // Enter im Blatt (bausteine/blatt.js)
  if ((e.key === "Enter" || e.key === " ") && document.activeElement?.matches(TIPPBAR)) { e.preventDefault(); document.activeElement.click(); return; }
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName || "") || $("#blatt").classList.contains("auf")) return;
  if (rueckTaste(e)) return;                                                         // Strg+Z / ⌘+Z bei offener Rückgängig-Leiste
  if (document.activeElement?.closest("[role=tablist], #tag-daneben")) return;      // Pfeile in der Reiterleiste und in der Spalte bewegen den Fokus, blättern nicht
  if (rasterTaste(e)) return;                                                        // Pfeile im Monats-Raster gehen von Tag zu Tag
  if (zeitTaste(e)) return;
  if (kuerzelTaste(e)) return;                                                       // K, G, P und ? (stempeluhr.js)
  if ((e.key === "t" || e.key === "T") && seitenName() === "horest") zuHeute();
  if ((e.key === "n" || e.key === "N") && !e.repeat && !e.altKey && !e.ctrlKey && !e.metaKey && !$("#einrichtung")) zeitVerwerfenOk().then(ok => { if (ok) heuteEintragen(); });
});


regelnHolen().finally(async () => { try { await zeigen(); } finally { ersteSeiteGezeichnet(); } if (seitenName() !== "start") zutunZahlLaden(); });   // Zahl am Symbol; der Live-Stand fragt selbst

const AKTIONEN = {profilWaehlen, einrichtungVorlage, regelnVorlage, umzugBlatt, uebersichtHoch, uebersichtRunter, uebersichtStandard, zutunSpaeter, zutunAus, zutunAlleTage, nachtragMerken, syncGithub, syncGithubTrennen, syncServerAbmelden, geraetEntfernen, ueberallAbmelden, monatOeffnen, exportHeute, neuLaden, appBeenden, kuerzelUebersicht, browserWaehlen, syncAlle, syncDateiWaehlen, syncJetzt, profilAnwenden, profilSpeichern, profilLoeschen, profilDateiWaehlen, modulVorlage, personAbmelden, personUmbenennen, benutzerAendern, mailAendern, selbstLoeschen, adminLoeschen, adminSitzungenBeenden, adminPasswort, adminSperren, adminSperreAufheben, adminRolle, adminMail, adminTestMail, smtpSpeichern, smtpPasswortEntfernen, smtpAus, adminNeuAnlegen, adminEinladung, adminPasswortRegeln, adminPapierkorbLeeren, adminPapierkorbZurueck, syncKoppeln, syncKoppelnAnnehmen, lokalesNetzErlauben, syncScannen, syncOrdner, syncPasswort, syncServer, syncWahl, abschnittBearbeiten, akzentStandard, anspruchSpeichern, bueroSetzen, dateiWaehlen, demoEnde, demoStart, familientageSchalten, freizeitSetzen, gleitzeitSetzen, handyJetzt, handyPasswort, handyWieder, heuteEintragen, kontoLoeschen, kontoSpeichern, monatAnsicht, monatBlaettern, rueckgaengig, planAlle, planArtWaehlen, planEintragen, planLoeschen, planZuruecksetzen, regelnSpeichern, regelnStandard, regelnVersionWeg, schritt, stempelBlatt, plusTaste, pauseMachen, beginnKorrigieren, uebertragAuto, anspruchNachRegel, uebertragSpeichern, urlaubAnsicht, werkseinstellungen, wiederherstellen, zeitBlaettern, zeitHeute, zeitKalender, tagBearbeiten, eintragNeu, zeitBearbeitenOeffnen, zuHeute, zeigen, nachweisHeute, nachweisMonatWaehlen, datenPruefen, appPruefen, jahreswechselErledigt, einrichtungWeiter, einrichtungZurueck, einrichtungFertig, einrichtungUeberspringen, rundgang, rundgangStart, neuNichtMehr, blattZu, syncEinrichten, syncWegWaehlen, syncWeiter, syncZurueck, syncAbbrechen, syncFertig, syncAlleWege, lizenzListe, lizenzText, syncGeraetEntfernen, syncHandyEntfernen, syncNetzBestaetigen, syncGeraetName, brueckeEintragen, krankEintragen, attestBlatt, krankPhaseZeigen, hilfeZuSeite, farbeUmschalten, zumHeutigenTag, hilfeZurueck, sucheStarten, fehlerKopieren, fehlerLeeren, updateInstallieren, updateErlaubnisOeffnen, alarmRechtOeffnen, updateJetzt};
const WECHSEL = {abmeldeFrageSchalten, smtpVorlageWahl, kuerzelSchalten, uhrMeldungSchalten, mitternachtKappHinweis, alarmRechtZeigen, neuSchalten, uebersichtZeigen, modulSchalten, profilSchalten, profilImport, familientageSchalten, hoModusWahl, dienstEigenWahl, syncAuto, syncEinlesen, syncFreigabe, syncOberflaeche, dateiNameZeigen, handyAuto, handyBehalten, handyRhythmus, exportMonatWaehlen, exportJahrWaehlen, planKalenderLink, teilenSchalten, nachweisMonatWaehlen, nachweisZeitenSchalten, nachweisUnterschrift, zeitKalenderDatum, monatDatum};
document.addEventListener("click", ev => {
  const e = ev.target.closest && ev.target.closest("[data-klick]");
  if (!e || e.disabled || beschaeftigt(e)) return;
  const f = AKTIONEN[e.dataset.klick];
  if (f) { const r = f(...(e.dataset.arg ? JSON.parse(e.dataset.arg) : [])); if (e.tagName === "BUTTON" && !OHNE_SPERRE.includes(e.dataset.klick)) sperren(e, r); }
});
function schalterZeileTippen(ev) {
  const s = ev.target.closest?.(".zeile:not(.nur-schalter)")?.querySelector(":scope > input[type=checkbox]");
  if (s && !s.disabled && !ev.target.closest("a, button, input, select, textarea, label, summary")) s.click();
}
document.addEventListener("click", schalterZeileTippen);
const ZIEHEN = {uebersichtZiehen};
document.addEventListener("pointerdown", ev => {
  const e = ev.button === 0 && ev.target.closest?.("[data-ziehen]"), f = e && ZIEHEN[e.dataset.ziehen];
  if (f) f(ev, e);
});
document.addEventListener("change", ev => {
  const e = ev.target, f = e.dataset && WECHSEL[e.dataset.wechsel];
  if (f) f(e.type === "checkbox" ? e.checked : e.value, e);
});
