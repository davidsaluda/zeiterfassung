// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite monat für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {FEST, GLAS_DAHINTER, QUOTE_LIVE, QUOTE_LIVE_TAKT, SONDER_LAUF, SONDER_ZUSTAND} from "./gemeinsam.mjs";
import {ALTER_TAG, ALTER_TAG_ANLEGEN, ELTERNZEIT_UEBER_ALTTAG} from "./tag.mjs";

// Tag öffnen (seit 26.11.2026 steht die Karte „Zeiten“ mit offener Tageserfassung immer unter der Karte „Art des Tages“)
const OFFEN = `await tagBearbeiten("${FEST}");`;
// „Mehr“ klappt das Auswahlfeld aller Arten auf
const MEHR = `${OFFEN} document.querySelector('[data-schnell="mehr"]').click();`;
// Blockliste im Bearbeiten-Formular (24.11.2026): je Block „+ Block“ antippen und Kommen, Gehen eintragen, nichts speichern (die Demo-Tage bleiben)
const BLOECKE = liste => `${OFFEN} document.querySelector("#e-einzel").open = true;
    for (const [i, [k, g]] of ${JSON.stringify(liste)}.entries()) { document.querySelector("#e-plus").click(); __f("#e-b" + i + "-kommen", k); __f("#e-b" + i + "-gehen", g); }
    await __ruhig(); if (document.querySelectorAll("#e-liste .e-block").length !== ${liste.length}) throw new Error("Blockliste unvollständig");`;
// Debugging 29.11. fehlerzust: Speichern des Tages scheitert (text: Meldung, mehr: Felder des Fehlers wie in api()). Erwartet: Meldung im Formular,
// Eingabe bleibt stehen, Knopf wieder frei, Blatt bleibt offen.
const SPEICHERN_SCHEITERT = (text, mehr) => `${OFFEN} __f("#e-ho", "07:30"); const echt = api;
    api = async (m, p, b) => { if (m === "PUT" && p === "/tag") throw Object.assign(new Error(${JSON.stringify(text)}), ${JSON.stringify(mehr)}); return echt(m, p, b); };
    document.querySelector("#e-ok").click(); await __ruhig();
    if (!document.querySelector("#e-fehler .fehler")) throw new Error("Meldung fehlt"); if (document.querySelector("#e-ho").value !== "07:30") throw new Error("Eingabe verloren");
    if (document.querySelector("#e-ok").getAttribute("aria-busy") === "true") throw new Error("Knopf bleibt gesperrt");`;
// Monat als Raster neu zeichnen
const RASTER = `speicher.s("ho_monat_ansicht", "kalender"); await zeigen(); await __ruhig();`;

