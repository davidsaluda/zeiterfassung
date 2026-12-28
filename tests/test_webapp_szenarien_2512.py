# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Web-App ohne Server in echtem Chrome: weitere Alltagsfälle (Fehlersuche 25.12.2026).

(zweiter_tab) Ein zweites Fenster stört das erste nicht: Es meldet „schon offen“, die Einträge des ersten bleiben.
(offline) Server weg: Die App startet aus dem Gerät, speichert und behält ihre Einträge.
(abbruch) Das Fenster wird mitten im Speichern geschlossen: Die App startet danach wieder, die Daten sind heil, nichts Fremdes taucht auf.
Bau, Dateiserver und Chrome-Steuerung kommen aus tests/test_gegen_starthaenger.py."""
import concurrent.futures
import os
import shutil
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_starthaenger import GRUND, LAGER, TREIBER, _lauf, web_bauen  # noqa: E402

FAELLE = ("zweiter_tab", "offline", "abbruch")
ANFANG = "const FAELLE = {"
SERVER_ANFANG = "const server = http.createServer((anf, ant) => {"
NEUE_FAELLE = ANFANG + r"""
  async zweiter_tab() {
    await starten();
    const vorher = await tagSetzen("2027-02-01");
    const ziel = (await cdp("Target.createTarget", {url: ADRESSE + "?zwei=1#/start"})).targetId;
    const zwei = (await cdp("Target.attachToTarget", {targetId: ziel, flatten: true})).sessionId;
    await warte(500);
    const text = await bis(async () => (await js2(zwei, STARTTEXT)).includes("schon in einem anderen Fenster"), 30000);
    const zweiText = await js2(zwei, STARTTEXT);
    const danach = await tagSetzen("2027-02-02");
    return {vorher, danach, text, zweiText, tage: await tageLesen()};
  },
  async offline() {
    await starten();
    const vorher = await tagSetzen("2027-02-01");
    netzAus = true;
    await oeffnen();
    const ms = await bis(() => js(UEBERSICHT), 30000);
    const speichern = ms === null ? null : await tagSetzen("2027-02-02");
    await oeffnen();
    const ms2 = await bis(() => js(UEBERSICHT), 30000);
    return {vorher, ms, ms2, speichern, text: await js(STARTTEXT), tage: ms2 === null ? null : await tageLesen()};
  },
  async abbruch() {
    await starten();
    let alt = (await cdp("Target.getTargets")).targetInfos.find(t => t.type === "page").targetId;
    const versucht = [], nichtGestartet = [];
    for (let i = 1; i <= 14; i++) {
      const d = "2027-02-" + String(i).padStart(2, "0");
      await cdp("Target.closeTarget", {targetId: alt}).catch(() => {});
      await warte(300);
      const ziel = (await cdp("Target.createTarget", {url: ADRESSE + "?n=" + Date.now() + "#/start"})).targetId;
      seite = (await cdp("Target.attachToTarget", {targetId: ziel, flatten: true})).sessionId;
      alt = ziel;
      if (await bis(() => js(UEBERSICHT), 60000) === null) { nichtGestartet.push(d); continue; }
      versucht.push(d);
      cdp("Runtime.evaluate", {expression: `fetch("api/tag", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({datum: "${d}", ho: "8:00", dst: "", art: "", notiz: ""})})`}, seite).catch(() => {});
      await warte(i * 15);
    }
    await cdp("Target.closeTarget", {targetId: alt}).catch(() => {});
    await warte(500);
    const ziel = (await cdp("Target.createTarget", {url: ADRESSE + "?ende=1#/start"})).targetId;
    seite = (await cdp("Target.attachToTarget", {targetId: ziel, flatten: true})).sessionId;
    const ms = await bis(() => js(UEBERSICHT), 60000);
    return {vorher: 200, versucht, nichtGestartet, ms, pruefen: ms === null ? null : await js(`fetch("api/pruefen").then(r => r.status)`), tage: ms === null ? null : await tageLesen()};
  },
"""
HELFER = r"""
let netzAus = false;
// Wertet text in einer anderen Sitzung (zweites Fenster) aus.
const js2 = async (sitzung, text) => { try { const r = await cdp("Runtime.evaluate", {expression: text, awaitPromise: true, returnByValue: true}, sitzung); return r.result.value ?? ""; } catch { return ""; } };
async function starten() {
  await oeffnen();
  if (await bis(() => js(UEBERSICHT), 60000) === null) throw new Error("Die App startet nicht: " + await js(STARTTEXT));
}
const tagSetzen = datum => anfrage("PUT", "api/tag", {datum, ho: "8:00", dst: "", art: "", notiz: ""});
const tageLesen = () => js(`fetch("api/monat/2027/2").then(r => r.json()).then(m => m.tage.filter(t => t.ho && t.ho !== "00:00").map(t => t.datum))`);
"""
SERVER_NEU = SERVER_ANFANG + """
  if (netzAus) { anf.socket.destroy(); return; }"""


def _treiber() -> str:
    """Der Treiber aus test_gegen_starthaenger mit den Fällen dieser Datei und einem abschaltbaren Server."""
    if ANFANG not in TREIBER or SERVER_ANFANG not in TREIBER:
        raise AssertionError("Treiber umgebaut: Anfang der Fälle oder des Servers fehlt")
    return TREIBER.replace(SERVER_ANFANG, SERVER_NEU, 1).replace(ANFANG, HELFER + NEUE_FAELLE, 1)


@unittest.skipIf(GRUND, GRUND)
class AlltagImBrowser(unittest.TestCase):
    """Zweites Fenster, kein Netz und ein Abbruch beim Speichern kosten keine Einträge."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App einmal und spielt alle Fälle parallel durch."""
        ordner = tempfile.mkdtemp(prefix="pruef-szenarien-")
        try:
            web, treiber = os.path.join(ordner, "web"), os.path.join(ordner, "treiber.mjs")
            web_bauen.bauen(web, LAGER)
            with open(treiber, "w", encoding="utf-8") as f:
                f.write(_treiber())
            with concurrent.futures.ThreadPoolExecutor(len(FAELLE)) as pool:
                cls.ergebnis = dict(zip(FAELLE, pool.map(lambda fall: _lauf(treiber, web, fall), FAELLE)))
        finally:
            shutil.rmtree(ordner, ignore_errors=True)

    def _fall(self, name: str) -> dict:
        """Ergebnis des Falls; rot, wenn der Treiber scheiterte oder schon das erste Speichern nicht gelang."""
        e = self.ergebnis[name]
        self.assertNotIn("fehler", e, e)
        self.assertEqual(e["vorher"], 200, e)
        return e

    def test_zweites_fenster_stoert_das_erste_nicht(self):
        e = self._fall("zweiter_tab")
        self.assertIsNotNone(e["text"], e)
        self.assertEqual(e["danach"], 200, e)
        self.assertEqual(e["tage"], ["2027-02-01", "2027-02-02"], e)

    def test_ohne_netz_startet_speichert_und_behaelt(self):
        e = self._fall("offline")
        self.assertIsNotNone(e["ms"], e)
        self.assertEqual(e["speichern"], 200, e)
        self.assertEqual(e["tage"], ["2027-02-01", "2027-02-02"], e)

    def test_abbruch_beim_speichern_beschaedigt_nichts(self):
        e = self._fall("abbruch")
        self.assertEqual(e["nichtGestartet"], [], e)
        self.assertIsNotNone(e["ms"], e)
        self.assertEqual(e["pruefen"], 200, e)
        self.assertTrue(set(e["tage"]) <= set(e["versucht"]), e)


if __name__ == "__main__":
    unittest.main()
