# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Fehlersuche Web-Oberfläche vom 25.12.2026, unabhängig vom Bauteam geschrieben (nur Tests).

Geprüft wird das Verhalten in der echten App: ein Wegwerf-Dienst mit erfundenen Tagen, Chrome ohne Fenster über das DevTools-Protokoll. Blickwinkel:
Doppeltippen, Antwort nach Seitenwechsel oder verspätet, Netzabbruch beim Speichern, Tageswechsel bei offener Eingabe, Zurück mit offenem Blatt,
Fokus und Rand im Windows-Kontrastmodus. Dazu Datumsgrenzen in node und der Schutz von PUT /api/tag.

Jede Probe prüft zuerst ihren Aufbau (Fehler „Aufbau: …“): Rot heißt sonst fehlendes Verhalten, nicht kaputte Probe."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from daten import konfig  # noqa: E402
from test_kern_routen import MitDienst  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE, laeuft, node  # noqa: E402
from tests import testhilfen  # noqa: E402

NODE = shutil.which("node")
MIT_BROWSER = unittest.skipUnless(BROWSER and NODE, "Chrome/Edge oder node fehlt")
LAUF_MAX_S = 180                                 # ein Chrome-Lauf mit einer Probe, auch unter Last
HANDY, RECHNER = 390, 1280
ALTER_TAG = "2026-03-10"                         # Dienstag mit Eintrag: ohne ihn stünde die Einrichtung auf dem Live-Stand
ANDERER_TAG = "2026-03-11"
NOTIZ_MAX = 300                                  # Zeichen (regeln.NOTIZ_MAX)
RAND_LUFT = 3                                    # px zwischen Text und Knopfrand: der Umriss im Kontrastmodus liegt 1 px innen
BOESE = "<img src=x onerror=alert(1)>"
KONTRASTMODUS = [{"name": "forced-colors", "value": "active"}]

