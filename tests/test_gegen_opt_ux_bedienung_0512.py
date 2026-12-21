# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zum Auftrag des Entwicklers vom 05.12.2026, UX-Prüfung Punkte 5, 6, 12 und 13; geschrieben nur aus Auftrag und Prüfbericht,
ohne den Code des bauenden Zweigs.

(5)  Schalter: Trefferfläche mindestens 44 px (die sichtbare Größe darf bleiben), die ganze Zeile ist antippbar (Text schaltet), role=switch,
     aria-checked (falls gesetzt) stimmt, Tastatur (Leertaste) schaltet; ein Tipp schaltet genau einmal. Zentral: jeder sichtbare Schalter auf
     mehreren Seiten und im Tagesblatt.
(6)  Fehler im Tagesblatt: Das fehlerhafte Feld trägt aria-invalid und aria-describedby auf die Meldung, die Meldung nennt das Feld oder steht
     daran, der Fokus steht im ersten fehlerhaften Feld, die Eingabe bleibt, die Meldung enthält die Eingabe nicht. Gültige Grenzwerte
     (00:00, Gehen nach Mitternacht) bleiben ohne Fehler.
(12) Kopf-Symbole: feste Reihenfolge Hilfe, Lupe, Sync, Hell/Dunkel, Heute, Menü und feste Plätze: Jedes Symbol steht auf jeder Seite, auf der
     es sichtbar ist, an derselben Stelle (gilt für beide erlaubten Lösungen: Platz bleibt frei oder die anderen behalten ihre Plätze).
(13) Hell/Dunkel ab Werk „Automatisch“ (folgt dem System); eine gespeicherte Wahl bleibt. Startbilder, Ladeseiten, Android-Thema und Hilfe passen.