export const DEMO_TAG = [
  ["monat/tag-blatt", "monat", `await tagBearbeiten("${FEST}");`],
  // Fund 6 (16.12.2026): › im Blatt über dem Monat öffnet den Folgetag im selben Blatt, die Seite bleibt der Monat (am Rechner kein Sprung in die Spalte)
  ["monat/tag-blatt-blaettern", "monat", `const vor = location.hash; ${OFFEN} document.querySelector("#blatt.auf #e-nach").click(); await __ruhig(); await __ruhig();
    const ziel = zeitBlaetternDatum("tag", "${FEST}", 1).split("-").reverse().join(".");
    if (location.hash !== vor || !document.querySelector("#blatt.auf h3")?.textContent.endsWith(ziel)) throw new Error("› verlässt den Monat oder öffnet nicht " + ziel + ": " + location.hash);
    if (!document.querySelector("#blatt.auf #e-vor")) throw new Error("Folgetag ohne ‹ ›");`],
  // Zurück (Browser, Wischgeste, Android-Taste) bei offenem Blatt schließt nur das Blatt, der Monat bleibt (Fehlermeldung 22.11.2026: sprang zur Übersicht)
  ["monat/tag-blatt-zurueck", "monat", `const vor = location.hash; await tagBearbeiten("${FEST}"); history.back(); await new Promise(r => setTimeout(r, 300)); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("Zurück schließt das Blatt nicht");
    if (location.hash !== vor) throw new Error("Zurück verlässt den Monat: " + location.hash);`, {nur: "handy"}],
  ["monat/tag-kommen-gehen", "monat", `${OFFEN} document.querySelector("#e-einzel").open = true;`],
  ["monat/tag-fehler", "monat", `${OFFEN} __f("#e-ho", "25:99"); document.querySelector("#e-ok").click();`],
  // Debugging 29.11. fehlerzust: Speicher voll (503 des Dienstes) und keine Verbindung beim Speichern
  ["monat/tag-speichern-speicher-voll", "monat", SPEICHERN_SCHEITERT("Nicht gespeichert: Die Datenbank lässt sich gerade nicht schreiben (Speicher voll oder gesperrt). Die Eingabe bitte später wiederholen.", {status: 503})],
  ["monat/tag-speichern-ohne-netz", "monat", SPEICHERN_SCHEITERT("Keine Verbindung zur App. Deine Eingabe ist nicht gespeichert. Bitte die Verbindung prüfen und es noch einmal versuchen.", {ohneNetz: true})],
  ["monat/tag-bloecke", "monat", `${BLOECKE([["07:00", "09:00"], ["10:00", "12:00"], ["13:00", "15:30"]])}
    if (!document.querySelector("#e-kg").innerText.includes("3 Blöcken")) throw new Error("Summe der Blöcke fehlt");`],
  ["monat/tag-bloecke-fehler", "monat", `${BLOECKE([["08:00", "12:00"], ["11:30", "13:00"]])}
    if (!document.querySelector("#e-kg").innerText.includes("überschneiden")) throw new Error("Hinweis zur Überschneidung fehlt");`],
  ["monat/tag-krank-attest", "monat", `${OFFEN} document.querySelector('[data-schnell="krank"]').click(); await __ruhig();
    if (!document.querySelector("#attest-zeile")?.checkVisibility()) throw new Error("Attest fehlt bei „Krank“");`],
  // Bilder fürs Wiki (23.11.2026): Art „Angesparter Urlaub“ (Zeile „Konto“ erscheint); 11 Stunden ohne Haken „Über 10 Stunden freigegeben“ lehnt der Dienst ab (400)
  ["monat/tag-angespart", "monat", `${MEHR} __f("#e-art", "angespart"); await __ruhig(); if (!document.querySelector("#konto-zeile")?.checkVisibility()) throw new Error("Konto für angesparten Urlaub fehlt");`],
  ["monat/tag-ueber-10", "monat", `${OFFEN} __f("#e-ho", "11:00"); __f("#e-dst", ""); document.querySelector("#e-frei").checked = false; document.querySelector("#e-ok").click(); await __ruhig();
    if (!document.querySelector("#e-fehler .fehler") || document.querySelector("#e-ho").value !== "11:00") throw new Error("Meldung zu über 10 Stunden fehlt oder Eingabe weg");`],
  ["monat/tag-notiz-fokus", "monat", `${OFFEN} document.querySelector("#e-notiz").focus();`, {fokus: true}],
  ["monat/tag-ho-fokus", "monat", `${OFFEN} document.querySelector("#e-ho").focus();`, {fokus: true}],
  ["monat/lange-notiz", "monat", `speicher.s("ho_monat_ansicht", "liste"); await __api("PUT", "/tag", {datum: "${FEST}", ho: "04:00", dst: "04:00", art: "", notiz: "Besprechung mit der Abteilungsleitung und anschließend Donaudampfschifffahrtsgesellschaftskapitänsmützenabzeichen sortiert"}); await zeigen();`],
  ["monat/kalender", "monat", `monatAnsicht("kalender");`],
  // Bereich Zeit (Runde 2.3): Tag rechts daneben, Wischen, „Heute“
  // Klick auf einen Tag im Raster (Wunsch vom 25.11.2026): die Seite Tag dieses Tages, kein Blatt; am Rechner steht er dort rechts daneben
  ["monat/tag-sprung", "monat", `speicher.s("ho_monat_ansicht", "kalender"); await zeigen(); await __ruhig();
    const k = document.querySelector('#inhalt .kz[data-d="${FEST}"]') || document.querySelector("#inhalt .kz[data-d]"), d = k.dataset.d; k.click();
    await new Promise(r => setTimeout(r, 300)); await __ruhig();
    await Promise.all(document.getAnimations().filter(a => a instanceof CSSTransition).map(a => a.finished.catch(() => {})));     // Kontrast erst nach dem Übergang der Reiter messen (sonst halb ausgeblendet)
    if (location.hash !== "#/tag/" + d || document.body.dataset.seite !== "tag") throw new Error("Klick springt nicht zur Seite Tag: " + location.hash);
    if (zeitDaneben() && document.querySelector("#tag-daneben").dataset.d !== d) throw new Error("Spalte zeigt nicht den gewählten Tag");
    if (document.querySelector("#blatt.auf")) throw new Error("Blatt offen");`],
  // Am breiten Rechner (ab 1512 px): nach dem Rollen der Seite steht die Kennzahlen-Spalte ganz im Fenster, wenn sie klebt (passt sie nicht, klebt sie nicht).
  ["monat/kennzahlen-gerollt", "monat", `if (innerWidth < 1512) return;
    scrollTo(0, 600); await __ruhig(); await new Promise(r => setTimeout(r, 300));
    const spalte = document.querySelector("#inhalt .monat-grid .links"), l = spalte.getBoundingClientRect(), klebt = getComputedStyle(spalte).position === "sticky";
    // „Passt“ wie in monatKlebt (grundlage.js): schon an ihrer Stelle ganz im Fenster, mit KLEBE_LUFT darunter
    const passt = document.querySelector("#inhalt .monat-grid").getBoundingClientRect().top + scrollY + l.height + KLEBE_LUFT <= innerHeight;
    if (passt && !klebt) throw new Error("Kennzahlen-Spalte passt ins Fenster, klebt aber nicht");
    if (scrollY > 0 && klebt && (l.top < 0 || l.bottom > innerHeight)) throw new Error("Kennzahlen-Spalte klebt, steht aber nicht ganz im Fenster: " + Math.round(l.top) + " bis " + Math.round(l.bottom) + " px");`, {nur: "web"}],
  // Rückmeldung 22.11.2026 (1900 × 906, Liste, Jahres-Prognose offen): Die Kennzahlen-Karte rollt nie in sich. Passt sie in die Fensterhöhe, steht sie
  // nach dem Rollen der Seite ganz im Bild; passt sie nicht, klebt sie nicht, die Seite rollt. Bei 1920 × 900 muss sie passen.
  // Ohne Jahres-Prognose offen gilt das nicht immer: In der Demo bei 1920 × 900 (Raster, Prognose zu) klebt die Spalte seit der Quote-Ampel nicht und
  // rollt mit der Seite mit; alles bleibt erreichbar (monat/kennzahlen-gerollt).
  ["monat/kennzahlen-passt", "monat", `speicher.s("ho_monat_ansicht", "liste"); jpOffen = true; await zeigen(); await __ruhig();
    const karte = document.querySelector("#inhalt .monat-grid .links");   // seit D5 (Plan 09.12.2026) drei Karten: Monat, Prognose, Zähler; gemessen wird die Spalte
    if (!karte.querySelector(".monat-prognose details.jp-auf[open]")) throw new Error("Jahres-Prognose nicht offen");
    for (const k of karte.querySelectorAll(":scope>.card")) if (k.scrollHeight > k.clientHeight + 1) throw new Error("Karte rollt in sich: " + (k.scrollHeight - k.clientHeight) + " px verdeckt");
    scrollTo(0, 600); await __ruhig(); await new Promise(r => setTimeout(r, 300));
    const r = karte.getBoundingClientRect(), klebt = getComputedStyle(karte).position === "sticky";
    if (innerWidth >= 1512 && innerHeight >= 900 && !klebt) throw new Error("Kennzahlen-Karte passt bei " + innerHeight + " px Fensterhöhe nicht: " + Math.round(r.height) + " px hoch");   // 1900 × 906 aus der Rückmeldung
    if (scrollY > 0 && klebt && (r.top < 0 || r.bottom > innerHeight)) throw new Error("Kennzahlen-Karte klebt, steht aber nicht ganz im Fenster: " + Math.round(r.top) + " bis " + Math.round(r.bottom) + " px");
    scrollTo(0, 0);`, {nur: "web"}],
  // Wischen nach links (künstliche Zeiger-Ereignisse): nächster Monat, oben geöffnet. Am echten Handy prüft das nur der Gerätetest (touch-action).
  ["monat/gewischt", "monat", `const vorher = zeitDatum, y = innerHeight / 2, x = innerWidth * 0.7;
    const zeiger = (typ, cx) => document.querySelector("#inhalt").dispatchEvent(new PointerEvent(typ, {pointerType: "touch", isPrimary: true, pointerId: 1, clientX: cx, clientY: y, bubbles: true}));
    zeiger("pointerdown", x); zeiger("pointerup", x - 120); await __ruhig();
    if (location.hash !== zeitAdresse("monat", zeitBlaetternDatum("monat", vorher, 1))) throw new Error("Wischen blättert nicht: " + location.hash);
    if (scrollY !== 0) throw new Error("nach dem Wischen nicht oben");`],
  // Knopf „Heute“ aus dem nächsten Monat: zurück, der heutige Tag steht im Bild
  ["monat/heute", "monat", `await zeitBlaettern(1); await __ruhig(); document.querySelector('#inhalt [data-klick="zeitHeute"]').click(); await __ruhig();
    await new Promise(r => setTimeout(r, 600));                          // sanftes Scrollen
    if (location.hash !== zeitAdresse("monat", zeitHeuteIso())) throw new Error("„Heute“ springt nicht zum Monat von heute");
    const h = document.querySelector("#inhalt .kz.heute, #inhalt .tag.heute"), r = h?.getBoundingClientRect();
    if (!h || r.top < 0 || r.bottom > innerHeight) throw new Error("heutiger Tag nicht im Bild");`],
];
// Runde 2.4: Monats-Raster (M1), Liste, „Krank im Dienst“ im Tag-Blatt
export const DEMO_RASTER = [
  // Auftrag 29.11. kalender: Feiertage gestrichelt mit Namen im title, Legende „Feiertag oder freier Tag“. Dezember 2026: 25. (Freitag, ohne Soll) und
  // 26.12. gelten in jedem Bundesland und liegen nach dem Erfassungsbeginn der Demo (04.09.2026, 75 Tage vor der festen Uhr), so stehen Kennzahlen
  // daneben (vorher Mai 2026, seit 16.12. dort nur der Satz vor dem Beginn; Sept. bis Nov. 2026 haben bundesweit nur Feiertage am Wochenende)
  ["monat/feiertag", "monat", `${RASTER}
    for (let i = 0; i < 24 && !document.querySelector('#inhalt .kz[data-d="2026-12-25"]'); i++) { await zeitBlaettern(document.querySelector('#inhalt .kz[data-d]').dataset.d > "2026-12" ? -1 : 1); await __ruhig(); }
    for (const d of ["2026-12-25", "2026-12-26"]) { const k = document.querySelector('#inhalt .kz[data-d="' + d + '"]');
      if (!k?.classList.contains("feiertag") || !k.title) throw new Error("Feiertag " + d + " ohne Klasse oder Namen"); }
    if (!document.querySelector("#inhalt .legende i.p.feiertag")) throw new Error("Legende ohne Feiertag");
    if (!document.querySelector("#inhalt .monat-grid .links .monat-zaehler")) throw new Error("Kennzahlen fehlen neben dem Feiertag");`],
  // Karte „Gleitzeit-Verlauf“ (Wunsch 25.11.2026): Letzte 3 Monate bis zum gezeigten Tag, Bild mit Achsen, Satz für den Screenreader, Tabelle; ins Bild gerollt
  ["monat/gleitzeit-verlauf", "monat", `const k = document.querySelector("#inhalt .gz-verlauf");
    if (!k || !k.closest(".card").querySelector(".sr") || !k.closest(".card").querySelector("details table")) throw new Error("Gleitzeit-Verlauf fehlt");
    if (!/Letzte\\s3\\sMonate/.test(k.closest(".card").textContent)) throw new Error("Zeitraum fehlt");
    if (!k.querySelector(".stunde") || !k.querySelector(".kw.grob text")) throw new Error("Achsen fehlen");
    k.scrollIntoView({block: "center"});`],
  // Raster: jeder Tag mit Eintrag hat Tönung und Buchstaben (nie nur Farbe), dazu die Legende
  ["monat/raster", "monat", `${RASTER}
    const tage = [...document.querySelectorAll('#inhalt .kz[class*=" t-"]')];
    if (!tage.length || tage.some(k => !k.querySelector(".art-k"))) throw new Error("Tag im Raster ohne Buchstaben");
    if (!document.querySelector("#inhalt .legende b")) throw new Error("Legende ohne Buchstaben");
    if (innerWidth < 1512 && document.querySelector("#inhalt .hero").getBoundingClientRect().top < document.querySelector("#inhalt .kal").getBoundingClientRect().top) throw new Error("Kennzahlen stehen über dem Raster");`],
  // Tastatur: Fokus auf einem Tag, → geht zum nächsten Tag (nicht zum nächsten Monat)
  ["monat/raster-fokus", "monat", `${RASTER}
    const tage = [...document.querySelectorAll("#inhalt .kz[data-d]")], k = tage.find(e => e.dataset.d === "${FEST}") || tage[0]; k.focus();
    document.dispatchEvent(new KeyboardEvent("keydown", {key: "ArrowRight", bubbles: true}));
    if (document.activeElement !== tage[tage.indexOf(k) + 1]) throw new Error("→ geht nicht zum nächsten Tag");
    scrollTo(0, 0);`, {fokus: true}],   // Fokus rollt den Tag in Sicht; fürs Ganzseitenbild wieder oben, sonst liegt die klebende Kopfleiste (Glas) auf Titel und Reitern
  // Liste: Zeilen statt Raster, Soll nur an Tagen mit Soll fürs Konto
  ["monat/liste", "monat", `monatAnsicht("liste"); await __ruhig();
    if (!document.querySelector("#inhalt .tag[data-d]") || document.querySelector("#inhalt .kz[data-d]")) throw new Error("Liste wird nicht gezeigt");`],
  // „Krank im Dienst“ mit 3 Stunden Büro: im Tag-Blatt der feste Satz und „Krank im Dienst aufgefüllt … Std.“ (U19, Wortwahl KD_AUFGEFUELLT seit 06.12.2026)
  ["monat/tag-krank-im-dienst", "monat", `if (await __api("PUT", "/tag", {datum: "${FEST}", ho: "", dst: "03:00", art: "krank_dienst", notiz: ""}) !== 200) throw new Error("Krank im Dienst lässt sich nicht speichern"); await zeigen(); await __ruhig(); ${OFFEN}
    const h = document.querySelector(zeitDaneben() ? "#tag-daneben #kd-hinweis" : "#blatt-inh #kd-hinweis");
    if (!h || h.hidden || !h.innerText.includes(KD_AUFGEFUELLT)) throw new Error("Hinweis „Krank im Dienst“ ohne Auffüllung");`],
  // Dienstbefreiung (Entscheidung des Entwicklers 09.12.2026): stundenweise im Tag-Blatt als eigenes Feld, ganzer Tag im Raster mit Buchstabe und Legende
  ["monat/tag-dienstbefreiung-stunden", "monat", `if (await __api("PUT", "/tag", {datum: "${FEST}", ho: "", dst: "04:00", art: "", notiz: "", befreit: "01:00"}) !== 200) throw new Error("Dienstbefreiung stundenweise lässt sich nicht speichern"); await zeigen(); await __ruhig(); ${OFFEN}
    const f = document.querySelector(zeitDaneben() ? "#tag-daneben #e-befreit" : "#blatt-inh #e-befreit");
    if (!f || !f.offsetParent || f.value !== "01:00") throw new Error("Feld Dienstbefreiung fehlt oder ohne Wert");`],
  ["monat/raster-dienstbefreiung", "monat", `${RASTER}
    const d = (window.monatDaten?.tage || []).find(z => z.soll)?.datum;   // ein Soll-Tag im gezeigten Monat (FEST liegt nicht immer darin)
    if (!d) throw new Error("Monat ohne Soll-Tag");
    if (await __api("PUT", "/tag", {datum: d, ho: "", dst: "", art: "dienstbefreiung_tag", notiz: ""}) !== 200) throw new Error("Dienstbefreiung lässt sich nicht speichern");
    seitenCacheLeeren(); await zeigen(); await __ruhig();
    const l = document.querySelector("#inhalt .legende"), z = (window.monatDaten?.tage || []).find(x => x.datum === d);
    if (!l || !l.innerText.includes("Dienstbefreiung")) throw new Error(\`Legende ohne Dienstbefreiung (\${d}: \${z?.art}, \${l?.innerText})\`);`],
  // Usability 09.12.2026, U2: Knopf „Monatsnachweis“ desselben Monats neben „Monatsübersicht als PDF“, auch am Handy sichtbar, 44 px; Ziel ist der Nachweis desselben Monats
  ["monat/nachweis-knopf", "monat", `const a = document.querySelector("#inhalt .monat-schnell a.nachweis");
    if (!a?.checkVisibility() || a.getBoundingClientRect().height < 44) throw new Error("Knopf Monatsnachweis fehlt, unsichtbar oder unter 44 px");
    if (a.getAttribute("href") !== "#/monatsnachweis/" + jahr + "/" + monat) throw new Error("Ziel falsch: " + a.getAttribute("href"));
    a.scrollIntoView({block: "center"});`],
  // Monatsnachweis ab Werk nur bei „Nur Büro“ (Entscheidung des Entwicklers 16.12.2026): Modul aus, die Karte „Im Monat“ hat keinen Knopf „Monatsnachweis“
  ["monat/ohne-monatsnachweis", "monat", `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), "monatsnachweis"]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();
    const z = document.querySelector("#inhalt .monat-zaehler");
    if (!z || document.querySelector('#inhalt a[href^="#/monatsnachweis"]')) throw new Error("Karte „Im Monat“ fehlt oder Knopf Monatsnachweis trotz Modul aus");
    z.scrollIntoView({block: "center"});`],
  // Entscheidung des Entwicklers 16.12.2026: ein Monat ganz vor dem Erfassungsbeginn (die Demo beginnt im Prüfjahr) zeigt den Satz über den Tagen, keine Kennzahlen
  ["monat/vor-beginn", "monat", `history.replaceState(history.state, "", zeitAdresse("monat", (heute.getFullYear() - 5) + "-03-01")); await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .leer")?.innerText.startsWith("Vor dem Erfassungsbeginn (")) throw new Error("Satz vor dem Erfassungsbeginn fehlt");
    if (!document.querySelector("#inhalt [data-d]")) throw new Error("Tage zum Nachtragen fehlen");
    if (document.querySelector("#inhalt .monat-zaehler, #inhalt .monat-grid .links")) throw new Error("Kennzahlen vor dem Erfassungsbeginn");`],
];
export const DEMO_PROGNOSE = [
  // Prognose-Kasten des Monats (Runde 0c): „Bei diesem Tempo“ steht da (der Fall „nicht mehr ausgleichbar“ steht in der Rot-Phase)
  ["monat/prognose-monat", "monat", `const k = document.querySelector("#inhalt .prognose");
    if (!k || !k.innerText.includes("Bei diesem Tempo")) throw new Error("Prognose-Kasten des Monats ohne „Bei diesem Tempo“");`],
  // Sichtung 17.12.2026: ohne gearbeiteten Tag (ende_offen) waren Monatskasten und aufgeklappte Jahres-Prognose grün wie „sicher“; jetzt neutral („offen“).
  // Die Antworten des Dienstes werden nur fürs Bild so gesetzt (Monat und Karten der Quote-Ampel, monatLive), die Daten bleiben.
  ["monat/prognose-ohne-tempo-aufgeklappt", "monat", `const echt = api, offen = g => g && Object.assign(g, {ohne_daten: true, ende_offen: true});
    api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m === "GET") [r?.monat_prognose, r?.jahr_prognose, r?.karte?.monat_prognose, r?.karte?.jahr_prognose, r?.jahr?.karte?.jahr_prognose].forEach(offen); return r; };
    jpOffen = true; await zeigen(); await __ruhig();
    const monat = document.querySelector("#inhalt .prognose.oben"), jahr = document.querySelector("#inhalt details.jp-auf[open]>.prognose");
    if (!monat?.classList.contains("offen") || !monat.innerText.includes("Bei diesem Tempo: –")) throw new Error("Monatskasten ohne Tempo nicht neutral: " + (monat ? monat.className : "kein Kasten"));
    if (!jahr?.classList.contains("offen")) throw new Error("aufgeklappte Jahres-Prognose ohne Tempo nicht neutral: " + (jahr ? jahr.className : "nicht offen"));
    jahr.scrollIntoView({block: "center"});`],
  // D5 (Plan 09.12.2026): Prognose als eigene Karte, Zähler als Reihen mit „Monatsübersicht als PDF“ als Textknopf im Kopf (ins Bild gerollt)
  ["monat/karten-entflochten", "monat", `const p = document.querySelector("#inhalt .links>.card.monat-prognose"), z = document.querySelector("#inhalt .monat-zaehler");
    if (!p || p.querySelector(".hero")) throw new Error("Prognose nicht als eigene Karte");
    if (!z || z.querySelectorAll(".zaehler>.zeile").length < 3) throw new Error("Zähler nicht als Reihen");
    const pdf = z.querySelector(".karte-kopf>.pdf"); if (pdf && pdf.getBoundingClientRect().height < 44) throw new Error("Monatsübersicht als PDF unter 44 px");
    z.scrollIntoView({block: "center"});`],
  // Nacharbeit D5: Modul Gleittage aus; die Reihe fehlt, und die letzte sichtbare Reihe hat keinen Trennstrich (vorher behielt Krank ihn)
  ["monat/zaehler-ohne-gleittage", "monat", `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), "gleittage"]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();
    const z = document.querySelector("#inhalt .monat-zaehler"), reihen = [...(z?.querySelectorAll(".zaehler>.zeile") || [])].filter(r => r.checkVisibility());
    if (!reihen.length || reihen.some(r => r.innerText.includes("Gleittage"))) throw new Error("Zähler fehlen oder Gleittage trotz Modul aus");
    if (parseFloat(getComputedStyle(reihen.at(-1)).borderBottomWidth)) throw new Error("letzte sichtbare Reihe mit Trennstrich");
    z.scrollIntoView({block: "center"});`],
  // Fund G1 (14.12.2026): Prognose-Karte hinter der aktiven Pille „Zeit“ der Tableiste
  GLAS_DAHINTER("monat/tableiste-ueber-prognose", "monat", `document.querySelector("#inhalt .monat-prognose .prognose")`, `document.querySelector("#nav a.on")`,
    "Prognose-Karte hinter der aktiven Pille"),
];
// Quote-Ampel (A6, 25.11.2026): Antwort von GET /api/quote/ampel nur fürs Bild auf die Stufe gesetzt (die Daten bleiben), Seite neu, Ampel mit Zeichen und Wort da.
const QUOTE_ANTWORT = {
  gruen: {stufe: "gruen", noetig: "00:00", noetig_min: 0, geplant: "176:00", geplant_min: 10560, quote: "60,00 %", jetzt_rot: false, grenze: 80, laeuft: false},
  gelb: {stufe: "gelb", noetig: "12:30", noetig_min: 750, geplant: "64:00", geplant_min: 3840, quote: "86,40 %", jetzt_rot: true, grenze: 80, laeuft: false},
  rot: {stufe: "rot", noetig: "08:00", noetig_min: 480, geplant: "08:00", geplant_min: 480, quote: "95,45 %", jetzt_rot: true, grenze: 80, laeuft: false},
};
export const QUOTE_ALS = (stufe, auswahl, wort) => `const echtQ = api; api = async (m, p, b) => m === "GET" && p === "/quote/ampel" ? ${JSON.stringify(QUOTE_ANTWORT[stufe])} : echtQ(m, p, b);
    await zeigen(); await __ruhig(); const e = document.querySelector("${auswahl}.ampel-${stufe}");
    if (!e || !e.innerText.includes("${wort}") || !e.querySelector("svg")) throw new Error("Quote-Ampel ${stufe} fehlt oder ohne Zeichen und Wort");`;
