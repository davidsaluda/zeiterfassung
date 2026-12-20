# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kern des Dienstes (Sicherheits- und Code-Prüfung 19.11.2026, Bereich „server“): Reihenfolge der Schlösser, Host-Prüfung ohne HO_HOSTS,
Prüfungen vor dem Lesen des Körpers, Abschalten der Freigaben wirkt auch auf offene Verbindungen, CSP ohne fremde Adressen.
Nur Temp-Ordner und 127.0.0.1, keine echte Datenbank."""
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from daten import sync
from routen import anschluesse
from routen import routen_sync
import server
from daten import sicherung
from tests.vorlage import SERVER_TAKT

GROSS = 8 * 1024 * 1024                                     # Content-Length an der Grenze, der Körper kommt nie


def _dienst(h):
    """Startet einen Dienst mit der Handler-Klasse h auf einem freien Anschluss -> (Dienst, Anschluss)."""
    d = server.Dienst(("127.0.0.1", 0), h)
    threading.Thread(target=d.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
    return d, d.server_address[1]


def _erste_zeile(port: int, anfrage: bytes, frist: float = 2.0) -> bytes:
    """Schickt eine rohe Anfrage und liest die Statuszeile der Antwort; b"" bei geschlossener Verbindung, b"<keine Antwort>" nach der Frist."""
    with socket.create_connection(("127.0.0.1", port)) as s:
        s.settimeout(frist)
        s.sendall(anfrage)
        try:
            return s.recv(200).split(b"\r\n")[0]
        except socket.timeout:
            return b"<keine Antwort>"


def _status(port: int, methode: str, pfad: str, kopf: dict, koerper: bytes = None, frist: float = 10):
    """Eine Anfrage mit genau diesen Kopfzeilen (auch Host) -> (Status, Körper als dict)."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=frist)
    try:
        c.putrequest(methode, pfad, skip_host=True, skip_accept_encoding=True)
        for k, v in {**kopf, "Content-Length": str(len(koerper or b""))}.items():
            c.putheader(k, v)
        c.endheaders(koerper)
        r = c.getresponse()
        roh = r.read()
        return r.status, (json.loads(roh) if r.getheader("Content-Type", "").startswith("application/json") else {})
    finally:
        c.close()


class LangsamZiel(sicherung.OrdnerZiel):
    """Ordner als Speicherort, dessen Liste so lange braucht wie ein Abruf bei GitHub oder beim eigenen Server."""
    def sync_namen(self):
        """Wartet eine Sekunde, dann die Namen wie beim Ordner."""
        time.sleep(1.0)
        return super().sync_namen()


