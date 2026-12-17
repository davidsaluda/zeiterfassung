# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Alle Prüfwerkzeuge starten Chrome headless über das gemeinsame Modul chrome_schalter.mjs (keine Komponenten-Nachladung, keine .tmp-Flut)."""
import json
import re
import shutil
import subprocess
import tempfile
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


def einstellungen(profil: Path) -> dict:
    """Default/Preferences eines Chromium-Profils als dict."""
    return json.loads((profil / "Default" / "Preferences").read_text(encoding="utf-8"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class DownloadsImEigenenOrdner(unittest.TestCase):
    """Befund Abnahme 16.12.2026: Downloads aus Prüfläufen landeten im Downloads-Ordner des Benutzers (Browser.setDownloadBehavior
    greift nicht für jedes Ziel). Das Wegwerf-Profil bekommt deshalb einen eigenen Download-Ordner als Profil-Einstellung."""

    def test_chrome_schalter_legt_downloads_ins_profil(self):
        """chromeSchalter(profil) setzt download.default_directory auf profil/downloads und fragt nicht nach."""
        with tempfile.TemporaryDirectory() as tmp:
            skript = f"import {{chromeSchalter}} from {json.dumps(MODUL.as_uri())}; chromeSchalter({json.dumps(tmp)});"
            lauf = subprocess.run(["node", "--input-type=module", "-e", skript], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(lauf.returncode, 0, lauf.stderr)
            download = einstellungen(Path(tmp))["download"]
            self.assertEqual(Path(download["default_directory"]), Path(tmp) / "downloads")
            self.assertFalse(download["prompt_for_download"])

    def test_befehl_fuer_fremdes_profil_behaelt_vorhandene_einstellungen(self):
        """node chrome_schalter.mjs --downloads <profil> <ziel> (etwa WebView2 des App-Fensters: <daten>/fenster-app/EBWebView)
        setzt den Ordner und lässt andere Einstellungen stehen."""
        with tempfile.TemporaryDirectory() as tmp:
            profil, ziel = Path(tmp) / "EBWebView", Path(tmp) / "ablage"
            (profil / "Default").mkdir(parents=True)
            (profil / "Default" / "Preferences").write_text('{"andere": 1, "download": {"x": 2}}', encoding="utf-8")
            lauf = subprocess.run(["node", str(MODUL), "--downloads", str(profil), str(ziel)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(lauf.returncode, 0, lauf.stderr)
            werte = einstellungen(profil)
            self.assertEqual(werte["andere"], 1)
            self.assertEqual(werte["download"]["x"], 2)
            self.assertEqual(Path(werte["download"]["default_directory"]), ziel)
            self.assertTrue(ziel.is_dir())


if __name__ == "__main__":
    unittest.main()
