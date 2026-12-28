# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Team EINZELN (A1, 25.11.2026), unabhängig vom Bau geschrieben.

Auftrag: Auf der Seite Tag steht jeder Eintrag (auch aus Start/Stopp) einzeln, ist einzeln änderbar, löschbar und hinzufügbar; Woche und Monat
zeigen je Tag eine Zeile; die Summen bleiben unverändert; die Einträge wandern mit der Synchronisierung (Format 8, abwärtskompatibel).
Geprüft werden die Grenzfälle aus CLAUDE.md (Jahreswechsel, Schaltjahr, Feiertag, Teilzeit/Elternzeit, 0 Minuten, Mitternacht) und bei den Routen
die Schutzregeln (JSON-Kopf, Herkunft, Grenzen, Fehler ohne Echo). Handrechnung steht jeweils am Test."""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
import server  # noqa: E402
from daten import konfig, stempel, sync  # noqa: E402
from daten import db as dbmod  # noqa: E402
from kern import bericht  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from routen.eingabe import Fehler  # noqa: E402
from routen.routen_zeiten import tag_speichern  # noqa: E402
from tests.vorlage import frisch, standard_db  # noqa: E402

EINTRAG_FELDER = ("eintraege", "eintraege_pause", "eintraege_summe", "pausen")   # pausen: Leiste der Seite Tag (05.12.2026)


def stempeln(db, art: str, von: datetime, bis: datetime, pause=None) -> None:
    """Start und Stopp der Stempeluhr (Pause None = Pausenregel)."""
    stempel.start(db, art, von)
    stempel.stop(db, bis, pause_min=pause)


def seite_tag(db, d: date) -> dict:
    """Tageszeile zu d, wie GET /api/woche sie für die Seite Tag liefert."""
    j, kw, _ = d.isocalendar()
    return next(z for z in stempel.mit_eintraegen(db, bericht.woche(db, j, kw), "hhmm", seite_tag=True)["tage"] if z["datum"] == d.isoformat())


def kurz(z: dict) -> list:
    """Einträge einer Tageszeile als (Ort, Kommen, Gehen, Dauer)."""
    return [(e["art"], e["kommen"], e["gehen"], e["dauer"]) for e in z.get("eintraege", [])]


def ohne_eintraege(antwort: dict) -> dict:
    """Antwort ohne die Felder der Einträge, ohne „achse“ (Wanduhr-Sprung an Tagen einer Zeitumstellung, seit 30.11.2026) und ohne „stand“ (Fingerabdruck des Tages,
    Durchgang 10) für den Vergleich der Summen."""
    return {**antwort, "tage": [{k: v for k, v in z.items() if k not in EINTRAG_FELDER and k not in ("achse", "stand")} for z in antwort["tage"]]}


class Grenzfaelle(unittest.TestCase):
    """Einträge aus Start/Stopp an Grenztagen."""

    def setUp(self):
        """Setzt die Voreinstellungen zurück, erlaubt Stempeln über Mitternacht ohne Regelarbeitszeit und legt eine frische Datenbank an."""
        konfig.zuruecksetzen()
        konfig.setzen({"stempel_mitternacht": True, "regelzeit_an": False})    # Nachtarbeit: ohne Regelarbeitszeit (sonst Kappzeit nach 20:00)
        self.addCleanup(konfig.zuruecksetzen)
        self.db = frisch()

    def test_jahreswechsel_ueber_mitternacht_bleibt_am_31_12(self):
        # Di 31.12.2030: HO 08:00–12:00 (04:00), HO 22:00–01:00 am 01.01.2031 (03:00); ISO-Woche 2031/1 beginnt Mo 30.12.2030
        stempeln(self.db, "ho", datetime(2030, 12, 31, 8, 0), datetime(2030, 12, 31, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 12, 31, 22, 0), datetime(2031, 1, 1, 1, 0))
        self.assertEqual(kurz(seite_tag(self.db, date(2030, 12, 31))), [("ho", "08:00", "12:00", "04:00"), ("ho", "22:00", "25:00", "03:00")])
        self.assertNotIn("eintraege", seite_tag(self.db, date(2031, 1, 1)))

    def test_jahreswechsel_im_monat_dezember(self):
        stempeln(self.db, "ho", datetime(2030, 12, 31, 8, 0), datetime(2030, 12, 31, 12, 0))
        stempeln(self.db, "dst", datetime(2030, 12, 31, 13, 0), datetime(2030, 12, 31, 14, 0))
        z = next(z for z in stempel.mit_eintraegen(self.db, bericht.monat(self.db, 2030, 12), "hhmm")["tage"] if z["datum"] == "2030-12-31")
        self.assertEqual(len(z["eintraege"]), 2)

    def test_schaltjahr_29_februar(self):
        # Di 29.02.2028: HO 08:00–10:00 und Büro 11:00–12:30 -> 02:00 und 01:30
        stempeln(self.db, "ho", datetime(2028, 2, 29, 8, 0), datetime(2028, 2, 29, 10, 0))
        stempeln(self.db, "dst", datetime(2028, 2, 29, 11, 0), datetime(2028, 2, 29, 12, 30))
        z = seite_tag(self.db, date(2028, 2, 29))
        self.assertEqual(kurz(z), [("ho", "08:00", "10:00", "02:00"), ("dst", "11:00", "12:30", "01:30")])
        self.assertEqual(z["eintraege_summe"], "03:30")

    def test_feiertag_zeigt_die_eintraege(self):
        # Mi 25.12.2030 (1. Weihnachtstag): zwei Einträge stehen einzeln da, wie an einem Arbeitstag
        stempeln(self.db, "ho", datetime(2030, 12, 25, 9, 0), datetime(2030, 12, 25, 10, 0))
        stempeln(self.db, "ho", datetime(2030, 12, 25, 15, 0), datetime(2030, 12, 25, 15, 45))
        self.assertEqual(kurz(seite_tag(self.db, date(2030, 12, 25))), [("ho", "09:00", "10:00", "01:00"), ("ho", "15:00", "15:45", "00:45")])

    def test_teilzeit_abschnitt(self):
        # Di 12.03.2030 (kein Feiertag, nicht Faschingsdienstag), Teilzeit 20 Std./5 Tage -> Soll 04:00, Ist 02:00 + 02:00
        self.db.abschnitt_speichern(Abschnitt(date(2030, 3, 1), date(2030, 3, 31), 20, "teilzeit"))
        stempeln(self.db, "ho", datetime(2030, 3, 12, 8, 0), datetime(2030, 3, 12, 10, 0))
        stempeln(self.db, "dst", datetime(2030, 3, 12, 14, 0), datetime(2030, 3, 12, 16, 0))
        z = seite_tag(self.db, date(2030, 3, 12))
        self.assertEqual(kurz(z), [("ho", "08:00", "10:00", "02:00"), ("dst", "14:00", "16:00", "02:00")])
        self.assertEqual((z["soll_zeit"], z["eintraege_summe"]), ("04:00", "04:00"))

    def test_elternzeit_abschnitt_ohne_stunden(self):
        # Elternzeit mit 0 Wochenstunden: Soll 0, die Einträge bleiben trotzdem einzeln
        self.db.abschnitt_speichern(Abschnitt(date(2030, 3, 1), date(2030, 3, 31), 0, "elternzeit"))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 9, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 10, 0), datetime(2030, 3, 5, 11, 0))
        self.assertEqual(len(seite_tag(self.db, date(2030, 3, 5))["eintraege"]), 2)

    def test_null_minuten_dann_echter_eintrag(self):
        # Start und Stopp in derselben Minute (0 Minuten) und danach 13:00–14:00: nur der echte Eintrag, keine leere Zeile
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 8, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 14, 0))
        self.assertEqual(kurz(seite_tag(self.db, date(2030, 3, 5))), [("ho", "13:00", "14:00", "01:00")])

    def test_genau_bis_mitternacht(self):
        # 22:00 bis 00:00 des Folgetags = 02:00, Gehen „24:00“
        stempeln(self.db, "dst", datetime(2030, 3, 5, 22, 0), datetime(2030, 3, 6, 0, 0))
        self.assertEqual(kurz(seite_tag(self.db, date(2030, 3, 5))), [("dst", "22:00", "24:00", "02:00")])

    def test_ohne_regel_ueber_mitternacht_abgelehnt_und_nichts_verloren(self):
        konfig.setzen({"stempel_mitternacht": False})
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 12, 0))
        stempel.start(self.db, "ho", datetime(2030, 3, 5, 22, 0))
        with self.assertRaises(stempel.StempelFehler):
            stempel.stop(self.db, datetime(2030, 3, 6, 1, 0))
        self.assertEqual(kurz(seite_tag(self.db, date(2030, 3, 5))), [("ho", "08:00", "12:00", "04:00")])

    def test_summen_unveraendert(self):
        # Woche und Monat: mit_eintraegen ändert keinen anderen Wert als die Felder der Einträge
        self.db.tag_setzen(date(2030, 3, 4), 120, 0, "", "")
        stempeln(self.db, "ho", datetime(2030, 3, 4, 8, 0), datetime(2030, 3, 4, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 6, 3), datetime(2030, 3, 5, 12, 13), pause=0)
        stempeln(self.db, "dst", datetime(2030, 3, 5, 17, 36), datetime(2030, 3, 5, 18, 37))
        for roh in (bericht.woche(self.db, 2030, 10), bericht.monat(self.db, 2030, 3)):
            for seite in (False, True):
                with self.subTest(seite_tag=seite):
                    self.assertEqual(ohne_eintraege(stempel.mit_eintraegen(self.db, roh, "hhmm", seite_tag=seite)), roh)


def block(art, kommen, gehen, pause="") -> dict:
    """Ein Block, wie die Seite Tag ihn schickt."""
    return {"art": art, "kommen": kommen, "gehen": gehen, "pause": pause}


class EinzelnAendern(unittest.TestCase):
    """Einzeln ändern, löschen, hinzufügen über PUT /api/tag mit „eintraege“."""

    D = date(2030, 3, 5)

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine frische Datenbank an."""
        self.db = standard_db(self)

    def speichern(self, liste):
        """Speichert die Einträge am Testtag über tag_speichern und liefert die Antwort."""
        return tag_speichern(self.db, {"datum": self.D.isoformat(), "art": "", "eintraege": liste})

    def test_oeffnen_und_speichern_aendert_nichts(self):
        # Einträge der Seite Tag unverändert zurückgeschickt, wie die Oberfläche (bloeckeAusTag: Pause von Hand, „00:00“ = ausdrücklich 0, sonst leer)
        stempeln(self.db, "ho", datetime(2030, 3, 5, 6, 3), datetime(2030, 3, 5, 12, 13), pause=0)
        stempeln(self.db, "dst", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 15, 0))
        vorher = seite_tag(self.db, self.D)
        self.speichern([block(e["art"], e["kommen"], e["gehen"], e["hand"]) for e in vorher["eintraege"]])
        self.assertEqual(seite_tag(self.db, self.D), vorher)

    def test_einen_loeschen(self):
        stempeln(self.db, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 10, 0))
        stempeln(self.db, "dst", datetime(2030, 3, 5, 11, 0), datetime(2030, 3, 5, 12, 0))
        stempeln(self.db, "ho", datetime(2030, 3, 5, 13, 0), datetime(2030, 3, 5, 14, 0))
        self.speichern([block("ho", "08:00", "10:00", "00:00"), block("ho", "13:00", "14:00", "00:00")])
        z = seite_tag(self.db, self.D)
        self.assertEqual(kurz(z), [("ho", "08:00", "10:00", "02:00"), ("ho", "13:00", "14:00", "01:00")])
        self.assertEqual((z["ho"], z["dst"]), ("03:00", ""))

    def test_hinzufuegen_an_tag_mit_zeit_ohne_uhrzeit(self):
        # 02:00 ohne Uhrzeit, dazu Büro 09:00–10:00: Summe 03:00, der Tag ohne Uhrzeit, beide Einträge einzeln
        tag_speichern(self.db, {"datum": self.D.isoformat(), "art": "", "ho": "02:00", "dst": ""})
        self.speichern([{"art": "ho", "dauer": "02:00"}, block("dst", "09:00", "10:00")])
        z = seite_tag(self.db, self.D)
        self.assertEqual(kurz(z), [("ho", "", "", "02:00"), ("dst", "09:00", "10:00", "01:00")])
        self.assertEqual((z["ho"], z["dst"], z["kommen"]), ("02:00", "01:00", ""))

    def test_dauer_ohne_uhrzeit_grenzen(self):
        # 0 Minuten abgelehnt, ab 00:01 erlaubt; über 10 Stunden nur mit Freigabe (wie die Stempeluhr), 24:00 nie
        for dauer, gut in (("00:00", False), ("00:01", True), ("10:00", True), ("10:01", False), ("24:00", False), ("-01:00", False)):
            with self.subTest(dauer=dauer):
                if gut:
                    self.speichern([{"art": "ho", "dauer": dauer}])
                else:
                    with self.assertRaises(Fehler):
                        self.speichern([{"art": "ho", "dauer": dauer}])

    def test_zwei_ohne_uhrzeit_ueber_24_stunden_abgelehnt(self):
        with self.assertRaises(Fehler):
            self.speichern([{"art": "ho", "dauer": "20:00"}, {"art": "dst", "dauer": "05:00"}])
        self.assertFalse([t for t in self.db.tage(2030) if t.datum == self.D])

    def test_fehler_ohne_echo(self):
        boese = "<img src=x onerror=alert(1)>"
        # neue Wege (Stunden ohne Uhrzeit, Ort); Kommen/Gehen melden über kern.zeit.parse_hhmm wie überall in der App die Eingabe mit (nicht Teil von A1)
        for b in ({"art": "ho", "dauer": boese}, {"art": boese, "dauer": "01:00"}, {"art": "ho", "dauer": "01:00", "kommen": boese}):
            with self.subTest(b=str(b)[:30]):
                with self.assertRaises(Fehler) as f:
                    self.speichern([b])
                self.assertNotIn(boese, str(f.exception))


