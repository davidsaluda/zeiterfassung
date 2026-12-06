# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag „Hintergründe klar unterscheidbar“ (29.11.2026, H1), unabhängig von tests/test_hintergrund_2911.py.

Geprüft wird mit eigener Nachrechnung (colorsys statt der Formel aus darstellung.js, CIE-Lab für die Sichtbarkeit), gegen die echten Werte in
grundlage.css statt fest eingetragener Farben. Datums-Grenzfälle (Jahreswechsel, Schaltjahr, Feiertage, Teilzeit, Mitternacht) betrifft der
Auftrag nicht: er ändert nur Farben, keine Zählregeln und keine Routen."""
import colorsys
import json
import math
import os
import re
import subprocess
import sys
import unittest
from functools import lru_cache

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_akzentfarben import AKZENT_BEZUG, AKZENTE, NODE, farbmix  # noqa: E402
from webtext import lesen  # noqa: E402

DARSTELLUNG = os.path.join(HIER, "..", "app", "web", "darstellung.js")
NAMEN = ("verlauf", "aurora", "uni")
SICHTBAR = 5.0   # CIE76-Abstand zum Uni-Grund, ab dem ein Farbton auf einen Blick auffällt (2,3 ist gerade eben merklich)
SICHTBAR_HELL_STAERKSTE = 12.0   # Hell (Auftrag 29.11.2026, H1 Runde 2): CIE76 an der stärksten Stelle von Verlauf und Aurora mindestens
SICHTBAR_HELL_MITTEL = 6.0       # ... und im Mittel über den ganzen Bildschirm mindestens (auch am PC auf einen Blick, nicht nur in einer Ecke)
BILDSCHIRME = ((1280, 800), (375, 812))   # PC und Handy; die Flecken liegen in % und vh, also zählt vor allem das Seitenverhältnis
RASTER = 40                      # Messpunkte je Richtung für das Mittel
GRUND_UNTEN = 0.7               # Lage von --bg-unten im grauen Grundverlauf (Anteil der Seitenhöhe)
VERLAUF_MINDEST = 8.0           # Verlauf (05.12.2026): CIE76 oben links zu unten rechts im ersten Bildschirm mindestens, je Akzent, Hell und Dunkel
                                 # (über SICHTBAR; knappster Fall Graphit hell bei 1/0,7 Bildschirmen mit 8,5, vorher 2 bis 4, die anderen ab 20)
SEITEN_LAENGEN = (1, 1 / GRUND_UNTEN, 3)  # Seitenhöhe in Bildschirmen: kurz, ungünstigste (--bg-unten bei 70 % liegt genau am Bildschirmrand), lang
KANTE_HOECHSTENS = 2.3          # CIE76 zwischen zwei Punkten im Abstand KANTE_SCHRITT höchstens (2,3 gerade eben merklich; Rundung auf ganze Kanäle schon bis 1)
KANTE_SCHRITT = 4                # px
PROBE = (48, 28)                 # Vorschau-Kachel .hg-probe in px
PROBEN = ["#ff0000", "#00ff00", "#0000ff", "#123456", "#fedcba", "#808080", "#000000", "#ffffff"]


def css_flach() -> str:
    """grundlage.css ohne Kommentare und Leerraum."""
    return re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", lesen("grundlage.css"), flags=re.S))


def satz(anfang: str) -> str:
    """Inhalt des ersten Regelblocks, dessen Auswahl mit anfang beginnt (bis zur ersten schließenden Klammer)."""
    flach = css_flach()
    i = flach.index(anfang)
    return flach[i:flach.index("}", i)]


def variable(block: str, name: str) -> str:
    """Wert der CSS-Variablen name im Block."""
    treffer = re.search(rf"{re.escape(name)}:([^;}}]*)", block)
    assert treffer, f"{name} fehlt"
    return treffer.group(1)


@lru_cache(maxsize=None)
def js(ausdruck: str):
    """Wertet ausdruck (JSON-Ergebnis) im Umfeld von darstellung.js aus."""
    programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
      vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"}; const document = {};`
        + fs.readFileSync(process.argv[1], "utf8") + `\\nthis.__aus = JSON.stringify(${process.argv[2]});`, ctx); console.log(ctx.__aus);"""
    lauf = subprocess.run([NODE, "-e", programm, DARSTELLUNG, ausdruck], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(lauf.stdout)


def rgb(c: str) -> tuple:
    """#rrggbb als Kanäle 0..255."""
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def gedreht(c: str, grad: float) -> tuple:
    """Eigene Nachrechnung: Farbton (HLS, colorsys) um grad gedreht, Kanäle 0..255."""
    h, l, s = colorsys.rgb_to_hls(*(x / 255 for x in rgb(c)))
    return tuple(round(x * 255) for x in colorsys.hls_to_rgb((h + grad / 360) % 1, l, s))


def lab(c: str) -> tuple:
    """CIE-Lab (D65) einer #rrggbb-Farbe."""
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in (v / 255 for v in rgb(c))]
    x = (0.4124 * lin[0] + 0.3576 * lin[1] + 0.1805 * lin[2]) / 0.95047
    y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    z = (0.0193 * lin[0] + 0.1192 * lin[1] + 0.9505 * lin[2]) / 1.08883
    f = [t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116 for t in (x, y, z)]
    return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


