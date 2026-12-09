# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tests für „Daten prüfen“ (eintraege_pruefen.py): je Prüfung ein Fund und ein Nicht-Fund am Rand, leere Datenbank,
Prüfdatensatz, Obergrenze der Liste und Laufzeit bei 10 Jahren. Alle Tage sind erfunden; es gelten die Voreinstellungen
(Bayern, 24.12. und 31.12. frei, Faschingsdienstag 4 Stunden)."""
import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from kern import eintraege_pruefen as ep
from daten import konfig
import pruefdaten
from daten.db import Db
from kern.regeln import Abschnitt


class Grundlage(unittest.TestCase):
    """Eine leere Wegwerf-Datenbank je Test, Regeln auf Werkseinstellung."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine leere Datenbank in einem Temp-Ordner an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.db = Db(os.path.join(self.ordner.name, "t.db"))

    def tag(self, iso, ho=0, dst=0, art="", notiz="", konto=0, kommen=-1, gehen=-1, pause=0):
        """Einen Tag speichern (wie die App)."""
        self.db.tag_setzen(date.fromisoformat(iso), ho, dst, art, notiz, konto, "", 0, kommen, gehen, pause)

    def funde(self, kennung=None):
        """Alle Funde als (id, datum, text, ziel), auf eine Prüfung eingeschränkt, wenn „kennung“ gesetzt ist."""
        return [(f["id"], f["datum"], f["text"], f["ziel"]) for f in ep.funde(self.db) if kennung in (None, f["id"])]


class GehenVorKommen(Grundlage):
    """Prüfung „gehen-vor-kommen“: unmögliche oder halbe Uhrzeiten."""

    def test_gehen_vor_kommen(self):
        """Gehen vor Kommen ergibt einen Fund mit beiden Uhrzeiten."""
        self.tag("2026-11-18", ho=60, kommen=960, gehen=420)
        self.assertEqual(self.funde(), [("gehen-vor-kommen", "2026-11-18", "18.11.2026: Gehen (07:00) liegt nicht nach Kommen (16:00).", "#/tag/2026-11-18")])

    def test_gehen_gleich_kommen_ist_fund_eine_minute_spaeter_nicht(self):
        """Gehen gleich Kommen ist ein Fund, eine Minute später nicht."""
        self.tag("2026-11-18", ho=60, kommen=480, gehen=480)
        self.tag("2026-11-19", ho=1, kommen=480, gehen=481)
        self.assertEqual([f[1:3] for f in self.funde()], [("2026-11-18", "18.11.2026: Gehen (08:00) liegt nicht nach Kommen (08:00).")])

    def test_gehen_nach_mitternacht_kein_fund(self):
        """Gehen 26:00 (nach Mitternacht) ist möglich."""
        self.tag("2026-11-18", dst=600, kommen=480, gehen=26 * 60, pause=480)        # Gehen 26:00 = 2 Uhr am Folgetag
        self.assertEqual(self.funde(), [])

    def test_nur_kommen_oder_nur_gehen(self):
        """Nur Kommen oder nur Gehen ist ein Fund."""
        self.tag("2026-11-18", ho=60, kommen=480)
        self.tag("2026-11-19", ho=60, gehen=960)
        self.assertEqual([f[2] for f in self.funde()], ["18.11.2026: nur Kommen oder nur Gehen eingetragen.",
                                                        "19.11.2026: nur Kommen oder nur Gehen eingetragen."])

    def test_ohne_uhrzeit_kein_fund(self):
        """Ein Tag nur mit Dauer (ohne Uhrzeit) ist kein Fund."""
        self.tag("2026-11-18", ho=480)
        self.assertEqual(self.funde(), [])

    def test_pause_laenger_als_anwesenheit(self):
        """Pause länger als Kommen bis Gehen ist ein Fund, genau gleich lang nicht."""
        self.tag("2026-11-18", ho=1, kommen=480, gehen=540, pause=61)
        self.tag("2026-11-19", ho=1, kommen=480, gehen=540, pause=60)                 # Pause genau so lang: möglich (0 Minuten Arbeit)
        self.assertEqual(self.funde(), [("gehen-vor-kommen", "2026-11-18", "18.11.2026: Die Pause ist länger als die Zeit von Kommen bis Gehen.", "#/tag/2026-11-18")])

    def test_unmoegliche_uhrzeiten_mit_eigenem_text(self):
        """Kommen ab 24:00, Gehen nach 48:00 und Pause über 10 Stunden ergeben je einen eigenen Text; genau an der Grenze kein Fund."""
        self.tag("2026-11-16", ho=1, kommen=1440, gehen=1500)                        # Kommen 24:00
        self.tag("2026-11-17", ho=1, kommen=1439, gehen=1500)                        # Kommen 23:59: möglich
        self.tag("2026-11-18", ho=1, kommen=480, gehen=2881)                         # Gehen 48:01
        self.tag("2026-11-19", ho=1, kommen=480, gehen=2880, pause=600)              # Gehen 48:00, Pause 10:00: möglich
        self.tag("2026-11-20", ho=1, kommen=0, gehen=1000, pause=601)                # Pause 10:01
        self.assertEqual([f[2] for f in self.funde()], ["16.11.2026: Kommen liegt nicht zwischen 00:00 und 23:59.",
                                                        "18.11.2026: Gehen liegt nach 48:00.",
                                                        "20.11.2026: Pause liegt nicht zwischen 0 und 10 Stunden."])

    def test_schaltjahr(self):
        """Der 29.02. erscheint mit richtigem Datum."""
        self.tag("2028-02-29", ho=60, kommen=600, gehen=540)
        self.assertEqual(self.funde(), [("gehen-vor-kommen", "2028-02-29", "29.02.2028: Gehen (09:00) liegt nicht nach Kommen (10:00).", "#/tag/2028-02-29")])


