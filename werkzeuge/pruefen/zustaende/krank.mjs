// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite krank für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {PLAN_UEBER_FUSS, SONDER_ZUSTAND} from "./gemeinsam.mjs";

// Seite Krank mit vorgetäuschter Antwort von GET /krank/<Jahr> (nur angezeigt, nichts gespeichert); mehr ersetzt Felder der leeren Antwort.
const KRANK_ALS = mehr => `const echt = api; api = (m, p, b) => m === "GET" && String(p).startsWith("/krank/") ? Promise.resolve({jahr, kranktage: 0, krank_start: 0, attest: 0, im_dienst: 0,
  attest_fehlt: 0, ohne_attest: 0, liste: [], phasen: [], ...${JSON.stringify(mehr)}}) : echt(m, p, b); await zeigen();`;
// Phase nur an Wochenende (Status „frei“, R2): ohne den Eintrag in STATUS bräche die Seite
const PHASE_FREI = {von: "2026-11-14", bis: "2026-11-15", von_text: "14.11.2026", bis_text: "15.11.2026", tage: 0, im_dienst: 0, status: "frei", attest: "", notiz: "",
  tage_liste: [{wt: "Sa", datum: "14.11.", zaehlt: false, dienst: false}, {wt: "So", datum: "15.11.", zaehlt: false, dienst: false}]};
// Zwei Kranktage vor „Erfassung gültig ab“ (R6): grau, mit Hinweis, Kranktage = Startwert (eigene Kennzahl „aus Startwerten“)
const VOR_BEGINN = ["05.01.2026", "06.01.2026"].map((d, i) => ({datum: d, iso: `2026-01-0${5 + i}`, wt: ["Mo", "Di"][i], art: "Krank", zaehlt: false, vor_beginn: true,
  notiz: "", attest: "", hinweis: "vor Beginn der Erfassung"}));

// UX-Prüfung 05.12.2026, Punkt 1: Knopf „Krank eintragen“ öffnet das Kalender-Blatt aus „Urlaub planen“; vorgestern bis heute getippt (blättert zurück,
// falls vorgestern im Vormonat liegt), Vorschau mit Arbeitstagen und das Feld Attest-Datum
const KRANK_WAEHLEN = `document.querySelector("#inhalt .kr-neu").click(); await __ruhig();
  const __h = planHeute(), __v = new Date(Date.parse(__h) - 2 * 864e5).toISOString().slice(0, 10);
  for (const __t of [__v, __h]) {
    while (!document.querySelector(\`#blatt [data-tag="\${__t}"]\`)) { document.querySelector(__t < __h.slice(0, 7) + "-01" ? "#pl-zurueck" : "#pl-vor").click(); await __ruhig(); }
    document.querySelector(\`#blatt [data-tag="\${__t}"]\`).click(); await __ruhig();
  }`;

// Plan 09.12.2026 U6: Phase mit „Attest fehlt“ und eine „ohne Attest“, je mit Knopf „Attest-Datum eintragen“; die Warnkarte führt zur ersten fehlenden
const PHASE = (von, bis, status) => ({von, bis, von_text: `${von.slice(8)}.${von.slice(5, 7)}.${von.slice(0, 4)}`, bis_text: `${bis.slice(8)}.${bis.slice(5, 7)}.${bis.slice(0, 4)}`,
  tage: 3, im_dienst: 0, status, attest: "", notiz: "", tage_liste: [{wt: "Mo", datum: `${von.slice(8)}.${von.slice(5, 7)}.`, zaehlt: true, dienst: false}]});
const ATTEST_PHASEN = {kranktage: 7, attest_fehlt: 1, ohne_attest: 6, phasen: [PHASE("2026-03-02", "2026-03-03", "ohne"), PHASE("2026-05-04", "2026-05-07", "fehlt")]};
// Nacharbeit Runde 3: Phase beginnt mit „Krank im Dienst“ (Mo), Di–Fr krank. Speichern im Blatt geht an den Di; GET /monat und PUT /tag sind
// vorgetäuscht (nichts wird geschrieben), PUT merkt die Tage in __attestPut.
const PHASE_KID = {...PHASE("2026-03-02", "2026-03-06", "fehlt"), tage: 4, im_dienst: 1,
  tage_liste: ["Mo", "Di", "Mi", "Do", "Fr"].map((wt, i) => ({wt, datum: `0${2 + i}.03.`, zaehlt: i > 0, dienst: i === 0}))};