def abstand(a: str, b: str) -> float:
    """CIE76-Farbabstand."""
    return sum((p - q) ** 2 for p, q in zip(lab(a), lab(b))) ** 0.5


@unittest.skipUnless(NODE, "node fehlt")
class Gegenfarbe(unittest.TestCase):
    """akzentGegen und akzentNachbar gegen eine unabhängige Nachrechnung mit colorsys."""

    def test_gegenfarbe_wie_colorsys(self):
        """Gegenfarbe = Farbton um 180 Grad gedreht, je Kanal höchstens 1 daneben, für die Akzente und reine Probefarben."""
        farben = list(AKZENTE.values()) + PROBEN
        aus = js(f"{json.dumps(farben)}.map(c => akzentGegen(c))")
        for c, g in zip(farben, aus):
            with self.subTest(farbe=c, gegen=g):
                self.assertTrue(all(abs(a - b) <= 1 for a, b in zip(rgb(g), gedreht(c, 180))))

    def test_rot_wird_cyan(self):
        """Reines Rot hat die Gegenfarbe reines Cyan."""
        self.assertEqual(js('akzentGegen("#ff0000")'), "#00ffff")

    def test_grau_schwarz_weiss_bleiben(self):
        """Ohne Farbton (Grau, Schwarz, Weiß) bleibt die Gegenfarbe die Farbe selbst."""
        for c in ("#808080", "#000000", "#ffffff"):
            with self.subTest(farbe=c):
                self.assertEqual(js(f'akzentGegen("{c}")'), c)

    def test_zweimal_gegen_ist_wieder_der_akzent(self):
        """Zweimal um 180 Grad gedreht ergibt wieder den Akzent (Rundung höchstens 2 je Kanal)."""
        for c in AKZENTE.values():
            zurueck = js(f'akzentGegen(akzentGegen("{c}"))')
            with self.subTest(farbe=c, zurueck=zurueck):
                self.assertTrue(all(abs(a - b) <= 2 for a, b in zip(rgb(zurueck), rgb(c))))

    def test_nachbarton_ab_werk_unveraendert_40_grad(self):
        """Der neue Parameter drehung ändert den Nachbarton ab Werk nicht: weiterhin 40 Grad."""
        for c in AKZENTE.values():
            n = js(f'akzentNachbar("{c}")')
            with self.subTest(farbe=c, nachbar=n):
                self.assertTrue(all(abs(a - b) <= 1 for a, b in zip(rgb(n), gedreht(c, 40))))


