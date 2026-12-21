# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Leistung (Dauer 6): gemerkte Rechnungen liefern dieselben Werte wie die ungemerkte Rechnung und treffen beim zweiten Aufruf den Speicher."""
import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import db_sync, stempel  # noqa: E402
from tests import vorlage  # noqa: E402
from kern import regeln  # noqa: E402


def _berlin(wand: datetime) -> datetime:
    """Ersatz-Ortszeit mit Umstellung am 2026-03-29 (02:00 -> 03:00) und 2026-10-25 (03:00 -> 02:00), unabhängig vom Testrechner."""
    sommer = datetime(2026, 3, 29, 3) <= wand.replace(tzinfo=None) < datetime(2026, 10, 25, 3) and not (wand.replace(tzinfo=None) >= datetime(2026, 10, 25, 2) and wand.fold == 1)
    return wand.replace(tzinfo=timezone(timedelta(hours=2 if sommer else 1)))


class AufAchseGemerkt(unittest.TestCase):
    """auf_achse wird je Tag, Minute, Durchlauf und Ortszeit-Regel nur einmal gerechnet."""

    def test_zweiter_aufruf_trifft_den_speicher(self):
        """Gleiche Eingabe an einem Umstellungstag zweimal: der zweite Aufruf ist ein Treffer."""
        stempel._auf_achse_gemerkt.cache_clear()
        with mock.patch.object(stempel, "_ortszeit", _berlin):
            a = stempel.auf_achse(date(2026, 3, 29), 485)
            b = stempel.auf_achse(date(2026, 3, 29), 485)
        self.assertEqual(a, b)
        self.assertGreaterEqual(stempel._auf_achse_gemerkt.cache_info().hits, 1)

    def test_gewoehnlicher_tag_braucht_keine_ortszeit(self):
        """Ein Tag ohne Zeitumstellung (1440 Minuten): die Achse ist die Wanduhr, ohne weitere Ortszeit-Rechnung je Minute."""
        zaehler = mock.Mock(side_effect=_berlin)
        with mock.patch.object(stempel, "_ortszeit", zaehler):
            stempel.tageslaenge(date(2026, 5, 5))
            vorher = zaehler.call_count
            werte = [stempel.auf_achse(date(2026, 5, 5), w) for w in (0, 1, 485, 1439)]
        self.assertEqual(werte, [0, 1, 485, 1439])
        self.assertEqual(zaehler.call_count, vorher)

    def test_umstellungstage_rechnen_weiter_echt(self):
        """Frühjahr (23 Stunden) und Herbst (25 Stunden, doppelte Stunde mit fold): echte Minuten wie zuvor."""
        with mock.patch.object(stempel, "_ortszeit", _berlin):
            self.assertEqual(stempel.auf_achse(date(2026, 3, 29), 4 * 60), 3 * 60)
            self.assertEqual(stempel.auf_achse(date(2026, 10, 25), 3 * 60), 4 * 60)
            self.assertEqual(stempel.auf_achse(date(2026, 10, 25), 2 * 60 + 30, True), 3 * 60 + 30)

    def test_schnellweg_gleich_langer_rechnung(self):
        """Ein ganzes Jahr, Minuten quer über den Tag und über Mitternacht: gleiches Ergebnis wie die volle Rechnung."""
        with mock.patch.object(stempel, "_ortszeit", _berlin):
            for n in range(366):
                tag = date(2026, 1, 1) + timedelta(days=n)
                for w in (0, 59, 120, 150, 180, 485, 1439, 1440, 1500):
                    for zweiter in (False, True):
                        voll = stempel._achse(tag, _berlin((stempel._null(tag) + timedelta(minutes=w)).replace(fold=int(zweiter))))
                        self.assertEqual(stempel.auf_achse(tag, w, zweiter), voll, (tag, w, zweiter))

    def test_ohne_bleibt_ohne(self):
        """OHNE wird nie umgerechnet."""
        self.assertEqual(stempel.auf_achse(date(2026, 5, 4), stempel.OHNE), stempel.OHNE)

    def test_andere_ortszeit_regel_gibt_anderen_wert(self):
        """Eine ersetzte Ortszeit-Regel trifft nie den Wert der alten (Umstellungstag: 23 Stunden)."""
        tag = date(2026, 3, 29)
        with mock.patch.object(stempel, "_ortszeit", _berlin):
            umgestellt = stempel.auf_achse(tag, 4 * 60)
        self.assertEqual(umgestellt, 3 * 60)   # 04:00 Wanduhr = 3 echte Stunden nach Mitternacht


class VerteiltGemerkt(unittest.TestCase):
    """regeln._verteilt_min: gleiche Werte wie die Rechnung von Hand, jede Kombination aus Tagen und Stunden nur einmal gerechnet."""

    def test_rest_minuten_gehen_an_die_ersten_arbeitstage(self):
        """8,1 h auf Mo, Di, Do, Fr: 486 Minuten = 121 Rest 2, Mo und Di bekommen je eine mehr; Mi (kein Arbeitstag) den Grundwert."""
        a = type("A", (), {"wochenstunden": 8.1, "arbeitstage": "Do,Mo,Fr,Di", "tagesminuten": ""})()
        werte = [regeln._verteilt_min(date(2026, 5, 4 + n), a) for n in range(5)]   # Mo bis Fr
        self.assertEqual(werte, [122, 122, 121, 121, 121])

    def test_zweiter_aufruf_trifft_den_speicher(self):
        """Dieselbe Kombination zweimal: Treffer im Speicher."""
        regeln._verteilt_aus.cache_clear()
        regeln._verteilt_aus(("Mo", "Di"), 20.0, "Mo")
        regeln._verteilt_aus(("Mo", "Di"), 20.0, "Mo")
        self.assertEqual(regeln._verteilt_aus.cache_info().hits, 1)


class SaetzeFassung(unittest.TestCase):
    """db.saetze liest dieselbe Fassung je Eintrag nur einmal aus dem Text, gibt aber jedem Eintrag ein eigenes Wörterbuch."""

    def test_fassungen_sind_unabhaengig(self):
        """Gleicher Fassungstext in zwei Einträgen: gleiche Werte, aber nicht dasselbe Objekt (ein Empfänger darf eines ändern)."""
        db = vorlage.standard_db(self)
        db.tage_setzen([(date(2026, 5, 4), 60, 60, "", "", 0), (date(2026, 5, 5), 60, 60, "", "", 0)])
        s = db.saetze()
        a, b = s[("tag", "2026-05-04")]["fassung"], s[("tag", "2026-05-05")]["fassung"]
        self.assertEqual(a, b)
        self.assertIsNot(a, b)

    def test_text_wird_je_wert_nur_einmal_gelesen(self):
        """json.loads läuft für 50 Tage mit gleicher Fassung weniger als 50-mal (nicht je Tag)."""
        db = vorlage.standard_db(self)
        db.tage_setzen([(date(2026, 5, 1) + timedelta(days=n), 60, 60, "", "", 0) for n in range(50)])
        with mock.patch.object(db_sync.json, "loads", wraps=db_sync.json.loads) as lesen:
            db.saetze()
        self.assertLess(lesen.call_count, 50)   # vorher einmal je Tag und Eintrag, also über 50


if __name__ == "__main__":
    unittest.main()
