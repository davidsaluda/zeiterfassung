"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Reiter „Krank“: Phasen zusammenhängender Kranktage mit Attest-Status (bis 3 Tage ohne Attest), dazu Einträge vor „Erfassung gültig ab“.
// Zeitraum einer Krankheitsphase als Text.
const krankZeitraum = p => p.von === p.bis ? p.von_text : `${p.von_text.slice(0, 6)}–${p.bis_text}`;
// Ein Tag als Chip; ein nicht gezählter Tag ist grau und sagt es auch dem Screenreader.
const krankTag = d => `<span class="${d.zaehlt ? "" : "aus"}">${esc(d.wt)} ${esc(d.datum)}${d.zaehlt ? "" : '<span class="sr">, zählt nicht</span>'}</span>`;
// Zeile unter dem Kopf einer Phase (gezählte Tage, im Dienst, Notiz); leer, wenn es nichts zu sagen gibt.
function krankPhaseInfo(p) {
  const teile = [p.tage ? tage(p.tage) + " krank" : "", p.im_dienst ? p.im_dienst + " im Dienst" : "", p.notiz ? esc(p.notiz) : ""].filter(Boolean);
  return teile.length ? `<div class="phase-info">${teile.join(" · ")}</div>` : "";
}
// Karte einer Phase mit Text und Farbe ihres Status; antippen öffnet den Monat ihres ersten Tages.
function krankPhase(p, [txt, kl]) {
  return `<a class="phase" href="#/monat/${jahr}/${+p.von.slice(5, 7)}"><div class="phase-kopf"><b>${krankZeitraum(p)}</b><span class="chip-s ${kl}">${txt}${p.status === "attest" ? " " + esc(p.attest.slice(0, 6)) : ""}</span></div>
    ${krankPhaseInfo(p)}<div class="phase-tage">${p.tage_liste.map(krankTag).join("")}</div></a>`;
}
// Einträge vor „Erfassung gültig ab“ (R6): bleiben sichtbar, grau, mit dem Hinweis des Kerns; sie zählen nicht und bilden keine Phase.
function krankVorBeginn(liste) {
  const vor = liste.filter(e => e.vor_beginn);
  if (!vor.length) return "";
  return karteMitTitel("kr-vor-t", esc(vor[0].hinweis), `<div class="phase-tage">${vor.map(e => `<span class="aus">${esc(e.wt)} ${esc(e.datum)}<span class="sr">, zählt nicht</span></span>`).join("")}</div>
    <p class="hinweis">Sie zählen nicht mit. Kranktage vor Beginn gehören in den Startwert.</p>`, {klasse: "vor-beginn"});
}
// Hauptknopf oben in der ersten Karte (wie „Urlaub planen“ in seiner Karte): öffnet das Kalender-Blatt aus „Urlaub planen“ als „Krank eintragen“ (Zeitraum von–bis, Attest-Datum).
const KRANK_KNOPF = `<div class="knoepfe"><button type="button" class="prim kr-neu" ${kl("krankEintragen")}>Krank eintragen</button></div>`;
// Öffnet das Blatt „Krank eintragen“ (planBlattOeffnen im Baustein planblatt.js).
const krankEintragen = () => planBlattOeffnen(true);
// Kennzahl-Feld im Raster: Zahl oben, Text darunter, optional ein kurzer Zusatz.
const krankZahl = (wert, text, zusatz = "") => `<div><b>${wert}</b><span>${text}</span>${zusatz}</div>`;
// Seite „Krank“: Kennzahlen, Warnung bei fehlendem Attest, Phasen, Einträge vor Beginn der Erfassung.
async function seiteKrank() {
  const k = await api("GET", `/krank/${jahr}`);
  // Text und Farbe je Status einer Phase; jeder Wert aus bericht.KRANK_STATUS braucht einen Eintrag, sonst bricht die Seite.
  const STATUS = {attest: ["Attest abgegeben", "ok"], ohne: ["ohne Attest (bis 3 Tage)", "mut"], fehlt: ["Attest fehlt", "rot"], dienst: ["Krank im Dienst", "mut"], frei: ["zählt nicht (kein Arbeitstag)", "mut"]};
  const karten = k.phasen.map(p => krankPhase(p, STATUS[p.status])).join("") || leerHtml(k.liste.length ? "Seit Beginn der Erfassung keine Krankmeldungen." : `Keine Krankmeldungen in ${jahr}.`);
  const warn = k.attest_fehlt ? `<div class="card kachel warnungen"><span class="warn">${tage(k.attest_fehlt)} ohne Attest nach den ersten 3 Kranktagen. Bitte Attest-Datum eintragen.</span></div>` : "";
  return karteMitTitel("kr-zahlen-t", `Kranktage ${jahr}`, `${KRANK_KNOPF}<div class="raster">${krankZahl(k.kranktage, "Kranktage")}${k.krank_start > 0 ? krankZahl(k.krank_start, "aus Startwerten") : ""}${krankZahl(k.attest, "mit Attest")}
    ${krankZahl(k.ohne_attest, "ohne Attest")}${krankZahl(k.im_dienst, "Krank im Dienst", "<small>kein Kranktag</small>")}</div>`)
    + warn + karteMitTitel("kr-phasen-t", `Krankheitsphasen ${jahr}`, `<div class="phasen">${karten}</div>
    <p class="hinweis">Eine Phase sind zusammenhängende Kranktage. Wochenenden und freie Tage unterbrechen sie nicht. Bis 3 Tage gehen ohne Attest. Tippe auf eine Phase, um den Monat zu öffnen. Mehrere Kranktage am Stück trägst du über „Krank eintragen“ ein. Das Attest-Datum gilt für die ganze Phase.</p>`)
    + krankVorBeginn(k.liste);
}
