// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Gemeinsam für pruef_seiten.mjs und pruef_webapp.mjs: Chrome wird mit --remote-debugging-port=0 gestartet und nennt seinen Anschluss in DevToolsActivePort im Profil.
import {readFileSync} from "node:fs";
import {join} from "node:path";

const VERSUCHE = 150, TAKT_MS = 200;

// Gibt den Anschluss des Chrome mit dem Profil zurück (wartet bis VERSUCHE × TAKT_MS); wirft, wenn Chrome ihn nicht nennt.
export async function chromeAnschluss(profil) {
  for (let i = 0; i < VERSUCHE; i++) {
    try { return readFileSync(join(profil, "DevToolsActivePort"), "utf-8").split("\n")[0]; } catch { /* Chrome startet noch */ }
    await new Promise(r => setTimeout(r, TAKT_MS));
  }
  throw new Error("Chrome nennt seinen Anschluss nicht");
}
