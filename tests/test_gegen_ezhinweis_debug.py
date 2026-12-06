# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, ezhinweis: unabhängig vom Team geschrieben. Der Hinweis für alte Urlaubs-, Gleittag-, angesparte
Urlaubs- und Familientag-Einträge in einer Elternzeit (0 Std.) kommt aus denselben Feldern wie am Tag (ohne_stunden_urlaub, kein_werktag)
und erscheint in Woche und Monat (Liste und Raster) mit derselben Prüfung (alterTagHinweis). Grenzfälle: Rand der Elternzeit,
Jahreswechsel (KW 53), Feiertag in der Elternzeit (Grund „kein Werktag“ gewinnt), Teilzeit in der Elternzeit (zählt), Krank (nie).
Nur erfundene Tage in einer Wegwerf-Datenbank, nie die echte."""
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

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
SATZ_EZ = "Zählt nicht: Elternzeit (0 Std.). Bitte ändern oder leeren."
SATZ_KW = "Zählt nicht: kein Werktag. Bitte ändern oder leeren."
LEGENDE_EZ = "zählt nicht: Elternzeit (0 Std.)"
LEGENDE_KW = "zählt nicht: kein Werktag"


class Grundlage(unittest.TestCase):
    """Wegwerf-Datenbank je Test, Konfiguration zurückgesetzt."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine frische Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = frisch()

    def elternzeit(self, von: date, bis: date, stunden: float = 0):
        """Elternzeit-Abschnitt; 0 Std. heißt: kein Urlaub nötig."""
        self.db.abschnitt_speichern(Abschnitt(von, bis, stunden, "elternzeit", ""))

    def monatstage(self, jahr: int, monat: int) -> dict:
        """Tage der echten Monatsantwort nach Datum."""
        m = json.loads(json.dumps(bericht.monat(self.db, jahr, monat)))
        return {t["datum"]: t for t in m["tage"]}

    def raster(self, jahr: int, monat: int) -> str:
        """Monatsraster aus der echten Monatsantwort, gezeichnet in Node."""
        m = json.loads(json.dumps(bericht.monat(self.db, jahr, monat)))
        return oberflaeche(f"return rasterHtml({json.dumps(m)}, '2026-11-23');", "2026-11-23T10:00:00", f"#/monat/{jahr}/{monat}", KEINE_UHR, {})

    @staticmethod
    def zelle(html: str, datum: str) -> str:
        """Ganze Rasterzelle eines Tages (öffnendes div bis Ende)."""
        treffer = re.search(r'<div class="[^"]*" data-d="' + datum + r'"[^>]*>.*?</div>', html)
        assert treffer, datum
        return treffer.group(0)


class FelderDerAntwort(Grundlage):
    """Die Antwort liefert die Felder, die alterTagHinweis liest; keine eigene Logik in der Oberfläche."""

    def test_alle_werktag_arten_in_der_elternzeit_markiert(self):
        self.elternzeit(date(2026, 11, 2), date(2026, 11, 27))
        for tag, art in ((16, "urlaub"), (17, "angespart"), (18, "gleittag"), (19, "familientag")):
            self.db.tag_setzen(date(2026, 11, tag), 0, 0, art, "")
        tage = self.monatstage(2026, 11)
        for tag in (16, 17, 18, 19):
            t = tage[f"2026-11-{tag}"]
            self.assertEqual("Elternzeit (0 Std.)", t["ohne_stunden_urlaub"], t["art"])
            self.assertFalse(t["kein_werktag"], t["art"])

    def test_krank_in_der_elternzeit_nicht_markiert(self):
        self.elternzeit(date(2026, 11, 2), date(2026, 11, 27))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "krank", "")
        self.assertEqual("", self.monatstage(2026, 11)["2026-11-16"]["ohne_stunden_urlaub"])

    def test_rand_der_elternzeit(self):
        """Erster und letzter Tag zählen zur Elternzeit, der Werktag davor und danach nicht."""
        self.elternzeit(date(2026, 11, 10), date(2026, 11, 20))
        for tag in (9, 10, 20, 23):
            self.db.tag_setzen(date(2026, 11, tag), 0, 0, "urlaub", "")
        tage = self.monatstage(2026, 11)
        self.assertEqual([tage[f"2026-11-{t:02d}"]["ohne_stunden_urlaub"] for t in (9, 10, 20, 23)], ["", "Elternzeit (0 Std.)", "Elternzeit (0 Std.)", ""])

    def test_teilzeit_in_der_elternzeit_zaehlt(self):
        """Elternzeit mit Stunden (Teilzeit) braucht Urlaub: kein Hinweis."""
        self.elternzeit(date(2026, 11, 2), date(2026, 11, 27), 20)
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        t = self.monatstage(2026, 11)["2026-11-16"]
        self.assertEqual("", t["ohne_stunden_urlaub"])
        self.assertFalse(t["kein_werktag"])

    def test_feiertag_in_der_elternzeit_ist_kein_werktag(self):
        """1. Weihnachtstag in der Elternzeit: Grund ist „kein Werktag“, nicht Elternzeit."""
        self.elternzeit(date(2026, 12, 1), date(2027, 1, 29))
        self.db.tag_setzen(date(2026, 12, 25), 0, 0, "urlaub", "")
        t = self.monatstage(2026, 12)["2026-12-25"]
        self.assertTrue(t["kein_werktag"])
        self.assertEqual("", t["ohne_stunden_urlaub"])

    def test_schalttag_2028(self):
        self.elternzeit(date(2028, 2, 21), date(2028, 3, 3))
        self.db.tag_setzen(date(2028, 2, 29), 0, 0, "gleittag", "")
        self.assertEqual("Elternzeit (0 Std.)", self.monatstage(2028, 2)["2028-02-29"]["ohne_stunden_urlaub"])


