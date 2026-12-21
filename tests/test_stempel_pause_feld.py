# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Web-Debug 20.12.2026: „Pause von Hand“ im Blatt der Stempeluhr („Gehen“). `minuten()` gibt für Unlesbares 0 zurück; das Blatt buchte dann eine
Pause von ausdrücklich 0 (keine Pflichtpause) statt den Fehler zu zeigen. `pauseMinuten(text)` liefert null für leer (nach Regel), Minuten für
lesbare Werte und NaN für Unlesbares; der Knopf sendet dann nichts und meldet es im Blatt."""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def pause_minuten(werte):
    """Ergebnis von pauseMinuten (stempeluhr.js) für jeden Text in werte, NaN als "NaN"."""
    helfer = [z for z in lesen("darstellung.js").splitlines() if z.startswith(("const pad =", "const hhmm =", "const minuten ="))]
    prog = "\n".join(["let KONFIG = {};", *helfer, lesen("bausteine/dauer.js"), block(lesen("stempeluhr.js"), "function pauseMinuten("),
                      f"console.log(JSON.stringify({json.dumps(werte)}.map(t => { 'Number.isNaN(pauseMinuten(t)) ? \"NaN\" : pauseMinuten(t)' })));"])
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@MIT_NODE
class PauseMinuten(unittest.TestCase):
    """Lesbare Werte werden Minuten, leer heißt nach Regel, Unlesbares wird nie zu 0."""

    def test_lesbar(self):
        self.assertEqual(pause_minuten(["0:30", "30", "1,5", "00:00", "0"]), [30, 30, 90, 0, 0])

    def test_leer_heisst_regel(self):
        self.assertEqual(pause_minuten(["", "   "]), [None, None])

    def test_unlesbar_ist_nan(self):
        self.assertEqual(pause_minuten(["abc", "8,30", "12:99", "-5"]), ["NaN"] * 4)


class StopKnopfPrueftPause(unittest.TestCase):
    """Der Knopf „Gehen“ im Blatt sendet die Pause nie über minuten() des Rohtexts."""

    def test_kein_minuten_um_dauernorm(self):
        rumpf = block(lesen("stempeluhr.js"), "async function stempelBlatt(")
        self.assertNotIn("minuten(dauerNorm(", rumpf)
        self.assertIn("pauseMinuten($(\"#s-pause\").value)", rumpf)


if __name__ == "__main__":
    unittest.main()
