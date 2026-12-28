# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hänger beim Start der Web-App ohne Server (Befund 23.11.2026): GitHub ohne Antwort blockierte den Rechenkern, der Folgestart wartete auf das
Update des Dienst-Skripts, „Neu laden“ wartete ohne Obergrenze. Geprüft: Zeitlimit der Browser-Anfrage, Start-Wächter, Folgestart ohne Warten
auf register(), Obergrenze von neuLaden und der Knopf „Neu laden“ bei 503."""
import os
import shutil
import sys
import types
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from daten import sicherung  # noqa: E402
from webtext import lesen  # noqa: E402
from test_webupdate import funktion  # noqa: E402
from tests.testhilfen import node_json as node  # noqa: E402

MOBIL = os.path.join(HIER, "..", "mobil", "web")


class BrowserAnfrageMitZeitlimit(unittest.TestCase):
    """sicherung._browser_anfrage setzt das Zeitlimit der Anfrage; ein Abbruch wird wie heute zu GitHubFehler."""

    def lauf(self, senden):
        """Ruft GitHubZiel._holen wie in Pyodide auf (nachgebautes js.XMLHttpRequest); senden(x) spielt die Antwort. Liefert die Anfrage-Attrappe."""
        class Anfrage:
            """Ersatz für XMLHttpRequest, der Öffnen und Senden mitschreibt."""
            status, responseText, timeout = 200, "{}", 0

            @staticmethod
            def new():
                """Liefert die Ersatz-Anfrage."""
                return x

            def open(self, *a):
                """Merkt die Angaben beim Öffnen."""
                self.offen = a

            def setRequestHeader(self, name, wert):
                """Nimmt Kopfzeilen an und tut nichts."""
                pass

            def send(self, koerper):
                """Merkt das Zeitlimit beim Senden und reicht die Anfrage weiter."""
                self.timeout_beim_senden = self.timeout
                senden(self)
        x = Anfrage()
        with mock.patch.dict(sys.modules, {"js": types.SimpleNamespace(XMLHttpRequest=Anfrage)}), mock.patch.object(sys, "platform", "emscripten"):
            sicherung.GitHubZiel("konto/repo", "geheim", warten=15.0)._holen()
        return x

    def test_zeitlimit_vor_dem_senden_gesetzt(self):
        x = self.lauf(lambda x: None)
        self.assertEqual(x.timeout_beim_senden, 15000)
        self.assertIs(x.offen[2], False)                                   # weiter synchron im Arbeitsfaden

    def test_abbruch_wird_githubfehler_ohne_token(self):
        def abbrechen(x):
            """Ersatz für das Senden: wirft den Zeitüberschreitungs-Fehler wie der Browser."""
            raise RuntimeError("TimeoutError: The operation timed out.")   # so wirft der Browser nach Ablauf des Zeitlimits
        with self.assertRaises(sicherung.GitHubFehler) as f:
            self.lauf(abbrechen)
        self.assertNotIn("geheim", str(f.exception))

    def test_zu_grosse_antwort_wird_abgewiesen(self):
        """Wie der native Weg: Eine Antwort über MAX_KLAR gilt nicht, die Meldung sagt warum (Sicherheitsfund S3)."""
        def gross(x):
            """Ersatz für das Senden: eine gültige, aber zu große JSON-Antwort."""
            x.responseText = '{"a": "' + "x" * 20 + '"}'
        with mock.patch.object(sicherung, "MAX_KLAR", 10), self.assertRaises(sicherung.GitHubFehler) as f:
            self.lauf(gross)
        self.assertEqual(str(f.exception), sicherung.GITHUB_ZU_GROSS)


# Attrappen für start.js: Seite, Dienst-Skript, Sperren und Rechenkern. HAENGT: register() oder der Rechenkern antworten nie.
# Erststart: Nach register() steuert das eigene Dienst-Skript die Seite (wie nach „ready“ und clients.claim), außer mit INSTALL:
# "haengt" (Dateien laden ohne Ende) oder "redundant" (Installation scheitert); „ready“ kommt dann nie. MERKER: Der Start hat schon einmal selbst neu geladen (sessionStorage).
START_UMGEBUNG = """
const p = {entfernt: false, reload: 0, knoepfe: 0, fehler: false};
const sitzung = MERKER ? {ho_start_neu: "1"} : {};
globalThis.sessionStorage = {getItem: k => sitzung[k] ?? null, setItem: (k, v) => { sitzung[k] = v; }, removeItem: k => { delete sitzung[k]; }};
class El {
  constructor(tag) { this.tag = tag; this.dataset = {}; this.textContent = ""; const k = this.klassen = new Set(); this.classList = {add: c => { k.add(c); if (c === "fehler") p.fehler = true; }, remove: c => k.delete(c), contains: c => k.has(c)}; }
  setAttribute() {}
  focus() {}
  set innerHTML(h) { this.textEl = new El("p"); this.knopfEl = new El("div"); }
  querySelector(s) { return s === "#start-text" ? this.textEl : this.knopfEl; }
  replaceChildren(...k) { p.knoepfe = k.length; p.knopf = k[0] && k[0].textContent; }
  remove() { p.entfernt = true; }
  appendChild(k) { if (k.tag === "script") setTimeout(() => k.onload && k.onload(), 0); }
}
const body = new El("body"); body.dataset.skripte = "a.js"; body.children = [];   // seiteSperren (start.js) läuft über die Kinder des Körpers
globalThis.document = {createElement: t => new El(t), body, documentElement: new El("html"), currentScript: {src: "https://x.test/start.js?v=1"}, cookie: ""};
globalThis.window = globalThis; globalThis.top = globalThis; globalThis.self = globalThis; globalThis.isSecureContext = true; globalThis.indexedDB = {};
globalThis.location = {href: "https://x.test/", pathname: "/", search: "", reload: () => p.reload++};
const ablage = {}; globalThis.localStorage = {getItem: k => ablage[k] ?? null, setItem: (k, v) => { ablage[k] = v; }};
const nie = () => new Promise(() => {});
Object.defineProperty(globalThis, "navigator", {configurable: true, value: {
  locks: {request: (n, o, f) => f({})},
  serviceWorker: {controller: ERSTSTART ? null : {scriptURL: "https://x.test/sw.js"}, ready: INSTALL ? nie() : Promise.resolve(),
    register: () => REGISTER_HAENGT ? nie() : Promise.resolve(registrierung()),
    getRegistration: async () => ({waiting: null}), addEventListener() {}, startMessages() {}}}});
