# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team werkzeugfix: Sperrliste und Office/PDF-Prüfung der Weitergabe, Testläufer meldet Übersprünge,
Werte-Vergleich bis zum laufenden Jahr, Export-Bilder ohne Kalender-Monat.
Verbotene Beispielwerte sind zusammengesetzt: Diese Datei geht mit in die Weitergabe, deren Prüfung jede solche Zeile meldet."""
import io
import os
import tempfile
import unittest
import zipfile
import zlib

try:
    from werkzeuge.bauen import weitergabe_bauen                      # fehlt in der Weitergabe-Kopie selbst
except ImportError:
    weitergabe_bauen = None

HEIMNETZ = "192." + "168.1.5"


@unittest.skipIf(weitergabe_bauen is None, "nur im Haupt-Repo")
class SperrlisteZugangsdaten(unittest.TestCase):
    """Tokens, Tailnet- und Link-lokale Adressen, lokale Hostendungen sind Funde; harmlose Fundstellen nicht."""

    def fund(self, text: str) -> bool:
        """Liefert True, wenn zeilen_funde den Text in einer README meldet."""
        return bool(weitergabe_bauen.zeilen_funde("README.md", text.encode("utf-8")))

    def test_github_tokens_sind_funde(self):
        for text in ("token = " + "ghp" + "_" + "A1b2C3d4" * 4, "x " + "github" + "_pat_" + "11ABCDEFG0" * 3,
                     "gho" + "_" + "Z" * 30):
            with self.subTest(text=text[:12]):
                self.assertTrue(self.fund(text))

    def test_zugangsdaten_zuweisungen_sind_funde(self):
        for text in ("pass" + 'word = "' + "S3cr3tWert" * 2 + '"', "tok" + "en: " + "abcdEFGH1234" * 2, "PASS" + "WORT=" + "x9" * 10,
                     "GITHUB_TOK" + "EN=" + "abcdEFGH1234" * 2, "client_sec" + "ret: " + "k8" * 10, "db_pass" + "word=" + "Q7" * 10,
                     "pass" + "wort = " + "mein-test-wert-77"):
            with self.subTest(text=text[:8]):
                self.assertTrue(self.fund(text))

    def test_kurze_testwerte_sind_keine_funde(self):
        for text in ('"ghp' + '_beispiel"', '"github' + '_pat_" + "x"', "threading" + ".local()",
                     'password = "x"', "token = sicherung_token_lesen(konfig)", "token=secrets.token_hex(16)",
                     'PASSWORT = "pruef-passwort-1"', 'passwort="altes-passwort-1"', 'PASSWORT = "Nur-ein-Test-2033"', "[fe80::1%25eth0]:8793",
                     '{"pass' + 'wort": "Falsch-geraten-1"}', '{"tok' + 'en": "altstand_test_token_0000000000"}'):
            with self.subTest(text=text):
                self.assertFalse(self.fund(text))

    def test_private_netze_sind_funde(self):
        for text in ("http://100." + "101.102.103:8099", "fe80" + "::1ff:fe23:4567:890a", "fe80" + "::abcd", "fe80" + "::1", "http://nas" + ".local:8099",
                     "mynas" + ".lan", "server" + ".internal", "10." + "1.2.3", "172." + "20.1.2"):
            with self.subTest(text=text):
                self.assertTrue(self.fund(text))

    def test_oeffentliche_adresse_ist_kein_fund(self):
        self.assertFalse(self.fund("http://100.20.30.40 und 1.1.1.1"))

    def test_hostnamen_auf_home_sind_funde_auch_in_den_fertigen_apps(self):
        """F1 (12.12.): Hostnamen auf „.home“ trifft schon VERBOTEN, das auch die fertigen Apps prüft."""
        for text in ("http://nas" + ".home:5000", "server" + ".home", "GIT" + ".HOME/x"):
            with self.subTest(text=text):
                self.assertTrue(weitergabe_bauen.VERBOTEN.search(text))

    def test_home_als_python_aufruf_ist_kein_fund(self):
        for text in ("Path" + ".home()", "pathlib.Path" + ".home ()", "os.path.expanduser('~')", "homedir", "self.homepage"):
            with self.subTest(text=text):
                self.assertIsNone(weitergabe_bauen.VERBOTEN.search(text))


def office_datei(pfad: str, inhalt: str) -> None:
    """Legt ein Zip mit einer XML-Datei an, wie docx, xlsx, odt und ods aufgebaut sind."""
    with zipfile.ZipFile(pfad, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", f"<w:t>{inhalt}</w:t>")


def pdf_datei(pfad: str, inhalt: str) -> None:
    """Legt eine kleine PDF-Datei mit einem zlib-gepackten Inhaltsstrom an."""
    strom = zlib.compress(f"BT ({inhalt}) Tj ET".encode())
    with open(pfad, "wb") as f:
        f.write(b"%PDF-1.4\n1 0 obj<</Filter/FlateDecode>>stream\n" + strom + b"\nendstream endobj\n%%EOF")


@unittest.skipIf(weitergabe_bauen is None, "nur im Haupt-Repo")
class OfficeUndPdfGeprueft(unittest.TestCase):
    """Der Inhalt von Office- und PDF-Dateien läuft durch die Sperrliste."""

    def setUp(self):
        """Legt einen leeren Zielordner im Temp-Verzeichnis an."""
        self.ziel = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.ziel, True)

    def funde(self) -> list:
        """Liefert die Funde von pruefen() für den Wegwerf-Baum."""
        return weitergabe_bauen.pruefen(self.ziel)

    def test_office_mit_heimnetz_ist_ein_fund(self):
        for endung in (".docx", ".xlsx", ".odt", ".ods"):
            with self.subTest(endung=endung):
                office_datei(os.path.join(self.ziel, "a" + endung), HEIMNETZ)
                self.assertTrue(any(f.startswith("a" + endung) for f in self.funde()))

    def test_zu_tief_verschachtelte_office_datei_ist_ein_fund(self):
        inhalt = b"<w:t>Monat</w:t>"
        for _ in range(weitergabe_bauen.OFFICE_TIEFE + 2):
            puffer = io.BytesIO()
            with zipfile.ZipFile(puffer, "w") as z:
                z.writestr("word/embeddings/innen.docx", inhalt)
            inhalt = puffer.getvalue()
        with open(os.path.join(self.ziel, "a.docx"), "wb") as f:
            f.write(inhalt)
        self.assertTrue(any(f.startswith("a.docx") for f in self.funde()))

    def test_pdf_mit_heimnetz_ist_ein_fund(self):
        pdf_datei(os.path.join(self.ziel, "a.pdf"), HEIMNETZ)
        self.assertTrue(any(f.startswith("a.pdf") for f in self.funde()))

    def test_saubere_office_und_pdf_sind_keine_funde(self):
        office_datei(os.path.join(self.ziel, "a.xlsx"), "Monat 01.2026")
        pdf_datei(os.path.join(self.ziel, "a.pdf"), "Monat 01.2026")
        self.assertEqual(self.funde(), [])

    def test_kaputtes_office_ist_ein_fund(self):
        with open(os.path.join(self.ziel, "a.docx"), "wb") as f:
            f.write(b"kein zip")
        self.assertTrue(any(f.startswith("a.docx") for f in self.funde()))

    def test_name_in_den_metadaten_ist_ein_fund(self):
        with zipfile.ZipFile(os.path.join(self.ziel, "a.DOCX"), "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("docProps/core.xml", "<dc:creator>" + "Da" + "ve</dc:creator><cp:lastModifiedBy>" + "Da" + "ve</cp:lastModifiedBy>")
        self.assertTrue(any(f.startswith("a.DOCX") for f in self.funde()))

    def test_verschluesseltes_office_ist_ein_fund(self):
        pfad = os.path.join(self.ziel, "a.xlsx")
        office_datei(pfad, "Monat")
        with open(pfad, "rb") as f:
            daten = bytearray(f.read())
        for kopf, stelle in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):     # Bit 0 der Kennung: Eintrag verschlüsselt
            daten[daten.index(kopf) + stelle] |= 1
        with open(pfad, "wb") as f:
            f.write(daten)
        self.assertTrue(any(f.startswith("a.xlsx") for f in self.funde()))

    def test_pdf_der_app_wird_gelesen(self):
        from ausgabe import design, pdf
        for titel, text in (("Monat", "Ort " + HEIMNETZ), ("Monat " + "Mark" + "tredwitz", "Ort")):
            with self.subTest(titel=titel):
                dokument = pdf._Dokument(design.Palette())
                dokument.absatz(text)
                with open(os.path.join(self.ziel, "a.pdf"), "wb") as f:
                    f.write(dokument.bytes(titel))
                self.assertTrue(any(f.startswith("a.pdf") for f in self.funde()))

    def test_saubere_pdf_der_app_ist_kein_fund(self):
        from ausgabe import design, pdf
        dokument = pdf._Dokument(design.Palette())
        dokument.absatz("Monat 01.2026")
        with open(os.path.join(self.ziel, "a.pdf"), "wb") as f:
            f.write(dokument.bytes("Monat"))
        self.assertEqual(self.funde(), [])

    def test_unlesbare_pdf_ist_ein_fund(self):
        with open(os.path.join(self.ziel, "a.pdf"), "wb") as f:
            f.write(b"%PDF-1.4\n1 0 obj<</Filter/DCTDecode>>stream\nxyz\nendstream endobj\n%%EOF")
        self.assertTrue(any(f.startswith("a.pdf") for f in self.funde()))

    def test_alte_binaerformate_sind_ein_fund(self):
        for endung in (".xls", ".doc"):
            with self.subTest(endung=endung):
                with open(os.path.join(self.ziel, "b" + endung), "wb") as f:
                    f.write(b"\xd0\xcf\x11\xe0")
                self.assertTrue(any(f.startswith("b" + endung) for f in self.funde()))


class TestlaeuferMeldetUebersprungene(unittest.TestCase):
    """Übersprungene Tests stehen in der Gesamtzeile; eine ganz übersprungene Datei und eine ohne Tests werden eigens genannt, bleiben aber grün."""

    def bericht(self, ergebnisse) -> str:
        """Ausgabe von tests_laufen.berichten für die Ergebnisse (alle grün)."""
        import tests_laufen
        puffer = io.StringIO()
        with __import__("contextlib").redirect_stdout(puffer):
            tests_laufen.berichten(ergebnisse, [], [], 1.0)
        return puffer.getvalue()

    def test_zahlen_aus_der_ausgabe(self):
        import tests_laufen
        self.assertEqual(tests_laufen.zahlen("Ran 0 tests in 0.000s\n\nOK (skipped=1)"), (0, 1))
        self.assertEqual(tests_laufen.zahlen("Ran 4 tests in 0.1s\n\nFAILED (failures=1, skipped=2)"), (4, 2))
        self.assertEqual(tests_laufen.zahlen("Ran 3 tests in 0.1s\n\nOK"), (3, 0))

    def test_gesamtzeile_nennt_uebersprungene_und_gate_text_bleibt(self):
        import tests_laufen
        E = tests_laufen.Ergebnis
        text = self.bericht([E("test_a.K1", True, 2, "", 1.0, 1), E("test_a.K2", True, 3, "", 1.0, 0), E("test_c", True, 1, "", 1.0, 0)])
        zeile = text.strip().splitlines()[-1]
        self.assertIn("rot: 0,", zeile)
        self.assertIn("übersprungen: 1,", zeile)
        self.assertNotIn("test_a", text.replace("  1.0 s  test_a", ""))

    def test_ganz_uebersprungene_und_leere_datei_werden_genannt(self):
        import tests_laufen
        E = tests_laufen.Ergebnis
        text = self.bericht([E("test_skip", True, 0, "", 0.1, 1), E("test_leer", True, 0, "", 0.1, 0), E("test_gut", True, 1, "", 0.1, 0)])
        meldungen = [z for z in text.splitlines() if not z.startswith("  ")]
        self.assertTrue(any("test_skip" in z and "übersprungen" in z for z in meldungen))
        self.assertTrue(any("test_leer" in z and "ohne Tests" in z for z in meldungen))
        self.assertFalse(any("test_gut" in z for z in meldungen))


@unittest.skipIf(weitergabe_bauen is None, "nur im Haupt-Repo")
class RechenwerteAlleJahre(unittest.TestCase):
    """Der Werte-Vergleich für Umbauten deckt das laufende Jahr und mindestens 2028 ab."""

    def test_laufendes_jahr_und_2028_enthalten(self):
        from datetime import date
        from werkzeuge.pruefen import pruef_rechenwerte
        self.assertIn(date.today().year, pruef_rechenwerte.JAHRE)
        self.assertIn(2028, pruef_rechenwerte.JAHRE)
        self.assertEqual(pruef_rechenwerte.JAHRE[0], 2019)


@unittest.skipIf(weitergabe_bauen is None, "nur im Haupt-Repo")
class ExportBildOhneKalenderMonat(unittest.TestCase):
    """Die Route /api/kalender/<J>/<M>.ics hat keinen Knopf in der App: kein eigenes Export-Bild dafür."""

    def test_kalender_monat_nicht_in_arten(self):
        from werkzeuge.bauen import export_bilder
        self.assertNotIn("kalender-monat-ics", export_bilder.ARTEN)
        self.assertIn("kalender-ics", export_bilder.ARTEN)


DESIGN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "werkzeuge", "pruefen", "pruef_design.mjs")


def ausnahmen_text() -> str:
    """Quelltext der Liste ERLAUBT_ALLE aus pruef_design.mjs."""
    with open(DESIGN, encoding="utf-8") as f:
        text = f.read()
    return text[text.index("const ERLAUBT_ALLE = ["):text.index("];", text.index("const ERLAUBT_ALLE = ["))]


@unittest.skipUnless(__import__("shutil").which("node") and os.path.isfile(DESIGN), "nur im Quellprojekt mit Node")
class DesignAusnahmenEng(unittest.TestCase):
    """Die Ausnahme für die Monatsbalken gilt nur für die Monats-Links der Seite Jahr; die Bild-Ausnahme für urlaub/erweitert ist weg."""

    def trifft(self, zeilen: list) -> list:
        """Wendet das Muster der Monatsbalken (mit Flags) in Node auf jede Zeile an. -> Liste True/False"""
        import json
        import re
        import subprocess
        zeile = next(z for z in ausnahmen_text().splitlines() if "Monatsbalken der Jahresübersicht" in z)
        muster = re.match(r"\s*\[(/.*/[a-z]*), \"", zeile)[1]
        js = f"const m = {muster}; console.log(JSON.stringify({json.dumps(zeilen)}.map(z => m.test(z))));"
        aus = subprocess.run([__import__("shutil").which("node"), "-e", js], capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(aus.stdout)

    def test_monatsbalken_bleiben_erlaubt(self):
        self.assertEqual(self.trifft(["jahr tipp: 30×134 a „Januar: Quote 54,3 %“", "rot/jahr tipp: 30×134 a „März: Quote keine“",
                                      "leer/jahr/lange-werte tipp: 30×3 a „Dezember: Quote 80 %“"]), [True, True, True])

    def test_monatsbalken_in_stil_kombis_erlaubt(self):
        """Sonder-Kombis heißen „jahr/kombi <Stil>“ (Leerzeichen im Namen), mit und ohne Trenner „|“ der Ausgabe."""
        self.assertEqual(self.trifft(["jahr/kombi Glas aus tipp: 25×150 a „Oktober: Quote 55,“",
                                      "jahr/kombi Glas aus | tipp: 25×150 a „Oktober: Quote 55,“",
                                      "jahr/kombi Akzent orange tipp: 25×150 a „Mai: Quote 40 %“"]), [True, True, True])

    def test_stil_kombis_anderer_seiten_sind_befunde(self):
        self.assertEqual(self.trifft(["monat/kombi Glas aus tipp: 25×150 a „Oktober: Quote 55,“",
                                      "jahr/kombi Glas aus tipp: 20×18 a „Hilfe“"]), [False, False])

    def test_andere_links_mit_jahr_im_namen_sind_befunde(self):
        self.assertEqual(self.trifft(["start/jahreswechsel tipp: 30×30 a „Jahr abschließen“", "einstellungen/arbeitszeit-folgejahr tipp: 20×18 a „Hilfe“",
                                      "jahr tipp: 20×18 a „Hilfe“", "tipp: 30×134 a „Januar: Quote 54,3 %“"]), [False, False, False, False])

    def test_keine_bild_ausnahme_fuer_urlaub_erweitert(self):
        self.assertNotIn(r"urlaub\/erweitert", ausnahmen_text())


if __name__ == "__main__":
    unittest.main()
