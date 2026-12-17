"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Seite „Steuer“ (Homeoffice-Übersicht): Jahreswerte (Quote, Stunden, Tage) zur Information, Krank- und Elternzeit-Zeiträume, Startwerte (R8).
// Zeile mit Titel und Wert, beide maskiert.
const steuerZeile = (t, v) => wertZeile(esc(t), esc(v));
// Auftrag 29.11.2026, wie bericht.zutreffend: eine Zahl zählt nur über 0 und mit eingeschaltetem Modul (gleichnamig, außer STEUER_MODUL).
const STEUER_MODUL = {krank_attest: "krank", krank_dienst: "krank", befreit_tage: "dienstbefreiung"};
const steuerZutreffend = (feld, wert) => wert > 0 && modulAn(STEUER_MODUL[feld] || feld);
// Zeile einer Zahl nur, wenn sie zutrifft (Feldname feld, Wert wert).
const steuerWenn = (feld, t, wert) => steuerZutreffend(feld, wert) ? steuerZeile(t, wert) : "";
// Ein Zeitraum (Kranktage oder Elternzeit): Von bis Bis mit Zahl der Tage, Hinweis über die Jahresgrenze; bei Krank Attest-Text und Abgabe-Datum.
function steuerZeitraum(z) {
  const unter = [z.attest_datum ? `Attest abgegeben am ${esc(z.attest_datum)}` : "", esc(z.hinweis)].filter(Boolean).join(" · ");
  return `<div class="zeile zeitraum"><span>${esc(z.von)} bis ${esc(z.bis)} <span class="am-stueck">(${anzahl(z.tage, "Tag", "Tage")})</span>${unter ? `<br><small>${unter}</small>` : ""}</span>${z.attest_text ? `<b>${esc(z.attest_text)}</b>` : ""}</div>`;
}
// Karte einer Liste von Zeiträumen mit dem Jahr im Titel (id: Kennung des Titels); ohne Zeitraum keine Karte.
const steuerZeitraeume = (id, titel, liste) => liste.length ? karteMitTitel(id, `${titel} ${jahr}`, liste.map(steuerZeitraum).join("")) : "";
// Block der Startwerte (nur im Jahr von „Erfassung gültig ab“): Stand bis zum Vortag, gleiche Zeilen wie bericht._start_zeilen (Stunden immer, Tage nur, wenn sie zutreffen).
function steuerStart(s) {
  const st = s.start;
  return !st ? "" : karteMitTitel("st-start-t", esc(`Stand bis ${s.stand_bis} (Startwerte)`), `
    ${steuerZeile("HO-Stunden", zeitText(st.ho_min))}${steuerZeile("Büro-Stunden", zeitText(st.dst_min))}${steuerWenn("urlaub", "Erholungsurlaub (Tage)", st.urlaub)}
    ${steuerWenn("gleittage", "Gleittage", st.gleittage)}${steuerWenn("krank", "Kranktage", st.krank)}${steuerWenn("kind_krank", "Kind krank (Tage)", st.kind_krank)}`);
}
// Karte „Abwesenheit“: Erholungsurlaub hervorgehoben, darunter nur Zahlen, die zutreffen; trifft keine zu, fehlt die Karte.
function steuerAbwesenheit(s, kern) {
  const zeilen = `${steuerWenn("angespart", "Angesparter Urlaub (Tage)", s.angespart)}${steuerWenn("gleittage", "Gleittage", s.gleittage)}
      ${steuerWenn("sonderurlaub", "Sonderurlaub (Tage)", s.sonderurlaub)}
      ${steuerWenn("krank", "Kranktage (ohne „Krank im Dienst“)", s.krank)}${steuerZutreffend("krank", s.start?.krank) ? steuerZeile("davon vor Beginn der Erfassung", s.start.krank) : ""}${steuerWenn("krank_attest", "davon mit Attest", s.krank_attest)}
      ${steuerWenn("kind_krank", "Kind krank (Tage)", s.kind_krank)}${steuerWenn("dienstbefreiung", "Dienstbefreiung (Tage)", s.dienstbefreiung)}
      ${steuerWenn("befreit_tage", "Dienstbefreiung stundenweise (Tage)", s.befreit_tage)}${steuerZutreffend("dienstbefreiung", s.befreit_min) ? steuerZeile("Dienstbefreiung stundenweise (Stunden)", esc(s.befreit_stunden)) : ""}
      ${steuerWenn("krank_dienst", "Krank im Dienst (nur aufgeführt)", s.krank_dienst)}${steuerWenn("elternzeit_tage", "Tage in Elternzeit", s.elternzeit_tage)}`;
  const urlaub = steuerZutreffend("urlaub", s.urlaub) ? kern("Erholungsurlaub (Tage)", s.urlaub) : "";
  return urlaub || zeilen.trim() ? karteMitTitel("st-abw-t", `Abwesenheit ${jahr}`, `
      ${urlaub}
      ${zeilen}`, {klasse: "spiel"}) : "";
}
// Seite „Steuer“ des gewählten Jahres; Quote, Stunden und HO-/Büro-Tage immer, alles andere nur, wenn es zutrifft (wie die Exporte, Auftrag 29.11.2026). Formate wie auf der Seite Export (exportKnoepfe, Format-Module);
// ist keines erlaubt, fehlt die Karte „Übersicht herunterladen“. Ein Jahr ganz vor dem Erfassungsbeginn zeigt nur den Satz vorErfassungHtml.
async function seiteSteuer() {
  const s = await api("GET", `/steuer/${jahr}`);
  if (s.vor_erfassung_ab) return karteMitTitel("st-ho-t", `Homeoffice ${esc(jahr)}`, vorErfassungHtml(s.vor_erfassung_ab));   // Jahr ganz vor dem Erfassungsbeginn (16.12.2026): nur der Satz
  const knoepfe = exportKnoepfe(FORMATE_UEBERSICHT.map(([n, e]) => [n, `api/steuer/${jahr}.${e}`]), `Homeoffice-Übersicht ${jahr}`);
  // Hervorgehobener Wert, nur Etikett und Zahl: die Herleitung steht einmal in den Zeilen darunter (D22); neutral, weil Jahresquote und Urlaubstage hier keinen Ampelstatus haben (D21).
  const kern = (titel, wert) => `<div class="spiel-kern neutral"><span>${titel}</span><b>${esc(wert)}</b></div>`;
  return `<div class="gitter paar">${karteMitTitel("st-ho-t", `Homeoffice ${jahr}`, `
      ${UEBERSICHT_ZEILEN.map(([feld, text]) => feld === "quote" ? kern(text, s[feld]) : steuerZeile(text, s[feld])).join("")}`, {klasse: "spiel"})}
    ${steuerAbwesenheit(s, kern)}</div>
    ${steuerStart(s)}
    ${knoepfe ? karteMitTitel("st-laden-t", `Übersicht ${jahr} herunterladen`, knoepfe) : ""}
    ${steuerZeitraeume("st-krank-t", "Kranktage", modulAn("krank") ? s.krank_zeitraeume : [])}${steuerZeitraeume("st-ez-t", "Elternzeit", s.elternzeit_zeitraeume)}`;
}
