# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kontrast im Hell-Modus (Analyse 16.12.2026, Funde 1, 2, 3, 5): liest die Regeln aus grundlage.css, löst die Token je Modus auf und rechnet
das Verhältnis nach WCAG. Der Dunkel-Modus behält bei den Funden 1, 3 und 5 seine bisherigen Werte (Gegenprobe), nur der Hover (Fund 2) gilt für beide."""
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_akzentfarben import (AKZENTE, SCHRIFT_DUNKEL, SCHRIFT_DUNKEL_AB, TEXT, akzent_schrift, farbmix,  # noqa: E402
                               karte, knopf_farbe, kontrast, leuchtdichte, schimmer_anteil)

CSS = os.path.join(HIER, "..", "app", "web", "grundlage.css")
GRUND_HELL = "#e8eaf0"            # dunkelster Grundton hell (--bg-unten)
KARTE_UEBER_FLECK = "#fbeee0"     # Glas-Karte über dem Aurora-Gegenfleck, ungünstigster Punkt für Rot (Analyse Fund 1)
TOENUNG = 0.14                    # Anteil von --mut bzw. --acc in den Knopf-Flächen am Handy
SEL_HINWEIS = ".hinweis.rot"
SEL_HOVER = "body[data-design=web] button.prim:hover"
SEL_KOPF = "body[data-design=handy] .kopf button"
SEL_HEUTE = "body[data-design=handy] .heute-knopf"
SEL_OFFEN = ".prognose.offen"
# Werte vor der Korrektur im Dunkel-Modus: dort waren sie lesbar, die Bild-Referenzen des Dunkel-Modus bleiben gültig
DUNKEL_BISHER = {SEL_HINWEIS: "#ff6b61", SEL_KOPF: "color-mix(in srgb,var(--mut) 14%,transparent)",
                 SEL_HEUTE: "color-mix(in srgb,var(--acc) 14%,transparent)"}


def _css() -> str:
    """Inhalt von grundlage.css."""
    with open(CSS, encoding="utf-8") as f:
        return f.read()


def _token(block: str) -> dict:
    """Custom Properties eines Regelblocks als {Name: Wert}."""
    return {n: w.strip() for n, w in re.findall(r"(--[\w-]+):([^;]+?)(?=;|$)", block)}


def token(modus: str) -> dict:
    """Token im Modus: Hell-Satz an :root, dunkel darüber der Dunkel-Satz aus @media screen."""
    css = _css()
    hell = _token(re.search(r":root\{color-scheme:light;(.*?)\}\s*@media screen", css, re.S).group(1))
    if modus == "dunkel":
        hell.update(_token(re.search(r":root\[data-theme=dark\]\{(.*?)\}\}", css, re.S).group(1)))
    return hell


def regel(selektor: str, eigenschaft: str) -> str:
    """Wert einer Eigenschaft in der Regel mit genau diesem Selektor (ohne !important); leer, wenn sie fehlt."""
    for block in re.findall(r"(?:^|[}\s])" + re.escape(selektor) + r"\{([^}]*)\}", _css()):
        m = re.search(r"(?:^|;)" + re.escape(eigenschaft) + r":([^;]+)", block)
        if m:
            return m.group(1).replace("!important", "").strip()
    return ""


def aufloesen(wert: str, tok: dict) -> str:
    """Folgt var(--x) bis zu einem Wert, der kein reiner Verweis ist."""
    while (m := re.fullmatch(r"var\((--[\w-]+)(?:,.*)?\)", wert)):
        wert = tok[m.group(1)]
    return wert


def farbe(wert: str, tok: dict) -> str:
    """Aufgelöste Farbe als #rrggbb (Kurzform #fff ausgeschrieben, wie die Farbhelfer sie brauchen)."""
    c = aufloesen(wert, tok)
    return "#" + "".join(z * 2 for z in c[1:]) if re.fullmatch(r"#[0-9a-fA-F]{3}", c) else c


def schrift_auf(c: str) -> str:
    """--acc-t wie schriftAufFarbe in darstellung.js."""
    return SCHRIFT_DUNKEL if leuchtdichte(c) > SCHRIFT_DUNKEL_AB else "#ffffff"


def flaeche_hell(ausdruck: str, farbe: str, c: str) -> str:
    """Fläche eines color-mix(…,X 14%,Y) im Hell-Modus über dem Verlauf mit dem Akzent c: Y=transparent liegt auf dem Seitengrund, Y=var(--card) auf der Karte."""
    m = re.fullmatch(r"color-mix\(in srgb,\s*var\(--[\w-]+\) 14%,\s*(transparent|var\(--card\))\)", ausdruck)
    if not m:
        raise AssertionError(f"unerwartete Fläche: {ausdruck}")
    unten = farbmix(GRUND_HELL, c, schimmer_anteil(c, False) / 100) if m.group(1) == "transparent" else karte(c, False)
    return farbmix(unten, farbe, TOENUNG)


