"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Baustein Gleitzeit-Verlauf: Karte für die Seiten Tag, Woche, Monat (Zeitraum, GET /api/gleitzeit/verlauf?von=&bis=) und Jahr (Jahresrückblick,
// GET /api/gleitzeit/verlauf/<J>), dazu das Bild der Kachel „Gleitzeit“ des Live-Stands (Wunsch 25.11.2026).
// Maße des Gleitzeit-Verlaufs (viewBox): kleinste Breite, höchster Maßstab (px je Einheit), Höhe, Rand oben/unten für Grenztexte und die zwei Zeilen der KW-Achse, Rand links für die Stunden;
// Abstand der KW-Achse zur Zeichenfläche: unten liegt oft die Grenzlinie, die Texte klebten sonst daran (Debugging 29.11.2026).
const GZ_BREITE = 360, GZ_SKALA = 4 / 3, GZ_HOEHE = 152, GZ_OBEN = 16, GZ_UNTEN = 37, GZ_KW_ABSTAND = 5, GZ_LINKS = 40, GZ_STRICH = "6 4", GZ_PUNKT_R = 3;
const GZ_GRENZE_LUECKE = 4;                        // px zwischen Grenzlinie und ihrem Text
const GZ_PFEIL_OBEN = "↑", GZ_PFEIL_UNTEN = "↓";   // Grenze außerhalb der Achse (gzAchse)
// Anteil der Schrift über bzw. unter der Grundlinie: so weit reicht der Kasten eines Texts, wie ihn der Browser misst (Segoe UI 1,08 und 0,25;
// mit 0,8 stieß „Grenze −40:00“ bei 24 px an „KW 47“, Fund G1)
const GZ_OBERLAENGE = 1.1, GZ_UNTERLAENGE = 0.3;
// Stundenachse (Wunsch 23.11.2026): höchstens so viele Abschnitte, Schritte 1, 2, 5 mal 10er-Potenz; KW-Achse: Marke alle 5 KW, am Handy nur jede zweite (alle 10 KW).
const GZ_ABSCHNITTE = 5, GZ_SCHRITTE = [1, 2, 5], GZ_KW_SCHRITT = 5, GZ_KW_GROB = 10, GZ_KW_RAND = 8, GZ_KW_ZEILE = 13, MIN_JE_STUNDE = 60;
// Zeiträume der Seiten (Wunsch 25.11.2026): Tag die letzten 10 Tage, Woche die letzten 3 Wochen, Monat die letzten 3 Monate, je bis zum gezeigten Zeitraum.
const GZ_TAGE_ZURUECK = 9, GZ_WOCHEN_ZURUECK = 2, GZ_MONATE_ZURUECK = 2, GZ_TAG_MS = 86400000;
const GZ_ZEITRAUM_TEXT = {tag: "Letzte 10 Tage", woche: "Letzte 3 Wochen", monat: "Letzte 3 Monate"};
// Leerzustand, wenn der Zeitraum ganz nach heute liegt (gzZeitraum: bis vor von): ohne Zeitraumzeile, sonst stünde dort ein Ende vor dem Beginn.
const GZ_ZUKUNFT_TEXT = "Dieser Zeitraum liegt noch in der Zukunft.";
// Achsentexte: Schriftgröße ohne Messung (wie das CSS am Handy), geschätzte Breite je Zeichen (em; Stunden bestehen aus Ziffern, Datum und KW haben
// breite Buchstaben), Lücke zwischen zwei Datumstexten und zwischen Stundentext und Zeichenfläche (Einheiten der viewBox).
const GZ_SCHRIFT = 12, GZ_ZIFFER_EM = 0.5, GZ_ZEICHEN_EM = 0.6, GZ_LUECKE = 4, GZ_MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
// Kachel „Gleitzeit“ (etwa 165 px am Handy): eine Einheit je Pixel, damit die Schrift lesbar bleibt; kleinste Breite der viewBox.
const GZ_KACHEL_SKALA = 1, GZ_KACHEL_BREITE = 150;
// Skala der Kachel (Auftrag 12.12.2026, N10): Stunden links nur an der obersten Stufe, der Nulllinie und der untersten Stufe, Zeitraum unten (KW);
// ohne den Rand für eine zweite Zeile der KW-Achse (nur das Jahr braucht sie), sonst bliebe unter den KW-Texten ein leerer Streifen.
const GZ_KACHEL_HOEHE = GZ_HOEHE - GZ_KW_ZEILE;
// Bild der Kachel mit breite Einheiten: der Verlauf mit laufender Uhr (gzMitLaufend), Skala ausgedünnt (kachel), unten auf GZ_KACHEL_HOEHE gekürzt.
function gzKachelSvg(roh, breite, schrift = GZ_SCHRIFT, pfeilSchrift = schrift) {
  return gzBildSvg(gzMitLaufend(roh), breite, schrift, pfeilSchrift, true)
    .replace(`viewBox="0 0 ${breite} ${GZ_HOEHE}" width="${breite}" height="${GZ_HOEHE}"`, `viewBox="0 0 ${breite} ${GZ_KACHEL_HOEHE}" width="${breite}" height="${GZ_KACHEL_HOEHE}"`);
}
// Stufen mit Text in der Kachel: erst 0, dann oberste und unterste Stufe, jede nur mit einer Zeile Abstand zu den schon gewählten (große Schrift);
// y(m): Höhe einer Stufe im Bild.
function gzKachelStufen(werte, y, schrift) {
  const gewaehlt = [];
  for (const h of [0, werte.at(-1), werte[0]]) {
    if (!gewaehlt.includes(h) && gewaehlt.every(g => Math.abs(y(h * MIN_JE_STUNDE) - y(g * MIN_JE_STUNDE)) >= schrift + GZ_LUECKE)) gewaehlt.push(h);
  }
  return werte.filter(h => gewaehlt.includes(h));
}
// Saldo mit Vorzeichen wie woche.fmt_saldo im Server: auch 0 mit „+“ (zeitText setzt „+“ nur über 0).
const gzSaldo = m => (m < 0 ? "" : "+") + zeitText(m);
// Datum JJJJ-MM-TT als „TT.MM.“ (maskiert).
const gzTag = d => esc(`${String(d).slice(8, 10)}.${String(d).slice(5, 7)}.`);
// Datum JJJJ-MM-TT als „TT.MM.JJJJ“ (in der Tabelle immer mit Jahr, auch über den Jahreswechsel).
const gzDatum = d => `${d.slice(8, 10)}.${d.slice(5, 7)}.${d.slice(0, 4)}`;
// Erste Spalte der Tabelle: ISO-KW und Zeitraum Montag bis Sonntag der Woche des Punkts, z. B. „KW 1 · 29.12.2025–04.01.2026“ („von“ darf im Vorjahr liegen,
// die laufende Woche endet am Sonntag). Rechnet mit kwJahr und zeitZeitraum der Seite Woche; Trennzeichen sind aria-hidden, vorgelesen wird „KW 1, … bis …“.
function gzWoche(d) {
  const [von, bis] = zeitZeitraum("woche", d), sr = t => `<span class="sr">${t}</span>`, still = t => `<span aria-hidden="true">${t}</span>`;
  return esc(`KW ${kwJahr(isoZuDatum(d))[1]}`) + still(" · ") + sr(", ") + `<span class="gz-zeit">${esc(gzDatum(von))}${still("–")}${sr(" bis ")}${esc(gzDatum(bis))}</span>`;
}
// Achse nach den Daten (Plan 09.12.2026, D4): Eine Grenze steht als Linie im Bild, wenn die Werte mit ihr noch mindestens GZ_DATEN_ANTEIL der Höhe füllen;
// sonst wäre die Linie des Kontos flach, und die Grenze steht als Pfeil mit Text am Rand. Kleinste Spanne der Daten: eine Stunde (alles 0 teilt nicht durch 0).
const GZ_DATEN_ANTEIL = 1 / 3, GZ_SPANNE_MIN = MIN_JE_STUNDE;
// Bereich der Stundenachse für werte (Minuten) und die Grenzen plus (> 0) und minus (< 0; 0 = keine Grenze): {unten, oben, plusDrin, minusDrin}, 0 immer im Bereich.
function gzAchse(werte, plus, minus) {
  let unten = Math.min(...werte, 0), oben = Math.max(...werte, 0);
  const daten = Math.max(oben - unten, GZ_SPANNE_MIN), drin = g => !!g && (Math.max(oben, g) - Math.min(unten, g)) * GZ_DATEN_ANTEIL <= daten;
  const plusDrin = drin(plus), minusDrin = drin(minus);
  if (plusDrin) oben = Math.max(oben, plus);
  if (minusDrin) unten = Math.min(unten, minus);
  return {unten, oben, plusDrin, minusDrin};
}
// Stufen der Stundenachse für den Bereich unten bis oben (Minuten): kleinster Schritt (Stunden) aus 1, 2, 5, 10, 20, 50 …, mit dem der Bereich
// in höchstens abschnitte Abschnitte passt; Rückgabe {schritt, werte (Stunden), unten, oben (Minuten, auf ganze Schritte erweitert)}.
// Ohne Bereich (alles 0) eine Stufe über 0, damit das Bild nicht durch 0 teilt.
function gzStufen(untenMin, obenMin, abschnitte = GZ_ABSCHNITTE) {
  const spanne = (obenMin - untenMin) / MIN_JE_STUNDE;
  const kandidaten = [0, 1, 2, 3, 4, 5].flatMap(e => GZ_SCHRITTE.map(f => f * 10 ** e));
  const schritt = kandidaten.find(k => spanne / k <= abschnitte) ?? kandidaten.at(-1);
  const von = Math.floor(untenMin / MIN_JE_STUNDE / schritt), bis = Math.max(Math.ceil(obenMin / MIN_JE_STUNDE / schritt), von + 1);
  const werte = Array.from({length: bis - von + 1}, (_, i) => (von + i) * schritt);
  return {schritt, werte, unten: werte[0] * MIN_JE_STUNDE, oben: werte.at(-1) * MIN_JE_STUNDE};
}
// Marken der KW-Achse eines Jahres: Montag jeder GZ_KW_SCHRITT-ten ISO-KW (1, 6, 11 …) des KW-Jahres als {kw, datum, grob}; die KW 1, die im Vorjahr
// beginnt, steht am 01.01.; Wochen am Jahresanfang, die zum Vorjahr gehören (z. B. KW 53), und die KW 1 des Folgejahrs am Jahresende bekommen keine Marke.
function gzKwMarken(jahr) {
  const neujahr = new Date(jahr, 0, 1, 12), d = new Date(neujahr), marken = [];
  d.setDate(d.getDate() - (d.getDay() + 6) % 7);
  for (; d.getFullYear() <= jahr; d.setDate(d.getDate() + 7)) {
    const [kj, kw] = kwJahr(d);
    if (kj === jahr && (kw - 1) % GZ_KW_SCHRITT === 0) marken.push({kw, text: `KW ${kw}`, erste: kw === 1, datum: datumZuIso(d < neujahr ? neujahr : d), grob: (kw - 1) % GZ_KW_GROB === 0});
  }
  return marken;
}
// Grobe Marken des Jahres, deren Text mit Lücke hinter dem zuletzt gezeigten beginnt (feine tragen seit D20 keinen Text); bereich(m): [links, rechts]
// des Texts. Die übrigen behalten nur ihre Linie: bei schmaler Karte und großer Schrift stieß sonst „KW 11“ an „KW 1“ und „KW 51“ (am Rand nach
// innen ausgerichtet) an „KW 41“ (Debugging 30.11.2026). „KW 1“ (erste) bleibt immer und sperrt nichts: Am Handy rückt es bei großer Schrift per CSS
// in die zweite Zeile; ob es dort oder am Rechner stößt, prüft gzTexteEntzerren mit echter Lage.
function gzFreieTexte(marken, bereich) {
  let ende = -Infinity;
  return new Set(marken.filter(m => {
    if (m.erste) return true;
    if (!m.grob) return false;
    const [l, r] = bereich(m);
    if (l < ende + GZ_LUECKE) return false;
    ende = r;
    return true;
  }));
}
// Zeitraum [von, bis] (JJJJ-MM-TT) der Karte einer Seite für den gezeigten Tag d: tag die letzten 10 Tage bis d, woche Montag vor 2 Wochen bis Sonntag der Woche
// von d, monat der 1. vor 2 Monaten bis Ende des Monats von d; bis höchstens heute (liegt der Zeitraum ganz nach heute, ist bis kleiner als von).
function gzZeitraum(art, d, heute) {
  const t = isoZuDatum(d);
  let von = new Date(t), bis = new Date(t);
  if (art === "tag") von.setDate(von.getDate() - GZ_TAGE_ZURUECK);
  else if (art === "woche") { von.setDate(von.getDate() - (von.getDay() + 6) % 7 - 7 * GZ_WOCHEN_ZURUECK); bis = new Date(von); bis.setDate(bis.getDate() + 7 * (GZ_WOCHEN_ZURUECK + 1) - 1); }
  else { von = new Date(t.getFullYear(), t.getMonth() - GZ_MONATE_ZURUECK, 1, 12); bis = new Date(t.getFullYear(), t.getMonth() + 1, 0, 12); }
  const b = datumZuIso(bis);
  return [datumZuIso(von), b < heute ? b : heute];
}
// Marken der Achse eines Zeitraums: tag jeder Tag („TT.MM.“), woche jeder Montag („KW n“), monat jeder Monatserste („Sep“); alle grob (auch am Handy).
function gzZeitraumMarken(art, von, bis) {
  const d = isoZuDatum(von), ende = isoZuDatum(bis), marken = [];
  for (; d <= ende; d.setDate(d.getDate() + 1)) {
    const iso = datumZuIso(d), text = art === "tag" ? gzTag(iso) : art === "woche" && d.getDay() === 1 ? `KW ${kwJahr(d)[1]}` : art === "monat" && d.getDate() === 1 ? GZ_MONATE[d.getMonth()] : "";
    if (text) marken.push({text, datum: iso, grob: true});
  }
  return marken;
}
// Art der Antwort: „jahr“ ohne Angabe (GET /gleitzeit/verlauf/<J>), sonst tag, woche oder monat.
const gzArt = v => Object.hasOwn(GZ_ZEITRAUM_TEXT, v?.art) ? v.art : "jahr";
// Erster und letzter Tag der Achse: von/bis der Antwort, beim Jahr ohne Angabe 01.01. bis 31.12.
const gzGrenzen = v => [String(v.von || `${Number(v.jahr)}-01-01`), String(v.bis || `${Number(v.jahr)}-12-31`)];
// Stunden als Achsentext mit echtem Minus, z. B. „−20 h“.
const gzStunden = h => `${h < 0 ? "−" : ""}${Math.abs(h)} h`;
// Geschätzte Breite eines Achsentexts bei der Schrift schrift (Einheiten der viewBox); em: Breite je Zeichen.
const gzTextBreite = (text, schrift, em = GZ_ZEICHEN_EM) => text.length * em * schrift;
// Liegt die Linie (Punkte [x, y], nach x geordnet) zwischen x von l bis r irgendwo im Band [oben, unten]? Stückweise gerade: Es genügen die
// Höhen an l, r und an den Ecken dazwischen, dazu ein Abschnitt, der das Band ganz durchquert (Ecke darüber, nächste darunter).
function gzLinieImBand(linie, l, r, [oben, unten]) {
  const hoehe = x => { const i = linie.findIndex(p => p[0] >= x); if (i < 0) return null; if (i === 0) return x === linie[0][0] ? linie[0][1] : null;
    const [a, b] = [linie[i - 1], linie[i]]; return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]); };
  const hoehen = [hoehe(l), ...linie.filter(p => p[0] > l && p[0] < r).map(p => p[1]), hoehe(r)].filter(h => h !== null);
  return hoehen.some(h => h > oben && h < unten) || hoehen.some((h, i) => i && (h - oben) * (hoehen[i - 1] - oben) < 0);
}
// Ausrichtung eines Achsentexts bei x: am linken und rechten Rand nach innen, sonst mittig (ragt ein mittiger Text hinaus, rückt gzBildSvg ihn ins Bild).
const gzAnker = (x, links, breite) => x < links + GZ_KW_RAND ? "start" : x > breite - GZ_KW_RAND ? "end" : "middle";
// Punkte der Antwort als {datum, m} (nur Text und Zahl gehen weiter).
const gzPunkte = v => v.punkte.map(p => ({datum: String(p.datum), m: Number(p.saldo_min) || 0}));
// Bild des Gleitzeit-Verlaufs (SVG, aria-hidden) aus der Antwort mit mindestens einem Punkt: Linie des Kontos über das Jahr bzw. den Zeitraum (von/bis),
// Nulllinie, Stundenachse und Achse der Zeit (Jahr: KW-Marken; Zeitraum: gzZeitraumMarken, nur Texte, die nicht an den vorigen stoßen)
// mit Hilfslinien, beide Grenzen gestrichelt mit Text (Grenze 0 = kein Hinweis: keine Linie). breite: Breite der viewBox (gzBildBreite); breiter als GZ_BREITE
// heißt eingepasst (Klasse GZ_EINGEPASST, ohne die 480-px-Grenze des Grundbilds). schrift: echte Schriftgröße der Achse (gzEinpassen misst sie);
// pfeilSchrift: die des Pfeiltexts (am Rechner größer als die Achse), damit er dem Punkt „heute“ mit seiner echten Breite und Höhe ausweicht;
// der Rand links fasst die Stundentexte, damit sie bei großer Schrift nicht aus Karte oder Kachel ragen. kachel: Stunden nur an gzKachelStufen.
// Im Bild stehen nur Zahlen (Number) und Texte aus zeitText; Daten aus der Antwort gehen sonst nur maskiert hinein.
function gzBildSvg(v, breite, schrift = GZ_SCHRIFT, pfeilSchrift = schrift, kachel = false) {
  const art = gzArt(v), [von, bis] = gzGrenzen(v), punkte = gzPunkte(v), letzt = punkte.at(-1);
  const plus = Number(v.plus_min) || 0, minus = -(Number(v.minus_min) || 0), werte = punkte.map(p => p.m);
  const achse = gzAchse(werte, plus, minus), stufen = gzStufen(achse.unten, achse.oben), {oben, unten} = stufen, spanne = oben - unten;
  const links = Math.max(GZ_LINKS, Math.ceil(Math.max(...stufen.werte.map(h => gzTextBreite(gzStunden(h), schrift, GZ_ZIFFER_EM))) + GZ_LUECKE));
  const anfang = Date.parse(von), dauer = Date.parse(bis) + GZ_TAG_MS - anfang, flaeche = breite - links;
  const xZahl = d => links + ((Date.parse(d) - anfang) / dauer * flaeche || 0), x = d => xZahl(d).toFixed(1);
  const y = m => (GZ_OBEN + (oben - m) / spanne * (GZ_HOEHE - GZ_OBEN - GZ_UNTEN)).toFixed(1);
  const linie = (m, klasse, strich = "") => `<line class="${klasse}" x1="${links}" x2="${breite}" y1="${y(m)}" y2="${y(m)}"${strich ? ` stroke-dasharray="${strich}"` : ""}/>`;
  // Stundenachse: dezente Linie je Stufe (0 ist die Nulllinie), Text rechtsbündig im Rand links
  const stunden = (kachel ? gzKachelStufen(stufen.werte, y, schrift) : stufen.werte).map(h => (h ? linie(h * MIN_JE_STUNDE, "raster") : "") +
    `<text class="stunde" x="${links - GZ_LUECKE}" y="${y(h * MIN_JE_STUNDE)}" text-anchor="end" dominant-baseline="middle">${gzStunden(h)}</text>`).join("");
  // KW-Achse: senkrechte Linie je Marke, Text nur an den groben (alle 10 KW) in einer Zeile (D20: zwei versetzte Zeilen wirkten wie ein Fehler);
  // am Handy fehlen die feinen Linien (CSS). Am linken und rechten Rand nach innen ausgerichtet.
  // Lage des Texts einer Marke: Anker nach gzAnker; ein mittiger Text, der über den Rand des Bilds ragte (große Schrift), rückt nur um den Überstand
  // nach innen (bleibt nah an seiner Linie und stößt seltener an den Nachbarn als ein ganz nach innen ausgerichteter)
  const lage = m => { const xm = xZahl(m.datum), w = gzTextBreite(m.text, schrift), anker = gzAnker(xm, links, breite);
    const x = anker === "middle" ? Math.min(Math.max(xm, Math.ceil(w * 5) / 10), Math.floor((breite - w / 2) * 10) / 10) : xm;   // auf 0,1 nach innen: toFixed(1) rundet sonst hinaus
    const l = anker === "start" ? x : anker === "end" ? x - w : x - w / 2;
    return {xm, x, anker, l, r: l + w}; };
  const zeile = GZ_HOEHE - GZ_UNTEN + GZ_KW_ABSTAND + GZ_KW_ZEILE;   // Grundlinie der KW-Texte
  // tiefste Grundlinie eines Texts der Größe s, dessen Kasten mit Lücke über den KW-Texten endet
  const ueberKw = s => zeile - schrift * GZ_OBERLAENGE - GZ_LUECKE - s * GZ_UNTERLAENGE;
  const kwText = (m, mitText) => { const {xm, x, anker} = lage(m);
    return `<g class="kw${m.grob ? " grob" : ""}${m.erste ? " erste" : ""}"><line x1="${xm.toFixed(1)}" x2="${xm.toFixed(1)}" y1="${GZ_OBEN}" y2="${GZ_HOEHE - GZ_UNTEN}"/>${mitText ? `<text x="${x.toFixed(1)}" y="${zeile}" text-anchor="${anker}">${esc(m.text)}</text>` : ""}</g>`; };
  // Zeitraum: jede n-te Marke mit dem kleinsten n, bei dem jeder Text mit Lücke hinter dem vorigen beginnt; gerechnet mit der Lage nach dem Anker
  // (der erste Text reicht nach rechts). Gleicher Schritt, damit die Achse gleichmäßig bleibt.
  const bereich = m => { const {l, r} = lage(m); return [l, r]; };
  const passt = ms => ms.map(bereich).every(([l], i, b) => !i || l > b[i - 1][1] + GZ_LUECKE);
  const alle = art === "jahr" ? gzKwMarken(Number(v.jahr)) : gzZeitraumMarken(art, von, bis);
  let marken = alle;
  if (art !== "jahr") for (let n = 2; marken.length > 1 && !passt(marken); n++) marken = alle.filter((_, i) => i % n === 0);
  const texte = art === "jahr" ? gzFreieTexte(marken, bereich) : new Set(marken);
  const kw = marken.map(m => kwText(m, texte.has(m))).join("");
  // Text über der Linie, höchstens so tief, dass er mit Lücke über den KW-Texten endet (ueberKw; bei großer Schrift stieß er daran, Fund G1); liegen beide Grenzen dichter als eine Textzeile (sehr großes Konto, z. B. −1000 Stunden), steht der untere unter seiner Linie
  const dicht = achse.plusDrin && achse.minusDrin && y(minus) - y(plus) < schrift + GZ_GRENZE_LUECKE;
  const grenze = (m, text, darunter = false) => !m ? "" : `${linie(m, "grenze", GZ_STRICH)}<text class="grenze-text" x="${breite}" y="${(darunter ? +y(m) + schrift : Math.min(y(m) - GZ_GRENZE_LUECKE, ueberKw(schrift))).toFixed(1)}" text-anchor="end">${esc(text)}</text>`;
  // Grenze außerhalb der Achse: Pfeil mit Text oben im Rand über der Fläche (GZ_OBEN), unten in der Fläche über der Zeitachse (darunter stieß er bei
  // großer Schrift an die KW-Texte). Weil die Achse den Daten folgt, liegt dort oft der Punkt „heute“ und die Linie davor: Der Text rückt von rechts
  // nach links, bis Punkt und Linie mit Lücke frei bleiben (Sichtung 10.12.2026: die steigende Linie stieß links vom Punkt an „↑ Grenze +40:00“);
  // passt er nirgends, steht er rechts, und nur wenn der Punkt dort im Weg ist, links vor ihm.
  const kurve = punkte.map(p => [xZahl(p.datum), +y(p.m)]), px = xZahl(letzt.datum), py = +y(letzt.m);
  const pfeil = (m, text, oberhalb) => { if (!m) return "";
    const inhalt = `${oberhalb ? GZ_PFEIL_OBEN : GZ_PFEIL_UNTEN} ${text}`, ty = oberhalb ? GZ_OBEN - GZ_GRENZE_LUECKE : Math.min(GZ_HOEHE - GZ_UNTEN - GZ_GRENZE_LUECKE, ueberKw(pfeilSchrift));
    const w = gzTextBreite(inhalt, pfeilSchrift), band = [ty - pfeilSchrift * GZ_OBERLAENGE - GZ_LUECKE, ty + pfeilSchrift * GZ_UNTERLAENGE + GZ_LUECKE];
    const punktImWeg = r => py + GZ_PUNKT_R > band[0] && py - GZ_PUNKT_R < band[1] && px + GZ_PUNKT_R + GZ_LUECKE > r - w && px - GZ_PUNKT_R - GZ_LUECKE < r;
    const frei = r => !punktImWeg(r) && !gzLinieImBand(kurve, r - w, r, band);
    let tx = breite;
    while (tx > links + w && !frei(tx)) tx--;
    if (!frei(tx)) tx = punktImWeg(breite) ? Math.max(links + w, px - GZ_PUNKT_R - GZ_LUECKE) : breite;   // Linie überall im Weg (Konto an der Nulllinie): wie vorher
    return `<text class="grenze-pfeil" x="${tx.toFixed(1)}" y="${ty}" text-anchor="end">${esc(inhalt)}</text>`; };
  const plusText = "Grenze " + gzSaldo(plus), minusText = "Grenze " + zeitText(minus);
  const grenzen = (achse.plusDrin ? grenze(plus, plusText) : pfeil(plus, plusText, true)) + (achse.minusDrin ? grenze(minus, minusText, dicht) : pfeil(minus, minusText, false));
  const linienPunkte = punkte.map(p => `${x(p.datum)},${y(p.m)}`).join(" ");
  return `<svg class="gz-verlauf${breite !== GZ_BREITE ? " " + GZ_EINGEPASST : ""}" viewBox="0 0 ${breite} ${GZ_HOEHE}" width="${breite}" height="${GZ_HOEHE}" data-links="${links}" data-gz="${esc(gzSchluessel(v))}" data-schrift="${Number(schrift)}" data-pfeil-schrift="${Number(pfeilSchrift)}" aria-hidden="true" focusable="false">${kw}${stunden}<polygon class="flaeche" points="${linienPunkte} ${x(letzt.datum)},${y(0)} ${x(punkte[0].datum)},${y(0)}"/>${linie(0, "null")}${grenzen}
    <polyline class="linie" points="${linienPunkte}"/><circle class="heute" cx="${x(letzt.datum)}" cy="${y(letzt.m)}" r="${GZ_PUNKT_R}"/></svg>`;
}
// Schlüssel eines Verlaufs (Art und Zeitraum): gzVerlaufEinpassen passt nur das Bild an, das zur zuletzt geholten Antwort gehört.
const gzSchluessel = v => `${gzArt(v)}/${gzGrenzen(v).join("/")}`;
// Satz für den Screenreader statt des Bilds: Stand, höchster und niedrigster Stand mit dem Tag, an dem er erreicht wurde (Jahr: „Gleitzeit-Konto 2026“,
// Zeitraum: „vom … bis …“). Das Jahr hat nur einen Punkt je Sonntag, darum nimmt es hoch und tief des Dienstes (über alle Tage); sonst die Punkte.
function gzSatz(v) {
  const punkte = gzPunkte(v), letzt = punkte.at(-1), [von, bis] = gzGrenzen(v);
  const [hoch, tief] = v.hoch && v.tief ? gzPunkte({punkte: [v.hoch, v.tief]})
    : [punkte.reduce((a, p) => p.m > a.m ? p : a), punkte.reduce((a, p) => p.m < a.m ? p : a)];
  const name = gzArt(v) === "jahr" ? `Gleitzeit-Konto ${Number(v.jahr)}` : `Gleitzeit-Konto vom ${esc(gzDatum(von))} bis ${esc(gzDatum(bis))}`;
  return `${name}: Stand ${gzSaldo(letzt.m)}, höchster Stand ${gzSaldo(hoch.m)} am ${esc(gzDatum(hoch.datum))}, niedrigster Stand ${gzSaldo(tief.m)} am ${esc(gzDatum(tief.datum))}.${gzGrenzenWeit(v, punkte)}`;
}
// Satzteil für den Screenreader zu Grenzen, die das Bild nur als Pfeil am Rand zeigt (gzAchse), z. B. „ Grenze +40:00 weit entfernt.“; sonst "".
function gzGrenzenWeit(v, punkte) {
  const plus = Number(v.plus_min) || 0, minus = -(Number(v.minus_min) || 0), achse = gzAchse(punkte.map(p => p.m), plus, minus);
  const weit = [plus && !achse.plusDrin ? "Grenze " + gzSaldo(plus) : "", minus && !achse.minusDrin ? "Grenze " + zeitText(minus) : ""].filter(Boolean);
  return weit.length ? ` ${weit.join(" und ")} weit entfernt.` : "";
}
// Karte „Gleitzeit-Verlauf“ (funktionen.md 11, U11): Jahr aus GET /gleitzeit/verlauf/<J> mit Jahr im Titel, Zeitraum (v.art tag/woche/monat) mit Zeile
// „Letzte 10 Tage: … bis …“. Bild (gzBildSvg), darunter die Kappungen („gekappt am …“). Der Screenreader hört statt des Bilds gzSatz; darunter die Werte
// als Tabelle (Jahr je Woche, Zeitraum je Tag). Ohne Punkte: Leerzustand; Zeitraum ganz nach heute: GZ_ZUKUNFT_TEXT ohne Zeitraumzeile. breite: Breite der viewBox; die Seite passt sie nach dem Einfügen an (gzVerlaufEinpassen).
function gleitzeitVerlaufHtml(v, breite = GZ_BREITE) {
  const art = gzArt(v), jahr = Number(v.jahr), [von, bis] = gzGrenzen(v), zukunft = bis < von;
  const zeitraum = art === "jahr" || zukunft ? "" : `<p class="hinweis">${GZ_ZEITRAUM_TEXT[art]}: ${esc(gzDatum(von))} bis ${esc(gzDatum(bis))}</p>`;
  const kopf = `<h2 id="gz-verlauf-titel">Gleitzeit-Verlauf${art === "jahr" ? ` ${jahr}` : ""}</h2>${zeitraum}`;
  if (zukunft) return `<div class="card"${md("gleitzeit")}>${kopf}${leerHtml(GZ_ZUKUNFT_TEXT, "p")}</div>`;
  if (!v.punkte?.length) return `<div class="card"${md("gleitzeit")}>${kopf}${leerHtml(art === "jahr" ? `Noch keine Werte in ${jahr}.` : "Noch keine Werte in diesem Zeitraum.", "p")}</div>`;
  const zeilen = gzPunkte(v).map(p => `<tr><td>${art === "jahr" ? gzWoche(p.datum) : esc(gzDatum(p.datum))}</td><td>${gzSaldo(p.m)}</td></tr>`).join("");
  const kappung = (v.kappungen || []).map(k => `<p class="hinweis kappung">${esc(k.text)}</p>`).join("");   // Sprung im Bild: Stand vor und nach der Kappung am selben Tag
  return `<div class="card"${md("gleitzeit")}>${kopf}${gzBildSvg(v, breite)}<p class="sr">${gzSatz(v)}</p>${kappung}
    <details class="auf keindruck"><summary>Werte als Tabelle</summary><table class="tbl gz-tabelle"><thead><tr><th scope="col">${art === "jahr" ? "Woche" : "Tag"}</th><th scope="col">Stand</th></tr></thead><tbody>${zeilen}</tbody></table></details></div>`;
}
// Verlauf v mit laufender Uhr (Auftrag 12.12.2026, N1): der letzte Punkt, wenn er heute ist, um laufendesKonto() angehoben (wie das Konto der Kachel);
// sonst v. So steht im Bild, was der Dienst nach „Gehen“ zeigt.
function gzMitLaufend(v) {
  const m = laufendesKonto(), punkte = v?.punkte || [], letzt = punkte.at(-1);
  if (!m || letzt?.datum !== zeitHeuteIso()) return v;
  return {...v, punkte: [...punkte.slice(0, -1), {...letzt, saldo_min: (Number(letzt.saldo_min) || 0) + m}]};
}
// Bild der Kachel „Gleitzeit“ des Live-Stands (Wunsch 25.11.2026: genau der Verlauf der Karte der Seite Woche, die letzten 3 Wochen): [SVG, Satz für den
// Screenreader]; ohne Punkte ["", ""]. Merkt sich die Antwort für gzVerlaufEinpassen (die Kachel passt ihr Bild wie die Karte an ihre Breite an).
function gzKachelBild(v) {
  if (!v?.punkte?.length) return ["", ""];
  gzZuletzt = v;
  return [gzKachelSvg(v, GZ_BREITE), gzSatz(gzMitLaufend(v))];
}
// Kachel „Gleitzeit“ mit der laufenden Uhr (aus gleitzeitLaufend, jede Sekunde): Ändert sich das Konto (höchstens einmal je Minute), bekommen Wert,
// Farbe, Bild und Satz für den Screenreader den neuen Stand; sonst nichts (kein aria-live, Fokus bleibt). Ohne Kachel nichts, ohne Punkt im Verlauf nur der Wert.
function gzKachelLaufend() {
  const e = $("#gz-konto"), svg = $("#gz-kachel")?.querySelector("svg.gz-verlauf"), m = e ? +e.dataset.min + laufendesKonto() : 0;
  if (!saldoLaufend(e, m)) return;       // erster Aufruf: Vergleich mit dem Stand, den gleitzeitKachel gezeichnet hat (data-gezeigt)
  // Ohne Punkt (frisches Gerät: „Gehen“, dann „Rückgängig“) bleibt das Bild stehen; gzBildSvg und gzSatz brauchen mindestens einen (Befund 1, 16.12.2026)
  if (!svg || !gzZuletzt?.punkte?.length) return;
  const schrift = Number(svg.dataset.schrift) || GZ_SCHRIFT;      // Breite und Schrift wie zuletzt eingepasst (gzEinpassen)
  svg.outerHTML = gzKachelSvg(gzZuletzt, Number(svg.viewBox.baseVal.width), schrift, Number(svg.dataset.pfeilSchrift) || schrift);
  gzTexteEntzerren($("#gz-kachel").querySelector("svg.gz-verlauf"));    // wie nach gzEinpassen: KW-Texte mit echter Lage
  const satz = $("#gz-kachel-satz");
  if (satz) satz.textContent = gzSatz(gzMitLaufend(gzZuletzt));
}
// Breite der viewBox für ein Bild von px Pixeln: so, dass eine Einheit höchstens GZ_SKALA px wird (wie die schmale Fassung, 360 Einheiten auf 480 px).
// Breite Karten bekommen so mehr Einheiten statt größerer Schrift; die KW-Marken rücken auseinander, nie zusammen. Nie unter min (Karte GZ_BREITE,
// Kachel GZ_KACHEL_BREITE mit GZ_KACHEL_SKALA).
const gzBildBreite = (px, min = GZ_BREITE, skala = GZ_SKALA) => Math.max(min, Math.round((Number(px) || 0) / skala));
// Klasse des eingepassten Bilds; Beobachter der Kartengröße und die zuletzt geholte Antwort (für das Einpassen nach dem Einfügen).
const GZ_EINGEPASST = "eingepasst";
let gzBeobachter = null, gzZuletzt = null;
// Echte Schriftgröße der Texte mit der Klasse klasse im Bild (Einheiten der viewBox; folgt der Schriftgröße des Geräts), ohne solchen Text GZ_SCHRIFT.
const gzSchrift = (svg, klasse = "stunde") => parseFloat(getComputedStyle(svg.querySelector(`text.${klasse}`) ?? svg).fontSize) || GZ_SCHRIFT;
// Zeichnet das Bild in der Karte (bzw. im Verlauf .mv der Kachel) neu, wenn seine echte Breite (ohne die Grenze des Grundbilds gemessen) eine andere
// viewBox verlangt oder die Schrift des Geräts eine andere Größe hat (Rand links, Abstand der Datumstexte). Nur solange die Karte im Dokument hängt.
function gzEinpassen(karte, v) {
  const svg = karte.querySelector("svg.gz-verlauf");
  if (!svg || !karte.isConnected) return;
  svg.classList.add(GZ_EINGEPASST);
  const kachel = karte.classList?.contains("mv"), px = svg.getBoundingClientRect().width, breite = kachel ? gzBildBreite(px, GZ_KACHEL_BREITE, GZ_KACHEL_SKALA) : gzBildBreite(px);
  const schrift = gzSchrift(svg), pfeilSchrift = svg.querySelector("text.grenze-pfeil") ? gzSchrift(svg, "grenze-pfeil") : schrift;   // ohne Pfeil kein Neuzeichnen deswegen
  if (breite !== svg.viewBox.baseVal.width || schrift !== Number(svg.dataset.schrift) || pfeilSchrift !== Number(svg.dataset.pfeilSchrift)) {
    svg.outerHTML = kachel ? gzKachelSvg(v, breite, schrift, pfeilSchrift) : gzBildSvg(v, breite, schrift, pfeilSchrift);
  }
  gzTexteEntzerren(karte.querySelector("svg.gz-verlauf"));
}
// Blendet im eingefügten Bild KW-Texte aus, die in ihrer sichtbaren Zeile an den vorigen stoßen, gemessen mit echter Lage und Breite (nach CSS:
// Schriftgröße, verschobenes „KW 1“, ausgeblendete feine Marken); die Schätzung in gzFreieTexte liegt für „KW“ etwa 7 % zu schmal.
function gzTexteEntzerren(svg) {
  const zeilen = {};
  for (const t of svg.querySelectorAll(".kw text")) {
    const b = t.getBoundingClientRect();
    if (b.width) (zeilen[Math.round(b.top)] ??= []).push([b.left, b.right, t]);
  }
  for (const reihe of Object.values(zeilen)) {
    let ende = -Infinity;
    for (const [l, r, t] of reihe.sort((a, b) => a[0] - b[0])) {
      if (l < ende + GZ_LUECKE) t.remove(); else ende = r;
    }
  }
}
// window.nachher der Seiten Tag, Woche, Monat, Jahr und des Live-Stands (läuft, sobald die Seite im Dokument steht): Bild an die echte Breite anpassen, danach
// bei jeder Größenänderung der Karte (Fenster, Spalte daneben) erneut, im nächsten Bild, damit das Neuzeichnen nicht in den Beobachter zurückläuft. Gemessen
// wird erst im Dokument, weil die Breite vom Aufbau der Seite abhängt. Gehört das Bild zu einer anderen Antwort (Seite gewechselt), nichts.
function gzVerlaufEinpassen() {
  gzBeobachter?.disconnect();
  const v = gzZuletzt, svg = document.querySelector("svg.gz-verlauf"), karte = svg?.parentElement;
  if (!v?.punkte?.length || !karte || svg.dataset.gz !== gzSchluessel(v)) return;
  gzEinpassen(karte, v);
  // Steht die Karte nicht mehr im Dokument (Seite gewechselt), trennt sich der eigene Beobachter: sonst hielte er Karte und Bild im Speicher.
  const beobachter = new ResizeObserver(() => requestAnimationFrame(() => { if (karte.isConnected) gzEinpassen(karte, v); else beobachter.disconnect(); }));
  gzBeobachter = beobachter;
  // Die ganze Karte (bei der Kachel die Kachel um #gz-kachel): Ihre Höhe folgt der Schrift. #gz-kachel selbst hält ihre Größe, wenn nur die Schrift
  // wächst; das Bild blieb dann für die alte Schrift gezeichnet („KW 45“ stieß an „KW 46“, „−40 h“ ragte hinaus; Fund G1, 13.12.2026).
  beobachter.observe(karte.closest(".card") ?? karte);
}
// Holt den Gleitzeit-Verlauf: art „jahr“ das Jahr d (GET /gleitzeit/verlauf/<J>), sonst den Zeitraum gzZeitraum(art, d) bis höchstens heute; liegt er ganz
// nach heute, ohne Anfrage leer. Ohne Modul Gleitzeit oder bei einem Fehler keine Karte (die Seite zeigt sich trotzdem). Die Antwort bleibt für
// gzVerlaufEinpassen stehen. roh: die Antwort (Kachel „Gleitzeit“) statt der Karte, ohne Modul oder bei einem Fehler null.
async function gleitzeitVerlauf(art, d, roh = false) {
  gzZuletzt = null;
  if (!modulAn("gleitzeit")) return roh ? null : "";
  const [von, bis] = art === "jahr" ? [] : gzZeitraum(art, d, zeitHeuteIso());
  try {
    const v = art === "jahr" ? await api("GET", `/gleitzeit/verlauf/${d}`) : bis < von ? {von, bis, punkte: []} : await api("GET", `/gleitzeit/verlauf?von=${von}&bis=${bis}`);
    gzZuletzt = art === "jahr" ? v : {...v, art};
    return roh ? gzZuletzt : gleitzeitVerlaufHtml(gzZuletzt);
  } catch (e) { return roh ? null : ""; }
}
// Ziel der Kachel „Gleitzeit“ des Live-Stands (Wunsch vom 23.11.2026): die Woche von heute, gleich bei der Karte „Gleitzeit-Verlauf“.
const WOCHE_GLEITZEIT = "woche/gleitzeit";
// Nach dem Zeichnen mit #/woche/gleitzeit: Verlauf oben ins Bild, Fokus auf seine Überschrift, danach die schlichte Adresse der Woche
// (Blättern und Neuzeichnen nach dem Speichern springen dann nicht wieder). Ohne Verlauf (Modul aus, Abruf gescheitert) bleibt die Woche oben.
function wocheGleitzeitZeigen(d) {
  history.replaceState(history.state, "", zeitAdresse("woche", d));
  ueberschriftZeigen($("#gz-verlauf-titel"));
}

