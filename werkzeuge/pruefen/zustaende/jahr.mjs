// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Zustände der Seite jahr für die Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Form wie in pruef_design.mjs: [Name, Seite, Klick-Skript, Schalter].
// Exportiert nur Listen von Zuständen (Abschnitte); pruef_design.mjs setzt sie in seine Reihenfolge je Phase (LEER, DEMO, ROT) ein und prüft beim Start,
// dass jeder Zustand zu dieser Seite gehört und in einer Phase steht.
import {QUOTE_LIVE, QUOTE_LIVE_TAKT, SONDER_ZUSTAND} from "./gemeinsam.mjs";
import {AMPEL_GELB_UEBER, QUOTE_ZWEI} from "./monat.mjs";

// Ein Zustand, der die Antwort von /jahr nur im Browser ändert, lässt die Karten der Quote-Ampel weg (Statement im api-Ersatz mit Methode m, Pfad p,
// Antwort r): Sie trügen die echten Live-Werte des laufenden Monats und Jahres (quoteLiveSumme) über die geänderte Antwort
const OHNE_KARTEN = `if (m === "GET" && String(p).startsWith("/quote/ampel")) { delete r.karte; if (r.jahr) delete r.jahr.karte; return r; }`;
// Homeoffice-Modus nur im Browser umstellen (die Demo sperrt Regel-Änderungen) und neu zeichnen. Der Dienst rechnet weiter „mit Grenze“; seine
// Ampeln sind darum leer wie in jedem Modus ohne Grenze (bericht.quote_ampel: Stufe ""), die Zahlen der Karten bleiben
const MODUS = m => `${m === "mit" ? "" : `const echtM = api; api = async (mm, pp, bb) => { const r = await echtM(mm, pp, bb);
      if (mm === "GET" && String(pp).startsWith("/quote/ampel")) { r.stufe = ""; if (r.jahr) r.jahr.stufe = ""; } return r; };`}
    KONFIG = {...KONFIG, ho_modus: "${m}"}; seitenCacheLeeren(); navAnpassen(); await zeigen(); await __ruhig();`;

// Lange Werte in der Tabelle der Monate (Antwort nur im Browser geändert): lang = Texte der Summe, Monate mit dreistelligen Stunden
const LANGE_WERTE = lang => `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      ${OHNE_KARTEN}
      if (m !== "GET" || !String(p).startsWith("/jahr/")) return r;
      const lang = ${JSON.stringify(lang)};
      r.monate.forEach(x => { x.text = {...x.text, ...lang, ho: "199:59", dst: "199:59"}; x.summe = {...x.summe, ho_tage: 23, dst_tage: 23, urlaub: 30, soll_tage: 23}; });
      r.text = {...r.text, ...lang}; r.gesamt = {...r.gesamt, ho_tage: 230, dst_tage: 229, urlaub: 30, soll_tage: 251}; return r; };`;
// Kein Text einer Zelle reicht in den Text der Nachbarzelle (jede Zeile, auch „Summe“); gemessen wird die Breite des Textes, nicht der Zelle
const TEXT_UEBERLAPPT = `const breite = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
    for (const tr of document.querySelectorAll("#inhalt table.jahr-tab tr")) {
      const zellen = [...tr.children].filter(z => z.offsetParent && z.textContent.trim());
      for (let i = 1; i < zellen.length; i++) if (breite(zellen[i - 1]).right + 2 > breite(zellen[i]).left)
        throw new Error("Text überlappt: „" + zellen[i - 1].textContent + "“ und „" + zellen[i].textContent + "“");
    }
    document.querySelector("#inhalt table.jahr-tab").scrollIntoView({block: "center"}); await __ruhig();`;
const TABELLE_SCHRIFT = 2;                                     // doppelte Schrift wie die Kombination schrift200

