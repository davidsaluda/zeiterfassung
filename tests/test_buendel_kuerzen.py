# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gekürztes Bündel (Entscheidung des Entwicklers 09.12.2026): buendel.py lässt ganze Kommentarzeilen (JS) und Kommentarblöcke (CSS) weg.
Geprüft wird, dass dabei kein Code verloren geht: Das Bündel bleibt lesbar (node --check), jede Datei behält ihre Codezeilen in derselben
Folge, die Namen der Funktionen bleiben, und ein Wächter stellt sicher, dass keine //-Zeile in einer Backtick-Vorlage steht (nur dort wäre
eine solche Zeile Text statt Kommentar) und kein Kommentarblock auf einer //-Zeile schließt. Die Quellen in app/web bleiben unverändert."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import buendel  # noqa: E402
import webtext  # noqa: E402

NODE = shutil.which("node")
NODE_PARALLEL = 8                                          # gleichzeitige node-Läufe, je Datei einer
NODE_ZEIT = 120                                            # Sekunden; das Bündel ist rund 800 KB groß
NAME = re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=")
CSS_KOMMENTAR = re.compile(r"/\*.*?\*/", re.S)
# Kommentare, Strings und url(…) einer CSS-Datei in der Reihenfolge, in der der Browser sie liest
CSS_TEILE = re.compile(r"""/\*.*?\*/|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|url\([^)]*\)""", re.S)
JS_KOMMENTARZEILE = re.compile(r"[ \t]*//(?!#)")
REGEX_DAVOR = set("(,=:[!&|?{};+-*%<>~^") | {""}             # nach diesen Zeichen beginnt mit „/“ ein Regex-Literal, sonst ist es Teilen


def _js(dateien: dict) -> bytes:
    """Gekürztes JS-Bündel aus {Name: Text}."""
    return buendel.buendel(buendel.BUENDEL_JS, list(dateien), lambda n: dateien[n].encode("utf-8"))


def _css(dateien: dict) -> bytes:
    """Gekürztes CSS-Bündel aus {Name: Text}."""
    return buendel.buendel(buendel.BUENDEL_CSS, list(dateien), lambda n: dateien[n].encode("utf-8"))


def _teile(bundle: str, name: str) -> dict:
    """{Dateiname: Inhalt im Bündel}, getrennt an der Herkunftsmarke."""
    marke = re.escape(buendel.MARKE[name]).replace(r"\{\}", "(.+?)")
    stuecke = re.split("^" + marke, bundle, flags=re.M)
    return dict(zip(stuecke[1::2], stuecke[2::2]))


def _codezeilen_js(text: str) -> list:
    """Zeilen, die weder leer noch reine //-Kommentarzeile sind (Zeilenende abgeschnitten)."""
    return [z.rstrip() for z in text.splitlines() if z.strip() and not JS_KOMMENTARZEILE.match(z)]


def _codezeilen_css(text: str) -> list:
    """Nicht leere Zeilen nach Entfernen der Kommentarblöcke (rechts ohne Leerraum)."""
    return [z.rstrip() for z in CSS_KOMMENTAR.sub("", text).splitlines() if z.strip()]


def vorlagen_kommentarzeilen(text: str) -> list:
    """Zeilennummern, an denen eine //-Zeile in einer Backtick-Vorlage beginnt oder auf der ein /* */-Block schließt. ValueError, wenn
    der Text nicht sauber endet (offener String, Kommentar, Regex oder Vorlage): Dann hat der Wächter den Faden verloren und darf nicht
    still „nichts gefunden“ melden."""
    treffer, stapel, i, zeile, n = [], [], 0, 1, len(text)       # stapel: "`" für Vorlage, "{" für Klammer in ${…} oder im Code
    letztes = ""
    while i < n:
        c = text[i]
        in_vorlage = bool(stapel) and stapel[-1] == "`"
        if c == "\n":
            zeile += 1
            if in_vorlage and text[i + 1:].lstrip(" \t").startswith("//"):
                treffer.append(zeile)
            i += 1
            continue
        if in_vorlage:
            if c == "\\":
                zeile += text[i + 1:i + 2] == "\n"
                i += 2
            elif c == "`":
                stapel.pop()
                letztes, i = "`", i + 1
            elif text.startswith("${", i):
                stapel.append("{")
                i += 2
            else:
                i += 1
            continue
        if text.startswith("//", i):
            ende = text.find("\n", i)
            i = n if ende < 0 else ende
        elif text.startswith("/*", i):
            ende = text.find("*/", i + 2)
            if ende < 0:
                raise ValueError(f"Kommentar ab Zeile {zeile} nicht geschlossen")
            zeile += text.count("\n", i, ende)
            letzte_zeile = text.rfind("\n", i, ende)                  # Anfang der Zeile mit dem Schluss „*/“, -1 bei einzeiligem Block
            if letzte_zeile >= 0 and JS_KOMMENTARZEILE.match(text, letzte_zeile + 1):
                treffer.append(zeile)
            i = ende + 2
        elif c in "'\"" or (c == "/" and letztes in REGEX_DAVOR):
            i = _literal_ende(text, i, zeile)
            letztes = c
        elif c == "`":
            stapel.append("`")
            i += 1
        elif c == "{":
            stapel.append("{")
            letztes, i = c, i + 1
        elif c == "}":
            if not stapel:
                raise ValueError(f"Klammer in Zeile {zeile} ohne Gegenstück")
            stapel.pop()
            letztes, i = c, i + 1
        else:
            if not c.isspace():
                letztes = c if not (c.isalnum() or c in "_$") else "a"
            i += 1
    if stapel:
        raise ValueError("Text endet in einer offenen Vorlage oder Klammer")
    return treffer


