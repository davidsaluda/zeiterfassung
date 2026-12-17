// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Prüfwerkzeug (gehört nicht zur App): gemeinsame Start-Schalter für Chrome ohne Fenster. Ein frisches Profil lädt sonst
// Komponenten-Erweiterungen nach und füllt TEMP mit <uuid>.tmp-Dateien; die Schalter hier verhindern das, ohne die Darstellung zu ändern.
// Befehl: node werkzeuge/pruefen/chrome_schalter.mjs --downloads <profil> <ziel> legt den Download-Ordner eines fremden Chromium-Profils fest
// (etwa WebView2 des App-Fensters: <daten>/fenster-app/EBWebView, vor dem ersten Start).
import {existsSync, mkdirSync, readFileSync, writeFileSync} from "node:fs";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";

const RUHIG = ["--disable-component-update", "--disable-background-networking", "--disable-extensions", "--no-first-run",
  "--disable-default-apps", "--disable-sync", "--metrics-recording-only"];
const DOWNLOADS = "downloads";                              // Unterordner des Wegwerf-Profils, fällt mit dem Profil weg
const BEFEHL_DOWNLOADS = "--downloads";

/** Legt download.default_directory in <profil>/Default/Preferences auf ziel (ohne Nachfrage) und lässt andere Einstellungen stehen.
 * Warum: Browser.setDownloadBehavior greift nicht für jedes Ziel, Downloads landeten sonst im Downloads-Ordner des Benutzers (Abnahme 16.12.2026). */
export function downloadsUmleiten(profil, ziel) {
  const standard = join(profil, "Default"), datei = join(standard, "Preferences");
  mkdirSync(standard, {recursive: true});
  mkdirSync(ziel, {recursive: true});
  const werte = existsSync(datei) ? JSON.parse(readFileSync(datei, "utf-8")) : {};
  werte.download = {...werte.download, default_directory: resolve(ziel), prompt_for_download: false};
  writeFileSync(datei, JSON.stringify(werte));
}

/** Start-Schalter für Chrome headless mit Wegwerf-Profil (Downloads in dessen Unterordner); extra: Schalter des Werkzeugs (z. B. Rendering), anschließend wird about:blank geöffnet. */
export function chromeSchalter(profil, extra = [], anschluss = 0) {
  downloadsUmleiten(profil, join(profil, DOWNLOADS));
  return ["--headless=new", `--remote-debugging-port=${anschluss}`, `--user-data-dir=${profil}`, ...RUHIG, ...extra, "about:blank"];
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [befehl, profil, ziel] = process.argv.slice(2);
  if (befehl !== BEFEHL_DOWNLOADS || !profil || !ziel) {
    console.error(`Aufruf: node chrome_schalter.mjs ${BEFEHL_DOWNLOADS} <profil> <ziel>`);
    process.exit(2);
  }
  downloadsUmleiten(profil, ziel);
}
