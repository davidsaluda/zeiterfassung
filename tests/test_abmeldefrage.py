# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Rückfrage vor dem Abmelden (Anmeldedienst) und vor „App beenden“ (Desktop), mit „Nicht mehr fragen“ je Gerät (Wunsch 22.11.2026).

Die Entscheidung (fragen oder nicht, merken nur nach Bestätigen) läuft in Node mit erfundenem Speicher und erfundener Rückfrage;
was am DOM hängt, prüfen Ausschnitte des Quelltexts."""
import json
import os
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
PRUEFEN = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen")


def entscheiden(gespeichert: dict, antwort: bool, angekreuzt: bool) -> dict:
    """Ruft vorAbmeldenFragen in Node auf: speicher liefert gespeichert, die Rückfrage antwortet mit antwort und ruft bei angekreuzt merken().
    Rückgabe: Ergebnis, ob gefragt wurde, der Speicher danach und die Wahl des Ankreuzfelds."""
    js = lesen("grundlage.js")
    konst = [z for z in js.splitlines() if z.startswith(("const ABMELDE_FRAGE", "const NICHT_MEHR_FRAGEN"))]
    prog = "\n".join([f"const WERTE = {json.dumps(gespeichert)}; let GEFRAGT = null;",
                      "const speicher = {l: (k, v) => k in WERTE ? WERTE[k] : v, s: (k, v) => { WERTE[k] = v; }};",
                      f"async function frage(text, ja, gefahr, haken) {{ GEFRAGT = {{text, ja, haken: haken && haken.text}}; if ({json.dumps(antwort and angekreuzt)}) haken.merken(); return {json.dumps(antwort)}; }}",
                      *konst, block(js, "async function vorAbmeldenFragen("),
                      "(async () => { const r = await vorAbmeldenFragen('Wirklich abmelden?', 'Abmelden'); console.log(JSON.stringify({r, gefragt: GEFRAGT, werte: WERTE})); })();"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class Entscheidung(unittest.TestCase):
    """Ab Werk fragt das Gerät; „Nicht mehr fragen“ wirkt nur nach Bestätigen; danach geht es ohne Rückfrage weiter."""

    def test_ab_werk_wird_gefragt(self):
        e = entscheiden({}, True, False)
        self.assertTrue(e["r"])
        self.assertEqual(e["gefragt"]["haken"], "Nicht mehr fragen")
        self.assertEqual(e["werte"], {})

    def test_abbrechen_stoppt(self):
        self.assertFalse(entscheiden({}, False, False)["r"])

    def test_angekreuzt_und_bestaetigt_merkt_aus(self):
        e = entscheiden({}, True, True)
        self.assertTrue(e["r"])
        self.assertEqual(e["werte"], {"ho_abmeldefrage": "aus"})

    def test_angekreuzt_und_abgebrochen_merkt_nichts(self):
        e = entscheiden({}, False, True)
        self.assertFalse(e["r"])
        self.assertEqual(e["werte"], {})

    def test_gemerkt_aus_fragt_nicht(self):
        e = entscheiden({"ho_abmeldefrage": "aus"}, False, False)
        self.assertTrue(e["r"])
        self.assertIsNone(e["gefragt"])

    def test_anderer_wert_fragt(self):
        self.assertIsNotNone(entscheiden({"ho_abmeldefrage": "an"}, True, False)["gefragt"])


class Quelltext(unittest.TestCase):
    """Abmelden und Beenden laufen über die Rückfrage, die Abmeldung selbst bleibt der POST mit JSON-Kopf; Schalter, Hilfe und Prüf-Zustände."""

    def setUp(self):
        """Liest app.js für die Prüfungen am Quelltext."""
        self.js = lesen("app.js")

    def test_abmelden_fragt_vor_dem_post(self):
        f = block(self.js, "async function personAbmelden(")
        self.assertIn('if (!(await vorAbmeldenFragen(', f)
        self.assertLess(f.index("vorAbmeldenFragen("), f.index('fetch("abmelden", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"})'))

    def test_beenden_fragt_vor_dem_post(self):
        f = block(self.js, "async function appBeenden(")
        self.assertLess(f.index("vorAbmeldenFragen("), f.index('api("POST", "/desktop/beenden"'))

    def test_frage_mit_ankreuzfeld(self):
        f = block(self.js, "function frage(")
        self.assertIn('id="frage-haken"', f)
        self.assertIn("esc(haken.text)", f)
        ja = f[f.index('$("#frage-ja").onclick'):]
        self.assertLess(ja.index('$("#frage-haken").checked'), ja.index("ende(true)"))   # nur im Ja-Zweig gemerkt
        self.assertNotIn("haken", f[f.index('$("#frage-nein").onclick'):].split("\n")[0])
        self.assertIn('$("#frage-nein").focus(', f)

    def test_ankreuzfeld_44_px(self):
        self.assertRegex(lesen("style.css"), r"\.frage-haken\{[^}]*min-height:44px")

    def test_schalter_in_aussehen(self):
        js = lesen("seiten/einstellungen_aussehen.js")
        self.assertIn('data-wechsel="abmeldeFrageSchalten"', js)
        wechsel = next(z for z in lesen("anlauf.js").splitlines() if z.startswith("const WECHSEL"))
        self.assertIn("abmeldeFrageSchalten", wechsel)
        karte = block(js, "function abmeldeFrageKarte(")
        self.assertIn('if (!PERSON && !$("#app-beenden")) return "";', karte)   # nur, wo es Abmelden oder Beenden gibt

    def test_hilfe(self):
        self.assertIn("Nicht mehr fragen", lesen("seiten/hilfe.js"))

    def test_zustaende(self):
        with open(os.path.join(PRUEFEN, "zustaende", "start.mjs"), encoding="utf-8") as f:
            start = f.read()
        self.assertIn('"start/abmelden-frage"', start)
        with open(os.path.join(PRUEFEN, "zustaende", "einstellungen.mjs"), encoding="utf-8") as f:
            self.assertIn('"einstellungen/aussehen-abmeldefrage"', f.read())


if __name__ == "__main__":
    unittest.main()
