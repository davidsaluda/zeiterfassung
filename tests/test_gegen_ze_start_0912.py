# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests T12 (Plan 09.12., Usability U2, U5, U8, U13), unabhängig vom Bauteam geschrieben.
U2: Zu-tun-Eintrag „monatsnachweis“ für den Vormonat ab dem 1. Arbeitstag, nur mit Modul monatsnachweis und Nachweis-Kopf (Name oder Arbeitgeber),
Stufe nicht rot (sonst nicht über „Nicht mehr zeigen“ abschaltbar), Knopf im Kopf der Seite Monat.
U5: letzter Einrichtungsschritt „Seit wann erfasst du hier?“, Zu-tun-Eintrag „startwerte“ nur im Einrichtungsjahr und ohne gespeicherte Startwerte.
U8: Suche mit Schnellwahl, Leermeldung mit Zeitraum, Suche nach Tipp-Pause. U13: Menü-Blatt in „Oft“ und „Mehr“.
Grenzfälle: Jahreswechsel, Schaltjahr, Feiertag, Teilzeit, Elternzeit, 0 Minuten, Mitternacht. Annahme der Schnittstelle: Kennung beginnt mit
„monatsnachweis“ (je Monat eigene, damit „Nicht mehr zeigen“ nur den Monat abhakt) bzw. ist „startwerte“, Ziel „#/monatsnachweis/J/M“ bzw.
„#/einstellungen/person“; das Einrichtungsjahr merkt sich die App beim Abschluss der Einrichtung."""
import os
import re
import sys
import unittest
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from daten import konfig  # noqa: E402
from daten import db as db_modul  # noqa: E402
from daten import demo  # noqa: E402
from kern import suche, zutun  # noqa: E402
from routen import routen_zeiten  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

NACHWEIS = "monatsnachweis"
STARTWERTE = "startwerte"
KOPF_NAME = "Erika Beispiel"
STARTWERTE_NULL = {"ho_min": 0, "dst_min": 0, "urlaub": 0, "gleittage": 0, "krank": 0, "kind_krank": 0, "gleitzeit_min": 0, "freizeit_min": 0}


def eintrag(eintraege, kennung):
    """Der erste Eintrag, dessen Kennung mit kennung beginnt, oder None."""
    return next((e for e in eintraege if e["id"].startswith(kennung)), None)


def db_mit_kopf(kopf=None, vormonat=(2031, 12)):
    """Frische Datenbank mit Nachweis-Kopf und einem Bürotag am 3. des Vormonats (der Nachweis hat dann Inhalt)."""
    db = frisch()
    if kopf is not False:
        db.nachweis_kopf_setzen(kopf or {"name": KOPF_NAME})
    db.tag_setzen(date(*vormonat, 3), 0, 480, "", "")
    return db


