# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abnahme 30.11.2026, Thema Exporte und Druck: Ausrichtung im Jahres-PDF, Druckbild der Seiten (Monat, Jahr, Woche, Urlaub)
und die Namen der Urlaubskonten im Monatsnachweis."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(__file__))

from ausgabe import dokument  # noqa: E402
from test_design import alle_stile, bloecke  # noqa: E402
from webtext import lesen  # noqa: E402


def druck_css() -> str:
    """Der eine @media-print-Block aller Stile, ohne Leerzeichen (bloecke)."""
    return bloecke(alle_stile(), "@mediaprint")[0]


class JahrPdfAusrichtung(unittest.TestCase):
    """Befund 1: Monate ohne Tage tragen „–“ (dokument.OHNE_WERT) in der Quote; die Spalte blieb dann linksbündig."""

    def test_ersatzzeichen_bleibt_zahlspalte(self):
        kopf = ["Monat", "Ist", "Quote", "Urlaub"]
        zeilen = [["Januar", "00:00", dokument.OHNE_WERT, "0"], ["Februar", "38:00", "50,00 %", "1"]]
        self.assertEqual(dokument._zahlspalten(kopf, zeilen), {1, 2, 3})

    def test_nur_ersatzzeichen_ist_keine_zahlspalte(self):
        """Ohne eine einzige Zahl bleibt die Spalte, wie sie ist (linksbündig): „–“ allein sagt nichts über die Art der Spalte."""
        self.assertEqual(dokument._zahlspalten(["A", "B"], [["x", dokument.OHNE_WERT]]), set())


class Druckbild(unittest.TestCase):
    """Befunde 2 bis 6: Druck aus Chrome und Firefox (A4, ohne Hintergrundgrafik)."""

    def test_kachelleiste_im_druck_als_rand(self):
        """Befund 2: Firefox zeichnete die innere Schattenleiste der Monatskacheln im Druck als Linienstücke an fremden Kacheln."""
        druck = druck_css()
        self.assertIn('.kz[class*="t-"]{box-shadow:none!important;border-bottom:3pxsolidvar(--t)}', druck)

    def test_aufklapper_ohne_pfeil(self):
        """Befund 3: Aufklapper druckten ihren Pfeil; die Werte-Tabelle des Gleitzeit-Verlaufs gehört nicht aufs Papier (das Bild zeigt sie)."""
        druck = druck_css()
        self.assertRegex(druck, r"summary::after[^{]*\{display:none")
        self.assertIn('<details class="auf keindruck"><summary>Werte als Tabelle</summary>', lesen("bausteine/gleitzeit_verlauf.js"))

    def test_brueckentage_nicht_im_druck(self):
        """Befund 4: Die Vorschläge (Knöpfe mit „Tippe auf einen Vorschlag …“) füllten im Druck mehrere Seiten."""
        self.assertIn('{klasse: "keindruck"}', re.search(r"function brueckenKarte\(j, liste\)[\s\S]*?\n}", lesen("seiten/urlaub.js")).group(0))

    def test_gleitzeit_karte_bricht_nicht(self):
        """Befund 5: Die Überschrift der Karte stand allein auf Seite 1, das Bild auf Seite 2."""
        self.assertIn(".card:has(>.gz-verlauf){break-inside:avoid}", druck_css())

    def test_gleitzeit_bild_im_druck_in_eigener_groesse(self):
        """Befund 6: Aus 390 px gedruckt wurde das Bild auf die Seitenbreite gestreckt, die Achsentexte doppelt so groß.
        Im Druck gilt die Breite der viewBox (Attribut width), höchstens die Seitenbreite."""
        self.assertIn(".gz-verlauf{width:auto!important;max-width:100%!important}", druck_css())
        self.assertRegex(lesen("bausteine/gleitzeit_verlauf.js"), r'<svg class="gz-verlauf[^`]*width="\$\{breite\}" height="\$\{GZ_HOEHE\}"')


class NachweisNamen(unittest.TestCase):
    """Befund 7: Der Monatsnachweis nennt die Konten wie die App: „Erholungsurlaub“ und „Angesparter Urlaub“, nie zusammengezählt."""

    def test_anmerkung_und_summe(self):
        self.assertEqual(dokument.NACHWEIS_ARTEN["urlaub"], "Erholungsurlaub")
        self.assertEqual(dokument.NACHWEIS_ARTEN["angespart"], "Angesparter Urlaub")
        self.assertIn(("Erholungsurlaub (Tage)", "urlaub"), dokument.NACHWEIS_SUMMEN)

    def test_vorschau_wie_datei(self):
        self.assertIn('["Erholungsurlaub (Tage)", "urlaub"]', lesen("seiten/monatsnachweis.js"))


if __name__ == "__main__":
    unittest.main()
