// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Gemeinsame Bausteine der Zustände der Design-Prüfung (Prüfwerkzeug, gehört nicht zur App): Seiten, fester Tag, Vorbedingungen im Dienst und
// Teile von Klick-Skripten, die mehrere Seiten oder pruef_design.mjs selbst brauchen. Die Zustände stehen je Seite in zustaende/<Seite>.mjs.
export const FEST = "2026-11-18";                                   // derselbe Tag wie FEST in pruef_design.py
export const SEITEN = ["start", "tag", "woche", "monat", "horest", "jahr", "urlaub", "krank", "sondertage", "monatsnachweis", "export", "steuer", "sicherung", "sync", "einstellungen", "hilfe"];   // Urlaubsplanung und Aussehen sind Abschnitte (18.11.2026)
export const PW = "Pruef-Passwort-1";
// Hinter dem Anmeldedienst: Liste „Angemeldete Geräte“ ohne echten Anmeldedienst (Antwort von GET anmeldedienst/sitzungen, Z5)
// Dieser Browser und zwei Apps, auch für die Admin-Zustände, in denen die Person „2 Geräte“ hat
const DIESER_BROWSER = `{id: "s1", typ: "browser", art: "Browser · Chrome · Windows", name: "", seit: "2026-11-18T07:58", zuletzt: "2026-11-18T08:02", dieses: true}`;
export const ZWEI_GERAETE = `[${DIESER_BROWSER}, {id: "g1", typ: "app", art: "Windows-App", name: "Windows Arbeitsrechner", seit: "2026-11-18", zuletzt: "2026-11-18T07:45", dieses: false},
  {id: "g2", typ: "app", art: "Android-App", name: "Android Pixel mit einem sehr langen Gerätenamen zum Umbrechen", seit: "2026-11-02", zuletzt: "2026-11-17T21:10", dieses: false}]`;
// Nur dieser Browser: ohne „Alle anderen Geräte abmelden“
export const NUR_DIESER = `[${DIESER_BROWSER}]`;
// Dazu ein zweiter Browser am Handy
export const MIT_HANDY = `[${DIESER_BROWSER}, {id: "s2", typ: "browser", art: "Browser · Safari · iPhone", name: "", seit: "2026-11-10T12:30", zuletzt: "2026-11-17T18:44", dieses: false},
  ${ZWEI_GERAETE.slice(DIESER_BROWSER.length + 3)}`;
export const GERAETE_STUB = (liste = ZWEI_GERAETE, status = 200) =>
  `const holen = fetch; window.fetch = (u, o) => String(u).startsWith("anmeldedienst/sitzungen") ? Promise.resolve(new Response(JSON.stringify(${status === 200 ? `{sitzungen: ${liste}}` : `{fehler: ${liste}}`}), {status: ${status}})) : holen(u, o); `;
// Seite „Sync“, als liefe sie in einer anderen Fassung (Desktop, Android) mit eigenem Server: nur die Antwort von GET /abgleich wird ergänzt, nichts wird gespeichert
export const SYNC_ALS = mehr => `const echt = api; api = async (m, p, b) => m === "GET" && p === "/abgleich" ? {...await echt(m, p, b), ...${JSON.stringify(mehr)}} : echt(m, p, b); await zeigen();`;   // zeigen() zeichnet über syncKarte auch die Wolke
// Karte „Zu tun“ auf der Übersicht mit vorgetäuschter Antwort von GET /zutun (nur angezeigt, nichts gespeichert)
export const ZUTUN_ALS = liste => `const echt = api; api = (m, p, b) => m === "GET" && String(p).startsWith("/zutun") ? Promise.resolve({eintraege: ${JSON.stringify(liste)}}) : echt(m, p, b); await zeigen();`;
// Gleitzeit ohne eingetragene Grenzen (Fund G4, 13.12.2026): Antwort von GET /gleitzeit/verlauf mit Grenzen 0 und dem Verlauf saldo(t) (Minuten,
// t von 0 bis 1 über die Punkte), das Konto von GET /gleitzeit gleich dem letzten Wert; nur angezeigt, nichts gespeichert
export const GZ_OHNE_GRENZEN = saldo => `const echtGz = api, saldoGz = ${saldo}; api = async (m, p, b) => { const r = await echtGz(m, p, b); if (m !== "GET") return r;
      if (String(p).startsWith("/gleitzeit/verlauf")) return {...r, plus_min: 0, minus_min: 0, punkte: r.punkte.map((q, i, a) => ({...q, saldo_min: Math.round(saldoGz(i / Math.max(1, a.length - 1)))}))};
      return p === "/gleitzeit" ? {...r, konto_min: Math.round(saldoGz(1)), konto: gzSaldo(Math.round(saldoGz(1)))} : r; };
    await zeigen(); await __ruhig();`;
