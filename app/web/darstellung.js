"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Fehlerkasten für Meldungen (role=alert, der Text wird maskiert).
const meldung = t => `<div class="fehler" role="alert">${esc(festText(t))}</div>`;   // Angaben („1970 bis 2200“, „11:30–13:00“) bleiben je eine Zeile
// Ist der Kasten box zu sehen? Nicht nach einem Seitenwechsel und nicht in einem geschlossenen Blatt, dessen Inhalt im Dokument stehen bleibt.
const fehlerKastenDa = box => !!box && box.isConnected !== false && (!box.closest("#blatt") || blattOffen());
// Zeigt den Fehler text im Kasten box, sonst (während der Anfrage Blatt geschlossen oder Seite gewechselt) als Meldung unten: Er geht nie verloren.
function kastenFehler(box, text) { if (fehlerKastenDa(box)) box.innerHTML = meldung(text); else toastFehler(text); }
// Formularfehler (WCAG 3.3.1): zeigt text im Kasten box (role=alert, braucht eine id) und verbindet ihn über aria-describedby mit dem Feld, um das es geht;
// das Feld gilt bis zur nächsten Eingabe als fehlerhaft (aria-invalid) und bekommt den Fokus, damit man gleich verbessern kann. Der Dienst nennt das Feld
// nur im Text („Wochenstunden: …“): felder ordnet Textanfänge Feldern zu. Ohne Feld hängt der Kasten am Knopf, der gesendet hat (er behält den Fokus),
// damit der Fehler beim Zurückgehen dorthin wieder hörbar ist; hat kein Knopf den Fokus (Safari fokussiert Knöpfe beim Tippen nicht, Enter im Feld nimmt
// ihn weg), bekommt ihn knopf, sonst bliebe er in einem Feld, das der Bildlauf zur Meldung aus dem Bild schiebt (Design-Lauf 09.12.2026).
// zeitfelder (CSS-Auswahl): lehnt der Dienst eine Zeit ab, ohne ein Feld zu nennen (ZEIT_UNGUELTIG_ANFANG), gilt das erste Zeitfeld daraus, dessen Zeit sich nicht lesen lässt, und die Meldung bekommt seinen Namen davor (UX-Prüfung 05.12.2026). Nennt der Dienst das Zeitfeld selbst und das Format (hh:mm), kommt die Kurzform dazu. Mit feld dazu bekommt feld den Fokus.
function formFehler(box, text, {feld = null, felder = [], zeitfelder = "", knopf = null} = {}) {
  if (!fehlerKastenDa(box)) { toastFehler(text); return; }
  const treffer = (felder.find(([anfang]) => text.startsWith(anfang)) || [])[1], zeitfeld = !treffer && zeitfelder && text.startsWith(ZEIT_UNGUELTIG_ANFANG) ? zeitFeldFalsch(document, zeitfelder) : null;
  if (zeitfeld) text = mitKurzform(zeitfeld, mitFeldName(zeitfeld, text));
  else if (treffer) text = kurzformBeiFormat($(treffer), text);
  box.innerHTML = meldung(text); zahlVorProzentFest(box); box.scrollIntoView({block: "nearest"});   // Zeitspanne der Meldung („00:00 bis 23:59“) bleibt eine Zeile
  const f = feld || (treffer && $(treffer)) || zeitfeld, ziel = f || document.activeElement?.closest("button") || knopf;
  if (!ziel) return;
  ziel.setAttribute("aria-describedby", box.id);
  if (f) {
    f.closest("details")?.setAttribute("open", "");                // sonst bekäme ein Feld im zugeklappten Teil keinen Fokus
    f.setAttribute("aria-invalid", "true"); f.addEventListener("input", () => f.removeAttribute("aria-invalid"), {once: true}); f.focus(); f.scrollIntoView({block: "nearest"});   // hatte f den Fokus schon, rollt focus() nicht. Nach dem Kasten: passen beide nicht zusammen ins Bild (Tag-Spalte bei großer Schrift), bleibt das Feld mit Fokus sichtbar (WCAG 2.4.11)
  } else if (document.activeElement !== ziel) { ziel.focus({preventScroll: true}); ziel.scrollIntoView({block: "nearest"}); }
}
// Name eines Feldes für Meldungen: der Text seiner Beschriftung (<label for>) ohne Zusätze in Elementen („Ende <small>(jetzt vorbelegt)</small>“ heißt „Ende“)
// oder aria-label, in der Blockliste des Tages (#e-liste) mit dem Namen des Blocks davor
// („Block 2, Kommen“). Das Eintrag-Blatt zeigt nur einen Block, der immer „Block 1“ heißt; dort würde der Name in die Irre führen.
function feldName(f) {
  const name = ([...(f.labels?.[0]?.childNodes || [])].filter(n => n.nodeType === TEXT_KNOTEN).map(n => n.textContent).join("").trim() || f.getAttribute("aria-label") || "").trim(),
    gruppe = f.closest("#e-liste") && f.closest("[role=group][aria-label]")?.getAttribute("aria-label");
  return gruppe && name ? `${gruppe}, ${name}` : name;
}
// Meldung mit dem Namen des Feldes davor („Stunden HO: Ungültige Zeit …“), wenn sie ihn nicht schon nennt (der Dienst nennt bei Zeiten kein Feld).
const mitFeldName = (f, text) => { const n = feldName(f); return n && !text.startsWith(n.split(", ").pop()) ? `${n}: ${text}` : text; };
// Form einer Uhrzeit, wie der Kern sie liest (zeit.parse_hhmm: bis 23 Stunden, nur Gehen bis 47 für nach Mitternacht, routen_zeiten). Dient nur dazu,
// nach einer Ablehnung das Feld zu finden; geprüft wird weiter im Kern.
const ZEIT_FORM = /^([01]?\d|2[0-3]):[0-5]\d$/;
const ZEIT_FORM_GEHEN = /^([0-3]?\d|4[0-7]):[0-5]\d$/;
const GEHEN_FELD = /gehen|^e-[hd]b$/;                              // Gehen, im Block und „Homeoffice/Büro bis“ (werden zu Gehen)
const TEXT_KNOTEN = 3;                                             // Node.TEXT_NODE
const ZEIT_UNGUELTIG_ANFANG = "Ungültige Zeit";                   // Anfang von zeit.ZEIT_UNGUELTIG im Kern: die Meldung nennt kein Feld
// Erstes Feld unter wurzel (CSS-Auswahl auswahl), dessen Zeit sich nicht lesen lässt (nach feldWert wie beim Senden), sonst null.
const zeitFeldFalsch = (wurzel, auswahl) => [...wurzel.querySelectorAll(auswahl)].find(f => f.value.trim() && !(GEHEN_FELD.test(f.id) ? ZEIT_FORM_GEHEN : ZEIT_FORM).test(feldWert(f))) || null;
// Maße und Farben aus den Vorlagen (data-stil) setzt das Skript: style-Attribute wären eingebettete Stile, die die Seite nicht erlaubt (CSP style-src 'self')
const stilSetzen = e => { e.style.cssText = e.dataset.stil; };
// Felder ohne verknüpfte Beschriftung bekommen den Text des davorstehenden <label> als Namen (für Screenreader)
const TIPPBAR = ".tag[data-d], .kz[data-d], tr.klick, #stempel-banner";          // Zeilen, Kacheln und das Band der Stempeluhr, die sich antippen lassen
// Ein abgeschalteter Bereich (Modul aus, Seite weg) hat kein Ziel mehr: Ein Link darauf (Quote-Karte, Säulen des Jahres, Krankheitsphase) landete still auf
// dem Live-Stand. Knöpfe zu ihm fallen ganz weg (hidden schlüge die display-Regel von .btn nicht), andere Links bleiben als Text stehen (ohne href kein Link, nicht mit Tab erreichbar).
function linksAufAbgeschaltetes(wurzel) {
  wurzel.querySelectorAll('a[href^="#/"]').forEach(a => {
    if (!navWeg(a.getAttribute("href").slice(2).split("/")[0])) return;
    if (a.classList.contains("btn")) a.remove(); else a.removeAttribute("href");
  });
}
// Barrierefreiheit: Tippbare Zeilen und Kacheln werden per Tab erreichbar (role=button), Felder ohne verknüpfte Beschriftung bekommen den Text des davorstehenden
// <label> als aria-label, Gruppen aus mehreren Feldern role=group bzw. radiogroup. Auswahlknöpfe melden ihren Zustand über aria-pressed.
function beschriften(wurzel) {
  linksAufAbgeschaltetes(wurzel);
  wurzel.querySelectorAll(TIPPBAR).forEach(e => {                 // auch mit der Tastatur erreichbar (Tab, dann Enter oder Leertaste)
    if (e.tabIndex >= 0) return;
    e.tabIndex = 0;
    if (e.tagName === "DIV") e.setAttribute("role", "button");    // Tabellenzeilen behalten ihre Rolle
  });
  wurzel.querySelectorAll("label:not([for])").forEach(l => {
    if (l.querySelector("input,select")) return;
    const n = l.nextElementSibling; if (!n) return;
    const felder = n.matches("input,select") ? [n] : [...n.querySelectorAll("input,select")];
    if (felder.length === 1 && !felder[0].closest("label")) { if (!felder[0].getAttribute("aria-label")) felder[0].setAttribute("aria-label", l.textContent.trim()); }
    else if (n.querySelectorAll("input,select,button").length > 1 && !n.hasAttribute("role")) {
      n.setAttribute("role", n.querySelector("input[type=radio]") ? "radiogroup" : "group"); n.setAttribute("aria-label", l.textContent.trim());
    }
  });
  stepperBenennen(wurzel);
  wurzel.querySelectorAll(GEWAEHLT).forEach(gewaehltMelden);
  wurzel.querySelectorAll(SCHALTER).forEach(e => e.setAttribute("role", "switch"));   // an/aus meldet das Kästchen selbst (checked), ein aria-checked veraltete
  zahlVorProzentFest(wurzel);
}
// Knöpfe − und + eines Zahlenfelds (stepper) nennen ihr Feld („Standard-Wochenstunden: weniger“), sonst hörte man überall nur „weniger“ und „mehr“.
// Der Name kommt aus aria-label oder dem <label> des Felds; erst hier bekannt, weil beschriften ihn oben aus dem Label setzen kann.
function stepperBenennen(wurzel) {
  wurzel.querySelectorAll(".stepper").forEach(s => {
    const feld = s.querySelector("input"), [weniger, mehr] = s.querySelectorAll("button");
    const name = (feld?.getAttribute("aria-label") || feld?.labels?.[0]?.textContent || "").split(" (")[0].trim();   // ohne Zusatz in Klammern
    if (!name || !weniger || !mehr) return;
    weniger.setAttribute("aria-label", `${name}: ${STEPPER_WENIGER}`);
    mehr.setAttribute("aria-label", `${name}: ${STEPPER_MEHR}`);
  });
}
// Zahl und Prozentzeichen bleiben in einer Zeile („76,20 %“): Der Kern liefert ein normales Leerzeichen, das auch in Export und PDF steht.
const ZAHL_VOR_PROZENT = /(\d) %/g;
// Ebenso Zahl und Einheit („69 Tage“, „15 Minuten“, „08:00 Std.“, „40 h“; Entscheidung des Entwicklers 24.11.2026). „5 Tagessoll“ bleibt: Nach der Einheit muss das Wort enden.
const ZAHL_VOR_EINHEIT = /(?<=\d) (?=(?:Std\.|h|Stunden?|Min\.|Minuten?|Uhr|\p{L}*[tT]age?n?|Wochen?|Monate?n?|Jahre?n?)(?![\p{L}\d]))/gu;
// Wertpaar zwischen zwei Zahlen („26 von 39“, „0 bis 30“) bleibt eine Angabe: beide Leerzeichen um „von“, „bis“, „aus“.
const WERTPAAR = /(?<=\d) (von|bis|aus) (?=[+−]?\d)/g;
// Zeitspanne zwischen zwei Zahlen („08:00–16:30“) bleibt eine Angabe: nach dem Strich bräche der Browser sonst um; der Wortverbinder U+2060 ist unsichtbar.
const SPANNE = /(?<=\d)–(?=\d)/g;
// Ordnungszahl und Wort („1. Weihnachtstag“, „3. Oktober“) bleiben zusammen; ein Datum davor („31.03. Danach“) nicht, darum keine Ziffer oder Punkt vor der Zahl.
const ORDNUNGSZAHL = /(?<=(?<![\d.])\d{1,2}\.) (?=\p{L})/gu;
// Name der Tagesgrenze („10-Stunden-Grenze“, stempeluhr.grenzeName) bricht an keinem Bindestrich: geschützte Bindestriche U+2011, nur in der Anzeige.
const STUNDEN_GRENZE = /(\d)-(Stunden)-(Grenze)/g;
// Text mit festen Angaben (nur die Anzeige, gespeicherte Werte bleiben): Zahl und % bzw. Einheit und Wertpaare mit geschütztem Leerzeichen, Zeitspanne mit Wortverbinder.
const festText = t => String(t).replace(ZAHL_VOR_PROZENT, "$1\u00a0%").replace(ZAHL_VOR_EINHEIT, "\u00a0").replace(WERTPAAR, "\u00a0$1\u00a0").replace(SPANNE, "–\u2060").replace(ORDNUNGSZAHL, "\u00a0").replace(STUNDEN_GRENZE, "$1\u2011$2\u2011$3");
// Wendet festText auf alle Texte unter wurzel an.
function zahlVorProzentFest(wurzel) {
  const gang = document.createTreeWalker(wurzel, NodeFilter.SHOW_TEXT);
  for (let n = gang.nextNode(); n; n = gang.nextNode()) {
    const fest = festText(n.data);
    if (fest !== n.data) n.data = fest;
  }
}
// Auswahl-Knöpfe (Homeoffice/Büro, Design, Farbe, Varianten, Automatisch): gewählt ist, wer die Klasse on bzw. gew trägt; der Screenreader hört es über aria-pressed
const GEWAEHLT = ".seg > button:not([role=tab]), .farben > button, .varianten > button, .auto-knopf";   // Reiter melden aria-selected, nicht aria-pressed
// Schalter (iOS-Stil, grundlage.css): Kästchen direkt in einer Zeile; Screenreader hören „Schalter“, die ganze Zeile schaltet (schalterZeileTippen)
const SCHALTER = ".zeile > input[type=checkbox]";
// Setzt aria-pressed eines Auswahlknopfs nach seiner Klasse on bzw. gew (für Screenreader).
const gewaehltMelden = b => b.setAttribute("aria-pressed", String(b.classList.contains("on") || b.classList.contains("gew")));
// Zahl mit führender Null auf zwei Stellen.
const pad = n => String(n).padStart(2, "0");
// Zahl mit Komma statt Punkt (deutsche Schreibweise, z. B. 2,5).
const komma = n => String(n).replace(".", ",");
// Anzahl mit Einzahl oder Mehrzahl und Dezimalkomma, z. B. „1 Woche“, „2,5 Wochen“.
const anzahl = (n, eins, viele) => `${komma(n)} ${n === 1 ? eins : viele}`;
// Anzahl Tage: „1 Tag“, „2,5 Tage“.
const tage = n => anzahl(n, "Tag", "Tage");
// Erholungsurlaub im Minus (Debugging 29.11.2026; Seite Urlaub und Tag-Blatt), u.rest wie GET /urlaub/<J>: erlaubt, zum Beispiel als Vorgriff, daher keine Sperre; der Hinweis sagt es in Worten, nicht nur die rote Zahl.
const minusHinweis = u => u.rest < 0 ? `<p class="hinweis ur-minus">Im Minus: ${tage(-u.rest)} mehr Urlaub eingetragen als verfügbar. Das geht, zum Beispiel als Vorgriff. Kläre es mit deinem Arbeitgeber.</p>` : "";
// Datum als JJJJ-MM-TT.
const iso = (j, m, t) => `${j}-${pad(m)}-${pad(t)}`;
// Wandelt „hh:mm“ in Minuten um (0 bei ungültiger Eingabe).
const minuten = t => { const m = /^(\d+):(\d\d)$/.exec(t || ""); return m ? +m[1] * 60 + +m[2] : 0; };
const saldoKlasse = m => m < 0 ? "minus" : (m > 0 ? "plus" : "");                   // Saldo und Konten: minus rot, plus grün, null neutral
// Minuten als hh:mm; negative mit „−“, auf Wunsch positive mit „+“.
const hhmm = (m, vorz) => { const a = Math.abs(m); return (m < 0 ? "−" : (vorz && m > 0 ? "+" : "")) + pad(Math.floor(a / 60)) + ":" + pad(a % 60); };
// Kurztext „Kommen–Gehen · Pause …“ eines Tages (leer ohne Kommen). Mit mehreren Einträgen (GET /woche, /monat; Wunsch vom 23.11.2026) zählt nur ihre eigene
// Pause, denn die gespeicherte enthält die Lücke dazwischen; einzeln (Seite Tag, die Einträge stehen darunter mit Pause): „· 2 Einträge“ statt der Pause,
// auch an einem Tag ohne Uhrzeit (Lücke als Pause zu lang, etwa über Mitternacht). „(Uhr läuft)“: Die Pause gilt schon mit der Lücke bis zur laufenden
// Uhr (laufend_ausgleich_min), das Ist der Zeile ist noch gebucht (Monat und Woche addieren die laufenden Minuten dort nicht), sonst ginge sie nicht auf.
const LAUFEND_PAUSE_HINWEIS = " (Uhr läuft)";
const uhrText = (z, einzeln) => einzeln && z.eintraege?.length ? (z.kommen ? `${z.kommen}–${z.gehen} · ` : "") + `${z.eintraege.length} ${z.eintraege.length === 1 ? "Eintrag" : "Einträge"}` : !z.kommen ? "" : `${z.kommen}–${z.gehen} · Pause ${z.eintraege?.length ? z.eintraege_pause || hhmm(0) : z.pause}${z.laufend_ausgleich_min ? LAUFEND_PAUSE_HINWEIS : ""}`;
// Pausenregel aus „Regeln“ (wie regeln.pause_auto): je Stufe anteilig, damit die Arbeitszeit nie unter die Schwelle fällt
const pauseAuto = dauer => (KONFIG.pausen || []).reduce(([p, vorher], [ab, pause]) => [dauer > ab ? Math.max(p, Math.min(pause, dauer - ab + vorher)) : p, pause], [0, 0])[0];
// Kappzeit (Auftrag vom 25.11.2026): gilt ab diesem Tag, wie regeln.KAPPZEIT_AB (tests/test_kappzeit.py hält beide gleich)
const KAPPZEIT_AB = "2026-11-26";
// Regelarbeitszeit (Beginn, Ende in Minuten) und Tagesgrenze ab Werk, wie konfig.REGELZEIT_VORGABE und TAGESGRENZE_VORGABE (tests/test_kappzeit.py hält sie gleich)
const REGELZEIT_VORGABE = [360, 1200];
const TAGESGRENZE_VORGABE = 600;
// Pause von Hand ausdrücklich 0 (wie regeln.PAUSE_AUS, Entscheidung des Entwicklers 02.12.2026): dieser Block bekommt keine Pflichtpause; leer = Regel
const PAUSE_AUS = -1;
// Pause von Hand eines Blocks aus dem Feld (hh:mm) in Minuten, wie stempel.hand_eintrag: leer 0 (Regel), „00:00“ PAUSE_AUS.
const handEintrag = text => !text ? 0 : minuten(text) === 0 ? PAUSE_AUS : minuten(text);
// [Regelarbeitszeit [Beginn, Ende] oder null, Tagesgrenze in Minuten oder null] am Tag datum (ISO), wie regeln.kappzeit_regeln mit den heutigen Regeln.
const kappRegeln = datum => !datum || datum < KAPPZEIT_AB ? [null, null] : [KONFIG.regelzeit_an === false ? null : KONFIG.regelzeit || REGELZEIT_VORGABE, KONFIG.tagesgrenze_an === false ? null : KONFIG.tagesgrenze_min || TAGESGRENZE_VORGABE];
// Wanduhr-Sprung je Tag einer Zeitumstellung {Datum: [ab Wanduhr-Minute, Minuten]} aus der Tagesantwort (Feld achse, stempel.wandsprung), für tagRechnen.
const ACHSE_TAGE = {};
// Merkt den Wanduhr-Sprung des Tages z (Tageszeile aus GET /monat oder /woche), wenn er einen hat.
function achseMerken(z) {
  if (z && z.achse) ACHSE_TAGE[z.datum] = z.achse;
}
// Blöcke b am Tag datum auf die Achse des Dienstes (echte Minuten ab Mitternacht, stempel.auf_achse): ab der Wanduhr-Minute des Sprungs plus dessen
// Minuten, Gehen in der doppelten Stunde im zweiten Durchlauf, wenn der erste nicht nach dem Kommen läge; ein gespeicherter Eintrag bringt seine echten
// Minuten mit (echt). Die Grenzen der Regelarbeitszeit gelten im ersten Durchlauf. Ohne Sprung bleibt alles in der Wanduhr. Rückgabe: Abbildung für die Grenzen.
// Sortiert b wie regeln._reihenfolge, damit überlappende Blöcke wie im Kern rechnen: nach Kommen, bei gleichem Kommen der längere zuerst, bei gleicher
// Spanne die größere Pause von Hand (PAUSE_AUS zuletzt), zuletzt nach Ort.
function aufAchse(b, datum) {
  const [ab, um] = ACHSE_TAGE[datum] || [Infinity, 0], achse = w => w >= ab ? w + um : w;
  b.forEach(x => {
    if (x.echt) { [x.k, x.g] = x.echt; return; }
    const k = achse(x.k), g = achse(x.g), doppelt = um > 0 && x.g >= ab - um && x.g < ab;
    [x.k, x.g] = [k, g > k || !doppelt ? g : x.g + um];
  });
  const ort = x => x.art || "";
  b.sort((a, c) => a.k - c.k || c.g - a.g || c.p - a.p || (ort(a) < ort(c) ? -1 : ort(a) > ort(c) ? 1 : 0));
  return achse;
}
// Tagesrechnung wie regeln.tag_rechnen für die Vorschau: Blöcke b [{k, g, p (Pause von Hand, PAUSE_AUS = ausdrücklich 0), art}], ohneMin = Stunden ohne Uhrzeit.
// Sortiert b wie der Kern (aufAchse); je Block s = [von, bis] ohne die Zeit, die ein Block davor schon abdeckt (wie regeln._spannen), Überlappungen zählen einmal.
// Setzt je Block m (Minuten netto): Kappzeit außerhalb der Regelarbeitszeit, Pflichtpause (Lücken und Pausen von Hand zählen an, nur innerhalb; nie von einem
// Block mit PAUSE_AUS, haben alle Blöcke innerhalb PAUSE_AUS, keine) und Kappzeit über der Tagesgrenze ohne Freigabe, beides vom letzten Block rückwärts.
// Rückgabe: {kapp (Minuten), pause (Pausen von Hand bis zur Zeit innerhalb plus Pflichtpause)}.
function tagRechnen(b, ohneMin, datum, freigabe) {
  const achse = aufAchse(b, datum), [rz, grenze] = kappRegeln(datum), [von, bis] = (rz || [0, 2880]).map(achse), summe = f => b.reduce((s, x) => s + f(x), 0);
  let bisher = b.length ? b[0].k : 0;
  b.forEach(x => { const ab = Math.max(x.k, bisher); x.s = [ab, Math.max(ab, x.g)]; bisher = Math.max(bisher, x.g); });
  const innen = x => Math.max(0, Math.min(x.s[1], bis) - Math.max(x.s[0], von)), hand = x => Math.max(0, x.p);
  const abziehen = (n, bloecke = b) => [...bloecke].reverse().forEach(x => { const weg = Math.min(n, x.m); x.m -= weg; n -= weg; });
  b.forEach(x => { x.m = Math.max(0, innen(x) - hand(x)); });
  if (!b.length) return {kapp: 0, pause: 0};
  // wie regeln._pflichtpause: ein Block ganz außerhalb dehnt die Spanne nicht, die laufende Uhr in der Minute des Kommens (0 Minuten) schon
  const drin = b.filter(x => innen(x) || (von <= x.k && x.k < bis));
  if (drin.some(x => x.p !== PAUSE_AUS)) {
    const gesamt = Math.min(Math.max(...drin.map(x => x.g)), bis) - Math.max(drin[0].k, von);
    abziehen(Math.max(0, pauseAuto(gesamt) - Math.max(0, gesamt - summe(innen)) - summe(x => Math.min(hand(x), innen(x)))), b.filter(x => x.p !== PAUSE_AUS));   // Überlappung ist keine negative Lücke
  }
  const pause = summe(innen) - summe(x => x.m), vorGrenze = summe(x => x.m);
  if (grenze && !freigabe) abziehen(Math.max(0, vorGrenze + ohneMin - grenze));
  return {kapp: summe(x => x.s[1] - x.s[0] - innen(x)) + vorGrenze - summe(x => x.m), pause};
}
// Die Pausenregel als Satz, zum Beispiel „über 06:00 Std. 00:30 Pause“.
const pausenText = (stufen = KONFIG.pausen || []) => stufen.length ? stufen.map(([ab, p]) => `über ${zeitText(ab)} Std. ${zeitText(p)} Pause`).join(", ") : "keine Pause";
// ISO-Datum JJJJ-MM-TT als TT.MM.JJJJ.
const de = d => `${d.slice(8)}.${d.slice(5, 7)}.${d.slice(0, 4)}`;
// Stichtag der Kappung „MM-TT“ als „TT.MM.“ (Einstellungen und Hilfe).
const kappungTag = mt => `${String(mt).slice(3)}.${String(mt).slice(0, 2)}.`;

