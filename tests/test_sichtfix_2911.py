# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team sichtfix: ungewollte Abweichungen aus der Sichtung des ersten vollen Design-Laufs.

A getönte Flächen deckend, B Leerkarte der Seite Tag nur am wirklich leeren Tag und ohne doppelten Satz, C Wortlaut und Schriftgröße
unter Einstellungen › Geräte, D Fokusrahmen programmatisch fokussierter Überschriften, E Null-Saldo des Freizeitkontos einheitlich."""
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_design import bloecke, norm  # noqa: E402
from test_tagleer_2911 import VORHER, leer_tag  # noqa: E402
from test_ui_zeit import TAGBLATT, node  # noqa: E402
from kern.woche import fmt_saldo  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
ZUSTAENDE = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende")
LEER_SATZ = "noch nichts eingetragen"


def zustaende(name: str) -> str:
    """Quelltext einer Datei der Design-Zustände (werkzeuge/pruefen/zustaende/<name>.mjs)."""
    with open(os.path.join(ZUSTAENDE, name + ".mjs"), encoding="utf-8") as f:
        return f.read()


@MIT_NODE
class LeerkarteNurAmLeerenTag(unittest.TestCase):
    """B: Die Leerkarte erscheint nur, wenn der Tag nichts hat; ein Tag mit Kappzeit ist nicht leer."""

    def karte(self, tag: dict) -> str:
        """Liefert das HTML der Karte für einen leeren Tag."""
        return node(TAGBLATT, f"zeitLeerHtml({json.dumps([tag])}, {json.dumps(tag['datum'])}, '2026-11-18')", vorher=VORHER)

    def test_kappzeit_ohne_eintrag_keine_karte(self):
        self.assertEqual(self.karte(leer_tag("2026-11-18", kappzeit="01:30", kappzeit_min=90)), "")

    def test_null_minuten_kappzeit_bleibt_leer(self):
        self.assertIn("Noch nichts eingetragen.", self.karte(leer_tag("2026-11-18", kappzeit="", kappzeit_min=0)))

    def test_leerer_tag_hat_die_karte(self):
        self.assertIn("Heute eintragen", self.karte(leer_tag("2026-11-18")))


class TageszeileOhneDoppelterSatz(unittest.TestCase):
    """B: Steht die Leerkarte da, sagt die Tageszeile der Seite Tag nicht noch einmal „noch nichts eingetragen“."""

    def test_seite_tag_nimmt_den_satz_bei_leerkarte_weg(self):
        b = block(lesen("seiten/tag.js"), "async function seiteTag(")
        self.assertIn("const leer = zeitLeerHtml([t], d, heuteIso, stempel)", b)
        self.assertIn('tagHatEintrag(t) ? tagZeileHtml(t, heuteIso, saldoKlasse, true) : ""', b)   # D18: ohne Eintrag gar keine Zeile

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_zeile_mit_kappzeit_ohne_satz(self):
        h = node(TAGBLATT, f"tagZeileHtml({json.dumps(leer_tag('2026-11-18', kappzeit_min=90))}, '2026-11-18', saldoKlasse, true)", vorher=VORHER)
        self.assertNotIn(LEER_SATZ, h)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_zeile_ohne_soll_ohne_satz(self):
        """Tag mit 0 Minuten Tagessoll laut Kalender (soll und tagessoll_zeit leer): kein Satz; vor dem Erfassungsbeginn zählt tagessoll_zeit."""
        h = node(TAGBLATT, f"tagZeileHtml({json.dumps(leer_tag('2026-11-18', soll='', tagessoll_zeit=''))}, '2026-11-18', saldoKlasse, true)", vorher=VORHER)
        self.assertNotIn(LEER_SATZ, h)


class GeraeteTexte(unittest.TestCase):
    """C: Der Satz unter „Dieses Gerät“ sagt, was es nur mit Anmeldung gibt; der Leer-Text in „Meine Geräte“ ist so groß wie der Satz darüber."""

    def test_wortlaut_eindeutig(self):
        self.assertIn('const GERAETE_LEER = "Anmeldung und Geräteliste gibt es nur, wenn die App über einen Server mit Anmeldung läuft.";',
                      lesen("seiten/einstellungen_geraete.js"))

    def test_leer_text_nach_hinweis_so_gross_wie_der_hinweis(self):
        css = norm(lesen("grundlage.css"))
        self.assertIn("font-size:var(--schrift-3)", "".join(bloecke(css, ".hinweis+.leer:not(.card)")))
        self.assertRegex(css, r"body\[data-design=web\]\.hinweis,[^{]*body\[data-design=web\]\.hinweis\+\.leer:not\(\.card\)[^{]*\{font-size:var\(--schrift-4\)\}")


class FreizeitNullSaldo(unittest.TestCase):
    """E: Der Null-Saldo des Freizeitkontos heißt überall wie der übrige Saldo (fmt_saldo, „+00:00“), auch im Leerzustand der Design-Prüfung."""

    def test_server_schreibt_null_mit_vorzeichen(self):
        self.assertEqual(fmt_saldo(0), "+00:00")

    def test_leerzustand_der_pruefung_wie_der_server(self):
        z = zustaende("sondertage")
        for feld in ("verfuegbar", "start"):
            self.assertEqual(re.search(rf'\b{feld}: "([^"]*)"', z).group(1), fmt_saldo(0), feld)


def _hex(farbe: str) -> tuple:
    """#rrggbb als (r, g, b) 0–255."""
    return tuple(int(farbe[i:i + 2], 16) for i in (1, 3, 5))


