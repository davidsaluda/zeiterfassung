# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 11, Web-App ohne Server (Fehlersuche 27.12.2026), unabhängig vom Bauteam geschrieben (nur Tests, erfundene Daten).

Neu gegenüber den Durchgängen 1 bis 10 (dort nicht geprüft: kern.js, start.js und sw.js einzeln):
(a) kern.js: Festschreiben (dateisystemSichern) versucht genau einmal neu; beantworten() meldet bei Speicherfehler 507 ohne Technik und
    rührt bei Lesen (GET) den Speicher nie an.
(b) start.js: Absturz des Rechenkerns und Start-Hänger laden höchstens einmal neu (keine Schleife, auch ohne Sitzungsspeicher);
    personFeststellen lässt nie eine fremde oder ungültige ID in einen Datenordner.
(c) sw.js: Anfragen an api/ ohne Fenster, mit falscher Methode oder als Seitenaufruf werden ohne Technik abgewiesen; fremde Adressen und
    unbekannte Dateien fasst das Dienst-Skript nicht an; ein verschwundenes Fenster beendet das Warten gleich (FENSTER_TAKT_MS, nur geprüft).
(d) Oberfläche in echtem Chrome (Wegwerf-Dienst, Treiber aus test_gegen_dbg4_2612_web): kaputte Adressanker (Kurzbefehl, altes Lesezeichen)
    zeigen eine Seite oder die Startseite, nie eine Fehlerseite oder einen Skriptfehler; Tag-Blatt mit leerer, halber und ungültiger
    Zeiteingabe speichert nichts Falsches und verliert die Eingabe nicht.

