# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit der Exporte (aus tests/test_sicherheit.py geteilt, 16.12.2026): Formeln, Steuer-, Bidi- und Nicht-Zeichen, Monatsnachweis, Übersicht, PDF, Export als JSON."""
import http.client
import json
import os
import tempfile
import time
import re
import sqlite3
import unittest
import unittest.mock
from datetime import date
from daten import sync
from daten import db as dbmod
from ausgabe import dokument
from ausgabe import export
from kern import regeln
from unittest import mock
import io
import xml.etree.ElementTree as ET
import zipfile
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
from test_sicherheit import MitDienstK3  # noqa: E402  (Grundlagen und gemeinsame Werte, ohne eigene Tests)
from tests import vorlage  # noqa: E402
from daten import konfig  # noqa: E402


class Export(unittest.TestCase):
    """Prüft, dass der CSV-Export keine Formeln durchlässt."""
    def test_csv_keine_formeln(self):
        zeilen = [{"datum": "2027-01-04", "art": "", "ho": "08:00", "dienststelle": "", "ho_minuten": 480, "dienststelle_minuten": 0,
                   "notiz": "=HYPERLINK(\"http://x\")", "attest": "", "konto": 0}]
        text = export.tage_csv(zeilen).decode("utf-8")
        self.assertIn("'=HYPERLINK", text)
        self.assertNotIn(";=HYPERLINK", text)

    def test_csv_alle_tage_mit_hinweis_keine_formeln(self):
        """Debugging 16.12.2026: Die CSV aller Tage trägt jetzt auch „Zeitumstellung“ in der Spalte hinweis; die Notiz bleibt gegen Formeln geschützt."""
        zeilen = [{"datum": "2027-10-31", "art": "", "ho": "08:00", "dienststelle": "", "ho_minuten": 480, "dienststelle_minuten": 0,
                   "notiz": "@SUMME(1)", "attest": "", "konto": 0}]
        text = export.tage_csv(export.mit_hinweisen(zeilen, {"2027-10-31": "Zeitumstellung"})).decode("utf-8")
        self.assertIn("Zeitumstellung", text)
        self.assertIn("'@SUMME", text)
        self.assertNotIn(";@SUMME", text)


