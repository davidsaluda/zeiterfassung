# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (nur aus dem Auftrag geschrieben, ohne den Bau-Zweig zu kennen) für das Release- und Gate-Werkzeug:
(a) schnelleres Design-Gate (--gate: betroffene Seiten voll, der Rest nur als Stichprobe, gemeinsame Datei oder kein Tag -> alles),
(b) Befunde vom Release 23.11.2026 (Sperrliste als Test, Merker nur an App und Prüfwerkzeug, höchstens GATE_TEILE_HOECHSTENS Teile (am 23.11.2026: 6, seit 14.12.2026: 8), Port-Fehler einmal wiederholen),
(c) Kopie-Tests: ein reiner Aufräum-Fehler (WinError 145) wird einmal wiederholt, (d) release.py ab einem Schritt neu starten ohne neuen Bau.
Nie ein echter Chrome, nie ein echter Bau, nie Netz: Prozesse, git und Prüfsummen über die Referenzbilder laufen gegen Attrappen,
alle Ablagen liegen im Temp-Ordner. release.py und pruef_design.py gehen nicht in die Weitergabe: Fehlen sie, werden diese Klassen übersprungen."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
try:
    import pruef_design  # noqa: E402
except ImportError:                                           # in der Weitergabe nicht dabei
    pruef_design = None
try:
    from werkzeuge.bauen import release, weitergabe_bauen  # noqa: E402
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from test_release import signatur_schluessel_ablegen  # noqa: E402
except ImportError:
    release = weitergabe_bauen = signatur_schluessel_ablegen = None

# ---- Namen, die der Bau festlegt (an den Bau anpassen) ----
GATE_SCHALTER = "--gate"                                     # Schalter von pruef_design.py für das Release-Gate
STICHPROBE = ("handy-375-dunkel", "web-1280-dunkel")         # Kombinationen, in denen nicht betroffene Seiten im Gate laufen
GATE_TEILE_HOECHSTENS = 8                                    # so viele Teile (je ein Chrome) im Gate höchstens
PORT_FEHLER = "Der Prüf-Dienst startet nicht"                # Meldung eines Teils, dessen Prüf-Dienst keinen Port bekam
PORT_AUSGANG = 3                                             # Ausgang eines Teils mit PORT_FEHLER (pruef_design.mjs, eigener Ausgang statt 2 = anderer Abbruch)
WORT_VOLL, WORT_STICHPROBE = "voll", "Stichprobe"            # so nennt die Ausgabe des Gates, was voll und was als Stichprobe lief
GEAENDERT_FUNKTION = "geaenderte_dateien"                    # pruef_design: Dateien seit dem letzten Release-Tag (None = kein Tag)
STAND_FUNKTION = "_stand"                                    # pruef_design: Prüfsumme für den Merker von vor_dem_bau
AB_SCHRITT = "--ab-schritt"                                  # release.py: ab diesem Schritt (Nummer wie im Trockenlauf) neu starten
LAUFWERK = "D" + ":"                                         # zusammengesetzt: sonst träfe die Sperrliste der Weitergabe die erfundenen Pfade
AUFRAEUM_FEHLER = "OSError: [WinError 145] Das Verzeichnis ist nicht leer: '" + LAUFWERK + "\\\\tmp\\\\tmpabc\\\\a'"

SEITEN = ("woche", "monat", "jahr")                         # erfundene Auswahl für die Attrappe der Zustandsliste: 3 Seiten ...
KOMBIS = ("handy-375-dunkel", "web-1280-dunkel", "handy-390-dunkel", "web-768-dunkel")   # ... in 4 Kombinationen = 12 Läufe voll
VIELE_KOMBIS = KOMBIS + ("handy-430-dunkel", "web-1920-dunkel", "web-360-dunkel", "handy-768-dunkel", "handy-375-schrift130-dunkel", "handy-812-quer-dunkel")   # 10


def _liste_attrappe(kombis=KOMBIS):
    """Statt pruef_design._liste (node --liste): je Seite ein Zustand, jede Kombination mit allen Zuständen."""
    zustaende = {f"{s}-start": s for s in SEITEN}

    def liste(node, argumente):
        """Antwort wie pruef_design.mjs --liste, ohne Filter auszuwerten."""
        return {"zustaende": dict(zustaende), "kombis": [{"name": k, "gewaehlt": len(zustaende), "alle": len(zustaende), "bilder": True,
                                                         "rundgang": False} for k in kombis]}
    return liste


