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

    def test_kennzahlen_als_wertzeilen(self):
        """N11 (Auftrag 12.12.2026): Die Kennzahlen stehen als Name/Wert-Zeilen wie in der Karte Erholungsurlaub; krank.css hat keine Raster-Regeln mehr
        (die durchscheinenden Kästen waren ungleich hoch und nahmen den Verlauf der Karte an)."""
        css = seite("krank")
        self.assertNotIn(".krank-kacheln", css)
        self.assertNotIn(".raster", css)

    def test_attest_knopf_in_der_kachel(self):
        """N11: Phase mit Knopf „Attest-Datum eintragen“: die Hülle ist die Kachel (Rand, Fläche, Radius, Schatten in einer gemeinsamen Regel mit .phase,
        nicht doppelt), Link und Knopf liegen darin."""
        css = seite("krank")
        gemeinsam = regel(css, ".phase,.phase-mit-attest")
        for teil in ("border-radius:var(--r-mittel)", "border:1pxsolidvar(--rand)", "background:var(--card)", "box-shadow:var(--glanz),var(--sh)"):
            self.assertIn(teil, gemeinsam)
            for eigene in bloecke(css, ".phase-mit-attest"):    # bloecke trifft auch die gemeinsame Regel; die eigene trägt die Anordnung
                if "flex-direction:column" in eigene:
                    self.assertNotIn(teil, eigene)

    def test_huelle_hebt_sich_wie_jede_phase(self):
        """N11 Nacharbeit: Phase mit Attest-Knopf hebt sich beim Zeigen, Fokus und Antippen wie jede Phase (grundlage.css 3.14), nur über die Hülle;
        bei reduzierter Bewegung bleibt sie stehen."""
        css = seite("krank")
        heben = "{transform:translateY(-2px)scale(1.015);box-shadow:var(--glanz),var(--sh-hoch)"
        self.assertIn(".phase-mit-attest:has(>.phase:hover)" + heben, regel(css, "@media(hover:hover)"))
        self.assertIn(".phase-mit-attest:has(>.phase:is(:focus-visible,:active))" + heben, css)
        self.assertIn(".phase-mit-attest:has(>.phase:is(:hover,:focus-visible,:active)){transform:none", regel(css, "@media(prefers-reduced-motion:reduce)"))

    def test_tage_ohne_durchstreichen(self):
        """N11: Ein Tag, der nicht zählt, ist grau und sagt es im Text; keine unerklärte Durchstreichung."""
        self.assertNotIn("line-through", seite("krank"))

    def test_phasen_kopf_untereinander(self):
        """N11: Zeitraum und Status-Chip stehen in jeder Ansicht untereinander (am Handy drängte der lange Chip neben dem Datum)."""
        self.assertIn("flex-direction:column", regel(seite("krank"), ".phase-kopf"))

    def test_phase_als_kachel(self):
        """3.1: Phase mit Radius --r-mittel, Glasrand --rand und Fläche --card; das Heben steht in der Grundlage, kein eigenes :hover
        (nur die Hülle einer Phase mit Attest-Knopf hebt sich über :has(>.phase:hover), siehe test_huelle_hebt_sich_wie_jede_phase)."""
        css = seite("krank")
        phase = regel(css, ".phase,.phase-mit-attest")
        for teil in ("border-radius:var(--r-mittel)", "border:1pxsolidvar(--rand)", "background:var(--card)"):
            self.assertIn(teil, phase)
        self.assertNotIn(".phase:hover", css.replace(":has(>.phase:hover)", ""))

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
