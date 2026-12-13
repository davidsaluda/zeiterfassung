# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Brückentage neu (Auftrag 05.12.2026, unabhängig vom bauenden Team): jeder Vorschlag aus bericht.brueckentage und GET /api/urlaub/<J>
trägt zusätzlich name, sterne (1–3) und status; schon belegte Vorschläge fehlen (seit 06.12.2026, Klasse Belegt). Urlaubstage und freie Tage stehen in den alten Feldern tage und frei
(Abweichung vom Auftrag: keine doppelten Felder urlaub_tage/frei_tage). Die alten Felder bleiben (rückwärts verträglich).
Annahmen, wo der Auftrag nur ein Beispiel nennt: Status-Texte enthalten „vorbei“ bzw. „rest“ (Resturlaub), sonst gilt der Vorschlag
als offen; Sterne seit 13.12.2026 nach geschenkten Tagen je Urlaubstag (Entscheidung des Entwicklers: geschenkt >= Urlaubstage drei,
2 × geschenkt >= Urlaubstage zwei, sonst einer; vorher freie Tage je Urlaubstag, >= 4 drei, >= 3 zwei).
Kalender Bayern ab Werk (Schaltjahr 2028): Hl. Drei Könige Do 06.01., Ostern 16.04., Christi Himmelfahrt Do 25.05., Weihnachten Mo 25./Di 26.12.,
Neujahr Mo 01.01.2029."""
import json
import os
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta

from kern import bericht
from kern.regeln import Abschnitt
from tests import vorlage  # noqa: E402

HEUTE_2028 = date(2027, 11, 26)       # Stichtag vor dem Jahr 2028: alle Vorschläge liegen in der Zukunft
STERNE_ZWEI_TEILER = 2                # ab einem geschenkten Tag je Urlaubstag drei Sterne, ab einem je zwei Urlaubstage zwei, sonst einer
NEUE_FELDER = ("name", "sterne", "status")
ALTE_FELDER = ("urlaub", "von", "bis", "tage", "frei", "anlass", "text")


def status(v) -> str:
    """Status eines Vorschlags klein geschrieben (leer, wenn das Feld fehlt)."""
    return str(v.get("status", "")).lower()


def vorbei(v) -> bool:
    """Steht der Vorschlag als „vorbei“?"""
    return "vorbei" in status(v)


def ueber_rest(v) -> bool:
    """Steht der Vorschlag als „mehr als dein Resturlaub“?"""
    return "rest" in status(v)


def erwartete_sterne(geschenkt: int, tage: int) -> int:
    """Sterne nach geschenkten Tagen je Urlaubstag (Entscheidung des Entwicklers 13.12.2026)."""
    return 3 if geschenkt >= tage else 2 if STERNE_ZWEI_TEILER * geschenkt >= tage else 1


class Basis(unittest.TestCase):
    """Leere Temp-Datenbank, Voreinstellungen ab Werk (Bayern)."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine Temp-Datenbank an."""
        self.db = vorlage.standard_db(self)

    def vorschlaege(self, j=2028, heute=HEUTE_2028) -> list:
        """Alle Vorschläge des Jahres j am Tag heute."""
        return bericht.brueckentage(self.db, j, heute)

    def finde(self, erster: str, j=2028, heute=HEUTE_2028):
        """Der Vorschlag mit dem ersten Urlaubstag erster, sonst None."""
        return next((v for v in self.vorschlaege(j, heute) if v["urlaub"][0] == erster), None)

    def urlaub(self, tage, art="urlaub"):
        """Trägt die Tage (ISO) als ganzen Abwesenheitstag ein."""
        for d in tage:
            self.db.tag_setzen(date.fromisoformat(d), 0, 0, art, "")