TREIBER = r"""// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
// Aufruf: node treiber.mjs <Chrome> <Profil> <Adresse> <Auftrag.json>; Ausgabe: eine Zeile JSON {wert} oder {fehler}.
import {spawn} from "node:child_process";
import {readFileSync} from "node:fs";
import {chromeSchalter} from "@SCHALTER@";
const [CHROME, PROFIL, BASIS, DATEI] = process.argv.slice(2), A = JSON.parse(readFileSync(DATEI, "utf-8"));
const warte = ms => new Promise(r => setTimeout(r, ms));
const chrome = spawn(CHROME, chromeSchalter(PROFIL, ["--disable-gpu", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]), {stdio: ["ignore", "ignore", "pipe"]});
const adresse = await new Promise((ok, nein) => { let t = ""; chrome.stderr.on("data", d => { t += d; const m = /listening on (ws:\S+)/.exec(t); if (m) ok(m[1]); }); chrome.on("exit", () => nein(new Error("Chrome endete: " + t.slice(-300)))); });
const ws = new WebSocket(adresse), offen = new Map();
await new Promise(ok => { ws.onopen = ok; });
let nr = 0, seite;
ws.onmessage = e => { const d = JSON.parse(e.data), o = offen.get(d.id); if (o) { offen.delete(d.id); d.error ? o[1](new Error(d.error.message)) : o[0](d.result); } };
const cdp = (method, params = {}) => new Promise((ok, nein) => { offen.set(++nr, [ok, nein]); ws.send(JSON.stringify({id: nr, method, params, ...(seite ? {sessionId: seite} : {})})); });
// Wertet text in der Seite aus (mit await); wirft mit der Meldung der Seite.
async function js(text) {
  const r = await cdp("Runtime.evaluate", {expression: text, awaitPromise: true, returnByValue: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
const STEHT = `document.readyState === "complete" && typeof zeigen === "function" && document.body.classList.contains("gestartet") && !document.querySelector("#inhalt .lade")`;
// Hilfen der Proben: Netz mit Regeln (Verzug, Abbruch), Protokoll der Schreibzugriffe, Warten auf eine Bedingung.
const HILFEN = `(() => {
  const echt = window.fetch;
  window.__regeln = []; window.__gesendet = []; window.__offen = 0;
  window.fetch = async (url, o = {}) => {
    const m = o.method || "GET", u = String(url);
    if (u.includes("/warten")) return echt(url, o);
    if (m !== "GET") __gesendet.push({m, u, daten: o.body ? JSON.parse(o.body) : null});
    const r = __regeln.find(x => x.m === m && u.includes(x.u));
    __offen++;
    try {
      const antwort = r?.abbruch ? null : await echt(url, o);
      if (r) await r.warten;
      if (!antwort) throw new TypeError("Failed to fetch");
      return antwort;
    } finally { __offen--; }
  };
  // Hält Antworten auf m u fest, bis die zurückgegebene Funktion sie freigibt; abbruch: danach Netzfehler, die Anfrage erreicht den Dienst nie.
  window.__halten = (m, u, abbruch = false) => { let frei; const r = {m, u, abbruch, warten: new Promise(ok => { frei = ok; })}; __regeln.push(r); return () => { __regeln.splice(__regeln.indexOf(r), 1); frei(); }; };
  window.__pause = ms => new Promise(r => setTimeout(r, ms));
  window.__bis = async (f, was) => { const t = performance.now(); while (performance.now() - t < 10000) { if (f()) return; await __pause(30); } throw new Error("Aufbau: " + was); };
  window.__ruhig = async () => { let still = 0; await __bis(() => (still = __offen ? 0 : still + 1) > 5, "Seite kommt nicht zur Ruhe"); };
  window.__tippen = (sel, wert) => { const e = document.querySelector(sel); if (!e) throw new Error("Aufbau: Feld fehlt " + sel); e.focus(); e.value = wert; e.dispatchEvent(new Event("input", {bubbles: true})); };
  window.__klick = sel => { const e = document.querySelector(sel); if (!e) throw new Error("Aufbau: Knopf fehlt " + sel); e.click(); };
  window.__stempel = daten => __gesendet.filter(x => x.u.endsWith("/stempel") && x.daten?.aktion === daten).length;
  window.__offenesBlatt = () => document.querySelector("#blatt").classList.contains("auf") ? document.querySelector("#blatt-inh h3")?.textContent || "?" : "";
})()`;
let aus;
try {
  const {targetId} = await cdp("Target.createTarget", {url: "about:blank"});
  seite = (await cdp("Target.attachToTarget", {targetId, flatten: true})).sessionId;
  await cdp("Emulation.setDeviceMetricsOverride", {width: A.breite, height: 844, deviceScaleFactor: 1, mobile: false});
  await cdp("Emulation.setEmulatedMedia", {features: [{name: "prefers-color-scheme", value: "dark"}, ...A.medien]});
  await cdp("Page.navigate", {url: BASIS + A.hash});
  const t0 = Date.now();
  for (;;) { let da = false; try { da = await js(STEHT); } catch { /* Seite lädt */ } if (da) break; if (Date.now() - t0 > 60000) throw new Error("Aufbau: Seite steht nicht"); await warte(100); }
  await js(HILFEN);
  aus = {wert: await js(`(async () => { await __pause(500); await __ruhig(); ${A.skript} })()`)};
} catch (e) { aus = {fehler: String(e.message || e)}; }
console.log(JSON.stringify(aus));
ws.close(); chrome.kill();
"""


def probe(port: int, skript: str, seite: str = "#/start", breite: int = HANDY, medien: list = ()) -> object:
    """Öffnet seite der App am Port in Chrome und führt skript (Rumpf einer async-Funktion mit den HILFEN des Treibers) aus.
    Rückgabe: Wert von „return“; AssertionError bei einem Fehler der Probe."""
    schalter = "file:///" + os.path.join(HIER, "..", "werkzeuge", "pruefen", "chrome_schalter.mjs").replace("\\", "/")
    with tempfile.TemporaryDirectory(prefix="gegen-dbg-2512-", ignore_cleanup_errors=True) as ordner:
        treiber, auftrag = os.path.join(ordner, "treiber.mjs"), os.path.join(ordner, "auftrag.json")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(TREIBER.replace("@SCHALTER@", schalter))
        with open(auftrag, "w", encoding="utf-8") as f:
            json.dump({"skript": skript, "hash": seite, "breite": breite, "medien": list(medien)}, f)
        lauf = subprocess.run([NODE, treiber, BROWSER, os.path.join(ordner, "profil"), f"http://127.0.0.1:{port}/", auftrag],
                              capture_output=True, text=True, encoding="utf-8", timeout=LAUF_MAX_S)
    zeilen = [z for z in lauf.stdout.splitlines() if z.startswith("{")]
    if not zeilen:
        raise AssertionError(f"Treiber ohne Ergebnis: {lauf.stderr[-600:]}")
    aus = json.loads(zeilen[-1])
    if "fehler" in aus:
        raise AssertionError(aus["fehler"])
    return aus.get("wert")


