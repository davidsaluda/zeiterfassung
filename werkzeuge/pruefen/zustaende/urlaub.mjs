// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite urlaub für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {ALTER_TAG, ALTER_TAG_ANLEGEN} from "./tag.mjs";
import {PLAN_UEBER_FUSS, PLAN_ZEITRAUM, SONDER_LAUF, SONDER_ZUSTAND, URLAUB_ALS, URLAUB_START} from "./gemeinsam.mjs";

// Konten Angesparter Urlaub (drei Herkunftsjahre bis zum Jahr der Planung, je 15 Tage) im Wegwerf-Dienst (Modul ab Werk an); sonst fehlt das Feld „Davon Angesparter Urlaub“
const ANGESPART_KONTEN = `${PLAN_ZEITRAUM} const __pj = +__plan.von.slice(0, 4);
  if (await __api("PUT", "/urlaub", {jahr: __pj, konten: [__pj - 2, __pj - 1, __pj].map(herkunft => ({herkunft, tage: 15}))}) !== 200) throw new Error("Konten lassen sich nicht anlegen");`;
// Öffnet das Planen-Blatt, blättert zum Monat des Zeitraums (__plan aus URLAUB_START) und tippt seinen ersten und letzten Tag
const PLAN_WAEHLEN = `document.querySelector("#inhalt .pl-neu").click(); await __ruhig();
  while (!document.querySelector(\`#blatt [data-tag="\${__plan.von}"]\`)) { document.querySelector("#pl-vor").click(); await __ruhig(); }
  document.querySelector(\`#blatt [data-tag="\${__plan.von}"]\`).click(); await __ruhig();
  while (!document.querySelector(\`#blatt [data-tag="\${__plan.bis}"]\`)) { document.querySelector("#pl-vor").click(); await __ruhig(); }
  document.querySelector(\`#blatt [data-tag="\${__plan.bis}"]\`).click(); await __ruhig();`;

// Debugging 29.11. ezurlaub, echte Daten (designfix, Entscheidung des Entwicklers): Regel „Urlaub bei Elternzeit kürzen“ an und je ein voller Monat
// Elternzeit (März) im laufenden Jahr (Urlaub-Karte) und im Folgejahr (Brückentage ab 1.11.). Nur außerhalb der Demo: dort lassen sich Regeln nicht ändern.
const ELTERNZEIT_KUERZEN = `const __j = new Date().getFullYear();
  if (await __api("PUT", "/konfig", {modus: "rueckwirkend", werte: {elternzeit_kuerzen: true}}) !== 200) throw new Error("Regel Kürzen lässt sich nicht setzen");
  for (const j of [__j, __j + 1]) if (await __api("POST", "/abschnitt", {von: j + "-03-01", bis: j + "-03-31", art: "elternzeit", wochenstunden: 0, arbeitstage: ""}) !== 200) throw new Error("Elternzeit lässt sich nicht anlegen");`;
// Debugging 29.11. brueckenez: echte Elternzeit (0 Std.) im ganzen Mai des laufenden und des Folgejahres (Wegwerf-Daten wie bei ELTERNZEIT_KUERZEN)
const ELTERNZEIT_MAI = `const __j = new Date().getFullYear();
  for (const j of [__j, __j + 1]) if (await __api("POST", "/abschnitt", {von: j + "-05-01", bis: j + "-05-31", art: "elternzeit", wochenstunden: 0, arbeitstage: ""}) !== 200) throw new Error("Elternzeit lässt sich nicht anlegen");`;
// Debugging 29.11. brueckenez: Brückentage schlagen keinen Tag in der Elternzeit (Mai) vor; am Rand dürfen sie liegen, ihr freier Block endet an der Grenze.
// Die Vorschläge holt der Zustand selbst für das gezeigte Jahr; die Seite hält sie nicht fest (Debugging 05.12.2026).
const BRUECKEN_OHNE_ELTERNZEIT = `const listen = [[jahr, (await api("GET", "/urlaub/" + jahr)).brueckentage]]; if (!listen.some(([, l]) => l.length)) throw new Error("Brückentage: keine Vorschläge");
  for (const [j, l] of listen) { const b = l.find(v => v.von <= j + "-05-31" && v.bis >= j + "-05-01"); if (b) throw new Error("Brückentag in der Elternzeit: " + b.text); }
  [...document.querySelectorAll("#inhalt .card h2")].find(h => h.textContent.startsWith("Brückentage"))?.closest(".card").scrollIntoView({block: "start"});`;
// Auftrag 05.12.2026: Karte „Brückentage <Jahr der Seite>“ (__karte), alle Brückentage-Karten (__karten) und __alleAuf() klappt „Alle Vorschläge“ auf
const BRUECKEN_KARTE = `const __karten = [...document.querySelectorAll("#inhalt .card h2")].filter(h => h.textContent.startsWith("Brückentage"));
  const __karte = __karten.find(h => h.textContent === "Brückentage " + jahr)?.closest(".card"); if (!__karte) throw new Error("Karte Brückentage " + jahr + " fehlt");
  const __alleAuf = async () => { const d = __karte.querySelector(".br-alle"); if (!d) throw new Error("Alle Vorschläge fehlt"); d.open = true; await __ruhig(); };`;
// Befund 06.12.2026: Die Karte zeigt nur künftige Vorschläge des gezeigten Jahres; mit der Prüf-Uhr im November bleiben im laufenden Jahr nur wenige,
// die sich um Weihnachten überschneiden. Das Folgejahr liegt ganz in der Zukunft, darum zeigen Top 3 und „Alle“ es, unabhängig vom Datum.
const BRUECKEN_FOLGEJAHR = `jahr = heute.getFullYear() + 1; await zeigen(); await __ruhig(); document.querySelectorAll("#inhalt details").forEach(x => x.open = false); scrollTo(0, 0);`;
export const LEER_ELTERNZEIT = [
  // Debugging 29.11. brueckenez: Karte Brückentage mit echter Elternzeit im Mai
  ["urlaub/brueckentage-elternzeit", "urlaub", `${URLAUB_START()} ${BRUECKEN_OHNE_ELTERNZEIT}`, {vorher: ELTERNZEIT_MAI}],
  // Zeile „gekürzt wegen Elternzeit“, Gesamt und Verfügbar sinken um die Kürzung, der Jahresanspruch unter „Erweitert“ bleibt der eingetragene
  ["urlaub/elternzeit-gekuerzt", "urlaub", `${URLAUB_START()} if (!document.querySelector("#inhalt").innerText.includes("gekürzt wegen Elternzeit")) throw new Error("Zeile gekürzt wegen Elternzeit fehlt");`, {vorher: ELTERNZEIT_KUERZEN}],
];

