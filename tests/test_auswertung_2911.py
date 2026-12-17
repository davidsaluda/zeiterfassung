# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Punkt 14: Steuer, Monatsnachweis und Export zeigen nur, was zutrifft, auf den Seiten und in den Dateien.

Zeilen und Abschnitte, die im Zeitraum 0 oder leer sind, fallen weg, ebenso Zeilen abgeschalteter Module. Pflicht bleiben: Quote, HO- und
Büro-Stunden, HO- und Büro-Tage (Steuer), Ist und Soll (Monat), Arbeitsstunden gesamt und die vollständige Tagestabelle (Monatsnachweis).
Gerechnet wird nichts Neues: dieselben Zahlen, nur weniger Zeilen."""
import io
import os
import sys
import unittest
import zipfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_ui_auswertung import STEUER, START, ZEITRAUM, nachweis_antwort, nachweis_api, node  # noqa: E402
from ausgabe import dokument  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
import pruefdaten  # noqa: E402

ELTERNZEIT = "Tage in Elternzeit"
NULL_ZEILEN = ("Angesparter Urlaub (Tage)", "Gleittage", "Kranktage (ohne „Krank im Dienst“)", "davon mit Attest", ELTERNZEIT,
               "Krank im Dienst (kein Kranktag, Fehlzeit aufgefüllt)", "Sonderurlaub (Tage)", "Kind krank (Tage)")
PFLICHT_STEUER = ("Tage im Homeoffice (nur HO, ohne Büro)", "Tage im Büro (auch mit HO am selben Tag)", "HO-Stunden", "Büro-Stunden", "HO-Quote")


def texte(zeilen) -> list:
    """Die Angaben (erste Spalte) einer Zeilenliste."""
    return [z[0] for z in zeilen]


class SteuerDateien(unittest.TestCase):
    """bericht.uebersicht_zeilen (Excel, PDF), steuer_xlsx und steuer_dokument."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_ohne_elternzeit_keine_elternzeit_zeile(self):
        db = frisch()
        db.tag_setzen(date(2031, 3, 4), 480, 0, "", "")
        z = texte(bericht.uebersicht_zeilen(bericht.steuer(db, 2031)))
        for text in NULL_ZEILEN + ("Erholungsurlaub (Tage)",):
            self.assertNotIn(text, z)
        for text in PFLICHT_STEUER:
            self.assertIn(text, z)

    def test_pflichtzeilen_auch_bei_0(self):
        """Leeres Jahr: HO- und Büro-Tage, Stunden und Quote bleiben (0 Minuten)."""
        self.assertEqual(texte(bericht.uebersicht_zeilen(bericht.steuer(frisch(), 2031))), list(PFLICHT_STEUER))

    def test_geplante_elternzeit_sichtbar(self):
        """Elternzeit 0 h vom Mo 15.12.2031 bis Fr 16.01.2032 (geplant, über den Jahreswechsel): in beiden Jahren sichtbar, Zeile und Tabelle."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 12, 15), date(2032, 1, 16), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        for j in (2031, 2032):
            s = bericht.steuer(db, j)
            zeilen = dict((t, w) for t, w in bericht.uebersicht_zeilen(s))
            self.assertGreater(zeilen[ELTERNZEIT], 0, j)
            self.assertIn(("h", bericht.ELTERNZEIT_TITEL), dokument.steuer_dokument(s), j)
        self.assertNotIn(ELTERNZEIT, texte(bericht.uebersicht_zeilen(bericht.steuer(db, 2033))))

    def test_modul_aus_trotz_wert(self):
        """Kind krank Mo 23.06.2031 (1 Tag), Modul aus: keine Zeile; Modul an: Zeile."""
        db = frisch()
        db.tag_setzen(date(2031, 6, 23), 0, 0, "kind_krank", "")
        self.assertIn(["Kind krank (Tage)", 1], bericht.uebersicht_zeilen(bericht.steuer(db, 2031)))
        konfig.setzen({"module_aus": ["kind_krank"]})
        self.assertNotIn("Kind krank (Tage)", texte(bericht.uebersicht_zeilen(bericht.steuer(db, 2031))))

    def test_startwerte_ohne_nullen(self):
        """Datensatz B (2025): Block „Stand bis …“ ohne Kind krank (0), mit HO-, Büro-Stunden, Urlaub 12, Gleittage 3, Kranktage 4."""
        db = frisch()
        pruefdaten.befuellen_b(db)
        zeilen = bericht.uebersicht_zeilen(bericht.steuer(db, 2025))
        k = zeilen.index(["Stand bis 15.06.2025 (Startwerte)", ""])
        self.assertEqual(zeilen[k + 1:], [["HO-Stunden", "300:00"], ["Büro-Stunden", "240:00"], ["Erholungsurlaub (Tage)", 12], ["Gleittage", 3], ["Kranktage", 4]])

    def test_xlsx_ohne_leere_blaetter(self):
        db = frisch()
        db.tag_setzen(date(2031, 3, 4), 480, 0, "", "")
        namen = zipfile.ZipFile(io.BytesIO(dokument.steuer_xlsx(bericht.steuer(db, 2031)))).namelist()
        self.assertIn("xl/worksheets/sheet1.xml", namen)
        self.assertNotIn("xl/worksheets/sheet2.xml", namen)
        db.abschnitt_speichern(Abschnitt(date(2031, 6, 2), date(2031, 6, 13), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        mappe = zipfile.ZipFile(io.BytesIO(dokument.steuer_xlsx(bericht.steuer(db, 2031))))
        self.assertIn("xl/worksheets/sheet2.xml", mappe.namelist())
        self.assertNotIn("xl/worksheets/sheet3.xml", mappe.namelist())
        self.assertIn(bericht.ELTERNZEIT_TITEL, mappe.read("xl/workbook.xml").decode("utf-8"))


    def test_modul_krank_aus_ohne_zeitraeume(self):
        """Krank Mi 05.03.2031 und Krank im Dienst Do 06.03.2031, Modul Krank aus: keine Krank-Zeilen, keine Tabelle und kein Blatt „Krank“."""
        db = frisch()
        db.tag_setzen(date(2031, 3, 5), 0, 0, "krank", "")
        db.tag_setzen(date(2031, 3, 6), 240, 0, "krank_dienst", "")
        konfig.setzen({"module_aus": ["krank"]})
        s = bericht.steuer(db, 2031)
        self.assertFalse([t for t in texte(bericht.uebersicht_zeilen(s)) if "Krank" in t])
        self.assertNotIn(("h", bericht.KRANK_TITEL), dokument.steuer_dokument(s))
        self.assertNotIn("xl/worksheets/sheet2.xml", zipfile.ZipFile(io.BytesIO(dokument.steuer_xlsx(s))).namelist())


class NachweisDateien(unittest.TestCase):
    """Monatsnachweis (PDF, Word): Summen mit 0 fallen weg, die Tagestabelle bleibt vollständig."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def summen(self, db, j, m):
        """Summenblock und Zahl der Tageszeilen des Nachweises."""
        bl = dokument.nachweis_dokument(dokument.nachweis_daten(db, j, m))
        return bl[4], len(bl[3][2])

    def test_nur_arbeitsstunden(self):
        """Februar 2028 (Schaltjahr) nur mit Arbeit: Summe nur „Arbeitsstunden gesamt“, 29 Tageszeilen."""
        db = frisch()
        db.tag_setzen(date(2028, 2, 29), 480, 0, "", "")
        self.assertEqual(self.summen(db, 2028, 2), (("t", ["Arbeitsstunden gesamt"], [["08:00"]]), 29))

    def test_0_minuten_bleibt_arbeitsstunden(self):
        """Monat ohne einen Eintrag: Arbeitsstunden gesamt 00:00 bleibt, alle 31 Tage stehen da."""
        self.assertEqual(self.summen(frisch(), 2031, 12), (("t", ["Arbeitsstunden gesamt"], [["00:00"]]), 31))

    def test_urlaub_ja_gleittag_nein(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 30), 0, 0, "urlaub", "")
        self.assertEqual(self.summen(db, 2031, 12)[0], ("t", ["Arbeitsstunden gesamt", "Erholungsurlaub (Tage)"], [["00:00", "1"]]))

    def test_modul_aus(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 30), 0, 0, "gleittag", "")
        konfig.setzen({"module_aus": ["gleittage"]})
        self.assertEqual(self.summen(db, 2031, 12)[0][1], ["Arbeitsstunden gesamt"])


