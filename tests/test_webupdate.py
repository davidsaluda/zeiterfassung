# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hinweis „Neue Version bereit“ in der Web-App (Server und ohne Server, Wunsch vom 22.11.2026): Die offene App fragt beim Zurückkehren und alle
15 Minuten nur die eigene Adresse nach einer neuen Version. Gleiche Version: kein Hinweis; neuere: Band oben mit „Neu laden“; Fehler beim Abruf: still.
Neu geladen wird nur nach dem Klick; ein neues Dienst-Skript (mobil/web/sw.js) wartet bis dahin und übernimmt erst beim nächsten Start."""
import os
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from tests.testhilfen import node_json as node  # noqa: E402

MOBIL = os.path.join(HIER, "..", "mobil", "web")


def funktion(js: str, name: str, einzug: str = "") -> str:
    """Quelltext einer (async) Funktion bis zur schließenden Klammer mit gleichem Einzug."""
    for kopf in (f"\n{einzug}function {name}(", f"\n{einzug}async function {name}("):
        if kopf in js:
            a = js.index(kopf) + 1
            return js[a:js.index(f"\n{einzug}}}\n", a) + len(einzug) + 2]
    raise ValueError(name)


# Attrappen der Oberfläche: Protokoll statt Bildschirm, Neu laden nur gezählt
OBERFLAECHE = """
let NEUE_VERSION = false, netzLaeuft = false, ADMIN = false, BENUTZER = "", SCHREIBEN_OFFEN = 0, rueckId = null;
const GELADEN = "20261122.1000", KEINE_VERBINDUNG = "Keine Verbindung";
const p = {toast: [], band: 0, reload: 0, update: 0, api: []};
const toast = t => p.toast.push(t), neueVersionBand = () => "<div>", seitenCacheLeeren = () => {}, abmeldenKnopf = () => {}, syncBald = () => {};
const inhalt = {insertAdjacentHTML: () => p.band++};
const $ = s => s === "#inhalt" ? inhalt : null;
const document = {hidden: false, addEventListener() {}};
const location = {reload: () => p.reload++};
const rueckSchliessen = melden => { p.rueck = melden; rueckId = null; };
"""


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class HinweisInDerOberflaeche(unittest.TestCase):
    """grundlage.js: Erkennung und Band, ohne von selbst neu zu laden."""

    def setUp(self):
        """Liest grundlage.js."""
        self.js = lesen("grundlage.js")

    def lauf(self, plattform: str, vorab: str, ablauf: str) -> dict:
        """Führt die Erkennung mit Attrappen aus (vorab: Registrierung oder fetch) und liefert das Protokoll samt NEUE_VERSION."""
        konstanten = [z for z in self.js.splitlines() if z.startswith(("const NEU_LADEN_WARTEN_MS = ", "const NEU_LADEN_HOECHSTENS_MS = ", "const NEUE_VERSION_MELDUNG = ", "const ohneNetz = ", "const FEHLER_SPEICHER = "))] + ["function fehlerMerken() {}", "function eingabeGespeichert() {}", 'const RUECKGAENGIG_ENDE = "/rueckgaengig/ende";', 'const VORSCHAU_ENDE = "/vorschau";']   # api() merkt Serverfehler (Debugging 29.11.2026)
        teile = "\n".join([*konstanten, *(funktion(self.js, n) for n in ("api", "neueVersionMelden", "versionPruefen", "versionJetzt", "wartendeBeobachten", "neuLaden"))])
        return node(f"""{OBERFLAECHE}
let PLATTFORM = "{plattform}";
{vorab}
{teile}
(async () => {{ {ablauf}; await new Promise(ok => setTimeout(ok, 50)); console.log(JSON.stringify({{...p, neu: NEUE_VERSION}})); }})();""")

    @staticmethod
    def registrierung(wartet: bool, fehler: bool = False) -> str:
        """Attrappe der Registrierung des Dienst-Skripts: wartet = ein neues ist schon eingelagert."""
        return f"""const reg = {{waiting: {"{}" if wartet else "null"}, installing: null, hoerer: [],
  update: async () => {{ p.update++; if ({str(fehler).lower()}) throw new Error("offline"); }}, addEventListener(n, f) {{ this.hoerer.push(f); }}}};
Object.defineProperty(globalThis, "navigator", {{value: {{serviceWorker: {{controller: {{}}, getRegistration: async () => reg}}}}, configurable: true}});"""

    def test_ohne_server_gleiche_version_kein_hinweis(self):
        p = self.lauf("browser", self.registrierung(False), "wartendeBeobachten(reg); await versionPruefen()")
        self.assertEqual((p["update"], p["neu"], p["band"], p["reload"]), (1, False, 0, 0))

    def test_ohne_server_neue_version_zeigt_band(self):
        p = self.lauf("browser", self.registrierung(True), "wartendeBeobachten(reg)")
        self.assertEqual((p["neu"], p["band"], p["reload"]), (True, 1, 0))

    def test_ohne_server_neue_version_nach_dem_einlagern(self):
        vorab = self.registrierung(False) + """
