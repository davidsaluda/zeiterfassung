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
from test_freizeit_2911 import FREIZEIT_STAND, SALDO_KLASSE, freizeit_antwort  # noqa: E402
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

    def test_jahr_summe_ohne_umbruch_vor_einheit(self):
        """Fund F8 (12.12.2026): „96:00 HO · 96:00 Büro“ bricht wie im Monat nie zwischen Zahl und Einheit (geschütztes Leerzeichen)."""
        self.assertIn("96:00\u00a0HO · 96:00\u00a0Büro<br>", jahr_seite())

    def test_krank(self):
        self.assertAbschnitte(node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort()}))

    def test_urlaub_beide_ansichten(self):
        for ansicht in ("einfach", "erweitert"):
            self.assertAbschnitte(urlaub_seite(ansicht))

    def test_sondertage(self):
        html = node("seiten/sondertage.js", "seiteSondertage()", {"GET /urlaub/2026": urlaub_antwort(), "GET /freizeit/verlauf": freizeit_antwort()}, vorher=SALDO_KLASSE + "\n" + FREIZEIT_STAND)
        self.assertAbschnitte(html)
        self.assertIn('<div class="gitter paar">', html)

    def test_steuer(self):
        html = node_auswertung("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": STEUER})
        self.assertAbschnitte(html)

    def test_gitter_immer_paar(self):
        for s in P3_SEITEN:
            self.assertNotRegex(webtext.lesen(f"seiten/{s}.js"), r'class="gitter"', s)


