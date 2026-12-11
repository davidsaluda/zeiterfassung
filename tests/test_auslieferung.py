# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auslieferung der Oberfläche in der Web-App ohne Server (web_bauen.py, mobil/web/start.js) mit beliebig vielen Skript- und Stil-Dateien,
auch in Unterordnern (seiten/, bausteine/). Die Liste der Dateien steht nur in app/web/index.html (Umbauplan Phase 1, Festlegung B5).
Geprüft am heutigen Stand und an einem erfundenen Mini-Baum mit zwei Skripten in Unterordnern."""
import os
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HIER, "..", "app", "web")
ANBINDUNG_ORDNER = os.path.join(HIER, "..", "mobil", "web")
sys.path.insert(0, os.path.join(HIER, ".."))
from werkzeuge.bauen import web_bauen  # noqa: E402
import buendel  # noqa: E402

V = web_bauen.VERSION
MINI_HTML = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="grundlage.css">
<link rel="stylesheet" href="seiten/b.css">
</head>
<body>
<main id="inhalt"></main>
<script src="bausteine/a.js"></script>
<script src="seiten/b.js"></script>
</body>
</html>
"""
MINI_DATEIEN = {"index.html": MINI_HTML, "grundlage.css": "a{}", "seiten/b.css": "b{}", "bausteine/a.js": "const A = 1;",
                "seiten/b.js": "const B = A;", "seiten/hilfe_texte.js": "const H = 1;", "sw.js": "// Dienst-Skript der Server-Fassung"}


def lesen(name: str, ordner: str = WEB) -> str:
    """Text einer Datei (UTF-8)."""
    with open(os.path.join(ordner, name), encoding="utf-8") as f:
        return f.read()


def mini_baum(ordner: str, dateien: dict = MINI_DATEIEN) -> None:
    """Legt die erfundene Oberfläche (Pfad -> Text) in ordner an."""
    for name, text in dateien.items():
        pfad = os.path.join(ordner, *name.split("/"))
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


class StartseiteMitVielenDateien(unittest.TestCase):
    """startseite() liest alle Skripte und Stil-Dateien aus index.html, in der Reihenfolge der Seite."""

    def test_mini_baum_ein_start_skript_und_die_liste_in_der_reihenfolge(self):
        html = web_bauen.startseite(MINI_HTML)
        self.assertEqual(html.count("<script"), 1)
        self.assertIn(f'<script src="start.js?v={V}"></script>\n</body>', html)
        self.assertIn('<body data-skripte="bausteine/a.js seiten/b.js">', html)
        self.assertNotIn('src="bausteine/a.js"', html)

    def test_mini_baum_jede_stil_datei_mit_kennung_und_start_css_zuletzt(self):
        html = web_bauen.startseite(MINI_HTML)
        a = html.index(f'<link rel="stylesheet" href="grundlage.css?v={V}">')
        b = html.index(f'<link rel="stylesheet" href="seiten/b.css?v={V}">')
        s = html.index(f'<link rel="stylesheet" href="start.css?v={V}">')
        self.assertLess(a, b)
        self.assertLess(b, s)
        self.assertLess(s, html.index("</head>"))
        self.assertEqual(html.count("start.css"), 1)
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', html)            # andere Verweise bleiben, wie sie sind
        self.assertIn('<link rel="icon" href="icon.svg" type="image/svg+xml">', html)
        self.assertIn('http-equiv="Content-Security-Policy"', html)

    def test_ohne_skript_oder_stil_bricht_der_bau_ab(self):
        for weg in ('<script src="bausteine/a.js"></script>\n<script src="seiten/b.js"></script>\n',
                    '<link rel="stylesheet" href="grundlage.css">\n<link rel="stylesheet" href="seiten/b.css">\n'):
            with self.subTest(weg=weg[:20]), self.assertRaises(SystemExit):
                web_bauen.startseite(MINI_HTML.replace(weg, ""))

    def test_skript_oder_stil_in_fremder_form_bricht_den_bau_ab(self):
        for alt, neu in (('<script src="seiten/b.js"></script>', '<script src="seiten/b.js" defer></script>'),
                         ('<script src="seiten/b.js"></script>', '<script type="module" src="seiten/b.js"></script>'),
                         ('<script src="seiten/b.js"></script>', '<script>const B = 2;</script>'),
                         ('<link rel="stylesheet" href="seiten/b.css">', '<link rel="stylesheet" href="seiten/b.css" media="print">')):
            with self.subTest(neu=neu), self.assertRaises(SystemExit):
                web_bauen.startseite(MINI_HTML.replace(alt, neu))

    def test_nur_einfache_zeichen_im_namen(self):
        for name in ("ü.js", "seiten/ä.js"):
            with self.subTest(name=name), self.assertRaises(SystemExit):
                web_bauen.startseite(MINI_HTML.replace("seiten/b.js", name))

    def test_heutiger_stand_laedt_dieselbe_liste_wie_index_html(self):
        quelle = lesen("index.html")
        html = web_bauen.startseite(quelle)
        namen = web_bauen.SKRIPT.findall(quelle)
        self.assertTrue(namen)
        self.assertEqual(quelle.count("<script"), len(namen) + quelle.count(web_bauen.buendel.VORAB))   # jedes Skript in der Form, die der Ausdruck kennt, dazu die Vorab-Prüfung
        self.assertEqual(quelle.count('rel="stylesheet"'), len(web_bauen.STIL.findall(quelle)))
        self.assertIn(f'<body data-skripte="{" ".join(namen)}">', html)
        self.assertEqual(html.count("<script"), 2)                                  # Vorab-Prüfung (ES5, browserpruefung.js) und start.js
        self.assertIn(f'<script src="start.js?v={V}"></script>', html)             # daran erkennt das Dienst-Skript die Startseite dieser Version
        for stil in web_bauen.STIL.findall(quelle):
            self.assertIn(f'href="{stil}?v={V}"', html)


