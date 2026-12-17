"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Seite „Export“ (M5): erste Karte „Teilen statt Herunterladen“, dann die Karte „Zeitraum“ mit der Wahl für alle Karten, je Export eine Karte mit Vorschau und Format-Knöpfen.
const EXPORT_VORSCHAU = 5;                                       // Zeilen der Vorschau je Karte
const EXPORT_ARBEITSTAG = "Arbeitstag";                           // Name der Art "" wie in der Suche (gewöhnlicher Arbeitstag)
// Felder in exportWahl, die „Heute“ eines Felds zurücksetzt: Monat (j, m) und Jahr der Homeoffice-Übersicht und des Kalenders (nj).
const EXPORT_HEUTE = {monat: ["j", "m"], nj: ["nj"]};
const FORMATE_MONAT = [["PDF", "pdf"], ["Excel", "xlsx"], ["CSV", "csv"]];
// Hinweis ohne Teilen-Menü: In der Android-App (ihre Hülle meldet sich als ZeiterfassungHuelle) speichert der Speichern-Dialog des Geräts, sonst lädt der Browser herunter.
const EXPORT_OHNE_TEILEN = {android: "Die Dateien speicherst du über den Speichern-Dialog deines Geräts.", sonst: "Dieser Browser hat kein Teilen-Menü. Die Dateien werden heruntergeladen."};
const KALENDER_OHNE = ["", "krank_dienst"];                    // Arten ohne Termin im Kalender (export.ICS_ARTEN)
// Speichert den Schalter „Teilen statt Herunterladen“.
function teilenSchalten(an) { try { localStorage.setItem(EIGEN + "ho_teilen", an ? "1" : "0"); } catch (e) {} }
// Übernimmt den gewählten Monat („JJJJ-M“) in die Auswahl der Export-Seite und zeichnet neu.
function exportMonatWaehlen(w) { const [j, m] = w.split("-").map(Number); if (j && m) { exportWahl.j = j; exportWahl.m = m; zeigen(); } }
// Übernimmt das gewählte Jahr (Homeoffice-Übersicht und Kalender).
function exportJahrWaehlen(w) { exportWahl.nj = +w; zeigen(); }
// „Heute“ eines Felds: setzt nur dessen Wahl zurück (feld aus EXPORT_HEUTE), ohne feld alle; seiteExport füllt sie mit heute.
function exportHeute(feld) { if (exportWahl) (EXPORT_HEUTE[feld] || Object.keys(exportWahl)).forEach(k => delete exportWahl[k]); zeigen(); }
// Wahl der Export-Seite: gültige Felder bleiben, fehlende oder ungültige werden heute (sonst der neueste Zeitraum mit Einträgen).
// Eingaben: alte Wahl (oder null), Monate „JJJJ-MM“ und Jahre mit Einträgen (neueste zuerst). Rückgabe {j, m, nj}.
function exportWahlPruefen(w, mit, jahre) {
  const hm = `${heute.getFullYear()}-${pad(heute.getMonth() + 1)}`, vm = mit.includes(hm) ? hm : mit[0];
  const vj = jahre.includes(heute.getFullYear()) ? heute.getFullYear() : jahre[0], alt = w || {}, monatOk = mit.includes(`${alt.j}-${pad(alt.m)}`);
  return {j: monatOk ? alt.j : +vm.slice(0, 4), m: monatOk ? alt.m : +vm.slice(5), nj: jahre.includes(alt.nj) ? alt.nj : vj};
}
// Vorschau als Tabelle (Baustein tabelleHtml): Kopf und Zeilen aus Texten, alles maskiert.
const vorschauTabelle = (kopf, zeilen) => tabelleHtml(kopf.map(esc), zeilen.map(z => `<tr>${z.map(w => `<td>${esc(w)}</td>`).join("")}</tr>`).join(""));
// Auswahl der Karte „Zeitraum“ mit Etikett und Knopf „Aktueller Monat“ bzw. „Aktuelles Jahr“ (feld aus EXPORT_HEUTE); wechsel ist der Name aus WECHSEL.
const exportAuswahl = (id, etikett, wechsel, feld, werte, gewaehlt, was) => auswahlHeute(id, etikett, werte, gewaehlt, wechsel, kl("exportHeute", feld), was);
// Karte eines Exports; ohne erlaubten Format-Knopf fehlt sie ganz.
function exportKarte(id, titel, vorschau, knoepfe) {
  return knoepfe ? karteMitTitel(`${id}-t`, esc(titel), `<p class="vorschau-titel">Vorschau</p>${vorschau}${knoepfe}`) : "";
}
// Vorschau Monat: die ersten Tage mit Eintrag; HO und Büro wie vom Server, Ist aus Minuten, an Tagen ohne Zeit die Art.
function monatVorschau(tage) {
  const zeilen = tage.filter(z => z.art || z.ho || z.dst).slice(0, EXPORT_VORSCHAU)
    .map(z => [`${z.tag}. ${z.wt}`, ...(einOrt() ? [] : [z.ho, z.dst]), z.ist_soll_min ? zeitText(z.ist_soll_min) : ARTEN[z.art] || ""]);
  return vorschauTabelle(einOrt() ? ["Tag", "Ist"] : ["Tag", "HO", "Büro", "Ist"], zeilen);
}
// Vorschau Homeoffice-Übersicht: die Pflichtzeilen mit denselben Texten und in derselben Reihenfolge wie PDF und Excel (bericht.uebersicht_zeilen).
function uebersichtVorschau(s) {
  return vorschauTabelle(["Angabe", "Wert"], UEBERSICHT_ZEILEN.map(([feld, text]) => [text, s[feld]]));
}
// Zeilen der Kalender-Vorschau: Zahl der Tage je Art im Jahr nj, alle Arten, die als Termin in den Kalender kommen (die Datei hat sie auch alle).
function kalenderZeilen(tage, nj) {
  const zahl = {};
  tage.filter(t => +t.datum.slice(0, 4) === nj && !KALENDER_OHNE.includes(t.art)).forEach(t => { zahl[t.art] = (zahl[t.art] || 0) + 1; });
  return Object.keys(ARTEN).filter(a => zahl[a]).map(a => [ARTEN[a], zahl[a]]);
}
// Karte Kalender eines Jahres (nj): Vorschau und die Knöpfe „In Kalender übernehmen“ und die Dateien (ICS) des Jahres und aller Jahre, benannt nach dem Format wie die anderen Karten.
// Ohne Abwesenheit im Jahr ein Satz statt leerer Tabelle und ohne die Knöpfe des Jahres (seine Datei wäre leer); „ICS alle Jahre“ bleibt, solange
// ein anderes Jahr Abwesenheiten hat. Ohne erlaubtes Format fehlt die Karte.
function kalenderKarte(nj, tage) {
  const alleJahre = ["ICS alle Jahre", "api/kalender.ics"];
  const knoepfe = exportKnoepfe([[`${nj} in Kalender übernehmen`, `api/kalender/${nj}.ics${ANSEHEN}`], [`ICS ${nj}`, `api/kalender/${nj}.ics`], alleJahre], "Kalender");
  const zeilen = kalenderZeilen(tage, nj);
  if (!knoepfe || zeilen.length) return exportKarte("ex-kal", "Kalender (Abwesenheiten)", vorschauTabelle(["Art", "Tage"], zeilen), knoepfe);
  const gesamt = tage.some(t => !KALENDER_OHNE.includes(t.art)) ? exportKnoepfe([alleJahre], "Kalender") : "";
  return karteMitTitel("ex-kal-t", "Kalender (Abwesenheiten)", leerHtml(`Keine Abwesenheiten in ${Number(nj)}.`) + gesamt);
}
// Vorschau „Alle erfassten Tage“: die ersten Zeilen der Datei (Datum, Art, Stunden aus Minuten).
function alleVorschau(tage) {
  return vorschauTabelle(["Datum", "Art", "Stunden"], tage.slice(0, EXPORT_VORSCHAU).map(t => [de(t.datum), t.art ? ARTEN[t.art] || "" : EXPORT_ARBEITSTAG, t.ho_minuten + t.dienststelle_minuten ? zeitText(t.ho_minuten + t.dienststelle_minuten) : ""]));
}
// Erste Karte: Teilen statt Herunterladen (wo das Gerät es kann) und der Verweis auf den Monatsnachweis.
function teilenKarte() {
  const teilen = teilenMoeglich() ? `<div class="zeile"><span>Teilen statt Herunterladen<br><small>öffnet das Teilen-Menü deines Geräts</small></span><input type="checkbox" ${teilenAn() ? "checked" : ""}${alsApp() ? " disabled" : ""} data-wechsel="teilenSchalten" aria-label="Teilen statt Herunterladen"></div>${alsApp() ? `<p class="hinweis">Als App vom Home-Bildschirm gilt immer das Teilen-Menü („In Dateien sichern“).</p>` : ""}` : `<p class="hinweis">${globalThis.ZeiterfassungHuelle ? EXPORT_OHNE_TEILEN.android : EXPORT_OHNE_TEILEN.sonst}</p>`;
  const nachweis = seiteWeg("monatsnachweis") ? "" : `<p class="hinweis">Den Nachweis für deinen Arbeitgeber erstellst du ${wegLink("export", "monatsnachweis")}.</p>`;
  return `<section class="card" aria-label="Teilen">${teilen}${nachweis}</section>`;
}
// Seite „Export“: wählbar sind nur Monate und Jahre mit Einträgen; Vorschauen laden nur für Karten, die ein Modul erlaubt.
async function seiteExport() {
  const mit = (await api("GET", "/zeitraeume")).monate, jahre = [...new Set(mit.map(x => +x.slice(0, 4)))];   // nur Monate und Jahre mit Einträgen, neueste zuerst
  if (!mit.length) return karteMitTitel("ex-leer-t", "Export", leerHtml("Noch keine Einträge. Sobald Tage erfasst sind, stehen hier die Auswertungen der Monate und Jahre mit Einträgen."));
  exportWahl = exportWahlPruefen(exportWahl, mit, jahre);
  const {j: ej, m: em, nj} = exportWahl, mo = `api/monat/${ej}/${em}`;
  const brauchtTage = linkAn("x.ics") || linkAn("x.csv");
  const [monatDaten, s, alle] = await Promise.all([api("GET", `/monat/${ej}/${em}`), modulAn("nachweis") && hoModus() !== "kein" ? api("GET", `/steuer/${nj}`) : null,
    brauchtTage ? api("GET", "/export.json") : {tage: []}]);
  const monatKarte = exportKarte("ex-monat", `Monat ${MONATE[em - 1]} ${ej}`, monatVorschau(monatDaten.tage), exportKnoepfe(FORMATE_MONAT.map(([n, e]) => [n, `${mo}.${e}`]), `Monat ${MONATE[em - 1]} ${ej}`));
  const jahrKarten = (s ? exportKarte("ex-jahr", `Homeoffice-Übersicht ${nj}`, uebersichtVorschau(s), exportKnoepfe(FORMATE_UEBERSICHT.map(([n, e]) => [n, `api/steuer/${nj}.${e}`]), `Homeoffice-Übersicht ${nj}`)) : "")
    + kalenderKarte(nj, alle.tage);
  // Ein Feld nur, wenn eine Karte darunter es braucht (Monat für die Karte Monat, Jahr für Homeoffice-Übersicht und Kalender).
  const wahl = (monatKarte ? exportAuswahl("ex-monat", "Monat (nur Monate mit Einträgen)", "exportMonatWaehlen", "monat", mit.map(x => [x, `${MONATE[+x.slice(5) - 1]} ${x.slice(0, 4)}`]), `${ej}-${pad(em)}`, "aktueller Monat") : "")
    + (jahrKarten ? exportAuswahl("ex-jahr", "Jahr (nur Jahre mit Einträgen)", "exportJahrWaehlen", "nj", jahre.map(x => [x, String(x)]), nj, "aktuelles Jahr") : "");
  return teilenKarte() + (wahl ? karteMitTitel("ex-wahl-t", "Zeitraum", wahl, {klasse: "export-wahl"}) : "") + monatKarte + jahrKarten
    + exportKarte("ex-alle", "Alle erfassten Tage", alleVorschau(alle.tage), exportKnoepfe([["CSV", "api/export.csv"]], "Alle Tage"));
}
