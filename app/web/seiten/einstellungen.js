"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen: Liste der sechs Unterseiten mit Demo-Karte; die Unterseiten stehen je in seiten/einstellungen_<unter>.js (Festlegung B7).
// Je Unterseite: Funktion, Symbol (Schlüssel aus SYM) und Kurztext der Zeile in der Liste. Namen und Reihenfolge stehen in UNTERSEITEN (bausteine/bereiche.js).
const EINST_TEILE = {arbeitszeit: [() => einstArbeitszeit(), "woche", "Regeln, Abschnitte, Feiertage"], person: [() => einstPerson(), "start", "Startwerte, Konten, Monatsnachweis"],
  aussehen: [() => einstAussehen(), "darstellung", "Design, Farbe, Zeitformat"], module: [() => einstModule(), "einstellungen", "Module, Profile, Werkseinstellungen"],
  geraete: [() => einstGeraete(), "sync", "Anmeldung, Geräte"], ueber: [() => einstUeber(), "hilfe", "Version, neue Version, Fehlerprotokoll"]};
// Die Demo-Karte erscheint, wenn der Server sie anbietet (leere App ohne Synchronisieren) oder die Demo läuft (zum Beenden).
const demoAngeboten = d => !!d && (d.aktiv || d.angebot);
// Seite „Einstellungen“: ohne Unterseite die Liste, sonst die Unterseite; eine unbekannte Unterseite leitet ohne Verlaufseintrag auf die Liste.
async function seiteEinstellungen() {
  const unter = hashTeile()[1];
  if (!unter) return einstListe();
  if (!Object.hasOwn(EINST_TEILE, unter)) { history.replaceState(history.state, "", "#/einstellungen"); return einstListe(); }
  return EINST_TEILE[unter][0]();   // die Überschrift oben (#titel) trägt den Namen der Unterseite
}
// Liste der Unterseiten: je Zeile ein Link (Symbol, Name, Kurztext, „›“), darunter die Demo-Karte. Lädt nichts.
function einstListe() {
  const zeile = ([k, name]) => `<a href="#/einstellungen/${k}">${sym(EINST_TEILE[k][1])}<b>${name}<small>${EINST_TEILE[k][2]}</small></b><span aria-hidden="true">›</span></a>`;
  return `<nav class="card liste einst-liste" aria-label="Einstellungen">${UNTERSEITEN.einstellungen.map(zeile).join("")}</nav>${demoAngeboten(DEMO) ? demoKarte() : ""}`;
}
// Karte „Demo-Modus“: starten, solange die App leer ist; läuft die Demo, beenden oder neu würfeln.
function demoKarte() {
  return `<div class="card"><h2>Demo-Modus</h2>
    <p class="hinweis">${DEMO.aktiv ? "Die Demo ist an: Du siehst Beispieldaten in einer eigenen Datenbank. Eingaben landen nur dort." : "Zum Ausprobieren mit zufälligen Beispieltagen, passend zu deinen Regeln (Profil). Jede Demo sieht etwas anders aus. Deine echten Daten bleiben getrennt und unberührt. Die Regeln lassen sich in der Demo nicht ändern."}</p>
    <div class="knoepfe">${DEMO.aktiv ? `<button class="prim" ${kl("demoEnde")}>Demo beenden</button><button ${kl("demoStart")}>Beispieldaten neu laden</button>` : `<button class="prim" ${kl("demoStart")}>Demo starten</button>`}</div></div>`;
}
// Bindet Knöpfe und Felder einer Unterseite, die nicht in der zentralen Tabelle (anlauf.js AKTIONEN/WECHSEL) stehen: {id: [Ereignis, Funktion]}.
// Läuft nach dem Zeichnen (window.nachher); ein schon gesetztes nachher läuft zuerst.
function einstBinden(tabelle) {
  const vorher = window.nachher;
  window.nachher = () => {
    if (vorher) vorher();
    Object.entries(tabelle).forEach(([id, [ereignis, f]]) => { const e = document.getElementById(id), g = ev => f(ev.currentTarget, ev); if (e) e["on" + ereignis] = ereignis === "click" ? gesperrt(g) : g; });   // ein zweiter Tipp während des Speicherns zählt nicht
  };
}
