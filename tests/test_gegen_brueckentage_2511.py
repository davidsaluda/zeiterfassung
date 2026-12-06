# © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Brückentage (Nacharbeit 26.11.2026, unabhängig vom bauenden Team): Vergleich des Kerns mit einer Nachrechnung nach der Regel aus dem
Auftrag (alle Zeiträume von freiem Block zu freiem Block), Eigenschaften der Vorschläge über mehrere Jahre und Bundesländer, von Hand gerechnete
Grenzfälle (Jahreswechsel, Schaltjahr, Feiertage, Teilzeit/Elternzeit, 0 Stunden, Jahresende) und die Route GET /api/urlaub/<J>."""
import json
import os
import random
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta

import server
from daten import konfig
from daten.db import Db
from kern import bericht, regeln
from kern import urlaub as ur
from kern.regeln import Abschnitt
from tests.vorlage import SERVER_TAKT

ZUFALL_SAMEN = 2611          # fester Samen: die Zufallsmuster sind in jedem Lauf gleich
ZUFALL_MUSTER = 400          # so viele zufällige Tagesmuster vergleicht der Kern-Test
ZUFALL_LAENGE = 45           # Tage je Muster (reicht für 6 Urlaubstage über mehrere Lücken)


def nachrechnen(muster: str) -> list:
    """Unabhängige Nachrechnung der Regel aus dem Auftrag für ein Tagesmuster (F frei, X frei mit Namen, W Arbeitstag, B Arbeitstag nicht buchbar,
    T freier Werktag, E zählt nicht). Ein Vorschlag reicht vom Anfang eines freien Blocks bis zum Ende eines späteren freien Blocks, dazwischen
    nichts, was nicht zählt, alle Arbeitstage buchbar, höchstens 6 (bis 06.12.2026 10), kein freier Werktag in einem inneren freien Block, ein benannter Tag,
    frei >= 2 * Urlaubstage; dominierte fallen weg; sortiert nach Faktor, freien Tagen, erstem Urlaubstag. Rückgabe [(Urlaubstage-Indizes, von, bis)]."""
    zustand = {"W": True, "B": True, "E": None}
    bloecke = []                                             # [(Zustand, [Indizes])]
    for i, z in enumerate(muster):
        a = zustand.get(z, False)
        if bloecke and bloecke[-1][0] == a:
            bloecke[-1][1].append(i)
        else:
            bloecke.append((a, [i]))
    frei = [k for k, (a, _) in enumerate(bloecke) if a is False]
    kandidaten = []
    for i in frei:
        for k in frei:
            if k <= i:
                continue
            mitte = bloecke[i + 1:k]
            if any(a is None for a, _ in mitte):
                continue
            url = [t for a, ts in mitte if a for t in ts]
            if len(url) > 6 or any(muster[t] == "B" for t in url):
                continue
            if any(muster[t] == "T" for a, ts in mitte if a is False for t in ts):
                continue
            von, bis = bloecke[i][1][0], bloecke[k][1][-1]
            benannt = frozenset(t for t in range(von, bis + 1) if muster[t] == "X")
            laenge = bis - von + 1
            if benannt and laenge >= 2 * len(url):
                kandidaten.append((url, von, bis, benannt, laenge))

    def schlaegt(b, k):
        """Liefert, ob Vorschlag b den Vorschlag k schlägt: dieselben benannten Tage, höchstens so viele Urlaubstage, mindestens so lang und
        nicht gleich gut."""
        return b[3] == k[3] and len(b[0]) <= len(k[0]) and b[4] >= k[4] and (len(b[0]), b[4]) != (len(k[0]), k[4])

    r = [k for k in kandidaten if not any(schlaegt(b, k) for b in kandidaten)]
    r.sort(key=lambda k: (-k[4] / len(k[0]), -k[4], k[0][0]))
    return [(k[0], k[1], k[2]) for k in r[:ur.BRUECKE_ANZAHL]]


class KernGegenNachrechnung(unittest.TestCase):
    """ur.brueckentage gegen die unabhängige Nachrechnung (Paare freier Blöcke statt Ketten)."""

    START = date(2031, 3, 3)

    def kern(self, muster: str) -> list:
        """Kern auf dem Muster, Ergebnis als Indizes wie nachrechnen."""
        tage = [self.START + timedelta(days=i) for i in range(len(muster))]
        art = dict(zip(tage, muster))
        r = ur.brueckentage(tage, lambda d: {"W": True, "B": True, "E": None}.get(art[d], False), {d: "Fest" for d in tage if art[d] == "X"},
                            lambda d: art[d] != "B", lambda d: art[d] == "T")
        return [([(d - self.START).days for d in url], (von - self.START).days, (bis - self.START).days) for url, von, bis in r]

    def test_zufallsmuster_wie_nachrechnung(self):
        """400 Zufallsmuster mit allen Tagesarten: Kern und Nachrechnung liefern dieselben Vorschläge in derselben Reihenfolge."""
        zufall = random.Random(ZUFALL_SAMEN)
        for _ in range(ZUFALL_MUSTER):
            muster = "".join(zufall.choices("FXWBTE", weights=(6, 2, 10, 1, 1, 1), k=ZUFALL_LAENGE))
            with self.subTest(muster=muster):
                self.assertEqual(self.kern(muster), nachrechnen(muster))

    def test_leere_eingabe(self):
        """Keine Tage: keine Vorschläge, kein Fehler."""
        self.assertEqual(ur.brueckentage([], lambda d: True, {}, lambda d: True, lambda d: False), [])

    def test_nur_arbeitstage_oder_nur_frei(self):
        """Nur Arbeitstage oder nur freie Tage: kein Vorschlag (ein Vorschlag braucht freie Tage an beiden Enden und mindestens einen Urlaubstag)."""
        self.assertEqual(self.kern("W" * 20), [])
        self.assertEqual(self.kern("X" * 20), [])

    def test_luecke_am_rand_ohne_freien_abschluss(self):
        """Eine Lücke am Ende der Tage ohne freien Block danach ist kein Vorschlag."""
        self.assertEqual(self.kern("FFXWW"), [])

    def test_nicht_buchbarer_tag_bricht_ganze_luecke(self):
        """Ein nicht buchbarer Arbeitstag (schon eingetragen oder vor heute) macht die ganze Lücke unbrauchbar, kein halber Vorschlag."""
        self.assertEqual(self.kern("FFBWXFF"), [])


class BerichtEigenschaften(unittest.TestCase):
    """bericht.brueckentage: Eigenschaften jedes Vorschlags für Bayern 2026 bis 2030 und alle Bundesländer 2027 (Regeln ab Werk)."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine Temp-Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))

    def pruefe(self, j: int, heute: date):
        """Prüft alle Vorschläge des Jahres j: Urlaubstage im Jahr, ab heute, Mo–Fr, Soll-Tage; alle anderen Tage im Zeitraum frei; an beiden
        Rändern ein Soll-Tag (Lücken ganz gefüllt); 1–6 Urlaubstage, Faktor >= 2, Anlass genannt; keine Doppelung; nach Datum sortiert."""
        eigene, abschnitte = bericht.eigene_frei(self.db, (j - 1, j, j + 1)), self.db.abschnitte()
        soll = lambda d: regeln.ist_soll_tag(d, eigene, abschnitte)        # noqa: E731
        r = bericht.brueckentage(self.db, j, heute)
        self.assertLessEqual(len(r), ur.BRUECKE_ANZAHL)
        for v in r:
            url = [date.fromisoformat(d) for d in v["urlaub"]]
            von, bis = date.fromisoformat(v["von"]), date.fromisoformat(v["bis"])
            with self.subTest(j=j, text=v["text"]):
                self.assertTrue(all(d.year == j and d >= heute and d.weekday() < 5 and soll(d) for d in url))
                tage = [von + timedelta(days=i) for i in range((bis - von).days + 1)]
                self.assertFalse([d for d in tage if d not in url and soll(d)])
                self.assertTrue(soll(von - timedelta(days=1)) and soll(bis + timedelta(days=1)))
                self.assertEqual((v["tage"], v["frei"]), (len(url), len(tage)))
                self.assertTrue(1 <= v["tage"] <= ur.BRUECKE_URLAUB_MAX and v["frei"] >= ur.BRUECKE_MIN_FAKTOR * v["tage"])
                self.assertTrue(v["anlass"])
                self.assertNotIn("<", v["text"])
        self.assertEqual(len({tuple(v["urlaub"]) for v in r}), len(r))
        schluessel = [(v["von"], v["bis"], v["urlaub"][0]) for v in r]                    # angezeigt nach Datum (Auftrag 29.11.2026, P13)
        self.assertEqual(schluessel, sorted(schluessel))
        return r

    def test_bayern_2026_bis_2030(self):
        """Bayern ab Werk, jeweils ab 01.01. des Vorjahres gerechnet: jedes Jahr hat Vorschläge, alle halten die Regeln."""
        for j in range(2026, 2031):
            self.assertTrue(self.pruefe(j, date(j - 1, 1, 1)), j)

    def test_alle_bundeslaender_2027(self):
        """Alle Bundesländer 2027 am 26.11.2026: alle Vorschläge halten die Regeln."""
        for bl in konfig.BUNDESLAENDER:
            with self.subTest(bl=bl):
                konfig.aendern({"bundesland": bl}, "rueckwirkend")
                self.pruefe(2027, date(2026, 11, 26))


