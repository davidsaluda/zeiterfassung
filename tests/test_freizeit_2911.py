# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Punkt 15: Karte „Freizeitkonto“ unter Abwesenheit › Sondertage.
Rechenkern woche.freizeit_verlauf (aus freizeit_tag, seit Beginn der Konten bis heute, neueste zuerst), Route GET /api/freizeit/verlauf
(nur lesend, Fehler ohne Echo) und die Demo (Arbeit an freien Tagen und Freizeitausgleich). Erwartungswerte von Hand gerechnet:
Vollzeit 40 Stunden Mo–Fr = 480 Minuten Tagessoll, Bayern."""
import http.client
import json
import re
import shutil
import unittest
from datetime import date
from unittest import mock

from daten import demo
from daten import konfig
from kern import woche
from kern.regeln import Abschnitt
from tests import webtext
from tests.test_ui_abwesenheit import node, urlaub_antwort
from tests.vorlage import standard_db as _db
from tests import vorlage

HEUTE = date(2025, 6, 30)
SAMSTAG = date(2025, 3, 8)
TAG_DER_ARBEIT = date(2025, 5, 1)                       # Donnerstag, Feiertag in Bayern
FREITAG = date(2025, 3, 14)


class FreizeitVerlauf(unittest.TestCase):
    """woche.freizeit_verlauf: Listen „Geleistet“ und „Genommen“ seit Beginn der Konten."""

    def setUp(self):
        """Legt die Testdatenbank an."""
        self.db = _db(self)

    def verlauf(self, heute=HEUTE):
        """Liefert den Freizeit-Verlauf bis heute im Format hh:mm."""
        return woche.freizeit_verlauf(self.db, heute, "hhmm")

    def test_leer_ohne_eintraege(self):
        """Ohne Einträge: beide Listen leer, Summen und Stand 0."""
        v = self.verlauf()
        self.assertEqual((v["geleistet"], v["genommen"], v["geleistet_min"], v["genommen_min"], v["verfuegbar_min"]), ([], [], 0, 0, 0))
        self.assertTrue(v["an"])

    def test_wochenende_zaehlt_als_geleistet(self):
        """Samstag 4 Stunden: ein Eintrag „Geleistet“ mit Datum, Wochentag und Dauer."""
        self.db.tag_setzen(SAMSTAG, 240, 0, "", "")
        v = self.verlauf()
        self.assertEqual(v["geleistet"], [{"datum": "2025-03-08", "text": "Sa, 08.03.2025", "min": 240, "dauer": "04:00"}])
        self.assertEqual((v["genommen"], v["geleistet_min"], v["geleistet_summe"]), ([], 240, "04:00"))

    def test_feiertag_zaehlt_als_geleistet(self):
        """Arbeit am 01.05. (Feiertag) geht aufs Freizeitkonto, ein normaler Werktag nicht."""
        self.db.tag_setzen(TAG_DER_ARBEIT, 0, 120, "", "")
        self.db.tag_setzen(date(2025, 5, 2), 600, 0, "", "")
        self.assertEqual([(g["datum"], g["min"]) for g in self.verlauf()["geleistet"]], [("2025-05-01", 120)])

    def test_freizeitausgleich_zaehlt_tagessoll(self):
        """Freizeitausgleich am Freitag: „Genommen“ mit dem Tagessoll 480 Minuten."""
        self.db.tag_setzen(SAMSTAG, 480, 0, "", "")
        self.db.tag_setzen(FREITAG, 0, 0, "freizeit", "")
        v = self.verlauf()
        self.assertEqual(v["genommen"], [{"datum": "2025-03-14", "text": "Fr, 14.03.2025", "min": 480, "dauer": "08:00"}])
        self.assertEqual((v["genommen_min"], v["genommen_summe"], v["verfuegbar_min"]), (480, "08:00", 0))

    def test_neueste_zuerst_ueber_den_jahreswechsel(self):
        """Sa 28.12.2024 und Sa 04.01.2025 geleistet, Fr 03.01.2025 genommen: neueste zuerst, Stand = Summe."""
        self.db.tag_setzen(date(2024, 12, 28), 300, 0, "", "")
        self.db.tag_setzen(date(2025, 1, 4), 100, 0, "", "")
        self.db.tag_setzen(date(2025, 1, 3), 0, 0, "freizeit", "")
        v = self.verlauf()
        self.assertEqual([g["datum"] for g in v["geleistet"]], ["2025-01-04", "2024-12-28"])
        self.assertEqual([g["datum"] for g in v["genommen"]], ["2025-01-03"])
        self.assertEqual(v["verfuegbar_min"], 300 + 100 - 480)
        self.assertEqual(v["verfuegbar"], "−01:20")

    def test_startsaldo_und_stand_passen_zusammen(self):
        """Startsaldo 1:30: Stand = Start + geleistet − genommen = woche.freizeit_konto."""
        self.db.startkonto_setzen("freizeit", 90)
        self.db.tag_setzen(SAMSTAG, 240, 0, "", "")
        v = self.verlauf()
        self.assertEqual((v["start_min"], v["start"]), (90, "+01:30"))
        self.assertEqual(v["verfuegbar_min"], 90 + 240)
        self.assertEqual(v["verfuegbar_min"], woche.freizeit_konto(self.db, HEUTE))

    def test_vor_dem_beginn_zaehlt_nicht(self):
        """Startwerte ab 01.04.2025: der Samstag im März fehlt in der Liste (wie im Konto)."""
        self.db.tag_setzen(SAMSTAG, 240, 0, "", "")
        self.db.tag_setzen(date(2025, 4, 5), 60, 0, "", "")
        self.db.startwerte_setzen({"ab": "2025-04-01", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        v = self.verlauf()
        self.assertEqual([g["datum"] for g in v["geleistet"]], ["2025-04-05"])
        self.assertEqual(v["verfuegbar_min"], woche.freizeit_konto(self.db, HEUTE))

    def test_nach_heute_zaehlt_nicht(self):
        """Ein geplanter Freizeitausgleich nach heute steht noch nicht in „Genommen“ (wie im Stand heute)."""
        self.db.tag_setzen(date(2025, 7, 4), 0, 0, "freizeit", "")
        self.assertEqual(self.verlauf()["genommen"], [])

    def test_teilzeit_zaehlt_ihr_tagessoll(self):
        """Teilzeit 20 Stunden Mo–Fr: Freizeitausgleich kostet 240 Minuten."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 1, 1), date(2025, 12, 31), 20.0, "teilzeit"))
        self.db.tag_setzen(FREITAG, 0, 0, "freizeit", "")
        self.assertEqual([(g["datum"], g["min"]) for g in self.verlauf()["genommen"]], [("2025-03-14", 240)])

    def test_null_minuten_fehlen_in_der_liste(self):
        """Samstag mit 0 Minuten (nur Anmerkung) und Freizeitausgleich am Freitag mit 0 Stunden (Stunden je Tag, Teilzeit Mo–Do): kein Eintrag."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 1, 1), date(2025, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do", tagesminuten="Mo:480,Di:480,Mi:480,Do:480"))
        self.db.tag_setzen(SAMSTAG, 0, 0, "", "nur notiert")
        self.db.tag_setzen(FREITAG, 0, 0, "freizeit", "")
        v = self.verlauf()
        self.assertEqual((v["geleistet"], v["genommen"]), ([], []))

    def test_mitternacht_zaehlt_am_gebuchten_tag(self):
        """Samstag bis 24:00 (Kommen 16:00, Gehen 24:00): 480 Minuten am Samstag, nichts am Sonntag."""
        self.db.tag_setzen(SAMSTAG, 480, 0, "", "", kommen=960, gehen=1440)
        self.assertEqual([(g["datum"], g["min"]) for g in self.verlauf()["geleistet"]], [("2025-03-08", 480)])

    def test_modul_aus_leere_listen(self):
        """Modul Freizeitkonto aus: an False, beide Listen leer."""
        self.db.tag_setzen(SAMSTAG, 240, 0, "", "")
        with mock.patch.dict(konfig.CFG, {"module_aus": ["freizeit"]}):
            v = self.verlauf()
        self.assertEqual((v["an"], v["geleistet"], v["genommen"]), (False, [], []))

    def test_dezimal_zeitformat(self):
        """Zeitformat dezimal: Dauer 4,50 statt 04:30."""
        self.db.tag_setzen(SAMSTAG, 270, 0, "", "")
        self.assertEqual(woche.freizeit_verlauf(self.db, HEUTE, "dezimal")["geleistet"][0]["dauer"], "4,50")


class FreizeitVerlaufRoute(unittest.TestCase):
    """GET /api/freizeit/verlauf: nur lesend, Fehler ohne Echo."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank auf einem freien Port."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def anfrage(self, methode, pfad, kopf=None, koerper=None):
        """Anfrage an den Testdienst -> (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=koerper, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_get_liefert_listen_und_stand(self):
        status, text = self.anfrage("GET", "/api/freizeit/verlauf")
        self.assertEqual(status, 200)
        v = json.loads(text)
        for feld in ("an", "verfuegbar", "verfuegbar_min", "start", "start_min", "geleistet", "geleistet_min", "geleistet_summe", "genommen", "genommen_min", "genommen_summe"):
            self.assertIn(feld, v)

    def test_schreiben_abgelehnt(self):
        """POST, PUT und DELETE auf die Route: abgelehnt, nichts geändert."""
        kopf = {"Content-Type": "application/json"}
        for methode in ("POST", "PUT", "DELETE"):
            with self.subTest(methode=methode):
                status, _ = self.anfrage(methode, "/api/freizeit/verlauf", kopf, b"{}")
                self.assertGreaterEqual(status, 400)

    def test_unterpfad_ohne_echo(self):
        status, text = self.anfrage("GET", "/api/freizeit/verlauf/%3Cscript%3Exy%3C/script%3E")
        self.assertGreaterEqual(status, 400)
        for wort in ("<script>", "%3Cscript", "Traceback", ".py"):
            self.assertNotIn(wort, text)


class DemoMitFreizeit(unittest.TestCase):
    """Demo mit Modul Freizeitkonto: zufällige Arbeit an freien Tagen und mindestens ein Freizeitausgleich in der Liste."""

    def test_geleistet_und_genommen_ueber_mehrere_samen(self):
        heute = date(2026, 11, 18)
        for samen in range(5):
            with self.subTest(samen=samen):
                db = _db(self)
                demo.befuellen(db, heute, samen)
                v = woche.freizeit_verlauf(db, heute, "hhmm")
                self.assertTrue(v["geleistet"], "keine Arbeit an freien Tagen")
                self.assertTrue(v["genommen"], "kein Freizeitausgleich")


def _zeile(i: int) -> dict:
    """Zeile einer Liste des Freizeitkontos (erfunden)."""
    return {"datum": f"2026-10-{i:02d}", "text": f"Sa, {i:02d}.10.2026", "min": 60, "dauer": "01:00"}


SALDO_KLASSE = next(z for z in webtext.lesen(webtext.GESAMT_SKRIPT).splitlines() if z.startswith("const saldoKlasse ="))   # Helfer der Karte für node()
# Stand des Freizeitkontos (stempeluhr.js, Auftrag 14.12.2026 T3) ohne laufende Uhr
FREIZEIT_STAND = webtext.block(webtext.lesen("stempeluhr.js"), "function freizeitStand(") + "\nconst laufendeFreizeit = () => 0;"


def freizeit_antwort(geleistet=(), genommen=(), verfuegbar_min=150) -> dict:
    """Antwort von GET /api/freizeit/verlauf (erfunden)."""
    return {"an": True, "verfuegbar": "+02:30", "verfuegbar_min": verfuegbar_min, "start": "+00:30", "start_min": 30,
            "geleistet": list(geleistet), "genommen": list(genommen), "geleistet_min": 60 * len(geleistet), "genommen_min": 60 * len(genommen),
            "geleistet_summe": "%02d:00" % len(geleistet), "genommen_summe": "%02d:00" % len(genommen)}


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FreizeitKarte(unittest.TestCase):
    """Karte „Freizeitkonto“ der Seite Sondertage (in Node mit erfundenen Antworten)."""

    SALDO = SALDO_KLASSE + "\n" + FREIZEIT_STAND

    def seite(self, f, aus=()):
        """HTML der Seite Sondertage mit der Freizeit-Antwort f und abgeschalteten Modulen aus."""
        return node("seiten/sondertage.js", "seiteSondertage()", {"GET /urlaub/2026": urlaub_antwort(), "GET /freizeit/verlauf": f},
                    {"module_aus": list(aus)}, self.SALDO)

    def test_stand_start_und_listen(self):
        html = self.seite(freizeit_antwort([_zeile(3)], [_zeile(2)]))
        self.assertIn(">Freizeitkonto</h2>", html)
        self.assertIn('<span>Verfügbar (heute)</span><b><span id="fz-konto" class="saldo plus" data-min="150" data-gezeigt="150">+02:30</span></b>', html)
        self.assertIn("<span>Startsaldo</span><b>+00:30</b>", html)
        self.assertIn(f'href="{"#/einstellungen/person"}">Stand festlegen</a>', html)
        self.assertIn(">Geleistet</h3>", html)
        self.assertIn(">Genommen</h3>", html)
        self.assertIn("<td>Sa, 03.10.2026</td><td>01:00</td>", html)
        self.assertIn(' data-modul="freizeit"', html)

    def test_listentitel_als_zwischenueberschrift(self):
        """D17 (12.12.2026): „Geleistet“ und „Genommen“ sind Gruppen der Karte (h3.unter), nicht größer als der Kartentitel; auch leer."""
        for antwort in (freizeit_antwort([_zeile(3)], [_zeile(2)]), freizeit_antwort()):
            html = self.seite(antwort)
            self.assertIn('<h3 class="unter" id="so-frei-geleistet">Geleistet</h3>', html)
            self.assertIn('<h3 class="unter" id="so-frei-genommen">Genommen</h3>', html)

    def test_minus_rot(self):
        self.assertIn('class="saldo minus"', self.seite(freizeit_antwort(verfuegbar_min=-30)))

    def test_leere_listen_mit_hinweis(self):
        html = self.seite(freizeit_antwort())
        self.assertIn("Noch keine Arbeit an freien Tagen.", html)
        self.assertIn("Noch kein Freizeitausgleich genommen.", html)
        self.assertNotIn("<table", html[html.index(">Freizeitkonto</h2>"):])

    def test_lange_liste_alle_zeigen(self):
        """25 Tage: 20 sofort, 5 hinter „Alle zeigen“."""
        html = self.seite(freizeit_antwort([_zeile(i) for i in range(25, 0, -1)]))
        sofort, _, rest = html.partition("<details")
        self.assertEqual(len(re.findall("<td>Sa, ", sofort)), 20)
        self.assertIn("Alle zeigen (5 weitere)", rest)
        self.assertEqual(len(re.findall("<td>Sa, ", rest)), 5)

    def test_genau_zwanzig_ohne_alle_zeigen(self):
        self.assertNotIn("Alle zeigen", self.seite(freizeit_antwort([_zeile(i) for i in range(20, 0, -1)])))

    def test_texte_maskiert(self):
        z = {**_zeile(1), "text": "<img src=x>", "dauer": "<b>"}
        html = self.seite(freizeit_antwort([z]))
        self.assertNotIn("<img src=x>", html)
        self.assertIn("&lt;img src=x&gt;", html)

    def test_nur_freizeit_an(self):
        """Sonderurlaub, Kind krank und Dienstbefreiung aus: nur die Karte Freizeitkonto, kein leeres Raster."""
        html = self.seite(freizeit_antwort(), ["sonderurlaub", "kind_krank", "dienstbefreiung"])
        self.assertIn(">Freizeitkonto</h2>", html)
        self.assertNotIn("Sonderurlaub 2026", html)
        self.assertNotIn("gitter paar", html)

    def test_freizeit_aus_keine_karte(self):
        html = node("seiten/sondertage.js", "seiteSondertage()", {"GET /urlaub/2026": urlaub_antwort()}, {"module_aus": ["freizeit"]})
        self.assertNotIn("Freizeitkonto", html)


class FreizeitKachel(unittest.TestCase):
    """Kachel „Freizeitkonto“ der Übersicht zeigt auf Sondertage, nicht mehr auf Einstellungen › Person."""

    def test_ziel_sondertage(self):
        zeile = next(z for z in webtext.lesen("seiten/start.js").splitlines() if 'freizeit: kachel("Freizeitkonto"' in z)
        self.assertIn('"sondertage"', zeile)
        self.assertNotIn("einstellungen/person", zeile)


if __name__ == "__main__":
    unittest.main()
