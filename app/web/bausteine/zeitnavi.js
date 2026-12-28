"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Bereich Zeit (Tag, Woche, Monat): ein gemeinsames Datum, Blättern, „Heute“, Kalender, Wischen und am Rechner der Tag rechts daneben.
// Die Regeln stehen in reinen Funktionen (ohne DOM, Adresse und Uhr, „heute“ kommt als Parameter), damit die Tests sie in Node nachrechnen.
const ZEIT_SEITEN = ["tag", "woche", "monat"];
const ZEIT_JAHR_MIN = 1970, ZEIT_JAHR_MAX = 2200, ZEIT_BEARBEITEN = "bearbeiten";
const ZEIT_KAL_GRENZEN = `min="${ZEIT_JAHR_MIN}-01-01" max="${ZEIT_JAHR_MAX}-12-31"`;   // Datumsfeld im Kopf: nur, was zeitParameter annimmt
const ZEIT_VERWERFEN_JA = "Änderungen verwerfen", ZEIT_VERWERFEN_NEIN = "Weiter bearbeiten";   // Rückfrage vor dem Tageswechsel mit ungesicherten Eingaben
const ZEIT_TAGE = "#inhalt .tag[data-d], #inhalt .kz[data-d]";        // antippbare Tage in Tag, Woche und Monat
const WISCH_STRECKE = 60, WISCH_DAUER_MS = 600, WISCH_RAND = 24;
const WISCH_NICHT = "input, select, textarea, [contenteditable], .tbl, [role=tablist], #tag-daneben";