class BerichtGrenzfaelle(unittest.TestCase):
    """Von Hand gerechnete Grenzfälle, Bayern ab Werk (24./31.12. frei). Kalender: Ostern 2028 am 16.04. (Karfreitag 14.04., Ostermontag 17.04.),
    Christi Himmelfahrt Do 25.05.2028, Fronleichnam Do 15.06.2028, Hl. Drei Könige Do 06.01.2028, Tag der Dt. Einheit Di 03.10.2028,
    Allerheiligen Mi 01.11.2028, Weihnachten Mo 25./Di 26.12.2028, Neujahr Mo 01.01.2029 (Schaltjahr 2028)."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine Temp-Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = Db(os.path.join(tempfile.mkdtemp(), "t.db"))

    def kurz(self, j, heute):
        """Vorschläge als (erster Urlaubstag, letzter Urlaubstag, Urlaubstage, von, bis, frei)."""
        return [(v["urlaub"][0], v["urlaub"][-1], v["tage"], v["von"], v["bis"], v["frei"]) for v in bericht.brueckentage(self.db, j, heute)]

    def test_schaltjahr_2028_einzelne_brueckentage(self):
        """2028 am 26.11.2027: genau vier Vorschläge mit einem Urlaubstag, je 4 Tage frei: Fr 07.01., Fr 26.05., Fr 16.06., Mo 02.10."""
        self.assertEqual([v for v in self.kurz(2028, date(2027, 11, 26)) if v[2] == 1], [
            ("2028-01-07", "2028-01-07", 1, "2028-01-06", "2028-01-09", 4), ("2028-05-26", "2028-05-26", 1, "2028-05-25", "2028-05-28", 4),
            ("2028-06-16", "2028-06-16", 1, "2028-06-15", "2028-06-18", 4), ("2028-10-02", "2028-10-02", 1, "2028-09-30", "2028-10-03", 4)])

    def test_schaltjahr_2028_ostern_allerheiligen_weihnachten(self):
        """2028: Ostern je Woche 4 für 10, Allerheiligen Mi je 2 für 5, Weihnachten Mi 27.–Fr 29.12. 3 für 10 bis Neujahr Mo 01.01.2029."""
        r = self.kurz(2028, date(2027, 11, 26))
        for erwartet in (("2028-04-10", "2028-04-13", 4, "2028-04-08", "2028-04-17", 10), ("2028-04-18", "2028-04-21", 4, "2028-04-14", "2028-04-23", 10),
                         ("2028-10-30", "2028-10-31", 2, "2028-10-28", "2028-11-01", 5), ("2028-11-02", "2028-11-03", 2, "2028-11-01", "2028-11-05", 5),
                         ("2028-12-27", "2028-12-29", 3, "2028-12-23", "2029-01-01", 10)):
            self.assertIn(erwartet, r)

    def test_jahreswechsel_text_ueber_neujahr(self):
        """Weihnachten 2028 bis Neujahr 2029: Satz „von … bis …“, Anlass nennt Neujahr als letzten Namen."""
        v = next(x for x in bericht.brueckentage(self.db, 2028, date(2027, 11, 26)) if x["urlaub"][0] == "2028-12-27")
        self.assertTrue(v["text"].startswith("Mit 3 Urlaubstagen von Mi 27.12. bis Fr 29.12. hast du 10 Tage frei (Sa 23.12. bis Mo 01.01., "), v["text"])
        self.assertTrue(v["anlass"].endswith("Neujahr"), v["anlass"])

    def test_jahreswechsel_folgejahr_nutzt_nur_eigene_tage(self):
        """2029 am 01.12.2028: Di 02.–Fr 05.01.2029 bringt Sa 30.12.2028 bis So 07.01.2029 (9 für 4); kein Urlaubstag liegt in 2028."""
        r = self.kurz(2029, date(2028, 12, 1))
        self.assertIn(("2029-01-02", "2029-01-05", 4, "2028-12-30", "2029-01-07", 9), r)
        self.assertFalse([v for v in r if v[0] < "2029-01-01"], r)

    def test_heute_mitten_in_der_luecke(self):
        """Heute Di 23.03.2027 (Montag schon vorbei): die Woche vor Ostern fällt ganz weg (kein halber Vorschlag ab Di), die Woche danach bleibt."""
        r = self.kurz(2027, date(2027, 3, 23))
        self.assertFalse([v for v in r if v[0] <= "2027-03-25" and v[1] >= "2027-03-22"], r)
        self.assertIn(("2027-03-30", "2027-04-02", 4, "2027-03-26", "2027-04-04", 10), r)

    def test_jahresende_nichts_mehr(self):
        """Heute Do 30.12.2027: die Lücke Mo 27.–Do 30.12. ist nicht mehr ganz buchbar, am 31.12. (frei) gibt es nichts: keine Vorschläge."""
        self.assertEqual(self.kurz(2027, date(2027, 12, 30)), [])
        self.assertEqual(self.kurz(2027, date(2027, 12, 31)), [])

    def test_eintrag_mit_null_minuten_belegt_den_tag(self):
        """Ein Eintrag mit 0 Minuten am Fr 07.05.2027 belegt den Tag: kein Vorschlag enthält ihn, Fr 28.05. bleibt. Seit 05.12.2026 mit „Krank“:
        ein schon eingetragener Urlaubstag bleibt als Vorschlag mit Status „eingetragen“ (test_urlaub.Brueckentage)."""
        self.db.tag_setzen(date(2027, 5, 7), 0, 0, "krank", "")
        r = self.kurz(2027, date(2026, 11, 26))
        self.assertFalse([v for v in r if v[0] <= "2027-05-07" <= v[1]], r)
        self.assertIn(("2027-05-28", "2027-05-28", 1, "2027-05-27", "2027-05-30", 4), r)

    def test_teilzeit_mit_null_stunden_trennt(self):
        """Abschnitt mit 0 Wochenstunden (Teilzeit Mo–Fr) im Mai 2027 zählt wie Elternzeit: kein Vorschlag berührt den Mai."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 5, 1), date(2027, 5, 31), 0.0, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        r = self.kurz(2027, date(2026, 11, 26))
        self.assertTrue(r)
        self.assertFalse([v for v in r if v[3] <= "2027-05-31" and v[4] >= "2027-05-01"], r)

    def test_teilzeit_mo_bis_do_ab_mai(self):
        """Teilzeit Mo–Do ab 01.05.2027: Fr 07.05. und Fr 28.05. sind schon frei, also kein Vorschlag mit diesen Tagen; Ostern (Vollzeit) bleibt je 4 für 10 (8 für 16 seit 06.12.2026 über 6 Urlaubstagen)."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 5, 1), date(2027, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        r = bericht.brueckentage(self.db, 2027, date(2026, 11, 26))
        self.assertFalse([v["text"] for v in r if {"2027-05-07", "2027-05-28"} & set(v["urlaub"])])
        kurz = [(v["urlaub"][0], v["urlaub"][-1], v["tage"], v["frei"]) for v in r]
        self.assertIn(("2027-03-22", "2027-03-25", 4, 10), kurz)
        self.assertIn(("2027-03-30", "2027-04-02", 4, 10), kurz)

    def test_elternzeit_endet_vor_brueckentag(self):
        """Elternzeit (0 h) bis Do 06.05.2027: Christi Himmelfahrt liegt in der Elternzeit, Fr 07.05. ist kein Vorschlag mehr."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 4, 1), date(2027, 5, 6), 0.0, "elternzeit", ""))
        r = self.kurz(2027, date(2026, 11, 26))
        self.assertFalse([v for v in r if v[0] == "2027-05-07" and v[2] == 1], r)


