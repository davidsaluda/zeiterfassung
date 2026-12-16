# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Wochensaldo ab dem Beginn des Gleitzeit-Kontos: Tage vor dem Beginn (Startwerte „ab“, sonst erster gespeicherter Tag, sonst heute) zählen
weder in der Woche noch in den Wochenzeilen des Monats Soll (Fehler 15.12.2026: Einrichtung „Ab heute“ am Dienstag, Woche −15:56, Konto −07:56)."""
import os
import sys
import unittest
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from kern import bericht, woche  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import standard_db  # noqa: E402

TAG = 480                                   # Tagessoll 8:00 (40 h Mo–Fr, Standardregeln)
GEARBEITET = 4                              # wie im Befund: 4 Minuten gearbeitet


def _abends(d: date) -> datetime:
    """18:00 am Tag d (jetzt für bericht.woche)."""
    return datetime(d.year, d.month, d.day, 18)


class WochensaldoAbKontobeginn(unittest.TestCase):
    """bericht.woche und die Wochenzeilen im Monat zählen Soll erst ab dem Beginn des Gleitzeit-Kontos."""

    def setUp(self):
        """Leere Datenbank mit den Standardregeln."""
        self.db = standard_db(self)

    def _woche(self, d: date, heute: date = None):
        """bericht.woche der Kalenderwoche von d, gerechnet am Abend von heute (Vorgabe d)."""
        j, kw, _ = d.isocalendar()
        return bericht.woche(self.db, j, kw, jetzt=_abends(heute or d))

    def _wie_konto(self, w, heute: date):
        """Der Wochensaldo ist genau die Änderung des Kontos in der Woche (ohne Kappung)."""
        montag, sonntag = date.fromisoformat(w["von"]), date.fromisoformat(w["bis"])
        self.assertEqual(w["saldo_min"], woche.konto(self.db, min(sonntag, heute)) - woche.konto(self.db, montag - timedelta(days=1)))

    def _erster_tag(self, d: date, minuten: int = GEARBEITET, einrichtung: bool = True):
        """Erster gespeicherter Tag d mit HO-Minuten, auf Wunsch mit Einrichtung „Ab heute“ an d (schreibt keine Startwerte)."""
        if einrichtung:
            self.db.einrichtung_setzen("fertig", "heute", heute=d)
        self.db.tag_setzen(d, minuten, 0, "", "")

    def test_befund_dienstag(self):
        di = date(2025, 6, 3)
        self._erster_tag(di)
        self.assertIsNone(self.db.startwerte_lesen())
        w = self._woche(di)
        self.assertEqual(w["saldo_min"], GEARBEITET - TAG)
        self.assertEqual(w["konto_min"], GEARBEITET - TAG)
        self.assertEqual(w["soll_woche_min"], 4 * TAG)
        self.assertEqual(w["wochenziel"]["soll_min"], 4 * TAG)
        self.assertEqual(w["tage"][0]["saldo_min"], 0)
        self.assertEqual(w["tage"][0]["arbeit_min"], 0)
        self._wie_konto(w, di)

    def test_montag_unveraendert(self):
        mo = date(2025, 6, 2)
        self._erster_tag(mo)
        w = self._woche(mo)
        self.assertEqual(w["saldo_min"], GEARBEITET - TAG)
        self.assertEqual(w["soll_woche_min"], 5 * TAG)
        self._wie_konto(w, mo)

    def test_sonntag(self):
        so = date(2025, 6, 8)
        self._erster_tag(so)
        w = self._woche(so)
        self.assertEqual(w["saldo_min"], 0)
        self.assertEqual(w["soll_woche_min"], 0)
        self.assertEqual(w["freizeit_woche_min"], GEARBEITET)
        self._wie_konto(w, so)

    def test_spaeter_in_der_woche_angesehen(self):
        di, fr = date(2025, 6, 3), date(2025, 6, 6)
        self._erster_tag(di, TAG)
        w = self._woche(di, heute=fr)
        self.assertEqual(w["saldo_min"], -3 * TAG)
        self._wie_konto(w, fr)

    def test_jahreswechsel_in_der_woche(self):
        fr = date(2026, 1, 2)                                     # Woche 29.12.2025 bis 04.01.2026
        self._erster_tag(fr)
        w = self._woche(fr)
        self.assertEqual(w["saldo_min"], GEARBEITET - TAG)
        self._wie_konto(w, fr)

    def test_monatswechsel_in_der_woche(self):
        mi = date(2025, 7, 2)                                     # Woche 30.06. bis 06.07.2025
        self._erster_tag(mi)
        w = self._woche(mi)
        self.assertEqual(w["saldo_min"], GEARBEITET - TAG)
        self.assertEqual(w["soll_woche_min"], 3 * TAG)
        self._wie_konto(w, mi)

    def test_feiertag_in_der_woche(self):
        di = date(2025, 6, 10)                                    # Montag 09.06.2025 Pfingstmontag
        self._erster_tag(di)
        w = self._woche(di)
        self.assertEqual(w["saldo_min"], GEARBEITET - TAG)
        self.assertEqual(w["soll_woche_min"], 4 * TAG)
        self._wie_konto(w, di)

    def test_teilzeit(self):
        self.db.abschnitt_speichern(Abschnitt(date(2025, 6, 1), date(2025, 6, 30), 20.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        mi = date(2025, 6, 4)
        self._erster_tag(mi)
        w = self._woche(mi)
        self.assertEqual(w["saldo_min"], GEARBEITET - TAG // 2)
        self.assertEqual(w["soll_woche_min"], 3 * TAG // 2)
        self._wie_konto(w, mi)

    def test_ohne_eintrag_zaehlt_nur_heute(self):
        di = date(2025, 6, 3)
        self.db.einrichtung_setzen("fertig", "heute", heute=di)
        w = self._woche(di)
        self.assertEqual(w["saldo_min"], -TAG)
        self.assertEqual(w["soll_woche_min"], 4 * TAG)

    def test_luecke_nach_beginn_bleibt_fehltag(self):
        mo, mi = date(2025, 6, 2), date(2025, 6, 4)
        self._erster_tag(mo, TAG, einrichtung=False)
        self.db.tag_setzen(mi, TAG, 0, "", "")
        w = self._woche(mi)
        self.assertEqual(w["saldo_min"], -TAG)                    # Dienstag ohne Eintrag fehlt weiter
        self._wie_konto(w, mi)

    def test_startwerte_ab_gilt_vor_erstem_eintrag(self):
        felder = ("ho_min", "dst_min", "urlaub", "gleittage", "krank", "kind_krank", "gleitzeit_min", "freizeit_min")
        self.db.startwerte_setzen({"ab": "2025-06-04", **dict.fromkeys(felder, 0)}, heute=date(2025, 6, 5), sichern=False)
        self.db.tag_setzen(date(2025, 6, 5), TAG, 0, "", "")
        w = self._woche(date(2025, 6, 5))
        self.assertEqual(w["saldo_min"], -TAG)                    # Mittwoch zählt ab „ab“, auch ohne Eintrag
        self._wie_konto(w, date(2025, 6, 5))

    def test_wochenzeile_im_monat(self):
        di = date(2025, 6, 3)
        self._erster_tag(di)
        tage = bericht.monat(self.db, 2025, 6)["tage"]
        kw = tage[1:8]                                             # 02.06. bis 08.06.
        self.assertEqual(tage[1]["saldo_konto_min"], 0)
        self.assertEqual(tage[1]["soll_konto_min"], 0)
        self.assertEqual(sum(z["saldo_konto_min"] for z in kw[:2]), GEARBEITET - TAG)


if __name__ == "__main__":
    unittest.main()
