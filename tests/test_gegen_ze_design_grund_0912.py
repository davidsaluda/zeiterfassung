# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu „Design-Grundlage“ (Plan 09.12.2026, Welle 3; design.md D6/D25, D8, D9, D17), nur aus Auftrag und CLAUDE.md.

Geprüft wird statisch an den gebündelten Stilen (webtext.lesen("style.css")), an einstellungen_aussehen.js und pruef_design.mjs, die
Akzentfarben mit einem Lauf von darstellung() in node (Attrappen für DOM und Speicher). Das Bild selbst prüft der Design-Lauf.
Der Auftrag ändert nur Stile, Akzent-Paare und die Karte „Kacheln anpassen“: Grenzfälle des Rechenkerns (Jahreswechsel, Schaltjahr,
Feiertage, Teilzeit/Elternzeit, 0 Minuten, Mitternacht) und Routen (JSON-Kopf, Origin, Fehler ohne Echo) berührt er nicht.
Grenzfälle hier: hell und dunkel, alle 6 Akzente, Web und Handy, Gelb als hellste Farbe, Tastatur ohne Ziehen, erste und letzte Zeile,
Windows-Kontrastmodus (forced-colors) und erhöhter Kontrast (prefers-contrast:more), Obergrenzen, die nur sinken dürfen."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, lesen  # noqa: E402
from test_akzentfarben import AKZENTE, GRUND_DUNKEL, GRUND_HELL, SCHRIFT_DUNKEL, akzent_flaeche, kontrast  # noqa: E402

NODE = shutil.which("node")
WURZEL = os.path.join(WEB, "..", "..")
PRUEF_DESIGN = os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_design.mjs")
BILDNEUTRAL = os.path.join(HIER, "test_css_bildneutral.py")

# ---- Grundlinie vor dem Auftrag (Stand b1f5337fd, merge-0912), gemessen am 10.12.2026 ohne Kommentare; Obergrenzen dürfen nur sinken
BILDNEUTRAL_GRENZEN = {"GRENZE_WICHTIG": 81, "GRENZE_PRIM": 5, "GRENZE_RADIUS": 29, "GRENZE_DAUER": 12}
DESIGN_HANDY_VORHER = 167             # Vorkommen von body[data-design=handy] im ganzen Stil (N4 tote Deklarationen und Zeilenregeln: 171 -> 167); 156 -> 171 (Sichtung 11.12.2026: schmaler Quote-Kopf am Handy bei jeder Kartenbreite, 7 Regeln, und Ausnahme in den 8 Regeln ab 400/560 px Container; eine Container-Abfrage kennt das Design nicht)
DESIGN_WEB_VORHER = 111               # Vorkommen von body[data-design=web] im ganzen Stil (N4: 113 -> 111)
# ---- Vorgaben des Auftrags
KNOPF_TOKEN = ("--knopf-pad", "--knopf-r")
KNOPF_BAUSATZ = ("prim", "sek", "text", "gefahr")
TOUCH_MIN = 44                        # px, Tippfläche
ANORDNEN_ZEILE = 52                   # px, Zeilenhöhe der Liste „Kacheln anpassen“
TEXT_AA, BEDIEN_AA = 4.5, 3.0         # WCAG AA
GELB = "#ffcc00"                      # kein Akzent mehr (ENTFERNT), aber die Regel „Gelb mit Dunkeltext“ gilt für den Helfer
KONTRAST_TOKEN = ("--line", "--knopf-rand", "--tx-3")
DUNKEL_KENNUNG = "--card-fest:#15171d"     # Merkmal des Dunkel-Satzes in grundlage.css
SYSTEMFARBE = re.compile(r"\b(Canvas|CanvasText|Highlight|HighlightText|GrayText|ButtonText|ButtonFace|ButtonBorder|LinkText|Mark|MarkText|Field|FieldText|AccentColor|AccentColorText)\b")
# Teile mit Bedeutung über Farbe, die forced-colors abdecken muss (D17): Name -> Muster für den Selektor
FORCED_ZIELE = {
    "Ring Fortschritt": r"\.fort\b", "Ring Bahn": r"\.bahn\b", "Gleitzeit-Linie": r"\.linie\b", "Grenzen": r"\.grenze\b",
    "Säulen": r"\.balken\b", "Monatszellen": r"\.kz\b", "Prognose": r"\.prognose\b", "Demo-Hinweis": r"\.demo-band\b"}
SCHALTER = ".zeile>input[type=checkbox]:checked"     # Schalter (Häkchen als Schiebeschalter)
PILLE = ".tage-wahl label:has(input:checked)"        # gewählte Pille (Arbeitstage)
KNOPF = "button.prim"


def ohne_kommentare(css: str) -> str:
    """CSS ohne Kommentare und mit Leerraum auf ein Zeichen gekürzt."""
    return re.sub(r"\s+", " ", re.sub(r"/\*.*?\*/", "", css, flags=re.S))


