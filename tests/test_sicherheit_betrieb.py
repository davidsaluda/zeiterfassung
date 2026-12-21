# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit im Betrieb des Dienstes (aus tests/test_sicherheit.py geteilt, 16.12.2026): Zwischenspeicher, Notdienst, Schreibprobe, Rechte, Protokolle ohne Personendaten, Laden im Hintergrund, Ausweichen, freigegebene Oberfläche, Antwort-Merker."""
import contextlib
import glob
import base64
import hashlib
import http.client
import json
import os
import tempfile
import threading
import time
import re
import unittest
import unittest.mock
from datetime import date, datetime, timedelta
from daten import sync
from routen import anschluesse
from daten import db as dbmod
from ausgabe import export
from routen import routen_sync
import server
from daten import papierkorb, sicherung
from kern import woche
from unittest import mock
import io
import shutil
import socket
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/ im Suchpfad, auch bei „-m unittest tests.<datei>“
from test_sicherheit import WSL_FEHLT_POSIX, in_wsl  # noqa: E402  (Grundlagen und gemeinsame Werte, ohne eigene Tests)
import anmeldedienst  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests import vorlage  # noqa: E402


class Zwischenspeicher(unittest.TestCase):
    """Prüft den Zwischenspeicher der Datenbank, des Kontos und der Sicherung und die Nachtsicherung nach einem Neustart."""
    def test_db_lesen_und_schreiben(self):
        d = vorlage.frisch()
        self.assertEqual(d.tage(2027), [])
        d.tag_setzen(date(2027, 1, 4), 480, 0, "", "")
        self.assertEqual(len(d.tage(2027)), 1)
        liste = d.tage(2027)
        liste.clear()                                       # eine zurückgegebene Liste darf den Speicher nicht verändern
        self.assertEqual(len(d.tage(2027)), 1)
        d.meta_setzen("x", "1")
        self.assertEqual(d.meta_lesen("x"), "1")
        self.assertEqual(d.meta_lesen("fehlt", 7), 7)

    def test_konto_folgt_aenderungen(self):
        d = vorlage.frisch()
        d.tag_setzen(date(2027, 1, 4), 540, 0, "", "")      # Montag, 9:00 bei 8:00 Soll
        self.assertEqual(woche.konto(d, date(2027, 1, 4)), 60)
        self.assertEqual(woche.konto(d, date(2027, 1, 4)), 60)
        d.tag_setzen(date(2027, 1, 4), 600, 0, "", "")
        self.assertEqual(woche.konto(d, date(2027, 1, 4)), 120)

    def test_eintraege_gesammelt_gelesen_kaputt_und_frisch(self):
        """Tempo 30.11.2026: Der Export liest die Einträge aller Tage gesammelt. Ein kaputter oder fremder Wert bricht den Export nicht ab und gibt
        nichts davon heraus; eine Änderung gilt sofort (der gesammelte Zwischenspeicher leert sich beim Schreiben)."""
        d = vorlage.frisch()
        d.tag_setzen(date(2027, 1, 4), 480, 0, "", "", kommen=8 * 60, gehen=16 * 60 + 30, pause=30)
        d.meta_setzen("eintraege_2027-01-04", "{kaputt <script>")
        zeilen = export.alle_tage(d)
        self.assertEqual(["2027-01-04"], [z["datum"] for z in zeilen])
        self.assertNotIn("kaputt", json.dumps(zeilen))
        d.meta_setzen("eintraege_2027-01-04", "[]")
        self.assertEqual("[]", d.meta_lesen("eintraege_2027-01-04"))

    def test_sicherung_stand(self):
        ordner = tempfile.mkdtemp()
        d = dbmod.Db(os.path.join(ordner, "t.db"))
        d.sicherung(os.path.join(ordner, "sicherung"))
        self.assertEqual(dbmod.sicherung_stand(os.path.join(ordner, "sicherung"))["anzahl"], 1)
        self.assertIsNone(dbmod.sicherung_stand(os.path.join(ordner, "gibt-es-nicht")))

    def test_andere_dateien_stoeren_die_nachtsicherung_nicht(self):
        """Im Ordner liegen auch von Hand abgelegte Kopien. Sie zählen nicht als Nachtsicherung: Sie verdecken die jüngste nicht und werden nie gelöscht."""
        ordner = tempfile.mkdtemp()
        ziel = os.path.join(ordner, "sicherung")
        os.makedirs(ziel)
        fremd = ["zeiterfassung-vor-neutralisierung-2020-01-01.db", "vor-umstellung-2020-01-01_120000.db", "zeiterfassung-2020-01-01.db.teil"]
        alte = [f"zeiterfassung-2020-01-{t:02d}.db" for t in range(1, 10)] + ["homeoffice-2019-12-31.db"]
        for name in fremd + alte:
            open(os.path.join(ziel, name), "wb").close()
        d = dbmod.Db(os.path.join(ordner, "t.db"))
        d.sicherung(ziel)
        heute = f"zeiterfassung-{date.today().isoformat()}.db"
        stand = dbmod.sicherung_stand(ziel)
        self.assertEqual((stand["datei"], stand["anzahl"]), (heute, 7))
        da = set(os.listdir(ziel))
        self.assertTrue(set(fremd) <= da, "von Hand abgelegte Dateien bleiben")
        self.assertEqual(sorted(da - set(fremd)), [f"zeiterfassung-2020-01-{t:02d}.db" for t in range(4, 10)] + [heute])      # die sieben jüngsten

    def test_nachtsicherung_wird_nach_einem_neustart_nachgeholt(self):
        """Startet der Dienst neu (Update, Stromausfall) und es gibt für heute noch keine Sicherung, legt er sie sofort an und wartet erst dann auf die Nacht.
        Ohne das fiel die Sicherung aus, wenn der Neustart um die Sicherungszeit herum lag."""
        class Halt(Exception):
            """Ausnahme, die die Schleife beim ersten Warten beendet."""
            pass

        gesehen = []

        def warten(sekunden):
            """Ersatz für das Warten: merkt Wartezeit und Inhalt des Zielordners und hält an."""
            gesehen.append((sekunden, sorted(os.listdir(ziel)) if os.path.isdir(ziel) else []))
            raise Halt

        ordner = tempfile.mkdtemp()
        ziel = os.path.join(ordner, "sicherung")
        d = dbmod.Db(os.path.join(ordner, "t.db"))
        heute = f"zeiterfassung-{date.today().isoformat()}.db"
        with self.assertRaises(Halt):
            server._sicherung_schleife(d, ordner, warten)
        self.assertEqual(gesehen[0][1], [], "leere Datenbank: nichts zu sichern")
        d.tag_setzen(date(2033, 5, 2), 480, 0, "", "")
        with self.assertRaises(Halt):
            server._sicherung_schleife(d, ordner, warten)
        self.assertEqual(gesehen[1][1], [heute])                                   # vor dem ersten Warten angelegt
        self.assertTrue(0 < gesehen[1][0] <= 24 * 3600)
        zeit = os.path.getmtime(os.path.join(ziel, heute))
        with self.assertRaises(Halt):
            server._sicherung_schleife(d, ordner, warten)                           # zweiter Neustart am selben Tag: nicht noch einmal
        self.assertEqual(os.path.getmtime(os.path.join(ziel, heute)), zeit)


