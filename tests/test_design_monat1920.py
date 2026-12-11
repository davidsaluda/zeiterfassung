# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fund der Messung „fenster“ (Monat am Rechner ab 1512 px, Jahres-Prognose aufgeklappt).

Eigene Datei, weil andere Teams parallel an test_design.py und test_design_d4*.py anfügen."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import WEB, alle_stile, bloecke, norm, seiten_css  # noqa: E402

BREIT = "@media(min-width:1512px)"
LINKS = "body[data-design=web][data-seite=monat].monat-grid.links"


def web_datei(name: str) -> str:
    """Unveränderter Text einer Datei der Oberfläche (app/web)."""
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


def klebt_in_node(oben: int, hoehe: int, fenster: int) -> list:
    """Führt monatKlebt() aus grundlage.js in Node mit nachgebildetem DOM aus; gibt die Aufrufe von classList.toggle zurück."""
    quelle = web_datei("grundlage.js")
    luft = re.search(r"const KLEBE_LUFT = \d+;", quelle).group(0)
    funktion = re.search(r"function monatKlebt\(\) \{.*?\n\}", quelle, re.S).group(0)
    prog = "\n".join([
        "const AUFRUFE = [];",
        f"const l = {{offsetHeight: {hoehe}, classList: {{toggle: (k, an) => AUFRUFE.push([k, an])}}, querySelector: () => null}};",
        f"const g = {{getBoundingClientRect: () => ({{top: {oben}}}), querySelector: s => s === '.links' ? l : null}};",
        "const document = {querySelector: s => s === '#inhalt .monat-grid' ? g : null};",
        f"const getComputedStyle = () => ({{position: 'static'}}), scrollY = 0, innerHeight = {fenster};",
        luft, funktion, "monatKlebt(); console.log(JSON.stringify(AUFRUFE));"])
    with tempfile.TemporaryDirectory() as ordner:
        datei = os.path.join(ordner, "klebt.js")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(prog)
        try:
            lauf = subprocess.run(["node", datei], capture_output=True, text=True, encoding="utf-8", timeout=60)
        except subprocess.TimeoutExpired:
            raise AssertionError("Node hat monatKlebt() nicht binnen 60 s ausgeführt") from None
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


