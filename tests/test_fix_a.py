# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Funde der Fach-Abnahme Runde 2.7, Team A: Stempel-Leiste im Raster, Symbole der mittleren Taste, Kontrast der Zahl am Symbol,
Breite der unteren Leiste, Wortwahl „Speicherort“ und die Karte „App prüfen“. Prüft den Quelltext; das Aussehen belegt die Design-Prüfung."""
import os
import re
import unittest

WEB = os.path.join(os.path.dirname(__file__), "..", "app", "web")


def lesen(*teile) -> str:
    """Inhalt einer Datei unter app/web als Text."""
    with open(os.path.join(WEB, *teile), encoding="utf-8") as f:
        return f.read()


def regeln(css: str) -> list:
    """CSS als Liste von (Selektor, Block) ohne Kommentare; @media-Klammern werden übergangen."""
    ohne = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return re.findall(r"([^{}]+)\{([^{}]*)\}", ohne)


class StempelLeisteImRaster(unittest.TestCase):
    """H1: Die Leiste der laufenden Stempeluhr ist Kind von #huelle und belegt sonst die linke Rasterspalte, main rutscht nach rechts."""

    def test_ansicht_bleibt_links(self):
        """main steht fest in Spalte 1: die Leiste davor (gleiche Kanten wie der Inhalt) schiebt die Ansicht nicht nach rechts."""
        treffer = [s for s, b in regeln(lesen("grundlage.css")) if s.strip().endswith("#huelle > main") and "grid-column:1" in b]
        self.assertTrue(treffer, "main ohne feste Spalte im Bereich Zeit am Rechner")


class SymboleMittlereTaste(unittest.TestCase):
    """H2: Kommen zeigt ein Play-Dreieck, Gehen ein Stopp-Quadrat, beide gefüllt in der Schriftfarbe (Entscheidung vom 19.11.2026)."""

    def setUp(self):
        """Quelltext der Stempeluhr laden."""
        self.js = lesen("stempeluhr.js")

    def konstante(self, name: str) -> str:
        """Text der Konstanten name (eine Zeile)."""
        return re.search(rf"const {name} = `([^`]*)`", self.js).group(1)

    def test_kommen_ist_play(self):
        """FAB_KOMMEN: Dreieck als Fläche in currentColor."""
        k = self.konstante("FAB_KOMMEN")
        self.assertIn('d="M8.5 5.2v13.6L19.5 12z"', k)
        self.assertIn('fill="currentColor"', k)

    def test_gehen_ist_stopp(self):
        """FAB_GEHEN: abgerundetes Quadrat als Fläche in currentColor."""
        g = self.konstante("FAB_GEHEN")
        self.assertIn('<rect x="6.2" y="6.2" width="11.6" height="11.6" rx="2.2"', g)
        self.assertIn('fill="currentColor"', g)

    def test_kommentar_nennt_entscheidung(self):
        """Der Kommentar über den Symbolen nennt die Entscheidung vom 19.11.2026, die Türpfeile sind weg."""
        self.assertRegex(self.js, r"//[^\n]*19\.11\.2026[^\n]*\nconst FAB_KOMMEN")
        self.assertNotIn("Pfeil durch die Tür", self.js)


class KontrastZahlAmSymbol(unittest.TestCase):
    """M5: Die Zahl am Symbol (11 px) braucht 4,5:1. Seit Runde 2.8 (design.md 3.17) feste rote Fläche --zahl-grund mit weißer Schrift (5,46:1) in beiden Modi, nicht mehr die Akzentfarbe."""

    def test_zahl_auf_fester_flaeche(self):
        """Die letzte Regel mit .zahl und Fläche nimmt --zahl-grund und weiße Schrift."""
        liste = regeln(lesen("grundlage.css"))
        letzte = max(i for i, (s, b) in enumerate(liste) if any(t.strip().endswith(".zahl") for t in s.split(",")) and "background" in b)
        self.assertIn("background:var(--zahl-grund)", liste[letzte][1])
        self.assertIn("color:#fff", liste[letzte][1])


