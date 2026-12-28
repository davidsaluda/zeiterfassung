"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Rückgängig-Leiste (#rueck, funktionen.md 1): nach Speichern, Leeren, Planen, Kommen, Gehen und „Wieder nach Regel“ (Urlaub) eine Stufe zurück, per Knopf oder Strg+Z / ⌘+Z.
// Sie bleibt 15 s; solange Maus oder Fokus darin sind, wartet sie (WCAG 2.2.1) und läuft danach 5 s weiter, nach 55 s schließt sie immer
// (der Dienst nimmt Rückgängig bis 60 s an). Beim Schließen erfährt der Dienst das Ende, damit das Synchronisieren nicht wartet.
// Ein offenes Blatt verdeckt sie (grundlage.css), ihre Uhr wartet dann bis höchstens 55 s; nach dem Schließen des Blatts steht sie noch 15 s, damit man sie sicher sieht.
const RUECK_MS = 15000, RUECK_NACH_MS = 5000, RUECK_NACH_BLATT_MS = 15000, RUECK_HOECHSTENS_MS = 55000;
const RUECK_LUFT = 8;                                                     // px zwischen einem frei gerollten Tag und der Leiste
// Ansage für den Bildschirmleser: Strg+Z nur, wo Maus oder Trackpad da sind (dann meist auch eine Tastatur); am Touch-Gerät ohne beides der Knopf (Abnahme 16.12.2026, TalkBack)
const RUECK_ANSAGE_TOUCH = "Rückgängig über den Knopf „Rückgängig“ möglich.";
const RUECK_ANSAGE = "Rückgängig mit Strg+Z möglich.", RUECK_ABGELAUFEN = "Rückgängig ist abgelaufen.", RUECK_GEMACHT = "Rückgängig gemacht.";
const RUECK_KORB = "Papierkorb öffnen";                                 // U12: nach Leeren und Löschen der Weg zu „Gelöschte Tage (Papierkorb)“, steht neben Rückgängig
// Ansage nach einer Aktion: mit feinem Zeiger (Maus, Trackpad) der Tastaturkürzel, sonst der Knopf.
const rueckAnsage = () => window.matchMedia?.("(any-pointer: fine)").matches ? RUECK_ANSAGE : RUECK_ANSAGE_TOUCH;
let rueckId = null, rueckUhr = null, rueckEnde = 0, rueckBeobachter = null;

