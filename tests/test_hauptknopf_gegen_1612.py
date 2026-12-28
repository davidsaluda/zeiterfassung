# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Hauptknopf-Schnellweg (Entscheidung des Entwicklers 16.12.2026), nach der Festlegung geschrieben, nicht nach dem Code:
Der Hauptknopf Kommen/Gehen der Karte „Heute“ bucht nur bei genau einem Ort (Profil nur Büro oder nur Homeoffice) sofort, mit Rückgängig-Leiste.
Mit zwei Orten oder bei einer Uhr seit einem früheren Tag öffnet er das Blatt. „Heute eintragen“ bleibt da. Der Name für Screenreader folgt der
mittleren Stempel-Taste (gehenSofortName / stempelKnopfName).

Prüfweg: Die Skripte der Oberfläche bis seiten/start.js laufen in Node (vm) mit Platzhaltern für DOM und Dienst. Die Karte wird mit heuteKarte
gezeichnet, der Klick auf #hk-gehen läuft über seinen data-klick-Namen wie im Browser (AKTIONEN in anlauf.js). Nur erfundene Zeiten."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, lesen, skripte  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
NUR_BUERO, NUR_HO, ZWEI_ORTE = "kein", "nur", "grenze"            # KONFIG.ho_modus: kein HO = nur Büro, nur HO, HO mit Grenze = zwei Orte
GELADEN = [d for d in skripte()[:skripte().index("seiten/start.js") + 1]]   # anlauf.js nicht: es startet beim Laden die App

# Node-Programm: lädt die Skripte, setzt Profil und Uhr, zeichnet die Karte, klickt den Hauptknopf und meldet alles als JSON.
PROGRAMM = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const [web, dateienJson, fallJson] = process.argv.slice(1), fall = JSON.parse(fallJson);
const leer = () => new Proxy(function () {}, {get: (z, k) => k === Symbol.toPrimitive ? () => "" : k === "then" ? undefined : leer(), apply: () => leer(), construct: () => leer()});
const FEST = new Date(2030, 2, 6, 10, 15, 20).getTime();          // Mittwoch 06.03.2030, 10:15
class FestDatum extends Date { constructor(...a) { a.length ? super(...a) : super(FEST); } static now() { return FEST; } }
const ctx = vm.createContext({console, Date: FestDatum, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, addEventListener() {}, removeEventListener() {}, getComputedStyle: leer(), ResizeObserver: leer(), CSS: leer(), performance: {now: () => 0},
  document: leer(), window: leer(), navigator: leer(), localStorage: leer(), sessionStorage: leer(), location: leer(), history: leer(), matchMedia: leer(), fetch: leer()});