// ---- Reine Regeln
// ISO-Datum (JJJJ-MM-TT) als Date um 12 Uhr Ortszeit: Tage zählen so auch über die Zeitumstellung richtig.
function isoZuDatum(t) {
  return new Date(+t.slice(0, 4), +t.slice(5, 7) - 1, +t.slice(8, 10), 12);
}
// Date als ISO-Datum (JJJJ-MM-TT, Ortszeit).
function datumZuIso(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
// Kalenderwoche nach ISO 8601 als [KW-Jahr, KW]: Der Donnerstag der Woche bestimmt das Jahr (29.12.2025 → [2026, 1], 01.01.2027 → [2026, 53]).
function kwJahr(d) {
  const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())), n = t.getUTCDay() || 7;
  t.setUTCDate(t.getUTCDate() + 4 - n);
  return [t.getUTCFullYear(), Math.ceil(((t - Date.UTC(t.getUTCFullYear(), 0, 1)) / 864e5 + 1) / 7)];
}
// Zeitraum [von, bis] (ISO) eines Tages, seiner Woche (Montag bis Sonntag) oder seines Monats.
function zeitZeitraum(seite, t) {
  const d = isoZuDatum(t);
  if (seite === "tag") return [t, t];
  if (seite === "woche") {
    d.setDate(d.getDate() - ((d.getDay() || 7) - 1));
    const bis = new Date(d); bis.setDate(bis.getDate() + 6);
    return [datumZuIso(d), datumZuIso(bis)];
  }
  return [datumZuIso(new Date(d.getFullYear(), d.getMonth(), 1, 12)), datumZuIso(new Date(d.getFullYear(), d.getMonth() + 1, 0, 12))];
}
// Prüft eine Zeit-Adresse (#/tag/D[/bearbeiten], #/woche/J/KW, #/monat/J/M, #/monatsnachweis/J/M), bevor sie gilt.
// Eingaben: teile der Adresse (ohne „#/“), heuteIso. Rückgabe {gueltig, bearbeiten, von, bis}; ungültig (auch Jahr außerhalb 1970 bis 2200,
// ein Tag in KW 1 von 2201 (29. bis 31.12.2200: die Woche des Tages gäbe es nicht), KW 53 in einem Jahr ohne KW 53, ein dritter Teil außer „bearbeiten“) liefert den Zeitraum von heute, ohne Fehler und ohne Meldung.
function zeitParameter(teile, heuteIso) {
  const [seite, a, b, rest] = teile, ganz = (x, min, max) => /^\d{1,4}$/.test(x || "") && +x >= min && +x <= max;
  const art = seite === "monatsnachweis" ? "monat" : seite;
  let start = null, bearbeiten = false;
  if (art === "tag" && /^\d{4}-\d\d-\d\d$/.test(a || "") && (b === undefined || b === ZEIT_BEARBEITEN) && rest === undefined && datumZuIso(isoZuDatum(a)) === a && ganz(a.slice(0, 4), ZEIT_JAHR_MIN, ZEIT_JAHR_MAX) && kwJahr(isoZuDatum(a))[0] <= ZEIT_JAHR_MAX) {
    start = a; bearbeiten = b === ZEIT_BEARBEITEN;
  } else if (art === "monat" && rest === undefined && ganz(a, ZEIT_JAHR_MIN, ZEIT_JAHR_MAX) && ganz(b, 1, 12)) {
    start = `${a}-${b.padStart(2, "0")}-01`;
  } else if (art === "woche" && rest === undefined && ganz(a, ZEIT_JAHR_MIN, ZEIT_JAHR_MAX) && ganz(b, 1, 53) && (+b < 53 || kwJahr(new Date(+a, 11, 28))[1] === 53)) {
    const vierter = new Date(+a, 0, 4, 12);                                     // der 4. Januar liegt immer in KW 1
    vierter.setDate(vierter.getDate() - ((vierter.getDay() || 7) - 1) + (+b - 1) * 7);
    start = datumZuIso(vierter);
  }
  const [von, bis] = zeitZeitraum(art, start || heuteIso);
  return {gueltig: !!start, bearbeiten, von, bis};
}
// Datum nach dem Öffnen einer Adresse: #/tag/D setzt D; ohne Parameter bleibt altIso; ungültig heute. Sonst bleibt altIso, wenn es im Zeitraum
// liegt (Tag → Woche → Tag behält den Tag), dann heute, wenn heute darin liegt, sonst der Montag der KW bzw. der Erste des Monats.
function zeitDatumFuer(teile, altIso, heuteIso) {
  if (teile.length < 2) return altIso;
  const p = zeitParameter(teile, heuteIso), drin = t => t >= p.von && t <= p.bis;
  if (!p.gueltig) return heuteIso;
  if (teile[0] === "tag") return p.von;
  return drin(altIso) ? altIso : drin(heuteIso) ? heuteIso : p.von;
}
// Blättert ein Datum um r (−1 oder +1): Tag ±1 Tag, Woche ±7 Tage, Monat ±1 Monat mit dem Tag auf das Monatsende gekappt (31.01. → 28.02., im Schaltjahr 29.02.).
// Hinter 2200 und vor 1970 (bei Tag und Woche zählt das KW-Jahr) bleibt t stehen: Die Adresse dorthin wäre ungültig und zeigte heute.
function zeitBlaetternDatum(seite, t, r) {
  const d = isoZuDatum(t);
  let neu;
  if (seite === "monat") {
    const ende = new Date(d.getFullYear(), d.getMonth() + r + 1, 0, 12);
    neu = new Date(ende.getFullYear(), ende.getMonth(), Math.min(d.getDate(), ende.getDate()), 12);
  } else {
    d.setDate(d.getDate() + r * (seite === "woche" ? 7 : 1));
    neu = d;
  }
  const jahre = [neu.getFullYear(), seite === "monat" ? neu.getFullYear() : kwJahr(neu)[0]];
  return jahre.some(j => j < ZEIT_JAHR_MIN || j > ZEIT_JAHR_MAX) ? t : datumZuIso(neu);
}
// Nur die Nummer der Kalenderwoche (der Monat vergleicht und schreibt sie als Zahl).
function isoKw(d) {
  return kwJahr(d)[1];
}