function registrierung() {
  if (INSTALL) return {installing: {state: "installing", addEventListener(t, f) { if (INSTALL === "redundant") setTimeout(() => { this.state = "redundant"; f(); }, 0); }},
    waiting: null, addEventListener() {}};
  if (ERSTSTART) navigator.serviceWorker.controller = {scriptURL: "https://x.test/sw.js"};
  return {installing: null, waiting: null, addEventListener() {}};
}
globalThis.Worker = class { constructor() { if (KERN === "bereit") setTimeout(() => this.onmessage({data: {art: "bereit", ms: 1}}), 0);
  if (KERN === "fehler") setTimeout(() => this.onmessage({data: {art: "fehler", text: "kaputt"}}), 0); } postMessage() {} };
console.error = () => {};
"""


# Sitzungsspeicher gesperrt (Zugriff wirft) oder nicht vorhanden; p.merker liest danach die Attrappe, nicht sessionStorage.
SITZUNG_SPERREN = {"wirft": 'Object.defineProperty(globalThis, "sessionStorage", {configurable: true, get() { throw new Error("gesperrt"); }});',
                   "fehlt": "delete globalThis.sessionStorage;"}


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class StartDerWebApp(unittest.TestCase):
    """mobil/web/start.js: Folgestart wartet nicht auf register(); hängt er trotzdem, erscheint nach START_WAECHTER_MS „Neu laden“."""

    def setUp(self):
        """Liest start.js der Handy-App und prüft, dass es genau einen Start-Wächter mit 25 s gibt."""
        self.start = lesen("start.js", MOBIL)
        self.assertIn("const START_WAECHTER_MS = 25000;", self.start)
        self.assertEqual(self.start.count("waechter = setTimeout("), 1)                 # lauf() stellt genau diesen Wächter auf die Schein-Uhr

    def lauf(self, erststart=False, register_haengt=True, kern="bereit", fertig="true", install="", merker=False, verstrichen_ms=None,
             sitzung="", vorschau=False) -> dict:
        """Führt start.js mit Attrappen aus und liefert den Zustand der Starttafel, nachdem der Start-Wächter abgelaufen ist.
        Der Wächter läuft auf einer Schein-Uhr: Erst wenn er gestellt ist und die Bedingung fertig (JS über p, etwa „p.entfernt“) gilt,
        höchstens WARTEN_BIS_S echte Sekunden, läuft seine Frist ab. Warum: Mit echter 100-ms-Frist kam der Wächter unter Last (40 Prozesse
        auf 16 Kernen, 28.11.2026) vor dem Ende eines Folgestarts, der gar nicht auf register() wartete (fehler True statt False).
        Die Frist für register() beim ersten Start ist auf 50 ms verkürzt (echte Uhr). p.merker: der Merker „schon einmal neu geladen“ danach.
        verstrichen_ms: nur Fristen bis zu dieser Dauer laufen ab (ohne: alle); p.fristen: die gestellten Fristen in ms.
        sitzung: "wirft" (Zugriff auf sessionStorage wirft, etwa gesperrter Speicher) oder "fehlt" (kein sessionStorage)."""
        self.assertIn("const REGISTER_MS = 15000;", self.start)
        start = self.start.replace("waechter = setTimeout(", "waechter = waechterUhr(").replace("const REGISTER_MS = 15000;", "const REGISTER_MS = 50;")
        return node(f"""const ERSTSTART = {str(erststart).lower()}, REGISTER_HAENGT = {str(register_haengt).lower()}, KERN = "{kern}";