// Zeigt die Leiste für die Antwort einer Aktion ({rueckgaengig: {id, text}}); text ersetzt den Text des Dienstes (etwa „Tag geleert.“).
// korb: die Aktion hat einen Tag geleert oder einen Eintrag gelöscht; dann steht dazu der Link „Papierkorb öffnen“ (nur mit Seite Sicherung).
// Rückgabe false, wenn die Aktion nichts geändert hat (rueckgaengig fehlt oder ist null): dann zeigt der Aufrufer seine Meldung selbst.
function rueckgaengigZeigen(antwort, text, korb = false) {
  if (!antwort?.rueckgaengig) return false;
  rueckSchliessen(false);
  const leiste = $("#rueck"), t = document.createElement("span"), sr = document.createElement("span"), knopf = document.createElement("button");
  t.textContent = festText(text || antwort.rueckgaengig.text);                 // „08:00 bis 10:30 Uhr“, „02:00 Std.“ je eine Zeile
  sr.className = "sr"; sr.textContent = " " + rueckAnsage();
  knopf.type = "button"; knopf.className = "leise"; knopf.dataset.klick = "rueckgaengig"; knopf.textContent = "Rückgängig";
  leiste.hidden = false;                                                  // erst sichtbar, dann der Text: sonst sagt VoiceOver ihn nicht immer an
  rueckId = antwort.rueckgaengig.id; rueckEnde = Date.now() + RUECK_HOECHSTENS_MS;
  const teile = korb && !navWeg("sicherung") ? [t, sr, rueckKorbLink(), knopf] : [t, sr, knopf];
  const id = rueckId; requestAnimationFrame(() => { if (rueckId === id) leiste.replaceChildren(...teile); });
  rueckHoeheVerfolgen(leiste);
  rueckWarten(RUECK_MS);
  return true;
}
// Link „Papierkorb öffnen“ der Leiste (Seite Sicherung, Karte „Gelöschte Tage (Papierkorb)“).
function rueckKorbLink() {
  const a = document.createElement("a");
  a.href = "#/sicherung"; a.className = "rueck-korb"; a.textContent = RUECK_KORB;
  return a;
}
// Hält --rueck-h (Platz unter der Fußzeile, grundlage.css) auf der Höhe der Leiste, auch wenn ihr Text umbricht oder die Schrift wächst; ausgeblendet fällt er weg.
function rueckHoeheVerfolgen(leiste) {
  rueckBeobachter ??= new ResizeObserver(() => leiste.hidden ? document.body.style.removeProperty("--rueck-h") : document.body.style.setProperty("--rueck-h", leiste.offsetHeight + "px"));
  rueckBeobachter.observe(leiste);
}
// Stellt die Uhr der Leiste: nach ms schließt sie, außer Maus oder Fokus sind darin (dann noch einmal 5 s), spätestens nach 55 s ab der Aktion.
// Steht ein Blatt offen, wartet sie bis zu den 55 s (dann läuft sie ab, auch verdeckt); rueckNachBlatt() stellt sie beim Schließen des Blatts neu.
function rueckWarten(ms) {
  clearTimeout(rueckUhr);
  rueckUhr = setTimeout(() => {
    if (Date.now() >= rueckEnde) { rueckSchliessen(true); toast(RUECK_ABGELAUFEN); return; }
    if (blattOffen()) { rueckWarten(rueckEnde - Date.now()); return; }
    if ($("#rueck").matches(":hover, :focus-within")) rueckWarten(Math.min(RUECK_NACH_MS, rueckEnde - Date.now()));
    else rueckSchliessen(true);
  }, ms);
}
// Ruft blattZu() nach dem Schließen eines Blatts: Die Leiste war verdeckt und steht jetzt noch 15 s (höchstens bis 55 s ab der Aktion).
function rueckNachBlatt() { if (rueckId) rueckWarten(Math.min(RUECK_NACH_BLATT_MS, rueckEnde - Date.now())); }
// Schließt die Leiste; melden: dem Dienst das Ende sagen (Fehler egal, nach 60 s verfällt es dort ohnehin). Rückgabe: erfüllt, wenn der Dienst es weiß.
function rueckSchliessen(melden) {
  clearTimeout(rueckUhr);
  const id = rueckId;
  rueckId = null; $("#rueck").hidden = true; $("#rueck").replaceChildren();
  return melden && id ? api("POST", "/rueckgaengig/ende", {id}).catch(() => {}) : Promise.resolve();
}
// Am Handy: rollt die Seite so weit, dass die Elemente (der geänderte Tag und seine Knöpfe) über der Leiste stehen (bfc-20); den Platz dafür gibt die
// Fußzeile. Erst nach zwei Frames, weil die Leiste ihren Text im nächsten Frame bekommt. Am Rechner steht die Leiste über dem Inhalt, dort rollt nichts.
function rueckFreiRollen(...elemente) {
  if (document.body.dataset.design !== "handy") return;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const leiste = $("#rueck"), da = elemente.filter(e => e?.isConnected);
    if (!da.length || leiste.hidden) return;
    const ueber = Math.max(...da.map(e => e.getBoundingClientRect().bottom)) + RUECK_LUFT - leiste.getBoundingClientRect().top;
    if (ueber > 0) scrollBy(0, ueber);
  }));
}
// Knopf „Rückgängig“ und Strg+Z: stellt die Tage (und die Stempeluhr) der letzten Aktion zurück, zeichnet neu und setzt den Fokus auf den Tag (am Rechner auch die Spalte).
// Fehler (inzwischen geändert, abgelaufen) als Meldung; die Leiste schließt in jedem Fall.
async function rueckgaengig() {
  const id = rueckId;
  if (!id) return;
  rueckSchliessen(false);
  try { await api("POST", "/rueckgaengig", {id}); }
  catch (e) { toastFehler(e.message); return; }
  toast(RUECK_GEMACHT);
  if (seitenName() !== "start") await stempelLaden();                          // der Live-Stand holt die Uhr in zeigen() selbst
  await zeigen();
  const s = $("#tag-daneben");
  if (zeitDaneben() && !s.hidden) await tagBearbeiten(s.dataset.d);              // die Spalte zeigt den zurückgestellten Stand
  [...document.querySelectorAll(`#inhalt [data-d="${zeitDatum}"]`)].find(e => e.offsetParent)?.focus({preventScroll: true});
}
// Strg+Z / ⌘+Z bei offener Leiste (nicht beim Tippen in ein Feld, das prüft der Aufrufer vorher). Rückgabe true, wenn die Taste verbraucht ist.
// Nicht bei offenem Blatt: Dort ist die Leiste verdeckt, nichts soll unsichtbar zurückgestellt werden.
function rueckTaste(e) {
  if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== "z" || $("#rueck").hidden || blattOffen()) return false;
  e.preventDefault(); rueckgaengig();
  return true;
}