const neu = {state: "installing", hoerer: [], addEventListener(n, f) { this.hoerer.push(f); }};"""
        p = self.lauf("browser", vorab, """wartendeBeobachten(reg); reg.installing = neu; reg.hoerer.forEach(f => f());
  neu.state = "installed"; reg.installing = null; reg.waiting = neu; neu.hoerer.forEach(f => f()); neu.hoerer.forEach(f => f())""")
        self.assertEqual((p["neu"], p["band"], p["reload"]), (True, 1, 0))       # zweimal gemeldet, ein Band

    def test_ohne_server_fehler_beim_abruf_still(self):
        p = self.lauf("browser", self.registrierung(False, fehler=True), "await versionPruefen()")
        self.assertEqual((p["neu"], p["band"], p["toast"], p["reload"]), (False, 0, [], 0))

    @staticmethod
    def antwort(version) -> str:
        """Attrappe von fetch: Antwort mit Kopf X-Version, None wirft wie ohne Verbindung."""
        if version is None:
            return 'globalThis.fetch = async (u) => { p.api.push(u); throw new TypeError("Failed to fetch"); };'
        return f"""globalThis.fetch = async (u) => {{ p.api.push(u); return {{ok: true, headers: {{get: n => n === "X-Version" ? "{version}" : null}}, json: async () => ({{}})}}; }};"""

    def test_server_gleiche_version_kein_hinweis(self):
        p = self.lauf("server", self.antwort("20261122.1000"), "await versionPruefen()")
        self.assertEqual((p["api"], p["neu"], p["band"]), (["api/version"], False, 0))

    def test_server_neuere_version_zeigt_band(self):
        p = self.lauf("server", self.antwort("20261122.1200"), "await versionPruefen(); await versionPruefen()")
        self.assertEqual((p["neu"], p["band"], p["reload"]), (True, 1, 0))
        self.assertEqual(p["api"], ["api/version"])                            # gemeldet: nicht weiter fragen

    def test_server_fehler_beim_abruf_still(self):
        p = self.lauf("server", self.antwort(None), "await versionPruefen()")
        self.assertEqual((p["neu"], p["band"], p["toast"]), (False, 0, []))

    def test_verborgen_wird_nicht_gefragt(self):
        p = self.lauf("server", self.antwort("20261122.1200"), "document.hidden = true; await versionPruefen()")
        self.assertEqual(p["api"], [])

    def test_neu_laden_wartet_auf_die_synchronisierung(self):
        p = self.lauf("browser", self.registrierung(True), """netzLaeuft = true; const l = neuLaden(); await new Promise(ok => setTimeout(ok, 300));
  const vorher = p.reload; netzLaeuft = false; await l; p.vorher = vorher""")
        self.assertEqual((p["vorher"], p["reload"]), (0, 1))

    def test_neu_laden_wartet_auf_offene_schreibzugriffe(self):
        vorab = """let antworten; globalThis.fetch = async () => { await new Promise(ok => antworten = ok);
  return {ok: true, headers: {get: () => null}, json: async () => ({})}; };"""
        p = self.lauf("server", vorab, """const s = api("POST", "/abgleich/jetzt", {}); const l = neuLaden(); await new Promise(ok => setTimeout(ok, 300));
  p.vorher = p.reload; antworten(); await s; await l""")
        self.assertEqual((p["vorher"], p["reload"]), (0, 1))                 # Synchronisieren (auch GitHub) und Speichern laufen zu Ende

    def test_neu_laden_schliesst_rueckgaengig_sauber(self):
        p = self.lauf("server", "", 'rueckId = "x"; await neuLaden()')
        self.assertEqual((p["rueck"], p["reload"]), (True, 1))               # der Dienst erfährt das Ende, die Änderung bleibt

    def test_takt_und_plattformen(self):
        rumpf = funktion(self.js, "versionBeobachten")
        self.assertIn("setInterval(versionPruefen, VERSION_TAKT)", rumpf)
        self.assertIn("zurueckGedrosselt(versionPruefen)", rumpf)                     # beim Zurückkehren höchstens einmal je Minute, nicht ohne Netz
        self.assertIn('const VERSION_TAKT = 900000;', self.js)
        self.assertIn('const MIT_VERSIONSPRUEFUNG = ["server", "browser"];', self.js)   # Windows und Android haben die Release-Prüfung
        self.assertIn("versionBeobachten(); });", lesen("anlauf.js"))                # erst nach dem ersten Zeichnen (nachErsterSeite)

    def test_band_ist_fest_und_laedt_erst_auf_klick(self):
        band = funktion(lesen("darstellung.js"), "neueVersionBand")
        self.assertIn("Neue Version bereit", band)
        self.assertIn('kl("neuLaden")', band)
        self.assertNotIn("${", band.split("return", 1)[1].replace('${kl("neuLaden")}', ""))   # nur fester Text, keine Daten
        self.assertNotIn("reload", funktion(self.js, "neueVersionMelden"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class DienstSkriptWartet(unittest.TestCase):
    """mobil/web: Ein neues Dienst-Skript übernimmt nicht mitten in der Arbeit, sondern auf Klick bzw. beim nächsten Start."""

    def setUp(self):
        """Liest sw.js und start.js der Handy-App."""
        self.sw = lesen("sw.js", MOBIL)
        self.start = lesen("start.js", MOBIL)

    def dienst(self, ablauf: str) -> dict:
        """Führt sw.js mit Attrappen von self und caches aus und liefert, wie oft skipWaiting lief."""
        sw = self.sw.replace('"__VERSION__"', '"1"').replace("__DATEIEN__", "{}")
        return node(f"""const p = {{weiter: 0}}, hoerer = {{}};
