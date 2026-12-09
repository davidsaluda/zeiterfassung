# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, urlaubsantrag (unabhängig vom Team geschrieben): Ein Antrag auf Erholungsurlaub kann seine ersten n
Tage als Angesparten Urlaub buchen. Prüft vor allem, dass die Vorschau genau den Stand zeigt, den das Eintragen danach wirklich ergibt
(je Konto getrennt), und die Route POST /api/planung mit dem Feld „angespart“ (JSON-Kopf, Herkunft, Grenzen, Fehler ohne Echo)."""
import http.client
import json
import os
import tempfile
import threading
import unittest
from collections import Counter
from datetime import date, timedelta

import server
from daten import konfig, rueckgaengig
from daten.db import Db
from kern import bericht, planung
from kern.regeln import Abschnitt
from routen import routen_zeiten
from tests.vorlage import SERVER_TAKT

HEUTE = date(2027, 1, 4)
ERHOLUNG, ANGESPART = "Erholungsurlaub", "Angesparter Urlaub"


def frei_angespart(db, jahr: int) -> float:
    """Freie Tage Angesparter Urlaub im Jahr, wie die Seite Urlaub sie zeigt (nutzbare Konten)."""
    return sum(k["rest"] for k in bericht.urlaub_stand(db, jahr)["konten"] if k["nutzbar"])


class MitDb(unittest.TestCase):
    """Wegwerf-Datenbank mit Konten 2024, 2025, 2026 je 15 Tage, Regeln ab Werk."""

    def setUp(self):
        """Regeln ab Werk (auch danach) und frische Datenbank."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.db = Db(os.path.join(ordner.name, "g.db"))
        for j in (2024, 2025, 2026):
            self.db.konto_setzen(j, 15)

    def antrag(self, von, bis, n, heute=HEUTE):
        """Vorschau und danach Eintragen eines Erholungsurlaubs mit n Tagen Angespartem Urlaub. Rückgabe: (Vorschau, Antwort)."""
        v = planung.vorschau(self.db, "urlaub", von, bis, heute=heute, angespart=n)
        return v, routen_zeiten.planen(self.db, "urlaub", v, angespart=n)

    def assertVorschauStimmt(self, v):
        """Jede Zeile der Vorschau: „nach“ ist der echte Stand nach dem Eintragen, im gebuchten Konto."""
        for z in v["jahre"]:
            with self.subTest(jahr=z["jahr"], konto=z["bezeichnung"]):
                echt = bericht.urlaub_stand(self.db, z["jahr"])["rest"] if z["bezeichnung"] == ERHOLUNG else frei_angespart(self.db, z["jahr"])
                self.assertEqual(z["nach"], echt)


