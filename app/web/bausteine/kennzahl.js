"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Kennzahl-Kacheln (design.md 3.2, F-KZ3): die Kachel ist ein div, ein Link über die ganze Fläche führt zum Ziel. Ein Hilfe-Knopf käme neben den Link,
// nie hinein (Parameter erkl, sobald hilfe() in einem Baustein liegt; heute in seiten/horest.js, eine Seite darf dort nicht zugreifen).
let kNr = 0;                                                           // fortlaufend je Kachel: IDs für Wert und Zusatz (aria-describedby)
// Kopf einer klickbaren Kachel: Etikett als Link zum Ziel; mit id beschreiben Wert und Zusatz den Link (der Screenreader liest „Urlaub, 12 Tage, …“).
function kachelKopf(titel, ziel, id = "") {
  return `<span class="kachel-kopf"><a class="kachel-link" href="#/${ziel}"${id ? ` aria-describedby="${id}-w ${id}-z"` : ""}>${titel}</a></span>`;
}
// Klickbare Kachel mit Titel, Wert, Zusatz und Ziel (optional Klasse, Modul für das Ausblenden und Verlauf). Der Verlauf ist ein eigenes Kind hinter dem Zusatz,
// damit er in einer gestreckten Kachel an den unteren Rand rücken kann (start.css); sein Satz für den Screenreader gehört in sub.
function kachel(titel, wert, sub, ziel, klasse = "", modul = "", verlauf = "") {
  const id = "k" + (++kNr);
  return `<div class="card kachel klickbar ${klasse}"${modul && md(modul)}>${kachelKopf(titel, ziel, id)}<b id="${id}-w">${wert}</b><small id="${id}-z">${sub}</small>${verlauf}</div>`;
}