class MonatsnachweisZutun(unittest.TestCase):
    """U2 (b): Zu-tun-Eintrag „Monatsnachweis für <Vormonat>“."""

    def setUp(self):
        """Schaltet das Modul Monatsnachweis ein (ab Werk nur bei „Nur Büro“ an, Entscheidung des Entwicklers 16.12.2026)."""
        konfig.aendern({"module_aus": []}, "rueckwirkend")

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_jahreswechsel_erst_am_ersten_arbeitstag_nach_neujahr(self):
        """01.01.2032 (Do) ist Feiertag: noch kein Eintrag; Fr 02.01.2032 ist der 1. Arbeitstag: Eintrag für Dezember 2031."""
        db = db_mit_kopf()
        self.assertIsNone(eintrag(zutun.eintraege(db, date(2032, 1, 1), {}), NACHWEIS))
        e = eintrag(zutun.eintraege(db, date(2032, 1, 2), {}), NACHWEIS)
        self.assertIsNotNone(e)
        self.assertIn("Dezember 2031", e["text"])
        self.assertRegex(e["ziel"], r"^#/monatsnachweis/2031/0?12$")

    def test_form_stufe_nicht_rot_und_knopf(self):
        """Hinweis, nie rot: Rote Einträge lassen sich nicht über „Nicht mehr zeigen“ abschalten (zutun.markieren)."""
        e = eintrag(zutun.eintraege(db_mit_kopf(), date(2032, 1, 2), {}), NACHWEIS)
        self.assertIsNotNone(e)
        self.assertEqual(set(e), {"id", "stufe", "text", "knopf", "ziel"})
        self.assertIn(e["stufe"], ("info", "gelb"))
        self.assertTrue(e["knopf"])

    def test_schaltjahr_februar_als_vormonat(self):
        """Mo 01.03.2032 ist der 1. Arbeitstag: Eintrag für Februar 2032 (29 Tage)."""
        db = db_mit_kopf(vormonat=(2032, 2))
        db.tag_setzen(date(2032, 2, 29), 0, 480, "", "")
        e = eintrag(zutun.eintraege(db, date(2032, 3, 1), {}), NACHWEIS)
        self.assertIsNotNone(e)
        self.assertIn("Februar 2032", e["text"])
        self.assertRegex(e["ziel"], r"^#/monatsnachweis/2032/0?2$")

    def test_wochenende_am_monatsanfang(self):
        """So 01.02.2032: kein Arbeitstag, kein Eintrag; Mo 02.02.2032: Eintrag für Januar 2032."""
        db = db_mit_kopf(vormonat=(2032, 1))
        self.assertIsNone(eintrag(zutun.eintraege(db, date(2032, 2, 1), {}), NACHWEIS))
        e = eintrag(zutun.eintraege(db, date(2032, 2, 2), {}), NACHWEIS)
        self.assertIsNotNone(e)
        self.assertIn("Januar 2032", e["text"])

    def test_bleibt_bis_monatsende(self):
        """„Ab dem 1. Arbeitstag“: auch Mitte und Ende des Monats noch da (ausblenden nur über „Später“ und „Nicht mehr zeigen“)."""
        db = db_mit_kopf()
        for tag in (15, 31):
            self.assertIsNotNone(eintrag(zutun.eintraege(db, date(2032, 1, tag), {}), NACHWEIS))

    def test_feiertag_am_ersten_werktag(self):
        """Mo 01.11.2032 ist Allerheiligen (Bayern, ab Werk): kein Eintrag; Di 02.11.2032 ist der 1. Arbeitstag: Eintrag für Oktober 2032."""
        db = db_mit_kopf(vormonat=(2032, 10))
        self.assertIsNone(eintrag(zutun.eintraege(db, date(2032, 11, 1), {}), NACHWEIS))
        e = eintrag(zutun.eintraege(db, date(2032, 11, 2), {}), NACHWEIS)
        self.assertIsNotNone(e)
        self.assertIn("Oktober 2032", e["text"])

    def test_teilzeit_erster_arbeitstag_nach_den_arbeitstagen(self):
        """Teilzeit Di bis Do im März 2032: Mo 01.03. ist kein Arbeitstag, erst Di 02.03. kommt der Eintrag."""
        db = db_mit_kopf(vormonat=(2032, 2))
        db.abschnitt_speichern(Abschnitt(date(2032, 3, 1), date(2032, 3, 31), 24.0, "teilzeit", "Di,Mi,Do"))
        self.assertIsNone(eintrag(zutun.eintraege(db, date(2032, 3, 1), {}), NACHWEIS))
        self.assertIsNotNone(eintrag(zutun.eintraege(db, date(2032, 3, 2), {}), NACHWEIS))

    def test_elternzeit_ohne_soll_tag_kein_eintrag(self):
        """Elternzeit (0 Stunden) über den ganzen August 2032: kein Soll-Tag im Monat, darum an keinem Tag ein Eintrag."""
        db = db_mit_kopf(vormonat=(2032, 7))
        db.abschnitt_speichern(Abschnitt(date(2032, 8, 1), date(2032, 8, 31), 0.0, "elternzeit", ""))
        for tag in range(1, 32):
            self.assertIsNone(eintrag(zutun.eintraege(db, date(2032, 8, tag), {}), NACHWEIS), tag)

    def test_mitternacht_zaehlt_der_kalendertag(self):
        """01.01.2032 23:59 noch kein Eintrag, 02.01.2032 00:00 schon (heute als datetime wie bei der Stempeluhr)."""
        db = db_mit_kopf()
        self.assertIsNone(eintrag(zutun.eintraege(db, datetime(2032, 1, 1, 23, 59), {}), NACHWEIS))
        self.assertIsNotNone(eintrag(zutun.eintraege(db, datetime(2032, 1, 2, 0, 0), {}), NACHWEIS))

    def test_vormonat_mit_null_minuten_ohne_fehler(self):
        """Ein Tag mit 0 Minuten im Vormonat bricht nichts."""
        db = db_mit_kopf()
        db.tag_setzen(date(2031, 12, 4), 0, 0, "", "")
        self.assertIsNotNone(eintrag(zutun.eintraege(db, date(2032, 1, 2), {}), NACHWEIS))

    def test_ohne_nachweis_kopf_kein_eintrag(self):
        """Ohne Name und Arbeitgeber im Kopf braucht niemand den Nachweis: kein Eintrag (nervt sonst jeden)."""
        self.assertIsNone(eintrag(zutun.eintraege(db_mit_kopf(False), date(2032, 1, 2), {}), NACHWEIS))

    def test_nur_arbeitgeber_genuegt(self):
        """Arbeitgeber ohne Name ist auch ein gesetzter Kopf."""
        db = db_mit_kopf({"arbeitgeber": "Musteramt"})
        self.assertIsNotNone(eintrag(zutun.eintraege(db, date(2032, 1, 2), {}), NACHWEIS))

    def test_modul_monatsnachweis_aus_kein_eintrag(self):
        db = db_mit_kopf()
        konfig.aendern({"module_aus": ["monatsnachweis"]}, "rueckwirkend")
        self.assertIsNone(eintrag(zutun.eintraege(db, date(2032, 1, 2), {}), NACHWEIS))

    def test_modul_zutun_aus_kein_eintrag(self):
        db = db_mit_kopf()
        konfig.aendern({"module_aus": ["zutun"]}, "rueckwirkend")
        self.assertEqual(zutun.eintraege(db, date(2032, 1, 2), {}), [])

    def test_text_ohne_angaben_aus_dem_kopf(self):
        """Der Text nennt nur Monat und Jahr, nie Name oder Arbeitgeber (keine persönlichen Daten in Zu tun, kein Echo von Eingaben)."""
        db = db_mit_kopf({"name": "<b>Erika</b>", "arbeitgeber": "Amt&Co"})
        e = eintrag(zutun.eintraege(db, date(2032, 1, 2), {}), NACHWEIS)
        self.assertIsNotNone(e)
        self.assertNotIn("Erika", e["text"])
        self.assertNotIn("Amt", e["text"])
        self.assertNotIn("<", e["text"])