const KID_TAGE = [2, 3, 4, 5, 6].map(i => ({datum: `2026-03-0${i}`, ho: "", dst: i === 2 ? "04:00" : "", art: i === 2 ? "krank_dienst" : "krank", notiz: "", konto: 0, freigabe: false, attest: ""}));
const KID_SPEICHERN = `window.__attestPut = []; const __vor = api; api = (m, p, b) => m === "GET" && p === "/monat/2026/3" ? Promise.resolve({tage: ${JSON.stringify(KID_TAGE)}})
  : m === "PUT" && p === "/tag" ? (window.__attestPut.push(b.datum), Promise.resolve({ok: true})) : __vor(m, p, b);`;


// N11 (Auftrag 12.12.2026): Kennzahlen als Zeilen und Phasen aller Art: ohne Attest mit „Krank im Dienst“ am ersten Tag und langer Notiz,
// mit Attest über die Monatsgrenze, Attest fehlt, nur „Krank im Dienst“; dazu die Warnkarte
const TAG = (wt, datum, zaehlt = true, dienst = false) => ({wt, datum, zaehlt, dienst});
const WOCHE = (tag, monat) => ["Mo", "Di", "Mi", "Do", "Fr"].map((wt, i) => TAG(wt, `${String(tag + i).padStart(2, "0")}.${monat}.`));
const GEMISCHT = {kranktage: 16, attest: 10, ohne_attest: 6, im_dienst: 2, attest_fehlt: 1, phasen: [
  {...PHASE("2026-11-30", "2026-12-02", "ohne"), tage: 2, im_dienst: 1, notiz: "Erkältung, Arzttermin am Mittwoch",
    tage_liste: [TAG("Mo", "30.11.", false, true), TAG("Di", "01.12."), TAG("Mi", "02.12.")]},
  {...PHASE("2026-09-28", "2026-10-09", "attest"), tage: 10, attest: "29.09.2026", tage_liste: [...WOCHE(28, "09").slice(0, 3), TAG("Do", "01.10."), TAG("Fr", "02.10."), ...WOCHE(5, "10")]},
  {...PHASE("2026-05-04", "2026-05-07", "fehlt"), tage: 4, tage_liste: WOCHE(4, "05").slice(0, 4)},
  {...PHASE("2026-04-13", "2026-04-13", "dienst"), tage: 0, im_dienst: 1, tage_liste: [TAG("Mo", "13.04.", false, true)]}]};

