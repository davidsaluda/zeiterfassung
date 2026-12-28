# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Prüft den Testläufer `tests_laufen.py`: Auswahl der betroffenen Testdateien und das Nachlaufen roter Dateien.
Startet nie echte Tests, damit die volle Suite sich nicht selbst noch einmal aufruft."""
import contextlib
import importlib.util
import io
import os
import re
import shutil
import tempfile
import time
import unittest
from unittest import mock

import tests_laufen

ALLE = sorted(n[:-3] for n in os.listdir(os.path.dirname(os.path.abspath(__file__))) if n.startswith("test_") and n.endswith(".py"))
GEMEINSAM_GEMESSEN = {"test_gegen_opt_verlauf_0512": ("VerlaufImErstenBildschirm", "KeineKante", "VorschauKachel", "AuroraUndUni"),
                      "test_tests_laufen": ("Auswahl",)}   # Klassen mit teurer gemeinsamer Messung je Prozess


BEISPIEL = """import unittest
class Einzeln(unittest.TestCase):
    def test_a(self): pass
    def test_b(self): pass
class MitAufbau(unittest.TestCase):
    @classmethod
    def setUpClass(cls): pass
    def test_c(self): pass
class GeerbterAufbau(MitAufbau):
    def test_d(self): pass
class Basis(unittest.TestCase):
    def test_e(self): pass
class Erbe(Basis):
    def test_f(self): pass
