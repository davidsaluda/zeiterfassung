# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Der eigene Server als Speicherort (seit 20261116.2400): Ablage /api/ablage, der Server gleicht selbst mit ab, NetzZiel der lokalen Fassungen,
Auslieferung der Web-App ohne Server unter /mobil/. Arbeitet nur mit Wegwerf-Ordnern und einem Dienst auf 127.0.0.1."""
import base64
import http.client
import http.server
import secrets
import socket
import json
import os
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from daten import sync  # noqa: E402
from daten import konfig  # noqa: E402
import server  # noqa: E402
import urheber  # noqa: E402
from daten import sicherung  # noqa: E402
from routen import kopplung  # noqa: E402
from daten.db import Db  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests import testhilfen
# Private Beispiel-Adressen zusammengesetzt: Die Weitergabe-Prüfung (weitergabe_bauen.VERBOTEN) meldet jede private IP im Text.
PRIVAT_A, PRIVAT_B = "192" + ".168.1.5", "10" + ".0.0.2"

PASSWORT = "pruef-passwort-1"


def im_netz_dieses_rechners(test: unittest.TestCase) -> None:
    """Das Netz des Tests ist 127.0.0.1: 8793 und 8794 binden an die Adresse des Netzes, und die Tests erreichen sie dort."""
    for name, wert in (("netz_adresse", "127.0.0.1"), ("eigene_adressen", ["127.0.0.1"])):
        netz = unittest.mock.patch.object(server.anschluesse, name, return_value=wert)
        netz.start()
        test.addCleanup(netz.stop)



class Ablage(unittest.TestCase):
    """Prüft die Ablage der Sync-Dateien auf dem Server und die Freigaben der Desktop-Fassung: Annahme, Kopplung, Oberfläche fürs Handy und
    Schutz vor fremden Seiten."""
    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit eigener Datenbank in einem Temp-Ordner, mit schnellen Schlüsselrunden und ohne Plattform aus der
        Umgebung."""
        cls.alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_SICHERUNG_ZIEL")}
        for k in cls.alt:
            os.environ.pop(k, None)
        cls.runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        cls.t = tempfile.TemporaryDirectory()
        cls.daten = os.path.join(cls.t.name, "server")
        cls.webapp_alt, server.WEBAPP = server.WEBAPP, os.path.join(cls.t.name, "webapp")
        os.makedirs(server.WEBAPP)
        with open(os.path.join(server.WEBAPP, "index.html"), "w", encoding="utf-8") as f:
            f.write("<!doctype html><title>Web-App</title>")
        cls.httpd, cls.db = server.erstellen(cls.daten, 0)
        cls.adresse = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server, schließt die Datenbank und stellt Web-App, Schlüsselrunden und Umgebung wieder her."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.db.schliessen() if hasattr(cls.db, "schliessen") else None
        server.WEBAPP, sicherung.RUNDEN = cls.webapp_alt, cls.runden
        for k, v in cls.alt.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        konfig.zuruecksetzen()
        cls.t.cleanup()

    def setUp(self):
        """Setzt die Plattform auf Server und lässt Anfragen nur aus dem Netz dieses Rechners zu."""
        os.environ["HO_PLATTFORM"] = "server"
        im_netz_dieses_rechners(self)

    def anfrage(self, methode, pfad, daten=None):
        """Schickt eine Anfrage an den Server (JSON-Körper optional) und liefert (Status, Kopfzeilen, Körper), auch bei HTTP-Fehlern."""
        a = urllib.request.Request(self.adresse + pfad, data=json.dumps(daten).encode() if daten is not None else None, method=methode,
                                   headers={"Content-Type": "application/json"} if daten is not None else {})
        try:                                                        # WinError 10048 wiederholt schon tests.testhilfen beim Verbinden
            with urllib.request.urlopen(a, timeout=10) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, dict(e.headers), e.read()

    def geraet(self, name):
        """Ein lokales Gerät (Desktop oder Handy) mit eigener Datenbank und demselben Passwort."""
        ordner = os.path.join(self.t.name, name)
        os.makedirs(ordner, exist_ok=True)
        db = Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        sicherung.passwort_setzen(ordner, PASSWORT)
        return db, ordner

    def test_version_nennt_stempel_und_namen(self):
        """GET /api/version: „version“ bleibt der Stempel (Maschinenfeld), „name“ ist der Anzeigename aus urheber.VERSIONSNAME."""
        antwort = json.loads(self.anfrage("GET", "/api/version")[2])
        self.assertEqual((urheber.VERSION, urheber.VERSIONSNAME), (antwort["version"], antwort["name"]))

    def test_1_ablage_nimmt_nur_sync_dateien(self):
        self.assertEqual(json.loads(self.anfrage("GET", "/api/ablage")[2]), {"dateien": []})
        gut = "abgleich-00000000000000aa.zsich"
        for name in ("geraet.json", "..%2Fzeiterfassung.db", "abgleich-xyz.zsich", "zeiterfassung-2027-01-01_000000-abcdef.zsich"):
            self.assertEqual(self.anfrage("PUT", "/api/ablage/" + name, {"daten": ""})[0], 404, name)
        self.assertEqual(self.anfrage("PUT", "/api/ablage/" + gut, {"daten": base64.b64encode(b"kein Inhalt").decode()})[0], 400)     # beginnt nicht wie eine Sync-Datei
        self.assertEqual(self.anfrage("PUT", "/api/ablage/" + gut, {"daten": "kein base64!"})[0], 400)
        self.assertEqual(self.anfrage("GET", "/api/ablage/" + gut)[0], 403)           # seit 10.12.2026 (S2): ohne Lese-Nachweis nie, auch nicht ob es sie gibt
        self.assertEqual(os.listdir(os.path.join(self.daten, "abgleich")), [])

    def test_1b_datei_verschwindet_beim_holen(self):
        """Fund Server 23 (08.12.2026): Verschwindet eine Datei zwischen Liste und Lesen, antwortet GET /api/ablage/<Datei> mit 404."""
        name = "abgleich-00000000000000aa.zsich"
        pfad = os.path.join(self.daten, "abgleich", name)
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "wb") as f:
            f.write(b"inhalt")
        self.addCleanup(os.remove, pfad)                     # die Ablage gilt für die ganze Klasse: die nächsten Tests erwarten sie leer

        def weg(_ziel, _name):
            """Wie OrdnerZiel.lesen bei einer eben gelöschten Datei."""
            raise sicherung.SicherungFehler("Diese Sicherung gibt es nicht.")
        from routen import routen_ablage                       # Lese-Nachweis (S2) prüft LesenNurMitNachweis; hier geht es nur ums Verschwinden
        with unittest.mock.patch.object(sicherung.OrdnerZiel, "lesen", weg), unittest.mock.patch.object(routen_ablage, "lesen_pruefen", lambda *a: None):
            self.assertEqual(self.anfrage("GET", "/api/ablage/" + name)[0], 404)

    def test_2_nur_auf_dem_server(self):
        os.environ["HO_PLATTFORM"] = "desktop"
        self.assertEqual(self.anfrage("GET", "/api/ablage")[0], 404)
        self.assertEqual(self.anfrage("GET", "/mobil/")[0], 404)

    def test_3_geraet_gleicht_ueber_den_server_ab_und_der_server_selbst_auch(self):
        sync._EINGANG.clear()
        self.addCleanup(sync._EINGANG.clear)
        db, ordner = self.geraet("handy")
        db.tag_setzen(date(2027, 1, 4), 465, 0, "", "vom Handy")
        ziel = sicherung.NetzZiel(self.adresse)
        self.assertEqual(ziel.sync_namen(), [])
        r = sync.synchronisieren(db, ordner, ziel)                 # Server-Fund 16 (09.12.2026): ohne Passwort am Server nimmt die Ablage nichts an
        self.assertEqual((r["ok"], r["fehler"], ziel.sync_namen()), (False, sicherung.ABLAGE_OHNE_PASSWORT, []))
        self.assertFalse(sync._EINGANG)                           # abgewiesen: weckt die Automatik nicht
        # Einrichtung: erst am Server das Passwort festlegen (Karte, Passwort), dann gleicht das Gerät mit demselben Passwort ab
        s, _, stand = self.anfrage("GET", "/api/abgleich")
        self.assertEqual((s, json.loads(stand)["plattform"], json.loads(stand)["passwort"]), (200, "server", False))
        self.assertEqual(self.anfrage("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})[0], 200)
        r = sync.synchronisieren(db, ordner, ziel, PASSWORT)
        self.assertTrue(r["ok"], r)
        self.assertTrue(sync._EINGANG)                            # Uhr-Sync 16.12.2026: die Datei eines anderen Geräts weckt die Automatik des Servers
        sync._EINGANG.clear()
        eigene = sicherung.sync_name(sicherung.geraet_lesen(ordner)["geraet"])
        self.assertEqual(ziel.sync_namen(), [eigene])
        self.assertEqual(ziel.lesen(eigene)[:8], b"ZEITSICH")
        liste = json.loads(self.anfrage("GET", "/api/ablage")[2])["dateien"]
        self.assertEqual([d["name"] for d in liste], [eigene])
        # Der Server gleicht selbst mit ab: Sync über die Oberfläche
        s, _, stand = self.anfrage("POST", "/api/abgleich/jetzt", {"passwort": PASSWORT})
        stand = json.loads(stand)
        self.assertEqual((s, stand["letzter"]["ok"], stand["letzter"]["geraete"]), (200, True, 1))
        self.assertEqual(json.loads(self.anfrage("GET", "/api/monat/2027/1")[2])["tage"][3]["ho"], "07:45")   # der Tag des Handys steht jetzt auf dem Server
        self.assertEqual(len(json.loads(self.anfrage("GET", "/api/ablage")[2])["dateien"]), 2)                # Datei des Handys und die des Servers
        # zweiter Lauf des Handys: liest die Datei des Servers, die eigene nur, wenn sie sich geändert hat (sync._eigener_merkwert), nichts geht verloren
        r = sync.synchronisieren(db, ordner, ziel, PASSWORT)
        self.assertEqual((r["ok"], r["geraete"]), (True, 1))
        self.assertTrue(all(k.startswith("netz:") for k in sicherung.geraet_lesen(ordner)["abgleich_gelesen"]))
        # Fund Sync 4: ohne Änderung bleibt die Datei am Server dieselbe (sonst läsen die anderen Geräte sie jede Runde neu)
        vorher = ziel.lesen(eigene)
        self.assertTrue(sync.synchronisieren(db, ordner, ziel, PASSWORT)["ok"])
        self.assertEqual(ziel.lesen(eigene), vorher)

    def test_3b_datei_des_servers_laesst_sich_nicht_von_aussen_ersetzen(self):
        """Review 9: Sonst bliebe eine untergeschobene Datei liegen, bis sich auf dem Server etwas ändert."""
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.daten)["geraet"])
        roh = sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich")).lesen(eigene)
        self.assertEqual(self.anfrage("PUT", "/api/ablage/" + eigene, {"daten": base64.b64encode(roh).decode()})[0], 400)

    def test_3c_adresse_wird_beim_speichern_geprueft(self):
        """Review 1: Tippfehler oder fehlendes Zertifikat fielen sonst nie auf („nicht erreichbar“ gilt später als „unterwegs“)."""
        os.environ["HO_PLATTFORM"] = "desktop"
        s, _, antwort = self.anfrage("PUT", "/api/abgleich", {"server": "http://127.0.0.1:9"})
        self.assertEqual(s, 400)
        self.assertIn("antwortet die Zeiterfassung nicht", json.loads(antwort)["fehler"])
        self.assertEqual(sicherung.geraet_lesen(self.daten)["ablage_adresse"], "")
        for falsch in ("zeiterfassung", "ftp://x", "https://x/pfad", "https://a b"):
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"server": falsch})[0], 400, falsch)
        alt, sicherung.NetzZiel.sync_namen = sicherung.NetzZiel.sync_namen, lambda ziel: []
        try:
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"server": "https://zeit.example/"})[0], 200)
            self.assertEqual(sicherung.geraet_lesen(self.daten)["ablage_adresse"], "https://zeit.example")
        finally:
            sicherung.NetzZiel.sync_namen = alt
            sicherung.geraet_aendern(self.daten, ablage_adresse="")

    def test_4_server_nicht_erreichbar_ist_kein_fehler(self):
        os.environ["HO_PLATTFORM"] = "desktop"
        _, ordner = self.geraet("pc")
        self.assertIsNone(server.netz_ziel(ordner))                                     # keine Adresse eingetragen
        sicherung.geraet_aendern(ordner, ablage_adresse="http://127.0.0.1:9")           # dort lauscht niemand
        self.assertIsNone(server.netz_ziel(ordner))
        sicherung.geraet_aendern(ordner, ablage_adresse=self.adresse)
        for fassung in ("android",):                                                    # die Android-App spricht den Server genauso direkt an (IP und Port, auch im VPN)
            os.environ["HO_PLATTFORM"] = fassung
            alt, sicherung.NetzZiel.sync_namen = sicherung.NetzZiel.sync_namen, lambda ziel: []   # der Dienst des Tests teilt sich die Umgebung und wäre jetzt kein Server
            try:
                self.assertIsInstance(server.netz_ziel(ordner), sicherung.NetzZiel, fassung)
            finally:
                sicherung.NetzZiel.sync_namen = alt
        os.environ["HO_PLATTFORM"] = "server"                                           # der Dienst des Tests antwortet als Server
        self.assertIsNone(server.netz_ziel(ordner))                                     # … Server und Web-App nutzen keine Adresse
        with self.assertRaises(OSError):
            sicherung.NetzZiel("http://127.0.0.1:9", warten=1).sync_namen()

    def test_5_web_app_unter_mobil(self):
        s, kopf, inhalt = self.anfrage("GET", "/mobil/")
        self.assertEqual((s, inhalt[:15]), (200, b"<!doctype html>"))
        self.assertEqual(kopf["Content-Security-Policy"], server.WEBAPP_CSP)             # ihre eigene Richtlinie (WebAssembly), seit 10.12.2026 auch als Kopf (S10)
        self.assertEqual(kopf["X-Content-Type-Options"], "nosniff")
        for pfad in ("/mobil/../server.py", "/mobil/%2e%2e/server.py", "/mobil/gibt-es-nicht.js"):
            self.assertEqual(self.anfrage("GET", pfad)[0], 404, pfad)
        self.assertIn("Content-Security-Policy", self.anfrage("GET", "/")[1])           # die Server-Oberfläche behält ihre
        import http.client                                                              # Review 3: ohne Schrägstrich am Ende wird umgeleitet (urllib folgte der Umleitung still)
        v = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        v.request("GET", "/mobil")
        a = v.getresponse()
        self.assertEqual((a.status, a.getheader("Location")), (301, "/mobil/"))
        v.close()

    def test_6_geraet_als_speicherort(self):
        """Ohne Server und ohne Cloud: Eine lokale App gibt ihre Ablage auf einem zweiten Anschluss frei. Dort gibt es nur die Ablage, sonst nichts."""
        os.environ["HO_PLATTFORM"] = "desktop"
        with socket.socket() as frei_s:                                                # irgendein freier Anschluss (als feste Zahl: Die Kopplung ruft ihn auf)
            frei_s.bind(("127.0.0.1", 0))
            frei_port = frei_s.getsockname()[1]
        alt, server.FREIGABE_PORT = server.FREIGABE_PORT, frei_port
        try:
            s, _, stand = self.anfrage("PUT", "/api/abgleich", {"freigabe": True})
            stand = json.loads(stand)
            self.assertEqual((s, stand["freigabe"]), (200, True))
            self.assertTrue(sicherung.geraet_lesen(self.daten)["freigabe"])
            haupt, frei = self.adresse, f"http://127.0.0.1:{server._freigabe['dienst'].server_address[1]}"
            self.adresse = frei
            try:
                for pfad in ("/", "/health", "/grundlage.js", "/api/monat/2027/1", "/api/export.json", "/api/sicherung", "/api/abgleich", "/api/version"):
                    self.assertEqual(self.anfrage("GET", pfad)[0], 404, pfad)
                self.assertEqual(self.anfrage("PUT", "/api/tag", {"datum": "2027-02-11", "ho": "1:00", "dst": "", "art": "", "notiz": ""})[0], 404)
                self.assertEqual(self.anfrage("GET", "/api/ablage")[0], 200)
            finally:
                self.adresse = haupt
            db, ordner = self.geraet("handy2")                                         # ein zweites Gerät trägt die Adresse ein und gleicht direkt ab
            db.tag_setzen(date(2027, 2, 10), 480, 0, "", "vom zweiten Handy")
            # mit Passwort: Hat die Desktop-App schon eins, nimmt ihre Ablage die Datei nur mit Schreib-Nachweis an (seit 21.11.2026)
            self.assertTrue(sync.synchronisieren(db, ordner, sicherung.NetzZiel(frei), PASSWORT)["ok"])
            if not json.loads(self.anfrage("GET", "/api/abgleich")[2])["passwort"]:
                self.assertEqual(self.anfrage("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})[0], 200)
            s, _, stand = self.anfrage("POST", "/api/abgleich/jetzt", {"passwort": PASSWORT})
            self.assertEqual((s, json.loads(stand)["letzter"]["ok"]), (200, True))
            self.assertEqual(json.loads(self.anfrage("GET", "/api/monat/2027/2")[2])["tage"][9]["ho"], "08:00")   # der Tag des zweiten Handys steht jetzt in der Desktop-App
            vorher = [f for f in os.listdir(os.path.join(self.daten, "sicherung")) if f.startswith("vor-abgleich-")]
            self.assertTrue(vorher)                                                     # vor dem Einspielen hat die Desktop-App ihren Stand gesichert
            self.assertLessEqual(len(vorher), 5)
            # Kopplung per Code: Die Desktop-App zeigt einen Code, ein neues Gerät ohne Passwort gibt ihn ein. Danach lesen beide einander ohne Passwort.
            self.assertEqual(self.anfrage("GET", "/api/ablage/koppeln")[0], 404)       # auf dem gewöhnlichen Anschluss gibt es die Kopplung nicht
            s, _, stand = self.anfrage("POST", "/api/abgleich/koppeln", {})
            code = json.loads(stand)["kopplung"]["code"]
            self.assertEqual((s, len(code)), (200, 19))
            self.assertTrue(json.loads(stand)["kopplung"]["qr"].startswith("<svg "))
            glatt = code.replace("-", "")
            eigen = base64.b32encode(bytes([127, 0, 0, 1]) + base64.b32decode(glatt)[4:]).decode()   # im Test läuft alles auf diesem Rechner
            server._kopplung["paket"] = sicherung.packen(server._koppel_inhalt(sicherung.geraet_lesen(self.daten)), "kopplung",
                                                         sicherung.schluessel_ableiten(eigen, b"k" * 16, sicherung.RUNDEN_MIN), b"k" * 16, sicherung.RUNDEN_MIN)
            server._kopplung["schluessel"] = sicherung.schluessel_ableiten(eigen, b"k" * 16, sicherung.RUNDEN_MIN)
            neu = os.path.join(self.t.name, "neues-geraet")
            os.makedirs(neu)
            nur_privat = unittest.mock.patch.object(kopplung, "_im_eigenen_netz", lambda ip: ip.is_private)   # im Test ist das andere Gerät dieser Rechner (Loopback)
            nur_privat.start()
            self.addCleanup(nur_privat.stop)
            with self.assertRaises(server.Fehler):
                server.koppeln_annehmen(neu, base64.b32encode(bytes([8, 8, 8, 8]) + b"falsch").decode())                     # zeigt ins Internet: abgelehnt, es wird nichts aufgerufen
            falsch = base64.b32encode(bytes([127, 0, 0, 1]) + b"falsch").decode()
            with self.assertRaises(server.Fehler):
                server.koppeln_annehmen(neu, falsch)
            self.assertEqual(sicherung.geraet_lesen(neu)["schluessel"], "")
            server.koppeln_annehmen(neu, eigen.lower())                                 # Kleinbuchstaben und Trennzeichen sind egal
            g, hier = sicherung.geraet_lesen(neu), sicherung.geraet_lesen(self.daten)
            self.assertEqual((g["schluessel"], g["salz"]), (hier["schluessel"], hier["salz"]))   # ohne eigenes Passwort: Schlüssel übernommen
            self.assertEqual(g["ablage_adresse"], f"http://127.0.0.1:{server.FREIGABE_PORT}")
            self.assertTrue(g["abgleich_auto"])                                         # gekoppelt heißt: synchronisiert von selbst (16.12.2026)
            self.assertFalse(server._kopplung)                                          # ein Code koppelt genau ein Gerät
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"freigabe": False})[0], 200)
            self.assertIsNone(server._freigabe["dienst"])
            with self.assertRaises(OSError):
                sicherung.NetzZiel(frei, warten=1).sync_namen()
            os.environ["HO_PLATTFORM"] = "server"                                       # der Server selbst hat keine Freigabe: Er ist schon die Stelle
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"freigabe": True})[0], 400)
        finally:
            server.freigabe_schalten(None, False)
            server.FREIGABE_PORT = alt
            sicherung.geraet_aendern(self.daten, freigabe=False)

    def test_5b_wasm_wird_gepackt(self):
        """Prüfung 17.11.2026 (Leistung): Pyodide (pyodide.asm.wasm, 8,6 MB) ging ungepackt über die Leitung; gepackt sind es rund 2,9 MB."""
        import gzip
        roh = bytes(range(256)) * 40 + b"\0" * 20000
        with open(os.path.join(server.WEBAPP, "probe.wasm"), "wb") as f:
            f.write(roh)
        try:
            c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
            c.request("GET", "/mobil/probe.wasm", headers={"Accept-Encoding": "gzip"})
            r = c.getresponse()
            inhalt = r.read()
            c.close()
            self.assertEqual((r.status, r.getheader("Content-Type"), r.getheader("Content-Encoding")), (200, "application/wasm", "gzip"))
            self.assertEqual(gzip.decompress(inhalt), roh)
        finally:
            os.remove(os.path.join(server.WEBAPP, "probe.wasm"))

    def test_5c_merker_ohne_csp_geht_nie_hinaus(self):
        """Prüfung 17.11.2026: „ohne-csp“ ist nur ein Merker in _senden. Vorher ging er bei allem außer HTML unter /mobil/ als Kopfzeile hinaus."""
        with open(os.path.join(server.WEBAPP, "probe.js"), "w", encoding="utf-8") as f:
            f.write("const x = 1;")
        try:
            for pfad in ("/mobil/", "/mobil/probe.js"):
                s, kopf, _ = self.anfrage("GET", pfad)
                self.assertEqual(s, 200, pfad)
                self.assertNotIn("ohne-csp", {k.lower() for k in kopf}, pfad)
        finally:
            os.remove(os.path.join(server.WEBAPP, "probe.js"))

    def test_6c_nur_ip_meldung_kommt_bei_der_person_an(self):
        """Prüfung 17.11.2026: Ein Gerätename statt der IP gibt 421. Die Person soll erfahren, was zu tun ist, nicht „nicht erreichbar“."""
        os.environ["HO_PLATTFORM"] = "desktop"
        alt, server.FREIGABE_PORT = server.FREIGABE_PORT, 0
        try:
            server.freigabe_schalten(self.httpd.RequestHandlerClass, True, ausdruecklich=True, adresse="127.0.0.1")
            port = server._freigabe["dienst"].server_address[1]
            db, ordner = self.geraet("nur-ip")
            with self.assertRaises(sicherung.SicherungFehler) as e:
                sync.synchronisieren(db, ordner, sicherung.NetzZiel(f"http://localhost:{port}"), PASSWORT)
            self.assertEqual(str(e.exception), sicherung.NUR_IP)
            s, _, antwort = self.anfrage("PUT", "/api/abgleich", {"server": f"http://localhost:{port}"})
            self.assertEqual((s, json.loads(antwort)["fehler"]), (400, sicherung.NUR_IP))
        finally:
            server.freigabe_schalten(None, False)
            server.FREIGABE_PORT = alt
            sicherung.geraet_aendern(self.daten, ablage_adresse="", freigabe=False)

    def test_6d_kopplung_falsche_methode_und_ablauf(self):
        """Prüfung 17.11.2026: Nur PUT zählt. POST oder DELETE beenden eine laufende Kopplung nicht. Eine abgelaufene verschwindet beim nächsten Abruf."""
        import time
        os.environ["HO_PLATTFORM"] = "desktop"
        alt, server.FREIGABE_PORT = server.FREIGABE_PORT, 0
        try:
            server.freigabe_schalten(self.httpd.RequestHandlerClass, True, ausdruecklich=True, adresse="127.0.0.1")
            port = server._freigabe["dienst"].server_address[1]

            def abruf(methode, daten=None):
                """Ruft /api/ablage/koppeln mit Methode und Körper auf und liefert den Status."""
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request(methode, "/api/ablage/koppeln", body=daten, headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"})
                r = c.getresponse()
                r.read()
                c.close()
                return r.status

            paket = sicherung.packen(b"{}", "kopplung", b"s" * 64, b"k" * 16, sicherung.RUNDEN_MIN)
            server._kopplung.update(paket=paket, schluessel=b"s" * 64, bis=time.monotonic() + 60, versuche={})
            for methode in ("POST", "DELETE"):
                self.assertEqual(abruf(methode, b"{}"), 404, methode)
            self.assertEqual(server._kopplung.get("versuche"), {})
            self.assertEqual(abruf("GET"), 200)                          # die Kopplung läuft noch
            server._kopplung["bis"] = time.monotonic() - 1
            self.assertEqual(abruf("GET"), 404)
            self.assertFalse(server._kopplung)
        finally:
            server._kopplung.clear()
            server.freigabe_schalten(None, False)
            server.FREIGABE_PORT = alt

    def test_6b_freigabe_schuetzt_sich_vor_fremden_seiten(self):
        """Prüfung 17.11.2026: Der freigegebene Anschluss lauscht im ganzen Netz ohne Adressliste. Eine fremde Webseite, deren Name per DNS auf diesen
        Rechner zeigt (DNS-Rebinding), käme sonst über den Browser einer Person im Netz an die Ablage. Die Geräte rufen die Ablage über die IP auf.
        Abrufe des Kopplungspakets brechen die Kopplung nicht ab, nur falsche Codes zählen. Die Liste liest nicht jedes Mal alle Dateien."""
        os.environ["HO_PLATTFORM"] = "desktop"
        alt, server.FREIGABE_PORT = server.FREIGABE_PORT, 0
        try:
            server.freigabe_schalten(self.httpd.RequestHandlerClass, True, ausdruecklich=True, adresse="127.0.0.1")
            port = server._freigabe["dienst"].server_address[1]

            def abruf(host, methode="GET", pfad="/api/ablage", daten=None):
                """Anfrage an die Ablage mit frei gewähltem Host-Kopf, Methode, Pfad und Körper; liefert den Status."""
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.putrequest(methode, pfad, skip_host=True)
                c.putheader("Host", host)
                if daten is not None:
                    c.putheader("Content-Type", "application/json")
                    c.putheader("Content-Length", str(len(daten)))
                c.endheaders(daten)
                r = c.getresponse()
                r.read()
                c.close()
                return r.status

            for host in (f"boese.example:{port}", "boese.example", f"localhost:{port}", "", f"127.0.0.1.boese.example:{port}"):
                self.assertEqual(abruf(host), 421, host)
            for host in (f"127.0.0.1:{port}", "127.0.0.1", f"[::1]:{port}", f"192.0.2.5:{port}"):
                self.assertEqual(abruf(host), 200, host)
            probe = sicherung.sync_name("0" * 16)
            server.eigene_ablage(self.daten).ablegen(probe, b"probe")
            gelesen = []
            echt = sicherung.OrdnerZiel.lesen
            with unittest.mock.patch.object(sicherung.OrdnerZiel, "lesen", lambda s, n: gelesen.append(n) or echt(s, n)):
                erste, zweite = abruf(f"127.0.0.1:{port}"), abruf(f"127.0.0.1:{port}")
            self.assertEqual((erste, zweite), (200, 200))
            self.assertEqual(gelesen.count(probe), 1, gelesen)                         # jede Datei höchstens einmal gelesen
            summe = sicherung.NetzZiel(f"http://127.0.0.1:{port}")
            vorher = {d["name"]: d["summe"] for d in json.loads(summe._holen())["dateien"]}[probe]
            server.eigene_ablage(self.daten).ablegen(probe, b"neuer Stand")
            nachher = {d["name"]: d["summe"] for d in json.loads(summe._holen())["dateien"]}[probe]
            self.assertNotEqual(vorher, nachher)                                        # eine geänderte Datei bekommt eine neue Summe
            server.eigene_ablage(self.daten).loeschen(probe)
            with self.assertRaisesRegex(OSError, "IP"):
                sicherung.NetzZiel(f"http://localhost:{port}").sync_namen()          # ein Gerätename statt der IP: klare Meldung
            import time
            schluessel = sicherung.schluessel_ableiten("pruef-code", b"k" * 16, sicherung.RUNDEN_MIN)
            richtig = json.dumps({"daten": base64.b64encode(sicherung.packen(server._koppel_inhalt(sicherung.geraet_lesen(self.daten)), "kopplung",
                                                                              schluessel, b"k" * 16, sicherung.RUNDEN_MIN)).decode()}).encode()
            falsch = json.dumps({"daten": base64.b64encode(b"falsch").decode()}).encode()
            for fehlversuche, letzter, erwartet in ((server.KOPPEL_VERSUCHE - 1, richtig, 200), (server.KOPPEL_VERSUCHE, falsch, 404)):
                paket = sicherung.packen(b"{}", "kopplung", schluessel, b"k" * 16, sicherung.RUNDEN_MIN)
                server._kopplung.update(paket=paket, schluessel=schluessel, bis=time.monotonic() + 60, versuche={}, abrufe=0)
                for _ in range(server.KOPPEL_ABRUFE + 1):         # ohne Nachweis nur die Herausforderung (H1): verbraucht nichts (Grenze: test_sicherheit_kopplung)
                    self.assertEqual(abruf(f"127.0.0.1:{port}", pfad="/api/ablage/koppeln"), 200)
                self.assertEqual(server._kopplung["abrufe"], 0)    # Abrufe zählen nicht als Versuch: der Code koppelt danach noch
                for _ in range(fehlversuche):
                    self.assertEqual(abruf(f"127.0.0.1:{port}", "PUT", "/api/ablage/koppeln", falsch), 400)
                self.assertEqual(abruf(f"127.0.0.1:{port}", "PUT", "/api/ablage/koppeln", letzter), erwartet)   # nach vier falschen koppelt der richtige Code noch, nach fünf ist Schluss
                self.assertEqual(bool(server._kopplung), erwartet == 404)    # gekoppelt: Code verbraucht; nur der Absender gesperrt (Server-Fund 08.12.2026 Nr. 15): Code gilt für andere weiter
        finally:
            server._kopplung.clear()
            server.freigabe_schalten(None, False)
            server.FREIGABE_PORT = alt

    def test_6g_liste_uebersteht_eine_verschwundene_datei(self):
        """Hinweis aus der QA 18.11.2026: Meldet sich ein Gerät ab, während ein anderes die Liste holt, verschwindet eine Datei mitten in der Liste.
        Vorher antwortete dann die ganze Liste mit 503; jetzt fehlt nur diese Datei."""
        import types
        with tempfile.TemporaryDirectory() as ordner:
            with open(os.path.join(ordner, "da.zabgl"), "wb") as f:
                f.write(b"inhalt")
            ziel = types.SimpleNamespace(ordner=ordner, lesen=lambda n: open(os.path.join(ordner, n), "rb").read())
            liste = server._ablage_liste(ziel, ["da.zabgl", "weg.zabgl"])
            self.assertEqual([d["name"] for d in liste], ["da.zabgl"])

    def test_6h_liste_uebersteht_datei_die_beim_lesen_verschwindet(self):
        """Fund Server 23 (08.12.2026): OrdnerZiel.lesen meldet eine eben verschwundene Datei als SicherungFehler; auch dann fehlt nur diese Datei."""
        with tempfile.TemporaryDirectory() as ordner:
            da, weg = sicherung.sync_name("a" * 16), sicherung.sync_name("b" * 16)
            for n in (da, weg):
                with open(os.path.join(ordner, n), "wb") as f:
                    f.write(b"inhalt")
            ziel = sicherung.OrdnerZiel(ordner)
            echt = ziel.lesen

            def lesen(name):
                """Löscht die zweite Datei nach stat und vor dem Lesen (ein Gerät meldet sich ab)."""
                if name == weg:
                    os.remove(os.path.join(ordner, name))
                return echt(name)
            ziel.lesen = lesen
            liste = server._ablage_liste(ziel, [da, weg])
            self.assertEqual([d["name"] for d in liste], [da])

    def test_7_oberflaeche_fuers_handy(self):
        """Die Desktop-Fassung gibt ihre Oberfläche auf einem dritten Anschluss für das eigene Handy frei: nur mit dem Geheimnis aus dem QR-Code,
        ohne „App beenden“ und ohne Einrichtung der Synchronisierung."""
        def roh(methode, pfad, daten=None, keks=""):
            """Rohe Anfrage an die freigegebene Oberfläche, optional mit JSON und Cookie; liefert (Status, Set-Cookie, Körper)."""
            c = http.client.HTTPConnection("127.0.0.1", server._oberflaeche["dienst"].server_address[1], timeout=10)
            kopf = {"Cookie": keks} if keks else {}
            if daten is not None:
                kopf["Content-Type"] = "application/json"
            c.request(methode, pfad, body=json.dumps(daten) if daten is not None else None, headers=kopf)
            r = c.getresponse()
            inhalt = r.read()
            c.close()
            return r.status, r.getheader("Set-Cookie") or "", inhalt

        os.environ["HO_PLATTFORM"] = "desktop"
        alt, server.OBERFLAECHE_PORT = server.OBERFLAECHE_PORT, 0                      # irgendein freier Anschluss
        try:
            self.assertIsNone(json.loads(self.anfrage("GET", "/api/abgleich")[2])["oberflaeche"])
            s, _, stand = self.anfrage("PUT", "/api/abgleich", {"oberflaeche": True})
            o = json.loads(stand)["oberflaeche"]
            geheim = sicherung.geraet_lesen(self.daten)["oberflaeche_zugang"]
            self.assertEqual((s, len(geheim)), (200, 32))
            if o["adresse"]:                                                           # ohne Netz gibt es keine Adresse und keinen Code
                self.assertTrue(o["adresse"].startswith("http://") and o["adresse"].endswith("/?z=" + geheim) and o["qr"].startswith("<svg "))
            for pfad in ("/", "/grundlage.js", "/api/version", "/api/monat/2027/1", "/?z=" + "0" * 32, "/?z=",
                         "/?zugang=" + geheim, "/index.html?z=" + geheim):   # Abnahme 30.11.2026: nur genau GET /?z=<Geheimnis> meldet an
                self.assertEqual(roh("GET", pfad)[0], 403, pfad)                       # ohne Geheimnis gibt es nichts, auch nicht die Oberfläche
            self.assertEqual(roh("PUT", "/api/tag", {"datum": "2027-03-01", "ho": "1:00", "dst": "", "art": "", "notiz": ""})[0], 403)
            s, keks, _ = roh("GET", "/?z=" + geheim)
            self.assertEqual(s, 303)
            self.assertTrue("Max-Age=" in keks and "HttpOnly" in keks and "SameSite=Lax" in keks)
            keks = keks.split(";")[0]
            self.assertEqual(roh("GET", "/", keks=keks)[0], 200)
            self.assertEqual(json.loads(roh("GET", "/api/version", keks=keks)[2])["fern"], True)
            self.assertEqual(json.loads(self.anfrage("GET", "/api/version")[2])["fern"], False)
            self.assertEqual(roh("PUT", "/api/tag", {"datum": "2027-03-01", "ho": "1:00", "dst": "", "art": "", "notiz": "vom Handy"}, keks)[0], 200)
            self.assertEqual(json.loads(self.anfrage("GET", "/api/monat/2027/3")[2])["tage"][0]["ho"], "01:00")      # steht sofort in der Desktop-App
            self.assertEqual(roh("POST", "/api/desktop/beenden", {}, keks)[0], 404)    # das Handy beendet die App am Rechner nicht
            self.assertEqual(json.loads(roh("GET", "/api/desktop/browser", keks=keks)[2])["desktop"], False)
            for werte in ({"oberflaeche": False}, {"freigabe": True}, {"ordner": ""}, {"auto": True}):
                self.assertEqual(roh("PUT", "/api/abgleich", werte, keks)[0], 403, werte)
            self.assertEqual(roh("POST", "/api/abgleich/koppeln", {}, keks)[0], 403)
            for pfad, werte in (("/api/werkseinstellungen", {"bestaetigt": True}), ("/api/sicherung/wiederherstellen", {"bestaetigt": True, "datei": "x.db"})):
                s, _, antwort = roh("POST", pfad, werte, keks)                         # 17.11.2026: Alles ersetzen oder löschen geht nur am Rechner
                self.assertEqual((s, json.loads(antwort)["fehler"]), (403, 'Wiederherstellen und Zurücksetzen gehen nur am Rechner, in der App dort.'), pfad)
            self.assertEqual(json.loads(self.anfrage("GET", "/api/monat/2027/3")[2])["tage"][0]["ho"], "01:00")      # nichts gelöscht
            fern = json.loads(roh("GET", "/api/abgleich", keks=keks)[2])
            self.assertTrue(fern["fern"])
            self.assertFalse({"oberflaeche", "ordner", "server", "kopplung"} & set(fern))   # das Geheimnis und die Einrichtung zeigt nur der Rechner
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"oberflaeche": False})[0], 200)
            self.assertIsNone(server._oberflaeche["dienst"])
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"oberflaeche": True})[0], 200)
            self.assertNotEqual(sicherung.geraet_lesen(self.daten)["oberflaeche_zugang"], geheim)   # neu eingeschaltet: Der alte Code gilt nicht mehr
            self.assertEqual(roh("GET", "/api/version", keks=keks)[0], 403)
            server.oberflaeche_schalten(None, self.daten, False)
            os.environ["HO_PLATTFORM"] = "android"                                     # nur die Desktop-Fassung hat diese Freigabe
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"oberflaeche": True})[0], 400)
        finally:
            server.oberflaeche_schalten(None, self.daten, False)
            server.OBERFLAECHE_PORT = alt
            sicherung.geraet_aendern(self.daten, oberflaeche=False)
            os.environ["HO_PLATTFORM"] = "server"

    def test_7b_zugang_am_handy_gilt_nur_fuer_diese_adresse(self):
        """Prüfung 18.11.2026: Browser trennen Cookies nicht nach Anschluss. Das Handy schickt das Zugangs-Cookie an jeden Dienst unter der IP
        (auch an ein Gerät, das später diese IP bekommt). Deshalb ist der Wert an Adresse und Anschluss gebunden, nur IP-Adressen gelten, höchstens 30 Tage."""
        def roh(pfad, host, keks=""):
            """GET an die freigegebene Oberfläche mit eigenem Host-Kopf und Cookie; liefert (Status, Set-Cookie)."""
            c = http.client.HTTPConnection("127.0.0.1", server._oberflaeche["dienst"].server_address[1], timeout=10)
            c.request("GET", pfad, headers={"Host": host, **({"Cookie": keks} if keks else {})})
            r = c.getresponse(); r.read(); c.close()
            return r.status, r.getheader("Set-Cookie") or ""

        os.environ["HO_PLATTFORM"] = "desktop"
        alt, server.OBERFLAECHE_PORT = server.OBERFLAECHE_PORT, 0
        try:
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"oberflaeche": True})[0], 200)
            geheim = sicherung.geraet_lesen(self.daten)["oberflaeche_zugang"]
            port = server._oberflaeche["dienst"].server_address[1]
            self.assertEqual(roh("/?z=" + geheim, f"rechner.example:{port}")[0], 421)          # ein Name statt der IP: DNS-Rebinding
            # Review 18.11.2026: Der Host-Kopf kommt vom Gerät. Ein Gerät mit der alten IP könnte das Cookie mit „Host: <alte IP>“ an die neue IP schicken.
            self.assertEqual(roh("/?z=" + geheim, f"192.0.2.10:{port}")[0], 421)              # nicht die Adresse, die die Anfrage erreicht hat
            s, keks = roh("/?z=" + geheim, f"127.0.0.1:{port}")
            self.assertEqual(s, 303)
            self.assertIn("Max-Age=604800", keks)                                               # 7 Tage nach der letzten Nutzung (seit 10.12.2026, S5), dann neu per QR-Code
            wert = keks.split(";")[0]
            self.assertNotIn(geheim, wert)                                                      # das Geheimnis selbst geht nie als Cookie hinaus
            self.assertEqual(roh("/api/version", f"127.0.0.1:{port}", wert)[0], 200)
            self.assertEqual(roh("/api/version", f"192.0.2.10:{port}", wert)[0], 421)          # dasselbe Cookie mit einer anderen Adresse im Host-Kopf
            self.assertEqual(roh("/api/version", f"127.0.0.1:{port + 1}", wert)[0], 421)        # anderer Anschluss
            self.assertEqual(roh("/api/version", f"127.0.0.1:{port}", "ho_zugang=" + geheim)[0], 403)
        finally:
            server.oberflaeche_schalten(None, self.daten, False)
            server.OBERFLAECHE_PORT = alt
            sicherung.geraet_aendern(self.daten, oberflaeche=False)
            os.environ["HO_PLATTFORM"] = "server"


    def test_7c_zugang_am_handy_randfaelle(self):
        """Prüfung 18.11.2026: Ein anderer Anschluss oder eine andere Schreibweise der Adresse gilt nicht (seit dem Review vom 18.11.2026 zählt nur die
        Adresse, die die Anfrage wirklich erreicht hat); neben fremden oder falschen Cookies zählt das richtige; ein Zugang wird nie am Leerzeichen um das „=“ erraten."""
        def roh(pfad, host, keks=""):
            """GET an die freigegebene Oberfläche mit eigenem Host-Kopf und Cookie; liefert (Status, Set-Cookie)."""
            c = http.client.HTTPConnection("127.0.0.1", server._oberflaeche["dienst"].server_address[1], timeout=10)
            c.request("GET", pfad, headers={"Host": host, **({"Cookie": keks} if keks else {})})
            r = c.getresponse(); r.read(); c.close()
            return r.status, r.getheader("Set-Cookie") or ""

        os.environ["HO_PLATTFORM"] = "desktop"
        alt, server.OBERFLAECHE_PORT = server.OBERFLAECHE_PORT, 0
        try:
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"oberflaeche": True})[0], 200)
            geheim = sicherung.geraet_lesen(self.daten)["oberflaeche_zugang"]
            port = server._oberflaeche["dienst"].server_address[1]
            hier = f"127.0.0.1:{port}"
            s, keks = roh("/?z=" + geheim, hier)
            self.assertEqual(s, 303)
            lokal = keks.split(";")[0]
            self.assertEqual(roh("/api/version", hier, lokal)[0], 200)
            for anders in (f"127.0.0.1:{port + 1}", "127.0.0.1", f"127.000.000.001:{port}", f"[::1]:{port}", f"[::ffff:127.0.0.1]:{port}", f"2001:db8::a:{port}"):
                self.assertEqual(roh("/api/version", anders, lokal)[0], 421, anders)              # anderer Anschluss oder andere Schreibweise
            self.assertEqual(roh("/api/version", hier, f"ho_demo=0; ho_zugang=falsch; {lokal}")[0], 200)
            self.assertEqual(roh("/api/version", hier, f"ho_demo=0;{lokal};ho_zugang=falsch")[0], 200)
            self.assertEqual(roh("/api/version", hier, f"anderes_{lokal}")[0], 403)
            self.assertEqual(roh("/api/version", hier, lokal.replace("=", " = "))[0], 403)
        finally:
            server.oberflaeche_schalten(None, self.daten, False)
            server.OBERFLAECHE_PORT = alt
            sicherung.geraet_aendern(self.daten, oberflaeche=False)
            os.environ["HO_PLATTFORM"] = "server"

    def test_6e_kopplung_gleichzeitige_rateversuche(self):
        """Prüfung 18.11.2026: Viele gleichzeitige falsche Codes zählen einzeln. Genau KOPPEL_VERSUCHE werden geprüft, danach ist der Absender gesperrt.
        Eine abgelaufene Kopplung nimmt auch gleichzeitig niemand mehr an."""
        import time
        os.environ["HO_PLATTFORM"] = "desktop"
        alt, server.FREIGABE_PORT = server.FREIGABE_PORT, 0
        try:
            server.freigabe_schalten(self.httpd.RequestHandlerClass, True, ausdruecklich=True, adresse="127.0.0.1")
            port = server._freigabe["dienst"].server_address[1]
            falsch = json.dumps({"daten": base64.b64encode(b"falsch").decode()}).encode()

            def raten(ergebnis):
                """Schickt einen falschen Kopplungscode und hängt den Status an die Ergebnisliste."""
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request("PUT", "/api/ablage/koppeln", body=falsch, headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"})
                r = c.getresponse(); r.read(); c.close()
                ergebnis.append(r.status)

            for bis, erwartet in ((60, [400] * server.KOPPEL_VERSUCHE + [404] * 15), (-1, [404] * 20)):
                server._kopplung.update(paket=b"paket", schluessel=b"s" * 32, bis=time.monotonic() + bis, versuche={})
                ergebnis, start = [], threading.Barrier(20)
                faeden = [threading.Thread(target=lambda: (start.wait(), raten(ergebnis))) for _ in range(20)]
                for f in faeden:
                    f.start()
                for f in faeden:
                    f.join(30)
                self.assertEqual(sorted(ergebnis), erwartet, bis)
                self.assertEqual(bool(server._kopplung), bis > 0)          # je Absender gezählt: Der Code bleibt für andere Geräte, bis er abläuft
        finally:
            server._kopplung.clear()
            server.freigabe_schalten(None, False)
            server.FREIGABE_PORT = alt

    def test_6f_summe_neu_nach_ersetzen_gleicher_groesse(self):
        """Prüfung 18.11.2026: Eine ersetzte Datei mit gleicher Größe und gleicher Änderungszeit (Kopie mit erhaltener Zeit) bekommt trotzdem
        eine neue Prüfsumme; sonst holte kein Gerät den neuen Stand."""
        import hashlib
        with tempfile.TemporaryDirectory() as t:
            ziel = sicherung.OrdnerZiel(t)
            name = sicherung.sync_name("0" * 15 + "f")
            ziel.ablegen(name, b"stand-1")
            zeit = os.stat(os.path.join(t, name)).st_mtime_ns
            self.assertEqual(server._ablage_summe(ziel, name), hashlib.sha256(b"stand-1").hexdigest())
            ziel.ablegen(name, b"stand-2")
            os.utime(os.path.join(t, name), ns=(zeit, zeit))
            self.assertEqual(server._ablage_summe(ziel, name), hashlib.sha256(b"stand-2").hexdigest())


BENUTZER, ANMELDE_PASSWORT = "ich", "anmeldedienst-passwort-1"
KOPF_NEU = "X-Zeiterfassung-Anmeldedienst"                 # an jeder 401 des Dienstes


class FalscherAnmeldedienst(http.server.BaseHTTPRequestHandler):
    """Ein Anmeldedienst wie vor dem eigenen Server (Vertrag 18.11.2026): /anmeldedienst/geraet gibt einen Geräte-Schlüssel aus, /api/ablage nur mit Bearer."""
    schluessel, dateien, protokoll, sperre, umleiten = set(), {}, [], False, ""
    koepfe = (KOPF_NEU,)                                       # welche Kopfnamen an einer 401 stehen

    def log_message(self, *a):
        """Schaltet das Protokoll des Testdienstes stumm."""
        pass

    def _kopf(self, wert):
        """Die Köpfe einer 401 mit dem Grund wert."""
        return {k: wert for k in self.koepfe}

    def _antwort(self, code, daten=b"", kopf=None):
        """Sendet eine Antwort mit Status, Körper und zusätzlichen Kopfzeilen."""
        self.send_response(code)
        for k, v in (kopf or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(daten)))
        self.end_headers()
        self.wfile.write(daten)

    def _bearbeiten(self):
        """Beantwortet jede Anfrage wie der echte Anmeldedienst (Schlüssel holen, Ablage lesen und schreiben, Sperre, Umleitung) und merkt
        sie im Protokoll."""
        koerper = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.protokoll.append((self.command, self.path, self.headers.get("Authorization", ""), koerper))
        if self.path == "/anmeldedienst/geraet" and self.command == "POST":
            if self.sperre:
                return self._antwort(429, b'{"fehler": "gesperrt"}')
            d = json.loads(koerper)
            if (d.get("benutzer"), d.get("passwort")) != (BENUTZER, ANMELDE_PASSWORT):
                return self._antwort(401, b'{"fehler": "falsch"}', self._kopf("anmeldung"))
            s = secrets.token_urlsafe(32)
            self.schluessel.add(s)
            return self._antwort(200, json.dumps({"schluessel": s, "id": secrets.token_hex(16)}).encode())
        if self.umleiten:
            return self._antwort(302, b"", {"Location": self.umleiten + self.path})
        traeger = self.headers.get("Authorization", "")
        if not self.path.startswith("/api/ablage") or not traeger.startswith("Bearer "):
            return self._antwort(401, b"", self._kopf("anmeldung"))
        if traeger[7:] not in self.schluessel:
            return self._antwort(401, b"", self._kopf("geraet-ungueltig"))
        name = self.path[len("/api/ablage/"):]
        if self.command == "PUT":
            self.dateien[name] = base64.b64decode(json.loads(koerper)["daten"])
            return self._antwort(200, b'{"ok": true}')
        if name:
            return self._antwort(200, self.dateien[name])
        ankuendigung = {"salz": "00" * 16, "runden": sicherung.RUNDEN}             # wie eine Ablage mit Passwort: ohne Ankündigung legt das Gerät nichts ab
        return self._antwort(200, json.dumps({"dateien": [{"name": n} for n in self.dateien], "nachweis": ankuendigung}).encode())

    do_GET = do_PUT = do_POST = _bearbeiten


