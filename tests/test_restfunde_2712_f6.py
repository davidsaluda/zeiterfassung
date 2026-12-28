# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Restfund F6 (27.12.2026): stempelAuffrischen darf nach einem fehlgeschlagenen neueren Abruf den gültigen älteren nicht verlieren;
die offene Notiz der Karte Heute wird erst nach dem letzten Warten des Live-Stands gelesen."""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from webtext import block, lesen  # noqa: E402
from test_webapp import js_auszug  # noqa: E402


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class UhrAuffrischen(unittest.TestCase):
    """stempelAuffrischen mit zwei überlappenden Abrufen."""

    def lauf(self, antworten):
        """Führt zwei Abrufe nacheinander an; antworten: je Abruf Stand oder None (schlägt fehl), in Reihenfolge der Anfragen; die Antworten
        kommen in der Reihenfolge 'erste zuletzt'. Rückgabe: angezeigte Stände."""
        js = lesen("stempeluhr.js")
        prog = f"""
let stempelDaten = {{alt: true}}, stempelStandNr = 0; const gezeigt = [], offen = [];
const stempelAnzeige = () => gezeigt.push(stempelDaten.nr);
const api = () => new Promise((ok, nein) => offen.push({{ok, nein}}));
{js_auszug(js, "stempelAuffrischen")}
(async () => {{
  const a = stempelAuffrischen(), b = stempelAuffrischen();
  const antworten = {json.dumps(antworten)};
  const wieder = [];
  offen[1][antworten[1] ? "ok" : "nein"](antworten[1] || new Error("weg"));
  await new Promise(r => setTimeout(r, 0));
  offen[0].ok(antworten[0]);
  await new Promise(r => setTimeout(r, 0));
  for (const o of offen.slice(2)) o.ok({{nr: "neu"}});
  await Promise.all([a, b]); await new Promise(r => setTimeout(r, 0));
  console.log(JSON.stringify(gezeigt));
}})();"""
        r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout)

    def test_neuerer_abruf_scheitert_der_aeltere_zaehlt(self):
        """Der neuere Abruf scheitert, der ältere liefert: der alte Stand bleibt nicht stehen, es wird sofort neu gefragt."""
        self.assertEqual(self.lauf([{"nr": "a"}, None]), ["neu"])

    def test_neuerer_abruf_gewinnt_weiter(self):
        """Beide gelingen: die späte, ältere Antwort überschreibt den neueren Stand nicht."""
        self.assertEqual(self.lauf([{"nr": "a"}, {"nr": "b"}]), ["b"])


class NotizImLiveStand(unittest.TestCase):
    """Die Notiz des Tages geht beim Neuzeichnen der Seite Live-Stand nicht verloren."""
    def test_notiz_wird_nach_dem_letzten_warten_gelesen(self):
        """Der Text, der während der Antwortzeit getippt wird, geht mit: heuteNotizOffen läuft nach jedem await neu."""
        k = block(lesen("seiten/start.js"), "async function seiteStart(")
        self.assertGreaterEqual(k.count("notizMerken()"), 3)
        self.assertLess(k.rindex("notizMerken()"), k.index("window.nachher = () =>"))


if __name__ == "__main__":
    unittest.main()
