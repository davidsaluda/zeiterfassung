"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// ---- Tag (Reiter im Bereich Zeit): Kopf ‹ Datum › mit Kalender und „Heute“, darunter die Karte des Tages (Soll und Ist) und seine Einträge,
// jeder einzeln änderbar und löschbar, dazu „+ neuer Eintrag“ (Wunsch vom 25.11.2026; seit 29.11.2026 dasselbe Formular wie „Bearbeiten“).
// Die Werte kommen aus GET /woche (nur dort gibt es Ist, Soll und Saldo je Tag). Am Handy öffnet „Bearbeiten“ das Blatt, am Rechner steht das Formular daneben.
// Titel der Karte des Tages: „Heute“ oder der Wochentag; das Datum steht schon im Kopf darüber.
const TAG_WOCHENTAG = {Mo: "Montag", Di: "Dienstag", Mi: "Mittwoch", Do: "Donnerstag", Fr: "Freitag", Sa: "Samstag", So: "Sonntag"};
// Baut die Seite Tag: holt die Woche des Tages und den Gleitzeit-Verlauf, zeigt die Karte des Tages, seine Einträge und die Leiste der Pausen (pausenleisteHtml).
async function seiteTag() {
  const d = zeitAnkommen(), [kj, kw] = kwJahr(isoZuDatum(d)), bearbeiten = zeitParameter(hashTeile(), zeitHeuteIso()).bearbeiten;
  const [w, verlauf] = await Promise.all([api("GET", `/woche/${kj}/${kw}`), gleitzeitVerlauf("tag", d)]);   // Verlauf: letzte 10 Tage (Wunsch 25.11.2026)
  window.monatDaten = {tage: w.tage}; window.famAktiv = w.familientage_aktiv;   // tagBearbeiten liest den Tag von hier
  window.nachher = () => { zeitSpalte(); eintraegeBinden(d); tagLaufend(); gzVerlaufEinpassen(); if (bearbeiten) zeitBearbeitenOeffnen(d); };
  const t = w.tage.find(z => z.datum === d), heuteIso = zeitHeuteIso(), istHeute = d === heuteIso;
  const titel = istHeute ? "Heute" : TAG_WOCHENTAG[t.wt] || t.wt;
  tagLiveStand = {t, titel, einzeln: true};
  const stempel = istHeute ? `<button${md("stempel")} ${kl("stempelBlatt")}>Stempeluhr</button>` : "";
  // Leerer Tag (UX-Prüfung 05.12.2026, Punkt 15): nur „Heute eintragen“ und die Stempeluhr in der Leerkarte; „+ neuer Eintrag“ und „Bearbeiten“ öffnen
  // dasselbe Formular, monat.css blendet sie aus, solange die Leerkarte steht (Kommen entfernt sie ohne Neuzeichnen, tagLaufend: dann sind sie wieder da).
  // Die Zeile des Tages nur mit Eintrag (D18): ohne sagte sie dasselbe wie Karte und Leerkarte („−08:00“ dreimal); ohne Zeile und Uhr blendet monat.css die Karte aus.
  const leer = zeitLeerHtml([t], d, heuteIso, stempel);
  // Alter Tag, der nicht zählt oder in der Elternzeit liegt: Hinweis mit Weg zum Formular (dort Leeren oder eine andere Art); die Zeile darunter (einzeln) ohne denselben Satz.
  const alt = alterTagHinweis(t) ? `<div class="fehler kein-werktag-karte" role="status"><p>${alterTagHinweis(t)}</p><button class="prim" ${kl("zeitBearbeitenOeffnen", d)}>${ALTER_TAG_KNOPF}</button></div>` : "";
  const knoepfe = zeitDaneben() ? "" : `<div class="knoepfe" id="tag-knoepfe"><button class="prim" ${kl("tagBearbeiten", d)}>Bearbeiten</button>${stempel}</div>`;
  return `${kopfHtml("tag", `${t.wt} ${d.slice(8)}.${d.slice(5, 7)}.${d.slice(0, 4)}`, "t-kal", d)}
    ${leer}${alt}<div id="tag-karte">${tagKarteHtml(t, saldoKlasse, titel)}</div>
    <div class="card" id="tag-eintraege">${tagHatEintrag(t) ? tagZeileHtml(t, heuteIso, saldoKlasse, true) : ""}${tagEintraegeHtml(t)}<div id="tag-laufend"></div>${pausenleisteHtml(t.pausen)}${eintragNeuHtml(d)}</div>${knoepfe}${verlauf}`;
}
