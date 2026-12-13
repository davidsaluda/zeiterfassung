# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team kalender: P13 Brückentage nach Datum (Auswahl wie bisher die besten, nur die Anzeige nach „von“) und
P10 Feiertage farbig und mit Namen in allen Kalender-Rastern (Monat, Urlaubsplanung), dazu Farb-Token mit Kontrast AA."""
import json
import os
import re
import shutil
import sys
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_ui_abwesenheit as abwesenheit  # noqa: E402
import test_ui_zeit as zeit  # noqa: E402
from test_akzentfarben import kontrast  # noqa: E402
from webtext import lesen  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht  # noqa: E402
from kern import urlaub as ur  # noqa: E402
from tests import vorlage  # noqa: E402

KARTE_HELL, KARTE_DUNKEL = "#ffffff", "#15171d"     # Kartengrund ohne Glas (--card-fest), der ungünstigste feste Grund der Raster
AA_SCHRIFT, AA_FLAECHE = 4.5, 3.0                   # WCAG AA: Schrift (Tageszahl) und Grafik (gestrichelter Rand)


def schluessel(r: list) -> list:
    """Reihenfolge der Anzeige: erster freier Tag, letzter freier Tag, erster Urlaubstag."""
    return [(v["von"], v["bis"], v["urlaub"][0]) for v in r]


class BrueckentageNachDatum(unittest.TestCase):
    """P13: dieselben Vorschläge wie bisher (die besten BRUECKE_ANZAHL nach Güte), angezeigt nach Datum vom 01.01. bis 31.12."""

    def setUp(self):
        """Regeln ab Werk (Bayern, 24./31.12. frei) und eine leere Wegwerf-Datenbank."""
        self.db = vorlage.standard_db(self)

    def test_bayern_2026_nach_datum(self):
        """Alle 22 Vorschläge 2026 (bis 06.12.2026 mit bis zu 10 Urlaubstagen 25, Entscheidung des Entwicklers: höchstens 6) aufsteigend nach „von“;
        der erste beginnt am 31.12.2025 (Jahreswechsel), der letzte am 24.12.2026."""
        r = bericht.brueckentage(self.db, 2026, date(2026, 1, 1))
        self.assertEqual(len(r), 22)
        self.assertEqual(schluessel(r), sorted(schluessel(r)))
        self.assertEqual((r[0]["von"], r[-1]["von"]), ("2025-12-31", "2026-12-24"))

    def test_erst_die_besten_waehlen_dann_nach_datum(self):
        """Mit nur 6 Plätzen bleiben die 6 besten (Faktor frei je Urlaubstag), nicht die 6 frühesten: 24.12.2026 bis 03.01.2027 (11 für 3)
        ist dabei, 31.12.2025 bis 11.01.2026 (12 für 5) nicht. Angezeigt werden sie nach Datum."""
        with mock.patch.object(ur, "BRUECKE_ANZAHL", 6):
            r = bericht.brueckentage(self.db, 2026, date(2026, 1, 1))
        self.assertEqual([(v["von"], v["bis"], v["tage"]) for v in r], [
            ("2025-12-31", "2026-01-04", 1), ("2025-12-31", "2026-01-06", 2), ("2026-01-03", "2026-01-06", 1),
            ("2026-05-14", "2026-05-17", 1), ("2026-06-04", "2026-06-07", 1), ("2026-12-24", "2027-01-03", 3)])

    def test_jede_jahr_karte_nach_datum(self):
        """Ab November zwei Karten (laufendes und Folgejahr), jede Liste für sich nach Datum; 2027 beginnt mit dem Jahreswechsel aus 2026."""
        for j in (2026, 2027):
            with self.subTest(j=j):
                r = bericht.brueckentage(self.db, j, date(2026, 11, 26))
                self.assertTrue(r)
                self.assertEqual(schluessel(r), sorted(schluessel(r)))
        self.assertLess(bericht.brueckentage(self.db, 2027, date(2026, 11, 26))[0]["von"], "2027-01-01")

    def test_schaltjahr_und_weitere_jahre_nach_datum(self):
        """2028 (Schaltjahr) bis 2030 und ein anderes Bundesland: immer nach Datum."""
        for j in (2028, 2029, 2030):
            with self.subTest(j=j):
                r = bericht.brueckentage(self.db, j, date(j - 1, 1, 1))
                self.assertEqual(schluessel(r), sorted(schluessel(r)))
        konfig.aendern({"bundesland": "NW"}, "rueckwirkend")
        r = bericht.brueckentage(self.db, 2027, date(2026, 11, 26))
        self.assertEqual(schluessel(r), sorted(schluessel(r)))

    def test_ohne_vorschlaege_leer(self):
        """Am 31.12. ist nichts mehr buchbar: leere Liste, kein Fehler."""
        self.assertEqual(bericht.brueckentage(self.db, 2026, date(2026, 12, 31)), [])


def monat_raster(tage: list) -> str:
    """Monats-Raster (seiten/monat.js, rasterHtml) für November 2026 in Node."""
    return zeit.node("seiten/monat.js", f"rasterHtml({json.dumps(zeit.monat_antwort(tage))}, '2026-11-30')", vorher=zeit.MIT_TAGBLATT)


def plan_raster(tage: list) -> str:
    """Raster des Planen-Blatts (bausteine/planblatt.js, planRaster) für November 2026 in Node."""
    return abwesenheit.node("seiten/urlaub.js", f"planRaster({json.dumps({'jahr': 2026, 'monat': 11, 'tage': tage})})")


def zelle(html: str, datum: str) -> str:
    """Der öffnende Tag der Zelle (Monat: data-d, Planung: data-tag) zum Datum."""
    return re.search(rf'<(?:div|button)[^>]*data-(?:d|tag)="{datum}"[^>]*>', html).group(0)


ALLERHEILIGEN = zeit.tag("2026-11-02", feiertag="Allerheiligen", frei=True, soll=False, soll_konto_min=0, saldo_konto_min=0)
EIGENER = zeit.tag("2026-11-03", feiertag="Betriebsausflug", frei=True, soll=False, soll_konto_min=0, saldo_konto_min=0)
FASCHING = zeit.tag("2026-11-04", feiertag="Faschingsdienstag · Soll 4 Std.")         # Soll-Tag mit Text, kein freier Tag
NORMAL = zeit.tag("2026-11-05")


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FeiertagImMonat(unittest.TestCase):
    """P10 Monat: Feiertag und eigener freier Tag mit Klasse feiertag, Name im title, Eintrag in der Legende (nicht nur Farbe)."""

    def test_feiertag_klasse_und_name(self):
        html = monat_raster([ALLERHEILIGEN, NORMAL])
        z = zelle(html, "2026-11-02")
        self.assertRegex(z, r'class="[^"]*\bfeiertag\b')
        self.assertIn('title="Allerheiligen"', z)
        self.assertIn("Feiertag Allerheiligen", z)                        # Screenreader wie bisher
        self.assertNotIn("feiertag", zelle(html, "2026-11-05"))

    def test_eigener_freier_tag_wie_feiertag(self):
        z = zelle(monat_raster([EIGENER]), "2026-11-03")
        self.assertRegex(z, r'class="[^"]*\bfeiertag\b')
        self.assertIn('title="Betriebsausflug"', z)

    def test_faschingsdienstag_kein_feiertag(self):
        self.assertNotRegex(zelle(monat_raster([FASCHING]), "2026-11-04"), r'class="[^"]*\bfeiertag\b')

    def test_gearbeiteter_feiertag_behaelt_art_und_kennzeichen(self):
        t = {**ALLERHEILIGEN, "ho": "04:00", "ist_min": 240, "ist_soll_min": 240}
        z = zelle(monat_raster([t]), "2026-11-02")
        self.assertRegex(z, r'class="kz t-ho feiertag"')

    def test_legende_auch_ohne_arten(self):
        html = monat_raster([ALLERHEILIGEN, NORMAL])
        self.assertIn('class="legende"', html)
        self.assertIn("Feiertag oder freier Tag", html)
        self.assertNotIn("Feiertag oder freier Tag", monat_raster([NORMAL, FASCHING]))

    def test_name_maskiert(self):
        t = {**ALLERHEILIGEN, "feiertag": '"><img src=x onerror=alert(1)>'}
        self.assertNotIn("<img", monat_raster([t]))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FeiertagImPlanenBlatt(unittest.TestCase):
    """P10 Urlaubsplanung: dieselbe Klasse und derselbe Legenden-Eintrag im Raster des Planen-Blatts."""

    def test_feiertag_klasse_name_legende(self):
        html = plan_raster([ALLERHEILIGEN, EIGENER, FASCHING, NORMAL])
        for d, name in (("2026-11-02", "Allerheiligen"), ("2026-11-03", "Betriebsausflug")):
            with self.subTest(d=d):
                self.assertRegex(zelle(html, d), r'class="[^"]*\bfeiertag\b')
                self.assertIn(f'title="{name}"', zelle(html, d))
        self.assertNotIn("feiertag", zelle(html, "2026-11-04"))
        self.assertIn("Feiertag oder freier Tag", html)

    def test_ohne_feiertag_keine_legende(self):
        self.assertNotIn("Feiertag oder freier Tag", plan_raster([NORMAL, FASCHING]))

    def test_legende_erklaert_art_punkte(self):
        """F9: jede vorkommende Art steht einmal mit Punkt (nur Schmuck) und Namen in der Legende, nicht nur als Farbe im Raster."""
        html = plan_raster([{**NORMAL, "art": "gleittag"}, zeit.tag("2026-11-06", art="urlaub"), zeit.tag("2026-11-09", art="urlaub")])
        legende = re.search(r'<div class="legende">.*</div>', html).group(0)
        for art, name in (("gleittag", "Gleittag"), ("urlaub", "Erholungsurlaub")):
            with self.subTest(art=art):
                self.assertEqual(legende.count(f'<i class="p a-{art}" aria-hidden="true"></i>{name}</span>'), 1)

    def test_ohne_art_keine_legende(self):
        """Ohne Art und ohne Feiertag bleibt das Raster ohne Legende."""
        self.assertNotIn('class="legende"', plan_raster([NORMAL]))

    def test_gleiche_regel_wie_monat_ohne_soll(self):
        """Faschingsdienstag in Elternzeit (kein Soll, aber kein freier Tag): in beiden Rastern ohne Feiertag-Rand."""
        t = {**FASCHING, "soll": False}
        self.assertNotRegex(zelle(plan_raster([t]), "2026-11-04"), r'class="[^"]*\bfeiertag\b')
        self.assertNotRegex(zelle(monat_raster([t]), "2026-11-04"), r'class="[^"]*\bfeiertag\b')


class FeiertagFarbe(unittest.TestCase):
    """P10: eigenes Token --c-feiertag in Hell und Dunkel (ein Dunkel-Satz seit Plan 09.12.2026 D7), Kontrast AA auf dem Kartengrund, Regeln für beide Raster."""

    def werte(self) -> list:
        """Werte von --c-feiertag in grundlage.css in Reihenfolge der Sätze (hell, dunkel)."""
        return re.findall(r"--c-feiertag:(#[0-9a-fA-F]{6})", lesen("grundlage.css"))

    def test_token_in_allen_saetzen(self):
        self.assertEqual(len(self.werte()), 2)

    def test_kontrast_aa(self):
        hell, dunkel = self.werte()
        self.assertGreaterEqual(kontrast(hell, KARTE_HELL), AA_SCHRIFT)
        self.assertGreaterEqual(kontrast(dunkel, KARTE_DUNKEL), AA_SCHRIFT)

    def test_regeln_fuer_beide_raster(self):
        css = lesen("seiten/monat.css") + lesen("bausteine/planblatt.css")
        for sel in (".kz.feiertag", ".plan-raster button.feiertag", "i.p.feiertag"):
            with self.subTest(sel=sel):
                self.assertIn(sel, css)
        self.assertIn("var(--c-feiertag)", css)

    def test_legendenpunkt_gross_wie_muster(self):
        """Der gestrichelte Rand ist erst ab 14 px als Muster erkennbar (8 px ist nur ein Fleck)."""
        regel = re.search(r"i\.p\.feiertag\{([^}]*)\}", lesen("seiten/monat.css")).group(1)
        self.assertIn("width:14px", regel)
        self.assertIn("height:14px", regel)


class FeiertagHilfe(unittest.TestCase):
    """Hilfe-Karte monat_raster nennt das Blatt „Urlaub planen“ nur, wenn die Planung an ist."""

    def test_planen_blatt_nur_mit_planung(self):
        text = re.search(r"monat_raster: \{.*?text: `(.*?)`\}", lesen("seiten/hilfe.js")).group(1)
        ohne_planung = re.sub(r"\[\[planung\]\].*?\[\[/\]\]", "", text)
        self.assertIn("Urlaub planen", text)
        self.assertNotIn("Urlaub planen", ohne_planung)


if __name__ == "__main__":
    unittest.main()
