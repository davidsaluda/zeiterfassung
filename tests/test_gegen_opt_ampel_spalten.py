# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zum Wunsch des Entwicklers vom 02.12.2026 „Ampel und Quote in zwei Spalten“, geschrieben nur aus dem Auftrag, nicht aus dem Bau.

Auftrag: Auf der Übersicht im Web-Design ab der Breite, ab der Heute-Karte | Gleitzeit nebeneinander stehen (Inhaltsspalte ab 860 px), stehen die Quote-Kacheln
in zwei Spalten: links „Quote-Ampel Monat“, darunter der Ring des Monats, rechts „Quote-Ampel Jahr“, darunter der Ring des Jahres. Handy und schmale Fenster
bleiben wie bisher (alle vier untereinander, volle Breite). Ist eine Kachel ausgeblendet (oder hat die Ampel keine Stufe, z. B. vergangener Zeitraum nach dem
Jahreswechsel), rückt die andere derselben Spalte nach oben; ist eine ganze Spalte leer, nimmt die andere die volle Breite. Ring und Text werden in der halben
Breite nicht abgeschnitten. Keine halben Pixel (CLAUDE.md, Design und Bedienung): die waagrechten Kanten der Kacheln liegen auf ganzen Pixeln. Die übrigen
Kacheln (Heute-Karte | Gleitzeit, Heute | Diese Woche, Urlaub | Krank, Freizeit) bleiben, wie sie sind. Neue Zustände der Design-Prüfung decken den Fall ab.