"""


def ids(suite):
    """Kennungen aller Tests einer Suite, flach."""
    return [i for t in suite for i in (ids(t) if isinstance(t, unittest.TestSuite) else [t.id()])]


class Auswahl(unittest.TestCase):
    """Welche Testdateien zu geänderten Dateien gehören."""

    @classmethod
    def setUpClass(cls):
        """Liest die Bezüge aller Testdateien einmal für die Klasse: hält ihre Methoden in einem Prozess (tests_laufen.GEMEINSAMER_AUFBAU),
        einzeln las jede Methode alle Testdateien neu (Messung 16.12.2026: 26 × 4,7 s)."""
        cls.echte_bezuege = staticmethod({m: tests_laufen.bezuege_gemerkt(m) for m in ALLE}.__getitem__)

    def waehle(self, *geaendert):
        """Auswahl für die genannten Pfade (Schreibweise wie git, mit /)."""
        return tests_laufen.betroffene_tests(list(geaendert))

    def test_modul_im_app_ordner(self):
        """Eine Änderung in app/kern/urlaub.py trifft die Tests, die urlaub einbinden, dazu Bericht (liest jedes Modul) und Rechenwerte."""
        wahl = self.waehle("app/kern/urlaub.py")
        self.assertTrue({"test_urlaub", "test_bericht", "test_rechenwerte"} <= set(wahl))
        self.assertNotIn("test_qr", wahl)
        self.assertLess(len(wahl), len(ALLE))

    def test_dateien_des_dienstes_wie_server(self):
        """Seit dem Schnitt von server.py (Runde 1.4) binden die Tests server ein, nicht die Routen- und Dienst-Dateien: Eine Änderung dort wählt
        mindestens dieselben Tests wie eine an server.py."""
        server = set(self.waehle("app/server.py"))
        for pfad in ("app/routen/routen_zeiten.py", "app/routen/eingabe.py", "app/routen/anschluesse.py", "app/routen/kopplung.py", "app/routen/ziele.py"):
            self.assertLessEqual(server, set(self.waehle(pfad)), pfad)

    def test_teile_des_anmeldedienstes_wie_einstieg(self):
        """Seit der Zerlegung (16.12.2026) binden die Tests den Einstieg anmeldedienst ein, nicht seine Teile anmelde_*.py: Eine Änderung an einem
        Teil wählt mindestens dieselben Tests wie eine am Einstieg (sonst träfe sie nur die Tests, die den Dateinamen nennen)."""
        einstieg = set(self.waehle("anmeldedienst/anmeldedienst.py"))
        for name in sorted(os.listdir(os.path.join(tests_laufen.REPO, "anmeldedienst"))):
            if name.startswith("anmelde_") and name.endswith(".py"):
                self.assertLessEqual(einstieg, set(self.waehle("anmeldedienst/" + name)), name)

    def test_unbenannte_datei_trifft_die_tests_dessen_der_sie_nennt(self):
        """Eine neue Datei ohne direkten Testbezug (webview_js.mjs) trifft die Tests der Datei, die sie nennt (pruef_windows_app), nicht alle."""
        if not os.path.isfile(os.path.join(tests_laufen.REPO, "werkzeuge", "pruefen", "pruef_windows_app.py")):
            self.skipTest("Quelltext-Kopie ohne pruef_windows_app (weitergabe_bauen)")
        wahl = self.waehle("werkzeuge/pruefen/webview_js.mjs")
        self.assertTrue(set(self.waehle("werkzeuge/pruefen/pruef_windows_app.py")) <= set(wahl))
        self.assertLess(len(wahl), len(ALLE))

    def test_nennende_dateien_im_kunstrepo(self):
        """Gefunden werden Python-/JS-/MJS-Dateien in app, werkzeuge, anmeldedienst, mobil und im Stamm, die den Namen (mit oder ohne Endung) nennen;
        nicht die Datei selbst, nicht tests/, build/, doku/ und nicht ein längerer Name, der ihn nur enthält."""
        with tempfile.TemporaryDirectory() as wurzel:
            for pfad, text in {"werkzeuge/a.py": "lade('probe.mjs')", "app/b.js": "// probe", "mobil/c.mjs": "probeabc", "tests/d.py": "probe",
                               "build/e.py": "probe", "doku/f.js": "probe", "f.py": "probe_js", "probe.mjs": "probe", "g.md": "probe", "h.py": "x"}.items():
                os.makedirs(os.path.dirname(os.path.join(wurzel, pfad)) or wurzel, exist_ok=True)
                with open(os.path.join(wurzel, pfad), "w", encoding="utf-8") as f:
                    f.write(text)
            with mock.patch.object(tests_laufen, "REPO", wurzel), mock.patch.dict(tests_laufen._NENNER_GEMERKT, clear=True):
                self.assertEqual(["app/b.js", "werkzeuge/a.py"], sorted(tests_laufen.nennende_dateien("probe.mjs")))

    def test_ohne_jeden_bezug_laufen_weiter_alle(self):
        """Das Sicherheitsnetz bleibt: eine Datei, die niemand nennt, startet alle Tests."""
        self.assertEqual(ALLE, self.waehle("werkzeuge/pruefen/gibt_es_nicht_xyz.mjs"))

    def test_modul_im_stammordner(self):
        """Skripte im Stammordner zählen wie Module: test_fertige_apps bindet fertige_apps ein."""
        self.assertIn("test_fertige_apps", self.waehle("werkzeuge/bauen/fertige_apps.py"))

    def test_weboberflaeche(self):
        """Änderungen an app/web/* treffen immer test_webapp und test_sicherheit."""
        wahl = self.waehle("app/web/app.js")
        self.assertTrue({"test_webapp", "test_sicherheit"} <= set(wahl))
        self.assertLess(len(wahl), len(ALLE))

    def test_weboberflaeche_teile_der_sicherheit(self):
        """Die aus test_sicherheit geteilten Dateien laufen wie vorher die ganze Datei bei jeder Änderung an app/web mit."""
        teile = {"test_sicherheit_anmeldedienst", "test_sicherheit_sync_dienst", "test_sicherheit_wiederherstellen",
                 "test_sicherheit_export", "test_sicherheit_betrieb", "test_sicherheit_bau", "test_sicherheit_eingaben"}
        self.assertLessEqual(teile, set(self.waehle("app/web/app.js")))

    def test_gelesene_datei(self):
        """Eine Testdatei, die eine Datei mit ihrem Namen liest, gehört dazu (test_api liest app.js)."""
        self.assertIn("test_api", self.waehle("app/web/app.js"))

    def test_web_datei_im_unterordner_trifft_die_leser_des_helfers(self):
        """Eine Datei in einem Unterordner von app/web (nach dem Schnitt z. B. seiten/monat.js) nennt keine Testdatei beim Namen.
        Sie trifft die Web-Tests und jede Testdatei, die die Oberfläche über tests/webtext.py liest; eine andere Änderung trifft diese nicht."""
        echt = self.echte_bezuege
        def mit_helfer(modul):
            """Wie bezuege, aber test_qr bindet webtext ein."""
            module, texte = echt(modul)
            return (module | {"webtext"}, texte) if modul == "test_qr" else (module, texte)
        with mock.patch.object(tests_laufen, "bezuege", mit_helfer):
            wahl = self.waehle("app/web/seiten/probe.js")
            self.assertNotIn("test_qr", self.waehle("app/kern/urlaub.py"))
        self.assertTrue({"test_webapp", "test_sicherheit", "test_qr"} <= set(wahl))
        self.assertLess(len(wahl), len(ALLE))

    def test_zweiter_aufruf_liest_keine_testdatei_neu(self):
        """Die Bezüge einer unveränderten Testdatei werden gemerkt: der zweite Aufruf parst nichts mehr (Pfad und Änderungszeit als Schlüssel)."""
        tests_laufen.betroffene_tests(["app/kern/urlaub.py"])
        with mock.patch.object(tests_laufen.ast, "parse", wraps=tests_laufen.ast.parse) as lesen:
            tests_laufen.betroffene_tests(["app/kern/urlaub.py"])
        self.assertEqual(0, lesen.call_count)

    def test_geaenderte_testdatei_wird_neu_gelesen(self):
        """Ändert sich die Änderungszeit einer Testdatei, gilt der Zwischenspeicher für sie nicht mehr."""
        tests_laufen.betroffene_tests(["app/kern/urlaub.py"])
        echt = os.stat
        def neuer(pfad, *args, **kwargs):
            """Wie os.stat, aber test_urheber.py hat eine neue Änderungszeit (die anderen Dateien bleiben gemerkt)."""
            stand = echt(pfad, *args, **kwargs)
            return mock.Mock(st_mtime_ns=stand.st_mtime_ns + 1) if str(pfad).endswith("test_urheber.py") else stand
        with mock.patch.object(tests_laufen.os, "stat", neuer),                 mock.patch.object(tests_laufen.ast, "parse", wraps=tests_laufen.ast.parse) as lesen:
            tests_laufen.betroffene_tests(["app/kern/urlaub.py"])
        self.assertGreater(lesen.call_count, 0)

    def test_web_helfer_geaendert(self):
        """Eine Änderung an tests/webtext.py startet seine Nutzer mit, dazu die Tests der Werkzeuge, die ihn einbinden (fertige_apps), nicht alle."""
        wahl = self.waehle("tests/webtext.py")
        self.assertTrue({"test_webapp", "test_bereiche", "test_fertige_apps"} <= set(wahl))
        self.assertLess(len(wahl), len(ALLE))

    def test_test_hilfe_trifft_nur_ihre_nutzer(self):
        """Hilfsmodule in tests/ (testhilfen, vorlage) sind keiner Testdatei mit Namen zugeordnet: Sie wählen ihre Nutzer, nicht die ganze Suite."""
        for hilfe, nutzer in (("tests/testhilfen.py", "testhilfen"), ("tests/vorlage.py", "vorlage")):
            wahl = set(self.waehle(hilfe))
            self.assertTrue({t for t in ALLE if nutzer in tests_laufen.bezuege_gemerkt(t)[0]} <= wahl, hilfe)
            self.assertLess(len(wahl), len(ALLE), hilfe)

    def test_beispiel_nur_doku(self):
        """Beispiel-Diff nur Doku: kein Test der Oberfläche oder des Rechenkerns, nur wer die Datei beim Namen liest."""
        wahl = self.waehle("OPTIMIERUNG.md", "doku/messwerte-0812.md", "ENTWICKLER.md")
        self.assertNotIn("test_webapp", wahl)
        self.assertNotIn("test_rechenwerte", wahl)
        self.assertLess(len(wahl), len(ALLE) // 10)

    def test_beispiel_ein_kern_modul(self):
        """Beispiel-Diff ein Modul in app/kern, das nicht zum Rechenkern gehört: dessen Nutzer, Wächter und Rechenwerte, keine reinen Oberflächen-Tests."""
        wahl = self.waehle("app/kern/feiertage.py")
        self.assertTrue({"test_rechenwerte", "test_waechter", "test_bericht"} <= set(wahl))
        self.assertNotIn("test_bereiche", wahl)
        self.assertLess(len(wahl), len(ALLE) // 3)

    def test_beispiel_eine_js_seite(self):
        """Beispiel-Diff eine Seite der Oberfläche: Web-Tests, wer die Seite nennt und wer die ganze Oberfläche liest (test_bereiche über GESAMT_SKRIPT),
        nicht wer über webtext nur andere, fest benannte Dateien liest."""
        wahl = set(self.waehle("app/web/seiten/hilfe.js"))
        self.assertTrue({"test_webapp", "test_sicherheit", "test_bereiche", "test_hilfe"} <= wahl)
        fest = {t for t in ALLE if tests_laufen.WEB_FEST in tests_laufen.bezuege_gemerkt(t)[0] and not tests_laufen.liest_datei(tests_laufen.bezuege_gemerkt(t)[1], "app/web/seiten/hilfe.js")}
        self.assertTrue(fest, "kein Test liest die Oberfläche nur über feste Namen")
        self.assertFalse(fest & wahl)
        self.assertLess(len(wahl), len(ALLE) // 2)


    def test_waechter_bei_web_und_app(self):
        """Der Wächter prüft den Aufbau von app/web und app/*.py, ohne die geänderte Datei beim Namen zu nennen: Er läuft bei beiden mit."""
        for pfad in ("app/web/seiten/probe.js", "app/kern/urlaub.py"):
            self.assertIn("test_waechter", self.waehle(pfad), pfad)

    def test_altstand_bei_daten_und_oberflaeche(self):
        """Die Altdaten (Synchronisierung, Bericht, Woche, Export) und die Oberfläche spricht test_altstand nur über HTTP und Dateien an: ohne Import, ohne Namen."""
        for pfad in ("app/daten/sync.py", "app/kern/bericht.py", "app/kern/woche.py", "app/ausgabe/export.py", "app/web/seiten/probe.js"):
            self.assertIn("test_altstand", self.waehle(pfad), pfad)
        self.assertNotIn("test_altstand", self.waehle("app/ausgabe/qr.py"))

    def test_zustaende_der_design_pruefung(self):
        """zustaende/*.mjs liest test_webapp über einen Helfer (glob), ohne den Namen zu nennen: Eine Änderung dort wählt fest test_webapp und
        test_pruef_design, nicht alle Tests. Nennt ein anderer Test zufällig einen gleichnamigen Pfad, fallen die beiden trotzdem nicht heraus."""
        echt = self.echte_bezuege
        def nennt_start(modul):
            """Wie bezuege, aber test_qr nennt einen Pfad, der auf /start.mjs endet."""
            module, texte = echt(modul)
            return (module, texte | {"beispiel/start.mjs"}) if modul == "test_qr" else (module, texte)
        with mock.patch.object(tests_laufen, "bezuege", nennt_start):
            wahl = self.waehle("werkzeuge/pruefen/zustaende/start.mjs")
        self.assertTrue({"test_webapp", "test_pruef_design"} <= set(wahl))
        self.assertLess(len(wahl), len(ALLE))

    def test_zustaende_ueber_liste_der_design_pruefung(self):
        """Tests, die die Zustände über pruef_design.mjs (--liste) oder das Modul pruef_design lesen, nennen keine Zustandsdatei: Eine
        Änderung an woche.mjs wählt sie trotzdem (sonst kämen etwa geänderte Wiki-Angaben ungetestet ins Release)."""
        wahl = self.waehle("werkzeuge/pruefen/zustaende/woche.mjs")
        erwartet = [t for t in ("test_wiki_bilder", "test_design", "test_designabdeckung_debug", "test_hintergrund_2911", "test_anmeldedienst_seiten")
                    if t in ALLE]   # die Quelltext-Kopie hat nicht alle Testdateien (weitergabe_bauen.OHNE_TESTS)
        self.assertGreaterEqual(len(erwartet), 3)
        for test in erwartet:
            self.assertIn(test, wahl)
        self.assertLess(len(wahl), len(ALLE))

    def test_geaenderte_testdatei_selbst(self):
        """Eine geänderte Testdatei läuft immer selbst mit."""
        self.assertIn("test_qr", self.waehle("tests/test_qr.py"))

    def test_geloeschte_testdatei(self):
        """Eine gelöschte Testdatei (git meldet sie als geändert) wird nicht gestartet, die übrigen nicht alle."""
        self.assertEqual(self.waehle("tests/test_gibt_es_nicht.py"), [])

    def test_unbekannte_datei(self):
        """Eine Datei, die keiner Testdatei zugeordnet ist, startet alle Tests."""
        self.assertEqual(self.waehle("irgendwo/unbekannt.xyz"), ALLE)

    def test_kaputte_testdatei_laeuft_mit(self):
        """Eine Testdatei, die sich gerade nicht lesen lässt (Syntaxfehler mitten im Bearbeiten), läuft immer mit und wird dann rot gemeldet."""
        echt = self.echte_bezuege
        def kaputt(modul):
            """Wie bezuege, aber test_qr ist kaputt."""
            if modul == "test_qr":
                raise SyntaxError("mitten im Bearbeiten")
            return echt(modul)
        with mock.patch.object(tests_laufen, "bezuege", kaputt):
            self.assertIn("test_qr", self.waehle("app/kern/urlaub.py"))

    def test_kaputte_testdatei_hinterlaesst_echte_bezuege(self):
        """Nach dem Test mit kaputter Testdatei steht wieder die echte Funktion bezuege da, nicht die gemerkte Tabelle der Klasse
        (sonst läsen spätere Tests im selben Prozess alte Werte statt der Dateien)."""
        vorher = tests_laufen.bezuege
        self.assertTrue(type(self)("test_kaputte_testdatei_laeuft_mit").run().wasSuccessful())
        self.assertIs(tests_laufen.bezuege, vorher)

    def test_nichts_geaendert(self):
        """Ohne Änderung läuft nichts."""
        self.assertEqual(self.waehle(), [])

    def test_doku_und_bilder_ohne_testbezug(self):
        """Doku und Bilder, die kein Test liest (erfundene Notiz, Referenzbilder der Design-Prüfung), starten keine Tests; gelesene Doku schon
        (OPTIMIERUNG.md liest test_ablauf_waechter)."""
        self.assertEqual(self.waehle("doku/von-keinem-test-gelesen.md", "doku/design/referenz/web-1280-dunkel--von-keinem-test-genannt.jpg",
                                     "doku/bild.png"), [])
        if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_ablauf_waechter.py")):   # fehlt in der Quelltext-Kopie (weitergabe_bauen.OHNE_TESTS)
            self.assertIn("test_ablauf_waechter", self.waehle("OPTIMIERUNG.md"))
        self.assertIn("test_github", self.waehle("README.md"))                # test_github liest README.md
        for doku in ("README.md", "ENTWICKLER.md"):                          # Wächter der Testverweise läuft auch bei --seit, wenn nur Doku geändert ist
            self.assertIn("test_doku_testverweise", self.waehle(doku), doku)

    def test_referenz_text_waehlt_pruef_design(self):
        """Die Textdatei neben einem Referenzbild nennt kein Test beim Namen, aber test_pruef_design liest alle über den Ordner
        (Heimnetz-Angaben): Eine Änderung wählt ihn, nicht alle Testdateien."""
        if "test_pruef_design" not in ALLE:
            self.skipTest("Quelltext-Kopie ohne test_pruef_design")
        wahl = self.waehle("doku/design/referenz/web-1280-dunkel--von-keinem-test-genannt.txt")
        self.assertIn("test_pruef_design", wahl)
        self.assertLess(len(wahl), len(ALLE))

    def test_vorlage_waehlt_ihre_tests(self):
        """Eine Workflow-Vorlage (.claude/workflows/vorlagen/*.js) lesen test_workflow_neu und test_ablauf_waechter über den Ordner:
        Eine Änderung wählt sie, nicht alle Testdateien."""
        wahl = self.waehle(".claude/workflows/vorlagen/von-keinem-test-genannt.js")   # erfunden: etwa nacharbeit.js nennt kein Test
        lesen = {"test_workflow_neu", "test_ablauf_waechter"} & set(ALLE)
        if not lesen:
            self.skipTest("Quelltext-Kopie ohne die Tests der Vorlagen (weitergabe_bauen.OHNE_TESTS)")
        for test in lesen:
            self.assertIn(test, wahl)
        self.assertLess(len(wahl), len(ALLE))

    def test_genanntes_bild_waehlt_seinen_test(self):
        """Ein Referenzbild, das eine Testdatei beim Namen nennt (auch als Teil eines f-Strings), wählt diese Testdatei aus, keine anderen ohne Bezug.
        Ein erfundener Name, damit kein echtes Referenzbild das Beispiel bricht."""
        bild = "web-375-hell--nur-ein-beispiel.jpg"
        echt = self.echte_bezuege
        def nennt_bild(modul):
            """Wie bezuege, aber test_qr nennt das Bild wie ein f-String „{ordner}/<bild>“."""
            module, texte = echt(modul)
            return (module, texte | {"/" + bild}) if modul == "test_qr" else (module, texte)
        with mock.patch.object(tests_laufen, "bezuege", nennt_bild):
            wahl = self.waehle("doku/design/referenz/" + bild)
        self.assertIn("test_qr", wahl)
        self.assertNotIn("test_webapp", wahl)


class WebFest(unittest.TestCase):
    """Wann eine Testdatei die Oberfläche über webtext nur mit festen Dateinamen liest (dann wählt sie nur eine Änderung an genau diesen Dateien)."""

    def fest(self, quelltext):
        """True, wenn webtext_fest den Quelltext als „nur feste Namen“ einstuft."""
        return tests_laufen.webtext_fest(tests_laufen.ast.parse(quelltext))

    def test_feste_namen(self):
        """lesen und roh mit Literal, block und ohne_kommentare auf dem Ergebnis: fest."""
        self.assertTrue(self.fest("from webtext import lesen, block; x = block(lesen('seiten/monat.js'), 'a')"))
        self.assertTrue(self.fest("import webtext; x = webtext.ohne_kommentare(webtext.lesen('grundlage.js')) + webtext.roh('bild.png')"))

    def test_ganze_oberflaeche(self):
        """GESAMT_SKRIPT, Text „app.js“, skripte, stile oder WEB: nicht fest."""
        for quelltext in ("import webtext; webtext.lesen(webtext.GESAMT_SKRIPT)", "from webtext import lesen; lesen('app.js')",
                          "from webtext import lesen; lesen('style.css')", "import webtext; [0 for n in webtext.skripte()]",
                          "from webtext import stile", "from tests.webtext import WEB"):
            self.assertFalse(self.fest(quelltext), quelltext)

    def test_berechnete_namen(self):
        """Ein Name aus einer Variablen, einem f-Text oder lesen als Wert weitergereicht: nicht fest."""
        for quelltext in ("from webtext import lesen; [lesen(n) for n in NAMEN]", "import webtext as w; w.lesen(f'seiten/{x}.js')",
                          "from webtext import lesen; list(map(lesen, NAMEN))", "from webtext import lesen as l; l()"):
            self.assertFalse(self.fest(quelltext), quelltext)

    def test_andere_wege_zur_oberflaeche(self):
        """Wer die Oberfläche auch anders erreicht (Dienst, Bündel, HTTP, Ordner durchlaufen, Pfad app/web) oder webtext über den Paketpfad ohne Alias
        einbindet, ist nicht fest: Er liefe sonst bei einer Änderung an einer nicht genannten Datei nicht mit."""
        for quelltext in ("from webtext import lesen; import server; lesen('a.js')", "from webtext import lesen; import buendel; lesen('a.js')",
                          "from webtext import lesen; import http.client; lesen('a.js')", "from webtext import lesen; import os; os.walk('x'); lesen('a.js')",
                          "from webtext import lesen; import os; os.listdir('x'); lesen('a.js')", "from webtext import lesen; P = 'app/web'; lesen('a.js')",
                          "from webtext import lesen; P = ('app', 'web'); lesen('a.js')", "import tests.webtext; tests.webtext.lesen('a.js')"):
            self.assertFalse(self.fest(quelltext), quelltext)

    def test_ohne_webtext(self):
        """Wer webtext nicht einbindet, ist nicht fest (die Regel betrifft nur seine Nutzer)."""
        self.assertFalse(self.fest("lesen('seiten/monat.js')"))



class Schnelllauf(unittest.TestCase):
    """--schnell (früher --geaendert) und --seit <Stand>: Rechenkern zieht seine Tests, feste Listen nennen nur Testdateien, die es gibt,
    die Auswahl kommt aus git gegen den genannten Stand. Startet nie echte Tests (lauf ist ersetzt)."""

    KERN = ("app/kern/regeln.py", "app/kern/urlaub.py", "app/kern/woche.py", "app/kern/bericht.py")

    def test_rechenkern_zieht_kerntests(self):
        """Jede Datei des Rechenkerns zieht die festen Kerntests und jede Testdatei, die irgendein Modul des Rechenkerns einbindet."""
        einbinder = {t for t in ALLE if tests_laufen.bezuege(t)[0] & tests_laufen.RECHENKERN}
        for pfad in self.KERN:
            wahl = set(tests_laufen.betroffene_tests([pfad]))
            self.assertLessEqual(tests_laufen.RECHENKERN_TESTS | einbinder, wahl, pfad)
            self.assertLess(len(wahl), len(ALLE), pfad)
        self.assertNotIn("test_zaehlregeln", tests_laufen.betroffene_tests(["app/ausgabe/qr.py"]))

    def test_feste_listen_gibt_es(self):
        """Jeder Name in den festen Listen ist eine Testdatei: Ein umbenannter Test fiele sonst still aus der Auswahl."""
        for liste in ("WEB_TESTS", "APP_MODUL_TESTS", "ALTSTAND_TESTS", "ZUSTAENDE_TESTS", "IMMER_BEI_AENDERUNG", "NUR_IMPORTE", "RECHENKERN_TESTS"):
            self.assertLessEqual(getattr(tests_laufen, liste), set(ALLE), liste)

    def starten(self, *argumente, dateien=("app/kern/urlaub.py",)):
        """main mit ersetztem git und ersetztem lauf. Rückgabe: (Ergebnis, Aufrufe von geaenderte_dateien, gestartete Teile, Ausgabe)."""
        gestartet = []
        def lauf(modul):
            """Ersatz für einen Testlauf: merkt das Modul und meldet es grün."""
            gestartet.append(modul)
            return tests_laufen.Ergebnis(modul, True, 1, "")
        with mock.patch.object(tests_laufen, "geaenderte_dateien", return_value=list(dateien)) as git, mock.patch.object(tests_laufen, "lauf", lauf), \
                mock.patch.object(tests_laufen, "dauer_merken"), contextlib.redirect_stdout(io.StringIO()) as aus:
            code = tests_laufen.main(list(argumente))
        return code, git.call_args_list, gestartet, aus.getvalue()

    def test_schnell_waehlt_betroffene(self):
        """--schnell und der alte Name --geaendert starten nur die betroffenen Testdateien, gegen HEAD."""
        for schalter in ("--schnell", "--geaendert"):
            code, git, gestartet, _ = self.starten(schalter)
            self.assertEqual(code, 0)
            self.assertEqual(git, [mock.call("")], schalter)
            self.assertEqual({t.split(".")[0] for t in gestartet}, set(tests_laufen.betroffene_tests(["app/kern/urlaub.py"])), schalter)

    def test_seit_stand(self):
        """--seit <Stand> nimmt die Änderungen gegen diesen Stand, auch ohne --schnell."""
        for argumente in (("--schnell", "--seit", "main"), ("--seit", "main")):
            code, git, _, _ = self.starten(*argumente)
            self.assertEqual((code, git), (0, [mock.call("main")]), argumente)

    def test_seit_ohne_oder_mit_falschem_wert(self):
        """--seit ohne Wert oder mit einem Wert, der wie ein Schalter aussieht: Meldung, Rückgabe 2, kein Test startet."""
        for argumente in (("--seit",), ("--seit", "--schnell")):
            code, git, gestartet, aus = self.starten(*argumente)
            self.assertEqual((code, git, gestartet), (2, [], []), argumente)
            self.assertIn("--seit", aus)

    def test_unbekannter_stand(self):
        """Kennt git den Stand nicht: Meldung ohne Traceback, Rückgabe 2."""
        fehler = tests_laufen.subprocess.CalledProcessError(128, ["git"])
        nie = mock.Mock(side_effect=AssertionError("kein Test darf starten"))
        with mock.patch.object(tests_laufen, "git_liste", side_effect=fehler), mock.patch.object(tests_laufen, "lauf", nie),                 contextlib.redirect_stdout(io.StringIO()) as aus:
            self.assertEqual(tests_laufen.main(["--seit", "gibtsnicht"]), 2)
        self.assertIn("gibtsnicht", aus.getvalue())

    def mit_kopie(self, *argumente, dateien=("tests/test_regeln.py", "app/kern/urlaub.py"), rot=None):
        """starten mit ersetztem in_kopie (rot: Ergebnisse, die es liefert; None wie ohne Bauwerkzeuge). -> (Ergebnis, Aufrufe von in_kopie,
        Aufrufe von git, Ausgabe)."""
        with mock.patch.object(tests_laufen, "in_kopie", return_value=rot) as kopie:
            code, git, _, aus = self.starten(*argumente, dateien=dateien)
        return code, kopie.call_args_list, git, aus

    def test_seit_prueft_geaenderte_tests_in_der_kopie(self):
        """Plan 17: --seit prüft geänderte Testdateien auch in einer frisch gebauten Weitergabe-Kopie (die nur Testdateien davon); git nur einmal."""
        code, kopie, git, aus = self.mit_kopie("--seit", "main", rot=[])
        self.assertEqual(0, code, aus)
        self.assertEqual([mock.call(["test_regeln"])], kopie)
        self.assertEqual([mock.call("main")], git)
        self.assertIn("Kopie", aus)

    def test_kopie_laeuft_mit_platz_der_lauf_sperre(self):
        """Der Lauf in der Kopie startet selbst Testprozesse: Er läuft noch im Platz der Lauf-Sperre, sonst liefen drei schwere Läufe."""
        belegt = []
        @contextlib.contextmanager
        def platz(_name):
            """Ersatz für die Platz-Sperre: zählt belegte Plätze, solange der Block läuft."""
            belegt.append(True)
            yield
            belegt.pop()
        im_platz = []
        with mock.patch.object(tests_laufen.lauf_sperre, "platz", platz), \
                mock.patch.object(tests_laufen, "in_kopie", side_effect=lambda _n: im_platz.append(bool(belegt)) or []):
            self.starten("--seit", "main", dateien=("tests/test_regeln.py",))
        self.assertEqual([True], im_platz)

    def test_kopie_nur_bei_seit_und_geaenderten_tests(self):
        """--schnell, --seit ohne geänderte Testdatei und gelöschte Testdateien bauen keine Kopie."""
        for argumente, dateien in ((("--schnell",), ("tests/test_regeln.py",)), (("--seit", "main"), ("app/kern/urlaub.py",)),
                                   (("--seit", "main"), ("tests/test_gibtsnicht.py", "app/kern/urlaub.py"))):
            self.assertEqual([], self.mit_kopie(*argumente, dateien=dateien, rot=[])[1], argumente)

    def test_rote_kopie_macht_den_lauf_rot(self):
        """Rot in der Kopie: Rückgabe 1 mit Datei und Ausgabe; die Zeile ahmt die Zusammenfassung nicht nach (release.py liest „rot: N,“ und
        „übersprungen: N,“ nur dort)."""
        rot = [tests_laufen.Ergebnis("test_regeln", False, 1, "FAIL: test_x")]
        code, _, _, aus = self.mit_kopie("--seit", "main", rot=rot)
        self.assertEqual(1, code)
        self.assertIn("test_regeln", aus)
        self.assertIn("FAIL: test_x", aus)
        self.assertEqual(1, len(re.findall(r"rot: \d+,", aus)))
        self.assertEqual(1, len(re.findall(r"übersprungen: \d+,", aus)))

    def test_ohne_bauwerkzeuge_nicht_geprueft(self):
        """In der Weitergabe-Kopie fehlen die Bauwerkzeuge (in_kopie -> None): Hinweis, der Lauf bleibt grün."""
        code, _, _, aus = self.mit_kopie("--seit", "main", rot=None)
        self.assertEqual(0, code, aus)
        self.assertIn("nicht geprüft", aus)

    def test_in_kopie_baut_und_raeumt_auf(self):
        """in_kopie stellt die Kopie in einem Wegwerf-Ordner zusammen (wie die Probe des Releases), startet dort nur Testdateien, die es in der
        Kopie gibt (OHNE_TESTS fehlen), und löscht den Ordner danach. In der Weitergabe-Kopie fehlt release.py: dann None."""
        if importlib.util.find_spec("werkzeuge.bauen.release") is None:
            self.assertIsNone(tests_laufen.in_kopie(["test_a"]))
            return
        from werkzeuge.bauen import release
        orte = []

        def zusammenstellen(ordner):
            """Statt der echten Kopie: nur tests/ mit leeren Testdateien."""
            os.makedirs(os.path.join(ordner, "tests"))
            open(os.path.join(ordner, "tests", "test_a.py"), "w").close()

        def lauf(modul, ordner=None):
            """Merkt Datei und Ordner, immer grün."""
            orte.append((modul, ordner))
            return tests_laufen.Ergebnis(modul, True, 1, "")
        with mock.patch.object(release, "kopie_zusammenstellen", zusammenstellen), mock.patch.object(tests_laufen, "lauf", lauf):
            ergebnisse = tests_laufen.in_kopie(["test_a", "test_release"])
        self.assertEqual([("test_a", True)], [(e.modul, e.ok) for e in ergebnisse])
        self.assertEqual(["test_a"], [m for m, _ in orte])
        self.assertNotEqual(tests_laufen.REPO, orte[0][1])
        self.assertFalse(os.path.exists(orte[0][1]))

    def test_in_kopie_laeuft_rote_einzeln_nach(self):
        """Wie die Suite: eine unter Last rote Datei läuft in der Kopie einzeln nach; grün dann gilt sie als grün (flackert), rot bleibt rot."""
        if importlib.util.find_spec("werkzeuge.bauen.release") is None:
            self.skipTest("nur mit release.py (Quellprojekt)")
        from werkzeuge.bauen import release

        def zusammenstellen(ordner):
            """Statt der echten Kopie: nur tests/ mit leeren Testdateien."""
            os.makedirs(os.path.join(ordner, "tests"))
            for name in ("test_a", "test_b"):
                open(os.path.join(ordner, "tests", name + ".py"), "w").close()
        for zweites_mal, erwartet in ((True, [("test_a", True), ("test_b", True)]), (False, [("test_a", True), ("test_b", False)])):
            gesehen = []

            def lauf(modul, ordner=None):
                """test_a grün; test_b rot, beim zweiten Lauf grün, wenn zweites_mal."""
                gesehen.append(modul)
                return tests_laufen.Ergebnis(modul, modul == "test_a" or (zweites_mal and gesehen.count(modul) > 1), 1, "")
            with mock.patch.object(release, "kopie_zusammenstellen", zusammenstellen), mock.patch.object(tests_laufen, "lauf", lauf):
                ergebnisse = tests_laufen.in_kopie(["test_a", "test_b"])
            self.assertEqual(erwartet, sorted((e.modul, e.ok) for e in ergebnisse), zweites_mal)
            self.assertEqual(2, gesehen.count("test_b"))

    def test_git_gegen_stand(self):
        """geaenderte_dateien(<Stand>) fragt git gegen den Abzweig vom Stand (merge-base: was main seitdem bekam, zählt nicht), mit dem Arbeitsbaum,
        und hängt die neuen Dateien an; ohne Stand gegen HEAD."""
        with mock.patch.object(tests_laufen, "git_liste", side_effect=[["abc123"], ["a.py"], ["neu.py"]]) as git:
            self.assertEqual(tests_laufen.geaenderte_dateien("v1"), ["a.py", "neu.py"])
        self.assertEqual(git.call_args_list[:2], [mock.call("merge-base", "v1", "HEAD"), mock.call("diff", "--name-only", "abc123", "--")])
        with mock.patch.object(tests_laufen, "git_liste", side_effect=[["a.py"], []]) as git:
            self.assertEqual(tests_laufen.geaenderte_dateien(), ["a.py"])
        self.assertEqual(git.call_args_list[0], mock.call("diff", "--name-only", "HEAD", "--"))


class Beispieldatei(unittest.TestCase):
    """Lange Testdateien laufen als einzelne Klassen parallel, die längsten zuerst. Geteilt wird eine eigene Beispieldatei (BEISPIEL),
    damit Umbenennen oder neue Klassen in anderen Testdateien diese Tests nicht rot machen."""

    LANG = tests_laufen.GRENZE_TEILEN + 1

    def setUp(self):
        """Legt ein Repo im Temp-Ordner mit einer Beispiel-Testdatei an und lässt tests_laufen dort arbeiten."""
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        os.makedirs(os.path.join(repo, tests_laufen.TESTORDNER))
        with open(os.path.join(repo, tests_laufen.TESTORDNER, "test_beispiel.py"), "w", encoding="utf-8") as f:
            f.write(BEISPIEL)
        patch = mock.patch.object(tests_laufen, "REPO", repo)
        patch.start()
        self.addCleanup(patch.stop)

    def beispiel(self, **dauer):
        """Einheiten der Beispieldatei (lang) mit den Dauern je Klasse."""
        return tests_laufen.einheiten(["test_beispiel"], {"test_beispiel": self.LANG} | {f"test_beispiel.{k}": d for k, d in dauer.items()})

    def test_lange_datei_in_klassen(self):
        """Über der Grenze wird eine Datei in ihre Testklassen geteilt, kurze bleiben ganz; Längstes startet zuerst."""
        kurz = dict.fromkeys(tests_laufen.testklassen("test_beispiel"), 1)
        einheiten = tests_laufen.einheiten(["test_qr", "test_beispiel"], {"test_beispiel": self.LANG, "test_qr": 0.5} | {f"test_beispiel.{k}": 1 for k in kurz})
        self.assertEqual(set(einheiten), {"test_qr"} | {f"test_beispiel.{k}" for k in kurz})
        self.assertEqual(einheiten[-1], "test_qr")

    def test_ungemessene_klasse_einer_langen_datei_in_methoden(self):
        """Kennt der Läufer eine Klasse einer langen Datei noch nicht, startet er gleich ihre Methoden einzeln (kein dritter Lauf zum Teilen nötig)."""
        self.assertIn("test_beispiel.Einzeln.test_a", self.beispiel())

    def test_lange_klasse_in_methoden(self):
        """Ist auch eine Klasse über der Grenze, laufen ihre Testmethoden einzeln."""
        einheiten = self.beispiel(Einzeln=self.LANG, Basis=1)
        self.assertIn("test_beispiel.Einzeln.test_a", einheiten)
        self.assertNotIn("test_beispiel.Einzeln", einheiten)
        self.assertIn("test_beispiel.Basis", einheiten)

    def test_klasse_mit_gemeinsamem_aufbau_bleibt_ganz(self):
        """Eine Klasse mit setUpClass teilt Zustand zwischen ihren Methoden (Reihenfolge zählt) und wird nie in Methoden geteilt."""
        self.assertIn("test_beispiel.MitAufbau", self.beispiel(MitAufbau=self.LANG))

    def test_geerbter_gemeinsamer_aufbau(self):
        """Auch ein von einer Klasse derselben Datei geerbtes setUpClass hält die Methoden zusammen."""
        self.assertIn("test_beispiel.GeerbterAufbau", self.beispiel(GeerbterAufbau=self.LANG))

    def test_erbende_klasse_bleibt_ganz(self):
        """Eine Klasse, die Tests von einer anderen Testklasse erbt, läuft ganz, sonst fehlten die geerbten."""
        self.assertIn("test_beispiel.Erbe", self.beispiel(Erbe=self.LANG))

    def test_klasse_auf_hilfsklasse_der_testhilfen_ist_kein_test(self):
        """Eine Klasse auf einer Hilfsklasse aus tests.<hilfe> (kein test_-Modul) ist kein Test, sonst bricht unittest beim Laden ab."""
        with open(os.path.join(tests_laufen.REPO, tests_laufen.TESTORDNER, "test_beispiel.py"), "a", encoding="utf-8") as f:
            f.write("from tests.speicherziel import TestZiel\nclass Attrappe(TestZiel):\n    pass\n")
        self.assertNotIn("Attrappe", tests_laufen.testklassen("test_beispiel"))

    def test_klasse_auf_hilfsklasse_einer_testdatei_ist_kein_test(self):
        """Eine Hilfsklasse einer anderen Testdatei (z. B. eine verstellbare Uhr) macht ihre Erben nicht zu Tests, eine Testklasse dort schon;
        eine nur weitergereichte Klasse gilt als Test, damit nie einer fehlt."""
        ordner = os.path.join(tests_laufen.REPO, tests_laufen.TESTORDNER)
        with open(os.path.join(ordner, "test_andere.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\nfrom datetime import datetime\nfrom test_dritte import Weiter\n"
                    "class Uhr(datetime):\n    pass\nclass Basis(unittest.TestCase):\n    pass\n")
        with open(os.path.join(ordner, "test_beispiel.py"), "w", encoding="utf-8") as f:
            f.write("from tests import test_andere as a\nfrom test_andere import Basis, Uhr as U, Weiter\n"
                    "class Stelluhr(a.Uhr):\n    pass\nclass Zweite(U):\n    pass\nclass Dritte(Stelluhr):\n    pass\n"
                    "class Eins(a.Basis):\n    pass\nclass Zwei(Basis):\n    pass\nclass Drei(Weiter):\n    pass\nclass Vier(Zwei):\n    pass\n")
        self.assertEqual({"Eins", "Zwei", "Drei", "Vier"}, set(tests_laufen.testklassen("test_beispiel")))


class Aufteilen(unittest.TestCase):
    """Aufteilen der echten Testdateien, Dauern und Ergebnisse."""

    def test_teile_decken_genau_alle_tests(self):
        """Auch bei größter Aufteilung startet jeder Test genau einmal, wie beim Lauf je ganzer Datei."""
        lang = tests_laufen.GRENZE_TEILEN + 1
        dateien = tests_laufen.testdateien()
        dauer = {f"{m}.{k}": lang for m in dateien for k in tests_laufen.testklassen(m)} | {m: lang for m in dateien}
        lader = unittest.TestLoader()
        teile = [t for e in tests_laufen.einheiten(dateien, dauer) for t in ids(lader.loadTestsFromName("tests." + e))]
        self.assertEqual(sorted(teile), sorted(t for m in dateien for t in ids(lader.loadTestsFromName("tests." + m))))

    def test_teure_messung_je_klasse_einmal(self):
        """Klassen, deren Methoden dieselbe teure Messung teilen (Chrome-Aufnahmen, Bezüge aller Testdateien), laufen als eine Einheit:
        einzeln wiederholte jede Methode die Messung in einem eigenen Prozess (Messung 16.12.2026: 13 × 64 s Chrome, 26 × 4,7 s Bezüge)."""
        lang = tests_laufen.GRENZE_TEILEN + 1
        for modul, klassen in GEMEINSAM_GEMESSEN.items():
            dauer = {modul: lang} | {f"{modul}.{k}": lang for k in klassen}
            einheiten = tests_laufen.einheiten([modul], dauer)
            for klasse in klassen:
                self.assertIn(f"{modul}.{klasse}", einheiten, klasse)

    def test_klasse_ohne_tests_ist_gruen(self):
        """Eine Basisklasse ohne eigene Tests meldet „NO TESTS RAN“ (Rückgabe 5); das ist kein Fehler."""
        self.assertTrue(tests_laufen.ist_gruen(0))
        self.assertTrue(tests_laufen.ist_gruen(tests_laufen.KEINE_TESTS))
        self.assertFalse(tests_laufen.ist_gruen(1))

    def test_kaputte_lange_datei_laeuft_ganz(self):
        """Lässt sich eine lange Testdatei gerade nicht lesen (Syntaxfehler), läuft sie ganz und meldet sich rot, statt den Läufer abzubrechen."""
        echt = tests_laufen.testklassen
        def kaputt(modul):
            """Wie testklassen, aber mit Syntaxfehler."""
            raise SyntaxError("mitten im Bearbeiten")
        tests_laufen.testklassen = kaputt
        try:
            self.assertEqual(tests_laufen.einheiten(["test_qr"], {"test_qr": tests_laufen.GRENZE_TEILEN + 1}), ["test_qr"])
        finally:
            tests_laufen.testklassen = echt

    def test_ohne_messung_ganz(self):
        """Ohne gemessene Dauer bleibt jede Datei ganz."""
        self.assertEqual(sorted(tests_laufen.einheiten(["test_qr", "test_tests_laufen"], {})), ["test_qr", "test_tests_laufen"])

    def test_dauer_je_datei(self):
        """Die Dauer einer geteilten Datei ist die Summe ihrer Klassen, damit sie beim nächsten Lauf wieder geteilt wird; jede Klasse behält ihre eigene für die Reihenfolge."""
        ergebnisse = [tests_laufen.Ergebnis("test_a.K1", True, 1, "", 30.0), tests_laufen.Ergebnis("test_a.K2", True, 1, "", 20.0),
                      tests_laufen.Ergebnis("test_b", True, 1, "", 5.0)]
        self.assertEqual(tests_laufen.dauer_je_datei(ergebnisse), {"test_a": 50.0, "test_a.K1": 30.0, "test_a.K2": 20.0, "test_b": 5.0})

    def test_dauer_je_klasse(self):
        """Einzeln gelaufene Methoden ergeben die Dauer ihrer Klasse und Datei."""
        ergebnisse = [tests_laufen.Ergebnis("test_a.K.t1", True, 1, "", 30.0), tests_laufen.Ergebnis("test_a.K.t2", True, 1, "", 20.0)]
        self.assertEqual(tests_laufen.dauer_je_datei(ergebnisse), {"test_a": 50.0, "test_a.K": 50.0, "test_a.K.t1": 30.0, "test_a.K.t2": 20.0})


class Nachlauf(unittest.TestCase):
    """Rote Dateien unter Last laufen einzeln nach; Flackern wird gemeldet, nicht versteckt."""

    def ergebnis(self, modul, ok):
        """Ein Lauf-Ergebnis wie vom echten Läufer."""
        return tests_laufen.Ergebnis(modul, ok, 3, "")

    def test_flackernd(self):
        """Unter Last rot, einzeln grün: Lauf gilt als grün, die Datei steht als flackernd im Bericht."""
        rot, flackernd = tests_laufen.nachlaufen([self.ergebnis("test_a", False)], lambda m: self.ergebnis(m, True))
        self.assertEqual(rot, [])
        self.assertEqual([e.modul for e in flackernd], ["test_a"])

    def test_wirklich_rot(self):
        """Auch einzeln rot: bleibt rot."""
        rot, flackernd = tests_laufen.nachlaufen([self.ergebnis("test_a", False)], lambda m: self.ergebnis(m, False))
        self.assertEqual([e.modul for e in rot], ["test_a"])
        self.assertEqual(flackernd, [])

    def test_gruen_ohne_nachlauf(self):
        """Grüne Dateien laufen nicht nach."""
        gestartet = []
        tests_laufen.nachlaufen([self.ergebnis("test_a", True)], lambda m: gestartet.append(m))
        self.assertEqual(gestartet, [])


LEBT = "lebt.txt"                                                     # der Enkel in HAENGT schreibt dort alle 0,2 s ein Zeichen
HAENGT = """import subprocess, sys, time, unittest
class Haengt(unittest.TestCase):
    def test_haengt(self):
        subprocess.Popen([sys.executable, "-c", "import time; [(open('lebt.txt', 'a').write('x'), time.sleep(0.2)) for _ in range(300)]"])   # wie ein Dienst, der weiterläuft
        time.sleep(60)
"""


class Zeitlimit(unittest.TestCase):
    """Ein hängender Test hält den Lauf nicht auf: Nach ZEITLIMIT_S ist der Teil rot mit „Zeitüberschreitung“, auch wenn er selbst noch
    einen Prozess gestartet hat (unter Windows wartete subprocess.run sonst auf dessen Ende)."""

    def test_zeitueberschreitung_ist_rot(self):
        """Ein hängender Teil ist nach ZEITLIMIT_S rot mit „Zeitüberschreitung“, und auch der Prozess, den er gestartet hat, ist beendet."""
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        os.makedirs(os.path.join(repo, tests_laufen.TESTORDNER))
        with open(os.path.join(repo, tests_laufen.TESTORDNER, "test_haengt.py"), "w", encoding="utf-8") as f:
            f.write(HAENGT)
        with mock.patch.multiple(tests_laufen, REPO=repo, ZEITLIMIT_S=4):   # Zeit genug, dass der Enkel auch unter Last schon schreibt
            e = tests_laufen.lauf("test_haengt")
        self.assertLess(e.dauer, 30)
        self.assertFalse(e.ok)
        self.assertIn("Zeitüberschreitung", e.ausgabe)
        lebt = os.path.join(repo, LEBT)
        time.sleep(1)
        groesse = os.path.getsize(lebt)
        self.assertGreater(groesse, 0)                                    # der Enkel lief wirklich
        time.sleep(1)
        self.assertEqual(os.path.getsize(lebt), groesse)                  # und ist mit dem Teil beendet

    def test_ausgabe_und_anzahl(self):
        """Ein grüner Teil liefert Zahl der Tests und Ausgabe wie bisher."""
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        os.makedirs(os.path.join(repo, tests_laufen.TESTORDNER))
        with open(os.path.join(repo, tests_laufen.TESTORDNER, "test_gruen.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\nclass G(unittest.TestCase):\n    def test_a(self): pass\n    def test_b(self): pass\n")
        with mock.patch.object(tests_laufen, "REPO", repo):
            e = tests_laufen.lauf("test_gruen")
        self.assertTrue(e.ok)
        self.assertEqual(e.anzahl, 2)
        self.assertIn("OK", e.ausgabe)

    def test_ueberspringen_beim_laden_ist_gruen(self):
        """Eine Datei, die beim Laden SkipTest wirft (fehlende Bauwerkzeuge in der Weitergabe-Kopie), ist übersprungen statt rot:
        `python -m unittest <Datei>` fängt das anders als discover nicht ab."""
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        os.makedirs(os.path.join(repo, tests_laufen.TESTORDNER))
        with open(os.path.join(repo, tests_laufen.TESTORDNER, "test_fehlt.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\nraise unittest.SkipTest('fehlt hier')\n")
        with mock.patch.object(tests_laufen, "REPO", repo):
            e = tests_laufen.lauf("test_fehlt")
        self.assertTrue(e.ok)
        self.assertEqual(e.uebersprungen, 1)

    def test_skiptest_in_fremdem_fehler_bleibt_rot(self):
        """Nur ein SkipTest als letzte Zeile zählt als übersprungen; ein anderer Fehler beim Laden bleibt rot."""
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        os.makedirs(os.path.join(repo, tests_laufen.TESTORDNER))
        with open(os.path.join(repo, tests_laufen.TESTORDNER, "test_kaputt.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\ntry:\n    raise unittest.SkipTest('x')\nexcept unittest.SkipTest:\n    raise ValueError('kaputt')\n")
        with mock.patch.object(tests_laufen, "REPO", repo):
            e = tests_laufen.lauf("test_kaputt")
        self.assertFalse(e.ok)


class VorDemBau(unittest.TestCase):
    """tests_laufen.vor_dem_bau(): volle Suite vor dem Bau, ein schon grün getesteter Stand läuft nicht noch einmal, rot bricht ab,
    TESTS=aus schaltet ab. Startet nie echte Tests (main ist ersetzt)."""

    def setUp(self):
        """Legt den Merker für grüne Tests in einen Temp-Ordner und leert TESTS in der Umgebung."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        for patch in (mock.patch.object(tests_laufen, "MERKER", os.path.join(ordner, "build", "tests-gruen.json")),
                      mock.patch.dict(os.environ, {"TESTS": ""})):
            patch.start()
            self.addCleanup(patch.stop)

    def bauen(self, ergebnis=0, stand="s1"):
        """vor_dem_bau() mit ersetztem main (Rückgabe ergebnis) und festem Stand. Rückgabe: main-Ersatz, Ausgabe."""
        with mock.patch.object(tests_laufen, "main", return_value=ergebnis) as main, mock.patch.object(tests_laufen, "_stand", return_value=stand), \
                contextlib.redirect_stdout(io.StringIO()) as aus:
            tests_laufen.vor_dem_bau()
        return main, aus.getvalue()

    def test_gruener_stand_wird_nicht_noch_einmal_getestet(self):
        """Ein grün getesteter Stand läuft nicht noch einmal, ein geänderter schon."""
        main, _ = self.bauen()
        main.assert_called_once_with([])
        main, aus = self.bauen()
        main.assert_not_called()
        self.assertIn("schon grün getestet", aus)
        main, _ = self.bauen(stand="s2")                                  # geändert: wieder alles
        main.assert_called_once()

    def test_rot_bricht_ab_und_merkt_nichts(self):
        """Rot bricht den Bau ab (SystemExit) und merkt keinen Stand."""
        with self.assertRaises(SystemExit):
            self.bauen(ergebnis=1)
        main, _ = self.bauen()
        main.assert_called_once()

    def test_stand_aendert_sich_waehrend_des_laufs(self):
        """Ändert jemand gleichzeitig eine Datei, zählt der Lauf nicht für den neuen Stand."""
        with mock.patch.object(tests_laufen, "main", return_value=0), mock.patch.object(tests_laufen, "_stand", side_effect=["s1", "s2"]), \
                contextlib.redirect_stdout(io.StringIO()):
            tests_laufen.vor_dem_bau()
        self.assertFalse(os.path.exists(tests_laufen.MERKER))

    def test_abschaltbar(self):
        """TESTS=aus startet keine Tests und sagt das."""
        with mock.patch.dict(os.environ, {"TESTS": "aus"}):
            main, aus = self.bauen()
        main.assert_not_called()
        self.assertIn("TESTS=aus", aus)

    def test_stand_ohne_zwischenstaende(self):
        """Der Stand umfasst app/, tests/, anmeldedienst/, mobil/, die Werkzeuge im Stammordner und doku/design_pruefung.js (Tests lesen sie),
        aber nicht __pycache__ (dort merkt der Läufer seine Dauern) und keine Bauergebnisse (build, .gradle)."""
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        aenderungen = (("tests/__pycache__/tests_laufen_dauer.json", True), ("mobil/android/build/x.txt", True), ("mobil/android/.gradle/x.txt", True),
                       ("OPTIMIERUNG.md", True), ("app/server.py", False), ("tests/test_a.py", False), ("werkzeuge/bauen/web_bauen.py", False),
                       ("anmeldedienst/anmeldedienst.py", False), ("mobil/web/kern.js", False), ("compose.yaml", False),
                       ("doku/design_pruefung.js", False))
        for name, _ in aenderungen:
            os.makedirs(os.path.dirname(os.path.join(repo, name)), exist_ok=True)
            with open(os.path.join(repo, name), "w", encoding="utf-8") as f:
                f.write("a")
        with mock.patch.object(tests_laufen, "REPO", repo):
            vorher = tests_laufen._stand()
            for name, gleich in aenderungen:
                with open(os.path.join(repo, name), "a", encoding="utf-8") as f:
                    f.write("b")
                (self.assertEqual if gleich else self.assertNotEqual)(vorher, tests_laufen._stand(), name)
                vorher = tests_laufen._stand()

    def test_bauskripte_testen_vor_der_design_pruefung(self):
        """web_bauen.py, weitergabe_bauen.py und alles_bauen.py rufen die volle Suite vor dem Bau auf, vor der Design-Prüfung (die dauert länger)."""
        for name in ("werkzeuge/bauen/web_bauen.py", "werkzeuge/bauen/weitergabe_bauen.py", "alles_bauen.py"):
            pfad = os.path.join(tests_laufen.REPO, name)
            if not os.path.isfile(pfad):                                  # weitergabe_bauen.py und alles_bauen.py fehlen in der Weitergabe-Kopie
                continue
            with open(pfad, encoding="utf-8") as f:
                quelle = f.read()
            self.assertIn("tests_laufen.vor_dem_bau()", quelle, name)
            if "pruef_design.vor_dem_bau()" in quelle:
                self.assertLess(quelle.index("tests_laufen.vor_dem_bau()"), quelle.index("pruef_design.vor_dem_bau()"), name)



class Aufruf(unittest.TestCase):
    """--help zeigt die Hilfe, ein unbekannter Schalter ist ein falscher Aufruf: Beides startet nie den vollen Lauf (früher lief bei --help alles)."""

    def ohne_lauf(self, argumente):
        """Rückgabe und Ausgabe von main(argumente); ein gestarteter Lauf wäre ein Fehler."""
        aus = io.StringIO()
        with mock.patch.object(tests_laufen, "lauf", side_effect=AssertionError("Lauf gestartet")), contextlib.redirect_stdout(aus):
            return tests_laufen.main(argumente), aus.getvalue()

    def test_hilfe(self):
        for schalter in ("--help", "-h"):
            rc, text = self.ohne_lauf([schalter])
            self.assertEqual(rc, 0)
            self.assertIn("--seit", text)

    def test_unbekannter_schalter(self):
        rc, text = self.ohne_lauf(["--sei", "rest"])
        self.assertEqual(rc, 2)
        self.assertIn("--sei", text)

    def test_dateinamen_kein_filter(self):
        """Dateinamen filtern nicht: Statt still alle Tests zu starten, kommt eine klare Meldung (Rückgabe 2) mit dem Weg für eine Datei."""
        for argumente in (["test_hilfe"], ["tests/test_hilfe.py", "test_namen"], ["--seit", "main", "test_hilfe"]):
            rc, text = self.ohne_lauf(argumente)
            self.assertEqual(rc, 2, argumente)
            self.assertIn("unittest", text)
            self.assertIn(argumente[-1], text)

    def test_wert_von_seit_ist_kein_dateiname(self):
        """Der Stand hinter --seit gilt nicht als Dateiname."""
        with mock.patch.object(tests_laufen, "auswahl", return_value=([], [])):
            rc, text = self.ohne_lauf(["--seit", "rest-merge"])
        self.assertEqual(rc, 0, text)

    def test_hilfe_nennt_einzelne_datei(self):
        rc, text = self.ohne_lauf(["--help"])
        self.assertIn("py -3.15 -m unittest", text)


if __name__ == "__main__":
    unittest.main()


ROT = "import unittest\nclass R(unittest.TestCase):\n    def test_rot(self):\n        self.fail('rot')\n"
LANG = "import time, unittest\nclass L(unittest.TestCase):\n    def test_lang(self):\n        time.sleep(60)\n"


class Abbrechen(unittest.TestCase):
    """Plan 09.12. A2: --abbrechen beendet den Lauf beim ersten Teil, der auch einzeln rot ist (Kopie-Tests des Releases: Rot in Sekunden
    statt nach dem ganzen Lauf); ein Teil, der nur unter Last rot ist, bricht nichts ab."""

    def test_echter_lauf_endet_beim_ersten_rot(self):
        """Ein roter und ein langer Teil: Der lange wird beendet, der Lauf endet in Sekunden; rot ist der rote Teil."""
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        os.makedirs(os.path.join(repo, tests_laufen.TESTORDNER))
        for name, text in (("test_rot", ROT), ("test_lang", LANG)):
            with open(os.path.join(repo, tests_laufen.TESTORDNER, name + ".py"), "w", encoding="utf-8") as f:
                f.write(text)
        start = time.perf_counter()
        with mock.patch.multiple(tests_laufen, REPO=repo, GLEICHZEITIG=2):
            ergebnisse, rot, flackernd = tests_laufen.abbrechend(["test_lang", "test_rot"])
        self.assertLess(time.perf_counter() - start, 40)
        self.assertEqual(["test_rot"], [e.modul for e in rot])
        self.assertEqual([], flackernd)
        self.assertNotIn("test_lang", [e.modul for e in ergebnisse])

    def test_flackern_bricht_nicht_ab(self):
        """Unter Last rot, einzeln grün: kein Abbruch, alle Teile laufen, der Teil steht als flackernd."""
        aufrufe = []

        def lauf(modul, ordner=None, laufend=None):
            """Attrappe: test_b ist beim ersten Mal rot, danach grün."""
            aufrufe.append(modul)
            return tests_laufen.Ergebnis(modul, not (modul == "test_b" and aufrufe.count("test_b") == 1), 1, "")
        with mock.patch.object(tests_laufen, "lauf", lauf):
            ergebnisse, rot, flackernd = tests_laufen.abbrechend(["test_a", "test_b", "test_c"])
        self.assertEqual([], rot)
        self.assertEqual(["test_b"], [e.modul for e in flackernd])
        self.assertEqual({"test_a", "test_b", "test_c"}, {e.modul for e in ergebnisse})

    def test_schalter_bekannt(self):
        """--abbrechen ist ein bekannter Schalter: der Lauf startet (keine Rückgabe 2) und nimmt den abbrechenden Weg."""
        with mock.patch.object(tests_laufen, "testdateien", return_value=["test_a"]), \
                mock.patch.object(tests_laufen, "abbrechend", return_value=([tests_laufen.Ergebnis("test_a", True, 1, "")], [], [])) as weg, \
                mock.patch.object(tests_laufen.lauf_sperre, "platz", lambda name: contextlib.nullcontext()), \
                mock.patch.object(tests_laufen, "dauer_merken"), contextlib.redirect_stdout(io.StringIO()) as aus:
            self.assertEqual(0, tests_laufen.main(["--abbrechen"]))
        weg.assert_called_once()
        self.assertIn("rot: 0,", aus.getvalue())

    def test_dauern_nur_nach_abbruch_nicht_gemerkt(self):
        """Ohne --abbrechen merkt auch ein roter Lauf die Dauern (alle Teile liefen); nach einem Abbruch nicht (Teile fehlen)."""
        rot = tests_laufen.Ergebnis("test_a", False, 1, "rot")
        for argumente, gemerkt in (([], True), (["--abbrechen"], False)):
            with self.subTest(argumente), mock.patch.object(tests_laufen, "testdateien", return_value=["test_a"]), \
                    mock.patch.object(tests_laufen, "lauf", lambda *a, **k: rot), \
                    mock.patch.object(tests_laufen.lauf_sperre, "platz", lambda name: contextlib.nullcontext()), \
                    mock.patch.object(tests_laufen, "dauer_merken") as merken, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(1, tests_laufen.main(argumente))
            self.assertEqual(gemerkt, merken.called, argumente)