class Felder(Basis):
    """Neue Felder je Vorschlag, alte bleiben."""

    def test_alte_und_neue_felder_vorhanden(self):
        """Jeder Vorschlag 2028 hat die alten Felder (API rückwärts verträglich) und die neuen."""
        r = self.vorschlaege()
        self.assertTrue(r)
        for v in r:
            with self.subTest(v=v.get("text")):
                for f in ALTE_FELDER + NEUE_FELDER:
                    self.assertIn(f, v)

    def test_zahlen_passen_zu_den_alten_feldern(self):
        """tage = Anzahl Urlaubstage, frei = Tage von bis bis."""
        for v in self.vorschlaege():
            with self.subTest(v=v["text"]):
                frei = (date.fromisoformat(v["bis"]) - date.fromisoformat(v["von"])).days + 1
                self.assertEqual((v["tage"], v["frei"]), (len(v["urlaub"]), frei))

    def test_name_ist_ein_benannter_tag_im_zeitraum(self):
        """name ist nicht leer, ohne HTML und einer der Namen aus anlass."""
        for v in self.vorschlaege():
            with self.subTest(v=v["text"]):
                self.assertTrue(v["name"])
                self.assertNotIn("<", v["name"])
                self.assertIn(v["name"], v["anlass"].split(", "))

    def test_name_himmelfahrt(self):
        """Fr 26.05.2028: Hauptname „Christi Himmelfahrt“."""
        self.assertEqual(self.finde("2028-05-26")["name"], "Christi Himmelfahrt")

    def test_name_drei_koenige(self):
        """Fr 07.01.2028: Hauptname „Heilige Drei Könige“."""
        self.assertEqual(self.finde("2028-01-07")["name"], "Heilige Drei Könige")

    def name_von(self, urlaub: list, j: int, heute: date) -> str:
        """Name des Vorschlags mit genau diesen Urlaubstagen (ISO); der Vorschlag muss es geben."""
        v = next((v for v in self.vorschlaege(j, heute) if v["urlaub"] == urlaub), None)
        self.assertIsNotNone(v, urlaub)
        return v["name"]

    def test_name_jahreswechsel_naechster_benannter_tag(self):
        """Mo 04.–Di 05.01.2027 (frei ab Silvester 31.12.2026 bis 06.01.): der Name ist der Tag, den die Brücke spart, nicht der erste."""
        self.assertEqual(self.name_von(["2027-01-04", "2027-01-05"], 2027, date(2026, 12, 1)), "Heilige Drei Könige")

    def test_name_naechster_vor_dem_ersten_urlaubstag(self):
        """Mo 10.–Do 13.04.2028: Karfreitag (14.04.) liegt näher als Ostermontag; Di 18.–Fr 21.04.: Ostermontag näher als Karfreitag."""
        self.assertEqual(self.name_von([f"2028-04-{t}" for t in range(10, 14)], 2028, HEUTE_2028), "Karfreitag")
        self.assertEqual(self.name_von([f"2028-04-{t}" for t in range(18, 22)], 2028, HEUTE_2028), "Ostermontag")

    def test_name_gleichstand_der_spaetere(self):
        """Mi 12.–Do 13. und Di 18.–Fr 21.04.2028 (Mo 10. und Di 11. eigene freie Tage, damit es höchstens 6 Urlaubstage sind, seit 06.12.2026):
        Karfreitag und Ostermontag liegen beide zwischen den Urlaubstagen, der spätere gilt."""
        self.db.jahr_setzen(2028, 30, [date(2028, 4, 10), date(2028, 4, 11)], {date(2028, 4, 10): "Ausflug", date(2028, 4, 11): "Fortbildung"})
        url = [f"2028-04-{t}" for t in (12, 13, 18, 19, 20, 21)]
        self.assertEqual(self.name_von(url, 2028, HEUTE_2028), "Ostermontag")

    def test_name_zwischen_den_urlaubstagen_vor_aussen(self):
        """Mi 22.–Do 23. und Mo 27.–Do 30.12.2027 (Mo 20. und Di 21. eigene freie Tage, damit es höchstens 6 Urlaubstage sind, seit 06.12.2026):
        Heiligabend liegt dazwischen, Silvester und der eigene Di 21.12. gleich nah, aber außen."""
        self.db.jahr_setzen(2027, 30, [date(2027, 12, 20), date(2027, 12, 21)], {date(2027, 12, 20): "Ausflug", date(2027, 12, 21): "Fortbildung"})
        url = [f"2027-12-{t}" for t in (22, 23, 27, 28, 29, 30)]
        self.assertEqual(self.name_von(url, 2027, date(2026, 12, 1)), "Heiligabend")

    def test_name_nach_dem_letzten_urlaubstag(self):
        """Mo 27.–Do 30.12.2027 (frei ab Heiligabend bis 02.01.2028): Silvester (Abstand 1) statt Heiligabend (Abstand 3)."""
        self.assertEqual(self.name_von([f"2027-12-{t}" for t in range(27, 31)], 2027, date(2026, 12, 1)), "Silvester")


