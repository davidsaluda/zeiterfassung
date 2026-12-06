# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Debugging 29.11.2026, ezurlaub (unabhängig von tests/test_ezurlaub_debug.py, nur Tests, App-Code unverändert):
Regel elternzeit_kuerzen (1/12 je vollem Kalendermonat Elternzeit mit 0 Std., Rest auf ganze Tage aufgerundet, nie über dem Anspruch)
und die Sperre „In der Elternzeit wird kein Urlaub gebraucht.“. Grenzfälle: Jahreswechsel, Schaltjahr, Feiertage, Teilzeit davor und
mittendrin, Regel nur für einen Teil des Jahres, Anspruch 0 und halbe Tage, alte Sync-Dateien, Routen (JSON-Kopf, Origin, Fehler ohne Echo).
Nur erfundene Tage in Temp-Datenbanken, nie die echte Datenbank."""
import http.client
import json
import shutil
import tempfile
import threading
import unittest
from datetime import date

import server
from daten import konfig, sync
from kern import bericht, planung, regeln
from kern import urlaub as ur
from kern.regeln import Abschnitt
from routen import routen_urlaub, routen_zeiten as rz
from routen.eingabe import Fehler
from tests.vorlage import SERVER_TAKT, frisch

SCHALTER = "elternzeit_kuerzen"
SPERRE = "In der Elternzeit wird kein Urlaub gebraucht."


def elternzeit(von: date, bis: date) -> Abschnitt:
    """Abschnitt Elternzeit mit 0 Std. (keine Arbeitstage)."""
    return Abschnitt(von, bis, 0, "elternzeit", "")


class MitRegelnAbWerk(unittest.TestCase):
    """Regeln ab Werk vor und nach jedem Test, damit kein Test den Schalter eines anderen erbt."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)

    def schalter_an(self):
        """Regel rückwirkend an."""
        konfig.aendern({SCHALTER: True}, "rueckwirkend")


