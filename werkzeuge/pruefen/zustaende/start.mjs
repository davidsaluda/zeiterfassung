// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite start (Live-Stand) für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {EINGERICHTET, GZ_GEMISCHT, GZ_KEINE_GRENZE, GZ_NUR_MINUS, GZ_NUR_PLUS, GZ_OHNE_GRENZEN, QUOTE_LIVE, QUOTE_LIVE_TAKT, ROT_DATEN, SONDER_ZUSTAND, STEMPEL_AUS, STEMPEL_LAEUFT, STEMPEL_START, SYNC_ALS, ZUTUN_ALS} from "./gemeinsam.mjs";
import {AMPEL_GELB_UEBER, AMPEL_ROT_URLAUB, QUOTE_ALS, QUOTE_ZWEI} from "./monat.mjs";

const RELEASE_SEITE = "https://github.com/davidsaluda/zeiterfassung-app/releases/latest";   // wie update.RELEASE_SEITE: nur als Link angezeigt
const WINDOWS_DATEI = RELEASE_SEITE + "/download/Zeiterfassung-Windows.zip";                  // wie update.DOWNLOAD["desktop"]: Ziel von „Jetzt aktualisieren“
const SERVER_DATEI = RELEASE_SEITE + "/download/Zeiterfassung-Server-Docker.zip";              // wie update.DOWNLOAD["server"] (nur Admins)
// Pille des aktiven Eintrags gegen den Leistengrund (Leuchtdichte, WCAG-Formel, über --bg-schlimm gerechnet). Dunkel ist die Rechnung zu günstig: Das Glas
// sättigt den Verlauf zusätzlich, mit 1,39 war die Pille im Bild kaum zu sehen; gemessen jetzt mindestens 1,78, Grenze 1,6. Hell mindestens 1,28 (Orange:
// heller Ton nah am weißen Glas, dort trägt vor allem der Farbton); mehr Tönung drückte die blaue Schrift unter 4,5:1, Grenze 1,25.
const PILLE_ABHEBUNG = {dunkel: 1.6, hell: 1.25};
// Live-Zeichen im Kopf (Auftrag Z4, 14.12.2026): Punkt „zählt live mit“ neben dem Titel der Übersicht, solange die Uhr seit heute läuft. Prüft Text, Vorlesetext ohne
// aria-live, ganze Pixel, Ruhe bei reduzierter Bewegung (die Prüfung stellt sie immer ein), Kontrast (Text 4,5:1, Punkt 3:1 gegen den Grund) und die Lage rechts
// vom Titel in dessen Zeile (bei großer Schrift darf er unter den Titel rutschen, nur nicht aus dem Kopf ragen).
const LIVE_PUNKT_PRUEFEN = `const p = document.querySelector("#live-punkt"), t = document.querySelector("#titel");
    if (!p || p.hidden || !p.offsetWidth) throw new Error("Punkt „zählt live mit“ fehlt bei laufender Uhr");
    if (p.closest("[aria-live], [role=status]")) throw new Error("Punkt „zählt live mit“ in einer Live-Region");
    if (!p.querySelector(".sr")?.textContent.includes("Werte laufen mit der Uhr mit")) throw new Error("Vorlesetext des Punkts fehlt");
    if (!p.textContent.includes("zählt live mit")) throw new Error("Text „zählt live mit“ fehlt");
    const i = p.querySelector("i"), ib = i.getBoundingClientRect(), pb = p.getBoundingClientRect(), tb = t.getBoundingClientRect();
    const kb = [...document.querySelectorAll("#huelle > header, .kopfleiste")].map(e => e.getBoundingClientRect()).find(b => b.width > 0);   // am Handy ist der Kopf display:contents, die Leiste trägt
    for (const v of [ib.left, ib.top, ib.width, ib.height]) if (Math.abs(v - Math.round(v)) > 0.01) throw new Error("Punkt auf halben Pixeln: " + [ib.left, ib.top, ib.width, ib.height]);
    if (getComputedStyle(i).animationIterationCount !== "1") throw new Error("Punkt pulsiert trotz reduzierter Bewegung");
    if (pb.right > kb.right + 0.5 || pb.left < kb.left - 0.5) throw new Error(\`Punkt ragt aus dem Kopf: \${Math.round(pb.left)}–\${Math.round(pb.right)} px, Kopf \${Math.round(kb.left)}–\${Math.round(kb.right)} px\`);
    if (pb.top < tb.bottom - 1 && pb.left < tb.right - 0.5) throw new Error(\`Punkt nicht rechts vom Titel: Punkt \${Math.round(pb.left)}/\${Math.round(pb.top)}, Titel bis \${Math.round(tb.right)}/\${Math.round(tb.bottom)}\`);
    const F = designFarbe, ueber = (o, u) => [0, 1, 2].map(n => o[n] * o[3] + u[n] * (1 - o[3])).concat(1);
    const hell = c => { const g = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * g(c[0]) + 0.7152 * g(c[1]) + 0.0722 * g(c[2]); };
    const kontrast = (a, b) => (Math.max(hell(a), hell(b)) + 0.05) / (Math.min(hell(a), hell(b)) + 0.05);
    const h = document.createElement("i"); h.style.cssText = "position:absolute;visibility:hidden;background-color:var(--bg-schlimm, var(--bg))"; document.body.append(h);
    let g = F(getComputedStyle(h).backgroundColor); h.remove(); g[3] = 1;
    const kette = []; for (let e = p; e; e = e.parentElement) kette.unshift(e);
    for (const e of kette) { const b = F(getComputedStyle(e).backgroundColor); if (b[3] > 0) g = ueber(b, g); }
    const kt = kontrast(ueber(F(getComputedStyle(p).color), g), g), kp = kontrast(ueber(F(getComputedStyle(i).backgroundColor), g), g);
    if (kt < 4.5 || kp < 3) throw new Error(\`Kontrast Text \${kt.toFixed(2)}:1, Punkt \${kp.toFixed(2)}:1\`);`;
const ABSTAND_LEISTE = 12;                                      // px, F-SL1: Marke → erster Bereich der Navigation
const ERSTE_KARTE_MAX = 140;                                    // px, D12 (Skizze „erste Karte bei ca. 120 px“): Oberkante der ersten Karte am Handy, gemessen vor den Bändern dieses Zustands
const SYMBOL_ABSTAND = 8;                                       // px zwischen zwei Kopf-Symbolen (Tippziele, Sichtung 08.12.2026: vorher 3 px)
// Plan 09.12.2026 (D12, D15, Skizzen Handy und Main): sichtbare Kopf-Symbole je Design, von links nach rechts; das Übrige steht im Menü bzw. in der Navigation
const KOPF_SYMBOLE = {handy: ["suche-knopf", "sync-symbol", "menue"], web: ["suche-knopf", "sync-symbol", "farb-knopf", "zu-heute"]};
// Kopf in einer Zeile: Symbole je Design (KOPF_SYMBOLE) sichtbar, mindestens 44 px, SYMBOL_ABSTAND px auseinander, auf der Höhe des Titels und rechts von ihm
const KOPF_EINE_ZEILE = `const soll = ${JSON.stringify(KOPF_SYMBOLE)}[document.body.dataset.design], t = document.querySelector("#titel").getBoundingClientRect();
    const r = soll.map(i => document.getElementById(i)).map(e => e.offsetWidth ? e.getBoundingClientRect() : null);
    if (r.some(b => !b)) throw new Error("Kopf-Symbol fehlt: " + soll.filter((i, n) => !r[n]));
    const sichtbar = [...document.querySelectorAll(".kopfleiste > button")].filter(e => e.offsetWidth).map(e => e.id);
    if (sichtbar.join() !== soll.join()) throw new Error("Kopf zeigt " + sichtbar.join(", ") + " statt " + soll.join(", "));
    for (const [n, b] of r.entries()) { if (Math.min(b.width, b.height) < 44) throw new Error(soll[n] + " kleiner als 44 px");
      if (b.left < t.right || Math.abs((b.top + b.bottom) / 2 - (t.top + t.bottom) / 2) > 3) throw new Error(soll[n] + " nicht rechts neben dem Titel");
      if (n && b.left - r[n - 1].right < ${SYMBOL_ABSTAND}) throw new Error(soll[n] + " nur " + (b.left - r[n - 1].right) + " px neben dem Nachbarn"); }`;
const ZUTUN_GEMISCHT = [
  {id: "abgleich-fehler", stufe: "rot", text: "Das letzte Synchronisieren ist fehlgeschlagen (18.11.2026, 09:12 Uhr).", knopf: "Ansehen", ziel: "#/sync"},
  {id: "attest-fehlt", stufe: "rot", text: "4 Tage krank ohne Attest, länger als 3 Tage: Attest fehlt.", knopf: "Krankmeldungen", ziel: "#/krank"},
  {id: "tage-fehlen", stufe: "gelb", text: "3 Arbeitstage ohne Eintrag (seit 12.11.).", knopf: "Monat öffnen", ziel: "#/monat"},
  {id: "sicherung-alt", stufe: "gelb", text: "Letzte Sicherung am 18.09.2026, vor 61 Tagen.", knopf: "Jetzt sichern", ziel: "#/sicherung"},
  {id: "admin-papierkorb", stufe: "info", text: "Im Papierkorb liegt 1 gelöschte Person.", knopf: "Verwalten", ziel: "#/einstellungen/geraete"}];
// Monat über der Grenze (seit 26.11.2026): keine Warnkarte zum Monat mehr, das sagt die Quote-Ampel (gelb oder rot); seit Auftrag 29.11.2026 auch
// keine Warnkarte zur Jahres-Prognose mehr (das sagt die Quote-Ampel des Jahres)
const MONAT_UEBER_AMPEL = `if ([...document.querySelectorAll("#inhalt .warn")].some(a => a.getAttribute("href") === "#/monat")) throw new Error("Alte Warnkarte zum Monat da");
    const amp = document.querySelector("#inhalt .dash .quote-ampel"); if (!amp?.offsetParent) throw new Error("Quote-Ampel fehlt bei Monat über der Grenze");
    if (!amp.matches(".ampel-gelb, .ampel-rot")) throw new Error("Quote-Ampel nicht gelb oder rot: " + amp.className);
    if (document.querySelector("#inhalt .warnungen")) throw new Error("Warnkarte auf der Übersicht");`;
// Ring einer Quote-Karte (Plan 09.12.2026, D3): Farbe der Bahn = Farbe der Ampel (Token je Stufe), Grenzmarke außerhalb der Zahl, die Zahl ganz in der
// Innenfläche des Rings (nicht am Rand der Bahn), der Ring ganz in der Karte. k: Name der Variablen mit der Karte im Klick-Skript.
const RING_AMPEL = k => `{ const __a = ${k}.querySelector(".quote-ampel"), __f = ${k}.querySelector(".ring .fort"), __m = ${k}.querySelector(".ring .m80 polygon"), __z = ${k}.querySelector(".ring .mitte b"), __r = ${k}.querySelector(".ring");
    if (!__r || !__z) throw new Error("Quote-Karte ohne Ring");
    const __stufe = __a && ["gruen", "gelb", "rot"].find(s => __a.matches(".ampel-" + s));
    if (__a && __f) { const p = document.createElement("i"); p.style.color = "var(" + {gruen: "--ok", gelb: "--gelb", rot: "--rot"}[__stufe] + ")"; ${k}.append(p); const soll = getComputedStyle(p).color; p.remove();
      if (getComputedStyle(__f).stroke !== soll) throw new Error("Ring nicht in der Farbe der Ampel " + __stufe + ": " + getComputedStyle(__f).stroke + " statt " + soll); }
    const rr = __r.getBoundingClientRect(), zr = __z.getBoundingClientRect(), mx = rr.left + rr.width / 2, my = rr.top + rr.height / 2, innen = rr.width / 2 * 43 / 64;
    if (Math.hypot(zr.width, zr.height) / 2 > innen || Math.abs(zr.left + zr.width / 2 - mx) > 1) throw new Error("Zahl im Ring zu groß oder nicht mittig: " + __z.textContent);
    if (__m) { const mr = __m.getBoundingClientRect(); if (mr.right > zr.left && mr.left < zr.right && mr.bottom > zr.top && mr.top < zr.bottom) throw new Error("Grenzmarke ragt in die Zahl");
      if (mr.left < rr.left - 0.5 || mr.right > rr.right + 0.5 || mr.top < rr.top - 0.5 || mr.bottom > rr.bottom + 0.5) throw new Error("Grenzmarke außerhalb des Rings"); }
    const kr = ${k}.getBoundingClientRect(); if (rr.left < kr.left || rr.right > kr.right) throw new Error("Ring ragt aus der Karte"); }`;
// Quote-Karten (Plan 09.12.2026, D2): ab dieser Breite der Übersicht (px, wie @container uebersicht in start.css) Monat | Jahr nebeneinander
// Skala der Kachel „Gleitzeit“: Stunden links (mit 0 h), Zeitraum unten, Text der Grenzen sichtbar; mindestens 2 px zwischen den Texten, nichts ragt hinaus
const GZ_SKALA_FREI = `const k = document.querySelector("#inhalt .k-gleitzeit"), svg = k?.querySelector("svg.gz-verlauf"); if (!svg) throw new Error("Bild der Kachel Gleitzeit fehlt");
    const sicht = sel => [...svg.querySelectorAll(sel)].filter(t => t.checkVisibility() && t.getBoundingClientRect().width);
    const stunden = sicht("text.stunde"), zeit = sicht(".kw text"), grenzen = sicht(".grenze-text, .grenze-pfeil"), r = k.getBoundingClientRect();
    if (stunden.length < 2 || !stunden.some(t => t.textContent.replace(/\u00a0/g, " ") === "0 h")) throw new Error("Stundenwerte fehlen: " + stunden.map(t => t.textContent).join(", "));
    if (!zeit.length) throw new Error("Zeitraum unten fehlt");
    if (svg.querySelector(".grenze, .grenze-pfeil") && !grenzen.length) throw new Error("Text der Grenzen fehlt");
    const LUECKE = 2;   // px: Texte ohne Abstand („KW 45KW 46“) lesen sich wie ein Wort
    const boxen = [...stunden, ...zeit, ...grenzen].map(t => [t, t.getBoundingClientRect()]);
    for (const [a, ra] of boxen) { if (ra.left < r.left - 1 || ra.right > r.right + 1) throw new Error(a.textContent + " ragt aus der Kachel");
      for (const [b, rb] of boxen) if (a !== b && ra.left < rb.right + LUECKE && rb.left < ra.right + LUECKE && ra.top < rb.bottom && rb.top < ra.bottom) throw new Error(a.textContent + " zu dicht an " + b.textContent + " (Schrift gezeichnet " + svg.dataset.schrift + ", gezeigt " + parseFloat(getComputedStyle(b).fontSize) + ")"); }
    k.scrollIntoView({block: "center"});`;
const QUOTE_SPALTEN_AB = 860;
// Prüft die Quote-Gruppe nach dem Bild. erwartet: Auswahl der Karten in der Folge der Anordnung (z. B. [".quote.q-jahr", ".quote.q-monat"]).
// Schmal (oder nur eine Karte): untereinander in dieser Folge über die volle Breite, ab 1600 px neben den Konten über die Breite ihrer Hülle (D21); breit: nebeneinander, Monat links (start.css: --start-quote-monat-folge), je etwa halb, gleiche
// Oberkante. Immer: Kanten ganze Pixel von der Übersicht entfernt, nichts abgeschnitten, in jeder Karte Ring und Ampel nach RING_AMPEL.
const QUOTE_SPALTEN_PRUEFEN = erwartet => `{ const d = document.querySelector("#inhalt .dash"), g = d.querySelector(".kachelreihe-quote"), dr = d.getBoundingClientRect();
    if (!g) throw new Error("Quote-Gruppe fehlt");
    const karten = ${JSON.stringify(erwartet)}.map(a => { const e = g.querySelector(a); if (!e?.offsetParent) throw new Error("Karte fehlt: " + a); return e; }), r = e => e.getBoundingClientRect();
    if (g.children.length !== karten.length) throw new Error("Ausgeblendete Karte in der Quote-Gruppe sichtbar");
    for (const k of karten) { const b = r(k);
      if ([b.left - dr.left, b.right - dr.left].some(x => Math.abs(x - Math.round(x)) > 0.01)) throw new Error("Halbe Pixel an einer Quote-Karte: " + (b.left - dr.left) + " " + (b.right - dr.left));
      if (k.scrollWidth > k.clientWidth + 1 || [...k.querySelectorAll(".hero, .txt, svg, small")].some(e => r(e).right > b.right + 1 || r(e).left < b.left - 1)) throw new Error("Inhalt einer Quote-Karte abgeschnitten"); }
    // ab 1600 px (D21) folgen die Konten in derselben Reihe: dann endet die Reihe an ihrem Rand, die Quote an ihrer Hülle
    const n = g.nextElementSibling, neben = !!n?.matches(".kachelreihe-konten") && Math.abs(r(n).top - r(g).top) < 0.5;
    if (parseFloat(getComputedStyle(d).width) < ${QUOTE_SPALTEN_AB} || karten.length < 2) {
      karten.reduce((a, b) => { if (r(b).top <= r(a).top) throw new Error("Schmal nicht in der Folge der Anordnung untereinander"); return b; });
      if (karten.some(k => Math.abs(r(k).width - (neben ? r(g) : dr).width) > 1) || neben && Math.abs(r(n).right - dr.right) > 0.5) throw new Error("Schmal nicht über die volle Breite");
    } else {
      const [links, rechts] = [g.querySelector(".q-monat"), g.querySelector(".q-jahr")];
      if (Math.abs(r(links).top - r(rechts).top) > 0.5 || r(rechts).left <= r(links).right) throw new Error("Breit nicht Monat links, Jahr rechts nebeneinander");
      if (Math.abs(r(links).left - dr.left) > 0.5 || Math.abs(r(rechts).right - r(g).right) > 0.5 || Math.abs((neben ? r(n) : r(g)).right - dr.right) > 0.5) throw new Error("Quote-Reihe endet nicht an den Rändern");
      if (karten.some(k => Math.abs(r(k).width - r(g).width / 2) > parseFloat(getComputedStyle(g).columnGap))) throw new Error("Quote-Karten nicht je etwa halb");
    }
    for (const k of karten) { ${RING_AMPEL("k")} }
    g.scrollIntoView({block: "start"}); await __ruhig(); }`;
// Reihen der Übersicht nach dem Bild (Karten mit gleicher Oberkante; Kacheln einer Gruppe einzeln, Plan 09.12.2026): prüft Lesereihenfolge = Bild, gleiche
// Höhe je Reihe und keine Lücke am Rand.
const KACHEL_REIHEN = `const d = document.querySelector("#inhalt .dash"), dr = d.getBoundingClientRect(), reihen = [];
    const karten = [...d.children].flatMap(k => k.matches(".kachelreihe") ? [...k.children] : [k]).filter(k => k.offsetParent);
    for (const k of karten) { const r = k.getBoundingClientRect(), letzte = reihen.at(-1);
      if (letzte && Math.abs(letzte[0].getBoundingClientRect().top - r.top) < 1) { if (r.left < letzte.at(-1).getBoundingClientRect().right) throw new Error("Lesereihenfolge nicht wie im Bild"); letzte.push(k); }
      else { if (letzte && r.top < letzte[0].getBoundingClientRect().bottom) throw new Error("Lesereihenfolge nicht wie im Bild"); reihen.push([k]); } }
    for (const r of reihen) { const a = r[0].getBoundingClientRect(), z = r.at(-1).getBoundingClientRect(), name = (r[0].querySelector(".kachel-link, h2, b")?.textContent || "").trim().slice(0, 20);
      if (r.some(k => Math.abs(k.offsetHeight - r[0].offsetHeight) > 1)) throw new Error("Karten einer Reihe verschieden hoch: " + name);
      if (Math.abs(a.left - dr.left) > 1 || Math.abs(z.right - dr.right) > 1) throw new Error("Lücke in der Reihe ab „" + name + "“"); }`;
// Kachel einer Gruppe ist nie schmaler als ihre Mindestbreite (--min in em, start.css), außer sie füllt die Reihe: sonst ragte Text heraus (große Schrift)
const MINDESTBREITE = `for (const k of d.querySelectorAll(".kachelreihe>.kachel")) { const g = k.parentElement.getBoundingClientRect().width, mw = parseFloat(getComputedStyle(k).getPropertyValue("--min")) * parseFloat(getComputedStyle(k).fontSize);
      if (k.getBoundingClientRect().width + 1 < Math.min(g - 2, mw)) throw new Error("Kachel schmaler als ihre Mindestbreite: " + (k.querySelector(".kachel-link")?.textContent || "")); }`;
