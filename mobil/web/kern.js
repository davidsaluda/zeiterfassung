// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Rechenkern im Browser: Python (Pyodide, WebAssembly) in einem eigenen Arbeitsfaden, damit die Oberfläche nie hängt.
// Alle Dateien kommen von der eigenen Adresse. Die Datenbank liegt im Ordner /daten, den der Browser dauerhaft im Gerät speichert (IndexedDB).
import { loadPyodide } from "./pyodide/pyodide.mjs";

// Die Richtlinie der Seite (CSP) gilt nicht für diesen Arbeitsfaden, GitHub Pages sendet keine eigene: Ziele hier selbst begrenzen.
// Schutz gegen versehentliche Ziele (Pyodide, Python per XHR), keine dichte Sperre gegen eingeschleusten Code (Web-Sockets und dynamische Importe laufen daran vorbei).
const ERLAUBT = [self.location.origin, "https://api.github.com"];
const zielPruefen = ziel => {
  if (!ERLAUBT.includes(new URL(String(ziel instanceof Request ? ziel.url : ziel), self.location.href).origin)) throw new TypeError("Verbindung nicht erlaubt");
};
const holen = self.fetch.bind(self), oeffnen = XMLHttpRequest.prototype.open;
self.fetch = (ziel, ...rest) => { try { zielPruefen(ziel); } catch (e) { return Promise.reject(e); } return holen(ziel, ...rest); };
XMLHttpRequest.prototype.open = function (methode, ziel, ...rest) { zielPruefen(ziel); return oeffnen.call(this, methode, ziel, ...rest); };

// Hinter dem Anmeldedienst teilen sich alle Personen eines Browsers diese Adresse und damit den Speicher: start.js gibt die ID der Person mit (?p=),
// jede Person bekommt ihren eigenen Ordner. Eine ungültige ID darf nie im gemeinsamen Ordner /daten landen.
const PERSON_MUSTER = /^[0-9a-z-]{1,40}$/;
const PERSON = new URL(self.location.href).searchParams.get("p") || "";
if (PERSON && !PERSON_MUSTER.test(PERSON)) throw new Error("Ungültige Person");
const DATEN = PERSON ? "/daten-" + PERSON : "/daten", APP = "/app";
let py, anfrage, githubNoetig, schlange = Promise.resolve();

// GitHub-Vorprüfung: Die Anfrage, mit der Python GitHub fragt, ist synchron und hielte den Rechenkern bis zur Frist an (15 s), wenn GitHub nie antwortet.
// Darum fragt dieser Faden vor jeder Anfrage, die mit GitHub spricht, asynchron nach (außerhalb der Schlange, andere Anfragen laufen weiter). Keine Antwort in
// GITHUB_FRIST_MS: Python bekommt den Merker GITHUB_TOT und wirft sofort denselben Fehler wie ohne Verbindung. Jede HTTP-Antwort, auch 403 oder 404, heißt erreichbar.
// Die Namen der Merker stehen auch in sicherung.py (BROWSER_GITHUB_TOT, BROWSER_NETZFEHLER).
const GITHUB_ADRESSE = ERLAUBT[1] + "/", GITHUB_FRIST_MS = 8000, GITHUB_GUELTIG_MS = 60000, GITHUB_KOERPER_MAX = 65536;
let githubOkBis = 0, githubFrage = null;

// Antwortet GitHub? Ohne Token und ohne Zwischenspeicher; eine gelungene Prüfung gilt GITHUB_GUELTIG_MS, gleichzeitig Wartende teilen sich eine Frage.
function githubErreichbar() {
  if (performance.now() < githubOkBis) return Promise.resolve(true);
  githubFrage ||= fetch(GITHUB_ADRESSE, { cache: "no-store", signal: AbortSignal.timeout(GITHUB_FRIST_MS) })
    .then(r => { r.body?.cancel(); githubOkBis = performance.now() + GITHUB_GUELTIG_MS; return true; }, () => false)
    .finally(() => { githubFrage = null; });
  return githubFrage;
}

// Muss diese Anfrage vorab prüfen und antwortet GitHub nicht? true = Python soll GitHub als nicht erreichbar behandeln. Ein Fehler hier ändert nichts am Ablauf.
async function githubTot(d) {
  try {
    await bereit;
    if (d.art === "selbsttest" || d.methode === "GET") return false;
    const koerper = d.koerper && d.koerper.byteLength <= GITHUB_KOERPER_MAX ? new Uint8Array(d.koerper) : new Uint8Array(0);   // große Körper (Sicherung) sind nie eine GitHub-Angabe
    return githubNoetig(d.methode, d.pfad, koerper) && !(await githubErreichbar());
  } catch (e) { return false; }
}

// Gleicht den Ordner /daten mit dem Speicher des Browsers (IndexedDB) ab: true = aus dem Gerät holen, false = ins Gerät schreiben.
// Scheitert es, ist oft nur die Verbindung zur IndexedDB abgerissen (Speicher vom Browser geräumt, am iPhone nach dem Hintergrund). Pyodide behält die tote
// Verbindung und schriebe bis zum Neuladen nie wieder: Verbindungen schließen und genau einmal mit einer neuen versuchen (nochmal).
function dateisystemSichern(laden, nochmal = true) {
  return new Promise((ok, fehler) => py.FS.syncfs(laden, e => {
    if (!e) return ok();
    if (!nochmal) return fehler(e);
    py.FS.filesystems.IDBFS.quit();
    ok(dateisystemSichern(laden, false));
  }));
}
// Antwort, wenn das Festschreiben scheitert (Speicher des Browsers voll oder gesperrt). Kein 503: Das hieße „Neu laden“ und verwürfe die Änderung.
const SPEICHER_VOLL = "Nicht dauerhaft gespeichert: Der Speicher des Browsers ist voll oder gesperrt. Bitte Platz schaffen und die Eingabe noch einmal speichern.";
const SPEICHER_VOLL_STATUS = 507;
// Liefert die Fehlerantwort SPEICHER_VOLL in der Form von beantworten().
function speicherVoll() {
  return { status: SPEICHER_VOLL_STATUS, kopf: [["Content-Type", "application/json; charset=utf-8"]], koerper: new TextEncoder().encode(JSON.stringify({ fehler: SPEICHER_VOLL })).buffer };
}

