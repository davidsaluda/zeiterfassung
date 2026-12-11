# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Bündel kürzen“ (Plan 09.12.2026, Team T3; Entscheidung des Entwicklers 09.12.2026): Das ausgelieferte Bündel verliert reine
Kommentarzeilen (JS „//“) bzw. Kommentarblöcke (CSS „/* */“); Urheberkopf, Herkunftsmarke und "use strict" bleiben, Code bleibt bytegleich,
die Quellen in app/web bleiben unverändert. Geprüft nur über die öffentliche Schnittstelle buendel.buendel und ihre zwei Verbraucher
(Dienst server.buendel_der_oberflaeche, Bau web_bauen.buendel_einsetzen), an erfundenen Mini-Dateien und an der heutigen Oberfläche.
Der Zerleger unten (CSS-Kommentare) gehört nur dem Test; er ist absichtlich unabhängig von der Umsetzung. Vorlagen-Wächter und
node --check, Kopf und Marke, Quellzuordnung //#, JS-Codezeilen und Funktionsnamen der heutigen Oberfläche stehen nur in
tests/test_buendel_kuerzen.py."""
import gzip
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HIER, "..", "app", "web")
sys.path.insert(0, os.path.join(HIER, ".."))
import buendel  # noqa: E402
import server  # noqa: E402
from werkzeuge.bauen import web_bauen  # noqa: E402

JS, CSS = buendel.BUENDEL_JS, buendel.BUENDEL_CSS
# gzip-Gewinn mindestens 15 % (gemessen 09.12.: JS -30 %, CSS -53 %); weniger heißt: Kürzung greift nicht
MINDEST_GEWINN = 0.15
KOMMENTAR_ZEILE_JS = re.compile(r"^\s*//")
QUELLZUORDNUNG_JS = "//#"                           # //# sourceMappingURL u. ä.: bleibt (ablaeufe.md Punkt 16)
FUNKTIONSNAME = re.compile(r"\bfunction\s*\*?\s*([A-Za-z_$][\w$]*)|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=")


def _text(daten: bytes) -> str:
    """Bytes als UTF-8."""
    return daten.decode("utf-8")


def _lesen(datei: str) -> bytes:
    """Datei der heutigen Oberfläche (app/web) als Bytes."""
    with open(os.path.join(WEB, datei), "rb") as f:
        return f.read()


def _heutige_liste() -> dict:
    """{Bündelname: Dateien} aus der heutigen index.html."""
    return buendel.bestandteile(_text(_lesen("index.html")))


def _zerlegen(name: str, buendel_text: str, dateien: list) -> dict:
    """{Datei: ihr Teil im Bündel}, geschnitten an den genauen Herkunftsmarken in der erwarteten Reihenfolge (Quellen enthalten selbst
    Zeilen „// ---- Thema“, deshalb nie an „// ----“ allgemein schneiden). Fehler: AssertionError, wenn eine Marke fehlt."""
    teile, rest = {}, buendel_text
    marken = [buendel.MARKE[name].format(d) for d in dateien]
    assert rest.startswith(buendel.KOPF[name]), "Urheberkopf fehlt am Anfang"
    rest = rest[len(buendel.KOPF[name]):]
    for i, datei in enumerate(dateien):
        assert rest.startswith(marken[i]), f"Marke von {datei} fehlt oder steht nicht an ihrer Stelle"
        rest = rest[len(marken[i]):]
        ende = rest.find(marken[i + 1]) if i + 1 < len(marken) else len(rest)
        assert ende >= 0, f"Marke nach {datei} fehlt"
        teile[datei], rest = rest[:ende], rest[ende:]
    return teile


def _js_codezeilen(text: str) -> list:
    """Zeilen, die weder leer noch reine //-Kommentarzeile sind (Zeilenende \\r bleibt ab, Inhalt bytegleich)."""
    return [z.rstrip("\r") for z in text.split("\n") if z.strip() and not KOMMENTAR_ZEILE_JS.match(z)]


def _css_ohne_kommentare(text: str) -> str:
    """CSS ohne /* */-Blöcke, Strings ("…", '…') unberührt. Nur für den Vergleich im Test."""
    aus, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            aus.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("/*", i):
            ende = text.find("*/", i + 2)
            i = n if ende < 0 else ende + 2
        else:
            aus.append(c)
            i += 1
    return "".join(aus)


def _css_codezeilen(text: str) -> list:
    """Nicht leere Zeilen nach dem Entfernen aller Kommentare, ohne Leerraum am Rand (Kommentare am Zeilenende dürfen entfallen)."""
    return [z.strip() for z in _css_ohne_kommentare(text).split("\n") if z.strip()]


def _funktionsnamen(text: str) -> set:
    """Namen aus „function x“ und „const|let|var x =“, nur aus Codezeilen (Kommentare nennen oft Funktionen, die es nicht gibt)."""
    return {a or b for z in _js_codezeilen(text) for a, b in FUNKTIONSNAME.findall(z)}


def _js(dateien: dict) -> str:
    """Bündel JS aus erfundenen Dateien {Name: Text}, in dieser Reihenfolge."""
    return _text(buendel.buendel(JS, list(dateien), lambda d: dateien[d].encode("utf-8")))


def _css(dateien: dict) -> str:
    """Bündel CSS aus erfundenen Dateien {Name: Text}, in dieser Reihenfolge."""
    return _text(buendel.buendel(CSS, list(dateien), lambda d: dateien[d].encode("utf-8")))


class KuerzenJsMini(unittest.TestCase):
    """Erfundene Skripte: was wegfällt, was bleibt."""

    def test_reine_kommentarzeilen_fallen_weg(self):
        js = _js({"a.js": '"use strict";\n// erklärt\n    // eingerückt\nconst A = 1;\n'})
        self.assertNotIn("erklärt", js)
        self.assertNotIn("eingerückt", js)
        self.assertIn("const A = 1;\n", js)

    def test_kommentar_am_zeilenende_bleibt(self):
        js = _js({"a.js": "const A = 1;   // Grund\n"})
        self.assertIn("const A = 1;   // Grund\n", js)

    def test_vorlage_und_strings_mit_schraegstrichen_bleiben(self):
        quelle = 'const U = "https://beispiel.invalid/x";\nconst R = /\\/\\/ x/;\nconst T = `a\n  b // kein Kommentar\nc`;\n'
        self.assertEqual(_js_codezeilen(_zerlegen(JS, _js({"a.js": quelle}), ["a.js"])["a.js"]), _js_codezeilen(quelle))

    def test_crlf_und_umlaute_bytegleich(self):
        quelle = '"use strict";\r\n// Größe ©\r\nconst Ü = "Büro © ä";\r\n'
        teil = _zerlegen(JS, _js({"a.js": quelle}), ["a.js"])["a.js"]
        self.assertNotIn("Größe", teil)
        self.assertIn('const Ü = "Büro © ä";\r\n', teil)

    def test_leere_datei_und_datei_nur_aus_kommentar(self):
        teile = _zerlegen(JS, _js({"a.js": "", "b.js": "// nur Kommentar\n// noch einer", "c.js": "const C = 1;"}), ["a.js", "b.js", "c.js"])
        self.assertEqual(_js_codezeilen(teile["a.js"]) + _js_codezeilen(teile["b.js"]), [])
        self.assertNotIn("Kommentar", teile["b.js"])
        self.assertEqual(_js_codezeilen(teile["c.js"]), ["const C = 1;"])

    def test_letzte_zeile_kommentar_ohne_zeilenende_trennt_sauber(self):
        js = _js({"a.js": "const A = 1\n// Ende", "b.js": "(1)"})
        self.assertNotIn("Ende", js)
        self.assertIn("const A = 1\n" + buendel.MARKE[JS].format("b.js") + "(1)", js)   # sonst liefe „const A = 1(1)“ zusammen

    def test_funktionsnamen_bleiben(self):
        quelle = "// function geist() {}\nfunction echt() {}\nconst pfeil = () => 1;\n  // const alt = 2;\n"
        teil = _zerlegen(JS, _js({"a.js": quelle}), ["a.js"])["a.js"]
        self.assertEqual(_funktionsnamen(teil), {"echt", "pfeil"})
        self.assertNotIn("geist", teil)

    def test_pfadschutz_bleibt(self):
        for name in ("../server.py", "seiten/../../x.js", "/etc/x.js", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                buendel.buendel(JS, [name], lambda d: b"// x\n")


class KuerzenCssMini(unittest.TestCase):
    """Erfundene Stile: Kommentarblöcke fallen weg, Regeln und Strings bleiben."""

    def test_blockkommentare_fallen_weg(self):
        css = _css({"a.css": "/* Kopf der Datei */\n/* über\n   mehrere Zeilen */\na{color:red}\n"})
        self.assertNotIn("Kopf der Datei", css)
        self.assertNotIn("mehrere Zeilen", css)
        self.assertIn("a{color:red}", css)

    def test_kommentar_im_string_bleibt(self):
        css = _css({"a.css": 'a::before{content:"/* bleibt */"}\nb{background:url("data:x//y")}\n'})
        self.assertIn('content:"/* bleibt */"', css)
        self.assertIn('url("data:x//y")', css)

    def test_regel_mit_kommentar_am_ende_bleibt_als_regel(self):
        teil = _zerlegen(CSS, _css({"a.css": "a{color:red}   /* Grund */\n"}), ["a.css"])["a.css"]
        self.assertEqual(_css_codezeilen(teil), ["a{color:red}"])

    def test_leere_datei_und_nur_kommentar(self):
        teile = _zerlegen(CSS, _css({"a.css": "", "b.css": "/* nur */", "c.css": "c{}"}), ["a.css", "b.css", "c.css"])
        self.assertNotIn("nur", teile["b.css"])
        self.assertEqual(_css_codezeilen(teile["c.css"]), ["c{}"])


class HeutigeOberflaeche(unittest.TestCase):
    """Das Bündel der heutigen Quellen: Code gleich, Kommentare weg, Gewinn messbar, Quellen unverändert."""

    @classmethod
    def setUpClass(cls):
        """Liest Liste und Quellen einmal und baut daraus beide Bündel samt Teilen je Datei."""
        cls.liste = _heutige_liste()
        cls.quellen = {d: _lesen(d) for name in (JS, CSS) for d in cls.liste[name]}
        cls.bündel = {name: buendel.buendel(name, cls.liste[name], _lesen) for name in (JS, CSS)}
        cls.teile = {name: _zerlegen(name, _text(cls.bündel[name]), cls.liste[name]) for name in (JS, CSS)}

    def test_css_code_je_datei_gleich(self):
        for datei, teil in self.teile[CSS].items():
            with self.subTest(datei=datei):
                self.assertEqual(_css_codezeilen(teil), _css_codezeilen(_text(self.quellen[datei])))

    def test_js_ohne_reine_kommentarzeilen(self):
        for datei, teil in self.teile[JS].items():
            with self.subTest(datei=datei):
                rest = [z for z in teil.split("\n") if KOMMENTAR_ZEILE_JS.match(z) and not z.lstrip().startswith(QUELLZUORDNUNG_JS)]
                self.assertEqual(rest, [], f"{len(rest)} Kommentarzeilen, erste: {rest[:1]}")

    def test_css_ohne_kommentare(self):
        for datei, teil in self.teile[CSS].items():
            with self.subTest(datei=datei):
                self.assertEqual(teil, _css_ohne_kommentare(teil), "Kommentarblock im Bündel")

    def test_gzip_gewinn_deutlich(self):
        for name in (JS, CSS):
            with self.subTest(name=name):
                lang = buendel.KOPF[name].encode() + b"".join(buendel.MARKE[name].format(d).encode() + self.quellen[d] + b"\n"
                                                                for d in self.liste[name])
                kurz, voll = len(gzip.compress(self.bündel[name], 9)), len(gzip.compress(lang, 9))
                self.assertLessEqual(kurz, voll * (1 - MINDEST_GEWINN), f"gzip {kurz} statt höchstens {int(voll * (1 - MINDEST_GEWINN))}")

    def test_skripte_behalten_urheberkopf(self):
        for datei in self.liste[JS]:                  # Quellen unverändert: der Kopf je Skript-Datei (tests/test_urheber.py) bleibt in app/web
            with self.subTest(datei=datei):
                self.assertIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)", "".join(_text(self.quellen[datei]).split("\n")[:2]))


class Verbraucher(unittest.TestCase):
    """Dienst und Bau liefern dasselbe gekürzte Bündel (ein Ort: buendel.buendel)."""

    MINI_HTML = ('<!doctype html>\n<html lang="de">\n<head>\n<link rel="stylesheet" href="a.css">\n</head>\n<body>\n'
                 '<main id="inhalt"></main>\n<script src="a.js"></script>\n</body>\n</html>\n')
    MINI = {"index.html": MINI_HTML, "a.js": '"use strict";\n// Erklärung Dienst\nconst A = 1;\n', "a.css": "/* Erklärung Stil */\na{}\n"}

    def test_bau_kuerzt(self):
        seite = web_bauen.buendel_einsetzen({n: t.encode("utf-8") for n, t in self.MINI.items()})
        self.assertNotIn(b"Erkl", seite[JS] + seite[CSS])
        self.assertIn(b"const A = 1;", seite[JS])

    def test_dienst_kuerzt_wie_bau(self):
        seite = web_bauen.buendel_einsetzen({n: t.encode("utf-8") for n, t in self.MINI.items()})
        with tempfile.TemporaryDirectory() as ordner:
            for n, t in self.MINI.items():
                with open(os.path.join(ordner, n), "w", encoding="utf-8", newline="") as f:
                    f.write(t)
            with mock.patch.object(server, "WEB", ordner), mock.patch.dict(server._BUENDEL_MERKER, clear=True):
                for name in (JS, CSS):
                    with self.subTest(name=name):
                        self.assertEqual(server.buendel_der_oberflaeche(name)[0], seite[name])
                        self.assertNotIn(b"Erkl", seite[name])

    def test_dienst_fehler_ohne_details(self):
        with tempfile.TemporaryDirectory() as ordner, mock.patch.object(server, "WEB", ordner), \
                mock.patch.dict(server._BUENDEL_MERKER, clear=True):
            with self.assertRaises(server.Fehler) as fehler:
                server.buendel_der_oberflaeche(JS)
        self.assertNotIn(ordner, str(fehler.exception))
        self.assertEqual(str(fehler.exception), "Nicht gefunden")


if __name__ == "__main__":
    unittest.main()
