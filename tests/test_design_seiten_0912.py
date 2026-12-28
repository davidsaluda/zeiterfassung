# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design der Seiten und Blätter (Plan 09.12.2026, Welle 3: D4, D5, D11, D18, D19, D20, D22).

Geprüft werden Bausteine (node) und die Stellschrauben im CSS, über die ein späterer Designwechsel geht (Token und data-Schalter statt
verstreuter Literale). Das Bild selbst prüft die Design-Prüfung (Zustände in werkzeuge/pruefen/zustaende). Grenzfälle der Achse: leer,
ein Punkt, 0 Minuten, an und über der Grenze, nur Minus, Grenze 0 (aus)."""
import itertools
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app")]
from test_ui_zeit import MIT_TAGBLATT, STUBS, TAGBLATT, ZEIT_HELFER, node, tag  # noqa: E402
from testhilfen import node_json  # noqa: E402
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
# README und ENTWICKLER der Weitergabe sind eigene Fassungen; die Doku-Tests gelten nur im Quellprojekt (wie test_bedienung_0912)
NUR_QUELLPROJEKT = unittest.skipUnless(os.path.isfile(os.path.join(HIER, "..", "WEITERGABE.md")), "nur im Quellprojekt")
GZ = "bausteine/gleitzeit_verlauf.js"
STIL = lesen("style.css")


def regel(selektor: str) -> str:
    """Alle Erklärungen, die im ganzen CSS für genau diesen Selektor stehen, hintereinander (ohne Leerzeichen)."""
    muster = re.compile(r"(?:^|[}\n])\s*" + re.escape(selektor) + r"\s*\{([^}]*)\}")
    return "".join(m.group(1) for m in muster.finditer(STIL)).replace(" ", "")


class BlattVorlage(unittest.TestCase):
    """D22: eine Vorlage für alle Blätter: Kopf mit Titel und Schließen-X, Abschnitte mit Überschrift und Trennlinie statt Kasten im Kasten,
    fester Fuß mit gleich breiten Knöpfen, „Tag leeren“ abgesetzt, Hinweis unter dem Feld, Schleier dunkler."""

    def test_blatt_wendet_vorlage_an(self):
        js = lesen("bausteine/blatt.js")
        self.assertIn("function blattVorlage(", js)
        self.assertIn("blattVorlage(inh)", block(js, "function blatt("))

    def test_kopf_mit_x_ruft_blattzu(self):
        vorlage = block(lesen("bausteine/blatt.js"), "function blattVorlage(")
        self.assertIn("blatt-kopf", vorlage)
        self.assertIn("BLATT_X_NAME", vorlage)          # Name für den Screenreader
        self.assertIn("blattZu", vorlage)               # Schließen fragt bei Eingaben wie Esc (blattWache)

    def test_rueckfrage_ohne_x(self):
        """Eine Rückfrage hat ihren sicheren Knopf; ein X daneben wäre eine dritte Antwort."""
        self.assertIn("frage-knoepfe", block(lesen("bausteine/blatt.js"), "function blattVorlage("))

    def test_fuss_fest_und_gleich_breit(self):
        self.assertIn("position:sticky", regel("#blatt .blatt-fuss"))
        self.assertIn("flex:110", regel("#blatt .blatt-fuss>:is(button,.btn)"))

    def test_kopf_fest(self):
        self.assertIn("position:sticky", regel("#blatt .blatt-kopf"))

    def test_schleier_als_token_dunkler(self):
        self.assertIn("--schleier:rgba(0,0,0,.55)", STIL.replace(" ", ""))
        self.assertIn("background:var(--schleier)", regel("#blatt"))

    def test_abschnitt_ohne_kasten(self):
        karte = regel(".tb-karte")
        self.assertIn("border:0", karte)
        self.assertIn("border-top:1pxsolidvar(--line)", karte)

    def test_erster_abschnitt_ohne_zweite_linie(self):
        """D7 (Auftrag 12.12.): Die Linie des klebenden Kopfs trennt schon; der erste Abschnitt direkt darunter (Tag-Blatt .tb-karte,
        Eintrag-Blatt .e-block) zeichnet sonst eine zweite Linie 16 px tiefer."""
        erster = regel("#blatt :is(.blatt-kopf,.blatt-kopf+.blatt-stand:empty)+:is(.tb-karte,.e-block)")
        self.assertIn("border-top:0", erster)
        self.assertIn("margin-top:0", erster)

    def test_hinweis_unter_dem_feld(self):
        """Die Erklärung im Etikett (Attest, Dienstbefreiung) steht unter dem Feld in 13 px."""
        hinweis = regel(":is(#befreit-zeile,#attest-zeile) label small")
        self.assertIn("order:", hinweis)
        self.assertIn("font-size:var(--schrift-3)", hinweis)

    def test_tag_leeren_abgesetzt(self):
        """„Tag leeren“ abgesetzt durch eine Linie; D13 (Auftrag 12.12.): ohne Radius, sonst hat die Linie runde Enden wie ein Kasten."""
        ueber = regel("#blatt .knopf-weg.ueber")
        self.assertIn("border-top", ueber)
        self.assertIn("border-radius:unset", ueber)

    def test_planblatt_knoepfe_zuletzt(self):
        """D15 (Auftrag 12.12.): Nur das letzte Kind wird zum festen Fuß (blattVorlage). Im Blatt „Urlaub planen“/„Krank eintragen“
        stand der Hinweis nach der Knopfreihe, die Reihe klebte nicht unten und der Hinweis wurde an der Blattkante abgeschnitten."""
        vorlage = block(lesen("bausteine/planblatt.js"), "async function planBlattZeichnen(")
        vorlage = vorlage[vorlage.index("blatt(`"):]
        vorlage = vorlage[:vorlage.index("`);")]
        self.assertLess(vorlage.index("Wochenenden, Feiertage"), vorlage.index('<div class="knoepfe">'))
        self.assertTrue(vorlage.rstrip().endswith("</div>"), "die Knopfreihe ist das letzte Kind")


@MIT_NODE
class TagblattKopf(unittest.TestCase):
    """D22: Unter dem Titel des Tagesblatts Soll, Ist und Saldo des Tages (nur Felder des Kerns, kein Saldo in der Zukunft)."""

    def unter(self, **mehr):
        """Zeile unter dem Titel für den 18.11.2026 mit den Angaben aus mehr."""
        return node(TAGBLATT, f"tagblattUnter({json.dumps(tag('2026-11-18', **mehr))}, '2026-11-20')", vorher=STUBS)

    def test_soll_ist_saldo(self):
        text = self.unter(soll_konto_min=480, ist_soll_min=150, saldo_konto_min=-330)
        self.assertIn("Soll 08:00", text)
        self.assertIn("Ist 02:30", text)
        self.assertRegex(text, r"Saldo <span class=\"saldo minus\">−05:30</span>")

    def test_zukunft_ohne_saldo(self):
        text = node(TAGBLATT, f"tagblattUnter({json.dumps(tag('2026-11-25', soll_konto_min=480))}, '2026-11-20')", vorher=STUBS)
        self.assertIn("Soll 08:00", text)
        self.assertNotIn("Saldo", text)

    def test_freier_tag_mit_arbeit_ohne_saldo(self):
        """Arbeit an einem freien Tag zählt aufs Freizeitkonto: der Kopf nennt Ist, aber keinen Saldo der Gleitzeit."""
        text = self.unter(soll_konto_min=0, ist_soll_min=120, saldo_konto_min=0)
        self.assertIn("Ist 02:00", text)
        self.assertNotIn("Saldo", text)

    def test_woche_felder(self):
        """Aus /woche (ohne die Felder fürs Konto): Soll arbeit_min, Saldo saldo_min."""
        t = {"datum": "2026-11-18", "arbeit_min": 480, "ist_soll_min": 600, "saldo_min": 120}
        self.assertIn("Saldo <span class=\"saldo plus\">+02:00</span>", node(TAGBLATT, f"tagblattUnter({json.dumps(t)}, '2026-11-20')", vorher=STUBS))

    def test_freier_tag_ohne_zahlen_leer(self):
        self.assertEqual(self.unter(soll_konto_min=0, ist_soll_min=0), "")


@MIT_NODE
class TagSeite(unittest.TestCase):
    """D18: eine Karte „Heute“ mit Ist, Soll und Saldo als drei Zahlen; die Zeile des Tages nur bei Einträgen."""

    def test_drei_zahlen(self):
        t = tag("2026-11-18", soll_min=480, arbeit_min=480, ist_soll_min=150)
        html = node(TAGBLATT, f"tagKarteHtml({json.dumps(t)}, saldoKlasse, 'Heute')", vorher=STUBS)
        self.assertIn('class="tag-zahlen"', html)
        self.assertEqual(html.count('class="zahl'), 3)
        self.assertIn("<span>Ist</span><b>02:30</b>", html)

    def test_zeile_nur_mit_eintrag(self):
        seite = block(lesen("seiten/tag.js"), "async function seiteTag(")
        self.assertIn("tagHatEintrag(t)", seite)

    def test_leere_karte_versteckt(self):
        self.assertIn("display:none", regel("#inhalt:has(.zeit-leer) #tag-eintraege:not(:has(.tag))"))


@MIT_NODE
class Woche(unittest.TestCase):
    """D19: Werte-Zeilen 48 px, Wochenende ohne Eintrag als eine Zeile, Erklärtext einklappbar, Marke „Soll“ beschriftet."""

    def zeilen(self, tage, heute="2026-11-18"):
        """HTML der Tageszeilen der Woche."""
        return node(TAGBLATT, f"wocheZeilenHtml({json.dumps(tage)}, {json.dumps(heute)})", vorher=STUBS + ZEIT_HELFER + "const stempelHeute = () => false;")

    def woche(self, **sa):
        """Mo 16. bis So 22.11.2026; Sa und So frei, Sa mit den Angaben aus sa."""
        wt = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
        return [tag(f"2026-11-{16 + i}", wt=w, frei=i > 4, soll=i <= 4, **(sa if i == 5 else {})) for i, w in enumerate(wt)]

    def test_wochenende_eine_zeile(self):
        html = self.zeilen(self.woche())
        self.assertEqual(html.count('class="sammel-name">Wochenende</span>'), 1)
        self.assertNotIn('data-d="2026-11-22"', html)
        self.assertIn('data-d="2026-11-21"', html)      # Tippen öffnet weiter den Samstag

    def test_wochenende_mit_eintrag_einzeln(self):
        html = self.zeilen(self.woche(ho="02:00"))
        self.assertNotIn("Wochenende", html)
        self.assertIn('data-d="2026-11-22"', html)

    def test_heute_am_wochenende_einzeln(self):
        self.assertNotIn("Wochenende", self.zeilen(self.woche(), heute="2026-11-22"))

    def test_sechs_arbeitstage(self):
        """Nur ein freier Tag am Ende (Sa Arbeitstag): keine Sammelzeile."""
        tage = self.woche()
        tage[5] = {**tage[5], "frei": False, "soll": True}
        self.assertNotIn("Wochenende", self.zeilen(tage))

    def test_zeilen_48(self):
        """Die Höhe steht nur im Token, nicht als Rückfallwert daneben (keine verstreuten Literale)."""
        self.assertIn("--woche-zeile:48px", regel("#woche-karte"))
        self.assertEqual("min-height:var(--woche-zeile);padding-block:0", regel("#woche-karte .zeile"))

    def test_erklaerung_einklappbar(self):
        self.assertIn("<details", block(lesen("seiten/woche.js"), "async function seiteWoche("))

    def test_marke_beschriftet(self):
        z = {"soll_min": 2400, "ist_min": 600, "ist": "10:00", "soll": "40:00", "prozent": 25, "marke": 60, "soll_heute": "24:00"}
        html = node(TAGBLATT, f"wochenzielHtml({json.dumps(z)}, true)", vorher=STUBS)
        self.assertIn('class="wz-etikett"', html)


@MIT_NODE
class MonatRaster(unittest.TestCase):
    """D11: Pastellfläche und Buchstabe, Unterstrich nur bei heute, Zukunft ohne Tönung, Legende 13 px als Chips, Leerzellen ohne Höhe."""

    def test_kein_unterstrich_je_art(self):
        self.assertNotIn("inset0-3px", regel('.kz[class*=" t-"]'))

    def test_unterstrich_bei_heute(self):
        self.assertIn("inset0calc(-1*var(--kz-strich))", regel(".kz.heute"))

    def test_zukunft_markiert(self):
        m = {"jahr": 2026, "monat": 11, "name": "November", "tage": [tag("2026-11-30", wt="Mo")]}
        html = node("seiten/monat.js", f"rasterHtml({json.dumps(m)}, '2026-11-20')", vorher=MIT_TAGBLATT)
        self.assertIn("zukunft", html)
        self.assertIn("background:transparent", regel(".kz.zukunft"))   # nur ohne Art: geplanter Urlaub behält seine Fläche

    def test_legende_13px_chips(self):
        self.assertIn("font-size:var(--schrift-3)", regel(".legende"))
        self.assertIn("border-radius:var(--r-pille)", regel(".legende>span"))

    def test_leerzellen_ohne_hoehe(self):
        self.assertIn("min-height:0", regel(".kz.leer"))

    def test_buchstabe_und_stunden_12px(self):
        """D8 (12.12.2026): Buchstabe und Stunden tragen den Inhalt der Zelle; 11 px war am Handy schlecht lesbar, 12 px ist die Untergrenze."""
        self.assertIn("font-size:var(--schrift-2)", regel(".kz .art-k"))
        stunden = regel(".kz small")
        self.assertIn("font-size:var(--schrift-2)", stunden)
        self.assertIn("font-variant-numeric:tabular-nums", stunden)   # 08:30 und 07:48 gleich breit, die Spalte springt nicht


@MIT_NODE
class MonatKarten(unittest.TestCase):
    """D5: Karte Monat, Karte Prognose, Zähler als schlichte Reihen; Monats-PDF als Textknopf im Kartenkopf."""

    def setUp(self):
        """Quelltext von seiteMonat."""
        self.seite = block(lesen("seiten/monat.js"), "async function seiteMonat(")

    def test_prognose_eigene_karte(self):
        self.assertIn("monatPrognoseKarte(prognose)", self.seite)

    def test_prognose_karte_immer_da(self):
        """Die Hülle der Prognose steht immer da (leer: hidden) und der Takt schreibt sie samt Hülle: Wird die Prognose leer, verschwindet die Karte,
        kommt sie später, erscheint sie (Befund Runde 2, 14.12.2026)."""
        js = lesen("seiten/monat.js")
        zeile = next(z for z in js.splitlines() if z.startswith("const monatPrognoseKarte"))
        aus = node_json(f"{zeile} console.log(JSON.stringify([monatPrognoseKarte(''), monatPrognoseKarte('<p>x</p>')]));")
        self.assertEqual(aus, ['<div class="card monat-prognose" hidden></div>', '<div class="card monat-prognose"><p>x</p></div>'])
        self.assertIn('prognose: ["#inhalt .monat-prognose", monatPrognoseKarte(l.prognose), true]', block(js, "function monatLiveTeile("))

    def test_zaehler_als_reihen(self):
        self.assertIn("monat-zaehler", self.seite)
        self.assertNotIn('<div class="raster">', self.seite)

    def test_pdf_im_kartenkopf(self):
        self.assertRegex(self.seite, r'karte-kopf.*class="leise pdf keindruck"')


@MIT_NODE
class GleitzeitAchse(unittest.TestCase):
    """D4: Grenzen dünn und gedämpft, Datenlinie betont mit Fläche; liegen alle Werte weit von einer Grenze, folgt die Achse den Daten
    und die Grenze steht als Pfeil am Rand."""

    def achse(self, werte, plus=2400, minus=600):
        """gzAchse für Werte in Minuten: [unten, oben, plus drin, minus drin]."""
        return node(GZ, f"(a => [a.unten, a.oben, a.plusDrin, a.minusDrin])(gzAchse({json.dumps(werte)}, {plus}, {-minus}))", vorher=STUBS + ZEIT_HELFER)

    def test_nah_an_der_grenze_mit_grenze(self):
        self.assertEqual(self.achse([0, 1800, 2000])[2:], [True, True])

    def test_weit_weg_ohne_grenze(self):
        unten, oben, plus, minus = self.achse([0, 60, 120])
        self.assertEqual([plus, minus], [False, False])
        self.assertEqual([unten, oben], [0, 120])

    def test_ueber_der_grenze(self):
        self.assertTrue(self.achse([0, 2600])[2])

    def test_nur_minus(self):
        unten, oben, plus, minus = self.achse([-500, -300])
        self.assertTrue(minus)
        self.assertFalse(plus)

    def test_null_und_ein_punkt(self):
        unten, oben, plus, minus = self.achse([0])
        self.assertEqual([plus, minus], [False, False])
        self.assertNotIn("NaN", self.bild([0]))           # gzStufen gibt der Achse ohne Spanne eine Stufe, das Bild teilt nicht durch 0

    def test_grenze_aus(self):
        self.assertEqual(self.achse([0, 60], plus=0, minus=0)[2:], [False, False])

    def bild(self, werte):
        """Bild des Verlaufs (Zeitraum Woche) mit den Werten."""
        v = {"art": "woche", "von": "2026-11-02", "bis": "2026-11-20", "plus_min": 2400, "minus_min": 600,
             "punkte": [{"datum": f"2026-11-{2 + i:02d}", "saldo_min": m} for i, m in enumerate(werte)]}
        return node(GZ, f"gzBildSvg({json.dumps(v)}, 360)", vorher=STUBS + ZEIT_HELFER)

    def test_grenztext_frei_von_kw_texten_bei_grosser_schrift(self):
        """Fund G1 (13.12.2026): Bei 24 px stieß „Grenze −40:00“ (Text über der unteren Grenzlinie) an „KW 47“ darunter. Die Kästen der Texte
        (wie der Browser sie misst: Segoe UI 1,08 über, 0,25 unter der Grundlinie) halten senkrecht mindestens 2 px Abstand, auch der Pfeiltext
        unten; Kachel und Karte."""
        schrift = 24
        kasten = lambda y: (float(y) - 1.08 * schrift, float(y) + 0.25 * schrift)
        faelle = {"linie": ([-2300, -600, -2300], 2400, 2400), "pfeil": ([0, 60, 120], 2400, 2400)}
        for name, (werte, plus, minus) in faelle.items():
            v = {"art": "woche", "von": "2026-11-02", "bis": "2026-11-20", "plus_min": plus, "minus_min": minus,
                 "punkte": [{"datum": f"2026-11-{2 + i * 9:02d}", "saldo_min": m} for i, m in enumerate(werte)]}
            for kachel in ("true", "false"):
                bild = node(GZ, f"gzBildSvg({json.dumps(v)}, 360, {schrift}, {schrift}, {kachel})", vorher=STUBS + ZEIT_HELFER)
                kw = min(kasten(y)[0] for y in re.findall(r'<g class="kw[^"]*">.*?<text x="[\d.]+" y="([\d.]+)"', bild))
                unten = max(kasten(y)[1] for y in re.findall(r'class="grenze-(?:text|pfeil)" x="[\d.]+" y="([\d.]+)"', bild))
                with self.subTest(name, kachel=kachel):
                    self.assertLessEqual(unten + 2, kw)

    def test_pfeil_statt_linie(self):
        bild = self.bild([0, 60, 120])
        self.assertNotIn('class="grenze"', bild)
        self.assertIn('class="grenze-pfeil"', bild)
        self.assertIn("Grenze +40:00", bild)

    def test_flaeche_unter_der_linie(self):
        self.assertIn('class="flaeche"', self.bild([0, 60, 120]))

    def test_grenze_duenn_gedaempft(self):
        grenze = regel(".gz-verlauf .grenze")
        self.assertIn("stroke-width:1", grenze)
        self.assertIn("var(--gz-grenze-deckung)", grenze)
        self.assertIn("stroke-width:var(--gz-linie)", regel(".gz-verlauf .linie"))


@MIT_NODE
class JahrBreit(unittest.TestCase):
    """D20: KW-Achse einreihig, Ring links und Zahlen rechts, Tabelle höchstens 720 px."""

    def test_kw_achse_einreihig(self):
        v = {"jahr": 2026, "punkte": [{"datum": "2026-06-05", "saldo_min": 1200}], "plus_min": 2400, "minus_min": 600}
        bild = node(GZ, f"gzBildSvg({json.dumps(v)}, 900)", vorher=STUBS + ZEIT_HELFER)
        zeilen = set(re.findall(r'<g class="kw[^"]*"><line [^>]*/><text x="[\d.]+" y="([\d.]+)"', bild))
        self.assertEqual(len(zeilen), 1)
        self.assertNotIn(">KW 6<", bild)

    def test_tabelle_schmal(self):
        self.assertIn("max-width:var(--jahr-tab-breite)", regel(".jahr-tbl"))

    def test_tabelle_schmal_nur_breit(self):
        """Sichtung 10.12.2026: bei 1280 px endete die Tabelle 150 px vor dem Kartenrand; die Grenze gilt nur im Block ab 1600 px (D20)."""
        jahr = lesen("seiten/jahr.css")
        block = re.search(r"@media \(min-width:1600px\)\{(.*?)\n\}", jahr, re.S).group(1)
        self.assertIn("max-width:var(--jahr-tab-breite)", block)
        self.assertNotIn("max-width:var(--jahr-tab-breite)", jahr.replace(block, ""))

    def test_karte_zwei_spalten(self):
        self.assertIn("display:grid;grid-template-columns", regel("body[data-design=web] .jahr-karte"))

    def test_grenzlinie_beschriftung_lesbar(self):
        """D23 (Auftrag 12.12.2026): die Deckkraft der Grenzlinie traf auch ihr Etikett „80 %“ (rund 3,3:1 statt AA 4,5:1).
        Abgeschwächt wird nur der Strich; das Etikett steht wie die Grenze im Gleitzeit-Verlauf in --tx-2 und --schrift-2."""
        linie, etikett = regel(".balken .linie"), regel(".balken .linie small")
        self.assertNotIn("opacity", linie)
        self.assertIn("border-top:2pxdashedcolor-mix(insrgb,var(--rot)55%,transparent)", linie)
        self.assertIn("color:var(--tx-2)", etikett)
        self.assertIn("font-size:var(--schrift-2)", etikett)


def hilfe(schluessel: str) -> str:
    """Die Zeile eines Hilfe-Eintrags (Titel, Weg, Text) aus seiten/hilfe.js."""
    return re.search(r"^  " + schluessel + r": \{.*$", lesen("seiten/hilfe.js"), re.M).group(0)


class NacharbeitTexte(unittest.TestCase):
    """Nacharbeit Runde 1: Hilfe und Doku passen zum Code der Welle (Blattkopf, Achse des Verlaufs, Karten der Seiten, Blattvorlage)."""

    def test_tag_blatt_kopf_und_abschnitte(self):
        t = hilfe("tag_blatt")
        self.assertIn("Oben steht das Datum, darunter Soll, Ist und Saldo des Tages", t)
        self.assertIn("Jeder Eintrag steht für sich. Antippen ändert oder löscht nur diesen", t)
        self.assertIn("Im Abschnitt <b>Art des Tages</b>", t)
        self.assertIn("Der Abschnitt <b>Zeiten</b>", t)
        self.assertNotIn("Karte <b>Art des Tages", t)
        self.assertNotIn("Karte <b>Zeiten", t)

    def test_tag_seite_drei_zahlen(self):
        self.assertIn("Ist, Soll und Saldo als drei Zahlen", hilfe("pausenleiste"))

    def test_verlauf_achse_folgt_den_werten(self):
        t = hilfe("gleitzeit_verlauf")
        self.assertIn("Die Achse folgt deinen Werten. Eine Grenze weit davon steht als Pfeil mit ihrem Wert am Rand", t)
        self.assertNotIn("passt sich die Achse an", t)

    def test_monat_karten(self):
        t = hilfe("monat_raster")
        self.assertIn("<b>Prognose</b>", t)
        self.assertIn("<b>Im Monat</b>", t)
        self.assertIn("Im Kopf der Kachel <b>Im Monat</b> speichert der Textknopf <b>Monatsübersicht als PDF</b> den Monat als PDF", t)
        self.assertNotIn("Monats-PDF", t)

    def test_woche_wochenende_und_erklaerung(self):
        t = hilfe("wochenziel")
        self.assertIn("„Wochenende“", t)
        self.assertIn("„Freie Tage“", t)
        self.assertIn("<b>So zählt die Woche</b>", t)

    def test_jahr_breit(self):
        self.assertIn("Am breiten Bildschirm", hilfe("jahresrueckblick"))

    @NUR_QUELLPROJEKT
    def test_readme_monat(self):
        with open(os.path.join(HIER, "..", "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("der Textknopf „Monatsübersicht als PDF“ steht im Kopf der Kachel „Im Monat“", readme)
        self.assertNotIn("unter der Monatsübersicht neben „Monats-PDF“", readme)

    @NUR_QUELLPROJEKT
    def test_entwickler_blattvorlage(self):
        with open(os.path.join(HIER, "..", "ENTWICKLER.md"), encoding="utf-8") as f:
            self.assertIn("Blattvorlage (`blattVorlage`", f.read())


class NacharbeitCode(unittest.TestCase):
    """Nacharbeit Runde 1: keine toten Reste im Verlauf, Token statt Literale im Blatt, Trennstrich der Zähler bei abgeschaltetem Modul."""

    @MIT_NODE
    def test_feine_marken_ohne_text(self):
        """Seit D20 steht der KW-Text nur an groben Marken (und „KW 1“); feine sind keine Textkandidaten mehr."""
        aufruf = ("(() => { const ms = [{erste: true, grob: true, i: 0}, {grob: false, i: 1}, {grob: true, i: 2}];"
                  " return [...gzFreieTexte(ms, m => [m.i * 100, m.i * 100 + 10])].map(m => m.i); })()")
        self.assertEqual(node(GZ, aufruf, vorher=STUBS + ZEIT_HELFER), [0, 2])

    def test_blatt_platz_als_token(self):
        self.assertIn("--blatt-fuss-platz:", regel("#blatt .inh"))
        self.assertIn("--blatt-kopf-platz:", regel("#blatt .inh"))
        self.assertEqual("scroll-padding-bottom:var(--blatt-fuss-hoehe,calc(var(--h)+var(--blatt-fuss-platz)))", regel("#blatt .inh:has(.blatt-fuss)"))
        self.assertEqual("scroll-padding-top:var(--blatt-kopf-hoehe,calc(var(--blatt-oben)+var(--blatt-kopf-platz)))", regel("#blatt .inh:has(.blatt-kopf)"))

    @MIT_NODE
    def test_zaehler_ohne_abgeschaltetes_modul(self):
        """Abgeschaltetes Modul: Reihe fehlt ganz, sonst behielte die letzte sichtbare Reihe ihren Strich (:last-child wäre die versteckte)."""
        s = {"ho_tage": 1, "dst_tage": 2, "soll_tage": 3, "urlaub": 0, "krank": 0, "gleittage": 0}
        html = node("seiten/monat.js", f"monatZaehlerHtml({json.dumps(s)})", konfig={"module_aus": ["gleittage"]})
        self.assertNotIn("Gleittage", html)
        self.assertTrue(html.endswith("</b></div></div>"))
        self.assertIn("Krank", html)
        self.assertNotIn("data-modul", html)


ZEITNAVI = "bausteine/zeitnavi.js"
GROSSE_PX = re.compile(r"\b(?:[2-9]|\d{2,})px")   # 1px bleibt: Haarlinien


class NacharbeitRunde2(unittest.TestCase):
    """Nacharbeit Runde 2 (10.12.2026): Befunde der Prüfrunde nach dem PC-Neustart."""

    def test_sammelzeile_handy_kleine_schrift(self):
        """Am Handy schlug .tag .dat b (0,3,2) die Sammelzeile: „21–22“ stand in voller Größe und ragte aus der 44-px-Spalte."""
        self.assertIn("font-size:var(--schrift-3)", regel("body[data-design] .tag.sammel .dat b"))
        self.assertIn("overflow-wrap:anywhere", regel("body[data-design] .tag.sammel .dat b"))   # Schrift 200 %: „21–⁠22“ trägt einen Wortverbinder

    @MIT_NODE
    def test_sammelzeile_traegt_spanne(self):
        """Die Sammelzeile nennt ihren letzten Tag (die Design-Prüfung zählt damit die Tage der Woche)."""
        tage = Woche.woche(None)
        html = node(TAGBLATT, f"wocheZeilenHtml({json.dumps(tage)}, '2026-11-18')", vorher=STUBS + ZEIT_HELFER + "const stempelHeute = () => false;")
        self.assertIn('data-d="2026-11-21" data-bis="2026-11-22"', html)

    def test_formular_im_blatt_oben(self):
        """Ein ersetztes Blatt behält sonst seinen Bildlauf; die klebende Überschrift ist immer sichtbar, darum rollte nichts nach oben."""
        self.assertIn("scrollTop = 0", block(lesen(ZEITNAVI), "function formularFokus("))

    def test_wz_platz_nur_mit_marke(self):
        """Vergangene Wochen haben keine Marke und kein Etikett: dort kein Leerraum unter dem Balken."""
        self.assertNotIn("margin-bottom", regel(".wz"))
        self.assertIn("margin-bottom:var(--wz-etikett-platz)", regel(".wz:has(.wz-marke)"))

    def test_masse_als_token(self):
        for sel in ("#blatt .blatt-kopf", "#blatt .blatt-fuss", "#blatt .blatt-fuss>:is(button,.btn)", ".tb-karte", "#blatt .knopf-weg.ueber",
                    ".legende>span", ".tag-zahlen", ".card>.tag-zahlen", ".wz:has(.wz-marke)"):
            with self.subTest(sel):
                abstaende = re.findall(r"(?:^|;)((?:margin|padding)[\w-]*:[^;]*)", regel(sel))   # Token-Definitionen (--…) tragen den Wert selbst
                self.assertTrue(abstaende)
                self.assertIsNone(GROSSE_PX.search(";".join(abstaende)))

    def test_pdf_rueckfall_auch_textknopf(self):
        """Der Monats-PDF-Knopf ist seit D5 ein Textknopf (.pdf) ohne .btn: der Rückfall bei abgeschaltetem ex_pdf griff nicht."""
        self.assertIn('body[data-ohne~="ex_pdf"] a:is(.btn,.pdf)[href$=".pdf"]', STIL)

    def test_zaehler_zwei_spalten_ungerade(self):
        """Fünf Reihen (ein Modul aus) in zwei Spalten: nur eine vorletzte Reihe links (ungerade) steht in der letzten Zeile."""
        self.assertIn(".zaehler>.zeile:nth-last-child(2):nth-child(odd){border-bottom:0}", STIL.replace(" ", ""))

    @MIT_NODE
    def pfeile(self, werte):
        """Bild mit Werten vom 2. bis 20.11. (letzter Wert = Punkt „heute“ am rechten Rand): [(x, y) je Pfeiltext], x des Punkts."""
        tage = ("2026-11-02", "2026-11-11", "2026-11-20")
        v = {"art": "woche", "von": "2026-11-02", "bis": "2026-11-20", "plus_min": 2400, "minus_min": 600,
             "punkte": [{"datum": d, "saldo_min": m} for d, m in zip(tage, werte)]}
        bild = node(GZ, f"gzBildSvg({json.dumps(v)}, 360)", vorher=STUBS + ZEIT_HELFER)
        lagen = [(float(x), float(y)) for x, y in re.findall(r'class="grenze-pfeil" x="([\d.]+)" y="([\d.]+)"', bild)]
        return lagen, float(re.search(r'class="heute" cx="([\d.]+)"', bild).group(1))

    @MIT_NODE
    def test_pfeil_oben_ueber_der_flaeche(self):
        """Oben steht der Pfeiltext im Rand über der Fläche; liegt der Punkt „heute“ oben rechts, endet der Text links davor."""
        lagen, punkt = self.pfeile([0, 60, 180])
        self.assertLessEqual(lagen[0][1], 16 - 4)    # GZ_OBEN − GZ_GRENZE_LUECKE
        self.assertLessEqual(lagen[0][0], punkt - 3)

    @MIT_NODE
    def test_pfeil_unten_weicht_dem_punkt(self):
        """Unten steht der Pfeiltext in der Fläche über der Zeitachse (darunter stieß er bei großer Schrift an die KW-Texte);
        liegt der Punkt „heute“ unten rechts, endet der Text links davor."""
        lagen, punkt = self.pfeile([180, 60, 0])
        self.assertLessEqual(lagen[1][1], 152 - 37)  # über der Zeitachse
        self.assertLessEqual(lagen[1][0], punkt - 3)

    @MIT_NODE
    def test_pfeil_weicht_mit_eigener_schrift(self):
        """Am Rechner steht die Stundenachse in 11 px, der Pfeiltext in 12 px: das Ausweichen rechnet mit der Größe des Pfeiltexts.
        Für jeden Tag des Punkts „heute“ (unten, Wert 0) deckt der Text (Breite bei 12 px geschätzt) den Punkt nicht."""
        bilder = [{"art": "monat", "von": "2026-11-01", "bis": "2026-11-30", "plus_min": 0, "minus_min": 600,
                   "punkte": [{"datum": "2026-11-01", "saldo_min": 180}, {"datum": f"2026-11-{t:02d}", "saldo_min": 0}]} for t in range(15, 31)]
        for bild in node(GZ, f"{json.dumps(bilder)}.map(v => gzBildSvg(v, 360, 11, 12))", vorher=STUBS + ZEIT_HELFER):
            x, inhalt = re.search(r'class="grenze-pfeil" x="([\d.]+)" y="[\d.]+" text-anchor="end">([^<]*)', bild).groups()
            punkt, links = float(re.search(r'class="heute" cx="([\d.]+)"', bild).group(1)), float(x) - len(inhalt) * 0.6 * 12
            with self.subTest(punkt=punkt):
                self.assertTrue(float(x) <= punkt - 3 or links >= punkt + 3, f"Text {links:.1f}–{x} deckt Punkt {punkt}")

    @MIT_NODE
    def test_pfeil_beruehrt_die_linie_nicht(self):
        """Der Pfeiltext hält Abstand zur Linie des Kontos, nicht nur zum Punkt „heute“ (Sichtung 10.12.2026: Woche 0 bis 3 h, Linie stieg von
        links unten in den Text „↑ Grenze +40:00“). Textkasten geschätzt (0,6 em je Zeichen, Ober- und Unterlänge), mindestens 2 px Luft.
        Ein Konto, das unten an der Nulllinie entlang läuft, ist ausgenommen: Dort steht der Text über der Nulllinie wie jeder Grenztext über seiner Linie."""
        tage = [f"2026-11-{t:02d}" for t in range(2, 19)]
        steigend = [round(180 * i / 16) for i in range(17)]                       # wie der Prüfzustand woche/gleitzeit-verlauf-pfeil
        for werte, breite in itertools.product((steigend, steigend[::-1], [0, 30] + [60] * 12 + [100, 140, 180], [180, 140, 100] + [60] * 12 + [30, 0]), (296, 336, 360)):
            v = {"art": "woche", "von": "2026-11-02", "bis": "2026-11-18", "plus_min": 2400, "minus_min": 600,
                 "punkte": [{"datum": d, "saldo_min": m} for d, m in zip(tage, werte)]}
            bild = node(GZ, f"gzBildSvg({json.dumps(v)}, {breite})", vorher=STUBS + ZEIT_HELFER)
            linie = [tuple(map(float, p.split(","))) for p in re.search(r'class="linie" points="([^"]+)"', bild).group(1).split()]
            for x, y, inhalt in re.findall(r'class="grenze-pfeil" x="([\d.]+)" y="([\d.]+)" text-anchor="end">([^<]*)', bild):
                r, y = float(x), float(y)
                l, oben, unten = r - len(inhalt) * 0.6 * 12, y - 0.8 * 12, y + 0.25 * 12
                stellen = [l, r] + [px for px, _ in linie if l < px < r]
                hoehen = [next(a[1] + (b[1] - a[1]) * (sx - a[0]) / (b[0] - a[0]) for a, b in zip(linie, linie[1:]) if a[0] <= sx <= b[0])
                          for sx in stellen if linie[0][0] <= sx <= linie[-1][0]]
                with self.subTest(werte=werte, breite=breite, text=inhalt):
                    self.assertFalse([h for h in hoehen if oben - 2 < h < unten + 2], f"Linie im Text {l:.1f}–{r:.1f} / {oben:.1f}–{unten:.1f}")

    @MIT_NODE
    def test_pfeil_an_der_nulllinie_bleibt_rechts(self):
        """Läuft das Konto unten an der Nulllinie entlang (kein freier Platz für „↓ Grenze“) und liegt der Punkt „heute“ oben, steht der Text
        wie bisher rechts am Rand, nicht links vor dem Punkt."""
        lagen, _ = self.pfeile([0, 0, 180])
        self.assertEqual(lagen[1][0], 360)

    def test_pfeil_hat_pruef_zustand(self):
        """Die Pfeil-Fassung hat ein eigenes Bild in der Design-Prüfung (Konto 0 bis 3 h, beide Grenzen fern, letzter Wert am höchsten)."""
        with open(os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende", "woche.mjs"), encoding="utf-8") as f:
            self.assertIn('["woche/gleitzeit-verlauf-pfeil", "woche"', f.read())

    def test_etikett_ohne_grund_der_marke(self):
        """Das Etikett „Soll“ steht in der Marke; malte die Marke ihren Strich als eigenen Hintergrund (--tx), läge der Text für die Kontrastmessung
        auf seiner eigenen Farbe (1,00). Der Strich steht darum in ::before."""
        self.assertNotIn("background", regel(".wz-marke"))
        self.assertIn("background:var(--tx)", regel(".wz-marke::before"))

    def test_hilfe_monatsnachweis_karte(self):
        t = hilfe("monatsnachweis")
        self.assertIn("öffnet ihn der Knopf „Monatsnachweis“ in der Kachel „Im Monat“ für den gezeigten Monat", t)
        self.assertNotIn("unter der Monatsübersicht", t)
        self.assertIn("ohne Monat öffnet er bis zum zehnten Tag den Vormonat, solange „Zu tun“ an dessen Nachweis erinnert", t)

    def test_hilfe_monat_raster_satzbau(self):
        t = hilfe("monat_raster")
        self.assertIn("Kommende Tage ohne Eintrag sind ohne Farbe.</li><li>Die Legende darunter nennt alles als kleine Chips.</li><li>Rot umrandet", t)
        self.assertNotIn("keine Tönung:", t)

    def test_hilfe_gleittag_abschnitt(self):
        self.assertNotIn("Karte „Art des Tages“", hilfe("faq_gleittag"))

    @NUR_QUELLPROJEKT
    def test_optimierung_offen_stimmt(self):
        with open(os.path.join(HIER, "..", "OPTIMIERUNG.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("Nachgezogen in der Nacharbeit: Hilfe `monat_raster`, `pausenleiste`, `wochenziel`, `jahresrueckblick`, README und ENTWICKLER (Blattvorlage). Offen: Wiki-Bilder.", text)
        self.assertNotIn("Achse passt sich an, Pfeil am Rand", text)


class PassendRest2(unittest.TestCase):
    """Funde D12, D16 und D39 (Auftrag 12.12.): Abstände und Raster passend zum Design, Rechner und Handy getrennt."""

    def test_tag_daneben_knoepfe_untereinander(self):
        """D12: In der Spalte am Rechner (318 px) war „Speichern“ schmaler als „Änderungen verwerfen“; gleich breit nebeneinander passt der
        Nebenknopf nicht in eine Zeile, ein nacktes „Verwerfen“ ist ausgeschlossen (blatt.js). Darum untereinander, Speichern oben über die volle Breite."""
        self.assertIn("flex-direction:column", regel("body[data-design=web] #tag-daneben>.card>.knoepfe"))

    def test_planblatt_art_am_handy_zwei_spalten(self):
        """D16: Vier lange Arten brachen am Handy 3+1 um, „Sonderurlaub“ stand allein über die volle Breite; jetzt ein Raster mit 2 gleichen Spalten."""
        art = regel("#pl-art")
        self.assertIn("display:var(--plan-art-raster,flex)", art)
        self.assertIn("--plan-art-raster:grid", regel("body[data-design=handy]"))
        self.assertIn("grid-template-columns:repeat(auto-fit,minmax(min(100%,9em),1fr))", art)   # 2 Spalten, bei großer Schrift eine (200 %: „Erholungsurlaub“ ragte in den Nachbarn)

    def test_ueber_app_nur_am_handy_eingerueckt(self):
        """D39: Im Web hat die Karte schon ihren Innenabstand; die 16 px Einrückung gelten nur am Handy (Karte ohne Innenabstand)."""
        self.assertEqual("margin:0var(--kasten-einzug,0px)var(--a-2)", regel(".card>.ueber-app"))
        self.assertIn("--kasten-einzug:var(--a-4)", regel("body[data-design=handy]"))
        self.assertNotIn("--kasten-einzug", regel("body[data-design=web]"))

class MenueLetzteZeileOhneLinie(unittest.TestCase):
    """D40: Die letzte Zeile des Menüs hat auch am Handy keine Linie (sonst Doppellinie über dem Fuß)."""

    def test_regel_schlaegt_die_handy_linie(self):
        """Die Handy-Regel hat (0,2,2); die Ausnahme für die letzte Zeile braucht mehr, darum mit body[data-design] davor."""
        css = lesen("grundlage.css")
        self.assertIn("body[data-design] .menue :is(a,button):last-child{border-bottom:0}", css)
        self.assertIn("body[data-design=handy] .menue :is(a,button){padding:14px 16px;margin:0;border-bottom:.5px solid var(--line)}", css)


if __name__ == "__main__":
    unittest.main()