Technik: Ein echter Dienst (server.erstellen) in einem Wegwerf-Ordner mit erfundenen Tagen liefert die echte App aus; ein Treiber in node steuert
Chrome ohne Fenster über das DevTools-Protokoll (echte Mausklicks und Tasten, Farbschema des Systems emuliert). Chrome löst keinen Namen auf,
nichts verlässt den Rechner. Ein Lauf für alle Fälle (lru_cache), jede Phase meldet einen Kontrollwert, damit Rot einen fehlenden Wunsch
anzeigt und keinen kaputten Prüfaufbau. Diese Tests dürfen rot sein, solange das Bauteam fehlt."""
import functools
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
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app")]
import server  # noqa: E402
from daten import konfig  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402
from webtext import WEB, lesen  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402

NODE = shutil.which("node")
MIT_BROWSER = unittest.skipUnless(BROWSER and NODE, "Chrome/Edge oder node fehlt")
MIT_NODE = unittest.skipUnless(NODE, "node fehlt")
WURZEL = os.path.join(WEB, "..", "..")
MIN_TIPP = 44                                       # px, Touch-Fläche (CLAUDE.md, Design und Bedienung)
HALB_TIPP = MIN_TIPP // 2 - 1                       # Abstand der Prüfpunkte von der Mitte des Schalters (44-px-Quadrat, 1 px innen)
TOLERANZ = 1                                        # px
LAUF_MAX_S = 900                                    # Sekunden für den ganzen Chrome-Lauf
HANDY, HANDY_SCHMAL, RECHNER = 390, 375, 1280        # Prüfbreiten (CLAUDE.md)
HOEHE = 844

# (12) feste Reihenfolge laut Auftrag 29.11.2026 und 05.12.2026 (Ids aus index.html)
KOPF_FOLGE = ["titel-hilfe", "suche-knopf", "sync-symbol", "farb-knopf", "zu-heute", "menue"]
KOPF_SEITEN = ["#/start", "#/monat/2028/2", "#/jahr", "#/urlaub", "#/einstellungen", "#/einstellungen/aussehen", "#/export", "#/hilfe"]

# (5) Seiten mit Schaltern; auf KLICK_SEITEN wird auch getippt (nur Schalter, die nichts an den Dienst senden oder nur den Wegwerf-Dienst ändern)
SCHALTER_SEITEN = ["#/einstellungen/aussehen", "#/einstellungen/arbeitszeit", "#/einstellungen/module", "#/monatsnachweis", "#/export"]
KLICK_SEITEN = ["#/einstellungen/aussehen", "#/einstellungen/arbeitszeit"]
FREIGABE_TAG = "2028-02-16"                         # Mi, 10:00 Homeoffice: Zeile „Über 10 Stunden freigegeben“ (#e-frei) ist sichtbar
MIN_SCHALTER_AUSSEHEN = 2                           # Kontrolle: „Tastenkürzel“ und „Neu in dieser Version“ stehen immer auf Aussehen

# (6) Fälle im Tagesblatt: datum, schritte (feld, speichern, messen), erwartet = erstes fehlerhaftes Feld (None: gültig)
FEHLER_FAELLE = {
    "nur-ho": {"datum": "2028-02-29", "erwartet": "e-ho", "eingaben": {"e-ho": "25:99"}},                          # Schaltjahr
    "nur-buero": {"datum": "2026-12-31", "erwartet": "e-dst", "eingaben": {"e-dst": "24:60"}},                     # Silvester, Jahreswechsel
    "beide": {"datum": "2027-01-01", "erwartet": "e-ho", "eingaben": {"e-ho": "25:99", "e-dst": "99:99"}},       # Neujahr (Feiertag)
    "kommen-zu": {"datum": "2030-03-12", "erwartet": "e-kommen", "eingaben": {"e-kommen": "7:7:7", "e-gehen": "16:00"}},   # Teilzeit, Aufklapper zu
    "gehen-falsch": {"datum": "2030-04-09", "erwartet": "e-gehen", "eingaben": {"e-kommen": "22:00", "e-gehen": "99:00"}},  # Elternzeit
    "null-minuten": {"datum": "2028-03-01", "erwartet": None, "eingaben": {"e-ho": "00:00"}},
    "mitternacht": {"datum": "2028-02-15", "erwartet": None, "eingaben": {"e-kommen": "18:00", "e-gehen": "26:00"}},
}
KORREKTUR = {"datum": "2028-02-28", "feld": "e-ho", "falsch": "25:99", "richtig": "08:00"}
TAG_FELDER = ["e-ho", "e-dst", "e-kommen", "e-gehen", "e-pause", "e-notiz"]
NAEHE_PX = 64                                       # „am Feld“: Meldung beginnt höchstens so weit unter dem Feld (Prüfbericht: heute rund 200 px)

# (13)
SYSTEME = ["light", "dark"]
WAHLEN = ["", "hell", "dunkel", "auto"]             # "" = nichts gespeichert
HELL_SCHWELLE = 0.5                                 # relative Leuchtdichte des Seitengrunds: darüber hell
STARTBILD = re.compile(r'<link rel="apple-touch-startup-image" media="([^"]+)" href="([^"]+)">')


class Dienst:
    """Echter Dienst in einem Wegwerf-Ordner mit Abschnitten (Teilzeit, Elternzeit) und dem Tag für die Freigabe-Zeile; nur erfundene Daten."""

    def __init__(self):
        """Startet den Dienst auf einem freien Anschluss von 127.0.0.1, erlaubt Stempeln über Mitternacht und legt die Testdaten an."""
        konfig.zuruecksetzen()
        self.ordner = tempfile.mkdtemp(prefix="gegen-ux-0512-")
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        konfig.setzen({"stempel_mitternacht": True})          # Gehen 26:00 ist dann gültig (Fall „mitternacht“)
        self.db.abschnitt_speichern(Abschnitt(date(2030, 3, 1), date(2030, 3, 31), 20, "teilzeit"))
        self.db.abschnitt_speichern(Abschnitt(date(2030, 4, 1), date(2030, 4, 30), 0, "elternzeit"))
        s, inhalt = self.senden("PUT", "/api/tag", {"datum": FREIGABE_TAG, "art": "", "ho": "10:00"})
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


def setUpModule():
    """Ein Dienst für alle Klassen dieser Datei."""
    global _dienst
    _dienst = Dienst()


def tearDownModule():
    """Dienst anhalten."""
    if _dienst:
        _dienst.beenden()


# ---------------------------------------------------------------- Treiber (node, DevTools-Protokoll)

TREIBER = r"""// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Treiber für tests/test_gegen_opt_ux_bedienung_0512.py: steuert Chrome ohne Fenster gegen den Wegwerf-Dienst und misst Kopf-Symbole, Farbmodus,
// Schalter und Fehler im Tagesblatt. Aufruf: node treiber.mjs <Chrome> <Adresse> <Auftrag.json>; Ausgabe: eine Zeile JSON.
import {spawn} from "node:child_process";
import {mkdtempSync, readFileSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const [CHROME, BASIS, AUFTRAG_DATEI] = process.argv.slice(2);
const A = JSON.parse(readFileSync(AUFTRAG_DATEI, "utf-8"));
const warte = ms => new Promise(r => setTimeout(r, ms));
const ANFRAGE_STILL = 200;                                            // ms ohne Anfrage, ab denen die Seite als still gilt (ruhe)
// Warte-Anfragen des Sofort-Syncs (api/stand/warten, Ablage/warten) bleiben bis 25 s offen und zählen nicht als offene Anfrage, sonst wird die Seite nie still
const WARTE_ANFRAGE = /\/warten(\?|$)/;
const PROFIL = mkdtempSync(join(tmpdir(), "pruef-ux-0512-"));
const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${PROFIL}`, "--no-first-run", "--no-default-browser-check",
  "--disable-gpu", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "about:blank"], {stdio: "ignore"});
let ws, nr = 0, seite, laden = 0;
const offen = new Map();

// CDP-Befehl an die Seite (flatten); 60 s Frist, damit ein abgestürzter Browser gemeldet wird statt zu hängen.
const cdp = (method, params = {}, sitzung = seite) => new Promise((ok, nein) => {
  const id = ++nr, zeit = setTimeout(() => { offen.delete(id); nein(new Error("Chrome antwortet nicht: " + method)); }, 60000);
  offen.set(id, {ok: w => { clearTimeout(zeit); ok(w); }, nein: f => { clearTimeout(zeit); nein(f); }});
  ws.send(JSON.stringify({id, method, params, ...(sitzung ? {sessionId: sitzung} : {})}));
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
// Fenstergröße (Medienabfragen wie am Gerät).
const groesse = (b, h) => cdp("Emulation.setDeviceMetricsOverride", {width: b, height: h, deviceScaleFactor: 1, mobile: false});
// Farbschema des Systems (light, dark).
const system = w => cdp("Emulation.setEmulatedMedia", {features: [{name: "prefers-color-scheme", value: w}]});
// Echter Mausklick an (x, y).
async function klick(x, y) {
  await cdp("Input.dispatchMouseEvent", {type: "mouseMoved", x, y});
  await cdp("Input.dispatchMouseEvent", {type: "mousePressed", x, y, button: "left", clickCount: 1});
  await cdp("Input.dispatchMouseEvent", {type: "mouseReleased", x, y, button: "left", clickCount: 1});
  await ruhe();
}
// Wartet, bis ein Neuzeichnen nach einer Änderung (etwa Feiertage speichern) fertig ist: keine Anfrage der Seite mehr offen (__ux.offen, sonst
// zeichnete ein spätes Speichern unter Last die Seite erst nach dem Fokus oder der Leertaste neu) und die Seite steht.
const OHNE_ANFRAGE = `${BEREIT} && (!window.__ux || window.__ux.still())`;
async function ruhe() { await warte(300); await bis(OHNE_ANFRAGE, 10000); await warte(300); }
// Echte Leertaste.
async function leertaste() {
  await cdp("Input.dispatchKeyEvent", {type: "keyDown", key: " ", code: "Space", windowsVirtualKeyCode: 32, text: " "});
  await cdp("Input.dispatchKeyEvent", {type: "keyUp", key: " ", code: "Space", windowsVirtualKeyCode: 32});
  await ruhe();
}

// ---- Hilfen in der Seite (einmal je Seite eingesetzt)
const HILFEN = `(() => {
  const sichtbar = e => { if (!e || e.closest("[hidden]")) return false; const s = getComputedStyle(e), b = e.getBoundingClientRect();
    return s.display !== "none" && s.visibility !== "hidden" && b.width > 0 && b.height > 0; };
  const eck = e => { const b = e.getBoundingClientRect(); return {l: b.left, t: b.top, r: b.right, b: b.bottom, w: b.width, h: b.height}; };
  // Schalter: role=switch oder Checkbox mit eigenem Aussehen (appearance:none); einfache Haken (Arbeitstage, Planen) zählen nicht.
  const schalter = () => [...document.querySelectorAll("input[type=checkbox]")].filter(e => sichtbar(e) && (e.getAttribute("role") === "switch" || getComputedStyle(e).appearance === "none"));
  const kennung = e => e.id || e.getAttribute("aria-label") || (e.labels && e.labels[0] ? e.labels[0].textContent.trim() : "") || e.dataset.kachel || "";
  const trifft = (e, x, y) => { const t = document.elementFromPoint(x, y); if (!t) return false; if (t === e) return true; const l = t.closest("label"); return !!l && l.control === e; };
  // Mitte der ersten Textzeile der Zeile um den Schalter (nicht im Schalter selbst).
  const textPunkt = e => { const zeile = e.closest(".zeile, label") || e.parentElement, gang = document.createTreeWalker(zeile, NodeFilter.SHOW_TEXT);
    for (let n = gang.nextNode(); n; n = gang.nextNode()) { if (!n.data.trim() || e.contains(n)) continue; const r = document.createRange(); r.selectNodeContents(n);
      const q = r.getClientRects()[0]; if (q && q.width > 0) return {x: q.left + Math.min(q.width, 40) / 2, y: q.top + q.height / 2}; }
    return null; };
  // Erreicht ein Klick auf den Text den Schalter (Label oder Verknüpfung per Skript)? Der Klick am Schalter wird abgefangen und verworfen,
  // es kippt nichts und es feuert kein change; ein gesperrter Schalter wird dafür kurz freigegeben.
  const textErreicht = (e, p) => { const t = document.elementFromPoint(p.x, p.y); if (!t) return false; if (t === e) return true;
    let erreicht = false; const fang = ev => { erreicht = true; ev.preventDefault(); }, gesperrt = e.disabled;
    e.disabled = false; e.addEventListener("click", fang, true);
    try { t.click(); } finally { e.removeEventListener("click", fang, true); e.disabled = gesperrt; }
    return erreicht; };
  // Offene Anfragen der Seite zählen (ruhe wartet darauf): Speichern und Neuzeichnen laufen über fetch. Still erst ANFRAGE_STILL ms nach der letzten,
  // sonst träfe die Abfrage die Lücke zwischen dem Speichern und den Anfragen des Neuzeichnens.
  let offen = 0, zuletzt = 0; const holen = window.fetch, merken = () => { zuletzt = performance.now(); };
  window.fetch = (...a) => { if (${WARTE_ANFRAGE}.test(String(a[0]))) return holen(...a); offen++; merken(); return holen(...a).finally(() => { offen--; merken(); }); };
  const still = () => offen === 0 && performance.now() - zuletzt > ${ANFRAGE_STILL};
  window.__ux = {sichtbar, eck, schalter, kennung, trifft, textPunkt, textErreicht, aend: [], still};
  document.addEventListener("change", ev => window.__ux.aend.push(kennung(ev.target)), true);
})()`;

// ---- (12) Kopf-Symbole
async function kopf() {
  const aus = {};
  for (const breite of A.kopf.breiten) {
    await groesse(breite, A.hoehe);
    for (const hash of A.kopf.seiten) {
      await oeffnen(hash); await js(HILFEN); await js("scrollTo(0, 0)"); await warte(150);
      aus[`${breite} ${hash}`] = await js(`({seite: document.body.dataset.seite, design: document.body.dataset.design,
        symbole: Object.fromEntries(${JSON.stringify(A.kopf.ids)}.map(id => { const e = document.getElementById(id); return [id, __ux.sichtbar(e) ? __ux.eck(e) : null]; }))})`);
    }
  }
  return aus;
}

// ---- (13) Farbmodus ohne und mit gespeicherter Wahl, vor und nach einem Tipp auf Hell/Dunkel
const FARBE_MESSEN = `(() => { const p = document.createElement("div"); p.style.background = "var(--bg)"; document.body.append(p);
  const [r, g, b] = getComputedStyle(p).backgroundColor.match(/[\\d.]+/g).map(Number).map(v => v / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  p.remove(); const m = document.querySelector("meta[name=theme-color]"), k = document.getElementById("farb-knopf");
  return {leucht: 0.2126 * r + 0.7152 * g + 0.0722 * b, theme: document.documentElement.getAttribute("data-theme"), meta: m ? m.content : null,
    knopf: k ? k.getAttribute("aria-label") : null}; })()`;
async function farbe() {
  const aus = [];
  await groesse(A.breite, A.hoehe);
  for (const sys of A.farbe.systeme) for (const wahl of A.farbe.wahlen) {
    await system(sys);
    await oeffnen("#/start");
    await js(`localStorage.clear(); ${wahl ? `speicher.s("ho_farbe", ${JSON.stringify(wahl)});` : ""}`);
    await oeffnen("#/start");
    const vorher = await js(FARBE_MESSEN);
    await js(`document.getElementById("farb-knopf").click()`); await warte(400);
    aus.push({system: sys, wahl, vorher, nachTipp: await js(FARBE_MESSEN)});
  }
  await system("light");
  await js("localStorage.clear()");
  return aus;
}

// ---- (5) Schalter: messen, auf KLICK_SEITEN auch Text tippen, Schalter tippen und Leertaste
async function schalterMessen(klicken) {
  await js(HILFEN);
  const anzahl = await js("__ux.schalter().length"), liste = [];
  for (let i = 0; i < anzahl; i++) {
    const m = await js(`(() => { const e = __ux.schalter()[${i}]; e.scrollIntoView({block: "center"}); const b = e.getBoundingClientRect(), cx = b.left + b.width / 2, cy = b.top + b.height / 2, d = ${A.halb};
      const punkte = [[cx - d, cy - d], [cx, cy - d], [cx + d, cy - d], [cx - d, cy], [cx + d, cy], [cx - d, cy + d], [cx, cy + d], [cx + d, cy + d]];
      const tp = __ux.textPunkt(e);
      return {kennung: __ux.kennung(e), role: e.getAttribute("role"), ariaChecked: e.getAttribute("aria-checked"), checked: e.checked, disabled: e.disabled,
        nativ: e.tagName === "INPUT" && e.type === "checkbox", tab: e.tabIndex, nurSchalter: !!e.closest(".zeile.nur-schalter"), w: b.width, h: b.height, mitte: [cx, cy],
        fehlpunkte: punkte.filter(([x, y]) => !__ux.trifft(e, x, y)).length, textPunkt: tp, textTrifft: tp ? __ux.textErreicht(e, tp) : null}; })()`);
    if (klicken && !m.disabled && m.textPunkt) {
      const zustand = () => js(`(() => { const e = __ux.schalter()[${i}]; return {checked: e.checked, ariaChecked: e.getAttribute("aria-checked"),
        aend: __ux.aend.filter(k => k === ${JSON.stringify(m.kennung)}).length, fokus: document.activeElement === e}; })()`);
      await js("__ux.aend.length = 0");
      await klick(m.textPunkt.x, m.textPunkt.y); m.nachText = await zustand();
      const p = await js(`(() => { const e = __ux.schalter()[${i}]; e.scrollIntoView({block: "center"}); const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; })()`);
      await klick(p[0], p[1]); m.nachSchalter = await zustand();
      m.fokusVorTaste = await js(`(() => { const e = __ux.schalter()[${i}]; e.focus(); return document.activeElement === e; })()`);
      await leertaste(); m.nachTaste = await zustand();
      await leertaste();
      // Anfangswert wiederherstellen (heute schaltet der Text nicht: drei statt vier Wechsel); Feiertage speichern sonst im Dienst
      const p2 = await js(`(() => { const e = __ux.schalter()[${i}]; if (e.checked === ${m.checked}) return null; e.scrollIntoView({block: "center"});
        const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; })()`);
      if (p2) await klick(p2[0], p2[1]);
      m.amEnde = (await zustand()).checked;
    }
    liste.push(m);
  }
  return liste;
}
async function schalter() {
  const aus = {};
  await groesse(A.breite, A.hoehe);
  for (const hash of A.schalter.seiten) {
    await oeffnen(hash);
    // U7/U9: Gruppen eingeklappt, Schalter erst nach dem Aufklappen bedienbar
    await js(`document.querySelectorAll("details.einst-gruppe").forEach(d => { d.open = true; })`); await warte(300);
    aus[hash] = await schalterMessen(A.schalter.klick.includes(hash));
  }
  const [j, m] = A.schalter.freigabeTag.split("-");
  await oeffnen(`#/monat/${+j}/${+m}`);
  await js(`tagBearbeiten(${JSON.stringify(A.schalter.freigabeTag)})`); await warte(500);
  aus.tagblatt = await schalterMessen(true);
  return aus;
}

// ---- (6) Fehler im Tagesblatt
const BLATT_MESSEN = felder => `(() => { const q = id => document.getElementById(id);
  const felder = Object.fromEntries(${JSON.stringify(felder)}.map(id => { const e = q(id); if (!e) return [id, null]; const b = e.getBoundingClientRect(), l = document.querySelector("label[for=" + id + "]");
    return [id, {wert: e.value, invalid: e.getAttribute("aria-invalid"), beschrieben: (e.getAttribute("aria-describedby") || "").split(/\\s+/).filter(Boolean).map(x => (q(x) ? q(x).textContent.trim() : "")),
      beschriebenIds: (e.getAttribute("aria-describedby") || "").split(/\\s+/).filter(Boolean), oben: b.top, unten: b.bottom, sichtbar: !!e.getClientRects().length && !e.closest("details:not([open])"),
      label: l ? l.textContent.trim() : ""}]; }));
  const verwiesen = ${JSON.stringify(felder)}.flatMap(id => q(id) ? (q(id).getAttribute("aria-describedby") || "").split(/\\s+/).filter(Boolean) : []).map(q).filter(e => e && e.tagName !== "BUTTON");
  const meldungen = [...new Set([...document.querySelectorAll("#blatt [role=alert], #blatt .fehler, #tag-daneben [role=alert], #tag-daneben .fehler"), ...verwiesen])].filter(e => e.textContent.trim())
    .map(e => { const b = e.getBoundingClientRect(); return {id: e.id || (e.parentElement && e.parentElement.id) || "", text: e.textContent.trim(), oben: b.top, unten: b.bottom}; });
  return {felder, meldungen, fokus: document.activeElement ? document.activeElement.id : "", blattAuf: !!document.querySelector("#blatt.auf")}; })()`;
async function blattOeffnen(datum) {
  const [j, m] = datum.split("-");
  await oeffnen(`#/monat/${+j}/${+m}`);
  await js(`tagBearbeiten(${JSON.stringify(datum)})`); await warte(500);
}
const eingeben = (id, wert) => js(`(() => { const e = document.getElementById(${JSON.stringify(id)}); e.value = ${JSON.stringify(wert)};
  e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("change", {bubbles: true})); })()`);
async function speichern() { await js(`document.querySelector("#e-ok").click()`); await warte(900); }
async function fehler() {
  const aus = {};
  await groesse(A.breite, A.hoehe);
  for (const [name, f] of Object.entries(A.fehler.faelle)) {
    try {
      await blattOeffnen(f.datum);
      for (const [id, wert] of Object.entries(f.eingaben)) await eingeben(id, wert);
      await speichern();
      aus[name] = await js(BLATT_MESSEN(A.fehler.felder));
    } catch (e) { aus[name] = {lauffehler: String(e && e.stack || e)}; }
  }
  const k = A.fehler.korrektur;
  try {
    await blattOeffnen(k.datum);
    await eingeben(k.feld, k.falsch); await speichern();
    const nachFehler = await js(BLATT_MESSEN(A.fehler.felder));
    await eingeben(k.feld, k.richtig);
    const nachKorrektur = await js(BLATT_MESSEN(A.fehler.felder));
    await speichern();
    aus.korrektur = {nachFehler, nachKorrektur, ende: await js(BLATT_MESSEN(A.fehler.felder))};
  } catch (e) { aus.korrektur = {lauffehler: String(e && e.stack || e)}; }
  return aus;
}

// Verbindet mit Chrome und hängt sich an die erste Seite.
async function verbinden() {
  let port;
  for (let i = 0; i < 100 && !port; i++) { try { port = readFileSync(join(PROFIL, "DevToolsActivePort"), "utf-8").split("\n")[0]; } catch { await warte(100); } }
  if (!port) throw new Error("Chrome nennt seinen Anschluss nicht");
  ws = new WebSocket((await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()).webSocketDebuggerUrl);
  await new Promise((ok, nein) => { ws.onopen = ok; ws.onerror = nein; });
  ws.onmessage = e => { const m = JSON.parse(e.data); if (!m.id) return; const o = offen.get(m.id); offen.delete(m.id); if (o) m.error ? o.nein(new Error(m.error.message)) : o.ok(m.result); };
  const ziel = (await cdp("Target.getTargets", {}, null)).targetInfos.find(t => t.type === "page");
  seite = (await cdp("Target.attachToTarget", {targetId: ziel.targetId, flatten: true}, null)).sessionId;
  await cdp("Page.enable"); await cdp("Runtime.enable");
}

const ergebnis = {};
try {
  await verbinden();
  for (const [name, phase] of Object.entries({kopf, farbe, schalter, fehler}).filter(([n]) => A.phasen.includes(n))) {
    try { ergebnis[name] = await phase(); } catch (e) { ergebnis[name] = {lauffehler: String(e && e.stack || e)}; }
  }
} catch (e) { ergebnis.lauffehler = String(e && e.stack || e); }
finally {
  try { ws && ws.close(); } catch { /* schon zu */ }
  chrome.kill();
  await warte(500);
  try { rmSync(PROFIL, {recursive: true, force: true}); } catch { /* Chrome hält noch Dateien */ }
}
console.log(JSON.stringify(ergebnis));
process.exit(0);
"""


@functools.lru_cache(maxsize=None)
def messen(name: str) -> dict:
    """Ein Chrome-Lauf für eine Phase (kopf, farbe, schalter, fehler) gegen den Wegwerf-Dienst; je Phase, weil tests_laufen große Dateien
    in Klassen teilt und jede Klasse in einem eigenen Prozess startet. Rückgabe: Phase -> Ergebnis (oder {"lauffehler"})."""
    auftrag = {"phasen": [name], "hoehe": HOEHE, "breite": HANDY, "halb": HALB_TIPP,
               "kopf": {"breiten": [HANDY_SCHMAL, HANDY, RECHNER], "seiten": KOPF_SEITEN, "ids": KOPF_FOLGE},
               "farbe": {"systeme": SYSTEME, "wahlen": WAHLEN},
               "schalter": {"seiten": SCHALTER_SEITEN, "klick": KLICK_SEITEN, "freigabeTag": FREIGABE_TAG},
               "fehler": {"faelle": FEHLER_FAELLE, "korrektur": KORREKTUR, "felder": TAG_FELDER}}
    with tempfile.TemporaryDirectory(prefix="gegen-ux-0512-", ignore_cleanup_errors=True) as ordner:
        treiber, datei = os.path.join(ordner, "treiber.mjs"), os.path.join(ordner, "auftrag.json")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(TREIBER)
        with open(datei, "w", encoding="utf-8") as f:
            json.dump(auftrag, f)
        aus = subprocess.run([NODE, treiber, BROWSER, f"http://127.0.0.1:{_dienst.port}/", datei], capture_output=True, text=True, encoding="utf-8",
                             timeout=LAUF_MAX_S)
    zeilen = [z for z in aus.stdout.splitlines() if z.startswith("{")]
    assert zeilen, f"Treiber ohne Ergebnis: {aus.stderr[-800:]}"
    erg = json.loads(zeilen[-1])
    assert "lauffehler" not in erg, erg["lauffehler"][:800]
    return erg


def phase(name: str):
    """Ergebnis einer Phase; AssertionError mit dem Fehler des Aufbaus, wenn die Phase selbst scheiterte."""
    p = messen(name)[name]
    if isinstance(p, dict) and "lauffehler" in p:
        raise AssertionError(f"Phase {name} lief nicht: {p['lauffehler'][:800]}")
    return p


class EineMessung:
    """Mixin: misst die Phase PHASE einmal je Prozess (messen ist zwischengespeichert); setUpClass, damit tests_laufen die Klasse als Ganzes startet."""
    PHASE = ""

    @classmethod
    def setUpClass(cls):
        """Misst vor dem ersten Test der Klasse."""
        super().setUpClass()
        messen(cls.PHASE)


# ---------------------------------------------------------------- (12) Kopf-Symbole


@MIT_BROWSER
class KopfSymbole(EineMessung, unittest.TestCase):
    """Feste Reihenfolge und feste Plätze der Kopf-Symbole über alle Seiten (Handy 375 und 390 px, Rechner 1280 px)."""
    PHASE = "kopf"

    def je_breite(self, breite):
        """Messungen einer Breite: Seite -> {Id: Rechteck oder None}."""
        return {k.split(" ", 1)[1]: v["symbole"] for k, v in phase("kopf").items() if k.startswith(f"{breite} ")}

    def test_kontrolle_farbknopf_ueberall_sichtbar(self):
        """Kontrolle des Aufbaus: am Rechner ist Hell/Dunkel auf jeder Seite sichtbar, am Handy das Menü (dort steht Hell/Dunkel seit Plan 09.12.2026, D12)."""
        for breite in (HANDY_SCHMAL, HANDY, RECHNER):
            for seite, s in self.je_breite(breite).items():
                with self.subTest(breite=breite, seite=seite):
                    self.assertIsNotNone(s["farb-knopf" if breite == RECHNER else "menue"])

    def test_feste_plaetze(self):
        """Jedes Symbol hat auf allen Seiten, auf denen es sichtbar ist, dieselbe linke und obere Kante (± 1 px)."""
        for breite in (HANDY_SCHMAL, HANDY, RECHNER):
            seiten = self.je_breite(breite)
            for kid in KOPF_FOLGE:
                orte = {seite: (round(s[kid]["l"]), round(s[kid]["t"])) for seite, s in seiten.items() if s[kid]}
                with self.subTest(breite=breite, symbol=kid):
                    xs, ys = [o[0] for o in orte.values()], [o[1] for o in orte.values()]
                    if xs:
                        self.assertLessEqual(max(xs) - min(xs), TOLERANZ, orte)
                        self.assertLessEqual(max(ys) - min(ys), TOLERANZ, orte)

    def test_reihenfolge(self):
        """Sichtbare Symbole stehen in Lesereihenfolge (oben vor unten, links vor rechts) wie KOPF_FOLGE."""
        for breite in (HANDY_SCHMAL, HANDY, RECHNER):
            for seite, s in self.je_breite(breite).items():
                da = [k for k in KOPF_FOLGE if s[k]]
                gelesen = sorted(da, key=lambda k: (round(s[k]["t"] / 8), s[k]["l"]))
                with self.subTest(breite=breite, seite=seite):
                    self.assertEqual(gelesen, da)

    def test_mindestens_44_px(self):
        """Jedes sichtbare Kopf-Symbol ist mindestens 44 × 44 px groß (Handy)."""
        for breite in (HANDY_SCHMAL, HANDY):
            for seite, s in self.je_breite(breite).items():
                for kid in KOPF_FOLGE:
                    if s[kid]:
                        with self.subTest(breite=breite, seite=seite, symbol=kid):
                            self.assertGreaterEqual(min(s[kid]["w"], s[kid]["h"]), MIN_TIPP - 0.01)

    def test_ganze_pixel(self):
        """Kanten der Kopf-Symbole liegen auf ganzen Pixeln (Entscheidung 02.12.2026, keine halben Pixel)."""
        for breite in (HANDY_SCHMAL, HANDY, RECHNER):
            for seite, s in self.je_breite(breite).items():
                for kid in KOPF_FOLGE:
                    if s[kid]:
                        with self.subTest(breite=breite, seite=seite, symbol=kid):
                            for kante in ("l", "t", "r", "b"):
                                self.assertAlmostEqual(s[kid][kante], round(s[kid][kante]), delta=0.01)


# ---------------------------------------------------------------- (13) Hell/Dunkel ab Werk automatisch


class FarbeStatisch(unittest.TestCase):
    """Vorgabe „Automatisch“ in Quelltext, Startbildern, Ladeseiten, Android-Thema und Hilfe (ohne Browser)."""

    def test_vorgabe_ist_automatisch(self):
        """FARBE_VORGABE ist „auto“ und steht nur in der Konstante."""
        self.assertRegex(lesen("app.js"), r'\bFARBE_VORGABE\s*=\s*"auto"')

    def test_html_ohne_festes_dunkel(self):
        """Vor dem ersten Skript gilt kein festes Dunkel: das <html>-Element trägt kein data-theme="dark" (sonst blitzt am hellen System Dunkel auf)."""
        html_tag = re.search(r"<html\b[^>]*>", lesen("index.html")).group(0)
        self.assertNotIn('data-theme="dark"', html_tag)

    def test_startbilder_je_farbschema(self):
        """iOS-Startbilder: für prefers-color-scheme light ein vorhandenes Bild ohne „-dunkel“, für dark eines mit „-dunkel“."""
        bilder = STARTBILD.findall(lesen("index.html"))
        self.assertTrue(bilder, "keine Startbilder in index.html")
        for media, datei in bilder:
            with self.subTest(media=media, datei=datei):
                self.assertTrue(os.path.isfile(os.path.join(WEB, datei)), "Datei fehlt")
                if "prefers-color-scheme: light" in media:
                    self.assertNotIn("-dunkel", datei)
                elif "prefers-color-scheme: dark" in media:
                    self.assertIn("-dunkel", datei)

    def test_desktop_ladeseite_folgt_dem_system(self):
        """Ladeseite des Desktop-Fensters: color-scheme kennt hell und dunkel (nicht fest dunkel)."""
        import desktop
        self.assertNotIn("color-scheme:dark}", desktop.LADESEITE.replace(" ", ""))
        self.assertRegex(desktop.LADESEITE, r"color-scheme\s*:\s*(light\s+dark|dark\s+light)|prefers-color-scheme")

    def test_starttafel_webapp_folgt_dem_system(self):
        """Starttafel der Web-App ohne Server (mobil/web/start.css) hat eine helle und eine dunkle Fassung."""
        with open(os.path.join(WURZEL, "mobil", "web", "start.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertRegex(css, r"prefers-color-scheme|light-dark\(")

    def test_starttafel_webapp_folgt_der_gespeicherten_wahl(self):
        """Nachprüfung Runde 3: Eine gespeicherte Wahl Hell oder Dunkel (data-theme, gesetzt von browserpruefung.js im Kopf) gilt auch für die Starttafel,
        sonst ist sie bei dunkler Wahl und hellem System hell und die App springt danach um. Je Thema Grund, Text und Fehlertext, nach der Medienabfrage."""
        with open(os.path.join(WURZEL, "mobil", "web", "start.css"), encoding="utf-8") as f:
            css = f.read()
        medien = css.index("prefers-color-scheme: light")
        for thema in ("light", "dark"):
            for teil in ("#start {", "#start p {", "#start.fehler p {"):
                with self.subTest(thema=thema, teil=teil):
                    self.assertGreater(css.find(f":root[data-theme={thema}] {teil}"), medien)

    def test_android_thema_folgt_dem_system(self):
        """Android-Hülle: Thema der App ist DayNight oder ein eigenes Thema mit Fassung in values-night (Splash und Statusleiste wie das System)."""
        res = os.path.join(WURZEL, "mobil", "android", "app", "src", "main")
        with open(os.path.join(res, "AndroidManifest.xml"), encoding="utf-8") as f:
            thema = re.search(r'<application\b[^>]*android:theme="([^"]+)"', f.read(), re.S).group(1)
        if "DayNight" in thema:
            return
        self.assertTrue(thema.startswith("@style/"), f"festes Systemthema {thema}")
        name = thema.split("/", 1)[1]
        nacht = os.path.join(res, "res", "values-night")
        texte = [open(os.path.join(nacht, d), encoding="utf-8").read() for d in os.listdir(nacht) if d.endswith(".xml")] if os.path.isdir(nacht) else []
        self.assertTrue(any(f'name="{name}"' in t for t in texte), f"{name} ohne Fassung in values-night")

    def test_android_fenster_folgt_dem_wechsel_zur_laufzeit(self):
        """Nachprüfung Runde 3: Die Activity fängt uiMode selbst ab (kein Neuaufbau, der Dienst und offene Eingaben bleiben). Wechselt das System zur
        Laufzeit Hell und Dunkel, setzt onConfigurationChanged die Fensterwerte aus dem Thema Fenster neu (values oder values-night):
        Grund, Statusleiste, Navigationsleiste und helle Symbole der Statusleiste, nur bei geänderter Nachtmaske."""
        main = os.path.join(WURZEL, "mobil", "android", "app", "src", "main")
        with open(os.path.join(main, "AndroidManifest.xml"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r'android:configChanges="[^"]*uiMode')
        with open(os.path.join(main, "java", "de", "zeiterfassung", "app", "MainActivity.java"), encoding="utf-8") as f:
            java = f.read()
        self.assertIn("public void onConfigurationChanged(", java)
        self.assertIn("UI_MODE_NIGHT_MASK", java)
        self.assertIn("R.style.Fenster", java)
        for attr in ("windowBackground", "statusBarColor", "navigationBarColor", "windowLightStatusBar"):
            with self.subTest(attr=attr):
                self.assertIn(f"android.R.attr.{attr}", java)

    def test_manifest_grund_ist_ein_grundton(self):
        """Manifest kennt nur eine Hintergrundfarbe: sie ist einer der beiden Grundtöne aus darstellung.js (Wahl des Bauteams; heute grün)."""
        js = lesen("darstellung.js")
        toene = {re.search(rf'{n} = "(#[0-9a-fA-F]{{6}})"', js).group(1).lower() for n in ("GRUND_DUNKEL", "GRUND_HELL")}
        self.assertIn(json.loads(lesen("manifest.webmanifest"))["background_color"].lower(), toene)

    def test_hilfe_nennt_automatisch(self):
        """Hilfe „Aussehen“: kein „startet die App dunkel“ mehr; ab Werk folgt die Farbe dem System (Automatisch)."""
        hilfe = lesen("seiten/hilfe.js")
        self.assertNotRegex(hilfe, r"ab Werk startet die App dunkel")
        eintrag = re.search(r"^\s*aussehen: \{titel:.*$", hilfe, re.M).group(0)
        self.assertRegex(eintrag, r"ab Werk[^.;]*(Automatisch|System)")

    def test_design_pruefung_setzt_farbe_je_kombination(self):
        """Referenzen kippen nicht mit der Vorgabe: pruef_design.mjs setzt ho_farbe je Kombination selbst (heute grün, Wächter)."""
        with open(os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_design.mjs"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r'localStorage\.setItem\("ho_farbe", "\$\{k\.farbe\}"\)')


@MIT_NODE
class FarbeLogik(unittest.TestCase):
    """istDunkel aus darstellung.js in node: ohne Wahl folgt die App dem System, eine gespeicherte Wahl bleibt."""

    PROGRAMM = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
      vm.runInContext(`let wahl = "", dunkelSys = false; const window = {DESIGN_WEIT: "(min-width: 900px)", matchMedia: q => ({matches: q.includes("dark") && dunkelSys, addEventListener() {}})};
        const speicher = {l: (s, v) => wahl || v}; const document = {};` + fs.readFileSync(process.argv[1], "utf8") + `
this.g = (w, d) => { wahl = w; dunkelSys = d; return istDunkel(); };`, ctx);
      console.log(JSON.stringify(JSON.parse(process.argv[2]).map(([w, d]) => ctx.g(w, d))));"""

    def dunkel(self, faelle):
        """istDunkel je (gespeicherte Wahl, System dunkel?)."""
        lauf = subprocess.run([NODE, "-e", self.PROGRAMM, os.path.join(WEB, "darstellung.js"), json.dumps(faelle)], capture_output=True, text=True,
                              encoding="utf-8", check=True)
        return json.loads(lauf.stdout)

    def test_ohne_wahl_folgt_dem_system(self):
        """Nichts gespeichert: hell bei hellem System, dunkel bei dunklem."""
        self.assertEqual(self.dunkel([["", False], ["", True]]), [False, True])

    def test_gespeicherte_wahl_bleibt(self):
        """Gespeichert „dunkel“ bleibt bei hellem System dunkel, „hell“ bei dunklem hell; „auto“ folgt dem System (heute grün, Wächter)."""
        self.assertEqual(self.dunkel([["dunkel", False], ["hell", True], ["auto", False], ["auto", True]]), [True, False, False, True])


@MIT_BROWSER
class FarbeImBrowser(EineMessung, unittest.TestCase):
    """Echte App, Farbschema des Systems emuliert: sichtbarer Grund (Leuchtdichte von --bg) und Statusleiste je Wahl und System."""
    PHASE = "farbe"

    def fall(self, system, wahl):
        """Messung zu System und gespeicherter Wahl."""
        return next(f for f in phase("farbe") if f["system"] == system and f["wahl"] == wahl)

    @staticmethod
    def hell(m):
        """Ob die Seite hell aussieht."""
        return m["leucht"] > HELL_SCHWELLE

    def test_kontrolle_feste_wahl_wirkt(self):
        """Kontrolle des Aufbaus: „hell“ gespeichert ist hell, „dunkel“ gespeichert dunkel, auf beiden Systemen (heute grün)."""
        for system in SYSTEME:
            with self.subTest(system=system):
                self.assertTrue(self.hell(self.fall(system, "hell")["vorher"]))
                self.assertFalse(self.hell(self.fall(system, "dunkel")["vorher"]))

    def test_ohne_wahl_hell_bei_hellem_system(self):
        """Neues Gerät, System hell: Die App startet hell."""
        self.assertTrue(self.hell(self.fall("light", "")["vorher"]))

    def test_ohne_wahl_dunkel_bei_dunklem_system(self):
        """Neues Gerät, System dunkel: Die App startet dunkel."""
        self.assertFalse(self.hell(self.fall("dark", "")["vorher"]))

    def test_ohne_wahl_wie_automatisch(self):
        """Ohne Wahl sieht die App genauso aus wie mit „Automatisch“ (gleicher Grund, gleiche Statusleiste)."""
        for system in SYSTEME:
            with self.subTest(system=system):
                ohne, auto = self.fall(system, "")["vorher"], self.fall(system, "auto")["vorher"]
                self.assertAlmostEqual(ohne["leucht"], auto["leucht"], places=3)
                self.assertEqual(ohne["meta"], auto["meta"])

    def test_statusleiste_passt_zum_modus(self):
        """Die Statusleiste (meta theme-color) folgt dem sichtbaren Modus: gleich wie bei der festen Wahl desselben Aussehens."""
        for system in SYSTEME:
            for wahl in WAHLEN:
                m = self.fall(system, wahl)["vorher"]
                fest = self.fall(system, "hell" if self.hell(m) else "dunkel")["vorher"]
                with self.subTest(system=system, wahl=wahl):
                    self.assertEqual(m["meta"], fest["meta"])

    def test_tipp_kippt_den_modus(self):
        """Ein Tipp auf Hell/Dunkel kippt das sichtbare Aussehen, auch ohne Wahl und bei „Automatisch“."""
        for system in SYSTEME:
            for wahl in WAHLEN:
                f = self.fall(system, wahl)
                with self.subTest(system=system, wahl=wahl):
                    self.assertNotEqual(self.hell(f["vorher"]), self.hell(f["nachTipp"]))


# ---------------------------------------------------------------- (5) Schalter


@MIT_BROWSER
class Schalter(EineMessung, unittest.TestCase):
    """Jeder sichtbare Schalter auf den SCHALTER_SEITEN und im Tagesblatt (Freigabe über 10 Stunden)."""
    PHASE = "schalter"

    def alle(self):
        """(Ort, Messung) aller gefundenen Schalter."""
        return [(ort, m) for ort, liste in phase("schalter").items() for m in liste]

    def getippt(self):
        """(Ort, Messung) der Schalter, auf die getippt wurde."""
        return [(ort, m) for ort, m in self.alle() if "nachText" in m]

    def test_kontrolle_schalter_gefunden(self):
        """Kontrolle des Aufbaus: Auf Aussehen stehen mindestens zwei Schalter, im Tagesblatt die Freigabe (#e-frei)."""
        s = phase("schalter")
        self.assertGreaterEqual(len(s["#/einstellungen/aussehen"]), MIN_SCHALTER_AUSSEHEN)
        self.assertIn("e-frei", [m["kennung"] for m in s["tagblatt"]])

    def test_rolle_switch(self):
        """Jeder Schalter meldet sich als Schalter (role=switch) und bleibt ein nativer, per Tab erreichbarer Haken."""
        for ort, m in self.alle():
            with self.subTest(ort=ort, schalter=m["kennung"]):
                self.assertEqual(m["role"], "switch")
                self.assertTrue(m["nativ"])
                self.assertGreaterEqual(m["tab"], 0)

    def test_aria_checked_stimmt(self):
        """aria-checked fehlt (der native Zustand gilt) oder stimmt mit checked überein, auch nach dem Umschalten."""
        for ort, m in self.alle():
            zustaende = [m] + [m[k] for k in ("nachText", "nachSchalter", "nachTaste") if k in m]
            for z in zustaende:
                with self.subTest(ort=ort, schalter=m["kennung"]):
                    if z["ariaChecked"] is not None:
                        self.assertEqual(z["ariaChecked"], "true" if z["checked"] else "false")

    def test_trefferflaeche_44(self):
        """Wächter (heute grün über ::before, inset -6px): Alle Punkte eines 44 × 44-px-Quadrats um die Mitte des Schalters treffen den Schalter oder sein Label."""
        for ort, m in self.alle():
            with self.subTest(ort=ort, schalter=m["kennung"]):
                self.assertEqual(m["fehlpunkte"], 0, f"{m['fehlpunkte']} von 8 Punkten treffen nicht (sichtbar {m['w']:.0f} × {m['h']:.0f})")

    def test_text_der_zeile_trifft(self):
        """Der Text neben dem Schalter gehört zur Trefferfläche (Label oder Verknüpfung); in Zeilen mit eigenem Inhalt (nur-schalter: Profil, Kachel
        mit Pfeilen, Nachprüfung 06.12.2026) gerade nicht."""
        for ort, m in self.alle():
            with self.subTest(ort=ort, schalter=m["kennung"]):
                self.assertIsNotNone(m["textPunkt"], "kein Text in der Zeile")
                self.assertEqual(m["textTrifft"], not m["nurSchalter"])

    def test_tipp_auf_text_schaltet_genau_einmal(self):
        """Echter Tipp auf den Text: Zustand kippt, genau ein change (data-wechsel löst nicht doppelt aus); in Zeilen mit nur-schalter bleibt alles."""
        self.assertTrue(self.getippt(), "auf keinen Schalter getippt")
        for ort, m in self.getippt():
            with self.subTest(ort=ort, schalter=m["kennung"]):
                self.assertEqual(m["nachText"]["checked"] != m["checked"], not m["nurSchalter"])
                self.assertEqual(m["nachText"]["aend"], 0 if m["nurSchalter"] else 1)

    def test_tipp_auf_schalter_schaltet(self):
        """Kontrolle (heute grün): Tipp auf den Schalter selbst kippt den Zustand zurück, genau ein weiterer change."""
        for ort, m in self.getippt():
            with self.subTest(ort=ort, schalter=m["kennung"]):
                self.assertNotEqual(m["nachSchalter"]["checked"], m["nachText"]["checked"])
                self.assertEqual(m["nachSchalter"]["aend"] - m["nachText"]["aend"], 1)

    def test_leertaste_schaltet(self):
        """Tastatur: Der Schalter nimmt den Fokus an, die echte Leertaste kippt den Zustand (heute grün, Wächter für den Umbau zum Label)."""
        for ort, m in self.getippt():
            with self.subTest(ort=ort, schalter=m["kennung"]):
                self.assertTrue(m["fokusVorTaste"])
                self.assertNotEqual(m["nachTaste"]["checked"], m["nachSchalter"]["checked"])


# ---------------------------------------------------------------- (6) Fehler im Tagesblatt


@MIT_BROWSER
class FehlerAmFeld(EineMessung, unittest.TestCase):
    """Ungültige Zeit im Tagesblatt (echter Dienst antwortet): Feld markiert, verknüpft, benannt, fokussiert; Eingabe bleibt."""
    PHASE = "fehler"

    FEHLERHAFT = [n for n, f in FEHLER_FAELLE.items() if f["erwartet"]]

    def fall(self, name):
        """Messung eines Falls; AssertionError mit dem Fehler des Aufbaus."""
        m = phase("fehler")[name]
        if "lauffehler" in m:
            raise AssertionError(f"{name}: {m['lauffehler'][:600]}")
        return m

    def test_kontrolle_meldung_erscheint_und_blatt_bleibt(self):
        """Kontrolle des Aufbaus (heute grün): Bei ungültiger Zeit bleibt das Blatt offen und eine Meldung ist zu sehen."""
        for name in self.FEHLERHAFT:
            with self.subTest(fall=name):
                m = self.fall(name)
                self.assertTrue(m["blattAuf"])
                self.assertTrue(m["meldungen"], "keine Meldung")

    def test_eingabe_bleibt(self):
        """Alle Eingaben stehen nach dem Fehler unverändert in ihren Feldern."""
        for name in self.FEHLERHAFT:
            for fid, wert in FEHLER_FAELLE[name]["eingaben"].items():
                with self.subTest(fall=name, feld=fid):
                    self.assertEqual(self.fall(name)["felder"][fid]["wert"], wert)

    def test_feld_aria_invalid(self):
        """Das erste fehlerhafte Feld trägt aria-invalid="true"."""
        for name in self.FEHLERHAFT:
            fid = FEHLER_FAELLE[name]["erwartet"]
            with self.subTest(fall=name, feld=fid):
                self.assertEqual(self.fall(name)["felder"][fid]["invalid"], "true")

    def test_richtige_felder_nicht_markiert(self):
        """Felder ohne Eingabe oder mit gültiger Eingabe sind nicht als fehlerhaft markiert (nur Büro falsch: Homeoffice bleibt ohne Markierung)."""
        for name in self.FEHLERHAFT:
            f = FEHLER_FAELLE[name]
            falsch = {f["erwartet"]} | ({"e-dst"} if name == "beide" else set())
            for fid in TAG_FELDER:
                if fid not in falsch:
                    with self.subTest(fall=name, feld=fid):
                        self.assertNotEqual((self.fall(name)["felder"][fid] or {}).get("invalid"), "true")

    def test_aria_describedby_zeigt_auf_die_meldung(self):
        """aria-describedby des Felds verweist auf ein Element mit dem Text der Meldung."""
        for name in self.FEHLERHAFT:
            m = self.fall(name)
            fid = FEHLER_FAELLE[name]["erwartet"]
            texte = [t for t in m["felder"][fid]["beschrieben"] if t]
            with self.subTest(fall=name, feld=fid):
                self.assertTrue(texte, "aria-describedby fehlt oder zeigt ins Leere")
                self.assertTrue(any(any(t in me["text"] or me["text"] in t for me in m["meldungen"]) for t in texte), (texte, m["meldungen"]))

    def test_meldung_nennt_das_feld_oder_steht_daran(self):
        """Die Meldung nennt die Beschriftung des Felds (z. B. „Stunden HO“) oder beginnt direkt unter dem Feld (≤ 64 px)."""
        for name in self.FEHLERHAFT:
            m = self.fall(name)
            fid = FEHLER_FAELLE[name]["erwartet"]
            feld = m["felder"][fid]
            nennt = any(feld["label"] and feld["label"].lower() in me["text"].lower() for me in m["meldungen"])
            daran = any(0 <= me["oben"] - feld["unten"] <= NAEHE_PX for me in m["meldungen"])
            with self.subTest(fall=name, feld=fid):
                self.assertTrue(nennt or daran, (feld["label"], feld["unten"], m["meldungen"]))

    def test_fokus_im_ersten_fehlerhaften_feld(self):
        """Der Fokus steht im ersten fehlerhaften Feld (bei zwei falschen Feldern im oberen)."""
        for name in self.FEHLERHAFT:
            with self.subTest(fall=name):
                self.assertEqual(self.fall(name)["fokus"], FEHLER_FAELLE[name]["erwartet"])

    def test_feld_im_aufklapper_wird_sichtbar(self):
        """Steht das Feld in der zugeklappten Einzelerfassung, ist es nach dem Fehler sichtbar (Aufklapper offen)."""
        for name in ("kommen-zu", "gehen-falsch"):
            fid = FEHLER_FAELLE[name]["erwartet"]
            with self.subTest(fall=name):
                self.assertTrue(self.fall(name)["felder"][fid]["sichtbar"])

    def test_meldung_ohne_echo(self):
        """Die Meldung wiederholt die Eingabe nicht (Fehlermeldungen ohne Echo)."""
        for name in self.FEHLERHAFT:
            m = self.fall(name)
            for wert in FEHLER_FAELLE[name]["eingaben"].values():
                if ":" in wert and wert not in ("16:00", "22:00"):
                    with self.subTest(fall=name, wert=wert):
                        self.assertFalse(any(wert in me["text"] for me in m["meldungen"]))

    def test_gueltige_grenzwerte_ohne_fehler(self):
        """00:00 und Gehen nach Mitternacht (26:00, Stempeln über Mitternacht erlaubt) sind gültig: kein Feld markiert, Blatt zu, Tag gespeichert."""
        for name in ("null-minuten", "mitternacht"):
            m = self.fall(name)
            with self.subTest(fall=name):
                self.assertFalse(m["blattAuf"], m["meldungen"])
                self.assertEqual([f for f, w in m["felder"].items() if w and w["invalid"] == "true"], [])
        self.assertEqual(_dienst.tag("2028-02-15").kommen, 18 * 60)

    def test_korrektur_hebt_markierung_auf_und_speichert(self):
        """Nach dem Fehler eine gültige Zeit eingeben: aria-invalid verschwindet, Speichern klappt (Blatt zu, 08:00 Homeoffice gespeichert)."""
        k = self.fall("korrektur")
        self.assertEqual(k["nachFehler"]["felder"][KORREKTUR["feld"]]["invalid"], "true")
        self.assertNotEqual(k["nachKorrektur"]["felder"][KORREKTUR["feld"]]["invalid"], "true")
        self.assertFalse(k["ende"]["blattAuf"])
        self.assertEqual(_dienst.tag(KORREKTUR["datum"]).ho, 480)


# ---------------------------------------------------------------- Route PUT /api/tag (Wächter, heute grün)


class RouteTagSchutz(unittest.TestCase):
    """PUT /api/tag bleibt geschützt: JSON-Kopf, eigene Seite, Fehler ohne Echo, Datumsgrenzen; 0 Minuten sind gültig."""

    def test_ohne_json_kopf_abgelehnt(self):
        """Ohne Content-Type application/json: 415, nichts gespeichert."""
        s, _ = _dienst.senden("PUT", "/api/tag", {"datum": "2028-04-03", "ho": "01:00"}, {"Content-Type": "text/plain"})
        self.assertEqual(s, 415)
        self.assertIsNone(_dienst.tag("2028-04-03"))

    def test_fremde_seite_abgelehnt(self):
        """Fremder Origin: 403, nichts gespeichert."""
        s, _ = _dienst.senden("PUT", "/api/tag", {"datum": "2028-04-04", "ho": "01:00"}, {"Origin": "http://fremd.invalid"})
        self.assertEqual(s, 403)
        self.assertIsNone(_dienst.tag("2028-04-04"))

    def test_ungueltige_zeit_ohne_echo(self):
        """Ungültige Zeit mit Markup: 400, Antwort enthält die Eingabe nicht."""
        for feld in ("ho", "dst", "gehen"):
            koerper = {"datum": "2028-04-05", "art": "", feld: "<b>25:99</b>", **({"kommen": "08:00"} if feld == "gehen" else {})}
            s, inhalt = _dienst.senden("PUT", "/api/tag", koerper)
            with self.subTest(feld=feld):
                self.assertEqual(s, 400)
                self.assertNotIn(b"25:99", inhalt)
                self.assertNotIn(b"<b>", inhalt)

    def test_datumsgrenzen(self):
        """Datum vor 1970 oder nach 2200: 400."""
        for datum in ("1969-12-31", "2201-01-01"):
            with self.subTest(datum=datum):
                self.assertEqual(_dienst.senden("PUT", "/api/tag", {"datum": datum, "art": "", "ho": "01:00"})[0], 400)

    def test_null_minuten_gueltig(self):
        """00:00 Homeoffice ist gültig (200)."""
        self.assertEqual(_dienst.senden("PUT", "/api/tag", {"datum": "2028-04-06", "art": "", "ho": "00:00"})[0], 200)


if __name__ == "__main__":
    unittest.main()