@unittest.skipUnless(NODE, "node fehlt")
class Anteile(unittest.TestCase):
    """Die neuen Anteile bleiben in ihren Grenzen."""

    def test_anteile_ganzzahlig_und_begrenzt(self):
        """--schimmer-2 0..VERLAUF_MAX je Modus, --aurora-2/-3 0..AURORA_MAX, ganze Prozent, für alle Akzente in Hell und Dunkel."""
        aus = js(f"""[true, false].flatMap(d => {json.dumps(list(AKZENTE.values()))}.map(c => [c, d,
          nachbarAnteil(c, d, akzentNachbar(c), schimmerAnteil(c, d), VERLAUF_MAX[d ? "dunkel" : "hell"]), nachbarAnteil(c, d), nachbarAnteil(c, d, akzentGegen(c)),
          VERLAUF_MAX[d ? "dunkel" : "hell"], AURORA_MAX]))""")
        for c, d, s2, a2, a3, smax, amax in aus:
            with self.subTest(farbe=c, dunkel=d):
                for wert, grenze in ((s2, smax), (a2, amax), (a3, amax)):
                    self.assertIsInstance(wert, int)
                    self.assertTrue(0 <= wert <= grenze, (wert, grenze))


class BezugWieCss(unittest.TestCase):
    """Die Kontrast-Rechnung nimmt dieselben Farben wie grundlage.css."""

    def test_bezugsgrund_ist_die_ungünstigste_grundfarbe(self):
        """Hell rechnet die App mit --bg-unten (dunkelste Grundfarbe), dunkel mit --bg-oben (hellste); --bg-schlimm nimmt dieselbe."""
        hell, dunkel = satz(":root{color-scheme:light;"), satz("@mediascreen{:root[data-theme=dark]{")
        self.assertEqual(variable(hell, "--bg-unten"), AKZENT_BEZUG["hell"][0])
        self.assertEqual(variable(dunkel, "--bg-oben"), AKZENT_BEZUG["dunkel"][0])
        self.assertIn("var(--bg-unten)", variable(hell, "--bg-schlimm"))
        self.assertIn("var(--bg-oben)", variable(dunkel, "--bg-schlimm"))

    def test_tx3_der_teamtests_wie_css(self):
        """Die in test_hintergrund_2911 fest eingetragene --tx-3 stimmt mit grundlage.css überein (sonst prüft der Kontrast-Test die falsche Schrift)."""
        from test_hintergrund_2911 import TX3
        self.assertEqual(variable(satz(":root{color-scheme:light;"), "--tx-3"), TX3["hell"])
        self.assertEqual(variable(satz("@mediascreen{:root[data-theme=dark]{"), "--tx-3"), TX3["dunkel"])


