// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite horest (HO-Spielraum) für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {SONDER_ZUSTAND} from "./gemeinsam.mjs";
import {AMPEL_GELB_UEBER, AMPEL_ROT_URLAUB} from "./monat.mjs";
// Blöcke und Prognosen von /horest passend zur vorgetäuschten Ampel (werte: Felder der Blöcke, buero: buero_reicht_nicht); vor AMPEL_* gesetzt, die
// darüber rot und „über“ setzen. Sonst stünden Demo-Werte (etwa „noch möglich“ neben roter Ampel) neben der Ampel, die es echt nicht gibt.
const SPIEL_PASSEND = (werte, buero) => `const __hEcht = api; api = async (m, p, b) => { const r = await __hEcht(m, p, b);
      if (m === "GET" && String(p).startsWith("/horest/")) { for (const k of ["monat_block", "jahr_block"]) Object.assign(r[k], ${JSON.stringify(werte)});
        for (const k of ["monat_prognose", "jahr_prognose"]) if (r[k]) r[k].buero_reicht_nicht = ${buero}; }
      return r; };`;
// Farbe von var(name) und Strichfarbe jedes Rings auf der Seite: wirft, wenn ein Ring anders gefärbt ist
const RINGE_IN = name => `const __ringF = document.createElement("i"); __ringF.style.color = "var(${name})"; document.querySelector("#inhalt").append(__ringF); const __ringSoll = getComputedStyle(__ringF).color; __ringF.remove();
    const __ringe = [...document.querySelectorAll("#inhalt .spiel .hero .ring .fort")];
    if (__ringe.length !== 2 || __ringe.some(f => getComputedStyle(f).stroke !== __ringSoll)) throw new Error("Ringe nicht in ${name}: " + __ringe.map(f => getComputedStyle(f).stroke).join(", "));`;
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
  // Auftrag 19.12.2026 (Bildschirmfotos: Ampel gelb, Spielraum rot): Ampel gelb, jetzt über der Grenze, mit Büro noch zu halten. Ringe und „Bei diesem
  // Tempo“ gelb wie die Ampel, nichts Rotes; Kasten „Noch möglich“ gelb (knapp)
  ["horest/ampel-gelb-jetzt-ueber", "horest", `${SPIEL_PASSEND({ueberschritten_min: 0}, false)}
    ${AMPEL_GELB_UEBER}
    const __rotS = [...document.querySelectorAll("#inhalt .spiel .zeile b.rot, #inhalt .spiel-kern.ueber")];
    if (__rotS.length) throw new Error("Rot im Spielraum neben gelber Ampel: " + __rotS.map(e => e.tagName + "." + e.className).join(", "));
    if (document.querySelectorAll("#inhalt .spiel .zeile b.gelb").length !== 2) throw new Error("„Bei diesem Tempo“ nicht gelb");
    ${RINGE_IN("--gelb")}`],
  // Vorgabe des Entwicklers 19.12.2026: wegen Urlaub nicht mehr zu halten: Ampel rot, Ringe, „Bei diesem Tempo“ und Kasten „Über der Grenze“ rot, nichts Gelbes
  ["horest/ampel-rot-urlaub", "horest", `${SPIEL_PASSEND({ueberschritten_min: 480, ueberschritten: "08:00", ueber_tage: 1, ueber_tage_std: "00:00"}, true)}
    ${AMPEL_ROT_URLAUB}
    const __gelbS = [...document.querySelectorAll("#inhalt .spiel .zeile b.gelb, #inhalt .spiel-kern.knapp, #inhalt .spiel.ring-gelb")];
    if (__gelbS.length) throw new Error("Gelb im Spielraum neben roter Ampel: " + __gelbS.map(e => e.tagName + "." + e.className).join(", "));
    if (document.querySelectorAll("#inhalt .spiel-kern.ueber").length !== 2) throw new Error("Kasten nicht „Über der Grenze“");
    ${RINGE_IN("--rot")}`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("horest")];
