# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Nachlauf: N1 Gleitzeit-Verlauf eines künftigen Zeitraums zeigt keinen Zeitraum mit Beginn nach dem Ende,
N2 die Seite Woche zeichnet nach Kommen, Verwerfen und Beginn ändern sofort neu (wie die Übersicht)."""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from webtext import block, lesen  # noqa: E402
from test_ui_zeit import STUBS, node  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
HEUTE = "2026-11-18"


@MIT_NODE
class VerlaufKuenftigerZeitraum(unittest.TestCase):
    """N1: Karte „Gleitzeit-Verlauf“ der Seiten Tag, Woche, Monat für einen gezeigten Tag nach heute (heute fest 18.11.2026, ohne Anfrage an den Server)."""

    def karte(self, art, d):
        """HTML der Karte aus gleitzeitVerlauf(art, d) mit heute = HEUTE; jede Anfrage an den Server gilt als Fehler (dann keine Karte)."""
        vorher = STUBS + ZEIT_HELFER + f"const zeitHeuteIso = () => {json.dumps(HEUTE)}; const api = async () => {{ throw new Error('keine Anfrage'); }};"
        return node("bausteine/gleitzeit_verlauf.js", f"gleitzeitVerlauf({json.dumps(art)}, {json.dumps(d)})", vorher=vorher)

    def test_ganz_kuenftig_ohne_widersinnigen_zeitraum(self):
        """Monat März 2027 (Beginn 01.01.2027, Jahreswechsel), Monat Februar 2027 (Beginn 01.12.2026), Woche und Tag nach heute: Leerzustand, kein „… bis 18.11.2026“."""
        for art, d in (("monat", "2027-03-15"), ("monat", "2027-02-01"), ("woche", "2026-12-07"), ("tag", "2026-11-30")):
            with self.subTest(art=art, d=d):
                html = self.karte(art, d)
                self.assertIn("Gleitzeit-Verlauf", html)
                self.assertNotIn("bis 18.11.2026", html)
                self.assertIn("liegt noch in der Zukunft", html)
                self.assertNotIn("<svg", html)

    def test_teilweise_kuenftig_bis_heute(self):
        """Monat Januar 2027 beginnt am 01.11.2026 vor heute, laufender Monat: Zeitraum bis heute wie bisher; die Karte dazu nennt „01.11.2026 bis 18.11.2026“."""
        from test_gegen_verlauf_2511 import KartenZeitraum
        self.assertEqual(KartenZeitraum.zeitraeume(None, [("monat", "2027-01-10", HEUTE), ("monat", HEUTE, HEUTE), ("tag", "2026-11-25", HEUTE)]),
                         [["2026-11-01", HEUTE], ["2026-09-01", HEUTE], ["2026-11-16", HEUTE]])
        v = {"art": "monat", "von": "2026-11-01", "bis": HEUTE, "punkte": []}        # Karte zum Zeitraum: Beginn vor dem Ende, bis heute
        html = node("bausteine/gleitzeit_verlauf.js", f"gleitzeitVerlaufHtml({json.dumps(v)})", vorher=STUBS + ZEIT_HELFER)
        self.assertIn("01.11.2026 bis 18.11.2026", html)

    def test_vor_erfassungsbeginn_zeigt_zeitraum(self):
        """Monat vor dem ersten Eintrag (Server liefert keine Punkte, Zeitraum gültig): Zeile mit dem Zeitraum und „Noch keine Werte in diesem Zeitraum.“"""
        v = {"art": "monat", "von": "2025-01-01", "bis": "2025-03-31", "punkte": []}
        html = node("bausteine/gleitzeit_verlauf.js", f"gleitzeitVerlaufHtml({json.dumps(v)})", vorher=STUBS + ZEIT_HELFER)
        self.assertIn("Letzte 3 Monate: 01.01.2025 bis 31.03.2025", html)
        self.assertIn("Noch keine Werte in diesem Zeitraum.", html)

    def test_kuenftiges_jahr(self):
        """Jahr 2027 ohne Punkte (Seite Jahr): „Noch keine Werte in 2027.“, ohne Zeitraumzeile."""
        v = {"jahr": 2027, "von": "2027-01-01", "bis": "2027-12-31", "punkte": []}
        html = node("bausteine/gleitzeit_verlauf.js", f"gleitzeitVerlaufHtml({json.dumps(v)})", vorher=STUBS + ZEIT_HELFER)
        self.assertIn("Noch keine Werte in 2027.", html)
        self.assertNotIn(" bis ", html)


@MIT_NODE
class WocheNachStempeln(unittest.TestCase):
    """N2: stempelUebernehmen zeichnet die Seite neu, wenn sie die laufende Uhr zeigt (Übersicht, Woche), sonst nur bei geänderten Tagesdaten."""

    def neu_gezeichnet(self, seite, tag_geaendert):
        """True, wenn stempelUebernehmen auf der Seite seite zeigen() aufruft (Rest der Stempeluhr als Stubs)."""
        uhr = lesen("stempeluhr.js")
        konstanten = "\n".join(z for z in uhr.splitlines() if z.startswith("const STEMPEL_NEU_ZEICHNEN"))
        prog = "\n".join([f"let stempelDaten = null, stempelStandNr = 0, gezeigt = false; const blattZu = () => {{}}, blattZuOhneFrage = () => {{}}, stempelAnzeige = () => {{}}, quoteAmpelLaufend = () => {{}}, seitenName = () => {json.dumps(seite)};",
                          "const zeigen = async () => { gezeigt = true; }, tagSpalteAuffrischen = () => {};", konstanten, block(uhr, "function stempelUebernehmen("),
                          f"stempelUebernehmen({{laeuft: true}}, {json.dumps(tag_geaendert)}); console.log(JSON.stringify(gezeigt));"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    def test_woche_und_uebersicht_sofort(self):
        for seite in ("woche", "start"):
            with self.subTest(seite=seite):
                self.assertTrue(self.neu_gezeichnet(seite, False))

    def test_andere_seiten_nur_bei_tagesdaten(self):
        """Tag folgt der Uhr selbst (tagLaufend), Einstellungen behalten Eingaben; Gehen und Pause (Tagesdaten geändert) zeichnen überall neu."""
        self.assertFalse(self.neu_gezeichnet("tag", False))
        self.assertFalse(self.neu_gezeichnet("einstellungen", False))
        self.assertTrue(self.neu_gezeichnet("tag", True))
        self.assertTrue(self.neu_gezeichnet("woche", True))


if __name__ == "__main__":
    unittest.main()
