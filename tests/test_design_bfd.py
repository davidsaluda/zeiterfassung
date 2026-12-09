# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Funde aus dem Bilder-Ansehen der Runde 2.9 D4e, Team bfd (Monatsnachweis, HO-Spielraum, Woche).

Eigene Datei, weil andere Teams parallel an den übrigen test_design*.py anfügen."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import bloecke, norm, seiten_css  # noqa: E402
from webtext import lesen  # noqa: E402

TABELLE_MIT_ZEITEN = ".tbl:has(>.nachweis.mit-zeiten)"


class NachweisAnmerkung(unittest.TestCase):
    """Fund 1: Bei 768 px (Web mit Seitenleiste) lief „(Überstundenabbau)“ über den Kartenrand. Die enge Darstellung richtet sich nach
    der Breite der Tabelle statt des Fensters; ein Wort, das trotzdem nicht passt, bricht als Rückfall um.
    Ohne hyphens:auto: Chrome lädt das Trenn-Wörterbuch je frischem Profil nach, die Design-Prüfung trennte darum mal so, mal so."""

    def setUp(self):
        """Liest die Stile der Seite Monatsnachweis."""
        self.css = norm(seiten_css(["monatsnachweis"]))

    def test_zu_langes_wort_bricht_um(self):
        regel = "".join(bloecke(self.css, ".nachweis:is(td,th).anm"))
        self.assertIn("overflow-wrap:anywhere", regel)
        self.assertIn("hyphens:manual", regel)
        self.assertNotIn("hyphens:auto", regel)

    def test_enge_darstellung_nach_tabellenbreite(self):
        self.assertIn("container-type:inline-size", "".join(bloecke(self.css, TABELLE_MIT_ZEITEN)))
        eng = "".join(bloecke(self.css, "@container(max-width:479px)"))
        self.assertIn(".nachweis.mit-zeiten{font-size:var(--schrift-3)}", eng)
        self.assertNotIn("@media(max-width:479px)", self.css)


class HilfeChipAmWort(unittest.TestCase):
    """Fund 2: Bei 375 px stand das „?“ hinter „Wenn alles Restliche HO wäre“ allein in der nächsten Zeile (Chrome bricht vor dem Knopf um,
    auch mit Wort-Verbinder). Der Knopf steht darum mit Wort-Verbinder in einer nicht umbrechenden Klammer, für alle Labels mit Hilfe."""

    def test_letztes_wort_und_knopf_zusammen(self):
        self.assertIn('return `<span class="am-wort">&#8288;<button type="button" class="hilfe-knopf"', lesen("seiten/horest.js"))
        css = norm(seiten_css(["horest"]))
        self.assertIn("white-space:nowrap", "".join(bloecke(css, ".am-wort")))
        self.assertIn("white-space:normal", "".join(bloecke(css, ".am-wort>.hilfe-pop")))
        self.assertIn("vertical-align:middle", "".join(bloecke(css, ".mit-hilfe.hilfe-knopf")))


class WochenkopfZeitraum(unittest.TestCase):
    """Fund 3: Bei 768 px brach „16.11. – 22.11.2026“ nach dem Strich um; der Zeitraum bleibt zusammen."""

    def test_zeitraum_bricht_nicht(self):
        self.assertIn("white-space:nowrap", "".join(bloecke(norm(seiten_css(["woche"])), ".kw-kopf.kw-zeit")))


if __name__ == "__main__":
    unittest.main()