class Doppelt(Grundlage):
    """Prüfung „doppelt“: ganztägige Art mit Arbeitszeit, offener Konflikt der Synchronisierung."""

    def test_urlaub_mit_arbeitszeit(self):
        """Urlaub mit 4 Stunden Arbeitszeit ist ein Fund."""
        self.tag("2026-11-03", ho=240, art="urlaub")
        self.assertEqual(self.funde("doppelt"), [("doppelt", "2026-11-03", "03.11.2026: Erholungsurlaub und 04:00 Stunden Arbeitszeit am selben Tag.", "#/tag/2026-11-03")])

    def test_eine_minute_reicht(self):
        """Schon eine Minute Arbeitszeit an einem Kranktag ist ein Fund."""
        self.tag("2026-11-03", dst=1, art="krank")
        self.assertEqual(self.funde("doppelt"), [("doppelt", "2026-11-03", "03.11.2026: Krank und 00:01 Stunden Arbeitszeit am selben Tag.", "#/tag/2026-11-03")])

    def test_urlaub_mit_0_minuten_kein_fund(self):
        """Urlaub mit 0 Minuten (nur Notiz) ist kein Fund."""
        self.tag("2026-11-03", art="urlaub", notiz="Ausflug")
        self.assertEqual(self.funde(), [])

    def test_krank_im_dienst_mit_zeit_kein_fund(self):
        """„Krank im Dienst“ mit Zeit ist gewollt, kein Fund."""
        self.tag("2026-11-03", dst=180, art="krank_dienst")
        self.assertEqual(self.funde(), [])

    def test_konflikt_der_synchronisierung(self):
        """Ein offener Konflikt eines Tages ist ein Fund, einer einer Einstellung nicht."""
        self.tag("2026-11-03", ho=480)
        self.db.konflikte_aendern({("tag", "2026-11-03"): {"wert": None, "zeit": "", "geraet": "b", "fassung": {"b": 1}},
                                   ("meta", "konfig"): {"wert": None, "zeit": "", "geraet": "b", "fassung": {"b": 1}}})
        self.assertEqual(self.funde(), [("doppelt", "2026-11-03", "03.11.2026: zwei Fassungen nach dem Synchronisieren.", "#/sync")])


