# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Probelauf des Releases (release.py --probe, Debugging 29.11.2026): Die späten Schritte, an denen das Release 20261129.0537 dreimal erst nach
Version und Bau abbrach (Urheberkopf, Format der Versionshinweise, Tests der Quelltext-Kopie), laufen vorher ohne Seiteneffekte.
Alle Befehle gegen die Attrappe aus test_release; nur im Quellprojekt (release.py kommt nicht in die Weitergabe)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RELEASE = os.path.join(WURZEL, "werkzeuge", "bauen", "release.py")
IM_QUELLPROJEKT = os.path.isfile(RELEASE) and os.path.isfile(os.path.join(os.path.dirname(__file__), "test_release.py"))
if IM_QUELLPROJEKT:                                            # in der Kopie fehlen release.py und test_release.py: dort übersprungen, nie rot
    sys.path.insert(0, WURZEL)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from werkzeuge.bauen import release, weitergabe_bauen
    from test_release import NETZ, Attrappe, signatur_schluessel_ablegen

HINWEISE = "# Zeiterfassung 20261129.0900\n\n## Neu\n- **Probelauf.** Fehler fallen vor der Version auf.\n"
OHNE_ABSCHNITT = "Neu: alles."
SPAETE_SCHRITTE = ("version_setzen", "alles_bauen", "commit", "tests_laufen.py")
URHEBER = "test_urheber"
KOPIE_TESTS = "discover"
WAECHTER = "tests.test_rechenwerte"                            # Kopie-Schritt im Release: Wächter-Tests (release.KOPIE_WAECHTER)


class MitOrt(Attrappe if IM_QUELLPROJEKT else object):
    """Attrappe, die zu jedem Befehl auch den Ordner merkt (cwd)."""

    def __init__(self, *a, **k):
        """Wie Attrappe, dazu die Liste orte."""
        super().__init__(*a, **k)
        self.orte = []

    def __call__(self, argv, **art):
        """Ordner merken, dann wie Attrappe antworten."""
        self.orte.append(art.get("cwd"))
        return super().__call__(argv, **art)