// Auftrag 29.11. ampel: Antwort mit beiden Ampeln (Monat gelb, Jahr grün) nur fürs Bild, für jeden Zeitraum (/quote/ampel und /quote/ampel/<j>/<m>)
export const QUOTE_ZWEI = `const echtZ = api; api = async (m, p, b) => m === "GET" && String(p).startsWith("/quote/ampel") ? {...${JSON.stringify(QUOTE_ANTWORT.gelb)}, jahr: ${JSON.stringify({...QUOTE_ANTWORT.gruen, laeuft: undefined})}} : echtZ(m, p, b);
    await zeigen(); await __ruhig();`;
// Auftrag 19.12.2026 (Übersicht gelb, Monat rot): Ampel von Monat und Jahr gelb, Quote jetzt über der Grenze (rot), Prognosen über der Grenze; nur fürs
// Bild und unabhängig vom Datum (echte Tage ergäben am Monatsanfang oder -ende keinen solchen Stand). Die Farbe folgt der Ampel: nichts Rotes daneben.
export const AMPEL_GELB_UEBER = `const echtG = api, __gelb = ${JSON.stringify(QUOTE_ANTWORT.gelb)};
    const __ueber = r => { if (!r || typeof r !== "object") return r; if (typeof r.rot === "boolean") r.rot = true;
      for (const k of ["monat_prognose", "jahr_prognose"]) if (r[k]) Object.assign(r[k], {status: "ueber", auto_rot: true, ende_offen: false, ohne_daten: false});
      for (const k of ["karte", "monat_block", "jahr_block"]) __ueber(r[k]); return r; };
    api = async (m, p, b) => m !== "GET" ? echtG(m, p, b) : String(p).startsWith("/quote/ampel") ? {...__gelb, jahr: {...__gelb, laeuft: undefined}} : __ueber(await echtG(m, p, b));
    seitenCacheLeeren(); await zeigen(); await __ruhig();
    const __rot = [...document.querySelectorAll("#inhalt .hero .chip.rot, #inhalt .ring.rot, #inhalt .prognose.ueber, #inhalt .prognose b.rot, #inhalt .jp-auf summary b.rot, #inhalt .quote .txt small b.rot")];
    if (__rot.length) throw new Error("Rot neben gelber Ampel: " + __rot.map(e => e.tagName + "." + e.className).join(", "));`;
