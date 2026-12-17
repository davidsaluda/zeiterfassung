# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Probelauf des Releases (release.py --probe, Debugging 29.11.2026), unabhängig von tests/test_probelauf_debug.py geschrieben.
Prüft Grenzfälle: Probe-Schalter zusammen mit --veroeffentlichen und --ab-schritt, Reihenfolge vor dem Gate, TESTS=aus, Aufräum-Fehler,
gleiche Entscheidung wie neuigkeiten.py bei CRLF, BOM und Punkten ohne Titel, und eine echte Quelltext-Kopie (ohne ihre Tests).
Alle Befehle gegen die Attrappe aus test_release; nur im Quellprojekt (release.py und test_release.py kommen nicht in die Weitergabe)."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
IM_QUELLPROJEKT = os.path.isfile(os.path.join(WURZEL, "werkzeuge", "bauen", "release.py")) \
    and os.path.isfile(os.path.join(os.path.dirname(__file__), "test_release.py"))
if IM_QUELLPROJEKT:                                            # in der Kopie fehlen beide: dort übersprungen statt beim Import rot (Fehler c)
    sys.path.insert(0, WURZEL)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from werkzeuge.bauen import neuigkeiten, release, weitergabe_bauen
    from test_release import AUFRAEUMFEHLER, ECHTER_FEHLER, NETZ, Attrappe

HINWEISE = "# Zeiterfassung 20261231.2359\n\n## Neu\n- **Jahreswechsel.** Gilt auch am 31.12.\n"
VERSION = "20261231.2359"
URHEBER = "test_urheber"
KOPIE_TESTS = "discover"
GATE_TESTS = "tests_laufen.py"
SPAET = ("version_setzen", "alles_bauen", "commit", GATE_TESTS, "pruef_design.py", "pruefdaten.py")
NIE_IN_DER_KOPIE = ("werkzeuge/bauen/release.py", "tests/test_release.py", "docs")
FERTIGE_APPS_NEU = "py -3.15 werkzeuge/bauen/fertige_apps.py --neu"   # stellt Apps und LIESMICH.md wieder auf einen Stand


