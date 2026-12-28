# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 8, Web-App ohne Server, in echtem Chrome (nur erfundene Daten, nur lokale Attrappen).

(fuenf_aenderungen) GitHub antwortet nie; fünf Änderungen hintereinander über die Seite (api(), wie jede Eingabe): Der Rechenkern steht nie still
  (seit 27.12.2026 fragt kern.js vorab asynchron nach, vorher nur der erste Sync bis zur Frist von 15 s), danach wartet die Staffel (1/5/15 min) und keine Änderung stößt einen weiteren Sync an.
  Nichts geht verloren: Von Hand gleicht danach alle fünf Tage ab.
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

STILLSTAND_MAX_S = 3             # alle fünf Änderungen zusammen: die Vorprüfung von kern.js hält den Rechenkern nicht an; vorher ein Sync bis zur Frist (15 s)
HAND_MAX_S = 25

JS8 = r"""
const FUENF = ["2027-02-01", "2027-02-02", "2027-02-03", "2027-02-04", "2027-02-05"];
// Fünf Änderungen über api() der Seite (löst syncBald aus); eine Sonde fragt alle 400 ms den Rechenkern und misst, wie lange er antwortet.
async function fuenfAenderungenFall() {
  await syncEinrichten7();
  await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  sim.fehler = [{wenn: m => m !== "OPTIONS", art: "halten", rest: -1}]; sim.halten = [];   // GitHub antwortet auf nichts, auch nicht auf die Vorprüfung beim Öffnen
  await oeffnen(); await bis(() => js(UEBERSICHT), 60000); await warte(3000);              // neuer Arbeitsfaden: die gelungene Vorprüfung von eben gilt nicht mehr; api() antwortet erst, wenn die Seite fertig ist
  let aus = false; const antworten = [];
  const sonde = (async () => { while (!aus) { const t = Date.now(); await ant("GET", "api/monat/2027/2"); antworten.push(Date.now() - t); await warte(400); } })();
  const diag = await js(`JSON.stringify({p: PLATTFORM, h: document.hidden, a: autoLokal(), s: syncErlaubt(), n: NETZ, o: ohneNetz(), r: !!rueckId, d: typeof DEMO !== "undefined" ? DEMO : "x", bald: SYNC_BALD_MS})`);
  await js(`window.__f = []; const o = window.fetch; window.fetch = (u, i) => { __f.push(((i && i.method) || "GET") + " " + u + " " + (i && i.body || "").slice(0, 60)); const p = o(u, i); if (String(u).includes("jetzt")) p.then(r => r.clone().text()).then(t => __f.push("ANTWORT " + t.slice(0, 400))); return p; }; 1`);
  const aenderungen = [], antw = [];
  for (const d of FUENF) {
    const t = Date.now();
    const r = await js(`api("PUT", "/tag", {datum: ${JSON.stringify(d)}, ho: "8:00", dst: "", art: "", notiz: ""})`);
    if (r?.rueckgaengig?.id) await ant("POST", "api/rueckgaengig/ende", {id: r.rueckgaengig.id});   // wie die Leiste nach ihrer Zeit; offen wartete die Automatik und ginge nie ins Netz
    aenderungen.push(Date.now() - t); antw.push(JSON.stringify(r).slice(0, 120));
    await warte(8000);
  }
  await warte(20000);
  aus = true; await sonde;
  const stillstand = antworten.filter(ms => ms > 1000).reduce((a, b) => a + b, 0);
  const gehalten = sim.halten.length;
  sim.fehler = [];
  const t3 = Date.now(), hand = await ant("POST", "api/abgleich/jetzt", {passwort: SYNC_PW});
  return {spur: await js(`JSON.stringify(__f.filter(x => !x.includes("monat")))`), diag, stillstand, laengste: Math.max(...antworten), haenger: antworten.filter(ms => ms > 5000).length, gehalten, aenderungen, antw, hand: hand.status, handMs: Date.now() - t3,
    tage: await tage7(), dateien: [...sim.dateien.keys()].length, meldungen: meldungen.slice(0, 5)};
}
const FAELLE8 = `  fuenf_aenderungen: () => fuenfAenderungenFall(),
`
"""


def _treiber() -> str:
    """Der Treiber aus Durchgang 7 mit dem Fall dieser Datei."""
    t = _treiber_dbg7()
    faelle = JS8.rsplit("const FAELLE8 = `", 1)
    return t.replace("const FAELLE = {", faelle[0] + "const FAELLE = {", 1).replace(ANFANG_ALT, faelle[1].rsplit("`", 1)[0] + ANFANG_ALT, 1)


def _lauf(fall: str) -> dict:
    """Baut die Web-App (zweimal, wie Durchgang 5) und spielt genau einen Fall im eigenen Treiber durch."""
    ordner = tempfile.mkdtemp(prefix="pruef-dbg8-")
    try:
        web, web_b = _bauen_zwei(ordner)
        treiber = os.path.join(ordner, "treiber.mjs")
        with open(treiber, "w", encoding="utf-8") as f:
            f.write(_treiber())
        return _lauf_zwei(treiber, web, web_b, fall)
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


@unittest.skipIf(GRUND, GRUND)
class WebAppDurchgang8(unittest.TestCase):
    """Fünf Änderungen bei toter GitHub-Verbindung in Chrome."""

    def test_fuenf_aenderungen_halten_den_rechenkern_nur_einmal_auf(self):
        e = _lauf("fuenf_aenderungen")
        print("MESSUNG", {k: e.get(k) for k in ("stillstand", "laengste", "haenger", "gehalten", "aenderungen", "antw", "handMs", "fehler", "diag", "spur")}, file=sys.stderr)
        self.assertNotIn("fehler", e, e)
        self.assertLess(e["stillstand"], STILLSTAND_MAX_S * 1000, f"Rechenkern stand {e['stillstand']} ms still: {e}")
        self.assertLessEqual(e["haenger"], 1, e)
        self.assertEqual(e["hand"], 200, e)
        self.assertLess(e["handMs"], HAND_MAX_S * 1000, e)
        self.assertEqual(sorted(e["tage"]), [f"{d}:08:00" for d in ("2027-02-01", "2027-02-02", "2027-02-03", "2027-02-04", "2027-02-05")], "nichts verloren")
        self.assertEqual(e["dateien"], 1, "nichts doppelt")


if __name__ == "__main__":
    unittest.main()