class Aufbau(unittest.TestCase):
    """Aufbau der Hintergründe in grundlage.css, unabhängig nachgemessen."""

    def test_dunkel_saetze_ueberschreiben_keinen_hintergrund(self):
        """Beide Dunkel-Sätze setzen keinen eigenen --bg-verlauf, --bg-aurora oder --bg-uni (ein Wert für alle Modi)."""
        for anfang in ("@mediascreen{:root[data-theme=dark]{", "@mediascreenand(prefers-color-scheme:dark){"):
            block = satz(anfang)
            for name in NAMEN:
                with self.subTest(satz=anfang, hintergrund=name):
                    self.assertNotIn(f"--bg-{name}:", block)

    def test_uni_auswahl_bringt_keinen_akzent(self):
        """Die Regel für data-hintergrund=uni setzt nur --bg-img auf --bg-uni, ohne Akzent; die Messung nimmt den Verlaufs-Anteil statt des Aurora-Flecks
        der Vorgabe (03.12.2026)."""
        regel = satz(":root[data-hintergrund=uni]{")
        self.assertEqual(regel.rstrip(";"), ":root[data-hintergrund=uni]{--bg-img:var(--bg-uni);--schlimm-anteil:var(--schimmer)")

    def test_vorschau_je_hintergrund(self):
        """Jede Vorschau-Kachel (.hg-probe) zeigt genau ihren Hintergrund; ab Werk Verlauf."""
        flach = css_flach()
        self.assertIn("background-image:var(--bg-verlauf)", satz(".hg-probe{"))
        for name in ("aurora", "uni"):
            with self.subTest(hintergrund=name):
                self.assertIn(f".hg-probe[data-hg={name}]{{background-image:var(--bg-{name})}}", flach)

    def test_jeder_name_der_app_hat_einen_wert(self):
        """Jeder Hintergrund aus HINTERGRUENDE (darstellung.js) hat in grundlage.css einen Wert --bg-<name>."""
        namen = re.findall(r"(\w+):\s*\"[^\"]+\"", re.search(r"const HINTERGRUENDE = \{([^}]*)\}", lesen("darstellung.js")).group(1))
        self.assertEqual(tuple(namen), NAMEN)
        for name in namen:
            with self.subTest(hintergrund=name):
                self.assertIn(f"--bg-{name}:", css_flach())

    def test_druck_ohne_hintergrund(self):
        """Beim Drucken bleibt der Hintergrund aus (--bg-img:none)."""
        self.assertIn("--bg-img:none!important", css_flach())

    def test_aurora_flecken_trennen_auch_auf_kurzer_seite(self):
        """Die Flecken überlappen weder auf einer genau bildschirmhohen Seite (body min-height 100vh) noch auf einer langen: min() wählt dort
        die %-Lage, hier die vh-Lage. Eigene Nachrechnung in vh je Seitenhöhe."""
        self.assertIn("min-height:100vh", satz("body[data-design]{"))
        flecken = aurora_flecken()
        self.assertEqual(len(flecken), 3)
        for hoehe in (100, 130, 300):
            bereiche = []
            for rx, ry, x, yvh, yproz, ende in flecken:
                y = min(yvh, yproz * hoehe / 100)
                bereiche.append(((x - rx * ende / 100, x + rx * ende / 100), (y - ry * ende / 100, y + ry * ende / 100)))
            for i, (ax, ay) in enumerate(bereiche):
                for bx, by in bereiche[i + 1:]:
                    with self.subTest(hoehe=hoehe, a=(ax, ay), b=(bx, by)):
                        self.assertTrue(ax[1] <= bx[0] or bx[1] <= ax[0] or ay[1] <= by[0] or by[1] <= ay[0])


@unittest.skipUnless(NODE, "node fehlt")
class Unterscheidbar(unittest.TestCase):
    """Kern des Auftrags: Verlauf und Aurora heben sich sichtbar vom einfarbigen Uni ab, für jede Farbe, Hell und Dunkel."""

    def test_farbe_hebt_sich_von_uni_ab(self):
        """An der stärksten Stelle (Verlauf: Akzent oben, Aurora: jeder Fleck) liegt die Farbe mindestens SICHTBAR (CIE76) vom Uni-Grund
        (--bg) entfernt. Gemischt wird auf --bg selbst, damit nur der Farbton zählt, nicht der graue Grundverlauf."""
        aus = js(f"""[true, false].flatMap(d => {json.dumps(list(AKZENTE.items()))}.map(([n, c]) => [n, d, [
          [c, schimmerAnteil(c, d)], [c, auroraAnteil(c, d)], [akzentNachbar(c), nachbarAnteil(c, d)], [akzentGegen(c), nachbarAnteil(c, d, akzentGegen(c))]]]))""")
        for name, dunkel, stellen in aus:
            grund = variable(satz("@mediascreen{:root[data-theme=dark]{" if dunkel else ":root{color-scheme:light;"), "--bg")
            for stelle, (ton, anteil) in zip(("verlauf", "aurora-akzent", "aurora-nachbar", "aurora-gegen"), stellen):
                with self.subTest(farbe=name, dunkel=dunkel, stelle=stelle, anteil=anteil):
                    self.assertGreaterEqual(abstand(grund, farbmix(grund, ton, anteil / 100)), SICHTBAR)


def kanaele(c: str) -> list:
    """#rrggbb als Liste von Kanälen (Gleitkomma)."""
    return [float(x) for x in rgb(c)]


def hex_aus(kanal: list) -> str:
    """Kanäle 0..255 (gerundet, begrenzt) als #rrggbb."""
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in kanal)


