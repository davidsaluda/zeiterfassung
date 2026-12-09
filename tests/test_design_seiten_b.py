# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design „Glas“ (Runde 2.8, Team D2b) für Spielraum, Jahr, Urlaub, Krank und Sondertage: Texttests über die Seiten-Stile.

Geprüft wird nur, was diese Seiten selbst festlegen (design.md 3.2, 3.10, 3.13, 3.14, F-FO1); die Bausteine stehen in test_design.py."""
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import bloecke, norm  # noqa: E402
from webtext import lesen  # noqa: E402

LUECKE_MIN = 4                       # px; darunter meldet die Design-Prüfung „stoesst“ (doku/design_pruefung.js)


def seite(name: str) -> str:
    """Normalisierter Stil einer Seite aus seiten/<name>.css."""
    return norm(lesen(f"seiten/{name}.css"))


def planblatt_stil() -> str:
    """Normalisierter Stil des Planen-Blatts (Baustein, Urlaub planen und Krank eintragen)."""
    return norm(lesen("bausteine/planblatt.css"))


def regel(css: str, kopf: str) -> str:
    """Alle Inhalte der Regeln mit genau diesem Kopf (Schreibweise mit Leerzeichen erlaubt), aneinandergehängt; leer, wenn es keine gibt."""
    return ";".join(bloecke(css, norm(kopf)))


class DesignKrank(unittest.TestCase):
    """Krank: Kennzahlen im gemeinsamen Raster, Phasen als klickbare Kachel nach 3.1/3.14, Chip-Schrift in --tx."""

    def test_kennzahl_etikett_und_zahl(self):
        """Einheitlichkeit P3 (26.11.2026): Die Kennzahlen stehen im gemeinsamen Raster (grundlage.css), krank.css hat keine eigenen Kacheln mehr."""
        css = seite("krank")
        self.assertNotIn(".krank-kacheln", css)
        self.assertIn("font-size:var(--schrift-2)", regel(css, "body[data-seite=krank] .raster small"))   # nicht unter der Raster-Schrift (grundlage.css)

    def test_kennzahlen_ohne_verwaiste_reihe(self):
        """Nachbessern P3 (26.11.2026): vier oder fünf Kennzahlen im 3er-Raster ließen eine halbe zweite Reihe. Zwei Spalten, ein letztes
        Feld allein in seiner Reihe nimmt die ganze Breite."""
        css = seite("krank")
        self.assertIn("grid-template-columns:repeat(2,1fr)", regel(css, "body[data-seite=krank] .raster"))
        self.assertIn("grid-column:1/-1", regel(css, "body[data-seite=krank] .raster>:last-child:nth-child(odd)"))

    def test_phase_als_kachel(self):
        """3.1: Phase mit Radius --r-mittel, Glasrand --rand und Fläche --card; das Heben steht in der Grundlage, kein eigenes :hover."""
        css = seite("krank")
        phase = regel(css, ".phase")
        for teil in ("border-radius:var(--r-mittel)", "border:1pxsolidvar(--rand)", "background:var(--card)"):
            self.assertIn(teil, phase)
        self.assertNotIn(".phase:hover", css)

    def test_chip_schrift(self):
        """Grauer Status-Chip: Schrift --tx auf der Tönung (F-T2), der Status steht als Wort im Chip."""
        self.assertIn("color:var(--tx)", regel(seite("krank"), ".chip-s"))


class DesignUrlaub(unittest.TestCase):
    """Urlaub: Auswahl in --acc-ui, gewählter Tag als Fläche mit Schrift (--acc-k), Raster mit Luft zwischen den Tagen."""

    def test_auswahl_acc_ui(self):
        """F-FO1: Kästchen der Planung nehmen --acc-ui (rohes --acc hat hell oft unter 3:1)."""
        self.assertIn("accent-color:var(--acc-ui)", regel(seite("urlaub"), ".plan-wahl input"))

    def test_gewaehlter_tag_flaeche_mit_schrift(self):
        """Gewählter Tag: Fläche --acc-k mit Schrift --acc-t (vorher rohes --acc, Kontrast 4,02 im Planen-Blatt)."""
        gewaehlt = regel(planblatt_stil(), ".plan-raster button.gewaehlt")
        self.assertIn("background:var(--acc-k)", gewaehlt)
        self.assertIn("color:var(--acc-t)", gewaehlt)

    def test_raster_luecke(self):
        """Zwischen den Tagen des Planen-Rasters mindestens 4 px (vorher 2 px: Befund „stoesst“)."""
        css = planblatt_stil()
        for kopf in (".plan-raster", ".plan-raster [role=row]"):
            with self.subTest(regel=kopf):
                luecke = re.search(r"gap:(\d+)px|gap:var\(--a-(\d+)\)", regel(css, kopf))
                self.assertIsNotNone(luecke, f"{kopf} ohne gap")
                px = int(luecke.group(1)) if luecke.group(1) else 4 * int(luecke.group(2))
                self.assertGreaterEqual(px, LUECKE_MIN)


    def test_art_schalter_bricht_um(self):
        """Art-Schalter im Planen-Blatt: bei 130 % Schrift war „Sonderurlaub“ abgeschnitten; die Knöpfe nehmen ihre Breite und brechen in eine zweite Reihe um."""
        css = planblatt_stil()
        self.assertIn("flex-wrap:wrap", regel(css, "#pl-art"))
        self.assertIn(norm("flex:1 1 auto"), regel(css, "#pl-art button"))


class DesignJahr(unittest.TestCase):
    """Jahr: Maus-Zustand der Zeilen kommt aus der Grundlage (3.10), keine doppelten Regeln."""

    def test_keine_eigene_zeilen_flaeche(self):
        """3.10: tr.klick:hover setzt die Grundlage (--tx 8 %); die alte Regel mit --bg war überdeckt und tot."""
        self.assertNotIn("tr.klick:hover", seite("jahr"))

    def test_tabelle_handy_einmal(self):
        """Der Rand der Tabelle am Handy steht genau einmal (vorher dreimal, zwei davon überschrieben)."""
        self.assertEqual(seite("jahr").count("body[data-design=handy].tbl{"), 1)


class DesignSeitenB(unittest.TestCase):
    """Alle Seiten von D2b: nur Variablen der Grundlage, keine festen Farben."""

    def test_keine_festen_farben(self):
        """Seiten-Stile nehmen nur Variablen (variablen.md); feste Farben gehören in die Grundlage."""
        for name in ("horest", "jahr", "urlaub", "krank"):
            with self.subTest(seite=name):
                self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", seite(name)), [])


if __name__ == "__main__":
    unittest.main()
