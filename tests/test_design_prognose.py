# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Prognose-Kästen (Monat, Jahres-Prognose im Monat, Spielraum) und Umbruch der Seiten außer der Übersicht (Entscheidung des Entwicklers, 24.11.2026).

Eigene Datei, weil andere Teams parallel an test_design.py und test_webapp.py arbeiten."""
import json
import os
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import WEB, bloecke, norm, seiten_css  # noqa: E402
from test_webapp import js_ausfuehren  # noqa: E402
from test_uebersicht_kacheln import node, text  # noqa: E402
from webtext import block, lesen  # noqa: E402

MONAT = "body[data-seite=monat]"
PROGNOSE = {"jahr": 2031, "status": "ok", "quote_ende": "70,00 %", "reserve": "40:00", "reserve_tage": 5, "noetig": "00:00", "noetig_tage": 0,
            "noetig_je_woche": 0, "restwochen": 2, "rate": 1, "rate_auto": 1, "rate_hand": False, "auto_quote": "70,00 %", "auto_rot": False,
            "auto_buero_tage": 1, "ohne_daten": False, "ende_offen": False, "buero_reicht_nicht": False,
            "varianten": [{"rate": r, "quote": "75,00 %", "rot": False} for r in range(6)]}


def seite(name: str) -> str:
    """Normalisierte Stile der Seite name (seiten/<name>*.css)."""
    return norm(seiten_css([name]))


def regel(css: str, auswahl: str) -> str:
    """Inhalt aller Regeln mit genau dieser Auswahl (ohne Leerraum geschrieben)."""
    return "".join(bloecke(css, auswahl))


def quelle(name: str) -> str:
    """Unveränderter Text von seiten/<name>.js."""
    with open(os.path.join(WEB, "seiten", name + ".js"), encoding="utf-8") as f:
        return f.read()


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class MonatPrognoseZeilen(unittest.TestCase):
    """Kasten „Prognose“ im Monat: Etikett oben, jede Aussage in eigener Zeile, nicht mit „·“ aneinandergehängt."""

    def html(self, **anders):
        """Der Kasten als HTML, mit node aus dem Bündel gezeichnet."""
        return js_ausfuehren(("prognoseHtml",), "const KONFIG = {ho_grenze: 80};", f"prognoseHtml({json.dumps({**PROGNOSE, **anders})})")

    def test_aussagen_je_zeile(self):
        """Tempo und Satz stehen in zwei Absätzen; der Satz hängt nicht mehr mit „·“ am Tempo."""
        html = self.html()
        self.assertIn('<p>Bei diesem Tempo: <b class="">70,00 %</b></p>', html)
        self.assertIn("<p>Alle restlichen Tage im Homeoffice wären möglich (dann 75,00 %).</p>", html)
        self.assertNotIn("</b> · ", html)

    def test_etikett_oben(self):
        """Der Kasten trägt die Klasse „oben“: das Etikett steht über dem Text, nicht links daneben."""
        self.assertIn('class="prognose ok oben"', self.html())


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class PrognoseOhneDaten(unittest.TestCase):
    """Ohne gearbeiteten Tag (ohne_daten) gibt es kein Tempo: „Bei diesem Tempo“ und die Jahres-Prognose mit „Automatisch“ zeigen „–“ statt einer
    Quote aus der Annahme RATE_OHNE_DATEN (Sichtung 16.12.2026, leere Datenbank: 75,56 % und 78,62 %). Eine Zahl von Hand bleibt eine Annahme mit Wert."""
    LEER = {"ohne_daten": True, "ende_offen": True, "auto_quote": "75,56 %", "auto_rot": True, "quote_ende": "78,62 %", "status": "ueber"}
    TEILE = ("bueroWahlHtml", "jahresPrognoseHtml", "prognoseHtml", "jahresPrognoseAufklapp")

    def js(self, aufruf: str, **anders):
        """Ergebnis von aufruf(p) mit der Prognose p = PROGNOSE mit anders, aus dem Bündel gezeichnet."""
        vorab = "const KONFIG = {ho_grenze: 80}; let jpOffen = false;"
        return js_ausfuehren(self.TEILE, vorab, f"{aufruf}({json.dumps({**PROGNOSE, **anders})})")

    def test_monat_tempo_strich(self):
        html = self.js("prognoseHtml", **self.LEER)
        self.assertIn('<p>Bei diesem Tempo: <b class="">–</b></p>', html)
        self.assertNotIn("75,56 %", html)

    def test_jahres_prognose_strich(self):
        html = self.js("jahresPrognoseAufklapp", **self.LEER)
        self.assertIn('Jahres-Prognose 2031</span><b class="">–</b></summary>', html)
        self.assertNotIn("78,62 %", html)
        self.assertNotIn("(automatisch)", html)
        self.assertIn("Noch kein gearbeiteter Tag", html)
        self.assertIn('class="prognose offen"', html)         # neutral statt Ampel-Farbe: ohne Tempo gibt es keine Aussage

    def test_von_hand_mit_wert(self):
        html = self.js("jahresPrognoseAufklapp", **{**self.LEER, "ende_offen": False}, rate_hand=True)
        self.assertIn('<b class="rot">78,62 %</b></summary>', html)

    def test_eine_quelle_ende_offen(self):
        """Offen ist, was der Kern als ende_offen meldet (B, Entscheidung der Leitung 17.12.2026), keine eigene Regel aus ohne_daten und rate_hand."""
        self.assertIn('<b class="">–</b></summary>', self.js("jahresPrognoseAufklapp", ende_offen=True, status="ueber"))
        self.assertIn('<b class="rot">78,62 %</b></summary>', self.js("jahresPrognoseAufklapp", **{**self.LEER, "ende_offen": False}))

    def test_tempo_von_hand_ohne_daten_strich(self):
        """„Bei diesem Tempo“ ist immer Automatisch: ohne gearbeiteten Tag „–“, auch wenn eine Zahl von Hand gewählt ist (ende_offen falsch)."""
        html = self.js("prognoseHtml", **{**self.LEER, "ende_offen": False}, rate_hand=True)
        self.assertIn('<p>Bei diesem Tempo: <b class="">–</b></p>', html)

    def test_monat_kasten_ohne_ampel(self):
        """Kasten „Prognose“ im Monat ohne Ampel-Farbe, solange die Quote am Ende offen ist (C, wie jahresPrognoseHtml)."""
        self.assertIn('class="prognose offen oben"', self.js("prognoseHtml", **self.LEER))
        self.assertIn('class="prognose ueber oben"', self.js("prognoseHtml", **{**self.LEER, "ende_offen": False}, rate_hand=True))

    def test_jahres_kasten_ohne_ampel(self):
        """Aufgeklappte Jahres-Prognose ohne Tempo: neutral („offen“) statt der grünen Grundfarbe von .prognose ohne Klasse (Sichtung 17.12.2026)."""
        self.assertIn('class="prognose offen"', self.js("jahresPrognoseHtml", **self.LEER))
        self.assertIn('class="prognose ueber"', self.js("jahresPrognoseHtml", **{**self.LEER, "ende_offen": False}, rate_hand=True))

    def test_wahl_ohne_tempo(self):
        """Kacheln „Büro pro Woche“ ohne Tempo (E): keine Kachel gewählt, „Automatisch (noch kein Tempo)“ statt der Annahme 1 Büro-Tag."""
        html = self.js("bueroWahlHtml", **self.LEER)
        self.assertNotIn(" gew", html.split('class="auto-knopf')[0])
        self.assertIn(">Automatisch (noch kein Tempo)</button>", html)
        self.assertIn('class="auto-knopf gew"', html)

    def test_wahl_mit_tempo_oder_von_hand(self):
        """Gegenprobe: mit Tempo oder einer Zahl von Hand ist die passende Kachel gewählt, „Automatisch“ nennt die Annahme."""
        self.assertIn("Automatisch (1 Tag Büro, nach deinem Jahr)", self.js("bueroWahlHtml"))
        self.assertIn('class=" gew"', self.js("bueroWahlHtml"))
        self.assertIn('class=" gew"', self.js("bueroWahlHtml", **{**self.LEER, "ende_offen": False}, rate_hand=True))

    def test_wahl_von_hand_ohne_daten(self):
        """Ohne gearbeiteten Tag und mit Zahl von Hand: „Automatisch“ nennt kein Tempo (die 1 wäre nur RATE_OHNE_DATEN), die Kachel bleibt gewählt."""
        html = self.js("bueroWahlHtml", **{**self.LEER, "ende_offen": False}, rate_hand=True)
        self.assertIn(">Automatisch (noch kein Tempo)</button>", html)
        self.assertIn('class="auto-knopf "', html)
        self.assertNotIn("nach deinem Jahr", html)
        self.assertIn('class=" gew"', html)

    def test_wahl_von_hand_mit_daten(self):
        """Gegenprobe: mit gearbeiteten Tagen nennt „Automatisch“ auch bei einer Zahl von Hand den Schnitt des Jahres."""
        self.assertIn(">Automatisch (1 Tag Büro, nach deinem Jahr)</button>", self.js("bueroWahlHtml", rate_hand=True))

    def test_mit_daten_unveraendert(self):
        self.assertIn('<b class="">70,00 %</b></summary>', self.js("jahresPrognoseAufklapp"))

    def test_start_prognose_strich(self):
        """Übersicht, Karte Jahr: ist die Quote am Ende offen (ende_offen), keine „Prognose Jahresende“, sondern HO und Büro; sonst die Prognose."""
        ja = {"text": {"ho": "1:00", "dst": "2:00"}, "jahr_prognose": {**PROGNOSE, **self.LEER}}
        self.assertEqual(text(node(f"quoteZeilen(quoteZahlenJahr({json.dumps(ja)}))")), "1:00 HO · 2:00 Büro")
        ja["jahr_prognose"]["ende_offen"] = False
        self.assertTrue(text(node(f"quoteZeilen(quoteZahlenJahr({json.dumps(ja)}))")).startswith("Prognose Jahresende 78,62 %"))


class PrognoseKaestenStil(unittest.TestCase):
    """Etikett oben (Monat, Spielraum), Jahres-Prognose im Monat ohne inneres Etikett über die volle Breite."""

    def test_etikett_oben_spalte(self):
        """Kasten mit Klasse „oben“ (Monat) steht als Spalte, Text über die ganze Breite (der Spielraum hat seit D14, 12.12.2026, keinen Kasten mehr)."""
        for css, auswahl in ((seite("monat"), ".prognose.oben"),):
            with self.subTest(auswahl=auswahl):
                inhalt = regel(css, auswahl)
                self.assertIn("flex-direction:column", inhalt)
                self.assertIn("align-items:stretch", inhalt)

    def test_jahres_prognose_im_monat_ohne_etikett(self):
        """Aufgeklappt nennt die Zusammenfassung schon „Jahres-Prognose 2026“; das innere Etikett „Jahr 2026“ fällt weg."""
        self.assertIn("display:none", regel(seite("monat"), MONAT + "details.jp-auf>.prognose>span"))

    def test_werte_am_stueck(self):
        """Fette Werte im Kasten („556:01 Std.“) und die Werte der Spielraum-Zeilen („00:00 · 0 Tage“) brechen nie in sich um."""
        self.assertIn("white-space:nowrap", regel(seite("horest"), ".spiel.zeile>b"))
        self.assertIn("white-space:nowrap", regel(seite("monat"), MONAT + ".prognoseb"))


class UmbruchSeiten(unittest.TestCase):
    """Eine Angabe je Zeile, Zahl und Einheit nie getrennt."""

    def test_marke_im_monat_eine_zeile(self):
        """Seit 25.11.2026 (K7) steht der Text auch am Handy neben dem Ring wie im Jahr: Die Marke darf zwischen den Wörtern umbrechen,
        „80-%-Grenze“ bleibt am Stück (letztesWortAmStueck); der Text wird nicht mehr so breit wie sein längstes Stück (das schob ihn unter den Ring)."""
        css = seite("monat")
        self.assertNotIn("white-space:nowrap", regel(css, MONAT + ".hero.txt.chip"))
        self.assertNotIn("min-width:min-content", regel(css, MONAT + ".hero.txt"))
        self.assertIn('<span class="am-stueck">$1</span>', lesen("seiten/monat.js"))

    def test_steuer_tage_am_stueck(self):
        """Steuer: „(2 Tage)“ am Stück. Die Stunden stehen seit D22 nur in den Zeilen, nicht im Kasten der Quote (Steuer.test_werte_nur_einmal)."""
        js = quelle("steuer")
        self.assertIn('<span class="am-stueck">(${anzahl(z.tage, "Tag", "Tage")})</span>', js)

    def fest(self, *texte) -> list:
        """Texte nach dem Durchlauf von beschriften (zahlVorProzentFest) mit node, ohne Browser: ein Textknoten je Text."""
        vorab = ("const NodeFilter = {SHOW_TEXT: 4}; const knoten = " + json.dumps([{"data": t} for t in texte]) + ";"
                 " const document = {createTreeWalker: () => { let i = 0; return {nextNode: () => knoten[i++] || null}; }};")
        return js_ausfuehren(("ZAHL_VOR_PROZENT", "ZAHL_VOR_EINHEIT", "WERTPAAR", "SPANNE", "ORDNUNGSZAHL", "STUNDEN_GRENZE", "festText", "zahlVorProzentFest"), vorab, "(zahlVorProzentFest(null), knoten.map(k => k.data))")

    def test_zahl_und_einheit_fest_verbunden(self):
        """Jahres-Prognose „(69 Tage)“, „2,4 Tage“, Sync „alle 15 Minuten“, „08:00 Std.“: geschütztes Leerzeichen zwischen Zahl und Einheit."""
        self.assertEqual(self.fest("Noch (69 Tage) HO-Luft", "2,4 Tage Büro", "alle 15 Minuten", "08:00 Std.", "76,20 %", "1 Tag", "3 Arbeitstage"),
                         ["Noch (69 Tage) HO-Luft", "2,4 Tage Büro", "alle 15 Minuten", "08:00 Std.", "76,20 %", "1 Tag",
                          "3 Arbeitstage"])

    def test_wertpaar_am_stueck(self):
        """„x von y“ und „x bis y“ zwischen zwei Zahlen bleiben eine Zeile („26 von 39“, „0 bis 30 Tage“)."""
        self.assertEqual(self.fest("26 von 39 übrig", "0 bis 30 Tage", "von 08:00 Tagessoll"),
                         ["26 von 39 übrig", "0 bis 30 Tage", "von 08:00 Tagessoll"])

    def test_fehlermeldung_zeitspanne_am_stueck(self):
        """Stempel-Fehler „erlaubt: 00:00 bis 23:59“ brach vor „23:59“: formFehler schützt seine Meldung wie beschriften."""
        self.assertEqual(self.fest("(erlaubt: 00:00 bis 23:59, Format hh:mm)"), ["(erlaubt: 00:00 bis 23:59, Format hh:mm)"])
        self.assertIn("zahlVorProzentFest(box);", block(lesen("app.js"), "function formFehler("))

    def test_zeitspanne_ohne_umbruch_nach_strich(self):
        """Zeitspanne „11:30–13:00“ (Block-Fehler, Konflikt-Knopf, Chip) brach nach dem Strich: Wortverbinder U+2060 hinter dem Strich, nur zwischen Zahlen."""
        self.assertEqual(self.fest("Die Blöcke 08:00–12:00 und 11:30–13:00", "Montag–Freitag"),
                         ["Die Blöcke 08:00–⁠12:00 und 11:30–⁠13:00", "Montag–Freitag"])

    def test_meldung_mit_festen_angaben(self):
        """Fehlerkästen aus meldung() („Jahr 1970 bis 2200, 0 bis 999:59 Stunden“) brachen mitten in der Angabe: meldung nutzt festText."""
        self.assertIn("esc(festText(t))", block(lesen("app.js"), "const meldung"))

    def test_ordnungszahl_am_wort(self):
        """Feiertag-Fehler brach „(1. | Weihnachtstag)“: Ordnungszahl und Wort bleiben zusammen; Datum „31.03. Danach“ bleibt, wie es ist."""
        self.assertEqual(self.fest("Feiertag (1. Weihnachtstag)", "gilt bis 31.03. Danach", "am 3. Oktober"),
                         ["Feiertag (1. Weihnachtstag)", "gilt bis 31.03. Danach", "am 3. Oktober"])

    def test_nur_einheiten(self):
        """Wörter, die nur mit einer Einheit beginnen („5 Tagessoll“), und Zahlen ohne Einheit bleiben unverändert."""
        self.assertEqual(self.fest("5 Tagessoll", "KW 48 2026", "3 Einträge"), ["5 Tagessoll", "KW 48 2026", "3 Einträge"])


if __name__ == "__main__":
    unittest.main()
