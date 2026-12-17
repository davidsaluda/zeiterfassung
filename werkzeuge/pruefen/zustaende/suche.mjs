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
  // Usability 09.12.2026, U8: Schnellwahl des Zeitraums (ab Werk „Letzte 12 Monate“), Wechsel sucht von selbst
  ["suche/zeitraum", "suche", `${SUCHE_ALS(TREFFER)} const knoepfe = [...document.querySelectorAll("#s-zeitraum button")];
    if (knoepfe.map(b => b.textContent.replace(/\\s+/g, " ").trim()).join("|") !== "Dieses Jahr|Letzte 12 Monate|Alle Jahre") throw new Error("Schnellwahl fehlt: " + knoepfe.map(b => b.textContent));
    if (document.querySelector("#s-zeitraum [aria-pressed=true]")?.textContent.replace(/\\s+/g, " ") !== "Letzte 12 Monate") throw new Error("Vorgabe ist nicht „Letzte 12 Monate“");
    if (knoepfe.some(b => b.getBoundingClientRect().height < 44)) throw new Error("Schnellwahl unter 44 px");
    __k("Alle Jahre"); await __ruhig();
    if (document.querySelector("#s-von").value !== "" || document.querySelector("#s-bis").value !== "") throw new Error("Alle Jahre lässt Von und Bis nicht leer");
    if (document.querySelectorAll("#s-ergebnis .tag[data-d]").length !== 3) throw new Error("Wechsel des Zeitraums sucht nicht von selbst");`, {fokus: true}],
  // U8: Leermeldung nennt den Zeitraum und bietet „In allen Jahren suchen“
  ["suche/keine-treffer-zeitraum", "suche", `${SUCHE_ALS({anzahl: 0, mehr: false, treffer: []})} __k("Dieses Jahr"); await __ruhig();
    const leer = document.querySelector("#s-ergebnis .card.leer"), j = heute.getFullYear();
    if (!leer?.innerText.includes("01.01." + j) || !leer.innerText.includes("31.12." + j)) throw new Error("Leermeldung ohne Zeitraum: " + leer?.innerText);
    location.hash = "#/monat"; await __ruhig(); location.hash = "#/suche"; await __ruhig();   // gemerktes Ergebnis nach Weg und Zurück: Knopf muss weiter wirken
    __k("In allen Jahren suchen"); await __ruhig();
    if (document.querySelector("#s-von").value !== "" || document.querySelector("#s-zeitraum [aria-pressed=true]")?.dataset.v !== "alle") throw new Error("„In allen Jahren suchen“ setzt den Zeitraum nicht");
    if (document.querySelector("#s-ergebnis .card.leer button")) throw new Error("Knopf bleibt, obwohl schon alle Jahre durchsucht sind");`],
  // U8: Tippen sucht nach kurzer Pause von selbst, Art und Ort ebenso
  ["suche/tippen", "suche", `${SUCHE_ALS(TREFFER)} const f = document.querySelector("#s-text"); f.value = "Nacht"; f.dispatchEvent(new Event("input", {bubbles: true}));
    await new Promise(r => setTimeout(r, 600)); await __ruhig();
    if (document.querySelectorAll("#s-ergebnis .tag[data-d]").length !== 3) throw new Error("Tippen sucht nicht von selbst");
    document.querySelector("#s-ergebnis").innerHTML = ""; const art = document.querySelector("#s-art"); art.value = "urlaub"; art.dispatchEvent(new Event("change", {bubbles: true})); await __ruhig();
    if (document.querySelectorAll("#s-ergebnis .tag[data-d]").length !== 3) throw new Error("Wechsel der Art sucht nicht von selbst");`],
  ["suche/fehler", "suche", `${SUCHE_ALS({fehler: "Suche: „von“ liegt nach „bis“"})} ${SUCHEN}
    if (!document.querySelector("#s-ergebnis .fehler")) throw new Error("Fehlermeldung fehlt");`],
];