class Sterne(Basis):
    """Bewertung 1–3 Sterne nach geschenkten Tagen je Urlaubstag (seit 13.12.2026)."""

    def test_sterne_zwischen_eins_und_drei_und_nach_quote(self):
        """Alle Vorschläge 2028: 1 bis 3, wie die Beispielgrenzen."""
        for v in self.vorschlaege():
            with self.subTest(v=v["text"]):
                self.assertIn(v["sterne"], (1, 2, 3))
                self.assertEqual(v["sterne"], erwartete_sterne(v["geschenkt"], v["tage"]))

    def test_grenze_vier_drei_sterne(self):
        """1 Urlaubstag nach Christi Himmelfahrt (1 geschenkt für 1): drei Sterne."""
        self.assertEqual(self.finde("2028-05-26")["sterne"], 3)

    def test_halber_tag_je_urlaubstag_zwei_sterne(self):
        """Allerheiligen Mi 01.11.2028: 2 Urlaubstage, 1 geschenkt (genau die Hälfte): zwei Sterne (bis 13.12.2026 einer)."""
        self.assertEqual(self.finde("2028-10-30")["sterne"], 2)

    def test_jahreswechsel_brucke_drei_sterne(self):
        """Mi 27.–Fr 29.12.2028 bringt Sa 23.12.2028 bis Mo 01.01.2029: 24. und 31.12. sind Sonntage und schenken nichts, 25., 26.12. und
        01.01.2029 schon (3 für 3): drei Sterne, Name nicht leer."""
        v = self.finde("2028-12-27")
        self.assertEqual((v["tage"], v["frei"], v["von"], v["bis"]), (3, 10, "2028-12-23", "2029-01-01"))
        self.assertEqual((v["geschenkt"], v["sterne"]), (3, 3))
        self.assertTrue(v["name"])

    def test_sterne_nicht_nur_mit_zahl_mehr_als_drei(self):
        """Ostern 2028 (4 Urlaubstage für 10 freie): Karfreitag und Ostermontag geschenkt, 2 für 4, zwei Sterne; die freien Tage zählen nicht."""
        self.assertEqual(self.finde("2028-04-10")["sterne"], 2)

    def test_sterne_monoton(self):
        """Mehr geschenkte Tage je Urlaubstag hat nie weniger Sterne."""
        r = sorted(self.vorschlaege(), key=lambda v: v["geschenkt"] / v["tage"])
        self.assertEqual([v["sterne"] for v in r], sorted(v["sterne"] for v in r))


class Belegt(Basis):
    """Schon eingetragener oder geplanter Urlaub (Entscheidung des Entwicklers 06.12.2026): ein Vorschlag mit auch nur einem belegten
    Urlaubstag wird nicht ausgeliefert, freie Vorschläge bleiben."""

    def ohne(self, *tage):
        """Prüft: kein Vorschlag enthält einen der Tage (ISO) als Urlaubstag."""
        for v in self.vorschlaege():
            self.assertFalse(set(tage) & set(v["urlaub"]), v)

    def test_ohne_eintraege_alles_offen(self):
        """Leere Datenbank: jeder Vorschlag ist offen (30 Tage Rest), Fr 07.01. und Fr 26.05.2028 sind dabei."""
        r = self.vorschlaege()
        self.assertEqual({v["status"] for v in r}, {"offen"})
        self.assertTrue(self.finde("2028-01-07") and self.finde("2028-05-26"))

    def test_urlaub_verschwindet(self):
        """Fr 07.01.2028 als Erholungsurlaub: der Vorschlag verschwindet."""
        self.urlaub(["2028-01-07"])
        self.ohne("2028-01-07")

    def test_null_minuten_und_alle_freien_arten(self):
        """Erholungsurlaub (0 Minuten), Angesparter Urlaub, Gleittag, Familientag und Sonderurlaub am Fr 26.05.2028: je verschwunden."""
        for art in ("urlaub", "angespart", "gleittag", "familientag", "sonderurlaub_tag"):
            with self.subTest(art=art):
                self.setUp()
                self.urlaub(["2028-05-26"], art)
                self.ohne("2028-05-26")

    def test_kind_krank_arbeit_krank_sperren(self):
        """Kind krank, Arbeit (1 Minute Homeoffice) und Krank am Fr 26.05.2028: kein Vorschlag nutzt den Tag."""
        for art, ho in (("kind_krank", 0), ("", 1), ("krank", 0)):
            with self.subTest(art=art):
                self.setUp()
                self.db.tag_setzen(date(2028, 5, 26), ho, 0, art, "")
                self.ohne("2028-05-26")

    def test_ein_tag_belegt_ganzer_vorschlag_weg(self):
        """Nur Mo 10.04.2028 eingetragen: kein Vorschlag mit diesem Tag, auch nicht Ostern Mo 10.–Do 13.04.; Fr 26.05. bleibt."""
        self.urlaub(["2028-04-10"])
        self.ohne("2028-04-10")
        self.assertIsNotNone(self.finde("2028-05-26"))

    def test_jahreswechsel_verschwindet(self):
        """Mi 27.–Fr 29.12.2028 als Urlaub (Brücke bis Neujahr 2029): verschwunden, auch jeder andere Vorschlag mit einem dieser Tage."""
        self.urlaub(["2028-12-27", "2028-12-28", "2028-12-29"])
        self.ohne("2028-12-27", "2028-12-28", "2028-12-29")

    def test_folgejahr_belegt_laesst_dezember(self):
        """Urlaub nur Di 02.–Fr 05.01.2029: Mi 27.–Fr 29.12.2028 bleibt (seine Urlaubstage sind frei)."""
        self.urlaub(["2029-01-02", "2029-01-03", "2029-01-04", "2029-01-05"])
        self.assertIsNotNone(self.finde("2028-12-27"))