class EintraegeSynchronisiert(unittest.TestCase):
    """Einträge über die Synchronisierung (Format 8) und abwärtskompatibel zu Dateien ohne Einträge."""

    D = date(2030, 3, 5)

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt zwei frische Datenbanken a und b mit fester Gerätekennung an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.a, self.b = frisch(geraet="a" * 16), frisch(geraet="b" * 16)

    def holen(self, nach, von):
        """Packt die Daten des Geräts von als Sync-Paket, liest es wieder und führt es in das Gerät nach zusammen; liefert das Ergebnis."""
        return sync.zusammenfuehren(nach, sync.paket_lesen(sync.paket(von)))

    def test_aenderung_auf_dem_anderen_geraet_kommt_zurueck(self):
        stempeln(self.a, "ho", datetime(2030, 3, 5, 8, 0), datetime(2030, 3, 5, 10, 0))
        stempeln(self.a, "ho", datetime(2030, 3, 5, 11, 0), datetime(2030, 3, 5, 12, 0))
        self.holen(self.b, self.a)
        tag_speichern(self.b, {"datum": self.D.isoformat(), "art": "", "eintraege": [block("ho", "08:00", "10:00", "00:00"), block("dst", "11:00", "12:30", "00:00")]})
        self.holen(self.a, self.b)
        self.assertEqual(kurz(seite_tag(self.a, self.D)), [("ho", "08:00", "10:00", "02:00"), ("dst", "11:00", "12:30", "01:30")])

    def test_datei_format_7_ohne_eintraege_bleibt_lesbar(self):
        # Gerät mit Release 20261125.0025 (Format 7): Tag ohne Einträge; die Seite Tag zeigt ihn als einen Eintrag
        self.a.tag_setzen(self.D, 240, 0, "", "", kommen=480, gehen=720, pause=0)
        p = json.loads(sync.paket(self.a))
        p["format"] = 7
        p["saetze"] = [s for s in p["saetze"] if not str(s.get("schluessel", "")).startswith("eintraege_")]
        sync.zusammenfuehren(self.b, sync.paket_lesen(json.dumps(p).encode()))
        self.assertEqual(kurz(seite_tag(self.b, self.D)), [("ho", "08:00", "12:00", "04:00")])

    def test_neueres_format_abgelehnt(self):
        p = json.loads(sync.paket(self.a))
        p["format"] = sync.FORMAT + 1
        with self.assertRaises(sync.SyncFehler):
            sync.paket_lesen(json.dumps(p).encode())

    def test_schluessel_datum_grenzen(self):
        gut = '[["ho", 480, 720, 0, 240]]'
        for tag, erwartet in (("2028-02-29", True), ("2030-02-29", False), ("1970-01-01", True), ("2200-12-31", True),
                              ("1969-12-31", False), ("2201-01-01", False), ("２０３０-03-05", False), ("2030-03-05\n", False)):
            with self.subTest(tag=tag):
                self.assertEqual(dbmod.meta_eintrag_gueltig("eintraege_" + tag, gut) and bool(dbmod.SYNC_META.fullmatch("eintraege_" + tag)), erwartet)