class MitSeite(MitDienst):
    """Dienst mit einem alten Eintrag (sonst zeigt der Live-Stand die Einrichtung)."""

    def setUp(self):
        """Startet den Dienst, legt den alten Tag an und stellt die Regeln danach zurück."""
        super().setUp()
        self.addCleanup(konfig.zuruecksetzen)
        self.gut("PUT", "/api/tag", {"datum": ALTER_TAG, "art": "", "ho": "08:00", "dst": ""})

    def probe(self, skript, **mehr):
        """probe() gegen den Dienst dieses Tests."""
        return probe(self.port, skript, **mehr)


@MIT_BROWSER
class Doppeltippen(MitSeite):
    """Mittlere Taste der Handy-Leiste: Ein Doppeltipp bucht genau einmal."""

    def test_gehen_wird_einmal_gesendet(self):
        """Uhr läuft, zwei Tipps, bevor der Dienst antwortet: ein „stop“, kein Fehlerblatt über der gelungenen Buchung."""
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        r = self.probe("""await __bis(() => stempelDaten?.laeuft, "Uhr läuft nicht");
          const frei = __halten("POST", "/stempel"); __klick("#fab"); __klick("#fab"); await __pause(200); frei(); await __ruhig();
          return {stop: __stempel("stop"), blatt: __offenesBlatt()};""")
        self.assertEqual(r, {"stop": 1, "blatt": ""})

    def test_kommen_mit_einem_ort_wird_einmal_gesendet(self):
        """Nur Büro (kein Homeoffice): Die Taste bucht ohne Blatt, der zweite Tipp darf kein zweites „start“ senden."""
        konfig.setzen({"ho_modus": "kein"})
        r = self.probe("""if (einOrt() !== "dst") throw new Error("Aufbau: Modus kein fehlt");
          const frei = __halten("POST", "/stempel"); __klick("#fab"); __klick("#fab"); await __pause(200); frei(); await __ruhig();
          return {start: __stempel("start"), blatt: __offenesBlatt()};""")
        self.assertEqual(r, {"start": 1, "blatt": ""})


@MIT_BROWSER
class SpaeteAntwort(MitSeite):
    """Eine Antwort, die nach einem Seitenwechsel oder nach einer neueren kommt, ändert nichts Falsches."""

    def test_alter_stand_der_uhr_ueberschreibt_gehen_nicht(self):
        """Zurück in der App: Der Abruf der Uhr hängt, inzwischen ist „Gehen“ gebucht; seine alte Antwort darf die Uhr nicht wieder anzeigen."""
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        r = self.probe("""await __bis(() => stempelDaten?.laeuft, "Uhr läuft nicht");
          const frei = __halten("GET", "/stempel"), abruf = stempelAuffrischen(); await __pause(300);
          await gehenSenden({art: "ho", ende: jetztZeit(), pause: null, freigabe: false});
          if (stempelDaten.laeuft) throw new Error("Aufbau: Gehen nicht gebucht");
          frei(); await abruf; const danach = !!stempelDaten.laeuft; await __ruhig(); return danach;""")
        self.assertIs(r, False)

    def test_speichern_in_der_spalte_oeffnet_kein_blatt_auf_anderer_seite(self):
        """Am Rechner in der Spalte speichern und sofort zum Live-Stand: Dort erscheint weder Tag-Blatt noch Spalte."""
        r = self.probe(f"""await __bis(() => document.querySelector("#tag-daneben #e-notiz"), "Spalte fehlt");
          __tippen("#tag-daneben #e-notiz", "Spalte"); const frei = __halten("PUT", "/tag");
          __klick("#tag-daneben #e-ok"); await __pause(200); location.hash = "#/start"; await __pause(300); frei();
          await __ruhig(); await __pause(300); await __ruhig();
          if (__gesendet.filter(x => x.m === "PUT" && x.daten.datum === "{ALTER_TAG}").length !== 1) throw new Error("Aufbau: nicht gespeichert");
          return {{seite: document.body.dataset.seite, blatt: __offenesBlatt(), spalte: !document.querySelector("#tag-daneben").hidden}};""",
                       seite=f"#/tag/{ALTER_TAG}", breite=RECHNER)
        self.assertEqual(r, {"seite": "start", "blatt": "", "spalte": False})

    def test_fehler_nach_seitenwechsel_wird_gemeldet(self):
        """Tag-Blatt am Handy speichern, Seite wechseln, dann bricht das Netz ab: Die Person erfährt, dass nichts gespeichert ist."""
        r = self.probe(f"""tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          __tippen("#blatt #e-notiz", "geht verloren"); const frei = __halten("PUT", "/tag", true);
          __klick("#blatt #e-ok"); await __pause(200); location.hash = "#/urlaub"; await __pause(500); frei(); await __pause(500);
          return document.querySelector("#toast")?.textContent || "";""")
        self.assertIn("nicht gespeichert", r)