// Vorgabe des Entwicklers 19.12.2026: wegen Urlaub (Feiertagen, Abschnitten) nicht mehr zu halten: Ampel von Monat und Jahr rot, Quote jetzt über der
// Grenze, Prognosen „auch mit Büro an allen restlichen Tagen“ über der Grenze; nur fürs Bild wie AMPEL_GELB_UEBER (Kern: test_ampel_1912, UrlaubNichtZuHalten).
// Alles Rote bleibt rot: nichts Gelbes daneben, Chip rot, Ring in der Farbe der roten Ampel.
export const AMPEL_ROT_URLAUB = `const echtR = api, __rotA = ${JSON.stringify(QUOTE_ANTWORT.rot)};
    const __nicht = r => { if (!r || typeof r !== "object") return r; if (typeof r.rot === "boolean") r.rot = true;
      for (const k of ["monat_prognose", "jahr_prognose"]) if (r[k]) Object.assign(r[k], {status: "ueber", auto_rot: true, buero_reicht_nicht: true, ende_offen: false, ohne_daten: false});
      for (const k of ["karte", "monat_block", "jahr_block"]) __nicht(r[k]); return r; };
    api = async (m, p, b) => m !== "GET" ? echtR(m, p, b) : String(p).startsWith("/quote/ampel") ? {...__rotA, jahr: {...__rotA, laeuft: undefined}} : __nicht(await echtR(m, p, b));
    seitenCacheLeeren(); await zeigen(); await __ruhig();
    const __gelb = [...document.querySelectorAll("#inhalt .hero .chip.gelb, #inhalt .prognose.knapp, #inhalt .prognose b.gelb, #inhalt .jp-auf summary b.gelb, #inhalt .quote .txt small b.gelb")];
    if (__gelb.length) throw new Error("Gelb neben roter Ampel: " + __gelb.map(e => e.tagName + "." + e.className).join(", "));
    const __soll = document.createElement("i"); __soll.style.color = "var(--rot)"; document.querySelector("#inhalt").append(__soll); const __rotF = getComputedStyle(__soll).color; __soll.remove();
    for (const f of document.querySelectorAll("#inhalt .hero .ring .fort")) if (getComputedStyle(f).stroke !== __rotF) throw new Error("Ring nicht rot: " + getComputedStyle(f).stroke);`;
