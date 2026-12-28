# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""GitHub-Vorprüfung der Web-App ohne Server in echtem Chrome (27.12.2026, nur erfundene Daten, nur lokale Attrappe, nie eine echte Verbindung).

(haengt) GitHub antwortet nie: Speichern und Lesen der Seite antworten während des automatischen Synchronisierens in unter 1 s (vorher rund 14 s);
  der Sync scheitert mit derselben Meldung wie ohne Verbindung, von Hand nach der Prüffrist (vorher Frist 15 s); zwei Änderungen währenddessen gehen nicht verloren.
(langsam_und_status) GitHub antwortet erst nach 2 s, mit 401, 403 oder 500: gilt als erreichbar, der Sync läuft durch Python; eine gelungene Prüfung gilt 60 s (eine Frage).
(netz_wieder) Netz weg und wieder da: der nächste Sync von Hand gelingt, nichts doppelt, nichts verloren.
(ohne_github) Ohne eingetragenes GitHub löst keine Anfrage eine Verbindung aus.
Bau, Dateiserver, Chrome-Steuerung und GitHub-Attrappe kommen aus test_gegen_dbg7_2612_webapp.py und test_gegen_dbg5_2612_webapp.py."""
import os
import shutil
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_dbg5_2612_webapp import _bauen_zwei, _lauf_zwei  # noqa: E402
from test_gegen_dbg7_2612_webapp import ANFANG_ALT, _treiber as _treiber_dbg7  # noqa: E402
from test_gegen_starthaenger import GRUND  # noqa: E402

TIPPEN_MAX_MS = 1000                       # Speichern und Lesen während des Wartens auf GitHub
PRUEFFRIST_MS = 8000                       # GITHUB_FRIST_MS in kern.js
HAND_MAX_MS = PRUEFFRIST_MS + 4000         # von Hand: Prüffrist plus Rechenreserve (vorher Frist 15 s plus Reserve)
FAELLE = ("gh_haengt", "gh_langsam_und_status", "gh_netz_wieder", "gh_ohne_github")
HALTEN_ALLES = 'sim.fehler = [{wenn: (m) => m !== "OPTIONS", art: "halten", rest: -1}]; sim.halten = [];'
SIM_HALTEN_ALT = 'if (f.art === "halten") { sim.halten.push(id); return; }'
SIM_VERZOEGERT = SIM_HALTEN_ALT + ' if (f.art === "verzoegert") { setTimeout(() => normal(), f.ms); return; }'

JS_NEU = r"""
const TAGE_G = ["2027-02-01", "2027-02-03", "2027-02-04"];
const fragen = () => sim.log.filter(z => z === "GET /").length;                       // Vorprüfungen (das Verbinden ist vor sim.log = [])
async function einrichtenG(haltenVorOeffnen = false) {
  await syncEinrichten7();
  await tagPut7(TAGE_G[0]);
  await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});                      // schließt das Rückgängig-Fenster
  if (haltenVorOeffnen) { __HALTEN__ }                                                // auch die Vorprüfung beim Öffnen bekommt keine Antwort
  await oeffnen();                                                                   // neuer Arbeitsfaden: die gelungene Prüfung davor gilt nicht mehr
  await bis(() => js(UEBERSICHT), 60000);
  await warte(1500);
  sim.log = [];
}
async function haengtG() {
  await einrichtenG(true);
  const t0 = Date.now();
  const auto = ant("POST", "api/abgleich/jetzt", {automatik: true}).then(a => ({status: a.status, ms: Date.now() - t0, text: a.body?.fehler || ""}));
  await warte(500);
  const tippen = [];
  for (const d of TAGE_G.slice(1)) { const t = Date.now(); await tagPut7(d); tippen.push(Date.now() - t); }
  const t1 = Date.now(); await ant("GET", "api/monat/2027/2"); const lesenMs = Date.now() - t1;
  const erster = await auto;
  const t2 = Date.now(), hand = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}), handMs = Date.now() - t2;
  const python = sim.log.filter(z => z.includes("/contents/")).length;                // so viele Anfragen haben Python erreicht: keine
  sim.fehler = [];
  const danach = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  return {tippen, lesenMs, erster, hand: {status: hand.status, ms: handMs, text: hand.body?.fehler || ""}, python, danach: danach.status,
    dateien: [...sim.dateien.keys()].length, tage: await tage7(), meldungen: meldungen.slice(0, 5)};
}
async function langsamUndStatusG() {
  await einrichtenG();
  sim.fehler = [{wenn: (m, p) => m === "GET" && p === "/", art: "verzoegert", ms: 2000, rest: -1}];
  const t0 = Date.now(), langsam = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}), langsamMs = Date.now() - t0;
  const nachLangsam = {log: sim.log.slice(0, 12), fragen: fragen(), python: sim.log.filter(z => z.includes("/contents/")).length};
  const t1 = Date.now(), nochmal = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}), nochmalMs = Date.now() - t1;
  const gueltig = {status: nochmal.status, ms: nochmalMs, fragen: fragen()};          // eine gelungene Prüfung gilt: keine zweite Frage
  const stufen = [];
  for (const code of [401, 403, 500]) {
    await oeffnen();                                                                   // neuer Arbeitsfaden: keine gemerkte Prüfung
    await bis(() => js(UEBERSICHT), 60000);
    sim.fehler = [{wenn: (m, p) => m === "GET" && p === "/", art: "status", code, rest: -1}]; sim.log = [];
    const t = Date.now(), a = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
    stufen.push({code, status: a.status, ms: Date.now() - t, text: a.body?.fehler || "", python: sim.log.filter(z => z.includes("/contents/")).length});
  }
  return {langsam: {status: langsam.status, ms: langsamMs}, nachLangsam, gueltig, stufen, dateien: [...sim.dateien.keys()].length, meldungen: meldungen.slice(0, 5)};
}
async function netzWiederG() {
  await einrichtenG();
  sim.fehler = [{wenn: (m) => m !== "OPTIONS", art: "abbruch", rest: -1}];             // Verbindung reißt sofort
  const t0 = Date.now(), weg = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}), wegMs = Date.now() - t0;
  await tagPut7(TAGE_G[1]);
  sim.fehler = [];
  const t1 = Date.now(), da = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW}), daMs = Date.now() - t1;
  const nochmal = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  return {weg: {status: weg.status, ms: wegMs, text: weg.body?.fehler || ""}, da: {status: da.status, ms: daMs}, nochmal: nochmal.status,
    dateien: [...sim.dateien.keys()].length, tage: await tage7(), meldungen: meldungen.slice(0, 5)};
}
async function ohneGithubG() {
  await starten();
  sim.log = []; sim.getroffen = 0;
  await tagPut7(TAGE_G[0]);
  await ant("POST", "api/abgleich/jetzt", {automatik: true});
  await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  await ant("PUT", "api/abgleich", {name: "Testgerät"});
  await warte(1500);
  return {log: sim.log, getroffen: sim.getroffen, tage: await tage7(), meldungen: meldungen.slice(0, 5)};
}
const FAELLE_G = `  gh_haengt: () => haengtG(),
  gh_langsam_und_status: () => langsamUndStatusG(),
  gh_netz_wieder: () => netzWiederG(),
  gh_ohne_github: () => ohneGithubG(),
`
"""


def _treiber() -> str:
    """Der Treiber aus Durchgang 7 mit der verzögerten Antwort der Attrappe und den Fällen dieser Datei."""
    t = _treiber_dbg7()
    assert SIM_HALTEN_ALT in t and ANFANG_ALT in t
    neu = JS_NEU.replace("__HALTEN__", HALTEN_ALLES)
    faelle = neu.rsplit("const FAELLE_G = `", 1)
    return (t.replace(SIM_HALTEN_ALT, SIM_VERZOEGERT, 1).replace("const FAELLE = {", faelle[0] + "const FAELLE = {", 1)
            .replace(ANFANG_ALT, faelle[1].rsplit("`", 1)[0] + ANFANG_ALT, 1))


@unittest.skipIf(GRUND, GRUND)
class GithubVorpruefung(unittest.TestCase):
    """Die Vorprüfung in kern.js im echten Chrome; jeder Fall im eigenen Lauf (zwei Bauten wie Durchgang 5)."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App einmal und spielt alle Fälle nacheinander durch."""
        ordner = tempfile.mkdtemp(prefix="pruef-gh2712-")
        try:
            web, web_b = _bauen_zwei(ordner)
            treiber = os.path.join(ordner, "treiber.mjs")
            with open(treiber, "w", encoding="utf-8") as f:
                f.write(_treiber())
            cls.ergebnis = {fall: _lauf_zwei(treiber, web, web_b, fall) for fall in FAELLE}
        finally:
            shutil.rmtree(ordner, ignore_errors=True)
        for fall, e in cls.ergebnis.items():
            print("MESSUNG", fall, {k: v for k, v in e.items() if k != "meldungen"}, file=sys.stderr)

    def test_haengt_speichern_bleibt_schnell_sync_scheitert_wie_ohne_verbindung(self):
        e = self.ergebnis["gh_haengt"]
        self.assertNotIn("fehler", e, e)
        self.assertTrue(all(ms < TIPPEN_MAX_MS for ms in e["tippen"]), e)
        self.assertLess(e["lesenMs"], TIPPEN_MAX_MS, e)
        self.assertEqual(e["erster"]["status"], 200, "die Automatik bleibt still und versucht es nach der Staffel wieder")
        self.assertNotEqual(e["hand"]["status"], 200, e)
        self.assertTrue(e["hand"]["text"], "Meldung wie ohne Verbindung")
        self.assertLess(e["hand"]["ms"], HAND_MAX_MS, e)
        self.assertEqual(e["python"], 0, "keine Anfrage erreicht GitHub")
        self.assertEqual(e["danach"], 200, e)
        self.assertEqual(sorted(e["tage"]), [f"{d}:08:00" for d in ("2027-02-01", "2027-02-03", "2027-02-04")], "nichts verloren")
        self.assertEqual(e["dateien"], 1, "nichts doppelt")

    def test_langsam_und_fehlerstatus_gelten_als_erreichbar(self):
        e = self.ergebnis["gh_langsam_und_status"]
        self.assertNotIn("fehler", e, e)
        self.assertEqual(e["langsam"]["status"], 200, e)
        self.assertGreaterEqual(e["langsam"]["ms"], 1900, e)
        self.assertEqual(e["nachLangsam"]["fragen"], 1, e)
        self.assertGreater(e["nachLangsam"]["python"], 0, "Python kam an GitHub")
        self.assertEqual(e["gueltig"]["status"], 200, e)
        self.assertEqual(e["gueltig"]["fragen"], 1, "eine gelungene Prüfung gilt 60 s: keine zweite Frage")
        self.assertEqual([s["code"] for s in e["stufen"]], [401, 403, 500])
        for s in e["stufen"]:
            self.assertGreater(s["python"], 0, f"Statuscode {s['code']} gilt als erreichbar, der Sync läuft durch Python: {s}")
            self.assertLess(s["ms"], PRUEFFRIST_MS, s)

    def test_netz_weg_und_wieder_da(self):
        e = self.ergebnis["gh_netz_wieder"]
        self.assertNotIn("fehler", e, e)
        self.assertNotEqual(e["weg"]["status"], 200, e)
        self.assertEqual(e["da"]["status"], 200, e)
        self.assertEqual(e["nochmal"], 200, e)
        self.assertEqual(e["dateien"], 1, "nichts doppelt")
        self.assertEqual(sorted(e["tage"]), ["2027-02-01:08:00", "2027-02-03:08:00"], "nichts verloren")

    def test_ohne_github_keine_verbindung(self):
        e = self.ergebnis["gh_ohne_github"]
        self.assertNotIn("fehler", e, e)
        self.assertEqual(e["log"], [], "ohne GitHub-Ziel geht nichts an api.github.com")
        self.assertEqual(e["getroffen"], 0)
        self.assertEqual(e["tage"], ["2027-02-01:08:00"])


if __name__ == "__main__":
    unittest.main()