// Debugging 29.11. ezhinweis, echte Daten: Planen-Blatt im Monat des alten Tages; derselbe Rand, „!“ und Satz im Namen wie im Monatsraster, Legende mit dem Grund
const PLAN_ALTER_TAG = `${URLAUB_START()} ${ALTER_TAG} document.querySelector("#inhalt .pl-neu").click(); await __ruhig();
    for (let i = 0; i < 2 && !document.querySelector(\`#blatt [data-tag="\${altTag}"]\`); i++) { document.querySelector("#pl-vor").click(); await __ruhig(); }
    const k = document.querySelector(\`#blatt [data-tag="\${altTag}"]\`);
    if (!k?.classList.contains("kein-werktag") || k.querySelector("small")?.textContent !== ALTER_TAG_ZEICHEN) throw new Error("Alter Tag im Planen-Blatt ohne Rand oder Zeichen");
    if (!k.getAttribute("aria-label").includes(ALTER_TAG_HINWEIS)) throw new Error("Satz fehlt im Namen: " + k.getAttribute("aria-label"));
    if (!document.querySelector("#blatt .legende")?.innerText.includes("zählt nicht: kein Werktag")) throw new Error("Legende ohne Grund");`;
// Restliste 30.11.: alter Tag gewählt (erster Tag): Rand in --acc-t (Schriftfarbe des Knopfs), Rot hätte auf der Knopffarbe unter 3:1
const PLAN_ALTER_TAG_GEWAEHLT = `${PLAN_ALTER_TAG} k.click(); await __ruhig();
    const g = document.querySelector(\`#blatt [data-tag="\${altTag}"]\`);
    if (!g?.classList.contains("gewaehlt") || !g.classList.contains("kein-werktag")) throw new Error("Alter Tag nicht gewählt");
    if (!getComputedStyle(g).boxShadow.includes(getComputedStyle(g).color)) throw new Error("Rand nicht in der Schriftfarbe des Knopfs: " + getComputedStyle(g).boxShadow);`;
export const DEMO_EZHINWEIS = [
  ["urlaub/planen-alter-tag", "urlaub", `${PLAN_ALTER_TAG} ${PLAN_UEBER_FUSS}`, {vorher: ALTER_TAG_ANLEGEN}],
  ["urlaub/planen-alter-tag-gewaehlt", "urlaub", `${PLAN_ALTER_TAG_GEWAEHLT} ${PLAN_UEBER_FUSS}`, {vorher: ALTER_TAG_ANLEGEN}],
];
// Debugging 29.11. oberflaeche2: frischer Dienst ohne Konto Angesparter Urlaub, das Feld „Davon Angesparter Urlaub“ fehlt im Planen-Blatt
export const LEER_OHNE_ANGESPART = [
  ["urlaub/planen-ohne-angespart", "urlaub", `${URLAUB_START()} ${PLAN_WAEHLEN}
    if (!document.querySelector("#pl-vorschau")?.innerText.includes("Arbeitstage")) throw new Error("Vorschau ohne Arbeitstage");
    if (document.querySelector("#pl-angespart")) throw new Error("Feld Davon Angesparter Urlaub ohne Konto");`],
];
// Seite Urlaub (Erweitert) erst nach Regel, dann mit eigenem Anspruch 25; __regel(): Knopf „Wieder nach Regel“ oder null
const ANSPRUCH_VON_HAND = `${URLAUB_START({ansicht: "erweitert"})} const __regel = () => document.querySelector('#inhalt [data-klick="anspruchNachRegel"]');
    if (__regel()) throw new Error("„Wieder nach Regel“ ohne eigenen Wert");
    document.querySelector("#u-anspruch").value = "25"; document.querySelector('[data-klick="anspruchSpeichern"]').click(); await __ruhig();
    if (!__regel() || !document.querySelector("#inhalt").innerText.includes("von Hand")) throw new Error("Eigener Anspruch nicht erkennbar");
    if (document.documentElement.clientWidth < 768 && __regel().getBoundingClientRect().height < 44) throw new Error("„Wieder nach Regel“ unter 44 px");`;
