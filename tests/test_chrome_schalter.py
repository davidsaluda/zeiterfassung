# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Alle Prüfwerkzeuge starten Chrome headless über das gemeinsame Modul chrome_schalter.mjs (keine Komponenten-Nachladung, keine .tmp-Flut)."""
import re
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent / "werkzeuge"
MODUL = WURZEL / "pruefen" / "chrome_schalter.mjs"
SCHALTER = ["--disable-component-update", "--disable-background-networking", "--disable-extensions",
            "--no-first-run", "--disable-default-apps", "--disable-sync", "--metrics-recording-only"]


class ChromeSchalter(unittest.TestCase):
    """Prüft das gemeinsame Modul chrome_schalter.mjs und seine Nutzer."""

    def test_modul_enthaelt_alle_schalter(self):
        """Das Modul nennt jeden Ruhe-Schalter."""
        text = MODUL.read_text(encoding="utf-8")
        for s in SCHALTER:
            self.assertIn(f'"{s}"', text)

    def test_jeder_chrome_start_nutzt_das_modul(self):
        starts = [d for d in WURZEL.rglob("*.mjs") if re.search(r"spawn\((BROWSER|CHROME)", d.read_text(encoding="utf-8"))]
        quellprojekt = (WURZEL.parent / "pruef_design.py").is_file()           # die Quelltext-Kopie hat nur pruef_design.mjs und pruef_webapp.mjs
        self.assertGreaterEqual(len(starts), 6 if quellprojekt else 2)   # 6 seit Werkzeug-Fund 9 (tempo/web_messen.mjs gelöscht, 09.12.2026)
        for d in starts:
            text = d.read_text(encoding="utf-8")
            self.assertRegex(text, r"import \{chromeSchalter\} from \"[./]+(pruefen/)?chrome_schalter\.mjs\"", d.name)
            self.assertRegex(text, r"spawn\((BROWSER|CHROME), chromeSchalter\(", d.name)
            self.assertNotIn("--headless=new", text, d.name)
            self.assertNotIn('"--no-first-run"', text, d.name)


if __name__ == "__main__":
    unittest.main()