const INSTALL = "{install}", MERKER = {str(merker).lower()}, VERSTRICHEN = {verstrichen_ms if verstrichen_ms is not None else "Infinity"};
const WARTEN_BIS_S = 10, waechterFristen = [], echtLoeschen = clearTimeout;
const waechterUhr = (f, ms) => waechterFristen.push({{f, ms}}) && -waechterFristen.length;   // negative Nummer: Frist der Schein-Uhr
globalThis.clearTimeout = n => {{ if (n < 0) waechterFristen[-n - 1] = null; else echtLoeschen(n); }};
{START_UMGEBUNG}
{SITZUNG_SPERREN.get(sitzung, "")}
{"body.dataset.vorschau = '';" if vorschau else ""}
{start}
const echt = ms => new Promise(ok => setTimeout(ok, ms));
(async () => {{
  for (const t0 = Date.now(); !(waechterFristen.length && ({fertig})) && Date.now() - t0 < WARTEN_BIS_S * 1000;) await echt(5);
  p.gestellt = waechterFristen.length > 0;
  p.fristen = waechterFristen.map(w => w && w.ms);
  waechterFristen.forEach(w => w && w.ms <= VERSTRICHEN && w.f());
  await echt(0);
  p.merker = sitzung.ho_start_neu ?? null; p.aus = body.__tafel.klassen.has("aus"); p.text = body.__tafel; console.log(JSON.stringify(p)); process.exit(0);
}})();""".replace(
            "document.body.appendChild(tafel);", "document.body.appendChild(tafel); body.__tafel = tafel;").replace(
            "p.text = body.__tafel;", "p.text = body.__tafel.textEl.textContent;"))

    def test_folgestart_wartet_nicht_auf_register(self):
        p = self.lauf(fertig="p.entfernt")
        self.assertEqual((p["gestellt"], p["entfernt"], p["fehler"], p["reload"]), (True, True, False, 0))   # Wächter danach still

    def test_haengender_folgestart_laedt_einmal_selbst_neu(self):
        """Fehler 19.12.2026 (Web-App 180 s ohne Übersicht, einzeln wiederholt grün): Ein einmaliger Hänger löst sich mit einem neuen Laden;
        ohne Person am Gerät (Prüflauf, Handy in der Tasche) lädt der Start das einmal selbst."""
        p = self.lauf(register_haengt=False, kern="haengt")
        self.assertEqual((p["entfernt"], p["fehler"], p["reload"], p["merker"]), (False, False, 1, "1"))

    def test_haengender_folgestart_nach_neu_laden_zeigt_neu_laden(self):
        p = self.lauf(register_haengt=False, kern="haengt", merker=True)
        self.assertEqual((p["entfernt"], p["fehler"], p["reload"], p["text"], p["knopf"]),
                         (False, True, 0, "Der Start dauert zu lange. Bitte neu laden.", "Neu laden"))

    def test_gelungener_start_loescht_den_merker(self):
        p = self.lauf(fertig="p.entfernt", merker=True)
        self.assertEqual((p["entfernt"], p["merker"]), (True, None))       # der nächste Hänger darf wieder einmal selbst neu laden

    def test_erststart_haengender_kern_laedt_einmal_selbst_neu(self):
        """Nach dem Einrichten des Dienst-Skripts kommen Rechenkern und Oberfläche aus dem Gerät: Der Wächter gilt dann wie beim Folgestart,
        statt nur den Knopf zu zeigen (vorher stand die Tafel ohne Ende, solange niemand tippte)."""
        p = self.lauf(erststart=True, register_haengt=False, kern="haengt", fertig="waechterFristen.length > 1")
        self.assertEqual((p["fehler"], p["reload"], p["merker"]), (False, 1, "1"))
        self.assertEqual(p["fristen"][-1], 120000)                         # ERSTSTART_MS: Pyodide ohne Code-Cache, app.zip, Import

    def test_erststart_langsamer_kern_laedt_nicht_neu(self):
        """Erster Start auf einem schwachen Handy: Der Rechenkern braucht länger als die 25 s des Folgestarts, aber weniger als ERSTSTART_MS.
        Kein Neuladen, keine rote Meldung."""
        p = self.lauf(erststart=True, register_haengt=False, kern="haengt", fertig="waechterFristen.length > 1", verstrichen_ms=25000)
        self.assertEqual((p["fehler"], p["reload"], p["merker"]), (False, 0, None))

    def test_folgestart_bleibt_bei_25_s(self):
        p = self.lauf(register_haengt=False, kern="haengt", verstrichen_ms=25000)
        self.assertEqual((p["fristen"], p["reload"]), ([25000], 1))

    def test_ohne_sitzungsspeicher_kein_neu_laden(self):
        """Wirft sessionStorage (gesperrter Speicher) oder fehlt er, gibt es keinen Merker gegen eine Schleife: gleich die Meldung, nie neu laden."""
        for sitzung in ("wirft", "fehlt"):
            with self.subTest(sitzung=sitzung):
                p = self.lauf(register_haengt=False, kern="haengt", sitzung=sitzung)
                self.assertEqual((p["fehler"], p["reload"], p["text"], p["knopf"]),
                                 (True, 0, "Der Start dauert zu lange. Bitte neu laden.", "Neu laden"))

    def test_erststart_zweiter_haenger_meldet(self):
        p = self.lauf(erststart=True, register_haengt=False, kern="haengt", merker=True, fertig="waechterFristen.length > 1")
        self.assertEqual((p["fehler"], p["reload"], p["text"]), (True, 0, "Der Start dauert zu lange. Bitte neu laden."))

    def test_erststart_register_haengt_meldet(self):
        """register() lädt sw.js (wenige KB): Antwortet das Netz nicht, meldet der Start nach REGISTER_MS, statt ohne Ende zu warten."""
        p = self.lauf(erststart=True, fertig="p.fehler")
        self.assertEqual((p["fehler"], p["knopf"]), (True, "Neu laden"))
        self.assertTrue(p["text"].startswith("Die App lässt sich gerade nicht starten."), p["text"])

    def test_erststart_gescheiterte_installation_meldet(self):
        p = self.lauf(erststart=True, register_haengt=False, install="redundant", fertig="p.fehler")
        self.assertEqual((p["fehler"], p["reload"], p["knopf"]), (True, 0, "Neu laden"))

    def test_genauere_meldung_bleibt_stehen(self):
        p = self.lauf(register_haengt=False, kern="fehler", fertig="p.fehler")
        self.assertTrue(p["text"].startswith("Die App lässt sich gerade nicht starten."), p["text"])   # nicht „Der Start dauert zu lange“
        self.assertNotIn("kaputt", p["text"])                       # die Technik steht nur in der Konsole (Debugging 29.11.2026, oberflaeche2)

    def test_fehlertafel_bleibt_ueber_der_vorschau_sichtbar(self):
        """Kommt halt() vor dem Ende des Ladens der Oberfläche, darf die Vorschau-Regel die Fehlertafel nicht wieder ausblenden."""
        p = self.lauf(register_haengt=False, kern="fehler", fertig="p.fehler", vorschau=True)
        self.assertEqual((p["fehler"], p["aus"]), (True, False))

    def test_erster_start_beobachtet_das_update_nach_ready(self):
        """Ein Update, das schon in der Sitzung des allerersten Starts scheitert, zeigt die Leiste: Nach „ready“ hängt dienstAnmelden updateBeobachten an."""
        kopf = self.start.index("async function dienstAnmelden()")
        rumpf = self.start[kopf:self.start.index("function leisteZeigen")]
        self.assertIn("updateBeobachten(reg)", rumpf)
        self.assertLess(rumpf.index("navigator.serviceWorker.ready"), rumpf.index("updateBeobachten(reg)"))

    def test_erststart_waechter_zeigt_nur_knopf(self):
        p = self.lauf(erststart=True, register_haengt=False, install="haengt")      # Netzphase: lädt die ganze App, langsamer Mobilfunk ist kein Fehler
        self.assertEqual((p["fehler"], p["entfernt"], p["reload"], p["knopf"]), (False, False, 0, "Neu laden"))   # lädt weiter, nur auf Klick neu
        self.assertIn("einmalig", p["text"])                                            # der Ladetext bleibt
        self.assertIn("länger als üblich", p["text"])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class NeuLadenMitObergrenze(unittest.TestCase):
    """grundlage.js: neuLaden wartet höchstens NEU_LADEN_HOECHSTENS_MS; bei 503 zeigt die Fehlerseite „Neu laden“."""

    def setUp(self):
        """Liest grundlage.js."""
        self.js = lesen("grundlage.js")

    def konstante(self, name: str) -> str:
        """Zeile der Konstante name aus grundlage.js."""
        return next(z for z in self.js.splitlines() if z.startswith(f"const {name} = "))

    def test_hoechstens_fuenf_sekunden(self):
        self.assertTrue(self.konstante("NEU_LADEN_HOECHSTENS_MS").startswith("const NEU_LADEN_HOECHSTENS_MS = 5000;"))
        teile = "\n".join([self.konstante("NEU_LADEN_WARTEN_MS"), "const NEU_LADEN_HOECHSTENS_MS = 300;", funktion(self.js, "neuLaden")])
        p = node(f"""let netzLaeuft = true, SCHREIBEN_OFFEN = 1, rueckId = null; const p = {{reload: 0}};