class RouteUrlaubJahr(unittest.TestCase):
    """GET /api/urlaub/<J> mit Brückentagen: Jahr 1970 bis 2200, Fehler ohne interne Details, nur GET."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank auf einem freien Port."""
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def js(self, methode, pfad, daten=None):
        """Anfrage mit JSON-Kopf, Rückgabe (Status, JSON)."""
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{pfad}", method=methode,
                                     data=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_gueltige_jahre_liefern_brueckentage(self):
        """1970 und 2200 (Grenzen) und 2027: 200 mit Liste brueckentage."""
        for j in (1970, 2027, 2200):
            s, u = self.js("GET", f"/api/urlaub/{j}")
            self.assertEqual(s, 200, j)
            self.assertIsInstance(u["brueckentage"], list)

    def test_jahr_ausserhalb_abgelehnt_ohne_details(self):
        """Jahr 0001, 1969, 2201 und 9999: 400 mit Fehlertext ohne Traceback, Ausnahme-Namen oder Jahreszahl."""
        for j in ("0001", "1969", "2201", "9999"):
            with self.subTest(j=j):
                s, u = self.js("GET", f"/api/urlaub/{j}")
                self.assertEqual(s, 400, u)
                text = json.dumps(u)
                for verboten in ("Traceback", "ValueError", "OverflowError", "year", j):
                    self.assertNotIn(verboten, text)

    def test_nur_lesen(self):
        """Schreiben auf /api/urlaub/<J> gibt es nicht: PUT, POST und DELETE ändern nichts und liefern keinen Erfolg."""
        for m in ("PUT", "POST", "DELETE"):
            self.assertGreaterEqual(self.js(m, "/api/urlaub/2027", {"brueckentage": []})[0], 400, m)


if __name__ == "__main__":
    unittest.main()
