# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (nur aus dem Auftrag geschrieben) für Team werkzeug2, Debugging 29.11.2026:
(1) Release-Gate wertet „übersprungen: N“ der echten Zusammenfassung von tests_laufen.berichten aus (Grenze, letzte Zahl zählt, Abbruch vor
den weiteren Teilen), (2) schärfere Sperrliste der Weitergabe (kurze Passwörter, UNC, Laufwerk ab D:, ssh-Schlüssel ohne Kopfzeile; keine
Fehlalarme im echten Quelltext), (3) fertige-apps: Zip und LIESMICH.md uneinheitlich, (4) Monatskalender-Route entfernt, Jahr und alle bleiben
(Jahreswechsel, Schaltjahr, Feiertag, Fehler ohne Echo), (6) eigene compose.yaml ohne Übernahme beim Start.
Nie ein echter Testlauf, nie Netz: das Gate läuft gegen eine Attrappe (release.LAUFEN), der Dienst nur lokal mit Temp-Datenbank.
release.py, weitergabe_bauen.py und compose.yaml gehen nicht in die Weitergabe: Fehlen sie, werden diese Klassen übersprungen.
Prüfwerte (Passwörter, Pfade, Schlüssel) werden zur Laufzeit zusammengesetzt, sonst träfe die Sperrliste diese Datei selbst."""
import contextlib
import hashlib
import http.client
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
import tests_laufen  # noqa: E402
try:
    from werkzeuge.bauen import release, weitergabe_bauen  # noqa: E402
except ImportError:                                           # in der Weitergabe nicht dabei
    release = weitergabe_bauen = None
try:
    from werkzeuge.bauen import fertige_apps  # noqa: E402
except ImportError:
    fertige_apps = None
import server  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402

COMPOSE = os.path.join(WURZEL, "compose.yaml")
GRUEN_REST = {"pruefdaten.py": " 0 Abweichungen", "pruef_design.py": "0 Befunde", "pruef_gecko.mjs": "Gecko: grün", "pruef_webkit.mjs": "WebKit: grün"}


def zusammenfassung(uebersprungen: int, flackernd_ausgabe: str = "") -> str:
    """Echte Ausgabe von tests_laufen.berichten: eine grüne Datei mit uebersprungen übersprungenen Tests, wahlweise eine flackernde davor."""
    e = tests_laufen.Ergebnis("test_x", True, 100, "", 1.0, uebersprungen)
    flackernd = [tests_laufen.Ergebnis("test_y", False, 1, flackernd_ausgabe, 1.0)] if flackernd_ausgabe else []
    aus = io.StringIO()
    with contextlib.redirect_stdout(aus):
        tests_laufen.berichten([e] + flackernd, [], flackernd, 2.0)
    return aus.getvalue()


@unittest.skipUnless(release, "release.py fehlt (Weitergabe)")
class GateZaehltUebersprungene(unittest.TestCase):
    """Fund 15: Das Gate liest die letzte Zahl „übersprungen: N,“; mehr als release.UEBERSPRUNGEN_HOECHSTENS bricht vor Prüfdaten und Design ab."""

    def gate(self, testausgabe: str) -> list:
        """Gate gegen die Attrappe, ohne Zeitdatei. -> Liste der aufgerufenen Befehle (als Text)."""
        aufrufe = []

        def lauf(argv, **_art):
            """Ersatz für den Befehlslauf: merkt den Befehl und liefert Rückgabe 0 mit der passenden grünen Ausgabe."""
            text = " ".join(map(str, argv))
            aufrufe.append(text)
            aus = testausgabe if "tests_laufen.py" in text else next((t for w, t in GRUEN_REST.items() if w in text), "")
            return subprocess.CompletedProcess(argv, 0, aus, "")
        with mock.patch.object(release, "LAUFEN", lauf), mock.patch.object(release, "gemessen", lambda _t, s: s()), \
                tempfile.TemporaryDirectory() as ablage, mock.patch.object(release, "ABLAGE", ablage), \
                mock.patch("builtins.print"):
            try:
                release.gate()
            finally:
                self.aufrufe = aufrufe
        return aufrufe

    def test_echte_zusammenfassung_an_der_grenze_ist_gruen(self):
        aufrufe = self.gate(zusammenfassung(release.uebersprungen_grenze()))
        self.assertEqual(6, len(aufrufe))                       # Pyodide-Lager, Tests, Prüfdaten, Design, Gecko- und WebKit-Stichprobe

    def test_echte_zusammenfassung_eins_ueber_der_grenze_ist_rot(self):
        with self.assertRaises(release.Abbruch):
            self.gate(zusammenfassung(release.uebersprungen_grenze() + 1))

    def test_rot_bricht_vor_pruefdaten_und_design_ab(self):
        with self.assertRaises(release.Abbruch):
            self.gate(zusammenfassung(release.uebersprungen_grenze() + 1))
        self.assertEqual(2, len(self.aufrufe))                  # Pyodide-Lager, dann die roten Tests
        self.assertIn("tests_laufen.py", self.aufrufe[1])

    def test_null_uebersprungene_sind_gruen(self):
        self.gate(zusammenfassung(0))

    def test_zahl_in_flackernder_ausgabe_zaehlt_nicht(self):
        # eine flackernde Datei druckt ihre Ausgabe vor der Zusammenfassung; dort darf eine große Zahl stehen
        self.gate(zusammenfassung(release.uebersprungen_grenze(), flackernd_ausgabe="Innen: 1 Tests, rot: 0, flackert: 0, übersprungen: 999, Dauer 1 s"))

    def test_kleine_zahl_davor_verdeckt_keine_zunahme(self):
        with self.assertRaises(release.Abbruch):
            self.gate(zusammenfassung(release.uebersprungen_grenze() + 1, flackernd_ausgabe="übersprungen: 0,"))

    def test_zusammenfassung_ohne_zahl_ist_rot(self):
        ohne = zusammenfassung(0).replace(", übersprungen: 0", "")
        self.assertIn("rot: 0,", ohne)
        with self.assertRaises(release.Abbruch):
            self.gate(ohne)

    def test_hoechstzahl_ist_konstante_und_nicht_negativ(self):
        self.assertIsInstance(release.UEBERSPRUNGEN_HOECHSTENS, int)
        self.assertGreaterEqual(release.UEBERSPRUNGEN_HOECHSTENS, 0)


# Teile der Prüfwerte, zur Laufzeit zusammengesetzt
PW, TK, BS = "pass" + "wort", "to" + "ken", "\\"
SSH = "ssh" + "-"
SCHLUESSEL = "AAAA" + "B3NzaC1yc2EAAAADAQABAAABgQDUmmy"


@unittest.skipUnless(weitergabe_bauen, "weitergabe_bauen.py fehlt (Weitergabe)")
class SperrlisteGegenprobe(unittest.TestCase):
    """Sperrliste (weitergabe_bauen.zeilen_funde): neue Muster treffen, harmlose Zeilen nicht, und der echte Quelltext bleibt sauber."""

    def funde(self, text: str, rel: str = "app/x.py", kodierung: str = "utf-8") -> list:
        """Funde für den Text einer Datei rel der Weitergabe."""
        return weitergabe_bauen.zeilen_funde(rel, text.encode(kodierung))

    def test_passwort_genau_acht_zeichen_trifft(self):
        self.assertTrue(self.funde(f'{PW} = "Abcdef12"'))

    def test_passwort_sieben_zeichen_bleibt_bewusst_unerkannt(self):
        self.assertEqual([], self.funde(f'{PW} = "Abcde12"'))

    def test_zuweisungen_in_vielen_formen_treffen(self):
        for zeile in (f"GITHUB_{TK.upper()}=ab12cd34ef", f'db_pass{"word"}: "x9y8z7w6"', f'api_{"key"} = "k3y4m5n6"', f'api{"key"}: "k3y4m5n6"',
                      f'"{TK}": "t0k3n5678"', f"sec{'ret'}='s3cr3t99'", f"PASS{'WORD'}=Zz99zz99"):
            with self.subTest(zeile=zeile):
                self.assertTrue(self.funde(zeile))

    def test_pruefwert_mit_anhang_ist_keine_ausnahme(self):
        # die Ausnahmen PRUEFWERTE gelten nur für die ganze Form; ein angehängter Rest ist ein echter Fund
        for zeile in (f'{PW} = "geheim-123abc45"', f'{PW} = "pruef-{PW}-1x2y3z"', f'{PW}: "Nur-ein-Test-2026x"'):
            with self.subTest(zeile=zeile):
                self.assertTrue(self.funde(zeile))

    def test_harmlose_zuweisungen_treffen_nicht(self):
        for zeile in (f"{PW}=geheimnisvoll", f"{TK} = {TK}_lesen()", f"if {PW}:", f"{PW}_MIN = 8", "x = a if b else c", "{a: 1, b: 2}",
                      "zeit = T10:30", f"{SSH}keygen -t ed25519", r"m = re.compile(r'\d:\d\d')", "http" + "://example.org/a/b"):
            with self.subTest(zeile=zeile):
                self.assertEqual([], self.funde(zeile))

    def test_unc_pfade_treffen(self):
        for zeile in (BS * 2 + "nas" + BS + "daten", BS * 4 + "nas" + BS * 2 + "daten", "net use " + BS * 2 + "rechner.fritz" + BS + "x"):
            with self.subTest(zeile=zeile):
                self.assertTrue(self.funde(zeile))

    def test_unc_pfad_in_utf16_datei_trifft(self):
        self.assertTrue(self.funde("kopie nach " + BS * 2 + "nas" + BS + "daten\n", rel="werkzeuge/x.ps1", kodierung="utf-16-le"))

    def test_laufwerk_pfade_ab_d_treffen(self):
        for lw in ("D", "E", "Z", "d", "e"):
            for trenner in (BS, "/", BS * 2):
                zeile = f'ziel = "{lw}:{trenner}Ablage{trenner}x"'
                with self.subTest(zeile=zeile):
                    self.assertTrue(self.funde(zeile))

    def test_c_users_in_jeder_schreibweise_trifft(self):
        for trenner in (BS, "/", BS * 2):
            zeile = f"C:{trenner}Users{trenner}jemand"
            with self.subTest(zeile=zeile):
                self.assertTrue(self.funde(zeile))

    def test_laufwerk_ohne_pfad_trifft_nicht(self):
        for zeile in ("Laufwerk D: frei", "D:" + BS + " ist voll", "Note E: gut"):
            with self.subTest(zeile=zeile):
                self.assertEqual([], self.funde(zeile))

    def test_ssh_schluessel_ohne_kopfzeile_treffen(self):
        for art in ("ed25519", "rsa", "dss"):
            for trenner in (" ", "\t"):
                zeile = f"{SSH}{art}{trenner}{SCHLUESSEL} jemand@rechner"
                with self.subTest(zeile=zeile):
                    self.assertTrue(self.funde(zeile))

    def test_fund_nennt_datei_und_zeile(self):
        funde = self.funde("a = 1\n" + f'{PW} = "Abcdef12"\n')
        self.assertEqual(1, len(funde))
        self.assertTrue(funde[0].startswith("app/x.py:2:"), funde)

    def test_diese_datei_selbst_ist_sauber(self):
        with open(__file__, "rb") as f:
            self.assertEqual([], weitergabe_bauen.zeilen_funde("tests/" + os.path.basename(__file__), f.read()))

    def test_echter_quelltext_ohne_fehlalarm(self):
        """Alle versionierten Textdateien aus app/, mobil/ und tests/ (ohne OHNE_TESTS), die in die Weitergabe gehen: 0 Funde."""
        dateien = subprocess.run(["git", "ls-files", "app", "mobil", "tests"], cwd=WURZEL, capture_output=True, text=True,
                                 encoding="utf-8").stdout.split("\n")
        if not any(dateien):
            self.skipTest("kein git-Stand")
        endungen = (".py", ".js", ".mjs", ".html", ".css", ".md", ".json", ".java", ".kt", ".xml", ".gradle", ".txt", ".yaml", ".yml")
        funde = []
        for rel in (d for d in dateien if d.endswith(endungen)):
            if os.path.basename(rel) in weitergabe_bauen.OHNE_TESTS or not os.path.isfile(os.path.join(WURZEL, rel)):
                continue
            with open(os.path.join(WURZEL, rel), "rb") as f:
                funde += weitergabe_bauen.zeilen_funde(rel, f.read())
        self.assertEqual([], funde)


@unittest.skipUnless(weitergabe_bauen, "weitergabe_bauen.py fehlt (Weitergabe)")
class FertigeAppsUneinheitlich(unittest.TestCase):
    """Punkt 3: test_gegen_probelauf_debug.fertige_apps_abweichend nennt jede fertige App, deren SHA-256 nicht in LIESMICH.md steht."""

    def setUp(self):
        """Lädt fertige_apps_abweichend aus test_gegen_probelauf_debug und legt einen Quellordner an."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import test_gegen_probelauf_debug
        self.abweichend = test_gegen_probelauf_debug.fertige_apps_abweichend
        self.quelle = tempfile.mkdtemp()

    def app(self, rel: str, inhalt: bytes) -> str:
        """Fertige App rel mit inhalt anlegen. -> SHA-256."""
        pfad = os.path.join(self.quelle, *rel.split("/"))
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "wb") as f:
            f.write(inhalt)
        return hashlib.sha256(inhalt).hexdigest()

    def liesmich(self, text: str) -> None:
        """fertige-apps/LIESMICH.md schreiben."""
        with open(os.path.join(self.quelle, "fertige-apps", "LIESMICH.md"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_einheitlich_ist_leer(self):
        summen = [self.app(rel, rel.encode()) for rel in weitergabe_bauen.FERTIGE_APPS]
        self.liesmich("".join(f"| x | `{s}` |\n" for s in summen))
        self.assertEqual([], self.abweichend(self.quelle))

    def test_nur_die_neu_gebaute_app_wird_genannt(self):
        windows, android, nas = weitergabe_bauen.FERTIGE_APPS
        summen = [self.app(windows, b"w"), self.app(android, b"a")]
        self.app(nas, b"neu")
        self.liesmich("".join(f"| x | `{s}` |\n" for s in summen) + "| nas | `" + hashlib.sha256(b"alt").hexdigest() + "` |\n")
        self.assertEqual([nas], self.abweichend(self.quelle))

    def test_ohne_liesmich_ist_jede_app_abweichend(self):
        for rel in weitergabe_bauen.FERTIGE_APPS:
            self.app(rel, rel.encode())
        self.assertEqual(list(weitergabe_bauen.FERTIGE_APPS), self.abweichend(self.quelle))


class KalenderRouten(unittest.TestCase):
    """Punkt 4: GET /api/kalender/<J>/<M>.ics gibt es nicht mehr (404 ohne Echo); Jahr und alle Jahre bleiben mit allen Grenzfällen."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank und Urlaub über den Jahreswechsel und Ende Februar im Schaltjahr."""
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        # Urlaub über den Jahreswechsel (1.1. ist Feiertag), Schaltjahr Ende Februar
        for d in (date(2025, 12, 29), date(2025, 12, 30), date(2025, 12, 31), date(2026, 1, 2)):
            cls.db.tag_setzen(d, 0, 0, "urlaub", "")
        for d in (date(2024, 2, 28), date(2024, 2, 29)):
            cls.db.tag_setzen(d, 0, 0, "krank", "")

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def anfrage(self, pfad: str, methode: str = "GET", kopf: dict = None, body: bytes = None) -> tuple:
        """Anfrage an den Testdienst. -> (Status, Körper als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, pfad, body=body, headers=kopf or {})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_monatskalender_ist_404(self):
        for pfad in ("/api/kalender/2024/2.ics", "/api/kalender/2025/12.ics", "/api/kalender/2026/1.ics", "/api/kalender/2026/01.ics",
                     "/api/kalender/2026/0.ics", "/api/kalender/2026/13.ics", "/api/kalender/2026/1.ics?arten=urlaub&ansehen=1"):
            with self.subTest(pfad=pfad):
                self.assertEqual(404, self.anfrage(pfad)[0])

    def test_404_ohne_echo(self):
        status, body = self.anfrage("/api/kalender/2026/%3Cscript%3Ealert(1)%3C%2Fscript%3E.ics")
        self.assertEqual(404, status)
        self.assertNotIn("script", body.lower())
        self.assertNotIn("Traceback", body)

    def test_jahr_ausserhalb_ohne_echo(self):
        for jahr in ("1969", "2201"):
            with self.subTest(jahr=jahr):
                status, body = self.anfrage(f"/api/kalender/{jahr}.ics")
                self.assertEqual(400, status)
                self.assertNotIn(jahr, body)
                self.assertNotIn("Traceback", body)

    def test_jahresgrenzen_1970_und_2200_gelten(self):
        for jahr in (1970, 2200):
            with self.subTest(jahr=jahr):
                status, body = self.anfrage(f"/api/kalender/{jahr}.ics")
                self.assertEqual(200, status)
                self.assertNotIn("BEGIN:VEVENT", body)            # 0 Termine: leerer Kalender, kein Fehler

    def test_jahreswechsel_trennt_die_jahre(self):
        _, alt = self.anfrage("/api/kalender/2025.ics")
        _, neu = self.anfrage("/api/kalender/2026.ics")
        self.assertIn("DTSTART;VALUE=DATE:20251229", alt)
        # Ende ausschließlich: 30.12. ist der letzte Tag; Urlaub an Silvester ist kein Werktag, zählt nicht und kommt seit exportkuerz nicht in den Kalender
        self.assertIn("DTEND;VALUE=DATE:20251231", alt)
        self.assertNotIn("20260102", alt)
        self.assertIn("DTSTART;VALUE=DATE:20260102", neu)
        self.assertNotIn("20251229", neu)

    def test_alle_jahre_verbinden_urlaub_ueber_neujahr(self):
        _, alle = self.anfrage("/api/kalender.ics?arten=urlaub")
        self.assertIn("DTSTART;VALUE=DATE:20251229", alle)
        self.assertIn("DTEND;VALUE=DATE:20260103", alle)          # 1.1. ist Feiertag: ein Termin bis einschließlich 2.1.
        self.assertEqual(1, alle.count("SUMMARY:Erholungsurlaub"))

    def test_schaltjahr_29_februar(self):
        _, body = self.anfrage("/api/kalender/2024.ics?arten=krank")
        self.assertIn("DTSTART;VALUE=DATE:20240228", body)
        self.assertIn("DTEND;VALUE=DATE:20240301", body)
        self.assertNotIn("SUMMARY:Erholungsurlaub", body)

    def test_schreiben_auf_kalender_ohne_json_kopf_abgelehnt(self):
        for methode in ("POST", "PUT", "DELETE"):
            with self.subTest(methode=methode):
                status, body = self.anfrage("/api/kalender/2026.ics", methode, {"Content-Type": "text/plain"}, b"x")
                self.assertIn(status, (403, 404, 405, 415))
                self.assertNotIn("BEGIN:VCALENDAR", body)

    def test_fremde_seite_bekommt_keinen_kalender_zum_schreiben(self):
        status, body = self.anfrage("/api/kalender/2026.ics", "POST",
                                    {"Content-Type": "application/json", "Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"}, b"{}")
        self.assertIn(status, (403, 404, 405))
        self.assertNotIn("BEGIN:VCALENDAR", body)

    def test_oberflaeche_ruft_keinen_monatskalender(self):
        with open(os.path.join(WURZEL, "app", "web", "seiten", "export.js"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("api/kalender/${nj}.ics", text)
        self.assertNotRegex(text, r"api/kalender/\$\{[^}]+\}/\$\{")


@unittest.skipUnless(os.path.isfile(COMPOSE) and weitergabe_bauen, "eigene compose.yaml fehlt (Weitergabe)")
class EigeneComposeUebernahme(unittest.TestCase):
    """Die eigene compose.yaml gleicht der am Server (Entscheidung des Entwicklers 30.11.2026: der Server ist die Wahrheit): die Übernahme
    alter Datenordner ist seit 28.11.2026 erledigt, darum weder PFOERTNER_UEBERNAHME noch die alten Ordner; die Admin-Rettung steht als
    Anleitung in ENTWICKLER. Die Beispiel-Compose der Weitergabe kennt die Übernahme ebenfalls nicht."""

    def setUp(self):
        """Liest die eigene compose.yaml."""
        with open(COMPOSE, encoding="utf-8") as f:
            self.text = f.read()

    def test_uebernahme_erledigt(self):
        self.assertNotIn("PFOERTNER_UEBERNAHME=", self.text)

    def test_nur_die_datenordner_des_servers(self):
        dienst = self.text.split("\n  zeiterfassung:\n", 1)[1]
        self.assertEqual(0, dienst.count(":/uebernahme/"))
        self.assertRegex(dienst, r"(?m)^      - \S+/anmeldedienst-daten:/data$")
        self.assertRegex(dienst, r"(?m)^      - \S+/personen-ablage:/ablage$")
        self.assertNotIn("pfoertner-daten", dienst)

    def test_weitere_umgebung_bleibt(self):
        for name in ("PFOERTNER_PERSONEN=", "PFOERTNER_PAPIERKORB=", "PFOERTNER_PROXY=", "PFOERTNER_SICHER=1"):
            with self.subTest(name=name):
                self.assertIn(name, self.text)

    def test_beispiel_der_weitergabe_ohne_uebernahme(self):
        self.assertNotIn("UEBERNAHME", weitergabe_bauen.COMPOSE)
        self.assertNotIn("/uebernahme", weitergabe_bauen.COMPOSE)


@unittest.skipIf(fertige_apps is None, "nur im Quellprojekt")
class FertigeAppsEinheitlich(unittest.TestCase):
    """Zip, Prüfsumme und LIESMICH.md werden zusammen ersetzt; bei Abbruch bleibt der alte Stand vollständig."""

    def setUp(self):
        """Legt ein Ziel mit altem Zip, alter Prüfsumme und altem LIESMICH.md an."""
        self.ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ziel, True)
        os.makedirs(os.path.join(self.ziel, "nas"))
        self.alt = {"nas/a.zip": b"alt-zip", "nas/a.zip.sha256": b"alt-summe", "LIESMICH.md": b"alt-text"}
        for rel, daten in self.alt.items():
            with open(os.path.join(self.ziel, rel), "wb") as f:
                f.write(daten)

    def gelesen(self):
        """Liefert den Inhalt der drei Dateien im Ziel."""
        return {rel: open(os.path.join(self.ziel, rel), "rb").read() for rel in self.alt}

    def test_alles_zusammen_ersetzt(self):
        def schreiben(bau):
            """Schreibt neue Fassungen aller drei Dateien in den Bauordner."""
            os.makedirs(os.path.join(bau, "nas"))
            for rel in self.alt:
                with open(os.path.join(bau, rel), "wb") as f:
                    f.write(b"neu-" + rel.encode())
        fertige_apps.bereitstellen(self.ziel, schreiben)
        self.assertEqual({rel: b"neu-" + rel.encode() for rel in self.alt}, self.gelesen())
        self.assertEqual(["LIESMICH.md", "nas"], sorted(os.listdir(self.ziel)))   # kein Bauordner übrig

    def test_abbruch_zwischen_zip_und_liesmich_laesst_alten_stand(self):
        def schreiben(bau):
            """Schreibt nur das neue Zip und bricht dann mit KeyboardInterrupt ab."""
            os.makedirs(os.path.join(bau, "nas"))
            with open(os.path.join(bau, "nas", "a.zip"), "wb") as f:
                f.write(b"neu")
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            fertige_apps.bereitstellen(self.ziel, schreiben)
        self.assertEqual(self.alt, self.gelesen())
        self.assertEqual(["LIESMICH.md", "nas"], sorted(os.listdir(self.ziel)))

    def test_liesmich_kommt_zuletzt(self):
        reihe = []
        echt = os.replace
        with mock.patch.object(fertige_apps.os, "replace", side_effect=lambda a, b: (reihe.append(os.path.basename(b)), echt(a, b))):
            def schreiben(bau):
                """Schreibt alle drei Dateien in den Bauordner."""
                os.makedirs(os.path.join(bau, "nas"))
                for rel in self.alt:
                    with open(os.path.join(bau, rel), "wb") as f:
                        f.write(b"x")
            fertige_apps.bereitstellen(self.ziel, schreiben)
        self.assertEqual("LIESMICH.md", reihe[-1])


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class NasZipAlleinMitLiesmich(unittest.TestCase):
    """nas_zip_bauen bricht klar ab, wenn daneben eine LIESMICH.md mit anderer Summe liegt; das alte Zip bleibt."""

    def test_abbruch_bei_veralteter_liesmich(self):
        ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ziel, True)
        ordner = os.path.join(ziel, "nas")
        os.makedirs(ordner)
        altzip = os.path.join(ordner, weitergabe_bauen.NAS_ZIP)
        with open(altzip, "wb") as f:
            f.write(b"alt")
        with open(os.path.join(ziel, "LIESMICH.md"), "w", encoding="utf-8") as f:
            f.write("| nas | " + "0" * 64 + " |\n")
        with self.assertRaises(SystemExit) as fehler:
            weitergabe_bauen.nas_zip_bauen(ordner)
        self.assertIn("fertige_apps.py --neu", str(fehler.exception))
        with open(altzip, "rb") as f:
            self.assertEqual(b"alt", f.read())
        self.assertFalse(os.path.exists(altzip + ".sha256"))


if __name__ == "__main__":
    unittest.main()
