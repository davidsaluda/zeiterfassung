# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Akzentfarben im Design „Glas“ (Runde 2.8, design.md 4 und 6, Entscheidung Z1): Kontrast WCAG AA für die 6 Akzente (seit 25.11.2026, A5b),
hell und dunkel. Eigene Farben (Hex) gibt es nicht mehr; ein gespeicherter entfernter Name oder Hex-Wert wird still Blau.

Rechnet mit einer Python-Nachbildung der Farbhelfer aus app/web/darstellung.js (kein Node für den Kontrast nötig). Die Nachbildung ist die aus dem
Baukasten (design-baukasten/kontrast.py, Rechenweg wie darstellung.js: leuchtdichte, kontrast, farbMix mit Math.round, lesbar). Die Klassen
AkzentKontrast prüfen die Nachbildung selbst und sind grün; AkzentHelferInDerApp und DatenfarbenImCss prüfen die App und warten auf D1 (Runde 2.8)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from functools import lru_cache

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402

NODE = shutil.which("node")

AKZENTE = {"blau": "#007aff", "gruen": "#30a14e", "orange": "#ff9500", "rot": "#ff3b30", "violett": "#af52de", "graphit": "#8e8e93"}   # AKZENTE in darstellung.js
ENTFERNT = ("cyan", "tuerkis", "lindgruen", "gelb", "gold", "rosa", "indigo", "braun")      # bis 25.11.2026 wählbar, gespeichert werden sie Blau
# Bezug je Modus: Grundton am hellsten (dunkel) bzw. dunkelsten (hell) Punkt, Deckkraft des Glases, --tx-2 (Z1, Baukasten)
AKZENT_BEZUG = {"dunkel": ("#0b0d14", 0.06, "#bcc1ca"), "hell": ("#e8eaf0", 0.72, "#3c414d")}   # Glas hell 0,72 seit H1 Runde 2 (vorher 0,66: Datenfarben auf dem kräftigeren Grund unter 3:1)
# Verlauf (VERLAUF_BEZUG, VERLAUF_MAX in darstellung.js): Bezugs-Anteil Weiß bzw. Schwarz und Höchstanteil je Modus; hell seit H1 Runde 2 (29.11.2026) so
# kräftig wie ein Aurora-Fleck (vorher 0,08 und 25 %: nur zarte Tönung), dunkel unverändert
VERLAUF_BEZUG = {"dunkel": 0.12, "hell": 0.14}
VERLAUF_MAX = {"dunkel": 25, "hell": 40}
KARTE_FEST = {"hell": "#ffffff", "dunkel": "#15171d"}                                                # --card-fest: deckende Karte bei Glas aus
AKZENT_TOENUNG = 0.14                                                                         # stärkste Tönung unter Akzent (--acc-bg)
AKZENT_ZIEL, BEDIEN_ZIEL = 4.6, 3.1                                                           # Ziele mit Zuschlag über WCAG 4,5 (Text) und 3 (Bedienelement)
TEXT, BEDIEN = 4.5, 3.0                                                                       # WCAG AA
SCHRIFT_DUNKEL_AB = 0.4                                                                       # schriftAufFarbe in darstellung.js: dunkle Schrift auf hellen Farben
SCHRIFT_DUNKEL = "#111318"                                                                    # die dunkle Schrift von schriftAufFarbe
GRUND_DUNKEL, GRUND_HELL = "#050608", "#ffffff"                                               # Bezug der Bedienfarbe: Seitengrund dunkel bzw. Weiß
AURORA_MINDEST = 1.6                                                                          # Aurora: beide Flecken zusammen mindestens 1,6 mal so stark wie der Verlauf (--schimmer)


# ---- Nachbildung der Farbhelfer (Zeilen leuchtdichte bis lesbar in darstellung.js)
@lru_cache(maxsize=None)
def rgb(c: str) -> tuple:
    """Kanäle 0 bis 255 einer #rrggbb-Farbe."""
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def hexf(v) -> str:
    """#rrggbb aus drei Kanälen, gerundet wie Math.round (Werte >= 0)."""
    return "#" + "".join(f"{max(0, min(255, int(x + 0.5))):02x}" for x in v)


