# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kommen, Gehen und Pause je Tag (Auftrag 16.11.2026): Pausen selbst eintragen; die 6-Stunden-Regel bucht ihre Minuten als Pause,
statt sie still abzuziehen. HO und Büro bleiben die reine Arbeitszeit, deshalb rechnet alles andere (Quote, Gleitzeit) unverändert."""
import json
import os
import shutil
import subprocess
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import sync
from daten import konfig
from kern import regeln
import server
from daten import stempel
from daten.db import Db, TAG_FELDER, _tag_gueltig
from tests.vorlage import frisch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.test_pause“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402


def tag(db, d):
    """Liefert den gespeicherten Tag zum Datum."""
    return next(t for t in db.tage(d.year) if t.datum == d)


class Arbeitszeit(unittest.TestCase):
    """Prüft, dass die Pausenregel die Pause bucht und unmögliche Angaben abgelehnt werden."""
    def test_regel_bucht_die_pause(self):
        self.assertEqual(regeln.arbeitszeit(450, 960, None), (30, 480))         # 7:30 bis 16:00: 8:30, Regel 30 Minuten Pause
        self.assertEqual(regeln.arbeitszeit(480, 840, None), (0, 360))          # genau 6 Stunden: keine Pause
        self.assertEqual(regeln.arbeitszeit(480, 865, None), (25, 360))         # 6:25: anteilig 25 Minuten
        self.assertEqual(regeln.arbeitszeit(450, 960, 45), (45, 465))           # eigene Pause ersetzt die Regel
        self.assertEqual(regeln.arbeitszeit(450, 960, 0), (0, 510))             # auch 0 ist eine eigene Angabe

    def test_unmoegliche_angaben(self):
        for kommen, gehen, pause in ((600, 600, None), (700, 600, None), (480, 600, 121), (-5, 600, None), (480, regeln.GEHEN_MAX_MIN + 1, None)):
            with self.assertRaises(ValueError, msg=(kommen, gehen, pause)):
                regeln.arbeitszeit(kommen, gehen, pause)


class Pausenregel(unittest.TestCase):
    """Prüft die Pausenregel: Voreinstellung, zweite Stufe, keine Regel, Gültigkeit ab Datum und unsinnige Stufen."""
    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_voreinstellung_auch_bei_10_stunden_nur_30_minuten(self):
        self.assertEqual([regeln.pause_auto(m) for m in (360, 385, 540, 600, 660)], [0, 25, 30, 30, 30])

    def test_zweite_stufe_einstellbar(self):
        konfig.setzen({"pausen": [["6:00", "0:30"], ["9:00", "0:45"]]})
        self.assertEqual(konfig.CFG["pausen"], [[360, 30], [540, 45]])
        self.assertEqual([regeln.pause_auto(m) for m in (385, 510, 550, 600)], [25, 30, 40, 45])

    def test_keine_regel_keine_pause(self):
        konfig.setzen({"pausen": []})
        self.assertEqual(regeln.pause_auto(600), 0)

    def test_gilt_ab_datum(self):
        konfig.aendern({"pausen": [["6:00", "0:45"]]}, "ab_datum", "2030-01-01")
        self.assertEqual((regeln.pause_auto(480, date(2029, 12, 31)), regeln.pause_auto(480, date(2030, 1, 2))), (30, 45))

    def test_unsinnige_stufen(self):
        for falsch in ([["9:00", "0:30"], ["6:00", "0:45"]], [["6:00", "0:30"], ["9:00", "0:30"]], [["6:00", "3:00"]], [["6", "0:30"]], "6:00=0:30", [[1]] * 5):
            with self.assertRaises(konfig.KonfigFehler, msg=falsch):
                konfig.setzen({"pausen": falsch})


class TagSpeichern(unittest.TestCase):
    """Prüft das Speichern eines Tages mit Kommen, Gehen, Pause und Ort, auch über Mitternacht."""
    def setUp(self):
        """Legt eine frische Testdatenbank und den Testtag 05.03.2030 an."""
        self.db = frisch()
        self.d = date(2030, 3, 5)
        self.addCleanup(konfig.zuruecksetzen)

    @staticmethod
    def nachts():
        """Nachtarbeit: ohne Regelarbeitszeit, sonst verfällt die Zeit nach 20:00 als Kappzeit (seit 25.11.2026)."""
        konfig.setzen({"regelzeit_an": False})

    def speichern(self, **p):
        """Speichert den Testtag mit den übergebenen Feldern über server.tag_speichern."""
        return server.tag_speichern(self.db, {"datum": self.d.isoformat(), "art": "", "notiz": "", **p})

    def test_homeoffice_mit_kommen_gehen(self):
        self.speichern(kommen="7:30", gehen="16:00", ort="ho")
        t = tag(self.db, self.d)
        self.assertEqual((t.ho, t.dst, t.kommen, t.gehen, t.pause), (480, 0, 450, 960, 30))

    def test_eigene_pause_und_dienststelle(self):
        self.speichern(kommen="8:00", gehen="17:00", pause="0:45", ort="dst")
        t = tag(self.db, self.d)
        self.assertEqual((t.ho, t.dst, t.pause), (0, 495, 45))

    def test_beides_teilt_die_arbeitszeit(self):
        self.speichern(kommen="7:00", gehen="15:30", ort="beides", ho="3:00")
        t = tag(self.db, self.d)
        self.assertEqual((t.ho, t.dst, t.pause), (180, 300, 30))
        with self.assertRaises(server.Fehler):
            self.speichern(kommen="7:00", gehen="15:30", ort="beides", ho="9:00")      # mehr HO als Arbeitszeit

    def test_nur_kommen_oder_falscher_ort(self):
        with self.assertRaises(server.Fehler):
            self.speichern(kommen="7:00", ort="ho")
        with self.assertRaises(server.Fehler):
            self.speichern(kommen="7:00", gehen="15:00", ort="garten")
        with self.assertRaises(server.Fehler):
            self.speichern(kommen="15:00", gehen="7:00", ort="ho")

    def test_ohne_uhrzeiten_wie_bisher(self):
        self.speichern(ho="6:00")
        t = tag(self.db, self.d)
        self.assertEqual((t.ho, t.kommen, t.gehen, t.pause), (360, -1, -1, 0))

    def test_gehen_nach_mitternacht_mit_regel_speicherbar(self):
        self.nachts()
        with mock.patch.object(stempel, "ueber_mitternacht", return_value=True) as regel:
            self.speichern(kommen="22:00", gehen="26:00", ort="dst")                # so zeigt die App einen Tag über Mitternacht
        self.assertEqual(tag(self.db, self.d).dst, 240)
        regel.assert_called_with(self.d)                                            # gefragt wird der bearbeitete Tag, wie bei den Blöcken

    def test_gehen_nach_mitternacht_ohne_regel_wie_die_bloecke(self):
        """Regel stempel_mitternacht ab Werk aus: Ein einzelnes Kommen–Gehen endet wie die Blockliste spätestens um 23:59 (Gegenprüfung 24.11.2026).
        24:00 und 26:00 abgelehnt, nichts geschrieben; 23:59 geht, auch am Schalttag und am 31.12."""
        self.nachts()
        for gehen in ("24:00", "26:00", "47:59"):
            with self.subTest(gehen=gehen), self.assertRaisesRegex(server.Fehler, "^" + stempel.GEHEN_NACH_MITTERNACHT + "$"):
                self.speichern(kommen="22:00", gehen=gehen, ort="ho")
        self.assertFalse(self.db.tage(self.d.year))
        for d in (self.d, date(2028, 2, 29), date(2030, 12, 31)):
            server.tag_speichern(self.db, {"datum": d.isoformat(), "art": "", "notiz": "", "kommen": "22:00", "gehen": "23:59", "ort": "ho"})
            self.assertEqual(tag(self.db, d).ho, 119)

    def test_sammel_import_nimmt_alte_tage_ueber_mitternacht(self):
        """Alte Exporte (vor der Regel gestempelt) bleiben importierbar: der Sammel-Import prüft die Regel nicht, der Tag bleibt am Starttag."""
        self.nachts()
        server.tage_import(self.db, {"tage": [{"datum": "2030-12-31", "art": "", "kommen": "22:00", "gehen": "26:00", "ort": "dst"}]})
        self.assertEqual((tag(self.db, date(2030, 12, 31)).dst, tag(self.db, date(2030, 12, 31)).gehen), (240, 1560))
        self.assertFalse(self.db.tage(2031))

    def test_tageszeile_zeigt_die_uhrzeiten(self):
        from kern import bericht
        self.speichern(kommen="7:30", gehen="16:00", ort="ho")
        z = next(x for x in bericht.monat(self.db, 2030, 3)["tage"] if x["datum"] == self.d.isoformat())
        self.assertEqual((z["kommen"], z["gehen"], z["pause"]), ("07:30", "16:00", "00:30"))
        z = next(x for x in bericht.monat(self.db, 2030, 3)["tage"] if x["datum"] == "2030-03-06")
        self.assertEqual((z["kommen"], z["gehen"], z["pause"]), ("", "", ""))

    def test_exporte_haben_kommen_gehen_pause(self):
        from kern import bericht
        from ausgabe import export
        self.speichern(kommen="7:30", gehen="16:00", ort="ho")
        z = next(x for x in export.alle_tage(self.db) if x["datum"] == self.d.isoformat())
        self.assertEqual((z["kommen"], z["gehen"], z["pause"]), ("07:30", "16:00", "00:30"))
        self.assertIn(b"07:30;16:00;00:30", export.tage_csv_monat(export.monat_zeilen(bericht.monat(self.db, 2030, 3))))
        self.assertIn(b"07:30;16:00;00:30", export.tage_csv([z]))

    def test_attest_laesst_die_zeiten_stehen(self):
        self.speichern(kommen="7:00", gehen="10:00", ort="ho", art="krank")              # krank nach drei Stunden nach Hause
        server.attest_fuer_phase(self.db, self.d, "2030-03-06")
        t = tag(self.db, self.d)
        self.assertEqual((t.art, t.ho, t.kommen, t.gehen), ("krank_attest", 180, 420, 600))


class Oberflaeche(unittest.TestCase):
    """Prüft, dass der Tagesdialog Kommen, Gehen, Pause und Ort sendet und wie der Server vorbelegt."""
    def test_dialog_sendet_kommen_gehen_pause_ort(self):
        js = webtext.lesen("app.js")
        for teil in ('id="e-kommen"', 'id="e-gehen"', 'id="e-pause"', 'id: "e-ort"', 'kommen: zeitNorm($("#e-kommen").value)', 'pause: $("#e-pause").dataset.eigen || (', 'ort: artWert("e-ort")', 'id="r-pa${i}"', 'pausenZeilen(', 'id="e-hv"', 'id="e-db"', 'beidesRechnen([minuten(hv), minuten(hb)], [minuten(dv), minuten(db)]', '"m-kal"', 'monatDatum}', "uhrText(z, einzeln)"):
            self.assertIn(teil, js)
        self.assertNotIn("v-von", js)                       # das alte „Von – Bis zur Zeit hinzufügen“ ist ersetzt


    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_vorbelegung_rechnet_wie_der_server(self):
        js = webtext.lesen("app.js")
        zeile = next(z for z in js.splitlines() if z.startswith("const pauseAuto"))
        stufen = [[360, 30], [540, 45]]
        dauern = list(range(300, 700, 7))
        prog = f"const KONFIG = {{pausen: {json.dumps(stufen)}}};\n{zeile}\nconsole.log(JSON.stringify({json.dumps(dauern)}.map(pauseAuto)));"
        aus = json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True).stdout)
        konfig.setzen({"pausen": stufen})
        try:
            self.assertEqual(aus, [regeln.pause_auto(m) for m in dauern])
        finally:
            konfig.zuruecksetzen()


class StempelUhr(unittest.TestCase):
    """Prüft die Stempeluhr mit Pausenregel, Lücken als Pause und über Mitternacht."""
    def setUp(self):
        """Legt eine frische Testdatenbank an und erlaubt Stempeln über Mitternacht."""
        self.db = frisch()
        konfig.setzen({"stempel_mitternacht": True})   # über Mitternacht nur mit der Regel (ab Werk aus, Entscheidung des Entwicklers vom 24.11.2026)
        self.addCleanup(konfig.zuruecksetzen)
        self.d = date(2030, 3, 5)

    def test_kommen_gehen_und_regel_als_pause(self):
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 7, 30))
        r = stempel.stop(self.db, datetime(2030, 3, 5, 16, 0))
        t = tag(self.db, self.d)
        self.assertEqual((t.ho, t.kommen, t.gehen, t.pause, r["pause_min"]), (480, 450, 960, 30, 30))

    def test_zweiter_block_die_luecke_ist_pause(self):
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 7, 30))
        stempel.stop(self.db, datetime(2030, 3, 5, 12, 0))
        stempel.start(self.db, "dst", datetime(2030, 3, 5, 13, 0))
        stempel.stop(self.db, datetime(2030, 3, 5, 16, 0))
        t = tag(self.db, self.d)
        self.assertEqual((t.ho, t.dst, t.kommen, t.gehen, t.pause), (270, 180, 450, 960, 60))

    def test_tag_mit_dauer_ohne_uhrzeit_bekommt_keine_falschen_zeiten(self):
        self.db.tag_setzen(self.d, 60, 0, "", "")
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 14, 0))
        stempel.stop(self.db, datetime(2030, 3, 5, 16, 0))
        t = tag(self.db, self.d)
        self.assertEqual((t.ho, t.kommen, t.gehen), (180, -1, -1))

    def test_ueber_mitternacht(self):
        konfig.setzen({"regelzeit_an": False})          # Nachtarbeit: sonst Kappzeit nach 20:00
        stempel.start(self.db, "dst", datetime(2030, 3, 5, 22, 0))
        stempel.stop(self.db, datetime(2030, 3, 6, 2, 0))
        t = tag(self.db, self.d)
        self.assertEqual((t.dst, t.kommen, t.gehen), (240, 1320, 1560))         # Gehen am Folgetag: 26:00


class Daten(unittest.TestCase):
    """Prüft Umstellung alter Datenbanken, Synchronisierung und Sicherung mit den Uhrzeiten der Tage."""
    def test_alte_datenbank_wird_umgestellt_und_vorher_gesichert(self):
        ordner = tempfile.mkdtemp()
        pfad = os.path.join(ordner, "alt.db")
        Db(pfad).tag_setzen(date(2030, 3, 5), 480, 0, "", "alt")
        con = sqlite3.connect(pfad)
        for spalte in ("kommen", "gehen", "pause"):
            con.execute(f"ALTER TABLE tag DROP COLUMN {spalte}")
        con.commit()
        con.close()
        db = Db(pfad)
        t = tag(db, date(2030, 3, 5))
        self.assertEqual((t.ho, t.notiz, t.kommen, t.gehen, t.pause), (480, "alt", -1, -1, 0))
        self.assertTrue(any(n.startswith("vor-umstellung-") for n in os.listdir(os.path.join(ordner, "sicherung"))))

    def test_sync_nimmt_alte_und_neue_tage(self):
        alt = {"ho": 480, "dst": 0, "art": "", "notiz": "", "konto": 0, "attest": "", "freigabe": 0}
        self.assertEqual(sync._wert_tag("2030-03-05", dict(alt))["kommen"], -1)        # Gerät mit älterer Fassung
        neu = {**alt, "kommen": 450, "gehen": 960, "pause": 30}
        self.assertEqual(sync._wert_tag("2030-03-05", neu)["pause"], 30)
        for falsch in ({**neu, "gehen": 400}, {**neu, "pause": -1}, {**neu, "kommen": "7:30"}):
            with self.assertRaises(ValueError):
                sync._wert_tag("2030-03-05", falsch)
        self.assertEqual(TAG_FELDER[-4:], ("kommen", "gehen", "pause", "befreit"))   # befreit seit 09.12.2026 (Dienstbefreiung)                         # Reihenfolge wie die Parameter von Db._tag_schreiben

    def test_sicherung_prueft_die_zeiten(self):
        gut = {"ho": 480, "dst": 0, "art": "", "notiz": "", "kommen": 450, "gehen": 960, "pause": 30}
        self.assertTrue(_tag_gueltig(gut))
        self.assertTrue(_tag_gueltig({"ho": 480, "dst": 0, "art": "", "notiz": ""}))                # alte Sicherung ohne Spalten
        self.assertFalse(_tag_gueltig({**gut, "gehen": 100}))
        self.assertFalse(_tag_gueltig({**gut, "pause": 9999}))


if __name__ == "__main__":
    unittest.main()