// ---- Symbole
const SYM = {
  start: '<path d="M4 11.5 12 4l8 7.5V20H4z"/><path d="M10 20v-6h4v6"/>',
  monat: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17"/>',
  wolke: '<path d="M7 18.5h10.2a4.3 4.3 0 0 0 .6-8.56A6.2 6.2 0 0 0 5.9 9.6 4.5 4.5 0 0 0 7 18.5z"/>',
  sonne: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/>',
  mond: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
  heute: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17"/><circle cx="12" cy="15" r="2.2" fill="currentColor"/>',
  horest: '<circle cx="12" cy="13" r="8"/><path d="M12 13V8.5M9.5 2.5h5"/>',
  jahr: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  urlaub: '<path d="M3 20h18M12 20V9"/><path d="M12 9c-4-1-7 1-8 4 3-1 6 0 8-4zM12 9c4-1 7 1 8 4-3-1-6 0-8-4zM12 9c0-3 2-5 5-5-1 3-3 5-5 5z"/>',
  krank: '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><path d="M12 8v8M8 12h8"/>',
  steuer: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  einstellungen: '<circle cx="12" cy="12" r="3"/><path d="M18.7 10.4 20.9 10.7 20.9 13.3 18.7 13.6 17.9 15.7 19.2 17.4 17.4 19.2 15.7 17.9 13.6 18.7 13.3 20.9 10.7 20.9 10.4 18.7 8.3 17.9 6.6 19.2 4.8 17.4 6.1 15.7 5.3 13.6 3.1 13.3 3.1 10.7 5.3 10.4 6.1 8.3 4.8 6.6 6.6 4.8 8.3 6.1 10.4 5.3 10.7 3.1 13.3 3.1 13.6 5.3 15.7 6.1 17.4 4.8 19.2 6.6 17.9 8.3z" stroke-linejoin="round"/>',
  woche: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 14h8"/>',
  planung: '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17M8 15l2.5 2.5L16 13"/>',
  export: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 16v4h16v-4"/>',
  sync: '<path d="M7 18.5h10.2a4.3 4.3 0 0 0 .6-8.56A6.2 6.2 0 0 0 5.9 9.6 4.5 4.5 0 0 0 7 18.5z"/>',
  sicherung: '<path d="M12 3l8 3v6c0 4.5-3.2 7.8-8 9-4.800-1.200-8-4.500-8-9V6z"/><path d="M8.500 12l2.500 2.500 4.500-4.500"/>',
  darstellung: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor" stroke="none"/>',
  hilfe: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.6 2.2c-.8.4-1.1 1-1.1 1.8M12 17h.01"/>',
  mehr: '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
  abmelden: '<path d="M14 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 8l-4 4 4 4M6 12h9"/>',
  suche: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20.5 20.5"/>',
};
// SVG-Symbol aus SYM als HTML (für Screenreader verborgen).
const sym = n => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${SYM[n]}</svg>`;
// Gruppe „Oft“ im Menü (Usability 09.12.2026, U13): was alle regelmäßig brauchen, je [Seite, Name, Symbol]; abgeschaltete Seiten fehlen.
const MENUE_OFT = [["monatsnachweis", "Monatsnachweis", "monat"], ["sicherung", "Sicherung", "sicherung"], ["sync", "Synchronisieren", "sync"]];
const MENUE_GRUPPEN = [["oft", "Oft"], ["mehr", "Mehr"], ["ansicht", "Ansicht und Hilfe"]];   // [Kennung, Titel]
// Menü am Handy als Blatt: „Oft“ mit den Seiten aus MENUE_OFT, darunter „Mehr“ mit den Bereichen außerhalb der Tableiste, die nicht abgeschaltet sind
// und nicht schon ganz unter „Oft“ stehen (ein Bereich mit einer Seite aus „Oft“ öffnet seine erste andere, Auswertung also Export), (Desktop-Fassung)
// „App beenden“ und (hinter dem Anmeldedienst) „Abmelden“; zuletzt „Ansicht und Hilfe“ mit dem, was am Handy nicht im Kopf steht (D12): Hell/Dunkel,
// Heute und Hilfe zur gezeigten Seite (sie ersetzt den Bereich Hilfe unter „Mehr“, Hilfe steht nur einmal). Ohne „Oft“ keine Gruppentitel.
// Die Android-App trägt „Zuletzt gesichert“ nach.
function menueBlatt() {
  const oft = MENUE_OFT.filter(([s]) => !seiteWeg(s)), inOft = s => oft.some(([o]) => o === s);
  const zeile = (ziel, symbol, name, unter = "") => `<a href="#/${ziel}" data-zu="1">${sym(symbol)}<span>${name}${unter ? `<small>${unter}</small>` : ""}</span><i>›</i></a>`;
  const ziel = b => reiterSichtbar(b).some(([s]) => inOft(s)) ? reiterSichtbar(b).find(([s]) => !inOft(s))[0] : b;
  const mehr = menueBereiche().filter(b => b !== "hilfe" && !reiterSichtbar(b).every(([s]) => inOft(s))).map(b => zeile(ziel(b), BEREICH_SYM[b], bereichName(b))).join("")
    + ($("#app-beenden") ? `<button type="button" data-zu="1" ${kl("appBeenden")}><span>App beenden</span></button>` : "")
    + (PERSON ? `<button type="button" data-zu="1" ${kl("personAbmelden")}>${sym("abmelden")}<span>Abmelden (${esc(PERSON)})</span></button>` : "");
  const knopf = (aktion, symbol, name, pfeil = "<i>›</i>") => `<button type="button" data-zu="1" ${kl(aktion)}>${sym(symbol)}<span>${name}</span>${pfeil}</button>`;
  const ansicht = knopf("farbeUmschalten", istDunkel() ? "sonne" : "mond", istDunkel() ? "Helle Darstellung" : "Dunkle Darstellung", "") + knopf("zumHeutigenTag", "heute", "Zum heutigen Tag")
    + (seiteWeg("hilfe") || seitenName() === "hilfe" ? "" : `<button type="button" data-zu="1" id="menue-hilfe">${sym("hilfe")}<span>Hilfe zu ${esc(fensterTitel(seitenName()))}</span><i>›</i></button>`);
  const gruppe = (k, inhalt) => !inhalt ? "" : oft.length ? `<h4 class="menue-gruppe" id="menue-${k}">${MENUE_GRUPPEN.find(([g]) => g === k)[1]}</h4><div class="menue" role="group" aria-labelledby="menue-${k}">${inhalt}</div>` : `<div class="menue">${inhalt}</div>`;
  blatt(`<h3>Menü</h3>${gruppe("oft", oft.map(([s, n, y]) => zeile(s, y, n, s === "sicherung" ? menueGesichert() : "")).join(""))}${gruppe("mehr", mehr)}${gruppe("ansicht", ansicht)}
    <div class="knoepfe"><button type="button" ${kl("blattZu")}>Schließen</button></div>`);   // VoiceOver und TalkBack haben kein Escape, und den Bereich neben dem Blatt finden sie nicht
  document.querySelectorAll("#blatt-inh [data-zu]").forEach(a => a.addEventListener("click", blattZu));
  $("#menue-hilfe")?.addEventListener("click", () => $("#titel-hilfe").click());   // wie das „?“ im Kopf (index.html): die Hilfe zur Seite gehört zur Seite Hilfe
  if (PLATTFORM === "android" && oft.some(([s]) => s === "sicherung")) menueGesichertNachladen();
}
// Satz „Zuletzt gesichert …“ zu den Tagen seit der letzten Sicherung (null: noch nie).
const gesichertText = t => t === null ? "Noch nie gesichert" : t === 0 ? "Zuletzt gesichert heute" : t === 1 ? "Zuletzt gesichert gestern" : `Zuletzt gesichert vor ${t} Tagen`;
// Untertitel von „Sicherung“ im Menü in der Web-App: Dort ist die Datei-Sicherung dieses Geräts die einzige. Desktop und Server sichern jede Nacht
// selbst (das Gerät kennt den Zeitpunkt nicht), die Android-App trägt ihn nach (menueGesichertNachladen).
const menueGesichert = () => PLATTFORM === "browser" ? gesichertText(tageSeitSicherung()) : "";
// Android-App: holt die letzte verschlüsselte Sicherung (GET /handysicherung) und setzt den Untertitel, solange das Menü offen ist; ohne Antwort keiner.
async function menueGesichertNachladen() {
  const l = await api("GET", "/handysicherung").then(s => s?.letzte, () => null);
  const span = $('#blatt-inh a[href="#/sicherung"] span'), zeit = Date.parse(l?.ok ? l.zeit : "");
  if (span && !span.querySelector("small") && !isNaN(zeit)) span.insertAdjacentHTML("beforeend", `<small>${gesichertText(Math.max(0, Math.floor((Date.now() - zeit) / 864e5)))}</small>`);
}
// ---- Darstellung: Design (Web/Handy), Farbe (Hell/Dunkel), Akzent
// Die 6 Akzentfarben (seit 25.11.2026; keine eigene Farbe mehr). Gespeichert wird der Name; Profile tragen den Hex-Wert einer dieser Farben.
const AKZENTE = {blau: "#007aff", gruen: "#30a14e", orange: "#ff9500", rot: "#ff3b30", violett: "#af52de", graphit: "#8e8e93"}, AKZENT_VORGABE = "blau";
const AKZENT_NAMEN = {blau: "Blau", gruen: "Grün", orange: "Orange", rot: "Rot", violett: "Violett", graphit: "Graphit"};   // sichtbarer Name je Farbe
// Farbmodus ohne gespeicherte Wahl: Automatisch, folgt dem System (seit 05.12.2026; index.html ohne data-theme, browserpruefung.js und darstellung() setzen es nach dem System); Grundfarbe für die Statusleiste je Modus (F-F5, wie --bg in grundlage.css)
const FARBE_VORGABE = "auto", GRUND_DUNKEL = "#050608", GRUND_HELL = "#f2f3f7";
// Bezug der Akzent-Helfer je Modus (design.md 4.1, Entscheidung Z1): Grundton (dunkel hellster, hell dunkelster Punkt des Verlaufs), Deckkraft des Glases
// (hell 0,72 seit 29.11.2026: sonst Datenfarben unter 3:1 auf dem kräftigeren Grund), --tx-2. Muss zu grundlage.css passen (--bg-oben bzw. --bg-unten, --card, --tx-2).
const AKZENT_BEZUG = {dunkel: ["#0b0d14", 0.06, "#bcc1ca"], hell: ["#e8eaf0", 0.72, "#3c414d"]};
// Hintergründe der Seite (26.11.2026), nur auf dem Gerät (ho_hintergrund); die Werte stehen in grundlage.css (--bg-<name>). Verlauf ist der Hintergrund ab Werk.
const HINTERGRUENDE = {verlauf: "Verlauf", aurora: "Aurora", uni: "Uni"}, HINTERGRUND_VORGABE = "aurora";   // ab Werk seit 03.12.2026
const NACHBAR_DREHUNG = 40;   // Grad Farbton: Nachbarton des Akzents (--acc-2), Ende des Verlaufs und zweiter Fleck von „Aurora“
const GEGEN_DREHUNG = 180;    // Grad Farbton: Gegenfarbe des Akzents (--acc-3), dritter Fleck von „Aurora“ (29.11.2026)
// Bezugs-Anteil Weiß (dunkel) bzw. Schwarz (hell) für die Flecken von „Aurora“ (Wunsch „kräftiger“, 26.11.2026) und Höchstanteil je Fleck. Grenze ist die feste
// Schrift: dunkel --tx-3 auf der Karte (Achsen, Legende), hell --tx-3 auf dem Grund (Fußzeile), je 4,5:1 (tests/test_akzentfarben.py).
const AURORA_BEZUG = {dunkel: 0.14, hell: 0.14}, AURORA_MAX = 40;
// Bezugs-Anteil und Höchstanteil des Verlaufs (--schimmer) je Modus. Hell so kräftig wie ein Aurora-Fleck (H1 Runde 2, 29.11.2026: mit 0,08 und 25 % nur eine
// zarte Tönung, am PC kaum von Uni zu trennen), Grenze --tx-3 auf dem Grund wie bei Aurora; dunkel unverändert (dort schon klar, mehr färbt die Seite).
const VERLAUF_BEZUG = {dunkel: 0.12, hell: 0.14}, VERLAUF_MAX = {dunkel: 25, hell: AURORA_MAX};
const AKZENT_TOENUNG = 0.14, AKZENT_ZIEL = 4.6, BEDIEN_ZIEL = 3.1;   // stärkste Tönung (--acc-bg); Ziele mit Zuschlag über WCAG 4,5 (Text) und 3 (Bedienelement)
const BEDIEN_GRUND_ZIEL = 3;   // --acc-ui gegen den getönten Seitengrund: WCAG 3 ohne Zuschlag, sonst würden auch Akzente dunkler, die 3:1 schon halten
// Name der gespeicherten Akzentfarbe: ein Name aus AKZENTE bleibt, der Hex-Wert einer dieser Farben wird ihr Name. Alles andere (eine bis 25.11.2026
// wählbare Farbe, ein eigener Hex-Wert aus Sicherung, Synchronisieren oder Profil) wird still Blau (hasOwn: Namen wie „toString“ zählen nicht).
function akzentName(a) {
  if (Object.hasOwn(AKZENTE, a)) return a;
  const hex = String(a).toLowerCase();
  return Object.keys(AKZENTE).find(k => AKZENTE[k] === hex) || AKZENT_VORGABE;
}
// Akzentfarbe als #rrggbb zum gespeicherten Wert (akzentName).
const akzentFarbe = a => AKZENTE[akzentName(a)];
// Relative Helligkeit einer #rrggbb-Farbe nach WCAG (0 = schwarz, 1 = weiß).
function leuchtdichte(c) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
// Kontrastverhältnis zweier Farben nach WCAG.
const kontrast = (a, b) => { const x = leuchtdichte(a), y = leuchtdichte(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
// Mischt Farbe c mit der Farbe „mit“; t ist der Anteil von „mit“ (0 bis 1).
const farbMix = (c, mit, t) => "#" + [1, 3, 5].map(i => Math.round(parseInt(c.slice(i, i + 2), 16) * (1 - t) + parseInt(mit.slice(i, i + 2), 16) * t).toString(16).padStart(2, "0")).join("");
// Farbe schrittweise Richtung „zu“ (Schwarz oder Weiß) schieben, bis der Kontrast zur Gegenfarbe reicht
function lesbar(c, gegen, zu, ziel = 4.5) { let r = c; for (let t = 0.03; kontrast(r, gegen) < ziel && t <= 1; t += 0.03) r = farbMix(c, zu, t); return r; }
// Fläche für Knöpfe mit Schrift: die Akzentfarbe, so weit abgedunkelt (oder aufgehellt), dass die Schrift darauf lesbar ist
function knopfFarbe(c) { const weiss = schriftAufFarbe(c) === "#fff"; return lesbar(c, weiss ? "#ffffff" : "#111318", weiss ? "#000000" : "#ffffff"); }
const farbHell = c => leuchtdichte(c) > 0.75;                    // sehr helle Farben brauchen einen Rand, sonst verschwinden Symbol und Knöpfe
// Anteil des Akzents am Glas-Verlauf in Prozent (--schimmer): so viel, dass der Grund nicht heller (dunkel) bzw. dunkler (hell) wird als mit dem
// Bezugs-Anteil Weiß bzw. Schwarz aus VERLAUF_BEZUG, höchstens VERLAUF_MAX. Kontrast hängt nur an der Leuchtdichte: Was Weiß bzw. Schwarz erfüllt, gilt so für jede Farbe,
// und Blau darf kräftiger tönen als Orange.
// grenze: Leuchtdichte, die der Grund nicht überschreiten (dunkel) bzw. unterschreiten (hell) darf; ab Werk die des Bezugs-Anteils. hoechstens: Deckel in Prozent.
function schimmerAnteil(c, dunkel, grenze = bezugGrenze(dunkel), hoechstens = VERLAUF_MAX[dunkel ? "dunkel" : "hell"]) {
  const grund = AKZENT_BEZUG[dunkel ? "dunkel" : "hell"][0];
  const passt = p => { const L = leuchtdichte(farbMix(grund, c, p / 100)); return dunkel ? L <= grenze : L >= grenze; };
  let p = 0;
  while (p < hoechstens && passt(p + 1)) p++;
  return p;
}
// Leuchtdichte des Grunds mit dem Bezugs-Anteil Weiß (dunkel) bzw. Schwarz (hell); ab Werk der des Verlaufs (VERLAUF_BEZUG).
function bezugGrenze(dunkel, bezug = VERLAUF_BEZUG[dunkel ? "dunkel" : "hell"]) {
  return leuchtdichte(farbMix(AKZENT_BEZUG[dunkel ? "dunkel" : "hell"][0], dunkel ? "#ffffff" : "#000000", bezug));
}
// Anteil des Akzents am Akzent-Fleck von „Aurora“ in Prozent (--aurora): wie schimmerAnteil, mit AURORA_BEZUG und AURORA_MAX.
const auroraAnteil = (c, dunkel) => schimmerAnteil(c, dunkel, bezugGrenze(dunkel, AURORA_BEZUG[dunkel ? "dunkel" : "hell"]), AURORA_MAX);
// Nachbarton des Akzents (--acc-2): Farbton um drehung Grad (ab Werk NACHBAR_DREHUNG) gedreht, Sättigung und Helligkeit (HSL) bleiben; Grau bleibt Grau.
function akzentNachbar(c, drehung = NACHBAR_DREHUNG) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255), max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min, l = (max + min) / 2;
  if (!d) return c;
  const s = d / (1 - Math.abs(2 * l - 1)), h = (max === r ? (g - b) / d + 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4) * 60 + drehung;
  const kanal = n => { const k = (n + h / 30) % 12; return Math.round(255 * (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1)))); };
  return "#" + [0, 8, 4].map(n => kanal(n).toString(16).padStart(2, "0")).join("");
}
// Gegenfarbe des Akzents (--acc-3): Farbton um GEGEN_DREHUNG Grad gedreht.
const akzentGegen = c => akzentNachbar(c, GEGEN_DREHUNG);
// Anteil eines zweiten Tons (ab Werk Nachbarton, Aurora: --aurora-2) in Prozent: höchstens so viel, dass er den Grund nicht weiter verschiebt als der
// Akzent c mit seinem Anteil (ab Werk der von Aurora), höchstens hoechstens. So bleibt der Akzent die ungünstigste Stelle, für die akzentFlaeche rechnet:
// Die Flecken von Aurora überlappen nie (grundlage.css), im Verlauf liegen zwischen Akzent und Nachbarton nur Mischungen der beiden.
function nachbarAnteil(c, dunkel, ton = akzentNachbar(c), anteil = auroraAnteil(c, dunkel), hoechstens = AURORA_MAX) {
  const grund = AKZENT_BEZUG[dunkel ? "dunkel" : "hell"][0];
  return schimmerAnteil(ton, dunkel, leuchtdichte(farbMix(grund, c, anteil / 100)), hoechstens);
}
// Name des gespeicherten Hintergrunds; ein unbekannter Wert (auch aus dem Objekt-Prototyp) wird still die Vorgabe (Aurora).
const hintergrundName = h => Object.hasOwn(HINTERGRUENDE, h) ? h : HINTERGRUND_VORGABE;
// Stärkster Akzent-Anteil am Grund in Prozent: Aurora --aurora, sonst --schimmer.
const grundAnteil = (c, dunkel, h) => h === "aurora" ? auroraAnteil(c, dunkel) : schimmerAnteil(c, dunkel);
// Ungünstigste Fläche unter Akzent c auf Hintergrund h: Glas über dem Grund mit dem stärksten Akzent-Anteil (Aurora: --aurora, sonst --schimmer), darauf
// --tx-2 mit 14 %, mit und ohne 14 % Akzent; dunkel die hellere, hell die dunklere. Je Farbe gerechnet, damit jede Akzentfarbe ihr Ziel erreicht (Z1).
function akzentFlaeche(c, dunkel, h = HINTERGRUND_VORGABE) {
  const [grund, glas, text2] = AKZENT_BEZUG[dunkel ? "dunkel" : "hell"], anteil = grundAnteil(c, dunkel, h);
  const neutral = farbMix(farbMix(farbMix(grund, c, anteil / 100), "#ffffff", glas), text2, AKZENT_TOENUNG), getoent = farbMix(neutral, c, AKZENT_TOENUNG);
  return (leuchtdichte(getoent) > leuchtdichte(neutral)) === dunkel ? getoent : neutral;
}
// Akzent als Schrift (--acc-fg, F-AK1): 4,6:1 gegen die ungünstigste Fläche des Hintergrunds h; sehr helle Farben hell und sehr dunkle dunkel bekommen feste Ersatzfarben.
function akzentSchrift(c, dunkel = istDunkel(), h = HINTERGRUND_VORGABE) {
  const L = leuchtdichte(c);
  if (!dunkel && L > 0.55) return "#2c2c2e";
  if (dunkel && L < 0.06) return "#e5e5ea";
  return lesbar(c, akzentFlaeche(c, dunkel, h), dunkel ? "#ffffff" : "#000000", AKZENT_ZIEL);
}
// Akzent als Bedienelement (--acc-ui, F-AK2): Fokusring, Rand, Schalter; 3:1 gegen die ungünstigste Fläche des Hintergrunds h, gegen den Seitengrund
// (dunkel) bzw. Weiß (hell) und gegen den Grund an seiner stärksten Akzent-Stelle (der Fokusring steht auch direkt darauf; Graphit hell lag bei 2,98).
function akzentBedien(c, dunkel = istDunkel(), h = HINTERGRUND_VORGABE) {
  const zu = dunkel ? "#ffffff" : "#000000", getoent = farbMix(AKZENT_BEZUG[dunkel ? "dunkel" : "hell"][0], c, grundAnteil(c, dunkel, h) / 100);
  const r = lesbar(lesbar(c, akzentFlaeche(c, dunkel, h), zu, BEDIEN_ZIEL), dunkel ? GRUND_DUNKEL : "#ffffff", zu, BEDIEN_ZIEL);
  return lesbar(r, getoent, zu, BEDIEN_GRUND_ZIEL);
}
// Rand des Hauptknopfs: sehr helle Farben dunkel umrandet; im Dunkeln wie die Fläche (der rohe Akzent wirkte dort wie ein Fehler-Ring), hell der Akzent.
const akzentRand = (c, dunkel) => farbHell(c) ? "color-mix(in srgb, #000 28%, transparent)" : dunkel ? knopfFarbe(c) : c;
// Helle Farben bekommen dunkle Schrift, damit Knöpfe lesbar bleiben.
function schriftAufFarbe(c) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.4 ? "#111318" : "#fff";
}
const weitMq = window.matchMedia(window.DESIGN_WEIT);            // Grenze Handy/Web aus browserpruefung.js (setzt data-design schon vor dem ersten Bild)
const GLAS_VORGABE = "an";                                      // Schalter „Glaseffekt“ ab Werk (ho_glas, nur auf dem Gerät)
const GLAS_WERTE = ["an", "aus"];                               // gültige Werte von ho_glas
// Gültiger Glaswert: „auto“ (bis 29.11.2026) und jeder unbekannte Wert gelten als GLAS_VORGABE, damit die Seite zeigt, was wirkt.
// „Transparenz reduzieren“ des Systems schaltet das Glas im CSS immer ab.
const glasName = g => GLAS_WERTE.includes(g) ? g : GLAS_VORGABE;
// System wechselt Hell/Dunkel: bei „Automatisch“ Farben neu rechnen und die Seite neu zeichnen (wie farbeUmschalten, F-AK3)
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (speicher.l("ho_farbe", FARBE_VORGABE) === "auto") { darstellung(); seitenCacheLeeren(); zeigen(); } });
// Wendet die gespeicherten Einstellungen an: Design (Web oder Handy, nur nach der Fensterbreite), Hell oder Dunkel, Glaseffekt, Hintergrund, Akzentfarbe (CSS-Variablen, Cookie für die Exporte, App-Symbol)
// und den Platz der Schnell-Symbole.
function darstellung() {
  const a = speicher.l("ho_akzent", AKZENT_VORGABE), dunkel = istDunkel();
  document.body.dataset.design = weitMq.matches ? "web" : "handy";
  zeitSpalteAnpassen();
  if (glasName(speicher.l("ho_glas", GLAS_VORGABE)) === "aus") document.documentElement.dataset.glas = "aus"; else document.documentElement.removeAttribute("data-glas");
  const h = hintergrundName(speicher.l("ho_hintergrund", HINTERGRUND_VORGABE));   // Vorgabe ohne Attribut: gilt schon vor dem ersten Zeichnen
  if (h === HINTERGRUND_VORGABE) document.documentElement.removeAttribute("data-hintergrund"); else document.documentElement.dataset.hintergrund = h;
  document.documentElement.dataset.theme = dunkel ? "dark" : "light";   // auch bei „Automatisch“: der Dunkel-Satz steht nur unter data-theme
  const c = akzentFarbe(a);
  document.documentElement.style.setProperty("--acc", c);
  document.documentElement.style.setProperty("--acc-t", schriftAufFarbe(c));
  document.documentElement.style.setProperty("--acc-k", knopfFarbe(c));
  document.documentElement.style.setProperty("--acc-fg", akzentSchrift(c, dunkel, h));
  document.documentElement.style.setProperty("--acc-ui", akzentBedien(c, dunkel, h));
  document.documentElement.style.setProperty("--acc-rand", akzentRand(c, dunkel));
  document.documentElement.style.setProperty("--acc-bg", `color-mix(in srgb, ${c} 14%, var(--card))`);
  document.documentElement.style.setProperty("--schimmer", schimmerAnteil(c, dunkel) + "%");
  document.documentElement.style.setProperty("--acc-2", akzentNachbar(c));
  document.documentElement.style.setProperty("--aurora", auroraAnteil(c, dunkel) + "%");
  document.documentElement.style.setProperty("--aurora-2", nachbarAnteil(c, dunkel) + "%");
  document.documentElement.style.setProperty("--schimmer-2", nachbarAnteil(c, dunkel, akzentNachbar(c), schimmerAnteil(c, dunkel), VERLAUF_MAX[dunkel ? "dunkel" : "hell"]) + "%");
  document.documentElement.style.setProperty("--acc-3", akzentGegen(c));
  document.documentElement.style.setProperty("--aurora-3", nachbarAnteil(c, dunkel, akzentGegen(c)) + "%");
  // Statusleiste in der Grundfarbe, nicht im Akzent; index.html hat je eine für hell und dunkel (media), beide zeigen danach die gewählte
  document.querySelectorAll("meta[name=theme-color]").forEach(m => m.content = dunkel ? GRUND_DUNKEL : GRUND_HELL);
  try { window.ZeiterfassungHuelle?.themaMelden?.(dunkel ? "dunkel" : "hell"); } catch (e) { /* Hülle ohne Themen-Meldung */ }   // Android-Hülle: Symbole der Leisten nach der Wahl in der App
  einstellungKeks("ho_akzent_hex", c.replace("#", ""));      // der Server färbt damit die Exportdateien
  symbolFarbe(c);
  const fk = $("#farb-knopf");
  if (fk) { fk.innerHTML = sym(dunkel ? "sonne" : "mond"); fk.title = dunkel ? "Helle Darstellung" : "Dunkle Darstellung"; fk.setAttribute("aria-label", fk.title); }
}
// Symbolleiste: Hell/Dunkel mit einem Tipp (Wunsch vom 17.11.2026). „Automatisch“ wird dabei zu einer festen Farbe, umstellen geht unter „Einstellungen → Aussehen“.
function istDunkel() { const f = speicher.l("ho_farbe", FARBE_VORGABE); return f === "dunkel" || (f === "auto" && window.matchMedia("(prefers-color-scheme: dark)").matches); }
// Wechselt mit einem Tipp zwischen Hell und Dunkel und zeichnet die Seite neu.
function farbeUmschalten() { speicher.s("ho_farbe", istDunkel() ? "hell" : "dunkel"); darstellung(); seitenCacheLeeren(); zeigen(); }
// App-Symbol (Stoppuhr) auf der Fläche c: Logo, Tab-Symbol und Symbol für den Home-Bildschirm
function symbolSvg(c) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180"><rect width="180" height="180" rx="40" fill="${c}"/><rect x="77" y="26" width="26" height="11" rx="4" fill="#fff"/><rect x="85" y="36" width="10" height="12" fill="#fff"/><circle cx="90" cy="102" r="48" fill="none" stroke="#fff" stroke-width="10"/><path d="M90 102V72" stroke="#fff" stroke-width="10" stroke-linecap="round"/><path d="M90 102l17 12" stroke="#fff" stroke-width="10" stroke-linecap="round"/><path d="M131 61l9-9" stroke="#fff" stroke-width="9" stroke-linecap="round"/></svg>`;
}
// Heller Hintergrund: dünner dunkler Rand um das Symbol.
function symbolRand(svg, c) {
  return farbHell(c) ? svg.replace("</svg>", '<rect x="2" y="2" width="176" height="176" rx="38" fill="none" stroke="#000" stroke-opacity=".3" stroke-width="4"/></svg>') : svg;
}
// Zeichnet das App-Symbol auf der Knopf-Fläche des Akzents (knopfFarbe), die Uhr in der Schrift auf dem Akzent (schriftAufFarbe wie bei Knöpfen), und setzt es
// als Logo, Tab-Symbol und (verzögert, nicht in den Hüllen: touchSymbolPlanen) Symbol für den Home-Bildschirm. Knopf-Fläche statt rohem Akzent: auf hellen Akzenten (etwa Orange) hätte die weiße Uhr sonst unter 3:1.
function symbolFarbe(c) {
  try {
    const url = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(symbolRand(symbolSvg(knopfFarbe(c)).replace(/(["'])#fff\1/g, `$1${schriftAufFarbe(c)}$1`), knopfFarbe(c)));
    const logo = document.querySelector(".marke img"); if (logo) logo.src = url;
    const fav = document.querySelector('link[rel=icon]'); if (fav) fav.href = url;
    touchSymbolPlanen(url);
  } catch (e) {}
}
const OHNE_TOUCH_SYMBOL = ["android", "desktop"];             // Hüllen ohne „Zum Home-Bildschirm“: dort nie ein PNG zeichnen
let touchSymbolUrl = "";
// Plant das PNG-Symbol für „Zum Home-Bildschirm“ (url: SVG des App-Symbols) erst nach dem ersten Zeichnen und bekannter Plattform:
// Das Auslesen des Canvas blockierte im Android-WebView den Start um über 2 s (Befund 02.12.2026). Nur der jüngste Auftrag zeichnet.
function touchSymbolPlanen(url) {
  touchSymbolUrl = url;
  Promise.all([PLATTFORM_DA, ERSTE_SEITE]).then(() => setTimeout(() => {
    if (url === touchSymbolUrl && (FERN || !OHNE_TOUCH_SYMBOL.includes(PLATTFORM))) touchSymbolZeichnen(url);
  }, NACH_ZEICHNEN_MS));
}
// Zeichnet das SVG unter url auf ein 180-px-Canvas und setzt es als Apple-Touch-Symbol (Safari nimmt dort kein SVG).
function touchSymbolZeichnen(url) {
  const img = new Image();
  img.onload = () => {
    try {
      const cv = document.createElement("canvas"); cv.width = cv.height = 180; cv.getContext("2d").drawImage(img, 0, 0, 180, 180);
      const ap = document.querySelector('link[rel=apple-touch-icon]'); if (ap) ap.href = cv.toDataURL("image/png");
    } catch (e) {}
  };
  img.src = url;
}
// ---- Zahlenfeld mit − und + (statt der eckigen Browser-Pfeile); den Feldnamen tragen die Knöpfe erst nach beschriften (stepperBenennen)
const STEPPER_WENIGER = "weniger", STEPPER_MEHR = "mehr";
// HTML eines Zahlenfelds id mit Knöpfen − und + (Schritt schritt, nicht unter min); name: aria-label des Felds, falls es kein <label> hat.
function stepper(id, wert, schritt, min, name = "") {
  return `<span class="stepper"><button type="button" ${kl("schritt", String(id), -(schritt), min)} aria-label="${STEPPER_WENIGER}">−</button><input id="${id}" type="number" inputmode="decimal" step="${schritt}" min="${min}" value="${wert}"${name ? ` aria-label="${esc(name)}"` : ""}><button type="button" ${kl("schritt", String(id), schritt, min)} aria-label="${STEPPER_MEHR}">+</button></span>`;
}
// Ändert ein Zahlenfeld um d (nicht unter min, auf zwei Stellen gerundet) und meldet die Änderung wie eine Eingabe.
function schritt(id, d, min) {
  const e = document.getElementById(id), v = Math.max(min, Math.round(((parseFloat(String(e.value).replace(",", ".")) || 0) + d) * 100) / 100);
  e.value = v; e.dispatchEvent(new Event("input", {bubbles: true}));
}

// Zahl aus dem Feld sel; ein leeres Feld bleibt leer, damit der Dienst das Feld nennt („ganze Zahl“), statt still 0 zu speichern. Komma gilt als Punkt.
const zahlFeld = sel => { const t = String($(sel).value).trim().replace(",", "."); return t === "" || isNaN(+t) ? t : +t; };
// ---- Verschlüsselte Sicherung der Handy-App und der eigenständigen Web-App (HO_PLATTFORM=android|browser; die Web-App auf einem Server hat diese Karte nicht)
const HANDY_ZIEL = {drive: "Google Drive", lokal: "Ordner auf diesem Gerät", browser: "Speicher dieser App im Browser"};
// Zeitpunkt auf Deutsch (TT.MM.JJJJ, hh:mm) oder „noch nie“.
const zeitpunktText = t => t ? new Date(t).toLocaleString("de-DE", {day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit"}) : "noch nie";
const SYNC_GERAET_NEU = "Nach einer Neuinstallation (zum Beispiel der Web-App am iPhone) zählt das Gerät als neues Gerät mit neuer Kennung. Die alte Kennung bleibt hier stehen, bis du sie entfernst.";
const FASSUNG_NAMEN = {desktop: "Windows-App", android: "Android-App", browser: "Web-App", server: "Server (Docker)"};   // auch Synchronisieren, Einstellungen › Geräte und Über die App
const GERAET_ALT = "Gerät mit älterer App-Version";   // Sync-Datei ohne Angaben (App vor dem 01.12.2026)
// Vorgabe-Name eines Geräts „<Fassung> · <Gerät>“ aus den Angaben seiner Sync-Datei (Feld fassung, modell); ohne beide "". Unmaskiert.
const geraetVorgabe = g => [FASSUNG_NAMEN[g.fassung], g.modell].filter(Boolean).join(" · ");
// Name eines Geräts in der Liste: ältere App fest GERAET_ALT, sonst der eigene Name, ohne ihn die Vorgabe, ohne Angaben die Kennung. Unmaskiert.
function geraetName(g) {
  if (g.alt) return GERAET_ALT;
  return g.eigener_name || geraetVorgabe(g) || `Gerät ${g.kurz}`;
}
// Liste der Geräte: zuerst dieses Gerät (eigenes: Feld dieses_geraet der Sync-Antwort, ohne Knopf, mit dem Feld für den eigenen Namen), dann die anderen
// (Name, Fassung und Gerät grob, zuletzt synchronisiert, Kennung kurz, App-Version; seit 01.12.2026 aus der Sync-Datei) mit Knopf zum Entfernen. Alle Werte
// kommen aus der App und werden maskiert; tage: Grenze für „veraltet“ (sync.VERALTET_TAGE, Feld veraltet_tage der Sync-Antwort). Im Demo-Modus ohne Namensfeld und ohne Knopf (der Server lehnt beides ab). Ohne eigenes und andere Geräte: "".
function syncGeraeteHtml(liste, tage, eigenes) {
  if (!liste.length && !eigenes) return "";
  // Je Gerät eine Listenzeile (D30); Knopf darin unter dem Text: Der lange Text des Knopfs ließe bei 375 px neben den Angaben keinen Platz
  const zeile = g => {
    const name = geraetName(g), vorgabe = g.eigener_name && !g.alt ? geraetVorgabe(g) : "";   // mit eigenem Namen steht die Vorgabe (Fassung, Gerät) darunter
    return `<div class="zeile sync-eintrag"><p class="sync-geraet"><b>${esc(name)}</b><br><small>${vorgabe ? esc(vorgabe) + "<br>" : ""}${g.erstellt ? "zuletzt synchronisiert " + esc(zeitpunktText(g.erstellt)) : "Stand unbekannt"}${geraetStandText(g) ? "<br>" + esc(geraetStandText(g)) : ""}<br>Kennung ${esc(g.kurz)}${g.app ? `, Version <span class="geraet-version">${esc(versionText(g.app))}</span>` : ""}${g.abgemeldet ? ", abgemeldet" : ""}${g.veraltet ? `, <b>seit über ${esc(tage)} Tagen nichts Neues: entfernen?</b>` : ""}</small></p>
    ${DEMO?.aktiv ? "" : `<div class="knoepfe"><button type="button" class="gef" ${kl("syncGeraetEntfernen", g.name, name, g.kurz)} aria-label="${esc(name)} (${esc(g.kurz)}) entfernen">Gerät entfernen</button></div>`}</div>`;
  };
  return `<h3 class="unter">Geräte</h3>${DEMO?.aktiv && liste.length ? `<p class="hinweis">${SYNC_BEISPIEL}</p>` : ""}${eigenes ? syncEigenesHtml(eigenes, !DEMO?.aktiv) : ""}${liste.map(zeile).join("")}${liste.length ? `<p class="hinweis">${SYNC_GERAET_NEU}</p>` : ""}`;
}
// Liste „Verbundene Handys“ an der Oberflächen-Freigabe (8794, seit 10.12.2026): Name grob (iPhone, iPad, Android-Handy), seit und zuletzt benutzt,
// je Handy ein Knopf zum Abmelden; ohne Handy ein Hinweis. Alle Werte kommen aus der App und werden maskiert.
function syncHandysHtml(liste) {
  const zeile = h => `<div class="zeile sync-eintrag"><p class="sync-geraet"><b>${esc(h.name)}</b><br><small>verbunden seit ${esc(zeitpunktText(h.seit))}<br>zuletzt benutzt ${esc(zeitpunktText(h.zuletzt))}</small></p>
    <div class="knoepfe"><button type="button" class="gef" ${kl("syncHandyEntfernen", h.id, h.name)} aria-label="${esc(h.name)}, verbunden seit ${esc(zeitpunktText(h.seit))}, abmelden">Handy abmelden</button></div></div>`;
  return `<h3 class="unter">Verbundene Handys</h3>${liste.length ? liste.map(zeile).join("") : `<p class="hinweis">Noch kein Handy verbunden.</p>`}`;
}
// ---- Sync mit anderen Geräten (nur in den lokalen Fassungen: Desktop, Android, iPhone)
// Gründe, warum „Jetzt synchronisieren“ gesperrt ist (UX-Prüfung 05.12.2026: ein blasser Knopf ohne Grund ließ offen, was zu tun ist)
const SYNC_GRUND_ORT = "Erst oben einen Speicherort einrichten.", SYNC_GRUND_PW = "Erst oben das Passwort festlegen.";
const SYNC_GRUND_PW_SICHERUNG = "Erst das oben genannte Passwort festlegen.";   // der Hinweis darüber nennt schon den Weg zur Sicherung
const SYNC_GRUND_FERN = "Das Synchronisieren richtest du an dem Gerät selbst ein, nicht über diesen Zugang.";
// Grund für den gesperrten Knopf „Jetzt synchronisieren“ (sichtbar darunter und per aria-describedby am Knopf); bereit: "". Eingabe: Antwort von GET /abgleich,
// felder = die Karte hat die Passwort-Felder (Windows-App, Server); sonst liegt das Passwort bei der Sicherung. ortKarte = oben steht eine Karte für
// einen Speicherort (fehlt in der Web-App ohne Modul GitHub). Über den Fern-Anschluss lässt sich nichts einrichten.
function syncSperrGrund(s, felder, ortKarte) {
  if (s.fern) return SYNC_GRUND_FERN;
  if (!syncEingerichtet(s)) return ortKarte ? SYNC_GRUND_ORT : `Erst unter ${weg("einstellungen", "module")} das Modul GitHub einschalten.`;
  if (!s.passwort) return felder ? SYNC_GRUND_PW : SYNC_GRUND_PW_SICHERUNG;
  return "";
}
const QR_TAKT = 30000;                                         // ms: so oft lädt die Karte bei offenem QR (8794) neu
let qrTakt = 0;
// Arbeitet die Person gerade in der Karte? Fokus in einem Feld darin, ein geänderter Wert (auch ohne Fokus), ein aufgeklapptes details (außer
// „Anderen Speicherort einrichten“: syncKarte merkt sich, ob es offen ist) oder eine Fehlermeldung; neu zeichnen würde all das verwerfen. Fokus auf einem Knopf zählt nicht (nach „Code anzeigen“ bliebe er sonst dort stehen).
// Ein Hinweis (p.hinweis) zählt nicht: Nach jeder Aktion steht einer da, und nichts leert ihn, der Takt stünde sonst bis zum Verlassen der Seite.
const karteInArbeit = box => (box.contains(document.activeElement) && document.activeElement.matches("input, select, textarea")) || [...box.querySelectorAll("input, textarea")].some(e => e.value !== e.defaultValue)
  || !!box.querySelector("details[open]:not(#sync-andere), [id$=-meldung] .fehler");
// Hält Code und „Verbundene Handys“ aktuell, solange der QR für 8794 offen ist: nach QR_TAKT die Karte neu, nur bei sichtbarer Seite und wenn
// niemand in der Karte arbeitet (karteInArbeit); sonst später noch einmal versuchen. offen = false hält den Zeitgeber an.
function qrTaktStellen(offen) {
  clearTimeout(qrTakt);
  if (!offen) return;
  qrTakt = setTimeout(() => {
    const box = $("#sync-karte");
    if (!box) return;
    if (document.hidden || karteInArbeit(box)) qrTaktStellen(true);
    else syncKarte();
  }, QR_TAKT);
}
// Seite Synchronisieren: die Karte mit Stand, Passwort und „Jetzt synchronisieren“, darunter je Thema eine Karte (Konflikte, Speicherorte,
// GitHub, Koppeln), jede mit eigenem Meldungsfeld; ohne Speicherort stehen dessen Karten (Cloud-Ordner, Server, Im selben Netz, GitHub) vor der Hauptkarte. Felder und Aktionen sind dieselben wie in der einen Karte bis 26.11.2026.
async function syncKarte(stand, hinweis) {
  const box = $("#sync-karte"); if (!box) return;
  let s = mitAblageFehler(stand);
  try { s = mitAblageFehler(s || await api("GET", "/abgleich")); }
  catch (e) { box.innerHTML = `<div class="card"><h2>Mit anderen Geräten synchronisieren</h2>${meldung(e.message)}</div>`; return; }
  if (!$("#sync-karte")) return;
  syncSymbol(s);
  qrTaktStellen(!!s.oberflaeche?.qr);
  if (!SYNC_ALLE && syncFuehren(s)) { syncFuehrungZeigen($("#sync-karte"), s); syncZumGeraet(); return; }   // noch nichts eingerichtet: geführt (M6)
  const l = s.letzter, fern = !!s.fern, desktop = s.plattform === "desktop" && !fern, browser = s.plattform === "browser", server = s.plattform === "server", bereit = syncEingerichtet(s) && s.passwort;
  const lokal = desktop || s.plattform === "android";                // Fassungen mit eigenem Speicherort (Server, dieses Gerät)
  KONFLIKTE = s.konflikte.length;
  const letzter = !l ? "noch nie" : zeitpunktText(l.zeit);   // „fehlgeschlagen“ steht in der Beschriftung: Datum und Wort zusammen sprengten bei 375 px die Zeile
  // Geräteliste: eingerichtet an ihrem Platz, sonst erst nach Passwort und „Jetzt synchronisieren“ (UX-Prüfung 05.12.2026: Einrichtung zuerst)
  const geraete = fern ? "" : syncGeraeteHtml(s.andere_geraete || [], s.veraltet_tage, s.dieses_geraet), grund = bereit ? "" : syncSperrGrund(s, desktop || server, !browser || modulAn("github"));
  // Ohne Speicherort kommt die Einrichtung zuerst: die Karten der Speicherorte stehen dann vor der Hauptkarte. Eingerichtet (U10): oben die Statuszeile,
  // die eingerichteten Speicherorte gleich unter der Hauptkarte, Wege und übrige Speicherorte im Aufklapper „Anderen Speicherort einrichten“
  const orte = syncOrte(s, desktop, lokal, fern), vorn = !syncEingerichtet(s), status = !vorn && !fern;
  syncStatusStand = status ? s : null;
  syncStatusGeraeteAlt = status && syncGeraeteAlt(s);
  const wege = wegeHtml(PERSON ? "anmeldedienst" : fern ? "fern" : browser && NETZ ? "netz" : s.plattform, browser && NETZ), andereOffen = !!$("#sync-andere")?.open;
  // Rückmeldungen von „Jetzt synchronisieren“ stehen gleich unter dem Knopf: eingerichtet in der Statuszeile oben, sonst am Ende der Karte
  const meldungen = `<div id="sync-meldung" role="status">${lokalesNetzHinweisZeigen(s) ? lokalesNetzHinweis() : ""}${hinweis ? `<p class="hinweis">${esc(hinweis)}</p>` : ""}</div>`;
  const aktiv = orte.filter(o => o[0]).map(o => o[1]).join(""), andere = orte.filter(o => !o[0]).map(o => o[1]).join("");
  $("#sync-karte").innerHTML = `${vorn ? aktiv + andere : ""}<div class="card"><h2>Mit anderen Geräten synchronisieren</h2>
      ${status ? syncStatusHtml(s, bereit) + meldungen : wege}
      ${fern ? "" : server ? `<p class="hinweis">Handy und Windows-App legen ihre Einträge verschlüsselt hier ab. Mit dem Passwort synchronisiert auch diese Seite selbst und zeigt dann denselben Stand wie die Geräte.</p>
      ${window.isSecureContext ? `<div class="zeile"><span>Web-App fürs Handy (läuft auch ohne Verbindung)</span><a class="btn" href="mobil/">Öffnen</a></div>`
        : `<p class="hinweis"><b>Web-App fürs Handy:</b> Sie braucht eine https-Adresse, der das Handy vertraut. Diese Seite ist über http geöffnet (zum Beispiel mit IP und Port). So geht es trotzdem: am iPhone diese Seite hier benutzen (mit Verbindung, auch über VPN) und zum Home-Bildschirm hinzufügen. Die Android-App und die Windows-App synchronisieren auch über IP und Port und laufen ohne Verbindung weiter.</p>`}` : browser && NETZ ? `<p class="hinweis">Diese App synchronisiert von selbst mit dem Server, von dem sie kommt: beim Öffnen, beim Zurückkehren in die App, alle 10 Minuten, sobald ein anderes Gerät etwas Neues hat (geöffnet nach wenigen Sekunden; nach Kommen, Pause oder Gehen erst, wenn Rückgängig vorbei ist), vor dem Sperren des Handys und mit „Jetzt synchronisieren“. Ohne Verbindung arbeitest du normal weiter, die App synchronisiert es später.</p>` : browser ? `<p class="hinweis">Hält dieses Gerät und deine anderen Geräte auf demselben Stand. Die Web-App kann nicht selbst in einen Cloud-Ordner schreiben. Deshalb tauschst du die verschlüsselten Sync-Dateien von Hand aus:</p>
      <ol class="hinweis"><li>„Jetzt synchronisieren“ wählen, dann „Meine Sync-Datei speichern“ und die Datei in den Sync-Ordner der anderen Geräte legen (zum Beispiel in iCloud Drive; eine ältere Datei ersetzen).</li>
      <li>Aus demselben Ordner die Datei des anderen Geräts wählen („Datei eines anderen Geräts einlesen“).</li></ol>` : `<p class="hinweis">Hält deine Geräte auf demselben Stand: Jedes Gerät legt seine Einträge verschlüsselt am gemeinsamen Speicherort ab (Cloud-Ordner, eigener Server oder GitHub) und liest die der anderen.</p>
      <div class="zeile"><span>Ordner</span><b>${s.ziel.eingerichtet ? esc(HANDY_ZIEL[s.ziel.art]) : "nicht eingerichtet"}</b></div>`}
      ${status ? "" : `<div class="zeile"><span>Geräte beim Synchronisieren<br><small>dieses mitgezählt${s.geraete_weg ? `, ${anzahlText(s.geraete_weg, "ein Gerät hat", "Geräte haben")} sich abgemeldet` : ""}</small></span><b>${s.geraete_aktiv}</b></div>`}
      ${bereit && !fern ? syncGesundheitHtml(s.andere_geraete || []) + geraete : ""}
      ${status ? "" : `<div class="zeile"><span class="bez">Zuletzt synchronisiert${l ? `<small>${syncLaufText(l)}</small>` : ""}</span><b>${esc(letzter)}</b></div>`}
      ${l && !l.ok ? meldung(l.fehler) : ""}
      ${s.fehler_text ? meldung(s.fehler_text) : ""}
      ${s.ablage_anmeldung ? `<div class="knoepfe"><a class="btn prim" href="${ANMELDE_SEITE}">Anmelden</a></div>` : ""}
      ${l && l.uebersprungen ? `<p class="hinweis" id="sync-uebersprungen">${uebersprungenText(l.uebersprungen)}</p>` : ""}
      ${!l && !fern ? `<p class="hinweis"><b>Vor dem ersten Synchronisieren:</b> Einträge, die nur auf einem Gerät stehen, kommen ohne Rückfrage auf alle anderen. Gefragt wirst du nur, wenn derselbe Tag auf zwei Geräten verschieden ist. Deshalb vorher auf jedem Gerät nachsehen, ob dort nur echte Einträge stehen.</p>` : ""}
      ${l && l.gesperrt ? `<p class="hinweis"><b>Ein anderes Gerät wartet:</b> Um seine Einträge zu lesen, hier einmal das Passwort eingeben (dasselbe wie dort).</p>` : ""}
      ${fern ? "" : s.passwort ? `${pwForm(`<label for="sync-pw">Passwort (nur nötig, wenn ein neues Gerät dazukommt)</label><input type="password" id="sync-pw" autocomplete="current-password">`)}${desktop || server ? `
      <details class="auf"><summary>Passwort neu festlegen (auch wenn das alte vergessen ist)</summary>
      <p class="hinweis">Das neue Passwort gilt ab sofort fürs Synchronisieren und für neue Sicherungen. Danach auf jedem anderen Gerät dasselbe neue Passwort festlegen. Ältere Sicherungen öffnet weiter nur das alte Passwort. Deine Einträge bleiben unberührt.</p>
      ${pwForm(`<label for="sync-pw1">Neues Passwort (mindestens ${SYNC_PASSWORT_MIN} Zeichen)</label><input type="password" id="sync-pw1" autocomplete="current-password">`)}
      ${pwForm(`<label for="sync-pw2">Neues Passwort wiederholen</label><input type="password" id="sync-pw2" autocomplete="current-password">`)}
      <div class="knoepfe"><button ${kl("syncPasswort")}>Neues Passwort festlegen</button></div></details>` : ""}` : desktop || server ? `${pwForm(`<label for="sync-pw1">Passwort für Synchronisieren und Sicherung (mindestens ${SYNC_PASSWORT_MIN} Zeichen, auf allen Geräten dasselbe)</label><input type="password" id="sync-pw1" autocomplete="current-password">`)}
      ${pwForm(`<label for="sync-pw2">Passwort wiederholen</label><input type="password" id="sync-pw2" autocomplete="current-password">`)}
      <div class="knoepfe"><button ${kl("syncPasswort")}>Passwort festlegen</button></div>
      <p class="hinweis"><b>Ohne dieses Passwort sind die ${server ? "Dateien am Speicherort" : "Dateien im Cloud-Ordner"} nicht lesbar.</b> Es wird nirgends gespeichert. Ein vergessenes Passwort kann niemand auslesen. Du kannst aber jederzeit ein neues festlegen; ältere Sicherungen öffnet weiter nur das alte.</p>` : `<p class="hinweis">Erst unter ${esc(weg("sicherung"))}, Kachel „Sichern“, Abschnitt „Passwort der Sicherung“, ein Passwort festlegen. Auf allen Geräten dasselbe Passwort verwenden.</p>`}
      ${fern ? "" : `<div class="zeile"><span>Automatisch synchronisieren<br><small>nach jeder Änderung, beim Öffnen und alle 10 Minuten${!browser || NETZ ? "; die offene Seite zeigt Neues von anderen Geräten sofort (Rückfall: alle 90 Sekunden)" : ""}${browser ? ", solange die App offen ist. Aus: nur mit „Jetzt synchronisieren“" : ""}</small></span><input type="checkbox" ${(browser ? autoLokal() : s.auto) ? "checked" : ""}${bereit || browser ? "" : " disabled"} data-wechsel="syncAuto" aria-label="Automatisch synchronisieren"></div>`}
      ${status && !(browser && bereit) ? "" : `<div class="knoepfe">${status ? "" : syncJetztKnopf(bereit)}
        ${browser && bereit && l && l.ok ? `<a class="btn" href="api/abgleich/datei">Meine Sync-Datei speichern</a>` : ""}
        ${browser && bereit ? `<button type="button" ${kl("syncDateiWaehlen")}>Datei eines anderen Geräts einlesen</button><input type="file" id="sync-datei" accept=".zsich,application/octet-stream" hidden data-wechsel="syncEinlesen">` : ""}</div>`}
      ${grund ? `<p class="hinweis" id="sync-grund">${esc(grund)}</p>` : ""}${bereit ? "" : geraete}
      ${status ? "" : meldungen}</div>
    ${vorn ? "" : aktiv}${syncKonflikteKarte(s)}${status && (wege || andere) ? `<details class="auf sync-andere" id="sync-andere"${andereOffen ? " open" : ""}><summary>${SYNC_ANDERE}</summary>${wege ? `<div class="sync-wege">${wege}</div>` : ""}${andere}</details>` : vorn ? "" : andere}
    ${server || browser || fern || !modulAn("koppeln") ? "" : syncKoppelnKarte(s)}`;
  beschriften($("#sync-karte")); syncZumGeraet();
}
const PW_KONTO = "Zeiterfassung";                                // Name im versteckten Benutzerfeld von pwForm, unter dem der Passwort-Manager das Passwort ablegt
// Passwortfelder stehen in einem Formular: Chrome meldet sie sonst („Password field is not contained in a form“), Passwort-Manager ordnen sie schlechter zu.
// Abgeschickt wird es nie (anlauf.js fängt submit ab); Knöpfe stehen außerhalb, sonst klickte Enter den ersten. konto: verstecktes Benutzerfeld PW_KONTO,
// dem der Passwort-Manager das Passwort zuordnet (false, wenn inhalt ein eigenes Benutzerfeld hat oder kein Sync-Passwort ist: ein GitHub-Token
// unter PW_KONTO überschriebe das gespeicherte Sync-Passwort). Nie autocomplete new-password: Safari setzte
// dann ein zufälliges Passwort ein, das auf den anderen Geräten niemand kennt (test_webapp). Je Formular nur ein Passwortfeld: Passwort und
// Wiederholung in einem Formular sind das Muster einer Neuanmeldung, das Safari ebenso deuten könnte (Vorsicht, nicht gemessen).
const pwForm = (inhalt, konto = true) => `<form class="pw-form">${konto ? `<input type="text" autocomplete="username" value="${PW_KONTO}" aria-label="Konto" hidden readonly>` : ""}${inhalt}</form>`;
// Einzahl- oder Mehrzahl-Text zu einer Anzahl („ein Gerät“, „3 Geräte“).
const anzahlText = (n, eins, viele) => n === 1 ? eins : `${n} ${viele}`;
// Karte „Konflikte“: je Konflikt zwei Wahlknöpfe (der neuere Eintrag hervorgehoben), dazu „Alle auf einmal“; ohne Konflikt ein Satz.
function syncKonflikteKarte(s) {
  // Knopf für eine Seite („hier“ oder „dort“) eines Konflikts; der neuere Eintrag ist hervorgehoben.
  const seite = (k, wo, name) => `<button type="button" class="${k.neuer === wo ? "prim" : ""}" ${kl("syncWahl", k.art, k.schluessel, wo)}>${name}: ${esc(k[wo].text)}<br><small>${k[wo].zeit ? "geändert " + esc(zeitpunktText(k[wo].zeit)) : "ohne Zeitangabe"}${k.neuer === wo ? " · neuer" : ""}</small></button>`;
  const konflikte = s.konflikte.map(k => `<div class="konflikt"><b>${esc(k.titel)}</b><div class="knoepfe">${seite(k, "hier", "Dieses Gerät")}${seite(k, "dort", "Anderes Gerät")}</div></div>`).join("");
  return `<div class="card"><h2>Konflikte${s.konflikte.length ? ` (${s.konflikte.length})` : ""}</h2>
      ${konflikte ? `<p class="hinweis">Diese Einträge wurden auf zwei Geräten verschieden geändert. Bis du entscheidest, gilt hier der Eintrag dieses Geräts. Die App überschreibt nichts von selbst.</p>${konflikte}
      <p class="hinweis" id="sync-alle">Alle auf einmal</p><div class="knoepfe" role="group" aria-labelledby="sync-alle"><button ${kl("syncAlle", "hier")}>Überall dieses Gerät</button><button ${kl("syncAlle", "dort")}>Überall das andere Gerät</button></div>` : `<p class="hinweis">Keine. Wird derselbe Tag auf zwei Geräten verschieden geändert, erscheint er hier, und du entscheidest, welcher Eintrag gilt.</p>`}
      <div id="sync-k-meldung" role="status"></div></div>`;
}
// Speicherorte dieser Fassung als [eingerichtet, Karte]: Cloud-Ordner (Windows), eigener Server und „Im selben Netz“ (Windows, Android), GitHub (Modul).
function syncOrte(s, desktop, lokal, fern) {
  return [desktop && [!!s.ordner, syncOrdnerKarte(s)], lokal && [!!s.server, syncServerKarte(s)], lokal && [!!(s.freigabe || s.oberflaeche), syncNetzKarte(s, desktop)],
    !fern && modulAn("github") && !(s.plattform === "browser" && NETZ && !s.github) && [!!s.github, syncGithubKarte(s)]].filter(Boolean);
}
const SYNC_ANDERE = "Anderen Speicherort einrichten";
// Ampel der Statuszeile (U10): Lage (zugleich Klasse) zu [Zeichen, Wort]; nie nur die Farbe
const SYNC_AMPEL = {ok: ["✓", "Alles auf dem Stand"], alt: ["!", "Länger nicht synchronisiert"], wartet: ["!", "Wartet auf den nächsten Sync"], rot: ["!", "Bitte prüfen"], offen: ["–", "Noch nicht synchronisiert"],
  geraete: ["!", "Synchronisiert, aber nicht alle Geräte auf dem Stand"]};
const SYNC_TAG_MS = 864e5;                                       // ein Kalendertag zwischen zwei UTC-Mitternächten
const SYNC_TAG_MIN = 24 * 60;                                      // ab einem Tag nennt „zuletzt“ das Datum statt „vor … Std.“
// Ist am Sync etwas zu tun (Fehler, Passwort nötig, Konflikt, Anmeldung, ein Ziel gescheitert)? Gleiche Regel für Wolke und Statuszeile.
function syncRot(s) {
  const l = s.letzter;
  return !!(l && (!l.ok || l.gesperrt)) || s.konflikte.length > 0 || !!s.server_anmeldung?.fehler || !!s.fehler_ziele?.length;
}
// Zeitpunkt t als „gerade eben“, „vor 5 Min.“, „vor 3 Std.“, ab einem Tag „am TT.MM.JJJJ, hh:mm“ (eine nachgehende Uhr ergibt nie eine negative Zahl).
function syncVorText(t) {
  const min = Math.max(0, Math.floor((Date.now() - new Date(t)) / 60000));
  return min < 1 ? "gerade eben" : min < 60 ? `vor ${min} Min.` : min < SYNC_TAG_MIN ? `vor ${Math.floor(min / 60)} Std.` : `am ${zeitpunktText(t)}`;
}
// Kalendertage seit dem Datum des Zeitpunkts t wie zutun (Datum vorn im Text gegen heute nach der Uhr des Geräts); unlesbar NaN, also nie „alt“.
function syncTageSeit(t, jetzt = new Date()) {
  return Math.round((Date.UTC(jetzt.getFullYear(), jetzt.getMonth(), jetzt.getDate()) - Date.parse(String(t).slice(0, 10))) / SYNC_TAG_MS);
}
// Lage der Ampel: rot vor offen vor alt (letzter Erfolg ab der Grenze alt_tage von „Zu tun“) vor wartet (gelbe Wolke, syncWartet) vor geraete vor ok. geraete: „Stand der Geräte“
// darunter ist gelb (geraeteAlt, syncGeraeteAlt); sonst stünde oben grün „Alles auf dem Stand“ über einem gelben Gerät (Abnahme 16.12.2026).
function syncLage(s, geraeteAlt) {
  const l = s.letzter;
  return syncRot(s) ? "rot" : !l ? "offen" : syncTageSeit(l.zeit) >= s.alt_tage ? "alt" : syncWartet(l, syncAutoAn(s), Date.now(), SICHTBAR_SEIT) ? "wartet" : geraeteAlt ? "geraete" : "ok";
}
// Ist „Stand der Geräte“ gelb (steht nur mit Passwort auf der Seite)? Nur beim Zeichnen der Seite gerechnet: standLage gehört zu seiten/sync.js.
const syncGeraeteAlt = s => !!s.passwort && standLage(s.andere_geraete || []) === "alt";
// Die Datei eines anderen Geräts blieb zu (eigenes Salz je Gerät): ohne dieses Passwort kommen seine Einträge nie an (Abnahme 16.12.2026)
const SYNC_WARTET = "Ein anderes Gerät wartet: Gib hier einmal das Sync-Passwort ein (dasselbe wie dort), dann kommen seine Einträge.";
const SYNC_NICHT = "Nicht synchronisiert:";                       // vor dem Grund eines gescheiterten Laufs
// Ergebnis eines Laufs: wie viele Geräte gelesen und Änderungen übernommen, ob ein Gerät auf das Passwort wartet, sonst „fehlgeschlagen“.
const syncLaufText = l => l.ok ? `${anzahlText(l.geraete, "ein anderes Gerät", "andere Geräte")} gelesen, ${anzahlText(l.uebernommen, "eine Änderung", "Änderungen")} übernommen${l.gesperrt ? `, ${anzahlText(Number(l.gesperrt), "ein Gerät wartet", "Geräte warten")} auf das Passwort` : ""}` : "fehlgeschlagen";
// Meldung nach „Jetzt synchronisieren“ und im ersten Lauf der Führung aus dem Ergebnis l (letzter der Sync-Antwort): bei Fehlschlag der Grund,
// bei gesperrter Datei eines anderen Geräts SYNC_WARTET, sonst Erfolg mit Zahl oder „Nichts Neues.“. Nie fest „Synchronisiert.“: das stand sonst unter „fehlgeschlagen“.
function syncErgebnisText(l) {
  if (!l) return "Synchronisiert.";
  if (!l.ok) return SYNC_NICHT + " " + l.fehler;                  // Text, kein HTML: die Aufrufer maskieren
  if (l.gesperrt) return SYNC_WARTET;
  const n = Number(l.uebernommen) || 0;
  return `Synchronisiert. ${n ? anzahlText(n, "Eine Änderung", "Änderungen") + " übernommen." : "Nichts Neues."}`;
}
// Zeile unter dem Wort der Statuszeile: „zuletzt …“, Zahl der Geräte, abgemeldete Geräte, Ergebnis des letzten Laufs.
const syncStatusTeile = s => [s.letzter ? `zuletzt ${syncVorText(s.letzter.zeit)}` : "", anzahl(s.geraete_aktiv, "Gerät", "Geräte"),
  s.geraete_weg ? `${anzahlText(s.geraete_weg, "ein Gerät hat", "Geräte haben")} sich abgemeldet` : "", s.letzter ? syncLaufText(s.letzter) : ""].filter(Boolean).join(" · ");
const SYNC_STATUS_TAKT = 60000;                                    // „zuletzt vor … Min.“ folgt bei offener Seite der Uhr; die Karte zeichnet nur der Sync neu
let syncStatusStand = null;                                         // Antwort von GET /abgleich der zuletzt gezeichneten Statuszeile
let syncStatusGeraeteAlt = false;                                   // syncGeraeteAlt dazu, beim Zeichnen gemerkt (der Minutentakt erreicht seiten/sync.js nicht)
// Minutentakt: setzt die Zeile „zuletzt …“ und, wenn sich die Lage ändert (etwa „wartet“ wie die Wolke), Ampel und Wort neu
// (className/textContent, nur bei Änderung), nicht bei verborgener App und ohne Statuszeile.
function syncStatusLaufend() {
  const zeile = syncStatusStand && !document.hidden && $("#sync-status small");
  if (!zeile) return;
  const text = syncStatusTeile(syncStatusStand);
  if (zeile.textContent !== text) zeile.textContent = text;
  const ampel = $("#sync-status .sync-ampel"), wort = $("#sync-status b"), lage = syncLage(syncStatusStand, syncStatusGeraeteAlt);
  if (!ampel || !wort || ampel.classList.contains(lage)) return;
  ampel.className = "sync-ampel " + lage;
  [ampel.textContent, wort.textContent] = SYNC_AMPEL[lage];
}
// Knopf „Jetzt synchronisieren“; ohne Passwort gesperrt mit Verweis auf den Grund.
const syncJetztKnopf = bereit => `<button class="prim" ${kl("syncJetzt")}${bereit ? "" : ' disabled aria-describedby="sync-grund"'}>Jetzt synchronisieren</button>`;
// Statuszeile oben in der Hauptkarte (eingerichtet): Ampel mit Zeichen und Wort, wann zuletzt, Zahl der Geräte, „Jetzt synchronisieren“.
function syncStatusHtml(s, bereit) {
  const lage = syncLage(s, syncGeraeteAlt(s)), [zeichen, wort] = SYNC_AMPEL[lage], teile = syncStatusTeile(s);
  return `<div class="sync-status" id="sync-status"><p class="sync-stand"><span class="sync-ampel ${esc(lage)}" aria-hidden="true">${zeichen}</span><span><b>${wort}</b><small>${esc(teile)}</small></span></p>
      <div class="knoepfe">${syncJetztKnopf(bereit)}</div></div>`;
}
// Karte „Cloud-Ordner“ (Desktop): Pfad des Ordners, den alle Geräte sehen.
function syncOrdnerKarte(s) {
  return `<div class="card"><h2>Cloud-Ordner</h2>
      <label for="sync-ordner">Ganzer Pfad</label><input type="text" id="sync-ordner" autocomplete="off" spellcheck="false" value="${esc(s.ordner || "")}">
      <p class="hinweis">Zum Beispiel der Ordner „Zeiterfassung“ in iCloud Drive oder Google Drive.</p>
      <div id="sync-ordner-meldung" role="status"></div><div class="knoepfe"><button class="prim" ${kl("syncOrdner")}>Ordner speichern</button></div></div>`;
}
// Android ab Version 17 (Zielstufe 37): Ohne das Recht „Geräte in der Nähe“ sperrt Android das eigene Netz, ausgehend und eingehend
// (eigener Server, Koppeln, „Dieses Gerät als Speicherort“). Die Hülle fragt erst, wenn die Person einen dieser Wege nutzt; GitHub und Cloud-Ordner brauchen es nicht.
const LOKALES_NETZ_FEHLT = "Ohne das Recht „Geräte in der Nähe“ erreicht die App deinen Server und deine Geräte im eigenen Netz nicht. Erlaube es hier oder in den Einstellungen der App unter Berechtigungen.";
let lokalesNetzWartet = [];        // Abschlüsse der offenen Frage nach dem Recht (eine Frage für alle); die Hülle antwortet mit lokalesNetzAntwort
// Hauptkarte: Hinweis auf das fehlende Recht bei der Freigabe, bei einem Server im eigenen Netz und solange der letzte Lauf zum Server scheiterte.
// Der letzte Fall fängt Split-DNS ab: Ein öffentlicher Name kann zu Hause auf eine private Adresse zeigen, dann sperrt Android 17 trotzdem.
// Maßgeblich ist der Stand des Server-Ziels (fehler_ziele, Ziel netz), nicht der letzte Lauf über alle Ziele: ein Fehler bei GitHub braucht das Recht nicht.
function lokalesNetzHinweisZeigen(s) {
  return !!(s.freigabe || s.server && (adresseImEigenenNetz(s.server) || (s.fehler_ziele || []).some(z => z.ziel === "netz"))) && lokalesNetzFehlt();
}
// true, wenn die Hülle meldet, dass das Recht fehlt; ohne Hülle (Web, Windows) oder mit einer Hülle ohne diesen Weg nie.
function lokalesNetzFehlt() {
  const huelle = window.ZeiterfassungHuelle;
  try { return !!huelle?.lokalesNetzFrei && !huelle.lokalesNetzFrei(); } catch (e) { return false; }
}
// Sorgt für das Recht: sofort true, wenn es da ist oder diese Fassung es nicht braucht, sonst fragt die Hülle und die Antwort der Person entscheidet.
// Läuft schon eine Frage, wartet ein zweiter Aufruf auf dieselbe Antwort (die Hülle fragt nur einmal).
function lokalesNetzSichern() {
  if (!lokalesNetzFehlt()) return Promise.resolve(true);
  return new Promise(fertig => { if (lokalesNetzWartet.push(fertig) === 1) window.ZeiterfassungHuelle.lokalesNetzFragen(); });
}
// Antwort der Hülle (MainActivity.lokalesNetzMelden): schließt die offene Frage ab; nur ein Wahrheitswert.
function lokalesNetzAntwort(erteilt) {
  const alle = lokalesNetzWartet;
  lokalesNetzWartet = [];
  alle.forEach(fertig => fertig(erteilt === true));
}
// Meldung mit Knopf „Erlauben“ (fragt noch einmal, sonst die Einstellungen der App).
function lokalesNetzHinweis() {
  return `<div class="lokales-netz">${meldung(LOKALES_NETZ_FEHLT)}<div class="knoepfe"><button type="button" ${kl("lokalesNetzErlauben")}>Erlauben</button></div></div>`;
}
// Nimmt die Hinweise zum Recht aus der Seite, ohne die Karte neu zu zeichnen (getippte Eingaben bleiben stehen).
function lokalesNetzHinweiseWeg() { document.querySelectorAll(".lokales-netz").forEach(e => e.remove()); }
// Zurück in der App (etwa aus den Einstellungen): Ist das Recht jetzt da, verschwinden die Hinweise.
function lokalesNetzPruefen() { if (!document.hidden && !lokalesNetzFehlt()) lokalesNetzHinweiseWeg(); }

// ---- Genaue Alarme der Android-App (27.12.2026): Ohne „Alarme und Erinnerungen“ kommt „Gehen vergessen?“ bei tief schlafendem Gerät später. Nur die Hülle
// kennt das Recht; die App fragt nie von selbst, der Hinweis steht nur in den Einstellungen der Erinnerung.
const ALARM_RECHT_HINWEIS = "Damit die Erinnerung auch bei schlafendem Handy pünktlich kommt, erlaube der Zeiterfassung „Alarme und Erinnerungen“. Ohne die Erlaubnis kommt sie später.";
const ALARM_RECHT_KNOPF = "Pünktlich erinnern erlauben";
// Fehlt der Android-App das Recht? Windows, Server, Browser und Android vor 12 haben die Brücke oder die Frage nicht (dann nie ein Hinweis).
function alarmRechtFehlt() { return window.ZeiterfassungHuelle?.alarmRechtFehlt?.() === true; }
// Hinweis mit Knopf, solange das Recht fehlt; leer, wo es nicht gilt.
function alarmRechtHinweis() {
  if (!alarmRechtFehlt()) return "";
  return `<div class="alarm-recht"><p class="hinweis">${ALARM_RECHT_HINWEIS}</p><div class="knoepfe"><button type="button" ${kl("alarmRechtOeffnen")}>${ALARM_RECHT_KNOPF}</button></div></div>`;
}
// Öffnet die Systemseite „Alarme und Erinnerungen“ der eigenen App (Brücke der Hülle).
function alarmRechtOeffnen() { window.ZeiterfassungHuelle?.alarmRechtOeffnen?.(); }
// Zurück in der App (aus der Systemseite): Ist das Recht jetzt da, verschwindet der Hinweis, ohne die Seite neu zu zeichnen.
function alarmRechtPruefen() { if (!document.hidden && !alarmRechtFehlt()) document.querySelectorAll(".alarm-recht").forEach(e => e.remove()); }

// ---- Selbst-Update der Android-App (Schnittstelle U, A6): Ohne „Unbekannte Apps installieren“ installiert die Hülle nie, darum ein Hinweis mit Weg dorthin.
const UPDATE_ERLAUBNIS_FEHLT = "Für automatische Updates einmal „Unbekannte Apps installieren“ für die Zeiterfassung erlauben.";
const UPDATE_SEITE = "#/einstellungen/ueber";   // dort steht die Karte „Neue Version“ mit dem Fehler des letzten Versuchs (U11, 09.12.2026)
const UPDATE_NICHT_INSTALLIERT = "Update nicht installiert. Mehr unter";   // danach weg() zu „Über die App“
// Fehlt der Android-App die Erlaubnis? Nur die Hülle kennt updateErlaubt; Windows, Server und Browser haben sie nicht (dann nie ein Hinweis).
function updateErlaubnisFehlt() { return window.ZeiterfassungHuelle?.updateErlaubt?.() === false; }
// Hinweis mit Knopf „Einstellung öffnen“, solange die Erlaubnis fehlt; u: Antwort von GET /api/update. Bei art "link" oder mit
// „Updates automatisch installieren“ aus installiert die App nie selbst, dann kein Hinweis.
function updateErlaubnisHinweis(u) {
  if (u?.art === "link" || u?.auto === false || !updateErlaubnisFehlt()) return "";
  // ohne Hülle um die Knöpfe: als direktes Kind der Karte bekommen sie den Abstand zum Kartenrand (.card>.knoepfe)
  return `<p class="hinweis update-erlaubnis">${UPDATE_ERLAUBNIS_FEHLT}</p><div class="knoepfe update-erlaubnis"><button type="button" ${kl("updateErlaubnisOeffnen")}>Einstellung öffnen</button></div>`;
}
// Öffnet die Systemeinstellung „Unbekannte Apps installieren“ für die eigene App (Brücke der Hülle).
function updateErlaubnisOeffnen() { window.ZeiterfassungHuelle?.updateErlaubnisOeffnen?.(); }
// Zurück in der App (etwa aus der Systemeinstellung): Ist die Erlaubnis jetzt da, verschwinden die Hinweise, ohne die Seite neu zu zeichnen.
function updateErlaubnisPruefen() { if (!document.hidden && !updateErlaubnisFehlt()) document.querySelectorAll(".update-erlaubnis").forEach(e => e.remove()); }
// Rückruf der Hülle nach jedem Installationsergebnis (nur ein Wahrheitswert, nie ein Text von Android): Auf „Über die App“ neu zeichnen
// (lädt GET /api/update und zeigt dessen Feld fehler), sonst bei einem Fehlschlag ein kurzer Hinweis dorthin.
function updateAntwort(ok) {
  if (location.hash.startsWith(UPDATE_SEITE)) zeigen();
  else if (ok !== true) toast(`${UPDATE_NICHT_INSTALLIERT} ${weg("einstellungen", "ueber")}.`);
}
// Öffnet die Einstellungen dieser App; Android fragt nach zweimal Ablehnen nicht mehr selbst.
function lokalesNetzEinstellungen() { window.ZeiterfassungHuelle?.einstellungenOeffnen?.(); }
// Knopf „Erlauben“: fragt nach dem Recht; erteilt verschwinden nur die Hinweise (getippte Eingaben bleiben stehen), sonst öffnen die Einstellungen der App.
async function lokalesNetzErlauben() {
  if (await lokalesNetzSichern()) { lokalesNetzHinweiseWeg(); return; }
  lokalesNetzEinstellungen();
}
// Karte „Eigener Server als Speicherort“ (Desktop, Android): Adresse, Anmeldung mit Benutzername oder E-Mail und Passwort (das Passwort behält die App nicht), Abmelden.
function syncServerKarte(s) {
  const anm = s.server_anmeldung || {};
  return `<div class="card"><h2>Eigener Server als Speicherort</h2>
      <label for="sync-server">Adresse des Servers</label><input type="url" id="sync-server" autocomplete="off" spellcheck="false" placeholder="Adresse wie im Browser" value="${esc(s.server || "")}">
      <p class="hinweis">Optional: Adresse der Zeiterfassung im Heimnetz, so wie im Browser. Geht auch mit IP und Port, auch über VPN.</p>
      ${pwForm(`<label for="sync-s-benutzer">Benutzername oder E-Mail (nur bei einem Server mit Anmeldung)</label><input type="text" id="sync-s-benutzer" autocomplete="username" autocapitalize="none" spellcheck="false">
      <label for="sync-s-passwort">Passwort beim Server (wird nicht gespeichert)</label><input type="password" id="sync-s-passwort" autocomplete="current-password">`, false)}
      ${anm.fehler ? meldung(SERVER_ANMELDUNG_FEHLER[anm.fehler] || SERVER_ANMELDUNG_FEHLER.anmeldung) : ""}
      <div id="sync-srv-meldung" role="status"></div><div class="knoepfe"><button class="prim" ${kl("syncServer")}>Adresse speichern</button></div>
      ${anm.angemeldet ? `<div class="zeile"><span>Beim Server angemeldet als Gerät<br><small>${esc(anm.geraet)}</small></span><button type="button" ${kl("syncServerAbmelden")}>Abmelden</button></div>` : ""}</div>`;
}
// Karte „Im selben Netz“ (Desktop, Android): dieses Gerät als Speicherort für die anderen; am Desktop dazu das Bedienen vom iPhone oder iPad.
function syncNetzKarte(s, desktop) {
  return `<div class="card"><h2>Im selben Netz</h2>
      <div class="zeile"><span>Dieses Gerät als Speicherort<br><small>ohne eigenen Server und ohne Cloud: Die anderen Geräte im selben WLAN oder VPN synchronisieren direkt mit diesem, solange die App hier läuft</small></span><input type="checkbox" ${s.freigabe ? "checked" : ""} data-wechsel="syncFreigabe" aria-label="Dieses Gerät als Speicherort"></div>
      ${s.freigabe_pausiert && !s.netz_frage ? `<p class="hinweis">${SYNC_PAUSIERT}</p>` : ""}
      ${s.netz_frage ? `<p class="hinweis"><b>Ist das dein Heimnetz?</b> ${SYNC_NETZ_FRAGE}</p><div class="knoepfe"><button type="button" ${kl("syncNetzBestaetigen")}>Ja, mein Heimnetz</button></div>` : ""}
      ${s.freigabe ? `<p class="hinweis">Auf den anderen Geräten unter „Eigener Server als Speicherort“ eintragen: <b>${s.freigabe_adressen.map(esc).join("</b> oder <b>") || "die IP-Adresse dieses Geräts mit :8793"}</b> (die IP, kein Gerätename). Erreichbar sind nur die verschlüsselten Sync-Dateien, nicht die App. ${SYNC_IM_NETZ} Fragt Windows nach dem Netzzugriff: für private Netze erlauben.</p>` : ""}
      ${desktop ? `<div class="zeile"><span>Diese Zeiterfassung am iPhone oder iPad bedienen<br><small>ohne Server und ohne Synchronisieren: Das Handy öffnet im selben WLAN oder VPN die Oberfläche dieses Rechners, solange die App hier läuft</small></span><input type="checkbox" ${s.oberflaeche ? "checked" : ""} data-wechsel="syncOberflaeche" aria-label="Diese Zeiterfassung am iPhone oder iPad bedienen"></div>
      ${s.oberflaeche ? (s.oberflaeche.qr ? `<div class="koppel-qr">${s.oberflaeche.qr}</div><p class="hinweis">Am Handy die Kamera auf den Code halten und den Link öffnen (iPhone: Safari). Als Lesezeichen sichern oder über Teilen → „Zum Home-Bildschirm“ ablegen. Das Handy zeigt und ändert dann die Daten dieses Rechners. <b>Den Code niemandem zeigen:</b> Wer ihn hat, kann im selben Netz deine Zeiten lesen und ändern. Die Verbindung ist nicht verschlüsselt, deshalb nur im eigenen WLAN oder VPN nutzen. Der Code gilt ${esc(s.oberflaeche.code_minuten)} Minuten und nur für ein Handy. Danach zeigt die Kachel von selbst einen neuen. Am Handy gilt der Zugang ${esc(s.oberflaeche.tage)} Tage nach der letzten Nutzung, danach den Code noch einmal scannen. Aus- und wieder Einschalten meldet alle Handys ab. Fragt Windows nach dem Netzzugriff: für private Netze erlauben.</p>${syncHandysHtml(s.oberflaeche.handys || [])}` : `<p class="hinweis">Dieser Rechner ist gerade in keinem Netz. Bitte WLAN oder Netzwerkkabel prüfen.</p>`) : ""}` : ""}
      <div id="sync-netz-meldung" role="status"></div></div>`;
}
// Karte „GitHub als Speicherort“: verbunden mit Repo und Trennen, sonst die Anleitung mit Repo und Token.
function syncGithubKarte(s) {
  return `<div class="card"><h2>GitHub als Speicherort</h2>${s.github ? `<div class="zeile"><span>Verbunden mit<br><b>${esc(s.github.repo)}</b><br><small>${s.github.privat ? "privates Repo" : "öffentliches Repo"}</small></span></div>
      ${s.github.privat ? "" : `<p class="hinweis"><b>Dieses Repo ist öffentlich.</b> Jeder kann deine verschlüsselten Sync-Dateien abrufen. Stelle es bei GitHub auf privat; neu verbinden geht nur mit einem privaten Repo.</p>`}
      ${s.plattform === "browser" && NETZ ? `<p class="hinweis">${SYNC_GITHUB_NUR_SERVER}</p>` : ""}
      <div id="sync-gh-meldung" role="status"></div><div class="knoepfe"><button type="button" class="gef" ${kl("syncGithubTrennen")}>Verbindung trennen</button></div>` : `<p class="hinweis">Von überall erreichbar, ohne eigenen Server und ohne VPN: Jedes Gerät legt seine Einträge verschlüsselt in ein eigenes Repo bei GitHub. ${GITHUB_PRIVAT} So richtest du es ein:</p>
      <ol class="hinweis"><li>Bei GitHub ein leeres, privates Repo nur zum Synchronisieren anlegen.</li><li>Unter Settings → Developer settings → Fine-grained tokens ein Token anlegen: nur für dieses Repo, Berechtigung „Contents: Read and write“.</li><li>Repo und Token hier eintragen. Weitere Geräte bekommen beides beim Koppeln per Code von selbst.</li></ol>
      ${pwForm(`<label for="sync-gh-repo">Repo (konto/name)</label><input type="text" id="sync-gh-repo" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="konto/name">
      <label for="sync-gh-token">Token</label><input type="password" id="sync-gh-token" autocomplete="off">`, false)}
      <div id="sync-gh-meldung" role="status"></div><div class="knoepfe"><button type="button" class="prim" ${kl("syncGithub")}>Mit GitHub verbinden</button></div>`}</div>`;
}
// Karte „Geräte koppeln“: Code anzeigen (mit Passwort) oder den Code des anderen Geräts eingeben bzw. scannen (Android).
function syncKoppelnKarte(s) {
  return `<div class="card"><h2>Geräte koppeln</h2>
      <p class="hinweis">Ohne Adresse und Passwort zu tippen: Beide Geräte müssen im selben WLAN oder VPN sein. Auf dem einen Gerät „Code anzeigen“, auf dem anderen den Code eingeben. Danach synchronisieren beide von selbst miteinander, in beide Richtungen. ${SYNC_IM_NETZ}</p>
      ${s.kopplung ? `<div class="koppel-qr">${s.kopplung.qr}</div><p class="koppel-code" aria-label="Kopplungs-Code">${esc(s.kopplung.code)}</p><p class="hinweis">Diesen Code am anderen Gerät scannen (Android-App: „QR-Code scannen“) oder eingeben. Er gilt noch ${Math.ceil(s.kopplung.sekunden / 60)} Minuten und für genau ein Gerät.</p>` : ""}
      <div class="knoepfe"><button type="button" ${kl("syncKoppeln")}${s.passwort ? "" : " disabled"}>${s.kopplung ? "Neuen Code anzeigen" : "Code anzeigen"}</button></div>
      ${s.passwort ? "" : `<p class="hinweis">Zum Anzeigen eines Codes erst ein Passwort festlegen. Zum Eingeben eines Codes ist keines nötig.</p>`}
      <label for="sync-code">Code vom anderen Gerät</label><input type="text" id="sync-code" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="XXXX-XXXX-XXXX-XXXX" maxlength="24">
      <div id="sync-kp-meldung" role="status"></div><div class="knoepfe"><button type="button" class="prim" ${kl("syncKoppelnAnnehmen")}>Koppeln</button>${s.plattform === "android" ? `<button type="button" ${kl("syncScannen")}>QR-Code scannen</button>` : ""}</div>
      <video id="sync-video" class="koppel-video" playsinline muted hidden></video></div>`;
}
// Welche Wege zum Sync es in dieser Fassung gibt (und nur diese): je Fassung eine kurze Liste oben in der Karte
const WEGE = {
  desktop: ["<b>Per Code</b> mit der Android-App oder einer anderen Windows-App im selben WLAN oder VPN", "<b>Cloud-Ordner</b>, den alle Geräte sehen (zum Beispiel iCloud Drive, Google Drive, OneDrive)", "<b>Eigener Server</b> als Speicherort (auch für iPhone und iPad mit der Web-App)", "<b>Dieses Gerät als Speicherort</b> für die anderen im selben WLAN oder VPN (Schalter unten)", "<b>iPhone und iPad ohne Server:</b> Synchronisieren über GitHub, oder das Handy bedient diese Zeiterfassung im WLAN (Schalter unten)"],
  android: ["<b>Per Code oder QR-Code</b> mit der Windows-App oder einem anderen Android-Handy im selben WLAN oder VPN", "<b>Cloud-Ordner</b>, den alle Geräte sehen (zum Beispiel Google Drive)", "<b>Eigener Server</b> als Speicherort", "<b>Dieses Gerät als Speicherort</b> für die anderen im selben WLAN oder VPN (Schalter unten)"],
  netz: ["<b>Von selbst mit dem Server</b>, von dem diese App kommt. Über ihn bleiben auch die Windows-App und die Android-App auf demselben Stand, wenn dort seine Adresse eingetragen ist"],
  browser: ["<b>Sync-Dateien von Hand</b> austauschen, zum Beispiel über iCloud Drive"],
  server: ["<b>Dieser Server ist der Speicherort:</b> Windows-App, Android-App und die Web-App fürs Handy synchronisieren über ihn"],
  fern: [],
  anmeldedienst: ["<b>Windows-App und Android-App</b> synchronisieren mit diesem Server: dort unter „Synchronisieren“ Adresse, Benutzername oder E-Mail und Passwort eintragen. Die Geräte stehen in den Einstellungen unter „Geräte und Anmeldung“, Kachel „Angemeldete Geräte“", "<b>iPhone und iPad</b>: in Safari die Adresse dieses Servers mit <b>/mobil/</b> am Ende öffnen, anmelden und „Zum Home-Bildschirm“ wählen. Diese Web-App synchronisiert über diesen Server"],
};
const WEGE_NICHT = {netz: "Direkt mit der Windows-App oder per Code geht es in der Web-App nicht: Der Browser lässt das nicht zu.", browser: "Per Code, Cloud-Ordner oder direkt mit der Windows-App geht es in der Web-App nicht: Der Browser lässt das nicht zu.",
  fern: "Du bedienst hier die Zeiterfassung auf deinem Rechner. Alles, was du einträgst, steht sofort dort: Es gibt nichts zu synchronisieren. Das Synchronisieren mit weiteren Geräten richtest du am Rechner ein."};
const WEG_GITHUB = "<b>GitHub</b>: ein eigenes Repo als Speicherort, von überall erreichbar.";
// Zeigt die Wege zum Sync, die diese Fassung wirklich hat (WEGE, GitHub nur bei eingeschaltetem Modul), und was in ihr nicht geht.
// ohneGithub: Web-App vom eigenen Server (…/mobil/), dort spricht der Rechenkern nur mit diesem Server (server.WORKER_CSP).
function wegeHtml(art, ohneGithub) {
  const wege = art === "fern" ? [] : [...(WEGE[art] || []), ...(modulAn("github") && !ohneGithub ? [`${WEG_GITHUB} ${GITHUB_PRIVAT}`] : [])];
  return `${wege.length ? `<p class="hinweis"><b>So synchronisiert diese Fassung:</b></p><ul class="hinweis">${wege.map(w => `<li>${w}</li>`).join("")}</ul>` : ""}${WEGE_NICHT[art] ? `<p class="hinweis">${WEGE_NICHT[art]}</p>` : ""}`;
}
// Desktop-Fassung: in welchem Browser das Fenster der App aufgeht. erstesMal: Frage auf dem Live-Stand, solange nichts gewählt ist und es eine Wahl gibt.
async function browserWahlHtml(erstesMal) {
  let b;
  try { b = await api("GET", "/desktop/browser"); } catch (e) { return ""; }
  if (!b.desktop || (erstesMal && (b.wahl || b.vorhanden.length < 2))) return "";
  const namen = {edge: "Microsoft Edge", chrome: "Google Chrome", firefox: "Firefox", standard: "Standardbrowser (als Tab)"};
  return `<div class="card"><h2>${erstesMal ? "Welchen Browser bevorzugst du?" : "Browser für das Fenster der App"}</h2>
    <p class="hinweis">Die App zeigt ihr Fenster in einem Browser, der auf diesem Gerät installiert ist. Edge und Chrome öffnen ein eigenes Fenster ohne Adresszeile, Firefox ein gewöhnliches Fenster. Die Wahl gilt ab dem nächsten Start${erstesMal ? ` und lässt sich später unter „${weg("einstellungen", "aussehen")}“ ändern` : ""}.</p>
    <div class="knoepfe">${[...b.vorhanden, "standard"].map(k => `<button type="button" class="${b.wahl === k ? "prim" : ""}" ${kl("browserWaehlen", k)}>${namen[k]}</button>`).join("")}</div></div>`;
}
// Speichert, in welchem Browser das Fenster der Desktop-App aufgeht.
async function browserWaehlen(k) {
  try { await api("PUT", "/desktop/browser", {wahl: k}); } catch (e) { toastFehler(e.message); return; }
  seitenCacheLeeren(); toast("Gespeichert. Gilt ab dem nächsten Start der App."); zeigen();
}
// Band „Seit … Tagen nicht gesichert“ mit Knopf zur Sicherung; rot ab der Rot-Grenze aus GET /konfig (sicherung_rot_tage, wie „Zu tun“).
function sichernBand() {
  if (!sichernFaellig() || seitenName() === "sicherung" || !modulAn("sicherung")) return "";
  if (seitenName() === "start" && ZUTUN_IDS.some(id => String(id).startsWith("sicherung-"))) return "";   // auf dem Live-Stand sagt es die Karte „Zu tun“
  const tage = tageSeitSicherung(), rot = tage !== null && tage >= KONFIG.sicherung_rot_tage;
  return `<div class="demo-band${rot ? " rot" : ""}" id="sichern-band" role="status"><span><b>${tage === null ? "Noch nie gesichert" : `Seit ${tage} Tagen nicht gesichert`}</b><span class="band-lang"> · Deine Daten liegen nur auf diesem Gerät</span></span><a class="btn" href="#/sicherung">Jetzt sichern</a></div>`;
}
// iPhone und iPad: Nur als App vom Home-Bildschirm behält das Gerät die Daten auf Dauer; im Safari-Tab löscht es sie nach einigen Wochen ohne Besuch.
function heimBand() {
  if (PLATTFORM !== "browser" || alsApp() || !/iPhone|iPad|iPod/.test(navigator.userAgent) && !(/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1)) return "";
  return `<div class="demo-band" role="status"><span><b>Als App ablegen</b> · Teilen-Symbol, dann „Zum Home-Bildschirm“. Erst dort eintragen: Die App hat einen eigenen Speicher, und nur ihn behält das Gerät auf Dauer.</span></div>`;
}
// Band „Neue Version bereit“ mit „Neu laden“ (fester Text, lädt erst auf Klick).
function neueVersionBand() {
  return `<div class="demo-band" id="neu-version"><span><b>Neue Version bereit</b><span class="band-lang"> · In diesem Fenster läuft noch die alte Fassung</span></span><button ${kl("neuLaden")}>Neu laden</button></div>`;
}
// Hinweisbänder über jeder Seite: Demo, „Als App ablegen“, Sicherung fällig, neue Version, Konflikte (nur, wo die Sync-Seite erreichbar ist: sonst bliebe das Band ohne Ausweg).
function baender() {
  return demoBanner() + heimBand() + sichernBand()
    + (NEUE_VERSION ? neueVersionBand() : "")
    + (KONFLIKTE && seitenName() !== "sync" && !navWeg("sync") ? `<div class="demo-band"><span><b>${KONFLIKTE === 1 ? "Ein Konflikt" : KONFLIKTE + " Konflikte"} nach dem Synchronisieren</b><span class="band-lang"> · auf zwei Geräten verschieden geändert</span></span><a class="btn" href="#/sync">Entscheiden</a></div>` : "");
}
// ---- Rundgang (funktionen.md 6.2, Stand Auftrag 29.11.2026): kurze Seiten im Blatt (vier oder fünf), nach der Einrichtung als Frage mit „Rundgang starten“/„Später“ (start.js rundgangAngebot) und jederzeit aus der Hilfe („Wie fange ich an?“); in der Grundlage, weil
// die Aktionen (anlauf.js AKTIONEN) ihn von dort öffnen. Seiten zu abgeschalteten Modulen und ohne Homeoffice fallen weg.
// Zählt Teile als Text auf („a, b und c“, bindewort statt „und“, z. B. „oder“); leere Teile (abgeschaltetes Modul) fallen weg. Für Rundgang, Hilfe und Seiten.
const aufzaehlung = (teile, bindewort = "und") => { const t = teile.filter(Boolean); return t.length > 1 ? t.slice(0, -1).join(", ") + ` ${bindewort} ` + t.at(-1) : t.join(""); };
// Titel der ersten Seite als Getter: NAME_START steht in grundlage.js, Tests laden darstellung.js auch allein.
const RUNDGANG_SEITEN = [
  {get titel() { return NAME_START; }, text: () => `Der ${NAME_START} zeigt ${aufzaehlung(["heute", modulAn("gleitzeit") && "Gleitzeit", modulAn("urlaub") && "Urlaub", modulAn("zutun") && "was zu tun ist"])} auf einen Blick. ${rundgangStempeln()}${hoModus() === "grenze" ? " Über den Quoten zeigen zwei Ampeln, wie viel Büro-Zeit bis Monatsende und bis Jahresende noch nötig ist." : ""}`},
  {titel: "Zeit", text: () => "Unter Zeit siehst du Tag, Woche und Monat. Tippe auf einen Tag, um ihn zu ändern; ist er leer, trägst du ihn mit „Für diesen Tag eintragen“ ein. „Heute“ oben in der Leiste öffnet den heutigen Tag."},
  {titel: "Homeoffice", text: () => ({nur: "Hier steht deine Jahresübersicht. Du arbeitest nur im Homeoffice, darum gibt es keine Grenze.",
    ohne: "Hier stehen deine Homeoffice-Quote (nur zur Info) und die Jahresübersicht. Eine Grenze gibt es bei dir nicht."})[hoModus()]
    || `Hier stehen deine Homeoffice-Quote und die Jahresübersicht. Der Spielraum zeigt, wie viel Homeoffice bis zu deiner Grenze von ${Number(KONFIG.ho_grenze)} % noch geht.`, nur: () => hoModus() !== "kein"},
  {titel: "Abwesenheit und Auswertung", text: () => {
    const krank = modulAn("krank"), urlaub = modulAn("urlaub") && (modulAn("planung") ? "planst du Urlaub" + (krank ? " und trägst Krankheit ein" : "") : "trägst du Urlaub" + (krank ? " und Krankheit" : "") + " ein");
    const ab = urlaub || (krank ? "trägst du Krankheit ein" : "");
    const aus = aufzaehlung([modulAn("export") && "Export", (modulAn("monatsnachweis") || modulAn("nachweis")) && "Nachweise"]);
    return `${ab ? `Unter Abwesenheit ${ab}. ` : ""}${aus ? `Unter Auswertung findest du ${aus}.` : "Die Auswertung ist bei dir abgeschaltet."}${modulAn("freizeit") ? " Dein Freizeitkonto steht bei den Sondertagen." : ""}`;
  }},
  {titel: "Daten, Einstellungen, Hilfe", text: () => `Unter Daten sicherst du deine Einträge${modulAn("abgleich") ? " und richtest das Synchronisieren ein" : ""}. In den Einstellungen stehen Regeln, Aussehen und Module. Die Hilfe zur Seite öffnest du am Handy mit „Hilfe zu …“ im Menü, am Rechner mit „Hilfe“ in der Seitenleiste; die Lupe oben sucht Tage; Schritt für Schritt mit Bildern steht es im Wiki.`},
];
// Satz zum Stempeln: Die Stempel-Taste gibt es nur in der Handy-Leiste, am Rechner stehen Kommen und Gehen in der Karte Heute.
function rundgangStempeln() {
  const handy = document.body.dataset.design === "handy";
  if (modulAn("stempel")) return handy ? "Mit der Stempel-Taste startest und beendest du die Stempeluhr." : "Mit „Kommen“ und „Gehen“ in der Hauptkachel startest und beendest du die Stempeluhr.";
  return handy ? "Mit der Stempel-Taste trägst du den heutigen Tag ein." : "Mit „Heute eintragen“ in der Hauptkachel trägst du den heutigen Tag ein.";
}
// Seiten des Rundgangs für die Regeln dieser Person: [{titel, text}].
function rundgangSeiten() {
  return RUNDGANG_SEITEN.filter(s => !s.nur || s.nur()).map(s => ({titel: s.titel, text: s.text()}));
}
// Zeigt Seite i einer Folge von Seiten ({titel, text}) im Blatt: „Seite i von n“, Text, Zurück, Weiter (Aktion aktion mit i ± 1), Beenden
// (Esc beendet wie jedes Blatt). Fokus auf die Überschrift.
function rundgangBlatt(seiten, i, aktion) {
  const s = seiten[i];
  blatt(`<h3 tabindex="-1">${s.titel}</h3><p class="hinweis">Seite ${i + 1} von ${seiten.length}</p><p>${s.text}</p>
    <div class="knoepfe">${i > 0 ? `<button ${kl(aktion, i - 1)}>Zurück</button>` : ""}${i < seiten.length - 1 ? `<button class="prim" ${kl(aktion, i + 1)}>Weiter</button>` : ""}<button ${kl("blattZu")}>Beenden</button></div>`);
  ueberschriftFokus($("#blatt-inh h3"));
}
// Zeigt Seite i des Rundgangs.
function rundgang(i) { rundgangBlatt(rundgangSeiten(), i, "rundgang"); }
// Startet den Rundgang auf der ersten Seite.
function rundgangStart() { rundgang(0); }

// ---- „Neu in dieser Version“ (seit 29.11.2026 ohne eigenen Rundgang): nach einem Update einmal je Gerät ein kurzer Hinweis mit Link auf die Wiki-Seite der
// Neuigkeiten, abschaltbar („Nicht mehr zeigen“ und Schalter unter Einstellungen, Aussehen; ein Schlüssel für beides). Die Liste pflegt nur das Wiki.
const NEU_ZEIGEN = "ho_neu_zeigen", NEU_AUS = "aus", NEU_WIKI = "/Neuigkeiten", NEU_VERSION = "ho_neu_version";   // NEU_VERSION: zuletzt gezeigte Version
let neuVorher = "";                                     // Version, die dieses Gerät vor dem Laden kannte (leer: neues Gerät)
// Beim Laden, bevor anlauf.js die Version merkt: alteVersion ist die zuletzt gemerkte Version; ein neues Gerät (leer) sieht den Hinweis nie.
// Maßgeblich ist die Version, für die der Hinweis zuletzt kam (NEU_VERSION, beim ersten Mal die alte Version), damit ein verpasster Hinweis
// (Demo, Blatt offen) beim nächsten Laden kommt.
function neuErsterStart(alteVersion) {
  if (alteVersion && !speicher.l(NEU_VERSION, "")) speicher.s(NEU_VERSION, alteVersion);
  neuVorher = speicher.l(NEU_VERSION, "");
}
// Ist der Hinweis jetzt dran? Version bekannt und neuer als die gemerkte, nicht abgeschaltet, nicht in der Demo, kein anderes Blatt offen.
function neuFaellig() {
  return !!neuVorher && !!APP_VERSION && neuVorher !== APP_VERSION && speicher.l(NEU_ZEIGEN, "") !== NEU_AUS && !DEMO?.aktiv && !blattOffen();
}
// Nach der ersten Seite: zeigt den Hinweis, wenn er dran ist, und nur einmal je Laden. Der Fokus geht danach zum Seitentitel zurück (blatt merkt das
// fokussierte Element), nicht ins Leere.
function neuAnbieten() {
  if (!neuFaellig()) return;
  neuVorher = APP_VERSION;
  speicher.s(NEU_VERSION, APP_VERSION);
  $("#titel").focus({preventScroll: true});
  neuHinweis();
}
// Blatt „Neu in dieser Version“: kurzer Text, Link auf die Neuigkeiten im Wiki (neues Fenster, die App lädt von dort nichts), „Nicht mehr zeigen“, Schließen.
function neuHinweis() {
  blatt(`<h3 tabindex="-1">Neu in dieser Version</h3><p>Die App wurde aktualisiert. Was sich geändert hat, steht im Wiki.</p>
    <div class="knoepfe">${wikiLink("Neuigkeiten im Wiki", NEU_WIKI, ' class="btn prim"')}<button ${kl("neuNichtMehr")}>Nicht mehr zeigen</button><button ${kl("blattZu")}>Schließen</button></div>`);
  ueberschriftFokus($("#blatt-inh h3"));
}
// „Nicht mehr zeigen“: schaltet den Hinweis nach Updates auf diesem Gerät ab (wie der Schalter in den Einstellungen) und schließt ihn.
function neuNichtMehr() {
  speicher.s(NEU_ZEIGEN, NEU_AUS);
  blattZu();
  toast(`Wird nicht mehr gezeigt. Einschalten unter ${weg("einstellungen", "aussehen")}.`);
}
// Schalter der Karte: an zeigt den Hinweis nach dem nächsten Update wieder.
function neuSchalten(an) { speicher.s(NEU_ZEIGEN, an ? "" : NEU_AUS); }
// Karte „Neu in dieser Version“ (Einstellungen, Aussehen): Schalter für dieses Gerät und Link auf die Neuigkeiten im Wiki.
function neuKarte() {
  const an = speicher.l(NEU_ZEIGEN, "") !== NEU_AUS;
  return `<div class="card"><h2>Neu in dieser Version</h2><div class="zeile"><span>Nach einem Update zeigen<br><small>kurzer Hinweis auf die Neuigkeiten, gilt nur auf diesem Gerät</small></span><input type="checkbox" ${an ? "checked" : ""} data-wechsel="neuSchalten" data-nur-geraet aria-label="Neu in dieser Version nach einem Update zeigen"></div><div class="knoepfe">${wikiLink("Neuigkeiten im Wiki", NEU_WIKI, ' class="btn"')}</div></div>`;
}
// ---- Hilfen: Art-Wahl (vorausgewählt ist wert, beim Kommen der zuletzt gebuchte Ort), Toast
function artWahl(id, wert, frage) {
  if (einOrt()) return festerOrt(id);
  return `<label id="${id}-name">${frage}</label>${segHtml([["ho", "Homeoffice"], ["dst", "Büro"]], wert, {id, beschriftet: `${id}-name`})}`;
}
// Macht die beiden Knöpfe einer Ortswahl (Homeoffice oder Büro) zu einer Auswahl.
function artBinden(id) {
  document.querySelectorAll(`#${id} button`).forEach(b => b.onclick = () => document.querySelectorAll(`#${id} button`).forEach(x => x.classList.toggle("on", x === b)));
}
// Gewählter Ort einer Ortswahl („ho“ oder „dst“, Voreinstellung Homeoffice).
const artWert = id => (document.querySelector(`#${id} button.on`) || {dataset: {v: "ho"}}).dataset.v;
const TOAST_MIN_MS = 3200, TOAST_MS_JE_ZEICHEN = 60;
const TOAST_AUSBLENDEN_MS = 200;                        // wie --dauer-2 in grundlage.css: erst nach dem Ausblenden ist der Text weg
// Das Meldungsfeld unten (role=status); wird bei Bedarf angelegt.
function toastFeld() { let t = $("#toast"); if (!t) { t = document.createElement("div"); t.id = "toast"; t.setAttribute("role", "status"); document.body.appendChild(t); } return t; }
// Beim Start der Windows- und Android-App, einmal nach einem Selbst-Update: „Neue Version installiert“ (GET /api/update installiert), danach gemerkt (PUT gemeldet).
async function updateInstalliertMelden() {
  const u = await api("GET", "/update").catch(() => null);
  if (!u?.installiert) return;
  toast(`Neue Version installiert: ${versionText(u.installiert)}.`, 8000);
  api("PUT", "/update", {gemeldet: u.installiert}).catch(() => {});
}
// Meldung oben am Bildschirm (gut sichtbar über der Leiste), sonst wie toast().
function meldungOben(text) { toast(text, undefined, true); }
// Anzeigedauer einer Meldung nach der Länge des Textes.
const toastDauer = text => Math.max(TOAST_MIN_MS, String(text).length * TOAST_MS_JE_ZEICHEN);
// Zeigt eine kurze Meldung unten (oben: am oberen Rand); die Dauer richtet sich nach der Länge des Textes. dringend: sofort ansagen (role=alert).
// Zahl und Einheit bleiben zusammen (festText), denn der Toast liegt außerhalb der Seite, die zahlVorProzentFest behandelt.
function toast(text, dauer = toastDauer(text), oben = false, dringend = false) {
  const t = toastFeld();
  t.classList.toggle("oben", oben);
  t.setAttribute("role", dringend ? "alert" : "status");               // vor dem Text: die Rolle entscheidet, wie dringend der Screenreader ihn ansagt
  // ausgeblendet ohne Text: sonst erreicht TalkBack die alte, unsichtbare Meldung (Abnahme 16.12.2026); _z hält immer die nächste Uhr, ein neuer Toast hält beide an
  t.textContent = festText(text); t.classList.add("an"); clearTimeout(t._z);
  t._z = setTimeout(() => { t.classList.remove("an"); t._z = setTimeout(() => { t.textContent = ""; }, TOAST_AUSBLENDEN_MS); }, dauer);
}
// Fehlermeldung: dringend angesagt und doppelt so lange sichtbar, damit sie sich in Ruhe lesen lässt.
function toastFehler(text) { toast(text, 2 * toastDauer(text), false, true); }
// ---- Jahres-Prognose (fester Bürotag je Woche)
const PROGNOSE_OHNE_WERT = "–";
// Quote „Bei diesem Tempo“ der Prognose p: Ohne gearbeiteten Tag gibt es kein Tempo, die Zahl käme nur aus der Annahme RATE_OHNE_DATEN.
const tempoQuote = p => p.ohne_daten ? PROGNOSE_OHNE_WERT : p.auto_quote;
// Quote am Ende ist offen, wenn sie aus „Automatisch“ ohne gearbeiteten Tag käme; die Regel steht nur im Rechenkern (bericht.hochrechnung, ende_offen).
const endeOffen = p => p.ende_offen;
// Quote am Ende der gewählten Annahme oder „–“, wenn sie offen ist (endeOffen).
const endeQuote = p => endeOffen(p) ? PROGNOSE_OHNE_WERT : p.quote_ende;
// Farbe einer Quote-Anzeige (Chip, Ring, Prognose; Auftrag 19.12.2026) als Klasse "rot", "gelb" oder "": Wo eine Ampel steht (Antwort qa von
// /quote/ampel, art „monat“ oder „jahr“), zeigt die Farbe wie sie das Ende des Zeitraums. Bei gelber Ampel wird rot zu gelb: jetzt über der Grenze, mit
// Büro aber noch zu halten. Ohne Ampel (vergangener Zeitraum, ohne Grenze) bleibt rot, wie es ist.
const quoteFarbe = (qa, art, rot) => !rot ? "" : (art === "jahr" ? qa?.jahr : qa)?.stufe === "gelb" ? "gelb" : "rot";
// Klasse des Prognose-Kastens: Ampel-Status, bei gelber Ampel (qa, art wie quoteFarbe) „über“ als „knapp“; ohne Tempo (endeOffen) neutral „offen“,
// denn .prognose ohne Klasse sieht aus wie „sicher“.
const prognoseKlasse = (p, qa, art) => endeOffen(p) ? "offen" : p.status === "ueber" && quoteFarbe(qa, art, true) === "gelb" ? "knapp" : p.status;
const PROGNOSE_OHNE_TEMPO = "Noch kein gearbeiteter Tag, darum noch keine Prognose nach deinem Tempo.";
// Knopf „Automatisch (…)“ ohne gearbeiteten Tag (ohne_daten), auch bei einer Zahl von Hand: dann gibt es keinen Schnitt des Jahres, nur RATE_OHNE_DATEN
const AUTO_OHNE_TEMPO = "noch kein Tempo";
// Kasten der Jahres-Prognose p: Quote am Jahresende mit Luft oder Zuviel, Annahme und Kacheln „Büro pro Woche“; ohne gearbeiteten Tag mit
// „Automatisch“ (endeOffen) statt Quote und Annahme nur der Hinweis, neutral statt Ampel-Farbe. Farbe nach der Ampel des Jahres in qa (quoteFarbe).
function jahresPrognoseHtml(p, qa) {
  if (!p) return "";
  const offen = endeOffen(p);
  let satz;
  if (offen) satz = PROGNOSE_OHNE_TEMPO;
  else if (p.status === "ueber") satz = `<b class="${esc(quoteFarbe(qa, "jahr", true))}">${p.quote_ende}</b> am Jahresende, <b>${p.reserve} Std.</b> zu viel HO. ${p.buero_reicht_nicht
    ? `Auch mit Büro an allen restlichen Tagen bleibt es über ${p.grenze ?? KONFIG.ho_grenze} % (dann ${p.varianten.at(-1).quote}).`
    : `Es fehlen noch mindestens ${tage(p.noetig_tage)} Büro (etwa ${komma(p.noetig_je_woche)} pro Woche).`}`;
  else satz = `<b>${p.quote_ende}</b> am Jahresende. Noch <b>${p.reserve} Std.</b> (${tage(p.reserve_tage)}) HO-Luft bis ${p.grenze ?? KONFIG.ho_grenze} %.`;
  if (!offen) satz += `<br><small>Annahme: ${anzahl(p.restwochen, "Woche", "Wochen")} Rest, ${tage(p.rate)} Büro pro Woche${p.rate_hand ? "" : " (automatisch)"}, Rest Homeoffice.</small>`;
  return `<div class="prognose ${esc(prognoseKlasse(p, qa, "jahr"))}"><span>Jahr ${p.jahr}</span><div>${satz}
    <span class="var-titel">Büro pro Woche (antippen, um die Annahme zu wählen):</span>${bueroWahlHtml(p)}</div></div>`;
}
// Kacheln „Büro pro Woche“ mit der Quote am Jahresende je Annahme und Knopf „Automatisch“ (Jahres-Prognose p; Monat im Kasten, Spielraum in der Jahr-Karte).
// Markiert ist die Kachel, die genau die angezeigte Rechnung ist: von Hand gewählt oder Automatisch mit ganzer Zahl (gleiche Rechnung, gleiche Quote);
// ohne Tempo (endeOffen) keine, denn die Zahl von „Automatisch“ wäre nur die Annahme des Rechenkerns.
const bueroWahlHtml = p => `<div class="varianten">${p.varianten.map(v => `<button type="button" class="${v.rot ? "rot" : ""} ${v.rate === p.rate && !endeOffen(p) ? "gew" : ""}" ${kl("bueroSetzen", String(v.rate))} aria-label="${tage(v.rate)} Büro pro Woche annehmen, Quote ${v.quote}${v.rot ? ", über der Grenze" : ""}"><b>${v.quote}</b><small>${tage(v.rate)}</small></button>`).join("")}</div><button type="button" class="auto-knopf ${p.rate_hand ? "" : "gew"}" ${kl("bueroSetzen", "")}>Automatisch (${p.ohne_daten ? AUTO_OHNE_TEMPO : `${tage(p.rate_auto)} Büro, nach deinem Jahr`})</button>`;
// Wählt die Annahme „Büro pro Woche“ der Jahres-Prognose (leer = automatisch).
async function bueroSetzen(w) { try { await api("PUT", "/buero", {rate: w}); zeigen(); } catch (e) { toastFehler(e.message); } }

// ---- Quote-Ring: Anteil 0–1, Marke bei der HO-Grenze (aus der Antwort für den Zeitraum, sonst die heutige Einstellung, Voreinstellung 80 %)
// Maße in Einheiten der Zeichnung (128 × 128, Mitte 64): Bahn (Strich 10, grundlage.css), Grenzmarke als Dreieck außerhalb der Bahn, ganz im Quadrat:
// So ragt sie nie in die Zahl in der Mitte und nie über den Rand einer schmalen Karte (Plan 09.12.2026, D3, Skizze Ampel).
// Ring zur Quote q (Anteil oder null), Text in der Mitte, rot (über der Grenze) und Grenze in %; HTML mit Namen für den Screenreader.
function ring(q, text, rot, grenze = KONFIG.ho_grenze) {
  const RING_R = 48, RING_SPITZE = 54, RING_BASIS = 63, RING_BASIS_HALB = 4;
  const U = 2 * Math.PI * RING_R, p = q === null ? 0 : Math.min(1, q);
  const phi = (grenze / 100) * 2 * Math.PI, sx = Math.sin(phi), sy = -Math.cos(phi), nx = -sy, ny = sx;       // Richtung nach außen (sx, sy), quer dazu (nx, ny)
  // Punkt der Zeichnung in Richtung der HO-Grenze, im Abstand r und seitlich um q2 verschoben.
  const pt = (r, q2 = 0) => `${(64 + r * sx + q2 * nx).toFixed(1)},${(64 + r * sy + q2 * ny).toFixed(1)}`;
  // Zahl der Grenze (Sichtung 10.12.2026: Bedeutung nicht nur über die Form, WCAG 1.4.1) in der Ecke des Quadrats, die der Marke am nächsten liegt und
  // das Dreieck nicht trifft: Nur in den Ecken ist zwischen Bahn und Rand Platz für eine Zeile, und so ragt sie nie über den Rand einer schmalen Karte.
  // Text am Rand ausgerichtet und mit seinem Schriftkasten an der Kante des Quadrats, an der er steht (dominant-baseline). So wächst er bei
  // Text-Zoom des Geräts (Schrift 200 %) nur nach innen; vorher ragte „80 %“ oben an den Kartenrand (N17 c). RING_ZAHL_HALB und RING_ZAHL_HOCH: halbe
  // Breite und Höhe von „100 %“ samt Luft.
  const RING_ZAHL_HALB = 15, RING_ZAHL_HOCH = 11, RING_ZAHL_LUFT = 3, RING_ECKEN = [[1, 1, "start"], [127, 1, "end"], [1, 127, "start"], [127, 127, "end"]];
  const oben = e => e[1] < 64;
  const dreieck = [[RING_SPITZE, 0], [RING_BASIS, RING_BASIS_HALB], [RING_BASIS, -RING_BASIS_HALB]].map(([r, q2]) => [64 + r * sx + q2 * nx, 64 + r * sy + q2 * ny]);
  const mitte = ([x, , anker]) => x + (anker === "start" ? RING_ZAHL_HALB : -RING_ZAHL_HALB);   // am Rand ausgerichtet: ragt nie seitlich aus dem Quadrat
  const [vonY, bisY] = [e => e[1] - (oben(e) ? RING_ZAHL_LUFT : RING_ZAHL_HOCH), e => e[1] + (oben(e) ? RING_ZAHL_HOCH : RING_ZAHL_LUFT)];   // Höhe der Zahl in der Ecke
  const frei = e => !dreieck.some(([px, py]) => Math.abs(px - mitte(e)) <= RING_ZAHL_HALB && py >= vonY(e) && py <= bisY(e));
  const naehe = e => Math.hypot(mitte(e) - 64 - RING_BASIS * sx, e[1] - 64 - RING_BASIS * sy);
  const ecken = [...RING_ECKEN].sort((a, b) => naehe(a) - naehe(b)), ecke = ecken.find(frei) ?? ecken[0], [tx, ty, anker] = ecke;
  return `<div class="ring ${rot ? "rot" : ""}"><svg viewBox="0 0 128 128" aria-hidden="true"><circle class="bahn" cx="64" cy="64" r="${RING_R}"/>
    ${p > 0 ? `<circle class="fort" cx="64" cy="64" r="${RING_R}" stroke-dasharray="${(U * p).toFixed(1)} ${U.toFixed(1)}"/>` : ""}</svg>
    ${mitGrenze() ? `<svg class="m80" viewBox="0 0 128 128" aria-hidden="true"><polygon points="${pt(RING_SPITZE)} ${pt(RING_BASIS, RING_BASIS_HALB)} ${pt(RING_BASIS, -RING_BASIS_HALB)}"/><text x="${tx.toFixed(1)}" y="${ty.toFixed(1)}" text-anchor="${anker}" dominant-baseline="text-${oben(ecke) ? "before" : "after"}-edge">${grenze} %</text></svg>` : ""}
    <div class="mitte"><b>${text}</b><small>HO-Quote</small>${mitGrenze() ? `<span class="sr">, Grenze ${grenze} %</span>` : ""}</div></div>`;
}
// Öffnet das Eintragen für heute (springt vorher in den aktuellen Monat).
function heuteEintragen() {
  if (jahr !== heute.getFullYear() || monat !== heute.getMonth() + 1) { jahr = heute.getFullYear(); monat = heute.getMonth() + 1; location.hash = `#/monat/${jahr}/${monat}`; setTimeout(() => tagBearbeiten(iso(jahr, monat, heute.getDate())), 500); }
  else tagBearbeiten(iso(jahr, monat, heute.getDate()));
}
