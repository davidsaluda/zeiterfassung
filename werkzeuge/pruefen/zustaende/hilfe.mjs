// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite hilfe für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {SONDER_ZUSTAND} from "./gemeinsam.mjs";

// Öffnet den Abschnitt mit dem Schlüssel s und seine Gruppe (die Lizenzen stehen in keiner; Fehler, wenn er fehlt).
const OFFEN = s => `const d = document.querySelector('details[data-abschnitt="${s}"]'); if (!d) throw new Error("Abschnitt ${s} fehlt");
    const gr = d.parentElement.closest("details.hilfe-gruppe"); if (gr) gr.open = true; d.open = true; await __ruhig();`;

// Wartet bis zu BIS_MS, bis bedingung gilt (die Dateien kommen über fetch, __ruhig wartet nicht immer darauf), sonst Fehler fehler.
const BIS_MS = 5000, BIS_TAKT_MS = 100;
const BIS = (bedingung, fehler) => `for (let w = 0; w < ${BIS_MS} && !(${bedingung}); w += ${BIS_TAKT_MS}) await new Promise(r => setTimeout(r, ${BIS_TAKT_MS}));
    if (!(${bedingung})) throw new Error("${fehler}"); await __ruhig();`;
// Abschnitt Lizenzen offen und die Liste geladen (Fehler, wenn sie fehlt oder ein Dateiname als Knopf erscheint)
const LIZENZ_LISTE = `${OFFEN("lizenzen")} ${BIS('document.querySelector("#lizenz-liste .lizenz-teil")', "Liste der Bausteine nicht geladen")}
    if ([...document.querySelectorAll("#lizenz-liste button")].some(k => k.textContent.endsWith(".txt"))) throw new Error("Knopf mit Dateinamen");
    document.querySelector('details[data-abschnitt="lizenzen"]').scrollIntoView({block: "start"});`;
// Dazu ein langer Lizenztext (Python) im Blatt, gerollt: Titel und „Schließen“ bleiben ganz sichtbar oben im Blatt.
// Nicht der erste Knopf: Der gehört seit 01.12.2026 der App selbst; Python bleibt der Prüffall, damit das Bild nicht an der eigenen Lizenz hängt.
const LIZENZ_TEXT = `${LIZENZ_LISTE}
    document.querySelector('#lizenz-liste button[data-klick="lizenzText"][data-arg*="Python-LICENSE.txt"]').click();
    ${BIS('document.querySelector("#blatt.auf .lizenz-text")?.textContent.length > 1000', "Lizenztext nicht geladen")}
    const inh = document.querySelector("#blatt-inh"); inh.scrollTop = 600; await __ruhig();
    const zu = document.querySelector("#blatt .lizenz-oben h3").getBoundingClientRect();
    if (zu.top < inh.getBoundingClientRect().top) throw new Error("Titel beim Rollen angeschnitten");
    // Nacharbeit 30.11.: Der klebende Kopf ist eine eigene Ebene; liegt das Blatt auf Pixelbruchteilen (92vh), rastert Chrome seinen Rand je Lauf 1 px verschieden
    if (inh.getBoundingClientRect().top % 1) throw new Error("Blatt nicht auf ganzen Pixeln");
    // Release 01.12.: auch „Schließen“ und der Rand des Kopfs müssen auf ganzen Pixeln liegen (ein Titel mit Bruchteil-Höhe verschob sie je Lauf um 1 px; hilfe.css rundet ihn)
    const kopf = document.querySelector("#blatt .lizenz-oben").getBoundingClientRect(), knopf = document.querySelector("#blatt .lizenz-oben button").getBoundingClientRect();
    if (knopf.top % 1 || kopf.bottom % 1) throw new Error("Kopf nicht auf ganzen Pixeln: Knopf " + knopf.top + ", Kopf unten " + kopf.bottom);`;

