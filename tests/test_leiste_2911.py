# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team Leiste (Punkte 3, 4, 16, 17, 18).

P3  Knopf „Gehen“ nennt die aktuelle Uhrzeit („Gehen (12:00)“, läuft im Minutentakt mit), Screenreader „Gehen, jetzt 12:00, Stempeluhr öffnen“;
    die mittlere Taste bucht sofort aus und heißt anders: „Gehen jetzt buchen, 12:00“ (UX-Prüfung 05.12.2026, Punkt 3).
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
        self.assertEqual(node("stempelKnopfName(stempelDaten)", stempel=laeuft()), "Gehen, jetzt 12:00, Stempeluhr öffnen")
        self.assertEqual(node("stempelKnopfName({laeuft: false})"), "Kommen")

    def test_sofort_gehen_heisst_anders(self):
        """Die Taste bucht ohne Blatt aus: ihr Name sagt das und unterscheidet sich vom Knopf, der das Blatt öffnet."""
        self.assertEqual(node("gehenSofortName()", stempel=laeuft()), "Gehen jetzt buchen, 12:00")

    def test_sofort_gehen_seit_frueherem_tag_oeffnet_blatt(self):
        """Läuft die Uhr seit gestern, öffnet die Taste das Blatt (schnellGehen): ihr Name verspricht dann kein sofortiges Buchen."""
        st = laeuft(datum="2026-11-17", sekunden=20 * 3600)
        self.assertEqual(node("gehenSofortName()", stempel=st), "Gehen, jetzt 12:00, Stempeluhr öffnen")

    def test_karte_heute(self):
        html = node("heuteKarte(stempelDaten, {soll_tag: 480}, {datum: '2026-11-18'}, 'Mittwoch, 18. November')", stempel=laeuft())
        self.assertIn('id="hk-gehen"', html)
        self.assertIn('aria-label="Gehen, jetzt 12:00, Stempeluhr öffnen">Gehen (12:00)</button>', html)
        self.assertIn("Homeoffice seit 07:30", html.replace(" ", " "))            # Lage der Karte bleibt „Homeoffice seit …“
        self.assertNotIn("Gehen (seit", html)

    def test_takt_schreibt_knopf_der_karte(self):
        self.assertEqual(node(_feld_lauf("#hk-gehen"), stempel=laeuft()), ["Gehen (12:00)", "Gehen, jetzt 12:00, Stempeluhr öffnen"])

    def test_takt_schreibt_namen_von_taste_und_band(self):
        for sel, name in (("#fab", "Gehen jetzt buchen, 12:00"), ("#b-gehen", "Gehen, jetzt 12:00, Stempeluhr öffnen")):
            with self.subTest(sel):
                self.assertEqual(node(_feld_lauf(sel), stempel=laeuft())[1], name)

    def test_karte_heute_mit_pause(self):
        """UX-Prüfung 05.12.2026, Punkt 3: Pause direkt in der Karte, dieselbe Funktion wie im Blatt (pauseMachen); ohne laufende Uhr keine Pause."""
        html = node("heuteKarte(stempelDaten, {soll_tag: 480}, {datum: '2026-11-18'}, 'Mittwoch, 18. November')", stempel=laeuft())
        self.assertRegex(html, r'<button[^>]*id="hk-pause"[^>]*data-klick="pauseMachen"[^>]*>Pause</button>')
        leer = node("heuteKarte({laeuft: false, heute: {}}, {soll_tag: 480}, {datum: '2026-11-18'}, 'Mittwoch')")
        self.assertNotIn("hk-pause", leer)

    def test_karte_ohne_pause_bei_gehen_vergessen(self):
        """Wie im Blatt (gehenNachtragen): läuft die Uhr seit einem früheren Tag, bucht Pause nicht „jetzt“ auf den Tag des Beginns."""
        st = laeuft(datum="2026-11-17", sekunden=20 * 3600)
        html = node("heuteKarte(stempelDaten, {soll_tag: 480}, {datum: '2026-11-18'}, 'Mittwoch')", stempel=st)
        self.assertIn('id="hk-gehen"', html)
        self.assertNotIn("hk-pause", html)
        self.assertRegex(lesen("anlauf.js"), r"const AKTIONEN = \{[^}]*\bpauseMachen\b")

    def test_pause_fehler_ohne_blatt_als_meldung(self):
        """Aus der Karte gibt es kein sichtbares Feld #s-fehler: formFehler zeigt den Fehler dann als Meldung (test_debug_web_2512)."""
        self.assertIn("formFehler(", block(lesen("stempeluhr.js"), "async function pauseMachen("))
        self.assertIn("if (!fehlerKastenDa(box)) { toastFehler(text); return; }", block(lesen("darstellung.js"), "function formFehler("))

    def test_takt_ohne_uhr_laesst_knopf(self):
        self.assertEqual(node(_feld_lauf("#hk-gehen")), ["alt", ""])

    def test_takt_ruft_gehen_laufend(self):
        self.assertIn("gehenLaufend();", block(lesen("stempeluhr.js"), "function gleitzeitLaufend("))

    def test_taste_und_band_mit_namen(self):
        a = block(lesen("stempeluhr.js"), "function stempelAnzeige(")
        self.assertEqual(a.count("stempelKnopfName(stempelDaten)"), 1)     # Band öffnet das Blatt
        self.assertEqual(a.count("stempelTasteName()"), 1)                   # Taste bucht sofort (gehenSofortName)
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
        self.assertEqual(self.css.count("--nav-toenung:34%;--nav-hebung:rgba(255,255,255,.08);"), 1)  # Dunkel-Satz (einer seit Plan 09.12.2026 D7): leicht aufgehellt

    def test_symbol_in_akzentschrift(self):
        for sel in ("body[data-design] #nav a.on svg", "body[data-design=web] #seitennav :is(a,button).on svg"):
            with self.subTest(sel):
                self.assertIn("color:var(--acc-fg)", self.regel(sel))

    def test_kein_kreis_mehr(self):
        self.assertNotIn("--nav-kreis", self.css)
        self.assertNotRegex(self.css, r"#nav a[^{]*::before")

    def test_fokus_ring_am_eintrag(self):
        self.assertNotRegex(self.css, r"#nav a:focus-visible\{[^}]*outline:none")