class DemoZutun(unittest.TestCase):
    """Demo-Regel: Die Demo setzt einen Nachweis-Kopf; Zu tun bleibt mit Modul an und aus gültig (feste Samen nur im Test)."""

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_demo_mit_und_ohne_modul(self):
        for samen in range(3):
            db = frisch()
            demo.befuellen(db, date(2032, 1, 2), samen)
            for e in zutun.eintraege(db, date(2032, 1, 2), {}):
                self.assertEqual(set(e) - {"fehlend"}, {"id", "stufe", "text", "knopf", "ziel"})
            konfig.aendern({"module_aus": ["monatsnachweis"]}, "rueckwirkend")
            self.assertIsNone(eintrag(zutun.eintraege(db, date(2032, 1, 2), {}), NACHWEIS))
            konfig.zuruecksetzen()


class StartwerteZutun(unittest.TestCase):
    """U5: Hinweis auf Startwerte nur im Einrichtungsjahr, nach dem 01.01., solange keine Startwerte gespeichert sind.
    Den Tag merkt sich die App beim Abschluss der Einrichtung „ab heute“ (echtes heute; die Oberfläche schickt seit immer mit),
    darum hier relativ zu date.today(). „Seit Jahresbeginn“ braucht keine Startwerte."""

    def setUp(self):
        """Frische Datenbank, Einrichtung heute abgeschlossen; am 01.01. selbst entfällt der Hinweis (es gibt keinen Tag davor)."""
        self.heute = date.today()
        if (self.heute.month, self.heute.day) == (1, 1):
            self.skipTest("am 01.01. gibt es keinen Hinweis auf Startwerte")
        self.db = frisch()
        self.db.einrichtung_setzen("fertig", "heute")

    def tearDown(self):
        """Setzt die Einstellungen auf den Werkszustand zurück."""
        konfig.zuruecksetzen()

    def test_im_einrichtungsjahr_hinweis_zu_den_startwerten(self):
        e = eintrag(zutun.eintraege(self.db, self.heute, {}), STARTWERTE)
        self.assertIsNotNone(e)
        self.assertIn(e["stufe"], ("info", "gelb"))
        self.assertTrue(e["ziel"].startswith("#/einstellungen/person"))

    def test_im_folgejahr_kein_hinweis(self):
        """Jahreswechsel: im Jahr nach der Einrichtung nie mehr."""
        self.assertIsNone(eintrag(zutun.eintraege(self.db, date(self.heute.year + 1, 3, 2), {}), STARTWERTE))

    def test_mit_gespeicherten_startwerten_kein_hinweis(self):
        self.db.startwerte_setzen({"ab": self.heute.isoformat(), **STARTWERTE_NULL}, sichern=False)
        self.assertIsNone(eintrag(zutun.eintraege(self.db, self.heute, {}), STARTWERTE))

    def test_ohne_abgeschlossene_einrichtung_kein_hinweis(self):
        """Ohne gemerkte Einrichtung ist das Einrichtungsjahr unbekannt: kein Hinweis für bestehende Nutzer nach dem Update."""
        self.assertIsNone(eintrag(zutun.eintraege(frisch(), self.heute, {}), STARTWERTE))

    def test_seit_jahresbeginn_kein_hinweis(self):
        """Seit Jahresbeginn trägt die Person die Tage selbst nach: kein Hinweis auf Startwerte."""
        self.db.einrichtung_setzen("fertig", "jahresbeginn")
        self.assertIsNone(eintrag(zutun.eintraege(self.db, self.heute, {}), STARTWERTE))

    def test_alte_einrichtung_ohne_jahr_kein_hinweis(self):
        """Bestand vor dem Update: Einrichtung „fertig“ ohne gemerktes Jahr (nur der Meta-Schlüssel): kein Hinweis."""
        alt = frisch()
        alt.meta_setzen(db_modul.EINRICHTUNG, "fertig")
        self.assertIsNone(eintrag(zutun.eintraege(alt, self.heute, {}), STARTWERTE))

    def test_modul_zutun_aus(self):
        konfig.aendern({"module_aus": ["zutun"]}, "rueckwirkend")
        self.assertEqual(zutun.eintraege(self.db, self.heute, {}), [])