def _lin(v: float) -> float:
    """Ein Farbkanal (0 bis 255) in linearem Licht (sRGB nach WCAG)."""
    v /= 255
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def leuchtdichte(c: str) -> float:
    """Relative Helligkeit nach WCAG (0 schwarz, 1 weiß)."""
    r, g, b = (_lin(x) for x in rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def kontrast(a: str, b: str) -> float:
    """Kontrastverhältnis zweier Farben nach WCAG."""
    x, y = leuchtdichte(a), leuchtdichte(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def farbmix(c: str, mit: str, t: float) -> str:
    """Mischt c mit „mit“, t ist der Anteil von „mit“."""
    return hexf([a * (1 - t) + b * t for a, b in zip(rgb(c), rgb(mit))])


def lesbar(c: str, gegen: str, zu: str, ziel: float) -> str:
    """Schiebt c in Schritten von 3 % Richtung „zu“, bis der Kontrast zu „gegen“ das Ziel erreicht."""
    r, t = c, 0.03
    while kontrast(r, gegen) < ziel and t <= 1:
        r = farbmix(c, zu, t)
        t += 0.03
    return r


def schimmer_anteil(c: str, dunkel: bool) -> int:
    """--schimmer in Prozent: der größte Anteil von c am Glas-Verlauf (höchstens VERLAUF_MAX), bei dem der Grund nicht heller (dunkel) bzw. dunkler (hell)
    wird als mit dem Bezugs-Anteil Weiß bzw. Schwarz aus VERLAUF_BEZUG. Damit gilt für jede Farbe der Kontrast, den Weiß bzw. Schwarz schon erfüllt."""
    modus = "dunkel" if dunkel else "hell"
    grund = AKZENT_BEZUG[modus][0]
    grenze = leuchtdichte(farbmix(grund, "#ffffff" if dunkel else "#000000", VERLAUF_BEZUG[modus]))
    p = 0
    while p < VERLAUF_MAX[modus] and (leuchtdichte(farbmix(grund, c, (p + 1) / 100)) <= grenze if dunkel else leuchtdichte(farbmix(grund, c, (p + 1) / 100)) >= grenze):
        p += 1
    return p


def akzent_flaeche(c: str, dunkel: bool) -> str:
    """Ungünstigste Fläche unter dem Akzent: Glas über Grund mit Schimmer, darauf --tx-2 mit 14 %, mit und ohne 14 % Akzent.
    Dunkel die hellere, hell die dunklere der beiden."""
    grund, glas, text2 = AKZENT_BEZUG["dunkel" if dunkel else "hell"]
    neutral = farbmix(farbmix(farbmix(grund, c, schimmer_anteil(c, dunkel) / 100), "#ffffff", glas), text2, AKZENT_TOENUNG)
    getoent = farbmix(neutral, c, AKZENT_TOENUNG)
    return getoent if (leuchtdichte(getoent) > leuchtdichte(neutral)) == dunkel else neutral


def karte(c: str, dunkel: bool) -> str:
    """Glas über Grund mit Schimmer des Akzents, ohne Tönung: die Fläche, auf der Datenfarben und Ringe stehen."""
    grund, glas, _ = AKZENT_BEZUG["dunkel" if dunkel else "hell"]
    return farbmix(farbmix(grund, c, schimmer_anteil(c, dunkel) / 100), "#ffffff", glas)


def akzent_schrift(c: str, dunkel: bool) -> str:
    """--acc-fg (F-AK1): Akzent als Schrift, 4,6:1 gegen die ungünstigste Fläche, die diese Farbe selbst erzeugt."""
    if not dunkel and leuchtdichte(c) > 0.55:
        return "#2c2c2e"
    if dunkel and leuchtdichte(c) < 0.06:
        return "#e5e5ea"
    return lesbar(c, akzent_flaeche(c, dunkel), "#ffffff" if dunkel else "#000000", AKZENT_ZIEL)


def akzent_bedien(c: str, dunkel: bool) -> str:
    """--acc-ui (F-AK2): Akzent als Fokusring, Rand, Schalter: 3:1 gegen die ungünstigste Fläche, gegen den Seitengrund (dunkel) bzw. Weiß (hell)
    und gegen den Grund an seiner stärksten Akzent-Stelle (ohne Zuschlag, Fund Graphit hell 16.12.2026)."""
    zu = "#ffffff" if dunkel else "#000000"
    r = lesbar(lesbar(c, akzent_flaeche(c, dunkel), zu, BEDIEN_ZIEL), GRUND_DUNKEL if dunkel else GRUND_HELL, zu, BEDIEN_ZIEL)
    return lesbar(r, farbmix(AKZENT_BEZUG["dunkel" if dunkel else "hell"][0], c, schimmer_anteil(c, dunkel) / 100), zu, BEDIEN)


def knopf_farbe(c: str) -> str:
    """--acc-k: Fläche für Knöpfe mit Schrift, so weit abgedunkelt (weiße Schrift) bzw. aufgehellt (dunkle Schrift), dass die Schrift 4,5:1 hat."""
    if leuchtdichte(c) > SCHRIFT_DUNKEL_AB:
        return lesbar(c, SCHRIFT_DUNKEL, "#ffffff", TEXT)
    return lesbar(c, "#ffffff", "#000000", TEXT)


class AkzentKontrast(unittest.TestCase):
    """Die Rechnung des Designs, Beleg zu design.md 4.1: feste Werte (Z1) und Kontrast AA für die 6 Akzente, hell und dunkel."""

    def test_feste_werte_aus_z1(self):
        """Die Werte, die Entscheidung Z1 festhält (Bezug je Farbe gerechnet, nicht aus festen Zahlen)."""
        self.assertEqual(akzent_schrift(AKZENTE["blau"], True), "#91c6ff")
        self.assertEqual(akzent_schrift(AKZENTE["blau"], False), "#004ea3")
        self.assertEqual(akzent_bedien(AKZENTE["blau"], True), "#4da2ff")
        self.assertEqual(akzent_bedien(AKZENTE["blau"], False), "#0068d9")

    def test_schimmer_je_farbe(self):
        """Glas-Verlauf (Wunsch „mehr Glas“, 22.11.2026): Blau und dunkle Farben bekommen mehr Akzent, helle (dunkel) bzw. dunkle (hell) nur den Bezugs-Anteil."""
        # hell seit H1 Runde 2 (29.11.2026) mit Bezug 0,14 und Deckel 40: Blau 26 statt 14, Schwarz 14 statt 8
        for c, dunkel, soll in (("#007aff", True, VERLAUF_MAX["dunkel"]), ("#ffcc00", True, 14), ("#ffcc00", False, VERLAUF_MAX["hell"]), ("#ffffff", True, 12),
                                ("#000000", True, VERLAUF_MAX["dunkel"]), ("#007aff", False, 26), ("#000000", False, 14), ("#ffffff", False, VERLAUF_MAX["hell"])):
            with self.subTest(farbe=c, dunkel=dunkel):
                self.assertEqual(schimmer_anteil(c, dunkel), soll)

    def test_schrift_4_5_zu_1_auf_der_ungunstigsten_flaeche(self):
        """Alle 6 Farben, beide Modi: --acc-fg liegt auf der eigenen Fläche über 4,5:1 ."""
        for name, c in AKZENTE.items():
            for dunkel in (True, False):
                with self.subTest(farbe=name, dunkel=dunkel):
                    self.assertGreaterEqual(kontrast(akzent_schrift(c, dunkel), akzent_flaeche(c, dunkel)), TEXT)

    def test_bedienfarbe_3_zu_1(self):
        """Alle 6 Farben, beide Modi: --acc-ui hat 3:1 zur ungünstigsten Fläche und zum Seitengrund bzw. Weiß (Fokusring, Rand, Schalter)."""
        for name, c in AKZENTE.items():
            for dunkel in (True, False):
                ui = akzent_bedien(c, dunkel)
                with self.subTest(farbe=name, dunkel=dunkel):
                    self.assertGreaterEqual(kontrast(ui, akzent_flaeche(c, dunkel)), BEDIEN)
                    self.assertGreaterEqual(kontrast(ui, GRUND_DUNKEL if dunkel else GRUND_HELL), BEDIEN)

    def test_datenfarben_hell_3_zu_1_auf_allen_karten(self):
        """Die hellen Datenfarben aus design.md 2.1 haben auf der Karte jeder der 6 Farben mindestens 3:1."""
        daten = {"--ho": "#e8590c", "--dst": "#0c8599", "--ok": "#2b9a47", "--rot": "#e03131", "--c-urlaub": "#2f9e44", "--c-gleit": "#6f46e0", "--c-krank": "#e03131",
                 "--c-kd": "#828894", "--c-ez": "#d6336c", "--c-frei": "#26968a", "--c-fam": "#b07d00"}
        for name, c in AKZENTE.items():
            for var, wert in daten.items():
                with self.subTest(farbe=name, variable=var):
                    self.assertGreaterEqual(kontrast(wert, karte(c, False)), BEDIEN)


@unittest.skipUnless(NODE, "node fehlt")
class AkzentHelferInDerApp(unittest.TestCase):
    """Die Helfer in darstellung.js rechnen wie die Nachbildung (design.md 7.1, Gleichheits-Test)."""

    @staticmethod
    def js() -> str:
        """Quelltext von darstellung.js."""
        return lesen("darstellung.js")

    def test_konstanten_gleich_der_nachbildung(self):
        """AKZENT_BEZUG, AKZENT_TOENUNG, AKZENT_ZIEL und BEDIEN_ZIEL stehen in darstellung.js mit denselben Werten wie hier."""
        js = self.js()
        bezug = re.search(r"AKZENT_BEZUG\s*=\s*\{(.*?)\}", js, re.S)
        self.assertIsNotNone(bezug, "AKZENT_BEZUG fehlt in darstellung.js")
        for modus in ("dunkel", "hell"):
            zeile = re.search(rf"{modus}\s*:\s*\[([^\]]*)\]", bezug.group(1))
            self.assertIsNotNone(zeile, f"AKZENT_BEZUG.{modus} fehlt")
            teile = [h or float(z) for h, z in re.findall(r'"(#[0-9a-fA-F]{6})"|([0-9]*\.?[0-9]+)', zeile.group(1))]
            self.assertEqual(teile, list(AKZENT_BEZUG[modus]), modus)
        for name, soll in (("AKZENT_TOENUNG", AKZENT_TOENUNG), ("AKZENT_ZIEL", AKZENT_ZIEL), ("BEDIEN_ZIEL", BEDIEN_ZIEL)):
            wert = re.search(rf"\b{name}\s*=\s*([0-9.]+)", js)
            self.assertIsNotNone(wert, f"{name} fehlt in darstellung.js")
            self.assertEqual(float(wert.group(1)), soll, name)

    def test_helfer_rechnen_wie_die_nachbildung(self):
        """akzentSchrift und akzentBedien liefern für alle 6 Farben in beiden Modi dieselben Werte wie die Nachbildung (Lauf in node, App-Datei geladen)."""
        programm = """const fs = require("fs"), vm = require("vm"); const quelle = fs.readFileSync(process.argv[1], "utf8"); const aus = {};
          for (const modus of ["dunkel", "hell"]) { const ctx = vm.createContext({});
            vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "${modus}"}; const document = {};` + quelle
              + `\\nthis.r = {s: akzentSchrift, b: typeof akzentBedien === "function" ? akzentBedien : null};`, ctx);
            for (const c of JSON.parse(process.argv[2])) aus[modus + c] = [ctx.r.s(c, modus === "dunkel", "verlauf"), ctx.r.b ? ctx.r.b(c, modus === "dunkel", "verlauf") : null]; }   // Nachbildung rechnet den Verlauf
          console.log(JSON.stringify(aus));"""
        pfad = os.path.join(HIER, "..", "app", "web", "darstellung.js")
        lauf = subprocess.run([NODE, "-e", programm, pfad, json.dumps(list(AKZENTE.values()))], capture_output=True, text=True, encoding="utf-8", check=True)
        gelesen = json.loads(lauf.stdout)
        for name, c in AKZENTE.items():
            for modus, dunkel in (("dunkel", True), ("hell", False)):
                with self.subTest(farbe=name, modus=modus):
                    self.assertEqual(gelesen[modus + c], [akzent_schrift(c, dunkel), akzent_bedien(c, dunkel)])

    def test_schimmer_wie_die_nachbildung(self):
        """schimmerAnteil in darstellung.js liefert für alle 6 Farben in beiden Modi denselben Anteil wie die Nachbildung; darstellung() setzt ihn als --schimmer."""
        programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
          vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"}; const document = {};`
            + fs.readFileSync(process.argv[1], "utf8") + `\\nthis.s = schimmerAnteil;`, ctx);
          const aus = {}; for (const d of [true, false]) for (const c of JSON.parse(process.argv[2])) aus[d + c] = ctx.s(c, d);
          console.log(JSON.stringify(aus));"""
        pfad = os.path.join(HIER, "..", "app", "web", "darstellung.js")
        lauf = subprocess.run([NODE, "-e", programm, pfad, json.dumps(list(AKZENTE.values()))], capture_output=True, text=True, encoding="utf-8", check=True)
        gelesen = json.loads(lauf.stdout)
        for c in AKZENTE.values():
            for d in (True, False):
                with self.subTest(farbe=c, dunkel=d):
                    self.assertEqual(gelesen[f"{'true' if d else 'false'}{c}"], schimmer_anteil(c, d))
        self.assertIn('setProperty("--schimmer", schimmerAnteil(c, dunkel) + "%")', self.js())
        self.assertIn(f"VERLAUF_BEZUG = {{dunkel: {VERLAUF_BEZUG['dunkel']}, hell: {VERLAUF_BEZUG['hell']}}}", self.js())
        self.assertIn(f"VERLAUF_MAX = {{dunkel: {VERLAUF_MAX['dunkel']}, hell: AURORA_MAX}}", self.js())
        self.assertIn(f"AURORA_MAX = {VERLAUF_MAX['hell']}", self.js())

    def test_nur_sechs_akzente_in_der_app(self):
        """AKZENTE in darstellung.js sind genau die 6 Farben (A5b, 25.11.2026), Blau zuerst als Vorgabe."""
        programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
          vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"}; const document = {};`
            + fs.readFileSync(process.argv[1], "utf8") + `\nthis.a = AKZENTE;`, ctx);
          console.log(JSON.stringify(ctx.a));"""
        pfad = os.path.join(HIER, "..", "app", "web", "darstellung.js")
        lauf = subprocess.run([NODE, "-e", programm, pfad], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(list(json.loads(lauf.stdout).items()), list(AKZENTE.items()))

    def test_gespeicherte_farbe_wird_name_oder_blau(self):
        """akzentName: ein Name der 6 bleibt; ein Hex-Wert einer der 6 (Profile speichern Hex) wird deren Name, auch groß geschrieben;
        entfernte Namen, eigene Hex-Werte, Leeres und Namen aus dem Objekt-Prototyp werden still Blau. akzentFarbe liefert dazu den Hex-Wert."""
        eingaben = [*AKZENTE, *ENTFERNT, "#30A14E", "#ff9500", "#123456", "#2c5a93", "#ffffff", "", "toString", "__proto__", None]
        soll = [*AKZENTE, *["blau"] * len(ENTFERNT), "gruen", "orange", "blau", "blau", "blau", "blau", "blau", "blau", "blau"]
        programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
          vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"}; const document = {};`
            + fs.readFileSync(process.argv[1], "utf8") + `\nthis.n = akzentName; this.f = akzentFarbe;`, ctx);
          console.log(JSON.stringify(JSON.parse(process.argv[2]).map(a => [ctx.n(a), ctx.f(a)])));"""
        pfad = os.path.join(HIER, "..", "app", "web", "darstellung.js")
        lauf = subprocess.run([NODE, "-e", programm, pfad, json.dumps(eingaben)], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(lauf.stdout), [[n, AKZENTE[n]] for n in soll])

    def test_app_symbol_erkennbar_bei_jedem_akzent(self):
        """Fund D4: Bei Akzent Weiß war das App-Symbol ein leeres weißes Quadrat (Uhr weiß auf Weiß). symbolFarbe zeichnet die Uhr in der
        Schrift auf dem Akzent (schriftAufFarbe wie bei Knöpfen: dunkel ab Leuchtdichte 0,4); das SVG bleibt gültig (keine doppelten Anführungszeichen). Lauf in node, App-Datei geladen.
        Seit 21.11.2026 (Auftrag): Grund ist die Knopf-Fläche (knopfFarbe), nicht der rohe Akzent; bei Gold (2,38:1) und Cyan (2,55:1) war die weiße Uhr
        kaum zu sehen. Ziel: Uhr gegen Grund mindestens 3:1 bei allen 6 Farben."""
        programm = """const fs = require("fs"), vm = require("vm"); const quelle = fs.readFileSync(process.argv[1], "utf8"); const ctx = vm.createContext({});
          vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"};
            const logo = {}; const document = {querySelector: s => s === ".marke img" ? logo : null}; function Image() {}` + quelle
            + `\\nthis.r = c => { logo.src = ""; symbolFarbe(c); return decodeURIComponent(logo.src.split(",").slice(1).join(",")); };`, ctx);
          const aus = {}; for (const c of JSON.parse(process.argv[2])) aus[c] = ctx.r(c); console.log(JSON.stringify(aus));"""
        pfad = os.path.join(HIER, "..", "app", "web", "darstellung.js")
        lauf = subprocess.run([NODE, "-e", programm, pfad, json.dumps(list(AKZENTE.values()))], capture_output=True, text=True, encoding="utf-8", check=True)
        svg = json.loads(lauf.stdout)
        for name, c in AKZENTE.items():
            with self.subTest(farbe=name):
                self.assertNotIn('""', svg[c], "SVG ungültig")
                farben = [f if len(f) == 7 else "#" + "".join(z * 2 for z in f[1:]) for f in re.findall(r'(?:fill|stroke)="(#[0-9a-fA-F]{3,6})"', svg[c])]
                grund, uhr = farben[0], set(farben[1:]) - {"#000000"}      # erstes Rechteck: Fläche; #000: Rand um sehr helle Flächen
                self.assertEqual(grund, knopf_farbe(c))
                self.assertEqual('stroke="#000"' in svg[c], leuchtdichte(knopf_farbe(c)) > 0.75, "Rand hängt an der Knopf-Fläche, nicht am rohen Akzent")
                self.assertEqual(uhr, {SCHRIFT_DUNKEL if leuchtdichte(c) > SCHRIFT_DUNKEL_AB else "#ffffff"})
                self.assertGreaterEqual(kontrast(uhr.pop(), grund), BEDIEN)

    def test_touch_symbol_nicht_im_startpfad(self):
        """Befund Android-Startzeit (02.12.2026): Das PNG für „Zum Home-Bildschirm“ (Canvas drawImage + toDataURL) blockierte im Android-WebView
        2,1 bis 2,7 s den Start. symbolFarbe erzeugt es nie sofort, sondern erst nach dem ersten Zeichnen und bekannter Plattform; in der
        Android- und der Windows-Hülle gar nicht, im Browser, auf dem Server und beim Fernzugriff auf die Desktop-Fassung weiter (Lauf in node)."""
        programm = """const fs = require("fs"), vm = require("vm"); const quelle = fs.readFileSync(process.argv[1], "utf8");
          const aus = {};
          (async () => { for (const [plattform, fern] of JSON.parse(process.argv[2])) {
            const ctx = vm.createContext({});
            vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"};
              let PLATTFORM = "server", FERN = false; const NACH_ZEICHNEN_MS = 1500; const timer = []; const setTimeout = f => timer.push(f);
              let plattformGemeldet, ersteSeiteGezeichnet; const PLATTFORM_DA = new Promise(ok => { plattformGemeldet = ok; });
              const ERSTE_SEITE = new Promise(ok => { ersteSeiteGezeichnet = ok; });
              const logo = {}, ap = {href: "icon-180.png"}; let bilder = 0;
              const document = {querySelector: s => s === ".marke img" ? logo : s === "link[rel=apple-touch-icon]" ? ap : null,
                createElement: () => ({getContext: () => ({drawImage() {}}), toDataURL: () => "data:image/png;base64,AA"})};
              function Image() { bilder++; setTimeout(() => this.onload()); }` + quelle
              + `\\nthis.t = {symbolFarbe, ap, timer, setze: (p, f) => { PLATTFORM = p; FERN = f; plattformGemeldet(); ersteSeiteGezeichnet(); }, bilder: () => bilder};`, ctx);
            const t = ctx.t; t.symbolFarbe("#007aff"); const sofort = t.bilder();
            t.setze(plattform, fern); await new Promise(r => setImmediate(r));
            while (t.timer.length) t.timer.shift()();
            aus[plattform + (fern ? "-fern" : "")] = [sofort, t.ap.href.startsWith("data:image/png")];
          } console.log(JSON.stringify(aus)); })();"""
        pfad = os.path.join(HIER, "..", "app", "web", "darstellung.js")
        faelle = [["android", False], ["desktop", False], ["desktop", True], ["browser", False], ["server", False]]
        lauf = subprocess.run([NODE, "-e", programm, pfad, json.dumps(faelle)], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(lauf.stdout), {"android": [0, False], "desktop": [0, False], "desktop-fern": [0, True],
                                                   "browser": [0, True], "server": [0, True]})
        self.assertIn('versionZeigen(); }).finally(() => plattformGemeldet());', lesen("anlauf.js"),
                        "anlauf.js meldet die Plattform nach api/version auch im Fehlerfall, sonst entsteht nie ein Touch-Symbol")


class DatenfarbenImCss(unittest.TestCase):
    """Die Farben der Arten und das Feldrand-Grau im CSS sind die aus design.md 2.1 (nachgestellt, damit sie 3:1 erreichen)."""

    @staticmethod
    def hell(css: str, var: str) -> str:
        """Wert einer Variablen im ersten Block (hell, an :root): erste Stelle im gesamten CSS."""
        wert = re.search(rf"{re.escape(var)}:\s*(#[0-9a-fA-F]{{6}})", css)
        assert wert, f"{var} fehlt im CSS"
        return wert.group(1).lower()

    def test_nachgestellte_datenfarben_hell(self):
        """--c-kd, --c-frei und --c-fam stehen im hellen Satz mit den nachgestellten Werten (heute #8a919d, #2a9d8f, #e8a400: unter 3:1)."""
        css = lesen("style.css")
        self.assertEqual(self.hell(css, "--c-kd"), "#828894")
        self.assertEqual(self.hell(css, "--c-frei"), "#26968a")
        self.assertEqual(self.hell(css, "--c-fam"), "#b07d00")

    def test_feldrand_hell_3_zu_1(self):
        """F-E1: --feld-rand hell (rgba(60,60,67,.6)) hat auf dem Grund mindestens 3:1; dunkel rgba(255,255,255,.4) auf dem dunklen Grund ebenso."""
        css = lesen("style.css")
        self.assertIn("--feld-rand:rgba(60,60,67,.6)", css)
        self.assertIn("--feld-rand:rgba(255,255,255,.4)", css)
        self.assertGreaterEqual(kontrast(farbmix("#f2f3f7", "#3c3c43", 0.6), "#f2f3f7"), BEDIEN)
        self.assertGreaterEqual(kontrast(farbmix("#050608", "#ffffff", 0.4), "#050608"), BEDIEN)


@unittest.skipUnless(NODE, "node fehlt")
class HintergruendeKontrast(unittest.TestCase):
    """Hintergründe (26.11.2026, drei Charaktere seit 29.11.2026): Verlauf und Uni rechnen in der Hülle des Verlaufs (AKZENT_BEZUG, schimmerAnteil).
    Aurora hat eigene, kräftigere Anteile (--aurora für den Akzent, --aurora-2 für den Nachbarton, --aurora-3 für die Gegenfarbe) und eine eigene
    ungünstigste Fläche: Die Flecken überlappen nie, also ist die ungünstigste Stelle der stärkere Fleck allein (Aufbau der Flecken, Verlauf an
    Stützstellen und Gegenfarbe: tests/test_hintergrund_2911.py); --acc-fg und --acc-ui rechnet darstellung.js gegen diese Fläche. Geprüft je Hintergrund,
    6 Akzente, hell und dunkel, Glas an und aus, mit den Werten der App (Node)."""

    TX3 = {"dunkel": "#a0a5af", "hell": "#4f5462"}   # --tx-3: Achsen der Gleitzeit-Karte und Legende (auf der Karte), Fußzeile (auf dem Grund)

    @staticmethod
    @lru_cache(maxsize=None)
    def app() -> dict:
        """Je Modus und Akzent die Werte aus darstellung.js: Nachbarton, Anteile (Verlauf, Aurora, Nachbar) und --acc-fg/--acc-ui je Hintergrund."""
        programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
          vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"}; const document = {};`
            + fs.readFileSync(process.argv[1], "utf8") + `\nObject.assign(this, {akzentNachbar, akzentGegen, nachbarAnteil, auroraAnteil, schimmerAnteil, akzentSchrift, akzentBedien});`, ctx);
          const aus = {}; for (const d of [true, false]) for (const c of JSON.parse(process.argv[2])) aus[d + c] = {n: ctx.akzentNachbar(c), s: ctx.schimmerAnteil(c, d),
            a: ctx.auroraAnteil(c, d), a2: ctx.nachbarAnteil(c, d), g: ctx.akzentGegen(c), a3: ctx.nachbarAnteil(c, d, ctx.akzentGegen(c)), fg: Object.fromEntries(["verlauf", "aurora", "uni"].map(h => [h, [ctx.akzentSchrift(c, d, h), ctx.akzentBedien(c, d, h)]]))};
          console.log(JSON.stringify(aus));"""
        pfad = os.path.join(HIER, "..", "app", "web", "darstellung.js")
        lauf = subprocess.run([NODE, "-e", programm, pfad, json.dumps(list(AKZENTE.values()))], capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(lauf.stdout)

    def wert(self, c: str, dunkel: bool) -> dict:
        """Werte der App für Akzent c im Modus."""
        return self.app()[f"{'true' if dunkel else 'false'}{c}"]

    def test_aurora_kraeftiger_als_verlauf(self):
        """Mindeststärke (Wunsch „kräftiger“ 26.11.2026): Dunkel ist der Akzent-Fleck kräftiger als der Verlauf (mehr als --schimmer) und beide Flecken
        zusammen mindestens AURORA_MINDEST mal so stark wie der Verlauf. Hell ist der Verlauf seit H1 Runde 2 (29.11.2026) so kräftig wie der
        Akzent-Fleck (beide an der Grenze --tx-3 auf dem Grund); Aurora unterscheidet dort die Form (drei Flecken), nicht die Stärke: Fleck nicht schwächer."""
        for c in AKZENTE.values():
            for dunkel in (True, False):
                w = self.wert(c, dunkel)
                with self.subTest(farbe=c, dunkel=dunkel, werte=(w["s"], w["a"], w["a2"])):
                    if dunkel:
                        self.assertGreater(w["a"], w["s"])
                        self.assertGreaterEqual(w["a"] + w["a2"], AURORA_MINDEST * w["s"])
                    else:
                        self.assertGreaterEqual(w["a"], w["s"])

    def test_verlauf_und_uni_unveraendert(self):
        """--acc-fg und --acc-ui für Verlauf und Uni sind die bisherigen Werte (Nachbildung des Verlaufs), Aurora rechnet eigene."""
        for c in AKZENTE.values():
            for dunkel in (True, False):
                w = self.wert(c, dunkel)
                with self.subTest(farbe=c, dunkel=dunkel):
                    for h in ("verlauf", "uni"):
                        self.assertEqual(w["fg"][h], [akzent_schrift(c, dunkel), akzent_bedien(c, dunkel)])

    # --acc-ui je Akzent, Modus und Hintergrund (Aurora, Verlauf, Uni): Stand vor dem Fund Graphit hell (16.12.2026), nur Graphit hell dunkler
    BEDIEN_STAND = {
        ("blau", True): ("#5caaff", "#4da2ff", "#4da2ff"), ("blau", False): ("#0068d9",) * 3,
        ("gruen", True): ("#68ba7e", "#62b878", "#62b878"), ("gruen", False): ("#267f3e",) * 3,
        ("orange", True): ("#ff9500",) * 3, ("orange", False): ("#a35f00",) * 3,
        ("rot", True): ("#ff7c74", "#ff766e", "#ff766e"), ("rot", False): ("#c92f26",) * 3,
        ("violett", True): ("#cc90ea", "#c786e8", "#c786e8"), ("violett", False): ("#9a48c3",) * 3,
        ("graphit", True): ("#adadb0", "#a6a6aa", "#a6a6aa"), ("graphit", False): ("#6d6d71",) * 3,
    }

    def test_bedien_3_zu_1_auf_dem_grund(self):
        """Fokusring (--acc-ui) direkt auf dem Seitengrund: 3:1 gegen den Grund an der stärksten Akzent-Stelle (Aurora: --aurora, sonst --schimmer),
        wie kontrast.py den schlechtesten Punkt nimmt. Fund 16.12.2026: Graphit hell 2,98."""
        for akzent, c in AKZENTE.items():
            for dunkel in (True, False):
                w = self.wert(c, dunkel)
                for h in ("aurora", "verlauf"):
                    grund = farbmix(AKZENT_BEZUG["dunkel" if dunkel else "hell"][0], c, (w["a"] if h == "aurora" else w["s"]) / 100)
                    with self.subTest(farbe=akzent, dunkel=dunkel, hintergrund=h):
                        self.assertGreaterEqual(kontrast(w["fg"][h][1], grund), BEDIEN)

    def test_bedien_sonst_unveraendert(self):
        """Gegenprobe: Die Korrektur für Graphit hell ändert keinen anderen Akzent und keinen anderen Modus (Dunkel-Referenzen bleiben gleich)."""
        for (akzent, dunkel), stand in self.BEDIEN_STAND.items():
            w = self.wert(AKZENTE[akzent], dunkel)
            with self.subTest(farbe=akzent, dunkel=dunkel):
                self.assertEqual(tuple(w["fg"][h][1] for h in ("aurora", "verlauf", "uni")), stand)

    def pruefe_karte(self, glas_an: bool):
        """Jeder Fleck von Aurora (und der Grund von Uni) an seiner stärksten Stelle, darauf die Karte (Glas an: durchscheinend, aus: --card-fest):
        --acc-fg 4,5:1 auf der getönten Fläche, --acc-ui 3:1, --tx-2 und --tx-3 4,5:1 auf der Karte, --tx-3 auch auf dem Grund (Fußzeile)."""
        for name in ("aurora", "uni"):
            for akzent, c in AKZENTE.items():
                for dunkel in (True, False):
                    modus = "dunkel" if dunkel else "hell"
                    grund, glas, text2 = AKZENT_BEZUG[modus]
                    w = self.wert(c, dunkel)
                    schrift, bedien = w["fg"][name]
                    flecken = ([farbmix(grund, w["n"], w["a2"] / 100), farbmix(grund, w["g"], w["a3"] / 100), farbmix(grund, c, w["a"] / 100)]
                               if name == "aurora" else [grund])
                    for flaeche in flecken:
                        karte_ = farbmix(flaeche, "#ffffff", glas) if glas_an else KARTE_FEST[modus]
                        neutral = farbmix(karte_, text2, AKZENT_TOENUNG)
                        getoent = farbmix(neutral, c, AKZENT_TOENUNG)
                        with self.subTest(hintergrund=name, farbe=akzent, modus=modus, glas=glas_an, flaeche=flaeche):
                            for f in (neutral, getoent):
                                self.assertGreaterEqual(kontrast(schrift, f), TEXT)
                                self.assertGreaterEqual(kontrast(bedien, f), BEDIEN)
                            self.assertGreaterEqual(kontrast(text2, karte_), TEXT)
                            self.assertGreaterEqual(kontrast(self.TX3[modus], karte_), TEXT)
                            self.assertGreaterEqual(kontrast(self.TX3[modus], flaeche), TEXT)

    def test_kontrast_auf_der_ungunstigsten_stelle(self):
        """Glas an: die Karte lässt den Hintergrund durchscheinen."""
        self.pruefe_karte(glas_an=True)

    def test_kontrast_mit_glas_aus(self):
        """Glas aus (Schalter Glaseffekt oder schwaches Gerät): die Karte ist deckend (--card-fest), der Hintergrund liegt nur noch daneben."""
        css = lesen("grundlage.css")
        fest = {"#" + "".join(z * 2 for z in w[1:]) if len(w) == 4 else w for w in re.findall(r"--card-fest:(#[0-9a-f]{3,6});", css)}
        self.assertLessEqual(set(KARTE_FEST.values()), fest)
        self.assertIn(":root[data-glas=aus]{--card:var(--card-fest)!important", css)
        self.pruefe_karte(glas_an=False)

    def test_messung_kennt_aurora(self):
        """Die Design-Prüfung misst gegen --bg-schlimm: Unter Aurora nimmt es den Anteil des Akzent-Flecks (--schlimm-anteil), in beiden
        Farbsätzen (hell und dunkel; „Automatisch“ nutzt seit Plan 09.12.2026 D7 den Dunkel-Satz über data-theme)."""
        css = re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", lesen("grundlage.css"), flags=re.S))
        schlimm = re.findall(r"--bg-schlimm:([^;}]*)", css)
        self.assertEqual(len(schlimm), 2)
        for w in schlimm:
            self.assertIn("var(--schlimm-anteil,var(--schimmer))", w)
        self.assertIn("--bg-img:var(--bg-aurora);--schlimm-anteil:var(--aurora);", css)   # Aurora ab Werk (03.12.2026)
        self.assertIn(":root[data-hintergrund=verlauf]{--bg-img:var(--bg-verlauf);--schlimm-anteil:var(--schimmer)}", css)

    def test_vorschau_auch_im_hell_verstaerkt(self):
        """Die Vorschau-Kacheln sind im Hell so blass wie der Grund; ohne Verstärkung (--probe-hebung) sähen alle drei gleich aus."""
        wurzel = re.search(r":root\{color-scheme:light;--probe-hebung:([^;]*);", lesen("grundlage.css"))
        self.assertTrue(wurzel)
        self.assertNotEqual(wurzel.group(1), "none")
        self.assertIn("saturate(", wurzel.group(1))

    def test_vorgaben_vor_dem_ersten_zeichnen(self):
        """Nachbarton und die Aurora-Anteile haben in :root eine Vorgabe: vor dem ersten darstellung() ist Aurora gültig, nicht leer."""
        wurzel = re.search(r":root\{color-scheme:light;(.*?)\}", re.sub(r"/\*.*?\*/", "", lesen("grundlage.css"), flags=re.S), re.S).group(1)
        self.assertIn("--acc-2:var(--acc);", wurzel)
        self.assertIn("--aurora:", wurzel)
        self.assertIn("--aurora-2:0%;", wurzel)

    def test_nachbar_nicht_weiter_als_der_akzent(self):
        """Der Fleck im Nachbarton verschiebt den Grund nicht weiter (dunkel heller, hell dunkler) als der Akzent-Fleck."""
        for c in AKZENTE.values():
            for dunkel in (True, False):
                grund = AKZENT_BEZUG["dunkel" if dunkel else "hell"][0]
                w = self.wert(c, dunkel)
                grenze, wert = leuchtdichte(farbmix(grund, c, w["a"] / 100)), leuchtdichte(farbmix(grund, w["n"], w["a2"] / 100))
                with self.subTest(farbe=c, dunkel=dunkel):
                    self.assertRegex(w["n"], r"^#[0-9a-f]{6}$")
                    self.assertTrue(wert <= grenze if dunkel else wert >= grenze, w)


def schrift_auf_farbe(c: str) -> str:
    """--acc-t (schriftAufFarbe in darstellung.js): dunkle Schrift auf hellen Farben, sonst Weiß."""
    return SCHRIFT_DUNKEL if leuchtdichte(c) > SCHRIFT_DUNKEL_AB else "#ffffff"


def ohne_leerraum(datei: str) -> str:
    """Stil aus datei ohne Kommentare und Leerraum."""
    return re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", lesen(datei), flags=re.S))


class AkzentFuellpaar(unittest.TestCase):
    """D8 (Plan 09.12.2026): je Akzent zwei geprüfte Paare. Füllung --acc-k mit Schrift --acc-t (Knopf, Schalter, aktive Pille) und Zeichenfarbe
    --acc-fg/--acc-ui (Text, Linien, Rahmen). Schalter, Pille und Knopf nehmen dieselbe Füllung, Orange trägt dunkle Schrift."""

    def test_fuellung_mit_schrift_4_5_zu_1(self):
        """Füllung und Schrift darauf haben bei jedem Akzent mindestens 4,5:1 (auch der Knopf des Schalters auf der Bahn)."""
        for name, c in AKZENTE.items():
            with self.subTest(akzent=name):
                self.assertGreaterEqual(kontrast(knopf_farbe(c), schrift_auf_farbe(c)), TEXT)

    def test_orange_mit_dunkler_schrift(self):
        """Orange ist zu hell für weiße Schrift (2,2:1): Füllung bleibt leuchtend, Schrift und Schalterknopf dunkel."""
        self.assertEqual(schrift_auf_farbe(AKZENTE["orange"]), SCHRIFT_DUNKEL)
        self.assertLess(kontrast(AKZENTE["orange"], "#ffffff"), TEXT)

    def test_schalter_nimmt_die_fuellung(self):
        """Eingeschalteter Schalter: Bahn in --acc-k, Knopf in --acc-t, wie Hauptknopf und aktive Pille (vorher Bahn in --acc-ui, bei Orange braun);
        Innenrand in --acc-ui, damit die Bahn 3:1 zur Fläche hält (WCAG 1.4.11)."""
        css = ohne_leerraum("grundlage.css")
        self.assertRegex(css, r"\.zeile>input\[type=checkbox\]:checked(,\.demo-schalter)?\{background:var\(--acc-k\);box-shadow:inset0002pxvar\(--acc-ui\)\}")
        self.assertRegex(css, r"\.zeile>input\[type=checkbox\]:checked::after(,\.demo-schalter::after)?\{transform:translateX\(20px\);background:var\(--acc-t\)\}")

    def test_pille_nimmt_die_fuellung(self):
        """Aktive Pille (Arbeitstage, Vorschau „Aktiv“): Fläche --acc-k, Schrift --acc-t; die gewählte Pille der Arbeitstage behält den Rand in
        --acc-ui (3:1 zur Karte, Orange als Fläche nur 2,2:1)."""
        css = ohne_leerraum("seiten/einstellungen.css")
        self.assertIn(".tage-wahllabel:has(input:checked){border-color:var(--acc-ui)}", ohne_leerraum("seiten/einstellungen.css"))
        grund = ohne_leerraum("grundlage.css")
        self.assertIn(".tage-wahllabel:has(input:checked){border-color:var(--acc-k);color:var(--acc-t)}", grund)
        # Fläche aus der gemeinsamen Füllregel der Akzent-Flächen (N4: die eigene, gleich starke Angabe davor war überdeckt)
        self.assertRegex(grund, r"(?:^|})[^{}]*,\.tage-wahllabel:has\(input:checked\),[^{}]*\{background:var\(--acc-k,var\(--acc\)\)\}")
        self.assertRegex(css, r"\.demo-chip\{[^}]*background:var\(--acc-k\);[^}]*color:var\(--acc-t\)")

    def test_vorschau_zeigt_schalter(self):
        """Die Vorschau in „Aussehen“ zeigt den Schalter mit (Darstellung, nicht bedienbar)."""
        self.assertIn('class="demo-schalter" aria-hidden="true"', lesen("seiten/einstellungen_aussehen.js"))


if __name__ == "__main__":
    unittest.main()