class PdfEingebaut(unittest.TestCase):
    """PDF-Export ohne PDF-Dienst: die App baut das PDF selbst, auf jeder Plattform."""

    @classmethod
    def setUpClass(cls):
        """Legt eine Datenbank mit Februar 2027 an, Notizen mit Sonderzeichen und langem Text."""
        from kern import bericht
        cls.bericht = bericht
        cls.db = vorlage.frisch()
        for tag in range(1, 29):
            cls.db.tag_setzen(date(2027, 2, tag), 480 if tag % 2 else 0, 0 if tag % 2 else 465, "", "Äöü ß „Test“ – € 😀 " + "lang " * 30)

    def seiten(self, roh):
        """Prüft Anfang und Ende des PDF und liefert die Zahl der Seiten."""
        self.assertTrue(roh.startswith(b"%PDF-1.4"), roh[:20])
        self.assertTrue(roh.rstrip().endswith(b"%%EOF"))
        return roh.count(b"/Type /Page ")

    def test_jeder_monat_eine_seite(self):
        for p in ("", "android"):
            os.environ["HO_PLATTFORM"] = p
            try:
                for m in range(1, 13):
                    self.assertEqual(self.seiten(dokument.monat_pdf(self.db, 2027, m)), 1, m)
                self.assertGreaterEqual(self.seiten(dokument.steuer_pdf(self.bericht.steuer(self.db, 2027))), 1)
            finally:
                os.environ.pop("HO_PLATTFORM", None)

    def test_riesige_anmerkung_bremst_das_pdf_nicht(self):
        """17.11.2026: Eine wiederhergestellte Sicherung darf beliebig lange Anmerkungen tragen. Das Kürzen lief Zeichen für Zeichen (100 000 Zeichen: Minuten)."""
        import time
        from ausgabe import pdf
        start = time.monotonic()
        gekuerzt = pdf._kuerzen("n" * 200000, 100, 9)
        roh = pdf.aus_bloecken([("t", ["Tag", "Hinweis"], [[f"{i}.", "wort " * 40000] for i in range(20)]), ("p", "x" * 200000)])
        # 15 s statt 5: unter Last im Vollauf 5,26 s gemessen (24.11.2026); das alte Kürzen brauchte Minuten, die Grenze bleibt scharf
        self.assertLess(time.monotonic() - start, 15)
        self.assertTrue(gekuerzt.endswith("…") and len(gekuerzt) < 60)
        self.assertEqual(pdf._kuerzen("kurz", 100, 9), "kurz")
        self.assertTrue(roh.startswith(b"%PDF"))

    def test_gueltiger_aufbau(self):
        import re
        import zlib
        from ausgabe import pdf
        roh = pdf.aus_bloecken([("h", "Titel (mit) \\ Klammern"), ("p", "Unterzeile"), ("h", "Abschnitt"), ("p", "Text " * 400),
                                ("t", ["Kennzahl", "Wert"], [["A", "1"], ["B", "2"]]), ("t", ["Tag", "Std", "Hinweis"], [[f"{i}. Mo", "8:00", "x" * 300] for i in range(200)]),
                                ("t", ["Leer"], [])])
        self.assertGreater(self.seiten(roh), 3)                                                # lange Tabellen brechen um
        start = int(roh.rsplit(b"startxref", 1)[1].split()[0])
        self.assertTrue(roh[start:].startswith(b"xref"))
        for ort in re.findall(rb"(\d{10}) 00000 n", roh[start:]):                               # jede Adresse der Tabelle zeigt auf ein Objekt
            self.assertRegex(roh[int(ort):int(ort) + 12], rb"^\d+ 0 obj")
        for strom in re.findall(rb"stream\n(.*?)\nendstream", roh, re.S):
            zlib.decompress(strom)
        self.assertIn(f"Seite 1 von {self.seiten(roh)}".encode(), zlib.decompress(re.findall(rb"stream\n(.*?)\nendstream", roh, re.S)[0]))


class NichtZeichenInNotizen(unittest.TestCase):
    """SecOps 18.11.2026: U+FFFE/U+FFFF in einer Notiz machten XML- und Word-Exporte ungültig (auch über die Synchronisierung einschleusbar)."""

    def test_nicht_zeichen_werden_wie_steuerzeichen_bereinigt(self):
        from kern import regeln
        self.assertEqual(regeln.notiz_bereinigen("a\ufffeb\uffffc"), "a b c")


ZEILEN_UND_C1 = ("A\u2028B", "A\u2029B", "A\x85B", "A\x80B", "A\x9fB", "A\u061cB", "A\u202eB", "A\u2066B", "A\u2069B")


