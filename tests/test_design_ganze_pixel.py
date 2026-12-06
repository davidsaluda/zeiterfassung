# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die Oberfläche liegt auf ganzen Pixeln (Regel des Entwicklers 02.12.2026, Anlass: Fleck am Knopf „Heute“ bei 1920 px dunkel).

Auf einem halben Pixel zeichnete Chrome die Glas-Kante von .jahr je Aufnahme anders (bistabiler Fleck). Darum gilt überall: Kanten (links, rechts,
oben, Breite) sind ganze Pixel. Halbe Pixel werden auf den nächsten ganzen aufgerundet (round(up, …, 1px)), zentral statt je Element:
Zeilenhöhen als Faktor über die Variable --zh (grundlage.css), nie als bloße Zahl; Maße nach Fenster- oder Containergröße (vh, vw, cqi) gerundet."""
import os
import pathlib
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app")]
from test_gegen_leisten import MIT_CHROME, messen  # noqa: E402
from webtext import WEB  # noqa: E402

BREITEN = (375, 390, 430, 768, 1280, 1366, 1920)   # Prüfbreiten der Design-Prüfung und eine verbreitete Laptop-Breite
DESIGNS = ("handy", "web")
KANTEN = ("l", "r", "t", "w")
WEB_AB = 900                                                                 # px: darunter zeigt die App das Handy-Design (darstellung.js weitMq)
TEILE = ("kopf", "seite", "nav", "kopfleiste", "heute", "menue", "schnell", "jahr", "fab")   # Rahmen, Leisten und Glas-Flächen der Mini-Seite (test_gegen_leisten.MESSUNG); Textknöpfe sind ausgenommen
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
        """Bei geraden Fensterbreiten ist die Hülle neben der 311 px breiten Leiste ungerade; die Mitte darf trotzdem nicht auf einem halben Pixel liegen."""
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
