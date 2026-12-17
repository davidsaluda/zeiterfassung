# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Auftrag 29.11.2026, Punkt 14 (Auswertung zeigt nur, was zutrifft), unabhängig vom Team geschrieben.

Geprüft wird jede Zeile einzeln (an mit Wert, weg bei 0, weg bei abgeschaltetem Modul), Pflichtzeilen auch bei allen Modulen aus,
unveränderte Rechnung (API liefert weiter alle Felder), Teilzeit ohne Elternzeit-Zeile, Elternzeit über Schaltjahr und Jahreswechsel,
Urlaub am Feiertag, Jahreswechsel im Monatsnachweis, Word-Datei und Monat-Excel, dazu die Seiten Steuer und Monatsnachweis."""
import io
import os
import shutil
import sys
import unittest
import zipfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_ui_auswertung import BOESE, STEUER, nachweis_api, node  # noqa: E402
from ausgabe import dokument  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from tests.vorlage import frisch  # noqa: E402

# Feld der Übersicht: (Text in bericht.uebersicht_zeilen, Modul, das die Zeile abschaltet; None = kein Modul)
FELDER = {"urlaub": ("Erholungsurlaub (Tage)", "urlaub"), "angespart": ("Angesparter Urlaub (Tage)", "angespart"),
          "gleittage": ("Gleittage", "gleittage"), "krank": ("Kranktage (ohne „Krank im Dienst“)", "krank"),
          "krank_dienst": ("Krank im Dienst (kein Kranktag, Fehlzeit aufgefüllt)", "krank"), "sonderurlaub": ("Sonderurlaub (Tage)", "sonderurlaub"),
          "kind_krank": ("Kind krank (Tage)", "kind_krank"), "elternzeit_tage": ("Tage in Elternzeit", None)}
PFLICHT = ["Tage im Homeoffice (nur HO, ohne Büro)", "Tage im Büro (auch mit HO am selben Tag)", "HO-Stunden", "Büro-Stunden", "HO-Quote"]
# Texte der Seite Steuer je Feld (steuer.js)
SEITE = {"urlaub": "Erholungsurlaub (Tage)", "angespart": "Angesparter Urlaub (Tage)", "gleittage": "Gleittage", "krank": "Kranktage (ohne „Krank im Dienst“)",
         "krank_dienst": "Krank im Dienst (nur aufgeführt)", "sonderurlaub": "Sonderurlaub (Tage)", "kind_krank": "Kind krank (Tage)",
         "elternzeit_tage": "Tage in Elternzeit"}
NULLEN = {k: 0 for k in list(FELDER) + ["krank_attest"]}


def texte(zeilen) -> list:
    """Erste Spalte einer Zeilenliste."""
    return [z[0] for z in zeilen]


def leeres_jahr() -> dict:
    """bericht.steuer eines Jahres ohne Einträge (alle Zähler 0)."""
    return bericht.steuer(frisch(), 2031)


class Basis(unittest.TestCase):
    """Konfiguration vor und nach jedem Test auf Werkseinstellung."""

    def setUp(self):
        """Setzt die Voreinstellungen vor und nach dem Test zurück."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()


class UebersichtJedeZeile(Basis):
    """bericht.uebersicht_zeilen (Steuer-PDF, Excel): jede Zeile für sich."""

    def test_jede_zeile_erscheint_allein_mit_wert(self):
        s = leeres_jahr()
        for feld, (text, _) in FELDER.items():
            with self.subTest(feld=feld):
                z = texte(bericht.uebersicht_zeilen({**s, feld: 1}))
                self.assertEqual(sorted(z), sorted(PFLICHT + [text]))

    def test_jede_zeile_fehlt_bei_abgeschaltetem_modul(self):
        s = leeres_jahr()
        for feld, (text, modul) in FELDER.items():
            if not modul:
                continue
            with self.subTest(feld=feld):
                konfig.setzen({"module_aus": [modul]})
                self.assertNotIn(text, texte(bericht.uebersicht_zeilen({**s, feld: 3})))
                konfig.zuruecksetzen()

    def test_elternzeit_ohne_modul_bleibt_bei_allen_modulen_aus(self):
        konfig.setzen({"module_aus": [m for m in konfig.MODULE if m != "nachweis"]})
        z = texte(bericht.uebersicht_zeilen({**leeres_jahr(), "elternzeit_tage": 5}))
        self.assertIn("Tage in Elternzeit", z)

    def test_pflichtzeilen_bei_allen_modulen_aus(self):
        konfig.setzen({"module_aus": list(konfig.MODULE)})
        self.assertEqual(texte(bericht.uebersicht_zeilen(leeres_jahr())), PFLICHT)

    def test_attest_nur_mit_kranktagen_und_modul(self):
        s = {**leeres_jahr(), "krank": 2, "krank_attest": 1}
        self.assertIn(["davon mit Attest", 1], bericht.uebersicht_zeilen(s))
        konfig.setzen({"module_aus": ["krank"]})
        self.assertNotIn("davon mit Attest", texte(bericht.uebersicht_zeilen(s)))

    def test_halber_wert_zaehlt(self):
        """Ein Startwert mit Bruchteil (0,5) liegt über 0 und erscheint."""
        self.assertIn(["Gleittage", 0.5], bericht.uebersicht_zeilen({**leeres_jahr(), "gleittage": 0.5}))


