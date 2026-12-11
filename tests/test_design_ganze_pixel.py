# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Oberfläche liegt auf ganzen Pixeln (Regel des Entwicklers 02.12.2026, Anlass: Fleck am Knopf „Heute“ bei 1920 px dunkel).

Auf einem halben Pixel zeichnete Chrome die Glas-Kante von .jahr je Aufnahme anders (bistabiler Fleck). Darum gilt überall: Kanten (links, rechts,
oben, Breite) sind ganze Pixel. Halbe Pixel werden auf den nächsten ganzen aufgerundet (round(up, …, 1px)), zentral statt je Element:
Zeilenhöhen als Faktor über die Variable --zh (grundlage.css), nie als bloße Zahl; Maße nach Fenster- oder Containergröße (vh, vw, cqi) gerundet."""
import functools
import html
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app")]
from test_gegen_leisten import MIT_CHROME, messen  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402
from webtext import WEB, lesen, stile  # noqa: E402

BREITEN = (375, 390, 430, 768, 1279, 1280, 1366, 1440, 1441, 1600, 1601, 1920)   # Prüfbreiten der Design-Prüfung, eine verbreitete Laptop-Breite, ungerade Web-Breiten und die Stufen der Layout-Token (1440, 1600)
DESIGNS = ("handy", "web")
KANTEN = ("l", "r", "t", "b", "w", "h")
WEB_AB = 900                                                                 # px: darunter zeigt die App das Handy-Design (darstellung.js weitMq)
TEILE = ("kopf", "seite", "nav", "kopfleiste", "suche", "sync", "farbe", "menue", "jahr", "fab")   # Rahmen, Leisten und Glas-Flächen der Mini-Seite (test_gegen_leisten.MESSUNG); Textknöpfe sind ausgenommen
TOLERANZ = 0.01                                                              # px: Rauschen der Layout-Einheiten
FAKTOR = re.compile(r"line-height:\s*(\d*\.?\d+)\s*(?:!important)?\s*[;}]")   # Zeilenhöhe als bloße Zahl
FONT_FAKTOR = re.compile(r"\bfont:[^;}]*?/\s*(\d*\.?\d+)\s*[\s;}]")              # Kurzform font: … Größe/Zahl …
UNGERUNDET = re.compile(r"(?<!round\(up,)clamp\([^()]*\d(?:vh|vw|cqi)[^()]*\)")  # Fenster- oder Containermaß ohne round(up, …)


def css_dateien():
    """Alle Stildateien der Oberfläche (app/web, bausteine, seiten)."""
    for ordner, _, namen in os.walk(WEB):
        for n in namen:
            if n.endswith(".css"):
                yield os.path.join(ordner, n)


def ohne_kommentare(text: str) -> str:
    """CSS-Text ohne /* … */."""
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


class StileAufGanzenPixeln(unittest.TestCase):
    """Zeilenhöhen und fenster­abhängige Maße ergeben ganze Pixel."""

    def test_kein_faktor_kein_ungerundetes_mass(self):
        """Faktor 1.4 bei 13 px ergäbe 18,2 px, 1.6vh bei 900 px 14,4 px; erlaubt sind px, round(…) und der Faktor über --zh."""
        funde = []
        for pfad in css_dateien():
            with open(pfad, encoding="utf-8") as f:
                text = ohne_kommentare(f.read())
            name = os.path.relpath(pfad, WEB)
            funde += [f"{name}: line-height:{m.group(1)}" for m in FAKTOR.finditer(text) if m.group(1) != "0"]
            funde += [f"{name}: font …/{m.group(1)}" for m in FONT_FAKTOR.finditer(text)]
            funde += [f"{name}: {m.group(0)}" for m in UNGERUNDET.finditer(text)]
        self.assertEqual(funde, [])


class TabellenOhneZusammenfallendeRahmen(unittest.TestCase):
    """border-collapse:collapse legt Zellkanten auf halbe Pixel (Rahmenmitte); getrennte Rahmen mit Abstand 0 sehen gleich aus."""

    def test_kein_collapse(self):
        """Keine CSS-Datei setzt border-collapse:collapse."""
        funde = [os.path.relpath(p, WEB) for p in css_dateien() if re.search(r"border-collapse:\s*collapse", ohne_kommentare(pathlib.Path(p).read_text(encoding="utf-8")))]
        self.assertEqual(funde, [])


@MIT_CHROME
class RahmenAufGanzenPixeln(unittest.TestCase):
    """Kopf, Hülle, Seitenleiste, Tableiste und Kopfknöpfe haben ganzzahlige Kanten, in jeder Prüfbreite und beiden Designs."""

    def test_kanten_ganzzahlig(self):
        """Die Hülle neben der Leiste (--leiste-breite, 248 bzw. 272 px) ist bei ungeraden Fensterbreiten (1279) ungerade; die Mitte darf nie auf einem halben Pixel liegen."""
        for design in DESIGNS:
            for breite in BREITEN:
                if design == "web" and breite < WEB_AB:
                    continue
                m = messen(design, breite)
                for teil in TEILE:
                    x = m.get(teil)
                    if not x or not x["sichtbar"]:
                        continue
                    with self.subTest(design=design, breite=breite, teil=teil):
                        self.assertEqual([k for k in KANTEN if abs(x[k] - round(x[k])) > TOLERANZ], [], f"{teil}: {x}")


# Unterkanten (Sichtung 08.12.2026, Fund 2): Das Bild des Gleitzeit-Verlaufs skaliert mit der Kartenbreite (height:auto), die Karte war 274,45 px hoch;
# ihre Unterkante, main und die Fußzeile lagen damit auf Bruch-Pixeln. Die Mini-Seite trägt Kopf, Seitenleiste und Fußzeile aus index.html und im Inhalt
# die Karte mit dem Bild, eingepasst wie gzEinpassen (viewBox-Breite wie gzBildBreite: Breite / GZ_SKALA, mindestens GZ_BREITE).
GZ_BREITE, GZ_SKALA, GZ_HOEHE = 360, 4 / 3, 152                                # wie bausteine/gleitzeit_verlauf.js
UNTERKANTEN = ("karte", "main", "fuss")
UNTEN_MESSUNG = """
const svg = document.querySelector("svg.gz-verlauf"); svg.classList.add("eingepasst");
const b = Math.max(%d, Math.round(svg.getBoundingClientRect().width / %r)); svg.setAttribute("viewBox", `0 0 ${b} %d`); svg.setAttribute("width", b);
const r = e => { const x = e.getBoundingClientRect(); return {t: x.top, b: x.bottom, h: x.height}; };
const aus = {karte: r(document.querySelector("#inhalt > .card")), main: r(document.querySelector("#inhalt")), fuss: r(document.querySelector("footer.fuss"))};
parent.document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(aus) + "</pre>");
"""


def _unten_seite(design: str) -> str:
    """Mini-Seite: echte Stile, Seitenleiste, Kopf und Fußzeile aus index.html, im Inhalt nur die Karte „Gleitzeit-Verlauf“ mit Bild, Messskript am Ende."""
    index = lesen("index.html")
    rumpf = index[index.index('<aside id="seite"'):index.index('<nav id="nav"')]
    karte = (f'<div class="card"><h2>Gleitzeit-Verlauf</h2><svg class="gz-verlauf" viewBox="0 0 {GZ_BREITE} {GZ_HOEHE}" width="{GZ_BREITE}" '
             f'height="{GZ_HOEHE}" aria-hidden="true"></svg><p class="hinweis">Stand +3:20</p></div>')
    rumpf = re.sub(r'<main id="inhalt"[^>]*>.*?</main>', f'<main id="inhalt" tabindex="-1">{karte}</main>', rumpf, flags=re.S)
    basis = pathlib.Path(WEB).resolve().as_uri() + "/"
    stil = "".join(f'<link rel="stylesheet" href="{n}">' for n in stile())
    return (f'<!doctype html><html lang="de" data-theme="light"><head><meta charset="utf-8"><base href="{basis}">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{stil}</head><body data-design="{design}">'
            f"{rumpf}<script>{UNTEN_MESSUNG % (GZ_BREITE, GZ_SKALA, GZ_HOEHE)}</script></body></html>")


@functools.lru_cache(maxsize=None)
def unten_messen(design: str, breite: int, hoehe: int = 900) -> dict:
    """Misst die Mini-Seite mit der Verlaufs-Karte in Chrome ohne Fenster (iframe in genau der Breite, wie test_gegen_leisten.messen);
    Rückgabe: Oberkante, Unterkante und Höhe von Karte, main und Fußzeile."""
    with tempfile.TemporaryDirectory(prefix="pruef-unten-", ignore_cleanup_errors=True) as ordner:
        seite = pathlib.Path(ordner, "unten.html")
        seite.write_text(f'<!doctype html><body style="margin:0"><iframe style="border:0;width:{breite}px;height:{hoehe}px" '
                         f'srcdoc="{html.escape(_unten_seite(design), quote=True)}"></iframe></body>', encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              f"--window-size={max(breite, 800)},{hoehe + 100}", "--dump-dom", seite.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, aus.stderr[-500:]
    return json.loads(html.unescape(treffer.group(1)))


@MIT_CHROME
class UnterkantenAufGanzenPixeln(unittest.TestCase):
    """Karte mit dem Gleitzeit-Verlauf, main und Fußzeile enden auf ganzen Pixeln, in jeder Prüfbreite und beiden Designs (Fund 2 der Sichtung 08.12.2026)."""

    def test_verlauf_karte_und_fusszeile_ganzzahlig(self):
        """Ober- und Unterkante und Höhe von Karte, main und Fußzeile ganzzahlig."""
        for design in DESIGNS:
            for breite in BREITEN:
                if design == "web" and breite < WEB_AB:
                    continue
                m = unten_messen(design, breite)
                for teil in UNTERKANTEN:
                    with self.subTest(design=design, breite=breite, teil=teil):
                        self.assertEqual([k for k, v in m[teil].items() if abs(v - round(v)) > TOLERANZ], [], f"{teil}: {m[teil]}")


class HoehenOhneBruchteile(unittest.TestCase):
    """Sichtung 08.12.2026, Fund 6: section.card auf Sondertage (692,88 px) und Monatsnachweis (1787,19 px) hatten gebrochene Höhen. Ursachen: die
    Überschrift h3 ohne eigene Schriftgröße (Browser: 1,17 em = 18,72 px, Rand 1 em) und min-height:1.3em an der Unterschrift (18,2 px)."""

    EM_HOEHE = re.compile(r"(?<![\w-])(?:min-|max-)?height:\s*(\d*\.?\d+em)\b")

    def test_keine_hoehe_in_em_ohne_rundung(self):
        """height, min-height, max-height nie als bloßes em (ergibt bei 14 px Schrift Bruchteile); erlaubt ist round(up, …, 1px)."""
        funde = []
        for pfad in css_dateien():
            text = ohne_kommentare(pathlib.Path(pfad).read_text(encoding="utf-8"))
            funde += [f"{os.path.relpath(pfad, WEB)}: {m.group(0)}" for m in self.EM_HOEHE.finditer(text)]
        self.assertEqual(funde, [])

    def test_h3_mit_eigener_schriftgroesse(self):
        """h3 hat eine Schriftgröße in px (sonst 1,17 em des Browsers)."""
        text = ohne_kommentare((pathlib.Path(WEB) / "grundlage.css").read_text(encoding="utf-8"))
        self.assertRegex(text, r"(?:^|\})\s*h3\s*\{[^}]*font-size:\s*(?:\d+px|var\(--schrift-[\w-]+\))")


class BlattMittigAufGanzenPixeln(unittest.TestCase):
    """Sichtung 08.12.2026 (1920 × 1080, Web-Design): Das Blatt „Urlaub planen“ stand mittig bei top 213,5 px (Fenster 1080 minus Blatt 653, halbiert);
    ein volles Blatt wäre mit max-height:92vh 993,6 px hoch. Die Höhe des Blatts ist gerade, sein Höchstmaß gerundet, und der Rahmen gleicht ein
    ungerades Fenster mit einem Pixel unten aus. Befund 10.12.2026 (Rückfrage bei 1280 px, left 372,5): Die Rinne der Bildlaufleiste
    (scrollbar-gutter:stable) macht den Rahmen 1265 px breit; 100 % (nicht 100vw, das zählt die Rinne mit) gleicht ihn rechts aus."""

    def test_blatt_gerade_und_gerundet(self):
        text = re.sub(r"\s+", "", ohne_kommentare((pathlib.Path(WEB) / "grundlage.css").read_text(encoding="utf-8")))
        self.assertIn("body[data-design=web]#blatt{align-items:center;padding-bottom:mod(100vh,2px);padding-right:mod(100%,2px)}", text)
        self.assertIn("height:calc-size(auto,round(up,size,2px))", "".join(re.findall(r"body\[data-design=web\]#blatt\.inh\{([^}]*)\}", text)))
        self.assertIn("max-height:round(down,92vh,2px)", "".join(re.findall(r"(?:^|\})#blatt\.inh\{([^}]*)\}", text)))


class ErklaerfensterMittigAufGanzenPixeln(unittest.TestCase):
    """Sichtung 08.12.2026: Das Erklär-Fenster am „?“ (.hilfe-pop, mittig über inset:0 und margin:auto) stand bei 390 × 900 px bei top 373,5
    (Fenster 900 minus Höhe 153, halbiert). Seine Höhe ist gerade, und der Rahmen gleicht eine ungerade Fensterhöhe unten mit einem Pixel aus."""

    def test_hoehe_gerade_und_ausgleich(self):
        text = re.sub(r"\s+", "", ohne_kommentare((pathlib.Path(WEB) / "grundlage.css").read_text(encoding="utf-8")))
        regel = "".join(re.findall(r"(?:^|\})\.hilfe-pop\{([^}]*)\}", text))
        self.assertIn("height:calc-size(fit-content,round(up,size,2px))", regel)
        self.assertIn("bottom:mod(100vh,2px)", regel)


if __name__ == "__main__":
    unittest.main()


class SafariErsatz(unittest.TestCase):
    """02.12.2026, Befund am iPhone: Safari kennt calc-size() nicht und verwirft die ganze Deklaration. Ohne Ersatzzeile davor galt für
    „Heute“ die feste Breite der runden Knöpfe, der Text lief über den Pfeil. Jede calc-size-Deklaration braucht im selben Block davor
    dieselbe Eigenschaft ohne calc-size."""

    def test_calc_size_hat_ersatz(self):
        """Je Regelblock: vor `eig:calc-size(` steht `eig:` mit einem Wert ohne calc-size."""
        fehlt = []
        for pfad in css_dateien():
            with open(pfad, encoding="utf-8") as f:
                text = ohne_kommentare(f.read())
            for block in re.findall(r"\{([^{}]*)\}", text):
                for m in re.finditer(r"([\w-]+)\s*:\s*calc-size\(", block):
                    davor = block[:m.start()]
                    if not re.search(rf"(^|[;{{\s]){re.escape(m.group(1))}\s*:(?!\s*calc-size)", davor):
                        fehlt.append(f"{os.path.basename(pfad)}: {m.group(1)} in „{block.strip()[:60]}…“")
        self.assertEqual([], fehlt)


class KachelPaareAufGanzenPixeln(unittest.TestCase):
    """Befund 2 der Design-Abdeckung (05.12.2026): Zwei kleine Kacheln je Reihe (seiten/start.css .dash) wachsen gleich; ist die Breite der Übersicht
    minus Lücke ungerade, liegt jede Hälfte auf einem halben Pixel (375 px: (343 − 16) / 2 = 163,5). Der Spaltenabstand nimmt das übrige Pixel auf."""

    def test_spaltenabstand_gleicht_ungerade_breite_aus(self):
        """.dash setzt column-gap aus --karte-luecke plus mod(…, 2px) über die Breite (100 %), nach einer Ersatzzeile ohne mod() für alte Browser."""
        text = ohne_kommentare((pathlib.Path(WEB) / "seiten" / "start.css").read_text(encoding="utf-8"))
        regel = re.search(r"(?:^|\})\s*\.dash\{([^}]*)\}", text).group(1)
        self.assertRegex(regel, r"column-gap:\s*calc\(\s*var\(--karte-luecke\)\s*\+\s*mod\(\s*100%\s*-\s*var\(--karte-luecke\)\s*,\s*2px\s*\)\s*\)")