class MonatKennzahlenKnoepfeSichtbar(unittest.TestCase):
    """1920 breit, Jahres-Prognose offen: Stempeluhr, Heute eintragen und Monats-PDF müssen im Fenster erreichbar bleiben.
    Der alte Aufbau (Spalte max-height:calc(100vh-300px), Karte rollt, Knopfzeile fest unten) wurde mit fix/monatsrand bewusst entfernt:
    Die Karte rollt ab 1512 px nie in sich (die Jahr-Box war abgeschnitten); die Spalte klebt nur mit Klasse „klebt“, wenn sie ins Fenster passt
    (monatKlebt() in grundlage.js); ab 1800 px steht die Jahres-Prognose neben den Kennzahlen. Diese Tests sichern den neuen Aufbau."""

    def setUp(self):
        """Holt aus den Stilen der Seite Monat den Block für breite Fenster."""
        self.breit = "".join(bloecke(norm(seiten_css(["monat"])), BREIT))

    def regel(self, auswahl):
        """Liefert die Regeln des breiten Blocks für die Auswahl."""
        return "".join(bloecke(self.breit, auswahl))

    def test_spalte_klebt_nur_mit_klasse(self):
        """Ohne Klasse „klebt“ rollt die Spalte mit der Seite; keine feste Höhengrenze."""
        self.assertIn("position:static", self.regel(LINKS + ":not(.klebt)"))
        self.assertNotIn("max-height", self.breit)

    def test_karte_rollt_nicht_in_sich(self):
        """Ab 1512 px begrenzt und rollt keine Regel des Monats (weder Spalte noch Karte)."""
        self.assertTrue(self.breit)
        for teil in ("overflow-y:auto", "overflow:auto", "max-height"):
            with self.subTest(teil=teil):
                self.assertNotIn(teil, self.breit)

    def test_knoepfe_in_einer_zeile(self):
        """Stempeluhr, Heute eintragen, Monats-PDF teilen sich eine Zeile; keine feste Knopfzeile unten."""
        knoepfe = "".join(bloecke(self.breit, "body[data-design=web][data-seite=monat].links.monat-schnell>*"))
        for teil in ("flex:1 1 auto", "font-size:var(--schrift-3)"):
            with self.subTest(teil=teil):
                self.assertIn(teil.replace(" ", ""), knoepfe)
        # klebend ist die Spalte nur über die Grundregel in grundlage.css (mit Klasse „klebt“, siehe test_spalte_klebt_nur_mit_klasse)
        self.assertIn("body[data-design=web].monat-grid.links{position:sticky;top:12px}", norm(web_datei("grundlage.css")))

    def test_schmal_ohne_grenze(self):
        """Unter 1512 px steht die Spalte unter dem Raster und rollt mit der Seite: dort keine Höhengrenze."""
        schmal = "".join(bloecke(norm(seiten_css(["monat"])), "@media(max-width:1511px)"))
        self.assertIn(LINKS + "{position:static}", schmal)
        self.assertNotIn("max-height", schmal)

    def test_prognose_ab_1800_daneben(self):
        """Ab 1800 px steht die offene Jahres-Prognose neben den Kennzahlen, die Karte bleibt niedrig."""
        sehr = "".join(bloecke(norm(seiten_css(["monat"])), "@media(min-width:1800px)"))
        offen = "body[data-design=web][data-seite=monat].monat-grid:has(details.jp-auf[open])"
        self.assertIn("grid-template-columns:minmax(0,1fr)740px", "".join(bloecke(sehr, offen)))
        self.assertIn("grid-template-columns:1fr1fr", sehr)
        # Seit D5 (Plan 09.12.2026) ist die Prognose eine eigene Karte: sie steht in der rechten Spalte neben Monat und Zählern, über deren ganze Höhe
        spalten = "".join(bloecke(sehr, "body[data-design=web][data-seite=monat].links:has(details.jp-auf[open])"))
        self.assertIn("grid-template-columns:1fr1fr", spalten)
        prognose = "".join(bloecke(sehr, "body[data-design=web][data-seite=monat].links:has(details.jp-auf[open])>.monat-prognose"))
        for teil in ("grid-column:2", "grid-row:1/span3"):
            with self.subTest(teil=teil):
                self.assertIn(teil, prognose)

    def test_jahres_prognose_ab_1800_dicht(self):
        """Mit der Demo-Leiste (80 px) und 44-px-Knöpfen war die Karte bei 1920 × 900 626 px hoch und klebte nicht (248 + 646 + 12 > 900, Rückkehr der
        Rückmeldung 1900 × 906): In der offenen Jahres-Prognose neben den Kennzahlen sind Abstand oben, Überschrift der Varianten und Abstand unter
        den Varianten je 4 px knapper; die Knöpfe selbst bleiben mindestens 44 px hoch."""
        sehr = "".join(bloecke(norm(seiten_css(["monat"])), "@media(min-width:1800px)"))
        innen = "body[data-design=web][data-seite=monat].monat-prognose>details.jp-auf[open]>.prognose"   # eigene Karte seit D5
        self.assertIn("margin-top:4px", "".join(bloecke(sehr, innen)))
        self.assertIn("margin:4px04px", "".join(bloecke(sehr, innen + ".var-titel")))
        self.assertIn("margin-bottom:4px", "".join(bloecke(sehr, innen + ".varianten")))

    def test_druck_ohne_tag_spalte(self):
        """Gedruckt fehlt die Knopfzeile der Tag-Spalte, ihre Karte hat unten keinen Rand mehr (Befund „stoesst“ bei 1280 px, Druck): Die Spalte wird nicht gedruckt."""
        druck = "".join(bloecke(norm(alle_stile()), "@mediaprint"))
        self.assertIn("#tag-daneben", druck)


