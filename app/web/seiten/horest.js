"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// ---- HO-Spielraum
// Rest in ganzen Tagen plus Stunden; unter einem Tag „weniger als 1 Tag“ statt „0 Tage und …“.
function tageText(t, std) { return t ? `etwa ${tage(t)} und ${std} Std.` : "weniger als 1 Tag"; }
// Erklärung als Popup: Knopf „?“ öffnet ein Fenster mit dem Text (HTML-Popover, ohne eigenes Skript; Schließen per Knopf, Esc oder Tipp daneben).
// Chrome bricht vor einem Knopf um, auch nach einem Wort-Verbinder; erst die nicht umbrechende Klammer mit Wort-Verbinder (U+2060) hält das „?“ am letzten Wort.
// thema: wofür die Erklärung gilt (Screenreader: sonst hießen alle Knöpfe der Karte gleich).
function hilfe(id, text, thema) {
  return `<span class="am-wort">&#8288;<button type="button" class="hilfe-knopf" popovertarget="h-${id}" aria-label="Erklärung zu ${thema}">?</button>
    <div id="h-${id}" popover class="hilfe-pop" role="dialog" aria-label="Erklärung: ${thema}"><p>${text}</p><button type="button" popovertarget="h-${id}" popovertargetaction="hide">Schließen</button></div></span>`;
}
// Karte „HO-Spielraum“ für einen Monat oder das Jahr: oben der Quote-Ring wie auf Monat (gemeinsamer Kopf), darunter wie viel Homeoffice noch möglich ist, mit Erklärungen und Rechenweg.
// b: Block aus /api/horest (monat_block, jahr_block); p: Prognose desselben Zeitraums (monat_prognose, jahr_prognose) oder null;
// wahl: Abschnitt „Büro pro Woche“ zeigen (nur die Jahr-Karte, die Annahme gilt fürs Jahr; Plan 12.12.2026, D14: kein eigener Kasten neben den Karten);
// qa: Antwort von /quote/ampel oder null. Ring und „Bei diesem Tempo“ färben wie Monat und Übersicht nach der Ampel des Zeitraums (quoteFarbe, Auftrag 19.12.2026).
function restKarte(b, id, p, wahl = false, qa = null) {
  const ueber = b.ueberschritten_min > 0, g = p?.grenze ?? KONFIG.ho_grenze, art = id === "j" ? "jahr" : "monat", farbe = quoteFarbe(qa, art, b.rot);
  const thema = t => `${t} (${esc(b.titel)})`;                    // Thema eines „?“ mit Zeitraum: Monat und Jahr stehen auf einer Seite
  // Zeile mit Name, Wert und optional einem „?“-Hilfe-Knopf.
  const zeile = (name, wert, h, klasse = "") => `<div class="zeile"><span class="mit-hilfe">${name}${h ? hilfe(id + "-" + h[0], h[1], thema(name)) : ""}</span><b class="${klasse}">${wert}</b></div>`;
  const kopf = quoteKopfHtml(b.quote_zahl, b.quote, farbe === "rot", `<h2 id="rest-${id}-t"><span class="sr">Spielraum </span>${esc(b.titel)}</h2>`,
    `<span>${einOrt() ? "" : `${esc(b.ho)}\u00a0HO \u00b7 ${esc(b.dst)}\u00a0B\u00fcro<br>`}Gearbeitet ${esc(b.ist)}${hilfe(id + "-quote", "Der Ring zeigt die Quote bis heute: HO-Zeit geteilt durch die ganze gearbeitete Zeit (HO + Büro), minutengenau.", thema("HO-Quote"))}</span>`, "", !einOrt(), g);
  return `<section class="card spiel${farbe === "gelb" ? " ring-gelb" : ""}" aria-labelledby="rest-${id}-t">${kopf}
    <div class="spiel-kern ${ueber ? "ueber" : b.rot ? "knapp" : ""}"><span class="mit-hilfe">${ueber ? "Über der Grenze um" : "Noch möglich im Homeoffice"}${hilfe(id + "-kern", ueber
      ? `So viel HO-Zeit ist schon mehr als ${g} % der Gesamtzeit. Mehr Tage im Büro senken die Quote wieder.`
      : `So viel HO-Zeit kannst du noch dazunehmen, ohne über ${g} % zu kommen, wenn du an den restlichen Tagen wie geplant (Soll) arbeitest.`,
      thema(ueber ? "Über der Grenze" : "Noch möglich im Homeoffice"))}</span>
      <b>${ueber ? b.ueberschritten : b.rest} Std.</b><small>${tageText(ueber ? b.ueber_tage : b.rest_tage, ueber ? b.ueber_tage_std : b.rest_tage_std)} (1 Tag = ${b.tag_laenge})</small>${!ueber && b.rot ? "<small>Die Quote liegt gerade über der Grenze. Der Wert gilt für den ganzen Monat und stimmt nur, wenn die Zeit aus „Büro noch nötig“ noch dazukommt.</small>" : ""}</div>
    ${p ? zeile("Bei diesem Tempo", tempoQuote(p), ["tempo", "Die Quote am Ende mit „Automatisch“: so viele Büro-Tage pro Woche wie bisher im Schnitt (bei Teilzeit bezogen auf deine Arbeitstage). Wochen mit Feiertag oder Urlaub zählen anteilig. Ohne gearbeiteten Tag im Monat zählt der Schnitt des Jahres, ohne gearbeiteten Tag im Jahr gibt es noch kein Tempo."], quoteFarbe(qa, art, !p.ohne_daten && p.auto_rot))
      + (p.buero_reicht_nicht
        ? zeile("Büro noch nötig", "nicht mehr möglich", ["dst", `Auch mit Büro an allen restlichen Tagen bleibt die Quote über ${g} %.`], "rot")
        : zeile("Büro noch nötig", `${p.noetig} · ${tage(p.noetig_tage)}`, ["dst", `So viel Zeit im Büro braucht es mindestens noch, damit die Quote unter ${g} % bleibt.`]))
      + zeile("Wenn alles Restliche HO wäre", p.varianten[0].quote, ["nurho", "Die Quote am Ende, wenn du an allen restlichen Soll-Tagen im Homeoffice arbeitest."]) : ""}
    ${p && wahl ? `<div class="buero-wahl" role="group" aria-labelledby="rest-${id}-buero"><h3 class="unter" id="rest-${id}-buero">Büro pro Woche</h3>
      <p class="hinweis">Quote am Jahresende, wenn du in den restlichen ${anzahl(p.restwochen, "Woche", "Wochen")} so oft im Büro bist. Antippen, um die Annahme zu wählen.</p>${bueroWahlHtml(p)}</div>` : ""}
    <details class="auf"><summary>So wird gerechnet</summary>
      <div class="zeile"><span>bisher gearbeitet (HO + Büro)</span><b>${b.ist}</b></div>
      <div class="zeile"><span>noch geplant (Soll der restlichen Tage)</span><b>${b.geplant}</b></div>
      <div class="zeile"><span>Gesamtzeit</span><b>${b.gesamt}</b></div>
      <div class="zeile"><span>davon ${g} % (so viel darf HO sein)</span><b>${b.grenze80}</b></div>
      <div class="zeile"><span>bisher HO</span><b>${b.ho}</b></div>
      <p class="hinweis">Soll-Tage sind deine Arbeitstage (${esc(String(KONFIG.arbeitstage).replace(/,/g, ", "))}, bei einem Abschnitt dessen Tage) ohne ${aufzaehlung(["Feiertage", "freie Tage", modulAn("urlaub") && "Urlaub", modulAn("gleittage") && "Gleittage", modulAn("krank") && "Krank"])}, im Stundenumfang deines Abschnitts (zum Beispiel Teilzeit).</p></details></section>`;
}
// Seite „HO-Spielraum“: Karten für Monat und Jahr, in der Jahr-Karte die Annahme „Büro pro Woche“; Farben nach der Ampel (ohne Antwort wie bisher).
async function seiteHoRest() {
  const [r, qa] = await Promise.all([api("GET", `/horest/${jahr}/${monat}`), quoteAmpelLaden(jahr, monat)]);
  return `${kopfHtml("monat", `${MONATE[monat - 1]} ${jahr}`, "h-kal", `${jahr}-${pad(monat)}-01`, KOPF_SPIELRAUM)}
    <div class="gitter paar">${restKarte(r.monat_block, "m", r.monat_prognose, false, qa)}${restKarte(r.jahr_block, "j", r.jahr_prognose, true, qa)}</div>`;
}

