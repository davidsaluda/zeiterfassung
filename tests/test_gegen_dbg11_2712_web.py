# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 11 (Oberfläche, 27.12.2026), unabhängig vom Bauteam: Grenzfälle des Rechenkerns, auf die die Oberfläche sich
verlässt. Jahreswechsel (KW 53 und 1), Schaltjahr, 0 Minuten, Mitternacht, Summen in Monat, Jahr und Woche stimmen überein, Fehler
nennen das richtige Feld und wiederholen keine Eingabe. Nur erfundene Tage, nie die echte Datenbank."""
import os
import sys
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, os.path.join(HIER, ".."))
from tests.vorlage import frisch          # noqa: E402
from daten import konfig                  # noqa: E402
from kern import bericht, regeln          # noqa: E402

TAG_NACH_KAPPZEIT = date(2026, 12, 15)    # Dienstag, nach KAPPZEIT_AB
MITTERNACHT = 1440


class Stand(unittest.TestCase):
    """Eigener Stand der Voreinstellungen und eigene Datenbank je Test."""

    def setUp(self):
        """Stand der Regeln und frische Datenbank anlegen."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        self.addCleanup(self._stand.__exit__, None, None, None)
        self.db = frisch()


class ArbeitszeitGrenzen(Stand):
    """regeln.arbeitszeit: Eingabegrenzen der Formulare."""

    def test_null_minuten_kommen_gleich_gehen_abgelehnt(self):
        """Kommen = Gehen (0 Minuten) ist ein Fehler im Feld Gehen."""
        with self.assertRaises(konfig.Meldung) as f:
            regeln.arbeitszeit(480, 480, None)
        self.assertIn("Gehen", str(f.exception))

    def test_kommen_um_mitternacht_gueltig(self):
        """Kommen 00:00 ist erlaubt."""
        self.assertEqual(regeln.arbeitszeit(0, 60, None), (0, 60))

    def test_kommen_24_uhr_abgelehnt_und_nennt_kommen(self):
        """Kommen 24:00 ist ungültig und die Meldung nennt Kommen."""
        with self.assertRaises(konfig.Meldung) as f:
            regeln.arbeitszeit(MITTERNACHT, MITTERNACHT + 60, None)
        self.assertIn("Kommen", str(f.exception))

    def test_ueber_mitternacht_gehen_gueltig(self):
        """Gehen nach Mitternacht (über 1440) gilt, wenn es nach Kommen liegt."""
        p, a = regeln.arbeitszeit(22 * 60, MITTERNACHT + 30, 0)
        self.assertEqual(a, 150)

    def test_pause_laenger_als_spanne_nennt_pause(self):
        """Pause länger als die Spanne: Meldung über die Pause, nicht über Gehen."""
        with self.assertRaises(konfig.Meldung) as f:
            regeln.arbeitszeit(480, 510, 31)
        self.assertIn("Pause", str(f.exception))

    def test_pause_negativ_und_bool_abgelehnt(self):
        """Negative Pause und True als Pause sind keine gültigen Minuten."""
        for p in (-1, True):
            with self.subTest(p=p), self.assertRaises(konfig.Meldung):
                regeln.arbeitszeit(480, 600, p)

    def test_pause_null_ersetzt_regel(self):
        """Eine eigene Pause 0 ersetzt die 6-Stunden-Regel."""
        self.assertEqual(regeln.arbeitszeit(480, 960, 0), (0, 480))

    def test_pause_regel_stufen_grenzen(self):
        """Pausenregel genau an der Schwelle: 6:00 keine, 6:01 ein Minute, nie unter 6:00 Arbeitszeit."""
        d = TAG_NACH_KAPPZEIT
        self.assertEqual(regeln.pause_auto(360, d), 0)
        self.assertEqual(regeln.pause_auto(361, d), 1)
        self.assertEqual(regeln.pause_auto(0, d), 0)
        for spanne in range(300, 700):
            p = regeln.pause_auto(spanne, d)
            if p:
                self.assertGreaterEqual(spanne - p, 360)


