"use strict";
// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Schaltet die Demo ein oder aus (einstellungKeks); der Server liefert dann Beispieldaten aus einer eigenen Datenbank.
function demoCookie(an) { seitenCacheLeeren(); einstellungKeks("ho_demo", an ? "1" : ""); }
// Startet die Demo mit Beispieldaten und lädt die App neu.
async function demoStart() {
  try { await api("POST", "/demo"); demoCookie(true); location.hash = "#/start"; location.reload(); } catch (e) { toastFehler(e.message); }
}
// Beendet die Demo und lädt die App neu.
function demoEnde() { demoCookie(false); location.hash = "#/start"; location.reload(); }
// Band „Demo-Modus“ mit Knopf zum Beenden (nur in der Demo).
function demoBanner() {
  return DEMO && DEMO.aktiv ? `<div class="demo-band"><span><b>Demo-Modus</b><span class="band-lang"> · Beispieldaten, deine echten Daten bleiben unberührt</span></span><button ${kl("demoEnde")}>Demo beenden</button></div>` : "";
}
