"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Reiter „Krank“: Phasen zusammenhängender Kranktage mit Attest-Status (bis 3 Tage ohne Attest), dazu Einträge vor „Erfassung gültig ab“.
// Zeitraum einer Krankheitsphase als Text.
const krankZeitraum = p => p.von === p.bis ? p.von_text : `${p.von_text.slice(0, 6)}–${p.bis_text}`;
// Ein Tag als Chip: gezählt in der Krank-Farbe, „Krank im Dienst“ grau mit sichtbarem „im Dienst“, ein anderer nicht gezählter Tag grau; der Screenreader
// hört jeweils, warum der Tag nicht zählt (nicht nur über die Farbe).
function krankTag(d) {
  const text = `${esc(d.wt)} ${esc(d.datum)}`;
  if (d.dienst) return `<span class="dienst">${text} <small>im Dienst</small><span class="sr">, kein Kranktag</span></span>`;
  return d.zaehlt ? `<span>${text}</span>` : `<span class="aus">${text}<span class="sr">, zählt nicht</span></span>`;
}
// Zeile unter dem Kopf einer Phase (gezählte Tage, im Dienst, Notiz); leer, wenn es nichts zu sagen gibt.
function krankPhaseInfo(p) {
  const teile = [p.tage ? tage(p.tage) + " krank" : "", p.im_dienst ? p.im_dienst + " im Dienst" : "", p.notiz ? esc(p.notiz) : ""].filter(Boolean);
  return teile.length ? `<div class="phase-info">${teile.join(" · ")}</div>` : "";
}
// Status einer Phase, bei denen das Attest nachgetragen werden kann (U6, Plan 09.12.2026): „Attest fehlt“ und „ohne Attest“.
const ATTEST_NACHTRAGEN = ["fehlt", "ohne"], ATTEST_KNOPF = "Attest-Datum eintragen";
// Kennung des Knopfs „Attest-Datum eintragen“ der Phase ab von (Ziel von krankPhaseZeigen).
const attestKnopfId = von => `kr-attest-${von}`;
// Karte einer Phase mit Text und Farbe ihres Status; antippen öffnet den Monat ihres ersten Tages. Fehlt das Attest, steht der Knopf
// „Attest-Datum eintragen“ unten in derselben Kachel (Hülle .phase-mit-attest), nicht im Link: ein Knopf in einem Link ist ungültig und für Screenreader doppelt.
function krankPhase(p, [txt, klasse]) {
  const karte = `<a class="phase" href="#/monat/${+p.von.slice(0, 4)}/${+p.von.slice(5, 7)}"><div class="phase-kopf"><b>${esc(krankZeitraum(p))}</b><span class="chip-s ${klasse}">${txt}${p.status === "attest" ? " " + esc(p.attest.slice(0, 6)) : ""}</span></div>
    ${krankPhaseInfo(p)}<div class="phase-tage">${p.tage_liste.map(krankTag).join("")}</div></a>`;
  if (!ATTEST_NACHTRAGEN.includes(p.status)) return karte;
  return `<div class="phase-mit-attest">${karte}<div class="knoepfe"><button type="button" class="leise" id="${attestKnopfId(esc(p.von))}" ${kl("attestBlatt", p.von, p.bis)} aria-label="${ATTEST_KNOPF}: ${esc(krankZeitraum(p))}">${ATTEST_KNOPF}</button></div></div>`;
}
// Warnkarte „Attest fehlt“: zu viele Tage ohne Attest (Text rot wie die Warnung im Planblatt), mit Knopf zur ersten Phase, in der es fehlt.
function krankWarnung(k) {
  const erste = k.phasen.find(p => p.status === "fehlt");
  const knopf = erste ? `<div class="knoepfe"><button type="button" ${kl("krankPhaseZeigen", erste.von)}>Zur Phase ${esc(krankZeitraum(erste))}</button></div>` : "";
  return karteMitTitel("kr-warn-t", "Attest fehlt", `<p class="hinweis rot">${tage(k.attest_fehlt)} ohne Attest nach den ersten 3 Kranktagen. Bitte Attest-Datum eintragen.</p>${knopf}`, {klasse: "warnungen"});
}
// Holt den Knopf „Attest-Datum eintragen“ der Phase ab von ins Bild und setzt den Fokus darauf.
function krankPhaseZeigen(von) {
  const k = document.getElementById(attestKnopfId(von));
  k?.scrollIntoView({block: "center"}); k?.focus({preventScroll: true});
}
// Blatt „Attest-Datum eintragen“ für die Krankheitsphase von–bis (ein Datumsfeld, gilt für alle Tage der Phase).
function attestBlatt(von, bis) {
  blatt(`<h3>${ATTEST_KNOPF}</h3><p class="hinweis">Gilt für alle Tage der Krankheitsphase ab ${esc(de(von))}.</p>
    <label for="at-datum">Attest abgegeben am</label><input id="at-datum" type="date">
    <div id="at-fehler"></div><div class="knoepfe"><button class="prim" id="at-ok">Speichern</button><button id="at-zu">${TAG_SCHLIESSEN}</button></div>`);
  blattWachen(eingabenVerwerfenFrage);
  $("#at-zu").onclick = blattZu;
  $("#at-ok").onclick = gesperrt(() => attestSpeichern(von, bis, $("#at-datum").value));
}
const ATTEST_OHNE_DATUM = "Bitte das Datum des Attests wählen.", ATTEST_KEIN_KRANKTAG = "Die Phase hat keinen Kranktag mehr. Bitte die Seite neu laden.";
// Tage von–bis aus GET /monat, Monat für Monat (eine Phase kann über das Monatsende gehen).
async function phaseTage(von, bis) {
  const tage = [];
  for (let j = +von.slice(0, 4), m = +von.slice(5, 7); j * 100 + m <= +bis.slice(0, 4) * 100 + +bis.slice(5, 7); m === 12 ? (j++, m = 1) : m++)
    tage.push(...(await api("GET", `/monat/${j}/${m}`)).tage.filter(t => t.datum >= von && t.datum <= bis));
  return tage;
}
// Tage, an denen das Attest gespeichert wird: der erste Kranktag und der erste nach jedem „Krank im Dienst“. Die Seite hält „Krank im Dienst“ in der
// Phase (bericht._krank_phase), der Dienst trennt dort (routen_zeiten.krank_phase) und setzt das Attest nur für sein Teilstück.
function attestTage(tage) {
  let neu = true;
  return tage.filter(t => {
    const erster = neu && KRANK_ARTEN.includes(t.art);
    if (erster) neu = false;
    else if (t.art === "krank_dienst") neu = true;
    return erster;
  });
}
// Speichert das Attest der Phase von–bis über PUT /tag an den attestTage mit deren vollem Stand (Art „Krank mit Attest“ wie im Tagesblatt); der Dienst
// setzt es für alle Tage ihres Teilstücks (routen_zeiten.attest_fuer_phase). Rückgabe true, wenn gespeichert; ein Fehler steht im Blatt, das Datum bleibt.
async function attestSpeichern(von, bis, attest) {
  const box = $("#at-fehler");
  if (!attest) { formFehler(box, ATTEST_OHNE_DATUM, {feld: $("#at-datum")}); return false; }
  try {
    const ziele = attestTage(await phaseTage(von, bis));
    if (!ziele.length) { formFehler(box, ATTEST_KEIN_KRANKTAG, {knopf: $("#at-ok")}); return false; }   // sonst würde PUT einen anderen Tag zu Krank machen
    for (const z of ziele)
      await api("PUT", "/tag", {datum: z.datum, ho: z.ho, dst: z.dst, art: "krank_attest", notiz: z.notiz, konto: z.konto, freigabe: z.freigabe, attest});
    blattZuOhneFrage(); toast("Attest eingetragen."); await zeigen();
    return true;
  } catch (e) { formFehler(box, e.message, {knopf: $("#at-ok")}); return false; }
}
// Einträge vor „Erfassung gültig ab“ (R6): bleiben sichtbar, grau, mit dem Hinweis des Kerns; sie zählen nicht und bilden keine Phase.
function krankVorBeginn(liste) {
  const vor = liste.filter(e => e.vor_beginn);
  if (!vor.length) return "";
  return karteMitTitel("kr-vor-t", esc(vor[0].hinweis), `<div class="phase-tage">${vor.map(e => `<span class="aus">${esc(e.wt)} ${esc(e.datum)}<span class="sr">, zählt nicht</span></span>`).join("")}</div>
    <p class="hinweis">Sie zählen nicht mit. Kranktage vor Beginn gehören in den Startwert.</p>`, {klasse: "vor-beginn"});
}
// Hauptknopf der ersten Karte unter den Kennzahlen (wie „Urlaub planen“ in seiner Karte): öffnet das Kalender-Blatt aus „Urlaub planen“ als „Krank eintragen“ (Zeitraum von–bis, Attest-Datum).
const KRANK_KNOPF = `<div class="knoepfe"><button type="button" class="prim kr-neu" ${kl("krankEintragen")}>Krank eintragen</button></div>`;
// Öffnet das Blatt „Krank eintragen“ (planBlattOeffnen im Baustein planblatt.js).
const krankEintragen = () => planBlattOeffnen(true);
// Kennzahlen der ersten Karte als Name/Wert-Zeilen wie in der Karte Erholungsurlaub; „aus Startwerten“ nur, wenn es welche gibt.
const krankZahlen = k => wertZeile("Kranktage", k.kranktage) + (k.krank_start > 0 ? wertZeile("aus Startwerten", k.krank_start) : "")
  + wertZeile("mit Attest", k.attest) + wertZeile("ohne Attest", k.ohne_attest) + wertZeile("Krank im Dienst <small>(kein Kranktag)</small>", k.im_dienst);