class StatusVorbei(Basis):
    """„vorbei“ wird ausgeblendet wie heute „nur ab heute“."""

    def test_vergangene_nicht_offen(self):
        """Heute Sa 27.05.2028: kein Vorschlag mit einem Urlaubstag vor heute wird als offen gezeigt."""
        heute = date(2028, 5, 27)
        for v in self.vorschlaege(heute=heute):
            if v["urlaub"][0] < heute.isoformat():
                self.assertTrue(vorbei(v), v)

    def test_heute_ist_nicht_vorbei(self):
        """Heute Fr 26.05.2028 = Urlaubstag des Vorschlags (Grenze Mitternacht): der Vorschlag ist noch offen."""
        v = self.finde("2028-05-26", heute=date(2028, 5, 26))
        self.assertIsNotNone(v)
        self.assertFalse(vorbei(v), v)

    def test_eingetragen_und_vorbei_fehlt(self):
        """Fr 07.01.2028 eingetragen, heute 01.03.2028: der Vorschlag fehlt."""
        self.urlaub(["2028-01-07"])
        self.assertIsNone(self.finde("2028-01-07", heute=date(2028, 3, 1)))

    def test_jahresende(self):
        """Heute 31.12.2028: nichts mehr offen."""
        for v in self.vorschlaege(heute=date(2028, 12, 31)):
            self.assertTrue(vorbei(v), v)


class StatusResturlaub(Basis):
    """„mehr als dein Resturlaub“: Rechnung wie die Urlaubskarte (urlaub_stand rest, nur Erholungsurlaub)."""

    def setUp(self):
        """Bucht 27 Tage Erholungsurlaub im Juli und September 2028 (ohne Feiertag, außerhalb aller Vorschläge): Rest 3."""
        super().setUp()
        juli = [date(2028, 7, 3) + timedelta(days=i) for i in range(29)]
        sept = [date(2028, 9, 4) + timedelta(days=i) for i in range(8)]
        self.urlaub([d.isoformat() for d in juli + sept if d.weekday() < 5][:27])
        self.rest = bericht.urlaub_stand(self.db, 2028)["rest"]

    def test_rest_ist_drei(self):
        """Voraussetzung: Urlaubskarte zeigt 3 Tage Rest."""
        self.assertEqual(self.rest, 3)

    def test_vier_tage_ueber_rest(self):
        """Ostern Mo 10.–Do 13.04.2028 (4 Tage) bei Rest 3: Hinweis Resturlaub."""
        self.assertTrue(ueber_rest(self.finde("2028-04-10")))

    def test_ein_tag_nicht_ueber_rest(self):
        """Fr 26.05.2028 (1 Tag) bei Rest 3: kein Hinweis."""
        self.assertFalse(ueber_rest(self.finde("2028-05-26")))

    def test_genau_rest_nicht_ueber_rest(self):
        """Mi 27.–Fr 29.12.2028 (3 Tage) bei Rest 3: genau der Rest, kein Hinweis."""
        self.assertFalse(ueber_rest(self.finde("2028-12-27")))

    def test_regel_wie_urlaubskarte(self):
        """Alle offenen Vorschläge: Hinweis genau dann, wenn tage > Rest der Urlaubskarte."""
        for v in self.vorschlaege():
            if not vorbei(v):
                self.assertEqual(ueber_rest(v), v["tage"] > self.rest, v)