class TeilAttrappe:
    """Statt subprocess.Popen für einen Teil der Design-Prüfung: Ausgang und Ausgabe aus plan(argv, nummer); Ausgabe über stdout (PIPE) oder gedruckt."""

    def __init__(self, argv, code, text, art):
        """argv: Befehl, code/text: Antwort, art: Schlüsselwörter von Popen (stdout, text, encoding)."""
        self.args, self._code, self.returncode, self.pid = argv, code, None, 4242
        roh = art.get("text") or art.get("universal_newlines") or art.get("encoding")
        self.stdout = (io.StringIO(text) if roh else io.BytesIO(text.encode())) if art.get("stdout") == subprocess.PIPE else None
        self.stderr = (io.StringIO("") if roh else io.BytesIO(b"")) if art.get("stderr") == subprocess.PIPE else None
        if self.stdout is None and text:
            print(text, flush=True)

    def wait(self, timeout=None):
        """Ende des Teils: der geplante Ausgang."""
        self.returncode = self._code
        return self._code

    poll = wait

    def communicate(self, input=None, timeout=None):
        """Ausgabe lesen und warten."""
        self.wait()
        return (self.stdout.read() if self.stdout else None, self.stderr.read() if self.stderr else None)

    def kill(self):
        """Nichts zu beenden."""

    terminate = kill

    def __enter__(self):
        """Für with Popen(...)."""
        return self

    def __exit__(self, *fehler):
        """Für with Popen(...)."""
        self.wait()


