// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite sondertage für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht. Die Seite und ihr Reiter entstehen mit Runde 2.2 (A1: SEITEN, BEREICHE).

import {URLAUB_ALS} from "./gemeinsam.mjs";

export const DEMO = [
  ["sondertage/zaehler", "sondertage", `${URLAUB_ALS({sonderurlaub: 2, kind_krank: 1, kind_krank_max: 10, kind_krank_rest: 9})}
    if (!document.querySelector("#inhalt").innerText.includes("noch 9\u00a0von\u00a010")) throw new Error("Zähler Kind krank fehlt");`],
  // Dienstbefreiung (09.12.2026): eigener Zähler ohne Limit, ganze Tage und stundenweise (Tage und Stunden)
  ["sondertage/dienstbefreiung", "sondertage", `${URLAUB_ALS({dienstbefreiung: 2, befreit_tage: 3, befreit_min: 270})}
    const k = document.querySelector("#so-befreit-t")?.closest(".card");
    if (!k || !k.innerText.includes("Ganze Tage") || !k.innerText.includes("04:30")) throw new Error("Karte Dienstbefreiung fehlt oder unvollständig");`],
  // Modul Dienstbefreiung aus (09.12.2026): Karte weg, die anderen Karten bleiben
  ["sondertage/dienstbefreiung-aus", "sondertage", `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), "dienstbefreiung"]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();
    if (document.querySelector("#so-befreit-t") || !document.querySelector("#so-kind-t")) throw new Error("Karte Dienstbefreiung trotz Modul aus oder Kind krank fehlt");`],
  ["sondertage/limit-erreicht", "sondertage", `${URLAUB_ALS({kind_krank: 10, kind_krank_max: 10, kind_krank_rest: 0})}
    if (!document.querySelector("#inhalt").innerText.includes("Das Limit für")) throw new Error("Hinweis Limit fehlt");`],
  // Wiki-Bilder (11.12.2026): Kind krank mit dem Limit ab Werk („gesetzlich versichert“, 2026: 15 Tage), passend zum Text und zur Karte der Einstellungen
  ["sondertage/zaehler-gesetzlich", "sondertage", `${URLAUB_ALS({sonderurlaub: 2, kind_krank: 1, kind_krank_max: 15, kind_krank_rest: 14})}
    if (!document.querySelector("#inhalt").innerText.includes("noch 14\u00a0von\u00a015")) throw new Error("Zähler Kind krank mit 15 Tagen fehlt");`],
  ["sondertage/limit-gesetzlich", "sondertage", `${URLAUB_ALS({kind_krank: 15, kind_krank_max: 15, kind_krank_rest: 0})}
    if (!document.querySelector("#inhalt").innerText.includes("Das Limit für")) throw new Error("Hinweis Limit fehlt");`],
  // Auftrag 29.11. freizeit: Karte „Freizeitkonto“ mit Stand heute, Startsaldo und den Listen seit Beginn (Demo) bzw. leer mit Hinweisen
  ["sondertage/freizeit", "sondertage", `document.querySelector("#so-frei-t").scrollIntoView({block: "start"}); await __ruhig();
    const k = document.querySelector("#inhalt .freizeitkonto");
    if (!k || !k.innerText.includes("Verfügbar (heute)") || !k.querySelector("a[href='#/einstellungen/person']")) throw new Error("Karte Freizeitkonto unvollständig");
    if (!k.querySelector("table[aria-label='Geleistet'] tbody tr")) throw new Error("Liste Geleistet ohne Tage");`],
  ["sondertage/freizeit-leer", "sondertage", `const echt = api; api = async (m, p, b) => m === "GET" && p === "/freizeit/verlauf"
      ? {an: true, verfuegbar: "+00:00", verfuegbar_min: 0, start: "+00:00", start_min: 0, geleistet: [], genommen: [], geleistet_min: 0, genommen_min: 0, geleistet_summe: "00:00", genommen_summe: "00:00"}
      : echt(m, p, b);
    seitenCacheLeeren(); await zeigen(); await __ruhig(); document.querySelector("#so-frei-t").scrollIntoView({block: "start"}); await __ruhig();
    const t = document.querySelector("#inhalt .freizeitkonto").innerText;
    if (!t.includes("Noch keine Arbeit an freien Tagen.") || !t.includes("Noch kein Freizeitausgleich genommen.")) throw new Error("Leerzustand Freizeitkonto fehlt");`],
  // Abnahme 16.12.2026: ein Jahr ganz vor dem Erfassungsbeginn (die Demo beginnt im Prüfjahr): der Satz statt der Zähler, das Freizeitkonto bleibt
  ["sondertage/vor-beginn", "sondertage", `jahr = heute.getFullYear() - 5; await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .leer")?.innerText.startsWith("Vor dem Erfassungsbeginn (")) throw new Error("Satz vor dem Erfassungsbeginn fehlt");
    if (document.querySelector("#inhalt .gitter.paar")) throw new Error("Zähler vor dem Erfassungsbeginn");`],
];
