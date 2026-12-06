# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Rechenwerte des festen Prüfdatensatzes (app/pruefdaten.py, nur erfundene Tage). Die erwarteten Zahlen sind von Hand
nach den Zählregeln gerechnet, nicht aus der App abgelesen. Dieser Test läuft bei jeder Änderung mit und in jeder Fassung der App.

Herleitung (Minuten, Voreinstellungen: Bayern, 24.12./31.12. frei, Fasching 4 h, 40 h Mo–Fr = 480 je Tag, Grenze 80 %):

Januar 2023   HO 495 + 240 + 120 = 855 (14:15), Büro 480 + 240 = 720 (12:00), Ist 1575 (26:15), Quote 855/1575 = 54,29 %.
              HO-Tage: 02.01. und 06.01. (2); Büro-Tage: 03.01. und 04.01. (Tag mit beidem zählt als Büro) (2).
              Werktage 22, minus Heilige Drei Könige (Fr 06.01.) = 21 Soll-Tage; Soll ohne den Urlaubstag: 20 × 480 = 9600 (160:00).
              Noch möglich: 80 % von 1575 = 1260, minus 855 = 405 (06:45).
Februar 2023  HO 240 (Faschingsdienstag 21.02.), Büro 180 (Krank im Dienst), Ist der Quote 420 (07:00), Quote 240/420 = 57,14 %.
              Krank im Dienst füllt auf (R3, Regel 18.11.2026, 22:27): 15.02. Soll 480 − Büro 180 = 300 (05:00) aufgefüllt;
              Ist neben dem Soll 420 + 300 = 720 (12:00), vorher 07:00. Quote und Rest rechnen weiter nur mit HO + Büro.
              20 Soll-Tage; Soll ohne die zwei Kranktage: 17 × 480 + 240 (Fasching) = 8400 (140:00). Rest: 336 − 240 = 96 (01:36).
              Krank 2 (13. und 14.02.), davon 1 mit Attest; „Krank im Dienst“ (15.02.) zählt nicht als Krank. Eine Phase 13.–15.02.
März 2023     keine Arbeitszeit, Quote „–“. 23 Soll-Tage; Soll ohne Gleittag und 2 × angespart: 20 × 480 = 9600.
Mai 2023      Werktage 23, minus 01.05., Christi Himmelfahrt 18.05., eigener freier Tag 19.05., Pfingstmontag 29.05. = 19; 19 × 480 = 9120 (152:00).
Juni 2023     Elternzeit (0 h): kein Soll. Werktage 22, minus Fronleichnam 08.06. = 21 Elternzeit-Tage.
Juli 2023     Teilzeit 21 h an Mo, Di, Mi = 420 je Tag. 5 Montage + 4 Dienstage + 4 Mittwoche = 13 Soll-Tage, 13 × 420 = 5460 (91:00).
              HO 420 + 60 = 480, Büro 450, Ist 930, Quote 51,61 %. Rest: 744 − 480 = 264 (04:24).
Dezember 2023 Mo 4., 11., 18. (25. Feiertag), Di 5., 12., 19. (26. Feiertag), Mi 6., 13., 20., 27. = 10 Soll-Tage, 4200 (70:00).
              HO 420, Büro 120 (So 31.12.), Quote 420/540 = 77,78 %. Rest: 432 − 420 = 12.
Jahr 2023     HO 855 + 240 + 480 + 420 = 1995 (33:15), Büro 720 + 180 + 450 + 120 = 1470 (24:30), Quote 1995/3465 = 57,58 %.
              Ist 3465 + 300 aufgefüllt (15.02.) = 3765 (62:45), vorher 57:45.
Januar 2024   HO 60 (Neujahr), Büro 480, Quote 60/540 = 11,11 %. Werktage 23, minus Neujahr = 22 (06.01. ist Samstag), 10560 (176:00).
Februar 2024  Schaltjahr: 21 Soll-Tage; Fasching 13.02.: 20 × 480 + 240 = 9840 (164:00). HO 510, Quote 100 %, über der Grenze:
              80 % von 510 = 408, überschritten 102 (01:42).
