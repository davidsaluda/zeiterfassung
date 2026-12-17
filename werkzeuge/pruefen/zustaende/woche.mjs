// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite woche für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {FEST, GZ_GEMISCHT, GZ_KEINE_GRENZE, GZ_OHNE_GRENZEN, SONDER_ZUSTAND, STEMPEL_LAEUFT} from "./gemeinsam.mjs";
import {ALLE_LEER, ALTER_TAG, ALTER_TAG_ANLEGEN, ELTERNZEIT_UEBER_ALTTAG} from "./tag.mjs";

// Die Spalte daneben gibt es seit 25.11.2026 nur auf der Seite Tag (K2); ihre Zustände stehen in tag.mjs.
export const DEMO_DANEBEN = [
  // Tipp auf einen Tag (Wunsch vom 25.11.2026): die Seite Tag dieses Tages, nicht das Formular
  ["woche/tag-sprung", "woche", `const t = [...document.querySelectorAll("#inhalt .tag[data-d]")][2]; t.focus(); document.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true}));
    await new Promise(r => setTimeout(r, 300)); await __ruhig();
    await Promise.all(document.getAnimations().filter(a => a instanceof CSSTransition).map(a => a.finished.catch(() => {})));     // wie monat/tag-sprung: erst nach dem Übergang der Reiter messen
    if (location.hash !== "#/tag/" + t.dataset.d || document.body.dataset.seite !== "tag") throw new Error("Enter springt nicht zur Seite Tag: " + location.hash);
    if (document.querySelector("#blatt.auf #e-ho")) throw new Error("Blatt statt Seite Tag");`],
];
// Runde 2.4: Auffüllung bei „Krank im Dienst“ (Woche des festen Tags) und Gleitzeit-Verlauf unter der Karte der Woche
export const DEMO_WOCHE = [
  // Tag mit 3 Stunden Büro und „Krank im Dienst“: Zeile mit „aufgefüllt …“, Ist der Zeile mit Auffüllung
  ["woche/krank-im-dienst", "woche", `await __api("PUT", "/tag", {datum: "${FEST}", ho: "", dst: "03:00", art: "krank_dienst", notiz: ""});
    location.hash = zeitAdresse("woche", "${FEST}"); await __ruhig(); await zeigen(); await __ruhig();
    const z = document.querySelector('#inhalt .tag[data-d="${FEST}"]');
    if (!z || !z.innerText.includes("aufgefüllt")) throw new Error("Zeile ohne „aufgefüllt“");`],
  // UX-Prüfung 05.12.2026, Punkt 9: die 7 Tage stehen vor dem Gleitzeit-Verlauf (am Handy über dem Falz)
  ["woche/tage-vor-verlauf", "woche", `const t = document.querySelector("#inhalt .tag[data-d]"), v = document.querySelector("#inhalt .gz-verlauf");
    if (!t) throw new Error("Tage fehlen"); if (v && t.compareDocumentPosition(v) & Node.DOCUMENT_POSITION_PRECEDING) throw new Error("Tage stehen unter dem Gleitzeit-Verlauf");`],
  // Karte „Gleitzeit-Verlauf“: Bild mit Stunden- und KW-Achse (Wunsch 23.11.2026), seit 25.11.2026 die letzten 3 Wochen; Satz für den Screenreader, Tabelle; ins Bild gerollt
  ["woche/gleitzeit-verlauf", "woche", `const k = document.querySelector("#inhalt .gz-verlauf");
    if (!k || !k.closest(".card").querySelector(".sr") || !k.closest(".card").querySelector("details table")) throw new Error("Gleitzeit-Verlauf fehlt");
    if (!k.querySelector(".stunde") || !k.querySelector(".kw.grob text")) throw new Error("Achsen fehlen");
    k.scrollIntoView({block: "center"});`],
  // Konto nur im Minus (Wunsch 23.11.2026): Stundenachse −… bis 0, keine Grenze im Plus (Antwort nur im Browser geändert)
  ["woche/gleitzeit-verlauf-nur-minus", "woche", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      return m === "GET" && String(p).startsWith("/gleitzeit/verlauf") ? {...r, plus_min: 0, punkte: r.punkte.map(q => ({...q, saldo_min: -Math.abs(q.saldo_min) - 60}))} : r; };
    await zeigen(); await __ruhig(); const k = document.querySelector("#inhalt .gz-verlauf");
    if (!k) throw new Error("Gleitzeit-Verlauf fehlt");
    const t = [...k.querySelectorAll(".stunde")].map(e => e.textContent);
    // am Rechner ohne, am Handy mit gesch\u00fctztem Leerzeichen gezeichnet
    if (t.at(-1).replace(/\u00a0/g, " ") !== "0 h" ||!t[0].startsWith("−")) throw new Error("Stundenachse: " + t.join(", "));
    k.scrollIntoView({block: "center"});`],
  // Keine Grenzen eingetragen (Fund G4, 13.12.2026): keine Linie, kein Pfeil, kein Text einer Grenze, Stunden im Plus und Minus mit 0 h
  ["woche/gleitzeit-verlauf-ohne-grenzen", "woche", `${GZ_OHNE_GRENZEN(GZ_GEMISCHT)} const k = document.querySelector("#inhalt .gz-verlauf");
    ${GZ_KEINE_GRENZE("k")}
    const t = [...k.querySelectorAll(".stunde")].map(e => e.textContent.replace(/\u00a0/g, " ")); if (!t.includes("0 h") || !t[0].startsWith("−") || t.at(-1).startsWith("−")) throw new Error("Stundenachse: " + t.join(", "));
    k.scrollIntoView({block: "center"});`],
  // Hinweis 0 (23.11.2026): Grenze im Minus 0 = keine Linie im Minus, die Linie im Plus bleibt (Antwort nur im Browser geändert)
  ["woche/gleitzeit-verlauf-ohne-minus", "woche", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      return m === "GET" && String(p).startsWith("/gleitzeit/verlauf") ? {...r, minus_min: 0} : r; };
    await zeigen(); await __ruhig(); const k = document.querySelector("#inhalt .gz-verlauf");
    if (!k) throw new Error("Gleitzeit-Verlauf fehlt");
    const g = k.querySelectorAll(".grenze, .grenze-pfeil").length;   // D4: eine ferne Grenze steht als Pfeil am Rand statt als Linie
    if (g !== 1) throw new Error("Grenzen: " + g + " statt 1");
    k.scrollIntoView({block: "center"});`],
  // D4: beide Grenzen fern (Konto 0 bis 3 h, Grenzen +40 h und −10 h) stehen als Pfeil über bzw. unter der Fläche; der Punkt „heute“ (letzter Wert am
  // höchsten) liegt oben rechts und darf den Pfeiltext nicht decken (Antwort nur im Browser geändert)
  ["woche/gleitzeit-verlauf-pfeil", "woche", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      return m === "GET" && String(p).startsWith("/gleitzeit/verlauf") ? {...r, plus_min: 2400, minus_min: 600, punkte: r.punkte.map((q, i, a) => ({...q, saldo_min: Math.round(180 * i / Math.max(1, a.length - 1))}))} : r; };
    await zeigen(); await __ruhig(); const k = document.querySelector("#inhalt .gz-verlauf");
    if (!k) throw new Error("Gleitzeit-Verlauf fehlt");
    const pfeile = [...k.querySelectorAll(".grenze-pfeil")], h = k.querySelector("circle.heute").getBoundingClientRect();
    if (pfeile.length !== 2 || k.querySelector(".grenze")) throw new Error("Pfeile: " + pfeile.length);
    for (const p of pfeile) { const r = p.getBoundingClientRect();
      if (r.left < h.right && h.left < r.right && r.top < h.bottom && h.top < r.bottom) throw new Error("Pfeiltext deckt den Punkt heute: " + p.textContent); }
    k.scrollIntoView({block: "center"});`],
  // Kappung der Gleitzeit (23.11.2026): „gekappt am …“ unter dem Verlauf; die Karte Gleitzeit-Konto gibt es hier seit 26.11.2026 nicht mehr (Antwort nur im Browser ergänzt)
  ["woche/gleitzeit-gekappt", "woche", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b); const t = "gekappt am 30.09.: 07:30 Std. verfallen";
      return m === "GET" && String(p).startsWith("/gleitzeit/verlauf") ? {...r, kappungen: [{datum: r.bis, verfallen_min: 450, text: t}]} : r; };
    await zeigen(); await __ruhig();
    const k = document.querySelectorAll("#inhalt .kappung"); if (k.length !== 1 || !k[0].closest(".card").querySelector(".gz-verlauf")) throw new Error("Kappung nicht nur im Verlauf: " + k.length);
    k[0].closest(".card").scrollIntoView({block: "start"});`],
  // „Werte als Tabelle“ aufgeklappt: erste Spalte „TT.MM.JJJJ“ (seit 25.11.2026 je Tag; „KW nn · von–bis“ nur noch auf der Seite Jahr), Stand rechtsbündig, keine Zeile breiter als die Karte (Wunsch 23.11.2026)
  ["woche/gleitzeit-tabelle", "woche", `const d = document.querySelector("#inhalt .gz-tabelle")?.closest("details");
    if (!d) throw new Error("Tabelle fehlt"); d.open = true; await __ruhig();
    const t = d.querySelector("table"), z = t.querySelector("tbody td"), sichtbar = z.cloneNode(true);
    sichtbar.querySelectorAll(".sr").forEach(e => e.remove());                    // nur, was man sieht (.sr liest nur der Screenreader)
    if (!/^\\d\\d\\.\\d\\d\\.\\d{4}$/.test(sichtbar.textContent.trim())) throw new Error("Tag ohne Datum mit Jahr: " + sichtbar.textContent);   // seit 25.11.2026 je Tag (letzte 3 Wochen)
    if (getComputedStyle(z.nextElementSibling).textAlign !== "right") throw new Error("Stand nicht rechtsbündig");
    if (t.getBoundingClientRect().right > t.closest(".card").getBoundingClientRect().right + 1) throw new Error("Tabelle breiter als die Karte");
    t.scrollIntoView({block: "center"});`],
  // Wochenziel in der Karte „Diese Woche“: Balken mit Marke „Soll bis heute“, Text und aria-valuetext; der Satz zum Ziel steht seit 24.11.2026 als Tagesziel in der Kachel Heute.
  // Seit 26.11.2026 nur, was zur Woche gehört: keine Zeile „Soll bis heute“ und „Saldo bis …“, keine Karte „Heute“, keine Konten-Karten; die Karte steht allein in voller Breite
  ["woche/wochenziel", "woche", `const b = document.querySelector("#inhalt .wz[role=progressbar]");
    if (!b || !b.getAttribute("aria-valuetext") || !b.querySelector(".wz-marke") || b.closest(".card").querySelector(".wz-satz")) throw new Error("Wochenziel fehlt oder alter Satz da");
    const k = document.querySelector("#inhalt #woche-karte"), text = document.querySelector("#inhalt").innerText;
    if (!k || k !== b.closest(".card") || !k.innerText.includes("Saldo der ganzen Woche")) throw new Error("Karte „Diese Woche“ fehlt");
    if (/Soll bis heute|Saldo bis|Am Anfang der Woche|In dieser Woche/.test(text) || [...document.querySelectorAll("#inhalt h2")].some(h => /^(Heute,|Gleitzeit-Konto|Freizeitkonto)/.test(h.innerText)))
      throw new Error("Teile, die nicht zur Woche gehören, noch da");
    if (k.getBoundingClientRect().width < k.parentElement.getBoundingClientRect().width - 40) throw new Error("Karte „Diese Woche“ nicht in voller Breite");
    b.closest(".card").scrollIntoView({block: "start"});`],
  // Debugging 29.11. anzeige: nur die Marke wandert, der Balken bleibt beim echten Anteil (vorher 100 % bei 16:36 von 40:00)
  // Marke „Soll bis heute“ bei 0 % und 100 % ganz zu sehen (23.11.2026: bei 100 % war sie halb abgeschnitten); Antwort nur im Browser ergänzt, zuletzt 100 % im Bild
  ["woche/wochenziel-marke-rand", "woche", `const echt = api; let marke = 0;
    api = async (m, p, b) => { const r = await echt(m, p, b); return m === "GET" && String(p).startsWith("/woche/") && r.wochenziel ? {...r, heute_in_woche: true, wochenziel: {...r.wochenziel, soll_min: r.wochenziel.soll_min || 2400, marke}} : r; };
    for (marke of [0, 100]) {
      await zeigen(); await __ruhig();
      const z = document.querySelector("#inhalt .wz-marke"); if (!z) throw new Error("Marke fehlt bei " + marke + " %"); z.scrollIntoView({block: "center"});
      const balken = document.querySelector("#inhalt .wz[role=progressbar]"), [ist, soll] = (balken.getAttribute("aria-valuetext").match(/\\d+:\\d+/g) || []).map(minuten);
      if (+balken.getAttribute("aria-valuenow") !== Math.min(100, Math.floor(ist * 100 / soll))) throw new Error("Balken passt nicht zu Ist und Soll: " + balken.getAttribute("aria-valuetext"));
      const r = z.getBoundingClientRect(); if (r.width < 2 || r.height < 10) throw new Error(\`Marke bei \${marke} % zu klein: \${r.width} × \${r.height} px\`);
      for (let e = z.parentElement; e && e !== document.body; e = e.parentElement) {
        const s = getComputedStyle(e), k = e.getBoundingClientRect();
        if ((s.overflowX !== "visible" || s.overflowY !== "visible") && (r.left < k.left - 0.5 || r.right > k.right + 0.5 || r.top < k.top - 0.5 || r.bottom > k.bottom + 0.5))
          throw new Error(\`Marke bei \${marke} % abgeschnitten von \${e.className || e.tagName}\`);
      }
    }
    document.querySelector("#inhalt .wz").closest(".card").scrollIntoView({block: "start"});`],
  // Web-App ohne Server, noch nie gesichert: Band „Noch nie gesichert“ (darstellung.js sichernBand; außerhalb der Demo, auf der Übersicht sagt es „Zu tun“)
  ["woche/sichern-band", "woche", `PLATTFORM = "browser"; DEMO = {...DEMO, aktiv: false, leer: false}; speicher.s("ho_gesichert", ""); sicherungSyncMerken({sync_eingerichtet: false}); await zeigen(); await __ruhig();
    if (![...document.querySelectorAll(".demo-band")].some(b => b.innerText.includes("Noch nie gesichert") && b.querySelector('a[href="#/sicherung"]'))) throw new Error("Band „Noch nie gesichert“ fehlt");`],
  // Audit 2, Runde 2: seit 200 Tagen nicht gesichert, über der Rot-Grenze aus GET /konfig (ab Werk 180): Band rot wie „Zu tun“
  ["woche/sichern-band-rot", "woche", `PLATTFORM = "browser"; DEMO = {...DEMO, aktiv: false, leer: false}; speicher.s("ho_gesichert", new Date(Date.now() - 200 * 864e5).toISOString());
    sicherungSyncMerken({sync_eingerichtet: false}); await zeigen(); await __ruhig();
    if (!document.querySelector("#sichern-band.rot")?.innerText.includes("Seit 200 Tagen nicht gesichert")) throw new Error("rotes Band „Seit 200 Tagen“ fehlt");
    speicher.s("ho_gesichert", "");`],
  // Entscheidung des Entwicklers 29.11.2026: mit eingerichtetem Synchronisieren kein Band zur Sicherung (Stand mit sync_eingerichtet, wie GET /api/abgleich)
  ["woche/sichern-band-sync", "woche", `PLATTFORM = "browser"; DEMO = {...DEMO, aktiv: false, leer: false}; speicher.s("ho_gesichert", ""); sicherungSyncMerken({sync_eingerichtet: true}); await zeigen(); await __ruhig();
    if (document.querySelector("#sichern-band")) throw new Error("Band zur Sicherung trotz Synchronisieren");
    sicherungSyncMerken({sync_eingerichtet: false});`],
  // Hilferunde 23.11.2026, seit Plan 09.12.2026 (D12) im Menü: „Hilfe zu Woche“; hin zur Hilfe und mit „Zurück zu Woche“ wieder da, an derselben Stelle
  ["woche/hilfe-knopf", "woche", `const menueHilfe = () => { document.querySelector("#menue").click(); return document.querySelector("#menue-hilfe"); };
    scrollTo(0, 300); await __ruhig(); const y = scrollY; let k = menueHilfe(); await __ruhig();
    if (!k || k.textContent.trim() !== "Hilfe zu Woche›") throw new Error("Eintrag „Hilfe zu Woche“ fehlt im Menü: " + k?.textContent);
    k.click(); await __ruhig(); document.querySelector('#inhalt button[data-klick="hilfeZurueck"]').click(); await __ruhig();
    if (!location.hash.startsWith("#/woche") || Math.abs(scrollY - y) > 2) throw new Error("Rückweg: " + location.hash + " bei " + scrollY + " statt " + y);
    scrollTo(0, 0); await __ruhig(); k = menueHilfe(); await __ruhig(); k.focus();`, {fokus: true, nur: "handy"}],
  // D19 (Plan 09.12.2026): Wochenende ohne Eintrag als eine Zeile; Erklärung aufgeklappt (einklappbar, ab Werk zu)
  ["woche/wochenende-erklaerung", "woche", `${ALLE_LEER} location.hash = zeitAdresse("woche", "${FEST}"); await __ruhig(); await zeigen(); await __ruhig();
    if (document.querySelectorAll("#inhalt .tag.sammel").length !== 1) throw new Error("Wochenende nicht als eine Zeile");
    const e = document.querySelector("#inhalt .woche-erklaerung"); if (!e || e.open) throw new Error("Erklärung nicht einklappbar oder schon offen");
    e.querySelector("summary").click(); await __ruhig(); e.scrollIntoView({block: "center"});`],
  // Entscheidung des Entwicklers 16.12.2026: eine Woche ganz vor dem Erfassungsbeginn zeigt den Satz über den Tagen statt Karte und Verlauf
  ["woche/vor-beginn", "woche", `history.replaceState(history.state, "", zeitAdresse("woche", (heute.getFullYear() - 5) + "-03-04")); await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .leer")?.innerText.startsWith("Vor dem Erfassungsbeginn (")) throw new Error("Satz vor dem Erfassungsbeginn fehlt");
    if (!document.querySelector("#inhalt .tag[data-d]")) throw new Error("Tage zum Nachtragen fehlen");
    if (document.querySelector("#woche-karte, #inhalt .gz-verlauf")) throw new Error("Kennzahlen vor dem Erfassungsbeginn");`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("woche")];