// Kachel der Übersicht nach ihrem Titel (Link im Kopf), z. B. „Heute“
const KACHEL_TITEL = `const kachel = t => [...document.querySelectorAll("#inhalt .kachel-link")].find(a => a.textContent === t)?.closest(".kachel");`;
// Antwort von GET /heute ohne Soll (nur angezeigt): die Karte Heute oben passt zur Kachel „Frei“ („Heute ist frei“ statt „Noch nichts eingetragen“)
const HEUTE_FREI = `const echtHeute = api; api = async (m, p, b) => m === "GET" && p === "/heute" ? {...await echtHeute(m, p, b), soll_tag: false} : echtHeute(m, p, b);`;
const N17_NAECHSTER = {tag: "Mo 23.11.", datum: "2026-11-23", soll: "08:00", soll_min: 480};   // Feld naechster des Tagesziels (N17 a), Woche nach dem Prüftag
// Antwort von GET /woche für heute geändert (nur angezeigt, nichts gespeichert): mehr ersetzt Felder des heutigen Tages, ziel das Feld „tagesziel“
// Art in der Kachel Heute (Sichtung 13.12.2026: „Erholungsurlaub“ 12 px neben „Frei“ 27 px): Schrift höchstens eine Stufe (10 %) kleiner als die große
// Zahl bzw. „Frei“, kein Überlauf aus der Kachel, Umbruch nur nach Fuge (weiches Trennzeichen) oder Leerzeichen.
const HEUTE_ART_WIE_FREI = `{ const __k = kachel("Heute"), __b = __k.querySelector("b"), __a = __b.querySelector(".k-art");
  if (!__a) throw new Error("Kachel Heute ohne Art");
  const __ga = parseFloat(getComputedStyle(__a).fontSize), __gb = parseFloat(getComputedStyle(__b).fontSize);
  if (__ga < __gb * 0.9) throw new Error(\`Art in der Kachel Heute deutlich kleiner als „Frei“: \${__ga} px statt \${__gb} px\`);
  const __r = __k.getBoundingClientRect(), __p = parseFloat(getComputedStyle(__k).paddingRight);
  for (const __q of __a.getClientRects()) if (__q.right > __r.right - __p + 0.5) throw new Error(\`Art ragt \${Math.round(__q.right - __r.right + __p)} px aus der Kachel Heute\`);
  // Mitten im Wort bricht overflow-wrap genau dann, wenn ein Stück (Wort, an der Fuge mit Trennstrich) nicht in die Zeile passt
  const __m = document.createElement("span"); __m.style.whiteSpace = "nowrap"; __m.style.fontSize = __ga + "px"; __a.after(__m);
  const __stuecke = __a.textContent.split(/\\s+/).flatMap(w => w.split("\u00ad").map((x, i, l) => i < l.length - 1 ? x + "-" : x));
  try { for (const __s of __stuecke) { __m.textContent = __s; const __w = __m.getBoundingClientRect().width;
    if (__w > __b.clientWidth + 0.5) throw new Error(\`Art in der Kachel Heute bricht mitten im Wort um: „\${__s}“ \${Math.round(__w)} px, Platz \${__b.clientWidth} px\`); } } finally { __m.remove(); } }`;
const HEUTE_ALS = (mehr, ziel = null) => `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b); if (m !== "GET" || !String(p).startsWith("/woche/")) return r;
    const h = zeitHeuteIso(); return {...r, ${ziel ? `tagesziel: {...r.tagesziel, ...${JSON.stringify(ziel)}}, ` : ""}tage: r.tage.map(t => t.datum === h ? {...t, ...${JSON.stringify(mehr)}} : t)}; };
    seitenCacheLeeren(); await zeigen(); await __ruhig(); ${KACHEL_TITEL}`;
// Debugging 29.11. oberflaeche2: Sicherungs-Erinnerung mit echten Wegwerf-Daten statt vorgetäuschter Antwort. Nie gesichert, erster Eintrag vor
// `alter` Tagen (zutun.py: gelb ab 60, rot ab 180 Tagen); die Einrichtung gilt als übersprungen, damit die Übersicht statt des Assistenten kommt.
const NIE_GESICHERT = alter => `if (await __api("PUT", "/einrichtung", {stand: "uebersprungen"}) !== 200) throw new Error("Einrichtung lässt sich nicht überspringen");
    const __t = isoZuDatum(zeitHeuteIso()); __t.setDate(__t.getDate() - ${alter});
    if (await __api("PUT", "/tag", {datum: iso(__t.getFullYear(), __t.getMonth() + 1, __t.getDate()), ho: "08:00", dst: "", art: "", notiz: ""}) !== 200) throw new Error("Alter Tag lässt sich nicht speichern");`;
const SICHERUNG_KARTE = stufe => `await zeigen(); await __ruhig(); const e = document.querySelector('#zutun li.zt-${stufe}[data-zutun="sicherung-nie"]');
    if (!e || !e.querySelector('[data-klick], a, button')) throw new Error("Zu tun ohne Sicherungs-Erinnerung ${stufe} mit Knopf");`;
export const LEER_SICHERUNG = [
  ["start/sicherung-gelb", "start", SICHERUNG_KARTE("gelb"), {vorher: NIE_GESICHERT(61)}],
  ["start/sicherung-rot", "start", SICHERUNG_KARTE("rot"), {vorher: NIE_GESICHERT(181)}],
];
const STATUSLEISTE_PX = 24;   // Höhe der Statusleiste eines Tablets bei 160 dpi (Android: 24 dp), die die Hülle als --rand-oben meldet
const TABLEISTE_SCHMAL_PX = 260;   // px: schmaler als der Inhalt der Tableiste bei Schrift 200 % (am Gerät 411 dp, Kurznamen reichen dort nicht)
export const LEER_LEISTE = [
  // Plan 09.12.2026 (D15, Skizze Main): Seitenleiste so breit wie das Token --leiste-breite (ganze Pixel), Logo in einer Flucht mit den Symbolen der
  // Navigation (Fund 8), Linie über „Daten“ (Untergruppe Daten, Einstellungen, Hilfe), mit Abmelden kein zweites Symbol
  ["start/seitenleiste-gruppen", "start", `if (innerWidth < 700) return "entfaellt"; abmeldenKnopf("Anna%20Beispiel"); await __ruhig();
    const s = document.querySelector("#seite"), soll = parseFloat(getComputedStyle(document.body).getPropertyValue("--leiste-breite")), b = s.getBoundingClientRect().width;
    if (b !== soll || b !== Math.round(b)) throw new Error(\`Seitenleiste \${b} px statt \${soll}\`);
    const logo = s.querySelector(".marke img").getBoundingClientRect(), nav = s.querySelector("#seitennav a svg").getBoundingClientRect();
    if (Math.abs(logo.left - nav.left) > 0.5) throw new Error(\`Logo bei \${logo.left} px, Navigation bei \${nav.left} px (eine linke Kante)\`);
    if (getComputedStyle(s.querySelector('[data-t="daten"]'), "::before").height !== "1px") throw new Error("Keine Linie über „Daten“");
    if (document.querySelector("#abmelden-knopf").offsetWidth) throw new Error("Abmelden doppelt: Symbol im Kopf und Eintrag in der Leiste");`,
    {leiste: true, nur: "web", vorher: EINGERICHTET}],
  // Durchgang 10b Android: Tablet quer (Design web) mit Statusleiste: die Hülle gibt --rand-oben an die Seite; Logo und Name der Seitenleiste dürfen
  // nicht unter der Statusleiste (Uhr, Symbole) liegen
  ["start/seitenleiste-statusleiste", "start", `if (innerWidth < 700) return "entfaellt"; document.documentElement.style.setProperty("--rand-oben", "${STATUSLEISTE_PX}px"); await __ruhig();
    const logo = document.querySelector("#seite .marke img").getBoundingClientRect();
    if (logo.top < ${STATUSLEISTE_PX}) throw new Error(\`Logo der Seitenleiste bei \${logo.top} px, die Statusleiste reicht bis ${STATUSLEISTE_PX} px\`);`,
    {leiste: true, nur: "web", vorher: EINGERICHTET}],
  // Durchgang 10b Android (Nacharbeit): Schrift 200 % am Handy (am Gerät 411 dp; __schrift bildet die Breite am Gerät nicht ganz nach, darum eine schmale Leiste): die Tableiste passt in die Breite (zu breit: nur Symbole, der Name bleibt
  // für den Screenreader), und die Uhrzeit im Band der laufenden Uhr bricht nicht mitten in der Zahl
  ["start/tableiste-schrift-200", "start", `${STEMPEL_START} await __ruhig(); await __schriftRuhig(2); document.querySelector("#nav").style.maxWidth = "${TABLEISTE_SCHMAL_PX}px"; await __ruhig(); navAnpassen(); await __ruhig();
    const n = document.querySelector("#nav"), links = [...n.querySelectorAll("a")].filter(a => a.offsetParent);
    if (n.scrollWidth > n.clientWidth + 1) throw new Error("Tableiste " + n.scrollWidth + " px in " + n.clientWidth + " px");
    for (const a of links) { const r = a.getBoundingClientRect(); if (r.left < -0.5 || r.right > innerWidth + 0.5) throw new Error("Eintrag ragt über den Rand: " + a.dataset.t);
      if (r.width < 44 || r.height < 44) throw new Error("Tippfläche unter 44 px: " + a.dataset.t + " " + Math.round(r.width) + "x" + Math.round(r.height));
      if (!a.getAttribute("aria-label") && !a.innerText.trim()) throw new Error("Eintrag ohne Namen: " + a.dataset.t); }
    const s = document.querySelector("#b-korrektur span").firstChild, uhrzeit = s.textContent.slice(-5), v = document.createRange();
    v.setStart(s, s.length - uhrzeit.length); v.setEnd(s, s.length);
    if (new Set([...v.getClientRects()].map(r => Math.round(r.top))).size > 1) throw new Error("Uhrzeit im Band bricht mitten in der Zahl: " + uhrzeit);`,
    {nur: "handy", kombi: /^handy-(390|430)-(dunkel|hell)$/}],   // über 375 px gilt der Kurzname nicht mehr (411 dp am Gerät)
  // Seitenleiste am Rechner mit allen Einträgen (auch „Person“ hinter dem Anmeldedienst) passt ohne Rollen ins Fenster; Befund, wenn sie rollt oder die Schrift unter 12 px fällt
  ["leiste/passt", "start", `if (innerWidth < 700) return "entfaellt"; abmeldenKnopf("Anna%20Beispiel"); await __ruhig();
    const s = document.querySelector("#seite"), klein = [...s.querySelectorAll("a, .gruppe, button")].filter(e => e.offsetParent && parseFloat(getComputedStyle(e).fontSize) < 12);
    if (s.scrollHeight > s.clientHeight + 1) throw new Error(\`Seitenleiste rollt: \${s.scrollHeight} px Inhalt bei \${s.clientHeight} px Fenster\`);
    if (klein.length) throw new Error("Schrift unter 12 px in der Seitenleiste: " + klein[0].textContent.trim().slice(0, 24));`,
    {leiste: true, nur: "web", vorher: EINGERICHTET}],
  // Plan 09.12.2026 (D12, D15): Titel und Kopf-Symbole in einer Zeile, auch hinter dem Anmeldedienst (Abmelden steht im Menü bzw. in der Navigation)
  ["start/kopf-symbole", "start", `abmeldenKnopf("Anna%20Beispiel"); document.querySelector("#sync-symbol").hidden = false; await __ruhig(); ${KOPF_EINE_ZEILE}`,
    {leiste: true, vorher: EINGERICHTET}],
  // D12: Am Handy steht ein langer Titel mit Zurück-Pfeil in einer eigenen Zeile unter den Symbolen, ohne über den Rand zu ragen; die Symbole bleiben an ihrem Platz
  ["start/kopf-lange-titel", "start", `const lage = () => KOPF.map(i => { const b = document.getElementById(i).getBoundingClientRect(); return Math.round(b.left) + ":" + Math.round(b.top); }).join();
    const KOPF = ${JSON.stringify(KOPF_SYMBOLE.handy)}, start = lage();
    try { for (const ziel of ["#/einstellungen", "#/einstellungen/arbeitszeit", "#/monatsnachweis", "#/urlaub", "#/sicherung"]) { location.hash = ziel; await __ruhig();
      const t = document.querySelector("#titel").getBoundingClientRect(), k = document.querySelector(".kopfleiste").getBoundingClientRect();
      if (t.right > k.right + 0.5 || t.left < k.left - 0.5 || document.querySelector("#titel").scrollWidth > Math.ceil(t.width)) throw new Error(ziel + ": Titel ragt aus dem Kopf");
      if (lage() !== start) throw new Error(ziel + ": Kopf-Symbole verrutscht (" + lage() + " statt " + start + ")"); } }
    finally { location.hash = "#/start"; await __ruhig(); }`, {nur: "handy"}],
  // D12: Banner am Handy einzeilig (Kern fett, Rest nur für Screenreader), der Knopf als Text rechts in derselben Zeile
  ["start/banner-einzeilig", "start", `const karteOben = Math.round(document.querySelector("#inhalt .card").getBoundingClientRect().top);
    if (karteOben > ${ERSTE_KARTE_MAX}) throw new Error("Erste Karte bei " + karteOben + " px (höchstens ${ERSTE_KARTE_MAX})");
    document.querySelector("#inhalt").insertAdjacentHTML("afterbegin", OHNE_NETZ_BAND + NEUER_STAND_BAND); await __ruhig();
    for (const b of document.querySelectorAll("#inhalt .demo-band")) { const r = b.getBoundingClientRect(), k = b.querySelector("button, .btn")?.getBoundingClientRect();
      if (!k) continue; if (r.height > 50) throw new Error("Banner " + r.height + " px hoch: " + b.textContent.trim().slice(0, 30));
      if (k.height < 44 || Math.abs((k.top + k.bottom) / 2 - (r.top + r.bottom) / 2) > 1) throw new Error("Knopf nicht rechts in der Zeile: " + b.textContent.trim().slice(0, 30));
      if (!b.querySelector(".band-lang")?.textContent) throw new Error("Langtext für Screenreader fehlt"); }`, {nur: "handy"}],
  // Runde 2.8 (design.md 5, F-SL1): Marke und Navigation haben mindestens ABSTAND_LEISTE px Luft; gemessen in allen Web-Kombinationen und Höhen
  ["leiste/abstand", "start", `abmeldenKnopf("Anna%20Beispiel"); await __ruhig();
    const m = document.querySelector(".marke").getBoundingClientRect(), n = document.querySelector("#seitennav").getBoundingClientRect();
    if (n.top - m.bottom < ${ABSTAND_LEISTE}) throw new Error(\`Navigation \${Math.round(n.top - m.bottom)} px unter der Marke (mindestens ${ABSTAND_LEISTE})\`);`,
    {leiste: true, nur: "web", vorher: EINGERICHTET}],
  // Auftrag 14.12.2026 (E1): Die Tableiste nennt die Seite start „Live-Stand“; jeder Name steht in einer Zeile, auch am Bindestrich kein Umbruch;
  // gemessen bei 375 px, der schmalsten Prüfbreite (breiter hat die Leiste mehr Platz)
  ["start/tab-name-einzeilig", "start", `const a = document.querySelector("#nav a[data-t=start] .nav-lang");
    if (a?.textContent !== "Live-Stand") throw new Error("Tab der Seite start heißt " + JSON.stringify(a?.textContent));
    for (const n of document.querySelectorAll("#nav :is(.nav-lang, .nav-kurz)")) { if (!n.offsetParent) continue;
      if (n.getClientRects().length !== 1) throw new Error("Name in der Tableiste bricht um: " + n.textContent); }`, {nur: "handy", kombi: /^handy-375-(dunkel|hell)$/, vorher: EINGERICHTET}],
];
// Erster Start (funktionen.md 6.1): Karte „Erster Start“ auf der leeren App, Schritt für Schritt per Klick; die Vorlage „Mit Homeoffice-Grenze“
// hat alle sechs Schritte mit Zahl. Befund, wenn ein Schritt fehlt oder ein Knopf der Vorlagen unter 44 px hoch ist.
const EINRICHTUNG_BIS = n => [`if (!document.querySelector("#einrichtung")) throw new Error("Karte Erster Start fehlt");`,
  `__k("Nein, neu beginnen"); await __ruhig(); const v = [...document.querySelectorAll("#einrichtung [data-klick=profilWaehlen]")];
    if (v.length < 2 || v.some(b => b.offsetHeight < 44)) throw new Error("Vorlagen fehlen oder Knopf unter 44 px");`,
  `v.find(b => b.textContent.startsWith("Mit Homeoffice-Grenze")).click(); await __ruhig(); if (!document.querySelector("#ei-bl")) throw new Error("Schritt Bundesland fehlt");`,
  `__k("Weiter"); await __ruhig(); if (!document.querySelector("#ei-ws")) throw new Error("Schritt Arbeitszeit fehlt");`,
  `__k("Weiter"); await __ruhig(); if (!document.querySelector("#ei-grenze")) throw new Error("Schritt Homeoffice-Grenze fehlt");`,
  `__k("Weiter"); await __ruhig(); if (!document.querySelector("#ei-ut")) throw new Error("Schritt Urlaubstage fehlt");`,
  `__k("Weiter"); await __ruhig(); if (!document.querySelector("#ei-seit")) throw new Error("Schritt „Seit wann erfasst du hier?“ fehlt");`].slice(0, n + 1).join("\n    ");
// Rundgang bis Seite n (Blatt); läuft auf jeder App, steht hier bei der leeren. Leerzeichen vereinheitlicht, weil „1 von 5“ als Wertpaar
// geschützte Leerzeichen bekommt (zahlVorProzentFest in darstellung.js)
const RUNDGANG_BIS = n => `rundgangStart(); for (let i = 1; i < ${n}; i++) __k("Weiter"); await __ruhig();
    if (!document.querySelector("#blatt.auf h3") || !document.querySelector("#blatt-inh").innerText.replace(/\\s/g, " ").includes("Seite ${n} von 5")) throw new Error("Seite ${n} des Rundgangs fehlt");`;
// Titel #ei-titel nicht in der Farbe von --ok: Vergleich über ein Probe-Element, weil die berechnete Farbe je nach Stil anders geschrieben wird
const TITEL_NICHT_GRUEN = `{ const t = document.querySelector("#ei-titel"), probe = document.createElement("span"); probe.style.color = "var(--ok-t,var(--ok))"; t.after(probe);
    const gruen = getComputedStyle(probe).color; probe.remove(); if (getComputedStyle(t).color === gruen) throw new Error("Frage des Assistenten in Ampel-Grün"); }`;
export const LEER_EINRICHTUNG = [
  // Fund D35 (13.12.2026): Die Frage des Assistenten steht in Textfarbe, nicht in Ampel-Grün (Grün nur mit Bedeutung)
  ...[0, 1, 2, 3, 4, 5, 6].map(n => [`leer/start-einrichtung-${n}`, "start", `${EINRICHTUNG_BIS(n)}
    ${TITEL_NICHT_GRUEN}`, {fokus: n > 0}]),
  // UX-Prüfung 05.12.2026, Punkt 7: neben „Erster Start“ nur die Karte Heute; keine Kacheln mit Saldo, keine Ampel, kein „Zu tun“, keine Zahl am Symbol
  ["leer/start-erststart-ruhig", "start", `${EINRICHTUNG_BIS(0)}
    if (document.querySelector("#inhalt .dash .kachel:not(.einrichtung):not(.heute-karte):not(.demo-angebot), #zutun, #inhalt .quote-ampel")) throw new Error("Kacheln, Ampel oder Zu tun neben der Einrichtung");
    if (!document.querySelector("#inhalt .heute-karte")) throw new Error("Karte Heute fehlt neben der Einrichtung");
    if (document.querySelector("#nav a[data-t=start] .zahl, #seitennav a[data-t=start] .zahl")) throw new Error("Zahl am Symbol während der Einrichtung");`],
  // Usability 09.12.2026, U5: letzter Schritt „Seit wann erfasst du hier?“, ab Werk „Ab heute“ (ändert nichts), Weg zu den Startwerten; Wahl 44 px
  ["leer/start-einrichtung-seit", "start", `${EINRICHTUNG_BIS(6)} const wahl = [...document.querySelectorAll("#ei-seit label")];
    if (wahl.length !== 2 || wahl.some(l => l.getBoundingClientRect().height < 44)) throw new Error("Wahl fehlt oder unter 44 px");
    if (document.querySelector("#ei-seit input:checked")?.value !== "heute") throw new Error("Vorgabe ist nicht „Ab heute“");
    if (document.querySelector('#einrichtung a[href^="#/einstellungen"]')) throw new Error("Link verlässt die Einrichtung vor dem Speichern");
    if (!document.querySelector('#einrichtung [data-klick=einrichtungFertig][data-arg]')) throw new Error("„Fertig, dann zu den Startwerten“ fehlt");
    if (!document.querySelector("#einrichtung [data-klick=einrichtungFertig]")) throw new Error("„Fertig“ fehlt im letzten Schritt");`, {fokus: true}],
  ["leer/start-einrichtung-fehler", "start", `${EINRICHTUNG_BIS(3)} __f("#ei-ws", "99"); __k("Weiter"); await __ruhig(); __k("Weiter"); await __ruhig(); __k("Weiter"); await __ruhig(); __k("Fertig"); await __ruhig();
    if (!document.querySelector("#ei-fehler [role=alert]")) throw new Error("Fehler der Regeln fehlt in der Karte");`],
  // Debugging 29.11. einrichtung: nach Wahl und „Zurück“ hat Schritt 1 „Weiter“ (vorher Sackgasse); Vorlage in Schritt 3 füllt die Felder;
  // „Ja, Daten holen“ öffnet das Blatt zum Umzug mit Synchronisieren und Sicherung
  ["leer/start-einrichtung-zurueck", "start", `${EINRICHTUNG_BIS(2)} __k("Zurück"); await __ruhig();
    if (!document.querySelector("#einrichtung [data-klick=einrichtungWeiter]") || !document.querySelector("#einrichtung [aria-pressed=true]")) throw new Error("Schritt 1 nach Zurück ohne Weiter");`, {fokus: true}],
  ["leer/start-einrichtung-vorlage", "start", `${EINRICHTUNG_BIS(3)} const vl = [...document.querySelectorAll("#einrichtung [data-klick=einrichtungVorlage]")];
    if (vl.length !== 4) throw new Error("Vorlagen fehlen");
    vl.find(b => b.textContent.replace(/\u00a0/g, " ") === "Teilzeit 20 Std.").click(); await __ruhig(); if (document.querySelector("#ei-ws").value !== "20") throw new Error("Vorlage nicht eingetragen");`, {fokus: true}],
  // Debugging 29.11. vorlagen: Dienstverhältnis eigene Wahl neben den Arbeitszeit-Vorlagen (ab Werk Angestellte); Vorlage danach lässt „Beamte Bayern“ stehen
  ["leer/start-einrichtung-dienst", "start", `${EINRICHTUNG_BIS(3)} const dv = document.querySelector("#ei-dv");
    if (!dv || dv.value !== "angestellt" || !document.querySelector('label[for="ei-dv"]')) throw new Error("Wahl Dienstverhältnis fehlt oder nicht Angestellte");
    dv.value = "beamte_by"; __k("Teilzeit 30\u00a0Std."); await __ruhig();
    if (document.querySelector("#ei-ws").value !== "30" || document.querySelector("#ei-dv").value !== "beamte_by") throw new Error("Vorlage hat das Dienstverhältnis geändert");`, {fokus: true}],
  ["leer/start-umzug", "start", `__k("Ja, Daten holen"); await __ruhig();
    if (!document.querySelector('#blatt.auf a[href="#/sync"]') || !document.querySelector('#blatt.auf a[href="#/sicherung"]')) throw new Error("Blatt Umzug ohne beide Wege");`, {fokus: true}],
  // Debugging 29.11. einrichtung, Runde 1: freigegebene Oberfläche mit Sicherung aus zeigt einen eigenen Hinweis statt „beide ausgeschaltet“
  ["leer/start-umzug-fern", "start", `FERN = true; KONFIG.module_aus = ["sicherung"]; umzugBlatt(); await __ruhig();
    if (!document.querySelector("#blatt.auf")?.textContent.includes("lässt sich hier nicht einrichten")) throw new Error("Hinweis an der freigegebenen Oberfläche fehlt");`, {fokus: true}],
  ...[1, 2, 3, 4, 5].map(n => [`leer/start-rundgang-${n}`, "start", RUNDGANG_BIS(n), {fokus: true}]),
  // Angebot nach der Einrichtung (U23, 09.12.2026): Knopf nennt Verb und Gegenstand „Rundgang starten“ statt „Ja“
  ["leer/start-rundgang-angebot", "start", `rundgangAngebot(); await __ruhig();
    if (![...document.querySelectorAll("#blatt.auf button")].some(b => b.textContent === "Rundgang starten")) throw new Error("Knopf Rundgang starten fehlt im Angebot");`, {fokus: true}],
  // Mit eingerichtetem Synchronisieren: keine Einrichtung, keine Demo-Karte (die Daten kommen vom anderen Gerät)
  // Wiki (23.11.2026): Einrichtung übersprungen, die leere App bietet die Demo an (Karte „Erst einmal ausprobieren?“)
  ["leer/start-demo-angebot", "start", `__k("Überspringen"); await __ruhig();
    if (!document.querySelector(".demo-angebot [data-klick=demoStart]")) throw new Error("Karte „Erst einmal ausprobieren?“ fehlt");`],
  // Abnahme 30.11.2026: nach dem ersten Eintrag verschwindet die Karte „Erst einmal ausprobieren?“ ohne Neuladen (die Übersicht fragt /demo neu)
  ["leer/start-erster-eintrag", "start", `__k("Überspringen"); await __ruhig();
    if (!document.querySelector(".demo-angebot")) throw new Error("Karte „Erst einmal ausprobieren?“ fehlt vor dem ersten Eintrag");
    if (await __api("PUT", "/tag", {datum: iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate()), ho: "", dst: "08:00", art: "", notiz: ""}) !== 200) throw new Error("Erster Eintrag lässt sich nicht speichern");
    await zeigen(); await __ruhig();
    if (document.querySelector(".demo-angebot")) throw new Error("Karte „Erst einmal ausprobieren?“ steht nach dem ersten Eintrag noch da");`],
  // Debugging 16.12.2026: Läuft die Uhr, ist „Noch keine Einträge“ falsch; nach „Kommen“ verschwindet die Karte „Erst einmal ausprobieren?“
  ["leer/start-uhr-ohne-demo", "start", `__k("Überspringen"); await __ruhig();
    if (!document.querySelector(".demo-angebot")) throw new Error("Karte „Erst einmal ausprobieren?“ fehlt vor dem Kommen");
    rueckWarten = () => {}; await kommenMit("ho"); await __ruhig(); await zeigen(); await __ruhig();
    if (document.querySelector(".demo-angebot")) throw new Error("Karte „Erst einmal ausprobieren?“ steht bei laufender Uhr noch da");`],
  ["leer/start-mit-sync", "start", `if (document.querySelector("#einrichtung, .demo-angebot")) throw new Error("Einrichtung oder Demo-Karte trotz Synchronisieren");`, {vorher: EINGERICHTET}],
];
// Keine Zeit unter der Wolke (20.12.2026, verwirrte): geprüft, dass auch nach einem Sync nur die Wolke steht und der Name des Knopfs den Stand nennt.
const SYNC_OHNE_ZEIT_PRUEFEN = `await syncSymbolLaden(); await __ruhig(); const w = document.querySelector("#sync-symbol");
    if (w.querySelector(".sync-zeit, small")) throw new Error("Zeit unter der Wolke");
    if (!w.getAttribute("aria-label").includes("antippen für den Stand")) throw new Error("Name der Wolke nennt den Stand nicht");`;
