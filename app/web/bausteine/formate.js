"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Format-Knöpfe der Exporte nach den Format-Modulen (ex_pdf, ex_office …); gemeinsam für die Seiten Export und Steuer, damit abgeschaltete Formate überall fehlen.
// Formate der Homeoffice-Übersicht (api/steuer/<Jahr>.<Endung>): [Name, Endung].
const FORMATE_UEBERSICHT = [["PDF", "pdf"], ["Excel", "xlsx"]];
const ENDUNG_MODUL = {pdf: "ex_pdf", docx: "ex_office", xlsx: "ex_office", csv: "ex_daten", ics: "ex_kalender"};   // Word (docx) nur beim Monatsnachweis
// Ist der Link eines Exports (nach Dateiendung) bei den eingeschalteten Modulen erlaubt?
const linkAn = u => modulAn(ENDUNG_MODUL[u.split("?")[0].split(".").pop()] || "");
// Format-Knöpfe einer Karte (erster hervorgehoben), nur die von den Modulen erlaubten; leer, wenn keiner bleibt.
function exportKnoepfe(links, titel) {
  const an = links.filter(([, u]) => linkAn(u));
  return an.length ? `<div class="knoepfe">${an.map(([n, u], i) => `<a class="btn${i ? "" : " prim"}" href="${u}" aria-label="${esc(`${titel}: ${n}`)}">${esc(n)}</a>`).join("")}</div>` : "";
}