def _literal_ende(text: str, i: int, zeile: int) -> int:
    """Position nach dem String- oder Regex-Literal ab i. ValueError, wenn es vor dem Zeilenende nicht schließt."""
    zeichen, j, in_klasse = text[i], i + 1, False
    while j < len(text) and text[j] != "\n":
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if zeichen == "/" and c in "[]":
            in_klasse = c == "["
        elif c == zeichen and not in_klasse:
            return j + 1
        j += 1
    raise ValueError(f"Literal ab Zeile {zeile} nicht geschlossen")


class KuerzenAnBeispielen(unittest.TestCase):
    """Was das Kürzen weglässt und was es stehen lässt, an erfundenen Dateien."""

    def test_js_kommentarzeilen_fallen_weg(self):
        js = _js({"a.js": "// weg\nconst A = 1; // bleibt\n    // weg, eingerückt\n\tconst B = 2;\n"}).decode("utf-8")
        self.assertIn("const A = 1; // bleibt\n\tconst B = 2;\n", js)
        self.assertNotIn("weg", js)

    def test_kopf_marke_und_strenger_modus_bleiben(self):
        js = _js({"a.js": '"use strict";\n// Kopf der Datei\nconst A = 1;\n'}).decode("utf-8")
        self.assertTrue(js.startswith(buendel.KOPF[buendel.BUENDEL_JS]))
        self.assertIn(buendel.MARKE[buendel.BUENDEL_JS].format("a.js") + '"use strict";\nconst A = 1;\n', js)

    def test_quellzuordnung_bleibt(self):
        js = _js({"a.js": "const A = 1;\n//# sourceMappingURL=a.js.map\n"}).decode("utf-8")
        self.assertIn("//# sourceMappingURL=a.js.map", js)

    def test_crlf_und_letzte_zeile_ohne_ende(self):
        js = _js({"a.js": "const A = 1;\r\n// weg\r\nconst B = 2;\r\n// auch weg", "b.js": "const C = 3;"}).decode("utf-8")
        self.assertIn("const A = 1;\r\nconst B = 2;\r\n" + buendel.MARKE[buendel.BUENDEL_JS].format("b.js"), js)
        self.assertNotIn("weg", js)

    def test_css_bloecke_fallen_weg(self):
        css = _css({"a.css": "/* Kopf\n   zweite Zeile */\na { color: red; } /* weg */\n  /* weg */\nb { margin: 0/* x */auto; }\n"}).decode("utf-8")
        self.assertNotIn("weg", css)
        self.assertNotIn("Kopf", css)
        self.assertIn("a { color: red; }", css)
        self.assertIn("b { margin: 0 auto; }", css)                      # ein Kommentar zwischen zwei Werten trennt sie weiter
        self.assertTrue(css.startswith(buendel.KOPF[buendel.BUENDEL_CSS] + buendel.MARKE[buendel.BUENDEL_CSS].format("a.css") + "a {"))

    def test_quellen_bleiben_unveraendert(self):
        vorher = {n: webtext.roh(n) for n in webtext.skripte() + webtext.stile()}
        for name, dateien in ((buendel.BUENDEL_JS, webtext.skripte()), (buendel.BUENDEL_CSS, webtext.stile())):
            buendel.buendel(name, dateien, webtext.roh)
        self.assertEqual({n: webtext.roh(n) for n in vorher}, vorher)