def stil() -> str:
    """Alle Stile der Oberfläche (Ladereihenfolge) ohne Kommentare."""
    return ohne_kommentare(lesen("style.css"))


def regeln(css: str, kontext: str = ""):
    """Liefert (Kontext, Selektor, Inhalt) je Regel; Kontext ist die umgebende @-Regel (leer auf oberster Ebene). Klammern werden gezählt."""
    i = 0
    while i < len(css):
        auf = css.find("{", i)
        if auf < 0:
            return
        kopf, tiefe, j = css[i:auf].strip(), 1, auf + 1
        while j < len(css) and tiefe:
            tiefe += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        inhalt = css[auf + 1:j - 1]
        if kopf.startswith("@media") or kopf.startswith("@supports") or kopf.startswith("@container") or kopf.startswith("@layer"):
            yield from regeln(inhalt, f"{kontext} {kopf}".strip())
        else:
            yield kontext, kopf, inhalt
        i = j


def media_bloecke(css: str, muster: str) -> list:
    """Regeln (Selektor{Inhalt}) aller @media-Blöcke, deren Bedingung muster (Regex, ohne Leerraum gelesen) erfüllt."""
    return [f"{s}{{{b}}}" for k, s, b in regeln(css) if re.search(muster, k.replace(" ", ""))]


def selektoren(kopf: str) -> list:
    """Einzelne Selektoren einer Selektorliste (Kommas in Klammern bleiben)."""
    teile, tiefe, start = [], 0, 0
    for i, z in enumerate(kopf):
        tiefe += {"(": 1, ")": -1}.get(z, 0)
        if z == "," and not tiefe:
            teile.append(kopf[start:i].strip())
            start = i + 1
    return teile + [kopf[start:].strip()]


def wert(inhalt: str, eigenschaft: str):
    """Letzter Wert einer Eigenschaft im Regelinhalt oder None."""
    treffer = re.findall(r"(?:^|;)\s*%s\s*:\s*([^;]+)" % re.escape(eigenschaft), inhalt)
    return treffer[-1].strip() if treffer else None


def fuellung(css: str, ziel: str):
    """Variable der Füllung (background) aus der letzten Regel oberster Ebene, die ziel trifft (auch mit vorangestelltem body[data-design…])."""
    gefunden = None
    for kontext, kopf, inhalt in regeln(css):
        if kontext or not any(s.replace(" ", "").endswith(ziel.replace(" ", "")) for s in selektoren(kopf)):
            continue
        hg = wert(inhalt, "background") or wert(inhalt, "background-color")
        if hg and "var(" in hg:
            gefunden = re.search(r"var\(\s*(--[\w-]+)", hg).group(1)
    return gefunden


def textfarbe(css: str, ziel: str):
    """Variable der Schrift (color) aus der letzten Regel oberster Ebene, die ziel trifft."""
    gefunden = None
    for kontext, kopf, inhalt in regeln(css):
        if not kontext and any(s.replace(" ", "").endswith(ziel.replace(" ", "")) for s in selektoren(kopf)):
            c = wert(inhalt, "color")
            if c and "var(" in c:
                gefunden = re.search(r"var\(\s*(--[\w-]+)", c).group(1)
    return gefunden


def root_token(css: str) -> dict:
    """Token aus den :root-Regeln oberster Ebene (hell, ab Werk)."""
    aus = {}
    for kontext, kopf, inhalt in regeln(css):
        if not kontext and kopf == ":root":
            aus.update(dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+)", inhalt)))
    return aus


def darstellung_lauf(akzente) -> dict:
    """Ruft darstellung() aus darstellung.js in node für jeden Akzent hell und dunkel auf; Rückgabe {„hell-blau“: {Variable: Wert}} oder Fehlertext."""
    programm = r"""const fs = require("fs"), vm = require("vm"); const quelle = fs.readFileSync(process.argv[1], "utf8");
      let props = {}, modus = "hell", farbe = "blau"; const leer = () => null;
      const el = {style: {setProperty: (k, v) => { props[k] = v; }}, dataset: {}, removeAttribute: leer, setAttribute: leer};
      const ctx = vm.createContext({document: {documentElement: el, body: {dataset: {}}, querySelectorAll: () => [], querySelector: leer, getElementById: leer, cookie: ""},
        window: {matchMedia: () => ({matches: false, addEventListener: leer})}, speicher: {l: (k, v) => k === "ho_farbe" ? modus : k === "ho_akzent" ? farbe : k === "ho_hintergrund" ? "verlauf" : v, s: leer},
        zeitSpalteAnpassen: leer, schnellSymbole: leer, einstellungKeks: leer, $: leer, sym: () => ""});
      vm.runInContext(quelle + "\nif (typeof symbolFarbe === 'function') symbolFarbe = () => {}; this.d = darstellung; this.s = schriftAufFarbe; this.k = knopfFarbe;", ctx);
      const aus = {gelb: [ctx.s(process.argv[3]), ctx.k(process.argv[3])]};
      for (const m of ["hell", "dunkel"]) for (const f of JSON.parse(process.argv[2])) { modus = m; farbe = f; props = {}; ctx.d(); aus[m + "-" + f] = props; }
      console.log(JSON.stringify(aus));"""
    lauf = subprocess.run([NODE, "-e", programm, os.path.join(WEB, "darstellung.js"), json.dumps(list(akzente)), GELB],
                          capture_output=True, text=True, encoding="utf-8")
    return json.loads(lauf.stdout) if lauf.returncode == 0 else {"fehler": lauf.stderr[-400:]}