// ---- Gemeinsames Datum und Adressen
// Heutiges Datum als ISO-Text.
function zeitHeuteIso() { return iso(heute.getFullYear(), heute.getMonth() + 1, heute.getDate()); }
// Gewählter Tag im Bereich Zeit (Start heute); geht nur geprüft über zeitParameter hinein.
let zeitDatum = zeitHeuteIso();
// Neuer Kalendertag bei offener App: stand der gewählte Tag (und mit ihm Monat und Jahr) auf dem bisherigen heute, rückt er auf das neue heute.
// Ein anderer gewählter Tag bleibt, damit nichts unter dem Finger wegspringt.
// Monat und Jahr rücken auch bei einem anderen gewählten Tag mit, solange sie auf dem laufenden Monat stehen (gewollt: der laufende Monat bleibt der laufende).
// Nicht das Jahr, das die Adresse einer Jahresseite nennt (#/jahr/2026): Die Anzeige muss der Adresse folgen, wie nach einem Neuladen.
function zeitNachziehen(bisherHeuteIso) {
  if (zeitDatum === bisherHeuteIso) zeitDatum = zeitHeuteIso();
  if (adressJahr(seitenName(), hashTeile()[1]) === null && jahr === +bisherHeuteIso.slice(0, 4) && monat === +bisherHeuteIso.slice(5, 7)) { jahr = heute.getFullYear(); monat = heute.getMonth() + 1; }
}
// Adresse eines Zeit-Reiters zu einem Datum: #/tag/D, #/woche/<KW-Jahr>/<KW>, #/monat/J/M.
function zeitAdresse(seite, t) {
  if (seite === "tag") return `#/tag/${t}`;
  if (seite === "woche") return "#/woche/" + kwJahr(isoZuDatum(t)).join("/");
  return `#/monat/${+t.slice(0, 4)}/${+t.slice(5, 7)}`;
}
// Übernimmt beim Zeichnen von Tag, Woche oder Monat das Datum aus der Adresse (Regeln oben) und setzt jahr und monat mit (Spielraum, Export).
// Rückgabe: das gültige Datum.
function zeitAnkommen() {
  zeitDatum = zeitDatumFuer(hashTeile(), zeitDatum, zeitHeuteIso());
  jahr = +zeitDatum.slice(0, 4); monat = +zeitDatum.slice(5, 7);
  return zeitDatum;
}
// Öffnet den Tag zum Bearbeiten (#/tag/D/bearbeiten): Blatt am Handy, Spalte am Rechner, Fokus auf deren Überschrift.
// Die Adresse verliert danach „/bearbeiten“, damit das Neuzeichnen nach dem Speichern das Blatt nicht wieder öffnet.
async function zeitBearbeitenOeffnen(d) {
  history.replaceState(history.state, "", zeitAdresse("tag", d));
  await tagBearbeiten(d, false, nachtragNehmen(d));
  formularFokus();
}
// Bringt das eben geöffnete Formular des Tages (Spalte oder Blatt) ins Bild und setzt den Fokus auf seine Überschrift.
// Gerollt wird nur, wenn die Überschrift nicht ganz im Fenster steht: zwischen 900 und 1179 px liegt die Spalte unter der Ansicht (grundlage.css),
// ohne Rollen öffnete „Für diesen Tag eintragen“ unsichtbar (Fehler 09.12.2026). Ohne „smooth“: springt sofort, auch bei „Bewegung reduzieren“.
// Steht der Fokus schon auf einem Feld im Formular (neuer Block nach „+ neuer Eintrag“, der Browser hat dorthin gerollt), bleibt er dort.
function formularFokus() {
  const wurzel = document.querySelector(zeitDaneben() ? "#tag-daneben" : "#blatt-inh"), h3 = wurzel?.querySelector("h3");
  if (!h3 || wurzel !== document.activeElement && wurzel.contains(document.activeElement)) return;
  if (wurzel.id === "blatt-inh") wurzel.scrollTop = 0;   // ein ersetztes Blatt behält seinen Bildlauf; die klebende Überschrift ist immer sichtbar, rollt also nie
  const r = h3.getBoundingClientRect();
  if (r.top < 0 || r.bottom > innerHeight) (h3.closest(".card") || h3).scrollIntoView({block: "start"});   // die ganze Karte, nicht die Überschrift am Fensterrand
  h3.tabIndex = -1; ueberschriftFokus(h3, {preventScroll: true});
}

// ---- Blättern, Heute, Kalender
// Blättert den aktuellen Zeit-Reiter um r (−1 zurück, +1 vor); der Monat öffnet dabei oben (Entscheidung vom 19.11.2026).
async function zeitBlaettern(r) {
  const seite = document.body.dataset.seite;
  if (!ZEIT_SEITEN.includes(seite) || !(await zeitVerwerfenOk())) return;
  zeitDatum = zeitBlaetternDatum(seite, zeitDatumFuer(hashTeile(), zeitDatum, zeitHeuteIso()), r);   // vom gezeigten Zeitraum aus: bei offener Eingabe zog zeitNachziehen zeitDatum schon weiter
  zeitGehen(seite);
}
// „Heute“ (Knopf und Taste T): heute im aktuellen Reiter; nur der Monat holt den heutigen Tag in die Mitte.
async function zeitHeute() {
  const seite = document.body.dataset.seite;
  if (!ZEIT_SEITEN.includes(seite) || !(await zeitVerwerfenOk())) return;
  zeitDatum = zeitHeuteIso();
  if (seite === "monat") window.scrollHeute = true;
  zeitGehen(seite);
}
// Öffnet den Kalender des Geräts für das Datumsfeld im Kopf.
function zeitKalender(feld) { kalenderOeffnen(feld); }
// Im Kalender gewähltes Datum: wird zeitDatum, der Reiter bleibt. Ein ungültiges Datum (leer, außerhalb 1970 bis 2200) ändert nichts.
async function zeitKalenderDatum(t) {
  const seite = document.body.dataset.seite;
  if (!ZEIT_SEITEN.includes(seite) || !zeitParameter(["tag", t], zeitHeuteIso()).gueltig || !(await zeitVerwerfenOk())) return;
  zeitDatum = t;
  zeitGehen(seite);
}
// Öffnet die Adresse zu zeitDatum; ist sie schon offen, wird nur neu gezeichnet.
function zeitGehen(seite) {
  const ziel = zeitAdresse(seite, zeitDatum);
  if (location.hash === ziel) zeigen(); else location.hash = ziel;
}
// Tastengriff für Tag, Woche und Monat: ← und → blättern, T springt zu heute. Nicht in der Reiterleiste, nicht in der Spalte und nicht mit Alt, Strg
// oder Cmd (Alt+← ist „Zurück“ im Browser). Rückgabe true, wenn die Taste verbraucht ist.
function zeitTaste(e) {
  if (!ZEIT_SEITEN.includes(document.body.dataset.seite) || e.altKey || e.ctrlKey || e.metaKey || document.activeElement?.closest("[role=tablist], #tag-daneben")) return false;
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") { zeitBlaettern(e.key === "ArrowLeft" ? -1 : 1); return true; }
  if (e.key === "t" || e.key === "T") { zeitHeute(); return true; }
  return false;
}