class Feiertag(Grundlage):
    """Prüfung „zeit-an-feiertag“: Arbeitszeit, Urlaub, Gleittag oder Familientag an freien Tagen (ohne Wochenende) und in Abschnitten ohne Stunden."""

    def test_arbeitszeit_am_feiertag(self):
        """Arbeitszeit am 1. Mai ist ein Fund mit Namen des Feiertags."""
        self.tag("2026-05-01", ho=240)
        self.assertEqual(self.funde(), [("zeit-an-feiertag", "2026-05-01", "01.05.2026 (Tag der Arbeit): 04:00 Stunden Arbeitszeit.", "#/tag/2026-05-01")])

    def test_urlaub_und_gleittag_am_feiertag(self):
        """Urlaub und Gleittag an Feiertagen sind Funde."""
        self.tag("2026-05-01", art="urlaub")
        self.tag("2026-05-14", art="gleittag")                                        # Christi Himmelfahrt
        self.assertEqual([f[2] for f in self.funde()], ["01.05.2026 (Tag der Arbeit): Erholungsurlaub zählt an freien Tagen nicht.",
                                                        "14.05.2026 (Christi Himmelfahrt): Gleittag zählt an freien Tagen nicht."])

    def test_familientag_am_feiertag(self):
        """Der Familientag zählt an freien Tagen so wenig wie Urlaub (regeln.WERKTAG_ARTEN): ein Fund, am Werktag danach nicht."""
        self.tag("2026-12-25", art="familientag")                                     # 1. Weihnachtstag
        self.tag("2026-12-28", art="familientag")
        self.assertEqual([f[2] for f in self.funde()], ["25.12.2026 (1. Weihnachtstag): Familientag zählt an freien Tagen nicht."])

    def test_urlaub_in_elternzeit_ohne_stunden(self):
        """Urlaub in Elternzeit mit 0 Stunden zählt nicht (regeln.zaehlt_werktag_art): ein Hinweis mit Grund; am Tag nach dem Abschnitt
        und am Wochenende im Abschnitt kein Fund."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 6, 1), date(2026, 6, 30), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.tag("2026-06-10", art="urlaub")
        self.tag("2026-06-13", art="urlaub")                                          # Samstag: kein Werktag, kein Doppel-Fund
        self.tag("2026-07-01", art="gleittag")
        self.assertEqual([f[1:3] for f in self.funde()], [("2026-06-10", "10.06.2026: Erholungsurlaub zählt in Elternzeit (0 Std.) nicht.")])

    def test_krank_und_notiz_am_feiertag_kein_fund(self):
        """Krank oder nur eine Notiz am Feiertag ist kein Fund."""
        self.tag("2026-05-01", art="krank")
        self.tag("2026-05-14", notiz="nur eine Notiz")
        self.assertEqual(self.funde(), [])

    def test_wochenende_kein_fund(self):
        """Arbeit am Wochenende ist kein Fund."""
        self.tag("2026-05-02", ho=240)                                                # Samstag: geht aufs Freizeitkonto, gewollt
        self.tag("2026-05-03", dst=240)
        self.assertEqual(self.funde(), [])

    def test_feiertag_am_samstag_ist_fund(self):
        """Ein gesetzlicher Feiertag bleibt ein Fund, auch wenn er auf einen Samstag fällt."""
        self.tag("2026-10-03", ho=240)                                                # Tag der Dt. Einheit, Samstag
        self.assertEqual([f[2] for f in self.funde()], ["03.10.2026 (Tag der Dt. Einheit): 04:00 Stunden Arbeitszeit."])

    def test_sondertage_am_wochenende_kein_fund(self):
        """Heiligabend, Silvester und eigene freie Tage geben nur einen Werktag frei; am Wochenende ist Arbeit dort Wochenendarbeit, kein Fund."""
        self.db.jahr_setzen(2026, 30, [date(2026, 5, 16)])                           # eigener freier Tag auf einem Samstag
        self.tag("2022-12-24", ho=60)                                                 # Heiligabend, Samstag
        self.tag("2023-12-31", dst=60)                                                # Silvester, Sonntag
        self.tag("2026-05-16", ho=60)
        self.tag("2027-12-31", ho=60)                                                 # Silvester, Freitag: Fund
        self.assertEqual([f[2] for f in self.funde()], ["31.12.2027 (Silvester): 01:00 Stunden Arbeitszeit."])

    def test_faschingsdienstag_kein_fund(self):
        """Der Faschingsdienstag ist ein Arbeitstag, kein Fund."""
        self.tag("2026-02-17", ho=240)
        self.assertEqual(self.funde(), [])

    def test_heiligabend_nur_wenn_frei(self):
        """Heiligabend ist nur ein Fund, wenn er laut Regeln frei ist."""
        self.tag("2026-12-24", ho=120)
        self.assertEqual([f[2] for f in self.funde()], ["24.12.2026 (Heiligabend): 02:00 Stunden Arbeitszeit."])
        konfig.setzen({"heiligabend_frei": False})
        self.assertEqual(self.funde(), [])

    def test_eigener_freier_tag(self):
        """Arbeitszeit am eigenen freien Tag ist ein Fund, am Tag danach nicht."""
        self.db.jahr_setzen(2026, 30, [date(2026, 5, 15)])
        self.tag("2026-05-15", ho=60)
        self.tag("2026-05-18", ho=60)
        self.assertEqual(self.funde(), [("zeit-an-feiertag", "2026-05-15", "15.05.2026 (eigener freier Tag): 01:00 Stunden Arbeitszeit.", "#/tag/2026-05-15")])

    def test_jahreswechsel(self):
        """Silvester und Neujahr werden jeweils im eigenen Jahr erkannt."""
        self.tag("2026-12-31", dst=60)
        self.tag("2027-01-01", ho=60)
        self.tag("2027-01-04", ho=60)
        self.assertEqual([f[1] for f in self.funde()], ["2026-12-31", "2027-01-01"])

    def test_freie_tage_der_teilzeit_und_elternzeit_kein_fund(self):
        """Freie Tage der Teilzeit und der Elternzeit sind kein Feiertag, kein Fund."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 6, 1), date(2026, 6, 30), 0.0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.db.abschnitt_speichern(Abschnitt(date(2026, 7, 1), date(2026, 7, 31), 21.0, "teilzeit", "Mo,Di,Mi"))
        self.tag("2026-06-10", ho=60)
        self.tag("2026-07-09", ho=60)                                                 # Donnerstag, kein Arbeitstag der Teilzeit
        self.assertEqual(self.funde(), [])