const location = {{reload: () => p.reload++}}, seitenCacheLeeren = () => {{}}, rueckSchliessen = () => {{}};
{teile}
(async () => {{ const l = neuLaden(); await new Promise(ok => setTimeout(ok, 100)); p.vorher = p.reload; await l; console.log(JSON.stringify(p)); }})();""")
        self.assertEqual((p["vorher"], p["reload"]), (0, 1))              # wartet erst, lädt dann trotz hängendem Sync

    def test_knopf_nur_bei_nicht_bereit(self):
        teile = "\n".join([self.konstante("NICHT_BEREIT_STATUS"), self.konstante("neuLadenKnopf")])
        p = node(f"""const kl = n => `data-klick="${{n}}"`;
{teile}
console.log(JSON.stringify([neuLadenKnopf({{status: 503}}), neuLadenKnopf({{status: 500}}), neuLadenKnopf({{}})]));""")
        self.assertEqual(p, ['<button class="btn" data-klick="neuLaden">Neu laden</button>', "", ""])
        self.assertIn("neuLadenKnopf(e) ||", self.js)                     # die Fehlerseite (fehlerKnoepfe) nutzt ihn


def zeile(js: str, name: str) -> str:
    """Zeile der Konstante name (const name = …) aus js."""
    return next(z for z in js.splitlines() if z.lstrip().startswith(f"const {name} = "))


# Fetch-Attrappe: antwortet nie, bricht aber wie der Browser ab, wenn das Signal abbricht. SPUR merkt jeden Abruf; aus() gibt das Ergebnis aus und beendet.
HAENGENDES_NETZ = """
const SPUR = [], halten = setInterval(() => {}, 1000);                 // AbortSignal.timeout hält node nicht am Leben
const aus = x => { console.log(JSON.stringify(x)); process.exit(0); };
const fetch = (url, o = {}) => { SPUR.push(String(url)); return new Promise((_, f) => o.signal && o.signal.addEventListener("abort", () => f(new Error("abgebrochen")))); };
"""


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class NetzAbrufMitZeitlimit(unittest.TestCase):
    """Rest aus dem Befund „Start hängt“ (Nächstes Release, 23.11.2026): Netz-Abrufe hängen nicht ewig. sw.js: Zeitlimit nur bis zur Antwort (Kopf),
    damit der erste Download des Rechenkerns nicht abbricht; GET an den Rechenkern höchstens 20 s, solange er nicht noch lädt."""

    def setUp(self):
        """Liest sw.js der Handy-App und grundlage.js."""
        self.sw = lesen("sw.js", MOBIL)
        self.js = lesen("grundlage.js")

    def test_sw_holen_bricht_ab_wenn_netz_haengt(self):
        self.assertIn("const KOPF_WARTEN_MS = 15000;", self.sw)
        p = node(f"""{HAENGENDES_NETZ}
