"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen, Unterseite „Module und Profile“: Module, Vorbelegung (Profile) und Werkseinstellungen.
// Modul-Schalter nach Bereichen geordnet (aufbau.md 9); Zeit steht an zweiter Stelle, weil der Live-Stand vorn steht. Die Dateiformate der Auswertung
// (U9) sind eine eigene Gruppe mit einem Satz, was sie schalten.
// Name der ersten Gruppe wie NAME_START (grundlage.js), als Text, damit MODUL_GRUPPEN als JSON lesbar bleibt.
const MODUL_GRUPPEN = [["Live-Stand", ["zutun"]], ["Zeit", ["woche", "monat", "stempel", "gehen_vergessen", "gleitzeit", "freizeit"]], ["Homeoffice", ["horest", "jahr"]],
  ["Abwesenheit", ["urlaub", "gleittage", "familientage", "angespart", "planung", "krank", "sonderurlaub", "kind_krank", "dienstbefreiung"]],
  ["Auswertung", ["monatsnachweis", "export", "nachweis"]], ["Dateiformate", ["ex_pdf", "ex_office", "ex_daten", "ex_kalender"]],
  ["Daten", ["sicherung", "abgleich", "github", "koppeln"]], ["Hilfe", ["hilfe"]]];
const DATEIFORMATE_TEXT = "Schaltet die Formate unter „Export“ und im Monatsnachweis. Ohne ein Format fehlt nur dessen Knopf, die Daten bleiben.";
// Voreinstellungen (U9): welche Module sie abschalten. Nur Ansichten und Dateiformate, nie ein Modul mit gezählten oder geplanten Einträgen
// (Zeit, Abwesenheit samt Urlaubsplanung). Profile bleiben davon unabhängig.
const MODUL_VORLAGEN = {Einfach: ["horest", "nachweis", "monatsnachweis", "ex_office", "ex_daten", "ex_kalender"], "Üblich": ["monatsnachweis", "ex_kalender"], Alles: []};   // Monatsnachweis ab Werk nur bei „Nur Büro“ (16.12.2026)
// Die Voreinstellungen fragen den Homeoffice-Modus nicht ab (Prüfbefund 10.12.2026); was zum Modus passt, stellt ein Profil wieder ein.
const VORLAGE_HO_TEXT = "Die Voreinstellung schaltet auch die Homeoffice-Seiten. Passend zu deinem Homeoffice-Modus stellt sie ein Profil unter „Vorbelegung (Profile)“ wieder ein. Umgekehrt setzt auch ein Profil die Module: „Büro + Homeoffice“ schaltet wieder alles außer dem Monatsnachweis ein, „Nur Büro“ und „Nur Homeoffice“ blenden nicht Gebrauchtes aus.";
// Was nur für Sicherung und Synchronisieren gilt, steht in ihrer Gruppe „Daten“ statt vor der Bedienung (D33)
const DATEN_TEXT = "Die Auswahl wird auch synchronisiert. Ohne „Sicherung“ erinnert die App auch nicht mehr ans Sichern. Ist „Synchronisieren“ aus, synchronisiert dieses Gerät nicht mehr: nicht von Hand, nicht automatisch und nicht als Speicherort für andere. „Synchronisieren“ gilt als einziges Modul nur für das Gerät, an dem du es schaltest. Beim Abschalten meldet sich das Gerät mit einem letzten Synchronisieren ab. Die anderen zählen mit: Solange noch mindestens zwei Geräte synchronisieren, geht das Synchronisieren dort weiter. Ist ein Gerät allein übrig, schaltet es das Synchronisieren von selbst ab.";
const MODUL_SYNC = "abgleich";
// Module, deren Stand eine Voreinstellung nie ändert: Synchronisieren gilt nur für dieses Gerät, GitHub und Koppeln gehören zu einem eingerichteten Sync.
const MODUL_BLEIBT = [MODUL_SYNC, "github", "koppeln"];
// Die Voreinstellung, die genau zur Auswahl passt (ohne MODUL_BLEIBT), sonst "".
function modulVorlageGewaehlt() {
  const aus = (KONFIG.module_aus || []).filter(n => !MODUL_BLEIBT.includes(n)).sort().join();
  return Object.keys(MODUL_VORLAGEN).find(v => [...MODUL_VORLAGEN[v]].sort().join() === aus) || "";
}
// Kopfzeile einer Gruppe: Name und „n von m an“.
const modulZaehler = liste => `${liste.filter(modulAn).length} von ${liste.length} an`;
const GRUPPEN_TEXTE = {Dateiformate: DATEIFORMATE_TEXT, Daten: DATEN_TEXT};   // Satz unter dem Kopf einer Gruppe
// Eine Gruppe der Karte „Module“, eingeklappt, mit Zähler; Dateiformate und Daten mit Satz darunter.
function modulGruppe([g, l], namen, allein) {
  const zeile = n => `<div class="zeile"><span>${esc(namen[n] || n)}${n === MODUL_SYNC && allein && !modulAn(n) ? "<br><small>von selbst abgeschaltet: kein anderes Gerät synchronisiert mehr</small>" : ""}</span><input type="checkbox" ${modulAn(n) ? "checked" : ""} data-wechsel="modulSchalten" data-name="${n}" aria-label="${esc(namen[n] || n)}"></div>`;
  return `<details class="einst-gruppe" data-gruppe="${esc(g)}"><summary><span>${esc(g)}</span><small class="mo-zaehler">${modulZaehler(l)}</small></summary>`
    + (GRUPPEN_TEXTE[g] ? `<p class="hinweis">${GRUPPEN_TEXTE[g]}</p>` : "") + l.map(zeile).join("") + "</details>";
}
// Voreinstellungen als Segment (einen von drei Werten wählen, D32); die zur Auswahl passende ist gewählt, sonst keine.
function modulVorlagenKnoepfe() {
  const namen = Object.keys(MODUL_VORLAGEN).map(v => [v, v]);
  return `<p class="hinweis" id="mo-vorlage-name">Voreinstellung: schaltet nur, was die App zeigt. Einträge zählen weiter.</p>`
    + segHtml(namen, modulVorlageGewaehlt(), {klasse: "mo-vorlagen", beschriftet: "mo-vorlage-name", klick: "modulVorlage"}) + `<p class="hinweis">${VORLAGE_HO_TEXT}</p>`;
}
// Karte „Module“: Voreinstellungen, dann Schalter je Seite und Funktion in eingeklappten Gruppen; Abgeschaltetes zeigt die App nirgends mehr.
function moduleKarte(namen, allein) {
  return `<div class="card" id="module-karte"><h2>Module</h2><p class="hinweis">Was du abschaltest, zeigt die App nirgends mehr an. Gerechnet wird unverändert, vorhandene Einträge bleiben erhalten. Die Auswahl gilt sofort und für alle Zeiträume. Jeder Reiter ist ein Modul, nur ${NAME_START}, Tag und Einstellungen bleiben immer.</p>
    ${modulVorlagenKnoepfe()}${MODUL_GRUPPEN.map(gr => modulGruppe(gr, namen, allein)).join("")}<div id="mo-fehler"></div></div>`;
}
// Zieht nach einem Schalter die Zähler und die gedrückte Voreinstellung nach, ohne neu zu zeichnen (die offene Gruppe bleibt offen).
function modulStandZeigen() {
  document.querySelectorAll("#module-karte details.einst-gruppe").forEach(d => {
    const l = (MODUL_GRUPPEN.find(([g]) => g === d.dataset.gruppe) || [, []])[1];
    d.querySelector(".mo-zaehler").textContent = modulZaehler(l);
  });
  const gewaehlt = modulVorlageGewaehlt();
  document.querySelectorAll("#module-karte .mo-vorlagen button").forEach(b => { b.setAttribute("aria-pressed", String(b.textContent === gewaehlt)); b.classList.toggle("on", b.textContent === gewaehlt); });
}
// Schaltet ein Modul ein oder aus (wird auch synchronisiert); beim Abschalten des Syncs folgt der letzte Sync.
async function modulSchalten(an, e) {
  const n = e.dataset.name, aus = (KONFIG.module_aus || []).filter(x => x !== n).concat(an ? [] : [n]);
  try { KONFIG = (await api("PUT", "/konfig", {modus: "ueberall", werte: {module_aus: aus}})).werte; seitenCacheLeeren(); navAnpassen(); modulStandZeigen(); if (n === MODUL_SYNC && !an && MIT_SYNC.includes(PLATTFORM)) await letzterSync(); syncSymbolLaden(); }
  catch (err) { e.checked = !an; $("#mo-fehler").innerHTML = meldung(err.message); }
}
// Wendet eine Voreinstellung an (U9): setzt nur module_aus, die Module aus MODUL_BLEIBT behalten ihren Stand; zeichnet danach neu.
async function modulVorlage(name) {
  const aus = MODUL_VORLAGEN[name].concat(MODUL_BLEIBT.filter(n => !modulAn(n)));
  try { KONFIG = (await api("PUT", "/konfig", {modus: "ueberall", werte: {module_aus: aus}})).werte; }
  catch (err) { $("#mo-fehler").innerHTML = meldung(err.message); return; }
  seitenCacheLeeren(); navAnpassen(); toast(`Voreinstellung „${name}“ angewendet.`); zeigen();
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
    <p class="hinweis">Setzt die App auf Anfang. ${WERK_TEXT} ${WERK_ANDERE} Danach gelten wieder die Regeln der Voreinstellung und alle Module außer dem Monatsnachweis.</p>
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