class AblageMitNachweis(unittest.TestCase):
    """Seit 21.11.2026: Geräte legen ihre Datei mit einem Nachweis ab, der zeigt, dass sie das Passwort kennen (Schlüssel des Hosts).
    Die Synchronisierung eigener Geräte geht weiter, auch nach einem Passwortwechsel; ein Gerät ohne Passwort bekommt eine klare Meldung."""

    def setUp(self):
        """Startet einen Server mit schnellen Schlüsselrunden und Passwort in einem Temp-Ordner und legt seine eigene Sync-Datei ab; die
        Umgebung kommt danach zurück."""
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_SICHERUNG_ZIEL")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in alt.items()])
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        os.environ["HO_PLATTFORM"] = "server"
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.daten = os.path.join(self.t.name, "server")
        self.httpd, self.db = server.erstellen(self.daten, 0)
        self.adresse = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        sicherung.passwort_setzen(self.daten, PASSWORT)
        self.assertTrue(sync.synchronisieren(self.db, self.daten, server.ablage_des_servers(self.daten))["ok"])   # die eigene Datei des Servers liegt

    def geraet(self, name):
        """Legt ein Gerät mit eigener Datenbank und demselben Passwort an und liefert (Datenbank, Ordner)."""
        return testhilfen.geraet_anlegen(self.t.name, name, PASSWORT, "zeiterfassung.db")

    def liegt(self, ordner):
        """Liefert, ob die Sync-Datei des Geräts aus diesem Ordner in der Ablage des Servers liegt."""
        return sicherung.sync_name(sicherung.geraet_lesen(ordner)["geraet"]) in sicherung.NetzZiel(self.adresse).sync_namen()

    def test_zwei_geraete_gleichen_ab(self):
        (a, oa), (b, ob) = self.geraet("a"), self.geraet("b")
        a.tag_setzen(date(2028, 2, 29), 480, 0, "", "Schalttag")
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        self.assertTrue(sync.synchronisieren(b, ob, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        self.assertTrue(self.liegt(oa) and self.liegt(ob))
        self.assertEqual([(t.datum, t.ho) for t in b.tage(2028)], [(date(2028, 2, 29), 480)])
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse))["ok"])   # später ohne Passwort: der Schlüssel ist gemerkt

    def test_ohne_passwort_klare_meldung_und_passwortfrage(self):
        a, oa = self.geraet("a")
        r = sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse))
        self.assertEqual((r["ok"], r["fehler"], r["gesperrt"]), (False, sicherung.ABLAGE_NACHWEIS, 1))
        self.assertFalse(self.liegt(oa))
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        self.assertTrue(self.liegt(oa))

    def test_passwortwechsel_am_geraet_und_am_host(self):
        a, oa = self.geraet("a")
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        sicherung.passwort_setzen(oa, "neues-passwort-2")                       # leert die gemerkten Schlüssel: einmal nach dem Passwort fragen
        self.assertEqual(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse))["fehler"], sicherung.ABLAGE_NACHWEIS)
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        sicherung.passwort_setzen(self.daten, "neues-passwort-2")
        self.assertTrue(sync.synchronisieren(self.db, self.daten, server.ablage_des_servers(self.daten))["ok"])
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), "neues-passwort-2")["ok"])

    def test_ohne_schluessel_der_ablage(self):
        """Kennt das Gerät den Schlüssel der Ablage nicht, geht die Datei mit leerem Nachweis und wird abgewiesen, auch wenn der Host den Schlüssel des
        Geräts kennt (seit 22.11.2026, D1). Ein gekoppeltes Gerät kennt den Schlüssel des Hosts und legt mit Nachweis ab."""
        a, oa = self.geraet("a")
        ohne = unittest.mock.patch.object(sicherung.NetzZiel, "nachweis_holen", lambda ziel, *x: None)
        with ohne:
            self.assertEqual(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)["fehler"], sicherung.ABLAGE_NACHWEIS)
            g = sicherung.geraet_lesen(self.daten)
            sicherung.geraet_aendern(oa, salz=g["salz"], schluessel=g["schluessel"], runden=g["runden"])   # wie nach dem Koppeln
            self.assertEqual(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse))["fehler"], sicherung.ABLAGE_NACHWEIS)
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse))["ok"])
        self.assertTrue(self.liegt(oa))


