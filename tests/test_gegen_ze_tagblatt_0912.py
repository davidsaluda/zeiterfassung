# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zum Thema „Tagesblatt bedienen“ (Plan 09.12.2026, Team T9: U1, U3, U6, U22); geschrieben nur aus Auftrag und CLAUDE.md,
ohne den Code des bauenden Zweigs.

(U1)  Uhrzeit tolerant: Die Oberfläche macht beim Verlassen eines Felds aus „830“, „8“, „8.30“, „8,30“, „1745“ eine Uhrzeit hh:mm; Dauerfelder
      (Pause) lesen „30“ als 0:30, „1,5“/„1.5“ und „130“ als 1:30, Stunden HO/Büro und Dienstbefreiung (Nacharbeit Runde 2) „8“ als 08:00. Was keine Lesart hat, bleibt keine gültige Zeit,
      die Meldung nennt eine Kurzform und nie die Eingabe. Der Kern (kern/zeit.parse_hhmm) und die Routen bleiben streng.
(U3)  Tagesblatt über einen Link aus „Zu tun“: Knopf „Speichern und weiter (noch n)“ zum nächsten fehlenden Tag; n sinkt je Tag, beim letzten fehlt der Knopf;
      ein Fehler beim Speichern lässt Blatt, Tag und Eingabe stehen.
(U6)  Krank: Phasen „Attest fehlt“ und „ohne Attest“ bekommen den Knopf „Attest-Datum eintragen“ (ein Datum, gilt für alle Tage der Phase);
      die Warnkarte verlinkt die betroffene Phase. „Krank mit Attest“ ohne Datum gilt als Attest.
(U22) Enter im Tagesblatt springt zum nächsten Feld, im letzten Feld speichert es; Strg+Enter speichert immer; ein Blatt mit einem Feld wie bisher.

Technik wie test_gegen_opt_ux_bedienung_0512: ein echter Dienst in einem Wegwerf-Ordner mit erfundenen Tagen, ein Treiber in node steuert Chrome
ohne Fenster über das DevTools-Protokoll (echter Fokus, echte Tasten). Chrome löst keinen Namen auf, nichts verlässt den Rechner. Je Phase ein Lauf
(lru_cache), jede Phase meldet Kontrollwerte, damit Rot einen fehlenden Wunsch zeigt und keinen kaputten Aufbau. Kern und Seite Krank laufen ohne
Chrome (Wegwerf-Datenbank, node mit erfundenen Antworten). Diese Tests dürfen rot sein, solange das Bauteam fehlt."""
import functools
import html.parser
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app")]
import server  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht, zutun  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from kern.zeit import parse_hhmm  # noqa: E402
from routen import routen_zeiten as rz  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402
from test_ui_abwesenheit import krank_antwort, node as seite_node  # noqa: E402
from tests import vorlage  # noqa: E402

NODE = shutil.which("node")
MIT_BROWSER = unittest.skipUnless(BROWSER and NODE, "Chrome/Edge oder node fehlt")
MIT_NODE = unittest.skipUnless(NODE, "node fehlt")
LAUF_MAX_S = 600                                    # Sekunden je Chrome-Lauf
HANDY, HOEHE = 390, 844                             # Prüfbreite (CLAUDE.md) und Höhe
UHRZEIT = re.compile(r"^(\d{1,2}):([0-5]\d)$")      # gültige Schreibweise nach dem Verlassen des Felds
KURZFORM = re.compile(r"(?<![\d:.,])\d{3,4}(?![\d:.,])")   # eine Kurzform ohne Trenner (etwa „830“) in der Meldung
KNOPF_NAECHSTER = "Speichern und weiter"   # sichtbarer Text, kurz seit Fund D5 (Ziel steht im aria-label)
KNOPF_NOCH = re.compile(r"\(noch (\d+)\)")
KNOPF_ATTEST = "Attest-Datum eintragen"

# ---- (U1) Eingaben je Feld: (Feld, Eingabe, erwartete Minuten); None = keine Lesart, das Feld darf keine gültige Zeit zeigen
U1_TAG = "2028-02-29"                               # Schaltjahr
U1_UHR = [("e-kommen", "830", 510), ("e-kommen", "8", 480), ("e-kommen", "8.30", 510), ("e-kommen", "8,30", 510), ("e-gehen", "1745", 1065),
          ("e-gehen", "17.45", 1065), ("e-kommen", "0", 0), ("e-kommen", "abc", None), ("e-kommen", "7:7:7", None), ("e-kommen", "860", None)]
U1_DAUER = [("e-pause", "30", 30), ("e-pause", "1,5", 90), ("e-pause", "1.5", 90), ("e-pause", "130", 90), ("e-pause", "0", 0),
            ("e-ho", "1,5", 90), ("e-dst", "1.5", 90), ("e-ho", "8", 480), ("e-befreit", "1,5", 90), ("e-befreit", "130", 90), ("e-befreit", "2", 120),
            ("e-pause", "abc", None)]
U1_EINSTELLUNGEN = [("r-rb", "8.30", 510), ("r-rb", "730", 450), ("r-re", "1745", 1065), ("r-tm", "9,5", 570), ("r-pp0", "45", 45)]
U1_FALSCH = {"e-kommen": "860", "e-gehen": "16:00"}     # Speichern damit: Meldung mit Kurzform, ohne Echo
U1_STEMPEL_BEGINN = [("s-beginn", "8.30", 510), ("s-beginn", "8,30", 510), ("s-beginn", "830", 510)]
U1_STEMPEL_GEHEN = [("s-ende", "17.45", 1065), ("s-ende", "1745", 1065), ("s-pause", "30", 30), ("s-pause", "1,5", 90), ("s-pause", "130", 90)]

# ---- (U22) Tage im März 2028 (Di, Mi, Do), je Fall ein eigener
ENTER_WEITER, ENTER_LETZTES, STRG_ENTER = "2028-03-07", "2028-03-08", "2028-03-09"
ENTER_WERT = "08:00"
ENTER_PAUSE, PAUSE_KOMMEN, PAUSE_GEHEN = "2028-03-10", "08:00", "16:30"   # Fr; 8:30 Std. dazwischen: Pause nach Regel vorbelegt

# ---- (U6) Phase über den Jahreswechsel: Di 28.12.2027 bis Mi 05.01.2028 (Silvester frei ab Werk, Neujahr am Samstag), 6 Kranktage; „fehlt“ oder „ohne“, je nach echtem Heute
ATTEST_PHASE = ["2027-12-28", "2027-12-29", "2027-12-30", "2028-01-03", "2028-01-04", "2028-01-05"]
ATTEST_DATUM = "2028-01-07"
ATTEST_JAHR = 2028
ATTEST_PHASE_TEXT = "05.01.2028"                    # Kontrolle: die Seite Krank 2028 zeigt die Phase

# ---- (U3) Zahl der fehlenden Tage, die der Dienst vor heute stehen lässt
FEHLEN_ANZAHL = 3
FEHLEN_VORLAUF = 25                                 # Tage vor heute: erster Eintrag (davor zählt nichts als fehlend)


class Dienst:
    """Echter Dienst in einem Wegwerf-Ordner mit erfundenen Tagen für alle Phasen: Kranktage über den Jahreswechsel (U6) und Einträge an allen
    Arbeitstagen der letzten Wochen außer den letzten FEHLEN_ANZAHL (U3)."""

    def __init__(self):
        """Startet den Dienst auf einem freien Anschluss von 127.0.0.1 und legt die Testdaten an."""
        konfig.zuruecksetzen()
        self.ordner = tempfile.mkdtemp(prefix="gegen-tagblatt-0912-")
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=vorlage.SERVER_TAKT, daemon=True).start()
        for iso in ATTEST_PHASE:
            self.speichern({"datum": iso, "art": "krank"})
        heute = date.today()
        self.speichern({"datum": (heute - timedelta(days=FEHLEN_VORLAUF)).isoformat(), "art": "", "ho": "8:00"})
        offen = zutun.fehlende_tage(self.db, heute)
        for d in offen[:-(FEHLEN_ANZAHL + 1)]:              # einer mehr offen: den letzten meldet „stempel-vergessen“, nicht die Karte der fehlenden Tage
            self.speichern({"datum": d.isoformat(), "art": "", "ho": "8:00"})
        vergessen = zutun.vergessener_tag(self.db, heute)
        self.vergessen = vergessen.isoformat() if vergessen else None
        self.fehlend = [d.isoformat() for d in zutun.fehlende_tage(self.db, heute) if d != vergessen]

    def speichern(self, tag: dict) -> None:
        """Speichert einen Tag über PUT /api/tag; AssertionError, wenn der Dienst ablehnt."""
        s, inhalt = self.senden("PUT", "/api/tag", tag)
        assert s == 200, inhalt

    def beenden(self):
        """Dienst anhalten, Regeln zurück auf ab Werk, Ordner weg."""
        self.httpd.shutdown()
        self.httpd.server_close()
        konfig.zuruecksetzen()
        shutil.rmtree(self.ordner, ignore_errors=True)

    def senden(self, methode, pfad, koerper=None, kopf=None):
        """Anfrage mit JSON-Kopf von der eigenen Seite (kopf ergänzt oder ersetzt Kopfzeilen) -> (Status, Inhalt als Bytes)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            standard = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}"}
            c.request(methode, pfad, body=json.dumps(koerper).encode() if koerper is not None else None, headers={**standard, **(kopf or {})})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def tag(self, iso):
        """Gespeicherter Tag (regeln.Tag) oder None."""
        return next((t for t in self.db.tage(int(iso[:4])) if t.datum.isoformat() == iso), None)


