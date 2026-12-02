// Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite export für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {SONDER_ZUSTAND} from "./gemeinsam.mjs";

// Module nur im Browser abschalten (die Demo sperrt Regel-Änderungen) und neu zeichnen
const MODULE_AUS = aus => `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), ...${JSON.stringify(aus)}]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();`;

export const DEMO = [
  // Reiterleiste Auswertung (Monatsnachweis, Export, Steuer) in jeder Kombination ganz lesbar, auch bei 360 px (aufbau.md 12)
  ["export/reiter-breite", "export", `const zu = [...document.querySelectorAll("#reiter [role=tab]")].filter(t => t.scrollWidth > t.clientWidth + 1);
    if (document.querySelectorAll("#reiter [role=tab]").length !== 3) throw new Error("Reiter der Auswertung fehlen");
    if (zu.length) throw new Error("Reiter abgeschnitten: " + zu.map(t => t.textContent).join(", "));`],
  // Kalender und Daten-Formate aus: die Karten Kalender und Alle Tage fehlen ganz (M5), Monat und Übersicht bleiben
  ["export/module-aus", "export", `${MODULE_AUS(["ex_kalender", "ex_daten"])}
    if (document.querySelector("#ex-kal-t, #ex-alle-t")) throw new Error("Karte ohne erlaubten Link sichtbar");
    if (!document.querySelector("#ex-monat-t")) throw new Error("Karte Monat fehlt");`],
];
// Sonder-Kombinationen (Akzente, Glas aus, Bewegung, Druck): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("export")];