// Startet den Rechenkern: lädt Pyodide, bindet den Speicher ein, entpackt app.zip und startet Python.
// Liefert die Startzeit in ms. Wird einmal beim Laden des Arbeitsfadens aufgerufen (Selbsttest und Anfragen warten darauf).
async function starten() {
  const t0 = performance.now();
  let t = t0;
  // Merkt die Dauer eines Startschritts in self.ZEIT_PHASEN (ms); das Messwerkzeug (werkzeuge/pruefen/tempo/webapp_messen.mjs) liest sie im Arbeitsfaden.
  const phase = name => { const jetzt = performance.now(); self.ZEIT_PHASEN[name] = Math.round(jetzt - t); t = jetzt; };
  self.ZEIT_PHASEN = {};
  py = await loadPyodide({ indexURL: new URL("./pyodide/", self.location.href).href });
  phase("pyodide");
  await py.loadPackage(["pycryptodome"], { messageCallback: () => {} });   // AES-GCM und PBKDF2: Pyodide 314 bringt kein OpenSSL mit (aes.py)
  phase("paket");
  py.FS.mkdirTree(DATEN);
  py.FS.mount(py.FS.filesystems.IDBFS, {}, DATEN);
  await dateisystemSichern(true);                                    // gespeicherten Stand aus dem Gerät holen
  phase("speicher");
  const paket = await fetch(new URL("./app.zip", self.location.href));   // gleichzeitig laden brachte gemessen nichts (18.11.2026)
  if (!paket.ok) throw new Error("app.zip fehlt");
  py.unpackArchive(await paket.arrayBuffer(), "zip", { extractDir: APP });
  phase("app_zip");
  py.runPython(`import sys; sys.path.insert(0, "${APP}"); import web_start; web_start.starten("${DATEN}")`);
  anfrage = py.runPython(`lambda m, p, t, c, k: web_start.anfrage(m, p, t, c, k.to_bytes())`);
  githubNoetig = py.runPython(`lambda m, p, k: web_start.github_noetig(m, p, k.to_bytes())`);
  phase("python");
  // Datenbank und Geräte-Kennung (erster Start) und Tagessicherung festschreiben. Bei vollem Speicher trotzdem starten: Sonst käme die Person nicht mehr an
  // ihre Einträge und könnte sie nicht sichern; die nächste Änderung meldet SPEICHER_VOLL.
  await dateisystemSichern(false).catch(e => console.error("Festschreiben beim Start:", e));
  phase("festschreiben");
  return Math.round(performance.now() - t0);
}

// Gibt eine Anfrage der Seite an Python und liefert Status, Kopfzeilen und Inhalt; nach jeder schreibenden Anfrage wird dauerhaft gespeichert.
async function beantworten(d, githubWeg) {
  self.GITHUB_TOT = githubWeg;
  let ergebnis;
  try { ergebnis = anfrage(d.methode, d.pfad, d.typ || "", d.cookie || "", new Uint8Array(d.koerper || 0)); }
  finally {
    self.GITHUB_TOT = false;
    if (self.GITHUB_NETZFEHLER) { githubOkBis = 0; self.GITHUB_NETZFEHLER = false; }   // nach einem Netzfehler im Sync gilt die letzte gelungene Prüfung nicht mehr
  }
  const [status, kopf, inhalt] = ergebnis.toJs();
  ergebnis.destroy();
  if (d.methode !== "GET") {                                         // erst dauerhaft speichern, dann „gespeichert“ melden
    // shortcut: kein Zurückrollen, bis zum nächsten gelungenen Festschreiben ist der Arbeitsspeicher dem Gerät voraus; bei Bedarf Python-Stand verwerfen
    try { await dateisystemSichern(false); } catch (e) { console.error("Festschreiben:", e); return speicherVoll(); }
  }
  return { status, kopf, koerper: inhalt.buffer.slice(inhalt.byteOffset, inhalt.byteOffset + inhalt.byteLength) };
}

const bereit = starten().then(ms => self.postMessage({ art: "bereit", ms }), e => { self.postMessage({ art: "fehler", text: String(e && e.message || e) }); throw e; });

// Nimmt Nachrichten der Seite entgegen (Anfrage oder Selbsttest) und arbeitet sie nacheinander ab.
self.onmessage = ev => {
  const d = ev.data;
  // Eine Anfrage nach der anderen: Python rechnet in einem Faden, und das Speichern gehört zur Anfrage davor. Eine Anfrage, die auf die GitHub-Prüfung wartet,
  // wird erst danach eingereiht; die Prüfung selbst steht nicht in der Schlange.
  githubTot(d).then(githubWeg => { schlange = schlange.then(async () => {
    try {
      await bereit;
      if (d.art === "selbsttest") { self.postMessage({ nr: d.nr, text: py.runPython("web_start.selbsttest()") }); return; }
      const a = await beantworten(d, githubWeg);
      self.postMessage({ nr: d.nr, ...a }, [a.koerper]);
    } catch (e) {
      console.error("Rechenkern:", e);
      self.postMessage({ nr: d.nr, fehler: "Die App konnte die Anfrage nicht bearbeiten. Bitte die Seite neu laden." });
    }
  }); });
};