def aufloesen(name: str, props: dict, token: dict, tiefe: int = 0):
    """Wert einer Variablen als #rrggbb: erst aus darstellung(), dann aus :root; var()-Ketten werden verfolgt. None, wenn kein Hex-Wert."""
    w = props.get(name, token.get(name))
    if w is None or tiefe > 5:
        return None
    w = w.strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", w):
        w = "#" + "".join(z * 2 for z in w[1:])
    if re.fullmatch(r"#[0-9a-fA-F]{6}", w):
        return w.lower()
    v = re.match(r"var\(\s*(--[\w-]+)", w)
    return aufloesen(v.group(1), props, token, tiefe + 1) if v else None


class KurzTest(unittest.TestCase):
    """Regex-Prüfungen mit kurzer Meldung: unittest gäbe sonst den ganzen Stil (fast 1 MB) im Fehlerfall aus."""

    def assertRegex(self, text, muster, msg=None):
        """Wie unittest, meldet aber nur das Muster."""
        self.assertTrue(re.search(muster, text), msg or f"nicht gefunden: {muster}")

    def assertNotRegex(self, text, muster, msg=None):
        """Wie unittest, meldet aber nur die Treffer."""
        self.assertEqual(re.findall(muster, text), [], msg)


class Obergrenzen(KurzTest):
    """Obergrenzen dürfen nur sinken (Auftrag: „Obergrenzen nur senken“)."""

    def test_bildneutral_grenzen_nicht_erhoeht(self):
        """Die Grenzen in test_css_bildneutral.py bleiben höchstens auf dem Stand vor dem Auftrag."""
        with open(BILDNEUTRAL, encoding="utf-8") as f:
            quelle = f.read()
        for name, vorher in BILDNEUTRAL_GRENZEN.items():
            with self.subTest(grenze=name):
                treffer = re.search(rf"^{name}\s*=\s*(\d+)", quelle, re.M)
                self.assertIsNotNone(treffer, f"{name} fehlt in test_css_bildneutral.py")
                self.assertLessEqual(int(treffer.group(1)), vorher, f"{name} erhöht")

    def test_important_nicht_mehr(self):
        """!important im ganzen Stil höchstens so oft wie vorher."""
        self.assertLessEqual(stil().count("!important"), BILDNEUTRAL_GRENZEN["GRENZE_WICHTIG"])

    def test_design_paare_nicht_mehr(self):
        """D25: Web/Handy-Paare werden Token oder ein Selektor, die Zahl der Design-Schalter wächst nicht."""
        css = stil()
        self.assertLessEqual(css.count("data-design=handy"), DESIGN_HANDY_VORHER)
        self.assertLessEqual(css.count("data-design=web"), DESIGN_WEB_VORHER)


