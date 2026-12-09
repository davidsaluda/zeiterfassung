# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (unabhängig vom Bauteam) zur neuen Art „Dienstbefreiung“ (Entscheidung des Entwicklers 09.12.2026).
Ganzer Tag: erfüllt wie Sonderurlaub (Gleitzeit-Saldo 0), kein Abzug vom Urlaub, nur an Soll-Tagen. Stundenweise: Minuten zählen für Soll/Ist
und Gleitzeit wie gearbeitet, nie in die Quote (weder HO noch Büro), keine Arbeitszeit für Pausen, Kappzeit und Tagesgrenze, höchstens
Tagessoll minus Gearbeitetes, 0 Minuten abgewiesen. Eigener Zähler ohne Jahreslimit. Grenzfälle: Jahreswechsel, Schaltjahr, Feiertag,
Teilzeit (Stunden je Tag) und Elternzeit, 0 Minuten, Mitternacht, Zeitumstellung; Route PUT /api/tag mit JSON-Kopf, Herkunft, Grenzen, Fehler ohne Echo.
Erwartungswerte von Hand: Vollzeit 40 Stunden Mo–Fr = 480 Minuten, Bayern.

Der Schlüssel der Art wird über den sichtbaren Namen gefunden (regeln.ARTEN). Annahmen über Namen, die der Auftrag nicht festlegt, stehen
gebündelt unter ANNAHMEN; passt das Bauteam einen Namen anders, wird nur dort geändert."""
import http.client
import json
import unittest
from datetime import date

import server
from ausgabe import dokument, export
from daten import demo, konfig
from kern import bericht, eintraege_pruefen, regeln, woche
from kern.regeln import Abschnitt, Tag
from routen import routen_zeiten as rz
from routen.eingabe import Fehler
from tests.vorlage import server_klasse_starten, standard_db as _db

NAME = "Dienstbefreiung"
TAGESSOLL = 480
MITTWOCH = date(2025, 6, 11)
FEIERTAG = date(2025, 5, 1)              # Tag der Arbeit, Donnerstag
SCHALTTAG = date(2028, 2, 29)            # Dienstag
ZEITUMSTELLUNG = date(2026, 10, 25)      # Sonntag, Herbst: doppelte Stunde
VOR_NEUJAHR, NACH_NEUJAHR = date(2025, 12, 30), date(2026, 1, 2)   # Di und Fr; 31.12. und 01.01. sind (je nach Regel) frei

# ANNAHMEN (abgeglichen mit dem Zwischenstand des Bauteams 09.12. 11:26): Feld der gutgeschriebenen Minuten am Tag und in PUT /api/tag,
# Art eines Arbeitstags mit stundenweiser Befreiung (normaler Tag), Zähler in regeln.summe und bericht.jahr (ganze Tage, Minuten).
BEFREIT_FELD = "befreit"
STUNDEN_ART = ""
ZAEHLER_TAGE, ZAEHLER_MIN = "dienstbefreiung", "befreit_min"


def art() -> str:
    """Schlüssel der Art „Dienstbefreiung“ in regeln.ARTEN; fehlt sie, schlägt der Test mit „Art fehlt“ fehl."""
    k = next((k for k, v in regeln.ARTEN.items() if v == NAME), None)
    if k is None:
        raise AssertionError("Art fehlt: „Dienstbefreiung“ nicht in regeln.ARTEN")
    return k


def stundenweise(d: date, ho: int, dst: int, befreit: int) -> Tag:
    """Arbeitstag mit stundenweiser Dienstbefreiung (Annahme: Art STUNDEN_ART, Minuten im Feld BEFREIT_FELD)."""
    art()
    return Tag(d, ho, dst, STUNDEN_ART, **{BEFREIT_FELD: befreit})


def ganzer_tag(d: date) -> Tag:
    """Ganzer Tag Dienstbefreiung ohne Minuten."""
    return Tag(d, 0, 0, art())


class GanzerTag(unittest.TestCase):
    """Ganzer Tag: verhält sich in Gleitzeit, Soll, Quote und Urlaub wie Sonderurlaub, zählt aber im eigenen Zähler."""

    def setUp(self):
        """Legt die Testdatenbank an (Standardregeln)."""
        self.db = _db(self)
        self.ab = self.db.abschnitte()

    def summe(self, tage, von=date(2025, 1, 1), bis=date(2025, 12, 31)):
        """regeln.summe über das Jahr ohne eigene freie Tage, Stichtag nach dem Zeitraum."""
        return regeln.summe(tage, set(), self.ab, von, bis, stichtag=date(2099, 1, 1))

    def test_saldo_null_wie_sonderurlaub(self):
        """Mi 11.06.2025: Saldo des Tages 0 (erfüllt), gleich wie Sonderurlaub; ein leerer Tag hätte −480."""
        self.assertEqual(woche.saldo_tag(MITTWOCH, Tag(MITTWOCH, art=regeln.SONDERURLAUB), set(), self.ab), 0)
        self.assertEqual(woche.saldo_tag(MITTWOCH, ganzer_tag(MITTWOCH), set(), self.ab), 0)
        self.assertEqual(woche.saldo_tag(MITTWOCH, None, set(), self.ab), -TAGESSOLL)

    def test_summe_wie_sonderurlaub_ohne_urlaubsabzug(self):
        """Gleiche Summe wie Sonderurlaub in Soll, Ist, Quote, Urlaub; Zähler Dienstbefreiung 1, Sonderurlaub 0."""
        arbeit = Tag(date(2025, 6, 10), 300, 180)
        s = self.summe([arbeit, Tag(MITTWOCH, art=regeln.SONDERURLAUB)])
        d = self.summe([arbeit, ganzer_tag(MITTWOCH)])
        self.assertEqual(d["ist_soll_min"] - d["soll_min"], s["ist_soll_min"] - s["soll_min"])   # erfüllt; ob Soll gestrichen oder Ist gutgeschrieben, ist offen
        for k in ("ist_min", "ho_min", "dst_min", "quote", "ho_tage", "dst_tage", "urlaub", "angespart", "gleittage", "geplant_min"):
            self.assertEqual(d[k], s[k], k)
        self.assertEqual((d[ZAEHLER_TAGE], d["sonderurlaub"], s.get(ZAEHLER_TAGE, 0)), (1, 0, 0))

    def test_kein_jahreslimit(self):
        """40 ganze Tage im Jahr (mehr als jedes Limit der anderen Arten) gehen alle durch die Eingabeprüfung."""
        tage, d = {}, date(2025, 1, 2)
        while len(tage) < 40:
            if regeln.ist_soll_tag(d, set(), self.ab):
                regeln.ganzen_tag_pruefen(d, art(), 0, set(), self.ab, tage)
                tage[d] = art()
            d = d.fromordinal(d.toordinal() + 1)
        self.assertEqual(self.summe([ganzer_tag(x) for x in tage])[ZAEHLER_TAGE], 40)

    def test_jahreswechsel_zaehlt_je_jahr(self):
        """Di 30.12.2025 und Fr 02.01.2026: je Jahr ein Tag, nichts wandert ins andere Jahr."""
        tage = [ganzer_tag(VOR_NEUJAHR), ganzer_tag(NACH_NEUJAHR)]
        self.assertEqual(self.summe(tage)[ZAEHLER_TAGE], 1)
        self.assertEqual(self.summe(tage, date(2026, 1, 1), date(2026, 12, 31))[ZAEHLER_TAGE], 1)

    def test_feiertag_zaehlt_nicht(self):
        """Am Feiertag gespeichert (z. B. alte Sicherung): kein Zähler, kein Saldo."""
        self.assertEqual(self.summe([ganzer_tag(FEIERTAG)])[ZAEHLER_TAGE], 0)
        self.assertEqual(woche.saldo_tag(FEIERTAG, ganzer_tag(FEIERTAG), set(), self.ab), 0)

    def test_teilzeit_stunden_je_tag(self):
        """Abschnitt Mo 480, Di 360 (Weg 3): Di ganz befreit ist erfüllt (Saldo 0), leer wäre −360."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 6, 1), date(2025, 6, 30), 14.0, "teilzeit", "Mo,Di", tagesminuten="Mo:480,Di:360"))
        ab, di = self.db.abschnitte(), date(2025, 6, 10)
        self.assertEqual(woche.saldo_tag(di, None, set(), ab), -360)
        self.assertEqual(woche.saldo_tag(di, ganzer_tag(di), set(), ab), 0)