Gemessen wird wie in test_gegen_kacheln (dessen Treiber und Antworten des echten Dienstes, Demo mit festem Samen) die gezeichnete echte Übersicht in Chrome
ohne Fenster, hier mit festen Antworten der Quote-Ampel je Fall. Geprüft werden nur Rechtecke, nicht Klassen oder Hüllen: der Bau ist frei, wie er die
Spalten baut (Raster, Hülle, order …)."""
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
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app"), os.path.join(HIER, "..", "mobil", "web")]
import test_gegen_kacheln as gk  # noqa: E402

MIT_CHROME = gk.MIT_CHROME
ZUSTAENDE_DATEI = os.path.join(gk.PRUEFEN, "zustaende", "start.mjs")

# ---- Namen und Maße
QM, QJ, RM, RJ = "quote_monat", "quote_jahr", "monat", "jahr"   # Ampel Monat, Ampel Jahr, Ring Monat, Ring Jahr
VIER = [QM, RM, QJ, RJ]                                         # Standardfolge der Anordnung (Lesereihenfolge)
TITEL = [(QM, "Quote-Ampel Monat"), (QJ, "Quote-Ampel Jahr"), *gk.TITEL]
TOL = gk.TOL
PIXEL_TOL = 0.01                                                # px: Kante gilt als ganz, wenn sie so nah an einer ganzen Zahl liegt
HALB, VOLL = gk.HALB, gk.VOLL
SCHMAL = (375, 390, 430, 768)                                   # Handy und Tablet: Inhaltsspalte unter 860 px
BREIT = (1280, 1920)

# Feste Antworten der Quote-Ampel (Form wie bericht.quote_ampel): die längsten Sätze (rot mit Restzeit, gelb), damit die halbe Breite eng wird.
AMPEL_JAHR = {"stufe": "gelb", "geplant_min": 7200, "noetig": "24:30", "noetig_min": 1470, "grenze": 80, "quote": "–", "laeuft": False}
AMPEL_BEIDE = {"stufe": "rot", "geplant_min": 960, "noetig": "16:00", "noetig_min": 960, "grenze": 80, "quote": "–", "laeuft": False, "jahr": AMPEL_JAHR}
# Monat ohne Stufe (vergangener Monat, z. B. Blick nach dem Jahreswechsel): nur die Jahres-Ampel steht
AMPEL_OHNE_MONAT = {"stufe": "", "geplant_min": 0, "noetig": "0:00", "noetig_min": 0, "grenze": 80, "quote": "–", "laeuft": False, "jahr": AMPEL_JAHR}
GRENZE = {"ho_modus": "grenze"}

FAELLE = {
    **{f"breit-{b}": {"breite": b, "folge": None, "ampel": AMPEL_BEIDE, "konfig": GRENZE} for b in BREIT},
    "breit-ohne-ampel-jahr": {"breite": 1280, "folge": None, "aus": [QJ], "ampel": AMPEL_BEIDE, "konfig": GRENZE},
    "breit-ohne-ring-monat": {"breite": 1280, "folge": None, "aus": [RM], "ampel": AMPEL_BEIDE, "konfig": GRENZE},
    "breit-linke-spalte-leer": {"breite": 1280, "folge": None, "aus": [QM, RM], "ampel": AMPEL_BEIDE, "konfig": GRENZE},
    "breit-rechte-spalte-leer": {"breite": 1280, "folge": None, "aus": [QJ, RJ], "ampel": AMPEL_BEIDE, "konfig": GRENZE},
    "breit-ohne-beide-ampeln": {"breite": 1280, "folge": None, "aus": [QM, QJ], "ampel": AMPEL_BEIDE, "konfig": GRENZE},
    "breit-monat-ampel-leer": {"breite": 1280, "folge": None, "ampel": AMPEL_OHNE_MONAT, "konfig": GRENZE},
    "breit-1920-ohne-ring-monat": {"breite": 1920, "folge": None, "aus": [RM], "ampel": AMPEL_BEIDE, "konfig": GRENZE},
    "breit-schrift-130": {"breite": 1280, "folge": None, "schrift": 1.3, "ampel": AMPEL_BEIDE, "konfig": GRENZE},
    "breit-schrift-200": {"breite": 1280, "folge": None, "schrift": 2, "ampel": AMPEL_BEIDE, "konfig": GRENZE},
    **{f"schmal-{b}": {"breite": b, "folge": None, "ampel": AMPEL_BEIDE, "konfig": GRENZE} for b in SCHMAL},
    "schmal-375-ohne-ampel-jahr": {"breite": 375, "folge": None, "aus": [QJ], "ampel": AMPEL_BEIDE, "konfig": GRENZE},
}
SPALTEN_FAELLE = [f"breit-{b}" for b in BREIT]

# Haken im Treiber von test_gegen_kacheln: je Fall die Antwort der Quote-Ampel einsetzen
ANKER = 'if (fall.zutun) A["/zutun"] = fall.zutun;'
TREIBER = gk.TREIBER.replace(ANKER, ANKER + f' if (fall.ampel) A[{json.dumps(gk.QUOTE_AMPEL)}] = fall.ampel;')


_ANTWORTEN_DIENST = gk._antworten                              # vor dem Ersetzen in messen() gemerkt


def _antworten() -> dict:
    """Antworten des echten Dienstes wie in test_gegen_kacheln; die Quote-Ampel setzt jeder Fall selbst (fall.ampel)."""
    return _ANTWORTEN_DIENST()


@functools.lru_cache(maxsize=None)
def messen() -> dict:
    """Ein Chrome ohne Fenster misst alle FAELLE nacheinander (Treiber und Seite aus test_gegen_kacheln). Rückgabe: Fallname → Messung oder {"fehler": …}."""
    assert ANKER in gk.TREIBER, "Treiber von test_gegen_kacheln ohne Anker für die Antworten"
    with mock.patch.multiple(gk, FAELLE=FAELLE, TITEL=TITEL, TREIBER=TREIBER, _antworten=_antworten):
        innen = gk._innen()
    with tempfile.TemporaryDirectory(prefix="pruef-ampel-spalten-", ignore_cleanup_errors=True) as ordner:
        pathlib.Path(ordner, "innen.html").write_text(innen, encoding="utf-8")
        seite = pathlib.Path(ordner, "aussen.html")
        seite.write_text(gk.AUSSEN % json.dumps([[n, f["breite"]] for n, f in FAELLE.items()]), encoding="utf-8")
        aus = subprocess.run([gk.BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              "--virtual-time-budget=240000", "--window-size=2000,1100", "--dump-dom", seite.as_uri()],
                             capture_output=True, text=True, encoding="utf-8", timeout=600)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, "Messung ohne Ergebnis: " + aus.stderr[-800:]
    return json.loads(html.unescape(treffer.group(1)))


def fall(name: str) -> dict:
    """Messung eines Falls; AssertionError mit dem Fehler des Treibers, wenn die Übersicht nicht gezeichnet wurde."""
    m = messen()[name]
    if "fehler" in m:
        raise AssertionError(f"{name}: Übersicht nicht gezeichnet: {m['fehler'][:600]} (fehlende Antworten: {m.get('miss')})")
    return m


def k(m: dict, name: str) -> dict:
    """Gemessene Kachel nach Name; AssertionError, wenn sie fehlt."""
    return gk.kachel(m, name)


def namen(m: dict) -> list:
    """Kachelnamen in Quelltext-Folge (Lesereihenfolge des Screenreaders)."""
    return [x["name"] for x in m["kacheln"]]


@MIT_CHROME
class Grundlage(unittest.TestCase):
    """Der Treiber zeichnet die echte Übersicht mit allen vier Quote-Kacheln (sonst sagen die anderen Tests nichts)."""

    def test_alle_faelle_gezeichnet(self):
        for name, f in FAELLE.items():
            with self.subTest(fall=name):
                m = fall(name)
                self.assertEqual(m["miss"], [], "Antworten fehlen")
                ohne = set(f.get("aus", [])) | ({QM} if f["ampel"]["stufe"] == "" else set())
                for n in VIER:
                    if n not in ohne:
                        k(m, n)
                    else:
                        self.assertNotIn(n, namen(m), f"{n} ausgeblendet oder ohne Stufe, aber sichtbar")

    def test_design_nach_breite(self):
        """Ab 1280 px gilt das Web-Design, darunter je nach Breite Handy oder Web; die Fälle decken beide Seiten der 860-px-Grenze ab."""
        for b in BREIT:
            self.assertEqual(fall(f"breit-{b}")["design"], "web")
        self.assertEqual(fall("schmal-375")["design"], "handy")


_KachelHilfen = gk.Hilfen   # als Name gebunden: tests_laufen hielte eine Basis „gk.X“ sonst für eine Testklasse und liefe „Hilfen“ einzeln


class Hilfen(_KachelHilfen):
    """Gemeinsame Prüfungen der Spalten (Mixin)."""

    def assertSpalte(self, m, oben, unten, fallname):
        """unten steht direkt unter oben (gleiche linke Kante, gleiche Breite, ohne Überdeckung, Abstand höchstens zwei Lücken)."""
        a, b = k(m, oben), k(m, unten)
        self.assertLessEqual(abs(a["l"] - b["l"]), TOL, f"{fallname}: {unten} nicht unter {oben} (links {a['l']:.1f} / {b['l']:.1f})")
        self.assertLessEqual(abs(a["w"] - b["w"]), TOL, f"{fallname}: {oben} und {unten} verschieden breit ({a['w']:.1f} / {b['w']:.1f})")
        self.assertGreaterEqual(b["t"], a["b"] - TOL, f"{fallname}: {unten} überdeckt {oben}")
        self.assertLessEqual(b["t"] - a["b"], 2 * self.luecke(m) + TOL, f"{fallname}: Lücke zwischen {oben} und {unten} ({b['t'] - a['b']:.0f} px)")

    def assertNebenOben(self, m, links, rechts, fallname):
        """links und rechts beginnen auf gleicher Höhe nebeneinander, jede halb breit, ohne Überdeckung."""
        a, b = k(m, links), k(m, rechts)
        self.assertLessEqual(abs(a["t"] - b["t"]), TOL, f"{fallname}: {links} und {rechts} nicht oben auf gleicher Höhe ({a['t']:.0f} / {b['t']:.0f})")
        self.assertLess(a["r"], b["l"] + TOL, f"{fallname}: {links} steht nicht links neben {rechts}")
        self.assertAnteil(m, links, HALB, fallname)
        self.assertAnteil(m, rechts, HALB, fallname)

    @staticmethod
    def luecke(m) -> float:
        """Waagrechte Lücke zwischen Heute und Diese Woche (in jeder Breite ein Paar) als Maß für den Abstand der Karten."""
        return k(m, "woche")["l"] - k(m, "tag")["r"]


@MIT_CHROME
class ZweiSpalten(Hilfen, unittest.TestCase):
    """Breite Inhaltsspalte (1280 und 1920 px): links Ampel Monat über Ring Monat, rechts Ampel Jahr über Ring Jahr."""

    def test_alle_vier_in_zwei_spalten(self):
        for name in SPALTEN_FAELLE:
            with self.subTest(fall=name):
                m = fall(name)
                self.assertNebenOben(m, QM, QJ, name)
                self.assertSpalte(m, QM, RM, name)
                self.assertSpalte(m, QJ, RJ, name)

    def test_lesereihenfolge_spaltenweise(self):
        """Quelltext-Folge wie die Anordnung: Ampel Monat, Ring Monat, Ampel Jahr, Ring Jahr (erst die linke Spalte, dann die rechte)."""
        for name in SPALTEN_FAELLE:
            with self.subTest(fall=name):
                self.assertEqual([n for n in namen(fall(name)) if n in VIER], VIER)

    def test_spalten_nutzen_die_ganze_breite(self):
        """Linke Spalte am linken Rand des Rasters, rechte am rechten: keine Lücke außen."""
        for name in SPALTEN_FAELLE:
            with self.subTest(fall=name):
                m = fall(name)
                self.assertLessEqual(abs(k(m, QM)["l"] - m["dash"]["l"]), TOL)
                self.assertLessEqual(abs(k(m, QJ)["r"] - m["dash"]["r"]), TOL)

    def test_uebrige_kacheln_unveraendert(self):
        """Heute-Karte | Gleitzeit, darunter Heute | Diese Woche, dann der Block der Quoten, danach Urlaub | Krank und Freizeit."""
        for name in SPALTEN_FAELLE:
            with self.subTest(fall=name):
                m = fall(name)
                self.assertNebeneinander(m, "heute", "gleitzeit", name)
                self.assertNebeneinander(m, "tag", "woche", name)
                self.assertNebeneinander(m, "urlaub", "krank", name)
                oben, unten = k(m, "woche")["b"], k(m, "urlaub")["t"]
                for n in VIER:
                    self.assertGreaterEqual(k(m, n)["t"], oben - TOL, f"{name}: {n} über Diese Woche")
                    self.assertLessEqual(k(m, n)["b"], unten + TOL, f"{name}: {n} unter Urlaub")
                self.assertGreater(k(m, "freizeit")["t"], k(m, "urlaub")["b"] - TOL)

    def test_kanten_auf_ganzen_pixeln(self):
        """Keine halben Pixel: linke und rechte Kante jeder Quote-Kachel ganzzahlig (halbe Breite aus Prozent ergibt sonst x,5)."""
        for name in (*SPALTEN_FAELLE, "breit-ohne-ampel-jahr", "breit-linke-spalte-leer", "breit-1920-ohne-ring-monat"):
            m = fall(name)
            for n in VIER:
                if n not in namen(m):
                    continue
                for kante in ("l", "r"):
                    with self.subTest(fall=name, kachel=n, kante=kante):
                        wert = k(m, n)[kante]
                        self.assertLessEqual(abs(wert - round(wert)), PIXEL_TOL, f"{name}: {n}.{kante} = {wert}")

    def test_ring_und_text_nicht_abgeschnitten(self):
        """In der halben Breite ragt nichts aus der Kachel, nichts rollt, nichts wird abgeschnitten (auch bei 130 % und 200 % Schrift)."""
        for name in (*SPALTEN_FAELLE, "breit-ohne-ampel-jahr", "breit-schrift-130", "breit-schrift-200"):
            m = fall(name)
            for n in (n for n in VIER if n in namen(m)):
                with self.subTest(fall=name, kachel=n):
                    self.assertEqual(k(m, n)["ueber"], [])

    def test_raster_rollt_nicht_waagrecht(self):
        for name in (n for n in FAELLE if n.startswith("breit")):
            with self.subTest(fall=name):
                s = fall(name)["seite"]
                self.assertLessEqual(s["sw"], s["iw"] + 1)


@MIT_CHROME
class Nachruecken(Hilfen, unittest.TestCase):
    """Ausgeblendete oder leere Kacheln (Kacheln anpassen, Ampel ohne Stufe nach dem Jahreswechsel): die andere derselben Spalte rückt nach oben;
    ist eine Spalte ganz leer, nimmt die andere die volle Breite."""

    def test_ohne_ampel_jahr_ring_jahr_rueckt_hoch(self):
        m = fall("breit-ohne-ampel-jahr")
        self.assertNebenOben(m, QM, RJ, "breit-ohne-ampel-jahr")
        self.assertSpalte(m, QM, RM, "breit-ohne-ampel-jahr")

    def test_ohne_ring_monat_linke_spalte_nur_ampel(self):
        for name in ("breit-ohne-ring-monat", "breit-1920-ohne-ring-monat"):
            with self.subTest(fall=name):
                m = fall(name)
                self.assertNebenOben(m, QM, QJ, name)
                self.assertSpalte(m, QJ, RJ, name)

    def test_monat_ohne_stufe_wie_ausgeblendet(self):
        """Vergangener Monat (keine Stufe): die Ampel Monat fehlt ohne Lücke, der Ring Monat steht oben links neben der Ampel Jahr."""
        m = fall("breit-monat-ampel-leer")
        self.assertNebenOben(m, RM, QJ, "breit-monat-ampel-leer")
        self.assertSpalte(m, QJ, RJ, "breit-monat-ampel-leer")

    def test_ohne_beide_ampeln_ringe_nebeneinander(self):
        m = fall("breit-ohne-beide-ampeln")
        self.assertNebenOben(m, RM, RJ, "breit-ohne-beide-ampeln")

    def test_leere_spalte_andere_volle_breite(self):
        for name, oben, unten in (("breit-linke-spalte-leer", QJ, RJ), ("breit-rechte-spalte-leer", QM, RM)):
            with self.subTest(fall=name):
                m = fall(name)
                self.assertVoll(m, oben, name)
                self.assertVoll(m, unten, name)
                self.assertGreaterEqual(k(m, unten)["t"], k(m, oben)["b"] - TOL)

    def test_paare_danach_bleiben(self):
        for name in ("breit-ohne-ampel-jahr", "breit-ohne-ring-monat", "breit-linke-spalte-leer", "breit-monat-ampel-leer"):
            with self.subTest(fall=name):
                m = fall(name)
                self.assertNebeneinander(m, "urlaub", "krank", name)
                self.assertNebeneinander(m, "heute", "gleitzeit", name)


@MIT_CHROME
class SchmalUnveraendert(gk.Hilfen, unittest.TestCase):
    """Handy und schmale Fenster (Inhaltsspalte unter 860 px): alle vier untereinander, jede über die volle Breite, Folge wie die Anordnung."""

    def test_untereinander_volle_breite(self):
        for b in SCHMAL:
            name = f"schmal-{b}"
            with self.subTest(fall=name):
                m = fall(name)
                for n in VIER:
                    self.assertVoll(m, n, name)
                tops = [k(m, n)["t"] for n in VIER]
                self.assertEqual(tops, sorted(tops), f"{name}: nicht in der Folge {VIER} untereinander")
                for a, b2 in zip(VIER, VIER[1:]):
                    self.assertGreaterEqual(k(m, b2)["t"], k(m, a)["b"] - TOL, f"{name}: {b2} überdeckt {a}")

    def test_ausgeblendete_ampel_ohne_luecke(self):
        m = fall("schmal-375-ohne-ampel-jahr")
        for n in (QM, RM, RJ):
            self.assertVoll(m, n, "schmal-375-ohne-ampel-jahr")
        self.assertLessEqual(k(m, RJ)["t"] - k(m, RM)["b"], 2 * (k(m, "woche")["l"] - k(m, "tag")["r"]) + TOL)

    def test_ohne_ueberlauf(self):
        for b in SCHMAL:
            m = fall(f"schmal-{b}")
            for n in VIER:
                with self.subTest(fall=b, kachel=n):
                    self.assertEqual(k(m, n)["ueber"], [])


class Zustaende(unittest.TestCase):
    """Neue Zustände der Design-Prüfung (zustaende/start.mjs): Übersicht breit mit allen vier Quote-Kacheln, ohne Ampel Jahr, ohne Ring Monat.
    Die Namen legt der Bau fest; gesucht werden Zustände, die die Anordnung (UEBERSICHT_SPEICHER) mit genau diesen ausgeblendeten Kacheln setzen."""

    @classmethod
    def setUpClass(cls):
        """Liest die Zustandsdatei einmal und merkt je Zustand Name und Skript."""
        with open(ZUSTAENDE_DATEI, encoding="utf-8") as f:
            cls.text = f.read()
        # je Zustand Name und Skript: ["start/…", "start", `…`]
        cls.zustaende = dict(re.findall(r'\[\s*"(start/[^"]+)",\s*"start",\s*`(.*?)`\s*\]', cls.text, re.S))

    def mit_aus(self, *kacheln) -> list:
        """Zustände, deren Skript eine Anordnung mit allen genannten Kacheln unter aus speichert."""
        treffer = []
        for name, skript in self.zustaende.items():
            for liste in re.findall(r"aus:\s*\[([^\]]*)\]", skript):
                if all(f'"{n}"' in liste for n in kacheln):
                    treffer.append(name)
        return treffer

    def test_zustand_ohne_ampel_jahr(self):
        self.assertTrue(self.mit_aus(QJ), "kein Zustand blendet die Quote-Ampel Jahr aus")

    def test_zustand_ohne_ring_monat(self):
        self.assertTrue([n for n in self.mit_aus(RM) if "quote" in self.zustaende[n]], "kein Zustand blendet den Ring Monat bei sichtbaren Ampeln aus")

    def test_alte_pruefung_volle_breite_weg(self):
        """Der Zustand start/quote-ampeln verlangte bis 02.12.2026 alle vier über die volle Breite; das widerspricht dem Auftrag."""
        self.assertNotIn("Ampeln und Quoten nicht über die volle Breite", self.text)


if __name__ == "__main__":
    unittest.main()
