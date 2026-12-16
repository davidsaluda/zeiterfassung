# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Probe-Bau 15.12.2026: Beim Kaltstart stand kurz die Web-Kopfzeile da, bevor darstellung() (Ende des body) data-design setzte.

browserpruefung.js (im head, vor dem ersten Zeichnen) setzt data-design am body, sobald der Parser ihn anlegt, nach derselben Abfrage
DESIGN_WEIT, die darstellung() über weitMq nutzt."""
import json
import os
import re
import shutil
import subprocess
import unittest

STAMM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(STAMM, "app", "web")


def lesen(name):
    """Liest eine Datei aus app/web als Text."""
    with open(os.path.join(WEB, name), encoding="utf-8") as datei:
        return datei.read()


# Führt browserpruefung.js mit einem Dokument ohne body aus, legt dann den body an und meldet data-design und die Abfrage.
PROGRAMM = r"""
const vm = require("vm"), fs = require("fs");
const lauf = ([weit, bodyGleich]) => {
  const body = {attr: {}, setAttribute(n, w) { this.attr[n] = w; }};
  const wurzel = {style: {setProperty() {}}, setAttribute() {}, removeAttribute() {}};
  let beobachter = null, abfrage = null;
  const document = {documentElement: wurzel, body: bodyGleich ? body : null, addEventListener() {}};
  const window = {matchMedia: q => { if (q !== "(prefers-color-scheme: dark)") abfrage = q; return {matches: weit}; }, addEventListener() {}};
  class MutationObserver { constructor(f) { this.f = f; beobachter = this; } observe(z, o) { this.ziel = z; this.opt = o; } disconnect() { this.aus = true; } }
  const ctx = vm.createContext({window, document, MutationObserver, location: {pathname: "/"}, localStorage: {getItem: () => null},
    CSS: {supports: () => true}, Object, Array, RegExp, Number, String, isFinite, setTimeout() {}});
  vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
  const vorher = body.attr["data-design"] ?? null;
  if (!bodyGleich) { document.body = body; beobachter.f([]); }
  return [vorher, body.attr["data-design"] ?? null, abfrage, window.DESIGN_WEIT ?? null, bodyGleich ? null : !!beobachter.aus];
};
console.log(JSON.stringify(JSON.parse(process.argv[2]).map(lauf)));
"""


class DesignVorDemErstenBild(unittest.TestCase):
    """data-design steht am body, bevor die Seite zum ersten Mal zeichnet."""

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_body_bekommt_design_sobald_er_da_ist(self):
        faelle = [[False, False], [True, False], [False, True]]
        lauf = subprocess.run([shutil.which("node"), "-e", PROGRAMM, os.path.join(WEB, "browserpruefung.js"), json.dumps(faelle)],
                              capture_output=True, text=True, encoding="utf-8", check=True)
        weit = "(min-width: 900px)"
        self.assertEqual(json.loads(lauf.stdout), [[None, "handy", weit, weit, True], [None, "web", weit, weit, True],
                                                   ["handy", "handy", weit, weit, None]])

    def test_darstellung_nutzt_dieselbe_abfrage(self):
        """Keine zweite Grenze: weitMq liest die Abfrage aus browserpruefung.js."""
        darstellung = lesen("darstellung.js")
        self.assertIn("const weitMq = window.matchMedia(window.DESIGN_WEIT);", darstellung)
        self.assertNotRegex(darstellung, r"min-width:\s*900px")

    def test_vorab_skript_steht_im_head(self):
        html = lesen("index.html")
        self.assertLess(html.index('<script src="browserpruefung.js" data-vorab>'), html.index("<body>"))
        self.assertEqual(len(re.findall(r"browserpruefung\.js", html)), 1)


if __name__ == "__main__":
    unittest.main()
