# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Funde aus dem Bilder-Ansehen der Runde 2.8 D4 (Seiten Übersicht, Jahr, Steuer, Sync, Anmeldedienst): Umbrüche zwischen Zahl und Einheit, enge Spalten, fehlende Luft.

Eigene Datei, weil die Teams d4ui-a und d4ui-b parallel an test_design.py anfügen würden."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "anmeldedienst"))
from webtext import block, lesen  # noqa: E402
from test_design import alle_stile, bloecke, norm, seiten_css  # noqa: E402
import anmeldedienst  # noqa: E402


class StartZahlUndEinheit(unittest.TestCase):
    """Übersicht: „50,07 %“ und „9 Tage“ brechen nicht zwischen Zahl und Einheit um."""

    def setUp(self):
        """Liest seiten/start.js und daraus den Rumpf von seiteStart."""
        self.js = lesen("seiten/start.js")
        self.rumpf = "".join(block(self.js, k) for k in ("async function seiteStart(", "function quoteZahlenMonat(", "function quoteZahlenJahr("))   # Zahlen der Quote-Karten seit Plan 09.12.2026 in eigenen Funktionen

    def test_hilfe_ersetzt_leerzeichen(self):
        self.assertIn('const einheitFest = s => String(s).replace(/ /g, "\\u00a0");', self.js)

    def test_prognose_und_resttage_fest(self):
        for stelle in ("einheitFest(jp.quote_ende)", "einheitFest(tage(ho.monat_block.rest_tage))", "einheitFest(tage(jp.reserve_tage))"):
            with self.subTest(stelle=stelle):
                self.assertIn(stelle, self.rumpf)


class JahrKoepfe(unittest.TestCase):
    """Jahr am Handy: „T HO“ und „T Büro“ laufen nicht zusammen. Zweizeilig (T über HO bzw. Büro): Ein Abstand zwischen den Köpfen schnitt „T Büro“ und „Soll“ ab."""

    def test_kopf_zweizeilig(self):
        self.assertIn("""["T <br>HO", ' class="t"'], ["T <br>Büro", ' class="t"']""", lesen("seiten/jahr.js"))   # Kopf über tabelleHtml (Einheitlichkeit P3)


class SteuerZeitraum(unittest.TestCase):
    """Steuer am Handy: Das Attest-Feld rutscht unter das Datum, statt Datum und Text in zwei bis drei Zeilen zu zerbrechen."""

    def setUp(self):
        """Holt die Funktion steuerZeitraum aus seiten/steuer.js."""
        self.js = block(lesen("seiten/steuer.js"), "function steuerZeitraum(")

    def test_eigene_klasse(self):
        self.assertIn('<div class="zeile zeitraum">', self.js)

    def test_leeres_feld_entfaellt(self):
        """Elternzeit hat keinen Attest-Text: kein leeres <b>, sonst bräche es als leere Zeile um."""
        self.assertNotIn('${esc(z.attest_text || "")}', self.js)

    def test_zeile_bricht_um(self):
        css = norm(seiten_css(["steuer"]))
        self.assertIn("flex-wrap:wrap", "".join(bloecke(css, "body[data-seite=steuer].zeile.zeitraum")))


class SyncLuft(unittest.TestCase):
    """Sync: Luft nach der Liste der Wege, vor der Zeile „Web-App fürs Handy“ und nach dem Aufklapper „Passwort neu festlegen“."""

    def setUp(self):
        """Liest die Stile der Seite Sync."""
        self.css = norm(seiten_css(["sync"]))

    def test_abstaende(self):
        for kopf, wert in (("#sync-karteul.hinweis", "margin-bottom:12px"), ("#sync-kartep.hinweis+.zeile", "margin-top:8px"), ("#sync-kartedetails.auf", "margin-bottom:12px")):
            with self.subTest(kopf=kopf):
                self.assertIn(wert, "".join(bloecke(self.css, kopf)))


class TableisteMitte(unittest.TestCase):
    """Handy: Mit min-width:max-content wurden die Einträge ungleich breit, der Mittelknopf saß bis 8 px (130 % Schrift bis 28 px) neben der Mitte.
    Zwei gleich breite Hälften um den Knopf (1fr auto 1fr), in jeder Hälfte teilen sich die Einträge den Platz; DOM- und Tab-Reihenfolge bleiben."""

    def test_haelften_im_markup(self):
        anlauf = lesen("anlauf.js")
        self.assertIn('const navHaelfte = bs => `<div class="nav-haelfte">${bs.map(navLink).join("")}</div>`;', anlauf)
        self.assertIn("navHaelfte(HANDY_NAV.slice(0, NAV_MITTE)) + FAB + navHaelfte(HANDY_NAV.slice(NAV_MITTE + 1))", anlauf)

    def test_raster_um_den_knopf(self):
        css = alle_stile()
        self.assertIn("grid-template-columns:1frauto1fr", "".join(bloecke(css, "#nav")))
        self.assertIn("display:flex", "".join(bloecke(css, ".nav-haelfte")))

    def test_platz_fuer_die_langen_namen(self):
        """360 px: „Homeoffice“ und „Abwesenheit“ brauchen 140 px, ihre Hälfte hatte 132 px; schmaler Rahmen bis 374 px, Kurznamen bis 375 px (F-NV1). 130 % bei 430 px: Kurznamen ab 20 em."""
        css = alle_stile()
        self.assertIn("@media(max-width:374px){body[data-design]#nav{left:6px;right:calc(6px+mod(100%,2px));padding:4px}body[data-design]#nav.fab{margin-left:0;margin-right:0}}", css)
        self.assertIn("@container(max-width:20em)", css)


class AnmeldedienstHinweis(unittest.TestCase):
    """Anmeldedienst „Neu“: „a–z“ und „0–9“ brechen nicht am Strich um (Wortverbinder U+2060)."""

    def test_bereiche_fest(self):
        for bereich in ("a\u2060–\u2060z", "0\u2060–\u20609"):
            with self.subTest(bereich=bereich):
                self.assertIn(bereich, anmeldedienst.TEXT_BENUTZER)


if __name__ == "__main__":
    unittest.main()
