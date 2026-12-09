# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Bildfunde der Runde 2.9-d4d (Team bfb): Homeoffice, Sync, Krank, Übersicht und Seitenleiste.

Eigene Datei, weil andere Teams parallel an test_design.py und test_design_d4*.py anfügen."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import alle_stile, bloecke, norm, seiten_css  # noqa: E402

WEB = "body[data-design=web]"


def regel(css: str, kopf: str) -> str:
    """Alle Inhalte der Regeln mit genau diesem Kopf, zusammengefügt."""
    return "".join(bloecke(css, kopf))


class HilfeKnopfAmHandy(unittest.TestCase):
    """Funde 3/4: Am Handy stand das „?“ ohne runden Chip 20 bis 60 px hinter dem Label, bei umbrochenem Label fast am Wert."""

    def test_chip_sichtbar_tippflaeche_44(self):
        """Die Tippfläche bleibt 44 px; sichtbar ist nur der innere runde Chip (28 px), die negativen Ränder halten die Zeile so hoch wie am Web.
        Seit Sichtung 08.12.2026 gilt die Regel in beiden Designs (body[data-design]), also auch am Handy."""
        knopf = regel(alle_stile(), "body[data-design].hilfe-knopf")
        for teil in ("width:44px", "height:44px", "padding:8px", "background-clip:content-box", "margin:-8px-8px-8px-2px"):
            with self.subTest(teil=teil):
                self.assertIn(teil, knopf)
        self.assertNotIn("background:transparent", knopf)

    def test_fragezeichen_folgt_dem_letzten_wort(self):
        """Das Label fließt als Text, das „?“ steht direkt hinter dem letzten Wort, auch wenn das Label umbricht."""
        css = norm(seiten_css(["horest"]))
        self.assertIn("display:block", regel(css, ".zeile>.mit-hilfe"))
        self.assertIn("vertical-align:middle", regel(css, ".mit-hilfe.hilfe-knopf"))


class SyncAbstaende(unittest.TestCase):
    """Funde 5 und 7: Am Web klebten Schrittzeile und Fehlerkasten an Überschrift und Knopf, am Handy nicht."""

    def setUp(self):
        """Liest die Stile der Seite Sync."""
        self.css = norm(seiten_css(["sync"]))

    def test_schrittzeile_mit_luft_ueber_der_ueberschrift(self):
        self.assertIn("margin-bottom:14px", regel(self.css, WEB + ".sync-schritt>.hinweis:first-child"))

    def test_fehler_mit_luft_unter_dem_knopf(self):
        self.assertIn("margin-top:16px", regel(self.css, WEB + ".knoepfe+#sync-meldung>.fehler"))


class KrankLeertext(unittest.TestCase):
    """Fund 6: Der Leertext im Raster .phasen belegte am Web nur die erste Spalte."""

    def test_leertext_ueber_alle_spalten(self):
        self.assertIn("grid-column:1/-1", regel(norm(seiten_css(["krank"])), ".phasen>.leer"))


class ZutunKnoepfeEinheitlich(unittest.TestCase):
    """Fund 14: Der Hauptknopf war je nach Textlänge mal zeilenbreit, mal nur so breit wie sein Text."""

    def test_hauptknopf_mindestens_drei_fuenftel(self):
        self.assertIn("flex:1060%", regel(norm(seiten_css(["start"])), ".dash.zutun.knoepfe>.prim"))


class ZahlAnDerSymbolecke(unittest.TestCase):
    """Fund 15: Die Zahl am Symbol der Seitenleiste deckte das Dach des Hauses ab; sie sitzt jetzt über der rechten oberen Ecke."""

    def test_zahl_ueber_der_ecke(self):
        zahl = regel(alle_stile(), "#seitennav.zahl")
        self.assertIn("top:calc(50%-var(--symbol)/2-14px)", zahl)
        self.assertIn("left:calc(var(--nav-polster)+var(--symbol)+8px)", zahl)


if __name__ == "__main__":
    unittest.main()