März 2024     Werktage 21, minus Karfreitag 29.03. = 20; Soll ohne den Freizeitausgleich: 19 × 480 = 9120 (152:00).
Oktober 2024  Werktage 23, minus 03.10. = 22. Urlaub am Feiertag zählt nicht (0). Soll ohne 2 × angespart und Gleittag: 19 × 480 = 9120.
Jahr 2024     HO 60 + 510 + 600 = 1170 (19:30), Büro 480, Quote 1170/1650 = 70,91 %. Urlaub 5.
Januar 2025   HO 480 + 360 = 840, Büro 120, Quote 840/960 = 87,50 % (rot). 80 % von 960 = 768, überschritten 72 (01:12).
März 2025     Stempeluhr 10.03. 22:00 bis 11.03. 01:00: 180 Minuten (unter 6 Stunden, keine Pause), gebucht auf den Tag des Beginns.
Jahr 2025     HO 840 (14:00), Büro 120 + 180 = 300 (05:00), Quote 840/1140 = 73,68 %. Rest: 912 − 840 = 72 (01:12).

Urlaub        2023: 30 − 1 = 29 Rest. 2024: Übertrag automatisch 29, 30 + 29 − 5 = 54. 2025: Übertrag von Hand 10 (automatisch 54), 30 + 10 − 1 = 39.
Angespart     Konto 2021: 4 Tage, 3 genommen (2 in 2023, 1 in 2024), Rest 1; nutzbar bis 2024 (Herkunftsjahr plus 3), 2025 nicht mehr.
              Konto 2023: 2 Tage, 1 genommen, Rest 1. Nächstes Konto: 2021 (ältestes zuerst), ab 2025 das Konto 2023.
Gleittage     2023 und 2024 je 1 von 20.

Wochen (Ist / Soll / Saldo / Freizeitkonto der Woche)
KW 1/2023     Ist 495 + 480 + 480 = 1455 (Feiertagsarbeit zählt nicht), Soll 3 × 480 (Urlaub und Feiertag ohne Soll), Saldo +15, Freizeit +120.
KW 7/2023     Krank ohne Soll; 15.02. Ist 180 + 300 aufgefüllt = 480; Soll 3 × 480; Ist 08:00, Saldo 480 − 1440 = −960 (vorher 03:00 und −1260).
KW 8/2023     Fasching Ist 240, Soll 240; vier Tage ohne Eintrag: Soll 4 × 480; Saldo −1920.
KW 11/2023    Gleittag bleibt Soll-Tag: Soll 5 × 480, Ist 0, Saldo −2400.
KW 12/2023    angesparter Urlaub ohne Soll: Soll 3 × 480, Saldo −1440.
KW 27/2023    Teilzeit: Soll 3 × 420 = 1260, Ist 420 + 450 + 60 = 930, Saldo −330.
KW 52/2023    25. und 26.12. frei, Mi 27.12. Ist 420 = Soll; So 31.12.: Freizeit +120.
KW 1/2024     Jahreswechsel: Neujahr Freizeit +60; Di bis Fr Soll 4 × 480 = 1920, Ist 480, Saldo −1440.
KW 9/2024     Mo bis Do Soll 4 × 480, Fr Freizeitausgleich ohne Soll: Freizeit −480; Ist 510 (29.02.); Saldo −1410.
KW 41/2024    Soll Mi, Do, Fr = 1440 (Gleittag bleibt Soll, Tag nur mit Notiz zählt Soll), Ist 600, Saldo −840.