@unittest.skipIf(pruef_design is None, "pruef_design.py fehlt (Weitergabe)")
class GateGrundlage(unittest.TestCase):
    """Wegwerf-Stammordner (HIER) mit App, Tests, Doku und Prüfwerkzeug; Merker, Sperre, Protokoll und Ablagen darin. Prozesse der Teile sind Attrappen."""

    def setUp(self):
        """Stammordner anlegen und alle Pfade von pruef_design dorthin biegen."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.hier = t.name
        for pfad, text in (("app/web/index.html", "<p>Start</p>"), ("app/web/seiten/woche.js", "function woche() {}\n"),
                           ("app/urheber.py", 'VERSION = "20261123.1730"\n'), ("app/kern/regeln.py", "QUOTE = 80\n"),
                           ("tests/test_x.py", "# Test\n"), ("README.md", "Lies mich\n"), ("doku/notiz.md", "Notiz\n"),
                           ("doku/design_pruefung.js", "// Werkzeug\n"), ("doku/design/referenz/web-1280-dunkel--woche-start.txt", "Referenz\n"),
                           ("pruef_design.py", "# Werkzeug\n"), ("werkzeuge/pruefen/pruef_design.mjs", "// Werkzeug\n"),
                           ("werkzeuge/pruefen/zustaende/woche.mjs", "// Zustand\n")):
            self.schreiben(pfad, text)
        build = os.path.join(self.hier, "build")
        os.makedirs(build)
        self.merker = os.path.join(build, "design-geprueft.json")
        for name, wert in (("HIER", self.hier), ("MERKER", self.merker), ("DAUER", os.path.join(build, "design-dauer.json")),
                           ("SPERRE", os.path.join(build, "design-lauf.lock")), ("DIENST_PROTOKOLL", os.path.join(build, "design-dienst.log")),
                           ("seiten_summen", lambda zustaende, basis=None: {s: "gleich" for s in set(zustaende.values())}),
                           ("alte_temp_ordner_loeschen", lambda ort, jetzt: None)):     # nie den echten Temp-Ordner durchsuchen (Millionen Einträge: 4 s je Test); test_pruef_design prüft es selbst
            self.flicken(pruef_design, name, wert)
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        for name in ("HO_DESIGN_TEILE", "DESIGN_PRUEFUNG"):
            os.environ.pop(name, None)

    def flicken(self, ziel, name, wert):
        """mock.patch.object für die Dauer des Tests."""
        p = mock.patch.object(ziel, name, wert)
        p.start()
        self.addCleanup(p.stop)

    def schreiben(self, pfad, text):
        """Datei im Wegwerf-Stammordner (Ordner werden angelegt)."""
        voll = os.path.join(self.hier, *pfad.split("/"))
        os.makedirs(os.path.dirname(voll), exist_ok=True)
        with open(voll, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def stand(self):
        """Prüfsumme für den Merker (STAND_FUNKTION) über den Wegwerf-Stammordner."""
        return getattr(pruef_design, STAND_FUNKTION)()

    def gate_lauf(self, geaendert, plan=None, kombis=KOMBIS):
        """pruefen([--gate]) mit Attrappen. geaendert: Antwort von GEAENDERT_FUNKTION; plan(argv, nummer) -> (Ausgang, Ausgabe) je Teil, sonst grün.
        -> (Rückgabe, Ausgabe, Befehle der Teile)."""
        teile, echt = [], subprocess.Popen

        def popen(argv, *a, **art):
            """Nur Teile der Design-Prüfung (pruef_design.mjs) sind Attrappen; alles andere läuft echt."""
            if not any("pruef_design.mjs" in str(x) for x in argv):
                return echt(argv, *a, **art)
            teile.append([str(x) for x in argv])
            code, text = (plan or (lambda b, n: (0, "Design-Prüfung Teil: 0 Befunde")))(teile[-1], len(teile))
            return TeilAttrappe(argv, code, text, art)

        aus = io.StringIO()
        with mock.patch.object(pruef_design, GEAENDERT_FUNKTION, lambda *a, **k: geaendert), \
                mock.patch.object(pruef_design, "_liste", _liste_attrappe(kombis)), \
                mock.patch.object(pruef_design.subprocess, "Popen", popen), \
                mock.patch.object(pruef_design.shutil, "which", lambda name, *a, **k: "node"), \
                mock.patch.object(pruef_design.os, "cpu_count", lambda: 32), \
                mock.patch.object(pruef_design, "_freier_speicher", lambda: 64 * 2 ** 30), \
                contextlib.redirect_stdout(aus):
            code = pruef_design.pruefen([GATE_SCHALTER])
        return code, aus.getvalue(), teile

    @staticmethod
    def kombis_der_teile(teile):
        """Alle Kombinationen, die die Teile über --kombis bekamen."""
        return {k for b in teile if "--kombis" in b for k in b[b.index("--kombis") + 1].split(",") if k}


class GateAuswahl(GateGrundlage):
    """(a) Betroffene Seiten in allen Kombinationen, alle übrigen nur in STICHPROBE; gemeinsame Datei oder kein Tag: alles."""

    def test_schalter_ist_bekannt(self):
        """--gate ist eine gültige Option ohne Wert."""
        self.assertEqual("", pruef_design.optionen_fehler([GATE_SCHALTER]))

    def test_eine_seite_geaendert_voll_rest_stichprobe(self):
        """seiten/woche.js geändert: woche voll (4 Läufe), monat und jahr je 2 (Stichprobe) = 8 statt 12; die Ausgabe nennt beides."""
        code, aus, teile = self.gate_lauf(["app/web/seiten/woche.js"])
        self.assertEqual(0, code, aus)
        self.assertTrue(teile, aus)
        voll = [z for z in aus.splitlines() if WORT_VOLL in z]
        self.assertTrue(any("woche" in z for z in voll), aus)
        self.assertFalse(any("monat" in z or "jahr" in z for z in voll if WORT_STICHPROBE not in z), aus)
        self.assertIn(WORT_STICHPROBE, aus)
        for k in STICHPROBE:
            self.assertIn(k, aus)

    def test_nur_tests_und_doku_geaendert_alles_als_stichprobe(self):
        """Nur Tests und Doku geändert: keine Seite voll, alle 3 Seiten nur in den 2 Kombinationen der Stichprobe (3 x 2 = 6 Läufe)."""
        code, aus, teile = self.gate_lauf(["tests/test_x.py", "README.md", "doku/notiz.md"])
        self.assertEqual(0, code, aus)
        self.assertIn(WORT_STICHPROBE, aus)
        self.assertEqual(set(STICHPROBE), self.kombis_der_teile(teile), aus)

    def test_gemeinsame_datei_geaendert_alles_voll(self):
        """app/web/app.css gilt für alle Seiten: alle 4 Kombinationen laufen (12 Läufe, wie ohne --gate)."""
        code, aus, teile = self.gate_lauf(["app/web/app.css"])
        self.assertEqual(0, code, aus)
        self.assertEqual(set(KOMBIS), self.kombis_der_teile(teile), aus)
        self.assertIn(WORT_VOLL, aus)

    def test_ohne_release_tag_alles_voll(self):
        """Kein Release-Tag (None): nichts lässt sich eingrenzen, alles läuft voll."""
        code, aus, teile = self.gate_lauf(None)
        self.assertEqual(0, code, aus)
        self.assertEqual(set(KOMBIS), self.kombis_der_teile(teile), aus)

    def test_auswahl_der_betroffenen_seiten(self):
        """Grundlage der Auswahl (seiten_der_aenderungen): Zustände einer Seite -> diese Seite, Tests/Doku -> keine, Python der App -> alle."""
        seiten = set(SEITEN)
        self.assertEqual({"woche"}, pruef_design.seiten_der_aenderungen(["werkzeuge/pruefen/zustaende/woche.mjs"], seiten))
        self.assertEqual({"woche", "monat"}, pruef_design.seiten_der_aenderungen(["app/web/seiten/woche.js", "app/web/seiten/monat.css"], seiten))
        self.assertEqual(set(), pruef_design.seiten_der_aenderungen(["tests/test_x.py", "README.md", "doku/notiz.md"], seiten))
        self.assertEqual(set(), pruef_design.seiten_der_aenderungen([], seiten))
        self.assertIsNone(pruef_design.seiten_der_aenderungen(["tests/test_x.py", "app/kern/regeln.py"], seiten))
        self.assertIsNone(pruef_design.seiten_der_aenderungen(["pruef_design.py"], seiten))


class GateTeileUndPort(GateGrundlage):
    """(b4) Im Gate höchstens GATE_TEILE_HOECHSTENS Teile; ein Teil mit Port-Fehler läuft genau einmal neu, Befunde nie."""

    def test_hoechstens_acht_teile(self):
        """32 Kerne und viel Speicher (heute 16 Teile, bei 10 Kombinationen 10): im Gate höchstens GATE_TEILE_HOECHSTENS."""
        code, aus, teile = self.gate_lauf(None, kombis=VIELE_KOMBIS)
        self.assertEqual(0, code, aus)
        anzahl = {b[b.index("--teil") + 1].split("/")[1] for b in teile if "--teil" in b}
        self.assertTrue(anzahl, aus)
        self.assertLessEqual(max(int(n) for n in anzahl), GATE_TEILE_HOECHSTENS, aus)
        self.assertLessEqual(len(teile), GATE_TEILE_HOECHSTENS, aus)

    def teil_anzahl(self, teile, aus):
        """Anzahl der Teile laut --teil i/n des ersten Laufs; ohne Lauf ein Fehlschlag mit der Ausgabe."""
        nummern = [b[b.index("--teil") + 1] for b in teile if "--teil" in b]
        self.assertTrue(nummern, aus)
        return int(nummern[0].split("/")[1])

    def _erster_teil_mit_port_fehler(self, wie_oft):
        """plan: Der erste Teil (und jeder Lauf mit demselben Befehl) meldet wie_oft den Port-Fehler (Ausgang PORT_AUSGANG), danach grün."""
        erster, fehler = [], [0]

        def plan(argv, nummer):
            """Port-Fehler für den Befehl des ersten Teils, solange wie_oft nicht erreicht ist."""
            if not erster:
                erster.append(argv)
            if argv == erster[0] and fehler[0] < wie_oft:
                fehler[0] += 1
                return PORT_AUSGANG, f"{PORT_FEHLER} (Port 62327)"
            return 0, "Design-Prüfung Teil: 0 Befunde"
        return plan

    def test_port_fehler_einmal_wiederholt(self):
        """Erster Teil scheitert einmal am Port: genau ein Lauf mehr als Teile, Ergebnis 0 Befunde."""
        code, aus, teile = self.gate_lauf(None, self._erster_teil_mit_port_fehler(1))
        self.assertEqual(0, code, aus)
        anzahl = self.teil_anzahl(teile, aus)
        self.assertEqual(anzahl + 1, len(teile), aus)

    def test_port_fehler_zweimal_bleibt_rot(self):
        """Zweiter Port-Fehler desselben Teils: nicht noch einmal, Ergebnis nicht grün."""
        code, aus, teile = self.gate_lauf(None, self._erster_teil_mit_port_fehler(2))
        self.assertNotEqual(0, code, aus)
        anzahl = self.teil_anzahl(teile, aus)
        self.assertEqual(anzahl + 1, len(teile), aus)

    def test_befunde_werden_nicht_wiederholt(self):
        """Ein Teil mit Befunden (Ausgang 1) läuft nicht neu: so viele Läufe wie Teile, Ergebnis 1."""
        code, aus, teile = self.gate_lauf(None, lambda b, n: (1, "Befunde: 1") if n == 1 else (0, "0 Befunde"))
        self.assertEqual(1, code, aus)
        anzahl = self.teil_anzahl(teile, aus)
        self.assertEqual(anzahl, len(teile), aus)


class GateMerker(GateGrundlage):
    """(b2) Der Merker hängt nur an App- und Prüfwerkzeug-Dateien; ein grünes Gate gilt für vor_dem_bau auch nach der neuen Version."""

    def test_tests_doku_und_version_aendern_den_stand_nicht(self):
        """Tests, README, Doku und die Versionsnummer in app/urheber.py ändern die Prüfsumme nicht."""
        vorher = self.stand()
        self.schreiben("tests/test_x.py", "# anderer Test\n")
        self.schreiben("tests/test_neu.py", "# neuer Test\n")
        self.schreiben("README.md", "Neu\n")
        self.schreiben("doku/notiz.md", "Neu\n")
        self.schreiben("app/urheber.py", 'VERSION = "20261124.0915"\n')
        self.assertEqual(vorher, self.stand())

    def test_stempeln_der_pruefversion_aendert_den_stand_nicht(self):
        """Plan 8a: Das Gate läuft auf der Prüfversion, release.py stempelt danach die echte Version; die Prüfsumme bleibt dieselbe."""
        import urheber
        self.schreiben("app/urheber.py", f'VERSION = "{urheber.PRUEFVERSION}"\n')
        vorher = self.stand()
        self.schreiben("app/urheber.py", 'VERSION = "20261124.0915"\n')
        self.assertEqual(vorher, self.stand())

    def test_app_und_pruefwerkzeug_aendern_den_stand(self):
        """Gegenprobe: Oberfläche, Python der App, Prüfwerkzeug und Zustände ändern die Prüfsumme je für sich."""
        for pfad in ("app/web/seiten/woche.js", "app/kern/regeln.py", "werkzeuge/pruefen/pruef_design.mjs", "pruef_design.py",
                     "werkzeuge/pruefen/zustaende/woche.mjs"):
            vorher = self.stand()
            self.schreiben(pfad, "// geändert " + pfad + "\n")
            self.assertNotEqual(vorher, self.stand(), pfad)

    def test_vor_dem_bau_nutzt_das_gate(self):
        """Stand ungeprüft: vor_dem_bau startet die Prüfung mit --gate (nicht den vollen Lauf von 35 Minuten)."""
        aufrufe = []
        with mock.patch.object(pruef_design, "pruefen", lambda argumente=(): aufrufe.append(list(argumente)) or 0), \
                contextlib.redirect_stdout(io.StringIO()):
            pruef_design.vor_dem_bau()
        self.assertEqual(1, len(aufrufe))
        self.assertIn(GATE_SCHALTER, aufrufe[0])

    def test_gruenes_gate_haelt_ueber_neue_version_und_tests(self):
        """Gate grün, danach neue Version (release.py setzt sie vor dem Bau) und geänderte Tests: vor_dem_bau prüft nicht noch einmal."""
        code, aus, _ = self.gate_lauf(["tests/test_x.py"])
        self.assertEqual(0, code, aus)
        self.schreiben("app/urheber.py", 'VERSION = "20261124.0915"\n')
        self.schreiben("tests/test_x.py", "# nachgebessert\n")
        with mock.patch.object(pruef_design, "pruefen", mock.Mock(side_effect=AssertionError("Gate lief noch einmal"))), \
                contextlib.redirect_stdout(io.StringIO()):
            pruef_design.vor_dem_bau()

    def test_gate_mit_gruenem_merker_startet_keinen_teil(self):
        """Merker passt zum Stand: --gate startet keinen Chrome und meldet 0 Befunde."""
        pruef_design._json_schreiben(self.merker, {"stand": self.stand(), "seiten": {}})
        code, aus, teile = self.gate_lauf(["app/web/seiten/woche.js"])
        self.assertEqual(0, code, aus)
        self.assertEqual([], teile, aus)

    def test_gate_nach_aenderung_der_app_laeuft(self):
        """Gegenprobe: Merker passt, dann ändert sich app/web: --gate startet Teile."""
        pruef_design._json_schreiben(self.merker, {"stand": self.stand(), "seiten": {}})
        self.schreiben("app/web/seiten/woche.js", "function woche() { return 1; }\n")
        code, aus, teile = self.gate_lauf(["app/web/seiten/woche.js"])
        self.assertEqual(0, code, aus)
        self.assertTrue(teile, aus)


@unittest.skipIf(weitergabe_bauen is None, "weitergabe_bauen.py fehlt (Weitergabe)")
class SperrlisteInDerSuite(unittest.TestCase):
    """(b1) Die Sperrliste der Weitergabe läuft über die Testdateien schon in der Suite, nicht erst beim Release."""

    TESTS = os.path.dirname(os.path.abspath(__file__))

    def test_sperrliste_findet_den_vornamen_in_einer_testdatei(self):
        """Gegenprobe: Der Vorname mit Genitiv-s (zusammengesetzt, damit diese Datei sauber bleibt) ist ein Fund."""
        self.assertTrue(weitergabe_bauen.zeilen_funde("tests/test_beispiel.py", ("# " + "Da" + "ves Liste\n").encode()))

    def test_testdateien_der_weitergabe_ohne_treffer(self):
        """Jede Testdatei, die in die Weitergabe geht (ohne OHNE_TESTS), hat 0 Treffer der Sperrliste."""
        funde = []
        for name in sorted(os.listdir(self.TESTS)):
            pfad = os.path.join(self.TESTS, name)
            if os.path.isfile(pfad) and name not in weitergabe_bauen.OHNE_TESTS and name.endswith((".py", ".mjs", ".js", ".json", ".md")):
                with open(pfad, "rb") as f:
                    funde += weitergabe_bauen.zeilen_funde("tests/" + name, f.read())
        self.assertEqual([], funde[:20])


class LaufAttrappe:
    """Statt subprocess.run in release.py: grün mit den erwarteten Texten; antworten(text) -> (Ausgang, Ausgabe) oder None für grün."""

    GRUEN = {"tests_laufen.py": "rot: 0, flackert: 0, übersprungen: 0,", "pruefdaten.py": " 0 Abweichungen", "pruef_design.py": "0 Befunde", "alles_bauen.py": "Gesamt: grün",
             "weitergabe_bauen.py": "keine Heimnetz-Angaben gefunden", "wiki_bilder.py": "Wiki-Bilder: 1 kopiert", "export_bilder.py": "Export-Bilder: 0 von 13 geändert", "unittest": "OK",
             "pruef_gecko.mjs": "Gecko: grün", "pruef_webkit.mjs": "WebKit: grün",   # laufen auch mit --ohne-gate
             "versionen_pruefen.py": "Fundstellen: alle gleich"}   # Bausteine: ohne Ergebnis bricht release.py ab (06.12.2026)

    def __init__(self, antworten=None):
        """antworten: Funktion (Befehl als Text, Nummer des Aufrufs mit diesem Kennwort) für Sonderfälle."""
        self.befehle, self.antworten = [], antworten

    def __call__(self, argv, **art):
        """Einen Befehl beantworten."""
        self.befehle.append([str(a) for a in argv])
        text = " ".join(self.befehle[-1])
        sonder = self.antworten and self.antworten(text, self.befehle)
        if sonder:
            return subprocess.CompletedProcess(argv, sonder[0], sonder[1], "")
        if "--cached" in argv:
            return subprocess.CompletedProcess(argv, 1, "", "")
        aus = next((t for w, t in self.GRUEN.items() if w in text), "")
        if "user.email" in text or "--format=%" in text:
            aus = "jemand@users.noreply.github.com\n"
        elif "devices" in argv:
            aus = "List of devices attached\nemulator-5554\tdevice\n\n"
        elif "credential" in argv:
            aus = "protocol=https\nhost=github.com\nusername=x\npassword=nur-ein-test-wert\n"
        elif argv[0] == "curl" and release.PAGES_DIENST in text:   # Pages ist in der neuen Version live (release.pages_pruefen)
            aus = f'const VERSION = "{release.version_lesen()}";'
        elif argv[0] == "curl":
            aus = '{"id": 7}'
        elif "status" in argv:
            aus = ""
        return subprocess.CompletedProcess(argv, 0, aus, "")

    def mit(self, wort):
        """Alle Befehle, in denen wort vorkommt."""
        return [b for b in self.befehle if any(wort in t for t in b)]


def _unittest_ausgabe(*fehler):
    """Ausgabe von unittest mit den gegebenen Fehlerblöcken (je (Art, Klasse, Methode, letzte Zeile, Ort))."""
    bloecke = "".join(f"======================================================================\n{art}: {m} ({k}.{m})\n"
                      "----------------------------------------------------------------------\nTraceback (most recent call last):\n"
                      f'  File "{LAUFWERK}\\tmp\\kopie\\tests\\test_sicherheit_sync.py", line 41, in {ort}\n    self.t.cleanup()\n{zeile}\n\n'
                      for art, k, m, zeile, ort in fehler)
    zaehler = ", ".join(f"{a}={sum(1 for f in fehler if f[0] == g)}" for g, a in (("ERROR", "errors"), ("FAIL", "failures"))
                        if any(f[0] == g for f in fehler))
    return bloecke + f"----------------------------------------------------------------------\nRan 3000 tests in 100.0s\n\nFAILED ({zaehler})\n"


AUFRAEUMEN = ("ERROR", "test_sicherheit_sync.WiederherstellenBehaeltZaehler", "test_neue_eingabe_nach_wiederherstellen_bleibt", AUFRAEUM_FEHLER, "tearDown")
ECHT_ROT = ("FAIL", "test_regeln.Quote", "test_hoechstens_80", "AssertionError: 81 != 80", "test_hoechstens_80")


@unittest.skipIf(release is None, "release.py fehlt (Weitergabe)")
class KopieTestenAufraeumen(unittest.TestCase):
    """(c) kopie_testen: Ein Lauf, der nur am Aufräumen eines Temp-Ordners scheitert (WinError 145), wird genau einmal wiederholt."""

    def setUp(self):
        """Leere Kopie im Temp-Ordner, keine Wartezeit, TESTS nicht abgeschaltet; die Ablage (Merker der grün geprüften Kopie, Plan 16) im
        Temp-Ordner, sonst überspränge ein Test die Läufe des nächsten."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ordner = os.path.join(t.name, "kopie")
        os.makedirs(self.ordner)
        for p in (mock.patch.object(release, "PAUSE", lambda s: None), mock.patch.dict(os.environ),
                  mock.patch.object(release, "ABLAGE", os.path.join(t.name, "ablage"))):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("TESTS", None)

    def laufen(self, *antworten):
        """kopie_testen mit Attrappe; die Testläufe (unittest) antworten der Reihe nach mit antworten (danach grün). -> (Attrappe, Fehler oder None)."""
        reihe = list(antworten)

        def antwort(text, befehle):
            """Nur der Testlauf in der Kopie bekommt die vorgegebenen Antworten."""
            if "unittest" in text and reihe:
                return reihe.pop(0)
            return None
        a = LaufAttrappe(antwort)
        with mock.patch.object(release, "LAUFEN", a), contextlib.redirect_stdout(io.StringIO()):
            try:
                release.kopie_testen(self.ordner)
            except release.Abbruch as fehler:
                return a, fehler
        return a, None

    def test_gruen_laeuft_einmal(self):
        """Grün beim ersten Mal: ein Testlauf."""
        a, fehler = self.laufen()
        self.assertIsNone(fehler)
        self.assertEqual(1, len(a.mit("unittest")))

    def test_nur_aufraeum_fehler_wird_einmal_wiederholt(self):
        """Nur WinError 145 im tearDown, danach grün: zwei Testläufe, kein Abbruch."""
        a, fehler = self.laufen((1, _unittest_ausgabe(AUFRAEUMEN)))
        self.assertIsNone(fehler)
        self.assertEqual(2, len(a.mit("unittest")))

    def test_aufraeum_fehler_zweimal_bricht_ab(self):
        """Zweimal nur WinError 145: Abbruch nach genau zwei Läufen (nicht endlos)."""
        a, fehler = self.laufen((1, _unittest_ausgabe(AUFRAEUMEN)), (1, _unittest_ausgabe(AUFRAEUMEN)))
        self.assertIsNotNone(fehler)
        self.assertEqual(2, len(a.mit("unittest")))

    def test_echter_fehler_mit_aufraeum_fehler_ohne_wiederholung(self):
        """Ein echter Fehlschlag neben WinError 145: sofort Abbruch, ein Lauf."""
        a, fehler = self.laufen((1, _unittest_ausgabe(AUFRAEUMEN, ECHT_ROT)))
        self.assertIsNotNone(fehler)
        self.assertEqual(1, len(a.mit("unittest")))

    def test_echter_fehler_ohne_wiederholung(self):
        """Nur ein echter Fehlschlag: Abbruch, ein Lauf."""
        a, fehler = self.laufen((1, _unittest_ausgabe(ECHT_ROT)))
        self.assertIsNotNone(fehler)
        self.assertEqual(1, len(a.mit("unittest")))