class WaechterSelbst(unittest.TestCase):
    """Der Wächter schlägt an, wo er soll, und gibt auf, statt sich zu irren."""

    def test_findet_kommentarzeile_in_vorlage(self):
        self.assertEqual(vorlagen_kommentarzeilen("const t = `\n// Text\n`;\n"), [2])
        self.assertEqual(vorlagen_kommentarzeilen("const t = `a${`\n  // innen\n`}b`;\n"), [2])

    def test_backtick_in_kommentar_und_string_stoert_nicht(self):
        self.assertEqual(vorlagen_kommentarzeilen("// ein ` im Kommentar\nconst s = '`';\nconst t = `\n// Text\n`;\n"), [4])
        self.assertEqual(vorlagen_kommentarzeilen("/* ` */\nconst r = /`/;\n// echt\n"), [])

    def test_findet_schluss_eines_blocks_auf_kommentarzeile(self):
        """Fiele „// … */“ weg, bliebe der Block offen und schluckte den Code dahinter."""
        self.assertEqual(vorlagen_kommentarzeilen("/* a\n  // b */\nconst A = 1;\n"), [2])
        self.assertEqual(vorlagen_kommentarzeilen("/* a\n// b\n*/\nconst A = 1;\n"), [])

    def test_gibt_bei_offenem_text_auf(self):
        for text in ("const t = `\n", "const s = 'offen\n", "/* offen\n", "f({\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                vorlagen_kommentarzeilen(text)


class KuerzenAmHeutigenStand(unittest.TestCase):
    """Das echte Bündel aus app/web: nichts außer Kommentaren fällt weg."""

    @classmethod
    def setUpClass(cls):
        """Liest die Quellen einmal und baut beide Bündel."""
        cls.quellen = {n: webtext.roh(n).decode("utf-8") for n in webtext.skripte() + webtext.stile()}
        cls.js = buendel.buendel(buendel.BUENDEL_JS, webtext.skripte(), webtext.roh).decode("utf-8")
        cls.css = buendel.buendel(buendel.BUENDEL_CSS, webtext.stile(), webtext.roh).decode("utf-8")

    def test_bundle_ist_kleiner(self):
        self.assertLess(len(self.js), sum(len(self.quellen[n]) for n in webtext.skripte()) * 0.8)
        self.assertLess(len(self.css), sum(len(self.quellen[n]) for n in webtext.stile()) * 0.8)

    def test_keine_kommentarzeile_im_js(self):
        uebrig = [z for z in self.js.splitlines()[2:] if JS_KOMMENTARZEILE.match(z) and not z.startswith("// ---- ")]
        self.assertEqual(uebrig, [])

    def test_codezeilen_je_datei_gleich(self):
        for name, quellen, zeilen in ((buendel.BUENDEL_JS, webtext.skripte(), _codezeilen_js),
                                      (buendel.BUENDEL_CSS, webtext.stile(), _codezeilen_css)):
            teile = _teile(self.js if name == buendel.BUENDEL_JS else self.css, name)
            self.assertEqual(list(teile), quellen)
            for datei in quellen:
                with self.subTest(datei=datei):
                    self.assertEqual(zeilen(teile[datei]), zeilen(self.quellen[datei]))

    def test_css_zeichen_der_regeln_gleich(self):
        quelle = CSS_KOMMENTAR.sub("", "".join(self.quellen[n] for n in webtext.stile()))
        for zeichen in "{};":
            self.assertEqual(self.css.count(zeichen), quelle.count(zeichen), zeichen)

    def test_css_ohne_kommentarzeichen_in_strings(self):
        """Steht „/*“ in url(…) ohne Anführungszeichen, wäre es Text: Das Kürzen schnitte es heraus. In Strings bleibt es (Gruppe TEXT).
        Heute gibt es beides nicht."""
        for datei in webtext.stile():
            with self.subTest(datei=datei):
                texte = [t[0] for t in CSS_TEILE.finditer(self.quellen[datei]) if not t[0].startswith("/*")]
                self.assertEqual([t for t in texte if "/*" in t], [])

    def test_funktionsnamen_gleich(self):
        vorher = {a or b for a, b in NAME.findall("".join(self.quellen[n] for n in webtext.skripte()))}
        nachher = {a or b for a, b in NAME.findall(self.js)}
        self.assertEqual(nachher, vorher)

    def test_keine_kommentarzeile_in_einer_vorlage(self):
        for datei in webtext.skripte():
            with self.subTest(datei=datei):
                self.assertEqual(vorlagen_kommentarzeilen(self.quellen[datei]), [])

    @unittest.skipUnless(NODE, "node fehlt")
    def test_bundle_bleibt_lesbar(self):
        """Jede gekürzte Datei einzeln (ein Fehler nennt die Datei) und das ganze Bündel, parallel."""
        stuecke = {d: buendel.ohne_kommentare(buendel.BUENDEL_JS, self.quellen[d].encode("utf-8")) for d in webtext.skripte()}
        stuecke[buendel.BUENDEL_JS] = self.js.encode("utf-8")
        with tempfile.TemporaryDirectory() as ordner, ThreadPoolExecutor(NODE_PARALLEL) as pool:
            fehler = dict(zip(stuecke, pool.map(lambda i: _node_fehler(ordner, i, stuecke[i]), stuecke)))
        self.assertEqual({d: f for d, f in fehler.items() if f}, {})


def _node_fehler(ordner: str, datei: str, inhalt: bytes) -> str:
    """Prüft den Inhalt mit node --check in einer eigenen Datei im Ordner. Rückgabe: Meldung von node, leer, wenn lesbar."""
    pfad = os.path.join(ordner, datei.replace("/", "_"))
    with open(pfad, "wb") as f:
        f.write(inhalt)
    lauf = subprocess.run([NODE, "--check", pfad], capture_output=True, text=True, timeout=NODE_ZEIT)
    return "" if lauf.returncode == 0 else lauf.stderr[-2000:]

if __name__ == "__main__":
    unittest.main()
