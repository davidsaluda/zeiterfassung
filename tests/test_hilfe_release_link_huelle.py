# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fund F5 (12.12.2026): Der Link „Neueste Version“ in Hilfe › Über diese App muss in der Android-Hülle auf eine Adresse zeigen,
die MainActivity.shouldOverrideUrlLoading an den Browser gibt; sonst verwirft die Hülle den Klick still.

appsLink läuft in Node mit und ohne erfundene Hülle; die erlaubte Adresse liest der Test aus MainActivity.java."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
MAIN_ACTIVITY = os.path.join(HIER, "..", "mobil", "android", "app", "src", "main", "java", "de", "zeiterfassung", "app", "MainActivity.java")
HREF = re.compile(r'<a href="([^"]+)"[^>]*>Neueste Version')


def apk_der_huelle() -> str:
    """Die APK-Adresse, die die Android-Hülle im Browser öffnen darf (Konstante APK in MainActivity.java)."""
    with open(MAIN_ACTIVITY, encoding="utf-8") as f:
        return re.search(r'static final String APK = "([^"]+)";', f.read()).group(1)


def link_ziel(mit_huelle: bool) -> str:
    """Ruft appsLink in Node auf (mit oder ohne globalThis.ZeiterfassungHuelle) und gibt das href des Links „Neueste Version“ zurück."""
    grundlage = lesen("grundlage.js")
    konst = [z for z in grundlage.splitlines() if z.startswith(("const ZUTUN_RELEASE ", "const ZUTUN_RELEASE_DATEIEN "))]
    prog = "\n".join([f"{'globalThis.ZeiterfassungHuelle = {};' if mit_huelle else ''}",
                      "function wikiLink(t) { return t; }", *konst,
                      block(lesen(os.path.join("seiten", "hilfe.js")), "function appsLink("),
                      "console.log(JSON.stringify(appsLink()));"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return HREF.search(json.loads(lauf.stdout)).group(1)


@MIT_NODE
class ReleaseLinkInDerHuelle(unittest.TestCase):
    """Ohne Hülle die Release-Seite, in der Android-Hülle die APK, die die Hülle im Browser öffnet."""

    def test_ohne_huelle_release_seite(self):
        self.assertEqual(link_ziel(False), "https://github.com/davidsaluda/zeiterfassung-app/releases/latest")

    def test_in_der_huelle_erlaubte_apk(self):
        self.assertEqual(link_ziel(True), apk_der_huelle())


if __name__ == "__main__":
    unittest.main()
