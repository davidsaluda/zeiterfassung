// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Gemeinsame Bausteine der Zustände der Design-Prüfung (Prüfwerkzeug, gehört nicht zur App): Seiten, fester Tag, Vorbedingungen im Dienst und
// Teile von Klick-Skripten, die mehrere Seiten oder pruef_design.mjs selbst brauchen. Die Zustände stehen je Seite in zustaende/<Seite>.mjs.
export const FEST = "2026-11-18";                                   // derselbe Tag wie FEST in pruef_design.py
export const SEITEN = ["start", "tag", "woche", "monat", "horest", "jahr", "urlaub", "krank", "sondertage", "monatsnachweis", "export", "steuer", "sicherung", "sync", "einstellungen", "hilfe"];   // Urlaubsplanung und Aussehen sind Abschnitte (18.11.2026)
export const PW = "pruef-passwort-1";
// Hinter dem Anmeldedienst: Liste „Meine Geräte“ ohne echten Anmeldedienst
// Zwei angemeldete Geräte (Antwort von GET pfoertner/geraete), auch für die Admin-Zustände, in denen die Person „2 Geräte“ hat
export const ZWEI_GERAETE = `[{id: "g1", name: "Windows Arbeitsrechner", seit: "2026-11-18"}, {id: "g2", name: "Android Pixel mit einem sehr langen Gerätenamen zum Umbrechen", seit: "2026-11-02"}]`;
export const GERAETE_STUB = (liste = ZWEI_GERAETE) =>
  `const holen = fetch; window.fetch = (u, o) => String(u).startsWith("pfoertner/geraete") ? Promise.resolve(new Response(JSON.stringify({geraete: ${liste}}), {status: 200})) : holen(u, o); `;
// Seite „Sync“, als liefe sie in einer anderen Fassung (Desktop, Android) mit eigenem Server: nur die Antwort von GET /abgleich wird ergänzt, nichts wird gespeichert
export const SYNC_ALS = mehr => `const echt = api; api = async (m, p, b) => m === "GET" && p === "/abgleich" ? {...await echt(m, p, b), ...${JSON.stringify(mehr)}} : echt(m, p, b); await zeigen();`;   // zeigen() zeichnet über syncKarte auch die Wolke
// Karte „Zu tun“ auf der Übersicht mit vorgetäuschter Antwort von GET /zutun (nur angezeigt, nichts gespeichert)
export const ZUTUN_ALS = liste => `const echt = api; api = (m, p, b) => m === "GET" && String(p).startsWith("/zutun") ? Promise.resolve({eintraege: ${JSON.stringify(liste)}}) : echt(m, p, b); await zeigen();`;
// Stempeluhr läuft seit 08:00 (im Ausgangspunkt ist sie aus) und wieder aus (STEMPEL_AUS stellt nur nach Kommen und Verwerfen den Ausgangspunkt her)
export const STEMPEL_AUS = `if (await __api("POST", "/stempel", {aktion: "verwerfen"}) !== 200) throw new Error("Stempeluhr lässt sich nicht verwerfen");`;
export const STEMPEL_LAEUFT = `await __api("POST", "/stempel", {aktion: "start", art: "ho", beginn: "08:00"}); await stempelLaden();`;
export const STEMPEL_START = `${STEMPEL_LAEUFT} await zeigen();`;   // Übersicht: auch die Karte des Tages zeigt die laufende Uhr (sonst „Noch nichts“ unter der Leiste)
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
export const BRUECKEN_ZU = `speicher.s("ho_bruecken_alle", "");`;
// Urlaub-Seite: Module (nur im Browser, die Demo sperrt Regel-Änderungen), Ansicht, Zeitraum der Planung, oben
export const URLAUB_START = ({aus = [], ansicht = "einfach"} = {}) => `${PLAN_ZEITRAUM} KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), ...${JSON.stringify(aus)}]}; seitenCacheLeeren(); navAnpassen();
  speicher.s("ho_urlaub_ansicht", "${ansicht}"); ${BRUECKEN_ZU} await zeigen(); await __ruhig();
  if (document.querySelector("#pl-von")) { __f("#pl-von", __plan.von); __f("#pl-bis", __plan.von); await __ruhig(); }
  document.querySelectorAll("#inhalt details").forEach(x => x.open = false); scrollTo(0, 0);`;