// Auftrag 29.11. nachlauf3: Leere Woche wie ALLE_LEER, dazu die Karte der Woche ohne Ist (ALLE_LEER leert nur die Tage, die Summe der Woche kam
// sonst aus der Demo). Saldo = minus Soll bis heute, wie bei einer wirklich leeren Woche.
const WOCHE_LEER = `${ALLE_LEER} const echtW = api; api = async (m, p, b) => { const r = await echtW(m, p, b);
      if (m !== "GET" || !String(p).startsWith("/woche/")) return r;
      const soll = r.tage.filter(z => !z.zukunft).reduce((s, z) => s + (z.arbeit_min || 0), 0);
      return {...r, ist_soll_min: 0, saldo_woche_min: -soll, wochenziel: r.wochenziel && {...r.wochenziel, ist_min: 0, ist: zeitText(0), prozent: 0}}; };`;
// Debugging 29.11. anzeige: mit WOCHE_LEER passen Ist und Saldo der Karte zu den leeren Tagen (vorher Ist der Demo-Woche ohne Tage)
// Auftrag 29.11. tagleer (P7): Eine frühere Woche ohne Eintrag hat keine Leerkarte und keinen Satz „noch nichts eingetragen“; ihre Tage bleiben ohne Zeiten erkennbar leer
export const DEMO_TAGLEER = [
  ["woche/andere-woche-leer", "woche", `${WOCHE_LEER} history.replaceState(history.state, "", zeitAdresse("woche", zeitBlaetternDatum("woche", zeitHeuteIso(), -1))); await zeigen(); await __ruhig();
    if (document.querySelector("#inhalt .zeit-leer, #inhalt .leer-tag")) throw new Error("Leer-Hinweis in einer früheren Woche");
    // D19: freie Tage am Stück stehen als eine Sammelzeile (data-d bis data-bis), gezählt werden die Tage, nicht die Zeilen
    const tage = [...document.querySelectorAll("#inhalt .tag[data-d]")].reduce((n, e) => n + (e.dataset.bis ? Math.round((Date.parse(e.dataset.bis) - Date.parse(e.dataset.d)) / 864e5) + 1 : 1), 0);
    if (tage !== 7 || document.querySelector("#inhalt .tag[data-d] .chip")) throw new Error("Tage der Woche fehlen oder nicht leer");
    const ist = [...document.querySelectorAll("#woche-karte .zeile")].find(e => e.innerText.startsWith("Ist"));
    if (!ist || !ist.innerText.includes(zeitText(0))) throw new Error("Ist der Woche passt nicht zu den leeren Tagen: " + (ist && ist.innerText));`],
];
// Auftrag 29.11. nachlauf (N2): Kommen auf der Seite Woche zeichnet sie sofort neu (Leerkarte „Noch nichts eingetragen“ weg, ohne Neuladen)
// Auftrag 29.11. nachlauf3: mit WOCHE_LEER (statt nur ALLE_LEER) passt die Karte der Woche zu den leeren Zeilen; vorher zeigte sie „Ist“ der Demo-Woche
export const DEMO_NACHLAUF = [
  ["woche/kommen-zeichnet-neu", "woche", `${WOCHE_LEER} await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .zeit-leer")) throw new Error("Leerkarte fehlt vor Kommen");
    await kommenMit("ho"); await __ruhig();
    if (document.querySelector("#inhalt .zeit-leer")) throw new Error("Woche nach Kommen nicht neu gezeichnet");
    if (!document.querySelector("#stempel-banner")) throw new Error("Band der laufenden Uhr fehlt");
    if (document.querySelector("#inhalt .tag.heute .leer-tag")) throw new Error("Zeile von heute sagt noch „noch nichts eingetragen“");
    rueckSchliessen(false); await __ruhig();   // Rückgängig-Leiste läuft auf Zeit ab: ohne sie bleibt das Bild ruhig`],
];
// Auftrag 29.11. nachlauf3: Bei laufender Uhr steht unter der Zeile von heute „HO seit … · läuft“ wie auf Tag, kein „noch nichts eingetragen“,
// auch nach dem Neuzeichnen (Stand der Uhr frisch geladen); ein Tipp darauf öffnet die Stempeluhr.
// Runde 2: Uhr seit 08:00 (statt Kommen um 10:30, dann wären es 0 Minuten): die Karte „Diese Woche“ zählt die laufende Zeit in Ist mit wie Tag
export const DEMO_NACHLAUF3 = [
  ["woche/laeuft-heute", "woche", `${WOCHE_LEER} await zeigen(); await __ruhig(); ${STEMPEL_LAEUFT} await zeigen(); await __ruhig();
    const ist = [...document.querySelectorAll("#woche-karte .zeile")].find(e => e.innerText.startsWith("Ist"));
    if (!(laufendeMinuten() > 0) || !ist || !ist.innerText.includes(zeitText(laufendeMinuten()))) throw new Error("Ist der Woche ohne die laufende Uhr: " + (ist && ist.innerText));
    if (!document.querySelector("#woche-karte .wz + .zeile").innerText.startsWith(zeitText(laufendeMinuten()) + " von")) throw new Error("Balken der Woche ohne die laufende Uhr");
    const z = document.querySelector("#inhalt .tag.heute + #tag-laufend .laufend");
    if (!z || !z.innerText.includes("läuft") || !z.innerText.includes("HO seit")) throw new Error("Zeile „läuft“ unter heute fehlt");
    if (document.querySelector("#inhalt .tag.heute .leer-tag")) throw new Error("Zeile von heute sagt noch „noch nichts eingetragen“");
    z.click(); await __ruhig();
    if (!document.querySelector("#blatt.auf")) throw new Error("Tipp auf „läuft“ öffnet die Stempeluhr nicht");
    blattZu(); await __ruhig(); document.querySelector("#inhalt .tag.heute").scrollIntoView({block: "center"}); await __ruhig();`],
];

