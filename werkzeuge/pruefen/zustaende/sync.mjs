// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite sync (Synchronisieren) für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {ABGEGLICHEN, SYNC_ALS, EINGERICHTET, PASSWORT, PW} from "./gemeinsam.mjs";

export const LEER_PASSWORT = [
  ["leer/sync-passwort-zu-kurz", "sync", `__f("#sync-pw1", "kurz"); __f("#sync-pw2", "kurz"); __k("Passwort festlegen"); await __ruhig();
    if (document.activeElement !== document.querySelector("#sync-pw1")) throw new Error("Fokus nach dem Fehler nicht im Passwortfeld");`],
  ["leer/sync-passwort-gesetzt", "sync", `__f("#sync-pw1", "${PW}"); __f("#sync-pw2", "${PW}"); __k("Passwort festlegen");`, {fokus: true}],
  // Mit Passwort gleicht der Dienst nach einiger Zeit selbst ab: Stand „Noch nicht synchronisiert“ vor dem Bild selbst festlegen (Fund 16.12.2026)
  ["leer/sync-passwort-feld-fokus", "sync", `${SYNC_ALS({letzter: null})} await __ruhig(); document.querySelector("#sync-pw").focus();`, {fokus: true, vorher: PASSWORT}],
  ["leer/sync-passwort-neu-offen", "sync", `${SYNC_ALS({letzter: null})} await __ruhig(); __k("Passwort neu festlegen");`, {vorher: PASSWORT}],
  ["leer/sync-passwort-neu-zu-kurz", "sync", `${SYNC_ALS({letzter: null})} await __ruhig(); __k("Passwort neu festlegen"); __f("#sync-pw1", "kurz"); __f("#sync-pw2", "kurz"); __k("Neues Passwort festlegen");`, {vorher: PASSWORT}],
  ["leer/sync-abgeglichen", "sync", `__k("Jetzt synchronisieren");`, {vorher: PASSWORT}],
  // Server (Docker): mit Passwort ist die Automatik ab Werk schon an; nur einschalten, nicht umschalten
  ["leer/sync-automatisch-an", "sync", `if (!document.querySelector("[data-wechsel=syncAuto]").checked) { document.querySelector("[data-wechsel=syncAuto]").click(); await __ruhig(); }
    if (!document.querySelector("[data-wechsel=syncAuto]").checked) throw new Error("Automatik nicht an");`, {vorher: ABGEGLICHEN}],
  // U10 (10.12.2026): eingerichtet oben die Statuszeile mit Ampel (Zeichen und Wort) und „Jetzt synchronisieren“; Wege und übrige Speicherorte im Aufklapper,
  // der eingerichtete Speicherort (hier GitHub) gleich unter der Hauptkarte; letzter Lauf vor mehr als einem Tag: Datum statt „vor …“ (Bild bleibt gleich)
  ["leer/sync-status-andere-offen", "sync", `document.querySelector("#sync-andere summary").click(); await __ruhig();
    if (!document.querySelector("#sync-andere[open]")?.innerText.includes("So synchronisiert diese Fassung")) throw new Error("Wege im Aufklapper fehlen");
    document.querySelector("#sync-andere").scrollIntoView({block: "start"});`, {vorher: ABGEGLICHEN}],
  ["leer/sync-status-rot", "sync", `${SYNC_ALS({letzter: {ok: false, zeit: "2026-11-01T07:00:00", geraete: 1, uebernommen: 0, fehler: "Ordner nicht erreichbar"}})} await __ruhig();
    if (!document.querySelector("#sync-status .sync-ampel.rot") || !document.querySelector("#sync-status").innerText.includes("Bitte prüfen")) throw new Error("Rote Ampel mit Wort fehlt");`, {vorher: ABGEGLICHEN}],
  ["leer/sync-status-aktiv-oben", "sync", `${SYNC_ALS({plattform: "desktop", github: {repo: "konto/sync", privat: true}, ordner: "", letzter: {ok: true, zeit: "2026-11-01T07:00:00", geraete: 2, uebernommen: 0}})} await __ruhig();
    const k = [...document.querySelectorAll("#sync-karte > .card > h2")].map(h => h.textContent);
    if (!document.querySelector("#sync-status .sync-ampel.alt") || !document.querySelector("#sync-status").innerText.includes("Länger nicht synchronisiert")) throw new Error("Ampel „Länger nicht synchronisiert“ fehlt");
    if (k[1] !== "GitHub als Speicherort" || document.querySelectorAll("#sync-andere .card h2").length < 3) throw new Error("Eingerichteter Speicherort nicht oben: " + k.join("|"));`, {vorher: ABGEGLICHEN}],
];
const DESKTOP = {plattform: "desktop", ziel: {eingerichtet: false, art: ""}, github: null};
// Vorgetäuschte Android-Hülle ohne das Recht „Geräte in der Nähe“; die Rückfrage lehnt ab.
const LOKALES_NETZ_GESPERRT = "window.ZeiterfassungHuelle = {lokalesNetzFrei: () => false, lokalesNetzFragen() { lokalesNetzAntwort(false); }, einstellungenOeffnen() {}};";
// Text des Dienstes bei einer Server-Adresse ohne http(s) (routen_sync.py)
const SERVER_ADRESSE_FALSCH = "Adresse des eigenen Servers: so wie im Browser, zum Beispiel https://zeiterfassung.example oder mit IP und Port wie http://192.0.2.10:8099";
export const LEER_SERVER = [
  ["leer/sync-desktop-wolke", "sync", `${SYNC_ALS({plattform: "desktop", ziel: {eingerichtet: false, art: ""}, server: "https://zeit.example.org", github: null, server_anmeldung: {angemeldet: true, geraet: "Windows Arbeitsrechner", fehler: ""}})} if (document.querySelector("#sync-symbol").hidden) throw new Error("Wolke fehlt am Desktop mit eigenem Server");`, {vorher: EINGERICHTET}],
  ["leer/sync-server-anmeldung", "sync", `${SYNC_ALS({plattform: "desktop", ziel: {eingerichtet: false, art: ""}, server: "https://zeit.example.org", github: null, server_anmeldung: {angemeldet: false, geraet: "", fehler: "anmeldung"}})}`, {vorher: EINGERICHTET}],
  ["leer/sync-server-abgemeldet", "sync", `${SYNC_ALS({plattform: "android", server: "https://zeit.example.org", github: null, server_anmeldung: {angemeldet: false, geraet: "", fehler: "geraet-ungueltig"}})}`, {vorher: EINGERICHTET}],
  // Android 17 ohne das Recht „Geräte in der Nähe“ (Zielstufe 37), Server im eigenen Netz: Die Hauptkarte nennt es und bietet „Erlauben“. Die Hülle ist vorgetäuscht und lehnt ab.
  // Name ohne Punkt gilt als eigenes Netz (sync.js EIGENES_NETZ_NAME) und trifft die Sperrlisten der Weitergabe nicht (keine private IP, kein Heimnetz-Name).
  ["leer/sync-server-lokales-netz-android", "sync", `${LOKALES_NETZ_GESPERRT}
    ${SYNC_ALS({plattform: "android", server: "http://zeiterfassung:8080", github: null, server_anmeldung: {angemeldet: true, geraet: "Android-App Pixel 6", fehler: ""}})} await __ruhig();
    if (!document.querySelector("#sync-meldung").innerText.includes("Geräte in der Nähe")) throw new Error("Hinweis auf das Recht für das eigene Netz fehlt");
    if (document.querySelectorAll("[data-klick=lokalesNetzErlauben]").length !== 1) throw new Error("Knopf „Erlauben“ fehlt oder steht doppelt");
    document.querySelector("#sync-meldung").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  // Gegenfall: gleiche Hülle ohne das Recht, Server mit öffentlicher Adresse. Dorthin sperrt Android nichts, also weder Hinweis noch „Erlauben“.
  ["leer/sync-server-lokales-netz-oeffentlich", "sync", `${LOKALES_NETZ_GESPERRT}
    ${SYNC_ALS({plattform: "android", server: "https://zeit.example.org", github: null, server_anmeldung: {angemeldet: true, geraet: "Android-App Pixel 6", fehler: ""}})} await __ruhig();
    if (document.querySelector("#sync-meldung").innerText.includes("Geräte in der Nähe")) throw new Error("Hinweis auf das Recht für das eigene Netz bei öffentlicher Adresse");
    if (document.querySelectorAll("[data-klick=lokalesNetzErlauben]").length !== 0) throw new Error("Knopf „Erlauben“ bei öffentlicher Adresse");
    document.querySelector("#sync-meldung").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  // Split-DNS: Der öffentliche Name zeigt zu Hause auf eine private Adresse, Android 17 sperrt den Lauf ohne das Recht. Nach dem gescheiterten Lauf
  // nennt die Hauptkarte das Recht und bietet „Erlauben“, obwohl die Adresse öffentlich aussieht.
  ["leer/sync-server-lokales-netz-fehlgeschlagen", "sync", `${LOKALES_NETZ_GESPERRT}
    ${SYNC_ALS({plattform: "android", server: "https://zeit.example.org", github: null, server_anmeldung: {angemeldet: true, geraet: "Android-App Pixel 6", fehler: ""},
      letzter: {ok: false, zeit: "2026-11-18T10:00:00", fehler: "Der Server ist gerade nicht erreichbar. Bitte später noch einmal versuchen."},
      fehler_ziele: [{ziel: "netz", zeit: "2026-11-18T10:00:00", wiederholen: false}]})} await __ruhig();
    if (!document.querySelector("#sync-meldung").innerText.includes("Geräte in der Nähe")) throw new Error("Hinweis auf das Recht nach gescheitertem Lauf fehlt");
    if (document.querySelectorAll("[data-klick=lokalesNetzErlauben]").length !== 1) throw new Error("Knopf „Erlauben“ fehlt oder steht doppelt");
    document.querySelector("#sync-meldung").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  // Speichern der Server-Adresse scheitert (Nacharbeit P1): Fehler in der Karte, Fokus im Adressfeld, die Eingabe bleibt. Die Ablehnung ist vorgetäuscht.
  ["leer/sync-server-fehler", "sync", `${SYNC_ALS({plattform: "desktop"})} await __ruhig(); const vorher = api;
    api = async (m, p, b) => { if (m === "PUT") throw Object.assign(new Error(${JSON.stringify(SERVER_ADRESSE_FALSCH)}), {status: 400}); return vorher(m, p, b); };
    __f("#sync-server", "zeiterfassung"); __k("Adresse speichern"); await __ruhig(); api = vorher;
    if (!document.querySelector("#sync-srv-meldung .fehler")) throw new Error("Meldung in der Server-Karte fehlt");
    if (document.activeElement !== document.querySelector("#sync-server")) throw new Error("Fokus nach dem Fehler nicht im Adressfeld");
    if (document.querySelector("#sync-server").value !== "zeiterfassung") throw new Error("Eingabe verloren");`, {vorher: EINGERICHTET}],
];
// Hinweise der Karte (Runde 2.6): Pausiert (U24), Satz zum Netz bei eingeschalteter Freigabe (6.4), Rückfrage bei 409 (U25), übersprungene Änderungen (U1).
// Die Antworten des Dienstes sind vorgetäuscht (SYNC_ALS, Attrappe für das Koppeln); gespeichert wird nichts.
// Text der Ablage bei 403 (sicherung.ABLAGE_NACHWEIS)
const ABLAGE_NACHWEIS = "Der Speicherort nimmt die Datei dieses Geräts nur an, wenn es das Passwort kennt, das dort festgelegt ist. Bitte hier einmal das Passwort eingeben (dasselbe wie dort).";
// Text der Ablage ohne Sync-Passwort am Server (sicherung.ABLAGE_OHNE_PASSWORT) und Hinweis beim Speichern der Adresse (ziele.SERVER_OHNE_SYNC_PASSWORT)
const ABLAGE_OHNE_PASSWORT = "Der Server nimmt Sync-Dateien erst an, wenn dort ein Sync-Passwort festgelegt ist. Bitte in der Zeiterfassung auf dem Server unter Synchronisieren das Passwort festlegen (dasselbe wie hier).";
const SERVER_OHNE_SYNC_PASSWORT = "Gespeichert. Auf dem Server ist aber noch kein Sync-Passwort festgelegt: Bitte dort in der Zeiterfassung unter Synchronisieren dasselbe Passwort festlegen wie hier.";
// „Jetzt synchronisieren“ mit vorgetäuschtem Ergebnis letzter (der echte Lauf im Prüf-Dienst läuft, nur seine Antwort wird ersetzt)
const JETZT_ALS = letzter => `const vorJetzt = api; api = async (m, p, b) => { const a = await vorJetzt(m, p, b); return m === "POST" && p === "/abgleich/jetzt" ? {...a, letzter: {...a.letzter, ...${JSON.stringify(letzter)}}} : a; };
    __k("Jetzt synchronisieren"); await __ruhig(); api = vorJetzt;`;
const KOPPELN_409 = "Dieses Gerät synchronisiert schon mit deinem eigenen Server. Koppeln würde diese Verbindung samt Anmeldung ersetzen. Leere erst die Adresse des eigenen Servers oder kopple trotzdem.";
// Liste der anderen Geräte (22.11.2026): ein veraltetes (Neuinstallation, ältere App ohne Angaben) und ein aktuelles, dazu die Rückfrage vor dem Entfernen.
// Seit 01.12.2026 mit Angaben aus der Sync-Datei: eigener Name, Fassung, Gerät grob; dieses Gerät als Web-App ohne eigenen Namen (Vorgabe), ein langer Name (40 Zeichen)
const LANGER_NAME = "Arbeitsrechner im Büro, zweiter Stock li";
const ANDERE_ZAHL = 3;
const ANDERE = {andere_geraete: [
  {name: "abgleich-a1b2c30000000000.zsich", kurz: "a1b2c3", erstellt: "2026-09-01T10:00:00", app: "20260901.1000", abgemeldet: false, veraltet: true, eigener_name: "", fassung: "", modell: "", alt: true},
  {name: "abgleich-d4e5f60000000000.zsich", kurz: "d4e5f6", erstellt: "2026-11-18T08:30:00", app: "20261122.1619", abgemeldet: false, veraltet: false, eigener_name: "Diensthandy", fassung: "android", modell: "Google Pixel 8", alt: false},
  {name: "abgleich-0d0e0f0000000000.zsich", kurz: "0d0e0f", erstellt: "2026-11-29T07:10:00", app: "20261130.1200", abgemeldet: false, veraltet: false, eigener_name: LANGER_NAME, fassung: "desktop", modell: "Windows", alt: false}],
  dieses_geraet: {name: "abgleich-1234567890abcdef.zsich", kurz: "123456", eigener_name: "", fassung: "browser", modell: "Safari · iPhone", name_max: 40},
  geraete_aktiv: ANDERE_ZAHL + 1};   // wie der Server (sync.zaehlen): die drei anderen und dieses; sonst nannte die Statuszeile „1 Gerät“ neben vier Geräten (Sichtung 10.12.2026)
// Der letzte Lauf hat die drei anderen Geräte gelesen (Zeit und Ergebnis bleiben die des Prüf-Dienstes); vor SYNC_ALS, das danach zeichnet
const ANDERE_GELESEN = `const vorAndere = api; api = async (m, p, b) => { const a = await vorAndere(m, p, b); return m === "GET" && p === "/abgleich" && a?.letzter ? {...a, letzter: {...a.letzter, geraete: ${ANDERE_ZAHL}}} : a; };`;
const ANDERE_STATUS = `const zeile = document.querySelector("#sync-status small")?.textContent || "";
    if (!zeile.includes("4 Geräte · 3 andere Geräte gelesen")) throw new Error("Statuszeile zählt nicht wie die Liste: " + zeile);`;
const GITHUB = {repo: "konto/zeiterfassung-daten", privat: true};
const KONFLIKT = {titel: "Mi 18.11.2026", art: "tag", schluessel: "2026-11-18", neuer: "dort",
  hier: {text: "Homeoffice 08:00–16:30", zeit: "2026-11-18T16:35:00"}, dort: {text: "Büro 07:45–16:15", zeit: "2026-11-18T17:02:00"}};
// Web-Sync (16.12.2026): „Jetzt synchronisieren“ nennt das Ergebnis (Bedienung 3); abgelaufene Anmeldung beim Server (H2, in der Web-App vom eigenen Server):
// Text, Link „Anmelden“ und rote Wolke. Die Abweisung ist vorgetäuscht (ABLAGE_FEHLER), gespeichert wird nichts.
export const LEER_WEBSYNC = [
  ["leer/sync-ergebnis", "sync", `__k("Jetzt synchronisieren"); await __ruhig(); const t = document.querySelector("#sync-meldung")?.innerText || "";
    if (!/Synchronisiert\\. (Nichts Neues|.* übernommen)\\./.test(t)) throw new Error("Ergebnis fehlt: " + t);`, {vorher: ABGEGLICHEN}],
  ["leer/sync-anmeldung-abgelaufen", "sync", `ABLAGE_FEHLER = ABLAGE_ANMELDUNG; await zeigen(); await syncSymbolLaden(); await __ruhig();
    if (!document.querySelector("#sync-karte").innerText.includes(ABLAGE_ANMELDUNG)) throw new Error("Text der abgelaufenen Anmeldung fehlt");
    if (!document.querySelector('#sync-karte a[href="../"]')) throw new Error("Link „Anmelden“ fehlt");
    if (!document.querySelector("#sync-symbol.sync-rot")) throw new Error("Wolke nicht rot");`, {vorher: ABGEGLICHEN}],
];
export const LEER_HINWEISE = [
  ["leer/sync-andere-geraete", "sync", `${ANDERE_GELESEN} ${SYNC_ALS(ANDERE)} await __ruhig(); ${ANDERE_STATUS}
    if (document.querySelectorAll("[data-klick=syncGeraetEntfernen]").length !== 3) throw new Error("Liste der anderen Geräte fehlt");
    const text = document.querySelector("#sync-karte").innerText;
    for (const t of ["Gerät mit älterer App-Version", "Diensthandy", "Android-App · Google Pixel 8", ${JSON.stringify("Arbeitsrechner im Büro")}, "Windows-App · Windows", "Kennung d4e5f6", "Web-App · Safari · iPhone · dieses Gerät"])
      if (!text.includes(t)) throw new Error("Angabe fehlt in der Liste: " + t);
    if (!document.querySelector("#sync-karte").innerText.includes("seit über 30\u00a0Tagen")) throw new Error("Hinweis veraltet fehlt");`, {vorher: EINGERICHTET}],
  ["leer/sync-geraet-entfernen-rueckfrage", "sync", `${ANDERE_GELESEN} ${SYNC_ALS(ANDERE)} await __ruhig();
    document.querySelectorAll("[data-klick=syncGeraetEntfernen]")[1].click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Gerät entfernen")) throw new Error("Rückfrage vor dem Entfernen fehlt");
    if (!document.querySelector("#blatt.auf h3")?.textContent.includes("„Diensthandy“")) throw new Error("Rückfrage nennt den Namen des Geräts nicht");`, {fokus: true, vorher: EINGERICHTET}],
  // Für die Bilder im Wiki (werkzeuge/bauen/wiki_bilder.py): mit GitHub verbunden, ein Konflikt zum Entscheiden
  ["leer/sync-github-verbunden", "sync", `${SYNC_ALS({github: GITHUB})} await __ruhig();
    if (!document.querySelector("#sync-karte").innerText.includes("privates Repo")) throw new Error("Verbindung mit GitHub fehlt");`, {vorher: EINGERICHTET}],
  ["leer/sync-konflikt", "sync", `${SYNC_ALS({konflikte: [KONFLIKT]})} await __ruhig();
    if (!document.querySelector("#sync-karte .konflikt")) throw new Error("Konflikt fehlt");`, {vorher: EINGERICHTET}],
  ["leer/sync-freigabe-pausiert", "sync", `${SYNC_ALS({...DESKTOP, freigabe: false, freigabe_pausiert: true, freigabe_adressen: []})} await __ruhig();
    if (!document.querySelector("#sync-karte").innerText.includes("Pausiert: Der Speicherort ist gerade zu.")) throw new Error("Hinweis „Pausiert“ fehlt");`, {vorher: EINGERICHTET}],
  ["leer/sync-freigabe-an", "sync", `${SYNC_ALS({...DESKTOP, freigabe: true, freigabe_adressen: ["192.0.2.10:8793"]})} await __ruhig();
    if (!document.querySelector("#sync-karte").innerText.includes("nur in diesem Netz und ohne Anmeldung")) throw new Error("Satz zum Netz fehlt");`, {vorher: EINGERICHTET}],
  ["leer/sync-koppeln-rueckfrage", "sync", `${SYNC_ALS({...DESKTOP, server: "https://zeit.example.org"})} await __ruhig();
    const vorgetaeuscht = api; api = async (m, p, b) => { if (p === "/abgleich/koppeln/annehmen") { const e = new Error(${JSON.stringify(KOPPELN_409)}); e.status = 409; throw e; } return vorgetaeuscht(m, p, b); };
    __f("#sync-code", "ABCD-EFGH-JKLM-NPQR"); __k("Koppeln"); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Gerät trotzdem koppeln")) throw new Error("Rückfrage bei 409 fehlt");`, {fokus: true, vorher: EINGERICHTET}],
  ["leer/sync-uebersprungen", "sync", `${SYNC_ALS({letzter: {ok: true, zeit: "2026-11-18T10:00:00", geraete: 1, uebernommen: 3, uebersprungen: 2}})} await __ruhig();
    if (!document.querySelector("#sync-karte").innerText.includes("2 Änderungen eines anderen Geräts nicht übernommen")) throw new Error("Hinweis übersprungene Änderungen fehlt");`, {vorher: EINGERICHTET}],
  // Audit 2, Runde 2: Der Ordner synchronisierte zuletzt, GitHub schlug davor fehl (fehler_ziele): Wolke rot, die Karte nennt GitHub
  ["leer/sync-fehler-je-ziel", "sync", `${SYNC_ALS({github: GITHUB, letzter: {ok: true, zeit: "2026-11-18T10:00:00", geraete: 1, uebernommen: 0, uebersprungen: 0},
    fehler_ziele: [{ziel: "github", zeit: "2026-11-18T09:55:00", wiederholen: false}], fehler_text: "Das letzte Synchronisieren mit GitHub ist fehlgeschlagen."})} await __ruhig();
    if (!document.querySelector("#sync-karte .fehler")?.textContent.includes("mit GitHub ist fehlgeschlagen")) throw new Error("Ziel GitHub fehlt in der Karte");
    if (!document.querySelector("#sync-symbol").classList.contains("sync-rot")) throw new Error("Wolke nicht rot");`, {vorher: EINGERICHTET}],
  // Web-App ohne Server: Die Ablage hat die eigene Datei abgewiesen (403, Schreib-Nachweis); die Abweisung merkt sich die Oberfläche (ABLAGE_FEHLER)
  ["leer/sync-ablage-abgewiesen", "sync", `NETZ = true; ABLAGE_FEHLER = ${JSON.stringify(ABLAGE_NACHWEIS)}; ${SYNC_ALS({plattform: "browser"})} await __ruhig();
    if (!document.querySelector("#sync-karte .fehler")?.textContent.includes("Der Speicherort nimmt die Datei")) throw new Error("Meldung des Speicherorts fehlt");
    if (!document.querySelector("#sync-symbol").classList.contains("sync-rot")) throw new Error("Wolke nicht rot");`, {vorher: EINGERICHTET}],
  // Debugging 16.12.2026: Die Meldung nach „Jetzt synchronisieren“ folgt dem Ergebnis (Grund oben statt „Synchronisiert.“ unter „fehlgeschlagen“)
  ["leer/sync-jetzt-fehlgeschlagen", "sync", `${SYNC_ALS({plattform: "desktop"})} await __ruhig(); ${JETZT_ALS({ok: false, fehler: ABLAGE_OHNE_PASSWORT})}
    const m = document.querySelector("#sync-meldung")?.innerText || "";
    if (!m.includes("Nicht synchronisiert: Der Server nimmt") || m.includes("Synchronisiert.")) throw new Error("Meldung nach dem Lauf passt nicht zum Ergebnis: " + m);`, {vorher: EINGERICHTET}],
  ["leer/sync-jetzt-wartet", "sync", `${SYNC_ALS({plattform: "desktop"})} await __ruhig(); ${JETZT_ALS({ok: true, fehler: "", geraete: 0, uebernommen: 0, gesperrt: 1})}
    const m = document.querySelector("#sync-meldung")?.innerText || "";
    if (!m.includes("Ein anderes Gerät wartet") || m.includes("Synchronisiert.")) throw new Error("Meldung bei gesperrter Datei fehlt: " + m);`, {vorher: EINGERICHTET}],
  ["leer/sync-ordner-entfernt", "sync", `${SYNC_ALS({...DESKTOP, ordner: "C:\\Zeiterfassung"})} await __ruhig(); const vorOrdner = api;
    api = async (m, p, b) => m === "PUT" && p === "/abgleich" ? {...await vorOrdner("GET", "/abgleich"), ordner: ""} : vorOrdner(m, p, b);
    __f("#sync-ordner", ""); __k("Ordner speichern"); await __ruhig(); api = vorOrdner;
    if (!document.querySelector("#sync-ordner-meldung")?.textContent.includes("Ordner entfernt.")) throw new Error("Meldung „Ordner entfernt“ fehlt");`, {vorher: EINGERICHTET}],
  // Eigener Server ohne Sync-Passwort: der Hinweis kommt gleich beim Speichern der Adresse (Server eingetragen: die Karte steht offen unter der Hauptkarte)
  ["leer/sync-server-ohne-passwort", "sync", `${SYNC_ALS({plattform: "desktop", server: "http://192.0.2.10:8099"})} await __ruhig(); const vorServer = api;
    api = async (m, p, b) => m === "PUT" && p === "/abgleich" ? {...await vorServer("GET", "/abgleich"), hinweis: ${JSON.stringify(SERVER_OHNE_SYNC_PASSWORT)}} : vorServer(m, p, b);
    __k("Adresse speichern"); await __ruhig(); api = vorServer;
    if (!document.querySelector("#sync-srv-meldung")?.textContent.includes("noch kein Sync-Passwort")) throw new Error("Hinweis Server ohne Sync-Passwort fehlt");`, {vorher: EINGERICHTET}],
];
// Bilder fürs Wiki (23.11.2026), nur angezeigt: Code zum Koppeln, iPhone am Rechner bedienen, Web-App mit Dateien von Hand und mit GitHub, Fehler bei GitHub,
// Android mit Cloud-Ordner, eigener Server ohne Anmeldung, ein anderes Gerät wartet auf das Passwort
export const KOPPEL_CODE = "ABCD-EFGH-JKLM-NPQR";
// QR-Codes als SVG, erzeugt mit app/ausgabe/qr.py (tests/test_pruef_design.py prüft, dass sie gleich bleiben): svg(KOPPEL_CODE) und
// svg(IPHONE_LINK, bezeichnung="QR-Code für das iPhone"); nur Beispielwerte (192.0.2.x ist eine Dokumentations-Adresse), keine Heimnetz-Angaben
export const IPHONE_LINK = "http://192.0.2.10:8794/#zugang=beispiel";
export const QR_KOPPELN = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 33 33" role="img" aria-label="QR-Code zum Koppeln" shape-rendering="crispEdges"><rect width="33" height="33" fill="#fff"/><path d="M4 4h1v1h-1zM5 4h1v1h-1zM6 4h1v1h-1zM7 4h1v1h-1zM8 4h1v1h-1zM9 4h1v1h-1zM10 4h1v1h-1zM15 4h1v1h-1zM16 4h1v1h-1zM22 4h1v1h-1zM23 4h1v1h-1zM24 4h1v1h-1zM25 4h1v1h-1zM26 4h1v1h-1zM27 4h1v1h-1zM28 4h1v1h-1zM4 5h1v1h-1zM10 5h1v1h-1zM12 5h1v1h-1zM13 5h1v1h-1zM15 5h1v1h-1zM16 5h1v1h-1zM17 5h1v1h-1zM19 5h1v1h-1zM22 5h1v1h-1zM28 5h1v1h-1zM4 6h1v1h-1zM6 6h1v1h-1zM7 6h1v1h-1zM8 6h1v1h-1zM10 6h1v1h-1zM13 6h1v1h-1zM20 6h1v1h-1zM22 6h1v1h-1zM24 6h1v1h-1zM25 6h1v1h-1zM26 6h1v1h-1zM28 6h1v1h-1zM4 7h1v1h-1zM6 7h1v1h-1zM7 7h1v1h-1zM8 7h1v1h-1zM10 7h1v1h-1zM15 7h1v1h-1zM17 7h1v1h-1zM18 7h1v1h-1zM19 7h1v1h-1zM20 7h1v1h-1zM22 7h1v1h-1zM24 7h1v1h-1zM25 7h1v1h-1zM26 7h1v1h-1zM28 7h1v1h-1zM4 8h1v1h-1zM6 8h1v1h-1zM7 8h1v1h-1zM8 8h1v1h-1zM10 8h1v1h-1zM12 8h1v1h-1zM14 8h1v1h-1zM15 8h1v1h-1zM22 8h1v1h-1zM24 8h1v1h-1zM25 8h1v1h-1zM26 8h1v1h-1zM28 8h1v1h-1zM4 9h1v1h-1zM10 9h1v1h-1zM14 9h1v1h-1zM15 9h1v1h-1zM16 9h1v1h-1zM19 9h1v1h-1zM22 9h1v1h-1zM28 9h1v1h-1zM4 10h1v1h-1zM5 10h1v1h-1zM6 10h1v1h-1zM7 10h1v1h-1zM8 10h1v1h-1zM9 10h1v1h-1zM10 10h1v1h-1zM12 10h1v1h-1zM14 10h1v1h-1zM16 10h1v1h-1zM18 10h1v1h-1zM20 10h1v1h-1zM22 10h1v1h-1zM23 10h1v1h-1zM24 10h1v1h-1zM25 10h1v1h-1zM26 10h1v1h-1zM27 10h1v1h-1zM28 10h1v1h-1zM15 11h1v1h-1zM16 11h1v1h-1zM17 11h1v1h-1zM20 11h1v1h-1zM4 12h1v1h-1zM6 12h1v1h-1zM8 12h1v1h-1zM10 12h1v1h-1zM13 12h1v1h-1zM14 12h1v1h-1zM18 12h1v1h-1zM19 12h1v1h-1zM20 12h1v1h-1zM24 12h1v1h-1zM27 12h1v1h-1zM4 13h1v1h-1zM7 13h1v1h-1zM9 13h1v1h-1zM11 13h1v1h-1zM12 13h1v1h-1zM14 13h1v1h-1zM16 13h1v1h-1zM19 13h1v1h-1zM20 13h1v1h-1zM21 13h1v1h-1zM22 13h1v1h-1zM23 13h1v1h-1zM25 13h1v1h-1zM27 13h1v1h-1zM4 14h1v1h-1zM5 14h1v1h-1zM7 14h1v1h-1zM8 14h1v1h-1zM9 14h1v1h-1zM10 14h1v1h-1zM12 14h1v1h-1zM14 14h1v1h-1zM17 14h1v1h-1zM21 14h1v1h-1zM24 14h1v1h-1zM25 14h1v1h-1zM27 14h1v1h-1zM28 14h1v1h-1zM5 15h1v1h-1zM6 15h1v1h-1zM7 15h1v1h-1zM8 15h1v1h-1zM9 15h1v1h-1zM11 15h1v1h-1zM13 15h1v1h-1zM16 15h1v1h-1zM19 15h1v1h-1zM20 15h1v1h-1zM23 15h1v1h-1zM24 15h1v1h-1zM27 15h1v1h-1zM28 15h1v1h-1zM4 16h1v1h-1zM5 16h1v1h-1zM10 16h1v1h-1zM12 16h1v1h-1zM13 16h1v1h-1zM14 16h1v1h-1zM16 16h1v1h-1zM19 16h1v1h-1zM20 16h1v1h-1zM21 16h1v1h-1zM22 16h1v1h-1zM24 16h1v1h-1zM26 16h1v1h-1zM28 16h1v1h-1zM8 17h1v1h-1zM12 17h1v1h-1zM13 17h1v1h-1zM14 17h1v1h-1zM15 17h1v1h-1zM16 17h1v1h-1zM17 17h1v1h-1zM21 17h1v1h-1zM27 17h1v1h-1zM4 18h1v1h-1zM8 18h1v1h-1zM10 18h1v1h-1zM12 18h1v1h-1zM14 18h1v1h-1zM15 18h1v1h-1zM16 18h1v1h-1zM18 18h1v1h-1zM23 18h1v1h-1zM26 18h1v1h-1zM27 18h1v1h-1zM28 18h1v1h-1zM5 19h1v1h-1zM6 19h1v1h-1zM8 19h1v1h-1zM12 19h1v1h-1zM13 19h1v1h-1zM16 19h1v1h-1zM17 19h1v1h-1zM18 19h1v1h-1zM19 19h1v1h-1zM20 19h1v1h-1zM21 19h1v1h-1zM22 19h1v1h-1zM25 19h1v1h-1zM4 20h1v1h-1zM8 20h1v1h-1zM9 20h1v1h-1zM10 20h1v1h-1zM15 20h1v1h-1zM18 20h1v1h-1zM19 20h1v1h-1zM20 20h1v1h-1zM21 20h1v1h-1zM22 20h1v1h-1zM23 20h1v1h-1zM24 20h1v1h-1zM28 20h1v1h-1zM12 21h1v1h-1zM14 21h1v1h-1zM15 21h1v1h-1zM18 21h1v1h-1zM19 21h1v1h-1zM20 21h1v1h-1zM24 21h1v1h-1zM26 21h1v1h-1zM27 21h1v1h-1zM4 22h1v1h-1zM5 22h1v1h-1zM6 22h1v1h-1zM7 22h1v1h-1zM8 22h1v1h-1zM9 22h1v1h-1zM10 22h1v1h-1zM17 22h1v1h-1zM20 22h1v1h-1zM22 22h1v1h-1zM24 22h1v1h-1zM25 22h1v1h-1zM26 22h1v1h-1zM27 22h1v1h-1zM28 22h1v1h-1zM4 23h1v1h-1zM10 23h1v1h-1zM13 23h1v1h-1zM15 23h1v1h-1zM20 23h1v1h-1zM24 23h1v1h-1zM28 23h1v1h-1zM4 24h1v1h-1zM6 24h1v1h-1zM7 24h1v1h-1zM8 24h1v1h-1zM10 24h1v1h-1zM12 24h1v1h-1zM14 24h1v1h-1zM16 24h1v1h-1zM20 24h1v1h-1zM21 24h1v1h-1zM22 24h1v1h-1zM23 24h1v1h-1zM24 24h1v1h-1zM26 24h1v1h-1zM28 24h1v1h-1zM4 25h1v1h-1zM6 25h1v1h-1zM7 25h1v1h-1zM8 25h1v1h-1zM10 25h1v1h-1zM15 25h1v1h-1zM16 25h1v1h-1zM17 25h1v1h-1zM19 25h1v1h-1zM23 25h1v1h-1zM4 26h1v1h-1zM6 26h1v1h-1zM7 26h1v1h-1zM8 26h1v1h-1zM10 26h1v1h-1zM12 26h1v1h-1zM14 26h1v1h-1zM15 26h1v1h-1zM16 26h1v1h-1zM18 26h1v1h-1zM19 26h1v1h-1zM22 26h1v1h-1zM23 26h1v1h-1zM24 26h1v1h-1zM25 26h1v1h-1zM26 26h1v1h-1zM28 26h1v1h-1zM4 27h1v1h-1zM10 27h1v1h-1zM13 27h1v1h-1zM16 27h1v1h-1zM17 27h1v1h-1zM18 27h1v1h-1zM19 27h1v1h-1zM21 27h1v1h-1zM22 27h1v1h-1zM23 27h1v1h-1zM24 27h1v1h-1zM27 27h1v1h-1zM4 28h1v1h-1zM5 28h1v1h-1zM6 28h1v1h-1zM7 28h1v1h-1zM8 28h1v1h-1zM9 28h1v1h-1zM10 28h1v1h-1zM12 28h1v1h-1zM13 28h1v1h-1zM14 28h1v1h-1zM15 28h1v1h-1zM18 28h1v1h-1zM19 28h1v1h-1zM20 28h1v1h-1zM21 28h1v1h-1zM23 28h1v1h-1zM24 28h1v1h-1zM26 28h1v1h-1zM27 28h1v1h-1zM28 28h1v1h-1z" fill="#000"/></svg>';
export const QR_IPHONE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 37 37" role="img" aria-label="QR-Code für das iPhone" shape-rendering="crispEdges"><rect width="37" height="37" fill="#fff"/><path d="M4 4h1v1h-1zM5 4h1v1h-1zM6 4h1v1h-1zM7 4h1v1h-1zM8 4h1v1h-1zM9 4h1v1h-1zM10 4h1v1h-1zM14 4h1v1h-1zM17 4h1v1h-1zM18 4h1v1h-1zM19 4h1v1h-1zM21 4h1v1h-1zM22 4h1v1h-1zM23 4h1v1h-1zM24 4h1v1h-1zM26 4h1v1h-1zM27 4h1v1h-1zM28 4h1v1h-1zM29 4h1v1h-1zM30 4h1v1h-1zM31 4h1v1h-1zM32 4h1v1h-1zM4 5h1v1h-1zM10 5h1v1h-1zM13 5h1v1h-1zM17 5h1v1h-1zM19 5h1v1h-1zM22 5h1v1h-1zM23 5h1v1h-1zM26 5h1v1h-1zM32 5h1v1h-1zM4 6h1v1h-1zM6 6h1v1h-1zM7 6h1v1h-1zM8 6h1v1h-1zM10 6h1v1h-1zM12 6h1v1h-1zM15 6h1v1h-1zM20 6h1v1h-1zM26 6h1v1h-1zM28 6h1v1h-1zM29 6h1v1h-1zM30 6h1v1h-1zM32 6h1v1h-1zM4 7h1v1h-1zM6 7h1v1h-1zM7 7h1v1h-1zM8 7h1v1h-1zM10 7h1v1h-1zM13 7h1v1h-1zM16 7h1v1h-1zM18 7h1v1h-1zM19 7h1v1h-1zM20 7h1v1h-1zM23 7h1v1h-1zM24 7h1v1h-1zM26 7h1v1h-1zM28 7h1v1h-1zM29 7h1v1h-1zM30 7h1v1h-1zM32 7h1v1h-1zM4 8h1v1h-1zM6 8h1v1h-1zM7 8h1v1h-1zM8 8h1v1h-1zM10 8h1v1h-1zM13 8h1v1h-1zM16 8h1v1h-1zM18 8h1v1h-1zM19 8h1v1h-1zM22 8h1v1h-1zM23 8h1v1h-1zM24 8h1v1h-1zM26 8h1v1h-1zM28 8h1v1h-1zM29 8h1v1h-1zM30 8h1v1h-1zM32 8h1v1h-1zM4 9h1v1h-1zM10 9h1v1h-1zM14 9h1v1h-1zM15 9h1v1h-1zM16 9h1v1h-1zM17 9h1v1h-1zM18 9h1v1h-1zM19 9h1v1h-1zM20 9h1v1h-1zM23 9h1v1h-1zM24 9h1v1h-1zM26 9h1v1h-1zM32 9h1v1h-1zM4 10h1v1h-1zM5 10h1v1h-1zM6 10h1v1h-1zM7 10h1v1h-1zM8 10h1v1h-1zM9 10h1v1h-1zM10 10h1v1h-1zM12 10h1v1h-1zM14 10h1v1h-1zM16 10h1v1h-1zM18 10h1v1h-1zM20 10h1v1h-1zM22 10h1v1h-1zM24 10h1v1h-1zM26 10h1v1h-1zM27 10h1v1h-1zM28 10h1v1h-1zM29 10h1v1h-1zM30 10h1v1h-1zM31 10h1v1h-1zM32 10h1v1h-1zM12 11h1v1h-1zM15 11h1v1h-1zM17 11h1v1h-1zM18 11h1v1h-1zM21 11h1v1h-1zM22 11h1v1h-1zM23 11h1v1h-1zM4 12h1v1h-1zM5 12h1v1h-1zM6 12h1v1h-1zM8 12h1v1h-1zM9 12h1v1h-1zM10 12h1v1h-1zM11 12h1v1h-1zM12 12h1v1h-1zM16 12h1v1h-1zM17 12h1v1h-1zM21 12h1v1h-1zM23 12h1v1h-1zM25 12h1v1h-1zM26 12h1v1h-1zM30 12h1v1h-1zM4 13h1v1h-1zM6 13h1v1h-1zM7 13h1v1h-1zM9 13h1v1h-1zM11 13h1v1h-1zM12 13h1v1h-1zM13 13h1v1h-1zM15 13h1v1h-1zM16 13h1v1h-1zM20 13h1v1h-1zM22 13h1v1h-1zM25 13h1v1h-1zM26 13h1v1h-1zM27 13h1v1h-1zM29 13h1v1h-1zM32 13h1v1h-1zM4 14h1v1h-1zM5 14h1v1h-1zM6 14h1v1h-1zM7 14h1v1h-1zM8 14h1v1h-1zM9 14h1v1h-1zM10 14h1v1h-1zM11 14h1v1h-1zM12 14h1v1h-1zM14 14h1v1h-1zM15 14h1v1h-1zM16 14h1v1h-1zM21 14h1v1h-1zM22 14h1v1h-1zM25 14h1v1h-1zM28 14h1v1h-1zM30 14h1v1h-1zM31 14h1v1h-1zM32 14h1v1h-1zM4 15h1v1h-1zM5 15h1v1h-1zM6 15h1v1h-1zM7 15h1v1h-1zM11 15h1v1h-1zM12 15h1v1h-1zM13 15h1v1h-1zM14 15h1v1h-1zM16 15h1v1h-1zM17 15h1v1h-1zM19 15h1v1h-1zM21 15h1v1h-1zM24 15h1v1h-1zM25 15h1v1h-1zM26 15h1v1h-1zM27 15h1v1h-1zM29 15h1v1h-1zM31 15h1v1h-1zM4 16h1v1h-1zM5 16h1v1h-1zM6 16h1v1h-1zM8 16h1v1h-1zM9 16h1v1h-1zM10 16h1v1h-1zM11 16h1v1h-1zM14 16h1v1h-1zM15 16h1v1h-1zM18 16h1v1h-1zM19 16h1v1h-1zM20 16h1v1h-1zM21 16h1v1h-1zM26 16h1v1h-1zM27 16h1v1h-1zM29 16h1v1h-1zM31 16h1v1h-1zM32 16h1v1h-1zM8 17h1v1h-1zM11 17h1v1h-1zM13 17h1v1h-1zM14 17h1v1h-1zM15 17h1v1h-1zM20 17h1v1h-1zM21 17h1v1h-1zM22 17h1v1h-1zM26 17h1v1h-1zM27 17h1v1h-1zM29 17h1v1h-1zM30 17h1v1h-1zM32 17h1v1h-1zM4 18h1v1h-1zM5 18h1v1h-1zM7 18h1v1h-1zM9 18h1v1h-1zM10 18h1v1h-1zM14 18h1v1h-1zM17 18h1v1h-1zM24 18h1v1h-1zM26 18h1v1h-1zM31 18h1v1h-1zM32 18h1v1h-1zM4 19h1v1h-1zM5 19h1v1h-1zM6 19h1v1h-1zM11 19h1v1h-1zM14 19h1v1h-1zM15 19h1v1h-1zM19 19h1v1h-1zM20 19h1v1h-1zM21 19h1v1h-1zM22 19h1v1h-1zM23 19h1v1h-1zM25 19h1v1h-1zM26 19h1v1h-1zM28 19h1v1h-1zM29 19h1v1h-1zM31 19h1v1h-1zM4 20h1v1h-1zM5 20h1v1h-1zM7 20h1v1h-1zM10 20h1v1h-1zM11 20h1v1h-1zM14 20h1v1h-1zM16 20h1v1h-1zM20 20h1v1h-1zM21 20h1v1h-1zM23 20h1v1h-1zM26 20h1v1h-1zM31 20h1v1h-1zM32 20h1v1h-1zM6 21h1v1h-1zM7 21h1v1h-1zM12 21h1v1h-1zM13 21h1v1h-1zM15 21h1v1h-1zM16 21h1v1h-1zM17 21h1v1h-1zM20 21h1v1h-1zM21 21h1v1h-1zM25 21h1v1h-1zM26 21h1v1h-1zM27 21h1v1h-1zM30 21h1v1h-1zM32 21h1v1h-1zM4 22h1v1h-1zM6 22h1v1h-1zM7 22h1v1h-1zM10 22h1v1h-1zM11 22h1v1h-1zM13 22h1v1h-1zM14 22h1v1h-1zM15 22h1v1h-1zM16 22h1v1h-1zM18 22h1v1h-1zM20 22h1v1h-1zM21 22h1v1h-1zM24 22h1v1h-1zM25 22h1v1h-1zM29 22h1v1h-1zM31 22h1v1h-1zM32 22h1v1h-1zM5 23h1v1h-1zM6 23h1v1h-1zM7 23h1v1h-1zM9 23h1v1h-1zM11 23h1v1h-1zM13 23h1v1h-1zM16 23h1v1h-1zM17 23h1v1h-1zM18 23h1v1h-1zM21 23h1v1h-1zM22 23h1v1h-1zM25 23h1v1h-1zM26 23h1v1h-1zM27 23h1v1h-1zM29 23h1v1h-1zM31 23h1v1h-1zM4 24h1v1h-1zM6 24h1v1h-1zM10 24h1v1h-1zM11 24h1v1h-1zM13 24h1v1h-1zM15 24h1v1h-1zM18 24h1v1h-1zM20 24h1v1h-1zM21 24h1v1h-1zM23 24h1v1h-1zM24 24h1v1h-1zM25 24h1v1h-1zM26 24h1v1h-1zM27 24h1v1h-1zM28 24h1v1h-1zM12 25h1v1h-1zM13 25h1v1h-1zM14 25h1v1h-1zM15 25h1v1h-1zM18 25h1v1h-1zM20 25h1v1h-1zM21 25h1v1h-1zM24 25h1v1h-1zM28 25h1v1h-1zM30 25h1v1h-1zM31 25h1v1h-1zM32 25h1v1h-1zM4 26h1v1h-1zM5 26h1v1h-1zM6 26h1v1h-1zM7 26h1v1h-1zM8 26h1v1h-1zM9 26h1v1h-1zM10 26h1v1h-1zM12 26h1v1h-1zM13 26h1v1h-1zM14 26h1v1h-1zM17 26h1v1h-1zM22 26h1v1h-1zM23 26h1v1h-1zM24 26h1v1h-1zM26 26h1v1h-1zM28 26h1v1h-1zM29 26h1v1h-1zM31 26h1v1h-1zM32 26h1v1h-1zM4 27h1v1h-1zM10 27h1v1h-1zM12 27h1v1h-1zM13 27h1v1h-1zM15 27h1v1h-1zM19 27h1v1h-1zM20 27h1v1h-1zM21 27h1v1h-1zM22 27h1v1h-1zM23 27h1v1h-1zM24 27h1v1h-1zM28 27h1v1h-1zM29 27h1v1h-1zM32 27h1v1h-1zM4 28h1v1h-1zM6 28h1v1h-1zM7 28h1v1h-1zM8 28h1v1h-1zM10 28h1v1h-1zM12 28h1v1h-1zM14 28h1v1h-1zM16 28h1v1h-1zM19 28h1v1h-1zM21 28h1v1h-1zM24 28h1v1h-1zM25 28h1v1h-1zM26 28h1v1h-1zM27 28h1v1h-1zM28 28h1v1h-1zM29 28h1v1h-1zM31 28h1v1h-1zM32 28h1v1h-1zM4 29h1v1h-1zM6 29h1v1h-1zM7 29h1v1h-1zM8 29h1v1h-1zM10 29h1v1h-1zM15 29h1v1h-1zM16 29h1v1h-1zM17 29h1v1h-1zM23 29h1v1h-1zM25 29h1v1h-1zM28 29h1v1h-1zM29 29h1v1h-1zM31 29h1v1h-1zM32 29h1v1h-1zM4 30h1v1h-1zM6 30h1v1h-1zM7 30h1v1h-1zM8 30h1v1h-1zM10 30h1v1h-1zM12 30h1v1h-1zM13 30h1v1h-1zM15 30h1v1h-1zM16 30h1v1h-1zM18 30h1v1h-1zM21 30h1v1h-1zM24 30h1v1h-1zM25 30h1v1h-1zM28 30h1v1h-1zM29 30h1v1h-1zM30 30h1v1h-1zM32 30h1v1h-1zM4 31h1v1h-1zM10 31h1v1h-1zM12 31h1v1h-1zM14 31h1v1h-1zM16 31h1v1h-1zM17 31h1v1h-1zM18 31h1v1h-1zM20 31h1v1h-1zM21 31h1v1h-1zM24 31h1v1h-1zM25 31h1v1h-1zM29 31h1v1h-1zM31 31h1v1h-1zM4 32h1v1h-1zM5 32h1v1h-1zM6 32h1v1h-1zM7 32h1v1h-1zM8 32h1v1h-1zM9 32h1v1h-1zM10 32h1v1h-1zM12 32h1v1h-1zM14 32h1v1h-1zM15 32h1v1h-1zM18 32h1v1h-1zM20 32h1v1h-1zM21 32h1v1h-1zM24 32h1v1h-1zM25 32h1v1h-1zM26 32h1v1h-1zM29 32h1v1h-1zM31 32h1v1h-1zM32 32h1v1h-1z" fill="#000"/></svg>';
const GITHUB_TOKEN_NEIN = "GitHub lehnt das Token ab oder es darf in dieses Repo nicht schreiben. Das Token braucht für dieses Repo die Berechtigung „Contents: Read and write“ und darf nicht abgelaufen sein.";   // wie daten/sicherung.py
const WEBAPP = {plattform: "browser", ziel: {eingerichtet: true, art: "browser"}, server: "", github: null, passwort: true, letzter: {ok: true, zeit: "2026-11-18T10:00:00", geraete: 1, uebernommen: 3, uebersprungen: 0}};
const KARTE_HAT = (text, was) => `if (!document.querySelector("#sync-karte").innerText.includes(${JSON.stringify(text)})) throw new Error(${JSON.stringify(was + " fehlt")});`;
export const LEER_WIKI = [
  ["leer/sync-koppeln-code", "sync", `${SYNC_ALS({...DESKTOP, passwort: true, kopplung: {code: KOPPEL_CODE, sekunden: 300, qr: QR_KOPPELN}})} await __ruhig();
    if (!document.querySelector("#sync-karte .koppel-qr svg") || document.querySelector(".koppel-code")?.textContent !== "${KOPPEL_CODE}") throw new Error("Code zum Koppeln fehlt");
    document.querySelector(".koppel-qr").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  ["leer/sync-iphone-bedienen", "sync", `${SYNC_ALS({...DESKTOP, oberflaeche: {qr: QR_IPHONE, code_minuten: 10, tage: 7, handys: []}})} await __ruhig();
    if (!document.querySelector("[data-wechsel=syncOberflaeche]").checked || !document.querySelector("#sync-karte .koppel-qr svg")) throw new Error("Bedienen am iPhone nicht eingeschaltet");
    ${KARTE_HAT("Den Code niemandem zeigen", "Warnung zum Code")} document.querySelector("#sync-karte .koppel-qr").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  // Seit 10.12.2026: Freigabe für diese Adresse eingeschaltet, Netz aber nicht bestätigt (fremdes WLAN mit gleicher Adresse oder erster Start nach dem Update)
  ["leer/sync-heimnetz-frage", "sync", `${SYNC_ALS({...DESKTOP, freigabe: false, freigabe_pausiert: true, netz_frage: true, freigabe_adressen: []})} await __ruhig();
    if (!document.querySelector("[data-klick=syncNetzBestaetigen]")) throw new Error("Knopf „Ja, mein Heimnetz“ fehlt");
    ${KARTE_HAT("Ist das dein Heimnetz?", "Rückfrage zum Heimnetz")} document.querySelector("[data-klick=syncNetzBestaetigen]").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  // Seit 10.12.2026 (S5): Liste „Verbundene Handys“ mit je einem Knopf zum Abmelden unter dem QR-Code der Oberflächen-Freigabe
  ["leer/sync-iphone-handys", "sync", `${SYNC_ALS({...DESKTOP, oberflaeche: {qr: QR_IPHONE, code_minuten: 10, tage: 7, handys: [
      {id: "a1b2c3d4", name: "iPhone", seit: "2026-12-01T08:15", zuletzt: "2026-12-09T17:40"}, {id: "e5f6a7b8", name: "iPad", seit: "2026-12-05T19:02", zuletzt: "2026-12-06T07:30"}]}})} await __ruhig();
    if (document.querySelectorAll("[data-klick=syncHandyEntfernen]").length !== 2) throw new Error("Knöpfe „Handy abmelden“ fehlen");
    if (![...document.querySelectorAll("#sync-karte h3")].some(h => h.textContent === "Verbundene Handys")) throw new Error("Liste „Verbundene Handys“ fehlt"); document.querySelector("[data-klick=syncHandyEntfernen]").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  // Seit 10.12.2026 (S5): Rückfrage vor dem Abmelden eines Handys (syncHandyEntfernen) nennt seinen Namen
  ["leer/sync-handy-abmelden-rueckfrage", "sync", `${SYNC_ALS({...DESKTOP, oberflaeche: {qr: QR_IPHONE, code_minuten: 10, tage: 7, handys: [
      {id: "a1b2c3d4", name: "iPhone", seit: "2026-12-01T08:15", zuletzt: "2026-12-09T17:40"}]}})} await __ruhig();
    document.querySelector("[data-klick=syncHandyEntfernen]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-ja")?.textContent.includes("Handy abmelden")) throw new Error("Rückfrage vor dem Abmelden fehlt");
    if (!document.querySelector("#blatt.auf h3")?.textContent.includes("„iPhone“")) throw new Error("Rückfrage nennt den Namen des Handys nicht");`, {fokus: true, vorher: EINGERICHTET}],
  ["leer/sync-browser-dateien", "sync", `NETZ = false; ${SYNC_ALS(WEBAPP)} await __ruhig(); ${KARTE_HAT("Meine Sync-Datei speichern", "Knopf „Meine Sync-Datei speichern“")}
    if (!document.querySelector("[data-klick=syncDateiWaehlen]")) throw new Error("Knopf „Datei eines anderen Geräts einlesen“ fehlt");`, {vorher: EINGERICHTET}],
  // Seit U10 steht GitHub (nicht eingerichtet) im Aufklapper „Anderen Speicherort einrichten“: zu lieferte der Wiki-Ausschnitt ein leeres Rechteck
  ["leer/sync-webapp-github", "sync", `NETZ = false; ${SYNC_ALS(WEBAPP)} await __ruhig(); document.querySelector("#sync-andere").open = true; await __ruhig();
    __f("#sync-gh-repo", "konto/zeiterfassung-daten");
    if (!document.querySelector("[data-klick=syncGithub]")?.checkVisibility()) throw new Error("Knopf „Mit GitHub verbinden“ fehlt oder ist zugeklappt"); document.querySelector("#sync-gh-repo").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  // Seit 10.12.2026: Web-App vom eigenen Server mit schon verbundenem GitHub: Hinweis, dass es dort nicht mehr geht, und Knopf zum Trennen
  ["leer/sync-webapp-server-github", "sync", `NETZ = true; ${SYNC_ALS({...WEBAPP, github: GITHUB})} await __ruhig();
    ${KARTE_HAT("nicht mehr über GitHub", "Hinweis zu GitHub am eigenen Server")} if (!document.querySelector("[data-klick=syncGithubTrennen]")) throw new Error("Knopf „Verbindung trennen“ fehlt");
    document.querySelector("[data-klick=syncGithubTrennen]").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
  ["leer/sync-github-fehler", "sync", `${SYNC_ALS({github: GITHUB, letzter: {ok: false, zeit: "2026-11-18T10:00:00", fehler: GITHUB_TOKEN_NEIN}})} await __ruhig();
    ${KARTE_HAT("GitHub lehnt das Token ab", "Meldung zum Token")} if (!document.querySelector("#sync-symbol").classList.contains("sync-rot")) throw new Error("Wolke nicht rot");`, {vorher: EINGERICHTET}],
  ["leer/sync-cloud-ordner-android", "sync", `${SYNC_ALS({plattform: "android", ziel: {eingerichtet: true, art: "drive"}, server: "", github: null, server_anmeldung: {}})} await __ruhig();
    ${KARTE_HAT("Google Drive", "Cloud-Ordner in Google Drive")}`, {vorher: EINGERICHTET}],
  ["leer/sync-server-ohne-anmeldung", "sync", `${SYNC_ALS({plattform: "desktop", ziel: {eingerichtet: false, art: ""}, server: "http://zeit.example.org:8100", github: null, server_anmeldung: {angemeldet: false, geraet: "", fehler: ""}})} await __ruhig();
    if (document.querySelector("#sync-karte .fehler") || document.querySelector("#sync-karte").innerText.includes("Beim Server angemeldet als Gerät")) throw new Error("Server ohne Anmeldung zeigt Anmeldung oder Fehler");`, {vorher: EINGERICHTET}],
  ["leer/sync-anderes-geraet-wartet", "sync", `${SYNC_ALS({letzter: {ok: true, zeit: "2026-11-18T10:00:00", geraete: 1, uebernommen: 0, gesperrt: true}})} await __ruhig();
    ${KARTE_HAT("Ein anderes Gerät wartet", "Hinweis „Ein anderes Gerät wartet“")} if (!document.querySelector("#sync-pw")) throw new Error("Feld für das Passwort fehlt");
    document.querySelector("#sync-pw").scrollIntoView({block: "center"});`, {vorher: EINGERICHTET}],
];
// Geführte Einrichtung (M6) am Rechner ohne Speicherort: Leerzustand, dann je Schritt eine Karte. Antwort von GET /abgleich vorgetäuscht;
// die Schritte 3 und 4 stellt das Skript direkt ein (ihre Vorstufe würde im Prüf-Dienst speichern).
const NICHTS = {...DESKTOP, server: "", freigabe: false, letzter: null, passwort: false};
const FUEHRUNG = n => [`if (!document.querySelector("#sync-karte").innerText.includes("Noch kein Gerät verbunden.")) throw new Error("Leerzustand des Synchronisierens fehlt");`,
  `__k("Einrichten"); await __ruhig(); if (document.querySelectorAll("[data-klick=syncWegWaehlen]").length < 4) throw new Error("Wahl des Speicherorts fehlt");`,
  `document.querySelector('[data-klick=syncWegWaehlen][data-arg*="server"]').click(); await __ruhig(); if (!document.querySelector("#sync-server")) throw new Error("Angaben zum Server fehlen");`,
  `SYNC_SCHRITT = 3; await syncKarte(); if (!document.querySelector("#sync-pw1")) throw new Error("Schritt Sync-Passwort fehlt");`,
  `SYNC_SCHRITT = 4; await syncKarte(); if (!document.querySelector("[data-klick=syncJetzt]")) throw new Error("Schritt erster Lauf fehlt");`].slice(0, n + 1).join("\n    ");
export const LEER_FUEHRUNG = [
  // Restpunkt 10: ohne Speicherort („Alle Einstellungen zeigen“ am Rechner) stehen die Karten der Speicherorte vor der Hauptkarte, der Grund am Knopf zeigt nach oben
  ["leer/sync-speicherorte-zuerst", "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); __k("Alle Einstellungen zeigen"); await __ruhig();
    const ordner = document.querySelector("#sync-ordner")?.closest(".card"), haupt = document.querySelector("#sync-karte [data-klick=syncJetzt]")?.closest(".card");
    if (!ordner || !haupt || !(ordner.compareDocumentPosition(haupt) & Node.DOCUMENT_POSITION_FOLLOWING)) throw new Error("Speicherorte nicht vor der Hauptkarte");
    if (document.querySelector("#sync-grund")?.innerText !== "Erst oben einen Speicherort einrichten.") throw new Error("Grund am Knopf zeigt nicht nach oben");`],
  ["leer/sync-noch-kein-geraet", "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); ${FUEHRUNG(0)}`],
  ...[1, 2, 3, 4].map(n => [`leer/sync-einrichten-${n}`, "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); ${FUEHRUNG(n)}`, {fokus: true}]),
  // Debugging 16.12.2026: Schritt 4, die Datei des anderen Geräts blieb gesperrt: kein „Synchronisiert.“, sondern der Hinweis auf das Passwort
  ["leer/sync-einrichten-4-wartet", "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); ${FUEHRUNG(3)}
    { ${SYNC_ALS({...NICHTS, letzter: {ok: true, zeit: "2026-11-18T10:00:00", fehler: "", geraete: 0, uebernommen: 0, gesperrt: 1, uebersprungen: 0}})} } SYNC_SCHRITT = 4; await syncKarte(); await __ruhig();
    const text = document.querySelector("#sync-karte").innerText;
    if (!text.includes("Ein anderes Gerät wartet") || text.includes("Synchronisiert.")) throw new Error("Schritt 4 meldet Erfolg trotz gesperrter Datei");`, {fokus: true}],
  // Nachbesserung 16.12.2026: geführt zeichnet „Weiter“ in Schritt 2 die Karte neu; der Hinweis „Server ohne Sync-Passwort“ steht dann in Schritt 3
  ["leer/sync-einrichten-3-server-ohne-passwort", "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); ${FUEHRUNG(2)}
    __f("#sync-server", "http://192.0.2.10:8099"); const vorServer = api;
    api = async (m, p, b) => m === "PUT" && p === "/abgleich" ? {...await vorServer("GET", "/abgleich"), hinweis: ${JSON.stringify(SERVER_OHNE_SYNC_PASSWORT)}} : vorServer(m, p, b);
    __k("Weiter"); await __ruhig(); api = vorServer;
    if (!document.querySelector("#sync-pw1")) throw new Error("Schritt Sync-Passwort fehlt");
    if (!document.querySelector("#sync-meldung")?.textContent.includes("noch kein Sync-Passwort")) throw new Error("Hinweis Server ohne Sync-Passwort fehlt in Schritt 3");
    if (!document.querySelector("#sync-pw2")) throw new Error("Festlegen ohne „Sync-Passwort wiederholen“");`, {fokus: true}],
  // Sichtung 17.12.2026: Liegen am Speicherort schon Sync-Dateien eines anderen Geräts (Antwort dateien_da), heißt Schritt 3 „Sync-Passwort eingeben“
  ["leer/sync-einrichten-3-dateien-da", "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); ${FUEHRUNG(2)}
    __f("#sync-server", "http://192.0.2.10:8099"); const vorDateien = api;
    api = async (m, p, b) => m === "PUT" && p === "/abgleich" ? {...await vorDateien("GET", "/abgleich"), dateien_da: true} : vorDateien(m, p, b);
    __k("Weiter"); await __ruhig(); api = vorDateien;
    if (!document.querySelector("#sync-pw1")) throw new Error("Schritt Sync-Passwort fehlt");
    if (document.querySelector("#sync-schritt-titel")?.textContent !== "Sync-Passwort eingeben") throw new Error("Überschrift „Sync-Passwort eingeben“ fehlt");
    if (document.querySelector("#sync-pw2")) throw new Error("Eingeben mit „Sync-Passwort wiederholen“ (gehört nur zum Festlegen)");`, {fokus: true}],
  // Android: Schritt 2 mit dem Weg „Per Code“, mit „QR-Code scannen“ (Bild im Wiki; nichts gekoppelt)
  ["leer/sync-einrichten-koppeln-android", "sync", `${SYNC_ALS({...NICHTS, plattform: "android"})} await __ruhig(); ${FUEHRUNG(1)}
    document.querySelector('[data-klick=syncWegWaehlen][data-arg*="koppeln"]').click(); await __ruhig();
    if (!document.querySelector("[data-klick=syncScannen]")) throw new Error("Knopf „QR-Code scannen“ fehlt");`],
  // Android: Schritt 2 mit dem Weg Cloud-Ordner, Knopf „Cloud-Ordner wählen“ (Bild im Wiki, 11.12.2026)
  ["leer/sync-einrichten-ordner-android", "sync", `${SYNC_ALS({...NICHTS, plattform: "android"})} await __ruhig(); ${FUEHRUNG(1)}
    document.querySelector('[data-klick=syncWegWaehlen][data-arg*="ordner"]').click(); await __ruhig();
    if (!document.querySelector('#sync-karte a[href="zeiterfassung://ordner"]')) throw new Error("Knopf „Cloud-Ordner wählen“ fehlt");`],
  // Schritt 2 mit dem Weg GitHub (Bild im Wiki)
  ["leer/sync-einrichten-github", "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); ${FUEHRUNG(1)}
    document.querySelector('[data-klick=syncWegWaehlen][data-arg*="github"]').click(); await __ruhig();
    if (!document.querySelector("#sync-gh-repo")) throw new Error("Angaben zu GitHub fehlen");`],
];
export const DEMO_MELDUNG = [
  ["sync/demo-meldung", "sync", `__k("Jetzt synchronisieren"); await __ruhig(); scrollTo(0, 0);
    const m = document.querySelector("#sync-meldung");   // D37: bekannter Demo-Zustand als neutraler Hinweis, kein roter Fehlerkasten
    if (m.querySelector(".fehler") || !m.querySelector("p.hinweis")?.innerText.includes("Im Demo-Modus wird nichts synchronisiert")) throw new Error("Demo-Meldung nicht neutral");`],   // Meldung scrollt sich in Sicht; fürs Ganzseitenbild wieder oben (sonst steht der feste Kopf mitten im Bild). Passwort gesetzt: Ausgangspunkt der Demo
  // Abnahme 30.11. (Sync 5): Im Demo-Modus sagt die Einrichtung gleich beim Öffnen, dass nichts synchronisiert wird (nicht erst in Schritt 2)
  ["sync/demo-einrichten", "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); const demo = "Im Demo-Modus wird nichts synchronisiert";
    if (!document.querySelector("#sync-karte").innerText.includes(demo)) throw new Error("Hinweis auf den Demo-Modus fehlt im Leerzustand");
    __k("Einrichten"); await __ruhig(); if (!document.querySelector("#sync-karte").innerText.includes(demo)) throw new Error("Hinweis auf den Demo-Modus fehlt in Schritt 1");`],
  ["sync/weiterleitung", "sync", `location.hash = "#/abgleich"; await __ruhig(); if (location.hash !== "#/sync") throw new Error("#/abgleich führt nicht nach #/sync");`],   // alte Lesezeichen und Links auf die frühere Adresse der Seite (bis Runde 2.1)
];
// Auftrag 29.11. geraete: Eintrag dieses Geräts nach dem Sprung aus Einstellungen › Geräte und Anmeldung (markiert, im Fokus, Adresse wieder #/sync),
// auch ohne eingerichteten Sync (Leerzustand der Führung), und die Empfehlung „privates Repo“ in der Karte GitHub. Nichts wird gespeichert.
const ZUM_GERAET = `location.hash = "#/einstellungen/geraete"; await __ruhig(); document.querySelector('a[href="#/sync/geraet"]').click(); await __ruhig();
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));   // der Sprung kommt erst nach zwei Bildern (syncZumGeraet); unter Last nach __ruhig
    const e = document.querySelector("#sync-dieses-geraet");
    if (!e?.classList.contains("markiert") || !e.innerText.includes("· dieses Gerät")) throw new Error("Eintrag dieses Geräts fehlt oder ist nicht markiert");
    if (document.activeElement !== e) throw new Error("Fokus nicht auf dem Eintrag dieses Geräts");
    if (location.hash !== "#/sync") throw new Error("Adresse steht nach dem Sprung nicht wieder auf #/sync");
    const r = e.getBoundingClientRect();
    if (!e.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2))) throw new Error("Eintrag dieses Geräts nach dem Sprung nicht zu sehen");`;
export const LEER_GERAETE_2911 = [
  ["leer/sync-dieses-geraet-ohne-sync", "sync", `${SYNC_ALS(NICHTS)} await __ruhig(); ${ZUM_GERAET}`],
];
// Liste der Geräte (01.12.2026): eigenen Namen speichern (echt, danach steht er in der Liste) und ein abgelehnter Name (vorgetäuscht 400):
// Meldung am Feld, Fokus im Feld, die Eingabe bleibt. Text des Dienstes: sync.NAME_ZU_LANG
const NAME_ZU_LANG = "Der Name darf höchstens 40 Zeichen haben.";
export const LEER_GERAETE_0112 = [
  ["leer/sync-geraete-name-gespeichert", "sync", `__f("#sync-geraet-name", "Rechner Büro"); __k("Name speichern"); await __ruhig();
    if (!document.querySelector("#sync-dieses-geraet")?.innerText.includes("Rechner Büro")) throw new Error("Eigener Name fehlt nach dem Speichern");
    if (document.querySelector("#sync-geraet-name").value !== "Rechner Büro") throw new Error("Feld zeigt den gespeicherten Namen nicht");`, {vorher: EINGERICHTET}],
  ["leer/sync-geraete-name-fehler", "sync", `await __ruhig(); const vorher = api;
    api = async (m, p, b) => { if (m === "PUT" && b && "geraet_name" in b) throw Object.assign(new Error(${JSON.stringify(NAME_ZU_LANG)}), {status: 400}); return vorher(m, p, b); };
    __f("#sync-geraet-name", "Mein Rechner"); __k("Name speichern"); await __ruhig(); api = vorher;
    if (!document.querySelector("#sync-name-meldung .fehler")) throw new Error("Meldung am Namen fehlt");
    if (document.activeElement !== document.querySelector("#sync-geraet-name")) throw new Error("Fokus nach dem Fehler nicht im Namensfeld");
    if (document.querySelector("#sync-geraet-name").value !== "Mein Rechner") throw new Error("Eingabe verloren");`, {fokus: true, vorher: EINGERICHTET}],
];
export const DEMO_GERAETE_0112 = [
  // Die Demo zeigt Beispielgeräte der anderen Fassungen (demo.geraete_fuer, fester Samen der Design-Prüfung), nichts davon wird gespeichert
  ["sync/demo-geraete", "sync", `await __ruhig(); const k = document.querySelector("#sync-karte");
    if (!k.innerText.includes("Beispiel: So sieht die Liste deiner Geräte aus.")) throw new Error("Hinweis auf die Beispielgeräte fehlt");
    if (!document.querySelectorAll("#sync-karte .sync-geraet").length) throw new Error("Beispielgeräte fehlen in der Demo");
    if (k.querySelector("#sync-geraet-name, [data-klick=syncGeraetEntfernen]")) throw new Error("Namensfeld oder „Gerät entfernen“ in der Demo (der Server lehnt beides ab)");`],
];
// Stand der Geräte (Entscheidung des Entwicklers 16.12.2026): feste Antwort von GET /abgleich mit zwei anderen Geräten, Felder wie sync.geraete_stand
const STAND_GERAET = (name, fassung, kennung, mehr) => ({name: `abgleich-${kennung}.zsich`, kurz: kennung.slice(0, 6), erstellt: "2026-12-10T08:00:00", app: "",
  eigener_name: name, fassung, modell: "", alt: false, abgemeldet: false, veraltet: false, gleich: true, hinkt_seit: "", alte_version: false, ...mehr});
const STAND_ALS = (liste, text, ampel) => `${SYNC_ALS({plattform: "desktop", ziel: {eingerichtet: true, art: "ordner"}, passwort: true, konflikte: [],
  letzter: {ok: true, zeit: "2026-12-10T08:05:00", geraete: 2, uebernommen: 0}, andere_geraete: liste})} await __ruhig();
    const g = document.querySelector("#sync-gesundheit");
    if (!g?.innerText.includes(${JSON.stringify(text)})) throw new Error("Satz zum Stand der Geräte fehlt: " + ${JSON.stringify(text)});
    if (!g.querySelector(".sync-ampel.${ampel}")) throw new Error("Ampel ${ampel} fehlt");
    g.previousElementSibling.scrollIntoView({block: "start"});`;
export const DEMO_GESUNDHEIT_1612 = [
  ["sync/gesundheit-gruen", "sync", STAND_ALS([STAND_GERAET("Diensthandy", "android", "a1b2c3d4e5f60718"), STAND_GERAET("Laptop", "browser", "0f1e2d3c4b5a6978")],
    "Alle Geräte auf demselben Stand", "ok")],
  ["sync/gesundheit-gelb", "sync", STAND_ALS([STAND_GERAET("Diensthandy", "android", "a1b2c3d4e5f60718", {gleich: false, hinkt_seit: "2026-12-11T09:30:00"}),
    STAND_GERAET("Laptop", "browser", "0f1e2d3c4b5a6978")], "Diensthandy hinkt seit 11.12.2026 hinterher", "alt")],
  ["sync/gesundheit-alte-version", "sync", STAND_ALS([STAND_GERAET("Diensthandy", "android", "a1b2c3d4e5f60718", {alte_version: true}),
    STAND_GERAET("Laptop", "browser", "0f1e2d3c4b5a6978")], "Diensthandy benutzt eine ältere App-Version", "alt")],
];
// Statuszeile „wartet“ (20.12.2026): Automatik an, letzter Lauf 30 Minuten vor der Uhr der Prüfung (10:30). Gleich nach dem Öffnen (WOLKE_RUHE_MS) grün;
// danach färbt der Minutentakt Ampel und Wort der offenen Seite gelb wie die Wolke, ohne die Karte neu zu zeichnen
export const DEMO_STATUS_WARTET = [
  ["sync/status-wartet", "sync", `SICHTBAR_SEIT = Date.now(); ${SYNC_ALS({plattform: "desktop", ziel: {eingerichtet: true, art: "ordner"}, passwort: true, auto: true, konflikte: [],
    fehler_ziele: [], andere_geraete: [], letzter: {ok: true, zeit: "2026-11-18T10:00:00", geraete: 1, uebernommen: 0}})} await __ruhig();
    const st = document.querySelector("#sync-status");
    if (!st?.querySelector(".sync-ampel.ok")) throw new Error("Statuszeile direkt nach dem Öffnen nicht grün");
    SICHTBAR_SEIT = Date.now() - WOLKE_RUHE_MS; syncStatusLaufend(); syncWolkeLaufend(); await __ruhig();
    if (!st.querySelector(".sync-ampel.wartet") || !st.innerText.includes("Wartet auf den nächsten Sync")) throw new Error("Minutentakt färbt die Statuszeile nicht gelb „Wartet auf den nächsten Sync“");`],
];
export const DEMO_GERAETE_2911 = [
  ["sync/dieses-geraet", "sync", ZUM_GERAET],
  // UX-Prüfung 05.12.2026, Punkt 10: ohne Passwort steht das Festlegen vor der Geräteliste; „Jetzt synchronisieren“ gesperrt mit sichtbarem Grund (aria-describedby)
  ["sync/gesperrt-grund", "sync", `${SYNC_ALS({plattform: "server", ziel: {eingerichtet: true, art: "ordner"}, passwort: false, letzter: null})} await __ruhig();
    const knopf = document.querySelector("#sync-karte [data-klick=syncJetzt]"), grund = document.getElementById(knopf?.getAttribute("aria-describedby") || "-");
    if (!knopf?.disabled || !grund?.checkVisibility() || !grund.innerText.includes("Passwort")) throw new Error("Gesperrter Knopf ohne sichtbaren Grund");
    const pw = document.querySelector("#sync-pw1"), geraet = document.querySelector("#sync-karte .sync-geraet");
    if (!pw || (geraet && pw.compareDocumentPosition(geraet) & Node.DOCUMENT_POSITION_PRECEDING)) throw new Error("Geräteliste vor dem Passwort");
    pw.scrollIntoView({block: "start"});`],
  ["sync/github-beschreibung", "sync", `${SYNC_ALS({github: null})} await __ruhig(); const a = document.querySelector("#sync-andere"); if (a) a.open = true;   // U10: nicht eingerichtet im Aufklapper
    const k = document.querySelector("#sync-gh-repo")?.closest(".card");
    if (!k?.innerText.includes("Lege dafür ein privates Repo an.")) throw new Error("Empfehlung „privates Repo“ fehlt in der Karte GitHub");
    k.scrollIntoView({block: "start"});`],
];
