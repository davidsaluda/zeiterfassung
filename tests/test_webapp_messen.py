# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Prüfwerkzeug der Startzeit-Messung (werkzeuge/pruefen/tempo/webapp_messen.mjs): Zeitlimit und Wiederholung je Lauf, ohne Browser.
Anlass (doku/messwerte.md, Z11): Einzelne Läufe lieferten binnen 200 s keine Ausgabe; das Werkzeug wartete ohne Frist auf Antworten des Browsers."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

MESSEN = Path(__file__).resolve().parent.parent / "werkzeuge" / "pruefen" / "tempo" / "webapp_messen.mjs"
MIT_WERKZEUG = unittest.skipUnless(MESSEN.is_file(), "Werkzeug nicht in dieser Kopie (Weitergabe)")


def node_auswertung(programm: str):
    """Führt programm (Modul-Code, darf await nutzen) mit den Exporten mitFrist und mitWiederholung aus; es gibt sein Ergebnis per ausgeben(x) aus."""
    kopf = f"import {{mitFrist, mitWiederholung}} from {json.dumps(MESSEN.as_uri())}; const ausgeben = x => console.log(JSON.stringify(x));\n"
    lauf = subprocess.run(["node", "--input-type=module", "-e", kopf + programm], capture_output=True, text=True, timeout=60, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
@MIT_WERKZEUG
class Frist(unittest.TestCase):
    """mitFrist: Antwort innerhalb der Frist kommt durch, sonst ein Fehler mit dem genannten Text."""

    def test_rechtzeitig(self):
        """Ein Versprechen, das vor der Frist erfüllt wird, liefert seinen Wert."""
        self.assertEqual(node_auswertung("ausgeben(await mitFrist(Promise.resolve(7), 50, 'x'));"), 7)

    def test_zu_spaet(self):
        """Ein Versprechen, das nie erfüllt wird, scheitert nach der Frist mit dem Text."""
        aus = node_auswertung("try { await mitFrist(new Promise(() => {}), 20, 'Browser antwortet nicht'); ausgeben('kein Fehler'); } catch (e) { ausgeben(e.message); }")
        self.assertIn("Browser antwortet nicht", aus)
        self.assertIn("20 ms", aus)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
@MIT_WERKZEUG
class Wiederholung(unittest.TestCase):
    """mitWiederholung: gescheiterte Versuche werden gemeldet und wiederholt, nach dem letzten gilt der Fehler."""

    def test_zweiter_versuch(self):
        """Erster Versuch scheitert, zweiter gelingt: Wert und eine Meldung mit Versuch und Text."""
        aus = node_auswertung("const m = []; const w = await mitWiederholung(async v => { if (v === 1) throw new Error('hängt'); return v; }, 3, "
                              "(v, e) => m.push(`${v}: ${e.message}`)); ausgeben({w, m});")
        self.assertEqual(aus, {"w": {"wert": 2, "fehlversuche": 1}, "m": ["1: hängt"]})

    def test_alle_scheitern(self):
        """Scheitern alle Versuche, wirft mitWiederholung den letzten Fehler; jeder Versuch ist gemeldet."""
        aus = node_auswertung("const m = []; try { await mitWiederholung(async v => { throw new Error('nein ' + v); }, 2, v => m.push(v)); }"
                              " catch (e) { ausgeben({fehler: e.message, m}); }")
        self.assertEqual(aus, {"fehler": "nein 2", "m": [1, 2]})


@MIT_WERKZEUG
class Quelle(unittest.TestCase):
    """Das Werkzeug nutzt Frist und Wiederholung überall, wo es auf den Browser wartet."""

    def setUp(self):
        """Liest den Quelltext von webapp_messen.mjs."""
        self.quelle = MESSEN.read_text(encoding="utf-8")

    def test_jeder_befehl_mit_frist(self):
        """Jeder Befehl an den Browser (cdp), das Öffnen der Verbindung und die Abfrage der Adresse haben eine Frist."""
        self.assertRegex(self.quelle, r"const cdp = \(method, params = \{\}, sessionId\) => mitFrist\(")
        self.assertIn("ws.onopen = ok", self.quelle)
        self.assertRegex(self.quelle, r"mitFrist\(new Promise\(\(ok, nein\) => \{ ws\.onopen = ok;")
        self.assertIn("AbortSignal.timeout(", self.quelle)

    def test_grenze_unter_beobachtungsfenster(self):
        """Kalt und warm zusammen enden vor 200 s (so lange warteten die Messungen auf eine Ausgabe), sonst kam die eigene Meldung nie an."""
        grenze = int(re.search(r"GRENZE_MS = (\d+)", self.quelle).group(1))
        self.assertLess(2 * grenze, 200000)

    def test_ohne_seite_navigation_und_ruecklauf_gemeldet(self):
        """Fehlende Seiten-Sitzung, gescheiterte Navigation und „nicht fertig“ (mit letztem Zustand) werfen eine klare Meldung."""
        for text in ("keine Seiten-Sitzung", "Navigation gescheitert", "Live-Stand erscheint nicht"):
            self.assertIn(text, self.quelle)
        self.assertIn("mitWiederholung(", self.quelle)
        self.assertIn("process.exitCode = 1", self.quelle)

    def test_import_startet_keine_messung(self):
        """Wie bedien_messen.mjs: Der Messlauf startet nur beim Aufruf als Skript, nicht beim Import (für die Tests oben)."""
        self.assertIn("if (import.meta.url === pathToFileURL(process.argv[1] || \"\").href) await main();", self.quelle)


if __name__ == "__main__":
    unittest.main()