class KnopfBausatz(KurzTest):
    """D6/D25: ein Knopf-Bausatz mit Token in einem Block, Designs setzen nur Token."""

    def test_token_im_root_block(self):
        """--knopf-pad und --knopf-r stehen im :root-Tokenblock, in ganzen Pixeln (keine halben Pixel)."""
        token = root_token(stil())
        for name in KNOPF_TOKEN:
            with self.subTest(token=name):
                self.assertIn(name, token, f"{name} fehlt im :root-Block")
                self.assertNotRegex(token[name], r"\d\.\d+px", "halbe Pixel")

    def test_token_nur_an_root_oder_data_schalter(self):
        """Die Knopf-Token werden nur an :root oder über einen data-Schalter (Design, Thema) gesetzt, nie an einzelnen Knöpfen."""
        for kontext, kopf, inhalt in regeln(stil()):
            for name in KNOPF_TOKEN:
                if re.search(rf"{name}\s*:", inhalt):
                    with self.subTest(selektor=kopf, token=name):
                        self.assertTrue(all(s == ":root" or "[data-" in s for s in selektoren(kopf)), kopf)

    def test_grundknopf_nimmt_die_token(self):
        """Die Grundregel button,.btn nimmt Innenabstand und Radius aus --knopf-pad und --knopf-r."""
        grund = [inhalt for kontext, kopf, inhalt in regeln(stil()) if not kontext and {"button", ".btn"} <= set(selektoren(kopf))]
        self.assertTrue(grund, "Grundregel button,.btn fehlt")
        self.assertRegex(grund[0], r"padding\s*:\s*var\(\s*--knopf-pad")
        self.assertRegex(grund[0], r"border-radius\s*:\s*var\(\s*--knopf-r\b")

    def test_bausatz_klassen_vorhanden(self):
        """Der Bausatz kennt .prim, .text und .gefahr (an button oder .btn); sekundär ist der Grundknopf button,.btn selbst (Kommentar Knopf-Bausatz D6)."""
        css = stil()
        for klasse in (k for k in KNOPF_BAUSATZ if k != "sek"):
            with self.subTest(klasse=klasse):
                self.assertRegex(css, rf"(?:button|\.btn)\.{klasse}(?![\w-])")

    def test_designs_setzen_am_knopf_nur_token(self):
        """Regeln body[data-design…] für die Bausatz-Knöpfe setzen nur eigene Eigenschaften (--…), keinen Innenabstand oder Radius als Wert."""
        knopf = r"(?:button|\.btn)(?:\.(?:%s))?" % "|".join(KNOPF_BAUSATZ)
        for kontext, kopf, inhalt in regeln(stil()):
            if any(re.fullmatch(rf"body\[data-design(?:=\w+)?\]\s*{knopf}", s) for s in selektoren(kopf)):
                with self.subTest(selektor=kopf):
                    for e in ("padding", "border-radius"):
                        self.assertIsNone(wert(inhalt, e), f"{kopf}: {e} als Wert statt Token")

    def test_hauptknopf_handy_in_behaeltern(self):
        """Am Handy behält der Hauptknopf in Zeilen, Knopfreihen, Karten und Bändern seinen Innenabstand (--knopf-pad-prim, wie vor D6):
        button.prim setzt eine eigene Eigenschaft auf ein Token, das nur das Handy-Design kennt; die Behälterregeln lesen sie mit ihrem
        bisherigen Wert als Rückfall (Web unverändert). Eine Regel body[data-design=handy] button.prim verbietet test_css_bildneutral."""
        alle = list(regeln(stil()))
        prim = [b for k, s, b in alle if not k and "button.prim" in selektoren(s)]
        eigen = re.search(r"(--[\w-]+)\s*:\s*var\(\s*(--[\w-]+)\s*\)", "".join(prim))
        self.assertTrue(eigen, "button.prim setzt keine eigene Eigenschaft für die Behälter")
        eigenschaft, token = eigen.groups()
        handy = "".join(b for k, s, b in alle if not k and s.strip() == "body[data-design=handy]")
        self.assertRegex(handy, rf"{token}\s*:\s*var\(--knopf-pad-prim\)")
        self.assertNotIn(token, root_token(stil()), "Token im :root-Block, dann verlöre das Web seine Behälterwerte")
        for behaelter in (".zeile>button", ".knoepfe>button", ".card>.btn", ".kein-werktag-karte>button", ".demo-band button", ".schnellwahl button"):
            with self.subTest(behaelter=behaelter):
                werte = [wert(b, "padding") for k, s, b in alle if not k and behaelter in [t.strip() for t in selektoren(s)] and wert(b, "padding")]
                self.assertTrue(werte and re.fullmatch(rf"var\({eigenschaft},\s*0 \d+px\)", werte[-1]), f"{behaelter}: {werte}")

    def test_bedienhoehe_bleibt_44(self):
        """--h bleibt mindestens 44 px (Tippfläche)."""
        h = root_token(stil()).get("--h", "")
        self.assertRegex(h, r"^\d+px$")
        self.assertGreaterEqual(int(h[:-2]), TOUCH_MIN)