// Debugging 29.11. altertag: alter Urlaubstag am Freitag dieser Woche, danach frei geworden (echte Daten im Wegwerf-Dienst); die Zeile nennt „Zählt nicht: kein Werktag …“ ganz
export const DEMO_ALTERTAG = [
  ["woche/alter-tag-kein-werktag", "woche", `${ALTER_TAG} await zeigen(); await __ruhig();
    const z = document.querySelector(\`#inhalt .tag[data-d="\${altTag}"]\`), h = z?.querySelector(".info.kein-werktag");
    if (!h || h.innerText !== ALTER_TAG_HINWEIS) throw new Error("Hinweis in der Zeile des freien Tages fehlt");
    if (h.scrollWidth > h.clientWidth + 1) throw new Error("Hinweis abgeschnitten");
    if (document.querySelectorAll("#inhalt .info.kein-werktag").length !== 1) throw new Error("Hinweis an mehr als einem Tag");
    z.scrollIntoView({block: "center"});`, {vorher: ALTER_TAG_ANLEGEN}],
];

// Debugging 29.11. ezhinweis: alter Urlaubstag am Freitag dieser Woche, danach eine echte Elternzeit über die Woche (Wegwerf-Dienst, Leer-Phase:
// Regeln nur außerhalb der Demo änderbar); die Zeile nennt „Zählt nicht: Elternzeit …“ ganz, nur an diesem Tag
export const LEER_EZHINWEIS = [
  ["woche/elternzeit-urlaub", "woche", `${ALTER_TAG} history.replaceState(history.state, "", zeitAdresse("woche", altTag)); await zeigen(); await __ruhig();
    const z = document.querySelector(\`#inhalt .tag[data-d="\${altTag}"]\`), h = z?.querySelector(".info.kein-werktag");
    if (!h || h.innerText.replace(/ /g, " ") !== ohneStundenHinweis("Elternzeit (0 Std.)"))   // festText hält „0 Std.“ mit geschütztem Leerzeichen zusammen throw new Error("Hinweis in der Zeile des Tages in der Elternzeit fehlt: " + (h?.innerText || "keiner"));
    if (h.scrollWidth > h.clientWidth + 1) throw new Error("Hinweis abgeschnitten");
    if (document.querySelectorAll("#inhalt .info.kein-werktag").length !== 1) throw new Error("Hinweis an mehr als einem Tag");
    z.scrollIntoView({block: "center"});`, {vorher: ELTERNZEIT_UEBER_ALTTAG}],
];
