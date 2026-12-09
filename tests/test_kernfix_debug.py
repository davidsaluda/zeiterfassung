# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026 (Rechenkern): Pflichtpause ohne Einträge ganz außerhalb der Regelarbeitszeit, Jahreslimit Gleittag und
Familientag beim Speichern nach limit_bisher (Startwerte, ab, Werktag) und ganze Tage (Urlaub, angespart, Gleittag, Familientag)
nur an Werktagen."""
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import konfig, papierkorb, stempel
from kern import regeln
from kern.zeit import parse_hhmm
from routen import routen_zeiten as rz
from tests.vorlage import frisch

TAG = date(2030, 3, 5)                                  # nach regeln.KAPPZEIT_AB, ein Dienstag
ALTER_TAG = date(2025, 3, 4)                            # vor regeln.KAPPZEIT_AB, ein Dienstag
SAMSTAG = date(2037, 3, 14)
FEIERTAG = date(2037, 1, 1)
FREIER_TAG = date(2037, 3, 13)                          # Freitag, als eigener freier Tag eingetragen
WERKTAG = date(2037, 3, 12)                             # Donnerstag


def e(art, kommen, gehen, hand=0):
    """Ein Roh-Eintrag [Ort, Kommen, Gehen, Pause von Hand, 0] aus Uhrzeiten hh:mm."""
    return [art, parse_hhmm(kommen), parse_hhmm(gehen, 47), hand, 0]


def rechnen(*eintraege, d=TAG):
    """(Minuten je Eintrag, Kappzeit) der Tagesrechnung ohne Freigabe."""
    liste, kapp = regeln.tag_rechnen([list(x) for x in eintraege], d, False)
    return [x[4] for x in liste], kapp


class MitStand(unittest.TestCase):
    """Jeder Test mit den Voreinstellungen (06:00–20:00, Tagesgrenze 10:00, über 6:00 30 Minuten)."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen für diesen Test."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()

    def tearDown(self):
        """Schließt den eigenen Stand der Voreinstellungen wieder."""
        self._stand.__exit__(None, None, None)


class PflichtpauseAusserhalb(MitStand):
    """Ein Eintrag ganz außerhalb der Regelarbeitszeit macht die Zeit bis zur Regelzeit nicht zur Lücke (keine Pause)."""

    def test_eintrag_vor_beginn(self):
        self.assertEqual(rechnen(e("dst", "05:00", "05:30"), e("dst", "08:00", "16:00")), ([0, 450], {"vor": 30, "nach": 0, "ueber": 0}))

    def test_eintrag_nach_ende(self):
        self.assertEqual(rechnen(e("dst", "08:00", "16:00"), e("ho", "21:00", "22:00")), ([450, 0], {"vor": 0, "nach": 60, "ueber": 0}))

    def test_pause_je_eintrag(self):
        self.assertEqual(regeln.pausen_je_eintrag([e("dst", "05:00", "05:30"), e("dst", "08:00", "16:00")], TAG, False), [0, 30])

    def test_gleich_wie_ohne_eintrag_ausserhalb(self):
        self.assertEqual(rechnen(e("dst", "08:00", "16:00"))[0], [450])

    def test_eintrag_bis_mitternacht(self):
        self.assertEqual(rechnen(e("dst", "08:00", "16:00"), e("ho", "22:00", "24:00")), ([450, 0], {"vor": 0, "nach": 120, "ueber": 0}))

    def test_nur_ausserhalb_0_minuten(self):
        self.assertEqual(rechnen(e("dst", "05:00", "05:30"), e("ho", "21:00", "22:00")), ([0, 0], {"vor": 30, "nach": 60, "ueber": 0}))

    def test_eintrag_ueber_die_grenze_bleibt_luecke(self):
        """Ein Eintrag mit Zeit innerhalb (05:30–06:30) zählt mit: die Lücke 06:30–08:00 ist Pause wie bisher."""
        self.assertEqual(rechnen(e("dst", "05:30", "06:30"), e("dst", "08:00", "16:00")), ([30, 480], {"vor": 30, "nach": 0, "ueber": 0}))

    def test_blatt_mit_eintrag_vor_beginn(self):
        """Derselbe Fall über die Blöcke des Bearbeiten-Formulars (Weg der Person): Büro 7:30 (die Pause des Tages bleibt Kommen bis Gehen ohne Netto und Kappzeit)."""
        _, _, pause, ho, dst, _ = stempel.bloecke([{"art": "dst", "kommen": "05:00", "gehen": "05:30"}, {"art": "dst", "kommen": "08:00", "gehen": "16:00"}], TAG)
        self.assertEqual((ho, dst, pause), (0, 450, 180))

    def test_alter_tag_unveraendert(self):
        self.assertEqual(rechnen(e("dst", "05:00", "05:30"), e("dst", "08:00", "16:00"), d=ALTER_TAG)[0], [30, 480])


