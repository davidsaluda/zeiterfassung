# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests 29.11.2026 zu brueckenez (unabhängig vom Team geschrieben, in Runde 2 an die Entscheidung des Entwicklers angepasst): Ein
Brückentage-Vorschlag hat keinen Urlaubstag und keinen freien Tag in einem Abschnitt ohne Stunden; am Rand darf er liegen, sein freier
Block endet dann an der Abschnittsgrenze. Grenzfälle: Elternzeit endet vor einem Feiertag (Rand vorne im Bericht), Ende im alten Jahr
(Neujahr), Schaltjahr, Teilstück einer Kette, Teilzeit-Abschnitt grenzt an Elternzeit, Elternzeit nur am Wochenende. Kein Test berührt eine
echte Datenbank."""
import os
import tempfile
import unittest
from datetime import date, timedelta

from daten import konfig
from daten.db import Db
from kern import bericht
from kern import urlaub as ur
from kern.regeln import Abschnitt

HEUTE = date(2026, 11, 26)


def kern(start: date, muster: str) -> list:
    """ur.brueckentage auf einem Muster ab start (W Arbeitstag, F frei, X frei mit Namen, E ohne Stunden), alles buchbar, kein freier
    Werktag. Rückgabe: [(Indizes der Urlaubstage, Index von, Index bis)]."""
    tage = [start + timedelta(days=i) for i in range(len(muster))]
    art = dict(zip(tage, muster))
    r = ur.brueckentage(tage, lambda d: {"W": True, "E": None}.get(art[d], False), {d: "Fest" for d in tage if art[d] == "X"},
                        lambda d: True, lambda d: False)
    return [([(d - start).days for d in url], (von - start).days, (bis - start).days) for url, von, bis in r]


class KernGegen(unittest.TestCase):
    """Rechenkern ur.brueckentage an den Rändern von Abschnitten ohne Stunden."""

    START = date(2031, 3, 3)

    def test_kette_bis_vor_die_elternzeit_bleibt(self):
        """X W F F W F F E: Beide Ketten bleiben, die längere endet am letzten freien Tag vor der Elternzeit."""
        self.assertEqual(sorted(kern(self.START, "XWFFWFFE")), [([1], 0, 3), ([1, 4], 0, 6)])

    def test_ohne_elternzeit_bleiben_beide_ketten(self):
        """Gegenprobe zum Test davor: ohne Elternzeit am Ende schlägt der Kern beide Ketten vor."""
        self.assertEqual(sorted(kern(self.START, "XWFFWFFW")), [([1], 0, 3), ([1, 4], 0, 6)])

    def test_arbeitstag_hinten_reicht(self):
        """X W F F W E: Ein Arbeitstag vor der Elternzeit trennt, der Vorschlag bleibt."""
        self.assertEqual(kern(self.START, "XWFFWE"), [([1], 0, 3)])

    def test_rand_der_tagesliste_ist_keine_elternzeit(self):
        """Freier Block ganz am Anfang und ganz am Ende der Liste: zählt wie bisher, kein Abschnitt ohne Stunden."""
        self.assertEqual(kern(self.START, "XWFF"), [([1], 0, 3)])

    def test_schaltjahr_rand_vorne(self):
        """Elternzeit bis Mo 28.02.2028, Di 29.02. frei mit Namen: Vorschlag ab dem Schalttag, frei zählt ab 29.02."""
        self.assertEqual(kern(date(2028, 2, 25), "EEEEXWFFW"), [([5], 4, 7)])

    def test_schaltjahr_arbeitstag_dazwischen(self):
        """Elternzeit bis So 27.02.2028, Mo 28.02. Arbeitstag: Vorschlag ab 29.02. zählt den Schalttag als freien Tag mit."""
        self.assertEqual(kern(date(2028, 2, 25), "EEEWXWFFW"), [([5], 4, 7)])


class BerichtGegen(unittest.TestCase):
    """bericht.brueckentage (Bayern ab Werk) mit echten Abschnitten in einer Wegwerf-Datenbank."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine Temp-Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))

    def urlaub(self, j: int) -> list:
        """Urlaubstage aller Vorschläge des Jahres j als Listen."""
        return [v["urlaub"] for v in bericht.brueckentage(self.db, j, HEUTE)]

    def von(self, j: int) -> list:
        """Erster freier Tag aller Vorschläge des Jahres j."""
        return [v["von"] for v in bericht.brueckentage(self.db, j, HEUTE)]

    def test_vorher_ohne_elternzeit_brueckentag_nach_himmelfahrt(self):
        """Gegenprobe: ohne Abschnitt gibt es Fr 07.05.2027 nach Christi Himmelfahrt als Vorschlag."""
        self.assertIn(["2027-05-07"], self.urlaub(2027))

    def test_elternzeit_endet_vor_feiertag(self):
        """Elternzeit bis Mi 05.05.2027, Do 06.05. Christi Himmelfahrt: Fr 07.05. bleibt Vorschlag, frei ab Do 06.05. (nach der Elternzeit)."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 3, 1), date(2027, 5, 5), 0.0, "elternzeit", ""))
        self.assertIn(["2027-05-07"], self.urlaub(2027))
        self.assertIn("2027-05-06", self.von(2027))
        self.assertFalse([v for v in self.von(2027) if "2027-03-01" <= v <= "2027-05-05"])

    def test_elternzeit_endet_vor_feiertag_altersteilzeit_frei(self):
        """Dieselbe Grenze mit Altersteilzeit (frei, 0 Std.): gleiche Regel für jede Art ohne Stunden."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 3, 1), date(2027, 5, 5), 0.0, "altersteilzeit_frei", ""))
        self.assertIn(["2027-05-07"], self.urlaub(2027))

    def test_vorher_ohne_elternzeit_silvester_als_start(self):
        """Gegenprobe: ohne Abschnitt beginnt ein Vorschlag 2027 an Silvester (Do 31.12.2026 ohne Soll, frei bis Neujahr)."""
        self.assertIn("2026-12-31", self.von(2027))

    def test_elternzeit_endet_vor_silvester(self):
        """Elternzeit bis Mi 30.12.2026: Ein Vorschlag 2027 darf an Silvester beginnen (erster Tag nach der Elternzeit im alten Jahr),
        keiner früher; Hl. Drei Könige (Mi 06.01.) bleibt Anlass."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 10, 1), date(2026, 12, 30), 0.0, "elternzeit", ""))
        von = self.von(2027)
        self.assertIn("2026-12-31", von)
        self.assertFalse([v for v in von if v <= "2026-12-30"])
        self.assertIn("2027-01-06", von)

    def test_teilzeit_grenzt_an_elternzeit(self):
        """Teilzeit Mo–Do bis So 09.05.2027, Elternzeit ab Mo 10.05.: Fr 07.05. ist Teilzeit-frei, kein Urlaubstag Fr im Mai,
        und kein Vorschlag reicht in die Elternzeit hinein."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 4, 1), date(2027, 5, 9), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.db.abschnitt_speichern(Abschnitt(date(2027, 5, 10), date(2027, 6, 30), 0.0, "elternzeit", ""))
        r = bericht.brueckentage(self.db, 2027, HEUTE)
        self.assertFalse([v for v in r if v["bis"] >= "2027-05-10" and v["von"] <= "2027-06-30"])
        self.assertFalse([d for v in r for d in v["urlaub"] if "2027-04-01" <= d <= "2027-05-09" and date.fromisoformat(d).weekday() == 4])

    def test_elternzeit_nur_am_wochenende_trennt(self):
        """Abschnitt ohne Stunden nur Sa 08.–So 09.05.2027: Fr 07.05. hätte kein freies Ende außerhalb (der Block endet an der Grenze),
        kein Vorschlag mit 07.05.; Ostern bleibt."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 5, 8), date(2027, 5, 9), 0.0, "elternzeit", ""))
        u = self.urlaub(2027)
        self.assertFalse([x for x in u if "2027-05-07" in x])
        self.assertTrue([x for x in u if x[0] <= "2027-03-26" <= x[-1] or x[0] <= "2027-03-30" <= x[-1]])


if __name__ == "__main__":
    unittest.main()