WEISS = (255.0, 255.0, 255.0, 1.0)   # hellster Inhalt, der hinter das Glas rollen kann (obere Grenze für Unschärfe und Sättigung)
SCHRIFT_ZIEL = 4.5                    # WCAG 1.4.3, Beschriftung 11 px
PILLE_ABHEBUNG = {"dunkel": 1.6, "hell": 1.25}   # wie werkzeuge/pruefen/zustaende/start.mjs
ZUFLUCHT = ('@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){:root{', ":root[data-glas=aus]{",
            "@media (prefers-reduced-transparency:reduce){:root{")


def _rumpf(css: str, kopf: str) -> str:
    """Deklarationen von kopf bis zur ersten schließenden Klammer (CSS-Regeln haben innen keine Klammern)."""
    ab = css.index(kopf)
    return css[ab:css.index("}", ab)]


def _token(satz: str, name: str) -> str:
    """Wert der Variable name im Deklarationsblock satz."""
    m = re.search(re.escape(name) + r":([^;}]+)", satz)
    assert m, name
    return m.group(1).strip()


def _farbe(wert: str, satz: str) -> tuple:
    """Rechnet #hex, rgba(), transparent, var(--x) und color-mix(in srgb,A p%,B) zu (r, g, b, alpha); Mischung wie im Browser (vormultipliziert)."""
    wert = wert.strip()
    if wert == "transparent":
        return (0.0, 0.0, 0.0, 0.0)
    if wert.startswith("#"):
        h = wert[1:] if len(wert) == 7 else "".join(z * 2 for z in wert[1:])
        return (*(float(int(h[i:i + 2], 16)) for i in (0, 2, 4)), 1.0)
    if wert.startswith("var("):
        return _farbe(_token(satz, wert[4:-1]), satz)
    if wert.startswith("rgba("):
        r, g, b, a = (float(z) for z in wert[5:-1].split(","))
        return (r, g, b, a)
    m = re.fullmatch(r"color-mix\(in srgb,(.+?) (\d+%|var\([^)]+\)),(.+)\)", wert)
    assert m, wert
    anteil = m.group(2) if m.group(2).endswith("%") else _token(satz, m.group(2)[4:-1])
    a, p, b = _farbe(m.group(1), satz), int(anteil.rstrip("%")) / 100, _farbe(m.group(3), satz)
    alpha = a[3] * p + b[3] * (1 - p)
    return (*((a[i] * a[3] * p + b[i] * b[3] * (1 - p)) / alpha if alpha else 0.0 for i in range(3)), alpha)


def _ueber(oben: tuple, unten: tuple) -> tuple:
    """Legt die Farbe oben (mit Deckung) auf den deckenden Grund unten."""
    return (*(oben[i] * oben[3] + unten[i] * (1 - oben[3]) for i in range(3)), 1.0)