// Hilferunde 23.11.2026: Suche (Treffer aufgeklappt, leere Gruppen weg, Escape leert) und der Weg über das „?“ neben dem Seitentitel
const SICHTBAR = () => `[...document.querySelectorAll("#hilfe-liste details.faq")].filter(d => !d.hidden)`;
const SUCHE = `__f("#hilfe-suche", "urlaub"); await __ruhig();
    const da = ${SICHTBAR()};
    if (!da.length || !da.every(d => d.open)) throw new Error("Treffer fehlen oder sind zu");
    if (![...document.querySelectorAll("#hilfe-liste details.hilfe-gruppe:not([hidden])")].every(g => g.open)) throw new Error("Gruppe mit Treffer zu");
    if (!document.querySelector("#hilfe-liste .hilfe-gruppe[hidden]")) throw new Error("Gruppe ohne Treffer nicht ausgeblendet");
    const feld = document.querySelector("#hilfe-suche"); feld.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); await __ruhig();
    if (feld.value || ${SICHTBAR()}.length !== document.querySelectorAll("#hilfe-liste details.faq").length) throw new Error("Escape leert die Suche nicht");
    if (document.querySelector("#hilfe-liste details[open]")) throw new Error("Nach dem Leeren noch etwas offen");
    __f("#hilfe-suche", "urlaub"); await __ruhig(); feld.focus();`;

// Debugging 29.11. hilfesuche: Trefferliste unter dem Suchfeld (je Treffer ein Tiefenlink, mindestens 44 px), Umlaute, Sprung über einen Treffer
const TREFFER = `[...document.querySelectorAll("#hilfe-treffer li")].filter(li => li.offsetParent)`;
const TREFFER_LISTE = `__f("#hilfe-suche", "urlaub"); await __ruhig();
    const li = ${TREFFER};
    if (!li.length || li.length !== ${SICHTBAR()}.length) throw new Error("Trefferliste passt nicht zu den Treffern");
    if (li.some(e => e.querySelector("a").getBoundingClientRect().height < 44)) throw new Error("Treffer unter 44 px");
    if (!/^[0-9]+ Treffer$/.test(document.querySelector(".hilfe-suche > p.sr").textContent)) throw new Error("Zahl der Treffer fehlt");`;
const UMLAUT = `__f("#hilfe-suche", "ubersicht"); await __ruhig();
    if (!${TREFFER}.some(li => li.textContent.includes("Übersicht"))) throw new Error("„ubersicht“ findet „Übersicht“ nicht");`;
// Schon auf #/hilfe/pause: Suche „pause“, Klick auf denselben Treffer springt trotzdem (kein hashchange), Suche leer, Fokus auf dem Titel
const GLEICHE_ADRESSE = `location.hash = "#/hilfe/pause"; await __ruhig(); __f("#hilfe-suche", "pause"); await __ruhig();
    const a = document.querySelector('#hilfe-treffer li[data-treffer="pause"] a'); if (!a?.offsetParent) throw new Error("Treffer Pause fehlt");
    a.click(); await __ruhig();
    const d = document.querySelector('details[data-abschnitt="pause"]');
    if (document.querySelector("#hilfe-suche").value || !d.open || document.activeElement !== d.querySelector("summary")) throw new Error("Sprung über den Treffer ging nicht");`;
const FRAGEN = `${OFFEN("faq_quote")} const g = document.querySelector('details[data-gruppe="haeufige_fragen"]');
    if (g.querySelectorAll("details.faq").length !== +g.querySelector(".hilfe-anzahl").textContent.replace(/[^0-9]/g, "")) throw new Error("Zahl der Häufigen Fragen falsch"); g.scrollIntoView({block: "start"});`;