// Verläufe dazu: nur Plus wie am Gerät des Entwicklers (Ende +37:40), nur Minus (Ende −22:30), Plus und Minus gemischt (Ende −06:00)
export const GZ_NUR_PLUS = "t => 1800 + 460 * t + 90 * Math.sin(t * Math.PI * 3)", GZ_NUR_MINUS = "t => -(300 + 1050 * t + 60 * Math.sin(t * Math.PI * 3))",
  GZ_GEMISCHT = "t => 480 - 840 * t + 90 * Math.sin(t * Math.PI * 3)";
// Kein Text und keine Linie einer Grenze im Bild k (Klick-Skript, als Block)
export const GZ_KEINE_GRENZE = k => `{ const svg = ${k}; if (!svg) throw new Error("Bild des Gleitzeit-Verlaufs fehlt");
    if (svg.querySelector(".grenze, .grenze-text, .grenze-pfeil") || svg.textContent.includes("Grenze")) throw new Error("Grenze im Bild, obwohl keine eingetragen ist"); }`;
// Stempeluhr läuft seit 08:00 (im Ausgangspunkt ist sie aus) und wieder aus (STEMPEL_AUS stellt nur nach Kommen und Verwerfen den Ausgangspunkt her)
export const STEMPEL_AUS = `if (await __api("POST", "/stempel", {aktion: "verwerfen"}) !== 200) throw new Error("Stempeluhr lässt sich nicht verwerfen");`;
export const STEMPEL_LAEUFT = `await __api("POST", "/stempel", {aktion: "start", art: "ho", beginn: "08:00"}); await stempelLaden();`;
export const STEMPEL_START = `${STEMPEL_LAEUFT} await zeigen();`;   // Übersicht: auch die Karte des Tages zeigt die laufende Uhr (sonst „Noch nichts“ unter der Leiste)
// Quote-Karte live (Auftrag 14.12.2026, T2/T2b): Uhr seit 08:00 wie STEMPEL_LAEUFT. GET /quote/ampel kommt echt vom Dienst (feste Uhr der Prüfung),
// nur die Quote der Karten steht fest (window.__qlive: Anteil, Text, HO; HO null: vom Dienst), damit der Takt einen Wechsel zeigen kann. HO, Büro und
// Ist bleiben die des Dienstes und passen so zueinander (Befund Runde 2: feste HO zeigten im Jahr dieselbe Summe wie im Monat). Die letzte echte
// Antwort steht in window.__qlEcht.
export const QUOTE_LIVE = `${STEMPEL_LAEUFT} window.__qlive = [0.7777, "77,77 %", null]; const echtQL = api;
    api = async (m, p, b) => { const r = await echtQL(m, p, b); if (m !== "GET" || !String(p).startsWith("/quote/ampel") || !r) return r;
      window.__qlEcht = r; const [q, t, ho] = window.__qlive, fest = (k, s) => k && {...k, [s]: {...k[s], quote: q}, text: {...k.text, quote: t, ...(ho ? {ho} : {})}};
      return {...r, karte: fest(r.karte, "summe"), jahr: r.jahr && {...r.jahr, karte: fest(r.jahr.karte, "gesamt")}}; };
    await zeigen(); await __ruhig();`;
// Prüft nach QUOTE_LIVE die Karten unter wahl (Auswahl der Ringe, je Karte einer) und die Karte karte, deren HO hoEcht nennt (Ausdruck über
// window.__qlEcht): Ring und HO zeigen die Werte des Dienstes; der 60-s-Takt (quoteAmpelLaufend) stellt einen neuen Wert sofort um; ein zweiter Takt
// ohne Änderung schreibt nichts neu (dieselben Knoten); danach wie vorher fürs Bild.
export const QUOTE_LIVE_TAKT = (wahl, karte, hoEcht = "window.__qlEcht.karte.text.ho") => `{ const ringe = () => [...document.querySelectorAll("${wahl}")], k = () => document.querySelector("${karte}");
    const text = e => e?.innerText.replace(/[\\s\\u2060]+/g, " ") || "";   // geschützte Leerzeichen und U+2060 (Zahl und Einheit am Stück) wie Leerzeichen
    const zeigt = (t, ho) => ringe().length && ringe().every(r => text(r).includes(t)) && text(k()).includes(ho);
    if (!zeigt("77,77 %", ${hoEcht})) throw new Error("Quote-Karte ohne die Werte des Dienstes: " + ringe().map(text).join(" ; ") + " / " + text(k()));
    window.__qlive = [0.6543, "65,43 %", "98:76"]; await quoteAmpelLaufend(); await __ruhig();
    if (!zeigt("65,43 %", "98:76")) throw new Error("Der Takt stellt Ring, Prozent oder HO nicht um: " + k()?.innerText);
    const vorher = ringe(); await quoteAmpelLaufend(); await __ruhig();
    if (ringe().some((r, i) => r !== vorher[i])) throw new Error("Der Takt schreibt ohne Änderung neu");
    window.__qlive = [0.7777, "77,77 %", null]; await quoteAmpelLaufend(); await __ruhig();
    if (!zeigt("77,77 %", ${hoEcht})) throw new Error("Nach dem Takt nicht wieder die HO des Dienstes: " + text(k())); }`;