_dienst = None


def dienst() -> Dienst:
    """Ein Dienst je Prozess, erst beim ersten Chrome-Lauf gestartet (die Tests ohne Chrome brauchen ihn nicht)."""
    global _dienst
    if _dienst is None:
        _dienst = Dienst()
    return _dienst


def tearDownModule():
    """Dienst anhalten."""
    if _dienst:
        _dienst.beenden()


# ---------------------------------------------------------------- Treiber (node, DevTools-Protokoll)

TREIBER = r"""// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Treiber für tests/test_gegen_ze_tagblatt_0912.py: steuert Chrome ohne Fenster gegen den Wegwerf-Dienst (Felder tippen und verlassen, Enter,
// Knöpfe im Tagesblatt und auf der Seite Krank). Aufruf: node treiber.mjs <Chrome> <Adresse> <Auftrag.json>; Ausgabe: eine Zeile JSON.
import {spawn} from "node:child_process";
import {mkdtempSync, readFileSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const [CHROME, BASIS, AUFTRAG_DATEI] = process.argv.slice(2);
const A = JSON.parse(readFileSync(AUFTRAG_DATEI, "utf-8"));
const J = JSON.stringify;
const warte = ms => new Promise(r => setTimeout(r, ms));
const PROFIL = mkdtempSync(join(tmpdir(), "pruef-tagblatt-0912-"));
const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${PROFIL}`, "--no-first-run", "--no-default-browser-check",
  "--disable-gpu", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "about:blank"], {stdio: "ignore"});
let ws, nr = 0, seite, laden = 0;
const offen = new Map();

// CDP-Befehl an die Seite (flatten); 60 s Frist, damit ein abgestürzter Browser gemeldet wird statt zu hängen.
const cdp = (method, params = {}, sitzung = seite) => new Promise((ok, nein) => {
  const id = ++nr, zeit = setTimeout(() => { offen.delete(id); nein(new Error("Chrome antwortet nicht: " + method)); }, 60000);
  offen.set(id, {ok: w => { clearTimeout(zeit); ok(w); }, nein: f => { clearTimeout(zeit); nein(f); }});
  ws.send(J({id, method, params, ...(sitzung ? {sessionId: sitzung} : {})}));
});
// Wertet text in der Seite aus (mit await); wirft mit der Meldung der Seite.
async function js(text) {
  const r = await cdp("Runtime.evaluate", {expression: text, awaitPromise: true, returnByValue: true});
  if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || r.exceptionDetails.text);
  return r.result.value;
}
// Wartet bis frist ms, bis der Ausdruck wahr ist; false, wenn nicht.
async function bis(ausdruck, frist = 20000) {
  const t0 = Date.now();
  while (Date.now() - t0 < frist) { try { if (await js(ausdruck)) return true; } catch { /* Seite lädt neu */ } await warte(100); }
  return false;
}
const BEREIT = `!window.__alt && document.readyState === "complete" && typeof zeigen === "function" && !!document.body.dataset.seite
  && !!document.querySelector("#inhalt") && !document.querySelector("#inhalt .lade, #inhalt [aria-busy=true]")`;
// Öffnet die App neu mit hash (eigene Abfrage, damit wirklich neu geladen wird) und wartet, bis die Seite steht.
async function oeffnen(hash) {
  try { await js("window.__alt = true"); } catch { /* erste Seite */ }
  await cdp("Page.navigate", {url: `${BASIS}?n=${++laden}${hash}`});
  if (!await bis(BEREIT)) throw new Error("Seite steht nicht: " + hash);
  await warte(400);
}
const BLATT_AUF = `!!document.querySelector("#blatt.auf")`;
// Öffnet das Tagesblatt eines Tages über den Monat (tagBearbeiten wie in test_gegen_opt_ux_bedienung_0512).
async function blattOeffnen(datum) {
  const [j, m] = datum.split("-");
  await oeffnen(`#/monat/${+j}/${+m}`);
  await js(`tagBearbeiten(${J(datum)})`);
  if (!await bis(BLATT_AUF, 5000)) throw new Error("Tagesblatt geht nicht auf: " + datum);
  await warte(300);
}
// Macht ein Feld sichtbar (Aufklapper öffnen); "ok", "fehlt" oder "unsichtbar".
const SICHTBAR = id => `(() => { const e = document.getElementById(${J(id)}); if (!e) return "fehlt"; const d = e.closest("details"); if (d) d.open = true;
  return e.getClientRects().length && getComputedStyle(e).visibility !== "hidden" ? "ok" : "unsichtbar"; })()`;
// Echter Fokus ins Feld, Inhalt ersetzen (Text wie getippt), dann verlassen (echtes blur und focusout). Rückgabe: {zustand, wert}.
async function tippen(id, text) {
  const zustand = await js(SICHTBAR(id));
  if (zustand !== "ok") return {zustand};
  await js(`(() => { const e = document.getElementById(${J(id)}); e.focus(); e.select(); })()`);
  await cdp("Input.insertText", {text});
  await js(`document.getElementById(${J(id)}).blur()`);
  await warte(150);
  return {zustand, wert: await js(`document.getElementById(${J(id)}).value`)};
}
// Echte Taste Enter (mit Strg: modifiers 2) an das Feld mit dem Fokus.
async function enter(strg = false) {
  const t = {key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, nativeVirtualKeyCode: 13, modifiers: strg ? 2 : 0};
  await cdp("Input.dispatchKeyEvent", {type: "keyDown", ...t, ...(strg ? {} : {text: "\r"})});
  await cdp("Input.dispatchKeyEvent", {type: "keyUp", ...t});
  await warte(1200);
}
// Sichtbare Textfelder im Blatt in Reihenfolge des Dokuments (ohne Haken, Wahlknöpfe, Knöpfe, versteckte).
const FELDER = `[...document.querySelectorAll("#blatt input, #blatt select, #blatt textarea")].filter(e => !["checkbox", "radio", "hidden", "button", "submit"].includes(e.type)
  && e.getClientRects().length && !e.closest("[hidden]") && !e.disabled).map(e => e.id)`;
// Sichtbare Meldungen im Blatt (role=alert, .fehler, Ziele von aria-describedby der Felder).
const MELDUNGEN = `(() => { const ziele = [...document.querySelectorAll("#blatt [aria-describedby]")].flatMap(e => e.getAttribute("aria-describedby").split(/\\s+/))
  .map(id => document.getElementById(id)).filter(e => e && e.tagName !== "BUTTON");
  return [...new Set([...document.querySelectorAll("#blatt [role=alert], #blatt .fehler, #blatt [id$=fehler]"), ...ziele])].map(e => e.textContent.trim()).filter(Boolean); })()`;
// Knöpfe im Blatt mit ihrem Text.
const KNOEPFE = `[...document.querySelectorAll("#blatt button")].filter(b => b.getClientRects().length).map(b => b.textContent.replace(/\\s+/g, " ").trim())`;
const BLATT_TEXT = `(document.querySelector("#blatt") || {textContent: ""}).textContent.replace(/\\s+/g, " ")`;
// Klickt im Blatt den ersten sichtbaren Knopf, dessen Text teil enthält; false, wenn es keinen gibt.
const KNOPF_KLICK = teil => `(() => { const b = [...document.querySelectorAll("#blatt button")].find(b => b.getClientRects().length && b.textContent.includes(${J(teil)}));
  if (!b) return false; b.click(); return true; })()`;

// ---- (U1) Felder im Tagesblatt, in Einstellungen › Arbeitszeit und Fehler mit Kurzform
async function uhr() {
  const aus = {tag: [], einstellungen: []};
  for (const [id, text] of [...A.uhr.uhr, ...A.uhr.dauer]) {
    await blattOeffnen(A.uhr.tag);
    aus.tag.push({id, text, ...await tippen(id, text)});
  }
  await blattOeffnen(A.uhr.tag);
  for (const [id, text] of Object.entries(A.uhr.falsch)) await tippen(id, text);
  await js(`document.querySelector("#e-ok").click()`); await warte(1200);
  aus.falsch = {meldungen: await js(MELDUNGEN), blattAuf: await js(BLATT_AUF), wert: await js(`document.getElementById("e-kommen").value`)};
  await oeffnen("#/einstellungen/arbeitszeit");
  for (const [id, text] of A.uhr.einstellungen) aus.einstellungen.push({id, text, ...await tippen(id, text)});
  return aus;
}

// ---- (U22) Enter im Tagesblatt
async function enterTasten() {
  const aus = {};
  await blattOeffnen(A.enter.weiter);
  const felder = await js(FELDER);
  await js(`document.getElementById(${J(felder[0])}).focus()`);
  await enter();
  aus.weiter = {felder, fokus: await js(`(() => { const e = document.activeElement; return {id: e ? e.id : "", imBlatt: !!(e && e.closest("#blatt")), feld: !!(e && e.matches("input, select, textarea"))}; })()`),
                blattAuf: await js(BLATT_AUF)};
  await blattOeffnen(A.enter.letztes);
  await tippen("e-ho", A.enter.wert);
  const alle = await js(FELDER);
  await js(`document.getElementById(${J(alle[alle.length - 1])}).focus()`);
  await enter();
  aus.letztes = {felder: alle, blattAuf: await js(BLATT_AUF)};
  await blattOeffnen(A.enter.strg);
  await tippen("e-ho", A.enter.wert);
  await js(`document.getElementById("e-ho").focus()`);
  await enter(true);
  aus.strg = {blattAuf: await js(BLATT_AUF)};
  await blattOeffnen(A.enter.pause);
  await tippen("e-kommen", A.enter.kommen);
  await tippen("e-gehen", A.enter.gehen);
  const vorbelegt = await js(`document.getElementById("e-pause").value`), weg = [];
  await js(`document.getElementById("e-kommen").focus()`);
  for (let i = 0; i < 3; i++) { await enter(); weg.push(await js(`document.activeElement ? document.activeElement.id : ""`)); }
  aus.pause = {vorbelegt, weg, eigen: await js(`document.getElementById("e-pause").dataset.eigen`), kg: await js(`document.getElementById("e-kg").textContent`)};
  return aus;
}

// ---- (U3) Über den Link in „Zu tun“ von Tag zu Tag
async function zutun() {
  const aus = {schritte: []};
  await oeffnen("#/start");
  const ziel = `#/tag/${A.zutun.fehlend[0]}/bearbeiten`;
  aus.link = await js(`(() => { const a = [...document.querySelectorAll("a")].find(a => a.getAttribute("href") === ${J(ziel)}); if (!a) return false; a.click(); return true; })()`);
  if (!aus.link) await oeffnen(ziel);
  aus.blattAuf = await bis(BLATT_AUF, 5000);
  for (let i = 0; i < A.zutun.fehlend.length; i++) {
    await warte(300);
    const schritt = {knoepfe: await js(KNOEPFE), text: await js(BLATT_TEXT)};
    if (i === 1) {                                         // Fehler beim Speichern: Blatt, Tag und Eingabe bleiben
      await tippen("e-ho", A.zutun.falsch);
      schritt.geklicktFalsch = await js(KNOPF_KLICK(A.zutun.knopf));
      await warte(1200);
      schritt.nachFehler = {blattAuf: await js(BLATT_AUF), text: await js(BLATT_TEXT), wert: await js(`(document.getElementById("e-ho") || {}).value`), meldungen: await js(MELDUNGEN)};
    }
    await tippen("e-ho", A.zutun.wert);
    schritt.geklickt = await js(KNOPF_KLICK(A.zutun.knopf));
    if (!schritt.geklickt) await js(`document.querySelector("#e-ok").click()`);
    await warte(1500);
    schritt.danach = {blattAuf: await js(BLATT_AUF), text: await js(BLATT_TEXT)};
    aus.schritte.push(schritt);
    if (!schritt.geklickt) break;
  }
  return aus;
}

// ---- (U6) Seite Krank: Knopf an der Phase, Blatt mit einem Datum
async function attest() {
  const aus = {};
  await oeffnen("#/krank");
  await js(`setJahr(${A.attest.jahr})`); await bis(BEREIT, 10000); await warte(500);
  aus.phaseDa = await js(`document.querySelector("#inhalt").textContent.includes(${J(A.attest.phaseText)})`);
  const KNOPF = `[...document.querySelectorAll("#inhalt button")].filter(b => !b.closest(".warnungen") && b.textContent.includes(${J(A.attest.knopf)}))`;
  aus.knoepfe = await js(`${KNOPF}.length`);
  aus.geklickt = await js(`(() => { const b = ${KNOPF}[0];
    if (!b) return false; b.click(); return true; })()`);
  aus.blattAuf = await bis(BLATT_AUF, 5000);
  if (!aus.blattAuf) return aus;
  aus.felder = await js(FELDER);
  aus.gesetzt = await js(`(() => { const e = [...document.querySelectorAll("#blatt input")].find(e => e.type === "date" && e.getClientRects().length); if (!e) return false;
    e.focus(); e.value = ${J(A.attest.datum)}; e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("change", {bubbles: true})); return true; })()`);
  await js(`(document.querySelector("#blatt .knoepfe button.prim") || {click() {}}).click()`);
  await warte(2000);
  aus.danachBlattAuf = await js(BLATT_AUF);
  return aus;
}

// ---- (U1, U22) Stempeluhr: Kommen-Blatt mit einem Feld (Enter speichert wie bisher), Gehen-Blatt mit Ende und Pause
async function stempel() {
  const aus = {beginn: [], gehen: []};
  await oeffnen("#/start");
  await js("stempelBlatt()"); await bis(BLATT_AUF, 5000);
  const vorher = await js(`(document.getElementById("s-beginn") || {}).value || ""`);
  for (const [id, text] of A.stempel.beginn) aus.beginn.push({id, text, ...await tippen(id, text)});
  aus.felder = await js(FELDER);
  await js(`(() => { const e = document.getElementById("s-beginn"); e.focus(); e.select(); })()`);
  await cdp("Input.insertText", {text: vorher});
  await enter();
  aus.nachEnter = {blattAuf: await js(BLATT_AUF), laeuft: !!(await js(`api("GET", "/stempel").then(r => r.laeuft)`))};
  if (!aus.nachEnter.laeuft) await js(`api("POST", "/stempel", {aktion: "start", art: "ho"})`);
  await oeffnen("#/start");
  await js("stempelBlatt()"); await bis(BLATT_AUF, 5000);
  for (const [id, text] of A.stempel.gehen) aus.gehen.push({id, text, ...await tippen(id, text)});
  return aus;
}

// Verbindet mit Chrome, hängt sich an die erste Seite und bestätigt Rückfragen beim Verlassen der Seite (ungesicherte Eingaben).
async function verbinden() {
  let port;
  for (let i = 0; i < 100 && !port; i++) { try { port = readFileSync(join(PROFIL, "DevToolsActivePort"), "utf-8").split("\n")[0]; } catch { await warte(100); } }
  if (!port) throw new Error("Chrome nennt seinen Anschluss nicht");
  ws = new WebSocket((await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()).webSocketDebuggerUrl);
  await new Promise((ok, nein) => { ws.onopen = ok; ws.onerror = nein; });
  ws.onmessage = e => { const m = JSON.parse(e.data);
    if (m.method === "Page.javascriptDialogOpening") { cdp("Page.handleJavaScriptDialog", {accept: true}).catch(() => {}); return; }
    if (!m.id) return; const o = offen.get(m.id); offen.delete(m.id); if (o) m.error ? o.nein(new Error(m.error.message)) : o.ok(m.result); };
  const ziel = (await cdp("Target.getTargets", {}, null)).targetInfos.find(t => t.type === "page");
  seite = (await cdp("Target.attachToTarget", {targetId: ziel.targetId, flatten: true}, null)).sessionId;
  await cdp("Page.enable"); await cdp("Runtime.enable");
  await cdp("Emulation.setFocusEmulationEnabled", {enabled: true});
  await cdp("Emulation.setDeviceMetricsOverride", {width: A.breite, height: A.hoehe, deviceScaleFactor: 1, mobile: false});
}

const ergebnis = {};
try {
  await verbinden();
  for (const [name, phase] of Object.entries({uhr, enter: enterTasten, zutun, attest, stempel}).filter(([n]) => A.phasen.includes(n))) {
    try { ergebnis[name] = await phase(); } catch (e) { ergebnis[name] = {lauffehler: String(e && e.stack || e)}; }
  }
} catch (e) { ergebnis.lauffehler = String(e && e.stack || e); }
finally {
  try { ws && ws.close(); } catch { /* schon zu */ }
  chrome.kill();
  await warte(500);
  try { rmSync(PROFIL, {recursive: true, force: true}); } catch { /* Chrome hält noch Dateien */ }
}
console.log(J(ergebnis));
process.exit(0);
"""