class PapierkorbOhneTage(unittest.TestCase):
    """Befund 116 (Debugging 29.11.2026): Ohne Tage legt die Nacht keine Sicherung an und räumte deshalb den Papierkorb nie auf; Abgelaufenes
    (älter als papierkorb.TAGE) blieb liegen. Die Automatik jeder Fassung (Server, Windows, Android) räumt einmal am Tag auf, auch ohne Sicherung."""

    def setUp(self):
        """Legt eine Datenbank an und legt zwei Tage in den Papierkorb, einen davon schon abgelaufen."""
        self.ordner = tempfile.mkdtemp()
        self.db = dbmod.Db(os.path.join(self.ordner, "t.db"))
        jetzt = self.db.uhr
        for alter, iso in ((5, "2030-03-12"), (papierkorb.TAGE + 10, "2030-03-11")):   # der alte zuletzt: ablegen räumt vorher auf
            self.db.uhr = lambda a=alter: jetzt() - timedelta(days=a)
            vorher = {**dict.fromkeys(dbmod.TAG_FELDER, 0), "ho": 480, "art": "", "notiz": "", "attest": ""}
            papierkorb.ablegen(self.db, iso, vorher, None, [], 0)
        self.db.uhr = jetzt
        self.assertEqual(self.db.tage_alle(), [])
        self.assertEqual(self.daten(), ["2030-03-11", "2030-03-12"])

    def daten(self) -> list:
        """Die Tage aller Zeilen der Tabelle papierkorb (auch fällige: liste() blendet sie schon aus)."""
        with self.db._c() as c:
            return sorted(r["datum"] for r in c.execute("SELECT datum FROM papierkorb"))

    def test_automatik_raeumt_ohne_tage_auf(self):
        halt = threading.Event()

        def ziel():
            """Ein Durchgang, dann halt."""
            halt.set()
            return None
        with mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), mock.patch.object(server, "_update_pruefen"),                 mock.patch.object(server.anschluesse, "freigabe_angleichen"), mock.patch.object(server, "netz_ziel", return_value=None),                 mock.patch.object(server, "github_ziel", return_value=None):
            server._lokale_automatik(self.db, self.ordner, halt, abstand=0, ziel_holen=ziel)
        self.assertEqual(self.daten(), ["2030-03-12"])                                # nur der abgelaufene ist weg


TEMPO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "werkzeuge", "pruefen", "tempo", "gemeinsam.py")


@unittest.skipUnless(os.path.isfile(TEMPO), "nur im Quellprojekt (die Messwerkzeuge gehen nicht in die Weitergabe)")
class MesswerkzeugeNieMitEchtenDaten(unittest.TestCase):
    """Nachprüfung 22.11.2026: Die Tempo-Messungen bekommen den Datenordner als Argument und prüften nicht, ob es der echte ist.
    Jetzt brechen sie ab bei %LOCALAPPDATA%/Zeiterfassung (auch darin und darüber), bei HO_DATEN und bei einem Ordner mit zeiterfassung.db außerhalb von Temp."""

    def setUp(self):
        """Lädt das Tempo-Modul frisch, legt einen Temp-Ordner mit Profil und einem Ordner außerhalb an und lässt LOCALAPPDATA auf das Profil zeigen."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("tempo_gemeinsam", TEMPO)
        self.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.g)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.wurzel = t.name
        self.profil = os.path.join(self.wurzel, "profil")
        self.anderswo = os.path.join(self.wurzel, "anderswo")              # gilt im Test als „außerhalb von Temp“
        os.makedirs(self.anderswo)
        umgebung = mock.patch.dict(os.environ, {"LOCALAPPDATA": self.profil})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("HO_DATEN", None)

    def abgelehnt(self, ordner, temp=None) -> bool:
        """Bricht nur_wegwerf(ordner) ab? temp: Wurzel, die als Temp gilt (sonst die echte)."""
        with mock.patch.object(self.g.tempfile, "gettempdir", return_value=temp or tempfile.gettempdir()):
            try:
                self.assertEqual(self.g.nur_wegwerf(ordner), os.path.abspath(ordner))
                return False
            except SystemExit:
                return True

    def test_echter_datenordner(self):
        echt = os.path.join(self.profil, "Zeiterfassung")
        self.assertTrue(self.abgelehnt(echt))
        self.assertTrue(self.abgelehnt(os.path.join(echt.upper(), "unter")))
        self.assertTrue(self.abgelehnt(self.profil))                        # darüber: manche Werkzeuge löschen den ganzen Ordner

    def test_ho_daten(self):
        os.environ["HO_DATEN"] = os.path.join(self.anderswo, "daten")
        self.assertTrue(self.abgelehnt(os.path.join(self.anderswo, "daten")))

    def test_datenbank_ausserhalb_von_temp(self):
        ordner = os.path.join(self.anderswo, "kopie")
        os.makedirs(ordner)
        self.assertFalse(self.abgelehnt(ordner, temp=self.profil))         # leer: erlaubt
        open(os.path.join(ordner, "zeiterfassung.db"), "wb").close()
        self.assertTrue(self.abgelehnt(ordner, temp=self.profil))
        self.assertFalse(self.abgelehnt(ordner))                            # dieselbe Kopie in Temp: erlaubt

    def test_jedes_werkzeug_prueft(self):
        """Jedes Messwerkzeug, das einen Datenordner bekommt, ruft nur_wegwerf auf."""
        for name in ("aufrufe.py", "dienst.py", "exe_messen.py", "profil_routen.py", "server_messen.py", "start_phasen.py", "sync_messen.py"):
            with open(os.path.join(os.path.dirname(TEMPO), name), encoding="utf-8") as f:
                self.assertIn("nur_wegwerf(", f.read(), name)


class NotdienstOhneDetails(unittest.TestCase):
    """Notdienst bei gesperrtem Datenordner (seit 29.11.2026, Server ohne Root): feste Seite ohne Pfad, Fehlertext oder Benutzer,
    mit Schutz-Kopfzeilen; auch POST schreibt nichts und antwortet gleich. Anmeldedienst und App sagen denselben Text."""

    def setUp(self):
        """Datenordner als Datei: auf jedem System sicher nicht beschreibbar."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        self.daten = os.path.join(temp, "data")
        open(self.daten, "w").close()

    def abrufen(self, httpd, methode: str):
        """methode auf / am Notdienst. -> (Status, Kopfzeilen, Text)."""
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        v.request(methode, "/api/kommen", body=b"{}" if methode == "POST" else None, headers={"Content-Type": "application/json"})
        a = v.getresponse()
        return a.status, a, a.read().decode("utf-8")

    def test_app_und_anmeldedienst(self):
        """Beide Notdienste: 503, nosniff, DENY, CSP default-src 'none', kein Pfad, kein Errno, kein Benutzer im Text."""
        self.assertEqual(server.TEXT_DATEN_GESPERRT, anmeldedienst.TEXT_DATEN_GESPERRT)
        self.assertNotRegex(server.TEXT_DATEN_GESPERRT, r"[/{}<>]|[0-9]+:[0-9]+")   # 30.11.2026: Hinweis auf chown, aber kein Pfad, Platzhalter oder Benutzer
        for modul in (server, anmeldedienst):
            for methode in ("GET", "POST"):
                with contextlib.redirect_stdout(io.StringIO()):
                    httpd = modul.notdienst_oder_none(self.daten, 0, "127.0.0.1")
                status, kopf, text = self.abrufen(httpd, methode)
                self.assertEqual(503, status, modul.__name__)
                self.assertEqual("nosniff", kopf.getheader("X-Content-Type-Options"))
                self.assertEqual("DENY", kopf.getheader("X-Frame-Options"))
                self.assertEqual(modul.NOTDIENST_CSP, kopf.getheader("Content-Security-Policy"))
                for verboten in (self.daten, "Errno", "Traceback", "1000"):
                    self.assertNotIn(verboten, text)
                self.assertTrue(os.path.isfile(self.daten))