const PLAN_ABSTAND_TAGE = 14, PLAN_SUCHE_TAGE = 60;                // Zeitraum frühestens so viele Tage nach heute, gesucht höchstens so viele Tage
// Zeitraum der Planung (__plan = {von, bis}): die ersten drei Kalendertage frühestens PLAN_ABSTAND_TAGE nach heute der Prüf-Uhr, die alle Werktage
// ohne Feiertag und ohne Eintrag sind. Die App entscheidet selbst (POST /planung/vorschau schreibt nichts), sonst hinge die Vorschau an Demo-Tagen.
export const PLAN_ZEITRAUM = `const __plan = await (async () => { const h = new Date(); h.setHours(12, 0, 0, 0); h.setDate(h.getDate() + ${PLAN_ABSTAND_TAGE});
    const tag = d => iso(d.getFullYear(), d.getMonth() + 1, d.getDate());
    for (let i = 0; i < ${PLAN_SUCHE_TAGE}; i++, h.setDate(h.getDate() + 1)) { const e = new Date(h); e.setDate(e.getDate() + 2);
      const von = tag(h), bis = tag(e), v = await api("POST", "/planung/vorschau", {art: "urlaub", von, bis, angespart: 0});
      if (v.neu.length === 3 && !v.uebersprungen.length && !v.schon) return {von, bis}; }
    throw new Error("Kein freier Zeitraum für die Planung"); })();`;
// „Alle Vorschläge“ der Brückentage ab Werk zu (data-merken): vor jedem Zeichnen der Urlaub-Seite, auch im Rundgang, der nach einem Klick ohne
// Schreiben nicht frisch lädt (sonst bliebe die Liste nach dem Klick auf ihren Aufklapper offen und verschöbe die Klickziele)
// Planen-Blatt (Urlaub planen, Krank eintragen) ohne Bildlauf: Legende und „Tippe auf den ersten Tag.“ stehen über dem klebenden Fuß (Sichtung 13.12.2026:
// der Fuß verdeckte beides, zu sehen erst nach dem Rollen). Gemessen bei scrollTop 0 gegen die Oberkante von .blatt-fuss.
export const PLAN_UEBER_FUSS = `{ const __b = document.querySelector("#blatt-inh"); __b.scrollTop = 0; await __ruhig();
  const __f = __b.querySelector(".blatt-fuss").getBoundingClientRect().top;
  for (const __s of [".legende", "#pl-wahl"]) { const __e = __b.querySelector(__s); if (__e && __e.getBoundingClientRect().bottom > __f + 0.5)
    throw new Error(\`Planen-Blatt: \${__s} liegt \${Math.round(__e.getBoundingClientRect().bottom - __f)} px unter dem Fuß (Blatt \${__b.clientHeight}/\${__b.scrollHeight} px, Fuß \${Math.round(__b.querySelector(".blatt-fuss").offsetHeight)} px)\`); } }`;
export const BRUECKEN_ZU = `speicher.s("ho_bruecken_alle", "");`;
// Urlaub-Seite: Module (nur im Browser, die Demo sperrt Regel-Änderungen), Ansicht, Zeitraum der Planung, oben
export const URLAUB_START = ({aus = [], ansicht = "einfach"} = {}) => `${PLAN_ZEITRAUM} KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), ...${JSON.stringify(aus)}]}; seitenCacheLeeren(); navAnpassen();
  speicher.s("ho_urlaub_ansicht", "${ansicht}"); ${BRUECKEN_ZU} await zeigen(); await __ruhig();
  document.querySelectorAll("#inhalt details").forEach(x => x.open = false); scrollTo(0, 0);`;
