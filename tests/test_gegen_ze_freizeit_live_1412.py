# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (unabhängig vom Bauteam) zu Auftrag 14.12.2026, T3 „Freizeitkonto live an freien Tagen“.

Dienst: GET /api/stempel (stempel.status) liefert bei laufender Uhr Stücke „freizeit_live“ [Minute ab Beginn, Wert, Steigung] wie „konto_live“:
um wie viel „Gehen“ in Minute i das Freizeitkonto ändert. Gegenprobe je Fall von außen: Freizeitkonto vorher plus Stück-Wert ist genau das
Freizeitkonto nach „Gehen“ zur selben Minute (woche.freizeit_konto). Erwartungswerte von Hand: Vollzeit 40 Stunden Mo–Fr, Bayern.
Oberfläche: stempeluhr.js liest freizeit_live nur bei einer Uhr von heute, die Kachel „Freizeitkonto“ trägt ihren gebuchten Stand (data-min)
ohne aria-live; die Design-Prüfung kennt einen Zustand „laufende Uhr an einem freien Tag“."""
import glob
import os
import pathlib
import re
import sys
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "..", "app"))
from webtext import lesen  # noqa: E402
from daten import stempel  # noqa: E402
from kern import woche  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import standard_db  # noqa: E402

FREITAG = date(2026, 12, 4)
SAMSTAG = date(2026, 12, 5)
SONNTAG = date(2026, 12, 6)
MITTWOCH = date(2026, 12, 2)                                # Arbeitstag mit Soll 480
NEUJAHR = date(2027, 1, 1)                                  # Feiertag und Jahreswechsel
SCHALTTAG_SONNTAG = date(2032, 2, 29)                       # 29.02.2032 ist ein Sonntag
ACHT_STUNDEN = 480
PRUEF_ORDNER = os.path.join(HIER, "..", "werkzeuge", "pruefen")


def stueck_wert(stuecke: list, i: int) -> int:
    """Wert der Stücke [Minute, Wert, Steigung] in Minute i, wie stueckWert() im Browser."""
    von, wert, steigung = next((x for x in reversed(stuecke) if x[0] <= i), [0, 0, 1])
    return wert + steigung * (i - von)


class FreizeitLiveDienst(unittest.TestCase):
    """freizeit_live von stempel.status: Freizeitkonto vorher plus Stück-Wert = Freizeitkonto nach „Gehen“."""

    def setUp(self):
        """Frische Prüf-Datenbank mit Standardprofil."""
        self.db = standard_db(self)

    def eintrag(self, tag: date, minuten: int = ACHT_STUNDEN):
        """Gebuchter Tag, damit die Konten vor dem Prüftag beginnen."""
        self.db.tag_setzen(tag, minuten, 0, "", "")

    def pruefen(self, tag: date, beginn: str, ende: str, art: str = "ho") -> int:
        """Uhr seit beginn am tag, „Gehen“ um ende; prüft die Gleichung und gibt die Änderung des Freizeitkontos zurück."""
        b, jetzt = datetime.fromisoformat(f"{tag}T{beginn}"), datetime.fromisoformat(f"{tag}T{ende}")
        stempel.start(self.db, art, b, beginn)
        st, vorher = stempel.status(self.db, jetzt), woche.freizeit_konto(self.db, tag)
        self.assertIn("freizeit_live", st)
        i = int((jetzt - b).total_seconds() // 60)
        stempel.stop(self.db, jetzt)
        nachher = woche.freizeit_konto(self.db, tag)
        self.assertEqual(vorher + stueck_wert(st["freizeit_live"], i), nachher)
        return nachher - vorher

    def test_samstag_eine_stunde(self):
        self.eintrag(FREITAG)
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "11:00"), 60)

    def test_sonntag_buero(self):
        self.eintrag(FREITAG)
        self.assertEqual(self.pruefen(SONNTAG, "09:00", "11:30", art="dst"), 150)

    def test_feiertag_neujahr_jahreswechsel(self):
        self.eintrag(date(2026, 12, 30))
        self.assertEqual(self.pruefen(NEUJAHR, "08:00", "10:00"), 120)

    def test_schaltjahr_29_februar_sonntag(self):
        self.eintrag(date(2032, 2, 27))
        self.assertEqual(self.pruefen(SCHALTTAG_SONNTAG, "08:00", "09:15"), 75)

    def test_null_minuten(self):
        self.eintrag(FREITAG)
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "10:00"), 0)

    def test_pflichtpause_geht_ab(self):
        """07:00 bis 16:15 sind 555 Minuten brutto; die Pflichtpause geht ab wie beim Gehen."""
        self.eintrag(FREITAG)
        self.assertLess(self.pruefen(SAMSTAG, "07:00", "16:15"), 555)

    def test_kappzeit_nach_regelarbeitszeit(self):
        """19:00 bis 21:30: nur bis 20:00 zählt."""
        self.eintrag(FREITAG)
        self.assertEqual(self.pruefen(SAMSTAG, "19:00", "21:30"), 60)

    def test_mitternacht_ende_23_59(self):
        self.eintrag(FREITAG)
        self.assertEqual(self.pruefen(SAMSTAG, "18:00", "23:59"), 120)

    def test_schon_gebucht_am_samstag(self):
        """Samstag schon 02:00 gebucht, Uhr eine weitere Stunde: +60."""
        self.eintrag(FREITAG)
        self.eintrag(SAMSTAG, 120)
        self.assertEqual(self.pruefen(SAMSTAG, "14:00", "15:00"), 60)

    def test_arbeitstag_aendert_nichts(self):
        self.eintrag(date(2026, 12, 1))
        self.assertEqual(self.pruefen(MITTWOCH, "08:00", "10:30"), 0)

    def test_arbeitstag_steigung_null(self):
        """An einem Arbeitstag liegen alle Stücke bei Wert 0 und Steigung 0."""
        self.eintrag(date(2026, 12, 1))
        stempel.start(self.db, "ho", datetime(2026, 12, 2, 8, 0), "08:00")
        st = stempel.status(self.db, datetime(2026, 12, 2, 9, 0))
        self.assertTrue(st["freizeit_live"])
        self.assertTrue(all(x[1] == 0 and x[2] == 0 for x in st["freizeit_live"]), st["freizeit_live"])

    def test_vor_ab_der_startwerte(self):
        """Startwerte ab Montag danach: der Samstag davor zählt nicht ins Freizeitkonto."""
        self.db.startwerte_setzen({"ab": "2026-12-07", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "12:00"), 0)

    def test_teilzeit_freier_freitag_ist_kein_freizeittag(self):
        """Teilzeit Mo–Do: der Freitag ist kein Soll-Tag, aber auch kein Wochenende/Feiertag, also kein Freizeitkonto."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 11, 1), date(2026, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.eintrag(date(2026, 12, 3))
        self.assertEqual(self.pruefen(FREITAG, "08:00", "10:00"), 0)

    def test_elternzeit_samstag(self):
        self.eintrag(date(2026, 11, 30))
        self.db.abschnitt_speichern(Abschnitt(date(2026, 12, 1), date(2026, 12, 31), 0.0, "elternzeit", ""))
        self.assertEqual(self.pruefen(SAMSTAG, "10:00", "11:00"), 60)

    def test_gleitzeit_bleibt_am_samstag_still(self):
        """An einem freien Tag geht die Zeit nicht ins Gleitzeit-Konto (konto_live bleibt 0)."""
        self.eintrag(FREITAG)
        stempel.start(self.db, "ho", datetime(2026, 12, 5, 10, 0), "10:00")
        st = stempel.status(self.db, datetime(2026, 12, 5, 11, 0))
        self.assertEqual(stueck_wert(st["konto_live"], 60), 0)
        self.assertEqual(stueck_wert(st["freizeit_live"], 60), 60)

    def test_ohne_uhr_kein_freizeit_live(self):
        """Ohne laufende Uhr keine Live-Stücke."""
        self.assertNotIn("freizeit_live", stempel.status(self.db, datetime(2026, 12, 5, 10, 0)))