class RechnungUnveraendert(Basis):
    """Nur die Anzeige filtert: bericht.steuer (und damit die API) liefert weiter alle Felder, auch mit 0."""

    def test_steuer_liefert_alle_felder_mit_0(self):
        s = leeres_jahr()
        for feld in NULLEN:
            self.assertEqual(s[feld], 0, feld)
        self.assertEqual(s["elternzeit_zeitraeume"], [])
        self.assertEqual(s["krank_zeitraeume"], [])

    def test_modul_aus_aendert_die_zahl_nicht(self):
        db = frisch()
        db.tag_setzen(date(2031, 3, 5), 0, 0, "krank", "")
        vorher = bericht.steuer(db, 2031)["krank"]
        konfig.setzen({"module_aus": ["krank"]})
        self.assertEqual(bericht.steuer(db, 2031)["krank"], vorher)
        self.assertEqual(vorher, 1)


class ElternzeitGrenzen(Basis):
    """Elternzeit-Zeile und -Tabelle nur, wenn im Jahr Elternzeit liegt."""

    def test_teilzeit_ist_keine_elternzeit(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 1, 1), date(2031, 12, 31), 20, "teilzeit", "Mo,Di,Mi,Do,Fr"))
        db.tag_setzen(date(2031, 3, 4), 240, 0, "", "")
        s = bericht.steuer(db, 2031)
        self.assertNotIn("Tage in Elternzeit", texte(bericht.uebersicht_zeilen(s)))
        self.assertNotIn(("h", bericht.ELTERNZEIT_TITEL), dokument.steuer_dokument(s))
        self.assertNotIn("xl/worksheets/sheet2.xml", zipfile.ZipFile(io.BytesIO(dokument.steuer_xlsx(s))).namelist())

    def test_elternzeit_ueber_29_februar(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2028, 2, 28), date(2028, 3, 1), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        s = bericht.steuer(db, 2028)
        zeilen = dict(bericht.uebersicht_zeilen(s))
        self.assertEqual(zeilen["Tage in Elternzeit"], s["elternzeit_tage"])
        self.assertGreater(s["elternzeit_tage"], 0)
        self.assertIn(("h", bericht.ELTERNZEIT_TITEL), dokument.steuer_dokument(s))

    def test_elternzeit_endet_am_31_dezember_nicht_im_folgejahr(self):
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2031, 12, 1), date(2031, 12, 31), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.assertIn("Tage in Elternzeit", texte(bericht.uebersicht_zeilen(bericht.steuer(db, 2031))))
        s32 = bericht.steuer(db, 2032)
        self.assertNotIn("Tage in Elternzeit", texte(bericht.uebersicht_zeilen(s32)))
        self.assertNotIn(("h", bericht.ELTERNZEIT_TITEL), dokument.steuer_dokument(s32))

    def test_elternzeit_ab_neujahr_nicht_im_vorjahr(self):
        """Beginn am Feiertag Do 01.01.2032: nur 2032 sichtbar."""
        db = frisch()
        db.abschnitt_speichern(Abschnitt(date(2032, 1, 1), date(2032, 1, 31), 0, "elternzeit", "Mo,Di,Mi,Do,Fr"))
        self.assertNotIn("Tage in Elternzeit", texte(bericht.uebersicht_zeilen(bericht.steuer(db, 2031))))
        self.assertIn("Tage in Elternzeit", texte(bericht.uebersicht_zeilen(bericht.steuer(db, 2032))))