class ZeilentrennerUndC1(unittest.TestCase):
    """H\u00e4rtung R2 14.12.2026: Zeilentrenner U+2028/U+2029, C1-Steuerzeichen (U+0080\u2013U+009F, darunter U+0085) und U+061C kamen in Notizen,
    Feiertagsnamen und Nachweis-Kopf durch und brechen dort Zeilen um oder drehen die Leserichtung."""

    def test_notiz_wird_bereinigt(self):
        from kern import regeln
        self.assertEqual([regeln.notiz_bereinigen(t) for t in ZEILEN_UND_C1], ["A B"] * len(ZEILEN_UND_C1))

    def test_normale_zeichen_bleiben(self):
        from kern import regeln
        self.assertEqual(regeln.notiz_bereinigen("B\u00fcro\xa0\u00e4\u00f6\u00fc\u00df"), "B\u00fcro\xa0\u00e4\u00f6\u00fc\u00df")

    def test_feiertagsname_wird_abgelehnt(self):
        from daten import konfig
        for t in ZEILEN_UND_C1:
            with self.subTest(name=t), self.assertRaises(konfig.KonfigFehler):
                konfig.pruefen({"feiertage_eigen": [["12-30", t]]})

    def test_gespeicherter_feiertagsname_bleibt_lesbar(self):
        # alte Regeln mit so einem Namen: Name bereinigen statt alle eigenen Feiertage verwerfen
        from daten import konfig
        self.assertEqual(konfig._gespeicherte_werte({"feiertage_eigen": [["12-30", "A\x85B"]]}), {"feiertage_eigen": [["12-30", "A B"]]})

    def test_nachweis_kopf_wird_abgelehnt(self):
        self.assertFalse(dbmod.meta_eintrag_gueltig("nachweis_name", "A\u2028B"))

    @staticmethod
    def _sicherung_mit_alten_werten() -> str:
        """Sicherung mit Nachweis-Kopf 'A<U+2028>B' und freiem Tag 'A<U+0085>B', roh geschrieben wie von einem Stand vor der H\u00e4rtung. R\u00fcckgabe: Pfad."""
        import sqlite3
        from tests.vorlage import frisch
        alt = frisch()
        alt.tag_setzen(date(2027, 4, 1), ho=480, dst=0, art="", notiz="")
        con = sqlite3.connect(alt.pfad)
        con.execute("INSERT OR REPLACE INTO meta (k,v) VALUES ('nachweis_name', 'A\u2028B')")
        con.execute("INSERT OR REPLACE INTO jahr (jahr, anspruch, eigene_frei) VALUES (2027, 30, ?)", ('[{"datum": "2027-12-30", "name": "A\x85B"}]',))
        con.commit()
        con.close()
        pfad = os.path.join(tempfile.mkdtemp(), "alt.db")
        with open(pfad, "wb") as f:
            f.write(alt.sicherung_bytes())
        return pfad

    def test_alte_sicherung_wird_bereinigt_wiederhergestellt(self):
        # Fund Nachbesser-Runde 1: Vorher brach das ganze Wiederherstellen ab (\u201eung\u00fcltige Einstellung\u201c bzw. \u201eung\u00fcltiges Urlaubsjahr\u201c)
        from tests.vorlage import frisch
        db = frisch()
        db.wiederherstellen(self._sicherung_mit_alten_werten(), os.path.join(tempfile.mkdtemp(), "sicherung"))
        self.assertEqual(db.meta_lesen("nachweis_name", ""), "A B")
        self.assertEqual([x["name"] for x in db._jahr_lesen(2027)["frei"]], ["A B"])

    def test_start_bereinigt_nach_sicherung(self):
        # Bestand aus einem Stand vor der Härtung: beim Start erst eine Kopie in „sicherung“, dann bereinigt und für die anderen Geräte vermerkt
        from tests.vorlage import frisch
        pfad = os.path.join(tempfile.mkdtemp(), "t.db")
        with open(self._sicherung_mit_alten_werten(), "rb") as q, open(pfad, "wb") as z:
            z.write(q.read())
        db = frisch(pfad)
        self.assertEqual(db.meta_lesen("nachweis_name", ""), "A B")
        self.assertEqual([x["name"] for x in db._jahr_lesen(2027)["frei"]], ["A B"])
        self.assertTrue(any(n.startswith("vor-umstellung-") for n in os.listdir(os.path.join(os.path.dirname(pfad), "sicherung"))))
        self.assertIn(("meta", "nachweis_name"), db.saetze())
        self.assertIn(("jahr", "2027"), db.saetze())

    def test_sync_bereinigt_statt_abzulehnen(self):
        from daten import sync
        self.assertEqual(sync._wert_meta("nachweis_name", {"v": "A\u2028B"}), {"v": "A B"})
        jahr = sync._wert_jahr("2027", {"anspruch": 30, "eigene_frei": [{"datum": "2027-12-30", "name": "A\x85B"}], "uebertrag": None})
        self.assertEqual(jahr["eigene_frei"], [{"datum": "2027-12-30", "name": "A B"}])


