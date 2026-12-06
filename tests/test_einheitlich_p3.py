# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design-Einheitlichkeit Paket P3 (26.11.2026): Jahres-Seiten, Export, Spielraum und Monatsnachweis nutzen die gemeinsamen Bausteine.

Geprüft werden die Muster aus dem Katalog: Tabelle mit Kopf (tabelleHtml), Karten als Abschnitt mit Titel (karteMitTitel), Kennzahl-Felder
im Raster, Wert-Zeilen im Standard „zeile gr“, Knopfreihen „knoepfe“, Karten-Paare „gitter paar“ und Schalter als Zeile. Die Seiten laufen in
Node mit erfundenen Antworten der API (nur Anzeige, keine Datenbank)."""
import os
import re
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER, jahr_antwort, krank_antwort, node, urlaub_antwort  # noqa: E402
from test_freizeit_2911 import SALDO_KLASSE, freizeit_antwort  # noqa: E402
from test_ui_auswertung import STEUER, nachweis_api  # noqa: E402
from test_ui_auswertung import node as node_auswertung  # noqa: E402

FORMATE = webtext.lesen("bausteine/formate.js")
VERLAUF = {"jahr": 2026, "punkte": [{"datum": "2026-01-04", "saldo_min": 30}], "plus_min": 600, "minus_min": 600}
P3_SEITEN = ("jahr", "krank", "urlaub", "steuer", "sondertage", "export", "monatsnachweis", "horest")


def tabellen(html: str) -> list:
    """Alle Tabellen des HTML."""
    return re.findall(r"<table.*?</table>", html, re.S)


def jahr_seite(konfig=None) -> str:
    """HTML der Seite Jahr mit Format-Knöpfen, ohne den Gleitzeit-Verlauf (Baustein außerhalb dieses Pakets, bausteine/gleitzeit_verlauf.js)."""
    return node("seiten/jahr.js", "seiteJahr()", {"GET /jahr/2026": jahr_antwort(krank=3), "GET /gleitzeit/verlauf/2026": VERLAUF},
                konfig, ZEIT_HELFER + webtext.lesen("bausteine/gleitzeit_verlauf.js") + FORMATE).split('<div class="card" data-modul="gleitzeit"')[0]


def urlaub_seite(ansicht: str, **mehr) -> str:
    """HTML der Urlaubskarten in der Ansicht einfach oder erweitert."""
    return node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(**mehr)}, vorher=f"speicher.l = () => '{ansicht}';")


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Tabelle(unittest.TestCase):
    """Jede Tabelle hat einen Kopf mit th scope="col" in einer .tbl-Hülle (ein Baustein tabelleHtml)."""

    def test_baustein(self):
        html = node("seiten/jahr.js", "tabelleHtml(['A', ['B', ' class=\"t\"']], '<tr><td>1</td></tr>', {klasse: 'x', label: 'L', huelle: 'h', nach: '<p>n</p>'})")
        self.assertEqual(html, '<div class="tbl h"><table class="x" aria-label="L"><thead><tr><th scope="col">A</th><th scope="col" class="t">B</th></tr></thead>'
                               '<tbody><tr><td>1</td></tr></tbody></table><p>n</p></div>')

    def assertKopf(self, html: str):
        """Jede Tabelle im HTML hat thead und nur th mit scope."""
        self.assertTrue(tabellen(html))
        for t in tabellen(html):
            self.assertIn("<thead>", t)
            self.assertEqual(len(re.findall(r"<th[ >]", t)), t.count('<th scope="col"'), t[:120])

    def test_jahr(self):
        html = jahr_seite()
        self.assertKopf(html)
        self.assertIn('<div class="tbl jahr-tbl"><table class="jahr-tab" aria-label="Monate 2026">', html)
        self.assertIn('<th scope="col" class="t">T <br>HO</th>', html)

    def test_urlaub_verlauf(self):
        html = urlaub_seite("erweitert", verlauf=[{"monat": "Januar", "genommen": 2, "angespart": 0, "gleittage": 1, "rest_nach": 32}])
        self.assertKopf(html)
        self.assertIn('<th scope="col" data-modul="angespart">Angespart</th>', html)
        self.assertIn("<td>Jan</td><td>2</td>", html)

    def test_export_und_nachweis_ohne_eigene_tabelle(self):
        for seite in ("seiten/export.js", "seiten/monatsnachweis.js", "seiten/jahr.js", "seiten/urlaub.js"):
            js = webtext.lesen(seite)
            self.assertNotIn("<table", js, seite)
            self.assertNotIn("function exportTabelle", js, seite)
            self.assertIn("tabelleHtml(", js, seite)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Karten(unittest.TestCase):
    """Karten mit Titel sind Abschnitte mit aria-labelledby; Karten-Paare heißen „gitter paar“."""

    def assertAbschnitte(self, html: str):
        """Jede Karte mit h2 ist eine section, deren aria-labelledby auf ihr h2 zeigt; Kennungen eindeutig."""
        self.assertNotRegex(html, r'<div class="card[^"]*"[^>]*><h2')
        ids = re.findall(r'<section class="card[^"]*" aria-labelledby="([\w-]+)"', html)
        self.assertTrue(ids)
        self.assertEqual(len(ids), len(set(ids)), ids)
        for i in ids:
            self.assertIn(f'<h2 id="{i}"', html)

    def test_jahr(self):
        html = jahr_seite()
        self.assertAbschnitte(html)
        self.assertIn(">Monate 2026</h2>", html)

    def test_krank(self):
        self.assertAbschnitte(node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort()}))

    def test_urlaub_beide_ansichten(self):
        for ansicht in ("einfach", "erweitert"):
            self.assertAbschnitte(urlaub_seite(ansicht))

    def test_sondertage(self):
        html = node("seiten/sondertage.js", "seiteSondertage()", {"GET /urlaub/2026": urlaub_antwort(), "GET /freizeit/verlauf": freizeit_antwort()}, vorher=SALDO_KLASSE)
        self.assertAbschnitte(html)
        self.assertIn('<div class="gitter paar">', html)

    def test_steuer(self):
        html = node_auswertung("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": STEUER})
        self.assertAbschnitte(html)

    def test_gitter_immer_paar(self):
        for s in P3_SEITEN:
            self.assertNotRegex(webtext.lesen(f"seiten/{s}.js"), r'class="gitter"', s)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Titel(unittest.TestCase):
    """Jahr-im-Titel-Regel: Karten mit Werten eines Jahres nennen das Jahr im Titel, ohne Zähler in Klammern."""

    def test_krank(self):
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort()})
        self.assertIn(">Kranktage 2026</h2>", html)
        self.assertIn(">Krankheitsphasen 2026</h2>", html)

    def test_steuer_ohne_zaehler(self):
        zeitraum = [{"von": "09.03.2026", "bis": "10.03.2026", "tage": 2, "hinweis": ""}]       # ohne Zeitraum keine Karte (Auftrag 29.11.2026)
        html = node_auswertung("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": {**STEUER, "krank_zeitraeume": zeitraum, "elternzeit_zeitraeume": zeitraum}})
        self.assertIn(">Kranktage 2026</h2>", html)
        self.assertIn(">Elternzeit 2026</h2>", html)
        self.assertNotRegex(html, r"</?h2[^>]*>[^<]*\(\d+\)</h2>")


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Kennzahlen(unittest.TestCase):
    """Krank: Kennzahlen als Raster in einer Karte statt eigener Kacheln."""

    def test_krank_raster(self):
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(kranktage=4, krank_start=1, attest=2, ohne_attest=2, im_dienst=1)})
        self.assertNotIn("krank-kacheln", html)
        raster = re.search(r'<div class="raster">(.*?)</div></section>', html, re.S)[1]
        for zahl, text in (("4", "Kranktage"), ("1", "aus Startwerten"), ("2", "mit Attest"), ("2", "ohne Attest"), ("1", "Krank im Dienst")):
            self.assertIn(f"<b>{zahl}</b><span>{text}</span>", raster)

    def test_krank_css_ohne_kacheln(self):
        self.assertNotIn("krank-kacheln", webtext.lesen("seiten/krank.css"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class WertZeilen(unittest.TestCase):
    """Name/Wert-Zeilen über wertZeile im Standard „zeile gr“; eine Farbregel für Rest und Verfügbar."""

    def test_steuer_standard(self):
        html = node_auswertung("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": STEUER})
        self.assertIn('<div class="zeile gr"><span>HO-Stunden</span>', html)
        self.assertNotIn('<div class="zeile"><span>HO-Stunden</span>', html)

    def test_urlaub_erweitert_mit_wertzeile(self):
        html = urlaub_seite("erweitert")
        self.assertIn('<div class="zeile gr"><span>genommen</span><b>10</b></div>', html)
        self.assertIn('<div class="zeile gr" data-modul="gleittage"><span>Gleittage genommen (höchstens 2 pro Jahr)</span><b>1 von 2</b></div>', html)

    def test_rest_farbe_einheitlich(self):
        """Rest im Minus rot, sonst ohne Farbe, in beiden Ansichten gleich."""
        for ansicht in ("einfach", "erweitert"):
            plus, minus = urlaub_seite(ansicht), urlaub_seite(ansicht, rest=-2, genommen=36)
            self.assertNotIn("saldo plus", plus, ansicht)
            self.assertIn('<b class="rot">-2</b>', minus.replace("−", "-"), ansicht)

    def test_wertzeile_mit_attributen(self):
        html = node("seiten/jahr.js", "wertZeile('N', 'W', '', 'zeile gr', '', md('x'))")
        self.assertEqual(html, '<div class="zeile gr" data-modul="x"><span>N</span><b>W</b></div>')

    def test_urlaub_ohne_hand_zeilen(self):
        """In urlaub.js bleibt Hand-HTML mit „zeile“ nur, wo die Zeile einen Knopf, Stepper oder Schalter trägt.

        Einzige Ausnahme ohne Bedienelement: der Brückentag-Vorschlag ohne Urlaubsplanung oder schon eingetragen, die Textfassung des Knopfs daneben."""
        js = webtext.lesen("seiten/urlaub.js")
        ausnahme = '<div class="zeile bruecke">${inhalt}</div>'
        for stueck in re.findall(r'class="zeile[^"]*".*?</div>', js.replace(ausnahme, ""), re.S):
            self.assertRegex(stueck, r"<button|stepper\(|type=\"checkbox\"", stueck[:80])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Knoepfe(unittest.TestCase):
    """Knopfreihen „knoepfe“, Jahres-PDF primär über exportKnoepfe."""

    def test_jahres_pdf_primaer(self):
        html = jahr_seite()
        self.assertIn('<div class="knoepfe"><a class="btn prim" href="api/jahr/2026.pdf" aria-label="Jahresrückblick 2026: Jahres-PDF">Jahres-PDF</a></div>', html)
        self.assertNotIn("api/jahr/2026.pdf", jahr_seite({"module_aus": ["ex_pdf"]}))

    def test_kein_schnell_mehr(self):
        for datei in ["grundlage.js"] + [f"seiten/{s}.js" for s in P3_SEITEN]:
            self.assertNotIn('class="schnell', webtext.lesen(datei), datei)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Formulare(unittest.TestCase):
    """Labels mit for, Schalter als Zeile (Text links, Haken rechts) statt label um die Zeile."""

    def test_konto_labels(self):
        html = urlaub_seite("erweitert")
        self.assertIn('<label for="k-jahr">Herkunftsjahr</label>', html)
        self.assertIn('<label for="k-tage">Tage (max. 15)</label>', html)

    def test_nachweis_schalter_als_zeile(self):
        html = node_auswertung("seiten/monatsnachweis.js", "seiteMonatsnachweis()", nachweis_api(), hash_="#/monatsnachweis")
        self.assertNotIn('<label class="zeile"', html)
        self.assertIn('<div class="zeile"><span><span id="mn-zeiten-n">mit Beginn und Ende</span>', html)
        self.assertIn('<div class="zeile"><span><span id="mn-u-zweite-n">Zweite Unterschrift</span>', html)

    def test_alle_labels_mit_for(self):
        for s in P3_SEITEN:
            self.assertNotRegex(webtext.lesen(f"seiten/{s}.js"), r"<label>", s)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class NachweisKopf(unittest.TestCase):
    """Monatsnachweis: Monat wählen mit dem Kopf ‹ Titel Kalender Heute › wie Tag, Woche und Monat (kopfHtml) statt mit einer Auswahlliste."""

    def seite(self, hash_="#/monatsnachweis") -> str:
        """HTML des Monatsnachweises zur Adresse."""
        return node_auswertung("seiten/monatsnachweis.js", "seiteMonatsnachweis()", nachweis_api(), hash_=hash_)

    def test_kopf_statt_auswahl(self):
        html = self.seite()
        self.assertIn('<div class="kopf">', html)
        self.assertIn("<h2>November 2026</h2>", html)
        self.assertNotIn('id="mn-monat"', html)
        self.assertNotIn("<option value=\"2026-", html)

    def test_blaettern_zum_nachbarmonat(self):
        html = self.seite()
        self.assertIn('data-klick="nachweisMonatWaehlen" data-arg="[&quot;2026-10&quot;]" aria-label="Vorheriger Monat"', html)
        self.assertIn('data-klick="nachweisMonatWaehlen" data-arg="[&quot;2026-12&quot;]" aria-label="Nächster Monat"', html)
        self.assertIn('data-klick="nachweisHeute"', html)
        self.assertIn('data-wechsel="nachweisMonatWaehlen"', html)

    def test_jahreswechsel(self):
        """Januar blättert zurück in den Dezember des Vorjahres, Dezember vor in den Januar des Folgejahres."""
        aufruf = "[nachweisNachbar(2026, 1, -1), nachweisNachbar(2026, 12, 1), nachweisNachbar(2028, 2, 1)]"
        self.assertEqual(node_auswertung("seiten/monatsnachweis.js", aufruf), ["2025-12", "2027-01", "2028-03"])

    def test_monat_waehlen_nimmt_datum_und_monat(self):
        """Das Datumsfeld des Kopfs liefert JJJJ-MM-TT, das Blättern JJJJ-MM: beide öffnen denselben Monat."""
        aufruf = "[(nachweisMonatWaehlen('2026-02-29'), location.hash), (nachweisMonatWaehlen('2025-12'), location.hash)]"
        self.assertEqual(node_auswertung("seiten/monatsnachweis.js", aufruf), ["#/monatsnachweis/2026/2", "#/monatsnachweis/2025/12"])

    def test_aktion_bekannt(self):
        self.assertRegex(webtext.lesen("anlauf.js"), r"const AKTIONEN = \{[^}]*\bnachweisMonatWaehlen\b")


if __name__ == "__main__":
    unittest.main()
