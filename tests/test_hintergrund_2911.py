# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hintergründe klar unterscheidbar (Auftrag 29.11.2026, Zusatzpunkt H1): drei Charaktere statt dreimal fast derselbe graue Grund.

- Verlauf: schräger Farbverlauf vom Akzent (--acc, --schimmer) zum Nachbarton (--acc-2, --schimmer-2), seit 05.12.2026 nur im ersten Bildschirm (dann Grund).
- Aurora: drei große Flecken in Akzent, Nachbarton und Gegenfarbe (--acc-3, --aurora-3), oben, Mitte und unten im ersten Bildschirm.
- Uni: nur --bg, ohne Verlauf und ohne Akzent.

Kontrast: WCAG AA für alle 6 Akzente, Hell und Dunkel, Glas an und aus, an jeder Stelle jedes Hintergrunds (Verlauf an Stützstellen entlang
des Verlaufs), mit den Werten der App (Node) und der Nachbildung aus test_akzentfarben."""
import json
import os
import re
import subprocess
import sys
import unittest
from functools import lru_cache

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_akzentfarben import (AKZENT_BEZUG, AKZENT_TOENUNG, AKZENTE, BEDIEN, KARTE_FEST, NODE, TEXT, farbmix, kontrast,  # noqa: E402
                               leuchtdichte)
from webtext import lesen  # noqa: E402

TX3 = {"dunkel": "#a0a5af", "hell": "#4f5462"}   # --tx-3: Achsen und Legende auf der Karte, Fußzeile auf dem Grund
AURORA_HELL_MINDEST = 0.14                       # Bezugs-Anteil Schwarz der Aurora-Flecken im Hellen mindestens (vorher 0,09: kaum sichtbar)
VERLAUF_HELL_MINDEST = 0.14                      # Bezugs-Anteil Schwarz des Verlaufs im Hellen mindestens (Runde 2, vorher 0,08: nur eine zarte Tönung)
VERLAUF_DUNKEL = (0.12, 25)                      # Bezug und Höchstanteil des Verlaufs dunkel: bleiben (dunkel war schon klar)
STUETZSTELLEN = 20                               # Verlauf: so viele Abschnitte zwischen Akzent und Nachbarton werden geprüft
GEGEN_DREHUNG = 180                              # Grad Farbton: Gegenfarbe des Akzents (--acc-3)
PRUEF_MJS = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs")


def css_flach() -> str:
    """grundlage.css ohne Kommentare und Leerraum."""
    return re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", lesen("grundlage.css"), flags=re.S))


def wert(name: str) -> str:
    """Wert der Variablen --bg-<name> (erste Stelle) in grundlage.css."""
    treffer = re.search(rf"--bg-{name}:(.*?);", css_flach())
    assert treffer, f"--bg-{name} fehlt"
    return treffer.group(1)


@lru_cache(maxsize=None)
def app() -> dict:
    """Je Modus und Akzent die Werte aus darstellung.js: Nachbarton, Gegenfarbe, alle Anteile, --acc-fg/--acc-ui je Hintergrund."""
    programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
      vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"}; const document = {};`
        + fs.readFileSync(process.argv[1], "utf8") + `\\nObject.assign(this, {akzentNachbar, akzentGegen, schimmerAnteil, auroraAnteil, nachbarAnteil, akzentSchrift, akzentBedien, VERLAUF_MAX});`, ctx);
      const aus = {}; for (const d of [true, false]) for (const c of JSON.parse(process.argv[2])) aus[d + c] = {n: ctx.akzentNachbar(c), g: ctx.akzentGegen(c),
        anteile: {schimmer: ctx.schimmerAnteil(c, d), "schimmer-2": ctx.nachbarAnteil(c, d, ctx.akzentNachbar(c), ctx.schimmerAnteil(c, d), ctx.VERLAUF_MAX[d ? "dunkel" : "hell"]),
          aurora: ctx.auroraAnteil(c, d), "aurora-2": ctx.nachbarAnteil(c, d), "aurora-3": ctx.nachbarAnteil(c, d, ctx.akzentGegen(c))}, fg: Object.fromEntries(["verlauf", "aurora", "uni"].map(h => [h, [ctx.akzentSchrift(c, d, h), ctx.akzentBedien(c, d, h)]]))};
      console.log(JSON.stringify(aus));"""
    pfad = os.path.join(HIER, "..", "app", "web", "darstellung.js")
    lauf = subprocess.run([NODE, "-e", programm, pfad, json.dumps(list(AKZENTE.values()))], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(lauf.stdout)


def werte(c: str, dunkel: bool) -> dict:
    """Werte der App für Akzent c im Modus."""
    return app()[f"{'true' if dunkel else 'false'}{c}"]


def farbton(c: str) -> float:
    """Farbton (HSL) einer #rrggbb-Farbe in Grad."""
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    hoch, tief = max(r, g, b), min(r, g, b)
    d = hoch - tief
    if not d:
        return 0.0
    h = (g - b) / d % 6 if hoch == r else (b - r) / d + 2 if hoch == g else (r - g) / d + 4
    return h * 60 % 360


class Charaktere(unittest.TestCase):
    """Die drei Hintergründe haben je einen eigenen Aufbau, den man auf einen Blick sieht."""

    def test_verlauf_schraeg_vom_akzent_zum_nachbarton(self):
        """Verlauf: ein schräger linearer Verlauf (Winkel, nicht senkrecht) vom Akzent zum Nachbarton, seit 05.12.2026 danach in den Grund
        (transparent) auslaufend, ohne Eck-Flecken. Lage der Stopps: tests/test_gegen_hintergrund_2911.py (VerlaufImErstenBildschirm)."""
        v = wert("verlauf")
        schraeg = re.search(r"linear-gradient\((\d+)deg,color-mix\(insrgb,var\(--acc\)var\(--schimmer\),transparent\),"
                            r"color-mix\(insrgb,var\(--acc-2\)var\(--schimmer-2\),transparent\)min\([^,]*,[0-9.]+%\),transparentmin\([^,]*,100%\)\)", v)
        self.assertIsNotNone(schraeg, v)
        self.assertNotIn(int(schraeg.group(1)) % 180, (0, 90))
        self.assertNotIn("radial-gradient", v)

    def test_verlauf_nur_einmal_fuer_alle_modi(self):
        """Verlauf steht einmal (Modus über --bg-oben/--bg-unten/--bg), nicht je Farbsatz kopiert."""
        self.assertEqual(len(re.findall(r"--bg-verlauf:", css_flach())), 1)

    def test_uni_einfarbig(self):
        """Uni: nur --bg, kein Akzent, kein zweiter Ton."""
        u = wert("uni")
        self.assertEqual(set(re.findall(r"var\((--[a-z0-9-]+)\)", u)), {"--bg"})
        self.assertNotIn("radial-gradient", u)

    def test_aurora_drei_flecken_in_drei_farben(self):
        """Aurora: Flecken im Akzent, im Nachbarton und in der Gegenfarbe, je mit eigenem Anteil."""
        paare = re.findall(r"radial-gradient\([0-9.]+%[0-9.]+vhat[0-9.]+%min\([^)]*\),color-mix\(insrgb,var\((--acc(?:-[23])?)\)var\((--aurora(?:-[23])?)\),transparent\)", wert("aurora"))
        self.assertEqual(sorted(paare), [("--acc", "--aurora"), ("--acc-2", "--aurora-2"), ("--acc-3", "--aurora-3")])

    def test_aurora_flecken_ueberlappen_nie(self):
        """Je zwei Flecken liegen nebeneinander (Breite in %) oder untereinander (Höhe in vh): keine Stelle bekommt zwei Flecken, der Akzent-Fleck
        bleibt die ungünstigste Stelle (--schlimm-anteil)."""
        form = re.compile(r"radial-gradient\(([0-9.]+)%([0-9.]+)vhat([0-9.]+)%min\(([0-9.]+)vh,[0-9.]+%\),color-mix\(insrgb,var\([^)]*\)var\([^)]*\),transparent\)(?:0var\(--aurora-kern\))?,transparent([0-9.]+)%\)")
        flecken = [tuple(map(float, t)) for t in form.findall(wert("aurora"))]
        self.assertEqual(len(flecken), 3, wert("aurora"))
        bereiche = [((x - rx * e / 100, x + rx * e / 100), (y - ry * e / 100, y + ry * e / 100)) for rx, ry, x, y, e in flecken]
        for i, (bx, by) in enumerate(bereiche):
            for cx, cy in bereiche[i + 1:]:
                with self.subTest(a=(bx, by), b=(cx, cy)):
                    self.assertTrue(bx[1] < cx[0] or cx[1] < bx[0] or by[1] < cy[0] or cy[1] < by[0])

    def test_aurora_im_ersten_bildschirm(self):
        """Die Flecken liegen oben, in der Mitte und unten im ersten Bildschirm (Mitten in vh)."""
        mitten = sorted(float(y) for y in re.findall(r"at[0-9.]+%min\(([0-9.]+)vh", wert("aurora")))
        self.assertEqual(len(mitten), 3)
        self.assertLess(mitten[0], 25)
        self.assertTrue(35 <= mitten[1] <= 65)
        self.assertGreater(mitten[2], 75)
        self.assertLessEqual(mitten[2], 100)

    def test_vorgaben_vor_dem_ersten_zeichnen(self):
        """Gegenfarbe und die neuen Anteile haben in :root eine Vorgabe (vor darstellung() sonst ungültig)."""
        wurzel = re.search(r":root\{color-scheme:light;(.*?)\}", css_flach()).group(1)
        for teil in ("--acc-3:var(--acc);", "--aurora-3:0%;", "--schimmer-2:0%;"):
            self.assertIn(teil, wurzel)

    def test_darstellung_setzt_die_neuen_variablen(self):
        """darstellung() setzt Gegenfarbe und die neuen Anteile so, wie dieser Test sie nachrechnet."""
        js = lesen("darstellung.js")
        self.assertIn('setProperty("--acc-3", akzentGegen(c))', js)
        self.assertIn('setProperty("--schimmer-2", nachbarAnteil(c, dunkel, akzentNachbar(c), schimmerAnteil(c, dunkel), VERLAUF_MAX[dunkel ? "dunkel" : "hell"]) + "%")', js)
        self.assertIn('setProperty("--aurora-3", nachbarAnteil(c, dunkel, akzentGegen(c)) + "%")', js)

    def test_aurora_hell_sichtbar(self):
        """Hell sind die Flecken von Aurora sichtbar (Nachbesserung 29.11.2026): Bezug mindestens AURORA_HELL_MINDEST Schwarz. Möglich, weil
        --tx-3 hell dunkler ist; der Kontrast der Fußzeile auf dem Fleck prüft Kontrast.pruefe."""
        bezug = re.search(r"AURORA_BEZUG\s*=\s*\{dunkel:\s*([\d.]+),\s*hell:\s*([\d.]+)\}", lesen("darstellung.js"))
        self.assertIsNotNone(bezug, "AURORA_BEZUG fehlt")
        self.assertGreaterEqual(float(bezug.group(2)), AURORA_HELL_MINDEST)

    def test_verlauf_hell_kraeftig_dunkel_wie_vorher(self):
        """Der Verlauf hat einen eigenen Bezug je Modus (Runde 2): hell mindestens VERLAUF_HELL_MINDEST Schwarz und höchstens so viel Akzent wie ein
        Aurora-Fleck, dunkel unverändert VERLAUF_DUNKEL."""
        js = lesen("darstellung.js")
        bezug = re.search(r"VERLAUF_BEZUG\s*=\s*\{dunkel:\s*([\d.]+),\s*hell:\s*([\d.]+)\}", js)
        deckel = re.search(r"VERLAUF_MAX\s*=\s*\{dunkel:\s*(\d+),\s*hell:\s*([\w]+)\}", js)
        self.assertIsNotNone(bezug, "VERLAUF_BEZUG fehlt")
        self.assertIsNotNone(deckel, "VERLAUF_MAX fehlt")
        self.assertGreaterEqual(float(bezug.group(2)), VERLAUF_HELL_MINDEST)
        self.assertEqual((float(bezug.group(1)), int(deckel.group(1))), VERLAUF_DUNKEL)
        self.assertEqual(deckel.group(2), "AURORA_MAX")

    def test_aurora_kern_nur_hell(self):
        """Die Flecken von Aurora haben hell einen vollen Kern (--aurora-kern, Runde 2: am PC mehr Farbe), dunkel keinen (dort schon klar)."""
        css = css_flach()
        self.assertGreater(float(re.search(r":root\{color-scheme:light;.*?--aurora-kern:([0-9.]+)%", css).group(1)), 0)
        for anfang in ("@mediascreen{:root[data-theme=dark]{",):
            block = css[css.index(anfang):css.index("}", css.index(anfang))]
            with self.subTest(satz=anfang):
                self.assertIn("--aurora-kern:0%", block)

    def test_tx3_wie_css(self):
        """TX3 dieser Prüfung ist das --tx-3 aus grundlage.css (Hell-Satz und Dunkel-Satz), sonst prüft der Kontrast einen alten Wert."""
        css = css_flach()
        self.assertEqual(re.search(r"--tx-3:(#[0-9a-f]{6})", css).group(1), TX3["hell"])
        self.assertEqual(set(re.findall(r"--tx-3:(#[0-9a-f]{6})", css)[1:]), {TX3["dunkel"]})


@unittest.skipUnless(NODE, "node fehlt")
class Farben(unittest.TestCase):
    """Gegenfarbe und Anteile aus darstellung.js."""

    def test_gegenfarbe_gegenueber(self):
        """Gegenfarbe: Farbton um 180 Grad gedreht (Rundung 2 Grad), auch beim leicht bläulichen Graphit."""
        for name, c in AKZENTE.items():
            g = werte(c, True)["g"]
            with self.subTest(farbe=name, gegen=g):
                self.assertRegex(g, r"^#[0-9a-f]{6}$")
                self.assertLessEqual(abs((farbton(g) - farbton(c)) % 360 - GEGEN_DREHUNG), 2)

    def test_toene_nicht_weiter_als_der_akzent(self):
        """Nachbarton (Verlauf, Aurora) und Gegenfarbe verschieben den Grund nicht weiter (dunkel heller, hell dunkler) als der Akzent mit
        seinem Anteil: Der Akzent bleibt die ungünstigste Stelle, die --bg-schlimm und akzentFlaeche nehmen."""
        for c in AKZENTE.values():
            for dunkel in (True, False):
                grund = AKZENT_BEZUG["dunkel" if dunkel else "hell"][0]
                w = werte(c, dunkel)
                a = w["anteile"]
                for akzent_anteil, ton, anteil in ((a["schimmer"], w["n"], a["schimmer-2"]), (a["aurora"], w["n"], a["aurora-2"]),
                                                   (a["aurora"], w["g"], a["aurora-3"])):
                    grenze, l = leuchtdichte(farbmix(grund, c, akzent_anteil / 100)), leuchtdichte(farbmix(grund, ton, anteil / 100))
                    with self.subTest(farbe=c, dunkel=dunkel, ton=ton):
                        self.assertTrue(l <= grenze if dunkel else l >= grenze, w)

    def test_verlauf_kraeftig_im_ersten_bildschirm(self):
        """Der Verlauf färbt den ersten Bildschirm: Akzent und Nachbarton (außer bei sehr ähnlicher Helligkeit) haben je einen Anteil über 0."""
        for c in AKZENTE.values():
            for dunkel in (True, False):
                a = werte(c, dunkel)["anteile"]
                with self.subTest(farbe=c, dunkel=dunkel):
                    self.assertGreater(a["schimmer"], 10)
                    self.assertGreater(a["schimmer-2"], 0)


@unittest.skipUnless(NODE, "node fehlt")
class Kontrast(unittest.TestCase):
    """WCAG AA an jeder Stelle jedes Hintergrunds: Schrift im Akzent (4,5:1), Bedienelement (3:1), --tx-2/--tx-3 auf der Karte, --tx-3 auf dem Grund."""

    @staticmethod
    def stellen(name: str, c: str, dunkel: bool) -> list:
        """Farben des Grunds an den ungünstigen Stellen von Hintergrund name: Verlauf an Stützstellen zwischen Akzent und Nachbarton, Aurora jeder
        Fleck an seiner stärksten Stelle, Uni der Grund."""
        grund = AKZENT_BEZUG["dunkel" if dunkel else "hell"][0]
        w = werte(c, dunkel)
        a = w["anteile"]
        if name == "verlauf":
            anfang, ende = farbmix(grund, c, a["schimmer"] / 100), farbmix(grund, w["n"], a["schimmer-2"] / 100)
            return [farbmix(anfang, ende, i / STUETZSTELLEN) for i in range(STUETZSTELLEN + 1)]
        if name == "aurora":
            return [farbmix(grund, c, a["aurora"] / 100), farbmix(grund, w["n"], a["aurora-2"] / 100), farbmix(grund, w["g"], a["aurora-3"] / 100)]
        return [grund]

    def pruefe(self, glas_an: bool):
        """Jede Stelle, darauf die Karte (Glas an: durchscheinend, aus: --card-fest), neutral und mit 14 % Akzent getönt."""
        for name in ("verlauf", "aurora", "uni"):
            for akzent, c in AKZENTE.items():
                for dunkel in (True, False):
                    modus = "dunkel" if dunkel else "hell"
                    _, glas, text2 = AKZENT_BEZUG[modus]
                    schrift, bedien = werte(c, dunkel)["fg"][name]
                    for flaeche in self.stellen(name, c, dunkel):
                        karte = farbmix(flaeche, "#ffffff", glas) if glas_an else KARTE_FEST[modus]
                        neutral = farbmix(karte, text2, AKZENT_TOENUNG)
                        getoent = farbmix(neutral, c, AKZENT_TOENUNG)
                        with self.subTest(hintergrund=name, farbe=akzent, modus=modus, glas=glas_an, flaeche=flaeche):
                            for f in (neutral, getoent):
                                self.assertGreaterEqual(kontrast(schrift, f), TEXT)
                                self.assertGreaterEqual(kontrast(bedien, f), BEDIEN)
                            self.assertGreaterEqual(kontrast(text2, karte), TEXT)
                            self.assertGreaterEqual(kontrast(TX3[modus], karte), TEXT)
                            self.assertGreaterEqual(kontrast(TX3[modus], flaeche), TEXT)

    def test_glas_an(self):
        """Glas an: die Karte lässt den Hintergrund durchscheinen."""
        self.pruefe(glas_an=True)

    def test_glas_aus(self):
        """Glas aus: die Karte ist deckend, der Hintergrund liegt daneben (Fußzeile, Lücken)."""
        self.pruefe(glas_an=False)


@unittest.skipUnless(NODE, "node fehlt")
class Zustaende(unittest.TestCase):
    """Die Design-Prüfung hat je Hintergrund einen Zustand der Übersicht und die Auswahl unter Einstellungen › Aussehen."""

    def test_zustaende_vorhanden(self):
        """einstellungen/aussehen-hintergrund (in der Liste mit Minus statt Schrägstrich); die Zustände je Hintergrund entfielen am 10.12.2026
        (Entscheidung des Entwicklers: nur Standard-Hintergrund)."""
        aus = subprocess.run([NODE, PRUEF_MJS, "--liste"], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        namen = {z if isinstance(z, str) else z.get("name") for z in json.loads(aus.stdout)["zustaende"]}
        self.assertIn("einstellungen-aussehen-hintergrund", namen)
        for name in ("start-hintergrund-verlauf", "start-hintergrund-aurora", "start-hintergrund-uni"):
            self.assertNotIn(name, namen)


if __name__ == "__main__":
    unittest.main()