Konten        Gleitzeit: Start +10:00 (600). Am 08.01.2023: 600 + 15 = 615. Am 15.01.2023: 615 − 5 × 480 = −1785 (−29:45).
              Am 19.02.2023: −1785 − 4 × 2400 (KW 3 bis 6 leer) = −11385; KW 7: 13., 14. krank 0, 15. 480 − 480 = 0, 16., 17. je −480
              → −12345 (−205:45; ohne Auffüllung wären es −12645). Freizeitkonto weiter 120 (06.01.).
              Freizeit: Ende 2023: 120 + 120 = 240. Ende 2024: 240 + 60 − 480 = −180."""
import copy
import os
import random
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from kern import bericht
from daten import konfig
import pruefdaten
from kern import woche
from daten.db import Db
from kern.regeln import Abschnitt


class Rechenwerte(unittest.TestCase):
    """Prüft jeden von Hand gerechneten Wert des Prüfdatensatzes und den Selbsttest von pruefdaten.py."""
    @classmethod
    def setUpClass(cls):
        """Legt eine Datenbank mit dem Prüfdatensatz an, Dauern im Format hh:mm."""
        konfig.zuruecksetzen()
        konfig.setzen({"zeitformat": "hhmm"})                           # alle erwarteten Dauern sind hh:mm (rechenkern.md 0)
        cls.ordner = tempfile.TemporaryDirectory()
        cls.db = Db(os.path.join(cls.ordner.name, "pruef.db"))
        pruefdaten.befuellen(cls.db)

    @classmethod
    def tearDownClass(cls):
        """Entfernt den Temp-Ordner und setzt die Einstellungen zurück."""
        cls.ordner.cleanup()
        konfig.zuruecksetzen()

    def test_jeder_rechenwert(self):
        for name, rechnen, erwartet in pruefdaten.ERWARTET:
            with self.subTest(name):
                self.assertEqual(rechnen(self.db), erwartet)

    def test_selbsttest_ohne_abweichung(self):
        """Der Selbsttest der App (für Desktop, Android, Web-App) kommt zum selben Ergebnis und lässt die geltenden Regeln unberührt."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen({"ho_grenze": 60})
        self.assertEqual(pruefdaten.selbsttest(), [])
        self.assertEqual(konfig.CFG["ho_grenze"], 60)

    def test_selbsttest_behaelt_unbekannte_regeln(self):
        """Regeln eines neueren Geräts, die diese Version nicht kennt (konfig.UNBEKANNT), bleiben nach „App prüfen“ erhalten;
        sonst gingen sie beim nächsten Speichern auf allen Geräten verloren (Befund Codeprüfung Phase 2)."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.UNBEKANNT[konfig.BEGINN] = {"regel_einer_neueren_version": 7}
        vorher = copy.deepcopy(konfig.UNBEKANNT)
        self.assertEqual(pruefdaten.selbsttest(), [])
        self.assertEqual(konfig.UNBEKANNT, vorher)

    def test_selbsttest_mit_fremden_regeln_ohne_spur(self):
        """„App prüfen“ rechnet mit den Voreinstellungen, auch wenn die App ganz andere Regeln hat; deren Stand (auch der Zähler rev) bleibt gleich."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen({"bundesland": "NW", "wochenstunden": 30, "zeitformat": "dezimal", "module_aus": ["jahr"]})
        cfg, rev = dict(konfig.CFG), konfig.rev
        self.assertEqual(pruefdaten.selbsttest(), [])
        self.assertEqual((konfig.CFG, konfig.rev), (cfg, rev))

    def test_regelstand_nr_je_stand(self):
        """regelstand_nr ist der Zähler des geltenden Stands (wie konfig.rev): im eigenen Stand von „App prüfen“ ein anderer, danach wieder der alte;
        jede Regeländerung ergibt einen neuen (Schlüssel der Zwischenspeicher in feiertage, woche, bericht und server)."""
        self.addCleanup(konfig.zuruecksetzen)
        vorher = konfig.regelstand_nr()
        self.assertEqual(vorher, konfig.rev)
        with konfig.eigener_stand():
            self.assertNotEqual(konfig.regelstand_nr(), vorher)
            self.assertEqual(konfig.regelstand_nr(), konfig.rev)
        self.assertEqual(konfig.regelstand_nr(), vorher)
        konfig.setzen({"wochenstunden": 30})
        self.assertNotEqual(konfig.regelstand_nr(), vorher)

    def test_selbsttest_aendert_parallele_rechnung_nicht(self):
        """Während „App prüfen“ in einem Thread rechnet, sieht ein anderer Thread die Regeln der App (Feiertage, Wochenstunden), nicht die Voreinstellungen;
        die zwischengespeicherten Feiertage beider Regelstände mischen sich nicht (Befund Codeprüfung Phase 2: vorher tauschte der Selbsttest die Regeln prozessweit)."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen({"bundesland": "NW", "wochenstunden": 30})
        from kern import feiertage
        vorher = feiertage.feiertage(2025)
        mitten, weiter, ergebnis = threading.Event(), threading.Event(), {}
        befuellen_b = pruefdaten.befuellen_b

        def angehalten(db):
            """Datensatz B schreiben, dann warten, bis der Test im anderen Thread gerechnet hat."""
            befuellen_b(db)
            mitten.set()
            weiter.wait(10)
        with mock.patch.object(pruefdaten, "befuellen_b", angehalten):
            lauf = threading.Thread(target=lambda: ergebnis.update(funde=pruefdaten.selbsttest()))
            lauf.start()
            self.assertTrue(mitten.wait(30))
            waehrend = (feiertage.feiertage(2025), konfig.CFG["wochenstunden"], konfig.fuer(date(2025, 6, 2))["bundesland"])
            weiter.set()
            lauf.join(30)
        self.assertEqual(waehrend, (vorher, 30, "NW"))
        self.assertEqual(ergebnis["funde"], [])
        self.assertEqual(feiertage.feiertage(2025), vorher)

    def test_abweichung_wird_gemeldet(self):
        """Eine geänderte Zählregel fällt auf: mit einer Grenze von 50 % stimmen die Werte nicht mehr."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.setzen({"ho_grenze": 50})
        self.assertTrue(pruefdaten.abweichungen(self.db))

    def test_selbsttest_schreibt_ohne_fsync(self):
        """„App prüfen“ rechnet in Wegwerf-Datenbanken ohne fsync und Journal-Datei je Commit (Messung 22.11.2026: 116 Commits, die Hälfte der Zeit).
        befuellen selbst bleibt gleich: Die Zahl der Schreibzugriffe (db.gen) steht im Golden Master (test_altstand)."""
        gesehen = []

        def pragmas(db, erwartet=None):
            """Liest beim Rechnen, wie die Wegwerf-Datenbank schreibt (danach ist sie gelöscht)."""
            with db._c() as c:
                gesehen.append((c.execute("PRAGMA synchronous").fetchone()[0], c.execute("PRAGMA journal_mode").fetchone()[0]))
            return []
        with mock.patch.object(pruefdaten, "abweichungen", side_effect=pragmas):
            pruefdaten.selbsttest()
        self.assertEqual(gesehen, [(0, "memory")] * 2)

    def test_nur_erfundene_daten(self):
        """Der Datensatz enthält keine Notizen außer dem einen Platzhalter und nur Tage 2023 bis 2025."""
        self.assertEqual({t[4] for t in pruefdaten.TAGE}, {"", "nur eine Notiz"})
        self.assertEqual({t[0][:4] for t in pruefdaten.TAGE}, {"2023", "2024", "2025"})