class GanzeTageSpeichern(MitStand):
    """tag_speichern prüft Urlaub, angespart, Gleittag und Familientag nach regeln.ganzen_tag_pruefen (Werktag, Jahreslimit)."""

    def setUp(self):
        """Legt eine frische Datenbank mit 30 Urlaubstagen 2037, einem eigenen freien Tag und einem Familientag an."""
        super().setUp()
        self.db = frisch()
        self.db.jahr_setzen(2037, 30, [FREIER_TAG])
        self.db.meta_setzen("familientage_2037", "1")

    def speichern(self, d: date, art: str):
        """Ganzen Tag ohne Zeiten speichern."""
        return rz.tag_speichern(self.db, {"datum": d.isoformat(), "art": art, "ho": "", "dst": ""})

    def test_kein_werktag_abgelehnt(self):
        for art in ("urlaub", "gleittag", "familientag", "angespart"):
            for d in (SAMSTAG, FEIERTAG, FREIER_TAG):
                with self.subTest(art=art, d=d):
                    with self.assertRaises(rz.Fehler) as f:
                        self.speichern(d, art)
                    if art != "angespart":                              # angespart ohne Konto scheitert sonst schon am Konto
                        self.assertIn("nur an Werktagen", str(f.exception))

    def test_urlaub_am_werktag_geht(self):
        self.speichern(WERKTAG, "urlaub")
        self.assertEqual([t.art for t in self.db.tage(2037) if t.datum == WERKTAG], ["urlaub"])

    def test_startwert_19_zweiter_gleittag_abgelehnt(self):
        self.db.startwerte_setzen({"ab": "2037-09-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 19, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.speichern(date(2037, 9, 2), "gleittag")
        with self.assertRaises(rz.Fehler) as f:
            self.speichern(date(2037, 9, 3), "gleittag")
        self.assertIn("schon 20", str(f.exception))

    def test_gleittag_vor_ab_zaehlt_nicht(self):
        """Ein Gleittag vor „ab“ steckt schon im Startwert und zählt nicht doppelt."""
        self.speichern(date(2037, 8, 3), "gleittag")
        self.db.startwerte_setzen({"ab": "2037-09-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 19, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.speichern(date(2037, 9, 2), "gleittag")

    def test_gleittag_ueberschreiben_am_limit(self):
        """Denselben Tag erneut speichern zählt ihn nicht doppelt."""
        self.db.startwerte_setzen({"ab": "2037-09-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 19, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.speichern(date(2037, 9, 2), "gleittag")
        self.speichern(date(2037, 9, 2), "gleittag")

    def test_familientag_limit(self):
        werktage = [d for d in (date(2037, 6, 1) + timedelta(days=i) for i in range(30)) if regeln.ist_werktag(d, set())]
        for d in werktage[:10]:
            self.speichern(d, "familientag")
        with self.assertRaises(rz.Fehler) as f:
            self.speichern(werktage[10], "familientag")
        self.assertIn("Höchstens 10 Familientage", str(f.exception))

    def test_familientage_aus_abgelehnt(self):
        self.db.meta_setzen("familientage_2037", "0")
        with self.assertRaises(rz.Fehler) as f:
            self.speichern(WERKTAG, "familientag")
        self.assertIn("nicht aktiviert", str(f.exception))

    def test_papierkorb_am_limit_abgelehnt(self):
        """Wiederherstellen eines Gleittags, wenn das Jahreslimit (Startwert 19 plus ein neuer Gleittag) inzwischen erreicht ist."""
        self.db.startwerte_setzen({"ab": "2037-09-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 19, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        rz.tag_mit_rueckgaengig(self.db, {"datum": "2037-09-02", "art": "gleittag", "ho": "", "dst": ""})
        rz.tag_mit_rueckgaengig(self.db, {"datum": "2037-09-02", "art": "", "ho": "", "dst": ""})
        self.speichern(date(2037, 9, 3), "gleittag")
        nr = next(e["id"] for e in papierkorb.liste(self.db) if e["datum"] == "2037-09-02")
        with self.assertRaises(papierkorb.PapierkorbFehler):
            rz.aus_papierkorb(self.db, nr)
        self.assertFalse(any(t.datum == date(2037, 9, 2) for t in self.db.tage(2037)))

    def test_sammel_import_zaehlt_buendel(self):
        """Sammel-Import: die Tage davor im selben Zug zählen auf das Limit (buendel)."""
        self.db.startwerte_setzen({"ab": "2037-09-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 19, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        buendel = rz.Vormerkung()
        rz.tag_speichern(self.db, {"datum": "2037-09-02", "art": "gleittag", "ho": "", "dst": ""}, buendel)
        with self.assertRaises(rz.Fehler):
            rz.tag_speichern(self.db, {"datum": "2037-09-03", "art": "gleittag", "ho": "", "dst": ""}, buendel)


if __name__ == "__main__":
    unittest.main()
