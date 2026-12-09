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
from webtext import block, lesen  # noqa: E402

MONAT = "body[data-seite=monat]"
HOREST = "body[data-seite=horest]"
PROGNOSE = {"jahr": 2031, "status": "ok", "quote_ende": "70,00 %", "reserve": "40:00", "reserve_tage": 5, "noetig": "00:00", "noetig_tage": 0,
            "noetig_je_woche": 0, "restwochen": 2, "rate": 1, "rate_auto": 1, "rate_hand": False, "auto_quote": "70,00 %", "auto_rot": False,
            "auto_buero_tage": 1, "ohne_daten": False, "buero_reicht_nicht": False,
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


class PrognoseKaestenStil(unittest.TestCase):
    """Etikett oben (Monat, Spielraum), Jahres-Prognose im Monat ohne inneres Etikett über die volle Breite."""

    def test_etikett_oben_spalte(self):
        """Kasten mit Klasse „oben“ (Monat) und der Jahres-Kasten im Spielraum stehen als Spalte, Text über die ganze Breite."""
        for css, auswahl in ((seite("monat"), ".prognose.oben"), (seite("horest"), HOREST + ".prognose")):
            with self.subTest(auswahl=auswahl):
                inhalt = regel(css, auswahl)
                self.assertIn("flex-direction:column", inhalt)
                self.assertIn("align-items:stretch", inhalt)

    def test_jahres_prognose_im_monat_ohne_etikett(self):
        """Aufgeklappt nennt die Zusammenfassung schon „Jahres-Prognose 2026“; das innere Etikett „Jahr 2026“ fällt weg."""
        self.assertIn("display:none", regel(seite("monat"), MONAT + "details.jp-auf>.prognose>span"))

    def test_werte_am_stueck(self):
        """Fette Werte im Kasten („556:01 Std.“) und die Werte der Spielraum-Zeilen („00:00 · 0 Tage“) brechen nie in sich um."""
        self.assertIn("white-space:nowrap", regel(seite("horest"), HOREST + ".prognoseb"))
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

    def test_steuer_stunden_je_zeile(self):
        """Steuer: Stunden Homeoffice und Büro je eine Zeile, Zahl und „Std.“ fest verbunden; „(2 Tage)“ am Stück."""
        js = quelle("steuer")
        self.assertIn("${esc(s.ho_stunden)}\\u00a0Std. Homeoffice<br>${esc(s.dst_stunden)}\\u00a0Std. Büro", js)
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