@MIT_NODE
class WocheUeberJahreswechsel(Grundlage):
    """KW 53/2026 (28.12.2026 bis 03.01.2027): Zeilen der Woche zeigen je Grund den richtigen Satz, genau einmal."""

    def test_zeilen_kw53(self):
        self.elternzeit(date(2026, 12, 28), date(2027, 1, 29))
        self.db.tag_setzen(date(2026, 12, 28), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2027, 1, 1), 0, 0, "urlaub", "")       # Neujahr: Feiertag
        self.db.tag_setzen(date(2027, 1, 2), 0, 0, "krank", "")        # Samstag, keine Werktag-Art
        w = json.loads(json.dumps(bericht.woche(self.db, 2026, 53)))
        tage = {t["datum"]: t for t in w["tage"]}
        self.assertIn("2027-01-01", tage)
        aufruf = f"const t = {json.dumps(tage)}; const r = {{}}; for (const d in t) r[d] = tagZeileHtml(t[d], '2026-11-23', saldoKlasse); return r;"
        zeilen = oberflaeche(aufruf, "2026-11-23T10:00:00", "#/woche/2026/53", KEINE_UHR, {})
        self.assertEqual(zeilen["2026-12-28"].count(SATZ_EZ), 1)
        self.assertNotIn(SATZ_KW, zeilen["2026-12-28"])
        self.assertEqual(zeilen["2027-01-01"].count(SATZ_KW), 1)
        self.assertNotIn(SATZ_EZ, zeilen["2027-01-01"])
        for d in ("2026-12-29", "2027-01-02", "2027-01-03"):
            self.assertNotIn("Zählt nicht", zeilen[d], d)


@MIT_NODE
class RasterGegenprobe(Grundlage):
    """Monatsraster: Zeichen, Rand, Name und Legende folgen alterTagHinweis."""

    def test_feiertag_in_der_elternzeit_nur_legende_kein_werktag(self):
        self.elternzeit(date(2026, 12, 1), date(2027, 1, 29))
        self.db.tag_setzen(date(2026, 12, 25), 0, 0, "urlaub", "")
        html = self.raster(2026, 12)
        self.assertEqual(html.count(LEGENDE_KW), 1)
        self.assertNotIn(LEGENDE_EZ, html)
        z = self.zelle(html, "2026-12-25")
        self.assertIn("kein-werktag", z)
        self.assertEqual(z.count(SATZ_KW), 1)
        self.assertNotIn(SATZ_EZ, z)

    def test_zeichen_und_satz_je_genau_einmal(self):
        """Zwei alte Tage in der Elternzeit: je Zelle ein „!“ und der Satz einmal im Namen, die Legende nur einmal."""
        self.elternzeit(date(2026, 11, 2), date(2026, 11, 27))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2026, 11, 27), 0, 0, "familientag", "")
        html = self.raster(2026, 11)
        for d in ("2026-11-16", "2026-11-27"):
            z = self.zelle(html, d)
            self.assertEqual(re.findall(r'class="art-k"[^>]*>([^<]*)<', z)[0].count("!"), 1, d)
            self.assertEqual(z.count(SATZ_EZ), 1, d)
        self.assertEqual(html.count(LEGENDE_EZ), 1)

    def test_teilzeit_in_der_elternzeit_ohne_zeichen(self):
        self.elternzeit(date(2026, 11, 2), date(2026, 11, 27), 20)
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "urlaub", "")
        html = self.raster(2026, 11)
        self.assertNotIn("kein-werktag", self.zelle(html, "2026-11-16"))
        self.assertNotIn("zählt nicht", html)

    def test_krank_in_der_elternzeit_ohne_zeichen(self):
        self.elternzeit(date(2026, 11, 2), date(2026, 11, 27))
        self.db.tag_setzen(date(2026, 11, 16), 0, 0, "krank", "")
        z = self.zelle(self.raster(2026, 11), "2026-11-16")
        self.assertNotIn("kein-werktag", z)
        self.assertNotIn("!", z)

    def test_legende_kein_werktag_bleibt_ohne_elternzeit(self):
        """Regression: alter Urlaub am Samstag ohne Elternzeit zeigt weiter Rand, „!“ und die Legende „kein Werktag“."""
        self.db.tag_setzen(date(2026, 11, 14), 0, 0, "urlaub", "")
        html = self.raster(2026, 11)
        self.assertIn("kein-werktag", self.zelle(html, "2026-11-14"))
        self.assertEqual(html.count(LEGENDE_KW), 1)
        self.assertNotIn(LEGENDE_EZ, html)


if __name__ == "__main__":
    unittest.main()