class NotdienstMitStil(unittest.TestCase):
    """Fund Abnahme 30.11.2026: Die Notdienst-Seite kam ohne Stil, weil default-src 'none' auch den eingebetteten Block sperrte. Jetzt erlaubt
    die CSP genau diesen einen Block per Hash, sonst nichts (kein 'unsafe-inline', keine Skripte, keine Bilder); App und Anmeldedienst gleich."""

    def seite(self, modul) -> tuple:
        """GET / am Notdienst von modul mit gesperrtem Datenordner. -> (CSP-Kopf, Seite)."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        gesperrt = os.path.join(temp, "data")
        open(gesperrt, "w").close()
        with contextlib.redirect_stdout(io.StringIO()):
            httpd = modul.notdienst_oder_none(gesperrt, 0, "127.0.0.1")
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        v.request("GET", "/")
        r = v.getresponse()
        return r.getheader("Content-Security-Policy"), r.read().decode("utf-8")

    def test_hash_erlaubt_genau_den_eingebetteten_block(self):
        for modul in (server, anmeldedienst):
            with self.subTest(modul.__name__):
                csp, html = self.seite(modul)
                bloecke = re.findall(r"<style>(.*?)</style>", html, re.S)
                self.assertEqual(len(bloecke), 1)
                wert = base64.b64encode(hashlib.sha256(bloecke[0].encode("utf-8")).digest()).decode()
                self.assertEqual(csp, f"default-src 'none'; style-src 'sha256-{wert}'")
                self.assertNotIn("<script", html.lower())
                self.assertNotRegex(html, r"\son[a-z]+\s*=")
                self.assertIn(server.TEXT_DATEN_GESPERRT, html)

    def test_app_und_anmeldedienst_gleiche_seite(self):
        self.assertEqual(server.NOTDIENST_SEITE, anmeldedienst.NOTDIENST_SEITE)
        self.assertEqual(server.NOTDIENST_CSP, anmeldedienst.NOTDIENST_CSP)


class NotdienstLogOhneUid(unittest.TestCase):
    """Fund Abnahme 30.11.2026: Ohne os.getuid (Windows) stand im Log „Benutzer ?“ und „sudo chown -R ? …“. Mit uid bleibt der chown-Hinweis,
    ohne steht ein Satz zu den Schreibrechten; der Ordner steht nur im Log, nie auf der Seite."""

    def test_mit_uid_chown(self):
        for modul in (server, anmeldedienst):
            with (self.subTest(modul.__name__), unittest.mock.patch.object(modul.os, "getuid", lambda: 1000, create=True),
                  unittest.mock.patch.object(modul.os, "getgid", lambda: 1001, create=True)):
                zeile = modul.log_daten_gesperrt("/data")
                self.assertIn("sudo chown -R 1000:1001", zeile)
                self.assertIn("/data", zeile)

    def test_ohne_uid_kein_fragezeichen_und_kein_chown(self):
        for modul in (server, anmeldedienst):
            with self.subTest(modul.__name__), unittest.mock.patch.object(modul.os, "getuid", None, create=True):
                zeile = modul.log_daten_gesperrt(r"C:\Daten")
                self.assertNotIn("?", zeile)
                self.assertNotIn("chown", zeile)
                self.assertIn("Schreibrechte", zeile)
                self.assertIn(r"C:\Daten", zeile)


class NotdienstFremdeMethoden(unittest.TestCase):
    """Notdienst wie die App: fremde Methoden (OPTIONS, PATCH, TRACE) und kaputte Anfragezeilen bekommen die eigene Antwort,
    nie die HTML-Seite von http.server; die Server-Kopfzeile nennt keine Python-Version."""

    def test_fremde_methoden_und_kopf(self):
        """OPTIONS, PATCH, TRACE: 503 mit festem Text, Server-Kopf ohne Python."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        gesperrt = os.path.join(temp, "data")
        open(gesperrt, "w").close()
        for modul in (server, anmeldedienst):
            with contextlib.redirect_stdout(io.StringIO()):
                httpd = modul.notdienst_oder_none(gesperrt, 0, "127.0.0.1")
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            for methode in ("OPTIONS", "PATCH", "TRACE"):
                v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
                v.request(methode, "/")
                a = v.getresponse()
                text = a.read().decode("utf-8")
                self.assertEqual(503, a.status, f"{modul.__name__} {methode}")
                self.assertIn(server.TEXT_DATEN_GESPERRT, text)
                self.assertNotIn("Python", a.getheader("Server", ""))
            with socket.create_connection(("127.0.0.1", httpd.server_address[1]), timeout=5) as roh:   # kaputte Anfragezeile
                roh.sendall(b"KAPUTT\r\n\r\n")
                antwort = b""
                while chunk := roh.recv(4096):
                    antwort += chunk
            self.assertTrue(antwort.startswith(b"HTTP/1.0 503"), f"{modul.__name__}: {antwort[:60]!r}")
            self.assertIn(server.TEXT_DATEN_GESPERRT.encode("utf-8"), antwort)


