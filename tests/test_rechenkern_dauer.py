# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Lücken des Rechenkerns aus dem Dauer-Debugging 20.12.2026: Abschnitte mit Stunden je Tag, deren Wochenstunden nicht zur Summe passen
(Synchronisieren prüft die Wochenstunden nur gegen ihre Grenzen), und Überlappungen in der Tagesrechnung."""
import itertools
import random
import unittest
from datetime import date

from daten import konfig
from kern import regeln
from kern.regeln import Abschnitt


class StundenJeTagGegenWochenstunden(unittest.TestCase):
    """Weg 3 (Stunden je Tag): Soll und Arbeitstage folgen aus den Minuten je Tag, nie aus dem gespeicherten Feld Wochenstunden."""

    def setUp(self):
        """Eigener Regelstand ab Werk."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        konfig.zuruecksetzen()

    def tearDown(self):
        """Regelstand freigeben."""
        self._stand.__exit__(None, None, None)

    def test_wochenstunden_null_mit_stunden_je_tag_ist_kein_abschnitt_ohne_stunden(self):
        """Ein Abschnitt mit Mo:480,Mi:240 und Wochenstunden 0 (so kommt er über das Synchronisieren) hat Soll an Mo und Mi."""
        a = Abschnitt(date(2027, 3, 1), date(2027, 3, 31), 0.0, "teilzeit", "Mo,Mi", tagesminuten="Mo:480,Mi:240")
        montag, dienstag = date(2027, 3, 8), date(2027, 3, 9)
        self.assertFalse(regeln.ohne_stunden(a))
        self.assertTrue(regeln.ist_soll_tag(montag, set(), [a]))
        self.assertEqual(regeln.tagessoll_min(montag, [a]), 480)
        self.assertFalse(regeln.ist_soll_tag(dienstag, set(), [a]))
        self.assertEqual(regeln.wochensoll_min(a), 720)

    def test_wochenstunden_null_ohne_stunden_je_tag_bleibt_ohne_stunden(self):
        """Elternzeit mit 0 Std. und ohne Stunden je Tag ändert sich nicht."""
        a = Abschnitt(date(2027, 3, 1), date(2027, 3, 31), 0.0, "elternzeit", "")
        self.assertTrue(regeln.ohne_stunden(a))
        self.assertFalse(regeln.ist_soll_tag(date(2027, 3, 8), set(), [a]))


SAMEN = 20261220
FAELLE = 1500
HAND = (0, 0, regeln.PAUSE_AUS, 15, 45)               # Pause von Hand: meist leer, ausdrücklich 0 (PAUSE_AUS) oder eine Zahl


def _zufallseintraege(z: random.Random) -> list:
    """2 bis 4 Einträge mit Uhrzeit, die sich überlappen dürfen (Sync, alte Daten), auch mit 0 Minuten, gleichem Kommen und Pause von Hand."""
    liste = []
    for _ in range(z.randint(2, 4)):
        kommen = z.choice((z.randint(0, 1500), 480, 540))
        gehen = min(2 * regeln.TAG_MIN, kommen + z.choice((0, 120, z.randint(0, 900))))
        hand = z.choice(HAND)
        liste.append([z.choice(("ho", "dst")), kommen, gehen, min(hand, gehen - kommen) if hand > 0 else hand, 0])
    return liste


class UeberlappungenInDerTagesrechnung(unittest.TestCase):
    """Entscheidung des Entwicklers 20.12.2026: überlappende Einträge zählen einmal und rechnen unabhängig von der Reihenfolge."""

    def setUp(self):
        """Eigener Regelstand ab Werk und fester Zufall."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        konfig.zuruecksetzen()
        self.z = random.Random(f"{SAMEN}:{self.id()}")

    def tearDown(self):
        """Regelstand freigeben."""
        self._stand.__exit__(None, None, None)

    def test_jede_reihenfolge_gibt_dasselbe(self):
        """Alle Reihenfolgen überlappender Einträge (mit Pause von Hand und PAUSE_AUS) ergeben dieselbe Kappzeit und je Eintrag dieselben Werte."""
        d = date(2027, 3, 10)
        for _ in range(FAELLE):
            liste, freigabe = _zufallseintraege(self.z), self.z.random() < 0.5
            erster = None
            for folge in itertools.permutations(liste):
                eintraege = [list(e) for e in folge]
                aus, kapp = regeln.tag_rechnen(eintraege, d, freigabe)
                pausen = regeln.pausen_je_eintrag(eintraege, d, freigabe)
                ergebnis = (kapp, sorted((tuple(e[:4]), a[4], p) for e, a, p in zip(eintraege, aus, pausen)))
                erster = erster or ergebnis
                self.assertEqual(ergebnis, erster, f"Samen {SAMEN}, {liste}, Freigabe {freigabe}")

    def test_nichts_geht_verloren_und_nichts_zaehlt_doppelt(self):
        """Mit Freigabe: Netto plus Pause plus Kappzeit vor und nach der Regelarbeitszeit = vereinigte Zeit aller Einträge (jede Minute einmal)."""
        d = date(2027, 3, 10)
        for _ in range(FAELLE):
            liste = _zufallseintraege(self.z)
            vereint, bis = 0, -1
            for e in sorted(liste, key=lambda e: (e[1], e[2])):
                vereint += max(0, e[2] - max(e[1], bis))
                bis = max(bis, e[2])
            aus, kapp = regeln.tag_rechnen(liste, d, True)
            pausen = regeln.pausen_je_eintrag(liste, d, True)
            gesamt = sum(a[4] for a in aus) + sum(pausen) + kapp["vor"] + kapp["nach"]
            self.assertEqual(gesamt, vereint, f"Samen {SAMEN}, {liste}: {aus} {pausen} {kapp}")


if __name__ == "__main__":
    unittest.main()