class RechenwerteB(unittest.TestCase):
    """Datensatz B (app/pruefdaten.py, R6 „Erfassung gültig ab“, R3, R4, R5; rechenkern.md 10), von Hand gerechnet:

    Startwerte    ab Mo 16.06.2025; Stand bis 15.06.: HO 18000 (300:00), Büro 14400 (240:00), Urlaub 12, Gleittage 3, Krank 4, Kind krank 0,
                  Gleitzeit 750 (+12:30), Freizeit 0. Gelten nur 2025. Tage davor (12.06. HO 240, 13.06. Urlaub) zählen nirgends.
    Abschnitte    A1 01.09.–31.12. Teilzeit je Tag Mo 480, Di 360, Mi 240 (Do/Fr kein Arbeitstag); A2 01.10.–31.10. 30 h ohne Tage
                  (Weg 1: Tage der Regeln Mo–Fr, 1800 / 5 = 360 je Tag), späterer Beginn gilt im Oktober.
    Mai 2025      endet vor ab: alles 0, Quote „–“, kein Soll-Tag, vor_beginn True.
    Juni 2025     Soll-Tage ab 16.06.: 16., 17., 18., 20. (19. Fronleichnam), 23.–27., 30. = 10. Soll ohne Kind krank (23.) und Sonderurlaub (24.):
                  8 × 480 = 3840 (64:00). HO 480 + 510 + 240 + 480 + 480 = 2190 (36:30), Büro 480 + 240 + 120 + 480 = 1320 (22:00),
                  Quote-Basis 3510, aufgefüllt 25.06.: 480 − 120 = 360 (06:00), Ist 3870 (64:30). Quote 2190/3510 = 62,39 %.
                  HO-Tage 16., 17., 26., 30. (4); Büro-Tage 18., 20., 25., 27. (4). Rest 3510 × 80 // 100 = 2808 − 2190 = 618 (10:18).
    Sept. 2025    A1: Mo 1., 8., 15., 22., 29. (5 × 480), Di 2., 9., 16., 23., 30. (5 × 360), Mi 3., 10., 17., 24. (4 × 240) = 14 Soll-Tage,
                  2400 + 1800 + 960 = 5160 (86:00). HO 500 + 60 = 560 (09:20), Büro 360 (06:00), aufgefüllt 03.09.: 240 − 60 = 180 (03:00),
                  Ist 920 + 180 = 1100 (18:20). Quote 560/920 = 60,87 %. Rest 736 − 560 = 176 (02:56). Kind krank Do 04.09. zählt nicht.
    Okt. 2025     A2: 23 Werktage − 03.10. = 22 Soll-Tage × 360 = 7920 (132:00); HO 06.10. 360 (06:00).
    Nov. 2025     A1: je 4 Montage, Dienstage, Mittwoche = 12; 4 × (480 + 360 + 240) = 4320 (72:00). HO 480, Büro 120,
                  Quote 480/600 = 80,00 % genau auf der Grenze: nicht rot; Rest 480 − 480 = 0.
    Jahr 2025     HO 18000 + 2190 + 560 + 360 + 480 = 21590 (359:50), Büro 14400 + 1320 + 360 + 120 = 16200 (270:00), Quote-Basis 37790,
                  aufgefüllt 360 + 180 = 540 (09:00), Ist 38330 (638:50). Quote 21590/37790 = 57,13 %. HO-Tage 8, Büro-Tage 6 (nur erfasste Tage).
                  Urlaub 12 + 0, Gleittage 3, Krank 4 + 0 (Do 11.09. kein Arbeitstag), Krank im Dienst 2, Sonderurlaub 1, Kind krank 0 + 1.
                  Rest 37790 × 80 // 100 = 30232 − 21590 = 8642 (144:02).
    Urlaub 2025   Startjahr: Übertrag automatisch 0, genommen 12 (Startwert), Rest 30 − 12 = 18; Gleittage-Rest 20 − 3 = 17;
                  Kind krank 1 von 15 (§ 45 Abs. 2a SGB V, N5), Rest 15 − 1 = 14; Sonderurlaub 1. Übertrag 2026 automatisch 30 + 0 − 12 = 18.
    Krank 2025    Kranktage 4 (nur Startwert), mit Attest 0, ohne Attest 0 (der Startwert zählt dort nicht, er hat keine Tage), im Dienst 2.
                  Phasen (neueste zuerst): 11.09. ohne gezählten Tag „frei“, 03.09. und 25.06. je „dienst“ (dazwischen Arbeitstage).
    Wochen        KW 25: Ist 480 + 510 + 480 + 480 = 1950 (32:30), Soll 4 × 480 = 1920, Saldo +30.
                  KW 26: 23. und 24. ohne Soll, 25. 120 + 360 = 480, 26., 27. je 480: Ist = Soll = 1440 (24:00), Saldo 0.
                  KW 36: Ist 500 + 360 + 240 = 1100 (18:20), Soll 480 + 360 + 240 = 1080 (18:00), Saldo +20.
    Konten        Gleitzeit am 15.06. (vor ab): Startwert 750 (+12:30); ohne ab wären es 510 (12.06. HO 240 gegen Soll 480).
                  Am 29.06.: 750 + 30 (KW 25) + 0 (KW 26) = 780 (+13:00). Freizeitkonto 0."""

    @classmethod
    def setUpClass(cls):
        """Legt eine Datenbank mit dem zweiten Prüfdatensatz (befuellen_b) an, Dauern im Format hh:mm."""
        konfig.zuruecksetzen()
        konfig.setzen({"zeitformat": "hhmm"})                           # alle erwarteten Dauern sind hh:mm (rechenkern.md 0)
        cls.ordner = tempfile.TemporaryDirectory()
        cls.db = Db(os.path.join(cls.ordner.name, "pruef_b.db"))
        pruefdaten.befuellen_b(cls.db)

    @classmethod
    def tearDownClass(cls):
        """Entfernt den Temp-Ordner und setzt die Einstellungen zurück."""
        cls.ordner.cleanup()
        konfig.zuruecksetzen()

    def test_jeder_rechenwert(self):
        for name, rechnen, erwartet in pruefdaten.ERWARTET_B:
            with self.subTest(name):
                self.assertEqual(rechnen(self.db), erwartet)

    def test_anzahl_a_und_b(self):
        """37 alte Werte + 2 neue in A (aufgefüllt, Konten) + 15 in B = 54 (rechenkern.md 10)."""
        self.assertEqual((len(pruefdaten.ERWARTET), len(pruefdaten.ERWARTET_B), pruefdaten.anzahl()), (39, 15, 54))

    def test_selbsttest_meldet_abweichung_in_b(self):
        """Der Selbsttest rechnet auch B: eine falsche Erwartung in B fällt auf, A bleibt ohne Befund."""
        self.addCleanup(setattr, pruefdaten, "ERWARTET_B", pruefdaten.ERWARTET_B)
        name, rechnen, _ = pruefdaten.ERWARTET_B[-1]
        pruefdaten.ERWARTET_B = pruefdaten.ERWARTET_B[:-1] + [(name, rechnen, [0, "+00:00", 0])]
        self.assertEqual([f[0] for f in pruefdaten.selbsttest()], [name])

    def test_nur_erfundene_daten_2025(self):
        """B enthält nur erfundene Tage in 2025 (Notizen schreibt befuellen_b keine)."""
        self.assertEqual({t[0][:4] for t in pruefdaten.TAGE_B}, {"2025"})


