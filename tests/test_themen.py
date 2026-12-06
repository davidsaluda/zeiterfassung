# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Nur noch ein Stil „Glas“ (Auftrag 25.11.2026, A5): Die Stile Flächig, Kompakt, Klar, Kräftig und Terminal sind samt Dateien und Auswahl entfernt.

Ein früher gespeicherter Stil (ho_thema) wird nicht mehr gelesen; das Gerät zeigt still Glas. Den Glaseffekt-Schalter (ho_glas)
gibt es seit 26.11.2026 wieder (Automatisch, An, Aus)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, lesen, stile  # noqa: E402

ENTFERNT = ("flaechig", "kompakt", "klar", "kraeftig", "terminal")
SPUREN = re.compile(r"data-thema|ho_thema|\bTHEMEN\b|themaAktiv|THEMA_VORGABE|STIL_BEZUG|STIL_GRUND")
PRUEFWERKZEUG = os.path.join(HIER, "..", "werkzeuge", "pruefen")


def dateien(ordner: str, endungen: tuple) -> dict:
    """Alle Dateien mit diesen Endungen unter ordner (Pfad relativ zu ordner -> Inhalt)."""
    aus = {}
    for wurzel, _, namen in os.walk(ordner):
        for name in namen:
            if name.endswith(endungen):
                pfad = os.path.join(wurzel, name)
                with open(pfad, encoding="utf-8") as f:
                    aus[os.path.relpath(pfad, ordner).replace(os.sep, "/")] = f.read()
    return aus


class NurGlas(unittest.TestCase):
    """Keine Stil-Dateien, keine Auswahl, keine Spuren der anderen Stile mehr."""

    def test_keine_themen_dateien(self):
        self.assertFalse(os.path.exists(os.path.join(WEB, "themen")))
        self.assertEqual([s for s in stile() if s.startswith("themen/")], [])

    def test_keine_spuren_im_quelltext(self):
        """Weder data-thema noch ho_thema, THEMEN oder die Tabellen je Stil (STIL_BEZUG, STIL_GRUND) in Skripten und Stilen."""
        treffer = sorted(pfad for pfad, inhalt in dateien(WEB, (".js", ".css")).items() if SPUREN.search(inhalt))
        self.assertEqual(treffer, [])

    def test_aussehen_ohne_stilwahl_und_glasschalter(self):
        """Einstellungen › Aussehen: keine Gruppe „Stil“ und kein Schalter „Glaseffekt“ (H)."""
        js = lesen("seiten/einstellungen_aussehen.js")
        self.assertNotIn('seg("thema"', js)
        self.assertNotIn("<label>Stil</label>", js)
        self.assertNotIn('seg("glas"', js)
        for name in ("Flächig", "Kompakt", "Kräftig", "Terminal"):
            self.assertNotIn(name, js)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_alter_stil_faellt_still_auf_glas(self):
        """Ein gespeicherter alter Stil (ho_thema = klar) ändert nichts: kein data-thema; das Glas folgt nur ho_glas
        (An an, Aus aus; das alte „auto“ gilt als An).
        Verhalten von darstellung() in node (bricht beim ersten setProperty ab, danach kommt nur noch die Farbe)."""
        programm = """const fs = require("fs"), vm = require("vm"); const werte = {};
          const wurzel = {dataset: {}, style: {setProperty() { throw "halt"; }}, removeAttribute(n) { delete this.dataset[n.slice(5)]; }};
          const ctx = vm.createContext({window: {matchMedia: () => ({matches: false, addEventListener() {}})},
            speicher: {l: (k, v) => werte[k] ?? v}, document: {body: {dataset: {}}, documentElement: wurzel}, zeitSpalteAnpassen: () => {}});
          vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
          const lauf = (stil, effekt) => { werte.ho_thema = stil; werte.ho_glas = effekt; try { vm.runInContext("darstellung()", ctx); } catch (e) { if (e !== "halt") throw e; }
            return [wurzel.dataset.glas ?? null, wurzel.dataset.thema ?? null]; };
          console.log(JSON.stringify([lauf("klar", "auto"), lauf("kraeftig", "an"), lauf("glas", "aus"), lauf("terminal", "auto")]));"""
        lauf = subprocess.run([shutil.which("node"), "-e", programm, os.path.join(WEB, "darstellung.js")],
                              capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(lauf.stdout), [[None, None], [None, None], ["aus", None], [None, None]])

    def test_keine_stil_kombinationen_in_der_pruefung(self):
        """Die Design-Prüfung kennt keine Stil-Kombinationen mehr (Schalter stil, Zusatz stil-<name>, ho_thema)."""
        alles = "\n".join(dateien(PRUEFWERKZEUG, (".mjs",)).values())
        self.assertNotIn("STIL_ZUSTAND", alles)
        self.assertNotIn("ho_thema", alles)
        for name in ENTFERNT:
            with self.subTest(name):
                self.assertNotRegex(alles, rf'"{name}"')


if __name__ == "__main__":
    unittest.main()
