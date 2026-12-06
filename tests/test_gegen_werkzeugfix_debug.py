# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Debugging 29.11.2026, Team werkzeugfix): unabhängig vom Team geschrieben, nur gegen das Verhalten.
Sperrliste und Office/PDF-Prüfung der Weitergabe (Grenzen, Umgehungen), Testläufer mit Übersprüngen (Gate-Text bleibt),
Werte-Vergleich bis 2028 und darüber hinaus (Schaltjahr, Jahreswechsel), Ausnahme der Monatsbalken, Export-Bild ohne Kalender-Monat.
Verbotene Beispielwerte sind zusammengesetzt: Diese Datei geht mit in die Weitergabe, deren Prüfung jede solche Zeile meldet."""
import contextlib
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from datetime import date
from unittest import mock

try:
    from werkzeuge.bauen import weitergabe_bauen                      # fehlt in der Weitergabe-Kopie selbst
except ImportError:
    weitergabe_bauen = None

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEIMNETZ = "192." + "168.7.9"
NUR_HAUPT = unittest.skipIf(weitergabe_bauen is None, "nur im Haupt-Repo")


def fund(text: str, rel: str = "README.md") -> bool:
    """True, wenn die Zeilenprüfung der Weitergabe den Text in der Datei rel meldet."""
    return bool(weitergabe_bauen.zeilen_funde(rel, text.encode("utf-8")))


@NUR_HAUPT
class SperrlisteGrenzen(unittest.TestCase):
    """Grenzwerte der neuen Muster: Token ab 20 Zeichen, Zugangsdaten ab 16 Zeichen mit Ziffer und Buchstabe."""

    def test_github_token_mit_19_zeichen_ist_kein_fund(self):
        self.assertFalse(fund("ghp" + "_" + "A1" * 9 + "B"))

    def test_github_token_mit_20_zeichen_ist_ein_fund(self):
        self.assertTrue(fund("ghp" + "_" + "A1" * 10))

    def test_alle_token_vorsilben_sind_funde(self):
        for vorsilbe in "pousr":
            with self.subTest(vorsilbe=vorsilbe):
                self.assertTrue(fund("gh" + vorsilbe + "_" + "Zz9" * 8))

    def test_token_auch_im_lizenzordner_ein_fund(self):
        self.assertTrue(fund("gh" + "p_" + "Q1w2E3r4" * 3, "app/web/lizenzen/x.txt"))

    def test_zugangswert_mit_7_zeichen_ist_kein_fund(self):
        """Grenze seit Debugging 29.11.2026 (werkzeug2) weitergabe_bauen.PASSWORT_MINDESTENS = 8 statt 16."""
        self.assertFalse(fund("pass" + "word=" + "abc123d"))

    def test_zugangswert_mit_8_zeichen_ist_ein_fund(self):
        self.assertTrue(fund("pass" + "word=" + "abc123de"))

    def test_zugangswert_mit_16_zeichen_ist_ein_fund(self):
        self.assertTrue(fund("pass" + "word=" + "abc123def456ghij"))

    def test_zugangswert_nur_buchstaben_ist_kein_fund(self):
        self.assertFalse(fund("tok" + "en = einlesen_aus_der_konfiguration"))

    def test_api_key_ohne_und_mit_unterstrich_ist_ein_fund(self):
        for name in ("api" + "key", "api" + "_key", "API" + "_KEY"):
            with self.subTest(name=name):
                self.assertTrue(fund(name + ": " + "k3y" * 7))

    def test_zugangsdaten_in_json_schreibweise_sind_funde(self):
        """Wie in einer geraet.json oder einer Python-Zuordnung: der Name steht in Anführungszeichen vor dem Doppelpunkt."""
        for text in ('{"pass' + 'word": "' + "S3cr3tWert" * 2 + '"}', '"tok' + 'en": "' + "abcdEFGH1234" * 2 + '"',
                     "{'sec" + "ret': '" + "k8" * 10 + "'}"):
            with self.subTest(text=text[:10]):
                self.assertTrue(fund(text))

    def test_privater_schluessel_ist_ein_fund(self):
        for art in ("RSA ", "OPENSSH ", "EC ", ""):
            with self.subTest(art=art):
                self.assertTrue(fund("-----BEGIN " + art + "PRIVATE" + " KEY-----"))

    def test_ula_und_home_arpa_sind_funde(self):
        for text in ("fd12" + ":3456:789a::1", "FC00" + "::1", "nas.home" + ".arpa"):
            with self.subTest(text=text):
                self.assertTrue(fund(text))

    def test_tailnet_grenzen(self):
        self.assertTrue(fund("100." + "64.0.1"))
        self.assertTrue(fund("100." + "127.255.254"))
        self.assertFalse(fund("100." + "63.0.1"))
        self.assertFalse(fund("100." + "128.0.1"))

    def test_lokale_namen_ohne_fehltreffer(self):
        self.assertTrue(fund("http://drucker" + ".lan/"))
        for text in ("localhost", "127.0.0.1", "threading" + ".local()", "localStorage.getItem", "x.localeCompare(y)"):
            with self.subTest(text=text):
                self.assertFalse(fund(text))

    def test_link_lokal_gross_geschrieben_ist_ein_fund(self):
        self.assertTrue(fund("FE80" + "::1:2"))


def office_datei(pfad: str, eintraege: dict) -> None:
    """Legt ein Zip mit den Einträgen {Name: Inhalt} an, wie docx, xlsx, pptx und odt aufgebaut sind."""
    with zipfile.ZipFile(pfad, "w", zipfile.ZIP_DEFLATED) as z:
        for name, inhalt in eintraege.items():
            z.writestr(name, inhalt)


def pdf_datei(pfad: str, objekt: bytes) -> None:
    """Legt eine kleine PDF-Datei mit einem einzigen Objekt (Wörterbuch und Strom) an."""
    with open(pfad, "wb") as f:
        f.write(b"%PDF-1.4\n1 0 obj" + objekt + b" endobj\n%%EOF")


@NUR_HAUPT
class OfficeUndPdfUmgehungen(unittest.TestCase):
    """Office- und PDF-Inhalte, die die Sperrliste nicht unbemerkt passieren dürfen."""

    def setUp(self):
        """Legt einen Temp-Ordner als Ziel an."""
        self.ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ziel, True)

    def gemeldet(self, name: str) -> bool:
        """True, wenn pruefen() eine Meldung zur Datei name liefert."""
        return any(f.startswith(name) for f in weitergabe_bauen.pruefen(self.ziel))

    def test_in_laeufe_geteilter_text_ist_ein_fund(self):
        teil1, teil2 = HEIMNETZ[:4], HEIMNETZ[4:]
        office_datei(os.path.join(self.ziel, "a.docx"), {"word/document.xml": f"<w:r><w:t>{teil1}</w:t></w:r><w:r><w:t>{teil2}</w:t></w:r>"})
        self.assertTrue(self.gemeldet("a.docx"))

    def test_pptx_und_odp_werden_gelesen(self):
        for endung in (".pptx", ".odp"):
            with self.subTest(endung=endung):
                office_datei(os.path.join(self.ziel, "p" + endung), {"ppt/slides/slide1.xml": f"<a:t>{HEIMNETZ}</a:t>"})
                self.assertTrue(self.gemeldet("p" + endung))

    def test_gross_geschriebene_endungen_werden_geprueft(self):
        pdf_datei(os.path.join(self.ziel, "A.PDF"), b"<</Filter/FlateDecode>>stream\n" + zlib.compress(f"({HEIMNETZ}) Tj".encode()) + b"\nendstream")
        with open(os.path.join(self.ziel, "B.DOC"), "wb") as f:
            f.write(b"\xd0\xcf\x11\xe0")
        self.assertTrue(self.gemeldet("A.PDF"))
        self.assertTrue(self.gemeldet("B.DOC"))

    def test_leere_office_datei_ist_kein_fund(self):
        office_datei(os.path.join(self.ziel, "a.xlsx"), {})
        self.assertFalse(self.gemeldet("a.xlsx"))

    def test_eingebettete_office_datei_wird_geprueft(self):
        """Eine in docx eingebettete Tabelle ist selbst ein gepacktes Zip: ihr Inhalt darf nicht ungeprüft durchgehen."""
        innen = io.BytesIO()
        with zipfile.ZipFile(innen, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("xl/sharedStrings.xml", f"<t>{HEIMNETZ}</t>")
        office_datei(os.path.join(self.ziel, "a.docx"), {"word/document.xml": "<w:t>Monat</w:t>",
                                                         "word/embeddings/Tabelle1.xlsx": innen.getvalue()})
        self.assertTrue(self.gemeldet("a.docx"))

    def test_pdf_mit_filterliste_wird_nicht_ungeprueft_durchgelassen(self):
        """/Filter [/ASCIIHexDecode] (Liste statt Name) ist ein anderes Packverfahren als FlateDecode: Fund oder gelesen, nie still durch."""
        pdf_datei(os.path.join(self.ziel, "a.pdf"), b"<</Filter [/ASCIIHexDecode]>>stream\n" + f"BT ({HEIMNETZ}) Tj ET".encode().hex().encode() + b">\nendstream")
        self.assertTrue(self.gemeldet("a.pdf"))

    def test_pdf_hex_zeichenkette_ohne_bom_wird_gelesen(self):
        """Text als Hex-Zeichenkette <…> Tj (ohne FEFF) ist in PDF-Dateien üblich."""
        strom = zlib.compress(b"BT <" + HEIMNETZ.encode().hex().upper().encode() + b"> Tj ET")
        pdf_datei(os.path.join(self.ziel, "a.pdf"), b"<</Filter/FlateDecode>>stream\n" + strom + b"\nendstream")
        self.assertTrue(self.gemeldet("a.pdf"))

    def test_ungepackte_pdf_mit_heimnetz_ist_ein_fund(self):
        pdf_datei(os.path.join(self.ziel, "a.pdf"), b"<<>>stream\nBT (" + HEIMNETZ.encode() + b") Tj ET\nendstream")
        self.assertTrue(self.gemeldet("a.pdf"))


class TestlaeuferGegenprobe(unittest.TestCase):
    """tests_laufen: Zahlen aus echter unittest-Ausgabe, Meldungen je Datei über geteilte Klassen, Gate-Text."""

    def bericht(self, ergebnisse, rot=()) -> str:
        """Ausgabe von tests_laufen.berichten."""
        import tests_laufen
        puffer = io.StringIO()
        with contextlib.redirect_stdout(puffer):
            tests_laufen.berichten(ergebnisse, list(rot), [], 1.0)
        return puffer.getvalue()

    def echte_ausgabe(self, quelltext: str) -> str:
        """stderr von python -m unittest für eine Wegwerf-Testdatei mit dem Quelltext."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        with open(os.path.join(ordner, "test_wegwerf.py"), "w", encoding="utf-8") as f:
            f.write(quelltext)
        return subprocess.run([sys.executable, "-m", "unittest", "test_wegwerf"], cwd=ordner, capture_output=True, text=True, timeout=60).stderr

    def test_zahlen_aus_echter_ausgabe_mit_setupclass_sprung(self):
        import tests_laufen
        aus = self.echte_ausgabe("import unittest\nclass K(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n"
                                 "        raise unittest.SkipTest('x')\n    def test_a(self): pass\n    def test_b(self): pass\n")
        self.assertEqual(tests_laufen.zahlen(aus), (0, 1))

    def test_zahlen_aus_echter_ausgabe_mit_erwartetem_fehler(self):
        import tests_laufen
        aus = self.echte_ausgabe("import unittest\nclass K(unittest.TestCase):\n    @unittest.expectedFailure\n    def test_a(self): self.fail()\n"
                                 "    @unittest.skip('x')\n    def test_b(self): pass\n    def test_c(self): pass\n")
        self.assertEqual(tests_laufen.zahlen(aus), (3, 1))

    def test_zahlen_ohne_ausgabe(self):
        import tests_laufen
        self.assertEqual(tests_laufen.zahlen(""), (0, 0))

    def test_datei_mit_einer_uebersprungenen_klasse_von_mehreren_ist_nicht_ganz_uebersprungen(self):
        import tests_laufen
        E = tests_laufen.Ergebnis
        ganz, leer = tests_laufen.auffaellige_dateien([E("test_x.K1", True, 0, "", 0.1, 1), E("test_x.K2", True, 4, "", 0.1, 0)])
        self.assertEqual((ganz, leer), ([], []))

    def test_datei_mit_allen_klassen_uebersprungen_ist_ganz_uebersprungen(self):
        import tests_laufen
        E = tests_laufen.Ergebnis
        ganz, leer = tests_laufen.auffaellige_dateien([E("test_x.K1", True, 0, "", 0.1, 1), E("test_x.K2", True, 0, "", 0.1, 1)])
        self.assertEqual((ganz, leer), (["test_x"], []))

    def test_rote_datei_ohne_tests_ist_nicht_leer(self):
        import tests_laufen
        E = tests_laufen.Ergebnis
        self.assertEqual(tests_laufen.auffaellige_dateien([E("test_kaputt", False, 0, "Zeitüberschreitung", 0.1)]), ([], []))

    def test_altes_ergebnis_mit_fuenf_feldern_hat_null_uebersprungen(self):
        import tests_laufen
        self.assertEqual(tests_laufen.Ergebnis("test_a", True, 1, "", 0.1).uebersprungen, 0)

    def test_gate_text_bei_rot_fehlt(self):
        import tests_laufen
        E = tests_laufen.Ergebnis
        rot = E("test_a", False, 2, "FAILED", 0.1, 1)
        text = self.bericht([rot, E("test_b", True, 1, "", 0.1, 0)], [rot])
        self.assertNotIn("rot: 0,", text)
        self.assertIn("rot: 1,", text.strip().splitlines()[-1])

    def test_gate_text_bleibt_mit_meldungen_nur_einmal_in_der_letzten_zeile(self):
        import tests_laufen
        E = tests_laufen.Ergebnis
        text = self.bericht([E("test_skip", True, 0, "", 0.1, 2), E("test_leer", True, 0, "", 0.1, 0)])
        zeilen = text.strip().splitlines()
        self.assertEqual([z for z in zeilen if "rot: 0," in z], [zeilen[-1]])
        self.assertIn("übersprungen: 2,", zeilen[-1])

    def test_ohne_uebersprungene_steht_null(self):
        import tests_laufen
        E = tests_laufen.Ergebnis
        self.assertIn("übersprungen: 0,", self.bericht([E("test_a", True, 3, "", 0.1, 0)]).strip().splitlines()[-1])