// Erklärt die Markierung „im Dienst“ an den Tagen einer Phase; steht über den Phasen, nah am Chip, und nur, wenn eine Phase solche Tage hat.
const KRANK_IM_DIENST_ERKLAERT = `<p class="hinweis">„im Dienst“ heißt Krank im Dienst: Du hast gearbeitet, der Tag ist kein Kranktag.</p>`;

// Seite „Krank“: Kennzahlen, Warnung bei fehlendem Attest, Phasen, Einträge vor Beginn der Erfassung; ein Jahr ganz vor dem Erfassungsbeginn nur mit dem Satz vorErfassungHtml.
async function seiteKrank() {
  const k = await api("GET", `/krank/${jahr}`);
  if (k.vor_erfassung_ab) return karteMitTitel("kr-zahlen-t", `Kranktage ${esc(jahr)}`, vorErfassungHtml(k.vor_erfassung_ab));   // Jahr ganz vor dem Erfassungsbeginn (16.12.2026): nur der Satz
  // Text und Farbe je Status einer Phase; jeder Wert aus bericht.KRANK_STATUS braucht einen Eintrag, sonst bricht die Seite.
  const STATUS = {attest: ["Attest abgegeben", "ok"], ohne: ["ohne Attest (bis 3 Tage)", "mut"], fehlt: ["Attest fehlt", "rot"], dienst: ["Krank im Dienst", "mut"], frei: ["zählt nicht (kein Arbeitstag)", "mut"]};
  const karten = k.phasen.map(p => krankPhase(p, STATUS[p.status])).join("") || leerHtml(k.liste.length ? "Seit Beginn der Erfassung keine Krankmeldungen." : `Keine Krankmeldungen in ${jahr}.`);
  const warn = k.attest_fehlt ? krankWarnung(k) : "";
  return karteMitTitel("kr-zahlen-t", `Kranktage ${jahr}`, krankZahlen(k) + KRANK_KNOPF)
    + warn + karteMitTitel("kr-phasen-t", `Krankheitsphasen ${jahr}`, `${k.phasen.some(p => p.im_dienst) ? KRANK_IM_DIENST_ERKLAERT : ""}<div class="phasen">${karten}</div>
    <p class="hinweis">Eine Phase sind zusammenhängende Kranktage. Wochenenden und freie Tage unterbrechen sie nicht. Bis 3 Tage gehen ohne Attest. Tippe auf eine Phase, um den Monat zu öffnen. Mehrere Kranktage am Stück trägst du über „Krank eintragen“ ein. Das Attest-Datum gilt für die ganze Phase.</p>`)
    + krankVorBeginn(k.liste);
}
