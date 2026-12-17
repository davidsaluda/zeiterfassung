// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite export für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {SONDER_ZUSTAND} from "./gemeinsam.mjs";

// Module nur im Browser abschalten (die Demo sperrt Regel-Änderungen) und neu zeichnen
const MODULE_AUS = aus => `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), ...${JSON.stringify(aus)}]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();`;

export const DEMO = [
  // Monatsnachweis ab Werk nur bei „Nur Büro“ (Entscheidung des Entwicklers 16.12.2026): Modul aus, die Auswertung hat zwei Reiter und keinen Verweis auf ihn
  ["export/ohne-monatsnachweis", "export", `${MODULE_AUS(["monatsnachweis"])}
    const reiter = [...document.querySelectorAll("#reiter [role=tab]")].map(t => t.textContent.trim());
    if (reiter.join("|") !== "Export|Steuer") throw new Error("Reiter der Auswertung: " + reiter.join("|"));
    if (document.querySelector('#inhalt a[href^="#/monatsnachweis"]')) throw new Error("Verweis auf den Monatsnachweis trotz Modul aus");`],
  // Reiterleiste Auswertung (Monatsnachweis, Export, Steuer) in jeder Kombination ganz lesbar, auch bei 360 px (aufbau.md 12)
  ["export/reiter-breite", "export", `const zu = [...document.querySelectorAll("#reiter [role=tab]")].filter(t => t.scrollWidth > t.clientWidth + 1);
    if (document.querySelectorAll("#reiter [role=tab]").length !== 3) throw new Error("Reiter der Auswertung fehlen");
    if (zu.length) throw new Error("Reiter abgeschnitten: " + zu.map(t => t.textContent).join(", "));`],
  // Kalender und Daten-Formate aus: die Karten Kalender und Alle Tage fehlen ganz (M5), Monat und Übersicht bleiben
  // UX-Prüfung 05.12.2026, Punkt 14: Knöpfe „Aktueller Monat“ und „Aktuelles Jahr“ (44 px), Verweis „im Reiter Monatsnachweis“ statt Menüweg
  ["export/klar", "export", `const k = [...document.querySelectorAll("#inhalt .heute-knopf")].map(b => b.textContent.trim());
    if (k.join("|") !== "Aktueller Monat|Aktuelles Jahr") throw new Error("Knöpfe nennen den Zeitraum nicht: " + k.join("|"));
    if (!document.querySelector("#inhalt").innerText.includes("im Reiter Monatsnachweis")) throw new Error("Verweis nennt nicht den Reiter");
    // Fund F6 (12.12.2026): Monats- und Jahresauswahl enden an derselben Kante, wenn beide Knöpfe neben ihrer Auswahl stehen
    const zeilen = [...document.querySelectorAll(".export-wahl .feld-heute")].map(f => [f.querySelector("select").getBoundingClientRect(), f.querySelector(".heute-knopf").getBoundingClientRect()]);
    const nebeneinander = zeilen.every(([s, b]) => b.top < s.bottom && b.bottom > s.top);
    if (zeilen.length === 2 && nebeneinander && Math.abs(zeilen[0][0].right - zeilen[1][0].right) > 0.5)
      throw new Error("Auswahl nicht bündig: rechte Kanten " + zeilen.map(([s]) => s.right).join(" / ") + ", Knöpfe " + zeilen.map(([, b]) => b.width).join(" / "));
    // D25 (12.12.2026): Datei-Knöpfe des Kalenders nennen das Format wie die anderen Karten
    const kal = [...document.querySelectorAll("#ex-kal-t ~ .knoepfe .btn:not(.prim)")].map(b => b.textContent.trim());
    if (!kal.length || kal.some(t => !t.startsWith("ICS "))) throw new Error("Kalender-Knöpfe ohne Format: " + kal.join("|"));`],
  // Debugging 16.12.2026: Jahr ohne Abwesenheit (nur Arbeitstage der Demo): Satz statt leerer Tabelle, keine Knöpfe in der Karte Kalender
  ["export/kalender-leer", "export", `{ const echt = api; api = (m, p, b) => p === "/export.json" ? echt(m, p, b).then(r => ({...r, tage: r.tage.filter(t => !t.art)})) : echt(m, p, b); }
    seitenCacheLeeren(); await zeigen(); await __ruhig();
    const karte = document.querySelector("#ex-kal-t")?.closest("section, .card");
    if (!karte?.innerText.includes("Keine Abwesenheiten in ")) throw new Error("Leerzustand des Kalenders fehlt");
    if (karte.querySelector(".btn, table")) throw new Error("Leerer Kalender mit Knopf oder Tabelle");
    karte.scrollIntoView({block: "start"});`],
  ["export/module-aus", "export", `${MODULE_AUS(["ex_kalender", "ex_daten"])}
    if (document.querySelector("#ex-kal-t, #ex-alle-t")) throw new Error("Karte ohne erlaubten Link sichtbar");
    if (!document.querySelector("#ex-monat-t")) throw new Error("Karte Monat fehlt");`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("export")];
