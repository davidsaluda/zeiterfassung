// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Prüfwerkzeug (gehört nicht zur App): gemeinsame Start-Schalter für Chrome ohne Fenster. Ein frisches Profil lädt sonst
// Komponenten-Erweiterungen nach und füllt TEMP mit <uuid>.tmp-Dateien; die Schalter hier verhindern das, ohne die Darstellung zu ändern.

const RUHIG = ["--disable-component-update", "--disable-background-networking", "--disable-extensions", "--no-first-run",
  "--disable-default-apps", "--disable-sync", "--metrics-recording-only"];

/** Start-Schalter für Chrome headless mit Wegwerf-Profil; extra: Schalter des Werkzeugs (z. B. Rendering), anschließend wird about:blank geöffnet. */
export function chromeSchalter(profil, extra = [], anschluss = 0) {
  return ["--headless=new", `--remote-debugging-port=${anschluss}`, `--user-data-dir=${profil}`, ...RUHIG, ...extra, "about:blank"];
}
