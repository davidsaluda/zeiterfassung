# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Funde der Fach-Abnahme Runde 2.7 (Behebe-Team B): Übersicht, Monat, Jahr, Krank.

Die reinen HTML-Bauer laufen in Node mit erfundenen Antworten (nur Anzeige, keine Datenbank); was an vielen Anfragen hängt, prüfen Ausschnitte des Quelltexts."""
import json
import re
import os
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_ui_abwesenheit import node  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


class UebersichtTexte(unittest.TestCase):
    """K4: Rest im Monat wie im HO-Spielraum ausgeschrieben, Prozentzeichen nicht vom Wert getrennt."""

    def setUp(self):
        """Holt den Rumpf von seiteStart aus seiten/start.js."""
        self.rumpf = "".join(block(lesen("seiten/start.js"), k) for k in ("async function seiteStart(", "function quoteZahlenMonat(", "function quoteZahlenJahr("))   # Zahlen der Quote-Karten seit Plan 09.12.2026 in eigenen Funktionen

    def test_rest_tage_ausgeschrieben(self):
        self.assertNotIn("rest_tage} T ", self.rumpf)
        self.assertIn("(${einheitFest(tage(ho.monat_block.rest_tage))} und ${einheitFest(ho.monat_block.rest_tage_std)})", self.rumpf)

    def test_luft_mit_geschuetztem_leerzeichen(self):
        self.assertIn("Luft bis ${jp.grenze ?? KONFIG.ho_grenze}\\u00a0%", self.rumpf)


KRANK = {"jahr": 2026, "kranktage": 3, "krank_start": 1, "attest": 0, "ohne_attest": 2, "im_dienst": 1, "attest_fehlt": 0, "liste": [], "phasen": []}


@MIT_NODE
class KrankStartwerte(unittest.TestCase):
    """M2: Kranktage aus den Startwerten haben eine eigene Kachel, damit die Kacheln aufgehen (Startwert + mit Attest + ohne Attest = Kranktage)."""

    def krank(self, **anders) -> str:
        """Rendert die Seite Krank für 2026 mit geänderten Werten und liefert das HTML."""
        return node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": {**KRANK, **anders}})

    def test_kachel_aus_startwerten(self):
        html = self.krank()
        self.assertIn("<span>aus Startwerten</span><b>1</b>", html)
        self.assertLess(html.index("Kranktage 2026"), html.index("aus Startwerten"))
        self.assertLess(html.index("aus Startwerten"), html.index("mit Attest"))

    def test_ohne_startwerte_keine_kachel(self):
        self.assertNotIn("aus Startwerten", self.krank(krank_start=0, kranktage=2))

    def test_uebersicht_nennt_startwerte_und_im_dienst_getrennt(self):
        zusatz = node("seiten/start.js", f"krankKachelZusatz({json.dumps(KRANK)})")
        # eine Angabe je Zeile, keine bricht in sich um (24.11.2026): „davon 1 aus“ / „Startwerten“ war am Handy getrennt
        stueck = '<span class="am-stueck">{}</span>'.format
        self.assertEqual(zusatz, "<br>".join([stueck("1 aus Startwerten"), stueck("0 mit Attest"), stueck("1 im Dienst") + " " + stueck("(kein Kranktag)")]))

    def test_uebersicht_ohne_startwerte(self):
        kr = {**KRANK, "krank_start": 0, "attest": 2}
        zusatz = node("seiten/start.js", f"krankKachelZusatz({json.dumps(kr)})")
        self.assertEqual(re.sub(r"<[^>]+>", "", zusatz.replace("<br>", "|")), "2 mit Attest|1 im Dienst (kein Kranktag)")

    def test_uebersicht_nutzt_den_zusatz(self):
        self.assertIn("tage(kr.kranktage)), krankKachelZusatz(kr)", block(lesen("seiten/start.js"), "async function seiteStart("))


NULL_SUMME = {"quote": None, "ho_tage": 0, "dst_tage": 0, "urlaub": 0, "soll_tage": 0}
NULL_TEXT = {"quote": "–", "ho": "00:00", "dst": "00:00", "ist": "00:00"}
START = {"ab": "2026-03-01", "ho_min": 600, "dst_min": 300, "urlaub": 2, "gleittage": 0, "krank": 1, "kind_krank": 0}


def jahr_antwort(start=START) -> dict:
    """Erfundene Antwort von GET /jahr/2026: Januar und Februar vor „Erfassung gültig ab“ (01.03.), ab März je ein Büro-Tag."""
    monate = [{"monat": m, "name": n, "rot": False, "vor_beginn": bool(start) and m < 3,
               "summe": NULL_SUMME if start and m < 3 else {**NULL_SUMME, "quote": 0, "dst_tage": 1, "soll_tage": 20},
               "text": NULL_TEXT if start and m < 3 else {**NULL_TEXT, "quote": "0,00 %", "dst": "08:00", "ist": "08:00"}}
              for m, n in enumerate(["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"], 1)]
    return {"jahr": 2026, "monate": monate, "rot": False, "gesamt": {"quote": 0.1, "ho_tage": 0, "dst_tage": 10, "urlaub": 2, "soll_tage": 200, "start": start},
            "text": {"quote": "10,00 %", "ho": "10:00", "dst": "85:00", "ist": "95:00"}}


@MIT_NODE
class JahrVorBeginn(unittest.TestCase):
    """M3: Monate vor „Erfassung gültig ab“ sagen es sichtbar (nicht nur grau), eine Zeile „Startwerte bis …“ steht vor der Summe, damit sie aufgeht."""

    def jahr(self, modus="grenze", start=START) -> str:
        """Rendert die Seite Jahr 2026 mit Homeoffice-Modus und Start der Erfassung nach Wahl und liefert das HTML."""
        return node("seiten/jahr.js", "seiteJahr()", {"GET /jahr/2026": jahr_antwort(start)}, konfig={"ho_modus": modus, "module_aus": ["gleitzeit"]},
                    vorher=lesen("bausteine/gleitzeit_verlauf.js") + lesen("bausteine/formate.js"))

    def test_monat_vor_beginn_sichtbar(self):
        html = self.jahr()
        self.assertEqual(html.count('<td colspan="8">Jan–Feb: vor Beginn der Erfassung</td>'), 1)   # eine Zeile für alle Monate davor (UX-Prüfung 05.12.2026)
        self.assertNotIn('<span class="sr">, vor Beginn', html)
        self.assertNotIn("Grau = ", html)

    def test_startwerte_vor_der_summe(self):
        html = self.jahr()
        zeile = '<tr class="start-zeile"><td colspan="2">Startwerte bis 28.02.2026</td><td>10:00</td><td>05:00</td><td class="t">–</td><td class="t">–</td><td class="u">2</td><td>–</td></tr>'
        self.assertIn(zeile, html)
        self.assertLess(html.index("Dez</td>"), html.index(zeile))
        self.assertLess(html.index(zeile), html.index("<b>Summe</b>"))

    def test_ein_ort(self):
        html = self.jahr("kein")
        self.assertEqual(html.count('<td colspan="4">Jan–Feb: vor Beginn der Erfassung</td>'), 1)
        self.assertIn('<tr class="start-zeile"><td>Startwerte bis 28.02.2026</td><td>15:00</td><td>2</td><td>–</td></tr>', html)

    def test_ohne_startwerte_keine_zeile(self):
        html = self.jahr(start=None)
        self.assertNotIn("Startwerte", html)
        self.assertNotIn("vor Beginn der Erfassung", html)


class MonatRasterZuerst(unittest.TestCase):
    """M1 (Vorgabe 19.11.2026): im Monat zuerst Raster bzw. Liste mit dem Schalter, darunter die Kennzahlen; zweispaltig steht das Raster links."""

    def test_raster_vor_kennzahlen(self):
        rumpf = block(lesen("seiten/monat.js"), "async function seiteMonat(")
        self.assertLess(rumpf.index('<div class="rechts">'), rumpf.index('<div class="links">'))
        self.assertLess(rumpf.index("${umschalter}"), rumpf.index("${kopf}"))   # Kopf der Monatsübersicht (monatKopfHtml)

    def test_zwei_spalten_raster_links(self):
        self.assertIn("@media (min-width:1512px){body[data-design=web][data-seite=monat] .monat-grid{grid-template-columns:minmax(0,1fr) 380px}}",
                      lesen("seiten/monat.css"))

    def test_zustand_prueft_reihenfolge(self):
        with open(os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende", "monat.mjs"), encoding="utf-8") as f:
            self.assertIn("Kennzahlen stehen über dem Raster", f.read())


class LeerKarteMitRand(unittest.TestCase):
    """K3: Am Handy hat die Karte „Noch nichts eingetragen“ der Zeit-Reiter (Monat, Woche, Tag) keinen Innenrand (Handy-Karten haben padding 0),
    „Heute eintragen“ stieß 1 px an den Kartenrand."""

    def test_karte_hat_eigene_klasse(self):
        self.assertIn('<div class="card leer zeit-leer">', block(lesen("bausteine/tagblatt.js"), "function zeitLeerHtml("))

    def test_innenrand_am_handy(self):
        self.assertIn("body[data-design=handy] .card.zeit-leer{padding:24px 16px}", lesen("seiten/monat.css"))


class KachelLinkTippflaeche(unittest.TestCase):
    """M4: Der Titel-Link einer Kachel ist am Handy 13 bis 18 px hoch. Getippt wird zwar die ganze Kachel (::after), der Link selbst bekommt aber
    44 px Höhe, ohne die Kachel zu vergrößern (negativer Rand); je Kachel bleibt es ein Link, der Fokusrahmen zeigt die ganze Kachel."""

    def setUp(self):
        """Liest die Stile der Startseite."""
        self.css = lesen("seiten/start.css")

    def test_link_mindestens_44_px(self):
        """Höhe und Breite je 44 px (Runde 2.8: das Etikett „Urlaub“ ohne Großbuchstaben war nur 40 px breit)."""
        self.assertIn(".kachel-link{color:inherit;text-decoration:none;display:inline-flex;align-items:center;min-height:44px;min-width:44px;margin-block:calc((1lh - 44px) / 2)}", self.css)

    def test_ganze_kachel_bleibt_klickbar(self):
        self.assertIn('.kachel-link::after{content:"";position:absolute;inset:0;', self.css)

    def test_fokus_rahmt_die_kachel(self):
        """Seit Runde 2.8 setzt die Grundlage den Ring an die Kachel (:has); die Seite nimmt ihn nur dann vom Link, sonst gäbe es zwei Ringe."""
        self.assertIn("@supports selector(:has(a)){.kachel-link:focus-visible{outline:none}}", self.css)
        self.assertIn("@supports selector(:has(a)){.kachel.klickbar:has(.kachel-link:focus-visible){outline:var(--fokus-ring)", lesen("grundlage.css"))


if __name__ == "__main__":
    unittest.main()