@unittest.skipUnless(NODE, "node fehlt")
class AkzentPaare(KurzTest):
    """D8: je Akzent geprüfte Paare; Schalter, Pille und Knopf nehmen dieselbe Füllung."""

    @classmethod
    def setUpClass(cls):
        """Ein node-Lauf für alle Akzente und beide Modi."""
        cls.werte = darstellung_lauf(AKZENTE)
        cls.css = stil()
        cls.token = root_token(cls.css)

    def test_lauf_ohne_fehler(self):
        """darstellung() läuft mit den Attrappen durch."""
        self.assertNotIn("fehler", self.werte, self.werte.get("fehler"))

    def test_schalter_pille_knopf_einheitlich(self):
        """Gewählter Schalter, gewählte Pille und Hauptknopf haben dieselbe Füllung (vorher Schalter --acc-ui, Knopf --acc-k)."""
        knopf = fuellung(self.css, KNOPF)
        self.assertIsNotNone(knopf, "Füllung des Hauptknopfs nicht gefunden")
        for name, ziel in (("Schalter", SCHALTER), ("Pille", PILLE)):
            with self.subTest(bauteil=name):
                self.assertEqual(fuellung(self.css, ziel), knopf)

    def test_fuellung_mit_schrift_aa(self):
        """Füllung und Schrift des Hauptknopfs erreichen 4,5:1, für alle 6 Akzente hell und dunkel."""
        voll, schrift = fuellung(self.css, KNOPF), textfarbe(self.css, KNOPF)
        self.assertIsNotNone(schrift, "Schriftfarbe des Hauptknopfs nicht gefunden")
        for modus in ("hell", "dunkel"):
            for name in AKZENTE:
                with self.subTest(akzent=name, modus=modus):
                    props = self.werte.get(f"{modus}-{name}", {})
                    f, s = aufloesen(voll, props, self.token), aufloesen(schrift, props, self.token)
                    self.assertTrue(f and s, f"nicht als Farbe auflösbar: {voll}={f}, {schrift}={s}")
                    self.assertGreaterEqual(kontrast(f, s), TEXT_AA)

    def test_schalter_als_bedienelement_3_zu_1(self):
        """Der gewählte Schalter hebt sich mit 3:1 ab: die Füllung gegen Seitengrund und ungünstigste Fläche, sonst ein Rand/Schatten in einer Farbe mit 3:1."""
        regel = "".join(inhalt for kontext, kopf, inhalt in regeln(self.css)
                        if not kontext and any(s.replace(" ", "").endswith(SCHALTER.replace(" ", "")) for s in selektoren(kopf)))
        voll = fuellung(self.css, SCHALTER)
        randfarben = re.findall(r"(?:border[\w-]*|box-shadow|outline[\w-]*)\s*:[^;]*?var\(\s*(--[\w-]+)", regel)
        for modus, dunkel in (("hell", False), ("dunkel", True)):
            for name, c in AKZENTE.items():
                with self.subTest(akzent=name, modus=modus):
                    props = self.werte.get(f"{modus}-{name}", {})
                    gruende = (akzent_flaeche(c, dunkel), GRUND_DUNKEL if dunkel else GRUND_HELL)
                    kandidaten = [aufloesen(v, props, self.token) for v in [voll, *randfarben]]
                    self.assertTrue(any(k and all(kontrast(k, g) >= BEDIEN_AA for g in gruende) for k in kandidaten), f"{name} {modus}: {kandidaten}")

    def test_orange_mit_dunkeltext(self):
        """Orange bekommt auf der Füllung Dunkeltext (hell und dunkel)."""
        schrift = textfarbe(self.css, KNOPF)
        for modus in ("hell", "dunkel"):
            with self.subTest(modus=modus):
                self.assertEqual(aufloesen(schrift, self.werte.get(f"{modus}-orange", {}), self.token), SCHRIFT_DUNKEL)

    def test_gelb_mit_dunkeltext(self):
        """Gelb (kein Akzent mehr, aber hellste Farbe) bekommt im Helfer Dunkeltext, die Knopffläche bleibt mit 4,5:1 lesbar."""
        schrift, flaeche = self.werte.get("gelb", [None, None])
        self.assertEqual(schrift, SCHRIFT_DUNKEL)
        self.assertGreaterEqual(kontrast(flaeche, SCHRIFT_DUNKEL), TEXT_AA)


def dunkel_token(css: str) -> dict:
    """Token des Dunkel-Satzes (Regel mit DUNKEL_KENNUNG; steht in @media screen, damit der Druck hell bleibt)."""
    aus = {}
    for kontext, kopf, inhalt in regeln(css):
        if DUNKEL_KENNUNG in inhalt.replace(" ", ""):
            aus.update(dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+)", inhalt)))
    return aus


def deckkraft(w: str):
    """Deckkraft eines rgba()-Werts oder None."""
    t = re.fullmatch(r"rgba\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*,\s*([\d.]+)\s*\)", w.strip())
    return float(t.group(1)) if t else None


