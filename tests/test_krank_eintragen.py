# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""UX-Prüfung 05.12.2026, Punkt 1: Krank über mehrere Tage am Stück eintragen (Blatt „Krank eintragen“ der Seite Krank).
Nur Arbeitstage laut Abschnitt, belegte Tage bleiben (übersprungen mit Grund), Tag der laufenden Uhr nicht, Attest für die ganze Phase,
Rückgängig für alle. Wegwerf-Datenbanken, Regeln ab Werk (Bayern, Heiligabend und Silvester frei)."""
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from daten import konfig, rueckgaengig
from daten.db import Db
from kern import planung
from kern.regeln import Abschnitt
from routen import routen_zeiten as rz

HEUTE = date(2038, 4, 30)          # Freitag


class KrankEintragen(unittest.TestCase):
    """planung.krank_vorschau und das Eintragen über routen_zeiten.planen."""

    def setUp(self):
        """Regeln ab Werk (auch nach dem Test) und eine leere Wegwerf-Datenbank."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))

    def vorschau(self, von, bis, heute=HEUTE):
        """Vorschau „Krank“ von bis bis mit festem heutigen Tag."""
        return planung.krank_vorschau(self.db, von, bis, heute=heute)

    def eintragen(self, von, bis, attest="", heute=HEUTE):
        """Trägt den Zeitraum wie POST /api/krank ein und liefert die Antwort."""
        return rz.planen(self.db, planung.KRANK_ART, self.vorschau(von, bis, heute), attest=attest)

    def arten(self):
        """{Datum: (Art, Attest)} aller gespeicherten Tage."""
        return {t.datum: (t.art, t.attest) for t in self.db.tage_alle()}

    def test_nur_arbeitstage_ohne_feiertage(self):
        """Mo 19.04. bis Fr 30.04.2038: 10 Werktage minus Karfreitag 23.04. und Ostermontag 26.04. = 8 Kranktage, Wochenende nicht."""
        v = self.vorschau(date(2038, 4, 19), HEUTE)
        self.assertEqual(v["neu"], ["2038-04-" + t for t in ("19", "20", "21", "22", "27", "28", "29", "30")])
        self.assertEqual((v["art"], v["titel"], v["jahre"], v["gesperrt"]), ("krank", "Krank", [], False))

    def test_jahreswechsel(self):
        """Mo 28.12.2037 bis Fr 08.01.2038: Silvester (frei ab Werk), Neujahr und Heilige Drei Könige (Bayern) fallen weg: 28., 29., 30.12., 04., 05., 07., 08.01."""
        v = self.vorschau(date(2037, 12, 28), date(2038, 1, 8))
        self.assertEqual(v["neu"], ["2037-12-28", "2037-12-29", "2037-12-30", "2038-01-04", "2038-01-05", "2038-01-07", "2038-01-08"])

    def test_schaltjahr(self):
        """Mo 27.02. bis Fr 02.03.2040: der 29.02.2040 (Mittwoch) ist ein Arbeitstag, also 5 Tage."""
        v = self.vorschau(date(2040, 2, 27), date(2040, 3, 2), heute=date(2040, 3, 2))
        self.assertEqual(v["neu"], ["2040-02-27", "2040-02-28", "2040-02-29", "2040-03-01", "2040-03-02"])

    def test_teilzeit_freier_freitag_zaehlt_nicht(self):
        """Teilzeit Mo–Do: Mo 26.04. bis Fr 30.04.2038 ohne Ostermontag 26.04. und ohne den freien Freitag = Di, Mi, Do."""
        self.db.abschnitt_speichern(Abschnitt(date(2038, 1, 1), date(2038, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.assertEqual(self.vorschau(date(2038, 4, 26), HEUTE)["neu"], ["2038-04-27", "2038-04-28", "2038-04-29"])

    def test_elternzeit_null_tage_nichts_geschrieben(self):
        """Elternzeit mit 0 h im ganzen Zeitraum: 0 neue Tage; Eintragen schreibt nichts und merkt kein Rückgängig."""
        self.db.abschnitt_speichern(Abschnitt(date(2038, 4, 1), date(2038, 4, 30), 0.0, "elternzeit", ""))
        v = self.vorschau(date(2038, 4, 19), HEUTE)
        self.assertEqual(v["neu"], [])
        r = rz.planen(self.db, planung.KRANK_ART, v)
        self.assertEqual((r["eingetragen"], r["rueckgaengig"], self.db.tage_alle()), (0, None, []))

    def test_nur_wochenende_null_tage(self):
        """Sa 24.04. bis So 25.04.2038: kein Arbeitstag, 0 neue Tage."""
        self.assertEqual(self.vorschau(date(2038, 4, 24), date(2038, 4, 25))["neu"], [])

    def test_belegte_tage_bleiben_und_kranke_zaehlen_als_schon(self):
        """Mo 19.04. Arbeitszeit, Di 20.04. Urlaub, Mi 21.04. Krank im Dienst bleiben (übersprungen mit Grund);
        Do 22.04. Krank und Di 27.04. Krank mit Attest sind schon so eingetragen. Neu: 28., 29., 30.04."""
        self.db.tag_setzen(date(2038, 4, 19), 240, 0, "", "")
        self.db.tag_setzen(date(2038, 4, 20), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2038, 4, 21), 120, 0, "krank_dienst", "")
        self.db.tag_setzen(date(2038, 4, 22), 0, 0, "krank", "")
        self.db.tag_setzen(date(2038, 4, 27), 0, 0, "krank_attest", "", attest="2038-04-27")
        v = self.vorschau(date(2038, 4, 19), HEUTE)
        self.assertEqual((v["neu"], v["schon"]), (["2038-04-28", "2038-04-29", "2038-04-30"], 2))
        self.assertEqual(v["uebersprungen"], [{"datum": "2038-04-19", "grund": "schon eingetragen: Arbeitszeit"},
                                              {"datum": "2038-04-20", "grund": "schon eingetragen: Erholungsurlaub"},
                                              {"datum": "2038-04-21", "grund": "schon eingetragen: Krank im Dienst"}])

    def test_tag_der_laufenden_uhr_bleibt(self):
        """Die Stempeluhr läuft seit heute 08:00: heute wird nicht krank eingetragen (sonst zählte das Gehen auf einen Kranktag), gestern schon."""
        self.db.stempel_setzen("ho", datetime(2038, 4, 30, 8, 0))
        v = self.vorschau(date(2038, 4, 29), HEUTE)
        self.assertEqual(v["neu"], ["2038-04-29"])
        self.assertEqual(v["uebersprungen"], [{"datum": "2038-04-30", "grund": planung.UHR_LAEUFT}])

    def test_urlaub_planen_laesst_den_tag_der_uhr_auch_aus(self):
        """Dieselbe Aufteilung gilt für „Urlaub planen“: heute mit laufender Uhr bleibt (Grund UHR_LAEUFT), Mo 03.05.2038 wird Urlaub."""
        self.db.stempel_setzen("ho", datetime(2038, 4, 30, 8, 0))
        v = planung.vorschau(self.db, "urlaub", HEUTE, date(2038, 5, 3), heute=HEUTE)
        self.assertEqual((v["neu"], v["uebersprungen"]), (["2038-05-03"], [{"datum": "2038-04-30", "grund": planung.UHR_LAEUFT}]))

    def test_vor_beginn_der_erfassung_bleibt(self):
        """Erfassung gültig ab Mi 28.04.2038: Mo 26.04. ist Ostermontag, Di 27.04. liegt davor (übersprungen), 28. bis 30.04. neu."""
        self.db.startwerte_setzen({"ab": "2038-04-28", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        v = self.vorschau(date(2038, 4, 26), HEUTE)
        self.assertEqual(v["neu"], ["2038-04-28", "2038-04-29", "2038-04-30"])
        self.assertEqual(v["uebersprungen"], [{"datum": "2038-04-27", "grund": "vor Beginn der Erfassung"}])

    def test_grenzen_des_zeitraums(self):
        """Vergangene Tage gehen; bis höchstens heute + KRANK_VORAUS; von nicht nach bis; höchstens 400 Tage."""
        voraus = HEUTE + timedelta(days=planung.KRANK_VORAUS)
        self.assertEqual(self.vorschau(HEUTE - timedelta(days=300), HEUTE - timedelta(days=300))["von"], "2037-07-04")
        self.assertEqual(self.vorschau(voraus, voraus)["bis"], voraus.isoformat())
        for von, bis, text in ((voraus, voraus + timedelta(days=1), planung.KRANK_ZU_WEIT), (HEUTE, HEUTE - timedelta(days=1), "„von“ liegt nach „bis“"),
                               (HEUTE - timedelta(days=401), HEUTE, "Zeitraum höchstens etwa ein Jahr")):
            with self.subTest(von=von, bis=bis), self.assertRaises(planung.PlanFehler) as f:
                self.vorschau(von, bis)
            self.assertEqual(str(f.exception), text)

    def test_krank_ist_kein_plan(self):
        """Krank bleibt aus der Urlaubsplanung: keine Plan-Art, nicht in den geplanten Zeiträumen der Seite Urlaub."""
        self.assertNotIn(planung.KRANK_ART, planung.PLAN_ARTEN)
        self.eintragen(HEUTE, HEUTE, heute=HEUTE)
        self.assertEqual(planung.zeitraeume(self.db, heute=HEUTE), [])

    def test_eintragen_und_rueckgaengig(self):
        """Mo 19.04. bis Fr 30.04.2038 (Notiz am 20.04. bleibt): 8 Kranktage in einem Zug, ein Rückgängig nimmt alle zurück."""
        self.db.tag_setzen(date(2038, 4, 20), 0, 0, "", "Arzt")
        r = self.eintragen(date(2038, 4, 19), HEUTE)
        self.assertEqual((r["eingetragen"], r["rueckgaengig"]["text"]), (8, "8 Tage Krank eingetragen."))
        self.assertEqual(self.db.tage(2038)[1].notiz, "Arzt")
        self.assertEqual({a for a, _ in self.arten().values()}, {"krank"})
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual([(t.datum, t.art, t.notiz) for t in self.db.tage_alle()], [(date(2038, 4, 20), "", "Arzt")])

    def test_text_nennt_uebersprungene_tage(self):
        """Mo 19.04. Arbeitszeit bleibt: „1 Tag übersprungen“; dazu Di 20.04. Urlaub: „2 Tage übersprungen“ (die Vorschau nennt die Tage einzeln)."""
        self.db.tag_setzen(date(2038, 4, 19), 240, 0, "", "")
        r = self.eintragen(date(2038, 4, 19), date(2038, 4, 21))
        self.assertEqual(r["rueckgaengig"]["text"], "2 Tage Krank eingetragen, 1 Tag übersprungen.")
        self.db.tag_setzen(date(2038, 4, 28), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2038, 4, 29), 0, 0, "urlaub", "")
        r = self.eintragen(date(2038, 4, 28), HEUTE)
        self.assertEqual(r["rueckgaengig"]["text"], "1 Tag Krank eingetragen, 2 Tage übersprungen.")

    def test_attest_gilt_fuer_die_ganze_phase(self):
        """Fr 16.04.2038 schon krank, neu Mo 19.04. bis Mi 21.04. mit Attest vom 19.04.: die Phase reicht über das Wochenende,
        also tragen alle vier Tage „Krank mit Attest“ (wie das Attest über PUT /api/tag). Rückgängig stellt auch den 16.04. wieder her."""
        self.db.tag_setzen(date(2038, 4, 16), 0, 0, "krank", "")
        r = self.eintragen(date(2038, 4, 19), date(2038, 4, 21), attest="2038-04-19")
        tage = [date(2038, 4, 16), date(2038, 4, 19), date(2038, 4, 20), date(2038, 4, 21)]
        self.assertEqual(self.arten(), {d: ("krank_attest", "2038-04-19") for d in tage})
        self.assertEqual(r["rueckgaengig"]["text"], "3 Tage Krank mit Attest eingetragen.")   # die Leiste nennt die geschriebene Art
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(self.arten(), {date(2038, 4, 16): ("krank", "")})

    def test_attest_mit_luecke_in_zwei_phasen(self):
        """Mo 19.04. bis Mi 21.04.2038 mit Arbeitszeit am Di 20.04. (übersprungen): zwei Phasen, beide bekommen das Attest."""
        self.db.tag_setzen(date(2038, 4, 20), 480, 0, "", "")
        self.eintragen(date(2038, 4, 19), date(2038, 4, 21), attest="2038-04-19")
        a = self.arten()
        self.assertEqual((a[date(2038, 4, 19)], a[date(2038, 4, 21)], a[date(2038, 4, 20)]),
                         (("krank_attest", "2038-04-19"), ("krank_attest", "2038-04-19"), ("", "")))


if __name__ == "__main__":
    unittest.main()