// Antwort von GET /urlaub/<Jahr> ergänzt (nur angezeigt, nichts gespeichert)
export const URLAUB_ALS = mehr => `const echt = api; api = async (m, p, b) => m === "GET" && String(p).startsWith("/urlaub/") ? {...await echt(m, p, b), ...${JSON.stringify(mehr)}} : echt(m, p, b); await zeigen();`;
// Vorbedingungen im Dienst (Schalter vorher, nur außerhalb der Demo): Passwort für den Sync, einmal abgeglichen, automatisch an
export const PASSWORT = `if (await __api("POST", "/abgleich/passwort", {passwort: "${PW}"}) !== 200) throw new Error("Passwort lässt sich nicht setzen");`;
export const ABGEGLICHEN = `${PASSWORT} if (await __api("POST", "/abgleich/jetzt", {passwort: ""}) !== 200) throw new Error("Abgleich geht nicht");`;
export const EINGERICHTET = `${ABGEGLICHEN} if (await __api("PUT", "/abgleich", {auto: true}) !== 200) throw new Error("Automatik lässt sich nicht einschalten");`;
export const ROT_DATEN = `for (let t = 2; t <= 18; t++) { if (new Date(2026, 10, t).getDay() % 6 === 0) continue; if (await __api("PUT", "/tag", {datum: "2026-11-" + String(t).padStart(2, "0"), ho: "08:00", dst: "", art: "", notiz: ""}) !== 200) throw new Error("Rot-Daten: Tag " + t + " lässt sich nicht speichern"); }`;   // ein still verlorener Tag ergäbe falsche Bilder (so am 19.11.2026 unter Last)
// ---- Sonder-Kombinationen der Design-Prüfung (Runde 2.8, design.md 7.2): Glas aus, Bewegung, Druck, Kontrast. Nur Messung, keine Bilder.
// Hauptseiten, die diese Kombinationen je einmal laden (heute; nach dem Umbau der Reiter kommen deren Seiten dazu).
export const HAUPTSEITEN = ["start", "woche", "monat", "horest", "jahr", "urlaub", "krank", "export", "einstellungen", "hilfe"];
// Die 6 Akzentfarben (AKZENTE in darstellung.js, seit 25.11.2026; keine eigenen Farben mehr).
export const AKZENT_FARBEN = ["blau", "gruen", "orange", "rot", "violett", "graphit"];
const GLAS_UEBERGANG_MS = 250;                                  // Karten brauchen nach dem Umschalten bis ~200 ms, bis sie deckend sind
// Skript einer Sonder-Kombination (läuft in der Seite; window.__kombi setzt pruef_design.mjs aus der Kombination): misst im geforderten Zustand und gibt
// {funde: [[Ort, Art, Text], …]} zurück, Ort nennt Farbe oder Zustand. Jeder Fund einzeln, damit eine Ausnahme aus ERLAUBT nur ihn trifft (Fund D3, Runde 2.8).
// Ohne Sonderwunsch (kein Merkmal in __kombi) ist die Liste leer.
// Anfang beider Mess-Skripte: Fundliste, messe(Ort) trägt jede Messung von designMessen() einzeln ein, ringFokus() setzt den Fokus für rand3.
const MESS_ANFANG = `const funde = [];
  const messe = wo => { const m = designMessen(); for (const art in m) for (const t of art === "ueberlauf" ? ["Seite ragt " + m[art] + " px nach rechts"] : m[art]) funde.push([wo, art, t]); };
  const ringFokus = () => { const e = document.querySelector("#inhalt a[href], #inhalt button:not([disabled])"); if (e) e.focus(); };   // der Fokusring gehört zur Messung von rand3
`;
export const SONDER_LAUF = `const k = window.__kombi || {}, frames = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  ${MESS_ANFANG}  if (k.glasAus) { const altGlas = speicher.l("ho_glas", GLAS_VORGABE);   // Schalter Glaseffekt auf Aus wie in Einstellungen › Aussehen, danach zurück
    speicher.s("ho_glas", "aus"); darstellung();
    if (document.documentElement.dataset.glas !== "aus") funde.push(["Glas aus", "glas", "der Schalter Glaseffekt Aus schaltet das Glas nicht ab"]);
    await frames(); await new Promise(r => setTimeout(r, ${GLAS_UEBERGANG_MS}));   // Übergang der Karten (bei reduzierter Bewegung .01 ms, sonst bis ~200 ms) abwarten
    const weich = [...document.querySelectorAll("*")].filter(e => [getComputedStyle(e).backdropFilter, getComputedStyle(e).webkitBackdropFilter].some(w => w && w !== "none"));   // R1: auch Leisten, Kopfleiste, Blatt
    if (weich.length) funde.push(["Glas aus", "glas", "weiter weich: " + weich.slice(0, 5).map(e => e.id || e.className || e.tagName).join(", ")]);
    // Karten in einer Karte (Konten der Übersicht in ihrer Hülle) liegen auf deren deckendem Grund und haben gewollt keinen eigenen
    const durchsichtig = [...document.querySelectorAll("#inhalt .card")].filter(c => !c.parentElement.closest(".card") && designFarbe(getComputedStyle(c).backgroundColor)[3] < 1);
    if (durchsichtig.length) funde.push(["Glas aus", "glas", durchsichtig.length + " Karten sind nicht deckend (" + getComputedStyle(durchsichtig[0]).backgroundColor + ")"]);
    ringFokus(); messe("Glas aus"); speicher.s("ho_glas", altGlas); darstellung(); }
  if (k.bewegung) {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches !== (k.bewegung === "reduziert")) funde.push(["Bewegung", "bewegung", "das Gerät meldet nicht " + k.bewegung]);
    const l = document.querySelector(".kachel.klickbar .kachel-link");
    if (l) { l.focus(); await new Promise(r => setTimeout(r, 450)); const t = getComputedStyle(l.closest(".kachel.klickbar")).transform;
      if (k.bewegung === "reduziert" && t !== "none") funde.push(["Bewegung", "bewegung", "Kachel verschiebt sich trotz reduzierter Bewegung (" + t + ")"]);
      if (k.bewegung === "normal" && t === "none") funde.push(["Bewegung", "bewegung", "Kachel hebt sich bei Fokus nicht"]); } }
  if (k.druck) {
    if (!matchMedia("print").matches) funde.push(["Druck", "druck", "die Druckansicht ist nicht aktiv"]);
    messe("Druck"); for (const t of designMarken()) funde.push(["Druck", "marke3", t]);
    // Druckbild 30.11.2026: feste Leisten stehen auf jeder Seite über dem Inhalt, Umschalter sind auf Papier ohne Nutzen. Die Seitenzahl selbst misst nur printToPDF
    // (nicht in der Seite); sie ist mit fix-browser einmal belegt.
    const sichtbar = e => { const s = getComputedStyle(e); return s.display !== "none" && s.visibility !== "hidden" && e.getClientRects().length > 0; };
    for (const e of document.querySelectorAll("body *")) if (["fixed", "sticky"].includes(getComputedStyle(e).position) && sichtbar(e) && !e.matches("#blatt, [role=dialog]"))   // offener Dialog: wer dabei druckt, will ihn sehen
      funde.push(["Druck", "druckbild", "steht auf jeder Seite über dem Inhalt: " + (e.id ? "#" + e.id : e.className || e.tagName)]);
    for (const e of document.querySelectorAll("#inhalt .seg")) if (sichtbar(e)) funde.push(["Druck", "druckbild", "Umschalter auf dem Papier: " + e.className]); }
  if (k.hochkontrast) {   // D17: Bedeutungsträger bleiben im Windows-Kontrastmodus sichtbar und unterscheidbar; „Mehr Kontrast“ hebt die Token
    const fund = t => funde.push(["Hochkontrast", "hochkontrast", t]), sichtbar = e => e.getClientRects().length > 0;
    for (const m of ["(forced-colors: active)", "(prefers-contrast: more)"]) if (!matchMedia(m).matches) fund("das Gerät meldet nicht " + m);
    const wurzel = getComputedStyle(document.documentElement);
    if (wurzel.getPropertyValue("--tx-3").trim() !== wurzel.getPropertyValue("--tx-2").trim()) fund("--tx-3 bei mehr Kontrast nicht angehoben");
    const SYSTEMFARBEN = ["CanvasText", "Highlight", "GrayText"], IN_SYSTEMFARBE = [[".ring .fort", "stroke"], [".gz-verlauf .linie", "stroke"], [".gz-verlauf .grenze", "stroke"],
      [".balken i:not(.nix)", "backgroundColor"], [".balken .linie", "borderTopColor"], [".k-balken>i", "backgroundColor"]];
    // Probe über ein konstruiertes Stilblatt: Inline-Stile verbietet die CSP der App, und ohne forced-color-adjust:none wäre jede Farbe CanvasText
    const blatt = new CSSStyleSheet(); blatt.replaceSync(".__sf{forced-color-adjust:none}" + ["Canvas", ...SYSTEMFARBEN].map(n => ".__sf-" + n + "{color:" + n + "}").join(""));
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, blatt];
    const farbe = name => { const e = document.body.appendChild(document.createElement("i")); e.className = "__sf __sf-" + name; const w = getComputedStyle(e).color; e.remove(); return w; };
    const leinwand = farbe("Canvas"), systemfarben = SYSTEMFARBEN.map(farbe); document.adoptedStyleSheets = document.adoptedStyleSheets.filter(b => b !== blatt);
    const werte = (sel, eig) => [...document.querySelectorAll(sel)].filter(sichtbar).map(e => getComputedStyle(e)[eig]);
    // Nicht verschwinden reicht nicht: eine Autorfarbe (grüne Säule, Linie in der Bedienfarbe) überstünde die Prüfung sonst unbemerkt
    for (const [sel, eig] of IN_SYSTEMFARBE) for (const w of werte(sel, eig)) if (!systemfarben.includes(w)) fund(sel + " nicht in Systemfarbe (" + w + ")");
    for (const [sel, eig] of [[".ring .fort", "stroke"], [".gz-verlauf .linie", "stroke"], [".gz-verlauf .grenze", "stroke"], [".balken i:not(.nix)", "backgroundColor"], [".k-balken>i", "backgroundColor"]])
      for (const w of werte(sel, eig)) if (w === "none" || w === leinwand || /^rgba\\(.*,\\s*0\\)$/.test(w)) fund(sel + " verschwindet (" + w + ")");
    // Bahn des Rings: darf Canvas sein wie die Bahn der Fortschrittsbalken, braucht dann einen Rand (sonst ist ein leerer Ring ohne .fort nicht zu sehen)
    for (const e of [...document.querySelectorAll(".ring .bahn")].filter(sichtbar)) { const { stroke, filter } = getComputedStyle(e);
      if (stroke === "none" || /^rgba\\(.*,\\s*0\\)$/.test(stroke)) fund(".ring .bahn verschwindet (" + stroke + ")");
      if (!/drop-shadow/.test(filter)) fund("Ring: Bahn ohne Rand (leer nicht zu sehen)"); }
    const [fort] = werte(".ring .fort", "stroke"), [bahn] = werte(".ring .bahn", "stroke");
    if (fort && fort === bahn) fund("Ring: Fortschritt und Bahn in derselben Farbe (" + fort + ")");
    // Fortschritt gegen seine Bahn mindestens 3:1 (WCAG 1.4.11), bei Ring und Fortschrittsbalken; sonst sieht man den Stand nicht
    const leuchte = w => { const [r, g, b] = w.match(/[\\d.]+/g).slice(0, 3).map(x => { const c = x / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
    const kontrast = (a, b) => { const [l1, l2] = [a, b].map(leuchte); return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); };
    for (const b of [...document.querySelectorAll(".k-balken")].filter(sichtbar)) { const i = b.querySelector("i"); if (!i) continue;
      const wert = kontrast(getComputedStyle(i).backgroundColor, getComputedStyle(b).backgroundColor);
      if (wert < 3) fund("Fortschrittsbalken: Füllung gegen Bahn nur " + wert.toFixed(2) + ":1");
      if (getComputedStyle(b).boxShadow === "none") fund("Fortschrittsbalken: Bahn ohne Rand (leer nicht zu sehen)"); }
    const ring = document.querySelector(".ring"), bogen = ring?.querySelector(".fort");   // Ampel einmal umschalten: über der Grenze (rot) muss anders aussehen
    // erst nach zwei Frames lesen: .ring .fort hat einen Übergang auf stroke, sofort gelesen stünde noch die alte Farbe da
    if (bogen) { const vorher = getComputedStyle(bogen).stroke; ring.classList.toggle("rot"); await frames(); const nachher = getComputedStyle(bogen).stroke; ring.classList.toggle("rot"); await frames();
      if (vorher === nachher) fund("Ring: über der Grenze und im Rahmen in derselben Farbe (" + vorher + ")");
      const bahnRing = getComputedStyle(ring.querySelector(".bahn")).stroke, rot = ring.classList.contains("rot");
      for (const [w, lage] of [[vorher, rot ? "über der Grenze" : "im Rahmen"], [nachher, rot ? "im Rahmen" : "über der Grenze"]]) {
        if (!/\\d/.test(w) || !/\\d/.test(bahnRing)) { fund("Ring " + lage + ": Farbe nicht messbar (" + w + " gegen " + bahnRing + ")"); continue; }
        const wert = kontrast(w, bahnRing); if (wert < 3) fund("Ring " + lage + ": Fortschritt gegen Bahn nur " + wert.toFixed(2) + ":1"); } }
    // Fokus auf dem gewählten Eintrag der Leiste: Sein Umriss allein unterscheidet sich kaum vom Umriss „gewählt“, die Fläche muss wechseln (3:1)
    const gewaehlt = [...document.querySelectorAll("#nav a[aria-current=page], #seitennav a[aria-current=page]")].find(sichtbar);
    if (!gewaehlt) { if (sichtbar(document.querySelector("#seitennav"))) fund("kein gewählter Eintrag der Navigation"); }   // am Handy stehen Einstellungen, Export und Hilfe nur im Menü
    else if (blattOffen()) { /* hinter einem offenen Blatt nimmt die Leiste keinen Fokus an */ }
    else { const grund = () => { const w = getComputedStyle(gewaehlt).backgroundColor; return /^rgba\\(.*,\\s*0\\)$/.test(w) ? leinwand : w; }, ohne = grund();
      gewaehlt.focus({focusVisible: true}); await frames(); const wert = kontrast(ohne, grund()); gewaehlt.blur();
      if (wert < 3) fund("Navigation: Fokus auf dem gewählten Eintrag nur " + wert.toFixed(2) + ":1 gegen ohne Fokus"); }
    for (const sel of ['.kz[class*=" t-"]', ".prognose", ".demo-band"]) for (const e of document.querySelectorAll(sel))
      if (sichtbar(e) && getComputedStyle(e).borderTopStyle !== "solid") fund(sel + " ohne Rand (Fläche fällt im Kontrastmodus weg)"); }
  if (k.mehrKontrast) {   // D17: „Mehr Kontrast“ allein hebt Linien, Knopfrand und dritte Schrift; Vergleich mit denselben Token bei abgeschaltetem Block
    const fund = t => funde.push(["Mehr Kontrast", "mehr-kontrast", t]), MEHR_KONTRAST_TOKEN = ["--line", "--knopf-rand", "--tx-3"];
    if (!matchMedia("(prefers-contrast: more)").matches || matchMedia("(forced-colors: active)").matches) fund("das Gerät meldet nicht nur prefers-contrast: more");
    const regelnVon = b => { try { return [...b.cssRules]; } catch (_) { return []; } };   // fremde Stilblätter geben ihre Regeln nicht heraus
    const bloecke = [...document.styleSheets].flatMap(regelnVon).filter(r => r.media && r.conditionText.replaceAll(" ", "").includes("prefers-contrast:more"));
    const lesen = () => { const w = getComputedStyle(document.documentElement); return MEHR_KONTRAST_TOKEN.map(t => w.getPropertyValue(t).trim()); };
    if (!bloecke.length) fund("kein Block für prefers-contrast: more");
    const mit = lesen(), vorher = bloecke.map(r => r.media.mediaText); bloecke.forEach(r => { r.media.mediaText = "not all"; });
    const ohne = lesen(); bloecke.forEach((r, i) => { r.media.mediaText = vorher[i]; });
    MEHR_KONTRAST_TOKEN.forEach((t, i) => { if (mit[i] === ohne[i]) fund(t + " bei mehr Kontrast nicht angehoben (" + mit[i] + ")"); }); }
  await __ruhig(); return {funde};`;
