# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Einzelne Einträge eines Tages (Wunsch vom 23.11.2026): Zweimal Kommen und Gehen an einem Tag stehen auf der Seite Tag einzeln
(Ort, von–bis, Dauer, eigene Pause), und Tag, Woche und Monat geben die Lücke dazwischen nicht mehr als „Pause“ aus.

Der Tag selbst speichert weiter nur Kommen (frühestes), Gehen (spätestes) und die Pause samt Lücke; die Rechnung bleibt unverändert.
Die Stempeluhr merkt sich die Einträge nur auf diesem Gerät; GET /woche und /monat liefern sie, solange sie zum gespeicherten Tag passen."""
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from kern import bericht  # noqa: E402
from kern.zeit import fmt_hhmm  # noqa: E402
from tests.vorlage import SERVER_TAKT, frisch  # noqa: E402
from routen.routen_zeiten import tag_speichern  # noqa: E402
from webtext import block, lesen, tagformular  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
TAG = date(2030, 3, 5)                       # ein Dienstag, KW 10
KW = (2030, 10)


def stempeln(db, art: str, von: datetime, bis: datetime) -> None:
    """Kommen um „von“, Gehen um „bis“ mit der Stempeluhr (Pause nach Regel)."""
    stempel.start(db, art, von)
    stempel.stop(db, bis)


def tag_aus(antwort: dict, d: date = TAG) -> dict:
    """Die Tageszeile zu d aus einer Antwort von /woche oder /monat."""
    return next(z for z in antwort["tage"] if z["datum"] == d.isoformat())


def woche(db) -> dict:
    """Woche der Testwoche mit den Einträgen wie für Monat, Nachweis und Exporte (ab zwei Einträgen)."""
    return stempel.mit_eintraegen(db, bericht.woche(db, *KW), "hhmm")


def seite_tag(db) -> dict:
    """GET /woche der Testwoche, wie die Route sie für die Seite Tag liefert (jeder Eintrag für sich, auch einer und Stunden ohne Uhrzeit)."""
    return stempel.mit_eintraegen(db, bericht.woche(db, *KW), "hhmm", seite_tag=True)


class EinzelneEintraege(unittest.TestCase):
    """Was GET /woche zu den Einträgen eines Tages liefert."""

    def setUp(self):
        """Legt eine frische Datenbank an und erlaubt Stempeln über Mitternacht ohne Regelarbeitszeit."""
        self.db = frisch()
        # über Mitternacht nur mit der Regel (ab Werk aus, Entscheidung des Entwicklers vom 24.11.2026); Nachtarbeit ohne Regelarbeitszeit (sonst Kappzeit nach 20:00)
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})
        self.addCleanup(konfig.zuruecksetzen)

    def test_zwei_eintraege_wie_im_bild(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 6, 3), datetime(2030, 3, 5, 12, 13))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 17, 36), datetime(2030, 3, 5, 18, 37))
        z = tag_aus(woche(self.db))
        self.assertEqual((z["kommen"], z["gehen"]), ("06:03", "18:37"))                 # der Tag bleibt, wie er gespeichert ist
        self.assertEqual(z["eintraege"], [
            {"art": "ho", "kommen": "06:03", "gehen": "12:13", "dauer": "06:10", "pause": "", "hand": ""},
            {"art": "ho", "kommen": "17:36", "gehen": "18:37", "dauer": "01:01", "pause": "", "hand": ""}])
        self.assertEqual(z["eintraege_pause"], "")                                      # die Lücke 12:13–17:36 deckt die Pflichtpause (Pausenregel, 25.11.2026)

    def test_ohne_echte_pause_leer(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        z = tag_aus(woche(self.db))
        self.assertEqual(len(z["eintraege"]), 2)
        self.assertEqual(z["eintraege_pause"], "")
        self.assertEqual(z["pause"], "01:00")                                            # das gespeicherte Feld bleibt (Formular, Nachweis)

    def test_ein_eintrag_wie_bisher(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 7, 30), datetime(2030, 3, 5, 16, 0))
        z = tag_aus(woche(self.db))
        self.assertNotIn("eintraege", z)
        self.assertNotIn("eintraege_pause", z)
        self.assertEqual(z["pause"], "00:30")

    def test_gemischt_ho_und_buero(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 7, 30), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "dst", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 16, 0))
        z = tag_aus(woche(self.db))
        self.assertEqual([(e["art"], e["kommen"], e["gehen"], e["dauer"]) for e in z["eintraege"]],
                         [("ho", "07:30", "12:00", "04:30"), ("dst", "13:00", "16:00", "03:00")])

    def test_eintrag_ueber_mitternacht(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "dst", datetime(2030, 3, 5, 22, 0), datetime(2030, 3, 6, 1, 0))
        z = tag_aus(woche(self.db))
        self.assertEqual(z["eintraege"][1], {"art": "dst", "kommen": "22:00", "gehen": "25:00", "dauer": "03:00", "pause": "", "hand": ""})   # wie Gehen des Tages: 25:00 = 1 Uhr am Folgetag
        self.assertNotIn("eintraege", tag_aus(woche(self.db), date(2030, 3, 6)))       # gebucht auf den Tag des Beginns

    def test_ueber_mitternacht_mit_langer_luecke(self):
        # Lücke 12:00 bis 22:30 ist als Pause zu lang, der Tag bleibt ohne Uhrzeit; die Einträge stimmen trotzdem mit den Minuten je Ort
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 22, 30), datetime(2030, 3, 6, 0, 40))
        z = tag_aus(woche(self.db))
        self.assertEqual(z["kommen"], "")
        self.assertEqual([(e["kommen"], e["gehen"], e["dauer"]) for e in z["eintraege"]], [("08:00", "12:00", "04:00"), ("22:30", "24:40", "02:10")])

    def test_ohne_uhrzeit_von_hand_dann_stempel_einzeln(self):
        # Meldung vom 25.11.2026: Stunden ohne Uhrzeit, danach zweimal Start/Stopp. Die Stunden ohne Uhrzeit sind ein eigener Eintrag, die Stempel bleiben einzeln
        self.db.tag_setzen(TAG, 120, 0, "", "")
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "dst", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 14, 0))
        z = tag_aus(woche(self.db))
        self.assertEqual((z["ho"], z["dst"], z["kommen"]), ("06:00", "01:00", ""))                  # Summen wie bisher, der Tag ohne Uhrzeit
        self.assertEqual([(e["art"], e["kommen"], e["gehen"], e["dauer"], e["pause"]) for e in z["eintraege"]],
                         [("ho", "", "", "02:00", ""), ("ho", "08:00", "12:00", "04:00", ""), ("dst", "13:00", "14:00", "01:00", "")])
        self.assertEqual(z["eintraege_summe"], "07:00")

    def test_ohne_uhrzeit_rueckgaengig_ueber_die_route(self):
        # Start/Stopp über die Wege der Route (POST /api/stempel) und Rückgängig wie die Leiste: der zurückgenommene Eintrag fällt weg
        from daten import rueckgaengig
        from routen.routen_zeiten import ausbuchen, einbuchen
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "ho": "02:00", "dst": ""})
        einbuchen(self.db, {"aktion": "start", "art": "ho"}, datetime(2030, 3, 5, 8, 0))
        r = ausbuchen(self.db, {"aktion": "stop"}, datetime(2030, 3, 5, 12, 0))
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        stempel.verwerfen(self.db, datetime(2030, 3, 5, 12, 30))                         # Rückgängig startet die Uhr wieder; die Person verwirft sie
        einbuchen(self.db, {"aktion": "start", "art": "ho"}, datetime(2030, 3, 5, 13, 0))
        ausbuchen(self.db, {"aktion": "stop"}, datetime(2030, 3, 5, 14, 0))
        z = tag_aus(woche(self.db))
        self.assertEqual(z["ho"], "03:00")
        self.assertEqual([(e["kommen"], e["dauer"]) for e in z["eintraege"]], [("", "02:00"), ("13:00", "01:00")])

    def test_rueckgaengig_nach_gehen_behaelt_die_eintraege(self):
        # Der dritte Eintrag zieht die Pflichtpause an sich und ändert die Minuten der früheren: Rückgängig muss auch die alte Liste zurückholen
        from daten import rueckgaengig
        from routen.routen_zeiten import ausbuchen, einbuchen
        schluessel = stempel.EINTRAEGE_META.format(TAG.isoformat())
        for art, kommen, gehen in (("ho", (8, 0), (12, 0)), ("ho", (12, 10), (15, 0)), ("dst", (15, 10), (17, 30))):
            einbuchen(self.db, {"aktion": "start", "art": art}, datetime(2030, 3, 5, *kommen))
            vorher = self.db.meta_lesen(schluessel)
            r = ausbuchen(self.db, {"aktion": "stop"}, datetime(2030, 3, 5, *gehen))
            gebucht = tag_aus(woche(self.db))
            rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
            self.assertEqual(self.db.meta_lesen(schluessel), vorher)
            ausbuchen(self.db, {"aktion": "stop"}, datetime(2030, 3, 5, *gehen))
            self.assertEqual(tag_aus(woche(self.db)), gebucht)
        self.assertEqual((gebucht["ho"], gebucht["dst"]), ("06:50", "02:10"))
        self.assertEqual([(e["kommen"], e["gehen"]) for e in gebucht["eintraege"]], [("08:00", "12:00"), ("12:10", "15:00"), ("15:10", "17:30")])

    def test_rueckgaengig_nach_gehen_ueber_mitternacht_behaelt_die_eintraege(self):
        # Gebucht wird auf den Tag des Beginns: dessen Liste kommt zurück, nicht die des Tages, an dem „Gehen“ kam
        from daten import rueckgaengig
        from routen.routen_zeiten import ausbuchen, einbuchen
        schluessel = stempel.EINTRAEGE_META.format(TAG.isoformat())
        stempeln(self.db, "ho", datetime(2030, 3, 5, 14, 0), datetime(2030, 3, 5, 18, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 18, 10), datetime(2030, 3, 5, 21, 0))
        vorher = self.db.meta_lesen(schluessel)
        einbuchen(self.db, {"aktion": "start", "art": "dst"}, datetime(2030, 3, 5, 21, 10))
        r = ausbuchen(self.db, {"aktion": "stop"}, datetime(2030, 3, 6, 0, 20))
        self.assertNotEqual(self.db.meta_lesen(schluessel), vorher)
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(self.db.meta_lesen(schluessel), vorher)
        self.assertEqual(len(tag_aus(woche(self.db))["eintraege"]), 2)

    def test_von_hand_ohne_uhrzeit_mit_gleichen_minuten_keine_eintraege(self):
        # Tag ohne Uhrzeit (lange Lücke) von Hand neu gespeichert, gleiche Minuten: die gemerkte Liste beschreibt ihn nicht mehr
        from routen.routen_zeiten import tag_speichern
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 22, 30), datetime(2030, 3, 6, 0, 40))
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "ho": "06:10", "dst": ""})
        self.assertNotIn("eintraege", tag_aus(woche(self.db)))

    def test_geloescht_und_von_hand_neu_keine_eintraege(self):
        from routen.routen_zeiten import tag_speichern
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 22, 30), datetime(2030, 3, 6, 0, 40))
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "ho": "", "dst": ""})
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "ho": "06:10", "dst": ""})
        self.assertNotIn("eintraege", tag_aus(woche(self.db)))

    def test_drei_eintraege(self):
        for von, bis in ((8, 10), (11, 12), (14, 15)):
            stempeln(self.db, "ho", datetime(2030, 3, 5, von, 0), datetime(2030, 3, 5, bis, 0))
        self.assertEqual(len(tag_aus(woche(self.db))["eintraege"]), 3)

    def test_mit_laufender_uhr_bleiben_die_fertigen_eintraege(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        stempel.start(self.db, "dst", datetime(2030, 3, 5, 17, 0))                     # die laufende Zeit zeigt die Seite selbst („läuft“)
        self.assertEqual(len(tag_aus(woche(self.db))["eintraege"]), 2)

    def test_von_hand_geaendert_wieder_eine_zeile(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        self.db.tag_setzen(TAG, 300, 0, "", "", kommen=480, gehen=840, pause=60)        # passt nicht mehr zu den Einträgen
        self.assertNotIn("eintraege", tag_aus(woche(self.db)))

    def test_nach_rueckgaengig_des_letzten_gehens(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 10, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 11, 0), datetime(2030, 3, 5, 12, 0))
        self.db.tag_setzen(TAG, 120, 0, "", "", kommen=480, gehen=600, pause=0)         # Stand vor dem zweiten Gehen (wie Rückgängig)
        self.assertNotIn("eintraege", tag_aus(woche(self.db)))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 14, 0))
        self.assertEqual([e["kommen"] for e in tag_aus(woche(self.db))["eintraege"]], ["08:00", "13:00"])   # der zurückgenommene Eintrag fällt weg

    def test_alter_tag_ohne_gemerkte_eintraege(self):
        self.db.tag_setzen(TAG, 431, 0, "", "", kommen=363, gehen=1117, pause=323)    # gebucht vor dieser Fassung: nicht mehr zu trennen
        z = tag_aus(woche(self.db))
        self.assertNotIn("eintraege", z)
        self.assertEqual(z["pause"], "05:23")

    def test_kaputte_oder_fremde_werte_ohne_fehler(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        schluessel = stempel.EINTRAEGE_META.format(TAG.isoformat())
        for roh in ("{kaputt", "null", '"text"', "[1, 2]", '[["ho", 480, 720, 0, 240], ["x", 780, 900, 0, 120]]',
                    '[["ho", 480, 720, 0, 240], ["ho", 780, 900, 0, true]]', '[["ho", "8", 720, 0, 240], ["ho", 780, 900, 0, 120]]',
                    '[["ho", 480, 720, -5, 240], ["ho", 780, 900, 0, 120]]', json.dumps([["ho", 480, 720, 0, 240]] * 500), "[[" * 5000 + "]]" * 5000):
            with self.subTest(roh=roh[:40]):
                self.db.meta_setzen(schluessel, roh)
                self.assertNotIn("eintraege", tag_aus(woche(self.db)))

    def test_sicherung_bleibt_lesbar(self):
        from daten.db import pruefe_sicherung
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        pfad = os.path.join(tempfile.mkdtemp(), "s.db")
        with open(pfad, "wb") as f:
            f.write(self.db.sicherung_bytes())
        pruefe_sicherung(pfad)                                                           # wirft bei einer fremden oder ungültigen Einstellung

    def test_in_der_synchronisierung(self):
        # seit 25.11.2026: die Einträge wandern mit, sonst zeigte ein anderes Gerät den Tag zusammengefasst
        from daten.db import SYNC_META
        self.assertIsNotNone(SYNC_META.fullmatch(stempel.EINTRAEGE_META.format(TAG.isoformat())))

    def test_von_hand_mit_uhrzeit_dann_stempel_einzeln(self):
        # Ursache der Meldung vom 25.11.2026: ein von Hand gespeichertes Kommen–Gehen hatte keine gemerkte Liste, das nächste „Gehen“ verschmolz beide
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "08:00", "gehen": "12:00", "ort": "ho"})
        stempeln(self.db, "dst", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        z = tag_aus(woche(self.db))
        self.assertEqual((z["ho"], z["dst"], z["kommen"], z["gehen"], z["pause"]), ("04:00", "02:00", "08:00", "15:00", "01:00"))   # Summen wie bisher
        self.assertEqual([(e["art"], e["kommen"], e["gehen"], e["dauer"]) for e in z["eintraege"]],
                         [("ho", "08:00", "12:00", "04:00"), ("dst", "13:00", "15:00", "02:00")])

    def test_von_hand_mit_regelpause_dann_stempel(self):
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "07:00", "gehen": "15:00", "ort": "ho"})      # 8 Stunden, 30 Minuten nach Regel
        stempeln(self.db, "ho", datetime(2030, 3, 5, 16, 0), datetime(2030, 3, 5, 17, 0))
        z = tag_aus(woche(self.db))
        # Fehler der App behoben 02.12.2026 (vorher 08:30): die Pflichtpause des Formulars ist keine Pause von Hand, die Lücke 15:00–16:00 deckt sie
        self.assertEqual(z["ho"], "09:00")
        self.assertEqual(z["eintraege"], [{"art": "ho", "kommen": "07:00", "gehen": "15:00", "dauer": "08:00", "pause": "", "hand": ""},
                                          {"art": "ho", "kommen": "16:00", "gehen": "17:00", "dauer": "01:00", "pause": "", "hand": ""}])

    def test_von_hand_dann_stempel_ueber_mitternacht(self):
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "08:00", "gehen": "12:00", "ort": "ho"})
        stempeln(self.db, "ho", datetime(2030, 3, 5, 22, 0), datetime(2030, 3, 6, 1, 0))
        self.assertEqual([(e["kommen"], e["gehen"]) for e in tag_aus(woche(self.db))["eintraege"]], [("08:00", "12:00"), ("22:00", "25:00")])

    def test_beides_ohne_liste_behaelt_die_uhrzeit(self):
        # Homeoffice und Büro in einem Kommen–Gehen lassen sich nicht in Einträge mit Uhrzeit trennen: „Gehen“ danach führt sie je Ort als Stunden
        # ohne Uhrzeit (Tagesrechnung über alle Einträge, seit 25.11.2026); Minuten und Kommen–Gehen des Tages bleiben (Fehler vom 26.11.2026:
        # vorher fiel die Uhrzeit weg), die Pause ist die Lücke bis zum neuen Eintrag
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "08:00", "gehen": "12:00", "ort": "beides", "ho": "02:00"})
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 14, 0))
        z = tag_aus(woche(self.db))
        self.assertEqual((z["ho"], z["dst"], z["kommen"], z["gehen"], z["pause"]), ("03:00", "02:00", "08:00", "14:00", "01:00"))
        self.assertEqual([(e["art"], e["kommen"], e["dauer"]) for e in z["eintraege"]], [("ho", "", "02:00"), ("dst", "", "02:00"), ("ho", "13:00", "01:00")])
        stempeln(self.db, "dst", datetime(2030, 3, 5, 15, 0), datetime(2030, 3, 5, 16, 0))   # die Einträge bleiben gültig, das nächste „Gehen“ hängt an
        z = tag_aus(woche(self.db))
        self.assertEqual((z["ho"], z["dst"], z["kommen"], z["gehen"], z["pause"]), ("03:00", "03:00", "08:00", "16:00", "02:00"))
        self.assertEqual(len(z["eintraege"]), 4)

    def test_beides_danach_auf_der_seite_tag_geaendert(self):
        # Zweite Tür (PUT /api/tag mit „eintraege“): ändert die Person danach den gestempelten Eintrag, bleibt Kommen der alten Spanne
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "08:00", "gehen": "12:00", "ort": "beides", "ho": "02:00"})
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 14, 0))
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "eintraege": [{"art": "ho", "dauer": "02:00"}, {"art": "dst", "dauer": "02:00"},
                                                                                 {"art": "ho", "kommen": "13:00", "gehen": "14:30"}]})
        z = tag_aus(woche(self.db))
        self.assertEqual((z["ho"], z["dst"], z["kommen"], z["gehen"], z["pause"]), ("03:30", "02:00", "08:00", "14:30", "01:00"))
        self.assertEqual(len(z["eintraege"]), 3)

    def test_beides_vor_dem_neuen_eintrag(self):
        # Grenzfall: der neue Eintrag liegt vor der alten Spanne, Kommen ist dann sein Beginn
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "10:00", "gehen": "14:00", "ort": "beides", "ho": "02:00"})
        stempeln(self.db, "dst", datetime(2030, 3, 5, 7, 0), datetime(2030, 3, 5, 9, 0))
        z = tag_aus(woche(self.db))
        self.assertEqual((z["ho"], z["dst"], z["kommen"], z["gehen"], z["pause"]), ("02:00", "04:00", "07:00", "14:00", "01:00"))

    def test_beides_ohne_neuen_eintrag_eine_zeile(self):
        # Nur die Stunden ohne Uhrzeit neben Kommen–Gehen (etwa nach Rückgängig des Gehens) sind keine Einträge: der Tag bleibt eine Zeile wie bisher
        self.db.tag_setzen(TAG, 120, 120, "", "", kommen=480, gehen=720, pause=0,
                           meta=(stempel.EINTRAEGE_META.format(TAG.isoformat()), json.dumps([["ho", -1, -1, 0, 120], ["dst", -1, -1, 0, 120]])))
        self.assertNotIn("eintraege", tag_aus(woche(self.db)))

    def test_seite_tag_auch_ein_eintrag(self):
        # Seite Tag (GET /woche): jeder Eintrag steht für sich, auch ein einzelner; Monat, Nachweis und Exporte erst ab zwei
        stempeln(self.db, "ho", datetime(2030, 3, 5, 7, 30), datetime(2030, 3, 5, 16, 0))
        einzeln = tag_aus(seite_tag(self.db))
        self.assertEqual(einzeln["eintraege"], [{"art": "ho", "kommen": "07:30", "gehen": "16:00", "dauer": "08:00", "pause": "00:30", "hand": ""}])
        self.assertNotIn("eintraege", tag_aus(woche(self.db)))

    def test_seite_tag_von_hand_mit_uhrzeit(self):
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "07:30", "gehen": "16:00", "ort": "dst"})
        z = tag_aus(seite_tag(self.db))
        self.assertEqual(z["eintraege"], [{"art": "dst", "kommen": "07:30", "gehen": "16:00", "dauer": "08:00", "pause": "00:30", "hand": ""}])   # Pflichtpause, nicht von Hand

    def test_seite_tag_ohne_uhrzeit_ein_eintrag_je_ort(self):
        # Stunden ohne Uhrzeit stehen auf der Seite Tag als Eintrag „ohne Uhrzeit“ (einzeln änderbar); Woche, Monat und Exporte wie bisher ohne
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "ho": "04:00", "dst": "01:30"})
        self.assertEqual(tag_aus(seite_tag(self.db))["eintraege"], [{"art": "ho", "kommen": "", "gehen": "", "dauer": "04:00", "pause": "", "hand": ""},
                                                                    {"art": "dst", "kommen": "", "gehen": "", "dauer": "01:30", "pause": "", "hand": ""}])
        self.assertNotIn("eintraege", tag_aus(woche(self.db)))

    def test_seite_tag_homeoffice_und_buero_in_einer_spanne(self):
        # ein Kommen–Gehen mit beiden Orten lässt sich nicht trennen: keine Einträge (die Seite öffnet dann das ganze Formular)
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "08:00", "gehen": "12:00", "ort": "beides", "ho": "02:00"})
        self.assertNotIn("eintraege", tag_aus(seite_tag(self.db)))

    def test_null_minuten(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 8, 0))
        z = tag_aus(seite_tag(self.db))
        self.assertEqual((z["ho"], z["kommen"]), ("", ""))
        self.assertNotIn("eintraege", z)

    def test_rueckgaengig_nach_von_hand_und_stempel(self):
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "08:00", "gehen": "12:00", "ort": "ho"})
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        self.db.tag_setzen(TAG, 240, 0, "", "", kommen=480, gehen=720, pause=0)         # Stand vor dem „Gehen“ (wie Rückgängig)
        stempeln(self.db, "dst", datetime(2030, 3, 5, 16, 0), datetime(2030, 3, 5, 17, 0))
        self.assertEqual([(e["art"], e["kommen"]) for e in tag_aus(woche(self.db))["eintraege"]], [("ho", "08:00"), ("dst", "16:00")])


class EintraegeImSynchronisieren(unittest.TestCase):
    """Seit 25.11.2026 wandern die Einträge eines Tages in der Synchronisierung mit (Schlüssel eintraege_<Datum>, Sync-Format 8)."""

    def setUp(self):
        """Legt zwei frische Datenbanken a und b mit fester Gerätekennung an."""
        from daten import sync
        self.sync = sync
        self.a, self.b = frisch(geraet="a" * 16), frisch(geraet="b" * 16)

    def holen(self, nach, von):
        """„nach“ liest den Stand von „von“ über die Sync-Datei."""
        return self.sync.zusammenfuehren(nach, self.sync.paket_lesen(self.sync.paket(von)))

    def test_anderes_geraet_zeigt_die_eintraege(self):
        stempeln(self.a, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.a, "dst", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        self.holen(self.b, self.a)
        self.assertEqual([(e["art"], e["kommen"]) for e in tag_aus(woche(self.b))["eintraege"]], [("ho", "08:00"), ("dst", "13:00")])

    def test_loeschen_wandert_mit(self):
        stempeln(self.a, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.a, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        self.holen(self.b, self.a)
        tag_speichern(self.a, {"datum": TAG.isoformat(), "art": "", "ho": "06:00", "dst": ""})      # von Hand ohne Uhrzeit: die Liste fällt weg
        self.holen(self.b, self.a)
        self.assertIsNone(self.b.meta_lesen(stempel.EINTRAEGE_META.format(TAG.isoformat()), None))
        self.assertNotIn("eintraege", tag_aus(woche(self.b)))

    def test_konfliktliste(self):
        k = stempel.EINTRAEGE_META.format(TAG.isoformat())
        self.assertEqual(self.sync.titel("meta", k), "Einträge Di 05.03.2030")
        self.assertEqual(self.sync.inhalt_text("meta", k, {"v": '[["ho", 480, 720, 0, 240], ["ho", 780, 900, 0, 120]]'}),
                         "2 Einträge: Homeoffice 08:00–12:00, Homeoffice 13:00–15:00")
        self.assertEqual(self.sync.inhalt_text("meta", k, {"v": '[["ho", 480, 720, 0, 240]]'}), "1 Eintrag: Homeoffice 08:00–12:00")

    def test_konfliktliste_zeigt_uhrzeiten_auch_in_grenzfaellen(self):
        """Abnahme 30.11.2026 (Sync 3): Der Konflikt nennt die Zeiten der Einträge, damit die Person wählen kann. Der Wert kommt vom anderen
        Gerät: Unbrauchbares wird nie zu einem Fehler, nur zu „keine lesbaren Einträge“."""
        k = stempel.EINTRAEGE_META.format(TAG.isoformat())
        text = lambda v: self.sync.inhalt_text("meta", k, {"v": v})
        self.assertEqual(text('[["dst", -1, -1, 0, 240]]'), "1 Eintrag: Büro 04:00")                       # ohne Uhrzeit: die Dauer
        self.assertEqual(text('[["dst", 1320, 1560, 0, 240]]'), "1 Eintrag: Büro 22:00–02:00")             # über Mitternacht
        self.assertEqual(text('[["ho", 0, 0, 0, 0]]'), "1 Eintrag: Homeoffice 00:00–00:00")                 # 0 Minuten
        umstellung = stempel.EINTRAEGE_META.format("2030-03-31")                                            # Sommerzeit: 02:00 wird 03:00
        self.assertEqual(self.sync.inhalt_text("meta", umstellung, {"v": '[["ho", 60, 240, 0, 180, 1]]'}), "1 Eintrag: Homeoffice 01:00–05:00")
        viele = json.dumps([["ho", 60 * h, 60 * h + 30, 0, 30] for h in range(6, 12)])
        self.assertEqual(text(viele), "6 Einträge: Homeoffice 06:00–06:30, Homeoffice 07:00–07:30, Homeoffice 08:00–08:30, …")
        for kaputt in ('[["xx", 1, 2, 0, 1]]', '[["ho", "8", 9, 0, 1]]', '[[]]', '[5]', '{"a": 1}', "nicht json", '[["ho", 600, 60, 0, 1]]'):
            self.assertEqual(text(kaputt), self.sync.EINTRAEGE_UNLESBAR, kaputt)


def bloecke(db, liste: list, **mehr) -> dict:
    """PUT /api/tag des Testtags mit den Blöcken des Formulars (Bearbeiten, Wunsch vom 24.11.2026)."""
    from routen.routen_zeiten import tag_speichern
    return tag_speichern(db, {"datum": TAG.isoformat(), "art": "", "eintraege": liste, **mehr})


# Regel „Stempeluhr über Mitternacht erlauben“ an (ab Werk aus); über die Abfrage, damit es vor und nach der Regel in konfig gleich läuft
MITTERNACHT_AN = mock.patch.object(stempel, "ueber_mitternacht", return_value=True)


def block_von(art: str, kommen: str, gehen: str, pause: str = "") -> dict:
    """Ein Block, wie das Formular ihn schickt (Pause leer = nach Regel)."""
    return {"art": art, "kommen": kommen, "gehen": gehen, "pause": pause}


class BloeckeVonHand(unittest.TestCase):
    """Bearbeiten-Formular: Blöcke einzeln ändern, löschen, ergänzen. Der Dienst rechnet und prüft wie bei der Stempeluhr."""

    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def tag(self):
        """Liefert den gespeicherten Testtag."""
        return next(t for t in self.db.tage(TAG.year) if t.datum == TAG)

    def test_drei_bloecke(self):
        bloecke(self.db, [block_von("ho", "07:00", "09:00"), block_von("dst", "10:00", "12:00", "00:15"), block_von("ho", "13:00", "15:30")])
        t = self.tag()
        self.assertEqual((t.ho, t.dst, t.kommen, t.gehen), (270, 105, 420, 930))
        self.assertEqual(t.pause, 930 - 420 - 375)                                         # Lücken und eigene Pause, wie die Stempeluhr speichert
        z = tag_aus(woche(self.db))
        self.assertEqual([(e["art"], e["kommen"], e["gehen"], e["dauer"], e["pause"]) for e in z["eintraege"]],
                         [("ho", "07:00", "09:00", "02:00", ""), ("dst", "10:00", "12:00", "01:45", "00:15"), ("ho", "13:00", "15:30", "02:30", "")])
        self.assertEqual(z["eintraege_pause"], "00:15")

    def test_summe_und_pause_der_bloecke(self):
        # zwei Blöcke mit eigener Pause: die Summe ist die Arbeitszeit, die Pause nur die eigenen Pausen (nicht die Lücke)
        bloecke(self.db, [block_von("ho", "07:00", "11:00", "00:10"), block_von("dst", "12:00", "15:00", "00:05")])
        z = tag_aus(woche(self.db))
        self.assertEqual((z["eintraege_summe"], z["eintraege_pause"]), ("06:45", "00:15"))

    def test_reihenfolge_egal(self):
        bloecke(self.db, [block_von("ho", "13:00", "15:00"), block_von("ho", "08:00", "10:00")])
        self.assertEqual([e["kommen"] for e in tag_aus(woche(self.db))["eintraege"]], ["08:00", "13:00"])

    def test_pause_nach_regel_ueber_alle_bloecke(self):
        # 8 Stunden in zwei Blöcken, Lücke 10 Minuten: die Regel verlangt 30, die fehlenden 20 gehen vom letzten Block ab
        bloecke(self.db, [block_von("ho", "08:00", "12:00"), block_von("ho", "12:10", "16:10")])
        self.assertEqual(self.tag().ho, 460)
        self.assertEqual(tag_aus(woche(self.db))["eintraege"][1]["pause"], "00:20")

    def test_luecke_reicht_als_pause(self):
        bloecke(self.db, [block_von("ho", "08:00", "12:00"), block_von("ho", "13:00", "17:00")])
        self.assertEqual(self.tag().ho, 480)
        self.assertEqual(tag_aus(woche(self.db))["eintraege_pause"], "")                  # Lücke ist keine Pause

    def test_eigene_pause_zaehlt_an(self):
        # Pause von Hand ersetzt die Pflichtpause nicht mehr (25.11.2026): Lücke 10 + eigene 5, es fehlen 15 vom letzten Block
        bloecke(self.db, [block_von("ho", "08:00", "12:00", "00:00"), block_von("ho", "12:10", "16:10", "00:05")])
        self.assertEqual(self.tag().ho, 460)

    def test_block_ueber_mitternacht(self):
        konfig.setzen({"regelzeit_an": False})                                           # Nachtarbeit: sonst Kappzeit nach 20:00
        self.addCleanup(konfig.zuruecksetzen)
        with MITTERNACHT_AN:
            bloecke(self.db, [block_von("ho", "08:00", "12:00"), block_von("dst", "22:00", "25:00")])
        t = self.tag()
        self.assertEqual((t.ho, t.dst), (240, 180))
        self.assertEqual(tag_aus(woche(self.db))["eintraege"][1]["gehen"], "25:00")
        self.assertFalse([x for x in self.db.tage(TAG.year) if x.datum == date(2030, 3, 6)])   # gebucht auf den Starttag

    def test_ohne_regel_mitternacht_ende_bis_2359(self):
        # Regel stempel_mitternacht ab Werk aus (Entscheidung des Entwicklers vom 24.11.2026): Gehen spätestens 23:59 am Tag des Kommens
        from routen.eingabe import Fehler
        konfig.setzen({"regelzeit_an": False})                                           # Nachtarbeit: sonst Kappzeit nach 20:00
        self.addCleanup(konfig.zuruecksetzen)
        for gehen in ("24:00", "25:00"):
            with self.subTest(gehen=gehen), self.assertRaisesRegex(Fehler, "23:59"):
                bloecke(self.db, [block_von("ho", "08:00", "12:00"), block_von("dst", "22:00", gehen)])
        self.assertFalse(self.db.tage(TAG.year))
        bloecke(self.db, [block_von("ho", "08:00", "12:00"), block_von("dst", "22:00", "23:59")])
        self.assertEqual(self.tag().dst, 119)

    def test_lange_luecke_tag_ohne_uhrzeit_bloecke_bleiben(self):
        bloecke(self.db, [block_von("ho", "06:00", "07:00"), block_von("ho", "19:00", "20:00")])
        t = self.tag()
        self.assertEqual((t.ho, t.kommen), (120, -1))
        self.assertEqual(len(tag_aus(woche(self.db))["eintraege"]), 2)

    def test_ein_block_wie_bisher(self):
        from routen.routen_zeiten import tag_speichern
        bloecke(self.db, [block_von("ho", "07:30", "16:00")])
        ein = self.tag()
        tag_speichern(self.db, {"datum": TAG.isoformat(), "art": "", "kommen": "07:30", "gehen": "16:00", "ort": "ho"})
        alt = self.tag()
        self.assertEqual((ein.ho, ein.dst, ein.kommen, ein.gehen, ein.pause), (alt.ho, alt.dst, alt.kommen, alt.gehen, alt.pause))
        self.assertNotIn("eintraege", tag_aus(woche(self.db)))

    def test_ueberschneidung(self):
        from routen.eingabe import Fehler
        with self.assertRaisesRegex(Fehler, "überschneiden"):
            bloecke(self.db, [block_von("ho", "08:00", "12:00"), block_von("dst", "11:30", "13:00")])
        self.assertFalse(self.db.tage(TAG.year))

    def test_ueber_zehn_stunden_kappzeit_mit_freigabe_alles(self):
        # 11:00 ohne Lücke: Pflichtpause 30, netto 10:30; ohne Freigabe verfallen 30 Minuten als Kappzeit (25.11.2026, vorher Fehler)
        lang = [block_von("ho", "06:00", "12:00"), block_von("ho", "12:00", "17:00")]      # Pause leer = Regel (ausdrücklich 0 schaltet sie seit 02.12.2026 aus)
        bloecke(self.db, lang)
        self.assertEqual(self.tag().ho, 600)
        bloecke(self.db, lang, freigabe=True)
        self.assertEqual(self.tag().ho, 630)

    def test_null_minuten(self):
        bloecke(self.db, [block_von("ho", "08:00", "08:30", "00:30"), block_von("ho", "09:00", "10:00")])
        self.assertEqual(self.tag().ho, 60)

    def test_falsche_bloecke(self):
        from routen.eingabe import Fehler
        for liste in ("x", {}, [], [1], [block_von("x", "08:00", "09:00")], [block_von("ho", "09:00", "08:00")], [block_von("ho", "8", "")],
                      [{"art": "ho", "kommen": ["08:00"], "gehen": "09:00"}], [block_von("ho", "08:00", "09:00", "-1")],
                      [block_von("ho", "24:00", "25:00")], [block_von("ho", "08:00", "48:30")], [block_von("ho", "00:00", "00:30")] * (stempel.EINTRAEGE_MAX + 1)):
            with self.subTest(liste=str(liste)[:60]):
                with self.assertRaises(Fehler):
                    bloecke(self.db, liste)
        self.assertFalse(self.db.tage(TAG.year))


class BloeckeOhneUhrzeit(unittest.TestCase):
    """Seite Tag (25.11.2026): Stunden ohne Uhrzeit gehen als eigener Block {art, dauer} an PUT /tag und bleiben ein eigener Eintrag."""

    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def test_block_ohne_uhrzeit(self):
        bloecke(self.db, [{"art": "ho", "dauer": "02:00"}, block_von("dst", "08:00", "12:00")])
        t = next(t for t in self.db.tage(TAG.year) if t.datum == TAG)
        self.assertEqual((t.ho, t.dst, t.kommen, t.pause), (120, 240, -1, 0))                    # mit Stunden ohne Uhrzeit bleibt der Tag ohne Uhrzeit
        self.assertEqual([(e["art"], e["kommen"], e["dauer"]) for e in tag_aus(woche(self.db))["eintraege"]], [("ho", "", "02:00"), ("dst", "08:00", "04:00")])

    def test_nur_ohne_uhrzeit(self):
        bloecke(self.db, [{"art": "ho", "dauer": "03:15"}])
        self.assertEqual(tag_aus(seite_tag(self.db))["eintraege"], [{"art": "ho", "kommen": "", "gehen": "", "dauer": "03:15", "pause": "", "hand": ""}])

    def test_regelpause_nur_ueber_bloecke_mit_uhrzeit(self):
        # 7 Stunden ohne Uhrzeit sind schon reine Arbeitszeit; der Block mit Uhrzeit (2 Stunden) braucht keine Pause
        bloecke(self.db, [{"art": "ho", "dauer": "07:00"}, block_von("ho", "15:00", "17:00")])
        self.assertEqual(next(t for t in self.db.tage(TAG.year) if t.datum == TAG).ho, 540)

    def test_falsche_bloecke_ohne_uhrzeit(self):
        from routen.eingabe import Fehler
        for b in ({"art": "ho", "dauer": "00:00"}, {"art": "ho", "dauer": "x"}, {"art": "ho", "dauer": ""}, {"art": "x", "dauer": "01:00"},
                  {"art": "ho", "dauer": ["01:00"]}, {"art": "ho", "dauer": "24:00"}, {"art": "ho", "dauer": "01:00", "kommen": "08:00"}):
            with self.subTest(b=b), self.assertRaises(Fehler):
                bloecke(self.db, [b])
        self.assertFalse(self.db.tage(TAG.year))


class Routen(unittest.TestCase):
    """GET /api/woche und /api/monat liefern die Einträge über den Dienst, die Monatsexporte JSON, XML und CSV ebenso (seit 24.11.2026)."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank und stempelt zwei HO-Einträge am 05.03.2030."""
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        stempeln(cls.db, "ho", datetime(2030, 3, 5, 6, 3), datetime(2030, 3, 5, 12, 13))
        stempeln(cls.db, "ho", datetime(2030, 3, 5, 17, 36), datetime(2030, 3, 5, 18, 37))

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def holen(self, pfad: str):
        """GET pfad -> (Status, Rohantwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request("GET", pfad)
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def test_woche_und_monat(self):
        for pfad in ("/api/woche/2030/10", "/api/monat/2030/3"):
            with self.subTest(pfad=pfad):
                s, roh = self.holen(pfad)
                self.assertEqual(s, 200)
                self.assertEqual(len(tag_aus(json.loads(roh))["eintraege"]), 2)

    def test_export_mit_eintraegen(self):
        # seit 24.11.2026 (Wunsch): CSV mit einer Zeile je Block (JSON und XML als Datei entfallen seit 25.11.2026)
        s, roh = self.holen("/api/monat/2030/3.csv")
        self.assertEqual(roh.count(b"17:36"), 1)


def bis_kommentar(js: str, kopf: str) -> str:
    """Festlegung ab kopf bis vor die nächste Kommentarzeile (auch über mehrere Zeilen)."""
    ab = js.index(kopf)
    return js[ab:js.index("\n//", ab)]


def js_lauf(code: str) -> str:
    """Führt die Zeilen-Bausteine der Oberfläche (tagblatt.js, darstellung.js) mit code in Node aus; Rückgabe: Ausgabe von console.log."""
    darst, grund, blatt = lesen("darstellung.js"), lesen("grundlage.js"), lesen("bausteine/tagblatt.js")
    zeilen = lambda js, *a: [z for z in js.splitlines() if z.startswith(a)]   # noqa: E731
    prog = "\n".join([*zeilen(grund, "const esc ", "const kl ", "const md "), "const ARTEN = {};",
                      *zeilen(darst, "const pad ", "const hhmm ", "const uhrText "), *zeilen(blatt, "const VERMERK_TEXT ", "const EINTRAG_ORT ", "const EINTRAG_OHNE_UHRZEIT "), bis_kommentar(blatt, "const tagInfo "),
                      block(blatt, "function tagEintraegeHtml("), code])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return lauf.stdout.strip()


ZWEI = {"datum": "2026-11-23", "kommen": "06:03", "gehen": "18:37", "pause": "05:23", "eintraege_pause": "",
        "eintraege": [{"art": "ho", "kommen": "06:03", "gehen": "12:13", "dauer": "06:10", "pause": "", "hand": ""},
                      {"art": "dst", "kommen": "17:36", "gehen": "18:37", "dauer": "01:01", "pause": "00:15", "hand": "00:15"}]}
EINER = {"datum": "2026-11-23", "kommen": "07:30", "gehen": "16:00", "pause": "00:30"}


@MIT_NODE
class Oberflaeche(unittest.TestCase):
    """Tageszeile (Tag, Woche, Monat) und die Zeilen der Einträge auf der Seite Tag."""

    def info(self, z: dict, einzeln: bool = False) -> str:
        """Liefert die Info-Zeile des Tages aus tagInfo (Node)."""
        return js_lauf(f"console.log(tagInfo({json.dumps(z)}, {json.dumps(einzeln)}))")

    def html(self, z: dict) -> str:
        """Liefert das HTML der Einträge des Tages aus tagEintraegeHtml (Node)."""
        return js_lauf(f"console.log(tagEintraegeHtml({json.dumps(z)}))")

    def test_tag_nennt_eintraege_statt_luecke(self):
        self.assertEqual(self.info({**ZWEI, "eintraege_pause": "00:15"}, True), "06:03–18:37 · 2 Einträge")   # die Pause steht am Eintrag

    def test_woche_und_monat_kompakt_mit_echter_pause(self):
        self.assertEqual(self.info({**ZWEI, "eintraege_pause": "00:15"}), "06:03–18:37 · Pause 00:15")
        self.assertEqual(self.info(ZWEI), "06:03–18:37 · Pause 00:00")                  # Lücke 05:23 ist keine Pause

    def test_ein_eintrag_einzahl(self):
        self.assertEqual(self.info({**EINER, "eintraege": ZWEI["eintraege"][:1]}, True), "07:30–16:00 · 1 Eintrag")

    def test_tag_ohne_uhrzeit_nennt_eintraege(self):
        ohne = {**ZWEI, "kommen": "", "gehen": "", "pause": ""}
        self.assertEqual(self.info(ohne, True), "2 Einträge")
        self.assertEqual(self.info(ohne), "")                                                 # Woche und Monat wie bisher ohne Uhrzeit

    def test_ein_eintrag_wie_bisher(self):
        self.assertEqual(self.info(EINER), "07:30–16:00 · Pause 00:30")
        self.assertEqual(self.info(EINER, True), "07:30–16:00 · Pause 00:30")
        self.assertEqual(self.html(EINER), "")

    def test_jeder_eintrag_eine_zeile(self):
        h = self.html(ZWEI)
        self.assertEqual(h.count('<button type="button" class="tag einzel"'), 2)
        self.assertNotIn("data-d=", h)                                                    # nicht die Tageszeile: Tippen ändert nur diesen Eintrag
        self.assertEqual([h.count(f'data-eintrag="{i}"') for i in range(3)], [1, 1, 0])
        self.assertIn('aria-label="HO 06:03–12:13, 06:10. Ändern oder löschen"', h)
        self.assertIn('<span class="chip ho">HO 06:03–12:13</span>', h)
        self.assertIn('<span class="chip ds">Büro 17:36–18:37</span>', h)
        self.assertIn(">06:10<", h)
        self.assertIn("Pause 00:15", h)
        self.assertEqual(h.count("Pause"), 1)                                             # ohne eigene Pause keine Angabe

    def test_ohne_uhrzeit(self):
        h = self.html({**EINER, "eintraege": [{"art": "dst", "kommen": "", "gehen": "", "dauer": "04:00", "pause": ""}]})
        self.assertIn('<span class="chip ds">Büro ohne Uhrzeit</span>', h)

    def test_maskiert(self):
        boese = {**ZWEI, "eintraege": [{**ZWEI["eintraege"][0], "kommen": "<img src=x>"}, ZWEI["eintraege"][1]]}
        self.assertNotIn("<img", self.html(boese))


def js_bloecke(code: str) -> str:
    """Führt die Block-Bausteine des Bearbeiten-Formulars (tagblatt.js) mit der Pausenregel ab Werk in Node aus; Rückgabe: Ausgabe von console.log."""
    darst, grund, blatt = lesen("darstellung.js"), lesen("grundlage.js"), lesen("bausteine/tagblatt.js")
    zeilen = lambda js, *a: [z for z in js.splitlines() if z.startswith(a)]   # noqa: E731
    dauer = lesen("bausteine/dauer.js")
    prog = "\n".join([*zeilen(grund, "const esc "), "const KONFIG = {pausen: [[360, 30], [540, 45]]}; const einOrt = () => '';",
                      "const weg = (...teile) => teile.join(' → ');",                     # Menüweg der Meldung (bereiche.js braucht das DOM)
                      *zeilen(darst, "const pad ", "const minuten ", "const hhmm ", "const pauseAuto ", "const KAPPZEIT_AB ", "const REGELZEIT_VORGABE ", "const TAGESGRENZE_VORGABE ", "const PAUSE_AUS ", "const handEintrag ", "const kappRegeln ", "const ACHSE_TAGE "), *zeilen(blatt, "const BLOCK_", "const blockEndeAmTag ", "const blockPauseLesbar "),
                      block(darst, "function aufAchse("), block(darst, "function tagRechnen("),
                      *zeilen(dauer, "const ZEITFORMAT_DEZIMAL ", "const MINUTEN_JE_STUNDE ", "const HUNDERTSTEL "), block(dauer, "function zeitText("),
                      block(dauer, "function dauerMinuten("), block(blatt, "function bloeckeRechnen("), block(blatt, "function bloeckeAusTag("),
                      block(blatt, "function blockZeileHtml("), block(blatt, "function eintragDaten("), block(blatt, "function beidesRechnen("), code])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")    # über stdin: Windows begrenzt die Befehlszeile (WinError 206)
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return lauf.stdout.strip()


@MIT_NODE
class FormularBloecke(unittest.TestCase):
    """Bearbeiten-Formular (Wunsch vom 24.11.2026): Liste der Blöcke, die Vorschau rechnet wie der Dienst (stempel.bloecke)."""

    def rechnen(self, liste: list, mitternacht: bool = False, freigabe: bool = False) -> dict:
        """Vorschau der Blöcke am Testtag (nach regeln.KAPPZEIT_AB, Regeln ab Werk außer der zweiten Pausenstufe des Harness)."""
        aufruf = f"bloeckeRechnen({json.dumps(liste)}, {json.dumps(TAG.isoformat())}, {json.dumps(freigabe)})"
        return json.loads(js_bloecke(f"KONFIG.stempel_mitternacht = {json.dumps(mitternacht)}; console.log(JSON.stringify({aufruf}))"))

    def test_vorschau_auf_der_achse_wie_der_dienst(self):
        """Runde 3 Herbstnacht: Am Umstellungstag rechnet die Vorschau auf der Achse des Dienstes (achse [180, 60] aus der Tagesantwort):
        ein gespeicherter Eintrag mit echten Minuten (echt) zählt wie gebucht, die Kappzeit vor 06:00 in echten Minuten (wie stempel.kappzeit)."""
        def rechnen(datum, liste):
            """Rechnet die Blöcke am Datum in Berliner Zeit mit der Achse des Dienstes [180, 60] und liefert das Ergebnis."""
            aufruf = f"bloeckeRechnen({json.dumps(liste)}, {json.dumps(datum)}, false)"
            return json.loads(js_bloecke(f"process.env.TZ = 'Europe/Berlin'; ACHSE_TAGE[{json.dumps(datum)}] = [180, 60]; console.log(JSON.stringify({aufruf}))"))
        gebucht = {**block_von("dst", "00:30", "02:30"), "echt": [30, 210]}             # 25.10.2026 (vor KAPPZEIT_AB): 00:30 Sommer- bis 02:30 Winterzeit
        self.assertEqual(rechnen("2026-10-25", [gebucht])["dstMin"], 180)
        self.assertEqual(rechnen("2026-10-25", [block_von("dst", "00:30", "02:30")])["dstMin"], 120)   # neu eingetippt: erster Durchlauf wie der Dienst
        r = rechnen("2027-10-31", [block_von("dst", "00:30", "06:30")])                 # ab Werk 06:00: 00:30 Sommer- bis 06:00 Winterzeit = 390 Kappzeit
        self.assertEqual((r["dstMin"], r["kapp"]), (30, 390))

    def test_umstellungstag_prueft_der_dienst(self):
        """Herbstnacht (Debugging 29.11.2026): Am Tag der Zeitumstellung (Feld achse des Dienstes, nicht die Zone des Browsers) läuft die Wanduhr eines Eintrags rückwärts
        (02:45 Sommerzeit bis 02:15 Winterzeit); Gehen nach Kommen und Überschneidung prüft dann der Dienst, an anderen Tagen bleibt die Prüfung."""
        liste = [block_von("dst", "02:45", "02:15"), block_von("ho", "02:20", "03:20")]
        def mit_zone(datum):
            """Rechnet die Blöcke am Datum; nur am 31.10.2027 meldet der Dienst die Umstellung (Achse [180, 60])."""
            aufruf = f"bloeckeRechnen({json.dumps(liste)}, {json.dumps(datum)}, false)"
            achse = "ACHSE_TAGE['2027-10-31'] = [180, 60]; "
            return json.loads(js_bloecke(f"process.env.TZ = 'Europe/Berlin'; {achse}console.log(JSON.stringify({aufruf}))"))
        self.assertNotIn("fehler", mit_zone("2027-10-31"))
        self.assertIn("fehler", mit_zone("2027-11-02"))

    def test_unlesbare_pause_ist_ein_fehler_nicht_null(self):
        """Eine unlesbare Pause von Hand („abc“, „8,30“, „12:99“) ist in der Vorschau ein Fehler; minuten() gäbe 0, und die Vorschau zeigte
        „keine Pflichtpause“, während der Dienst die Eingabe ablehnt. Lesbare Pausen (leer, 00:00, 00:15) bleiben unverändert."""
        for pause in ("abc", "8,30", "12:99"):
            self.assertIn("hh:mm", self.rechnen([block_von("ho", "08:00", "16:00", pause)]).get("fehler", ""), pause)
        for pause in ("", "00:00", "00:15"):
            self.assertNotIn("fehler", self.rechnen([block_von("ho", "08:00", "16:00", pause)]), pause)

    def test_beides_prueft_die_pause_wie_die_bloecke(self):
        """„Beides“ rechnet die Pause von Hand nicht mit minuten() allein: eine unlesbare Eingabe ist ein Fehler, sonst käme 0 (keine Pflichtpause) heraus."""
        quelle = lesen("bausteine/tagblatt.js")
        self.assertIn("if (eigen && !blockPauseLesbar(pause)) return {fehler: BLOCK_PAUSE_FEHLER_FORM, eigen};", quelle)
        self.assertNotIn("eigen ? minuten(dauerNorm(", quelle)

    def test_mitternacht_nur_mit_regel(self):
        ueber = [block_von("ho", "08:00", "12:00"), block_von("dst", "22:00", "25:00")]
        self.assertIn("23:59", self.rechnen(ueber)["fehler"])
        self.assertNotIn("fehler", self.rechnen(ueber, mitternacht=True))
        self.assertNotIn("fehler", self.rechnen([block_von("ho", "22:00", "23:59")]))
        self.assertIn("26:00", self.rechnen([block_von("ho", "09:00", "08:00")], mitternacht=True)["fehler"])

    def test_wie_der_dienst(self):
        faelle = [[block_von("ho", "07:00", "09:00"), block_von("dst", "10:00", "12:00", "00:15"), block_von("ho", "13:00", "15:30")],
                  [block_von("ho", "12:10", "16:10"), block_von("ho", "08:00", "12:00")],
                  [block_von("ho", "08:00", "12:00", "00:00"), block_von("ho", "12:10", "16:10", "00:05")],
                  [block_von("ho", "08:00", "12:00"), block_von("dst", "22:00", "25:00")],
                  [block_von("dst", "05:00", "13:00")], [block_von("dst", "06:00", "21:00", "00:30")],
                  [block_von("ho", "06:00", "10:00"), block_von("dst", "10:30", "17:30")], [block_von("dst", "06:00", "14:20"), block_von("ho", "14:20", "14:30")],
                  [{"art": "ho", "dauer": "05:00"}, block_von("dst", "06:00", "12:20")],
                  [block_von("dst", "04:00", "05:30", "00:30"), block_von("dst", "06:00", "14:30")],       # Pause von Hand ganz vor 06:00 zählt nicht an
                  [block_von("dst", "05:00", "07:00", "00:30"), block_von("dst", "07:00", "14:30")]]
        konfig.setzen({"pausen": [[360, 30], [540, 45]]})                                 # wie KONFIG im Harness
        self.addCleanup(konfig.zuruecksetzen)
        for liste in faelle:
            for frei in (False, True):
                with self.subTest(liste=liste, frei=frei), MITTERNACHT_AN:
                    _, _, _, ho, dst, _ = stempel.bloecke(liste, TAG, frei)
                    r = self.rechnen(liste, mitternacht=True, freigabe=frei)
                    self.assertEqual((r["hoMin"], r["dstMin"]), (ho, dst))

    def beides(self, hv, hb, dv, db, eigen=None, freigabe=False) -> dict:
        """Vorschau „Beides“ (Homeoffice von–bis, Büro von–bis) am Testtag; eigen: Pause von Hand in Minuten oder None (nach Regel)."""
        m = lambda t: int(t[:2]) * 60 + int(t[3:])                                                    # noqa: E731
        aufruf = f"beidesRechnen([{m(hv)}, {m(hb)}], [{m(dv)}, {m(db)}], {json.dumps(eigen)}, {json.dumps(TAG.isoformat())}, {json.dumps(freigabe)})"
        return json.loads(js_bloecke(f"console.log(JSON.stringify({aufruf}))"))

    def test_beides_wie_der_dienst(self):
        # „Beides“ speichert eine Spanne mit Pause und HO-Anteil (routen_zeiten._kommen_gehen); die Vorschau zeigt genau das, samt Kappzeit
        from routen.routen_zeiten import tag_speichern
        faelle = [("06:00", "10:00", "10:30", "17:30", None, False),    # K7: Lücke 30, netto 11:00, Kappzeit 1:00 vom Büro
                  ("06:00", "10:00", "10:30", "17:30", None, True),
                  ("09:30", "14:00", "05:00", "09:00", None, False),    # Büro ab 05:00: Kappzeit 1:00 vor 06:00 beim Büro
                  ("04:00", "05:00", "07:00", "15:30", None, False),    # Homeoffice ganz vor 06:00, Lücke über 06:00
                  ("08:00", "12:00", "12:10", "16:30", None, False),    # Lücke 10, Rest der Pflichtpause 20 vom Büro
                  ("08:00", "12:00", "12:10", "16:30", 45, False),
                  ("15:00", "21:00", "07:00", "14:30", None, False)]    # Homeoffice bis 21:00: Kappzeit nach 20:00
        konfig.setzen({"pausen": [[360, 30], [540, 45]]})                                 # wie KONFIG im Harness
        self.addCleanup(konfig.zuruecksetzen)
        for hv, hb, dv, db_, eigen, frei in faelle:
            with self.subTest(ho=(hv, hb), dst=(dv, db_), eigen=eigen, frei=frei):
                r = self.beides(hv, hb, dv, db_, eigen, frei)
                db = frisch()
                tag_speichern(db, {"datum": TAG.isoformat(), "kommen": r["kommen"], "gehen": r["gehen"], "pause": fmt_hhmm(r["pause"]), "ort": "beides",
                                   "ho": fmt_hhmm(r["hoMin"]), "freigabe": frei})
                t = next(x for x in db.tage(TAG.year) if x.datum == TAG)
                self.assertEqual((r["hoMin"], r["dstMin"], r["kapp"]), (t.ho, t.dst, sum(stempel.kappzeit(db, t).values())))
        r = self.beides("06:00", "10:00", "10:30", "17:30")
        self.assertEqual((r["hoMin"], r["dstMin"], r["kapp"]), (240, 360, 45))      # wie K7, Harness mit zweiter Stufe 9:00/0:45: Rest 15, 0:45 über 10 Stunden
        self.assertIn("fehler", self.beides("08:00", "12:00", "11:00", "13:00"))
        self.assertIn("fehler", self.beides("08:00", "12:00", "12:10", "16:30", 5))       # Pause kürzer als die Lücke

    def test_kappzeit_in_der_vorschau(self):
        r = self.rechnen([block_von("dst", "06:00", "21:00", "00:30")])
        self.assertEqual((r["dstMin"], r["kapp"], r["pause"]), (600, 255, 45))         # wie K6, Harness mit zweiter Stufe 9:00/0:45: 1:00 nach 20:00, 3:15 über 10 Stunden

    def test_pause_von_hand_ganz_vor_beginn_in_der_vorschau(self):
        r = self.rechnen([block_von("dst", "04:00", "05:30", "00:30"), block_von("dst", "06:00", "14:30")])
        self.assertEqual((r["dstMin"], r["kapp"]), (480, 90))                          # K1: die Pause vor 06:00 verfällt mit dem Eintrag

    def test_ueberschneidung_und_falsche_zeit(self):
        self.assertIn("überschneiden", self.rechnen([block_von("ho", "08:00", "12:00"), block_von("dst", "11:30", "13:00")])["fehler"])
        self.assertIn("Gehen", self.rechnen([block_von("ho", "09:00", "08:00")])["fehler"])

    def aus(self, z: dict) -> list:
        """Liefert die Blöcke, die bloeckeAusTag aus dem Tag macht (Node)."""
        return json.loads(js_bloecke(f"console.log(JSON.stringify(bloeckeAusTag({json.dumps(z)})))"))

    def test_bloecke_aus_dem_tag(self):
        # nur die Pause von Hand kommt mit (hand); die Pflichtpause rechnet die App beim Speichern über den ganzen Tag neu
        self.assertEqual(self.aus(ZWEI), [{"art": "ho", "kommen": "06:03", "gehen": "12:13", "pause": ""}, {"art": "dst", "kommen": "17:36", "gehen": "18:37", "pause": "00:15"}])

    def test_oeffnen_und_speichern_aendert_nichts(self):
        # gestempelt rechnet die Pausenregel je Block (2 × 4 Stunden, keine Pause); unverändert gespeichert bleibt der Tag, wie er war
        from routen.routen_zeiten import tag_speichern
        db = frisch()
        stempeln(db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(db, "ho", datetime(2030, 3, 5, 12, 10), datetime(2030, 3, 5, 16, 10))
        vorher = next(t for t in db.tage(TAG.year) if t.datum == TAG)
        tag_speichern(db, {"datum": TAG.isoformat(), "art": "", "notiz": "geändert", "eintraege": self.aus(tag_aus(woche(db)))})
        nachher = next(t for t in db.tage(TAG.year) if t.datum == TAG)
        self.assertEqual((nachher.ho, nachher.kommen, nachher.gehen, nachher.pause), (vorher.ho, vorher.kommen, vorher.gehen, vorher.pause))
        self.assertEqual(len(tag_aus(woche(db))["eintraege"]), 2)

    def test_zeile_beschriftet_und_maskiert(self):
        h = js_bloecke('console.log(blockZeileHtml({art: "dst", kommen: "<img src=x>", gehen: "12:00", pause: ""}, 1))')
        self.assertNotIn("<img", h)
        self.assertIn('aria-label="Block 2 löschen"', h)
        self.assertIn('<option value="dst" selected>Büro</option>', h)
        for feld in ("kommen", "gehen", "pause"):
            self.assertIn(f'<label for="e-b1-{feld}">', h)


@MIT_NODE
class WochenzeileGleichTageszeile(unittest.TestCase):
    """Ein Tag mit genau einem Eintrag und Pause nach Regel: die Zeile in Woche/Monat (Gesamtzeit des Tages) und der Eintrag auf der Seite Tag
    nennen dieselben Werte (Kommen, Gehen, Pause, Zeit), gestempelt wie von Hand."""

    def pruefen(self, db, art: str):
        """Vergleicht die Tageszeile der Woche mit dem einen Eintrag der Seite Tag."""
        zeile, [e] = tag_aus(woche(db)), tag_aus(seite_tag(db))["eintraege"]
        self.assertEqual((zeile["kommen"], zeile["gehen"], zeile["pause"], zeile[art]), (e["kommen"], e["gehen"], e["pause"], e["dauer"]))
        self.assertEqual((e["pause"], e["dauer"]), ("00:30", "08:00"))       # 08:00 bis 16:30, über 6 Stunden 30 Minuten nach Regel

    def test_gestempelt(self):
        db = frisch()
        stempeln(db, "ho", datetime(2030, 3, 5, 8, 0, 0), datetime(2030, 3, 5, 16, 30, 40))      # Sekunden fallen weg (K4)
        self.pruefen(db, "ho")

    def test_von_hand_mit_leerer_pause(self):
        db = frisch()
        bloecke(db, [block_von("dst", "08:00", "16:30")])
        self.pruefen(db, "dst")


class EintragAufDerSeiteTag(unittest.TestCase):
    """Seite Tag (Wunsch vom 25.11.2026): ein Eintrag wird einzeln geändert oder gelöscht (eintragDaten -> PUT /tag); neu angelegt wird seit
    29.11.2026 im Formular des Tages (Tests dazu in test_tagleer_2911.NeuerEintragSpeichern).
    Die anderen Einträge und die Angaben des Tages bleiben, wie sie sind."""

    def setUp(self):
        """Legt eine frische Datenbank an."""
        self.db = frisch()

    def daten(self, z: dict, i: int, b) -> dict:
        """Angaben für PUT /tag, wie die Seite Tag sie schickt."""
        return json.loads(js_bloecke(f"console.log(JSON.stringify(eintragDaten({json.dumps(z)}, {i}, {json.dumps(b)})))"))

    def speichern(self, i: int, b) -> dict:
        """Ändert Eintrag i (b None: löschen) des Testtags und gibt die Tageszeile der Seite Tag danach zurück."""
        tag_speichern(self.db, {"datum": TAG.isoformat(), **self.daten(tag_aus(seite_tag(self.db)), i, b)})
        return tag_aus(seite_tag(self.db))

    def test_loeschen_einer_von_drei(self):
        for von, bis in ((8, 10), (11, 12), (14, 15)):
            stempeln(self.db, "ho", datetime(2030, 3, 5, von, 0), datetime(2030, 3, 5, bis, 0))
        z = self.speichern(1, None)
        self.assertEqual([(e["kommen"], e["dauer"]) for e in z["eintraege"]], [("08:00", "02:00"), ("14:00", "01:00")])
        self.assertEqual(z["ho"], "03:00")

    def test_loeschen_pause_der_anderen_bleibt(self):
        # Lücke 13:00–14:00 deckt die Pflichtpause; nach dem Löschen des zweiten rechnet die Tagesrechnung neu: 30 Minuten vom übrigen (wandert mit)
        stempeln(self.db, "ho", datetime(2030, 3, 5, 6, 0), datetime(2030, 3, 5, 13, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 14, 0), datetime(2030, 3, 5, 15, 0))
        self.assertEqual(tag_aus(seite_tag(self.db))["eintraege"][0]["dauer"], "07:00")
        z = self.speichern(1, None)
        self.assertEqual(z["eintraege"], [{"art": "ho", "kommen": "06:00", "gehen": "13:00", "dauer": "06:30", "pause": "00:30", "hand": ""}])

    def test_aendern(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 10, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 11, 0), datetime(2030, 3, 5, 12, 0))
        z = self.speichern(0, block_von("dst", "07:00", "10:00"))
        self.assertEqual([(e["art"], e["kommen"], e["dauer"]) for e in z["eintraege"]], [("dst", "07:00", "03:00"), ("ho", "11:00", "01:00")])

    def test_letzten_loeschen(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 10, 0))
        z = self.speichern(0, None)
        self.assertEqual((z["ho"], z["kommen"]), ("", ""))
        self.assertNotIn("eintraege", z)
        self.assertIsNone(self.db.meta_lesen(stempel.EINTRAEGE_META.format(TAG.isoformat()), None))

    def test_tag_bleibt(self):
        # Art, Anmerkung und Freigabe des Tages bleiben beim Ändern eines Eintrags
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 10, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 11, 0), datetime(2030, 3, 5, 12, 0))
        t = next(t for t in self.db.tage(TAG.year) if t.datum == TAG)
        self.db.tag_setzen(TAG, t.ho, t.dst, "krank_dienst", "Arzt", 0, "", 1, t.kommen, t.gehen, t.pause)
        self.speichern(1, None)
        n = next(t for t in self.db.tage(TAG.year) if t.datum == TAG)
        self.assertEqual((n.art, n.notiz, n.freigabe, n.ho), ("krank_dienst", "Arzt", 1, 120))

    def test_dauer_im_zeitformat_dezimal(self):
        # die Seite bekommt Dauern im Zeitformat; zurück zu Minuten geht es ohne Verlust (eine Minute sind mehr als 1/100 Stunde)
        aus = js_bloecke('KONFIG.zeitformat = "dezimal"; const f = []; for (let m = 0; m <= 1440; m++) if (dauerMinuten(zeitText(m)) !== m) f.push(m); '
                         'KONFIG.zeitformat = "hhmm"; for (let m = 0; m <= 1440; m++) if (dauerMinuten(zeitText(m)) !== m) f.push(m); console.log(JSON.stringify(f))')
        self.assertEqual(aus, "[]")


class FormularAnbindung(unittest.TestCase):
    """Das Formular schickt die Blöcke als „eintraege“ an PUT /tag; ein Block bleibt das bisherige Kommen–Gehen."""

    def test_formular(self):
        f = tagformular()
        for teil in ('id="e-liste"', 'id="e-plus"', "+ Block", "eintraege: liste", "bloeckeAusTag(z)", 'id="e-klassisch"'):
            self.assertIn(teil, f)

    def test_uhrfelder_nur_an_einer_stelle_geleert(self):
        # „+ Block“ und Krank leeren dieselben Felder; zwei Listen liefen bei einem neuen Feld auseinander
        f = lesen("bausteine/tagblatt.js")
        self.assertEqual(f.count('"#e-db"].forEach(id => { $(id).value = ""; })'), 1)
        for stelle in ("const blockAn = () => {", "const uhrLeeren = () => {"):
            self.assertIn("uhrFelderLeeren($);", block(f, stelle))

    def test_vorschau_des_nachweises(self):
        self.assertIn("t.bloecke", block(lesen("seiten/monatsnachweis.js"), "function nachweisVorschau("))


class Anbindung(unittest.TestCase):
    """Die Seite Tag zeigt die Einträge zwischen Tageszeile und laufender Uhr; Woche und Monat nutzen dieselbe Tageszeile."""

    def test_seite_tag(self):
        tag = lesen("seiten/tag.js")
        self.assertIn("${tagHatEintrag(t) ? tagZeileHtml(t, heuteIso, saldoKlasse, true) : \"\"}${tagEintraegeHtml(t)}<div id=\"tag-laufend\"></div>${pausenleisteHtml(t.pausen)}${eintragNeuHtml(d)}</div>", tag)   # mit Leerkarte ohne Leer-Satz in der Zeile (sichtfix 29.11.)
        self.assertIn("eintraegeBinden(d)", tag)

    def test_woche_und_monat_springen_zur_seite_tag(self):
        # Wunsch vom 25.11.2026: Tippen oder Enter auf einen Tag in Woche und Monat öffnet die Seite Tag (nach zeitSpalte, das sonst das Bearbeiten bindet)
        for seite in ("seiten/woche.js", "seiten/monat.js"):
            with self.subTest(seite=seite):
                self.assertRegex(lesen(seite), r"zeitSpalte\(\);[^\n]*zeitTagSprung\(\)")
        sprung = block(lesen("bausteine/tagblatt.js"), "function zeitTagSprung(")
        self.assertIn('zeitAdresse("tag", e.dataset.d)', sprung)
        self.assertIn("zeitVerwerfenOk()", sprung)

    def test_eintrag_blatt(self):
        f = block(lesen("bausteine/tagblatt.js"), "async function eintragBearbeiten(")
        for teil in ("eintragDaten(z, i,", "blockZeileHtml(", "tagPut(datum, daten, z)", "rueckgaengigZeigen(", "formFehler(", "zeitVerwerfenOk()", "tagBearbeiten(datum)"):
            self.assertIn(teil, f)

    def test_hinweis_pause_leer_nur_bei_leerer_pause(self):
        # Hinweis „Pause leer: nach der Pausenregel“ steht nur da, solange das Feld Pause leer ist (beim Öffnen und nach dem Verlassen des Felds)
        f = block(lesen("bausteine/tagblatt.js"), "async function eintragBearbeiten(")
        self.assertIn('id="ei-pause-hinweis"${b.pause ? " hidden" : ""}', f)
        self.assertIn('$("#ei-pause-hinweis").hidden = !!e.value', f)

    def test_nur_die_tageszeile_ist_gewaehlt(self):
        self.assertIn('!e.classList.contains("einzel")', block(lesen("bausteine/zeitnavi.js"), "function zeitMarkieren("))

    def test_routen(self):
        quelle = "".join(open(os.path.join(HIER, "..", "app", "routen", n), encoding="utf-8").read() for n in ("routen_zeiten.py", "routen_bericht.py"))
        self.assertEqual(quelle.count("stempel.mit_eintraegen("), 3)     # Woche, Monat, Monat als JSON, XML und CSV


if __name__ == "__main__":
    unittest.main()