class Routen(unittest.TestCase):
    """PUT /api/tag mit Einträgen und GET /api/woche über HTTP: Schutzregeln und Antwort."""

    @classmethod
    def setUpClass(cls):
        """Setzt die Voreinstellungen zurück und startet einen Server mit leerer Datenbank auf einem freien Port."""
        konfig.zuruecksetzen()
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server und setzt die Voreinstellungen zurück."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        konfig.zuruecksetzen()

    def senden(self, methode, pfad, koerper=None, kopf=None):
        """Schickt eine rohe Anfrage mit frei gewählten Kopfzeilen und liefert (Status, Körper)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=json.dumps(koerper).encode() if koerper is not None else None, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def put_tag(self, datum, liste, kopf=None):
        """Schickt die Einträge des Tages per PUT /api/tag mit JSON-Kopf und eigener Herkunft (änderbar über kopf) und liefert (Status,
        Körper)."""
        return self.senden("PUT", "/api/tag", {"datum": datum, "art": "", "eintraege": liste},
                           {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}", **(kopf or {})})

    def tag_da(self, datum):
        """Liefert, ob der Tag zum ISO-Datum in der Datenbank steht."""
        return any(t.datum.isoformat() == datum for t in self.db.tage(int(datum[:4])))

    def test_ohne_json_kopf_abgelehnt(self):
        s, _ = self.senden("PUT", "/api/tag", {"datum": "2031-03-04", "art": "", "eintraege": [block("ho", "08:00", "09:00")]}, {"Content-Type": "text/plain"})
        self.assertEqual(s, 415)
        self.assertFalse(self.tag_da("2031-03-04"))

    def test_fremde_herkunft_abgelehnt(self):
        for kopf in ({"Origin": "http://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf=kopf):
                s, _ = self.put_tag("2031-03-05", [block("ho", "08:00", "09:00")], kopf)
                self.assertEqual(s, 403)
                self.assertFalse(self.tag_da("2031-03-05"))

    def test_grenzen(self):
        zu_viele = [block("ho", f"{h:02d}:00", f"{h:02d}:10") for h in range(0, 24)] + [block("ho", f"{h:02d}:20", f"{h:02d}:30") for h in range(0, 24)]
        zu_viele.append(block("ho", "23:40", "23:50"))                       # 49 Blöcke, erlaubt sind 48
        for datum, liste in (("2031-03-06", zu_viele), ("1969-12-31", [block("ho", "08:00", "09:00")]), ("2201-01-01", [block("ho", "08:00", "09:00")]),
                             ("2031-03-07", []), ("2031-03-08", "x")):
            with self.subTest(datum=datum):
                s, _ = self.put_tag(datum, liste)
                self.assertEqual(s, 400)

    def test_fehler_ohne_echo(self):
        boese = "<script>alert(7)</script>"
        s, roh = self.put_tag("2031-03-09", [{"art": "ho", "dauer": boese}])
        self.assertEqual(s, 400)
        self.assertNotIn(b"<script>", roh)
        s, roh = self.senden("GET", "/api/woche/2031/99")
        self.assertEqual(s, 400)
        self.assertNotIn(b"99", roh)

    def test_ein_eintrag_ueber_die_route(self):
        # Di 11.03.2031 (KW 11), ein Eintrag Büro 07:30–16:00 mit Regelpause 00:30 -> 08:00; die Seite Tag bekommt ihn als Eintragszeile
        s, _ = self.put_tag("2031-03-11", [block("dst", "07:30", "16:00")])
        self.assertEqual(s, 200)
        s, roh = self.senden("GET", "/api/woche/2031/11")
        z = next(z for z in json.loads(roh)["tage"] if z["datum"] == "2031-03-11")
        self.assertEqual(kurz(z), [("dst", "07:30", "16:00", "08:00")])


if __name__ == "__main__":
    unittest.main()
