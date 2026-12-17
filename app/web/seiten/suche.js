"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Reiter „Suche“ (Auftrag A6, 25.11.2026): Tage nach Text in der Anmerkung, Art, Ort und Zeitraum finden (GET /api/suche); ein Treffer öffnet den Tag.
const SUCHE_ARBEITSTAG = "arbeitstag";                                  // wie suche.ARBEITSTAG im Kern: die Art „" (gewöhnlicher Arbeitstag)
const SUCHE_TEXT_MAX = 100;                                             // wie suche.TEXT_MAX
const SUCHE_ORTE = [["", "Alle"], ["ho", "Homeoffice"], ["dst", "Büro"]];
const SUCHE_START = "Suchtext eingeben oder Filter wählen, die Suche startet von selbst. Hast du Von oder Bis selbst geändert, tippe „Suchen“.";
const SUCHE_LEER = "Keine Tage gefunden. Ändere den Suchtext, die Filter oder den Zeitraum.";
// Zeitraum als Spanne ohne Leerzeichen: festText hält sie am Stück (eine Trennung am Strich gilt als Umbruch zwischen Zahlen), „von … bis“ wäre
// als Wertpaar 4 Zeichen länger und ragte bei 200 % Schrift am Handy aus der Karte
const SUCHE_LEER_ZEITRAUM = "Keine Tage im Zeitraum {von}–{bis}. Ändere den Suchtext oder die Filter oder such in allen Jahren.";
const SUCHE_ALLE_JAHRE = "In allen Jahren suchen";
// Schnellwahl des Zeitraums (Usability 09.12.2026, U8: im Januar fand die Vorgabe „laufendes Jahr“ keine Dezember-Anmerkung, ohne den Grund zu nennen)
const SUCHE_ZEITRAEUME = [["jahr", "Dieses Jahr"], ["zwoelf", "Letzte 12 Monate"], ["alle", "Alle Jahre"]];
const SUCHE_ZEITRAUM_VORGABE = "zwoelf", SUCHE_ALLE = "alle";
const SUCHE_TIPP_MS = 400;                                              // Pause beim Tippen, nach der die Suche von selbst startet
const SUCHE_ISO = /^\d{4}-\d{2}-\d{2}$/;                                // nur so wird ein Datum Teil von data-d und der Adresse des Tages
// Kriterien und letzte Antwort, solange die App offen ist: Zurück vom Tag zeigt dieselbe Liste wieder. suchAdresse: zuletzt übernommener Text der Adresse.
let suchWahl = null, suchErgebnis = null, suchAdresse = "";
// suchTimer: wartende Suche nach dem Tippen; suchNr: Nummer der neuesten Anfrage, ältere Antworten (langsamer als die neue) werden verworfen.
let suchTimer = 0, suchNr = 0;
// Von und Bis einer Schnellwahl, lokal gerechnet (toISOString läge um Mitternacht einen Tag daneben). „Letzte 12 Monate“: ab dem Tag nach demselben
// Datum im Vorjahr (am 29.02. ab dem 01.03.) bis Jahresende, damit geplante Tage des laufenden Jahres wie bisher gefunden werden.
// „Alle Jahre“: Von und Bis leer (das Feld zeigt seinen Platzhalter statt 01.01.1970 und 31.12.2200), sucheAbfrage setzt die Grenzen.
function sucheZeitraum(k) {
  const j = heute.getFullYear(), m = heute.getMonth(), jahresende = `${j}-12-31`;
  if (k === SUCHE_ALLE) return {von: "", bis: ""};
  if (k !== SUCHE_ZEITRAUM_VORGABE) return {von: `${j}-01-01`, bis: jahresende};
  const von = new Date(j - 1, m, Math.min(heute.getDate(), new Date(j - 1, m + 1, 0).getDate()) + 1);
  return {von: `${von.getFullYear()}-${pad(von.getMonth() + 1)}-${pad(von.getDate())}`, bis: jahresende};
}
// Vorgabe: Letzte 12 Monate, alle Arten und Orte.
const sucheVorgabe = () => ({text: "", art: "", ort: "", zeitraum: SUCHE_ZEITRAUM_VORGABE, ...sucheZeitraum(SUCHE_ZEITRAUM_VORGABE)});