class KachelnAnpassen(KurzTest):
    """D9: Liste „Kacheln anpassen“ dichter, Ziehgriff am Web, Pfeile bleiben für Tastatur und Handy."""

    @staticmethod
    def js() -> str:
        """Quelltext von einstellungen_aussehen.js (die Karte darf in mehrere Funktionen zerfallen)."""
        return lesen(os.path.join("seiten", "einstellungen_aussehen.js"))

    def test_zeilenhoehe_52(self):
        """Eine Regel für die Zeilen von .anordnen setzt die Höhe auf 52 px (direkt oder über ein Token mit 52px)."""
        css, token = stil(), {}
        for kontext, kopf, inhalt in regeln(css):
            token.update(dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+)", inhalt)))
        werte = []
        for kontext, kopf, inhalt in regeln(css):
            if ".anordnen" in kopf and (".zeile" in kopf or re.search(r"\.anordnen\s*>\s*li\b", kopf)):
                for e in ("min-height", "height", "block-size", "min-block-size"):
                    w = wert(inhalt, e)
                    if w:
                        v = re.match(r"var\(\s*(--[\w-]+)", w)
                        werte.append((token.get(v.group(1), "") if v else w).strip())
        self.assertIn(f"{ANORDNEN_ZEILE}px", werte, f"Höhen gefunden: {werte}")

    def test_knoepfe_bleiben_44(self):
        """Die Knöpfe der Liste bleiben mindestens 44 × 44 px."""
        inhalt = "".join(b for k, s, b in regeln(stil()) if ".anordnen" in s and "button" in s)
        for e in ("min-width", "min-height"):
            with self.subTest(eigenschaft=e):
                self.assertRegex(inhalt, rf"{e}\s*:\s*(?:{TOUCH_MIN}px|var\(--h\))")

    def test_pfeile_bleiben_fuer_tastatur(self):
        """Pfeilknöpfe mit Kennung, Beschriftung und Sperre am Rand bleiben im Aufbau (Tastatur, Handy)."""
        js = self.js()
        for name, muster in (("hoch", r"ua-\$\{[^}]+\}-hoch"), ("runter", r"ua-\$\{[^}]+\}-runter"), ("Beschriftung oben", r"aria-label=[^>]*nach oben"),
                             ("Beschriftung unten", r"aria-label=[^>]*nach unten"), ("Sperre am Rand", r"disabled")):
            with self.subTest(teil=name):
                self.assertRegex(js, muster)

    def test_ziehgriff_am_web(self):
        """Die Karte hat einen Ziehgriff für die Maus: Zeiger-Ereignisse über den Verteiler (data-ziehen), nicht HTML-Drag-and-drop."""
        self.assertRegex(self.js(), r'class="griff" data-ziehen="\w+"', "kein Ziehgriff in einstellungen_aussehen.js")

    def test_pfeile_nur_mit_fokus_versteckt(self):
        """Pfeile und Knöpfe der Liste werden nie fest versteckt; ausblenden nur, solange die Zeile keinen Fokus hat (Tastatur kommt sonst nicht hin)."""
        for kontext, kopf, inhalt in regeln(stil()):
            if ".pfeile" in kopf or (".anordnen" in kopf and "button" in kopf):
                weg = wert(inhalt, "display") == "none" or wert(inhalt, "visibility") == "hidden"
                if weg:
                    with self.subTest(selektor=kopf):
                        self.assertRegex(kopf, r"focus", "Pfeile versteckt ohne Fokus-Ausnahme")


