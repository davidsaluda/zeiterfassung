# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Barrierefreiheit der Oberfläche (Bericht Zeiterfassung-Barrierefreiheit vom 22.11.2026): statische Prüfungen am Quelltext je Fund.

Was sich nur im Browser zeigt (Kontrastmodus, Ansagen, Fokus), misst die Design-Prüfung; hier steht, dass die Bausteine dafür im Code sind."""
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from test_design import norm, bloecke  # noqa: E402


def funktion(js: str, name: str) -> str:
    """Quelltext der Funktion name (bis zur nächsten Zeile, die in Spalte 0 mit „}“ endet)."""
    start = js.index(f"function {name}(")
    return js[start:js.index("\n}", start) + 2]


class Kontrastmodus(unittest.TestCase):
    """H1: Im Windows-Kontrastmodus (forced-colors) fallen Hintergründe weg; Schalter, gewählte Pillen und Knöpfe ohne Rand brauchen Systemfarben."""

    def setUp(self):
        """Holt aus style.css den Block für den Kontrastmodus (forced-colors)."""
        self.block = "".join(bloecke(norm(lesen("style.css")), "@media(forced-colors:active)"))

    def test_block_vorhanden(self):
        self.assertTrue(self.block, "kein @media (forced-colors:active)")

    def test_schalter_mit_rand_und_systemfarben(self):
        for teil in (".zeile>input[type=checkbox]{", "ButtonText", ":checked{", "Highlight", "HighlightText"):
            self.assertIn(teil, self.block)

    def test_gewaehlte_pillen_und_fokus(self):
        for teil in ("[aria-pressed=true]", "[aria-selected=true]", "[aria-current=page]", ":focus-visible"):
            self.assertIn(teil, self.block)

    def test_fokus_auf_gewaehltem_sichtbar(self):
        """Gewählt (2 px Highlight innen) und fokussiert (3 px Highlight innen) unterschied nur 1 px (Befund 24.12.2026, untere Leiste am Handy):
        Mit Fokus füllt sich ein gewählter Eintrag. Gemessen in SONDER_LAUF (Kombination hochkontrast)."""
        self.assertIn(":is(.on,.gew,[aria-pressed=true],[aria-selected=true],[aria-current=page]):focus-visible{--fokus-farbe:CanvasText;forced-color-adjust:none;background:Highlight!important;color:HighlightText!important}", self.block)

    def test_knoepfe_ohne_rand_bekommen_umriss(self):
        self.assertRegex(self.block, r"button:not\(.*?\)\{outline:1pxsolidButtonText")


class Tastatur(unittest.TestCase):
    """H2, K3, K4: Was wie ein Knopf angesagt wird, reagiert auf Enter und Leertaste; Doppeltes nur für die Maus fällt weg."""

    def test_keine_anker_als_knopf(self):
        self.assertNotRegex(lesen("app.js"), r"<a role=\"button\"")
        self.assertNotIn("a[role=button]", norm(lesen("style.css")))

    def test_menue_schliesst_bei_jedem_eintrag(self):
        self.assertIn('querySelectorAll("#blatt-inh [data-zu]")', funktion(lesen("app.js"), "menueBlatt"))

    def test_stempel_banner_per_tastatur(self):
        js = lesen("app.js")
        """Seit 24.11.2026 zwei echte Knöpfe im Band (Beginn korrigieren, Gehen): Tab, Enter und Leertaste ohne eigene Rolle, je mit Namen."""
        banner = js[js.index('b.id = "stempel-banner"'):js.index('$("#b-gehen").onclick')]
        self.assertEqual(banner.count('<button type="button"'), 2)
        self.assertEqual(banner.count("aria-label="), 2)
        self.assertNotIn('"role", "button"', banner)
        pause = js[js.index("function pauseBand("):js.index("weiterMachen)", js.index("function pauseBand("))]   # Band der Pause (25.11.2026): ebenso
        self.assertEqual((pause.count('<button type="button"'), pause.count("aria-label=")), (2, 2))

    def test_jahreszahl_ohne_eigenen_klick(self):
        self.assertNotIn('$("#j-anzeige").onclick', lesen("app.js"))


class Blatt(unittest.TestCase):
    """M1, M3, M4: Meldungen bleiben bei offenem Blatt hörbar, das Menü hat „Schließen“, die Rückfrage liest ihren Text vor."""

    def setUp(self):
        """Liest app.js für die Prüfungen am Quelltext."""
        self.js = lesen("app.js")

    def test_meldungen_nicht_gesperrt(self):
        self.assertRegex(self.js, r'BLATT_FREI = \["blatt", "toast", "rueck"\]')
        self.assertIn("BLATT_FREI.includes(k.id)", funktion(self.js, "blattSperre"))

    def test_absturzmeldung_bleibt_gesperrt(self):
        """Schließt sich ein Blatt hinter der offenen Absturzmeldung, bleibt die Seite gesperrt; blatt.js und start.js nennen die Klasse der Tafel gleich."""
        self.assertIn("TAFEL_FEHLER", funktion(self.js, "blattSperre"))
        klasse = lambda text: re.search(r'const TAFEL_FEHLER = "(\w+)"', text)
        mobil = open(os.path.join(HIER, "..", "mobil", "web", "start.js"), encoding="utf-8").read()
        self.assertTrue(klasse(self.js) and klasse(mobil), "Konstante TAFEL_FEHLER fehlt in blatt.js oder start.js")
        self.assertEqual(klasse(self.js).group(1), klasse(mobil).group(1))
        self.assertIn("classList.add(TAFEL_FEHLER)", mobil)

    def test_menue_mit_schliessen(self):
        menue = funktion(self.js, "menueBlatt")
        self.assertIn('kl("blattZu")', menue)
        self.assertIn(">Schließen</button>", menue)

    def test_rueckfrage_beschreibt_sich(self):
        frage = funktion(self.js, "frage")
        self.assertIn('setAttribute("aria-describedby"', frage)
        self.assertIn('removeAttribute("aria-describedby")', frage)


class Fokus(unittest.TestCase):
    """M2: Nach jedem Seitenwechsel durch Bedienung steht der Fokus auf der Überschrift, nicht beim ersten Laden und nicht beim Blättern."""

    def test_fokus_nach_seitenwechsel(self):
        zeigen = funktion(lesen("app.js"), "zeigen")
        self.assertNotIn('closest("#nav, #seitennav")) $("#titel").focus', zeigen)
        self.assertIn("zeigen.letzteSeite", zeigen)
        self.assertIn('$("#titel").focus', zeigen)


class Formularfehler(unittest.TestCase):
    """M5: Fehler im Formular hängen am Feld (aria-invalid, aria-describedby) oder wenigstens am Knopf, der gesendet hat."""

    def setUp(self):
        """Liest app.js für die Prüfungen am Quelltext."""
        self.js = lesen("app.js")

    def test_gemeinsamer_helfer(self):
        helfer = funktion(self.js, "formFehler")
        for teil in ('"aria-invalid", "true"', '"aria-describedby"', 'removeAttribute("aria-invalid")'):
            self.assertIn(teil, helfer)
        self.assertIn("formFehler(", funktion(self.js, "kartenFehler"))

    def test_ohne_feld_fokus_auf_den_sendenden_knopf(self):
        """Design-Lauf 09.12.2026 (tag/eintrag-laufende-uhr, 812 x 375 quer): Nennt die Meldung kein Feld und hat kein Knopf den Fokus (Safari fokussiert
        Knöpfe beim Tippen nicht, Enter im Feld nimmt ihn weg), blieb er im Feld, das der Bildlauf zur Meldung aus dem Bild schob. Dann geht er auf den
        Knopf, der gesendet hat (knopf), und der rollt zuletzt ins Bild; im Tag-Blatt Speichern bzw. Tag leeren."""
        helfer = funktion(self.js, "formFehler")
        self.assertIn('closest("button") || knopf', helfer)
        self.assertIn("ziel.focus(", helfer)
        self.assertIn('knopf = $("#e-ok")', self.js)
        self.assertIn('"Tag geleert.", $("#e-leer"), true)', self.js)        # true: Link „Papierkorb öffnen“ (U12)

    def test_formulare_nutzen_ihn(self):
        for kasten in ("#e-fehler", "#s-fehler", "#a-fehler", "#nk-fehler"):
            self.assertNotIn(f'$("{kasten}").innerHTML = meldung(', self.js, kasten)
            self.assertIn(f'formFehler($("{kasten}")', self.js, kasten)


class Ansagen(unittest.TestCase):
    """K1, K2, K8: Synchronisieren meldet das Ende, Fehler-Meldungen sind dringend und länger sichtbar, die Rückgängig-Leiste ist vor dem Text sichtbar."""

    def setUp(self):
        """Liest app.js für die Prüfungen am Quelltext."""
        self.js = lesen("app.js")

    def test_sync_meldet_ende(self):
        """Seit 16.12.2026 öffnet die Wolke die Seite; „Jetzt synchronisieren“ dort sagt das Ergebnis in der Karte (syncErgebnisText)."""
        self.assertIn("syncErgebnisText", funktion(self.js, "syncJetzt"))

    def test_fehler_toast_dringend(self):
        self.assertIn('"role", dringend ? "alert" : "status"', funktion(self.js, "toast"))
        self.assertIn("2 * toastDauer(text), false, true", funktion(self.js, "toastFehler"))
        self.assertNotIn("toast(e.message)", self.js)

    def test_rueckgaengig_erst_sichtbar(self):
        zeigen = funktion(self.js, "rueckgaengigZeigen")
        self.assertLess(zeigen.index("leiste.hidden = false"), zeigen.index("replaceChildren"))
        self.assertIn("requestAnimationFrame", zeigen)


class Namen(unittest.TestCase):
    """K5, K6, K7: Bereiche und Überschriften haben eigene, eindeutige Namen."""

    def test_seitenleiste_und_leiste(self):
        html = lesen("index.html")
        self.assertIn('<aside id="seite" aria-label="Seitenleiste">', html)
        self.assertIn('<nav id="nav" aria-label="Hauptbereiche">', html)

    def test_unterseite_hat_ueberschrift(self):
        # h1 #titel trägt den Namen der Unterseite (Meldung 26.11.2026), eine zweite versteckte Überschrift wäre doppelt
        self.assertIn('$("#titel").textContent = kopfTitel(name, teile[1]);', funktion(lesen("app.js"), "zeigen"))
        self.assertNotIn('<h2 class="sr">', funktion(lesen("app.js"), "seiteEinstellungen"))

    def test_spielraum_karte_eindeutig(self):
        self.assertIn('<span class="sr">Spielraum </span>', funktion(lesen("app.js"), "restKarte"))


if __name__ == "__main__":
    unittest.main()