const LETZTER_SYNC = zeit => ({letzter: {ok: true, zeit, geraete: 1, uebernommen: 0}, konflikte: [], fehler_ziele: []});
// Vorab-Abnahme 16.12.2026, Befund 1: frisches Gerät (Einrichtung „seit heute“), nur heute gebucht, „Gehen“ zeichnet den ersten Punkt in die Kachel
// „Gleitzeit“; „Rückgängig“ lässt die Uhr weiterlaufen, der Verlauf ist wieder leer. Der Takt der Uhr zeichnete das Bild aus dem leeren Verlauf
// und der Live-Stand zeigte die Fehlerseite („Cannot read properties of undefined (reading 'datum')“).
export const LEER_GEHEN_RUECKGAENGIG = [
  ["leer/start-gehen-rueckgaengig", "start", `${STEMPEL_START} await __ruhig();
    rueckWarten = () => {}; await schnellGehen(); await zeigen(); await __ruhig();
    if (!document.querySelector("#gz-kachel svg.gz-verlauf")) throw new Error("Kachel Gleitzeit ohne Bild nach dem Gehen");
    const knopf = document.querySelector('#rueck:not([hidden]) [data-klick="rueckgaengig"]');
    if (!knopf) throw new Error("keine Rückgängig-Leiste nach dem Gehen"); knopf.click(); await __ruhig();
    if (!stempelDaten?.laeuft) throw new Error("Rückgängig hat die Uhr nicht wieder gestartet");
    const inhalt = document.querySelector("#inhalt");
    if (!inhalt.querySelector(".heute-karte") || inhalt.querySelector('[data-klick="zeigen"]')) throw new Error("Fehlerseite nach Gehen und Rückgängig: " + inhalt.innerText.slice(0, 120));`,
    {vorher: `if (await __api("PUT", "/einrichtung", {stand: "fertig", seit: "heute"}) !== 200) throw new Error("Einrichtung lässt sich nicht abschließen");`}],
];
export const DEMO_SYNC_ZEIT = [
  ["start/sync-wolke-ohne-zeit", "start", `${SYNC_ALS(LETZTER_SYNC("2026-11-18T05:49:00"))} ${SYNC_OHNE_ZEIT_PRUEFEN}`],
  // Gelb „wartet“ (Entscheidung des Entwicklers 20.12.2026): letzter Sync 30 Minuten vor der Uhr der Prüfung (10:30), Automatik an, die App länger als
  // WOLKE_RUHE_MS sichtbar (SICHTBAR_SEIT zurückgesetzt, die feste Uhr steht sonst still); geprüft: gelb statt grün, Name nennt „wartet“, keine Zeit
  ["start/sync-wolke-wartet", "start", `${SYNC_ALS({...LETZTER_SYNC("2026-11-18T10:00:00"), auto: true})} SICHTBAR_SEIT = Date.now() - WOLKE_RUHE_MS; ${SYNC_OHNE_ZEIT_PRUEFEN}
    if (!w.classList.contains("sync-alt") || w.classList.contains("sync-ok")) throw new Error("Wolke nicht gelb trotz überfälligem Takt");
    if (!w.getAttribute("aria-label").includes("wartet auf den nächsten Sync")) throw new Error("Name der gelben Wolke nennt nicht „wartet“");`],
];
export const DEMO_STEMPEL = [
  // Auftrag Z4 (14.12.2026): Punkt „zählt live mit“ erscheint mit „Kommen“ ohne Neuladen (geprüft vor zeigen()), danach im Bild der Übersicht
  ["start/live-punkt-laeuft", "start", `${STEMPEL_LAEUFT} await __ruhig(); { ${LIVE_PUNKT_PRUEFEN} } await zeigen(); await __ruhig(); { ${LIVE_PUNKT_PRUEFEN} }`],
  // Ohne laufende Uhr kein Punkt: nach Kommen und Verwerfen verschwindet er ohne Neuladen
  // Der Inhalt springt dabei nicht: Unterkante des Kopfs mit und ohne Punkt gleich (nur bei Schrift 100 %; größere Schrift darf den Kopf wachsen lassen)
  ["start/live-punkt-aus", "start", `const unten = () => Math.round(document.querySelector("#inhalt").getBoundingClientRect().top + scrollY);
    const vorher = unten(); ${STEMPEL_LAEUFT} await __ruhig(); if (document.querySelector("#live-punkt")?.hidden !== false) throw new Error("Punkt „zählt live mit“ fehlt bei laufender Uhr");
    const mit = unten(), normal = getComputedStyle(document.documentElement).fontSize === "16px";
    if (normal && mit !== vorher) throw new Error("Inhalt springt mit dem Punkt um " + (mit - vorher) + " px");
    ${STEMPEL_AUS} await stempelLaden(); await __ruhig(); const p = document.querySelector("#live-punkt");
    if (p && !p.hidden && p.offsetWidth) throw new Error("Punkt „zählt live mit“ steht ohne laufende Uhr noch da");
    await zeigen(); await __ruhig();`],   // Bild: Karte Heute wie nach „Verwerfen“ in der App (stempelUebernehmen zeichnet neu)
  // Z11 (14.12.2026): Start der Web-App aus dem Seitenspeicher. Solange der Rechenkern lädt (data-kern), steht der gemerkte Live-Stand von heute mit dem Band
  // „Wird aktualisiert …“ da, nicht bedienbar (inert) und ohne Schreibzugriffe; hier nachgestellt mit dem Merker statt eines echten Rechenkerns.
  ["start/vorschau-beim-start", "start", `await zeigen(); document.documentElement.dataset.kern = KERN_LAEDT; zeigen.letzte = null; await zeigen(true);
    const band = document.querySelector("#inhalt > .vorschau-band"); if (!band?.offsetHeight) throw new Error("Band „Wird aktualisiert“ fehlt");
    const stand = [...band.querySelectorAll("span")].find(s => /^Stand von \\d\\d:\\d\\d$/.test(s.textContent));
    if (!stand?.getClientRects().length || stand.closest(".band-lang")) throw new Error("Uhrzeit im Band nicht sichtbar: " + band.textContent);   // auch am Handy (band-lang nur Screenreader)
    const rest = [...document.querySelectorAll("#inhalt > :not(.vorschau-band)")]; if (!rest.length || rest.some(k => !k.inert)) throw new Error("Vorschau bedienbar");
    if (!document.querySelector("#inhalt .card")) throw new Error("Vorschau ohne Karten");
    let abgelehnt = false; try { await api("PUT", "/konfig", {modus: "ueberall", werte: {}}); } catch (e) { abgelehnt = e.message === VORSCHAU_SPERRE; }
    if (!abgelehnt) throw new Error("Schreibzugriff während der Vorschau nicht abgelehnt");`],
  // Prüfung 3 (30.11.2026): gescheiterte Nachtsicherung sofort rot in „Zu tun“, Knopf zur Seite Sicherung
  ["start/zutun-nachtsicherung", "start", `${ZUTUN_ALS([{id: "sicherung-nacht", stufe: "rot", text: "Nachtsicherung am 18.11.2026 fehlgeschlagen. Ordner „sicherung“ im Datenordner prüfen (Rechte, freier Platz).", knopf: "Zur Sicherung", ziel: "#/sicherung"}])}
    if (!document.querySelector('#zutun li.zt-rot[data-zutun="sicherung-nacht"] a[href="#/sicherung"]')) throw new Error("Zu tun ohne Eintrag zur Nachtsicherung");`],
  ["start/zutun-probe", "start", `${ZUTUN_ALS([{id: "sicherung-probe", stufe: "rot", text: "Probe der Sicherung am 18.11.2026 fehlgeschlagen: Die Sicherung ließ sich nicht fehlerfrei einspielen. Bitte „Daten prüfen“ starten. Die App probt erneut beim nächsten Start und nach der nächsten Nachtsicherung.", knopf: "Zur Sicherung", ziel: "#/sicherung"}])}
    if (!document.querySelector('#zutun li.zt-rot[data-zutun="sicherung-probe"] a[href="#/sicherung"]')) throw new Error("Zu tun ohne Eintrag zur Probe der Sicherung");`],
  // Plan 08.12.2026 A1: Tag neben der laufenden Stempeluhr (nach Synchronisieren), Text wie zutun.LAUFENDE_UHR_TEXT; die Uhr läuft wirklich (Karte Heute stimmig)
  ["start/zutun-laufende-uhr", "start", `${STEMPEL_LAEUFT} ${ZUTUN_ALS([{id: "laufende-uhr", stufe: "rot", text: "Ein Eintrag am 18.11.2026 überschneidet sich mit der laufenden Stempeluhr. Bitte den Tag ändern, sonst wird „Gehen“ abgelehnt.", knopf: "Tag ändern", ziel: "#/tag/2026-11-18/bearbeiten"}])}
    if (!document.querySelector('#zutun li.zt-rot[data-zutun="laufende-uhr"] a[href="#/tag/2026-11-18/bearbeiten"]')) throw new Error("Zu tun ohne Eintrag zur laufenden Stempeluhr");
    if (!document.querySelector("#inhalt .heute-karte #hk-gehen")) throw new Error("Karte Heute ohne laufende Stempeluhr");`],
  // Notfall 16.12.2026 (Sync-Format 13): Stempeluhr, die beim Synchronisieren dem früheren Kommen eines anderen Geräts weichen musste; Text wie
  // eintraege_pruefen.TEXT_UHR_VERWORFEN (der längste rote Eintrag der Karte, muss bei 375 px umbrechen statt hinauszuragen)
  ["start/zutun-uhr-verworfen", "start", `${ZUTUN_ALS([{id: "uhr-verworfen", stufe: "rot", text: "18.11.2026: Stempeluhr ab 08:10 Uhr (Büro) beim Synchronisieren beendet, nicht gebucht: Auf einem anderen Gerät lief schon eine Uhr oder sie wurde dort beendet. Bitte die Zeit nachtragen.", knopf: "Tag ändern", ziel: "#/tag/2026-11-18"}])}
    const e = document.querySelector('#zutun li.zt-rot[data-zutun="uhr-verworfen"]'); if (!e?.querySelector('a[href="#/tag/2026-11-18"]')) throw new Error("Zu tun ohne Eintrag zur verdrängten Stempeluhr");
    if (e.scrollWidth > e.clientWidth + 1) throw new Error("Eintrag zur verdrängten Stempeluhr ragt hinaus");
    e.scrollIntoView({block: "center"});`],
  // Karte „Zu tun“ (18.11.2026): rot, gelb und Hinweis gemischt; rote ohne „Nicht mehr zeigen“. Ohne Einträge keine Karte.
  ["start/zutun", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} const k = document.querySelector("#zutun"); if (!k) throw new Error("Karte Zu tun fehlt");
    if (k.querySelector(".zt-rot [data-klick=zutunAus]")) throw new Error("Roter Eintrag mit „Nicht mehr zeigen“");
    if (k.querySelectorAll(".prim").length > 1) throw new Error("Mehr als ein Hauptknopf in der Karte (Design-Fund D1)");`],
  // Kappung der Gleitzeit (23.11.2026): roter Eintrag „Zu tun“ mit Knopf „Übernahme eintragen“ und „gekappt am …“ in der Kachel Gleitzeit
  ["start/gleitzeit-kappung", "start", `const echt0 = api; api = async (m, p, b) => { const r = await echt0(m, p, b); return m === "GET" && p === "/gleitzeit" ? {...r, kappung: {datum: "2026-09-30", verfallen_min: 450, text: "gekappt am 30.09.: 07:30 Std. verfallen"}} : r; };
    ${ZUTUN_ALS([{id: "gleitzeit-kappung", stufe: "rot", text: "Gleitzeit 57:30, am 30.09. verfallen 07:30", knopf: "Übernahme eintragen", ziel: "#/einstellungen/arbeitszeit/2026"}])} await __ruhig();
    if (!document.querySelector('#zutun a[href="#/einstellungen/arbeitszeit/2026"]')) throw new Error("Knopf Übernahme eintragen fehlt");
    if (modulAn("gleitzeit") && !document.querySelector("#inhalt").innerText.includes("gekappt am 30.09.")) throw new Error("Kappung in der Kachel fehlt");`],
  // Kachel „Gleitzeit“ mit laufender Uhr (Auftrag 12.12.2026, N1): Konto und letzter Punkt des Verlaufs (Satz für den Screenreader aus denselben Werten)
  // zählen mit wie „Heute“ und „Diese Woche“ (laufendesKonto: Änderung des Kontos, wenn „Gehen“ jetzt bucht; FEST ist ein Arbeitstag)
  ["start/gleitzeit-laeuft", "start", `${STEMPEL_START} await __ruhig(); if (!modulAn("gleitzeit")) return "entfaellt";
    const k = document.querySelector("#gz-konto"), m = laufendesKonto();
    if (!k) throw new Error("Konto der Kachel Gleitzeit läuft nicht mit"); if (!(m > 0)) throw new Error("Uhr zählt keine Minuten");
    const soll = gzSaldo(+k.dataset.min + m); if (k.textContent !== soll) throw new Error("Konto " + k.textContent + " statt " + soll);
    if (!document.querySelector("#gz-kachel-satz")?.textContent.includes("Stand " + soll)) throw new Error("Bild der Kachel Gleitzeit ohne die laufende Zeit");
    document.querySelector("#inhalt .k-gleitzeit").scrollIntoView({block: "center"});`],
  // Kachel „Freizeitkonto“ mit laufender Uhr an einem freien Tag (Auftrag 14.12.2026, T3): heute (FEST) wird ein eigener freier Tag, „Gehen“ bucht dann
  // ins Freizeitkonto; der Stand zählt laufendeFreizeit mit (freizeit_live von GET /api/stempel)
  ["start/freizeit-laeuft", "start", `if (!modulAn("freizeit") || !modulAn("stempel")) return "entfaellt";
    const __frei = (await (await fetch("api/urlaub/" + zeitHeuteIso().slice(0, 4))).json()).eigene_frei;
    if (await __api("PUT", "/urlaub", {jahr: +zeitHeuteIso().slice(0, 4), eigene_frei: [...__frei, {datum: zeitHeuteIso(), name: "Freier Tag"}]}) !== 200) throw new Error("Freier Tag lässt sich nicht anlegen");
    seitenCacheLeeren(); ${STEMPEL_START} await __ruhig();
    const k = document.querySelector("#fz-konto"), m = laufendeFreizeit();
    if (!k) throw new Error("Stand der Kachel Freizeitkonto läuft nicht mit"); if (!(m > 0)) throw new Error("Uhr zählt nicht ins Freizeitkonto");
    const soll = gzSaldo(+k.dataset.min + m); if (k.textContent !== soll) throw new Error("Freizeitkonto " + k.textContent + " statt " + soll);
    k.closest(".kachel").scrollIntoView({block: "center"});`],
  // Skala der Kachel „Gleitzeit“ (Auftrag 12.12.2026, N10): Stunden links (mit 0 h), Zeitraum unten, Text der Grenzen sichtbar; mindestens 2 px zwischen den Texten, nichts ragt hinaus
  ["start/gleitzeit-skala", "start", `if (!modulAn("gleitzeit")) return "entfaellt";
    ${GZ_SKALA_FREI}`],
  // dieselbe Skala bei doppelter Schrift wie am Gerät (Fund G1, 13.12.2026: „KW 45“ stieß an „KW 46“): Die Texte bleiben mit Lücke getrennt
  ["start/gleitzeit-skala-gross", "start", `if (!modulAn("gleitzeit")) return "entfaellt";
    await __schriftRuhig(2); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    await __schriftRuhig(2);   // das neu gezeichnete Bild trägt wieder die Schrift aus dem CSS; am Gerät ist sie dort schon groß
    const gezeichnet = +document.querySelector("#inhalt .k-gleitzeit svg.gz-verlauf")?.dataset.schrift, gezeigt = parseFloat(getComputedStyle(document.querySelector("#inhalt .k-gleitzeit text.stunde")).fontSize);
    if (Math.abs(gezeichnet - gezeigt) > 0.5) throw new Error("Bild der Kachel Gleitzeit für Schrift " + gezeichnet + " gezeichnet, gezeigt " + gezeigt);
    ${GZ_SKALA_FREI}`],
  // Kachel ohne eingetragene Grenzen (Fund G4, 13.12.2026; am Gerät nur Linie und Fläche ohne Werte): keine Grenze im Bild, Achse nur nach den Werten,
  // Stunden an oberster bzw. unterster Stufe und 0 h, Zeitraum unten, nichts überlappt; nur Plus, nur Minus, gemischt, gemischt bei doppelter Schrift
  ...[["nur-plus", GZ_NUR_PLUS, 1, ["+"]], ["nur-minus", GZ_NUR_MINUS, 1, ["−"]], ["gemischt", GZ_GEMISCHT, 1, ["+", "−"]], ["gross", GZ_GEMISCHT, 2, []]].map(([name, saldo, schrift, seiten]) =>
    [`start/gleitzeit-ohne-grenzen-${name}`, "start", `if (!modulAn("gleitzeit")) return "entfaellt";
    ${GZ_OHNE_GRENZEN(saldo)}${schrift > 1 ? ` await __schriftRuhig(${schrift}); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); await __schriftRuhig(${schrift});` : ""}
    ${GZ_KEINE_GRENZE(`document.querySelector("#inhalt .k-gleitzeit svg.gz-verlauf")`)}
    { const st = [...document.querySelectorAll("#inhalt .k-gleitzeit text.stunde")].map(t => t.textContent);
      for (const v of ${JSON.stringify(seiten)}) if (!st.some(t => v === "−" ? t.startsWith("−") : !t.startsWith("−") && !/^0\s/.test(t))) throw new Error("Stufe " + v + " fehlt: " + st.join(", ")); }
    ${GZ_SKALA_FREI}`]),
  // Auftrag A7 (25.11.2026): viele fehlende Tage (Größtfall, LUECKE_TAGE 31) je als Sprung zum Tag; jeder Link so hoch wie die Knöpfe, kein eigener Listenpunkt
  ["start/zutun-tage", "start", `${ZUTUN_ALS([{...ZUTUN_GEMISCHT[2], text: "22 Arbeitstage ohne Eintrag (seit 23.10.)", knopf: "Nachtragen", ziel: "#/tag/2026-10-23/bearbeiten", fehlend: ["2026-10-23", "2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23"]}])}
    const links = [...document.querySelectorAll("#zutun .zt-tage a")], sichtbar = links.filter(a => a.getClientRects().length);   // gerendert, nicht nur das Attribut (.knoepfe>.btn setzt display)
    if (links.length !== 22) throw new Error("Nicht jeder fehlende Tag hat einen Link: " + links.length);
    if (sichtbar.length !== 8 || sichtbar[0] !== links[14]) throw new Error("Nicht genau die letzten 8 Tage sichtbar: " + sichtbar.length);
    if (!document.querySelector("#zutun .zt-tage [data-klick=zutunAlleTage]")) throw new Error("Knopf „Alle Tage“ fehlt");
    const h = document.querySelector("#zutun li>.knoepfe:not(.zt-tage)>a").getBoundingClientRect().height;   // Knopfhöhe der Fassung (--h); 44 px am Handy misst die Tipp-Prüfung
    if (sichtbar.some(a => a.getBoundingClientRect().height < h - 0.5)) throw new Error("Link eines Tages niedriger als die Knöpfe");
    if (document.querySelectorAll("#zutun li").length !== 1) throw new Error("Tage als eigene Listenpunkte");`],
  // „Alle Tage“ geklickt: alle 22 Tage sichtbar, der Knopf ist weg, der Fokus steht auf dem ältesten Tag
  ["start/zutun-tage-alle", "start", `${ZUTUN_ALS([{...ZUTUN_GEMISCHT[2], text: "22 Arbeitstage ohne Eintrag (seit 23.10.)", knopf: "Nachtragen", ziel: "#/tag/2026-10-23/bearbeiten", fehlend: ["2026-10-23", "2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23"]}])}
    document.querySelector("#zutun [data-klick=zutunAlleTage]").click();
    const links = [...document.querySelectorAll("#zutun .zt-tage a")];
    if (links.some(a => !a.getClientRects().length) || links.length !== 22) throw new Error("Nicht alle Tage aufgeklappt");
    if (document.querySelector("#zutun .zt-alle")) throw new Error("Knopf „Alle Tage“ bleibt stehen");
    if (document.activeElement !== links[0]) throw new Error("Fokus nicht auf dem ältesten Tag");`],
  // Plan 09.12.2026 U3: „Nachtragen“ und ein Tag der Zu-tun-Karte öffnen das Tagesblatt mit „Speichern und weiter (noch 2)“ (echte Klicks; Knopf in einer Zeile, Fund D5)
  ["start/zutun-nachtragen", "start", `${ZUTUN_ALS([{...ZUTUN_GEMISCHT[2], text: "3 Arbeitstage ohne Eintrag (seit 02.11.)", knopf: "Nachtragen", ziel: "#/tag/2026-11-02/bearbeiten", fehlend: ["2026-11-02", "2026-11-03", "2026-11-04"]}])}
    const weiter = () => document.querySelector(zeitDaneben() ? "#tag-daneben #e-weiter" : "#blatt.auf #e-weiter");
    document.querySelector("#zutun li>.knoepfe:not(.zt-tage)>a").click(); await __ruhig(); await __ruhig();
    if (!weiter()?.textContent.endsWith("(noch 2)")) throw new Error("„Nachtragen“ merkt die fehlenden Tage nicht: " + weiter()?.textContent);
    blattZuOhneFrage(); location.hash = "#/"; await __ruhig(); await __ruhig();
    document.querySelector('#zutun .zt-tage a[data-tag="2026-11-03"]').click(); await __ruhig(); await __ruhig();
    if (!weiter()?.textContent.endsWith("(noch 2)")) throw new Error("Tag der Karte merkt die fehlenden Tage nicht: " + weiter()?.textContent);
    const r = document.createRange(); r.selectNodeContents(weiter()); const zeilen = new Set([...r.getClientRects()].map(x => Math.round(x.top))).size;
    if (zeilen > 1) throw new Error("Knopf zum nächsten fehlenden Tag bricht um: " + zeilen + " Zeilen");`],
  // UX-Prüfung 05.12.2026, Punkt 8: je Eintrag ein Hauptknopf, „Später“ und „Nicht mehr zeigen“ nur im Menü „Ausblenden“ (44 px). Quote-Hinweise fehlen nur,
  // wenn ihre Ampel-Kachel warnt: Ampel Monat gelb (Hinweis weg), Ampel Jahr grün (Hinweis bleibt); Antworten nur im Browser gesetzt
  ["start/zutun-kompakt", "start", `${QUOTE_ZWEI} ${ZUTUN_ALS([...ZUTUN_GEMISCHT, {id: "quote-monat", stufe: "gelb", text: "Homeoffice im Monat droht über 80 %.", knopf: "Ansehen", ziel: "#/horest"},
      {id: "quote-grenze", stufe: "gelb", text: "Homeoffice im Jahr droht über 80 %.", knopf: "Ansehen", ziel: "#/jahr"}])} await __ruhig();
    const li = [...document.querySelectorAll("#zutun li")];
    if (li.some(x => [...x.querySelectorAll(":scope>.knoepfe>button, :scope>.knoepfe>a")].length > 2)) throw new Error("Mehr als ein Hauptknopf je Eintrag");
    if (li.some(x => x.querySelector("[data-klick=zutunSpaeter]")?.checkVisibility())) throw new Error("„Später“ ohne Menü sichtbar");
    if ([...document.querySelectorAll("#zutun .zt-mehr>summary")].some(s => s.getBoundingClientRect().height < 44)) throw new Error("Menü „Ausblenden“ unter 44 px");
    if (!document.querySelector('.quote .quote-ampel.ampel-gelb[data-ampel="monat"]') || !document.querySelector('.quote .quote-ampel.ampel-gruen[data-ampel="jahr"]')) throw new Error("Ampeln nicht Monat gelb und Jahr grün");
    if (document.querySelector('#zutun [data-zutun="quote-monat"]')) throw new Error("Quote-Hinweis zum Monat neben gelber Ampel");
    if (!document.querySelector('#zutun [data-zutun="quote-grenze"]')) throw new Error("Quote-Hinweis zum Jahr fehlt neben grüner Ampel");`],
  // Fund D6 (13.12.2026): Das offene Menü steht in eigener Zeile; der Knopf zum Ziel daneben behält seine Breite (sprang vorher auf die volle Zeile)
  ["start/zutun-ausblenden-offen", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} const s = document.querySelector("#zutun .zt-gelb .zt-mehr>summary"), ziel = s.closest(".knoepfe").firstElementChild, vorher = ziel.getBoundingClientRect().width;
    s.click(); await __ruhig();
    if (!document.querySelector("#zutun .zt-gelb [data-klick=zutunAus]")?.checkVisibility()) throw new Error("Menü „Ausblenden“ öffnet nicht");
    if (Math.abs(ziel.getBoundingClientRect().width - vorher) > 0.5) throw new Error("Knopf zum Ziel springt beim Öffnen von „Ausblenden“: " + vorher + " → " + ziel.getBoundingClientRect().width + " px"); s.focus();`, {fokus: true}],
  ["start/zutun-leer", "start", `${ZUTUN_ALS([])} if (document.querySelector("#zutun")) throw new Error("Karte Zu tun ohne Einträge");`],
  // Reihenfolge der Übersicht ab Werk (Entscheidung des Entwicklers 24.11.2026): Heute-Karte, Heute, Diese Woche, Gleitzeit, Zu tun, Quote im Monat, Urlaub;
  // Befund bei anderer Folge.
  ["start/reihenfolge", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} ${KACHEL_TITEL}
    const folge = [document.querySelector("#inhalt .heute-karte"), document.querySelector("#zutun"), kachel("Heute"), kachel("Diese Woche"), kachel("Gleitzeit"), document.querySelector("#zutun-hinweise"), document.querySelector("#inhalt .quote"), kachel("Urlaub")];   // rot und gelb unter Heute, Hinweise am Platz (Bedienung 16.12.2026)
    if (folge.some(e => !e)) throw new Error("Karte der Übersicht fehlt: Nr. " + (folge.findIndex(e => !e) + 1));
    folge.reduce((a, b) => { if (!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)) throw new Error("Reihenfolge der Übersicht falsch"); return b; });`],
  // Übersicht anordnen (22.11.2026): „Gleitzeit“ aus, „Krank“ ganz nach oben (je Gerät gemerkt); „Zu tun“ aus heißt ganz aus (23.11.2026): keine Karte, keine Zahl
  ["start/angeordnet", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["krank"], aus: ["gleitzeit", "zutun"]})); ${ZUTUN_ALS(ZUTUN_GEMISCHT)}
    const kachel = t => [...document.querySelectorAll("#inhalt .kachel-link")].find(a => a.textContent.startsWith(t))?.closest(".kachel");
    if (kachel("Gleitzeit")) throw new Error("Ausgeblendete Kachel Gleitzeit sichtbar");
    const krank = kachel("Krank"), quote = document.querySelector("#inhalt .quote");
    if (!krank || !quote || !(krank.compareDocumentPosition(quote) & Node.DOCUMENT_POSITION_FOLLOWING)) throw new Error("Kachel Krank steht nicht vor der Quote");
    if (document.querySelector("#zutun")) throw new Error("Zu tun aus, trotzdem Einträge auf der Übersicht");
    if (document.querySelector("#nav a[data-t=start] .zahl, #seitennav a[data-t=start] .zahl")) throw new Error("Zahl am Symbol trotz ausgeblendeter Karte Zu tun");`],
  // „Zu tun“ ausgeblendet (23.11.2026): auch rote Einträge nicht oben, keine Zahl; Monat über der Grenze zeigt die Quote-Ampel, obwohl der Dienst ihn in „Zu tun“ meldet
  ["start/zutun-ausgeblendet", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({aus: ["zutun"]})); ${ROT_DATEN}
    ${ZUTUN_ALS([...ZUTUN_GEMISCHT, {id: "quote-monat", stufe: "rot", text: "Diesen Monat über der Grenze.", knopf: "Monat öffnen", ziel: "#/monat"}])}
    if (document.querySelector("#zutun, #inhalt .zt-rot")) throw new Error("Zu tun aus, trotzdem Einträge auf der Übersicht");
    if (document.querySelector("#nav a[data-t=start] .zahl, #seitennav a[data-t=start] .zahl")) throw new Error("Zahl am Symbol trotz ausgeblendeter Karte Zu tun");
    if (!mitGrenze()) return;
    ${MONAT_UEBER_AMPEL}`],
  // Knopf „Kacheln anpassen“ unten auf der Übersicht (Entscheidung des Entwicklers 24.11.2026, vorher „Anordnen“): leise, mit Symbol, mittig, 44 px;
  // führt zur Karte „Kacheln anpassen“ in Einstellungen › Aussehen (oben, Fokus auf der Überschrift)
  ["start/anordnen-knopf", "start", `const a = document.querySelector('#inhalt .anordnen-link a[href="#/einstellungen/aussehen/anordnen"]');
    if (!a) throw new Error("Knopf Kacheln anpassen fehlt");
    if (a.offsetHeight < 44 || a.offsetWidth < 44) throw new Error("Knopf Kacheln anpassen unter 44 px");
    if (a.textContent.trim() !== "Kacheln anpassen") throw new Error("Name für den Screenreader: " + a.textContent);
    if (!a.querySelector("svg[aria-hidden=true]")) throw new Error("Symbol am Knopf Kacheln anpassen fehlt");
    const d = a.getBoundingClientRect(), r = a.closest(".dash").getBoundingClientRect();
    if (Math.abs((d.left + d.right) / 2 - (r.left + r.right) / 2) > 2) throw new Error("Knopf Kacheln anpassen nicht mittig");
    if (a.closest(".dash").lastElementChild !== a.parentElement) throw new Error("Knopf Kacheln anpassen steht nicht unten");
    a.focus(); a.click(); await __ruhig(); await __ruhig();
    const h = document.querySelector("#uebersicht-anordnen h2");
    if (!h || document.activeElement !== h) throw new Error("Fokus nicht auf Kacheln anpassen");
    if (h.getBoundingClientRect().top > innerHeight / 2) throw new Error("Karte Kacheln anpassen nicht oben im Bild");`, {fokus: true}],
  // Kachel „Gleitzeit“ (23.11.2026): führt zur Woche von heute, gleich zur Karte „Gleitzeit-Verlauf“ (oben, Fokus auf der Überschrift), danach die schlichte
  // Adresse der Woche; „Diese Woche“ führt weiter nur zur Woche
  ["start/gleitzeit-sprung", "start", `const link = t => [...document.querySelectorAll("#inhalt .kachel-link")].find(a => a.textContent === t);
    const a = link("Gleitzeit"); if (!a) return "entfaellt";
    if (a.getAttribute("href") !== "#/woche/gleitzeit") throw new Error("Ziel der Kachel Gleitzeit: " + a.getAttribute("href"));
    if (link("Diese Woche") && link("Diese Woche").getAttribute("href") !== "#/woche") throw new Error("Ziel der Kachel Diese Woche geändert");
    a.focus(); a.click(); await __ruhig(); await __ruhig();
    const h = document.querySelector("#gz-verlauf-titel");
    if (!h || document.activeElement !== h) throw new Error("Fokus nicht auf dem Gleitzeit-Verlauf");
    if (h.getBoundingClientRect().top > innerHeight / 2) throw new Error("Gleitzeit-Verlauf nicht oben im Bild");
    if (location.hash !== zeitAdresse("woche", zeitHeuteIso())) throw new Error("Adresse danach: " + location.hash);`, {fokus: true}],
  // Zahl am Symbol (aufbau.md 5): drei sichtbare Einträge, Abzeichen an „Übersicht“ in der Tableiste sichtbar und nicht abgeschnitten
  // Monat über der Grenze ohne „Zu tun“-Eintrag dazu (23.11.2026; seit 26.11.2026 zeigt es die Quote-Ampel statt einer Warnkarte)
  ["start/warnung-unter-quote", "start", `if (!mitGrenze()) return "entfaellt"; ${ROT_DATEN} ${ZUTUN_ALS([])}
    ${MONAT_UEBER_AMPEL}
    // Ringe schmal untereinander, ab 860 px Spalte nebeneinander (Monat links, Jahr rechts; Entscheidung des Entwicklers 02.12.2026)
    const q = [...document.querySelectorAll("#inhalt .dash .quote")], zwei = parseFloat(getComputedStyle(document.querySelector("#inhalt .dash")).width) >= ${QUOTE_SPALTEN_AB};
    if (q.length === 2 && (zwei ? q[0].offsetTop !== q[1].offsetTop || q[1].offsetLeft <= q[0].offsetLeft : q[0].offsetLeft !== q[1].offsetLeft || q[1].offsetTop <= q[0].offsetTop)) throw new Error("Ringe nicht " + (zwei ? "nebeneinander" : "untereinander"));
    q[0]?.scrollIntoView({block: "start"});`],
  // Kacheln in Gruppen (Plan 09.12.2026, D1; Name von früher „paarweise“): eigene Anordnung mit getrennten Gruppen. Befund, wenn die Lesereihenfolge nicht die
  // des Bildes ist, eine Reihe eine Lücke lässt, Karten einer Reihe verschieden hoch sind, eine Gruppe mehr Kacheln je Reihe zeigt als ihre Spalten
  // (schmal Heute | Woche, breit zu dritt; Konten zu dritt) oder eine Kachel schmaler als ihre Mindestbreite ist.
  ["start/kacheln-paarweise", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["woche", "urlaub", "krank", "gleitzeit", "freizeit", "monat", "jahr"], aus: ["zutun", "jahreswechsel"]}));
    seitenCacheLeeren(); await zeigen(); await __ruhig(); ${KACHEL_REIHEN} ${MINDESTBREITE}
    for (const g of d.querySelectorAll(".kachelreihe")) { const sp = +getComputedStyle(g).getPropertyValue("--spalten"), n = new Set([...g.children].map(k => Math.round(k.getBoundingClientRect().top)));
      if (Math.ceil(g.children.length / sp) > n.size && getComputedStyle(g.firstElementChild).fontSize === getComputedStyle(d).fontSize) throw new Error("Gruppe " + g.className + " mit mehr als " + sp + " Kacheln je Reihe"); }
    d.querySelector(".kachelreihe")?.scrollIntoView({block: "start"});`],
  // Dasselbe mit doppelter Schrift in den Kacheln der Gruppen: wer nicht mehr passt, steht allein in seiner Reihe; nichts ragt aus seiner Kachel
  ["start/kacheln-grosse-schrift", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["woche", "urlaub", "krank", "gleitzeit", "freizeit"], aus: ["zutun", "jahreswechsel"]}));
    seitenCacheLeeren(); await zeigen(); await __ruhig();
    // nur die Kacheln der Gruppen doppelt (wie __schrift, aber ohne Leiste und Heute: die prüft die Kombination schrift200 selbst); ohne die Linie der Gleitzeit
    [...document.querySelectorAll("#inhalt .dash .kachelreihe>.kachel, #inhalt .dash .kachelreihe>.kachel :not(svg, svg *)")].map(e => [e, parseFloat(getComputedStyle(e).fontSize)]).forEach(([e, g]) => { e.style.fontSize = g * 2 + "px"; e.__gr = 1; });
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); ${KACHEL_REIHEN} ${MINDESTBREITE}
    const klein = [...d.querySelectorAll(".kachelreihe>.kachel")]; if (!klein.length) return "entfaellt";
    for (const k of klein) { const r = k.getBoundingClientRect();
      for (const t of k.querySelectorAll("b, small, .kachel-link")) if (t.getBoundingClientRect().right > r.right + 1 || t.scrollWidth > t.clientWidth + 1) throw new Error("Text ragt aus der Kachel: " + t.textContent.trim().slice(0, 30)); }
    klein[0].scrollIntoView({block: "start"});`],
  // Band der laufenden Stempeluhr: nicht auf der Übersicht (Karte „Heute“ zeigt dasselbe), auf anderen Seiten schon
  ["start/stempel-ohne-band", "start", `${STEMPEL_START} await __ruhig(); const b = () => document.querySelector("#stempel-banner");
    if (b()?.checkVisibility()) throw new Error("Band auf der Übersicht sichtbar");
    location.hash = "#/woche"; await __ruhig(); if (!b()?.checkVisibility()) throw new Error("Band auf der Woche fehlt");
    location.hash = "#/start"; await __ruhig();`],
  ["start/zahl-am-symbol", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT.slice(1, 4))} const z = document.querySelector("#nav a[data-t=start] .zahl");
    if (!z || z.textContent !== "3") throw new Error("Zahl am Symbol fehlt oder falsch: " + (z?.textContent ?? "keine"));
    const r = z.getBoundingClientRect(), n = document.querySelector("#nav").getBoundingClientRect();
    if (!r.width || r.left < n.left || r.right > n.right || r.top < n.top || r.bottom > n.bottom) throw new Error("Zahl am Symbol abgeschnitten");`, {nur: "handy"}],
  // Klickbare Kachel (design.md 3.2, 3.13, F-KZ3): Fokus auf dem Link der ersten Kachel; der Ring sitzt an der Kachel, der Link selbst hat keinen eigenen Umriss
  ["start/kachel-fokus", "start", `const l = document.querySelector("#inhalt .kachel-link"); if (!l) throw new Error("Kachel mit Link fehlt"); l.focus(); await __ruhig();
    const k = l.closest(".kachel.klickbar"), s = getComputedStyle(k), sl = getComputedStyle(l);
    if (s.outlineStyle !== "solid" || parseFloat(s.outlineWidth) < 2) throw new Error("Fokus-Ring sitzt nicht an der Kachel (Umriss der Kachel: " + s.outlineStyle + " " + s.outlineWidth + ")");
    if (sl.outlineStyle === "solid" && parseFloat(sl.outlineWidth) > 0) throw new Error("Link zeigt neben dem Ring der Kachel einen eigenen Umriss");`, {fokus: true}],
  // Erklärung einer Kachel (F-KZ1, F-KZ3): Der Hilfe-Knopf liegt neben dem Link, ein Tipp öffnet das Erklär-Fenster und wechselt nicht die Seite.
  // Entfällt, solange keine klickbare Kachel eine Erklärung hat (Parameter erkl ist noch nicht eingebaut).
  ["start/kachel-hilfe", "start", `const b = document.querySelector("#inhalt .kachel.klickbar .hilfe-knopf"); if (!b) return "entfaellt"; const vorher = location.hash; b.click(); await __ruhig();
    if (!document.querySelector(":popover-open")) throw new Error("Erklärung der Kachel geht nicht auf");
    if (location.hash !== vorher) throw new Error("Hilfe-Knopf der Kachel wechselt die Seite (" + vorher + " → " + location.hash + ")");`, {fokus: true}],
  // Antippen (design.md 3.14): Die Maustaste liegt auf der ersten klickbaren Kachel (:active); das Bild zeigt den gedrückten Zustand
  ["start/kachel-gedrueckt", "start", `document.querySelector("#inhalt .kachel.klickbar").scrollIntoView({block: "center"});`, {druecke: "#inhalt .kachel.klickbar"}],
  // Alte Adressen (aufbau.md 2): je Zeile aus ALTE_ADRESSEN und für eine unbekannte Unterseite der Einstellungen landet die Adresse in einem Schritt am Ziel
  ["start/weiterleitungen", "start", `const falsch = [];
    for (const [alt, neu] of [...Object.entries(ALTE_ADRESSEN), ["einstellungen/xyz", "einstellungen"]]) {
      location.hash = "#/" + alt; await __ruhig(); if (location.hash !== "#/" + neu) falsch.push(alt + " → " + location.hash); }
    location.hash = "#/start"; await __ruhig();
    if (falsch.length) throw new Error("Weiterleitung falsch: " + falsch.join(", "));`],
  // Bilder fürs Wiki (23.11.2026): Zu tun mit neuer Version (Text wie kern/zutun.py _update) und mit „Später“ im Fokus (nichts geklickt)
  // Windows-App seit 06.12.2026: „Jetzt aktualisieren“ öffnet die Zip des neuesten Release, Text mit Hinweis wie update.HINWEIS (Tippfläche misst die Prüfung selbst)
  ["start/zutun-neue-version", "start", `${ZUTUN_ALS([{id: "update-da", stufe: "info", text: "Version 20261201.1200 ist erschienen. Du hast 20261118.1200. App beenden, die Zip in einen neuen Ordner entpacken und dort Zeiterfassung.exe starten. Deine Daten bleiben.", knopf: "Jetzt aktualisieren", ziel: WINDOWS_DATEI, version: "20261201.1200"}])}
    const jetzt = [...document.querySelectorAll("#zutun a")].find(e => e.textContent === "Jetzt aktualisieren");
    if (!jetzt || jetzt.getAttribute("href") !== "${WINDOWS_DATEI}") throw new Error("Zu tun ohne „Jetzt aktualisieren“ zur Zip");
    if (!document.querySelector('#zutun a[href$="/wiki/Neu-in-20261201.1200"]')) throw new Error("Zu tun ohne „Was ist neu?“ zur neuen Version");`],
  // Server (Docker) seit 06.12.2026: denselben Hinweis bekommen nur Admins, mit der Zip des Servers und dem Verweis auf die Anleitung (update.HINWEIS["server"])
  ["start/zutun-neue-version-server", "start", `${ZUTUN_ALS([{id: "update-da", stufe: "info", text: "Version 20261201.1200 ist erschienen. Du hast 20261118.1200. Vorher data/ und ablage/ sichern, dann app/ und anmeldedienst/ ersetzen. Anleitung im Wiki: „Server (Docker)“, Abschnitt „Neue Version installieren“.", knopf: "Jetzt aktualisieren", ziel: SERVER_DATEI, version: "20261201.1200"}])}
    const jetzt = [...document.querySelectorAll("#zutun a")].find(e => e.textContent === "Jetzt aktualisieren");
    if (!jetzt || jetzt.getAttribute("href") !== "${SERVER_DATEI}") throw new Error("Zu tun ohne „Jetzt aktualisieren“ zur Zip des Servers");`],
  ["start/zutun-anderes-geraet", "start", `${ZUTUN_ALS([{id: "update-anderes-geraet", stufe: "info", text: "Ein anderes Gerät nutzt schon Version 20261201.1200. Bitte auch hier aktualisieren.", knopf: "Aktualisieren", ziel: "#/hilfe", version: "20261201.1200"}])}
    if (!document.querySelector("#zutun")?.innerText.includes("Ein anderes Gerät nutzt schon")) throw new Error("Zu tun ohne Eintrag zur Version des anderen Geräts");`],
  // Prüfung A6 Runde 2: Android ohne „Unbekannte Apps installieren“: der Erlaubnis-Hinweis steht einmal, auch bei zwei Einträgen mit Version
  ["start/zutun-update-erlaubnis", "start", `PLATTFORM = "android"; window.ZeiterfassungHuelle = {updateErlaubt: () => false, updateErlaubnisOeffnen() {}}; ${ZUTUN_ALS([{id: "update-da", stufe: "info", text: "Version 20261201.1200 ist erschienen. Du hast 20261118.1200.", knopf: "Aktualisieren", ziel: "#/einstellungen/geraete", version: "20261201.1200"}, {id: "update-anderes-geraet", stufe: "info", text: "Ein anderes Gerät nutzt schon Version 20261201.1200. Bitte auch hier aktualisieren.", knopf: "Aktualisieren", ziel: "#/einstellungen/geraete", version: "20261201.1200"}])}
    if (document.querySelectorAll("#zutun [data-klick=updateErlaubnisOeffnen]").length !== 1) throw new Error("Knopf „Einstellung öffnen“ fehlt oder steht doppelt");`],
  ["start/zutun-spaeter-fokus", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} document.querySelector("#zutun .zt-gelb .zt-mehr>summary").click(); await __ruhig(); const k = document.querySelector("#zutun .zt-gelb [data-klick=zutunSpaeter]");
    if (!k || !k.closest("li").querySelector("[data-klick=zutunAus]")) throw new Error("Gelber Eintrag ohne „Später“ und „Nicht mehr zeigen“"); k.focus();`, {fokus: true}],
  // Tastatur: der erste Tab zeigt „Zum Inhalt springen“ oben links
  ["start/sprung-fokus", "start", `const s = document.querySelector("#sprung"); s.focus(); await __ruhig();
    if (!s.checkVisibility() || s.getBoundingClientRect().height < 1) throw new Error("„Zum Inhalt springen“ bei Fokus nicht sichtbar");`, {fokus: true, nur: "web"}],
  // Modul Stempeluhr aus (nur im Browser, die Demo sperrt Regel-Änderungen): in der Karte Heute bleibt „Heute eintragen“, kein „Kommen“
  ["start/stempel-modul-aus", "start", `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), "stempel"]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt [data-klick=heuteEintragen]") || document.querySelector("#inhalt .heute-karte [data-klick=stempelBlatt]")?.checkVisibility()) throw new Error("Ohne Stempeluhr: „Heute eintragen“ fehlt oder „Kommen“ steht noch da");`],
  // Windows-App beim ersten Start: Frage nach dem Browser (Antwort von GET /desktop/browser vorgetäuscht, nichts gewählt)
  ["start/browser-wahl", "start", `const echt = api; api = (m, p, b) => m === "GET" && p === "/desktop/browser" ? Promise.resolve({desktop: true, wahl: "", vorhanden: ["edge", "chrome", "firefox"]}) : echt(m, p, b);
    await zeigen(); await __ruhig();
    const k = [...document.querySelectorAll("#inhalt .card h2")].find(h => h.textContent === "Welchen Browser bevorzugst du?")?.closest(".card");
    if (!k || k.querySelectorAll("[data-klick=browserWaehlen]").length !== 4) throw new Error("Frage nach dem Browser fehlt");`],
  // Web-App in Safari am iPhone (nicht als App abgelegt): Band „Als App ablegen“ (darstellung.js heimBand)
  ["start/als-app-ablegen", "start", `PLATTFORM = "browser"; alsApp = () => false; Object.defineProperty(navigator, "userAgent", {get: () => "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)", configurable: true});
    await zeigen(); await __ruhig();
    if (![...document.querySelectorAll(".demo-band")].some(b => b.innerText.includes("Als App ablegen"))) throw new Error("Band „Als App ablegen“ fehlt");`, {nur: "handy"}],
  ["start/menue", "start", `document.querySelector("#menue").click();`, {nur: "handy"}],
  // Usability 09.12.2026, U13: Menü in „Oft“ (Monatsnachweis, Sicherung, Synchronisieren) und „Mehr“; ein Bereich, dessen Seiten alle unter „Oft“ stehen, fehlt in „Mehr“
  ["start/menue-oft", "start", `PLATTFORM = "browser"; speicher.s("ho_gesichert", new Date(Date.now() - 3 * 864e5).toISOString()); document.querySelector("#menue").click(); await __ruhig();
    const titel = [...document.querySelectorAll("#blatt-inh .menue-gruppe")].map(h => h.textContent);
    if (titel.join("|") !== "Oft|Mehr|Ansicht und Hilfe") throw new Error("Gruppen fehlen: " + titel);
    const ansicht = [...document.querySelectorAll("#blatt-inh .menue")][2].querySelectorAll("button");
    if ([...ansicht].map(k => k.dataset.klick || k.id).join() !== "farbeUmschalten,zumHeutigenTag,menue-hilfe") throw new Error("„Ansicht und Hilfe“ falsch");
    if (document.querySelector('#blatt-inh a[href="#/hilfe"]')) throw new Error("Hilfe doppelt im Menü");
    if ([...ansicht].some(k => k.getBoundingClientRect().height < 44)) throw new Error("Eintrag unter 44 px");
    const [oft, mehr] = [...document.querySelectorAll("#blatt-inh .menue")].map(g => [...g.querySelectorAll("a")].map(a => a.getAttribute("href")));
    if (!oft.includes("#/monatsnachweis") || !oft.includes("#/sicherung") || oft.some(h => !["#/monatsnachweis", "#/sicherung", "#/sync"].includes(h))) throw new Error("„Oft“ falsch: " + oft);
    if (mehr.includes("#/daten") && oft.includes("#/sync")) throw new Error("Bereich Daten doppelt unter „Mehr“");
    if (mehr.includes("#/auswertung")) throw new Error("„Auswertung“ unter „Mehr“ öffnet wieder den Monatsnachweis");
    const unter = document.querySelector('#blatt-inh a[href="#/sicherung"] small');
    if (!unter || !/vor\\s3\\sTagen/.test(unter.textContent)) throw new Error("Sicherung ohne „zuletzt gesichert“: " + unter?.textContent);
    if ([...document.querySelectorAll("#blatt-inh .menue a")].some(a => a.getBoundingClientRect().height < 44)) throw new Error("Eintrag unter 44 px");`, {nur: "handy"}],
  // D12: „Ansicht und Hilfe“ im Menü wirkt wie die Kopf-Symbole vorher: Hell/Dunkel schaltet um (und schließt das Menü), „Zum heutigen Tag“ öffnet den Tag
  ["start/menue-ansicht", "start", `const tippen = async a => { document.querySelector("#menue").click(); await __ruhig(); document.querySelector(\`#blatt-inh button[data-klick="\${a}"]\`).click(); await __ruhig(); };
    const vorher = document.documentElement.dataset.theme; await tippen("farbeUmschalten");
    if (document.documentElement.dataset.theme === vorher || document.querySelector("#blatt.auf")) throw new Error("Hell/Dunkel im Menü schaltet nicht um oder Menü bleibt offen");
    await tippen("farbeUmschalten"); if (document.documentElement.dataset.theme !== vorher) throw new Error("Hell/Dunkel zurück fehlt");
    await tippen("zumHeutigenTag"); if (location.hash !== "#/tag/" + zeitHeuteIso()) throw new Error("„Zum heutigen Tag“ öffnet " + location.hash);
    location.hash = "#/start"; await __ruhig(); document.querySelector("#menue").click();`, {nur: "handy"}],
  // U13 in der Android-App: „Zuletzt gesichert“ aus der letzten verschlüsselten Sicherung (GET /handysicherung), nachgetragen ins offene Menü
  ["start/menue-oft-android", "start", `PLATTFORM = "android"; const echtH = api; api = (m, p, b) => p === "/handysicherung" ? Promise.resolve({letzte: {ok: true, zeit: new Date(Date.now() - 2 * 864e5).toISOString()}}) : echtH(m, p, b);
    document.querySelector("#menue").click(); await __ruhig();
    const unter = document.querySelector('#blatt-inh a[href="#/sicherung"] small');
    if (!unter || !/vor\\s2\\sTagen/.test(unter.textContent)) throw new Error("Android ohne „zuletzt gesichert“: " + unter?.textContent);`, {nur: "handy"}],
  // Hinter dem Anmeldedienst (18.11.2026): „Abmelden“ in der Leiste, in der Seitenleiste und im Menü; der Name kommt sonst im Kopf X-Zeiterfassung-Person
  ["start/abmelden", "start", `abmeldenKnopf("Anna%20Beispiel");`],
  ["start/abmelden-menue", "start", `abmeldenKnopf("Anna%20Beispiel"); document.querySelector("#menue").click();`, {nur: "handy"}],
  // Barrierefreiheit (22.11.2026): App beenden ist ein echter Knopf (Abmelden: start/abmelden-menue; beides zugleich gibt es nicht, Desktop hat keinen Anmeldedienst), „Schließen“ schließt das Menü und gibt den Fokus an „Menü“ zurück
  ["start/menue-schliessen", "start", `beendenKnopf(); const m = document.querySelector("#menue"); m.focus(); m.click(); await __ruhig();
    if (document.querySelector("#blatt-inh a[role=button], #seitennav a[role=button]")) throw new Error("Anker als Knopf: Enter und Leertaste gehen nicht");
    const zu = document.querySelector("#blatt-inh .knoepfe button[data-klick=blattZu]"); if (!zu) throw new Error("Menü ohne Schließen-Knopf");
    zu.click(); await __ruhig();
    if (document.querySelector("#blatt.auf") || document.activeElement !== m) throw new Error("Schließen lässt das Menü offen oder verliert den Fokus");
    document.querySelector("#menue").click();`, {nur: "handy"}],
  // Kommen-Blatt: eine Knopfreihe (Kommen, dann „Heute von Hand eintragen“), zentrierter Hinweis über die Klasse
  ["start/stempel-blatt", "start", `stempelBlatt(); await __ruhig(); const r = document.querySelectorAll("#blatt-inh .knoepfe");
    if (r.length !== 1 || [...r[0].children].map(b => b.id).join() !== "s-start,s-hand") throw new Error("Knöpfe nicht in einer Reihe: Kommen, von Hand");
    if (!document.querySelector("#blatt-inh .hinweis.mitte")) throw new Error("Hinweis nicht zentriert");`],
  ["start/stempel-fehler", "start", `stempelBlatt(); __f("#s-beginn", "25:99"); document.querySelector("#s-start").click();`],
  ["start/stempel-beginn-fokus", "start", `stempelBlatt(); document.querySelector("#s-beginn").focus();`, {fokus: true}],
  // Bedienung 16.12.2026, Punkt 1: Kommen belegt den zuletzt gebuchten Ort vor (letzter_ort von GET /api/stempel; hier Büro vorgetäuscht)
  ["start/kommen-ort-buero", "start", `stempelDaten = {...stempelDaten, laeuft: false, letzter_ort: "dst"}; stempelBlatt(); await __ruhig();
    if (!einOrt() && document.querySelector("#s-art button.on")?.dataset.v !== "dst") throw new Error("Ort beim Kommen nicht wie zuletzt gebucht (Büro)");`],
  // Punkt 13: Kommen ohne Verbindung bietet „Mit hh:mm erneut versuchen“ an (Zeit des ersten Tipps); nur angezeigt, nichts gebucht
  ["start/offline-erneut", "start", `const echt = api; api = async (m, p, b) => { if (m === "POST" && p === "/stempel" && b?.aktion === "start") throw Object.assign(new Error("Keine Verbindung zur App. Deine Eingabe ist nicht gespeichert. Bitte die Verbindung prüfen und es noch einmal versuchen."), {ohneNetz: true}); return echt(m, p, b); };
    schnellKommen(); await __ruhig(); document.querySelector("#k-dst")?.click(); await __ruhig();
    if (!document.querySelector("#s-fehler .fehler")) throw new Error("Meldung ohne Verbindung fehlt");
    const k = document.querySelector("#s-fehler #k-erneut"); if (!k || !/^Mit \\d\\d:\\d\\d erneut versuchen$/.test(k.textContent)) throw new Error("Knopf „Mit hh:mm erneut versuchen“ fehlt");`],
  // Punkt 4: rote und gelbe Einträge direkt unter der Karte Heute, Hinweise am Platz der Karte
  ["start/zutun-oben", "start", `${ZUTUN_ALS(ZUTUN_GEMISCHT)} await __ruhig(); const k = document.querySelector("#zutun");
    if (!k || !k.previousElementSibling?.matches(".heute-karte")) throw new Error("Zu tun mit roten und gelben Einträgen nicht direkt unter Heute");
    if (k.querySelector("li.zt-info")) throw new Error("Hinweis in der Karte oben");
    if (!document.querySelector('#zutun-hinweise li.zt-info[data-zutun="admin-papierkorb"]')) throw new Error("Hinweis nicht am Platz der Karte");`],
  ["start/stempel-laeuft", "start", `stempelBlatt(); __f("#s-beginn", "08:00"); document.querySelector("#s-start").click();`],
];
export const DEMO_GEHEN = [
  // Auftrag 29.11. leiste: P3 „Gehen (10:30)“ nennt die Uhrzeit von jetzt (nicht den Beginn), der Name für den Screenreader „Gehen, jetzt 10:30, Stempeluhr öffnen“ (UX-Prüfung 05.12.2026: die Stempel-Taste bucht sofort und heißt anders); „Homeoffice seit“ bleibt in der Karte
  ["start/gehen-uhrzeit", "start", `${STEMPEL_START} await __ruhig(); const k = document.querySelector("#inhalt .heute-karte #hk-gehen"), jetzt = jetztZeit();
    if (k?.textContent !== "Gehen (" + jetzt + ")") throw new Error("Knopf Gehen: " + k?.textContent);
    if (k.getAttribute("aria-label") !== "Gehen, jetzt " + jetzt + ", Stempeluhr öffnen") throw new Error("Name des Knopfs: " + k.getAttribute("aria-label"));
    const fab = document.querySelector("#fab")?.getAttribute("aria-label"); if (fab === k.getAttribute("aria-label")) throw new Error("Stempel-Taste und Knopf der Karte heißen gleich: " + fab);
    if (!/Homeoffice seit 08:00/.test(document.querySelector("#inhalt .heute-karte").textContent.replace(/ /g, " "))) throw new Error("„Homeoffice seit 08:00“ fehlt in der Karte");`],
  // P16 neu (Entscheidung des Entwicklers 30.11.2026, vorher Kreis bzw. weiße Pille): aktiver Eintrag der Tableiste (Handy) und der Seitenleiste (Rechner)
  // als getönte Pille um Symbol und Text, beide in --acc-fg; kein Kreis, kein Fett. Jeder Eintrag der Tableiste einmal aktiv: kein Eintrag und nicht die
  // Stempel-Taste verrückt sich. Fokus-Ring am Eintrag. Kontrast von Schrift (4,5:1) und Symbol (3:1) auf der Pille (seit 10.12.2026 nur Standard-Akzent und -Hintergrund) × Glas an/aus.
  ["start/leiste-aktiv-pille", "start", `await __ruhig(); const handy = document.body.dataset.design === "handy", wahl = handy ? "#nav a" : "#seitennav a";
    const F = designFarbe, ueber = (o, u) => [0, 1, 2].map(i => o[i] * o[3] + u[i] * (1 - o[3])).concat(1);
    const hell = c => { const g = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * g(c[0]) + 0.7152 * g(c[1]) + 0.0722 * g(c[2]); };
    const kontrast = (a, b) => (Math.max(hell(a), hell(b)) + 0.05) / (Math.min(hell(a), hell(b)) + 0.05);
    const wert = css => { const i = document.createElement("i"); i.style.cssText = "position:absolute;visibility:hidden;color:" + css; document.body.append(i); const c = getComputedStyle(i).color; i.remove(); return c; };
    const grund = e => { const p = document.createElement("i"); p.style.cssText = "position:absolute;visibility:hidden;background-color:var(--bg-schlimm, var(--bg))"; document.body.append(p);
      let c = F(getComputedStyle(p).backgroundColor); p.remove(); c[3] = 1; const kette = []; for (let k = e; k; k = k.parentElement) kette.unshift(k);
      for (const k of kette) { const b = F(getComputedStyle(k).backgroundColor); if (b[3] > 0) c = ueber(b, c); } return c; };
    const pruefe = wo => { const a = document.querySelector(wahl + ".on"); if (!a) throw new Error("Kein aktiver Eintrag: " + wo);
      document.querySelectorAll(wahl + ", " + wahl + " svg").forEach(e => e.getAnimations().forEach(x => x.finish()));   // Übergang (bei reduzierter Bewegung .01 ms) steht im Prüf-Chrome sonst still
      const st = getComputedStyle(a), sv = getComputedStyle(a.querySelector("svg")), soll = wert("var(--acc-fg)");
      if (F(st.backgroundColor)[3] === 0) throw new Error("Aktiver Eintrag ohne Pille: " + wo);
      if (st.color !== soll || sv.color !== soll) throw new Error(\`Schrift \${st.color} / Symbol \${sv.color} nicht in --acc-fg \${soll}: \${wo}\`);
      if (handy && getComputedStyle(a, "::before").content !== "none") throw new Error("Kreis hinter dem Symbol noch da: " + wo);
      const g = grund(a), kt = kontrast(ueber(F(st.color), g), g), ks = kontrast(ueber(F(sv.color), g), g);
      const kp = kontrast(g, grund(a.parentElement));
      if (kp < (getComputedStyle(document.documentElement).colorScheme === "dark" ? ${PILLE_ABHEBUNG.dunkel} : ${PILLE_ABHEBUNG.hell})) throw new Error(\`Pille hebt sich nur \${kp.toFixed(2)}:1 von der Leiste ab: \${wo}\`);
      if (kt < 4.5 || ks < 3) throw new Error(\`Kontrast auf der Pille \${kt.toFixed(2)} (Schrift) / \${ks.toFixed(2)} (Symbol): \${wo}\`); return a; };
    const a = pruefe("Ausgang"), andere = [...document.querySelectorAll(wahl)].find(x => x !== a && x.offsetParent);
    if (getComputedStyle(a).fontWeight !== getComputedStyle(andere).fontWeight) throw new Error("Aktiver Eintrag fett: Text wird breiter");
    const b = a.getBoundingClientRect(); if (b.height < 44 || b.width < 44) throw new Error(\`Tippfläche unter 44 px: \${b.width} × \${b.height}\`);
    const lage = () => [...document.querySelectorAll(handy ? "#nav a, #nav .fab" : "#seitennav a")].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round).join(","); }).join(" ");
    const vorher = lage();
    if (handy) { for (const t of ["zeit", "homeoffice", "abwesenheit", "start"]) { const l = document.querySelector(\`#nav a[data-t=\${t}]\`); if (!l?.offsetParent) continue;
      l.click(); await __ruhig(); if (!l.matches(".on")) throw new Error("Eintrag nicht aktiv nach Klick: " + t); pruefe(t);
      if (lage() !== vorher) throw new Error(\`Tableiste springt beim Wechsel auf \${t}: \${vorher} -> \${lage()}\`); } }
    // Seit 10.12.2026 nur Standard-Hintergrund und Standard-Akzent (Entscheidung des Entwicklers), Glas an und aus
    const alt = speicher.l("ho_glas", "an");
    try { for (const g of ["an", "aus"]) { speicher.s("ho_glas", g); darstellung(); await __ruhig(); pruefe(\`Glas \${g}\`); } }
    finally { speicher.s("ho_glas", alt); darstellung(); await __ruhig(); }
    const f = document.querySelector(wahl + ".on"); f.focus({focusVisible: true}); await __ruhig();
    if (f.matches(":focus-visible") && getComputedStyle(f).outlineStyle !== "solid") throw new Error("Kein Fokus-Ring am aktiven Eintrag"); f.blur();`],
  // Auftrag 29.11. leiste: P17/P18 Reihenfolge der Symbole; seit Plan 09.12.2026 (D12, D15) sichtbar je Design nach KOPF_SYMBOLE. „Heute“ (am Handy im Menü,
  // am Rechner im Kopf) öffnet die Seite Tag mit heute
  ["start/kopfleiste-reihenfolge", "start", `document.querySelector("#sync-symbol").hidden = false; await __ruhig();
    const soll = ${JSON.stringify(KOPF_SYMBOLE)}[document.body.dataset.design];
    const ist = [...document.querySelectorAll(".kopfleiste > button")].filter(e => e.offsetWidth).sort((x, y) => x.getBoundingClientRect().left - y.getBoundingClientRect().left).map(e => e.id);
    if (ist.join() !== soll.join()) throw new Error("Reihenfolge: " + ist.join(", "));
    zumHeutigenTag(); await __ruhig(); if (location.hash !== "#/tag/" + zeitHeuteIso()) throw new Error("Heute öffnet nicht den Tag: " + location.hash);
    if (seitenName() !== "tag" || zeitDatum !== zeitHeuteIso()) throw new Error("Seite Tag zeigt nicht heute: " + seitenName() + " " + zeitDatum);
    location.hash = "#/start"; await __ruhig();`],
  // UX-Prüfung 05.12.2026 Punkt 12: feste Plätze der Kopf-Symbole. Auf einer Unterseite mit Zurück-Pfeil und auf der Hilfe stehen die sichtbaren
  // Kopf-Symbole an derselben Stelle wie auf der Übersicht (nichts fällt weg)
  ["start/kopfleiste-feste-plaetze", "start", `const ids = ["suche-knopf", "sync-symbol", "farb-knopf", "zu-heute", "menue"];
    const lage = () => Object.fromEntries(ids.map(i => [i, document.getElementById(i)]).filter(([, e]) => e.offsetWidth).map(([i, e]) => [i, Math.round(e.getBoundingClientRect().left)]));
    const start = lage(); if (!start["suche-knopf"]) throw new Error("Lupe fehlt auf der Übersicht");
    try { for (const ziel of ["#/einstellungen/aussehen", "#/hilfe"]) { location.hash = ziel; await __ruhig(); const hier = lage();
      for (const [i, x] of Object.entries(start)) if (hier[i] !== x) throw new Error(\`\${i} auf \${ziel} bei \${hier[i]} statt \${x}\`); } }
    finally { location.hash = "#/start"; await __ruhig(); }`],
  ["start/stempel-gehen-blatt", "start", `${STEMPEL_START} stempelBlatt();`],
  ["start/stempel-gehen-fehler", "start", `${STEMPEL_START} stempelBlatt(); __f("#s-ende", "07:00"); __f("#s-pause", "99:99"); document.querySelector("#s-stop").click();`],
  ["start/stempel-gehen-ende-vor-beginn", "start", `${STEMPEL_START} stempelBlatt(); __f("#s-ende", "07:00"); __f("#s-pause", "0:30"); document.querySelector("#s-stop").click();`],
  // Gehen mit gültigem Ende bucht Zeit: Beleg, dass danach der volle Reset läuft (STEMPEL_AUS stellt nur Kommen und Verwerfen wieder her)
  ["start/stempel-gehen-ok", "start", `${STEMPEL_START} stempelBlatt(); __f("#s-ende", "10:00"); document.querySelector("#s-stop").click();`],
  ["start/frage-verwerfen", "start", `stempelBlatt(); if (!document.querySelector("#s-weg")) { __f("#s-beginn", "08:00"); document.querySelector("#s-start").click(); await __ruhig(); stempelBlatt(); } document.querySelector("#s-weg").click(); await __ruhig();`, {fokus: true}],   // eigene Rückfrage (statt confirm), Fokus auf „Abbrechen“; startet die Uhr selbst
  // Auftrag 05.12.2026: „Laufende Zeit verwerfen“ steht als Textknopf unter der Reihe; die Rückfrage legt den zerstörenden Knopf nicht dorthin, wo der Tipp
  // eben lag, der sichere Knopf („Zurück“) hat den Fokus und steht unten am Daumen; ein Tipp gleich nach dem Öffnen bleibt ohne Wirkung
  ["start/frage-verwerfen-daumen", "start", `${STEMPEL_START} stempelBlatt(); await __ruhig(); const weg = document.querySelector("#s-weg");
    if (!weg || weg.closest(".knoepfe") || weg.getBoundingClientRect().height < 44) throw new Error("„Laufende Zeit verwerfen“ in der Reihe der Hauptknöpfe oder unter 44 px");
    const w = weg.getBoundingClientRect(); weg.click();
    document.querySelector("#blatt.auf #frage-ja").dispatchEvent(new MouseEvent("click", {bubbles: true, detail: 1}));   // Doppeltipp gleich nach dem Öffnen (die Rückfrage steht synchron)
    if (!document.querySelector("#blatt.auf #frage-ja")) throw new Error("Doppeltipp hat verworfen");
    await __ruhig();
    const ja = document.querySelector("#blatt.auf #frage-ja"), nein = document.querySelector("#frage-nein");
    if (ja?.textContent !== "Laufende Zeit verwerfen" || nein?.textContent !== "Zurück") throw new Error("Knöpfe ohne Gegenstand: " + ja?.textContent + " / " + nein?.textContent);
    if (document.activeElement !== nein) throw new Error("Fokus nicht auf dem sicheren Knopf");
    const j = ja.getBoundingClientRect(), n = nein.getBoundingClientRect();
    if (j.left < w.right && w.left < j.right && j.top < w.bottom && w.top < j.bottom) throw new Error("zerstörender Knopf liegt, wo eben getippt wurde");
    if (n.top < j.bottom || n.height < 44 || j.height < 44) throw new Error("sicherer Knopf nicht unten oder unter 44 px");`, {nur: "handy", fokus: true}],
  ["start/stempel-verworfen", "start", `${STEMPEL_START} stempelBlatt(); document.querySelector("#s-weg").click(); await __ruhig(); document.querySelector("#frage-ja").click();`],
  // Auftrag 05.12.2026: nach dem Verwerfen steht die Rückgängig-Leiste; „Rückgängig“ lässt die Uhr mit demselben Beginn weiterlaufen
  ["start/stempel-verworfen-rueckgaengig", "start", `${STEMPEL_START} stempelBlatt(); document.querySelector("#s-weg").click(); await __ruhig(); document.querySelector("#frage-ja").click(); await __ruhig();
    const knopf = document.querySelector('#rueck:not([hidden]) [data-klick="rueckgaengig"]');
    if (!knopf) throw new Error("keine Rückgängig-Leiste nach dem Verwerfen"); knopf.click(); await __ruhig();
    if (!stempelDaten?.laeuft) throw new Error("Rückgängig hat die Uhr nicht wieder gestartet");`],
  // Screenreader-Durchgang 05.12.2026: Gehen per Tastatur über den Knopf der Karte Heute; die Ansage (pruef_vorlesen.mjs) zeigt, wo der Fokus danach steht
  ["start/stempel-gehen-fokus", "start", `${STEMPEL_START} await __ruhig(); const k = document.querySelector("#hk-gehen"); if (!k) throw new Error("Knopf Gehen fehlt");
    k.focus(); k.click(); await __ruhig(); __f("#s-ende", "10:00"); document.querySelector("#s-stop").click(); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("Gehen schließt das Blatt nicht");`, {nurVorlesen: true}],
  // Seitenwechsel über die Navigation ohne Neuladen: Fokus auf der Überschrift der neuen Seite (#titel), damit der Screenreader den Wechsel ansagt
  ["start/aus-navigation", "start", `location.hash = "#/einstellungen"; await __ruhig();
    const a = [...document.querySelectorAll("#nav a[data-t=start], #seitennav a[data-t=start]")].find(e => e.offsetParent); if (!a) throw new Error("Link Übersicht fehlt");
    a.focus(); a.click(); await __ruhig(); if (location.hash !== "#/start") throw new Error("Adresse " + location.hash);
    if (document.activeElement !== document.querySelector("#titel")) throw new Error("Fokus nach dem Seitenwechsel nicht auf der Überschrift: " + (document.activeElement?.id || document.activeElement?.tagName));`, {nurVorlesen: true}],
  // Laufende Uhr auf der Übersicht (Entscheidung des Entwicklers 24.11.2026, ersetzt den Satz zum Wochensoll): Karte Heute mit Ort, Beginn und „Läuft seit“,
  // Knöpfe „Gehen (10:30)“ (Uhrzeit von jetzt, seit 29.11.2026), „Pause“ (UX-Prüfung 05.12.2026) und „Beginn korrigieren“ (am Handy 44 px); Kachel Heute mit gearbeitet, Tagessoll und Satz des Kerns; nirgends ein Satz zum Wochensoll
  ["start/heute-laeuft", "start", `${STEMPEL_START} await __ruhig(); ${KACHEL_TITEL} const k = document.querySelector("#inhalt .heute-karte");
    if (!/seit 08:00\\sUhr/.test(k.textContent) || !k.querySelector("#hk-lauf")) throw new Error("Karte Heute ohne Beginn oder „Läuft seit“");   // Zahl und Einheit sind fest verbunden (geschütztes Leerzeichen)
    const knopf = t => [...k.querySelectorAll("button")].find(b => b.textContent === t);
    for (const t of ["Gehen (" + jetztZeit() + ")", "Pause", "Beginn korrigieren", "Heute eintragen"]) if (!knopf(t) || (document.body.dataset.design === "handy" && knopf(t).offsetHeight < 44)) throw new Error("Knopf fehlt oder am Handy unter 44 px: " + t);
    if (document.querySelector("#fab")?.getAttribute("aria-label") !== "Gehen jetzt buchen, " + jetztZeit() && document.body.dataset.design === "handy") throw new Error("Name der Stempel-Taste: " + document.querySelector("#fab")?.getAttribute("aria-label"));
    const h = kachel("Heute"); if (!h || !h.querySelector("#gz-tag")) throw new Error("Kachel Heute ohne gearbeitete Zeit");
    if (document.querySelector("#inhalt").textContent.includes("Wochensoll")) throw new Error("Satz zum Wochensoll steht noch da");`],
  // Beginn korrigieren aus der Karte Heute: Blatt nur mit der Uhrzeit, vorbelegt mit dem Beginn, Fokus im Blatt
  ["start/beginn-korrigieren", "start", `${STEMPEL_START} await __ruhig(); document.querySelector("#inhalt .heute-karte [data-klick=beginnKorrigieren]").click(); await __ruhig();
    const f = document.querySelector("#blatt.auf #bk-beginn"); if (!f || f.value !== "08:00") throw new Error("Blatt Beginn korrigieren fehlt oder nicht vorbelegt");
    if (document.querySelectorAll("#blatt-inh input").length !== 1) throw new Error("Blatt fragt mehr als die Uhrzeit");
    if (!document.querySelector("#blatt-inh").contains(document.activeElement)) throw new Error("Fokus nicht im Blatt");`, {fokus: true}],
  // Fehler beim Korrigieren (Beginn in der Zukunft): Meldung im Blatt, die Eingabe bleibt
  ["start/beginn-korrigieren-fehler", "start", `${STEMPEL_START} await __ruhig(); beginnKorrigieren(); await __ruhig(); __f("#bk-beginn", "23:59"); document.querySelector("#bk-ok").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #s-fehler [role=alert]")) throw new Error("Fehler steht nicht im Blatt");
    if (document.querySelector("#bk-beginn").value !== "23:59") throw new Error("Eingabe nach dem Fehler weg");`],
  // Nacharbeit Runde 3 (Tagesblatt bedienen): eine unlesbare Zeit beim Beginn bekommt Feldname und Kurzform wie die anderen Zeitfelder, der Fokus bleibt im Feld
  ["start/beginn-korrigieren-kurzform", "start", `${STEMPEL_START} await __ruhig(); beginnKorrigieren(); await __ruhig(); __f("#bk-beginn", "25:99"); document.querySelector("#bk-ok").click(); await __ruhig();
    const __t = document.querySelector("#blatt.auf #s-fehler [role=alert]")?.textContent || "";
    if (!__t.startsWith("Beginn") || !__t.includes("Kurz geht auch")) throw new Error("Meldung ohne Feldname oder Kurzform: " + __t);
    if (document.activeElement?.id !== "bk-beginn") throw new Error("Fokus nicht im Feld Beginn");`],
  // Korrigiert: Rückgängig-Leiste mit dem neuen Beginn, Karte Heute nach dem Neuzeichnen mit 07:30 (echter Dienst, Uhr der Leiste angehalten;
  // vorher vorgetäuscht: dann holte das Neuzeichnen den alten Beginn und Karte und Leiste widersprachen sich, Prüfbefund 24.11.2026)
  ["start/beginn-korrigiert", "start", `${STEMPEL_START} await __ruhig();
    rueckWarten = () => {}; beginnKorrigieren(); await __ruhig(); __f("#bk-beginn", "07:30"); document.querySelector("#bk-ok").click(); await __ruhig(); await zeigen(); await __ruhig();
    const r = document.querySelector("#rueck:not([hidden])");
    if (!r || !/Beginn auf 07:30\\sUhr geändert\\./.test(r.innerText) || !r.querySelector("button")) throw new Error("Rückgängig-Leiste nach dem Korrigieren fehlt");
    if (document.querySelector("#blatt.auf")) throw new Error("Blatt bleibt nach dem Korrigieren offen");
    if (!/seit\\s07:30/.test(document.querySelector("#inhalt .heute-karte")?.innerText)) throw new Error("Karte Heute zeigt nicht den neuen Beginn");`],
  // Band der laufenden Uhr (andere Seiten): zwei echte Knöpfe mit Namen und 44 px; Ort und Zeit öffnen „Beginn korrigieren“, „Gehen ›“ das Blatt der Uhr
  ["start/band-geteilt", "start", `${STEMPEL_START} location.hash = "#/woche"; await __ruhig();
    const k = [...document.querySelectorAll("#stempel-banner > button")];
    if (k.length !== 2 || k.some(b => b.offsetHeight < 44 || !b.getAttribute("aria-label"))) throw new Error("Band ohne zwei Knöpfe mit Namen und 44 px");
    k[0].click(); await __ruhig(); if (!document.querySelector("#blatt.auf #bk-beginn")) throw new Error("Ort und Zeit öffnen nicht „Beginn korrigieren“");
    blattZu(); await __ruhig(); k[1].click(); await __ruhig(); if (!document.querySelector("#blatt.auf #s-stop")) throw new Error("„Gehen ›“ öffnet nicht das Blatt der Uhr");
    blattZu(); location.hash = "#/start"; await __ruhig();`],
];
export const DEMO_PAUSE = [
  // Pause und Weiter (Auftrag vom 25.11.2026): nach „Pause“ heißt der Knopf der Karte Heute „Weiter“; Weiter öffnet die Ortswahl, vorbelegt mit dem Ort vor der Pause
  ["start/stempel-pause", "start", `pauseGemerkt = () => ({datum: zeitHeuteIso(), seit: "10:30", art: "dst"}); stempelDaten = {laeuft: false, heute: {ho: "", dst: "04:00"}, t0: Date.now()}; await zeigen(); await __ruhig();
    const k = [...document.querySelectorAll("#inhalt .heute-karte button")].find(b => b.textContent === "Weiter");
    if (!k || (document.body.dataset.design === "handy" && k.offsetHeight < 44)) throw new Error("Knopf „Weiter“ fehlt oder am Handy unter 44 px");
    k.click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #w-ok") || document.querySelector("#w-art button.on")?.dataset.v !== "dst") throw new Error("Weiter ohne Ortswahl oder nicht mit Büro vorbelegt");`],
  // Pause ohne Weiter von gestern: beim Start einmal der Hinweis mit Sprung zur Seite Tag und „Nicht mehr zeigen“ (in der Demo sonst nie, darum DEMO vorgetäuscht)
  ["start/pause-offen", "start", `pauseGemerkt = () => ({datum: "2026-11-17", seit: "12:15", art: "ho"}); stempelDaten = {laeuft: false, heute: {}, t0: Date.now()}; DEMO = {...DEMO, aktiv: false};
    await pauseOffenPruefen(); await __ruhig();
    const a = document.querySelector("#blatt.auf #po-tag");
    if (!a || a.getAttribute("href") !== "#/tag/2026-11-17" || !document.querySelector("#pause-offen")?.textContent.includes("12:15")) throw new Error("Hinweis Pause ohne Weiter fehlt");`],
  // Knopf „Pause“ im Blatt der laufenden Uhr (bucht Gehen; das Blatt wird hier nur gezeigt)
  ["start/stempel-pause-knopf", "start", `stempelDaten = {laeuft: true, art: "ho", start: "2026-11-18T08:00:00", start_text: "08:00", start_datum: zeitHeuteIso(), sekunden: 3600, heute: {}, live: [[0, 0, 1]], t0: Date.now()};
    stempelAnzeige(); stempelBlatt(); await __ruhig();
    const p = document.querySelector("#blatt.auf #s-pausieren"); if (!p || (document.body.dataset.design === "handy" && p.offsetHeight < 44)) throw new Error("Knopf „Pause“ fehlt oder am Handy unter 44 px");`],
  // ---- Debugging 29.11. einhaendig: Stempel-Taste in der Pause und Tastenkürzel K, G, P, ? (ein echtes keydown, wie die Tastatur es schickt)
  // Stempel-Taste unten (Daumenbereich) nach einer Pause von heute: „Weiter“ mit dem Ort vor der Pause, nicht ein neues Kommen
  ["start/pause-stempeltaste", "start", `pauseGemerkt = () => ({datum: zeitHeuteIso(), seit: "10:30", art: "dst"}); stempelDaten = {laeuft: false, heute: {ho: "", dst: "02:00"}, t0: Date.now()}; stempelAnzeige(); await __ruhig();
    const f = document.querySelector("#fab"); if (f.getAttribute("aria-label") !== "Weiter (Kommen buchen)") throw new Error("Stempel-Taste heißt in der Pause nicht „Weiter“: " + f.getAttribute("aria-label"));
    if (f.getBoundingClientRect().top < innerHeight / 2 || f.offsetHeight < 44 || f.offsetWidth < 44) throw new Error("Stempel-Taste nicht im Daumenbereich oder unter 44 px");
    f.click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #w-ok") || document.querySelector("#w-art button.on")?.dataset.v !== "dst") throw new Error("Stempel-Taste öffnet in der Pause nicht Weiter mit Büro");`, {nur: "handy"}],
  // P bei laufender Uhr: das Blatt der Stempeluhr öffnet, der Fokus steht auf „Pause“; gebucht wird nichts (erst Enter oder Klick im Blatt)
  ["start/kuerzel-pause", "start", `stempelDaten = {laeuft: true, art: "ho", start: "2026-11-18T08:00:00", start_text: "08:00", start_datum: zeitHeuteIso(), sekunden: 3600, heute: {}, live: [[0, 0, 1]], t0: Date.now()};
    stempelAnzeige(); await __ruhig(); const echt = api; let gebucht = false; api = async (m, p, b) => { if (m === "POST") gebucht = true; return echt(m, p, b); };
    document.activeElement?.blur(); document.dispatchEvent(new KeyboardEvent("keydown", {key: "p", bubbles: true, cancelable: true})); await __ruhig();
    if (document.activeElement !== document.querySelector("#blatt.auf #s-pausieren")) throw new Error("P: Fokus nicht auf „Pause“ im Blatt der Stempeluhr");
    api = echt; if (gebucht) throw new Error("P hat ohne Bestätigung gebucht");`, {nur: "web"}],
  // ? zeigt die Übersicht der Kürzel; vorher: abgeschaltet tut K nichts
  ["start/kuerzel-uebersicht", "start", `await __ruhig(); document.activeElement?.blur(); speicher.s(KUERZEL, KUERZEL_AUS);
    document.dispatchEvent(new KeyboardEvent("keydown", {key: "k", bubbles: true, cancelable: true})); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("K wirkt trotz abgeschalteter Tastenkürzel");
    speicher.s(KUERZEL, KUERZEL_AN); document.dispatchEvent(new KeyboardEvent("keydown", {key: "?", shiftKey: true, bubbles: true, cancelable: true})); await __ruhig();
    const b = document.querySelector("#blatt.auf #blatt-inh"); if (b?.querySelector("h3")?.textContent !== "Tastenkürzel") throw new Error("? zeigt die Übersicht der Tastenkürzel nicht");
    const z = [...b.querySelectorAll(".zeile b")].map(x => x.textContent).join(" "); if (z !== "K G P N T Esc Strg+Z ?") throw new Error("Kürzel der Übersicht: " + z);`, {nur: "web"}],
  // U14 (09.12.2026): Link „Tastenkürzel“ (title „Tastenkürzel (?)“) in der Fußzeile nur am Rechner, öffnet die Übersicht; am Handy unsichtbar
  ["start/kuerzel-fusszeile", "start", `await __ruhig(); const k = document.querySelector("footer.fuss .fuss-kuerzel button");
    if (!k) throw new Error("Link „Tastenkürzel“ fehlt in der Fußzeile");
    if (document.body.dataset.design === "handy") { if (k.offsetParent) throw new Error("Tastenkürzel am Handy sichtbar"); }
    else { k.click(); await __ruhig(); if (document.querySelector("#blatt.auf #blatt-inh h3")?.textContent !== "Tastenkürzel") throw new Error("Link öffnet die Übersicht nicht"); }`],
];
export const DEMO_PLUS = [
  // Plus-Taste bucht bei laufender Uhr mit einem Tipp aus, Meldung oben (Wunsch vom 18.11.2026)
  ["start/kommen-blatt", "start", `document.querySelector("#fab").click();`, {nur: "handy"}],
  ["start/stempel-stopp-symbol", "start", `stempelDaten = {laeuft: true, art: "ho", start_text: "08:00", start_datum: iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate()), sekunden: 3600, heute: {}, t0: Date.now()}; stempelAnzeige();`, {nur: "handy"}],
  ["start/stempel-ausgebucht", "start", `const h = iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate());     // nur angezeigt: das Ausbuchen selbst wird hier nicht an den Dienst geschickt, die Daten bleiben unverändert
    const echt = api; api = async (m, p, b) => p === "/stempel" && b?.aktion === "stop" ? {laeuft: false, heute: {ho: "02:00", dst: ""}, gebucht: "02:00", pause_min: 30, ende: h + "T10:30:00"} : echt(m, p, b);
    stempelDaten = {laeuft: true, art: "ho", start_text: "08:00", start_datum: h, sekunden: 9000, heute: {}, t0: Date.now()}; stempelAnzeige();
    document.querySelector("#fab").click(); await __ruhig(); toast(document.querySelector("#toast").textContent, 600000, true);   // Meldung fürs Bild stehen lassen (blendet sonst nach Sekunden aus)`,
    {nur: "handy"}],
  // Gehen bietet Rückgängig an (Übergabe UI-Zeit 10.5): Leiste mit Text und Knopf statt der Meldung oben; Antwort vorgetäuscht, Uhr der Leiste angehalten
  // Echter Dienst (Uhr seit 08:00, fester Zeitpunkt): Meldung, Karte und Kacheln rechnen mit denselben Zahlen (vorher vorgetäuscht „08:12 Std.“ für
  // 08:00 bis 10:30, die Kachel zeigte 00:00, Prüfbefund 24.11.2026)
  ["start/gehen-rueckgaengig", "start", `${STEMPEL_START} await __ruhig();
    rueckWarten = () => {}; await schnellGehen(); await zeigen(); await __ruhig();   // Bild erst nach dem Neuzeichnen: Karte „Heute“ und Leiste passen zusammen
    if (!document.querySelector(".heute-karte")?.innerText.includes("Heute eingetragen")) throw new Error("Karte Heute zeigt nicht den Stand nach dem Gehen");
    const r = document.querySelector("#rueck:not([hidden])");   // Meldung „Gehen um 16:05 Uhr gebucht · 08:05 Std.“ wie nach Kommen (Debugging 29.11. oberflaeche2)
    if (!r || !/^Gehen um\\s\\d\\d:\\d\\d\\sUhr gebucht · \\d\\d:\\d\\d\\sStd\\./.test(r.innerText) || !r.querySelector("button")) throw new Error("Rückgängig-Leiste nach Gehen fehlt");
    if (document.querySelector("#toast.an")) throw new Error("Meldung und Rückgängig-Leiste zugleich");`],
  // Kommen bietet Rückgängig an (Wunsch vom 22.11.2026), wie Gehen: Uhr der Leiste angehalten
  ["start/kommen-rueckgaengig", "start", `rueckWarten = () => {};   // echter Dienst: nach dem Neuzeichnen zeigt die Karte Heute die laufende Uhr (vorgetäuscht blieb sie bei „Noch nichts eingetragen“)
    await kommenMit("ho"); await __ruhig(); await zeigen(); await __ruhig();
    if (!/seit\\s\\d\\d:\\d\\d/.test(document.querySelector("#inhalt .heute-karte")?.innerText)) throw new Error("Karte Heute zeigt die laufende Uhr nicht");
    const r = document.querySelector("#rueck:not([hidden])");
    if (!r || !r.innerText.includes("Kommen um") || !r.querySelector("button")) throw new Error("Rückgängig-Leiste nach Kommen fehlt");
    if (document.querySelector("#toast.an")) throw new Error("Meldung und Rückgängig-Leiste zugleich");`],
  // Hauptknopf der Karte Heute (Entscheidung des Entwicklers 16.12.2026): mit nur einem Ort (Profil nur Büro, nur im Browser umgestellt) bucht er sofort
  // wie die mittlere Taste, mit Rückgängig-Leiste und ohne Blatt; mit zwei Orten öffnet er weiter das Blatt mit Ortswahl
  ["start/hauptknopf-ein-ort-kommen", "start", `rueckWarten = () => {}; KONFIG = {...KONFIG, ho_modus: "kein"}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();
    document.querySelector("#hk-gehen").click(); await __ruhig(); await zeigen(); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("Hauptknopf öffnet mit einem Ort das Blatt");
    if (!document.querySelector("#hk-blatt[data-klick=stempelBlatt]")) throw new Error("Textknopf Stempeluhr fehlt");
    const r = document.querySelector("#rueck:not([hidden])");
    if (!r || !r.innerText.includes("Kommen um") || !r.innerText.includes("Büro") || !r.querySelector("button")) throw new Error("Kommen am einzigen Ort nicht sofort gebucht");`],
  ["start/hauptknopf-ein-ort-gehen", "start", `rueckWarten = () => {}; KONFIG = {...KONFIG, ho_modus: "kein"}; seitenCacheLeeren(); navAnpassen();
    await __api("POST", "/stempel", {aktion: "start", art: "dst", beginn: "08:00"}); await stempelLaden(); await zeigen(); await __ruhig();
    const k = document.querySelector("#hk-gehen"); if (!/^Gehen jetzt buchen, \\d\\d:\\d\\d$/.test(k?.getAttribute("aria-label"))) throw new Error("Name wie die Stempel-Taste fehlt: " + k?.getAttribute("aria-label"));
    k.click(); await __ruhig(); await zeigen(); await __ruhig();
    if (document.querySelector("#blatt.auf")) throw new Error("Hauptknopf öffnet mit einem Ort das Blatt");
    const r = document.querySelector("#rueck:not([hidden])");
    if (!r || !r.innerText.includes("Gehen um") || !r.querySelector("button")) throw new Error("Gehen am einzigen Ort nicht sofort gebucht");`],
  ["start/hauptknopf-zwei-orte", "start", `if (einOrt()) return "entfaellt"; document.querySelector("#hk-gehen").click(); await __ruhig();
    if (!document.querySelector("#blatt.auf #s-art")) throw new Error("Hauptknopf öffnet mit zwei Orten nicht das Blatt mit Ortswahl");`],
  // Debugging 29.11. pdfbericht: Uhr seit heute 12:00 läuft nach dem Ende der Regelarbeitszeit (20:02): Rückfrage mit Satz zur Kappzeit.
  // Die feste Uhr der Prüfung (18.11.2026) liegt vor KAPPZEIT_AB, dort fragt die App gewollt nicht; darum hier Montag 30.11.2026, 20:02.
  // live wie GET /api/stempel: 30 Minuten Pause nach 6:00, ab 20:00 (Minute 480) zählt nichts mehr; „Gehen um“ darum 20:00
  ["start/gehen-vergessen-abend", "start", `const fest = new Date(2026, 10, 30, 20, 2).getTime(), D = Date;
    window.Date = class extends D { constructor(...a) { a.length ? super(...a) : super(fest); } static now() { return fest; } };
    const t = iso(2026, 11, 30);
    // UX-Prüfung 05.12.2026, Punkt 4: Kommen erst nach dem Ende der Regelarbeitszeit fragt nicht „Gehen vergessen?“
    stempelDaten = {laeuft: true, art: "dst", start: t + "T20:01:00", start_text: "20:01", start_datum: t, sekunden: 60, heute: {}, t0: Date.now()};
    if (nachRegelzeit() || gehenVergessen()) throw new Error("Gehen vergessen? nach Kommen um 20:01");
    stempelDaten = {laeuft: true, art: "dst", start: t + "T12:00:00", start_text: "12:00", start_datum: t, sekunden: 8 * 3600 + 120, heute: {}, t0: Date.now(),
      live: [[0, 0, 1], [360, 360, 0], [390, 360, 1], [480, 450, 0]]}; stempelAnzeige();
    if (!nachRegelzeit()) throw new Error("Uhr nach 20:00 nicht erkannt");
    gehenVergessenBlatt(480); await __ruhig();
    if (!document.querySelector("#blatt-inh").innerText.includes("Ende der Regelarbeitszeit")) throw new Error("Satz zur Regelarbeitszeit fehlt");
    if (document.querySelector("#gv-ende").value !== "20:00") throw new Error("Gehen um nicht auf das Ende der Regelarbeitszeit vorbelegt");`, {fokus: true}],
  // Gehen vergessen (Wunsch vom 22.11.2026): eigenes Blatt mit Beginn vom Vortag, „Gehen um“ vorbelegt (07:30 + 8:00 Soll + 0:30 Pause), Fokus im Blatt.
  // live wie GET /api/stempel für diesen Beginn (Regeln ab Werk: 30 Minuten Pause nach 6:00, Tagesgrenze 10:00 netto); ohne live bleibt das Feld leer
  ["start/gehen-vergessen", "start", `const g = new Date(heute); g.setDate(g.getDate() - 1); const t = iso(g.getFullYear(), g.getMonth() + 1, g.getDate());
    stempelDaten = {laeuft: true, art: "ho", start: t + "T07:30:00", start_text: "07:30", start_datum: t, sekunden: 90000, heute: {}, t0: Date.now(),
      live: [[0, 0, 1], [360, 360, 0], [390, 360, 1], [630, 600, 0]]}; stempelAnzeige();
    gehenVergessenBlatt(480); await __ruhig();
    if (document.querySelector("#gv-ende").value !== "16:00") throw new Error("Gehen um nicht vorbelegt");
    if (!document.querySelector("#blatt-inh").contains(document.activeElement)) throw new Error("Fokus nicht im Blatt");
    const r = document.querySelectorAll("#blatt-inh .knoepfe"); if (r.length !== 1 || [...r[0].children].map(b => b.id).join() !== "gv-buchen,gv-mehr,gv-spaeter") throw new Error("Knöpfe nicht in einer Reihe: buchen, mehr, später");`, {fokus: true}],
  // Beginn an einem künftigen Tag (Uhr von einem Gerät mit falschem Datum, 26.12.2026): Das Blatt verweist auf den Beginn, ohne „Gehen vergessen?“ und „Pause“.
  ["start/stempel-beginn-kuenftig", "start", `const g = new Date(heute); g.setDate(g.getDate() + 1); const t = iso(g.getFullYear(), g.getMonth() + 1, g.getDate());
    stempelDaten = {laeuft: true, art: "ho", start: t + "T08:00:00", start_text: "08:00", start_datum: t, sekunden: 0, heute: {}, live: [], t0: Date.now()}; stempelAnzeige();
    if (gehenVergessen()) throw new Error("Gehen vergessen? bei einem Beginn in der Zukunft");
    await stempelBlatt(); await __ruhig();
    const blatt = document.querySelector("#blatt-inh"), knoepfe = [...blatt.querySelectorAll(".knoepfe button")].map(b => b.textContent).join();
    if (!blatt.innerText.includes("also in der Zukunft") || blatt.innerText.includes("vergessen?")) throw new Error("Hinweis auf den Beginn fehlt");
    if (knoepfe !== "Gehen,Beginn korrigieren") throw new Error("Knöpfe: " + knoepfe);`],
  // „Später“ bei der ersten Frage (09:55) gilt für die ganze Uhr (24.12.2026): Blatt zu, um 10:00 keine zweite Frage; Bild: Live-Stand ohne Blatt.
  ["start/gehen-vergessen-spaeter", "start", `const t = iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate()), zehn = STEMPEL_VERGESSEN_S;
    const uhr = {laeuft: true, art: "ho", start: t + "T07:30:00", start_text: "07:30", start_datum: t, heute: {}, live: []};
    stempelDaten = {...uhr, sekunden: gehenGrenzeS() + 60, t0: Date.now()}; stempelAnzeige();
    gehenVergessenBlatt(480); await __ruhig(); gehenGefragt = gehenSchluessel();
    document.querySelector("#gv-spaeter").click(); await __ruhig();
    if (blattOffen()) throw new Error("Später schließt das Blatt nicht");
    stempelDaten = {...uhr, sekunden: zehn + 60, t0: Date.now()};   // zeigen() nach „Später“ holte den Stand des Prüfdienstes (keine Uhr)
    DEMO = {...DEMO, aktiv: false};   // zeigen() holte auch die Demo neu; in der Demo fragt gehenVergessenPruefen nie, die Prüfung bestünde immer
    if (gehenStufe() !== 2) throw new Error("Stufe 2 nicht erreicht");
    await gehenVergessenPruefen(); await __ruhig();
    const offen = blattOffen(); try { sessionStorage.removeItem(EIGEN + GEHEN_SPAETER); } catch (e) {}
    if (offen) throw new Error("Nach Später fragt die App um 10:00 noch einmal");
    gehenGefragt = ""; await gehenVergessenPruefen(); await __ruhig();   // Gegenprobe: ohne „Später“ fragt sie, sonst prüfte der Zustand nichts
    if (!blattOffen()) throw new Error("Gegenprobe: ohne Später fragt die App nicht (Prüfung leer)");
    blattZuOhneFrage(); stempelAnzeige(); await __ruhig();`],
  // Kachel und Karte Heute an einem Gleittag (Antwort vorgetäuscht): die Art groß statt „Noch nichts eingetragen“
  ["start/gleittag-heute", "start", `${HEUTE_ALS({art: "gleittag", ist_min: 0, ist_soll_min: 0, arbeit_min: 0, ho: "", dst: ""}, {satz: ""})}
    if (kachel("Heute")?.querySelector("b")?.textContent !== "Gleittag") throw new Error("Kachel Heute nennt den Gleittag nicht");
    // Befund 150: die Art steht nur einmal (in der Kachel), die Karte sagt „Heute abwesend“
    const karte = document.querySelector("#inhalt .heute-karte").innerText;
    if (karte.includes("Gleittag") || !karte.includes("Heute abwesend")) throw new Error("Karte Heute nennt den Gleittag noch einmal");
    // Debugging 29.11. anzeige: die Knöpfe stehen direkt unter dem Text, die Karte wird nicht auf die Höhe der Gleitzeit-Kachel gestreckt
    const kn = document.querySelector("#inhalt .heute-karte .knoepfe"), luecke = kn.getBoundingClientRect().top - kn.previousElementSibling.getBoundingClientRect().bottom;
    if (luecke > 24) throw new Error("Leerraum über den Knöpfen der Karte Heute: " + Math.round(luecke) + " px");`],
  // Wochenende mit Arbeit (Antwort vorgetäuscht): gearbeitet groß, „Kein Arbeitstag · zählt zum Freizeitkonto“, kein Saldo und kein Satz zum Tagessoll
  // Die Karte Heute liest die Zeit von GET /stempel: auch dort die 02:30 (sonst „Noch nichts eingetragen“ neben 02:30 in der Kachel, Prüfbefund 24.11.2026)
  ["start/wochenende-arbeit", "start", `const echtStempel = api; api = async (m, p, b) => m === "GET" && p === "/stempel" ? {...await echtStempel(m, p, b), heute: {ho: "02:30", dst: ""}} : echtStempel(m, p, b);
    ${HEUTE_ALS({soll_min: 0, arbeit_min: 0, saldo_min: 0, ist_min: 150, ist_soll_min: 150, art: "", frei: true}, {satz: "", freizeit: true})}
    if (!document.querySelector("#inhalt .heute-karte")?.innerText.includes("Heute eingetragen")) throw new Error("Karte Heute passt nicht zur Kachel");
    const h = kachel("Heute"); if (!h?.querySelector("#gz-tag")) throw new Error("Kachel Heute ohne gearbeitete Zeit");
    if (!h.innerText.includes(modulAn("freizeit") ? "Kein Arbeitstag · zählt zum Freizeitkonto" : "Kein Arbeitstag")) throw new Error("Hinweis Kein Arbeitstag fehlt");
    if (/Saldo heute|Tagessoll/.test(h.innerText)) throw new Error("Saldo oder Tagessoll am freien Tag");`],
  // N17 a (Entscheidung des Entwicklers 13.12.2026): freier Tag ohne Arbeit und ohne Uhr (Antwort vorgetäuscht): „Frei“ groß statt „00:00“, darunter
  // der nächste Arbeitstag mit Tagessoll (Feld naechster des Tagesziels), am Feiertag sein Name; bei Abwesenheit „bis …“; läuft die Uhr, bleibt die Zeit
  ...[["frei-wochenende", {frei: true}], ["frei-feiertag", {frei: true, feiertag: "Buß- und Bettag"}], ["frei-teilzeit", {frei: false}]].map(([name, mehr]) =>
    [`start/${name}`, "start", `${HEUTE_FREI} ${HEUTE_ALS({soll_min: 0, arbeit_min: 0, saldo_min: 0, ist_min: 0, ist_soll_min: 0, art: "", feiertag: "", ...mehr}, {satz: "", naechster: N17_NAECHSTER})}
    const h = kachel("Heute"); if (h?.querySelector("b")?.textContent !== "Frei" || h.querySelector("#gz-tag")) throw new Error("Kachel Heute zeigt nicht „Frei“");
    if (!document.querySelector("#inhalt .heute-karte")?.innerText.includes("Heute ist frei")) throw new Error("Karte Heute passt nicht zur Kachel „Frei“");
    if (!h.innerText.replace(/\\s+/g, " ").includes("Nächster Arbeitstag Mo 23.11. · Soll 08:00")) throw new Error("Nächster Arbeitstag fehlt");
    ${mehr.feiertag ? `if (!h.innerText.includes("${mehr.feiertag}")) throw new Error("Name des Feiertags fehlt");` : ""} h.scrollIntoView({block: "center"});`]),
  ["start/urlaub-bis", "start", `${HEUTE_ALS({art: "urlaub", ist_min: 0, ist_soll_min: 0, arbeit_min: 0, ho: "", dst: ""}, {satz: "", abwesend_bis: "Fr 20.11.", naechster: N17_NAECHSTER})}
    const h = kachel("Heute"); if (!h?.innerText.includes("bis Fr 20.11.") || !h.innerText.replace(/\\s+/g, " ").includes("Nächster Arbeitstag Mo 23.11.")) throw new Error("Kachel Heute ohne „bis“ oder nächsten Arbeitstag");
    // Sichtung 13.12.2026: „Erholungsurlaub“ stand deutlich kleiner als „Frei“. Die Art hat die Schrift der großen Zahl, bricht nur an Fuge oder
    // Leerzeichen um (Notbruch mitten im Wort nur bei großer Schrift) und ragt nie aus der Kachel.
    h.scrollIntoView({block: "center"}); await __ruhig(); ${HEUTE_ART_WIE_FREI}`],
  // Dieselbe Prüfung für jede Abwesenheits-Art (lange Namen: Angesparter Urlaub, Familientag, Dienstbefreiung, Freizeitausgleich); das Bild zeigt die letzte
  ["start/heute-arten", "start", `const echtArt = api; api = async (m, p, b) => { const r = await echtArt(m, p, b); if (m !== "GET" || !String(p).startsWith("/woche/")) return r;
    const h = zeitHeuteIso(); return {...r, tage: r.tage.map(t => t.datum === h ? {...t, art: window.__art, ist_min: 0, ist_soll_min: 0, arbeit_min: 0, ho: "", dst: ""} : t)}; };
    ${KACHEL_TITEL} for (const __art of Object.keys(ARTEN).filter(x => tagAbwesend({art: x}))) { window.__art = __art; seitenCacheLeeren(); await zeigen(); await __ruhig();
      if (kachel("Heute")?.querySelector(".k-art")?.textContent.replace(/\u00ad/g, "") !== ARTEN[__art]) throw new Error("Kachel Heute nennt " + __art + " nicht");
      ${HEUTE_ART_WIE_FREI} }
    kachel("Heute").scrollIntoView({block: "center"});`],
  ["start/frei-uhr-laeuft", "start", `${STEMPEL_LAEUFT} ${HEUTE_ALS({soll_min: 0, arbeit_min: 0, saldo_min: 0, ist_min: 0, ist_soll_min: 0, art: "", frei: true}, {satz: "", freizeit: true, naechster: N17_NAECHSTER})}
    const h = kachel("Heute"); if (!h?.querySelector("#gz-tag") || h.querySelector("b").textContent === "Frei") throw new Error("Laufende Uhr am freien Tag nicht in der Kachel Heute");
    h.scrollIntoView({block: "center"});`],
  // Modul Gleitzeit aus (nur im Browser, die Demo sperrt Regel-Änderungen): Heute und Diese Woche ohne Saldo und ohne Verlauf
  ["start/gleitzeit-aus", "start", `KONFIG = {...KONFIG, module_aus: [...(KONFIG.module_aus || []), "gleitzeit"]}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig(); ${KACHEL_TITEL}
    for (const t of ["Heute", "Diese Woche"]) { const k = kachel(t); if (!k) throw new Error("Kachel fehlt: " + t);
      if (k.innerText.includes("Saldo") || k.querySelector(".mv")) throw new Error("Saldo oder Verlauf ohne Modul Gleitzeit: " + t); }
    // ohne Gleitzeit hat die Heute-Karte ab 900 px keinen Partner: ganze Breite, Heute | Diese Woche bleiben ein Paar (Prüfbefund 24.11.2026)
    const d = document.querySelector("#inhalt .dash"), hk = d.querySelector(".heute-karte");
    if (d.clientWidth >= 900 && (hk.offsetWidth < d.clientWidth - 2 || kachel("Heute").offsetTop !== kachel("Diese Woche").offsetTop)) throw new Error("Heute-Karte nicht ganz breit oder Heute | Woche getrennt: Karte " + hk.offsetWidth + " von " + d.clientWidth + " px, Heute oben " + kachel("Heute").offsetTop + ", Woche oben " + kachel("Diese Woche").offsetTop);`],
];
// Jahreswechsel-Karte (funktionen.md 4): Am festen Prüftag (18.11.) gibt es sie nicht, die Antwort von GET /jahreswechsel ist deshalb vorgetäuscht.
const JW_SCHRITTE = [
  {id: "gleitzeit", text: "Gleitzeit-Konto am 31.12.2025: +12:30 Stunden. Es läuft im neuen Jahr weiter.", erledigt: false, knopf: "Stimmt", ziel: "#/einstellungen"},
  {id: "steuer", text: "Homeoffice-Übersicht 2025 für die Steuer herunterladen", erledigt: false, knopf: "Herunterladen", ziel: "api/steuer/2025.pdf"},
  {id: "sicherung", text: "Sicherung anlegen", erledigt: false, knopf: "Jetzt sichern", ziel: "#/sicherung"}];
