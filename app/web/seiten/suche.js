"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Reiter „Suche“ (Auftrag A6, 25.11.2026): Tage nach Text in der Anmerkung, Art, Ort und Zeitraum finden (GET /api/suche); ein Treffer öffnet den Tag.
const SUCHE_ARBEITSTAG = "arbeitstag";                                  // wie suche.ARBEITSTAG im Kern: die Art „" (gewöhnlicher Arbeitstag)
const SUCHE_TEXT_MAX = 100;                                             // wie suche.TEXT_MAX
const SUCHE_ORTE = [["", "Alle"], ["ho", "Homeoffice"], ["dst", "Büro"]];
const SUCHE_START = "Suchtext eingeben oder Filter wählen, dann „Suchen“ tippen.";
const SUCHE_LEER = "Keine Tage gefunden. Ändere den Suchtext, die Filter oder den Zeitraum.";
const SUCHE_ISO = /^\d{4}-\d{2}-\d{2}$/;                                // nur so wird ein Datum Teil von data-d und der Adresse des Tages
// Kriterien und letzte Antwort, solange die App offen ist: Zurück vom Tag zeigt dieselbe Liste wieder. suchAdresse: zuletzt übernommener Text der Adresse.
let suchWahl = null, suchErgebnis = null, suchAdresse = "";
// Vorgabe: alles im laufenden Jahr.
const sucheVorgabe = () => ({text: "", art: "", ort: "", von: `${heute.getFullYear()}-01-01`, bis: `${heute.getFullYear()}-12-31`});

// Auswahl aus [Wert, Text]-Paaren mit dem gewählten Wert.
const sucheAuswahl = (id, paare, gewaehlt) => `<select id="${id}">${paare.map(([w, t]) => `<option value="${w}"${w === gewaehlt ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
// Arten zur Wahl: alle, Arbeitstag und jede Art, deren Modul eingeschaltet ist.
const sucheArten = () => [["", "Alle Arten"], [SUCHE_ARBEITSTAG, "Arbeitstag"], ...Object.entries(ARTEN).filter(([k]) => k && artAn(k))];
// Treffer als Tag für tagZeileHtml (die setzt Datum, Wochentag, Zeiten und Art roh ein): Datum nur als ISO, Art nur aus ARTEN, Text maskiert,
// Gesamtzeit rechts und Dienstbefreiung nur aus ganzen Minuten ab 0; Notiz und Text der Dienstbefreiung maskiert tagZeileHtml selbst.
function sucheTag(t) {
  const datum = SUCHE_ISO.test(t.datum) ? t.datum : "";
  return {datum, tag: datum ? +datum.slice(8) : "", wt: esc(String(t.datum_text || "").split(" ")[0]), ho: esc(t.ho || ""), dst: esc(t.dst || ""),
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
  if (!e.anzahl) return sucheLeerHtml(SUCHE_LEER);
  const mehr = e.mehr ? `<p class="hinweis">Gezeigt sind die neuesten ${e.treffer.length}. Grenze den Zeitraum ein, um die übrigen zu sehen.</p>` : "";
  return `<section class="card" aria-labelledby="s-zahl"><h2 id="s-zahl">${e.anzahl === 1 ? "1 Tag" : `${e.anzahl} Tage`} gefunden</h2>${sucheZeilen(e.treffer)}${mehr}</section>`;
}
// Leerzustand (vor der ersten Suche, ohne Treffer): Karte mit Lupe und Satz wie die Zeit-Seiten; der Knopf „Suchen“ steht schon darüber.
const sucheLeerHtml = text => `<div class="card leer">${sym("suche")}<p>${text}</p></div>`;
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
  window.nachher = () => {
    $("#s-text")?.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); sucheStarten(); } });
    if ($("#s-ort")) artBinden("s-ort");
    zeitTagSprung();
    if (neu) { suchAdresse = adresse; sucheStarten(); }       // erst hier merken: Eine überholte Seite (zeigen) kommt nie bis nachher
  };
  return `<div class="card suche"><h2>Tage suchen</h2>
    <label for="s-text">Text in der Anmerkung</label><input id="s-text" type="search" maxlength="${SUCHE_TEXT_MAX}" value="${esc(w.text)}" autocomplete="off">
    <label for="s-art">Art</label>${sucheAuswahl("s-art", sucheArten(), w.art)}
    ${einOrt() ? "" : `<label id="s-ort-titel">Ort</label>${segHtml(SUCHE_ORTE, w.ort, {id: "s-ort", beschriftet: "s-ort-titel"})}`}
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
// Liest die Kriterien aus dem Formular, fragt den Dienst und zeigt Laden, Ergebnis oder Fehler; die Eingaben bleiben stehen.
async function sucheStarten() {
  const feld = id => $("#" + id).value;
  suchWahl = {text: feld("s-text").trim(), art: feld("s-art"), ort: einOrt() ? "" : $("#s-ort button.on")?.dataset.v ?? "", von: feld("s-von"), bis: feld("s-bis")};
  const abfrage = new URLSearchParams(Object.entries(suchWahl).filter(([, v]) => v));
  sucheZeigen(sucheKarte(`<div class="lade klein" role="status" aria-busy="true" aria-label="Sucht …"></div>`));
  try {
    suchErgebnis = await api("GET", "/suche?" + abfrage);
    sucheZeigen(sucheErgebnisHtml(suchErgebnis));
  } catch (e) {
    suchErgebnis = null;
    sucheZeigen(sucheKarte(meldung(e.message)));
  }
}