# Prüfung 3 (30.11.2026): Notdienst, Schreibprobe, Papierkorb, /health des Anmeldedienstes
class Pruefung3Notdienst(unittest.TestCase):
    """Notdienst der App: Ende des Notdienstes startet die App nicht im gesperrten Ordner; Antwort mit denselben Schutzköpfen wie sonst."""

    def test_nach_dem_notdienst_kein_normaler_start(self):
        """N2: kehrt serve_forever des Notdienstes zurück (shutdown), ruft dienst() erstellen() nicht mehr auf."""
        notdienst = mock.Mock()
        with mock.patch.object(server, "notdienst_oder_none", return_value=notdienst), mock.patch.object(server, "erstellen") as erstellen:
            server.dienst()
        notdienst.serve_forever.assert_called_once()
        erstellen.assert_not_called()

    def test_schutzkoepfe_wie_im_normalen_betrieb(self):
        """N3: die 503 des Notdienstes trägt jeden Kopf aus schutz_kopf(), auch die Permissions-Policy."""
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        gesperrt = os.path.join(temp, "data")
        open(gesperrt, "w").close()                          # eine Datei statt des Ordners: auf jedem System unbeschreibbar
        with contextlib.redirect_stdout(io.StringIO()):
            httpd = server.notdienst_oder_none(gesperrt, 0, "127.0.0.1")
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        v = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
        v.request("GET", "/health")
        r = v.getresponse()
        r.read()
        v.close()
        self.assertEqual(r.status, 503)
        for name, wert in server.schutz_kopf().items():
            self.assertEqual(r.getheader(name), wert, name)


class Pruefung3Schreibprobe(unittest.TestCase):
    """N4: daten_beschreibbar prüft auch den Ordner „sicherung“, sonst scheitert die Nachtsicherung still."""

    def setUp(self):
        """Legt einen leeren Datenordner mit Pfad für den Sicherungsordner an."""
        self.daten = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.daten, True)
        self.sicherung = os.path.join(self.daten, "sicherung")

    def test_gesperrter_sicherungsordner_zaehlt_als_unbeschreibbar(self):
        os.makedirs(self.sicherung)
        echt = tempfile.TemporaryFile

        def probe(*a, dir=None, **k):
            """Wie TemporaryFile, nur im Ordner „sicherung“ ohne Recht."""
            if dir == self.sicherung:
                raise PermissionError(13, "gesperrt")
            return echt(*a, dir=dir, **k)
        with mock.patch("tempfile.TemporaryFile", probe):
            self.assertFalse(server.daten_beschreibbar(self.daten))

    def test_ohne_sicherungsordner_beschreibbar_und_nichts_angelegt(self):
        self.assertTrue(server.daten_beschreibbar(self.daten))
        self.assertFalse(os.path.exists(self.sicherung))

    def test_beschreibbarer_sicherungsordner(self):
        os.makedirs(self.sicherung)
        self.assertTrue(server.daten_beschreibbar(self.daten))
        self.assertEqual(os.listdir(self.sicherung), [])


class Pruefung3Aufraeumen(unittest.TestCase):
    """N7, N8: öffentliche Methode für den Papierkorb, keine privaten Db-Aufrufe von außen, jede Funktion mit Beschreibung."""

    WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_papierkorb_aufraeumen_oeffentlich(self):
        self.assertTrue(dbmod.Db.papierkorb_aufraeumen.__doc__)
        self.assertFalse(hasattr(dbmod.Db, "_papierkorb_aufraeumen"))

    def test_keine_privaten_db_aufrufe_in_server_und_sync(self):
        for datei in ("app/server.py", "app/daten/sync.py"):
            with open(os.path.join(self.WURZEL, datei), encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"\bdb\._papierkorb", datei)

    def test_jede_funktion_mit_beschreibung(self):
        import ast
        teile = sorted("anmeldedienst/" + n for n in os.listdir(os.path.join(self.WURZEL, "anmeldedienst")) if n.endswith(".py"))   # alle Teile des Dienstes
        for datei in ("app/daten/konfig.py", "app/server.py", "app/daten/db.py", "app/daten/db_schema.py", "app/daten/db_pruefung.py", "app/daten/db_sync.py",
                      "app/daten/db_sicherung.py", *teile):
            with open(os.path.join(self.WURZEL, datei), encoding="utf-8") as f:
                baum = ast.parse(f.read())
            ohne = [(n.name, n.lineno) for n in ast.walk(baum) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not ast.get_docstring(n)]
            self.assertEqual(ohne, [], datei)