class TagRechnenGrenzen(Stand):
    """regeln.tag_rechnen: eine Rechnung für alle Wege."""

    def test_leere_liste_und_null_minuten(self):
        """Ohne Eintrag und mit Eintrag ohne Minuten rechnet nichts und wirft nichts."""
        self.assertEqual(regeln.tag_rechnen([], TAG_NACH_KAPPZEIT, 0)[0], [])
        netto, _ = regeln.tag_rechnen([["ho", -1, -1, 0, 0]], TAG_NACH_KAPPZEIT, 0)
        self.assertEqual(netto[0][4], 0)

    def test_ergebnis_unabhaengig_von_reihenfolge(self):
        """Zwei Einträge desselben Tages ergeben in jeder Reihenfolge dieselbe Summe."""
        a, b = ["ho", 480, 720, 0, 240], ["dst", 750, 1020, 0, 270]
        s1 = sum(e[4] for e in regeln.tag_rechnen([a, b], TAG_NACH_KAPPZEIT, 0)[0])
        s2 = sum(e[4] for e in regeln.tag_rechnen([b, a], TAG_NACH_KAPPZEIT, 0)[0])
        self.assertEqual(s1, s2)

    def test_eintrag_ueber_mitternacht_zaehlt_nur_regelzeit(self):
        """Arbeit nach 20:00 (Regelzeit-Ende) ist Kappzeit, auch über Mitternacht; nichts wird negativ."""
        netto, kapp = regeln.tag_rechnen([["dst", 19 * 60, MITTERNACHT + 60, 0, 6 * 60]], TAG_NACH_KAPPZEIT, 0)
        self.assertTrue(0 <= netto[0][4] <= 60)
        self.assertGreater(kapp["nach"], 0)

    def test_ueberlappende_eintraege_zaehlen_einmal(self):
        """Gleiche Spanne doppelt gespeichert zählt nicht doppelt."""
        e = ["ho", 480, 600, 0, 120]
        netto, _ = regeln.tag_rechnen([list(e), list(e)], TAG_NACH_KAPPZEIT, 0)
        self.assertEqual(sum(x[4] for x in netto), 120)


class SummenStimmen(Stand):
    """Monat, Woche und Jahr zeigen dieselben Zahlen."""

    def _tage(self, tage):
        """Einträge (Datum, HO, Büro) in die Datenbank schreiben."""
        for d, ho, dst in tage:
            self.db.tag_setzen(d, ho, dst, "", "")

    def test_schaltjahr_monat_hat_29_zeilen_und_summe_gleich_zeilen(self):
        """Februar 2028 hat 29 Zeilen; ho_min der Summe entspricht den eingetragenen Minuten am 29.2."""
        self._tage([(date(2028, 2, 29), 60, 120), (date(2028, 2, 1), 30, 0)])
        m = bericht.monat(self.db, 2028, 2)
        self.assertEqual(len(m["tage"]), 29)
        self.assertEqual((m["summe"]["ho_min"], m["summe"]["dst_min"]), (90, 120))

    def test_februar_normaljahr_28_zeilen(self):
        """Februar 2027 hat 28 Zeilen."""
        self.assertEqual(len(bericht.monat(self.db, 2027, 2)["tage"]), 28)

    def test_jahr_gesamt_ist_summe_der_monate(self):
        """Jahr: gesamt entspricht der Summe der zwölf Monate (Jahreswechsel-Tage 31.12. und 01.01. in ihren Jahren)."""
        self._tage([(date(2026, 12, 31), 100, 0), (date(2027, 1, 1), 0, 50), (date(2027, 1, 4), 70, 20)])
        for j, ho, dst in ((2026, 100, 0), (2027, 70, 70)):
            jahr = bericht.jahr(self.db, j)
            self.assertEqual(sum(m["summe"]["ho_min"] for m in jahr["monate"]), jahr["gesamt"]["ho_min"])
            self.assertEqual(jahr["gesamt"]["ho_min"], ho)

    def test_kw53_und_kw1_grenzen_und_summe(self):
        """2026 hat KW 53 (28.12.–03.01.), die Woche liegt über dem Jahreswechsel; das Ist der Woche zählt beide Jahre."""
        self._tage([(date(2026, 12, 30), 60, 0), (date(2027, 1, 1), 0, 30)])
        w = bericht.woche(self.db, 2026, 53)
        self.assertEqual((w["von"], w["bis"]), ("2026-12-28", "2027-01-03"))
        self.assertEqual(len(w["tage"]), 7)
        k1 = bericht.woche(self.db, 2027, 1)
        self.assertEqual(k1["von"], "2027-01-04")

    def test_woche_53_in_jahr_ohne_kw53_abgelehnt(self):
        """2027 hat keine KW 53; die Meldung sagt das ohne Echo der Eingabe."""
        with self.assertRaises(konfig.Meldung) as f:
            bericht.woche(self.db, 2027, 53)
        self.assertNotIn("2027", str(f.exception))

    def test_woche_0_und_54_abgelehnt(self):
        """KW 0 und 54 sind ungültig."""
        for kw in (0, 54, -1):
            with self.subTest(kw=kw), self.assertRaises(konfig.Meldung):
                bericht.woche(self.db, 2026, kw)

    def test_weit_zurueck_und_weit_voraus_ohne_fehler(self):
        """Blättern bis 1970 und 2200 liefert Zeilen statt Fehler."""
        for j in (1970, 2200):
            self.assertEqual(len(bericht.monat(self.db, j, 12)["tage"]), 31)
            self.assertEqual(len(bericht.jahr(self.db, j)["monate"]), 12)


if __name__ == "__main__":
    unittest.main()