class Stundenweise(unittest.TestCase):
    """Stundenweise: Gleitzeit wie gearbeitet, Quote und HO-/Büro-Tage unberührt."""

    def setUp(self):
        """Legt die Testdatenbank an (Standardregeln)."""
        self.db = _db(self)
        self.ab = self.db.abschnitte()

    def summe(self, tage):
        """regeln.summe über 2025 ohne eigene freie Tage, Stichtag nach dem Zeitraum."""
        return regeln.summe(tage, set(), self.ab, date(2025, 1, 1), date(2025, 12, 31), stichtag=date(2099, 1, 1))

    def test_buero_tag_mit_arzttermin(self):
        """Büro 5:00 plus 2:00 befreit: Saldo −60; Quote, Büro-Tage, Ist der Quote wie ohne Befreiung; Zähler 120 Minuten."""
        ohne, mit = Tag(MITTWOCH, 0, 300), stundenweise(MITTWOCH, 0, 300, 120)
        self.assertEqual(woche.saldo_tag(MITTWOCH, ohne, set(), self.ab), -180)
        self.assertEqual(woche.saldo_tag(MITTWOCH, mit, set(), self.ab), -60)
        a, b = self.summe([ohne]), self.summe([mit])
        for k in ("ho_min", "dst_min", "ist_min", "quote", "quote_rot", "ho_tage", "dst_tage", "ho_rest", "soll_min"):
            self.assertEqual(b[k], a[k], k)
        self.assertEqual(b["ist_soll_min"], a["ist_soll_min"] + 120)
        self.assertEqual(b[ZAEHLER_MIN], 120)

    def test_ho_tag_bleibt_ho_tag_quote_unveraendert(self):
        """HO 6:00 plus 2:00 befreit: Saldo 0, Quote weiter 100 % HO (nicht verdünnt), HO-Tag bleibt HO-Tag."""
        mit = stundenweise(MITTWOCH, 360, 0, 120)
        s = self.summe([mit, Tag(date(2025, 6, 12), 0, 480)])
        self.assertEqual(woche.saldo_tag(MITTWOCH, mit, set(), self.ab), 0)
        self.assertEqual((s["ho_min"], s["dst_min"], s["ist_min"], s["ho_tage"], s["dst_tage"]), (360, 480, 840, 1, 1))
        self.assertEqual(s["quote"], 360 / 840)

    def test_ho_und_buero_bleibt_buero_tag(self):
        """HO 2:00, Büro 2:00, befreit 2:00: zählt als Büro-Tag wie ohne Befreiung."""
        s = self.summe([stundenweise(MITTWOCH, 120, 120, 120)])
        self.assertEqual((s["ho_tage"], s["dst_tage"], s["ist_min"]), (0, 1, 240))

    def test_teilzeit_saldo_mit_tagessoll_des_wochentags(self):
        """Weg 3 Di 360: 4:00 Büro + 2:00 befreit = erfüllt, Saldo 0 (nicht gegen 480 gerechnet)."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 6, 1), date(2025, 6, 30), 14.0, "teilzeit", "Mo,Di", tagesminuten="Mo:480,Di:360"))
        di = date(2025, 6, 10)
        self.assertEqual(woche.saldo_tag(di, stundenweise(di, 0, 240, 120), set(), self.db.abschnitte()), 0)

    def test_jahreswechsel_minuten_je_jahr(self):
        """30.12.2025 90 Minuten, 02.01.2026 45 Minuten: je Jahr nur die eigenen Minuten."""
        tage = [stundenweise(VOR_NEUJAHR, 0, 300, 90), stundenweise(NACH_NEUJAHR, 0, 300, 45)]
        self.assertEqual(regeln.summe(tage, set(), self.ab, date(2025, 1, 1), date(2025, 12, 31), stichtag=date(2099, 1, 1))[ZAEHLER_MIN], 90)
        self.assertEqual(regeln.summe(tage, set(), self.ab, date(2026, 1, 1), date(2026, 12, 31), stichtag=date(2099, 1, 1))[ZAEHLER_MIN], 45)

    def test_feiertag_keine_gutschrift(self):
        """Arbeit am Feiertag gehört zum Freizeitkonto; Befreiung dort schreibt nichts gut (kein Saldo, kein Freizeit-Plus durch die Befreiung)."""
        t = stundenweise(FEIERTAG, 0, 60, 120)
        self.assertEqual(woche.saldo_tag(FEIERTAG, t, set(), self.ab), 0)
        self.assertEqual(woche.freizeit_tag(FEIERTAG, t, set(), self.ab), 60)


class Eingabe(unittest.TestCase):
    """PUT-Eingabe (tag_speichern): Soll-Tag, Grenzen, 0 Minuten; Befreiung ist keine Arbeitszeit für Pausen, Kappzeit, Tagesgrenze."""

    def setUp(self):
        """Legt die Testdatenbank an (Standardregeln)."""
        self.db = _db(self)

    def speichern(self, datum: date, **p):
        """tag_speichern mit Art Dienstbefreiung."""
        return rz.tag_speichern(self.db, {"datum": datum.isoformat(), "art": art(), "ho": "", "dst": "", "notiz": "", **p})

    def gespeichert(self, datum: date):
        """Der gespeicherte Tag oder None."""
        return next((t for t in self.db.tage(datum.year) if t.datum == datum), None)

    def test_ganzer_tag_soll_tag_ja_feiertag_wochenende_nein(self):
        self.speichern(MITTWOCH)
        self.assertEqual(self.gespeichert(MITTWOCH).art, art())
        for d in (FEIERTAG, date(2025, 6, 14)):
            with self.subTest(d=d), self.assertRaises(Fehler):
                self.speichern(d)

    def test_schaltjahr(self):
        """Di 29.02.2028 geht."""
        self.speichern(SCHALTTAG)
        self.assertEqual(self.gespeichert(SCHALTTAG).art, art())

    def test_zeitumstellung_sonntag_abgelehnt_montag_danach_geht(self):
        """So 25.10.2026 (Zeitumstellung) ist kein Soll-Tag: abgelehnt; Mo 26.10.2026 geht und zählt."""
        with self.assertRaises(Fehler):
            self.speichern(ZEITUMSTELLUNG)
        self.speichern(date(2026, 10, 26), dst="04:00", art=STUNDEN_ART, **{BEFREIT_FELD: "02:00"})
        t = self.gespeichert(date(2026, 10, 26))
        self.assertEqual((t.dst, getattr(t, BEFREIT_FELD)), (240, 120))

    def test_stundenweise_gespeichert(self):
        self.speichern(MITTWOCH, dst="05:00", art=STUNDEN_ART, **{BEFREIT_FELD: "02:00"})
        t = self.gespeichert(MITTWOCH)
        self.assertEqual((t.art, t.ho, t.dst, getattr(t, BEFREIT_FELD)), (STUNDEN_ART, 0, 300, 120))

    def test_null_minuten_abgewiesen_mit_gegenprobe(self):
        """0:00 befreit an einem Arbeitstag mit Zeiten: abgelehnt; 0:01 geht."""
        with self.assertRaises(Fehler):
            self.speichern(MITTWOCH, dst="05:00", art=STUNDEN_ART, **{BEFREIT_FELD: "00:00"})
        self.speichern(MITTWOCH, dst="05:00", art=STUNDEN_ART, **{BEFREIT_FELD: "00:01"})
        self.assertEqual(getattr(self.gespeichert(MITTWOCH), BEFREIT_FELD), 1)

    def test_nicht_mehr_als_soll_minus_gearbeitet(self):
        """Büro 5:00, Soll 8:00: 3:00 geht; 3:01 wird abgelehnt oder auf 3:00 begrenzt, nie mehr gutgeschrieben."""
        self.speichern(MITTWOCH, dst="05:00", art=STUNDEN_ART, **{BEFREIT_FELD: "03:00"})
        self.assertEqual(getattr(self.gespeichert(MITTWOCH), BEFREIT_FELD), 180)
        try:
            self.speichern(MITTWOCH, dst="05:00", art=STUNDEN_ART, **{BEFREIT_FELD: "03:01"})
        except Fehler:
            pass
        self.assertLessEqual(getattr(self.gespeichert(MITTWOCH), BEFREIT_FELD), 180)

    def test_soll_schon_erfuellt_keine_gutschrift(self):
        """Büro 8:00 (Soll erfüllt): jede Befreiung abgelehnt oder 0, nie ein Plus im Saldo."""
        try:
            self.speichern(MITTWOCH, dst="08:00", art=STUNDEN_ART, **{BEFREIT_FELD: "01:00"})
        except Fehler:
            return
        t = self.gespeichert(MITTWOCH)
        self.assertEqual(woche.saldo_tag(MITTWOCH, t, set(), self.db.abschnitte()), 0)

    def test_nicht_zusammen_mit_ganzem_tag(self):
        """Ganzer Tag Dienstbefreiung plus 1:00 befreit: abgelehnt oder ohne Wirkung, nie mehr als erfüllt (Saldo 0)."""
        try:
            self.speichern(MITTWOCH, **{BEFREIT_FELD: "01:00"})
        except Fehler:
            return
        self.assertEqual(woche.saldo_tag(MITTWOCH, self.gespeichert(MITTWOCH), set(), self.db.abschnitte()), 0)

    def test_negative_und_riesige_werte_abgewiesen(self):
        for w in ("-01:00", "99:00", "24:01", "abc", True, 10 ** 12):
            with self.subTest(w=w), self.assertRaises(Fehler):
                self.speichern(MITTWOCH, dst="05:00", art=STUNDEN_ART, **{BEFREIT_FELD: w})
        self.assertIsNone(self.gespeichert(MITTWOCH))

    def test_teilzeit_grenze_ist_tagessoll_des_wochentags(self):
        """Weg 3 Di 360: Büro 4:00 + 2:00 befreit geht, + 2:01 nie mehr als 2:00 gutgeschrieben."""
        self.db.abschnitt_speichern(Abschnitt(date(2025, 6, 1), date(2025, 6, 30), 14.0, "teilzeit", "Mo,Di", tagesminuten="Mo:480,Di:360"))
        di = date(2025, 6, 10)
        self.speichern(di, dst="04:00", art=STUNDEN_ART, **{BEFREIT_FELD: "02:00"})
        try:
            self.speichern(di, dst="04:00", art=STUNDEN_ART, **{BEFREIT_FELD: "02:01"})
        except Fehler:
            pass
        self.assertLessEqual(getattr(self.gespeichert(di), BEFREIT_FELD), 120)

    def test_elternzeit_abgelehnt(self):
        self.db.abschnitt_speichern(Abschnitt(date(2025, 7, 1), date(2025, 7, 31), 0.0, "elternzeit"))
        self.speichern(MITTWOCH)
        with self.assertRaises(Fehler):
            self.speichern(date(2025, 7, 9))

    def test_pflichtpause_wie_ohne_befreiung(self):
        """08:00–14:30 Büro (6:30, Pflichtpause 30 = 6:00 netto): mit 1:30 befreit gleiches Büro und gleiche Pause (8:00 Summe löst keine weitere Pause aus)."""
        rz.tag_speichern(self.db, {"datum": MITTWOCH.isoformat(), "art": "", "ho": "", "dst": "", "ort": "dst", "kommen": "08:00", "gehen": "14:30"})
        vorher = self.gespeichert(MITTWOCH)
        self.assertEqual((vorher.dst, vorher.pause), (360, 30))
        self.speichern(MITTWOCH, ort="dst", kommen="08:00", gehen="14:30", art=STUNDEN_ART, **{BEFREIT_FELD: "01:30"})
        t = self.gespeichert(MITTWOCH)
        self.assertEqual((t.dst, t.pause, getattr(t, BEFREIT_FELD)), (360, 30, 90))

    def test_mitternacht_kappzeit_bleibt(self):
        """18:00–01:00 (Stempeluhr über Mitternacht an): nur 18:00–20:00 zählt (Kappzeit); Befreiung bis Soll minus 2:00 = 6:00, nicht mehr."""
        konfig.aendern({konfig.MITTERNACHT_REGEL: True}, "rueckwirkend")
        d = date(2026, 12, 2)
        rz.tag_speichern(self.db, {"datum": d.isoformat(), "art": "", "ho": "", "dst": "", "ort": "dst", "kommen": "18:00", "gehen": "25:00", "pause": "00:00"})
        ohne = self.gespeichert(d).dst
        self.assertEqual(ohne, 120)
        self.speichern(d, ort="dst", kommen="18:00", gehen="25:00", pause="00:00", art=STUNDEN_ART, **{BEFREIT_FELD: "06:00"})
        self.assertEqual((self.gespeichert(d).dst, getattr(self.gespeichert(d), BEFREIT_FELD)), (120, 360))
        try:
            self.speichern(d, ort="dst", kommen="18:00", gehen="25:00", pause="00:00", art=STUNDEN_ART, **{BEFREIT_FELD: "06:01"})
        except Fehler:
            pass
        self.assertLessEqual(getattr(self.gespeichert(d), BEFREIT_FELD), 360)


class Ausgaben(unittest.TestCase):
    """Jahr, Monatsnachweis, CSV-Export und Daten prüfen kennen die Art."""

    def setUp(self):
        """Legt die Testdatenbank an (Standardregeln)."""
        self.db = _db(self)
        self.db.tag_setzen(MITTWOCH, 0, 0, art(), "")

    def test_jahr_zaehler(self):
        self.assertEqual(bericht.jahr(self.db, 2025)["gesamt"][ZAEHLER_TAGE], 1)

    def test_uebersicht_hat_eine_zeile(self):
        """Homeoffice-Übersicht (Excel, PDF): eine Zeile mit „Dienstbefreiung“ für den Zähler."""
        self.assertTrue(any(NAME in text and k == ZAEHLER_TAGE for text, k in bericht._ZEILEN))

    def test_monatsnachweis_nennt_die_art(self):
        """Monatsnachweis: eigene Bezeichnung (keine neue Art darf dort als „Krank …“ landen)."""
        self.assertIn(NAME, dokument.NACHWEIS_ARTEN.get(art(), ""))

    def test_csv_export_enthaelt_den_tag(self):
        text = export.tage_csv(export.alle_tage(self.db)).decode("utf-8")
        zeile = next(z for z in text.splitlines() if MITTWOCH.isoformat() in z)
        self.assertTrue(art() in zeile or NAME in zeile, zeile)

    def test_daten_pruefen_findet_feiertag_nicht_den_arbeitstag(self):
        """Dienstbefreiung am Feiertag ist ein Befund, am Mittwoch nicht."""
        self.db.tag_setzen(FEIERTAG, 0, 0, art(), "")
        daten = {f["datum"] for f in eintraege_pruefen.funde(self.db)}
        self.assertIn(FEIERTAG.isoformat(), daten)
        self.assertNotIn(MITTWOCH.isoformat(), daten)


class Demo(unittest.TestCase):
    """Demo: Dienstbefreiung (ganz und stundenweise) nur an Soll-Tagen des Profils, stundenweise höchstens bis zum Tagessoll."""

    HEUTE = date(2026, 11, 18)

    def test_nur_an_soll_tagen_und_irgendwo_vorhanden(self):
        k, gefunden = art(), 0
        for samen in range(8):
            db = _db(self)
            demo.befuellen(db, self.HEUTE, samen)
            ab = db.abschnitte()
            for j in (2025, 2026):
                for t in db.tage(j):
                    if t.art == k or getattr(t, BEFREIT_FELD, 0):
                        gefunden += 1
                        eigene = set(db.jahr_einstellung(j)["eigene_frei"])
                        self.assertTrue(regeln.ist_soll_tag(t.datum, eigene, ab), t)
                        self.assertLessEqual(t.ho + t.dst + getattr(t, BEFREIT_FELD, 0), regeln.tagessoll_min(t.datum, ab), t)
        self.assertGreater(gefunden, 0)


class Route(unittest.TestCase):
    """PUT /api/tag mit Dienstbefreiung von außen: JSON-Kopf, eigene Seite, Grenzen, Fehler ohne Echo."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Testdienst mit leerer Datenbank."""
        konfig.zuruecksetzen()
        server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Testdienst und setzt die Regeln zurück."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        konfig.zuruecksetzen()

    def anfrage(self, koerper: dict, kopf=None):
        """PUT /api/tag -> (Status, Text). Ohne kopf: JSON-Kopf von der eigenen Seite."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("PUT", "/api/tag", body=json.dumps(koerper).encode(),
                      headers=kopf if kopf is not None else {"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def tag(self, d: date):
        """Der gespeicherte Tag oder None."""
        return next((t for t in self.db.tage(d.year) if t.datum == d), None)

    def test_eigene_seite_mit_json_speichert(self):
        d = date(2025, 6, 4)
        status, _ = self.anfrage({"datum": d.isoformat(), "art": art(), "ho": "", "dst": ""})
        self.assertEqual(status, 200)
        self.assertEqual(self.tag(d).art, art())

    def test_fremde_seite_abgelehnt(self):
        d = date(2025, 6, 5)
        status, _ = self.anfrage({"datum": d.isoformat(), "art": art()},
                                 {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site", "Origin": "https://fremd.example"})
        self.assertGreaterEqual(status, 400)
        self.assertIsNone(self.tag(d))

    def test_ohne_json_kopf_abgelehnt(self):
        d = date(2025, 6, 6)
        status, _ = self.anfrage({"datum": d.isoformat(), "art": art()}, {"Content-Type": "text/plain", "Sec-Fetch-Site": "same-origin"})
        self.assertGreaterEqual(status, 400)
        self.assertIsNone(self.tag(d))

    def test_fehler_ohne_echo_und_ohne_interna(self):
        """Befreiung mit Skript-Text: 400, Text nicht zurück, keine Interna; Gegenprobe gültige Minuten geben 200."""
        d = date(2025, 6, 12)
        self.assertEqual(self.anfrage({"datum": d.isoformat(), "art": STUNDEN_ART, "dst": "05:00", BEFREIT_FELD: "01:00"})[0], 200)
        status, text = self.anfrage({"datum": d.isoformat(), "art": STUNDEN_ART, "dst": "05:00", BEFREIT_FELD: "<script>x</script>"})
        self.assertEqual(status, 400)
        for wort in ("<script>", "Traceback", ".py", "File \""):
            self.assertNotIn(wort, text)


if __name__ == "__main__":
    unittest.main()
