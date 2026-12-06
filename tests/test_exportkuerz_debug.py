# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, exportkuerz: Exporte mit echter Elternzeit (März bis Mai 2027) und eingeschalteter Regel elternzeit_kuerzen
„Urlaub bei Elternzeit kürzen (§ 17 BEEG)“. Alle Exporte zeigen dieselben Zahlen wie die App (bericht.urlaub_stand, bericht.jahr,
bericht.monat): alte Urlaubstage in der Elternzeit zählen nirgends, Erholungsurlaub und Angesparter Urlaub stehen getrennt, die
Anspar-Grenze rechnet mit dem gekürzten Erholungsurlaub. Grenzfälle: Teilmonat (keine Kürzung), Jahreswechsel, Schaltjahr, Schalter aus.
Nur erfundene Tage, nie die echte Datenbank."""
import io
import unittest
import zipfile
from datetime import date

from ausgabe import dokument, export as exportformat
from daten import konfig
from kern import bericht
from kern import urlaub as ur
from kern.regeln import Abschnitt
from tests.vorlage import frisch

SCHALTER = "elternzeit_kuerzen"
ERHOLUNG_AB_WERK = 30                          # Regel „Urlaubstage pro Jahr“ ab Werk (konfig.STANDARD)
GEKUERZT_3_MONATE = 23                         # 30 × 9/12 = 22,5, zugunsten der Person aufgerundet (Beispiel der Hilfe)
URLAUB_JAN, ANGESPART_JAN, GLEIT_JAN, ARBEIT_JAN = date(2027, 1, 11), date(2027, 1, 12), date(2027, 1, 13), date(2027, 1, 14)
URLAUB_EZ, GLEIT_EZ, ANGESPART_EZ = date(2027, 4, 12), date(2027, 4, 13), date(2027, 4, 14)    # alte Einträge (Montag bis Mittwoch in der Elternzeit)
FORMEL = "=1+1"


def ez(von: date, bis: date) -> Abschnitt:
    """Abschnitt Elternzeit mit 0 Std."""
    return Abschnitt(von, bis, 0, "elternzeit", "")


def docx_text(daten: bytes) -> str:
    """Text des Hauptteils einer Word-Datei (word/document.xml)."""
    with zipfile.ZipFile(io.BytesIO(daten)) as z:
        return z.read("word/document.xml").decode("utf-8")


def xlsx_text(daten: bytes) -> str:
    """Alle Blätter einer Excel-Mappe als ein Text (Zellen stehen als Inline-Text darin)."""
    with zipfile.ZipFile(io.BytesIO(daten)) as z:
        return "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("xl/worksheets/"))


class Basis(unittest.TestCase):
    """Wegwerf-Datenbank mit Elternzeit März bis Mai 2027, Schalter an, Tagen im Januar und alten Urlaubstagen im April."""

    def setUp(self):
        """Legt eine Datenbank mit Elternzeit März bis Mai 2027, eingeschaltetem Schalter und den Testtagen an."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        konfig.aendern({SCHALTER: True}, "rueckwirkend")
        self.db = frisch()
        self.db.abschnitt_speichern(ez(date(2027, 3, 1), date(2027, 5, 31)))
        self.db.tag_setzen(ARBEIT_JAN, 480, 0, "", "")
        self.db.tag_setzen(URLAUB_JAN, 0, 0, "urlaub", "")
        self.db.tag_setzen(ANGESPART_JAN, 0, 0, "angespart", "")
        self.db.tag_setzen(GLEIT_JAN, 0, 0, "gleittag", "")
        self.db.tag_setzen(URLAUB_EZ, 0, 0, "urlaub", FORMEL)       # vor der Sperre gespeichert: steht noch da, zählt nicht
        self.db.tag_setzen(GLEIT_EZ, 0, 0, "gleittag", "")
        self.db.tag_setzen(ANGESPART_EZ, 0, 0, "angespart", "")


