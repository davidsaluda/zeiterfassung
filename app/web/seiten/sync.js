"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Eigene Seiten seit 17.11.2026 (Wunsch): „Sicherung“ (mit Wiederherstellen und verschlüsselter Sicherung) und „Synchronisieren“, getrennt vom Export
const SYNC_KONFLIKT = 409, SYNC_GEKOPPELT = "Gekoppelt. Die Geräte synchronisieren jetzt miteinander.";
// Feste Hinweise der Karte (U24, Sammlung 6.4): Der Dienst nennt den Grund der Pause nicht, der Text passt deshalb auf alle Fälle.
const SYNC_PAUSIERT = "Pausiert: Der Speicherort ist gerade zu. Im Netz, in dem du ihn eingeschaltet hast, öffnet er meist von selbst wieder. Bist du schon dort (zum Beispiel nach einem Update der App oder wenn das Gerät eine neue Adresse bekommen hat), schalte ihn hier einmal neu ein. Dann gilt ab jetzt dieses Netz.";
// „Ist das dein Heimnetz?“ (seit 10.12.2026): Die Freigaben öffnen von selbst nur in einem Netz, das du einmal bestätigt hast
const SYNC_NETZ_FRAGE = "Die Freigabe ist für die Adresse eingeschaltet, die dieses Gerät gerade hat, aber dieses Netz hast du noch nicht bestätigt. Ein fremdes WLAN kann dieselbe Adresse vergeben. Nur wenn du gerade zu Hause (oder in deinem VPN) bist: bestätigen. Sonst bleibt die Freigabe hier zu.";
// Web-App vom eigenen Server mit schon verbundenem GitHub (seit 10.12.2026): Dort geht GitHub nicht mehr (server.WORKER_CSP).
const SYNC_GITHUB_NUR_SERVER = "Diese Web-App vom eigenen Server synchronisiert nur mit diesem Server, nicht mehr über GitHub. Bitte die Verbindung trennen.";
const SYNC_SERVER_WEG = "Der Server ist gerade nicht erreichbar. Bitte später noch einmal versuchen.";
const SYNC_IM_NETZ = "Nach dem Koppeln bleibt dieses Gerät Speicherort, aber nur in diesem Netz und ohne Anmeldung. In einem anderen Netz schließt er, zu Hause öffnet er wieder.";
// Hinweis auf Änderungen eines anderen Geräts, die der letzte Lauf nicht übernommen hat (U1); verspricht mit Absicht keine Abhilfe.
function uebersprungenText(n) {
  return `Beim Synchronisieren hat dieses Gerät ${n} ${n === 1 ? "Änderung" : "Änderungen"} eines anderen Geräts nicht übernommen. ${n === 1 ? "Sie passt" : "Sie passen"} nicht zum Stand dieses Geräts. Vergleiche im Zweifel deine Tage auf beiden Geräten.`;
}
// Vor jedem Weg ins eigene Netz: true, wenn es weitergehen kann; sonst steht die Meldung im Feld feld der Karte.
async function lokalesNetzOderHinweis(feld) {
  if (await lokalesNetzSichern()) return true;
  syncBox(feld).innerHTML = lokalesNetzHinweis();
  return false;
}
const EIGENES_NETZ_IP = /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|\[f[cd][0-9a-f]{0,2}:|\[fe[89ab][0-9a-f]:|\[::ffff:(a[0-9a-f]{2}|c0a8|a9fe|ac1[0-9a-f]):)/i;   // privat, Link-Local, IPv6 ULA, fe80 und IPv4-gemappt (URL schreibt sie hex)
const EIGENES_NETZ_NAME = /(^[^.]+|\.(local|home\.arpa|lan|home|internal|localdomain|fritz\.box))$/i;   // ohne Punkt oder mit Endung für das Heimnetz
const ADRESSE_OHNE_PROTOKOLL = "http:";   // nur zum Zerlegen einer Adresse ohne Protokoll, keine Verbindung
// Liegt die Server-Adresse (mit oder ohne http(s)://) im eigenen Netz? Nur dorthin sperrt Android 17 ohne das Recht „Geräte in der Nähe“.
// Unlesbare Adresse: true (lieber einmal fragen; den Fehler meldet danach der Dienst).
function adresseImEigenenNetz(adresse) {
  let host;
  try { host = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(adresse) ? adresse : ADRESSE_OHNE_PROTOKOLL + "//" + adresse).hostname; } catch (e) { return true; }
  return EIGENES_NETZ_IP.test(host) || !host.startsWith("[") && EIGENES_NETZ_NAME.test(host);   // IPv6-Literal hat keinen Punkt, ist aber kein Name
}
const GITHUB_PRIVAT ="Lege dafür ein privates Repo an.";           // Empfehlung bei jedem Weg zu GitHub (Auftrag 29.11.2026)
const SYNC_ZUM_GERAET = "geraet";   // Abschnitt der Adresse #/sync/geraet: Sprung aus Einstellungen › Geräte und Anmeldung auf den Eintrag dieses Geräts
let SYNC_ZUM_GERAET_OFFEN = false;   // beim Aufruf der Seite mit #/sync/geraet gesetzt, nach dem einen Sprung wieder aus
// Eintrag dieses Geräts in der Liste der Geräte (Sprungziel #sync-dieses-geraet): Name wie bei den anderen, darunter Kennung und Name der Sync-Datei.
// mitName: dazu in derselben Listenzeile (D30) das Feld für den eigenen Namen (höchstens name_max Zeichen, leer heißt Vorgabe). e: Feld dieses_geraet der Sync-Antwort (Kennung, Angaben,
// nie ein Schlüssel); alles maskiert.
function syncEigenesHtml(e, mitName = false) {
  const vorgabe = geraetVorgabe(e);
  return `<div class="zeile sync-eintrag"><p id="sync-dieses-geraet" class="sync-eigenes sync-geraet"><b>${esc(geraetName(e))} · dieses Gerät</b><br><small>${e.eigener_name && vorgabe ? esc(vorgabe) + "<br>" : ""}Kennung ${esc(e.kurz)}, Sync-Datei ${esc(e.name)}</small></p>
    ${mitName && e.name_max ? `<label for="sync-geraet-name">Name dieses Geräts (so sehen ihn deine anderen Geräte${vorgabe ? `; ohne Namen: ${esc(vorgabe)}` : ""})</label>
    <input type="text" id="sync-geraet-name" maxlength="${esc(e.name_max)}" autocomplete="off" value="${esc(e.eigener_name)}">
    <div id="sync-name-meldung" role="status"></div><div class="knoepfe"><button type="button" ${kl("syncGeraetName")}>Name speichern</button></div>` : ""}</div>`;
}
// ---- Stand der Geräte (Entscheidung des Entwicklers 16.12.2026): Felder gleich, hinkt_seit, alte_version je Gerät rechnet der Kern (sync.geraete_stand)
const STAND_GLEICH = "Alle Geräte auf demselben Stand", STAND_OFFEN = "Noch nicht alle Geräte auf demselben Stand. Das gleicht sich beim nächsten Synchronisieren an.";
const STAND_UNBEKANNT = "Der Stand eines Geräts ist unbekannt: Seine Sync-Datei ist hier noch nicht gelesen.";   // gesperrt (anderes Passwort) oder nie gelesen
// Sätze für gelbe Geräte: erst die hinterherhinkenden (ältestes zuerst), dann die mit älterer App. Namen unmaskiert (geraetName).
function standSaetze(liste) {
  const hinkt = liste.filter(g => g.hinkt_seit).sort((a, b) => a.hinkt_seit < b.hinkt_seit ? -1 : 1);
  return [...hinkt.map(g => geraetName(g) + " hinkt seit " + de(g.hinkt_seit.slice(0, 10)) + " hinterher"), ...liste.filter(g => g.alte_version).map(g => geraetName(g) + " benutzt eine ältere App-Version")];
}
// Angemeldete Geräte mit Stand vom Kern (ältere Antwort ohne „gleich“ zählt nicht).
const standAktiv = liste => liste.filter(g => !g.abgemeldet && "gleich" in g);
// Lage von „Stand der Geräte“: alt (gelb: ein Gerät hinkt oder hat eine ältere App), ok (jedes gleich; unbekannt ist nicht grün), offen; ohne Geräte "".
function standLage(liste) {
  const aktiv = standAktiv(liste);
  return !aktiv.length ? "" : standSaetze(aktiv).length ? "alt" : aktiv.every(g => g.gleich === true) ? "ok" : "offen";
}
// Abschnitt „Stand der Geräte“ über der Liste: Ampel mit Zeichen (nie nur Farbe) und ein Satz je gelbem Gerät, sonst grün oder „noch nicht“.
// Ohne angemeldete Geräte mit Stand (ältere Antwort, alle abgemeldet) "". Alle Namen maskiert.
function syncGesundheitHtml(liste) {
  const lage = standLage(liste);
  if (!lage) return "";
  const aktiv = standAktiv(liste), gelb = standSaetze(aktiv);
  const satz = lage === "ok" ? STAND_GLEICH : aktiv.some(g => g.gleich === false) ? STAND_OFFEN : STAND_UNBEKANNT;
  const zeilen = gelb.length ? gelb.map(t => `<b>${esc(t)}</b>`).join("<br>") : `<b>${esc(satz)}</b>`;
  return `<h3 class="unter">Stand der Geräte</h3><div id="sync-gesundheit" role="status"><p class="sync-stand"><span class="sync-ampel ${esc(lage)}" aria-hidden="true">${esc(SYNC_AMPEL[lage][0])}</span><span>${zeilen}</span></p></div>`;
}
// Zeile je Gerät in der Liste: gleicher Stand, hinkt seit, weicht ab; dazu ältere App. Ohne Stand vom Kern "". Text, die Aufrufer maskieren.
function geraetStandText(g) {
  if (!("gleich" in g) || g.abgemeldet) return "";
  const stand = g.hinkt_seit ? "hinkt seit " + de(g.hinkt_seit.slice(0, 10)) + " hinterher" : g.gleich ? "gleicher Stand wie dieses Gerät" : g.gleich === false ? "Stand weicht noch ab" : "";
  return [stand, g.alte_version ? "ältere App-Version" : ""].filter(Boolean).join(", ");
}
// Speichert den eigenen Namen dieses Geräts (leer: Vorgabe „<Fassung> · <Gerät>“); ein Fehler steht am Feld, die Eingabe bleibt.
function syncGeraetName() {
  return syncSenden("PUT", "/abgleich", {geraet_name: $("#sync-geraet-name").value}, "Name gespeichert. Deine anderen Geräte sehen ihn nach dem nächsten Synchronisieren.", "#sync-name-meldung", "#sync-geraet-name");
}
// Nach dem Zeichnen der Karte: Wurde die Seite mit #/sync/geraet aufgerufen, kommt der Eintrag dieses Geräts ins Bild, bekommt den Fokus und ist markiert.
// Nur einmal je Aufruf, damit ein Neuzeichnen (Sync im Hintergrund, Aktion auf der Seite) nicht noch einmal springt; die Adresse steht danach ohne Abschnitt da.
function syncZumGeraet() {
  const eintrag = $("#sync-dieses-geraet");
  if (!SYNC_ZUM_GERAET_OFFEN || !eintrag) return;
  SYNC_ZUM_GERAET_OFFEN = false;
  eintrag.classList.add("markiert");
  // Erst nach dem nächsten Bild springen: Bei 1920 px brach ein Hinweis darüber nach dem ersten Bild in eine Zeile weniger um, der Eintrag rutschte
  // dann über den oberen Rand (Design-Prüfung 29.11.2026, 72 px).
  requestAnimationFrame(() => requestAnimationFrame(() => ueberschriftZeigen(eintrag)));
  history.replaceState(history.state, "", "#/sync");
}
// Seite „Synchronisieren“: die Karte zeichnet syncKarte (darstellung.js) in #sync-karte.
function seiteSync() {
  SYNC_ZUM_GERAET_OFFEN = hashTeile()[1] === SYNC_ZUM_GERAET;
  window.nachher = () => { syncKarte(); };
  return `<div id="sync-karte"></div>`;
}
// Schickt eine Sync-Aktion an die App und zeichnet bei Erfolg die Karte neu (liefert true). Bei einem Fehler wird die Karte nicht neu gezeichnet,
// damit getippte Eingaben (Token, Adresse, Code) stehen bleiben (liefert false). Meldung und Hinweis erscheinen im Feld feld der Karte des Themas
// (sonst stünden sie oben, außer Sicht), in der Führung (dort gibt es nur eines) und ohne feld in #sync-meldung. eingabe: Feld, um das es beim
// Speichern geht; ein Fehler steht dann daran und das Feld bekommt den Fokus (formFehler). hinweis: Text oder Funktion der Antwort (Ergebnis des Syncs).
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
// Meldungsfeld der Karte eines Themas (feld), sonst das der Hauptkarte bzw. der Führung.
const syncBox = feld => (feld && $(feld)) || $("#sync-meldung");
// Öffnet die Dateiwahl für die Sync-Datei eines anderen Geräts. Die alte Auswahl wird vorher geleert: Dieselbe Datei löste sonst nach einem Fehler
// (falsches Passwort) kein neues Einlesen mehr aus.
function syncDateiWaehlen() { const feld = $("#sync-datei"); feld.value = ""; feld.click(); }
// Eigenständige Web-App: Liest die Sync-Datei eines anderen Geräts ein und synchronisiert damit.
async function syncEinlesen() {
  const datei = $("#sync-datei").files[0]; if (!datei) return;
  const pw = $("#sync-pw") ? $("#sync-pw").value : "";
  $("#sync-meldung").innerHTML = `<p class="hinweis">Datei wird eingelesen …</p>`;
  syncSenden("POST", "/abgleich/einlesen", {name: datei.name, daten: await dateiBase64(datei), passwort: pw}, "Eingelesen und synchronisiert. Jetzt „Meine Sync-Datei speichern“, damit die anderen Geräte deinen Stand bekommen.");
}
// Schaltet den automatischen Sync um. Die Web-App merkt es je Gerät im Browser, die anderen Fassungen in der App.
function syncAuto(an) {
  if (PLATTFORM === "browser") { speicher.s("ho_abgleich_auto", an ? "1" : "0"); toast(an ? "Automatisch synchronisieren: an." : "Automatisch synchronisieren: aus. Synchronisieren nur noch mit „Jetzt synchronisieren“."); return; }
  syncSenden("PUT", "/abgleich", {auto: an});
}
// Desktop: Gibt die Oberfläche für das Handy im eigenen Netz frei oder beendet die Freigabe (der alte Code gilt dann nicht mehr).
function syncOberflaeche(an) { syncSenden("PUT", "/abgleich", {oberflaeche: an}, an ? "Freigegeben. Jetzt den Code mit dem Handy scannen." : "Freigabe beendet. Der alte Code gilt nicht mehr.", "#sync-netz-meldung"); }
// Macht dieses Gerät zum Speicherort (Ablage der verschlüsselten Dateien für andere Geräte) oder beendet das. Einschalten fragt vorher nach dem Recht
// für das eigene Netz; ohne Recht bleibt der Schalter aus.
async function syncFreigabe(an) {
  if (an && !(await lokalesNetzOderHinweis("#sync-netz-meldung"))) { const schalter = $("[data-wechsel=syncFreigabe]"); if (schalter) schalter.checked = false; return false; }
  return syncSenden("PUT", "/abgleich", {freigabe: an}, an ? "Dieses Gerät ist jetzt der Speicherort." : "Freigabe beendet.", "#sync-netz-meldung");
}
// Speichert die Adresse des eigenen Servers als Speicherort; mit Benutzername oder E-Mail und Passwort meldet sich das Gerät dort an (das Passwort behält die App nicht).
// Liegt die Adresse im eigenen Netz, vorher das Recht dafür (Android 17); abgelehnt bleibt alles stehen. Eine öffentliche oder leere Adresse (Server entfernen) braucht es nicht.
async function syncServer() {
  const adresse = $("#sync-server").value.trim();
  if (adresse && adresseImEigenenNetz(adresse) && !(await lokalesNetzOderHinweis("#sync-srv-meldung"))) return false;
  const benutzer = $("#sync-s-benutzer")?.value.trim() || "", passwort = $("#sync-s-passwort")?.value || "";
  return syncSenden("PUT", "/abgleich", {server: $("#sync-server").value.trim(), ...(benutzer || passwort ? {benutzer, passwort} : {})}, benutzer ? "Angemeldet und Adresse gespeichert." : "Adresse gespeichert.", "#sync-srv-meldung", "#sync-server");
}
// Meldet dieses Gerät beim eigenen Server ab (der Schlüssel wird hier gelöscht) und zeichnet die Karte neu.
async function syncServerAbmelden() {
  try { await api("POST", "/abgleich/server-abmelden", {}); await syncKarte(null, "Abgemeldet. Zum Synchronisieren mit dem Server neu anmelden."); }
  catch (e) { syncBox("#sync-srv-meldung").innerHTML = meldung(e.message); }
}
// Antwort „Ja“ auf „Ist das dein Heimnetz?“: Das aktuelle Netz gilt ab jetzt als zu Hause, die Freigaben öffnen hier.
function syncNetzBestaetigen() { return syncSenden("POST", "/abgleich/netz-bestaetigen", {}, "Bestätigt. In diesem Netz ist die Freigabe jetzt offen.", "#sync-netz-meldung"); }
// Meldet ein Handy an der Oberflächen-Freigabe nach Rückfrage ab (seit 10.12.2026); sein Zugang gilt sofort nicht mehr. id und name aus der Liste.
async function syncHandyEntfernen(id, name) {
  if (!(await frage(`„${name}“ abmelden?\n\nDas Handy kommt erst mit einem neuen QR-Code wieder herein.`, "Handy abmelden", true))) return;
  return syncSenden("POST", "/abgleich/handy-entfernen", {id}, `„${name}“ abgemeldet.`, "#sync-netz-meldung");
}
// Verbindet mit einem GitHub-Repo; Repo und Token gehen nur an die App dieses Geräts.
function syncGithub() {
  syncBox("#sync-gh-meldung").innerHTML = `<p class="hinweis">GitHub wird gefragt …</p>`;
  return syncSenden("PUT", "/abgleich", {github: {repo: $("#sync-gh-repo").value.trim(), token: $("#sync-gh-token").value.trim()}}, "Mit GitHub verbunden. Weiter mit „Jetzt synchronisieren“.", "#sync-gh-meldung", "#sync-gh-repo");
}
// Trennt die Verbindung zu GitHub; die Dateien im Repo bleiben liegen.
function syncGithubTrennen() { syncSenden("PUT", "/abgleich", {github: null}, "Verbindung getrennt. Die Dateien im Repo bleiben liegen.", "#sync-gh-meldung"); }
// Nimmt ein anderes Gerät nach Rückfrage aus dem Synchronisieren: Nur seine Sync-Datei wird gelöscht, die Einträge bleiben überall.
// name: Name seiner Sync-Datei, anzeige: sein Name in der Liste (geraetName; frage und Meldung maskieren ihn), kurz: Kennung kurz (zwei Geräte
// nach einer Neuinstallation tragen oft denselben Vorgabe-Namen).
async function syncGeraetEntfernen(name, anzeige, kurz) {
  if (!(await frage(`„${anzeige}“ (Kennung ${kurz}) entfernen?\n\nNur seine Sync-Datei am Speicherort wird gelöscht. Deine Einträge bleiben auf allen Geräten. Synchronisiert das Gerät später wieder, ist es wieder dabei.`, "Gerät entfernen", true))) return;
  const pw = $("#sync-pw") ? $("#sync-pw").value : "";
  if (PLATTFORM === "browser" && NETZ) {                                 // erst in der Ablage des Servers, sonst käme die Datei beim nächsten Sync wieder
    const fehler = await netzEntfernen(name, pw);
    if (fehler) { $("#sync-meldung").innerHTML = meldung(fehler); return; }
  }
  return syncSenden("POST", "/abgleich/entfernen", {name, passwort: pw}, `„${anzeige}“ (Kennung ${kurz}) entfernt. Deine Einträge bleiben.`);
}
// Web-App vom eigenen Server: Löscht die Sync-Datei eines anderen Geräts in der Ablage des Servers, mit Nachweis wie NetzZiel.loeschen (den rechnet
// die App, der Schlüssel bleibt dort). Rückgabe: Fehlertext oder "" (gelöscht oder lag dort nicht mehr).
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
// Speichert den Cloud-Ordner für den Sync (Desktop); ein leeres Feld entfernt ihn.
function syncOrdner() {
  const ordner = $("#sync-ordner").value.trim();
  return syncSenden("PUT", "/abgleich", {ordner}, ordner ? "Ordner gespeichert." : SYNC_ORDNER_WEG, "#sync-ordner-meldung", "#sync-ordner");
}
// „Jetzt synchronisieren“: In der Web-App zuerst mit der Ablage des Servers, sonst über die App. Ohne Eingabe in #sync-pw (erster Lauf der Führung)
// gilt das Passwort aus Schritt 3; die Meldung folgt dem Ergebnis (syncErgebnisText).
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
// QR-Code des anderen Geräts mit der Kamera lesen (Android-App). Das Bild bleibt im Gerät; gelesen wird nur der Code.
let scanStrom = null;
const SCAN_FALSCH = "Das ist kein Code dieser App. Bitte den Code am anderen Gerät neu anzeigen oder eintippen.";   // gelesen, aber keine 16 Zeichen
const SCAN_ZEIT = "Es wurde kein Code erkannt. Bitte den Code eintippen.";                                         // 60 Sekunden ohne Treffer
// Beendet das Lesen des QR-Codes: Kamera aus, Videofeld verborgen.
function scanStop() { if (scanStrom) { scanStrom.getTracks().forEach(t => t.stop()); scanStrom = null; } const v = $("#sync-video"); if (v) v.hidden = true; }
// Liest den QR-Code des anderen Geräts mit der Kamera (höchstens 60 Sekunden); bei einem Code mit 16 Zeichen wird sofort gekoppelt, ein anderer Text
// oder der Ablauf der Zeit beenden das Lesen mit einer Meldung. Das Kamerabild bleibt im Gerät.
async function syncScannen() {
  const box = syncBox("#sync-kp-meldung");
  if (scanStrom) { scanStop(); return; }
  if (!window.ZeiterfassungHuelle || !navigator.mediaDevices) { box.innerHTML = meldung("Dieses Gerät kann hier keinen QR-Code lesen. Bitte den Code eintippen."); return; }
  try { scanStrom = await navigator.mediaDevices.getUserMedia({video: {facingMode: "environment"}}); }
  catch (e) { box.innerHTML = meldung("Ohne Zugriff auf die Kamera geht das Scannen nicht. Bitte den Code eintippen."); return; }
  // Gelesen wird in der Hülle der App (ZXing). Der QR-Leser des WebView bräuchte Google-Play-Dienste und beendet die App ohne sie.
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
// Zeigt einen Kopplungs-Code an, den das andere Gerät eingibt.
// Das andere Gerät synchronisiert danach im eigenen Netz mit diesem: vorher das Recht dafür (Android 17).
async function syncKoppeln() {
  if (!(await lokalesNetzOderHinweis("#sync-kp-meldung"))) return;
  syncSenden("POST", "/abgleich/koppeln", {}, "Code angezeigt. Jetzt am anderen Gerät eingeben.", "#sync-kp-meldung");
}
// Koppelt mit dem Code vom anderen Gerät (16 Zeichen). Synchronisiert das Gerät schon mit dem eigenen Server, antwortet der Dienst mit 409 und
// seinem Text als Frage; erst nach „Gerät trotzdem koppeln“ geht dieselbe Anfrage mit bestaetigt: true noch einmal (der Code bleibt im Feld stehen).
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
// Legt das Passwort für Sync und Sicherung fest (beide Eingaben gleich; ohne Feld zum Wiederholen, wenn ein vorhandenes eingegeben wird). Unter SYNC_PASSWORT_ALT_MIN Zeichen weist die Seite selbst ab; ob ein kürzeres
// als SYNC_PASSWORT_MIN gilt (passt es zu vorhandenen Sync-Dateien?), entscheidet der Kern.
async function syncPasswort() {
  const a = $("#sync-pw1").value, b = $("#sync-pw2")?.value ?? a;
  if (a.length < SYNC_PASSWORT_ALT_MIN) { formFehler($("#sync-meldung"), `Das Passwort braucht mindestens ${SYNC_PASSWORT_MIN} Zeichen.`, {feld: $("#sync-pw1")}); return; }
  if (a !== b) { formFehler($("#sync-meldung"), "Die beiden Eingaben sind verschieden.", {feld: $("#sync-pw2")}); return; }
  return syncSenden("POST", "/abgleich/passwort", {passwort: a, belege: await netzBelege(a)}, "Passwort festgelegt. Notiere es jetzt an einem sicheren Ort.");
}
// Entscheidet einen Konflikt: „hier“ behält den Eintrag dieses Geräts, „dort“ übernimmt den des anderen.
function syncWahl(art, schluessel, wahl) { syncSenden("POST", "/abgleich/entscheiden", {art, schluessel, wahl}, "", "#sync-k-meldung"); }
// Entscheidet alle Konflikte auf einmal, nach Rückfrage.
async function syncAlle(wahl) {
  if (!(await frage(wahl === "hier" ? "Bei allen Konflikten den Eintrag dieses Geräts behalten?" : "Bei allen Konflikten den Eintrag des anderen Geräts übernehmen?", wahl === "hier" ? "Einträge hier behalten" : "Einträge übernehmen", true))) return;
  syncSenden("POST", "/abgleich/entscheiden", {alle: wahl}, "", "#sync-k-meldung");
}


// ---- Geführte Einrichtung (M6): wer auf Rechner oder Android noch nichts eingerichtet hat, geht vier Schritte (Speicherort, Angaben, Sync-Passwort,
// erster Lauf), je Schritt eine Karte. Die Schritte nutzen dieselben Felder und Wege wie die Karten für Eingerichtete; Fehler lassen die Eingaben stehen.
let SYNC_DATEIEN_DA = false;                                          // am gewählten Speicherort liegen schon Sync-Dateien (Antwort „dateien_da“ auf Schritt 2)
const SYNC_PW_FESTLEGEN = "Sync-Passwort festlegen", SYNC_PW_EINGEBEN = "Sync-Passwort eingeben";
let SYNC_SCHRITT = null, SYNC_WEG = "", SYNC_GEZEIGT = null;           // null: nicht geführt (Leerzustand oder heutige Karten)
let SYNC_ALLE = false;                                                    // „Alle Einstellungen zeigen“ gilt bis zum Neuladen
// Passwort aus Schritt 3 für den ersten Lauf (Schritt 4 hat kein Feld): sonst bliebe die Datei des anderen Geräts gesperrt (eigenes Salz je Gerät).
// Nur im Speicher der Seite, nie in speicher oder im DOM; Fertig, Abbrechen und „Alle Einstellungen“ vergessen es.
let SYNC_PW_FUEHRUNG = "";
const SYNC_SCHRITTE = 4, SYNC_PASSWORT_SCHRITT = 3, SYNC_ERSTER_LAUF = 4;
const SYNC_FUEHRT = ["desktop", "android"];
const SYNC_BEISPIEL = "Beispiel: So sieht die Liste deiner Geräte aus.";   // über der Liste der Geräte im Demo-Modus (syncGeraeteHtml)
const SYNC_DEMO = "Im Demo-Modus wird nichts synchronisiert. Einrichten geht nach „Demo beenden“ mit deinen echten Daten.";   // gleich beim Öffnen, nicht erst als Fehler in Schritt 2
// Hinweis auf den Demo-Modus in der Führung (leer, wenn die Demo aus ist).
function syncDemoHinweis() { return DEMO?.aktiv ? `<p class="hinweis">${SYNC_DEMO}</p>` : ""; }                            // Server, Web-App und freigegebene Oberfläche haben keine Wahl des Speicherorts
// Wege der Wahl in Schritt 1: [Schlüssel, Name, Satz, Modul oder ""]
const SYNC_WEGE = [["ordner", "Cloud-Ordner", "Ein Ordner, den alle Geräte sehen, zum Beispiel in Google Drive oder iCloud Drive.", ""],
  ["server", "Eigener Server", "Die Zeiterfassung auf deinem Server im Heimnetz, auch über VPN. Lege dort zuerst das Sync-Passwort fest.", ""],
  ["koppeln", "Per Code mit einem anderen Gerät", "Im selben WLAN oder VPN: Das andere Gerät zeigt einen Code, du gibst ihn hier ein.", "koppeln"],
  ["freigabe", "Dieses Gerät als Speicherort", "Die anderen Geräte im selben WLAN oder VPN synchronisieren direkt mit diesem.", ""],
  ["github", "GitHub", `Ein eigenes Repo bei GitHub, von überall erreichbar. ${GITHUB_PRIVAT}`, "github"]];
// Führt die Karte diese Person? Nur lokale Fassungen, nur ohne eingerichteten Speicherort und ohne bisherigen Lauf (oder mitten in der Führung).
function syncFuehren(s) {
  if (!SYNC_FUEHRT.includes(s.plattform) || s.fern || PERSON) return false;
  return SYNC_SCHRITT !== null || (!syncEingerichtet(s) && !s.letzter);
}
// Felder des gewählten Wegs (Schritt 2); dieselben Kennungen wie in den heutigen Karten, damit syncOrdner, syncServer, syncGithub sie lesen.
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
// Inhalt eines Schritts: [Überschrift, Felder, Knopf „Weiter“ oder die Aktion des Schritts]. Schritt 3 heißt „eingeben“ (ohne Wiederholung), sobald eine Antwort
// Sync-Dateien am Speicherort meldete; das Merkmal bleibt, weil ein späterer Stand (GET) es für Server und GitHub nicht mehr nennt.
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
// Schritt 4, wenn der Lauf eine Datei nicht lesen konnte oder scheiterte: Feld für das Sync-Passwort (Schritt 3 übersprungen, weil schon eines da war,
// oder dort ein anderes eingegeben als auf den anderen Geräten); syncJetzt liest es vor SYNC_PW_FUEHRUNG.
function syncPwFeldFuehrung() {
  return pwForm(`<label for="sync-pw">Sync-Passwort (dasselbe wie auf deinen anderen Geräten)</label><input type="password" id="sync-pw" autocomplete="current-password">`);
}
// Karte der Führung: ohne Schritt der Leerzustand mit „Einrichten“, sonst der Schritt mit Zähler, Zurück und seiner Aktion.
function syncEinrichtenKarte(s) {
  const beispiel = DEMO?.aktiv && s.andere_geraete?.length;          // die Demo zeigt Beispielgeräte (demo.geraete_fuer), gespeichert ist nichts
  if (SYNC_SCHRITT === null) return `<div class="card leer"><h2>Synchronisieren</h2><p>Noch kein Gerät verbunden.</p>
    <p class="hinweis">Hält deine Geräte auf demselben Stand, verschlüsselt und ohne fremden Dienst.</p>${syncDemoHinweis()}${beispiel ? syncGeraeteHtml(s.andere_geraete, s.veraltet_tage, s.dieses_geraet)
      : s.dieses_geraet ? syncEigenesHtml(s.dieses_geraet) : ""}
    <div class="knoepfe"><button class="prim" ${kl("syncEinrichten")}>Einrichten</button><button ${kl("syncAlleWege")}>Alle Einstellungen zeigen</button></div></div>`;
  if (SYNC_SCHRITT === SYNC_PASSWORT_SCHRITT && s.passwort) SYNC_SCHRITT = SYNC_ERSTER_LAUF;   // Passwort schon da (zum Beispiel vom Koppeln)
  const [titel, felder, aktion] = syncSchrittInhalt(s);
  // Kopf wie bei „Erster Start“ (D36): Kartentitel = Name des Assistenten, Zähler, dann die Frage des Schritts als Titelstufe; Abbrechen als Textknopf
  return `<div class="card sync-schritt"><h2>Synchronisieren einrichten</h2><p class="hinweis">Schritt ${SYNC_SCHRITT} von ${SYNC_SCHRITTE}</p>
    <p id="sync-schritt-titel" tabindex="-1">${esc(titel)}</p>${syncDemoHinweis()}${felder}
    <div class="knoepfe">${SYNC_SCHRITT > 1 ? `<button class="leise" ${kl("syncZurueck")}>Zurück</button>` : `<button class="leise" ${kl("syncAbbrechen")}>Abbrechen</button>`}${aktion}</div>
    <div id="sync-meldung" role="status"></div></div>`;
}
// Zeichnet die Führung in #sync-karte; beim Schrittwechsel geht der Fokus auf die Überschrift (der Screenreader sagt den Schritt an).
function syncFuehrungZeigen(box, s) {
  box.innerHTML = syncEinrichtenKarte(s); beschriften(box);
  if (SYNC_SCHRITT !== SYNC_GEZEIGT && SYNC_SCHRITT !== null) ueberschriftFokus($("#sync-schritt-titel"));
  SYNC_GEZEIGT = SYNC_SCHRITT;
}
// Geht zu Schritt n, wenn die Aktion gelingt (sie zeichnet die Karte dann selbst neu); sonst bleibt der Schritt samt Eingaben stehen.
async function syncSchrittNach(n, aktion) {
  const vorher = SYNC_SCHRITT; if (SYNC_SCHRITT) SYNC_SCHRITT = n;
  const ok = await aktion();
  if (!ok) SYNC_SCHRITT = vorher;
  return ok;
}
// Android: Den Ordner wählt die Ordnerauswahl des Geräts; „Weiter“ prüft nur, ob er eingerichtet ist.
async function syncOrdnerGewaehlt() {
  const s = await api("GET", "/abgleich").catch(() => null);
  if (!s?.ziel?.eingerichtet) { $("#sync-meldung").innerHTML = meldung("Erst einen Cloud-Ordner wählen."); return false; }
  await syncKarte(s); return true;
}
// Speichert den gewählten Weg (Schritt 2) über dieselben Wege wie die heutigen Karten; Rückgabe true bei Erfolg.
function syncWegSpeichern() {
  if (SYNC_WEG === "ordner") return $("#sync-ordner") ? syncOrdner() : syncOrdnerGewaehlt();
  return {server: syncServer, github: syncGithub, freigabe: syncFreigabeWeg}[SYNC_WEG]();
}
// Dieses Gerät als Speicherort: Der Dienst öffnet ihn nur mit Sync-Passwort. Ohne Passwort erst Schritt 3, eingeschaltet wird danach (syncPasswortSchritt).
async function syncFreigabeWeg() {
  const s = await api("GET", "/abgleich").catch(() => null);
  if (s && !s.passwort) { await syncKarte(s); return true; }
  return syncFreigabe(true);
}
// Schritt 3: Passwort speichern und für den ersten Lauf merken (SYNC_PW_FUEHRUNG); beim Weg „Dieses Gerät als Speicherort“ danach die Freigabe einschalten.
async function syncPasswortSchritt() {
  const pw = $("#sync-pw1").value;
  if ((await syncPasswort()) !== true) return false;
  SYNC_PW_FUEHRUNG = pw;
  return SYNC_WEG !== "freigabe" || syncFreigabe(true);
}
// „Weiter“ in Schritt 2 (Weg speichern) und 3 (Sync-Passwort festlegen).
function syncWeiter() {
  if (SYNC_SCHRITT === 2) SYNC_DATEIEN_DA = false;                     // die Antwort auf das Speichern sagt neu, ob am Speicherort Dateien liegen
  return SYNC_SCHRITT === 2 ? syncSchrittNach(SYNC_PASSWORT_SCHRITT, syncWegSpeichern) : syncSchrittNach(SYNC_ERSTER_LAUF, syncPasswortSchritt);
}
// Startet die Führung mit der Wahl des Speicherorts.
function syncEinrichten() { SYNC_SCHRITT = 1; SYNC_DATEIEN_DA = false; syncKarte(); }
// Wählt den Weg (Schritt 1) und zeigt seine Angaben.
function syncWegWaehlen(weg) { SYNC_WEG = weg; SYNC_SCHRITT = 2; SYNC_DATEIEN_DA = false; syncKarte(); }
// Einen Schritt zurück; aus Schritt 4 zurück zu den Angaben (Schritt 3 erscheint nur ohne Passwort).
function syncZurueck() { SYNC_SCHRITT = SYNC_SCHRITT === SYNC_ERSTER_LAUF ? 2 : SYNC_SCHRITT - 1; syncKarte(); }
// Beendet die Führung ohne Änderung (zurück zum Leerzustand).
function syncAbbrechen() { SYNC_PW_FUEHRUNG = ""; SYNC_SCHRITT = null; syncKarte(); }
// Nach dem ersten Lauf: die heutigen Karten.
function syncFertig() { SYNC_PW_FUEHRUNG = ""; SYNC_SCHRITT = null; syncKarte(); }
// Zeigt statt der Führung alle heutigen Karten (alle Wege und Schalter auf einmal).
function syncAlleWege() { SYNC_PW_FUEHRUNG = ""; SYNC_SCHRITT = null; SYNC_ALLE = true; syncKarte(); }