// Auswahl aus [Wert, Text]-Paaren mit dem gewählten Wert.
const sucheAuswahl = (id, paare, gewaehlt) => `<select id="${id}">${paare.map(([w, t]) => `<option value="${w}"${w === gewaehlt ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
// Arten zur Wahl: alle, Arbeitstag und jede Art, deren Modul eingeschaltet ist.
const sucheArten = () => [["", "Alle Arten"], [SUCHE_ARBEITSTAG, "Arbeitstag"], ...Object.entries(ARTEN).filter(([k]) => k && artAn(k))];
// Treffer als Tag für tagZeileHtml: Datum nur als ISO, Art nur aus ARTEN, Gesamtzeit rechts und Dienstbefreiung nur aus ganzen Minuten ab 0;
// Texte bleiben roh, weil tagZeileHtml Wochentag, Zeiten, Art, Notiz und Dienstbefreiung selbst maskiert (sonst doppelt maskiert).
function sucheTag(t) {
  const datum = SUCHE_ISO.test(t.datum) ? t.datum : "";
  return {datum, tag: datum ? +datum.slice(8) : "", wt: String(t.datum_text || "").split(" ")[0], ho: String(t.ho || ""), dst: String(t.dst || ""),
    art: Object.hasOwn(ARTEN, t.art) ? t.art : "", notiz: t.notiz || "", ist_soll_min: Number.isInteger(t.gesamt_min) && t.gesamt_min > 0 ? t.gesamt_min : 0,
    befreit: String(t.befreit || ""), befreit_min: Number.isInteger(t.befreit_min) && t.befreit_min > 0 ? t.befreit_min : 0};
}
// Monat und Jahr eines Treffers („November 2026“) für die Zwischenzeile; die Zeile zeigt nur Tag und Wochentag.
const sucheMonat = datum => datum ? `${MONATE[+datum.slice(5, 7) - 1]} ${datum.slice(0, 4)}` : "";
// Zeilen der Treffer (neueste zuerst, wie der Dienst sie schickt) mit einer Zwischenzeile je Monat.
function sucheZeilen(treffer) {
  let vorher = null;
  return treffer.map(sucheTag).map(z => {
    const m = sucheMonat(z.datum), kopf = m && m !== vorher ? `<div class="kw"><span>${m}</span></div>` : "";
    vorher = m;
    return kopf + tagZeileHtml(z, "", saldoKlasse);
  }).join("");
}
// Ergebnis als Karte: Titel mit der Anzahl, Tageszeilen und Hinweis, wenn nicht alle gezeigt sind; ohne Treffer der Leerzustand mit Symbol.
function sucheErgebnisHtml(e) {
  if (!e.anzahl) return sucheLeerHtml(...sucheLeerText(suchWahl));
  const mehr = e.mehr ? `<p class="hinweis">Gezeigt sind die neuesten ${e.treffer.length}. Grenze den Zeitraum ein, um die übrigen zu sehen.</p>` : "";
  return `<section class="card" aria-labelledby="s-zahl"><h2 id="s-zahl">${e.anzahl === 1 ? "1 Tag" : `${e.anzahl} Tage`} gefunden</h2>${sucheZeilen(e.treffer)}${mehr}</section>`;
}
// Leerzustand (vor der ersten Suche, ohne Treffer): Karte mit Lupe und Satz wie die Zeit-Seiten; knopf: „In allen Jahren suchen“ dazu.
const sucheLeerHtml = (text, knopf = false) => `<div class="card leer">${sym("suche")}<p>${text}</p>${knopf ? `<button type="button" id="s-alle">${SUCHE_ALLE_JAHRE}</button>` : ""}</div>`;
// Satz und Knopf ohne Treffer: nennt den durchsuchten Zeitraum, außer bei „Alle Jahre“ (dann bringt der Knopf nichts mehr) und bei
// leerem Von oder Bis (die Abfrage lässt es weg, der Zeitraum ist dann offen).
function sucheLeerText(w) {
  if (!w || w.zeitraum === SUCHE_ALLE || !w.von || !w.bis) return [SUCHE_LEER, !!w && w.zeitraum !== SUCHE_ALLE];
  return [SUCHE_LEER_ZEITRAUM.replace("{von}", esc(de(w.von))).replace("{bis}", esc(de(w.bis))), true];
}
// Inhalt des Ergebnisses als Karte: Laden oder Fehler.
const sucheKarte = inhalt => `<div class="card">${inhalt}</div>`;
// Text der Adresse #/suche/<Text> (Verweise, Fehlerprotokoll): dekodiert, höchstens SUCHE_TEXT_MAX Zeichen; eine kaputte Kodierung gilt als kein Text.
function sucheAdressText() {
  try { return decodeURIComponent(hashTeile().slice(1).join("/")).trim().slice(0, SUCHE_TEXT_MAX); } catch (e) { return ""; }
}
// Seite „Suche“: Formular mit den gemerkten Kriterien und darunter das letzte Ergebnis. Ein neuer Text in der Adresse ersetzt die Kriterien
// (übriges wie die Vorgabe) und sucht gleich; dieselbe Adresse noch einmal (Zurück vom Tag) zeigt die gemerkte Liste ohne neue Anfrage.
async function seiteSuche() {
  const adresse = sucheAdressText(), neu = adresse && adresse !== suchAdresse;
  if (!adresse) suchAdresse = "";
  if (neu) { suchWahl = {...sucheVorgabe(), text: adresse}; suchErgebnis = null; }
  suchWahl ??= sucheVorgabe();
  const w = suchWahl;
  // zuweisen statt addEventListener: Bei gleichem HTML bleibt der DOM stehen (inhaltSetzen), nachher läuft trotzdem und bände sonst doppelt
  window.nachher = () => {
    const feld = $("#s-text");
    if (feld) { feld.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); sucheStarten(); } }; feld.oninput = sucheNachPause; }
    if ($("#s-art")) $("#s-art").onchange = sucheStarten;
    for (const id of ["s-von", "s-bis"]) if ($("#" + id)) $("#" + id).onchange = () => sucheZeitraumMarkieren("");
    if ($("#s-ort")) { artBinden("s-ort"); $("#s-ort").onclick = e => { if (e.target.closest("button")) sucheStarten(); }; }
    if ($("#s-zeitraum")) $("#s-zeitraum").onclick = e => { const b = e.target.closest("button"); if (b) sucheZeitraumWaehlen(b.dataset.v); };
    // am Ergebnis, nicht am Knopf: Das gemerkte Ergebnis zeichnet seiteSuche selbst (Zurück vom Tag), sucheZeigen läuft dann nicht
    if ($("#s-ergebnis")) $("#s-ergebnis").onclick = e => { if (e.target.closest("#s-alle")) sucheZeitraumWaehlen(SUCHE_ALLE); };
    zeitTagSprung();
    if (neu) { suchAdresse = adresse; sucheStarten(); }       // erst hier merken: Eine überholte Seite (zeigen) kommt nie bis nachher
  };
  return `<div class="card suche"><h2>Tage suchen</h2>
    <label for="s-text">Text in der Anmerkung</label><input id="s-text" type="search" maxlength="${SUCHE_TEXT_MAX}" value="${esc(w.text)}" autocomplete="off">
    <label for="s-art">Art</label>${sucheAuswahl("s-art", sucheArten(), w.art)}
    ${einOrt() ? "" : `<label id="s-ort-titel">Ort</label>${segHtml(SUCHE_ORTE, w.ort, {id: "s-ort", beschriftet: "s-ort-titel"})}`}
    <label id="s-zeitraum-titel">Zeitraum</label>${segHtml(SUCHE_ZEITRAEUME, w.zeitraum, {id: "s-zeitraum", beschriftet: "s-zeitraum-titel"})}
    <div class="reihe"><div><label for="s-von">Von</label><input id="s-von" type="date" ${ZEIT_KAL_GRENZEN} value="${esc(w.von)}"></div>
      <div><label for="s-bis">Bis</label><input id="s-bis" type="date" ${ZEIT_KAL_GRENZEN} value="${esc(w.bis)}"></div></div>
    <div class="knoepfe"><button type="button" class="prim" ${kl("sucheStarten")}>Suchen</button></div></div>
    <div id="s-ergebnis" aria-live="polite">${suchErgebnis ? sucheErgebnisHtml(suchErgebnis) : sucheLeerHtml(SUCHE_START)}</div>`;
}
// Zeigt das Ergebnis und macht die Tage antippbar und per Tastatur erreichbar (wie in Woche und Monat öffnet ein Tag die Seite Tag).
function sucheZeigen(html) {
  const ziel = $("#s-ergebnis");
  ziel.innerHTML = html; beschriften(ziel); zeitTagSprung();
}
// Markiert eine Schnellwahl als gewählt ("" = eigener Zeitraum, nach einer Änderung von Von oder Bis).
function sucheZeitraumMarkieren(k) {
  document.querySelectorAll("#s-zeitraum button").forEach(b => { b.classList.toggle("on", b.dataset.v === k); b.setAttribute("aria-pressed", b.dataset.v === k); });
}
// Schnellwahl (oder „In allen Jahren suchen“): setzt Von und Bis und sucht.
function sucheZeitraumWaehlen(k) {
  const z = sucheZeitraum(k);
  $("#s-von").value = z.von; $("#s-bis").value = z.bis; sucheZeitraumMarkieren(k);
  sucheStarten();
}
// Tippen im Suchfeld: sucht nach SUCHE_TIPP_MS ohne weitere Eingabe (nur, solange die Seite Suche noch da ist).
function sucheNachPause() {
  clearTimeout(suchTimer);
  suchTimer = setTimeout(() => { if ($("#s-text")) sucheStarten(); }, SUCHE_TIPP_MS);
}
// Abfrage an GET /suche aus den Kriterien w: nur Angaben mit Wert; leeres Von oder Bis heißt offen und geht als Grenze 1970 bzw. 2200 mit (der Dienst braucht beide).
function sucheAbfrage(w) {
  const grenzen = {...w, von: w.von || `${ZEIT_JAHR_MIN}-01-01`, bis: w.bis || `${ZEIT_JAHR_MAX}-12-31`};
  return new URLSearchParams(Object.entries(grenzen).filter(([k, v]) => v && k !== "zeitraum"));
}
// Liest die Kriterien aus dem Formular, fragt den Dienst und zeigt Laden, Ergebnis oder Fehler; die Eingaben bleiben stehen.
// Eine Antwort, die eine neuere Suche überholt hat, wird verworfen.
async function sucheStarten() {
  clearTimeout(suchTimer);
  const feld = id => $("#" + id).value, nr = ++suchNr;
  suchWahl = {text: feld("s-text").trim(), art: feld("s-art"), ort: einOrt() ? "" : $("#s-ort button.on")?.dataset.v ?? "", von: feld("s-von"), bis: feld("s-bis"),
    zeitraum: $("#s-zeitraum button.on")?.dataset.v ?? ""};
  const abfrage = sucheAbfrage(suchWahl);
  sucheZeigen(sucheKarte(`<div class="lade klein" role="status" aria-busy="true" aria-label="Sucht …"></div>`));
  try {
    const antwort = await api("GET", "/suche?" + abfrage);
    if (nr !== suchNr || !$("#s-ergebnis")) return;
    suchErgebnis = antwort; sucheZeigen(sucheErgebnisHtml(suchErgebnis));
  } catch (e) {
    if (nr !== suchNr || !$("#s-ergebnis")) return;
    suchErgebnis = null;
    sucheZeigen(sucheKarte(meldung(e.message)));
  }
}
