# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Probe-Bau 15.12.2026 (zweiter Lauf): Beim Kaltstart stand kurz ein Gerüst da (Kopf „Zeiterfassung“, Datumsleiste, leerer Suchknopf, Fußzeile).

browserpruefung.js setzt data-startet an <html>; grundlage.css blendet Kopf, Fußzeile und Leisten in diesem Zustand per visibility aus (kein
Layoutsprung). zeigen() nimmt es bei der ersten echten Seite (auch Fehlerseite) oder der Vorschau weg; Sicherheitsnetz: Zeitgrenze und Fehler."""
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


# Führt browserpruefung.js je Fall aus (kann alles?, Auslöser danach) und meldet, ob data-startet vorher und nachher steht.
PROGRAMM = r"""
const vm = require("vm"), fs = require("fs");
const lauf = ([kann, ausloeser]) => {
  const attr = {};
  const wurzel = {style: {setProperty() {}}, setAttribute(n, w) { attr[n] = w; }, removeAttribute(n) { delete attr[n]; },
    hasAttribute(n) { return n in attr; }};
  const hoerer = {}, uhren = [];
  const body = {setAttribute() {}};
  const document = {documentElement: wurzel, body, addEventListener() {}};
  const window = {matchMedia: () => ({matches: false}), addEventListener(n, f, opt) { hoerer[n] = {f, opt}; }};
  const ctx = vm.createContext({window, document, MutationObserver: class {}, location: {pathname: "/"}, localStorage: {getItem: () => null},
    CSS: {supports: () => kann}, Object, Array, RegExp, Number, String, isFinite, setTimeout: (f, ms) => uhren.push({f, ms})});
  vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
  const vorher = "data-startet" in attr;
  if (ausloeser === "zeit") uhren.forEach(u => u.f());
  if (ausloeser === "fehler") hoerer.error.f({});
  if (ausloeser === "zusage") hoerer.unhandledrejection.f({});
  if (ausloeser === "ende") { window.startEnde(); window.startEnde(); }
  return [vorher, "data-startet" in attr, uhren.map(u => u.ms), hoerer.error ? hoerer.error.opt === true : null];
};
console.log(JSON.stringify(JSON.parse(process.argv[2]).map(lauf)));
"""


class KeinGeruestBeimStart(unittest.TestCase):
    """Bis die erste echte Seite steht, zeigt die App nur den Grund und den Ladekreis."""

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_vorab_setzt_und_netz_nimmt_es_weg(self):
        faelle = [[True, None], [True, "zeit"], [True, "fehler"], [True, "zusage"], [True, "ende"], [False, None]]
        lauf = subprocess.run([shutil.which("node"), "-e", PROGRAMM, os.path.join(WEB, "browserpruefung.js"), json.dumps(faelle)],
                              capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(lauf.stdout), [
            [True, True, [4000], True],      # gesetzt, Zeitgrenze 4 s, Fehler in der Capture-Phase (auch Skript-Ladefehler)
            [True, False, [4000], True],     # Zeitgrenze
            [True, False, [4000], True],     # Fehler
            [True, False, [4000], True],     # abgelehnte Zusage
            [True, False, [4000], True],     # zeigen(): zweimal harmlos
            [False, False, [], None],        # zu alter Browser: Meldung bleibt sichtbar, nichts versteckt
        ])

    def test_stil_nur_visibility_unter_dem_attribut(self):
        """Nur visibility (kein Sprung), nur unter html[data-startet]: fertige Seiten und Design-Zustände bleiben gleich."""
        css = lesen("grundlage.css")
        regeln = re.findall(r"html\[data-startet\][^{]*\{[^}]*\}", css)
        self.assertEqual(len(regeln), 1, regeln)
        self.assertEqual(len(re.findall(r"data-startet", css)), 1)
        for ziel in ("header", ".fuss", "#nav", "#seite"):
            self.assertIn(ziel, regeln[0].split("{")[0])
        self.assertNotIn("#inhalt", regeln[0])
        self.assertRegex(regeln[0], r"\{visibility:hidden\}$")

    def test_zeigen_beendet_den_start(self):
        """Bei der ersten Seite (auch Fehlerseite) und bei der Vorschau der Web-App, nicht schon beim Platzhalter."""
        js = lesen("grundlage.js")
        self.assertRegex(js, r'document\.body\.classList\.add\("gestartet"\); window\.startEnde\?\.\(\);')
        self.assertRegex(js, r"if \(vorschau\) \{[^}]*window\.startEnde\?\.\(\);")
        self.assertEqual(js.count("startEnde"), 2)


if __name__ == "__main__":
    unittest.main()