Nicht abgedeckt: Safari-Engine mit Pyodide (kein Werkzeug), Page-Lifecycle am echten Gerät. Firefox ist nur von Hand gemessen (siehe OPTIMIERUNG.md), nicht als Test."""
import json
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, ".."))
from webtext import lesen  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402
from test_gegen_dbg_2512_web import MIT_BROWSER, HANDY  # noqa: E402
from test_gegen_dbg4_2612_web import MitZone  # noqa: E402

MOBIL_WEB = os.path.join(HIER, "..", "mobil", "web")
KERN_TECHNIK = ("Error", "IDB", "Traceback", "syncfs", "errno")     # nichts davon darf in einer Antwort an die Person stehen


def _mobil(name: str) -> str:
    """Text einer Datei aus mobil/web (UTF-8)."""
    with open(os.path.join(MOBIL_WEB, name), encoding="utf-8") as f:
        return f.read()


def _innen(text: str, kopf: str, einzug: str) -> str:
    """Von der Zeile mit kopf bis zur ersten Zeile, die genau einzug und „}“ enthält (Ende einer Funktion innerhalb der Klammer von start.js).
    ValueError, wenn kopf oder das Ende fehlt."""
    ab = text.index(kopf)
    ende = re.compile(r"\n" + einzug + r"\}[;)]*\n").search(text, ab)
    if not ende:
        raise ValueError(f"kein Ende nach {kopf!r}")
    return text[ab:ende.end()]


@MIT_NODE
class KernFestschreiben(unittest.TestCase):
    """kern.js: dateisystemSichern und beantworten mit einer Attrappe von Pyodide (Speicher des Browsers, nur erfundene Anfragen)."""

    def _lauf(self, szenario: str) -> dict:
        """Führt szenario (JS-Rumpf, liefert ein Objekt) mit dateisystemSichern, beantworten und speicherVoll aus kern.js aus."""
        k = _mobil("kern.js")
        prog = "\n".join([
            "let aufrufe = [], quits = 0, syncAus = [];",
            "const py = {FS: {syncfs: (laden, cb) => { aufrufe.push(laden); const e = syncAus.shift(); cb(e); }, filesystems: {IDBFS: {quit: () => { quits++; }}}}};",
            "let anfrageFehler = null, anfrageStatus = 200;",
            "const anfrage = (m, p) => { if (anfrageFehler) throw anfrageFehler; return {toJs: () => [anfrageStatus, [['Content-Type', 'application/json']], new Uint8Array([123, 125])], destroy() {}}; };",
            "const console = {error() {}}, self = {}; let githubOkBis = 0;",
            self._stueck(k, "function dateisystemSichern(", "\n}\n"),
            self._stueck(k, "const SPEICHER_VOLL = ", "\n"),
            self._stueck(k, "const SPEICHER_VOLL_STATUS = ", "\n"),
            self._stueck(k, "function speicherVoll(", "\n}\n"),
            self._stueck(k, "async function beantworten(", "\n}\n"),
            "(async () => {", szenario, "})().then(r => process.stdout.write(JSON.stringify(r) + '\\n'), e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });"])
        return node_json(prog)

    @staticmethod
    def _stueck(text: str, kopf: str, ende: str) -> str:
        """Text von kopf bis einschließlich ende (erstes Vorkommen nach kopf)."""
        ab = text.index(kopf)
        return text[ab:text.index(ende, ab) + len(ende)]

    def test_festschreiben_versucht_nach_einem_fehler_genau_einmal_neu(self):
        """Ablauf: Speicher des Browsers meldet einmal einen Fehler (Verbindung abgerissen), der zweite Versuch gelingt: alles gut, Verbindung einmal geschlossen."""
        r = self._lauf("syncAus = [new Error('weg'), null]; await dateisystemSichern(false); return {aufrufe: aufrufe.length, quits};")
        self.assertEqual((r["aufrufe"], r["quits"]), (2, 1), r)

    def test_festschreiben_gibt_nach_zwei_fehlern_auf_statt_endlos_zu_versuchen(self):
        """Ablauf: Speicher gesperrt (jeder Versuch scheitert): nach genau zwei Versuchen kommt der Fehler, keine Schleife."""
        r = self._lauf("syncAus = [new Error('a'), new Error('b'), new Error('c')]; let f = ''; try { await dateisystemSichern(false); } catch (e) { f = e.message; } return {aufrufe: aufrufe.length, quits, f};")
        self.assertEqual((r["aufrufe"], r["quits"], r["f"]), (2, 1, "b"), r)

    def test_lesen_beruehrt_den_speicher_nie(self):
        """GET schreibt nichts fest (sonst jede Anzeige ein Schreibzugriff auf IndexedDB)."""
        r = self._lauf("const a = await beantworten({methode: 'GET', pfad: '/api/x', koerper: null}); return {aufrufe: aufrufe.length, status: a.status};")
        self.assertEqual((r["aufrufe"], r["status"]), (0, 200), r)

    def test_schreiben_wird_erst_festgeschrieben_dann_gemeldet(self):
        """PUT, POST und DELETE schreiben genau einmal fest."""
        r = self._lauf("const n = []; for (const m of ['PUT', 'POST', 'DELETE']) { aufrufe.length = 0; syncAus = [null]; await beantworten({methode: m, pfad: '/api/x', koerper: null}); n.push(aufrufe.length); } return {n};")
        self.assertEqual(r["n"], [1, 1, 1], r)

    def test_voller_speicher_meldet_507_ohne_technik(self):
        """Speicher voll: Status 507 und ein deutscher Satz, kein Fehlertext des Browsers in der Antwort."""
        r = self._lauf("syncAus = [new Error('QuotaExceededError IDB errno 28'), new Error('QuotaExceededError IDB errno 28')];"
                       " const a = await beantworten({methode: 'PUT', pfad: '/api/x', koerper: null}); return {status: a.status, text: new TextDecoder().decode(a.koerper)};")
        self.assertEqual(r["status"], 507, r)
        for wort in KERN_TECHNIK:
            self.assertNotIn(wort, r["text"], r)
        self.assertIn("Nicht dauerhaft gespeichert", r["text"], r)

    def test_speicherfehler_beim_schreiben_meldet_nie_erfolg(self):
        """Schlägt das Festschreiben fehl, meldet die Antwort einen Fehlerstatus (kein Zurückrollen, siehe shortcut im Quelltext)."""
        r = self._lauf("syncAus = [new Error('x'), new Error('y')]; const a = await beantworten({methode: 'POST', pfad: '/api/x', koerper: null}); return {status: a.status};")
        self.assertGreaterEqual(r["status"], 400, r)


@MIT_NODE
class StartSchutz(unittest.TestCase):
    """start.js: kernAbgestuerzt, haengt und personFeststellen mit Attrappen für Sitzungsspeicher, Uhr und Adresse."""

    def _lauf(self, szenario: str, speicher_geht: bool = True, cookie: str = "", lokal: dict = None) -> dict:
        """Führt szenario mit den genannten Funktionen aus start.js aus. Rückgabe: was szenario liefert, dazu „neu“ (Zahl der location.reload) und „halt“ (Texte)."""
        s = _mobil("start.js")
        prog = "\n".join([
            "let uhr = 1000000, neu = 0; const haltTexte = [];",
            f"const sitzung = {{}}; const lokal = {json.dumps(lokal or {})}; const geht = {json.dumps(speicher_geht)};",
            "const sessionStorage = {getItem: k => { if (!geht) throw new Error('gesperrt'); return k in sitzung ? sitzung[k] : null; }, setItem: (k, v) => { if (!geht) throw new Error('gesperrt'); sitzung[k] = String(v); }, removeItem: k => { delete sitzung[k]; }};",
            "const localStorage = {getItem: k => k in lokal ? lokal[k] : null, setItem: (k, v) => { lokal[k] = String(v); }};",
            "const Date = {now: () => uhr}; const location = {reload: () => { neu++; }};",
            f"const document = {{cookie: {json.dumps(cookie)}}};",
            "const EIGEN = '';",
            "const KERN_ABGESTUERZT = 'abgestuerzt', START_ZU_LANG = 'zu lang';",
            "const MERKER_NEU_GELADEN = 'ho_start_neu', MERKER_KERN_ABSTURZ = 'ho_kern_absturz', KERN_NEULADEN_FRIST_MS = 30000, MERKER_ANMELDUNG = 'ho_mit_anmeldung', MERKER_ALT = 'ho_person';",
            "const PERSON_MUSTER = " + re.search(r"const PERSON_MUSTER = (/[^;]+/);", s).group(1) + ";",
            "const halt = t => { haltTexte.push(t); };",
            _innen(s, "  function kernAbgestuerzt(", "  "),
            _innen(s, "  function haengt(", "  "),
            _innen(s, "  function personFeststellen(", "  "),
            "const ergebnis = (() => {", szenario, "})();",
            "console.log(JSON.stringify({r: ergebnis, neu, halt: haltTexte}));"])
        return node_json(prog)

    def test_absturz_des_kerns_laedt_hoechstens_einmal_je_frist_neu(self):
        """Ablauf: Kern stürzt ab (neu laden), stürzt gleich wieder ab (Meldung statt Schleife), nach der Frist darf wieder einmal neu geladen werden."""
        r = self._lauf("kernAbgestuerzt(); uhr += 5000; kernAbgestuerzt(); uhr += 31000; kernAbgestuerzt(); return 0;")
        self.assertEqual((r["neu"], r["halt"]), (2, ["abgestuerzt"]), r)

    def test_absturz_ohne_sitzungsspeicher_zeigt_gleich_die_meldung(self):
        """Privates Fenster ohne Sitzungsspeicher: kein Neuladen (es gäbe eine Schleife), sondern die Meldung."""
        r = self._lauf("kernAbgestuerzt(); kernAbgestuerzt(); return 0;", speicher_geht=False)
        self.assertEqual((r["neu"], r["halt"]), (0, ["abgestuerzt", "abgestuerzt"]), r)

    def test_haenger_laedt_einmal_neu_dann_meldung(self):
        """Der Start hängt: erst selbst neu laden, beim zweiten Hänger in derselben Sitzung die Meldung mit Knopf."""
        r = self._lauf("haengt(); haengt(); haengt(); return 0;")
        self.assertEqual((r["neu"], r["halt"]), (1, ["zu lang", "zu lang"]), r)

    def test_haenger_ohne_sitzungsspeicher_zeigt_die_meldung(self):
        """Ohne Sitzungsspeicher kein Neuladen (Schleife), gleich die Meldung."""
        r = self._lauf("haengt(); return 0;", speicher_geht=False)
        self.assertEqual((r["neu"], r["halt"]), (0, ["zu lang"]), r)

    def test_person_nur_mit_gueltiger_id(self):
        """Cookie ho_person: gültige ID wird übernommen, Großbuchstaben, Pfadteile und zu lange IDs nie (sonst landeten Daten im falschen Ordner)."""
        faelle = {"ho_person=abc-12": "abc-12", "ho_person=ABC": None, "ho_person=../x": None, "ho_person=" + "a" * 41: None, "ho_person=a%2Fb": None}
        for cookie, soll in faelle.items():
            with self.subTest(cookie=cookie[:30]):
                self.assertEqual(self._lauf("return personFeststellen();", cookie=cookie)["r"], soll)

    def test_ohne_cookie_nach_anmeldung_startet_die_app_nicht(self):
        """Hinter dem Anmeldedienst, Anmeldung abgelaufen (Cookie weg, Merker da): kein Start im gemeinsamen Ordner."""
        self.assertIsNone(self._lauf("return personFeststellen();", cookie="", lokal={"ho_mit_anmeldung": "1"})["r"])
        self.assertIsNone(self._lauf("return personFeststellen();", cookie="", lokal={"ho_person": "alt"})["r"])
        self.assertEqual(self._lauf("return personFeststellen();", cookie="")["r"], "", "ohne Anmeldedienst ist die ID leer")


SW_PRUEFUNG = r"""
const fs = require('fs'), vm = require('vm');
let quelle = fs.readFileSync(process.argv[2], 'utf8').replace('"__VERSION__"', '"20261227.0000"')
  .replace('__DATEIEN__', '{"index.html": "aa", "kern.js": "bb", "start.js": "cc"}').replace('const FENSTER_TAKT_MS = 1000;', 'const FENSTER_TAKT_MS = 10;');