const JW_ALS = schritte => `const echt = api; api = (m, p, b) => m === "GET" && p === "/jahreswechsel" ? Promise.resolve(${JSON.stringify({jahr: 2025, schritte})})
    : echt(m, p, b); await zeigen();
    const k = document.querySelector("#jahreswechsel"); if (!k) throw new Error("Karte Jahreswechsel fehlt");
    if (!((document.querySelector("#zutun") || document.querySelector("#inhalt .heute-karte")).compareDocumentPosition(k) & Node.DOCUMENT_POSITION_FOLLOWING)) throw new Error("Jahreswechsel steht nicht unter Zu tun");`;
export const DEMO_JAHRESWECHSEL = [
  ["start/jahreswechsel", "start", JW_ALS(JW_SCHRITTE)],
  ["start/jahreswechsel-teilweise", "start", `${JW_ALS(JW_SCHRITTE.map((x, i) => ({...x, erledigt: i % 2 === 0})))}
    if (document.querySelectorAll("#jahreswechsel .jw-erledigt").length !== 2) throw new Error("Erledigte Schritte nicht abgehakt");`],
  // Ziel „Gehen nachtragen“ aus „Zu tun“: #/start/stempel öffnet das Blatt der Stempeluhr, die Adresse wird wieder #/start
  ["start/stempel-aus-zutun", "start", `${STEMPEL_START} location.hash = "#/start/stempel"; await __ruhig();
    if (!document.querySelector("#blatt.auf #s-stop") || location.hash !== "#/start") throw new Error("Blatt der Stempeluhr nach #/start/stempel fehlt");`],
];
// Rückfrage vor dem Abmelden (Wunsch 22.11.2026) hinter dem Anmeldedienst (Stub wie einstellungen.LEER_PERSON): Web über die Seitenleiste, Handy über
// das Symbol oben bzw. das Menü. Nie „Abmelden“ drücken; geprüft wird, dass die Frage mit „Nicht mehr fragen“ steht und der Fokus auf „Abbrechen“ liegt.
const ABMELDEN_STEHT = `await __ruhig(); if (!document.querySelector("#blatt.auf #frage-ja") || !document.querySelector("#frage-haken")) throw new Error("Rückfrage mit „Nicht mehr fragen“ fehlt");
  if (document.activeElement?.id !== "frage-nein") throw new Error("Fokus nicht auf Abbrechen");`;
