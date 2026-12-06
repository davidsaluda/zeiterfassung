# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, Team Pflichtpause/Jahreslimit (unabhängig vom Team geschrieben, nur gegen das Verhalten):
Pflichtpause ohne Einträge ganz außerhalb der Regelarbeitszeit, ganze Tage (Urlaub, angespart, Gleittag, Familientag) nur an Werktagen,
Jahreslimit beim Speichern mit Startwerten und „ab“. Grenzfälle: Jahreswechsel, Schaltjahr, Feiertage, Teilzeit/Elternzeit, 0 Minuten,
Mitternacht, Reihenfolge der Einträge; über HTTP: JSON-Kopf, fremde Herkunft, feste Meldung ohne Echo."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from daten import demo, konfig                          # noqa: E402
from kern import regeln                                 # noqa: E402
from kern.regeln import Abschnitt                       # noqa: E402
from kern.zeit import parse_hhmm                        # noqa: E402
from routen import routen_zeiten as rz                  # noqa: E402
import server                                           # noqa: E402
from tests.vorlage import SERVER_TAKT, frisch           # noqa: E402

NEU = date(2031, 3, 4)                                  # Dienstag, nach regeln.KAPPZEIT_AB
ALT = date(2026, 11, 24)                                # Dienstag, zwei Tage vor regeln.KAPPZEIT_AB
STICHTAG = regeln.KAPPZEIT_AB                           # erster Tag mit der neuen Rechnung (Donnerstag)
LEER_START = {"ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}


def eintrag(art, kommen, gehen, hand=0):
    """Roh-Eintrag [Ort, Kommen, Gehen, Pause von Hand, 0] aus hh:mm."""
    return [art, parse_hhmm(kommen), parse_hhmm(gehen, 47), hand, 0]


def netto(eintraege, d=NEU):
    """Summe netto und Kappzeit der Tagesrechnung ohne Freigabe."""
    liste, kapp = regeln.tag_rechnen([list(x) for x in eintraege], d, False)
    return sum(x[4] for x in liste), kapp


class MitStand(unittest.TestCase):
    """Voreinstellungen (06:00–20:00, Tagesgrenze 10:00, über 6:00 30 Minuten) je Test frisch."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen für diesen Test."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()

    def tearDown(self):
        """Schließt den eigenen Stand der Voreinstellungen wieder."""
        self._stand.__exit__(None, None, None)


class GegenPflichtpause(MitStand):
    """Ein Eintrag ganz außerhalb der Regelarbeitszeit verschiebt weder Beginn noch Ende der Pausenrechnung."""

    def test_fall_vor_beginn_aus_dem_auftrag(self):
        self.assertEqual(netto([eintrag("dst", "05:00", "05:30"), eintrag("dst", "08:00", "16:00")]), (450, {"vor": 30, "nach": 0, "ueber": 0}))

    def test_fall_nach_ende_aus_dem_auftrag(self):
        self.assertEqual(netto([eintrag("dst", "08:00", "16:00"), eintrag("dst", "21:00", "22:00")]), (450, {"vor": 0, "nach": 60, "ueber": 0}))

    def test_beide_seiten_ausserhalb(self):
        self.assertEqual(netto([eintrag("ho", "05:00", "05:30"), eintrag("dst", "08:00", "16:00"), eintrag("ho", "21:00", "22:00")]),
                         (450, {"vor": 30, "nach": 60, "ueber": 0}))

    def test_eintrag_endet_genau_am_beginn_zaehlt_als_ausserhalb(self):
        """05:00–06:00 hat 0 Minuten innerhalb: keine Lücke 06:00–08:00."""
        self.assertEqual(netto([eintrag("dst", "05:00", "06:00"), eintrag("dst", "08:00", "16:00")])[0], 450)

    def test_eintrag_beginnt_genau_am_ende_zaehlt_als_ausserhalb(self):
        self.assertEqual(netto([eintrag("dst", "08:00", "16:00"), eintrag("dst", "20:00", "21:00")])[0], 450)

    def test_eintrag_bis_mitternacht(self):
        self.assertEqual(netto([eintrag("dst", "08:00", "16:00"), eintrag("ho", "23:00", "24:00")]), (450, {"vor": 0, "nach": 60, "ueber": 0}))

    def test_reihenfolge_der_liste_egal(self):
        """Die Rechnung sortiert selbst: der Eintrag außerhalb zuletzt in der Liste ändert nichts."""
        self.assertEqual(netto([eintrag("dst", "08:00", "16:00"), eintrag("dst", "05:00", "05:30")]), (450, {"vor": 30, "nach": 0, "ueber": 0}))

    def test_pause_von_hand_am_eintrag_ausserhalb_zaehlt_nicht_an(self):
        """Eine Pause von Hand an einem Eintrag ganz außerhalb hat keine Zeit innerhalb und mindert die Pflichtpause nicht."""
        self.assertEqual(netto([eintrag("dst", "05:00", "05:40", 10), eintrag("dst", "08:00", "16:00")])[0], 450)

    def test_echte_luecke_innerhalb_zaehlt_weiter(self):
        """08:00–12:00 und 12:30–16:30 innerhalb: die Lücke 30 Minuten ist die Pause, dazu ein Eintrag außerhalb ohne Wirkung."""
        self.assertEqual(netto([eintrag("dst", "05:00", "05:30"), eintrag("dst", "08:00", "12:00"), eintrag("dst", "12:30", "16:30")])[0], 480)

    def test_langer_tag_ab_frueh_ohne_luecke_bis_regelzeit(self):
        """07:00–16:30 sind 9:30 innerhalb, Pflichtpause 30 (Voreinstellung); der Eintrag 05:00–05:30 schafft keine Lücke 06:00–07:00, die die Pause deckt."""
        self.assertEqual(netto([eintrag("dst", "05:00", "05:30"), eintrag("dst", "07:00", "16:30")])[0], 540)

    def test_nur_ausserhalb_ergibt_0_minuten(self):
        self.assertEqual(netto([eintrag("dst", "04:00", "05:00"), eintrag("dst", "20:30", "21:00")]), (0, {"vor": 60, "nach": 30, "ueber": 0}))

    def test_stichtag_rechnet_neu(self):
        self.assertEqual(netto([eintrag("dst", "05:00", "05:30"), eintrag("dst", "08:00", "16:00")], STICHTAG)[0], 450)

    def test_alter_tag_rechnet_wie_bisher(self):
        """Vor KAPPZEIT_AB keine Regelzeit: 05:00–16:00 mit Lücke, 30 + 480 Minuten zählen ohne weiteren Abzug."""
        self.assertEqual(netto([eintrag("dst", "05:00", "05:30"), eintrag("dst", "08:00", "16:00")], ALT)[0], 510)


class GegenGanzeTage(MitStand):
    """Speichern ganzer Tage: nur an Werktagen, Jahreslimit wie die Zählung (Startwert, „ab“, nur Werktage)."""

    def setUp(self):
        """Legt eine frische Datenbank an und setzt Familientage für 2039 bis 2041."""
        super().setUp()
        self.db = frisch()
        for j in (2039, 2040, 2041):
            self.db.meta_setzen(f"familientage_{j}", "1")

    def speichern(self, d, art, buendel=None):
        """Ganzer Tag ohne Zeiten über tag_speichern."""
        return rz.tag_speichern(self.db, {"datum": d.isoformat(), "art": art, "ho": "", "dst": ""}, buendel)

    def art_am(self, d):
        """Art des gespeicherten Tages oder None."""
        return next((t.art for t in self.db.tage(d.year) if t.datum == d), None)

    def startwert(self, ab, gleittage):
        """Startwerte mit Gleittagen ab einem Tag setzen."""
        self.db.startwerte_setzen({**LEER_START, "ab": ab.isoformat(), "gleittage": gleittage}, sichern=False)

    def test_sonntag_abgelehnt_und_nichts_geschrieben(self):
        for art in ("urlaub", "gleittag", "familientag"):
            with self.subTest(art=art):
                with self.assertRaises(rz.Fehler):
                    self.speichern(date(2039, 3, 6), art)
                self.assertIsNone(self.art_am(date(2039, 3, 6)))

    def test_feiertage_abgelehnt(self):
        """Neujahr, Karfreitag 2039 (08.04.), 1. Mai und 1. Weihnachtstag (Mo 26.12.2039 ist 2. Weihnachtstag)."""
        for d in (date(2040, 1, 2) - timedelta(days=1), date(2039, 4, 8), date(2041, 5, 1), date(2039, 12, 26)):
            with self.subTest(d=d):
                self.assertFalse(regeln.ist_werktag(d, set()))
                with self.assertRaises(rz.Fehler) as f:
                    self.speichern(d, "gleittag")
                self.assertIn("nur an Werktagen", str(f.exception))

    def test_schalttag_ist_werktag(self):
        self.speichern(date(2040, 2, 29), "urlaub")                     # Mittwoch
        self.assertEqual(self.art_am(date(2040, 2, 29)), "urlaub")

    def test_teilzeit_freier_wochentag_ist_werktag(self):
        """Zählregel Werktag unabhängig von Teilzeit-Arbeitstagen: der Freitag bei Teilzeit Mo–Do nimmt Urlaub an."""
        self.db.abschnitt_speichern(Abschnitt(date(2039, 3, 1), date(2039, 3, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.speichern(date(2039, 3, 11), "urlaub")                     # Freitag
        self.assertEqual(self.art_am(date(2039, 3, 11)), "urlaub")

    def test_elternzeit_wochenende_bleibt_abgelehnt(self):
        self.db.abschnitt_speichern(Abschnitt(date(2039, 3, 1), date(2039, 3, 31), 0.0, "elternzeit"))
        with self.assertRaises(rz.Fehler):
            self.speichern(date(2039, 3, 12), "urlaub")                 # Samstag

    def test_krank_am_samstag_bleibt_speicherbar(self):
        """Nur die Werktag-Arten sind betroffen; Krank darf weiter am Wochenende stehen (zählt dort nur nicht)."""
        self.speichern(date(2039, 3, 12), "krank")
        self.assertEqual(self.art_am(date(2039, 3, 12)), "krank")

    def test_startwert_19_zweiter_gleittag_abgelehnt_erster_steht(self):
        self.startwert(date(2039, 9, 1), 19)
        self.speichern(date(2039, 9, 1), "gleittag")
        with self.assertRaises(rz.Fehler) as f:
            self.speichern(date(2039, 9, 2), "gleittag")
        self.assertIn("schon 20", str(f.exception))
        self.assertEqual((self.art_am(date(2039, 9, 1)), self.art_am(date(2039, 9, 2))), ("gleittag", None))

    def test_startwert_20_gleittag_genau_am_tag_ab_abgelehnt(self):
        self.startwert(date(2039, 9, 1), 20)
        with self.assertRaises(rz.Fehler):
            self.speichern(date(2039, 9, 1), "gleittag")

    def test_jahreswechsel_startwert_gilt_nur_im_eigenen_jahr(self):
        """Startwert 20 im Jahr 2039 sperrt den ersten Gleittag 2040 nicht."""
        self.startwert(date(2039, 9, 1), 20)
        self.speichern(date(2040, 1, 2), "gleittag")
        self.assertEqual(self.art_am(date(2040, 1, 2)), "gleittag")

    def test_jahreswechsel_gleittage_des_vorjahres_zaehlen_nicht(self):
        werktage = [d for d in (date(2039, 11, 1) + timedelta(days=i) for i in range(61)) if regeln.ist_werktag(d, set())]
        for d in werktage[:regeln.gleittage_max(2039)]:
            self.speichern(d, "gleittag")
        self.speichern(date(2040, 1, 2), "gleittag")
        self.assertEqual(self.art_am(date(2040, 1, 2)), "gleittag")

    def test_gleittag_am_spaeter_freien_tag_zaehlt_nicht_aufs_limit(self):
        """Gleittag am Fr 02.09.2039, danach eigener freier Tag: er zählt nicht mehr; mit Startwert 19 geht ein neuer Gleittag."""
        self.speichern(date(2039, 9, 2), "gleittag")
        self.db.jahr_setzen(2039, 30, [date(2039, 9, 2)])
        self.startwert(date(2039, 9, 1), 19)
        self.speichern(date(2039, 9, 5), "gleittag")
        self.assertEqual(self.art_am(date(2039, 9, 5)), "gleittag")

    def test_am_limit_tag_auf_andere_art_aendern_geht(self):
        self.startwert(date(2039, 9, 1), 19)
        self.speichern(date(2039, 9, 1), "gleittag")
        self.speichern(date(2039, 9, 1), "urlaub")
        self.speichern(date(2039, 9, 2), "gleittag")                    # der Gleittag vom 01.09. ist weg, Platz frei
        self.assertEqual(self.art_am(date(2039, 9, 2)), "gleittag")

    def test_buendel_mit_tag_im_anderen_jahr_zaehlt_nicht(self):
        self.startwert(date(2039, 9, 1), 19)
        buendel = []
        self.speichern(date(2038, 12, 30), "gleittag", buendel)
        self.speichern(date(2039, 9, 1), "gleittag", buendel)

    def test_familientag_am_samstag_abgelehnt(self):
        with self.assertRaises(rz.Fehler) as f:
            self.speichern(date(2039, 3, 12), "familientag")
        self.assertIn("nur an Werktagen", str(f.exception))

    def test_familientag_aus_meldet_aktivierung_zuerst(self):
        self.db.meta_setzen("familientage_2039", "0")
        with self.assertRaises(rz.Fehler) as f:
            self.speichern(date(2039, 3, 12), "familientag")
        self.assertIn("nicht aktiviert", str(f.exception))


class GegenDemo(unittest.TestCase):
    """Die Demo darf nach der strengeren Prüfung keine Tage erzeugen, die das Speichern ablehnen würde."""

    def tearDown(self):
        """Setzt die Voreinstellungen zurück."""
        konfig.zuruecksetzen()

    def test_demo_ganze_tage_nur_an_werktagen_und_im_limit(self):
        for samen in range(8):
            with self.subTest(samen=samen):
                db = frisch()
                demo.befuellen(db, date(2031, 6, 18), samen)
                start = db.startwerte_lesen()
                tage = db.tage_alle()
                arten = {t.datum: t.art for t in tage}
                for t in tage:
                    if t.art not in regeln.WERKTAG_ARTEN:
                        continue
                    eigene = set(db.jahr_einstellung(t.datum.year)["eigene_frei"])
                    regeln.ganzen_tag_pruefen(t.datum, t.art, t.ho + t.dst, eigene, db.abschnitte(), arten, start)


class GegenHttp(unittest.TestCase):
    """PUT /api/tag über HTTP: Ablehnung am Wochenende als 400 mit fester Meldung, Schutz der Schreibzugriffe bleibt."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server und räumt den Wegwerf-Ordner weg."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.ordner, ignore_errors=True)

    def senden(self, daten, kopf=None):
        """PUT /api/tag mit JSON; Rückgabe (Status, Text der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("PUT", "/api/tag", body=json.dumps(daten).encode(), headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def tag_da(self, d):
        """Steht für d ein Eintrag in der Datenbank?"""
        return any(t.datum == d for t in self.db.tage(d.year))

    def test_urlaub_am_samstag_400_feste_meldung(self):
        s, text = self.senden({"datum": "2039-03-12", "art": "urlaub", "notiz": "<script>x</script>"})
        self.assertEqual((s, json.loads(text)), (400, {"fehler": regeln.NUR_WERKTAGE.format(name=regeln.ARTEN["urlaub"])}))
        self.assertNotIn("script", text)
        self.assertNotIn("Traceback", text)
        self.assertFalse(self.tag_da(date(2039, 3, 12)))

    def test_ohne_json_kopf_nichts_geschrieben(self):
        s, _ = self.senden({"datum": "2039-03-14", "art": "urlaub"}, {"Content-Type": "text/plain"})
        self.assertNotEqual(s, 200)
        self.assertFalse(self.tag_da(date(2039, 3, 14)))

    def test_fremde_herkunft_nichts_geschrieben(self):
        s, _ = self.senden({"datum": "2039-03-15", "art": "urlaub"}, {"Content-Type": "application/json", "Origin": "http://fremd.example",
                                                                       "Sec-Fetch-Site": "cross-site"})
        self.assertNotEqual(s, 200)
        self.assertFalse(self.tag_da(date(2039, 3, 15)))

    def test_datum_ausserhalb_der_grenzen_abgelehnt(self):
        s, text = self.senden({"datum": "2201-01-02", "art": "urlaub"})
        self.assertEqual(s, 400)
        self.assertNotIn("Traceback", text)

    def test_urlaub_am_werktag_200(self):
        self.assertEqual(self.senden({"datum": "2039-03-16", "art": "urlaub"})[0], 200)
        self.assertTrue(self.tag_da(date(2039, 3, 16)))


if __name__ == "__main__":
    unittest.main()
