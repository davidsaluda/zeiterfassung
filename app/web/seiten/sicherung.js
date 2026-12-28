"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Ladezeile, solange Wiederherstellen oder das Passwort der Handy-Sicherung auf ein laufendes Synchronisieren warten (W1, bis zu 45 s)
const SICHERUNG_ERSETZEN_JA = "Alles ersetzen";
// Rückfrage vor jedem Wiederherstellen: Das Einspielen bekommt neue Fassungen (Db.wiederherstellen, neuester_stand) und gewinnt beim Synchronisieren.
const WIEDERHERSTELLEN_FOLGEN = "Der jetzige Stand wird vorher gesichert. Mit Synchronisieren gilt dieser Stand danach auf allen Geräten.";
// Satz zur laufenden Stempeluhr, die das Wiederherstellen ohne Buchung beendet hat (uhr_beendet: Beginn, ISO, auch mit Zeitzone wie vom Dienst; gelesen werden nur Datum und Uhrzeit); heute nur die Uhrzeit
const uhrBeendetText = start => start ? ` Die laufende Stempeluhr (seit ${start.slice(0, 10) === zeitHeuteIso() ? start.slice(11, 16) + " Uhr" : zeitpunktText(start)}) ist beendet. Bitte die Zeit seit dem Kommen nachtragen.` : "";
// Rückmeldung nach dem Wiederherstellen, erscheint nach dem Neuladen (nachDemLaden)
const wiederhergestelltText = r => `Wiederhergestellt: ${tage(r.tage)}.${uhrBeendetText(r.uhr_beendet)} Der Stand davor ist gesichert. Du kannst ihn unter „Wiederherstellen“ herunterladen.`;
// Eine Dateiwahl für beide Arten (U4): .db überall, .zsich (verschlüsselte Sicherung) dazu in Android und der Web-App ohne Server; Passwort nur für .zsich
const ZSICH_FASSUNGEN = ["android", "browser"];                       // nur dort gibt es /api/handysicherung
const WH_ARTEN_DB = ".db,application/octet-stream", WH_ARTEN_ALLE = ".db,.zsich,application/octet-stream", WH_ZSICH = ".zsich";
const HANDY_DB_TITEL = "Datenbank als Datei";                      // trennt in „Sichern“ die verschlüsselte Sicherung von der Datei .db
// Der Cloud-Ordner der Sicherung ist zugleich das Ziel des Synchronisierens (mobil/README, gemeinsames Ziel); die Karte sagt es (Abnahme 16.12.2026)
const HANDY_ORDNER_SYNC = "Derselbe Ordner dient auch zum Synchronisieren mit deinen anderen Geräten.";
const HANDY_ZIEL_TITEL = "Sicherung aus dem Ziel";                   // Teil der Karte „Wiederherstellen“, kein zweites „… wiederherstellen“
const DATUM_BINDESTRICH = /(\d)-(?=\d)/g;                            // Bindestrich zwischen Ziffern: im Dateinamen nicht umbrechen (U+2011)
const WH_LABEL_DB = "Sicherungsdatei von diesem Gerät (.db)", WH_LABEL_ALLE = "Sicherungsdatei (.db oder .zsich)";
const WH_ZSICH_TEXT = "Für ein neues Gerät oder nachdem der Speicher der App geleert wurde: die gespeicherte Datei (.zsich) wählen und das Passwort eingeben.";
const SICHERUNG_WARTEN = "Bitte warten. Synchronisiert die App gerade, kann das bis zu 45 Sekunden dauern.";
// Abschnitt „Daten prüfen“ (funktionen.md 10): Zeichen und Name je Schwere, nie nur die Farbe
const PRUEFEN_SCHWERE = {fehler: ["✕", "Fehler"], hinweis: ["!", "Hinweis"]};
const PRUEFEN_LAEDT = "Prüfe …";
// Befund ignorieren (Auftrag 01.12.2026): Knopf je Befund, darunter die ignorierten zum Einblenden; je Knopf [Text, Meldung danach]
const PRUEFEN_WEG = ["Nicht mehr anzeigen", "Befund ausgeblendet."];
const PRUEFEN_ZURUECK = ["Wieder anzeigen", "Befund wird wieder angezeigt."];
const PRUEFEN_IGNORIERT = "{n} ignoriert – anzeigen";
let pruefenStand = null;                                            // letzte Antwort von /pruefen: Liste bleibt stehen, wenn Ignorieren scheitert
// „App prüfen“ unter „Erweitert“ (Runde 2.7, seit U4 hinter dem Aufklapper): Ergebnis des Prüfdatensatzes
const APP_PRUEFEN_OK = "Alle Werte stimmen.";
const PRUEFEN_LAUFENDE_UHR = "Einträge in der Zeit der laufenden Stempeluhr, ";   // Fund von Daten prüfen, nur mit Modul Stempeluhr
// Abschnitt „Gelöschte Tage (Papierkorb)“ (A7, Name seit 09.12.2026, U12): geleerte Tage und gelöschte Einträge, 30 Tage wiederherstellbar; nur auf diesem Gerät
const PAPIERKORB_TEXT = "Geleerte Tage und gelöschte Einträge bleiben hier 30 Tage, danach löscht die App sie von selbst. Der Papierkorb gilt nur auf diesem Gerät.";
const PAPIERKORB_LEER = "Der Papierkorb ist leer.";
const PAPIERKORB_WEG = "wird am {datum} entfernt";                  // je Eintrag: der Tag, ab dem die App ihn endgültig löscht (Feld weg)
// N13 (12.12.2026): einen Eintrag sofort endgültig löschen statt 30 Tage zu warten, nur nach Rückfrage
const PAPIERKORB_LOESCHEN = "Endgültig löschen";
const PAPIERKORB_LOESCHEN_JA = "Eintrag endgültig löschen";       // Knopf der Rückfrage: Verb und Gegenstand (U23)
const PAPIERKORB_GELOESCHT = "Eintrag vom {datum} endgültig gelöscht.";
const PAPIERKORB_LOESCHEN_FRAGE = "Eintrag vom {datum} endgültig löschen?\n\nDer Eintrag verschwindet aus dem Papierkorb. Das lässt sich nicht rückgängig machen.";
// Am Handy über die Freigabe der Windows-App (FERN) gibt es keine Sicherungsdatei (wie routen_sicherung.SICHERUNG_NUR_AM_RECHNER)
const SICHERUNG_NUR_AM_RECHNER = "Sicherungsdateien gibt es nur am Rechner, in der App dort.";
// Seite „Sicherung“ in der Reihenfolge der Tätigkeit (U4, 10.12.2026): drei Karten Sichern, Wiederherstellen, Prüfen. Die verschlüsselte Sicherung
// (Handy, Web-App) setzt handySicherung als Teile in die Karten Sichern und Wiederherstellen; „App prüfen“ steht hinter „Erweitert“.
// Mit verschlüsselter Sicherung (ZSICH_FASSUNGEN) stehen die Karten verdeckt hinter einer Ladeanzeige, bis sichInfo ihren Teil eingesetzt hat: Sonst
// sprang die Seite nach etwa 1 s von der allgemeinen auf die Android-Karte, und ein Tipp traf ein anderes Element (Abnahme 16.12.2026).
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
// Fragt den Dienst nach Unstimmigkeiten (nur GET, ändert nichts) und zeigt das Ergebnis. Fehler: Meldung, keine Liste.
// Die Knöpfe der Befunde bindet die Box selbst (data-befund), weil ihre Schlüssel aus der Antwort kommen.
async function datenPruefen() {
  await pruefLauf("#pruefen-knopf", "#pruefen-ergebnis", "GET", "/pruefen", a => { pruefenStand = a; return pruefenListeHtml(a); });
  const box = $("#pruefen-ergebnis"); if (!box) return;
  box.onclick = ev => { const b = ev.target.closest("button[data-befund]"); if (b) befundSetzen(b.dataset.befund, b.dataset.an === "1", b); };
}
// Befund ignorieren (an true) oder wieder anzeigen: POST /pruefen/ignorieren, die Antwort ersetzt die Liste. Die ignorierten bleiben aufgeklappt,
// wenn sie es waren oder man dort „Wieder anzeigen“ drückte; der Fokus geht auf „N ignoriert“ bzw. den Knopf „Daten prüfen“ (die Zeile ist weg).
// Fehler: Meldung über der bisherigen Liste.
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
// Lässt die App den Prüfdatensatz in Wegwerf-Datenbanken rechnen und zeigt, wie viele Werte stimmen. POST, damit nur die eigene Seite ihn auslöst (ändert nichts).
function appPruefen() { return pruefLauf("#app-pruefen-knopf", "#app-pruefen-ergebnis", "POST", "/selbsttest", selbsttestHtml); }
// Gemeinsamer Ablauf beider Prüfungen: Knopf sperren, Ladezeile, Anfrage, Antwort mit alsHtml in die Box; Fehler (auch 429 „läuft schon“) als Meldung ohne Liste.
async function pruefLauf(knopfWahl, boxWahl, methode, pfad, alsHtml) {
  const knopf = $(knopfWahl);
  knopf.disabled = true; $(boxWahl).innerHTML = `<p class="hinweis">${PRUEFEN_LAEDT}</p>`;
  let html;
  try { html = alsHtml(await api(methode, pfad, methode === "GET" ? undefined : {})); } catch (e) { html = meldung(e.message); }
  const box = $(boxWahl); if (box) { box.innerHTML = html; beschriften(box); }          // die Seite kann inzwischen gewechselt sein
  knopf.disabled = false;
}
// Ergebnis von POST /api/selbsttest {anzahl, abweichungen: [{name, erwartet, gerechnet}]}: ein Satz, bei Abweichungen Zählzeile und Liste (Texte maskiert).
function selbsttestHtml(a) {
  if (!a.abweichungen.length) return `<p class="hinweis">${APP_PRUEFEN_OK}</p>`;
  const [zeichen, name] = PRUEFEN_SCHWERE.fehler;
  const zeile = x => `<li class="pf-fehler"><span class="pf-zeichen" aria-hidden="true">${zeichen}</span><span><span class="sr">${name}: </span>${esc(x.name)}: erwartet ${esc(x.erwartet)}, gerechnet ${esc(x.gerechnet)}</span></li>`;
  return `${meldung(`${a.anzahl - a.abweichungen.length} von ${a.anzahl} Werten stimmen.`)}<ul class="pruef-liste">${a.abweichungen.map(zeile).join("")}</ul>`;
}
// Ergebnis von GET /api/pruefen als Liste: je Fund Zeichen und Schwere, Text maskiert, Link nur zu Seiten der App (ZUTUN_ZIEL), daneben „Nicht mehr anzeigen“.
// Darunter die ignorierten als aufklappbare Liste (offen: aufgeklappt) mit „Wieder anzeigen“. Ohne sichtbare Funde ein Satz, der die ignorierten nennt.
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
// Eine Zeile der Liste: Zeichen, Text (Link nur zu Seiten der App) und ein eigener Knopf (nicht im Link), der den Text für den Screenreader nennt.
function pruefZeile(f, knopfText, an) {
  const [zeichen, name] = PRUEFEN_SCHWERE[f.schwere] || PRUEFEN_SCHWERE.fehler;
  const text = `<span class="sr">${name}: </span>${esc(f.text)}`;
  return `<li class="pf-${f.schwere === "hinweis" ? "hinweis" : "fehler"}"><span class="pf-zeichen" aria-hidden="true">${zeichen}</span>`
    + `${ZUTUN_ZIEL.test(f.ziel || "") ? `<a href="${esc(f.ziel)}">${text}</a>` : `<span>${text}</span>`}`
    + `<button type="button" class="leise pf-knopf" data-befund="${esc(f.schluessel)}" data-an="${an}" aria-label="${knopfText}: ${esc(f.text)}">${knopfText}</button></li>`;
}
// Zeitpunkt (ISO mit Zone) als Datum TT.MM.JJJJ in der Zeit des Geräts.
const tagText = t => new Date(t).toLocaleDateString("de-DE", {day: "2-digit", month: "2-digit", year: "numeric"});
// Lädt den Papierkorb (GET /api/papierkorb) in die Karte. fehler ({id, text}) meldet ein gescheitertes Wiederherstellen mit Datum direkt unter
// der Zeile dieses Eintrags, damit klar ist, welcher Tag gemeint ist; fehlt die Zeile inzwischen, steht die Meldung über der Liste.
// Die Knöpfe bindet die Karte selbst (data-korb), weil ihre Nummern aus der Antwort kommen.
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
// Eine Zeile: Datum, was der Tag hatte (Art, Zeit je Ort, Zahl der Einträge, Notiz), wann gelöscht und wann endgültig entfernt; alle Werte maskiert.
function papierkorbZeile(e) {
  const zeit = m => m ? zeitText(m) : "";
  const was = [e.art && ARTEN[e.art], e.ho || e.dst ? orteText(zeit(e.ho), zeit(e.dst)) : "", e.eintraege > 1 ? `${e.eintraege} Einträge` : "", e.notiz]
    .filter(Boolean).join(" · ");
  return `<div class="zeile"><span class="bez">${esc(de(e.datum))}<small>${esc(was ? was + " · " : "")}gelöscht ${esc(zeitpunktText(e.zeit))} · ${esc(PAPIERKORB_WEG.replace("{datum}", tagText(e.weg)))}</small></span>
    <span class="knoepfe"><button type="button" data-korb="${Number(e.id)}" aria-label="${esc(de(e.datum))} wiederherstellen">Wiederherstellen</button>
    <button type="button" class="leise gef" data-korb-weg="${Number(e.id)}" data-datum="${esc(e.datum)}" aria-label="${esc(de(e.datum))} endgültig löschen">${PAPIERKORB_LOESCHEN}</button></span></div>`;
}
// Holt einen Tag aus dem Papierkorb zurück. Ist er inzwischen neu belegt, meldet der Dienst das (409), und nichts ändert sich.
async function papierkorbZurueck(id, knopf) {
  knopf.disabled = true;
  try {
    const r = await api("POST", "/papierkorb/wiederherstellen", {id});
    seitenCacheLeeren(); toast(`${de(r.datum)} wiederhergestellt.`); papierkorbLaden();
  } catch (e) { papierkorbLaden({id, text: e.message}); }
}
// Löscht einen Eintrag nach Rückfrage sofort endgültig aus dem Papierkorb (POST /api/papierkorb/loeschen); der Tag selbst bleibt, wie er ist.
async function papierkorbLoeschen(id, datum, knopf) {
  if (!await frage(PAPIERKORB_LOESCHEN_FRAGE.replace("{datum}", de(datum)), PAPIERKORB_LOESCHEN_JA, true)) return;
  knopf.disabled = true;
  try {
    const r = await api("POST", "/papierkorb/loeschen", {id});
    toast(PAPIERKORB_GELOESCHT.replace("{datum}", de(r.datum))); papierkorbLaden();
  } catch (e) { papierkorbLaden({id, text: e.message}); }
}
// Zeigt die Ladezeile (W1) im Meldungsfeld einer Karte.
function wartenZeigen(box) { box.innerHTML = `<p class="hinweis" role="status">${SICHERUNG_WARTEN}</p>`; }
// Ersetzt alle Daten durch eine gewählte Sicherungsdatei (höchstens 5 MB), nach Rückfrage. Den alten Stand sichert die App vorher.
// Erst prüft der Dienst die Datei (pruefen: true, ersetzt nichts): Eine falsche Datei meldet er, bevor die App „Alles ersetzen?“ fragt.
// Eine verschlüsselte Sicherung (.zsich) geht mit Passwort an handyWiederDatei (eine Dateiwahl für beide, U4).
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
// Ist die gewählte Datei eine verschlüsselte Sicherung (Endung .zsich, Groß- und Kleinschreibung egal)?
// Nur wo zsichErlauben die Dateiwahl für .zsich geöffnet hat (ZSICH_FASSUNGEN); sonst geht jede Datei den Weg der .db (der Dienst lehnt Fremdes ab).
const istZsich = datei => !!datei && datei.name.toLowerCase().endsWith(WH_ZSICH) && $("#wh-datei").accept.includes(WH_ZSICH);
// Fehlerzeile, wenn die letzte Nachtsicherung gescheitert ist (Zeitpunkt aus GET /sicherung/info, nacht_fehler); sonst leer
const nachtFehler = zeit => zeit ? meldung(`Nachtsicherung am ${zeitpunktText(zeit)} fehlgeschlagen. Ordner „sicherung“ im Datenordner prüfen (Rechte, freier Platz).`) : "";
// Zeile „Letzte Probe“ (Wiederherstell-Probe nach der Sicherung, GET /sicherung/info, probe {zeit, ok}); gescheitert als Fehlerzeile, ohne Probe leer
const probeZeile = p => !p ? "" : p.ok ? `<div class="zeile"><span>Letzte Probe der Sicherung</span><b>${esc(zeitpunktText(p.zeit))}, in Ordnung</b></div>`
  : meldung(`Letzte Probe der Sicherung am ${zeitpunktText(p.zeit)} fehlgeschlagen: Die Sicherung ließ sich nicht fehlerfrei einspielen. Bitte „Daten prüfen“ starten. Die App probt erneut beim nächsten Start und nach der nächsten Nachtsicherung.`);

