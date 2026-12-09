"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Quote-Ampeln (A6, Jahr seit Auftrag 29.11.2026): wie viel Büro-Zeit bis Monatsende bzw. bis 31.12. noch nötig ist, damit die HO-Quote die Grenze einhält.
// Rechnen tut nur der Dienst (GET /api/quote/ampel[/<jahr>/<monat>], bericht.quote_ampel); hier stehen Anzeige und Takt. Nur im Modus „mit Grenze“;
// ein vergangener Zeitraum hat keine Ampel (nichts mehr zu steuern). Die Stufe zeigt ein Zeichen und ein Wort, nie nur die Farbe.
const QUOTE_AMPEL_PFAD = "/quote/ampel";
const QUOTE_AMPEL_TAKT = 60000;                  // bei laufender Uhr je Minute neu fragen: der Dienst kennt die Uhr und rechnet sie mit
// Je Ampel Titel der Kachel, Ziel der Kachel, Ende des Zeitraums im Satz und Zeitraum ohne Arbeitstage
const QUOTE_AMPEL_ARTEN = {
  monat: {titel: "Quote-Ampel Monat", ziel: "monat", bis: "Monatsende", rest: "in diesem Monat"},
  jahr: {titel: "Quote-Ampel Jahr", ziel: "jahr", bis: "31.12.", rest: "in diesem Jahr"},
};
const QA_SVG = inhalt => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${inhalt}</svg>`;
// Je Stufe Zeichen (Haken im Kreis, Dreieck mit „!“, Achteck mit „×“) und Wort
const QUOTE_AMPEL_STUFEN = {
  gruen: {zeichen: QA_SVG('<circle cx="12" cy="12" r="9"/><path d="m8 12.5 3 3 5-6"/>'), wort: "Im Rahmen"},
  gelb: {zeichen: QA_SVG('<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.2v.3"/>'), wort: "Büro-Zeit nötig"},
  rot: {zeichen: QA_SVG('<path d="M8.3 3h7.4L21 8.3v7.4L15.7 21H8.3L3 15.7V8.3z"/><path d="m9 9 6 6M15 9l-6 6"/>'), wort: "Nicht zu halten"},
};

// Pfad der Ampeln zu jahr/monat: der laufende Monat ohne Zeitraum (so rechnet der Dienst mit der Uhr von jetzt), sonst mit Jahr und Monat.
const quoteAmpelPfad = (jahr, monat) => jahr === heute.getFullYear() && monat === heute.getMonth() + 1 ? QUOTE_AMPEL_PFAD : `${QUOTE_AMPEL_PFAD}/${jahr}/${monat}`;
// Antwort des Dienstes zu jahr/monat (oben der Monat, unter „jahr“ das Jahr) oder null: nur im Modus „mit Grenze“; ein Fehler lässt die Ampeln weg.
async function quoteAmpelLaden(jahr, monat) {
  if (!mitGrenze()) return null;
  const a = await api("GET", quoteAmpelPfad(jahr, monat)).catch(() => null);
  return a ? {...a, zeitraum: `${jahr}/${monat}`} : null;
}
// Die eine Ampel („monat“ oder „jahr“) aus der Antwort oder null (ohne Stufe: vergangen oder ohne Grenze).
const quoteAmpelWahl = (a, art) => {
  const e = art === "jahr" ? a?.jahr : a;
  return e && QUOTE_AMPEL_STUFEN[e.stufe] ? e : null;
};
// Satz unter dem Wort: was bis zum Ende des Zeitraums im Büro nötig ist (Dauern und Grenze vom Dienst, darum esc).
function quoteAmpelSatz(e, art) {
  const noetig = esc(e.noetig), grenze = esc(e.grenze), {bis, rest} = QUOTE_AMPEL_ARTEN[art];
  if (e.stufe === "rot") return e.geplant_min ? `Auch mit Büro an allen restlichen Tagen über ${grenze} % HO` : `Über ${grenze} % HO, keine Arbeitstage mehr ${rest}`;
  return e.stufe === "gelb" ? `Bis ${bis} noch ${noetig} Std. im Büro nötig` : "Keine Büro-Zeit mehr nötig";
}
// Zeichen und Wort der Stufe.
const quoteAmpelWert = e => `${QUOTE_AMPEL_STUFEN[e.stufe].zeichen}<span>${QUOTE_AMPEL_STUFEN[e.stufe].wort}</span>`;
// Merkmale, an denen der Takt jede Ampel wiederfindet: Art und Zeitraum (beide aus eigenen Werten, nicht vom Dienst).
const quoteAmpelMerkmale = (a, art) => `data-ampel="${art}" data-zeitraum="${a.zeitraum}"`;
// Ampel art als Zeile über ihrem Ring (Seiten Monat und Jahr); leer ohne Ampel.
function quoteAmpelHtml(a, art = "monat") {
  const e = quoteAmpelWahl(a, art);
  return e ? `<div class="quote-ampel ampel-${e.stufe}" ${quoteAmpelMerkmale(a, art)}><b class="qa-wert">${quoteAmpelWert(e)}</b><small class="qa-satz">${quoteAmpelSatz(e, art)}</small></div>` : "";
}
// Ampel art als Kachel der Übersicht (in „Kacheln anpassen“ wählbar, Ziel Seite Monat bzw. Jahr); leer ohne Ampel. Klasse q-<art>: Spalte in start.css.
function quoteKachel(a, art) {
  const e = quoteAmpelWahl(a, art), k = QUOTE_AMPEL_ARTEN[art];
  if (!e) return "";
  return kachel(k.titel, `<span class="qa-wert">${quoteAmpelWert(e)}</span>`, `<span class="qa-satz">${quoteAmpelSatz(e, art)}</span>`, k.ziel, `quote-ampel q-${art} ampel-${e.stufe}`)
    .replace('<div class="card', `<div ${quoteAmpelMerkmale(a, art)} class="card`);
}
// Takt bei laufender Uhr (seit heute; gestartet in anlauf.js): je Zeitraum einmal den neuen Stand holen und Stufe, Wort und Satz jeder sichtbaren Ampel
// durch ihren eigenen Wert (Monat oder Jahr) ersetzen, nur wenn sich etwas ändert.
// Kein aria-live: Screenreader und Fokus bleiben in Ruhe (wie die anderen Live-Werte der Übersicht). Bei verborgener App nichts (anlauf.js holt beim Zurückkommen).
async function quoteAmpelLaufend() {
  if (document.hidden) return;
  const ampeln = [...document.querySelectorAll(".quote-ampel[data-zeitraum]")];
  if (!ampeln.length || !stempelHeute()) return;
  const antworten = {};
  for (const z of new Set(ampeln.map(e => e.dataset.zeitraum))) antworten[z] = await quoteAmpelLaden(...z.split("/").map(Number));
  ampeln.forEach(e => {
    const w = quoteAmpelWahl(antworten[e.dataset.zeitraum], e.dataset.ampel);
    if (!w) return;
    const wert = quoteAmpelWert(w), satz = quoteAmpelSatz(w, e.dataset.ampel);
    if (e.zuletzt === wert + satz) return;
    e.classList.remove(...Object.keys(QUOTE_AMPEL_STUFEN).map(s => "ampel-" + s));
    e.classList.add("ampel-" + w.stufe);
    e.querySelector(".qa-wert").innerHTML = wert;
    e.querySelector(".qa-satz").innerHTML = satz;
    e.zuletzt = wert + satz;
  });
}
