# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Mutationsprobe Phase 2 für kern/feiertage.py: Lücken, die nach test_feiertage, test_regeln, test_zaehlregeln und den Routen-Tests noch offen waren.
Samstag als freier Tag, Heiligabend und Silvester einzeln abschaltbar, Prüfung eigener Feiertage über den Jahreswechsel (Tag der Einheit 1989 bis 1991)
und Mariä Himmelfahrt nur in Bayern. Kalender 2027: Fr 24.12., Fr 31.12.; 2028: Sa 19.08., So 20.08."""
import unittest
from datetime import date

from daten import konfig
from kern import feiertage

BAYERN = {"bundesland": "BY", "feiertage_aus": [], "himmelfahrt_frei": False}


class Wochenende(unittest.TestCase):
    """ist_frei: Samstag und Sonntag sind immer frei, Freitag ohne Feiertag nicht."""

    def setUp(self):
        """Regeln ab Werk, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_samstag_und_sonntag_frei_freitag_nicht(self):
        """Fr 18.08., Sa 19.08., So 20.08.2028 (kein Feiertag in Bayern ab Werk): nur Samstag und Sonntag frei."""
        self.assertEqual([date(2028, 8, t).weekday() for t in (18, 19, 20)], [4, 5, 6])
        self.assertEqual([feiertage.ist_frei(date(2028, 8, t)) for t in (18, 19, 20)], [False, True, True])


class SondertageEinzeln(unittest.TestCase):
    """24.12. und 31.12. haben je einen eigenen Schalter; einer aus lässt den anderen frei."""

    def setUp(self):
        """Regeln ab Werk, auch nach dem Test."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def test_nur_silvester_aus(self):
        """Silvester aus, Heiligabend an: Fr 24.12.2027 frei (Heiligabend), Fr 31.12.2027 ein Arbeitstag."""
        konfig.aendern({"silvester_frei": False}, "rueckwirkend")
        frei = feiertage.freie_tage(2027)
        self.assertEqual((frei.get(date(2027, 12, 24)), date(2027, 12, 31) in frei), ("Heiligabend", False))
        self.assertEqual((feiertage.ist_frei(date(2027, 12, 24)), feiertage.ist_frei(date(2027, 12, 31))), (True, False))

    def test_nur_heiligabend_aus(self):
        """Heiligabend aus, Silvester an: Fr 24.12.2027 ein Arbeitstag, Fr 31.12.2027 frei (Silvester)."""
        konfig.aendern({"heiligabend_frei": False}, "rueckwirkend")
        frei = feiertage.freie_tage(2027)
        self.assertEqual((date(2027, 12, 24) in frei, frei.get(date(2027, 12, 31))), (False, "Silvester"))
        self.assertEqual((feiertage.ist_frei(date(2027, 12, 24)), feiertage.ist_frei(date(2027, 12, 31))), (False, True))


class EigenePruefenUeberJahre(unittest.TestCase):
    """eigene_pruefen vergleicht das Jahr mit dem Folgejahr: nur ein Feiertag, der in beiden am selben Tag liegt, gilt als fest."""

    def test_tag_der_einheit_17_06(self):
        """17.06. war Tag der Dt. Einheit bis 1990, ab 1991 nicht mehr. Ab 1989 (1989 und 1990 je am 17.06.): fest, also Fehler mit Datum
        und Name. Ab 1990 (1991 nicht mehr): nicht fest, also erlaubt."""
        werte = {**BAYERN, "feiertage_eigen": [["06-17", "Gedenktag"]]}
        with self.assertRaisesRegex(ValueError, r"^Am 17\.06\. ist schon ein Feiertag \(Tag der Dt\. Einheit\)$"):
            feiertage.eigene_pruefen(werte, 1989)
        feiertage.eigene_pruefen(werte, 1990)

    def test_maria_himmelfahrt_nur_in_bayern(self):
        """Schalter „Mariä Himmelfahrt frei“: in Bayern ist ein eigener 15.08. doppelt (Meldung wörtlich), in NW wirkt der Schalter nicht
        und der 15.08. ist erlaubt."""
        werte = {**BAYERN, "himmelfahrt_frei": True, "feiertage_eigen": [["08-15", "Kirchweih"]]}
        with self.assertRaisesRegex(ValueError, r"^Am 15\.08\. ist schon ein Feiertag \(Mariä Himmelfahrt\)$"):
            feiertage.eigene_pruefen(werte, 2027)
        feiertage.eigene_pruefen({**werte, "bundesland": "NW"}, 2027)


class BefreiungBerlin(unittest.TestCase):
    """Berlin: Tag der Befreiung (08.05.) war 2020 und 2025 einmalig gesetzlicher Feiertag, sonst nie und in keinem anderen Land."""

    def test_nur_2020_und_2025_nur_in_berlin(self):
        """08.05. in BE 2020 und 2025 frei mit Namen, 2019, 2021, 2024 und 2026 nicht; in BY 2025 nicht."""
        for jahr in (2020, 2025):
            self.assertEqual(feiertage._feiertage(jahr, "BE").get(date(jahr, 5, 8)), "Tag der Befreiung")
        for jahr in (2019, 2021, 2024, 2026):
            self.assertNotIn(date(jahr, 5, 8), feiertage._feiertage(jahr, "BE"))
        self.assertNotIn(date(2025, 5, 8), feiertage._feiertage(2025, "BY"))


if __name__ == "__main__":
    unittest.main()