globalThis.self = {{location: {{href: "https://beispiel.invalid/app/sw.js", origin: "https://beispiel.invalid"}}, addEventListener: (n, f) => hoerer[n] = f,
  skipWaiting: async () => p.weiter++, clients: {{claim: async () => {{}}}}}};
globalThis.caches = {{open: async () => ({{match: async () => null, put: async () => {{}}}}), keys: async () => []}};
{sw}
(async () => {{ {ablauf}; console.log(JSON.stringify(p)); }})();""")

    def test_installieren_uebernimmt_nicht_von_selbst(self):
        p = self.dienst("let w; hoerer.install({waitUntil: x => w = x}); await w")
        self.assertEqual(p["weiter"], 0)

    def test_nur_die_bitte_weiter_uebernimmt(self):
        p = self.dienst('hoerer.message({data: "irgendwas"}); hoerer.message({data: {art: "weiter"}}); hoerer.message({data: "weiter"})')
        self.assertEqual(p["weiter"], 1)

    def lauf_start(self, wartet: bool, eigener: bool = True, wechsel: bool = True, laedt: bool = False) -> dict:
        """Führt geladen() und wartendeUebernehmen() aus start.js mit Attrappen aus."""
        teil = funktion(self.start, "geladen", "  ") + "\n" + funktion(self.start, "wartendeUebernehmen", "  ")
        return node(f"""const p = {{post: [], hoerer: 0}};
const WEITER = "weiter", UEBERNAHME_MS = 100, LADEN_HOECHSTENS_MS = 1000, LADERUHE_MS = 1;
const window = {{addEventListener: (n, f) => setTimeout(() => {{ p.geladen = true; f(); }}, 30)}};
const document = {{readyState: "{'loading' if laedt else 'complete'}"}};
const eigenerDienst = () => {str(eigener).lower()};
const w = {{postMessage: m => {{ p.post.push(m); p.beiWeiter = !!p.geladen; if ({str(wechsel).lower()}) setTimeout(() => sw.f && sw.f(), 5); }}}};
const sw = {{getRegistration: async () => ({{waiting: {"w" if wartet else "null"}}}), addEventListener(n, f) {{ if (n === "controllerchange") {{ this.f = f; p.hoerer++; }} }}}};
Object.defineProperty(globalThis, "navigator", {{value: {{serviceWorker: sw}}, configurable: true}});
{teil}
(async () => {{ p.ergebnis = await wartendeUebernehmen(); console.log(JSON.stringify(p)); }})();""")

    def test_start_ohne_wartendes_laeuft_normal(self):
        self.assertEqual(self.lauf_start(False), {"post": [], "hoerer": 0, "ergebnis": False})

    def test_start_uebernimmt_das_wartende(self):
        self.assertEqual(self.lauf_start(True), {"post": ["weiter"], "hoerer": 1, "beiWeiter": False, "ergebnis": True})

    def test_start_bittet_erst_nach_dem_laden(self):
        """Holt die Seite noch Dateien, hielt Chrome die Übernahme auf, und die alte Version lief weiter (27.12.2026)."""
        p = self.lauf_start(True, laedt=True)
        self.assertEqual((p["beiWeiter"], p["ergebnis"]), (True, True))

    def test_start_ohne_wechsel_laedt_nicht_neu(self):
        self.assertFalse(self.lauf_start(True, wechsel=False)["ergebnis"])     # sonst liefe die Seite endlos neu

    def test_start_fremdes_dienst_skript_unberuehrt(self):
        self.assertEqual(self.lauf_start(True, eigener=False)["post"], [])

    def test_uebernahme_vor_rechenkern_und_nach_der_sperre(self):
        los = funktion(self.start, "los", "  ")
        self.assertLess(los.index("if (!frei)"), los.index("await wartendeUebernehmen()"))
        self.assertLess(los.index("await wartendeUebernehmen()"), los.index("kernStarten(person)"))
        self.assertNotIn('"controllerchange", neueVersion', self.start)       # mitten in der Arbeit übernimmt kein Dienst-Skript mehr von selbst


if __name__ == "__main__":
    unittest.main()
