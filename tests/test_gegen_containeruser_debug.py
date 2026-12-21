# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Team CONTAINER-USER (Debugging 29.11.2026): Server (Docker) ab Werk ohne Root, Notdienst bei gesperrtem Datenordner,
Umstellung im Ausroll-Skript. Unabhängig vom Team geschrieben, nur Grenzfälle: echter Start von app/server.py, Schreibprobe ohne Spuren,
Notdienst bei kaputten Anfragen, Compose-Zeilen in anderer Schreibweise. Nie Netz nach außen, nie der echte Server, nie die echte Datenbank.
Zählregeln (Jahreswechsel, Schaltjahr, Mitternacht …) berührt der Auftrag nicht: Schreibprobe und Notdienst hängen von keinem Datum ab."""
import contextlib
import http.client
import io
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
sys.path.insert(0, os.path.join(WURZEL, "app"))
sys.path.insert(0, os.path.join(WURZEL, "anmeldedienst"))
import server  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)
from tests.vorlage import SERVER_TAKT  # noqa: E402
try:   # Ausroll-Skript und Anmeldedienst fehlen in der Weitergabe (dort ist diese Datei nicht in OHNE_TESTS): dann übersprungen statt rot
    from werkzeuge.bauen import weitergabe_bauen, zeiterfassung_ausrollen as ausrollen  # noqa: E402
    import anmeldedienst  # noqa: E402
    anmeldedienst.notdienst_oder_none
except (ImportError, AttributeError):
    raise unittest.SkipTest("Ausroll-Skript oder Anmeldedienst fehlt (Weitergabe)") from None

START_WARTEN_S = 20


def gesperrter_ordner(test: unittest.TestCase) -> str:
    """Ein „Datenordner“, der eine Datei ist: auf jedem System sicher nicht beschreibbar (chmod sperrt unter Windows keine Ordner)."""
    temp = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, temp, True)
    pfad = os.path.join(temp, "data")
    open(pfad, "w").close()
    return pfad


def notdienst_starten(test: unittest.TestCase, modul, *ordner) -> int:
    """Notdienst von modul für die Ordner auf 127.0.0.1 starten (Ausgabe verschluckt). -> Port."""
    with contextlib.redirect_stdout(io.StringIO()):
        httpd = modul.notdienst_oder_none(*ordner, 0, "127.0.0.1")
    test.assertIsNotNone(httpd)
    threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
    test.addCleanup(httpd.server_close)
    test.addCleanup(httpd.shutdown)
    return httpd.server_address[1]


def roh_senden(port: int, anfrage: bytes) -> bytes:
    """anfrage roh senden, Antwort bis zum Ende der Verbindung lesen."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(anfrage)
        antwort = b""
        while stueck := s.recv(4096):
            antwort += stueck
    return antwort