// Zustand einer Hauptseite für die Sonder-Kombinationen; läuft nur dort (Schalter sonder), nie in den gewöhnlichen Kombinationen.
export const SONDER_ZUSTAND = seite => [`${seite}/kombi`, seite, SONDER_LAUF, {sonder: true}];
// Hintergründe der App (HINTERGRUENDE in darstellung.js), die Vorgabe zuerst (Aurora seit 03.12.2026). Geprüft wird seit 10.12.2026 nur die Vorgabe.
export const HINTERGRUENDE = ["aurora", "verlauf", "uni"];
// Kanten auf ganzen Pixeln zur Laufzeit (Regel des Entwicklers 02.12.2026, statisch: tests/test_design_ganze_pixel.py): Kopf, Leisten, Glas-Flächen, Karten, Fußzeile, Dialoge.
const KANTEN_TEILE = ["#huelle > header", "#seite", "#nav", ".kopfleiste", "#zu-heute", "#menue", ".jahr", "#fab", "#inhalt .card", ".fuss", "#blatt", "dialog[open]", "[role=dialog]", "[role=alertdialog]"];   // Blatt und Rückfrage: Rolle in blatt.js
const KANTEN_SEITEN = ["left", "right", "top", "bottom", "width", "height"];              // wie KANTEN in test_design_ganze_pixel.py
const KANTEN_TOLERANZ = 0.01;                                         // px: Rauschen der Layout-Einheiten
// Mess-Skript: meldet je Teil mit einer Kante abseits ganzer Pixel einen Fund „kante“ (Zahl und erstes Beispiel).
const KANTEN_MESSEN = `for (const teil of ${JSON.stringify(KANTEN_TEILE)}) {
    const halb = [...document.querySelectorAll(teil)].map(e => e.getBoundingClientRect()).filter(b => b.width > 0 && b.height > 0)
      .map(b => ${JSON.stringify(KANTEN_SEITEN)}.filter(s => Math.abs(b[s] - Math.round(b[s])) > ${KANTEN_TOLERANZ}).map(s => s + " " + b[s].toFixed(2))).filter(x => x.length);
    if (halb.length) funde.push(["Kanten", "kante", teil + ": " + halb.length + "-mal nicht auf ganzen Pixeln (" + halb[0].join(", ") + ")"]); }
`;
// Glas aus wie in Einstellungen › Aussehen, wenn die Kombination es verlangt (window.__kombi.glasAus); der Zwilling läuft ohne SONDER_LAUF.
const GLAS_AUS_SETZEN = `const glasAus = !!window.__kombi?.glasAus, glasAlt = speicher.l("ho_glas", GLAS_VORGABE);
  if (glasAus) { speicher.s("ho_glas", "aus"); darstellung(); await __ruhig(); await new Promise(r => setTimeout(r, ${GLAS_UEBERGANG_MS}));
    if (document.documentElement.dataset.glas !== "aus") throw new Error("Glas aus nicht gesetzt"); }
`;
// Mess-Skript des Kanten-Zwillings: Glas aus nach der Kombination (GLAS_AUS_SETZEN), Kanten messen, Glas zurück. Fokus bleibt, wo der Zustand ihn ließ.
const KANTEN_SKRIPT = `const funde = [];
  ${GLAS_AUS_SETZEN}${KANTEN_MESSEN}  if (glasAus) { speicher.s("ho_glas", glasAlt); darstellung(); await __ruhig(); await new Promise(r => setTimeout(r, ${GLAS_UEBERGANG_MS})); }
  return {funde};`;