const KOPF_WARTEN_MS = 50;
{funktion(self.sw, "holen")}
const t = Date.now();
holen("rechenkern.wasm", {{cache: "no-cache"}}).then(() => aus({{ok: true}}), e => aus({{fehler: e.message, ms: Date.now() - t}}));""")
        self.assertEqual(p["fehler"], "abgebrochen")
        self.assertLess(p["ms"], 1000)

    def test_sw_holen_bricht_den_koerper_nicht_ab(self):
        p = node(f"""const fetch = async (url, o) => ({{signal: o.signal, cache: o.cache}});    // Antwort (Kopf) sofort da, Körper läuft weiter
const KOPF_WARTEN_MS = 50;
{funktion(self.sw, "holen")}
(async () => {{ const a = await holen("rechenkern.wasm", {{cache: "no-cache"}}); await new Promise(ok => setTimeout(ok, 200));
  console.log(JSON.stringify({{abgebrochen: a.signal.aborted, cache: a.cache}})); }})();""")
        self.assertEqual(p, {"abgebrochen": False, "cache": "no-cache"})

    def test_sw_seitenaufruf_ohne_init_wenn_browser_ablehnt(self):
        # Ältere WebKit/Chrome werfen bei fetch(Seitenaufruf, {signal}) einen TypeError: dann ohne Zusatz laden
        p = node(f"""const fetch = async (a, o) => {{ if (o) throw new TypeError("navigate mode"); return "geladen"; }};
const KOPF_WARTEN_MS = 50;
{funktion(self.sw, "holen")}
holen({{mode: "navigate"}}).then(a => console.log(JSON.stringify(a)), e => console.log(JSON.stringify(e.message)));""")
        self.assertEqual(p, "geladen")

    def test_sw_laedt_nur_ueber_holen(self):
        self.assertEqual(self.sw.count("fetch("), 2)                                    # nur in holen(): Einlagern und Netz-Ersatz haben das Zeitlimit
        self.assertIn('await holen(BASIS + (datei === "index.html" ? "" : datei), { cache: "no-cache" });', self.sw)
        self.assertIn(".then(a => a || holen(ev.request))).catch(() =>", self.sw)                       # Lücke im Lager ohne Netz: Hinweisseite statt Fehlerseite des Browsers
        self.assertIn("LAGER_LUECKE", self.sw)
        self.assertIn("status: 503", self.sw)                                                          # Hinweisseite nur für Seitenaufrufe, sonst Response.error()
        self.assertIn("Bitte mit Internet verbinden und die Seite neu laden.", self.sw)                # ehrlicher Satz: nichts lädt von selbst neu
        self.assertNotIn("dann wird sie neu geladen", self.sw)
        self.assertIn("<!doctype html><html lang=de>", self.sw)                                        # Screenreader: Sprache der Hinweisseite

    def einlagern_mit_frist(self, einlagern: str) -> dict:
        """Führt einlagernMitFrist() mit einer Attrappe von einlagern() und 50 ms Frist aus; ein eigener Wächter meldet nach 1 s „haengt“."""
        return node(f"""{HAENGENDES_NETZ}
setTimeout(() => aus({{haengt: true}}), 1000);
const EINLAGERN_HOECHSTENS_MS = 50;
const einlagern = {einlagern};
{funktion(self.sw, "einlagernMitFrist")}
const t = Date.now();
einlagernMitFrist().then(() => aus({{ok: true}}), e => aus({{fehler: e.message, ms: Date.now() - t}}));""")

    def test_sw_einlagern_hat_eine_gesamtfrist(self):
        """Befund 19.12.2026 (Netzphase des ersten Starts ohne Gesamtfrist): holen() begrenzt nur den Kopf. Stockt danach der Körper (Rechenkern,
        Mobilfunk), wartete die Installation ewig, und start.js meldete nie etwas. Jetzt scheitert sie nach der Frist; start.js meldet dann wie bei jeder
        gescheiterten Installation."""
        p = self.einlagern_mit_frist("() => fetch(\"pyodide.asm.wasm\", {})")    # Körper kommt nie
        self.assertEqual(p.get("fehler"), "Die App wurde nicht rechtzeitig geladen.")
        self.assertLess(p["ms"], 1000)

    def test_sw_einlagern_in_der_frist_bleibt_gleich(self):
        self.assertEqual(self.einlagern_mit_frist("async () => {}"), {"ok": True})
        p = self.einlagern_mit_frist("async () => { throw new Error(\"Datei fehlt: app.zip\"); }")
        self.assertEqual(p.get("fehler"), "Datei fehlt: app.zip")

    def test_sw_gesamtfrist_wie_warten_ms_und_bei_der_installation(self):
        self.assertIn("const EINLAGERN_HOECHSTENS_MS = WARTEN_MS;", self.sw)
        self.assertEqual(zeile(self.sw, "WARTEN_MS"), "const WARTEN_MS = 120000;" + zeile(self.sw, "WARTEN_MS").split(";", 1)[1])
        self.assertIn('self.addEventListener("install", ev => ev.waitUntil(einlagernMitFrist()));', self.sw)

    def fragen(self, methode: str, wartet: bool, navigate: bool = False) -> dict:
        """Führt fragen() aus sw.js mit verkürzten Fristen (GET 50 ms, sonst 400 ms) aus; das Fenster antwortet nie, meldet aber auf Wunsch WARTET.
        Liefert, ob die Anfrage nach 200 ms (Schein-Uhr) abgebrochen ist."""
        fenster = "{postMessage: (n, [port]) => " + ("port.postMessage(WARTET)" if wartet else "{}") + "}"
        # Schein-Uhr statt echter Fristen: Unter Last feuerte die echte 50-ms-Frist vor der Zustellung von WARTET über den MessageChannel.
        # So kommt WARTET sicher zuerst an (falls gesendet), danach vergehen genau 200 ms.
        return node(f"""{zeile(self.sw, "WARTET")}