FORMEL = '=HYPERLINK("http://x")'
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FORMEL_ANFANG = ("=", "+", "-", "@")
STEUER = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
BIDI = "\u202e"                                              # kehrt die Schreibrichtung um: „exe.txt“ sähe aus wie „txt.exe“
BIDI_ALLE = "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"   # Richtungszeichen, Einbettungen und Isolierungen


class NachweisKopfSchutz(MitDienstK3):
    """PUT /api/nachweiskopf nur mit JSON-Kopf und von der eigenen Seite; Werte bereinigt."""

    def test_ohne_json_kopf_abgelehnt(self):
        s, _, _ = self.roh("PUT", "/api/nachweiskopf", {"name": "x"}, {"Content-Type": "text/plain"})
        self.assertEqual(s, 415)
        self.assertEqual(self.db.nachweis_kopf()["name"], "")

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
                     {"Content-Type": "application/json", "Origin": "https://fremd.example"}):
            s, _, _ = self.roh("PUT", "/api/nachweiskopf", {"name": "x"}, kopf)
            self.assertEqual(s, 403, kopf)
        self.assertEqual(self.db.nachweis_kopf()["name"], "")

    def test_steuerzeichen_werden_leerzeichen(self):
        s, d = self.js("PUT", "/api/nachweiskopf", {"name": "Erika\x07Muster\n", "arbeitgeber": " "})
        self.assertEqual(s, 200)
        self.assertEqual((d["name"], d["arbeitgeber"]), ("Erika Muster", ""))

    def test_put_entfernt_unsichtbare_trennzeichen(self):
        """Eingefügter Text mit weichem Trennzeichen und Nullbreite-Zeichen wird angenommen und still bereinigt (nicht abgelehnt)."""
        s, d = self.js("PUT", "/api/nachweiskopf", {"arbeitgeber": "Lan\u00addes\u200bamt\ufeff"})
        self.assertEqual((s, d["arbeitgeber"]), (200, "Landesamt"))

    def test_fremder_meta_wert_abgelehnt(self):
        self.assertFalse(dbmod.meta_eintrag_gueltig("nachweis_name", "a\x07b"))
        self.assertFalse(dbmod.meta_eintrag_gueltig("nachweis_name", "x" * 81))
        self.assertTrue(dbmod.meta_eintrag_gueltig("nachweis_name", "Erika Muster"))


class NachweisDateiSchutz(MitDienstK3):
    """Formeln bleiben Text, keine Felder in Word, Dateiname nur ASCII, keine Kranktag-Notiz."""

    def setUp(self):
        """Kopf mit Formel, Notizen mit Formelzeichen, ein Kranktag mit Notiz."""
        super().setUp()
        self.db.nachweis_kopf_setzen({"name": FORMEL, "arbeitgeber": "@SUM(1)"})
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", "+1+1")
        self.db.tag_setzen(date(2026, 11, 3), 0, 0, "krank", "Grippe")

    def word(self, pfad) -> str:
        """word/document.xml der Datei unter „pfad“ als Text."""
        s, _, b = self.roh("GET", pfad)
        self.assertEqual(s, 200)
        return zipfile.ZipFile(io.BytesIO(b)).read("word/document.xml").decode("utf-8")

    def test_formel_bleibt_text(self):
        for pfad in ("/api/monatsnachweis/2026/11.docx", "/api/monatsnachweis/2026/11/mit-zeiten.docx"):
            xml = self.word(pfad)
            texte = [t.text for t in ET.fromstring(xml).iter(WORD + "t")]
            self.assertIn(FORMEL, texte)
            self.assertIn("@SUM(1)", texte)
            self.assertNotIn("fldSimple", xml)
            self.assertNotIn("instrText", xml)
            self.assertNotIn("Grippe", xml)

    def test_pdf_ohne_steuerzeichen_und_ohne_kranknotiz(self):
        s, _, b = self.roh("GET", "/api/monatsnachweis/2026/11.pdf")
        self.assertEqual(s, 200)
        self.assertNotIn(b"Grippe", b)

    def test_dateiname_nur_ascii(self):
        for pfad in ("/api/monatsnachweis/2026/11.pdf", "/api/monatsnachweis/2026/11/mit-zeiten.docx"):
            _, h, _ = self.roh("GET", pfad)
            self.assertTrue(h["Content-Disposition"].isascii())
            self.assertNotIn(FORMEL, h["Content-Disposition"])

    def test_json_ohne_steuerzeichen(self):
        self.db.meta_setzen("nachweis_personalnummer", "1\x072")            # Wert aus einem älteren Stand, am Prüfen vorbei
        s, _, b = self.roh("GET", "/api/monatsnachweis/2026/11")
        self.assertEqual(s, 200)
        self.assertNotIn("\x07", json.loads(b)["kopf"]["personalnummer"])


