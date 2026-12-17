"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen, Unterseite „Person und Startwerte“: Erfassung gültig ab, Gleitzeit- und Freizeitkonto, Kopf des Monatsnachweises.
// Setzt den Stand des Freizeitkontos zu einem Datum.
async function freizeitSetzen() {
  try { await api("PUT", "/freizeit", {stand: $("#fz-stand").value, datum: $("#fz-datum").value}); toast("Freizeitkonto gesetzt."); zeigen(); }
  catch (e) { formFehler($("#fz-fehler"), e.message, {felder: [["Stand", "#fz-stand"], ["Datum", "#fz-datum"]]}); }
}
// Setzt den Stand des Gleitzeit-Kontos zu einem Datum.
async function gleitzeitSetzen() {
  try { await api("PUT", "/gleitzeit", {stand: $("#g-stand").value, datum: $("#g-datum").value}); toast("Gleitzeit-Konto gesetzt."); zeigen(); }
  catch (e) { formFehler($("#g-fehler"), e.message, {felder: [["Stand", "#g-stand"], ["Datum", "#g-datum"]]}); }
}
// Felder der Startwerte, die am 1.1. gesperrt sind (davor liegt im Jahr nichts); offen bleibt nur die Gleitzeit.
const STARTWERTE_JAHRESFELDER = ["sw-ho", "sw-dst", "sw-urlaub", "sw-gleittage", "sw-krank", "sw-kind_krank"];
// Ein Feld der Startwerte mit Beschriftung; zahl: ganze Tage, sonst Text (Stunden „8:30“ oder „8,5“); versteckt: Ort, den der Homeoffice-Modus nicht kennt.
const startwertFeld = (id, name, wert, zahl, modul = "", versteckt = false) => `<div${modul ? md(modul) : ""}${versteckt ? " hidden" : ""}><label for="sw-${id}">${name}</label><input id="sw-${id}" value="${esc(String(wert))}"${zahl ? ' type="number" min="0" step="1" inputmode="numeric"' : ' inputmode="decimal" placeholder="z. B. 300:00 oder 300,5"'}></div>`;
// Karte „Erfassung gültig ab“ (R6): Datum (ohne Startwerte der Vorschlag aus der Einrichtung „Ab heute“) und der Stand bis zum Vortag (Zeiten, genommene Tage, Gleitzeit-Saldo).
function startwerteKarte(s) {
  return `<div class="card" id="startwerte"><h2>Erfassung gültig ab</h2>
    <p class="hinweis">Ab diesem Tag erfasst du in der App. Was davor im Jahr war, trägst du hier als Stand bis zum Vortag ein. Stunden als „8:30“ oder „8,5“.</p>
    <label for="sw-ab">Erfassung gültig ab</label><input type="date" id="sw-ab" value="${esc(s.ab || s.vorschlag || "")}" min="${STARTWERTE_FRUEHESTENS}" max="${datumZuIso(new Date())}">
    <h3 class="unter" id="sw-bis">Stand bis ${s.stand_bis ? esc(s.stand_bis) : "zum Vortag"}</h3>
    <div class="reihe">${startwertFeld("ho", "HO-Zeit (Stunden)", s.ho, false, "", einOrt() === "dst")}${startwertFeld("dst", "Büro-Zeit (Stunden)", s.dst, false, "", einOrt() === "ho")}</div>
    <div class="reihe">${startwertFeld("urlaub", "Urlaub genommen (Tage)", s.urlaub, true, "urlaub")}${startwertFeld("gleittage", "Gleittage genommen", s.gleittage, true, "gleittage")}</div>
    <div class="reihe">${startwertFeld("krank", "Kranktage", s.krank, true, "krank")}${startwertFeld("kind_krank", "Kind krank (Tage)", s.kind_krank, true, "kind_krank")}</div>
    <div${md("gleitzeit")}><label for="sw-gleitzeit">Gleitzeit-Saldo (hh:mm, auch −03:15)</label><input id="sw-gleitzeit" value="${esc(s.gleitzeit)}" placeholder="leer = Stand der App am Vortag"></div>
    <p class="hinweis">Angesparten Urlaub als Rest am Beginn bei den Konten eintragen.</p>
    <div id="sw-fehler"></div><div class="knoepfe"><button type="button" class="prim" id="sw-speichern">Startwerte speichern</button>${s.ab ? `<button type="button" class="gef" id="sw-loeschen">Startwerte löschen</button>` : ""}</div></div>`;
}
// Sperrt am 1.1. alle Felder außer der Gleitzeit (gesendet wird dann 0) und schreibt den Tag in „Stand bis“.
function startwerteSperren(ab, bisText = "") {
  const gesperrt = String(ab).endsWith("-01-01");
  STARTWERTE_JAHRESFELDER.forEach(id => { const e = document.getElementById(id); if (e) e.disabled = gesperrt; });
  if (bisText) $("#sw-bis").textContent = `Stand bis ${bisText}`;
}
const STARTWERTE_FRUEHESTENS = "1970-01-01";                    // wie die Datumsgrenze des Dienstes
const STARTWERTE_ZUKUNFT = "Erfassung gültig ab: nicht in der Zukunft";   // wie konfig.STARTWERTE_ZUKUNFT
// Neues Datum: Vorbelegung vom Server holen (Gleitzeit am Vortag, „Stand bis“); die übrigen Eingaben bleiben stehen. Fehler (Zukunft) im Feld der Karte.
// Beim Tippen der Jahreszahl meldet das Feld Zwischenwerte wie „0002-…“: erst ein Datum ab feld.min fragt den Dienst, sonst stünde je Ziffer ein 400 in der Konsole.
async function startwerteDatum(feld) {
  $("#sw-fehler").innerHTML = "";
  if (!feld.value) return startwerteSperren("");
  if (feld.value < feld.min) return;
  if (feld.value > feld.max) return formFehler($("#sw-fehler"), STARTWERTE_ZUKUNFT, {feld});
  try { const s = await api("GET", `/startwerte?ab=${encodeURIComponent(feld.value)}`); $("#sw-gleitzeit").value = s.gleitzeit; startwerteSperren(s.ab, s.stand_bis); }
  catch (e) { formFehler($("#sw-fehler"), e.message, {feld}); }
}
// Felder zu den Textanfängen der Fehler des Dienstes (konfig.STARTWERTE_NAMEN und startwerte_pruefen) für formFehler; das erste passende gilt.
const STARTWERTE_FEHLER_FELD = [["Erfassung gültig ab", "#sw-ab"], ["HO", "#sw-ho"], ["Büro-Zeit", "#sw-dst"], ["Urlaub", "#sw-urlaub"], ["Gleittage", "#sw-gleittage"],
  ["Kranktage", "#sw-krank"], ["Kind krank", "#sw-kind_krank"], ["Gleitzeit-Saldo", "#sw-gleitzeit"]];