class MonatKlebtImFenster(unittest.TestCase):
    """monatKlebt() (grundlage.js) setzt die Klasse „klebt“ nur, wenn die Spalte samt KLEBE_LUFT ins Fenster passt."""

    def test_passt_klebt(self):
        """Oben 100 + Höhe 800 + Luft 12 <= Fenster 1000: Klasse an; genau am Rand (888) auch."""
        self.assertEqual(klebt_in_node(100, 800, 1000), [["klebt", True]])
        self.assertEqual(klebt_in_node(100, 888, 1000), [["klebt", True]])

    def test_passt_nicht_keine_klasse(self):
        """Ein Pixel zu hoch (889) oder viel zu hoch: Klasse aus."""
        self.assertEqual(klebt_in_node(100, 889, 1000), [["klebt", False]])
        self.assertEqual(klebt_in_node(100, 2000, 1000), [["klebt", False]])

    def test_eingehaengt(self):
        """anlauf.js ruft monatKlebt() beim Auf- und Zuklappen der Jahres-Prognose und bei Größenänderung des Fensters."""
        anlauf = web_datei("anlauf.js")
        self.assertRegex(anlauf, r'addEventListener\("toggle",[^\n]*jp-auf[^\n]*monatKlebt\(\)')
        self.assertIn('addEventListener("resize", monatKlebt)', anlauf)


if __name__ == "__main__":
    unittest.main()


class SichtungZehnter(unittest.TestCase):
    """Sichtung des vollen Design-Laufs 10.12.2026: Monat bei 1920 px (Verlauf unter dem Kalender), Quote-Kopf in schmalen Karten
    (Statuszeile über Ring und Text), Prognose-Karte am Handy mit Innenabstand oben, Gleitzeit-Kachel der Übersicht mit Grenzlinien."""

    def test_verlauf_unter_dem_kalender(self):
        """Ab 1512 px steht die Kennzahlen-Spalte über zwei Zeilen rechts, der Gleitzeit-Verlauf links unter dem Kalender (vorher 300 px Leerfläche)."""
        breit = "".join(bloecke(norm(seiten_css(["monat"])), BREIT))
        self.assertIn("grid-row:1/span2", "".join(bloecke(breit, "[data-seite=monat].monat-grid.links")))
        self.assertIn("grid-column:1", "".join(bloecke(breit, "[data-seite=monat].monat-grid>:not(.rechts,.links)")))

    def test_statuszeile_ueber_ring_in_schmalen_karten(self):
        """Karte höchstens 400 px breit (Handy, Monatsspalte ab 1512 px): Ampel über die ganze Breite, Ring links, Text rechts."""
        grund = norm(web_datei("grundlage.css"))
        self.assertIn(".card:not(.kachel):has(>.hero.quote-ampel){container:quote/inline-size}", grund)
        block = "".join(bloecke(grund, "@containerquote(max-width:400px)"))
        self.assertIn("grid-column:1/-1;grid-row:1", block)
        self.assertIn(".txt{display:contents}", block)

    def test_grosse_schrift_ring_ueber_dem_text(self):
        """Schrift 200 % (Lauf 10.12.2026, 397 Befunde „abgeschnitten“): neben dem gewachsenen Ring blieben 70 px für den Text. Ist die Karte
        schmaler als 15 Schriftgrade (Messung in em der Karte, wächst mit der Schrift), stehen Ring und Text untereinander in einer Spalte."""
        grund = norm(web_datei("grundlage.css"))
        block = "".join(bloecke(grund, "@containerquote(width<15em)"))
        self.assertIn(".card>.hero:has(.quote-ampel){grid-template-columns:minmax(0,1fr)}", block)
        for teil in ("b{grid-column:1;grid-row:3}", "span:not(.chip){grid-column:1;grid-row:4}", ".chip{grid-column:1;grid-row:5}"):
            self.assertIn(teil, block)
        self.assertLess(grund.index("@containerquote(max-width:400px)"), grund.index("@containerquote(width<15em)"))   # später: gewinnt bei gleicher Stärke

    def test_prognose_karte_am_handy_mit_innenabstand(self):
        css = norm(seiten_css(["monat"]))
        self.assertIn(".links>.card.monat-prognose>.prognose{margin-top:var(--card-prognose-oben,0)}", css)   # stärker als body[data-design=handy] .card>.prognose
        self.assertIn("body[data-design=handy].card{--card-prognose-oben:var(--a-4);", css)

    def test_gleitzeit_kachel_mit_grenzlinien(self):
        """Achsentexte bleiben weg (Sparkline, D4/D16), die Grenzlinien ±Grenze sind wieder zu sehen (Skizze R3)."""
        start = norm(web_datei("seiten/start.css"))
        versteckt = re.search(r"\.dash\.kachel>\.mv:is\(([^)]*)\)\{display:none\}", start)
        self.assertTrue(versteckt)
        self.assertNotIn(".grenze", versteckt.group(1))