class UrlaubUeberAnspruch(Grundlage):
    """Prüfung „urlaub-ueber-anspruch“: Jahr und angesparte Konten."""

    def urlaub(self, *isos):
        """Urlaubstage eintragen."""
        for iso in isos:
            self.tag(iso, art="urlaub")

    def test_genau_anspruch_kein_fund_einer_mehr_fund(self):
        """Genau der Anspruch ist kein Fund, ein Tag mehr einer, zwei Tage Mehrzahl."""
        self.db.jahr_setzen(2026, 2, [])
        self.urlaub("2026-03-02", "2026-03-03")
        self.assertEqual(self.funde(), [])
        self.urlaub("2026-03-04")
        self.assertEqual(self.funde(), [("urlaub-ueber-anspruch", "2026-03-04", "2026: 1 Urlaubstag mehr eingetragen als Anspruch und Übertrag.", "#/urlaub")])
        self.urlaub("2026-03-05")
        self.assertEqual([f[2] for f in self.funde()], ["2026: 2 Urlaubstage mehr eingetragen als Anspruch und Übertrag."])

    def test_jahreswechsel_mit_uebertrag(self):
        """Der Übertrag aus dem Vorjahr zählt zum Anspruch."""
        self.db.jahr_setzen(2026, 2, [])
        self.db.jahr_setzen(2027, 1, [])
        self.urlaub("2026-03-02")                                                     # Rest 1 Tag geht nach 2027: dort 1 + 1 = 2 Tage
        self.urlaub("2027-03-01", "2027-03-02")
        self.assertEqual(self.funde(), [])
        self.urlaub("2027-03-03")
        self.assertEqual([f[:3] for f in self.funde()], [("urlaub-ueber-anspruch", "2027-03-03", "2027: 1 Urlaubstag mehr eingetragen als Anspruch und Übertrag.")])

    def test_angespartes_konto(self):
        """Ein überzogenes angespartes Konto ist ein Fund."""
        self.db.konto_setzen(2024, 1)
        self.tag("2026-03-02", art="angespart", konto=2024)
        self.assertEqual(self.funde(), [])
        self.tag("2026-03-03", art="angespart", konto=2024)
        self.assertEqual(self.funde(), [("urlaub-ueber-anspruch", "2026-03-03", "Angesparter Urlaub aus 2024: 1 Tag mehr genommen als angespart.", "#/urlaub")])

    def test_konto_nur_einmal_gemeldet(self):
        """Ein überzogenes Konto steht einmal in der Liste, auch wenn mehrere Jahre Einträge haben."""
        self.db.konto_setzen(2024, 1)
        self.tag("2025-03-03", art="angespart", konto=2024)
        self.tag("2026-03-02", art="angespart", konto=2024)
        self.assertEqual([f[1] for f in self.funde()], ["2026-03-02"])


