# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Prüft die maschinenweite Lauf-Sperre `werkzeuge/lauf_sperre.py`: höchstens zwei schwere Läufe gleichzeitig, verwaiste Plätze werden frei,
Freigabe auch bei Ausnahme, abschaltbar. Jeder Test hat einen eigenen Ordner (LAUF_SPERRE_ORDNER), nie den gemeinsamen im Temp-Ordner."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from werkzeuge import lauf_sperre

ECHT_IM_TESTLAUF = lauf_sperre._im_testlauf


class Warten(Exception):
    """Bricht das Warten im Test ab, statt echt zu schlafen."""


class LaufSperre(unittest.TestCase):
    """platz(): Belegen, Warten, Freigeben."""

    def setUp(self):
        """Eigener Platz-Ordner, Sperre an (auch wenn der Test selbst unter unittest oder mit LAUF_SPERRE=aus läuft)."""
        self.ordner = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.dict(os.environ, {"LAUF_SPERRE_ORDNER": self.ordner}))
        os.environ.pop("LAUF_SPERRE", None)
        self.enterContext(mock.patch.object(lauf_sperre, "_im_testlauf", lambda: False))

    def belegen(self, nr: int, pid: int, name: str = "fremd", start: float | None = None):
        """Legt Platz nr wie ein anderer Lauf an."""
        with open(os.path.join(self.ordner, f"platz-{nr}.txt"), "w", encoding="utf-8") as f:
            f.write(f"{pid}\n{time.time() if start is None else start}\n{name}\n")

    def dateien(self) -> list:
        """Platz-Dateien im Ordner."""
        return sorted(os.listdir(self.ordner))

    def test_freier_platz_wird_belegt_und_freigegeben(self):
        with lauf_sperre.platz("tests_laufen"):
            self.assertEqual(self.dateien(), ["platz-1.txt"])
            with open(os.path.join(self.ordner, "platz-1.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read().split("\n")[0], str(os.getpid()))
        self.assertEqual(self.dateien(), [])

    def test_zwei_belegt_dritter_wartet_mit_meldung(self):
        self.belegen(1, os.getppid(), "pruef_design")
        self.belegen(2, os.getppid(), "tests_laufen")
        meldungen = []

        def warten(sekunden):
            """Ersatz für das Warten: bricht mit Warten ab, damit der Test die verlangte Wartezeit sieht."""
            raise Warten(sekunden)

        with self.assertRaises(Warten):
            with lauf_sperre.platz("android-bau", warten=warten, melden=meldungen.append):
                self.fail("Platz trotz zwei belegter Plätze")
        self.assertEqual(len(meldungen), 1)
        self.assertTrue(meldungen[0].startswith("warte auf Lauf-Platz (2 belegt: "), meldungen[0])
        self.assertIn("pruef_design", meldungen[0])
        self.assertIn("tests_laufen", meldungen[0])

    def test_wartender_bekommt_platz_sobald_einer_frei_wird(self):
        self.belegen(1, os.getppid())
        self.belegen(2, os.getppid())

        def warten(_sekunden):
            """Ersatz für das Warten: gibt Platz 2 frei, als wäre der andere Lauf inzwischen fertig."""
            os.remove(os.path.join(self.ordner, "platz-2.txt"))

        with lauf_sperre.platz("x", warten=warten, melden=lambda _t: None):
            self.assertEqual(self.dateien(), ["platz-1.txt", "platz-2.txt"])
        self.assertEqual(self.dateien(), ["platz-1.txt"])

    def test_toter_pid_wird_freigegeben(self):
        tot = subprocess.Popen([sys.executable, "-c", "pass"])
        tot.wait()
        self.belegen(1, os.getppid())
        self.belegen(2, tot.pid)
        with lauf_sperre.platz("x", warten=lambda _s: self.fail("gewartet trotz verwaistem Platz"), melden=lambda _t: None):
            with open(os.path.join(self.ordner, "platz-2.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read().split("\n")[0], str(os.getpid()))
        self.assertEqual(self.dateien(), ["platz-1.txt"])

    def test_zu_alter_platz_gilt_als_verwaist(self):
        # nach einem harten Abbruch kann Windows den PID neu vergeben haben
        self.belegen(1, os.getppid(), start=time.time() - lauf_sperre.PLATZ_FRIST_S - 60)
        with lauf_sperre.platz("x", warten=lambda _s: self.fail("gewartet"), melden=lambda _t: None):
            pass
        self.assertEqual(self.dateien(), [])

    def test_zwei_wartende_loeschen_keinen_neu_belegten_platz(self):
        """Rennen beim Freigeben (Befund 30.11.2026): Wartender B hat den alten, verwaisten Inhalt gelesen, inzwischen hat A den Platz neu belegt.
        B darf A's Platz weder löschen noch kurz wegbenennen (sonst legt ein dritter Lauf C in der Lücke platz-1.txt an, B's Zurückbenennen
        scheitert unter Windows still, und A läuft ohne Platz), und es bleibt keine Hilfsdatei liegen."""
        alt = f"{999999}\n{time.time() - lauf_sperre.PLATZ_FRIST_S - 60}\nalt\n"
        self.belegen(1, os.getpid(), name="A")                       # A hat den Platz gerade neu belegt
        with mock.patch("os.rename", side_effect=AssertionError("Platz wegbenannt")):
            lauf_sperre._verwaist_freigeben(os.path.join(self.ordner, "platz-1.txt"), alt)
        self.assertEqual(self.dateien(), ["platz-1.txt"])
        with open(os.path.join(self.ordner, "platz-1.txt"), encoding="utf-8") as f:
            self.assertIn("\nA\n", f.read())

    def test_freigeben_nur_mit_loesch_sperre(self):
        """Hält ein anderer Wartender gerade die Lösch-Sperre des Platzes, löscht dieser Prozess nichts; eine Lösch-Sperre, älter als
        LOESCH_SPERRE_FRIST_S, ist verwaist und wird entfernt (der nächste Versuch löscht dann den verwaisten Platz)."""
        pfad = os.path.join(self.ordner, "platz-1.txt")
        self.belegen(1, 999999, start=time.time() - lauf_sperre.PLATZ_FRIST_S - 60)
        with open(pfad, encoding="utf-8") as f:
            inhalt = f.read()
        open(pfad + lauf_sperre.LOESCH_SPERRE, "w").close()
        lauf_sperre._verwaist_freigeben(pfad, inhalt)
        self.assertEqual(self.dateien(), ["platz-1.txt", "platz-1.txt" + lauf_sperre.LOESCH_SPERRE])
        alt = time.time() - lauf_sperre.LOESCH_SPERRE_FRIST_S - 5
        os.utime(pfad + lauf_sperre.LOESCH_SPERRE, (alt, alt))
        lauf_sperre._verwaist_freigeben(pfad, inhalt)
        lauf_sperre._verwaist_freigeben(pfad, inhalt)
        self.assertEqual(self.dateien(), [])

    def test_leerer_junger_platz_gilt_als_belegt(self):
        open(os.path.join(self.ordner, "platz-1.txt"), "w").close()     # ein anderer Lauf hat angelegt, aber noch nicht geschrieben
        with lauf_sperre.platz("x", warten=lambda _s: self.fail("gewartet"), melden=lambda _t: None):
            self.assertEqual(self.dateien(), ["platz-1.txt", "platz-2.txt"])
        self.assertEqual(self.dateien(), ["platz-1.txt"])

    def test_freigabe_bei_ausnahme(self):
        with self.assertRaises(RuntimeError):
            with lauf_sperre.platz("x"):
                raise RuntimeError("Abbruch")
        self.assertEqual(self.dateien(), [])

    def test_freigabe_loescht_keinen_fremden_platz(self):
        with lauf_sperre.platz("x"):
            self.belegen(1, os.getppid())                                # Platz wurde in der Zwischenzeit verwaist erklärt und neu belegt
        self.assertEqual(self.dateien(), ["platz-1.txt"])

    def test_abschaltbar(self):
        with mock.patch.dict(os.environ, {"LAUF_SPERRE": "aus"}):
            self.belegen(1, os.getppid())
            self.belegen(2, os.getppid())
            with lauf_sperre.platz("x", warten=lambda _s: self.fail("gewartet trotz LAUF_SPERRE=aus")):
                pass

    def test_im_testlauf_kein_platz(self):
        # Tests rufen die Läufer mit Attrappen im eigenen Prozess auf; das ist kein schwerer Lauf und darf nie warten
        with mock.patch.object(lauf_sperre, "_im_testlauf", lambda: True):
            with lauf_sperre.platz("x"):
                self.assertEqual(self.dateien(), [])

    def test_vorgabe_ordner_im_temp(self):
        os.environ.pop("LAUF_SPERRE_ORDNER")
        self.assertEqual(lauf_sperre.ordner(), os.path.join(tempfile.gettempdir(), "zeiterfassung-laeufe"))

    def test_unittest_ist_testlauf(self):
        self.assertTrue(ECHT_IM_TESTLAUF())                              # dieser Test läuft selbst unter python -m unittest

    def anstellen(self, pid: int, name: str = "frueher", vor_s: float = 60):
        """Legt einen Wartenden wie ein anderer Lauf an, der seit vor_s Sekunden wartet."""
        start = time.time() - vor_s
        datei = f"{lauf_sperre.WARTE_PRAEFIX}{int(start * 1e9):020d}-{pid}.txt"
        with open(os.path.join(self.ordner, datei), "w", encoding="utf-8") as f:
            f.write(f"{pid}\n{start}\n{name}\n")
        return datei

    def test_frueher_wartender_geht_vor(self):
        """Befund 08.12.2026: Bei vielen Teams griff, wer zufällig beim Freiwerden nachsah; ein Lauf wartete 600 s ohne Test. Jetzt in der Reihe."""
        self.belegen(1, os.getppid(), "pruef_design")
        self.anstellen(os.getppid())
        meldungen = []
        with self.assertRaises(Warten):
            with lauf_sperre.platz("x", warten=lambda s: (_ for _ in ()).throw(Warten(s)), melden=meldungen.append):
                self.fail("Platz vor einem früher Wartenden")
        self.assertIn("1 vor diesem Lauf in der Reihe", meldungen[0])

    def test_toter_wartender_haelt_niemanden_auf(self):
        tot = subprocess.Popen([sys.executable, "-c", "pass"])
        tot.wait()
        datei = self.anstellen(tot.pid)
        with lauf_sperre.platz("x", warten=lambda _s: self.fail("gewartet hinter totem Wartenden"), melden=lambda _t: None):
            self.assertEqual(self.dateien(), ["platz-1.txt"])
        self.assertNotIn(datei, self.dateien())

    def test_liegengebliebener_wartender_haelt_niemanden_auf(self):
        """Ein hart beendeter Wartender (Zeitlimit des Werkzeugs) lässt seine Datei liegen; vergibt Windows die PID neu, sähe er lebend aus.
        Zählt darum nur, wer seine Datei frisch hält (WARTE_FRIST_S)."""
        datei = self.anstellen(os.getppid())
        alt = time.time() - lauf_sperre.WARTE_FRIST_S - 5
        os.utime(os.path.join(self.ordner, datei), (alt, alt))
        with lauf_sperre.platz("x", warten=lambda _s: self.fail("gewartet hinter liegengebliebenem Wartenden"), melden=lambda _t: None):
            pass
        self.assertEqual([], self.dateien())

    def test_wartender_haelt_seine_datei_frisch(self):
        self.belegen(1, os.getppid())
        self.belegen(2, os.getppid())
        frisch = []

        def warten(_sekunden):
            """Ersatz für das Warten: merkt die Änderungszeit der eigenen Wartedatei, die erst alt gemacht wird; beim zweiten Mal Abbruch."""
            pfad = next(os.path.join(self.ordner, d) for d in self.dateien() if d.startswith(lauf_sperre.WARTE_PRAEFIX))
            frisch.append(time.time() - os.path.getmtime(pfad) < lauf_sperre.WARTE_FRIST_S)
            os.utime(pfad, (0, 0))
            if len(frisch) == 2:
                raise Warten(_sekunden)

        with self.assertRaises(Warten):
            with lauf_sperre.platz("x", warten=warten, melden=lambda _t: None):
                pass
        self.assertEqual([True, True], frisch)

    def test_wartender_meldet_jede_minute(self):
        """Damit ein Agent sieht, dass der Lauf wartet und nicht hängt: Die Meldung nennt die Wartezeit und kommt je Minute neu."""
        self.belegen(1, os.getppid())
        self.belegen(2, os.getppid())
        uhr, meldungen = [1000.0], []

        def warten(sekunden):
            """Ersatz für das Warten: stellt die Uhr vor; nach drei Minuten Abbruch."""
            uhr[0] += sekunden
            if uhr[0] > 1000 + 3 * 60:
                raise Warten(sekunden)

        with mock.patch.object(lauf_sperre, "UHR", lambda: uhr[0]), self.assertRaises(Warten):
            with lauf_sperre.platz("x", warten=warten, melden=meldungen.append):
                pass
        self.assertEqual([m.rsplit("gewartet ", 1)[1] for m in meldungen], ["0 min)", "1 min)", "2 min)", "3 min)"])
        self.assertEqual([], [d for d in self.dateien() if d.startswith(lauf_sperre.WARTE_PRAEFIX)])   # Wartender abgemeldet


class Einbau(unittest.TestCase):
    """Die schweren Läufe nehmen einen Platz (Quelltext), keine eigene Kopie der Lebend-Prüfung."""

    def quelle(self, pfad: str) -> str:
        """Quelltext einer Datei im Stammordner; fehlt sie (Weitergabe-Kopie ohne Design-Prüfung und Bau), wird der Test übersprungen."""
        datei = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), pfad)
        if not os.path.isfile(datei):
            self.skipTest(f"{pfad} fehlt in dieser Kopie")
        with open(datei, encoding="utf-8") as f:
            return f.read()

    def test_laeufer_nehmen_platz(self):
        for pfad, name in (("tests_laufen.py", '"tests_laufen"'), ("pruef_design.py", '"pruef_design"'), ("alles_bauen.py", '"android-bau"')):
            self.assertIn(f"lauf_sperre.platz({name}", self.quelle(pfad), pfad)

    def test_weitergabe_kopiert_das_modul(self):
        # tests_laufen.py liegt in der Weitergabe-Kopie und bindet die Sperre ein
        self.quelle("werkzeuge/bauen/weitergabe_bauen.py")             # überspringt in der Kopie, dort fehlt das Werkzeug
        from werkzeuge.bauen import weitergabe_bauen
        self.assertIn("tests_laufen.py", weitergabe_bauen.STAMM_DATEIEN)
        self.assertIn("werkzeuge/lauf_sperre.py", weitergabe_bauen.STAMM_DATEIEN)

    def test_lebend_pruefung_nur_einmal(self):
        self.assertNotIn("def _laeuft", self.quelle("pruef_design.py"))
        self.assertIn("lauf_sperre.laeuft(", self.quelle("pruef_design.py"))


if __name__ == "__main__":
    unittest.main()