class MonatExport(unittest.TestCase):
    """Export Monat (PDF, Excel): Kennzahlen Urlaub, Gleittage, Krank nur über 0; Kernwerte bleiben."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_kennzahlen(self):
        db = frisch()
        db.tag_setzen(date(2031, 3, 4), 480, 0, "", "")
        db.tag_setzen(date(2031, 3, 5), 0, 0, "krank", "")
        kopf = texte(dokument.monat_dokument(db, 2031, 3)[2][2])
        self.assertEqual(kopf, ["HO-Stunden", "Büro-Stunden", "Ist-Zeit", "HO-Quote", "Tage HO", "Tage Büro", "Krank"])
        konfig.setzen({"module_aus": ["krank"]})
        self.assertNotIn("Krank", texte(dokument.monat_dokument(db, 2031, 3)[2][2]))


def steuer_seite(konfig_=None, **mehr) -> str:
    """HTML der Seite Steuer mit der Antwort STEUER und Änderungen."""
    return node("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": {**STEUER, **mehr}}, konfig_)


NULLEN = {k: 0 for k in ("urlaub", "angespart", "gleittage", "sonderurlaub", "krank", "krank_attest", "kind_krank", "krank_dienst", "elternzeit_tage")}


@unittest.skipUnless(__import__("shutil").which("node"), "node fehlt")
class SteuerSeite(unittest.TestCase):
    """Seite Steuer: dieselben Regeln wie die Dateien."""

    def test_ohne_elternzeit(self):
        html = steuer_seite()
        self.assertNotIn(ELTERNZEIT, html)
        self.assertNotIn(">Elternzeit 2026</h2>", html)
        self.assertNotIn(">Kranktage 2026</h2>", html)                     # keine Zeiträume: Karte fällt weg statt „Keine.“
        self.assertNotIn("Keine.", html)
        self.assertNotIn("davon mit Attest", html)                         # krank_attest 0

    def test_mit_geplanter_elternzeit(self):
        html = steuer_seite(elternzeit_tage=24, elternzeit_zeitraeume=[{"von": "15.12.2026", "bis": "31.12.2026", "tage": 10, "hinweis": "geht 2027 weiter"}])
        self.assertIn(f"<span>{ELTERNZEIT}</span><b>24</b>", html)
        self.assertIn(">Elternzeit 2026</h2>", html)

    def test_kranktage_mit_zeitraum(self):
        self.assertIn(">Kranktage 2026</h2>", steuer_seite(krank_zeitraeume=[ZEITRAUM]))

    def test_alles_0_ohne_abwesenheit(self):
        html = steuer_seite(**NULLEN)
        self.assertNotIn("Abwesenheit 2026", html)
        for text in ("HO-Quote", "Tage im Homeoffice (nur HO, ohne Büro)", "Tage im Büro (auch mit HO am selben Tag)", "HO-Stunden", "Büro-Stunden"):
            self.assertIn(text, html)

    def test_kein_gleittag_im_zusatz(self):
        html = steuer_seite(gleittage=0)
        self.assertIn("Erholungsurlaub (Tage)", html)
        self.assertNotIn("Gleittag", html)

    def test_modul_aus(self):
        html = steuer_seite({"module_aus": ["krank", "angespart"]})
        self.assertNotIn("Kranktage", html)
        self.assertNotIn("Angesparter Urlaub", html)

    def test_modul_krank_aus_ohne_zeitraeume(self):
        html = steuer_seite({"module_aus": ["krank"]}, krank_zeitraeume=[ZEITRAUM])
        self.assertNotIn("Kranktage", html)
        self.assertNotIn("Krank im Dienst", html)

    def test_startwerte_ohne_nullen(self):
        html = steuer_seite(start={**START, "kind_krank": 0, "gleittage": 0}, stand_bis="15.06.2026")
        self.assertIn("<span>Kranktage</span><b>3</b>", html)
        self.assertNotIn("Kind krank (Tage)</span><b>0", html)
        self.assertNotIn("<span>Gleittage</span><b>0</b>", html)
        self.assertIn("<span>Büro-Stunden</span><b>45:30</b>", html)


@unittest.skipUnless(__import__("shutil").which("node"), "node fehlt")
class NachweisSeite(unittest.TestCase):
    """Vorschau des Monatsnachweises: Summen wie die Dateien, alle Tage bleiben."""

    def seite(self, **mehr):
        """HTML des Monatsnachweises November 2026."""
        return node("seiten/monatsnachweis.js", "seiteMonatsnachweis()", nachweis_api(**mehr), hash_="#/monatsnachweis")

    def test_nur_zutreffend(self):
        html = self.seite()
        self.assertIn("Arbeitsstunden gesamt", html)
        for text in ("Erholungsurlaub (Tage)", "Gleittage", "Freizeitausgleich (Tage)"):
            self.assertNotIn(text, html)
        for t in nachweis_antwort()["tage"]:                                  # die Tagestabelle bleibt vollständig
            self.assertIn(f"<td>{t['tag']}. {t['wt']}</td>", html)

    def test_urlaub_sichtbar(self):
        html = self.seite(summe={"stunden": "7:45", "urlaub": 2, "gleittage": 0, "freizeit": 0})
        self.assertIn("<td>Erholungsurlaub (Tage)</td>", html)
        self.assertNotIn("Gleittage", html)

    def test_modul_aus(self):
        html = node("seiten/monatsnachweis.js", "seiteMonatsnachweis()", nachweis_api(summe={"stunden": "7:45", "urlaub": 2, "gleittage": 0, "freizeit": 0}),
                    {"module_aus": ["urlaub"]}, hash_="#/monatsnachweis")
        self.assertNotIn("Erholungsurlaub (Tage)", html)


if __name__ == "__main__":
    unittest.main()
