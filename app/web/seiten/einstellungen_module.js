"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen, Unterseite „Module und Profile“: Module, Vorbelegung (Profile) und Werkseinstellungen.
// Modul-Schalter nach Bereichen geordnet (aufbau.md 9); Zeit steht an zweiter Stelle, weil die Übersicht vorn steht.
const MODUL_GRUPPEN = [["Übersicht", ["zutun"]], ["Zeit", ["woche", "monat", "stempel", "gleitzeit", "freizeit"]], ["Homeoffice", ["horest", "jahr"]],
  ["Abwesenheit", ["urlaub", "gleittage", "familientage", "angespart", "planung", "krank", "sonderurlaub", "kind_krank", "dienstbefreiung"]],
  ["Auswertung", ["monatsnachweis", "export", "ex_pdf", "ex_office", "ex_daten", "ex_kalender", "nachweis"]], ["Daten", ["sicherung", "abgleich", "github", "koppeln"]], ["Hilfe", ["hilfe"]]];
// Karte „Module“: Schalter je Seite und Funktion; Abgeschaltetes zeigt die App nirgends mehr.
function moduleKarte(namen, allein) {
  return `<div class="card" id="module-karte"><h2>Module</h2><p class="hinweis">Was du abschaltest, zeigt die App nirgends mehr an. Gerechnet wird unverändert, vorhandene Einträge bleiben erhalten. Die Auswahl gilt sofort, für alle Zeiträume, und wird auch synchronisiert. Jeder Reiter ist ein Modul, nur Übersicht, Tag und Einstellungen bleiben immer. Ohne „Sicherung“ erinnert die App auch nicht mehr ans Sichern. Ist „Synchronisieren“ aus, synchronisiert dieses Gerät nicht mehr: nicht von Hand, nicht automatisch und nicht als Speicherort für andere. „Synchronisieren“ gilt als einziges Modul nur für das Gerät, an dem du es schaltest. Beim Abschalten meldet sich das Gerät mit einem letzten Synchronisieren ab. Die anderen zählen mit: Solange noch mindestens zwei Geräte synchronisieren, geht das Synchronisieren dort weiter. Ist ein Gerät allein übrig, schaltet es das Synchronisieren von selbst ab. Ein Profil setzt auch die Module: „Büro + Homeoffice“ schaltet wieder alles ein, „Nur Büro“ und „Nur Homeoffice“ blenden nicht Gebrauchtes aus.</p>
    ${MODUL_GRUPPEN.map(([g, l]) => `<h3 class="unter">${g}</h3>` + l.map(n => `<div class="zeile"><span>${esc(namen[n] || n)}${n === "abgleich" && allein && !modulAn(n) ? "<br><small>von selbst abgeschaltet: kein anderes Gerät synchronisiert mehr</small>" : ""}</span><input type="checkbox" ${modulAn(n) ? "checked" : ""} data-wechsel="modulSchalten" data-name="${n}" aria-label="${esc(namen[n] || n)}"></div>`).join("")).join("")}<div id="mo-fehler"></div></div>`;
}
// Schaltet ein Modul ein oder aus (wird auch synchronisiert); beim Abschalten des Syncs folgt der letzte Sync.
async function modulSchalten(an, e) {
  const n = e.dataset.name, aus = (KONFIG.module_aus || []).filter(x => x !== n).concat(an ? [] : [n]);
  try { KONFIG = (await api("PUT", "/konfig", {modus: "ueberall", werte: {module_aus: aus}})).werte; seitenCacheLeeren(); navAnpassen(); if (n === "abgleich" && !an && MIT_SYNC.includes(PLATTFORM)) await letzterSync(); syncSymbolLaden(); }
  catch (err) { e.checked = !an; $("#mo-fehler").innerHTML = meldung(err.message); }
}
let PROFILE = [];
// Wendet ein Profil (Regeln, optional Akzentfarbe und Hell oder Dunkel) ab heute an, nach Rückfrage.
async function profilAnwenden(i) {
  const x = PROFILE[i]; if (!x) return;
  if (!(await frage(`Profil „${x.name}“ anwenden?\n\nDie Regeln gelten dann ab heute. Frühere Tage bleiben, wie sie sind.${x.akzent || x.farbe ? "\nDie Darstellung (Akzentfarbe, Hell oder Dunkel) wird auf die des Profils gestellt." : ""}`, "Profil anwenden"))) return;
  try { const r = await api("PUT", "/konfig", {modus: "ab_heute", werte: x.werte}); KONFIG = r.werte; } catch (e) { $("#pf-meldung").innerHTML = meldung(e.message); return; }
  if (x.akzent) speicher.s("ho_akzent", x.akzent);
  if (x.farbe) speicher.s("ho_farbe", x.farbe);
  if (x.akzent || x.farbe) darstellung();
  seitenCacheLeeren(); toast(`Profil „${x.name}“ angewendet.`); zeigen();
}
// Schickt eine Profil-Aktion an den Server, zeigt die Meldung und zeichnet neu.
async function profilSenden(pfad, werte, text) {
  try { await api("POST", pfad, werte); } catch (e) { $("#pf-meldung").innerHTML = meldung(e.message); return; }
  seitenCacheLeeren(); toast(text); zeigen();
}
// Speichert die aktuellen Regeln als eigenes Profil (auf Wunsch mit der Darstellung).
function profilSpeichern() {
  const name = $("#pf-name").value.trim();
  if (!name) { formFehler($("#pf-meldung"), "Bitte einen Namen für das Profil eingeben.", {feld: $("#pf-name")}); return; }
  profilSenden("/profile", {name, akzent: $("#pf-farbe").checked ? akzentFarbe(speicher.l("ho_akzent", "blau")) : "", farbe: $("#pf-farbe").checked ? speicher.l("ho_farbe", FARBE_VORGABE) : ""}, `Profil „${name}“ gespeichert`);
}
// Blendet ein Profil auf diesem Gerät aus der Auswahl aus oder wieder ein (Schalter in der Zeile).
function profilSchalten(an, feld) { const x = PROFILE[+feld.dataset.i]; if (x) profilSenden("/profile/schalten", {name: x.name, aktiv: an}, an ? `Profil „${x.name}“ eingeblendet` : `Profil „${x.name}“ ausgeblendet`); }
// Öffnet die Dateiauswahl für „Profil aus Datei übernehmen“.
function profilDateiWaehlen() { $("#pf-datei").click(); }
// Liest eine Profil-Datei (.json) und legt sie als eigenes Profil an; die Prüfung macht der Server.
async function profilImport(wert, feld) {
  const datei = feld.files[0]; feld.value = ""; if (!datei) return;
  let inhalt;
  try { inhalt = JSON.parse(await datei.text()); } catch (e) { $("#pf-meldung").innerHTML = meldung("Die Datei ist kein Profil dieser App."); return; }
  profilSenden("/profile/import", inhalt, `Profil „${typeof inhalt.name === "string" ? inhalt.name : ""}“ übernommen`);
}
// Löscht ein eigenes Profil, nach Rückfrage; die geltenden Regeln bleiben.
async function profilLoeschen(i) {
  const x = PROFILE[i]; if (!x || !(await frage(`Eigenes Profil „${x.name}“ löschen?\n\nDie geltenden Regeln ändern sich dadurch nicht.`, "Profil löschen", true))) return;
  profilSenden("/profile/loeschen", {name: x.name}, `Profil „${x.name}“ gelöscht`);
}
// Karte „Vorbelegung (Profile)“: feste und eigene Profile mit Anwenden, Datei und Löschen, dazu Speichern und Übernehmen aus einer Datei.
function profilKarte(bundeslaender) {
  // Zahl ohne überflüssige Nachkommastelle (std) und Minuten als hh:mm (zeit).
  const std = h => komma(h).replace(/,0$/, ""), zeit = m => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  // Kurztext der Regeln eines Profils.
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
// Karte „Werkseinstellungen“ (ganz unten, Festlegung A9); nicht in der Demo und nicht über die freigegebene Oberfläche.
function werkKarte() {
  return `${(DEMO && DEMO.aktiv) || FERN ? "" : `<div class="card"><h2>Werkseinstellungen</h2>
    <p class="hinweis">Setzt die App auf Anfang. ${WERK_TEXT} ${WERK_ANDERE} Danach gelten wieder die Regeln der Voreinstellung und alle Module.</p>
    <div id="ws-fehler"></div><div class="knoepfe"><button class="gef" ${kl("werkseinstellungen")}>Alles zurücksetzen</button></div></div>`}`;
}
// Setzt die App nach Rückfrage auf Werkseinstellungen (löscht Einträge und Einstellungen; den Stand davor sichert die App). Während der Server arbeitet,
// steht eine Ladezeile in der Karte (W1); bei einem Fehler ersetzt die Meldung sie.
async function werkseinstellungen() {
  if (!(await frage(`Wirklich alles zurücksetzen?\n\n${WERK_TEXT}\n${WERK_ANDERE}`, "Alles zurücksetzen", true))) return;
  $("#ws-fehler").innerHTML = `<p class="hinweis" role="status">Bitte warten …</p>`;
  try {
    await api("POST", "/werkseinstellungen", {bestaetigt: true});
    try { Object.keys(localStorage).filter(k => ["ho_", KEKS_SPEICHER + "ho_"].some(v => k.startsWith(EIGEN + v))).forEach(k => localStorage.removeItem(k)); } catch (e) {}   // auch Demo und Akzent der Web-App (einstellungKeks)
    seitenCacheLeeren();
    location.hash = "#/start";
    nachDemLaden(`Zurückgesetzt. Der Stand davor ist gesichert. Du kannst ihn unter ${weg("sicherung")} → Wiederherstellen herunterladen.`);
  } catch (e) { $("#ws-fehler").innerHTML = meldung(e.message); }
}
// Unterseite „Module und Profile“: lädt Regeln und Profile; Module nicht über die freigegebene Oberfläche, Werkseinstellungen ganz unten.
async function einstModule() {
  const [kf, pr] = await Promise.all([api("GET", "/konfig"), api("GET", "/profile")]);
  KONFIG = kf.werte;
  PROFILE = pr.profile;
  return (FERN ? "" : moduleKarte(kf.module || {}, kf["abgleich_allein"])) + profilKarte(kf.bundeslaender) + werkKarte();
}
