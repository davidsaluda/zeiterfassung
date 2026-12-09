"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen, Unterseite „Geräte und Anmeldung“: Dieses Gerät, Person, Meine Geräte, Personen verwalten (nur hinter dem Anmeldedienst) und die Update-Prüfung.
const ZUGANG_LOESCHEN = "Zugang löschen";   // Knopf und Rückfrage: eigener Zugang und Zugang einer Person
// Karte „Person“ in „Einstellungen“, nur hinter dem Anmeldedienst: Der Anzeigename gehört dem Anmeldedienst (die Person hat dort eine ID), die App ändert ihn nur.
function personKarte() {
  if (!PERSON) return "";
  return `<div class="card"><h2>Person</h2>
    <label for="ps-name">Angezeigter Name (auf der Anmeldeseite und bei „Abmelden“)</label><input type="text" id="ps-name" maxlength="80" autocomplete="name" value="${esc(PERSON)}">
    <div class="knoepfe"><button type="button" class="prim" ${kl("personUmbenennen")}>Namen speichern</button></div>
    <label for="ps-benutzer">Benutzername oder E-Mail-Adresse</label><input type="text" id="ps-benutzer" maxlength="80" autocomplete="username" autocapitalize="none" spellcheck="false" value="${esc(BENUTZER)}">
    <div class="knoepfe"><button type="button" ${kl("benutzerAendern")}>Benutzernamen speichern</button><button type="button" ${kl("personAbmelden")}>Abmelden</button></div>
    <div id="ps-meldung" role="status"></div>
    <details class="auf"><summary>Meinen Zugang löschen</summary>
      <p class="hinweis">Dein Zugang verschwindet, deine Daten kommen in den Papierkorb des Servers. Ein Admin kann sie dort wiederherstellen oder endgültig löschen.</p>
      <label for="ps-loeschen-pw">Zur Bestätigung dein Passwort</label><input type="password" id="ps-loeschen-pw" autocomplete="current-password">
      <div class="knoepfe"><button type="button" class="gef" ${kl("selbstLoeschen")}>${ZUGANG_LOESCHEN}</button></div></details></div>`;
}
// Ändert den angezeigten Namen beim Anmeldedienst (eigene Person). Der Anmeldedienst prüft und meldet Fehler als Text; die Eingabe bleibt bei einem Fehler stehen.
async function personUmbenennen() {
  const name = $("#ps-name").value.trim();
  const d = await anAnmeldedienst("pfoertner/name", {name}, "Bitte einen Namen eingeben.", "Der Name ließ sich nicht ändern.", "#ps-name");
  if (!d) return;
  PERSON = d.name || name;
  const text = `Abmelden (${PERSON})`, k = $("#abmelden-knopf"), n = $("#nav-abmelden");
  if (k) { k.setAttribute("aria-label", text); k.title = text; }
  if (n) n.innerHTML = sym("abmelden") + esc(text);
  toast("Name gespeichert.");
}
// Sendet eine Änderung an den Anmeldedienst (JSON-Kopf, eigene Person) und zeigt seinen Fehlertext maskiert in der Karte, am Eingabefeld feld (Fokus dort);
// Eingaben bleiben stehen. Rückgabe: Antwort oder null.
async function anAnmeldedienst(pfad, daten, leerText, fehlerText, feld) {
  const box = $("#ps-meldung");
  if (!Object.values(daten)[0]) { formFehler(box, leerText, {feld: $(feld)}); return null; }
  let r, d;
  try { r = await fetch(pfad, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(daten)}); d = await r.json().catch(() => ({})); }
  catch (e) { formFehler(box, KEINE_VERBINDUNG); return null; }
  if (!r.ok) { formFehler(box, d.fehler || fehlerText, {feld: $(feld)}); return null; }
  eingabeGespeichert();   // eigenes fetch statt api(): sonst bliebe der Merker und der nächste Sync meldete „Neuer Stand“ ohne Grund
  box.innerHTML = ""; return d;
}
// Ändert den Benutzernamen (Anmeldename) beim Anmeldedienst; die Person bleibt dieselbe, weil sie an ihrer festen ID hängt.
async function benutzerAendern() {
  const benutzer = $("#ps-benutzer").value.trim().toLowerCase();
  const d = await anAnmeldedienst("pfoertner/benutzer", {benutzer}, "Bitte einen Benutzernamen eingeben.", "Der Benutzername ließ sich nicht ändern.", "#ps-benutzer");
  if (!d) return;
  BENUTZER = d.benutzer || benutzer; $("#ps-benutzer").value = BENUTZER;
  toast("Benutzername gespeichert.");
}
// Löscht den eigenen Zugang beim Anmeldedienst (nur mit Passwort; Daten in den Papierkorb) und lädt neu: Danach kommt die Anmeldeseite.
async function selbstLoeschen() {
  if (!await frage("Deinen Zugang wirklich löschen? Du wirst abgemeldet.", ZUGANG_LOESCHEN, true)) return;
  const d = await anAnmeldedienst("pfoertner/selbst-loeschen", {passwort: $("#ps-loeschen-pw").value}, "Bitte dein Passwort eingeben.", "Der Zugang ließ sich nicht löschen.", "#ps-loeschen-pw");
  if (!d) return;
  seitenCacheLeeren(); location.reload();
}
const PERSONEN_KORB_LEER = "Der Papierkorb ist leer.";       // Papierkorb des Servers (gelöschte Personen), nicht der Tage auf diesem Gerät
const NEU_ANLEGEN_OFFEN = "Offen: Wer die Anmeldeseite erreicht, kann sich selbst anlegen. Sperre das, wenn alle Personen angelegt sind.";   // U14
// Karte „Personen verwalten“ in „Einstellungen“, nur für Admins hinter dem Anmeldedienst: Liste mit Sperren, Passwort zurücksetzen, Admin-Recht, Löschen,
// dazu der Schalter für „Neu anlegen“ und der Papierkorb. Alle Rechte prüft der Anmeldedienst; die Karte zeigt nur an.
async function adminKarte() {
  if (!PERSON || !ADMIN) return "";
  let d;
  try { const r = await fetch("pfoertner/personen", {headers: {"Accept": "application/json"}}); if (!r.ok) return ""; d = await r.json(); } catch (e) { return ""; }
  const zeile = p => `<div class="profil"><div class="zeile"><span>${esc(p.anzeige)} <small>${esc(p.benutzer)}${p.admin ? " · Admin" : ""}${p.gesperrt ? " · gesperrt" : ""}${p.passwort_offen ? " · Passwort offen" : ""}${Number(p.geraete) ? ` · ${anzahl(Number(p.geraete), "Gerät", "Geräte")}` : ""}</small></span></div>
    <div class="knoepfe"><button type="button" ${kl("adminSperren", p.id, !p.gesperrt)}>${p.gesperrt ? "Entsperren" : "Sperren"}</button><button type="button" ${kl("adminPasswort", p.id, p.anzeige)}>Passwort zurücksetzen</button>
    <button type="button" ${kl("adminRolle", p.id, !p.admin)}>${p.admin ? "Admin-Recht nehmen" : "Zum Admin machen"}</button><button type="button" class="gef" ${kl("adminLoeschen", p.id, p.anzeige)}>Löschen</button></div></div>`;
  const korb = (d.papierkorb || []).map((k, i) => `<div class="profil"><div class="zeile"><span>${esc(k.name)} <small>${esc(korbDatum(k.datum))} · ${esc(korbGroesse(k.groesse))}</small></span></div>
    <label for="pk-b-${i}">Benutzername beim Wiederherstellen</label><input type="text" id="pk-b-${i}" maxlength="80" autocapitalize="none" spellcheck="false">
    <div class="knoepfe"><button type="button" ${kl("adminPapierkorbZurueck", k.name, i)}>Wiederherstellen</button><button type="button" class="gef" ${kl("adminPapierkorbLeeren", k.name)}>Endgültig löschen</button></div></div>`).join("");
  return `<div class="card"><h2>Personen verwalten</h2>
    ${(d.personen || []).map(zeile).join("")}
    <div class="zeile"><span>„Neu anlegen“ auf der Anmeldeseite</span><button type="button" ${kl("adminNeuAnlegen", !d.neu_anlegen_offen)}>${d.neu_anlegen_offen ? "Sperren" : "Freigeben"}</button></div>
    ${d.neu_anlegen_offen ? `<p class="hinweis">${NEU_ANLEGEN_OFFEN}</p>` : ""}
    <h3 class="unter">Papierkorb</h3>${korb || leerHtml(PERSONEN_KORB_LEER)}
    <div id="ad-meldung" role="status"></div></div>`;
}
// Karte „Meine Geräte“, nur hinter dem Anmeldedienst: Desktop- und Android-Apps, die mit diesem Server synchronisieren. Entfernen macht ihren Schlüssel sofort ungültig.
async function geraeteKarte() {
  if (!PERSON) return "";
  let d, fehler = "";
  try { const r = await fetch("pfoertner/geraete", {headers: {"Accept": "application/json"}}); d = await r.json().catch(() => ({})); if (!r.ok) fehler = d.fehler || GERAETE_FEHLER; }
  catch (e) { fehler = KEINE_VERBINDUNG_LADEN; }
  const liste = fehler ? meldung(fehler) : (d.geraete || []).map(g => `<div class="zeile geraet"><span>${esc(g.name)}<br><small>angemeldet seit ${esc(geraetSeit(g.seit))}</small></span><button type="button" class="gef" ${kl("geraetEntfernen", g.id, g.name)}>Entfernen</button></div>`).join("")
    || leerHtml(GERAETE_KEINS);
  return `<div class="card"><h2>Meine Geräte</h2><p class="hinweis">Diese Geräte tauschen deine Daten mit diesem Server aus. Ein neues Passwort meldet alle ab.</p>${liste}<div id="gr-meldung" role="status"></div></div>`;
}
const GERAETE_FEHLER = "Die Geräte ließen sich nicht laden.";
const GERAETE_KEINS = "Noch kein Gerät angemeldet. In der Windows- oder Android-App unter Daten → Synchronisieren die Adresse dieses Servers mit Benutzername und Passwort eintragen.";
// Datum vom Anmeldedienst (JJJJ-MM-TT) deutsch als TT.MM.JJJJ.
const geraetSeit = d => { const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(String(d)); return m ? `${m[3]}.${m[2]}.${m[1]}` : String(d); };
// Entfernt ein eigenes Gerät beim Anmeldedienst, nach Rückfrage; das Gerät muss sich danach neu anmelden.
async function geraetEntfernen(id, name) {
  if (await frage(`${name} entfernen? Das Gerät synchronisiert erst nach einer neuen Anmeldung wieder.`, "Gerät entfernen", true)) adminSenden("pfoertner/geraet-entfernen", {id}, "Gerät entfernt", "#gr-meldung");
}
// Papierkorb: Datum vom Anmeldedienst (JJJJ-MM-TTTHH:MM) deutsch als TT.MM.JJJJ HH:MM.
const korbDatum = d => { const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(String(d)); return m ? `${m[3]}.${m[2]}.${m[1]} ${m[4]}` : String(d); };
// Papierkorb: Größe in Bytes deutsch als KB oder MB mit Komma; geschütztes Leerzeichen, damit die Einheit nicht allein umbricht.
const korbGroesse = b => { const n = Number(b) || 0; return n >= 1048576 ? `${komma((n / 1048576).toFixed(1))} MB` : `${Math.max(1, Math.round(n / 1024))} KB`; };
// Schickt eine Aktion an den Anmeldedienst und zeichnet die Seite danach neu; Fehlertexte des Anmeldedienstes erscheinen maskiert im Meldungsfeld der Karte (box).
// Liefert der Anmeldedienst einen Einmal-Code (Kopf CODE_KOPF, nach Zurücksetzen und Wiederherstellen), zeigt das Blatt ihn danach einmal für wer.
async function adminSenden(pfad, daten, erfolg, box = "#ad-meldung", wer = "") {
  let r, d;
  try { r = await fetch(pfad, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(daten)}); d = await r.json().catch(() => ({})); }
  catch (e) { $(box).innerHTML = meldung(KEINE_VERBINDUNG); return; }
  if (!r.ok) { $(box).innerHTML = meldung(d.fehler || "Das ging nicht."); return; }
  const code = r.headers.get(CODE_KOPF);
  toast(d.hinweis ? `${erfolg}. ${d.hinweis}` : erfolg); await zeigen();
  if (code) codeBlatt(erfolg, wer, code);
}
// Kopf mit dem Einmal-Code (anmeldedienst.py CODE_KOPF); der Körper bleibt {"ok": true}, damit ältere Apps nicht brechen.
const CODE_KOPF = "X-Zeiterfassung-Code";
// Zeigt den Einmal-Code einmal im Blatt mit Kopierknopf. Der Code kommt nur per textContent ins Blatt; jedes Schließen (Fertig, Esc, Tipp daneben) leert es,
// damit er nicht unsichtbar im DOM bleibt. Ohne den Code kann die Person nach dem Zurücksetzen kein Passwort festlegen.
function codeBlatt(titel, wer, code) {
  blatt(`<h3>${esc(titel)}</h3>${wer ? `<p class="hinweis">${esc(wer)}</p>` : ""}<p>Einmal-Code für die Person:</p><p class="ad-code" id="ad-code"></p>
    <p>Sie braucht ihn beim nächsten Anmelden. Nach dem Schließen zeigt die App den Einmal-Code nicht noch einmal.</p>
    <div class="knoepfe"><button type="button" class="prim" id="ad-code-kopieren" aria-label="Code kopieren">Kopieren</button><button type="button" id="ad-code-fertig">Fertig</button></div>`);
  $("#ad-code").textContent = code;
  $("#ad-code-kopieren").onclick = codeKopieren;
  $("#ad-code-fertig").onclick = blattZu;
  blattZuRueck = () => { $("#blatt-inh").replaceChildren(); return false; };
}
// Kopiert den Einmal-Code; ohne Zugriff auf die Zwischenablage (Seite nicht über HTTPS) wird er markiert, damit die Person ihn selbst kopiert.
async function codeKopieren() {
  try { await navigator.clipboard.writeText($("#ad-code").textContent); toast("Code kopiert."); }
  catch (e) { getSelection().selectAllChildren($("#ad-code")); toast("Kopieren ging nicht. Der Code ist markiert, bitte selbst kopieren."); }
}
// Löscht eine Person (Dienst stoppt, Daten in den Papierkorb), nach Rückfrage.
async function adminLoeschen(id, name) {
  if (await frage(`${name} löschen? Der Zugang verschwindet, die Daten kommen in den Papierkorb.`, ZUGANG_LOESCHEN, true)) adminSenden("pfoertner/admin/loeschen", {id}, "Gelöscht");
}
// Setzt das Passwort einer Person auf „beim nächsten Anmelden festlegen“ (der Admin sieht nie ein Passwort, nur den Einmal-Code dafür).
async function adminPasswort(id, wer) { adminSenden("pfoertner/admin/passwort-zuruecksetzen", {id}, "Passwort zurückgesetzt", undefined, wer); }
// Sperrt oder entsperrt eine Person, ohne Daten zu löschen.
async function adminSperren(id, gesperrt) { adminSenden("pfoertner/admin/sperren", {id, gesperrt}, gesperrt ? "Gesperrt" : "Entsperrt"); }
// Gibt oder nimmt das Admin-Recht (den letzten Admin schützt der Anmeldedienst).
async function adminRolle(id, admin) { adminSenden("pfoertner/admin/rolle", {id, admin}, admin ? "Ist jetzt Admin" : "Admin-Recht genommen"); }
// Schaltet „Neu anlegen“ auf der Anmeldeseite frei oder sperrt es.
async function adminNeuAnlegen(offen) { adminSenden("pfoertner/admin/neu-anlegen", {offen}, offen ? "Neu anlegen ist frei" : "Neu anlegen ist gesperrt"); }
// Löscht einen Eintrag im Papierkorb endgültig, nach Rückfrage.
async function adminPapierkorbLeeren(name) {
  if (await frage(`${name} endgültig löschen? Das lässt sich nicht rückgängig machen.`, "Endgültig löschen", true)) adminSenden("pfoertner/admin/papierkorb/leeren", {name}, "Endgültig gelöscht");
}
// Stellt einen Eintrag aus dem Papierkorb als neue Person wieder her (Passwort mit Einmal-Code beim ersten Anmelden).
async function adminPapierkorbZurueck(name, i) {
  const benutzer = ($(`#pk-b-${i}`).value || "").trim().toLowerCase();
  if (!benutzer) { formFehler($("#ad-meldung"), "Bitte einen Benutzernamen eingeben.", {feld: $(`#pk-b-${i}`)}); return; }
  adminSenden("pfoertner/admin/papierkorb/zurueck", {name, benutzer}, "Wiederhergestellt", undefined, benutzer);
}
// Karte „Neue Version“: Schalter der Update-Prüfung je Gerät, nur in der Windows- und der Android-App (u.verfuegbar); die Abfrage macht nur der Server.
// Selbst-Update (Schnittstelle U, 08.12.2026): u.art "still"/"dialog" zeigt den Schalter „Updates automatisch installieren“, ein geprüftes Paket
// (u.bereit) mit „Jetzt installieren“ und den letzten Fehler (fester Text des Dienstes); "link" (Server, Web-App) wie bisher nur den Hinweis.
function updateKarte(u) {
  if (!u || !u.verfuegbar) return "";
  const selbst = u.art === "still" || u.art === "dialog";
  const stand = u.zuletzt ? `Zuletzt gefragt am ${esc(geraetSeit(u.zuletzt))}${u.neueste ? `, neueste Version ${esc(u.neueste)}` : ""}.` : "Noch nicht gefragt.";
  const neu = !u.neuer || (selbst && u.bereit) ? "" : selbst && u.auto && !u.fehler ? " Die App lädt die neue Version im Hintergrund."
    : " Es gibt eine neuere Version. Die Übersicht zeigt den Hinweis unter „Zu tun“.";   // bereit: steht darunter; nach einem Fehler gilt der Hinweis
  const auto = !selbst ? "" : `<div class="zeile"><span>Updates automatisch installieren<br><small>lädt die neue Version von GitHub, prüft ihre Signatur und installiert sie beim nächsten Start</small></span><input type="checkbox" id="up-auto" ${u.auto ? "checked" : ""} aria-label="Updates automatisch installieren"></div>`;
  const bereit = !selbst || !u.bereit ? "" : `<p class="hinweis">Version ${esc(u.bereit)} ist geladen und geprüft. Sie wird beim nächsten Start installiert.</p>
    <div class="knoepfe"><button type="button" ${kl("updateInstallieren")}>Jetzt installieren</button></div>`;
  return `<div class="card"><h2>Neue Version</h2>
    <div class="zeile"><span>Nach einer neuen Version fragen<br><small>bei GitHub, ${selbst ? "täglich, solange Updates automatisch installiert werden, sonst alle 30 Tage" : "alle 30 Tage, ohne Download"}; diese Version: ${esc(versionText(u.eigene))}</small></span><input type="checkbox" id="up-an" ${u.an ? "checked" : ""} aria-label="Nach einer neuen Version fragen"></div>
    ${auto}<p class="hinweis">${stand}${neu}</p>${bereit}<div id="up-fehler">${u.fehler ? meldung(u.fehler) : ""}</div>${updateErlaubnisHinweis(u)}</div>`;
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
const SYNC_GERAET_ADRESSE = "#/sync/geraet";   // Eintrag dieses Geräts auf der Seite Synchronisieren (dort Abschnitt SYNC_ZUM_GERAET)
const FASSUNG_FERN = "Windows-App, vom Handy bedient";   // freigegebene Oberfläche: Die Daten gehören dem Rechner, eine eigene Kennung hat das Handy hier nicht
// Karte „Dieses Gerät“ oben auf „Geräte und Anmeldung“ (Auftrag 29.11.2026): Geräte-ID, Name und Fassung. Die ID springt zur Seite Synchronisieren auf
// den Eintrag dieses Geräts (#/sync/geraet), auch ohne eingerichteten Sync; ist die Seite abgeschaltet, steht sie ohne Sprung da. s: Antwort von
// GET /api/abgleich (nur Kennung und Gerätename beim Server, nie ein Schlüssel) oder null (dann nur die Fassung). Alle Werte maskiert.
function eigenesGeraetKarte(s) {
  const e = s?.dieses_geraet, anm = s?.server_anmeldung;
  const fassung = s?.fern ? FASSUNG_FERN : FASSUNG_NAMEN[s?.plattform || PLATTFORM] || FASSUNG_NAMEN.browser;
  const name = e?.eigener_name || (anm?.angemeldet && anm.geraet) || (e ? geraetName(e) : "");   // eigener Name (Seite Synchronisieren) vor dem Namen beim Server
  const id = !e ? "" : navWeg("sync") ? `<b>${esc(e.kurz)}</b>`
    : `<a class="btn" href="${SYNC_GERAET_ADRESSE}" aria-label="Geräte-ID ${esc(e.kurz)}: auf der Seite Synchronisieren zeigen">${esc(e.kurz)}</a>`;
  return `<div class="card"><h2>Dieses Gerät</h2>
    ${id ? `<div class="zeile"><span>Geräte-ID</span>${id}</div>` : ""}${name ? `<div class="zeile"><span>Name</span><b>${esc(name)}</b></div>` : ""}
    <div class="zeile"><span>Fassung</span><b>${esc(fassung)}</b></div></div>`;
}
const GERAETE_LEER = "Anmeldung und Geräteliste gibt es nur, wenn die App über einen Server mit Anmeldung läuft.";   // A11: die Unterseite bleibt in der Liste
// Karte unter Einstellungen › Geräte und Anmeldung, die das Blatt öffnet.
const umzugKarte = () => `<div class="card"><h2>${UMZUG_TITEL}</h2><p class="hinweis">Neues Handy, neuer Rechner oder Web-App: Synchronisieren oder Sicherung führt dich hin.</p>
  <div class="knoepfe"><button type="button" ${kl("umzugBlatt")}>Umzug starten</button></div></div>`;
// Unterseite „Geräte und Anmeldung“: oben immer „Dieses Gerät“, dann Person, Meine Geräte und Personen verwalten (Anmeldedienst) und die Update-Prüfung;
// ohne diese der Hinweis; unten die Karte zum Umzug.
async function einstGeraete() {
  const [u, sync] = await Promise.all([api("GET", "/update").catch(() => null), api("GET", "/abgleich").catch(() => null)]);   // die Web-App ohne Datenordner kennt /update nicht
  const html = personKarte() + await geraeteKarte() + await adminKarte() + updateKarte(u);
  einstBinden({"up-an": ["change", updateSchalten], "up-auto": ["change", updateAutoSchalten]});
  return eigenesGeraetKarte(sync) + (html || `<div class="card">${leerHtml(GERAETE_LEER)}</div>`) + umzugKarte();
}
