# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, bauupdate: Bauwerkzeuge der Android-Fassung auf dem neuesten stabilen Stand (nur Quelltext geprüft, kein Bau)."""
import os
import re
import unittest

WURZEL = os.path.join(os.path.dirname(__file__), "..")
ANDROID = os.path.join(WURZEL, "mobil", "android")
GRADLE_ZIP = "gradle-9.9.3-bin.zip"
GRADLE_SHA256 = "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b"   # aus gradle-9.9.3-bin.zip.sha256 von services.gradle.org
AGP = '"com.android.application" version "9.5.3"'
ZXING = "com.google.zxing:core:3.5.4"
STUFE_BAU = 37
STUFE_ZIEL = 37   # seit 30.11.2026 (Entscheidung des Entwicklers) mit ACCESS_LOCAL_NETWORK, tests/test_lokales_netz_android.py


def _lesen(*teile):
    """Liest eine Datei des Quellprojekts als Text; fehlt sie (Weitergabe), wird der Test übersprungen."""
    pfad = os.path.join(*teile)
    if not os.path.exists(pfad):
        raise unittest.SkipTest("nur im Quellprojekt")
    with open(pfad, encoding="utf-8") as datei:
        return datei.read()


class BauwerkzeugeAktuell(unittest.TestCase):
    """Wrapper, Plugin, Bibliothek und Zielstufe stehen auf dem Stand vom 29.11.2026."""

    def test_gradle_wrapper_mit_pruefsumme(self):
        eigenschaften = _lesen(ANDROID, "gradle", "wrapper", "gradle-wrapper.properties")
        self.assertIn(GRADLE_ZIP, eigenschaften)
        self.assertIn(f"distributionSha256Sum={GRADLE_SHA256}", eigenschaften)

    def test_android_plugin(self):
        self.assertIn(AGP, _lesen(ANDROID, "build.gradle"))

    def test_zxing_und_lizenzliste(self):
        self.assertIn(f'implementation "{ZXING}"', _lesen(ANDROID, "app", "build.gradle"))
        liste = _lesen(WURZEL, "DRITTLIZENZEN.md")
        self.assertIn("`com.google.zxing:core` | 3.5.4 |", liste)
        self.assertEqual(liste, _lesen(WURZEL, "app", "web", "lizenzen", "DRITTLIZENZEN.md"))   # beide Fassungen gleich

    def test_baustufe_und_zielstufe_37(self):
        gradle = _lesen(ANDROID, "app", "build.gradle")
        self.assertIn(f"compileSdk {STUFE_BAU}", gradle)
        self.assertIn(f"targetSdk {STUFE_ZIEL}", gradle)

    def test_zielstufe_37_nur_mit_recht_fuers_lokale_netz(self):
        """Wächter: Ab Zielstufe 37 blockiert Android den Weg ins eigene Netz, bis ACCESS_LOCAL_NETWORK erteilt ist."""
        ziel = int(re.search(r"targetSdk (\d+)", _lesen(ANDROID, "app", "build.gradle")).group(1))
        if ziel >= 37:
            self.assertIn("android.permission.ACCESS_LOCAL_NETWORK", _lesen(ANDROID, "app", "src", "main", "AndroidManifest.xml"))


if __name__ == "__main__":
    unittest.main()
