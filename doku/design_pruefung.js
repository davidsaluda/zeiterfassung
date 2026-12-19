// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Design-Messung in der Seite (nur zum Prüfen, gehört nicht zur App): in der Browser-Konsole einfügen, dann `await designPruefung()`.
// designMessen() misst den Zustand, der gerade zu sehen ist (auch ein offenes Blatt); designPruefung() geht alle Seiten im Ausgangszustand durch.
// Gemeldet wird: Überlauf nach rechts, Kontrast unter WCAG AA, Tippflächen unter 44 px (beide Designs, seit 08.12.2026), Bedienelemente ohne Namen für
// Screenreader, abgeschnittener Text, Bedienelemente ohne Abstand zueinander oder zum Kartenrand, übereinanderliegender Text, Feld mit Fokus außerhalb des Bildes,
// Zähler an der Beschriftung (zahl), Text am Pillenrand der Handy-Tableiste (pille), runde Elemente, die nicht rund sind (rund), Knopf einer Spalte mit fester Lage
// unter dem Fensterrand (fenster), Inhalt, der auch ganz unten gerollt unter der Tableiste oder der Rückgängig-Leiste läge (verdeckt),
// Stempel-Taste, die aus der Tableiste ragt oder nicht mittig darin sitzt (leiste), Titel, der mitten im Wort umbricht (umbruch), Knopf oder Symbol,
// das teilweise aus einem Elternteil mit overflow hidden ragt (abgeschnitten), Text über den Rand seiner Karte oder Kachel (abgeschnitten),
// Texte nebeneinander mit weniger als ENG px Abstand (eng), „NaN“ als Text oder Feldwert (nan), Kopfreihe der Seitenleiste in zwei Zeilen (leiste).
// Kontrast auf festen, durchscheinenden Flächen (glas-kontrast) misst nicht designMessen, sondern pruef_design.mjs mit designGlasZiele,
// designGlasVerbergen und designGlasAuswerten gegen ein Bild der Seite: Was hinter das Glas rollt, steht in keinem Vorfahren (Fund G1, 14.12.2026).
// Ein offenes Erklär-Fenster (popover) oder Blatt verdeckt die Seite: gemessen wird nur es selbst, Abstände zählen gegen seinen Rand.
const ZAHL = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
// Jede CSS-Farbe (auch color-mix, color(srgb …)) als [r, g, b, a]; auch die Sonder-Kombinationen der Prüfung (pruef_design.mjs) fragen damit.
window.designFarbe = text => {
  ZAHL.clearRect(0, 0, 1, 1); ZAHL.fillStyle = "#000"; ZAHL.fillStyle = text; ZAHL.fillRect(0, 0, 1, 1);
  const d = ZAHL.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255];
};
// Mindestkontrast für Umrisse, Ränder und Marken (WCAG 1.4.11, Bedienelemente und Grafiken).
const KONTRAST_RAND = 3;
const LUECKE = 4;                                            // px Mindestabstand: Zähler zur Beschriftung, Text zum Pillenrand
const RUND_TOLERANZ = 1;                                     // px, um die ein Element mit border-radius 50 % breiter als hoch sein darf
const PFEIL = 24;                                            // px, die der Pfeil eines Auswahlfelds (select, Chrome) rechts vom Text braucht
const MITTE_TOLERANZ = 2;                                     // px, um die die Stempel-Taste von der Mitte der Tableiste abweichen darf
const ENG = 2;                                               // px Mindestabstand zweier Texte nebeneinander (Achse „KW 36KW 40“, Auftrag 24.11.2026)
const NAN = /\bNaN\b/;                                       // Zahl, die nicht gerechnet werden konnte („NaN:NaN“ in Feldern der Regeln, 26.11.2026)
const RAHMEN = ".card, .kachel";                             // Karten und Kacheln: Text darin bleibt innerhalb ihres Randes
const TABELLE_AB = 700;                                      // px Fensterbreite am Rechner, ab der eine Tabelle im Lizenztext nicht mehr umbrechen darf
// Eingabefelder, deren Inhalt immer ganz zu sehen sein muss, und solche, bei denen nur der Platzhalter zählt (leeres Feld)
// Maße der unsichtbaren Kopie eines Eingabefelds: so breit wie der Inhalt, außerhalb des Flusses
const KOPIE_MASS = Object.entries({"field-sizing": "content", width: "auto", "min-width": "0", "max-width": "none", flex: "none", position: "absolute", visibility: "hidden", "pointer-events": "none"});
const FELD_GANZ = ["date", "time", "month", "week", "datetime-local", "number"], FELD_PLATZHALTER = ["text", "search", "tel", "email", "url", "password"];
// ---- Kontrast-Rechnung (reine Funktionen ohne Bezug auf die Seite, in einem Namensraum: Die App hat eigene
// globale Namen wie kontrast (darstellung.js), und dieses Skript läuft im selben Bereich. tests/test_pruef_design_glas.py führt den Block allein in Node aus)
const designRechnung = (() => {
  const KONTRAST_TEXT = 4.5, KONTRAST_GROSS = 3;              // WCAG 1.4.3: Text, große Schrift
  const GROSS_PX = 24, GROSS_FETT_PX = 18.66;                  // ab hier gilt Schrift als groß (fett ab GROSS_FETT_PX)
  const KONTRAST_SPIEL = 0.05;                                 // Rundung der Farbwerte: erst darunter ist es ein Befund
  // Farbe o ([r, g, b, a]) über dem deckenden Grund u.
  const ueber = (o, u) => { const a = o[3]; return [o[0] * a + u[0] * (1 - a), o[1] * a + u[1] * (1 - a), o[2] * a + u[2] * (1 - a), 1]; };
  // Relative Helligkeit einer Farbe [r, g, b] (WCAG).
  const hell = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  // Kontrastverhältnis zweier deckender Farben (1 bis 21).
  const kontrast = (a, b) => { const x = hell(a), y = hell(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  // Nötiger Kontrast für Text der Größe gr px (fett: Gewicht ab 700).
  const noetigFuer = (gr, fett) => gr >= GROSS_PX || (gr >= GROSS_FETT_PX && fett) ? KONTRAST_GROSS : KONTRAST_TEXT;
  // Gezeichneter Hintergrund im Kasten {x, y, w, h} (Bildpixel) eines RGBA-Bilds der Breite breite: der Pixel mit der mittleren Helligkeit (Median).
  // Warum Median: Symbole und Kanten am Rand des Textkastens sollen den Wert nicht verschieben, ein Mittelwert mischte sie ein. -> [r, g, b, 1]
  function glasGrund(pixel, breite, kasten) {
    const alle = [];
    for (let y = kasten.y; y < kasten.y + kasten.h; y++) for (let x = kasten.x; x < kasten.x + kasten.w; x++) {
      const i = (y * breite + x) * 4; alle.push([pixel[i], pixel[i + 1], pixel[i + 2]]);
    }
    alle.sort((a, b) => hell(a) - hell(b));
    return [...alle[Math.floor(alle.length / 2)], 1];
  }
  // Befund-Texte für ziele (designGlasZiele, Kästen in CSS-px) gegen ein RGBA-Bild breite × hoehe mit mass Bildpixeln je CSS-px: je Text unter
  // seinem nötigen Kontrast „<Kontrast> <Element> „<Text>“ <Größe>px auf rgb(…)“. Kästen am Bildrand abgeschnitten, ganz außerhalb übergangen.
  function glasBefunde(pixel, breite, hoehe, mass, ziele) {
    const aus = [];
    for (const z of ziele) {
      const x = Math.floor(z.kasten.x * mass), y = Math.floor(z.kasten.y * mass);
      const kasten = {x, y, w: Math.min(breite - x, Math.ceil(z.kasten.w * mass)), h: Math.min(hoehe - y, Math.ceil(z.kasten.h * mass))};
      if (kasten.w < 1 || kasten.h < 1) continue;
      const grund = glasGrund(pixel, breite, kasten), k = kontrast(ueber(z.farbe, grund), grund);
      if (k < z.noetig - KONTRAST_SPIEL) aus.push(`${k.toFixed(2)} ${z.wer} „${z.text}“ ${Math.round(z.gr)}px auf rgb(${grund.slice(0, 3).join(", ")})`);
    }
    return aus;
  }
  // Kurzname eines Elements für Befunde: Tag, id und Klassen.
  const kurz = e => (e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (e.className && typeof e.className === "string" ? "." + e.className.trim().split(/\s+/).join(".") : "")).slice(0, 60);
  return {KONTRAST_SPIEL, ueber, hell, kontrast, noetigFuer, glasGrund, glasBefunde, kurz};
})();
// ---- Ende Kontrast-Rechnung
window.designMessen = function () {
  const farbe = window.designFarbe, {KONTRAST_SPIEL, ueber, kontrast, noetigFuer, kurz} = designRechnung;
  // Der Verlauf steht nur in --bg-img; --bg-schlimm ist sein ungünstigster Punkt (design.md 7.2). Über ein Hilfselement aufgelöst, weil getPropertyValue
  // ein color-mix() ungelöst liefert. Ohne --bg-schlimm gilt --bg (Stand vor dem neuen Design).
  const probe = document.createElement("i"); probe.style.cssText = "position:absolute;visibility:hidden;background-color:var(--bg-schlimm, var(--bg, #fff))"; document.body.append(probe);
  const schlimm = getComputedStyle(probe).backgroundColor; probe.remove();
  const grund = e => {                                        // Hintergrund hinter dem Element: Schichten von außen nach innen übereinanderlegen
    const kette = []; for (let k = e; k; k = k.parentElement) kette.unshift(k);
    let c = farbe(schlimm); c[3] = 1;
    for (const k of kette) { const b = farbe(getComputedStyle(k).backgroundColor); if (b[3] > 0) c = ueber(b, c); }
    return c;
  };
  const sichtbar = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && +s.opacity > 0.05 && (!e.checkVisibility || e.checkVisibility()); };
  const HAKEN = "[type=checkbox]";                    // im Befund tipp: Haken und Schalter haben eine eigene Ausnahme in pruef_design.mjs
  const name = e => (e.getAttribute("aria-label") || e.getAttribute("title") || e.textContent || e.getAttribute("placeholder") || e.value || "").trim();
  const wort = e => name(e).replace(/\s+/g, " ").slice(0, 22);
  const handy = document.body.dataset.design === "handy";
  const f = {ueberlauf: 0, kontrast: [], tipp: [], ohneName: [], abgeschnitten: [], stoesst: [], ueberlappt: [], fokus: [], flucht: [], rand3: [], zahl: [], pille: [], rund: [], fenster: [], verdeckt: [], leiste: [], umbruch: [], eng: [], nan: []};
  const soll = Math.min(innerWidth, screen.width);          // am Handy wächst innerWidth bei Überlauf mit, die Bildschirmbreite nicht
  f.ueberlauf = Math.max(0, Math.max(document.documentElement.scrollWidth, innerWidth) - soll);
  const blattOffen = document.querySelector("#blatt.auf"), pop = document.querySelector(":popover-open");
  let wurzeln = (pop ? [pop] : blattOffen ? [document.querySelector("#blatt-inh")]             // ein offenes Blatt oder Erklär-Fenster verdeckt die Seite: nur das messen
    : ["#inhalt", "#tag-daneben", "header", "#nav", "#seite", ".fuss"].map(s => document.querySelector(s))).filter(Boolean);
  if (!wurzeln.length) wurzeln.push(document.querySelector("main"));   // Seiten des Anmeldedienstes (kein #inhalt): der Hauptteil
  wurzeln = wurzeln.filter(Boolean);
  const KASTEN = "input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=file]):not([type=color]), select, textarea, button, a.btn, summary";
  for (const w of wurzeln) {
    const lauf = document.createTreeWalker(w, NodeFilter.SHOW_TEXT), gesehen = new Set(), texte = [];
    for (let n = lauf.nextNode(); n; n = lauf.nextNode()) {
      const e = n.parentElement; if (!n.textContent.trim() || !sichtbar(e)) continue;
      const b = document.createRange(); b.selectNodeContents(n);
      // Mit Punkten gekürzter Text und Zeilen eines Rollbereichs (Lizenztext der Hilfe): nur der sichtbare Teil zählt, verborgene Zeilen fallen weg
      const fluss = getComputedStyle(e), seite = fluss.overflowX !== "visible" ? e.getBoundingClientRect() : null, hoehe = fluss.overflowY !== "visible" ? e.getBoundingClientRect() : null;
      for (let r of b.getClientRects()) {
        if (seite) r = new DOMRect(r.left, r.top, Math.min(r.right, seite.right) - r.left, r.height);
        if (hoehe) { const oben = Math.max(r.top, hoehe.top); r = new DOMRect(r.left, oben, r.width, Math.min(r.bottom, hoehe.bottom) - oben); }
        if (r.width > 1 && r.height > 1) texte.push({e, r, t: n.textContent.trim().slice(0, 20)});
      }
      if (NAN.test(n.textContent)) f.nan.push(`Text „NaN“: ${kurz(e)} „${n.textContent.trim().slice(0, 24)}“`);
      if (gesehen.has(e)) continue; gesehen.add(e);
      const st = getComputedStyle(e), gr = parseFloat(st.fontSize), fett = +st.fontWeight >= 700;
      const vorn = ueber(farbe(st.color), grund(e)), k = kontrast(vorn, grund(e)), noetig = noetigFuer(gr, fett);
      if (k < noetig - KONTRAST_SPIEL) f.kontrast.push(`${k.toFixed(2)} ${kurz(e)} „${n.textContent.trim().slice(0, 24)}“ ${Math.round(gr)}px`);
    }
    // Text liegt auf Text: zwei Zeilenkästen verschiedener Elemente schneiden sich (abgeschnittene, ausgeblendete Teile zählen nicht)
    // sticky: eine feste Knopfzeile deckt den Inhalt, der darunter durchrollt (Tag-Spalte am Rechner: Inhalt unter Speichern, Leeren, Abbrechen)
    // Träger eines Texts: das nächste Element, das nicht im Zeilenfluss steht (oder ein SVG-Text). Teile desselben Satzes (fett, Komma dahinter)
    // haben denselben Träger und dürfen ohne Abstand aneinander stoßen; eigene Kästen (Flex-Teile, Achsen-Beschriftungen) nicht.
    const traeger = e => { for (let k = e; k; k = k.parentElement) if (k.tagName.toLowerCase() === "text" || !getComputedStyle(k).display.startsWith("inline")) return k; return null; };
    // Eine Tabellenzelle mit overflow hidden ist keine eigene Ebene: sonst fiele jedes Paar Nachbarzellen heraus (Kopf der Jahrestabelle „HOBÜROURL“).
    const zelle = k => k.tagName === "TD" || k.tagName === "TH";
    const zu = e => { for (let k = e; k && k !== w; k = k.parentElement) { const s = getComputedStyle(k); if ((s.overflow !== "visible" && !zelle(k)) || ["absolute", "fixed", "sticky"].includes(s.position)) return k; } return null; };
    for (let i = 0; i < texte.length; i++) for (let j = i + 1; j < texte.length; j++) {
      const a = texte[i], b = texte[j]; if (a.e === b.e || a.e.contains(b.e) || b.e.contains(a.e)) continue;
      const bx = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), by = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
      if ((bx <= 3 && -bx >= ENG) || by <= 0.4 * Math.min(a.r.height, b.r.height) || zu(a.e) !== zu(b.e)) continue;   // Zahlen zuerst: zu() ist teuer
      if (bx > 3) { f.ueberlappt.push(`„${a.t}“ auf „${b.t}“ (${kurz(a.e)} / ${kurz(b.e)})`); continue; }
      const ta = traeger(a.e), tb = traeger(b.e);
      if (!ta.contains(tb) && !tb.contains(ta)) f.eng.push(`„${a.t}“ ${(-bx).toFixed(1)} px an „${b.t}“ (${kurz(a.e)} / ${kurz(b.e)})`);
    }
    // Text ragt seitlich über den Rand seiner Karte oder Kachel oder eines Elternteils, das abschneidet (Sichtung 26.11.2026: „10-Stunden-Grenze um
    // 18:30“ lief in der Kachel Heute bei 375 px in die Nachbarkachel; die Kachel schneidet nicht ab, und die Messung oben sah nur das Element selbst).
    // Ein Rollbereich dazwischen zeigt den Rest beim Rollen; ganz außerhalb ist gewollt verborgen.
    const rand = new Map(), randVon = e => {
      if (!rand.has(e)) { let k = e.parentElement, ziel = null;
        for (; k && k !== document.body; k = k.parentElement) { const x = getComputedStyle(k).overflowX;
          if (x === "auto" || x === "scroll") break;
          if (x !== "visible" || k.matches(RAHMEN)) { ziel = k; break; } }
        rand.set(e, ziel); }
      return rand.get(e); };
    for (const t of texte) {
      const k = !t.e.closest("svg") && randVon(t.e); if (!k) continue;
      const l = k.getBoundingClientRect().left + k.clientLeft, re = l + k.clientWidth;
      if (t.r.right <= l || t.r.left >= re) continue;
      const raus = Math.max(l - t.r.left, t.r.right - re);
      if (raus > 1) f.abgeschnitten.push(`Text ragt ${Math.round(raus)} px aus ${kurz(k)}: ${kurz(t.e)} „${t.t}“`);
    }
    for (const t of texte) {                                   // Text klebt am unteren Rand seiner Karte
      const karte = t.e.closest(".card, :popover-open"); if (!karte || t.e.closest(KASTEN)) continue;   // im Erklär-Fenster gilt sein Rand, nicht der der Karte dahinter
      if (karte.scrollHeight > karte.clientHeight + 1) continue;  // rollende Karte: ihr Ausschnitt endet mit Absicht mitten im Inhalt
      const unten = karte.getBoundingClientRect().bottom - t.r.bottom;
      if (unten > -2 && unten < 4) f.stoesst.push(`Text „${t.t}“ am unteren Kartenrand (${Math.round(unten)} px, ${kurz(t.e)})`);
    }
    // Nächste feste Lage (sticky, fixed) über e in der Wurzel: Ein Knopf darin und Inhalt, der darunter durchrollt, haben nur zufällig wenig Abstand
    const festeLage = e => { for (let k = e.parentElement; k && k !== w; k = k.parentElement) if (["sticky", "fixed"].includes(getComputedStyle(k).position)) return k; return null; };
    const kaesten = [];
    for (const e of w.querySelectorAll("button, a, input, select, textarea, [data-klick], summary")) {
      if (!sichtbar(e)) continue;
      const etikett = /^(checkbox|radio)$/.test(e.type) && e.closest("label");                 // Haken und Auswahlpunkte: getippt wird auf das ganze Etikett
      const r = e.getBoundingClientRect(), t = (etikett || e).getBoundingClientRect();
      if ((t.width < 43.5 || t.height < 43.5) && !(e.tagName === "A" && getComputedStyle(e).display === "inline") && e.type !== "hidden") f.tipp.push(`${Math.round(t.width)}×${Math.round(t.height)} ${kurz(e)}${e.type === "checkbox" ? HAKEN : ""} „${name(e).slice(0, 18)}“`);
      if (!name(e) && !(e.labels && e.labels.length) && e.type !== "hidden") f.ohneName.push(kurz(e));
      if (r.right > soll + 1 || r.left < -1) f.abgeschnitten.push(`aus dem Bild: ${kurz(e)}`);
      if (e.matches(KASTEN)) kaesten.push({e, r});
      if (/^(INPUT|TEXTAREA)$/.test(e.tagName) && NAN.test(e.value)) f.nan.push(`Feldwert „NaN“: ${kurz(e)} „${e.value.slice(0, 24)}“`);
    }
    // Bedienelemente ohne Abstand: untereinander (weniger als 4 px) oder am Rand ihrer Karte. So sah der Fehler „Passwortfeld klebt am Aufklapper“ aus.
    for (const a of kaesten) {
      for (const b of kaesten) {
        if (a === b || a.e.contains(b.e) || b.e.contains(a.e) || festeLage(a.e) !== festeLage(b.e)) continue;
        const bx = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), spalt = b.r.top - a.r.bottom;
        if (bx > Math.min(a.r.width, b.r.width) / 2 && spalt > -2 && spalt < 4) f.stoesst.push(`${kurz(a.e)} „${wort(a.e)}“ ↓ ${kurz(b.e)} „${wort(b.e)}“ (${Math.round(spalt)} px)`);
      }
      const karte = a.e.closest(".card, #blatt-inh, :popover-open");   // ein Blatt, das rollt, schneidet sein letztes Element mit Absicht an; im Erklär-Fenster dessen Rand (23.11.2026)
      if (karte && karte.scrollHeight <= karte.clientHeight + 1) { const k = karte.getBoundingClientRect(), unten = k.bottom - a.r.bottom, oben = a.r.top - k.top;
        if (unten > -2 && unten < 4 && a.r.height < k.height - 8) f.stoesst.push(`${kurz(a.e)} „${wort(a.e)}“ am unteren Kartenrand (${Math.round(unten)} px)`);
        if (oben > -2 && oben < 4 && a.r.height < k.height - 8) f.stoesst.push(`${kurz(a.e)} „${wort(a.e)}“ am oberen Kartenrand (${Math.round(oben)} px)`); }
    }
    const festeLeiste = e => { for (let k = e; k && k !== w; k = k.parentElement) if (["sticky", "fixed"].includes(getComputedStyle(k).position)) return k; return null; };
    for (const t of texte) for (const a of kaesten) {           // Text liegt auf einem Bedienelement, zu dem er nicht gehört (Etikett über dem Zähler)
      if (a.e.contains(t.e) || t.e.contains(a.e) || (t.e.htmlFor && t.e.htmlFor === a.e.id) || t.e.closest("label")?.contains(a.e)) continue;
      if (festeLeiste(a.e) !== festeLeiste(t.e)) continue;   // verschiedene feste Ebenen: was darunter durchrollt, deckt die Leiste ab
      const bx = Math.min(a.r.right, t.r.right) - Math.max(a.r.left, t.r.left), by = Math.min(a.r.bottom, t.r.bottom) - Math.max(a.r.top, t.r.top);
      if (bx > 3 && by > 0.4 * t.r.height) f.ueberlappt.push(`Text „${t.t}“ liegt auf ${kurz(a.e)} „${wort(a.e)}“`);
    }
    // Auswahlfeld zu schmal: Chrome kürzt den Text ohne Punkte und ohne scrollWidth; jeder Eintrag muss neben dem Pfeil ganz zu lesen sein
    for (const e of w.querySelectorAll("select")) {
      if (!sichtbar(e)) continue;
      const st = getComputedStyle(e), platz = e.clientWidth - parseFloat(st.paddingLeft) - parseFloat(st.paddingRight) - PFEIL;
      ZAHL.font = `${st.fontStyle} ${st.fontWeight} ${st.fontSize} ${st.fontFamily}`;
      const lang = [...e.options].find(o => ZAHL.measureText(o.text).width > platz + 1);
      if (lang) f.abgeschnitten.push(`Auswahlfeld zu schmal: ${kurz(e)} „${lang.text.slice(0, 40)}“`);
    }
    // Eingabefeld zu schmal (Design-Abschluss 30.11.2026, Datum der Suche bei Schrift 200 %): Chrome schneidet Datum, Zeit und Zahl ohne Punkte ab.
    // Eine unsichtbare Kopie mit field-sizing:content ist so breit, wie Wert bzw. Platzhalter samt Kalender-Symbol brauchen. Freitext zählt nur leer
    // (Platzhalter): ein langer eigener Text rollt im Feld, das ist gewollt.
    for (const e of w.querySelectorAll("input")) {
      if (!sichtbar(e) || !(FELD_GANZ.includes(e.type) || FELD_PLATZHALTER.includes(e.type) && !e.value && e.placeholder)) continue;
      const k = e.cloneNode(); k.removeAttribute("id"); k.style.font = getComputedStyle(e).font;   // Schrift wie das Feld, auch wo sie nur geerbt ist
      for (const [n, v] of KOPIE_MASS) k.style.setProperty(n, v, "important");
      e.after(k); const braucht = k.offsetWidth; k.remove();
      if (braucht > e.offsetWidth + 1) f.abgeschnitten.push(`Eingabefeld zu schmal: ${kurz(e)} braucht ${braucht} px, hat ${e.offsetWidth} px`);
    }
    // Tabelle in einem Vorsatz-Text (Lizenztext): eine Zeile mit Spalten (zwei Lücken aus mehreren Leerzeichen) bricht am Rechner nicht um
    if (!handy && innerWidth >= TABELLE_AB) for (const e of w.querySelectorAll("pre")) {
      const n = e.firstChild; if (!sichtbar(e) || n?.nodeType !== Node.TEXT_NODE) continue;
      let an = 0;
      for (const zeile of n.textContent.split("\n")) {
        if (/\S {2,}\S.* {2,}\S/.test(zeile)) { const b = document.createRange(); b.setStart(n, an); b.setEnd(n, an + zeile.length);
          if (new Set([...b.getClientRects()].filter(q => q.width > 1).map(q => Math.round(q.top))).size > 1) { f.abgeschnitten.push(`Tabellenzeile bricht um: ${kurz(e)} „${zeile.trim().slice(0, 24)}“`); break; } }
        an += zeile.length + 1;
      }
    }
    // Titel bricht mitten im Wort (23.11.2026: „Zeit“ Buchstabe für Buchstabe): Zeichen eines Worts auf mehreren Zeilen. Nach Bindestrich, Halb- und
    // Geviertstrich, Schrägstrich, weichem Trennzeichen und Nullbreiten-Leerzeichen darf die Zeile enden.
    for (const h of w.querySelectorAll("h1, h2")) {
      const lauf = document.createTreeWalker(h, NodeFilter.SHOW_TEXT);
      for (let n = lauf.nextNode(); n; n = lauf.nextNode()) { if (!sichtbar(n.parentElement)) continue;
        for (const m of n.textContent.matchAll(/[^\s\-\u2010\u2013\u2014/\u00ad\u200b]{2,}/g)) { const b = document.createRange(); b.setStart(n, m.index); b.setEnd(n, m.index + m[0].length);
          if (new Set([...b.getClientRects()].filter(q => q.width > 1).map(q => Math.round(q.top))).size > 1) f.umbruch.push(`Titel bricht im Wort: ${kurz(h)} „${m[0].slice(0, 24)}“`); } }
    }
    // Knopf oder Symbol teilweise außerhalb des nächsten Elternteils, das in dieser Richtung abschneidet (overflow hidden oder clip; rollt es, zeigt
    // es den Rest beim Rollen). Ganz außerhalb ist gewollt verborgen (zugeklappt), das zählt nicht (Auftrag des Entwicklers 24.11.2026).
    for (const e of w.querySelectorAll("button, a.btn, [data-klick], summary, input, select, svg, img")) {
      if (!sichtbar(e) || e.parentElement.closest("svg")) continue;
      let k = e.parentElement; while (k && k !== document.body && getComputedStyle(k).overflow === "visible") k = k.parentElement;
      if (!k || k === document.body) continue;
      const st = getComputedStyle(k), r = e.getBoundingClientRect(), a = k.getBoundingClientRect(), schneidet = v => v === "hidden" || v === "clip";
      const l = a.left + k.clientLeft, o = a.top + k.clientTop, re = l + k.clientWidth, u = o + k.clientHeight;
      if (r.right <= l || r.left >= re || r.bottom <= o || r.top >= u) continue;
      const raus = Math.max(schneidet(st.overflowX) ? Math.max(l - r.left, r.right - re) : 0, schneidet(st.overflowY) ? Math.max(o - r.top, r.bottom - u) : 0);
      if (raus > 1) f.abgeschnitten.push(`Knopf oder Symbol angeschnitten: ${kurz(e)} „${wort(e)}“ ragt ${Math.round(raus)} px aus ${kurz(k)}`);
    }
    for (const e of w.querySelectorAll("*")) {
      if (!sichtbar(e)) continue;
      const st = getComputedStyle(e);
      if ([st.borderTopLeftRadius, st.borderTopRightRadius, st.borderBottomLeftRadius, st.borderBottomRightRadius].every(r => r === "50%")) {   // vor dem Überspringen: runde Knöpfe haben ein Symbol als Kind
        const r = e.getBoundingClientRect(); if (Math.abs(r.width - r.height) > RUND_TOLERANZ) f.rund.push(`${Math.round(r.width)}×${Math.round(r.height)} ${kurz(e)}`); }
      if (e.children.length) continue;
      if (e.scrollWidth > e.clientWidth + 1 && st.overflowX !== "visible" && st.overflowX !== "auto" && st.overflowX !== "scroll" && e.textContent.trim()) f.abgeschnitten.push(`${kurz(e)} „${e.textContent.trim().slice(0, 24)}“`);
    }
  }
  // Zähler und Pillen der Leisten: der Zähler ist absolut gesetzt, darum sein eigener Rahmen für ueberlappt (zu()); hier eigens gegen die Beschriftung gemessen
  const textRahmen = (a, ohne) => { const aus = [], lauf = document.createTreeWalker(a, NodeFilter.SHOW_TEXT);
    for (let n = lauf.nextNode(); n; n = lauf.nextNode()) { if (!n.textContent.trim() || ohne?.contains(n) || !sichtbar(n.parentElement)) continue;
      const b = document.createRange(); b.selectNodeContents(n); aus.push(...[...b.getClientRects()].filter(q => q.width > 1 && q.height > 1)); }
    return aus; };
  const abstand = (a, b) => Math.max(a.left - b.right, b.left - a.right, a.top - b.bottom, b.top - a.bottom);   // negativ: die Rahmen überlappen
  for (const z of document.querySelectorAll("#nav a .zahl, #seitennav a .zahl")) { if (!sichtbar(z)) continue;
    const a = z.closest("a"), d = Math.min(...textRahmen(a, z).map(t => abstand(z.getBoundingClientRect(), t)));
    if (d < LUECKE) f.zahl.push(`Zähler ${Math.round(d)} px an der Beschriftung ${kurz(a)} „${wort(a)}“`); }
  if (handy) for (const a of document.querySelectorAll("#nav a")) { if (!sichtbar(a)) continue;
    const p = a.getBoundingClientRect(), d = Math.min(...textRahmen(a, a.querySelector(".zahl")).map(t => Math.min(t.left - p.left, p.right - t.right, t.top - p.top, p.bottom - t.bottom)));
    if (d < LUECKE) f.pille.push(`Text ${Math.round(d)} px am Pillenrand ${kurz(a)} „${wort(a)}“`); }
  // rand3: Umriss, Rand oder Ring (Fokus, Auswahl, Feld) hat gegen seinen Grund mindestens KONTRAST_RAND (design.md 7.2, F-FO1, F-E1)
  const RING = /(rgba?\([^)]*\)|color\([^)]*\))\s+(-?[\d.]+)px\s+(-?[\d.]+)px\s+[\d.]+px\s+(-?[\d.]+)px\s+inset/g;   // eine innere Schattenschicht, wie Chrome sie ausgibt
  const zeichen = (st) => {                                   // [Farbe, Art] des sichtbaren Zeichens: Umriss, Rand oder breites inneres Schattenband; sonst null
    if (st.outlineStyle === "solid" && parseFloat(st.outlineWidth) > 0) return [st.outlineColor, "Umriss"];
    if (st.borderTopStyle === "solid" && parseFloat(st.borderTopWidth) > 0) return [st.borderTopColor, "Rand"];
    const band = [...st.boxShadow.matchAll(RING)].find(m => Math.max(Math.abs(m[2]), Math.abs(m[3]), Math.abs(m[4])) >= 2);   // dünner Glanz (1 px) zählt nicht
    return band ? [band[1], "Ring"] : null;
  };
  const pruefeRand = (e, art, pflicht) => {                   // misst e; Umriss liegt außen (Grund des Elternteils), Rand und Ring auf dem Element selbst
    const z = zeichen(getComputedStyle(e)); if (!z) { if (pflicht) f.rand3.push(`${art}: kein sichtbares Zeichen ${kurz(e)}`); return; }
    const hinten = grund(z[1] === "Umriss" ? (e.parentElement || e) : e), k = kontrast(ueber(farbe(z[0]), hinten), hinten);
    if (k < KONTRAST_RAND - 0.05) f.rand3.push(`${k.toFixed(2)} ${art} ${z[1]} ${kurz(e)}`);
  };
  const akt3 = document.activeElement;                        // Fokus: der Ring einer klickbaren Kachel sitzt an der Kachel, nicht am Link
  if (akt3 && akt3 !== document.body && akt3.matches(":focus-visible")) pruefeRand(akt3.classList.contains("kachel-link") ? akt3.closest(".kachel.klickbar") || akt3 : akt3, "Fokus", true);
  const FELD = "input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=hidden]):not([type=file]):not([type=color]):not(.stepper input), select, .stepper";
  for (const [wahl, art, pflicht] of [[".gew, .seg button.on, .farben button.on, .varianten button.on, .auto-knopf.on", "Auswahl", false], ["#seitennav a.on, #nav a.on", "Pille", false],
      ["#reiter [aria-selected=true]", "Reiter", false], [FELD, "Feld", true], [".akzent-demo .demo-umriss", "Vorschau", true]])
    for (const e of document.querySelectorAll(wahl)) if (sichtbar(e)) pruefeRand(e, art, pflicht);
  const leiste = document.querySelector("#stempel-banner"), inhalt = document.querySelector("#inhalt");   // Leiste der laufenden Stempeluhr: gleiche Kanten wie der Inhalt darunter
  if (leiste && inhalt && sichtbar(leiste) && !blattOffen && !pop) { const l = leiste.getBoundingClientRect(), i = inhalt.getBoundingClientRect(), s = getComputedStyle(inhalt);
    const links = l.left - (i.left + parseFloat(s.paddingLeft)), rechts = (i.right - parseFloat(s.paddingRight)) - l.right;
    if (Math.abs(links) > 2 || Math.abs(rechts) > 2) f.flucht.push(`Leiste der Stempeluhr fluchtet nicht mit dem Inhalt (links ${Math.round(links)} px, rechts ${Math.round(rechts)} px)`); }
  // Sichtbarer Bereich [oben, unten] für e: das Fenster, geschnitten mit jedem rollenden Vorfahren (etwa der Karte der Tag-Spalte am Rechner).
  const rollFenster = e => { let oben = 0, unten = innerHeight;
    for (let v = e.parentElement; v; v = v.parentElement) if (/auto|scroll/.test(getComputedStyle(v).overflowY) && v.scrollHeight > v.clientHeight) { const b = v.getBoundingClientRect(); oben = Math.max(oben, b.top); unten = Math.min(unten, b.bottom); }
    return [oben, unten]; };
  const akt = document.activeElement;                          // Feld mit Fokus (Bildschirmtastatur offen): muss im sichtbaren Bereich liegen
  if (akt && /^(INPUT|SELECT|TEXTAREA)$/.test(akt.tagName)) { const r = akt.getBoundingClientRect(), [oben, unten] = rollFenster(akt); if (r.top < oben || r.bottom > unten + 1) f.fokus.push(`${kurz(akt)} liegt außerhalb des sichtbaren Bereichs (${Math.round(r.top)} bis ${Math.round(r.bottom)}, sichtbar ${Math.round(oben)} bis ${Math.round(unten)} px)`); }
  // Knopfzeile im Fenster: Knöpfe in einer Spalte oder Karte mit fester Lage (sticky, fixed) liegen bei Bildlauf 0 ganz im Fenster. Ein Knopf, den ein
  // Rollbereich darin erst zeigt, zählt an dessen unterem Rand. Das Ganzseitenbild (captureBeyondViewport) zeigt so einen Fehler nicht (21.11.2026:
  // Tag-Spalte am Rechner endete 31 px unter dem Fensterrand, Speichern beim Öffnen unsichtbar).
  if (scrollY < 1) for (const b of document.querySelectorAll("button, a.btn")) {
    if (!sichtbar(b)) continue;
    let unten = Infinity, fest = null;                       // unten: unterer Rand des Ausschnitts aus den Rollbereichen zwischen Knopf und fester Spalte
    for (let k = b.parentElement; k && !fest; k = k.parentElement) {
      const st = getComputedStyle(k);
      if (st.overflowY !== "visible") unten = Math.min(unten, k.getBoundingClientRect().bottom);
      if (st.position === "sticky" || st.position === "fixed") fest = k;
    }
    if (!fest || fest.getBoundingClientRect().top >= innerHeight) continue;
    const r = b.getBoundingClientRect(), ende = r.bottom <= unten ? r.bottom : unten;
    if (ende > innerHeight + 1) f.fenster.push(`${kurz(b)} „${wort(b)}“ endet ${Math.round(ende - innerHeight)} px unter dem Fensterrand (in ${kurz(fest)}, ${getComputedStyle(fest).position})`);
  }
  // Untere Leisten am Handy (Tableiste mit Stempelknopf, Rückgängig-Leiste): ganz unten gerollt steht alles darüber (bfc-20, bfc-22, seit 22.11.2026).
  // Gerechnet für den Bildlauf ganz unten, darum gilt es auch bei Bildlauf 0 und auf kurzen Seiten. Was in einer festen Lage oder einem eigenen Rollbereich liegt, zählt nicht.
  if (handy && !blattOffen && !pop) {
    const leisten = ["#nav", "#nav .fab", "#rueck"].map(s => document.querySelector(s)).filter(e => e && sichtbar(e));
    const oben = Math.min(...leisten.map(e => e.getBoundingClientRect().top)), rest = document.documentElement.scrollHeight - innerHeight - scrollY;
    const eigeneLage = e => { for (let k = e.parentElement; k && k !== document.body; k = k.parentElement) { const st = getComputedStyle(k);
      if (["sticky", "fixed"].includes(st.position) || (st.overflowY !== "visible" && k.scrollHeight > k.clientHeight + 1)) return true; } return false; };
    const fussText = document.querySelector(".fuss"), bereich = document.createRange();
    const teile = [...document.querySelectorAll("#inhalt :is(button, a, summary, input, select, .tag, .kz)")].filter(e => sichtbar(e) && !eigeneLage(e)).map(e => [kurz(e) + " „" + wort(e) + "“", e.getBoundingClientRect()]);
    if (fussText && sichtbar(fussText)) { bereich.selectNodeContents(fussText); teile.push(["Urheberhinweis", bereich.getBoundingClientRect()]); }
    for (const [was, r] of teile) if (leisten.length && r.bottom - rest > oben + 1) f.verdeckt.push(`${was} liegt ganz unten gerollt ${Math.round(r.bottom - rest - oben)} px unter der unteren Leiste`);
  }
  // Stempel-Taste ganz in der Tableiste und senkrecht mittig zu den Reitern (Auftrag 23.11.2026; vorher ragte sie 22 px oben hinaus)
  const tab = document.querySelector("#nav"), fab = document.querySelector("#nav .fab");
  if (handy && tab && fab && sichtbar(tab) && sichtbar(fab)) { const n = tab.getBoundingClientRect(), t = fab.getBoundingClientRect();
    const raus = Math.max(n.top - t.top, t.bottom - n.bottom), mitte = (t.top + t.bottom - n.top - n.bottom) / 2;
    if (raus > 0.5) f.leiste.push(`Stempel-Taste ragt ${Math.round(raus)} px aus der Tableiste`);
    else if (Math.abs(mitte) > MITTE_TOLERANZ) f.leiste.push(`Stempel-Taste ${Math.round(mitte)} px neben der Mitte der Tableiste`); }
  // Kopfleiste am Handy: Zurück-Pfeil und Symbole in derselben Zeile wie das Menü (Gate 26.11.2026: mit der Lupe rutschte es bei 375 px in eine
  // zweite Zeile). Die Jahreswahl und der Titel (D12: mit Zurück-Pfeil oder bei großer Schrift darunter) dürfen mit Absicht in eine eigene Zeile, sie zählen nicht.
  // Am Rechner gilt dasselbe für die Kopf-Symbole rechts im Titel (Sichtung 26.11.2026, damals unter dem Logo: mit der Wolke brach die Lupe bei 1280 px um).
  const inZeile = (bezug, andere) => { const m = bezug.getBoundingClientRect();
    for (const k of andere) { const r = k.getBoundingClientRect();
      if (r.top >= m.bottom || m.top >= r.bottom) f.leiste.push(`Kopfleiste bricht um: ${kurz(k)} nicht in der Zeile von ${kurz(bezug)}`); } };
  const menue = document.querySelector(".kopfleiste #menue"), kopfSymbole = [...document.querySelectorAll(".kopfleiste > button.leiste")].filter(sichtbar);
  if (handy && menue && sichtbar(menue)) inZeile(menue, [...menue.parentElement.children].filter(e => e !== menue && !e.matches(".jahr, .titel-allein") && sichtbar(e)));
  if (!handy && kopfSymbole.length) inZeile(kopfSymbole[0], kopfSymbole.slice(1));
  // Am Rechner beginnt der Inhalt rechts der Seitenleiste (Gate 26.11.2026: Daten/Synchronisieren lag bei 1280 px darunter, Überschrift weg);
  // die Meldung nennt Lage und Bildlauf, damit sich die Ursache zeigt
  const seite = document.querySelector("#seite"), haupt = document.querySelector("#inhalt");
  if (!handy && seite && haupt && sichtbar(seite) && sichtbar(haupt)) { const s = seite.getBoundingClientRect(), h = haupt.getBoundingClientRect();
    if (h.left < s.right - 1) f.verdeckt.push(`Inhalt beginnt ${Math.round(s.right - h.left)} px unter der Seitenleiste (Fenster ${innerWidth} px, Bildlauf ${scrollX}/${scrollY}, Hülle links ${Math.round(document.querySelector("#huelle").getBoundingClientRect().left)})`); }
  // Rückgängig-Leiste über einem offenen Blatt: sie verdeckte den Titel der Rückfrage (start/frage-verwerfen, 22.11.2026)
  const rueck = document.querySelector("#rueck"), blattInh = document.querySelector("#blatt.auf #blatt-inh");
  if (rueck && blattInh && sichtbar(rueck)) { const a = rueck.getBoundingClientRect(), b = blattInh.getBoundingClientRect();
    if (Math.min(a.right, b.right) > Math.max(a.left, b.left) && Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top)) f.verdeckt.push("Rückgängig-Leiste liegt über dem offenen Blatt"); }
  // Im Druck ist der Fuß ausgeblendet (.knoepfe): ohne sichtbar() lag sein leeres Rechteck bei 0 und „verdeckte“ die letzte Zeile.
  // Fester Kopf und Fuß des Blatts dürfen im Ruhezustand nichts verdecken (Sichtung 10.12.2026: Chrome klebt sticky am Innenrand der Bildlaufzone,
  // der Kopf mit top:0 lag um das Polster über der ersten Zeile, etwa „Es wird nichts gebucht.“). Gemessen ohne Bildlauf (Kopf) bzw. ohne Überlauf (Fuß).
  const bKopf = blattInh?.querySelector(":scope>.blatt-kopf"), bFuss = blattInh?.querySelector(":scope>.blatt-fuss");
  const bInhalt = blattInh ? [...blattInh.children].filter(e => e !== bKopf && e !== bFuss && sichtbar(e)) : [];
  if (bKopf && bInhalt.length && blattInh.scrollTop === 0) { const ueber = bKopf.getBoundingClientRect().bottom - bInhalt[0].getBoundingClientRect().top;
    if (ueber > 0.5) f.verdeckt.push(`Blattkopf verdeckt die erste Zeile ${kurz(bInhalt[0])} um ${Math.round(ueber)} px`); }
  if (bFuss && sichtbar(bFuss) && bInhalt.length && blattInh.scrollHeight <= blattInh.clientHeight) { const ueber = bInhalt.at(-1).getBoundingClientRect().bottom - bFuss.getBoundingClientRect().top;
    if (ueber > 0.5) f.verdeckt.push(`Blattfuß verdeckt die letzte Zeile ${kurz(bInhalt.at(-1))} um ${Math.round(ueber)} px`); }
  // Rückfrage nur mit Titel (Sichtung 13.12.2026, „Gerät entfernen“): zwischen Kopf und Fuß stand ein leerer Streifen zwischen zwei Linien
  if (bKopf && bFuss && sichtbar(bFuss) && !bInhalt.length) { const luecke = bFuss.getBoundingClientRect().top - bKopf.getBoundingClientRect().bottom;
    if (luecke > 0.5) f.leiste.push(`Leerer Streifen von ${Math.round(luecke)} px zwischen Blattkopf und Blattfuß`); }
  const kompakt = {}; for (const k in f) if (Array.isArray(f[k]) ? f[k].length : f[k]) kompakt[k] = Array.isArray(f[k]) ? [...new Set(f[k])] : f[k];
  return kompakt;
};
window.designPruefung = async function (seiten) {
  seiten = seiten || ["start", "monat", "woche", "horest", "jahr", "urlaub", "planung", "mehr", "krank", "steuer", "export", "einstellungen", "darstellung", "hilfe"];
  const aus = {};
  for (const s of seiten) {
    location.hash = "#/" + s; await new Promise(r => setTimeout(r, 750));
    const kompakt = designMessen();
    if (Object.keys(kompakt).length) aus[s] = kompakt;
  }
  return {breite: innerWidth, design: document.body.dataset.design, farbe: document.documentElement.dataset.farbe || document.body.dataset.farbe || "", befunde: aus};
};
// Marken gegen Weiß für die Druckansicht (design.md 7.2, Kombinationen druck und druck-auto): Punkte der Arten (i.p) und der Fortschritt im Ring haben
// mindestens KONTRAST_RAND zu Weiß. Rückgabe: Liste der Meldungen (leer: alles gut). Gemessen wird nur, was sichtbar ist.
window.designMarken = function () {
  const {hell} = designRechnung;
  const gegenWeiss = text => { const c = window.designFarbe(text), a = c[3], m = c.slice(0, 3).map(v => v * a + 255 * (1 - a)); return 1.05 / (hell(m) + 0.05); };
  const aus = [];
  for (const e of document.querySelectorAll("i.p, .ring .fort")) {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e); if (!(r.width > 0 && r.height > 0) || s.visibility === "hidden") continue;
    const zeichen = e.closest("svg") ? s.stroke : (s.backgroundColor !== "rgba(0, 0, 0, 0)" ? s.backgroundColor : null);   // Punkte als Ring (F-F3) haben nur einen inneren Schatten
    if (!zeichen) continue;
    const k = gegenWeiss(zeichen); if (k < KONTRAST_RAND - 0.05) aus.push(`${k.toFixed(2)} Marke ${e.tagName.toLowerCase()}.${String(e.getAttribute("class") || "").trim().split(/\s+/).join(".")} auf Weiß`);
  }
  return aus;
};
// ---- Glas-Kontrast (Befundart glas-kontrast, Fund G1 14.12.2026): Texte auf festen (fixed, sticky) Flächen, deren Hintergrund samt der Schichten bis
// zum Text durchscheint (Tableiste, Kopfleiste, Leiste „Regeln speichern“, Rückgängig-Leiste). pruef_design.mjs macht sie unsichtbar
// (designGlasVerbergen), nimmt das Fenster auf und rechnet jede Textfarbe gegen den gezeichneten Hintergrund unter ihr (designGlasAuswerten).
// Eigener Bereich wie designRechnung: keine globalen Namen neben denen der App.
(() => {
  const {KONTRAST_SPIEL, ueber, kontrast, noetigFuer, glasBefunde, kurz} = designRechnung;
  const GLAS_DECKT = 0.999;                                    // Deckung, ab der eine Fläche nichts mehr durchlässt (dann misst designMessen richtig)
  const GLAS_TEXT = 24;                                        // Zeichen des Texts im Befund
  let glasElemente = [], glasAlt = [];                         // Elemente der letzten designGlasZiele und ihre Inline-Farben vor dem Verbergen
  // Feste Fläche über e (e selbst oder ein Vorfahr mit position fixed oder sticky), sonst null.
  const glasFlaeche = e => { for (let k = e; k && k !== document.body; k = k.parentElement) if (/^(fixed|sticky)$/.test(getComputedStyle(k).position)) return k; return null; };
  // Deckung der Hintergründe von der Fläche bis e (0 bis 1): Schichten übereinander, jede lässt 1 − Alpha durch.
  const glasDeckung = (flaeche, e) => { let durch = 1; for (let k = e; k; k = k === flaeche ? null : k.parentElement) durch *= 1 - window.designFarbe(getComputedStyle(k).backgroundColor)[3]; return 1 - durch; };
  // Sichtbarer Kasten eines Texts im Fenster (Vereinigung seiner Zeilen, am Fensterrand abgeschnitten), null ohne sichtbaren Teil.
  function glasKasten(n) {
    const b = document.createRange(); b.selectNodeContents(n);
    const zeilen = [...b.getClientRects()].filter(r => r.width > 1 && r.height > 1); if (!zeilen.length) return null;
    const x = Math.max(0, Math.min(...zeilen.map(r => r.left))), y = Math.max(0, Math.min(...zeilen.map(r => r.top)));
    const w = Math.min(innerWidth, Math.max(...zeilen.map(r => r.right))) - x, h = Math.min(innerHeight, Math.max(...zeilen.map(r => r.bottom))) - y;
    return w > 1 && h > 1 ? {x, y, w, h} : null;
  }
  // Texte auf durchscheinenden festen Flächen im Fenster: [{text, wer, farbe [r, g, b, a], gr (px), noetig, kasten {x, y, w, h} (CSS-px)}].
  // Merkt sich die Elemente für designGlasVerbergen. Nur sichtbare Texte.
  window.designGlasZiele = function () {
    const ziele = [], lauf = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); glasElemente = [];
    for (let n = lauf.nextNode(); n; n = lauf.nextNode()) {
      const e = n.parentElement, flaeche = n.textContent.trim() && e.checkVisibility({visibilityProperty: true, opacityProperty: true}) && glasFlaeche(e);
      if (!flaeche || glasDeckung(flaeche, e) >= GLAS_DECKT) continue;
      const kasten = glasKasten(n); if (!kasten) continue;
      const st = getComputedStyle(e), gr = parseFloat(st.fontSize);
      ziele.push({text: n.textContent.trim().slice(0, GLAS_TEXT), wer: kurz(e), farbe: window.designFarbe(st.color), gr, noetig: noetigFuer(gr, +st.fontWeight >= 700), kasten});
      glasElemente.push(e);
    }
    return ziele;
  };
  // Macht die Texte der letzten designGlasZiele unsichtbar (an) bzw. stellt sie wieder her; ohne Übergang, damit das Bild sofort gilt.
  // Über element.style: Die Content-Security-Policy der App sperrt <style>.
  window.designGlasVerbergen = function (an) {
    if (an) { glasAlt = glasElemente.map(e => [e, e.style.color, e.style.transitionProperty]);
      for (const e of glasElemente) { e.style.transitionProperty = "none"; e.style.color = "transparent"; } return; }
    for (const [e, farbe, uebergang] of glasAlt) { e.style.color = farbe; e.style.transitionProperty = uebergang; }
    glasAlt = [];
  };
  // Rechnet ziele (designGlasZiele) gegen das PNG-Bild png (Base64, ganzes Fenster, Texte verborgen): je Text unter WCAG AA ein Befund-Text.
  window.designGlasAuswerten = async function (png, ziele) {
    const bild = await createImageBitmap(new Blob([Uint8Array.from(atob(png), c => c.charCodeAt(0))], {type: "image/png"}));
    const c = new OffscreenCanvas(bild.width, bild.height).getContext("2d"); c.drawImage(bild, 0, 0);
    return glasBefunde(c.getImageData(0, 0, bild.width, bild.height).data, bild.width, bild.height, bild.width / innerWidth, ziele);
  };
})();
// ---- Ende Glas-Kontrast
