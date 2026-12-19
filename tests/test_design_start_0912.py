# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design des Live-Stands und der Quote (Plan 09.12.2026, design.md D1, D2, D3, D16, D23; Skizzen vom Entwickler freigegeben): Quote-Ampel und Ring je
Zeitraum als eine Karte mit Umstellung der gemerkten Kachelwahl, Ring in Ampelfarbe mit Grenzmarke außerhalb der Bahn, Hauptkarte Heute, Kennzahlen-
und Kontenreihe, zwei Stufen Kartentitel, Ring wächst mit der Schrift. Logik in Node, Stile als Ausschnitte."""
import json
import math
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
STANDARD = ["tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "quotekarte_monat", "quotekarte_jahr", "urlaub", "krank", "freizeit"]


def lesen_alt(gemerkt, **kw):
    """uebersichtLesen() mit gemerktem Wert (Python-Objekt) in Node; kw wie test_uebersicht_anordnen.node (module_aus, ho_modus)."""
    from test_uebersicht_anordnen import node
    return node("uebersichtLesen()", json.dumps(gemerkt), **kw)["r"]


@MIT_NODE
class KachelwahlUmstellen(unittest.TestCase):
    """D2: Ampel und Ring je Zeitraum sind eine Kachel (quotekarte_monat, quotekarte_jahr). Gemerkte Wahl alter Geräte bleibt gültig: Platz der
    ersten der beiden alten Kacheln, ausgeblendet nur, wenn beide Teile aus waren (sonst ginge ein sichtbarer Teil verloren)."""

    def test_standardfolge(self):
        from test_uebersicht_anordnen import node
        self.assertEqual(node("uebersichtLesen()")["r"], {"folge": STANDARD, "aus": []})

    def test_alte_folge_nimmt_platz_der_ersten(self):
        alt = {"folge": ["krank", "jahr", "quote_jahr", "tag", "quote_monat", "monat"], "aus": []}
        self.assertEqual(lesen_alt(alt)["folge"][:4], ["krank", "quotekarte_jahr", "tag", "quotekarte_monat"])

    def test_nur_ring_aus_karte_bleibt(self):
        self.assertEqual(lesen_alt({"folge": [], "aus": ["monat"]})["aus"], [])

    def test_nur_ampel_aus_karte_bleibt(self):
        self.assertEqual(lesen_alt({"folge": [], "aus": ["quote_jahr"]})["aus"], [])

    def test_beide_aus_karte_aus(self):
        r = lesen_alt({"folge": [], "aus": ["quote_monat", "monat", "woche"]})
        self.assertEqual(sorted(r["aus"]), ["quotekarte_monat", "woche"])

    def test_uralte_quote_und_ring_aus(self):
        """„quote“ (bis 29.11.2026 eine Ampel für beide Zeiträume) aus und beide Ringe aus: beide Karten aus."""
        self.assertEqual(sorted(lesen_alt({"folge": ["quote", "monat", "jahr"], "aus": ["quote", "monat", "jahr"]})["aus"]),
                         ["quotekarte_jahr", "quotekarte_monat"])

    def test_uralte_quote_in_der_folge(self):
        r = lesen_alt({"folge": ["tag", "quote", "monat", "jahr"], "aus": []})["folge"]
        self.assertEqual(r[:3], ["tag", "quotekarte_monat", "quotekarte_jahr"])
        self.assertEqual(sorted(r), sorted(STANDARD))

    def test_ohne_grenze_ring_aus_bleibt_aus(self):
        """Ohne Grenze gab es keine Ampel: Wer den Ring ausgeblendet hatte, hat die ganze Karte ausgeblendet."""
        self.assertEqual(lesen_alt({"folge": [], "aus": ["monat"]}, ho_modus="ohne")["aus"], ["quotekarte_monat"])

    def test_neue_wahl_bleibt(self):
        self.assertEqual(lesen_alt({"folge": STANDARD[::-1], "aus": ["quotekarte_jahr"]}), {"folge": STANDARD[::-1], "aus": ["quotekarte_jahr"]})

    def test_namen_in_der_liste(self):
        from test_uebersicht_anordnen import node
        namen = dict(node("uebersichtListe().map(k => [k.id, k.name])")["r"])
        self.assertEqual((namen["quotekarte_monat"], namen["quotekarte_jahr"]), ("Quote Monat", "Quote Jahr"))
        for alt in ("quote_monat", "monat", "quote_jahr", "jahr"):
            self.assertNotIn(alt, namen)

    def test_karte_ohne_grenze_und_ohne_zwei_orte_fehlt(self):
        from test_uebersicht_anordnen import node
        self.assertIn("quotekarte_monat", node("uebersichtListe().map(k => k.id)", ho_modus="ohne")["r"])
        self.assertNotIn("quotekarte_monat", node("uebersichtListe().map(k => k.id)", ho_modus="nur")["r"])

    def test_ausgeblendete_karte_zaehlt_hinweis_in_zu_tun(self):
        qa = {"stufe": "gelb", "jahr": {"stufe": "rot"}}
        prog = "\n".join([lesen("bausteine/quote_ampel.js").replace('"use strict";', ""), next(z for z in lesen("bausteine/bereiche.js").splitlines() if z.startswith("const ampelnWarnend =")),
                          "const esc = t => String(t); const heute = new Date(); const mitGrenze = () => true; const kachel = () => '';",
                          f"console.log(JSON.stringify([ampelnWarnend({json.dumps(qa)}, []), ampelnWarnend({json.dumps(qa)}, ['quotekarte_jahr'])]));"])
        self.assertEqual(node_json(prog), [["monat", "jahr"], ["monat"]])


def ring_html(grenze: int, q: float = 0.5) -> str:
    """HTML von ring() aus darstellung.js in Node (mit Grenze)."""
    prog = "\n".join(["const KONFIG = {ho_grenze: 80}; const mitGrenze = () => true;", block(lesen("darstellung.js"), "function ring("),
                      f"console.log(JSON.stringify(ring({q}, '50,00 %', false, {grenze})));"])
    return node_json(prog)


@MIT_NODE
class RingGrenzmarke(unittest.TestCase):
    """D3: Grenzmarke als Dreieck außerhalb der Bahn, ganz im Quadrat des Rings (nie in der Zahl, nie über den Kartenrand), mit der Zahl der
    Grenze daneben (Sichtung 10.12.2026)."""

    def punkte(self, html):
        """Ecken des Dreiecks als (x, y) in Einheiten der Zeichnung."""
        roh = re.search(r'<polygon points="([^"]+)"', html)[1]
        return [tuple(map(float, p.split(","))) for p in roh.split()]

    def test_dreieck_ausserhalb_der_bahn_und_im_quadrat(self):
        html = ring_html(80)
        r, breite = float(re.search(r'class="bahn" cx="64" cy="64" r="([\d.]+)"', html)[1]), 10
        for grenze in range(50, 101, 5):
            with self.subTest(grenze=grenze):
                for x, y in self.punkte(ring_html(grenze)):
                    self.assertGreater(math.hypot(x - 64, y - 64), r + breite / 2)
                    self.assertTrue(0 <= x <= 128 and 0 <= y <= 128, (x, y))

    def test_zahl_an_der_marke_und_fuer_den_screenreader(self):
        """Sichtung 10.12.2026: die Zahl der Grenze steht wieder an der Marke (Bedeutung nicht nur über die Form, WCAG 1.4.1), im Quadrat
        und außerhalb der Bahn; der Screenreader liest sie im Satz (die Zeichnung ist aria-hidden)."""
        for grenze in range(50, 101, 5):
            with self.subTest(grenze=grenze):
                html = ring_html(grenze)
                text = re.search(r'<polygon [^>]*/><text x="([\d.]+)" y="([\d.]+)" text-anchor="(start|middle|end)"(?: dominant-baseline="text-(?:before|after)-edge")?>(\d+) %</text>', html)
                self.assertTrue(text and text[4] == str(grenze), html)
                x, y = float(text[1]), float(text[2])
                self.assertTrue(0 <= x <= 128 and 0 <= y <= 128, (x, y))
                self.assertGreater(math.hypot(x - 64, y - 64), 53)
                self.assertIn(f'<span class="sr">, Grenze {grenze} %</span>', html)


class RingZahlWaechstNachInnen(unittest.TestCase):
    """N17 c (Bild der Gruppe Übersicht 13.12.2026): Bei Schrift 200 % (Text-Zoom des Geräts vergrößert auch die Zahl der Zeichnung) ragte „80 %“ oben über
    das Quadrat an den Kartenrand. Die Zahl liegt darum mit ihrem ganzen Schriftkasten an der Kante des Quadrats, an der sie steht, und wächst nur nach
    innen: oben dominant-baseline „text-before-edge“ an y nahe 0, unten „text-after-edge“ an y nahe 128; seitlich am Rand ausgerichtet (text-anchor)."""

    def test_waechst_nach_innen(self):
        for grenze in range(50, 101, 5):
            with self.subTest(grenze=grenze):
                html = ring_html(grenze)
                x, y, anker, kante = re.search(r'<text x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)" dominant-baseline="([\w-]+)">', html).groups()
                x, y = float(x), float(y)
                self.assertEqual(anker, "start" if x < 64 else "end")
                self.assertEqual(kante, "text-before-edge" if y < 64 else "text-after-edge")
                self.assertTrue(y <= 2 or y >= 126, y)


class RingStil(unittest.TestCase):
    """D3/D16: Ring in Ampelfarbe (auch Gelb), Übergang über --dauer-3, Größe in em (wächst mit der Schrift) über Token."""

    @classmethod
    def setUpClass(cls):
        """Liest grundlage.css ohne Leerraum."""
        cls.css = "".join(lesen("grundlage.css").split())

    def test_ampelfarbe_je_stufe(self):
        for stufe, farbe in (("gruen", "--ok"), ("gelb", "--gelb"), ("rot", "--rot")):
            self.assertIn(f".hero:has(.quote-ampel.ampel-{stufe}).ring.fort{{stroke:var({farbe})}}", self.css)

    def test_uebergang_ueber_token(self):
        self.assertIn("transition:stroke-dasharrayvar(--dauer-3)var(--kurve),strokevar(--dauer-3)var(--kurve)", self.css)
        self.assertNotIn("transition:stroke-dasharray.5s", self.css)

    def test_groesse_waechst_mit_der_schrift(self):
        self.assertIn(".ring{--ring:128;position:relative;font-size:var(--schrift-4);width:round(up,calc(var(--ring)/var(--ring-basis)*1em),1px)", self.css)
        basis = re.search(r"--ring-basis:(\d+);", self.css).group(1)   # Teiler = Zahl von --schrift-4 (die Skala bleibt in px, test_design)
        self.assertIn(f"--schrift-4:{basis}px;", self.css)
        self.assertNotIn("calc(var(--ring)/14", self.css)
        self.assertNotRegex(self.css, r"\.ring(svg)?\{[^}]*width:\d+px")
        self.assertNotRegex(self.css, r"\.ring,body\[data-design=web\]\.ringsvg\{width:\d+px")

    def test_quote_ampel_abstaende_ueber_token(self):
        css = re.sub(r"\s+", "", lesen("bausteine/quote_ampel.css"))
        regel = re.search(r"\.hero\.quote-ampel\{([^}]*)\}", css).group(1)
        self.assertNotRegex(regel, r"\d+px")

    def test_ring_zahl_als_token(self):
        """Größe der Zahl im Ring je Design als Token --schrift-ring (Stufe der Skala) in den Design-Blöcken (Merge mit D25: kein neues Web/Handy-Paar)."""
        css = re.sub(r"\s+", "", lesen("grundlage.css"))
        self.assertRegex(css, r"body\[data-design=web\]\{[^}]*--schrift-ring:var\(--schrift-10\)")
        self.assertRegex(css, r"body\[data-design=handy\]\{[^}]*--schrift-ring:var\(--schrift-7\)")
        self.assertRegex(css, r"\.ring\.mitteb\{font-size:var\(--schrift-ring")
        self.assertNotIn("body[data-design=handy].ring.mitteb{", css)

    def test_kommentar_gleitzeit_bild_an_seiner_regel(self):
        css = lesen("seiten/start.css")
        self.assertNotRegex(css, r"\.k-balken>i\{[^}]*\}[^\n]*Bild der Kachel Gleitzeit")
        self.assertRegex(css, r"\.gz-verlauf\{[^}]*\}[^\n]*Bild der Kachel Gleitzeit")


class QuoteKarte(unittest.TestCase):
    """D2: Ampel und Ring je Zeitraum in einer Karte (Ring links, Ampel-Wort, Satz, Zahlen) auf Live-Stand, Monat und Jahr."""

    def test_uebersicht_baut_die_karten(self):
        start = lesen("seiten/start.js")
        self.assertNotIn("quoteKachel", start + lesen("bausteine/quote_ampel.js"))
        for art in ("monat", "jahr"):
            zeile = re.search(rf"\n    quotekarte_{art}: [^\n]*(\n      [^\n]*)*", start)[0]
            self.assertIn(f"...qd.{art}", zeile)                                  # Inhalt aus startQuoteDaten, auch für den Takt (Auftrag 14.12.2026)
            self.assertIn(f'quoteKarte("{art}", ', zeile)
            self.assertIn(f'quoteAmpelHtml(qa, "{art}")', block(start, "function startQuoteDaten("))
        self.assertIn('class="card kachel klickbar quote q-${art}">${quoteKopfHtml(', block(start, "function quoteKarte("))

    def test_monat_und_jahr_ampel_im_kopf(self):
        self.assertIn("quoteKopfHtml(s.quote, t.quote, quoteFarbe(qa, \"monat\", rot) === \"rot\", `<b>${esc(m.name)}</b>${quoteAmpelHtml(qa)}`", lesen("seiten/monat.js"))
        self.assertIn("`<b>${j.jahr} gesamt</b>${quoteAmpelHtml(qa, \"jahr\")}`", lesen("seiten/jahr.js"))


def reihe(gemerkt=None) -> str:
    """uebersichtReihe mit Platzhaltern <id> je Kachel in Node."""
    from test_uebersicht_anordnen import node, TEILE
    return node(f"uebersichtReihe({TEILE}, uebersichtLesen())", None if gemerkt is None else json.dumps(gemerkt))["r"]


def css_start() -> str:
    """start.css ohne Leerraum."""
    return "".join(lesen("seiten/start.css").split())


@MIT_NODE
class Gruppen(unittest.TestCase):
    """D1: benachbarte Kacheln einer Gruppe stehen in einer Hülle: Kennzahlen (Heute, Woche, Gleitzeit), Quote (Monat, Jahr), Konten (Urlaub, Krank,
    Freizeitkonto als eine Karte). Kacheln anpassen bleibt: jede Kachel einzeln aus- und umstellbar, getrennte bilden eigene Hüllen."""

    def test_standard(self):
        self.assertEqual(reihe(), '<div class="kachelreihe kachelreihe-kennzahlen" data-stil="--anzahl:3"><tag><woche><gleitzeit></div><zutun><jahreswechsel>'
                                  '<div class="kachelreihe kachelreihe-quote" data-stil="--anzahl:2"><quotekarte_monat><quotekarte_jahr></div>'
                                  '<div class="card kachel kachelreihe kachelreihe-konten" data-stil="--anzahl:3"><urlaub><krank><freizeit></div>')

    def test_getrennt_und_ausgeblendet(self):
        r = reihe({"folge": ["urlaub", "tag", "krank", "freizeit", "woche"], "aus": ["gleitzeit", "quotekarte_jahr"]})
        self.assertTrue(r.startswith('<div class="card kachel kachelreihe kachelreihe-konten" data-stil="--anzahl:1"><urlaub></div>'
                                     '<div class="kachelreihe kachelreihe-kennzahlen" data-stil="--anzahl:1"><tag></div>'
                                     '<div class="card kachel kachelreihe kachelreihe-konten" data-stil="--anzahl:2"><krank><freizeit></div>'
                                     '<div class="kachelreihe kachelreihe-kennzahlen" data-stil="--anzahl:1"><woche></div>'), r)
        self.assertNotIn("quotekarte_jahr", r)

    def test_kontenkarte_linie_auch_im_umbruch(self):
        """Bei großer Schrift stehen die Konten untereinander (Mindestbreite): die Trennlinie liegt dann oben, nicht senkrecht links.
        Jede Kachel zeichnet Linie oben und links 1 px vor ihrer Kante; die Karte schneidet ab, was an ihrem Rand liegt (Prüfung Runde 1)."""
        css = "".join(lesen("seiten/start.css").split())
        self.assertNotIn("left/1px100%", css)
        self.assertRegex(css, r"\.dash>\.kachelreihe-konten\.kachel\{[^}]*overflow:clip")
        linie = re.search(r"\.dash>\.kachelreihe-konten>\.kachel::before\{([^}]*)\}", css)
        self.assertIsNotNone(linie)
        for teil in ("position:absolute", "inset:-1px00-1px", "border-top:1pxsolidvar(--line)", "border-left:1pxsolidvar(--line)", "pointer-events:none"):
            self.assertIn(teil, linie.group(1))
        # overflow:clip schnitte den Fokusring (außen, --fokus-abstand) und das Anheben der Konten ab: beides bleibt in der Karte
        fokus = re.search(r"\.dash>\.kachelreihe-konten>\.kachel\.klickbar:has\(\.kachel-link:focus-visible\)\{([^}]*)\}", css)
        self.assertIsNotNone(fokus)
        self.assertIn("outline-offset:calc(-1*", fokus.group(1))
        self.assertRegex(css, r"\.dash>\.kachelreihe-konten>\.kachel\{[^}]*transform:none")   # auch Hover und Aktiv heben nicht an


class Hauptkarte(unittest.TestCase):
    """D1: Karte Heute als Hauptkarte: ein Hauptknopf (Kommen bzw. Gehen), Pause, Beginn korrigieren und Heute eintragen als Textknöpfe."""

    def test_ein_hauptknopf_rest_textknoepfe(self):
        rumpf = block(lesen("seiten/start.js"), "function heuteKarte(")
        self.assertEqual(rumpf.count('class="prim"'), 1)
        self.assertIn('class="${modulAn("stempel") ? "leise" : "prim"}" ${kl("heuteEintragen")}', rumpf)   # ohne Stempeluhr der Hauptknopf
        for name in ('id="hk-pause"', '${kl("beginnKorrigieren")}'):
            zeile = next(z for z in rumpf.splitlines() if name in z)
            self.assertIn('class="leise"', zeile[zeile.index(name) - 200:zeile.index(name) + 10], name)


class Balken(unittest.TestCase):
    """D1: Fortschrittsbalken unter Heute und Woche (Bild, aria-hidden; die Werte stehen als Text daneben), mit der Uhr weitergezählt."""

    def test_balken_in_heute_und_woche(self):
        start = lesen("seiten/start.js")
        self.assertIn("fortschritt(", block(start, "function heuteKachel("))
        self.assertIn("fortschritt(", block(start, "function wocheKachel("))
        self.assertIn('aria-hidden="true"', block(start, "function fortschritt("))

    def test_uhr_zaehlt_den_balken_mit(self):
        self.assertIn("fortschrittLaufend();", block(lesen("stempeluhr.js"), "function gleitzeitLaufend("))


class Layoutblock(unittest.TestCase):
    """Designwechsel schnell (Vorgabe des Entwicklers): Layout des Live-Stands über Token in einem Block von start.css, keine verstreuten Maße."""

    def test_token_im_block(self):
        css = css_start()
        for token in ("--start-hero-spalten", "--start-kennzahlen", "--start-quote", "--start-konten", "--start-ring"):
            self.assertIn(token + ":", css, token)

    def test_kartentitel_zwei_stufen(self):
        """D23: Etikett der Kachel wie Kartentitel (.card h2): --schrift-5, 600, --tx-2."""
        self.assertRegex(css_start(), r"\.dash\.kachel>span\{order:-1;font-size:var\(--schrift-5\);font-weight:600;")


class GrossOhneAmpelfarbe(unittest.TestCase):
    """Fund D3 (13.12.2026): Der Titel der Hauptkarte (.gross, etwa „Noch nichts eingetragen“) stand immer in Grün, auch neben einem roten Saldo.
    Grün bedeutet Ampel oder Plus-Saldo; .gross trägt deshalb die Textfarbe, Grün und Rot nur mit Bedeutung (.saldo.plus, .rot)."""

    @classmethod
    def setUpClass(cls):
        """Liest grundlage.css ohne Leerraum."""
        cls.css = "".join(lesen("grundlage.css").split())

    def test_gross_in_textfarbe(self):
        regel = re.search(r"(?<![\w.-])\.gross\{([^}]*)\}", self.css).group(1)
        self.assertIn("color:var(--tx)", regel)
        self.assertNotIn("--ok", regel)

    def test_farbe_nur_mit_bedeutung(self):
        self.assertIn(".gross.saldo.plus{color:var(--ok-t,var(--ok))}", self.css)
        self.assertIn(".gross.rot{color:var(--rot-t,var(--rot))}", self.css)


class KartentitelOhneHandyRand(unittest.TestCase):
    """D4 (Prüfung 12.12.2026): Die Grundlage gibt .card>h2 am Handy padding:14px 16px 4px. In den Kacheln „Zu tun“ und „Jahreswechsel“ kam das
    zum Innenrand der Kachel hinzu, der Titel stand 16 px weiter rechts als alle anderen Kacheltitel. Wie #einrichtung>h2 setzt die Regel padding:0,
    mit body[data-design] davor, sonst gewänne die Grundlage (höhere Spezifität)."""

    def test_zutun_und_jahreswechsel_ohne_padding(self):
        regel = re.search(r"body\[data-design\]\.dash:is\(\.zutun,\.jahreswechsel\)h2\{([^}]*)\}", css_start())
        self.assertIsNotNone(regel)
        self.assertIn("padding:0;", regel.group(1) + ";")


if __name__ == "__main__":
    unittest.main()
