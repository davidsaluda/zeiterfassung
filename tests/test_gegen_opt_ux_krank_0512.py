# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests 05.12.2026 (UX-Prüfung Punkt 1): Krank über mehrere Tage am Stück eintragen. Die Seite Krank bekommt einen Knopf „Krank eintragen“,
der das Zeitraum-Blatt aus „Urlaub planen“ wiederverwendet (planung.krank_vorschau mit derselben Tagesauswahl, keine zweite Logik;
„krank“ steht bewusst nicht in planung.PLAN_ARTEN, damit Kranktage nicht unter „Geplant“, im ICS und bei DELETE /api/planung erscheinen). Erwartet nach den Zählregeln:
nur Arbeitstage nach Profil (Wochenende, Feiertage, freie Tage der Teilzeit und Elternzeit zählen nicht), vergangene Tage erlaubt (Krankheit liegt
meist zurück), weit in der Zukunft nicht; bestehende Einträge (Arbeitszeit, Urlaub, „Krank im Dienst“) bleiben und werden als übersprungen genannt;
die laufende Stempeluhr schneidet keinen Kranktag (auch über Mitternacht); Attest-Datum optional für alle Tage; Rückgängig wie bei „Urlaub planen“.
Route: nur mit JSON-Kopf und von der eigenen Seite, Datum 1970 bis 2200, Fehler ohne Echo der Eingabe. Unabhängig vom Bauteam geschrieben:
Schnittstelle nach dem Bau angepasst: planung.krank_vorschau, routen_zeiten.planen, POST /api/krank(/vorschau) {von, bis, attest?}.
Nur erfundene Tage, nie die echte Datenbank."""
import http.client
import json
import os
import re
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

import server
from daten import konfig, rueckgaengig, stempel
from kern import planung, regeln
from kern.regeln import Abschnitt
from routen import routen_zeiten as rz
from routen.eingabe import Fehler
from tests.vorlage import SERVER_TAKT, frisch

KRANK = "krank"
STAMM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(STAMM, "app", "web")
ZUSTAENDE_KRANK = os.path.join(STAMM, "werkzeuge", "pruefen", "zustaende", "krank.mjs")
WEIT_VORAUS = 60                       # Tage: „wenige Tage voraus“ ist erlaubt, zwei Monate nicht
BOESE = "<img src=x onerror=alert(1)>"


def iso(*tage: date) -> list:
    """Daten als ISO-Texte, wie vorschau sie in „neu“ liefert."""
    return [d.isoformat() for d in tage]


def lesen(pfad: str) -> str:
    """Inhalt einer Datei als Text."""
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def art_am(db, d: date) -> str:
    """Art des gespeicherten Tages d, „“ ohne Eintrag."""
    t = next((t for t in db.tage(d.year) if t.datum == d), None)
    return t.art if t else ""


class Basis(unittest.TestCase):
    """Frische Datenbank und Regeln ab Werk (Bayern, 24.12. und 31.12. frei, 40 h Mo–Fr) je Test."""

    def setUp(self):
        """Setzt die Regeln zurück und legt eine leere Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = frisch()

    def vorschau(self, von: date, bis: date, heute: date) -> dict:
        """Vorschau der Art Krank für den Zeitraum."""
        return planung.krank_vorschau(self.db, von, bis, heute)


