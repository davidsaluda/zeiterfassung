# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Soll vor dem Erfassungsbeginn (Abnahme 16.12.2026): Ohne Startwerte zählt das Soll erst ab dem ersten Eintrag (woche.konto_beginn), wie
in der Oberfläche und im Gleitzeit-Konto. Monats-PDF, -XLSX, -CSV und die Zähler des Monats (Druck: „Arbeitstage (Soll)“) nehmen dasselbe Soll je
Tag aus bericht._zeile und dieselbe Summe. Dazu die Kennzahl „Angesparter Urlaub“ im Monatsbericht, getrennt vom Erholungsurlaub."""
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from ausgabe import dokument, export  # noqa: E402
from kern import bericht, regeln  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import standard_db  # noqa: E402

TAG = "08:00"                                # Tagessoll bei 40 h Mo–Fr (Standardregeln)
TEILZEIT = "04:00"                           # 20 h Mo–Fr
SOLL_SPALTE = 4                              # Spalte „Soll“ der Tagestabelle im Monatsbericht
STARTWERTE_NULL = {"ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}


def _tabelle(blocke: list, kopf: str) -> list:
    """Zeilen der Tabelle, deren erste Kopfspalte kopf ist (Blöcke aus dokument.monat_dokument)."""
    return next(b[2] for b in blocke if b[0] == "t" and b[1][0] == kopf)


class SollVorBeginn(unittest.TestCase):
    """Ein Soll je Tag für Oberfläche, Exporte und Druck: vor dem Beginn keines, ab dem Beginn das Tagessoll."""

    def setUp(self):
        """Leere Datenbank mit den Standardregeln."""
        self.db = standard_db(self)

    def _soll_tage(self, von: date, bis: date) -> int:
        """Soll-Tage von bis bis laut Regeln (Feiertage und Abschnitte eingerechnet)."""
        abschnitte = self.db.abschnitte()
        eigene = self.db.eigene_frei_tage(von.year)
        return sum(regeln.ist_soll_tag(d, eigene, abschnitte) for d in regeln.tage_im_zeitraum(von, bis))

    def _pruefen(self, j: int, m: int, beginn: date, soll: str = TAG):
        """Monat j/m: vor beginn kein Soll in Zeile, CSV und PDF; ab beginn an Soll-Tagen soll; Zähler wie die Zeilen."""
        mo = bericht.monat(self.db, j, m)
        zeilen = export.monat_zeilen(mo)
        pdf = _tabelle(dokument.monat_dokument(self.db, j, m), "Tag")
        for z, csv, p in zip(mo["tage"], zeilen, pdf):
            d = date.fromisoformat(z["datum"])
            erwartet = soll if d >= beginn and z["soll"] else ""
            with self.subTest(tag=z["datum"]):
                if d < beginn:
                    self.assertFalse(z["soll"])
                    self.assertTrue(z["vor_konto"])
                    self.assertFalse(csv["arbeitstag"])
                self.assertEqual(z["soll_zeit"], erwartet)
                self.assertEqual(csv["soll"], erwartet)
                self.assertEqual(p[SOLL_SPALTE], erwartet)
        self.assertEqual(mo["summe"]["soll_tage"], sum(z["soll"] for z in mo["tage"]))
        return mo

    def test_beginn_mitten_im_monat(self):
        beginn = date(2025, 6, 11)
        self.db.tag_setzen(beginn, 240, 0, "", "")
        mo = self._pruefen(2025, 6, beginn)
        self.assertEqual(mo["summe"]["soll_tage"], self._soll_tage(beginn, date(2025, 6, 30)))
        self.assertLess(mo["summe"]["soll_tage"], self._soll_tage(date(2025, 6, 1), date(2025, 6, 30)))

    def test_tagessoll_fuer_die_eingabe_bleibt(self):
        """Den Tag vor dem Beginn nachtragen: „Homeoffice“ belegt weiter das Tagessoll vor (tagessoll_zeit)."""
        self.db.tag_setzen(date(2025, 6, 11), 240, 0, "", "")
        z = bericht.monat(self.db, 2025, 6)["tage"][9]
        self.assertEqual(z["datum"], "2025-06-10")
        self.assertEqual(z["tagessoll_zeit"], TAG)

    def test_jahreswechsel_und_feiertag(self):
        beginn = date(2025, 12, 22)
        self.db.tag_setzen(beginn, 240, 0, "", "")
        mo = self._pruefen(2025, 12, beginn)
        self.assertFalse(mo["tage"][24]["soll"])                         # 25.12.: Feiertag, kein Soll
        self.assertEqual(bericht.jahr_summe(self.db, 2025)["soll_tage"], self._soll_tage(beginn, date(2025, 12, 31)))
        self.assertEqual(bericht.monat(self.db, 2025, 11)["summe"]["soll_tage"], 0)
        self.assertEqual(bericht.jahr_summe(self.db, 2026)["soll_tage"], self._soll_tage(date(2026, 1, 1), date(2026, 12, 31)))
        self._pruefen(2026, 1, beginn)

    def test_teilzeit_abschnitt(self):
        self.db.abschnitt_speichern(Abschnitt(date(2025, 6, 1), date(2025, 6, 30), 20.0, "teilzeit"))
        beginn = date(2025, 6, 11)
        self.db.tag_setzen(beginn, 240, 0, "", "")
        self._pruefen(2025, 6, beginn, TEILZEIT)

    def test_woche_traegt_vor_konto(self):
        self.db.tag_setzen(date(2025, 6, 11), 240, 0, "", "")
        w = bericht.woche(self.db, 2025, 24)
        self.assertEqual([z["vor_konto"] for z in w["tage"]], [True, True, False, False, False, False, False])

    def test_mit_startwerten_unveraendert(self):
        """Mit Startwerten gilt wie bisher „ab“: das Soll beginnt dort, auch wenn der erste Eintrag später liegt."""
        ab = date(2025, 6, 4)
        self.db.startwerte_setzen({"ab": ab.isoformat(), **STARTWERTE_NULL}, sichern=False)
        self.db.tag_setzen(date(2025, 6, 11), 240, 0, "", "")
        mo = self._pruefen(2025, 6, ab)
        self.assertEqual(mo["summe"]["soll_tage"], self._soll_tage(ab, date(2025, 6, 30)))

    def test_nur_soll_zaehler_ab_beginn(self):
        """summe(soll_ab): nur soll_tage und soll_min beginnen später; Elternzeit-Tage, HO und Quote bleiben (Elternzeit vor dem ersten Eintrag)."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 6, 2), date(2025, 6, 6), 0.0, "elternzeit"))
        eigene, abschnitte = self.db.eigene_frei_tage(2025), self.db.abschnitte()
        self.db.tag_setzen(date(2025, 6, 11), 240, 0, "", "")
        tage = self.db.tage(2025)
        von, bis, beginn = date(2025, 6, 1), date(2025, 6, 30), date(2025, 6, 11)
        alt = regeln.summe(tage, eigene, abschnitte, von, bis, stichtag=bis)
        neu = regeln.summe(tage, eigene, abschnitte, von, bis, stichtag=bis, soll_ab=beginn)
        self.assertEqual(neu["soll_tage"], self._soll_tage(beginn, bis))
        self.assertEqual(neu["soll_min"], neu["soll_tage"] * 480)
        self.assertEqual(neu["elternzeit_tage"], 5)
        self.assertEqual({k: v for k, v in neu.items() if k not in ("soll_tage", "soll_min")}, {k: v for k, v in alt.items() if k not in ("soll_tage", "soll_min")})

    def test_faschingsdienstag_vor_dem_beginn_ohne_hinweis(self):
        """Faschingsdienstag 17.02.2026 vor dem Beginn: kein Soll, also auch kein Hinweis „Soll … Std.“ (Exporte, Tag-Karte)."""
        self.db.tag_setzen(date(2026, 3, 2), 240, 0, "", "")
        z = bericht.monat(self.db, 2026, 2)["tage"][16]
        self.assertEqual((z["datum"], z["feiertag"], z["soll_zeit"]), ("2026-02-17", "", ""))

    def test_null_minuten_tag_ist_beginn(self):
        """Ein gespeicherter Tag mit 0 Minuten (nur Notiz) ist schon der Beginn."""
        beginn = date(2025, 6, 11)
        self.db.tag_setzen(beginn, 0, 0, "", "Notiz")
        self._pruefen(2025, 6, beginn)