def verlauf_stopps() -> list:
    """Stopps des schrägen Verlaufs (erste Schicht von --bg-verlauf): (Farb-Variable oder None für transparent, Anteils-Variable oder None,
    Lage oder None). Lage: (vw, vh, %) aus min(calc(<vw>vw+<vh>vh),<%>%), ohne Angabe wie CSS erster Stopp 0 %, letzter 100 %."""
    schicht = re.search(r"--bg-verlauf:linear-gradient\([0-9.]+deg,(.*?)\),linear-gradient\(180deg", css_flach()).group(1)
    form = re.compile(r"(?:color-mix\(insrgb,var\((--[a-z0-9-]+)\)var\((--[a-z0-9-]+)\),transparent\)|transparent)"
                      r"(?:min\(calc\(([0-9.]+)vw\+([0-9.]+)vh\),([0-9.]+)%\))?(?:,|$)")
    return [(f, a, tuple(map(float, (vw, vh, p))) if p else None) for f, a, vw, vh, p in form.findall(schicht)]


def verlauf_schicht(x: float, y: float, b: float, seite: float, bildschirm: float, winkel: float, stopps: list) -> tuple:
    """Farbe und Deckung des schrägen Verlaufs an (x, y) nach CSS (Winkel 0 = nach oben, Verlaufslinie über die Ecken, Mischung vormultipliziert)
    auf einer Seite b x seite, Bildschirm b x bildschirm (für vw/vh). stopps: (Farbe, Deckung 0..1, Lage oder None) wie verlauf_stopps."""
    w = math.radians(winkel)
    laenge = abs(b * math.sin(w)) + abs(seite * math.cos(w))
    t = ((x - b / 2) * math.sin(w) - (y - seite / 2) * math.cos(w)) + laenge / 2
    lagen = [(0.0 if i == 0 else laenge) if lage is None else min(lage[0] * b / 100 + lage[1] * bildschirm / 100, lage[2] * laenge / 100)
             for i, (_, _, lage) in enumerate(stopps)]
    if t <= lagen[0]:
        teil, (a, e) = 0.0, (stopps[0], stopps[0])
    elif t >= lagen[-1]:
        teil, (a, e) = 0.0, (stopps[-1], stopps[-1])
    else:
        i = next(i for i in range(1, len(lagen)) if t <= lagen[i])
        teil, (a, e) = (t - lagen[i - 1]) / (lagen[i] - lagen[i - 1]), (stopps[i - 1], stopps[i])
    deckung = (1 - teil) * a[1] + teil * e[1]
    if not deckung:
        return [0.0, 0.0, 0.0], 0.0
    vormult = [(1 - teil) * a[1] * p + teil * e[1] * q for p, q in zip(kanaele(a[0]), kanaele(e[0]))]
    return [v / deckung for v in vormult], deckung


def verlauf_farben(stopps: list, werte: dict) -> list:
    """Stopps aus verlauf_stopps mit Farbe und Deckung aus werte (Variable -> #rrggbb bzw. Prozent); transparent = Schwarz mit Deckung 0."""
    return [((werte[f], werte[a] / 100) if f else ("#000000", 0.0)) + (lage,) for f, a, lage in stopps]


def fleck_deckung(x: float, y: float, b: float, h: float, fleck: tuple, kern: float) -> float:
    """Anteil 0..1 der Fleckfarbe an (x, y): voll bis kern (Teil des Strahls), dann linear bis zum Ende des Flecks auf 0."""
    rx, ry, mx, my_vh, my_proz, ende = fleck
    mitte_y = min(my_vh * h / 100, my_proz * h / 100)
    t = (((x - mx * b / 100) / (rx * b / 100)) ** 2 + ((y - mitte_y) / (ry * h / 100)) ** 2) ** 0.5
    return 1.0 if t <= kern else max(0.0, (ende / 100 - t) / (ende / 100 - kern))


def gemischt(grund: str, schichten: list) -> str:
    """Schichten (Kanäle, Deckung), oberste zuerst, über den Grund gelegt."""
    farbe = kanaele(grund)
    for kanal, deckung in reversed(schichten):
        farbe = [deckung * k + (1 - deckung) * f for k, f in zip(kanal, farbe)]
    return hex_aus(farbe)