class Kern(Basis):
    """Die Zahlen der App, gegen die jeder Export geprüft wird."""

    def test_anspruch_gekuerzt(self):
        u = bericht.urlaub_stand(self.db, 2027)
        self.assertEqual(u["anspruch"], GEKUERZT_3_MONATE)
        self.assertEqual(u["erholung"], ERHOLUNG_AB_WERK)
        self.assertEqual(u["elternzeit_kuerzung"], ERHOLUNG_AB_WERK - GEKUERZT_3_MONATE)

    def test_alte_tage_in_der_elternzeit_zaehlen_nicht(self):
        u = bericht.urlaub_stand(self.db, 2027)
        self.assertEqual((u["genommen"], u["gleittage"]), (1, 1))
        self.assertEqual(u["rest"], GEKUERZT_3_MONATE - 1)

    def test_teilmonat_kuerzt_nicht(self):
        """Beginn am 15.03.: nur April und Mai sind volle Monate, 30 × 10/12 = 25."""
        db = frisch()
        db.abschnitt_speichern(ez(date(2027, 3, 15), date(2027, 5, 31)))
        self.assertEqual(bericht.urlaub_stand(db, 2027)["anspruch"], 25)

    def test_jahreswechsel_und_schaltjahr(self):
        """01.12.2027 bis 29.02.2028: 2027 ein Monat (27,5 → 28), 2028 Januar und Februar mit 29 Tagen (25)."""
        db = frisch()
        db.abschnitt_speichern(ez(date(2027, 12, 1), date(2028, 2, 29)))
        self.assertEqual((bericht.urlaub_stand(db, 2027)["anspruch"], bericht.urlaub_stand(db, 2028)["anspruch"]), (28, 25))

    def test_schaltjahr_ende_28_februar_ist_kein_voller_monat(self):
        db = frisch()
        db.abschnitt_speichern(ez(date(2027, 12, 1), date(2028, 2, 28)))
        self.assertEqual(bericht.urlaub_stand(db, 2028)["anspruch"], 28)

    def test_schalter_aus_kuerzt_nicht(self):
        konfig.zuruecksetzen()
        self.assertEqual(bericht.urlaub_stand(self.db, 2027)["anspruch"], ERHOLUNG_AB_WERK)

    def test_anspar_grenze_mit_gekuerztem_anspruch(self):
        """Beamte Bayern: Der Urlaubstag im Januar verbraucht zuerst den Übertrag aus 2026, der Rest 2027 (gekürzt 23) geht ganz ins
        Jahr 2028; angespart wird höchstens die Hälfte des gekürzten Erholungsurlaubs, ganzzahlig abgerundet (23 / 2 → 11), nicht 15 wie ungekürzt."""
        konfig.aendern({"dienstverhaeltnis": ur.DIENST_BEAMTE_BY}, "rueckwirkend")
        self.db.tag_setzen(date(2026, 1, 5), 480, 0, "", "")          # Beginn der Erfassung vor 2027, damit ein Übertrag entsteht
        self.assertEqual(bericht.urlaub_stand(self.db, 2028)["uebertrag"], GEKUERZT_3_MONATE)
        self.assertEqual(bericht.frist_stand(self.db, 2028)["angespart"], 11)

    def test_anspar_grenze_ungekuerzt_bei_elternzeit_nur_im_fristjahr(self):
        """Gegenfall (Entscheidung des Entwicklers: Grenze aus dem gekürzten Vorjahresanspruch): Die Elternzeit liegt nur im Fristjahr 2027,
        das Vorjahr 2026 ist ungekürzt. Übertrag 30, im Januar 1 Tag genommen, offen 29; angespart die Hälfte von 30 = 15, nicht 11 wie gekürzt."""
        konfig.aendern({"dienstverhaeltnis": ur.DIENST_BEAMTE_BY}, "rueckwirkend")
        self.db.tag_setzen(date(2026, 1, 5), 480, 0, "", "")
        self.assertEqual(bericht.frist_stand(self.db, 2027)["angespart"], ur.ANSPAR_MAX)

    def test_hilfe_nennt_den_gekuerzten_anspruch(self):
        """Die Hilfe sagt die Entscheidung genau so (Abschnitt elternzeit_kuerzen)."""
        from tests.webtext import lesen
        self.assertIn("die Grenze fürs Ansparen rechnet mit dem gekürzten Erholungsurlaub", lesen("seiten/hilfe.js"))


class Monatsnachweis(Basis):
    """Monatsnachweis (Vorschau, PDF, Word): Summen wie bericht.monat, Angesparter Urlaub getrennt."""

    def test_alte_tage_in_der_elternzeit_zaehlen_nicht(self):
        s = dokument.nachweis_daten(self.db, 2027, 4)["summe"]
        m = bericht.monat(self.db, 2027, 4)["summe"]
        self.assertEqual((s["urlaub"], s["angespart"], s["gleittage"]), (m["urlaub"], m["angespart"], m["gleittage"]))
        self.assertEqual((s["urlaub"], s["angespart"], s["gleittage"]), (0, 0, 0))

    def test_angespart_getrennt_vom_erholungsurlaub(self):
        s = dokument.nachweis_daten(self.db, 2027, 1)["summe"]
        self.assertEqual((s["urlaub"], s["angespart"], s["gleittage"]), (1, 1, 1))

    def test_word_datei_zeigt_beide_getrennt(self):
        text = docx_text(dokument.nachweis_datei(dokument.nachweis_daten(self.db, 2027, 1), "docx"))
        self.assertIn("Erholungsurlaub (Tage)", text)
        self.assertIn(dokument.NACHWEIS_ANGESPART, text)

    def test_word_datei_april_ohne_urlaubssumme(self):
        text = docx_text(dokument.nachweis_datei(dokument.nachweis_daten(self.db, 2027, 4), "docx"))
        self.assertNotIn("Erholungsurlaub (Tage)", text)
        self.assertNotIn(dokument.NACHWEIS_ANGESPART, text)

    def test_pdf_entsteht(self):
        self.assertTrue(dokument.nachweis_datei(dokument.nachweis_daten(self.db, 2027, 4), "pdf").startswith(b"%PDF"))


