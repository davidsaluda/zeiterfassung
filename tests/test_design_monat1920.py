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
        prognose = "".join(bloecke(sehr, "body[data-design=web][data-seite=monat].links>.card>details.jp-auf[open]"))
        for teil in ("grid-column:2", "grid-row:3/-1"):   # Zeile 1 gehört dem Titel „Monatsübersicht“ (Einheitlichkeit 26.11.2026)
            with self.subTest(teil=teil):
                self.assertIn(teil, prognose)
        # Monats-Prognose darüber in der rechten Spalte: links war die Karte sonst 670 px hoch und passte nicht mehr in 1920 × 900 (Befund 24.11.2026)
        monat = "".join(bloecke(sehr, "body[data-design=web][data-seite=monat].links>.card:has(>details.jp-auf[open])>.prognose"))
        self.assertIn("grid-column:2", monat)
        self.assertIn("grid-row:2", monat)
        titel = "".join(bloecke(sehr, "body[data-design=web][data-seite=monat].links>.card:has(>details.jp-auf[open])>h2"))
        self.assertIn("grid-column:1/-1;grid-row:1", titel)                     # Titel über beiden Spalten
        ring = "".join(bloecke(sehr, "body[data-design=web][data-seite=monat].links>.card:has(>details.jp-auf[open])>.hero"))
        self.assertIn("grid-row:2/span2", ring)   # sonst hätte die erste Zeile die Höhe des Rings und die rechte Spalte begänne erst darunter

    def test_jahres_prognose_ab_1800_dicht(self):
        """Mit der Demo-Leiste (80 px) und 44-px-Knöpfen war die Karte bei 1920 × 900 626 px hoch und klebte nicht (248 + 646 + 12 > 900, Rückkehr der
        Rückmeldung 1900 × 906): In der offenen Jahres-Prognose neben den Kennzahlen sind Abstand oben, Überschrift der Varianten und Abstand unter
        den Varianten je 4 px knapper; die Knöpfe selbst bleiben mindestens 44 px hoch."""
        sehr = "".join(bloecke(norm(seiten_css(["monat"])), "@media(min-width:1800px)"))
        innen = "body[data-design=web][data-seite=monat].links>.card>details.jp-auf[open]>.prognose"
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