def aurora_flecken() -> list:
    """Flecken von --bg-aurora aus grundlage.css: (Radius x %, Radius y vh, Mitte x %, Mitte y vh, Mitte y %, Ende %), oben links zuerst."""
    form = re.compile(r"radial-gradient\(([0-9.]+)%([0-9.]+)vhat([0-9.]+)%min\(([0-9.]+)vh,([0-9.]+)%\),[^)]*\)var\([^)]*\),transparent\)(?:0var\(--aurora-kern\))?,transparent([0-9.]+)%\)")
    return [tuple(map(float, t)) for t in form.findall(re.search(r"--bg-aurora:(.*?);", css_flach()).group(1))]


def prozent(wert: str) -> float:
    """CSS-Prozentwert als Anteil 0..1."""
    return float(wert.rstrip("%")) / 100


@unittest.skipUnless(NODE, "node fehlt")
class UnterscheidbarHell(unittest.TestCase):
    """H1 Runde 2: Hell sind Verlauf und Aurora auf einen Blick vom Uni-Grund verschieden, auch am PC. Modell: die Hintergründe aus grundlage.css
    (Winkel, Flecken, Kern) mit den Anteilen der App über --bg gelegt, an RASTER x RASTER Punkten des ganzen Bildschirms; CIE76 zu --bg. Der ganze
    Bildschirm statt nur der Lücken zwischen den Karten, weil die Karten je Seite anders liegen; die Flecken am Rand sind damit eher streng gezählt."""

    @classmethod
    def setUpClass(cls):
        """Rechnet einmal für alle Tests Grund, Verlaufswinkel, Aurora-Flecken und die Anteile je Akzentfarbe im hellen Stil."""
        cls.hell = satz(":root{color-scheme:light;")
        cls.grund = variable(cls.hell, "--bg")
        cls.winkel = float(re.search(r"--bg-verlauf:linear-gradient\(([0-9.]+)deg", css_flach()).group(1))
        cls.flecken = aurora_flecken()
        cls.stopps = verlauf_stopps()
        cls.anteile = js(f"""{json.dumps(list(AKZENTE.items()))}.map(([n, c]) => [n, c, akzentNachbar(c), akzentGegen(c), schimmerAnteil(c, false),
          nachbarAnteil(c, false, akzentNachbar(c), schimmerAnteil(c, false), VERLAUF_MAX.hell), auroraAnteil(c, false), nachbarAnteil(c, false),
          nachbarAnteil(c, false, akzentGegen(c))])""")

    def abstaende(self, name: str, b: int, h: int, werte: list) -> list:
        """CIE76 zu --bg an jedem Messpunkt von Hintergrund name (verlauf oder aurora) auf einem Bildschirm b x h."""
        _, c, nachbar, gegen, s, s2, a, a2, a3 = werte
        kern = prozent(variable(self.hell, "--aurora-kern"))
        aus = []
        for i in range(RASTER):
            for j in range(RASTER):
                x, y = b * (i + 0.5) / RASTER, h * (j + 0.5) / RASTER
                if name == "verlauf":
                    werte_ = {"--acc": c, "--acc-2": nachbar, "--schimmer": s, "--schimmer-2": s2}
                    schichten = [verlauf_schicht(x, y, b, h, h, self.winkel, verlauf_farben(self.stopps, werte_))]
                else:
                    schichten = [(kanaele(ton), anteil / 100 * fleck_deckung(x, y, b, h, fleck, kern))
                                 for ton, anteil, fleck in zip((c, nachbar, gegen), (a, a2, a3), self.flecken)]
                aus.append(abstand(self.grund, gemischt(self.grund, schichten)))
        return aus

    def test_drei_flecken_gelesen(self):
        """Das Modell findet die drei Flecken von Aurora (sonst prüft es nichts)."""
        self.assertEqual(len(self.flecken), 3)

    def test_staerkste_stelle(self):
        """An der stärksten Stelle liegt die Farbe hell mindestens SICHTBAR_HELL_STAERKSTE vom Uni-Grund entfernt, für jede Farbe."""
        for werte in self.anteile:
            for name in ("verlauf", "aurora"):
                with self.subTest(farbe=werte[0], hintergrund=name):
                    self.assertGreaterEqual(max(self.abstaende(name, *BILDSCHIRME[0], werte)), SICHTBAR_HELL_STAERKSTE)

    def test_mittel_ueber_den_bildschirm(self):
        """Im Mittel über den ganzen Bildschirm (PC und Handy) mindestens SICHTBAR_HELL_MITTEL, für jede Farbe."""
        for werte in self.anteile:
            for b, h in BILDSCHIRME:
                for name in ("verlauf", "aurora"):
                    abst = self.abstaende(name, b, h, werte)
                    with self.subTest(farbe=werte[0], hintergrund=name, breite=b):
                        self.assertGreaterEqual(sum(abst) / len(abst), SICHTBAR_HELL_MITTEL)