export const DEMO = [
  ["krank/attest-nachtragen", "krank", `${KRANK_ALS(ATTEST_PHASEN)}
    const knoepfe = document.querySelectorAll("#inhalt [data-klick=attestBlatt]");
    if (knoepfe.length !== 2) throw new Error("Knopf „Attest-Datum eintragen“ nicht an beiden Phasen: " + knoepfe.length);
    if (document.querySelector("#inhalt a.phase button")) throw new Error("Knopf im Link der Phase");
    document.querySelector("#inhalt .warnungen [data-klick=krankPhaseZeigen]").click(); await __ruhig();
    if (document.activeElement?.id !== "kr-attest-2026-05-04") throw new Error("Warnkarte führt nicht zur ersten Phase ohne Attest");`],
  ["krank/attest-blatt", "krank", `${KRANK_ALS(ATTEST_PHASEN)} document.querySelector("#inhalt [data-klick=attestBlatt]").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #at-datum[type=date]")) throw new Error("Blatt mit dem Datum des Attests fehlt");
    document.querySelector("#blatt #at-ok").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #at-fehler .fehler")) throw new Error("Ohne Datum keine Meldung im Blatt");`],
  ["krank/attest-kid-erster-tag", "krank", `${KRANK_ALS({kranktage: 4, attest_fehlt: 1, ohne_attest: 4, im_dienst: 1, phasen: [PHASE_KID]})} ${KID_SPEICHERN}
    document.querySelector("#inhalt [data-klick=attestBlatt]").click(); await __ruhig();
    const __d = document.querySelector("#blatt #at-datum"); __d.value = "2026-03-09"; __d.dispatchEvent(new Event("input", {bubbles: true}));
    document.querySelector("#blatt #at-ok").click(); await __ruhig();
    if (document.querySelector("#blatt.auf #at-fehler .fehler")) throw new Error("Attest bei „Krank im Dienst“ am ersten Tag abgelehnt");
    if (JSON.stringify(window.__attestPut) !== '["2026-03-03"]') throw new Error("Attest nicht am ersten Kranktag: " + JSON.stringify(window.__attestPut));`],
  ["krank/eintragen-blatt", "krank", `${KRANK_WAEHLEN} for (let i = 0; i < 50 && !document.querySelector("#pl-vorschau[data-fertig]"); i++) await new Promise(z => setTimeout(z, 100));
    if (document.querySelector("#blatt h3")?.textContent !== "Krank eintragen") throw new Error("Blatt heißt nicht „Krank eintragen“");
    if (!document.querySelector("#blatt #pl-attest")) throw new Error("Feld Attest-Datum fehlt");
    if (document.querySelector("#blatt #pl-art")) throw new Error("Art-Wahl der Urlaubsplanung im Krank-Blatt"); ${PLAN_UEBER_FUSS}
    if (!document.querySelector("#pl-vorschau").innerText.includes("Arbeitstag")) throw new Error("Vorschau ohne Arbeitstage");`],
  ["krank/phasen-gemischt", "krank", `${KRANK_ALS(GEMISCHT)}
    if (document.querySelector("#inhalt .raster")) throw new Error("Kennzahlen noch als Raster statt als Zeilen");
    if (document.querySelectorAll("#inhalt .phase-tage .dienst").length !== 2) throw new Error("Tage „Krank im Dienst“ nicht als eigene Markierung");
    if ([...document.querySelectorAll("#inhalt .phase-tage span")].some(e => getComputedStyle(e).textDecorationLine.includes("line-through"))) throw new Error("Tag durchgestrichen");
    if (document.querySelectorAll("#inhalt .phase-mit-attest [data-klick=attestBlatt]").length !== 2) throw new Error("Knopf „Attest-Datum eintragen“ nicht in der Kachel");
    // Fund K1 (13.12.2026): Textknopf ohne Rahmen und Grund in der Handlungsfarbe, Tippfläche 44 px
    for (const b of document.querySelectorAll("#inhalt .phase-mit-attest [data-klick=attestBlatt]")) { const st = getComputedStyle(b);
      if (parseFloat(st.borderTopWidth) > 0 || st.backgroundColor !== "rgba(0, 0, 0, 0)") throw new Error("Knopf „Attest-Datum eintragen“ mit Rahmen oder Fläche");
      if (b.getBoundingClientRect().height < 44) throw new Error("Knopf „Attest-Datum eintragen“ unter 44 px"); }
    for (const e of document.querySelectorAll("#inhalt .phase-tage > span")) { const [wt, d] = e.textContent.split(" "), [t, m] = d.split(".");
      if (["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"][new Date(2026, m - 1, +t).getDay()] !== wt) throw new Error("Wochentag passt nicht zum Datum 2026: " + e.textContent); }`],
  ["krank/leer", "krank", `${KRANK_ALS({})}
    if (!document.querySelector("#inhalt .phasen .leer")) throw new Error("Leerzustand der Phasen fehlt");`],
  ["krank/phase-frei", "krank", `${KRANK_ALS({phasen: [PHASE_FREI]})}
    if (!document.querySelector("#inhalt").innerText.includes("zählt nicht (kein Arbeitstag)")) throw new Error("Status frei fehlt");`],
  ["krank/vor-beginn", "krank", `${KRANK_ALS({kranktage: 4, krank_start: 4, liste: VOR_BEGINN})}
    if (!document.querySelector("#inhalt .card.vor-beginn")) throw new Error("Einträge vor Beginn fehlen");
    if (!document.querySelector("#inhalt").innerText.includes("aus Startwerten")) throw new Error("Kennzahl „aus Startwerten“ fehlt");`],
  // Entscheidung des Entwicklers 16.12.2026: ein Jahr ganz vor dem Erfassungsbeginn zeigt nur den Satz (krank/vor-beginn sind Einträge vor „ab“ im Jahr des Beginns)
  ["krank/vor-erfassung", "krank", `jahr = heute.getFullYear() - 5; await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .leer")?.innerText.startsWith("Vor dem Erfassungsbeginn (")) throw new Error("Satz vor dem Erfassungsbeginn fehlt");
    if (document.querySelector("#inhalt .phasen, #inhalt .kr-neu")) throw new Error("Zahlen vor dem Erfassungsbeginn");`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("krank")];