class SteuerPdfOhneNullen(Basis):
    """steuer_dokument: Tabelle der Angaben hat außer Pflichtzeilen keine 0."""

    def test_keine_nullzeile_ausser_pflicht(self):
        db = frisch()
        db.tag_setzen(date(2031, 3, 4), 0, 480, "", "")
        rows = dokument.steuer_dokument(bericht.steuer(db, 2031))[2][2]
        null = [t for t, w in rows if w in ("0", "0,0", "00:00") and t not in PFLICHT]
        self.assertEqual(null, [])
        self.assertEqual(texte(rows), PFLICHT)


class NachweisGrenzen(Basis):
    """Monatsnachweis (Blöcke, Word): Summen nur, wenn sie zutreffen; Tagestabelle vollständig."""

    def bloecke(self, db, j, m, mit_zeiten=False):
        """Blöcke des Nachweises."""
        return dokument.nachweis_dokument(dokument.nachweis_daten(db, j, m), mit_zeiten)

    def test_urlaub_am_feiertag_zaehlt_nicht_also_keine_summe(self):
        """Urlaub am Do 25.12.2031 (Feiertag) zählt nicht als Urlaubstag: nur Arbeitsstunden gesamt."""
        db = frisch()
        db.tag_setzen(date(2031, 12, 25), 0, 0, "urlaub", "")
        self.assertEqual(self.bloecke(db, 2031, 12)[4][1], ["Arbeitsstunden gesamt"])

    def test_jahreswechsel_urlaub_nur_im_dezember(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 30), 0, 0, "urlaub", "")         # 31.12. ist ab Werk frei (zählt nicht)
        dez, jan = self.bloecke(db, 2031, 12), self.bloecke(db, 2032, 1)
        self.assertEqual(dez[4][1], ["Arbeitsstunden gesamt", "Erholungsurlaub (Tage)"])
        self.assertEqual(jan[4][1], ["Arbeitsstunden gesamt"])
        self.assertEqual((len(dez[3][2]), len(jan[3][2])), (31, 31))

    def test_angesparter_urlaub_eigene_summe(self):
        """Debugging 29.11.2026 (exportkuerz): Erholungsurlaub und Angesparter Urlaub werden nie zusammengezählt, auch nicht im Nachweis."""
        db = frisch()
        db.tag_setzen(date(2031, 12, 30), 0, 0, "angespart", "")
        self.assertEqual(self.bloecke(db, 2031, 12)[4], ("t", ["Arbeitsstunden gesamt", "Angesparter Urlaub (Tage)"], [["00:00", "1"]]))

    def test_freizeitausgleich_mit_modul_an_und_aus(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 30), 0, 0, "freizeit", "")
        self.assertIn("Freizeitausgleich (Tage)", self.bloecke(db, 2031, 12)[4][1])
        konfig.setzen({"module_aus": ["freizeit"]})
        self.assertEqual(self.bloecke(db, 2031, 12)[4][1], ["Arbeitsstunden gesamt"])

    def test_spaltenzahl_gleich_wertezahl(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 29), 0, 0, "gleittag", "")
        db.tag_setzen(date(2031, 12, 30), 0, 0, "urlaub", "")
        kopf, werte = self.bloecke(db, 2031, 12)[4][1:]
        self.assertEqual(kopf, ["Arbeitsstunden gesamt", "Erholungsurlaub (Tage)", "Gleittage"])
        self.assertEqual(werte, [["00:00", "1", "1"]])

    def test_tagestabelle_mit_zeiten_vollstaendig_im_februar_schaltjahr(self):
        self.assertEqual(len(self.bloecke(frisch(), 2028, 2, mit_zeiten=True)[3][2]), 29)

    def test_word_ohne_nullsummen(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 2), 480, 0, "", "")
        roh = dokument.nachweis_datei(dokument.nachweis_daten(db, 2031, 12), "docx")
        xml = zipfile.ZipFile(io.BytesIO(roh)).read("word/document.xml").decode("utf-8")
        self.assertIn("Arbeitsstunden gesamt", xml)
        for text in ("Erholungsurlaub (Tage)", "Gleittage", "Freizeitausgleich"):
            self.assertNotIn(text, xml)


