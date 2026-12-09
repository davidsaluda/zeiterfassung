# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Verschlanken der Bau- und Prüfwerkzeuge (Funde V1, V3, V7 vom 08.12.2026): je Hilfe eine Stelle, wiki_bilder ohne release.py.
Nur im Quellprojekt; in der Weitergabe-Kopie fehlen die Werkzeuge, dann wird übersprungen."""
import os
import subprocess
import sys
import unittest

STAMM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    import pruef_design
    from werkzeuge.bauen import release, wiki_bilder
except ImportError:                                                  # Weitergabe-Kopie ohne Design-Prüfung und Release
    pruef_design = release = wiki_bilder = None


@unittest.skipIf(release is None, "nur im Quellprojekt")
class EineStelle(unittest.TestCase):
    """Gleiche Hilfen stehen einmal und werden geteilt."""

    def test_json_merkdatei_einmal(self):
        """V1: release liest Merkdateien mit derselben Hilfe wie pruef_design."""
        self.assertIs(pruef_design.json_lesen, release.json_lesen)

    def test_bild_teil_einmal(self):
        """V3: der Bildname eines Zustands entsteht an einer Stelle (wie bildTeil in pruef_design.mjs)."""
        self.assertIs(wiki_bilder.bild_teil, pruef_design.bild_teil)
        self.assertEqual("start-zutun_a_b", wiki_bilder.bild_teil("start/zutun a:b"))

    def test_wiki_ordner_einmal(self):
        """V7: der Wiki-Ordner steht in wiki_bilder; release nimmt ihn von dort (gleicher Wert wie bisher)."""
        self.assertEqual(wiki_bilder.WIKI, release.WIKI[0])
        self.assertEqual(("master", None), release.WIKI[1:])

    def test_altlasten_gestrichen(self):
        """V5: Übergangsreste ohne Lager, das sie braucht (gelesen 09.12.2026: kein Zeiterfassung.exe als eine Datei in dist/ und fertige-apps/,
        keine ANLEITUNG-GITHUB.md im App-Repo), und leere Ausnahmelisten des Windows-Pakets."""
        from werkzeuge.bauen import desktop_bauen, fertige_apps, weitergabe_bauen
        for modul, name in ((weitergabe_bauen, "ALT_IM_APP_REPO"), (desktop_bauen, "NUR_MOBIL"), (desktop_bauen, "NOCH_OHNE_ROUTE")):
            self.assertFalse(hasattr(modul, name), f"{modul.__name__}.{name}")
        for modul in (desktop_bauen, fertige_apps):
            with open(modul.__file__, encoding="utf-8") as f:
                self.assertNotIn("bis 22.11.2026)", f.read(), modul.__name__)

    def test_wiki_bilder_laedt_release_nicht(self):
        """V7: pruef_design.mjs ruft wiki_bilder.py --ausschnitte in jedem Design-Lauf; das soll das Release-Modul nicht laden."""
        r = subprocess.run([sys.executable, "-c", "import sys; from werkzeuge.bauen import wiki_bilder; print('werkzeuge.bauen.release' in sys.modules)"],
                           cwd=STAMM, capture_output=True, text=True, timeout=60)
        self.assertEqual(("False", ""), (r.stdout.strip(), r.stderr.strip()))


if __name__ == "__main__":
    unittest.main()
