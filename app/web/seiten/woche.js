"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
const WOCHE_ERKLAERUNG = "So zählt die Woche";   // Erklärtext einklappbar (D19): vier Zeilen Fließtext standen direkt auf der Karte
// Woche ganz vor dem Erfassungsbeginn (vor_erfassung_ab, Entscheidung des Entwicklers 16.12.2026): Satz statt Karte und Verlauf, die Tage bleiben zum Nachtragen.
// ---- Woche: Karte der Woche, Tage, danach der Gleitzeit-Verlauf (UX-Prüfung 05.12.2026: die Tage sucht man, die Grafik ist Zusatz; Tageskarte und Konten seit 26.11.2026 nur auf Tag, Live-Stand und Einstellungen)
async function seiteWoche() {
  const d = zeitAnkommen(), [kj, kw] = kwJahr(isoZuDatum(d));
  const w = await api("GET", `/woche/${kj}/${kw}`), vor = !!w.vor_erfassung_ab, verlauf = vor ? "" : await gleitzeitVerlauf("woche", d);   // letzte 3 Wochen (Wunsch 25.11.2026), das Jahr steht auf der Seite Jahr
  window.monatDaten = {tage: w.tage}; window.famAktiv = w.familientage_aktiv;
  const zumVerlauf = hashTeile()[1] === "gleitzeit";
  wocheLiveStand = w.heute_in_woche ? w : null;
  window.nachher = () => { zeitSpalte(); zeitTagSprung(); tagLaufend(); wocheLaufend(); gzVerlaufEinpassen(); if (zumVerlauf) wocheGleitzeitZeigen(d); };
  const heuteIso = zeitHeuteIso();
  tagLiveStand = {t: w.tage.find(z => z.datum === heuteIso), titel: "Heute"};   // unter der Zeile von heute die Zeile der laufenden Uhr wie auf Tag (Auftrag 29.11.2026)
  const zeilen = wocheZeilenHtml(w.tage, heuteIso);   // Wochenende ohne Eintrag als eine Zeile (D19)
  const zeitraumText = (von, bis) => `${von.slice(8)}.${von.slice(5, 7)}.${von.slice(0, 4) === bis.slice(0, 4) ? "" : von.slice(0, 4)} – ${bis.slice(8)}.${bis.slice(5, 7)}.${bis.slice(0, 4)}`;   // Jahr nur einmal, außer über den Jahreswechsel
  return `${kopfHtml("woche", `<span class="kw-nr">KW ${w.kw}</span> <span class="kw-zeit">${zeitraumText(w.von, w.bis)}</span>`, "w-kal", d)}
    ${w.heute_in_woche ? zeitLeerHtml(w.tage, heuteIso, heuteIso) : ""}
    ${vor ? `<div class="card">${vorErfassungHtml(w.vor_erfassung_ab)}</div>` : `<div class="card" id="woche-karte">${wocheKarteHtml(wocheMitLaufend(w, laufendeMinuten()))}</div>`}
    <div class="card">${zeilen}<details class="auf woche-erklaerung"><summary>${WOCHE_ERKLAERUNG}</summary><p class="hinweis">Soll zählt an Arbeitstagen, außer bei Urlaub und Krank. Ein Gleittag bucht das Tagessoll vom Gleitzeit-Konto ab. Arbeit am Wochenende oder an Feiertagen zählt zum Freizeitkonto, nicht zur Gleitzeit. Abgebaut wird es mit der Art „Freizeitausgleich“. Den Startstand beider Konten setzt du unter „${esc(weg("einstellungen", "person"))}“, den Verlauf des Freizeitkontos siehst du unter „${esc(weg("sondertage"))}“.</p></details></div>
    ${verlauf}`;
}