class NachweisUnterschriftSchutz(MitDienstK3):
    """Unterschrift im Monatsnachweis: Abfrage-Werte nur für einen Nachweis (?name, ?datum) geprüft wie Eingaben, Texte bereinigt,
    nichts davon gespeichert; PUT /api/nachweiskopf merkt nur die Wahl, kein eigenes Datum."""
    PFAD = "/api/monatsnachweis/2026/11"

    def unterschrift(self, abfrage: str) -> dict:
        """Unterschrift-Angaben der Vorschau mit dieser Abfrage (Status 200 erwartet)."""
        s, _, b = self.roh("GET", f"{self.PFAD}?{abfrage}")
        self.assertEqual(s, 200, b)
        return json.loads(b)["unterschrift"]

    def test_ungueltige_abfrage_abgelehnt(self):
        for abfrage in ("datum=2031-02-30", "datum=1969-12-31", "datum=2201-01-01", "datum=morgen", "datum=29.01.2027", "datum=a&datum=b", "zweite=2", "zweite=ja", "ort=" + "x" * 81, "vorgesetzt=" + "%C3%84" * 81,
                        "name=" + "x" * 81, "name=a&name=b", "name=" + "%C3%84" * 81):
            for endung in ("", ".pdf", ".docx", "/mit-zeiten.pdf"):
                with self.subTest(abfrage=abfrage, endung=endung):
                    s, _, b = self.roh("GET", f"{self.PFAD}{endung}?{abfrage}")
                    self.assertEqual(s, 400)
                    self.assertNotIn(b"Traceback", b)

    def test_texte_bereinigt(self):
        self.db.meta_setzen("nachweis_ort", "Muster\nstadt")                         # Werte aus einem älteren Stand, am Prüfen vorbei
        self.db.meta_setzen("nachweis_zweite", "1")
        self.db.meta_setzen("nachweis_vorgesetzt", "\x1b[Anna")
        u = self.unterschrift("name=Eri%07ka%E2%80%AE&datum=2027-02-01")
        self.assertEqual(u, {"ort_datum": "Muster stadt, 01.02.2027", "name": "ERI KA", "zweite": True, "vorgesetzt": "[ANNA"})
        u = self.unterschrift("ort=Neu%0Aort&zweite=1&vorgesetzt=%E2%80%AEB&datum=heute")              # Abfrage vor den gemerkten Angaben (Klick während des Speicherns)
        self.assertEqual(u, {"ort_datum": f"Neu ort, {date.today().strftime('%d.%m.%Y')}", "name": "", "zweite": True, "vorgesetzt": "B"})
        self.assertEqual(self.unterschrift("zweite=")["zweite"], False)

    def test_abfrage_wird_nicht_gespeichert(self):
        self.db.nachweis_kopf_setzen({"name": "Erika Muster", "ort": "Musterstadt", "datum": "heute"})
        u = self.unterschrift("name=Erika%20M.&datum=2027-02-01")
        self.assertEqual((u["name"], u["ort_datum"]), ("ERIKA M.", "Musterstadt, 01.02.2027"))
        self.assertEqual((self.db.nachweis_kopf()["name"], self.db.nachweis_kopf()["datum"]), ("Erika Muster", "heute"))
        self.assertEqual(self.unterschrift("")["name"], "ERIKA MUSTER")                  # ohne Abfrage: die gemerkten Angaben

    def test_put_nur_bekannte_wahl(self):
        for werte in ({"datum": "2027-02-01"}, {"datum": "morgen"}, {"zweite": "ja"}, {"ort": "x" * 81}, {"vorgesetzt": ["x"]}):
            with self.subTest(werte=werte):
                self.assertEqual(self.js("PUT", "/api/nachweiskopf", werte)[0], 400)
        self.assertEqual(self.db.nachweis_kopf()["datum"], "")
        s, d = self.js("PUT", "/api/nachweiskopf", {"ort": f"Muster{BIDI}stadt\x07", "datum": "letzter", "zweite": "1"})
        self.assertEqual((s, d["ort"], d["datum"], d["zweite"]), (200, "Muster stadt", "letzter", "1"))     # Bidi- und Steuerzeichen werden Leerzeichen

    def test_fremder_meta_wert_abgelehnt(self):
        for k in ("nachweis_ort", "nachweis_vorgesetzt"):
            self.assertFalse(dbmod.meta_eintrag_gueltig(k, "a\x07b"))
            self.assertFalse(dbmod.meta_eintrag_gueltig(k, "x" * 81))
            self.assertTrue(dbmod.meta_eintrag_gueltig(k, "Musterstadt"))

    def test_formel_bleibt_text_in_word(self):
        self.db.nachweis_kopf_setzen({"ort": "=1+1", "zweite": "1", "vorgesetzt": "@SUM(1)"})
        s, _, b = self.roh("GET", f"{self.PFAD}.docx?name=%2B1%2B1&datum=heute")
        self.assertEqual(s, 200)
        xml = zipfile.ZipFile(io.BytesIO(b)).read("word/document.xml").decode("utf-8")
        texte = [t.text for t in ET.fromstring(xml).iter(WORD + "t")]
        self.assertIn(f"=1+1, {date.today().strftime('%d.%m.%Y')}", texte)
        self.assertIn("@SUM(1)", texte)
        self.assertIn("+1+1", texte)
        self.assertNotIn("fldSimple", xml)

    def test_demo_personendaten_nur_in_der_demo(self):
        """Die erfundenen Personendaten der Demo (Max Mustermann, Musterstadt) stehen nur in der Demo-Datenbank: nicht in der echten, nicht in ihrem Sync-Stand.
        Mit Modul Monatsnachweis (ab Werk nur bei „Nur Büro“ an): Nur dann füllt die Demo den Kopf."""
        from daten import konfig
        konfig.aendern({"module_aus": []}, "rueckwirkend")
        self.addCleanup(konfig.zuruecksetzen)
        s, _, b = self.roh("GET", f"{self.PFAD}?datum=2027-02-01", kopf={"Cookie": "ho_demo=1"})
        self.assertEqual(s, 200)
        d = json.loads(b)
        self.assertEqual((d["kopf"]["name"], d["unterschrift"]["name"], d["unterschrift"]["ort_datum"]), ("Max Mustermann", "MAX MUSTERMANN", "Musterstadt, 01.02.2027"))
        self.assertTrue(all(v == "" for v in self.db.nachweis_kopf().values()))
        self.assertNotIn(b"Muster", sync.paket(self.db))
        self.assertEqual(self.unterschrift("")["name"], "")                              # ohne Demo: die echten (leeren) Angaben