def _kontrast(a: tuple, b: tuple) -> float:
    """WCAG-Kontrast zweier deckender Farben."""
    def hell(c):
        """Relative Helligkeit nach WCAG."""
        k = [v / 255 for v in c[:3]]
        k = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in k]
        return 0.2126 * k[0] + 0.7152 * k[1] + 0.0722 * k[2]
    x, y = sorted((hell(a), hell(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


class LeisteGlasKontrast(unittest.TestCase):
    """G2 (Auftrag 14.12.2026, WCAG 1.4.3): Beschriftung der Tableiste mindestens 4,5:1, auch wenn heller Inhalt hinter das Glas rollt.
    Die Leiste legt --leiste-deckung feste Karte über das Glas (--card), die aktive Pille ist deckend; gerechnet gegen Weiß hinter dem Glas."""

    def setUp(self):
        """Liest den hellen und den dunklen Farbsatz aus grundlage.css (Akzent Blau, wie ab Werk) und den Grund der Tableiste."""
        css = lesen("grundlage.css")
        self.css = css
        hell = _rumpf(css, ":root{color-scheme:light;")
        self.saetze = {"hell": hell, "dunkel": _rumpf(css, "@media screen{:root[data-theme=dark]{") + ";" + hell}
        self.nav = _rumpf(css, "body[data-design] #nav{")
        self.grund = _token(self.nav, "background")

    def leiste(self, modus: str, dahinter: tuple = WEISS) -> tuple:
        """Grund der Tableiste über dem Inhalt dahinter (ab Werk Weiß, der ungünstigste Fall für helle Schrift)."""
        return _ueber(_farbe(self.grund, self.saetze[modus]), dahinter)

    def test_beschriftung_ueber_hellem_inhalt(self):
        """Beschriftung (--mut = --tx-2) auf der Leiste mit Weiß dahinter mindestens 4,5:1."""
        for modus in ("hell", "dunkel"):
            with self.subTest(modus):
                k = _kontrast(_farbe("var(--tx-2)", self.saetze[modus]), self.leiste(modus))
                self.assertGreaterEqual(k, SCHRIFT_ZIEL, f"{modus}: {k:.2f}:1")

    def test_aktive_pille_deckend_und_lesbar(self):
        """Aktive Pille deckend, Akzentschrift darauf mindestens 4,5:1, Abhebung von der Leiste wie im Gate."""
        for modus in ("hell", "dunkel"):
            with self.subTest(modus):
                satz = self.saetze[modus]
                pille = _farbe(_token(self.nav, "--nav-aktiv"), satz)   # die Tableiste setzt ihre eigene Pille
                self.assertEqual(pille[3], 1.0, "Pille scheint durch: Inhalt hinter dem Glas ändert ihren Grund")
                self.assertGreaterEqual(_kontrast(_farbe("var(--acc-fg)", satz), pille), SCHRIFT_ZIEL)
                leiste = self.leiste(modus, _farbe("var(--bg)", satz))   # Abhebung wie im Gate über dem Seitengrund
                self.assertGreaterEqual(_kontrast(pille, leiste), PILLE_ABHEBUNG[modus])

    def test_ohne_glas_deckt_die_leiste_ganz(self):
        """Glas aus, weniger Transparenz oder kein backdrop-filter: --card ist fest, die Leiste deckt ganz."""
        for anfang in ZUFLUCHT:
            with self.subTest(anfang):
                self.assertIn("--card:var(--card-fest)!important", _rumpf(self.css, anfang))
        for modus in ("hell", "dunkel"):
            with self.subTest(modus):
                ohne_glas = "--card:var(--card-fest);" + self.saetze[modus]
                self.assertEqual(_farbe(self.grund, ohne_glas)[3], 1.0, "Leiste ohne Glas scheint durch")

    def test_hell_unveraendert(self):
        """Hell bleibt die Leiste wie vorher (--card, 72 % Weiß)."""
        self.assertEqual(_farbe(self.grund, self.saetze["hell"]), (255.0, 255.0, 255.0, 0.72))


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
    """P18: Hilfe, Suche, Sync, Hell/Dunkel, Heute, Menü in index.html (welche sichtbar sind, regeln die Token --kopf-* in grundlage.css)."""

    def test_index(self):
        html = lesen("index.html")
        stellen = [html.index(f'id="{i}"') for i in REIHENFOLGE + ["menue"]]
        self.assertEqual(stellen, sorted(stellen))


if __name__ == "__main__":
    unittest.main()