class MonatExportGrenzen(Basis):
    """Export Monat: Kernwerte bleiben, Abwesenheiten nur mit Wert und Modul, auch in der Excel-Datei."""

    KERN = ["HO-Stunden", "Büro-Stunden", "Ist-Zeit", "HO-Quote", "Tage HO", "Tage Büro"]

    def test_leerer_monat_nur_kernwerte(self):
        self.assertEqual(texte(dokument.monat_dokument(frisch(), 2031, 12)[2][2]), self.KERN)

    def test_gleittag_mit_modul_an_und_aus(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 30), 0, 0, "gleittag", "")
        self.assertEqual(texte(dokument.monat_dokument(db, 2031, 12)[2][2]), self.KERN + ["Gleittage"])
        konfig.setzen({"module_aus": ["gleittage"]})
        self.assertEqual(texte(dokument.monat_dokument(db, 2031, 12)[2][2]), self.KERN)

    def test_excel_ohne_nullzeilen(self):
        db = frisch()
        db.tag_setzen(date(2031, 12, 2), 480, 0, "", "")
        mappe = zipfile.ZipFile(io.BytesIO(dokument.monat_xlsx(db, 2031, 12)))
        inhalt = "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist() if n.endswith(".xml"))
        self.assertIn("Ist-Zeit", inhalt)
        for text in ("Gleittage", ">Krank<", ">Urlaub<"):
            self.assertNotIn(text, inhalt)


def steuer_seite(konfig_=None, **mehr) -> str:
    """HTML der Seite Steuer mit STEUER, alle Zähler 0, dazu mehr."""
    return node("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": {**STEUER, **NULLEN, **mehr}}, konfig_)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class SteuerSeiteGegen(unittest.TestCase):
    """Seite Steuer: dieselbe Regel wie die Dateien, je Feld."""

    def test_jedes_feld_allein(self):
        for feld, text in SEITE.items():
            with self.subTest(feld=feld):
                html = steuer_seite(**{feld: 4})
                self.assertIn("Abwesenheit 2026", html)
                self.assertIn(text, html)
                for anderes, t in SEITE.items():
                    if anderes != feld and t not in text:
                        self.assertNotIn(t, html, anderes)

    def test_nur_gleittag_ohne_urlaub(self):
        html = steuer_seite(gleittage=2)
        self.assertIn("<span>Gleittage</span><b>2</b>", html)
        self.assertNotIn("Urlaubstage", html)
        self.assertNotIn("Erholungsurlaub", html)

    def test_pflicht_bei_0_stunden(self):
        html = steuer_seite(ho_tage=0, dst_tage=0, ho_stunden="00:00", dst_stunden="00:00", quote="–")
        for text in ("HO-Quote", "Tage im Homeoffice (nur HO, ohne Büro)", "Tage im Büro (auch mit HO am selben Tag)", "HO-Stunden", "Büro-Stunden"):
            self.assertIn(text, html)
        self.assertNotIn("Abwesenheit 2026", html)

    def test_elternzeit_zeitraum_maskiert(self):
        html = steuer_seite(elternzeit_tage=3, elternzeit_zeitraeume=[{"von": "29.12.2026", "bis": "31.12.2026", "tage": 3, "hinweis": BOESE}])
        self.assertIn(">Elternzeit 2026</h2>", html)
        self.assertNotIn(BOESE, html)

    def test_attest_ohne_kranktage_modul_aus(self):
        html = steuer_seite({"module_aus": ["krank"]}, krank=2, krank_attest=2)
        self.assertNotIn("davon mit Attest", html)
        self.assertNotIn("Abwesenheit 2026", html)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class NachweisSeiteGegen(unittest.TestCase):
    """Vorschau Monatsnachweis: Freizeitausgleich und 0 Stunden."""

    def seite(self, konfig_=None, **summe):
        """HTML des Nachweises November 2026 mit diesen Summen."""
        s = {"stunden": "0:00", "urlaub": 0, "gleittage": 0, "freizeit": 0, **summe}
        return node("seiten/monatsnachweis.js", "seiteMonatsnachweis()", nachweis_api(summe=s), konfig_, hash_="#/monatsnachweis")

    def test_0_stunden_bleiben(self):
        html = self.seite()
        self.assertIn("Arbeitsstunden gesamt", html)
        self.assertIn("0:00", html)

    def test_freizeit_an_und_aus(self):
        self.assertIn("Freizeitausgleich (Tage)", self.seite(freizeit=1))
        self.assertNotIn("Freizeitausgleich (Tage)", self.seite({"module_aus": ["freizeit"]}, freizeit=1))

    def test_alle_summen(self):
        html = self.seite(urlaub=1, gleittage=2, freizeit=3)
        for text in ("Erholungsurlaub (Tage)", "Gleittage", "Freizeitausgleich (Tage)"):
            self.assertIn(text, html)


if __name__ == "__main__":
    unittest.main()