// Stand der Sicherungen: letzte Sicherung von Hand; in der Android-App und der Web-App ohne Server zusätzlich die Sicherung über das Konto des Geräts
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
// Deckt die Karten der Seite Sicherung auf und nimmt die Ladeanzeige weg (seiteSicherung); ohne verdeckte Karten ändert es nichts.
function sicherungAufdecken() {
  $("#sich-lade")?.remove();
  document.querySelectorAll("#sichern-karte,#wiederherstellen-karte,#pruefen-karte").forEach(k => { k.hidden = false; });
}
// Setzt die Teile „name“ (html, mehrere Elemente) als direkte Kinder vor das Element vor und ersetzt dort die alten Teile desselben Namens.
// Direkte Kinder der Karte, weil die Ränder am Handy nur für sie gelten (.card>…); getippte Eingaben der übrigen Karte bleiben stehen.
function teilSetzen(vor, name, html) {
  if (!vor) return;
  vor.parentNode.querySelectorAll(`:scope>[data-teil="${name}"]`).forEach(e => e.remove());
  const t = document.createElement("template"); t.innerHTML = html;
  for (const e of t.content.children) e.dataset.teil = name;
  vor.before(t.content); beschriften(vor.parentNode);
}
// Verschlüsselte Sicherung (Handy-Apps und eigenständige Web-App, U4): Ziel, letzte Sicherung, Automatik, Passwort und „Jetzt sichern“ als Teil der Karte
// „Sichern“, die Auswahl aus dem Ziel als Teil der Karte „Wiederherstellen“; dort nimmt die eine Dateiwahl auch .zsich.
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
// Teil der Karte „Sichern“: Ziel, letzte Sicherung, Automatik, Aufbewahren, Passwort, „Jetzt sichern“; darunter folgt die Datenbank als Datei.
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
// Teil der Karte „Wiederherstellen“: eine Sicherung aus dem Ziel wählen (Passwort nur bei fremden Geräten oder altem Passwort).
function handyZielHtml(s) {
  const wahl = s.sicherungen.map(x => `<option value="${esc(x.name)}">${esc(zeitpunktText(x.zeit))}${x.eigene ? "" : " (anderes Gerät)"}, ${Math.max(1, Math.round(x.bytes / 1024))} KB</option>`).join("");
  return `<h3 class="unter">${HANDY_ZIEL_TITEL}</h3>
      <p class="hinweis">Ersetzt alle Einträge und Einstellungen. Der jetzige Stand wird vorher automatisch gesichert.</p>
      ${wahl ? `<label for="hs-datei">Sicherung</label><select id="hs-datei">${wahl}</select>
      ${pwForm(`<label for="hs-pw3">Passwort der Sicherung (nur nötig bei Sicherungen von einem anderen Gerät oder mit einem früheren Passwort)</label><input type="password" id="hs-pw3" autocomplete="current-password">`)}
      <div class="knoepfe"><button class="gef" ${kl("handyWieder")}>Aus Sicherung wiederherstellen …</button></div>` : `<p class="hinweis">Im Ziel liegt noch keine Sicherung.</p>`}
      <div id="hs-wh-meldung"></div>`;
}
// Android und Web-App ohne Server: Die eine Dateiwahl nimmt auch .zsich; Hinweis zur gespeicherten Datei sichtbar.
function zsichErlauben() {
  const f = $("#wh-datei"); if (!f) return;
  f.accept = WH_ARTEN_ALLE; $("#wh-label").textContent = WH_LABEL_ALLE; $("#wh-zsich").hidden = false;
}
// Schickt eine geänderte Einstellung der verschlüsselten Sicherung an die App und zeichnet die Karte neu.
async function handySetzen(werte) {
  try { handySicherung(await api("PUT", "/handysicherung", werte)); }
  catch (e) { await handySicherung(); kastenFehler($("#hs-meldung"), e.message); }
}
// Schaltet die automatische verschlüsselte Sicherung an oder aus.
function handyAuto(an) { handySetzen({auto: an}); }
// Stellt ein, wie oft automatisch gesichert wird.
function handyRhythmus(wert) { handySetzen({rhythmus: wert}); }
// Stellt ein, wie viele Sicherungen aufbewahrt werden.
function handyBehalten(wert) { handySetzen({behalten: +wert}); }
// Erstellt die verschlüsselte Sicherung sofort.
async function handyJetzt() {
  const box = $("#hs-meldung"); box.innerHTML = `<p class="hinweis">Sicherung läuft …</p>`;
  try { const s = await api("POST", "/handysicherung/jetzt", {}); handySicherung(s, s.plattform === "browser" ? "Sicherung erstellt. Jetzt als Datei speichern." : "Gesichert."); }
  catch (e) { await handySicherung(); if ($("#hs-meldung")) $("#hs-meldung").innerHTML = ""; }      // der Fehler steht unter „Letzte Sicherung“
}
// Legt das Passwort der Sicherung fest (dasselbe wie für Sync, beide Eingaben gleich). Unter SYNC_PASSWORT_ALT_MIN Zeichen weist die Seite selbst ab;
// ob ein kürzeres als SYNC_PASSWORT_MIN gilt (passt es zu vorhandenen Sync-Dateien?), entscheidet der Kern.
async function handyPasswort() {
  const box = $("#hs-pw-meldung"), a = $("#hs-pw1").value, b = $("#hs-pw2").value;
  if (a.length < SYNC_PASSWORT_ALT_MIN) { formFehler(box, `Das Passwort braucht mindestens ${SYNC_PASSWORT_MIN} Zeichen.`, {feld: $("#hs-pw1")}); return; }
  if (a !== b) { formFehler(box, "Die beiden Eingaben sind verschieden.", {feld: $("#hs-pw2")}); return; }
  wartenZeigen(box);
  try { await handySicherung(await api("POST", "/handysicherung/passwort", {passwort: a, belege: await netzBelege(a)})); syncKarte();
    // die Karte ist neu gezeichnet, die Rolllage sprang dabei: zur Bestätigung rollen, sonst sieht man keine Rückmeldung (Abnahme 16.12.2026)
    $("#hs-pw-meldung").innerHTML = `<p class="hinweis">Passwort festgelegt. Notiere es jetzt an einem sicheren Ort.</p>`; $("#hs-pw-meldung").scrollIntoView({block: "center"}); }
  catch (e) { formFehler(box, e.message); }
}
// Stellt aus einer Sicherung im Ziel wieder her, nach Rückfrage. Das Passwort braucht es nur bei fremden Geräten oder altem Passwort.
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