// Debugging 29.11. oberflaeche2: Monat mit echten Daten über der Grenze (statt vorgetäuschter Antworten): alle Werktage des laufenden Monats,
// auch die kommenden, 8 Stunden Homeoffice. Ohne Restzeit (geplant_min zählt nur Tage ohne Eintrag) ist die Quote nicht mehr zu halten, an jedem Tag des Monats.
const MONAT_NUR_HO = `const __h = isoZuDatum(zeitHeuteIso()), __j = __h.getFullYear(), __m = __h.getMonth() + 1;
    for (let t = 1; t <= new Date(__j, __m, 0).getDate(); t++) { if (new Date(__j, __m - 1, t).getDay() % 6 === 0) continue;
      if (await __api("PUT", "/tag", {datum: iso(__j, __m, t), ho: "08:00", dst: "", art: "", notiz: ""}) !== 200) throw new Error("Tag " + t + " lässt sich nicht speichern"); }`;
// Prognose des Monats passt zur roten Ampel (vorher 47,31 % der Demo neben 95,45 % im Kopf): ohne Rest-Tage gibt es sie nicht (bericht: geplant 0),
// sonst sagt sie, dass auch Büro an allen restlichen Tagen nicht reicht. Die Jahres-Prognose darunter rechnet über das ganze Jahr und zählt hier nicht.
const QUOTE_GLEICH = `const p = document.querySelector("#inhalt .prognose.oben");
    if (p && !p.innerText.includes("Auch mit Büro an allen restlichen Tagen")) throw new Error("Prognose des Monats passt nicht zur roten Ampel: " + p.innerText);`;