const WARTEN_MS = 400, WARTEN_GET_MS = 50, VERGANGEN_MS = 200, uhr = [];
const setTimeout = (f, ms) => uhr.push({{f, ms}}), clearTimeout = n => {{ if (n) uhr[n - 1].f = null; }};
const FENSTER_TAKT_MS = 1, setInterval = () => 0, clearInterval = () => {{}};                 // das Fenster bleibt hier immer da
const echt = ms => new Promise(ok => globalThis.setTimeout(ok, ms));
{funktion(self.sw, "fragen")}
const p = {{abgebrochen: false}};
fragen({fenster}, {{methode: "{methode}", navigate: {str(navigate).lower()}}}).catch(() => {{ p.abgebrochen = true; }});
(async () => {{
  for (const t0 = Date.now(); uhr.length < {2 if wartet else 1} && Date.now() - t0 < 5000;) await echt(5);   // WARTET stellt die Frist neu
  uhr.filter(z => z.f && z.ms <= VERGANGEN_MS).forEach(z => z.f());
  await echt(0);
  console.log(JSON.stringify(p)); process.exit(0);
}})();""")

    def test_sw_get_wartet_hoechstens_20_s(self):
        self.assertIn("const WARTEN_GET_MS = 20000;", self.sw)
        self.assertIn("const WARTEN_MS = 120000;", self.sw)                             # Schreibzugriffe unverändert
        self.assertEqual(self.fragen("GET", wartet=False), {"abgebrochen": True})
        self.assertEqual(self.fragen("POST", wartet=False), {"abgebrochen": False})

    def test_sw_download_wartet_lange(self):
        # Ein Download (Seitenaufruf, z. B. Jahres-PDF) rechnet in Pyodide länger als 20 s: lange Frist wie Schreibzugriffe
        self.assertEqual(self.fragen("GET", wartet=False, navigate=True), {"abgebrochen": False})
        self.assertIn('navigate: anfrage.mode === "navigate"', self.sw)

    def test_sw_get_wartet_laenger_solange_kern_laedt(self):
        self.assertEqual(self.fragen("GET", wartet=True), {"abgebrochen": False})

    def test_start_meldet_wartet_nur_solange_kern_laedt(self):
        start = lesen("start.js", MOBIL)
        p = node(f"""{zeile(start, "WARTET")}
const NICHT_BEREIT = "x", spur = [], offen = new Map(); let hoerer, fertig;
Object.defineProperty(globalThis, "navigator", {{configurable: true, value: {{serviceWorker: {{addEventListener: (t, f) => {{ hoerer = f; }}, startMessages() {{}}}}}}}});
const personFeststellen = () => "", kekse = () => "", anKern = async () => ({{status: 200}});
{funktion(start, "anfragenAnnehmen", "  ")}
const bereit = new Promise(ok => {{ fertig = ok; }});
const anfrage = () => hoerer({{data: {{art: "anfrage"}}, ports: [{{postMessage: m => spur.push(m)}}]}});
const ruhe = () => new Promise(ok => setTimeout(ok, 10));
(async () => {{ anfragenAnnehmen(bereit, ""); anfrage(); await ruhe(); fertig(1); await ruhe(); anfrage(); await ruhe(); console.log(JSON.stringify(spur)); }})();""")
        self.assertEqual(p, ["wartet", {"status": 200}, {"status": 200}])

    def test_start_meldet_wartet_hinter_laufender_anfrage(self):
        # Ein GET hinter einem laufenden Sync (Rechenkern arbeitet der Reihe nach) wartet zu Recht länger als 20 s
        start = lesen("start.js", MOBIL)
        p = node(f"""{zeile(start, "WARTET")}
const NICHT_BEREIT = "x", spur = [], offen = new Map(); let hoerer;
Object.defineProperty(globalThis, "navigator", {{configurable: true, value: {{serviceWorker: {{addEventListener: (t, f) => {{ hoerer = f; }}, startMessages() {{}}}}}}}});
const personFeststellen = () => "", kekse = () => "";
let weiter; const anKern = () => new Promise(ok => {{ offen.set(1, ok); weiter = () => {{ offen.delete(1); ok({{status: 200}}); }}; }});
{funktion(start, "anfragenAnnehmen", "  ")}
const anfrage = () => hoerer({{data: {{art: "anfrage"}}, ports: [{{postMessage: m => spur.push(m)}}]}});
const ruhe = () => new Promise(ok => setTimeout(ok, 10));
(async () => {{ anfragenAnnehmen(Promise.resolve(), ""); await ruhe(); anfrage(); await ruhe(); anfrage(); await ruhe(); console.log(JSON.stringify(spur)); }})();""")
        self.assertEqual(p, ["wartet"])                                               # erste läuft noch, zweite meldet wartet

    def test_netzsync_haengt_nicht(self):
        self.assertIn("const NETZ_WARTEN_MS = 15000;", self.js)
        p = node(f"""{HAENGENDES_NETZ}