class ArtUndZeitraum(Basis):
    """Krank ist eine Art des Zeitraum-Blatts; anders als Urlaub dürfen die Tage in der Vergangenheit liegen."""

    def test_krank_nutzt_die_tagesauswahl_der_planung(self):
        """Krank zählt wie Sonderurlaub nur Arbeitstage laut Abschnitt (NUR_ARBEITSTAGE), ist aber kein Plan."""
        self.assertIn(KRANK, planung.NUR_ARBEITSTAGE)
        self.assertNotIn(KRANK, planung.PLAN_ARTEN)
        self.assertEqual(self.vorschau(date(2027, 3, 1), date(2027, 3, 1), heute=date(2027, 3, 1))["titel"], regeln.ARTEN[KRANK])

    def test_vergangene_woche_ist_erlaubt(self):
        v = self.vorschau(date(2027, 3, 1), date(2027, 3, 5), heute=date(2027, 3, 10))
        self.assertEqual(v["neu"], iso(*(date(2027, 3, d) for d in range(1, 6))))

    def test_weit_in_der_zukunft_abgelehnt(self):
        heute = date(2027, 3, 1)
        with self.assertRaises(planung.PlanFehler):
            self.vorschau(heute, heute + timedelta(days=WEIT_VORAUS), heute)

    def test_von_nach_bis_abgelehnt(self):
        with self.assertRaises(planung.PlanFehler):
            self.vorschau(date(2027, 3, 5), date(2027, 3, 1), heute=date(2027, 3, 10))

    def test_urlaub_bleibt_nur_kuenftig(self):
        """Gegenprobe: Die Öffnung für vergangene Tage gilt nur für Krank."""
        with self.assertRaises(planung.PlanFehler):
            planung.vorschau(self.db, "urlaub", date(2027, 3, 1), date(2027, 3, 5), date(2027, 3, 10))


class NurArbeitstage(Basis):
    """Nur Arbeitstage nach Profil werden Kranktage: Wochenende, Feiertage, eigene freie Tage, freie Tage der Teilzeit und Elternzeit nicht."""

    def test_wochenende_und_feiertag(self):
        """03.–09.05.2027: Do 06.05. Christi Himmelfahrt (Ostern 28.03.2027), Sa/So frei."""
        v = self.vorschau(date(2027, 5, 3), date(2027, 5, 9), heute=date(2027, 5, 10))
        self.assertEqual(v["neu"], iso(date(2027, 5, 3), date(2027, 5, 4), date(2027, 5, 5), date(2027, 5, 7)))

    def test_jahreswechsel(self):
        """28.12.2026–08.01.2027: 31.12. frei (Regel ab Werk), 01.01. Neujahr, 06.01. Heilige Drei Könige (Bayern), Wochenende."""
        v = self.vorschau(date(2026, 12, 28), date(2027, 1, 8), heute=date(2027, 1, 8))
        self.assertEqual(v["neu"], iso(date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30),
                                       date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 7), date(2027, 1, 8)))
        rz.planen(self.db, KRANK, v)
        self.assertEqual(len([t for t in self.db.tage(2026) if t.art == KRANK]), 3)
        self.assertEqual(len([t for t in self.db.tage(2027) if t.art == KRANK]), 4)

    def test_schaltjahr(self):
        """28.02.–01.03.2028 (Mo–Mi): der 29.02. ist ein Kranktag."""
        v = self.vorschau(date(2028, 2, 28), date(2028, 3, 1), heute=date(2028, 3, 2))
        self.assertEqual(v["neu"], iso(date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1)))

    def test_teilzeit_nur_eigene_arbeitstage(self):
        """Teilzeit Mo–Mi im März 2027: aus der Woche 08.–12.03. nur Mo bis Mi."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 3, 1), date(2027, 3, 31), 20, "teilzeit", "Mo,Di,Mi"))
        v = self.vorschau(date(2027, 3, 8), date(2027, 3, 12), heute=date(2027, 3, 15))
        self.assertEqual(v["neu"], iso(date(2027, 3, 8), date(2027, 3, 9), date(2027, 3, 10)))

    def test_elternzeit_zaehlt_nicht(self):
        """Elternzeit (0 Std.) ab 01.04.2027; 29.03. Ostermontag: aus 29.03.–02.04. nur 30. und 31.03."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 4, 1), date(2027, 6, 30), 0, "elternzeit", ""))
        v = self.vorschau(date(2027, 3, 29), date(2027, 4, 2), heute=date(2027, 4, 5))
        self.assertEqual(v["neu"], iso(date(2027, 3, 30), date(2027, 3, 31)))

    def test_null_tage(self):
        """Nur Wochenende: nichts einzutragen, kein Fehler, kein Rückgängig-Schaden."""
        v = self.vorschau(date(2027, 3, 6), date(2027, 3, 7), heute=date(2027, 3, 10))
        self.assertEqual(v["neu"], [])
        r = rz.planen(self.db, KRANK, v)
        self.assertEqual(r["eingetragen"], 0)
        self.assertEqual(self.db.tage_alle(), [])

    def test_krank_hat_kein_jahreslimit(self):
        """Kranktage haben kein Konto: keine Jahreszeile, nie gesperrt (wie Sonderurlaub)."""
        v = self.vorschau(date(2027, 3, 1), date(2027, 3, 31), heute=date(2027, 4, 1))
        self.assertFalse(v["gesperrt"])
        self.assertEqual(v["jahre"], [])