class GitterCss(unittest.TestCase):
    """Fund D19: Karten-Gitter im Web nutzen den Karten-Abstand als Token, die letzte Karte einer ungeraden Reihe füllt ihre Reihe."""

    def setUp(self):
        """Liest das gemeinsame Stylesheet."""
        self.css = webtext.lesen("grundlage.css")

    def test_spaltenluecke_als_token(self):
        self.assertIn("body[data-design=web] .gitter{display:grid;grid-template-columns:repeat(2,1fr);gap:0 var(--karte-luecke);", self.css)

    def test_letzte_ungerade_karte_volle_breite(self):
        self.assertIn("body[data-design=web] .gitter.paar>.card:last-child:nth-child(odd){grid-column:1/-1}", self.css)
        self.assertNotIn(".gitter.paar>.card:only-child", self.css)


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
    """Krank: Kennzahlen als Name/Wert-Zeilen in einer Karte statt eigener Kacheln."""

    def test_krank_wertzeilen(self):
        """N11 (Auftrag 12.12.2026): Kennzahlen als Name/Wert-Zeilen (wertZeile) wie die Karte Erholungsurlaub, kein Raster."""
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(kranktage=4, krank_start=1, attest=2, ohne_attest=2, im_dienst=1)})
        self.assertNotIn("krank-kacheln", html)
        self.assertNotIn('class="raster"', html)
        for zahl, text in (("4", "Kranktage"), ("1", "aus Startwerten"), ("2", "mit Attest"), ("2", "ohne Attest"), ("1", "Krank im Dienst <small>(kein Kranktag)</small>")):
            self.assertIn(f'<div class="zeile gr"><span>{text}</span><b>{zahl}</b></div>', html)

    def test_krank_css_ohne_kacheln(self):
        self.assertNotIn("krank-kacheln", webtext.lesen("seiten/krank.css"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class WertZeilen(unittest.TestCase):
    """Name/Wert-Zeilen über wertZeile im Standard „zeile gr“; eine Farbregel für Rest und Verfügbar."""

    def test_steuer_leitzahl_neutral(self):
        """D21: Quote und Erholungsurlaub der Seite Steuer haben keinen Ampelstatus, die Leitzahl steht neutral statt immer grün."""
        html = node_auswertung("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": STEUER})
        self.assertIn('<div class="spiel-kern neutral"><span>HO-Quote im Jahr</span>', html)
        self.assertNotIn('<div class="spiel-kern">', html)
        css = webtext.lesen("grundlage.css")
        self.assertIn(".spiel-kern.neutral{background:linear-gradient(var(--frei),var(--frei))var(--card-fest)}.spiel-kern.neutral>b{color:var(--tx)}", css)

    def test_steuer_standard(self):
        html = node_auswertung("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": STEUER})
        self.assertIn('<div class="zeile gr"><span>HO-Stunden</span>', html)
        self.assertNotIn('<div class="zeile"><span>HO-Stunden</span>', html)

    def test_urlaub_erweitert_mit_wertzeile(self):
        html = urlaub_seite("erweitert")
        self.assertIn('<div class="zeile gr"><span>Verbraucht</span><b>10</b></div>', html)
        self.assertIn('<div class="zeile gr" data-modul="gleittage"><span><span class="bez">Gleittage verbraucht<small>höchstens 2 pro Jahr</small></span></span><b>1 von 2</b></div>', html)

    def test_urlaub_erweitert_erklaerung_als_unterzeile(self):
        """Etiketten bleiben kurz; die Erklärung steht als Unterzeile (.bez small), nicht in Klammern im Etikett (Fund D18, 12.12.2026)."""
        html = urlaub_seite("erweitert", familientage_aktiv=True, familientage=2, familientage_max=10, behalten_moeglich=True, frist="2026-03-31")
        self.assertIn('<span class="bez">Resturlaub<small>Anspruch + Übertrag − Verbraucht</small></span>', html)
        self.assertIn('<span class="bez">Resturlaub 2025 behalten<small>kein Verfall am 31.03., zum Beispiel ohne Hinweis des Arbeitgebers</small></span>', html)
        self.assertIn('<span class="bez">Familientage nutzen<small>10 % der Arbeitszeit gegen zusätzliche Familientage getauscht, separat beantragt</small></span>', html)
        self.assertIn('<span>Verbraucht</span><b>2 von 10</b>', html)
        karten = "".join(re.findall(r'<section class="card[^"]*" aria-labelledby="ur-(?:erh|fam)-t".*?</section>', html, re.S))
        self.assertNotIn("genommen", re.sub(r"<small>.*?</small>", "", karten))
        self.assertNotIn("<small>(", karten)

    def test_urlaub_erweitert_frist_vorbei_in_unterzeile(self):
        html = urlaub_seite("erweitert", frist="2026-03-31", frist_offen=2, frist_vorbei=True, frist_verfallen=2)
        self.assertIn('<span class="bez">Resturlaub<small>Anspruch + Übertrag − Verbraucht − nach der Frist weggefallen</small></span>', html)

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

        Einzige Ausnahme ohne Bedienelement: der Brückentag-Vorschlag ohne Urlaubsplanung, die Textfassung des Knopfs daneben."""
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


class UnterschriftLetzteZeile(unittest.TestCase):
    """Fund D26 (12.12.2026): In der Karte „Unterschrift“ folgt der Zeile „Zweite Unterschrift“ immer das leere Fehlerfeld. Sie war darum nie
    :last-child und trug eine Trennlinie direkt über dem Kartenrand; die letzte Listenzeile steht ohne Linie (Katalog Listenzeile)."""

    def karte(self, zweite: str) -> str:
        """HTML der Karte Unterschrift mit Schalter „Zweite Unterschrift“ aus ("") oder an ("1")."""
        return node_auswertung("seiten/monatsnachweis.js", f"nachweisUnterschriftKarte({{zweite: '{zweite}'}})")

    def test_fehlerfeld_folgt_der_zeile(self):
        """Voraussetzung der Stilregel: ohne zweite Unterschrift steht das leere Fehlerfeld direkt hinter der Zeile, mit ihr das Namensfeld."""
        self.assertRegex(self.karte(""), r'id="mn-u-zweite"[^>]*></div>\s*<div id="mn-u-fehler"></div></section>')
        self.assertNotRegex(self.karte("1"), r'id="mn-u-zweite"[^>]*></div>\s*<div id="mn-u-fehler">')

    def test_zeile_vor_leerem_fehlerfeld_ohne_linie(self):
        """Die Zeile vor dem leeren, letzten Fehlerfeld steht ohne Trennlinie; mit Meldung oder Namensfeld bleibt sie."""
        css = re.sub(r"\s+", "", webtext.ohne_kommentare(webtext.lesen("seiten/monatsnachweis.css")))
        self.assertIn(".zeile:has(+#mn-u-fehler:empty:last-child){border-bottom:0}", css)


if __name__ == "__main__":
    unittest.main()
