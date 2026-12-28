# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fehlersuche 26.12.2026, Durchgang 3, Rechenkern und Sync: Regeln speichern ohne Änderung.
Nur Wegwerf-Datenbanken mit erfundenen Tagen."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest import mock

from daten import konfig, sync
from routen.routen_einstellungen import EinstellungenRouten
from tests import test_gegen_dbg_2512_kern as g1  # als Modul: sonst liefen seine Testklassen hier doppelt
from tests.testhilfen import json_anfrage
from tests.vorlage import server_starten, standard_db


class RegelnOhneAenderung(unittest.TestCase):
    """„Speichern“ ohne geänderten Wert legt keine Version an: Die Liste zeigte sonst „Ab heute: Nur andere Einstellungen geändert“."""

    def setUp(self):
        """Dienst mit den Regeln ab Werk."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        server_starten(self)

    def speichern(self, **koerper) -> list:
        """PUT /api/konfig; gibt „gültig ab“ aller Versionen zurück."""
        status, antwort = json_anfrage(self.port, "PUT", "/api/konfig", koerper)
        self.assertEqual(status, 200, antwort)
        return [v["ab"] for v in antwort["versionen"]]

    def test_ab_heute(self):
        """Dieselben Werte ab heute: weiter nur die Grundversion; ein anderer Wert gilt ab heute."""
        werte = {"urlaub_tage": konfig.CFG["urlaub_tage"], "wochenstunden": 40}
        self.assertEqual(self.speichern(modus="ab_heute", werte=werte), [konfig.BEGINN])
        self.assertEqual(self.speichern(modus="ab_heute", werte={**werte, "urlaub_tage": 28}), [konfig.BEGINN, date.today().isoformat()])

    def test_kind_krank_ab_jahresbeginn(self):
        """„Kind krank speichern“ schickt ab_datum_folgend: ohne Änderung keine Version zum 1.1., eine spätere Version bekommt den Wert trotzdem."""
        dienst = konfig.CFG["kind_krank_dienst"]
        self.assertEqual(self.speichern(modus="ab_datum_folgend", ab="2027-01-01", werte={"kind_krank_dienst": dienst}), [konfig.BEGINN])
        self.speichern(modus="ab_datum", ab="2028-01-01", werte={"kind_krank_dienst": "beamte_by"})
        self.assertEqual(self.speichern(modus="ab_datum_folgend", ab="2027-01-01", werte={"kind_krank_dienst": dienst}), [konfig.BEGINN, "2028-01-01"])
        self.assertEqual(konfig.fuer(date(2028, 5, 2))["kind_krank_dienst"], dienst)

    def test_ausdrueckliches_datum_bleibt(self):
        """„Ab diesem Datum“ hält den Wert ab dort fest, auch wenn er heute schon gilt: Eine Änderung ab heute endet dann an diesem Tag."""
        self.assertEqual(self.speichern(modus="ab_datum", ab="2050-01-01", werte={"urlaub_tage": 30}), [konfig.BEGINN, "2050-01-01"])

    def test_am_selben_tag_zurueckgenommen(self):
        """Erst 28, dann wieder 30 Urlaubstage ab heute: Die Version von heute gleicht der davor und fällt weg."""
        self.speichern(modus="ab_heute", werte={"urlaub_tage": 28})
        self.assertEqual(self.speichern(modus="ab_heute", werte={"urlaub_tage": 30}), [konfig.BEGINN])

    def test_ab_jahresbeginn_zurueckgenommen(self):
        """Dienstverhältnis, Kind krank und Feiertage (ab_datum_folgend) hin und zurück: keine gleiche Version zum 1.1., spätere Versionen folgen."""
        hin = {"dienstverhaeltnis": "beamte_by", "kind_krank_dienst": "beamte_by", "feiertage_aus": ["Fronleichnam"]}
        for feld, wert in hin.items():
            for spaeter in ([], ["2028-01-01"]):
                with self.subTest(feld=feld, spaeter=spaeter):
                    konfig.zuruecksetzen()
                    vorher = konfig.CFG[feld]
                    for ab in spaeter:
                        self.speichern(modus="ab_datum", ab=ab, werte={"wochenstunden": 35})
                    ab_neujahr = {"modus": "ab_datum_folgend", "ab": "2027-01-01"}
                    self.assertEqual(self.speichern(**ab_neujahr, werte={feld: wert}), [konfig.BEGINN, "2027-01-01", *spaeter])
                    self.assertEqual(self.speichern(**ab_neujahr, werte={feld: vorher}), [konfig.BEGINN, *spaeter])
                    self.assertEqual(konfig.fuer(date(2028, 5, 2))[feld], vorher)

    def test_zweite_aenderung_am_selben_tag_bleibt(self):
        """Nur eine von zwei Änderungen zurückgenommen: Die Version von heute behält die andere."""
        self.speichern(modus="ab_heute", werte={"urlaub_tage": 28, "wochenstunden": 35})
        self.assertEqual(self.speichern(modus="ab_heute", werte={"urlaub_tage": 30}), [konfig.BEGINN, date.today().isoformat()])
        self.assertEqual(konfig.CFG["wochenstunden"], 35)

    def test_wert_einer_neueren_fassung_bleibt(self):
        """Die Version von heute trägt einen Wert, den diese Fassung nicht kennt: Sie bleibt, sonst ginge er verloren."""
        self.speichern(modus="ab_heute", werte={"urlaub_tage": 28})
        konfig.UNBEKANNT[date.today().isoformat()] = {"neue_regel": 1}
        self.assertEqual(self.speichern(modus="ab_heute", werte={"urlaub_tage": 30}), [konfig.BEGINN, date.today().isoformat()])


class RegelnOhneAenderungSync(g1.Geraete):
    """Speichern ohne Änderung ist für die anderen Geräte keine neue Fassung."""

    def setUp(self):
        """Wie g1.Geraete, dazu der Speicherweg der Einstellungen."""
        super().setUp()
        self.routen = EinstellungenRouten.__new__(EinstellungenRouten)

    def test_ab_werk_ohne_gespeicherte_regeln(self):
        """Beide ab Werk, b stellt 28 Urlaubstage ein, a speichert unverändert, in jedem Modus ohne eigenes Datum: Überall gilt 28, ohne Konflikt."""
        for modus in ("ab_heute", "rueckwirkend", "ueberall"):
            with self.subTest(modus=modus):
                self.tearDown()
                self.setUp()
                konfig.laden(self.b)
                self.routen._konfig_speichern(self.b, {"urlaub_tage": 28}, {"modus": "ab_heute"})
                konfig.laden(self.a)
                self.routen._konfig_speichern(self.a, {"urlaub_tage": 30, "wochenstunden": 40}, {"modus": modus})
                self.assertIsNone(self.a.meta_lesen("konfig"))
                self.alle_runden()
                for n, db in self.db.items():
                    self.assertNotIn(sync.KONFIG_SATZ, db.konflikte(), n)
                    self.assertEqual(json.loads(db.meta_lesen("konfig"))["versionen"][-1]["werte"]["urlaub_tage"], 28, n)

    def test_gespeicherter_text_ohne_neueres_feld(self):
        """Vor einem Update gespeicherte Regeln kennen ein neueres Feld nicht: Speichern ohne Änderung schreibt sie nicht neu, eine echte Änderung schon."""
        werte = {k: w for k, w in konfig.STANDARD.items() if k != "kind_krank_dienst"}
        alt = json.dumps({"versionen": [{"ab": konfig.BEGINN, "werte": werte}]})
        self.a.meta_setzen("konfig", alt)
        konfig.laden(self.a)
        self.routen._konfig_speichern(self.a, {"urlaub_tage": 30}, {"modus": "ab_heute"})
        self.assertEqual(self.a.meta_lesen("konfig"), alt)
        self.routen._konfig_speichern(self.a, {"urlaub_tage": 28}, {"modus": "ab_heute"})
        self.assertNotEqual(self.a.meta_lesen("konfig"), alt)

    def test_profilwahl_mit_eintraegen_ohne_andere_regeln(self):
        """„Wie arbeitest du?“ mit vorhandenen Einträgen und den Regeln, die schon gelten: nichts zu speichern."""
        self.a.tag_setzen(g1.TAG, 480, 0, "", "")
        konfig.laden(self.a)
        gleich = next(n for n, p in konfig.PROFILE_FEST.items() if p["werte"] == konfig.STANDARD)
        konfig.profil_waehlen(self.a, gleich)
        self.assertIsNone(self.a.meta_lesen("konfig"))
        self.assertEqual(konfig.gewaehlt(self.a), gleich)

    def test_kein_konflikt_mit_echter_aenderung(self):
        """b stellt 28 Urlaubstage ein, a speichert seine Regeln unverändert: Es gilt überall 28, ohne Konflikt."""
        konfig.aendern({"urlaub_tage": 29}, "rueckwirkend")
        konfig.speichern(self.a)
        self.alle_runden()
        self.spaeter()
        konfig.aendern({"urlaub_tage": 28}, "rueckwirkend")
        konfig.speichern(self.b)
        konfig.laden(self.a)
        konfig.aendern({"urlaub_tage": 29}, "ab_heute")
        konfig.speichern(self.a)
        self.alle_runden()
        for n, db in self.db.items():
            with self.subTest(geraet=n):
                self.assertNotIn(sync.KONFIG_SATZ, db.konflikte())
                self.assertEqual(json.loads(db.meta_lesen("konfig"))["versionen"][-1]["werte"]["urlaub_tage"], 28)


class LesenWaehrendLaden(unittest.TestCase):
    """GET-Anfragen lesen die Regeln ohne db.lock: Mitten in konfig.laden gelten für andere Threads die bisherigen Regeln."""

    def test_anderer_thread_sieht_die_bisherigen_regeln(self):
        """Fester Ablauf statt Zufall: Ein zweiter Thread liest genau dann, wenn laden die Datenbank liest."""
        db = standard_db(self)
        konfig.setzen({"wochenstunden": 35.0})
        konfig.speichern(db)
        gesehen, lesen = [], db.meta_lesen
        with ThreadPoolExecutor(1) as anderer:
            def dazwischen(*a):
                """Liest wie die Datenbank und merkt sich, was der andere Thread gerade sieht."""
                gesehen.append(anderer.submit(lambda: (konfig.fuer(date.today())["wochenstunden"], konfig.CFG["wochenstunden"])).result())
                return lesen(*a)
            with mock.patch.object(db, "meta_lesen", dazwischen):
                konfig.laden(db)
        self.assertEqual(set(gesehen), {(35.0, 35.0)})
        self.assertEqual(konfig.CFG["wochenstunden"], 35.0)


if __name__ == "__main__":
    unittest.main()