class BestehendeEintraege(Basis):
    """Vorhandene Tage werden nie still überschrieben: Arbeitszeit, Urlaub und „Krank im Dienst“ bleiben und stehen in „uebersprungen“."""

    def setUp(self):
        """Woche 01.–05.03.2027: Mo Arbeitszeit, Di Urlaub, Mi Krank im Dienst, Do schon krank, Fr leer."""
        super().setUp()
        self.db.tag_setzen(date(2027, 3, 1), 480, 0, "", "")
        self.db.tag_setzen(date(2027, 3, 2), 0, 0, "urlaub", "")
        self.db.tag_setzen(date(2027, 3, 3), 120, 0, regeln.KRANK_IM_DIENST, "")
        self.db.tag_setzen(date(2027, 3, 4), 0, 0, KRANK, "")
        self.v = self.vorschau(date(2027, 3, 1), date(2027, 3, 5), heute=date(2027, 3, 10))

    def test_vorschau_nennt_die_uebersprungenen(self):
        self.assertEqual(self.v["neu"], iso(date(2027, 3, 5)))
        self.assertEqual(self.v["schon"], 1)
        self.assertEqual([u["datum"] for u in self.v["uebersprungen"]], iso(date(2027, 3, 1), date(2027, 3, 2), date(2027, 3, 3)))
        for u in self.v["uebersprungen"]:
            self.assertTrue(u["grund"], u)

    def test_eintragen_laesst_sie_stehen(self):
        r = rz.planen(self.db, KRANK, self.v)
        self.assertEqual(r["eingetragen"], 1)
        self.assertEqual([art_am(self.db, date(2027, 3, d)) for d in range(1, 6)], ["", "urlaub", regeln.KRANK_IM_DIENST, KRANK, KRANK])
        self.assertEqual(next(t for t in self.db.tage(2027) if t.datum == date(2027, 3, 1)).ho, 480)

    def test_phase_umfasst_die_neuen_tage(self):
        """Do (schon krank) und Fr (neu) bilden eine Krankheitsphase."""
        rz.planen(self.db, KRANK, self.v)
        self.assertEqual(rz.krank_phase(self.db, date(2027, 3, 5)), [date(2027, 3, 4), date(2027, 3, 5)])


class Rueckgaengig(Basis):
    """Ein Eintragen über mehrere Tage lässt sich mit einem Rückgängig ganz zurücknehmen."""

    def test_alle_tage_zurueck(self):
        v = self.vorschau(date(2026, 11, 2), date(2026, 11, 6), heute=date(2026, 11, 9))
        r = rz.planen(self.db, KRANK, v)
        self.assertEqual(r["eingetragen"], 5)
        self.assertIn("Krank", r["rueckgaengig"]["text"])
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual(self.db.tage_alle(), [])


class FesteUhrzeit(datetime):
    """datetime mit fester Uhrzeit für now(), damit die Prüfung gegen die laufende Stempeluhr nicht vom Tag des Testlaufs abhängt."""
    fest = None

    @classmethod
    def now(cls, tz=None):
        """Die feste Uhrzeit (ohne Versatz)."""
        return cls.fest