class FassungenNennenAnzahl(unittest.TestCase):
    """Handy und Web-App ohne Server melden dieselbe Zahl wie der Selbsttest (pruefdaten.anzahl(), A und B), nicht nur A."""

    MOBIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mobil")
    FASSUNGEN = {"android": ("android", "app", "src", "main", "python", "handy_start.py"), "web": ("web", "web_start.py")}

    def laden(self, name, teile):
        """Lädt den Startcode einer Fassung als eigenes Modul, ohne ihn zu starten."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(f"{name}_rechenzahl", os.path.join(self.MOBIL, *teile))
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        return modul

    def test_selbsttest_jeder_fassung(self):
        erwartet = f"{pruefdaten.anzahl()} Rechenwerte, 0 Abweichungen, AES-256-GCM in Ordnung"
        for name, teile in self.FASSUNGEN.items():
            with self.subTest(name):
                self.assertEqual(self.laden(name, teile).selbsttest(), erwartet)


class MerkerGleichNeuRechnen(unittest.TestCase):
    """Gemerkte Zwischenstände (Gleitzeit- und Freizeitkonto, Urlaubs-Übertrag) folgen jeder Änderung: Nach jedem Schreibzugriff
    liefert die laufende Datenbank dieselben Werte wie eine frisch geöffnete, die alles von vorn rechnet."""
    STICHTAGE = [date(2022, 12, 31), date(2023, 1, 8), date(2023, 7, 9), date(2024, 2, 29), date(2024, 12, 31), date(2025, 6, 30), date(2026, 1, 4)]

    @staticmethod
    def werte(db):
        """Liefert Gleitzeit- und Freizeitkonto an den Stichtagen und den Urlaubsstand 2021 bis 2027."""
        return ([woche.konto(db, d) for d in MerkerGleichNeuRechnen.STICHTAGE], [woche.freizeit_konto(db, d) for d in MerkerGleichNeuRechnen.STICHTAGE],
                [(u["uebertrag"], u["uebertrag_auto"], u["uebertrag_hand"], u["rest"]) for u in (bericht.urlaub_stand(db, j) for j in range(2021, 2028))])

    def test_zufaellige_aenderungen(self):
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()
        zufall = random.Random(20261115)
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "merker.db")
            db = Db(pfad)
            pruefdaten.befuellen(db)
            self.werte(db)                                              # Merker füllen
            abschnitte = []
            for schritt in range(120):
                tag = date(2022, 6, 1) + timedelta(days=zufall.randrange(1500))
                wahl = zufall.randrange(13)
                if wahl < 5:
                    db.tag_setzen(tag, zufall.choice([0, 0, 240, 480, 600]), zufall.choice([0, 0, 300, 480]), zufall.choice(["", "", "urlaub", "gleittag", "krank", "freizeit"]), "")
                elif wahl == 5:
                    db.tag_setzen(tag, 0, 0, "", "")                    # löschen (auch den ersten Tag)
                elif wahl == 6:
                    db.tage_setzen([(tag + timedelta(days=n), 60 * n, 0, "", "", 0) for n in range(4)])
                elif wahl == 7:
                    db.jahr_setzen(tag.year, zufall.choice([24, 30, 32]), [tag] if zufall.random() < 0.5 else [])
                elif wahl == 8:
                    db.uebertrag_setzen(tag.year, zufall.choice([None, 0, 7.5, 12]))
                elif wahl == 9:
                    if abschnitte and zufall.random() < 0.5:
                        db.abschnitt_loeschen(abschnitte.pop())
                    else:
                        abschnitte.append(db.abschnitt_speichern(Abschnitt(tag, tag + timedelta(days=60), zufall.choice([0.0, 20.0, 30.0]), "elternteilzeit", "Mo,Di,Mi,Do")))
                elif wahl == 10:
                    db.stempel_setzen("ho", datetime(2026, 1, 5, 8, 0))
                    db.meta_setzen("gleitzeit_start_min", zufall.randrange(-600, 600))
                elif wahl == 11:                                         # Startwerte setzen, verschieben oder löschen (R6)
                    db.startwerte_setzen(None if zufall.random() < 0.3 else {**{f: 0 for f in konfig.STARTWERTE_NAMEN}, "ab": tag.isoformat(),
                                                                            "gleitzeit_min": zufall.randrange(-600, 600)}, sichern=False)
                else:
                    konfig.setzen({"bundesland": zufall.choice(["BY", "BE", "NW"]), "fasching_std": zufall.choice([4.0, None])})
                self.assertEqual(self.werte(db), self.werte(Db(pfad)), f"Schritt {schritt}, Art {wahl}, Tag {tag}")


class SpeichernWaehrendDesRechnens(unittest.TestCase):
    """Prüft, dass der Merker nicht auf altem Stand bleibt, wenn während des Rechnens gespeichert wird."""
    def test_merker_bleibt_nicht_auf_altem_stand(self):
        """Speichert jemand (zweiter Tab, Synchronisierung im Hintergrund), während die laufende Summe gerechnet wird, darf der Merker danach nicht
        mit den alten Tagen als aktuell gelten."""
        self.addCleanup(konfig.zuruecksetzen)
        with tempfile.TemporaryDirectory() as ordner:
            db = Db(os.path.join(ordner, "pruef.db"))
            pruefdaten.befuellen(db)
            bis = date(2025, 12, 31)
            woche._summe(db, bis, woche.saldo_tag)
            db.tag_setzen(date(2024, 3, 5), 600, 0, "", "")
            lesen = db.tage_alle

            def lesen_und_dazwischen_speichern():
                """Liest die Tage und speichert genau dazwischen einen anderen Tag, wie ein paralleler Schreibzugriff."""
                tage = lesen()
                db.tage_alle = lesen
                db.tag_setzen(date(2024, 3, 6), 600, 0, "", "")             # der andere Schreibzugriff, genau zwischen Lesen und Merken
                return tage
            db.tage_alle = lesen_und_dazwischen_speichern
            woche._summe(db, bis, woche.saldo_tag)
            self.assertEqual(woche._summe(db, bis, woche.saldo_tag), woche._summe(Db(db.pfad), bis, woche.saldo_tag))


if __name__ == "__main__":
    unittest.main()