class GleitzeitKachelFlach(unittest.TestCase):
    """Sichtung 10.12.2026: In der Gleitzeit-Kachel stand die Linie klein neben dem Konto, „Stand heute“ ganz unten, dazwischen 100 bis 150 px leer."""

    def setUp(self):
        """Liest die Stile der Übersicht ohne Leerraum."""
        self.start = norm(web_datei("seiten/start.css"))

    def test_linie_ueber_die_volle_breite(self):
        self.assertNotIn(".dash.k-gleitzeit>.mv{grid-column:2", self.start)

    def test_ohne_leere_raender_des_bilds(self):
        """Die Ränder der Zeichnung für die ausgeblendeten Achsentexte fallen weg: die Kachel schneidet die viewBox zu (beim ersten Zeichnen und beim
        Einpassen), nicht per CSS (ein beschnittenes Bild ragte für die Messung aus der Kachel)."""
        js = web_datei("bausteine/gleitzeit_verlauf.js")
        self.assertIn("gzKachelSvg(v, GZ_BREITE)", js)
        self.assertIn("kachel ? gzKachelSvg(v, breite, schrift, pfeilSchrift)", js)
        self.assertNotIn("overflow:hidden", "".join(re.findall(r"\.k-gleitzeit[^{]*\{[^}]*\}", self.start)))


class SichtungElfter(unittest.TestCase):
    """Zweite Sichtung 11.12.2026."""

    def test_entfernen_mit_innenabstand(self):
        """„Entfernen“ unter „Meine Geräte“ ist ein Textknopf: Innenabstand wie die anderen Knöpfe der Zeile (.zeile>button.gef hat 0 für die ✕-Knöpfe)."""
        css = norm(web_datei("seiten/einstellungen.css"))
        self.assertIn(".zeile.geraet>button.gef{padding:var(--behaelter-pad,016px)}", css)

    def test_quote_kopf_am_handy_bei_jeder_breite(self):
        """Handy 768 px (Karte etwa 690 px): Der Kopf stand mit zentriertem Ring und 130-px-Textspalte da, weil seit dem Container der Karte die
        Regeln ab 400 und 560 px Container (Web-Kopf) griffen. Am Handy gilt der schmale Kopf bei jeder Breite, schwächer als die große Schrift,
        und die Web-Regeln lassen ihn aus."""
        grund = norm(web_datei("grundlage.css"))
        handy = ":where(body[data-design=handy].card:not(.kachel))>.hero:has(.quote-ampel)"
        self.assertIn(handy + "{display:grid;grid-template-columns:autominmax(0,1fr)", grund)
        self.assertIn(handy + ".quote-ampel{grid-column:1/-1;grid-row:1", grund)
        self.assertIn(handy + ">.txt{display:contents}", grund)
        self.assertLess(grund.index(handy), grund.index("@containerquote(width<15em)"))
        ohne = ".hero:not(:where(body[data-design=handy].card:not(.kachel)>.hero:has(.quote-ampel)))"
        for breite in ("400", "560"):
            block = "".join(bloecke(grund, f"@container(min-width:{breite}px)"))
            self.assertNotRegex(block, r"(^|\})\.hero[{ .]")
            self.assertIn(ohne + "{", block)