@functools.lru_cache(maxsize=None)
def messen(name: str) -> dict:
    """Ein Chrome-Lauf für eine Phase (uhr, enter, zutun, attest, stempel) gegen den Wegwerf-Dienst; danach Regeln ab Werk und keine laufende Uhr.
    Rückgabe: Ergebnis der Phase; AssertionError mit dem Fehler des Aufbaus, wenn der Lauf oder die Phase scheiterte."""
    d = dienst()
    auftrag = {"phasen": [name], "breite": HANDY, "hoehe": HOEHE,
               "uhr": {"tag": U1_TAG, "uhr": [[f, t] for f, t, _ in U1_UHR], "dauer": [[f, t] for f, t, _ in U1_DAUER], "falsch": U1_FALSCH,
                       "einstellungen": [[f, t] for f, t, _ in U1_EINSTELLUNGEN]},
               "enter": {"weiter": ENTER_WEITER, "letztes": ENTER_LETZTES, "strg": STRG_ENTER, "wert": ENTER_WERT, "pause": ENTER_PAUSE, "kommen": PAUSE_KOMMEN,
                         "gehen": PAUSE_GEHEN},
               "zutun": {"fehlend": d.fehlend, "knopf": KNOPF_NAECHSTER, "wert": ENTER_WERT, "falsch": "25:99"},
               "attest": {"jahr": ATTEST_JAHR, "knopf": KNOPF_ATTEST, "datum": ATTEST_DATUM, "phaseText": ATTEST_PHASE_TEXT},
               "stempel": {"beginn": [[f, t] for f, t, _ in U1_STEMPEL_BEGINN], "gehen": [[f, t] for f, t, _ in U1_STEMPEL_GEHEN]}}
    with tempfile.TemporaryDirectory(prefix="gegen-tagblatt-0912-", ignore_cleanup_errors=True) as ordner:
        treiber, datei = os.path.join(ordner, "treiber.mjs"), os.path.join(ordner, "auftrag.json")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(TREIBER)
        with open(datei, "w", encoding="utf-8") as f:
            json.dump(auftrag, f)
        try:
            aus = subprocess.run([NODE, treiber, BROWSER, f"http://127.0.0.1:{d.port}/", datei], capture_output=True, text=True, encoding="utf-8",
                                 timeout=LAUF_MAX_S)
        finally:
            konfig.zuruecksetzen()
            d.db.stempel_loeschen()
    zeilen = [z for z in aus.stdout.splitlines() if z.startswith("{")]
    assert zeilen, f"Treiber ohne Ergebnis: {aus.stderr[-800:]}"
    erg = json.loads(zeilen[-1])
    assert "lauffehler" not in erg, erg["lauffehler"][:800]
    p = erg[name]
    if isinstance(p, dict) and "lauffehler" in p:
        raise AssertionError(f"Phase {name} lief nicht: {p['lauffehler'][:800]}")
    return p