@unittest.skipUnless(NODE, "node fehlt")
class VerlaufImErstenBildschirm(unittest.TestCase):
    """Befund 05.12.2026: Am Handy war der Verlauf nicht zu sehen (alles Akzent), weil er über die ganze Dokumenthöhe lief und der erste Bildschirm
    nur den Anfang zeigte. Modell: --bg-verlauf aus grundlage.css (Winkel, Stopps mit vw/vh/%) über dem grauen Grundverlauf (--bg-oben, bei 70 %
    --bg-unten, unten --bg; über die Seitenhöhe), Anteile der App, Seite 1 bzw. 3 Bildschirme hoch."""

    @classmethod
    def setUpClass(cls):
        """Liest Winkel und Stopps des Verlaufs und je Modus Grund und Anteile jeder Akzentfarbe."""
        cls.winkel = float(re.search(r"--bg-verlauf:linear-gradient\(([0-9.]+)deg", css_flach()).group(1))
        cls.stopps = verlauf_stopps()
        cls.grund = {d: [variable(satz("@mediascreen{:root[data-theme=dark]{" if d else ":root{color-scheme:light;"), v) for v in ("--bg-oben", "--bg-unten", "--bg")]
                     for d in (True, False)}
        assert re.search(r"--bg-verlauf:.*,linear-gradient\(180deg,var\(--bg-oben\),var\(--bg-unten\)70%,var\(--bg\)\);", css_flach()), "Grundverlauf geändert"
        cls.werte = js(f"""[true, false].flatMap(d => {json.dumps(list(AKZENTE.items()))}.map(([n, c]) => [n, d, {{"--acc": c, "--acc-2": akzentNachbar(c),
          "--schimmer": schimmerAnteil(c, d), "--schimmer-2": nachbarAnteil(c, d, akzentNachbar(c), schimmerAnteil(c, d), VERLAUF_MAX[d ? "dunkel" : "hell"])}}]))""")

    def farbe(self, x: float, y: float, b: float, seite: float, bildschirm: float, dunkel: bool, werte: dict) -> str:
        """Farbe des Verlaufs an (x, y) über dem Grundverlauf des Modus."""
        oben, unten, bg = self.grund[dunkel]
        t = y / seite
        grund = farbmix(oben, unten, t / GRUND_UNTEN) if t <= GRUND_UNTEN else farbmix(unten, bg, (t - GRUND_UNTEN) / (1 - GRUND_UNTEN))
        return gemischt(grund, [verlauf_schicht(x, y, b, seite, bildschirm, self.winkel, verlauf_farben(self.stopps, werte))])

    def test_unterschied_oben_links_unten_rechts(self):
        """Im ersten Bildschirm liegen oben links und unten rechts mindestens VERLAUF_MINDEST auseinander, auf kurzer und langer Seite, Handy und PC."""
        for name, dunkel, werte in self.werte:
            for b, h in BILDSCHIRME:
                for laenge in SEITEN_LAENGEN:
                    with self.subTest(farbe=name, dunkel=dunkel, breite=b, seite=laenge):
                        oben, unten = (self.farbe(x, y, b, laenge * h, h, dunkel, werte) for x, y in ((0, 0), (b, h)))
                        self.assertGreaterEqual(abstand(oben, unten), VERLAUF_MINDEST)

    def test_keine_kante(self):
        """Entlang der Mitte und des rechten Rands bis zum Ende einer langen Seite ändert sich die Farbe nirgends sprunghaft (auch nicht im Ganzseitenbild)."""
        for name, dunkel, werte in self.werte:
            for b, h in BILDSCHIRME:
                for x in (b / 2, b):
                    farben = [self.farbe(x, y, b, 3 * h, h, dunkel, werte) for y in range(0, 3 * h, KANTE_SCHRITT)]
                    with self.subTest(farbe=name, dunkel=dunkel, breite=b, x=x):
                        self.assertLessEqual(max(abstand(p, q) for p, q in zip(farben, farben[1:])), KANTE_HOECHSTENS)

    def test_endstopp_in_der_ecke(self):
        """Der letzte Stopp liegt auf jeder Bildschirmgröße genau in der Ecke unten rechts des ersten Bildschirms: vw und vh sind Sinus und Kosinus
        des Winkels (Lage auf der Verlaufslinie ab der Ecke oben links), höchstens 100 % (kleine Fläche wie die Vorschau)."""
        vw, vh, proz = self.stopps[-1][2]
        w = math.radians(self.winkel)
        self.assertAlmostEqual(vw, 100 * abs(math.sin(w)), delta=0.1)
        self.assertAlmostEqual(vh, 100 * abs(math.cos(w)), delta=0.1)
        self.assertEqual(proz, 100)

    def test_vorschau_zeigt_den_verlauf(self):
        """Auch die Vorschau-Kachel (PROBE, Bildschirm wie am PC) zeigt den ganzen Verlauf: Ecke zu Ecke mindestens VERLAUF_MINDEST."""
        b, h = PROBE
        for name, dunkel, werte in self.werte:
            with self.subTest(farbe=name, dunkel=dunkel):
                oben, unten = (self.farbe(x, y, b, h, BILDSCHIRME[0][1], dunkel, werte) for x, y in ((0, 0), (b, h)))
                self.assertGreaterEqual(abstand(oben, unten), VERLAUF_MINDEST)