class SucheAlleJahre(unittest.TestCase):
    """U8 „Alle Jahre“: der größte erlaubte Zeitraum geht durch die Route, die Grenzen bleiben, Meldungen ohne Echo."""

    def test_alle_jahre_von_1970_bis_2200_erlaubt(self):
        k = routen_zeiten._suche_kriterien("von=1970-01-01&bis=2200-12-31&text=x")
        self.assertEqual((k["von"], k["bis"]), (date(1970, 1, 1), date(2200, 12, 31)))

    def test_ausserhalb_abgelehnt_ohne_echo(self):
        for abfrage in ("von=1969-12-31&bis=2200-12-31", "von=1970-01-01&bis=2201-01-01", "von=%3Cb%3E&bis=2200-12-31"):
            with self.assertRaises(Exception) as fehler:
                routen_zeiten._suche_kriterien(abfrage)
            for echo in ("1969", "2201", "<b>"):
                self.assertNotIn(echo, str(fehler.exception))

    def test_alle_jahre_ueber_jahreswechsel_und_schalttag(self):
        db = frisch()
        for d in (date(1970, 1, 1), date(2031, 12, 31), date(2032, 1, 1), date(2032, 2, 29), date(2200, 12, 31)):
            db.tag_setzen(d, 0, 480, "", "Notiz")
        r = suche.suchen(db.tage_alle(), text="notiz", arten=(), ort="", von=date(1970, 1, 1), bis=date(2200, 12, 31), zeitformat="hhmm")
        self.assertEqual(r["anzahl"], 5)
        self.assertFalse(r["mehr"])


def funktion(js: str, name: str) -> str:
    """Quelltext der Funktion name bis zur ersten Zeile „}“ am Zeilenanfang."""
    treffer = re.search(rf"function {name}\(.*?\n}}\n", js, re.S)
    return treffer.group(0) if treffer else ""


class Oberflaeche(unittest.TestCase):
    """U2 (a), U5, U8, U13 in der Oberfläche (Texte und Ziele im Quelltext, ohne innerHTML)."""

    def test_monat_knopf_monatsnachweis_im_kopf(self):
        js = webtext.lesen("seiten/monat.js")
        self.assertIn("Monatsnachweis", js)
        self.assertIn("#/monatsnachweis/", js)

    def test_einrichtung_letzter_schritt_seit_wann(self):
        js = webtext.lesen("seiten/start.js")
        for text in ("Seit wann erfasst du hier?", "Seit Jahresbeginn", "#/einstellungen/person"):
            self.assertIn(text, js)
        self.assertRegex(js, r"[Aa]b heute")

    def test_suche_schnellwahl_und_standard_zwoelf_monate(self):
        js = webtext.lesen("seiten/suche.js")
        for text in ("Dieses Jahr", "Letzte 12 Monate", "Alle Jahre", "In allen Jahren suchen"):
            self.assertIn(text, js)
        vorgabe = re.search(r"const sucheVorgabe = .*", js)
        self.assertTrue(vorgabe and "-12-31" not in vorgabe.group(0), "Standard ist nicht mehr das laufende Jahr")

    def test_suche_leermeldung_nennt_zeitraum(self):
        self.assertIn("Keine Tage im Zeitraum {von}–{bis}", webtext.lesen("seiten/suche.js"))

    def test_suche_nach_tipp_pause_400_ms(self):
        self.assertRegex(webtext.lesen("seiten/suche.js"), r"\b400\b")

    def test_menue_blatt_in_oft_und_mehr(self):
        js = webtext.lesen("darstellung.js")
        blatt = funktion(js, "menueBlatt")
        self.assertIn("MENUE_GRUPPEN", blatt)
        self.assertIn('const MENUE_GRUPPEN = [["oft", "Oft"], ["mehr", "Mehr"]', js)   # Oft und Mehr vorn; D12 hängt „Ansicht und Hilfe“ an
        self.assertNotIn("innerHTML", blatt)
        for text in ("Monatsnachweis", "Synchronisieren", "Zuletzt gesichert"):
            self.assertIn(text, js)


if __name__ == "__main__":
    unittest.main()
