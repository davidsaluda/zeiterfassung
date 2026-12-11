# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Ausrollen auf den Server (Docker) (werkzeuge/bauen/zeiterfassung_ausrollen.py, release.py --ausrollen).
Unabhängig von tests/test_ausrollen_debug.py geschrieben: Grenzen der robocopy-Codes, Zeitlimits, Marke im Protokoll über Mitternacht,
Jahreswechsel und Schalttag, Pfade mit Leerzeichen (Anlass 29.11.2026: Kopie unter Git Bash gescheitert), Ausgabe ohne Ziel-Pfad,
kaputte Konfiguration ohne Traceback, Rückweg je Lauf. Alles gegen Attrappen und Temp-Ordner: nie Netz, nie der echte Server.
Das Werkzeug kommt nicht in die Weitergabe; fehlt es, werden diese Tests übersprungen."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
try:
    from werkzeuge.bauen import zeiterfassung_ausrollen as ausrollen
except ImportError:                                        # Weitergabe-Kopie: das Werkzeug geht nicht mit
    ausrollen = None

NEU, ALT = "20261231.2359", "20261230.0800"
GESUNDHEIT = "https://beispiel.invalid/health"
NEUSTART_OK = "1 Container in dieser Reihenfolge:\n  ok     zeiterfassung                   12 s\n1 laufen von 1\n"
ZIEL_ALTER_S = 86400                                       # robocopy überspringt Dateien gleicher Größe und Zeit: das alte Ziel ist älter, wie am echten Server


def baum(ordner: str, version: str, anmeldedienst: bool = True, alter_s: int = 0) -> None:
    """Kleine App (urheber.py, eine JS-Datei) und auf Wunsch einen Anmeldedienst mit einer Datei unter ordner anlegen, auf Wunsch um alter_s Sekunden älter."""
    dateien = [("app/urheber.py", f'VERSION = "{version}"\n'), ("app/web/app.js", "// js\n")]
    if anmeldedienst:
        dateien.append(("anmeldedienst/dienst.py", "# a\n"))
    os.makedirs(os.path.join(ordner, "anmeldedienst"), exist_ok=True)
    for name, text in dateien:
        pfad = os.path.join(ordner, name)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as datei:
            datei.write(text)
        if alter_s:
            zeit = os.path.getmtime(pfad) - alter_s
            os.utime(pfad, (zeit, zeit))


def protokoll_antwort(zeilen: list) -> str:
    """Antwort von dsm.py für SYNO.Docker.Container.Log mit diesen Zeilen."""
    return json.dumps({"success": True, "data": {"logs": zeilen}})