class LaufendeUhr(Basis):
    """Ein Kranktag darf die laufende Stempeluhr nicht schneiden: abgelehnt oder übersprungen, nie still eingetragen."""

    def uhr(self, beginn: datetime, jetzt: datetime):
        """Startet die Uhr zu beginn und hält „jetzt“ für alle Wege fest."""
        FesteUhrzeit.fest = jetzt
        for ziel in (mock.patch.object(rz, "datetime", FesteUhrzeit), mock.patch.object(stempel, "jetzt", return_value=jetzt),
                     mock.patch.object(rueckgaengig, "_jetzt", return_value=jetzt)):
            ziel.start()
            self.addCleanup(ziel.stop)
        stempel.start(self.db, "ho", beginn, beginn.strftime("%H:%M"))

    def eintragen(self, von: date, bis: date, heute: date):
        """Vorschau und Eintragen; Ablehnung (PlanFehler, Fehler 400, StempelFehler) zählt als richtig."""
        try:
            rz.planen(self.db, KRANK, self.vorschau(von, bis, heute))
        except (planung.PlanFehler, Fehler, stempel.StempelFehler):
            pass

    def test_heute_mit_laufender_uhr(self):
        """Uhr läuft seit Mi 10.03.2027 08:00; Krank Mo–Mi: Mi bleibt ohne Kranktag, die Uhr läuft weiter."""
        self.uhr(datetime(2027, 3, 10, 8, 0), datetime(2027, 3, 10, 9, 30))
        self.eintragen(date(2027, 3, 8), date(2027, 3, 10), date(2027, 3, 10))
        self.assertNotIn(art_am(self.db, date(2027, 3, 10)), regeln.KRANK)
        self.assertTrue(self.db.stempel_lesen())

    def test_uhr_ueber_mitternacht(self):
        """Uhr läuft seit Di 09.03.2027 22:00, jetzt Mi 01:00: weder Di noch Mi werden still krank."""
        self.uhr(datetime(2027, 3, 9, 22, 0), datetime(2027, 3, 10, 1, 0))
        self.eintragen(date(2027, 3, 8), date(2027, 3, 10), date(2027, 3, 10))
        self.assertNotIn(art_am(self.db, date(2027, 3, 9)), regeln.KRANK)
        self.assertNotIn(art_am(self.db, date(2027, 3, 10)), regeln.KRANK)
        self.assertTrue(self.db.stempel_lesen())

    def test_ohne_uhr_heute_erlaubt(self):
        """Gegenprobe: ohne laufende Uhr wird auch heute krank."""
        FesteUhrzeit.fest = datetime(2027, 3, 10, 9, 30)
        with mock.patch.object(rz, "datetime", FesteUhrzeit):
            rz.planen(self.db, KRANK, self.vorschau(date(2027, 3, 8), date(2027, 3, 10), date(2027, 3, 10)))
        self.assertEqual(art_am(self.db, date(2027, 3, 10)), KRANK)