class RechteNurBesitzer(unittest.TestCase):
    """Nachprüfung 01.12.2026: Am Server standen geraet.json (Geräte-Schlüssel, Token) und die Datenbanken auf 0777. Die App setzt unter POSIX
    beim Start und beim Schreiben von geraet.json 0600; unter Windows nichts (dort keine Modus-Rechte). Desktop und Android nutzen dieselbe Funktion."""

    def setUp(self):
        """Datenordner mit geraet.json, Datenbank samt WAL und einer anderen Datei."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        for name in ("geraet.json", "zeiterfassung.db", "zeiterfassung.db-wal", "demo.db", "profil.json"):
            with open(os.path.join(self.ordner, name), "w", encoding="utf-8") as f:
                f.write("{}")

    def gesetzt(self, posix: bool, aufruf) -> dict:
        """aufruf() mit POSIX an/aus und Attrappe für os.chmod. -> {Dateiname: Modus} aller chmod im Datenordner."""
        with mock.patch.object(sicherung, "POSIX", posix), mock.patch.object(sicherung.os, "chmod") as chmod:
            aufruf()
        return {os.path.basename(a[0]): a[1] for a, _ in chmod.call_args_list}

    def test_posix_nur_schluessel_und_datenbanken(self):
        """POSIX: geraet.json und jede Datenbank samt Begleitdatei 0600, andere Dateien nicht."""
        modi = self.gesetzt(True, lambda: sicherung.rechte_schuetzen(self.ordner))
        self.assertEqual({"geraet.json": 0o600, "zeiterfassung.db": 0o600, "zeiterfassung.db-wal": 0o600, "demo.db": 0o600}, modi)

    def test_windows_nichts(self):
        """Windows: kein chmod (er schaltete dort nur den Schreibschutz)."""
        self.assertEqual({}, self.gesetzt(False, lambda: sicherung.rechte_schuetzen(self.ordner)))
        self.assertEqual({}, self.gesetzt(False, lambda: sicherung.geraet_aendern(self.ordner, abgleich_auto=False)))

    def test_schreiben_von_geraet_json(self):
        """POSIX: geraet.json bekommt beim Schreiben 0600, auch wenn die alte Datei weitere Rechte hatte (O_CREAT setzt den Modus nur neu)."""
        modi = self.gesetzt(True, lambda: sicherung.geraet_aendern(self.ordner, abgleich_auto=False))
        self.assertEqual(0o600, modi.get("geraet.json.teil"), modi)

    def test_chmod_fehler_haelt_nichts_an(self):
        """Ein Dateisystem ohne Modus-Rechte (OSError) hält weder Start noch Schreiben an."""
        with mock.patch.object(sicherung, "POSIX", True), mock.patch.object(sicherung.os, "chmod", side_effect=PermissionError):
            sicherung.rechte_schuetzen(self.ordner)
            sicherung.geraet_aendern(self.ordner, abgleich_auto=False)

    def test_start_schuetzt_den_datenordner(self):
        """handler_erstellen ruft rechte_schuetzen nach dem Öffnen der Datenbank (auch eine neue ist dann dabei)."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        gesehen = []
        with mock.patch.object(sicherung, "rechte_schuetzen", lambda d: gesehen.append(sorted(os.listdir(d)))):
            _, db = server.handler_erstellen(ordner)
        self.assertEqual(1, len(gesehen))
        self.assertIn("zeiterfassung.db", gesehen[0])
        self.assertIn("geraet.json", gesehen[0])

    def test_posix_echt(self):
        """Echt unter POSIX (Linux, Android): aus 0777 wird 0600. Unter Windows (keine Modus-Rechte) läuft er in WSL, sonst wäre er im Gate
        übersprungen (Plan 9: 0 übersprungene)."""
        if os.name != "posix":
            return in_wsl(self, WSL_FEHLT_POSIX)
        pfad = os.path.join(self.ordner, "geraet.json")
        os.chmod(pfad, 0o777)
        sicherung.rechte_schuetzen(self.ordner)
        self.assertEqual(0o600, os.stat(pfad).st_mode & 0o777)

    def test_sicherungen_nur_fuer_besitzer(self):
        """D2: Nachtsicherung (Db.sicherung), Kopie vor einem Schritt (Db._kopie) oder dem Synchronisieren (sync.vor_sync_sichern) und der Ordner „sicherung“ nur für den Besitzer, auch bei
        offener umask 0o022 (Server-App ohne Anmeldedienst, rechte_schuetzen erfasst nur die oberste Ebene). Unter Windows in WSL."""
        if os.name != "posix":
            return in_wsl(self, WSL_FEHLT_POSIX)
        from tests.vorlage import frisch
        alt = os.umask(0o022)
        self.addCleanup(os.umask, alt)
        db = frisch(os.path.join(self.ordner, "daten", "zeiterfassung.db"))
        ordner = os.path.join(self.ordner, "daten", "sicherung")
        sync.vor_sync_sichern(db, os.path.dirname(ordner))          # legt den Ordner zuerst an
        for pfad in (ordner, *glob.glob(os.path.join(ordner, sync.VOR_SYNC + "*")), db.sicherung(ordner), db._kopie("vor-test")):
            self.assertEqual(0, os.stat(pfad).st_mode & 0o077, pfad)


