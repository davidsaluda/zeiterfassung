# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Prüfbericht des Releases (werkzeuge/bauen/release_bericht.py), unabhängig vom Team geschrieben: Grenzfälle bei Datum
(Jahreswechsel, Schaltjahr, kurz vor Mitternacht), leere und fehlende Eingaben (0 Bytes, keine Tests, keine Hinweise), Abbruch und Ausnahmen,
Sperrliste und kein Echo von Fehlertexten. Nur Temp-Ordner, nie der echte Berichte-Ordner, nie ein echter Lauf."""
import hashlib
import importlib
import io
import os
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
try:
    from werkzeuge.bauen import release_bericht  # noqa: E402
except ImportError:                 # Werkzeug nur am PC, nicht in der Weitergabe
    raise unittest.SkipTest("release_bericht.py fehlt (Weitergabe)")
# Beispiele für die Sperrliste zusammengesetzt, damit diese Datei selbst keinen Treffer der Sperrliste enthält
PRIVAT = "C:" + "/Users/jemand/keystore.properties"
NETZ, GERAET, MAIL = "192" + ".168.10.20", "Disk" + "station", "person" + "@beispielmail.de"
HEIM, TRESOR = "home" + ".arpa", "Claude" + "Vault"
VORGABE = "C:" + "/Vaults/Berichte"
FREMD = "D" + ":"                                             # Laufwerk ab D: trifft die Sperrliste ebenfalls

VERSION = "20261231.2359"
TESTZEILE = "12 Tests in 3 Dateien (3 Teile), rot: 0, flackert: 0, Dauer 1.0 s"
GRUEN = (f"Gate Tests: py tests_laufen.py\n{TESTZEILE}\nPrüfdatensatz: 54 Rechenwerte, 0 Abweichungen\n"
         "Design-Prüfung gesamt: 0 Befunde\n== 5. git -C C:/x/app push origin main\nRelease grün.\n")


def fest(jahr, monat, tag, stunde=12, minute=0):
    """Ersatz für datetime mit fester Uhrzeit (nur now), für Datum im Dateinamen."""
    class Fest(datetime):
        """Ersatz für datetime, dessen now die feste Zeit liefert."""
        @classmethod
        def now(cls, tz=None):
            """Liefert die feste Zeit, egal welche Zone gefragt ist."""
            return datetime(jahr, monat, tag, stunde, minute)
    return Fest


class Ordner(unittest.TestCase):
    """Gemeinsamer Temp-Ordner je Test."""

    def setUp(self):
        """Legt einen Temp-Ordner an."""
        self.tmp = tempfile.TemporaryDirectory()
        self.ordner = self.tmp.name

    def tearDown(self):
        """Räumt den Temp-Ordner weg."""
        self.tmp.cleanup()

    def datei(self, name, inhalt: bytes):
        """Datei im Temp-Ordner anlegen. -> Pfad."""
        pfad = os.path.join(self.ordner, name)
        with open(pfad, "wb") as f:
            f.write(inhalt)
        return pfad


class DatumImNamen(Ordner):
    """bericht_schreiben: Name Zeiterfassung-Release-<Version>-<JJJJ-MM-TT>.md, Datum des Laufs."""

    def schreiben(self, zeit):
        """Schreibt den Bericht mit der Uhr zeit und liefert den Dateinamen."""
        with mock.patch.object(release_bericht, "datetime", zeit):
            return os.path.basename(release_bericht.bericht_schreiben("x", VERSION, self.ordner))

    def test_silvester_kurz_vor_mitternacht_traegt_altes_jahr(self):
        self.assertEqual(self.schreiben(fest(2026, 12, 31, 23, 59)), f"Zeiterfassung-Release-{VERSION}-2026-12-31.md")

    def test_neujahr_traegt_neues_jahr(self):
        self.assertEqual(self.schreiben(fest(2027, 1, 1, 0, 0)), f"Zeiterfassung-Release-{VERSION}-2027-01-01.md")

    def test_schalttag_im_namen(self):
        self.assertEqual(self.schreiben(fest(2028, 2, 29)), f"Zeiterfassung-Release-{VERSION}-2028-02-29.md")

    def test_dritter_bericht_am_selben_tag_bekommt_zusatz_3_und_alte_bleiben(self):
        namen = [self.schreiben(fest(2026, 11, 29)) for _ in range(3)]
        self.assertEqual(namen[2], f"Zeiterfassung-Release-{VERSION}-2026-11-29-3.md")
        with open(os.path.join(self.ordner, namen[0]), encoding="utf-8") as f:
            self.assertEqual(f.read(), "x")

    def test_erstellt_im_deutschen_format(self):
        with mock.patch.object(release_bericht, "datetime", fest(2028, 2, 29, 0, 0)):
            text = release_bericht.bericht_bauen(GRUEN, VERSION, [], "", "")
        self.assertIn("Erstellt: 29.02.2028 00:00", text)


class Eingaben(Ordner):
    """bericht_bauen mit leeren, fehlenden und Grenz-Eingaben."""

    def test_leerer_anhang_hat_sha256_der_leeren_datei(self):
        leer = self.datei("leer.zip", b"")
        text = release_bericht.bericht_bauen(GRUEN, VERSION, [leer], "", "")
        self.assertIn(f"leer.zip: SHA-256 {hashlib.sha256(b'').hexdigest()}", text)

    def test_fehlender_anhang_steht_als_fehlt_ohne_pfad(self):
        text = release_bericht.bericht_bauen(GRUEN, VERSION, [os.path.join(self.ordner, "weg.apk")], "", "")
        self.assertIn("weg.apk: fehlt", text)
        self.assertNotIn(self.ordner, text)

    def test_keine_anhaenge_und_keine_hinweise(self):
        text = release_bericht.bericht_bauen(GRUEN, VERSION, [], os.path.join(self.ordner, "fehlt.md"), "")
        self.assertIn("## Anhänge\n\n- keine", text)
        self.assertIn("(nicht lesbar)", text)
        self.assertIn("## Offene Punkte (OPTIMIERUNG.md)\n\n- keine", text)

    def test_leeres_protokoll_listet_alle_pruefungen_als_nicht_geprueft(self):
        text = release_bericht.bericht_bauen("", VERSION, [], "", "")
        nicht = text.split("## Nicht geprüft")[1]
        for name in ("Tests", "Prüfdaten", "Design", "Pushes und Releases", "GitHub Pages", "Ausrollen"):
            self.assertIn(f"- {name}", nicht)
        self.assertIn("ohne Abschluss", text)
        self.assertIn("Tag: in diesem Lauf nicht gesetzt", text)

    def test_gruener_lauf_hat_tests_pruefdaten_design_nicht_unter_nicht_geprueft(self):
        nicht = release_bericht.bericht_bauen(GRUEN, VERSION, [], "", "").split("## Nicht geprüft")[1]
        for name in ("- Tests", "- Prüfdaten", "- Design\n"):
            self.assertNotIn(name, nicht)

    def test_rote_tests_stehen_im_bericht_und_ergebnis_ist_abbruch(self):
        rot = "12 Tests in 3 Dateien (3 Teile), rot: 2, flackert: 1, Dauer 1.0 s\nAbbruch: py tests_laufen.py: Ausgang 1\n"
        text = release_bericht.bericht_bauen(rot, VERSION, [], "", "")
        self.assertIn("rot: 2, flackert: 1", text)
        self.assertIn("Ergebnis: Abbruch: py tests_laufen.py: Ausgang 1", text)

    def test_null_tests_zeile_wird_gezeigt(self):
        text = release_bericht.bericht_bauen("0 Tests in 0 Dateien (0 Teile), rot: 0, flackert: 0, Dauer 0.0 s\n", VERSION, [], "", "")
        self.assertIn("0 Tests in 0 Dateien", text)

    def test_offen_am_dateiende_ohne_zeilenumbruch(self):
        text = release_bericht.bericht_bauen(GRUEN, VERSION, [], "", "## Offen\n- letzter Punkt")
        self.assertIn("- letzter Punkt", text)


class Ergebnis(unittest.TestCase):
    """ergebnis: ein Lauf, der mit „Release grün.“ endet, ist grün, auch wenn ein Unterschritt eine Zeile „Abbruch: …“ druckte."""

    def test_gruen_trotz_abbruch_zeile_eines_unterschritts(self):
        # ein Unterschritt (Ausgang 0) druckt „Abbruch: …“, release.py läuft weiter und endet grün
        protokoll = "== 3. py alles_bauen.py\nAbbruch: Hilfsprüfung übersprungen\n== 4. git tag v1\nRelease grün.\n"
        self.assertEqual(release_bericht.ergebnis(protokoll, ""), "grün")

    def test_ausnahme_von_aussen_geht_vor(self):
        self.assertEqual(release_bericht.ergebnis("Release grün.\n", "KeyboardInterrupt"), "Abbruch: KeyboardInterrupt")


class Sperrliste(unittest.TestCase):
    """Keine Heimnetz-Angaben, keine privaten Pfade oder Adressen im Bericht."""

    def test_heimnetz_pfad_und_mail_maskiert(self):
        protokoll = (f"Abbruch: Signierschlüssel fehlt: {PRIVAT} (--schluessel)\n"
                     f"verbunden mit {NETZ} und {GERAET}, Mail {MAIL}\n")
        text = release_bericht.bericht_bauen(protokoll, VERSION, [], "", "")
        for teil in (PRIVAT, NETZ, GERAET, MAIL):
            self.assertNotIn(teil, text)
        self.assertIn(release_bericht.MASKE, text)

    def test_sperrliste_auch_in_versionshinweisen_und_offen(self):
        with tempfile.TemporaryDirectory() as tmp:
            notiz = os.path.join(tmp, "n.md")
            with open(notiz, "w", encoding="utf-8") as f:
                f.write(f"- läuft auf {HEIM}\n")
            text = release_bericht.bericht_bauen(GRUEN, VERSION, [], notiz, f"## Offen\n- Ordner {TRESOR} prüfen\n")
        self.assertNotIn(HEIM, text)
        self.assertNotIn(TRESOR, text)

    def test_push_zeigt_nur_ordnernamen(self):
        text = release_bericht.bericht_bauen("== 7. git -C " + FREMD + "/geheim/tief/app-repo push origin main\nRelease grün.\n", VERSION, [], "", "")
        self.assertIn("app-repo: git push origin main: ausgeführt", text)
        self.assertNotIn(FREMD + "/geheim", text)


class MitBericht(Ordner):
    """mit_bericht: Ausgang von main bleibt, Bericht entsteht immer, Ausgabestrom wird wiederhergestellt."""

    def laufen(self, main, argv=(), version=lambda: VERSION, ordner=None):
        """main über mit_bericht ausführen, Ausgabe abgefangen. -> (Ausgang oder Ausnahme, Ausgabe)."""
        alt, sys.stdout = sys.stdout, io.StringIO()
        ziel = sys.stdout
        try:
            try:
                ergebnis = release_bericht.mit_bericht(main, list(argv), version, ordner or self.ordner)
            except BaseException as fehler:     # noqa: BLE001 - Test prüft gerade die weitergereichte Ausnahme
                ergebnis = fehler
            self.assertIs(sys.stdout, ziel, "Ausgabestrom nicht wiederhergestellt")
            return ergebnis, ziel.getvalue()
        finally:
            sys.stdout = alt

    def berichte(self):
        """Liefert die Namen der Berichte (.md) im Ordner."""
        return [n for n in os.listdir(self.ordner) if n.endswith(".md")]

    def inhalt(self):
        """Liefert den Text des ersten Berichts im Ordner."""
        with open(os.path.join(self.ordner, self.berichte()[0]), encoding="utf-8") as f:
            return f.read()

    def test_ausgang_1_bleibt_und_grund_steht_im_bericht(self):
        def main(argv):
            """Ersatz für main: meldet einen Abbruch und liefert 1."""
            print("Abbruch: Anhang fehlt: app.apk")
            return 1
        ergebnis, ausgabe = self.laufen(main)
        self.assertEqual(ergebnis, 1)
        self.assertIn("Abbruch: Anhang fehlt: app.apk", ausgabe)
        self.assertIn("Ergebnis: Abbruch: Anhang fehlt: app.apk", self.inhalt())

    def test_ausnahme_geht_weiter_und_bericht_nennt_nur_den_typ(self):
        def main(argv):
            """Ersatz für main, der mit einer Meldung voller Geheimnisse scheitert."""
            raise RuntimeError("geheim-token-123")
        ergebnis, ausgabe = self.laufen(main)
        self.assertIsInstance(ergebnis, RuntimeError)
        text = self.inhalt()
        self.assertIn("Abbruch: RuntimeError", text)
        self.assertNotIn("geheim-token-123", text)
        self.assertNotIn("geheim-token-123", ausgabe)

    def test_fehler_beim_lesen_der_version_aendert_den_ausgang_nicht(self):
        def version():
            """Ersatz für das Lesen der Version, der mit OSError scheitert."""
            raise OSError("urheber.py fehlt")
        ergebnis, ausgabe = self.laufen(lambda argv: 0, version=version)
        self.assertEqual(ergebnis, 0)
        self.assertIn("Prüfbericht nicht geschrieben: OSError", ausgabe)
        self.assertNotIn("urheber.py fehlt", ausgabe)

    def test_fehlender_ordner_aendert_den_ausgang_nicht(self):
        ergebnis, ausgabe = self.laufen(lambda argv: 0, ordner=os.path.join(self.ordner, "gibt", "es", "nicht"))
        self.assertEqual(ergebnis, 0)
        self.assertIn("Prüfbericht nicht geschrieben", ausgabe)

    def test_anhang_aus_argumenten_mit_sha256(self):
        exe = self.datei("Zeiterfassung.exe", b"\x00" * 3)
        ergebnis, _ = self.laufen(lambda argv: 0, argv=["--anhang", exe, "--notiz", "", "--veroeffentlichen"])
        self.assertEqual(ergebnis, 0)
        self.assertIn(f"Zeiterfassung.exe: SHA-256 {hashlib.sha256(b'\x00' * 3).hexdigest()}", self.inhalt())

    def test_ausgabe_ohne_zeilenumbruch_am_ende_wird_mitgeschrieben(self):
        def main(argv):
            """Ersatz für main: schreibt eine Zeile ohne Zeilenumbruch und liefert 0."""
            sys.stdout.write("Design-Prüfung gesamt: 0 Befunde")
            sys.stdout.flush()
            return 0
        self.laufen(main)
        self.assertIn("Design-Prüfung gesamt: 0 Befunde", self.inhalt())


class OrdnerAusUmgebung(unittest.TestCase):
    """ZEITERFASSUNG_BERICHTE setzt den Ordner, sonst gilt der feste Berichte-Ordner."""

    def tearDown(self):
        """Lädt release_bericht neu, damit der Ordner aus der Umgebung nicht in andere Tests wirkt."""
        importlib.reload(release_bericht)

    def test_umgebung_setzt_ordner(self):
        with mock.patch.dict(os.environ, {"ZEITERFASSUNG_BERICHTE": FREMD + "/irgendwo"}):
            self.assertEqual(importlib.reload(release_bericht).ORDNER, FREMD + "/irgendwo")

    def test_leere_umgebung_nimmt_vorgabe(self):
        with mock.patch.dict(os.environ, {"ZEITERFASSUNG_BERICHTE": ""}):
            self.assertEqual(importlib.reload(release_bericht).ORDNER, VORGABE)


if __name__ == "__main__":
    unittest.main()