const PLATTFORM = "browser", EIGEN = "/mobil/", syncErlaubt = () => true;
let netzLaeuft = false, NETZ = false, KEINE_ABLAGE = false, rueckId = null; const autoLokal = () => true;
let NETZ_NOCHMAL = false, NETZ_EIGENE = "", NETZ_LISTE = ""; const ablageAbgelaufen = () => false, ablageAbdruck = () => "", syncSymbolLaden = async () => {{}}, ABLAGE_ANMELDUNG = "x", ablageListePruefen = () => {{}}, SEITE_TAKT = 1;   // seit 16.12.2026 (Web-Sync)
var aufPages = () => false, githubNochmal = () => {{}}, netzNochmal = () => {{}}, STAFFEL = [], SERVERFEHLER_AB = 500, WIEDERHOLEN_KENNUNG = "wiederholen";   // Debugging 29.11.2026 (syncwdh): Staffel nach Fehlschlag
const NETZ_WARTEN_MS = 100;
{zeile(self.js, "ABLAGE")}
{zeile(self.js, "netzFrist")}
{zeile(self.js, "ohneNetz")}
{funktion(self.js, "netzSync")}
const t = Date.now();
netzSync().then(s => aus({{s, laeuft: netzLaeuft, ms: Date.now() - t, spur: SPUR}}));""")
        self.assertEqual((p["s"], p["laeuft"], p["spur"]), (None, False, ["../api/ablage"]))
        self.assertLess(p["ms"], 2000)

    def test_netz_entfernen_haengt_nicht(self):
        sync = lesen("seiten/sync.js")
        p = node(f"""{HAENGENDES_NETZ}
const NETZ_WARTEN_MS = 100, api = async () => ({{}}), ablageFehlerText = async () => "";
{zeile(self.js, "ABLAGE")}
{zeile(self.js, "netzFrist")}
{zeile(sync, "SYNC_SERVER_WEG")}
{funktion(sync, "netzEntfernen")}
netzEntfernen("geraet.sync", "pw").then(aus);""")
        self.assertIn("nicht erreichbar", p)

    def test_alle_ablage_abrufe_mit_frist(self):
        sync = lesen("seiten/sync.js")
        for js in (funktion(self.js, "netzSync"), funktion(sync, "netzEntfernen")):
            ablage = [z for z in js.splitlines() if "fetch(ABLAGE" in z]
            self.assertTrue(ablage)
            for z in ablage:
                self.assertIn("signal: netzFrist()", z)


# Attrappen für Sync, Update-Prüfung und Drosselung: Uhr von Hand, Netz an/aus, Ereignisse von Hand.
ZURUECK_UMGEBUNG = """
let JETZT = 1000000, ONLINE = true;
var githubNochmal = () => {}, netzNochmal = () => {}, STAFFEL = [], SERVERFEHLER_AB = 500, WIEDERHOLEN_KENNUNG = "wiederholen";   // Debugging 29.11.2026 (syncwdh): Staffel nach Fehlschlag
Date.now = () => JETZT;
Object.defineProperty(globalThis, "navigator", {configurable: true, value: {get onLine() { return ONLINE; }}});
const HOERER = [], document = {hidden: false, addEventListener: (t, f) => { if (t === "visibilitychange") HOERER.push(f); }};
const zurueck = () => HOERER.forEach(f => f({type: "visibilitychange"}));
"""


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class SyncNachDemZeichnen(unittest.TestCase):
    """Sync (GitHub, Ablage) und Update-Prüfung starten erst nach dem ersten Zeichnen; beim Zurückkehren höchstens einmal je Minute und nie ohne Netz."""

    def setUp(self):
        """Liest grundlage.js und anlauf.js."""
        self.js = lesen("grundlage.js")
        self.anlauf = lesen("anlauf.js")

    def teile(self, *namen) -> str:
        """Funktionen und Konstanten namen aus grundlage.js, hintereinander."""
        return "\n".join(funktion(self.js, n) if f"function {n}(" in self.js else zeile(self.js, n) for n in namen)

    def test_anlauf_startet_automatiken_erst_nach_erster_seite(self):
        self.assertIn("nachErsterSeite(() => { netzAutomatik().finally(githubAutomatik); versionBeobachten(); });", self.anlauf)   # GitHub erst, wenn NETZ bekannt ist
        for n in ("netzAutomatik()", "githubAutomatik", "versionBeobachten();"):
            self.assertEqual(self.anlauf.count(n), 1, n)
        self.assertIn("try { await zeigen(); } finally { ersteSeiteGezeichnet(); }", self.anlauf)   # auch wenn das Zeichnen scheitert

    def test_aufgabe_erst_nach_dem_zeichnen(self):
        self.assertIn("const NACH_ZEICHNEN_MS = 1500;", self.js)
        p = node(f"""const NACH_ZEICHNEN_MS = 50, spur = [];
let ersteSeiteGezeichnet;
{zeile(self.js, "ERSTE_SEITE")}
{zeile(self.js, "nachErsterSeite")}
const ruhe = ms => new Promise(ok => setTimeout(ok, ms));
(async () => {{ nachErsterSeite(() => spur.push("sync")); await ruhe(100); spur.push("gezeichnet"); ersteSeiteGezeichnet();
  await ruhe(10); spur.push("pause"); await ruhe(100); console.log(JSON.stringify(spur)); }})();""")
        self.assertEqual(p, ["gezeichnet", "pause", "sync"])

    def drossel(self, schritte: str) -> list:
        """zurueckGedrosselt mit Attrappen; schritte stellen Uhr und Netz und lösen visibilitychange aus. Liefert die Aufrufe."""
        return node(f"""{ZURUECK_UMGEBUNG}