def fertige_apps_abweichend(quelle: str) -> list:
    """Fertige Apps der Quelle (weitergabe_bauen.FERTIGE_APPS), deren SHA-256 nicht in fertige-apps/LIESMICH.md steht, etwa wenn nur das
    Server-Zip neu gebaut wurde. Fehlende Dateien zählen nicht. -> Pfade relativ zur Quelle."""
    import hashlib
    liesmich = weitergabe_bauen._text_lesen(os.path.join(quelle, "fertige-apps", "LIESMICH.md"))
    abweichend = []
    for rel in weitergabe_bauen.FERTIGE_APPS:
        pfad = os.path.join(quelle, *rel.split("/"))
        if os.path.isfile(pfad):
            with open(pfad, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() not in liesmich:
                    abweichend.append(rel)
    return abweichend


def _starten(a, argv: list) -> tuple:
    """release.main mit der Attrappe a. -> (Rückgabe, Ausgabe)."""
    aus = io.StringIO()
    with mock.patch.object(release, "last_frei", lambda: False), mock.patch.object(release, "LAUFEN", a), contextlib.redirect_stdout(aus):
        code = release.main(argv)
    return code, aus.getvalue()


@unittest.skipUnless(IM_QUELLPROJEKT, "nur im Quellprojekt")
class ProbeGrenzen(unittest.TestCase):
    """main() mit Attrappe; Ziele, Ablage, Anhang und Versionshinweise im Temp-Ordner, die Probe-Kopie ist eine einzige Datei."""

    def setUp(self):
        """Temp-Ordner mit drei leeren Ziel-Repos, Anhang, Schlüssel, Versionshinweisen; quelltext_kopieren und QUELLE ersetzt."""
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        o = self.o = ordner.name
        ziele = []
        for name, zweig, repo in (("app", "main", "nutzer/app"), ("kopie", "main", "nutzer/kopie"), ("wiki", "master", None)):
            os.makedirs(os.path.join(o, name, ".git"))
            ziele.append((os.path.join(o, name), zweig, repo))
        ersatz = {"APP_REPO": ziele[0], "KOPIE": ziele[1], "WIKI": ziele[2], "ZIELE": tuple(ziele), "ABLAGE": os.path.join(o, "ablage"),
                  "NOTIZ": [None]}
        for name, wert in ersatz.items():
            p = mock.patch.object(release, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.anhang, self.notiz, self.schluessel = (os.path.join(o, n) for n in ("App.exe", "notiz.md", "keystore.properties"))
        for pfad in (self.anhang, self.schluessel):
            open(pfad, "w").close()
        with open(self.notiz, "w", encoding="utf-8") as f:
            f.write(HINWEISE)
        self.kopien = []
        for name, wert in (("quelltext_kopieren", self.kopieren), ("QUELLE", o)):
            p = mock.patch.object(weitergabe_bauen, name, wert)
            p.start()
            self.addCleanup(p.stop)
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("TESTS", None)

    def kopieren(self, ziel: str) -> None:
        """Statt der echten Kopie: eine harmlose Datei; den Ordner merken."""
        self.kopien.append(ziel)
        with open(os.path.join(ziel, "README.md"), "w", encoding="utf-8") as f:
            f.write("Kopie")

    def argv(self, *schalter: str, anhang: bool = True) -> list:
        """Befehlszeile mit Notiz, Schlüssel und (wenn anhang) einem Anhang."""
        return (["--anhang", self.anhang] if anhang else []) + ["--notiz", self.notiz, "--schluessel", self.schluessel, *schalter]

    def assertNichtsSpaetes(self, a) -> None:
        """Kein Gate, keine Version, kein Bau, kein Commit, kein Netz."""
        for wort in NETZ + SPAET:
            self.assertEqual([], a.mit(wort), wort)

    def test_probe_mit_veroeffentlichen_veroeffentlicht_nichts(self):
        """--probe gewinnt gegen --veroeffentlichen: nur Urheberkopf und Tests der Kopie, kein Gate, keine Version, kein Netz."""
        a = Attrappe()
        code, aus = _starten(a, self.argv("--probe", "--veroeffentlichen"))
        self.assertEqual(0, code, aus)
        self.assertEqual(1, len(a.mit(URHEBER)))
        self.assertEqual(1, len(a.mit(KOPIE_TESTS)))
        self.assertNichtsSpaetes(a)

    def test_probe_mit_ab_schritt_setzt_nichts_fort(self):
        """--probe mit --ab-schritt: keine echten Schritte, kein Fortschritt gelesen oder geschrieben."""
        a = Attrappe()
        code, aus = _starten(a, self.argv("--probe", "--veroeffentlichen", "--ab-schritt", "16"))
        self.assertEqual(0, code, aus)
        self.assertNichtsSpaetes(a)
        self.assertFalse(os.path.exists(release.ABLAGE))

    def test_ohne_anhang_und_ohne_probe_fehlt_anhang(self):
        """Ohne --anhang ist nur --probe erlaubt; sonst Fehler der Befehlszeile (Ausgang 2), kein Befehl gelaufen."""
        a = Attrappe()
        with self.assertRaises(SystemExit) as ende, contextlib.redirect_stderr(io.StringIO()) as fehler:
            _starten(a, self.argv(anhang=False))
        self.assertEqual(2, ende.exception.code)
        self.assertIn("--anhang", fehler.getvalue())
        self.assertEqual([], a.befehle)

    def test_probe_ohne_notiz_fehlt_notiz(self):
        """--probe braucht weiter --notiz (Ausgang 2), kein Befehl gelaufen."""
        a = Attrappe()
        with self.assertRaises(SystemExit) as ende, contextlib.redirect_stderr(io.StringIO()):
            _starten(a, ["--probe"])
        self.assertEqual(2, ende.exception.code)
        self.assertEqual([], a.befehle)

    def test_probe_laeuft_vor_dem_gate(self):
        """Mit Gate (ohne --ohne-gate): der Urheberkopf läuft vor den Tests des Gates; die Probe-Kopie entfällt im Release (Plan 16: sie läuft
        in den Prüfrunden mit --probe, im Release prüft der Schritt der Kopie-Tests die gebaute Kopie)."""
        a = Attrappe()
        code, aus = _starten(a, self.argv())
        self.assertEqual(0, code, aus)
        gate = a.befehle.index(a.mit(GATE_TESTS)[0])
        self.assertLess(a.befehle.index(a.mit(URHEBER)[0]), gate)
        self.assertEqual([], a.mit(KOPIE_TESTS))
        self.assertEqual([], self.kopien)

    def test_rote_probe_spart_das_gate(self):
        """Tests der Probe-Kopie rot (--probe): Abbruch, Gate, Version und Netz laufen gar nicht erst."""
        a = Attrappe({KOPIE_TESTS: (1, ECHTER_FEHLER)})
        code, aus = _starten(a, self.argv("--probe"))
        self.assertEqual(1, code)
        self.assertIn("Abbruch", aus)
        self.assertNichtsSpaetes(a)

    def test_tests_aus_ueberspringt_nur_die_tests_der_kopie(self):
        """TESTS=aus: keine Tests der Probe-Kopie, Urheberkopf und Sperrliste laufen trotzdem, Probe grün."""
        os.environ["TESTS"] = "AUS"                              # Groß/klein egal wie in kopie_testen
        a = Attrappe()
        code, aus = _starten(a, self.argv("--probe", anhang=False))
        self.assertEqual(0, code, aus)
        self.assertEqual([], a.mit(KOPIE_TESTS))
        self.assertEqual(1, len(a.mit(URHEBER)))
        self.assertIn("TESTS=aus", aus)
        self.assertEqual(1, len(self.kopien))

    def test_tests_aus_findet_trotzdem_die_sperrliste(self):
        """TESTS=aus schaltet die Sperrliste der Probe-Kopie nicht ab."""
        os.environ["TESTS"] = "aus"

        def mit_fund(ziel):
            """Legt im Ziel eine Datei mit einer erfundenen privaten Adresse an, die die Sperrliste finden muss."""
            with open(os.path.join(ziel, "x.md"), "w", encoding="utf-8") as f:
                f.write("Server " + ".".join(("10", "0", "0", "7")))
        with mock.patch.object(weitergabe_bauen, "quelltext_kopieren", mit_fund):
            code, aus = _starten(Attrappe(), self.argv("--probe", anhang=False))
        self.assertEqual(1, code)
        self.assertIn("Sperrliste", aus)

    def test_nur_aufraeumfehler_in_der_probe_einmal_wiederholt(self):
        """Ein Aufräum-Fehler (WinError 145) beim ersten Lauf der Kopie-Tests: genau eine Wiederholung, dann grün."""
        class ErstAufraeumfehler(Attrappe):
            """Der erste discover-Lauf scheitert nur am Aufräumen, alle weiteren sind grün."""
            def __call__(self, argv, **art):
                """Wie die Attrappe, meldet aber beim ersten Lauf der Kopie-Tests einen Aufräumfehler mit Rückgabe 1."""
                antwort = super().__call__(argv, **art)
                if KOPIE_TESTS in argv and len(self.mit(KOPIE_TESTS)) == 1:
                    return subprocess.CompletedProcess(argv, 1, AUFRAEUMFEHLER, "")
                return antwort
        a = ErstAufraeumfehler()
        code, aus = _starten(a, self.argv("--probe", anhang=False))
        self.assertEqual(0, code, aus)
        self.assertEqual(2, len(a.mit(KOPIE_TESTS)))

    def test_echter_fehler_in_der_probe_nicht_wiederholt(self):
        """Ein echter FAIL in den Kopie-Tests: Abbruch ohne Wiederholung."""
        a = Attrappe({KOPIE_TESTS: (1, ECHTER_FEHLER)})
        code, _ = _starten(a, self.argv("--probe", anhang=False))
        self.assertEqual(1, code)
        self.assertEqual(1, len(a.mit(KOPIE_TESTS)))

    def test_probe_ordner_auch_nach_gruen_weg(self):
        """Grüner Probelauf: der Wegwerf-Ordner release-probe-* ist danach gelöscht."""
        code, aus = _starten(Attrappe(), self.argv("--probe", anhang=False))
        self.assertEqual(0, code, aus)
        self.assertEqual(1, len(self.kopien))
        self.assertTrue(os.path.basename(self.kopien[0]).startswith(release.PROBE_PRAEFIX))
        self.assertFalse(os.path.exists(self.kopien[0]))

    def test_urheberkopf_im_arbeitsbaum_mit_absolutem_app_pfad(self):
        """Der Urheberkopf-Test läuft im echten Arbeitsbaum (cwd QUELLE) mit PYTHONPATH = QUELLE/app absolut, nicht relativ."""
        orte = []

        class MerktOrt(Attrappe):
            """Merkt cwd je Befehl."""
            def __call__(self, argv, **art):
                """Merkt den Arbeitsordner des Befehls und führt ihn wie die Attrappe aus."""
                orte.append(art.get("cwd"))
                return super().__call__(argv, **art)
        a = MerktOrt()
        code, aus = _starten(a, self.argv("--probe", anhang=False))
        self.assertEqual(0, code, aus)
        i = a.befehle.index(a.mit(URHEBER)[0])
        self.assertEqual(release.QUELLE, orte[i])
        self.assertEqual(os.path.join(release.QUELLE, "app"), a.umgebungen[i]["PYTHONPATH"])
        self.assertTrue(os.path.isabs(a.umgebungen[i]["PYTHONPATH"]))

    def test_kopie_tests_im_probe_ordner_mit_relativem_app_pfad(self):
        """Die Tests der Probe-Kopie laufen im Wegwerf-Ordner mit PYTHONPATH=app (die app der Kopie, nicht der Quelle)."""
        orte = []

        class MerktOrt(Attrappe):
            """Merkt cwd je Befehl."""
            def __call__(self, argv, **art):
                """Merkt den Arbeitsordner des Befehls und führt ihn wie die Attrappe aus."""
                orte.append(art.get("cwd"))
                return super().__call__(argv, **art)
        a = MerktOrt()
        code, aus = _starten(a, self.argv("--probe", anhang=False))
        self.assertEqual(0, code, aus)
        i = a.befehle.index(a.mit(KOPIE_TESTS)[0])
        self.assertEqual(self.kopien[0], orte[i])
        self.assertEqual("app", a.umgebungen[i]["PYTHONPATH"])


@unittest.skipUnless(IM_QUELLPROJEKT, "nur im Quellprojekt")
class GleichWieNeuigkeiten(unittest.TestCase):
    """Die Probe der Versionshinweise entscheidet bei jedem Grenzfall wie das echte neuigkeiten.py im Wiki-Schritt (sonst wäre sie wertlos)."""

    FAELLE = {
        "gültig": HINWEISE.encode("utf-8"),
        "nur Abschnitt": "## Neu\n- **A.** b\n".encode("utf-8"),
        "CRLF": HINWEISE.replace("\n", "\r\n").encode("utf-8"),
        "BOM mit Titel": b"\xef\xbb\xbf" + HINWEISE.encode("utf-8"),
        "BOM direkt Abschnitt": b"\xef\xbb\xbf" + "## Neu\n- **A.** b\n".encode("utf-8"),
        "ohne Abschnitt": "Neu: alles.\n".encode("utf-8"),
        "Punkt ohne fetten Titel": "## Neu\n- Nur Text.\n".encode("utf-8"),
        "Titel nur vor dem Abschnitt": "- **Vorab.** x\n\n## Neu\nNur Text.\n".encode("utf-8"),
        "Abschnitt ### statt ##": "### Neu\n- **A.** b\n".encode("utf-8"),
        "Schaltjahr-Datum im Text": "## Neu\n- **29.02.2028.** Schalttag zählt.\n".encode("utf-8"),
    }

    def test_probe_und_neuigkeiten_einig(self):
        """Für jeden Fall: Probe bricht genau dann ab, wenn neuigkeiten.main mit Ausgang 1 endet; die Probe schreibt nichts ins Wiki."""
        for name, daten in self.FAELLE.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as o, mock.patch.object(release, "NOTIZ", [None]):
                notiz, wiki = os.path.join(o, "notiz.md"), os.path.join(o, "wiki")
                os.makedirs(wiki)
                with open(notiz, "wb") as f:
                    f.write(daten)
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        release.notiz_pruefen(notiz)
                    probe_gruen = True
                except release.Abbruch:
                    probe_gruen = False
                self.assertEqual([], os.listdir(wiki))
                with contextlib.redirect_stdout(io.StringIO()):
                    echt = neuigkeiten.main(["--notiz", notiz, "--version", VERSION, "--wiki", wiki])
                self.assertEqual(echt == 0, probe_gruen, name)

    def test_gueltige_faelle_bleiben_gruen(self):
        """Gegen zu strenge Prüfung: gültig, CRLF, BOM mit Titel und Schaltjahr-Datum gehen durch."""
        for name in ("gültig", "nur Abschnitt", "CRLF", "BOM mit Titel", "Schaltjahr-Datum im Text"):
            with self.subTest(name):
                release.hinweise_format_pruefen(self.FAELLE[name].decode("utf-8"))

    def test_leere_und_null_zeichen_hinweise(self):
        """Nur Leerzeilen oder 0 Zeichen: Abbruch als „leer“, vor der Format-Prüfung."""
        for daten in (b"", b"\n\r\n  \n"):
            with self.subTest(daten), tempfile.TemporaryDirectory() as o, mock.patch.object(release, "NOTIZ", [None]):
                notiz = os.path.join(o, "notiz.md")
                with open(notiz, "wb") as f:
                    f.write(daten)
                with self.assertRaises(release.Abbruch) as fehler:
                    release.notiz_pruefen(notiz)
                self.assertIn("leer", str(fehler.exception))

    def test_format_fehler_ohne_traceback_als_abbruch(self):
        """Fehler von neuigkeiten.seite wird ein Abbruch mit der Meldung, die Notiz gilt nicht als geprüft."""
        with self.assertRaises(release.Abbruch) as fehler:
            release.hinweise_format_pruefen("Neu: alles.")
        self.assertIn("Versionshinweise", str(fehler.exception))
        self.assertIsNone(fehler.exception.__cause__)


@unittest.skipUnless(IM_QUELLPROJEKT, "nur im Quellprojekt")
class EchteProbeKopie(unittest.TestCase):
    """kopie_zusammenstellen mit der echten Quelle (ohne die Tests der Kopie): Sperrliste grün, Werkzeuge des Releases fehlen, und die
    beiden Testdateien zum Probelauf laden in der Kopie ohne release.py (Fehler c), statt beim Import rot zu werden."""

    def test_echte_kopie_sperrliste_und_import(self):
        """Echte Kopie in einen Temp-Ordner: Sperrliste ohne Treffer, release.py, test_release.py und docs fehlen, beide Probelauf-Testdateien
        laden dort und sind übersprungen. Steht schon in der Quelle eine fertige App nicht in LIESMICH.md, nennt der Test das (echter Zustand
        der Quelle, kein Fehler der Kopie); ein Treffer der Sperrliste steht mit seinem Ort in der Meldung."""
        self.assertEqual([], fertige_apps_abweichend(WURZEL), f"fertige-apps der Quelle uneinheitlich, erst {FERTIGE_APPS_NEU}")
        with tempfile.TemporaryDirectory(prefix=release.PROBE_PRAEFIX, ignore_cleanup_errors=True) as ordner:
            release.kopie_zusammenstellen(ordner)
            ausgabe = io.StringIO()
            try:
                with contextlib.redirect_stdout(ausgabe):
                    release.sperrliste_pruefen(ordner)
            except release.Abbruch as fehler:
                self.fail(f"{fehler}\n{ausgabe.getvalue()}")
            for pfad in NIE_IN_DER_KOPIE:
                self.assertFalse(os.path.exists(os.path.join(ordner, *pfad.split("/"))), pfad)
            module = [n[:-3] for n in ("test_gegen_probelauf_debug.py", "test_probelauf_debug.py")
                      if os.path.isfile(os.path.join(ordner, "tests", n))]
            self.assertIn("test_gegen_probelauf_debug", module)
            r = subprocess.run([sys.executable, "-m", "unittest", *(f"tests.{m}" for m in module)], cwd=ordner, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=120,
                               env={**os.environ, "PYTHONPATH": "app", "PYTHONDONTWRITEBYTECODE": "1"})
            self.assertEqual(0, r.returncode, r.stderr[-800:])
            self.assertIn("skipped=", r.stderr)
            self.assertNotIn("_FailedTest", r.stderr)


if __name__ == "__main__":
    unittest.main()