@unittest.skipUnless(NODE, "node fehlt")
class Speicherwert(unittest.TestCase):
    """Gespeicherter Hintergrund: Fremdwerte fallen still auf die Vorgabe Aurora zurück (seit 03.12.2026)."""

    def test_fremde_werte_werden_vorgabe(self):
        """__proto__, constructor, toString, leer, null, Großschreibung und unbekannte Namen ergeben Aurora; die drei Namen bleiben."""
        fremd = ["__proto__", "constructor", "toString", "hasOwnProperty", "", None, "Aurora", "UNI", "regenbogen"]
        self.assertEqual(js(f"{json.dumps(fremd)}.map(hintergrundName)"), ["aurora"] * len(fremd))
        self.assertEqual(js(f"{json.dumps(list(NAMEN))}.map(hintergrundName)"), list(NAMEN))


class Hilfe(unittest.TestCase):
    """Die Hilfe nennt die Hintergründe so, wie die App sie anbietet (der Eintrag „Hintergrund“ im Rundgang „Neu in dieser Version“ entfiel mit P20)."""

    def test_hilfe_nennt_die_drei_namen(self):
        """Hilfe-Eintrag „aussehen“ nennt Verlauf, Aurora, Uni in dieser Reihenfolge und keine veralteten Angaben (Ecken, zwei Flecken)."""
        text = re.search(r'aussehen: \{titel: "Aussehen und Handy",[^`]*`([^`]*)`', lesen("seiten/hilfe.js")).group(1)
        self.assertIn("(Verlauf, Aurora, Uni)", text)
        for alt in ("Ecke", "zwei Flecken"):
            self.assertNotIn(alt, text)


if __name__ == "__main__":
    unittest.main()