def _mischen(oben: str, anteil: float, unten: str) -> tuple:
    """Deckende Mischung: oben mit anteil über der deckenden Fläche unten (wie color-mix bzw. eine Tönung über --card-fest)."""
    return tuple(a * anteil + b * (1 - anteil) for a, b in zip(_hex(oben), _hex(unten)))


def _kontrast(text: str, grund: tuple) -> float:
    """Kontrastverhältnis nach WCAG 2.1 zwischen Textfarbe (#rrggbb) und Grund (r, g, b)."""
    def hell(rgb):
        """Liefert die relative Helligkeit einer RGB-Farbe nach WCAG."""
        k = [c / 255 for c in rgb]
        k = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in k]
        return 0.2126 * k[0] + 0.7152 * k[1] + 0.0722 * k[2]
    a, b = sorted((hell(_hex(text)), hell(grund)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _token(css: str, name: str) -> str:
    """Erster Farbwert von --name im Abschnitt css als #rrggbb (#rgb wird ausgeschrieben)."""
    f = re.search(rf"--{name}:#([0-9a-f]{{6}}|[0-9a-f]{{3}})", css).group(1)
    return "#" + (f if len(f) == 6 else "".join(c * 2 for c in f))


class GetoenteFlaechenDeckend(unittest.TestCase):
    """A: Demo-Band, Hinweis „Noch nie gesichert“, Prognose und „Noch möglich im Homeoffice“ tönen eine deckende Fläche (--card-fest),
    nicht den durchscheinenden Hintergrund: die Warn- und Ampelfarbe bleibt auf Verlauf, Aurora und Uni gleich, Text mindestens 4,5:1."""

    def setUp(self):
        """Liest grundlage.css in vereinheitlichter Form."""
        self.css = norm(lesen("grundlage.css"))

    def test_toenungen_auf_deckender_flaeche(self):
        for name in ("okbg", "gelbbg", "rotbg"):
            self.assertIn(f"--{name}-fest:linear-gradient(var(--{name}),var(--{name}))var(--card-fest)", self.css)
        for kopf, wert in ((".prognose", "okbg"), (".prognose.knapp", "gelbbg"), (".prognose.ueber", "rotbg"),
                           (".spiel-kern", "okbg"), (".spiel-kern.knapp", "gelbbg"), (".spiel-kern.ueber", "rotbg")):
            self.assertIn(f"background:var(--{wert}-fest)", "".join(bloecke(self.css, kopf)), kopf)
        self.assertIn("background:color-mix(insrgb,#ff9500 20%,var(--card-fest))".replace(" ", ""), "".join(bloecke(self.css, ".demo-band")))

    def test_kontrast_hell_und_dunkel(self):
        roh = lesen("grundlage.css")
        hell_css, dunkel_css = roh.split("@media screen{:root[data-theme=dark]")[0], roh.split("@media screen{:root[data-theme=dark]")[1].split("}}")[0]
        for modus, c, gelb, gelb_anteil in (("hell", hell_css, "#e8a400", .14), ("dunkel", dunkel_css, "#ffd60a", .16)):
            fest, tx = _token(c, "card-fest"), _token(c, "tx")
            flaechen = {"ok": (_mischen(_token(c, "ok"), .14, fest), _token(c, "ok-t")),
                        "gelb": (_mischen(gelb, gelb_anteil, fest), _token(c, "gelb-t")),
                        "rot": (_mischen(_token(c, "rot"), .14, fest), _token(c, "rot-t")),
                        "demo": (_mischen("#ff9500", .20, fest), tx)}
            for name, (grund, farbe) in flaechen.items():
                with self.subTest(modus=modus, flaeche=name):
                    self.assertGreaterEqual(_kontrast(tx, grund), 4.5)
                    self.assertGreaterEqual(_kontrast(farbe, grund), 4.5)


class UeberschriftFokusOhneRahmen(unittest.TestCase):
    """D: Überschriften, die nach einem Wechsel den Fokus bekommen (tabindex=-1, für den Screenreader), zeigen den Rahmen nur nach einer
    Tastatureingabe. Ohne Eingabe (App-Start, „Neu in dieser Version“) setzte Chrome sonst :focus-visible."""

    def test_rahmen_nur_nach_tastatureingabe(self):
        b = block(lesen("grundlage.js"), "function ueberschriftFokus(")
        self.assertIn("focusVisible: tastaturZuletzt", b)
        js = lesen("grundlage.js")
        self.assertIn('addEventListener("keydown", () => { tastaturZuletzt = true; }, true);', js)
        self.assertIn('addEventListener("pointerdown", () => { tastaturZuletzt = false; }, true);', js)

    def test_alle_ueberschriften_nutzen_den_helfer(self):
        for datei, aufruf in (("darstellung.js", 'ueberschriftFokus($("#blatt-inh h3"))'), ("seiten/start.js", 'ueberschriftFokus($("#ei-titel"))'),
                              ("seiten/sync.js", 'ueberschriftFokus($("#sync-schritt-titel"))'), ("bausteine/bereiche.js", "ueberschriftFokus(h, {preventScroll: true})"),
                              ("bausteine/zeitnavi.js", "ueberschriftFokus(h3, {preventScroll: true})")):
            js = lesen(datei)
            with self.subTest(datei=datei):
                self.assertIn(aufruf, js)
                self.assertNotRegex(js, r'(\bh3?|#ei-titel"\)|#sync-schritt-titel"\)|#blatt-inh h3"\))\.focus\(')


if __name__ == "__main__":
    unittest.main()
