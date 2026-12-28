// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Design-Prüfung (Prüfwerkzeug, gehört nicht zur App). Aufruf über `py -3.15 pruef_design.py` (dort steht die Anleitung).
// Stellt jeden Zustand per Klick-Skript her (ZUSTAENDE, je Seite in zustaende/<Seite>.mjs), misst ihn (doku/design_pruefung.js) und vergleicht Bilder mit doku/design/referenz.
// Je Kombination (KOMBIS: Design × Breite × Farbe, dazu große Schrift, Querformat, Tastatur) und Phase (leer, Demo, rot) startet ein eigener Dienst
// mit leerem Wegwerf-Datenordner und fester Uhrzeit; nach einem Zustand, der Daten geändert hat, beginnt der nächste mit frischem Dienst (leer) oder
// frisch gefüllter Demo. Nur 127.0.0.1, nie echte Daten.
import {spawn, spawnSync} from "node:child_process";
import {chromeSchalter} from "./chrome_schalter.mjs";
import {closeSync, openSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync} from "node:fs";
import {hostname, tmpdir} from "node:os";
import {basename, join, resolve, sep} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {AKZENT_FARBEN, EINGERICHTET, KANTEN_ZWILLING, ERKENNBAR_BEWERTET, ERKENNBAR_FLECK, ERKENNBAR_GRENZE, ERKENNBAR_PUNKTE, ERKENNBAR_ZUSTAND, HINTERGRUENDE, farbAbstand, PW, ROT_DATEN, SEITEN, STEMPEL_AUS, STEMPEL_LAEUFT, URLAUB_START, BRUECKEN_ZU} from "./zustaende/gemeinsam.mjs";
import * as sync from "./zustaende/sync.mjs";
import * as einstellungen from "./zustaende/einstellungen.mjs";
import * as horest from "./zustaende/horest.mjs";
import * as monat from "./zustaende/monat.mjs";
import * as anmeldedienst from "./zustaende/anmeldedienst.mjs";
import * as anmeldung from "./zustaende/anmeldung.mjs";
import * as start from "./zustaende/start.mjs";
import * as urlaub from "./zustaende/urlaub.mjs";
import * as tag from "./zustaende/tag.mjs";
import * as woche from "./zustaende/woche.mjs";
import * as krank from "./zustaende/krank.mjs";
import * as jahr from "./zustaende/jahr.mjs";
import * as sondertage from "./zustaende/sondertage.mjs";
import * as export_ from "./zustaende/export.mjs";   // „export“ ist ein reserviertes Wort
import * as steuer from "./zustaende/steuer.mjs";
import * as monatsnachweis from "./zustaende/monatsnachweis.mjs";
import * as sicherung from "./zustaende/sicherung.mjs";
import * as hilfe from "./zustaende/hilfe.mjs";
import * as suche from "./zustaende/suche.mjs";

const arg = process.argv.slice(2), hat = n => arg.includes(n), wert = n => { const i = arg.indexOf(n); return i >= 0 && arg[i + 1] && !arg[i + 1].startsWith("--") ? arg[i + 1] : ""; };
const SCHNELL = hat("--schnell"), NUR = wert("--nur") ? new RegExp(wert("--nur")) : null, ERNEUERN = hat("--erneuern") ? new RegExp(wert("--erneuern") || ".") : null;
// --stabil: jeder Zustand zweimal hintereinander aufnehmen, die Bilder müssen pixelgleich sein (stabilPruefen); gilt auch mit --nur und --erneuern (neue und geänderte Zustände)
const STABIL = hat("--stabil") || !!NUR || !!ERNEUERN;
// --teil i/n: Name und Port-Bereich des Teils; --kombis a,b: nur diese Kombinationen (pruef_design.py verteilt sie auf die Teile, je mit eigenem Chrome und Dienst)
// Ein Eintrag von --kombis ist eine Kombination ganz („web-1280-dunkel“) oder eine Scheibe („web-1280-dunkel:z2/3“: der 2. von 3 Teilen der Zustände, „:r1/4“: der 1. von 4
// Teilen des Rundgangs; EINHEIT_FORM in pruef_design.py): schwere Kombinationen laufen so in mehreren Teilen. Stücke gehen reihum an die Scheiben (Index % Zahl).
const EINHEIT = /^(.+):([zr])(\d+)\/(\d+)$/;
const einheitVon = eintrag => { const t = EINHEIT.exec(eintrag); return t ? {name: t[1], art: t[2], nr: Number(t[3]) - 1, zahl: Number(t[4])} : {name: eintrag}; };
const scheibe = (liste, e) => e.art ? liste.filter((_, j) => j % e.zahl === e.nr) : liste;
const zustaendeVon = (e, liste) => e.art === "r" ? [] : scheibe(liste, e);   // Zustände der Einheit e aus liste: Rundgang-Scheiben fahren keine
const [TEIL, TEILE] = (wert("--teil") || "1/1").split("/").map(Number), KOMBI_WAHL = wert("--kombis") ? wert("--kombis").split(",").map(einheitVon) : null;
// --seiten a,b: nur Zustände und Rundgang dieser Seiten; --liste: Zustände und Kombinationen als JSON ausgeben, ohne Chrome (für pruef_design.py)
const SEITEN_WAHL = wert("--seiten") ? wert("--seiten").split(",") : null, LISTE = hat("--liste");
// --voll a,b (Release-Gate, pruef_design.py --gate): diese Seiten in allen Kombinationen, alle übrigen nur in STICHPROBE; „-“: keine Seite voll.
// STICHPROBE wie in pruef_design.py (Entscheidung des Entwicklers 23.11.2026); --stichprobe a,b,c ersetzt sie (pruef_design.py --geaendert bei nur Text).
const VOLL = wert("--voll") ? wert("--voll").split(",").filter(s => s !== "-") : null;
// Aussehen des Laufs (16.12.2026): Umgebung PRUEF_FARBE (dunkel|hell), PRUEF_AKZENT (AKZENT_FARBEN), PRUEF_HINTERGRUND (HINTERGRUENDE); ab Werk die Vorgaben
// der App wie seit 10.12.2026. Die Farbe steht im Namen der gewöhnlichen Kombinationen (-hell), Akzent und Hintergrund trennt nur die eigene --runde.
const FARBE_WERK = "dunkel", FARBEN = [FARBE_WERK, "hell"], [HINTERGRUND_WERK, AKZENT_WERK] = [HINTERGRUENDE[0], AKZENT_FARBEN[0]];
const FARBE = process.env.PRUEF_FARBE || FARBE_WERK, AKZENT = process.env.PRUEF_AKZENT || AKZENT_WERK, HINTERGRUND = process.env.PRUEF_HINTERGRUND || HINTERGRUND_WERK;
const AUSSEHEN_WERK = FARBE === FARBE_WERK && AKZENT === AKZENT_WERK && HINTERGRUND === HINTERGRUND_WERK;
const STICHPROBE = wert("--stichprobe") ? wert("--stichprobe").split(",") : [`handy-375-${FARBE}`, `web-1280-${FARBE}`];
// Ob die Seite in der Kombination k läuft: ohne --voll immer, sonst nur voll geprüfte Seiten oder in einer Kombination der Stichprobe.
const vollOderStichprobe = (k, seite) => !VOLL || VOLL.includes(seite) || STICHPROBE.includes(k.name);
// --umgekehrt: Zustände jeder Phase rückwärts (ein Zustand, der vom vorigen abhängt, fällt auf); --ohne-ausnahme <Muster>: passende ERLAUBT-Einträge abschalten
// --texte-anlegen: fehlende Text-Referenzen neben vorhandenen Bild-Referenzen anlegen (nur bei pixelgleichem Bild, sonst gehörte der Text nicht zum Bild)
const TEXTE_ANLEGEN = hat("--texte-anlegen");
// --erneuern-alles-maskiert: alte (unmaskierte) Referenzen einmalig auf das maskierte Bild umstellen, nur wo unmaskiertes Bild und Text noch gleichen (kachelMessen)
const UMSTELLEN = hat("--erneuern-alles-maskiert");
// --ohne-bildbefund: Abweichungen gegen doku/design/referenz (Bild und Text) und fehlende Referenzen nur zählen, kein Befund, nichts anlegen
const OHNE_BILDBEFUND = hat("--ohne-bildbefund");
// --vorlesen <Ordner> (pruef_vorlesen.mjs, Screenreader-Durchgang 05.12.2026): je Zustand statt Messung und Bild den Barrierebaum von Chrome
// und den Stand der Seite (Fokus, Tab-Folge, Live-Regionen) als JSON <Kombination>--<Zustand>.json ablegen; doku/design bleibt unberührt.
const VORLESEN = wert("--vorlesen") ? resolve(wert("--vorlesen")) : null;
const UMGEKEHRT = hat("--umgekehrt"), OHNE_AUSNAHME = wert("--ohne-ausnahme") ? new RegExp(wert("--ohne-ausnahme")) : null;
const HIER = new URL("../../", import.meta.url), pfad = p => new URL(p, HIER);
const REFERENZ = pfad("doku/design/referenz/"), ABWEICHUNG = pfad("doku/design/abweichung/");
// --runde <Name>: Ablage aller Bilder und Texte dieses Laufs (ohne: „letzter“ wie RUNDE_STANDARD in pruef_design.py, das immer einen Namen übergibt);
// --bezug <Ordner>: Ablage eines früheren Laufs, jede Abweichung davon ist ein Befund (bild-runde, text-runde)
const RUNDE_STANDARD = "letzter", RUNDE_NAME = wert("--runde") || RUNDE_STANDARD;
// Ausgang bei falschen Einstellungen (Auswahl, Rundenname, kein Chrome): pruef_design.py startet den Teil dann nicht noch einmal (KONFIG_FEHLER wie dort).
const KONFIG_FEHLER = 4;
// Meldet falsche Einstellungen (auch als Grund in PRUEF_GRUND für die Gesamtzeile von pruef_design.py) und beendet den Teil mit KONFIG_FEHLER.
function konfigFehler(text) {
  console.error(text);
  if (process.env.PRUEF_GRUND) try { writeFileSync(process.env.PRUEF_GRUND, text); } catch { /* steht schon in der Ausgabe */ }
  process.exit(KONFIG_FEHLER);
}
// Wie auswahl_fehler in pruef_design.py, auch für den direkten Aufruf: Die Ablage bleibt unter build/design-runde (sonst etwa in doku/design/referenz),
// und mit --ohne-bildbefund entsteht keine Referenz.
if (!/^\w[\w.-]*$/.test(RUNDE_NAME)) { konfigFehler(`Name der Runde nur aus Buchstaben, Ziffern, Punkt und Minus: ${RUNDE_NAME}`); }
// Die Werte landen in einem Skript für die Seite (ho_farbe, ho_akzent, ho_hintergrund): nur die bekannten Namen.
for (const [variable, gelesen, erlaubt] of [["PRUEF_FARBE", FARBE, FARBEN], ["PRUEF_AKZENT", AKZENT, AKZENT_FARBEN], ["PRUEF_HINTERGRUND", HINTERGRUND, HINTERGRUENDE]]) {
  if (!erlaubt.includes(gelesen)) { konfigFehler(`${variable} nur ${erlaubt.join(", ")}: ${gelesen}`); }
}
// Außerhalb der Vorgaben nur Messbefunde in eigener Ablage: In Dunkel heißen die Kombinationen wie die Standard-Kombinationen, ein Lauf mit Bildbefund
// (oder --erneuern, das Gate) überschriebe sonst Referenzen, und die Ablage „letzter“ ist der Bezug des nächsten Standardlaufs.
if (!AUSSEHEN_WERK && (!OHNE_BILDBEFUND || RUNDE_NAME === RUNDE_STANDARD)) { konfigFehler("PRUEF_FARBE, PRUEF_AKZENT, PRUEF_HINTERGRUND außerhalb der Vorgaben nur mit --ohne-bildbefund und eigener --runde"); }
if (OHNE_BILDBEFUND && (ERNEUERN || TEXTE_ANLEGEN || UMSTELLEN)) { konfigFehler("--erneuern, --erneuern-alles-maskiert und --texte-anlegen legen Referenzen an, --ohne-bildbefund übergeht sie: nur eines davon"); }
const RUNDE = pfad(`build/design-runde/${RUNDE_NAME}/`), BEZUG = wert("--bezug") ? pathToFileURL(resolve(wert("--bezug")) + sep) : null;
const BEZUG_NAME = wert("--bezug") ? basename(resolve(wert("--bezug"))) : null;   // Ordnername in kaesten-<Teil>.json: bildpakete.py verwirft Kästen gegen einen anderen Bezug
// Ausgabe der Prüf-Dienste (stdout und stderr) in ein Protokoll je Lauf unter build/, nicht in den stderr des Teils: Jeder Dienst meldet beim Start
// eine Zeile, je Lauf Hunderte (das alte Protokoll im Temp-Ordner hatte 1000 Zeilen, alle Startzeilen), die Ausgabe der Teile wäre unlesbar.
// pruef_design.py leert es am Anfang des Laufs und nennt es nur, wenn ein Dienst mehr als seine Startzeile geschrieben hat.
const PROTOKOLL = pfad("build/design-dienst.log");                 // derselbe Pfad wie DIENST_PROTOKOLL in pruef_design.py
const PYTHON = process.env.PRUEF_PYTHON || "python", PORT = +(process.env.PRUEF_PORT || 8767), ADRESSE = `http://127.0.0.1:${PORT}`;
const BROWSER = [process.env.CHROME, "C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/chromium", "/usr/bin/google-chrome"].find(p => p && existsSync(p));
if (!BROWSER && !LISTE) { konfigFehler("Kein Chrome oder Edge gefunden (Umgebungsvariable CHROME setzen)."); }
// Wartet ms Millisekunden.
const warte = ms => new Promise(r => setTimeout(r, ms));
// Zeit und Zahl je Schritt eines Teils (Dienst, Demo, Laden, Skript, Messen, Sprung, Aufnahme, Vergleich, Rundgang; Sprung, Aufnahme und Vergleich stecken auch in Messen), am Ende ausgegeben: zeigt, wo die Laufzeit hingeht.
const ZEITEN = {};
// Führt f aus und schreibt die Dauer dem Schritt zu.
async function gestoppt(schritt, f) {
  const t = performance.now();
  try { return await f(); } finally { const z = ZEITEN[schritt] ||= [0, 0]; z[0] += performance.now() - t; z[1]++; }
}

// ---- Kombinationen
const KOMBIS = [];
// Nur Dunkel mit Standard-Hintergrund und Standard-Akzentfarbe (Entscheidung des Entwicklers 10.12.2026: Abweichungen in Hell, anderen Hintergründen
// oder Akzentfarben kommen über Issues); Läufe für solche Issues mit PRUEF_FARBE, PRUEF_AKZENT, PRUEF_HINTERGRUND (oben), Sonder-Kombinationen bleiben dunkel. Mit Bildern (Referenz, Text-Abdruck); 768 px (Tablet) seit 25.11.2026 nur mit den Layout-Regeln (Verschlankung). Rundgang nur dunkel.
const MIT_BILDERN = ["handy-375", "web-1280"], MIT_KLICKS = ["handy-375", "web-1280"];
// Debugging 29.11. designabdeckung: weitere Breiten mit Bildern nur im Release-Gate (--gate-bilder, setzt pruef_design.py --gate), für jeden Lauf zu teuer.
// Fehlt ihre Referenz, legt das Gate sie an (Entscheidung des Entwicklers 29.11.2026): Danach misst jedes Gate gegen sie.
const GATE_BILDER = hat("--gate-bilder"), GATE_MIT_BILDERN = ["handy-390", "handy-430", "handy-768", "web-1920"], gateBreite = name => !name.includes("--wiki-") && GATE_MIT_BILDERN.some(b => name.startsWith(b + "-"));
// Ob das Bild name (<Kombination>--<Zustand>.jpg) zu einer Gate-Breite gehört (gateBreite) und der Lauf sie aufnimmt (gateBild). Wiki-Ausschnitte nie:
// Sie haben keine Text-Referenz und behalten Aufnahme und Schwelle.
const gateBild = name => GATE_BILDER && gateBreite(name);
// Schwelle des Feld-Vergleichs für das Bild name: streng (GATE_SCHWELLE) nur für Ganzseitenbilder der Gate-Breiten (W4).
const schwelleFuer = name => gateBreite(name) ? GATE_SCHWELLE : SCHWELLE;
// Design wie in der App (weitMq in darstellung.js, seit 25.11.2026 ohne Wahl): ab WEIT_AB px Web, darunter Handy.
const WEIT_AB = 900, designBei = breite => breite >= WEIT_AB ? "web" : "handy";
for (const breite of [360, 375, 390, 430, 768, 1280, 1920]) {
  const design = designBei(breite);
  KOMBIS.push({design, breite, hoehe: breite < 700 ? 812 : 900, farbe: FARBE, bilder: MIT_BILDERN.includes(`${design}-${breite}`) || GATE_BILDER && GATE_MIT_BILDERN.includes(`${design}-${breite}`), klicks: MIT_KLICKS.includes(`${design}-${breite}`)});
}
KOMBIS.push({design: "handy", breite: 812, hoehe: 375, farbe: FARBE, zusatz: "quer"});               // Handy quer
KOMBIS.push({design: "handy", breite: 375, hoehe: 476, bildschirm: 812, farbe: FARBE, zusatz: "tastatur", nurFokus: true});           // Bildschirmtastatur nimmt 336 px des Bildschirms (812)
for (const schrift of [1.3, 2]) KOMBIS.push({design: "handy", breite: 375, hoehe: 812, farbe: FARBE, zusatz: `schrift${schrift * 100}`, schrift});   // nur die Schrift größer (Schriftgröße des Geräts)
for (const breite of [768, 1280]) KOMBIS.push({design: designBei(breite), breite, hoehe: 900, farbe: FARBE, zusatz: "schrift130", schrift: 1.3});   // Tablet und Rechner mit größerer Schrift (Design-Abschluss 30.11.2026)
// Seite vergrößert: 1280 px bei 130 % und 200 %. 375 px bei 130 % (288 CSS-px) entfiel am 29.11.2026: unter 320 CSS-px, der Grenze von WCAG 1.4.10
// (Kopfleiste mit sieben runden Knöpfen und Kalender mit 7 Spalten passen dort nicht); Schrift 200 % prüft WCAG 1.4.4 am Handy.
for (const [breite, z] of [[985, 130], [640, 200]]) KOMBIS.push({design: designBei(breite), breite, hoehe: 700, farbe: FARBE, zusatz: `zoom${z}`});
// Seitenleiste am Rechner (Auftrag 18.11.2026): bei 600, 720, 800, 900 und 1080 px Fensterhöhe ohne Rollen; nur der Zustand „leiste/passt“ (900 px steckt schon oben in den Kombinationen)
for (const breite of [1280, 1920]) for (const hoehe of [600, 720, 800, 1080]) KOMBIS.push({design: "web", breite, hoehe, farbe: FARBE, zusatz: `hoehe${hoehe}`, nurLeiste: true});
// Sonder-Kombinationen (Runde 2.8, design.md 7.2): nur Messung, keine Bilder; sie fahren allein die Zustände mit Schalter sonder (je Hauptseite „<Seite>/kombi“, dazu je Hintergrund „start/hintergrund-<Name>/kombi“, Skript in
// zustaende/gemeinsam.mjs), die gewöhnlichen Kombinationen fahren sie nie. Merkmale (landen als window.__kombi in der Seite):
// glasAus (Schalter Glaseffekt auf Aus), bewegung (reduziert oder normal; die Prüfung stellt sonst immer „reduziert“ ein, damit Bilder ruhig bleiben), druck (Medium print).
// system: Farbe des Systems bei Farbwahl „Automatisch“ (farbe: "auto"); farbName: der Teil „Farbe“ im Namen der Kombination.
const SONDER_BREITEN = [["web", 1280], ["handy", 375]];
const sonder = (design, breite, farbe, zusatz, merkmale = {}) => KOMBIS.push({design, breite, hoehe: breite < 700 ? 812 : 900, farbe, zusatz, sonder: true, bilder: false, ...merkmale});
sonder("web", 1280, "dunkel", "glas-aus", {glasAus: true});
sonder("handy", 375, "auto", "glas-aus", {glasAus: true, system: "dunkel", farbName: "auto-dunkel"});                      // Farbe „Automatisch“, System dunkel
for (const [design, breite] of SONDER_BREITEN) sonder(design, breite, "dunkel", "bewegung-reduziert", {bewegung: "reduziert"});   // je Design die gewöhnliche Darstellung: Kanten und Erkennbarkeit mit Glas
sonder("web", 1280, "dunkel", "bewegung-normal", {bewegung: "normal"});                          // einzige Kombination, in der sich eine Kachel heben darf
sonder("web", 1280, "dunkel", "druck", {druck: true});
sonder("web", 1280, "auto", "druck-auto", {druck: true, system: "dunkel", farbName: "dunkel"});                       // Farbe „Automatisch“ + System dunkel: gedruckt wird trotzdem hell
// D17 (10.12.2026): Windows-Kontrastmodus (forced-colors) und „Mehr Kontrast“ (prefers-contrast:more) zusammen; Messung in SONDER_LAUF (zustaende/gemeinsam.mjs)
for (const [design, breite] of SONDER_BREITEN) sonder(design, breite, "dunkel", "hochkontrast", {hochkontrast: true});
// „Mehr Kontrast“ allein, mit normalen Farben (ohne forced-colors): nur so wirken --line und --knopf-rand sichtbar
for (const [design, breite] of SONDER_BREITEN) sonder(design, breite, "dunkel", "mehr-kontrast", {mehrKontrast: true});
const STANDARD_KOMBI = /^(handy|web)-\d+-(dunkel|hell)$/;   // Name einer Kombination aus Design × Breite × Farbe (PRUEF_FARBE), ohne Zusatz
const OHNE_TABLET = /^(?!\w+-768-)/;                      // Bild-Schalter: keine Bilder bei 768 px (seit 25.11.2026 nur Messungen, Verschlankung)
// Leisten, die ein Wiki-Bild ohne leiste: true nie zeigt: untere Navigation (mit runder Taste), Seitenleiste, obere Symbolleiste, Bänder, klebende Leiste „Regeln speichern“, Fußzeile
const FUSSZEILE = "footer.fuss", WIKI_LEISTEN = `#nav, #seite, header .kopfleiste, .demo-band, .regeln-leiste, ${FUSSZEILE}`;
// Version eines anderen Geräts in der Geräteliste (darstellung.js: „, Version <span class="geraet-version">…</span>“): messen() maskiert sie als
// „Prüfung“; ein Wiki-Bild ist öffentlich und zeigt die Zeile darum ohne Version (__ausschnitt blendet sie aus, __ausschnittEnde stellt sie wieder her)
const GERAET_VERSION = ".geraet-version", GERAET_VERSION_VOR = ", Version ";
for (const k of KOMBIS) k.name = [k.design, k.breite, k.zusatz, k.farbName || k.farbe].filter(Boolean).join("-");

// ---- Zustände: [Name, Seite, Klick-Skript (läuft in der Seite), Schalter]. Jeder Zustand startet frisch (frisch(): Daten im Dienst wie zu Beginn der Phase,
// Browser-Speicher wie nach dem Start, Seite neu geladen, oben). Was ein Zustand im Dienst braucht, stellt er mit Schalter vorher selbst her.
// Schalter: vorher (Skript vor dem Laden, schreibt in den Dienst), fokus (auch in der Tastatur-Kombination), leiste (auch in den Höhen-Kombinationen),
// nur ("web" oder "handy": nur in Kombinationen mit diesem Design, sonst läuft der Zustand gar nicht erst), bild (Bild auch in Kombinationen ohne
// Referenzbilder), ausschnitt ({element, rand, leiste} wie ein Wiki-Ausschnitt: das Bild zeigt nur diesen Bereich), nurVorlesen (läuft nur mit --vorlesen:
// prüft nur den Fokus für die Ansage, das Bild gliche einem anderen Zustand).
// Die Zustände einer Seite stehen in zustaende/<Seite>.mjs (Name: Phase leer/ oder rot/, dann die Seite), gemeinsame Bausteine in zustaende/gemeinsam.mjs.
// Hier stehen nur die Zustände, die es für jede Seite gibt, und die Reihenfolge der Abschnitte je Phase (LEER, DEMO, ROT; zusammen ZUSTAENDE).
const offenAlle = `const d = [...document.querySelectorAll("#inhalt details:not([open])")]; if (!d.length) return "entfaellt"; d.forEach(x => x.open = true);`;
const LEER = [
  ...SEITEN.map(s => [`leer/${s}`, s, ""]),
  ...sync.LEER_PASSWORT,
  // Ab hier mit eingerichtetem Sync (Passwort, einmal abgeglichen, automatisch an), wie in der Demo
  ...start.LEER_LEISTE,
  ...einstellungen.LEER_PERSON,
  ...sync.LEER_SERVER,
  ...sync.LEER_HINWEISE,
  ...sync.LEER_FUEHRUNG,
  ...sync.LEER_WIKI,
  ...sync.LEER_GERAETE_2911,
  ...sync.LEER_GERAETE_0112,   // Liste der Geräte 01.12.   // Auftrag 29.11. geraete
  ...sync.LEER_WEBSYNC,   // Web-Sync 16.12.: Ergebnis, abgelaufene Anmeldung
  ...einstellungen.LEER_ADMIN,
  ...start.LEER_EINRICHTUNG,
  ...start.LEER_GEHEN_RUECKGAENGIG,   // Vorab-Abnahme 16.12.: Gehen, dann Rückgängig auf frischem Gerät
  ...monatsnachweis.LEER,
  ...urlaub.LEER_ELTERNZEIT,   // Debugging 29.11. designfix: echte Elternzeit, Regeln nur außerhalb der Demo änderbar
  ...start.LEER_SICHERUNG,   // Debugging 29.11. oberflaeche2: Sicherungs-Erinnerung mit echten Daten
  ...urlaub.LEER_OHNE_ANGESPART,   // Debugging 29.11. oberflaeche2
  ...tag.LEER_ALTERTAG,   // Debugging 29.11. designfix: Urlaubstag in einer echten Elternzeit (Regeln nur außerhalb der Demo)
  // Debugging 29.11. ezhinweis: derselbe Tag in Woche und Monatsraster
  ...woche.LEER_EZHINWEIS,
  ...monat.LEER_EZHINWEIS,
];
const DEMO = [
  ...SEITEN.map(s => [s, s, ""]),
  ...SEITEN.map(s => [`${s}/aufgeklappt`, s, offenAlle]),
  // Die Fußzeile allein (in allen anderen Bildern unsichtbar, __vorBild): in jeder Standard-Kombination ein Bild, auch ohne Referenzbilder sonst
  ["fusszeile", "start", "", {kombi: STANDARD_KOMBI, bild: OHNE_TABLET, ausschnitt: {element: `${FUSSZEILE} > *`, rand: 8, leiste: true}}],
  ...start.DEMO_STEMPEL,
  ...start.DEMO_SYNC_ZEIT,   // Web-Sync 16.12.: Wolke ohne Zeit
  // Monat und Jahr: dieselben Zustände mit den Live-Werten der Quote-Karte und der Summen (Auftrag 14.12.2026, T2b)
  ...SEITEN.filter(s => s !== "start").flatMap(s => ({monat: monat.DEMO_QUOTE_LIVE, jahr: jahr.DEMO_QUOTE_LIVE})[s]
    || [[`${s}/stempel-laeuft`, s, `${STEMPEL_LAEUFT} ${s === "urlaub" ? URLAUB_START() : "await zeigen();"}`]]),
  ...start.DEMO_GEHEN,
  ...monat.DEMO_TAG,
  ...tag.DEMO_ZEIT,
  // Auftrag 29.11. tagleer
  ...tag.DEMO_TAGLEER,
  ...woche.DEMO_TAGLEER,
  ...monat.DEMO_TAGLEER,
  // Auftrag 29.11. nachlauf
  ...monat.DEMO_NACHLAUF,
  ...woche.DEMO_NACHLAUF,
  // Auftrag 29.11. nachlauf3
  ...woche.DEMO_NACHLAUF3,
  // Debugging 29.11. altertag
  ...tag.DEMO_ALTERTAG,
  ...tag.DEMO_SICHTUNG_1612,   // Sichtung 16.12.: Fehlerseite, Tag vor dem Erfassungsbeginn
  ...woche.DEMO_ALTERTAG,
  // Debugging 29.11. ezhinweis
  ...monat.DEMO_EZHINWEIS,
  ...urlaub.DEMO_EZHINWEIS,
  ...woche.DEMO_DANEBEN,
  ...urlaub.DEMO_PLANUNG,
  ...einstellungen.DEMO_AUSSEHEN,
  ...urlaub.DEMO_AUFGEKLAPPT,
  ...horest.DEMO_PROGNOSE,
  ...krank.DEMO,
  ...jahr.DEMO,
  ...sondertage.DEMO,
  ...monat.DEMO_PROGNOSE,
  ...monat.DEMO_QUOTE_AMPEL,
  ...start.DEMO_QUOTE_AMPEL,
  ...start.DEMO_QUOTE_LIVE,
  ...start.DEMO_HAUPTKARTE,
  ...start.DEMO_PAUSE,
  ...start.DEMO_PLUS,
  ...start.DEMO_ABMELDEN,
  ...start.DEMO_VERSION,
  ...start.DEMO_FEHLER,   // Debugging 29.11. fehlerzust
  ...start.DEMO_FREIZEIT,
  ...sync.DEMO_MELDUNG,
  ...sync.DEMO_GERAETE_2911,   // Auftrag 29.11. geraete
  ...sync.DEMO_GERAETE_0112,   // Liste der Geräte 01.12.
  ...sync.DEMO_GESUNDHEIT_1612,   // Stand der Geräte 16.12.
  ...sync.DEMO_STATUS_WARTET,   // Statuszeile „wartet“ im Minutentakt 20.12.
  ...einstellungen.DEMO_GERAETE_2911,
  ...einstellungen.DEMO_TEXTE2_2911,   // Debugging 29.11. texte2
  ...monat.DEMO_RASTER,
  ...tag.DEMO_KAPPZEIT,
  ...tag.DEMO_PAUSENLEISTE,   // Pausen sichtbar 05.12.
  ...start.DEMO_PFLICHTHINWEIS,   // Pausen sichtbar 05.12.
  ...tag.DEMO_SICHTFIX,   // Auftrag 29.11. sichtfix
  ...tag.DEMO_BLATT,
  ...tag.DEMO_KRANK_IM_DIENST,   // Fund 05.12.2026: Krank im Dienst am Handy
  ...woche.DEMO_WOCHE,
  ...export_.DEMO,
  ...steuer.DEMO,
  ...monatsnachweis.DEMO,
  ...sicherung.DEMO,
  ...start.DEMO_JAHRESWECHSEL,
  ...hilfe.DEMO,
  ...suche.DEMO,
  ...[start, woche, monat, horest, jahr, urlaub, krank, export_, hilfe].flatMap(m => m.SONDER),   // nur in den Sonder-Kombinationen
  ...monat.SONDER_ALTER_TAG,   // Debugging 29.11. ezhinweis: Rand und „!“ alter Tage in den Sonder-Kombinationen
];
const ROT = [...["start", "monat", "horest", "jahr", "steuer"].map(s => [`rot/${s}`, s, ""]),   // laufender Monat über der HO-Grenze
  ...monat.ROT_PROGNOSE];
