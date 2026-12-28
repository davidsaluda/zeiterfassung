"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
const ARTEN = {"": "–", urlaub: "Erholungsurlaub", angespart: "Angesparter Urlaub", gleittag: "Gleittag", krank: "Krank",
  krank_attest: "Krank mit Attest", krank_dienst: "Krank im Dienst", elternzeit: "Elternzeit", familientag: "Familientag", freizeit: "Freizeitausgleich",
  sonderurlaub_tag: "Sonderurlaub", kind_krank: "Kind krank", dienstbefreiung_tag: "Dienstbefreiung"};
const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
const $ = s => document.querySelector(s);
// Maskiert & < > " ' als HTML-Zeichen. Jeder Text aus Daten, Eingaben oder vom Server geht hier durch, bevor er in innerHTML landet:
// So kann kein fremdes HTML oder Skript in die Seite gelangen (Schutz gegen XSS).
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
// Dateiname (Rückfrage Wiederherstellen, Papierkorb der Personen): Bindestriche zwischen Ziffern geschützt (U+2011), sonst brach ein Datum im Namen
// bei großer Schrift in „2026-11- | 18“ um
const dateiNameAmStueck = name => String(name).replace(/(\d)-(?=\d)/g, "$1\u2011");
// Bedienung ohne Inline-Handler (die Seite erlaubt keine eingebetteten Skripte): kl("name", …) schreibt die Aktion als Daten an das Element,
// die zentrale Behandlung am Ende der Datei ruft die gleichnamige Funktion aus AKTIONEN auf.
const kl = (name, ...args) => `data-klick="${name}"` + (args.length ? ` data-arg="${esc(JSON.stringify(args))}"` : "");
// Wanduhr des Rechenkerns (Entscheidung des Entwicklers 27.12.2026): Der Dienst nennt in jeder Antwort der Stempeluhr den Versatz seiner Wanduhr zur Weltzeit
// (versatz_min, mit der nächsten Zeitumstellung versatz_wechsel [ms, Minuten]; bei einer Uhr aus einer anderen Zone die Zone ihrer Buchung). Die Seite zeigt und
// sendet diese Uhrzeit statt der des Browsers, sonst buchte ein Browser in anderer Zone verschoben. Ohne Angabe oder bei gleichem Versatz ändert sich nichts.
let ZEIT_VERSATZ = null;
// Merkt den Versatz (und die nächste Umstellung) aus einer Antwort der Stempeluhr; Antworten ohne Versatz ändern nichts.
function versatzMerken(antwort) {
  if (Number.isFinite(antwort?.versatz_min)) ZEIT_VERSATZ = {min: antwort.versatz_min, wechsel: antwort.versatz_wechsel || null};
}
// Versatz der Wanduhr des Rechenkerns zur Weltzeit in Minuten zum Zeitpunkt jetzt (null, solange der Dienst ihn nicht genannt hat).
function wanduhrVersatz(jetzt = new Date()) {
  const v = ZEIT_VERSATZ;
  return !v ? null : v.wechsel && jetzt.getTime() >= v.wechsel[0] ? v.wechsel[1] : v.min;
}
// Date, dessen lokale Werte (getHours, getDate …) die Wanduhr des Rechenkerns zum Zeitpunkt jetzt zeigen. Shortcut: Liegt eine Umstellung des Browsers
// zwischen jetzt und der verschobenen Zeit, weicht die Anzeige um diese Stunde ab; nur bei einer Reise, nur für Minuten rund um die Umstellung.
function wanduhr(jetzt = new Date()) {
  const dienst = wanduhrVersatz(jetzt);
  const abstand = dienst === null ? 0 : dienst + jetzt.getTimezoneOffset();   // Minuten, um die die Wanduhr des Dienstes vor der des Browsers liegt
  return abstand ? new Date(jetzt.getTime() + abstand * 60000) : jetzt;
}
// Weicht die Wanduhr des Rechenkerns von der Zone des Browsers (und damit des Geräts) ab? Dann: ihr Versatz in Minuten, sonst null.
function wanduhrAbweichung() {
  const v = wanduhrVersatz();
  return v === null || v === -new Date().getTimezoneOffset() ? null : v;
}
// Zeitpunkt (ms seit 1970) einer Wanduhr-Zeit des Rechenkerns wie „2026-12-07T17:30:00“: in der Zone des Rechenkerns, nicht der des Browsers; NaN, wenn unlesbar.
function wandZeitpunkt(text) {
  const v = wanduhrAbweichung();
  return v === null ? Date.parse(text) : Date.parse(`${text}${v < 0 ? "-" : "+"}${pad(Math.floor(Math.abs(v) / MINUTEN_JE_STUNDE))}:${pad(Math.abs(v) % MINUTEN_JE_STUNDE)}`);
}
const heute = wanduhr();
// Stellt heute auf den Kalendertag von jetzt (App über Mitternacht offen, F24); true nur beim Wechsel des Tages.
function heuteNachziehen(jetzt = wanduhr()) {
  if (jetzt.toDateString() === heute.toDateString()) return false;
  heute.setTime(jetzt.getTime());
  return true;
}
let KONFIG = {ho_grenze: 80, gleittage_max: 20, familientage_max: 10, fasching_std: 4, bundesland: "BY", heiligabend_frei: true, silvester_frei: true, wochenstunden: 40, arbeitstage: "Mo,Di,Mi,Do,Fr", pausen: [[360, 30]], urlaub_tage: 30, zutun_sicherung_tage: 60, sicherung_rot_tage: 180, zutun_saldo_grenze: 40, zutun_saldo_minus: 40, kind_krank_dienst: "gesetzlich", dienstverhaeltnis: "angestellt", zusatzurlaub_art: "keiner", zusatzurlaub_tage: 0, elternzeit_kuerzen: false, zeitformat: "hhmm"};
let jahr = heute.getFullYear(), monat = heute.getMonth() + 1;
// Liegt die Seite in einem Unterordner (die Web-App ohne Server unter …/mobil/ auf dem eigenen Server), teilt sie sich den Speicher mit der
// Seite darüber. Deshalb bekommt sie eigene Namen: EIGEN vor jedem Speicher-Schlüssel.
const ORT = location.pathname.replace(/[^/]*$/, ""), EIGEN = ORT === "/" ? "" : ORT;
// Die eigenständige Web-App (nur ihre Startseite trägt data-skripte, web_bauen.startseite) setzt keine Cookies: Der Browser schickte sie bei
// jedem Abruf an den Anbieter der Seite (GitHub Pages). Sie merkt sich die Einstellungen für den Rechenkern im Speicher (einstellungKeks).
const OHNE_COOKIE = !!document.body?.dataset.skripte;
const KEKS_SPEICHER = "keks_";                // Vorsilbe dieser Einstellungen im Speicher der Web-App; start.js liest dieselbe
const KEKS_DAUER_S = 31536000;                // ein Jahr
const speicher = {
  l(k, v) { try { return localStorage.getItem(EIGEN + k) ?? v; } catch (e) { return v; } },
  s(k, v) { try { localStorage.setItem(EIGEN + k, v); } catch (e) {} }
};
// ---- Fehlerprotokoll (Einstellungen › Über die App): die letzten FEHLER_MAX unerwarteten Fehler, nur im Speicher dieses Geräts, nie gesendet.
// Persönliches fällt vor dem Speichern weg (FEHLER_FILTER): Zeiten, Daten, Pfade, Adressen, Mails, Schlüssel und zitierte Texte (JSON-Fehler zitieren Daten).
// Namen ohne Anführungszeichen erkennt kein Muster; darum verspricht der Hinweis (FEHLER_HINWEIS) sie nicht.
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
// Fehlertext ohne persönliche Daten, eine Zeile, höchstens FEHLER_TEXT_MAX Zeichen.
const fehlerBereinigen = t => FEHLER_FILTER.reduce((s, [muster, ersatz]) => s.replace(muster, ersatz), String(t ?? "")).replace(/\s+/g, " ").trim().slice(0, FEHLER_TEXT_MAX);
// Seite der Adresse (#/tag/<Datum>, #/suche/<Text>): nur das erste Stück und nur, wenn es ein Seitenname ist.
const fehlerSeite = h => { const s = String(h ?? "").replace(/^#\/?/, "").split("/")[0] || "start"; return /^[a-z]{1,20}$/.test(s) ? s : ""; };
// Die gemerkten Fehler, neueste zuerst ([] bei leerem oder kaputtem Speicher; Nicht-Objekte fallen weg).
function fehlerListe() {
  try { const l = JSON.parse(speicher.l(FEHLER_SPEICHER, "[]")); return Array.isArray(l) ? l.filter(e => e && typeof e === "object" && !Array.isArray(e)) : []; } catch (e) { return []; }
}
// Merkt einen Fehler mit Zeit, Seite, bereinigtem Text, Version und Fassung; behält die neuesten FEHLER_MAX. Gleicht er dem neuesten (Text und Seite),
// ersetzt er ihn nur: Ein Fehler im Takt (laufende Uhr, Synchronisieren) verdrängte sonst alle anderen.
function fehlerMerken(text) {
  try {
    const eintrag = {zeit: new Date().toISOString(), seite: fehlerSeite(location.hash), text: fehlerBereinigen(text), version: APP_VERSION || GELADEN, fassung: PLATTFORM};
    const alt = fehlerListe(), gleich = alt[0]?.text === eintrag.text && alt[0]?.seite === eintrag.seite;
    speicher.s(FEHLER_SPEICHER, JSON.stringify([eintrag, ...alt.slice(gleich ? 1 : 0)].slice(0, FEHLER_MAX)));
  } catch (e) {}                                                     // das Protokoll selbst darf nie einen weiteren Fehler auslösen
}
window.addEventListener("error", e => fehlerMerken(e.message || FEHLER_SKRIPT));
// Abgelehnte Zusagen ohne Status: Skriptfehler. Mit Status kommen sie vom Dienst (Eingabefehler, 5xx merkt schon api()), ohne Netz ist es kein Fehler der App.
window.addEventListener("unhandledrejection", e => { if (!e.reason?.status && !e.reason?.ohneNetz) fehlerMerken(e.reason?.message || FEHLER_SKRIPT); });

const KEINE_VERBINDUNG = "Keine Verbindung zur App. Deine Eingabe ist nicht gespeichert. Bitte die Verbindung prüfen und es noch einmal versuchen.";
const ANTWORT_UNLESBAR = "Die Antwort der App war unvollständig. Ob deine Eingabe gespeichert wurde, ist unklar. Bitte die Seite neu laden und nachsehen.";   // Schreibzugriff: nie ein stiller Erfolg ohne Beleg
const KEINE_VERBINDUNG_LADEN = "Keine Verbindung zur App. Die Seite lässt sich gerade nicht laden. Bitte die Verbindung prüfen und es noch einmal versuchen.";   // Lesen: es ging keine Eingabe verloren
// Version der geladenen Oberfläche (aus der Adresse des ersten Skripts mit ?v=…, alle tragen dieselbe). Meldet der Dienst eine andere, läuft im Tab noch die alte Oberfläche.
const GELADEN = ((document.querySelector('script[src*="?v="]') || {}).src || "").split("v=")[1] || "";
let SCHREIBEN_OFFEN = 0;                                                // Schreibzugriffe, deren Antwort noch aussteht
let NEUE_VERSION = false, PLATTFORM = "server", FERN = false, KONFLIKTE = 0, OHNE_NETZ = false;
const MIT_SYNC = ["desktop", "android", "browser", "server"];  // die eigenständige Web-App („browser“) hat keinen Cloud-Ordner: Dort tauscht die Person die Sync-Dateien selbst aus
// Kopf jeder 401 des Anmeldedienstes und sein Wert ohne Sitzung
const KOPF_DIENST = "X-Zeiterfassung-Anmeldedienst", DIENST_ANMELDUNG = "anmeldung";
const RUECKGAENGIG_ENDE = "/rueckgaengig/ende";                      // läuft von selbst, wenn der Rückgängig-Hinweis abläuft: speichert keine Eingabe
const VORSCHAU_ENDE = "/vorschau";                                    // POST …/vorschau rechnet nur (Regeln, Planung, Krank): speichert keine Eingabe
// Eine Eingabe ist gespeichert: Merker „geaendert“ weg (anlauf.js), damit der nächste Sync wieder neu zeichnet statt „Neuer Stand“ zu melden.
function eingabeGespeichert() {
  delete $("#inhalt").dataset.geaendert;
}
// Einziger Weg zu den Daten: JSON-Anfrage an „api/…“ mit dem JSON-Kopf, den der Server für Schreibzugriffe verlangt. Bei Fehlern wird ein Error mit der
// deutschen Meldung geworfen (ohne Verbindung mit ohneNetz). Sie merkt eine neue App-Version (Kopf X-Version) und stößt nach jeder Änderung den Sync an.
async function api(methode, pfad, body) {
  let r;
  const schreibt = methode !== "GET";
  const speichert = schreibt && !pfad.startsWith("/abgleich") && pfad !== RUECKGAENGIG_ENDE && !pfad.endsWith(VORSCHAU_ENDE);   // Sync, Ende von Rückgängig und Vorschau speichern keine Eingabe
  // Vorschau beim Start: nie senden, das Dienst-Skript reihte es bis zum Rechenkern ein. globalThis: api() läuft in Prüfungen auch ohne Seite.
  if (schreibt && globalThis.document?.body?.dataset.vorschau !== undefined) throw new Error(VORSCHAU_SPERRE);
  if (schreibt) SCHREIBEN_OFFEN++;                                   // „Neu laden“ wartet darauf (neuLaden)
  const eigeneVorher = speichert ? EIGENE_AENDERUNG_BIS : 0;        // bei Ablehnung zurück: ein eben gespeicherter eigener Stand bleibt eigen (kein Band „Neuer Stand“)
  // Abgelehnt oder ohne Verbindung: Stand unverändert. Nur zurücksetzen, solange kein anderer Schreibzugriff inzwischen seine Frist gesetzt hat.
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
// Merkt eine Einstellung, die der Rechenkern bei jeder Anfrage liest (ho_demo, ho_akzent_hex); leerer Wert schaltet sie aus.
// Server, Desktop, Android: als Cookie an den eigenen Rechner. Web-App: im Speicher, start.js reicht sie dem Rechenkern als Cookie-Text.
function einstellungKeks(name, wert) {
  if (OHNE_COOKIE) return speicher.s(KEKS_SPEICHER + name, wert);
  document.cookie = name + "=" + wert + "; path=" + ORT + "; SameSite=Lax; max-age=" + (wert ? KEKS_DAUER_S : 0) + COOKIE_SICHER;
}
// Sichtbarer Name der Seite start (Auftrag 14.12.2026, vorher „Übersicht“): sagt, dass die Werte mit der Uhr mitlaufen; intern bleibt start.
const NAME_START = "Live-Stand";
const NOTIZ_MAX = 300;                                              // Zeichen einer Anmerkung, wie regeln.NOTIZ_MAX (der Dienst schneidet den Rest ab)
const NAMEN = {start: NAME_START, tag: "Tag", monat: "Monat", woche: "Woche", horest: "HO-Spielraum", jahr: "Jahresübersicht", urlaub: "Urlaub & Gleittage", krank: "Krankmeldungen", steuer: "Homeoffice-Übersicht", export: "Export & Auswertung", sicherung: "Sicherung", sync: "Synchronisieren", einstellungen: "Einstellungen", hilfe: "Hilfe"};
const HANDY_NAV = ["start", "zeit", "+", "homeoffice", "abwesenheit"];   // Bereiche der Tableiste (Entscheidung 19.11.2026); die übrigen stehen hinter „Menü“
// ---- Export-Blatt: Monat, Homeoffice-Übersicht, Kalender und alle Tage (PDF, Excel, CSV, Kalender; Word beim Monatsnachweis)
// Teilen: Auf iPhone, iPad, Android und in aktuellen Desktop-Browsern öffnet die Web-Share-API das Teilen-Menü des Geräts.
// Ist "Teilen" an (oder gibt es keinen Download), wird die Datei geladen und geteilt statt gespeichert; sonst normaler Download.
const TEILEN_MIME = {pdf: "application/pdf", docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", csv: "text/csv", json: "application/json", ics: "text/calendar", db: "application/octet-stream",
  zsich: "application/octet-stream"};
// „In Kalender übernehmen“: dieselbe .ics zum Anzeigen. Der Link läuft am Teilen-Menü vorbei (endet nicht auf .ics), das Gerät bietet sie seinem Kalender an.
const ANSEHEN = "?ansehen=1";
// Prüft, ob der Browser Dateien über das Teilen-Menü des Geräts weitergeben kann (Web-Share).
function teilenMoeglich() {
  try { return !!(navigator.share && navigator.canShare && navigator.canShare({files: [new File(["x"], "x.txt", {type: "text/plain"})]})); } catch (e) { return false; }
}
// Erkennt iPhone, iPad und Android (ein iPad meldet sich als Macintosh mit Touch).
const amHandy = () => /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
// Den Browser nennt die Meldung nur mit Server: Dort liegen die Daten nach der Anmeldung auch im Browser vor.
// Die Web-App ohne Server (PLATTFORM "browser") hat vom Home-Bildschirm einen eigenen Speicher, im Browser fehlten die Daten.
const MELDUNG_APP_OHNE_TEILEN = "Dieses Gerät kann aus dieser Ansicht keine Dateien weitergeben. Speichern geht hier deshalb nicht.";
const MELDUNG_IM_BROWSER = " Öffne die Zeiterfassung dazu im Browser.";
// Am Handy als App vom Home-Bildschirm gestartet (ohne Browserleiste): eine geöffnete Datei hätte dort kein „Zurück“, deshalb gilt immer das Teilen-Menü.
// Am Rechner (Desktop-App im Edge-Fenster, installierte Web-App) gibt es Downloads, dort bleibt der Schalter frei.
function alsApp() { try { return amHandy() && (navigator.standalone === true || window.matchMedia("(display-mode: standalone)").matches); } catch (e) { return false; } }
// Ob statt eines Downloads geteilt wird: immer in der App vom Home-Bildschirm, sonst nach dem Schalter „Teilen“.
function teilenAn() { try { return alsApp() || localStorage.getItem(EIGEN + "ho_teilen") === "1"; } catch (e) { return false; } }
// Lädt die Datei von der Adresse und gibt sie an das Teilen-Menü des Geräts weiter.
async function dateiTeilen(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).fehler || "Fehler " + r.status);
  const ext = url.split("?")[0].split(".").pop().toLowerCase();
  const m = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "");
  const name = m ? m[1] : "Zeiterfassung." + ext;
  const datei = new File([await r.blob()], name, {type: TEILEN_MIME[ext] || r.headers.get("Content-Type") || "application/octet-stream"});
  await navigator.share({files: [datei]});                       // ohne Titel: iOS legt ihn bei „In Dateien sichern“ sonst als zweite Datei (.txt) neben die PDF
}
// PDF nie im selben Fenster öffnen: am Rechner „Speichern unter“ mit Zielordner (wo der Browser das kann, sonst normaler Download),
// am Handy das Teilen-Menü des Geräts („In Dateien sichern“, wie bei einem Anhang).
function pdfName(url) {                                              // derselbe Name, den der Server beim Herunterladen vorschlägt
  const n = url.split("?")[0].match(/monatsnachweis\/(\d{4})\/(\d{1,2})(\/mit-zeiten)?\.pdf$/);
  if (n) return `Zeiterfassung-Monatsnachweis-${n[1]}-${n[2].padStart(2, "0")}${n[3] ? "-mit-Zeiten" : ""}.pdf`;
  const m = url.match(/monat\/(\d{4})\/(\d{1,2})\.pdf$/), s = url.match(/steuer\/(\d{4})\.pdf$/), j = url.match(/jahr\/(\d{4})\.pdf$/);
  if (j) return `Zeiterfassung-Jahresrueckblick-${j[1]}.pdf`;
  return m ? `Zeiterfassung-${m[1]}-${m[2].padStart(2, "0")}.pdf` : s ? `Zeiterfassung-Homeoffice-Uebersicht-${s[1]}.pdf` : "Zeiterfassung.pdf";
}
// Speichert eine PDF: am Handy über das Teilen-Menü, am Rechner mit „Speichern unter“ (wo der Browser das kann), sonst als normaler Download.
async function pdfSpeichern(url) {
  if (amHandy() && teilenMoeglich()) return dateiTeilen(url);          // am Handy: Teilen-Menü; am Rechner (auch im Handy-Design): „Speichern unter“
  // Android-Hülle: der Download geht an ihren Speichern-Dialog (CREATE_DOCUMENT mit dem Namen des Servers); showSaveFilePicker überschrieb dort
  // eine im Öffnen-Dialog gewählte Datei (Abnahme 16.12.2026)
  if (!window.showSaveFilePicker || PLATTFORM === "android") { location.href = url; return; }   // Download: der Server liefert die Datei als Anhang
  const r = await fetch(url);                                           // erst laden: nach einem Fehler entsteht keine leere Datei
  if (!r.ok) { const e = new Error((await r.json().catch(() => ({}))).fehler || "Fehler " + r.status); e.name = "LadeFehler"; throw e; }
  const inhalt = await r.blob();
  const ziel = await window.showSaveFilePicker({suggestedName: pdfName(url), types: [{description: "PDF", accept: {"application/pdf": [".pdf"]}}]});
  const s = await ziel.createWritable();
  await s.write(inhalt);
  await s.close();
}
// Läuft gerade ein PDF-Speichern? Ein zweiter Klick bei offenem Speichern-Dialog scheiterte sonst („Dialog schon offen“) und lud im Rückfall die Datei ein zweites Mal.
let pdfLaeuft = false;
// Klick auf einen PDF-Knopf (anlauf.js): pdfSpeichern, Ladefehler und in der App jeder Fehler als Meldung, sonst ein Fehler des Dialogs als normaler Download;
// Abbrechen tut nichts. Während eines Speicherns bleibt jeder weitere PDF-Klick ohne Wirkung.
async function pdfKlick(url) {
  if (pdfLaeuft) return;
  pdfLaeuft = true;
  try { await pdfSpeichern(url); }
  catch (e) { if (e.name === "LadeFehler" || (alsApp() && e.name !== "AbortError")) toastFehler(e.message); else if (e.name !== "AbortError") location.href = url; }
  finally { pdfLaeuft = false; }
}
let exportWahl = null;                             // Auswahl auf der Export-Seite, unabhängig von der Jahresauswahl oben
// Liest eine Datei und liefert ihren Inhalt als Base64 (für das Hochladen als JSON).
function dateiBase64(datei) {
  return new Promise((ok, fehler) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1] || ""); r.onerror = () => fehler(new Error("Datei nicht lesbar")); r.readAsDataURL(datei); });
}
// Merkt den Zeitpunkt der Sicherung von Hand (Download oder Teilen).
function handGesichert() { speicher.s("ho_gesichert", new Date().toISOString()); sichInfo(); }
// Was die App zu `server_anmeldung.fehler` zeigt (Server hinter dem Anmeldedienst).
const SERVER_ANMELDUNG_FEHLER = {
  anmeldung: "Der Server verlangt eine Anmeldung: Benutzername oder E-Mail und Passwort eintragen und „Adresse speichern“ wählen.",
  "geraet-ungueltig": "Dieses Gerät ist beim Server abgemeldet (Passwort geändert oder unter „Angemeldete Geräte“ abgemeldet). Bitte mit Benutzername oder E-Mail und Passwort neu anmelden.",
  gesperrt: "Zu viele Anmeldeversuche. Bitte später noch einmal versuchen.",
  zertifikat: "Dem Zertifikat des Servers vertraut dieses Gerät nicht. Adresse prüfen oder das Zertifikat auf diesem Gerät einrichten.",
};
// Web-App im Browser: Dort läuft nichts im Hintergrund, deshalb stößt die Seite den Sync mit GitHub an (beim Öffnen, alle 10 Minuten, beim Zurückkommen).
// 10 Minuten (Entscheidung des Entwicklers 20.12.2026, wie sync.AUTOMATIK_ABSTAND): eigene Änderungen gehen ohnehin nach 5 Sekunden hinaus, beim Zurückkehren in die App wird sofort synchronisiert (höchstens einmal je Minute, nicht ohne Netz).
const SYNC_TAKT = 600000;
const SYNC_BALD_MS = 5000;                                           // so lange nach der letzten Änderung warten
const SEITE_TAKT = 90000;                                            // sichtbare Seite: Datenstand (Server, Desktop, Android) bzw. Liste der Ablage (Web-App) prüfen
const ZURUECK_ABSTAND_MS = 60000;                                    // beim Zurückkehren höchstens einmal je Minute synchronisieren
// Wolke gelb („wartet“, Entscheidung des Entwicklers 20.12.2026): der letzte erfolgreiche Sync ist länger her als ein Takt plus Toleranz. Die halbe
// Takt-Länge deckt Durchgang der Automatik (1 min) und Laufzeit (höchstens 90 s, sync.SYNC_GESAMT) ab; im Normalbetrieb bleibt sie grün.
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
// Signal für fetch, das nach NETZ_WARTEN_MS abbricht; ältere Browser ohne AbortSignal.timeout warten wie bisher.
const netzFrist = () => AbortSignal.timeout?.(NETZ_WARTEN_MS);
// Das Gerät meldet keine Verbindung: Automatische Abrufe ins Netz unterbleiben (sie hingen sonst bis zum Zeitlimit).
const ohneNetz = () => navigator.onLine === false;
let plattformGemeldet;
const PLATTFORM_DA = new Promise(ok => { plattformGemeldet = ok; });   // erfüllt anlauf.js, sobald api/version geantwortet hat (oder gescheitert ist)
let ersteSeiteGezeichnet;
const ERSTE_SEITE = new Promise(ok => { ersteSeiteGezeichnet = ok; });   // erfüllt anlauf.js nach dem ersten zeigen()
// Startet aufgabe erst NACH_ZEICHNEN_MS nach dem ersten Zeichnen der Seite: Der Live-Stand steht, bevor Sync oder Update-Prüfung Netz und Rechenkern belegen.
const nachErsterSeite = aufgabe => ERSTE_SEITE.then(() => setTimeout(aufgabe, NACH_ZEICHNEN_MS));
// Glas vorwärmen (Tempo B, Entscheidung des Entwicklers 15.12.2026): Chrome übersetzt eine Unschärfe-Pipeline der GPU erst, wenn eine kleine Glas-Fläche
// zum ersten Mal gezeichnet wird (rund 100 ms, sonst beim ersten Besuch einer Jahresseite). Eine unsichtbare 1-px-Fläche kurz nach der ersten Seite
// legt das in den Start; zwei Bilder später ist sie wieder weg. Nichts für Screenreader, keine Wirkung aufs Layout (fest positioniert).
function glasVorwaermen() {
  const flaeche = document.createElement("div");
  flaeche.className = "glas-vorwaermen";
  flaeche.setAttribute("aria-hidden", "true");
  document.body.append(flaeche);
  requestAnimationFrame(() => requestAnimationFrame(() => flaeche.remove()));
}
// Web-App und Server-Oberfläche: Führt aufgabe beim Zurückkehren in die App aus, höchstens einmal je ZURUECK_ABSTAND_MS (auch seit dem Start) und nie ohne Netz.
function zurueckGedrosselt(aufgabe) {
  let zuletzt = Date.now();
  beimSichtwechsel(() => {
    if (document.hidden || ohneNetz() || Date.now() - zuletzt < ZURUECK_ABSTAND_MS) return;
    zuletzt = Date.now();
    aufgabe();
  });
}
// Aufgaben beim Wechsel der Sichtbarkeit der App, in der Reihenfolge der Anmeldung (wie vorher je ein eigener Zuhörer).
const SICHT_AUFGABEN = [];
// Meldet aufgabe(ereignis) für visibilitychange an; jede Aufgabe prüft document.hidden selbst. Ein Zuhörer für alle, angelegt bei der ersten Anmeldung.
// Ein Fehler einer Aufgabe hält die folgenden nicht auf und erscheint trotzdem in der Konsole (wie bei getrennten Zuhörern).
function beimSichtwechsel(aufgabe) {
  if (!SICHT_AUFGABEN.length) document.addEventListener("visibilitychange", ev => SICHT_AUFGABEN.forEach(f => { try { f(ev); } catch (e) { setTimeout(() => { throw e; }); } }));
  SICHT_AUFGABEN.push(aufgabe);
}
let STAND = null;
// Bis wann ein neuer Stand von einem eigenen Schreibzugriff kommt, den die Seite schon zeigt (Infinity, solange er läuft): kein zweites Neuzeichnen, kein
// „Neuer Stand“ (Sofort-Sync meldet ihn nach höchstens WARTEN_ABSTAND_MS). Befristet, damit ein Speichern ohne neuen Stand keine spätere fremde Änderung verschluckt.
// shortcut: landet im selben Augenblick eine Änderung eines anderen Geräts, zeigt die Seite sie erst beim nächsten neuen Stand; reicht das nicht, nennt der Dienst den Stand nach dem Schreiben.
let EIGENE_AENDERUNG_BIS = 0;
const EIGENE_GILT_MS = 10000;                                         // nach der Antwort: über WARTEN_ABSTAND_MS und der Laufzeit von seiteNeuPruefen
const NEUER_STAND_BAND = `<div class="demo-band neuer-stand" role="status"><span><b>Neuer Stand</b><span class="band-lang"> · Erst speichern, was noch offen ist, dann neu laden</span></span><button ${kl("zeigen")}>Neu laden</button></div>`;
// Ist gerade etwas in Arbeit: offenes Blatt, Fokus in einem Feld oder eine ungespeicherte Eingabe auf der Seite (Merker „geaendert“, anlauf.js)?
function eingabeOffen() {
  return blattOffen() || /INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName || "") || !!$("#inhalt").dataset.geaendert;
}
// Weicht dieses Feld vom geladenen Stand ab? Maßstab ist das HTML beim Zeichnen (defaultValue …), bei der Notiz des Tages der gespeicherte Text.
// shortcut: ein Feld, das ein Skript nach dem Zeichnen setzt, gilt als geändert, sobald irgendeine Eingabe den Merker setzt; bei Bedarf data-gespeichert setzen.
function feldAbweichend(f) {
  if (f.matches(OHNE_MERKER) || f.type === "hidden") return false;
  if (f.type === "checkbox" || f.type === "radio") return f.checked !== f.defaultChecked;
  if (f.tagName === "SELECT") return [...f.options].some(o => o.selected !== o.defaultSelected);
  return f.value !== (f.dataset.gespeichert ?? f.defaultValue);
}
// Steht auf der Seite eine ungespeicherte Eingabe, die wirklich vom geladenen Stand abweicht (Merker „geaendert“ und ein Feld mit anderem Wert)?
// Davor fragt der Seitenwechsel; ein zurückgetippter Wert, Suchfelder und Schalter, die sofort speichern, fragen nie.
function eingabeAbweichend() {
  const inhalt = $("#inhalt");
  return !!inhalt.dataset.geaendert && [...inhalt.querySelectorAll("input, select, textarea")].some(feldAbweichend);
}
// Neuer Stand bei offener Eingabe: statt Neuzeichnen der Hinweis „Neuer Stand“, aber nur bei ungespeicherter Eingabe oder anstelle eines überholten
// Bands „Keine Verbindung“; bloßer Fokus (etwa auf einem Schalter, der schon gespeichert hat) bekommt keins, sonst springt die Seite unter dem Finger.
function neuerStandHinweis() {
  const imBlatt = blattOffen() && blattStandHinweis();
  const alt = $("#inhalt .ohne-netz"); alt?.remove();
  if ((imBlatt || alt || $("#inhalt").dataset.geaendert) && !$("#inhalt .neuer-stand")) $("#inhalt").insertAdjacentHTML("afterbegin", NEUER_STAND_BAND);
}
// Offenes Blatt: Das Band der Seite läge hinter dem Blatt. Darum ein Satz im Statusbereich unter dem Kopf; die Eingabe bleibt. „Neu laden“ gibt es erst
// im Band dahinter (neuerStandHinweis setzt es auch dann), sichtbar nach dem Schließen. Nur Blätter mit Speichern haben den Bereich (blattVorlage);
// Rückgabe: true, wenn der Satz im Blatt steht. Sonst (Menü, Hilfe, Stempel, Rückfrage) gilt das Band der Seite allein.
function blattStandHinweis() {
  const bereich = $("#blatt-inh .blatt-stand");
  if (blattZuRueck) blattStandGemeldet = true;                          // Rückfrage über einem Blatt: der Satz steht dort, sobald es zurückkommt (frage in blatt.js)
  if (!bereich) return false;
  if (!blattStandGemeldet || !bereich.textContent) bereich.innerHTML = BLATT_STAND_TEXT;   // nicht erneut setzen: Screenreader sagen den Bereich sonst bei jedem Sync wieder an
  blattStandGemeldet = true;
  return true;
}
// Holt die Regeln von heute neu nach KONFIG; ohne Verbindung bleiben die zuletzt geladenen. Das Promise scheitert nie.
const regelnHolen = () => api("GET", "/konfig").then(k => { KONFIG = k.werte; }).catch(() => {});
// Nach einer Übernahme im Hintergrund die offene Seite neu zeichnen, aber nie über eine Eingabe hinweg (dann nur der Hinweis „Neuer Stand“ und ein offenes Planen-Blatt mit neuer Vorschau) und nie im Export.
// Rückgabe: true, wenn neu gezeichnet wird. Die Regeln holt sie immer: Ein per Sync abgeschaltetes Modul (etwa „Gehen vergessen?“ mit dem Alarm der
// Android-Hülle) gilt sonst erst beim nächsten Seitenwechsel; ohne Neuzeichnen zieht navAnpassen es nach, ohne die Seite anzufassen.
function neuZeichnen() {
  seitenCacheLeeren();
  const regeln = regelnHolen();
  if (["export", "sicherung", "sync"].includes(seitenName())) { regeln.finally(() => navAnpassen()); return; }
  if (eingabeOffen()) { const plan = planBlattNachziehen(); plan ? plan.then(neuerStandHinweis) : neuerStandHinweis(); regeln.finally(() => navAnpassen()); return; }   // ein offenes Planen-Blatt rechnet seine Vorschau mit dem neuen Stand
  regeln.finally(() => zeigen(false, true)); return true;
}
// Nach einem Sync, der etwas übernommen hat: die Stempeluhr neu holen (sie wandert seit Sync-Format 13 mit), dann die Seite; Rückgabe wie neuZeichnen.
const uebernommenZeigen = () => { if (modulAn("stempel")) stempelAuffrischen(); return neuZeichnen(); };
// Symbolleiste: Sync-Status (nur wenn ein Sync eingerichtet ist). Grün = synchronisiert, Rot = Fehler, Passwort nötig oder Konflikt.
// Tippen synchronisiert; bei Rot geht es zur Seite „Synchronisieren“.
let AB_ROT = false;
// Der Server hat den Sync von selbst abgeschaltet (dieses Gerät ist allein übrig) oder der Stand hier ist veraltet: Regeln neu holen
async function syncModulPruefen(s) {
  if (!s || s.modul_aus === undefined || s.modul_aus === !modulAn("abgleich")) return;
  try { KONFIG = (await api("GET", "/konfig")).werte; } catch (e) { return; }
  seitenCacheLeeren(); navAnpassen();
  if (s.allein) toast("Synchronisieren abgeschaltet: Kein anderes Gerät synchronisiert mehr.");
  if (!navWeg(seitenName()) && seitenName() === "einstellungen") zeigen();
}
// Merkt aus einem Stand des Synchronisierens, ob es eingerichtet ist; dann verschwindet das Band zur Sicherung sofort. Ohne das Feld bleibt alles, wie es ist.
function sicherungSyncMerken(s) {
  if (typeof s?.sync_eingerichtet !== "boolean") return;
  SYNC_EINGERICHTET = s.sync_eingerichtet;
  if (SYNC_EINGERICHTET) $("#sichern-band")?.remove();
}
// Ob auf diesem Gerät irgendein Sync eingerichtet ist: Cloud-Ordner, eigener Server (auch per Code gekoppelt), dieses Gerät als Speicherort oder GitHub.
function syncEingerichtet(s) {
  return !!(s.ziel?.eingerichtet || s.server || s.freigabe || s.github);
}
let SICHTBAR_SEIT = Date.now();                                      // seit wann die App sichtbar ist (Öffnen oder Zurückkehren), für WOLKE_RUHE_MS
beimSichtwechsel(() => { if (!document.hidden) SICHTBAR_SEIT = Date.now(); });
let WOLKE = null;                                                     // [Stand, läuft] der zuletzt gezeichneten Wolke, für den Minutentakt syncWolkeLaufend
// Ob die Wolke gelb „wartet“: Automatik an, letzter Lauf l erfolgreich und länger als SYNC_WARTET_MS her, die App seit WOLKE_RUHE_MS sichtbar.
// Kein Lauf, Fehlschlag (rot), kaputte Zeit oder eine nachgehende Uhr des Geräts (Zeit in der Zukunft) ergeben nie Gelb. Zeiten in ms.
function syncWartet(l, auto, jetzt, sichtbarSeit) {
  if (!auto || !l?.ok || jetzt - sichtbarSeit < WOLKE_RUHE_MS) return false;
  return jetzt - new Date(l.zeit) > SYNC_WARTET_MS;                  // NaN (kaputte Zeit) ist nie größer
}
// Ist die Sync-Automatik an? Im Browser steht sie nur lokal, sonst im Stand s des Dienstes.
const syncAutoAn = s => PLATTFORM === "browser" ? autoLokal() : !!s.auto;
// Zeichnet das Sync-Symbol (Wolke) in der Symbolleiste: Grün = synchronisiert, Gelb = wartet auf den nächsten Sync, Rot = Fehler, Anmeldung oder
// Passwort nötig oder Konflikt, nur bei eingerichtetem Sync. Tippen öffnet die Seite Synchronisieren; der Stand steht im Namen des Knopfs, keine Zeit
// unter der Wolke (verwirrte, 20.12.2026).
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
// Farbe (Klassen) und Name der Wolke b zum Stand s; ändert nichts am Inhalt, damit der Minutentakt nicht flackert.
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
// Minutentakt: färbt die sichtbare Wolke neu (gelb, sobald der letzte Sync zu lange her ist), ohne Abfrage und ohne Neuzeichnen.
function syncWolkeLaufend() {
  const b = $("#sync-symbol");
  if (WOLKE && b && !b.hidden && !document.hidden) wolkeFaerben(b, ...WOLKE);
}
// Holt den Sync-Stand und zeichnet das Symbol.
async function syncSymbolLaden() { try { syncSymbol(await api("GET", "/abgleich")); } catch (e) {} }
// Tippen auf die Wolke: zeigt den Stand auf der Seite „Synchronisieren“ (dort „Jetzt synchronisieren“); vorher synchronisierte es sofort, den Stand sah
// man am Handy aber nie (nur als Tooltip).
function syncSymbolTippen() { location.hash = "#/sync"; }
// Desktop, Android, Server: Beim Zurückkehren in die App sofort synchronisieren (die Automatik im Hintergrund läuft nur alle 10 Minuten)
let ZURUECK_ZULETZT = 0;
// Beim Zurückkehren in die App synchronisieren (höchstens einmal je Minute) und die Seite bei neuem Stand neu zeichnen. Nicht in der Demo: Dort lehnt
// der Dienst den Sync ab; ist der Demo-Stand beim Start noch nicht geladen, wird er nachgefragt. stand: eben geholte Antwort von GET /abgleich
// (beim Start), sonst fragt es selbst.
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
// Offene Seite Synchronisieren: zeichnet die Karte neu, wenn der Hintergrund-Sync Lauf, Konflikte oder Geräte geändert hat (sonst widerspräche die
// Statuszeile der Wolke); nie über eine Eingabe hinweg. neuZeichnen lässt diese Seite aus, deshalb hier. s: Antwort von GET /abgleich.
function syncKarteAuffrischen(s) {
  const box = seitenName() === "sync" && $("#sync-karte"), alt = syncStatusStand;
  if (!box || karteInArbeit(box) || (alt && alt.letzter?.zeit === s.letzter?.zeit && alt.konflikte.length === s.konflikte.length && alt.geraete_aktiv === s.geraete_aktiv)) return;
  syncKarte(s);
}
// Fragt, ob sich der Datenstand geändert hat (Sync im Hintergrund), und zeichnet die Seite dann neu. stand: eben geholte Antwort von GET /abgleich,
// sonst fragt es selbst.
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
// Server-Oberfläche, sichtbar, alle SEITE_TAKT: holt nur die Liste der eigenen Ablage (Namen und Summen). Hat seit dem letzten Blick ein Gerät etwas
// abgelegt, synchronisiert der Server sofort; seine Automatik fragte die Ablage sonst erst nach 10 Minuten. Neu zeichnet danach seiteAktuellHalten.
// Nicht in der Demo (dort lehnt der Dienst den Sync ab) und nicht beim ersten Blick (nur merken).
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
// Sofort-Sync (Entscheidung des Entwicklers 16.12.2026): Hält bei sichtbarer Seite genau eine Anfrage an pfad offen (Server: api/stand/warten,
// Web-App vom eigenen Server: die Ablage). Der Server antwortet bei einer Änderung sofort, sonst nach 25 s, nur mit dem neuen Kennzeichen; hat es
// sich geändert, läuft beiAenderung. Fehler (Plätze belegt, Serverfehler, kein Netz): erst nach SEITE_TAKT wieder, bis dahin hält der Takt die
// Seite aktuell; eine Abweisung (4xx außer 429) beendet das Warten bis zum Neuladen (sonst stünde alle 90 s ein Fehler in der Konsole).
// Verborgen, ohne Netz, ohne Modul „Synchronisieren“ oder ohne erlaubt() endet die Schleife; beimSichtwechsel startet sie neu.
// wartenAbbrechen beendet die offene Anfrage still (Ende der Schleife ohne Pause); der Server gibt ihren Platz sofort frei (wecker.getrennt),
// bei vollen Plätzen verdrängt die nächste Anfrage die älteste.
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
// Bricht die offene Warte-Anfrage ab (Seite verborgen oder verlassen); ohne offene Anfrage folgenlos.
function wartenAbbrechen() { WARTEN_ABBRUCH?.abort(WARTEN_ENDE); }
// Seite verlassen: bricht ab und startet keine neue Anfrage mehr, auch wenn pagehide in die Pause zwischen zwei Anfragen fällt.
function wartenVerlassen() { WARTEN_VERLASSEN = true; wartenAbbrechen(); }
// Startet sofortWarten jetzt und bei jedem Zurückkommen in die App (auch aus dem bfcache, dort ohne Sichtwechsel); verborgen oder beim Verlassen
// der Seite bricht die offene Anfrage ab; der Server gibt ihren Platz sofort frei, bei vollen Plätzen verdrängt die nächste
// Anfrage die älteste. Nach dem Verlassen startet erst die Rückkehr aus dem bfcache wieder.
function sofortWartenAn(pfad, beiAenderung, erlaubt) {
  sofortWarten(pfad, beiAenderung, erlaubt);
  addEventListener("pagehide", wartenVerlassen);
  addEventListener("pageshow", e => { if (e.persisted) { WARTEN_VERLASSEN = false; sofortWarten(pfad, beiAenderung, erlaubt); } });
  beimSichtwechsel(() => document.hidden ? wartenAbbrechen() : sofortWarten(pfad, beiAenderung, erlaubt));
}
// Server, Desktop, Android: was der Takt der sichtbaren Seite tut (neue Dateien an der Ablage synchronisieren, bei neuem Stand neu zeichnen).
async function seiteNeuPruefen() { await serverListePruefen(); seiteAktuellHalten(); }
// Staffel nach einem Fehlschlag, der von selbst vergeht, in Sekunden: kommt aus dem Rechenkern (sync.WIEDERHOLEN_NACH), damit alle Fassungen gleich warten.
let STAFFEL = [];
// Plant nach einem Fehlschlag aufgabe nach dem nächsten Schritt der Staffel (höchstens ein Zeitgeber); nach dem letzten Schritt übernimmt der normale
// Takt. Ein Erfolg oder ein Fehler, der ein Eingreifen braucht (fehlgeschlagen false), setzt die Staffel zurück. Nur nach einem echten Versuch aufrufen.
// Rückgabe: Funktion (fehlgeschlagen, staffel); .wartet() sagt, ob gerade ein Zeitgeber der Staffel läuft (nach dem Ablauf und nach dem Ende: nein).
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
// Kennung der Antwort, wenn der Fehlschlag von selbst vergeht (routen_sync.WIEDERHOLEN_KENNUNG); auch „Jetzt synchronisieren“ beginnt dann die Staffel.
const WIEDERHOLEN_KENNUNG = "wiederholen";
// Web-App: „Automatisch synchronisieren“ gilt je Gerät (Speicher des Browsers), Voreinstellung an. Von Hand („Jetzt synchronisieren“, Wolke) geht es immer.
const autoLokal = () => speicher.l("ho_abgleich_auto", "1") !== "0";
// Eigenständige Web-App: Synchronisiert mit dem GitHub-Repo, wenn eingerichtet und ein Passwort da ist; bei Änderungen wird neu gezeichnet.
// manuell (nur true zählt): „Jetzt synchronisieren“ geht auch mit Automatik aus und schließt ein offenes Rückgängig; sonst wartet der Dienst wie die Automatik.
// verborgen (nur true zählt): auch bei verborgener Seite (vorDemVerbergen); der Takt ruht sonst, solange die App verborgen ist.
async function githubSync(manuell, verborgen) {
  manuell = manuell === true;
  // NETZ: Web-App vom eigenen Server; ihr Rechenkern erreicht GitHub nicht (server.WORKER_CSP), ein Versuch hinge in der Staffel fest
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
// Ging ein Sync hinaus? s: Stand nach dem Lauf (null: nicht erreicht).
const syncOk = s => !!s && !(s.letzter && s.letzter.ok === false);
// Nach jeder Änderung kurz warten (mehrere Änderungen hintereinander ergeben einen Sync), dann synchronisieren. Desktop, Android und Server machen das selbst.
let BALD = 0;
let LAUFEND_STAND = "";                                                 // laufende Minuten/Konto beim letzten Zeichnen der laufenden Werte (sekundenTakt, anlauf.js)
// Eigenständige Web-App: Plant den Sync 5 Sekunden nach der letzten Änderung (mehrere Änderungen ergeben einen Sync).
function syncBald() {
  if (PLATTFORM !== "browser" || !autoLokal()) return;
  clearTimeout(BALD);
  BALD = setTimeout(syncNachAenderung, SYNC_BALD_MS);
}
// Sync nach einer Änderung, der gerade läuft (Zeiger auf sein Versprechen), und eine Änderung, die weder er noch ein wartender Staffelversuch trägt.
let GITHUB_AUTO = null, AUSSTEHEND = false;
// Sync nach einer Änderung; solange Rückgängig offen ist, später noch einmal (wie die Automatik von Desktop und Server: kein Stand geht hinaus, den Rückgängig zurücknimmt).
// verborgen: true auch bei verborgener Seite (vorDemVerbergen).
function syncNachAenderung(verborgen = false) {
  BALD = 0;
  if (rueckId) return syncBald();
  // Wartet die Staffel (GitHub antwortet nicht) oder läuft schon ein Sync, hielte ein weiterer den Rechenkern nach jeder Änderung bis zur Frist (15 s) auf:
  // die Änderung geht dann mit dem Staffelversuch bzw. nach dem Ende des laufenden Syncs hinaus. Vor dem Verbergen sofort, weil der Browser Zeitgeber im Hintergrund anhält.
  if (verborgen !== true && (githubNochmal.wartet() || GITHUB_AUTO)) AUSSTEHEND = true;
  else { AUSSTEHEND = false; githubAutomatisch(verborgen === true); }
  if (!KEINE_ABLAGE) netzSync();
}
// Startet einen automatischen Sync (nach einer Änderung, beim Öffnen, im Takt, bei der Rückkehr, nach der Staffel) und merkt sich, dass einer läuft; danach geht eine
// inzwischen verpasste Änderung mit einem neuen hinaus, sofern keine Staffel mehr wartet (sonst trägt sie diese). Ohne Argument und mit verborgen gilt githubSync.
function githubAutomatisch(verborgen) {
  // Nur der zuletzt gestartete Sync löscht den Zeiger; ein früherer, der später endet, ließe sonst den laufenden zweiten unbemerkt.
  // Dieser Sync trägt alle Änderungen bis jetzt: trug er sie (Rückgabe true), kommt kein überflüssiger zweiter; sonst bleiben sie ausstehend.
  const vorher = AUSSTEHEND; AUSSTEHEND = false;
  const dieser = GITHUB_AUTO = githubSync(false, verborgen).then(ok => { if (ok !== true) AUSSTEHEND = AUSSTEHEND || vorher; }).finally(() => {
    if (GITHUB_AUTO !== dieser) return;
    GITHUB_AUTO = null;
    if (AUSSTEHEND && !githubNochmal.wartet()) syncBald();
  });
}
// Web-App wird verborgen (Handy gesperrt, andere App) oder verlassen: Eine wartende oder übersprungene Änderung oder ein offenes Rückgängig geht sofort hinaus. Im Hintergrund
// hält der Browser Zeitgeber an; „Gehen“ vor dem Sperren erreichte die anderen Geräte sonst erst beim nächsten Öffnen. Rückgängig endet dafür
// (das Ende erfährt der Dienst vor dem Sync, sonst wartete er). ev: visibilitychange oder pagehide (dort ist die Seite manchmal noch sichtbar).
async function vorDemVerbergen(ev) {
  if (PLATTFORM !== "browser" || !autoLokal() || !(ev?.type === "pagehide" || document.hidden) || !(BALD || rueckId || AUSSTEHEND)) return;
  clearTimeout(BALD); BALD = 0;
  if (rueckId) await rueckSchliessen(true);
  syncNachAenderung(true);
}
// Eigenständige Web-App: Gleicht beim Öffnen, alle 10 Minuten und beim Zurückkehren in die App mit GitHub ab.
function githubAutomatik() {
  if (PLATTFORM !== "browser") return;
  githubAutomatisch();
  setInterval(githubAutomatisch, SYNC_TAKT);                             // setInterval übergibt kein Argument: githubAutomatisch gilt immer als Automatik
  zurueckGedrosselt(githubAutomatisch);                                  // ruft ohne Argument: Das Ereignis gälte sonst als „manuell“
}
// ---- Web-App ohne Server, ausgeliefert vom eigenen Server (…/mobil/): synchronisiert selbst mit dessen Ablage (../api/ablage liegt außerhalb der App,
// das Dienst-Skript lässt die Anfrage ins Netz). Von GitHub Pages geladen gibt es keine Ablage; dann bleibt der Austausch über Dateien.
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
// Weg zur Anmeldung: die Seite des Servers über der Web-App (…/mobil/). Neu laden ginge nicht, das Dienst-Skript liefert die App dann aus dem Gerät.
const ANMELDE_SEITE = "../";
// Die Ablage antwortet 401 vom Anmeldedienst (Kopf an jeder seiner 401): Die Sitzung ist abgelaufen, der Server ist aber da.
const ablageAbgelaufen = r => r.status === 401 && !!r.headers.get(KOPF_DIENST);
// Abdruck der Liste der Ablage ohne die eigene Datei (Namen und Summen, sortiert): ändert sich nur, wenn ein anderes Gerät etwas abgelegt oder entfernt hat.
const ablageAbdruck = (liste, eigene) => (liste || []).filter(d => d.name !== eigene).map(d => d.name + ":" + d.summe).sort().join("|");
// Text zur Abweisung der eigenen Datei (403): der Text der Ablage, ohne lesbaren Text der eigene.
const ablageFehlerText = async antwort => { const f = (await antwort.json().catch(() => ({}))).fehler; return typeof f === "string" && f ? f : ABLAGE_ABGELEHNT; };
// Legt eine Abweisung durch die Ablage über den Stand der App: Die App meldet ok, denn den Nachweis prüft erst die Ablage beim Ablegen.
// Ohne letzten Lauf (etwa Anmeldung schon vor dem ersten Sync abgelaufen) als Fehler eines Ziels: Die Wolke wird rot, die Seite nennt den Text.
// ablage_anmeldung: Die Anmeldung beim Server ist abgelaufen; die Seite Synchronisieren bietet dann den Weg zur Anmeldung.
function mitAblageFehler(s) {
  if (!ABLAGE_FEHLER || !s) return s;
  const mehr = ABLAGE_FEHLER === ABLAGE_ANMELDUNG ? {ablage_anmeldung: true} : {};
  return s.letzter ? {...s, ...mehr, letzter: {...s.letzter, ok: false, fehler: ABLAGE_FEHLER}} : {...s, ...mehr, fehler_text: ABLAGE_FEHLER, fehler_ziele: ["ablage"]};
}
// SHA-256 eines Blobs als Hex-Text (zum Vergleich der Sync-Dateien).
const hexSumme = async blob => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", await blob.arrayBuffer())), b => b.toString(16).padStart(2, "0")).join("");
// Holt eine Datei der Ablage. Die Zufallszahl geht immer mit: Ohne Nachweis (kein Passwort) meldet die Ablage dann „Passwort eingeben“ statt
// „App aktualisieren“; ohne Zufallszahl (ältere Ablage) liest sie ohne.
const ablageDatei = (name, zufall, nachweis) => fetch(ABLAGE + "/" + encodeURIComponent(name)
  + (zufall ? `?zufall=${encodeURIComponent(zufall)}` + (nachweis ? `&nachweis=${encodeURIComponent(nachweis)}` : "") : ""), {cache: "no-store", signal: netzFrist()});
// Web-App vom eigenen Server: Für ein kürzeres, älteres Passwort bis zu KURZ_PRUEFEN_MAX Sync-Dateien der Ablage als Belege holen (Base64), so viele,
// wie Desktop und Android an ihren Speicherorten prüfen (die erste kann veraltet sein). Ob das Passwort eine öffnet, entscheidet der Kern
// (sicherung.passwort_bekannt). Nacheinander und nach der ersten Abweisung nicht weiter: Jede abgewiesene zählt an der Ablage als Fehlversuch.
// [] ohne Ablage, Datei oder Verbindung (dann gilt die Mindestlänge).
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
// Eigenständige Web-App vom eigenen Server (…/mobil/): Tauscht verschlüsselte Sync-Dateien über dessen Ablage. Liest neue Dateien anderer Geräte ein,
// legt die eigene Datei ab, wenn sie sich geändert hat, und liefert den Stand der App mit der Zahl übernommener Änderungen in neu (null ohne Ablage
// oder Verbindung). Ein Aufruf während eines Laufs wird danach einmal nachgeholt.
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
    // Lese-Nachweis (seit 10.12.2026): rechnet die App für alle offenen Dateien in einer Anfrage; ohne Zufallszahl (ältere Ablage) liest sie ohne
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
      // Schreib-Nachweis (seit 21.11.2026): rechnet die App selbst, der Schlüssel bleibt dort; ohne Ankündigung der Ablage leer (das Feld kennzeichnet neue Geräte).
      // „vorher“ bindet ihn an die Datei, die er ersetzt: Ein mitgelesener Nachweis spielt keinen alten Stand wieder ein.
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
// Web-App vom eigenen Server: Warten auf die Ablage lohnt nur, wenn ablageListePruefen danach synchronisieren dürfte (wie dort).
const ablageWartenErlaubt = () => !!NETZ_EIGENE && syncErlaubt() && autoLokal();
// Sichtbare Web-App vom eigenen Server, alle SEITE_TAKT: holt nur die Liste der Ablage (Namen und Summen) und synchronisiert nur, wenn ein anderes Gerät seit
// dem letzten Lauf etwas abgelegt oder entfernt hat oder die Anmeldung gerade abgelaufen ist. Erst nach einem ersten vollständigen Lauf (eigener Name bekannt).
async function ablageListePruefen() {
  if (document.hidden || netzLaeuft || !NETZ_EIGENE || !syncErlaubt() || !autoLokal() || rueckId || ohneNetz()) return;
  try {
    const r = await fetch(ABLAGE, {cache: "no-store", signal: netzFrist()});
    const anders = ablageAbgelaufen(r) ? ABLAGE_FEHLER !== ABLAGE_ANMELDUNG : r.ok && ablageAbdruck((await r.json()).dateien, NETZ_EIGENE) !== NETZ_LISTE;
    if (anders) netzSync();
  } catch (e) { /* ohne Verbindung: der nächste Takt */ }
}
// Netz wieder da (Ereignis „online“, anlauf.js): sofort synchronisieren, ohne die Minute der Drossel und ohne die Staffel abzuwarten.
// Web-App mit GitHub und der Ablage des Servers, die anderen Fassungen wie beim Zurückkehren in die App.
function netzZurueck() {
  if (PLATTFORM !== "browser") { ZURUECK_ZULETZT = 0; beimZurueckkommen(); return; }
  if (!modulAn("abgleich")) { letzterNachholen(); return; }
  if (!autoLokal() || rueckId) return;                                   // wie der Takt: nicht bei offenem Rückgängig
  githubAutomatisch(); if (!KEINE_ABLAGE) netzSync();
}
const netzNochmal = wiederholer(() => { if (autoLokal() && !rueckId) netzSync(); });   // wie der Takt: nicht bei offenem Rückgängig
// Eigenständige Web-App: Gleicht mit der Ablage des Servers beim Öffnen, alle 10 Minuten und beim Zurückkehren in die App ab.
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
// ---- Demo-Modus: eigene Datenbank mit Beispieldaten; der Browser merkt sich das per Cookie (damit auch Downloads die Demo-Daten bekommen)
let DEMO = null, APP_VERSION = "", APP_NAME = "";   // APP_NAME: Anzeigename der eigenen Version aus api/version (urheber.VERSIONSNAME)
// Stand vor dem Release: dieselbe feste Prüfversion (app/urheber.py PRUEFVERSION, PRUEFVERSION_TEXT; Plan 8a)
const PRUEFVERSION = "pruefversion", PRUEFVERSION_TEXT = "Prüfversion (vor dem Release)";
// Anzeige einer Version: die Prüfversion als verständlicher Text, sonst die Nummer; die eigene Version mit Namen davor (wie urheber.version_text).
function versionText(v) {
  const text = v === PRUEFVERSION ? PRUEFVERSION_TEXT : v;
  return APP_NAME && v && v === APP_VERSION ? APP_NAME + " " + text : text;
}
// Beim Start eine Abfrage für Symbol, Konflikte und Datenstand (vorher drei gleiche Abfragen hintereinander)
async function syncStart() {
  let s = null;
  try {
    s = await api("GET", "/abgleich"); syncSymbol(s); STAND = s.stand; letzterNachholen(s);
    if (modulAn("abgleich") && s.konflikte.length !== KONFLIKTE) { KONFLIKTE = s.konflikte.length; if (seitenName() === "start") zeigen(); }
  } catch (e) { /* ohne Verbindung: später noch einmal */ }
  // auch beim Öffnen, mit der eben geholten Antwort; das Ereignis nicht durchreichen (es wäre sonst der Stand)
  if (PLATTFORM !== "browser") { setInterval(seiteNeuPruefen, SEITE_TAKT); sofortWartenAn("api/stand/warten", seiteNeuPruefen); beimSichtwechsel(() => beimZurueckkommen()); beimZurueckkommen(s); }
}
// Hinter dem Anmeldedienst: Hat sich in diesem Browser eine andere Person angemeldet (Cookie ho_person, setzt der Anmeldedienst), die gemerkten Seiten
// der vorigen verwerfen. Läuft beim Start vor dem ersten Zeichnen, damit nichts von der vorigen Person aufblitzt.
// Auch ohne Cookie (Anmeldung abgelaufen oder abgemeldet): Sonst zeigte die App ohne Verbindung die Seiten der vorigen Person ohne Anmeldung.
function personPruefen(person) {
  const vorher = speicher.l("ho_person", "");
  if (vorher === person) return;
  speicher.s("ho_person", person);
  if (vorher) seitenCacheLeeren();
}
let PERSON = "", BENUTZER = "", MAIL = "", ADMIN = false;
// Hinter dem Anmeldedienst: „Abmelden“ als Symbol im Kopf (sichtbar nur, wenn das Token --kopf-abmelden es zeigt), im Menü und
// in der Seitenleiste. Der Name kommt URL-codiert vom Anmeldedienst und wird maskiert. Danach kommt die Anmeldeseite, dort wechselt man die Person.
function abmeldenKnopf(roh) {
  if (PERSON || !$("#menue")) return;
  try { PERSON = decodeURIComponent(roh); } catch (e) { PERSON = roh; }
  const text = `Abmelden (${esc(PERSON)})`;
  $("#menue").insertAdjacentHTML("beforebegin", `<button id="abmelden-knopf" class="rund leiste" type="button" ${kl("personAbmelden")} aria-label="${text}" title="${text}">${sym("abmelden")}</button>`);
  $("#seitennav").insertAdjacentHTML("beforeend", `<button type="button" id="nav-abmelden" ${kl("personAbmelden")}>${navAbmeldenInhalt(text)}</button>`);
}
// Inhalt des Eintrags „Abmelden (Name)“ der Seitenleiste; text ist schon maskiert. Im span endet ein langer Name einzeilig mit „…“, title zeigt ihn ganz.
const navAbmeldenInhalt = text => `${sym("abmelden")}<span title="${text}">${text}</span>`;
// Rückfrage vor Abmelden und Beenden: gilt je Gerät wie die Akzentfarbe; „aus“ nach „Nicht mehr fragen“ oder dem Schalter unter Aussehen.
const ABMELDE_FRAGE = "ho_abmeldefrage", ABMELDE_FRAGE_AUS = "aus", ABMELDE_FRAGE_AN = "an";
const NICHT_MEHR_FRAGEN = "Nicht mehr fragen";
// Fragt vor dem Abmelden oder Beenden nach, solange dieses Gerät es nicht abgeschaltet hat. Rückgabe: true heißt weitermachen.
async function vorAbmeldenFragen(text, ja) {
  if (speicher.l(ABMELDE_FRAGE, ABMELDE_FRAGE_AN) === ABMELDE_FRAGE_AUS) return true;
  return frage(text, ja, false, {text: NICHT_MEHR_FRAGEN, merken: () => speicher.s(ABMELDE_FRAGE, ABMELDE_FRAGE_AUS)});
}
// Meldet nach Rückfrage beim Anmeldedienst ab (JSON-Kopf wie jeder Schreibzugriff) und lädt neu: Danach kommt seine Anmeldeseite, dort lässt sich die Person wechseln.
async function personAbmelden() {
  if (!(await vorAbmeldenFragen("Wirklich abmelden?\n\nDanach kommt die Anmeldeseite.", "Abmelden"))) return;
  try { await fetch("abmelden", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"}); } catch (e) { toastFehler(KEINE_VERBINDUNG); return; }
  seitenCacheLeeren(); location.reload();
}
// Desktop-Fassung: „App beenden“ in der Fußzeile (wichtig, wenn die App als gewöhnlicher Tab läuft und kein eigenes Fenster hat)
// und Schalter data-plattform für die CSS (Text wie in einer App nicht markierbar; pywebviews eigener Stilblock verstieße gegen die CSP)
function beendenKnopf() {
  document.documentElement.dataset.plattform = "desktop";
  const f = $(".fuss"); if (!f || $("#app-beenden")) return;
  f.insertAdjacentHTML("beforeend", `<span class="fuss-strich"> · </span><button type="button" id="app-beenden" class="link" ${kl("appBeenden")}>App beenden</button>`);
  $("#seitennav").insertAdjacentHTML("beforeend", `<button type="button" id="nav-beenden" ${kl("appBeenden")}>App beenden</button>`);
}
// Web-App ohne Server auf GitHub Pages: Nur dort liegt die Datenschutzerklärung datenschutz.html (weitergabe_bauen.py legt sie ins App-Repo).
// Dieselbe Web-App vom eigenen Server (…/mobil/) hat sie nicht: Die Seite nennt GitHub als Hoster.
function aufPages() {
  return PLATTFORM === "browser" && location.hostname.endsWith(".github.io");
}
const DATENSCHUTZ_SEITE = "datenschutz.html";     // Datenschutzerklärung der Pages-Seite (weitergabe_bauen.py)
// Link „Datenschutz“ der Fußzeile: zeigt ab Werk auf den Hilfe-Eintrag (fällt mit dem Modul Hilfe weg), auf GitHub Pages auf die eigene
// Datenschutzerklärung (die bleibt auch ohne das Modul).
function datenschutzLink() {
  const a = $("#datenschutz-link"); if (aufPages() && a) { a.href = DATENSCHUTZ_SEITE; a.removeAttribute("data-modul"); }
}
// Beendet die Desktop-App nach Rückfrage und zeigt dann eine Abschlussseite.
async function appBeenden() {
  if (!(await vorAbmeldenFragen("Die Zeiterfassung beenden?\n\nAlle Eingaben sind gespeichert.", "App beenden"))) return;
  try { await api("POST", "/desktop/beenden", {}); } catch (e) { toastFehler(e.message); return; }
  document.body.innerHTML = `<main class="beendet"><h1>Zeiterfassung beendet</h1><p>Alle Eingaben sind gespeichert. Dieses Fenster kannst du schließen.</p></main>`;
}
// Gemerkte Seiten (Schlüssel SEITEN_MERKER + Adresse): höchstens SEITEN_MERKER_MAX, sonst füllte jeder besuchte Tag den Speicher, bis auch andere
// Schlüssel nicht mehr passen. Die Reihenfolge steht unter SEITEN_LISTE (älteste zuerst); seitenCacheLeeren verwirft sie mit.
const SEITEN_MERKER = "ho_seite_", SEITEN_LISTE = SEITEN_MERKER + "liste", SEITEN_MERKER_MAX = 30;
// Jede gemerkte Seite beginnt mit ihrem Stand als HTML-Kommentar (ms seit 1970): Die Vorschau beim Start der Web-App zeigt nur Seiten von heute.
const SEITEN_MERKER_STAND = "<!--stand ", SEITEN_MERKER_STAND_ENDE = "-->";
// Verwirft die gemerkten Seiten im Browser-Speicher (ho_seite_…).
function seitenCacheLeeren() { try { Object.keys(localStorage).filter(k => k.startsWith(EIGEN + SEITEN_MERKER)).forEach(k => localStorage.removeItem(k)); } catch (e) {} }
// Merkt html unter merk als zuletzt gezeigte Seite und verwirft die älteste über der Grenze. Ist der Speicher voll, verwirft es alle gemerkten Seiten
// und schreibt noch einmal; geht auch das nicht, bleibt die Seite ungemerkt.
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
// Gemerkte Seite merk als Vorschau beim Start: {html, stand} nur, wenn sie einen Stand trägt und der am Kalendertag von jetzt liegt, sonst null
// (ein Stand vom Vortag oder aus einer früheren Fassung zeigte überholte Zahlen).
function vorschauHolen(merk, jetzt = heute) {
  const html = speicher.l(merk, "");
  if (!html.startsWith(SEITEN_MERKER_STAND)) return null;
  const ms = Number(html.slice(SEITEN_MERKER_STAND.length, html.indexOf(SEITEN_MERKER_STAND_ENDE)));
  const stand = new Date(ms);
  return Number.isFinite(ms) && ms > 0 && stand.toDateString() === jetzt.toDateString() ? {html, stand} : null;
}
// ---- Vorschau beim Start der Web-App: Solange der Rechenkern lädt (start.js setzt data-kern an <html>), steht die gemerkte Seite schon da,
// mit Band, nicht bedienbar und ohne Schreibzugriffe (api), bis zeigen sie mit echten Werten ersetzt. Server, Desktop und Android setzen den Merker nie.
const KERN_LAEDT = "laedt";
const VORSCHAU_SPERRE = "Einen Moment, die App wird noch aktualisiert.";
// true, solange start.js den Rechenkern der Web-App lädt (data-kern an <html>).
const kernLaedt = () => document.documentElement.dataset.kern === KERN_LAEDT;
// Band über der Vorschau mit dem Stand der gemerkten Seite (Uhrzeit aus einer Zahl, keine Daten der Person). Die Uhrzeit steht außerhalb von
// band-lang: Das Handy-Design blendet band-lang nur für Screenreader ein.
function vorschauBand(stand) {
  const zeit = `${pad(stand.getHours())}:${pad(stand.getMinutes())}`;
  return `<div class="demo-band vorschau-band" role="status"><span><b>Wird aktualisiert …</b> <span>Stand von ${zeit}</span><span class="band-lang">, Eintragen geht gleich wieder</span></span></div>`;
}
// Macht die Vorschau in #inhalt unbedienbar (alles außer dem Band) und setzt den Merker, an dem api() Schreibzugriffe ablehnt.
function vorschauSperren() {
  [...$("#inhalt").children].forEach(k => { if (!k.classList.contains("vorschau-band")) k.inert = true; });
  document.body.dataset.vorschau = "";
}
// Während der Vorschau: meldet VORSCHAU_SPERRE und liefert true, damit Stempelknopf und Kürzel sofort sagen, warum nichts geht (nicht erst im Blatt).
function vorschauMeldet() {
  if (document.body.dataset.vorschau === undefined) return false;
  toast(VORSCHAU_SPERRE);
  return true;
}
// Die echte Seite steht (oder ihr Fehler): Schreibzugriffe gehen wieder.
function vorschauEnde() { delete document.body.dataset.vorschau; }
// Verwirft die gemerkten Seiten und lädt die App neu.
// „Neu laden“ (nur auf Klick): erst laufende Schreibzugriffe (Speichern, Synchronisieren auch mit GitHub) und den Austausch mit der Ablage
// fertig werden lassen, sonst bräche er mittendrin ab. Ein offenes Rückgängig wird regulär geschlossen (die Änderung bleibt).
// Ohne Server übernimmt start.js beim Neustart das wartende Dienst-Skript. Gewartet wird höchstens NEU_LADEN_HOECHSTENS_MS:
// Hängt der Rechenkern (z. B. GitHub ohne Antwort), käme der Sync nie zurück und der Knopf täte sonst nichts.
async function neuLaden() {
  const bis = Date.now() + NEU_LADEN_HOECHSTENS_MS;
  while ((netzLaeuft || SCHREIBEN_OFFEN > 0) && Date.now() < bis) await new Promise(ok => setTimeout(ok, NEU_LADEN_WARTEN_MS));
  if (rueckId) rueckSchliessen(true);
  seitenCacheLeeren(); location.reload();
}
// ---- Neue Version der Web-App (Server und ohne Server): beim Zurückkehren in die App und alle 15 Minuten nur bei der eigenen Adresse nachfragen.
// Windows und Android fragen stattdessen nach dem neuesten Release (Einstellungen › Über die App).
const MIT_VERSIONSPRUEFUNG = ["server", "browser"];
const VERSION_TAKT = 900000;
const NEU_LADEN_WARTEN_MS = 200;
const NEU_LADEN_HOECHSTENS_MS = 5000;                   // länger wartet niemand auf einen Knopf; ein normaler Sync ist binnen weniger Sekunden fertig
const NEUE_VERSION_MELDUNG = "Es gibt eine neue Version der App. Bitte neu laden.";
// Merkt sich die neue Version und setzt das Band sofort oben über die Seite, ohne sie neu zu zeichnen: offene Eingaben und Blätter bleiben.
function neueVersionMelden() {
  if (NEUE_VERSION) return;
  NEUE_VERSION = true;
  toast(NEUE_VERSION_MELDUNG);
  $("#inhalt")?.insertAdjacentHTML("afterbegin", neueVersionBand());
}
// Startet die Nachfrage für Server und Web-App ohne Server.
function versionBeobachten() {
  if (!MIT_VERSIONSPRUEFUNG.includes(PLATTFORM)) return;
  setInterval(versionPruefen, VERSION_TAKT);
  zurueckGedrosselt(versionPruefen);
  if (PLATTFORM === "browser") navigator.serviceWorker?.getRegistration().then(wartendeBeobachten).catch(() => {});
}
// Fragt einmal nach: Der Server nennt seine Version in jeder Antwort (api() vergleicht X-Version), ohne Server lädt der Browser das Dienst-Skript neu.
// Ohne Verbindung still: beim nächsten Mal noch einmal.
async function versionPruefen() {
  if (document.hidden || NEUE_VERSION || ohneNetz()) return;
  try { await versionJetzt(); } catch (e) { /* ohne Verbindung: später noch einmal */ }
}
const OHNE_DIENST_SKRIPT = "ohne Dienst-Skript";               // Fehlerkennung für versionJetzt, damit der Knopf den privaten Modus eigens benennt
// Fragt sofort bei der eigenen Adresse: ohne Server lädt der Browser das Dienst-Skript (sw.js) neu, mit Server vergleicht api() die Version.
// -> true, wenn eine neue Version da ist oder gerade eingelagert wird. Fehler (ohne Verbindung, ohne Dienst-Skript) gehen an den Aufrufer.
async function versionJetzt() {
  if (PLATTFORM !== "browser") { await api("GET", "/version"); return NEUE_VERSION; }
  const reg = await navigator.serviceWorker?.getRegistration();
  if (!reg) throw new Error(OHNE_DIENST_SKRIPT);             // privater Modus oder ohne Service Worker: nichts gefragt, also nicht „aktuell“
  await reg.update();
  return NEUE_VERSION || !!(reg.installing || reg.waiting);
}
// Ohne Server: Ein neues Dienst-Skript lagert die Dateien ein und wartet dann (mobil/web/sw.js); sobald es wartet, kommt der Hinweis.
function wartendeBeobachten(reg) {
  if (!reg) return;
  const pruefen = () => { if (reg.waiting && navigator.serviceWorker.controller) neueVersionMelden(); };
  const folgen = w => w?.addEventListener("statechange", pruefen);
  folgen(reg.installing);
  reg.addEventListener("updatefound", () => folgen(reg.installing));
  pruefen();
}
// Hinweise über jeder Seite: Demo-Modus, veraltete Oberfläche im offenen Tab, offene Konflikte nach einem Sync (nur lokale Fassungen)
// Eigenständige Web-App: Die Daten liegen nur im Speicher des Browsers, und den darf das Gerät leeren. Deshalb erinnert die App an die Sicherung.
let SYNC_EINGERICHTET = false;                                         // aus dem Stand des Synchronisierens (Maßstab des Kerns); dann erinnert das Synchronisieren
// Tage seit der letzten Sicherung von Hand (null, wenn noch nie).
function tageSeitSicherung() { const t = Date.parse(speicher.l("ho_gesichert", "")); return isNaN(t) ? null : Math.floor((Date.now() - t) / 864e5); }
// Eigenständige Web-App: Ist die Sicherung fällig (noch nie oder seit der Grenze der Regel nicht, wirksame Zahl aus GET /konfig wie die Karte „Zu tun“)?
// Nicht in der Demo, nicht ohne Einträge, nicht mit eingerichtetem Synchronisieren.
function sichernFaellig() {
  if (PLATTFORM !== "browser" || SYNC_EINGERICHTET || !DEMO || DEMO.aktiv || DEMO.leer) return false;
  const tage = tageSeitSicherung();
  return tage === null || tage >= zutunSicherungTage(KONFIG);
}
const JAHRESSEITEN = ["jahr", "urlaub", "krank", "sondertage", "steuer"];        // nur diese Seiten zeigen ein ganzes Jahr; alle anderen blättern selbst (Monat, Woche) oder wählen im Formular (Export)
const PLAN_VORLAUF_MONAT = 11;                                                    // ab diesem Monat bieten Brückentage und Einstellungen auch das Folgejahr an (wie zutun.PLAN_VORLAUF_MONAT)
// Jahre zum Planen am Tag d (Date): [J], ab PLAN_VORLAUF_MONAT [J, J + 1]; gleich wie zutun.planungsjahre im Kern.
const planungsjahre = d => d.getMonth() + 1 >= PLAN_VORLAUF_MONAT ? [d.getFullYear(), d.getFullYear() + 1] : [d.getFullYear()];
// Jahr aus der Adresse einer Jahresseite (#/jahr/2019, #/urlaub/2028, #/urlaub/2027/planung; Testdaten-Lauf 30.11.2026: der Link zeigte das laufende Jahr), sonst null
// (auch „#/urlaub/planung“, Jahre außerhalb 1970 bis 2200). Monat, Woche und Tag lesen ihre Adresse selbst (zeitnavi.js).
const adressJahr = (name, teil) => JAHRESSEITEN.includes(name) && /^\d{4}$/.test(teil || "") && +teil >= ZEIT_JAHR_MIN && +teil <= ZEIT_JAHR_MAX ? +teil : null;
const JAHR_PLANUNG = "planung";                                                   // gültiger zweiter Teil ohne Jahr: #/urlaub/planung
// Jahr nach dem Ankommen über eine Adresse: das der Adresse; bei Unsinn auf einer Jahresseite das laufende (wie Monat und Woche: ungültig heißt heute); sonst bleibt aktuell.
const adressJahrWahl = (name, teil, aktuell) => adressJahr(name, teil) ?? (JAHRESSEITEN.includes(name) && teil && teil !== JAHR_PLANUNG ? heute.getFullYear() : aktuell);
// Jahr-Leiste ‹ Jahr › Heute: auf den Jahresseiten und unter Einstellungen › Arbeitszeit; dort reicht sie höchstens bis zum letzten Planungsjahr.
// „Heute“ ist nur im laufenden Jahr hervorgehoben, sonst sähe ein anderes Jahr wie das heutige aus.
function jahrLeiste(name, unter) {
  const arbeitszeit = name === "einstellungen" && unter === "arbeitszeit", bis = planungsjahre(heute).at(-1);
  if (arbeitszeit) jahr = Math.min(jahr, bis);
  $("#j-anzeige").textContent = jahr;
  document.querySelector(".jahr").style.display = JAHRESSEITEN.includes(name) || arbeitszeit ? "" : "none";
  $("#j-vor").disabled = arbeitszeit && jahr >= bis;
  $("#j-heute").classList.toggle("anderes-jahr", jahr !== heute.getFullYear());
}
// Teile der Adresse nach dem „#/“, zum Beispiel [„monat“, „2026“, „11“].
const hashTeile = () => (location.hash.replace(/^#\/?/, "") || "start").split("/");
const seitenName = () => Object.hasOwn(SEITEN, hashTeile()[0]) && !navWeg(hashTeile()[0]) ? hashTeile()[0] : "start";   // abgeschaltete Seite: Live-Stand (start)
// Holt den Demo-Stand einmal je Start vor der Seite name (Darstellung und Regeln zeigen je nach Demo andere Knöpfe); null, wenn er schon da ist oder
// name der Live-Stand ist (seiteStart holt ihn bei jedem Zeichnen selbst). Ohne Antwort gilt „keine Demo“.
function demoVorLaden(name) {
  return DEMO || name === "start" ? null : api("GET", "/demo").then(d => { DEMO = d; }, () => { DEMO = {}; });
}
// Wo der Fokus in #inhalt steht, als Suchausdruck für das neu gezeichnete Gegenstück: Kennung, sonst Aktion samt Wert, sonst Art und Klassen des Elements,
// jeweils nur wenn der Ausdruck in #inhalt genau ein Element trifft. null ohne Fokus in #inhalt, "" ohne eindeutigen Ausdruck.
function fokusMarke(inhalt) {
  const e = document.activeElement;
  if (!e || e === inhalt || !inhalt.contains(e)) return null;
  const aktion = e.dataset.klick, klassen = [...e.classList].map(k => "." + CSS.escape(k)).join("");
  const attribut = (name, wert) => "[" + name + '="' + CSS.escape(wert) + '"]';      // keine Vorlage: ein Selektor ist kein HTML (Wächter test_innerhtml_esc)
  const kandidaten = [e.id && "#" + CSS.escape(e.id), aktion && attribut("data-klick", aktion) + (e.dataset.arg ? attribut("data-arg", e.dataset.arg) : ""),
    klassen && e.tagName.toLowerCase() + klassen];
  return kandidaten.find(k => k && inhalt.querySelectorAll(k).length === 1) || "";
}
// Gibt den Fokus nach dem Neuzeichnen zurück: an das Gegenstück zur marke, sonst (nur bei Bedienung, nicht im Hintergrund) an die Überschrift wie nach einem
// Seitenwechsel. Ohne das fiele er mit dem ersetzten Knopf auf den Seitenkörper, Tab finge oben an und der Screenreader sagte nichts.
function fokusZurueck(inhalt, marke, hintergrund) {
  if (marke === null) return;
  const ziel = marke ? inhalt.querySelector(marke) : null;
  if (hintergrund && ziel?.matches(TEXTFELD)) return;                    // Einfügemarke und Auswahl des neuen Felds wären leer: dann lieber nichts anfassen
  ziel?.focus({preventScroll: true});
  if (document.activeElement !== ziel && !hintergrund) $("#titel").focus({preventScroll: true});   // Gegenstück fehlt oder ist verborgen (Leiste „Regeln speichern“)
}
// Schreibt html in #inhalt und beschriftet es. nurBeiAenderung: Ist html gleich dem zuletzt geschriebenen und hat seitdem niemand den Inhalt ersetzt
// (erstes Kind dasselbe; Band „Neuer Stand“, Platzhalter und Fehlerseite ersetzen es), bleibt die Seite stehen: kein Neuaufbau, Fokus, Scroll und Auswahl
// bleiben. Der Fokus in #inhalt bleibt auch beim Neuaufbau am Gegenstück (fokusZurueck). Rückgabe: true, wenn geschrieben.
function inhaltSetzen(html, nurBeiAenderung) {
  const inhalt = $("#inhalt");
  if (nurBeiAenderung && html === inhaltSetzen.html && inhaltSetzen.erstes && inhalt.firstChild === inhaltSetzen.erstes) return false;
  const marke = fokusMarke(inhalt);
  inhalt.innerHTML = html; beschriften(inhalt);
  inhaltSetzen.html = html; inhaltSetzen.erstes = inhalt.firstChild;
  fokusZurueck(inhalt, marke, nurBeiAenderung);
  return true;
}
// Baut die Seite zur aktuellen Adresse (#/seite/…): Titel, Navigation, sofort die gemerkte Fassung, dann mit frischen Daten. Nur die jüngste Anforderung
// darf die Seite füllen. Ohne Verbindung bleibt der letzte Stand mit Hinweis stehen.
// nurVorschau: nur Kopf und gemerkte Seite zeichnen, ohne Abfragen (Start der Web-App, solange der Rechenkern lädt; anlauf.js).
// nurBeiAenderung: Neuzeichnen im Hintergrund (neuZeichnen); gleiches HTML lässt die Seite stehen (inhaltSetzen).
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
  // Markiert einen Eintrag der Navigation als aktuell (Klasse on, aria-current).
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
    // Andere Seite oder Unterseite durch Bedienung (nicht beim ersten Laden): Fokus auf die neue Überschrift, damit der Screenreader den Wechsel ansagt und
    // Tab auf der neuen Seite weitergeht. Blättern (Monat, Woche) und die Reiter behalten ihren Fokus.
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
// Überschrift der Fehlerseite, nur für Screenreader: Die Spalte #tag-daneben bleibt mit ungesicherten Eingaben stehen, ihre h3 braucht eine h2 davor.
function fehlerTitel() {
  return `<h2 class="sr">${FEHLER_SEITE_TITEL}</h2>`;
}
// Text der Fehlerseite zum Fehler e: Meldungen des Dienstes (Status) und „Keine Verbindung“ sind geprüfte deutsche Texte und bleiben;
// ein Programmfehler beim Zeichnen zeigt nur einen festen Text, die technische Meldung geht in die Konsole (keine internen Details auf der Seite).
function seitenFehlerText(e) {
  if (e.status || e.ohneNetz) return e.message;
  console.error(e);
  return FEHLER_SEITE_TEXT;
}
// Knopf „Neu laden“ auf der Fehlerseite, nur wenn die App nicht bereit ist (503 vom Dienst-Skript, Rechenkern hängt): Ein neuer Start hilft dann, „Zum Live-Stand“ nicht.
const NICHT_BEREIT_STATUS = 503;
const neuLadenKnopf = e => e.status === NICHT_BEREIT_STATUS ? `<button class="btn" ${kl("neuLaden")}>Neu laden</button>` : "";
// Knöpfe der Fehlerseite der Seite name: „Anmelden“ (Anmeldung abgelaufen; neu laden führt zur Anmeldeseite), „Neu laden“ (nicht bereit) oder
// „Neu versuchen“, dazu „Zum Live-Stand“ (auf dem Live-Stand selbst täte der Link nichts).
function fehlerKnoepfe(e, name) {
  const weiter = e.anmelden ? `<button class="btn" ${kl("neuLaden")}>Anmelden</button>` : neuLadenKnopf(e) || `<button class="btn" ${kl("zeigen")}>Neu versuchen</button>`;
  return `<div class="knoepfe">${weiter}${name === "start" ? "" : `<a class="btn" href="#/start">Zum ${NAME_START}</a>`}</div>`;
}
const OHNE_NETZ_BAND =`<div class="demo-band ohne-netz" role="status"><span><b>Keine Verbindung</b><span class="band-lang"> · Anzeige vom letzten Stand, Eintragen geht erst wieder mit Verbindung</span></span><button ${kl("zeigen")}>Neu versuchen</button></div>`;
// Wechselt das Jahr und zeichnet neu.
function setJahr(j) { jahr = j; zeigen(); }
// Blättert den gewählten Monat um d vor oder zurück (mit Jahreswechsel).
function monatWechsel(d) { monat += d; if (monat < 1) { monat = 12; jahr--; } if (monat > 12) { monat = 1; jahr++; } }


// ---- Homeoffice-Modus (Regeln): mit Grenze, ohne Grenze, kein Homeoffice, nur Homeoffice (Wunsch vom 17.11.2026)
const HO_MODI = {grenze: "mit Grenze", ohne: "ohne Grenze", kein: "kein Homeoffice", nur: "nur Homeoffice"};
// Dienstverhältnisse für das Jahreslimit „Kind krank“ (Einstellungen und Hilfe)
const KIND_KRANK_DIENSTE = {"gesetzlich": "Gesetzlich (§ 45 SGB V)", "beamte_by": "Beamte Bayern (UrlMV)", "eigen": "Eigener Wert"};   // wie konfig.KIND_KRANK_DIENSTE
const ZUSATZURLAUB_ARTEN = {"keiner": "Keiner", "schwerbehinderung": "Schwerbehinderung", "eigen": "Eigener Wert"};   // wie konfig.ZUSATZURLAUB_ARTEN
const DIENSTVERHAELTNISSE = {"angestellt": "Angestellte und andere", "beamte_by": "Beamte Bayern", "eigen": "Eigene Frist"};   // wie konfig.DIENSTVERHAELTNISSE (Frist des Resturlaubs)
// Arbeitszeit-Vorlagen wie konfig.VORLAGEN: füllen beim ersten Start und unter Einstellungen nur Wochenstunden und Arbeitstage, gespeichert wird mit den vorhandenen Knöpfen
const VORLAGEN = {"Vollzeit 40 Std.": {"wochenstunden": 40, "arbeitstage": "Mo,Di,Mi,Do,Fr"}, "Vollzeit 40,5 Std.": {"wochenstunden": 40.5, "arbeitstage": "Mo,Di,Mi,Do,Fr"}, "Teilzeit 30 Std.": {"wochenstunden": 30, "arbeitstage": "Mo,Di,Mi,Do,Fr"}, "Teilzeit 20 Std.": {"wochenstunden": 20, "arbeitstage": "Mo,Di,Mi,Do,Fr"}};
// Knöpfe der Vorlagen (eine Gruppe mit Namen für Screenreader); klick bekommt den Namen der Vorlage.
const vorlagenKnoepfe = klick => `<div class="knoepfe vorlagen" role="group" aria-label="Arbeitszeit-Vorlagen">${Object.keys(VORLAGEN).map(n => `<button type="button" ${kl(klick, n)}>${esc(n)}</button>`).join("")}</div>`;
// ---- Umzug auf ein anderes Gerät (Debugging 29.11.2026): Wegweiser zu den vorhandenen Wegen, keine eigene Übertragung.
// Synchronisieren nur mit Modul und nicht an der freigegebenen Oberfläche (dort lässt es sich nicht einrichten), Sicherung nur mit Modul.
const UMZUG_TITEL = "Auf ein anderes Gerät umziehen";
const UMZUG_SYNC = () => `<h4>Beide Geräte weiter nutzen: Synchronisieren</h4><ol><li>Am alten Gerät unter ${weg("sync")} einen Speicherort und ein Sync-Passwort wählen, oder dort „Code anzeigen“.</li>
  <li>Am neuen Gerät denselben Speicherort mit demselben Passwort wählen, oder den Code mit „Koppeln“ eingeben.</li><li>Einträge und Regeln kommen von selbst, danach bleiben beide Geräte gleich.</li></ol>
  <div class="knoepfe"><a class="btn" href="#/sync">Zum Synchronisieren</a></div>`;
const UMZUG_SICHERUNG = () => `<h4>Einmal umziehen: Sicherung</h4><ol><li>Am alten Gerät unter ${weg("sicherung")} eine Sicherung erstellen und die Datei speichern.</li>
  <li>Die Datei auf das neue Gerät bringen, etwa per Mail, USB-Stick oder Cloud-Ordner.</li><li>Am neuen Gerät unter ${weg("sicherung")} die Datei mit „Wiederherstellen“ einspielen.</li></ol>
  <div class="knoepfe"><a class="btn" href="#/sicherung">Zur Sicherung</a></div>`;
const UMZUG_KEIN_WEG = () => `<p class="hinweis">Synchronisieren und Sicherung sind ausgeschaltet. Schalte eins davon unter ${weg("einstellungen", "module")} ein.</p>
  <div class="knoepfe"><a class="btn" href="#/einstellungen/module">Zu den Modulen</a></div>`;
// Freigegebene Oberfläche mit Synchronisieren an und Sicherung aus: Das Modul ist nicht aus, es lässt sich nur hier nicht einrichten.
const UMZUG_NUR_AM_GERAET = () => `<p class="hinweis">Synchronisieren lässt sich hier nicht einrichten. Öffne die App direkt am Gerät oder schalte die Sicherung unter ${weg("einstellungen", "module")} ein.</p>
  <div class="knoepfe"><a class="btn" href="#/einstellungen/module">Zu den Modulen</a></div>`;
// Blatt „Auf ein anderes Gerät umziehen“ (Windows, Android, Web-App, Server gleich): je Weg die Schritte am alten und am neuen Gerät und ein Link zur Seite.
function umzugBlatt() {
  const wege = [modulAn("abgleich") && !FERN ? UMZUG_SYNC() : "", modulAn("sicherung") ? UMZUG_SICHERUNG() : ""].join("");
  blatt(`<h3>${UMZUG_TITEL}</h3><p class="hinweis">Deine Daten liegen nur auf deinen Geräten. So kommen sie auf ein neues:</p>${wege || (modulAn("abgleich") ? UMZUG_NUR_AM_GERAET() : UMZUG_KEIN_WEG())}
    <div class="knoepfe"><button type="button" ${kl("blattZu")}>Schließen</button></div>`);
}
// Module (Wunsch vom 17.11.2026): Abgeschaltetes zeigt die App nirgends mehr. Meist blendet CSS aus (body[data-ohne] und data-modul), gerechnet wird unverändert.
const modulAn = n => !(KONFIG.module_aus || []).includes(n);
// Sync abgeschaltet: Es geht noch genau ein letzter Sync hinaus, damit die anderen Geräte das Abschalten erfahren und übernehmen. Danach keiner mehr.
let LETZTER_OFFEN = false;
// Synchronisiert dieses Gerät? Nur bei eingeschaltetem Modul „Synchronisieren“ oder für den letzten Sync beim Abschalten.
const syncErlaubt = () => modulAn("abgleich") || LETZTER_OFFEN;
// Beim Abschalten des Moduls „Synchronisieren“: ein letzter Sync (Web-App: auch Abmeldung), damit die anderen Geräte das Abschalten erfahren.
async function letzterSync() {
  LETZTER_OFFEN = true;
  try {
    if (PLATTFORM === "browser") {                             // abmelden nur, wenn GitHub (falls verbunden) und die Ablage (falls da) den Stand haben
      const github = await githubSync(true) !== false, netz = KEINE_ABLAGE || !EIGEN ? null : await netzSync();
      // nach dem Lauf neu fragen: Erst dabei kann sich zeigen, dass es keine Ablage gibt (404); ohne Passwort liegt dort nichts zu melden
      const ablage = KEINE_ABLAGE || !EIGEN || syncOk(netz) || !(await api("GET", "/abgleich")).passwort;
      if (github && ablage) await api("POST", "/abgleich/abmelden", {});
    }
    else await api("POST", "/abgleich/jetzt", {});             // gelingt er nicht (keine Verbindung), versucht es die Automatik weiter
  } catch (e) {}
  LETZTER_OFFEN = false;
}
// Web-App: Scheiterte der letzte Sync beim Abschalten (ohne Verbindung), steht im Stand „letzter_offen“; die anderen Fassungen holen ihn in der
// Automatik nach (sync.abmelden_nach), die Web-App beim Start (syncStart, stand) und bei „online“ (netzZurueck) einmal. LETZTER_OFFEN verhindert einen Doppellauf;
// bei offenem Rückgängig wartet es wie der Takt (der letzte Sync verwürfe es), auf GitHub Pages ohne Frage nach der Ablage (wie netzAutomatik).
async function letzterNachholen(stand) {
  if (PLATTFORM !== "browser" || modulAn("abgleich") || LETZTER_OFFEN || rueckId) return;
  KEINE_ABLAGE = KEINE_ABLAGE || aufPages();
  try { if ((stand || await api("GET", "/abgleich")).letzter_offen && !LETZTER_OFFEN) await letzterSync(); } catch (e) { /* ohne Verbindung: beim nächsten Mal */ }
}
// Attribut data-modul für Elemente, die CSS bei abgeschaltetem Modul ausblendet.
const md = n => ` data-modul="${n}"`;
const ART_MODUL = {gleittag: "gleittage", familientag: "familientage", angespart: "angespart", freizeit: "freizeit", krank: "krank", krank_attest: "krank", krank_dienst: "krank", sonderurlaub_tag: "sonderurlaub", kind_krank: "kind_krank", dienstbefreiung_tag: "dienstbefreiung"};
// Ist die Art eines Tages (z. B. Gleittag) bei den eingeschalteten Modulen wählbar?
const artAn = k => !ART_MODUL[k] || modulAn(ART_MODUL[k]);
const SEITE_MODUL = {monat: "monat", woche: "woche", horest: "horest", jahr: "jahr", urlaub: "urlaub", krank: "krank", steuer: "nachweis", export: "export", sicherung: "sicherung", sync: "abgleich", hilfe: "hilfe", monatsnachweis: "monatsnachweis"};
const SONDERTAGE_MODULE = ["sonderurlaub", "kind_krank", "dienstbefreiung", "freizeit"];   // Reiter Sondertage, solange eines davon an ist
// Der Homeoffice-Modus der Regeln: grenze, ohne, kein oder nur.
const hoModus = () => KONFIG.ho_modus || "grenze";
// Gilt die HO-Grenze (Quote, Prognose)?
const mitGrenze = () => hoModus() === "grenze";
const einOrt = () => ({kein: "dst", nur: "ho"})[hoModus()] || "";                 // nur ein Arbeitsort: nichts zu wählen, keine Quote
// Text für die Orte eines Tages, je nach Homeoffice-Modus.
// Mit zwei Orten fällt ein leerer weg („Büro –“ sah wie ein Fehler aus); sind beide leer, bleiben beide mit „–“.
const orteText = (ho, dst) => einOrt() ? `Arbeitszeit ${(einOrt() === "ho" ? ho : dst) || "–"}` : [ho && `HO\u00a0${ho}`, dst && `Büro\u00a0${dst}`].filter(Boolean).join(" · ") || "HO\u00a0– · Büro\u00a0–";   // Ort und Wert je eine Angabe
const ortVersteckt = (ort, wert) => einOrt() && einOrt() !== ort && !wert ? ' data-stil="display:none"' : "";   // ein alter Wert am anderen Ort bleibt sichtbar
// Unsichtbare Ortswahl für den Fall, dass es nur einen Arbeitsort gibt.
const festerOrt = id => `<div class="seg" id="${id}" data-stil="display:none"><button type="button" data-v="${einOrt()}" class="on"></button></div>`;
// ---- Gemeinsame Bausteine (Release 25.11.2026: je Muster eine Quelle). Texte kommen fertig maskiert, die Bausteine maskieren nicht noch einmal.
// Segment-Umschalter: wahl [[Wert, Text]], akt der gewählte Wert. o: id, klasse (zu „seg“), name (data-n), label (aria-label) oder beschriftet (aria-labelledby),
// klick (Name aus AKTIONEN, bekommt den Wert), knopfId (Vorsilbe der Knopf-Ids). Ohne klick trägt jeder Knopf data-v; aria-pressed hält danach GEWAEHLT aktuell.
const segHtml = (wahl, akt, o = {}) => `<div class="seg${o.klasse ? " " + o.klasse : ""}"${o.id ? ` id="${o.id}"` : ""}${o.name ? ` data-n="${o.name}"` : ""} role="group"${o.label ? ` aria-label="${o.label}"` : ""}${o.beschriftet ? ` aria-labelledby="${o.beschriftet}"` : ""}>${wahl.map(([k, t]) => `<button type="button"${o.knopfId ? ` id="${o.knopfId}${k}"` : ""} class="${k === akt ? "on" : ""}" aria-pressed="${k === akt}" ${o.klick ? kl(o.klick, k) : `data-v="${k}"`}>${t}</button>`).join("")}</div>`;
// Wert-Zeile „Name … Wert“ (Karten Woche, Tag, Urlaub, Sondertage, Steuer); klasse färbt den Wert (z. B. „saldo plus“), zeile ist die Klasse der Zeile, id die Kennung der Zeile,
// mehr weitere Attribute der Zeile (z. B. md(…)).
const wertZeile = (name, wert, klasse = "", zeile = "zeile gr", id = "", mehr = "") => `<div class="${zeile}"${id ? ` id="${id}"` : ""}${mehr}><span>${name}</span><b${klasse ? ` class="${klasse}"` : ""}>${wert}</b></div>`;
// Karte mit Titel als Abschnitt (Muster export.js): id ist die Kennung des h2, o.klasse weitere Klassen der Karte, o.mehr weitere Attribute (z. B. md(…)).
const karteMitTitel = (id, titel, inhalt, o = {}) => `<section class="card${o.klasse ? " " + o.klasse : ""}" aria-labelledby="${id}"${o.mehr || ""}><h2 id="${id}">${titel}</h2>${inhalt}</section>`;
// Tabelle in der Hülle .tbl (Jahr, Urlaub, Export, Monatsnachweis): kopf [Text] oder [[Text, Attribute]] als th scope="col", zeilen fertige <tr>-Zeilen;
// o.klasse und o.label (aria-label) der Tabelle, o.huelle weitere Klasse der Hülle, o.nach HTML hinter der Tabelle in der Hülle.
const tabelleHtml = (kopf, zeilen, o = {}) => `<div class="tbl${o.huelle ? " " + o.huelle : ""}"><table${o.klasse ? ` class="${o.klasse}"` : ""}${o.label ? ` aria-label="${o.label}"` : ""}><thead><tr>${kopf.map(k => [].concat(k)).map(([t, a = ""]) => `<th scope="col"${a}>${t}</th>`).join("")}</tr></thead><tbody>${zeilen}</tbody></table>${o.nach || ""}</div>`;
// Karte eines Kontos (Einstellungen „Person“): Titel nach Modul (gleitzeit, freizeit), das Modul blendet die Karte mit aus; inhalt fertiges HTML.
const KONTO_TITEL = {gleitzeit: "Gleitzeit-Konto", freizeit: "Freizeitkonto"};
const kontoKarte = (modul, inhalt) => `<div class="card"${md(modul)}><h2>${KONTO_TITEL[modul]}</h2>${inhalt}</div>`;
// Letzte Eingabe per Tastatur (true) oder Zeiger (false); vor der ersten Eingabe false.
let tastaturZuletzt = false;
addEventListener("keydown", () => { tastaturZuletzt = true; }, true);
addEventListener("pointerdown", () => { tastaturZuletzt = false; }, true);
// Bildschirmtastatur: Am Handy schrumpft das Fenster (Android-App) oder der sichtbare Ausschnitt; die feste untere Leiste säße dann über der Tastatur
// und verdeckte Felder (Abnahme 30.11.2026). Offen gilt sie nur mit Textfeld im Fokus, bei Touch und wenn weniger als TASTATUR_ANTEIL des Bildschirms bleibt.
const TASTATUR_ANTEIL = 0.75;
const TEXTFELD = "input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=button]):not([type=submit]):not([type=file]):not([type=color]), textarea, [contenteditable=true]";
// Ist die Bildschirmtastatur offen? textfeld: ein Textfeld hat den Fokus, hoehe: sichtbare Höhe, bildschirm: Höhe des Bildschirms, touch: Gerät mit Touch.
function tastaturOffen(textfeld, hoehe, bildschirm, touch) {
  return textfeld && touch && hoehe < bildschirm * TASTATUR_ANTEIL;
}
// Schaltet die Klasse „tastatur-offen“ am body bei Fokuswechsel und Größenänderung (die Leiste blendet das Stilblatt dann aus).
function tastaturBeobachten() {
  const pruefen = () => document.body.classList.toggle("tastatur-offen", tastaturOffen(!!document.activeElement?.matches?.(TEXTFELD),
    window.visualViewport?.height ?? innerHeight, screen.height, navigator.maxTouchPoints > 0));
  for (const e of ["focusin", "focusout"]) document.addEventListener(e, () => setTimeout(pruefen));   // focusout: der Fokus steht erst danach fest
  addEventListener("resize", pruefen);
  window.visualViewport?.addEventListener("resize", pruefen);
}
// Fokus auf eine Überschrift (tabindex=-1) nach einem Wechsel, damit der Screenreader sie ansagt; o wie bei focus() (z. B. preventScroll).
// Den Rahmen zeigt sie nur nach einer Tastatureingabe: ohne Eingabe (App-Start, „Neu in dieser Version“) setzte Chrome sonst :focus-visible.
function ueberschriftFokus(h, o = {}) { h?.focus({...o, focusVisible: tastaturZuletzt}); }
// Leer-Zustand einer Liste oder Karte („Keine.“, „Noch nichts geplant.“); tag p, wo er in einem Absatz-Fluss steht.
const leerHtml = (text, tag = "div") => `<${tag} class="leer">${text}</${tag}>`;
// Zeitraum ganz vor dem Erfassungsbeginn (GET /jahr, /urlaub, /krank, /steuer, /monat, /woche, Feld vor_erfassung_ab als JJJJ-MM-TT): Jahr, Urlaub, Sondertage,
// Krank und Steuer zeigen nur diesen Satz statt Zahlen und Konten; Monat und Woche zeigen ihn über den Tagen (zum Nachtragen) statt der Kennzahlen.
const VOR_ERFASSUNG_SATZ = "Vor dem Erfassungsbeginn ({datum}) – hier gibt es noch nichts zu zählen.";
const vorErfassungHtml = ab => leerHtml(esc(VOR_ERFASSUNG_SATZ.replace("{datum}", de(ab))));
// Auswahl mit Etikett und Knopf zum laufenden Zeitraum (Export): werte [[Wert, Text]], wechsel der Name aus WECHSEL, heute das kl(…) des Knopfs, was der Zeitraum
// („aktueller Monat“; groß geschrieben die Aufschrift, UX-Prüfung 05.12.2026: zweimal „Heute“ war nicht zu unterscheiden), mehr weitere Attribute des Felds.
const auswahlHeute = (id, etikett, werte, gewaehlt, wechsel, heute, was, mehr = "") => `<label for="${id}">${esc(etikett)}</label><div class="feld-heute"><select id="${id}" data-wechsel="${wechsel}"${mehr}>${werte.map(([w, t]) => `<option value="${w}"${w === gewaehlt ? " selected" : ""}>${esc(t)}</option>`).join("")}</select><button type="button" class="heute-knopf" ${heute}>${esc(was.charAt(0).toUpperCase() + was.slice(1))}</button></div>`;
// Zeile unter „Ist-Zeit“: die bei „Krank im Dienst“ aufgefüllte Zeit, nur wenn es welche gibt (U2); m: Monat oder Jahr als {summe, text}, auf Jahr mit summe = gesamt.
const auffuellZeile = m => (m.summe.aufgefuellt_min > 0 ? `<br>davon Krank im Dienst aufgefüllt ${esc(m.text.aufgefuellt)}` : "")
  + (m.summe.befreit_min > 0 ? `<br>davon ${BEFREIT_NAME} ${esc(m.text.befreit)}` : "");   // stundenweise Dienstbefreiung zählt im Ist, nicht in der Quote
const BEFREIT_NAME = "Dienstbefreiung";                // Wortwahl der stundenweisen Dienstbefreiung in Zeile, Formular, Monat und Jahr
// Quote-Kopf (Monat, Jahr, Kacheln „Quote Monat“ und „Quote Jahr“): Ring links, rechts Titel, Werte und ein Zusatz (Marke); ohne Ring (ein Ort, Jahr ohne Prognose) nur der Text. grenze: HO-Grenze des Zeitraums aus der Antwort (Prognose), fehlt sie, die heutige.
// Passt der Text nicht daneben (schmale Kachel, große Schrift), rückt er unter den Ring (.hero bricht um).
const quoteKopfHtml = (q, quote, rot, titel, werte, zusatz = "", mitRing = true, grenze = undefined) => `<div class="hero">${mitRing ? ring(q, quote, rot, grenze) : ""}<div class="txt">${titel}${werte}${zusatz}</div></div>`;
// Aktionen des Kopfs ‹ Titel ›: Tag, Woche und Monat teilen ein Datum (zeitnavi.js), der Spielraum blättert nur Monate (jahr, monat).
const KOPF_ZEIT = {blaettern: r => kl("zeitBlaettern", r), heute: "zeitHeute", datum: "zeitKalenderDatum", kuerzel: "T"};
const KOPF_SPIELRAUM = {blaettern: r => kl("monatBlaettern", r, false), heute: "zuHeute", datum: "monatDatum", kuerzel: "T"};
// Namen der Knöpfe je Einheit (zurück, vor, Kalender) und die Klasse der Überschrift.
const KOPF_NAMEN = {tag: ["Vorheriger Tag", "Nächster Tag", "Tag", ""], woche: ["Vorherige Woche", "Nächste Woche", "Woche", "kw-kopf"], monat: ["Vorheriger Monat", "Nächster Monat", "Monat", ""]};
// Kopf ‹ Titel › mit Kalender und „Heute“ (Tag, Woche, Monat, Spielraum): titel fertiges HTML, kalId Id des Datumsfelds, wert sein Datum (ISO), a die Aktionen
// (a.kuerzel: Taste für „Heute“ nur dort, wo sie wirkt, zeitTaste und anlauf.js; U14 nur in title und aria-keyshortcuts).
const kopfHtml = (einheit, titel, kalId, wert, a = KOPF_ZEIT) => { const [zurueck, vor, kal, klasse] = KOPF_NAMEN[einheit]; return `<div class="kopf"><button ${a.blaettern(-1)} aria-label="${zurueck}">‹</button><h2${klasse ? ` class="${klasse}"` : ""}>${titel}</h2>
    <div class="kopf-rechts"><span class="kal-wahl"><button type="button" ${kl("zeitKalender", "#" + kalId)} aria-label="${kal} im Kalender wählen">${sym("monat")}</button><input id="${kalId}" type="date" value="${wert}" ${ZEIT_KAL_GRENZEN} data-wechsel="${a.datum}" data-navigation tabindex="-1" aria-hidden="true"></span><button class="heute-knopf" ${kl(a.heute)}${a.kuerzel ? ` title="Zu heute springen (${a.kuerzel})" aria-keyshortcuts="${a.kuerzel}"` : ""}>Heute</button><button ${a.blaettern(1)} aria-label="${vor}">›</button></div></div>`; };
// Ist eine Seite abgeschaltet (Modus, Modul oder in dieser Fassung ohne Sync)?
const navWeg = n => (n === "horest" && !mitGrenze()) || (n === "steuer" && hoModus() === "kein") || !modulAn(SEITE_MODUL[n] || "") || (n === "sync" && !MIT_SYNC.includes(PLATTFORM)) || (n === "sondertage" && !SONDERTAGE_MODULE.some(modulAn));
// Blendet ganz abgeschaltete Bereiche in Seitenleiste und Tableiste aus und setzt ihre Namen (hängen an Homeoffice-Modus und Modulen).
function navAnpassen() {
  document.body.dataset.ohne = (KONFIG.module_aus || []).join(" ");
  stempelAnzeige();                                                   // Symbol und Beschriftung der Stempel-Taste
  document.querySelectorAll("#seitennav a[data-t], #nav a[data-t]").forEach(a => { a.style.display = bereichWeg(a.dataset.t) ? "none" : ""; navBeschriften(a); });
  navPasst();
}

// Knopf sperren, bis seine Aktion fertig ist: Ein Doppeltipp (Kommen, Speichern, Eintragen) schickte sonst alles zweimal.
// Nicht über disabled: Der Fokus spränge sonst an den Seitenanfang (Tastatur, Screenreader).
function sperren(knopf, ergebnis) {
  if (!(ergebnis instanceof Promise)) return ergebnis;
  knopf.setAttribute("aria-busy", "true"); knopf.setAttribute("aria-disabled", "true");
  // Gibt den Knopf wieder frei, wenn seine Aktion fertig oder fehlgeschlagen ist.
  const frei = () => { knopf.removeAttribute("aria-busy"); knopf.removeAttribute("aria-disabled"); };
  ergebnis.then(frei, frei);
  return ergebnis;
}
// Ist der Knopf gerade gesperrt, weil seine Aktion noch läuft?
const beschaeftigt = knopf => knopf.getAttribute("aria-busy") === "true";
// Verpackt einen Klick-Handler so, dass ein zweiter Tipp während der Aktion ignoriert wird.
const gesperrt = f => ev => beschaeftigt(ev.currentTarget) ? undefined : sperren(ev.currentTarget, f(ev));
// Meldung, die ein Neuladen übersteht (nach Wiederherstellen und Zurücksetzen lädt die Seite neu)
function nachDemLaden(text) { try { sessionStorage.setItem(EIGEN + "ho_meldung", text); } catch (e) {} location.reload(); }
// Im Monat nur als Knopf zum Aufklappen (die volle Ansicht steht unter HO-Spielraum); offen bleibt offen, auch nach dem Neuzeichnen.
let jpOffen = false;
// Luft unter der Kennzahlen-Spalte bis zum Fensterrand.
const KLEBE_LUFT = 12;
// Kennzahlen-Spalte am breiten Rechner: klebt nur, wenn sie schon an ihrer Stelle ganz ins Fenster passt (Stempeluhr und Monats-PDF ohne Rollen sichtbar);
// sonst rollt sie mit der Seite, eine höhere klebende Spalte ließe ihr Ende bis zum Ende der Liste unerreichbar.
function monatKlebt() {
  const g = document.querySelector("#inhalt .monat-grid"), l = g?.querySelector(".links");
  if (!l) return;
  const vorher = getComputedStyle(l).position === "sticky", klebt = g.getBoundingClientRect().top + scrollY + l.offsetHeight + KLEBE_LUFT <= innerHeight;
  l.classList.toggle("klebt", klebt);
  if (vorher && !klebt) l.querySelector("details.jp-auf")?.scrollIntoView({block: "nearest"});   // die klebende Spalte springt an ihre Stelle zurück: das gerade Aufgeklappte bleibt im Bild (schmal klebt sie nie, monat.css)
}
// Zum aktuellen Monat (bzw. Jahr) springen und den heutigen Tag in die Mitte holen
function zuHeute() {
  jahr = heute.getFullYear(); monat = heute.getMonth() + 1;
  const seite = location.hash.replace(/^#\/?/, "").split("/")[0];
  if (seite === "monat" || seite === "") {
    window.scrollHeute = true;                    // nur seiteMonat liest das Zeichen; sonst bliebe es für das nächste Öffnen des Monats stehen
    const ziel = `#/monat/${jahr}/${monat}`;
    if (location.hash === ziel) zeigen(); else location.hash = ziel;
  } else zeigen();
}
// ---- Krank, Homeoffice-Übersicht
// ---- Regeln (für alle Jahre): Bundesland, freie Tage, Faschingsdienstag, HO-Grenze, Gleit- und Familientage
const BUNDESLAENDER = {BW: "Baden-Württemberg", BY: "Bayern", BE: "Berlin", BB: "Brandenburg", HB: "Bremen", HH: "Hamburg", HE: "Hessen", MV: "Mecklenburg-Vorpommern",
  NI: "Niedersachsen", NW: "Nordrhein-Westfalen", RP: "Rheinland-Pfalz", SL: "Saarland", SN: "Sachsen", ST: "Sachsen-Anhalt", SH: "Schleswig-Holstein", TH: "Thüringen"};
// Sprungziele aus Antworten des Dienstes (Zu tun, Daten prüfen): nur Seiten der App, nie Skript-Links oder fremde Adressen
const ZUTUN_RELEASE = "https://github.com/davidsaluda/zeiterfassung-app/releases/latest";   // einzige fremde Adresse (update.RELEASE_SEITE), nur als Link
// „Jetzt aktualisieren“ (06.12.2026): die Datei der Windows- bzw. Android-App oder des Servers (Docker, nur Admins) im neuesten Release (update.DOWNLOAD), nur als Link
const ZUTUN_RELEASE_DATEIEN = [ZUTUN_RELEASE + "/download/Zeiterfassung-Windows.zip", ZUTUN_RELEASE + "/download/Zeiterfassung-Android.apk", ZUTUN_RELEASE + "/download/Zeiterfassung-Server-Docker.zip"];
const ZUTUN_ZIEL = /^#\/[\w\/-]*$/;
const WIKI = "https://github.com/davidsaluda/zeiterfassung-app/wiki";   // Anleitung mit Bildern; nur ein Link (neues Fenster), die App lädt von dort nichts (Hilfe und Zu tun)
const ISSUES = "https://github.com/davidsaluda/zeiterfassung-app/issues";   // Fehler melden (Hilfe, nur Android); nur ein Link (neues Fenster), die App lädt von dort nichts
const QUELLTEXT = "https://github.com/davidsaluda/zeiterfassung";   // öffentlicher Quelltext (Source Available, PolyForm Noncommercial), Hilfe „Über diese App“; nur ein Link (neues Fenster), die App lädt von dort nichts
// Link ins Wiki (neues Fenster, nur angeklickt), seite leer für die Startseite oder "/Seite#abschnitt"; mehr: weitere Attribute (feste Namen).
const wikiLink = (text, seite = "", mehr = "") => `<a href="${WIKI}${seite}" target="_blank" rel="noopener"${mehr}>${text}</a>`;
// Grenzen der Karte „Zu tun“, bis die Regeln eigene Werte haben (wie die Voreinstellung im Rechenkern). Die Sicherungs-Grenze liefert der Rechenkern immer als wirksame Zahl.
const zutunSicherungTage = k => k.zutun_sicherung_tage;
const zutunSaldoGrenze = k => k.zutun_saldo_grenze ?? 40;
// Gleitzeit-Grenze im Minus (Regel zutun_saldo_minus, 0 = kein Hinweis), Spiegel zu zutunSaldoGrenze; ohne Wert wie Plus. Für Regeln und Hilfe.
const zutunSaldoMinus = k => k.zutun_saldo_minus ?? zutunSaldoGrenze(k);
// ---- Zentrale Behandlung von Klicks und Änderungen (ersetzt onclick/onchange im HTML)
function monatBlaettern(richtung, mitAdresse) { monatWechsel(richtung); if (mitAdresse) location.hash = "#/monat/" + jahr + "/" + monat; else zeigen(); }
// Kalender des Geräts öffnen. Am Rechner über showPicker(); am Tippgerät (iPhone: weder showPicker() noch click() öffnen dort etwas)
// liegt das unsichtbare Datumsfeld selbst über dem Knopf und nimmt das Tippen an (grundlage.css, .kal-wahl).
function kalenderOeffnen(feld) { const k = $(feld); try { k.showPicker(); } catch (e) { k.focus(); k.click(); } }
// Beliebigen Tag im Kalender gewählt: zu seinem Monat springen.
function monatDatum(iso) {
  if (!iso) return;
  jahr = +iso.slice(0, 4); monat = +iso.slice(5, 7);
  if ((location.hash.replace(/^#\/?/, "").split("/")[0] || "monat") === "monat") location.hash = "#/monat/" + jahr + "/" + monat; else zeigen();
}
