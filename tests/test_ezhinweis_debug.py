# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, ezhinweis: Der Hinweis „Zählt nicht: Elternzeit (0 Std.). Bitte ändern oder leeren.“ für alte Urlaubs- und Gleittag-Einträge
in einer Elternzeit erscheint überall, wo Tage einzeln stehen: Seite Tag (Karte), Woche und Monat-Liste (Zeile, gemeinsamer Baustein
alterTagHinweis) und im Monatsraster wie ein Tag ohne Werktag (Rand, Zeichen „!“, Legende mit dem Grund), denn beide zählen nicht
(regeln.zaehlt_werktag_art). Prüfzustände mit echten Wegwerf-Daten. Grenzfälle: Jahreswechsel, Schaltjahr, beide Gründe im selben Monat.
Nur erfundene Tage, nie die echte Datenbank."""
import json
import os
import re
import shutil
import sys
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from tests.vorlage import frisch                                            # noqa: E402
from tests.test_gegen_taglive import oberflaeche, KEINE_UHR                 # noqa: E402
from daten import konfig                                                    # noqa: E402
from kern import bericht                                                    # noqa: E402
from kern.regeln import Abschnitt                                           # noqa: E402
import test_ui_abwesenheit as abwesenheit                                   # noqa: E402
import test_ui_zeit as zeit                                                 # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
HINWEIS_EZ = "Zählt nicht: Elternzeit (0 Std.). Bitte ändern oder leeren."
LEGENDE_EZ = "zählt nicht: Elternzeit (0 Std.)"
LEGENDE_KW = "zählt nicht: kein Werktag"
ZUSTAENDE = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende")
PRUEF = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs")


def zellen(html: str) -> dict:
    """Rasterzellen {Datum: (Klassen, Inhalt, Name)}."""
    return {d: (k, i, n) for k, d, n, i in re.findall(r'<div class="([^"]*)" data-d="([^"]+)"[^>]*aria-label="([^"]*)">(.*?)</div>', html)}


@MIT_NODE
class RasterElternzeit(unittest.TestCase):
    """Monatsraster: alter Urlaub in der Elternzeit mit Rand, „!“ und Legende „zählt nicht: Elternzeit (0 Std.)“; der Werktag daneben ohne."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine frische Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = frisch()

    def ez(self, von: date, bis: date):
        """Elternzeit-Abschnitt mit 0 Std."""
        self.db.abschnitt_speichern(Abschnitt(von, bis, 0, "elternzeit", ""))

    def raster(self, jahr: int, monat: int) -> str:
        """Raster des Monats aus der echten Monatsantwort."""
        m = json.loads(json.dumps(bericht.monat(self.db, jahr, monat)))
        return oberflaeche(f"return rasterHtml({json.dumps(m)}, '2026-11-23');", "2026-11-23T10:00:00", f"#/monat/{jahr}/{monat}", KEINE_UHR, {})

    def pruefen(self, html: str, alt: date, daneben: date):
        """alt trägt Rand, Zeichen und vollen Satz im Namen; daneben nichts davon; Legende einmal mit dem Grund Elternzeit."""
        z = zellen(html)
        klasse, inhalt, name = z[alt.isoformat()]
        self.assertIn("kein-werktag", klasse)
        self.assertRegex(inhalt, r'class="art-k"[^>]*>[^<]*!<')
        self.assertIn(HINWEIS_EZ, name)
        self.assertNotIn("kein-werktag", z[daneben.isoformat()][0])
        self.assertEqual(html.count(LEGENDE_EZ), 1)

    def test_urlaub_in_der_elternzeit(self):
        self.ez(date(2026, 11, 1), date(2026, 11, 30))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2026, 11, 17), 0, 0, "krank", "")
        html = self.raster(2026, 11)
        self.pruefen(html, date(2026, 11, 16), date(2026, 11, 17))
        self.assertNotIn(LEGENDE_KW, html)

    def test_gleittag_jahreswechsel(self):
        """Elternzeit über den Jahreswechsel: alter Gleittag am ersten Werktag 2027 (Mo 04.01.)."""
        self.ez(date(2026, 12, 14), date(2027, 2, 28))
        self.db.tag_setzen(date(2027, 1, 4), 0, 0, "gleittag", "")
        self.pruefen(self.raster(2027, 1), date(2027, 1, 4), date(2027, 1, 5))

    def test_schalttag(self):
        self.ez(date(2028, 2, 1), date(2028, 3, 31))
        self.db.tag_setzen(date(2028, 2, 29), 0, 0, "urlaub", "")
        self.pruefen(self.raster(2028, 2), date(2028, 2, 29), date(2028, 2, 28))

    def test_ausserhalb_der_elternzeit_ohne_zeichen(self):
        """Elternzeit endet am 15.11.; Urlaub am 16.11. zählt, kein Zeichen, keine Legende."""
        self.ez(date(2026, 11, 1), date(2026, 11, 15))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        html = self.raster(2026, 11)
        self.assertNotIn("kein-werktag", html)
        self.assertNotIn("zählt nicht", html)

    def test_beide_gruende_je_eine_legende(self):
        """Samstag mit altem Urlaub und Werktag in der Elternzeit im selben Monat: je Grund eine Legende."""
        self.ez(date(2026, 11, 16), date(2026, 11, 30))
        self.db.tag_setzen(date(2026, 11, 14), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        html = self.raster(2026, 11)
        self.assertEqual(html.count(LEGENDE_KW), 1)
        self.assertEqual(html.count(LEGENDE_EZ), 1)

    def test_monat_liste_zeile(self):
        """Monat-Liste nutzt die Zeile der Woche (tagZeileHtml) und zeigt den Satz."""
        self.ez(date(2026, 11, 1), date(2026, 11, 30))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        m = json.loads(json.dumps(bericht.monat(self.db, 2026, 11)))
        z = next(t for t in m["tage"] if t["datum"] == "2026-11-16")
        html = oberflaeche(f"return tagZeileHtml({json.dumps(z)}, '2026-11-23', saldoKlasse, false, true);",
                           "2026-11-23T10:00:00", "#/monat/2026/11", KEINE_UHR, {})
        self.assertIn(HINWEIS_EZ, html)


PLAN_ALT = {"wt": "Mo", "datum": "2026-11-16", "tag": 16, "frei": False, "soll": True, "art": "urlaub", "feiertag": ""}


def plan_raster(tage: list) -> str:
    """Raster des Planen-Blatts (planblatt.js, planRaster) für November 2026 samt Baustein tagblatt.js."""
    return abwesenheit.node("seiten/urlaub.js", f"planRaster({json.dumps({'jahr': 2026, 'monat': 11, 'tage': tage})})", vorher=zeit.MIT_TAGBLATT)


def knopf(html: str, datum: str) -> str:
    """Öffnender Knopf des Tages im Planen-Raster samt Inhalt."""
    return re.search(rf'<button[^>]*data-tag="{datum}"[^>]*>.*?</button>', html).group(0)


@MIT_NODE
class AlleGruendeOhneStunden(unittest.TestCase):
    """Legende und Marke gelten für jede Art ohne Stunden: Der Grund kommt aus dem Hinweis des Bausteins alterTagHinweis, nicht aus einer festen Liste."""

    def test_grund_aus_den_feldern(self):
        """Grund aus denselben Feldern wie der Hinweis (kein_werktag vor ohne_stunden_urlaub), ohne den Satz zu zerlegen."""
        for art in ("Elternzeit", "Pflegezeit (0 Std.)"):
            self.assertEqual(zeit.node("seiten/monat.js", f'alterTagGrund({{ohne_stunden_urlaub: "{art}"}})', vorher=zeit.MIT_TAGBLATT), art)
        self.assertEqual(zeit.node("seiten/monat.js", 'alterTagGrund({kein_werktag: true, ohne_stunden_urlaub: "Elternzeit"})', vorher=zeit.MIT_TAGBLATT), "kein Werktag")
        self.assertEqual(zeit.node("seiten/monat.js", 'alterTagGrund({ohne_stunden_urlaub: ""})', vorher=zeit.MIT_TAGBLATT), "")

    def test_legende_je_grund_einmal(self):
        tage = [zeit.tag("2026-11-16", art="urlaub", ohne_stunden_urlaub="Elternzeit (0 Std.)"), zeit.tag("2026-11-17", art="urlaub", ohne_stunden_urlaub="Elternzeit (0 Std.)"),
                zeit.tag("2026-11-14", art="urlaub", kein_werktag=True)]
        html = zeit.node("seiten/monat.js", f"legendeHtml({json.dumps(tage)})", vorher=zeit.MIT_TAGBLATT)
        self.assertEqual(html.count(LEGENDE_EZ), 1)
        self.assertEqual(html.count(LEGENDE_KW), 1)


@MIT_NODE
class PlanKalenderAlterTag(unittest.TestCase):
    """Urlaub planen: ein alter Tag, der nicht zählt, trägt wie im Monatsraster Rand (Klasse), „!“ und den Satz im Namen; die Legende nennt den Grund."""

    def test_markiert_mit_zeichen_und_name(self):
        html = plan_raster([PLAN_ALT | {"kein_werktag": True}])
        k = knopf(html, "2026-11-16")
        self.assertIn("kein-werktag", k)
        self.assertRegex(k, r"<small[^>]*>!</small>")
        self.assertIn("Zählt nicht: kein Werktag. Bitte ändern oder leeren.", k)
        self.assertEqual(html.count(LEGENDE_KW), 1)

    def test_elternzeit_gleicher_baustein(self):
        html = plan_raster([PLAN_ALT | {"ohne_stunden_urlaub": "Elternzeit (0 Std.)"}])
        self.assertIn(HINWEIS_EZ, knopf(html, "2026-11-16"))
        self.assertEqual(html.count(LEGENDE_EZ), 1)

    def test_zaehlender_tag_ohne_marke(self):
        html = plan_raster([PLAN_ALT])
        self.assertNotIn("kein-werktag", html)
        self.assertNotIn("zählt nicht", html)


class FokusAmAltenTag(unittest.TestCase):
    """Der rote Rand eines alten Tages liegt innen als box-shadow, die outline bleibt dem Fokus-Ring (grundlage.css .kz:focus-visible) (Befund Design-Prüfung „Fokus nicht sichtbar“ an monat/elternzeit-urlaub und monat/alter-tag-kein-werktag)."""

    def test_rand_weicht_dem_fokus(self):
        with open(os.path.join(HIER, "..", "app", "web", "seiten", "monat.css"), encoding="utf-8") as f:
            css = f.read()
        regeln = re.findall(r"([^{}]*\.kein-werktag[^{}]*)\{([^}]*)\}", css)
        self.assertTrue(regeln)
        for _, inhalt in regeln:
            self.assertNotIn("outline", inhalt)
        self.assertTrue(any("box-shadow" in inhalt for _, inhalt in regeln))


class Pruefzustaende(unittest.TestCase):
    """Prüfzustände für Woche und Monat mit echten Wegwerf-Daten (Schalter vorher, keine vorgetäuschte Antwort)."""

    def lesen(self, pfad: str) -> str:
        """Liefert den Inhalt der Datei als Text."""
        with open(pfad, encoding="utf-8") as f:
            return f.read()

    def zustand(self, datei: str, name: str) -> str:
        """Eintrag eines Zustands bis zum Ende seiner Schalter."""
        z = self.lesen(os.path.join(ZUSTAENDE, datei))
        z = z[z.index(f'["{name}"'):]
        return z[:z.index("}],") + 1]

    def test_zustaende_mit_echten_daten(self):
        for datei, name, vorher in (("woche.mjs", "woche/elternzeit-urlaub", "ELTERNZEIT_UEBER_ALTTAG"),
                                    ("monat.mjs", "monat/elternzeit-urlaub", "ELTERNZEIT_UEBER_ALTTAG"),
                                    ("monat.mjs", "monat/alter-tag-kein-werktag", "ALTER_TAG_ANLEGEN")):
            z = self.zustand(datei, name)
            self.assertIn(f"{{vorher: {vorher}}}", z, name)
            self.assertNotIn("api = async", z, name)

    def test_elternzeit_in_der_leer_phase(self):
        """Regeln lassen sich nur außerhalb der Demo ändern: beide Elternzeit-Zustände stehen in der Leer-Phase."""
        p = self.lesen(PRUEF)
        leer = p[p.index("const LEER = ["):p.index("const DEMO = [")]
        self.assertIn("...woche.LEER_EZHINWEIS", leer)
        self.assertIn("...monat.LEER_EZHINWEIS", leer)
        demo_teil = p[p.index("const DEMO = ["):]
        self.assertIn("...monat.DEMO_EZHINWEIS", demo_teil)


if __name__ == "__main__":
    unittest.main()
