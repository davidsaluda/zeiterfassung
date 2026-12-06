# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kappung der Gleitzeit (Auftrag vom 23.11.2026): Mit Ablauf des Stichtags (ab Werk 30.09.) kappt die App ein Plus über der Grenze
(ab Werk 50:00) auf die Grenze, der Rest verfällt; Minus bleibt. Eine genehmigte Übernahme des Jahres bleibt zusätzlich erhalten.
Ab Werk an bei „Beamte Bayern“, sonst aus; ab Werk frühestens 2027 (nicht rückwirkend). Erwartete Werte von Hand gerechnet:
40 h Mo–Fr (480 je Tag), Bayern; ein Tag mit HO 8:00 hat Saldo 0, ein Soll-Tag ohne Eintrag −480."""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

from daten import konfig
from daten.db import Db
from kern import bericht, woche, zutun

GRENZE = 3000                                                # 50:00


def frisch(geraet=None):
    """Leere Wegwerf-Datenbank im Temp-Ordner (nie die echte)."""
    pfad = os.path.join(tempfile.mkdtemp(), "k.db")
    return Db(pfad, geraet) if geraet else Db(pfad)


def gearbeitet(db, von: date, bis: date):
    """HO 8:00 an jedem Werktag von „von“ bis „bis“ (Saldo 0 an Soll-Tagen)."""
    d = von
    while d <= bis:
        if d.weekday() < 5:
            db.tag_setzen(d, 480, 0, "", "")
        d += timedelta(days=1)


def mit_plus(start_min, von=date(2027, 9, 27), bis=date(2027, 9, 30), db=None):
    """Konto ab „von“ (erster Eintrag) mit Startsaldo start_min und Saldo 0 bis „bis“."""
    db = db or frisch()
    gearbeitet(db, von, bis)
    db.startkonto_setzen("gleitzeit", start_min)
    return db


class Grundlage(unittest.TestCase):
    """Grundlage der Tests zur Kappung der Gleitzeit: Voreinstellungen je Test frisch, Kappung auf Wunsch an."""
    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def an(self, **werte):
        """Kappung rückwirkend einschalten (mit weiteren Regeln)."""
        konfig.setzen({"gleitzeit_kappung": "an", **werte})


class Regeln(Grundlage):
    """Prüft die Regeln der Kappung: Vorgaben, Werkswerte je Dienstverhältnis, Prüfung der Eingaben und Stichtag im Schaltjahr."""
    def test_vorgaben(self):
        k = konfig.CFG
        self.assertEqual((k["gleitzeit_kappung"], k["kappung_stichtag"], k["kappung_grenze_min"], k["kappung_ab_jahr"]), ("dienst", "09-30", 3000, 2027))

    def test_ab_werk_nur_bei_beamten_bayern(self):
        self.assertFalse(konfig.kappung_an(konfig.CFG))
        konfig.setzen({"dienstverhaeltnis": "beamte_by"})
        self.assertTrue(konfig.kappung_an(konfig.CFG))
        konfig.setzen({"gleitzeit_kappung": "aus"})
        self.assertFalse(konfig.kappung_an(konfig.CFG))
        konfig.setzen({"dienstverhaeltnis": "angestellt", "gleitzeit_kappung": "an"})
        self.assertTrue(konfig.kappung_an(konfig.CFG))

    def test_folgt_dem_dienstverhaeltnis_nicht_kind_krank(self):
        """Seit dem Zusammenführen mit fix/ansparen: dieselbe Regel dienstverhaeltnis wie die Frist des Resturlaubs; die Wahl bei Kind krank zählt nicht."""
        konfig.setzen({"kind_krank_dienst": "beamte_by", "dienstverhaeltnis": "angestellt"})
        self.assertFalse(konfig.kappung_an(konfig.CFG))
        konfig.setzen({"kind_krank_dienst": "gesetzlich", "dienstverhaeltnis": "beamte_by"})
        self.assertTrue(konfig.kappung_an(konfig.CFG))

    def test_eingaben_geprueft(self):
        for falsch in ({"gleitzeit_kappung": "ja"}, {"gleitzeit_kappung": 1}, {"kappung_stichtag": "02-30"}, {"kappung_stichtag": "9-30"},
                       {"kappung_stichtag": 930}, {"kappung_grenze_min": -1}, {"kappung_grenze_min": 60_000}, {"kappung_ab_jahr": 1969}, {"kappung_ab_jahr": 2201}):
            with self.subTest(falsch=falsch), self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen(falsch)
        self.assertEqual(konfig.pruefen({"kappung_stichtag": "02-29", "kappung_grenze_min": 0})["kappung_stichtag"], "02-29")

    def test_unbekannter_wert_aus_datei_wird_uebersprungen(self):
        self.assertEqual(konfig.pruefen({"gleitzeit_kappung": "neu", "kappung_stichtag": "13-01", "wochenstunden": 30}, gespeichert=True), {"wochenstunden": 30.0})

    def test_stichtag_im_schaltjahr_und_sonst(self):
        self.assertEqual(woche.stichtag_im_jahr(2028, "02-29"), date(2028, 2, 29))
        self.assertEqual(woche.stichtag_im_jahr(2027, "02-29"), date(2027, 2, 28))
        self.assertEqual(woche.stichtag_im_jahr(2027, "09-30"), date(2027, 9, 30))


class Kappen(Grundlage):
    """Prüft das Kappen am Stichtag: Werkswerte, kein Kappen vor 2027, Grenze, Minus, Übernahme, Wochenende, Feiertag, Schaltjahr und
    Teilzeit."""
    def test_aus_ab_werk_ohne_dienstverhaeltnis(self):
        db = mit_plus(3450)
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3450)
        self.assertEqual(woche.kappungen(db, date(2027, 12, 31)), [])

    def test_beamte_bayern_ab_werk(self):
        """+57:30 am Do 30.09.2027: mit Ablauf gekappt auf 50:00, 7:30 verfallen; Fr 01.10. ohne Eintrag: 3000 − 480 = 2520."""
        konfig.setzen({"dienstverhaeltnis": "beamte_by"})
        db = mit_plus(3450)
        self.assertEqual(woche.konto(db, date(2027, 9, 29)), 3450)
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3000)
        self.assertEqual(woche.konto(db, date(2027, 10, 1)), 2520)
        k, = woche.kappungen(db, date(2027, 12, 31))
        self.assertEqual((k["datum"], k["stand_min"], k["verfallen_min"], k["grenze_min"], k["uebernahme_min"]), (date(2027, 9, 30), 3450, 450, 3000, 0))

    def test_nicht_rueckwirkend_vor_2027(self):
        """Beamte Bayern mit +80:00 am 30.09.2026 (vor dem Update): bleibt; erst der 30.09.2027 kappt."""
        konfig.setzen({"dienstverhaeltnis": "beamte_by"})
        db = mit_plus(4800, date(2026, 9, 28), date(2026, 9, 30))
        gearbeitet(db, date(2026, 10, 1), date(2027, 9, 30))
        self.assertEqual(woche.konto(db, date(2026, 10, 1)), 4800)
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3000)
        self.assertEqual([k["datum"] for k in woche.kappungen(db, date(2027, 12, 31))], [date(2027, 9, 30)])

    def test_startjahr_bewusst_frueher(self):
        self.an(kappung_ab_jahr=2026)
        db = mit_plus(4800, date(2026, 9, 28), date(2026, 9, 30))
        self.assertEqual(woche.konto(db, date(2026, 9, 30)), 3000)

    def test_genau_grenze_und_knapp_darueber(self):
        self.an()
        self.assertEqual(woche.konto(mit_plus(3000), date(2027, 9, 30)), 3000)
        self.assertEqual(woche.kappungen(mit_plus(3000), date(2027, 9, 30))[0]["verfallen_min"], 0)
        self.assertEqual(woche.konto(mit_plus(3001), date(2027, 9, 30)), 3000)
        self.assertEqual(woche.kappungen(mit_plus(3001), date(2027, 9, 30))[0]["verfallen_min"], 1)

    def test_minus_wird_nicht_gekappt(self):
        self.an(kappung_grenze_min=0)
        self.assertEqual(woche.konto(mit_plus(-6000), date(2027, 9, 30)), -6000)

    def test_null_minuten_grenze(self):
        self.an(kappung_grenze_min=0)
        self.assertEqual(woche.konto(mit_plus(1), date(2027, 9, 30)), 0)

    def test_uebernahme(self):
        """Übernahme 5:00: Grenze 55:00, 2:30 verfallen. Übernahme 16:40 (mehr als der Überschuss 7:30): nichts verfällt, das Plus bleibt 57:30."""
        self.an()
        db = mit_plus(3450)
        db.kappung_uebernahme_setzen(2027, 5)
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3300)
        db.kappung_uebernahme_setzen(2027, 1000 / 60)
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3450)
        self.assertEqual(db.kappung_uebernahme(2027), 1000)
        self.assertEqual(db.kappung_uebernahme(2028), 0)                     # nur für dieses Jahr

    def test_uebernahme_gepreuft(self):
        db = frisch()
        for jahr, minuten in ((1969, 0), (2201, 0), (2027, -1), (2027, 60_000), (2027, True), (2027, float("nan")), (2027, "5"), (2027, 1000)):
            with self.subTest(jahr=jahr, minuten=minuten), self.assertRaises(konfig.KonfigFehler):
                db.kappung_uebernahme_setzen(jahr, minuten)

    def test_stichtag_am_wochenende(self):
        """Sa 30.09.2028: Arbeit Mo–Fr gibt Saldo 0, der Samstag selbst zählt nicht zur Gleitzeit; gekappt wird mit Ablauf des Samstags."""
        self.an()
        db = mit_plus(3450, date(2028, 9, 25), date(2028, 9, 29))
        self.assertEqual(woche.konto(db, date(2028, 9, 29)), 3450)
        self.assertEqual(woche.konto(db, date(2028, 9, 30)), 3000)

    def test_stichtag_am_feiertag(self):
        """Stichtag 03.10. (Tag der Deutschen Einheit, So 2027): gleich wie an jedem anderen Tag."""
        self.an(kappung_stichtag="10-03")
        db = mit_plus(3450, date(2027, 9, 27), date(2027, 10, 1))
        self.assertEqual(woche.konto(db, date(2027, 10, 2)), 3450)
        self.assertEqual(woche.konto(db, date(2027, 10, 3)), 3000)

    def test_schaltjahr_29_februar(self):
        """Stichtag 29.02.: 2028 am 29.02. (Di, Faschingsdienstag: Soll 4:00, HO 8:00 gibt +4:00), 2029 am 28.02."""
        self.an(kappung_stichtag="02-29", kappung_ab_jahr=2028)
        db = mit_plus(3450, date(2028, 2, 28), date(2028, 2, 29))
        self.assertEqual(woche.konto(db, date(2028, 2, 28)), 3450)
        self.assertEqual(woche.konto(db, date(2028, 2, 29)), 3000)
        self.assertEqual([k["datum"] for k in woche.kappungen(db, date(2029, 12, 31))], [date(2028, 2, 29), date(2029, 2, 28)])

    def test_jahreswechsel_zweite_kappung_auf_gekapptem_stand(self):
        """30.09.2027 kappt 57:30 auf 50:00; bis 30.09.2028 kommen 10:00 (Fr 29.09.: 18:00 bei Soll 8:00) und 4:00 (Faschingsdienstag 29.02.2028:
        Soll 4:00, HO 8:00) dazu: 64:00, 14:00 verfallen."""
        self.an()
        db = mit_plus(3450)
        gearbeitet(db, date(2027, 10, 1), date(2028, 9, 30))
        db.tag_setzen(date(2028, 9, 29), 1080, 0, "", "", freigabe=1)
        ks = woche.kappungen(db, date(2028, 12, 31))
        self.assertEqual([(k["datum"], k["stand_min"], k["verfallen_min"]) for k in ks], [(date(2027, 9, 30), 3450, 450), (date(2028, 9, 30), 3840, 840)])
        self.assertEqual(woche.konto(db, date(2028, 9, 30)), 3000)

    def test_regel_ab_datum_mitten_im_jahr(self):
        """An ab 01.10.2027 (nach dem Stichtag): erst 2028 gekappt. An ab 01.06.2027: schon 2027."""
        konfig.aendern({"gleitzeit_kappung": "an"}, "ab_datum", "2027-10-01")
        db = mit_plus(3450)
        gearbeitet(db, date(2027, 10, 1), date(2028, 9, 30))
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3450)
        self.assertEqual(woche.konto(db, date(2028, 9, 30)), 3000)
        konfig.zuruecksetzen()
        konfig.aendern({"gleitzeit_kappung": "an"}, "ab_datum", "2027-06-01")
        self.assertEqual(woche.konto(mit_plus(3450), date(2027, 9, 30)), 3000)

    def test_ausgeschaltet_ab_datum(self):
        self.an()
        konfig.aendern({"gleitzeit_kappung": "aus"}, "ab_datum", "2027-09-01")
        self.assertEqual(woche.konto(mit_plus(3450), date(2027, 9, 30)), 3450)

    def test_teilzeit(self):
        """Teilzeit 20 h Mo–Fr (240 je Tag) mit HO 4:00: Saldo 0, gekappt wird nur das Konto."""
        from kern.regeln import Abschnitt
        self.an()
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2027, 1, 1), date(2027, 12, 31), 20, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        for n in range(4):
            db.tag_setzen(date(2027, 9, 27) + timedelta(days=n), 240, 0, "", "")
        db.startkonto_setzen("gleitzeit", 3450)
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3000)

    def test_startwerte_ab_nach_dem_stichtag(self):
        """Erfassung gültig ab 01.10.2027 mit +57:30: der 30.09. liegt davor und kappt nicht. ab 30.09.: der Stichtag zählt."""
        self.an()
        db = frisch()
        werte = {"ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "freizeit_min": 0, "gleitzeit_min": 3450}
        db.startwerte_setzen({**werte, "ab": "2027-10-01"}, sichern=False)
        gearbeitet(db, date(2027, 10, 1), date(2027, 10, 1))
        self.assertEqual(woche.konto(db, date(2027, 10, 1)), 3450)
        self.assertEqual(woche.kappungen(db, date(2027, 12, 31)), [])
        db.startwerte_setzen({**werte, "ab": "2027-09-30"}, sichern=False)
        db.tag_setzen(date(2027, 9, 30), 480, 0, "", "")
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3000)

    def test_freizeitkonto_bleibt(self):
        """Arbeit am Sa 25.09.2027 (60:00) geht aufs Freizeitkonto und wird nicht gekappt."""
        self.an()
        db = mit_plus(3450)
        db.tag_setzen(date(2027, 9, 25), 600, 0, "", "", freigabe=1)
        self.assertEqual(woche.freizeit_konto(db, date(2027, 10, 1)), 600)
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3000)


class Rundlauf(Grundlage):
    """Prüft das Setzen und Löschen der Startwerte rund um eine Kappung."""
    def test_stand_setzen_nach_kappung(self):
        self.an()
        db = mit_plus(3450)
        gearbeitet(db, date(2027, 10, 1), date(2027, 10, 8))
        woche.stand_setzen(db, 2500, date(2027, 10, 8))
        self.assertEqual(woche.konto(db, date(2027, 10, 8)), 2500)
        woche.stand_setzen(db, -100, date(2027, 10, 8))
        self.assertEqual(woche.konto(db, date(2027, 10, 8)), -100)

    def test_stand_setzen_ueber_grenze_nach_kappung_geht_nicht(self):
        """Nach dem 30.09. ist höchstens Grenze + Saldo seitdem möglich; mit Übernahme mehr."""
        self.an()
        db = mit_plus(3450)
        gearbeitet(db, date(2027, 10, 1), date(2027, 10, 8))
        with self.assertRaises(konfig.KonfigFehler):
            woche.stand_setzen(db, 3200, date(2027, 10, 8))
        db.kappung_uebernahme_setzen(2027, 200 / 60)
        woche.stand_setzen(db, 3200, date(2027, 10, 8))
        self.assertEqual(woche.konto(db, date(2027, 10, 8)), 3200)

    def test_stand_setzen_vor_dem_stichtag(self):
        self.an()
        db = mit_plus(0)
        woche.stand_setzen(db, 3450, date(2027, 9, 29))
        self.assertEqual(woche.konto(db, date(2027, 9, 29)), 3450)
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3000)

    def test_ab_loeschen_ohne_sprung(self):
        """R6: Startwerte löschen lässt das Konto heute gleich, auch mit einer Kappung dazwischen."""
        self.an()
        db = frisch()
        gearbeitet(db, date(2027, 9, 1), date(2027, 10, 8))
        werte = {"ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "freizeit_min": 0, "gleitzeit_min": 3450}
        db.startwerte_setzen({**werte, "ab": "2027-09-20"}, sichern=False)
        heute = date(2027, 10, 8)
        vorher = woche.konto(db, heute)
        db.startwerte_setzen(None, konten=woche.konten_ohne_startwerte(db, heute), sichern=False)
        self.assertEqual(woche.konto(db, heute), vorher)


class Anzeige(Grundlage):
    """Prüft, wie Einstellungen, Kachel, Woche, Verlauf, Jahres-PDF und Zu-tun die Kappung zeigen."""
    def test_kappung_jahr_nimmt_die_regel_am_stichtag(self):
        """Stichtag ab 01.06.2027 auf 31.12. verlegt: die Einstellungen nennen den Tag, an dem gerechnet wird (woche.kappungstage)."""
        self.an()
        konfig.aendern({"kappung_stichtag": "12-31", "kappung_grenze_min": 1800}, "ab_datum", "2027-06-01")
        kj = bericht.kappung_jahr(mit_plus(3600), 2027)
        self.assertEqual((kj["stichtag"], kj["an"], kj["grenze_min"]), ("2027-12-31", True, 1800))
        self.assertEqual(woche.kappungstage(date(2027, 1, 1), date(2027, 12, 31)), [date(2027, 12, 31)])

    def test_kappung_jahr_ohne_kappung(self):
        """Regel aus oder Jahr vor kappung_ab_jahr: an False, Stichtag aus den Regeln des Jahres."""
        kj = bericht.kappung_jahr(frisch(), 2027)
        self.assertEqual((kj["stichtag"], kj["an"]), ("2027-09-30", False))
        self.an()
        self.assertEqual(bericht.kappung_jahr(frisch(), 2026)["an"], False)
        self.assertEqual(bericht.kappung_jahr(frisch(), 2027)["an"], True)

    def test_web_ohne_zweite_quelle_fuer_stichtag_und_werkseinstellungen(self):
        """Hilfe nutzt kappungTag (keine doppelte Umrechnung); keine fest eingetragenen Werkseinstellungen der Kappung im JavaScript;
        der Knopf aus „Zu tun“ (#/einstellungen/arbeitszeit/<J>) stellt das Jahr ein."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))        # tests/webtext.py
        import webtext
        hilfe = webtext.block(webtext.lesen("seiten/hilfe.js"), "async function hilfeWerte(")
        self.assertIn("kappung_stichtag: kappungTag(k.kappung_stichtag)", hilfe)
        self.assertNotIn("3000", hilfe)
        ea = webtext.lesen("seiten/einstellungen_arbeitszeit.js")
        teil = ea[ea.index("// ---- Kappung der Gleitzeit"):ea.index("async function kappungSpeichern(")]
        for rest in ('|| "dienst"', '|| "09-30"', "?? 3000", "|| 2027"):
            self.assertNotIn(rest, teil)
        self.assertIn("hashTeile()[2]", webtext.block(ea, "async function einstArbeitszeit("))

    def test_kachel_text_nach_dem_stichtag(self):
        self.an()
        db = mit_plus(3450)
        k = bericht.kappung_hinweis(db, date(2027, 10, 5))
        self.assertEqual(k, {"datum": "2027-09-30", "verfallen_min": 450, "text": "gekappt am 30.09.: 07:30 Std. verfallen"})
        self.assertIsNone(bericht.kappung_hinweis(db, date(2027, 9, 29)))
        self.assertIsNone(bericht.kappung_hinweis(mit_plus(3000), date(2027, 10, 5)))    # nichts verfallen: kein Text
        self.assertIsNone(bericht.kappung_hinweis(db, date(2028, 9, 30)))               # ein Jahr später nicht mehr

    def test_woche_mit_stichtag(self):
        self.an()
        db = mit_plus(3450)
        jetzt = datetime(2027, 10, 12, 12)
        w = bericht.woche(db, 2027, 39, jetzt=jetzt)
        self.assertEqual(w["kappung"], "gekappt am 30.09.: 07:30 Std. verfallen")
        self.assertEqual(w["konto_min"], woche.konto(db, date(2027, 10, 3)))
        self.assertEqual(bericht.woche(db, 2027, 40, jetzt=jetzt)["kappung"], "")
        self.assertEqual(bericht.woche(db, 2027, 39, jetzt=datetime(2027, 9, 29, 12))["kappung"], "")   # Stichtag noch nicht vorbei

    def test_verlauf_zeigt_den_sprung(self):
        """Punkte am Stichtag vor und nach der Kappung, dazu die Liste der Kappungen."""
        self.an()
        db = mit_plus(3450)
        gearbeitet(db, date(2027, 10, 1), date(2027, 10, 8))
        p = [(x["datum"], x["saldo_min"]) for x in woche.verlauf(db, 2027, date(2027, 10, 8))]
        i = p.index(("2027-09-30", 3000))
        self.assertEqual(p[i - 1], ("2027-09-30", 3450))
        self.assertEqual(woche.verlauf_kappungen(db, 2027, date(2027, 10, 8)), [{"datum": "2027-09-30", "verfallen_min": 450, "text": "gekappt am 30.09.: 07:30 Std. verfallen"}])

    def test_verlauf_zeitraum_mit_sprung(self):
        """Zeitraum Mi 29.09. bis Fr 01.10.2027 (Karten der Seiten Tag, Woche, Monat): Punkt je Tag, am Stichtag vor und nach der Kappung;
        die Kappung steht nur bei einem Zeitraum, der den Stichtag enthält."""
        self.an()
        db = mit_plus(3450)
        gearbeitet(db, date(2027, 10, 1), date(2027, 10, 8))
        heute = date(2027, 10, 8)
        p = [(x["datum"], x["saldo_min"]) for x in woche.verlauf(db, heute=heute, von=date(2027, 9, 29), bis=date(2027, 10, 1))]
        self.assertEqual([d for d, _ in p], ["2027-09-29", "2027-09-30", "2027-09-30", "2027-10-01"])
        self.assertEqual((p[1][1], p[2][1]), (3450, 3000))
        self.assertEqual(len(woche.verlauf_kappungen(db, heute=heute, von=date(2027, 9, 29), bis=date(2027, 10, 1))), 1)
        self.assertEqual(woche.verlauf_kappungen(db, heute=heute, von=date(2027, 10, 1), bis=date(2027, 10, 8)), [])

    def test_jahres_pdf_nennt_die_kappung(self):
        """Jahresrückblick 2027 (PDF-Blöcke): Kennzahl „Kappung“ mit dem Text, Gleitzeit-Konto und Verlauf je Monat schon gekappt (wie woche.konto)."""
        from ausgabe import dokument
        self.an()
        db = mit_plus(3450)
        bl = dokument.jahr_dokument(db, 2027, heute=date(2027, 10, 1))
        kennzahlen = dict(bl[2][2])
        self.assertEqual(kennzahlen["Kappung"], "gekappt am 30.09.: 07:30 Std. verfallen")
        self.assertEqual(kennzahlen["Gleitzeit-Konto"], woche.fmt_saldo(woche.konto(db, date(2027, 10, 1))))
        self.assertIn(["September", "30.09.2027", "+50:00"], bl[-1][2])

    def test_zutun_warnt_vier_wochen_vorher(self):
        self.an()
        db = mit_plus(3450, date(2027, 8, 30), date(2027, 9, 30))
        def eintrag(heute):
            """Liefert den Zu-tun-Eintrag zur Kappung am Tag heute oder None."""
            return next((e for e in zutun.eintraege(db, heute, {}) if e["id"] == "gleitzeit-kappung"), None)
        self.assertIsNone(eintrag(date(2027, 9, 1)))                        # 29 Tage vorher
        e = eintrag(date(2027, 9, 2))                                        # 28 Tage
        self.assertEqual((e["stufe"], e["text"], e["ziel"]), ("gelb", "Gleitzeit 57:30, am 30.09. verfallen 07:30", "#/einstellungen/arbeitszeit/2027"))   # Jahr des Stichtags
        self.assertEqual(eintrag(date(2027, 9, 22))["stufe"], "gelb")       # 8 Tage
        self.assertEqual(eintrag(date(2027, 9, 23))["stufe"], "rot")        # 7 Tage
        self.assertEqual(eintrag(date(2027, 9, 30))["stufe"], "rot")        # am Stichtag selbst
        self.assertIsNone(eintrag(date(2027, 10, 1)))

    def test_zutun_still_ohne_ueberschuss_ohne_regel_und_ohne_modul(self):
        db = mit_plus(3450, date(2027, 8, 30), date(2027, 9, 30))
        ids = lambda: [e["id"] for e in zutun.eintraege(db, date(2027, 9, 20), {})]
        self.assertNotIn("gleitzeit-kappung", ids())                       # Regel aus
        self.an()
        self.assertIn("gleitzeit-kappung", ids())
        db.kappung_uebernahme_setzen(2027, 450 / 60)
        self.assertNotIn("gleitzeit-kappung", ids())                       # Übernahme deckt den Überschuss
        db.kappung_uebernahme_setzen(2027, 0)
        konfig.setzen({"module_aus": ["gleitzeit"]})
        self.assertNotIn("gleitzeit-kappung", ids())
        self.assertEqual(woche.konto(db, date(2027, 9, 30)), 3000)           # gerechnet wird trotzdem

    def test_zutun_nicht_vor_dem_ersten_kappungsjahr(self):
        konfig.setzen({"dienstverhaeltnis": "beamte_by"})
        db = mit_plus(3450, date(2026, 8, 31), date(2026, 9, 30))
        self.assertNotIn("gleitzeit-kappung", [e["id"] for e in zutun.eintraege(db, date(2026, 9, 20), {})])


class Sync(Grundlage):
    """Prüft Kappung und Übernahme beim Synchronisieren und Wiederherstellen, auch mit Regeln einer älteren Fassung."""
    def test_uebernahme_wandert_mit(self):
        from daten import sync
        self.an()
        a, b = mit_plus(3450, db=frisch("a" * 16)), frisch("b" * 16)
        a.kappung_uebernahme_setzen(2027, 5)
        sync.zusammenfuehren(b, sync.paket_lesen(sync.paket(a)))
        self.assertEqual(b.kappung_uebernahme(2027), 300)
        self.assertEqual(woche.konto(b, date(2027, 9, 30)), woche.konto(a, date(2027, 9, 30)))

    def test_ungueltige_uebernahme_in_der_datei(self):
        from daten import sync
        a = frisch("a" * 16)
        roh = json.loads(sync.paket(a))
        gut = {"art": "meta", "schluessel": "kappung_uebernahme_2027", "wert": {"v": "300"}, "zeit": "", "geraet": "a" * 16, "fassung": {"a" * 16: 1}}
        self.assertEqual(len(sync.paket_lesen(json.dumps({**roh, "saetze": [gut]}).encode())), 1)
        for falsch in ("-1", "60000", "1.5", "x"):
            satz = {"art": "meta", "schluessel": "kappung_uebernahme_2027", "wert": {"v": falsch}, "zeit": "", "geraet": "a" * 16, "fassung": {"a" * 16: 1}}
            with self.subTest(falsch=falsch), self.assertRaises(sync.SyncFehler):
                sync.paket_lesen(json.dumps({**roh, "saetze": [satz]}).encode())

    def test_alte_regeln_ohne_kappung(self):
        """Gespeicherte Regeln einer älteren Fassung (ohne die neuen Schlüssel) bekommen die Vorgaben: aus bzw. nach Dienstverhältnis."""
        db = frisch()
        db.meta_setzen("konfig", json.dumps({"versionen": [{"ab": "0001-01-01", "werte": {"wochenstunden": 40, "kind_krank_dienst": "beamte_by"}}]}))
        konfig.laden(db)
        self.assertEqual(konfig.CFG["gleitzeit_kappung"], "dienst")
        self.assertTrue(konfig.kappung_an(konfig.CFG))
        self.assertEqual(woche.konto(mit_plus(4800, date(2026, 9, 28), date(2026, 9, 30), db=db), date(2026, 9, 30)), 4800)

    def test_wiederherstellen_prueft_uebernahme(self):
        from daten import db as dbmod
        self.assertTrue(dbmod.meta_eintrag_gueltig("kappung_uebernahme_2027", "300"))
        self.assertFalse(dbmod.meta_eintrag_gueltig("kappung_uebernahme_2027", "-5"))
        self.assertFalse(dbmod.meta_eintrag_gueltig("kappung_uebernahme_2027", "abc"))


if __name__ == "__main__":
    unittest.main()