class Route(unittest.TestCase):
    """POST /api/krank(/vorschau) am laufenden Server: Schutz, Grenzen, Attest, Fehler ohne Echo."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerem Datenordner auf einem freien Anschluss."""
        konfig.zuruecksetzen()
        cls.httpd, cls.db = server.erstellen(tempfile.mkdtemp(), 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Hält den Server an und setzt die Regeln zurück."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        konfig.zuruecksetzen()

    def setUp(self):
        """Jeder Test beginnt ohne Tage."""
        for t in self.db.tage_alle():
            self.db.tag_setzen(t.datum, 0, 0, "", "")

    def js(self, methode: str, pfad: str, daten, kopf: dict = None):
        """Schickt JSON (ab Werk mit JSON-Kopf) und liefert Status und Antwort-Text."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode(), headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def kranktage(self) -> list:
        """Alle gespeicherten Kranktage (mit und ohne Attest)."""
        return [t for t in self.db.tage_alle() if t.art in regeln.KRANK]

    def test_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        b = {"von": "2026-11-02", "bis": "2026-11-06"}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://boese.example"}):
            self.assertIn(self.js("POST", "/api/krank", b, kopf)[0], (403, 415), kopf)
        self.assertEqual(self.kranktage(), [])

    def test_eintragen_mit_attest(self):
        """Attest-Datum gilt für alle eingetragenen Tage (Krank mit Attest)."""
        s, text = self.js("POST", "/api/krank", {"von": "2026-11-02", "bis": "2026-11-06", "attest": "2026-11-03"})
        self.assertEqual(s, 200, text)
        tage = self.kranktage()
        self.assertEqual(len(tage), 5)
        self.assertTrue(all(t.attest == "2026-11-03" for t in tage), [(t.datum, t.attest) for t in tage])

    def test_eintragen_ohne_attest(self):
        s, text = self.js("POST", "/api/krank", {"von": "2026-11-02", "bis": "2026-11-04"})
        self.assertEqual(s, 200, text)
        self.assertEqual([(t.art, t.attest) for t in self.kranktage()], [(KRANK, "")] * 3)

    def test_datum_ausserhalb_1970_bis_2200(self):
        for von, bis in (("1969-12-29", "1970-01-02"), ("2026-11-02", "2201-01-01"), ("2026-02-30", "2026-03-02"), ("x" * 5000, "2026-11-02")):
            with self.subTest(von=von[:20], bis=bis):
                s, text = self.js("POST", "/api/krank/vorschau", {"von": von, "bis": bis})
                self.assertEqual(s, 400, text)
                self.assertNotIn("x" * 50, text)
        self.assertEqual(self.kranktage(), [])

    def test_ungueltiges_attest_abgelehnt_ohne_echo(self):
        for attest in (BOESE, "2026-13-01", "1969-12-31", ["2026-11-03"]):
            with self.subTest(attest=attest):
                s, text = self.js("POST", "/api/krank", {"von": "2026-11-02", "bis": "2026-11-04", "attest": attest})
                self.assertEqual(s, 400, text)
                self.assertNotIn("onerror", text)
                self.assertNotRegex(text, r"Traceback|File \"|Error\b")
        self.assertEqual(self.kranktage(), [])

    def test_unbekannte_art_ohne_echo(self):
        s, text = self.js("POST", "/api/planung/vorschau", {"art": BOESE, "von": "2026-11-02", "bis": "2026-11-04"})
        self.assertEqual(s, 400)
        self.assertNotIn("onerror", text)


class Oberflaeche(unittest.TestCase):
    """Knopf auf der Seite Krank, Wiederverwendung des Blatts aus „Urlaub planen“, Design-Zustand, Hilfe."""

    def test_knopf_auf_der_seite_krank(self):
        self.assertIn("Krank eintragen", lesen(os.path.join(WEB, "seiten", "krank.js")))

    def test_leerzustand_mit_knopf_statt_nur_satz(self):
        """Der alte Satz, Kranktage nur am Tag über „Art des Tages“ einzutragen, ist im Leerzustand ersetzt."""
        self.assertNotIn("Kranktage trägst du am Tag über „Art des Tages“ ein.", lesen(os.path.join(WEB, "seiten", "krank.js")))

    def test_blatt_nur_einmal(self):
        """Keine doppelte Logik: das Monats-Raster des Blatts gibt es genau einmal in der Oberfläche."""
        treffer = []
        for wurzel, _, dateien in os.walk(WEB):
            for name in dateien:
                if name.endswith(".js"):
                    treffer += [name] * len(re.findall(r"function planRaster\(", lesen(os.path.join(wurzel, name))))
        self.assertEqual(len(treffer), 1, treffer)
        self.assertNotIn("function planRaster(", lesen(os.path.join(WEB, "seiten", "krank.js")))

    def test_design_zustand_fuer_das_blatt(self):
        self.assertRegex(lesen(ZUSTAENDE_KRANK), r'"krank/[\w-]*(eintragen|blatt|zeitraum)[\w-]*"')

    def test_hilfe_nennt_den_knopf(self):
        hilfe = lesen(os.path.join(WEB, "seiten", "hilfe.js"))
        krank = hilfe.split("krank: {titel:", 1)[1].split("\n", 1)[0]
        self.assertIn("Krank eintragen", krank)


if __name__ == "__main__":
    unittest.main()