class KuerzungImUrlaubsstand(MitRegelnAbWerk):
    """bericht.urlaub_stand mit Elternzeit über Jahresgrenzen, Feiertage und Teilabschnitte."""

    def test_elternzeit_ueber_den_jahreswechsel_kuerzt_beide_jahre_getrennt(self):
        """01.11.2026 bis 28.02.2027: je zwei volle Monate in beiden Jahren, 30 · 10/12 = 25."""
        db = frisch()
        db.abschnitt_speichern(elternzeit(date(2026, 11, 1), date(2027, 2, 28)))
        self.schalter_an()
        for jahr in (2026, 2027):
            with self.subTest(jahr=jahr):
                u = bericht.urlaub_stand(db, jahr)
                self.assertEqual((u["anspruch"], u["elternzeit_kuerzung"], u["erholung"]), (25, 5, 30))

    def test_zwei_abschnitte_genau_an_der_jahresgrenze_zaehlen_je_einen_monat(self):
        """Dezember 2026 und Januar 2027 als getrennte Abschnitte: je 1 Monat, 30 · 11/12 = 27,5 → 28 (zugunsten der Person)."""
        db = frisch()
        db.abschnitt_speichern(elternzeit(date(2026, 12, 1), date(2026, 12, 31)))
        db.abschnitt_speichern(elternzeit(date(2027, 1, 1), date(2027, 1, 31)))
        self.schalter_an()
        self.assertEqual(bericht.urlaub_stand(db, 2026)["anspruch"], 28)
        self.assertEqual(bericht.urlaub_stand(db, 2027)["anspruch"], 28)

    def test_monat_beginnt_an_feiertag_und_endet_am_wochenende_zaehlt_voll(self):
        """Januar 2027: 01.01. Neujahr (Freitag), 31.01. Sonntag. Gezählt werden Kalendermonate, nicht Werktage."""
        self.schalter_an()
        self.assertEqual(ur.elternzeit_monate(2027, [elternzeit(date(2027, 1, 1), date(2027, 1, 31))]), 1)

    def test_schaltjahr_februar_und_maerz(self):
        """2028: Februar hat 29 Tage; 01.02. bis 31.03. sind zwei volle Monate, bis 30.03. nur einer."""
        self.schalter_an()
        self.assertEqual(ur.elternzeit_monate(2028, [elternzeit(date(2028, 2, 1), date(2028, 3, 31))]), 2)
        self.assertEqual(ur.elternzeit_monate(2028, [elternzeit(date(2028, 2, 1), date(2028, 3, 30))]), 1)

    def test_ein_tag_teilzeit_mitten_in_der_elternzeit_bricht_den_monat(self):
        """Ganzes Jahr Elternzeit, am 15.03. ein späterer Abschnitt Teilzeit mit Stunden: März ist kein voller Monat mehr."""
        self.schalter_an()
        a = [elternzeit(date(2027, 1, 1), date(2027, 12, 31)), Abschnitt(date(2027, 3, 15), date(2027, 3, 15), 20, "teilzeit", "Mo,Di,Mi,Do,Fr")]
        self.assertEqual(ur.elternzeit_monate(2027, a), 11)

    def test_teilzeit_davor_kuerzt_nur_die_elternzeit_monate(self):
        """Teilzeit Januar bis Juni, Elternzeit Juli bis Dezember: 6 Monate, 30 · 6/12 = 15."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 6, 30), 20, "teilzeit", "Mo,Di,Mi"))
        db.abschnitt_speichern(elternzeit(date(2027, 7, 1), date(2027, 12, 31)))
        self.schalter_an()
        self.assertEqual(bericht.urlaub_stand(db, 2027)["anspruch"], 15)

    def test_regel_nur_bis_juni_an_kuerzt_nur_sechs_monate(self):
        """Regel rückwirkend an, ab 01.07.2027 wieder aus: bei Elternzeit im ganzen Jahr zählen nur Januar bis Juni."""
        self.schalter_an()
        konfig.aendern({SCHALTER: False}, "ab_datum", "2027-07-01")
        self.assertEqual(ur.elternzeit_monate(2027, [elternzeit(date(2027, 1, 1), date(2027, 12, 31))]), 6)

    def test_ohne_elternzeit_aendert_der_schalter_nichts(self):
        """Mit dem Schalter an, aber ohne Elternzeit-Abschnitt, bleibt der Stand gleich (Rechenwerte unverändert)."""
        db = frisch()
        db.tag_setzen(date(2027, 3, 1), 0, 0, "urlaub", "")
        aus = bericht.urlaub_stand(db, 2027)
        self.schalter_an()
        an = bericht.urlaub_stand(db, 2027)
        for feld in ("anspruch", "rest", "genommen", "uebertrag"):
            self.assertEqual(an[feld], aus[feld], feld)
        self.assertEqual(an["elternzeit_kuerzung"], 0)

    def test_anspruch_null_bleibt_null_ohne_negative_kuerzung(self):
        db = frisch()
        db.abschnitt_speichern(elternzeit(date(2027, 1, 1), date(2027, 6, 30)))
        routen_urlaub.urlaub_speichern(db, {"jahr": 2027, "anspruch": 0, "eigene_frei": []})
        self.schalter_an()
        u = bericht.urlaub_stand(db, 2027)
        self.assertEqual((u["anspruch"], u["elternzeit_kuerzung"]), (0, 0))

    def test_halber_tag_im_anspruch_wird_aufgerundet(self):
        """28,5 Tage, 1 Monat: 28,5 · 11/12 = 26,125 → 27 (aufgerundet, nie unter dem genauen Wert)."""
        self.assertEqual(ur.erholung_gekuerzt(28.5, 1), 27)
        for anspruch in (0, 0.5, 1, 12.5, 24, 28.5, 30, 36):
            for monate in range(13):
                with self.subTest(anspruch=anspruch, monate=monate):
                    g = ur.erholung_gekuerzt(anspruch, monate)
                    self.assertGreaterEqual(g, anspruch * (12 - monate) / 12)
                    self.assertLessEqual(g, anspruch)


class SperreAnRaendern(MitRegelnAbWerk):
    """regeln.ganzen_tag_pruefen: Grenzen der Elternzeit, Feiertag und eigener freier Tag darin."""

    def setUp(self):
        """Legt eine Elternzeit von April bis Juni 2027 als Abschnitt an."""
        super().setUp()
        self.abschnitte = [elternzeit(date(2027, 4, 1), date(2027, 6, 30))]

    def pruefen(self, d: date, art: str = "urlaub", eigene=()):
        """Eingabeprüfung eines ganzen Tags ohne Minuten."""
        regeln.ganzen_tag_pruefen(d, art, 0, set(eigene), self.abschnitte, {})

    def test_erster_und_letzter_tag_der_elternzeit_lehnen_ab(self):
        for d in (date(2027, 4, 1), date(2027, 6, 30)):                   # Donnerstag, Mittwoch
            with self.subTest(d=d), self.assertRaises(konfig.Meldung) as f:
                self.pruefen(d)
            self.assertEqual(str(f.exception), SPERRE)

    def test_feiertag_in_der_elternzeit_meldet_kein_werktag(self):
        """06.05.2027 Christi Himmelfahrt: die Werktag-Meldung bleibt vorrangig, die Sperre doppelt sie nicht."""
        with self.assertRaises(konfig.Meldung) as f:
            self.pruefen(date(2027, 5, 6))
        self.assertEqual(str(f.exception), regeln.NUR_WERKTAGE.format(name=regeln.ARTEN["urlaub"]))

    def test_eigener_freier_tag_in_der_elternzeit_meldet_kein_werktag(self):
        d = date(2027, 5, 12)
        with self.assertRaises(konfig.Meldung) as f:
            self.pruefen(d, eigene=[d])
        self.assertNotEqual(str(f.exception), SPERRE)

    def test_sonderurlaub_und_kind_krank_melden_nur_arbeitstag(self):
        """Ganze Tage nach R5 laufen weiter über „nur an Arbeitstagen“, nicht über die Urlaubssperre."""
        for art in regeln.GANZE_TAGE:
            with self.subTest(art=art), self.assertRaises(konfig.Meldung) as f:
                self.pruefen(date(2027, 5, 12), art)
            self.assertEqual(str(f.exception), regeln.NUR_ARBEITSTAGE.format(name=regeln.ARTEN[art]))

    def test_geplanter_zeitraum_ganz_in_der_elternzeit_traegt_nichts_ein(self):
        db = frisch()
        db.abschnitt_speichern(self.abschnitte[0])
        v = planung.vorschau(db, "urlaub", date(2027, 5, 10), date(2027, 5, 14), date(2027, 1, 4))
        self.assertEqual(v["neu"], [])

    def test_speichern_ueber_die_route_aendert_nichts(self):
        db = frisch()
        db.abschnitt_speichern(self.abschnitte[0])
        with self.assertRaises(Fehler) as f:
            rz.tag_speichern(db, {"datum": "2027-06-30", "art": "gleittag", "ho": "", "dst": ""})
        self.assertEqual(str(f.exception), SPERRE)
        self.assertEqual(db.tage_alle(), [])


class AlteSyncDateien(MitRegelnAbWerk):
    """Format 9: alte Dateien (Format 8) bleiben lesbar, neuere melden „bitte aktualisieren“ (seit 01.12.2026 gilt Format 10, Format 9 bleibt lesbar)."""

    def paket_mit_format(self, fmt: int) -> bytes:
        """Sync-Datei eines Geräts mit Tag, umgeschrieben auf das Format fmt."""
        db = frisch(geraet="c" * 16)
        db.tag_setzen(date(2027, 3, 1), 480, 0, "", "")
        d = json.loads(sync.paket(db).decode("utf-8"))
        d["format"] = fmt
        return json.dumps(d).encode("utf-8")

    def test_format_8_bleibt_lesbar(self):
        self.assertTrue(sync.paket_lesen(self.paket_mit_format(8)))

    def test_format_9_bleibt_lesbar(self):
        self.assertTrue(sync.paket_lesen(self.paket_mit_format(9)))

    def test_neueres_format_meldet_bitte_aktualisieren(self):
        with self.assertRaises(sync.SyncFehler) as f:
            sync.paket_lesen(self.paket_mit_format(sync.FORMAT + 1))
        self.assertEqual(str(f.exception), sync.ZU_NEU)


class Routen(unittest.TestCase):
    """Über den Dienst: Sperre, Feld elternzeit_kuerzung, Regel nur mit JSON-Kopf, von der eigenen Seite, Fehler ohne Echo."""

    @classmethod
    def setUpClass(cls):
        """Setzt die Voreinstellungen zurück und startet einen Server mit Elternzeit April bis Juni 2027 in einem Wegwerf-Ordner."""
        konfig.zuruecksetzen()
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        cls.db.abschnitt_speichern(elternzeit(date(2027, 4, 1), date(2027, 6, 30)))

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server, setzt die Voreinstellungen zurück und räumt den Wegwerf-Ordner weg."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        konfig.zuruecksetzen()
        shutil.rmtree(cls.ordner, ignore_errors=True)

    def anfrage(self, methode, pfad, daten=None, kopf=None):
        """-> (Status, Rohtext der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def schalter(self) -> bool:
        """Liefert den Schalter „Urlaub bei Elternzeit kürzen“ aus GET /api/konfig."""
        return json.loads(self.anfrage("GET", "/api/konfig")[1])["werte"][SCHALTER]

    def test_urlaub_in_der_elternzeit_400_mit_sperre(self):
        s, roh = self.anfrage("PUT", "/api/tag", {"datum": "2027-04-12", "art": "urlaub", "ho": "", "dst": ""})
        self.assertEqual((s, json.loads(roh)), (400, {"fehler": SPERRE}))
        self.assertEqual(self.db.tage(2027), [])

    def test_ungueltiger_wert_ohne_echo_und_ohne_aenderung(self):
        boese = "<script>alert(1)</script>"
        s, roh = self.anfrage("PUT", "/api/konfig", {"werte": {SCHALTER: boese}, "modus": "rueckwirkend"})
        self.assertEqual(s, 400)
        self.assertNotIn("script", roh)
        self.assertNotIn("Traceback", roh)
        self.assertIs(self.schalter(), False)

    def test_regel_nur_mit_json_von_der_eigenen_seite(self):
        daten = {"werte": {SCHALTER: True}, "modus": "rueckwirkend"}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            with self.subTest(kopf=kopf):
                self.assertIn(self.anfrage("PUT", "/api/konfig", daten, kopf)[0], (403, 415))
        self.assertIs(self.schalter(), False)

    def test_schalter_an_zeigt_kuerzung_im_urlaubsstand(self):
        """Elternzeit April bis Juni: 30 · 9/12 = 22,5 → 23, Kürzung 7; der gespeicherte Erholungsurlaub bleibt 30."""
        s, _ = self.anfrage("PUT", "/api/konfig", {"werte": {SCHALTER: True}, "modus": "rueckwirkend"})
        self.addCleanup(konfig.zuruecksetzen)
        self.assertEqual(s, 200)
        s, roh = self.anfrage("GET", "/api/urlaub/2027")
        u = json.loads(roh)
        self.assertEqual((s, u["anspruch"], u["elternzeit_kuerzung"], u["erholung"]), (200, 23, 7, 30))


if __name__ == "__main__":
    unittest.main()