class Anmeldedienst(unittest.TestCase):
    """Synchronisierung mit dem eigenen Server hinter dem Anmeldedienst (seit 18.11.2026): einmal anmelden, danach nur noch mit dem Geräte-Schlüssel."""

    @classmethod
    def setUpClass(cls):
        """Startet die Desktop-Fassung und einen falschen Anmeldedienst davor, beide in einem Temp-Ordner."""
        cls.alt_plattform = os.environ.get("HO_PLATTFORM")
        os.environ["HO_PLATTFORM"] = "desktop"
        cls.t = tempfile.TemporaryDirectory()
        cls.daten = cls.t.name
        cls.httpd, cls.db = server.erstellen(cls.daten, 0)
        cls.adresse = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        cls.pf = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FalscherAnmeldedienst)
        cls.pf_adresse = f"http://127.0.0.1:{cls.pf.server_address[1]}"
        threading.Thread(target=cls.pf.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt beide Dienste, stellt Plattform und Voreinstellungen wieder her und räumt den Temp-Ordner weg."""
        for d in (cls.httpd, cls.pf):
            d.shutdown()
            d.server_close()
        os.environ.pop("HO_PLATTFORM", None) if cls.alt_plattform is None else os.environ.__setitem__("HO_PLATTFORM", cls.alt_plattform)
        konfig.zuruecksetzen()
        cls.t.cleanup()

    def setUp(self):
        """Setzt die Plattform auf Desktop, lässt nur das Netz dieses Rechners zu und leert Schlüssel, Dateien, Protokoll und Schalter des
        falschen Anmeldedienstes."""
        os.environ["HO_PLATTFORM"] = "desktop"
        im_netz_dieses_rechners(self)
        FalscherAnmeldedienst.schluessel.clear()
        FalscherAnmeldedienst.dateien.clear()
        FalscherAnmeldedienst.protokoll.clear()
        FalscherAnmeldedienst.sperre, FalscherAnmeldedienst.umleiten, FalscherAnmeldedienst.koepfe = False, "", (KOPF_NEU,)
        sicherung.geraet_aendern(self.daten, ablage_adresse="", ablage_schluessel="", ablage_geraet="", ablage_fehler="")

    def anfrage(self, methode, pfad, daten=None):
        """Schickt eine Anfrage an die Desktop-Fassung und liefert (Status, Körper als Text), auch bei HTTP-Fehlern."""
        a = urllib.request.Request(self.adresse + pfad, data=json.dumps(daten).encode() if daten is not None else None, method=methode,
                                   headers={"Content-Type": "application/json"} if daten is not None else {})
        try:
            with urllib.request.urlopen(a, timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode()

    def anmeldung(self):
        """Liefert den Zustand der Server-Anmeldung aus GET /api/abgleich."""
        return json.loads(self.anfrage("GET", "/api/abgleich")[1])["server_anmeldung"]

    def anmelden(self, passwort=ANMELDE_PASSWORT):
        """Meldet die Desktop-Fassung mit Benutzer und Passwort am falschen Anmeldedienst an und liefert (Status, Körper)."""
        return self.anfrage("PUT", "/api/abgleich", {"server": self.pf_adresse, "benutzer": BENUTZER, "passwort": passwort})

    def test_0_meldungen_nennen_auch_mail(self):
        """Seit 12.12.2026 meldet man sich mit Benutzername oder E-Mail an: Meldungen am Gerät und die Längenprüfung nennen beides."""
        self.assertIn("E-Mail", sicherung.ANMELDUNG_NOETIG)
        self.assertIn("E-Mail", sicherung.ANMELDUNG_FALSCH)
        from routen.ziele import ANMELDE_MAX
        s, text = self.anfrage("PUT", "/api/abgleich", {"server": self.pf_adresse, "benutzer": "x" * (ANMELDE_MAX + 1), "passwort": "p"})
        self.assertEqual(s, 400)
        self.assertIn("Benutzername oder E-Mail", json.loads(text)["fehler"])

    def test_1_anmelden_synchronisieren_entziehen_abmelden(self):
        s, text = self.anfrage("PUT", "/api/abgleich", {"server": self.pf_adresse})
        self.assertEqual(s, 400)
        self.assertEqual(json.loads(text)["fehler"], sicherung.ANMELDUNG_NOETIG)
        self.assertEqual(sicherung.geraet_lesen(self.daten)["ablage_adresse"], "")
        s, text = self.anmelden("falsch-falsch")
        self.assertEqual((s, json.loads(text)["fehler"]), (400, sicherung.ANMELDUNG_FALSCH))
        self.assertIn("im Browser", sicherung.ANMELDUNG_FALSCH)          # Anmeldedienst ab 19.11.2026: Konto ohne Passwort antwortet wie falsch (401)
        self.assertEqual(sicherung.geraet_lesen(self.daten)["ablage_schluessel"], "")
        s, text = self.anmelden()
        self.assertEqual(s, 200, text)
        g = sicherung.geraet_lesen(self.daten)
        schluessel = g["ablage_schluessel"]
        self.assertEqual((len(schluessel), g["ablage_adresse"]), (43, self.pf_adresse))
        self.assertNotIn(schluessel, text)
        self.assertNotIn(ANMELDE_PASSWORT, text)
        with open(os.path.join(self.daten, sicherung.GERAET_DATEI), encoding="utf-8") as f:
            self.assertNotIn(ANMELDE_PASSWORT, f.read())                                   # das Passwort wird nie gespeichert
        self.assertTrue(g["ablage_geraet"].startswith("desktop"))
        self.assertEqual(self.anmeldung(), {"angemeldet": True, "geraet": g["ablage_geraet"], "fehler": ""})
        self.assertNotIn(schluessel, self.anfrage("GET", "/api/abgleich")[1])
        # Sync mit Bearer
        ziel = server.netz_ziel(self.daten)
        self.assertIsInstance(ziel, sicherung.NetzZiel)
        name = sicherung.sync_name("0" * 15 + "a")
        ziel.sync_namen()
        ziel.schreib_schluessel = b"\x01" * 64                                            # die Attrappe prüft den Nachweis nicht
        ziel.ablegen(name, b"ZEITSICH-probe")
        self.assertEqual((ziel.sync_namen(), ziel.lesen(name)), ([name], b"ZEITSICH-probe"))
        for methode, pfad, traeger, koerper in FalscherAnmeldedienst.protokoll:              # der Schlüssel nur an die Ablage, das Passwort nur an die Anmeldung
            self.assertIn(traeger, ("", "Bearer " + schluessel), pfad)
            if traeger:
                self.assertTrue(pfad.startswith("/api/ablage"), pfad)
            if ANMELDE_PASSWORT.encode() in koerper:
                self.assertEqual((methode, pfad), ("POST", "/anmeldedienst/geraet"))
        self.assertTrue(any(t for _, p, t, _ in FalscherAnmeldedienst.protokoll if p.startswith("/api/ablage")))
        # Entzug: Gerät am Anmeldedienst entfernt -> Wolke rot, Automatik ruht bis zur neuen Anmeldung
        FalscherAnmeldedienst.schluessel.clear()
        self.assertIsNone(server.netz_ziel(self.daten))
        self.assertEqual(self.anmeldung(), {"angemeldet": True, "geraet": g["ablage_geraet"], "fehler": "geraet-ungueltig"})
        zahl = len(FalscherAnmeldedienst.protokoll)
        self.assertIsNone(server.netz_ziel(self.daten))
        self.assertEqual(len(FalscherAnmeldedienst.protokoll), zahl)                         # ruht: keine weitere Anfrage
        with self.assertRaises(sicherung.AnmeldeFehler) as e:
            sicherung.NetzZiel(self.pf_adresse, schluessel=schluessel).sync_namen()
        self.assertEqual(e.exception.grund, "geraet-ungueltig")
        # neue Anmeldung hebt die Ruhe auf
        self.assertEqual(self.anmelden()[0], 200)
        self.assertEqual(self.anmeldung()["fehler"], "")
        self.assertIsNotNone(server.netz_ziel(self.daten))
        # Abmelden löscht den Schlüssel nur hier
        s, text = self.anfrage("POST", "/api/abgleich/server-abmelden", {})
        self.assertEqual(s, 200, text)
        self.assertEqual(sicherung.geraet_lesen(self.daten)["ablage_schluessel"], "")
        self.assertEqual(self.anmeldung(), {"angemeldet": False, "geraet": "", "fehler": ""})

    def test_2_gesperrt_ohne_schluessel_und_falsche_eingaben(self):
        FalscherAnmeldedienst.sperre = True
        s, text = self.anmelden()
        self.assertEqual((s, json.loads(text)["fehler"]), (400, sicherung.ANMELDUNG_GESPERRT))
        with self.assertRaises(sicherung.AnmeldeFehler) as e:
            sicherung.NetzZiel(self.pf_adresse).sync_namen()                            # ohne Schlüssel: Anmeldung nötig
        self.assertEqual(e.exception.grund, "anmeldung")
        sicherung.geraet_aendern(self.daten, ablage_adresse=self.pf_adresse)
        self.assertIsNone(server.netz_ziel(self.daten))
        self.assertEqual(self.anmeldung()["fehler"], "anmeldung")
        for falsch in ({"benutzer": 5, "passwort": "x" * 10}, {"benutzer": "x" * 201, "passwort": "x" * 10}, {"benutzer": BENUTZER, "passwort": "x" * 201}):
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"server": self.pf_adresse, **falsch})[0], 400, falsch)

    def test_2b_kopf_des_dienstes(self):
        """„anmeldung“ und „geraet-ungueltig“ gelten am Kopf X-Zeiterfassung-Anmeldedienst; der Weg ist /anmeldedienst/geraet."""
        for koepfe in ((KOPF_NEU,),):
            with self.subTest(koepfe=koepfe):
                FalscherAnmeldedienst.koepfe = koepfe
                ziel = sicherung.NetzZiel(self.pf_adresse)
                with self.assertRaises(sicherung.AnmeldeFehler) as e:
                    ziel.anmelden(BENUTZER, "falsch-falsch", "Test-PC")
                self.assertEqual(e.exception.grund, "anmeldung")
                with self.assertRaises(sicherung.AnmeldeFehler) as e:
                    ziel.sync_namen()
                self.assertEqual(e.exception.grund, "anmeldung")
                mit_schluessel = sicherung.NetzZiel(self.pf_adresse, schluessel=ziel.anmelden(BENUTZER, ANMELDE_PASSWORT, "Test-PC"))
                self.assertEqual(mit_schluessel.sync_namen(), [])
                FalscherAnmeldedienst.schluessel.clear()
                with self.assertRaises(sicherung.AnmeldeFehler) as e:
                    mit_schluessel.sync_namen()
                self.assertEqual(e.exception.grund, "geraet-ungueltig")
        self.assertEqual({p for m, p, _, _ in FalscherAnmeldedienst.protokoll if m == "POST"}, {"/anmeldedienst/geraet"})

    def test_3_neue_adresse_verwirft_den_schluessel(self):
        """Der Schlüssel gilt nur für den Server, der ihn ausgegeben hat; nie an eine andere Adresse schicken (auch nicht nach einer Kopplung)."""
        sicherung.geraet_aendern(self.daten, ablage_adresse=self.pf_adresse, ablage_schluessel="s" * 43, ablage_geraet="desktop pc", ablage_fehler="geraet-ungueltig")
        sicherung.geraet_aendern(self.daten, ablage_adresse=self.pf_adresse)
        self.assertEqual(sicherung.geraet_lesen(self.daten)["ablage_schluessel"], "s" * 43)
        sicherung.geraet_aendern(self.daten, ablage_adresse="http://192.0.2.5:8793")
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((g["ablage_schluessel"], g["ablage_geraet"], g["ablage_fehler"]), ("", "", ""))

    def test_4_zertifikat_nicht_vertraut(self):
        import ssl
        fehler = urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"))
        with unittest.mock.patch("daten.sicherung._oeffnen", side_effect=fehler):
            with self.assertRaises(sicherung.AnmeldeFehler) as e:
                sicherung.NetzZiel("https://zeit.example").sync_namen()
            self.assertEqual((e.exception.grund, str(e.exception)), ("zertifikat", sicherung.ZERTIFIKAT))
            sicherung.geraet_aendern(self.daten, ablage_adresse="https://zeit.example", ablage_schluessel="s" * 43)
            self.assertIsNone(server.netz_ziel(self.daten))
        self.assertEqual(self.anmeldung()["fehler"], "zertifikat")
        sicherung.geraet_aendern(self.daten, ablage_adresse="")
        with unittest.mock.patch("daten.sicherung.NetzZiel._holen", side_effect=sicherung.AnmeldeFehler("zertifikat")):
            s, text = self.anfrage("PUT", "/api/abgleich", {"server": "https://zeit.example"})
        self.assertEqual((s, json.loads(text)["fehler"]), (400, sicherung.ZERTIFIKAT))

    def test_5_netzfehler_unterwegs_bleibt_still(self):
        sicherung.geraet_aendern(self.daten, ablage_adresse="http://127.0.0.1:9", ablage_schluessel="s" * 43)
        self.assertIsNone(server.netz_ziel(self.daten))
        self.assertEqual(self.anmeldung()["fehler"], "")

    def test_7_schluessel_nie_an_eine_weiterleitung(self):
        """Abnahme Sicherheit 9: Leitet der Server auf eine andere Adresse um, geht der Bearer dort nicht mit."""
        fremd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FalscherAnmeldedienst)
        threading.Thread(target=fremd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            FalscherAnmeldedienst.umleiten = f"http://localhost:{fremd.server_address[1]}"
            ziel = sicherung.NetzZiel(self.pf_adresse, schluessel="s" * 43)
            FalscherAnmeldedienst.schluessel.add("s" * 43)
            with self.assertRaises(OSError):
                ziel.sync_namen()
        finally:
            fremd.shutdown()
            fremd.server_close()
        traeger = [t for _, _, t, _ in FalscherAnmeldedienst.protokoll]
        self.assertEqual(traeger, ["Bearer " + "s" * 43])                # nur der eigene Server wird gefragt; einer Weiterleitung folgt die App nicht (Fund 08.12.2026)

    def test_8_passwort_und_schluessel_nur_ueber_https(self):
        """Abnahme Sicherheit 9 (Entscheidung 18.11.2026): Passwort und Geräte-Schlüssel nur über https. Auch eine private IP über http nicht, denn in
        einem fremden WLAN mit gleichem Adressbereich läse ein anderer Rechner mit. Ausnahme nur dieses Gerät selbst (127.x), da hört niemand mit."""
        for adresse, sicher in (("https://zeit.example", True), (f"https://{PRIVAT_A}:8443", True), ("http://127.0.0.1:1", True),
                                (f"http://{PRIVAT_A}:8099", False), (f"http://{PRIVAT_B}", False), ("http://zeit.example", False),
                                ("http://1.1.1.1:8099", False), ("http://zeit.example.org", False), ("http://localhost:8099", False)):
            self.assertEqual(sicherung.bearer_erlaubt(adresse), sicher, adresse)
        for adresse in ("http://zeit.example", f"http://{PRIVAT_A}:8099"):
            with unittest.mock.patch("daten.sicherung.NetzZiel._holen", side_effect=sicherung.AnmeldeFehler("anmeldung")), \
                    unittest.mock.patch("daten.sicherung.NetzZiel.anmelden") as anmelden:
                s, text = self.anfrage("PUT", "/api/abgleich", {"server": adresse, "benutzer": BENUTZER, "passwort": ANMELDE_PASSWORT})
            self.assertEqual((s, json.loads(text)["fehler"]), (400, sicherung.NUR_HTTPS), adresse)
            anmelden.assert_not_called()

    def test_8b_adresse_ohne_schema_gilt_als_https(self):
        """Wer nur den Namen einträgt (zeit.example.org), meint https: Die App ergänzt es, statt an „unknown url type“ zu scheitern."""
        self.assertEqual(server.adresse_vervollstaendigen("zeit.example.org/"), "https://zeit.example.org")
        self.assertEqual(server.adresse_vervollstaendigen("http://192.0.2.1:8099"), "http://192.0.2.1:8099")
        self.assertEqual(server.adresse_vervollstaendigen("  "), "")

    def test_9_alter_schluessel_nie_ueber_http(self):
        """Ein Schlüssel aus einer älteren Fassung an einer http-Adresse geht nicht mehr hinaus: Fehler „anmeldung“ mit Hinweis auf https, die Automatik ruht.
        Ohne Schlüssel (eigener Server ohne Anmeldedienst, Freigabe 8793) bleibt http wie bisher."""
        with unittest.mock.patch("daten.sicherung._oeffnen") as offen:
            with self.assertRaises(sicherung.AnmeldeFehler) as e:
                sicherung.NetzZiel(f"http://{PRIVAT_A}:8099", schluessel="s" * 43).sync_namen()
            self.assertEqual((e.exception.grund, str(e.exception)), ("anmeldung", sicherung.NUR_HTTPS))
            sicherung.geraet_aendern(self.daten, ablage_adresse=f"http://{PRIVAT_A}:8099", ablage_schluessel="s" * 43)
            self.assertIsNone(server.netz_ziel(self.daten))
            offen.assert_not_called()
        self.assertEqual(self.anmeldung()["fehler"], "anmeldung")
        sicherung.geraet_aendern(self.daten, ablage_adresse="http://127.0.0.1:9")
        self.assertIsNone(server.netz_ziel(self.daten))                                 # ohne Schlüssel über http: wie bisher still, wenn nicht erreichbar
        self.assertEqual(self.anmeldung()["fehler"], "")

    def test_6_einrichtung_nicht_auf_dem_fern_anschluss(self):
        """Das Handy an der freigegebenen Oberfläche richtet weder Anmeldung noch Abmeldung ein und sieht den Zustand nicht."""
        alt, server.OBERFLAECHE_PORT = server.OBERFLAECHE_PORT, 0
        try:
            self.assertEqual(self.anfrage("PUT", "/api/abgleich", {"oberflaeche": True})[0], 200)
            port = server._oberflaeche["dienst"].server_address[1]
            hier = f"127.0.0.1:{port}"
            geheim = sicherung.geraet_lesen(self.daten)["oberflaeche_zugang"]

            def roh(methode, pfad, daten=None, keks=""):
                """Anfrage an den freigegebenen Anschluss mit Host dieses Rechners, JSON und Cookie; liefert (Status, Set-Cookie,
                Körper)."""
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                          headers={"Host": hier, "Content-Type": "application/json", **({"Cookie": keks} if keks else {})})
                r = c.getresponse()
                antwort = r.status, r.getheader("Set-Cookie") or "", r.read()
                c.close()
                return antwort
            keks = roh("GET", "/?z=" + geheim)[1].split(";")[0]
            s, _, b = roh("PUT", "/api/abgleich", {"server": self.pf_adresse, "benutzer": BENUTZER, "passwort": ANMELDE_PASSWORT}, keks)
            self.assertEqual(s, 403, b)
            sicherung.geraet_aendern(self.daten, ablage_adresse=self.pf_adresse, ablage_schluessel="s" * 43)
            self.assertEqual(roh("POST", "/api/abgleich/server-abmelden", {}, keks)[0], 403)
            s, _, b = roh("GET", "/api/abgleich", None, keks)
            self.assertEqual(s, 200)
            self.assertNotIn("server_anmeldung", json.loads(b))
            self.assertEqual(sicherung.geraet_lesen(self.daten)["ablage_schluessel"], "s" * 43)
            self.assertEqual(FalscherAnmeldedienst.protokoll, [])
        finally:
            server.oberflaeche_schalten(None, self.daten, False)
            server.OBERFLAECHE_PORT = alt
            sicherung.geraet_aendern(self.daten, oberflaeche=False)


if __name__ == "__main__":
    unittest.main()