const spur = [];
{self.teile("ZURUECK_ABSTAND_MS", "ohneNetz", "SICHT_AUFGABEN", "beimSichtwechsel", "zurueckGedrosselt")}
zurueckGedrosselt(() => spur.push(JETZT));
{schritte}
console.log(JSON.stringify(spur));""")

    def test_zurueck_hoechstens_einmal_je_minute(self):
        self.assertEqual(self.drossel("zurueck(); JETZT += 60000; zurueck(); JETZT += 10000; zurueck(); JETZT += 60000; zurueck();"), [1060000, 1130000])

    def test_zurueck_ohne_netz_nichts(self):
        self.assertEqual(self.drossel("JETZT += 60000; ONLINE = false; zurueck(); ONLINE = true; JETZT += 1; zurueck();"), [1060001])

    def test_verstecken_zaehlt_nicht(self):
        self.assertEqual(self.drossel("JETZT += 60000; document.hidden = true; zurueck();"), [])

    def github(self, schluss: str) -> list:
        """githubSync mit Attrappen; liefert die Aufrufe an den Rechenkern."""
        return node(f"""{ZURUECK_UMGEBUNG}
const PLATTFORM = "browser", LETZTER_OFFEN = false, syncErlaubt = () => true, autoLokal = () => true, neuZeichnen = () => {{}}, syncSymbol = () => {{}};
let NETZ = false;
const SPUR = [], api = async (m, p, b) => {{ SPUR.push([m, p]); return m === "GET" ? {{github: true, passwort: true}} : {{letzter: null}}; }};
{self.teile("ohneNetz", "githubSync")}
(async () => {{ {schluss}; console.log(JSON.stringify(SPUR)); }})();""")

    def test_github_automatik_ohne_netz_nichts(self):
        self.assertEqual(self.github("ONLINE = false; await githubSync()"), [])

    def test_github_vom_eigenen_server_nie(self):
        """Web-App vom eigenen Server (NETZ): Ihr Rechenkern erreicht GitHub nicht (server.WORKER_CSP), auch von Hand kein Versuch."""
        self.assertEqual(self.github("NETZ = true; await githubSync(true); await githubSync()"), [])

    def test_github_von_hand_auch_ohne_netz(self):
        self.assertEqual(self.github("ONLINE = false; await githubSync(true)"), [["GET", "/abgleich"], ["POST", "/abgleich/jetzt"]])   # die Meldung erklärt dann den Fehler

    def test_netzsync_ohne_netz_kein_abruf(self):
        p = node(f"""{ZURUECK_UMGEBUNG}{HAENGENDES_NETZ}
const PLATTFORM = "browser", EIGEN = "/mobil/", syncErlaubt = () => true;
let netzLaeuft = false; ONLINE = false;
{self.teile("ABLAGE", "NETZ_WARTEN_MS", "netzFrist", "ohneNetz", "netzSync")}
netzSync("pw").then(s => aus([s, SPUR]));""")
        self.assertEqual(p, [None, []])

    def test_update_pruefung_ohne_netz_nichts(self):
        p = node(f"""{ZURUECK_UMGEBUNG}
const PLATTFORM = "server", spur = []; let NEUE_VERSION = false; ONLINE = false;
const api = async (m, p) => spur.push(p);
{self.teile("ohneNetz", "versionPruefen", "versionJetzt")}
(async () => {{ await versionPruefen(); ONLINE = true; await versionPruefen(); console.log(JSON.stringify(spur)); }})();""")
        self.assertEqual(p, ["/version"])

    def sichtwechsel(self, schritte: str) -> list:
        """beimSichtwechsel mit Attrappen; schritte melden Aufgaben an und lösen visibilitychange aus. Liefert die Spur."""
        return node(f"""{ZURUECK_UMGEBUNG}
const spur = [], setTimeout = f => {{ try {{ f(); }} catch (e) {{ spur.push("gemeldet " + e.message); }} }};
{self.teile("SICHT_AUFGABEN", "beimSichtwechsel")}
{schritte}
console.log(JSON.stringify([spur, HOERER.length]));""")

    def test_ein_zuhoerer_fuer_den_sichtwechsel(self):
        """Code-Gesundheit 09.12.2026: ein visibilitychange-Zuhörer (vorher fünf); die Teile melden sich mit beimSichtwechsel an."""
        alle = lesen("app.js")
        self.assertEqual(alle.count('addEventListener("visibilitychange"'), 1)
        self.assertIn('addEventListener("visibilitychange"', funktion(self.js, "beimSichtwechsel"))

    def test_sichtwechsel_in_der_reihenfolge_der_anmeldung(self):
        spur, hoerer = self.sichtwechsel('beimSichtwechsel(() => spur.push("a")); beimSichtwechsel(ev => spur.push("b " + ev.type)); zurueck();')
        self.assertEqual((spur, hoerer), (["a", "b visibilitychange"], 1))

    def test_sichtwechsel_fehler_haelt_die_folgenden_nicht_auf(self):
        spur, _ = self.sichtwechsel('beimSichtwechsel(() => { throw new Error("x"); }); beimSichtwechsel(() => spur.push("b")); zurueck();')
        self.assertEqual(spur, ["gemeldet x", "b"])

    def test_zurueckkehren_nutzt_drossel(self):
        for n in ("githubAutomatik", "netzAutomatik", "versionBeobachten"):
            rumpf = funktion(self.js, n)
            self.assertIn("zurueckGedrosselt(", rumpf, n)
            self.assertNotIn("visibilitychange", rumpf, n)


if __name__ == "__main__":
    unittest.main()
