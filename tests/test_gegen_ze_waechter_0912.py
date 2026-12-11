# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Thema „Wächter und Workflow-Vorlagen“ (Plan 09.12.2026, Team T2, Punkte A19, A20, A21).

Warum: unabhängig vom Bauteam geschrieben, nur aus dem Auftrag. A19 ein Aufruf werkzeuge/pruefen/waechter.py für Hänger-, Gate- und
Last-Wächter, der nie selbst etwas beendet; A20 Last-Wächter mit Messmodus --protokoll, Vorgaben 85 % und 4 GB bleiben;
A21 gemeinsamer Vorspann .claude/workflows/vorlagen/_vorspann.js, den workflow_neu.py beim Anlegen hinter das meta-Literal klebt.
Die Tests starten nie einen Wächter in Dauerschleife und schreiben nur in Temp-Ordner (nie in .claude/workflows/laeufe)."""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VORLAGEN_ORDNER = os.path.join(WURZEL, ".claude", "workflows", "vorlagen")
VORSPANN = os.path.join(VORLAGEN_ORDNER, "_vorspann.js")
README = os.path.join(VORLAGEN_ORDNER, "README.md")
WORKFLOW_NEU = os.path.join(WURZEL, "werkzeuge", "workflow_neu.py")
PRUEFEN = os.path.join(WURZEL, "werkzeuge", "pruefen")
WAECHTER = os.path.join(PRUEFEN, "waechter.py")
LASTWAECHTER = os.path.join(PRUEFEN, "lastwaechter.py")
RELEASE = os.path.join(WURZEL, "werkzeuge", "bauen", "release.py")
QUELLPROJEKT = os.path.isfile(RELEASE)                       # fehlt in der GitHub-Kopie wie Vorlagen und Werkzeuge
VORLAGEN = ("team", "nacharbeit", "abnahme", "release", "pruefrunde", "nachbessern-bis-leer")
URHEBER = "# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0"
WAECHTER_AUFRUF = "werkzeuge/pruefen/waechter.py"
GEMEINSAM = ("schwer", "einmalNochmal", "aufraeumen")         # gemeinsame Teile, die nur noch im Vorspann definiert werden
PFLICHTTEXTE = ("120 s", "lastwaechter.py", "85 %", "4 GB")   # Hintergrund- und Last-Wächter-Regel, die jeder Lauf seinen Agenten sagt
BEENDEN = ("taskkill", "Stop-Process", "os.kill", "TerminateProcess")   # Wächter melden nur, sie beenden nie einen fremden Prozess
META_BLOCK = re.compile(r"^export const meta = \{.*?^\}\n", re.S | re.M)
NUR_KOMMENTARE = re.compile(r"\A(?:[ \t]*(?://[^\n]*)?\n)*\Z")
PLATZHALTER = "VORLAGE_"
DIREKT_ABBRUCH = "Vorlage nicht direkt starten"
# Anführungszeichen, Backtick, ${…}, Backslash, Umbruch und der Platzhalter selbst: nichts davon darf die Kopie brechen
HEIKLE_BESCHREIBUNG = "Probe \"x\" mit `y`, ${NAME} und \\n\nzweite Zeile 'VORLAGE_NAME'"
TIMEOUT_S = 60
GRENZE_RAM_GB = 4.0                                           # ebenso für den freien RAM
GRENZE_CPU = 85.0                                             # Vorgabe aus CLAUDE.md und Auftrag; der Auftrag verbietet, neue Schwellen zu erfinden


def modul_laden(pfad: str, name: str):
    """Lädt ein Skript als Modul; erst im Test, damit eine fehlende Datei je Test rot meldet statt die ganze Datei abzubrechen."""
    spec = importlib.util.spec_from_file_location(name, pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def text_lesen(pfad: str) -> str:
    """Text einer Datei (UTF-8)."""
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def kopie_anlegen(vorlage: str, ziel: str, beschreibung: str = "Gegenprobe im Test") -> str:
    """Kopie der Vorlage über workflow_neu.py im Temp-Ordner ziel (nie das Standardziel im Haupt-Repo); Rückgabe: Text der Kopie."""
    pfad = modul_laden(WORKFLOW_NEU, "workflow_neu").workflow_neu(vorlage, f"gegen-{vorlage}", beschreibung, ziel=ziel)
    return text_lesen(pfad)


def definitionen(text: str, name: str) -> int:
    """Wie oft name als Konstante definiert wird (const name = …); Aufrufe und schwerAgent zählen nicht."""
    return len(re.findall(rf"^\s*(?:const|let|var|async function|function)\s+{name}\b(?!\w)", text, re.M))


def node_check(rumpf: str, ordner: str, name: str) -> subprocess.CompletedProcess:
    """node --check auf den Rumpf in einer async-Funktion (top-level await und return wie im Workflow-Werkzeug)."""
    pfad = os.path.join(ordner, name + ".mjs")
    with open(pfad, "w", encoding="utf-8") as f:
        f.write("async function lauf(args) {\n" + rumpf + "\n}\n")
    return subprocess.run(["node", "--check", pfad], capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_S)


@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne Workflow-Vorlagen")
class VorspannA21(unittest.TestCase):
    """A21: gemeinsame Teile stehen nur im Vorspann, jede erzeugte Kopie enthält sie genau einmal hinter dem meta-Literal."""

    def setUp(self):
        """Eigener Temp-Ordner als Ziel der Kopien."""
        self.ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ziel, True)

    def test_vorspann_liegt_bei_den_vorlagen_mit_urheberkopf(self):
        """_vorspann.js gibt es, erste Zeile ist der Urheberhinweis (als JS-Kommentar)."""
        self.assertTrue(os.path.isfile(VORSPANN), "_vorspann.js fehlt")
        self.assertTrue(text_lesen(VORSPANN).startswith("// Zeiterfassung. © 2026 David Saluda."))

    def test_vorspann_ohne_meta_export_und_platzhalter(self):
        """Der Vorspann hat kein meta (sonst zwei meta-Blöcke), kein export und keine Platzhalter (die Prüfung gehört der Vorlage)."""
        text = text_lesen(VORSPANN)
        self.assertNotIn("export", text)
        self.assertNotRegex(text, r"\bmeta\b\s*=")
        self.assertNotIn(PLATZHALTER, text)

    def test_vorspann_ohne_zufall_und_uhrzeit(self):
        """Kein Date.now, Math.random oder argloses new Date(): brächen das Fortsetzen jedes Laufs."""
        text = text_lesen(VORSPANN)
        for wort in ("Date.now", "Math.random", "new Date()"):
            self.assertNotIn(wort, text)

    def test_vorspann_definiert_die_gemeinsamen_teile_je_einmal(self):
        """schwer, einmalNochmal und aufraeumen stehen im Vorspann je genau einmal."""
        text = text_lesen(VORSPANN)
        for name in GEMEINSAM:
            self.assertEqual(definitionen(text, name), 1, name)

    def test_vorlagen_definieren_die_gemeinsamen_teile_nicht_mehr(self):
        """Keine der 6 Vorlagen definiert schwer, einmalNochmal oder aufraeumen selbst (sonst doppelt in der Kopie)."""
        for vorlage in VORLAGEN:
            text = text_lesen(os.path.join(VORLAGEN_ORDNER, vorlage + ".js"))
            for name in GEMEINSAM:
                with self.subTest(vorlage=vorlage, teil=name):
                    self.assertEqual(definitionen(text, name), 0)

    def test_vorspann_ist_keine_vorlage(self):
        """_vorspann steht nicht in vorlagen() und lässt sich nicht als Lauf anlegen."""
        self.assertTrue(os.path.isfile(VORSPANN), "_vorspann.js fehlt")       # ohne Datei wäre der Test ohne Aussage grün
        werkzeug = modul_laden(WORKFLOW_NEU, "workflow_neu")
        self.assertNotIn("_vorspann", werkzeug.vorlagen())
        with self.assertRaises(ValueError):
            werkzeug.workflow_neu("_vorspann", "gegen-vorspann", "Probe", ziel=self.ziel)
        self.assertEqual(os.listdir(self.ziel), [])

    def test_kopie_enthaelt_gemeinsame_teile_genau_einmal(self):
        """Jede Kopie definiert schwer, einmalNochmal und aufraeumen genau einmal."""
        for vorlage in VORLAGEN:
            text = kopie_anlegen(vorlage, self.ziel)
            for name in GEMEINSAM:
                with self.subTest(vorlage=vorlage, teil=name):
                    self.assertEqual(definitionen(text, name), 1)

    def test_meta_bleibt_reines_literal_ganz_oben(self):
        """Vor `export const meta` stehen nur Kommentare, der meta-Block passt genau einmal und steht vor dem Vorspann."""
        for vorlage in VORLAGEN:
            with self.subTest(vorlage):
                text = kopie_anlegen(vorlage, self.ziel)
                treffer = list(META_BLOCK.finditer(text))
                self.assertEqual(len(treffer), 1)
                self.assertRegex(text[:treffer[0].start()], NUR_KOMMENTARE)
                self.assertRegex(treffer[0].group(0), rf"name: 'gegen-{vorlage}',")
                schwer = re.search(r"^\s*const schwer\b", text, re.M)
                self.assertIsNotNone(schwer)
                self.assertLess(treffer[0].end(), schwer.start())

    def test_kopie_ohne_platzhalter_aber_mit_abbruchpruefung(self):
        """In der Kopie bleibt kein Platzhalter stehen, die Prüfung gegen den Direktstart (Vorlage ohne Namen) bleibt erhalten."""
        for vorlage in VORLAGEN:
            with self.subTest(vorlage):
                text = kopie_anlegen(vorlage, self.ziel)
                self.assertNotIn("'VORLAGE_NAME'", text)
                self.assertNotIn("'VORLAGE_BESCHREIBUNG'", text)
                self.assertIn(DIREKT_ABBRUCH, text)

    def test_kopie_nennt_die_pflichttexte(self):
        """Jede Kopie sagt ihren Agenten 120 s Wartezeit und die Last-Wächter-Regel (85 %, 4 GB, lastwaechter.py), egal ob aus Vorspann oder Vorlage."""
        for vorlage in VORLAGEN:
            text = kopie_anlegen(vorlage, self.ziel)
            for teil in PFLICHTTEXTE:
                with self.subTest(vorlage=vorlage, text=teil):
                    self.assertIn(teil, text)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_jede_kopie_besteht_node_check(self):
        """node --check auf jede Kopie (meta-Block weg wie im Workflow-Werkzeug), auch mit heikler Beschreibung."""
        for vorlage in VORLAGEN:
            for beschreibung in ("Gegenprobe", HEIKLE_BESCHREIBUNG):
                with self.subTest(vorlage=vorlage, beschreibung=beschreibung[:10]):
                    ziel = tempfile.mkdtemp(dir=self.ziel)
                    rumpf = META_BLOCK.sub("", kopie_anlegen(vorlage, ziel, beschreibung), count=1)
                    lauf = node_check(rumpf, ziel, vorlage)
                    self.assertEqual(lauf.returncode, 0, lauf.stderr[-600:])

    def test_vorlage_bleibt_unveraendert_und_vorhandene_kopie_auch(self):
        """Anlegen ändert die Vorlage nicht; eine schon vorhandene Kopie (laufender Lauf) wird nie überschrieben."""
        vorher = text_lesen(os.path.join(VORLAGEN_ORDNER, "team.js"))
        kopie = kopie_anlegen("team", self.ziel)
        self.assertEqual(text_lesen(os.path.join(VORLAGEN_ORDNER, "team.js")), vorher)
        with self.assertRaises(FileExistsError):
            kopie_anlegen("team", self.ziel, "andere Beschreibung")
        self.assertEqual(text_lesen(os.path.join(self.ziel, "gegen-team.js")), kopie)

    def test_ohne_vorspann_keine_halbe_kopie(self):
        """Fehlt der Vorspann im Vorlagen-Ordner, bricht workflow_neu ab und legt keine Datei an (eine Kopie ohne schwer() liefe erst spät auf einen Fehler)."""
        werkzeug = modul_laden(WORKFLOW_NEU, "workflow_neu")
        ordner = tempfile.mkdtemp(dir=self.ziel)
        shutil.copy(os.path.join(VORLAGEN_ORDNER, "team.js"), ordner)
        werkzeug.VORLAGEN_ORDNER = ordner
        ziel = os.path.join(self.ziel, "aus")
        with self.assertRaises((ValueError, OSError)):
            werkzeug.workflow_neu("team", "gegen-ohne", "Probe", ziel=ziel)
        self.assertFalse(os.path.exists(os.path.join(ziel, "gegen-ohne.js")))

    def test_readme_nennt_den_vorspann(self):
        """Die README der Vorlagen nennt _vorspann.js (eine Regeländerung gehört dorthin, nicht sechsmal in die Vorlagen)."""
        self.assertIn("_vorspann.js", text_lesen(README))


@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne Prüfwerkzeuge")
class WaechterA19(unittest.TestCase):
    """A19: ein Aufruf für Hänger-, Gate- und Last-Wächter; meldet nur, beendet nie selbst."""

    def test_waechter_gibt_es_mit_urheberkopf(self):
        """werkzeuge/pruefen/waechter.py liegt vor, erste Zeile ist der Urheberhinweis."""
        self.assertTrue(os.path.isfile(WAECHTER), "waechter.py fehlt")
        self.assertTrue(text_lesen(WAECHTER).startswith(URHEBER))

    def test_beendet_nie_selbst(self):
        """Kein taskkill, Stop-Process, os.kill oder TerminateProcess im Quelltext: Meldungen sind nur Hinweise."""
        text = text_lesen(WAECHTER)
        for wort in BEENDEN:
            self.assertNotIn(wort, text)

    def test_nutzt_die_drei_waechter_statt_kopie(self):
        """waechter.py baut auf haenger_waechter, gate_waechter und lastwaechter auf (keine zweite Logik daneben)."""
        text = text_lesen(WAECHTER)
        for name in ("haenger_waechter", "gate_waechter", "lastwaechter"):
            self.assertIn(name, text)

    def test_ohne_ordner_fehlermeldung_ohne_traceback(self):
        """Ohne Lauf-/Sitzungsordner: Rückgabe ungleich 0, Hinweis auf stderr, kein Traceback, keine Dauerschleife."""
        self.assertTrue(os.path.isfile(WAECHTER), "waechter.py fehlt")       # sonst meldet python selbst „can't open file“ und der Test wäre falsch grün
        lauf = subprocess.run([sys.executable, WAECHTER], capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_S, cwd=WURZEL)
        self.assertNotEqual(lauf.returncode, 0)
        self.assertNotIn("Traceback", lauf.stderr)
        self.assertTrue(lauf.stderr.strip())

    def test_hilfe_nennt_alle_drei_waechter(self):
        """--help endet sofort mit 0 und nennt Hänger, Gate und Last."""
        lauf = subprocess.run([sys.executable, WAECHTER, "--help"], capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_S, cwd=WURZEL)
        self.assertEqual(lauf.returncode, 0, lauf.stderr[-400:])
        for wort in ("Hänger", "Gate", "Last"):
            self.assertIn(wort, lauf.stdout)

    def test_workflow_neu_gibt_pfad_und_den_waechter_aufruf(self):
        """stdout ist genau der Pfad der Kopie (Aufrufer lesen ihn), der Aufruf von waechter.py steht auf stderr."""
        ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ziel, True)
        lauf = subprocess.run([sys.executable, WORKFLOW_NEU, "team", "gegen-aufruf", "Probe", "--ziel", ziel],
                              capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_S, cwd=WURZEL)
        self.assertEqual(lauf.returncode, 0, lauf.stderr[-400:])
        self.assertEqual(lauf.stdout.strip().splitlines(), [os.path.join(ziel, "gegen-aufruf.js")])
        self.assertIn(WAECHTER_AUFRUF, lauf.stderr.replace("\\", "/"))

    def test_fehler_bei_workflow_neu_ohne_waechter_aufruf(self):
        """Bei Abbruch (unbekannte Vorlage) kein Wächter-Aufruf auf stdout: es gibt keinen Lauf zu bewachen."""
        lauf = subprocess.run([sys.executable, WORKFLOW_NEU, "gibtsnicht", "gegen-x", "Probe", "--ziel", tempfile.gettempdir()],
                              capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_S, cwd=WURZEL)
        self.assertEqual(lauf.returncode, 1)
        self.assertNotIn("waechter.py", lauf.stdout + lauf.stderr)
        self.assertNotIn("Traceback", lauf.stderr)

    def test_gewaehlter_weg_aufruf_mit_sitzungsordner(self):
        """Auftrag: workflow_neu nennt den Aufruf „bzw.“ release.py startet ihn; gewählt ist der Aufruf aus workflow_neu mit dem
        Ordner subagents der Sitzung (release.py startet keinen, sonst liefe ohne Sperre je Gate-Fortsetzen ein weiterer Wächter)."""
        aufruf = modul_laden(WORKFLOW_NEU, "workflow_neu").waechter_aufruf({"CLAUDE_CODE_SESSION_ID": "sitzung-gegen"})
        self.assertIn(WAECHTER_AUFRUF, aufruf.replace("\\", "/"))
        self.assertIn(os.path.join("sitzung-gegen", "subagents"), aufruf)

    def test_readme_nennt_den_einen_aufruf(self):
        """Die README der Vorlagen nennt den einen Aufruf py -3.15 werkzeuge/pruefen/waechter.py."""
        self.assertIn("py -3.15 werkzeuge/pruefen/waechter.py", text_lesen(README))


@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne Prüfwerkzeuge")
class LastwaechterA20(unittest.TestCase):
    """A20: Vorgaben bleiben 85 % / 4 GB, Messmodus --protokoll, falsche Eingaben ohne Traceback."""

    def setUp(self):
        """Lädt den Last-Wächter als Modul."""
        self.lw = modul_laden(LASTWAECHTER, "lastwaechter")

    def test_vorgabe_cpu_bleibt_85(self):
        """Grenze ab Werk 85 %: 84,99 ist frei, 85,0 voll (keine erfundene neue Schwelle)."""
        self.assertEqual(self.lw.GRENZE, GRENZE_CPU)
        self.assertEqual(self.lw.urteil(84.99), self.lw.FREI)
        self.assertEqual(self.lw.urteil(85.0), self.lw.VOLL)

    def test_grenzwerte_der_last(self):
        """0 % und 100 % ergeben frei bzw. voll; keine vergangene Zeit ergibt 0 % statt Division durch null."""
        self.assertEqual(self.lw.urteil(0.0), self.lw.FREI)
        self.assertEqual(self.lw.urteil(100.0), self.lw.VOLL)
        self.assertEqual(self.lw.auslastung((5, 10, 10), (5, 10, 10)), 0.0)

    def test_vorgabe_ram_4_gb(self):
        """RAM-Vorgabe bleibt 4 GB (Auftrag: konfigurierbar, Vorgabe unverändert): 3,99 GB frei ist Überlast, 4,0 nicht."""
        self.assertEqual(self.lw.RAM_GRENZE_GB, GRENZE_RAM_GB)
        self.assertTrue(self.lw.ueberlast(0.0, GRENZE_RAM_GB - 0.01))
        self.assertFalse(self.lw.ueberlast(0.0, GRENZE_RAM_GB))

    def test_protokoll_modus_beschrieben(self):
        """Der Messmodus --protokoll steht in Anleitung oder Beschreibung."""
        self.assertIn("--protokoll", text_lesen(LASTWAECHTER))

    def test_erwartete_last_im_gate_getrennt(self):
        """Der eine Wächter (waechter.py, nicht lastwaechter.py) trennt erwartete Last im Gate von unerwarteter Dauerlast."""
        text = text_lesen(WAECHTER)
        self.assertIn("erwartete Last", text)
        self.assertIn("unerwartete Dauerlast", text)

    def test_doku_erwartete_last_wie_code(self):
        """README der Vorlagen und OPTIMIERUNG nennen als erwartete Last jeden Test- oder Design-Lauf (auch eines Teams), nicht nur das Gate."""
        for pfad, erwartet in ((README, "irgendwo ein Test- oder Design-Lauf"),
                               (os.path.join(WURZEL, "OPTIMIERUNG.md"), "irgendwo läuft ein Test- oder Design-Lauf")):
            with self.subTest(datei=os.path.basename(pfad)):
                text = text_lesen(pfad)
                self.assertNotIn("irgendwo die Gate-Kette", text)
                self.assertNotIn("erwartete Last im Gate (Gate-Kette läuft)", text)
                self.assertIn(erwartet, text)

    def test_falsche_messdauer_ohne_traceback(self):
        """0, negativ, nan, inf und Text als Messdauer: Rückgabe 2, kein Traceback, auch zusammen mit --protokoll."""
        for wert in ("0", "-1", "nan", "inf", "abc"):
            for vorne in ([], ["--protokoll"]):
                with self.subTest(wert=wert, protokoll=bool(vorne)):
                    lauf = subprocess.run([sys.executable, LASTWAECHTER, *vorne, "--sekunden", wert],
                                          capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_S, cwd=WURZEL)
                    self.assertEqual(lauf.returncode, self.lw.CODE_FEHLER, lauf.stdout + lauf.stderr[-300:])
                    self.assertNotIn("Traceback", lauf.stderr)

    def test_unbekannter_schalter_ohne_traceback(self):
        """Unbekannter Schalter: Rückgabe 2 mit Anleitung, kein Traceback."""
        lauf = subprocess.run([sys.executable, LASTWAECHTER, "--gibtsnicht"], capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_S, cwd=WURZEL)
        self.assertEqual(lauf.returncode, self.lw.CODE_FEHLER)
        self.assertNotIn("Traceback", lauf.stderr)


if __name__ == "__main__":
    unittest.main()