def export_text(roh: bytes) -> str:
    """Text einer Exportdatei: Excel (Zip) mit allen Teilen der Mappe, sonst UTF-8."""
    if roh.startswith(b"PK"):
        mappe = zipfile.ZipFile(io.BytesIO(roh))
        return "".join(mappe.read(n).decode("utf-8") for n in mappe.namelist())
    return roh.decode("utf-8")


class UebersichtSchutz(MitDienstK3):
    """Homeoffice-Übersicht als XLSX mit Startwerten und den neuen Arten: keine Formel, keine Steuerzeichen (R8, A8). Die CSV der Übersicht entfällt seit 25.11.2026."""

    def setUp(self):
        """Startwerte ab 10.11.2026, danach Sonderurlaub, Kind krank, Krank und Elternzeit."""
        super().setUp()
        self.db.startwerte_setzen({"ab": "2026-11-10", "ho_min": 6000, "dst_min": 3000, "urlaub": 5, "gleittage": 1, "krank": 2, "kind_krank": 1,
                                   "gleitzeit_min": -90, "freizeit_min": 0}, sichern=False)
        for tag, art in ((11, "sonderurlaub_tag"), (12, "kind_krank"), (13, "krank"), (16, "krank"), (17, "elternzeit")):
            self.db.tag_setzen(date(2026, 11, tag), 0, 0, art, "=1+1")

    def zellen_xlsx(self) -> list:
        """Alle Texte der Übersicht als XLSX (gemeinsame Texte und eingebettete Texte aller Blätter)."""
        s, _, b = self.roh("GET", "/api/steuer/2026.xlsx")
        self.assertEqual(s, 200)
        mappe = zipfile.ZipFile(io.BytesIO(b))
        texte = []
        for name in mappe.namelist():
            if name.endswith(".xml") and ("sharedStrings" in name or "/worksheets/" in name):
                xml = mappe.read(name).decode("utf-8")
                self.assertNotIn("<f>", xml)                                 # keine Formel-Zelle
                self.assertNotIn("<f ", xml)
                texte += [t.text or "" for t in ET.fromstring(xml).iter() if t.tag.endswith("}t")]
        return texte

    def test_xlsx_ohne_formel_und_steuerzeichen(self):
        zellen = self.zellen_xlsx()
        self.assertTrue(any("Sonderurlaub" in z for z in zellen))
        for z in zellen:
            self.assertFalse(z.startswith(FORMEL_ANFANG), z)
            self.assertIsNone(STEUER.search(z), z)


