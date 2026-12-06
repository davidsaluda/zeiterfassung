// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite suche (Zeit → Suche, Auftrag A6) für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.

// GET /suche… beantworten, ohne den Dienst zu fragen: Antwort, „nie“ (Ladezustand) oder Fehler mit Meldung
const SUCHE_ALS = antwort => `const echt = api; api = (m, p, b) => String(p).startsWith("/suche?") ? ${antwort === "nie" ? "new Promise(() => {})"
  : antwort.fehler ? `Promise.reject(new Error(${JSON.stringify(antwort.fehler)}))` : `Promise.resolve(${JSON.stringify(antwort)})`} : echt(m, p, b);`;
// Drei Treffer: Arbeitstag mit HO und Büro und langer Anmerkung, Urlaub ohne Zeit, Tag über Mitternacht (nur angezeigt)
const TREFFER = {anzahl: 3, mehr: false, treffer: [
  {datum: "2026-11-17", datum_text: "Di 17.11.2026", art: "", ho: "04:00", dst: "04:00", gesamt: "08:00", gesamt_min: 480, notiz: "…Besprechung mit dem Team im Büro, danach Arzttermin und am Nachmittag noch Unterlagen im Homeoffice sortiert…"},
  {datum: "2026-11-02", datum_text: "Mo 02.11.2026", art: "urlaub", ho: "", dst: "", gesamt: "", gesamt_min: 0, notiz: ""},
  {datum: "2026-10-05", datum_text: "Mo 05.10.2026", art: "", ho: "04:00", dst: "", gesamt: "04:00", gesamt_min: 240, notiz: "Nachtschicht"}]};
const SUCHEN = `__k("Suchen"); await __ruhig();`;

export const DEMO = [
  ["suche", "suche", `if (!document.querySelector("#s-ergebnis .leer")) throw new Error("Hinweis vor der ersten Suche fehlt");`],
  ["suche/treffer", "suche", `${SUCHE_ALS(TREFFER)} ${SUCHEN}
    if (document.querySelectorAll("#s-ergebnis .tag[data-d][role=button]").length !== 3 || !document.querySelector("#s-ergebnis h2")) throw new Error("Treffer fehlen, ohne Tastatur oder ohne Titel");
    if (document.querySelectorAll("#s-ergebnis .kw").length !== 2) throw new Error("Zwischenzeile je Monat fehlt");`, {fokus: true}],
  ["suche/demo", "suche", `${SUCHEN}
    const tag = document.querySelector("#s-ergebnis .tag[data-d]"); if (!tag) throw new Error("Demo-Suche ohne Treffer");
    tag.click(); await __ruhig(); if (location.hash !== "#/tag/" + tag.dataset.d) throw new Error("Treffer öffnet den Tag nicht: " + location.hash);
    location.hash = "#/suche"; await __ruhig(); if (!document.querySelector("#s-ergebnis .tag[data-d]")) throw new Error("Zurück zur Suche ohne die Liste");`],
  // Abnahme 30.11.2026: #/suche/<Text> belegt das Suchfeld vor und sucht gleich (vorher öffnete die Seite leer)
  ["suche/adresse", "suche", `${SUCHE_ALS(TREFFER)} location.hash = "#/suche/Nachtschicht"; await __ruhig();
    if (document.querySelector("#s-text").value !== "Nachtschicht") throw new Error("Text der Adresse fehlt im Feld: " + document.querySelector("#s-text").value);
    if (document.querySelectorAll("#s-ergebnis .tag[data-d]").length !== 3) throw new Error("Adresse sucht nicht von selbst");`],
  ["suche/keine-treffer", "suche", `document.querySelector("#s-text").value = "gibt es nicht"; ${SUCHEN}
    if (!document.querySelector("#s-ergebnis .card.leer .ic")) throw new Error("Leerzustand ohne Symbol");`],
  ["suche/laedt", "suche", `${SUCHE_ALS("nie")} __k("Suchen"); await __ruhig();
    const lade = document.querySelector("#s-ergebnis .lade.klein"); if (!lade || lade.closest(".card").offsetHeight > innerHeight / 2) throw new Error("Ladezustand fehlt oder bläht die Karte auf");`],
  // Abnahme 30.11.2026: Bei offener Bildschirmtastatur (Kombination „tastatur“: Fenster 476 von 812 px) saß die Tableiste über ihr und verdeckte Felder
  ["suche/tastatur", "suche", `const feld = document.querySelector("#s-text"); feld.focus(); await __ruhig();
    const offen = innerHeight < screen.height * 0.75 && navigator.maxTouchPoints > 0, nav = document.querySelector("#nav");
    if (offen && nav && nav.getClientRects().length) throw new Error("Tableiste steht über der Bildschirmtastatur");`, {fokus: true}],
  ["suche/fehler", "suche", `${SUCHE_ALS({fehler: "Suche: „von“ liegt nach „bis“"})} ${SUCHEN}
    if (!document.querySelector("#s-ergebnis .fehler")) throw new Error("Fehlermeldung fehlt");`],
];