class MerkerServerFunde0812(unittest.TestCase):
    """Funde 08.12.2026 am Antwort-Merker von server.py: Antworten, die von der Uhr oder von Dateien abhängen, werden nicht gemerkt; der Merker
    liest atomar, gepackte Antworten gehören je Dienst; das Cookie wird je Anfrage einmal zerlegt; Antworten ohne _senden über eine Hilfe."""

    @classmethod
    def setUpClass(cls):
        """Eigener Dienst mit leerem Wegwerf-Ordner im Hintergrund."""
        vorlage.server_klasse_starten(cls)

    @classmethod
    def tearDownClass(cls):
        """Hält den Dienst an."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def lesen(self, pfad, kopf=None):
        """GET mit JSON-Kopf -> (Status, JSON-Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", pfad, headers={"Content-Type": "application/json", **(kopf or {})})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_monat_folgt_der_uhr(self):
        """Fund 1: /api/monat rechnet mit der laufenden Uhr (jetzt); zwei Abrufe ohne Datenänderung rechnen beide frisch."""
        from daten import stempel
        aufrufe = iter(range(1, 10))
        with mock.patch.object(stempel, "mit_eintraegen", side_effect=lambda *a, **k: {"aufruf": next(aufrufe)}):
            erster, zweiter = self.lesen("/api/monat/2027/3")[1], self.lesen("/api/monat/2027/3")[1]
        self.assertEqual((erster, zweiter), ({"aufruf": 1}, {"aufruf": 2}))

    def test_konfig_folgt_der_geraetedatei(self):
        """Fund 7: /api/konfig liest geraet.json (Sync allein); ändert ein Sync-Lauf nur die Datei, zeigt der nächste Abruf den neuen Stand."""
        self.addCleanup(sicherung.geraet_aendern, self.ordner, abgleich_allein=False)
        self.assertFalse(self.lesen("/api/konfig")[1]["abgleich_allein"])
        sicherung.geraet_aendern(self.ordner, abgleich_allein=True)
        self.assertTrue(self.lesen("/api/konfig")[1]["abgleich_allein"])

    def test_sicherungsliste_folgt_dem_ordner(self):
        """Fund 21: /api/sicherung/liste hängt vom Ordnerinhalt ab; eine neue Sicherung erscheint ohne Datenänderung."""
        ziel = os.path.join(self.ordner, "sicherung")
        os.makedirs(ziel, exist_ok=True)
        vorher = self.lesen("/api/sicherung/liste")[1]["sicherungen"]
        datei = os.path.join(ziel, "zeiterfassung-2027-03-01.db")
        open(datei, "wb").close()
        self.addCleanup(os.remove, datei)
        nachher = [s["name"] for s in self.lesen("/api/sicherung/liste")[1]["sicherungen"]]
        self.assertEqual(len(nachher), len(vorher) + 1)
        self.assertIn("zeiterfassung-2027-03-01.db", nachher)

    def test_merker_liest_atomar(self):
        """Fund 6: Leert ein anderer Thread den Merker zwischen Prüfen und Lesen, gibt es keinen Fehler 500 (ein einziger Zugriff mit get)."""
        class Fluechtig(dict):
            """Merker, der sich nach jeder Prüfung mit „in“ leert (der Wettlauf mit clear() eines anderen Threads)."""
            def __contains__(self, schluessel):
                """Prüft und leert danach."""
                da = super().__contains__(schluessel)
                self.clear()
                return da

        h = self.httpd.RequestHandlerClass
        alt = h.antworten
        h.antworten = Fluechtig()
        self.addCleanup(setattr, h, "antworten", alt)
        for _ in range(2):
            self.assertEqual(self.lesen("/api/jahr/2027")[0], 200)

    def test_gepackt_je_dienst(self):
        """Fund 8: Jeder Dienst hat seinen eigenen Speicher gepackter Antworten, getrennt vom Klassenwert."""
        a, db_a = server.handler_erstellen(tempfile.mkdtemp())
        b, db_b = server.handler_erstellen(tempfile.mkdtemp())
        self.assertIsNot(a.gepackt, b.gepackt)
        self.assertIsNot(a.gepackt, server.Handler.gepackt)

    def test_cookie_einmal_zerlegt(self):
        """Fund 12: Der Cookie-Kopf wird je Anfrage an einer Stelle zerlegt."""
        import inspect
        self.assertEqual(inspect.getsource(server.Handler).count('headers.get("Cookie")'), 1)

    def test_cookie_je_anfrage_neu(self):
        """Fund 12: Auf einer Keep-alive-Verbindung gilt für jede Anfrage ihr eigenes Cookie (kein Zugang aus der vorigen Anfrage)."""
        geheim = "cd" * 32
        with tempfile.TemporaryDirectory() as t:
            httpd, db = server.erstellen(t, 0, "127.0.0.1", "", geheim)
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
            self.addCleanup(c.close)
            stati = []
            for kopf in ({"Cookie": f"{server.ZUGANG_COOKIE}={geheim}"}, {}):
                c.request("GET", "/api/jahr/2027", headers={"Content-Type": "application/json", **kopf})
                r = c.getresponse()
                r.read()
                stati.append(r.status)
            self.assertEqual(stati, [200, 403])

    def test_antworten_ohne_senden_ueber_eine_hilfe(self):
        """Fund 13: Die Schutz-Kopfzeilen schreibt der Handler nur in _senden und in einer Hilfe für Antworten ohne _senden (303, 301, 304, Fehler)."""
        import inspect
        self.assertEqual(inspect.getsource(server.Handler).count("schutz_kopf()"), 1)
        for name in ("send_error", "_zugang_pruefen", "_statisch"):
            self.assertIn("self._kopf_senden(", inspect.getsource(getattr(server.Handler, name)), name)


class ProtokollOhneEingaben(unittest.TestCase):
    """Sicherheit Nr. 9: Sync-Fehler und abgelehntes Wiederherstellen schreiben nur Art und Traceback ohne Meldungstext ins Protokoll."""

    def gedruckt(self, aufruf, debug="") -> str:
        """Führt aufruf aus und liefert alles, was dabei auf stdout ging."""
        from daten import protokoll
        protokoll.zuruecksetzen()
        aus = io.StringIO()
        with mock.patch.dict(os.environ, HO_DEBUG=debug), contextlib.redirect_stdout(aus):
            aufruf()
        return aus.getvalue()

    def test_sync_fehler_ohne_text(self):
        text = self.gedruckt(lambda: sync.fehlertext(ValueError("Notiz-Marke-8")))
        self.assertIn("ValueError", text)
        self.assertNotIn("Notiz-Marke-8", text)
        self.assertIn("Notiz-Marke-8", self.gedruckt(lambda: sync.fehlertext(ValueError("Notiz-Marke-8")), debug="1"))

    def test_fehlertext_mit_traceback_ohne_meldung(self):
        from daten import protokoll
        try:
            raise KeyError("Notiz-Marke-9")
        except KeyError as e:
            fehler = e
        with mock.patch.dict(os.environ, HO_DEBUG=""):
            kurz = protokoll.fehler_text(fehler)
        self.assertIn("KeyError", kurz)
        self.assertIn("test_fehlertext_mit_traceback_ohne_meldung", kurz)
        self.assertNotIn("Notiz-Marke-9", kurz)

    def test_wiederherstellen_abgelehnt_ohne_text(self):
        """Die Umstellung einer eingespielten Datei scheitert mit einer Meldung samt Eingabe: im Protokoll nur die Art."""
        with tempfile.TemporaryDirectory() as ordner:
            d = dbmod.Db(os.path.join(ordner, "z.db"))
            quelle = os.path.join(ordner, "quelle.db")
            with open(quelle, "wb") as f:
                f.write(d.sicherung_bytes())
            with mock.patch.object(dbmod.Db, "_eingespielt_umstellen", side_effect=ValueError("Notiz-Marke-10")):
                text = self.gedruckt(lambda: self.assertRaises(ValueError, d.wiederherstellen, quelle, os.path.join(ordner, "sich")))
        self.assertIn("Wiederherstellen abgelehnt: ValueError", text)
        self.assertNotIn("Notiz-Marke-10", text)


class UpdateLadenFaden(unittest.TestCase):
    """server._laden_starten (Selbst-Update im eigenen Faden): Ein Fehler beim Laden kommt nur mit seiner Art ins Protokoll, der Merker wird wieder frei."""

    def test_fehler_ohne_details_und_merker_frei(self):
        server.protokoll.zuruecksetzen()                     # gedrosselte Meldung: ein früherer Test im selben Prozess schluckte sie sonst
        aus = io.StringIO()
        with mock.patch.object(server.update, "paket_laden", side_effect=OSError("geheim C:/intern")), contextlib.redirect_stdout(aus):
            server._laden_starten("ungenutzt", date(2026, 12, 9)).join(10)
        self.assertIn("Update laden: OSError", aus.getvalue())
        self.assertNotIn("geheim", aus.getvalue())
        self.assertTrue(server._UPDATE_LAEDT.acquire(blocking=False))
        server._UPDATE_LAEDT.release()


class AusweichenDesDienstes(unittest.TestCase):
    """server.erstellen mit ausweichen (Desktop, N2 12.12.2026): Der Dienst weicht auf einen freien Port aus, bleibt auf 127.0.0.1, und HO_HOSTS
    lässt nur den wirklich belegten Port zu, nie den belegten gemerkten."""

    def test_hosts_nennen_den_echten_port(self):
        with tempfile.TemporaryDirectory() as t, socket.socket() as fremd:
            fremd.bind(("127.0.0.1", 0))
            fremd.listen()
            belegt = fremd.getsockname()[1]
            httpd, _ = server.erstellen(t, belegt, "127.0.0.1", "127.0.0.1:{port},localhost:{port}", "geheim", True)
            try:
                host, echt = httpd.server_address[:2]
                erlaubt = httpd.RequestHandlerClass.erlaubte_hosts
            finally:
                httpd.server_close()
        self.assertEqual(host, "127.0.0.1")
        self.assertNotEqual(echt, belegt)
        self.assertEqual(erlaubt, frozenset({f"127.0.0.1:{echt}", f"localhost:{echt}"}))

    def test_ohne_ausweichen_bleibt_der_fehler(self):
        with tempfile.TemporaryDirectory() as t, socket.socket() as fremd:
            fremd.bind(("127.0.0.1", 0))
            fremd.listen()
            with self.assertRaises(OSError):
                server.erstellen(t, fremd.getsockname()[1], "127.0.0.1", "", "geheim")


APP_ORDNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
ROUTER_DATEIEN = ("server.py", *(os.path.join("routen", n) for n in sorted(os.listdir(os.path.join(APP_ORDNER, "routen"))) if n.endswith(".py")))
ROUTE_LITERAL = re.compile(r'r?"(/api/[^"]*[^"/])"')                # Pfade und Pfad-Muster; Präfixe mit „/“ am Ende sind keine eigene Route
# Über die freigegebene Oberfläche (8794) gesperrt (CLAUDE.md „Grenzen“): App beenden, Browser-Wahl, Einrichtung des Synchronisierens (alles außer
# Jetzt und Entscheiden), Wiederherstellen, Zurücksetzen und Update. Antwort 403 mit einer der FERN_MELDUNGEN, sonst 404 (Gegenprobe ohne fern).
FERN_GESPERRT = {
    ("POST", "/api/desktop/beenden"), ("PUT", "/api/desktop/browser"),
    ("PUT", "/api/abgleich"), ("POST", "/api/abgleich/abmelden"), ("POST", "/api/abgleich/einlesen"), ("POST", "/api/abgleich/entfernen"),
    ("POST", "/api/abgleich/handy-entfernen"), ("POST", "/api/abgleich/koppeln"), ("POST", "/api/abgleich/koppeln/annehmen"),
    ("POST", "/api/abgleich/nachweis"), ("POST", "/api/abgleich/netz-bestaetigen"), ("POST", "/api/abgleich/passwort"),
    ("POST", "/api/abgleich/server-abmelden"),
    ("POST", "/api/sicherung/wiederherstellen"), ("POST", "/api/werkseinstellungen"),
    ("PUT", "/api/update"), ("POST", "/api/update/installieren"), ("POST", "/api/update/pruefen"),
}
FERN_MELDUNGEN = {routen_sync.NUR_AM_RECHNER, "Wiederherstellen und Zurücksetzen gehen nur am Rechner, in der App dort."}
# Gibt es in der Desktop-Fassung nicht (nur Handy, Web-App oder Server): an 8794 immer abgelehnt (404, beim Synchronisieren vorher die Fern-Sperre 403).
OHNE_DESKTOP = {"/api/ablage", "/api/ablage/koppeln", "/api/ablage/warten", "/api/abgleich/datei", "/api/handysicherung", "/api/handysicherung/jetzt",
                "/api/handysicherung/passwort", "/api/handysicherung/wiederherstellen"}
# Über 8794 bewusst erlaubt: Lesen, Zeiten, Regeln, Profile, Demo, Synchronisieren jetzt und Entscheiden. Neue Routen müssen hier oder oben stehen.
FERN_ERLAUBT = {
    "/api/abgleich/entscheiden", "/api/abgleich/jetzt", "/api/abschnitt", "/api/abschnitte", "/api/buero", "/api/demo", "/api/einrichtung",
    "/api/familientage", "/api/feiertage", "/api/freizeit", "/api/freizeit/verlauf", "/api/gleitzeit", "/api/gleitzeit/verlauf", "/api/heute",
    "/api/jahreswechsel", "/api/jahreswechsel/erledigt", "/api/konfig", "/api/konfig/vorschau", "/api/krank", "/api/krank/vorschau",
    "/api/nachweiskopf", "/api/papierkorb", "/api/papierkorb/loeschen", "/api/papierkorb/wiederherstellen", "/api/planung",
    "/api/planung/vorschau", "/api/profile", "/api/profile/import", "/api/profile/loeschen", "/api/profile/schalten", "/api/profile/wahl",
    "/api/pruefen", "/api/pruefen/ignorieren", "/api/quote/ampel", "/api/rueckgaengig", "/api/rueckgaengig/ende", "/api/selbsttest",
    "/api/sicherung", "/api/sicherung/info", "/api/sicherung/liste", "/api/stand/warten", "/api/startwerte", "/api/stempel", "/api/suche", "/api/tag", "/api/tage",
    "/api/urlaub", "/api/version", "/api/zeitraeume", "/api/zutun", "/api/zutun/ausblenden", "/api/zutun/fehlend",
    r"/api/(?:monat|monatsnachweis|woche|jahr|horest|urlaub|krank|steuer|kalender|feiertage|gleitzeit/verlauf|kappung)/(\d{4})",
    r"/api/abschnitt/(\d{1,9})", r"/api/export(\.json|\.csv)", r"/api/feiertage/(\d{4})", r"/api/gleitzeit/verlauf/(\d{4})",
    r"/api/horest/(\d{4})/(\d{1,2})", r"/api/jahr/(\d{4})(\.pdf)?", r"/api/kalender(?:/(\d{4}))?\.ics", r"/api/kappung/(\d{4})",
    r"/api/konfig/(\d{4}-\d{2}-\d{2})", r"/api/krank/(\d{4})", r"/api/monat/(\d{4})/(\d{1,2})(\.pdf|\.xlsx|\.csv)?",
    r"/api/monatsnachweis/(\d{4})/(\d{1,2})(?:(/mit-zeiten)?\.(pdf|docx))?", r"/api/planung/([\d_,\-]+)\.ics",
    r"/api/planung/(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})_(\w+)", r"/api/profile/(\d{1,3})\.json", r"/api/quote/ampel(?:/(\d{4})/(\d{1,2}))?",
    r"/api/sicherung/davor/([\w.\-]+)", r"/api/steuer/(\d{4})(\.xlsx|\.pdf)?", r"/api/urlaub/(\d{4})", r"/api/woche/(\d{4})/(\d{1,2})",
}


def routen_im_router() -> set:
    """Alle Pfade und Pfad-Muster unter /api/, die der Router (app/server.py und app/routen/*.py) kennt, aus dem Quelltext gelesen: Der Router ist eine Kette von
    Abfragen, keine Tabelle. So fällt jede neue Route im Test FernAnschlussSperrt auf, bis sie eingeordnet ist."""
    pfade = set()
    for name in ROUTER_DATEIEN:
        with open(os.path.join(APP_ORDNER, name), encoding="utf-8") as f:
            pfade |= set(ROUTE_LITERAL.findall(f.read()))
    return pfade


class FernAnschlussSperrt(unittest.TestCase):
    """Härtung F3 (14.12.2026): Über die freigegebene Oberfläche (8794, Handler.fern) lehnt die Desktop-Fassung jede Route ab, die laut CLAUDE.md
    dort gesperrt ist. Die Routen kommen aus dem Router selbst; eine neue Route muss eingeordnet werden."""

    def setUp(self):
        """Desktop-Dienst mit leerem Wegwerf-Ordner, eingetragen als Dienst der Oberflächen-Freigabe, ohne Zugangsgeheimnis (hier zählt die Route)."""
        umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop", "HO_FENSTER": "", "HO_OHNE_UPDATE": "1"})
        umgebung.start()
        self.addCleanup(umgebung.stop)
        ordner = tempfile.mkdtemp(dir=os.environ.get("TEMP"))
        self.addCleanup(shutil.rmtree, ordner, True)
        self.httpd, self.db = server.erstellen(ordner, 0, "127.0.0.1", "", "")
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.handler = self.httpd.RequestHandlerClass
        self.beenden = mock.Mock()
        for name, wert in (("beenden", self.beenden), ("update_jetzt", mock.Mock(side_effect=AssertionError("über 8794 gefragt")))):
            p = mock.patch.object(self.handler, name, wert, create=True)
            p.start()
            self.addCleanup(p.stop)
        eintrag = mock.patch.dict(anschluesse._oberflaeche, dienst=self.httpd)
        eintrag.start()
        self.addCleanup(eintrag.stop)

    def frage(self, methode: str, pfad: str, fern: bool = True) -> tuple:
        """Schickt eine Schreibanfrage, die sonst durchginge ({"bestaetigt": true}), über 8794 (fern) oder den eigenen Anschluss -> (Status, Meldung)."""
        with mock.patch.object(self.handler, "fern", fern):
            c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
            try:
                c.request(methode, pfad, body=json.dumps({"bestaetigt": True, "wahl": "standard"}).encode(), headers={"Content-Type": "application/json"})
                r = c.getresponse()
                return r.status, json.loads(r.read() or b"{}").get("fehler")
            finally:
                c.close()

    def test_jede_route_ist_eingeordnet(self):
        """Jeder Pfad des Routers steht in genau einer Liste: gesperrt, ohne Desktop oder erlaubt. Keine Liste nennt einen Pfad, den es nicht gibt."""
        gesperrt = {p for _, p in FERN_GESPERRT}
        listen = (gesperrt, OHNE_DESKTOP, FERN_ERLAUBT)
        router = routen_im_router()
        self.assertEqual(sorted(router - set().union(*listen)), [], "neue Route: in FERN_GESPERRT, OHNE_DESKTOP oder FERN_ERLAUBT eintragen")
        self.assertEqual(sorted(set().union(*listen) - router), [], "Route gibt es nicht mehr")
        self.assertEqual(sum(map(len, listen)), len(set().union(*listen)), "Pfad in mehr als einer Liste")

    def test_gesperrte_routen_lehnt_8794_ab(self):
        """Gesperrte Route über 8794: 403 mit der Meldung der Fern-Sperre, oder 404, wo sie am eigenen Anschluss durchgeht. Nichts wird ausgeführt."""
        for methode, pfad in sorted(FERN_GESPERRT):
            with self.subTest(methode=methode, pfad=pfad):
                status, meldung = self.frage(methode, pfad)
                if status == 404:
                    self.assertNotEqual(self.frage(methode, pfad, fern=False)[0], 404, "404 nicht wegen der Fern-Sperre")
                else:
                    self.assertEqual((status, meldung in FERN_MELDUNGEN), (403, True), meldung)
        time.sleep(0.6)                                       # beenden käme verzögert (threading.Timer 0.4 s); nur die Gegenprobe darf es auslösen
        self.assertEqual(self.beenden.call_count, 1)

    def test_routen_ohne_desktop_an_8794_nicht_gefunden(self):
        """Routen, die es in der Desktop-Fassung nicht gibt, lehnt 8794 für jede schreibende Methode ab (404 oder die Fern-Sperre 403)."""
        for pfad in sorted(OHNE_DESKTOP):
            for methode in ("POST", "PUT", "DELETE"):
                with self.subTest(methode=methode, pfad=pfad):
                    self.assertIn(self.frage(methode, pfad)[0], (403, 404))


class BetriebsprotokollOhnePersonendaten(unittest.TestCase):
    """Optimierung 16.12.2026 (Punkt 3/4): Neue Protokollzeilen (Sync je Durchgang, Tagesübersicht der Ablage, Fehler der Automatik) tragen nur
    Arten und Zahlen: nie Dateinamen der Sync-Dateien (Gerätekennung), Pfade, Adressen, Fehlertexte oder Personen."""

    GERAET = "00000000000000aa"

    def test_ablage_uebersicht_nur_zahlen(self):
        from routen import routen_ablage
        from routen.eingabe import Fehler
        zaehler = anmeldedienst.Tageszaehler("Ablage", ("abrufe", "schreibzugriffe", "fehler"))
        h = mock.Mock(daten_ordner="")
        h._ablage = mock.Mock(side_effect=Fehler(f"Nicht gefunden {self.GERAET}", 404))
        aus = io.StringIO()
        with mock.patch.object(routen_ablage, "ABLAGE_ZAEHLER", zaehler), contextlib.redirect_stdout(aus):
            with self.assertRaises(Fehler):
                routen_ablage.AblageRouten._routen_ablage(h, "GET", f"/api/ablage/abgleich-{self.GERAET}.zsich", None, False)
            zaehler.zaehlen("abrufe", date(2099, 1, 1))
        self.assertRegex(aus.getvalue(), r"^Ablage am \d\d\.\d\d\.\d{4}: 0 abrufe, 0 schreibzugriffe, 1 fehler\n$")

    def test_sync_zeile_ohne_fehlertext_und_ziel(self):
        aus = io.StringIO()
        ziel = f"https://geheim.example/{self.GERAET}"                       # automatik_schritt ist ersetzt: das Ziel wird nur weitergereicht
        ergebnis = {"ok": False, "fehler": f"/srv/person/{self.GERAET}.zsich kaputt", "uebernommen": 0, "geraete": 1}
        with mock.patch.object(sync, "automatik_schritt", return_value=((1, None, 0), ergebnis)), contextlib.redirect_stdout(aus):
            server._sync_schritt("netz", None, "", ziel, datetime(2031, 1, 1), (0, None))
        for verboten in (self.GERAET, "geheim", "/srv", "kaputt"):
            self.assertNotIn(verboten, aus.getvalue())

    def test_automatik_fehler_ohne_meldungstext(self):
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            server._versuchen("Test-Schritt-Sicherheit", mock.Mock(side_effect=OSError(f"/srv/person/{self.GERAET}")))
        self.assertIn("OSError", aus.getvalue())
        self.assertNotIn(self.GERAET, aus.getvalue())
        self.assertNotIn("/srv", aus.getvalue())

    def test_gesund_gibt_nichts_aus(self):
        """Der Healthcheck-Befehl liefert nur den Rückgabewert; Docker speichert seine Ausgabe sonst im Status des Containers."""
        aus, daten = io.StringIO(), tempfile.mkdtemp()             # eigener Ordner: main() sieht dort nach der Personenliste
        self.addCleanup(shutil.rmtree, daten, ignore_errors=True)
        with mock.patch.object(anmeldedienst.anmelde_betrieb, "_health_lesen", return_value={"ok": True, "alter_nachtsicherung_stunden": 99}), \
                mock.patch.object(anmeldedienst.os, "umask"), contextlib.redirect_stdout(aus), contextlib.redirect_stderr(aus):
            self.assertEqual(anmeldedienst.main(["gesund"], daten=daten), 1)
        self.assertEqual(aus.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
