# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests 29.11.2026 zum Team Kopfzeilen (unabhängig geschrieben): Kamera nur in der Android-App (server.schutz_kopf), Fehler der
Standardbibliothek in App und Anmeldedienst als JSON mit Schutz-Kopfzeilen und ohne Echo, Cookies des Anmeldedienstes über HTTPS mit Secure,
no-store auch bei Anfragen an Grenztagen (Schaltjahr, Jahreswechsel), Hash der Datenschutz-Seite."""
import base64
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import tempfile
import threading
import unittest

import server
from tests.test_sicherheit import AnmeldedienstBasis, ad_passwort, anmeldedienst   # dort steht anmeldedienst/ im Suchpfad
from tests.vorlage import SERVER_TAKT

ORDNER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATENSCHUTZ = os.path.join(ORDNER, "mobil", "web", "datenschutz.html")
SCHAEDLICH = "<script>alert(1)</script>"


def rechte(kopf_wert: str) -> dict:
    """Permissions-Policy -> {Funktion: Erlaubnis}."""
    return dict(teil.strip().split("=", 1) for teil in kopf_wert.split(","))


def roh_senden(port: int, zeilen: bytes) -> bytes:
    """Schickt rohe Bytes (auch kaputte Anfragezeilen) und liest die ganze Antwort."""
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(zeilen)
        teile = []
        while True:
            stueck = s.recv(65536)
            if not stueck:
                return b"".join(teile)
            teile.append(stueck)


def zerlegen(antwort: bytes) -> tuple:
    """Rohe HTTP-Antwort -> (Status, Kopf mit kleinen Namen, Körper)."""
    kopf, _, koerper = antwort.partition(b"\r\n\r\n")
    zeilen = kopf.decode("latin-1").split("\r\n")
    felder = {}
    for z in zeilen[1:]:
        name, _, wert = z.partition(":")
        felder[name.strip().lower()] = wert.strip()
    return int(zeilen[0].split()[1]), felder, koerper


class PlattformUmgebung(unittest.TestCase):
    """Setzt HO_PLATTFORM je Test und stellt den alten Wert wieder her."""

    def plattform(self, wert):
        """Setzt HO_PLATTFORM auf wert (None entfernt sie) und stellt den alten Wert nach dem Test wieder her."""
        alt = os.environ.get("HO_PLATTFORM")
        if wert is None:
            os.environ.pop("HO_PLATTFORM", None)
        else:
            os.environ["HO_PLATTFORM"] = wert
        self.addCleanup(lambda: os.environ.__setitem__("HO_PLATTFORM", alt) if alt is not None else os.environ.pop("HO_PLATTFORM", None))


class SchutzKopfFunktion(PlattformUmgebung):
    """server.schutz_kopf ohne Netz."""

    def test_kamera_nur_bei_android_auch_gross_und_mit_leerzeichen(self):
        for wert, kamera in (("android", "(self)"), (" Android ", "(self)"), ("ANDROID", "(self)")):
            self.plattform(wert)
            self.assertEqual(rechte(server.schutz_kopf()["Permissions-Policy"])["camera"], kamera, wert)

    def test_unbekannte_oder_fehlende_fassung_ohne_kamera(self):
        for wert in (None, "", "ios", "android2", "androidx", "desktop", "browser", "server"):
            self.plattform(wert)
            self.assertEqual(rechte(server.schutz_kopf()["Permissions-Policy"])["camera"], "()", wert)

    def test_alle_anderen_geraete_bleiben_aus_auch_auf_android(self):
        """Android nennt nur, was die WebView kennt (30.11.2026: payment, usb, serial, hid, bluetooth meldete sie als unbekannt); die anderen Fassungen alle."""
        self.plattform("android")
        r = rechte(server.schutz_kopf()["Permissions-Policy"])
        for name in ("geolocation", "microphone", "midi", "display-capture"):
            self.assertEqual(r[name], "()", name)
        self.assertEqual(len(r), 5)                                   # jede Funktion genau einmal
        self.plattform("server")
        r = rechte(server.schutz_kopf()["Permissions-Policy"])
        for name in ("geolocation", "microphone", "payment", "usb", "serial", "hid", "bluetooth", "midi", "display-capture"):
            self.assertEqual(r[name], "()", name)
        self.assertEqual(len(r), 10)

    def test_aenderung_am_ergebnis_wirkt_nicht_auf_die_naechste_antwort(self):
        self.plattform("android")
        erstes = server.schutz_kopf()
        erstes["X-Frame-Options"] = "SAMEORIGIN"
        erstes["Permissions-Policy"] = "camera=*"
        self.plattform("server")
        zweites = server.schutz_kopf()
        self.assertEqual(zweites["X-Frame-Options"], "DENY")
        self.assertEqual(rechte(zweites["Permissions-Policy"])["camera"], "()")
        self.assertNotIn("Permissions-Policy", server.SCHUTZ_KOPF)    # die Vorlage selbst bleibt ohne Gerätefunktionen


class AppAntworten(PlattformUmgebung):
    """Ein App-Dienst mit leerer Datenbank in einem Wegwerf-Ordner."""

    @classmethod
    def setUpClass(cls):
        """Startet einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        cls.ordner = tempfile.mkdtemp()
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt den Server und räumt den Wegwerf-Ordner weg."""
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.ordner, True)

    def anfrage(self, methode, pfad, body=None, kopf=None) -> tuple:
        """-> (Status, Kopf mit kleinen Namen, Körper)."""
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            v.request(methode, pfad, body=body, headers=kopf or {})
            r = v.getresponse()
            return r.status, {k.lower(): w for k, w in r.getheaders()}, r.read()
        finally:
            v.close()

    def schutz(self, kopf: dict, wo) -> None:
        """Feste Schutz-Kopfzeilen der App."""
        self.assertEqual(kopf.get("x-content-type-options"), "nosniff", wo)
        self.assertEqual(kopf.get("x-frame-options"), "DENY", wo)
        self.assertEqual(kopf.get("referrer-policy"), "no-referrer", wo)
        self.assertEqual(kopf.get("cross-origin-opener-policy"), "same-origin", wo)

    def test_android_kamera_auch_auf_fehler_umleitung_und_304(self):
        self.plattform("android")
        s, kopf, _ = self.anfrage("BREW", "/")
        self.assertEqual(rechte(kopf["permissions-policy"])["camera"], "(self)", "send_error")
        s, kopf, _ = self.anfrage("GET", "/")
        s, kopf, _ = self.anfrage("GET", "/", kopf={"If-None-Match": kopf["etag"]})
        self.assertEqual(s, 304)
        self.assertEqual(rechte(kopf["permissions-policy"])["camera"], "(self)", "304")

    def test_server_kamera_aus_auf_fehler_und_304(self):
        self.plattform("server")
        s, kopf, _ = self.anfrage("BREW", "/")
        self.assertEqual(rechte(kopf["permissions-policy"])["camera"], "()")
        s, kopf, _ = self.anfrage("GET", "/")
        s, kopf, _ = self.anfrage("GET", "/", kopf={"If-None-Match": kopf["etag"]})
        self.assertEqual(rechte(kopf["permissions-policy"])["camera"], "()")

    def test_kopfzeilen_je_genau_einmal(self):
        for methode, pfad in (("GET", "/"), ("GET", "/api/konfig"), ("BREW", "/"), ("GET", "/gibt-es-nicht")):
            v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            try:
                v.request(methode, pfad)
                namen = [k.lower() for k, _ in v.getresponse().getheaders()]
            finally:
                v.close()
            for name in ("permissions-policy", "x-frame-options", "cache-control", "x-content-type-options"):
                self.assertLessEqual(namen.count(name), 1, (methode, pfad, name))

    def test_kaputte_anfragezeile_json_ohne_echo(self):
        status, kopf, koerper = zerlegen(roh_senden(self.port, f"GET /{SCHAEDLICH} HTTP/9.9\r\n\r\n".encode()))
        self.assertIn(status, (400, 505))
        self.assertIn("application/json", kopf["content-type"])
        self.assertEqual(kopf["cache-control"], "no-store")
        self.schutz(kopf, "kaputte Zeile")
        self.assertNotIn(b"script", koerper)
        self.assertEqual(int(kopf["content-length"]), len(koerper))
        json.loads(koerper)

    def test_zu_lange_adresse_json_ohne_echo(self):
        status, kopf, koerper = zerlegen(roh_senden(self.port, b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"))
        self.assertEqual(status, 414)
        self.assertIn("application/json", kopf["content-type"])
        self.schutz(kopf, "414")
        self.assertNotIn(b"aaaa", koerper)

    def test_fremde_methode_ohne_echo_und_ohne_python(self):
        s, kopf, koerper = self.anfrage("BREW", "/" + "x" * 10 + "%3Cscript%3E")
        self.assertEqual(s, 501)
        self.assertNotIn(b"BREW", koerper)
        self.assertNotIn(b"script", koerper.lower())
        self.assertNotIn("python", kopf.get("server", "").lower())

    def test_head_auf_404_mit_schutz_ohne_koerper(self):
        s, kopf, koerper = self.anfrage("HEAD", "/gibt-es-nicht")
        self.schutz(kopf, "HEAD 404")
        self.assertEqual(koerper, b"")

    def test_schreiben_von_fremder_seite_abgelehnt_mit_schutz(self):
        s, kopf, koerper = self.anfrage("POST", "/api/stempel", b"{}", {"Content-Type": "application/json", "Origin": "https://boese.example",
                                                                        "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(s, 403)
        self.schutz(kopf, "fremde Seite")
        self.assertEqual(kopf["cache-control"], "no-store")
        self.assertNotIn(b"boese", koerper)

    def test_schreiben_ohne_json_kopf_abgelehnt_mit_schutz(self):
        s, kopf, koerper = self.anfrage("POST", "/api/stempel", b"a=" + SCHAEDLICH.encode(), {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertIn(s, (403, 415))
        self.schutz(kopf, "ohne JSON")
        self.assertNotIn(b"script", koerper)

    def test_grenztage_nie_gespeichert(self):
        """Schaltjahr (Februar 2024), Jahreswechsel (Dezember 2025, Januar 2026): Daten-Antworten tragen no-store und die Schutz-Kopfzeilen."""
        for pfad in ("/api/monatsnachweis/2024/2", "/api/monatsnachweis/2025/12", "/api/monatsnachweis/2026/1", "/api/feiertage/2024"):
            s, kopf, _ = self.anfrage("GET", pfad)
            self.assertLess(s, 500, pfad)
            self.assertEqual(kopf["cache-control"], "no-store", pfad)
            self.schutz(kopf, pfad)

    def test_unsinniges_datum_ohne_echo_mit_schutz(self):
        for pfad in ("/api/monatsnachweis/2024/13", "/api/monatsnachweis/2025/0", "/api/monatsnachweis/1969/12", "/api/monatsnachweis/2201/1"):
            s, kopf, koerper = self.anfrage("GET", pfad)
            self.assertIn(s, (400, 404), pfad)
            self.schutz(kopf, pfad)
            self.assertEqual(kopf["cache-control"], "no-store", pfad)
            self.assertNotIn(b"Traceback", koerper, pfad)


class AnmeldedienstFehlerUndKekse(AnmeldedienstBasis):
    """send_error des Anmeldedienstes und Secure über HTTPS."""

    def test_kaputte_anfragezeile_json_mit_schutz_ohne_echo(self):
        self.starten("eva")
        status, kopf, koerper = zerlegen(roh_senden(self.port, f"GET /{SCHAEDLICH} HTTP/9.9\r\n\r\n".encode()))
        self.assertIn(status, (400, 505))
        self.assertIn("application/json", kopf["content-type"])
        for name, wert in anmeldedienst.SCHUTZ_KOPF.items():
            self.assertEqual(kopf.get(name.lower()), wert, name)
        self.assertNotIn(b"script", koerper)
        self.assertEqual(json.loads(koerper)["fehler"], anmeldedienst.TEXT_UNGUELTIG)
        self.assertEqual(int(kopf["content-length"]), len(koerper))

    def test_zu_lange_adresse_ohne_echo(self):
        self.starten("eva")
        status, kopf, koerper = zerlegen(roh_senden(self.port, b"GET /" + b"b" * 70000 + b" HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"))
        self.assertEqual(status, 414)
        self.assertEqual(kopf.get("x-frame-options"), "DENY")
        self.assertNotIn(b"bbbb", koerper)

    def test_fremde_methode_schliesst_die_verbindung(self):
        self.starten("eva")
        status, kopf, koerper = zerlegen(roh_senden(self.port, b"BREW / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"))
        self.assertEqual(status, 501)
        self.assertEqual(kopf.get("connection", "").lower(), "close")
        self.assertNotIn(b"BREW", koerper)

    def test_sitzungs_cookie_ueber_https_mit_secure(self):
        self.starten("eva", sicher=True)
        status, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["eva"], "passwort": ad_passwort("eva")})
        self.assertEqual(status, 200)
        keks = next(k for k in kopf["set-cookie"] if k.startswith(anmeldedienst.SITZUNG_COOKIE + "="))
        teile = {t.strip().lower() for t in keks.split(";")}
        self.assertIn("secure", teile)
        self.assertIn("httponly", teile)
        self.assertIn("samesite=strict", teile)

    def test_gefaelschtes_https_vom_fremden_gibt_kein_secure_vor(self):
        """X-Forwarded-Proto zählt nur vom eingetragenen Proxy; ohne Proxy bleibt es HTTP (kein falsches Sicherheitsgefühl, kein kaputtes Cookie)."""
        self.starten("eva")
        status, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["eva"], "passwort": ad_passwort("eva")}, {"X-Forwarded-Proto": "https"})
        keks = next(k for k in kopf["set-cookie"] if k.startswith(anmeldedienst.SITZUNG_COOKIE + "="))
        self.assertNotIn("secure", {t.strip().lower() for t in keks.split(";")})

    def test_falsches_passwort_ohne_echo_mit_schutz(self):
        self.starten("eva")
        s, kopf, koerper = self.anfrage("POST", "/anmelden", {"kennung": self.ids["eva"], "passwort": SCHAEDLICH})
        self.assertEqual(s, 401)
        self.assertEqual(kopf["cache-control"], "no-store")
        self.assertNotIn(b"script", koerper)
        self.assertFalse([k for k in kopf["set-cookie"] if k.startswith(anmeldedienst.SITZUNG_COOKIE + "=") and "Max-Age=0" not in k])


class DatenschutzRichtlinie(unittest.TestCase):
    """Die Datenschutz-Seite der Web-App auf GitHub Pages: nur meta-CSP möglich."""

    @classmethod
    def setUpClass(cls):
        """Liest die Datenschutz-Seite und daraus die Content-Security-Policy."""
        with open(DATENSCHUTZ, encoding="utf-8", newline="") as f:
            cls.html = f.read()
        cls.csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', cls.html)[1]

    def test_genau_ein_stilblock_und_kein_skript(self):
        self.assertEqual(len(re.findall(r"<style\b", self.html)), 1)
        self.assertNotIn("<script", self.html.lower())
        self.assertNotRegex(self.html, r"\son[a-z]+\s*=")              # keine Ereignis-Attribute

    def test_hash_passt_zum_block_mit_lf(self):
        block = re.search(r"<style>(.*?)</style>", self.html, re.S)[1].replace("\r\n", "\n")
        hash_wert = base64.b64encode(hashlib.sha256(block.encode("utf-8")).digest()).decode()
        self.assertIn(f"'sha256-{hash_wert}'", self.csp)

    def test_richtlinie_ohne_lockerung(self):
        teile = {t.strip().split()[0]: t.strip() for t in self.csp.split(";") if t.strip()}
        self.assertEqual(teile["default-src"], "default-src 'none'")
        self.assertEqual(teile["base-uri"], "base-uri 'none'")
        self.assertEqual(teile["form-action"], "form-action 'none'")
        self.assertNotIn("unsafe", self.csp)                            # auch kein 'unsafe-hashes'
        self.assertEqual(teile["style-src"].count("sha256-"), 1)
        self.assertNotIn("script-src", teile)                           # Skripte bleiben über default-src 'none' aus

    def test_meta_csp_steht_vor_dem_stilblock(self):
        """Eine meta-Richtlinie gilt erst ab ihrer Stelle im Dokument; der style-Block muss danach kommen."""
        self.assertLess(self.html.index('http-equiv="Content-Security-Policy"'), self.html.index("<style>"))


if __name__ == "__main__":
    unittest.main()
