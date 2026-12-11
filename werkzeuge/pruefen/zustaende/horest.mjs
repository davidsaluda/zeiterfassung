// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite horest (HO-Spielraum) für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {SONDER_ZUSTAND} from "./gemeinsam.mjs";
export const DEMO_PROGNOSE = [
  // Auftrag 26.11.2026: Monat- und Jahreskarte zeigen oben den Quote-Ring wie die Seite Monat, Titel daneben; Auftrag 29.11. ampel: die Jahreskarte heißt nur „Jahr …“
  ["horest/quote-ring", "horest", `const karten = [...document.querySelectorAll("#inhalt .spiel")];
    if (karten.length !== 2 || karten.some(k => !k.querySelector(":scope > .hero > .ring .m80"))) throw new Error("Spielraum-Karte ohne Quote-Ring");
    const titel = karten[1].querySelector(".hero h2").textContent.trim();
    if (!/(^|\\s)Jahr \\d{4}$/.test(titel)) throw new Error("Titel der Jahreskarte: " + titel);
    // Debugging 29.11. istzeit: neben dem Ring steht HO + Büro (Basis der Quote) als „Gearbeitet“, nicht als „Ist-Zeit“ (die meint auf Monat und Jahr mehr)
    if (karten.some(k => !k.querySelector(".hero").innerText.includes("Gearbeitet") || k.querySelector(".hero").innerText.includes("Ist-Zeit"))) throw new Error("Spielraum-Kopf nicht „Gearbeitet“");`],
  ["horest/erklaerung", "horest", `const k = document.querySelector("#inhalt .hilfe-knopf"); if (!k) return "entfaellt"; k.click();`],
  // Jahres-Prognose (Runde 0c): „Automatisch“ gewählt und Annahme von Hand (Kachel „2 Tage“); Zahlen mit Komma prüft dezimalpunkte() auf jeder Seite
  ["horest/prognose-automatisch", "horest", `document.querySelector(".auto-knopf").click(); await __ruhig(); const k = document.querySelector(".auto-knopf");
    if (!k.classList.contains("gew")) throw new Error("Knopf Automatisch nicht gewählt");
    if (!/^Automatisch \\(\\d+(,\\d+)?\\sTage?\\sBüro/.test(k.textContent)) throw new Error("Knopf Automatisch: " + k.textContent);`],
  ["horest/prognose-hand", "horest", `const kachel = () => [...document.querySelectorAll(".varianten button")].find(b => b.querySelector("small")?.textContent === "2\u00a0Tage");
    kachel().click(); await __ruhig();
    if (!kachel()?.classList.contains("gew")) throw new Error("Kachel 2 Tage nicht markiert");
    if (!document.querySelector("#inhalt").innerText.includes("Bei diesem Tempo")) throw new Error("„Bei diesem Tempo“ fehlt");`],
  // Ohne gearbeiteten Tag (ohne_daten, R7): „Bei diesem Tempo“ zeigt einen Strich statt einer erfundenen Quote; Antwort nur im Browser ergänzt
  ["horest/ohne-daten", "horest", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m === "GET" && String(p).startsWith("/horest/")) for (const k of ["monat_prognose", "jahr_prognose"]) if (r[k]) r[k] = {...r[k], ohne_daten: true};
      return r; };
    await zeigen(); await __ruhig();
    const z = [...document.querySelectorAll("#inhalt .spiel .zeile")].find(x => x.innerText.startsWith("Bei diesem Tempo"));
    if (!z || z.querySelector("b").textContent !== "–") throw new Error("Bei diesem Tempo ohne Strich");`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("horest")];