export const DEMO_QUOTE_AMPEL = [
  ["monat/quote-ampel-gruen", "monat", QUOTE_ALS("gruen", "div.quote-ampel", "Im Rahmen")],
  // „Nicht zu halten“ gibt es nur über der Grenze: Kopf, Ampel und Prognose aus echten Daten (Debugging 29.11. oberflaeche2, vorher vorgetäuscht)
  ["monat/quote-ampel-rot", "monat", `await zeigen(); await __ruhig(); const e = document.querySelector("div.quote-ampel.ampel-rot");
    if (!e || !e.innerText.includes("Nicht zu halten") || !e.querySelector("svg")) throw new Error("Quote-Ampel rot fehlt oder ohne Zeichen und Wort");
    if (!document.querySelector("#inhalt .hero .chip.rot")?.innerText.includes("Über der")) throw new Error("Kopf des Monats nicht über der Grenze neben roter Ampel");
    ${QUOTE_GLEICH}`, {vorher: MONAT_NUR_HO}],
  // Plan 09.12.2026 (D2, D3; Name von früher): die Ampel des Monats steht im Kopf neben dem Ring, der Ring trägt ihre Farbe (gelb)
  ["monat/ampel-ueber-ring", "monat", `${QUOTE_ZWEI}
    const a = document.querySelector('#inhalt .hero .txt div.quote-ampel.ampel-gelb[data-ampel="monat"]'), f = a?.closest(".hero").querySelector(".ring .fort");
    if (!a) throw new Error("Ampel Monat steht nicht neben dem Ring");
    const p = document.createElement("i"); p.style.color = "var(--gelb)"; a.append(p); const soll = getComputedStyle(p).color; p.remove();
    if (f && getComputedStyle(f).stroke !== soll) throw new Error("Ring nicht in der Farbe der gelben Ampel");`],
  // Auftrag 19.12.2026: Ampel gelb, jetzt über der Grenze; Chip gelb mit „Gerade über der 80-%-Grenze“, Prognose-Kasten gelb
  ["monat/ampel-gelb-jetzt-ueber", "monat", `${AMPEL_GELB_UEBER}
    if (!document.querySelector("#inhalt .hero .chip.gelb")?.innerText.includes("Gerade über der")) throw new Error("Chip nicht gelb mit „Gerade über der …“");
    if (!document.querySelector("#inhalt .prognose.knapp.oben")) throw new Error("Prognose-Kasten nicht gelb");`],
  // Vorgabe des Entwicklers 19.12.2026: wegen Urlaub nicht mehr zu halten: Ampel, Chip, Ring und Prognose-Kasten rot
  ["monat/ampel-rot-urlaub", "monat", `${AMPEL_ROT_URLAUB}
    if (!document.querySelector("#inhalt .hero .chip.rot")?.innerText.includes("Über der")) throw new Error("Chip nicht rot mit „Über der …“");
    if (!document.querySelector("#inhalt .hero div.quote-ampel.ampel-rot")) throw new Error("Ampel des Monats nicht rot");
    if (!document.querySelector("#inhalt .prognose.ueber.oben")?.innerText.includes("Auch mit Büro an allen restlichen Tagen")) throw new Error("Prognose-Kasten nicht rot");`],
];
export const ROT_PROGNOSE = [
  // „nicht mehr ausgleichbar“ (Runde 0c): Monat schon über der Grenze, die Antwort des Dienstes wird nur fürs Bild so verändert, als reichten auch alle Rest-Tage im Büro nicht
  // (alle Kacheln rot, Automatisch rot); die Daten bleiben unverändert. Der Kasten darf dann keine unmögliche Anweisung nennen.
  // Die Prognose steht in der Antwort des Monats und in der Karte der Quote-Ampel (Live-Werte, monatLive); beide werden gleich verändert. Die Ampel wird
  // dazu rot wie im Kern (beide aus derselben Summe); sonst stünde „Auch mit Büro …“ neben gelber Ampel (Auftrag 19.12.2026: Farbe folgt der Ampel).
  ["rot/monat-prognose-nicht-ausgleichbar", "monat", `const echt = api;
    api = async (m, p, b) => { const r = await echt(m, p, b); if (String(p).startsWith("/quote/ampel") && r?.stufe) r.stufe = "rot";
      for (const g of [r?.monat_prognose, r?.karte?.monat_prognose]) if (g) { g.status = "ueber"; g.auto_quote = "93,75 %"; g.auto_rot = true; g.buero_reicht_nicht = true; g.varianten.forEach(v => { v.rot = true; }); g.varianten.at(-1).quote = "84,21 %"; } return r; };
    await zeigen(); await __ruhig(); const k = document.querySelector("#inhalt .prognose");
    if (!k || !k.innerText.includes("Auch mit Büro an allen restlichen Tagen")) throw new Error("Hinweis „nicht mehr ausgleichbar“ fehlt: " + (k ? k.innerText : "kein Kasten"));
    if (/brauchst du noch/.test(k.innerText)) throw new Error("unmögliche Anweisung im Prognose-Kasten: " + k.innerText);
    if (!k.matches(".ueber") || !document.querySelector("#inhalt .hero .chip.rot")) throw new Error("Prognose-Kasten oder Chip nicht rot neben roter Ampel");`]
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("monat")];
// Auftrag 29.11. tagleer (P9): Der Monat zeigt nie eine Leerkarte und hat keinen Knopf „Heute eintragen“; Beispiel März 2027 ohne Eintrag: nur der Kalender
export const DEMO_TAGLEER = [
  ["monat/leer-zukunft", "monat", `history.replaceState(history.state, "", zeitAdresse("monat", "2027-03-01")); await zeigen(); await __ruhig();
    if (document.querySelector("#inhalt .zeit-leer, #inhalt [data-klick=heuteEintragen]")) throw new Error("Leerkarte oder „Heute eintragen“ im Monat");
    if (!document.querySelector("#inhalt .kal, #inhalt .tag[data-d]")) throw new Error("Kalender fehlt");`],
];
// Auftrag 29.11. nachlauf (N1): Gleitzeit-Verlauf eines Monats ganz nach heute (März 2027: Beginn 01.01.2027): Leerzustand ohne Zeitraum mit Ende vor dem Beginn
export const DEMO_NACHLAUF = [
  ["monat/gleitzeit-verlauf-zukunft", "monat", `history.replaceState(history.state, "", zeitAdresse("monat", "2027-03-01")); await zeigen(); await __ruhig();
    const k = document.querySelector("#gz-verlauf-titel")?.closest(".card"); if (!modulAn("gleitzeit")) return; if (!k) throw new Error("Karte Gleitzeit-Verlauf fehlt");
    if (!k.innerText.includes("liegt noch in der Zukunft") || / bis /.test(k.innerText)) throw new Error("Zeitraum der Zukunft: " + k.innerText);
    k.scrollIntoView({block: "center"});`],
];