class VorschauGleichEintrag(MitDb):
    """Die Vorschau verspricht nichts, was das Eintragen nicht hält (getrennte Konten)."""

    def test_pflichtfall_stand_danach_wie_versprochen(self):
        """30 Werktage ab 01.02.2027, davon 20 angespart: echter Stand danach 25 Angesparter Urlaub und 20 Erholungsurlaub."""
        v, r = self.antrag(date(2027, 2, 1), date(2027, 3, 12), 20)
        self.assertEqual(r["eingetragen"], 30)
        self.assertVorschauStimmt(v)
        self.assertEqual((frei_angespart(self.db, 2027), bericht.urlaub_stand(self.db, 2027)["rest"]), (25, 20))

    def test_konten_werden_nie_zusammengezaehlt(self):
        """Erholungsurlaub bleibt unberührt, wenn nur Angesparter Urlaub fällt, und umgekehrt."""
        v = planung.vorschau(self.db, "urlaub", date(2027, 2, 1), date(2027, 2, 5), heute=HEUTE, angespart=5)
        self.assertEqual([(z["bezeichnung"], z["vor"], z["nach"]) for z in v["jahre"]], [(ANGESPART, 45, 40)])
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["rest"], 30)

    def test_jahreswechsel_beide_jahre_wie_versprochen(self):
        """20.12.2027 bis 07.01.2028, davon 3 angespart: Erholungsurlaub 2027 senkt den Übertrag nach 2028; jede Zeile stimmt danach."""
        v, _ = self.antrag(date(2027, 12, 20), date(2028, 1, 7), 3, heute=date(2027, 12, 1))
        self.assertEqual({(z["jahr"], z["bezeichnung"]) for z in v["jahre"]}, {(2027, ANGESPART), (2027, ERHOLUNG), (2028, ERHOLUNG)})
        self.assertVorschauStimmt(v)

    def test_teilzeit_abschnitt_wie_versprochen(self):
        """Teilzeit Mo–Do im ganzen Jahr 2027 (Anspruch steht unter Einstellungen, der Abschnitt kürzt ihn nicht): Vorschau stimmt mit dem
        echten Stand danach, auch für den freien Freitag im Zeitraum."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        v, _ = self.antrag(date(2027, 2, 1), date(2027, 2, 12), 4)
        self.assertVorschauStimmt(v)

    def test_elternzeit_abschnitt_wie_versprochen(self):
        """Elternzeit März bis Mai 2027 kürzt den Erholungsurlaub; Vorschau stimmt mit dem echten Stand danach."""
        self.db.abschnitt_speichern(Abschnitt(date(2027, 3, 1), date(2027, 5, 31), 0.0, "elternzeit", ""))
        v, _ = self.antrag(date(2027, 6, 7), date(2027, 6, 18), 2)
        self.assertVorschauStimmt(v)

    def test_halber_tag_im_aeltesten_konto_wird_uebersprungen(self):
        """Konto 2024 hat nur 0,5 Tage: der angesparte Tag kommt aus 2025, in Vorschau und Eintrag gleich."""
        self.db.konto_setzen(2024, 0.5)
        v, _ = self.antrag(date(2027, 2, 1), date(2027, 2, 2), 1)
        a = next(z for z in v["jahre"] if z["bezeichnung"] == ANGESPART)
        self.assertEqual(a["aus_konten"], "1 aus 2025")
        self.assertEqual([t.konto for t in self.db.tage_alle() if t.art == "angespart"], [2025])

    def test_schaltjahr_29_februar_ist_ein_angesparter_tag(self):
        """28.02. bis 01.03.2028: 3 Werktage, die ersten 2 (28. und 29.02.) angespart."""
        self.antrag(date(2028, 2, 28), date(2028, 3, 1), 2, heute=date(2028, 1, 10))
        arten = {t.datum: t.art for t in self.db.tage_alle() if t.art}
        self.assertEqual(arten, {date(2028, 2, 28): "angespart", date(2028, 2, 29): "angespart", date(2028, 3, 1): "urlaub"})


class Reihenfolge(MitDb):
    """Die ersten n neuen Tage werden Angesparter Urlaub; vorhandene Tage und Feiertage zählen nicht mit."""

    def test_schon_eingetragener_tag_zaehlt_nicht_zu_n(self):
        """01.02. ist schon Erholungsurlaub: n = 2 trifft 02. und 03.02."""
        routen_zeiten.tag_speichern(self.db, {"datum": "2027-02-01", "art": "urlaub"}, b := routen_zeiten.Vormerkung())
        self.db.tage_setzen(b)
        self.antrag(date(2027, 2, 1), date(2027, 2, 5), 2)
        self.assertEqual(sorted(t.datum.day for t in self.db.tage_alle() if t.art == "angespart"), [2, 3])

    def test_feiertag_am_anfang_wird_uebersprungen(self):
        """Ostermontag 29.03.2027 am Anfang: n = 1 trifft den 30.03."""
        self.antrag(date(2027, 3, 29), date(2027, 4, 2), 1)
        self.assertEqual([t.datum for t in self.db.tage_alle() if t.art == "angespart"], [date(2027, 3, 30)])

    def test_rueckgaengig_text_nennt_beide_teile_in_reihenfolge(self):
        _, r = self.antrag(date(2027, 2, 1), date(2027, 2, 5), 1)
        self.assertEqual(r["rueckgaengig"]["text"], "1 Tag Angesparter Urlaub und 4 Tage Erholungsurlaub eingetragen.")

    def test_rueckgaengig_stellt_beide_konten_wieder_her(self):
        _, r = self.antrag(date(2027, 2, 1), date(2027, 3, 12), 20)
        rueckgaengig.anwenden(self.db, r["rueckgaengig"]["id"])
        self.assertEqual((frei_angespart(self.db, 2027), bericht.urlaub_stand(self.db, 2027)["rest"]), (45, 30))

    def test_nur_wochenende_mit_n_eins_ist_fehler(self):
        """Sa/So 06.–07.02.2027: kein neuer Tag, n = 1 geht nicht; n = 0 ergibt keine Zeile."""
        with self.assertRaises(planung.PlanFehler):
            planung.vorschau(self.db, "urlaub", date(2027, 2, 6), date(2027, 2, 7), heute=HEUTE, angespart=1)
        self.assertEqual(planung.vorschau(self.db, "urlaub", date(2027, 2, 6), date(2027, 2, 7), heute=HEUTE)["jahre"], [])

    def test_n_gleich_kalendertage_aber_mehr_als_werktage_ist_fehler(self):
        """01.–07.02.2027 hat 7 Kalendertage, aber 5 Werktage: n = 7 ist zu viel (lesbare Meldung)."""
        with self.assertRaises(planung.PlanFehler) as f:
            planung.vorschau(self.db, "urlaub", date(2027, 2, 1), date(2027, 2, 7), heute=HEUTE, angespart=7)
        self.assertIn("5", str(f.exception))


class Route(unittest.TestCase):
    """POST /api/planung und /api/planung/vorschau über einen echten Server mit Wegwerf-Ordner."""

    VON = date.today() + timedelta(days=60)

    def setUp(self):
        """Eigener Server je Test (keine geteilten Daten), Konten der drei Vorjahre des Zeitraums je 15 Tage."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.httpd, self.db = server.erstellen(ordner.name, 0)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.von = self.VON - timedelta(days=self.VON.weekday())          # ein Montag
        for j in range(self.von.year - 3, self.von.year):
            self.db.konto_setzen(j, 15)
        self.koerper = {"art": "urlaub", "von": self.von.isoformat(), "bis": (self.von + timedelta(days=4)).isoformat()}

    def post(self, pfad, daten, kopf=None):
        """POST mit JSON; Rückgabe (Status, Rohtext)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        try:
            c.request("POST", pfad, body=json.dumps(daten).encode(), headers=kopf or {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def geplant(self):
        """Arten der eingetragenen Tage."""
        return Counter(t.art for t in self.db.tage_alle() if t.art)

    def test_zahl_als_text_wird_angenommen(self):
        """Das Plus/Minus-Feld kann „2“ als Text schicken: 2 angespart, 3 Erholungsurlaub."""
        s, b = self.post("/api/planung", {**self.koerper, "angespart": "2"})
        self.assertEqual(s, 200, b[:200])
        self.assertEqual(self.geplant(), {"angespart": 2, "urlaub": 3})

    def test_vorschau_schreibt_nichts(self):
        s, _ = self.post("/api/planung/vorschau", {**self.koerper, "angespart": 2})
        self.assertEqual((s, self.geplant()), (200, Counter()))

    def test_fehlendes_oder_null_feld_wie_heute(self):
        for wert in (None, 0, "0"):
            with self.subTest(wert=wert):
                s, b = self.post("/api/planung/vorschau", {**self.koerper, "angespart": wert})
                self.assertEqual(s, 200, b[:200])
                self.assertEqual([j["bezeichnung"] for j in json.loads(b)["jahre"]], [ERHOLUNG])

    def test_mehr_als_frei_gesperrt_nichts_geschrieben(self):
        """Ohne Konten: 1 Tag angespart ist gesperrt, 400, nichts eingetragen, auch kein Erholungsurlaub."""
        for j in range(self.von.year - 3, self.von.year):
            self.db.konto_setzen(j, 0)
        s, b = self.post("/api/planung", {**self.koerper, "angespart": 1})
        self.assertEqual(s, 400, b[:200])
        self.assertEqual(self.geplant(), Counter())

    def test_bei_anderer_art_abgelehnt(self):
        for art in ("angespart", "gleittag", "familientag", "sonderurlaub_tag"):
            with self.subTest(art=art):
                s, _ = self.post("/api/planung", {**self.koerper, "art": art, "angespart": 1})
                self.assertEqual(s, 400)
        self.assertEqual(self.geplant(), Counter())

    def test_fehler_ohne_echo_und_ohne_interna(self):
        for wert in ("<script>alert(1)</script>", "9" * 5000, 10 ** 30, -10 ** 30, 2.5, False, ""):
            with self.subTest(wert=str(wert)[:20]):
                s, b = self.post("/api/planung/vorschau", {**self.koerper, "angespart": wert})
                self.assertEqual(s, 400, b[:200])
                self.assertNotIn(b"<script>", b)
                self.assertNotIn(b"999999999", b)
                self.assertNotIn(b"Traceback", b)
                self.assertNotIn(b"File \"", b)

    def test_fremde_seite_und_falscher_kopf_schreiben_nichts(self):
        daten = {**self.koerper, "angespart": 2}
        for kopf in ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://fremd.example"}):
            with self.subTest(kopf=kopf):
                s, _ = self.post("/api/planung", daten, kopf)
                self.assertIn(s, (400, 403, 415))
        self.assertEqual(self.geplant(), Counter())


if __name__ == "__main__":
    unittest.main()