// Wert eines Feldes der Startwerte; ein gesperrtes oder fehlendes Feld liefert leer.
const startwertWert = id => { const e = $("#sw-" + id); return !e || e.disabled ? "" : e.value.trim(); };
// Speichert die Startwerte; Hinweise des Servers (Übertrag, verschobenes Datum) erscheinen als Meldung. Bei einem Fehler bleiben die Eingaben stehen.
async function startwerteSpeichern() {
  const tage = f => +startwertWert(f) || 0, zeit = f => startwertWert(f) || "0:00";
  try {
    const r = await api("PUT", "/startwerte", {ab: $("#sw-ab").value, ho: zeit("ho"), dst: zeit("dst"), urlaub: tage("urlaub"), gleittage: tage("gleittage"),
      krank: tage("krank"), kind_krank: tage("kind_krank"), gleitzeit: $("#sw-gleitzeit").value.trim()});
    toast((r.hinweise || []).join(" ") || "Startwerte gespeichert."); seitenCacheLeeren(); zeigen();
  } catch (e) { formFehler($("#sw-fehler"), e.message, {felder: STARTWERTE_FEHLER_FELD}); }
}
// Löscht die Startwerte nach Rückfrage; beide Konten zeigen danach heute denselben Stand.
async function startwerteLoeschen() {
  if (!(await frage("Startwerte löschen?\n\nDie App rechnet dann wieder mit allen erfassten Tagen. Gleitzeit- und Freizeitkonto zeigen heute denselben Stand.", "Startwerte löschen", true))) return;
  try { await api("PUT", "/startwerte", {ab: ""}); toast("Startwerte gelöscht."); seitenCacheLeeren(); zeigen(); }
  catch (e) { $("#sw-fehler").innerHTML = meldung(e.message); }
}
// Felder des Kopfs im Monatsnachweis: [Schlüssel, Beschriftung, autocomplete].
const NACHWEIS_KOPF = [["name", "Name", "name"], ["arbeitgeber", "Arbeitgeber", "organization"], ["personalnummer", "Personalnummer", "off"], ["ort", "Ort", "address-level2"]];
const NACHWEIS_KOPF_MAX = 80;                                  // wie db.NACHWEIS_MAX
// Karte „Kopf des Monatsnachweises“: Name, Arbeitgeber, Personalnummer und Ort (steht vor dem Datum der Unterschrift).
function nachweisKopfKarte(kopf) {
  const feld = ([f, name, auto]) => `<label for="nk-${f}">${name}</label><input type="text" id="nk-${f}" maxlength="${NACHWEIS_KOPF_MAX}" autocomplete="${auto}" value="${esc(kopf[f] || "")}">`;
  return `<div class="card"${md("monatsnachweis")}><h2>Kopf des Monatsnachweises</h2>
    <p class="hinweis">Steht nur im Monatsnachweis, der Ort vor dem Datum der Unterschrift. Bleibt auf deinen Geräten und in den verschlüsselten Sync-Dateien.</p>
    ${NACHWEIS_KOPF.map(feld).join("")}
    <div id="nk-fehler"></div><div class="knoepfe"><button type="button" class="prim" id="nk-speichern">Speichern</button></div></div>`;
}
// Speichert den Kopf des Monatsnachweises; bei einem Fehler bleiben die Eingaben stehen.
async function nachweisKopfSpeichern() {
  try { await api("PUT", "/nachweiskopf", Object.fromEntries(NACHWEIS_KOPF.map(([f]) => [f, $("#nk-" + f).value]))); $("#nk-fehler").innerHTML = ""; toast("Gespeichert."); }
  catch (e) { formFehler($("#nk-fehler"), e.message); }
}
// Karten „Gleitzeit-Konto“ und „Freizeitkonto“: Stand heute und Stand zu einem Tag festlegen.
function kontenKarten(gz) {
  const heute = datumZuIso(new Date());
  return `${kontoKarte("gleitzeit", `${wertZeile("Stand heute", gz.konto, `gross saldo ${saldoKlasse(gz.konto_min)}`, "zeile")}
      <div class="reihe"><div><label for="g-stand">Stand (hh:mm)</label><input id="g-stand" placeholder="z. B. −03:15"></div><div><label for="g-datum">am Ende von</label><input id="g-datum" type="date" value="${heute}"></div></div>
      <div id="g-fehler"></div><div class="knoepfe"><button class="prim" ${kl("gleitzeitSetzen")}>Stand festlegen</button></div>
      <p class="hinweis">Das Konto rechnet Ist minus Soll aller erfassten Tage (Gleittag = −Tagessoll, Urlaub und Krank ohne Soll). Wenn es von deinem bisherigen Stand abweicht, lege hier den richtigen Stand zu einem Tag fest. Die App rechnet ab dort weiter.</p>`)}
    ${kontoKarte("freizeit", `${wertZeile("Stand heute", gz.freizeit, `gross saldo ${saldoKlasse(gz.freizeit_min)}`, "zeile")}
      <div class="reihe"><div><label for="fz-stand">Stand (hh:mm)</label><input id="fz-stand" placeholder="z. B. −02:00"></div><div><label for="fz-datum">am Ende von</label><input id="fz-datum" type="date" value="${heute}"></div></div>
      <div id="fz-fehler"></div><div class="knoepfe"><button class="prim" ${kl("freizeitSetzen")}>Stand festlegen</button></div>
      <p class="hinweis">Das Freizeitkonto ist unabhängig von der Gleitzeit: Arbeitszeit an Samstagen, Sonntagen und Feiertagen kommt dazu, die Art „Freizeitausgleich“ bucht das Tagessoll ab.</p>`)}`;
}
// Unterseite „Person und Startwerte“: lädt Startwerte, Konten und den Kopf des Monatsnachweises.
async function einstPerson() {
  const [sw, gz, kopf] = await Promise.all([api("GET", "/startwerte"), api("GET", "/gleitzeit"), api("GET", "/nachweiskopf")]);
  const html = startwerteKarte(sw) + kontenKarten(gz) + nachweisKopfKarte(kopf);
  window.nachher = () => sw.ab || !sw.vorschlag ? startwerteSperren(sw.ab) : startwerteDatum($("#sw-ab"));   // Vorschlag nach „Ab heute“: Stand bis zum Vortag gleich mit vorbelegen
  einstBinden({"sw-ab": ["change", startwerteDatum], "sw-speichern": ["click", startwerteSpeichern], "sw-loeschen": ["click", startwerteLoeschen], "nk-speichern": ["click", nachweisKopfSpeichern]});
  return html;
}
