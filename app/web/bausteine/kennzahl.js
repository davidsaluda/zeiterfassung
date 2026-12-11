"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Kennzahl-Kacheln (design.md 3.2, F-KZ3): die Kachel ist ein div, ein Link über die ganze Fläche führt zum Ziel. Ein Hilfe-Knopf käme neben den Link,
// nie hinein (Parameter erkl, sobald hilfe() in einem Baustein liegt; heute in seiten/horest.js, eine Seite darf dort nicht zugreifen).
let kNr = 0;                                                           // fortlaufend je Kachel: IDs für Wert und Zusatz (aria-describedby)
// Kopf einer klickbaren Kachel: Etikett als Link zum Ziel; mit id beschreiben Wert und Zusatz den Link (der Screenreader liest „Urlaub, 12 Tage, …“).
// name: Name des Links, wenn das Etikett allein nichts sagt (muss das Etikett enthalten, z. B. „HO-Quote November“).
function kachelKopf(titel, ziel, id = "", name = "") {
  return `<span class="kachel-kopf"><a class="kachel-link" href="#/${ziel}"${id ? ` aria-describedby="${id}-w ${id}-z"` : ""}${name ? ` aria-label="${esc(name)}"` : ""}>${titel}</a></span>`;
}
// Klickbare Kachel mit Titel, Wert, Zusatz und Ziel (optional Klasse, Modul für das Ausblenden und verlauf). verlauf: Bild unter dem Wert (Gleitzeit-Verlauf
// oder Fortschrittsbalken), ein eigenes Kind hinter dem Zusatz, damit es in einer gestreckten Kachel an den unteren Rand rücken kann (start.css);
// sein Satz für den Screenreader gehört in sub.
function kachel(titel, wert, sub, ziel, klasse = "", modul = "", verlauf = "") {
  const id = "k" + (++kNr);
  return `<div class="card kachel klickbar ${klasse}"${modul && md(modul)}>${kachelKopf(titel, ziel, id)}<b id="${id}-w">${wert}</b><small id="${id}-z">${sub}</small>${verlauf}</div>`;
}