class Hochkontrast(KurzTest):
    """D17: forced-colors deckt Ring, Verlauf, Grenzen, Säulen, Monatszellen und Hinweise ab; prefers-contrast:more hebt drei Token."""

    @staticmethod
    def block(muster: str) -> str:
        """Alle Regeln der @media-Blöcke mit dieser Bedingung, über alle Stile."""
        return "".join(media_bloecke(stil(), muster))

    def test_ziele_mit_systemfarbe(self):
        """Jedes Bedeutungs-Teil hat im forced-colors-Block eine Regel mit Systemfarbe (Ring gehört dem Team ze-design-start-0912)."""
        regelliste = list(regeln(self.block(r"forced-colors:active")))
        for name, muster in FORCED_ZIELE.items():
            with self.subTest(teil=name):
                self.assertTrue(any(re.search(muster, s) and SYSTEMFARBE.search(b) for _, s, b in regelliste), name)

    def test_ring_rot_unterscheidbar(self):
        """Ring über der Grenze (.ring.rot) hat im Kontrastmodus eine andere Systemfarbe als der Ring im Rahmen (Bedeutung bleibt, D17)."""
        regelliste = list(regeln(self.block(r"forced-colors:active")))
        def strich(muster):
            """Letzter stroke-Wert der Regeln, deren Selektor muster trifft."""
            werte = [wert(b, "stroke") for _, s, b in regelliste for t in selektoren(s) if re.fullmatch(muster, t.strip()) and wert(b, "stroke")]
            return werte[-1] if werte else None
        ok, rot = strich(r"(?::root\s+)?\.ring \.fort"), strich(r"(?::root\s+)?\.ring\.rot \.fort")
        self.assertTrue(ok and SYSTEMFARBE.search(ok), f"Ring ok: {ok}")
        self.assertTrue(rot and SYSTEMFARBE.search(rot), f"Ring rot: {rot}")
        self.assertNotEqual(ok, rot)

    def test_fortschrittsbalken_in_systemfarben(self):
        """Balken in Heute und Woche (.k-balken): Im Kontrastmodus nähme der Browser Bahn und Füllung als Hintergrund weg (unsichtbar). Der Block
        schaltet das Ersetzen ab und setzt die Farb-Token der Übersicht auf zwei verschiedene Systemfarben; start.css nutzt genau diese Token."""
        regelliste = list(regeln(self.block(r"forced-colors:active")))
        aus = {t.strip() for _, s, b in regelliste if wert(b, "forced-color-adjust") == "none" for t in selektoren(s)}
        self.assertTrue({".k-balken", ".k-balken>i"} <= aus, aus)
        token = {e: wert(b, e) for _, s, b in regelliste if ":root .dash>*" in s for e in ("--start-balken-bahn", "--start-balken-fuell") if wert(b, e)}
        bahn, fuell = token.get("--start-balken-bahn"), token.get("--start-balken-fuell")
        self.assertTrue(bahn and fuell and SYSTEMFARBE.fullmatch(bahn) and SYSTEMFARBE.fullmatch(fuell) and bahn != fuell, token)
        rand = [wert(b, "box-shadow") for _, s, b in regelliste if ".k-balken" in selektoren(s) and wert(b, "box-shadow")]
        self.assertTrue(rand and SYSTEMFARBE.search(rand[-1]), f"Bahn ohne Rand in Systemfarbe: {rand}")
        start = ohne_kommentare(lesen("seiten/start.css"))
        self.assertIn(".k-balken{display:block;height:var(--start-balken);border-radius:var(--r-pille);background:var(--start-balken-bahn)", start)
        self.assertIn("background:var(--start-balken-fuell)", start)

    def test_ring_bahn_in_systemfarben(self):
        """Ring der Quote: Bahn GrayText gegen Fortschritt CanvasText hatte nur rund 1,5:1 (WCAG 1.4.11 verlangt 3:1). Wie beim Fortschrittsbalken
        setzt der Block das Farb-Token der Bahn auf Canvas und gibt ihr einen Rand in CanvasText (drop-shadow, ein SVG-Kreis kennt keinen box-shadow);
        grundlage.css nutzt das Token für die Bahn."""
        regelliste = list(regeln(self.block(r"forced-colors:active")))
        bahn = [wert(b, "--ring-bahn") for _, s, b in regelliste if ".ring" in selektoren(s) and wert(b, "--ring-bahn")]
        self.assertEqual(bahn, ["Canvas"])
        self.assertFalse([s for _, s, b in regelliste if ".ring .bahn" in selektoren(s) and wert(b, "stroke")], "Bahn mit fester Farbe statt Token")
        rand = [wert(b, "filter") for _, s, b in regelliste if ".ring .bahn" in selektoren(s) and wert(b, "filter")]
        self.assertTrue(rand and rand[-1].count("drop-shadow(") == 4 and rand[-1].count("CanvasText") == 4, f"Bahn ohne Rand in CanvasText: {rand}")
        grund = ohne_kommentare(lesen("grundlage.css"))
        self.assertIn(".ring .bahn{fill:none;stroke:var(--ring-bahn);", grund)
        self.assertRegex(grund, r"(?:^|}) ?\.ring\{[^}]*--ring-bahn:color-mix\(in srgb,var\(--tx\) 12%,transparent\)[;}]")

    def test_alter_tag_im_monat_mit_rand_in_systemfarbe(self):
        """Befund 10.12.2026 (monat/alter-tag-kein-werktag/kombi): Der alte Tag ist ein eigener freier Tag, darum gewann der gestrichelte
        Feiertags-Rand aus monat.css (.kz.feiertag, gleiche Spezifität, lädt später), und sein roter Rand innen (Schatten) fällt weg. Der Block
        gibt ihm einen durchgezogenen Rand in Systemfarbe mit höherer Spezifität."""
        regelliste = list(regeln(self.block(r"forced-colors:active")))
        rand = [wert(b, "border") for _, s, b in regelliste if '.kz[class*=" t-"].kein-werktag' in selektoren(s) and wert(b, "border")]
        self.assertTrue(rand and "solid" in rand[-1] and SYSTEMFARBE.search(rand[-1]), f"alter Tag ohne Rand in Systemfarbe: {rand}")
        self.assertIn(".kz.feiertag{border:2px dashed", ohne_kommentare(lesen("seiten/monat.css")))   # Spezifität 0,2,0 < 0,3,0

    def test_alter_tag_im_planen_blatt_in_systemfarben(self):
        """Befund 10.12.2026 (urlaub/planen-alter-tag-gewaehlt/kombi): Der Rand innen des alten Tages ist ein Schatten, den der Kontrastmodus
        wegnimmt. Wie beim Fortschrittsbalken: Ersetzen nur an diesem Knopf aus, Fläche, Schrift und Rand über Token in Systemfarben;
        gewählt Rand in der Schriftfarbe (--acc-t), planblatt.css nutzt genau diese Token."""
        regelliste = list(regeln(self.block(r"forced-colors:active")))
        ziel = ":root .plan-raster button.kein-werktag"
        inhalt = "".join(b for _, s, b in regelliste if ziel in [x.strip() for x in selektoren(s)])
        self.assertEqual(wert(inhalt, "forced-color-adjust"), "none")
        for name in ("--rot-t", "--acc-k", "--acc-t", "--c-feiertag", "background", "color"):
            with self.subTest(eigenschaft=name):
                self.assertTrue(SYSTEMFARBE.fullmatch(wert(inhalt, name) or ""), f"{name}: {wert(inhalt, name)}")
        self.assertNotEqual(wert(inhalt, "--acc-k"), wert(inhalt, "--acc-t"))
        gewaehlt = "".join(b for _, s, b in regelliste if ziel + ".gewaehlt" in [x.strip() for x in selektoren(s)])
        self.assertEqual((wert(gewaehlt, "background"), wert(gewaehlt, "color")), ("var(--acc-k)", "var(--acc-t)"))
        plan = ohne_kommentare(lesen("bausteine/planblatt.css"))
        self.assertIn(".plan-raster button.kein-werktag.gewaehlt{box-shadow:inset 0 0 0 2px var(--acc-t)}", plan)
        self.assertIn(".plan-raster button.kein-werktag{box-shadow:inset 0 0 0 2px var(--rot-t,var(--rot))}", plan)

    def test_ring_systemfarbe_schlaegt_ampelfarbe(self):
        """Merge D3/D17: Die Ampelfarbe des Rings (.hero:has(.quote-ampel.ampel-…) .ring .fort, außerhalb des Blocks) verliert im Kontrastmodus gegen die
        Systemfarbe: Der Block hat dieselben Selektoren mit .hero:has(.quote-ampel) (gleiche Spezifität, steht später), im Rahmen und über der Grenze."""
        regelliste = list(regeln(self.block(r"forced-colors:active")))
        def strich(muster):
            """Letzter stroke-Wert der Regeln, deren Selektor muster trifft."""
            werte = [wert(b, "stroke") for _, s, b in regelliste for t in selektoren(s) if re.fullmatch(muster, t.strip()) and wert(b, "stroke")]
            return werte[-1] if werte else None
        ok, rot = strich(r":root \.hero:has\(\.quote-ampel\) \.ring \.fort"), strich(r":root \.hero:has\(\.quote-ampel\) \.ring\.rot \.fort")
        self.assertEqual((ok, rot), (strich(r"(?::root\s+)?\.ring \.fort"), strich(r"(?::root\s+)?\.ring\.rot \.fort")))
        self.assertTrue(ok and rot and ok != rot, (ok, rot))

    def test_prefers_contrast_more_setzt_token(self):
        """@media (prefers-contrast:more) setzt --line, --knopf-rand und --tx-3."""
        block = self.block(r"prefers-contrast:more")
        self.assertTrue(block, "kein prefers-contrast:more-Block")
        for name in KONTRAST_TOKEN:
            with self.subTest(token=name):
                self.assertRegex(block, rf"{name}\s*:")

    def test_prefers_contrast_more_hebt_hell_und_dunkel(self):
        """Der Kontrast-Block hebt jedes Token hell und dunkel: rgba mit höherer Deckkraft, Hex mit mehr Kontrast zum Grund, sonst ein anderer Wert."""
        css = stil()
        regelliste = list(regeln(self.block(r"prefers-contrast:more")))
        if not regelliste:
            self.fail("kein prefers-contrast:more-Block")
        for modus, grund, grundton in (("hell", root_token(css), GRUND_HELL), ("dunkel", dunkel_token(css), GRUND_DUNKEL)):
            eigen = [b for _, s, b in regelliste if ("data-theme=dark" in s.replace('"', "")) == (modus == "dunkel")]
            allgemein = [b for _, s, b in regelliste if "data-theme=dark" not in s.replace('"', "")]
            for name in KONTRAST_TOKEN:
                with self.subTest(modus=modus, token=name):
                    werte = re.findall(rf"{name}\s*:\s*([^;}}]+)", "".join(eigen) or "".join(allgemein))
                    self.assertTrue(werte, f"{name} fehlt für {modus}")
                    neu, alt = werte[-1].strip(), grund.get(name, "").strip()
                    if deckkraft(neu) is not None and deckkraft(alt) is not None:
                        self.assertGreater(deckkraft(neu), deckkraft(alt))
                    elif re.fullmatch(r"#[0-9a-fA-F]{6}", neu) and re.fullmatch(r"#[0-9a-fA-F]{6}", alt):
                        self.assertGreater(kontrast(neu, grundton), kontrast(alt, grundton))
                    else:
                        self.assertNotEqual(neu, alt)

    def test_pruef_design_emuliert_forced_colors(self):
        """pruef_design.mjs gibt forced-colors an Emulation.setEmulatedMedia und hat dafür einen Sonder-Zustand."""
        with open(PRUEF_DESIGN, encoding="utf-8") as f:
            mjs = f.read()
        self.assertRegex(mjs, r'name\s*:\s*"forced-colors"', "forced-colors fehlt in setEmulatedMedia")
        self.assertRegex(mjs, r"\bsonder\([^\n]*(forced|kontrast)", "kein Sonder-Zustand für den Kontrastmodus")


if __name__ == "__main__":
    unittest.main()