@unittest.skipUnless(IM_QUELLPROJEKT, "nur im Quellprojekt")
class Probelauf(unittest.TestCase):
    """main() mit Attrappe; Ziele, Ablage und Versionshinweise im Temp-Ordner, die Kopie der Probe wird nicht wirklich gebaut."""

    def setUp(self):
        """Temp-Ordner mit Zielen, Anhang, Schlüssel und gültigen Versionshinweisen; quelltext_kopieren legt nur eine Datei an."""
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        o = self.o = ordner.name
        ziele = []
        for name, zweig, repo in (("app", "main", "nutzer/app"), ("kopie", "main", "nutzer/kopie"), ("wiki", "master", None)):
            os.makedirs(os.path.join(o, name, ".git"))
            ziele.append((os.path.join(o, name), zweig, repo))
        for name, wert in (("APP_REPO", ziele[0]), ("KOPIE", ziele[1]), ("WIKI", ziele[2]), ("ZIELE", tuple(ziele)), ("ABLAGE", os.path.join(o, "ablage"))):
            p = mock.patch.object(release, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.anhang, self.notiz, self.schluessel = (os.path.join(o, n) for n in ("App.exe", "notiz.md", "keystore.properties"))
        for pfad in (self.anhang, self.schluessel):
            open(pfad, "w").close()
        signatur_schluessel_ablegen(self, os.path.join(o, "signatur.txt"))   # Update-Signaturschlüssel (Selbst-Update)
        self.hinweise(HINWEISE)
        self.kopiert = []
        p = mock.patch.object(weitergabe_bauen, "quelltext_kopieren", self.kopieren)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(weitergabe_bauen, "QUELLE", o)    # ohne fertige-apps: nichts Echtes kopieren
        p.start()
        self.addCleanup(p.stop)
        umgebung = mock.patch.dict(os.environ)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("TESTS", None)

    def kopieren(self, ziel: str) -> None:
        """Statt der echten Kopie: eine harmlose Datei, Ordner merken."""
        self.kopiert.append(ziel)
        with open(os.path.join(ziel, "README.md"), "w", encoding="utf-8") as f:
            f.write("Kopie")

    def hinweise(self, text: str) -> None:
        """Versionshinweise schreiben."""
        with open(self.notiz, "w", encoding="utf-8") as f:
            f.write(text)

    def starten(self, a, *schalter: str, anhang: bool = True) -> tuple:
        """main mit der Attrappe. -> (Rückgabe, Ausgabe)."""
        aus = io.StringIO()
        argv = (["--anhang", self.anhang] if anhang else []) + ["--notiz", self.notiz, "--schluessel", self.schluessel, *schalter]
        with mock.patch.object(release, "last_frei", lambda: False), mock.patch.object(release, "LAUFEN", a), contextlib.redirect_stdout(aus):
            code = release.main(argv)
        return code, aus.getvalue()

    def nichts_spaetes(self, a) -> None:
        """Kein Gate, keine Version, kein Bau, kein Commit, kein Netz."""
        for wort in NETZ + SPAETE_SCHRITTE:          # NETZ gibt es nur im Quellprojekt (test_release)
            self.assertEqual([], a.mit(wort), wort)

    def test_probe_allein_ohne_anhang_gate_und_netz(self):
        """--probe braucht keine Anhänge (vor dem Bau gibt es keine): Urheberkopf und Tests der Kopie laufen, sonst nichts."""
        a = MitOrt()
        code, aus = self.starten(a, "--probe", anhang=False)
        self.assertEqual(0, code, aus)
        self.assertEqual(1, len(a.mit(URHEBER)))
        self.assertEqual(1, len(a.mit(KOPIE_TESTS)))
        self.assertEqual([], a.mit("devices"))
        self.nichts_spaetes(a)
        self.assertIn("Probelauf grün", aus)

    def test_hinweise_ohne_abschnitt_vor_dem_gate(self):
        """Fehler (b): Versionshinweise ohne „## …“ mit „- **Titel.** Text“ brechen vor allem anderen ab, in jeder Betriebsart."""
        self.hinweise(OHNE_ABSCHNITT)
        for schalter in (("--probe",), (), ("--veroeffentlichen",), ("--veroeffentlichen", "--ohne-gate")):
            a = MitOrt()
            code, aus = self.starten(a, *schalter)
            self.assertEqual(1, code, schalter)
            self.assertIn("Abschnitt", aus)
            self.assertEqual([], a.befehle, schalter)

    def test_urheberkopf_rot_vor_der_version(self):
        """Fehler (a): Der Urheberkopf-Test über den Arbeitsbaum ist rot = Abbruch vor Version und Bau, auch mit --ohne-gate."""
        a = MitOrt({URHEBER: (1, "FAILED (failures=1)")})
        code, aus = self.starten(a, "--veroeffentlichen", "--ohne-gate")
        self.assertEqual(1, code)
        self.assertEqual(release.QUELLE, a.orte[a.befehle.index(a.mit(URHEBER)[0])])
        self.nichts_spaetes(a)
        self.assertNotIn("Fortsetzen", aus)

    def test_tests_der_kopie_rot_vor_der_version(self):
        """Fehler (c): Die Tests der Quelltext-Kopie (--probe, in den Prüfrunden) sind rot = Abbruch; sie liefen im Wegwerf-Ordner außerhalb
        von Quelle und Zielen, der danach weg ist."""
        a = MitOrt({KOPIE_TESTS: (1, "FAILED (errors=1)")})
        code, aus = self.starten(a, "--probe")
        self.assertEqual(1, code)
        self.nichts_spaetes(a)
        ort = a.orte[a.befehle.index(a.mit(KOPIE_TESTS)[0])]
        self.assertEqual([ort], self.kopiert)
        self.assertFalse(os.path.exists(ort))
        for nicht in (release.QUELLE, *(z[0] for z in release.ZIELE)):
            self.assertFalse(os.path.normcase(os.path.abspath(ort)).startswith(os.path.normcase(os.path.abspath(nicht))), nicht)

    def test_kopie_mit_fertigen_apps(self):
        """Die Probe-Kopie enthält fertige-apps wie Schritt 18 (test_hilfe liest fertige-apps/LIESMICH.md; ohne sie war die Probe falsch rot)."""
        quelle = os.path.join(self.o, "quelle")
        os.makedirs(os.path.join(quelle, "fertige-apps"))
        with open(os.path.join(quelle, "fertige-apps", "LIESMICH.md"), "w", encoding="utf-8") as f:
            f.write("Apps")
        gesehen = []

        class Schaut(MitOrt):
            """Merkt beim Testlauf der Kopie, ob LIESMICH.md da ist."""
            def __call__(self, argv, **art):
                """Merkt beim Testlauf in der Kopie, ob fertige-apps/LIESMICH.md da ist, und führt den Aufruf sonst normal aus."""
                if KOPIE_TESTS in argv:
                    gesehen.append(os.path.isfile(os.path.join(art["cwd"], "fertige-apps", "LIESMICH.md")))
                return super().__call__(argv, **art)
        with mock.patch.object(weitergabe_bauen, "QUELLE", quelle):
            code, aus = self.starten(Schaut(), "--probe")
        self.assertEqual(0, code, aus)
        self.assertEqual([True], gesehen)

    def test_sperrliste_der_kopie(self):
        """Ein Treffer der Sperrliste in der Probe-Kopie bricht vor den Tests der Kopie ab."""
        def mit_fund(ziel):
            """Schreibt eine Datei mit einer privaten IP-Adresse, damit die Prüfung auf Heimnetz-Angaben anschlägt."""
            with open(os.path.join(ziel, "x.md"), "w", encoding="utf-8") as f:
                f.write("Server " + ".".join(("192", "168", "0", "5")))
        a = MitOrt()
        with mock.patch.object(weitergabe_bauen, "quelltext_kopieren", mit_fund):
            code, aus = self.starten(a, "--probe")
        self.assertEqual(1, code)
        self.assertIn("Sperrliste", aus)
        self.assertEqual([], a.mit(KOPIE_TESTS))

    def test_kopie_scheitert_als_abbruch(self):
        """SystemExit oder OSError beim Zusammenstellen der Kopie wird ein Abbruch (Meldung statt Traceback)."""
        for fehler in (SystemExit("gesperrt"), OSError("voll")):
            def scheitert(ziel, f=fehler):
                """Ersatz, der immer mit dem übergebenen Fehler scheitert."""
                raise f
            with mock.patch.object(weitergabe_bauen, "quelltext_kopieren", scheitert):
                code, aus = self.starten(MitOrt(), "--probe")
            self.assertEqual(1, code)
            self.assertIn("Abbruch:", aus)

    def test_trockenlauf_mit_probe_nummern_bleiben(self):
        """Ohne --veroeffentlichen läuft die Probe nach dem Gate mit; die Nummern des Plans bleiben (version_setzen ist Schritt 10, nach der Bausteine-Prüfung)."""
        a = MitOrt()
        code, aus = self.starten(a)
        self.assertEqual(0, code, aus)
        self.assertEqual(1, len(a.mit(URHEBER)))
        self.assertIn("10. ", next(z for z in aus.splitlines() if "version_setzen.py" in z))
        self.assertEqual([], a.mit("version_setzen"))

    def test_probe_vor_der_version(self):
        """Mit --veroeffentlichen läuft die Probe (nur Urheberkopf) vor Schritt 1 (lesende Vorbedingungen) und damit vor der Version; die
        Tests der Kopie laufen im Release erst nach ihrem Bau (Plan 16), nie in einem Wegwerf-Ordner."""
        a = MitOrt()
        code, aus = self.starten(a, "--veroeffentlichen")
        self.assertEqual(0, code, aus)
        self.assertLess(a.befehle.index(a.mit(URHEBER)[0]), a.befehle.index(a.mit("version_setzen")[0]))
        self.assertEqual([release.KOPIE[0]], [a.orte[a.befehle.index(b)] for b in a.mit(WAECHTER)])
        self.assertEqual([], self.kopiert)
        self.assertLess(a.befehle.index(a.mit(URHEBER)[0]), a.befehle.index(a.mit("devices")[0]))

    def test_fortsetzen_ohne_probe(self):
        """--ab-schritt setzt hinter dem Bau fort: dort laufen die echten Schritte, die Probe nicht."""
        os.makedirs(release.ABLAGE)
        with open(os.path.join(release.ABLAGE, release.FORTSCHRITT), "w", encoding="utf-8") as f:
            json.dump({"version": release.version_lesen(), "fertig": 15, "unveraendert": []}, f)
        a = MitOrt()
        code, aus = self.starten(a, "--veroeffentlichen", "--ohne-gate", "--ab-schritt", "16")
        self.assertEqual(0, code, aus)
        self.assertEqual([], [b for b in a.befehle if b == release.URHEBER_TEST])
        self.assertEqual([], self.kopiert)


@unittest.skipUnless(IM_QUELLPROJEKT, "nur im Quellprojekt: im Ordner ohne release.py startete der Test sich sonst immer wieder selbst")
class InDerKopie(unittest.TestCase):
    """Fehler (c) nicht selbst machen: In der Quelltext-Kopie (ohne release.py) lädt diese Datei und überspringt sich, statt beim Import rot zu werden."""

    def test_ohne_release_uebersprungen(self):
        """Diese Datei allein in einem Ordner tests/: discover endet mit 0, alle Tests von Probelauf übersprungen, kein _FailedTest."""
        with tempfile.TemporaryDirectory() as ordner:
            os.makedirs(os.path.join(ordner, "tests"))
            with open(__file__, encoding="utf-8") as quelle, open(os.path.join(ordner, "tests", os.path.basename(__file__)), "w", encoding="utf-8") as ziel:
                ziel.write(quelle.read())
            r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", os.path.basename(__file__)], cwd=ordner,
                               capture_output=True, text=True, timeout=120, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(0, r.returncode, r.stderr[-800:])
        self.assertIn("skipped=", r.stderr)
        self.assertNotIn("_FailedTest", r.stderr)


if __name__ == "__main__":
    unittest.main()
