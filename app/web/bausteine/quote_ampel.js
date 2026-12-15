"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Quote-Ampeln (A6, Jahr seit Auftrag 29.11.2026): wie viel Büro-Zeit bis Monatsende bzw. bis 31.12. noch nötig ist, damit die HO-Quote die Grenze einhält.
// Rechnen tut nur der Dienst (GET /api/quote/ampel[/<jahr>/<monat>], bericht.quote_ampel); hier stehen Anzeige und Takt. Die Ampel nur im Modus „mit
// Grenze“, die Zahlen der Quote-Karte (karte) mit zwei Orten; ein vergangener Zeitraum hat keine Ampel (nichts mehr zu steuern). Die Stufe zeigt ein Zeichen und ein Wort, nie nur die Farbe.
const QUOTE_AMPEL_PFAD = "/quote/ampel";
const QUOTE_AMPEL_TAKT = 60000;                  // bei laufender Uhr je Minute neu fragen: der Dienst kennt die Uhr und rechnet sie mit
// Je Ampel Ende des Zeitraums im Satz und Zeitraum ohne Arbeitstage
const QUOTE_AMPEL_ARTEN = {
  monat: {bis: "Monatsende", rest: "in diesem Monat"},
  jahr: {bis: "31.12.", rest: "in diesem Jahr"},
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
// Antwort des Dienstes zu jahr/monat (oben der Monat, unter „jahr“ das Jahr) oder null: mit zwei Orten (Ampel nur „mit Grenze“, die Zahlen der
// Karten „karte“ auch „ohne Grenze“); ein Fehler lässt Ampeln und Live-Zahlen weg (die Seite zeigt dann ihre eigenen).
async function quoteAmpelLaden(jahr, monat) {
  if (einOrt()) return null;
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
// Merkmale jeder Ampel: Art und Zeitraum (beide aus eigenen Werten, nicht vom Dienst), für Prüfzustände und Tests.
const quoteAmpelMerkmale = (a, art) => `data-ampel="${art}" data-zeitraum="${a.zeitraum}"`;
// Ampel art (Wort mit Zeichen, Satz) im Kopf der Quote-Karte neben dem Ring (Live-Stand, Monat, Jahr; Plan 09.12.2026, D2); leer ohne Ampel.
function quoteAmpelHtml(a, art = "monat") {
  const e = quoteAmpelWahl(a, art);
  return e ? `<div class="quote-ampel ampel-${e.stufe}" ${quoteAmpelMerkmale(a, art)}><b class="qa-wert">${quoteAmpelWert(e)}</b><small class="qa-satz">${quoteAmpelSatz(e, art)}</small></div>` : "";
}
// ---- Live-Stand der Quote-Karten (Auftrag 14.12.2026, E3, E3b): ein Takt für Start, Monat und Jahr. Die Seite meldet mit quoteLiveSetzen, was sie
// live zeigt: die Antwort qa (Zeitraum jahr/monat) und teile(qa), die Teile ihrer Karten als {Schlüssel: [Auswahl, HTML, außen]}. Minuten der laufenden
// Uhr (Ist, Zeilen) holt teile selbst (laufendeMinuten), also jede Sekunde neu; Quote, HO und Büro kommen nur vom Dienst (qa.karte), alle 60 s.
const LIVE_FOKUS = "[data-d], tr.klick, summary, a[href], button, [tabindex]";   // was in den live geschriebenen Teilen den Fokus haben kann
let quoteLiveStand = null;                      // {zeitraum, qa, teile, zuletzt} der gezeichneten Seite; null, wenn sie nichts live zeigt
// Merkt sich, was die gerade gezeichnete Seite live zeigt (null: nichts, etwa ein vergangener Zeitraum). zuletzt ist das HTML vom Zeichnen, damit
// der erste Takt nichts neu schreibt.
function quoteLiveSetzen(jahr, monat, qa, teile) {
  quoteLiveStand = teile ? {zeitraum: [jahr, monat], qa, teile, zuletzt: Object.fromEntries(Object.entries(teile(qa)).map(([k, [, html]]) => [k, html]))} : null;
}
// Schreibt html in e (außen: e selbst ersetzen) und macht Neues wieder per Tastatur erreichbar (beschriften, wie nach dem Zeichnen der Seite); hatte ein
// Element darin den Fokus, bekommt ihn das neue mit demselben Merkmal wieder (Tastatur, Screenreader): die Tageszelle mit demselben data-d, sonst das
// an derselben Stelle unter den fokussierbaren Elementen des Teils (LIVE_FOKUS), sonst der Teil selbst. Nicht über alle Elemente gezählt: Bekommt
// davor eine Zelle oder Zeile ein Kind (etwa <small> nach dem ersten Kommen), spränge der Fokus sonst weiter.
function liveSchreiben(e, html, aussen) {
  const rahmen = e.parentElement, a = document.activeElement, fokus = !!a && e.contains(a), platz = fokus ? [...rahmen.children].indexOf(e) : -1;
  const tag = fokus ? a.closest("[data-d]")?.dataset.d : undefined, stelle = fokus ? [...e.querySelectorAll(LIVE_FOKUS)].indexOf(a) : -1;
  if (aussen) e.outerHTML = html; else e.innerHTML = html;
  beschriften(rahmen);
  if (!fokus) return;
  const neu = aussen ? (html ? rahmen.children[platz] : null) : e;
  const ziel = tag ? [...rahmen.querySelectorAll("[data-d]")].find(x => x.dataset.d === tag) : stelle >= 0 ? neu?.querySelectorAll(LIVE_FOKUS)[stelle] : neu;
  ziel?.focus({preventScroll: true});
}
// Bringt die live gezeigten Teile der Seite auf den Stand (Sekundentakt über gleitzeitLaufend, nach dem 60-s-Takt): geschrieben wird nur, was sich
// geändert hat, also höchstens einmal je Minute. Kein aria-live: Screenreader und Fokus bleiben in Ruhe (wie die anderen Live-Werte).
// minute: Stand der Uhr (Sekundentakt); gleich wie beim letzten Mal und ohne neue Antwort wird nichts gerechnet. Ohne Angabe immer.
function quoteLiveZeichnen(minute) {
  const s = quoteLiveStand;
  if (!s || (minute !== undefined && minute === s.minute)) return;
  s.minute = minute;
  for (const [k, [wahl, html, aussen]] of Object.entries(s.teile(s.qa))) {
    const e = $(wahl);
    if (!e || s.zuletzt[k] === html) continue;
    liveSchreiben(e, html, aussen);
    s.zuletzt[k] = html;
  }
}
// 60-s-Takt bei laufender Uhr seit heute (gestartet in anlauf.js): den neuen Stand des Zeitraums der Seite holen (Ampel und Karte, mit der Uhr gerechnet)
// und die Karten nachziehen. immer: auch ohne laufende Uhr (gleich nach Kommen, Verwerfen und „Beginn korrigieren“). Bei verborgener App nichts
// (anlauf.js holt beim Zurückkommen). Fehlt die Antwort vom Zeichnen (kurzer Fehler), holt der nächste Takt sie nach; mit einem Ort gibt es nichts zu holen.
async function quoteAmpelLaufend(immer = false) {
  const s = quoteLiveStand;
  if (document.hidden || einOrt() || !s || !(immer || stempelHeute())) return;
  const qa = await quoteAmpelLaden(...s.zeitraum);
  if (!qa || quoteLiveStand !== s) return;
  s.qa = qa;
  quoteLiveZeichnen();                           // ohne Minute: die neue Antwort zeichnet immer
}
// Summe basis (Antwort von /monat, ein Monat oder das Jahr aus /jahr; feld „summe“ bzw. „gesamt“) mit den Live-Werten: Quote, HO, Büro, Tage, rot und
// Texte aus der Karte des Dienstes (60-s-Takt, gleiche Form wie basis), Ist (ist_soll_min, text.ist) aus dem Gebuchten plus plus Minuten der laufenden
// Uhr (Sekundentakt). Das Ist der Karte bleibt ungenutzt: Es enthält die Uhr schon bis zur Minute der Abfrage. Ohne Karte und plus genau basis.
function quoteLiveSumme(basis, karte, plus, feld = "summe") {
  if (!karte && !plus) return basis;
  const ist = basis[feld].ist_soll_min + plus;
  return {...basis, rot: karte ? karte.rot : basis.rot, [feld]: {...(karte?.[feld] || basis[feld]), ist_soll_min: ist},
    text: {...(karte?.text || basis.text), ist: plus ? zeitText(ist) : basis.text.ist}};
}
