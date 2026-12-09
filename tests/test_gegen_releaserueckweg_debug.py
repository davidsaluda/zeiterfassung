# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (unabhängig vom Team geschrieben, nur aus dem Auftrag) zu Debugging 29.11.2026: Prüfsummen in den Release-Hinweisen,
Dauer je Release-Schritt (release.py) und Rückweg des Servers (Docker) mit einem Befehl (zeiterfassung_zurueck.py).
Grenzfälle: Jahreswechsel und Schaltjahr bei Kopie-Namen und Zeitstempeln, 0 Sekunden, Mitternacht, leere Anhänge, Rückgabecodes,
Fehler ohne Echo der Adresse. Nie ein echter Server, nie Netz: alles im Temp-Ordner mit Attrappen. release.py und das Rückweg-Skript
gehen nicht in die Weitergabe: fehlen sie, werden diese Klassen übersprungen."""
import contextlib
import hashlib
import http.client
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
try:
    from werkzeuge.bauen import release  # noqa: E402
except ImportError:                                           # in der Weitergabe nicht dabei
    release = None
try:
    from werkzeuge.bauen import zeiterfassung_zurueck as zurueck  # noqa: E402
except ImportError:
    zurueck = None

ADRESSE = "https://zeit.beispiel"                             # erfunden, nur in Attrappen
ALT, NEU = "20261231.2359", "20270101.0001"                   # Rückweg über den Jahreswechsel
NEUSTART = ["neustart-gegen"]
LOG = ["log-gegen"]


def anlegen(wurzel: str, dateien: dict) -> None:
    """dateien (relativer Pfad -> Text) unter wurzel anlegen."""
    for rel, text in dateien.items():
        pfad = os.path.join(wurzel, *rel.split("/"))
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(text)


def urheber(version: str) -> str:
    """Inhalt einer app/urheber.py mit version."""
    return f'VERSION = "{version}"\n'


class FesteZeit(datetime):
    """datetime, dessen now() einen festen Zeitpunkt liefert (Klassenattribut jetzt)."""
    jetzt = datetime(2026, 12, 31, 23, 59, 59)

    @classmethod
    def now(cls, tz=None):
        """Den festen Zeitpunkt liefern."""
        return cls.jetzt


@unittest.skipUnless(release, "release.py fehlt (Weitergabe)")
class GegenRelease(unittest.TestCase):
    """Prüfsummen und Zeitdatei von release.py, ABLAGE im Temp-Ordner."""

    def setUp(self):
        """Temp-Ordner als ABLAGE, Uhr fest auf 0 Sekunden Dauer."""
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(release, "ABLAGE", os.path.join(self.tmp.name, "ablage")),
                  mock.patch.object(release, "UHR", lambda: 100.0)):
            p.start()
            self.addCleanup(p.stop)

    def datei(self, name: str, inhalt: bytes) -> str:
        """Datei im Temp-Ordner anlegen. -> Pfad."""
        pfad = os.path.join(self.tmp.name, name)
        with open(pfad, "wb") as f:
            f.write(inhalt)
        return pfad

    def body(self, anhaenge: list, notiz: str = "Neu: Größere Übersicht.") -> str:
        """Körper des Entwurfs lesen (muss gültiges JSON sein). -> body."""
        pfad = release.release_koerper("nutzer/app", NEU, self.datei("notiz.md", notiz.encode("utf-8")), anhaenge)
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)["body"]

    def zeiten(self) -> list:
        """Zeilen der Zeitdatei als Spaltenlisten; prüft nebenbei: kein \\r."""
        with open(os.path.join(release.ABLAGE, release.ZEITEN), "rb") as f:
            roh = f.read()
        self.assertNotIn(b"\r", roh)
        return [z.split("\t") for z in roh.decode("utf-8").splitlines()]

    def test_summen_im_koerper_gleich_sha256sums(self):
        """Dieselben Anhänge: Zeilen im Abschnitt Prüfsummen = Inhalt von SHA256SUMS."""
        anhaenge = [self.datei("Zeiterfassung.exe", b"exe"), self.datei("Zeiterfassung.apk", b"apk")]
        with open(release.summen_schreiben(anhaenge), encoding="utf-8") as f:
            summen = f.read().splitlines()
        text = self.body(anhaenge + [os.path.join(release.ABLAGE, release.SUMMEN)])
        for zeile in summen:
            self.assertIn(zeile, text)

    def test_leerer_anhang_hat_summe_der_leeren_datei(self):
        """0 Byte: SHA-256 der leeren Eingabe."""
        text = self.body([self.datei("leer.zip", b"")])
        self.assertIn(f"{hashlib.sha256(b'').hexdigest()}  leer.zip", text)

    def test_umlaute_der_notiz_bleiben(self):
        """Notiz mit Umlauten bleibt vorn unverändert, Abschnitt dahinter."""
        text = self.body([self.datei("a.exe", b"x")])
        self.assertTrue(text.startswith("Neu: Größere Übersicht."))
        self.assertLess(text.index("Neu:"), text.index("Prüfsummen"))

    def test_nur_sha256sums_als_anhang_kein_abschnitt(self):
        """Ist SHA256SUMS der einzige Anhang, gibt es nichts aufzuführen."""
        summen = self.datei(release.SUMMEN, b"")
        self.assertNotIn("Prüfsummen", self.body([summen]))

    def test_null_sekunden_als_0_0(self):
        """Ein Schritt ohne messbare Dauer steht mit 0.0 in der Datei."""
        release.gemessen("leer", lambda: None)
        self.assertEqual("0.0", self.zeiten()[0][1])

    def test_zeitstempel_silvester_kurz_vor_mitternacht(self):
        """23:59:59 am 31.12.: Minute ohne Sekunden, altes Jahr."""
        with mock.patch.object(release, "datetime", FesteZeit):
            release.gemessen("x", lambda: None)
        self.assertEqual("2026-12-31 23:59", self.zeiten()[0][0])

    def test_zeitstempel_schalttag(self):
        """29.02.2028 00:00 wird so geschrieben."""
        with mock.patch.object(FesteZeit, "jetzt", datetime(2028, 2, 29, 0, 0)), mock.patch.object(release, "datetime", FesteZeit):
            release.gemessen("x", lambda: None)
        self.assertEqual("2028-02-29 00:00", self.zeiten()[0][0])

    def test_abbruch_durch_tastatur_gemessen_und_weitergereicht(self):
        """Strg+C im Schritt: Zeile steht trotzdem, KeyboardInterrupt läuft weiter."""
        def stopp():
            """Abbruch von Hand."""
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            release.gemessen("stopp", stopp)
        self.assertEqual("stopp", self.zeiten()[0][2])

    def test_abbruch_kennt_schrittnummer(self):
        """Mit Messung behält der Abbruch seine Schrittnummer (für --ab-schritt)."""
        def rot():
            """Roter Schritt."""
            raise release.Abbruch("rot")
        with self.assertRaises(release.Abbruch) as fall, contextlib.redirect_stdout(io.StringIO()):
            release.ausfuehren([("a", lambda: None), ("b", rot), ("c", lambda: None)], 7)
        self.assertEqual(8, fall.exception.schritt)
        self.assertEqual(["7. a", "8. b"], [z[2] for z in self.zeiten()])

    def test_rotes_gate_misst_keine_spaeteren_teile(self):
        """Der erste rote Gate-Teil hat eine Zeile, die Teile danach laufen und stehen nicht."""
        def laufen(argv, **_):
            """Jeder Teil rot."""
            return subprocess.CompletedProcess(argv, 1, "", "rot")
        with mock.patch.object(release, "LAUFEN", laufen), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(release.Abbruch):
            release.gate()
        self.assertEqual([f"Gate {release.GATE[0][0]}"], [z[2] for z in self.zeiten()])


@unittest.skipUnless(zurueck, "zeiterfassung_zurueck.py fehlt (Weitergabe)")
class GegenRueckweg(unittest.TestCase):
    """zeiterfassung_zurueck.main gegen einen Server-Ordner im Temp-Ordner."""

    def setUp(self):
        """Server-Ordner mit neuer Fassung und Rückweg-Kopien über den Jahreswechsel."""
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = os.path.join(self.tmp.name, "server")
        anlegen(self.server, {"app/urheber.py": urheber(NEU), "app/neu.js": "neu", "anmeldedienst/a.py": "neu", "data/zeiterfassung.db": "db",
                              "rueckweg-20261231/app/urheber.py": urheber(ALT), "rueckweg-20261231/anmeldedienst/a.py": "alt",
                              "rueckweg-20261130/app/urheber.py": urheber("20261130.1000")})
        self.umgebung = {zurueck.ORDNER: self.server, zurueck.ADRESSE: ADRESSE + "/", zurueck.NEUSTART: json.dumps(NEUSTART),
                         zurueck.LOG: json.dumps(LOG)}
        self.befehle, self.abrufe, self.pausen = [], [], []
        self.log_aus, self.log_fehler, self.robocopy = "Dienst läuft\n", "", {}
        self.status = [200]
        self.fehlt = set()

    def laufen(self, argv, **_):
        """Attrappe für subprocess.run: robocopy kopiert die Version mit, Befehle aus self.fehlt gibt es nicht."""
        self.befehle.append(list(argv))
        if argv[0] in self.fehlt:
            raise FileNotFoundError(2, "nicht gefunden", argv[0])
        if argv[0] == "robocopy":
            code = self.robocopy.get(os.path.basename(argv[2]), 1)
            quelle = os.path.join(argv[1], "urheber.py")
            if code < 8 and os.path.isfile(quelle):
                with open(quelle, encoding="utf-8") as q, open(os.path.join(argv[2], "urheber.py"), "w", encoding="utf-8") as z:
                    z.write(q.read())
            return subprocess.CompletedProcess(argv, code, "", "")
        if argv == LOG:
            return subprocess.CompletedProcess(argv, 0, self.log_aus, self.log_fehler)
        return subprocess.CompletedProcess(argv, 0, "", "")

    def abrufen(self, adresse, **_):
        """Attrappe für urlopen: nächster Status aus self.status (der letzte bleibt), Ausnahmen werden geworfen."""
        self.abrufe.append(adresse)
        wert = self.status.pop(0) if len(self.status) > 1 else self.status[0]
        if isinstance(wert, BaseException):
            raise wert
        antwort = mock.MagicMock()
        antwort.__enter__.return_value.status = wert
        return antwort

    def starten(self, *schalter, umgebung=None, echt_abrufen=False) -> tuple:
        """main mit Attrappen. -> (Rückgabe, Ausgabe); Ausgabe enthält nie Adresse oder Server-Pfad."""
        aus = io.StringIO()
        flicken = [mock.patch.dict(os.environ, self.umgebung if umgebung is None else umgebung, clear=True),
                   mock.patch.object(zurueck, "LAUFEN", self.laufen), mock.patch.object(zurueck, "PAUSE", self.pausen.append)]
        if not echt_abrufen:
            flicken.append(mock.patch.object(zurueck, "ABRUFEN", self.abrufen))
        with contextlib.ExitStack() as stapel, contextlib.redirect_stdout(aus):
            for f in flicken:
                stapel.enter_context(f)
            code = zurueck.main(list(schalter))
        text = aus.getvalue()
        self.assertNotIn("zeit.beispiel", text)
        self.assertNotIn(self.tmp.name, text)
        return code, text

    def test_jahreswechsel_neueste_kopie_gewinnt(self):
        """rueckweg-20261231 vor rueckweg-20261130; mit rueckweg-20270101 gewinnt 2027."""
        anlegen(self.server, {"rueckweg-20270101/app/urheber.py": urheber("20270101.0000")})
        self.assertEqual("rueckweg-20270101", os.path.basename(zurueck.neueste_kopie(self.server)))

    def test_schalttag_kopie_erkannt(self):
        """rueckweg-20280229 ist ein gültiger Name und neuer als 2026."""
        anlegen(self.server, {"rueckweg-20280229/app/urheber.py": urheber("20280229.1200")})
        self.assertEqual("rueckweg-20280229", os.path.basename(zurueck.neueste_kopie(self.server)))

    def test_fremde_namen_ignoriert(self):
        """rueckweg-20991231-alt, rueckweg-2099123 und eine Datei rueckweg-20991230 zählen nicht."""
        anlegen(self.server, {"rueckweg-20991231-alt/app/urheber.py": urheber("1"), "rueckweg-2099123/app/urheber.py": urheber("2")})
        with open(os.path.join(self.server, "rueckweg-20991230"), "w") as f:
            f.write("keine Kopie")
        self.assertEqual("rueckweg-20261231", os.path.basename(zurueck.neueste_kopie(self.server)))

    def test_bestaetigt_mit_schraegstrich_am_ende(self):
        """Adresse mit / am Ende: genau /health ohne //, Rückgabe 0, Daten bleiben."""
        code, _ = self.starten()
        self.assertEqual(0, code)
        self.assertEqual(ADRESSE + "/health", self.abrufe[0])
        with open(os.path.join(self.server, "data", "zeiterfassung.db"), encoding="utf-8") as f:
            self.assertEqual("db", f.read())
        self.assertNotIn(os.path.join(self.server, "data"), [b[2] for b in self.befehle if b[0] == "robocopy"])

    def test_health_erst_beim_letzten_versuch(self):
        """200 erst beim Versuch VERSUCHE: bestätigt, eine Pause weniger als Versuche."""
        self.status = [503] * (zurueck.VERSUCHE - 1) + [200]
        code, _ = self.starten()
        self.assertEqual((0, zurueck.VERSUCHE, zurueck.VERSUCHE - 1), (code, len(self.abrufe), len(self.pausen)))

    def test_health_nie_200_genau_versuche(self):
        """Nie 200: VERSUCHE Abrufe, Rückgabe 1."""
        self.status = [500]
        code, _ = self.starten()
        self.assertEqual((1, zurueck.VERSUCHE), (code, len(self.abrufe)))

    def test_health_kaputte_antwort_kein_absturz(self):
        """Eine kaputte HTTP-Antwort (BadStatusLine, kein OSError): Rückgabe 1 statt Traceback."""
        self.status = [http.client.BadStatusLine("x")]
        self.assertEqual(1, self.starten()[0])

    def test_adresse_ohne_schema_kein_absturz(self):
        """Adresse ohne https:// mit echtem urlopen (scheitert vor jedem Netz mit ValueError): Rückgabe 1, kein Traceback."""
        self.umgebung[zurueck.ADRESSE] = "zeit.beispiel"
        self.assertEqual(1, self.starten(echt_abrufen=True)[0])

    def test_robocopy_7_weiter_8_stopp_vor_neustart(self):
        """Ausgang 7 bei app ist Erfolg, Ausgang 8 bei anmeldedienst: kein Neustart, Rückgabe 1."""
        self.robocopy = {"app": 7, "anmeldedienst": 8}
        code, _ = self.starten()
        self.assertEqual(1, code)
        self.assertNotIn(NEUSTART, self.befehle)

    def test_robocopy_fehlt_kein_absturz(self):
        """robocopy nicht vorhanden: Rückgabe 1, kein Neustart, kein Traceback."""
        self.fehlt = {"robocopy"}
        self.assertEqual(1, self.starten()[0])
        self.assertNotIn(NEUSTART, self.befehle)

    def test_neustart_befehl_fehlt_kein_absturz(self):
        """Neustart-Helfer nicht vorhanden (nach dem Spiegeln!): Rückgabe 1, kein Traceback."""
        self.fehlt = {NEUSTART[0]}
        self.assertEqual(1, self.starten()[0])

    def test_log_befehl_fehlt_nicht_bestaetigt(self):
        """Log-Befehl nicht vorhanden: Rückgabe 1, kein Traceback."""
        self.fehlt = {LOG[0]}
        self.assertEqual(1, self.starten()[0])

    def test_traceback_auf_stderr_nicht_bestaetigt(self):
        """docker logs schreibt Fehler oft auf stderr: Traceback dort heißt nicht bestätigt."""
        self.log_fehler = "Traceback (most recent call last):\n"
        self.assertEqual(1, self.starten()[0])

    def test_fehlerfrei_ist_keine_fehlerzeile(self):
        """„fehlerfrei gestartet“ ist keine Fehlerzeile."""
        self.log_aus = "Dienst fehlerfrei gestartet\n"
        self.assertEqual(0, self.starten()[0])

    def test_kleingeschriebenes_error_ist_fehlerzeile(self):
        """„error: …“ klein geschrieben zählt als Fehler."""
        self.log_aus = "error: Datenbank gesperrt\n"
        self.assertEqual(1, self.starten()[0])

    def test_trocken_ruft_nichts(self):
        """--trocken: kein Befehl, kein Abruf, Ziel unverändert, Rückgabe 0."""
        code, _ = self.starten("--trocken")
        self.assertEqual((0, [], []), (code, self.befehle, self.abrufe))
        self.assertEqual(NEU, zurueck.version_in(self.server))

    def test_ungueltige_befehle_nichts_getan(self):
        """[], "text", [1], nur Leerzeichen und kaputtes LOG-JSON: Rückgabe 2, kein Befehl."""
        for name, wert in ((zurueck.NEUSTART, "[]"), (zurueck.NEUSTART, '"text"'), (zurueck.NEUSTART, "[1]"),
                           (zurueck.NEUSTART, "   "), (zurueck.LOG, "[kaputt")):
            with self.subTest(name=name, wert=wert):
                self.befehle = []
                code, _ = self.starten(umgebung={**self.umgebung, name: wert})
                self.assertEqual((2, []), (code, self.befehle))

    def test_nur_app_in_kopie_anmeldedienst_bleibt(self):
        """Kopie ohne anmeldedienst/: nur app gespiegelt, anmeldedienst nicht angefasst."""
        anlegen(self.server, {"rueckweg-20270102/app/urheber.py": urheber("20270102.0800")})
        self.starten()
        self.assertEqual(["app"], [os.path.basename(b[2]) for b in self.befehle if b[0] == "robocopy"])

    def test_spiegeln_laesst_lokale_reste_stehen(self):
        """Fund 18 (08.12.2026): Der Rückweg kopiert ausrollen.OHNE nicht mit, also löscht /MIR beim Zurückspiegeln solche Dateien am Ziel
        nicht; dieselben Ausschlüsse wie beim Ausrollen."""
        befehle = []
        with mock.patch.object(zurueck, "starten", lambda argv, name: befehle.append(argv) or subprocess.CompletedProcess(argv, 1, "", "")):
            zurueck.spiegeln("q", "z")
        self.assertEqual(list(zurueck.ausrollen.ROBOCOPY_AUSSCHLUSS), befehle[0][-len(zurueck.ausrollen.ROBOCOPY_AUSSCHLUSS):])

    def test_kein_heimnetz_im_skript(self):
        """Skript nennt keine IP-Adresse und keinen festen Server-Pfad."""
        with open(zurueck.__file__, encoding="utf-8") as f:
            quelle = f.read()
        self.assertIsNone(re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", quelle))
        self.assertNotIn("volume1", quelle)


if __name__ == "__main__":
    unittest.main()