export const DEMO = [
  // Auftrag 19.12.2026: Ampel des Jahres gelb, jetzt über der Grenze: Ring gelb, nicht rot
  ["jahr/ampel-gelb-jetzt-ueber", "jahr", `${AMPEL_GELB_UEBER}
    const a = document.querySelector("#inhalt .jahr-karte .hero .quote-ampel.ampel-gelb"), f = a?.closest(".hero").querySelector(".ring .fort");
    if (!a || !f) throw new Error("Ampel oder Ring des Jahres fehlt");
    const p = document.createElement("i"); p.style.color = "var(--gelb)"; a.append(p); const soll = getComputedStyle(p).color; p.remove();
    if (getComputedStyle(f).stroke !== soll) throw new Error("Ring des Jahres nicht gelb: " + getComputedStyle(f).stroke);`],
  // Debugging 29.11. anzeige: Startwerte = Startwerte der Demo plus Summe Januar und Februar, so passt die Summe des Jahres (Startwerte + März bis Dezember) wie in der App
  // Startwerte ab 01.03. (R6): Zeile „Stand bis 28.02.2026 (Startwerte)“, Januar und Februar mit dem Satz „vor Beginn der Erfassung“, Zeile „Startwerte bis …“ vor der Summe; Antwort nur im Browser ergänzt
  ["jahr/mit-startwerten", "jahr", `const echt = api; let j; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m === "GET" && String(p).startsWith("/jahr/")) { const vorher = r.monate.filter(x => x.monat < 3), summe = k => vorher.reduce((s, x) => s + (x.summe[k] || 0), r.gesamt.start?.[k] || 0);
        r.gesamt = {...r.gesamt, start: {ab: r.jahr + "-03-01", ...Object.fromEntries(["ho_min", "dst_min", "urlaub", "gleittage", "krank", "kind_krank"].map(k => [k, summe(k)]))}};
        r.monate.forEach(x => { x.vor_beginn = x.monat < 3; }); j = r; }
      ${OHNE_KARTEN}
      return r; };
    await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt").innerText.includes("Stand bis 28.02.")) throw new Error("Zeile Stand bis fehlt");
    if (document.querySelectorAll("#inhalt tr.vor-beginn td[colspan]").length !== 1 || !document.querySelector("#inhalt tr.vor-beginn").innerText.includes("Jan–Feb")) throw new Error("Monate vor Beginn nicht als eine Zeile „Jan–Feb“");
    if (!document.querySelector("#inhalt tr.start-zeile")?.innerText.includes("Startwerte bis 28.02.")) throw new Error("Zeile Startwerte bis fehlt");
    const ab = j.monate.filter(x => x.monat >= 3), plus = k => j.gesamt.start[k] + ab.reduce((s, x) => s + (x.summe[k] || 0), 0);
    if (plus("ho_min") !== j.gesamt.ho_min || plus("dst_min") !== j.gesamt.dst_min) throw new Error("Summe des Jahres ist nicht Startwerte plus März bis Dezember");`],
  // UX-Prüfung 05.12.2026, Punkt 11: Beginn der Erfassung am 01.09.: eine Zeile „Jan–Aug“, Säulen nur September bis Dezember (breiter); Antwort nur im Browser geändert
  ["jahr/vor-beginn-zusammen", "jahr", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m === "GET" && String(p).startsWith("/jahr/")) r.monate.forEach(x => { x.vor_beginn = x.monat < 9; });
      return r; };
    await zeigen(); await __ruhig();
    const vor = [...document.querySelectorAll("#inhalt tr.vor-beginn")];
    if (vor.length !== 1 || !vor[0].innerText.includes("Jan–Aug")) throw new Error("Monate vor Beginn nicht als eine Zeile „Jan–Aug“");
    const saeulen = [...document.querySelectorAll("#inhalt .balken a")];
    if (saeulen.length !== 4 || saeulen.some(a => a.getBoundingClientRect().width < 44)) throw new Error("Säulen vor Beginn nicht weg oder schmaler als 44 px");`],
  // Nacharbeit UX-Prüfung 05.12.2026, Punkt 11: volles Jahr mit 12 Säulen; jede Säule ist als Ganzes antippbar, die Tippfläche mindestens 24 px breit
  // (WCAG 2.5.8) und 44 px hoch, ohne Lücke zur Nachbarsäule. Die Demo mit festem Samen beginnt erst im Jahr: Antwort nur im Browser ohne Monate vor Beginn
  ["jahr/volles-jahr-saeulen", "jahr", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m === "GET" && String(p).startsWith("/jahr/")) r.monate.forEach(x => { x.vor_beginn = false; });
      return r; };
    await zeigen(); await __ruhig();
    const saeulen = [...document.querySelectorAll("#inhalt .balken a")], r = a => a.getBoundingClientRect();
    if (saeulen.length !== 12 || saeulen.some(a => r(a).width < 24 || r(a).height < 44)) throw new Error("Nicht 12 Säulen oder eine Tippfläche unter 24 × 44 px");
    if (saeulen.slice(1).some((a, i) => r(a).left - r(saeulen[i]).right > 0.5)) throw new Error("Lücke zwischen den Säulen nicht tippbar");
    saeulen[0].closest(".card").scrollIntoView({block: "center"});`],
  // Kappung der Gleitzeit (23.11.2026): „gekappt am …“ unter dem Gleitzeit-Verlauf des Jahres (Antwort nur im Browser ergänzt)
  ["jahr/gleitzeit-gekappt", "jahr", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      return m === "GET" && String(p).startsWith("/gleitzeit/verlauf/") ? {...r, kappungen: [{datum: r.jahr + "-09-30", verfallen_min: 450, text: "gekappt am 30.09.: 07:30 Std. verfallen"}]} : r; };
    await zeigen(); await __ruhig();
    const k = document.querySelector("#inhalt .gz-verlauf")?.closest(".card")?.querySelector(".kappung"); if (!k) throw new Error("Kappung unter dem Verlauf fehlt");
    k.scrollIntoView({block: "center"});`],
  // Auftrag 29.11. restapp (R5): lange Werte in der Tabelle der Monate (Quote 100,00 %, Stunden vierstellig, Tage dreistellig; Antwort nur im Browser
  // geändert). Kein Text darf in den Text der Nachbarzelle reichen (Befund: „Summe“ lag über „51,08 %“); gemessen wird die Breite des Textes, nicht der Zelle
  ["jahr/lange-werte", "jahr", `${LANGE_WERTE({quote: "100,00 %", ho: "1360:00", dst: "1359:59", ist: "2719:59"})}
    await zeigen(); await __ruhig();
    ${TEXT_UEBERLAPPT}`],
  // N8 (Auftrag 12.12.2026): „Summe“ lag über „51,08 %“. Quote mit zwei Nachkommastellen unter 100 % und doppelte Schrift in der Tabelle samt Hülle (die
  // Container-Abfragen rechnen in ihrer Schrift; wie start/kacheln-grosse-schrift nur dieser Teil, die Kombination schrift200 vergrößert den Rest); dieselbe Messung wie jahr/lange-werte, Zeile Summe eingeschlossen
  ["jahr/quote-grosse-schrift", "jahr", `${LANGE_WERTE({quote: "51,08 %", ho: "1360:00", dst: "1359:59", ist: "2719:59"})}
    await zeigen(); await __ruhig();
    [...document.querySelectorAll("#inhalt .jahr-tbl, #inhalt .jahr-tbl *")].map(e => [e, parseFloat(getComputedStyle(e).fontSize)]).forEach(([e, g]) => { e.style.fontSize = g * ${TABELLE_SCHRIFT} + "px"; e.__gr = 1; });
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const summe = [...document.querySelectorAll("#inhalt table.jahr-tab tr")].find(tr => tr.textContent.includes("Summe"));
    if (!summe?.textContent.includes("51,08")) throw new Error("Zeile Summe ohne die lange Quote");
    for (const z of summe.children) if (z.scrollWidth > z.clientWidth + 1) throw new Error("Text ragt aus der Zelle: " + z.textContent.trim());
    ${TEXT_UEBERLAPPT}`],
  // Ohne Grenze: kein Spielraum, also keine Reiterleiste (aufbau.md 8)
  ["jahr/ohne-spielraum", "jahr", `${MODUS("ohne")}
    if (document.querySelector("#reiter [role=tab]")) throw new Error("Reiterleiste ohne Spielraum");`],
  // Ohne Homeoffice: der Bereich heißt „Jahr“ (Festlegung A4), Titel und Leisteneintrag
  ["jahr/ohne-homeoffice", "jahr", `${MODUS("kein")}
    if (document.querySelector("#titel").textContent !== "Jahr") throw new Error("Titel ohne Homeoffice: " + document.querySelector("#titel").textContent);`],
  // Jahresrückblick (22.11.2026): Kachel Krank in der Reihe der Summen, Knopf „Jahres-PDF“ unter der Tabelle, darunter die Karte Gleitzeit-Verlauf
  ["jahr/rueckblick", "jahr", `await zeigen(); await __ruhig();
    if (!document.querySelector('#inhalt .jahr-karte .raster [data-modul="krank"]')) throw new Error("Kachel Krank fehlt");
    if (!document.querySelector('#inhalt .knoepfe a.btn.prim[href$=".pdf"][href*="api/jahr/"]')) throw new Error("Knopf Jahres-PDF fehlt");
    if (modulAn("gleitzeit") && !document.querySelector("#inhalt svg.gz-verlauf")) throw new Error("Gleitzeit-Verlauf fehlt");
    document.querySelector('#inhalt .knoepfe a.btn.prim[href*="api/jahr/"]').scrollIntoView({block: "center"}); await __ruhig();`],
  // Auftrag 29.11. ampel: Karte „Jahr … – Ist“ mit der Ampel des Jahres (seit Plan 09.12.2026 neben dem Ring; Antwort nur fürs Bild); ein vergangenes Jahr ohne Ampel
  ["jahr/quote-ampel", "jahr", `${QUOTE_ZWEI}
    const a = document.querySelector('#inhalt .jahr-karte .hero .txt div.quote-ampel[data-ampel="jahr"]');   // Plan 09.12.2026: im Kopf neben dem Ring
    if (!a?.matches(".ampel-gruen")) throw new Error("Ampel Jahr fehlt oder steht nicht neben dem Ring");
    const h = document.querySelector("#inhalt .jahr-karte h2"), t = h?.textContent.trim();
    if (t !== "Jahr " + jahr + " – Ist" || !h.offsetParent || !h.offsetHeight) throw new Error("Titel der Jahreskarte fehlt oder unsichtbar: " + t);`],
  // Debugging 29.11. istzeit: unter „Ist-Zeit“ die bei „Krank im Dienst“ aufgefüllte Zeit wie auf Monat (Antwort nur im Browser ergänzt);
  // mit Platz stehen „T HO“ und „T Büro“ einzeilig wie die anderen Spaltenköpfe
  ["jahr/ist-zeit-auffuellung", "jahr", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m === "GET" && String(p).startsWith("/jahr/")) { r.gesamt = {...r.gesamt, aufgefuellt_min: 204}; r.text = {...r.text, aufgefuellt: "03:24"}; }
      return r; };
    await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .jahr-karte .hero")?.innerText.includes("davon Krank im Dienst aufgefüllt 03:24")) throw new Error("Auffüllung unter Ist-Zeit fehlt");
    const koepfe = [...document.querySelectorAll("#inhalt table.jahr-tab thead th")].filter(t => t.offsetParent);
    if (innerWidth >= 1000 && new Set(koepfe.map(t => t.offsetHeight)).size > 1) throw new Error("Spaltenköpfe ungleich hoch");`],
  // Das Vorjahr liegt vor dem Beginn der Demo (Satz „Vor dem Erfassungsbeginn“, eigener Zustand jahr/vor-beginn); hier geht es um die Karte ohne Ampel,
  // darum nur im Browser ohne vor_erfassung_ab
  ["jahr/vergangen-ohne-ampel", "jahr", `const echtV = api; api = async (m, p, b) => { const r = await echtV(m, p, b);
      if (m === "GET" && String(p).startsWith("/jahr/")) r.vor_erfassung_ab = "";
      return r; };
    jahr = heute.getFullYear() - 1; await zeigen(); await __ruhig();
    if (document.querySelector("#inhalt .quote-ampel")) throw new Error("Ampel im vergangenen Jahr");
    if (document.querySelector("#inhalt .jahr-karte h2")?.textContent.trim() !== "Jahr " + jahr + " – Ist") throw new Error("Titel im vergangenen Jahr");
    // Debugging 29.11. istzeit: leerer Ring ohne Bogen (sonst zeigt die runde Kappe einen Punkt auf 12 Uhr)
    if (document.querySelector("#inhalt .jahr-karte .ring")?.innerText.includes("–") && document.querySelector("#inhalt .jahr-karte .ring .fort")) throw new Error("Bogen auf leerem Ring");`],
  // Fund F8 (12.12.2026): lange Jahreswerte „855:26 HO · 819:22 Büro“ brechen nur am Punkt um, nie zwischen Zahl und Einheit; Antwort nur im Browser
  ["jahr/summe-lange-werte", "jahr", `const echt = api; api = async (m, p, b) => { const r = await echt(m, p, b);
      if (m === "GET" && String(p).startsWith("/jahr/")) r.text = {...r.text, ho: "855:26", dst: "819:22"};
      return r; };
    await zeigen(); await __ruhig();
    const knoten = [...document.querySelectorAll("#inhalt .jahr-karte .hero span")].flatMap(s => [...s.childNodes]).find(n => n.nodeType === 3 && n.data.includes("819:22"));
    if (!knoten) throw new Error("Jahreswerte HO und Büro fehlen");
    for (const [zahl, einheit] of [["855:26", "HO"], ["819:22", "Büro"]]) {
      const von = knoten.data.indexOf(zahl), r = document.createRange();
      r.setStart(knoten, von); r.setEnd(knoten, knoten.data.indexOf(einheit, von) + einheit.length);
      if (new Set([...r.getClientRects()].map(x => Math.round(x.top))).size > 1) throw new Error(zahl + " " + einheit + " bricht zwischen Zahl und Einheit um");
    }`],
  // Abnahme 16.12.2026: ein Jahr ganz vor dem Erfassungsbeginn (die Demo beginnt im Prüfjahr) zeigt nur den Satz, keine Zahlen, keine Tabelle, kein PDF
  ["jahr/vor-beginn", "jahr", `jahr = heute.getFullYear() - 5; await zeigen(); await __ruhig();
    if (!document.querySelector("#inhalt .jahr-karte .leer")?.innerText.startsWith("Vor dem Erfassungsbeginn (")) throw new Error("Satz vor dem Erfassungsbeginn fehlt");
    if (document.querySelector("#inhalt table, #inhalt .ring, #inhalt .knoepfe")) throw new Error("Zahlen vor dem Erfassungsbeginn");`],
];
// Sonder-Kombinationen (Glas aus, Bewegung, Druck, Kontrast): eine Messung dieser Seite je Kombination (gemeinsam.mjs)
export const SONDER = [SONDER_ZUSTAND("jahr")];
// Auftrag 14.12.2026 (T2b): laufendes Jahr bei laufender Uhr. Quote und HO der Jahreskarte und die Zeile des laufenden Monats kommen vom Dienst
// (60-s-Takt), die Ist-Zeit zählt die laufenden Minuten mit (gebucht + laufendeMinuten).
export const DEMO_QUOTE_LIVE = [
  ["jahr/stempel-laeuft", "jahr", `${QUOTE_LIVE} ${QUOTE_LIVE_TAKT("#inhalt .jahr-karte .ring", "#inhalt .jahr-karte .hero", "window.__qlEcht.jahr.karte.text.ho")}
    const __j = await api("GET", "/jahr/" + jahr), __ist = zeitText(__j.gesamt.ist_soll_min + laufendeMinuten()), __kopf = document.querySelector("#inhalt .jahr-karte .hero");
    if (!(laufendeMinuten() > 0) || !__kopf.innerText.includes("Ist-Zeit " + __ist)) throw new Error("Ist-Zeit ohne die laufende Uhr, erwartet " + __ist + ": " + __kopf.innerText);
    const __zeile = document.querySelector('#inhalt .jahr-tab tr[data-arg="[' + (heute.getMonth() + 1) + ']"]');
    const __text = (__zeile?.textContent || "").replace(/\\s+/g, " ");   // Text ohne Layout (Umbrüche), Leerzeichen einheitlich
    if (!__text.includes("77,77 %") || !__text.includes(window.__qlEcht.karte.text.ho)) throw new Error("Zeile des laufenden Monats ohne die Werte des Dienstes: " + __text);`],
];