class SchreibprobeOhneSpuren(unittest.TestCase):
    """daten_beschreibbar / ordner_beschreibbar prüfen echt, hinterlassen aber nichts und legen keine Datenbank an."""

    def test_leerer_ordner_bleibt_leer(self):
        """Probe in einem leeren Ordner: True, danach keine Datei darin (keine leere zeiterfassung.db, keine Probedatei)."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        self.assertTrue(server.daten_beschreibbar(ordner))
        self.assertTrue(anmeldedienst.ordner_beschreibbar(ordner))
        self.assertEqual([], os.listdir(ordner))

    def test_vorhandene_datenbank_unveraendert(self):
        """Probe öffnet die Datenbank nur zum Anhängen: Inhalt Byte für Byte gleich."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        db = os.path.join(ordner, "zeiterfassung.db")
        with open(db, "wb") as f:
            f.write(b"SQLite format 3\x00" + bytes(range(256)))
        with open(db, "rb") as f:
            vorher = f.read()
        self.assertTrue(server.daten_beschreibbar(ordner))
        with open(db, "rb") as f:
            self.assertEqual(vorher, f.read())

    def gesperrt_bei(self, gesperrt_name: str, pruefung, *namen) -> bool:
        """Ordner mit den Dateien namen; open auf gesperrt_name wirft PermissionError (gehört noch root). -> Ergebnis der Prüfung."""
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        for name in namen:
            open(os.path.join(ordner, name), "w").close()
        echt, ziel = open, os.path.join(ordner, gesperrt_name)

        def oeffnen(pfad, *a, **k):
            """Nur die gesperrte Datei scheitert, alles andere echt."""
            if os.fspath(pfad) == ziel:
                raise PermissionError(13, "Permission denied")
            return echt(pfad, *a, **k)
        with mock.patch("builtins.open", oeffnen):
            return pruefung(ordner)

    def test_wal_von_root_zaehlt_als_gesperrt(self):
        """Nur die Begleitdatei -wal gehört root (SQLite schreibt sie bei jedem Speichern): gesperrt."""
        self.assertFalse(self.gesperrt_bei("zeiterfassung.db-wal", server.daten_beschreibbar, "zeiterfassung.db", "zeiterfassung.db-wal"))

    def test_geraet_json_von_root_zaehlt_als_gesperrt(self):
        """geraet.json gehört root (Synchronisierung schreibt sie): gesperrt."""
        self.assertFalse(self.gesperrt_bei("geraet.json", server.daten_beschreibbar, "geraet.json"))

    def test_personenliste_von_root_zaehlt_als_gesperrt(self):
        """Anmeldedienst: Personenliste gehört root: gesperrt."""
        self.assertFalse(self.gesperrt_bei(anmeldedienst.PERSONEN_DATEI, anmeldedienst.ordner_beschreibbar, anmeldedienst.PERSONEN_DATEI))