@NUR_HAUPT
class RechenwerteJahreGegenprobe(unittest.TestCase):
    """JAHRE hängt am Datum: mindestens bis 2028 (Schaltjahr), später bis zum laufenden Jahr, lückenlos ab 2019."""

    def jahre_am(self, tag: date) -> range:
        """JAHRE von pruef_rechenwerte, wenn das Modul an diesem Tag geladen wird."""
        from werkzeuge.pruefen import pruef_rechenwerte

        class Tag(date):
            """Ersatz für date, dessen today den vorgegebenen Tag liefert."""
            @classmethod
            def today(cls):
                """Liefert den vorgegebenen Tag."""
                return tag
        self.addCleanup(importlib.reload, pruef_rechenwerte)
        with mock.patch("datetime.date", Tag):
            return importlib.reload(pruef_rechenwerte).JAHRE

    def test_heute_bis_2028(self):
        self.assertEqual(list(self.jahre_am(date(2026, 11, 29))), list(range(2019, 2029)))

    def test_silvester_2028_bis_2028(self):
        self.assertEqual(self.jahre_am(date(2028, 12, 31))[-1], 2028)

    def test_neujahr_2029_bis_2029(self):
        self.assertEqual(self.jahre_am(date(2029, 1, 1))[-1], 2029)

    def test_spaeteres_jahr_lueckenlos(self):
        self.assertEqual(list(self.jahre_am(date(2031, 6, 1))), list(range(2019, 2032)))

    def test_werte_fuer_schaltjahr_und_jahreswechsel_auf_leerer_datenbank(self):
        sys.path.insert(0, os.path.join(WURZEL, "app"))
        from daten.db import Db
        from werkzeuge.pruefen import pruef_rechenwerte
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        pfad = os.path.join(ordner, "leer.db")
        db = Db(pfad)
        getattr(db, "schliessen", getattr(db, "close", lambda: None))()
        werte, _ = pruef_rechenwerte.werte(pfad, jahre=[2027, 2028])
        self.assertIn("2027", werte)
        self.assertIn("2028", werte)


