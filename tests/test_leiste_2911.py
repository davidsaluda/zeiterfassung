# Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team Leiste (Punkte 3, 4, 16, 17, 18).

P3  Knopf „Gehen“ nennt die aktuelle Uhrzeit („Gehen (12:00)“, läuft im Minutentakt mit), Screenreader „Gehen, jetzt 12:00“.
P4  Band der laufenden Uhr: sichtbar „HO seit 07:30“, Name für Screenreader weiter „Homeoffice“.
P16 Aktiver Eintrag der unteren Leiste und der Seitenleiste (Entscheidung des Entwicklers 30.11.2026, vorher Kreis bzw. weiße Pille):
    getönte Pille um Symbol und Text, beide in der Akzentschrift, ohne Fett (kein Sprung), Fokus-Ring am Eintrag.
P17 Symbol „Heute“ oben springt auf die Seite Tag mit dem heutigen Tag.
P18 Reihenfolge der Symbole: Hilfe, Suche, Sync, Hell/Dunkel, Heute, Menü.
Die Bauer laufen in Node mit den echten Funktionen (Helfer node aus test_uebersicht_kacheln: heute ist der 18.11.2026, 12:00)."""
import json
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE, laeuft, node  # noqa: E402

REIHENFOLGE = ["titel-hilfe", "suche-knopf", "sync-symbol", "farb-knopf", "zu-heute"]   # P18, danach Abmelden bzw. Menü


def _feld_lauf(selektor: str) -> str:
    """Ausdruck für node(): ruft gehenLaufend() mit einer Attrappe für selektor auf; Rückgabe [Text, aria-label]."""
    return ("(() => { const e = {textContent: 'alt', setAttribute(k, v) { this[k] = v; }, getAttribute(k) { return this[k]; }};"
            f" $ = s => s === {json.dumps(selektor)} ? e : null; gehenLaufend(); return [e.textContent, e['aria-label'] || '']; }})()")


@MIT_NODE
class GehenMitUhrzeit(unittest.TestCase):
    """P3: „Gehen (12:00)“ mit der Uhrzeit von jetzt statt des Beginns."""

    def test_knopf_nennt_jetzt(self):
        self.assertEqual(node("stempelKnopf(stempelDaten)", stempel=laeuft()), "Gehen (12:00)")

    def test_seit_frueherem_tag_ebenso_jetzt(self):
        st = laeuft(datum="2026-11-17", sekunden=20 * 3600)
        self.assertEqual(node("stempelKnopf(stempelDaten)", stempel=st), "Gehen (12:00)")

    def test_ohne_uhr_unveraendert(self):
        self.assertEqual(node("stempelKnopf({laeuft: false})"), "Kommen")

    def test_name_fuer_screenreader(self):
        self.assertEqual(node("stempelKnopfName(stempelDaten)", stempel=laeuft()), "Gehen, jetzt 12:00")
        self.assertEqual(node("stempelKnopfName({laeuft: false})"), "Kommen")

    def test_karte_heute(self):
        html = node("heuteKarte(stempelDaten, {soll_tag: 480}, {datum: '2026-11-18'}, 'Mittwoch, 18. November')", stempel=laeuft())
        self.assertIn('id="hk-gehen"', html)
        self.assertIn('aria-label="Gehen, jetzt 12:00">Gehen (12:00)</button>', html)
        self.assertIn("Homeoffice seit 07:30", html.replace(" ", " "))            # Lage der Karte bleibt „Homeoffice seit …“
        self.assertNotIn("Gehen (seit", html)

    def test_takt_schreibt_knopf_der_karte(self):
        self.assertEqual(node(_feld_lauf("#hk-gehen"), stempel=laeuft()), ["Gehen (12:00)", "Gehen, jetzt 12:00"])

    def test_takt_schreibt_namen_von_taste_und_band(self):
        for sel in ("#fab", "#b-gehen"):
            with self.subTest(sel):
                self.assertEqual(node(_feld_lauf(sel), stempel=laeuft())[1], "Gehen, jetzt 12:00")

    def test_takt_ohne_uhr_laesst_knopf(self):
        self.assertEqual(node(_feld_lauf("#hk-gehen")), ["alt", ""])

    def test_takt_ruft_gehen_laufend(self):
        self.assertIn("gehenLaufend();", block(lesen("stempeluhr.js"), "function gleitzeitLaufend("))

    def test_taste_und_band_mit_namen(self):
        a = block(lesen("stempeluhr.js"), "function stempelAnzeige(")
        self.assertEqual(a.count("stempelKnopfName(stempelDaten)"), 2)
        self.assertNotIn("stempelKnopf(stempelDaten)", a)

    def test_hilfe_nennt_uhrzeit(self):
        h = lesen("seiten/hilfe.js")
        self.assertNotIn("Gehen (seit 07:30)", h)
        self.assertIn("„Gehen (14:32)“", h)


class BandHO(unittest.TestCase):
    """P4: Band der laufenden Uhr sichtbar „HO seit“, Büro bleibt „Büro“, Name für Screenreader ausgeschrieben."""

    def test_sichtbar_kurz_name_lang(self):
        a = block(lesen("stempeluhr.js"), "function stempelAnzeige(")
        self.assertIn("<span>${stempelOrt()} seit\\u00a0", a)
        self.assertIn('const ort = stempelDaten.art === "ho" ? "Homeoffice" : "Büro"', a)
        self.assertIn("Stempeluhr läuft: ${ort} seit", a)

    @MIT_NODE
    def test_ort_kurz(self):
        self.assertEqual(node("stempelOrt()", stempel=laeuft()), "HO")
        self.assertEqual(node("stempelOrt()", stempel={**laeuft(), "art": "dst"}), "Büro")


class LeistePille(unittest.TestCase):
    """P16: aktiver Eintrag als getönte Pille (Akzent 34 %, dunkel leicht aufgehellt) um Symbol und Text, Schrift und Symbol in --acc-fg; kein Kreis, kein Fett, Fokus am Eintrag."""

    def setUp(self):
        """Liest grundlage.css für die Prüfungen der Leiste."""
        self.css = lesen("grundlage.css")

    def regel(self, selektor: str) -> str:
        """Erklärungen der ersten Regel mit genau diesem Selektor."""
        m = re.search(re.escape(selektor) + r"\{([^}]*)\}", self.css)
        self.assertIsNotNone(m, selektor)
        return m.group(1)

    def test_aktiv_als_getoente_pille(self):
        for sel in ("body[data-design] #nav a.on", "body[data-design=web] #seitennav :is(a,button).on"):
            with self.subTest(sel):
                r = self.regel(sel)
                self.assertIn("background:var(--nav-aktiv)", r)
                self.assertIn("color:var(--acc-fg)", r)
                self.assertNotIn("font-weight", r)          # Fett verbreitert den Text: die Einträge sprängen beim Wechsel
                self.assertNotIn("var(--pille)", r)

    def test_toenung_aus_dem_akzent(self):
        self.assertIn(":root{--nav-aktiv:color-mix(in srgb,var(--acc) var(--nav-toenung),var(--nav-hebung))}", self.css)
        self.assertIn("--nav-toenung:34%;--nav-hebung:transparent;", self.css)                       # hell: nur Akzent
        self.assertEqual(self.css.count("--nav-toenung:34%;--nav-hebung:rgba(255,255,255,.08)}}"), 2)  # beide Dunkel-Sätze: leicht aufgehellt

    def test_symbol_in_akzentschrift(self):
        for sel in ("body[data-design] #nav a.on svg", "body[data-design=web] #seitennav :is(a,button).on svg"):
            with self.subTest(sel):
                self.assertIn("color:var(--acc-fg)", self.regel(sel))

    def test_kein_kreis_mehr(self):
        self.assertNotIn("--nav-kreis", self.css)
        self.assertNotRegex(self.css, r"#nav a[^{]*::before")

    def test_fokus_ring_am_eintrag(self):
        self.assertNotRegex(self.css, r"#nav a:focus-visible\{[^}]*outline:none")


class KopfHeute(unittest.TestCase):
    """P17: „Heute“ oben öffnet die Seite Tag mit heute; Name „Zum heutigen Tag“; ohne data-modul (die Seite Tag gibt es immer)."""

    def test_knopf_in_index(self):
        html = lesen("index.html")
        self.assertIn('<button id="zu-heute" class="rund leiste" type="button" aria-label="Zum heutigen Tag" title="Heute"></button>', html)
        self.assertNotIn("Heute im Monat", html)

    def test_ziel_ist_der_tag(self):
        a = lesen("anlauf.js")
        self.assertIn('$("#zu-heute").onclick = zumHeutigenTag;', a)
        z = block(lesen("anlauf.js"), "function zumHeutigenTag(")
        self.assertIn("zeitDatum = zeitHeuteIso();", z)
        self.assertIn("`#/tag/${zeitDatum}`", z)
        self.assertNotIn("scrollHeute", z)

    def test_jahr_knopf_bleibt(self):
        self.assertIn('$("#j-heute").onclick = () => setJahr(heute.getFullYear());', lesen("anlauf.js"))


class Reihenfolge(unittest.TestCase):
    """P18: Hilfe, Suche, Sync, Hell/Dunkel, Heute, Menü in index.html und in schnellSymbole() (Web und Handy)."""

    def test_index(self):
        html = lesen("index.html")
        stellen = [html.index(f'id="{i}"') for i in REIHENFOLGE + ["menue"]]
        self.assertEqual(stellen, sorted(stellen))

    def test_schnell_symbole(self):
        s = block(lesen("darstellung.js"), "function schnellSymbole(")
        self.assertIn(json.dumps(REIHENFOLGE + ["abmelden-knopf"]).replace('","', '", "'), s)


if __name__ == "__main__":
    unittest.main()
