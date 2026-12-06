# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, Team eingaben2 (unabhängig von tests/test_eingaben2_debug.py): Tagessoll höchstens 24:00 je Arbeitstag,
Bestand an freien Tagen, Gründe beim Sammel-Import, Urlaub im Minus ohne Sperre, Update-Prüfung nach Fehlantwort. Grenzfälle: genau an der Grenze,
Jahreswechsel, Schaltjahr, Feiertag, Teilzeit/Elternzeit, 0 Stunden; Routen: JSON-Kopf, Origin, Grenzen, Fehler ohne Echo.
Alle Werte erfunden; keine echte Datenbank, keine Anfrage ins Netz."""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server                                                               # noqa: E402
from daten import konfig, sicherung, update                                # noqa: E402
from kern import bericht                                                    # noqa: E402
from routen import routen_einstellungen as rein                             # noqa: E402
from routen import routen_zeiten as rz                                      # noqa: E402
from routen.eingabe import Fehler                                          # noqa: E402
from tests.vorlage import frisch                                            # noqa: E402

SAMSTAG = date(2027, 3, 6)
NEUJAHR = date(2028, 1, 1)                      # Samstag und Feiertag
SCHALTTAG = date(2032, 2, 29)                   # Schaltjahr, Sonntag
BOESE = "<script>alert(1)</script>"


class MitStand(unittest.TestCase):
    """Eigene Regeln (Voreinstellungen) und eine Wegwerf-Datenbank je Test."""

    def setUp(self):
        """Öffnet einen eigenen Stand der Voreinstellungen und legt eine frische Datenbank an."""
        self._stand = konfig.eigener_stand()
        self._stand.__enter__()
        self.db = frisch()

    def tearDown(self):
        """Schließt den eigenen Stand der Voreinstellungen wieder."""
        self._stand.__exit__(None, None, None)


class TagessollGegen(MitStand):
    """Wochenstunden / Arbeitstage höchstens 24:00 (TAGESSOLL_MAX); Meldung am Feld (beginnt mit „Wochenstunden“), nichts geändert."""

    def test_grenze_ist_24_stunden(self):
        self.assertEqual(konfig.TAGESSOLL_MAX, 1440)

    def test_genau_24_auf_einem_tag_erlaubt(self):
        konfig.aendern({"wochenstunden": 24, "arbeitstage": "Mo"}, "rueckwirkend")
        self.assertEqual((konfig.CFG["wochenstunden"], konfig.CFG["arbeitstage"]), (24, "Mo"))

    def test_eine_minute_ueber_24_abgelehnt(self):
        with self.assertRaisesRegex(konfig.KonfigFehler, "^Wochenstunden"):
            konfig.aendern({"wochenstunden": 24 + 1 / 60, "arbeitstage": "Mo"}, "rueckwirkend")
        self.assertEqual(konfig.CFG["wochenstunden"], 40)

    def test_60_stunden_auf_drei_tagen_erlaubt(self):
        """20:00 je Tag liegt über der Tagesgrenze 10:00, aber unter 24:00: erlaubt (Grenze ist nicht die Tagesgrenze)."""
        konfig.aendern({"wochenstunden": 60, "arbeitstage": "Mo,Mi,Fr"}, "rueckwirkend")
        self.assertEqual(konfig.CFG["wochenstunden"], 60)

    def test_doppelte_tage_zaehlen_einmal(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.aendern({"wochenstunden": 30, "arbeitstage": "Mo,Mo"}, "rueckwirkend")

    def test_ab_datum_jahreswechsel_gegen_version_des_tages(self):
        """Ab 01.01.2028 nur noch Mo,Di; 50 Std. ab dem Jahreswechsel wären 25:00 je Tag, am 31.12.2027 noch nicht."""
        konfig.aendern({"wochenstunden": 40, "arbeitstage": "Mo,Di"}, "ab_datum", NEUJAHR.isoformat())
        with self.assertRaisesRegex(konfig.KonfigFehler, "^Wochenstunden"):
            konfig.aendern({"wochenstunden": 50}, "ab_datum", NEUJAHR.isoformat())
        konfig.aendern({"wochenstunden": 50}, "ab_datum", "2027-12-31")
        self.assertEqual(konfig.fuer(date(2027, 12, 31))["wochenstunden"], 50)
        self.assertEqual(konfig.fuer(NEUJAHR)["wochenstunden"], 40)

    def test_ab_datum_schalttag(self):
        with self.assertRaises(konfig.KonfigFehler):
            konfig.aendern({"wochenstunden": 49, "arbeitstage": "Mo,Di"}, "ab_datum", SCHALTTAG.isoformat())
        konfig.aendern({"wochenstunden": 48, "arbeitstage": "Mo,Di"}, "ab_datum", SCHALTTAG.isoformat())
        self.assertEqual(konfig.fuer(SCHALTTAG)["arbeitstage"], "Mo,Di")

    def test_abgelehnt_laesst_alle_versionen_stehen(self):
        konfig.aendern({"arbeitstage": "Mo,Di"}, "ab_datum", "2030-01-01")
        vorher = json.dumps(konfig.VERSIONEN, sort_keys=True, default=str)
        with self.assertRaises(konfig.KonfigFehler):
            konfig.aendern({"wochenstunden": 50}, "ueberall")
        self.assertEqual(json.dumps(konfig.VERSIONEN, sort_keys=True, default=str), vorher)

    def test_abschnitt_teilzeit_genau_grenze_und_darueber(self):
        basis = {"von": "2027-07-01", "bis": "2027-12-31", "art": "teilzeit", "arbeitstage": "Do"}
        self.assertTrue(rein.abschnitt_speichern(self.db, {**basis, "wochenstunden": 24})["ok"])
        with self.assertRaisesRegex(Fehler, "^Wochenstunden"):
            rein.abschnitt_speichern(self.db, {**basis, "von": "2028-01-01", "bis": "2028-06-30", "wochenstunden": 24.5})

    def test_abschnitt_doppelte_tage(self):
        with self.assertRaises(Fehler):                               # doppelte Tage lehnt schon arbeitstage_lesen ab
            rein.abschnitt_speichern(self.db, {"von": "2027-07-01", "bis": "2027-07-31", "art": "teilzeit", "arbeitstage": "Mo,Mo",
                                               "wochenstunden": 30})

    def test_abschnitt_weg1_jahreswechsel_nimmt_tage_am_von(self):
        """Ohne Arbeitstage gilt die Regel am Tag „von“: am 31.12.2027 fünf Tage (10:00), ab 01.01.2028 zwei Tage (25:00)."""
        konfig.aendern({"arbeitstage": "Mo,Di", "wochenstunden": 20}, "ab_datum", NEUJAHR.isoformat())
        self.assertTrue(rein.abschnitt_speichern(self.db, {"von": "2027-12-31", "bis": "2027-12-31", "art": "teilzeit", "wochenstunden": 50})["ok"])
        with self.assertRaisesRegex(Fehler, "^Wochenstunden"):
            rein.abschnitt_speichern(self.db, {"von": NEUJAHR.isoformat(), "bis": "2028-01-31", "art": "teilzeit", "wochenstunden": 50})

    def test_abschnitt_elternzeit_0_stunden_schaltjahr(self):
        for tage in ("", "Mo", "Mo,Di,Mi,Do,Fr"):
            with self.subTest(tage=tage):
                self.assertTrue(rein.abschnitt_speichern(self.db, {"von": "2032-02-01", "bis": SCHALTTAG.isoformat(), "art": "elternzeit",
                                                                   "arbeitstage": tage, "wochenstunden": 0})["ok"])

    def test_abschnitt_teilzeit_in_elternzeit_ueber_grenze(self):
        with self.assertRaisesRegex(Fehler, "^Wochenstunden"):
            rein.abschnitt_speichern(self.db, {"von": "2027-01-01", "bis": "2027-03-31", "art": "elternzeit", "arbeitstage": "Mo",
                                               "wochenstunden": 30})

    def test_profil_import_genau_grenze_erlaubt(self):
        datei = {"zeiterfassung_profil": konfig.PROFIL_DATEI_FORMAT, "name": "Zwei lange Tage", "werte": {"wochenstunden": 48, "arbeitstage": "Mo,Di"}}
        konfig.profil_importieren(self.db, datei)
        self.assertIn("Zwei lange Tage", json.dumps(konfig.profile(self.db), ensure_ascii=False))

    def test_profil_import_nur_wochenstunden_gegen_standard_tage(self):
        """Fehlen die Arbeitstage in der Datei, gelten die Voreinstellungen (Mo–Fr): 60 Std. sind dann 12:00 je Tag und erlaubt."""
        datei = {"zeiterfassung_profil": konfig.PROFIL_DATEI_FORMAT, "name": "Nur Stunden", "werte": {"wochenstunden": 60}}
        konfig.profil_importieren(self.db, datei)


class BestandGegen(MitStand):
    """Bestand einer Werktag-Art an freiem Tag: mit derselben Art unverändert speicherbar; die übrigen Prüfungen gelten weiter."""

    def speichern(self, d: date, **p):
        """Speichert den Tag über tag_speichern mit leeren Feldern plus den Angaben aus p und liefert die Antwort."""
        return rz.tag_speichern(self.db, {"datum": d.isoformat(), "ho": "", "dst": "", "art": "", **p})

    def tag(self, d: date):
        """Liefert den gespeicherten Tag oder None."""
        return next((t for t in self.db.tage(d.year) if t.datum == d), None)

    def test_bestand_am_schalttag(self):
        self.db.tag_setzen(SCHALTTAG, 0, 0, "urlaub", "")
        self.speichern(SCHALTTAG, art="urlaub", notiz="neu")
        self.assertEqual((self.tag(SCHALTTAG).art, self.tag(SCHALTTAG).notiz), ("urlaub", "neu"))

    def test_bestand_neujahr_zaehlt_nicht(self):
        self.db.tag_setzen(NEUJAHR, 0, 0, "urlaub", "")
        self.speichern(NEUJAHR, art="urlaub")
        self.assertEqual(bericht.urlaub_stand(self.db, 2028)["genommen"], 0)

    def test_bestand_eigener_freier_tag(self):
        """Ein Werktag, der später als eigener freier Tag eingetragen wurde, behält seinen Urlaubstag."""
        d = date(2027, 3, 3)                                          # Mittwoch
        self.db.tag_setzen(d, 0, 0, "urlaub", "")
        self.db.jahr_setzen(2027, 30, [d])
        self.speichern(d, art="urlaub")
        self.assertEqual(self.tag(d).art, "urlaub")

    def test_neu_gleittag_am_feiertag_abgelehnt(self):
        with self.assertRaises(Fehler):
            self.speichern(NEUJAHR, art="gleittag")
        self.assertIsNone(self.tag(NEUJAHR))

    def test_bestand_urlaub_wird_gleittag_abgelehnt(self):
        self.db.tag_setzen(SCHALTTAG, 0, 0, "urlaub", "")
        with self.assertRaises(Fehler):
            self.speichern(SCHALTTAG, art="gleittag")
        self.assertEqual(self.tag(SCHALTTAG).art, "urlaub")

    def test_bestand_zu_arbeitstag_ohne_zeit_ist_leeren(self):
        self.db.tag_setzen(NEUJAHR, 0, 0, "gleittag", "")
        self.speichern(NEUJAHR)
        self.assertIn(getattr(self.tag(NEUJAHR), "art", ""), ("", None))

    def test_werktag_urlaub_zaehlt_weiter(self):
        self.speichern(date(2027, 3, 1), art="urlaub")
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["genommen"], 1)


class UrlaubImMinusGegen(MitStand):
    """Erholungsurlaub über den Anspruch: keine Sperre (Vorgriff), Rest wird negativ (die Seite zeigt dann .ur-minus)."""

    def test_31_tag_wird_gespeichert(self):
        d, n = date(2027, 2, 1), 0                                    # Feb./März 2027 ohne Feiertage
        while n < 30:
            if d.weekday() < 5:
                self.db.tag_setzen(d, 0, 0, "urlaub", "")
                n += 1
            d += timedelta(days=1)
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["rest"], 0)
        rz.tag_speichern(self.db, {"datum": "2027-03-15", "ho": "", "dst": "", "art": "urlaub"})
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["rest"], -1)

    def test_hinweis_erst_unter_null(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "web", "darstellung.js"),
                  encoding="utf-8") as datei:                         # seit Runde 2 gemeinsam für Seite Urlaub und Tag-Blatt
            quelle = datei.read()
        self.assertIn("u.rest < 0 ?", quelle)
        self.assertIn("ur-minus", quelle)


class SammelImportGegen(MitStand):
    """tage_import: Gründe je Tag, höchstens IMPORT_GRUENDE_MAX, ohne Echo; nichts gespeichert."""

    def import_fehler(self, tage):
        """Führt den Sammel-Import der Tage aus und liefert den erwarteten Fehler."""
        with self.assertRaises(Fehler) as f:
            rz.tage_import(self.db, {"tage": tage})
        return f.exception

    def test_leere_liste_ok(self):
        self.assertEqual(rz.tage_import(self.db, {"tage": []}), {"ok": True, "tage": 0})

    def test_genau_50_und_51(self):
        samstage = [{"datum": (date(2027, 1, 2) + timedelta(days=7 * i)).isoformat(), "art": "urlaub"} for i in range(51)]
        self.assertEqual(len(self.import_fehler(samstage[:50]).zusatz["abgelehnt"]), 50)
        e = self.import_fehler(samstage)
        self.assertEqual((e.zusatz["anzahl_abgelehnt"], len(e.zusatz["abgelehnt"])), (51, 50))
        self.assertEqual(e.kennung, rz.IMPORT_KENNUNG)

    def test_jahreswechsel_und_schalttag_mit_datum(self):
        e = self.import_fehler([{"datum": "2027-12-31", "art": "", "dst": "08:00"}, {"datum": NEUJAHR.isoformat(), "art": "urlaub"},
                                {"datum": SCHALTTAG.isoformat(), "art": "gleittag"}])
        self.assertEqual([(g["nr"], g["datum"]) for g in e.zusatz["abgelehnt"]], [(1, "2028-01-01"), (2, "2032-02-29")])
        self.assertFalse(self.db.tage(2027))

    def test_kein_echo_in_grund_und_text(self):
        tage = [{"datum": "2027-02-30" + BOESE, "art": ""}, {"datum": "1969-12-31", "art": ""}, {"datum": "2027-03-01", "art": BOESE},
                {"datum": "2027-03-02", "art": "", "ho": BOESE}, {"datum": "2027-03-03", "art": "", "dst": "99:99"}]
        e = self.import_fehler(tage)
        text = json.dumps({"f": str(e), **e.zusatz}, ensure_ascii=False)
        for wort in ("script", "<", "2027-02-30", "99:99"):
            self.assertNotIn(wort, text)
        self.assertEqual(e.zusatz["anzahl_abgelehnt"], 5)
        self.assertTrue(all(len(g["grund"]) <= rz.IMPORT_GRUND_MAX for g in e.zusatz["abgelehnt"]))

    def test_form_fehler_ohne_liste_der_gruende(self):
        for tage in ([1], [{"datum": "2027-03-01", "art": "angespart"}]):
            with self.subTest(tage=tage):
                self.assertEqual(self.import_fehler(tage).zusatz, {})

    def test_mitternacht_ueber_tagesgrenze_mit_grund(self):
        """Ein Tag mit 24:00 Arbeitszeit ist zu voll; Grund steht da, der gültige Nachbartag wird nicht gespeichert."""
        e = self.import_fehler([{"datum": "2027-03-01", "art": "", "dst": "08:00"}, {"datum": "2027-03-02", "art": "", "dst": "24:00"}])
        self.assertEqual([g["nr"] for g in e.zusatz["abgelehnt"]], [1])
        self.assertFalse(self.db.tage(2027))


class UpdateGegen(unittest.TestCase):
    """Nur eine gültige Antwort setzt die 30 Tage; Fehlantwort oder keine Verbindung: morgen wieder, heute nicht noch einmal."""

    def setUp(self):
        """Legt einen Temp-Ordner an und setzt die Zahl der Abfragen auf 0."""
        self.ordner = tempfile.mkdtemp()
        self.aufrufe = 0

    def fragen(self, heute, antwort=(503, b"")):
        """Lässt die Update-Prüfung am Tag heute mit der vorgegebenen Antwort laufen und liefert die Geräte-Datei danach."""
        def anfrage(_adresse):
            """Zählt die Abfrage und liefert die vorgegebene Antwort oder wirft sie."""
            self.aufrufe += 1
            if isinstance(antwort, Exception):
                raise antwort
            return antwort
        update.pruefen(self.ordner, heute, anfrage=anfrage)
        return sicherung.geraet_lesen(self.ordner)

    def test_fehlantworten_setzen_keine_30_tage(self):
        for status in (404, 500, 503, 403):
            with self.subTest(status=status):
                self.setUp()
                g = self.fragen(date(2027, 12, 31), (status, b'{"tag_name": "v20990101.0000"}'))
                self.assertFalse(g.get("update_zuletzt"))
                self.assertTrue(update.faellig(g, NEUJAHR))

    def test_ohne_verbindung_morgen_wieder(self):
        g = self.fragen(date(2027, 12, 31), OSError("weg"))
        self.assertFalse(update.faellig(g, date(2027, 12, 31)))
        self.assertTrue(update.faellig(g, NEUJAHR))

    def test_am_selben_tag_nur_ein_versuch(self):
        self.fragen(date(2027, 6, 1))
        self.fragen(date(2027, 6, 1))
        self.assertEqual(self.aufrufe, 1)

    def test_fehlantwort_dann_erfolg_am_naechsten_tag(self):
        self.fragen(date(2027, 12, 31))
        g = self.fragen(NEUJAHR, (200, b'{"tag_name": "v20990101.0000"}'))
        self.assertEqual(g["update_zuletzt"], NEUJAHR.isoformat())
        self.assertEqual(self.aufrufe, 2)

    def test_30_tage_ueber_den_schalttag(self):
        g = self.fragen(date(2032, 2, 15), (200, b'{"tag_name": "v20990101.0000"}'))
        self.assertFalse(update.faellig(g, date(2032, 3, 15)))
        self.assertTrue(update.faellig(g, date(2032, 3, 16)))

    def test_fehlantwort_nach_altem_erfolg_morgen_wieder(self):
        sicherung.geraet_aendern(self.ordner, update_zuletzt="2027-01-01", update_neueste="20270101.0000")
        g = self.fragen(date(2027, 3, 1))
        self.assertEqual(g["update_zuletzt"], "2027-01-01")
        self.assertTrue(update.faellig(g, date(2027, 3, 2)))

    def test_abgeschaltet_fragt_nie(self):
        sicherung.geraet_aendern(self.ordner, update_pruefen=False)
        self.fragen(date(2027, 6, 1))
        self.assertEqual(self.aufrufe, 0)


class RoutenGegen(unittest.TestCase):
    """Über den Server: Ablehnungen ändern nichts, Schreiben nur mit JSON-Kopf und von der eigenen Seite, Fehler ohne Echo."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank auf einem freien Port."""
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def js(self, methode, pfad, daten=None, kopf=None):
        """Schickt eine Anfrage (ab Werk mit JSON-Kopf) und liefert (Status, JSON-Körper oder leeres Wörterbuch)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            roh = r.read()
            try:
                return r.status, json.loads(roh)
            except ValueError:
                return r.status, {}
        finally:
            c.close()

    def test_konfig_ueber_grenze_400_am_feld_nichts_geaendert(self):
        vorher = self.js("GET", "/api/konfig")[1]
        s, a = self.js("PUT", "/api/konfig", {"werte": {"wochenstunden": 50, "arbeitstage": "Mo,Di"}, "modus": "rueckwirkend"})
        self.assertEqual((s, a), (400, {"fehler": konfig.TAGESSOLL_FEHLER}))
        self.assertEqual(self.js("GET", "/api/konfig")[1], vorher)

    def test_abschnitt_ueber_grenze_400_ohne_echo(self):
        s, a = self.js("POST", "/api/abschnitt", {"von": "2027-01-01", "bis": "2027-01-31", "art": "teilzeit", "arbeitstage": "Mo",
                                                  "wochenstunden": 25, "notiz": BOESE})
        self.assertEqual(s, 400)
        self.assertTrue(a["fehler"].startswith("Wochenstunden"))
        self.assertNotIn("script", json.dumps(a))
        self.assertEqual(self.js("GET", "/api/abschnitte")[1].get("abschnitte", self.js("GET", "/api/abschnitte")[1]) or [], [])

    def test_schreiben_nur_json_und_eigene_seite(self):
        faelle = (("PUT", "/api/konfig", {"werte": {"wochenstunden": 20}}),
                  ("POST", "/api/abschnitt", {"von": "2027-01-01", "bis": "2027-01-31", "art": "teilzeit", "wochenstunden": 20}),
                  ("POST", "/api/tage", {"tage": [{"datum": "2027-03-01", "art": "", "dst": "08:00"}]}))
        for methode, pfad, daten in faelle:
            for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Origin": "https://boese.example"},
                         {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}):
                with self.subTest(pfad=pfad, kopf=kopf):
                    self.assertIn(self.js(methode, pfad, daten, kopf)[0], (403, 415))
        self.assertEqual(self.db.tage(2027), [])

    def test_sammel_import_antwort_form(self):
        s, a = self.js("POST", "/api/tage", {"tage": [{"datum": NEUJAHR.isoformat(), "art": "urlaub"}, {"datum": BOESE, "art": ""}]})
        self.assertEqual(s, 400)
        self.assertEqual(a["kennung"], rz.IMPORT_KENNUNG)
        self.assertEqual(a["anzahl_abgelehnt"], 2)
        self.assertEqual(set(a), {"fehler", "kennung", "anzahl_abgelehnt", "abgelehnt"})
        for g in a["abgelehnt"]:
            self.assertLessEqual(set(g), {"nr", "datum", "grund"})
        self.assertNotIn("script", json.dumps(a))
        self.assertNotIn("Traceback", json.dumps(a))

    def test_sammel_import_zu_lang(self):
        s, a = self.js("POST", "/api/tage", {"tage": [{}] * 20001})
        self.assertEqual(s, 400)
        self.assertNotIn("abgelehnt", a)


if __name__ == "__main__":
    unittest.main()