const ABMELDEN_FRAGE = `abmeldenKnopf("Anna%20Beispiel"); await __ruhig(); document.querySelector(document.body.dataset.design === "web" ? "#nav-abmelden" : "#abmelden-knopf").click(); ${ABMELDEN_STEHT}`;
export const DEMO_ABMELDEN = [
  ["start/abmelden-frage", "start", ABMELDEN_FRAGE],
  ["start/abmelden-frage-menue", "start", `abmeldenKnopf("Anna%20Beispiel"); await __ruhig(); document.querySelector("#menue").click(); await __ruhig();
    document.querySelector("#blatt-inh [data-klick=personAbmelden]").click(); ${ABMELDEN_STEHT}`, {nur: "handy"}],
];
// Neue Version der Web-App (Wunsch 22.11.2026): Band oben mit „Neu laden“, sofort und ohne Neuzeichnen; neu geladen wird erst auf Klick
export const DEMO_VERSION = [
  ["start/neue-version", "start", `neueVersionMelden(); await __ruhig();
    if (!document.querySelector("#inhalt > #neu-version [data-klick=neuLaden]")) throw new Error("Band „Neue Version bereit“ fehlt");`],
];
// Debugging 29.11. fehlerzust: Laden der Seite scheitert (Dienst antwortet 500, Anmeldung abgelaufen, keine Verbindung). Erwartet: kurze Meldung ohne
// Technik, kein Dauer-Laden und immer ein Knopf, der weiterführt (auf der Übersicht täte „Zur Übersicht“ nichts).
const LADEN_SCHEITERT = (text, mehr = {}) => `const echt = api; api = async (m, p, b) => { if (m !== "GET") return echt(m, p, b);
      throw Object.assign(new Error(${JSON.stringify(text)}), ${JSON.stringify(mehr)}); };`;