class HinweisAlteTage(Basis):
    """Alte Urlaubstage in der Elternzeit bleiben in Nachweis und Monatsbericht stehen, aber mit dem Hinweis wie auf den Seiten Tag und Monat."""

    def test_nachweis_anmerkung(self):
        tage = dokument.nachweis_daten(self.db, 2027, 4)["tage"]
        self.assertIn(dokument.HINWEIS_ZAEHLT_NICHT.format("Elternzeit (0 Std.)"), tage[URLAUB_EZ.day - 1]["anmerkung"])
        self.assertNotIn(dokument.HINWEIS_ZAEHLT_NICHT.format("Elternzeit (0 Std.)"), tage[URLAUB_EZ.day - 2]["anmerkung"])

    def test_monat_hinweis(self):
        zeilen = dokument.monat_dokument(self.db, 2027, 4)[3][2]
        self.assertIn(dokument.HINWEIS_ZAEHLT_NICHT.format("Elternzeit (0 Std.)"), zeilen[GLEIT_EZ.day - 1][-1])

    def test_kein_werktag(self):
        self.db.tag_setzen(date(2027, 1, 16), 0, 0, "urlaub", "")       # Samstag, vor der Sperre gespeichert
        self.assertIn(dokument.HINWEIS_KEIN_WERKTAG, dokument.nachweis_daten(self.db, 2027, 1)["tage"][15]["anmerkung"])


class MonatJahrSteuer(Basis):
    """Monat (PDF, Excel, CSV), Jahresrückblick (PDF) und Homeoffice-Übersicht (PDF, Excel): Zahlen aus summe wie die App (Schutztests)."""

    def kennzahlen(self, bloecke) -> dict:
        """Kennzahl-Tabelle (zweiter Block nach Titel und Datum) als {Name: Wert}."""
        return dict(bloecke[2][2])

    def test_monat_april_ohne_urlaub(self):
        k = self.kennzahlen(dokument.monat_dokument(self.db, 2027, 4))
        self.assertNotIn("Erholungsurlaub", k)
        self.assertNotIn("Gleittage", k)

    def test_monat_januar_wie_die_app(self):
        k = self.kennzahlen(dokument.monat_dokument(self.db, 2027, 1))
        self.assertEqual((k["Erholungsurlaub"], k["Gleittage"]), ("1", "1"))

    def test_monat_excel(self):
        text = xlsx_text(dokument.monat_xlsx(self.db, 2027, 4))
        self.assertNotIn("<f>", text)                               # nie eine Formel, auch nicht aus der Notiz „=1+1“

    def test_monat_csv_entschaerft_formel(self):
        md = bericht.monat(self.db, 2027, 4)
        csv = exportformat.tage_csv_monat(exportformat.monat_zeilen(md)).decode("utf-8-sig")
        self.assertIn("'" + FORMEL, csv)
        self.assertNotIn(";" + FORMEL, csv)

    def test_alle_tage_csv_entschaerft_formel(self):
        csv = exportformat.tage_csv(exportformat.alle_tage(self.db)).decode("utf-8-sig")
        self.assertIn("'" + FORMEL, csv)

    def test_jahr_summe_wie_seite_urlaub(self):
        bl = dokument.jahr_dokument(self.db, 2027, heute=date(2027, 12, 31))
        kopf, zeilen = bl[3][1], bl[3][2]
        summe = dict(zip(kopf, zeilen[-1]))
        self.assertEqual(summe["Erholungsurlaub"], str(bericht.urlaub_stand(self.db, 2027)["genommen"]))
        self.assertEqual(dict(zip(kopf, zeilen[3]))["Erholungsurlaub"], "0")   # April: alte Tage zählen nicht
        self.assertTrue(dokument.jahr_pdf(self.db, 2027, heute=date(2027, 12, 31)).startswith(b"%PDF"))

    def test_steuer_getrennt_und_ohne_alte_tage(self):
        s = bericht.steuer(self.db, 2027)
        zeilen = dict((t, w) for t, w in bericht.uebersicht_zeilen(s))
        self.assertEqual((zeilen["Erholungsurlaub (Tage)"], zeilen["Angesparter Urlaub (Tage)"], zeilen["Gleittage"]), (1, 1, 1))
        text = xlsx_text(dokument.steuer_xlsx(s))
        self.assertIn("Angesparter Urlaub (Tage)", text)
        self.assertTrue(dokument.steuer_pdf(s).startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