// Kanten auf ganzen Pixeln zur Laufzeit (Zwilling „<Zustand>/kanten“, nur Messung, KANTEN_KOMBIS) auf Start, Tag, Monat, Einstellungen, dem Formular
// des Tages (Handy: Blatt, Rechner: daneben) und einer Rückfrage. Seit 10.12.2026 ohne Hintergründe und Akzente (Entscheidung des Entwicklers).
const KANTEN_VERTRETER = ["start", "tag", "monat", "einstellungen", "tag/blatt", "tag/daneben", "einstellungen/ueber-leeren-rueckfrage"];
for (const phase of [LEER, DEMO]) phase.push(...phase.filter(z => KANTEN_VERTRETER.includes(z[0])).map(KANTEN_ZWILLING));
// „Hintergrund im ersten Bildschirm erkennbar“ (Auftrag 05.12.2026) auf zwei langen Seiten, seit 10.12.2026 nur Standard-Hintergrund und Standard-Akzent.
DEMO.push(...["start", "einstellungen"].map(ERKENNBAR_ZUSTAND));
// Knöpfe, die der Rundgang „jeden Knopf einmal drücken“ auslässt: verlassen die Seite, beenden etwas oder sprechen fremde Adressen an
const KLICK_AUS = /^(demoStart|demoEnde|appBeenden|werkseinstellungen|wiederherstellen|handyWieder|neuLaden|dateiWaehlen|profilDateiWaehlen|personAbmelden|personUmbenennen|benutzerAendern|selbstLoeschen|admin[A-Za-z]+|syncServerAbmelden|syncGeraetEntfernen|geraetEntfernen|ueberallAbmelden|syncDateiWaehlen|syncScannen|zutunSpaeter|zutunAus|profilWaehlen|browserWaehlen|syncGithub|syncGithubTrennen|syncServer|syncKoppeln|syncKoppelnAnnehmen|exportHeute)$/.source;

// ---- Bekannte, bewusst belassene Stellen: [Muster, Grund, nur in diesen Kombinationen]. Alles andere ist ein Befund.
// Abgelehnte Eingabe (400) nur in den Zuständen, die sie mit Absicht auslösen, und im Rundgang (Zustand „<seite>/klick …“)
const FEHLER_400 = new RegExp(String.raw`^(${["start/stempel-fehler", "start/beginn-korrigieren-fehler", "start/beginn-korrigieren-kurzform", "start/stempel-gehen-fehler", "start/stempel-gehen-ende-vor-beginn", "monat/tag-fehler", "monat/tag-ueber-10", "tag/daneben-fehler", "tag/fehler-am-feld", "tag/unbezahlt-urlaub-abgelehnt", "sync/demo-meldung", "einstellungen/regeln-gleitzeit-grenzen-fehler", "einstellungen/regeln-ab-datum-fehler", "einstellungen/regeln-dienstverhaeltnis-fehler", "einstellungen/regeln-dienstverhaeltnis-eigen", "einstellungen/regeln-kappung-fehler", "einstellungen/abschnitt-stunden-teilweise", "einstellungen/abschnitt-stunden-format", "einstellungen/startwerte-fehler", "einstellungen/person-nachweis-kopf-fehler", "leer/start-einrichtung-fehler", "[a-z]+/klick"].join("|")})[ -].*konsole: Failed to load resource: the server responded with a status of 400`);
// Auswahlfelder, deren längster Name bei Schrift 200 % am Handy breiter ist als der Platz (Letzte Reste 30.11.2026, Lauf mit --ohne-ausnahme):
// [Feld, längster Name, Platz für den Namen in px, Breite des Namens in px]. Jedes steht allein unter seiner Beschriftung in ganzer Karten- bzw.
// Blattbreite (307 px, a-art im Blatt 335 px), breiter geht es nicht; die Namen sind Fachbegriffe, Länder oder Werte. Die Auswahlliste des Geräts
// zeigt jeden Namen ganz, die Bedienung bleibt. Ein Name, der passt, gehört nicht hierher (Test test_design_abschluss.AuswahlAusnahmenJeFeld).
const AUSWAHL_ZU_BREIT = [
  ["r-za", "Schwerbehinderung", 259, 282], ["r-bl", "Baden-Württemberg", 259, 292], ["ei-bl", "Baden-Württemberg", 259, 292],
  ["kk-dienst", "Gesetzlich (§ 45 SGB V)", 259, 323], ["dv-wahl", "Angestellte und andere", 259, 329], ["ei-dv", "Angestellte und andere", 259, 329],
  ["s-art", "Angesparter Urlaub", 259, 276], ["e-art", "Angesparter Urlaub", 257, 276], ["a-art", "Altersteilzeit (Arbeitsphase)", 287, 385],
  ["hs-behalten", "die letzten 3 Sicherungen", 259, 358], ["hs-rhythmus", "bei jeder Änderung", 259, 273], ["hs-datei", "18.11.2026, 07:00, 51 KB", 259, 339], ["ad-sv", "Gmail / Google Workspace", 259, 378],
];
// Ausnahme aus einer Zeile von AUSWAHL_ZU_BREIT, nur bei Schrift 200 %.
const auswahlAusnahme = ([feld, name, platz, breite]) => [new RegExp(`abgeschnitten: Auswahlfeld zu schmal: select#${feld} `),
  `Auswahlfeld ${feld} in ganzer Karten- bzw. Blattbreite: „${name}“ braucht bei 200 % Schrift ${breite} px, Platz ${platz} px; die Auswahlliste zeigt ihn ganz`, /schrift200/];