// ---- Wischen (nur Tag, Woche, Monat; ohne Animation)
let wischAnfang = null;
// Rollt ein Bereich zwischen Ziel und #inhalt selbst waagrecht (breite Karte, Diagramm)? Dann gehört die Geste ihm; so braucht nicht jede neue Karte eine Klasse in WISCH_NICHT.
function wischRolltSelbst(ziel) {
  for (let e = ziel; e && e.id !== "inhalt"; e = e.parentElement) if (e.scrollWidth > e.clientWidth && /auto|scroll/.test(getComputedStyle(e).overflowX)) return true;
  return false;
}
// Merkt den Anfang einer Geste mit Finger oder Stift, außer im Blatt, in Feldern, Tabellen, rollenden Bereichen, Reitern, in der Spalte und am Rand (Zurück-Gesten von iOS
// und Android). Ein zweiter Finger (Zoomen) verwirft die Geste.
function wischStart(e) {
  wischAnfang = e.isPrimary && ZEIT_SEITEN.includes(document.body.dataset.seite) && ["touch", "pen"].includes(e.pointerType) && !$("#blatt").classList.contains("auf")
    && !e.target.closest(WISCH_NICHT) && !wischRolltSelbst(e.target) && e.clientX >= WISCH_RAND && e.clientX <= innerWidth - WISCH_RAND
    ? {x: e.clientX, y: e.clientY, t: e.timeStamp, id: e.pointerId, auswahl: String(getSelection() || "")} : null;
}
// Richtung einer fertigen Geste a→e: 1 = vor (nach links gewischt), -1 = zurück, 0 = keine (unter 60 px, nicht doppelt so weit wie senkrecht oder ab 600 ms).
function wischRichtung(a, e) {
  const dx = e.clientX - a.x, dy = e.clientY - a.y;
  return Math.abs(dx) >= WISCH_STRECKE && Math.abs(dx) > 2 * Math.abs(dy) && e.timeStamp - a.t < WISCH_DAUER_MS ? (dx < 0 ? 1 : -1) : 0;
}
// Blättert am Ende der Geste desselben Zeigers; nicht, wenn dabei Text markiert wurde (eine schon vorher bestehende, unveränderte Markierung sperrt nicht).
function wischEnde(e) {
  const a = wischAnfang;
  if (!a || e.pointerId !== a.id) return;
  wischAnfang = null;
  const auswahl = String(getSelection() || "");
  const r = auswahl && auswahl !== a.auswahl ? 0 : wischRichtung(a, e);
  if (r) zeitBlaettern(r);
}
// Bindet das Wischen an ein Element (#inhalt); ein abgebrochener Zeiger (Scrollen) löst nichts aus.
function zeitWischen(feld) {
  feld.addEventListener("pointerdown", wischStart);
  feld.addEventListener("pointerup", wischEnde);
  feld.addEventListener("pointercancel", () => { wischAnfang = null; });
}