const FEHLERSEITE_DA = (knopf, text) => `await zeigen(); await __ruhig(); if (document.querySelector("#inhalt .lade")) throw new Error("lädt weiter");
    if (!document.querySelector("#inhalt .fehler")) throw new Error("Meldung fehlt");
    if (document.querySelector("#inhalt [data-klick=${knopf}]")?.textContent !== "${text}") throw new Error("Knopf „${text}“ fehlt");`;
export const DEMO_FEHLER = [
  ["start/fehler-laden", "start", `${LADEN_SCHEITERT("Interner Fehler (Details im Protokoll des Dienstes)", {status: 500})} ${FEHLERSEITE_DA("zeigen", "Neu versuchen")}
    if (document.querySelector('#inhalt a[href="#/start"]')) throw new Error("„Zum Live-Stand“ auf dem Live-Stand");`],
  ["start/fehler-anmeldung-abgelaufen", "start", `${LADEN_SCHEITERT("Bitte neu anmelden.", {status: 401, anmelden: true})} ${FEHLERSEITE_DA("neuLaden", "Anmelden")}
    if (document.querySelector("#inhalt [data-klick=zeigen]")) throw new Error("„Neu versuchen“ ohne Sitzung");`],
  ["start/fehler-ohne-netz-letzter-stand", "start", `await zeigen(); await __ruhig(); ${LADEN_SCHEITERT("Keine Verbindung zur App. Die Seite lässt sich gerade nicht laden. Bitte die Verbindung prüfen und es noch einmal versuchen.", {ohneNetz: true})}
    await zeigen(); await __ruhig(); if (!document.querySelector("#inhalt .demo-band [data-klick=zeigen]")) throw new Error("Band „Keine Verbindung“ fehlt");
    if (!document.querySelector("#inhalt .card")) throw new Error("letzter Stand fehlt");`],
];
// Auftrag 29.11. freizeit: Kachel „Freizeitkonto“ führt zur Seite Sondertage (dort die Karte mit Stand und Listen), nicht mehr zu Einstellungen › Person
export const DEMO_FREIZEIT = [
  ["start/freizeit-kachel", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["freizeit", "gleitzeit"], aus: ["zutun", "jahreswechsel"]}));
    seitenCacheLeeren(); await zeigen(); await __ruhig();
    const l = [...document.querySelectorAll("#inhalt .kachel-link")].find(a => a.textContent === "Freizeitkonto");
    if (!l) throw new Error("Kachel Freizeitkonto fehlt"); if (l.getAttribute("href") !== "#/sondertage") throw new Error("Kachel Freizeitkonto zeigt auf " + l.getAttribute("href"));
    l.closest(".kachel").scrollIntoView({block: "center"});`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
// Quote-Karte (Plan 09.12.2026, D2, D3): Ampel und Ring je Zeitraum in einer Karte; gelb (jetzt über der Grenze, noch auszugleichen), grün und rot zeigt die Seite Monat
export const DEMO_QUOTE_AMPEL = [["start/quote-ampel-gelb", "start", `${QUOTE_ALS("gelb", ".quote .quote-ampel", "Büro-Zeit nötig")}
    const k = document.querySelector("#inhalt .quote.q-monat"); ${RING_AMPEL("k")} k.scrollIntoView({block: "center"});`],
  // Auftrag 19.12.2026: beide Ampeln gelb, jetzt über der Grenze: Ringe in Gelb, „Prognose Jahresende“ gelb statt rot
  ["start/ampel-gelb-jetzt-ueber", "start", `${AMPEL_GELB_UEBER}
    const k = document.querySelector("#inhalt .quote.q-jahr"); if (!k?.querySelector(".txt small b.gelb")) throw new Error("Prognose Jahresende nicht gelb");
    ${RING_AMPEL("k")} k.scrollIntoView({block: "center"});`],
  // Vorgabe des Entwicklers 19.12.2026: wegen Urlaub nicht mehr zu halten: beide Ampeln rot, Ringe rot, „Prognose Jahresende“ rot
  ["start/ampel-rot-urlaub", "start", `${AMPEL_ROT_URLAUB}
    const k = document.querySelector("#inhalt .quote.q-jahr"); if (!k?.querySelector(".txt small b.rot")) throw new Error("Prognose Jahresende nicht rot");
    ${RING_AMPEL("document.querySelector('#inhalt .quote.q-monat')")} ${RING_AMPEL("k")} k.scrollIntoView({block: "center"});`],
  // Monat gelb, Jahr grün (Antwort nur fürs Bild): je Karte Ring links, Ampel-Wort mit Zeichen, Satz und Zahlen; Ring in der Farbe der Ampel; die Warnkarte
  // zur Jahres-Prognose gibt es nicht mehr. Schmal untereinander, ab 860 px Monat | Jahr.
  ["start/quote-ampeln", "start", `${QUOTE_ZWEI}
    const d = document.querySelector("#inhalt .dash"), km = d.querySelector(".quote.q-monat"), kj = d.querySelector(".quote.q-jahr");
    if (!km?.querySelector('.hero .txt .quote-ampel.ampel-gelb[data-ampel="monat"]') || !kj?.querySelector('.hero .txt .quote-ampel.ampel-gruen[data-ampel="jahr"]')) throw new Error("Ampel nicht im Kopf ihrer Quote-Karte");
    if (km.querySelector(".hero").firstElementChild !== km.querySelector(".ring")) throw new Error("Ring nicht links in der Karte");
    if (document.querySelector("#inhalt .warnungen, #inhalt .warn")) throw new Error("Warnkarte zur Jahres-Prognose noch da");
    ${QUOTE_SPALTEN_PRUEFEN([".quote.q-monat", ".quote.q-jahr"])}`],
  // Gemerkte Wahl alter Geräte (Ampel Jahr aus, Ring sichtbar): die Karte bleibt, nichts geht verloren
  ["start/quote-spalten-ohne-ampel-jahr", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: [], aus: ["quote_jahr"]})); ${QUOTE_ZWEI}
    ${QUOTE_SPALTEN_PRUEFEN([".quote.q-monat", ".quote.q-jahr"])}`],
  // Gemerkte Wahl alter Geräte (Ampel und Ring Monat aus): nur die Karte des Jahres, über die volle Breite
  ["start/quote-spalten-ohne-ring-monat", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: [], aus: ["monat", "quote_monat"]})); ${QUOTE_ZWEI}
    ${QUOTE_SPALTEN_PRUEFEN([".quote.q-jahr"])}`],
  // Eigene Anordnung, Jahr vorn (alte Namen): schmal bleibt die Folge, breit trotzdem links Monat, rechts Jahr
  ["start/quote-spalten-eigene-folge", "start", `speicher.s(UEBERSICHT_SPEICHER, JSON.stringify({folge: ["quote_jahr", "quote_monat", "jahr", "monat"], aus: []})); ${QUOTE_ZWEI}
    ${QUOTE_SPALTEN_PRUEFEN([".quote.q-jahr", ".quote.q-monat"])}`],
  // D16: doppelte Schrift wie am Gerät (__schrift der Prüfung, Schrift 200 %): der Ring wächst mit (Größe in em), die Zahl bleibt in seiner Innenfläche,
  // nichts ragt aus der Karte, auch nicht die Zahl der Grenze (N17 c)
  ["start/quote-grosse-schrift", "start", `${QUOTE_ZWEI} const k = document.querySelector("#inhalt .quote.q-monat"), vor = k.querySelector(".ring").getBoundingClientRect().width;
    __schrift(2); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const nach = k.querySelector(".ring").getBoundingClientRect().width;
    if (nach < 1.9 * vor && nach < k.clientWidth - 2) throw new Error("Ring wächst nicht mit der Schrift: " + vor + " → " + nach + " px");
    if (nach % 1) throw new Error("Ring auf halben Pixeln: " + nach);
    ${RING_AMPEL("k")}
    if (k.scrollWidth > k.clientWidth + 1) throw new Error("Inhalt der Quote-Karte ragt heraus");
    // N17 c (Bild der Gruppe Übersicht 13.12.2026): die Zahl der Grenze („80 %“) liegt ganz im Innenraum jeder Quote-Karte, die Zahlen stehen in Zeilen
    for (const q of document.querySelectorAll("#inhalt .kachel.quote")) { const t = q.querySelector(".ring .m80 text"), cs = getComputedStyle(q), kr = q.getBoundingClientRect(); if (!t) throw new Error("Zahl der Grenze fehlt");
      const tr = t.getBoundingClientRect(), oben = kr.top + parseFloat(cs.borderTopWidth) + parseFloat(cs.paddingTop), links = kr.left + parseFloat(cs.borderLeftWidth) + parseFloat(cs.paddingLeft);
      if (tr.top < oben - 0.5 || tr.left < links - 0.5) throw new Error("„" + t.textContent + "“ ragt in den Rand der Karte: oben " + Math.round(oben - tr.top) + " px, links " + Math.round(links - tr.left) + " px");
      if (!q.querySelector("small[id$=-z] br")) throw new Error("Zahlen der Quote nicht in Zeilen"); }
    k.scrollIntoView({block: "start"});`]];
// Hauptkarte Heute (Plan 09.12.2026, D1): ein Hauptknopf (Gehen), Pause, Beginn korrigieren und Heute eintragen als Textknöpfe (44 px); schmal steht der
// Hauptknopf über die volle Breite vorn, breit rechts außen neben dem Text. Dazu die Balken in Heute und Woche (nur Bild, die Werte stehen als Text).
export const DEMO_HAUPTKARTE = [["start/hauptkarte", "start", `${STEMPEL_START} await __ruhig(); const k = document.querySelector("#inhalt .heute-karte"), kn = k.querySelector(".knoepfe");
    const prim = [...kn.querySelectorAll(".prim")], leise = [...kn.querySelectorAll("button.leise")];
    if (prim.length !== 1 || prim[0].id !== "hk-gehen") throw new Error("Nicht genau ein Hauptknopf (Gehen)");
    if (leise.map(b => b.textContent).join() !== "Pause,Beginn korrigieren,Heute eintragen") throw new Error("Textknöpfe: " + leise.map(b => b.textContent).join());
    if ([prim[0], ...leise].some(b => b.offsetHeight < 44)) throw new Error("Knopf der Hauptkarte unter 44 px");
    const breit = parseFloat(getComputedStyle(document.querySelector("#inhalt .dash")).width) >= ${QUOTE_SPALTEN_AB}, p = prim[0].getBoundingClientRect(), t = k.querySelector(".gross").getBoundingClientRect();
    if (breit ? leise.some(b => b.getBoundingClientRect().left > p.left) || p.left < t.right : Math.abs(p.width - kn.getBoundingClientRect().width) > 1 || leise.some(b => b.getBoundingClientRect().top < p.bottom))
      throw new Error("Hauptknopf nicht " + (breit ? "rechts außen neben dem Text" : "vorn über die volle Breite"));
    for (const b of k.parentElement.querySelectorAll(".k-balken")) { const bb = b.getBoundingClientRect(), f = b.firstElementChild.getBoundingClientRect();
      if (b.getAttribute("aria-hidden") !== "true" || f.width > bb.width + 0.5 || f.width % 1) throw new Error("Balken: nicht aria-hidden, zu lang oder auf halben Pixeln"); }
    if (document.querySelectorAll("#inhalt .k-tag .k-balken, #inhalt .k-woche .k-balken").length !== 2) throw new Error("Balken in Heute und Woche fehlen");`],
  // Notiz zum Tag in der Karte Heute (Entscheidung des Entwicklers 16.12.2026): Textknopf ab 44 px, Feld in der Karte statt Blatt; Escape verwirft ohne Verlust,
  // Speichern zeigt die Anmerkung im Knopf und bietet Rückgängig an
  ["start/heute-notiz-leer", "start", `await __ruhig(); const k = document.querySelector("#inhalt .heute-karte #hk-notiz-knopf"), f = document.querySelector("#hk-notiz-form");
    if (!k || k.textContent !== "Notiz" || k.offsetHeight < 44) throw new Error("Knopf Notiz fehlt, trägt schon Text oder unter 44 px: " + k?.textContent);
    if (!f.hidden) throw new Error("Feld offen ohne Tipp");
    k.click(); __f("#hk-notiz-text", "weg"); document.querySelector("#hk-notiz-text").dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}));
    if (!f.hidden || document.querySelector("#hk-notiz-text").value !== "" || document.activeElement !== k) throw new Error("Escape verwirft nicht oder Fokus nicht zurück am Knopf");
    k.scrollIntoView({block: "center"});`],
  ["start/heute-notiz-offen", "start", `await __ruhig(); document.querySelector("#hk-notiz-knopf").click(); await __ruhig(); __f("#hk-notiz-text", "Zahnarzt 10 Uhr");
    if (document.activeElement?.id !== "hk-notiz-text") throw new Error("Fokus nicht im Feld");
    if (document.querySelector("#blatt.auf")) throw new Error("Notiz öffnet ein Blatt");
    if (document.querySelector("#hk-notiz-knopf").offsetHeight) throw new Error("Knopf Notiz bleibt neben dem offenen Feld sichtbar");
    for (const b of document.querySelectorAll("#hk-notiz-form button")) if (b.offsetHeight < 44) throw new Error("Knopf unter 44 px: " + b.textContent);
    document.querySelector("#hk-notiz-form").scrollIntoView({block: "center"});`, {fokus: true}],
  // Lange Anmerkung: eine Zeile, am Handy mit … gekürzt, nie über den Rand der Karte; verglichen ohne Leerzeichen-Art (beschriften hält „10 Uhr“ mit geschütztem Leerzeichen zusammen)
  ["start/heute-notiz-gespeichert", "start", `await __ruhig(); const __n = "Zahnarzt 10 Uhr, danach Werkstatt und die Unterlagen für die Steuer abholen";
    document.querySelector("#hk-notiz-knopf").click(); __f("#hk-notiz-text", __n); document.querySelector("#hk-notiz-ok").click(); await __ruhig();
    const k = document.querySelector("#hk-notiz-knopf"), t = k?.querySelector("span");
    if (!k || k.textContent.replace(/\\s/g, " ") !== __n || !document.querySelector("#hk-notiz-form").hidden) throw new Error("Notiz nach dem Speichern nicht im Knopf: " + k?.textContent);
    if (k.getBoundingClientRect().right > k.closest(".heute-karte").getBoundingClientRect().right - 1 || t.getBoundingClientRect().height > k.offsetHeight) throw new Error("Lange Notiz ragt aus der Karte oder bricht um");
    if (innerWidth < 500 && !(t.scrollWidth > t.clientWidth)) throw new Error("Lange Notiz am Handy nicht gekürzt");
    if (!document.querySelector("#rueck:not([hidden])")) throw new Error("Rückgängig fehlt nach dem Speichern");
    k.scrollIntoView({block: "center"});`]];
export const SONDER = [SONDER_ZUSTAND("start")];
// Pausen sichtbar (05.12.2026): Hinweis zur Pflichtpause in der Karte Heute bei laufender Uhr, vor und nach der Schwelle. Die Uhr beginnt
// so viele Minuten vor jetzt, dass die Schwelle von PFLICHT_AB Minuten in sek Sekunden erreicht ist (42 Minuten: Beginn 3:18 Std. vor jetzt),
// damit Laufzeit und „Noch …“ zusammenpassen. Die Stufe (sonst aus GET /api/stempel, stempel._pflicht_stufen) ist vorgetäuscht: Bei der festen
// Prüf-Uhr 10:30 liegen höchstens 4:30 Std. in der Regelarbeitszeit (ab 06:00), die übliche Schwelle von 6 Std. passt nicht hinein. Mit 4 Std.
// beginnt die Uhr um 07:12 bzw. 06:29, ohne Kappzeit davor (vorher 05:12 und 04:29, Prüfbefund 06.12.2026; Test in test_pruef_design).
const PFLICHT_AB = 240;
const PFLICHT_UM = sek => `const __b = new Date(Date.now() - (${PFLICHT_AB * 60} - ${sek}) * 1000), beginn = String(__b.getHours()).padStart(2, "0") + ":" + String(__b.getMinutes()).padStart(2, "0");
    if (await __api("POST", "/stempel", {aktion: "start", art: "ho", beginn}) !== 200) throw new Error("Uhr startet nicht um " + beginn); await stempelLaden();
    const echtP = api; api = async (m, p, b) => { const r = await echtP(m, p, b);
      if (m !== "GET" || p !== "/stempel" || !r.laeuft) return r;
      return {...r, pflichtpause: [{min: (r.sekunden + ${sek}) / 60, ab: ${PFLICHT_AB}, pause: 30, abzug: 30}]}; };
    await zeigen(); await __ruhig(); const h = document.querySelector("#inhalt .pp-hinweis");`;
export const DEMO_PFLICHTHINWEIS = [
  ["start/pflichtpause-vor", "start", `${PFLICHT_UM(42 * 60)}
    if (!h || !h.textContent.includes("Noch 00:42")) throw new Error("Hinweis vor der Schwelle: " + h?.textContent);`],
  ["start/pflichtpause-nach", "start", `${PFLICHT_UM(-60)}
    if (!h || !h.textContent.includes("30 min werden abgezogen")) throw new Error("Hinweis nach der Schwelle: " + h?.textContent);`],
  // Blatt der Stempeluhr (Hinweis nach „<br>“ im .hinweis.mitte), vor der Schwelle (Prüfrunde 1, Befund 8)
  ["start/pflichtpause-blatt", "start", `${PFLICHT_UM(42 * 60)} await stempelBlatt(); await __ruhig();
    const hb = document.querySelector("#blatt-inh .pp-hinweis");
    if (!hb || !hb.textContent.includes("Noch 00:42")) throw new Error("Hinweis im Blatt: " + hb?.textContent);`],
];
// Auftrag 14.12.2026 (T2): bei laufender Uhr gehen beide Quote-Karten mit dem Dienst (Ring, Prozent, Zeilen); Werte fest (QUOTE_LIVE)
export const DEMO_QUOTE_LIVE = [
  ["start/stempel-laeuft-quote", "start", `${QUOTE_LIVE} ${QUOTE_LIVE_TAKT("#inhalt .quote .ring", "#inhalt .quote.q-monat")}
    document.querySelector("#inhalt .quote.q-monat").scrollIntoView({block: "center"});`],
];