class Befehle:
    """Statt subprocess.run: robocopy kopiert mit shutil, Neustart und Protokoll antworten wie die Helfer.
    vorher/nachher: Protokoll vor und nach dem Neustart; robocopy_code: Rückgabe von robocopy; neustart: Ausgabe des Neustarts."""

    def __init__(self, vorher=(), nachher=(), robocopy_code=1, neustart=NEUSTART_OK, neustart_code=0, wirf=None):
        """wirf: Kennwort im Befehl -> Ausnahme, die beim Befehl geworfen wird."""
        self.befehle, self.vorher, self.nachher = [], list(vorher), list(nachher)
        self.robocopy_code, self.neustart, self.neustart_code, self.wirf = robocopy_code, neustart, neustart_code, wirf or {}
        self.neu_gestartet = False

    def __call__(self, argv, **art):
        """Einen Befehl beantworten."""
        argv = [str(a) for a in argv]
        self.befehle.append(argv)
        text = " ".join(argv)
        for wort, fehler in self.wirf.items():
            if wort in text:
                raise fehler
        if argv[0] == "robocopy":
            if self.robocopy_code < ausrollen.ROBOCOPY_FEHLER_AB and os.path.isdir(argv[1]):
                if "/MIR" in argv:
                    shutil.rmtree(argv[2], ignore_errors=True)
                shutil.copytree(argv[1], argv[2], dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
            return subprocess.CompletedProcess(argv, self.robocopy_code, "", "")
        if "container_neustart.py" in text:
            self.neu_gestartet = True
            return subprocess.CompletedProcess(argv, self.neustart_code, self.neustart, "")
        if ausrollen.PROTOKOLL_SKRIPT in argv:
            zeilen = self.nachher + self.vorher if self.neu_gestartet else self.vorher
            return subprocess.CompletedProcess(argv, 0, protokoll_antwort(zeilen), "")
        return subprocess.CompletedProcess(argv, 0, "", "")

    def mit(self, wort: str) -> list:
        """Alle Befehle, in denen wort vorkommt."""
        return [b for b in self.befehle if wort in " ".join(b)]


@unittest.skipIf(ausrollen is None, "Werkzeug nicht in dieser Kopie (Weitergabe)")
class Grundlage(unittest.TestCase):
    """Quelle, Ziel (mit Leerzeichen und Umlaut im Namen) und Helfer im Temp-Ordner; Umgebung nur darauf, Pause ohne Wartezeit."""

    ZIEL_NAME = "Ziel mit Leer ä"

    def setUp(self):
        """Ordner anlegen und die Nahtstellen des Werkzeugs darauf setzen."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        self.temp = temp
        self.quelle, self.ziel, self.helfer = (os.path.join(temp, n) for n in ("quelle", self.ZIEL_NAME, "helfer"))
        baum(self.quelle, NEU)
        baum(self.ziel, ALT, alter_s=ZIEL_ALTER_S)
        os.makedirs(self.helfer)
        for name in ausrollen.HELFER_DATEIEN:
            open(os.path.join(self.helfer, name), "w").close()
        umgebung = {ausrollen.ZIEL_VAR: self.ziel, ausrollen.HELFER_VAR: self.helfer, ausrollen.GESUNDHEIT_VAR: GESUNDHEIT}
        for patch in (mock.patch.dict(os.environ, umgebung), mock.patch.object(ausrollen, "QUELLE", self.quelle),
                      mock.patch.object(ausrollen, "PAUSE", lambda s: None),
                      mock.patch.object(ausrollen, "KONFIG", os.path.join(temp, "keine.json"))):
            patch.start()
            self.addCleanup(patch.stop)

    def starten(self, befehle, *schalter, status=200) -> tuple:
        """main mit Attrappen. status: fester HTTP-Status oder Funktion adresse -> Status. -> (Rückgabe, Ausgabe)."""
        aus = io.StringIO()
        roh = status if callable(status) else (lambda adresse: status)
        abrufen = lambda adresse: (lambda s: s if isinstance(s, tuple) else (s, ""))(roh(adresse))   # ABRUFEN: (Status, Version); nur Status = ohne Version
        with mock.patch.object(ausrollen, "LAUFEN", befehle), mock.patch.object(ausrollen, "ABRUFEN", abrufen), contextlib.redirect_stdout(aus):
            code = ausrollen.main(list(schalter))
        return code, aus.getvalue()


class RobocopyGrenzen(Grundlage):
    """robocopy: 0 bis 7 heißt kopiert oder nichts zu tun, ab 8 Fehler; ein Zeitlimit ist ein Fehler."""

    def test_code_7_ist_kein_fehler(self):
        """Code 7 (kopiert, zusätzliche und abweichende Dateien) ist die höchste grüne Rückgabe."""
        with mock.patch.object(ausrollen, "LAUFEN", lambda argv, **art: subprocess.CompletedProcess(argv, 7, "", "")):
            ausrollen.robocopy(self.quelle, self.ziel, "/MIR")

    def test_code_8_ist_fehler(self):
        """Code 8 (mindestens eine Datei nicht kopiert) bricht ab, mit dem Code im Grund."""
        with mock.patch.object(ausrollen, "LAUFEN", lambda argv, **art: subprocess.CompletedProcess(argv, 8, "", "")):
            with self.assertRaisesRegex(ausrollen.Abbruch, "8"):
                ausrollen.robocopy(self.quelle, self.ziel, "/MIR")

    def test_code_16_ist_fehler(self):
        """Code 16 (schwerer Fehler, etwa Ziel nicht erreichbar) bricht ab."""
        with mock.patch.object(ausrollen, "LAUFEN", lambda argv, **art: subprocess.CompletedProcess(argv, 16, "", "")):
            with self.assertRaises(ausrollen.Abbruch):
                ausrollen.robocopy(self.quelle, self.ziel, "/MIR")

    def test_code_0_ohne_aenderung_ist_ok(self):
        """Code 0 (nichts zu tun, Ziel schon gleich) ist kein Fehler: der ganze Lauf ist ok, wenn der Vergleich stimmt."""
        shutil.rmtree(os.path.join(self.ziel, "app"))
        shutil.copytree(os.path.join(self.quelle, "app"), os.path.join(self.ziel, "app"))
        shutil.rmtree(os.path.join(self.ziel, "anmeldedienst"))
        shutil.copytree(os.path.join(self.quelle, "anmeldedienst"), os.path.join(self.ziel, "anmeldedienst"))
        neu = [{"created": "2026-11-29T08:00:01.000Z", "text": "läuft"}]
        code, aus = self.starten(Befehle(nachher=neu, robocopy_code=0))
        self.assertEqual(0, code, aus)

    def test_zeitlimit_der_kopie_ist_fehler_ohne_neustart(self):
        """robocopy überschreitet das Zeitlimit: „Fehler: …“, Rückgabe 1, kein Neustart, kein Traceback."""
        b = Befehle(wirf={"/MIR": subprocess.TimeoutExpired("robocopy", ausrollen.KOPIE_ZEITLIMIT_S)})
        code, aus = self.starten(b)
        self.assertEqual(1, code)
        self.assertTrue(aus.startswith("Fehler: robocopy"), aus)
        self.assertNotIn("Traceback", aus)
        self.assertEqual([], b.mit("container_neustart.py"))

    def test_argumente_mit_leerzeichen_bleiben_ein_argument(self):
        """Ein Ziel mit Leerzeichen geht als ein einziges Argument an robocopy (Liste, keine Shell); /MIR ist ein eigenes Argument."""
        b = Befehle(nachher=[{"created": "2026-11-29T08:00:01.000Z", "text": "läuft"}])
        self.starten(b)
        spiegel = [x for x in b.befehle if x[0] == "robocopy" and "/MIR" in x]
        self.assertEqual(2, len(spiegel))
        for argv in spiegel:
            self.assertTrue(argv[2].startswith(self.ziel), argv)
            self.assertEqual("/MIR", argv[3])


@unittest.skipUnless(ausrollen is not None and shutil.which("robocopy"), "robocopy nur unter Windows")
class EchtesRobocopy(Grundlage):
    """Mit dem echten robocopy zwischen Temp-Ordnern (kein Netz), Ziel mit Leerzeichen und Umlaut."""

    def test_spiegeln_entfernt_alte_datei_und_laesst_rueckweg_stehen(self):
        """Eine Datei nur am Ziel verschwindet durch /MIR; der Rückweg neben app/ bleibt mit dem alten Stand erhalten."""
        with open(os.path.join(self.ziel, "app", "veraltet.py"), "w", encoding="utf-8") as datei:
            datei.write("# alt\n")
        nachweis = []
        ausrollen.rueckweg_sichern(self.ziel, nachweis)
        ausrollen.kopieren(self.ziel)
        self.assertEqual([], ausrollen.unterschiede(self.ziel))
        self.assertFalse(os.path.exists(os.path.join(self.ziel, "app", "veraltet.py")))
        rueckweg = os.path.join(self.ziel, ausrollen.RUECKWEG)
        stand = os.path.join(rueckweg, os.listdir(rueckweg)[0])
        self.assertTrue(os.path.isfile(os.path.join(stand, "app", "veraltet.py")))
        self.assertEqual(ALT, ausrollen.version_lesen(stand))

    def test_pycache_am_ziel_ist_kein_unterschied(self):
        """__pycache__ am Ziel (vom laufenden Dienst) zählt im Vergleich nicht."""
        ausrollen.kopieren(self.ziel)
        os.makedirs(os.path.join(self.ziel, "app", "__pycache__"), exist_ok=True)
        with open(os.path.join(self.ziel, "app", "__pycache__", "urheber.cpython-315.pyc"), "wb") as datei:
            datei.write(b"\0")
        self.assertEqual([], ausrollen.unterschiede(self.ziel))


class Rueckweg(Grundlage):
    """Rückweg: je Lauf ein eigener Ordner mit Datum, über Mitternacht und Jahreswechsel eindeutig."""

    def lauf_um(self, zeit: datetime) -> None:
        """Rückweg mit der Uhrzeit zeit sichern."""
        uhr = mock.Mock(wraps=datetime)
        uhr.now.return_value = zeit
        with mock.patch.object(ausrollen, "datetime", uhr), mock.patch.object(ausrollen, "LAUFEN", Befehle()):
            ausrollen.rueckweg_sichern(self.ziel, [])

    def test_zwei_laeufe_ueber_den_jahreswechsel(self):
        """Läufe um 23:59:59 am 31.12. und 00:00:00 am 1.1.: zwei Ordner, Name mit vollem Datum und Sekunden."""
        self.lauf_um(datetime(2026, 12, 31, 23, 59, 59))
        self.lauf_um(datetime(2027, 1, 1, 0, 0, 0))
        self.assertEqual(["20261231-235959", "20270101-000000"], sorted(os.listdir(os.path.join(self.ziel, ausrollen.RUECKWEG))))

    def test_schalttag(self):
        """Am 29.02. eines Schaltjahrs heißt der Ordner nach diesem Tag."""
        self.lauf_um(datetime(2028, 2, 29, 12, 0, 0))
        self.assertEqual(["20280229-120000"], os.listdir(os.path.join(self.ziel, ausrollen.RUECKWEG)))

    def test_rueckweg_steht_im_nachweis_wenn_der_vergleich_scheitert(self):
        """Scheitert der Vergleich nach der Kopie, nennt die Ausgabe trotzdem den Rückweg (sonst wüsste niemand, wohin zurück)."""
        class Halbe(Befehle):
            """robocopy /MIR kopiert nur app/, anmeldedienst/ bleibt alt."""
            def __call__(self, argv, **art):
                """Liefert für robocopy /MIR nach anmeldedienst Rückgabe 1 (nichts kopiert), sonst wie die Attrappe."""
                if argv[0] == "robocopy" and "/MIR" in argv and argv[2].endswith("anmeldedienst"):
                    self.befehle.append(list(argv))
                    return subprocess.CompletedProcess(argv, 1, "", "")
                return super().__call__(argv, **art)
        with open(os.path.join(self.quelle, "anmeldedienst", "dienst.py"), "w", encoding="utf-8") as datei:
            datei.write("# neu\n")
        b = Halbe()
        code, aus = self.starten(b)
        self.assertEqual(1, code, aus)
        self.assertIn("anmeldedienst/dienst.py", aus)
        self.assertIn(f"Rückweg: {ausrollen.RUECKWEG}/", aus)
        self.assertEqual([], b.mit("container_neustart.py"))


class Protokollmarke(Grundlage):
    """Nur Zeilen nach dem Neustart zählen, auch über Mitternacht, Jahreswechsel und Schalttag."""

    def test_neustart_ueber_den_jahreswechsel(self):
        """Letzte alte Zeile 31.12. 23:59:59 mit Fehler, neue Zeile 1.1. 00:00:01 ohne Fehler: ok."""
        vorher = [{"created": "2026-12-31T23:59:59.000Z", "text": "ValueError: alt"}]
        nachher = [{"created": "2027-01-01T00:00:01.000Z", "text": "Zeiterfassung läuft"}]
        code, aus = self.starten(Befehle(vorher=vorher, nachher=nachher))
        self.assertEqual(0, code, aus)
        self.assertIn("1 Zeilen ohne Fehler", aus)

    def test_fehler_nach_mitternacht_zaehlt(self):
        """Neustart kurz vor Mitternacht, Traceback um 00:00:02 des Folgetags: Fehler."""
        vorher = [{"created": "2026-11-29T23:59:58.000Z", "text": "alt"}]
        nachher = [{"created": "2026-11-30T00:00:02.000Z", "text": "Traceback (most recent call last):"},
                   {"created": "2026-11-30T00:00:01.000Z", "text": "Zeiterfassung läuft"}]
        code, aus = self.starten(Befehle(vorher=vorher, nachher=nachher))
        self.assertEqual(1, code, aus)
        self.assertIn("Traceback", aus)

    def test_schalttag(self):
        """Neustart über 28.02./29.02.2028: die Zeile vom Schalttag gilt als neu."""
        vorher = [{"created": "2028-02-28T23:59:59.000Z", "text": "alt"}]
        nachher = [{"created": "2028-02-29T00:00:00.000Z", "text": "Zeiterfassung läuft"}]
        code, aus = self.starten(Befehle(vorher=vorher, nachher=nachher))
        self.assertEqual(0, code, aus)

    def test_leeres_protokoll_vor_dem_neustart(self):
        """Erster Start (vorher 0 Zeilen): jede Zeile danach ist neu, ok mit Nachweis."""
        code, aus = self.starten(Befehle(nachher=[{"created": "2026-11-29T08:00:00.000Z", "text": "läuft"}]))
        self.assertEqual(0, code, aus)

    def test_exception_im_thread_ist_fehler(self):
        """„Exception in thread …“ (ungefangene Ausnahme in einem Thread des Servers) ist ein Fehler."""
        nachher = [{"created": "2026-11-29T08:00:01.000Z", "text": "Exception in thread Thread-3 (process_request_thread):"}]
        code, aus = self.starten(Befehle(nachher=nachher))
        self.assertEqual(1, code, aus)

    def test_fehler_wort_in_normalem_text_ist_kein_fehler(self):
        """„Fehlerseite“ oder „fehlerfrei“ sind keine Fehlerzeilen (nur das ganze Wort zählt)."""
        nachher = [{"created": "2026-11-29T08:00:01.000Z", "text": "Selbsttest fehlerfrei, Fehlerseite geladen"}]
        code, aus = self.starten(Befehle(nachher=nachher))
        self.assertEqual(0, code, aus)


class NeustartUndGesundheit(Grundlage):
    """Neustart nur mit ok-Zeile genau dieses Containers; /health höchstens GESUNDHEIT_VERSUCHE Mal."""

    NACHHER = [{"created": "2026-11-29T08:00:01.000Z", "text": "läuft"}]

    def test_ok_zeile_eines_anderen_containers_genuegt_nicht(self):
        """Nur „ok zeiterfassung-anmeldung“ in der Ausgabe (anderer Container, gleicher Anfang): Fehler."""
        anders = "1 Container in dieser Reihenfolge:\n  ok     zeiterfassung-anmeldung         12 s\n1 laufen von 1\n"
        code, aus = self.starten(Befehle(nachher=self.NACHHER, neustart=anders))
        self.assertEqual(1, code, aus)
        self.assertIn("Neustart", aus)

    def test_zeitlimit_des_neustarts(self):
        """container_neustart.py überschreitet das Zeitlimit: Fehler, kein /health, kein Traceback."""
        abrufe = []
        b = Befehle(wirf={"container_neustart.py": subprocess.TimeoutExpired("py", ausrollen.NEUSTART_ZEITLIMIT_S)})
        code, aus = self.starten(b, status=lambda adresse: abrufe.append(adresse) or 200)
        self.assertEqual(1, code, aus)
        self.assertIn("Neustart", aus)
        self.assertEqual([], abrufe)

    def test_200_genau_beim_letzten_versuch(self):
        """Erst beim letzten erlaubten Versuch 200: ok, genau GESUNDHEIT_VERSUCHE Abrufe."""
        abrufe = []

        def status(adresse):
            """503 bis zum letzten Versuch, dann 200."""
            abrufe.append(adresse)
            return 200 if len(abrufe) == ausrollen.GESUNDHEIT_VERSUCHE else 503
        code, aus = self.starten(Befehle(nachher=self.NACHHER), status=status)
        self.assertEqual(0, code, aus)
        self.assertEqual(ausrollen.GESUNDHEIT_VERSUCHE, len(abrufe))

    def test_nie_mehr_als_die_erlaubten_versuche(self):
        """Antwortet /health nie mit 200, wird je GESUNDHEIT_VERSUCHE Mal gefragt: im Nachweis und nach dem Rückweg (alter Code, Neustart), dann Fehler."""
        abrufe = []
        code, aus = self.starten(Befehle(nachher=self.NACHHER), status=lambda adresse: abrufe.append(adresse) or 500)
        self.assertEqual(1, code, aus)
        self.assertEqual(2 * ausrollen.GESUNDHEIT_VERSUCHE, len(abrufe))

    def test_abrufen_gibt_http_status_der_fehlerantwort_zurueck(self):
        """abrufen: eine HTTP-Fehlerantwort (503) wird zum Status, keine Ausnahme (ohne Netz, urlopen ist eine Attrappe)."""
        fehler = urllib.error.HTTPError(GESUNDHEIT, 503, "Service Unavailable", {}, io.BytesIO(b""))
        self.addCleanup(fehler.close)
        with mock.patch.object(ausrollen.urllib.request, "urlopen", side_effect=fehler):
            self.assertEqual((503, ""), ausrollen.abrufen(GESUNDHEIT))

    def test_204_ist_nicht_200(self):
        """204 ist nicht 200: kein ok (der Dienst liefert /health mit 200)."""
        code, aus = self.starten(Befehle(nachher=self.NACHHER), status=204)
        self.assertEqual(1, code, aus)


class AusgabeOhneZiel(Grundlage):
    """Keine Ausgabe nennt den Ziel-Pfad oder die Adresse von /health, auch nicht bei Fehlern."""

    def pruefen(self, aus: str) -> None:
        """aus enthält weder Ziel, Temp-Ordner noch /health-Adresse."""
        for geheim in (self.ziel, self.ZIEL_NAME, self.temp, GESUNDHEIT, "beispiel.invalid"):
            self.assertNotIn(geheim, aus)

    def test_ok(self):
        """Auch der grüne Nachweis nennt keinen Pfad und keine Adresse."""
        code, aus = self.starten(Befehle(nachher=[{"created": "2026-11-29T08:00:01.000Z", "text": "läuft"}]))
        self.assertEqual(0, code, aus)
        self.pruefen(aus)

    def test_robocopy_rot(self):
        """robocopy Code 16 im Rückweg: Grund ohne Pfad."""
        code, aus = self.starten(Befehle(robocopy_code=16))
        self.assertEqual(1, code)
        self.pruefen(aus)

    def test_lesefehler_im_vergleich(self):
        """PermissionError beim Lesen einer Datei am Ziel: nur der Typ, ohne Pfad und ohne Traceback."""
        echt = open

        def gesperrt(pfad, *art, **schl):
            """Dateien unter dem Ziel-App-Ordner sind gesperrt, sobald im Binärmodus gelesen wird."""
            if "rb" in art and str(pfad).startswith(os.path.join(self.ziel, "app")):
                raise PermissionError(13, "Zugriff verweigert", str(pfad))
            return echt(pfad, *art, **schl)
        with mock.patch("builtins.open", gesperrt):
            code, aus = self.starten(Befehle())
        self.assertEqual(1, code)
        self.assertTrue(aus.startswith("Fehler: PermissionError"), aus)
        self.assertNotIn("Traceback", aus)
        self.pruefen(aus)

    def test_ziel_nicht_erreichbar(self):
        """Ziel-Ordner gibt es nicht (Freigabe nicht verbunden): Fehler ohne Pfad, kein Befehl außer der Vorprüfung."""
        shutil.rmtree(self.ziel)
        b = Befehle()
        code, aus = self.starten(b)
        self.assertEqual(1, code)
        self.assertEqual([], b.mit("robocopy"))
        self.pruefen(aus)


class Konfiguration(Grundlage):
    """build/ausrollen.json und Umgebung: Umgebung gilt vor der Datei; kaputte Datei ist ein Fehler ohne Traceback."""

    def datei(self, inhalt: str) -> str:
        """Konfigurationsdatei mit inhalt schreiben. -> Pfad."""
        pfad = os.path.join(self.temp, "ausrollen.json")
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(inhalt)
        return pfad

    def test_umgebung_vor_datei(self):
        """Steht in der Datei ein anderes Ziel, gilt das aus der Umgebung."""
        pfad = self.datei(json.dumps({"ziel": os.path.join(self.temp, "falsch"), "helfer": self.helfer, "gesundheit": GESUNDHEIT}))
        with mock.patch.object(ausrollen, "KONFIG", pfad):
            self.assertEqual(self.ziel, ausrollen.einstellungen()["ziel"])

    def test_kein_json(self):
        """Kaputtes JSON in der Datei: Fehler, Rückgabe 1, kein Befehl, kein Traceback."""
        b = Befehle()
        with mock.patch.dict(os.environ, {ausrollen.ZIEL_VAR: ""}), mock.patch.object(ausrollen, "KONFIG", self.datei("{kaputt")):
            code, aus = self.starten(b)
        self.assertEqual(1, code)
        self.assertTrue(aus.startswith("Fehler"), aus)
        self.assertEqual([], b.befehle)

    def test_json_ohne_objekt(self):
        """Datei enthält eine Liste statt eines Objekts: Fehler mit Rückgabe 1 statt Traceback."""
        b = Befehle()
        with mock.patch.dict(os.environ, {ausrollen.ZIEL_VAR: ""}), mock.patch.object(ausrollen, "KONFIG", self.datei("[]")):
            try:
                code, aus = self.starten(b)
            except Exception as fehler:             # noqa: BLE001 - genau das ist der Fund: eine Ausnahme statt „Fehler: …“
                self.fail(f"Ausnahme statt Fehlermeldung: {type(fehler).__name__}")
        self.assertEqual(1, code)
        self.assertTrue(aus.startswith("Fehler"), aus)

    def test_trocken_ohne_einstellungen_fuehrt_nichts_aus(self):
        """--trocken ohne Ziel: kein Befehl, kein Abruf (was gezeigt wird, ist egal; nie ein Lauf)."""
        b, abrufe = Befehle(), []
        with mock.patch.dict(os.environ, {ausrollen.ZIEL_VAR: ""}):
            self.starten(b, "--trocken", status=lambda adresse: abrufe.append(adresse) or 200)
        self.assertEqual(([], []), (b.befehle, abrufe))


class LeereOrdner(Grundlage):
    """0 Dateien: ein leerer Anmeldedienst in Quelle und Ziel ist kein Fehler."""

    def test_leerer_anmeldedienst(self):
        """anmeldedienst/ ohne Dateien auf beiden Seiten: ok, der Nachweis zählt nur die Dateien von app/."""
        for ordner in (self.quelle, self.ziel):
            shutil.rmtree(os.path.join(ordner, "anmeldedienst"))
            os.makedirs(os.path.join(ordner, "anmeldedienst"))
        code, aus = self.starten(Befehle(nachher=[{"created": "2026-11-29T08:00:01.000Z", "text": "läuft"}]))
        self.assertEqual(0, code, aus)
        self.assertIn("SHA-256): 2", aus)


@unittest.skipIf(ausrollen is None, "Werkzeug nicht in dieser Kopie (Weitergabe)")
class Schutz(unittest.TestCase):
    """Keine Heimnetz-Angaben im Werkzeug; Werkzeug und seine Tests gehen nicht in die Weitergabe."""

    def test_keine_ip_adressen_im_werkzeug(self):
        """Das Werkzeug nennt keine IPv4-Adresse und keinen Rechnernamen des eigenen Netzes."""
        import re
        with open(ausrollen.__file__, encoding="utf-8") as datei:
            text = datei.read()
        self.assertEqual([], re.findall(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text))
        self.assertEqual([], re.findall(r"\b[\w-]+\.(?:local|lan|fritz\.box|home)\b", text, re.I))
        self.assertNotRegex(text, r"\\\\[A-Za-z]")       # kein Freigabe-Pfad (\\Rechner\…)

    def test_nicht_in_der_weitergabe(self):
        """Das Werkzeug steht nicht in STAMM_DATEIEN, die Tests dazu in OHNE_TESTS."""
        from werkzeuge.bauen import weitergabe_bauen
        self.assertNotIn("werkzeuge/bauen/zeiterfassung_ausrollen.py", weitergabe_bauen.STAMM_DATEIEN)
        self.assertIn("test_ausrollen_debug.py", weitergabe_bauen.OHNE_TESTS)


try:
    from tests import test_release
    from werkzeuge.bauen import release
except ImportError:                                        # Weitergabe-Kopie: test_release.py und das Werkzeug fehlen
    test_release = None


@unittest.skipIf(test_release is None or ausrollen is None, "release.py-Tests nicht in dieser Kopie")
class ReleaseMitAusrollen(unittest.TestCase):
    """release.py --veroeffentlichen --ausrollen: das Skript läuft ganz am Ende, echt (ohne --trocken), und nur nach grünem Release."""

    def starten(self, *schalter: str, rot=None) -> tuple:
        """release.main mit der Attrappe aus test_release. -> (Rückgabe, Ausgabe, alle Befehle)."""
        fall = test_release.Release("test_veroeffentlichen_ablauf")
        fall.setUp()
        self.addCleanup(fall.doCleanups)
        a = test_release.Attrappe(rot=rot)
        with mock.patch.object(release, "PAUSE", lambda s: None):
            code, aus = fall.starten(a, *schalter)
        return code, aus, a.befehle

    @staticmethod
    def aufrufe(befehle: list) -> list:
        """Befehle, die zeiterfassung_ausrollen.py aufrufen."""
        return [b for b in befehle if any(os.path.basename(x) == "zeiterfassung_ausrollen.py" for x in b)]

    def test_veroeffentlichen_ruft_echt_und_zuletzt(self):
        """Nach grünem Release: genau ein Aufruf, ohne --trocken, als letzter Befehl; Rückgabe 0."""
        code, aus, befehle = self.starten("--veroeffentlichen", "--ausrollen")
        self.assertEqual(0, code, aus)
        aufrufe = self.aufrufe(befehle)
        self.assertEqual(1, len(aufrufe))
        self.assertNotIn("--trocken", aufrufe[0])
        self.assertEqual(aufrufe[0], befehle[-1])
        self.assertLess(aus.find("Release grün."), len(aus))

    def test_rotes_gate_rollt_nicht_aus(self):
        """Gate rot: kein Aufruf des Skripts, Rückgabe 1."""
        code, aus, befehle = self.starten("--veroeffentlichen", "--ausrollen", rot={"tests_laufen": (1, "rot: 3,")})
        self.assertEqual(1, code)
        self.assertEqual([], self.aufrufe(befehle))

    def test_roter_push_rollt_nicht_aus(self):
        """Push abgelehnt (Release nicht fertig): kein Ausrollen."""
        code, aus, befehle = self.starten("--veroeffentlichen", "--ausrollen", rot={"push": (1, "rejected")})
        self.assertEqual(1, code)
        self.assertEqual([], self.aufrufe(befehle))

    def test_rotes_ausrollen_nach_veroeffentlichen(self):
        """Ausrollen rot nach grünem Release: Rückgabe 1, die Meldung sagt, dass das Release schon veröffentlicht ist."""
        code, aus, _ = self.starten("--veroeffentlichen", "--ausrollen", rot={"zeiterfassung_ausrollen.py": (1, "Fehler: Kopie")})
        self.assertEqual(1, code)
        self.assertIn("Release grün.", aus)
        self.assertIn("veröffentlicht", aus)


if __name__ == "__main__":
    unittest.main()