// ---- Am Rechner: Tag rechts daneben (#tag-daneben, außerhalb von #inhalt, damit Eingaben das Neuzeichnen überstehen)
// Steht das Formular rechts daneben? Nur im Design „web“ auf der Seite Tag; sonst das Blatt. Woche und Monat springen beim Tipp zur Seite Tag (K2, 25.11.2026).
function zeitDaneben() { return document.body.dataset.design === "web" && document.body.dataset.seite === "tag"; }
// Leert und versteckt die Spalte (Bereich Zeit verlassen, Wechsel aufs Handy-Design); ohne Rückfrage, ein Seitenwechsel lässt sich nicht aufhalten.
function zeitDanebenZu() {
  const s = $("#tag-daneben");
  s.hidden = true; s.innerHTML = ""; delete s.dataset.geaendert; delete s.dataset.d; delete s.dataset.geparkt;
}
// Bringt die Spalte in Einklang mit Seite und Design. Am Handy auf der Seite Tag wird eine Spalte mit ungesicherten Eingaben nur versteckt (geparkt):
// Ein Fenster, das über die Grenze schmaler und wieder breiter wird, darf keine Eingaben verlieren. Am Rechner kommt sie für denselben Tag zurück; sonst wie zeitDanebenZu.
function zeitSpalteAnpassen() {
  const s = $("#tag-daneben");
  if (zeitDaneben()) {
    if (s.dataset.geparkt && s.dataset.d !== zeitDatum) zeitDanebenZu();      // am Handy weitergeblättert: das Formular gehört zu einem anderen Tag
    else if (s.dataset.geparkt) { delete s.dataset.geparkt; s.hidden = false; }
    return;
  }
  if (document.body.dataset.seite === "tag" && (s.dataset.geparkt || !s.hidden && s.dataset.geaendert)) { s.hidden = true; s.dataset.geparkt = 1; return; }
  zeitDanebenZu();
}
// Rückfrage vor dem Verwerfen ungesicherter Eingaben am Tag d (ISO), für Spalte und Blatt; Versprechen, true = verwerfen.
function zeitVerwerfenFrage(d) {
  return frage(`Änderungen am ${d.slice(8)}.${d.slice(5, 7)}. verwerfen?\n\nSie sind noch nicht gespeichert.`, ZEIT_VERWERFEN_JA, true, null, ZEIT_VERWERFEN_NEIN);
}
// Dieselbe Rückfrage für Blätter ohne Tag (Abschnitt); Versprechen, true = verwerfen.
const EINGABEN_VERWERFEN_FRAGE = "Änderungen verwerfen?\n\nSie sind noch nicht gespeichert.";
const eingabenVerwerfenFrage = () => frage(EINGABEN_VERWERFEN_FRAGE, ZEIT_VERWERFEN_JA, true, null, ZEIT_VERWERFEN_NEIN);
// Fragt vor dem Wechsel des Tages, wenn die Spalte ungesicherte Änderungen hat. Rückgabe true, wenn weitergehen darf.
async function zeitVerwerfenOk() {
  const s = $("#tag-daneben");
  if (s.hidden || !s.dataset.geaendert) return true;
  const ok = await zeitVerwerfenFrage(s.dataset.d);
  if (ok) delete s.dataset.geaendert;
  return ok;
}
// Markiert den gewählten Tag links (Klasse gew, aria-current="date"), nur wenn die Spalte daneben steht. Die Einträge darunter (.einzel) gehören
// zum selben Tag, gewählt ist nur seine Zeile.
function zeitMarkieren() {
  document.querySelectorAll(ZEIT_TAGE).forEach(e => {
    const an = zeitDaneben() && e.dataset.d === zeitDatum && !e.classList.contains("einzel");
    e.classList.toggle("gew", an);
    if (an) e.setAttribute("aria-current", "date"); else e.removeAttribute("aria-current");
  });
}
// Nach jedem Zeichnen von Tag, Woche oder Monat: Tage antippbar machen, den gewählten markieren und die Spalte auf zeitDatum bringen
// (nur wenn sie einen anderen Tag zeigt, sonst gingen Eingaben verloren).
function zeitSpalte() {
  document.querySelectorAll(ZEIT_TAGE).forEach(e => e.onclick = () => zeitTagWaehlen(e.dataset.d));
  zeitMarkieren();
  const s = $("#tag-daneben");
  if (zeitDaneben() && (s.hidden || s.dataset.d !== zeitDatum)) tagBearbeiten(zeitDatum);
}
// Tippen oder Enter auf einen Tag links: am Rechner wird er zeitDatum und steht in der Spalte, am Handy öffnet das Blatt.
async function zeitTagWaehlen(d) {
  if (!zeitDaneben()) return tagBearbeiten(d);
  if (d === zeitDatum && !$("#tag-daneben").hidden) return;
  if (!(await zeitVerwerfenOk())) return;
  zeitDatum = d; zeitMarkieren();
  return tagBearbeiten(d);
}