for (const d of JSON.parse(dateienJson)) vm.runInContext(fs.readFileSync(path.join(web, d), "utf8"), ctx, {filename: d});
const log = [];
ctx.__log = log; ctx.__fall = fall;
vm.runInContext(`
  KONFIG.ho_modus = __fall.modus;
  const __tag = v => { const d = new Date(Date.now() - v * 86400000); return iso(d.getFullYear(), d.getMonth() + 1, d.getDate()); };
  stempelDaten = __fall.laeuft
    ? {laeuft: true, art: __fall.art, start_datum: __tag(__fall.seit_tagen || 0), start_text: "07:30", sekunden: 9900, t0: Date.now(), heute: {ho: "", dst: ""}}
    : {laeuft: false, letzter_ort: __fall.art || "", heute: {ho: "", dst: ""}};
  api = async (methode, pfad, body) => {
    __log.push({was: "api", methode, pfad, body: body || null});
    if (methode === "POST" && body && body.aktion === "start")
      return {laeuft: true, art: body.art, start_text: "10:15", start_datum: __tag(0), sekunden: 0, heute: {ho: "", dst: ""}, rueckgaengig: {id: "r-kommen", text: "Kommen"}};
    if (methode === "POST" && body && body.aktion === "stop")
      return {laeuft: false, leer: false, ende: __tag(0) + "T10:15:00", gebucht: "02:45", pause_min: 0, heute: {ho: "", dst: ""}, rueckgaengig: {id: "r-gehen", text: "Gehen"}};
    return stempelDaten;
  };
  blatt = () => { __log.push({was: "blatt"}); };
  stempelBlatt = async () => { __log.push({was: "blatt"}); };
  rueckgaengigZeigen = (antwort, text) => { __log.push({was: "rueck", id: antwort && antwort.rueckgaengig ? antwort.rueckgaengig.id : null}); return !!(antwort && antwort.rueckgaengig); };
  stempelUebernehmen = daten => { stempelDaten = daten; stempelDaten.t0 = Date.now(); };
  vorschauMeldet = () => false;
  zeigen = () => {};
  toastFehler = t => { __log.push({was: "fehler", text: String(t)}); };
  formFehler = (box, t) => { __log.push({was: "fehler", text: String(t)}); };
  meldungOben = t => { __log.push({was: "meldung", text: String(t)}); };
  toast = t => { __log.push({was: "meldung", text: String(t)}); };
`, ctx);
(async () => {
  const aus = {log};
  try {
    const st = vm.runInContext("stempelDaten", ctx);
    const html = vm.runInContext("heuteKarte", ctx)(st, {soll_tag: 480}, {art: ""}, "Mi 06.03.2030");
    const knopf = (html.match(/<button\b[^>]*\bid="hk-gehen"[^>]*>/) || [""])[0];
    const merkmal = n => { const m = knopf.match(new RegExp(`\\b${n}="([^"]*)"`)); return m ? m[1].replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&") : null; };
    Object.assign(aus, {knopf: !!knopf, klick: merkmal("data-klick"), arg: merkmal("data-arg"), name: merkmal("aria-label"),
      heute_eintragen: /data-klick="heuteEintragen"/.test(html),
      sofort_name: vm.runInContext("gehenSofortName()", ctx), knopf_name: vm.runInContext("stempelKnopfName(stempelDaten)", ctx)});
    if (fall.takt) {                                                 // Minutentakt: gehenLaufend schreibt Beschriftung und Namen der Karte neu
      const karte = {textContent: "veraltet", merk: {"aria-label": aus.name}, setAttribute(k, v) { this.merk[k] = v; }, getAttribute(k) { return this.merk[k] ?? null; }};
      ctx.document = {querySelector: s => s === "#hk-gehen" ? karte : null};
      vm.runInContext("gehenLaufend()", ctx);
      aus.name_nach_takt = karte.merk["aria-label"];
    } else if (fall.klicken && aus.klick) {
      if (!/^[A-Za-z_$][\w$]*$/.test(aus.klick)) throw new Error("data-klick ist kein Name: " + aus.klick);
      const f = vm.runInContext(aus.klick, ctx);
      await f(...(aus.arg ? JSON.parse(aus.arg) : []));
      for (let i = 0; i < 5; i++) await new Promise(r => setImmediate(r));
    } else if (fall.steuerung) {                                     // Gegenprobe: die mittlere Taste bucht schon heute sofort (Prüfweg trägt)
      await vm.runInContext("plusTaste", ctx)();
      for (let i = 0; i < 5; i++) await new Promise(r => setImmediate(r));
    }
  } catch (e) { aus.fehler = String(e && e.stack || e); }
  console.log(JSON.stringify(aus));
})();
"""


def lauf(modus: str, laeuft: bool = False, art: str = "", seit_tagen: int = 0, klicken: bool = True, takt: bool = False, steuerung: bool = False) -> dict:
    """Führt das Node-Programm für einen Fall aus: Profil modus, Uhr laeuft (Ort art, Beginn vor seit_tagen Tagen); klicken: Hauptknopf drücken,
    takt: Minutentakt gehenLaufend, steuerung: mittlere Taste (plusTaste). Rückgabe: Name, data-klick, Protokoll der Aufrufe; Fehler im JS stehen in „fehler“."""
    fall = {"modus": modus, "laeuft": laeuft, "art": art, "seit_tagen": seit_tagen, "klicken": klicken, "takt": takt, "steuerung": steuerung}
    aus = subprocess.run(["node", "-e", PROGRAMM, "--", WEB, json.dumps(GELADEN), json.dumps(fall)],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    if aus.returncode:
        raise AssertionError(f"Node brach ab: {aus.stderr[-800:]}")
    return json.loads(aus.stdout.strip().splitlines()[-1])


def posts(e: dict) -> list:
    """Alle POST-Aufrufe an /stempel aus dem Protokoll."""
    return [x for x in e["log"] if x["was"] == "api" and x["methode"] == "POST" and x["pfad"] == "/stempel"]


def hat(e: dict, was: str) -> bool:
    """Steht ein Eintrag der Art was (blatt, rueck, fehler, meldung) im Protokoll?"""
    return any(x["was"] == was for x in e["log"])


@MIT_NODE
class Gegenprobe(unittest.TestCase):
    """Der Prüfweg selbst trägt: Die mittlere Taste bucht mit einem Ort schon heute sofort. Ist das hier rot, sagen die anderen Tests nichts."""

    def test_mittlere_taste_bucht_mit_einem_ort(self):
        """Nur Büro: plusTaste bucht Kommen im Büro und zeigt Rückgängig, ohne Blatt und ohne Fehler."""
        e = lauf(NUR_BUERO, klicken=False, steuerung=True)
        self.assertNotIn("fehler", e)
        self.assertEqual([p["body"]["aktion"] for p in posts(e)], ["start"])
        self.assertEqual(posts(e)[0]["body"]["art"], "dst")
        self.assertTrue(hat(e, "rueck"))
        self.assertFalse(hat(e, "blatt"))


@MIT_NODE
class EinOrt(unittest.TestCase):
    """Genau ein Ort: Der Hauptknopf der Karte Heute bucht sofort, ohne Blatt, mit Rückgängig-Leiste."""

    def kommen(self, modus: str, ort: str):
        """Klick auf Kommen bei Profil modus bucht sofort am Ort ort, ohne Blatt und ohne Fehler; Rückgabe das Protokoll."""
        e = lauf(modus)
        self.assertNotIn("fehler", e)
        self.assertTrue(e["knopf"], "Hauptknopf #hk-gehen fehlt")
        self.assertFalse(hat(e, "blatt"), f"Kommen mit nur einem Ort öffnet ein Blatt (data-klick={e['klick']})")
        self.assertEqual([(p["body"]["aktion"], p["body"].get("art")) for p in posts(e)], [("start", ort)])
        self.assertFalse(hat(e, "fehler"))
        return e

    def test_nur_buero_kommen_bucht_ohne_blatt(self):
        """Profil nur Büro: Kommen bucht sofort im Büro."""
        self.kommen(NUR_BUERO, "dst")

    def test_nur_homeoffice_kommen_bucht_ohne_blatt(self):
        """Profil nur Homeoffice: Kommen bucht sofort im Homeoffice."""
        self.kommen(NUR_HO, "ho")

    def test_kommen_bietet_rueckgaengig(self):
        """Nach dem sofortigen Kommen steht die Rückgängig-Leiste mit der Kennung aus der Antwort des Dienstes."""
        e = self.kommen(NUR_BUERO, "dst")
        self.assertIn({"was": "rueck", "id": "r-kommen"}, e["log"])

    def test_gehen_bucht_sofort(self):
        """Uhr läuft seit heute, nur Büro: Gehen bucht sofort aus (Ende jetzt), ohne Blatt, mit Rückgängig."""
        e = lauf(NUR_BUERO, laeuft=True, art="dst")
        self.assertNotIn("fehler", e)
        self.assertFalse(hat(e, "blatt"), f"Gehen mit nur einem Ort öffnet ein Blatt (data-klick={e['klick']})")
        self.assertEqual([p["body"]["aktion"] for p in posts(e)], ["stop"])
        self.assertEqual(posts(e)[0]["body"].get("ende"), "10:15")
        self.assertIn({"was": "rueck", "id": "r-gehen"}, e["log"])

    def test_name_gehen_wie_mittlere_taste(self):
        """Uhr läuft seit heute, nur Homeoffice: Der Knopf bucht, also heißt er wie die mittlere Taste („Gehen jetzt buchen, 10:15“), nicht „Stempeluhr öffnen“."""
        e = lauf(NUR_HO, laeuft=True, art="ho", klicken=False)
        self.assertNotIn("fehler", e)
        self.assertEqual(e["name"], e["sofort_name"])
        self.assertIn("jetzt buchen", e["name"])
        self.assertNotIn("öffnen", e["name"])

    def test_name_bleibt_im_minutentakt(self):
        """Der Minutentakt (gehenLaufend) schreibt den Namen der Karte neu; bei einem Ort bleibt er der der mittleren Taste."""
        e = lauf(NUR_BUERO, laeuft=True, art="dst", takt=True)
        self.assertNotIn("fehler", e)
        self.assertEqual(e["name_nach_takt"], e["sofort_name"])

    def test_name_kommen_verspricht_kein_blatt(self):
        """Nur Büro, Uhr steht: Der Name sagt nicht „öffnen“, denn der Knopf bucht."""
        e = lauf(NUR_BUERO, klicken=False)
        self.assertNotIn("fehler", e)
        self.assertTrue(e["name"])
        self.assertNotIn("öffnen", e["name"])


@MIT_NODE
class BlattBleibt(unittest.TestCase):
    """Wächter (heute schon grün, dürfen es nicht verlieren): zwei Orte und eine Uhr seit gestern öffnen das Blatt, gebucht wird nichts."""

    def blatt_ohne_buchung(self, e: dict):
        """Das Blatt ist offen, kein POST an /stempel, kein Fehler."""
        self.assertNotIn("fehler", e)
        self.assertTrue(hat(e, "blatt"), f"kein Blatt (data-klick={e['klick']})")
        self.assertEqual(posts(e), [])

    def test_zwei_orte_kommen_oeffnet_blatt(self):
        """Homeoffice und Büro: Kommen öffnet das Blatt mit Ortswahl (D1)."""
        self.blatt_ohne_buchung(lauf(ZWEI_ORTE, art="dst"))

    def test_zwei_orte_gehen_oeffnet_blatt(self):
        """Homeoffice und Büro, Uhr läuft seit heute: Gehen öffnet das Blatt wie bisher, Name wie stempelKnopfName."""
        e = lauf(ZWEI_ORTE, laeuft=True, art="ho")
        self.blatt_ohne_buchung(e)
        self.assertEqual(e["name"], e["knopf_name"])

    def test_uhr_seit_gestern_ein_ort_oeffnet_blatt(self):
        """Nur Büro, Uhr läuft seit gestern: Gehen öffnet immer das Blatt (Gehen vergessen), Name wie stempelKnopfName."""
        e = lauf(NUR_BUERO, laeuft=True, art="dst", seit_tagen=1)
        self.blatt_ohne_buchung(e)
        self.assertEqual(e["name"], e["knopf_name"])

    def test_uhr_seit_gestern_zwei_orte_oeffnet_blatt(self):
        """Homeoffice und Büro, Uhr läuft seit gestern: das Blatt."""
        self.blatt_ohne_buchung(lauf(ZWEI_ORTE, laeuft=True, art="ho", seit_tagen=1))

    def test_heute_eintragen_bleibt(self):
        """„Heute eintragen“ steht in jedem Fall auf der Karte (ein Ort, zwei Orte, Uhr steht oder läuft)."""
        for modus in (NUR_BUERO, NUR_HO, ZWEI_ORTE):
            for laeuft in (False, True):
                with self.subTest(modus=modus, laeuft=laeuft):
                    self.assertTrue(lauf(modus, laeuft=laeuft, art="ho", klicken=False)["heute_eintragen"])


@MIT_NODE
class Verdrahtung(unittest.TestCase):
    """Der Klick kommt im Browser an: Der Name in data-klick des Hauptknopfs steht in AKTIONEN (anlauf.js)."""

    def test_klick_name_in_aktionen(self):
        """Für jeden Fall (ein Ort, zwei Orte; Uhr steht oder läuft) nennt #hk-gehen eine Aktion aus AKTIONEN."""
        aktionen = re.search(r"const AKTIONEN = \{([^}]*)\}", lesen("anlauf.js")).group(1)
        namen = {n.strip() for n in aktionen.split(",")}
        for modus in (NUR_BUERO, ZWEI_ORTE):
            for laeuft in (False, True):
                with self.subTest(modus=modus, laeuft=laeuft):
                    self.assertIn(lauf(modus, laeuft=laeuft, art="dst", klicken=False)["klick"], namen)


if __name__ == "__main__":
    unittest.main()