class SchloesserInFesterReihenfolge(unittest.TestCase):
    """Fund 1 (hoch): POST /api/abgleich/* nahm db.lock und wartete dann auf sync._SCHLOSS, die Automatik nimmt erst _SCHLOSS, dann db.lock."""

    def setUp(self):
        """Startet einen Desktop-Server nur auf 127.0.0.1 mit Zugangsgeheimnis und Passwort und legt eine Ablage an."""
        self.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop"})
        self.umgebung.start()
        self.ordner = tempfile.mkdtemp()
        self.geheim = "ab" * 32
        self.httpd, self.db = server.erstellen(self.ordner, 0, "127.0.0.1", "127.0.0.1:{port}", self.geheim)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.port = self.httpd.server_address[1]
        sicherung.passwort_setzen(self.ordner, "x" * 12)
        self.ablage = tempfile.mkdtemp()
        self.httpd.RequestHandlerClass.handy_ziel = sicherung.OrdnerZiel(self.ablage)

    def tearDown(self):
        """Hält den Server an, schließt ihn und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def jetzt_synchronisieren(self, frist=10):
        """POST /api/abgleich/jetzt wie die Oberfläche beim Zurückkehren in die App."""
        return _status(self.port, "POST", "/api/abgleich/jetzt", {"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json",
                                                                   "Cookie": f"{server.ZUGANG_COOKIE}={self.geheim}"}, b"{}", frist)[0]

    def test_jetzt_synchronisieren_waehrend_der_automatik(self):
        """Die Automatik synchronisiert gerade (hält _SCHLOSS, liest langsam); die Oberfläche schickt „Jetzt synchronisieren“. Beide kommen durch, die Datenbank bleibt frei."""
        automatik = threading.Thread(target=sync.synchronisieren, args=(self.db, self.ordner, LangsamZiel(self.ablage)), daemon=True)
        automatik.start()
        time.sleep(0.3)
        self.assertEqual(self.jetzt_synchronisieren(), 200)
        automatik.join(10)
        self.assertFalse(automatik.is_alive())
        self.assertTrue(self.db.lock.acquire(timeout=2))
        self.db.lock.release()

    def test_netz_zugriffe_nicht_unter_dem_datenbank_schloss(self):
        """Während „Jetzt synchronisieren“ auf den eigenen Server wartet, liest und schreibt die Oberfläche weiter."""
        im_netz = threading.Event()

        def langsamer_server(ordner, warten=None, melden=False):
            """Wie ein langsamer eigener Server: antwortet nach einer Sekunde, dass er nicht erreichbar ist."""
            im_netz.set()
            time.sleep(1.0)
            return None
        with mock.patch.object(routen_sync, "netz_ziel", langsamer_server):
            anfrage = threading.Thread(target=self.jetzt_synchronisieren, daemon=True)
            anfrage.start()
            self.assertTrue(im_netz.wait(5))
            frei = self.db.lock.acquire(timeout=0.5)
            if frei:
                self.db.lock.release()
            anfrage.join(10)
        self.assertTrue(frei)

    def test_sync_schloss_darf_derselbe_faden_erneut_nehmen(self):
        """Die Route hält sync._SCHLOSS und ruft darin synchronisieren, das es noch einmal nimmt: Das geht nur mit einem RLock."""
        self.assertTrue(sync._SCHLOSS.acquire(timeout=5))
        try:
            erneut = sync._SCHLOSS.acquire(timeout=1)
            if erneut:
                sync._SCHLOSS.release()
        finally:
            sync._SCHLOSS.release()
        self.assertTrue(erneut)


class HostOhneListe(unittest.TestCase):
    """Fund 2 (hoch): Ohne HO_HOSTS nahm der Server jede Host-Angabe an; eine fremde Seite käme per DNS-Rebinding an alle Daten."""

    def setUp(self):
        """Startet einen Server als Fassung „server“ im Hintergrund."""
        self.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "server"})
        self.umgebung.start()
        self.httpd, _ = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        """Hält den Server an, schließt ihn und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def test_fremder_name_bekommt_421_mit_hinweis(self):
        """Ein Name statt IP oder localhost: 421 mit einem Satz, was einzutragen ist, ohne die Angabe selbst oder die Liste zu wiederholen."""
        for host in (f"rebind.example:{self.port}", "rebind.example", "", f"127.0.0.1.example:{self.port}"):
            status, antwort = _status(self.port, "GET", "/api/sicherung", {"Host": host})
            self.assertEqual(status, 421, host)
            self.assertIn("Unbekannte Adresse", antwort["fehler"])
            self.assertIn("HO_HOSTS", antwort["fehler"])
            self.assertNotIn("rebind", antwort["fehler"])
        self.assertEqual(_status(self.port, "GET", "/", {"Host": "rebind.example"})[0], 421)     # auch die Seite selbst

    def test_ip_und_localhost_gehen_weiter(self):
        """Am selben Rechner (127.0.0.1, localhost) und über eine IP im Netz bleibt alles wie bisher."""
        for host in (f"127.0.0.1:{self.port}", f"localhost:{self.port}", "LOCALHOST", "127.0.0.1", f"[::1]:{self.port}", f"192.0.2.10:{self.port}"):
            self.assertEqual(_status(self.port, "GET", "/api/version", {"Host": host})[0], 200, host)

    def test_unvollstaendige_liste_nennt_ho_hosts(self):
        """Mit Liste, aber ohne den Namen (z. B. ein zweiter Name des Proxys vergessen): derselbe Satz, was einzutragen ist."""
        h = type("T", (self.httpd.RequestHandlerClass,), {"erlaubte_hosts": frozenset({"zeit.example"}), "antworten": {}})
        d, port = _dienst(h)
        try:
            status, antwort = _status(port, "GET", "/api/version", {"Host": "zweiter.example"})
        finally:
            d.shutdown()
            d.server_close()
        self.assertEqual((status, antwort["fehler"]), (421, server.NAME_EINTRAGEN))

    def test_lokale_fassung_ohne_hinweis_auf_ho_hosts(self):
        """Desktop und Handy setzen ihre Liste selbst; die Person kann HO_HOSTS dort nicht eintragen: nur „Unbekannte Adresse“."""
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop"}):
            for liste in (frozenset(), frozenset({"127.0.0.1:1"})):
                d, port = _dienst(type("T", (self.httpd.RequestHandlerClass,), {"erlaubte_hosts": liste, "antworten": {}}))
                try:
                    self.assertEqual(_status(port, "GET", "/api/version", {"Host": "rebind.example"}), (421, {"fehler": server.UNBEKANNTE_ADRESSE}), liste)
                finally:
                    d.shutdown()
                    d.server_close()

    def test_browser_fassung_ohne_netz_bleibt_offen(self):
        """Die Web-App ohne Server (Pyodide) hat keinen Anschluss im Netz und schickt „Host: app“: Dort gibt es kein DNS-Rebinding."""
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "browser"}):
            self.assertEqual(_status(self.port, "GET", "/api/version", {"Host": "app"})[0], 200)

    def test_start_meldet_leere_liste(self):
        """python app/server.py ohne HO_HOSTS: Das Start-Protokoll sagt, dass nur IP und localhost gelten und was einzutragen ist."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as daten:
            umgebung = {**os.environ, "HO_DATEN": daten, "PORT": str(port), "HOST": "127.0.0.1", "HO_HOSTS": "", "HO_PLATTFORM": "server", "PYTHONIOENCODING": "utf-8"}
            dienst = subprocess.Popen([sys.executable, os.path.abspath(server.__file__)], env=umgebung, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                bis = time.monotonic() + 30
                while True:
                    try:
                        self.assertEqual(_status(port, "GET", "/health", {"Host": f"127.0.0.1:{port}"})[0], 200)
                        break
                    except OSError:
                        self.assertLess(time.monotonic(), bis, "Dienst startet nicht")
                        time.sleep(0.2)
            finally:
                dienst.terminate()
                ausgabe = dienst.communicate(timeout=10)[0].decode("utf-8", "replace")
        self.assertIn("HO_HOSTS", ausgabe)


class KoerperErstNachDerPruefung(unittest.TestCase):
    """Fund 4 (mittel): Der Körper (bis 8 MB) wurde vor Host-, Zugangs- und Pfadprüfung gelesen; ein Gerät ohne Cookie hielt so Threads und Speicher."""

    def setUp(self):
        """Stellt die Fassung „desktop“ ein und erstellt einen Handler ohne laufenden Dienst."""
        self.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop"})
        self.umgebung.start()
        self.h, _ = server.handler_erstellen(tempfile.mkdtemp())
        self.dienste = []

    def tearDown(self):
        """Hält alle gestarteten Dienste an und stellt die Umgebung wieder her."""
        for d in self.dienste:
            d.shutdown()
            d.server_close()
        self.umgebung.stop()

    def port(self, **werte):
        """Ein Anschluss mit einer abgeleiteten Handler-Klasse (z. B. fern oder nur_ablage), bei fern und nur_ablage als eingeschaltete Freigabe eingetragen."""
        d, port = _dienst(type("T", (self.h,), {"antworten": {}, **werte}))
        self.dienste.append(d)
        for merkmal, freigabe in (("fern", anschluesse._oberflaeche), ("nur_ablage", anschluesse._freigabe)):
            if werte.get(merkmal):
                eintrag = mock.patch.dict(freigabe, dienst=d)
                eintrag.start()
                self.addCleanup(eintrag.stop)
        return port

    def post_ohne_koerper(self, port, host=None, pfad="/api/tag"):
        """POST mit Content-Length 8 MB, der Körper kommt nie."""
        return _erste_zeile(port, f"POST {pfad} HTTP/1.1\r\nHost: {host or f'127.0.0.1:{port}'}\r\nContent-Type: application/json\r\n"
                                  f"Content-Length: {GROSS}\r\n\r\n".encode(), frist=1.0)

    def test_ohne_cookie_sofort_403(self):
        """Anschluss der freigegebenen Oberfläche (8794) ohne Zugangs-Cookie: sofort 403, ohne auf den Körper zu warten."""
        self.assertEqual(self.post_ohne_koerper(self.port(fern=True, zugang="z" * 32)), b"HTTP/1.1 403 Forbidden")

    def test_fremder_pfad_auf_der_ablage_sofort_404(self):
        """Anschluss der Ablage (8793): ein anderer Pfad als /api/ablage sofort 404."""
        self.assertEqual(self.post_ohne_koerper(self.port(nur_ablage=True, erlaubte_hosts=frozenset(), zugang="")), b"HTTP/1.1 404 Not Found")

    def test_fremder_host_sofort_421(self):
        """Hauptanschluss mit Liste: eine fremde Host-Angabe sofort 421."""
        port = self.port(erlaubte_hosts=frozenset({"127.0.0.1:1"}), zugang="")
        self.assertEqual(self.post_ohne_koerper(port, host="boese.example"), b"HTTP/1.1 421 Misdirected Request")

    def test_mit_cookie_wird_der_koerper_gelesen(self):
        """Mit gültigem Zugang bleibt alles wie vorher: Körper lesen, speichern, Verbindung offen für die nächste Anfrage."""
        port = self.port(zugang="z" * 32, erlaubte_hosts=frozenset())
        kopf = {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json", "Cookie": f"{server.ZUGANG_COOKIE}={'z' * 32}"}
        self.assertEqual(_status(port, "PUT", "/api/tag", kopf, json.dumps({"datum": "2031-03-03", "ho": "1:00"}).encode())[0], 200)


class AblehnungMitKoerperKommtAn(unittest.TestCase):
    """Nachprüfung zu Fund 4: Eine Ablehnung vor dem Lesen ließ den Körper ungelesen im Empfangspuffer. Unter Windows schickt das Schließen
    dann ein RST, und die Gegenseite sieht einen Verbindungsabbruch statt der Antwort (403 bzw. 421 mit dem Hinweis)."""

    MAL = 200

    def setUp(self):
        """Stellt die Fassung „server“ ein und legt einen leeren Datenordner an."""
        self.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "server"})
        self.umgebung.start()
        self.ordner = tempfile.mkdtemp()

    def tearDown(self):
        """Stellt die Umgebung wieder her."""
        self.umgebung.stop()

    def immer(self, httpd, host: str, erwartet: int):
        """Schickt MAL-mal einen abgelehnten PUT mit kleinem Körper -> jedes Mal genau der Status „erwartet“, nie ein Abbruch."""
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        port = httpd.server_address[1]
        koerper = json.dumps({"datum": "2033-05-02", "ho": "8:00", "x": "a" * 2000}).encode()
        try:
            for i in range(self.MAL):
                self.assertEqual(_status(port, "PUT", "/api/tag", {"Host": host or f"127.0.0.1:{port}", "Content-Type": "application/json"}, koerper)[0], erwartet, i)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_ohne_zugang_immer_403(self):
        """Desktop ohne Zugangs-Cookie."""
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop"}):
            self.immer(server.erstellen(self.ordner, 0, "127.0.0.1", "", "ab" * 32)[0], "", 403)

    def test_fremder_name_immer_421(self):
        """Server ohne HO_HOSTS, aufgerufen unter einem Namen."""
        self.immer(server.erstellen(self.ordner, 0)[0], "zeit.example", 421)


class AbschaltenSchliesstOffeneVerbindungen(unittest.TestCase):
    """Fund 3 (mittel): Nach „Freigabe aus“ blieb eine Keep-alive-Verbindung auf 8794 und 8793 nutzbar."""

    def setUp(self):
        """Erstellt einen Desktop-Handler und lässt Oberfläche und Freigabe auf freie Anschlüsse statt der echten zeigen."""
        self.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "desktop"})
        self.umgebung.start()
        self.daten = tempfile.mkdtemp()
        self.h, _ = server.handler_erstellen(self.daten)
        self.ports = anschluesse.OBERFLAECHE_PORT, anschluesse.FREIGABE_PORT
        anschluesse.OBERFLAECHE_PORT = anschluesse.FREIGABE_PORT = 0          # irgendein freier Anschluss, nie die echten
        for stand in (anschluesse._freigabe, anschluesse._oberflaeche):     # nach dem Test wieder wie vorher, auch was das Einschalten sich merkt
            zurueck = mock.patch.dict(stand)
            zurueck.start()
            self.addCleanup(zurueck.stop)

    def tearDown(self):
        """Schaltet Oberfläche und Freigabe ab und stellt Anschlüsse und Umgebung wieder her."""
        anschluesse.oberflaeche_schalten(self.h, self.daten, False)
        anschluesse.freigabe_schalten(self.h, False)
        anschluesse.OBERFLAECHE_PORT, anschluesse.FREIGABE_PORT = self.ports
        self.umgebung.stop()

    @staticmethod
    def zweimal(port, anfrage: bytes, abschalten):
        """Eine Verbindung, zwei Anfragen; dazwischen wird abgeschaltet -> (Statuszeile 1, Statuszeile 2 oder b"" bei geschlossener Verbindung)."""
        with socket.create_connection(("127.0.0.1", port)) as s:
            s.settimeout(5)
            f = s.makefile("rb")
            ergebnis = []
            for i in range(2):
                if i:
                    abschalten()
                try:
                    s.sendall(anfrage)
                    zeile = f.readline().strip()
                except OSError:                            # 8793 schließt seit F1 nach jeder Anfrage: Windows meldet das Lesen danach als Abbruch
                    ergebnis.append(b"")
                    break
                ergebnis.append(zeile)
                laenge = 0
                while True:
                    k = f.readline()
                    if k in (b"\r\n", b"\n", b""):
                        break
                    if k.lower().startswith(b"content-length:"):
                        laenge = int(k.split(b":")[1])
                f.read(laenge)
            return tuple(ergebnis)

    def test_oberflaeche_aus(self):
        """8794: Das Cookie gilt auf der offenen Verbindung nicht mehr, sobald die Freigabe aus ist."""
        anschluesse.oberflaeche_schalten(self.h, self.daten, True, adresse="127.0.0.1")
        port = anschluesse._oberflaeche["dienst"].server_address[1]
        host = f"127.0.0.1:{port}"
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)      # Code aus dem QR einlösen wie das Handy (seit 10.12.2026)
        c.request("GET", "/?z=" + anschluesse.handy_code(self.daten))
        r = c.getresponse()
        r.read()
        c.close()
        self.assertEqual(r.status, 303)
        keks = (r.getheader("Set-Cookie") or "").split(";")[0]
        anfrage = f"GET /api/version HTTP/1.1\r\nHost: {host}\r\nCookie: {keks}\r\n\r\n".encode()
        erste, zweite = self.zweimal(port, anfrage, lambda: anschluesse.oberflaeche_schalten(self.h, self.daten, False))
        self.assertTrue(erste.startswith(b"HTTP/1.1 200"))
        self.assertEqual(zweite, b"")

    def test_waehrend_des_abschaltens(self):
        """8793: Der Schalter ist schon umgelegt, shutdown() wartet noch auf die Schleife des Dienstes: Die offene Verbindung gilt schon nicht mehr."""
        anschluesse.freigabe_schalten(self.h, True, ausdruecklich=True, adresse="127.0.0.1")
        d = anschluesse._freigabe["dienst"]
        port = d.server_address[1]
        weiter = threading.Event()
        beenden = d.shutdown

        def langsam():
            """shutdown(), das erst auf das Zeichen des Tests weitermacht (sonst bis zu 0,5 s, je nach Schleife des Dienstes)."""
            weiter.wait(10)
            beenden()
        d.shutdown = langsam
        abschalten = threading.Thread(target=anschluesse.freigabe_schalten, args=(self.h, False), daemon=True)

        def umlegen():
            """Schaltet aus, ohne auf das Ende von shutdown() zu warten."""
            abschalten.start()
            while anschluesse._freigabe["dienst"] is not None:
                time.sleep(0.01)
        anfrage = f"GET /api/ablage HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode()
        try:
            erste, zweite = self.zweimal(port, anfrage, umlegen)
        finally:
            weiter.set()
            abschalten.join(10)
        self.assertTrue(erste.startswith(b"HTTP/1.1 200"))
        self.assertEqual(zweite, b"")

    def test_freigabe_aus(self):
        """8793: Die Ablage antwortet auf der offenen Verbindung nicht mehr, sobald die Freigabe aus ist."""
        anschluesse.freigabe_schalten(self.h, True, ausdruecklich=True, adresse="127.0.0.1")
        port = anschluesse._freigabe["dienst"].server_address[1]
        anfrage = f"GET /api/ablage HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode()
        erste, zweite = self.zweimal(port, anfrage, lambda: anschluesse.freigabe_schalten(self.h, False))
        self.assertTrue(erste.startswith(b"HTTP/1.1 200"))
        self.assertEqual(zweite, b"")


class CspOhneFremdeAdresse(unittest.TestCase):
    """Oberfläche (klein): Keine Seite des Servers spricht GitHub selbst an (Desktop und Android rufen GitHub aus Python auf);
    connect-src erlaubt nur die eigene Adresse. Die Web-App ohne Server bringt ihre eigene CSP mit (web_bauen.CSP)."""

    def test_connect_src_nur_self(self):
        """Die CSP der Server-Oberfläche erlaubt bei connect-src nur die eigene Adresse."""
        self.assertNotIn("api.github.com", server.CSP)
        self.assertIn("connect-src 'self';", server.CSP)


class StartseiteUnterAnderemPfad(unittest.TestCase):
    """Debugging 20.12.2026: Die Startseite unter einem anderen Pfad, der auf dieselbe Datei zeigt (/./index.html, /index.html/, unter Windows /index.html.),
    kam als rohe Vorlage mit allen Einzeldateien statt als gebündelte Seite mit Versions-Kennung."""

    def setUp(self):
        """Startet einen Server als Fassung „server“ im Hintergrund."""
        self.umgebung = mock.patch.dict(os.environ, {"HO_PLATTFORM": "server"})
        self.umgebung.start()
        self.httpd, _ = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        """Hält den Server an, schließt ihn und stellt die Umgebung wieder her."""
        self.httpd.shutdown()
        self.httpd.server_close()
        self.umgebung.stop()

    def _seite(self, pfad: str) -> bytes:
        """Der Körper der Antwort auf GET pfad."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", pfad)
            return c.getresponse().read()
        finally:
            c.close()

    def test_gleiche_seite_unter_gleichwertigen_pfaden(self):
        """/, /index.html, /./index.html und /index.html/ liefern dieselbe gebündelte Seite."""
        erwartet = self._seite("/index.html")
        for pfad in ("/", "/./index.html", "/index.html/"):
            self.assertEqual(self._seite(pfad), erwartet, pfad)


if __name__ == "__main__":
    unittest.main()
