// Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite krank für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {SONDER_ZUSTAND} from "./gemeinsam.mjs";

// Seite Krank mit vorgetäuschter Antwort von GET /krank/<Jahr> (nur angezeigt, nichts gespeichert); mehr ersetzt Felder der leeren Antwort.
const KRANK_ALS = mehr => `const echt = api; api = (m, p, b) => m === "GET" && String(p).startsWith("/krank/") ? Promise.resolve({jahr, kranktage: 0, krank_start: 0, attest: 0, im_dienst: 0,
  attest_fehlt: 0, ohne_attest: 0, liste: [], phasen: [], ...${JSON.stringify(mehr)}}) : echt(m, p, b); await zeigen();`;
// Phase nur an Wochenende (Status „frei“, R2): ohne den Eintrag in STATUS bräche die Seite
const PHASE_FREI = {von: "2026-11-14", bis: "2026-11-15", von_text: "14.11.2026", bis_text: "15.11.2026", tage: 0, im_dienst: 0, status: "frei", attest: "", notiz: "",
  tage_liste: [{wt: "Sa", datum: "14.11.", zaehlt: false, dienst: false}, {wt: "So", datum: "15.11.", zaehlt: false, dienst: false}]};
// Zwei Kranktage vor „Erfassung gültig ab“ (R6): grau, mit Hinweis, Kranktage = Startwert (eigene Kennzahl „aus Startwerten“)
const VOR_BEGINN = ["05.01.2026", "06.01.2026"].map((d, i) => ({datum: d, iso: `2026-01-0${5 + i}`, wt: ["Mo", "Di"][i], art: "Krank", zaehlt: false, vor_beginn: true,
  notiz: "", attest: "", hinweis: "vor Beginn der Erfassung"}));

export const DEMO = [
  ["krank/phase-frei", "krank", `${KRANK_ALS({phasen: [PHASE_FREI]})}
    if (!document.querySelector("#inhalt").innerText.includes("zählt nicht (kein Arbeitstag)")) throw new Error("Status frei fehlt");`],
  ["krank/vor-beginn", "krank", `${KRANK_ALS({kranktage: 4, krank_start: 4, liste: VOR_BEGINN})}
    if (!document.querySelector("#inhalt .card.vor-beginn")) throw new Error("Einträge vor Beginn fehlen");
    if (!document.querySelector("#inhalt .raster").innerText.includes("aus Startwerten")) throw new Error("Kennzahl „aus Startwerten“ fehlt");`],
];
// Sonder-Kombinationen (Akzente, Glas aus, Bewegung, Druck): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("krank")];