@unittest.skipIf(release is None, "release.py fehlt (Weitergabe)")
class ReleaseGateUndNeustart(unittest.TestCase):
    """(a)/(d) release.py: Design-Gate mit --gate; nach einem Abbruch nach dem Bau ab dem Schritt neu starten, ohne Bau und ohne neue Version."""

    def setUp(self):
        """Drei Ziel-Repos, Anhang, Versionshinweise und Ablage im Temp-Ordner; die Konstanten von release.py zeigen dorthin."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        o = t.name
        ziele = []
        for name, zweig, repo in (("app", "main", "nutzer/app"), ("kopie", "main", "nutzer/kopie"), ("wiki", "master", None)):
            os.makedirs(os.path.join(o, name, ".git"))
            ziele.append((os.path.join(o, name), zweig, repo))
        self.anhang, self.notiz, self.schluessel = (os.path.join(o, n) for n in ("App.exe", "notiz.md", "keystore.properties"))
        for pfad in (self.anhang, self.notiz, self.schluessel):
            with open(pfad, "w", encoding="utf-8") as f:
                f.write("Neu: alles.")
        signatur_schluessel_ablegen(self, os.path.join(o, "signatur.txt"))   # Update-Signaturschlüssel (Selbst-Update)
        with open(self.notiz, "w", encoding="utf-8") as f:       # Probelauf (29.11.2026): Format, das neuigkeiten.py fürs Wiki braucht
            f.write("## Neu\n- **Alles.** Neu.\n")
        kopie = mock.patch.object(release, "kopie_zusammenstellen", lambda ziel: None)   # Probe-Kopie nicht wirklich zusammenstellen
        kopie.start()
        self.addCleanup(kopie.stop)
        for name, wert in (("APP_REPO", ziele[0]), ("KOPIE", ziele[1]), ("WIKI", ziele[2]), ("ZIELE", tuple(ziele)),
                           ("ABLAGE", os.path.join(o, "ablage")), ("PAUSE", lambda s: None)):
            p = mock.patch.object(release, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def starten(self, attrappe, *schalter):
        """main mit Attrappe, immer --ohne-gate (nie ein echter Gate-Lauf). -> (Rückgabe, Ausgabe); SystemExit von argparse zählt als Rückgabe."""
        aus = io.StringIO()
        with mock.patch.object(release, "last_frei", lambda: False), mock.patch.object(release, "LAUFEN", attrappe), contextlib.redirect_stdout(aus), contextlib.redirect_stderr(aus):
            try:
                code = release.main(["--anhang", self.anhang, "--notiz", self.notiz, "--schluessel", self.schluessel, "--ohne-gate", *schalter])
            except SystemExit as ende:
                code = ende.code
        return code, aus.getvalue()

    def schritt_nummer(self, kennwort):
        """Nummer des ersten Schritts im Trockenlauf, dessen Text kennwort enthält, und Anzahl aller Schritte."""
        code, aus = self.starten(LaufAttrappe())
        self.assertEqual(0, code, aus)
        zeilen = [z.strip() for z in aus.splitlines() if z.strip()[:1].isdigit() and ". " in z]
        nummern = [int(z.split(".", 1)[0]) for z in zeilen]
        return next(int(z.split(".", 1)[0]) for z in zeilen if kennwort in z), max(nummern)

    def abbruch_merken(self, nummer):
        """Merker eines Laufs, der nach dem Bau bei Schritt nummer abbrach (release.py setzt nur nach einem gemerkten Abbruch fort)."""
        release.fortschritt_merken(release.version_lesen(), nummer - 1, set())

    def test_design_gate_mit_schalter(self):
        """Der Design-Teil des Gates ruft pruef_design.py mit --gate auf."""
        design = [argv for _, argv, _ in release.GATE if any("pruef_design" in str(a) for a in argv)]
        self.assertEqual(1, len(design))
        self.assertIn(GATE_SCHALTER, design[0])

    def test_ab_schritt_ohne_bau_und_ohne_neue_version(self):
        """Ab dem Schritt „weitergabe_bauen.py --app“ (Nummer aus dem Trockenlauf): kein version_setzen, kein alles_bauen, der Schritt selbst läuft,
        der Commit trägt die Version aus app/urheber.py."""
        nummer, _ = self.schritt_nummer("weitergabe_bauen.py --app")
        self.abbruch_merken(nummer)
        a = LaufAttrappe()
        code, aus = self.starten(a, "--veroeffentlichen", AB_SCHRITT, str(nummer))
        self.assertEqual(0, code, aus)
        self.assertEqual([], a.mit("version_setzen"), aus)
        self.assertEqual([], a.mit("alles_bauen"), aus)
        self.assertTrue([b for b in a.mit("weitergabe_bauen.py") if "--app" in b], aus)
        commits = [b for b in a.befehle if "commit" in b]
        self.assertTrue(commits, aus)
        self.assertTrue(all(f"Zeiterfassung {release.version_lesen()}" in b for b in commits), aus)

    def test_ab_schritt_ueberspringt_schritte_davor(self):
        """Ab dem Schritt der Kopie-Tests: die Weitergabe davor läuft nicht noch einmal."""
        nummer, _ = self.schritt_nummer("Wächter-Tests")
        self.abbruch_merken(nummer)
        a = LaufAttrappe()
        code, aus = self.starten(a, "--veroeffentlichen", AB_SCHRITT, str(nummer))
        self.assertEqual(0, code, aus)
        self.assertEqual([], a.mit("weitergabe_bauen.py"), aus)
        self.assertEqual([], a.mit("wiki_bilder.py"), aus)
        self.assertTrue(a.mit("unittest"), aus)

    def test_ab_schritt_ausserhalb_bricht_ab(self):
        """0 und eine Nummer hinter dem letzten Schritt: nicht grün, nichts gebaut, nichts gepusht."""
        _, letzte = self.schritt_nummer("weitergabe_bauen.py --app")
        for nummer in (0, letzte + 1):
            a = LaufAttrappe()
            code, aus = self.starten(a, "--veroeffentlichen", AB_SCHRITT, str(nummer))
            self.assertNotEqual(0, code, (nummer, aus))
            self.assertEqual([], a.mit("alles_bauen") + a.mit("push"), (nummer, aus))


if __name__ == "__main__":
    unittest.main()
