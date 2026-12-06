# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Funde aus dem Bilder-Ansehen der Runde 2.9 D4d, Team bfc (Tag, Monat, Woche, Jahr, Stempeluhr).

Eigene Datei, weil andere Teams parallel an den übrigen test_design*.py anfügen."""
import json
import os
import re
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import alle_stile, bloecke, seiten_css  # noqa: E402
from webtext import lesen  # noqa: E402
from test_ui_zeit import STUBS, TAGBLATT, node, tag  # noqa: E402

KNOEPFE = "body[data-design=web]#tag-daneben>.card>.knoepfe"


class StempelBannerZeit(unittest.TestCase):
    """Fund 9: Die laufende Zeit im Banner ist ein <b> im Banner mit Gewicht 600; „bolder“ machte daraus 900, die Nullen liefen am Handy zu."""

    def test_gewicht_fest(self):
        self.assertIn("font-weight:700", "".join(bloecke(alle_stile(), "#stempel-bannerb")))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class TageskarteZukunft(unittest.TestCase):
    """Fund 16: Ein Tag nach heute zählt im Kern noch nicht zum Saldo (bericht.woche: Soll nur bis heute).
    Die Zeile darunter zeigt darum keinen Saldo; die Karte darüber zeigte −08:00."""

    def karte(self, **mehr):
        """Rendert die Tageskarte für den 19.11.2026 mit 8 Stunden Soll und Arbeit plus den Angaben aus mehr und liefert das HTML."""
        t = tag("2026-11-19", soll_min=480, arbeit_min=480, **mehr)
        return node(TAGBLATT, "tagKarteHtml(" + json.dumps(t) + ", saldoKlasse, 'Do 19.11.')", vorher=STUBS)

    def test_zukunft_ohne_saldo(self):
        html = self.karte(zukunft=True)
        self.assertIn("<span>Soll</span><b>08:00</b>", html)
        self.assertNotIn("Saldo", html)

    def test_heute_mit_saldo(self):
        self.assertIn("<span>Saldo</span>", self.karte(zukunft=False))


class TagSpalteMehrDarunter(unittest.TestCase):
    """Funde 10/21: Tag rechts daneben (1280 × 900). Vermerk und „Zeiten geprüft“ liegen in der rollenden Karte unter der festen Knopfzeile;
    die Linie allein sah gleich aus, ob darunter etwas kommt oder nicht, und die weiße Zeile endete eingerückt an der Rundung der Glas-Karte."""

    def setUp(self):
        """Holt aus allen Stilen die Regeln für die Knöpfe."""
        self.knoepfe = "".join(bloecke(alle_stile(), KNOEPFE))

    def test_zeile_ueber_ganze_breite(self):
        """Die deckende Fläche reicht bis an den Rand der Karte; deren Rundung schneidet sie (overflow der Karte)."""
        self.assertIn("margin-inline:calc(-1*var(--karte-innen));padding-inline:var(--karte-innen)", self.knoepfe)

    def test_verlauf_nur_wenn_mehr_kommt(self):
        """Über der Zeile verläuft der Inhalt in ihre Farbe, solange die Karte nicht ganz unten ist; ohne Rollbereich (kurzes Formular) gibt es
        keine Zeitleiste und keinen Verlauf. Ein Verlauf statt eines Schattens: Schwarz war auf der dunklen Karte nicht zu sehen."""
        css = alle_stile()
        verlauf = "".join(bloecke(css, KNOEPFE + "::before"))
        for teil in ("background:linear-gradient(transparent,var(--card-fest))", "pointer-events:none", "animation-timeline:scroll(nearest)"):
            with self.subTest(teil=teil):
                self.assertIn(teil, verlauf)
        self.assertIn("@keyframesmehr-darunter{to{opacity:0}}", css)


class JahrKopfLuft(unittest.TestCase):
    """Fund 12: „URL“ und „SOLL“ standen bei 375 px 4 px auseinander (übrige Köpfe rund 12 px). Die zwei Spalten bekommen je 1 % mehr,
    genommen von T HO (höchstens drei Ziffern) und T Büro; HO behält 15 %, ein Jahr mit Homeoffice hat vierstellige Stunden („1360:00“).
    Büro bekommt 1 % von T Büro (02.12.2026): seit die Schrift auf ganze Pixel aufrundet (360 px: 12 statt 11,16 px), lag „1359:59“ über „1360:00“."""

    def test_breiten(self):
        breiten = [int(b) for b in re.findall(r"table\.jahr-tab th:nth-child\(\d\)[^{]*\{width:(?:var\(--jt\d,)?(\d+)%", seiten_css(["jahr"]))]
        self.assertEqual(breiten, [14, 17, 15, 15, 9, 11, 9, 10])


class JahrGrosseSchrift(unittest.TestCase):
    """Befund der Design-Prüfung 25.11.2026: Bei Schrift 130 % am Handy stießen die Köpfe und Werte der Jahrestabelle aneinander, „Summe“ lag über
    der Quote. Wird die Tabelle gemessen an ihrer Schrift zu schmal, fallen die Spalten T HO, T Büro und Url weg (die Jahressummen stehen in der Karte
    darüber); Url nur in der Tabelle mit Ort (mit Spalten T), die Tabelle „Ist“ hat genug Platz. Seitlich laufen ließ die Prüfung nicht zu (abgeschnitten)."""

    def test_tage_spalten_markiert(self):
        js = lesen("seiten/jahr.js")
        self.assertIn("""["T <br>HO", ' class="t"'], ["T <br>Büro", ' class="t"']""", js)                # Kopf über tabelleHtml (Einheitlichkeit P3)
        self.assertIn('<td class="t">${s.ho_tage}</td><td class="t">${s.dst_tage}</td>', js)
        self.assertIn("""["Url", ' class="u"']""", js)
        self.assertIn('<td class="u">${s.urlaub}</td>', js)
        self.assertIn('<td class="u">${st.urlaub}</td>', js)

    def test_spalten_fallen_bei_grosser_schrift_weg(self):
        css = seiten_css(["jahr"])
        self.assertIn(".jahr-tbl{container:jahrtab/inline-size}", css)
        regel = re.search(r"@container jahrtab \(max-width:([\d.]+)em\)\{(.*?)\}\s*$", css, re.M)
        self.assertIsNotNone(regel)
        self.assertIn(".jahr-tab .t,body .jahr-tbl .jahr-tab:has(.t) .u{display:none}", regel.group(2))
        # Keine Spaltenbreiten in der Abfrage: Die Prüfung schreibt Werte aus @container-Regeln vor dem Bild als px fest, Prozent würden so
        # auch bei normaler Schrift zu px gerundet und verschöben die Tabelle (gemessen 25.11.2026, handy-375-dunkel). Darum nur Variablen
        # (bei normaler Schrift leer), die die Breiten der fünf sichtbaren Spalten auf 100 % setzen. Ohne sie blieb rechts ein leerer Streifen:
        # Die Zeile „vor Beginn der Erfassung“ (colspan 7) legt Spalten an, die bei ausgeblendeten Köpfen keine Breite haben (Bild 25.11.2026).
        self.assertNotIn("width:", regel.group(2))
        breiten = dict((int(n), int(b)) for n, b in re.findall(r"--jt(\d):(\d+)%", regel.group(2)))
        self.assertEqual(sorted(breiten), [1, 2, 3, 4, 8])
        self.assertEqual(sum(breiten.values()), 100, breiten)
        # Festes Tabellen-Layout übernahm die Breiten aus der Abfrage nicht in jedem Lauf (2 von 20 Messungen bei 130 %, 25.11.2026)
        self.assertIn("table.jahr-tab{table-layout:auto;", regel.group(2))
        for n in breiten:
            self.assertRegex(css, rf"table\.jahr-tab th:nth-child\({n}\)[^{{]*\{{width:var\(--jt{n},\d+%\)")

    def test_erklaerung_faellt_mit_den_spalten_weg(self):
        """Fallen T HO, T Büro und Url bei großer Schrift weg, erklärt der Satz unter der Tabelle sie nicht mehr: Er steht im selben Container
        (.jahr-tbl) und der Teil zu den Tagen trägt dieselbe Klasse t, die dieselbe Regel ausblendet."""
        js = lesen("seiten/jahr.js")
        self.assertIn('huelle: "jahr-tbl", nach: erklaerung', js)            # Satz im Container der Tabelle (tabelleHtml, Option nach), nicht dahinter
        self.assertIn('<span class="t">T HO = Tage nur im Homeoffice, T Büro = Tage im Büro', js[js.index("const erklaerung ="):])
        css = seiten_css(["jahr"])
        regel = re.search(r"@container jahrtab \(max-width:[\d.]+em\)\{(.*?)\}\s*$", css, re.M)
        self.assertIn("body .jahr-tbl .hinweis .t", regel.group(1).split("{display:none}")[0])

    def test_keine_ausnahme_fuer_grosse_schrift(self):
        """Keine Ausnahme mehr für abgeschnittene Köpfe der Jahrestabelle: Schrift 130 % blendet Spalten aus (Lauf 25.11.2026 mit --ohne-ausnahme:
        0 Befunde bei handy-375-schrift130-dunkel), und Web 360 px gibt es seit der Verschlankung nicht mehr (unter 900 px gilt das Handy-Design)."""
        with open(os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs"), encoding="utf-8") as f:
            self.assertNotIn("Kopf der Jahrestabelle", f.read())

if __name__ == "__main__":
    unittest.main()