DESIGN = os.path.join(WURZEL, "werkzeuge", "pruefen", "pruef_design.mjs")
NODE = shutil.which("node")
WIKI = os.environ.get("ZEITERFASSUNG_WIKI") or os.path.join(os.path.dirname(WURZEL), "zeiterfassung-app.wiki")   # wie test_fertige_apps.WIKI_ORDNER


@unittest.skipUnless(NODE and os.path.isfile(DESIGN), "nur im Quellprojekt mit Node")
class MonatsbalkenGegenprobe(unittest.TestCase):
    """Die Ausnahme der Monatsbalken greift auf allen Zuständen der Seite Jahr, sonst nirgends."""

    def trifft(self, zeilen: list) -> list:
        """Wendet das Muster der Ausnahme „Monatsbalken der Jahresübersicht“ in Node auf jede Zeile an. -> Liste True/False"""
        with open(DESIGN, encoding="utf-8") as f:
            zeile = next(z for z in f.read().splitlines() if "Monatsbalken der Jahresübersicht" in z and z.strip().startswith("[/"))
        muster = re.match(r"\s*\[(/.*/[a-z]*), \"", zeile)[1]
        js = f"const m = {muster}; console.log(JSON.stringify({json.dumps(zeilen)}.map(z => m.test(z))));"
        aus = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60)
        return json.loads(aus.stdout)

    def test_alle_jahr_zustaende_mit_monatsbalken_erlaubt(self):
        self.assertEqual(self.trifft(["jahr/kombi tipp: 30×134 a „März: Quote 12,0 %, über der Grenze“",
                                      "jahr/ohne-homeoffice tipp: 30×3 a „Februar: Quote keine“",
                                      "jahr/stempel-laeuft tipp: 30×80 a „Mai: Quote 40 %, vor Beginn“"]), [True, True, True])

    def test_andere_seiten_und_elemente_sind_befunde(self):
        self.assertEqual(self.trifft(["monat tipp: 30×134 a „Januar: Quote 54,3 %“",
                                      "einstellungen/arbeitszeit-folgejahr tipp: 30×134 a „Januar: Quote 5 %“",
                                      "jahr tipp: 30×134 button „Januar: Quote 5 %“",
                                      "demo/jahr tipp: 30×134 a „Januar: Quote 5 %“"]), [False, False, False, False])