class AngesparterUrlaubKennzahl(unittest.TestCase):
    """Monatsbericht (PDF, XLSX): „Angesparter Urlaub“ als eigene Kennzahl, nie mit dem Erholungsurlaub zusammengezählt."""

    def setUp(self):
        """Leere Datenbank, ein Arbeitstag zu Monatsbeginn."""
        self.db = standard_db(self)
        self.db.tag_setzen(date(2025, 6, 2), 240, 0, "", "")

    def _kennzahlen(self) -> dict:
        """Kennzahlen des Monatsberichts Juni 2025 als {Text: Wert}."""
        return dict(_tabelle(dokument.monat_dokument(self.db, 2025, 6), "Kennzahl"))

    def test_angespart_eigene_kennzahl(self):
        self.db.tag_setzen(date(2025, 6, 3), 0, 0, "urlaub", "")
        for d in (date(2025, 6, 4), date(2025, 6, 5)):
            self.db.tag_setzen(d, 0, 0, "angespart", "", konto=2024)
        k = self._kennzahlen()
        self.assertEqual(k[dokument.ERHOLUNG], "1")
        self.assertEqual(k[dokument.ANGESPART], "2")

    def test_ohne_angespart_keine_zeile(self):
        self.db.tag_setzen(date(2025, 6, 3), 0, 0, "urlaub", "")
        self.assertNotIn(dokument.ANGESPART, self._kennzahlen())


if __name__ == "__main__":
    unittest.main()