export const DEMO_PLANUNG = [
  // Gate 24.11.2026: „Heute“ der Jahr-Leiste ist nur im laufenden Jahr hervorgehoben, in anderen Jahren schlicht
  ["urlaub/erweitert", "urlaub", `${URLAUB_START({ansicht: "erweitert"})} if (document.querySelector("#j-heute").classList.contains("anderes-jahr") !== (jahr !== heute.getFullYear())) throw new Error("Heute der Jahr-Leiste falsch hervorgehoben");`],
  // Zusatzurlaub (23.11.2026): „davon Zusatzurlaub“ in beiden Ansichten; die Demo ändert keine Regeln, daher der Stub (Anspruch 35, davon 5; der Verlauf zählt ihn wie der Kern mit)
  ["urlaub/zusatzurlaub", "urlaub", `${URLAUB_START()} const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b); return p.startsWith("/urlaub/") ? {...r, anspruch: r.erholung + 5, zusatzurlaub: 5, rest: r.rest + 5, verlauf: r.verlauf.map(v => ({...v, rest_nach: v.rest_nach + 5}))} : r; };
    await zeigen(); await __ruhig(); if (!document.querySelector("#inhalt").innerText.includes("davon Zusatzurlaub")) throw new Error("Zeile davon Zusatzurlaub fehlt (einfach)");
    urlaubAnsicht("erweitert"); await __ruhig(); if (!document.querySelector("#inhalt").innerText.includes("Zusatzurlaub")) throw new Error("Zeile Zusatzurlaub fehlt (erweitert)");
    if (+document.querySelector("#u-anspruch").value !== window.urlaubDaten.erholung) throw new Error("Jahresanspruch zeigt nicht den Erholungsurlaub");
    if (window.urlaubDaten.verlauf[0].rest_nach !== window.urlaubDaten.anspruch + window.urlaubDaten.uebertrag - window.urlaubDaten.verlauf[0].genommen - window.urlaubDaten.verlauf[0].start) throw new Error("Verlauf ohne Zusatzurlaub");`],
  // Seiten umgebaut (18.11.2026): Urlaubsplanung als Abschnitt der Urlaub-Seite (mit und ohne Modul), ohne Gleittage heißt sie „Urlaub“, Aussehen in den Einstellungen
  // UX-Prüfung 05.12.2026, Punkt 2: „Urlaub planen“ in der Karte Erholungsurlaub (vorher unten in „Geplant“), „Alle Vorschläge“ der Brückentage ab Werk eingeklappt
  ["urlaub/mit-planung", "urlaub", `${URLAUB_START()} if (!document.querySelector("#planung")) throw new Error("Abschnitt Urlaubsplanung fehlt");
    const k = document.querySelectorAll("#inhalt .pl-neu"); if (k.length !== 1 || !k[0].closest(".card")?.querySelector("h2")?.textContent.startsWith("Erholungsurlaub")) throw new Error("Urlaub planen nicht genau einmal in der Karte Erholungsurlaub");
    if (document.body.dataset.design === "handy" && k[0].offsetHeight < 44) throw new Error("Urlaub planen unter 44 px");
    // Seit 06.12.2026 fehlen Vorschläge mit geplantem Urlaub; der Demo-Urlaub liegt mit der Prüf-Uhr (November) oft über Weihnachten, dann bleibt im
    // laufenden Jahr kein „Alle“. Geprüft wird darum die frisch gebaute Karte des Folgejahres (ganz in der Zukunft); URLAUB_START klappt fürs Bild alles zu
    const __karte = brueckenKarte(jahr + 1, (await api("GET", "/urlaub/" + (jahr + 1))).brueckentage);
    if (!__karte.includes('<details class="auf br-alle"')) throw new Error("Alle Vorschläge nicht einklappbar");
    if (speicher.l("ho_bruecken_alle", "") !== "" || / br-alle"[^>]* open/.test(__karte)) throw new Error("Alle Vorschläge ab Werk nicht zu");
    if (!/<summary>Alle [0-9]+ Vorschläge</.test(__karte)) throw new Error("Zahl der Vorschläge fehlt");`],
  // Nacharbeit UX-Prüfung 05.12.2026: Links aus „Zu tun“ (#/urlaub/planung) landen beim Knopf „Urlaub planen“ (fokussiert, sichtbar), nicht bei „Geplant“
  ["urlaub/planung-link", "urlaub", `${URLAUB_START()} location.hash = "#/urlaub/planung"; await __ruhig();
    const k = document.activeElement; if (!k?.matches("#inhalt .pl-neu")) throw new Error("Urlaub planen nicht fokussiert: " + (k?.className || k?.tagName));
    const r = k.getBoundingClientRect(); if (r.top < 0 || r.bottom > innerHeight) throw new Error("Urlaub planen nicht im Bild");`],
  ["urlaub/ohne-planung", "urlaub", `${URLAUB_START({aus: ["planung"]})}
    if (document.querySelector("#planung")) throw new Error("Urlaubsplanung trotz abgeschaltetem Modul");`],
  ["urlaub/ohne-gleittage", "urlaub", `${URLAUB_START({aus: ["gleittage"]})}
    if (document.querySelector("#titel").textContent !== "Abwesenheit") throw new Error("Titel ohne Gleittage: " + document.querySelector("#titel").textContent);
    if (document.querySelector("#reiter [aria-selected=true]")?.textContent.trim() !== "Urlaub") throw new Error("Reiter heißt nicht Urlaub");`],
  // Planen-Blatt (M3): Dezember, erster und letzter Tag getippt, Vorschau „n Arbeitstage“
  ["urlaub/planen-blatt", "urlaub", `${URLAUB_START()} ${PLAN_WAEHLEN}
    if (!document.querySelector("#pl-vorschau").innerText.includes("Arbeitstage")) throw new Error("Vorschau ohne Arbeitstage");`],
  // Optimierung 16.12.2026 Punkt 14: Tipp auf den Titel öffnet die Monatswahl (12 Monate, Jahr ‹ ›, je mind. 44 px); der Zeitraum bleibt gewählt
  ["urlaub/planen-monatswahl", "urlaub", `${URLAUB_START()} ${PLAN_WAEHLEN}
    document.querySelector("#pl-titel").click(); await __ruhig();
    const m = [...document.querySelectorAll("#pl-monate [data-monat]")]; if (m.length !== 12) throw new Error("Monatswahl ohne 12 Monate: " + m.length);
    const k = m.find(x => x.offsetHeight < 44 || x.offsetWidth < 44); if (k) throw new Error("Monat unter 44 px: " + k.dataset.monat);
    if (document.querySelector("#pl-titel").getAttribute("aria-expanded") !== "true") throw new Error("Titel meldet nicht aria-expanded");
    if (document.activeElement?.getAttribute("aria-pressed") !== "true") throw new Error("Fokus nicht auf dem gezeigten Monat");
    if (!document.querySelector("#pl-wahl").innerText.includes("bis")) throw new Error("Auswahl nach dem Öffnen weg: " + document.querySelector("#pl-wahl").innerText);`],
  // dasselbe, dann ein Monat des Folgejahres: Wahl schließt, Titel nennt den Monat, Fokus auf dem Titel, Zeitraum bleibt
  ["urlaub/planen-monatswahl-gewaehlt", "urlaub", `${URLAUB_START()} ${PLAN_WAEHLEN}
    document.querySelector("#pl-titel").click(); await __ruhig();
    document.querySelector("#pl-jahr-vor").click(); await __ruhig(); document.querySelector('#pl-monate [data-monat$="-03"]').click(); await __ruhig();
    if (document.querySelector("#pl-monate")) throw new Error("Monatswahl bleibt offen");
    if (!/^März [0-9]{4}$/.test(document.querySelector("#pl-titel").textContent)) throw new Error("Titel nennt den Monat nicht: " + document.querySelector("#pl-titel").textContent);
    if (document.activeElement?.id !== "pl-titel") throw new Error("Fokus nicht auf dem Titel");
    if (!document.querySelector("#pl-wahl").innerText.includes("bis")) throw new Error("Auswahl nach dem Monatswechsel weg");`],
  // Debugging 29.11. pdfbericht: Vorschau nennt, wie viel Urlaub danach bleibt
  ["urlaub/planen-bleiben", "urlaub", `${URLAUB_START()} ${PLAN_WAEHLEN}
    const b = document.querySelector("#pl-vorschau .pl-bleiben"); if (!b || !b.innerText.startsWith("Danach bleiben")) throw new Error("Satz „Danach bleiben“ fehlt");`],
  // Debugging 29.11. urlaubsantrag: Erholungsurlaub mit „Davon Angesparter Urlaub“ 1 Tag, Vorschau je Konto getrennt.
  // Debugging 29.11. designfix: echte Konten im Wegwerf-Dienst statt Stub (Entscheidung des Entwicklers), die Demo legt keine an
  ["urlaub/planen-aufteilung", "urlaub", `${URLAUB_START()}
    ${PLAN_WAEHLEN}
    const f = document.querySelector("#pl-angespart"); if (!f) throw new Error("Feld Davon Angesparter Urlaub fehlt");
    f.value = 1; f.dispatchEvent(new Event("input", {bubbles: true})); await __ruhig();
    for (let i = 0; i < 50 && !document.querySelector("#pl-vorschau[data-fertig] .pl-herkunft"); i++) await new Promise(z => setTimeout(z, 100));
    const s = [...document.querySelectorAll("#pl-vorschau .pl-bleiben")].map(e => e.innerText);
    if (s.length !== 2 || !s[0].endsWith("Angesparter Urlaub.") || !s[1].endsWith("Erholungsurlaub.")) throw new Error("Sätze je Konto fehlen: " + s.join(" | "));
    if (!document.querySelector("#pl-vorschau .pl-herkunft")) throw new Error("Herkunft der Konten fehlt");
    // Debugging 29.11. designfix: beide Konten sinken genau um ihre gebuchten Tage (1 Angespart, der Rest Erholungsurlaub), nichts übersprungen
    const __v = document.querySelector("#pl-vorschau").innerText.split(String.fromCharCode(160)).join(" "), __n = +(/Im Zeitraum[^0-9]*([0-9]+) Arbeitstag/.exec(__v) || [])[1];
    if (/Übersprungen|schon so eingetragen/.test(__v)) throw new Error("Zeitraum nicht frei: " + __v);
    const komma0 = t => +t.replace(",", "."), __d = name => { const m = new RegExp(name + " [0-9]{4}[^0-9]*([0-9,]+) → ([0-9,]+)").exec(__v); return m ? komma0(m[1]) - komma0(m[2]) : NaN; };
    if (__d("Angesparter Urlaub") !== 1 || __d("Erholungsurlaub") !== __n - 1) throw new Error("Vorschau rechnet nicht vor - nach = gebuchte Tage: " + __v);
    // Debugging 29.11. designfix: das Blatt scrollt in sich, sonst liegt die Zeile Erholungsurlaub unter dem sichtbaren Rand
    [...document.querySelectorAll("#pl-vorschau .pl-bleiben")].at(-1).scrollIntoView({block: "end"});`, {vorher: ANGESPART_KONTEN}],
  // Brückentage (22.11.2026): ein Vorschlag öffnet das Planen-Blatt mit seinen Tagen (Demo-Uhr im November: Karten für das laufende und das Folgejahr)
  ["urlaub/brueckentage", "urlaub", `${URLAUB_START()}
    const b = document.querySelector("#inhalt .bruecke"); if (!b) throw new Error("Brückentage-Vorschlag fehlt");
    b.click(); await __ruhig(); if (!document.querySelector("#blatt .plan-raster .gewaehlt")) throw new Error("Vorschlag öffnet das Planen-Blatt nicht mit Tagen");`],
  // Auftrag 05.12.2026: nur die Karte des gezeigten Jahres (Folgejahr), oben höchstens die 3 besten, darunter „Alle N Vorschläge“ zu.
  // Entscheidung des Entwicklers 13.12.2026: oben je Feiertag nur einer (kein Auffüllen mehr), jede Zeile nennt die geschenkten Tage
  ["urlaub/brueckentage-top3", "urlaub", `${URLAUB_START()} ${BRUECKEN_FOLGEJAHR} ${BRUECKEN_KARTE}
    if (__karten.length !== 1) throw new Error("Brückentage-Karten: " + __karten.map(h => h.textContent).join("|"));
    const __oben = [...__karte.querySelectorAll(":scope > .bruecke")];
    if (__oben.length < 1 || __oben.length > 3) throw new Error("Brückentage: oben " + __oben.length + " statt 1 bis 3");
    const __geschenkt = __oben.map(z => z.querySelector(".br-geschenkt")?.textContent || "");
    if (__geschenkt.some(t => !t.includes("geschenkt"))) throw new Error("Zeile ohne geschenkte Tage");
    if (new Set(__geschenkt).size !== __geschenkt.length) throw new Error("Feiertag oben doppelt: " + __geschenkt.join(" | "));
    if (!__oben.every(z => z.querySelector(".br-ertrag")?.textContent.includes("Tage am Stück"))) throw new Error("Zeile ohne „Tage am Stück“");
    if (__karte.querySelector(".br-alle")?.open !== false) throw new Error("Alle Vorschläge nicht eingeklappt");
    __karte.scrollIntoView({block: "start"});`],
  // Auftrag 05.12.2026 (vorher brueckentage-lang, 26.11.2026): „Alle Vorschläge“ aufgeklappt, viele Zeilen, darunter lange über mehrere Teilstücke
  ["urlaub/brueckentage-alle", "urlaub", `${URLAUB_START()} ${BRUECKEN_FOLGEJAHR} ${BRUECKEN_KARTE} await __alleAuf();
    const zeilen = [...__karte.querySelectorAll(".br-alle .bruecke .br-zeit")].map(z => z.textContent);
    if (zeilen.length <= 8) throw new Error("Brückentage: nur " + zeilen.length + " Vorschläge");
    if (!zeilen.some(t => / und .+–/.test(t))) throw new Error("Brückentage: kein Vorschlag mit mehreren Teilstücken");
    // Entscheidung des Entwicklers 06.12.2026: nach Monat gruppiert, je Monat eine Überschrift, Monate aufsteigend
    const monate = [...__karte.querySelectorAll(".br-alle > h3.br-monat")].map(h => MONATE.indexOf(h.textContent.split(" ")[0]));
    if (monate.length < 2 || monate.some((m, i) => m < 0 || (i && m <= monate[i - 1]))) throw new Error("Brückentage: Monate fehlen oder nicht aufsteigend: " + monate);
    __karte.querySelector(".br-alle summary").scrollIntoView({block: "start"});`],
  // Entscheidung des Entwicklers 06.12.2026 (vorher: ✓ „schon eingetragen“): nur der erste Urlaubstag des besten Vorschlags im Folgejahr geplant
  // (Wegwerf-Daten der Demo): jeder Vorschlag mit diesem Tag verschwindet, oben wie unter „Alle“, der Zähler „Alle N Vorschläge“ sinkt mit
  ["urlaub/brueckentage-eingetragen", "urlaub", `${URLAUB_START()} ${BRUECKEN_FOLGEJAHR}
    const __vorher = (await api("GET", "/urlaub/" + jahr)).brueckentage, __tag = [...__vorher].sort((x, y) => x.rang - y.rang)[0]?.urlaub[0];
    if (!__tag) throw new Error("Brückentage: kein Vorschlag");
    if (await __api("POST", "/planung", {art: "urlaub", von: __tag, bis: __tag}) !== 200) throw new Error("Urlaub lässt sich nicht planen: " + __tag);
    const __nachher = (await api("GET", "/urlaub/" + jahr)).brueckentage;
    if (__nachher.some(v => v.urlaub.includes(__tag))) throw new Error("Vorschlag mit geplantem Tag bleibt: " + __tag);
    await zeigen(); await __ruhig(); ${BRUECKEN_KARTE}
    if (__karte.querySelector(".br-alle summary")?.textContent !== "Alle " + __nachher.length + " Vorschläge") throw new Error("Zähler Alle Vorschläge falsch");
    if (/eingetragen/.test(__karte.innerText)) throw new Error("Status eingetragen steht noch da");
    __karte.scrollIntoView({block: "start"});`],
  // Entscheidung des Entwicklers 06.12.2026 (Beispiel am Gerät: Urlaub über Weihnachten geplant): sind im laufenden Jahr alle Vorschläge belegt,
  // zeigt die Karte den Leertext; geplant wird vom ersten bis zum letzten Urlaubstag aller Vorschläge (Wegwerf-Daten der Demo)
  ["urlaub/brueckentage-alle-geplant", "urlaub", `${URLAUB_START()} const __l = (await api("GET", "/urlaub/" + jahr)).brueckentage.flatMap(v => v.urlaub).sort();
    if (!__l.length) throw new Error("Brückentage: kein Vorschlag zum Planen");
    if (await __api("POST", "/planung", {art: "urlaub", von: __l[0], bis: __l.at(-1)}) !== 200) throw new Error("Urlaub lässt sich nicht planen: " + __l[0]);
    if ((await api("GET", "/urlaub/" + jahr)).brueckentage.length) throw new Error("Brückentage: Vorschläge trotz Plan");
    await zeigen(); await __ruhig(); ${BRUECKEN_KARTE}
    if (__karte.querySelector(".bruecke") || !__karte.innerText.includes("Keine Brückentage mehr in " + jahr)) throw new Error("Leertext der Brückentage fehlt");
    __karte.scrollIntoView({block: "start"});`],
  // Entscheidung des Entwicklers 06.12.2026: Tippen auf den besten Vorschlag (echter Klick) öffnet „Urlaub planen“ mit Erholungsurlaub und genau
  // seinen Urlaubstagen, „Eintragen“ bucht sie: Blatt zu, „Geplant“ zeigt den Zeitraum, der Vorschlag fehlt oben und unter „Alle“ (Zähler stimmt).
  // Rückgängig stellt ihn wieder her; danach noch einmal gebucht, damit das Bild den gebuchten Stand mit der Rückgängig-Leiste zeigt (Wegwerf-Daten der Demo)
  ["urlaub/bruecke-tippen-planen", "urlaub", `${URLAUB_START()} ${BRUECKEN_FOLGEJAHR} let __karte;
    const __finden = () => { __karte = [...document.querySelectorAll("#inhalt .card h2")].find(h => h.textContent === "Brückentage " + jahr)?.closest(".card"); if (!__karte) throw new Error("Karte Brückentage fehlt"); };
    const __liste = async () => (await api("GET", "/urlaub/" + jahr)).brueckentage;
    const __buchen = async () => {
      __finden(); const k = __karte.querySelector(":scope > button.bruecke"); if (!k) throw new Error("Vorschlag oben nicht antippbar");
      const [von, bis] = JSON.parse(k.dataset.arg), v = (await __liste()).find(x => x.urlaub[0] === von && x.urlaub.at(-1) === bis); if (!v) throw new Error("Vorschlag fehlt in der Antwort: " + von);
      const __urlaubTage = async () => (await api("GET", "/planung")).zeitraeume.filter(x => x.art === "urlaub").reduce((s, x) => s + x.tage, 0), vorher = await __urlaubTage();
      k.click(); await __ruhig();
      for (let i = 0; i < 40 && document.querySelector("#pl-vorschau")?.dataset.fertig !== "1"; i++) await __ruhig();
      if (document.querySelector("#pl-art .on")?.textContent !== "Erholungsurlaub") throw new Error("Blatt nicht mit Erholungsurlaub: " + document.querySelector("#pl-art .on")?.textContent);
      const n = +(/Im Zeitraum[^0-9]*([0-9]+) Arbeitstag/.exec(document.querySelector("#pl-vorschau").innerText.split(String.fromCharCode(160)).join(" ")) || [])[1];
      if (n !== v.tage) throw new Error("Blatt zählt " + n + " Tage, Vorschlag " + v.tage);
      const ok = document.querySelector("#pl-ok"); if (ok.disabled) throw new Error("Eintragen gesperrt");
      ok.click(); await __ruhig();
      if (document.querySelector("#blatt.auf")) throw new Error("Blatt nach Eintragen offen");
      // „Geplant“ fasst angrenzenden Urlaub zusammen (planung.zeitraeume): der Vorschlag liegt im Zeitraum, der genau um seine Tage wächst
      const z = (await api("GET", "/planung")).zeitraeume.find(x => x.art === "urlaub" && x.von <= von && x.bis >= bis);
      if (!z || await __urlaubTage() !== vorher + v.tage) throw new Error("Geplant: Zeitraum oder Tage falsch: " + JSON.stringify(z));
      const geplant = () => [...document.querySelectorAll("#inhalt .plan-zeile")].some(r => r.innerText.split(String.fromCharCode(160)).join(" ").includes("Erholungsurlaub · " + z.tage + " Tag"));
      for (let i = 0; i < 40 && !geplant(); i++) await __ruhig();     // „Geplant“ lädt nach dem Neuzeichnen eigens (seitePlanung)
      if (!geplant()) throw new Error("Karte Geplant ohne den Zeitraum: " + [...document.querySelectorAll("#inhalt .plan-zeile")].map(r => r.innerText).join(" | "));
      const rest = await __liste(); if (rest.some(x => x.urlaub.includes(von))) throw new Error("Vorschlag nach dem Buchen noch da");
      __finden(); if ([...__karte.querySelectorAll("button.bruecke")].some(b => JSON.parse(b.dataset.arg)[0] === von)) throw new Error("Vorschlag in der Karte noch da");
      const s = __karte.querySelector(".br-alle summary"); if (s && s.textContent !== "Alle " + rest.length + " Vorschläge") throw new Error("Zähler falsch: " + s.textContent);
      return von;
    };
    const __von = await __buchen();
    const r = document.querySelector("#rueck:not([hidden]) [data-klick=rueckgaengig]"); if (!r) throw new Error("Rückgängig fehlt");
    r.click(); await __ruhig();
    if (!(await __liste()).some(x => x.urlaub[0] === __von)) throw new Error("Rückgängig stellt den Vorschlag nicht wieder her");
    await __buchen(); document.querySelector("#planung").scrollIntoView({block: "start"});`],
  // Auftrag 05.12.2026: Rest des Erholungsurlaubs 0 (Anspruch und Übertrag 0, Wegwerf-Daten der Demo): jeder Vorschlag mit „mehr als dein Rest an Erholungsurlaub“, bleibt antippbar
  ["urlaub/brueckentage-resturlaub", "urlaub", `${URLAUB_START()}
    if (await __api("PUT", "/urlaub", {jahr, anspruch: 0, uebertrag: 0, eigene_frei: window.urlaubDaten.eigene_frei}) !== 200) throw new Error("Anspruch lässt sich nicht setzen");
    zeigen(); await __ruhig(); ${BRUECKEN_KARTE}
    const z = __karte.querySelector(":scope > .bruecke"); if (!z?.textContent.includes("mehr als dein Rest an Erholungsurlaub") || z.tagName !== "BUTTON") throw new Error("Hinweis Rest an Erholungsurlaub fehlt oder nicht antippbar");
    __karte.scrollIntoView({block: "start"});`],
  // Jahresanspruch nach Regel oder von Hand (26.12.2026, Wegwerf-Daten der Demo): „Wieder nach Regel“ steht nur beim eigenen Wert und lässt sich zurücknehmen
  ["urlaub/anspruch-von-hand", "urlaub", `rueckWarten = () => {}; ${ANSPRUCH_VON_HAND}
    document.querySelector("#u-anspruch").closest(".card").scrollIntoView({block: "center"});`],
  ["urlaub/anspruch-wieder-nach-regel", "urlaub", `rueckWarten = () => {}; ${ANSPRUCH_VON_HAND}
    __regel().click(); await __ruhig();
    if (__regel() || window.urlaubDaten.anspruch_hand || window.urlaubDaten.erholung !== window.urlaubDaten.anspruch_regel) throw new Error("Jahr folgt nicht der Regel");
    const zurueck = () => document.querySelector("#rueck:not([hidden]) [data-klick=rueckgaengig]"); if (!zurueck()) throw new Error("Rückgängig fehlt");
    zurueck().click(); await __ruhig(); if (!__regel() || window.urlaubDaten.erholung !== 25) throw new Error("Rückgängig stellt den eigenen Anspruch nicht wieder her");
    __regel().click(); await __ruhig(); document.querySelector("#u-anspruch").closest(".card").scrollIntoView({block: "center"});`],
  // Beide Module aus (seit 29.11.2026 auch das Freizeitkonto, seit 09.12.2026 die Dienstbefreiung, beide haben eine Karte unter Sondertage): nur der Reiter Urlaub
  // bleibt, darum keine Reiterleiste (aufbau.md 12)
  ["urlaub/krank-und-sondertage-aus", "urlaub", `${URLAUB_START({aus: ["krank", "sonderurlaub", "kind_krank", "dienstbefreiung", "freizeit"]})}
    if (document.querySelector("#reiter [role=tab]")) throw new Error("Reiterleiste trotz nur einem Reiter");`],
  // Nur Krank aus (Wiki-Bilder 11.12.2026): Die Reiterleiste bleibt, der Reiter Krank fehlt; so sieht man, dass ein Modul als Reiter wegfällt
  ["urlaub/krank-aus", "urlaub", `${URLAUB_START({aus: ["krank"]})}
    const r = [...document.querySelectorAll("#reiter [role=tab]")].map(t => t.textContent);
    if (r.length < 2 || r.some(t => t.includes("Krank"))) throw new Error("Reiterleiste ohne Krank erwartet: " + r.join("|"));`],
  // Eintragen zeigt die Rückgängig-Leiste (#rueck, Runde 2.4); die Antwort von POST /planung ist vorgetäuscht, nichts wird gespeichert
  ["urlaub/planung-eingetragen-rueckgaengig", "urlaub", `${URLAUB_START()} ${PLAN_WAEHLEN}
    const echt = api; api = (m, p, b) => m === "POST" && p === "/planung" ? Promise.resolve({ok: true, eingetragen: 3, uebersprungen: [], rueckgaengig: {id: "pruef", text: "3 Tage Urlaub eingetragen."}}) : echt(m, p, b);
    document.querySelector("#pl-ok").disabled = false; document.querySelector("#pl-ok").click(); await __ruhig();
    if (!document.querySelector("#rueck:not([hidden])")) throw new Error("Rückgängig-Leiste fehlt");`],
  // Resturlaub mit Frist (23.11.2026): erweitert im Jahr der Demo-Uhr (Frist 31.03. vorbei, Schalter „Resturlaub behalten“),
  // erweitert im Folgejahr, darum › (vor der Frist: Zeile „Resturlaub <Vorjahr> bis 31.03.“)
  ["urlaub/resturlaub-behalten", "urlaub", `${URLAUB_START({ansicht: "erweitert"})}
    if (!document.querySelector("#u-behalten")) throw new Error("Schalter Resturlaub behalten fehlt");
    if (!document.querySelector("#inhalt").innerText.includes("gilt bis 31.03.")) throw new Error("Hinweis zur Frist fehlt");
    const echt = api; let gesendet = null;      // Antwort vorgetäuscht, nichts wird gespeichert; geprüft wird nur, dass der Schalter sendet
    api = (m, p, b) => m === "PUT" && p === "/urlaub" ? (gesendet = b, Promise.resolve({ok: true})) : echt(m, p, b);
    document.querySelector("#u-behalten").click(); await __ruhig(); api = echt;
    if (!gesendet || gesendet.resturlaub_behalten !== true) throw new Error("Schalter sendet resturlaub_behalten nicht");`],
  // Auftrag 29.11. kalender: Brückentage je Karte nach Datum (von, bis), ausgewählt bleiben die besten
  // seit 06.12.2026 im Folgejahr (BRUECKEN_FOLGEJAHR): im laufenden Jahr stehen mit der Prüf-Uhr alle Vorschläge oben, das Wiki-Bild zeigte nur „Alle“
  ["urlaub/brueckentage-sortiert", "urlaub", `${URLAUB_START()} ${BRUECKEN_FOLGEJAHR}
    const listen = [[jahr, (await api("GET", "/urlaub/" + jahr)).brueckentage]]; if (!listen.length || !listen.some(([, l]) => l.length > 1)) throw new Error("Brückentage: zu wenige Vorschläge");
    for (const [j, l] of listen) { const k = l.map(b => b.von + b.bis); if (k.join() !== [...k].sort().join()) throw new Error("Brückentage " + j + " nicht nach Datum: " + l.map(b => b.von).join(", ")); }
    ${BRUECKEN_KARTE} await __alleAuf(); __karte.querySelector(".br-alle summary").scrollIntoView({block: "start"});`],   // seit 05.12.2026 steht „nach Datum“ unter „Alle Vorschläge“ (Wiki-Bild)
  // Auftrag 29.11. kalender: Planen-Blatt im Mai des Folgejahres (1.5. und Christi Himmelfahrt) mit gestrichelten Feiertagen, Namen im title und Legende
  ["urlaub/planung-feiertag", "urlaub", `${URLAUB_START()} document.querySelector("#inhalt .pl-neu").click(); await __ruhig();
    for (let i = 0; i < 12 && !document.querySelector('#blatt [data-tag$="-05-01"]'); i++) { document.querySelector("#pl-vor").click(); await __ruhig(); }
    const f = [...document.querySelectorAll("#blatt .plan-raster button.feiertag")];
    if (f.length < 2 || f.some(k => !k.title)) throw new Error("Feiertage im Planen-Blatt ohne Klasse oder Namen: " + f.map(k => k.dataset.tag).join(", "));
    if (!document.querySelector("#blatt .legende i.p.feiertag")) throw new Error("Legende ohne Feiertag");`],
  // Debugging 29.11. barriere: Tastatur im Blatt (WCAG 2.1.2, 2.4.3). „Planen“ per Tastatur geöffnet: Fokus im Blatt, Seite dahinter gesperrt (inert),
  // Esc schließt es, der Fokus kehrt zum Knopf zurück. Das Bild zeigt danach die Seite mit dem Knopf im Fokus.
  ["urlaub/blatt-esc", "urlaub", `${URLAUB_START()} const k = document.querySelector("#inhalt .pl-neu"); k.focus(); k.click(); await __ruhig();
    const inh = document.querySelector("#blatt.auf #blatt-inh"); if (!inh) throw new Error("Planen-Blatt öffnet nicht");
    if (!inh.contains(document.activeElement)) throw new Error("Fokus steht nicht im Blatt");
    if (!document.querySelector("#inhalt").closest("[inert]")) throw new Error("Seite hinter dem Blatt nicht gesperrt (inert)");
    document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("Esc schließt das Blatt nicht");
    if (document.activeElement !== k) throw new Error("Fokus kehrt nicht zum Knopf zurück: " + (document.activeElement?.id || document.activeElement?.tagName));`],
  // Barriere-Rundgang 06.12.2026: Ein Vorschlag öffnet das Planen-Blatt mit Tagen (Wache scharf), Esc fragt „Änderungen verwerfen?“ (frage-text-0).
  // Neuer Inhalt darüber wie im Rundgang (Vorschlag, dann „Zeitraum löschen“) beendet die Rückfrage: Fokus im Blatt, kein Verweis ins Leere.
  ["urlaub/bruecke-rueckfrage", "urlaub", `${URLAUB_START()} const b = document.querySelector("#inhalt button.bruecke"); if (!b) throw new Error("Brückentage-Vorschlag fehlt");
    b.focus(); b.click(); await __ruhig();
    document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); await __ruhig();
    if (!document.querySelector("#blatt.auf #frage-text-0")) throw new Error("Rückfrage Verwerfen fehlt");
    b.click(); await __ruhig();
    if (!document.querySelector("#blatt-inh").contains(document.activeElement)) throw new Error("Fokus steht nicht im Planen-Blatt: " + (document.activeElement?.id || document.activeElement?.tagName));
    planLoeschen(0); await __ruhig();
    const __leer = (document.querySelector("#blatt-inh").getAttribute("aria-describedby") || "").split(" ").filter(id => id && !document.getElementById(id));
    if (__leer.length) throw new Error("aria-describedby ohne Ziel: " + __leer.join(" "));`],
  ["urlaub/resturlaub-frist", "urlaub", `${URLAUB_START({ansicht: "erweitert"})} document.querySelector("#j-vor").click(); await __ruhig();
    if (!document.querySelector("#inhalt").innerText.includes("bis 31.03.")) throw new Error("Zeile Resturlaub bis 31.03. fehlt");`],
];
export const DEMO_AUFGEKLAPPT = [
  // Bilder fürs Wiki (23.11.2026), Antwort vorgetäuscht: zwei Konten angesparter Urlaub; Familientage eingeschaltet (ab Werk aus), 2 von 10 genommen
  ["urlaub/angespart-konten", "urlaub", `${URLAUB_START({ansicht: "erweitert"})} ${URLAUB_ALS({konten: [{herkunft: 2024, tage: 10, genommen: 3, rest: 7, nutzbar: true}, {herkunft: 2025, tage: 12, genommen: 0, rest: 12, nutzbar: true}]})}
    await __ruhig(); const k = [...document.querySelectorAll("#inhalt .card h2")].find(h => h.textContent.startsWith("Angesparter Urlaub"));
    if (!k || !k.closest(".card").innerText.includes("aus 2024")) throw new Error("Konten des angesparten Urlaubs fehlen"); k.closest(".card").scrollIntoView({block: "center"});`],
  ["urlaub/familientage-an", "urlaub", `${URLAUB_START({ansicht: "erweitert"})} ${URLAUB_ALS({familientage_aktiv: true, familientage: 2, familientage_max: 10, familientage_rest: 8})}
    await __ruhig(); const s = document.querySelector("[data-wechsel=familientageSchalten]");
    if (!s?.checked || !s.closest(".card").innerText.includes("2\u00a0von\u00a010")) throw new Error("Familientage nicht eingeschaltet"); s.closest(".card").scrollIntoView({block: "center"});`],
  ["urlaub/erweitert-aufgeklappt", "urlaub", `${URLAUB_START({ansicht: "erweitert"})} document.querySelectorAll("#inhalt details").forEach(x => x.open = true);`],
  // Debugging 29.11. eingaben2: Erholungsurlaub im Minus (erlaubt, z. B. Vorgriff) zeigt neben der roten Zahl einen Hinweis in Worten, in beiden Ansichten.
  // Antwort vorgetäuscht (2 Tage zu viel), weil die Demo nie mehr Urlaub einträgt als verfügbar.
  ...["einfach", "erweitert"].map(ansicht => [`urlaub/minus-${ansicht}`, "urlaub", `${URLAUB_START({ansicht})} ${URLAUB_ALS({rest: -2})}
    await __ruhig(); const h = document.querySelector("#inhalt .ur-minus");
    if (!h) throw new Error("Hinweis Urlaub im Minus fehlt");
    if (!/2\\sTage/.test(h.innerText)) throw new Error("Hinweis nennt nicht 2 Tage"); h.scrollIntoView({block: "center"}); await __ruhig();
    const r = h.getBoundingClientRect(), unten = document.elementFromPoint(r.left + r.width / 2, r.bottom - 2);
    if (!h.contains(unten)) throw new Error("Hinweis Urlaub im Minus unten verdeckt von " + (unten?.className || unten?.tagName));
    scrollTo(0, 1e9); await __ruhig(); const letzte = [...document.querySelectorAll("#inhalt > *")].filter(e => e.offsetHeight).pop()?.getBoundingClientRect().bottom;
    const fest = [...document.querySelectorAll("body *")].filter(e => getComputedStyle(e).position === "fixed" && e.offsetHeight && e.offsetHeight < innerHeight / 2 && e.getBoundingClientRect().bottom >= innerHeight - 1);
    const oben = Math.min(innerHeight, ...fest.map(e => e.getBoundingClientRect().top)); console.log("minus-abstand", JSON.stringify({letzte, oben, innerHeight}));
    if (letzte > oben + 1) throw new Error(\`Seitenende unter der festen Leiste: \${letzte} > \${oben}\`); h.scrollIntoView({block: "center"});`]),
  // Abnahme 16.12.2026: ein Jahr ganz vor dem Erfassungsbeginn (die Demo beginnt im Prüfjahr) zeigt auch erweitert nur den Satz: kein Rest, keine Konten, keine Planung
  ["urlaub/vor-beginn", "urlaub", `${URLAUB_START({ansicht: "erweitert"})} jahr = heute.getFullYear() - 5; await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .leer")?.innerText.startsWith("Vor dem Erfassungsbeginn (")) throw new Error("Satz vor dem Erfassungsbeginn fehlt");
    if (document.querySelector("#inhalt #planung, #inhalt .zeile, #inhalt table")) throw new Error("Rest, Konten oder Planung vor dem Erfassungsbeginn");`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("urlaub"),
  ["urlaub/planen-alter-tag/kombi", "urlaub", `await (async () => { ${PLAN_ALTER_TAG} })();
${SONDER_LAUF}`, {sonder: true, vorher: ALTER_TAG_ANLEGEN}],
  ["urlaub/planen-alter-tag-gewaehlt/kombi", "urlaub", `await (async () => { ${PLAN_ALTER_TAG_GEWAEHLT} })();
${SONDER_LAUF}`, {sonder: true, vorher: ALTER_TAG_ANLEGEN}]];