class DateienDerOberflaeche(unittest.TestCase):
    """oberflaeche_sammeln() nimmt app/web samt Unterordnern; die Anbindung aus mobil/web überschreibt nie still eine Datei der Oberfläche."""

    def test_mini_baum_mit_unterordnern(self):
        with tempfile.TemporaryDirectory() as ordner:
            mini_baum(ordner)
            seite = web_bauen.oberflaeche_sammeln(ordner)
        self.assertEqual(sorted(seite), sorted(set(MINI_DATEIEN) - set(web_bauen.NICHT_AUS_WEB)))
        self.assertEqual(seite["seiten/b.js"], b"const B = A;")
        for name in web_bauen.SKRIPT.findall(MINI_HTML) + web_bauen.STIL.findall(MINI_HTML):
            self.assertIn(name, seite)

    def test_nur_das_dienst_skript_der_obersten_ebene_bleibt_draussen(self):
        with tempfile.TemporaryDirectory() as ordner:
            mini_baum(ordner, {**MINI_DATEIEN, "seiten/sw.js": "const S = 1;"})
            self.assertIn("seiten/sw.js", web_bauen.oberflaeche_sammeln(ordner))

    def test_name_der_anbindung_in_der_oberflaeche_bricht_den_bau_ab(self):
        for name in web_bauen.ANBINDUNG:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as ordner:
                mini_baum(ordner, {**MINI_DATEIEN, name: "// gleichnamig"})
                with self.assertRaises(SystemExit):
                    web_bauen.oberflaeche_sammeln(ordner)

    def test_datei_aus_index_html_fehlt_in_der_oberflaeche(self):
        for name in ("seiten/c.js", "../server.js", "seiten/../../x.js", "//fremd.example/x.js", "seiten/c.css"):
            html = MINI_HTML.replace("seiten/b.css" if name.endswith(".css") else "seiten/b.js", name)
            with self.subTest(name=name), self.assertRaises(SystemExit):
                web_bauen.oberflaeche_pruefen({**{n: t.encode() for n, t in MINI_DATEIEN.items()}, "index.html": html.encode()})

    def test_mini_baum_vollstaendig(self):
        web_bauen.oberflaeche_pruefen({n: t.encode() for n, t in MINI_DATEIEN.items()})

    def test_heutiger_stand_hat_jede_datei_aus_index_html(self):
        seite = web_bauen.oberflaeche_sammeln(WEB)
        web_bauen.oberflaeche_pruefen(seite)
        quelle = lesen("index.html")
        for name in web_bauen.SKRIPT.findall(quelle) + web_bauen.STIL.findall(quelle):
            self.assertIn(name, seite)
        self.assertNotIn("sw.js", seite)


class DienstSkript(unittest.TestCase):
    """Das Dienst-Skript führt Dateien in Unterordnern unter ihrem Pfad in der Seite, sonst fehlten sie offline."""

    def test_datei_im_unterordner_steht_in_der_liste(self):
        skript = web_bauen.dienst_skript({"seiten/b.js": b"x", "index.html": b""}).decode("utf-8")
        self.assertIn('"seiten/b.js"', skript)


class LaderDerWebApp(unittest.TestCase):
    """mobil/web/start.js lädt die Skripte aus data-skripte nacheinander in der Reihenfolge der Seite."""

    def setUp(self):
        """Liest start.js aus dem Ordner der Anbindung."""
        self.start = lesen("start.js", ANBINDUNG_ORDNER)

    def test_liste_wird_beim_start_gelesen(self):
        self.assertIn('const SKRIPTE = (document.body.dataset.skripte || "").split(" ").filter(Boolean);', self.start)
        self.assertLess(self.start.index("dataset.skripte"), self.start.index("await "))

    def test_reihenfolge_bleibt_erhalten(self):
        self.assertIn("s.async = false;", self.start)                  # eingefügte Skripte liefen sonst in der Reihenfolge ihrer Ankunft
        self.assertIn('s.src = name + "?v=" + VERSION;', self.start)
        self.assertNotIn('"app.js?v="', self.start)