// Debugging 29.11. ezhinweis: alter Tag im Raster des Monats des Tages (echte Wegwerf-Daten): Rand, Zeichen „!“ hinter dem Buchstaben, ganzer Satz
// im Namen für den Screenreader und die Legende mit dem Grund, nur an diesem Tag
const ALTER_TAG_RASTER = (hinweis, legende) => `${ALTER_TAG} speicher.s("ho_monat_ansicht", "kalender"); history.replaceState(history.state, "", zeitAdresse("monat", altTag)); await zeigen(); await __ruhig();
    const k = document.querySelector(\`#inhalt .kz[data-d="\${altTag}"]\`);
    if (!k?.classList.contains("kein-werktag") || !k.querySelector(".art-k")?.textContent.endsWith(ALTER_TAG_ZEICHEN)) throw new Error("Tag ohne Rand oder Zeichen");
    if (!k.getAttribute("aria-label").includes(${hinweis})) throw new Error("Satz fehlt im Namen: " + k.getAttribute("aria-label"));
    if (document.querySelectorAll("#inhalt .kz.kein-werktag").length !== 1) throw new Error("Zeichen an mehr als einem Tag");
    const __leg = (document.querySelector("#inhalt .legende")?.innerText || "").replace(/\\s/g, " ");   // festText setzt geschützte Leerzeichen
    if (!__leg.includes("${legende}")) throw new Error("Legende ohne Grund: " + __leg);
    k.scrollIntoView({block: "center"});`;