// Zwilling eines Zustands für Sonder-Kombinationen (name: Zusatz im Namen; kombi: Muster der Kombinationen): stellt den Zustand her (Dialog offen,
// Band sichtbar) und misst ihn mit messen.
// Das Skript des Zustands läuft in einer eigenen Funktion, seine Namen stoßen nicht mit den Mess-Namen zusammen; gibt es etwas zurück („entfaellt“), endet der Zwilling damit.
const zwilling = (zusatz, messen, kombi) => ([name, seite, skript, schalter = {}]) => [`${name}/${zusatz}`, seite,
  `const __zustand = await (async () => {
${skript}
})(); if (__zustand) return __zustand;
${messen}`, {...schalter, sonder: true, kombi}];
// Kombinationen der Kanten-Zwillinge: je Design mit Glas (bewegung-reduziert ist sonst die gewöhnliche Darstellung) und mit Glas aus.
export const KANTEN_KOMBIS = /-(glas-aus|bewegung-reduziert)-/;
// Zwilling „<Zustand>/kanten“ (vorher Teil der Hintergrund-Zwillinge, seit 10.12.2026 ohne Hintergründe und Akzente): Kanten auf ganzen Pixeln.
export const KANTEN_ZWILLING = zwilling("kanten", KANTEN_SKRIPT, KANTEN_KOMBIS);
// ---- Glas-Kontrast (Fund G1, 14.12.2026): Inhalt hinter einer festen, durchscheinenden Fläche; nur Messung (Schalter glas, glasMessen in
// pruef_design.mjs, Befundart „glas-kontrast“), ohne Bild, in einer Handy-Kombination mit Glas.
export const GLAS_KOMBI = /^handy-375-bewegung-reduziert-/;
// Zustand name der Seite seite: rollt das Element inhalt (JS-Ausdruck) mittig hinter das Element leiste (JS-Ausdruck, darf inhalt nutzen) und prüft,
// dass es die Höhe der Leiste ganz abdeckt; was: Name für die Fehlermeldung.
export const GLAS_DAHINTER = (name, seite, inhalt, leiste, was) => [name, seite, `await __ruhig(); const inhalt = ${inhalt}, leiste = inhalt && ${leiste};
    if (!leiste) throw new Error("${was} fehlt"); const mitte = r => (r.top + r.bottom) / 2;
    scrollBy(0, mitte(inhalt.getBoundingClientRect()) - mitte(leiste.getBoundingClientRect()));
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const i = inhalt.getBoundingClientRect(), l = leiste.getBoundingClientRect();
    if (i.top > l.top || i.bottom < l.bottom) throw new Error("${was}: Inhalt liegt nicht hinter der Leiste");`, {sonder: true, kombi: GLAS_KOMBI, glas: true}];