// Antwort von GET /urlaub/<Jahr> ergänzt (nur angezeigt, nichts gespeichert)
export const URLAUB_ALS = mehr => `const echt = api; api = async (m, p, b) => m === "GET" && String(p).startsWith("/urlaub/") ? {...await echt(m, p, b), ...${JSON.stringify(mehr)}} : echt(m, p, b); await zeigen();`;
// Vorbedingungen im Dienst (Schalter vorher, nur außerhalb der Demo): Passwort für den Sync, einmal abgeglichen, automatisch an
export const PASSWORT = `if (await __api("POST", "/abgleich/passwort", {passwort: "${PW}"}) !== 200) throw new Error("Passwort lässt sich nicht setzen");`;
export const ABGEGLICHEN = `${PASSWORT} if (await __api("POST", "/abgleich/jetzt", {passwort: ""}) !== 200) throw new Error("Abgleich geht nicht");`;
export const EINGERICHTET = `${ABGEGLICHEN} if (await __api("PUT", "/abgleich", {auto: true}) !== 200) throw new Error("Automatik lässt sich nicht einschalten");`;
export const ROT_DATEN = `for (let t = 2; t <= 18; t++) { if (new Date(2026, 10, t).getDay() % 6 === 0) continue; if (await __api("PUT", "/tag", {datum: "2026-11-" + String(t).padStart(2, "0"), ho: "08:00", dst: "", art: "", notiz: ""}) !== 200) throw new Error("Rot-Daten: Tag " + t + " lässt sich nicht speichern"); }`;   // ein still verlorener Tag ergäbe falsche Bilder (so am 19.11.2026 unter Last)
// ---- Sonder-Kombinationen der Design-Prüfung (Runde 2.8, design.md 7.2): Akzentfarben, Glas aus, Bewegung, Druck. Nur Messung, keine Bilder.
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
    const durchsichtig = [...document.querySelectorAll("#inhalt .card")].filter(c => designFarbe(getComputedStyle(c).backgroundColor)[3] < 1);
    if (durchsichtig.length) funde.push(["Glas aus", "glas", durchsichtig.length + " Karten sind nicht deckend (" + getComputedStyle(durchsichtig[0]).backgroundColor + ")"]);
    ringFokus(); messe("Glas aus"); speicher.s("ho_glas", altGlas); darstellung(); }
  if (k.akzente) { const alt = speicher.l("ho_akzent", "blau");
    for (const f of ${JSON.stringify(AKZENT_FARBEN)}) { speicher.s("ho_akzent", f); darstellung(); seitenCacheLeeren(); await zeigen(); await __ruhig(); ringFokus(); messe("Akzent " + f); }
    speicher.s("ho_akzent", alt); }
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
  await __ruhig(); return {funde};`;
// Zustand einer Hauptseite für die Sonder-Kombinationen; läuft nur dort (Schalter sonder), nie in den gewöhnlichen Kombinationen.
export const SONDER_ZUSTAND = seite => [`${seite}/kombi`, seite, SONDER_LAUF, {sonder: true}];
// Klick-Skript: wählt den Hintergrund h auf dem Gerät (ho_hintergrund) und bricht ab, wenn data-hintergrund danach nicht stimmt.
const HINTERGRUND_SETZEN = h => `speicher.s("ho_hintergrund", "${h}"); darstellung(); await __ruhig();
  if (document.documentElement.dataset.hintergrund !== "${h}") throw new Error("Hintergrund ${h} nicht gesetzt");`;
// Hintergründe außer der Vorgabe Aurora (26.11.2026, Einstellungen › Aussehen) auf einer Seite: je Hintergrund ein Zustand mit Bild und Kontrast-Messung.
export const HINTERGRUND_ZUSTAENDE = seite => ["verlauf", "uni"].map(h => [`${seite}/hintergrund-${h}`, seite, HINTERGRUND_SETZEN(h)]);
// Dieselben Hintergründe in den Sonder-Kombinationen (nur Messung, Grund der Kontrast-Messung bleibt --bg-schlimm): 6 Akzente, Glas aus, Bewegung, Druck.
export const HINTERGRUND_SONDER = seite => HINTERGRUND_ZUSTAENDE(seite).map(([name, s, skript]) => [`${name}/kombi`, s, `${skript}
${SONDER_LAUF}`, {sonder: true}]);
// Hintergründe der App (HINTERGRUENDE in darstellung.js), die Vorgabe zuerst (Aurora seit 03.12.2026).
export const HINTERGRUENDE = ["aurora", "verlauf", "uni"];
// Arten, die der Hintergrund-Zwilling meldet: Farben (Schrift, Bedienelemente) und Kanten (KANTEN_MESSEN, einmal je Zwilling); übriges Layout misst der Zustand
// selbst schon, sonst stünde es 18-mal da.
export const HINTERGRUND_ARTEN = ["kontrast", "rand3", "kante"];
// Kanten auf ganzen Pixeln zur Laufzeit (Regel des Entwicklers 02.12.2026, statisch: tests/test_design_ganze_pixel.py): Kopf, Leisten, Glas-Flächen, Karten, Dialoge.
const KANTEN_TEILE = ["#huelle > header", "#seite", "#nav", ".kopfleiste", "#zu-heute", "#menue", "#schnell", ".jahr", "#fab", "#inhalt .card", "#blatt", "dialog[open]", "[role=dialog]", "[role=alertdialog]"];   // Blatt und Rückfrage: Rolle in blatt.js
const KANTEN_SEITEN = ["left", "right", "top", "width"];              // wie KANTEN in test_design_ganze_pixel.py
const KANTEN_TOLERANZ = 0.01;                                         // px: Rauschen der Layout-Einheiten
// Mess-Skript: meldet je Teil mit einer Kante abseits ganzer Pixel einen Fund „kante“ (Zahl und erstes Beispiel). Geometrie hängt nicht an Akzent und
// Hintergrund, darum einmal je Zwilling.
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
// Mess-Skript der Zwillinge: je Hintergrund (null: der eingestellte bleibt) und Akzentfarbe nur darstellung() und messen, ohne Neuzeichnen
// (die Farben sind CSS-Variablen; zeigen() schlösse einen Dialog). arten: nur diese Fund-Arten melden (null: alle).
// Fokus bleibt, wo der Zustand ihn ließ (ringFokus setzte ihn hinter das Blatt und schlösse es); bricht ab, wenn ein Dialog beim Umfärben zugeht.
// mitGlasUndKanten: Glas aus nach der Kombination (GLAS_AUS_SETZEN) und Kanten einmal messen (KANTEN_MESSEN), danach Glas zurück.
// Am Ende neu zeichnen: die anschließende volle Messung (messen in pruef_design.mjs) sieht so den Ausgangszustand, nicht den letzten Hintergrund und Akzent.
const akzentMessen = (hintergruende = [null], arten = null, mitGlasUndKanten = false) => `${MESS_ANFANG}  ${mitGlasUndKanten ? GLAS_AUS_SETZEN + KANTEN_MESSEN : ""}const alt = speicher.l("ho_akzent", "blau"), altGrund = speicher.l("ho_hintergrund", "${HINTERGRUENDE[0]}");
  const dialoge = () => document.querySelectorAll("dialog[open], [role=dialog], [aria-modal=true]").length, offen = dialoge(), arten = ${JSON.stringify(arten)};
  for (const h of ${JSON.stringify(hintergruende)}) {
    if (h) speicher.s("ho_hintergrund", h);
    for (const f of ${JSON.stringify(AKZENT_FARBEN)}) { speicher.s("ho_akzent", f); darstellung(); await __ruhig();
      if (h && (document.documentElement.dataset.hintergrund || "${HINTERGRUENDE[0]}") !== h) throw new Error("Hintergrund " + h + " nicht gesetzt");
      messe((h ? h + " " : "") + "Akzent " + f);
      if (dialoge() !== offen) throw new Error("Dialog beim Umfärben zu (" + f + ")"); } }
  speicher.s("ho_akzent", alt);${hintergruende[0] ? ' speicher.s("ho_hintergrund", altGrund);' : ""}${mitGlasUndKanten ? ' if (glasAus) speicher.s("ho_glas", glasAlt);' : ""}
  darstellung(); await __ruhig();${mitGlasUndKanten ? ` if (glasAus) await new Promise(r => setTimeout(r, ${GLAS_UEBERGANG_MS}));` : ""}
  return {funde: arten ? funde.filter(x => arten.includes(x[1])) : funde};`;
// Zwilling eines Zustands für die Akzente-Kombinationen (name: Zusatz im Namen; kombi: Muster der Kombinationen): stellt den Zustand her (Dialog offen,
// Band sichtbar) und misst ihn mit messen.
// Das Skript des Zustands läuft in einer eigenen Funktion, seine Namen stoßen nicht mit den Mess-Namen zusammen; gibt es etwas zurück („entfaellt“), endet der Zwilling damit.
const zwilling = (zusatz, messen, kombi = /-akzente-/) => ([name, seite, skript, schalter = {}]) => [`${name}/${zusatz}`, seite,
  `const __zustand = await (async () => {
${skript}
})(); if (__zustand) return __zustand;
${messen}`, {...schalter, sonder: true, kombi}];
// Debugging 29.11. designabdeckung: Zwilling „<Zustand>/akzente“, misst in allen 6 Akzentfarben auf dem eingestellten Hintergrund.
export const AKZENT_ZWILLING = zwilling("akzente", akzentMessen());
// Auftrag 05.12.2026: Zwilling „<Zustand>/hintergruende“, misst jede Akzentfarbe auf jedem Hintergrund (Hell/Dunkel und Breite geben die Akzente-Kombinationen)
// und einmal die Kanten. Ein Mess-Skript für beide Hintergrund-Zwillinge.
export const HINTERGRUND_MESSEN = akzentMessen(HINTERGRUENDE, HINTERGRUND_ARTEN, true);
export const HINTERGRUND_ZWILLING = zwilling("hintergruende", HINTERGRUND_MESSEN);
// Nacharbeit 06.12.2026: derselbe Zwilling auch in den Glas-aus-Kombinationen (Glas aus ändert die Flächenfarben); nur für wenige Vertreter (Laufzeit).
export const HINTERGRUND_ZWILLING_GLAS = zwilling("hintergruende", HINTERGRUND_MESSEN, /-(akzente|glas-aus)-/);
// ---- Messwert „Hintergrund im ersten Bildschirm erkennbar“ (Auftrag 05.12.2026): größter Farbabstand zweier von 9 Punkten des ersten Bildschirms,
// Inhalt unsichtbar (pruef_design.mjs, erkennbarMessen). Grenzwert 8 (Entscheidung der Leitung 06.12.2026) nach der Messung des Teams Verlauf
// (doku/verlauf-0512-nachher.md): Graphit hell ΔE 8 bis 10, alle anderen Akzente ab 14; darunter wirkt der Hintergrund flach. Gemessen wird wie
// dort an 9 Punkten: Der frühere Abstand oberer gegen unteren Streifen mittelte bei Aurora die Flecken links weg (Graphit 2 bis 5), die Grenze
// hätte so nicht zur Zahl gepasst.
export const ERKENNBAR_GRENZE = 8;                               // ΔE (CIE76) mindestens
export const ERKENNBAR_BEWERTET = ["aurora", "verlauf"];         // Uni ist mit Absicht flach und wird nur gemessen
export const ERKENNBAR_PUNKTE = [0.03, 0.5, 0.97];               // Anteile der Breite und Höhe: 9 Punkte wie beim Team Verlauf
export const ERKENNBAR_FLECK = 0.02;                             // Anteil der Breite und Höhe je Messfleck um den Punkt (gemittelt gegen JPEG-Rauschen)
// Zustand der Messung auf einer Seite: nur in den Akzente-Kombinationen (Hell/Dunkel, Handy und Rechner), Schalter erkennbar.
export const ERKENNBAR_ZUSTAND = seite => [`${seite}/hintergrund-erkennbar`, seite, "", {sonder: true, kombi: /-akzente-/, erkennbar: true}];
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