export const DEMO_EZHINWEIS = [
  ["monat/alter-tag-kein-werktag", "monat", ALTER_TAG_RASTER("ALTER_TAG_HINWEIS", "zählt nicht: kein Werktag"), {vorher: ALTER_TAG_ANLEGEN}],
  // Fokus: der Rundgang der Prüfung (Tab durch alle Elemente) prüft den Fokus-Ring jeder Rasterzelle, auch dieses alten Tages. Eine Auswahl (Klasse gew) gibt es im Raster nie:
  // Woche und Monat springen beim Tipp zur Seite Tag (zeitDaneben gilt nur dort).
];
// Leer-Phase: die Elternzeit ist eine Regel, die sich nur außerhalb der Demo ändern lässt
export const LEER_EZHINWEIS = [
  ["monat/elternzeit-urlaub", "monat", ALTER_TAG_RASTER('ohneStundenHinweis("Elternzeit (0 Std.)")', "zählt nicht: Elternzeit (0 Std.)"), {vorher: ELTERNZEIT_UEBER_ALTTAG}],
];
// Debugging 29.11. ezhinweis: Rand und „!“ eines alten Tages in den 6 Akzentfarben (Kontrast, WCAG AA), nur Messung; der Zustand wird erst hergestellt, dann je Akzent gemessen
export const SONDER_ALTER_TAG = [
  ["monat/alter-tag-kein-werktag/kombi", "monat", `await (async () => { ${ALTER_TAG_RASTER("ALTER_TAG_HINWEIS", "zählt nicht: kein Werktag")} })();
${SONDER_LAUF}`, {sonder: true, vorher: ALTER_TAG_ANLEGEN}]];
// Auftrag 14.12.2026 (T2b): laufender Monat bei laufender Uhr. Quote und HO kommen vom Dienst (60-s-Takt), Ist-Zeit der Monatsübersicht und die Zelle von heute
// im Raster zählen die laufenden Minuten mit (gebucht + laufendeMinuten, wie die Woche); in der Liste steht unter heute die Zeile „läuft“ wie auf Woche.
const MONAT_IST_LIVE = `const __hz = monatDaten.tage.find(z => z.datum === zeitHeuteIso()), __m = laufendeMinuten();
    if (!(__m > 0)) throw new Error("Uhr zählt keine Minuten");
    const __ist = zeitText(monatDaten.summe.ist_soll_min + __m), __kopf = document.querySelector("#inhalt .monat-grid .links .hero");
    if (!__kopf?.innerText.includes("Ist-Zeit " + __ist)) throw new Error("Ist-Zeit ohne die laufende Uhr, erwartet " + __ist + ": " + __kopf?.innerText);`;
export const DEMO_QUOTE_LIVE = [
  ["monat/stempel-laeuft", "monat", `speicher.s("ho_monat_ansicht", "kalender"); ${QUOTE_LIVE} ${QUOTE_LIVE_TAKT("#inhalt .monat-grid .links .ring", "#inhalt .monat-grid .links .hero")} ${MONAT_IST_LIVE}
    const __zelle = document.querySelector("#inhalt .kz.heute"), __zi = zeitText((__hz.ist_soll_min || 0) + __m);
    if (!__zelle?.innerText.includes(__zi)) throw new Error("Zelle von heute ohne die laufende Uhr, erwartet " + __zi + ": " + __zelle?.innerText);
    quoteLiveStand.zuletzt.zelle = ""; quoteLiveZeichnen(); await __ruhig();   // vom Takt neu geschrieben: bleibt per Tastatur erreichbar
    const __neu = document.querySelector("#inhalt .kz.heute"); if (__neu === __zelle || __neu.tabIndex !== 0 || __neu.getAttribute("role") !== "button") throw new Error("Zelle von heute nach dem Takt nicht per Tastatur erreichbar");
    window.scrollTo(0, 0);`],   // oben wie vorher: das Wiki nimmt aus diesem Zustand Band und Kopf (wiki_bilder „stempeluhr“)
  ["monat/stempel-laeuft-liste", "monat", `speicher.s("ho_monat_ansicht", "liste"); ${QUOTE_LIVE} ${MONAT_IST_LIVE}
    const __z = document.querySelector("#inhalt .tag.heute + #tag-laufend .laufend");
    if (!__z || !__z.innerText.includes("läuft") || !__z.innerText.includes(zeitText(__m))) throw new Error("Zeile „läuft“ unter heute fehlt: " + __z?.innerText);
    const __kw = document.querySelector("#inhalt .kw.kw-heute"); if (!__kw?.textContent.includes("Ist ")) throw new Error("Wochenzeile von heute fehlt oder ohne Ist");
    document.querySelector("#inhalt .tag.heute").scrollIntoView({block: "center"});`],
];