class TeilzeitElternzeit(Basis):
    """Teilzeit- und Elternzeit-Abschnitte."""

    def test_teilzeit_mo_bis_do_felder(self):
        """Teilzeit Mo–Do ab 01.05.2027: Ostern 2027 (Vollzeit) 4 für 10 mit zwei Sternen (2 geschenkt) (8 für 16 seit 06.12.2026 über 6 Urlaubstagen); kein Vorschlag nutzt den freien Freitag."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 5, 1), date(2027, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        r = self.vorschlaege(2027, date(2026, 11, 26))
        v = next(x for x in r if (x["urlaub"][0], x["urlaub"][-1]) == ("2027-03-22", "2027-03-25"))
        self.assertEqual((v["tage"], v["frei"], v["sterne"]), (4, 10, 2))
        self.assertFalse([x for x in r if {"2027-05-07", "2027-05-28"} & set(x["urlaub"])])

    def test_elternzeit_grenze(self):
        """Elternzeit (0 h) bis Do 06.05.2027: Fr 07.05. kein Einzelvorschlag; alle übrigen haben vollständige Felder und Status offen."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 4, 1), date(2027, 5, 6), 0.0, "elternzeit", ""))
        r = self.vorschlaege(2027, date(2026, 11, 26))
        self.assertFalse([v for v in r if v["urlaub"] == ["2027-05-07"]])
        for v in r:
            self.assertTrue(all(f in v for f in NEUE_FELDER), v)
            self.assertFalse(vorbei(v), v)


class RouteUrlaubJahrFelder(unittest.TestCase):
    """GET /api/urlaub/<J> liefert die neuen Felder; Schreiben bleibt verboten; Fehler ohne Echo."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank auf einem freien Port."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def anfrage(self, methode, pfad, daten=None, kopf=None):
        """Anfrage, Rückgabe (Status, Text)."""
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{pfad}", method=methode,
                                     data=json.dumps(daten).encode() if daten is not None else None, headers=kopf or {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode()

    def test_get_liefert_neue_felder(self):
        """GET /api/urlaub/2028 (Jahr in der Zukunft): jeder Vorschlag mit den neuen Feldern, Sterne 1–3."""
        s, text = self.anfrage("GET", "/api/urlaub/2028")
        self.assertEqual(s, 200)
        r = json.loads(text)["brueckentage"]
        self.assertTrue(r)
        for v in r:
            self.assertTrue(all(f in v for f in NEUE_FELDER + ALTE_FELDER), v)
            self.assertIn(v["sterne"], (1, 2, 3))

    def test_schreiben_fremde_seite_abgelehnt(self):
        """PUT /api/urlaub/2028 mit JSON-Kopf, aber fremder Origin: abgelehnt, keine Eingabe im Echo."""
        s, text = self.anfrage("PUT", "/api/urlaub/2028", {"brueckentage": [{"status": "<b>x</b>"}]},
                               {"Content-Type": "application/json", "Origin": "http://fremd.example", "Sec-Fetch-Site": "cross-site"})
        self.assertGreaterEqual(s, 400)
        self.assertNotIn("<b>x</b>", text)

    def test_schreiben_ohne_json_kopf_abgelehnt(self):
        """POST /api/urlaub/2028 ohne JSON-Kopf: abgelehnt."""
        s, _ = self.anfrage("POST", "/api/urlaub/2028", {"status": "eingetragen"})
        self.assertGreaterEqual(s, 400)

    def test_ungueltiges_jahr_ohne_echo(self):
        """GET /api/urlaub/2201: 400, Antwort ohne Jahreszahl, Traceback oder Feldnamen der Brückentage."""
        s, text = self.anfrage("GET", "/api/urlaub/2201")
        self.assertEqual(s, 400)
        for verboten in ("2201", "Traceback", "brueckentage", "sterne"):
            self.assertNotIn(verboten, text)


if __name__ == "__main__":
    unittest.main()
