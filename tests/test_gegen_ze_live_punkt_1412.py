# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag Z4 (Entscheidung des Entwicklers 14.12.2026): Live-Zeichen im Kopf der Seite start („zählt live mit“, pulsierender Punkt bei laufender
Uhr). Unabhängig vom bauenden Team geschrieben, ohne dessen Namen zu kennen: Anker ist der sichtbare Text „zählt live mit“ als Zeichenkette im Code; von dort
aus werden Markup, Klassen, Stile und die Funktionen gesucht, die das Zeichen schreiben. Geprüft: Screenreader-Text ohne aria-live, nur seit heute
(stempelHeute, also nicht für eine Uhr seit dem Vortag über Mitternacht), nur auf der Seite start, Takt nur bei Änderung, Verschwinden nach „Gehen“ ohne
Neuladen, Farbe über Token, keine halben Pixel, kein Pulsieren bei reduzierter Bewegung, ein Satz in der Hilfe der Startseite, zwei Zustände der
Design-Prüfung. Server, Rechenkern und Datenbank sind nicht betroffen (kein Grenzfall Jahreswechsel/Schaltjahr/Feiertag nötig)."""
import os
import re
import sys
import unittest
from functools import lru_cache

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import GESAMT_STIL, WEB, block, lesen, skripte  # noqa: E402

SICHTBAR = "zählt live mit"
ZUSTAND_LAEUFT = "start/live-punkt-laeuft"
ZUSTAND_AUS = "start/live-punkt-aus"
PRUEF_ORDNER = os.path.join(HIER, "..", "werkzeuge", "pruefen")
# Zeichenkette mit dem sichtbaren Text (nicht in Kommentaren): "…", '…', `…` oder Text zwischen > und < im Markup
LITERAL = re.compile(r"""(["'`])(?:(?!\1).)*zählt live mit(?:(?!\1).)*\1|>[^<>]*zählt live mit[^<>]*<""")
KONSTANTE = re.compile(r"^\s*(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*=")
FUNKTION = re.compile(r"^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(|^const\s+([A-Za-z_$][\w$]*)\s*=\s*(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>", re.M)
KENNUNG = re.compile(r'(?:class|id)="([^"$]+)"')
TAG = re.compile(r"<(/?)([a-zA-Z][\w-]*)([^>]*)>")
# Elemente ohne schließendes Tag (zählen nicht als Vorfahren)
LEER = {"br", "hr", "img", "input", "meta", "link"}
REGEL = re.compile(r"([^{}]+)\{([^{}]*)\}")
FARB_EIGENSCHAFT = re.compile(r"(?:^|;)\s*(color|background(?:-color)?|border(?:-color)?|box-shadow|outline(?:-color)?|fill)\s*:\s*([^;]+)")
FESTE_FARBE = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")
HALBER_PIXEL = re.compile(r"(?<![\w.])\d*\.\d+px")
GLOBAL_RUHIG = "animation-iteration-count:1!important"


def _ohne_kommentar(zeile: str) -> str:
    """Zeile ohne Zeilenkommentar „// …“ (nur nach Leerraum, damit Adressen wie https:// in Zeichenketten bleiben)."""
    return re.split(r"(?:^|\s)//\s", zeile, maxsplit=1)[0]


@lru_cache(maxsize=None)
def _dateien() -> dict:
    """Alle Skripte der Oberfläche (Ladereihenfolge aus index.html) und index.html selbst, ohne die Hilfe (dort steht der Satz zur Startseite)."""
    namen = [n for n in skripte() if not n.endswith("hilfe.js")] + ["index.html"]
    return {n: lesen(n) for n in namen}


@lru_cache(maxsize=None)
def _treffer() -> list:
    """Zeilen (Datei, Zeile) mit dem sichtbaren Text als Zeichenkette außerhalb von Kommentaren."""
    return [(n, z) for n, t in _dateien().items() for z in t.splitlines() if LITERAL.search(_ohne_kommentar(z))]


def _anker() -> list:
    """Namen, unter denen das Zeichen im Code vorkommt: der Text selbst und Konstanten, die ihn halten."""
    namen = [SICHTBAR]
    for _, z in _treffer():
        k = KONSTANTE.match(z)
        if k:
            namen.append(k.group(1))
    return namen


@lru_cache(maxsize=None)
def _markup() -> list:
    """Zeilen mit Markup des Zeichens: enthalten den Text oder eine seiner Konstanten und ein HTML-Element."""
    anker = _anker()
    return [z for t in _dateien().values() for z in t.splitlines() if "<" in z and any(a in _ohne_kommentar(z) for a in anker)]


def _naechster_vorfahr(zeile: str, bis: int) -> frozenset:
    """Klassen und id des nächsten Vorfahren vor Position bis, der eine Klasse (außer „sr“) oder eine id trägt. Nur der nächste: weiter außen
    liegende Hüllen (etwa der Kopf mit dem Titel) gehören allen Seiten und sind kein Anker des Zeichens."""
    stapel = []
    for m in TAG.finditer(zeile[:bis]):
        if m.group(1):
            if stapel:
                stapel.pop()
        elif m.group(2).lower() not in LEER and not m.group(3).rstrip().endswith("/"):
            stapel.append(frozenset(k for w in KENNUNG.findall(m.group(3)) for k in w.split() if k != "sr"))
    return next((s for s in reversed(stapel) if s), frozenset())


@lru_cache(maxsize=None)
def _klassen() -> frozenset:
    """Klassen und id des nächsten Elements um den sichtbaren Text (eine id wie „live-punkt“ zählt wie eine Klasse; Stilregeln über #id sind
    genauso eigen). Ohne die allgemeine Klasse „sr“ (nur für Screenreader)."""
    return frozenset(k for z in _markup() if SICHTBAR in z for k in _naechster_vorfahr(z, z.find(SICHTBAR)))


@lru_cache(maxsize=None)
def _funktionen() -> dict:
    """Funktionen (Name → Rumpf) der Oberfläche, die das Zeichen schreiben: ihr Rumpf nennt den Text, eine seiner Konstanten oder eine seiner Klassen."""
    anker = _anker() + sorted(_klassen())
    funde = {}
    for text in _dateien().values():
        for m in FUNKTION.finditer(text):
            name = m.group(1) or m.group(2)
            try:
                rumpf = "\n".join(_ohne_kommentar(z) for z in block(text, m.group(0)).splitlines())
            except ValueError:
                continue
            if any(a in rumpf for a in anker):
                funde[name] = rumpf
    return funde


@lru_cache(maxsize=None)
def _regeln() -> list:
    """Stilregeln (Auswahl, Inhalt), deren Auswahl eine Klasse (.k) oder id (#k) des Zeichens nennt (innerste Klammern, auch in @media)."""
    klassen = _klassen()
    return [(a.strip(), i) for a, i in REGEL.findall(lesen(GESAMT_STIL))
            if any(re.search(rf"[.#]{re.escape(k)}(?![\w-])", a) for k in klassen)]


class GrundlageDesZeichens(unittest.TestCase):
    """Das Zeichen gibt es: sichtbarer Text „zählt live mit“ im Markup, mit eigener Klasse."""

    def test_text_laeuft_mit_im_code(self):
        self.assertTrue(_treffer(), "kein „zählt live mit“ als Zeichenkette in app/web (Skripte oder index.html)")

    def test_markup_mit_eigener_klasse(self):
        self.assertTrue(_klassen(), "Markup des Zeichens ohne eigene CSS-Klasse oder id")


class Barrierefreiheit(unittest.TestCase):
    """Screenreader bekommen einen Text, werden aber nicht jede Sekunde gestört (kein aria-live)."""

    def test_screenreader_text(self):
        """Ein Text nur für Screenreader (Klasse sr) oder aria-label im Markup; der Punkt selbst ist dann aria-hidden."""
        markup = " ".join(_markup())
        self.assertTrue('class="sr"' in markup or "aria-label=" in markup, "Zeichen ohne Screenreader-Text")

    def test_kein_aria_live(self):
        self.assertTrue(_markup(), "kein Markup des Zeichens")
        markup = " ".join(_markup()) + " ".join(_funktionen().values())
        self.assertNotIn("aria-live", markup)
        self.assertNotIn('role="status"', markup)   # role=status ist implizit aria-live=polite

    def test_kein_knopf(self):
        """Touch nicht betroffen: das Zeichen ist kein Knopf und kein Link."""
        self.assertTrue(_markup(), "kein Markup des Zeichens")
        markup = " ".join(_markup())
        self.assertNotRegex(markup, r"<(?:button|a)\b[^>]*>[^<]*" + re.escape(SICHTBAR))


class WannSichtbar(unittest.TestCase):
    """Nur bei laufender Uhr seit heute, nur auf der Seite start, ohne Neuladen nach Kommen und Gehen."""

    def test_nur_mit_uhr_seit_heute(self):
        """stempelHeute statt nur stempelDaten.laeuft: läuft die Uhr seit gestern (über Mitternacht), zählt ihre Zeit nicht für heute, also kein Zeichen."""
        self.assertTrue(any("stempelHeute()" in r for r in _funktionen().values()), f"keine Funktion des Zeichens fragt stempelHeute(): {sorted(_funktionen())}")

    def test_nur_auf_seite_start(self):
        """Der Kopf gehört allen Seiten: das Zeichen hängt an der Seite start (seitenName), steht im Markup von seiten/start.js oder wird nur
        unter body[data-seite=start] gezeigt (sonst display:none)."""
        im_start = any(LITERAL.search(_ohne_kommentar(z)) or any(k in z for k in _klassen()) for z in lesen("seiten/start.js").splitlines() if "<" in z)
        mit_seite = any("seitenName()" in r and '"start"' in r for r in _funktionen().values())
        regeln = _regeln()
        per_stil = (any("data-seite=start" in a and "display" in i for a, i in regeln)
                    and any("data-seite" not in a and re.search(r"display\s*:\s*none", i) for a, i in regeln))
        self.assertTrue(im_start or mit_seite or per_stil, "Zeichen hängt weder an seitenName() === \"start\" noch am Markup der Seite start")

    def test_im_takt_der_uhr(self):
        """Der Sekundentakt (gleitzeitLaufend in stempeluhr.js, aus sekundenTakt) ruft eine Funktion des Zeichens: es geht um Mitternacht ohne Neuladen weg."""
        takt = block(lesen("stempeluhr.js"), "function gleitzeitLaufend(") + block(lesen("anlauf.js"), "function sekundenTakt(")
        self.assertTrue(any(re.search(rf"\b{re.escape(n)}\(", takt) for n in _funktionen()), f"Takt ruft keine Funktion des Zeichens: {sorted(_funktionen())}")

    def test_takt_schreibt_nur_bei_aenderung(self):
        """Die im Takt gerufene Funktion vergleicht vor dem Schreiben (wie uebersichtLaufend mit „zuletzt“), sonst schreibt sie jede Sekunde ins DOM."""
        takt = block(lesen("stempeluhr.js"), "function gleitzeitLaufend(") + block(lesen("anlauf.js"), "function sekundenTakt(")
        gerufen = [r for n, r in _funktionen().items() if re.search(rf"\b{re.escape(n)}\(", takt)]
        self.assertTrue(gerufen, "Takt ruft keine Funktion des Zeichens")
        self.assertTrue(all(re.search(r"zuletzt|!==|===|!=", r) for r in gerufen), "Funktion im Takt schreibt ohne Vergleich")

    def test_verschwindet_nach_gehen_ohne_neuladen(self):
        """sekundenTakt kehrt ohne laufende Uhr sofort zurück; nach „Gehen“ muss darum zeigen() (stempelUebernehmen zeichnet start neu) oder
        stempelAnzeige das Zeichen erneuern, oder es steht im Markup der Seite start (wird mit ihr neu gezeichnet)."""
        wege = block(lesen("grundlage.js"), "async function zeigen(") + block(lesen("stempeluhr.js"), "function stempelAnzeige(")
        if re.search(r"\bgleitzeitLaufend\(", wege):          # stempelAnzeige zieht die Werte der Uhr über gleitzeitLaufend gleich nach
            wege += block(lesen("stempeluhr.js"), "function gleitzeitLaufend(")
        gerufen = any(re.search(rf"\b{re.escape(n)}\(", wege) for n in _funktionen())
        im_start = any(LITERAL.search(_ohne_kommentar(z)) or any(k in z for k in _klassen()) for z in lesen("seiten/start.js").splitlines() if "<" in z)
        self.assertTrue(gerufen or im_start, "nach Gehen und beim Seitenwechsel erneuert nichts das Zeichen")


class Stile(unittest.TestCase):
    """Punkt in Token-Farbe, Pulsieren mit Keyframes, ruhig bei reduzierter Bewegung, keine halben Pixel."""

    def test_regeln_vorhanden(self):
        self.assertTrue(_regeln(), f"keine Stilregel für die Klassen {sorted(_klassen())}")

    def test_farbe_nur_ueber_token(self):
        """Farben über var(--…) (Akzent oder Erfolg), damit Hell/Dunkel und Stile wechseln; keine festen Farbwerte."""
        farben = [(a, e, w) for a, i in _regeln() for e, w in FARB_EIGENSCHAFT.findall(i) if w.strip() not in ("none", "transparent", "0", "currentColor")]
        self.assertTrue(any("var(--" in w for _, _, w in farben), "Punkt ohne Farbe über Token")
        self.assertEqual([x for x in farben if FESTE_FARBE.search(x[2]) and "var(--" not in x[2]], [])

    def test_keine_halben_pixel(self):
        self.assertTrue(_regeln(), "keine Stilregel des Zeichens")
        self.assertEqual([(a, HALBER_PIXEL.findall(i)) for a, i in _regeln() if HALBER_PIXEL.search(i)], [])

    def test_pulsiert_mit_keyframes(self):
        stile = lesen(GESAMT_STIL)
        namen = {n for _, i in _regeln() for n in re.findall(r"animation(?:-name)?\s*:\s*([\w-]+)", i)} - {"none"}
        self.assertTrue(namen, "Punkt ohne Animation")
        self.assertTrue(all(f"@keyframes {n}" in stile for n in namen), f"Keyframes fehlen: {namen}")

    def test_ruhig_bei_reduzierter_bewegung(self):
        """Eigene Regel animation:none für eine Klasse des Zeichens unter prefers-reduced-motion, oder die allgemeine Regel der Grundlage
        (eine Runde von 0,01 ms) gilt weiter; eine eigene Regel mit !important-Animation würde sie aushebeln."""
        self.assertTrue(_regeln(), "keine Stilregel des Zeichens")
        stile = lesen(GESAMT_STIL)
        eigen = any(k in m for m in re.findall(r"@media\s*\(prefers-reduced-motion:\s*reduce\)\s*\{(.*?)\}\s*\}", stile, re.S) for k in _klassen())
        self.assertTrue(eigen or GLOBAL_RUHIG in stile.replace(" ", ""), "kein Schutz bei prefers-reduced-motion")
        self.assertEqual([a for a, i in _regeln() if re.search(r"animation[^;]*!important", i) and "none" not in i], [])


class HilfeUndPruefung(unittest.TestCase):
    """Ein Satz in der Hilfe zur Startseite, zwei Zustände der Design-Prüfung."""

    def test_satz_in_hilfe_zur_startseite(self):
        hilfe = lesen("seiten/hilfe.js")
        eintraege = [z for z in hilfe.splitlines() if 'weg: "{weg_start}"' in z]
        self.assertTrue(any(SICHTBAR in z for z in eintraege), "kein Satz mit „zählt live mit“ in einem Hilfe-Eintrag zur Startseite")

    def test_hilfe_satz_nur_mit_stempeluhr(self):
        """Ohne Modul Stempeluhr gibt es das Zeichen nicht: der Satz steht in einem [[stempel]]-Teil."""
        z = next((z for z in lesen("seiten/hilfe.js").splitlines() if 'weg: "{weg_start}"' in z and SICHTBAR in z), "")
        teil = z[:z.find(SICHTBAR)]
        self.assertGreater(teil.rfind("[[stempel]]"), teil.rfind("[[/]]"), "Satz zum Zeichen nicht unter [[stempel]]")

    def _zustand(self, name: str) -> str:
        """Eintrag der Design-Prüfung mit name (aus pruef_design.mjs und zustaende/*.mjs) bis zum nächsten Eintrag; Bausteine ${KONSTANTE} aus
        derselben Datei sind eingesetzt (eine gemeinsame Prüfung mit throw zählt wie eine im Eintrag)."""
        for wurzel, _, dateien in os.walk(PRUEF_ORDNER):
            for d in dateien:
                if d.endswith(".mjs"):
                    with open(os.path.join(wurzel, d), encoding="utf-8") as f:
                        t = f.read()
                    i = t.find(f'"{name}"')
                    if i >= 0:
                        ende = t.find('\n  ["', i + 1)
                        eintrag = t[i:ende if ende > 0 else len(t)]
                        return re.sub(r"\$\{([A-Z_]+)\}", lambda k: self._baustein(t, k.group(1)) or k.group(0), eintrag)
        return ""

    @staticmethod
    def _baustein(text: str, name: str) -> str:
        """Wert der Konstante const name = `…` aus text, leer, wenn es keine solche gibt (dann bleibt ${name} stehen)."""
        m = re.search(rf"^const {name} = `(.*?)`;", text, re.S | re.M)
        return m.group(1) if m else ""

    def test_zustand_uhr_laeuft(self):
        z = self._zustand(ZUSTAND_LAEUFT)
        self.assertTrue(z, f"Zustand {ZUSTAND_LAEUFT} fehlt")
        self.assertIn("STEMPEL_LAEUFT", z)
        self.assertIn("throw new Error", z, "Zustand prüft nicht, ob das Zeichen da ist")

    def test_zustand_ohne_uhr(self):
        z = self._zustand(ZUSTAND_AUS)
        self.assertTrue(z, f"Zustand {ZUSTAND_AUS} fehlt")
        # Starten darf der Zustand die Uhr (er prüft das Verschwinden ohne Neuladen), muss sie danach aber beenden
        self.assertTrue("STEMPEL_LAEUFT" not in z or "STEMPEL_AUS" in z[z.rfind("STEMPEL_LAEUFT"):], "Uhr läuft am Ende des Zustands noch")
        self.assertIn("throw new Error", z, "Zustand prüft nicht, ob das Zeichen fehlt")


class Unberuehrt(unittest.TestCase):
    """Grenzen bleiben: kein eval, kein innerHTML mit ungeprüften Daten in den Funktionen des Zeichens."""

    def test_kein_eval_und_kein_ungeprueftes_innerhtml(self):
        self.assertTrue(_funktionen(), "keine Funktion schreibt das Zeichen")
        for name, rumpf in _funktionen().items():
            self.assertNotRegex(rumpf, r"\beval\(|new Function\(", name)
            for m in re.finditer(r"innerHTML\s*=\s*([^;]+)", rumpf):
                self.assertNotRegex(m.group(1), r"stempelDaten\.\w+(?!\))", f"{name}: Daten des Dienstes ungeprüft in innerHTML")


if __name__ == "__main__":
    unittest.main()