class UntereLeisteBreite(unittest.TestCase):
    """K2: Bei 130 % Schrift schrumpfte „Zeit“ in der unteren Leiste auf 30 px; jede Tippfläche bleibt mindestens 44 px breit."""

    def test_nav_link_mindestens_44px(self):
        """#nav a ist nie schmaler als sein Inhalt (D4: „Abwesenheit“ ragte sonst aus der Pille), und der Inhalt ist mindestens 44 px breit:
        Symbol 24 px plus je 5 px Rand am Symbol und 5 px Innenabstand der Pille."""
        r = regeln(lesen("grundlage.css"))
        self.assertTrue(any(s.strip() == "#nav a" and "min-width:max-content" in b for s, b in r))
        self.assertTrue(any(s.strip() == "#nav a" and "padding:7px 5px 6px" in b for s, b in r))
        self.assertTrue(any(s.strip() == "#nav a svg" and "width:24px" in b and "padding:0 5px" in b for s, b in r))

    def test_kurznamen_bei_grosser_schrift(self):
        """Damit 44 px für jeden Link reichen, nimmt die Leiste bei großer Schrift die Kurznamen, wo es einen gibt (Containerabfrage in em, nicht nur bis 375 px)."""
        css = lesen("grundlage.css")
        self.assertIn("#nav{container-type:inline-size}", css)
        self.assertRegex(css, r"@container \(max-width:[\d.]+em\)\{#nav a:has\(\.nav-kurz:not\(:empty\)\) \.nav-lang\{display:none\}#nav \.nav-kurz\{display:inline\}\}")


class WortSpeicherort(unittest.TestCase):
    """K5: Der Hinweis zum Passwort spricht vom Speicherort, nicht von der Ablage."""

    def test_speicherort(self):
        """„Dateien am Speicherort“ statt „Dateien in der Ablage“."""
        js = lesen("darstellung.js")
        self.assertIn("Dateien am Speicherort", js)
        self.assertNotIn("Dateien in der Ablage", js)


class KarteAppPruefen(unittest.TestCase):
    """Runde 2.7: Karte „App prüfen“ unter Daten → Sicherung ruft POST /api/selbsttest und zeigt das Ergebnis."""

    def setUp(self):
        """Quelltext der Seite Sicherung laden."""
        self.js = lesen("seiten", "sicherung.js")

    def test_karte_und_knopf(self):
        """Karte mit Knopf „App prüfen“, der die Aktion appPruefen auslöst; die Aktion steht in AKTIONEN."""
        self.assertIn('kl("appPruefen")', self.js)
        self.assertIn(">App prüfen</button>", self.js)
        self.assertRegex(lesen("anlauf.js"), r"const AKTIONEN = \{[^}]*\bappPruefen\b")

    def test_ruft_selbsttest(self):
        """POST /selbsttest (Schreibzugriff mit Herkunftsprüfung, Phase 2), „Daten prüfen“ bleibt GET /pruefen."""
        self.assertIn('"POST", "/selbsttest", selbsttestHtml)', self.js)
        self.assertIn('"GET", "/pruefen", a => { pruefenStand = a; return pruefenListeHtml(a); })', self.js)
        self.assertIn('alsHtml(await api(methode, pfad, methode === "GET" ? undefined : {}))', self.js)

    def test_texte(self):
        """Alles richtig: „Alle Werte stimmen.“; sonst „x von n Werten stimmen“."""
        self.assertIn("Alle Werte stimmen.", self.js)
        self.assertIn("Werten stimmen", self.js)

    def test_werte_maskiert(self):
        """Name, erwartet und gerechnet kommen vom Dienst und laufen durch esc()."""
        for feld in ("name", "erwartet", "gerechnet"):
            self.assertRegex(self.js, rf"esc\([^)]*\b\w+\.{feld}\b")


if __name__ == "__main__":
    unittest.main()
