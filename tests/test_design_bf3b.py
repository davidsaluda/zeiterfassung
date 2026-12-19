# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Bildfunde der Runde 3.0-b: Sync-Einrichtung, Umbrüche zwischen Zahl und Einheit, Knopfleiste im Tag-Blatt,
Abstände unter Daten → Sicherung, Trenner in der Fußzeile (die Funde zu den Stilen außer Glas entfielen mit ihnen am 25.11.2026).

Eigene Datei, weil andere Teams parallel an test_design.py und test_design_*.py anfügen."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_design import alle_stile, bloecke, norm, seiten_css  # noqa: E402

HANDY = "body[data-design=handy]"
WEB = "body[data-design=web]"


def regel(css: str, kopf: str) -> str:
    """Alle Inhalte der Regeln mit genau diesem Kopf, zusammengefügt."""
    return "".join(bloecke(css, kopf))


class SyncSchrittKopf(unittest.TestCase):
    """Fund 2: Am Handy klebte die Schrittzeile am oberen Kartenrand, die Überschrift zeigte einen eckigen Fokusrahmen über die volle Breite."""

    def setUp(self):
        """Liest die Stile der Seite Sync."""
        self.css = norm(seiten_css(["sync"]))

    def test_fokusrahmen_nur_mit_tastatur_und_eng_am_text(self):
        """Wie #ei-titel: ohne Tastatur kein Rahmen; mit Tastatur ein runder Rahmen eng um den Text, am Handy nicht vom Kartenrand abgeschnitten."""
        self.assertIn("outline:none", regel(self.css, "#sync-schritt-titel:focus"))
        sichtbar = regel(self.css, "#sync-schritt-titel:focus-visible")
        for teil in ("outline:var(--fokus-ring)", "border-radius:var(--r-klein)"):
            with self.subTest(teil=teil):
                self.assertIn(teil, sichtbar)
        self.assertIn("width:fit-content", regel(self.css, "#sync-schritt-titel"))
        self.assertIn("margin:14px16px4px", regel(self.css, HANDY + "#sync-schritt-titel"))

    def test_schrittzeile_mit_luft_nach_oben(self):
        """D36: Die Schrittzeile steht unter dem Kartentitel (Muster wie „Erster Start“), die Luft nach oben gibt der Kartentitel."""
        self.assertNotIn('data-stil="margin-top:0">Synchronisierung einrichten', lesen("seiten/sync.js"))
        self.assertNotIn(".sync-schritt>.hinweis:first-child", self.css)


class ZahlUndEinheitZusammen(unittest.TestCase):
    """Fund 3: Im Stil Terminal brachen „76,20“ und „%“, „36:15“ und „Büro“, „Prognose“ und „2026“ und die Plakette am Bindestrich um."""

    def setUp(self):
        """Liest app.js für die Prüfungen am Quelltext."""
        self.js = lesen("app.js")

    def test_prozent_zentral_geschuetzt(self):
        """Jeder gezeichnete Text (Seite, Blatt, Tag) läuft durch beschriften: dort bekommt jede Zahl vor % ein geschütztes Leerzeichen."""
        self.assertIn("zahlVorProzentFest(wurzel);", block(self.js, "function beschriften(wurzel)"))
        self.assertIn("ZAHL_VOR_PROZENT = /(\\d) %/g;", self.js)
        self.assertIn('String(t).replace(ZAHL_VOR_PROZENT, "$1\\u00a0%")', self.js)   # in festText, das zahlVorProzentFest je Textknoten anwendet

    def test_pruefergebnis_laeuft_durch_beschriften(self):
        """„erwartet 54,86 %“ im Ergebnis von „App prüfen“ brach am Handy vor dem %."""
        self.assertIn("if (box) { box.innerHTML = html; beschriften(box); }", lesen("seiten/sicherung.js"))

    def test_monat_zahl_und_wort(self):
        monat = lesen("seiten/monat.js")
        for teil in ("${esc(t.ho)}\\u00a0HO · ${esc(t.dst)}\\u00a0Büro", '<span class="am-stueck">Jahres-Prognose ${p.jahr}</span>', '<span class="am-stueck">'):
            with self.subTest(teil=teil):
                self.assertIn(teil, monat)
        self.assertIn("white-space:nowrap", regel(alle_stile(), ".am-stueck"))


class TagBlattKnopfleiste(unittest.TestCase):
    """Fund 4: Bei 1280 px brach „Abbrechen“ in Klar, Kräftig und Terminal in eine zweite Zeile, die höhere Leiste verdeckte die Fehlermeldung."""

    def test_knoepfe_schmaler(self):
        self.assertIn("padding:010px", regel(alle_stile(), WEB + "#tag-daneben>.card>.knoepfe>button"))

    def test_meldung_frei_auch_ueber_zweizeiliger_leiste(self):
        """Platz für zwei Knopfzeilen samt Leiste; seit 17.12.2026 mit 12 px Abstand über der Leiste (test_design_bfb.FehlerkastenAbstand)."""
        self.assertIn("scroll-padding-bottom:calc(var(--leiste-hoehe,calc(2*var(--h)+39px))+var(--a-3))", regel(alle_stile(), WEB + "#tag-daneben:not([hidden])>.card"))


class SicherungAbstaende(unittest.TestCase):
    """Fund 6: Über „App prüfen“ doppelter Kartenabstand, die Ergebnisbox klebte am Knopf."""

    def setUp(self):
        """Liest die Stile der Seite Sicherung."""
        self.css = norm(seiten_css(["sicherung"]))

    def test_kartenabstand_einfach(self):
        self.assertNotIn("#app-pruefen-karte{margin-top", self.css)

    def test_ergebnis_mit_luft_unter_dem_knopf(self):
        """Seit 17.12.2026 über die gemeinsame Regel aus grundlage.css (test_design_bfb.FehlerkastenAbstand)."""
        self.assertNotIn(".knoepfe+#app-pruefen-ergebnis>.fehler", self.css)


class FussTrennerBeimUmbruch(unittest.TestCase):
    """Fund 7: Am Handy stand „·“ verwaist vor „App beenden“; der Trenner fällt beim Umbruch weg wie der Strich."""

    def test_trenner_als_strich(self):
        self.assertIn('<span class="fuss-strich"> · </span><button type="button" id="app-beenden"', lesen("app.js"))


if __name__ == "__main__":
    unittest.main()
