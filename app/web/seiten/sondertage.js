"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Reiter „Sondertage“: Zähler für Sonderurlaub, Kind krank und Dienstbefreiung je Jahr, dazu das Freizeitkonto seit Beginn der Konten. Das Limit für Kind krank
// kommt aus der API (Regel kind_krank_max) und wird in den Einstellungen geändert, den Stand des Freizeitkontos legt die Person unter Person fest.
const LIMIT_WEG = "#/einstellungen/arbeitszeit";                 // mit „/<Jahr>“: die Einstellungen öffnen im Jahr der Seite
const STAND_WEG = "#/einstellungen/person";
const FREIZEIT_LISTE_MAX = 20;                                    // so viele Tage je Liste sofort, der Rest hinter „Alle zeigen“
const FREIZEIT_LEER = {geleistet: "Noch keine Arbeit an freien Tagen.", genommen: "Noch kein Freizeitausgleich genommen."};
// Karten „Sonderurlaub“, „Kind krank“ und „Dienstbefreiung“ des Jahres (nur eingeschaltete Module).
function sondertageKarten(u) {
  const start = u.kind_krank_start ? `<p class="hinweis">davon ${u.kind_krank_start} aus Startwerten</p>` : "";
  const voll = u.kind_krank_rest === 0 ? `<p class="hinweis">Das Limit für ${jahr} ist erreicht.</p>` : "";
  return [modulAn("sonderurlaub") ? karteMitTitel("so-urlaub-t", `Sonderurlaub ${jahr}`, `${wertZeile("Verbraucht", u.sonderurlaub)}
      <p class="hinweis">Sonderurlaub trägst du am Tag unter „Mehr“ ein oder planst ihn unter Urlaub.</p>`, {mehr: md("sonderurlaub")}) : "",
    modulAn("kind_krank") ? karteMitTitel("so-kind-t", `Kind krank ${jahr}`, `${wertZeile("Verbraucht", u.kind_krank)}${start}
      ${wertZeile("Verfügbar", `noch ${u.kind_krank_rest} von ${u.kind_krank_max}`, u.kind_krank_rest === 0 ? "rot" : "")}${voll}
      <div class="knoepfe"><a class="btn" href="${LIMIT_WEG}/${jahr}">Limit ändern</a></div>`, {mehr: md("kind_krank")}) : "", befreitKarte(u)].join("");
}
// Karte „Dienstbefreiung“ des Jahres (Entscheidung des Entwicklers 09.12.2026): ganze Tage und stundenweise, ohne Limit; eigenes Modul, immer
// sichtbar wie Sonderurlaub und Kind krank (auch mit 0).
const befreitKarte = u => !modulAn("dienstbefreiung") ? "" : karteMitTitel("so-befreit-t", `${BEFREIT_NAME} ${jahr}`, `${wertZeile("Ganze Tage", u.dienstbefreiung)}
    ${wertZeile("Stundenweise", `${zeitText(u.befreit_min)} an ${anzahl(u.befreit_tage, "Tag", "Tagen")}`)}
    <p class="hinweis">Einen ganzen Tag trägst du am Tag unter „Mehr“ ein, Stunden (z. B. Arzttermin, Feuerwehr, Ehrenamt) im Feld „${BEFREIT_NAME}“ bei den Zeiten. Es gibt kein Limit.</p>`, {mehr: md("dienstbefreiung")});
// Tabelle Tag/Dauer einer Liste des Freizeitkontos; alle Texte vom Server maskiert.
const freizeitTabelle = (zeilen, name) => tabelleHtml(["Tag", "Dauer"], zeilen.map(z => `<tr><td>${esc(z.text)}</td><td>${esc(z.dauer)}</td></tr>`).join(""), {label: name});
// Liste „Geleistet“ oder „Genommen“ mit Summe, neueste zuerst; nach FREIZEIT_LISTE_MAX Tagen der Rest hinter „Alle zeigen“, leer mit Hinweis.
function freizeitListe(f, art, titel) {
  const zeilen = f[art], kopf = `<h3 class="unter" id="so-frei-${art}">${titel}</h3>`;
  if (!zeilen.length) return `${kopf}${leerHtml(FREIZEIT_LEER[art], "p")}`;
  const rest = zeilen.slice(FREIZEIT_LISTE_MAX);
  return `${kopf}${wertZeile("Summe", esc(f[art + "_summe"]))}${freizeitTabelle(zeilen.slice(0, FREIZEIT_LISTE_MAX), titel)}
    ${rest.length ? `<details class="auf"><summary>Alle zeigen (${rest.length} weitere)</summary>${freizeitTabelle(rest, `${titel}, weitere`)}</details>` : ""}`;
}
// Karte „Freizeitkonto“ (Auftrag 29.11.2026): Stand heute, Startsaldo mit Weg zu „Stand festlegen“, Listen seit Beginn der Konten.
function freizeitKarte(f) {
  return karteMitTitel("so-frei-t", "Freizeitkonto", `${wertZeile("Verfügbar (heute)", freizeitStand(f.verfuegbar_min, f.verfuegbar))}
    ${wertZeile("Startsaldo", esc(f.start))}
    <div class="knoepfe"><a class="btn" href="${STAND_WEG}">Stand festlegen</a></div>
    <p class="hinweis">Arbeit an Samstagen, Sonntagen und Feiertagen kommt aufs Freizeitkonto. Abbauen kannst du es mit der Art „Freizeitausgleich“. Die Listen zeigen alles seit Beginn der Erfassung.</p>
    ${freizeitListe(f, "geleistet", "Geleistet")}${freizeitListe(f, "genommen", "Genommen")}`, {klasse: "freizeitkonto", mehr: md("freizeit")});
}
// Seite „Sondertage“: je eingeschaltetem Modul eine Karte; Werte nur aus GET /api/urlaub/<Jahr> und GET /api/freizeit/verlauf.
async function seiteSondertage() {
  const frei = modulAn("freizeit");
  const [u, f] = await Promise.all([api("GET", `/urlaub/${jahr}`), frei ? api("GET", "/freizeit/verlauf") : null]);
  // Ein Jahr ganz vor dem Erfassungsbeginn: der Satz statt der Zähler, nur wenn es Zähler gäbe (das Freizeitkonto gilt über alle Jahre und bleibt)
  const paar = sondertageKarten(u);
  const vor = u.vor_erfassung_ab && paar ? karteMitTitel("so-vor-t", `Sondertage ${esc(jahr)}`, vorErfassungHtml(u.vor_erfassung_ab)) : "";
  return vor + (paar && !vor ? `<div class="gitter paar">${paar}</div>` : "") + (frei ? freizeitKarte(f) : "");
}
