# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abnahme 16.12.2026: Ein mit „jetzt“ vorbelegtes Zeitfeld der Stempeluhr (Beginn beim Kommen, Ende beim Gehen) bucht die Minute des Tipps,
nicht die Minute, in der das Blatt geöffnet wurde (Zählregel: die Minute, in der ein- oder ausgebucht wird, gilt). Von Hand geänderte Zeit bleibt."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
GEOEFFNET, GETIPPT = "19:11", "19:12"                       # Blatt um 19:11:5x geöffnet, „Gehen“ um 19:12 getippt


def node(prog: str):
    """Wert der letzten Ausgabe von prog (JSON) in Node."""
    return json.loads(subprocess.run(["node"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@MIT_NODE
class JetztOderFeld(unittest.TestCase):
    """jetztOderFeld(feld): unverändert vorbelegt gilt jetzt, sonst der Wert des Feldes."""

    def zeit(self, wert: str, vorbelegt=None) -> str:
        """Ergebnis von jetztOderFeld für ein Feld mit wert und data-jetzt=vorbelegt (None: ohne Merkmal), jetzt = GETIPPT."""
        dataset = {} if vorbelegt is None else {"jetzt": vorbelegt}
        rumpf = block(lesen("stempeluhr.js"), "function jetztOderFeld(")
        return node(f"const jetztZeit = () => {json.dumps(GETIPPT)}; const zeitNorm = s => String(s || '').trim();\n{rumpf}\n"
                    f"console.log(JSON.stringify(jetztOderFeld({{value: {json.dumps(wert)}, dataset: {json.dumps(dataset)}}})));")

    def test_unberuehrt_gilt_jetzt(self):
        self.assertEqual(self.zeit(GEOEFFNET, GEOEFFNET), GETIPPT)

    def test_von_hand_geaendert_bleibt(self):
        self.assertEqual(self.zeit("17:30", GEOEFFNET), "17:30")

    def test_ohne_vorbelegung_bleibt_feld(self):
        """„Gehen“ vergessen: Das Ende ist leer und nicht mit jetzt vorbelegt; leer bleibt leer (der Dienst meldet das fehlende Ende)."""
        self.assertEqual(self.zeit("", None), "")
        self.assertEqual(self.zeit("", ""), "")

    def test_mitternacht(self):
        """Blatt um 23:59 geöffnet, nach Mitternacht getippt: gebucht wird jetzt; den Tag bestimmt der Dienst wie bei jedem Gehen."""
        rumpf = block(lesen("stempeluhr.js"), "function jetztOderFeld(")
        wert = node(f"const jetztZeit = () => '00:00'; const zeitNorm = s => s;\n{rumpf}\n"
                    "console.log(JSON.stringify(jetztOderFeld({value: '23:59', dataset: {jetzt: '23:59'}})));")
        self.assertEqual(wert, "00:00")


class StempelBlattNutztJetzt(unittest.TestCase):
    """Kommen und Gehen im Blatt der Stempeluhr lesen ihre vorbelegten Felder über jetztOderFeld."""

    def setUp(self):
        """Quelltext von stempelBlatt."""
        self.rumpf = block(lesen("stempeluhr.js"), "async function stempelBlatt(")

    def test_felder_merken_vorbelegung(self):
        for feld in ("s-beginn", "s-ende"):
            with self.subTest(feld=feld):
                self.assertRegex(self.rumpf, rf'<input id="{feld}"[^>]*data-jetzt=')

    def test_wert_und_merkmal_aus_einer_uhrzeit(self):
        """value und data-jetzt kommen aus demselben maskierten Wert: zwei Aufrufe von jetztZeit() könnten über eine Minutengrenze
        auseinanderfallen, dann gälte das unberührte Feld als von Hand geändert."""
        for feld in ("s-beginn", "s-ende"):
            with self.subTest(feld=feld):
                tag = re.search(rf'<input id="{feld}"[^>]*>', self.rumpf).group(0)
                wert, merkmal = re.search(r'value="\$\{([^}]*)\}"', tag).group(1), re.search(r'data-jetzt="\$\{([^}]*)\}"', tag).group(1)
                self.assertEqual(wert, merkmal)
                self.assertTrue(wert.startswith("esc("), wert)
                self.assertNotIn("jetztZeit()", wert)

    def test_buchen_mit_jetzt(self):
        self.assertIn('beginn: jetztOderFeld($("#s-beginn"))', self.rumpf)
        self.assertIn('ende: jetztOderFeld($("#s-ende"))', self.rumpf)
        self.assertIsNone(re.search(r'zeitNorm\(\$\("#s-(beginn|ende)"\)\.value\)', self.rumpf))


if __name__ == "__main__":
    unittest.main()
