# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Web-Funde 08.12.2026 Nr. 3, 4, 5, 6, 7, 8 und 14: keine doppelten Abfragen, kein Takt im Hintergrund, kein wachsender Speicher.

Jeder Test führt die betroffene Funktion der Oberfläche in Node mit Attrappen aus und zählt die Abfragen an den Dienst (bzw. die Aufrufe).
Alles läuft in einer eigenen Funktion, damit die Attrappen (document, localStorage, setInterval) die Namen von Node nicht stören."""
import json
import os
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_uebersicht_anordnen import MIT_NODE  # noqa: E402


def _node(*teile: str) -> object:
    """Führt die Teile als ein Programm in einer eigenen Funktion aus; das Programm gibt sein Ergebnis mit aus(wert) zurück (JSON)."""
    prog = "(async () => {\nconst aus = w => console.log(JSON.stringify(w));\n" + "\n".join(teile) + "\n})();"
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


# Attrappe für api: merkt „METHODE Pfad“ in PFADE und antwortet aus ANTW (Pfad -> Antwort), sonst {}.
API = "const PFADE = []; const api = async (m, p) => { PFADE.push(m + ' ' + p); return p in ANTW ? ANTW[p] : {}; };"
# Wartet, bis alle angestoßenen Abfragen der Attrappen durch sind.
WARTEN = "await new Promise(ok => setTimeout(ok, 20));"


@MIT_NODE
class UrlaubEinmalGeholt(unittest.TestCase):
    """Nr. 3: Die Seite Urlaub holt GET /urlaub/<J> einmal; seitePlanung nimmt die Antwort von urlaubKarten, wenn das Jahr passt."""

    def _pfade(self, daten_jahr):
        """Pfade, die seitePlanung am 16.03.2037 abfragt, wenn urlaubKarten zuvor das Jahr daten_jahr geholt hat; dazu planFamilie."""
        return _node("const ANTW = {}; let planZeiten = [], planFamilie = false; const planHeute = () => '2037-03-16';",
                     f"const window = {{urlaubDaten: {{jahr: {daten_jahr}, familientage_aktiv: true}}}};",
                     "const karteMitTitel = () => '', planListe = () => '', planKalenderLink = () => {};", API,
                     block(lesen("seiten/urlaub.js"), "async function seitePlanung("),
                     "await seitePlanung(); aus({pfade: PFADE, familie: planFamilie});")

    def test_gleiches_jahr_ohne_zweite_abfrage(self):
        r = self._pfade(2037)
        self.assertEqual(r["pfade"], ["GET /planung"])
        self.assertTrue(r["familie"])

    def test_anderes_jahr_fragt_selbst(self):
        """Seite Urlaub für 2036: die Planung gilt ab heute (2037) und holt dieses Jahr selbst."""
        self.assertEqual(sorted(self._pfade(2036)["pfade"]), ["GET /planung", "GET /urlaub/2037"])


@MIT_NODE
class SyncStandBeimStart(unittest.TestCase):
    """Nr. 4: Beim Start (Desktop, Android, Server) fragt die App GET /api/abgleich einmal, nicht dreimal; nach einem Sync beim Zurückkommen
    fragt sie den neuen Stand nach (sonst sähe seiteAktuellHalten die Übernahme nicht)."""

    def _lauf(self, auto: bool, danach: str = "", eingerichtet: bool = True, ordner: bool = None) -> list:
        """Startet syncStart mit Attrappen (auto: Automatik an; eingerichtet: Passwort und ein Ziel gesetzt; ordner: das Ziel ist ein Ordner,
        ohne Angabe wie eingerichtet) und führt danach aus; Rückgabe: alle Abfragen in Reihenfolge."""
        ordner = eingerichtet if ordner is None else ordner
        g = lesen("grundlage.js")
        return _node(f"const ANTW = {{'/abgleich': {{stand: 'a', konflikte: [], auto: {json.dumps(auto)}, passwort: {json.dumps(eingerichtet)}, ziel: {{eingerichtet: {json.dumps(ordner)}}}, sync_eingerichtet: {json.dumps(eingerichtet)}, fern: false}}, '/demo': {{aktiv: false}}}};",
                     "let STAND = null, KONFLIKTE = 0, ZURUECK_ZULETZT = 0, DEMO = null, ZUHOERER = null;",
                     "const ZURUECK_ABSTAND_MS = 60000, SEITE_TAKT = 120000, PLATTFORM = 'desktop';",
                     "const document = {hidden: false, addEventListener: (n, f) => { ZUHOERER = f; }}; const setInterval = () => 0;",
                     "const syncSymbol = () => {}, letzterNachholen = () => {}, modulAn = () => true, seitenName = () => 'monat', zeigen = () => {};",
                     "const syncErlaubt = () => true, neuZeichnen = () => true, zutunZahlLaden = () => {}, stempelAuffrischen = async () => {};", API,
                     "const SICHT_AUFGABEN = [];", "const sofortWartenAn = () => {}, seiteNeuPruefen = () => {};", block(g, "function beimSichtwechsel("), block(g, "async function syncStart("), block(g, "async function beimZurueckkommen("), block(g, "async function seiteAktuellHalten("),
                     f"await syncStart(); {WARTEN} {danach} aus(PFADE);")

    def test_start_ohne_automatik_einmal(self):
        self.assertEqual(self._lauf(False).count("GET /abgleich"), 1)

    def test_start_mit_automatik_fragt_nach_dem_sync_neu(self):
        """Mit Automatik: Stand holen, synchronisieren, den neuen Stand holen; vorher dreimal geholt."""
        pfade = self._lauf(True)
        self.assertEqual([p for p in pfade if "abgleich" in p], ["GET /abgleich", "POST /abgleich/jetzt", "GET /abgleich"])

    def test_automatik_ohne_eingerichteten_sync_schickt_nichts(self):
        """Server (Docker) ab Werk ohne Passwort: kein POST /abgleich/jetzt, der mit 400 scheiterte und rote „Zu tun“-Einträge brächte."""
        self.assertNotIn("POST /abgleich/jetzt", self._lauf(True, eingerichtet=False))

    def test_nur_server_synchronisiert_beim_zurueckkehren(self):
        """Fund uhrsync 16.12.2026 (Befund 2): Nur eigener Server oder GitHub, kein Ordner: Die Rückkehr synchronisiert trotzdem."""
        pfade = self._lauf(True, ordner=False)
        self.assertEqual([p for p in pfade if "abgleich" in p], ["GET /abgleich", "POST /abgleich/jetzt", "GET /abgleich"])

    def test_zurueckkommen_als_ereignis_fragt_selbst(self):
        """Der Zuhörer für visibilitychange bekommt ein Ereignis, keinen Stand: Er fragt den Stand selbst (Sync ist eben erst gelaufen)."""
        pfade = self._lauf(False, f"PFADE.length = 0; await ZUHOERER({{type: 'visibilitychange'}}); {WARTEN}")
        self.assertEqual(pfade.count("GET /abgleich"), 1)


@MIT_NODE
class DemoEinmalBeimStart(unittest.TestCase):
    """Nr. 5: Auf der Übersicht holt zeigen GET /api/demo nicht vorab (seiteStart holt ihn bei jedem Zeichnen selbst); andere Seiten wie bisher."""

    def _lauf(self, name: str, demo="null", fehler=False) -> dict:
        """Ruft demoVorLaden(name) mit DEMO = demo; fehler: der Dienst antwortet nicht. Rückgabe: Abfragen und DEMO danach."""
        return _node(f"let DEMO = {demo}; const PFADE = []; const api = async (m, p) => {{ PFADE.push(m + ' ' + p); if ({json.dumps(fehler)}) throw new Error('x'); return {{aktiv: true}}; }};",
                     block(lesen("grundlage.js"), "function demoVorLaden("),
                     f"await demoVorLaden({json.dumps(name)}); aus({{pfade: PFADE, demo: DEMO}});")

    def test_uebersicht_ohne_vorab(self):
        self.assertEqual(self._lauf("start")["pfade"], [])

    def test_andere_seite_einmal(self):
        r = self._lauf("monat")
        self.assertEqual((r["pfade"], r["demo"]), (["GET /demo"], {"aktiv": True}))

    def test_geladen_oder_fehler_wie_bisher(self):
        self.assertEqual(self._lauf("monat", demo="{aktiv: false}")["pfade"], [])
        self.assertEqual(self._lauf("monat", fehler=True)["demo"], {})

    def test_zeigen_nutzt_es(self):
        self.assertIn("demoVorLaden(seitenName());", block(lesen("grundlage.js"), "async function zeigen("))   # nurVorschau (Z11) fragt nichts ab


@MIT_NODE
class AmpelNichtImHintergrund(unittest.TestCase):
    """Nr. 6: Der Minutentakt der Quote-Ampel fragt bei verborgener App nicht; beim Zurückkommen holt die App die Ampel gleich."""

    def _ladungen(self, verborgen: bool) -> int:
        """Wie oft quoteAmpelLaufend bei laufender Uhr mit einer Seite, die ihre Quote-Karte live zeigt (quoteLiveStand), den Stand holt."""
        return _node(f"let n = 0; const document = {{hidden: {json.dumps(verborgen)}}};",
                     "let quoteLiveStand = {zeitraum: [2037, 3], qa: {}, teile: () => ({}), zuletzt: {}}; const quoteLiveZeichnen = () => {};",
                     "const stempelHeute = () => true, einOrt = () => '', quoteAmpelLaden = async () => { n++; return {}; };",
                     block(lesen("bausteine/quote_ampel.js"), "async function quoteAmpelLaufend("),
                     "await quoteAmpelLaufend(); aus(n);")

    def test_verborgen_keine_abfrage(self):
        self.assertEqual(self._ladungen(True), 0)

    def test_sichtbar_wie_bisher(self):
        self.assertEqual(self._ladungen(False), 1)

    def test_zurueckkommen_holt_die_ampel(self):
        zeile = next(z for z in lesen("anlauf.js").splitlines() if z.startswith('beimSichtwechsel(() => { if (!document.hidden'))
        self.assertIn("quoteAmpelLaufend()", zeile)


@MIT_NODE
class BeobachterGetrennt(unittest.TestCase):
    """Nr. 7: Meldet der ResizeObserver eine Karte, die nicht mehr im Dokument steht (Seite gewechselt), trennt er sich und passt nichts mehr ein."""

    def test_geloeste_karte_trennt(self):
        r = _node("let gzBeobachter = null, gzZuletzt = {punkte: [1]}, eingepasst = 0, getrennt = 0, rueckruf = null;",
                  "const karte = {isConnected: true, closest: () => null}, svg = {parentElement: karte, dataset: {gz: 'k'}};",   # closest: Kachel um das Bild (G1), hier keine
                  "const document = {querySelector: () => svg}, gzSchluessel = () => 'k', gzEinpassen = () => { eingepasst++; };",
                  "class ResizeObserver { constructor(f) { rueckruf = f; } observe() {} disconnect() { getrennt++; } }",
                  "const requestAnimationFrame = f => f();",
                  block(lesen("bausteine/gleitzeit_verlauf.js"), "function gzVerlaufEinpassen("),
                  "gzVerlaufEinpassen(); rueckruf(); karte.isConnected = false; rueckruf(); aus({eingepasst, getrennt});")
        self.assertEqual(r, {"eingepasst": 2, "getrennt": 1})


# localStorage-Attrappe: Werte als eigene Schlüssel (Object.keys wie im Browser), VOLL Schreibversuche scheitern wie bei voller Quote.
SPEICHER = ("let VOLL = 0; const localStorage = {}; Object.defineProperties(localStorage, {"
            "getItem: {value: k => Object.hasOwn(localStorage, k) ? localStorage[k] : null},"
            "setItem: {value: (k, v) => { if (VOLL > 0) { VOLL--; throw new Error('QuotaExceededError'); } localStorage[k] = String(v); }},"
            "removeItem: {value: k => { delete localStorage[k]; }}});")


@MIT_NODE
class SeitenMerkerBegrenzt(unittest.TestCase):
    """Nr. 8: Der Merker der zuletzt gezeigten Seiten (ho_seite_…) behält höchstens SEITEN_MERKER_MAX Seiten, die älteste fällt heraus.
    Ist der Speicher voll, verwirft er die gemerkten Seiten und schreibt noch einmal; andere Schlüssel bleiben."""

    def _lauf(self, schritte: str) -> dict:
        """Führt schritte mit seiteMerken aus; Rückgabe: {max, seiten (Hashes der gemerkten Seiten), andere (übrige Schlüssel)}."""
        g = lesen("grundlage.js")
        konst = [z for z in g.splitlines() if z.startswith("const SEITEN_MERKER")]
        return _node(SPEICHER, "const EIGEN = '';", block(g, "const speicher = {"), *konst,
                     next(z for z in g.splitlines() if z.startswith("function seitenCacheLeeren(")), block(g, "function seiteMerken("),
                     schritte,
                     "const k = Object.keys(localStorage);",
                     "aus({max: SEITEN_MERKER_MAX, seiten: k.filter(x => x.startsWith('ho_seite_#')).map(x => x.slice(9)),"
                     " andere: k.filter(x => !x.startsWith('ho_seite_'))});")

    def test_aelteste_faellt_heraus(self):
        r = self._lauf("for (let i = 0; i <= SEITEN_MERKER_MAX; i++) seiteMerken('ho_seite_#/tag/' + i, 'x');")
        self.assertEqual(len(r["seiten"]), r["max"])
        self.assertNotIn("#/tag/0", r["seiten"])
        self.assertIn(f"#/tag/{r['max']}", r["seiten"])

    def test_erneuter_besuch_rueckt_nach_hinten(self):
        r = self._lauf("for (let i = 0; i < SEITEN_MERKER_MAX; i++) seiteMerken('ho_seite_#/tag/' + i, 'x');"
                       " seiteMerken('ho_seite_#/tag/0', 'y'); seiteMerken('ho_seite_#/neu', 'z');")
        self.assertIn("#/tag/0", r["seiten"])
        self.assertNotIn("#/tag/1", r["seiten"])

    def test_voller_speicher_leert_und_schreibt_neu(self):
        r = self._lauf("localStorage.ho_ablage = 'a'; seiteMerken('ho_seite_#/alt', 'x'); VOLL = 1; seiteMerken('ho_seite_#/neu', 'y');")
        self.assertEqual(r["seiten"], ["#/neu"])
        self.assertIn("ho_ablage", r["andere"])

    def test_zeigen_nutzt_es(self):
        self.assertIn("seiteMerken(merk, demoBanner() + html)", block(lesen("grundlage.js"), "async function zeigen("))


@MIT_NODE
class SekundentaktNurMitUhr(unittest.TestCase):
    """Nr. 14: Der Sekundentakt zeichnet nur bei laufender Uhr und sichtbarer App; die Prüfung der Regelarbeitszeit läuft bei laufender Uhr weiter."""

    def _lauf(self, stempel: str, verborgen: bool) -> dict:
        """Ein Schlag des Sekundentakts; Rückgabe: wie oft gleitzeitLaufend und regelzeitPruefen liefen."""
        return _node(f"let g = 0, r = 0; const stempelDaten = {stempel}; const document = {{hidden: {json.dumps(verborgen)}}};",
                     "const gleitzeitLaufend = () => { g++; }, regelzeitPruefen = () => { r++; }, uhr = () => '', stempelSekunden = () => 0, $ = () => null;",
                     "const tagWechselPruefen = () => {};",   # Tageswechsel: eigener Test (test_heute_mitternacht_1212)
                     "let LAUFEND_STAND = ''; const pflichtHinweisLaufend = () => {}, laufendeMinuten = () => 0, laufendesKonto = () => 0;",   # Minutenwechsel: eigener Test (test_sync_web_1612)
                     block(lesen("anlauf.js"), "function sekundenTakt("),
                     "sekundenTakt(); aus({g, r});")

    def test_ohne_uhr_nichts(self):
        self.assertEqual(self._lauf("null", False), {"g": 0, "r": 0})
        self.assertEqual(self._lauf("{laeuft: false}", False), {"g": 0, "r": 0})

    def test_mit_uhr_wie_bisher(self):
        self.assertEqual(self._lauf("{laeuft: true}", False), {"g": 1, "r": 1})

    def test_verborgen_nur_pruefen(self):
        self.assertEqual(self._lauf("{laeuft: true}", True), {"g": 0, "r": 1})

    def test_takt_nutzt_es(self):
        self.assertIn("setInterval(sekundenTakt, ", lesen("anlauf.js"))


if __name__ == "__main__":
    unittest.main()