class NotdienstGrenzen(unittest.TestCase):
    """Notdienst bei kaputten oder ungewöhnlichen Anfragen: immer dieselbe 503-Seite, kein Hängen, kein Echo der Anfrage."""

    def test_head_ohne_koerper(self):
        """HEAD: 503, Content-Length der Seite, aber kein Körper."""
        port = notdienst_starten(self, server, gesperrter_ordner(self))
        v = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        v.request("HEAD", "/health")
        a = v.getresponse()
        self.assertEqual(503, a.status)
        self.assertGreater(int(a.getheader("Content-Length")), 0)
        self.assertEqual(b"", a.read())

    def test_grosse_angekuendigte_laenge_haengt_nicht(self):
        """Content-Length 999999 ohne Körper: Antwort sofort (liest nicht auf Vorrat), Verbindung danach zu."""
        for modul in (server, anmeldedienst):
            port = notdienst_starten(self, modul, gesperrter_ordner(self))
            antwort = roh_senden(port, b"POST /api/kommen HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: 999999\r\n\r\n")
            self.assertTrue(antwort.startswith(b"HTTP/1.0 503") or antwort.startswith(b"HTTP/1.1 503"), modul.__name__)

    def test_kaputte_laenge(self):
        """Content-Length „abc“ und „-5“: 503 mit dem festen Text, kein 400 von http.server, kein Absturz."""
        port = notdienst_starten(self, server, gesperrter_ordner(self))
        for laenge in (b"abc", b"-5"):
            antwort = roh_senden(port, b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: " + laenge + b"\r\n\r\n")
            self.assertIn(b" 503 ", antwort.split(b"\r\n", 1)[0], laenge)
            self.assertIn(server.TEXT_DATEN_GESPERRT.encode("utf-8"), antwort)

    def test_null_laenge(self):
        """Content-Length 0 (Grenzfall 0): normale 503-Antwort."""
        port = notdienst_starten(self, server, gesperrter_ordner(self))
        antwort = roh_senden(port, b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        self.assertIn(b" 503 ", antwort.split(b"\r\n", 1)[0])

    def test_kein_echo_von_pfad_oder_kopf(self):
        """Pfad, Origin und Host der Anfrage tauchen in der Antwort nicht auf (kein Spiegeln fremder Eingaben)."""
        port = notdienst_starten(self, anmeldedienst, gesperrter_ordner(self))
        v = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        v.request("PUT", "/<script>marke1</script>", body=b'{"a":1}',
                  headers={"Content-Type": "application/json", "Origin": "https://marke2.example", "Host": "marke3.example"})
        a = v.getresponse()
        text = a.read()
        self.assertEqual(503, a.status)
        for marke in (b"marke1", b"marke2", b"marke3", b"<script>"):
            self.assertNotIn(marke, text)
        for _, wert in a.getheaders():
            self.assertNotIn("marke", wert)

    def test_delete_fremde_seite_aendert_nichts(self):
        """DELETE von fremder Seite ohne JSON-Kopf: 503, der gesperrte Ordner bleibt unberührt."""
        gesperrt = gesperrter_ordner(self)
        port = notdienst_starten(self, server, gesperrt)
        v = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        v.request("DELETE", "/api/tag/2026-12-31", headers={"Origin": "https://fremd.example", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(503, v.getresponse().status)
        self.assertTrue(os.path.isfile(gesperrt))
        self.assertEqual(0, os.path.getsize(gesperrt))


class AnmeldedienstMehrereOrdner(unittest.TestCase):
    """Anmeldedienst prüft /data und den Personenordner: jeder gesperrte zählt, das Log nennt genau die gesperrten."""

    def test_nur_personenordner_gesperrt(self):
        """/data beschreibbar, Personenordner gesperrt: trotzdem Notdienst, Log nennt nur den Personenordner."""
        frei = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, frei, True)
        gesperrt = gesperrter_ordner(self)
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            httpd = anmeldedienst.notdienst_oder_none(frei, gesperrt, 0, "127.0.0.1")
        self.assertIsNotNone(httpd)
        httpd.server_close()
        self.assertIn(gesperrt, aus.getvalue())
        self.assertNotIn(f"Ordner {frei} ", aus.getvalue())

    def test_beide_frei_kein_notdienst(self):
        """Beide beschreibbar (der Personenordner fehlt noch und wird angelegt): None."""
        frei = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, frei, True)
        self.assertIsNone(anmeldedienst.notdienst_oder_none(frei, os.path.join(frei, "personen"), 0, "127.0.0.1"))
        self.assertTrue(os.path.isdir(os.path.join(frei, "personen")))


class EchterStartDerApp(unittest.TestCase):
    """app/server.py als eigener Prozess mit gesperrtem HO_DATEN: kein Absturz, Meldung im Log, /health 503 (Integrationsgrenze)."""

    def test_start_mit_gesperrtem_ordner(self):
        """Prozess läuft weiter, Log nennt Ordner und Startzeile, /health 503 ohne Pfad."""
        gesperrt = gesperrter_ordner(self)
        umgebung = {**os.environ, "HO_DATEN": gesperrt, "PORT": "0", "HOST": "127.0.0.1", "PYTHONPATH": os.path.join(WURZEL, "app"),
                    "PYTHONIOENCODING": "utf-8"}
        p = subprocess.Popen([sys.executable, os.path.join(WURZEL, "app", "server.py")], env=umgebung, cwd=WURZEL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close()))
        zeilen, ende = [], time.monotonic() + START_WARTEN_S
        port = None
        while port is None and time.monotonic() < ende:
            zeile = p.stdout.readline().decode("utf-8", "replace")
            if not zeile:
                break
            zeilen.append(zeile)
            if m := re.search(r"gesperrt auf Port (\d+)", zeile):
                port = int(m.group(1))
        self.assertIsNotNone(port, "".join(zeilen))
        self.assertIn(gesperrt, "".join(zeilen))
        self.assertIsNone(p.poll())
        v = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        v.request("GET", "/health")
        a = v.getresponse()
        text = a.read().decode("utf-8")
        self.assertEqual(503, a.status)
        self.assertNotIn(gesperrt, text)
        self.assertNotIn("Traceback", "".join(zeilen))


B = "1026:100"                                             # Besitzer des Datenordners (DSM-Benutzer), Ziel der Umstellung


class ComposeSchreibweisen(unittest.TestCase):
    """Einhängungen, wie Menschen sie schreiben: datenquellen findet jeden beschreibbaren Ordner für den chown oder bricht ab, nie still vergessen;
    ohne_root ändert nur die Zeile user. Angepasst 30.11.2026: der Dienst rechte ist weg, der chown läuft über ssh (zeiterfassung_ausrollen)."""

    KOPF = 'services:\n  zeiterfassung:\n    image: python:3.15-slim\n    # user: "1000:1000"\n    volumes:\n'

    def test_rw_endung_zaehlt_als_beschreibbar(self):
        """/x/data:/data:rw zählt, nur lesende (:ro) nicht."""
        self.assertEqual(["/x/data"], ausrollen.datenquellen(self.KOPF + "      - /x/data:/data:rw\n      - /x/app:/app:ro\n"))

    def test_windows_zeilenenden_ueber_datei(self):
        """compose.yaml mit CRLF (am PC bearbeitet): compose_lesen liest sie, Umstellung gelingt wie mit LF."""
        ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ziel, True)
        with open(os.path.join(ziel, "compose.yaml"), "w", encoding="utf-8", newline="\r\n") as f:
            f.write(self.KOPF + "      - /x/data:/data\n")
        with mock.patch.object(ausrollen, "QUELLE", tempfile.mkdtemp()):
            self.assertEqual("ja", ausrollen.umstellung_zustand({"ziel": ziel, "benutzer": B}))   # 30.11.2026: Zustand aus plan (Quelle ohne compose.yaml)
        self.assertIn(f'    user: "{B}"\n', ausrollen.ohne_root(ausrollen.compose_lesen(ziel), B))

    def test_ordner_in_anfuehrungszeichen(self):
        """- "/x/data:/data": Quelle ohne Anführungszeichen (sonst gäbe chown einen Ordner /x/data" nicht) oder Abbruch, nie ein kaputter Pfad."""
        try:
            quellen = ausrollen.datenquellen(self.KOPF + '      - "/x/data:/data"\n')
        except ausrollen.Abbruch:
            return
        self.assertEqual(["/x/data"], quellen)

    def test_ordner_mit_kommentar_dahinter(self):
        """- /x/data:/data  # Daten: zählt mit (sonst bliebe der Ordner root und die App im Notdienst) oder Abbruch."""
        try:
            quellen = ausrollen.datenquellen(self.KOPF + "      - /x/data:/data  # Daten\n      - /x/ablage:/ablage\n")
        except ausrollen.Abbruch:
            return
        self.assertEqual(["/x/data", "/x/ablage"], quellen)

    def test_nur_die_zeile_user_aendert_sich(self):
        """ohne_root: genau eine Zeile anders, kein Dienst und keine Abhängigkeit dazu; der Rückweg ist die alte Datei selbst."""
        alt = self.KOPF + "      - /x/data:/data\n"
        neu = ausrollen.ohne_root(alt, B)
        self.assertEqual([f'    user: "{B}"'], [z for z in neu.splitlines() if z not in alt.splitlines()])
        self.assertEqual(len(alt.splitlines()), len(neu.splitlines()))


class PaketOhneHeimnetz(unittest.TestCase):
    """compose.yaml im Server-Paket: ohne Root ab Werk, aber keine IP-Adressen oder Pfade eines echten Servers."""

    def test_keine_adressen_im_paket(self):
        """nas_compose: kein IPv4-Literal außer 127.0.0.1/0.0.0.0, kein Volume-Pfad eines Servers."""
        text = weitergabe_bauen.nas_compose()
        self.assertIn('user: "${PUID:?', text)
        adressen = set(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text)) - {"127.0.0.1", "0.0.0.0"}
        self.assertEqual(set(), adressen)
        self.assertNotIn("/volume" + "1", text)   # zusammengesetzt: die Sperrliste der Weitergabe findet das Wort sonst hier


if __name__ == "__main__":
    unittest.main()
