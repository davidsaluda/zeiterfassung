# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tageslänge und Wanduhr-Sprung eines Tages werden gemerkt (Monat, Woche und Jahr fragen sie je Tag mehrfach): die Ortszeit wird je Tag
nur einmal erfragt, und eine andere Ortszeit-Regel (Zeitzone, Prüf-Ersatz) bekommt nie den gemerkten Wert der alten."""
import os
import sys
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from daten import stempel  # noqa: E402


class TagachseMerken(unittest.TestCase):
    """Gleiche Antwort wie ohne Merken, aber ohne neue Anfrage an die Ortszeit."""

    def test_zweiter_aufruf_kommt_aus_dem_gemerkten(self):
        """tageslaenge und wandsprung: der zweite Aufruf desselben Tages ist ein Treffer im Gemerkten, keine neue Rechnung."""
        tag = date(2031, 3, 5)
        stempel.tageslaenge(tag), stempel.wandsprung(tag)
        treffer = (stempel._tageslaenge_gemerkt.cache_info().hits, stempel._wandsprung_gemerkt.cache_info().hits)
        stempel.tageslaenge(tag), stempel.wandsprung(tag)
        self.assertEqual((stempel._tageslaenge_gemerkt.cache_info().hits, stempel._wandsprung_gemerkt.cache_info().hits), (treffer[0] + 1, treffer[1] + 1))

    def test_wandsprung_liefert_jedes_Mal_eine_neue_Liste(self):
        """Wer die Liste ändert, verändert nicht den gemerkten Wert."""
        tag = date(2031, 10, 26)
        a = stempel.wandsprung(tag)
        a.append(99)
        self.assertNotIn(99, stempel.wandsprung(tag))

    def test_andere_ortszeit_gibt_andere_antwort(self):
        """Ein Ersatz für _ortszeit (Herbstnacht erfunden) bekommt nicht den gemerkten Wert der echten: andere Länge als 1440."""
        tag = date(2031, 6, 6)
        self.assertEqual(stempel.tageslaenge(tag), 1440)

        def lang(wand: datetime) -> datetime:
            """Erfundene Ortszeit: ab dem Tag nach dem 6.6. um eine Stunde versetzt."""
            return wand + (timedelta(hours=1) if wand.date() > tag else timedelta())
        with mock.patch.object(stempel, "_ortszeit", lang):
            self.assertEqual(stempel.tageslaenge(tag), 1440 + 120)   # der Ersatz wird auf den naiven Wert zweimal angewendet (_ortszeit, dann _achse)


if __name__ == "__main__":
    unittest.main()