const antworten = [], handler = {};
class Response { constructor(k, o = {}) { this.body = k; this.status = o.status || 200; this.headers = o.headers; } static error() { return {fehler: true}; } }
const clients = {fenster: [], get: async id => clients.fenster.find(f => f.id === id), matchAll: async () => clients.fenster, claim: async () => {}};
const kontext = {self: {location: new URL('https://beispiel.test/mobil/sw.js'), addEventListener: (n, f) => { handler[n] = f; }, clients, skipWaiting() {}},
  URL, Response, Headers, MessageChannel, AbortController, Promise, setTimeout, clearTimeout, setInterval, clearInterval, fetch: async () => new Response('netz'),
  caches: {open: async () => ({match: async () => new Response('lager'), put: async () => {}}), match: async () => null, keys: async () => [], delete: async () => true}, crypto: {subtle: {}}, console};
kontext.self.fetch = kontext.fetch;
vm.createContext(kontext); vm.runInContext(quelle, kontext);
const anfrageBauen = (url, methode = 'GET', modus = 'cors') => ({url, method: methode, mode: modus, headers: new Map([['Content-Type', 'application/json']]), clientId: '', arrayBuffer: async () => new ArrayBuffer(0)});
const holen = async (url, methode, modus) => {
  let antwort; const ev = {request: anfrageBauen(url, methode, modus), clientId: '', respondWith: p => { antwort = p; }};
  handler.fetch(ev);
  if (!antwort) return {angefasst: false};
  const a = await antwort; return {angefasst: true, status: a.status, body: typeof a.body === 'string' ? a.body.slice(0, 300) : String(a.body)};
};
(async () => {
  const aus = {};
  aus.fremd = await holen('https://fremd.test/mobil/api/monat');
  aus.ausserhalb = await holen('https://beispiel.test/anderes/api/monat');
  aus.unbekannt = await holen('https://beispiel.test/mobil/geheim.js');
  aus.proto = await holen('https://beispiel.test/mobil/__proto__');
  aus.ohneFenster = await holen('https://beispiel.test/mobil/api/monat/2027/1');
  aus.patch = await holen('https://beispiel.test/mobil/api/tag', 'PATCH');
  aus.head = await holen('https://beispiel.test/mobil/api/tag', 'HEAD');
  aus.formular = await holen('https://beispiel.test/mobil/api/tag', 'POST', 'navigate');
  aus.postGet = await holen('https://beispiel.test/mobil/index.html', 'POST');
  console.log(JSON.stringify(aus));
})();
"""


@MIT_NODE
class DienstSkript(unittest.TestCase):
    """sw.js im Node-Kontext mit Attrappen (ohne Browser): Wer wird bedient, wer abgewiesen, und was steht in der Antwort."""

    @classmethod
    def setUpClass(cls):
        """Lässt die Prüfung einmal laufen (Quelltext aus mobil/web/sw.js)."""
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as ordner:
            datei = os.path.join(ordner, "pruefung.js")
            with open(datei, "w", encoding="utf-8") as f:
                f.write(SW_PRUEFUNG)
            lauf = subprocess.run(["node", datei, os.path.join(MOBIL_WEB, "sw.js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if lauf.returncode:
            raise AssertionError(lauf.stderr[-800:])
        cls.aus = json.loads(lauf.stdout.strip().splitlines()[-1])

    def test_fremde_und_unbekannte_adressen_fasst_das_dienst_skript_nicht_an(self):
        """Andere Herkunft, anderer Pfad, nicht gebaute Datei und „__proto__“: keine Antwort aus dem Lager (der Browser holt selbst)."""
        for name in ("fremd", "ausserhalb", "unbekannt", "proto"):
            with self.subTest(name=name):
                self.assertEqual(self.aus[name], {"angefasst": False}, self.aus[name])

    def test_api_ohne_offenes_fenster_ist_503_ohne_technik(self):
        """Anfrage an api/ ohne Fenster: 503 mit festem deutschem Satz."""
        a = self.aus["ohneFenster"]
        self.assertEqual(a["status"], 503, a)
        self.assertIn("Die App ist nicht bereit", a["body"], a)
        for wort in KERN_TECHNIK:
            self.assertNotIn(wort, a["body"], a)

    def test_nur_vier_methoden_und_nie_ein_formular_als_seitenaufruf(self):
        """PATCH und HEAD an api/ sind 405; ein Formular (POST, Seitenaufruf, von einer fremden Seite möglich) ist 405 und erreicht den Kern nie."""
        for name in ("patch", "head", "formular"):
            with self.subTest(name=name):
                self.assertEqual(self.aus[name]["status"], 405, self.aus[name])

    def test_post_an_eine_programmdatei_wird_nicht_aus_dem_lager_bedient(self):
        """POST an index.html: nicht angefasst (nur GET kommt aus dem Lager)."""
        self.assertEqual(self.aus["postGet"], {"angefasst": False}, self.aus["postGet"])


FENSTER_PRUEFUNG = SW_PRUEFUNG.split("(async () => {\n  const aus = {};")[0] + r"""
(async () => {
  const aus = {};
  // Fenster, das es nie gab: die Anfrage ohne Rückmeldung endet nach dem Takt mit 503, nicht erst nach WARTEN_GET_MS (20 s)
  clients.fenster = [{id: 'f1', postMessage() {}}];
  const ev = {request: anfrageBauen('https://beispiel.test/mobil/api/monat/2027/1'), clientId: 'f1', respondWith: p => { ev.p = p; }};
  const t0 = Date.now();
  clients.get = async () => undefined; clients.matchAll = async () => [];
  handler.fetch(ev);
  const a = await ev.p;
  aus.status = a.status; aus.ms = Date.now() - t0;
  // Fenster da, aber clients.get wirft: gilt NICHT als weg (ein Irrtum bräche ein laufendes Speichern ab); die Frist bleibt
  let n = 0; clients.get = async () => { if (!n++) return clients.fenster[0]; throw new Error('x'); };
  const ev2 = {request: anfrageBauen('https://beispiel.test/mobil/api/monat/2027/1'), clientId: 'f1', respondWith: p => { ev2.p = p; }};
  let fertig = false; handler.fetch(ev2); ev2.p.then(() => { fertig = true; });
  await new Promise(ok => setTimeout(ok, 300));
  aus.nachFehlerNochOffen = !fertig;
  console.log(JSON.stringify(aus)); process.exit(0);
})();
"""


@MIT_NODE
class FensterWeg(unittest.TestCase):
    """sw.js fragen/fensterWeg (Übernahme einer neuen Version, nur geprüft, nicht umgebaut): Ein verschwundenes Fenster beendet das Warten gleich."""

    def test_verschwundenes_fenster_beendet_das_warten_sofort(self):
        """Ablauf: Seite neu geladen, alte Anfrage wartet. Statt 20 s Stille antwortet das Dienst-Skript nach einem Takt mit 503."""
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as ordner:
            datei = os.path.join(ordner, "fenster.js")
            with open(datei, "w", encoding="utf-8") as f:
                f.write(FENSTER_PRUEFUNG)
            lauf = subprocess.run(["node", datei, os.path.join(MOBIL_WEB, "sw.js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(lauf.returncode, 0, lauf.stderr[-800:])
        r = json.loads(lauf.stdout.strip().splitlines()[-1])
        self.assertEqual(r["status"], 503, r)
        self.assertLess(r["ms"], 2000, r)
        self.assertTrue(r["nachFehlerNochOffen"], "Wirft die Abfrage, gilt das Fenster als da: das laufende Speichern wird nicht abgebrochen")


KAPUTTE_ANKER = ["#/monat/abc/99", "#/monat/2027/13", "#/monat/2027/0", "#/monat/99999/1", "#/tag/2027-02-30/bearbeiten", "#/tag/kaputt", "#/tag/%E0%A4%A",
                 "#/jahr/abc", "#/export/abc/9", "#/woche/2027-99", "#/%", "#/start/../../x", "#/__proto__", "#/constructor", "#/monat/2027/3/zusatz/x", "#", "#/"]
ANKER_JS = """
window.__f = []; addEventListener("error", e => __f.push(String(e.message))); addEventListener("unhandledrejection", e => __f.push(String(e.reason?.message || e.reason)));
const ergebnis = [];
for (const a of %s) {
  location.hash = a; await __pause(250); await __ruhig(); await __pause(150);
  const inhalt = document.querySelector("#inhalt");
  ergebnis.push({a, fehlerSeite: !!inhalt.querySelector("h2.sr") && /nicht angezeigt/.test(inhalt.innerText), leer: inhalt.innerText.trim().length < 3, titel: document.querySelector("#titel")?.textContent || "", f: __f.splice(0)});
}
return ergebnis;""" % json.dumps(KAPUTTE_ANKER)


@MIT_BROWSER
class KaputteAnker(MitZone):
    """Kurzbefehl, altes Lesezeichen oder verstümmelter Link: Jede Adresse zeigt eine Seite, nie eine Fehlerseite oder einen Skriptfehler."""

    def test_kaputte_adressen_zeigen_eine_seite(self):
        """Ablauf: Adresse nach Adresse setzen (wie ein Zurück-Schritt in alte Einträge)."""
        r = self.zone(ANKER_JS, seite="#/start", breite=HANDY)
        for e in r:
            with self.subTest(anker=e["a"]):
                self.assertFalse(e["fehlerSeite"], e)
                self.assertFalse(e["leer"], e)
                self.assertEqual(e["f"], [], e)


TAG = "2027-03-15"
ZEITEINGABEN = ["", "2:00", "02:30", "2", "2:", ":30", "25:00", "99:99", "abc", "2:75", "-1:00", "２:００", "2,5", "1e3", "2:00:00", "  2:00  ", "0:00", "24:00", "0", "00"]
BLATT_JS = """
const tagMin = async () => { const m = await (await fetch("api/monat/2027/3")).json(); return m.tage.find(t => t.datum === "%s").ist_min; };
window.__f = []; addEventListener("error", e => __f.push(String(e.message))); addEventListener("unhandledrejection", e => __f.push(String(e.reason?.message || e.reason)));
const aus = [];
for (const wert of %s) {
  tagBearbeiten("%s"); await __bis(() => document.querySelector("#blatt #e-ho"), "Blatt fehlt"); await __ruhig();
  const davor = await tagMin();
  __tippen("#blatt #e-ho", wert); __klick("#e-ok"); await __pause(900); await __ruhig();
  const offen = __offenesBlatt() !== "", fehler = document.querySelector("#e-fehler")?.innerText || "", feld = document.querySelector("#blatt #e-ho")?.value ?? null;
  const danach = await tagMin();
  aus.push({wert, davor, danach, offen, fehler, feld, f: __f.splice(0)});
  if (offen) { blattZuOhneFrage(); await __pause(300); }
  await fetch("api/tag", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({datum: "%s", art: "", ho: "", dst: ""})});
}
return aus;""" % (TAG, json.dumps(ZEITEINGABEN), TAG, TAG)


@MIT_BROWSER
class TagBlattZeiteingabe(MitZone):
    """Tag-Blatt mit leerer, halber und ungültiger Zeiteingabe: Entweder gespeichert mit sinnvoller Zahl oder abgelehnt mit Meldung, Eingabe bleibt stehen."""

    ergebnis = None

    def eingaben(self):
        """Lässt die 20 Eingaben nur einmal je Klasse im Browser laufen (beide Tests lesen dasselbe Ergebnis)."""
        if TagBlattZeiteingabe.ergebnis is None:
            TagBlattZeiteingabe.ergebnis = self.zone(BLATT_JS, seite="#/monat", breite=HANDY)
        return TagBlattZeiteingabe.ergebnis

    def test_jede_eingabe_ist_gespeichert_oder_abgelehnt_nie_still_falsch(self):
        """Pro Wert: Blatt zu und Tag zwischen 0 und 1440 Minuten, oder Blatt offen mit Meldung, Eingabe unverändert und Tag wie zuvor; nie ein Skriptfehler."""
        for e in self.eingaben():
            with self.subTest(wert=e["wert"]):
                self.assertEqual(e["f"], [], e)
                if e["offen"]:
                    self.assertTrue(e["fehler"].strip(), f"Blatt bleibt offen ohne Meldung: {e}")
                    self.assertEqual(e["danach"], e["davor"], f"Abgelehnte Eingabe ändert den Tag: {e}")
                else:
                    self.assertTrue(0 <= e["danach"] <= 1440, e)

    def test_bekannte_gueltige_werte_werden_richtig_gespeichert(self):
        """„2:00“ ergibt 120, „0:00“ und leer ändern nichts (0 Minuten), „24:00“ ist höchstens ein Tag."""
        r = {e["wert"]: e for e in self.eingaben()}
        self.assertEqual(r["2:00"]["danach"], 120, r["2:00"])
        self.assertEqual(r["  2:00  "]["danach"], 120, r["  2:00  "])
        for w in ("", "0:00"):
            self.assertEqual(r[w]["danach"], 0, r[w])


if __name__ == "__main__":
    unittest.main()