@NUR_HAUPT
class ExportKalenderMonatGegenprobe(unittest.TestCase):
    """Das Bild des Monatskalenders ist weg, die Route auch (Debugging 29.11.2026, werkzeug2: kein Knopf, kein anderer Aufrufer)."""

    def test_route_fuer_monatskalender_ist_weg(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # auch beim Aufruf als tests.<datei>
        import test_export_bilder
        pfad = f"/api/kalender/{test_export_bilder.J}/{test_export_bilder.M}.ics"
        self.assertFalse(any(r.fullmatch(pfad) for r in test_export_bilder._routen()))

    def test_kein_bild_zeigt_auf_den_monatskalender(self):
        from werkzeuge.bauen import export_bilder
        self.assertFalse([k for k, (pfad, _) in export_bilder.ARTEN.items() if re.fullmatch(r"/api/kalender/\d{4}/\d{1,2}\.ics", pfad)])

    @unittest.skipUnless(os.path.isdir(os.path.join(WIKI, "bilder")), "nur am PC mit dem Wiki")
    def test_wiki_ohne_bild_und_ohne_verweis(self):
        wiki = WIKI
        self.assertFalse([d for d in os.listdir(os.path.join(wiki, "bilder")) if "kalender-monat" in d])
        verweise = []
        for d in os.listdir(wiki):
            if d.endswith(".md"):
                with open(os.path.join(wiki, d), encoding="utf-8") as f:
                    if "kalender-monat" in f.read():
                        verweise.append(d)
        self.assertEqual(verweise, [])


if __name__ == "__main__":
    unittest.main()
