"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Einstellungen › Über die App: Version, Fassung und das Fehlerprotokoll dieses Geräts (grundlage.js fehlerListe, fehlerMerken).
const FEHLER_HINWEIS = "Hier merkt sich die App die letzten " + FEHLER_MAX + " unerwarteten Fehler, nur auf diesem Gerät. Sie sendet nichts. Zeiten, Daten, Pfade, Adressen und zitierte Texte fallen vorher weg. Zum Melden eines Fehlers „Kopieren“ wählen und den Text weitergeben.";
const FEHLER_LEER = "Keine Fehler aufgezeichnet.", FEHLER_LEEREN_FRAGE = "Fehlerprotokoll leeren? Die Liste lässt sich danach nicht wiederherstellen.";
// Unterseite „Über die App“: Karte „Version“ mit Versionsnummer und Fassung, darunter das Fehlerprotokoll. Lädt nichts vom Dienst.
async function einstUeber() {
  return `<div class="card"><h2>Version</h2>
    <div class="zeile"><span>Versionsnummer</span><b class="app-version">${esc(versionText(APP_VERSION) || "–")}</b></div>
    <div class="zeile"><span>Fassung</span><b>${esc(FASSUNG_NAMEN[PLATTFORM] || PLATTFORM)}</b></div></div>${fehlerKarte(fehlerListe())}`;
}
// Karte „Fehlerprotokoll“: Hinweis, Liste (neueste zuerst) mit „Kopieren“ und „Leeren“, sonst der Leer-Text.
function fehlerKarte(liste) {
  return `<div class="card" id="fehler-karte"><h2>Fehlerprotokoll</h2><p class="hinweis">${FEHLER_HINWEIS}</p>
    ${liste.length ? `<div id="fehler-liste">${liste.map(fehlerZeile).join("")}</div>
    <div class="knoepfe"><button ${kl("fehlerKopieren")}>Kopieren</button><button ${kl("fehlerLeeren")}>Leeren</button></div>` : `<p class="leer">${FEHLER_LEER}</p>`}</div>`;
}
// Eine Zeile des Protokolls; jedes Feld maskiert, denn der Speicher des Geräts ist ungeprüft.
function fehlerZeile(f) {
  return `<div class="zeile"><span class="bez">${esc(f.text)}<small>${esc(zeitpunktText(f.zeit))} · Seite ${esc(NAMEN[f.seite] || f.seite || "–")} · Version ${esc(versionText(f.version) || "–")} · ${esc(FASSUNG_NAMEN[f.fassung] || f.fassung)}</small></span></div>`;
}
// Das Protokoll als Text, eine Zeile je Fehler (zum Weitergeben).
const fehlerText = liste => liste.map(f => [zeitpunktText(f.zeit), f.seite, f.text, f.version, f.fassung].join(" · ")).join("\n");
// „Kopieren“: in die Zwischenablage; ohne Zugriff (Seite nicht über HTTPS) wird die Liste markiert, damit man selbst kopiert.
async function fehlerKopieren() {
  try { await navigator.clipboard.writeText(fehlerText(fehlerListe())); toast("Fehlerprotokoll kopiert."); }
  catch (e) { getSelection().selectAllChildren($("#fehler-liste")); toast("Kopieren ging nicht. Die Liste ist markiert, bitte selbst kopieren."); }
}
// „Leeren“: vergisst nach Rückfrage alle gemerkten Fehler dieses Geräts (lässt sich nicht rückgängig machen).
async function fehlerLeeren() {
  if (!await frage(FEHLER_LEEREN_FRAGE, "Protokoll leeren", true)) return;
  speicher.s(FEHLER_SPEICHER, "[]"); toast("Fehlerprotokoll geleert."); zeigen();
}