export const DEMO = [
  // Debugging 29.11. hilfesuche
  ["hilfe/suche-treffer", "hilfe", TREFFER_LISTE],
  ["hilfe/suche-umlaut", "hilfe", UMLAUT],
  ["hilfe/treffer-gleiche-adresse", "hilfe", GLEICHE_ADRESSE, {fokus: true}],
  ["hilfe/haeufige-fragen", "hilfe", FRAGEN],
  // Ab Werk (Wunsch des Entwicklers 23.11.2026): nur die Liste der Gruppen, alles zu, je Gruppe eine Zeile von mindestens 44 px
  ["hilfe/alle-zu", "hilfe", `const gr = [...document.querySelectorAll("#hilfe-liste details.hilfe-gruppe")];
    if (gr.length < 2 || document.querySelector("#hilfe-liste details[open]")) throw new Error("Gruppen fehlen oder etwas ist offen");
    if (gr.some(g => g.querySelector("summary").getBoundingClientRect().height < 44)) throw new Error("Zeile einer Gruppe unter 44 px");`],
  // Suchfeld: „urlaub“ zeigt nur die Treffer aufgeklappt, Gruppen ohne Treffer fehlen; Escape leert, danach wieder getippt
  ["hilfe/suche", "hilfe", SUCHE, {fokus: true}],
  // Suche ohne Treffer: Statuszeile „Nichts gefunden“, kein Abschnitt und keine Trefferliste sichtbar
  ["hilfe/suche-leer", "hilfe", `__f("#hilfe-suche", "xyzq"); await __ruhig();
    if (${SICHTBAR()}.length) throw new Error("Abschnitt trotz keinem Treffer sichtbar");
    if (!document.querySelector("#hilfe-leer").textContent.includes("Nichts gefunden")) throw new Error("Meldung „Nichts gefunden“ fehlt");
    if (document.querySelector("#hilfe-treffer").offsetParent) throw new Error("Trefferliste trotz keinem Treffer sichtbar");`],
  // Über das „?“ der Woche gekommen: Abschnitt „Wie buche ich meine Zeit?“ offen und im Blick, Fokus auf seinem Titel, oben „Zurück zu Woche“
  ["hilfe/aus-seite", "hilfe", `location.hash = "#/woche"; await __ruhig(); hilfeZuSeite(); await __ruhig();
    if (location.hash !== "#/hilfe/buchen") throw new Error("Adresse " + location.hash);
    const d = document.querySelector('details[data-abschnitt="buchen"]');
    if (!d?.open || !d.parentElement.closest("details.hilfe-gruppe")?.open || document.activeElement !== d.querySelector("summary")) throw new Error("Abschnitt oder Gruppe nicht offen oder ohne Fokus");
    if (!document.querySelector('#inhalt button[data-klick="hilfeZurueck"]')?.textContent.includes("Zurück zu Woche")) throw new Error("Knopf „Zurück zu Woche“ fehlt");`, {fokus: true}],
  // Abschnitt „Kind krank“ mit Gesetzesstand in der normalen Fassung
  ["hilfe/kind-krank", "hilfe", `${OFFEN("sondertage")}
    if (!document.querySelector('details[data-abschnitt="sondertage"]').innerText.includes("keine Rechtsauskunft")) throw new Error("Hinweis Rechtsauskunft fehlt");`],
  // „Wie fange ich an?“ → „Rundgang starten“: der Rundgang öffnet sich über der Hilfe auf Seite 1 (Start nach „Später“)
  // „Seite 1 von 5“ steht mit geschützten Leerzeichen (Wertpaar, festText): darum \s statt Leerzeichen
  ["hilfe/rundgang", "hilfe", `${OFFEN("anfang")} const k = document.querySelector('details[data-abschnitt="anfang"] button[data-klick="rundgangStart"]');
    if (!k) throw new Error("Knopf Rundgang starten fehlt"); k.click(); await __ruhig();
    if (!/Seite\\s1\\svon/.test(document.querySelector("#blatt.auf")?.textContent)) throw new Error("Rundgang nicht geöffnet");`, {fokus: true}],
  // Gruppe „Erste Schritte“ mit „Wie fange ich an?“ offen: Knopf „Rundgang starten“ sichtbar, kein Rundgang (Bild im Wiki, Prüfung 23.11.2026)
  ["hilfe/erste-schritte-knopf", "hilfe", `${OFFEN("anfang")} const k = document.querySelector('details[data-abschnitt="anfang"] button[data-klick="rundgangStart"]');
    if (!k?.offsetParent) throw new Error("Knopf Rundgang starten fehlt"); if (document.querySelector("#blatt.auf")) throw new Error("Blatt offen");
    document.querySelector("#hg-erste_schritte").scrollIntoView({block: "start"});`],
  // „Über diese App“ → „Fremde Bausteine und Lizenzen“: Liste je Fassung beim Aufklappen geladen (lange Namen, Knöpfe „Lizenztext“ bei 375 px)
  ["hilfe/lizenzen", "hilfe", LIZENZ_LISTE],
  // Lizenztext eines Bausteins im Blatt (lange Zeilen, Schließen)
  ["hilfe/lizenztext", "hilfe", LIZENZ_TEXT],
  // Auftrag 29.11. aufraeumen (P20): Hinweis „Neu in dieser Version“ nach einem Update, ohne Rundgang: Link auf die Neuigkeiten im Wiki, Fokus auf der Überschrift
  ["hilfe/was-ist-neu", "hilfe", `neuHinweis(); await __ruhig();
    const inh = document.querySelector("#blatt.auf #blatt-inh");
    if (!inh?.querySelector('a[href$="/wiki/Neuigkeiten"][target=_blank]')) throw new Error("Hinweis ohne Link auf die Neuigkeiten im Wiki");
    if (/Seite \\d+ von/.test(inh.innerText)) throw new Error("Hinweis ist wieder ein Rundgang");
    if (document.activeElement !== inh.querySelector("h3")) throw new Error("Fokus nicht auf der Überschrift");`, {fokus: true}],
  // Debugging 29.11. androidabh: Abschnitt „Widget am Startbildschirm (Android)“ nur in der Android-Fassung, aufgeklappt
  ["hilfe/widget-android", "hilfe", `PLATTFORM = "android"; await zeigen(); await __ruhig(); ${OFFEN("widget")}
    document.querySelector('details[data-abschnitt="widget"]').scrollIntoView({block: "start"});`],
  // Debugging 29.11. wiederherstellen: Anleitung „Wiederherstellen Schritt für Schritt“ offen (nummerierte Liste, Absatz zum Üben)
  ["hilfe/wiederherstellen", "hilfe", `${OFFEN("wiederherstellen")}
    if (d.querySelectorAll("ol > li").length < 5) throw new Error("Schritte fehlen"); d.scrollIntoView({block: "start"});`],
  // Hilfe-Lücken 12.12. (N3): „Was zeigt die Karte „Zu tun“?“ offen, Einträge als Liste (Nachtsicherung, Gerätedatei, Kappung …)
  ["hilfe/zutun-liste", "hilfe", `${OFFEN("zutun")}
    if (d.querySelectorAll("ul > li").length < 5) throw new Error("Einträge nicht als Liste"); d.scrollIntoView({block: "start"});`],
  // Fix-Release 17.12.: „Wozu dient die Notiz?“ offen (wo schreiben, wo sie steht, als Listen)
  ["hilfe/notiz", "hilfe", `${OFFEN("notiz")}
    if (d.querySelectorAll("ul > li").length < 8) throw new Error("Orte der Notiz nicht als Liste"); d.scrollIntoView({block: "start"});`],
  // Durchgang 6 Web, Nacharbeit: Modul Hilfe aus, die Fußzeile beginnt nicht mit einem Strich vor „Tastenkürzel“
  ["hilfe/fusszeile-ohne-hilfe", "hilfe", `document.body.dataset.ohne = "hilfe"; await __ruhig();
    const k = document.querySelector(".fuss-kuerzel .fuss-strich"); if (k && k.offsetParent) throw new Error("Strich vor Tastenkürzel trotz abgeschaltetem Modul Hilfe sichtbar");
    if (/^\\s*·/.test(document.querySelector("footer.fuss").innerText)) throw new Error("Fußzeile beginnt mit einem Strich");`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("hilfe")];
