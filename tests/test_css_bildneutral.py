# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""CSS bildneutral aufgeräumt (Plan 09.12.2026, T4: D6, D7, D10, D13, D25): Obergrenzen, die nicht wieder wachsen dürfen.

Jede Grenze ist der Stand nach dem Aufräumen. Ein Literal mit demselben Wert wie ein festes Token (Radius, Dauer) gehört aufs Token,
der Dunkel-Farbsatz steht nur einmal, reduzierte Bewegung steht in einem Block."""
import collections
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from webtext import WEB, lesen, stile  # noqa: E402

KOMMENTAR = re.compile(r"/\*.*?\*/", re.S)
# Radien und Dauern, für die es ein festes Token an :root gibt (--r und --h wechseln je Design und fehlen darum hier)
RADIUS_TOKEN = {"10px": "--r-klein", "12px": "--rr", "16px": "--r-mittel", "26px": "--r-gross", "30px": "--r-blatt", "999px": "--r-pille"}
DAUER_TOKEN = {".12s": "--dauer-1", "120ms": "--dauer-1", ".2s": "--dauer-2", "200ms": "--dauer-2", ".32s": "--dauer-3", "320ms": "--dauer-3"}
GRENZE_WICHTIG = 81          # !important im ganzen Stil (vorher 81)
GRENZE_PAARE = 10            # Selektoren mit je einer Regel für Web und Handy (D25, vorher 12)
GRENZE_PRIM = 4              # Regeln mit button.prim (vorher 6, Knopf-Bausatz D6: 5)
GRENZE_RADIUS = 29           # border-radius als Literal ohne var() (vorher 62)
GRENZE_DAUER = 12            # Übergangs- und Animationsdauern als Literal (vorher 15)
GRENZE_MEHRFACH = 118        # Regeln mit einem Selektor, der im selben Kontext derselben Datei noch eine Regel hat (N4, vorher 157; jahr.css bleibt getrennt, Tests prüfen dort den Wortlaut)


def stil() -> str:
    """Gebündelter Stil der Oberfläche ohne Kommentare und Leerraum."""
    return re.sub(r"\s+", "", KOMMENTAR.sub("", lesen("style.css")))


def grundlage() -> str:
    """grundlage.css ohne Kommentare und Leerraum."""
    return re.sub(r"\s+", "", KOMMENTAR.sub("", lesen("grundlage.css")))


class CssBildneutral(unittest.TestCase):
    """Obergrenzen für Literale und doppelte Regeln."""

    def test_radius_mit_token_steht_als_token(self):
        """Kein border-radius als bloßer Wert, für den es ein festes Token gibt."""
        css = stil()
        for wert, token in RADIUS_TOKEN.items():
            with self.subTest(wert=wert):
                self.assertEqual(re.findall(r"border-radius:%s(?=[;}!])" % re.escape(wert), css), [], f"statt {wert}: var({token})")

    def test_dauer_mit_token_steht_als_token(self):
        """Keine Übergangs- oder Animationsdauer als bloßer Wert, für den es ein --dauer-Token gibt."""
        css = stil()
        for wert, token in DAUER_TOKEN.items():
            with self.subTest(wert=wert):
                treffer = re.findall(r"(?:transition|animation)(?:-duration)?:[^;}]*?(?<![\d.])%s(?=[\s,;}!])" % re.escape(wert), css)
                self.assertEqual(treffer, [], f"statt {wert}: var({token})")

    def test_obergrenze_literale(self):
        """Radien und Dauern als bloße Zahl werden nicht mehr: Obergrenzen nach dem Aufräumen."""
        css = stil()
        self.assertLessEqual(len(re.findall(r"border-radius:(?!var\()[^;}]*\d", css)), GRENZE_RADIUS)
        self.assertLessEqual(len(re.findall(r"(?:transition|animation)(?:-duration)?:[^;}]*?\d*\.?\d+m?s", css)), GRENZE_DAUER)

    def test_obergrenze_important(self):
        """!important wächst nicht (die Kappung bei reduzierter Bewegung bleibt, siehe grundlage.css)."""
        self.assertLessEqual(stil().count("!important"), GRENZE_WICHTIG)

    def test_obergrenze_button_prim(self):
        """Knopf-Regeln gebündelt: höchstens GRENZE_PRIM Regeln nennen button.prim."""
        self.assertLessEqual(len(re.findall(r"button\.prim[,{:]", stil())), GRENZE_PRIM)

    def test_karte_nur_einmal_im_grundsatz(self):
        """Die Grundregel der Karte (Fläche, Rand, Abstand) steht einmal (body[data-design] .card); eine zweite ohne Design wurde immer überdeckt."""
        self.assertNotRegex(grundlage(), r"(?:^|})\.card\{[^}]*background:")

    def test_reduzierte_bewegung_ein_block(self):
        """Reduzierte Bewegung steht in einem Block am Ende von grundlage.css; dort gehen die Dauer-Token auf 0."""
        css = grundlage()
        self.assertEqual(css.count("prefers-reduced-motion"), 1)
        block = css[css.index("@media(prefers-reduced-motion:reduce){"):]
        self.assertIn(":root{--dauer-1:0ms;--dauer-2:0ms;--dauer-3:0ms}", block)
        for regel in ("#sync-symbol.sync-laeuftsvg{animation:none;opacity:.5}", "body:not(.gestartet).lade:not(.klein)::after{animation:none}",
                      "#rueck:not([hidden]){animation:none}", "@starting-style{#blatt.auf.inh,body[data-design=handy]#blatt.auf.inh{transform:none}}"):
            with self.subTest(regel=regel):
                self.assertIn(regel, block)

    def test_dunkel_satz_nur_einmal(self):
        """Der Dunkel-Farbsatz steht einmal (:root[data-theme=dark]); „Automatisch“ setzt data-theme nach dem System (browserpruefung.js
        vor dem ersten Zeichnen, danach darstellung()), ein zweiter Satz über prefers-color-scheme entfällt."""
        css = grundlage()
        self.assertEqual(css.count(":root[data-theme=dark]{"), 1)
        self.assertNotIn("prefers-color-scheme", css)
        self.assertNotIn('removeAttribute("data-theme")', lesen("darstellung.js"))

    def test_blatt_ecken_als_token(self):
        """Web und Handy unterscheiden die Ecken des Blatts nur über --blatt-ecken (D25): eine Regel setzt den Radius."""
        css = grundlage()
        self.assertEqual(len(re.findall(r"#blatt\.inh\{[^}]*border-radius:", css)), 1)
        self.assertIn("body[data-design=web]{--r:26px;", css)
        self.assertRegex(css, r"body\[data-design=web\]\{[^}]*--blatt-ecken:var\(--r-blatt\)")
        self.assertRegex(css, r"body\[data-design=handy\]\{[^}]*--blatt-ecken:var\(--r-blatt\)var\(--r-blatt\)00[;}]")


def design_paare(css: str) -> set:
    """Selektoren, die je eine Regel unter body[data-design=web] und body[data-design=handy] haben (D25: besser ein Selektor mit Token)."""
    gesehen = {}
    for selektoren, _ in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for s in selektoren.split(","):
            m = re.match(r"body\[data-design=(web|handy)\](.*)", s.strip())
            if m:
                gesehen.setdefault(m.group(2), set()).add(m.group(1))
    return {s for s, designs in gesehen.items() if len(designs) == 2 and s}


class KnopfBausatz(unittest.TestCase):
    """Knopf-Bausatz (D6) und Web/Handy-Paare als Token (D25): Maße stehen als Token in den Design-Blöcken, Varianten in einem Block."""

    def test_knopf_masse_als_token(self):
        """Grundknopf nimmt Innenabstand und Radius aus --knopf-pad und --knopf-r; das Handy setzt nur das Token des Hauptknopfs."""
        css = grundlage()
        self.assertRegex(css, r":root\{[^}]*--knopf-pad:9px14px;")
        self.assertRegex(css, r":root\{[^}]*--knopf-r:var\(--rr\)")
        self.assertRegex(css, r"button,\.btn\{[^}]*border-radius:var\(--knopf-r\);padding:var\(--knopf-pad\)")
        self.assertRegex(css, r"body\[data-design=handy\]\{[^}]*--knopf-pad-prim:12px18px")
        self.assertNotIn("body[data-design=handy]button.prim", css)

    def test_varianten_in_einem_block(self):
        """Gefahr (.gef/.gefahr) und Text (.leise/.text) haben je eine Regel; neue Namen sind Aliase der alten."""
        css = grundlage()
        self.assertIn("button.gef,.btn.gef,button.gefahr,.btn.gefahr{", css)
        self.assertIn("button.leise,.btn.leise,button.text,.btn.text{", css)
        self.assertRegex(css, r"button\.prim,\.btn\.prim\{[^}]*padding:var\(--knopf-pad-prim\)")

    def test_paare_als_token(self):
        """Hauptbereich und Tageszeile: ein Selektor für beide Designs, der Unterschied steht als Token."""
        css = grundlage()
        for sel, tok in (("main", "--main-pad"), (".tag", "--tag-pad")):
            with self.subTest(sel=sel):
                self.assertIn("body[data-design]%s{" % sel, css)
                self.assertRegex(css, r"body\[data-design=web\]\{[^}]*%s:" % tok)
                self.assertRegex(css, r"body\[data-design=handy\]\{[^}]*%s:" % tok)

    def test_obergrenze_paare(self):
        """Web/Handy-Paare werden nicht mehr (Obergrenze nur senken)."""
        self.assertLessEqual(len(design_paare(grundlage())), GRENZE_PAARE)


# Kurzformen und die Langformen, die sie mitsetzen (eine spätere Kurzform überdeckt eine frühere Langform)
KURZFORMEN = {"border": r"border-(?:top|right|bottom|left|width|style|color)(?:-(?:width|style|color))?",
              "padding": r"padding-(?:top|right|bottom|left|block|inline)(?:-(?:start|end))?",
              "margin": r"margin-(?:top|right|bottom|left|block|inline)(?:-(?:start|end))?",
              "background": r"background-(?:color|image)", "inset": r"top|right|bottom|left", "gap": r"row-gap|column-gap",
              "border-radius": r"border-[a-z-]+-radius", "flex": r"flex-(?:grow|shrink|basis)", "overflow": r"overflow-[xy]"}


def regeln_mit_kontext(css: str) -> list:
    """(Kontext, Selektor, Inhalt) je Regel ohne Kommentare; Kontext = Köpfe der umschließenden @-Regeln."""
    aus, stapel, puffer = [], [], ""
    for teil in re.findall(r"[{}]|[^{}]+", KOMMENTAR.sub("", css)):
        if teil == "{":
            stapel.append(" ".join(puffer.split()))
        elif teil == "}":
            kopf = stapel.pop()
            if not kopf.startswith("@"):
                aus.append((tuple(stapel), kopf, puffer))
        else:
            puffer += teil
            continue
        puffer = ""
    return aus


def deklarationen(inhalt: str) -> list:
    """(Eigenschaft, Wert) je Deklaration eines Regelinhalts."""
    return [tuple(x.strip() for x in d.split(":", 1)) for d in inhalt.split(";") if ":" in d]


def ueberdeckt(spaeter: str, frueher: str) -> bool:
    """True, wenn die spätere Eigenschaft die frühere ganz setzt (gleich oder ihre Kurzform)."""
    return spaeter == frueher or bool(spaeter in KURZFORMEN and re.fullmatch(KURZFORMEN[spaeter], frueher))


def tote_deklarationen(css: str) -> list:
    """Deklarationen einer Regel mit einem Selektor, die eine spätere Regel im selben Kontext mit demselben Selektor (oder
    body[data-design] statt body[data-design=web|handy], gleiche Spezifität) immer überschreibt; eigene Eigenschaften (--…) ausgenommen."""
    regeln, funde = regeln_mit_kontext(css), []
    for i, (kontext, kopf, inhalt) in enumerate(regeln):
        if "," in kopf:
            continue
        gleich = {kopf, re.sub(r"body\[data-design=(?:web|handy)\]", "body[data-design]", kopf)}
        for name, wert in deklarationen(inhalt):
            wichtig = "!important" in wert
            if name.startswith("--"):
                continue
            for kontext2, kopf2, inhalt2 in regeln[i + 1:]:
                if kontext2 == kontext and gleich & {" ".join(s.split()) for s in kopf2.split(",")} and any(
                        ueberdeckt(n2, name) and ("!important" in w2 or not wichtig) for n2, w2 in deklarationen(inhalt2)):
                    funde.append(f"{kopf} {{{name}:{wert}}}")
                    break
    return funde


class ToteDeklarationen(unittest.TestCase):
    """Zeilenregeln zusammengeführt (N4, Rest aus T4 D6/D25): keine Deklaration, die eine spätere Regel mit demselben Selektor immer überschreibt."""

    def test_keine_tote_deklaration(self):
        """Je Stildatei: nichts, was ohnehin überschrieben wird (bildneutral entfernt, die spätere Regel gilt weiter)."""
        for name in stile(WEB):
            with self.subTest(datei=name):
                self.assertEqual(tote_deklarationen(lesen(name)), [])

    def test_obergrenze_mehrfache_selektoren(self):
        """Nachgeschobene Zeilenregeln stehen in der Regel ihres Selektors; Obergrenze nur senken."""
        zahl = 0
        for name in stile(WEB):
            je_selektor = collections.Counter((kontext, kopf) for kontext, kopf, _ in regeln_mit_kontext(lesen(name)) if "," not in kopf)
            zahl += sum(n for n in je_selektor.values() if n > 1)
        self.assertLessEqual(zahl, GRENZE_MEHRFACH)

    def test_tote_deklaration_wird_erkannt(self):
        """Gegenprobe: gleiche Eigenschaft, Kurzform, Design-Allgemeinform und !important."""
        css = (".a{color:red;padding-top:1px;margin:0}.a{color:blue;padding:2px}@media print{.a{margin:1px}}"
               "body[data-design=web] .b{gap:1px}body[data-design] .b{gap:2px}.c{width:1px!important}.c{width:2px}")
        self.assertEqual(tote_deklarationen(css), [".a {color:red}", ".a {padding-top:1px}", "body[data-design=web] .b {gap:1px}"])


if __name__ == "__main__":
    unittest.main()