// ---- Messwert „Hintergrund im ersten Bildschirm erkennbar“ (Auftrag 05.12.2026): größter Farbabstand zweier von 9 Punkten des ersten Bildschirms,
// Inhalt unsichtbar (pruef_design.mjs, erkennbarMessen). Grenzwert 8 (Entscheidung der Leitung 06.12.2026) nach der Messung des Teams Verlauf
// (doku/verlauf-0512-nachher.md): Graphit hell ΔE 8 bis 10, alle anderen Akzente ab 14; darunter wirkt der Hintergrund flach. Gemessen wird wie
// dort an 9 Punkten: Der frühere Abstand oberer gegen unteren Streifen mittelte bei Aurora die Flecken links weg (Graphit 2 bis 5), die Grenze
// hätte so nicht zur Zahl gepasst.
export const ERKENNBAR_GRENZE = 8;                               // ΔE (CIE76) mindestens
export const ERKENNBAR_BEWERTET = ["aurora", "verlauf"];         // Uni ist mit Absicht flach und wird nur gemessen
export const ERKENNBAR_PUNKTE = [0.03, 0.5, 0.97];               // Anteile der Breite und Höhe: 9 Punkte wie beim Team Verlauf
export const ERKENNBAR_FLECK = 0.02;                             // Anteil der Breite und Höhe je Messfleck um den Punkt (gemittelt gegen JPEG-Rauschen)
// Kombinationen der Messung: je Design in der gewöhnlichen Darstellung (Bewegung reduziert stellt die Prüfung ohnehin ein), seit 10.12.2026 nur Standard.
export const ERKENNBAR_KOMBI = /-bewegung-reduziert-/;
// Zustand der Messung auf einer Seite: nur in ERKENNBAR_KOMBI, Schalter erkennbar.
export const ERKENNBAR_ZUSTAND = seite => [`${seite}/hintergrund-erkennbar`, seite, "", {sonder: true, kombi: ERKENNBAR_KOMBI, erkennbar: true}];
// Farbabstand ΔE (CIE76) zweier sRGB-Farben [r, g, b] (0–255), über CIE-Lab mit Weißpunkt D65. Läuft auch in der Seite (als Text eingesetzt).
export function farbAbstand(a, b) {
  const lab = ([r, g, bl]) => {
    const lin = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }, [R, G, B] = [r, g, bl].map(lin);
    const xyz = [(0.4124 * R + 0.3576 * G + 0.1805 * B) / 0.95047, 0.2126 * R + 0.7152 * G + 0.0722 * B, (0.0193 * R + 0.1192 * G + 0.9505 * B) / 1.08883];
    const [x, y, z] = xyz.map(t => t > 216 / 24389 ? Math.cbrt(t) : (24389 / 27 * t + 16) / 116);
    return [116 * y - 16, 500 * (x - y), 200 * (y - z)];
  };
  const [p, q] = [lab(a), lab(b)];
  return Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
}
