# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Hintergrund „Verlauf“ (Auftrag 05.12.2026, Zweig opt-verlauf-0512), unabhängig vom bauenden Team geschrieben.

Befund: Am Handy ist der Verlauf im ersten Bildschirm eine einzige Fläche im Akzent, man sieht keinen Unterschied. Ursache: Der Verlauf liegt über die
ganze Dokumenthöhe; auf einer langen Seite zeigt der Bildschirm nur einen schmalen Ausschnitt.

Gemessen im echten Browser (Chrome ohne Fenster, Bildschirmfoto, kein Nachbau der Verläufe): je Akzent, Hell und Dunkel, Handy (390 × 844) und Web
(1280 × 800), kurze und lange Seite, dazu das Ganzseitenbild der Design-Prüfung (Fenster auf Seitenhöhe) und eine gerollte lange Seite. Die echten
Stile und das echte darstellung() aus darstellung.js setzen alle Variablen. Geprüft wird:
- Verlauf: Farbabstand (CIE ΔE76) zwischen den Stellen des ersten Bildschirms mindestens VERLAUF_MIN_ABSTAND (Graphit hell VERLAUF_MIN_GRAUER_AKZENT),
  auf kurzer, mittlerer (ungünstigste Länge) und langer Seite.
- Keine Kante: zwischen zwei Bildzeilen nie ein Sprung über KANTE_MAX, auch nicht nach dem ersten Bildschirm und nicht im Ganzseitenbild. Aurora
  nicht: Ihre Flecken haben hell absichtlich einen vollen Kern (--aurora-kern), dessen Rand misst bis 3,7.
- Kontrast-Rechnung bleibt gültig: Keine Stelle des Grunds ist dunkel heller bzw. hell dunkler als --bg-schlimm (darauf rechnen akzentFlaeche und
  --schlimm-anteil das WCAG-AA-Ziel).