@MIT_BROWSER
class EingabenBleiben(MitSeite):
    """Eine getippte Eingabe geht nie ohne Rückfrage oder Hinweis verloren."""

    def test_notiz_bleibt_beim_kommen(self):
        """Live-Stand: Notiz angefangen, dann „Kommen“ gebucht. Das Neuzeichnen darf den Text nicht löschen."""
        r = self.probe("""__klick("#hk-notiz-knopf"); __tippen("#hk-notiz-text", "Termin um zehn");
          await kommenMit("ho"); await __ruhig(); if (!stempelDaten?.laeuft) throw new Error("Aufbau: Kommen nicht gebucht");
          return document.querySelector("#hk-notiz-text")?.value;""")
        self.assertEqual(r, "Termin um zehn")

    def test_notiz_bleibt_bei_netzabbruch(self):
        """Speichern der Notiz scheitert am Netz: Feld offen, Text da, Meldung sichtbar."""
        r = self.probe("""__klick("#hk-notiz-knopf"); __tippen("#hk-notiz-text", "Termin um zehn"); const frei = __halten("PUT", "/tag", true); frei;
          __klick("#hk-notiz-ok"); await __pause(200); frei(); await __pause(400);
          return {text: document.querySelector("#hk-notiz-text").value, zu: document.querySelector("#hk-notiz-form").hidden,
            meldung: document.querySelector("#hk-notiz-fehler").textContent.includes("nicht gespeichert")};""")
        self.assertEqual(r, {"text": "Termin um zehn", "zu": False, "meldung": True})

    def test_notiz_ueber_mitternacht_bleibt_beim_tag(self):
        """Notiz vor Mitternacht geöffnet, danach gespeichert: Sie gehört zum Tag, an dem sie begann, nicht zum neuen."""
        r = self.probe("""const tag = zeitHeuteIso(); __klick("#hk-notiz-knopf"); __tippen("#hk-notiz-text", "Nachtschicht");
          const D = Date, plus = 86400000; window.Date = class extends D { constructor(...a) { a.length ? super(...a) : super(D.now() + plus); } static now() { return D.now() + plus; } };
          tagWechselPruefen(); if (zeitHeuteIso() === tag) throw new Error("Aufbau: Tag nicht gewechselt");
          __klick("#hk-notiz-ok"); await __pause(300); await __ruhig();
          return {tag, gesendet: __gesendet.filter(x => x.m === "PUT" && x.u.endsWith("/tag")).map(x => x.daten.datum)};""")
        self.assertEqual(r["gesendet"], [r["tag"]])

    GEHEN_BLATT = """await __bis(() => stempelDaten?.laeuft, "Uhr läuft nicht"); gehenVergessenBlatt(0); __tippen("#gv-ende", "16:07"); """

    def test_gehen_vergessen_fragt_vor_dem_verwerfen(self):
        """„Gehen vergessen?“ mit getippter Uhrzeit: Esc verwirft sie nicht ungefragt (wie die anderen Blätter der Stempeluhr)."""
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        r = self.probe(self.GEHEN_BLATT + """document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); await __pause(200);
          const frage = !!document.querySelector("#frage-nein"); if (frage) __klick("#frage-nein");
          return {frage, wert: document.querySelector("#blatt.auf #gv-ende")?.value};""")
        self.assertEqual(r, {"frage": True, "wert": "16:07"})

    def test_gehen_vergessen_mehr_nimmt_die_uhrzeit_mit(self):
        """„Mehr“ öffnet das ausführliche Blatt: Die getippte Uhrzeit steht dort als Ende (oder die App fragt vorher)."""
        self.gut("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        r = self.probe(self.GEHEN_BLATT + """__klick("#gv-mehr"); await __pause(200);
          return document.querySelector("#frage-nein") ? "16:07" : document.querySelector("#s-ende")?.value;""")
        self.assertEqual(r, "16:07")

    def test_zurueck_schliesst_erst_die_rueckfrage(self):
        """Zurück bei geändertem Tag-Blatt: erst die Rückfrage, noch einmal Zurück behält Blatt, Eingabe und Seite."""
        r = self.probe(f"""const vorher = location.hash; tagBearbeiten("{ALTER_TAG}"); await __bis(() => document.querySelector("#blatt #e-notiz"), "Blatt fehlt"); await __ruhig();
          __tippen("#blatt #e-notiz", "bleibt"); history.back(); await __bis(() => document.querySelector("#frage-nein"), "keine Rückfrage");
          history.back(); await __pause(400);
          return {{wert: document.querySelector("#blatt.auf #e-notiz")?.value, gleich: location.hash === vorher}};""")
        self.assertEqual(r, {"wert": "bleibt", "gleich": True})


@MIT_BROWSER
class Kontrastmodus(MitSeite):
    """Windows-Kontrastmodus (forced-colors), Folgepunkte aus doku/ampel-hell-kontrast-2412.md."""

    def test_fokus_am_aktuellen_reiter_sichtbar(self):
        """Der aktuelle Eintrag der Tableiste trägt schon einen Umriss; mit Tastaturfokus muss er deutlich anders aussehen: andere Farbe
        oder mindestens 2 px mehr Breite oder Abstand."""
        r = self.probe("""if (!matchMedia("(forced-colors: active)").matches) throw new Error("Aufbau: Kontrastmodus fehlt");
          const a = document.querySelector("#nav a.on"), lesen = () => { const s = getComputedStyle(a); return [s.outlineColor, parseFloat(s.outlineWidth), parseFloat(s.outlineOffset), s.outlineStyle]; };
          document.activeElement?.blur(); const ohne = lesen(); a.focus({focusVisible: true}); await __pause(300);
          if (!a.matches(":focus-visible")) throw new Error("Aufbau: kein sichtbarer Fokus");
          return {ohne, mit: lesen()};""", medien=KONTRASTMODUS)
        (farbe, breite, abstand, art), (farbe_f, breite_f, abstand_f, art_f) = r["ohne"], r["mit"]
        self.assertTrue(farbe != farbe_f or art != art_f or abs(breite - breite_f) >= 2 or abs(abstand - abstand_f) >= 2, r)

    def test_notizknopf_text_nicht_am_rand(self):
        """Knopf „Notiz“ der Karte Heute: Symbol und Text halten Abstand zum Umriss, den der Kontrastmodus um jeden Knopf zeichnet."""
        for breite in (375, HANDY, RECHNER):
            with self.subTest(breite=breite):
                r = self.probe("""const k = document.querySelector("#hk-notiz-knopf"), b = k.getBoundingClientRect(), t = k.querySelector("span").getBoundingClientRect(), s = k.querySelector("svg").getBoundingClientRect();
                  if (parseFloat(getComputedStyle(k).outlineWidth) < 1) throw new Error("Aufbau: Knopf ohne Umriss");
                  return [s.left - b.left, b.right - t.right];""", breite=breite, medien=KONTRASTMODUS)
                self.assertGreaterEqual(min(r), RAND_LUFT, r)


@MIT_NODE
class DatumsgrenzenInNode(unittest.TestCase):
    """stempeluhr.js an Jahreswechsel, Schaltjahr und Mitternacht (feste Uhr der Hilfe node: 18.11.2026, 12:00)."""

    def gehen_am(self, start: str, ende: str, mitternacht: bool = True) -> str:
        """gehenAm(ende) für eine Uhr, die am Tag start um 22:00 begann."""
        return node(f"gehenAm({json.dumps(ende)})", konfig={"stempel_mitternacht": mitternacht}, stempel=laeuft("22:00", start), lauf_min=None)

    def test_ende_nach_mitternacht_faellt_auf_den_naechsten_tag(self):
        for start, erwartet in (("2025-12-31", "01.01.2026"), ("2024-02-28", "29.02.2024"), ("2024-02-29", "01.03.2024"), ("2025-02-28", "01.03.2025")):
            with self.subTest(start=start):
                self.assertEqual(self.gehen_am(start, "00:00"), erwartet)

    def test_ohne_regel_bleibt_es_der_tag_des_beginns(self):
        self.assertEqual(self.gehen_am("2025-12-31", "00:00", mitternacht=False), "31.12.2025")

    def test_gleiche_minute_wie_der_beginn_ist_derselbe_tag(self):
        self.assertEqual(self.gehen_am("2025-12-31", "22:00"), "31.12.2025")

    def test_vorschlag_bei_null_soll_leer_und_nie_nach_mitternacht(self):
        """0 Minuten Soll (Feiertag, Elternzeit): kein Vorschlag; sonst höchstens 23:59."""
        self.assertEqual(node("[gehenVorschlag(480, 0, 1439, [[0, 0, 1]]), gehenVorschlag(1380, 240, 1439, [[0, 0, 1]])]"), ["", "23:59"])

    def test_erneuter_versuch_nie_mit_der_zeit_von_gestern(self):
        """„Mit hh:mm erneut versuchen“: am Neujahrstag nicht mit der Zeit vom 31.12., am selben Tag schon."""
        aufruf = ("[erneutZeit(new D(2026, 11, 31, 23, 59), new D(2027, 0, 1, 0, 1)), erneutZeit(new D(2028, 1, 29, 0, 0), new D(2028, 1, 29, 0, 1)),"
                  " erneutZeit(new D(2027, 0, 1, 0, 2), new D(2027, 0, 1, 0, 1))]")
        self.assertEqual(node(aufruf), ["", "00:00", ""])


class NotizRoute(MitSeite):
    """PUT /api/tag, der Weg der Notiz der Karte Heute."""

    def notiz(self, datum: str) -> str:
        """Gespeicherte Anmerkung des Tages, ohne Tag leer."""
        tag = self.tage().get(datum)
        return tag.notiz if tag else ""

    def test_nur_mit_json_kopf_und_eigener_herkunft(self):
        daten = {"datum": ANDERER_TAG, "art": "", "ho": "01:00", "notiz": "fremd"}
        fremd = {"Content-Type": "application/json", "Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"}
        for kopf in ({"Content-Type": "text/plain"}, fremd):
            with self.subTest(kopf=kopf):
                self.assertGreaterEqual(testhilfen.json_anfrage(self.port, "PUT", "/api/tag", daten, kopf)[0], 400)
                self.assertNotIn(ANDERER_TAG, self.tage())

    def test_datumsgrenzen(self):
        """Schalttag und Silvester gehen, 29.02. ohne Schaltjahr und Jahre außerhalb 1970 bis 2200 nicht; die Antwort zitiert die Eingabe nie."""
        for datum in ("2028-02-29", "2026-12-31", "2027-01-01"):
            with self.subTest(datum=datum):
                self.gut("PUT", "/api/tag", {"datum": datum, "art": "", "ho": "00:01", "notiz": "ok"})
                self.assertEqual(self.notiz(datum), "ok")
        for datum in ("2027-02-29", "1969-12-31", "2201-01-01", BOESE):
            with self.subTest(datum=datum):
                status, antwort = self.js("PUT", "/api/tag", {"datum": datum, "art": "", "ho": "00:01"})
                self.assertEqual(status, 400)
                self.assertNotIn(BOESE, json.dumps(antwort, ensure_ascii=False))

    def test_laenge_der_notiz(self):
        """Genau die Grenze bleibt ganz, darüber speichert der Dienst nie mehr als die Grenze."""
        for laenge in (NOTIZ_MAX, NOTIZ_MAX + 1):
            with self.subTest(laenge=laenge):
                self.js("PUT", "/api/tag", {"datum": ALTER_TAG, "art": "", "ho": "08:00", "notiz": "x" * laenge})
                self.assertEqual(len(self.notiz(ALTER_TAG)), NOTIZ_MAX)


if __name__ == "__main__":
    unittest.main()