class KontrastHell(unittest.TestCase):
    """Die Funde 1, 2, 3, 5 halten im Hell-Modus 4,5:1, der Hover in beiden Modi."""

    def test_hinweis_rot_lesbar_auf_karte(self):
        """Fund 1: roter Hinweis (Attest fehlt) war fest #ff6b61, auf heller Karte 2,4:1."""
        farbe = aufloesen(regel(SEL_HINWEIS, "color"), token("hell"))
        for grund in ("#ffffff", KARTE_UEBER_FLECK):
            self.assertGreaterEqual(kontrast(farbe, grund), TEXT, f"{farbe} auf {grund}")

    def test_hauptknopf_hover_ohne_aufhellen(self):
        """Fund 2: brightness(1.08) hellte den Knopf unter 4,5:1 auf; jetzt dunkler gemischt, für alle 6 Akzente."""
        self.assertEqual(regel(SEL_HOVER, "filter"), "")
        m = re.fullmatch(r"color-mix\(in srgb,var\(--acc-k\) (\d+)%,#000\)", regel(SEL_HOVER, "background"))
        self.assertTrue(m, regel(SEL_HOVER, "background"))
        for name, c in AKZENTE.items():
            flaeche = farbmix(knopf_farbe(c), "#000000", 1 - int(m.group(1)) / 100)
            self.assertGreaterEqual(kontrast(schrift_auf(c), flaeche), TEXT, name)

    def test_kopf_pfeile_handy_lesbar(self):
        """Fund 5: Blätter-Pfeile ‹ › lagen mit 14 % --mut auf dem getönten Seitengrund."""
        tok = token("hell")
        ausdruck = aufloesen(regel(SEL_KOPF, "background"), tok)
        for name, c in AKZENTE.items():
            flaeche = flaeche_hell(ausdruck, aufloesen(tok["--mut"], tok), c)
            self.assertGreaterEqual(kontrast(akzent_schrift(c, False), flaeche), TEXT, name)

    def test_heute_knopf_handy_lesbar(self):
        """Fund 3: „Heute“ am Handy lag mit 14 % Akzent auf dem getönten Seitengrund."""
        ausdruck = aufloesen(regel(SEL_HEUTE, "background"), token("hell"))
        for name, c in AKZENTE.items():
            flaeche = flaeche_hell(ausdruck, c, c)
            self.assertGreaterEqual(kontrast(akzent_schrift(c, False), flaeche), TEXT, name)


class PrognoseOffenNeutral(unittest.TestCase):
    """Prognose ohne Tempo (ende_offen): neutrale Fläche statt der grünen Grundfarbe; alle Schriften im Kasten (Text, Etikett, Kacheln samt Rot und
    Zeiger darüber, Knopf „Automatisch“) halten in beiden Modi 4,5:1 (Sichtung 17.12.2026)."""
    ANTEIL = 0.08                   # Anteil --mut in der Fläche
    KACHEL, KACHEL_ZEIGER = 0.07, 0.14   # Anteil --tx in .varianten button und :hover

    def test_neutral_und_lesbar(self):
        """Fläche = 8 % --mut auf --card-fest; jede Schrift auf ihrer Fläche (Kacheln und Auto-Knopf liegen auf dem Kasten)."""
        self.assertEqual(regel(SEL_OFFEN, "background"), f"color-mix(in srgb,var(--mut) {round(self.ANTEIL * 100)}%,var(--card-fest))")
        etikett = regel(SEL_OFFEN + ">span", "color")
        self.assertEqual(etikett, "var(--tx-2)")
        for modus in ("hell", "dunkel"):
            tok = token(modus)
            kasten = farbmix(farbe("var(--card-fest)", tok), farbe("var(--mut)", tok), self.ANTEIL)
            kachel = {f"Kachel {n}": farbmix(kasten, farbe("var(--tx)", tok), a) for n, a in (("ruhig", self.KACHEL), ("Zeiger", self.KACHEL_ZEIGER))}
            paare = [("Text", "var(--tx)", kasten), ("Etikett", etikett, kasten), ("Titel und Automatisch", "var(--mut)", kasten),
                     ("Automatisch gewählt", "var(--tx)", farbmix(kasten, farbe("var(--acc)", tok), TOENUNG))]
            paare += [(f"{n} {s}", s, f) for n, f in kachel.items() for s in ("var(--tx)", "var(--mut)", "var(--rot-t)")]
            for name, schrift, flaeche in paare:
                with self.subTest(modus=modus, teil=name):
                    self.assertGreaterEqual(kontrast(farbe(schrift, tok), flaeche), TEXT)


class DunkelUnveraendert(unittest.TestCase):
    """Gegenprobe: Im Dunkel-Modus bleiben die Funde 1, 3, 5 bei ihren bisherigen Werten."""

    def test_dunkel_wie_bisher(self):
        """Hinweis-Rot, Kopf-Knöpfe und Heute-Knopf lösen dunkel auf den alten Wert auf."""
        tok = token("dunkel")
        for selektor, bisher in DUNKEL_BISHER.items():
            eigenschaft = "color" if selektor == SEL_HINWEIS else "background"
            with self.subTest(selektor):
                self.assertEqual(aufloesen(regel(selektor, eigenschaft), tok), bisher)


if __name__ == "__main__":
    unittest.main()
