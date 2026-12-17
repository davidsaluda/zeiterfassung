# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design-Einheitlichkeit P2 (26.11.2026): Zeit-Seiten Übersicht, Tag, Woche, Monat und Suche nutzen die gemeinsamen Muster.

Knopfreihen als .knoepfe (nicht .schnell), Kartentitel als h2, Unterzeilen als wertZeile mit „zeile klein“, Suche-Treffer als Tageszeilen in einer Karte,
Einrichtung mit h2, Schrittzahl als Hinweis, Weiter zuerst und Zahlenfeldern mit − und +. Die HTML-Bauer laufen in Node (nur Anzeige, keine Datenbank)."""
import json
import os
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import node as seite_node  # noqa: E402
from test_ui_zeit import MIT_TAGBLATT, STUBS, node as zeit_node  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
P2_DATEIEN = ("seiten/start.js", "seiten/start.css", "seiten/tag.js", "seiten/woche.js", "seiten/woche.css", "seiten/monat.js", "seiten/monat.css",
              "seiten/suche.js", "seiten/suche.css")
TREFFER = [{"datum": "2026-11-17", "datum_text": "Di 17.11.2026", "art": "", "ho": "04:00", "dst": "04:00", "gesamt": "08:00", "notiz": "Team"},
           {"datum": "2026-10-05", "datum_text": "Mo 05.10.2026", "art": "urlaub", "ho": "", "dst": "", "gesamt": "", "notiz": ""}]


class KnopfreihenUndKlassen(unittest.TestCase):
    """Knopfreihen heißen überall .knoepfe; die Suche hat keine eigenen Treffer-Klassen mehr."""

    def test_keine_schnell_reihe(self):
        for datei in P2_DATEIEN:
            with self.subTest(datei=datei):
                self.assertNotIn('class="schnell', lesen(datei))

    def test_keine_treffer_klassen(self):
        """Das Feld „treffer“ der API bleibt; weg sind nur die eigenen Klassen der Trefferliste."""
        self.assertNotIn('class="treffer', lesen("seiten/suche.js"))
        self.assertNotIn(".treffer", lesen("seiten/suche.css"))

    def test_tag_knoepfe_mit_kennung(self):
        """Die Reihe unter dem Tag hat eine Kennung, über die die Rückgängig-Leiste sie findet."""
        self.assertIn('<div class="knoepfe" id="tag-knoepfe">', block(lesen("seiten/tag.js"), "async function seiteTag("))

    def test_monat_pdf_zuerst_und_hervorgehoben(self):
        """Monats-PDF steht seit D5 (Plan 09.12.2026) als Textknopf im Kopf der Karte der Zähler, nur wenn das Modul PDF an ist; am Handy bleibt
        in der Reihe nur der Monatsnachweis (U2)."""
        monat = lesen("seiten/monat.js")
        self.assertRegex(monat, r'<div class="karte-kopf"><h2 id="monat-zaehler-t">\$\{MONAT_ZAEHLER\}</h2>\$\{linkAn\(pdf\) \? `<a class="leise pdf keindruck" href="\$\{pdf\}">Monatsübersicht als PDF</a>`')
        self.assertNotIn('class="prim"${md("stempel")}', monat)
        self.assertIn("body[data-design=handy] .monat-schnell>:not(.nachweis){display:none}", lesen("seiten/monat.css"))


class Kartentitel(unittest.TestCase):
    """Jede Karte mit eigenem Inhalt hat genau einen h2-Titel; der Tag wiederholt das Datum aus dem Kopf nicht."""

    def test_monat_quote_karte_mit_titel(self):
        self.assertIn('<div class="links"><div class="card"><h2>Monatsübersicht</h2>${kopf}', lesen("seiten/monat.js"))
        self.assertIn("return quoteKopfHtml(", block(lesen("seiten/monat.js"), "function monatKopfHtml("))   # Kopf eigene Funktion, auch im Takt (Auftrag 14.12.2026)   # Ampel im Kopf (Plan 09.12.2026)

    def test_tag_titel_ohne_datum(self):
        seite = block(lesen("seiten/tag.js"), "async function seiteTag(")
        self.assertIn('istHeute ? "Heute" : TAG_WOCHENTAG[t.wt]', seite)
        self.assertNotIn("Heute, ", seite)

    def test_woche_hinweis_in_der_zeilenkarte(self):
        self.assertIn('<div class="card">${zeilen}<details class="auf woche-erklaerung"><summary>${WOCHE_ERKLAERUNG}</summary><p class="hinweis">', lesen("seiten/woche.js"))   # D19: einklappbar


@MIT_NODE
class WochenzielUnterzeile(unittest.TestCase):
    """Die Zeile „Ist von Soll“ unter dem Balken ist eine Wert-Zeile der Klasse „zeile klein“."""

    def test_unterzeile_klein(self):
        z = {"soll_min": 2400, "prozent": 50, "marke": 60, "ist": "20:00", "soll": "40:00", "soll_heute": "24:00"}
        html = zeit_node("bausteine/tagblatt.js", f"wochenzielHtml({json.dumps(z)}, true)", vorher=STUBS)
        self.assertIn('<div class="zeile klein"><span>20:00 von 40:00</span><b>50 %</b></div>', html)


@MIT_NODE
class SucheAlsTageszeilen(unittest.TestCase):
    """Treffer der Suche als Tageszeilen (wie Woche und Monat) in einer Karte mit Titel, je Monat eine Zwischenzeile; leer mit Symbol."""

    def ergebnis(self, e):
        """Rendert das Suchergebnis e in Node und liefert das HTML."""
        return seite_node("seiten/suche.js", f"sucheErgebnisHtml({json.dumps(e)})", vorher=MIT_TAGBLATT)

    def test_zeilen_in_einer_karte(self):
        html = self.ergebnis({"treffer": TREFFER, "anzahl": 2, "mehr": False})
        self.assertIn('<section class="card" aria-labelledby="s-zahl"><h2 id="s-zahl">2 Tage gefunden</h2>', html)
        self.assertEqual(html.count('class="tag '), 2)
        self.assertIn('data-d="2026-11-17"', html)
        self.assertIn('<span class="chip ho">HO 04:00</span><span class="chip ds">Büro 04:00</span>', html)
        self.assertIn('class="chip art a-urlaub"', html)
        self.assertLess(html.index("November 2026"), html.index("Oktober 2026"))   # Monat und Jahr bleiben sichtbar
        self.assertIn('<div class="kw"><span>November 2026</span></div>', html)

    def test_ein_tag(self):
        self.assertIn(">1 Tag gefunden</h2>", self.ergebnis({"treffer": TREFFER[:1], "anzahl": 1, "mehr": False}))

    def test_leer_mit_symbol(self):
        html = self.ergebnis({"treffer": [], "anzahl": 0, "mehr": False})
        self.assertIn('<div class="card leer">', html)
        self.assertIn("Keine Tage gefunden.", html)

    def test_unbekannte_art_ohne_chip(self):
        html = self.ergebnis({"treffer": [{**TREFFER[1], "art": "constructor"}], "anzahl": 1, "mehr": False})
        self.assertNotIn("a-constructor", html)

    def test_ort_als_segment(self):
        html = seite_node("seiten/suche.js", "seiteSuche()", vorher="const $ = () => null; const hashTeile = () => [\"suche\"];")
        self.assertIn('id="s-ort" role="group" aria-labelledby="s-ort-titel"', html)
        self.assertNotIn('<select id="s-ort"', html)

    def test_laden_klein(self):
        self.assertIn('<div class="lade klein" role="status"', block(lesen("seiten/suche.js"), "async function sucheStarten("))


VORHER_EINRICHTUNG = ("const BUNDESLAENDER = {BY: 'Bayern'}; KONFIG = {...KONFIG, bundesland: 'BY', wochenstunden: 38.5, arbeitstage: 'Mo,Di,Mi,Do,Fr', "
                      "urlaub_tage: 30}; const weg = () => 'Einstellungen';")
PROFILE = {"gewaehlt": "", "profile": [{"name": "A", "fest": True, "aktiv": True}, {"name": "B", "fest": True, "aktiv": True}]}


@MIT_NODE
class EinrichtungEinheitlich(unittest.TestCase):
    """Karte „Erster Start“: Titel als h2, Schrittzahl als Hinweis, Weiter vor Zurück, Zahlen mit − und + (stepper)."""

    def karte(self, schritt):
        """Rendert die Karte „Erster Start“ für den Schritt mit den Profilen und liefert das HTML."""
        aufruf = f"(EINRICHTUNG = {{schritt: {schritt}, pr: {json.dumps(PROFILE)}, werte: {{}}}}, einrichtungKarte())"
        return seite_node("seiten/start.js", aufruf, vorher=VORHER_EINRICHTUNG)

    def test_titel_und_schritt(self):
        html = self.karte(3)
        self.assertIn('aria-labelledby="ei-kopf"><h2 id="ei-kopf">Erster Start</h2><p class="hinweis">Schritt 3 von 6</p>', html)

    def test_zurueck_ueberspringen_weiter(self):
        """D36 (13.12.2026): Knopfordnung wie „Synchronisieren einrichten“: Zurück, Überspringen, dann der Hauptknopf (im Web rechts)."""
        html = self.karte(3)
        self.assertLess(html.index('data-klick="einrichtungZurueck"'), html.index('data-klick="einrichtungUeberspringen"'))
        self.assertLess(html.index('data-klick="einrichtungUeberspringen"'), html.index('data-klick="einrichtungWeiter"'))

    def test_zahlen_mit_stepper(self):
        """Wochenstunden mit Punkt (Zahlenfeld); Grenze und Urlaubstage ebenso über stepper()."""
        self.assertIn('<input id="ei-ws" type="number" value="38.5">', self.karte(3))
        self.assertIn('<input id="ei-grenze" type="number" value="80">', self.karte(4))
        self.assertIn('<input id="ei-ut" type="number" value="30">', self.karte(5))

    def test_arbeitstage_als_gruppe(self):
        self.assertIn('<div class="tage-wahl" id="ei-tage" role="group" aria-labelledby="ei-tage-titel">', self.karte(3))

    def test_fehler_der_vorlage_ueber_formfehler(self):
        self.assertIn('formFehler($("#ei-fehler"), e.message)', block(lesen("seiten/start.js"), "async function profilWaehlen("))


if __name__ == "__main__":
    unittest.main()