// Liest die Datei und lässt sie vom Dienst unter pfad prüfen (pruefen: true, ersetzt nichts), bevor die App „Alles ersetzen?“ fragt; mehr: weitere
// Felder (Passwort). Rückgabe: die Datei als Base64 oder null, dann steht die Meldung in box.
async function dateiVorpruefen(box, datei, pfad, mehr = {}) {
  wartenZeigen(box);
  try {
    const daten = await dateiBase64(datei);
    await api("POST", pfad, {pruefen: true, daten, ...mehr});
    box.innerHTML = "";
    return daten;
  } catch (e) { box.innerHTML = meldung(e.message); return null; }
}
// Stellt aus einer gewählten Sicherungsdatei (.zsich, höchstens 5 MB) mit Passwort wieder her, nach Prüfung und Rückfrage (aus wiederherstellen, eine Dateiwahl).
// Die Prüfung liest nur den Kopf und ob ein Passwort nötig ist (sicherung.vorpruefen); ein falsches Passwort meldet erst das Wiederherstellen.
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

// Öffnet die Dateiwahl für die Sicherungsdatei.
function dateiWaehlen() { $("#wh-datei").click(); }
// Zeigt den Namen der gewählten Sicherungsdatei; das Passwortfeld erscheint nur bei einer verschlüsselten Sicherung (.zsich).
function dateiNameZeigen(wert, feld) {
  const d = feld.files[0];
  $("#wh-fehler").innerHTML = "";                                   // Meldung zur vorigen Datei gilt nicht mehr
  $("#wh-name").textContent = d ? d.name.replace(DATUM_BINDESTRICH, "$1\u2011") : "keine Datei gewählt";   // Datum „2026-11-18“ bleibt zusammen
  document.querySelectorAll(".wh-pw").forEach(e => { e.hidden = !istZsich(d); });
}
