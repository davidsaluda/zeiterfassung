# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag 29.11.2026, Team kalender (P10 Feiertage in den Kalender-Rastern, P13 Brückentage nach Datum).
Unabhängig von tests/test_kalender_2911.py: echte Monatsdaten aus kern/bericht.monat durch beide Raster (Monat, Planen-Blatt),
Grenzfälle Jahreswechsel, Schaltjahr (Faschingsdienstag 29.02.2028), Teilzeit/Elternzeit, Erfassung ab, 24./31.12. abgeschaltet,
eigene freie Tage mit und ohne Namen; Brückentage: Auswahl unverändert (dieselben Vorschläge wie der Kern), nur die Reihenfolge."""
import json
import os
import re
import shutil
import sys
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_ui_abwesenheit as abwesenheit  # noqa: E402
import test_ui_zeit as zeit  # noqa: E402
from test_akzentfarben import AKZENTE, KARTE_FEST, farbmix, hexf, kontrast, rgb  # noqa: E402
from webtext import lesen  # noqa: E402
from daten import konfig  # noqa: E402
from daten.db import Abschnitt, Db  # noqa: E402
from kern import bericht  # noqa: E402
from kern import urlaub as ur  # noqa: E402
from tests import vorlage  # noqa: E402

LEGENDE = "Feiertag oder freier Tag"
AA_SCHRIFT = 4.5
TOENUNG_ZEITRAUM = 0.14            # --acc-bg: 14 % Akzent über der Karte (Zeitraum im Planen-Blatt)
FEIERTAG_KLASSE = r'class="[^"]*\bfeiertag\b'
POP = {"hell": "#fbfbfd", "dunkel": "#1b1e25"}   # --pop: deckender Grund des Blatts (#blatt .inh)


def getoent_ueber(akzent: str, karte_rgb: str, karte_alpha: float, grund: str) -> str:
    """color-mix(in srgb, Akzent 14 %, Karte mit Deckung karte_alpha) über einem deckenden Grund (vormultipliziert wie im Browser)."""
    t = TOENUNG_ZEITRAUM
    alpha = t + (1 - t) * karte_alpha
    vor = [t * a + (1 - t) * karte_alpha * k for a, k in zip(rgb(akzent), rgb(karte_rgb))]   # vormultiplizierte Kanäle
    return hexf([v + (1 - alpha) * g for v, g in zip(vor, rgb(grund))])


def neue_db() -> Db:
    """Leere Wegwerf-Datenbank (nie die echte)."""
    return vorlage.frisch()


def monat_json(db, jahr: int, m: int) -> dict:
    """Antwort von /api/monat wie der Server sie liefert (Daten aus bericht.monat, als JSON hin und zurück)."""
    return json.loads(json.dumps(bericht.monat(db, jahr, m), default=str))


def monat_html(m: dict, heute: str = "2026-11-28") -> str:
    """Monats-Raster (monat.js, rasterHtml) zu echten Monatsdaten."""
    return zeit.node("seiten/monat.js", f"rasterHtml({json.dumps(m)}, '{heute}')", vorher=zeit.MIT_TAGBLATT)


def plan_html(m: dict, von: str = "", bis: str = "") -> str:
    """Raster des Planen-Blatts (planblatt.js, planRaster) zu echten Monatsdaten, optional mit gewähltem Zeitraum."""
    return abwesenheit.node("seiten/urlaub.js", f"(planVon = {json.dumps(von)}, planBis = {json.dumps(bis)}, planRaster({json.dumps(m)}))")


def zelle(html: str, datum: str) -> str:
    """Öffnender Tag der Zelle zum Datum (Monat: data-d, Planen-Blatt: data-tag)."""
    return re.search(rf'<(?:div|button)[^>]*data-(?:d|tag)="{datum}"[^>]*>', html).group(0)


def markierte(html: str) -> list:
    """Alle Daten mit Klasse feiertag, aufsteigend."""
    zellen = re.findall(r'<(?:div|button)[^>]*data-(?:d|tag)="([\d-]+)"[^>]*>', html)
    return sorted(d for d in zellen if re.search(FEIERTAG_KLASSE, zelle(html, d)))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FeiertageMitEchtenMonatsdaten(unittest.TestCase):
    """P10 von Ende zu Ende: bericht.monat liefert die Tage, beide Raster markieren dieselben Tage (Bayern ab Werk)."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine neue Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = neue_db()
        self.db.tag_setzen(date(2020, 1, 2), 0, 0, "", "Beginn")   # erster Eintrag: Soll (und Fasching-Hinweis) erst ab dem Erfassungsbeginn (Abnahme 16.12.2026)

    def beide(self, jahr: int, m: int) -> tuple:
        """Liefert das HTML beider Raster (Monat und Plan) für den Monat."""
        d = monat_json(self.db, jahr, m)
        return monat_html(d), plan_html(d)

    def test_mai_2026_tag_der_arbeit_himmelfahrt_pfingstmontag(self):
        """Mai 2026: 1.5., 14.5. (Christi Himmelfahrt), 25.5. (Pfingstmontag) und alle Wochenenden mit Namen? Nur benannte Tage."""
        for html in self.beide(2026, 5):
            with self.subTest(html=html[:30]):
                self.assertEqual(markierte(html), ["2026-05-01", "2026-05-14", "2026-05-25"])
                self.assertIn('title="Christi Himmelfahrt"', zelle(html, "2026-05-14"))
                self.assertIn(LEGENDE, html)

    def test_normales_wochenende_ohne_namen_nicht_markiert(self):
        """Samstag 02.05.2026 ist frei, aber kein Feiertag: kein Rand, kein title."""
        for html in self.beide(2026, 5):
            z = zelle(html, "2026-05-02")
            self.assertNotRegex(z, FEIERTAG_KLASSE)
            self.assertNotIn("title=", z)

    def test_feiertag_am_wochenende_markiert(self):
        """Allerheiligen 01.11.2026 ist ein Sonntag: trotzdem markiert (Name sichtbar)."""
        for html in self.beide(2026, 11):
            self.assertIn("2026-11-01", markierte(html))

    def test_jahreswechsel_dezember_und_januar(self):
        """Dezember 2026: 24., 25., 26. (Samstag), 31.; Januar 2027: Neujahr und Heilige Drei Könige."""
        for html in self.beide(2026, 12):
            self.assertEqual(markierte(html), ["2026-12-24", "2026-12-25", "2026-12-26", "2026-12-31"])
        for html in self.beide(2027, 1):
            self.assertEqual(markierte(html), ["2027-01-01", "2027-01-06"])

    def test_heiligabend_silvester_abgeschaltet_nicht_markiert(self):
        """24./31.12. als Arbeitstag eingestellt: keine Markierung, 25./26.12. bleiben."""
        konfig.aendern({"heiligabend_frei": False, "silvester_frei": False}, "rueckwirkend")
        for html in self.beide(2026, 12):
            self.assertEqual(markierte(html), ["2026-12-25", "2026-12-26"])

    def test_faschingsdienstag_2026_nicht_markiert(self):
        """17.02.2026 hat Soll und einen Hinweis-Text: in keinem Raster als Feiertag, keine Legende (Februar ohne Feiertag in Bayern)."""
        d = monat_json(self.db, 2026, 2)
        self.assertIn("Faschingsdienstag", next(t for t in d["tage"] if t["datum"] == "2026-02-17")["feiertag"])
        for html in (monat_html(d), plan_html(d)):
            self.assertEqual(markierte(html), [])
            self.assertNotIn(LEGENDE, html)

    def test_schaltjahr_faschingsdienstag_am_29_februar_2028(self):
        """Ostern 16.04.2028: Faschingsdienstag ist der 29.02. (Schalttag). Er erscheint im Raster, ist aber nicht markiert."""
        d = monat_json(self.db, 2028, 2)
        self.assertEqual(len(d["tage"]), 29)
        for html in (monat_html(d), plan_html(d)):
            self.assertIn('"2028-02-29"', html)
            self.assertNotRegex(zelle(html, "2028-02-29"), FEIERTAG_KLASSE)

    def test_eigener_freier_tag_mit_und_ohne_namen(self):
        """Eigene freie Tage (Mittwoch 13.05., Dienstag 19.05.2026) sehen aus wie Feiertage; ohne Namen steht der Standardname im title."""
        self.db.jahr_setzen(2026, 30, [date(2026, 5, 13), date(2026, 5, 19)], {date(2026, 5, 13): "Betriebsausflug"})
        for html in self.beide(2026, 5):
            self.assertEqual(markierte(html), ["2026-05-01", "2026-05-13", "2026-05-14", "2026-05-19", "2026-05-25"])
            self.assertIn('title="Betriebsausflug"', zelle(html, "2026-05-13"))
            self.assertRegex(zelle(html, "2026-05-19"), r'title="[^"]+"')

    def test_elternzeit_feiertag_bleibt_markiert(self):
        """Elternzeit über den ganzen Mai: kein Soll, aber Feiertage behalten ihr Kennzeichen; normale Tage nicht."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 4, 1), date(2026, 6, 30), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        for html in self.beide(2026, 5):
            self.assertEqual(markierte(html), ["2026-05-01", "2026-05-14", "2026-05-25"])

    def test_teilzeit_freier_wochentag_nicht_als_feiertag(self):
        """Teilzeit nur Mo und Di: der Mittwoch hat kein Soll, ist aber kein Feiertag und bekommt kein Kennzeichen (auch nicht im Planen-Blatt)."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 5, 1), date(2026, 5, 31), 16.0, "teilzeit", "Mo,Di"))
        for html in self.beide(2026, 5):
            self.assertNotRegex(zelle(html, "2026-05-06"), FEIERTAG_KLASSE)
            self.assertEqual(markierte(html), ["2026-05-01", "2026-05-14", "2026-05-25"])

    def test_vor_beginn_der_erfassung_feiertag_markiert(self):
        """Erfassung ab 20.05.2026: der 14.05. liegt davor, bleibt aber ein Feiertag mit Namen."""
        self.db.startwerte_setzen({"ab": "2026-05-20", "ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0,
                                   "gleitzeit_min": 0, "freizeit_min": 0}, sichern=False)
        for html in self.beide(2026, 5):
            self.assertIn("2026-05-14", markierte(html))
            self.assertNotRegex(zelle(html, "2026-05-13"), FEIERTAG_KLASSE)

    def test_anderes_bundesland(self):
        """NRW: Fronleichnam 04.06.2026 markiert, in Berlin nicht (Kalender folgt dem Bundesland)."""
        konfig.aendern({"bundesland": "NW"}, "rueckwirkend")
        for html in self.beide(2026, 6):
            self.assertIn("2026-06-04", markierte(html))
        konfig.aendern({"bundesland": "BE"}, "rueckwirkend")
        for html in self.beide(2026, 6):
            self.assertNotIn("2026-06-04", markierte(html))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FeiertagZustaendeImRaster(unittest.TestCase):
    """P10: Feiertag zusammen mit Heute, gewähltem Zeitraum und gesperrten Tagen; Name sicher maskiert."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und holt den Mai 2026 aus einer neuen Datenbank."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.mai = monat_json(neue_db(), 2026, 5)

    def test_heute_ist_feiertag(self):
        """Heute = 14.05.2026: Zelle hat heute und feiertag, Name im title, Ansage nennt heute."""
        z = zelle(monat_html(self.mai, "2026-05-14"), "2026-05-14")
        self.assertRegex(z, r'class="[^"]*\bheute\b[^"]*\bfeiertag\b')
        self.assertIn('title="Christi Himmelfahrt"', z)
        self.assertIn("heute", re.search(r'aria-label="([^"]*)"', z).group(1))

    def test_planen_feiertag_im_gewaehlten_zeitraum(self):
        """Zeitraum 13.05. bis 15.05.: der 14.05. ist im Zeitraum und bleibt Feiertag; ein gewähltes Ende auf dem Feiertag behält beide Klassen."""
        z = zelle(plan_html(self.mai, "2026-05-13", "2026-05-15"), "2026-05-14")
        self.assertRegex(z, r'\bfeiertag\b')
        self.assertRegex(z, r'\bim-zeitraum\b')
        z = zelle(plan_html(self.mai, "2026-05-14", "2026-05-14"), "2026-05-14")
        self.assertRegex(z, r'class="[^"]*\bfeiertag\b[^"]*\bgewaehlt\b')

    def test_planen_vergangener_feiertag_gesperrt_mit_namen(self):
        """Mai 2026 liegt vor heute: gesperrt, aber der Name bleibt im title und in der Ansage."""
        z = zelle(plan_html(self.mai), "2026-05-01")
        self.assertIn("disabled", z)
        self.assertIn('title="Tag der Arbeit"', z)
        self.assertIn("Tag der Arbeit", re.search(r'aria-label="([^"]*)"', z).group(1))

    def test_planen_name_maskiert(self):
        """Eigener Name mit HTML im Planen-Blatt: kein Element, kein ausbrechendes Attribut."""
        tage = [{**t, "feiertag": '"><img src=x onerror=alert(1)>'} if t["datum"] == "2026-05-01" else t for t in self.mai["tage"]]
        html = plan_html({**self.mai, "tage": tage})
        self.assertNotIn("<img", html)
        self.assertNotIn('"><', zelle(html, "2026-05-01"))

    def test_eine_legende_je_raster(self):
        """Mehrere Feiertage im Monat: die Legende steht genau einmal."""
        self.assertEqual(monat_html(self.mai).count(LEGENDE), 1)
        self.assertEqual(plan_html(self.mai).count(LEGENDE), 1)


class FeiertagFarbeAufZeitraum(unittest.TestCase):
    """P10, vom Team nicht gemessen: rote Tageszahl (--c-feiertag) auf dem getönten Zeitraum des Planen-Blatts, alle Akzente, hell und dunkel."""

    def werte(self) -> tuple:
        """Liefert die beiden Werte von --c-feiertag (hell und dunkel) aus grundlage.css."""
        w = re.findall(r"--c-feiertag:(#[0-9a-fA-F]{6})", lesen("grundlage.css"))
        return w[0], w[1]

    def test_kontrast_aa_auf_zeitraum_alle_akzente(self):
        """--acc-bg = color-mix(Akzent 14 %, --card) über dem Blatt (--pop, deckend). Mit Glas ist --card durchscheinend
        (hell Weiß 66 %, dunkel Weiß 6 %), ohne Glas --card-fest."""
        hell, dunkel = self.werte()
        for name, c in AKZENTE.items():
            for modus, farbe, pop, glas_alpha, fest in (("hell", hell, POP["hell"], 0.66, KARTE_FEST["hell"]),
                                                       ("dunkel", dunkel, POP["dunkel"], 0.06, KARTE_FEST["dunkel"])):
                for flaeche in (getoent_ueber(c, "#ffffff", glas_alpha, pop), farbmix(fest, c, TOENUNG_ZEITRAUM)):
                    with self.subTest(akzent=name, modus=modus, flaeche=flaeche):
                        self.assertGreaterEqual(kontrast(farbe, flaeche), AA_SCHRIFT)

    def test_gewaehlter_feiertag_nicht_rot(self):
        """Auf dem gewählten Ende (Akzent-Fläche) gilt die Schrift des Knopfs, nicht die Feiertagsfarbe."""
        self.assertRegex(lesen("bausteine/planblatt.css"), r"\.plan-raster button\.feiertag:not\(\.gewaehlt\)\{color:var\(--c-feiertag\)\}")


class BrueckentageAuswahlUnveraendert(unittest.TestCase):
    """P13: bericht.brueckentage liefert genau die Vorschläge des Kerns (ur.brueckentage, die besten BRUECKE_ANZAHL), nur nach Datum."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück und legt eine neue Datenbank an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        self.db = neue_db()

    def mit_kern(self, j: int, heute: date) -> tuple:
        """Ergebnis von bericht.brueckentage und die rohe Liste des Kerns (Reihenfolge nach Güte)."""
        with mock.patch.object(bericht.ur, "brueckentage", wraps=ur.brueckentage) as kern:
            r = bericht.brueckentage(self.db, j, heute)
        return r, ur.brueckentage(*kern.call_args.args)     # derselbe Aufruf noch einmal: die Auswahl des Kerns

    def pruefen(self, j: int, heute: date):
        """Prüft, dass die Brückentage des Jahres in Reihenfolge und Menge genau den Vorschlägen des Kerns entsprechen."""
        r, roh = self.mit_kern(j, heute)
        erwartet = sorted(([d.isoformat() for d in u], v.isoformat(), b.isoformat()) for u, v, b in roh)
        self.assertEqual([(x["urlaub"], x["von"], x["bis"]) for x in r], [(u, v, b) for u, v, b in sorted(erwartet, key=lambda k: (k[1], k[2], k[0][0]))])
        self.assertEqual(sorted((x["urlaub"], x["von"], x["bis"]) for x in r), erwartet)   # gleiche Menge wie der Kern
        self.assertLessEqual(len(r), ur.BRUECKE_ANZAHL)

    def test_gleiche_auswahl_mehrere_jahre(self):
        """2026 bis 2030 (2028 Schaltjahr): dieselben Vorschläge wie der Kern, nach Datum."""
        for j in range(2026, 2031):
            with self.subTest(j=j):
                self.pruefen(j, date(j, 1, 1))

    def test_mitten_im_jahr_ab_heute(self):
        """Ab 15.05.2026: nur noch Vorschläge ab heute, weiter nach Datum; der erste beginnt nicht vor dem ersten Urlaubstag ab heute."""
        r = bericht.brueckentage(self.db, 2026, date(2026, 5, 15))
        self.assertTrue(r)
        self.assertTrue(all(u >= "2026-05-15" for x in r for u in x["urlaub"]))
        self.assertEqual([(x["von"], x["bis"]) for x in r], sorted((x["von"], x["bis"]) for x in r))
        self.pruefen(2026, date(2026, 5, 15))

    def test_gleicher_beginn_kuerzere_zuerst(self):
        """Gleiches „von“: das frühere „bis“ zuerst (Gleichstand nach Datum, nicht nach Güte)."""
        r = bericht.brueckentage(self.db, 2026, date(2026, 1, 1))
        paare = [(x["von"], x["bis"]) for x in r]
        gleich = [p for p in paare if sum(q[0] == p[0] for q in paare) > 1]
        self.assertTrue(gleich, "2026 hat mehrere Vorschläge ab 31.12.2025")
        self.assertEqual(paare, sorted(paare))

    def test_teilzeit_und_eigener_freier_tag(self):
        """Teilzeit Mo bis Do im Herbst und ein eigener freier Tag: Auswahl wie der Kern, Anzeige nach Datum."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 9, 1), date(2026, 12, 31), 32.0, "teilzeit", "Mo,Di,Mi,Do"))
        self.db.jahr_setzen(2026, 30, [date(2026, 7, 10)], {date(2026, 7, 10): "Betriebsausflug"})
        self.pruefen(2026, date(2026, 1, 1))

    def test_elternzeit_ganzes_jahr_keine_vorschlaege(self):
        """Elternzeit das ganze Jahr: kein Arbeitstag, also nichts zu überbrücken; leer und kein Fehler."""
        self.db.abschnitt_speichern(Abschnitt(date(2026, 1, 1), date(2026, 12, 31), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.assertEqual(bericht.brueckentage(self.db, 2026, date(2026, 1, 1)), [])

    def test_modul_urlaub_aus_leer(self):
        konfig.aendern({"module_aus": ["urlaub"]}, "rueckwirkend")
        self.assertEqual(bericht.brueckentage(self.db, 2026, date(2026, 1, 1)), [])

    def test_anzahl_null_leer(self):
        """BRUECKE_ANZAHL 0 (Grenze): keine Vorschläge, kein Fehler beim Sortieren."""
        with mock.patch.object(ur, "BRUECKE_ANZAHL", 0):
            self.assertEqual(bericht.brueckentage(self.db, 2026, date(2026, 1, 1)), [])


if __name__ == "__main__":
    unittest.main()