def tag_im_text(iso: str, text: str) -> bool:
    """Ob text den Tag als T.M.JJJJ nennt, mit oder ohne führende Null (das Tagesblatt schreibt etwa „Mo 7.12.2026“)."""
    d = date.fromisoformat(iso)
    return re.search(rf"(?<!\d)0?{d.day}\.0?{d.month}\.{d.year}", text) is not None


def minuten(wert: str):
    """Minuten aus „h:mm“/„hh:mm“, None, wenn der Text keine gültige Zeit ist."""
    m = UHRZEIT.match(wert or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


class FelderPruefen:
    """Mixin: vergleicht gemessene Felder (id, text, zustand, wert) mit der Tabelle (Feld, Eingabe, erwartete Minuten oder None)."""

    def felder_pruefen(self, gemessen: list, tabelle: list):
        """Je Eingabe ein Untertest: Feld sichtbar; erwartete Minuten nach dem Verlassen, bei None keine gültige Zeit und die Eingabe nicht verloren."""
        self.assertEqual(len(gemessen), len(tabelle), "Kontrolle: jede Eingabe gemessen")
        for (feld, text, soll), m in zip(tabelle, gemessen):
            with self.subTest(feld=feld, eingabe=text):
                self.assertEqual(m.get("zustand"), "ok", f"{feld} nicht bedienbar")
                if soll is None:
                    self.assertIsNone(minuten(m["wert"]), f"{text!r} hat keine Lesart, wurde aber {m['wert']!r}")
                    self.assertTrue(m["wert"].strip(), "Eingabe ging verloren")
                else:
                    self.assertEqual(minuten(m["wert"]), soll, f"{text!r} -> {m['wert']!r}")


# ---------------------------------------------------------------- (U1) Oberfläche


@MIT_BROWSER
class U1Tagesblatt(FelderPruefen, unittest.TestCase):
    """Tagesblatt am 29.02.2028: Uhrzeit- und Dauerfelder nach dem Verlassen; falsche Uhrzeit beim Speichern."""

    @classmethod
    def setUpClass(cls):
        """Misst die Phase uhr einmal."""
        cls.m = messen("uhr")

    def test_uhrzeitfelder(self):
        """„830“, „8“, „8.30“, „8,30“, „1745“, „17.45“, „0“ werden Uhrzeiten; „abc“, „7:7:7“, „860“ bleiben ohne gültige Zeit."""
        self.felder_pruefen(self.m["tag"][:len(U1_UHR)], U1_UHR)

    def test_dauerfelder(self):
        """Pause, Stunden Homeoffice/Büro und Dienstbefreiung: „30“ = 0:30 (Pause), „1,5“/„1.5“/„130“ = 1:30, Pause „0“ = 0:00 (nicht leer), Stunden HO „8“ = 08:00, Dienstbefreiung „2“ = 02:00."""
        self.felder_pruefen(self.m["tag"][len(U1_UHR):], U1_DAUER)

    def test_meldung_nennt_kurzform_ohne_echo(self):
        """Kommen „860“ speichern: Blatt bleibt, Eingabe bleibt, eine Meldung nennt eine Kurzform (etwa 830) und nicht die Eingabe."""
        f = self.m["falsch"]
        self.assertTrue(f["blattAuf"], "Blatt ging trotz Fehler zu")
        self.assertTrue(f["meldungen"], "keine Meldung sichtbar")
        self.assertEqual(f["wert"].strip(), "860", "Eingabe ging verloren")
        text = " ".join(f["meldungen"])
        self.assertNotIn("860", text, "Meldung wiederholt die Eingabe")
        self.assertRegex(text, KURZFORM, f"Meldung nennt keine Kurzform: {text!r}")


@MIT_BROWSER
class U1Einstellungen(FelderPruefen, unittest.TestCase):
    """Einstellungen › Arbeitszeit nutzen denselben Normalisierer: Regelarbeitszeit (Uhrzeit), Tagesgrenze und Pause (Dauer)."""

    def test_felder(self):
        """„8.30“, „730“, „1745“ als Uhrzeit, „9,5“ Tagesgrenze = 9:30, Pause „45“ = 0:45."""
        self.felder_pruefen(messen("uhr")["einstellungen"], U1_EINSTELLUNGEN)


@MIT_BROWSER
class U1Stempeluhr(FelderPruefen, unittest.TestCase):
    """Blätter der Stempeluhr: Beginn (Kommen), Ende und Pause (Gehen)."""

    @classmethod
    def setUpClass(cls):
        """Misst die Phase stempel einmal."""
        cls.m = messen("stempel")

    def test_beginn(self):
        """Beginn „8.30“, „8,30“, „830“ = 08:30."""
        self.felder_pruefen(self.m["beginn"], U1_STEMPEL_BEGINN)

    def test_ende_und_pause(self):
        """Ende „17.45“/„1745“ = 17:45; Pause „30“ = 0:30, „1,5“ und „130“ = 1:30."""
        self.felder_pruefen(self.m["gehen"], U1_STEMPEL_GEHEN)

    def test_enter_im_blatt_mit_einem_feld_speichert(self):
        """(U22) Kommen-Blatt mit dem einen Feld Beginn: Enter startet die Uhr wie bisher (Kontrolle: genau ein Textfeld)."""
        self.assertEqual(self.m["felder"], ["s-beginn"], "Kontrolle: Kommen-Blatt hat ein Textfeld")
        self.assertTrue(self.m["nachEnter"]["laeuft"], "Enter hat die Uhr nicht gestartet")


# ---------------------------------------------------------------- (U1) Kern und Routen bleiben streng


class U1KernStreng(unittest.TestCase):
    """kern/zeit.parse_hhmm liest nur h:mm; die Toleranz gehört allein der Oberfläche."""

    def test_kurzformen_abgelehnt(self):
        """„830“, „8“, „8.30“, „8,30“, „1745“, „1,5“, „130“ ergeben eine Meldung, keine Zeit."""
        for text in ("830", "8", "8.30", "8,30", "1745", "1,5", "130", "8:5"):
            with self.subTest(text=text), self.assertRaises(konfig.Meldung):
                parse_hhmm(text)

    def test_grenzen_bleiben(self):
        """„0:00“ = 0, „23:59“ = 1439; leer = None; „26:00“ nur mit max_std 47 (Gehen nach Mitternacht)."""
        self.assertEqual((parse_hhmm("0:00"), parse_hhmm("23:59"), parse_hhmm("")), (0, 1439, None))
        self.assertEqual(parse_hhmm("26:00", max_std=47), 1560)
        with self.assertRaises(konfig.Meldung):
            parse_hhmm("26:00")


class U1RoutenStreng(unittest.TestCase):
    """PUT /api/tag und POST /api/stempel nehmen keine Kurzform an; Schreibschutz und Fehler ohne Echo."""

    @classmethod
    def setUpClass(cls):
        """Dienst mit leerer Datenbank in einem Wegwerf-Ordner."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def senden(self, methode, pfad, daten, kopf=None):
        """Anfrage mit JSON-Kopf (kopf ersetzt ihn) -> (Status, Text der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode(), headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_tag_mit_kurzform_400_ohne_echo(self):
        """Kommen „0830“ und Stunden „8,5“ (Schaltjahr 29.02.2028): 400, die Antwort nennt die Eingabe nicht, nichts gespeichert."""
        for feld, wert in (("kommen", "0830"), ("ho", "8,5"), ("pause", "1.5")):
            with self.subTest(feld=feld):
                tag = {"datum": "2028-02-29", "art": "", "kommen": "8:00", "gehen": "16:00", feld: wert}
                s, text = self.senden("PUT", "/api/tag", tag)
                self.assertEqual(s, 400, text)
                self.assertNotIn(wert, text)
                self.assertNotRegex(text, r"Traceback|File \"")
        self.assertEqual(self.db.tage(2028), [])

    def test_stempel_beginn_kurzform_400(self):
        """Kommen mit Beginn „8.30“: 400 ohne Echo, die Uhr läuft nicht."""
        s, text = self.senden("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": "8.30"})
        self.assertEqual(s, 400, text)
        self.assertNotIn("8.30", text)
        self.assertIsNone(self.db.stempel_lesen())

    def test_schreibschutz_attest(self):
        """(U6) Attest für eine Phase geht über PUT /api/tag: ohne JSON-Kopf 415, fremde Seite 403; Attest außerhalb 1970–2200 oder mit Markup 400 ohne Echo."""
        tag = {"datum": "2027-12-28", "art": "krank", "attest": "2028-01-07"}
        for kopf, soll in (({"Content-Type": "text/plain"}, 415), ({"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}, 403),
                           ({"Content-Type": "application/json", "Origin": "https://boese.example"}, 403)):
            with self.subTest(kopf=kopf):
                self.assertEqual(self.senden("PUT", "/api/tag", tag, kopf)[0], soll)
        for falsch in ("2201-01-01", "1969-12-31", "<b>x</b>", "07.01.2028"):
            with self.subTest(attest=falsch):
                s, text = self.senden("PUT", "/api/tag", {**tag, "attest": falsch})
                self.assertEqual(s, 400, text)
                self.assertNotIn(falsch, text)
        self.assertEqual(self.db.tage(2027), [])


# ---------------------------------------------------------------- (U22) Enter im Tagesblatt


@MIT_BROWSER
class U22Enter(unittest.TestCase):
    """Enter springt weiter, im letzten Feld speichert es; Strg+Enter speichert immer (Tage im März 2028)."""

    @classmethod
    def setUpClass(cls):
        """Misst die Phase enter einmal."""
        cls.m = messen("enter")

    def test_enter_im_ersten_feld_springt_weiter(self):
        """Fokus im ersten Feld, Enter: Fokus auf einem anderen Feld im Blatt, Blatt offen, nichts gespeichert."""
        w = self.m["weiter"]
        self.assertGreaterEqual(len(w["felder"]), 2, f"Kontrolle: Blatt hat mehrere Felder {w['felder']}")
        self.assertTrue(w["blattAuf"], "Blatt ging zu")
        self.assertIsNone(dienst().tag(ENTER_WEITER), "Enter im ersten Feld hat gespeichert")
        self.assertTrue(w["fokus"]["imBlatt"] and w["fokus"]["feld"], w["fokus"])
        self.assertNotEqual(w["fokus"]["id"], w["felder"][0], "Fokus blieb im ersten Feld")

    def test_enter_im_letzten_feld_speichert(self):
        """Stunden 08:00, Fokus im letzten Feld, Enter: der Tag ist gespeichert."""
        t = dienst().tag(ENTER_LETZTES)
        self.assertIsNotNone(t, f"nicht gespeichert, Felder {self.m['letztes']['felder']}")

    def test_strg_enter_speichert_im_ersten_feld(self):
        """Stunden 08:00, Fokus in den Stunden, Strg+Enter: gespeichert."""
        self.assertIsNotNone(dienst().tag(STRG_ENTER), "Strg+Enter hat nicht gespeichert")

    def test_enter_durch_vorbelegte_pause_bleibt_nach_regel(self):
        """Nacharbeit Runde 2: Kommen und Gehen getippt, dann Enter über Kommen, Gehen und Pause ohne Änderung: die Pause bleibt nach Regel
        (gespeichert würde pause "", der Hinweis sagt „nach Pausenregel“, nicht „selbst eingetragen“)."""
        p = self.m["pause"]
        self.assertTrue(p["vorbelegt"], "Kontrolle: Pause nach Regel vorbelegt")
        self.assertIn("e-pause", p["weg"][:2], f"Kontrolle: Enter führt durch die Pause {p['weg']}")
        self.assertEqual(p["eigen"], "", "vorbelegte Pause wurde zur Pause von Hand")
        self.assertIn("(nach Pausenregel)", p["kg"])


# ---------------------------------------------------------------- (U3) Nächster fehlender Tag


@MIT_BROWSER
class U3NaechsterTag(unittest.TestCase):
    """Drei Arbeitstage ohne Eintrag vor heute; das Blatt wird über den Link der Karte „Zu tun“ geöffnet."""

    @classmethod
    def setUpClass(cls):
        """Misst die Phase zutun einmal."""
        cls.m = messen("zutun")
        cls.fehlend = dienst().fehlend

    @staticmethod
    def knopf(schritt):
        """Text des Knopfs „Speichern und weiter …“ im Blatt oder None."""
        return next((k for k in schritt["knoepfe"] if KNOPF_NAECHSTER in k), None)

    def test_kontrolle(self):
        """Der Dienst lässt genau FEHLEN_ANZAHL Tage offen, die Startseite hat den Link, das Blatt geht auf."""
        self.assertEqual(len(self.fehlend), FEHLEN_ANZAHL, self.fehlend)
        self.assertTrue(self.m["link"], "Startseite ohne Link auf den ersten fehlenden Tag")
        self.assertTrue(self.m["blattAuf"])
        self.assertTrue(tag_im_text(self.fehlend[0], self.m["schritte"][0]["text"]), "Kontrolle: Blatt nennt seinen Tag")

    def test_knopf_mit_zahl_sinkt(self):
        """Erster und zweiter Tag: Knopf mit „(noch n)“, n sinkt um 1; der Knopf führt zum nächsten fehlenden Tag (Datum im Blatt)."""
        s = self.m["schritte"]
        self.assertGreaterEqual(len(s), 2, f"Knopf fehlt schon am ersten Tag: {s[0]['knoepfe'] if s else []}")
        zahlen = []
        for i in (0, 1):
            k = self.knopf(s[i])
            self.assertIsNotNone(k, f"Tag {i + 1}: kein Knopf in {s[i]['knoepfe']}")
            z = KNOPF_NOCH.search(k)
            self.assertIsNotNone(z, f"Knopf ohne „(noch n)“: {k!r}")
            zahlen.append(int(z.group(1)))
            self.assertTrue(s[i]["danach"]["blattAuf"], "Blatt ging nach dem Speichern zu")
            self.assertTrue(tag_im_text(self.fehlend[i + 1], s[i]["danach"]["text"]), "Blatt zeigt nicht den nächsten fehlenden Tag")
        self.assertEqual(zahlen[0] - zahlen[1], 1, zahlen)
        for iso in self.fehlend[:2]:
            self.assertIsNotNone(dienst().tag(iso), f"{iso} nicht gespeichert")

    def test_letzter_tag_ohne_knopf(self):
        """Am letzten Tag aus „Zu tun“ führt der Knopf nur noch zum Tag, den „Gehen vergessen“ meldet: Das Blatt bietet seit 16.12.2026 jeden
        Tag ohne Eintrag an (GET /api/zutun/fehlend), die Karte nennt ihn nicht. Ohne solchen Tag gibt es den Knopf nicht mehr."""
        s = self.m["schritte"]
        self.assertEqual(len(s), FEHLEN_ANZAHL, f"Schritte {[x['knoepfe'] for x in s]}")
        erwartet = f"{KNOPF_NAECHSTER} (noch 1)" if dienst().vergessen else None
        self.assertEqual(self.knopf(s[-1]), erwartet, s[-1]["knoepfe"])

    def test_fehler_bleibt_im_blatt(self):
        """Zweiter Tag mit Stunden „25:99“: Blatt bleibt beim selben Tag, Eingabe bleibt, Meldung sichtbar."""
        s = self.m["schritte"]
        self.assertGreaterEqual(len(s), 2, "zweiter Tag nicht erreicht")
        n = s[1].get("nachFehler")
        self.assertTrue(s[1].get("geklicktFalsch"), "kein Knopf zum Weiterspringen am zweiten Tag")
        self.assertTrue(n["blattAuf"], "Blatt ging trotz Fehler zu")
        self.assertTrue(tag_im_text(self.fehlend[1], n["text"]), "Blatt sprang trotz Fehler weiter")
        self.assertEqual(n["wert"], "25:99", "Eingabe ging verloren")
        self.assertTrue(n["meldungen"], "keine Meldung")


# ---------------------------------------------------------------- (U6) Attest-Datum je Phase


@MIT_BROWSER
class U6AttestBlatt(unittest.TestCase):
    """Seite Krank 2028: Phase 28.12.2027 bis 05.01.2028 ohne Attest; Knopf, Blatt mit einem Datum, gespeichert für alle Tage beider Jahre."""

    @classmethod
    def setUpClass(cls):
        """Misst die Phase attest einmal."""
        cls.m = messen("attest")

    def test_knopf_oeffnet_blatt_mit_einem_datum(self):
        """Knopf da (nicht nur in der Warnkarte), Blatt geht auf, genau ein Feld (Datum)."""
        self.assertTrue(self.m["phaseDa"], "Kontrolle: Seite Krank 2028 zeigt die Phase nicht")
        self.assertGreaterEqual(self.m["knoepfe"], 1, "kein Knopf „Attest-Datum eintragen“")
        self.assertTrue(self.m["blattAuf"], "Blatt geht nicht auf")
        self.assertEqual(len(self.m["felder"]), 1, self.m["felder"])
        self.assertTrue(self.m["gesetzt"], "kein Datumsfeld")

    def test_attest_fuer_alle_tage_der_phase(self):
        """Nach dem Speichern tragen alle 6 Tage (auch im Vorjahr) das Datum und zählen als Krank mit Attest."""
        for iso in ATTEST_PHASE:
            with self.subTest(tag=iso):
                t = dienst().tag(iso)
                self.assertEqual((t.art, t.attest), ("krank_attest", ATTEST_DATUM))
        self.assertFalse(self.m.get("danachBlattAuf", True), "Blatt blieb nach dem Speichern offen")


PHASE_FEHLT = {"von": "2026-11-02", "bis": "2026-11-06", "von_text": "02.11.2026", "bis_text": "06.11.2026", "tage": 5, "im_dienst": 0, "status": "fehlt",
               "attest": "", "notiz": "", "tage_liste": [{"wt": w, "datum": f"0{n}.11.", "zaehlt": True, "dienst": False} for w, n in zip("Mo Di Mi Do Fr".split(), range(2, 7))]}
PHASE_OHNE = {**PHASE_FEHLT, "von": "2026-10-12", "bis": "2026-10-13", "von_text": "12.10.2026", "bis_text": "13.10.2026", "tage": 2, "status": "ohne",
              "tage_liste": [{"wt": "Mo", "datum": "12.10.", "zaehlt": True, "dienst": False}, {"wt": "Di", "datum": "13.10.", "zaehlt": True, "dienst": False}]}
PHASE_ATTEST = {**PHASE_OHNE, "von": "2026-09-07", "bis": "2026-09-08", "von_text": "07.09.2026", "bis_text": "08.09.2026", "status": "attest", "attest": "09.09.2026",
                "tage_liste": [{"wt": "Mo", "datum": "07.09.", "zaehlt": True, "dienst": False}, {"wt": "Di", "datum": "08.09.", "zaehlt": True, "dienst": False}]}
PHASE_DIENST = {**PHASE_OHNE, "von": "2026-08-04", "bis": "2026-08-04", "von_text": "04.08.2026", "bis_text": "04.08.2026", "tage": 0, "im_dienst": 1, "status": "dienst",
                "tage_liste": [{"wt": "Di", "datum": "04.08.", "zaehlt": False, "dienst": True}]}
PHASEN = [PHASE_FEHLT, PHASE_OHNE, PHASE_ATTEST, PHASE_DIENST]     # neueste zuerst, wie bericht.krank


class _Verschachtelung(html.parser.HTMLParser):
    """Merkt, ob ein Knopf oder Link in einem Link steckt (ungültiges HTML, Screenreader und Tippen treffen dann das Falsche)."""

    def __init__(self):
        """Leerer Stapel offener Links."""
        super().__init__()
        self.in_link, self.fund = 0, []

    def handle_starttag(self, tag, attrs):
        """Zählt offene <a>; ein <button> oder <a> darin wird gemerkt."""
        if tag in ("a", "button") and self.in_link:
            self.fund.append(tag)
        if tag == "a":
            self.in_link += 1

    def handle_endtag(self, tag):
        """Schließt einen Link."""
        if tag == "a" and self.in_link:
            self.in_link -= 1


@MIT_NODE
class U6SeiteKrank(unittest.TestCase):
    """Seite Krank mit erfundener Antwort: Knopf nur bei „Attest fehlt“ und „ohne Attest“, Warnkarte verlinkt die betroffene Phase."""

    @classmethod
    def setUpClass(cls):
        """Zeichnet die Seite einmal."""
        antwort = krank_antwort(kranktage=9, attest=2, ohne_attest=7, im_dienst=1, attest_fehlt=2, phasen=PHASEN)
        cls.html = seite_node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": antwort})

    def abschnitt(self, phase) -> str:
        """HTML ab dem Zeitraum der Phase bis zum Zeitraum der nächsten (oder bis zum Ende der Phasen-Karte)."""
        def stelle(p):
            """Position des Zeitraums der Phase im HTML."""
            return self.html.index(f"{p['von_text'][:6]}–{p['bis_text']}" if p["von"] != p["bis"] else p["von_text"])
        ab = stelle(phase)
        rest = [stelle(p) for p in PHASEN if stelle(p) > ab]
        return self.html[ab:min(rest) if rest else len(self.html)]

    def test_knopf_bei_fehlt_und_ohne(self):
        """„Attest fehlt“ und „ohne Attest“: ein Knopf „Attest-Datum eintragen“; „Attest abgegeben“ und „Krank im Dienst“: keiner."""
        knopf = re.compile(r"<button\b[^>]*>(?:(?!</button>).)*" + KNOPF_ATTEST, re.S)
        for p, soll in ((PHASE_FEHLT, True), (PHASE_OHNE, True), (PHASE_ATTEST, False), (PHASE_DIENST, False)):
            with self.subTest(status=p["status"]):
                self.assertEqual(bool(knopf.search(self.abschnitt(p))), soll)

    def test_kein_knopf_in_einem_link(self):
        """Kein <button> und kein <a> in einem <a> (die Phasen-Karte ist heute selbst ein Link)."""
        p = _Verschachtelung()
        p.feed(self.html)
        self.assertEqual(p.fund, [])

    def test_warnkarte_verlinkt_die_betroffene_phase(self):
        """Die Warnkarte hat einen Link oder Knopf, der die Phase mit „Attest fehlt“ (02.11.–06.11.) bezeichnet: Datum oder Anker auf ihr Element."""
        ab = self.html.index("ohne Attest nach")
        warn = self.html[self.html.rfind("<div", 0, ab):self.html.index("Krankheitsphasen")]
        self.assertRegex(warn, r"<(a|button)\b", "Warnkarte ohne Link oder Knopf")
        werte = re.findall(r'(?:href|data-[\w-]+|aria-controls)="([^"]*)"', warn)
        anker = [w[1:] for w in werte if w.startswith("#") and not w.startswith("#/")]
        ab = self.html.index(self.abschnitt(PHASE_FEHLT))
        von, bis_ = self.html.index("Krankheitsphasen"), ab + len(self.abschnitt(PHASE_FEHLT))     # die Phase steht als erste in der Karte (neueste zuerst)
        treffer = any(PHASE_FEHLT["von"] in w or "02.11." in w for w in werte) or any(von <= self.html.find(f'id="{a}"') < bis_ for a in anker)
        self.assertTrue(treffer, f"Warnkarte verweist nicht auf die Phase 02.11.–06.11.: {werte}")


# ---------------------------------------------------------------- (U6) Kern: Attest gilt für die ganze Phase


class U6AttestPhase(unittest.TestCase):
    """Der vorhandene Speicherweg je Tag (routen_zeiten.tag_speichern) setzt das Attest für alle Tage der Phase; Grenzfälle der Phase."""

    def setUp(self):
        """Regeln ab Werk (Bayern, Heiligabend und Silvester frei) und eine leere Wegwerf-Datenbank."""
        self.db = vorlage.standard_db(self)

    def krank(self, *tage, art="krank"):
        """Speichert die Tage als Krank."""
        for iso in tage:
            rz.tag_speichern(self.db, {"datum": iso, "art": art})

    def attest(self, iso, datum):
        """Speichert das Attest an einem Tag der Phase wie das Tagesblatt."""
        rz.tag_speichern(self.db, {"datum": iso, "art": "krank_attest", "attest": datum})

    def stand(self, *tage):
        """[(Art, Attest)] der Tage."""
        alle = {t.datum.isoformat(): t for j in {int(i[:4]) for i in tage} for t in self.db.tage(j)}
        return [(alle[i].art, alle[i].attest) for i in tage]

    def test_jahreswechsel(self):
        """Phase Di 28.12.2027 bis Mi 05.01.2028 (Silvester frei, Neujahr Samstag): Attest am letzten Tag gilt auch im Vorjahr; Status in beiden Jahren „attest“."""
        self.krank(*ATTEST_PHASE)
        self.attest(ATTEST_PHASE[-1], ATTEST_DATUM)
        self.assertEqual(self.stand(*ATTEST_PHASE), [("krank_attest", ATTEST_DATUM)] * len(ATTEST_PHASE))
        for j in (2027, 2028):
            with self.subTest(jahr=j):
                k = bericht.krank(self.db, j, heute=date(2028, 3, 1))
                self.assertEqual([p["status"] for p in k["phasen"]], ["attest"])
                self.assertEqual(k["attest_fehlt"], 0)

    def test_schaltjahr(self):
        """Mo 28.02. bis Mi 01.03.2028 über den 29.02.: Attest am ersten Tag gilt für alle drei."""
        tage = ("2028-02-28", "2028-02-29", "2028-03-01")
        self.krank(*tage)
        self.attest(tage[0], "2028-03-02")
        self.assertEqual(self.stand(*tage), [("krank_attest", "2028-03-02")] * 3)

    def test_feiertage_trennen_nicht(self):
        """Do 22.04.2038, Karfreitag, Wochenende, Ostermontag, Di 27.04.2038: eine Phase, Attest gilt für beide Tage."""
        self.krank("2038-04-22", "2038-04-27")
        self.attest("2038-04-27", "2038-04-28")
        self.assertEqual(self.stand("2038-04-22", "2038-04-27"), [("krank_attest", "2038-04-28")] * 2)

    def test_teilzeit_freier_freitag_trennt_nicht(self):
        """Teilzeit Mo–Do 2038: Do 15.04. und Mo 19.04. sind eine Phase."""
        self.db.abschnitt_speichern(Abschnitt(date(2038, 1, 1), date(2038, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.krank("2038-04-15", "2038-04-19")
        self.attest("2038-04-19", "2038-04-20")
        self.assertEqual(self.stand("2038-04-15", "2038-04-19"), [("krank_attest", "2038-04-20")] * 2)

    def test_elternzeit_trennt(self):
        """Elternzeit 0 h Mo 03.05. bis Fr 07.05.2038 liegt zwischen Fr 30.04. und Mo 10.05.: zwei Phasen, das Attest bleibt in seiner."""
        self.db.abschnitt_speichern(Abschnitt(date(2038, 5, 3), date(2038, 5, 7), 0.0, "elternzeit", ""))
        self.krank("2038-04-30", "2038-05-10")
        self.attest("2038-05-10", "2038-05-11")
        self.assertEqual(self.stand("2038-04-30", "2038-05-10"), [("krank", ""), ("krank_attest", "2038-05-11")])

    def test_mit_attest_ohne_datum_gilt_als_attest(self):
        """Vier Tage „Krank mit Attest“ ohne Datum (Mo 28.02. bis Do 02.03.2028, laufend): Status „attest“, nichts fehlt, also kein Knopf nötig."""
        self.krank("2028-02-28", "2028-02-29", "2028-03-01", "2028-03-02", art="krank_attest")
        k = bericht.krank(self.db, 2028, heute=date(2028, 3, 2))
        self.assertEqual([p["status"] for p in k["phasen"]], ["attest"])
        self.assertEqual(k["attest_fehlt"], 0)

    def test_attest_datum_ausserhalb_abgelehnt(self):
        """Attest 2201-01-01 und 1969-12-31: Fehler, die Phase bleibt ohne Attest."""
        self.krank("2028-02-28")
        for falsch in ("2201-01-01", "1969-12-31"):
            with self.subTest(attest=falsch), self.assertRaises(Fehler):
                self.attest("2028-02-28", falsch)
        self.assertEqual(self.stand("2028-02-28"), [("krank", "")])


# ---------------------------------------------------------------- (U3) Kern: fehlende Tage in Folge


class U3FehlendeTage(unittest.TestCase):
    """zutun.fehlende_tage liefert die Reihenfolge, der „nächster fehlender Tag“ folgt; Grenzfälle Jahreswechsel, Schaltjahr, Teilzeit, Elternzeit."""

    def setUp(self):
        """Regeln ab Werk und eine leere Wegwerf-Datenbank."""
        self.db = vorlage.standard_db(self)

    def tag(self, iso):
        """Speichert 8 Stunden Homeoffice am Tag."""
        rz.tag_speichern(self.db, {"datum": iso, "art": "", "ho": "8:00"})

    def offen_lassen(self, erster, heute, offen):
        """Erster Eintrag am Tag erster, dann alle fehlenden Tage bis gestern gefüllt außer offen; Rückgabe: fehlende Tage (ISO)."""
        self.tag(erster)
        for d in zutun.fehlende_tage(self.db, heute):
            if d.isoformat() not in offen:
                self.tag(d.isoformat())
        return [d.isoformat() for d in zutun.fehlende_tage(self.db, heute)]

    def test_jahreswechsel_ohne_feiertage_in_folge(self):
        """Heute Mi 05.01.2028: offen Do 30.12.2027, Mo 03.01., Di 04.01.2028; Heiligabend, Silvester und Neujahr nie fehlend; nach dem ersten bleibt der Rest."""
        offen = ["2027-12-30", "2028-01-03", "2028-01-04"]
        heute = date(2028, 1, 5)
        self.tag("2027-12-20")
        alle = [d.isoformat() for d in zutun.fehlende_tage(self.db, heute)]
        for frei in ("2027-12-24", "2027-12-25", "2027-12-26", "2027-12-31", "2028-01-01"):
            self.assertNotIn(frei, alle)
        self.assertEqual(self.offen_lassen("2027-12-20", heute, offen), offen)
        self.tag(offen[0])
        self.assertEqual([d.isoformat() for d in zutun.fehlende_tage(self.db, heute)], offen[1:])

    def test_schaltjahr(self):
        """Heute Do 02.03.2028: Di 29.02. fehlt und kommt in Folge vor Mi 01.03."""
        self.assertEqual(self.offen_lassen("2028-02-21", date(2028, 3, 2), ["2028-02-29", "2028-03-01"]), ["2028-02-29", "2028-03-01"])

    def test_teilzeit_und_elternzeit_nie_fehlend(self):
        """Teilzeit Mo–Do im April 2038 (Freitage nie fehlend), Elternzeit 0 h ab 03.05.2038 (keine Arbeitstage)."""
        self.db.abschnitt_speichern(Abschnitt(date(2038, 4, 1), date(2038, 4, 30), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.db.abschnitt_speichern(Abschnitt(date(2038, 5, 1), date(2038, 5, 31), 0.0, "elternzeit", ""))
        self.tag("2038-04-12")
        fehlend = [d.isoformat() for d in zutun.fehlende_tage(self.db, date(2038, 5, 8))]
        self.assertNotIn("2038-04-16", fehlend)
        self.assertNotIn("2038-04-30", fehlend)
        self.assertFalse([d for d in fehlend if d >= "2038-05-01"], fehlend)
        self.assertIn("2038-04-13", fehlend)

    def test_null_minuten_zaehlt_als_eingetragen_nicht(self):
        """Ein Tag mit 0:00 Stunden und ohne Art ist kein Eintrag (zählt weiter als fehlend), die Art Krank schon."""
        self.tag("2028-03-06")
        rz.tag_speichern(self.db, {"datum": "2028-03-07", "art": "", "ho": "0:00"})
        rz.tag_speichern(self.db, {"datum": "2028-03-08", "art": "krank"})
        fehlend = [d.isoformat() for d in zutun.fehlende_tage(self.db, date(2028, 3, 9))]
        self.assertIn("2028-03-07", fehlend)
        self.assertNotIn("2028-03-08", fehlend)


if __name__ == "__main__":
    unittest.main()
