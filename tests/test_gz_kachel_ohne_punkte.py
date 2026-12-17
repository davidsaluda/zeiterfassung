# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Vorab-Abnahme 16.12.2026, Befund 1: Frisches Gerät, nur heute gebucht, „Gehen“, dann „Rückgängig“ in der Meldung: Der Verlauf hat danach keinen
Punkt mehr, die Kachel „Gleitzeit“ zeigt aber noch das Bild von vorher. Der nächste Takt der laufenden Uhr (gzKachelLaufend) zeichnete das Bild aus
dem leeren Verlauf neu und brach ab („Cannot read properties of undefined (reading 'datum')“), die App zeigte die Fehlerseite.

Der Test führt gzKachelLaufend aus bausteine/gleitzeit_verlauf.js in Node mit Attrappen für Kachel, Bild und Satz aus: erst mit dem Punkt von heute
(nach „Gehen“), dann mit leerem Verlauf (nach „Rückgängig“). Erfundene Tage, keine echten Daten."""
import json
import os
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_uebersicht_anordnen import MIT_NODE  # noqa: E402

HEUTE = "2026-12-16"
MIT_PUNKT = {"art": "tag", "von": "2026-12-07", "bis": HEUTE, "punkte": [{"datum": HEUTE, "saldo_min": -300}]}
OHNE_PUNKT = {"art": "tag", "von": "2026-12-07", "bis": HEUTE, "punkte": []}

# Attrappen: Konto der Kachel (#gz-konto), Bild (zählt das Neuzeichnen über outerHTML), Satz für den Screenreader, Hilfen der anderen Skripte.
ATTRAPPEN = f"""
let K = 0, gezeichnet = 0;
const konto = {{dataset: {{min: "-300", gezeigt: "-300"}}, textContent: "", className: ""}};
const svg = {{dataset: {{schrift: "12"}}, viewBox: {{baseVal: {{width: 150}}}}, querySelectorAll: () => [], set outerHTML(h) {{ gezeichnet++; }}}};
const kachel = {{querySelector: () => svg}}, satz = {{textContent: ""}};
const $ = s => ({{"#gz-konto": konto, "#gz-kachel": kachel, "#gz-kachel-satz": satz}})[s];
const laufendesKonto = () => K, zeitHeuteIso = () => "{HEUTE}", saldoKlasse = m => m < 0 ? "minus" : "plus";
const esc = s => String(s), zeitText = m => (m < 0 ? "−" : "") + Math.abs(m), md = () => "", leerHtml = t => t;
const isoZuDatum = s => new Date(s + "T12:00:00"), datumZuIso = d => `${{d.getFullYear()}}-${{String(d.getMonth() + 1).padStart(2, "0")}}-${{String(d.getDate()).padStart(2, "0")}}`;
const kwJahr = d => [d.getFullYear(), 50];
"""


def _takt(*verlaeufe: dict) -> dict:
    """Takt der laufenden Uhr je Verlauf (gzZuletzt), jedes Mal eine Minute mehr; Rückgabe: Fehlertext (oder ""), Zahl der Neuzeichnungen, Satz, Konto."""
    schritte = "".join(f"gzZuletzt = {json.dumps(v)}; K++; gzKachelLaufend();\n" for v in verlaeufe)
    prog = (ATTRAPPEN + lesen("bausteine/gleitzeit_verlauf.js") + block(lesen("stempeluhr.js"), "function saldoLaufend(")
            + f"\nlet fehler = '';\ntry {{\n{schritte}}} catch (e) {{ fehler = String(e.message); }}\n"
            + "console.log(JSON.stringify({fehler, gezeichnet, satz: satz.textContent, konto: konto.textContent}));")
    lauf = subprocess.run(["node", "-"], input="(() => {\n" + prog + "\n})();", capture_output=True, text=True, encoding="utf-8", timeout=60)
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class KachelOhnePunkte(unittest.TestCase):
    """Die Kachel „Gleitzeit“ läuft mit der Uhr weiter, auch wenn der Verlauf (noch) keinen Punkt hat."""

    def test_gehen_dann_rueckgaengig_ohne_fehler(self):
        """Nach „Gehen“ ein Punkt (Bild neu), nach „Rückgängig“ keiner: kein Fehler, das Bild bleibt, der Wert läuft weiter."""
        r = _takt(MIT_PUNKT, OHNE_PUNKT)
        self.assertEqual(r["fehler"], "")
        self.assertEqual(r["gezeichnet"], 1)
        self.assertEqual(r["konto"], "−298")

    def test_takt_ohne_punkte_ohne_fehler(self):
        """Laufende Uhr, Verlauf ohne Punkt: kein Fehler, kein Neuzeichnen, der Wert läuft weiter."""
        r = _takt(OHNE_PUNKT)
        self.assertEqual((r["fehler"], r["gezeichnet"], r["konto"]), ("", 0, "−299"))

    def test_mit_punkten_unveraendert(self):
        """Mit Punkt zeichnet jeder Takt das Bild neu und schreibt den Satz mit dem laufenden Stand."""
        r = _takt(MIT_PUNKT, MIT_PUNKT)
        self.assertEqual((r["fehler"], r["gezeichnet"]), ("", 2))
        self.assertIn("Stand −298", r["satz"])


if __name__ == "__main__":
    unittest.main()