class BuendelDerOberflaeche(unittest.TestCase):
    """Skripte und Stile aus index.html als je eine Datei (Tempo-Messung 22.11.2026: 74 Anfragen beim Erstladen): Reihenfolge der Seite,
    Code unverändert (nur Kommentare fallen weg, tests/test_buendel_kuerzen.py), Urheberhinweis am Kopf; für Dienst und Bau dieselbe Funktion."""

    def test_reihenfolge_und_code_unveraendert(self):
        teile = buendel.bestandteile(MINI_HTML)
        self.assertEqual(teile, {buendel.BUENDEL_JS: ["bausteine/a.js", "seiten/b.js"], buendel.BUENDEL_CSS: ["grundlage.css", "seiten/b.css"]})
        js = buendel.buendel(buendel.BUENDEL_JS, teile[buendel.BUENDEL_JS], lambda n: MINI_DATEIEN[n].encode()).decode("utf-8")
        self.assertLess(js.index("const A = 1;"), js.index("const B = A;"))
        css = buendel.buendel(buendel.BUENDEL_CSS, teile[buendel.BUENDEL_CSS], lambda n: MINI_DATEIEN[n].encode()).decode("utf-8")
        self.assertLess(css.index("a{}"), css.index("b{}"))

    def test_urheber_am_kopf_und_streng(self):
        js = buendel.buendel(buendel.BUENDEL_JS, ["bausteine/a.js"], lambda n: b"const A = 1;").decode("utf-8")
        zeilen = js.splitlines()
        self.assertEqual(zeilen[0], '"use strict";')
        self.assertIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)", zeilen[1])
        css = buendel.buendel(buendel.BUENDEL_CSS, ["a.css"], lambda n: b"a{}").decode("utf-8")
        self.assertTrue(css.startswith("/*"))
        self.assertIn("Erstellt mit Unterstützung von KI (Claude, Anthropic)", css.splitlines()[0])

    def test_dateien_ohne_zeilenende_trennen_sauber(self):
        js = buendel.buendel(buendel.BUENDEL_JS, ["a.js", "b.js"], lambda n: b"const A = 1" if n == "a.js" else b"(1)").decode("utf-8")
        self.assertIn("const A = 1\n", js)                                      # sonst liefe „const A = 1(1)“ zusammen

    def test_nur_dateien_im_ordner(self):
        for name in ("../server.py", "seiten/../../x.js", "/etc/x.js", "seiten//x.js", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                buendel.buendel(buendel.BUENDEL_JS, [name], lambda n: b"")

    def test_seite_nennt_nur_die_buendel(self):
        html = buendel.mit_buendel(MINI_HTML)
        self.assertEqual(web_bauen.SKRIPT.findall(html), [buendel.BUENDEL_JS])
        self.assertEqual(web_bauen.STIL.findall(html), [buendel.BUENDEL_CSS])
        self.assertLess(html.index(buendel.BUENDEL_CSS), html.index("</head>"))
        self.assertLess(html.index('<main id="inhalt">'), html.index(buendel.BUENDEL_JS))
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', html)
        self.assertNotIn("\n\n", html)                                           # weggefallene Einträge lassen keine Leerzeilen

    def test_heutiger_stand_ohne_eigene_datei_namens_buendel(self):
        for name in buendel.NAMEN:
            self.assertFalse(os.path.exists(os.path.join(WEB, name)), name)


class BauMitBuendel(unittest.TestCase):
    """Die Web-App ohne Server bekommt statt der Einzeldateien die zwei Bündel; Dateien außerhalb der Liste bleiben."""

    def test_einzeldateien_weg_buendel_da(self):
        seite = web_bauen.buendel_einsetzen({n: t.encode() for n, t in MINI_DATEIEN.items()})
        for name in web_bauen.SKRIPT.findall(MINI_HTML) + web_bauen.STIL.findall(MINI_HTML):
            self.assertNotIn(name, seite)
        self.assertIn(b"const B = A;", seite[buendel.BUENDEL_JS])
        self.assertIn(b"b{}", seite[buendel.BUENDEL_CSS])
        self.assertIn("seiten/hilfe_texte.js", seite)                           # steht nicht in index.html: bleibt, wie es ist
        html = web_bauen.startseite(seite["index.html"].decode("utf-8"))
        self.assertIn(f'<body data-skripte="{buendel.BUENDEL_JS}">', html)
        self.assertIn(f'href="{buendel.BUENDEL_CSS}?v={V}"', html)
        self.assertLess(html.index(buendel.BUENDEL_CSS), html.index("start.css"))

    def test_gleichnamige_datei_in_der_oberflaeche_bricht_den_bau_ab(self):
        for name in buendel.NAMEN:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as ordner:
                mini_baum(ordner, {**MINI_DATEIEN, name: "// gleichnamig"})
                with self.assertRaises(SystemExit):
                    web_bauen.oberflaeche_sammeln(ordner)


class DateienGeschlossen(unittest.TestCase):
    """Der Bau las über 100 Dateien mit open(...).read() und schloss sie nicht (ResourceWarning)."""

    def test_kein_offenes_lesen(self):
        with open(web_bauen.__file__, encoding="utf-8") as f:
            self.assertNotRegex(f.read(), r"open\([^)]*\)\.read\(")


if __name__ == "__main__":
    unittest.main()
