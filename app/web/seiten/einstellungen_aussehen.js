"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen, Unterseite „Aussehen“: Farbe, Glaseffekt, Hintergrund, Akzentfarbe, Kacheln, Zeitformat und Browser des Fensters.
const AUSSEHEN_ADRESSE = "#/einstellungen/aussehen";
const GLAS_WAHL = [["an", "An"], ["aus", "Aus"]];   // Schalter „Glaseffekt“ (ho_glas)
// Knöpfe der Auswahl „Hintergrund“: je Hintergrund eine kleine Vorschau (Klasse hg-probe, Bild aus --bg-<name>) über dem Namen.
const hintergrundWahl = () => Object.entries(HINTERGRUENDE).map(([k, t]) => [k, `<i class="hg-probe" data-hg="${k}" aria-hidden="true"></i>${t}`]);
// Markiert in der Gruppe g den Knopf mit dem Wert v als gewählt.
const wahlZeigen = (g, v) => g?.querySelectorAll("button").forEach(x => x.classList.toggle("on", x.dataset.v === v));
// Setzt die Akzentfarbe auf Blau zurück, ohne die Seite neu zu zeichnen (Scroll-Stand und Fokus bleiben).
function akzentStandard() { speicher.s("ho_akzent", AKZENT_VORGABE); darstellung(); wahlZeigen($("#inhalt [data-n=akzent]"), AKZENT_VORGABE); }
// Karte „Aussehen“ der Einstellungen: Farbe, Glaseffekt, Hintergrund und Akzentfarbe (alles nur auf diesem Gerät). Die Knöpfe werden in window.nachher gebunden, wenn die Seite steht.
// Eine Wahl wirkt über darstellung() (CSS-Variablen) ohne Neuzeichnen: Neuzeichnen verlor den Fokus und sprang nach „Kacheln anpassen“ wieder zu dieser Karte.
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
// Zeitformat der Zeiten in App und Exporten (Regel „zeitformat“, Vorgabe hh:mm wie zeit.fmt_hhmm); Anzeige je Wahl mit Beispiel.
const ZEITFORMATE = [["hhmm", "07:30"], ["dezimal", "7,50"]];
// Karte „Zeitformat“: zwei Knöpfe, die Wahl gilt sofort und wandert beim Synchronisieren auf die anderen Geräte.
function zeitformatKarte(k) {
  const akt = k.zeitformat || "hhmm";
  return `<div class="card"><h2>Zeitformat</h2><label id="zf-name">7:30 oder 7,50</label>
    ${segHtml(ZEITFORMATE, akt, {beschriftet: "zf-name", knopfId: "zf-"})}
    <p class="hinweis">Gilt für Stunden in der App und in den Exporten.</p><div id="zf-fehler"></div></div>`;
}
// Speichert das Zeitformat (für alle Zeiträume) und markiert die Wahl ohne Neuzeichnen (wie die Akzentfarbe: kein Sprung, der Fokus bleibt am Knopf);
// die anderen Seiten zeichnen beim nächsten Öffnen mit dem neuen Format. Bei einem Fehler bleibt die alte Wahl stehen.
async function zeitformatSetzen(knopf) {
  try {
    KONFIG = (await api("PUT", "/konfig", {modus: "ueberall", werte: {zeitformat: knopf.dataset.v}})).werte; seitenCacheLeeren();
    wahlZeigen(knopf.closest(".seg"), knopf.dataset.v); $("#zf-fehler").textContent = "";
  }
  catch (e) { $("#zf-fehler").innerHTML = meldung(e.message); }
}
// Karte „Rückfrage“: nur hinter dem Anmeldedienst (Abmelden) und in der Desktop-Fassung (App beenden); dreht „Nicht mehr fragen“ zurück.
function abmeldeFrageKarte() {
  if (!PERSON && !$("#app-beenden")) return "";
  const was = PERSON ? "Abmelden" : "Beenden", an = speicher.l(ABMELDE_FRAGE, ABMELDE_FRAGE_AN) !== ABMELDE_FRAGE_AUS;
  return `<div class="card"><h2>Rückfrage</h2><div class="zeile"><span>Vor dem ${was} fragen<br><small>Gilt nur auf diesem Gerät</small></span><input type="checkbox" ${an ? "checked" : ""} data-wechsel="abmeldeFrageSchalten" data-nur-geraet aria-label="Vor dem ${was} fragen"></div></div>`;
}
// Schalter „Vor dem Abmelden/Beenden fragen“: an fragt wieder, aus wirkt wie „Nicht mehr fragen“.
function abmeldeFrageSchalten(an) {
  speicher.s(ABMELDE_FRAGE, an ? ABMELDE_FRAGE_AN : ABMELDE_FRAGE_AUS);
}
// Karte „Tastenkürzel“ (Debugging 29.11.2026): K, G, P und ? an oder aus, nur auf diesem Gerät.
function kuerzelKarte() {
  return `<div class="card"><h2>Tastenkürzel</h2><div class="zeile"><span>Kommen (K), Gehen (G), Pause oder Weiter (P), Liste der Kürzel (?)<br><small>Gilt nur auf diesem Gerät</small></span><input type="checkbox" ${kuerzelAn() ? "checked" : ""} data-wechsel="kuerzelSchalten" data-nur-geraet aria-label="Tastenkürzel (K, G, P und Fragezeichen)"></div></div>`;
}
// Schalter „Tastenkürzel“: an oder aus auf diesem Gerät.
function kuerzelSchalten(an) {
  speicher.s(KUERZEL, an ? KUERZEL_AN : KUERZEL_AUS);
  kuerzelLinkSetzen();
}
// Karte „Benachrichtigung“ (Bedienung 16.12.2026, nur Android mit Stempeluhr): leise Benachrichtigung mit Gehen und Pause, solange die Uhr läuft; nur auf diesem Gerät.
function uhrMeldungKarte() {
  if (PLATTFORM !== "android" || !modulAn("stempel")) return "";
  return `<div class="card"><h2>Benachrichtigung</h2><div class="zeile"><span>${UHR_MELDUNG_NAME}<br><small>Leise, mit Gehen und Pause. Gilt nur auf diesem Gerät</small></span><input type="checkbox" ${uhrMeldungAn() ? "checked" : ""} data-wechsel="uhrMeldungSchalten" data-nur-geraet aria-label="${UHR_MELDUNG_NAME}"></div></div>`;
}
const UHR_MELDUNG_NAME = "Benachrichtigung, solange die Uhr läuft";
// Schalter der Karte „Benachrichtigung“: merkt die Wahl auf diesem Gerät und meldet sie gleich der Hülle (an zeigt, aus nimmt die Benachrichtigung weg).
function uhrMeldungSchalten(an) {
  speicher.s(UHR_MELDUNG, an ? UHR_MELDUNG_AN : UHR_MELDUNG_AUS);
  widgetMelden(!!stempelDaten?.laeuft);
}
// Pfeile der Knöpfe „nach oben“ und „nach unten“ (nur Zeichen, der Name steht in aria-label).
// Griff zum Ziehen (D9, nur am Rechner sichtbar): sechs Punkte, nur Zeichen; mit Tastatur und am Handy verschieben die Pfeile.
const GRIFF = `<span class="griff" data-ziehen="uebersichtZiehen" aria-hidden="true"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01"/></svg></span>`;
const PFEIL_HOCH = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg>`, PFEIL_RUNTER = `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>`;
// Karte „Kacheln anpassen“ (bis 24.11.2026 „Übersicht anordnen“): je Karte des Live-Stands Knöpfe nach oben/unten und ein Schalter „zeigen“, dazu „Standard“. Nur Karten, deren Modul an ist.
function uebersichtKarte() {
  const liste = uebersichtListe(), aus = uebersichtLesen().aus;
  const zeile = (k, i) => `<li class="zeile nur-schalter" data-kachel="${k.id}">${GRIFF}<span>${esc(k.name)}</span><span class="pfeile">
    <button type="button" id="ua-${k.id}-hoch" ${kl("uebersichtHoch", k.id)} aria-label="${k.name} nach oben"${i ? "" : " disabled"}>${PFEIL_HOCH}</button>
    <button type="button" id="ua-${k.id}-runter" ${kl("uebersichtRunter", k.id)} aria-label="${k.name} nach unten"${i < liste.length - 1 ? "" : " disabled"}>${PFEIL_RUNTER}</button></span>
    <input type="checkbox" ${aus.includes(k.id) ? "" : "checked"} data-wechsel="uebersichtZeigen" data-nur-geraet data-kachel="${k.id}" aria-label="${k.name} zeigen"></li>`;
  return `<div class="card" id="uebersicht-anordnen"><h2>Kacheln anpassen</h2>
    <p class="hinweis">Welche Karten der Live-Stand zeigt und in welcher Folge. Gilt nur auf diesem Gerät. „Heute“ mit der Stempeluhr steht immer oben. Ist „Zu tun“ aus, zeigt der Live-Stand nichts daraus.</p>
    <ol class="anordnen">${liste.map(zeile).join("")}</ol>
    <div class="knoepfe"><button type="button" id="ua-standard" ${kl("uebersichtStandard")}>Standard</button></div></div>`;
}
// Zeichnet die Karte neu und setzt den Fokus wieder auf den Knopf mit fokusId (am Rand ist er gesperrt: dann der andere der Zeile). Der gemerkte Live-Stand ist veraltet.
function uebersichtNeu(fokusId) {
  seitenCacheLeeren();
  const k = $("#uebersicht-anordnen"); if (!k) return;
  k.outerHTML = uebersichtKarte(); beschriften($("#uebersicht-anordnen"));
  const ziel = document.getElementById(fokusId);
  (ziel && !ziel.disabled ? ziel : ziel?.closest(".pfeile").querySelector("button:not([disabled])"))?.focus();
}
// Ziehen am Griff (D9): Die Zeile wandert mit dem Zeiger durch die Liste; beim Loslassen gilt die Folge der Liste (uebersichtFolgeSetzen), nur wenn sie
// sich geändert hat. Escape oder ein abgebrochener Zeiger verwerfen das Ziehen. Danach zeichnet die Karte immer aus dem Gespeicherten neu, damit die
// Anzeige nie von der gespeicherten Folge abweicht (etwa wenn sich während des Ziehens ein Modul geändert hat und nichts gespeichert wurde).
// Zeiger-Ereignisse statt HTML-Drag-and-drop: gleiche Bedienung mit Maus und Stift, und die Liste wird erst nach dem Loslassen neu gezeichnet.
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
// Schiebt eine Karte nach oben.
function uebersichtHoch(id) { if (uebersichtSchieben(id, -1)) uebersichtNeu(`ua-${id}-hoch`); }
// Schiebt eine Karte nach unten.
function uebersichtRunter(id) { if (uebersichtSchieben(id, 1)) uebersichtNeu(`ua-${id}-runter`); }
// Schalter „zeigen“: merkt die Karte als aus- oder eingeblendet.
function uebersichtZeigen(an, e) {
  const stand = uebersichtLesen(), id = e.dataset.kachel;
  stand.aus = an ? stand.aus.filter(x => x !== id) : [...new Set([...stand.aus, id])];
  speicher.s(UEBERSICHT_SPEICHER, JSON.stringify(stand)); seitenCacheLeeren(); zutunZahlLaden();   // „Zu tun“ aus oder an: Zahl am Symbol gleich mit
}
// „Standard“: vergisst die Anordnung (leer, damit spätere Karten an ihrem Standardplatz stehen).
function uebersichtStandard() { speicher.s(UEBERSICHT_SPEICHER, ""); uebersichtNeu("ua-standard"); zutunZahlLaden(); toast(`${NAME_START} wie ab Werk.`); }
// Ziel des Knopfs „Kacheln anpassen“ des Live-Stands (#/einstellungen/aussehen/anordnen): Karte „Kacheln anpassen“ oben ins Bild, Fokus auf ihre Überschrift,
// danach die schlichte Adresse ohne Eintrag im Verlauf: Sonst spränge jedes spätere Neuzeichnen (Zeitformat, Hell/Dunkel oben) wieder zur Karte.
// zeigen.letzte nachziehen, damit zeigen() das nicht als Seitenwechsel nimmt (die Seite stünde sonst oben).
function uebersichtAnordnenZeigen() {
  history.replaceState(history.state, "", AUSSEHEN_ADRESSE); zeigen.letzte = location.hash;
  ueberschriftZeigen($("#uebersicht-anordnen h2"));
}
// Unterseite „Aussehen“: lädt nur die Regeln (Zeitformat) und den Browser des Fensters (Desktop). Mit …/anordnen (Knopf des Live-Stands) steht die Karte „Kacheln anpassen“ oben.
async function einstAussehen() {
  const [kf, browser] = await Promise.all([api("GET", "/konfig"), browserWahlHtml(false)]);
  KONFIG = kf.werte;
  const html = `<section id="aussehen" aria-label="Aussehen">${seiteDarstellung()}${uebersichtKarte()}${zeitformatKarte(KONFIG)}${abmeldeFrageKarte()}${kuerzelKarte()}${uhrMeldungKarte()}${neuKarte()}${browser}</section>`;
  einstBinden(Object.fromEntries(ZEITFORMATE.map(([w]) => [`zf-${w}`, ["click", zeitformatSetzen]])));
  if (hashTeile()[2] === "anordnen") { const vorher = window.nachher; window.nachher = () => { vorher?.(); uebersichtAnordnenZeigen(); }; }   // nach dem Binden der Knöpfe
  return html;
}