class BidiZeichen(MitDienstK3):
    """Bidi-Zeichen gehören zu den Steuerzeichen (2.5-k3, Schnittstellen): Sie dürfen in keinem Export landen."""

    def test_notiz_ohne_bidi_in_monatsexport(self):
        """Jedes Bidi-Zeichen in der Notiz fällt schon bei der Eingabe weg und steht in keinem Export."""
        self.js("PUT", "/api/tag", {"datum": "2026-11-02", "ho": "8:00", "notiz": f"abc{BIDI_ALLE}def"})
        for endung in (".csv", ".xlsx"):
            text = export_text(self.roh("GET", f"/api/monat/2026/11{endung}")[2])
            for zeichen in BIDI_ALLE:
                self.assertNotIn(zeichen, text, (endung, hex(ord(zeichen))))

    def test_nachweiskopf_ohne_bidi(self):
        """Name und Arbeitgeber im Kopf des Monatsnachweises: Bidi-Zeichen fallen beim Speichern weg."""
        self.js("PUT", "/api/nachweiskopf", {"name": f"Erika{BIDI}Muster", "arbeitgeber": f"Amt{BIDI_ALLE}"})
        kopf = self.db.nachweis_kopf()
        for zeichen in BIDI_ALLE:
            self.assertNotIn(zeichen, kopf["name"] + kopf["arbeitgeber"], hex(ord(zeichen)))