const ERLAUBT_ALLE = [
  [/^tag\/blatt-aenderung-rueckfrage[ -].*konsole: Failed to load resource: the server responded with a status of 409 /, "Gewollte Ablehnung 409 (Kennung tag_geaendert) beim Speichern eines inzwischen geänderten Tages: Der Browser meldet jede Antwort ab 400 so, die Rückfrage im Blatt ist die Behandlung"],
  [/tipp: 52×32 input[#.\w-]*\[type=checkbox\] /, "Schalter (nur Haken-Felder): sichtbar 52 × 32 px, die Tippfläche reicht über ::before auf 44 px Höhe (die Messung sieht nur den Kasten)"],
  [/^(leer\/|rot\/)?jahr(\/[^|]*)?( \|)? tipp: \d+×\d+ a „\p{L}+: Quote /u, "Monatsbalken der Jahresübersicht (nur Seite Jahr samt Stil-Kombis „jahr/kombi <Stil>“, nur die Monats-Links „<Monat>: Quote …“): zwölf Balken mit 44 px passen nicht nebeneinander, dieselben Monate öffnet die Tabelle darunter"],
  [/tipp: 3[46]×4[46] input#u-(anspruch|uebertrag)/, "Zahl im Zähler bei 375 px (vorher 34 × 44, mit dem Umriss nach innen 2 px größer): Plus und Minus sind 44 px breit, für ein breiteres Feld fehlt neben dem Etikett der Platz"],
  [/hilfe.* stoesst: summary(#hf-\w+)? .* Kartenrand/, "Fragen der Hilfe sind eine Liste, die erste und letzte Zeile schließt mit der Karte ab"],
  [/rand3: [\d.]+ Fokus Rand div#blatt-inh/, "Blatt-Dialog (tabindex=-1) bekommt den Fokus nur per Skript, damit Screenreader ihn ansagen; kein Tastatur-Ziel, darum ohne Fokus-Ring (grundlage.css #blatt-inh:focus)"],
  [/abgeschnitten: \w+(#[\w-]+)?\.sr /, "Text nur für Screenreader (Klasse sr, auch mit id wie #gz-kachel-satz): gewollt 1 × 1 px und unsichtbar, wird vorgelesen"],
  [/abgeschnitten: span\.band-lang /, "Langtext der Banner am Handy nur für Screenreader (Plan 09.12.2026, D12: Banner einzeilig): gewollt 1 × 1 px und unsichtbar, wird vorgelesen"],
  [/stoesst: button „(Helle Darstellung|Dunkle Darstellung|Zum heutigen Tag›)“ ↓ button(#menue-hilfe)? „/, "Menü am Handy, Gruppe „Ansicht und Hilfe“ (D12): eine Liste mit Trennlinien wie die Links darüber, die Zeilen schließen ohne Lücke aneinander"],
  [/abgeschnitten: span „Abmelden \(/, "Eintrag „Abmelden (Name)“ der Seitenleiste bei 1280 px: ein langer Name endet gewollt einzeilig mit „…“, der title zeigt ihn ganz (navAbmeldenInhalt in grundlage.js)", /^web-1280-/],
  [/abgeschnitten: div\.info/, "Lange Anmerkung in der Tagesliste endet gewollt mit Punkten, der ganze Text steht im Blatt des Tages"],
  [/^start\/heute-notiz-gespeichert abgeschnitten: span „Zahnarzt /, "Lange Anmerkung im Knopf der Karte Heute endet gewollt einzeilig mit Punkten (sonst sprengte sie die Karte); ganz steht sie im Namen für den Screenreader und im Feld nach einem Tipp"],
  [/^(leer\/|rot\/)?(monat|horest)\S* abgeschnitten: h2 „\w+ \d{4}“/, "Monatsname im Kopf (Monat und HO-Spielraum, derselbe Kopf) endet bei 130 % und 200 % Schrift am Handy mit Punkten (einzeilig, die Pfeile daneben bleiben bedienbar)", /schrift130/],
  // Debugging 29.11. designabdeckung: bekannte Grenzen bei Schrift 200 % am Handy (WCAG 1.4.4), je Ursache eng
  [/abgeschnitten: Eingabefeld zu schmal: input#(hilfe-suche|sync-code|sync-server|ad-sb) /, "Platzhalter (Beispiel, kein Inhalt) eines Felds in ganzer Kartenbreite: Bei 200 % Schrift ist „XXXX-XXXX-XXXX-XXXX“, „Adresse wie im Browser“, „ganze E-Mail-Adresse“ (Benutzer beim Mail-Anbieter) bzw. „z. B. Urlaub, Pause, Sync“ breiter als das Handy; der eingegebene Text rollt im Feld, die Beschriftung darüber nennt, was hinein gehört (Design-Abschluss 30.11.2026)", /schrift200/],
  [/umbruch: Titel bricht im Wort: h1#titel „\p{L}+“/u, "Ein Wort im Seitentitel („Einstellungen“, „Homeoffice“) ist bei 200 % Schrift (68 px) breiter als das Handy; es bricht um (overflow-wrap), statt aus dem Bild zu ragen", /schrift200/],
  ...AUSWAHL_ZU_BREIT.map(auswahlAusnahme),
  [/ueberlappt: „(KW \d+|\d\d\.\d\d\.)“ auf „(KW \d+|\d\d\.\d\d\.)“ \(text \/ text\)/, "Achsentexte des Gleitzeit-Verlaufs (Bild, aria-hidden; dieselben Werte in der Tabelle darunter): Die Prüfung vergrößert sie erst nach dem Zeichnen. Mit großer Schrift von Anfang an dünnt gzBildSvg die Marken aus (Tests test_ui_zeit.test_marken_stossen_nicht_aneinander, test_designabdeckung_debug.JahresachseBeiGrosserSchrift)", /schrift200/],
  [/umbruch: Zahl und Einheit über einen Zeilenumbruch getrennt: button\.zeile\.abschnitt-zeile span „[\d.]+ – \| [\d.]+“/, "Zeitraum eines Abschnitts bricht bei 200 % Schrift nach dem Strich um („01.01.2026 –“ / „31.12.2026“), jedes Datum bleibt ganz", /schrift200/],
  [/gequetscht: .*(b „Kotlin-Standardbibliothe|small „Sync-Datei [a-z]+-)/, "Name eines fremden Bausteins bzw. Name der Sync-Datei ist ein langes Wort; bei 200 % Schrift bricht er über die ganze verfügbare Breite um", /schrift200/],
  [/^(leer\/|rot\/)?monat\S* abgeschnitten: Text ragt \d+ px aus div\.card: b „\d{1,2}“/, "Kalender des Monats: sieben Spalten zu je 44 px. Bei 200 % Schrift sind die Tage breiter, der Sonntag ragt bis 12 px über den Kartenrand (im Bild, lesbar); gleich breite Spalten ließen die Zeiten in den Tagen aufeinanderliegen (Lauf 30.11.2026). Dieselben Tage stehen in der Liste", /schrift200/],
  [/umbruch: Zahl und Einheit über einen Zeilenumbruch getrennt: (div\.fehler „0\sbis\s999:59\sStunde \| n“|div\.zeile\.zeitraum span „[\d.]+\sbis\s[\d.]+ \| \d+“)/, "Angabe, die festText mit geschützten Leerzeichen am Stück hält („0 bis 999:59 Stunden“, „30.10.2026 bis 30.10.2026“): Bei 200 % Schrift ist sie allein breiter als Kasten bzw. Karte und bricht an deren Rand, statt hinauszuragen", /schrift200/],
  [/gequetscht: .*td\.anm „/, "Monatsnachweis: Die Spalte Anmerkung ist bei 200 % Schrift neben Datum und Zeiten schmal (114 px); lange Wörter wie „Überstundenabbau“ brechen, der Text bleibt ganz lesbar", /schrift200/],
  [/^(leer\/|rot\/)?jahr\S* abgeschnitten: aus dem Bild: tr\.klick/, "Jahrestabelle bei 200 % Schrift breiter als das Handy: Sie rollt waagrecht in ihrer Hülle (.tbl overflow-x:auto, .jahr-tbl); Tabellen nimmt WCAG 1.4.10 aus", /schrift200/],
  [/^jahr\/quote-grosse-schrift abgeschnitten: aus dem Bild: tr\.klick/, "Der Zustand verdoppelt die Schrift der Jahrestabelle samt Hülle in jeder Kombination (wie 200 % Schrift, N8): Sie rollt dann waagrecht in ihrer Hülle (.tbl overflow-x:auto); Tabellen nimmt WCAG 1.4.10 aus"],
  [/umbruch: .*getrennt: pre\.lizenz-text „/, "Lizenztexte fremder Bausteine stehen wörtlich wie geliefert (Jahreszahlen wie „1991-1995“), ihre Umbrüche gehören nicht zur App"],
  [/^tag\/fehler-zeichnen\S* konsole: TypeError: Prüffehler beim Zeichnen/, "Der Zustand erzwingt einen Programmfehler beim Zeichnen; die Fehlerseite schreibt die technische Meldung mit Absicht in die Konsole statt auf die Seite (grundlage.seitenFehlerText)"],
  [FEHLER_400,"Die Fehler-Zustände und der Rundgang (drückt jeden Knopf, auch die, die die Demo ablehnt) lösen mit Absicht eine abgelehnte Eingabe aus"],
];
// Ohne die Ausnahmen, deren Muster (ohne die Maskierung \/) oder Grund zu --ohne-ausnahme passt. Passt keine, bricht es ab: sonst gälte still alles weiter.
const ERLAUBT = ERLAUBT_ALLE.filter(([m, grund]) => !OHNE_AUSNAHME || !(OHNE_AUSNAHME.test(m.source.replace(/\\/g, "")) || OHNE_AUSNAHME.test(grund)));
if (OHNE_AUSNAHME && ERLAUBT.length === ERLAUBT_ALLE.length) { konfigFehler(`Keine Ausnahme passt zu --ohne-ausnahme ${OHNE_AUSNAHME.source}`); }

// ---- Text-Abdruck: sichtbarer Text je Zustand neben dem Bild. Eine geänderte Ziffer (54,48 → 54,46 %) liegt unter der Bild-Schwelle (19.11.2026).
// Nur reine Funktionen ohne Bezug auf den Rest der Datei: tests/test_pruef_design.py führt den Block allein aus.
const TEXT_AUSSCHNITT = 80, TEXT_VORLAUF = 24;              // Zeichen je Seite einer Abweichung; davon so viele vor der ersten abweichenden Stelle
// Sichtbarer Text, vergleichbar und ohne private Angaben: Leerraum je Zeile zusammengefasst, leere Zeilen weg; Versionsnummer, IP-Adressen und der
// Name dieses Rechners (rechner) maskiert. Die Uhr des Prüf-Dienstes steht fest, Daten und Demo (fester Samen) auch.
function textNormal(text, rechner) {
  const t = text.split("\n").map(z => z.replace(/\s+/g, " ").trim()).filter(Boolean).join("\n")
    .replace(/\b20\d{6}\.\d{4}\b/g, "‹Version›").replace(/\b\d{1,3}(\.\d{1,3}){3}\b/g, "‹IP›");
  return rechner ? t.replace(new RegExp(`\\b${rechner.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "gi"), "‹Rechner›") : t;
}
// Erste Stelle, an der sich zwei Texte unterscheiden: [alt, neu], je höchstens TEXT_AUSSCHNITT Zeichen ab TEXT_VORLAUF Zeichen davor. Der Vorlauf
// darf über Zeilen gehen: Werte stehen im Text oft in eigener Zeile unter ihrer Beschriftung. Zeilenwechsel erscheinen als „ | “ (bleibt im Ausschnitt,
// weil der Vorlauf auch dreifach verlängert kürzer als TEXT_AUSSCHNITT ist).
function ersteAbweichung(alt, neu) {
  let i = 0;
  while (i < alt.length && alt[i] === neu[i]) i++;
  const von = Math.max(0, i - TEXT_VORLAUF);
  return [alt, neu].map(t => t.slice(von, von + TEXT_AUSSCHNITT).replace(/\n/g, " | ").slice(0, TEXT_AUSSCHNITT));
}
// Zahl mit Dezimalpunkt vor einer deutschen Einheit (… tag, … tage, … tagen wie Arbeitstage und Bürotage; Std, Stunde(n), h, %, Woche(n), Min(uten), KB, MB). Nicht: Versionsnummer (8 Ziffern vor dem Punkt), Datum (Punkt davor
// oder danach). shortcut: 1 bis 3 Ziffern vor dem Punkt gelten als Dezimalzahl, auch ein Tausenderpunkt („1.250 Std“; die App schreibt keine), bei Bedarf ausnehmen.
const DEZIMALPUNKT = /(?<![\d.])\d{1,3}\.\d+(?![\d.])\s?(?:\p{L}*[tT]ag(?:e|en)?|Std|Stunden?|h|%|Wochen?|Min(?:uten)?|[KM]B)(?![\p{L}\d])/gu;
// Fundstellen von DEZIMALPUNKT im Text, je mit etwas Umgebung.
function dezimalpunkte(text) {
  return [...text.matchAll(DEZIMALPUNKT)].map(m => text.slice(Math.max(0, m.index - 20), m.index + m[0].length + 20).replace(/\s+/g, " ").trim());
}
// Doppelte Satzzeichen (Auftrag des Entwicklers 24.11.2026, Fall „bis 31.03..“): genau zwei Punkte, zwei Kommas, Strichpunkte oder Doppelpunkte, eins davon
// vor einem Punkt, doppeltes ! oder ?, Leerzeichen vor einem Satzzeichen am Wortende. Nicht: Datum mit Komma danach („30.06.,“), Auslassungspunkte,
// Dateiendungen („ .json“).
const SATZZEICHEN = /(?<!\.)\.\.(?!\.)|[,;:][,;:.]|!!|\?\?|(?<=\S) [.,;:!?](?=\s|$)/gu;
// Fundstellen von SATZZEICHEN im Text, je mit etwas Umgebung.
function doppelteSatzzeichen(text) {
  return [...text.matchAll(SATZZEICHEN)].map(m => text.slice(Math.max(0, m.index - 20), m.index + m[0].length + 20).replace(/\s+/g, " ").trim());
}
// ---- Ende Text-Abdruck
// ---- Text-Maske (Entscheidung des Entwicklers 16.12.2026): Im Vergleichsbild ist die Schrift durchsichtig, Lage, Größe, Rahmen und Flächen bleiben.
// Ein geänderter Satz ist dann genau ein Text-Befund statt eines Bild-Befunds je Kombination; ändert er das Layout, bleibt das ein Bild-Befund.
// Nur die Füllung der Glyphen (nicht color: das träfe Rahmen und Symbole über currentColor). Sichtbar bleibt, was innerText nicht enthält:
// Werte in Feldern, Platzhalter, Inhalte von ::before/::after/::marker. Lage, Größe, Farbe, Stärke und Schnitt der Schrift stehen dafür im
// Schrift-Abdruck (sonst fiele etwa eine um 1 px verschobene Textzeile durch, Gegenprobe 16.12.2026), seit Format 2 auch Deckkraft und Zeichenabstand,
// seit Format 3 Wortabstand und Filter (sonst fiel eine halb durchsichtige oder gefilterte Zeile oder ein Zeichen- oder Wortabstand an links stehendem
// Text durch, Gegenproben 17.12.2026).
// Nur reine Werte und Funktionen: tests/test_pruef_design.py führt den Block allein aus.
const TEXT_MASKE_CSS = `* { -webkit-text-fill-color: transparent !important; }
input, textarea, select, option, ::placeholder, ::before, ::after, ::marker { -webkit-text-fill-color: currentColor !important; }`;
const SCHRIFT_KOPF = "‹Schrift›";                           // Kopfzeile des Schrift-Abdrucks im Text; markiert zugleich eine maskierte Referenz
// Format des Abdrucks hinter SCHRIFT_KOPF und je Format die Zahl der Felder von schriftZusatz am Zeilenende (ohne Zahl: Referenzen bis 17.12.2026).
const SCHRIFT_FORMAT = "3", SCHRIFT_ZUSATZ_FELDER = {"": 0, "2": 2, "3": 4};
// Text eines maskierten Bildes: sichtbarer Text, darunter SCHRIFT_KOPF mit SCHRIFT_FORMAT und der Schrift-Abdruck (eintraege: je sichtbarem Textknoten
// in Seitenfolge „Selektor x y Größe Schriftart Farbe Stärke Schnitt“ und schriftZusatz, __schriftEintraege), eine Zeile je Knoten.
const textMitSchrift = (text, eintraege) => [text, `${SCHRIFT_KOPF} ${SCHRIFT_FORMAT}`, ...eintraege].join("\n");
// Ende einer Abdruck-Zeile: wirksame Deckkraft (Produkt der opacity des Elements und aller Vorfahren, deckkraefte; zwei Stellen), Zeichenabstand
// (letter-spacing), Wortabstand (word-spacing) und Filter (filter des Elements und aller Vorfahren, filter; ohne „none“ mit „+“ verbunden, ohne
// Leerzeichen, damit textWieReferenz Felder an Leerzeichen zählen kann; keiner: „none“). Läuft auch in der Seite (__schriftEintraege), darum ohne Bezug auf anderes.
function schriftZusatz(deckkraefte, zeichenabstand, wortabstand, filter) {
  const wirksam = filter.filter(f => f !== "none").map(f => f.replace(/\s+/g, "")).join("+") || "none";
  return [Math.round(deckkraefte.reduce((a, b) => a * b, 1) * 100) / 100, zeichenabstand, wortabstand, wirksam].join(" "); }
// Text (Inhalt einer Text-Referenz oder textLesen) geteilt in [sichtbarer Text, Schrift-Abdruck, Format]; ohne SCHRIFT_KOPF ist der Abdruck leer,
// ohne Zahl im Kopf das Format "".
const schriftTeilen = text => { const i = text.indexOf(`\n${SCHRIFT_KOPF}`); if (i < 0) return [text, "", ""];
  const ende = text.indexOf("\n", i + 1), kopf = ende < 0 ? text.slice(i + 1) : text.slice(i + 1, ende);
  return [text.slice(0, i), ende < 0 ? "" : text.slice(ende + 1), kopf.slice(SCHRIFT_KOPF.length).trim()]; };
// Text text so, wie ihn die Referenz ref kennt: Ist ref maskiert in einem älteren bekannten Format, ohne die Felder je Zeile, die dieses Format
// nicht kennt, und mit dessen Kopf, damit alte Referenzen nicht flackern, bis --erneuern sie ablegt; sonst (auch unbekanntes Format) unverändert.
const textWieReferenz = (ref, text) => { const [, , format] = schriftTeilen(ref), [t, abdruck] = schriftTeilen(text);
  const weg = SCHRIFT_ZUSATZ_FELDER[SCHRIFT_FORMAT] - SCHRIFT_ZUSATZ_FELDER[format];
  if (!(weg > 0) || !ref.includes(`\n${SCHRIFT_KOPF}`) || !text.includes(`\n${SCHRIFT_KOPF}`)) return text;
  return [t, format ? `${SCHRIFT_KOPF} ${format}` : SCHRIFT_KOPF, ...(abdruck ? abdruck.split("\n").map(z => z.split(" ").slice(0, -weg).join(" ")) : [])].join("\n"); };
// Ob ein Bild maskiert verglichen wird: nach seiner Text-Referenz (textRef: Inhalt oder null; mit SCHRIFT_KOPF ist sie maskiert). Ohne Text-Referenz
// ist ein vorhandenes Bild (bildDa) alt und unmaskiert, ein neues wird maskiert.
const maskiertNach = (textRef, bildDa) => textRef !== null ? textRef.includes(SCHRIFT_KOPF) : !bildDa;
// ---- Ende Text-Maske

// ---- Quetsch-Messung
// Text auf wenige Zeichen je Zeile gequetscht (22.11.2026: Entwurf der Sync-Karte bei 375 px, ein langer Knopf in der Zeile drückte die Textspalte auf
// wenige Pixel, der Text stand Buchstabe für Buchstabe untereinander, die Prüfung meldete 0 Befunde). Nur längerer Text: kurze Etiketten dürfen schmal
// stehen; Text ohne Buchstaben (Zahlen, Symbole) nie. QUETSCH_BREITE: px, etwa drei Zeichen.
const QUETSCH_WOERTER = 4, QUETSCH_ZEICHEN = 20, QUETSCH_BREITE = 48;
// Ob text (breite px, zeilen Zeilen) gequetscht ist: ab QUETSCH_WOERTER Wörtern oder mehr als QUETSCH_ZEICHEN Zeichen, und schmaler als QUETSCH_BREITE
// oder mit mehr Zeilen als Wörter + 1 (ein Wort je Zeile ist eng, aber lesbar).
function gequetscht(text, breite, zeilen) {
  const t = text.replace(/\s+/g, " ").trim(), woerter = t.split(" ").length;
  if (!/\p{L}/u.test(t) || (woerter < QUETSCH_WOERTER && t.length <= QUETSCH_ZEICHEN)) return false;
  return breite < QUETSCH_BREITE || zeilen > woerter + 1;
}
// ---- Ende Quetsch-Messung
// ---- Barriere-Messung
// Stand ohne Fund: Grundlage, wenn nur ein Teil gemessen wird (fokusPruefen)
const BARRIERE_OHNE_FUND = {blatt: false, h1: 1, main: 1, ueberschriften: [], tabindexPositiv: [], verweise: [], ungueltig: [], dialog: null, bewegung: [], weniger: true, ohneFokus: []};
const BEWEGUNG_MS = 100;                                     // länger läuft bei „weniger Bewegung“ keine Animation (grundlage.css kürzt auf 0,01 ms)
// Debugging 29.11.2026 (WCAG 2.2 AA): was designMessen nicht prüft (Kontrast, Tippflächen und Namen prüft es). stand kommt von window.__barriere:
// blatt (Dialog offen: Überschriften nur aus ihm, die erste Stufe ist frei), h1 (Zahl sichtbarer h1), main (Zahl der Landmarken main), ueberschriften
// ([Stufe, Text] in Reihenfolge), tabindexPositiv, ungueltig, ohneFokus (Selektoren), verweise ([Selektor, Attribut, Kennung] ohne Ziel), dialog
// ({name, modal, fokusDrin} oder null), bewegung ([Selektor, ms] laufender Animationen), weniger (Gerät meldet „weniger Bewegung“). -> ein Text je Fund.
function barriereBefunde(stand) {
  const aus = [];
  if (stand.h1 !== 1) aus.push(`${stand.h1} Überschriften h1 sichtbar (genau eine je Seite)`);
  if (stand.main !== 1) aus.push(`${stand.main} Landmarken main (genau eine)`);
  stand.ueberschriften.forEach(([stufe, text], i) => {
    const vorher = i ? stand.ueberschriften[i - 1][0] : (stand.blatt ? stufe : 0);
    if (stufe > vorher + 1) aus.push(`Überschrift übersprungen h${vorher} → h${stufe} „${text}“`);
  });
  for (const e of stand.tabindexPositiv) aus.push(`tabindex über 0 stört die Tab-Reihenfolge: ${e}`);
  for (const [e, attr, id] of stand.verweise) aus.push(`${attr} verweist auf fehlende Kennung „${id}“: ${e}`);
  for (const e of stand.ungueltig) aus.push(`Feld mit aria-invalid ohne Fehlertext (aria-describedby): ${e}`);
  if (stand.dialog) {
    if (!stand.dialog.name) aus.push("Dialog ohne Namen (aria-label oder aria-labelledby)");
    if (!stand.dialog.modal) aus.push("Dialog ohne aria-modal");
    if (!stand.dialog.fokusDrin) aus.push("Fokus steht nicht im offenen Dialog");
  }
  for (const e of stand.ohneFokus) aus.push(`Fokus nicht sichtbar: ${e}`);
  if (stand.weniger) for (const [e, ms] of stand.bewegung) if (ms > BEWEGUNG_MS) aus.push(`Animation ${Math.round(ms)} ms trotz „weniger Bewegung“: ${e}`);
  return aus;
}
// ---- Ende Barriere-Messung
// ---- Umbruch-Messung
// Zahl und Einheit oder ein Wertpaar über einen Zeilenumbruch getrennt („26 von“ / „39“, „80-%-“ / „Grenze“, „08:00“ / „Std.“): Entscheidung des
// Entwicklers 24.11.2026, eine Angabe je Zeile, Zahl und Einheit nie getrennt. Gesucht wird im Text eines Blocks über alle seine Textknoten, weil Zahl
// und Einheit oft in verschiedenen Elementen stehen. Leerzeichen: normales, geschütztes (U+00A0) und schmales geschütztes (U+202F).
const UMBRUCH_LEER = "[   ]";
const UMBRUCH_ZAHL = String.raw`[+−±]?\d+(?:[.,:]\d+)*`;
const UMBRUCH_EINHEIT = String.raw`(?:Std\.?|Stunden?|Min\.?|Minuten?|Uhr|%|h|€|[KM]B|px|\p{L}*[tT]age?n?|Wochen?|Monate?n?|Jahre?n?)`;
// Ein Wert: wahlweise „KW“ davor, Zahl, wahlweise Einheit (auch mit Bindestrich wie „80-%-Grenze“); zwei Werte mit „von“, „bis“, „aus“, Strich oder „/“
const UMBRUCH_WERT = String.raw`(?:KW${UMBRUCH_LEER}?)?${UMBRUCH_ZAHL}(?:[   -]?${UMBRUCH_EINHEIT}(?:-\p{L}+)?(?![\p{L}\d]))?`;
const UMBRUCH_VERBINDER = String.raw`(?:${UMBRUCH_LEER}+(?:von|bis|aus)${UMBRUCH_LEER}+|${UMBRUCH_LEER}*[–/-]${UMBRUCH_LEER}*)`;
const UMBRUCH = new RegExp(String.raw`(?<![\p{L}\d.,:])${UMBRUCH_WERT}(?:${UMBRUCH_VERBINDER}${UMBRUCH_WERT})*`, "gu");
// Stellen [Anfang, Ende] in text, die auf einer Zeile bleiben müssen. Eine Zahl allein (Uhrzeit, Versionsnummer) zählt nicht: In ihr bricht der Browser nie.
function untrennbar(text) {
  return [...text.matchAll(UMBRUCH)].filter(m => /[^\d.,:]/.test(m[0])).map(m => [m.index, m.index + m[0].length]);
}
// Text einer Stelle mit „ | “ an jedem Zeilenumbruch, "" ohne Umbruch. zeichen: [[Zeichen, oben, unten]], null ohne Kasten (Leerzeichen am Zeilenende).
// Neue Zeile: Die Mitte des Zeichens liegt unter dem vorigen und dessen Mitte über ihm; so bleibt eine große Zahl mit kleiner Einheit auf einer Zeile,
// und Zeilen, deren Kästen sich leicht überlappen (Zeilenhöhe kleiner als die Schrift), gelten trotzdem als zwei.
function umbruchStelle(zeichen) {
  let aus = "", vorher = null, bruch = false;
  for (const [c, oben, unten] of zeichen) {
    if (oben !== null && vorher && (oben + unten) / 2 > vorher[1] && (vorher[0] + vorher[1]) / 2 < oben) { aus = aus.trimEnd() + " | "; bruch = true; }
    if (oben !== null) vorher = [oben, unten];
    aus += c;
  }
  return bruch ? aus : "";
}
// Leerraum eines Textknotens als ein Leerzeichen je Zeichen (gleiche Länge, die Stellen bleiben gültig); geschützte Leerzeichen bleiben.
const umbruchLeer = t => t.replace(/[\t\n\r\f\v]/g, " ");
// ---- Ende Umbruch-Messung
// ---- Wiki-Ausschnitt (reine Funktionen, eigener Block für die Tests)
// Je Wiki-Bild ein Ausschnitt aus WIKI_AUSSCHNITT in werkzeuge/bauen/wiki_bilder.py (Felder dort und in ENTWICKLER.md, „Wiki-Bilder“): im Zustand und
// der Kombination seines Geräts zusätzlich zum Ganzseitenbild das Referenzbild <Kombination>--<Zustand>--wiki-<Wiki-Bild>.jpg. Trifft element mehrere
// sichtbare Elemente (Liste mit Komma), zeigt der Ausschnitt alle zusammen. Warum (Entscheidung des Entwicklers 24.11.2026): Im Wiki nur der Bereich,
// den die Stelle beschreibt, ohne Leisten, klein und leicht.
const WIKI_RAND = 16, WIKI_RAND_MIN = 2, WIKI_QUALITAET = 40;              // Rand in px ohne Feld rand, kleinster Abstand des Inhalts zur Bildkante; JPEG-Qualität der Wiki-Bilder (Seitenbilder: BILD_QUALITAET)
// Dateiname des Ausschnitts zum Wiki-Bild name aus dem Ganzseitenbild datei (wie quelle() in wiki_bilder.py).
const wikiName = (datei, name) => datei.replace(/\.jpg$/, `--wiki-${name}.jpg`);
// Einträge mit Ausschnitt je Zustand und Kombination: {Zustand: {Kombination: [[Wiki-Bild, Eintrag], …]}}; kombis: Gerät -> Kombination.
// Ohne element entsteht kein Bild (wiki_bilder.py bricht dann ab).
function wikiJeZustand(ausschnitte, kombis) {
  const je = {};
  for (const [name, a] of Object.entries(ausschnitte).filter(([, a]) => a.element)) ((je[a.zustand] ||= {})[kombis[a.geraet]] ||= []).push([name, a]);
  return je;
}
// Nummer der Markierung i (0, 1, …) als ①, ②, …
const wikiMarke = i => String.fromCodePoint(0x2460 + i);
// Abstand der Außenkante einer Marke vom markierten Element in px (Rahmen 4 px vor dem Element, Marke 34 px vor dem Rahmen, siehe markieren).
const WIKI_MARKE_AUSSEN = 38;
// Steht die Marke links neben dem Element (Kasten r, Seitenbreite breite)? Nur wenn sie dort aus der Seite ragte und rechts Platz hat, steht sie
// rechts (Knopf der linken Spalte am Handy, Gate 26.11.2026); sonst links.
const wikiMarkeLinks = (r, breite) => r.left - WIKI_MARKE_AUSSEN >= WIKI_RAND_MIN || r.right + WIKI_MARKE_AUSSEN > breite - WIKI_RAND_MIN;
// Kasten um alle Kästen ks (getBoundingClientRect), für einen Ausschnitt über mehrere Elemente.
const wikiVereint = ks => ({left: Math.min(...ks.map(r => r.left)), top: Math.min(...ks.map(r => r.top)), right: Math.max(...ks.map(r => r.right)), bottom: Math.max(...ks.map(r => r.bottom))});
// Rechteck des Ausschnitts (Seitenkoordinaten, clip des Bildes in aufnehmen()) aus dem Kasten r des Elements: rand px drumherum, an der Seite
// (breite × hoehe) abgeschnitten, ganze Pixel; breiter als hoechst: verkleinert (scale), nie vergrößert.
function wikiRechteck(r, rand, breite, hoehe, hoechst = Infinity) {
  const x = Math.max(0, Math.floor(r.left - rand)), y = Math.max(0, Math.floor(r.top - rand));
  const width = Math.min(breite, Math.ceil(r.right + rand)) - x, height = Math.min(hoehe, Math.ceil(r.bottom + rand)) - y;
  return {x, y, width, height, scale: Math.min(1, hoechst / width)};
}
// Maße des fertigen Bildes zum Rechteck c (wikiRechteck) in px: [Breite, Höhe].
const wikiMasse = c => [Math.round(c.width * c.scale), Math.round(c.height * c.scale)];
// Seiten des Bildes (clip aus wikiRechteck), an denen Inhalt (kaesten: Text, Bedienelemente, Marken; mit was: Name für die Meldung) näher als WIKI_RAND_MIN px an der Kante liegt
// oder darüber hinausragt; was ganz außerhalb liegt, zählt nicht. Warum (Auftrag des Entwicklers 24.11.2026): Am Seitenrand kappt wikiRechteck den
// Rand, dann klebt der Inhalt an der Bildkante. Der Hintergrund eines Blatts über die ganze Breite zählt nicht, nur sein Inhalt.
function wikiOhneRand(kaesten, clip) {
  const rechts = clip.x + clip.width, unten = clip.y + clip.height;
  const drin = kaesten.filter(r => r.right > clip.x && r.left < rechts && r.bottom > clip.y && r.top < unten);
  const nah = (seite, abstand) => { const r = drin.find(q => abstand(q) < WIKI_RAND_MIN); return r ? [r.was ? `${seite} (${r.was})` : seite] : []; };
  return [...nah("links", r => r.left - clip.x), ...nah("oben", r => r.top - clip.y), ...nah("rechts", r => rechts - r.right), ...nah("unten", r => unten - r.bottom)];
}
// Nachbarn, die fürs Bild unsichtbar werden: Geschwister der Ziele (Elemente und Markierungen) und ihrer Vorfahren, die das Feld um die Ziele nicht
// schneiden; sonst ragten Kanten der Karten davor und danach in den Rand. Liegt ein Ziel in einem festen Vorfahr (Blatt), fällt neben diesem und
// seinen Vorfahren alles weg, auch was überlappt (die Seite hinter dem Blatt, Prüfbefund 24.11.2026). Was zwischen mehreren Zielen liegt, bleibt;
// ebenso die Vorfahren (Hintergrund). stil(n): {display, position} (getComputedStyle), kasten(n): getBoundingClientRect. Jeder Nachbar einmal.
function wikiNachbarn(ziele, stil, kasten) {
  const enthaelt = (a, b) => { for (let n = b; n; n = n.parentElement) if (n === a) return true; return false; };
  const weg = new Set(ziele.flatMap(e => { const w = []; for (let n = e; n?.parentElement; n = n.parentElement) w.push(n); return w; }));   // ohne <html>
  const feld = wikiVereint(ziele.map(kasten)), schneidet = r => r.right > feld.left && r.left < feld.right && r.bottom > feld.top && r.top < feld.bottom;
  // display:contents hat keinen eigenen Kasten (0 × 0): dann zählen die Kinder (sonst verschwand „Standard-Wochenstunden“ neben der HO-Auswahl)
  const innen = k => stil(k).display === "contents" ? [...k.children].some(innen) : schneidet(kasten(k));
  const fest = [...weg].find(n => stil(n).position === "fixed"), aussen = n => !!fest && enthaelt(n, fest);   // Blatt und seine Vorfahren
  return [...weg].flatMap(n => [...(n.parentElement?.children || [])].map(k => [k, aussen(n)]))
    .filter(([k, immer]) => !weg.has(k) && !ziele.some(e => enthaelt(e, k)) && (immer || !innen(k))).map(([k]) => k)
    .filter((k, i, alle) => alle.indexOf(k) === i);
}
// Version anderer Geräte fürs öffentliche Wiki-Bild ausblenden (messen() maskiert sie als „Prüfung“): versionen (Elemente GERAET_VERSION) unsichtbar,
// vor („, Version “) am Ende des Texts davor weg. Rückgabe: alter Stand für wikiVersionZeigen. 3 = Node.TEXT_NODE (der Block läuft auch in Node).
function wikiVersionAus(versionen, vor) {
  const alt = versionen.map(v => [v, v.previousSibling, v.previousSibling?.data]);
  alt.forEach(([v, text, wert]) => { v.hidden = true; if (text?.nodeType === 3 && wert.endsWith(vor)) text.data = wert.slice(0, -vor.length); });
  return alt;
}
// Stellt nach dem Bild wieder her, was wikiVersionAus geändert hat.
function wikiVersionZeigen(alt) { alt.forEach(([v, text, wert]) => { v.hidden = false; if (text?.nodeType === 3) text.data = wert; }); }
// ---- Ende Wiki-Ausschnitt
// Längen in vh (auch dvh, svh, lvh) in wert als px bei der Fensterhöhe hoehe. W0 (08.12.2026): ganzeSeite vergrößert das Fenster auf
// Seitenhöhe; ohne Umrechnung wüchse alles, was in vh gemessen ist (Verlauf des Hintergrunds, min-height der Hülle, Höhe des Blatts).
function vhInPx(wert, hoehe) { return wert.replace(/(\d*\.?\d+)[dsl]?vh\b/g, (_, zahl) => `${+zahl * hoehe / 100}px`); }
// Schreibt in der Seite jeden Wert, den eine Regel mit vh trifft, bei der jetzigen Fensterhöhe (Gerät) als px fest (Inline, !important; der
// berechnete Wert, also der Sieger der Kaskade, Variablen mit vhInPx). Erst alle lesen, dann setzen. Pseudo-Elemente erreicht der Inline-Stil
// nicht (wie breitenWerte); eine Regel mit „::“ fällt ganz weg, auch der Teil a einer Liste „a, b::before“ (in app/web gibt es keine, 09.12.2026).
// -> [[Element, Eigenschaft, alter Inline-Wert, alter Vorrang]] zum Zurücksetzen.
function hoeheFestschreiben() {
  const regeln = liste => [...liste].flatMap(r => [...(r.style ? [r] : []), ...(r.cssRules ? regeln(r.cssRules) : [])]);
  const treffer = r => { try { return [...document.querySelectorAll(r.selectorText)]; } catch { return []; } };   // verschachtelte Regeln mit „&“
  const mitVh = [...document.styleSheets].flatMap(s => regeln(s.cssRules)).filter(r => r.selectorText && !r.selectorText.includes("::") && /\d[dsl]?vh\b/.test(r.style.cssText));
  const werte = mitVh.flatMap(r => treffer(r).flatMap(e => [...r.style].filter(p => /\d[dsl]?vh\b/.test(r.style.getPropertyValue(p)))
    .map(p => [e, p, e.style.getPropertyValue(p), e.style.getPropertyPriority(p), vhInPx(getComputedStyle(e).getPropertyValue(p), innerHeight)])));
  werte.forEach(([e, p, , , wert]) => e.style.setProperty(p, wert, "important"));
  return werte.map(w => w.slice(0, 4));
}
// ---- Feld-Vergleich (reine Funktionen, eigener Block für die Tests)
// Vergleicht zwei dekodierte Bilder so, wie JPEG sie speichert: Helligkeit (Y) je 8-px-Feld, Farbe (Cb, Cr) je 16-px-Feld (JPEG halbiert die
// Farbauflösung). Warum (gemessen 25.11.2026 in Chrome an 339 byte-verschiedenen Bildpaaren zweier Läufe, dunkel, hell, Stile, Qualität 55
// und 40, und an echten leisen Änderungen; ENTWICKLER.md „Design-Prüfung, Bildvergleich“): JPEG-Rauschen verschiebt einzelne Farbwerte um bis
// zu 48, das Mittel eines Felds aber kaum, weil JPEG es als Gleichanteil fein speichert: in den 313 Paaren ohne echte Änderung Helligkeit
// höchstens 3,13, Farbe höchstens 3,0. Grenze: Flächige Änderungen unter 4 Helligkeitsstufen fallen nicht auf. Eine leise echte Änderung
// verschiebt das Mittel der Felder, die sie berührt (Text 30 dunkler: bis 28, Knopf 1 px verschoben: bis 20, Akzent 12 mehr Rot: Farbe 7,4).
// Eine Änderung im Feld bei gleichem Mittel (andere Ziffer gleicher Breite) fällt über Spitze und Betragsmittel der Helligkeit auf (Rauschen
// bis 39 und 15).
const HELL_MITTEL = 4, FARBE_MITTEL = 4, STRUKTUR_SPITZE = 50, STRUKTUR_MITTEL = 8, FELD = 8, FARBFELD = 16;
// W4 (Debugging 29.11.2026): strengere Schwelle nur für die Gate-Breiten. Messung 30.11.2026 (10 Seiten bei 390 und 1920 px, je 3 Aufnahmen nach
// Neuladen): ohne captureBeyondViewport byte-gleich (Rest 0), mit ihm bis 2,83 Helligkeit und 2,31 Farbe, immer das erste Bild gegen die folgenden.
// Seit W0 (08.12.2026) entstehen alle Ganzseitenbilder ohne captureBeyondViewport (ganzeSeite), die Referenzen bei 375 und 1280 px werden neu
// abgelegt; ob GATE_SCHWELLE dann auch dort gilt, entscheidet die Messung nach dem Erneuern. Bis dahin bleibt dort 4.
const SCHWELLE = {hell: HELL_MITTEL, farbe: FARBE_MITTEL}, GATE_SCHWELLE = {hell: 3, farbe: 3};
const YCC = [[0.299, 0.587, 0.114], [-0.168736, -0.331264, 0.5], [0.5, -0.418688, -0.081312]];   // RGB -> Y, Cb, Cr (JFIF, wie JPEG)
// Summen der Unterschiede p - q (RGBA wie getImageData, je w × h Pixel): je 8-px-Feld Helligkeit (mit Vorzeichen und als Betrag), größter
// Betrag und Pixelzahl, je 16-px-Feld Cb und Cr mit Vorzeichen und Pixelzahl.
function feldSummen(p, q, w, h) {
  const fw = Math.ceil(w / FELD), cw = Math.ceil(w / FARBFELD), nf = fw * Math.ceil(h / FELD), nc = cw * Math.ceil(h / FARBFELD);
  const s = {fw, cw, hell: new Float64Array(nf), betrag: new Float64Array(nf), spitze: new Float64Array(nf), n: new Float64Array(nf),
    cb: new Float64Array(nc), cr: new Float64Array(nc), cn: new Float64Array(nc)};
  const [y, b, r] = YCC;
  for (let py = 0; py < h; py++) for (let px = 0; px < w; px++) {
    const i = (py * w + px) * 4, dr = p[i] - q[i], dg = p[i + 1] - q[i + 1], db = p[i + 2] - q[i + 2];
    const f = Math.floor(py / FELD) * fw + Math.floor(px / FELD), c = Math.floor(py / FARBFELD) * cw + Math.floor(px / FARBFELD);
    const dy = y[0] * dr + y[1] * dg + y[2] * db;
    s.hell[f] += dy; s.betrag[f] += Math.abs(dy); s.spitze[f] = Math.max(s.spitze[f], Math.abs(dy)); s.n[f]++;
    s.cb[c] += b[0] * dr + b[1] * dg + b[2] * db; s.cr[c] += r[0] * dr + r[1] * dg + r[2] * db; s.cn[c]++;
  }
  return s;
}
// Vergleicht p und q (RGBA, je w × h Pixel) in 8-px-Feldern: {felder: abweichende Felder, anteil: deren Anteil, kasten: [x0, y0, x1, y1] um alle
// abweichenden}. Ein Feld weicht ab, wenn sein Helligkeitsmittel, das Farbmittel seines 16-px-Felds (beide über schwelle: SCHWELLE oder
// GATE_SCHWELLE) oder seine Struktur (Spitze und Betragsmittel) über den Schwellen oben liegt.
function feldVergleich(p, q, w, h, schwelle = SCHWELLE) {
  const s = feldSummen(p, q, w, h), fh = Math.ceil(h / FELD);
  let felder = 0, kasten = [w, h, 0, 0];
  for (let fy = 0; fy < fh; fy++) for (let fx = 0; fx < s.fw; fx++) {
    const f = fy * s.fw + fx, c = Math.floor(fy * FELD / FARBFELD) * s.cw + Math.floor(fx * FELD / FARBFELD);
    const anders = Math.abs(s.hell[f] / s.n[f]) > schwelle.hell || Math.abs(s.cb[c] / s.cn[c]) > schwelle.farbe || Math.abs(s.cr[c] / s.cn[c]) > schwelle.farbe
      || (s.spitze[f] > STRUKTUR_SPITZE && s.betrag[f] / s.n[f] > STRUKTUR_MITTEL);
    if (!anders) continue;
    felder++;
    kasten = [Math.min(kasten[0], fx * FELD), Math.min(kasten[1], fy * FELD), Math.max(kasten[2], (fx + 1) * FELD), Math.max(kasten[3], (fy + 1) * FELD)];
  }
  return {felder, anteil: felder / (s.fw * fh), kasten};
}
// Ob ein Bild abweicht (v aus __bild: Zahl der abweichenden Felder, Maße alt/neu): schon ein Feld genügt, weil JPEG-Rauschen keins trifft
// (oben); ein Anteil oder eine Mindestzahl ließe kleine Änderungen auf hohen Seiten durch (kleiner Text 30 heller auf der Hilfe: 1 Feld).
const HOEHE_SPIEL = 2;
const bildAnders = v => v.felder > 0 || Math.abs(v.masse[1] - v.masse[3]) > HOEHE_SPIEL || v.masse[0] !== v.masse[2];
// ---- Ende Feld-Vergleich

// ---- Hilfen in der Seite (vor jedem Laden eingesetzt): feste Uhr, Warten bis Ruhe ist, Klicken, Felder füllen, Bildvergleich
// px: höchstens so hoch stellt ganzeSeite das Fenster (darüber wiederholt Chrome ab 16384 px den Seitenanfang, gemessen 09.12.2026); höhere
// Seiten nimmt es in Kacheln auf (kachelLagen).
const BILD_HOEHE_MAX = 16000;
// Warte-Anfragen des Sofort-Syncs (api/stand/warten, Ablage/warten) bleiben bis 25 s offen und zählen nicht als offene Anfrage, sonst wird die Seite nie still
const WARTE_ANFRAGE = /\/warten(\?|$)/;
const SCHRIFT_RUNDEN = 5;                                    // __schriftRuhig: so oft vergrößern und zwei Frames warten, bis die Lage ruhig ist
const IN_DER_SEITE = `(() => {
  const fest = new Date(2026, 10, 18, 10, 30).getTime(), D = Date;
  window.Date = class extends D { constructor(...a) { a.length ? super(...a) : super(fest); } static now() { return fest; } };
  window.__offen = 0; window.__offenUrl = []; const holen = window.fetch;   // __offenUrl: Adressen der offenen Anfragen, nur für den Grund in __ruhigGrund
  // __schreibt: Adressen, an denen der Dienst eine Änderung angenommen hat (frisch() setzt dann zurück), mit der Aktion aus dem Inhalt
  // („/api/stempel:start“): Nur Kommen und Verwerfen stellt STEMPEL_AUS wieder her. Die Vorschau der Planung und von „Krank eintragen“ fragt per POST und schreibt nichts.
  const aktion = o => { try { return JSON.parse(o?.body || "{}").aktion; } catch { return undefined; } };
  window.fetch = (...a) => { if (${WARTE_ANFRAGE}.test(String(a[0]))) return holen(...a); __offen++; const url = String(a[0]); __offenUrl.push(url); const schreibt = (a[1]?.method || "GET") !== "GET" && !["planung/vorschau", "krank/vorschau"].some(w => String(a[0]).includes(w)), was = aktion(a[1]);
    return holen(...a).then(r => { if (schreibt && r.ok) (window.__schreibt = window.__schreibt || new Set()).add(new URL(r.url).pathname + (was ? ":" + was : "")); return r; }).finally(() => setTimeout(() => { __offen--; __offenUrl.splice(__offenUrl.indexOf(url), 1); }, 0)); };
  window.__ruhig = async (max = 5000) => { const t = performance.now(); let still = 0;
    while (performance.now() - t < max) { await new Promise(r => setTimeout(r, 40)); if (__offen === 0 && !document.querySelector("#pl-vorschau:not([data-fertig])")) { if (++still >= 3) return true; } else still = 0; } return false; };   // die Planungs-Vorschau ruft erst nach einer Pause ab
  // Warum __ruhig falsch war (Befund „laden“): offene Anfragen mit Adresse oder die Planungs-Vorschau ohne Kennzeichen; so lässt sich eine Ursache messen statt raten.
  window.__ruhigGrund = () => [__offenUrl.length ? "offen: " + __offenUrl.join(", ") : "", document.querySelector("#pl-vorschau:not([data-fertig])") ? "Planungs-Vorschau nicht fertig" : ""].filter(Boolean).join("; ") || "keine offene Anfrage mehr (Zeit abgelaufen)";
  window.confirm = () => true; window.alert = () => {}; window.print = () => {}; window.showSaveFilePicker = undefined;
  const da = e => e.getClientRects().length > 0;
  // Knopftexte tragen zwischen Zahl und Einheit ein geschütztes Leerzeichen („30 h“); beide Seiten gleich behandeln
  const ohneNbsp = s => s.replace(/\u00a0/g, " ");
  window.__k = text => { const e = [...document.querySelectorAll("button, a, summary, [data-klick]")].find(x => da(x) && ohneNbsp(x.textContent).trim().startsWith(ohneNbsp(text))); if (!e) throw new Error("Knopf fehlt: " + text); e.click(); };
  window.__f = (sel, wert) => { const e = document.querySelector(sel); if (!e) throw new Error("Feld fehlt: " + sel); e.value = wert; for (const n of ["input", "change", "blur"]) e.dispatchEvent(new Event(n, {bubbles: true})); };
  window.__api = (m, p, b) => fetch("api" + p, {method: m, headers: {"Content-Type": "application/json"}, body: b ? JSON.stringify(b) : undefined}).then(r => r.status);
  // Schrift des Geräts größer: alle noch nicht vergrößerten Elemente, Größen zuerst gelesen. Wer nur die schon große Schrift eines früher vergrößerten
  // Elternteils erbt, bleibt so; sonst würde ein später neu aufgebautes Blatt doppelt vergrößert (Prüfung 17.11.2026: Befunde je nach Reihenfolge).
  // Grenze: relative Größen (<small> ohne eigene Regel) unter einem früher vergrößerten Elternteil werden doppelt vergrößert; das macht die Prüfung nur strenger.
  // Ohne Übergang (wie sichtbarkeit): Bei reduzierter Bewegung gibt grundlage.css jedem Element 0,01 ms für alle Eigenschaften, bis zum nächsten Frame
  // galt sonst die alte Größe und __lage meldete „sprung“ (Letzte Reste 30.11.2026, gemessen 16 statt 32 px; am Gerät ist die Schrift von Anfang an groß).
  window.__schrift = f => { const erbt = new Set(), neu = [...document.body.querySelectorAll("*")].filter(e => !e.__gr), gr = neu.map(e => { const p = e.parentElement, g = parseFloat(getComputedStyle(e).fontSize); if ((p?.__gr || erbt.has(p)) && g === parseFloat(getComputedStyle(p).fontSize)) { erbt.add(e); return 0; } return g; }); const alt = neu.map(e => e.style.transitionProperty); neu.forEach((e, i) => { e.style.transitionProperty = "none"; if (gr[i]) e.style.fontSize = gr[i] * f + "px"; e.__gr = 1; }); document.body.offsetWidth; neu.forEach((e, i) => { e.style.transitionProperty = alt[i]; }); };
  window.__lage = () => [...document.querySelectorAll("#inhalt > *, #reiter-inhalt > *, #tag-daneben > *, #inhalt .card, #blatt.auf #blatt-inh > *")].map(e => Math.round(e.getBoundingClientRect().top)).join(",");
  // Vergrößert, bis nichts mehr nachwächst (Lage der Karten und des Felds mit Fokus gleich), höchstens ${SCHRIFT_RUNDEN} Runden: was die Seite nach dem Klick-Skript
  // nachzeichnet, wuchs sonst nach dem neuen Fokus (Feld 1 bis 7 px unter dem Bildrand, nur im vollen Lauf; Design-Abschluss 30.11.2026).
  window.__schriftRuhig = async f => { for (let i = 0, vor = null; i < ${SCHRIFT_RUNDEN}; i++) { __schrift(f); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); const jetzt = __lage() + "|" + document.activeElement?.getBoundingClientRect().bottom; if (jetzt === vor) return; vor = jetzt; } };
  // Vor dem Bild: Schriftgrößen als px festschreiben (sichtbar gleich) und zwei Frames abwarten. Warum (beides gemessen 19.11.2026, unter Last):
  // Chrome rechnet beim Ganzseitenbild auf Seiten mit Container-Abfragen (@container) vw-Schriften neu und zeichnet sie oft in der Mindestgröße
  // (Jahrestabelle clamp(11px, 3.1vw, 14px): 5 von 6 Bildern 11 statt 14 px, mit festen Größen 8 von 8 richtig). Ohne frischen Frame nimmt es den
  // zuletzt gezeichneten Stand (Fokus-Zustände: Seitenleiste noch an der alten Bildlauf-Stelle, 3 von 6; Text in Unterpixel-Lage je nach Vorgänger).
  // Regeln, die von der Fensterbreite abhängen: in @media mit Breite und in @container (Behälter schrumpfen mit dem Fenster)
  const breitenRegeln = () => [...document.styleSheets].flatMap(s => [...s.cssRules]).filter(r => (r instanceof CSSMediaRule && /width/.test(r.conditionText)) || r instanceof CSSContainerRule)
    .flatMap(r => [...r.cssRules]).filter(x => x.selectorText && !x.selectorText.includes("::"));
  // Werte dieser Regeln je getroffenes Element [Element, Eigenschaft, alter Inline-Wert, alter Vorrang, berechneter Wert, Vorrang der Regel]. Warum
  // (gemessen 24.11.2026, hilfe/stil-lizenztext bei 768 und 1280 px): Das Ganzseitenbild setzt das Fenster bei offenem Blatt kurz auf 1 × 1 px
  // (resize-Ereignis in der Seite), dann gilt @media (max-width:699px), die Seitenleiste sprang auf 64 px und lag je nach Zeitpunkt so im Bild (17–56 % der Fläche).
  const breitenWerte = () => breitenRegeln().flatMap(x => [...document.querySelectorAll(x.selectorText)].flatMap(e => [...x.style].map(p =>
    [e, p, e.style.getPropertyValue(p), e.style.getPropertyPriority(p), getComputedStyle(e).getPropertyValue(p), x.style.getPropertyPriority(p)])));
  // fussZeigen: nur wenn das Bild die Fußzeile selbst zeigt (Zustand „fusszeile“, Ausschnitt mit leiste: true). Sonst ist sie unsichtbar und ihr
  // Platz bleibt (Entscheidung des Entwicklers 24.11.2026: Seitenbilder ohne Fußzeile, sie hat ihren eigenen Zustand).
  // Setzt visibility ohne Übergang, auch für die Kinder (sie erben den Wert). Warum (gemessen 24.11.2026): Bei reduzierter Bewegung kürzt grundlage.css
  // Übergänge nur auf 0,01 ms, nicht auf 0; bis zum nächsten Frame blieb die Fußzeile nach dem Zurücksetzen „hidden“, ihr Text fehlte je nach Last im Text-Abdruck.
  // Über element.style statt eines <style>-Elements: Das verbietet die Content-Security-Policy der App.
  const sichtbarkeit = (n, wert) => {
    const alle = [n, ...n.querySelectorAll("*")], alt = alle.map(e => e.style.transitionProperty);
    alle.forEach(e => { e.style.transitionProperty = "none"; });
    n.style.visibility = wert; document.body.offsetWidth;
    alle.forEach((e, i) => { e.style.transitionProperty = alt[i]; });
  };
  // Hält resize vom Fenster und von visualViewport fern, solange ganzeSeite das Fenster vergrößert (W0, 08.12.2026): sonst rechnet die App mit
  // der Seitenhöhe (monatKlebt klebt die Kennzahlen-Spalte, die Tastatur-Erkennung vergleicht mit der Bildschirmhöhe). Fangend registriert,
  // feuert am Ziel vor den Hörern der App.
  const resizeFern = e => e.stopImmediatePropagation();
  // Ebenso scroll beim Bildlauf zu einer Kachel (ganzeSeite): sonst blendete die App den Sprungknopf mit Übergang ein, die Kachel wäre unruhig
  window.__scrollFern = resizeFern;
  // Feste Elemente über die ganze Fensterhöhe (#blatt, Seitenleiste) wachsen im hohen Fenster von ganzeSeite mit; padding-bottom um den Überhang
  // größer hält ihren Inhalt (Blatt unten am Handy oder mittig im Web, Abmelden unten in der Seitenleiste) an der Stelle wie am Gerät.
  // Überhang höchstens bis BILD_HOEHE_MAX: höher wird das Fenster nicht, sonst wäre das Polster größer als das Element (Prüfbefund Runde 2, 09.12.2026).
  // Mit !important, sonst gewönne eine !important-Regel des Stylesheets. Ausgelassen: Elemente, deren height oder max-height hoeheFestschreiben
  // (Rückgabe hoeheAlt) auf Gerätehöhe festgeschrieben hat (height: 100vh statt inset); sie wachsen nicht mit, ein Polster ließe ihren Inhalt
  // zusammenfallen (Prüfbefund Runde 3, 09.12.2026). Erst alle lesen, dann setzen. -> [[Element, Eigenschaft, alter Inline-Wert, alter Vorrang]] für __nachBild.
  const HOEHE_FEST = ["height", "max-height"];
  const inlineAlt = (e, p) => [e, p, e.style.getPropertyValue(p), e.style.getPropertyPriority(p)];
  const vollHoch = e => { const r = e.getBoundingClientRect(); return r.top <= 0 && r.bottom >= innerHeight; };
  const vollPolstern = hoeheAlt => {
    const mehr = Math.min(document.documentElement.scrollHeight, ${BILD_HOEHE_MAX}) - innerHeight;
    if (mehr <= 0) return [];
    const fest = new Set(hoeheAlt.filter(([, p]) => HOEHE_FEST.includes(p)).map(([e]) => e));
    const voll = [...document.body.querySelectorAll("*")].filter(e => !fest.has(e) && da(e) && getComputedStyle(e).position === "fixed" && vollHoch(e));
    const werte = voll.map(e => [inlineAlt(e, "padding-bottom"), parseFloat(getComputedStyle(e).paddingBottom)]);
    werte.forEach(([[e], polster]) => e.style.setProperty("padding-bottom", polster + mehr + "px", "important"));
    return werte.map(([alt]) => alt);
  };
  // Offene Popover und Dialoge ohne volle Höhe (wie .hilfe-pop: inset 0, margin auto; die vollen hält vollPolstern) stünden im hohen Fenster von ganzeSeite in der Mitte der ganzen Seite,
  // am Gerät stehen sie in der Mitte des Bildschirms: Oberkante wie bei Gerätehöhe festschreiben (Prüfbefund Runde 2, 09.12.2026). Leisten unten
  // (#nav, #toast) bleiben am Seitenende wie am Gerät am Ende des Bildlaufs. Erst alle lesen, dann setzen. -> Rückgabe wie vollPolstern.
  const OBEN_FEST = ["top", "bottom", "margin-top", "margin-bottom"];
  const obenFesthalten = () => {
    const offen = [...document.querySelectorAll(":popover-open, dialog[open]")].filter(e => da(e) && getComputedStyle(e).position === "fixed" && !vollHoch(e))
      .map(e => [e, e.getBoundingClientRect().top]);
    const alt = offen.flatMap(([e]) => OBEN_FEST.map(p => inlineAlt(e, p)));
    offen.forEach(([e, oben]) => { e.style.setProperty("top", oben + "px", "important"); e.style.setProperty("bottom", "auto", "important");
      e.style.setProperty("margin-top", "0", "important"); e.style.setProperty("margin-bottom", "0", "important"); });
    return alt;
  };
  // Text-Maske (TEXT_MASKE_CSS) als eigenes Stylesheet (adoptedStyleSheets: ein style-Knoten verstößt gegen die CSP der App, Befund „konsole“);
  // __maskeAus nimmt es wieder weg (__nachBild)
  window.__maskeAus = () => { document.adoptedStyleSheets = document.adoptedStyleSheets.filter(b => b !== window.__maske); window.__maske = null; };
  window.__vorBild = async (fussZeigen = false, ganz = false, maske = false) => {
    if (maske) { window.__maske = new CSSStyleSheet(); __maske.replaceSync(${JSON.stringify(TEXT_MASKE_CSS)}); document.adoptedStyleSheets = [...document.adoptedStyleSheets, __maske]; }
    window.__fussAlt = fussZeigen ? [] : [...document.querySelectorAll(${JSON.stringify(FUSSZEILE)})].map(n => [n, n.style.visibility]);
    __fussAlt.forEach(([n]) => sichtbarkeit(n, "hidden"));
    const gr =[...document.querySelectorAll("*")].map(e => [e, e.style.fontSize, getComputedStyle(e).fontSize]);   // erst alle lesen, dann setzen: sonst rechnet Chrome nach jedem Setzen neu
    gr.forEach(([e, , g]) => { e.style.fontSize = g; });
    window.__vorBildAlt = gr;
    window.__festAlt = breitenWerte();                 // ebenso erst alle lesen, dann setzen
    __festAlt.forEach(([e, p, , , wert, vorrang]) => e.style.setProperty(p, wert, vorrang));
    // Das 1 × 1 px des Ganzseitenbilds löst auch weitMq (min-width: 900px) aus; darstellung() schaltete data-design kurz auf „handy“, und je nach
    // Zeitpunkt lag das im Bild (gemessen 26.11.2026, hilfe/aufgeklappt bei 1280 px). Seiten ohne die App (Anmeldedienst) haben kein weitMq.
    if (typeof weitMq === "object") weitMq.removeEventListener("change", darstellung);
    scrollTo(0, 0);   // Fokus-Zustände: focus() scrollt, die Vollbild-Aufnahme hielte mitlaufende Leisten (Seitenleiste, Sprungknopf) an dieser Stelle fest
    // Nur fürs Ganzseitenbild (ganzeSeite): Layout bei Gerätehöhe festhalten; das hohe Fenster streckt feste Flächen (Blatt, Seitenleiste) selbst,
    // vollPolstern hält ihren Inhalt an der Stelle
    window.__hoeheAlt = ganz ? hoeheFestschreiben() : [];
    window.__polsterAlt = ganz ? [...vollPolstern(__hoeheAlt), ...obenFesthalten()] : [];   // nach hoeheFestschreiben: erst dann ist die Seitenhöhe die von ganzeSeite
    if (ganz) for (const ziel of [window, window.visualViewport].filter(Boolean)) ziel.addEventListener("resize", resizeFern, true);
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  };
  // Ausschnitt a ({element, rand, markieren, leiste, breite}: Eintrag aus WIKI_AUSSCHNITT oder Schalter ausschnitt), nach __vorBild (Bildlauf oben,
  // Seitenkoordinaten = Kasten): Rechteck um die Elemente und Markierungen mit Rand, höchstens a.breite px breit (verkleinert). Ohne a.leiste sind
  // alle Leisten (WIKI_LEISTEN) bis __ausschnittEnde unsichtbar; liegt das Element in einer Leiste, fehlt leiste: true (Fehler statt leerem Bild).
  // Markierungen: Rahmen in Akzentfarbe mit Nummer ①②, nur für das Bild. Maße des fertigen Bildes in __wikiMasse.
  const vhInPx = ${vhInPx}, hoeheFestschreiben = ${hoeheFestschreiben}, wikiRechteck = ${wikiRechteck}, wikiVereint = ${wikiVereint}, wikiMarke = ${wikiMarke}, wikiMarkeLinks = ${wikiMarkeLinks}, WIKI_MARKE_AUSSEN = ${WIKI_MARKE_AUSSEN}, wikiMasse = ${wikiMasse}, wikiNachbarn = ${wikiNachbarn}, WIKI_RAND_MIN = ${WIKI_RAND_MIN}, wikiOhneRand = ${wikiOhneRand}, wikiVersionAus = ${wikiVersionAus}, wikiVersionZeigen = ${wikiVersionZeigen};
  const markieren = (wahl, i) => {
    const e = [...document.querySelectorAll(wahl)].find(da); if (!e) throw new Error("Markierung fehlt: " + wahl);
    const r = e.getBoundingClientRect(), m = document.createElement("div"), n = document.createElement("span");
    m.style.cssText = \`position:absolute;left:\${r.left + scrollX - 4}px;top:\${r.top + scrollY - 4}px;width:\${r.width + 8}px;height:\${r.height + 8}px;border:3px solid var(--acc);border-radius:10px;box-sizing:border-box;pointer-events:none;z-index:2147483647\`;
    n.textContent = wikiMarke(i);
    const seite = wikiMarkeLinks({left: r.left + scrollX, right: r.right + scrollX}, document.documentElement.scrollWidth) ? "left" : "right";
    n.style.cssText = \`position:absolute;\${seite}:-34px;top:-4px;width:26px;height:26px;border-radius:50%;background:var(--acc);color:var(--acc-t,#fff);font:700 18px/26px system-ui,sans-serif;text-align:center\`;
    m.append(n); document.documentElement.append(m); return m;
  };
  // Kästen des sichtbaren Inhalts von e für wikiOhneRand: Zeilen der Texte und Bedienelemente, Bilder und Symbole. Ohne Text für Bildschirmleser
  // (.sr: 1 px, unsichtbar, liegt oft am Rand der Kachel; Fund der ersten Läufe 25.11.2026)
  const kasten = (r, was) => ({left: r.left, top: r.top, right: r.right, bottom: r.bottom, was});
  // Teil von r, den Rollbereiche über k nicht abschneiden (Design-Lauf 09.12.2026: „Tag leeren“ lag in der Karte neben der Ansicht weggerollt unter
  // der Kartenkante und galt als Inhalt an der Bildkante); null, wenn nichts davon sichtbar ist. Seite und body rollen nicht im Ausschnitt. Ab k selbst:
  // ein Text in einem 1-px-Kasten mit overflow:hidden (span.band-lang am Handy, nur für Screenreader) ist unsichtbar.
  const ungerollt = (k, r) => { let q = kasten(r, wer(k));
    for (let p = k; p && p !== document.body; p = p.parentElement) { const s = getComputedStyle(p); if (s.overflowX === "visible" && s.overflowY === "visible") continue;
      const b = p.getBoundingClientRect(); q = {...q, left: Math.max(q.left, b.left), top: Math.max(q.top, b.top), right: Math.min(q.right, b.right), bottom: Math.min(q.bottom, b.bottom)}; }
    return q.right - q.left > 1 && q.bottom - q.top > 1 ? q : null; };
  const inhaltKaesten = e => { const aus = [], lauf = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let n = lauf.nextNode(); n; n = lauf.nextNode()) { if (!n.textContent.trim() || n.parentElement.closest(".sr") || !n.parentElement.checkVisibility({visibilityProperty: true})) continue;
      const b = document.createRange(); b.selectNodeContents(n); aus.push(...[...b.getClientRects()].map(q => ungerollt(n.parentElement, q))); }
    for (const k of [e, ...e.querySelectorAll("button, input, select, textarea, img, svg, canvas")]) if (k.matches("button, input, select, textarea, img, svg, canvas") && k.checkVisibility({visibilityProperty: true})) aus.push(ungerollt(k, k.getBoundingClientRect()));
    return aus.filter(Boolean); };
  window.__ausschnitt = a => {
    const es = [...document.querySelectorAll(a.element)].filter(da); if (!es.length) throw new Error("Wiki-Ausschnitt fehlt: " + a.element);
    const leisten = [...document.querySelectorAll(${JSON.stringify(WIKI_LEISTEN)})];
    if (!a.leiste && leisten.some(n => es.some(e => n.contains(e)))) throw new Error("Wiki-Ausschnitt liegt in einer Leiste, dafür leiste: true setzen: " + a.element);
    window.__ausgeblendet = a.leiste ? [] : leisten.map(n => [n, n.style.visibility]);
    __ausgeblendet.forEach(([n]) => sichtbarkeit(n, "hidden"));
    const ziele = [...es, ...(a.markieren || []).map(w => [...document.querySelectorAll(w)].find(da)).filter(Boolean)];
    window.__nachbarn = wikiNachbarn(ziele, getComputedStyle, e => e.getBoundingClientRect()).map(k => [k, k.style.visibility]);
    __nachbarn.forEach(([n]) => sichtbarkeit(n, "hidden"));
    window.__versionAus = wikiVersionAus([...document.querySelectorAll(${JSON.stringify(GERAET_VERSION)})], ${JSON.stringify(GERAET_VERSION_VOR)});
    window.__marken = (a.markieren || []).map(markieren);
    // Fokusrahmen gehört nicht ins Wiki-Bild (er sah wie ein Fehler aus), außer der Eintrag zeigt ihn (fokus: true); __ausschnittEnde setzt ihn zurück
    window.__fokusAlt = a.fokus ? null : document.activeElement;
    if (!a.fokus) document.activeElement?.blur();
    // Marke ① steht links außen neben dem Rahmen (innen deckte sie die Beschriftung) und zählt zum Rechteck, sonst schnitte der Rand sie ab
    const kaesten = [...es, ...__marken.flatMap(m => [m, m.firstChild])].map(e => e.getBoundingClientRect());
    const feld = wikiVereint(kaesten);
    // Ziele ohne Fläche (in einem zugeklappten <details>) ergäben nur den Rand als Bild: klar melden statt still ein leeres Wiki-Bild
    if (feld.right - feld.left < 1 || feld.bottom - feld.top < 1) throw new Error("Wiki-Ausschnitt ohne Fläche (zugeklappt?): " + a.element);
    const clip = wikiRechteck(feld, a.rand ?? ${WIKI_RAND}, document.documentElement.scrollWidth, document.documentElement.scrollHeight, a.breite);
    window.__wikiMasse = wikiMasse(clip);
    window.__wikiOhneRand = wikiOhneRand([...es.flatMap(inhaltKaesten), ...__marken.flatMap(m => [m, m.firstChild]).map(e => e.getBoundingClientRect())], clip);
    return clip;
  };
  window.__ausschnittEnde = () => {
    // umgekehrt wie in __ausschnitt: Leisten, die auch Nachbarn waren (#seite, #nav), merkten dort schon „hidden“ als alten Wert (Befund 11.12.2026)
    (window.__nachbarn || []).forEach(([n, alt]) => sichtbarkeit(n, alt)); window.__nachbarn = null;
    (window.__ausgeblendet || []).forEach(([n, alt]) => sichtbarkeit(n, alt)); window.__ausgeblendet = null;
    (window.__marken || []).forEach(m => m.remove()); window.__marken = null;
    wikiVersionZeigen(window.__versionAus || []); window.__versionAus = null;
    window.__fokusAlt?.focus?.({preventScroll: true}); window.__fokusAlt = null;
  };
  // Nach dem Bild: festgeschriebene vh-Werte, Polster fester Elemente, resize-Sperre, Fußzeile, Schriftgrößen und Werte der Breiten-Regeln wieder wie vorher (der Rundgang klickt auf derselben Seite weiter).
  window.__nachBild = () => {
    __maskeAus();
    (window.__polsterAlt || []).forEach(([e, p, alt, altVorrang]) => e.style.setProperty(p, alt, altVorrang));
    window.__polsterAlt = null;
    (window.__hoeheAlt || []).reverse().forEach(([e, p, alt, altVorrang]) => e.style.setProperty(p, alt, altVorrang));   // zuerst: setzt auch font-size
    window.__hoeheAlt = null;
    for (const ziel of [window, window.visualViewport].filter(Boolean)) ziel.removeEventListener("resize", resizeFern, true);
    (window.__fussAlt || []).forEach(([n, alt]) => sichtbarkeit(n, alt));
    window.__fussAlt = null;
    (window.__vorBildAlt || []).forEach(([e, alt]) => { e.style.fontSize = alt; });
    window.__vorBildAlt = null;
    (window.__festAlt || []).reverse().forEach(([e, p, alt, altVorrang]) => e.style.setProperty(p, alt, altVorrang));
    window.__festAlt = null;
    if (typeof weitMq === "object") weitMq.addEventListener("change", darstellung);
  };
  // Je sichtbarem Textknoten „Selektor x y Größe Schriftart Farbe Stärke Schnitt“ und schriftZusatz (Lage der ersten Zeile in ganzen px zur Seite; nur die erste Schriftart der Liste) für textMitSchrift: das maskierte Bild
  // zeigt die Schrift nicht. Gelesen im Moment des Bildes (aufnehmen), danach gibt __nachBild Höhen und Schriftgrößen wieder frei.
  window.__schriftEintraege = () => { const aus = [], lauf = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = lauf.nextNode(); n; n = lauf.nextNode()) { const e = n.parentElement;
      if (!n.textContent.trim() || !e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
      const b = document.createRange(); b.selectNodeContents(n); const r = [...b.getClientRects()].find(q => q.width > 0 && q.height > 0); if (!r) continue;
      const s = getComputedStyle(e), deckkraefte = [], filter = []; for (let v = e; v; v = v.parentElement) { const sv = getComputedStyle(v); deckkraefte.push(parseFloat(sv.opacity)); filter.push(sv.filter); }
      aus.push(\`\${wer(e)} \${Math.round(r.left + scrollX)} \${Math.round(r.top + scrollY)} \${s.fontSize} \${s.fontFamily.split(",")[0]} \${s.color} \${s.fontWeight} \${s.fontStyle} \${schriftZusatz(deckkraefte, s.letterSpacing, s.wordSpacing, filter)}\`); }
    return aus; };
  ${schriftZusatz}
  // Sichtbarer Text der Seite. Die ausgeblendete Meldung unten ist nur durchsichtig (opacity 0), ihr Text zählt nicht.
  // Grenze: Werte in Eingabefeldern (input, textarea) stehen nicht in innerText, eine geänderte Zahl dort sieht nur das Bild.
  window.__text = () => {
    const t = document.querySelector("#toast:not(.an)");
    if (t) t.style.display = "none";
    try { return document.body.innerText; } finally { if (t) t.style.display = ""; }
  };
  // Gequetschter Text (gequetscht()) je Textknoten: Breite über alle Zeilen, Zeilen = Zeilenkästen mit neuer Oberkante. Ohne aria-hidden (Symbole)
  // und Text für Bildschirmleser (.sr: 1 px breit mit Absicht). Ergebnis: Selektor, Textanfang, Breite und Zeilen.
  const QUETSCH_WOERTER = ${QUETSCH_WOERTER}, QUETSCH_ZEICHEN = ${QUETSCH_ZEICHEN}, QUETSCH_BREITE = ${QUETSCH_BREITE};
  ${gequetscht}
  // Kurzer Selektor eines Elements für eine Meldung: Tag, Kennung und Klassen, höchstens 60 Zeichen
  const wer = e => (e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (typeof e.className === "string" && e.className.trim() ? "." + e.className.trim().split(/\\s+/).join(".") : "")).slice(0, 60);
  window.__quetsch =() => { const aus = new Set(), lauf = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = lauf.nextNode(); n; n = lauf.nextNode()) {
      const e = n.parentElement; if (!n.textContent.trim() || e.closest("[aria-hidden=true], .sr") || !e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
      const b = document.createRange(); b.selectNodeContents(n);
      const r = [...b.getClientRects()].filter(q => q.width > 1 && q.height > 1).sort((p, q) => p.top - q.top); if (!r.length) continue;
      const zeilen = r.filter((q, i) => !i || q.top > r[i - 1].top + q.height / 2).length, breite = Math.max(...r.map(q => q.right)) - Math.min(...r.map(q => q.left));
      if (gequetscht(n.textContent, breite, zeilen)) aus.add(\`\${wer(e)} „\${n.textContent.trim().slice(0, 24)}“ (\${Math.round(breite)} px, \${zeilen} Zeilen)\`);
    }
    return [...aus]; };
  // Stand für barriereBefunde() (Debugging 29.11.2026). fokus: jedes sichtbare Bedienelement einmal fokussieren und prüfen, ob sich sein Stil, der
  // seiner Pseudo-Elemente oder seiner nächsten Vorfahren ändert (Fokusring am Element, an ::before oder an der Kachel). Felder nie: ihr blur
  // normalisiert Eingaben und rechnet neu. Nur, wenn kein Bedienelement den Fokus hat (Seite, Inhalt oder Blatt selbst): Ein Zustand mit Fokus auf
  // einem Knopf, Reiter oder Feld sähe nach dem Zurückgeben anders aus (Bildabweichung am Reiter, Lauf 29.11.). Danach Fokus und Rollstand wie vorher.
  const BARRIERE_FOKUS = 'a[href], button:not([disabled]), summary, [tabindex]:not([tabindex="-1"]):not(input, select, textarea)', FOKUS_VORFAHREN = 4, FOKUS_HOECHSTENS = 150;
  const FOKUS_BEHAELTER = "#inhalt, #blatt-inh";
  const fokusStil = e => { const t = [];
    for (const p of [null, "::before", "::after"]) { const c = getComputedStyle(e, p); t.push(c.outlineStyle, c.outlineWidth, c.outlineColor, c.boxShadow, c.backgroundColor, c.borderColor, c.content); }
    for (let v = e.parentElement, i = 0; v && i < FOKUS_VORFAHREN; v = v.parentElement, i++) { const c = getComputedStyle(v); t.push(c.outlineStyle, c.outlineWidth, c.boxShadow); }
    return t.join("|"); };
  const ohneFokus = sicht => {
    const alt = document.activeElement, inh = document.querySelector("#blatt-inh"), oben = inh?.scrollTop, aus = [];
    if (alt && alt !== document.body && !alt.matches(FOKUS_BEHAELTER)) return aus;
    for (const e of [...document.querySelectorAll(BARRIERE_FOKUS)].filter(e => e !== alt && sicht(e) && !e.closest("[inert]")).slice(0, FOKUS_HOECHSTENS)) {
      const vor = fokusStil(e); e.focus({preventScroll: true, focusVisible: true});
      if (document.activeElement === e && fokusStil(e) === vor) aus.push(wer(e) + " „" + (e.getAttribute("aria-label") || e.textContent).trim().slice(0, 20) + "“");
    }
    if (alt && alt !== document.body) alt.focus({preventScroll: true}); else document.activeElement?.blur();
    if (inh) inh.scrollTop = oben;
    return aus; };
  window.__ohneFokus = () => ohneFokus(e => e.checkVisibility({opacityProperty: true, visibilityProperty: true}));
  window.__barriere = () => {
    const sicht = e => e.checkVisibility({opacityProperty: true, visibilityProperty: true}), alle = s => [...document.querySelectorAll(s)];
    const dlg = document.querySelector("#blatt.auf #blatt-inh, dialog[open]"), wurzel = dlg || document;
    const ueberschriften = [...wurzel.querySelectorAll("h1, h2, h3, h4, h5, h6, [role=heading]")].filter(h => sicht(h) && !h.closest("[aria-hidden=true]") && (dlg || !h.closest("#blatt")))
      .map(h => [/^H\\d$/.test(h.tagName) ? +h.tagName[1] : +h.getAttribute("aria-level") || 2, h.textContent.trim().slice(0, 30)]);
    const verweise = [];
    for (const attr of ["aria-describedby", "aria-labelledby", "aria-controls"]) for (const e of alle("[" + attr + "]"))
      for (const id of e.getAttribute(attr).split(/\\s+/)) if (id && !document.getElementById(id)) verweise.push([wer(e), attr, id]);
    const beschrieben = e => (e.getAttribute("aria-describedby") || "").split(/\\s+/).some(id => id && document.getElementById(id)?.textContent.trim());
    return {blatt: !!dlg, h1: alle("h1").filter(sicht).length, main: alle("main, [role=main]").length, ueberschriften, verweise,
      tabindexPositiv: alle("[tabindex]").filter(e => e.tabIndex > 0).map(wer), ungueltig: alle("[aria-invalid=true]").filter(e => !beschrieben(e)).map(wer),
      dialog: dlg && {name: !!(dlg.getAttribute("aria-label") || dlg.getAttribute("aria-labelledby")), modal: dlg.getAttribute("aria-modal") === "true" || dlg.matches(":modal"), fokusDrin: dlg.contains(document.activeElement)},
      bewegung: document.getAnimations().filter(a => a.playState === "running").map(a => [a.effect?.target ? wer(a.effect.target) : "?", Math.min(a.effect?.getComputedTiming().activeDuration || 0, Number.MAX_SAFE_INTEGER)]),   // endlos: sonst null im JSON
      weniger: matchMedia("(prefers-reduced-motion: reduce)").matches, ohneFokus: []};
  };
  // Zahl und Einheit über einen Umbruch (untrennbar(), umbruchStelle()): Text je Block (nächster Vorfahr, der nicht inline ist) aus seinen sichtbaren
  // Textknoten, ein <br> und ein Zeilenwechsel in vorformatiertem Text (white-space pre…, break-spaces) trennen; ohne aria-hidden, Bildschirmleser-Text (.sr)
  // und SVG (Achsen stehen frei, umbrechen nie). Kasten je Zeichen per Range. Ein Block ohne Kennung und Klasse wird mit seinem nächsten Vorfahren genannt.
  const UMBRUCH = ${UMBRUCH};
  ${untrennbar}
  ${umbruchStelle}
  const umbruchLeer = ${umbruchLeer};
  window.__umbruch = () => { const aus = new Set(), bloecke = new Map(), zuBlock = new Map(), lauf = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    const block = e => { if (!zuBlock.has(e)) zuBlock.set(e, e.parentElement && ["inline", "contents"].includes(getComputedStyle(e).display) ? block(e.parentElement) : e); return zuBlock.get(e); };
    const teile = e => { const b = block(e); if (!bloecke.has(b)) bloecke.set(b, []); return bloecke.get(b); };
    for (let n = lauf.nextNode(); n; n = lauf.nextNode()) {
      if (n.nodeType === Node.ELEMENT_NODE) { if (n.tagName === "BR") teile(n).push({text: "\\n"}); continue; }
      const e = n.parentElement; if (!n.textContent || e.closest("[aria-hidden=true], .sr, svg") || !e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
      teile(e).push({knoten: n, text: /^pre|break-spaces/.test(getComputedStyle(e).whiteSpace) ? n.textContent : umbruchLeer(n.textContent)});
    }
    for (const [b, liste] of bloecke) {
      let anfang = 0; const orte = liste.map(t => { const o = {...t, anfang}; anfang += t.text.length; return o; }), ganz = liste.map(t => t.text).join("");
      for (const [von, bis] of untrennbar(ganz)) {
        const zeichen = [];
        for (let i = von; i < bis; i++) {
          const o = orte.findLast(x => x.anfang <= i), r = document.createRange(); r.setStart(o.knoten, i - o.anfang); r.setEnd(o.knoten, i - o.anfang + 1);
          const k = [...r.getClientRects()].find(q => q.width > 0 && q.height > 1);
          zeichen.push(k ? [ganz[i], k.top, k.bottom] : [ganz[i], null, null]);
        }
        const stelle = umbruchStelle(zeichen), v = b.id || b.classList.length ? null : b.parentElement?.closest("[id], [class]");
        if (stelle) aus.add(\`\${v ? wer(v) + " " : ""}\${wer(b)} „\${stelle}“\`);
      }
    }
    return [...aus]; };
  window.__klickbar =aus => [...document.querySelectorAll("#inhalt [data-klick], #inhalt button, #inhalt summary, #inhalt input[type=checkbox]")].filter(e => da(e) && !e.disabled && !e.closest("a[href]") && !new RegExp(aus).test(e.dataset.klick || ""));
  window.__bild = async (a, b, schwelle) => {                      // zwei JPEG-Bilder (Base64) in 8-px-Feldern vergleichen: Anteil der abweichenden Felder und der Kasten darum
    const laden = async s => createImageBitmap(new Blob([Uint8Array.from(atob(s), c => c.charCodeAt(0))], {type: "image/jpeg"}));
    const [x, y] = [await laden(a), await laden(b)], w = Math.min(x.width, y.width), h = Math.min(x.height, y.height);
    const pix = i => { const c = new OffscreenCanvas(w, h).getContext("2d"); c.drawImage(i, 0, 0); return c.getImageData(0, 0, w, h).data; };
    const HELL_MITTEL = ${HELL_MITTEL}, FARBE_MITTEL = ${FARBE_MITTEL}, STRUKTUR_SPITZE = ${STRUKTUR_SPITZE}, STRUKTUR_MITTEL = ${STRUKTUR_MITTEL}, FELD = ${FELD}, FARBFELD = ${FARBFELD};
    const YCC = ${JSON.stringify(YCC)}, SCHWELLE = schwelle || ${JSON.stringify(SCHWELLE)};   // feldVergleich nimmt SCHWELLE als Vorgabe
    ${feldSummen}
    ${feldVergleich}
    return {...feldVergleich(pix(x), pix(y), w, h), masse: [x.width, x.height, y.width, y.height]};
  };
})()`;

// ---- Auswahl: welche Zustände und Kombinationen dieser Lauf prüft
const ZUSTAENDE = [...LEER, ...DEMO, ...ROT, ...anmeldedienst.ANMELDEDIENST, ...anmeldung.ANMELDUNG, ...anmeldung.MAIL, ...anmeldung.EINLADUNG];
// Seite eines Zustands: der Teil vor dem ersten Schrägstrich.
const seiteVon = z => z[1].split("/")[0];
// Jede Datei zustaende/<Seite>.mjs enthält nur Zustände ihrer Seite (je Runde gehört sie dem Team dieser Seite), ihr Name beginnt (nach leer/ bzw. rot/)
// mit dem Seitenschlüssel, und jeder ihrer Abschnitte steht oben in einer Phase. ZUSTAND_DATEIEN: alle eingebundenen Dateien (ein Test hält sie gleich).
const ZUSTAND_DATEIEN = {sync, einstellungen, horest, monat, anmeldedienst, anmeldung, start, urlaub, tag, woche, krank, jahr, sondertage, export: export_, steuer, monatsnachweis, sicherung, hilfe, suche};
const VORSILBE_AUSNAHMEN = {"leiste/passt": "Seitenleiste am Rechner, gemessen auf der Startseite; die Referenzbilder tragen den Namen",
  "leiste/abstand": "Abstände in der Seitenleiste am Rechner (Runde 2.8), gemessen auf der Startseite, wie leiste/passt"};
for (const [datei, abschnitte] of Object.entries(ZUSTAND_DATEIEN))
  for (const z of Object.values(abschnitte).filter(Array.isArray).flat()) {
    if (seiteVon(z) !== datei) throw new Error(`zustaende/${datei}.mjs: ${z[0]} gehört zur Seite ${z[1]}`);
    if (!(z[0] in VORSILBE_AUSNAHMEN) && !new RegExp(`^((leer|rot)/)?${datei}([/-]|$)`).test(z[0])) throw new Error(`zustaende/${datei}.mjs: ${z[0]} beginnt nicht mit ${datei}`);
    if (!ZUSTAENDE.includes(z)) throw new Error(`zustaende/${datei}.mjs: ${z[0]} steht in keiner Phase (LEER, DEMO, ROT in pruef_design.mjs)`);
  }
// ---- Muster-Wahl: --nur und --erneuern wählen mit demselben Muster
const bildTeil = z => z.replace(/\//g, "-").replace(/[^\w.\-äöüß]/g, "_");   // Zustand, wie er im Bildnamen steht
// Passt muster (RegExp) zu Kombination kombi und Zustand zustand? Geprüft wird „<Kombination> <Zustand>“ (Zustand mit /) und der Bildname datei
// (ab Werk „<Kombination>--<Zustand mit ->“, bei Kacheln und Wiki-Ausschnitten mit Zusatz). Beide Schreibweisen, weil --nur früher nur die erste
// und --erneuern nur die zweite kannte: „start/anordnen-knopf“ wählte aus, erneuerte aber nichts (15.12.2026).
const musterPasst = (muster, kombi, zustand, datei = `${kombi}--${bildTeil(zustand)}`) => muster.test(`${kombi} ${zustand}`) || muster.test(datei);
// ---- Ende Muster-Wahl
// filter: --nur und --seiten anwenden (ohne: alle Zustände, die zur Kombination gehören, für den Anteil an der gemessenen Dauer)
const gewaehlt = (k, z, filter = true) => !!k.sonder === !!z[3]?.sonder && (!k.nurFokus || z[3]?.fokus) && (!k.nurLeiste || z[3]?.leiste) && (!z[3]?.nurVorlesen || VORLESEN) && (!z[3]?.nur || z[3].nur === k.design) && (!z[3]?.kombi || z[3].kombi.test(k.name))
  && (!filter || ((!NUR || musterPasst(NUR, k.name, z[0])) && (!SEITEN_WAHL || SEITEN_WAHL.includes(seiteVon(z))) && vollOderStichprobe(k, seiteVon(z))));
// Seiten, deren Rundgang diese Kombination fährt (nur Klick-Kombinationen, nie mit --nur; mit --voll nur voll geprüfte Seiten oder in der Stichprobe).
const rundgangSeiten = k => k.klicks && !NUR ? SEITEN.filter(s => (!SEITEN_WAHL || SEITEN_WAHL.includes(s)) && vollOderStichprobe(k, s)) : [];
// Phasen einer Kombination: leer (ohne Daten), Demo, rot (laufender Monat über der HO-Grenze); demo: Daten zusätzlich zur Demo
const PHASEN = [{name: "leer", zustaende: LEER}, {name: "demo", zustaende: DEMO, demo: ""}, {name: "rot", zustaende: ROT, demo: ROT_DATEN},
  {name: "anmeldedienst", zustaende: anmeldedienst.ANMELDEDIENST, anmeldedienst: true},   // Seiten des Anmeldedienstes: eigener Dienst, eigene Farbwahl
  {name: "anmeldung", zustaende: anmeldung.ANMELDUNG, anmeldedienst: "einmal-code"},   // dazu eine Person mit Einmal-Code (pruef_design.py ANMELDEDIENST_MIT_CODE)
  {name: "mail", zustaende: anmeldung.MAIL, anmeldedienst: "mail"},   // mit E-Mail-Versand (N15, pruef_design.py ANMELDEDIENST_MIT_MAIL), versendet wird nichts
  {name: "einladung", zustaende: anmeldung.EINLADUNG, anmeldedienst: "einladung"}];   // „Neu anlegen nur mit Einladung“ (pruef_design.py ANMELDEDIENST_MIT_EINLADUNG)
// Die Phasen mit den gewählten Zuständen in Laufreihenfolge (mit --umgekehrt je Phase rückwärts).
const phasenVon = (k, e = {}) => PHASEN.map(p => ({...p, liste: zustaendeVon(e, (UMGEKEHRT ? [...p.zustaende].reverse() : p.zustaende).filter(z => gewaehlt(k, z)))}));
const AUSWAHL = KOMBIS.filter(k => (!SCHNELL || k.klicks) && (!KOMBI_WAHL || KOMBI_WAHL.some(e => e.name === k.name)) && (ZUSTAENDE.some(z => gewaehlt(k, z)) || rundgangSeiten(k).length));
// Einheiten dieses Laufs [Kombination, Einheit] in der Reihenfolge von KOMBIS (ohne --kombis: jede Kombination ganz). Zustände-Scheiben (z) fahren keinen Rundgang, Rundgang-Scheiben (r) keine Zustände.
const EINHEITEN = KOMBI_WAHL ? AUSWAHL.flatMap(k => KOMBI_WAHL.filter(e => e.name === k.name).map(e => [k, e])) : AUSWAHL.map(k => [k, {name: k.name}]);
const seitenVon = (k, e) => e.art === "z" ? [] : scheibe(rundgangSeiten(k), e);   // Rundgang-Seiten der Einheit e: Zustände-Scheiben fahren keinen
if (LISTE) {                                                  // für pruef_design.py: Zuordnung Bild -> Seite (immer alle Zustände) und die gewählten Kombinationen;
  // für die Tests: Laufreihenfolge der ersten gewählten Kombination (folge), alle Namen je Phase (phasen) und Zahl der geltenden Ausnahmen
  console.log(JSON.stringify({aussehen: {farbe: FARBE, akzent: AKZENT, hintergrund: HINTERGRUND}, zustaende: Object.fromEntries(ZUSTAENDE.map(z => [bildTeil(z[0]), seiteVon(z)])), ausnahmen: ERLAUBT.length,
    phasen: Object.fromEntries(PHASEN.map(p => [p.name, p.zustaende.map(z => z[0])])),
    folge: EINHEITEN.length ? phasenVon(...EINHEITEN[0]).flatMap(p => p.liste.map(z => z[0])) : [],
    kombis: EINHEITEN.map(([k, e]) => ({name: k.name, gewaehlt: e.art ? phasenVon(k, e).reduce((n, p) => n + p.liste.length, 0) : ZUSTAENDE.filter(z => gewaehlt(k, z)).length, alle: ZUSTAENDE.filter(z => gewaehlt(k, z, false)).length, bilder: !!k.bilder, rundgang: seitenVon(k, e).length}))}));
  process.exit(0);
}

// ---- Wiki-Ausschnitte: die Angaben aus werkzeuge/bauen/wiki_bilder.py (WIKI_AUSSCHNITT, eine Quelle für beide Werkzeuge), einmal beim Start gelesen
const WIKI = (() => {
  const r = spawnSync(PYTHON, [fileURLToPath(pfad("werkzeuge/bauen/wiki_bilder.py")), "--ausschnitte"], {encoding: "utf-8"});
  if (r.status !== 0) { konfigFehler(`Wiki-Ausschnitte nicht lesbar (werkzeuge/bauen/wiki_bilder.py --ausschnitte): ${r.error?.message || r.stderr}`); }
  return JSON.parse(r.stdout);
})();
const WIKI_KOMBIS = Object.values(WIKI.kombis), WIKI_JE_ZUSTAND = wikiJeZustand(WIKI.ausschnitte, WIKI.kombis);

// ---- Chrome fernsteuern (DevTools-Protokoll, ohne Zusatzpaket)
// Ab dem Chrome-Profil räumt nur noch finally am Ende auf (Wegwerf-Ordner im Temp-Ordner): Was scheitern kann, steht davor.
const MESS = readFileSync(pfad("doku/design_pruefung.js"), "utf-8");
mkdirSync(pfad("build/"), {recursive: true});
const DIENST_AUS = openSync(PROTOKOLL, TEILE === 1 ? "w" : "a");     // mehrere Teile: leert pruef_design.py vorher (wie ABWEICHUNG)
const PROFIL = mkdtempSync(join(tmpdir(), "pruef-design-"));
// Anschluss 0: Chrome wählt einen freien und nennt ihn in DevToolsActivePort im Profil. Mit einem Zufallsport liefen die Hilfen am 22.11.2026 in einem Chrome
// doppelt („Identifier 'ZAHL' has already been declared“), vermutlich weil ein zweiter Treiber denselben Anschluss traf; Anschluss 0 schließt das aus.
// Ohne Fenster meldet Chrome weder (hover:hover) noch (pointer:fine): Web misst wie mit Maus (Pfeile zum Anordnen erst bei Zeiger), Handy schaltet Touch per CDP um
const MAUS = "--blink-settings=primaryPointerType=4,primaryHoverType=2,availablePointerTypes=4,availableHoverTypes=2";
const chrome = spawn(BROWSER, chromeSchalter(PROFIL, ["--hide-scrollbars", MAUS]), {stdio: "ignore"});
let ws, nr = 0, ort = "", dienst = null;
const offen = new Map(), konsole = [];
// Schickt einen Befehl über das DevTools-Protokoll an Chrome; wirft nach 60 s ohne Antwort.
const cdp = (method, params = {}) => new Promise((ok, nein) => {
  const id = ++nr, zeit = setTimeout(() => { offen.delete(id); nein(new Error(`Chrome antwortet nicht (${method}).`)); }, 60000);
  offen.set(id, {ok: w => { clearTimeout(zeit); ok(w); }, nein: f => { clearTimeout(zeit); nein(f); }});
  ws.send(JSON.stringify({id, method, params}));
});
let fokusEmuliert = false;
// Schaltet die Fokus-Emulation von Chrome (:focus und :focus-visible auch ohne Fensterfokus) und merkt den Wert für barrierePruefen().
async function fokusEmulieren(an) { fokusEmuliert = an; await cdp("Emulation.setFocusEmulationEnabled", {enabled: an}); }
// Führt text in der Seite aus (async) und gibt den Wert zurück; ein Fehler in der Seite wird geworfen.
async function js(text) {
  const r = await cdp("Runtime.evaluate", {expression: `(async () => { ${text} })()`, awaitPromise: true, returnByValue: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description?.split("\n")[0] || r.exceptionDetails.text);
  return r.result.value;
}
// Verbindet mit dem ersten Tab des eigenen Chrome (Anschluss aus DevToolsActivePort, bis 60 Versuche × 200 ms).
async function verbinden() {
  for (let i = 0; i < 60; i++) {
    try {
      const cport = readFileSync(join(PROFIL, "DevToolsActivePort"), "utf-8").split("\n")[0];
      const tab = (await (await fetch(`http://127.0.0.1:${cport}/json`)).json()).find(t => t.type === "page");
      if (tab) { ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise((ok, nein) => { ws.onopen = ok; ws.onerror = nein; }); return; }
    } catch { /* Chrome startet noch */ }
    await warte(200);
  }
  throw new Error("Chrome antwortet nicht");
}

// ---- Dienst je Kombination: leerer Datenordner, feste Uhr
// Startet einen Prüf-Dienst mit neuem Wegwerf-Datenordner (Ausgabe ins Protokoll); antwortet er nicht, wird er beendet und sein Ordner gelöscht.
// anmeldedienst: statt der App der Anmeldedienst (seine /health meldet ohne Dienste der Personen 503, bereit ist er, wenn /anmelden antwortet);
// als Text: Schalter für pruef_design.py --anmeldedienst (z. B. „einmal-code“).
// Die App kommt aus dem Vorrat (vorratAnlegen), und gleich danach wird er aufgefüllt: Die neuen laden Python und die App, während die Zustände laufen.
async function dienstStarten(anmeldedienst = false) {
  let d;
  if (anmeldedienst) {
    const daten = mkdtempSync(join(tmpdir(), "pruef-daten-"));
    const schalter = typeof anmeldedienst === "string" ? [anmeldedienst] : [];
    d = {p: spawn(PYTHON, [SKRIPT, "--anmeldedienst", String(PORT), daten, PW, ...schalter], {stdio: ["ignore", DIENST_AUS, DIENST_AUS]}), daten};
  } else {
    d = vorrat.shift() || vorratAnlegen();
    while (vorrat.length < VORRAT_ZAHL) vorrat.push(vorratAnlegen());
    d.p.stdin.end("los\n");
  }
  if (await bereitAbwarten(ADRESSE + (anmeldedienst ? "/anmelden" : "/health"), START_FRIST_MS, START_TAKT_MS)) return d;
  await dienstBeenden(d); throw new Error(`${START_FEHLER} (Port ${PORT}).`);
}
// Meldung und Ausgang, wenn der Prüf-Dienst nicht startet (auch als Ursache in DienstWeg): pruef_design.py startet den Teil dann einmal mit neuem
// Anschluss (PORT_FEHLER wie dort); jeder andere Abbruch außer KONFIG_FEHLER endet mit 2 und läuft dort ebenfalls einmal nach. Den Grund schreibt der Teil in PRUEF_GRUND.
const START_FEHLER = "Der Prüf-Dienst startet nicht", PORT_FEHLER = 3;
const SKRIPT = new URL("pruef_design.py", HIER).pathname.replace(/^\/(\w:)/, "$1"), START_FRIST_MS = 30000, START_TAKT_MS = 20;
// Start abwarten höchstens 30 s: Ein abgewiesener Abruf dauert unter Windows rund 55 ms (gemessen 01.12.2026), die alte Schleife mit 500 Versuchen
// wartete so rund 37 s; ein Dienst braucht unter Last bis 3 s (VORRAT_ZAHL).
// ---- Start abwarten
// Fragt adresse alle taktMs ab, bis sie mit einem Status unter 400 antwortet (true) oder fristMs um sind (false). Jeder Abruf endet spätestens
// mit der Frist: Ein belegter Anschluss, der annimmt und nie antwortet, hielt sonst jeden Abruf bis zum Kopf-Zeitlimit von undici (300 s).
async function bereitAbwarten(adresse, fristMs, taktMs) {
  const ende = Date.now() + fristMs;
  while (Date.now() < ende) {
    try { if ((await fetch(adresse, {redirect: "manual", signal: AbortSignal.timeout(Math.max(1, ende - Date.now()))})).status < 400) return true; } catch { /* startet noch oder Frist um */ }
    await new Promise(r => setTimeout(r, taktMs));
  }
  return false;
}
// ---- Ende Start abwarten
// VORRAT_ZAHL bereit: In der Phase leer folgen Neustarts alle 1 bis 2 s, ein Dienst braucht unter Last bis 3 s bis zur Bereitschaft (gemessen 22.11.2026).
const VORRAT_ZAHL = 2, vorrat = [];
// Vorrat: ein Prüf-Dienst der App mit eigenem Wegwerf-Datenordner, der Python und die App schon geladen hat und den Anschluss erst belegt, wenn
// er eine Zeile auf stdin bekommt (pruef_design.py --dienst … --vorrat). Ein Neustart wartet so nicht auf den Start von Python (unter Last bis 2 s,
// in der Phase leer rund 30-mal je Kombination). Daten, Uhr und Demo sind dieselben wie bei einem frisch gestarteten Dienst.
function vorratAnlegen() {
  const daten = mkdtempSync(join(tmpdir(), "pruef-daten-"));
  const p = spawn(PYTHON, [SKRIPT, "--dienst", String(PORT), daten, "--vorrat"], {stdio: ["pipe", DIENST_AUS, DIENST_AUS]});
  p.stdin.on("error", () => {});                              // schon beendet (EPIPE): dann meldet der Start oben, dass er nicht antwortet
  return {p, daten};
}
// Beendet einen Prüf-Dienst, wartet auf sein Ende und löscht seinen Datenordner.
async function dienstBeenden(d) { if (!d) return; await beenden(d.p); ordnerLoeschen(d.daten); }

const ENDE_MS = 5000, LOESCHEN_VERSUCHE = 10, LOESCHEN_ABSTAND_MS = 100;   // Ende eines Prozesses abwarten; Löschversuche 100, 200, … ms auseinander (zusammen bis 5,5 s)
// Beendet einen Kindprozess und wartet, bis er weg ist (höchstens ENDE_MS): Erst dann gibt Windows seine Dateien und seinen Anschluss frei.
// baum: unter Windows den ganzen Prozessbaum (taskkill /T, vor p.kill, solange der Baum noch am Elternprozess hängt). Nur für Chrome: p.kill() trifft
// nur den Hauptprozess, seine Helfer hielten das Profil, das Löschen scheiterte mit EPERM (voller Lauf 30.11.2026); für die Dienste wäre es je Neustart zu teuer.
async function beenden(p, baum = false) {
  if (p.exitCode !== null || p.signalCode !== null) return;
  const weg = new Promise(r => p.once("exit", r));
  if (baum && process.platform === "win32") spawnSync("taskkill", ["/PID", String(p.pid), "/T", "/F"], {stdio: "ignore"});
  p.kill();
  await Promise.race([weg, warte(ENDE_MS)]);
}
// Löscht einen eigenen Wegwerf-Ordner im Temp-Ordner, mit Wiederholungen: Windows gibt Dateien eben beendeter Prozesse (Chrome-Helfer, Virenscanner)
// verzögert frei. Bleibt er trotzdem liegen, löscht ihn pruef_design.py beim Start eines Laufs nach einem Tag.
function ordnerLoeschen(ordner) {
  try { rmSync(ordner, {recursive: true, force: true, maxRetries: LOESCHEN_VERSUCHE, retryDelay: LOESCHEN_ABSTAND_MS}); }
  catch (e) { console.error(`Wegwerf-Ordner bleibt liegen (${e.code}): ${ordner}`); }
}

// ---- Ablauf
const befunde = [], hinweise = [];   // Befund: {kombi, zustand, art, text}
const erkennbarWerte = [];   // [„<Kombination> <Zustand> <Hintergrund> <Akzent>“, ΔE], als Liste in ergebnisListen; der letzte Eintrag je Schlüssel gilt (Absicherung, standZurueck kürzt schon)
let bezugAnders = 0;                                                          // Bilder, deren Bezug anders maskiert ist (nur gegen die Referenz verglichen)
const zweitesBild = [];                                                       // Bilder, die erst im zweiten Versuch gleich sind (Restflackern)
const unterSchwelle = [], textFehlt = [];                                     // Bilder unter der Schwelle, aber nicht pixelgleich; Bilder ohne Text-Referenz
const ohneBefund = {bilder: [], texte: [], fehlt: []};                       // --ohne-bildbefund: gegen die Referenz abweichend oder ohne sie
const abgelegt = new Set();                                                   // Bilder dieses Teils in RUNDE (für fehltImLauf)
// Bilder, die gegen doku/design/referenz abweichen oder keine haben, auch wenn ERLAUBT oder --ohne-bildbefund sie nicht als Befund zählt:
// Übergabe an pruef_design.py (geaendert-teil-<Teil>.txt in RUNDE, zusammengelegt zu GEAENDERT), damit nur diese Bilder angesehen werden müssen
const geaendert = [];
// Kasten der Abweichung je Bild aus dem endgültigen Vergleich, gegen Referenz und Bezug getrennt ([x0, y0, x1, y1, Breite alt, Höhe alt, Breite neu, Höhe neu]
// oder null), als kaesten-<Teil>.json in RUNDE mit dem Ordnernamen des Bezugs: werkzeuge/pruefen/bildpakete.py --gruppen fasst damit Bilder mit derselben Stelle zusammen.
// Liste [Bild, Kästen] wie geaendert, damit standZurueck verworfene Versuche mit zurücknimmt; der letzte Eintrag je Bild gilt.
const kaesten = [], kastenVon = v => v ? [...v.kasten, ...v.masse] : null;
const RECHNER = hostname();                                                   // Name dieses Rechners: im Text-Abdruck maskiert (Heimnetz-Angabe)
let gemessen = 0, bilder = 0;
// Zählung der Zustände: geplant, gemessen (erledigt), ohne Messung mit Grund (entfallen: passt nicht; gescheitert: Befund skript)
let geplant = 0, erledigt = 0, entfallen = 0, gescheitert = 0;
// Sichtbarer Text der Seite, wie er verglichen und abgelegt wird (textNormal); zu einem maskierten Bild (maske) mit dem Schrift-Abdruck, den
// aufnehmen() beim letzten maskierten Bild gelesen hat (schriftBeimBild, textMitSchrift).
let schriftBeimBild = [];
const textLesen = async (maske = false) => { const text = textNormal(await js(`return __text();`), RECHNER);
  return maske ? textMitSchrift(text, schriftBeimBild) : text; };
// Name des Bildes einer Kombination und eines Zustands. DAUERN: Sekunden je Kombination (für die Verteilung im nächsten Lauf).
const dateiName = (k, z) => `${k.name}--${bildTeil(z)}.jpg`, DAUERN = {};
// ---- Pufferfehler
// Windows meldet unter Last bisweilen WSAENOBUFS für eine Anfrage an den Prüf-Dienst (Chrome: net::ERR_NO_BUFFER_SPACE), gesehen 22.11.2026
// (Ursache nicht sicher; mit Testsuiten daneben gemessen: bis 6062 Verbindungen in TimeWait, keine Tcpip-Warnung). Das sagt nichts über die App:
// Der Zustand läuft dann noch einmal, die Wiederholungen stehen am Ende des Teils. Jede andere Meldung bleibt ein Befund.
const PUFFER_FEHLER = "net::ERR_NO_BUFFER_SPACE";
// Ob konsole (Einträge [Ort, Text]) für den Ort wo net::ERR_NO_BUFFER_SPACE enthält.
const pufferFehler = (konsole, wo) => konsole.some(([o, t]) => o === wo && t.includes(PUFFER_FEHLER));
// ---- Ende Pufferfehler
// ---- Raster-Zeitpunkt
// Chrome rastert Ebenen mit halben Pixeln (Karten mit backdrop-filter) erst vorläufig und nach 0,3–1,1 s endgültig (22.11.2026, nachgestellt mit CPU-Drossel 4
// oder 500 ms Warten): Welches Bild entsteht, hängt an der Zeit bis zur Aufnahme, nicht am Code. Ein Zustand, der nur im Bild gegen die Referenz rot ist,
// wird darum frisch neu hergestellt und zu einem anderen Zeitpunkt aufgenommen; er besteht nur, wenn ein Versuch ganz ohne Befund bleibt (Schwelle unverändert).
const REFERENZ_WEICHT = "weicht von der Referenz ab", BEZUG_WEICHT = "weicht vom Bezug ab";
// Wartezeit zwischen __vorBild und dem Bild (ms) je Versuch. Die Referenzen liegen teils auf dem frühen, teils auf dem späten Raster (gemessen 22.11.2026:
// sync/stempel-laeuft spät, jahr früh), darum nach dem ersten Versuch abwechselnd spät und früh. 1500 mit Abstand zu den gemessenen 1,1 s; auch damit
// blieb sync/stempel-laeuft in 1 von 9 Läufen früh, darum ein zweites Mal spät. CPU-Drossel 4 gab dasselbe späte Bild und kam darum nicht dazu.
const RASTER_WARTEN = [0, 1500, 0, 1500];
// Ob ein Befund eine Bild-Abweichung von der Referenz oder vom Bezug ist.
const nurBild = b => (b.art === "bild" && b.text.startsWith(REFERENZ_WEICHT)) || (b.art === "bild-runde" && b.text.startsWith(BEZUG_WEICHT));
// Ob ein Versuch allein wegen des Bildes gegen die Referenz rot ist: neue Befunde nur Bild-Abweichungen (gegen die Referenz, dazu höchstens gegen den Bezug),
// keine neue Konsolen-Meldung (neueKonsole: nur die, die ERLAUBT nicht deckt).
const nurBildKippt = (neueBefunde, neueKonsole) => !neueKonsole.length && neueBefunde.some(b => b.art === "bild") && neueBefunde.every(nurBild);
// ---- Ende Raster-Zeitpunkt
// Ob eine Ausnahme aus ERLAUBT den Befund deckt (für die Kombination k und den Zustand).
const erlaubt = (k, zustand, art, text) => ERLAUBT.some(([m, , nur]) => (!nur || nur.test(k.name)) && (m.test(`${art}: ${text}`) || m.test(`${zustand} ${art}: ${text}`)));
// Meldet einen Befund, außer eine Ausnahme aus ERLAUBT passt.
const melden = (k, zustand, art, text) => { if (!erlaubt(k, zustand, art, text)) befunde.push({kombi: k.name, zustand, art, text}); };

// ---- Stabil-Urteil
const STABIL_SPAET = "spät", STABIL_FEHLGRIFF = "fehlgriff", STABIL_FLACKERT = "flackert";
// Urteil über das dritte Bild, wenn Bild 2 von Bild 1 abweicht. Gleicht 3 dem zweiten, ist die Seite erst spät ruhig (backdrop-filter rastert erst nach
// 0,3–1,1 s endgültig, 02.12.2026): kein Befund. Gleicht 3 nur dem ersten, war 2 ein einmaliger Fehlgriff; weicht 3 von beiden ab, flackert der Zustand.
const stabilUrteil = (weichtVomErsten, weichtVomZweiten) => !weichtVomZweiten ? STABIL_SPAET : !weichtVomErsten ? STABIL_FEHLGRIFF : STABIL_FLACKERT;
// ---- Ende Stabil-Urteil
// Stabilitätsprobe: Ein zweites Bild NOCHMAL_MS nach dem ersten (neu, Base64, gleicher Ausschnitt) muss gleich sein, wie dieses Werkzeug Bilder sonst
// vergleicht (abweichung(): pixelgleich oder unter der Schwelle, dann nur gezählt wie bei der Referenz). Weicht es ab, entscheidet ein drittes Bild
// (stabilUrteil): erst spät ruhig gibt das dritte Bild zurück (es geht in den Vergleich mit der Referenz, Hinweis in zweitesBild); Fehlgriff: Hinweis in
// zweitesBild, Restflackern bleibt sichtbar; flackert: Befund mit dem dritten Bild in doku/design/abweichung. Rückgabe: das Bild, das weiter zählt.
async function stabilPruefen(k, zustand, name, neu, ausschnitt = null, maske = false) {
  await warte(NOCHMAL_MS);
  const zweites = await vergleichsBild(ausschnitt, name, maske);
  if (zweites === neu) return neu;
  if (!await abweichung(neu, zweites, name)) { unterSchwelle.push(name); return neu; }
  await warte(NOCHMAL_MS);
  const drittes = await vergleichsBild(ausschnitt, name, maske);
  const urteil = stabilUrteil(!!await abweichung(neu, drittes, name), !!await abweichung(zweites, drittes, name));
  if (urteil === STABIL_SPAET) { zweitesBild.push(name); return drittes; }
  if (urteil === STABIL_FEHLGRIFF) { zweitesBild.push(name); return neu; }
  abweichungAblegen(name, drittes);
  melden(k, zustand, "flackert", `Drei Bilder desselben Zustands weichen voneinander ab (${NOCHMAL_MS} ms Abstand)`);
  return neu;
}
const SPRUNG_MS = 350;                                       // Layoutsprung: so lange danach die Lage der Karten noch einmal vergleichen
const NOCHMAL_MS = 300;                                      // Abweichung im Bild: so lange bis zum zweiten Bild warten
const ERNEUERN_VERSUCHE = 4;                                 // --erneuern: so viele weitere Bilder, bis zwei nacheinander gleich sind
// Misst einen Zustand (designMessen, Layoutsprung) und vergleicht das Bild mit der Referenz und dem Bezug (--bezug); bei einer Abweichung, die ein Befund
// wäre, entscheidet ein zweites Bild (gleich: Hinweis, damit Restflackern sichtbar bleibt). Bild und Text kommen in die Ablage der Runde.
// Eine Referenz entsteht nur mit passendem --erneuern; fehlt sie sonst, ist das ein Befund (referenzFehlt). ausschnitt (Schalter ausschnitt): Bild nur
// dieses Rechtecks statt der ganzen Seite (aufnehmen()).
async function messen(k, zustand, bild = k.bilder, ausschnitt = null) {
  ort = `${k.name} ${zustand}`;
  if (!await js(`return await __ruhig();`)) melden(k, zustand, "laden", `Seite kommt nicht zur Ruhe (Anfragen laufen länger als 5 s; ${await js("return __ruhigGrund();")})`);
  await js(`document.querySelector("#toast:not(.oben)")?.classList.remove("an");   // Meldungen unten blenden aus (Bilder vergleichbar), die Meldung oben gehört zum Zustand
     document.querySelectorAll("#app-version:not([data-version-zeigen]), .app-version:not([data-version-zeigen]), .geraet-version").forEach(e => { e.textContent = "Prüfung"; });   // keine Version (eigene, Fußzeile, Geräteliste) ändert ein Bild, gestempelt oder nicht (Plan 8a); data-version-zeigen: Zustand zeigt die Prüfversion selbst
     document.documentElement.style.caretColor = "transparent"; ${k.schrift ? `__schrift(${k.schrift});` : ""}`);
  const zuvor = befunde.length;
  // Lage für „sprung“ erst nach den eigenen Schritten: Das neue Fokussieren rollt die Seite, __lage misst zum Fenster (Letzte Reste 30.11.2026).
  // Große Schrift kommt erst nach dem Klick-Skript dazu (__schrift oben). Am Gerät ist sie schon vorher groß: Elemente, die die Seite seitdem neu
  // aufgebaut hat, noch einmal vergrößern und ein fokussiertes Feld neu fokussieren, damit es mit der großen Schrift ins Bild rückt (sonst Befund je nach Zeitpunkt).
  const [m, lage] = await js(`${k.schrift ? `await __schriftRuhig(${k.schrift}); const a = document.activeElement;
     if (a && a !== document.body && !a.matches("#inhalt, #blatt-inh")) { a.blur(); a.focus(); }
     await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));` : ""} const lage = __lage(); return [designMessen(), lage];`); gemessen++;
  for (const art in m) for (const t of art === "ueberlauf" ? [`Seite ragt ${m[art]} px nach rechts`] : m[art]) melden(k, zustand, art, t);
  for (const t of await js(`return __quetsch();`)) melden(k, zustand, "gequetscht", `Text auf wenige Zeichen je Zeile gequetscht: ${t}`);
  for (const t of await js(`return __umbruch();`)) melden(k, zustand, "umbruch", `Zahl und Einheit über einen Zeilenumbruch getrennt: ${t}`);
  await barrierePruefen(k, zustand);
  const text = await textLesen();
  for (const stelle of new Set(dezimalpunkte(text))) melden(k, zustand, "text", `Dezimalpunkt statt Komma: „${stelle}“`);
  for (const stelle of new Set(doppelteSatzzeichen(text))) melden(k, zustand, "text", `Doppeltes Satzzeichen: „${stelle}“`);
  if (!bild) {                                               // Kombination ohne Referenzbilder: bei einem Befund trotzdem ein Bild der Stelle ablegen
    if (befunde.length > zuvor) writeFileSync(new URL(dateiName(k, zustand).replace(/[^\w.\-äöüß]/g, "_"), ABWEICHUNG), Buffer.from(await aufnehmen(BEFUND_QUALITAET, ausschnitt, dateiName(k, zustand)), "base64"));
    return;
  }
  await gestoppt("sprung", () => warte(SPRUNG_MS));          // eigener Schritt in ZEITEN: zeigt die feste Wartezeit (Restzeit statt voller Zeit brachte zu wenig, doku/messwerte.md Z3)
  if (await js(`return __lage();`) !== lage) melden(k, zustand, "sprung", "Layout springt nach dem Aufbau noch (Lage der Karten ändert sich)");
  try { for (kachel = 0, kacheln = 1; kachel < kacheln; kachel++) await kachelMessen(k, zustand, ausschnitt); }   // nur ganzeSeite setzt kacheln über 1
  finally { kachel = 0; }
}
// Bild der Kachel kachel (eine bei Seiten bis BILD_HOEHE_MAX und Ausschnitten) zum Zustand: mit Referenz und Bezug vergleichen (Teil von messen()).
// Maskiert (Text-Maske) nach der Referenz des Bildes (maskiertFuer); --erneuern legt immer maskiert ab, --erneuern-alles-maskiert stellt alte um.
async function kachelMessen(k, zustand, ausschnitt) {
  const maske = maskiertFuer(dateiName(k, zustand));        // --erneuern nimmt danach ohnehin maskierte Bilder (ruhigAufnehmen)
  // Text zum Bild direkt nach jeder Aufnahme: Unter Last ändert sich die Seite noch bis zum Bild (sonst Text aus einem früheren Moment).
  let neu = await vergleichsBild(ausschnitt, dateiName(k, zustand), maske), textBild = await textLesen(maske);
  const name = kachelName(dateiName(k, zustand), kachel, kacheln), ref = new URL(name, REFERENZ), teil = kacheln > 1 ? ` (Teil ${kachel + 1} von ${kacheln})` : "";   // Name erst nach dem Bild: dann steht kacheln fest
  bilder++;
  if (STABIL && neu !== (neu = await stabilPruefen(k, zustand, name, neu, ausschnitt, maske))) textBild = await textLesen(maske);   // erst spät ruhig: Text zum dritten Bild
  if (ERNEUERN && musterPasst(ERNEUERN, k.name, zustand, name)) {                    // Bild und Text immer zusammen
    // Erst ablegen, wenn die Seite ruhig ist: zwei Bilder nacheinander ohne Abweichung (23.11.2026 lag eine Referenz mit verschobener Seite
    // hinter einem Popup ab und machte das nächste Gate rot). Bleibt sie unruhig, ist das ein Befund und die alte Referenz bleibt.
    let ruhig;
    [ruhig, neu, textBild] = await ruhigAufnehmen(neu, textBild, ausschnitt, name, true);
    if (!ruhig) { abweichungAblegen(name, neu); melden(k, zustand, "referenz", `Seite kommt beim Erneuern nicht zur Ruhe (${ERNEUERN_VERSUCHE} Bilder), Referenz nicht abgelegt${teil}`); return; }
    hinweise.push(`Referenz ${existsSync(ref) ? "abgelegt" : "neu"}: ${name}`);
    referenzSchreiben(name, neu, textBild);
    rundeAblegen(name, neu, textBild);
    return;
  }
  const bezug = BEZUG && bezugPasst(name, maske) && new URL(name, BEZUG), alte = [ref, bezug].map(b => b && existsSync(b) ? readFileSync(b).toString("base64") : null);
  let [v, vRunde] = await abweichungen(alte, neu, name);
  // Unter Last nimmt Chrome selten ein Bild mitten im Umbau des Layouts auf (Seitenleiste 64 px schmal, Text abgeschnitten; 18.11.2026 mit 8 Teilen
  // gesehen, einzeln nie). Ein zweites Bild kurz danach entscheidet: Bleibt die Abweichung, ist sie ein Befund.
  const befund = () => (v && !OHNE_BILDBEFUND) || vRunde;
  if (befund()) { await warte(NOCHMAL_MS); neu = await vergleichsBild(ausschnitt, name, maske); textBild = await textLesen(maske); [v, vRunde] = await abweichungen(alte, neu, name); if (!befund()) zweitesBild.push(name); }
  if (UMSTELLEN && alte[0] && !maske && !v && existsSync(textRef(name)) && textAus(textRef(name)) === textBild) { await umstellen(k, zustand, name, neu, textBild, ausschnitt, teil); return; }
  rundeAblegen(name, neu, textBild);
  if (!alte[0] || v) geaendert.push(name);
  if (v || vRunde) kaesten.push([name, {referenz: kastenVon(v), bezug: kastenVon(vRunde)}]);
  if (!alte[0]) await referenzFehlt(k, zustand, name, neu, textBild, ausschnitt, maske);
  else if (v && OHNE_BILDBEFUND) ohneBefund.bilder.push(name);
  else if (v) {
    abweichungAblegen(name, neu);
    melden(k, zustand, "bild", `${REFERENZ_WEICHT}: ${flaeche(v)}${teil}`);
  } else if (alte[0] !== neu) unterSchwelle.push(name);
  if (alte[0]) textVergleichen(k, zustand, name, textBild, alte[0] === neu);
  if (bezug) rundeVergleichen(k, zustand, name, neu, textBild, alte[1], vRunde);
}
// Ob der Bezug zum Bild name so maskiert ist wie dieses Bild (maske; sein Text mit oder ohne SCHRIFT_KOPF). Ohne Text dort: ja (rundeVergleichen meldet
// das Fehlen). Sonst wäre nach dem Umstellen jedes Bild ein Befund bild-runde; gezählt in bezugAnders.
function bezugPasst(name, maske) {
  const text = new URL(textName(name), BEZUG);
  if (!existsSync(text) || textAus(text).includes(SCHRIFT_KOPF) === maske) return true;
  bezugAnders++;
  return false;
}
// --erneuern-alles-maskiert: Die alte Referenz zu name gleicht im unmaskierten Bild (neu) und im Text (text); erst dann gilt das maskierte Bild als
// neue Referenz, aus zwei gleichen Bildern wie --erneuern (ruhigAufnehmen), mit Schrift-Abdruck. Bleibt die Seite unruhig: Befund, alte Referenz bleibt.
async function umstellen(k, zustand, name, neu, text, ausschnitt, teil) {
  const maskiert = await vergleichsBild(ausschnitt, name, true);
  const [ruhig, bild, textBild] = await ruhigAufnehmen(maskiert, await textLesen(true), ausschnitt, name, true);
  rundeAblegen(name, ruhig ? bild : neu, ruhig ? textBild : text);
  if (!ruhig) { abweichungAblegen(name, bild); melden(k, zustand, "referenz", `Seite kommt beim Umstellen auf die Text-Maske nicht zur Ruhe (${ERNEUERN_VERSUCHE} Bilder), Referenz nicht umgestellt${teil}`); return; }
  referenzSchreiben(name, bild, textBild);
  hinweise.push(`Referenz maskiert: ${name}`);
}
// Barrierefreiheit (barriereBefunde, Befundart „barriere“): Aufbau der Seite, ändert nichts an ihr.
async function barrierePruefen(k, zustand) {
  for (const t of barriereBefunde(await js(`return __barriere();`))) melden(k, zustand, "barriere", t);
}
// Sichtbarer Fokus (Befundart „barriere“), nur in den Kombinationen mit Bildern (Hell, Dunkel, 375 und 1280 px) und erst nach allen Bildern des Zustands:
// Er fokussiert jedes Bedienelement einmal (danach sah der Reiter anders aus, Lauf 29.11.) und braucht die Fokus-Emulation (ohne Fensterfokus gilt
// :focus-visible nie); danach wie vorher.
async function fokusPruefen(k, zustand) {
  const vorher = fokusEmuliert;
  await fokusEmulieren(true);
  try { for (const t of barriereBefunde({...BARRIERE_OHNE_FUND, ohneFokus: await js(`return __ohneFokus();`)})) melden(k, zustand, "barriere", t); }
  finally { await fokusEmulieren(vorher); }
}
// --erneuern: weitere Bilder (je NOCHMAL_MS später, bis ERNEUERN_VERSUCHE), bis zwei nacheinander ohne Abweichung sind (abweichung()).
// name: Bildname (für aufnehmen), maske: wie vergleichsBild. -> [ruhig, letztes Bild, sein Text]; der Text wird wie in messen() direkt nach jedem Bild gelesen.
async function ruhigAufnehmen(bild, text, ausschnitt = null, name = "", maske = false) {
  for (let i = 0; i < ERNEUERN_VERSUCHE; i++) {
    await warte(NOCHMAL_MS);
    const nochmal = await vergleichsBild(ausschnitt, name, maske), textNochmal = await textLesen(maske);
    if (!await abweichung(bild, nochmal, name)) return [true, nochmal, textNochmal];
    [bild, text] = [nochmal, textNochmal];
  }
  return [false, bild, text];
}
// Wo und wie stark ein Bild abweicht (Ergebnis von abweichung()), für die Meldung.
const flaeche = v => `${(v.anteil * 100).toFixed(1)} % der Fläche, Stelle x ${v.kasten[0]}–${v.kasten[2]}, y ${v.kasten[1]}–${v.kasten[3]} (Höhe ${v.masse[1]} → ${v.masse[3]} px)`;
// Vergleicht neu mit jedem Bild in alte (Base64, null = keins; name: Bildname): je die Abweichung oder null (abweichung()).
async function abweichungen(alte, neu, name) {
  const v = [];
  for (const alt of alte) v.push(alt && await abweichung(alt, neu, name));
  return v;
}
// Legt Bild- und Text-Referenz zum Bild name ab (Base64 bild, text) und löscht die Referenzen, die mit der jetzigen Zahl der Kacheln nicht mehr
// gelten (kachelReste: altes Einzelbild oder überzählige Kacheln).
function referenzSchreiben(name, bild, text) {
  writeFileSync(new URL(name, REFERENZ), Buffer.from(bild, "base64"));
  writeFileSync(textRef(name), text);
  const stamm = name.replace(/--teil\d+\.jpg$/, ".jpg");
  for (const rest of kachelReste(stamm, kacheln, readdirSync(REFERENZ))) rmSync(new URL(rest, REFERENZ), {force: true});
}
// Legt das Bild eines Befunds zum Ansehen in doku/design/abweichung ab.
const abweichungAblegen = (name, bild) => writeFileSync(new URL(name, ABWEICHUNG), Buffer.from(bild, "base64"));
// Legt Bild und Text dieses Laufs in die Ablage der Runde (RUNDE): Bezug für einen späteren Lauf mit --bezug.
function rundeAblegen(name, bild, text) {
  writeFileSync(new URL(name, RUNDE), Buffer.from(bild, "base64"));
  abgelegt.add(name);
  writeFileSync(new URL(textName(name), RUNDE), text);
}
// Bild ohne Referenz: Befund „Referenz fehlt“ mit dem Bild zum Ansehen (angelegt wird sie nur mit --erneuern); mit --ohne-bildbefund nur gezählt.
// Bei einer Gate-Breite (gateBild) legt der Lauf Bild- und Text-Referenz (text) an und nennt sie unter den Hinweisen, aber wie --erneuern erst aus
// zwei gleichen Bildern (ruhigAufnehmen, ausschnitt wie in messen()): Ein flackerndes Bild würde sonst still Referenz, und das Gate wäre im selben Lauf grün.
async function referenzFehlt(k, zustand, name, neu, text, ausschnitt = null, maske = false) {
  if (OHNE_BILDBEFUND) { ohneBefund.fehlt.push(name); return; }
  if (gateBild(name)) {
    const [ruhig, bild, textBild] = await ruhigAufnehmen(neu, text, ausschnitt, name, maske);
    if (!ruhig) { abweichungAblegen(name, bild); melden(k, zustand, "referenz", `Seite kommt nicht zur Ruhe (${ERNEUERN_VERSUCHE} Bilder), Gate-Referenz nicht angelegt`); return; }
    referenzSchreiben(name, bild, textBild); hinweise.push(`Referenz neu (Gate-Breite): ${name}`); return;
  }
  abweichungAblegen(name, neu);
  melden(k, zustand, "bild", "Referenz fehlt (nach dem Ansehen anlegen mit --erneuern <Muster>)");
}
const IM_BEZUG_FEHLT = "fehlt im Bezug";
// Vergleich mit der Ablage eines früheren Laufs (--bezug): eine Abweichung im Bild (vRunde aus abweichungen(), alt: Bild dort oder null) oder im Text
// ist ein Befund bild-runde bzw. text-runde, ebenso ein Bild oder Text, das dort fehlt (neuer Zustand, neue Kombination).
function rundeVergleichen(k, zustand, name, neu, text, alt, vRunde) {
  if (!alt || vRunde) { abweichungAblegen(name, neu); melden(k, zustand, "bild-runde", alt ? `${BEZUG_WEICHT}: ${flaeche(vRunde)}` : IM_BEZUG_FEHLT); }
  if (!alt) return;                                          // ohne Bild dort fehlt auch der Text: ein Befund genügt
  const ref = new URL(textName(name), BEZUG);
  if (existsSync(ref)) textGegen(k, zustand, textAus(ref), text, "text-runde", "vom Bezug");
  else melden(k, zustand, "text-runde", IM_BEZUG_FEHLT);
}
// ---- Bezug-Vergleich (reine Funktion, eigener Block für die Tests)
// Bilder im Bezug (Dateinamen bezug) zu den Kombinationen kombis (Namen), die dieser Lauf nicht abgelegt hat (abgelegt: Set der Dateinamen).
const fehltImLauf = (bezug, abgelegt, kombis) => bezug.filter(n => n.endsWith(".jpg") && kombis.some(k => n.startsWith(`${k}--`)) && !abgelegt.has(n));
// ---- Ende Bezug-Vergleich
// Wo das Bild zu einem Befund zum Ansehen liegt (Pfad für die Ausgabe, sonst leer): zuerst doku/design/abweichung; bei *-runde danach die Ablage
// dieses Laufs und der Bezug (die Referenz ist dort nicht der Maßstab), sonst die Referenz.
function bildZuBefund(kombi, zustand, art) {
  const datei = dateiName({name: kombi}, zustand), erste = kachelName(datei, 0, 2);   // bei Kacheln das Bild der ersten
  const orte = [[ABWEICHUNG, "doku/design/abweichung/"],
    ...(art.endsWith("-runde") ? [[RUNDE, `build/design-runde/${RUNDE_NAME}/`], [BEZUG, `${wert("--bezug")}/`]] : [[REFERENZ, "doku/design/referenz/"]])];
  for (const [o, pfad] of orte) for (const d of [datei, erste]) if (o && existsSync(new URL(d, o))) return pfad + d;
  return "";
}
// Name der Text-Datei zum Bild name; Text-Referenz daneben (doku/design/referenz/<name>.txt).
const textName = name => name.replace(/\.jpg$/, ".txt"), textRef = name => new URL(textName(name), REFERENZ);
// Abgelegter Text; Git kann die Zeilenenden beim Auschecken ändern.
const textAus = ort => readFileSync(ort, "utf-8").replace(/\r\n/g, "\n");
// Vergleicht den Text mit der Text-Referenz zum Bild name: anders ist ein Befund (erste abweichende Stelle). Fehlt sie, wird sie nie still angelegt:
// nur mit --texte-anlegen und nur bei pixelgleichem Bild (bildGleich), sonst steht der Name am Ende unter „Text-Referenz fehlt“ (Rückgabe 1).
// Mit --ohne-bildbefund ist beides kein Befund und wird nur gezählt.
function textVergleichen(k, zustand, name, text, bildGleich) {
  const ref = textRef(name);
  if (!existsSync(ref)) {
    if (TEXTE_ANLEGEN && bildGleich) { writeFileSync(ref, text); hinweise.push(`Text-Referenz neu: ${name}`); }
    else if (OHNE_BILDBEFUND) ohneBefund.fehlt.push(name);
    else textFehlt.push(name);
    return;
  }
  if (OHNE_BILDBEFUND) { if (textAus(ref) !== textWieReferenz(textAus(ref), text)) ohneBefund.texte.push(name); return; }
  textGegen(k, zustand, textAus(ref), text, "text", "von der Referenz");
}
// Anders als der abgelegte Text alt ist ein Befund der Art art mit der ersten abweichenden Stelle (wovon: „von der Referenz“, „vom Bezug“). Der
// Schrift-Abdruck (Text-Maske) zählt getrennt als Befund „schrift“ bzw. „schrift-runde“: Sonst verdeckte ein geänderter Satz eine falsche Farbe.
function textGegen(k, zustand, alt, text, art, wovon) {
  const [altText, altSchrift] = schriftTeilen(alt), [neuText, neuSchrift] = schriftTeilen(textWieReferenz(alt, text));
  ersteMelden(k, zustand, altText, neuText, art, wovon);
  ersteMelden(k, zustand, altSchrift, neuSchrift, art.replace("text", "schrift"), wovon);
}
// Befund der Art art mit der ersten Stelle, an der sich alt und neu unterscheiden (nichts, wenn gleich).
function ersteMelden(k, zustand, alt, neu, art, wovon) {
  if (alt === neu) return;
  const [a, b] = ersteAbweichung(alt, neu);
  melden(k, zustand, art, `weicht ${wovon} ab: „${a}“ → „${b}“`);
}
const BILD_QUALITAET = 55, BEFUND_QUALITAET = 70;            // JPEG: Referenz und Vergleich; Bild eines Befunds ohne Referenz (nur zum Ansehen)
// Ganzseitenbild als JPEG (Base64), aufgenommen im fertigen Zustand (__vorBild, danach __nachBild); mit ausschnitt ({element, rand, markieren, leiste,
// breite}: Wiki-Ausschnitt oder Schalter ausschnitt) nur das Rechteck darum (__ausschnitt). name: Bildname für die Warnung von bisGleich.
// sicht: nur der sichtbare Teil (erster Bildschirm). Ganzseitenbilder entstehen ohne captureBeyondViewport (ganzeSeite), nur Ausschnitte nutzen es.
// maske: Schrift durchsichtig (TEXT_MASKE_CSS), nur für Vergleichsbilder (vergleichsBild).
async function aufnehmen(qualitaet = BILD_QUALITAET, ausschnitt = null, name = "", sicht = false, maske = false) { return gestoppt("aufnahme", async () => {
  const bilder = [];                                   // alle Aufnahmen dieses Bildes, für unruheBelegen
  try {   // schon um __vorBild: es hängt weitMq ab, das Zurücksetzen unten hängt es auch nach einem Fehler wieder an
    await js(`await __vorBild(${!!ausschnitt?.leiste}, ${!ausschnitt && !sicht}, ${maske});`);
    if (rasterWarten) await warte(rasterWarten);
    // Zwei Frames nach __ausschnitt (Leisten, Nachbarn, Fokus, Marken geändert), vorsorglich: vermutete Ursache unruhiger Wiki-Ränder unter Last (25.11.2026, wie Befund 19.11.)
    const clip = ausschnitt ? await js(`const c = __ausschnitt(${JSON.stringify(ausschnitt)}); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); return c;`) : undefined;
    const aufnahme = async bereich => (await cdp("Page.captureScreenshot", {format: "jpeg", quality: qualitaet, captureBeyondViewport: !!clip, ...(bereich && {clip: bereich})})).data;
    const bild = async () => { if (maske) schriftBeimBild = await js(`return __schriftEintraege();`); const b = await aufnahme(clip); bilder.push(b); return b; };
    if (sicht) return await bild();
    return clip ? await bisGleich(bild, RASTER_VERSUCHE, name) : await ganzeSeite(bild, name);   // Ganzseitenbild nur einmal: weitere Bilder verschoben hohe Seiten (monat/aufgeklappt, 1280 px)
  } finally {
    if (bilder.length >= RASTER_VERSUCHE && !bilder.slice(0, -1).includes(bilder.at(-1))) await unruheBelegen(name, bilder).catch(e => console.warn(`Beleg für ${name} fehlgeschlagen: ${e.message}`));   // nur ein Beleg: nie die Aufnahme oder das Aufräumen kippen
    await js(`try { __ausschnittEnde(); } finally { __nachBild(); }`);
  }
}); }
// Beleg für einen Ausschnitt, der nach RASTER_VERSUCHE Aufnahmen nicht ruhig wurde (Debugging 29.11. oberflaeche2, Wiki-Bild quote-ampeln, nur zeitweise):
// alle Aufnahmen als unruhig-<name>-<n>.jpg in doku/design/abweichung zum Vergleichen und die laufenden Animationen der Seite (Ziel, Name) als Warnung.
// Ändert kein Bild und keinen Befund; noch vor __ausschnittEnde, damit die Seite im Zustand der Aufnahme ist.
async function unruheBelegen(name, bilder) {
  const datei = String(name || "ohne-name").replace(/[^\w.\-äöüß]/g, "_").replace(/\.jpg$/, "");
  bilder.forEach((b, i) => writeFileSync(new URL(`unruhig-${datei}-${i + 1}.jpg`, ABWEICHUNG), Buffer.from(b, "base64")));
  const laufend = await js(`return document.getAnimations().filter(a => a.playState === "running").map(a => (a.effect?.target ? (a.effect.target.id || a.effect.target.getAttribute("class") || a.effect.target.tagName) : "?") + " " + (a.animationName || a.transitionProperty || a.constructor.name));`);
  console.warn(`Bild ${name} unruhig: ${bilder.length} Aufnahmen in doku/design/abweichung/unruhig-${datei}-*.jpg, laufende Animationen: ${laufend.length ? laufend.join(", ") : "keine"}`);
}
// Maße des Fensters der laufenden Kombination (Emulation.setDeviceMetricsOverride in kombi()).
let fenster = null;
// Kachel des nächsten Ganzseitenbilds (Index, setzt messen) und Zahl der Kacheln der zuletzt aufgenommenen Seite (setzt ganzeSeite).
let kachel = 0, kacheln = 1;
// Lagen (Bildlauf in px) der Kacheln einer Seite seite px hoch bei Kacheln max px hoch und dem Fenster fensterHoehe px: [0] bis max, darüber
// Schritte von max − fensterHoehe, die letzte endet am Seitenende. Die Überlappung von einer Fensterhöhe zeigt in der Nachbarkachel frei, was feste
// Leisten (Kopf oben, Leiste unten) in einer Kachel verdecken: Nichts bleibt ungeprüft.
function kachelLagen(seite, max, fensterHoehe) {
  const lagen = [0];
  while (lagen.at(-1) + max < seite) lagen.push(Math.min(lagen.at(-1) + max - fensterHoehe, seite - max));
  return lagen;
}
// Name des Bildes der Kachel teil (ab 0) von kacheln zum Bildnamen name (<Kombination>--<Zustand>.jpg): eine Kachel behält name, sonst <…>--teil<N>.jpg.
function kachelName(name, teil, kacheln) {
  return kacheln > 1 ? name.replace(/\.jpg$/, `--teil${teil + 1}.jpg`) : name;
}
// Referenzen (Namen aus vorhanden, Bild und Text) zum Bildnamen name, die nach dem Ablegen in kacheln Kacheln nicht mehr gelten: bei mehreren das
// Einzelbild und Kacheln über kacheln, bei einer alle Kacheln. Wiki-Ausschnitte und andere Zustände nie.
function kachelReste(name, kacheln, vorhanden) {
  const stamm = name.replace(/\.jpg$/, "");
  return vorhanden.filter(n => { const t = n.startsWith(stamm) && n.slice(stamm.length).match(/^(?:--teil(\d+))?\.(?:jpg|txt)$/);
    return t && (kacheln > 1 ? !t[1] || +t[1] > kacheln : !!t[1]); });
}
// Ganzseitenbild (W4 für die Gate-Breiten, W0 08.12.2026 für alle): Fenster auf Seitenhöhe, ohne captureBeyondViewport, ein Bild, danach wieder
// fenster, auch nach einem Fehler. Mit captureBeyondViewport wich das erste Bild einer Seite flächig bis 2,83 von den folgenden ab, so nie (Messung
// 30.11.2026). Das Layout bleibt bei Gerätehöhe (__vorBild: hoeheFestschreiben, resizeFern). Höher als BILD_HOEHE_MAX (Auftrag 09.12.2026): Fenster
// BILD_HOEHE_MAX hoch, Bildlauf zur Kachel kachel (kachelLagen, scroll-Ereignisse fern), danach wieder oben; setzt kacheln.
// nehmen: -> JPEG (Base64); name: Bildname für die Fehlermeldung. Fehler, wenn der Bildlauf die Kachel nicht erreicht (sonst bliebe ein Teil ungeprüft).
async function ganzeSeite(nehmen, name = "") {
  const seite = Math.max(await js("return Math.ceil(document.documentElement.scrollHeight);"), fenster.height), hoehe = Math.min(BILD_HOEHE_MAX, seite);
  const lagen = kachelLagen(seite, BILD_HOEHE_MAX, fenster.height), lage = lagen[Math.min(kachel, lagen.length - 1)];
  kacheln = lagen.length;
  try {
    await cdp("Emulation.setDeviceMetricsOverride", {...fenster, height: hoehe, screenHeight: hoehe});
    await js("await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));");
    if (lage && await js(`addEventListener("scroll", __scrollFern, true); scrollTo(0, ${lage}); return Math.round(scrollY);`) !== lage) throw new Error(`Bild ${name}: Kachel bei ${lage} px nicht erreichbar`);
    return await nehmen();
  } finally {
    if (lage) await js(`scrollTo(0, 0); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); removeEventListener("scroll", __scrollFern, true);`);
    await cdp("Emulation.setDeviceMetricsOverride", fenster);
  }
}
// Bild für den Vergleich mit Referenz und Bezug (aufnehmen mit BILD_QUALITAET), maskiert nach maske (maskiertFuer).
const vergleichsBild = (ausschnitt, name, maske) => aufnehmen(BILD_QUALITAET, ausschnitt, name, false, maske);
// Ob das Bild name maskiert verglichen wird (maskiertNach über seine Referenzen); bei der ersten Kachel steht die Zahl der Kacheln noch nicht fest,
// dann gilt die Referenz des Einzelbilds oder der ersten Kachel, die es gibt.
function maskiertFuer(datei) {
  const name = [kachelName(datei, kachel, 2), ...(kachel ? [] : [datei])].find(n => existsSync(new URL(n, REFERENZ))) ?? datei;
  return maskiertNach(existsSync(textRef(name)) ? textAus(textRef(name)) : null, existsSync(new URL(name, REFERENZ)));
}
const RASTER_VERSUCHE = 8;
// Nimmt Bilder (nehmen: -> Base64), bis zwei nacheinander byte-gleich sind, höchstens versuche; -> das letzte (dann Warnung mit name). Nur für Ausschnitte (Wiki, Schalter ausschnitt). Warum (Beleg
// 28.11.2026, Auftrag W1): Wiki-Ausschnitt sicherung/app-pruefen-ok (375 px, dunkel) kam in zwei Varianten (untere Feldzeile 6 Stufen dunkler, Seite und
// DOM gleich); mit drei Aufnahmen davor war das Bild in 4 von 4 Läufen gleich. Belegt ist nur: Das erste Bild weicht von den folgenden ab.
// Ein Bild, das wiederkommt, gilt auch mit anderen dazwischen (Befund 89, 30.11.2026): Unter Last lieferte Chrome abwechselnd zwei feste Fassungen
// (a, b, a, b; Blöcke in Verläufen oder Textkanten bis 30 von 255, ohne Animation), auch vier verschiedene hintereinander; zwei nacheinander kamen dann
// nie, auch nicht mit Pause dazwischen. Acht Versuche kosten nur bei Unruhe Zeit.
async function bisGleich(nehmen, versuche = RASTER_VERSUCHE, name = "") {
  let bild = await nehmen();
  const gesehen = new Set([bild]);
  for (let i = 1; i < versuche; i++) {
    const nochmal = await nehmen();
    if (gesehen.has(nochmal)) return nochmal;
    gesehen.add(nochmal);
    bild = nochmal;
  }
  if (versuche > 1) console.warn(`Bild ${name} nach ${versuche} Aufnahmen nicht ruhig: letzte Aufnahme genommen`);   // anhaltende Unruhe sichtbar statt still
  return bild;
}
// Wiki-Ausschnitt a (Eintrag aus WIKI_AUSSCHNITT) zum Wiki-Bild name: eigenes Referenzbild (wikiName), höchstens WIKI.breite px breit (verkleinert),
// stärker komprimiert (WIKI_QUALITAET), ohne Text-Abdruck. Ohne abweichendes Feld (abweichung()) gilt er als unverändert, und --erneuern lässt die
// Referenz byte-gleich (dann bleibt auch das Bild im Wiki, wiki_bilder.py kopiert nur abweichende Dateien). Höher als WIKI.hoehe oder niedriger als WIKI.hoehe_min (fast leer) ist ein Befund.
async function wikiAusschnitt(k, zustand, name, a) {
  const datei = wikiName(dateiName(k, zustand), name), ref = new URL(datei, REFERENZ), wahl = {...a, breite: WIKI.breite};
  let neu = await aufnehmen(WIKI_QUALITAET, wahl, datei);
  bilder++;
  const [, hoehe] = await js("return __wikiMasse;");
  if (hoehe > WIKI.hoehe) melden(k, zustand, "wiki", `Wiki-Ausschnitt ${datei} ist ${hoehe} px hoch (höchstens ${WIKI.hoehe}): kleineren Bereich wählen`);
  if (hoehe < WIKI.hoehe_min) melden(k, zustand, "wiki", `Wiki-Ausschnitt ${datei} ist nur ${hoehe} px hoch (mindestens ${WIKI.hoehe_min}): fast leer, Selektor im Zustand prüfen`);
  const ohneRand = await js("return __wikiOhneRand;");
  if (ohneRand.length) melden(k, zustand, "wiki", `Wiki-Ausschnitt ${datei} ohne Rand: Inhalt berührt die Bildkante (${ohneRand.join(", ")})`);
  writeFileSync(new URL(datei, RUNDE), Buffer.from(neu, "base64"));
  abgelegt.add(datei);
  const alt = existsSync(ref) ? readFileSync(ref).toString("base64") : null;
  if (ERNEUERN && musterPasst(ERNEUERN, k.name, zustand, datei)) {
    if (alt && !await abweichung(alt, neu)) { hinweise.push(`Wiki-Ausschnitt ohne sichtbare Änderung, Referenz bleibt: ${datei}`); return; }
    hinweise.push(`Referenz ${alt ? "abgelegt" : "neu"}: ${datei}`);
    writeFileSync(ref, Buffer.from(neu, "base64"));
    return;
  }
  if (!alt) { await referenzFehlt(k, zustand, datei, neu); return; }
  let v = await abweichung(alt, neu);
  if (v && !OHNE_BILDBEFUND) { await warte(NOCHMAL_MS); neu = await aufnehmen(WIKI_QUALITAET, wahl, datei); v = await abweichung(alt, neu); }
  if (v && OHNE_BILDBEFUND) ohneBefund.bilder.push(datei);
  else if (v) { abweichungAblegen(datei, neu); melden(k, zustand, "bild", `${REFERENZ_WEICHT} (Wiki-Ausschnitt ${datei}): ${flaeche(v)}`); }
}
// Vergleicht zwei Bilder (Base64, name: Bildname für die Schwelle, schwelleFuer): null, wenn gleich oder ohne abweichendes Feld bei gleichen
// Maßen (bildAnders), sonst Anteil, Kasten und Maße der Abweichung.
async function abweichung(alt, neu, name = "") {
  if (alt === neu) return null;
  const v = await gestoppt("vergleich", () => js(`return await __bild(${JSON.stringify(alt)}, ${JSON.stringify(neu)}, ${JSON.stringify(schwelleFuer(name))});`));
  return bildAnders(v) ? v : null;
}

// ---- Fester Ausgangspunkt. Jede Phase (PHASEN) beginnt mit frischem Dienst; frisch() stellt ihren Ausgangspunkt vor jedem Zustand wieder her,
// damit ein Teillauf dieselben Bilder liefert wie der Gesamtlauf.
const DEMO_NEU = `if (await __api("POST", "/demo") !== 200) throw new Error("Demo lässt sich nicht einschalten");`;   // Demo neu befüllen (fester Samen)
const SPEICHER_LESEN = "return JSON.stringify(Object.entries(localStorage));";
// Skript für die Seite: Browser-Speicher leeren und auf s (JSON-Liste aus Schlüssel und Wert) setzen.
const speicherSetzen = s => `localStorage.clear(); sessionStorage.clear(); for (const [s, w] of ${s}) localStorage.setItem(s, w);`;
const STEMPEL_KURZWEG = ["/api/stempel:start", "/api/stempel:verwerfen"];   // danach reicht STEMPEL_AUS; Gehen (stop) bucht Zeit und braucht den vollen Reset
// Der Prüf-Dienst ist weg (Neustart gescheitert): bricht den Teil ab (Rückgabe 2, mit der Ursache), statt jeden weiteren Zustand ins Leere laufen zu lassen.
class DienstWeg extends Error {}
let dienstFehler = "";                                       // Ursache des letzten gescheiterten Neustarts, für die Meldung von DienstWeg
// Chrome verlässt die Seite der App, bevor ihr Dienst endet: Ihr Takt (seiteAktuellHalten) fragte sonst den beendeten Dienst (ERR_CONNECTION_REFUSED).
const seiteVerlassen = () => cdp("Page.navigate", {url: "about:blank"});
// Beendet den Dienst und startet einen neuen mit leerem Datenordner am selben Anschluss; merkt die Ursache, wenn er nicht startet.
// Vorher verlässt Chrome die Seite der App: Sie lädt ihr Symbol (icon.svg) erst nach dem Laden und bekam es unter Last vom schon beendeten Dienst
// nicht (Konsole: ERR_CONNECTION_REFUSED). Danach wieder eine Adresse der App: Cookie, Speicher und __api gehören zu ihr (about:blank: SecurityError).
// anmeldedienst: der Anmeldedienst statt der App (Seite /anmelden).
async function dienstNeu(anmeldedienst = false) { return gestoppt("dienst", async () => {
  await seiteVerlassen();
  await dienstBeenden(dienst); dienst = null;
  try { dienst = await dienstStarten(anmeldedienst); } catch (e) { dienstFehler = e.message; throw e; }
  const neu = `?neu=${Date.now()}`;
  await oeffnen(`${ADRESSE}/${anmeldedienst ? "anmelden" : ""}${neu}`, `location.search === ${JSON.stringify(neu)}`);
}); }

// Beginnt eine Phase: neuer Dienst, in der Demo mit eingerichtetem Sync und Demo-Daten; Browser-Speicher wie nach dem Start der Kombination (grund).
// Phase „anmeldedienst“: Anmeldedienst, Farbwahl des Browsers wie die Kombination (er folgt dem System, nicht ho_farbe), body[data-design] für die Tippflächen.
async function phaseBeginnen(k, p, grund) {
  await medienEmulieren(k, p.anmeldedienst ? k.farbe : null);
  await fokusEmulieren(!!p.anmeldedienst);   // Fenster hat Fokus: sonst gilt :focus nie und der Fokusrahmen wäre nicht zu prüfen (die Bilder der App bleiben wie sie sind)
  if (p.anmeldedienst) { await dienstNeu(p.anmeldedienst); await js(`document.body.dataset.design = "${k.design}";`); return; }
  await dienstNeu();
  await js(`document.cookie = "ho_demo=; max-age=0; path=/"; ${p.demo === undefined ? "" : `${EINGERICHTET} document.cookie = "ho_demo=1; path=/"; ${DEMO_NEU} ${p.demo}`} ${speicherSetzen(grund)}`);   // Sync einrichten geht nur außerhalb der Demo
  await laden(k);
  p.speicher = await js(SPEICHER_LESEN);
  p.veraendert = false;
}

// Medien für Chrome: Farbschema des Systems (farbe, sonst das der Kombination bei „Automatisch“; null: nicht vorgeben), Bewegung (reduziert, außer in der Kombination
// bewegung-normal), Druckansicht (Kombinationen druck, druck-auto), Hochkontrast (forced-colors und prefers-contrast:more, Kombination hochkontrast) und
// „Mehr Kontrast“ allein (Kombination mehr-kontrast).
const medienEmulieren = (k, farbe) => {
  const system = farbe || k.system;
  return cdp("Emulation.setEmulatedMedia", {...(k.druck ? {media: "print"} : {}), features: [{name: "prefers-reduced-motion", value: k.bewegung === "normal" ? "no-preference" : "reduce"},
    ...(system ? [{name: "prefers-color-scheme", value: system === "hell" ? "light" : "dark"}] : []),
    ...(k.hochkontrast ? [{name: "forced-colors", value: "active"}, {name: "prefers-contrast", value: "more"}] : []),
    ...(k.mehrKontrast ? [{name: "prefers-contrast", value: "more"}] : [])]});
};

// Was seit dem letzten Herstellen im Dienst geändert wurde: Adressen aus __schreibt; ["?"], wenn unbekannt (Vorbedingung, Seite neu geladen).
const geschrieben = async p => p.veraendert ? ["?"] : await js("return [...(window.__schreibt || [])];").catch(() => ["?"]);

// Vor jedem Zustand: Daten im Dienst auf den Ausgangspunkt der Phase, Vorbedingung des Zustands (Schalter vorher), Browser-Speicher der Phase, Seite neu laden, oben.
// Zurückgesetzt wird, wenn seit dem letzten Herstellen geschrieben wurde (die Seite merkt jede angenommene Änderung) oder der vorige Zustand eine Vorbedingung
// hatte (p.veraendert): Mit gesetztem Passwort gleicht der Dienst nach einiger Zeit selbst ab, der Stand hinge sonst von der Laufzeit der Zustände davor ab.
// Phase „anmeldedienst“: ohne Sitzung beginnen (Cookies weg), dann die Vorbedingung (z. B. Anmelden), dann die Seite unter pfad laden.
async function frisch(k, p, seite, vorbedingung, schalter = {}) {
  if (p.anmeldedienst) {
    await cdp("Storage.clearDataForOrigin", {origin: ADRESSE, storageTypes: "cookies"});
    if (schalter.angemeldet) await anmeldenVonAussen(PW);
    await ladenAnmeldedienst(k, schalter.pfad);
    if (schalter.fehler) await cdp("Page.setDocumentContent", {frameId: (await cdp("Page.getFrameTree")).frameTree.frame.id, html: (await anmeldenVonAussen(PW_FALSCH)).html});
    if (schalter.festlegen) await seiteErsetzen(k, await festlegenVonAussen(schalter.festlegen, schalter.status, schalter.pfad));
    if (schalter.aussen) await seiteErsetzen(k, await anfrageVonAussen(schalter.aussen));
    return;
  }
  if (!dienst) throw new DienstWeg(`Der Prüf-Dienst läuft nicht mehr (${dienstFehler}), Teil abgebrochen`);
  const g = await geschrieben(p);
  if (g.length && g.every(a => STEMPEL_KURZWEG.includes(a))) await js(STEMPEL_AUS);   // nur Kommen oder Verwerfen: schneller als alles zurückzusetzen
  else if (g.length) await (p.demo === undefined ? dienstNeu() : gestoppt("demo", () => js(`${DEMO_NEU} ${p.demo}`)));
  if (vorbedingung) await js(vorbedingung);
  p.veraendert = !!vorbedingung;
  await js(speicherSetzen(p.speicher));
  await laden(k, seite);
}

// Ein Zustand (zustand); meldet Chrome darin net::ERR_NO_BUFFER_SPACE, läuft er bis PUFFER_VERSUCHE-mal. Ist er nur im Bild gegen die Referenz rot (nurBildKippt,
// nie bei --erneuern), läuft er mit den weiteren RASTER_WARTEN neu; besteht keiner, gilt das Ergebnis des ersten Versuchs. Verworfene Versuche hinterlassen nichts.
async function zustandMitWiederholung(k, p, z) {
  const stand = standMerken(), wo = `${k.name} ${z[0]}`;
  let puffer = 1, raster = 0, erster = null;
  for (;;) {
    rasterWarten = RASTER_WARTEN[raster];
    try { await zustand(k, p, z); } finally { rasterWarten = 0; }
    if (puffer < PUFFER_VERSUCHE && pufferFehler(konsole, wo)) { puffer++; wiederholt.push(wo); versuchVerwerfen(stand, k, z); continue; }
    const neueBefunde = befunde.slice(stand.laengen[0]), neueKonsole = konsole.slice(stand.laengen[ergebnisListen().indexOf(konsole)]).filter(([, t]) => !erlaubt(k, z[0], "konsole", t));
    if (raster && !neueBefunde.length && !neueKonsole.length) { rasterNeu.push(`${wo} (bestanden)`); return; }
    if (!raster && (ERNEUERN || !nurBildKippt(neueBefunde, neueKonsole))) return;
    erster ||= versuchFesthalten(stand);
    if (++raster === RASTER_WARTEN.length) { versuchEinsetzen(stand, erster); rasterNeu.push(`${wo} (nicht bestanden)`); return; }
    versuchVerwerfen(stand, k, z);
  }
}
const PUFFER_VERSUCHE = 3, wiederholt = [], rasterNeu = [];  // Versuche je Zustand; Orte der Wiederholungen und Nachaufnahmen für die Zählung am Ende
let rasterWarten = 0;                                        // ms zwischen __vorBild und dem Bild (aufnehmen), je Versuch aus RASTER_WARTEN
// Verwirft einen Versuch: Listen und Zähler zurück (standZurueck), sein Bild in doku/design/abweichung weg.
function versuchVerwerfen(stand, k, z) {
  standZurueck(stand);
  rmSync(new URL(dateiName(k, z[0]), ABWEICHUNG), {force: true});
}
// Was ein Versuch seit stand eingetragen hat (Listen und Zähler), zum späteren Einsetzen (versuchEinsetzen).
const versuchFesthalten = stand => ({listen: ergebnisListen().map((l, i) => l.slice(stand.laengen[i])), zaehler: [erledigt, entfallen, gescheitert, gemessen, bilder]});
// Setzt die Ergebnisse auf stand und trägt den festgehaltenen Versuch wieder ein.
function versuchEinsetzen(stand, {listen, zaehler}) {
  standZurueck(stand);
  ergebnisListen().forEach((l, i) => l.push(...listen[i]));
  [erledigt, entfallen, gescheitert, gemessen, bilder] = zaehler;
}
// Listen und Zähler der Ergebnisse: standMerken hält ihren Stand vor einem Versuch fest, standZurueck verwirft alles, was der Versuch danach eingetragen hat.
const ergebnisListen = () => [befunde, hinweise, konsole, zweitesBild, unterSchwelle, textFehlt, geaendert, kaesten, ohneBefund.bilder, ohneBefund.texte, ohneBefund.fehlt, erkennbarWerte];
const standMerken = () => ({laengen: ergebnisListen().map(l => l.length), zaehler: [erledigt, entfallen, gescheitert, gemessen, bilder]});
// Setzt Listen und Zähler auf den Stand von standMerken zurück.
function standZurueck({laengen, zaehler}) {
  ergebnisListen().forEach((l, i) => { l.length = laengen[i]; });
  [erledigt, entfallen, gescheitert, gemessen, bilder] = zaehler;
}

// Ein Zustand: frisch herstellen (frisch()), Klick-Skript ausführen, messen; ein Fehler im Skript wird ein Befund (skript), der Lauf geht weiter.
// Funde eines Sonder-Skripts ({funde: [[Ort, Art, Text], …]}) meldet es einzeln, der Ort (Farbe, Zustand) kommt zum Namen des Zustands.
// Ist der Prüf-Dienst weg (DienstWeg), bricht der Teil ab.
async function zustand(k, p, [name, seite, skript, schalter = {}]) {
  ort = `${k.name} ${name}`;
  try {
    await frisch(k, p, seite, schalter.vorher, schalter);
    // Tastatur-Fokus nur, wo der Zustand ihn misst (:focus-visible greift sonst nie); alle anderen Bilder bleiben wie sie sind
    if (!p.anmeldedienst) await fokusEmulieren(!!VORLESEN || !!schalter.fokus || k.bewegung === "normal" || !!k.hochkontrast);   // Vorlesen: Fokus gehört zur Ansage; Hochkontrast: SONDER_LAUF misst den Fokus in der Leiste
    const ergebnis = await gestoppt("skript", () => js(`window.__kombi = ${JSON.stringify({glasAus: k.glasAus, bewegung: k.bewegung, druck: k.druck, hochkontrast: k.hochkontrast, mehrKontrast: k.mehrKontrast})};\n${skript}\n${schalter.druecke ? "await __ruhig(); " : ""}return "";`));
    if (ergebnis === "entfaellt") { entfallen++; return; }
    for (const [wo, art, text] of ergebnis?.funde || []) melden(k, `${name} ${wo}`, art, text);
    if (VORLESEN) { await vorlesenAblegen(k, name); erledigt++; return; }
    const bild = k.bilder || (schalter.bild instanceof RegExp ? schalter.bild.test(k.name) : !!schalter.bild), mit = () => messen(k, name, bild, schalter.ausschnitt);   // bild: Schalter erzwingt ein Bild in jeder Kombination
    if (schalter.glas) await gestoppt("messen", () => glasMessen(k, name));   // vor messen: dort rollt ein Bild auf 0, die Meldung unten blendet aus
    if (schalter.druecke) await mitDruck(schalter, mit); else await gestoppt("messen", mit);
    if (schalter.erkennbar) await gestoppt("messen", () => erkennbarMessen(k, name));   // nach messen: blendet den Inhalt aus
    if (k.bilder && WIKI_KOMBIS.includes(k.name)) for (const [wiki, a] of WIKI_JE_ZUSTAND[name]?.[k.name] || []) await wikiAusschnitt(k, name, wiki, a);
    if (k.bilder && !p.anmeldedienst) await gestoppt("messen", () => fokusPruefen(k, name));
    erledigt++;
  } catch (e) {
    if (e instanceof DienstWeg) throw e;
    gescheitert++;
    melden(k, name, "skript", "Zustand ließ sich nicht herstellen: " + e.message);
  }
}

// ---- Glas-Messung (braucht nur js, cdp, warte und melden: Prüfhilfen führen den Block mit eigenen Fassungen davon aus)
const GLAS_RASTER_MS = 1500;                                 // Glas (backdrop-filter) rastert erst nach 0,3–1,1 s endgültig (siehe RASTER_WARTEN)
// Kontrast auf festen, durchscheinenden Flächen (Schalter glas, Befundart „glas-kontrast“, Fund G1 14.12.2026): designMessen rechnet nur die Hintergründe
// der Vorfahren, Inhalt, der hinter die Tableiste rollt, kommt dort nie vor. Gemessen wird im Rollstand des Zustands und oben, in der Mitte und unten:
// Texte der Flächen unsichtbar (designGlasVerbergen), ein PNG des Fensters, jede Textfarbe gegen den Median des gezeichneten Hintergrunds
// (designGlasAuswerten). Die scroll-Ereignisse erreichen die App mit Absicht: Die Kopfleiste wird erst gerollt zu Glas (body.gescrollt).
// Danach Rollstand und Texte wie vorher.
// shortcut: ein offenes Blatt oder Erklär-Fenster über der Tableiste deckt sie, gemessen würde sie trotzdem; Zustände mit glas lassen beides zu.
async function glasMessen(k, zustand) {
  const lagen = await js(`const ende = Math.max(0, document.documentElement.scrollHeight - innerHeight);
    return [...new Set([scrollY, 0, ende / 2, ende].map(y => Math.round(y)))];`);
  try {
    for (const y of lagen) {
      const ziele = await js(`scrollTo(0, ${y}); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
        const z = designGlasZiele(); designGlasVerbergen(true); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); return z;`);
      if (!ziele.length) { await js(`designGlasVerbergen(false);`); continue; }
      await warte(GLAS_RASTER_MS);
      const png = (await cdp("Page.captureScreenshot", {format: "png"})).data;
      await js(`designGlasVerbergen(false);`);
      for (const t of await js(`return await designGlasAuswerten(${JSON.stringify(png)}, ${JSON.stringify(ziele)});`)) melden(k, zustand, "glas-kontrast", `${t}, Bildlauf ${y} px`);
    }
  } finally {
    await js(`designGlasVerbergen(false); scrollTo(0, ${lagen[0]}); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));`);
  }
}
// ---- Ende Glas-Messung

const ERKENNBAR_QUALITAET = 95;                              // JPEG fast ohne Verlust: der Mittelwert eines Streifens soll nicht an der Kompression hängen
// Messwert „Hintergrund im ersten Bildschirm erkennbar“ (Auftrag 05.12.2026): Inhalt unsichtbar (Lage bleibt, die Seite behält ihre Höhe), oben
// gerollt; mit Standard-Hintergrund und Standard-Akzent (seit 10.12.2026) ein Bild nur des ersten Bildschirms, größter Farbabstand (farbAbstand) zweier der 9 Messflecken (ERKENNBAR_PUNKTE).
// Jeder Wert landet in erkennbarWerte; Werte unter ERKENNBAR_GRENZE (nur ERKENNBAR_BEWERTET) meldet das Ende des Laufs als Befund „erkennbar“.
async function erkennbarMessen(k, name) {
  // Konstruiertes Stylesheet: die CSP der App sperrt <style> und style-Attribute (Lauf 05.12.2026: Inhalt blieb sonst im Bild)
  await js(`scrollTo(0, 0); const s = new CSSStyleSheet(); s.replaceSync("body * {visibility: hidden !important}"); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s];`);
  const [h, f] = [HINTERGRUND, AKZENT];   // ab Werk die Vorgaben der App, sonst PRUEF_HINTERGRUND und PRUEF_AKZENT
  const bild = await aufnehmen(ERKENNBAR_QUALITAET, null, `${k.name}--${name} ${h} ${f}`, true);
  const wert = await js(`const farbAbstand = ${farbAbstand};
    const b = await createImageBitmap(new Blob([Uint8Array.from(atob(${JSON.stringify(bild)}), c => c.charCodeAt(0))], {type: "image/jpeg"}));
    const c = new OffscreenCanvas(b.width, b.height).getContext("2d"); c.drawImage(b, 0, 0);
    const fw = Math.max(1, Math.round(b.width * ${ERKENNBAR_FLECK})), fh = Math.max(1, Math.round(b.height * ${ERKENNBAR_FLECK}));
    const mittel = (x, y) => { const d = c.getImageData(Math.min(Math.max(0, Math.round(x - fw / 2)), b.width - fw), Math.min(Math.max(0, Math.round(y - fh / 2)), b.height - fh), fw, fh).data, s = [0, 0, 0];
      for (let i = 0; i < d.length; i += 4) for (let j = 0; j < 3; j++) s[j] += d[i + j]; return s.map(v => v / (d.length / 4)); };
    const punkte = ${JSON.stringify(ERKENNBAR_PUNKTE)}, farben = punkte.flatMap(py => punkte.map(px => mittel(px * b.width, py * b.height)));
    return Math.max(...farben.flatMap((a, i) => farben.slice(i + 1).map(z => farbAbstand(a, z))));`);
  erkennbarWerte.push([`${k.name} ${name} ${h} ${f}`, Math.round(wert * 10) / 10]);
}
// Stand der Seite für die Ansage (läuft in der Seite): Fokus, Elemente in Tab-Folge (tabIndex ≥ 0, sichtbar, nicht gesperrt), Live-Regionen mit Text
// und Elemente mit aria-current (fehlt im Barrierebaum von Chrome). In der Tab-Folge keine Feldwerte (Ablage im Git; Token, Repo): Felder heißen nach ihrem <label>, value nur als Beschriftung von Knöpfen.
// Der Barrierebaum (Ansage) enthält Feldwerte weiter, so wie ein Screenreader sie vorliest; dort nie ein Geheimnis eintragen.
const VORLESEN_SEITE = `const da = e => e.checkVisibility({visibilityProperty: true}) && !e.closest("[inert], [aria-hidden=true]");   // auch zu: Inhalt eines geschlossenen <details>
  const kurz = e => { if (!e || e === document.body) return "body"; const n = (e.getAttribute("aria-label") || e.labels?.[0]?.textContent || e.textContent || (["button", "submit", "reset"].includes(e.type) ? e.value : "") || e.title || "").replace(/\\s+/g, " ").trim().slice(0, 60);
    return (e.getAttribute("role") || e.tagName.toLowerCase()) + (e.id ? "#" + e.id : "") + " „" + n + "“"; };
  const tab = [...document.querySelectorAll("a[href], button, input, select, textarea, summary, [tabindex]")].filter(e => e.tabIndex >= 0 && !e.disabled && da(e))
    .sort((a, b) => (a.tabIndex || 1e9) - (b.tabIndex || 1e9)).map(kurz);
  const live = [...document.querySelectorAll("[aria-live], [role=status], [role=alert], [role=log], output")].map(e => ({rolle: e.getAttribute("role") || e.tagName.toLowerCase(),
    live: e.getAttribute("aria-live") || "", wo: kurz(e).split(" „")[0], text: e.textContent.replace(/\\s+/g, " ").trim().slice(0, 120)}));
  const aktuell = [...document.querySelectorAll("[aria-current]")].filter(da).map(e => kurz(e) + " = " + e.getAttribute("aria-current"));
  return {fokus: kurz(document.activeElement), tab, live, aktuell};`;
// Legt den Barrierebaum (Accessibility.getFullAXTree) und VORLESEN_SEITE des Zustands als JSON in VORLESEN ab (pruef_vorlesen.mjs macht daraus die Ansage).
async function vorlesenAblegen(k, name) {
  await js("await __ruhig();");                                // Antworten abwarten (sonst stünde ein Knopf noch auf „busy“ und der Fehler fehlte)
  await cdp("Accessibility.enable");
  const {nodes} = await cdp("Accessibility.getFullAXTree");
  mkdirSync(VORLESEN, {recursive: true});
  writeFileSync(join(VORLESEN, `${k.name}--${bildTeil(name)}.json`), JSON.stringify({kombi: k.name, zustand: name, knoten: nodes, seite: await js(VORLESEN_SEITE)}));
}

// Hält die Maustaste auf der Mitte des Elements gedrückt (:active), während aktion läuft, und lässt danach abseits davon los (kein Klick, die Seite bleibt).
async function mitDruck(schalter, aktion) {
  const [x, y] = await js(`const e = document.querySelector(${JSON.stringify(schalter.druecke)}); if (!e) throw new Error("Element zum Drücken fehlt"); const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2];`);
  const maus = (type, px, py) => cdp("Input.dispatchMouseEvent", {type, x: px, y: py, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1});
  await cdp("Input.dispatchMouseEvent", {type: "mouseMoved", x, y});
  await maus("mousePressed", x, y);
  try { await aktion(); } finally { await maus("mouseMoved", 1, 1); await maus("mouseReleased", 1, 1); }
}

const LADEN_VERSUCHE = 1000, LADEN_TAKT_MS = 10;             // neues Dokument abwarten: höchstens 10 s
const INHALT_VERSUCHE = 1000, INHALT_TAKT_MS = 10;           // Inhalt der Seite abwarten: höchstens 10 s
// Öffnet url und wartet, bis das neue Dokument fertig ist (neu: Ausdruck in der Seite, der es vom alten unterscheidet). Wirft, wenn die Adresse
// nicht lädt oder das Dokument nicht fertig wird (sonst würde die alte Seite gemessen).
async function oeffnen(url, neu) {
  const r = await cdp("Page.navigate", {url});
  if (r.errorText) throw new Error(`Seite lädt nicht (${r.errorText}): ${url}`);
  for (let i = 0; i < LADEN_VERSUCHE; i++) {
    await warte(LADEN_TAKT_MS);
    try { if (await js(`return (${neu}) && document.readyState === "complete";`)) return; } catch { /* Seite wechselt gerade */ }
  }
  throw new Error("Seite lädt nicht: " + url);
}

// Lädt die Seite neu (feste Uhr, Hilfen und Messung setzt Chrome vor jedem Laden ein), wartet auf das neue Dokument, den Inhalt, Ruhe und einen Frame.
// Der Frame, weil __ruhig nur Anfragen und Zeitgeber abwartet: Stile über :has() (Titel der Unterseite, .kopfleiste:has(#zurueck.da) h1) gelten beim
// Messen aus dem Skript erst nach dem nächsten Frame; kam er unter Last erst nach dem Messen, war der Kopf 4 px zu hoch und die Seite „sprang“ (T6, 24.12.2026).
async function laden(k, seite = "start") { return gestoppt("laden", async () => {
  const suche = `?k=${k.name}${Date.now()}`;
  await oeffnen(`${ADRESSE}/${suche}#/${seite}`, `location.search === ${JSON.stringify(suche)}`);
  await js(`const da = () => document.querySelector("#inhalt .card, #inhalt .leer") || (document.querySelector("#inhalt > *, #reiter-inhalt > *") && !document.querySelector("#inhalt .lade"));
    for (let i = 0; i < ${INHALT_VERSUCHE} && !da(); i++) await new Promise(r => setTimeout(r, ${INHALT_TAKT_MS})); await __ruhig(); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); scrollTo(0, 0);`);
}); }

const PW_FALSCH = "falsches-passwort-1";
// Meldet die erste Person des Anmeldedienstes (anmeldedienst.ERSTE_PERSON) mit dem Passwort an, wie das Formular (Origin der eigenen Seite), ohne die Seite im Browser: Der Anmeldedienst
// lässt Skripte der Seite keine Anfragen schicken (CSP). Bei Erfolg übernimmt Chrome die Cookies der Sitzung. Rückgabe: Antwort-Seite (html) und Status.
async function anmeldenVonAussen(passwort) {
  const kopf = {"Content-Type": "application/x-www-form-urlencoded", Origin: ADRESSE};
  if (!(await (await fetch(`${ADRESSE}/anmelden`)).text()).includes('name="benutzer"')) throw new Error("Anmeldeseite ohne Feld für den Namen");
  const r = await fetch(`${ADRESSE}/anmelden`, {method: "POST", redirect: "manual", headers: kopf, body: new URLSearchParams({benutzer: anmeldedienst.ERSTE_PERSON, passwort})});
  for (const c of r.headers.getSetCookie()) { const [name, wert] = c.split(";")[0].split("="); await cdp("Network.setCookie", {name, value: wert, url: ADRESSE, httpOnly: /;\s*HttpOnly/i.test(c)}); }
  if (passwort === PW && r.status !== 303) throw new Error(`Anmeldung geht nicht (${r.status})`);
  return {html: await r.text(), status: r.status};
}
// Schickt für die Person mit Einmal-Code (anmeldung.CODE_PERSON) die Felder an POST pfad (/anmelden, /neu) wie das Formular und gibt die Antwort-Seite zurück;
// status ist die erwartete Antwort (Code richtig: „Passwort festlegen“ 200, falsch: Anmeldeseite 401). Von außen aus demselben Grund wie anmeldenVonAussen.
async function festlegenVonAussen(felder, status = 200, pfad = "/anmelden") {
  const r = await fetch(`${ADRESSE}${pfad}`, {method: "POST", redirect: "manual", headers: {"Content-Type": "application/x-www-form-urlencoded", Origin: ADRESSE},
    body: new URLSearchParams({benutzer: anmeldung.CODE_PERSON, ...felder})});
  if (r.status !== status) throw new Error(`${pfad} antwortet ${r.status} statt ${status}`);
  return await r.text();
}
// Anfrage an den Anmeldedienst von außen (Mail-Seiten, N15): felder als Formular per POST (Origin der eigenen Seite), ohne felder GET; wirft, wenn der Status
// nicht status ist. Rückgabe: die Antwort-Seite.
async function anfrageVonAussen({pfad, felder, status = 200}) {
  const r = await fetch(`${ADRESSE}${pfad}`, felder ? {method: "POST", redirect: "manual", headers: {"Content-Type": "application/x-www-form-urlencoded", Origin: ADRESSE},
    body: new URLSearchParams(felder)} : {redirect: "manual"});
  if (r.status !== status) throw new Error(`${pfad} antwortet ${r.status} statt ${status}`);
  return await r.text();
}
// Ersetzt das Dokument der Seite durch html (Antwort einer Anfrage von außen); body[data-design] wie in ladenAnmeldedienst, sonst misst
// designMessen() am Handy die 44 px nicht (das neue Dokument hat das Merkmal nicht mehr).
async function seiteErsetzen(k, html) {
  await cdp("Page.setDocumentContent", {frameId: (await cdp("Page.getFrameTree")).frameTree.frame.id, html});
  // Das neue Dokument lädt sein Stylesheet erst jetzt; ohne Warten maß die Prüfung ab und zu die Seite ohne Stil (Kontrast 1.00) und flackerte
  await js(`await Promise.all([...document.querySelectorAll("link[rel=stylesheet]")].map(l => l.sheet ? 0 : new Promise(r => { l.addEventListener("load", r, {once: true}); l.addEventListener("error", r, {once: true}); })));
    document.body.dataset.design = "${k.design}"; scrollTo(0, 0);`);
}
// Öffnet eine Seite des Anmeldedienstes (pfad) und wartet auf ihren Hauptteil; body[data-design] wie in der App (Handy: Tippflächen messen).
async function ladenAnmeldedienst(k, pfad) {
  const suche = `?k=${k.name}${Date.now()}`;
  await oeffnen(`${ADRESSE}${pfad}${suche}`, `location.search === ${JSON.stringify(suche)} && location.pathname === "${pfad}" && !!document.querySelector("main")`);
  await js(`document.body.dataset.design = "${k.design}"; await __ruhig(); scrollTo(0, 0);`);
}

const KLICK_MS = 60, NEU_GELADEN_MS = 400;                   // nach einem Klick kurz warten; hat er die Seite neu geladen, länger
// Rundgang: jeden Knopf, Aufklapper und Schalter jeder Seite einmal drücken, danach messen (ohne Bild). Jede Seite beginnt frisch mit den Daten
// der Phase p (rot); nach einem Klick, der etwas geändert oder die Seite neu geladen hat, wird vor dem nächsten wieder frisch hergestellt.
async function rundgang(k, p, seiten) {
  for (const seite of seiten) {
    let n = 0;
    ort = `${k.name} ${seite}/klick`;
    try { await frisch(k, p, seite); n = await js(`return __klickbar(${JSON.stringify(KLICK_AUS)}).length;`); }
    catch (e) { if (e instanceof DienstWeg) throw e; melden(k, `${seite}/klick`, "skript", "Seite ließ sich nicht herstellen: " + e.message); }
    for (let i = 0; i < n; i++) {
      let wo = `${seite}/klick-${i}`;
      ort = `${k.name} ${wo}`;                                // eine Konsolenmeldung des Klicks gehört zu ihm, nicht zum vorigen Zustand
      try {
        if ((await geschrieben(p)).length) await frisch(k, p, seite);
        const t = await js(`blattZu(); ${BRUECKEN_ZU} document.querySelectorAll(":popover-open").forEach(p => p.hidePopover()); if (location.hash !== "#/${seite}") { location.hash = "#/${seite}"; } else await zeigen(); await __ruhig();
          const e = __klickbar(${JSON.stringify(KLICK_AUS)})[${i}]; if (!e) return ""; const t = (e.dataset.klick || e.id || e.tagName) + " „" + (e.getAttribute("aria-label") || e.textContent).trim().slice(0, 24) + "“"; e.click(); return t;`);
        if (!t) break;
        wo = `${seite}/klick ${t}`;
        await warte(KLICK_MS);
        await messen(k, wo, false);
      } catch (e) {
        if (e instanceof DienstWeg) throw e;
        if (!/context|navigat|Cannot find/i.test(e.message)) { melden(k, wo, "skript", e.message); continue; }
        await warte(NEU_GELADEN_MS); p.veraendert = true;   // der Klick hat die Seite neu geladen
        try { await frisch(k, p, seite); }
        catch (f) { if (f instanceof DienstWeg) throw f; melden(k, wo, "skript", "Seite ließ sich nicht neu herstellen: " + f.message); break; }   // nächste Seite
      }
    }
  }
}

// ---- Dauer je Zustand
// Weniger Zustände in einer Kombination geben keine Messung: Start von Dienst und Chrome überwiegt dann (Gewicht der Verteilung in pruef_design.py).
const DAUER_MIN_ZUSTAENDE = 10;
// Eintrag für DAUERN: Sekunden je Zustand ohne den Rundgang und Rundgang je Seite (gesamt, rundgang in s; zustaende geplant; seiten im Rundgang;
// alle: Zustände der Kombination ohne Auswahl). null bei weniger als DAUER_MIN_ZUSTAENDE Zuständen oder unter der Hälfte von alle: Im Gate laufen
// die Gate-Breiten oft nur mit einer Seite, deren Zeit je Zustand nicht für die ganze Kombination steht.
const dauerEintrag = (gesamt, rundgang, zustaende, seiten, alle) => zustaende < DAUER_MIN_ZUSTAENDE || zustaende * 2 < alle ? null
  : {je: Math.round((gesamt - rundgang) / zustaende * 1000) / 1000, rundgang: seiten ? Math.round(rundgang / seiten * 10) / 10 : 0};
// Schlüssel in DAUERN wie dauer_schluessel in pruef_design.py: mit Bildern misst eine Kombination anders (Gate-Breiten).
const dauerSchluessel = k => k.name + (k.bilder ? "+bilder" : "");
// ---- Ende Dauer je Zustand
// Eine Kombination: Dienst und Browser einrichten, je Phase (leer, Demo, rot, anmeldedienst) alle gewählten Zustände, gleich nach der Phase rot der Rundgang mit ihren Daten;
// Dauer je Zustand und Rundgang je Seite in DAUERN (nicht mit Stabilitätsprobe: zweite Bilder kosten dort mit).
// einheit: die ganze Kombination oder eine Scheibe (EINHEIT): Zustände-Scheiben melden nur „je“, Rundgang-Scheiben nur „rundgang“, ergänzend zu dem, was
// andere Scheiben derselben Kombination melden (pruef_design.py dauern_zusammenfuehren); jede Scheibe startet Dienst, Chrome-Seite und Phase selbst.
async function kombi(k, einheit) {
  const t0 = Date.now(), phasen = phasenVon(k, einheit), rundgangListe = seitenVon(k, einheit), seiten = rundgangListe.length, klicks = seiten > 0, zuvor = geplant;
  let rundgangMs = 0;
  try {
    dienst = await dienstStarten();
    await cdp("Storage.clearDataForOrigin", {origin: ADRESSE, storageTypes: "all"});
    const handy = k.design === "handy";
    fenster = {width: k.breite, height: k.hoehe, screenWidth: k.breite, screenHeight: k.bildschirm || k.hoehe, deviceScaleFactor: 1, mobile: handy};
    await cdp("Emulation.setDeviceMetricsOverride", fenster);
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: handy});
    const erst = `?erst=${k.name}${Date.now()}`;              // eigene Suche: ab der zweiten Kombination steht Chrome schon auf der Adresse
    await oeffnen(`${ADRESSE}/${erst}`, `location.search === ${JSON.stringify(erst)}`);   // erst dann gehört localStorage zur App (about:blank: SecurityError)
    // Akzent fest (PRUEF_AKZENT): beim ersten Laden oben hat die App die Farben des Voreinstellungs-Profils übernommen (gewollt beim ersten Start).
    // Hintergrund nur außerhalb der Vorgabe: ab Werk bleibt der Speicher wie vor dem 16.12.2026.
    await js(`localStorage.setItem("ho_farbe", "${k.farbe}"); localStorage.setItem("ho_akzent", "${AKZENT}");${HINTERGRUND === HINTERGRUND_WERK ? "" : ` localStorage.setItem("ho_hintergrund", "${HINTERGRUND}");`}`);
    await laden(k);
    const grund = await js(SPEICHER_LESEN);
    for (const p of phasen.filter(p => p.liste.length || (p.name === "rot" && klicks))) {   // der Rundgang läuft mit den Daten der Phase rot
      await phaseBeginnen(k, p, grund);
      geplant += p.liste.length;
      for (const z of p.liste) await zustandMitWiederholung(k, p, z);
      if (p.name === "rot" && klicks) { const t = Date.now(); await gestoppt("rundgang", () => rundgang(k, p, rundgangListe)); rundgangMs = Date.now() - t; }   // vor der Phase anmeldedienst: die ersetzt den Dienst der App (sonst 502 im Rundgang)
    }
  } finally { await seiteVerlassen(); await dienstBeenden(dienst); dienst = null; }
  const sekunden = Math.round((Date.now() - t0) / 1000), rundgangS = Math.round(rundgangMs / 1000), alle = ZUSTAENDE.filter(z => gewaehlt(k, z, false)).length;
  // Scheibe der Zustände: Anteil von alle gilt je Scheibe; Scheibe des Rundgangs: nur der Rundgang je Seite (ohne Zustände zählt dauerEintrag nicht)
  const eintrag = einheit.art === "r" ? (seiten ? {rundgang: Math.round(rundgangS / seiten * 10) / 10} : null) : dauerEintrag(sekunden, rundgangS, geplant - zuvor, seiten, einheit.art ? alle / einheit.zahl : alle);
  if (eintrag && einheit.art === "z") delete eintrag.rundgang;
  if (!STABIL && eintrag) DAUERN[dauerSchluessel(k)] = {...DAUERN[dauerSchluessel(k)], ...eintrag};
  console.log(`  ${k.name}${einheit.art ? `:${einheit.art}${einheit.nr + 1}/${einheit.zahl}` : ""}: ${sekunden} s`);
}

let code = 1;
try {
  mkdirSync(REFERENZ, {recursive: true}); mkdirSync(RUNDE, {recursive: true}); if (TEILE === 1 && !VORLESEN) rmSync(ABWEICHUNG, {recursive: true, force: true}); mkdirSync(ABWEICHUNG, {recursive: true});   // mehrere Teile: leert pruef_design.py vorher
  await verbinden();
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) { const o = offen.get(m.id); offen.delete(m.id); if (o) m.error ? o.nein(new Error(m.error.message)) : o.ok(m.result); return; }
    let t = "";
    if (m.method === "Runtime.exceptionThrown") t = m.params.exceptionDetails.exception?.description?.split("\n")[0] || m.params.exceptionDetails.text;
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") t = m.params.args.map(a => a.value ?? a.description).join(" ");
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error") t = `${m.params.entry.text} ${m.params.entry.url || ""}`;
    if (t) konsole.push([ort, t]);
  };
  for (const d of ["Runtime", "Log", "Page"]) await cdp(d + ".enable");
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `${IN_DER_SEITE};
${MESS}`});
  await cdp("Emulation.setEmulatedMedia", {features: [{name: "prefers-reduced-motion", value: "reduce"}]});
  await cdp("Browser.setDownloadBehavior", {behavior: "deny"});
  const liste = EINHEITEN;
  console.log(`Design-Prüfung${TEILE > 1 ? ` Teil ${TEIL}/${TEILE}` : ""}: ${liste.length} Kombinationen, je bis zu ${LEER.length + DEMO.length + ROT.length} Zustände`);
  for (const [k, e] of liste) await kombi(k, e);
  if (BEZUG && !NUR && !SEITEN_WAHL && !VOLL)                // ungefiltert: auch Bilder, die nur im Bezug liegen; je Teil nur seine Kombinationen mit Bildern
    for (const n of fehltImLauf(readdirSync(BEZUG), abgelegt, liste.filter(([k, e]) => k.bilder && !e.art).map(([k]) => k.name))) { const [kn, z] = n.slice(0, -4).split("--"); melden({name: kn}, z, "bild-runde", "fehlt in diesem Lauf"); }
  writeFileSync(new URL(`geaendert-teil-${TEIL}.txt`, RUNDE), geaendert.map(n => n + "\n").join(""));
  const erkennbar = new Map(erkennbarWerte);
  // Messwerte erkennbar je Kombination und Zustand (Datei und Tabelle); bewertete Werte unter der Grenze sind Befunde
  if (erkennbar.size) {
    writeFileSync(new URL(`erkennbar-${TEIL}.json`, RUNDE), JSON.stringify(Object.fromEntries(erkennbar), null, 1));
    const zeilen = new Map();
    for (const [s, w] of erkennbar) { const [kn, z, h, f] = s.split(" "); (zeilen.get(`${kn} ${z} ${h}`) || zeilen.set(`${kn} ${z} ${h}`, []).get(`${kn} ${z} ${h}`)).push(`${f} ${w}`); }
    console.log(`Hintergrund erkennbar (größtes ΔE von 9 Punkten, Grenze ${ERKENNBAR_GRENZE}):`);
    for (const [s, w] of zeilen) console.log(`  ${s}: ${w.join(", ")}`);
    for (const [s, w] of erkennbar) { const [kn, z, h, f] = s.split(" ");
      if (ERKENNBAR_BEWERTET.includes(h) && w < ERKENNBAR_GRENZE) melden({name: kn}, z, "erkennbar", `${h} ${f}: ΔE ${w} unter ${ERKENNBAR_GRENZE}, Hintergrund im ersten Bildschirm kaum zu sehen`); }
  }
  writeFileSync(new URL(`kaesten-${TEIL}.json`, RUNDE), JSON.stringify({bezug: BEZUG_NAME, bilder: Object.fromEntries(kaesten)}));
  if (process.env.PRUEF_DAUER) { mkdirSync(new URL(".", pathToFileURL(process.env.PRUEF_DAUER)), {recursive: true}); writeFileSync(process.env.PRUEF_DAUER, JSON.stringify(DAUERN)); }
  for (const [wo, t] of konsole) { const [kn, ...z] = wo.split(" "); melden({name: kn}, z.join(" "), "konsole", t); }
  // Ausgabe: gleiche Befunde über mehrere Kombinationen zusammenfassen
  const gruppen = new Map();
  for (const b of befunde) { const s = `${b.zustand} | ${b.art}: ${b.text}`; (gruppen.get(s) || gruppen.set(s, []).get(s)).push(b.kombi); }
  for (const h of hinweise.slice(0, 12)) console.log("  " + h);
  if (hinweise.length > 12) console.log(`  … und ${hinweise.length - 12} weitere Hinweise`);
  if (bezugAnders) console.log(`Bezug anders maskiert (Text-Maske), nur gegen die Referenz verglichen: ${bezugAnders} Bilder`);
  if (zweitesBild.length) console.log(`Bild erst im zweiten Versuch gleich (${zweitesBild.length}): ${zweitesBild.join(", ")}`);
  if (erledigt + entfallen + gescheitert < geplant) melden({name: "Lauf"}, "Zählung", "zaehlung", `${geplant - erledigt - entfallen - gescheitert} Zustände ohne Messung und ohne Grund`);
  console.log(`Zeit je Schritt (Teil ${TEIL}/${TEILE}, ${Math.round(performance.now() / 1000)} s): ` + Object.entries(ZEITEN).map(([s, [ms, n]]) => `${s} ${Math.round(ms / 1000)} s/${n}×`).join(", "));
  console.log(`gemessen ${erledigt} von ${geplant} Zuständen (${entfallen} entfallen, ${gescheitert} nicht herstellbar), ${gemessen} Messungen mit Rundgang, ${bilder} Bilder verglichen oder abgelegt.`);
  console.log(`Wiederholt wegen ${PUFFER_FEHLER} (Windows, kein Befund): ${wiederholt.length}${wiederholt.length ? " – " + wiederholt.join(", ") : ""}`);
  console.log(`Neu aufgenommen wegen Raster-Zeitpunkt: ${rasterNeu.length}${rasterNeu.length ? " – " + rasterNeu.join(", ") : ""}`);
  // Ohne Befund: findet veraltete Referenzen, deren Änderung zu klein für einen Befund ist
  console.log(`Unter der Schwelle, aber nicht pixelgleich (${unterSchwelle.length})${unterSchwelle.length ? ": " + unterSchwelle.join(", ") : ""}`);
  if (OHNE_BILDBEFUND) console.log(`Gegen doku/design/referenz abweichend, ohne Befund (--ohne-bildbefund): ${ohneBefund.bilder.length} Bilder, ${ohneBefund.texte.length} Texte, ${ohneBefund.fehlt.length} ohne Referenz`);
  if (textFehlt.length) console.log(`Text-Referenz fehlt (${textFehlt.length}): ${textFehlt.slice(0, 6).join(", ")}${textFehlt.length > 6 ? ` und ${textFehlt.length - 6} weitere` : ""}
      ${TEXTE_ANLEGEN ? "Bild nicht pixelgleich: erst ansehen, dann --erneuern <Muster>" : "nach dem Ansehen der Bilder anlegen mit --texte-anlegen"}`);
  if (!gruppen.size && !textFehlt.length) console.log("0 Befunde");
  else if (gruppen.size) {
    console.log(`${gruppen.size} Befunde:`);
    for (const [s, ks] of gruppen) { const [z, rest] = s.split(" | "), b = [...new Set(ks)], bild = bildZuBefund(b[0], z, rest.split(":")[0]);
      console.log(`  ${s}\n      in: ${b.slice(0, 6).join(", ")}${b.length > 6 ? ` und ${b.length - 6} weiteren` : ""}${bild ? `\n      Bild: ${bild}` : ""}`); }
  }
  code = gruppen.size || textFehlt.length ? 1 : 0;
} catch (e) {
  const grund = e.message + (ort ? ` (bei ${ort})` : "");
  console.error("Design-Prüfung abgebrochen: " + grund); code = e.message.includes(START_FEHLER) ? PORT_FEHLER : 2;
  if (process.env.PRUEF_GRUND) try { writeFileSync(process.env.PRUEF_GRUND, grund); } catch { /* Grund steht schon oben in der Ausgabe */ }
} finally {
  await dienstBeenden(dienst);
  for (const d of vorrat) await dienstBeenden(d);
  try { ws && ws.close(); } catch { /* schon zu */ }
  await beenden(chrome, true);
  ordnerLoeschen(PROFIL);
  closeSync(DIENST_AUS);
}
process.exit(code);