class Gesamt(Grundlage):
    """Ergebnis als Ganzes: leer, ändert nichts, Obergrenze, Schwere, Prüfdatensatz, Laufzeit."""

    def test_leere_datenbank(self):
        """Leere Datenbank: keine Funde, 0 Tage."""
        self.assertEqual(ep.pruefen(self.db), {"funde": [], "ignoriert": [], "tage": 0, "mehr": 0})

    def test_aendert_nichts(self):
        """Die Prüfung schreibt nichts (Stand der Datenbank gleich)."""
        self.tag("2026-05-01", ho=240, art="urlaub", kommen=600, gehen=480)
        vorher = self.db.gen
        self.assertEqual(len(ep.funde(self.db)), 3)
        self.assertEqual(self.db.gen, vorher)

    def test_hoechstens_500_funde_sortiert(self):
        """Höchstens 500 Funde, der Rest als Zahl; nach Datum sortiert."""
        start = date(2030, 1, 1)
        self.db.tage_setzen([(start + timedelta(days=i), 0, 0, "", "x", 0, "", 0, 480, -1, 0) for i in range(500, -1, -1)])
        r = ep.pruefen(self.db)
        self.assertEqual((len(r["funde"]), r["mehr"], r["tage"]), (500, 1, 501))
        self.assertEqual(r["funde"][0]["datum"], "2030-01-01")
        self.assertEqual([f["datum"] for f in r["funde"]], sorted(f["datum"] for f in r["funde"]))

    def test_schwere_je_art(self):
        """Fehler und Hinweise sind unterschieden."""
        self.tag("2026-05-01", ho=240, art="urlaub", kommen=600, gehen=480)
        self.assertEqual({f["id"]: f["schwere"] for f in ep.funde(self.db)},
                         {"gehen-vor-kommen": "fehler", "doppelt": "fehler", "zeit-an-feiertag": "hinweis"})

    def test_pruefdatensatz(self):
        """Von Hand: 06.01.2023 2:00 HO an Heilige Drei Könige, 01.01.2024 1:00 an Neujahr,
        03.10.2024 Urlaub am Tag der Dt. Einheit. Sonst nichts: 31.12.2023 2:00 Büro ist Silvester an einem Sonntag (Wochenendarbeit),
        Faschingsdienstag, Samstag/Sonntag, Teilzeit-Donnerstag und „Krank im Dienst“
        mit Zeit sind gewollt, alle Uhrzeiten möglich (Stempel 22:00 bis 01:00), Urlaub und Konten 2021/2023 im Rahmen (Rest 2023: 30 - 1 = 29; 2024: 30 + 29 - 5 = 54, der Urlaub am Feiertag zählt nicht; 2025: 30 + 10 von Hand - 1 = 39; Konto 2021: 4 - 3 = 1, Konto 2023: 2 - 1 = 1)."""
        pruefdaten.befuellen(self.db)
        self.assertEqual(self.funde(), [
            ("zeit-an-feiertag", "2023-01-06", "06.01.2023 (Heilige Drei Könige): 02:00 Stunden Arbeitszeit.", "#/tag/2023-01-06"),
            ("zeit-an-feiertag", "2024-01-01", "01.01.2024 (Neujahr): 01:00 Stunden Arbeitszeit.", "#/tag/2024-01-01"),
            ("zeit-an-feiertag", "2024-10-03", "03.10.2024 (Tag der Dt. Einheit): Erholungsurlaub zählt an freien Tagen nicht.", "#/tag/2024-10-03")])

    def test_zehn_jahre_unter_2_sekunden(self):
        """Zehn Jahre Einträge sind in unter 2 Sekunden geprüft."""
        zeilen, d = [], date(2017, 1, 1)
        while d.year < 2027:
            if d.weekday() < 5:
                art = "urlaub" if d.month == 8 and d.day <= 21 else ""
                zeilen.append((d, 0 if art else 240, 0 if art else 240, art, "", 0, "", 0, -1, -1, 0))
            d += timedelta(days=1)
        self.db.tage_setzen(zeilen)
        beginn = time.perf_counter()
        r = ep.pruefen(self.db)
        self.assertLess(time.perf_counter() - beginn, 2.0)
        self.assertEqual(r["tage"], len(zeilen))


if __name__ == "__main__":
    unittest.main()