class ExportOhneSteuerzeichen(MitDienstK3):
    """Steuer-, Bidi- und Formelzeichen, die an der Eingabe vorbei in die Datenbank kamen (Synchronisierung, alte Sicherung), landen in keinem Export."""
    BOESE = f"=1+1{BIDI_ALLE}\x07\x1b"

    def setUp(self):
        """Ein Tag mit böser Notiz, direkt in die Datenbank geschrieben."""
        super().setUp()
        self.db.tag_setzen(date(2026, 11, 2), 480, 0, "", self.BOESE)

    def pruefe(self, text: str, wo: str):
        """Kein Bidi-, kein Steuerzeichen im Text."""
        for zeichen in BIDI_ALLE + "\x07\x1b":
            self.assertNotIn(zeichen, text, (wo, hex(ord(zeichen))))

    def test_alle_tage(self):
        for endung in (".csv", ".json"):
            self.pruefe(export_text(self.roh("GET", f"/api/export{endung}")[2]), endung)

    def test_monat(self):
        for endung in (".csv", ".xlsx"):
            self.pruefe(export_text(self.roh("GET", f"/api/monat/2026/11{endung}")[2]), endung)

    def test_csv_ohne_formel(self):
        for pfad in ("/api/export.csv", "/api/monat/2026/11.csv"):
            text = self.roh("GET", pfad)[2].decode("utf-8-sig")
            for zelle in (z for zeile in text.splitlines() for z in zeile.split(";")):
                self.assertFalse(zelle.strip('"').startswith(FORMEL_ANFANG), (pfad, zelle))


class ExportJsonGemerkt(unittest.TestCase):
    """GET /api/export.json (Seite Export, 30.11.2026): Mit 10 Jahren brauchte die Antwort rund 0,8 s, weil sie je Tag die Kappzeit neu rechnet. Sie wird wie
    die anderen Lese-Antworten je Datenstand gemerkt; nach einem Schreibzugriff ist sie neu, Demo und echte Daten bleiben getrennt, das Format bleibt."""

    def setUp(self):
        """Startet einen Server als Fassung „server“ im Hintergrund."""
        vorlage.server_als_plattform_starten(self)

    def tearDown(self):
        """Hält den Server an, schließt ihn und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def _anfrage(self, methode, pfad, koerper=None, kopf=None):
        """-> (Status, Text) einer Anfrage an den Wegwerf-Server; Schreibzugriffe mit JSON-Kopf und eigener Herkunft."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            k = {**({"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}"} if koerper is not None else {}), **(kopf or {})}
            c.request(methode, pfad, body=json.dumps(koerper) if koerper is not None else None, headers=k)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8")
        finally:
            c.close()

    def test_einmal_gerechnet_dann_gemerkt(self):
        with mock.patch("routen.routen_export.exportformat.alle_tage", wraps=export.alle_tage) as alle:
            a = self._anfrage("GET", "/api/export.json")
            b = self._anfrage("GET", "/api/export.json")
        self.assertEqual(a[0], 200)
        self.assertEqual(json.loads(a[1]), json.loads(b[1]))
        self.assertEqual(alle.call_count, 1)
        self.assertEqual(set(json.loads(a[1])), {"exportiert", "anzahl", "tage"})

    def test_nach_schreiben_neu(self):
        self.assertEqual(json.loads(self._anfrage("GET", "/api/export.json")[1])["anzahl"], 0)
        s, _ = self._anfrage("PUT", "/api/tag", {"datum": "2031-03-04", "ho": "7:00", "dst": "", "art": "", "notiz": ""})
        self.assertEqual(s, 200)
        neu = json.loads(self._anfrage("GET", "/api/export.json")[1])
        self.assertEqual((neu["anzahl"], neu["tage"][0]["datum"], neu["tage"][0]["ho_minuten"]), (1, "2031-03-04", 420))

    def test_demo_getrennt(self):
        self._anfrage("PUT", "/api/tag", {"datum": "2031-03-04", "ho": "7:00", "dst": "", "art": "", "notiz": ""})
        echt = self._anfrage("GET", "/api/export.json")[1]
        demo = self._anfrage("GET", "/api/export.json", kopf={"Cookie": "ho_demo=1"})[1]
        self.assertIn("2031-03-04", echt)
        self.assertNotIn("2031-03-04", demo)


if __name__ == "__main__":
    unittest.main()