- Vorschau-Kachel .hg-probe zeigt den Verlauf (Unterschied zwischen den Ecken).
- Aurora bleibt sichtbar, Uni bleibt einfarbig; kein background-attachment:fixed (F-K1)."""
import functools
import html
import math
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_akzentfarben import AKZENTE  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402
from webtext import WEB, lesen, stile  # noqa: E402

MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
SKALA = 0.25                         # Gerätefaktor der Aufnahme: ein Bildpunkt = 4 × 4 CSS-Pixel (Verläufe sind glatt, das Bild bleibt klein)
PROBE_ZOOM = 4                       # die Vorschau-Kachel (48 × 28 px) wird vergrößert aufgenommen, sonst bleiben nur 12 × 7 Bildpunkte
HANDY, WEB_FENSTER = (390, 844), (1280, 800)
LANG = 6000                          # Inhaltshöhe einer langen Seite (Hilfe, Jahr) in px
GANZ = 2600                          # Seitenhöhe des Ganzseitenbilds: Fenster auf Seitenhöhe wie ganzeSeite() in pruef_design.mjs
GRUND_UNTEN = 0.7                    # Lage von --bg-unten im Verlauf (Anteil der Seitenhöhe): bei Inhaltshöhe Fenster / 0,7 liegt sie genau am Bildschirmrand
ROLLEN = {"handy": 500, "web": 450}  # gerollt: die Grenze des ersten Bildschirms liegt mitten im Bild
ZEILE = 870                          # Höhe einer Zeile Rahmen in der Messseite (größer als jedes Fenster)
HINTERGRUENDE = ("verlauf", "aurora", "uni")
VERLAUF_MIN_ABSTAND = 10             # ΔE76: ab 10 sieht man zwei Töne klar als verschiedene Farben (2 gerade sichtbar); gemessen 05.12.2026 lange Seite 1,6 bis 3,4, kurze 11 bis 23 (Blau)
VERLAUF_MIN_GRAUER_AKZENT = 8        # Graphit hell: grauer Akzent auf hellgrauem Grund, ungünstigste Seitenlänge 05.12.2026 9,2 (vorher 2 bis 4); wie VERLAUF_MINDEST in test_gegen_hintergrund_2911.py
GRAUER_AKZENT = ("graphit", False)   # (Akzent, dunkel), für den VERLAUF_MIN_GRAUER_AKZENT gilt
AURORA_MIN_ABSTAND = 8               # Aurora: Flecken klar erkennbar (Schutz, dass Aurora nicht mitverliert)
UNI_MAX_ABSTAND = 1.5                # Uni: einfarbig, nur Rundung
KANTE_MAX = 2                        # ΔE76 zwischen zwei gemittelten Bildzeilen (4 CSS-Pixel): mehr ist eine Kante; glatter Verlauf 05.12.2026 bis 1,26
KONTRAST_SPIEL = 0.015              # 1,5 % im Kontrastmaß (L + 0,05): Rundung und Dithering der 8-Bit-Kanäle (eine Stufe bis 0,9 %); AKZENT_ZIEL 4,6 hat 2 % Zuschlag
SPALTEN = (0.06, 0.5, 0.9)           # senkrechte Spalten der Kanten-Prüfung (x im Fenster), neben den Marken
STREIFEN = 3                         # Bildpunkte links und rechts: je Bildzeile gemittelt, damit Dithering nicht als Kante zählt
MARKE = 16                           # px: Marke nach darstellung() (fest, rechts, 25 % hoch) und Marke für das Rollen
MARKE_DARSTELLUNG, MARKE_ROLLEN = (255, 0, 255), (0, 255, 255)
MARKE_SPIEL = 40                     # Kanalabweichung, bis zu der eine Marke als gefunden gilt
STELLEN = ((0.06, 0.04), (0.5, 0.04), (0.94, 0.04), (0.06, 0.5), (0.5, 0.5), (0.94, 0.5), (0.06, 0.96), (0.5, 0.96), (0.94, 0.96))   # (x, y) im Fenster

# Stubs für darstellung(): nur was darstellung.js aus anderen Dateien braucht; Werte kommen aus EINSTELLUNG
STUBS = """const EINSTELLUNG = %s;
const speicher = {l: (k, d) => k in EINSTELLUNG ? EINSTELLUNG[k] : d, s() {}};
const $ = s => document.querySelector(s), esc = t => String(t);
function zeitSpalteAnpassen() {} function einstellungKeks() {} function seitenCacheLeeren() {} function zeigen() {}"""


def _seite(einstellung: str, inhalt: str, rollen: int = 0) -> str:
    """Dokument eines Rahmens: echte Stile, body[data-design], Inhalt; darstellung() setzt Hell/Dunkel, Akzent und Hintergrund wie in der App."""
    basis = pathlib.Path(WEB).resolve().as_uri() + "/"
    # Rahmen ohne Bildlaufleiste: die reservierte Rinne (grundlage.css, schmale Fenster) schöbe die Marke rechts aus der Messstelle; am Handy gibt es sie nicht
    stil = "".join(f'<link rel="stylesheet" href="{n}">' for n in stile()) + "<style>html{scrollbar-gutter:auto !important}</style>"
    # Die Marke entsteht nur, wenn darstellung.js ohne Fehler lief: Ohne darstellung() misst die Seite den CSS-Grund und kann falsch grün werden
    marke = f'<i style="position:fixed;right:0;top:25%;width:{MARKE}px;height:{MARKE}px;background:rgb{MARKE_DARSTELLUNG}"></i>'
    skript = (STUBS % einstellung + "\n" + lesen("darstellung.js") + "\nsymbolFarbe = () => {}; darstellung();"
              + f"\ndocument.body.insertAdjacentHTML('beforeend', '{marke}');")
    if rollen:
        skript += f"\naddEventListener('load', () => scrollTo(0, {rollen}));"
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><base href="{basis}">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{stil}</head><body data-design="handy">{inhalt}'
            f"<script>{skript}</script></body></html>")


def _rahmen(x: int, y: int, b: int, h: int, dok: str) -> str:
    """iframe an fester Stelle der Messseite."""
    return (f'<iframe style="position:absolute;left:{x}px;top:{y}px;border:0;width:{b}px;height:{h}px" scrolling="no" '
            f'srcdoc="{html.escape(dok, quote=True)}"></iframe>')


def _plan() -> list:
    """Rahmen der Messseite: (hintergrund, name, x, y, breite, höhe, inhaltshöhe, rollen). Das Ganzseitenbild nur für den Verlauf."""
    plan, (hb, hh), (wb, wh) = [], HANDY, WEB_FENSTER
    for zeile, hg in enumerate(HINTERGRUENDE):
        y, x = zeile * ZEILE, 0
        for name, b, h, inhalt, rollen in (("kurz-handy", hb, hh, 0, 0), ("lang-handy", hb, hh, LANG, 0), ("rollen-handy", hb, hh, LANG, ROLLEN["handy"]),
                                           ("kurz-web", wb, wh, 0, 0), ("lang-web", wb, wh, LANG, 0), ("rollen-web", wb, wh, LANG, ROLLEN["web"]),
                                           ("mittel-handy", hb, hh, round(hh / GRUND_UNTEN), 0), ("mittel-web", wb, wh, round(wh / GRUND_UNTEN), 0)):
            plan.append((hg, name, x, y, b, h, inhalt, rollen))
            x += b + 10
        plan.append((hg, "probe", x, y, 48 * PROBE_ZOOM + 20, 28 * PROBE_ZOOM + 80, 0, 0))
    plan.append(("verlauf", "ganz-handy", plan[-1][2] + 48 * PROBE_ZOOM + 40, 0, hb, GANZ, GANZ, 0))
    return plan


def _inhalt(name: str, hg: str, inhalt: int, rollen: int = 0) -> str:
    """Inhalt eines Rahmens: leere Fläche der Höhe inhalt, bei probe die Kachel (vergrößert) und darunter ein Feld in --bg-schlimm. Gerollt liegt
    eine Marke MARKE_ROLLEN 100 px unter der Rollstelle: Sie steht nur dann 100 px unter dem Fensterrand, wenn das Rollen vor der Aufnahme wirkte.
    Die Marke liegt absolut zum Dokument, nicht im Inhalt (der hat im Web-Design einen Rand)."""
    if rollen:
        return (f'<div style="height:{inhalt}px"></div><i style="position:absolute;left:25%;top:{rollen + 100}px;width:{MARKE}px;'
                f'height:{MARKE}px;background:rgb{MARKE_ROLLEN}"></i>')
    if name == "probe":
        return (f'<i class="hg-probe" data-hg="{hg}" style="position:absolute;left:0;top:0;transform:scale({PROBE_ZOOM});transform-origin:0 0;'
                f'box-shadow:none;filter:none;border-radius:0"></i><div style="position:absolute;left:0;top:{28 * PROBE_ZOOM + 20}px;width:60px;height:40px;'
                'background:var(--bg-schlimm)"></div>')
    return f'<div style="height:{inhalt}px"></div>' if inhalt else ""


def png_lesen(pfad: str) -> tuple:
    """Liest ein PNG (8 Bit, RGB oder RGBA, ohne Zeilensprung) mit der Standardbibliothek; -> (breite, höhe, kanäle, Zeilen als bytearray)."""
    roh = pathlib.Path(pfad).read_bytes()
    assert roh[:8] == b"\x89PNG\r\n\x1a\n", "kein PNG"
    pos, daten, kopf = 8, b"", None
    while pos < len(roh):
        laenge, art = struct.unpack(">I4s", roh[pos:pos + 8])
        teil = roh[pos + 8:pos + 8 + laenge]
        if art == b"IHDR":
            kopf = struct.unpack(">IIBBBBB", teil)
        elif art == b"IDAT":
            daten += teil
        pos += 12 + laenge
    breite, hoehe, tiefe, farbart, _, _, zeilensprung = kopf
    assert tiefe == 8 and farbart in (2, 6) and not zeilensprung, kopf
    k = 3 if farbart == 2 else 4
    roh_zeilen, schritt, zeilen, vorher = zlib.decompress(daten), breite * k, [], bytearray(breite * k)
    for z in range(hoehe):
        filter_art, z0 = roh_zeilen[z * (schritt + 1)], z * (schritt + 1) + 1
        zeile = bytearray(roh_zeilen[z0:z0 + schritt])
        if filter_art == 1:
            for i in range(k, schritt):
                zeile[i] = (zeile[i] + zeile[i - k]) & 255
        elif filter_art == 2:
            zeile = bytearray((a + b) & 255 for a, b in zip(zeile, vorher))
        elif filter_art == 3:
            for i in range(schritt):
                zeile[i] = (zeile[i] + ((zeile[i - k] if i >= k else 0) + vorher[i]) // 2) & 255
        elif filter_art == 4:
            for i in range(schritt):
                a, b, c = (zeile[i - k] if i >= k else 0), vorher[i], (vorher[i - k] if i >= k else 0)
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                zeile[i] = (zeile[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        zeilen.append(zeile)
        vorher = zeile
    return breite, hoehe, k, zeilen


class Bild:
    """Bildschirmfoto der Messseite; Stellen in CSS-Pixeln."""

    def __init__(self, pfad: str):
        """Liest das PNG."""
        self.breite, self.hoehe, self.k, self.zeilen = png_lesen(pfad)

    def farbe(self, x: float, y: float) -> tuple:
        """Mittel aus 2 × 2 Bildpunkten an der CSS-Stelle (x, y) als (r, g, b)."""
        px, py = min(int(x * SKALA), self.breite - 2), min(int(y * SKALA), self.hoehe - 2)
        summe = [0, 0, 0]
        for dy in (0, 1):
            for dx in (0, 1):
                z = self.zeilen[py + dy]
                for i in range(3):
                    summe[i] += z[(px + dx) * self.k + i]
        return tuple(s / 4 for s in summe)

    def spalte(self, x: float, y0: float, y1: float) -> list:
        """Farben je Bildzeile senkrecht von y0 bis y1 (CSS) an der Stelle x, gemittelt über STREIFEN Bildpunkte links und rechts."""
        px, n = int(x * SKALA), 2 * STREIFEN + 1
        return [tuple(sum(self.zeilen[py][(px + d) * self.k + i] for d in range(-STREIFEN, STREIFEN + 1)) / n for i in range(3))
                for py in range(int(y0 * SKALA) + 1, int(y1 * SKALA) - 1)]


def _lin(v: float) -> float:
    """Kanal 0 bis 255 in linearem Licht (sRGB)."""
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def leuchtdichte(f: tuple) -> float:
    """Relative Helligkeit nach WCAG."""
    r, g, b = (_lin(v) for v in f)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def lab(f: tuple) -> tuple:
    """CIE-Lab (D65) einer sRGB-Farbe."""
    r, g, b = (_lin(v) for v in f)
    xyz = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b, (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    fx, fy, fz = (t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116 for t in xyz)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def abstand(a: tuple, b: tuple) -> float:
    """Farbabstand ΔE76 zweier sRGB-Farben."""
    return math.dist(lab(a), lab(b))


@functools.lru_cache(maxsize=None)
def messen(akzent: str, dunkel: bool) -> tuple:
    """Nimmt die Messseite für Akzent und Modus einmal auf; -> (Bild, {(hintergrund, name): (x, y, breite, höhe)})."""
    plan, teile, lage = _plan(), [], {}
    for hg, name, x, y, b, h, inhalt, rollen in plan:
        einstellung = '{"ho_farbe": "%s", "ho_akzent": "%s", "ho_hintergrund": "%s", "ho_glas": "an"}' % ("dunkel" if dunkel else "hell", akzent, hg)
        teile.append(_rahmen(x, y, b, h, _seite(einstellung, _inhalt(name, hg, inhalt, rollen), rollen)))
        lage[(hg, name)] = (x, y, b, h)
    breite = max(x + b for _, _, x, _, b, _, _, _ in plan)
    hoehe = max(y + h for _, _, _, y, _, h, _, _ in plan)
    with tempfile.TemporaryDirectory(prefix="pruef-verlauf-", ignore_cleanup_errors=True) as ordner:   # Chrome gibt das Profil unter Last verzögert frei
        seite, bild = pathlib.Path(ordner, "verlauf.html"), pathlib.Path(ordner, "verlauf.png")   # nicht „bild.png“: so heißt das erfundene Doku-Bild in test_tests_laufen, die Auswahl (liest_datei) hielte es für gelesen
        seite.write_text('<!doctype html><body style="margin:0;background:#fff">' + "".join(teile) + "</body>", encoding="utf-8")
        lauf = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", f"--user-data-dir={ordner}/profil",
                               "--allow-file-access-from-files", f"--force-device-scale-factor={SKALA}", "--virtual-time-budget=3000",
                               f"--window-size={breite},{hoehe}", f"--screenshot={bild}", seite.as_uri()],
                              capture_output=True, text=True, encoding="utf-8", timeout=180)
        assert bild.exists(), lauf.stderr[-500:]
        aufnahme = Bild(str(bild))
    for hg, name, x, y, b, h, inhalt, rollen in plan:
        _marke_da(aufnahme, x + b - MARKE / 2, y + h // 4 + MARKE / 2, MARKE_DARSTELLUNG, f"darstellung() lief nicht: {hg}/{name}")
        if rollen:
            _marke_da(aufnahme, x + b // 4 + MARKE / 2, y + 100 + MARKE / 2, MARKE_ROLLEN, f"nicht gerollt: {hg}/{name}")
    return aufnahme, lage


def _marke_da(bild: Bild, x: float, y: float, soll: tuple, meldung: str) -> None:
    """Bricht ab, wenn an der CSS-Stelle (x, y) nicht die Farbe soll steht."""
    ist = bild.farbe(x, y)
    assert all(abs(a - b) <= MARKE_SPIEL for a, b in zip(ist, soll)), f"{meldung} ({ist})"


def stellen(akzent: str, dunkel: bool, hg: str, name: str) -> list:
    """Farben an den STELLEN im Fenster des Rahmens."""
    bild, lage = messen(akzent, dunkel)
    x, y, b, h = lage[(hg, name)]
    return [bild.farbe(x + fx * b, y + fy * h) for fx, fy in STELLEN]


def groesster_abstand(farben: list) -> float:
    """Größter ΔE76 zwischen zwei der Farben."""
    return max(abstand(a, b) for i, a in enumerate(farben) for b in farben[i + 1:])


def faelle():
    """Alle Akzente in Hell und Dunkel."""
    return [(name, c, dunkel) for name, c in AKZENTE.items() for dunkel in (False, True)]


class EinmalGemessen:
    """Beimischung für die Testklassen, die die Aufnahmen aller Fälle teilen: setUpClass nimmt sie einmal auf. Wer nicht nur von TestCase
    erbt, bleibt in tests_laufen mit allen Methoden in einem Prozess; einzeln gestartet nähme jede Methode alle Fälle neu auf (Messung 16.12.2026: 64 s je Methode)."""

    @classmethod
    def setUpClass(cls):
        """Nimmt die Messseite für alle Fälle auf (gemerkt in messen)."""
        super().setUpClass()
        for farbe, _, dunkel in faelle():
            messen(farbe, dunkel)


@MIT_CHROME
class VerlaufImErstenBildschirm(EinmalGemessen, unittest.TestCase):
    """Der Verlauf ist im ersten Bildschirm klar erkennbar: jeder Akzent, Hell und Dunkel, Handy und Web, kurze und lange Seite."""

    def pruefe(self, name: str):
        """Größter Farbabstand zweier Stellen im Fenster des Rahmens name mindestens VERLAUF_MIN_ABSTAND (grauer Akzent hell: VERLAUF_MIN_GRAUER_AKZENT)."""
        for farbe, c, dunkel in faelle():
            mindest = VERLAUF_MIN_GRAUER_AKZENT if (farbe, dunkel) == GRAUER_AKZENT else VERLAUF_MIN_ABSTAND
            with self.subTest(farbe=farbe, dunkel=dunkel, rahmen=name):
                self.assertGreaterEqual(groesster_abstand(stellen(farbe, dunkel, "verlauf", name)), mindest)

    def test_handy_lange_seite(self):
        """Befund des Entwicklers: Handy, lange Seite (Hilfe, Jahr): bisher ein Ton im ganzen ersten Bildschirm."""
        self.pruefe("lang-handy")

    def test_handy_kurze_seite(self):
        """Handy, kurze Seite (Start): Seite so hoch wie der Bildschirm."""
        self.pruefe("kurz-handy")

    def test_web_lange_seite(self):
        """Web 1280 px, lange Seite."""
        self.pruefe("lang-web")

    def test_web_kurze_seite(self):
        """Web 1280 px, kurze Seite."""
        self.pruefe("kurz-web")

    def test_handy_mittlere_seite(self):
        """Handy, ungünstigste Seitenlänge (etwa 1,43 Bildschirme): --bg-unten liegt am Bildschirmrand, der Rest des Verlaufs ist nicht zu sehen."""
        self.pruefe("mittel-handy")

    def test_web_mittlere_seite(self):
        """Web 1280 px, ungünstigste Seitenlänge."""
        self.pruefe("mittel-web")


@MIT_CHROME
class KeineKante(EinmalGemessen, unittest.TestCase):
    """Nach dem ersten Bildschirm keine sichtbare Kante: gerollte lange Seite und Ganzseitenbild (Fenster auf Seitenhöhe), senkrechte Spalten."""

    def pruefe(self, hg: str, name: str):
        """Zwischen zwei Bildzeilen (4 CSS-Pixel, je über einen Streifen gemittelt) höchstens KANTE_MAX ΔE, an den SPALTEN des Rahmens."""
        for farbe, c, dunkel in faelle():
            bild, lage = messen(farbe, dunkel)
            x, y, b, h = lage[(hg, name)]
            for fx in SPALTEN:
                spalte = bild.spalte(x + fx * b, y, y + h)
                sprung = max(abstand(p, q) for p, q in zip(spalte, spalte[1:]))
                with self.subTest(farbe=farbe, dunkel=dunkel, rahmen=name, spalte=fx):
                    self.assertLessEqual(sprung, KANTE_MAX)

    def test_handy_gerollt(self):
        """Handy, lange Seite um ROLLEN gerollt: die Grenze des ersten Bildschirms (844 px) liegt im Bild."""
        self.pruefe("verlauf", "rollen-handy")

    def test_web_gerollt(self):
        """Web, lange Seite um ROLLEN gerollt."""
        self.pruefe("verlauf", "rollen-web")

    def test_ganzseitenbild(self):
        """Ganzseitenbild der Design-Prüfung: Fenster auf Seitenhöhe (GANZ), ohne Kante über die ganze Höhe."""
        self.pruefe("verlauf", "ganz-handy")


@MIT_CHROME
class KontrastRechnungGilt(unittest.TestCase):
    """Keine Stelle des Grunds ist ungünstiger als --bg-schlimm (darauf rechnen akzentFlaeche, --acc-fg und --acc-ui das WCAG-AA-Ziel): dunkel nicht
    heller, hell nicht dunkler, im ersten Bildschirm, gerollt und im Ganzseitenbild."""

    def test_verlauf_nie_unguenstiger_als_schlimm(self):
        """Verlauf: jede gemessene Stelle (STELLEN und senkrechte Mittelspalte) gegen das Feld in --bg-schlimm im Vorschau-Rahmen."""
        for farbe, c, dunkel in faelle():
            bild, lage = messen(farbe, dunkel)
            px, py, _, _ = lage[("verlauf", "probe")]
            schlimm = leuchtdichte(bild.farbe(px + 30, py + 28 * PROBE_ZOOM + 40))
            for name in ("kurz-handy", "lang-handy", "rollen-handy", "kurz-web", "lang-web", "rollen-web", "ganz-handy"):
                x, y, b, h = lage[("verlauf", name)]
                farben = stellen(farbe, dunkel, "verlauf", name) + bild.spalte(x + b / 2, y, y + h)
                grenze = max(map(leuchtdichte, farben)) if dunkel else min(map(leuchtdichte, farben))
                verhaeltnis = (grenze + 0.05) / (schlimm + 0.05)                # > 1: dunkel heller, < 1: hell dunkler als --bg-schlimm
                with self.subTest(farbe=farbe, dunkel=dunkel, rahmen=name):
                    if dunkel:
                        self.assertLessEqual(verhaeltnis, 1 + KONTRAST_SPIEL)
                    else:
                        self.assertGreaterEqual(verhaeltnis, 1 - KONTRAST_SPIEL)


@MIT_CHROME
class VorschauKachel(EinmalGemessen, unittest.TestCase):
    """Einstellungen › Aussehen: die Kachel .hg-probe zeigt den Verlauf (wie der erste Bildschirm), Aurora und Uni wie bisher."""

    def kachel(self, farbe: str, dunkel: bool, hg: str) -> list:
        """Farben der Kachel an den STELLEN (Kachel ohne Rand und Schatten aufgenommen)."""
        bild, lage = messen(farbe, dunkel)
        x, y, _, _ = lage[(hg, "probe")]
        return [bild.farbe(x + fx * 48 * PROBE_ZOOM, y + fy * 28 * PROBE_ZOOM) for fx, fy in STELLEN]

    def test_verlauf_sichtbar(self):
        """Verlauf in der Kachel: größter Abstand mindestens VERLAUF_MIN_ABSTAND."""
        for farbe, c, dunkel in faelle():
            with self.subTest(farbe=farbe, dunkel=dunkel):
                self.assertGreaterEqual(groesster_abstand(self.kachel(farbe, dunkel, "verlauf")), VERLAUF_MIN_ABSTAND)

    def test_uni_einfarbig(self):
        """Uni in der Kachel: eine Farbe."""
        for farbe, c, dunkel in faelle():
            with self.subTest(farbe=farbe, dunkel=dunkel):
                self.assertLessEqual(groesster_abstand(self.kachel(farbe, dunkel, "uni")), UNI_MAX_ABSTAND)


@MIT_CHROME
class AuroraUndUni(EinmalGemessen, unittest.TestCase):
    """Aurora und Uni nur mitgeprüft: Aurora bleibt im ersten Bildschirm sichtbar, Uni einfarbig, auch auf langen Seiten."""

    def test_aurora_sichtbar(self):
        """Aurora: größter Abstand im ersten Bildschirm mindestens AURORA_MIN_ABSTAND, Handy und Web, kurz und lang."""
        for farbe, c, dunkel in faelle():
            for name in ("kurz-handy", "lang-handy", "kurz-web", "lang-web"):
                with self.subTest(farbe=farbe, dunkel=dunkel, rahmen=name):
                    self.assertGreaterEqual(groesster_abstand(stellen(farbe, dunkel, "aurora", name)), AURORA_MIN_ABSTAND)

    def test_uni_einfarbig(self):
        """Uni: überall dieselbe Farbe, Handy und Web, kurz und lang."""
        for farbe, c, dunkel in faelle():
            for name in ("kurz-handy", "lang-handy", "kurz-web", "lang-web"):
                with self.subTest(farbe=farbe, dunkel=dunkel, rahmen=name):
                    self.assertLessEqual(groesster_abstand(stellen(farbe, dunkel, "uni", name)), UNI_MAX_ABSTAND)


def _css_flach() -> str:
    """grundlage.css ohne Kommentare und Leerraum."""
    return re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", lesen("grundlage.css"), flags=re.S))


class Randbedingungen(unittest.TestCase):
    """Ohne Browser prüfbar: kein fixed (ruckelt in der Android-WebView, F-K1), Vorschau nutzt --bg-verlauf, Verlauf einmal für alle Modi."""

    def test_kein_fixed(self):
        """Weder background-attachment:fixed noch die Kurzform mit fixed in irgendeinem Stil."""
        for name in stile():
            css = re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", lesen(name), flags=re.S))
            with self.subTest(datei=name):
                self.assertNotIn("background-attachment:fixed", css)
                self.assertIsNone(re.search(r"background:[^;}]*\bfixed\b", css))

    def test_vorschau_zeigt_den_verlauf(self):
        """.hg-probe ohne data-hg (Verlauf) nimmt das Bild aus --bg-verlauf, damit die Kachel den neuen Verlauf zeigt."""
        regel = re.search(r"\.hg-probe\{([^}]*)\}", _css_flach())
        self.assertIsNotNone(regel)
        self.assertIn("var(--bg-verlauf)", regel.group(1))

    def test_verlauf_einmal(self):
        """--bg-verlauf steht genau einmal (Modus über Variablen, nicht je Farbsatz kopiert)."""
        self.assertEqual(len(re.findall(r"--bg-verlauf:", _css_flach())), 1)

    def test_nur_css_fuer_chrome_125_und_safari_17_2(self):
        """Im Abschnitt der Hintergründe keine neueren Mittel als color-mix, min()/max()/clamp(), vh und lineare/radiale Verläufe: kein
        light-dark(), keine Verläufe in anderen Farbräumen (oklch/oklab), kein @property, keine relativen Farben (from). Geprüft werden die
        Hintergrund-Variablen und die Regel body[data-design], die das Bild auf die Seite legt."""
        css = _css_flach()
        teil = re.search(r"--bg-verlauf:.*?--bg-uni:[^;]*;", css).group(0) + "".join(re.findall(r"body\[data-design\]\{[^}]*\}", css))
        for verboten in ("light-dark(", "inoklch", "inoklab", "@property", "(from"):
            with self.subTest(mittel=verboten):
                self.assertNotIn(verboten, teil)


class HinweisNenntVorgabe(unittest.TestCase):
    """Der Hinweis unter „Hintergrund“ nennt den Hintergrund, der ab Werk gilt (seit 03.12.2026 Aurora, nicht mehr Verlauf)."""

    def test_hinweis_nennt_vorgabe(self):
        """„<Name> ist der Standard.“ im Hinweis passt zu HINTERGRUND_VORGABE in darstellung.js."""
        darstellung = lesen("darstellung.js")
        vorgabe = re.search(r'HINTERGRUND_VORGABE = "(\w+)"', darstellung).group(1)
        name = re.search(vorgabe + r': "(\w+)"', darstellung).group(1)
        hinweis = re.search(r"(\w+) ist der Standard\. Der Hintergrund", lesen("seiten/einstellungen_aussehen.js")).group(1)
        self.assertEqual(hinweis, name)


if __name__ == "__main__":
    unittest.main()