class FreizeitLiveOberflaeche(unittest.TestCase):
    """Quelltext der Oberfläche: Kachel geht mit, nur bei Uhr von heute, ohne aria-live; Zustand in der Design-Prüfung."""

    def test_stempeluhr_liest_freizeit_live_nur_bei_uhr_von_heute(self):
        """Uhr seit gestern zählt nicht: wie laufendesKonto nur mit stempelHeute()."""
        zeilen = [z for z in lesen("stempeluhr.js").splitlines() if "freizeit_live" in z]
        self.assertTrue(zeilen, "stempeluhr.js liest freizeit_live nicht")
        self.assertTrue(any("stempelHeute()" in z for z in zeilen), zeilen)

    def test_kachel_traegt_gebuchten_stand(self):
        """Die Kachel „Freizeitkonto“ zeigt den Stand über freizeitStand, das den gebuchten Stand als data-min trägt; kein aria-live."""
        zeile = next(z for z in lesen("seiten/start.js").splitlines() if 'kachel("Freizeitkonto"' in z)
        self.assertIn("freizeitStand(", zeile)
        self.assertNotIn("aria-live", zeile)
        stand = re.search(r"function freizeitStand\(.*?\n\}", lesen("stempeluhr.js"), re.S).group(0)
        self.assertIn("data-min", stand)
        self.assertNotIn("aria-live", stand)

    def test_saldo_laufend_gemeinsam(self):
        """Freizeitkonto und Kachel „Gleitzeit“ schreiben den laufenden Saldo über denselben Helfer saldoLaufend (keine doppelte Logik)."""
        uhr, gz = lesen("stempeluhr.js"), lesen("bausteine/gleitzeit_verlauf.js")
        self.assertEqual(len(re.findall(r"function saldoLaufend\(", uhr + gz)), 1)
        for text, name in ((uhr, "freizeitLaufend"), (gz, "gzKachelLaufend")):
            rumpf = re.search(rf"function {name}\(.*?\n\}}", text, re.S).group(0)
            self.assertIn("saldoLaufend(", rumpf, name)
            self.assertNotIn("e.zuletzt = m", rumpf, name)

    def test_zustand_laufende_uhr_an_freiem_tag(self):
        """ZUSTAENDE kennen einen Zustand der Startseite mit laufender Uhr an einem freien Tag."""
        text = "".join(pathlib.Path(p).read_text(encoding="utf-8") for p in [os.path.join(PRUEF_ORDNER, "pruef_design.mjs"),
                                                                  *glob.glob(os.path.join(PRUEF_ORDNER, "zustaende", "*.mjs"))])
        namen = set(re.findall(r'"(start/[a-z0-9-]+)"', text))
        self.assertTrue([n for n in namen if re.search("freizeit-laeuft|stempel.*(frei|wochenende|feiertag)", n)], "kein Zustand start/freizeit-laeuft")


if __name__ == "__main__":
    unittest.main()
