"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen › Über die App: Version, Fassung, neue Version (Update-Prüfung) und das Fehlerprotokoll dieses Geräts (grundlage.js fehlerListe, fehlerMerken).
const FEHLER_HINWEIS = "Hier merkt sich die App die letzten " + FEHLER_MAX + " unerwarteten Fehler, nur auf diesem Gerät. Sie sendet nichts. Zeiten, Daten, Pfade, Adressen und zitierte Texte fallen vorher weg. Zum Melden eines Fehlers „Kopieren“ wählen und den Text weitergeben.";
const FEHLER_LEER = "Keine Fehler aufgezeichnet.", FEHLER_LEEREN_FRAGE = "Fehlerprotokoll leeren? Die Liste lässt sich danach nicht wiederherstellen.";
// Knopf „Jetzt auf Update prüfen“ (T6b, 10.12.2026) und seine Ergebnisse
const UPDATE_JETZT_KNOPF = "Jetzt auf Update prüfen", UPDATE_AKTUELL = "Aktuell. Du hast die neueste Version.";
const UPDATE_GITHUB_FEHLT = "GitHub war nicht erreichbar. Bitte später noch einmal.", UPDATE_WEB_FEHLT = "Keine Verbindung. Bitte später noch einmal.";
const UPDATE_WEB_HINWEIS = "Die App holt neue Versionen von ihrer eigenen Adresse, nicht von GitHub.";
const UPDATE_WEB_PRIVAT = "In diesem Browser-Fenster lässt sich nicht nach Updates fragen (privater Modus?).";
const UPDATE_WEB_NEU = "Neue Version gefunden. Oben steht gleich „Neue Version bereit“; „Neu laden“ holt sie.";
const UPDATE_SERVER_ZIP = ZUTUN_RELEASE_DATEIEN[2];          // Server (Docker, nur Admins): die Zip im neuesten Release, nur als Link
let updateMitDienst = false;                                  // fragt der Dienst bei GitHub (Karte mit Schaltern) oder die Web-App ihre eigene Adresse?
// Unterseite „Über die App“: Karte „Version“ mit Versionsnummer und Fassung, darunter „Neue Version“ (Schalter nur, wo GET /update antwortet;
// Web-App und Server ohne Admin nur der Knopf „Jetzt auf Update prüfen“) und das Fehlerprotokoll. Lädt nur GET /update.
async function einstUeber() {
  const u = await api("GET", "/update").catch(() => null);   // die Web-App ohne Datenordner kennt /update nicht
  einstBinden({"up-an": ["change", updateSchalten], "up-auto": ["change", updateAutoSchalten]});
  updateMitDienst = !!u?.verfuegbar;
  return `<div class="card"><h2>Version</h2>
    <div class="zeile"><span>Versionsnummer</span><b class="app-version">${esc(versionText(APP_VERSION) || "–")}</b></div>
    <div class="zeile"><span>Fassung</span><b>${esc(FASSUNG_NAMEN[PLATTFORM] || PLATTFORM)}</b></div></div>${updateKarte(u)}${fehlerKarte(fehlerListe())}`;
}
// Karte „Neue Version“: Schalter der Update-Prüfung je Gerät, nur in der Windows- und der Android-App (u.verfuegbar); die Abfrage macht nur der Server.
// Selbst-Update (Schnittstelle U, 08.12.2026): u.art "still"/"dialog" zeigt den Schalter „Updates automatisch installieren“, ein geprüftes Paket
// (u.bereit) mit „Jetzt installieren“ und den letzten Fehler (fester Text des Dienstes); "link" (Server, Web-App) wie bisher nur den Hinweis.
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
// Web-App (ohne Server und Server ohne Admin): nur der Knopf, er fragt die eigene Adresse (versionJetzt). Windows über den Fern-Anschluss: nichts.
function updateWebKarte() {
  if (!MIT_VERSIONSPRUEFUNG.includes(PLATTFORM)) return "";
  return `<div class="card"><h2>Neue Version</h2><p class="hinweis">${UPDATE_WEB_HINWEIS}</p>${updateJetztHtml()}</div>`;
}
// Ergebnis (Ansage für Screenreader über role="status") und Knopf „Jetzt auf Update prüfen“; der Knopf steht zuletzt, denn nur Knöpfe als letztes
// Kind bekommen den Abstand zum Kartenrand (.card>.knoepfe).
function updateJetztHtml() {
  return `<div id="up-ergebnis" role="status"></div><div class="knoepfe"><button type="button" ${kl("updateJetzt")}>${UPDATE_JETZT_KNOPF}</button></div>`;
}
// „Jetzt auf Update prüfen“: Windows, Android und Server-Admins fragen über den Dienst sofort bei GitHub (POST /update/pruefen), danach zeichnet
// die Karte den neuen Stand; die Web-App fragt ihre eigene Adresse. Ergebnis oder Fehler (z. B. zu früh) stehen unter dem Knopf, nur feste Texte
// und maskierte Werte.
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
// Text zum Ergebnis der Web-App: neue Version gefunden oder aktuell.
const updateWebErgebnis = neu => `<p class="hinweis">${neu ? UPDATE_WEB_NEU : UPDATE_AKTUELL}</p>`;
// Text zum Ergebnis der Abfrage bei GitHub (r: Antwort von POST /update/pruefen): aktuell, nicht erreichbar oder „Version X verfügbar“. Der
// Server bekommt nur den Link zur Zip, denn „neuere Version“ sagt schon die neu gezeichnete Karte. Windows/Android: Laden, Fehler und
// geladenes Paket nennt die Karte, hier stünde es doppelt.
function updateGithubErgebnis(r) {
  if (r.ergebnis === "aktuell") return `<p class="hinweis">${UPDATE_AKTUELL}</p>`;
  if (r.ergebnis !== "neu") return meldung(UPDATE_GITHUB_FEHLT);
  if (r.art === "link") return `<p class="hinweis"><a href="${UPDATE_SERVER_ZIP}" target="_blank" rel="noopener">Jetzt aktualisieren</a></p>`;
  return `<p class="hinweis">Version ${esc(versionText(r.neueste))} verfügbar.</p>`;
}
// Schaltet die Update-Prüfung dieses Geräts; aus verwirft ein geladenes Paket (darum neu zeichnen). Bei einem Fehler springt der Schalter zurück.
async function updateSchalten(feld) {
  const an = feld.checked;
  try { await api("PUT", "/update", {an}); toast(an ? "Update-Prüfung an." : "Update-Prüfung aus."); zeigen(); }
  catch (e) { feld.checked = !an; $("#up-fehler").innerHTML = meldung(e.message); }
}
// Schaltet „Updates automatisch installieren“; aus verwirft ein geladenes Paket. Bei einem Fehler springt der Schalter zurück.
async function updateAutoSchalten(feld) {
  const auto = feld.checked;
  try { await api("PUT", "/update", {auto}); toast(auto ? "Updates werden automatisch installiert." : "Updates nur mit Hinweis."); zeigen(); }
  catch (e) { feld.checked = !auto; $("#up-fehler").innerHTML = meldung(e.message); }
}
// „Jetzt installieren“: Windows beendet sich, das Hilfsprogramm tauscht und startet die neue Version; Android übergibt an die Hülle (Brücke updateInstallieren).
async function updateInstallieren() {
  try {
    const r = await api("POST", "/update/installieren", {});
    if (r.huelle) window.ZeiterfassungHuelle?.updateInstallieren?.();
    else toast("Die App beendet sich und startet gleich in der neuen Version.");
  } catch (e) { $("#up-fehler").innerHTML = meldung(e.message); }
}
// Karte „Fehlerprotokoll“: Hinweis, Liste (neueste zuerst) mit „Kopieren“ und „Leeren“, sonst der Leer-Text.
function fehlerKarte(liste) {
  return `<div class="card" id="fehler-karte"><h2>Fehlerprotokoll</h2><p class="hinweis">${FEHLER_HINWEIS}</p>
    ${liste.length ? `<div id="fehler-liste">${liste.map(fehlerZeile).join("")}</div>
    <div class="knoepfe"><button ${kl("fehlerKopieren")}>Kopieren</button><button ${kl("fehlerLeeren")}>Leeren</button></div>` : `<p class="leer">${FEHLER_LEER}</p>`}</div>`;
}
// Eine Zeile des Protokolls; jedes Feld maskiert, denn der Speicher des Geräts ist ungeprüft.
function fehlerZeile(f) {
  return `<div class="zeile"><span class="bez">${esc(f.text)}<small>${esc(zeitpunktText(f.zeit))} · Seite ${esc(NAMEN[f.seite] || f.seite || "–")} · Version ${esc(versionText(f.version) || "–")} · ${esc(FASSUNG_NAMEN[f.fassung] || f.fassung)}</small></span></div>`;
}
// Das Protokoll als Text, eine Zeile je Fehler (zum Weitergeben).
const fehlerText = liste => liste.map(f => [zeitpunktText(f.zeit), f.seite, f.text, f.version, f.fassung].join(" · ")).join("\n");
// „Kopieren“: in die Zwischenablage; ohne Zugriff (Seite nicht über HTTPS) wird die Liste markiert, damit man selbst kopiert.
async function fehlerKopieren() {
  try { await navigator.clipboard.writeText(fehlerText(fehlerListe())); toast("Fehlerprotokoll kopiert."); }
  catch (e) { getSelection().selectAllChildren($("#fehler-liste")); toast("Kopieren ging nicht. Die Liste ist markiert, bitte selbst kopieren."); }
}
// „Leeren“: vergisst nach Rückfrage alle gemerkten Fehler dieses Geräts (lässt sich nicht rückgängig machen).
async function fehlerLeeren() {
  if (!await frage(FEHLER_LEEREN_FRAGE, "Protokoll leeren", true)) return;
  speicher.s(FEHLER_SPEICHER, "[]"); toast("Fehlerprotokoll geleert."); zeigen();
}
