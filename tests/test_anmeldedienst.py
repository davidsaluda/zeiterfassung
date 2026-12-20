# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Tests für den Anmeldedienst (anmeldedienst/anmeldedienst.py): Anmeldung, Neu anlegen, Sitzung, Weiterleitung an echte Unterprozesse von app/server.py, Personenliste."""
import contextlib
import email.message
import errno
import glob
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import uuid
import urllib.parse
from unittest import mock

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "anmeldedienst"))
import anmeldedienst  # noqa: E402
import anmelde_weiterleitung  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.testhilfen import freier_anschluss as frei  # noqa: E402

APP = os.path.join(WURZEL, "app", "server.py")
DIENST_PY = os.path.join(WURZEL, "anmeldedienst", "anmeldedienst.py")
TEST_RUNDEN = 1000                                         # schnelle Hashes nur im Test; im Betrieb gilt anmeldedienst.RUNDEN
WARTEN = 30.0                                              # so lange darf ein Unterprozess zum Starten brauchen
GLEICH = {"Sec-Fetch-Site": "same-origin"}
INTERN_TOKEN = "test-token-intern"                       # Testwert: die internen Anschlüsse verlangen immer ein Token (D1)
INTERN_KOPF = {"Authorization": f"Bearer {INTERN_TOKEN}"}
FORMULAR = "application/x-www-form-urlencoded"
ID = r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"         # UUID4
PW = ["Geheim-12345", "Geheim-12345"]


def neu_oeffnen(liste: str) -> None:
    """Öffnet „Neu anlegen“ in der Personenliste ausdrücklich (ab Werk zu, sobald es einen Admin gibt): für Tests, die Personen über /neu anlegen."""
    anmeldedienst.liste_schreiben(liste, {**anmeldedienst.liste_lesen(liste), "neu_anlegen_offen": True})


def passwort(benutzer: str) -> str:
    """Das Passwort einer Test-Person."""
    return f"Passwort-{benutzer}-123"


def umzug_bestand(tmp: str) -> dict:
    """Bestand wie auf der NAS vor dem Umzug: daten/anmeldedienst.json mit ida (übernommen, intern, Admin) und jonas (übernommen),
    ihre Ordner unter alt/ (je eine SQLite-Datenbank und eine Datei in einem Unterordner), sitzungen.json; Ziel neu/, Ablage ablage/personen.
    Dienst-Anschlüsse frei vom System gewählt: Feste ab 8101 belegen parallel laufende Tests, dann meldete der Umzug „läuft noch“.
    -> Pfade und Personen {daten, liste, ziel, ablage, alt, intern, ida, jonas}."""
    daten, alt = os.path.join(tmp, "daten"), os.path.join(tmp, "alt")
    b = {"daten": daten, "liste": os.path.join(daten, anmeldedienst.PERSONEN_DATEI), "ziel": os.path.join(tmp, "neu"),
         "ablage": os.path.join(tmp, "ablage", "personen"), "alt": alt, "intern": frei()}
    for name in ("ida", "jonas"):
        ordner = os.path.join(alt, name)
        os.makedirs(os.path.join(ordner, "profile"))
        with contextlib.closing(sqlite3.connect(os.path.join(ordner, "zeiterfassung.db"))) as con:
            con.execute("CREATE TABLE tag (datum TEXT, ho INTEGER)")
            con.executemany("INSERT INTO tag VALUES (?, ?)", [(f"2031-01-{t:02d}", 360 + len(name)) for t in range(1, 29)])
            con.commit()
        with open(os.path.join(ordner, "profile", "eigen.json"), "w", encoding="utf-8") as f:
            json.dump({"name": name}, f)
    b["ida"] = anmeldedienst.person_anlegen(b["liste"], "ida", os.path.join(alt, "ida"), passwort("ida"), runden=TEST_RUNDEN,
                                             intern=b["intern"], admin=True, port=frei())
    b["jonas"] = anmeldedienst.person_anlegen(b["liste"], "jonas", os.path.join(alt, "jonas"), passwort("jonas"), runden=TEST_RUNDEN,
                                                admin=False, port=frei())
    with open(os.path.join(daten, anmeldedienst.SITZUNGEN_DATEI), "w", encoding="utf-8") as f:
        f.write("{}")
    return b


def baum(wurzel: str) -> dict:
    """Alle Dateien unter wurzel mit Inhalt (relativer Pfad -> Bytes): zeigt, ob sich irgendetwas geändert hat."""
    inhalt = {}
    for ordner, _, namen in os.walk(wurzel):
        for n in namen:
            with open(os.path.join(ordner, n), "rb") as f:
                inhalt[os.path.relpath(os.path.join(ordner, n), wurzel)] = f.read()
    return inhalt


def anfrage_an(port, methode, pfad, koerper=None, kopf=None, sitzung=None):
    """Eine Anfrage an einen Anmeldedienst -> (Status, Kopfzeilen als Liste, Körper). koerper als dict geht als JSON."""
    kopf = dict(kopf or {})
    if isinstance(koerper, dict):
        koerper = json.dumps(koerper).encode()
        kopf.setdefault("Content-Type", "application/json")
    if sitzung:
        kopf["Cookie"] = (kopf.get("Cookie", "") + "; " if kopf.get("Cookie") else "") + f"{anmeldedienst.SITZUNG_COOKIE}={sitzung}"
    v = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        v.request(methode, pfad, body=koerper, headers=kopf)
        r = v.getresponse()
        return r.status, r.getheaders(), r.read()
    finally:
        v.close()


def merker_setzen(pfad: str, kennung: str, **felder) -> None:
    """Setzt Felder einer Person direkt in der Datei, ohne die Regeln (wie ein Befehl in einem anderen Prozess oder eine alte Liste)."""
    daten = anmeldedienst.liste_lesen(pfad)
    next(p for p in daten["personen"] if p["kennung"] == kennung).update(felder)
    anmeldedienst.liste_schreiben(pfad, daten)


def formular(**felder) -> bytes:
    """Formular-Körper wie vom Browser."""
    return urllib.parse.urlencode(felder).encode()


class AnmeldedienstTest(unittest.TestCase):
    """Ein Anmeldedienst mit vier Personen und echten Unterprozessen: anna (Anzeigename, interner Anschluss), ben@example.org (ohne Anzeigename),
    carla (für die Sperre) und dora (Passwort erst beim ersten Anmelden)."""

    @classmethod
    def setUpClass(cls):
        """Personen anlegen, Anmeldedienst starten und warten, bis alle Unterprozesse antworten."""
        cls.tmp = tempfile.mkdtemp()
        cls.liste = os.path.join(cls.tmp, "anmeldedienst", anmeldedienst.PERSONEN_DATEI)
        cls.wurzel = os.path.join(cls.tmp, "personen")
        cls.profile = os.path.join(cls.tmp, "profile-vorlage")
        os.makedirs(cls.profile)
        with open(os.path.join(cls.profile, "eigen.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        cls.intern, cls.ids = frei(), {}
        cls.dora_code, dora_hash = anmeldedienst.einmal_code()
        for benutzer, anzeige, pw in (("anna", "Anna Ä", passwort("anna")), ("ben@example.org", "", passwort("ben@example.org")),
                                      ("carla", "", passwort("carla")), ("dora", "", None)):
            cls.ids[benutzer] = anmeldedienst.person_anlegen(cls.liste, benutzer, os.path.join(cls.tmp, "daten-" + benutzer), pw, anzeige=anzeige,
                                                         port=frei(), runden=TEST_RUNDEN, intern=cls.intern if benutzer == "anna" else None,
                                                         einmal_hash=dora_hash if pw is None else None)["kennung"]
        neu_oeffnen(cls.liste)
        webapp = os.path.join(cls.tmp, "webapp")                # Web-App unter /mobil/: die Unterprozesse erben die Umgebung
        os.makedirs(webapp)
        with open(os.path.join(webapp, "index.html"), "w", encoding="utf-8") as f:
            f.write("<!doctype html><title>mobil</title>")
        cls.alte_webapp = os.environ.get("HO_WEBAPP")
        os.environ["HO_WEBAPP"] = webapp
        cls.pf = anmeldedienst.Anmeldedienst(os.path.dirname(cls.liste), host="127.0.0.1", port=0, hosts="127.0.0.1:{port}", app=APP,
                                     personen_ordner=cls.wurzel, profile=cls.profile, intern_token=INTERN_TOKEN)
        cls.pf.neustart_pause = 0.2
        cls.port = cls.pf.httpd.server_address[1]
        cls.pf.starten()
        threading.Thread(target=cls.pf.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        cls.warten_bis_gesund()

    @classmethod
    def tearDownClass(cls):
        """Anmeldedienst und Unterprozesse beenden, dann den Temp-Ordner löschen (SQLite hält die Dateien sonst unter Windows fest)."""
        cls.pf.beenden()
        if cls.alte_webapp is None:
            os.environ.pop("HO_WEBAPP", None)
        else:
            os.environ["HO_WEBAPP"] = cls.alte_webapp
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def warten_bis_gesund(cls):
        """Wartet, bis /health des Anmeldedienstes 200 meldet."""
        ende = time.monotonic() + WARTEN
        while time.monotonic() < ende:
            if cls.anfrage("GET", "/health")[0] == 200:
                return
            time.sleep(0.2)
        raise AssertionError("Unterprozesse antworten nicht")

    @classmethod
    def anfrage(cls, methode, pfad, koerper=None, kopf=None, sitzung=None):
        """Eine Anfrage an den Anmeldedienst -> (Status, Kopfzeilen als Liste, Körper)."""
        return anfrage_an(cls.port, methode, pfad, koerper, kopf, sitzung)

    @classmethod
    def formular_senden(cls, pfad, **felder):
        """Ein Formular von der eigenen Seite -> (Status, Kopfzeilen, Körper als Text)."""
        status, kopf, text = cls.anfrage("POST", pfad, formular(**felder), {**GLEICH, "Content-Type": FORMULAR})
        return status, kopf, text.decode()

    @staticmethod
    def kekse(kopf) -> dict:
        """Gesetzte Cookies: Name -> ganze Set-Cookie-Zeile."""
        return {w.split("=", 1)[0]: w for n, w in kopf if n.lower() == "set-cookie"}

    @classmethod
    def anmelden(cls, benutzer, pw=None, kopf=None):
        """Meldet per JSON an (Auswahl = ID der Person; unbekannte Namen gehen als ID durch) -> (Status, Sitzungswert oder None, Sitzungs-Cookie, alle Set-Cookie-Zeilen).
        Den Sitzungswert nimmt jede Anfrage über http (anfrage_an schickt ihn als ho_sitzung)."""
        daten = {"kennung": cls.ids.get(benutzer, benutzer), "passwort": pw or passwort(benutzer)}
        status, k, _ = cls.anfrage("POST", "/anmelden", daten, {**GLEICH, **(kopf or {})})
        kekse = cls.kekse(k)
        keks = kekse.get(anmeldedienst.SITZUNG_COOKIE_SICHER) or kekse.get(anmeldedienst.SITZUNG_COOKIE, "")   # unter HTTPS __Host-ho_sitzung
        wert = keks.split(";")[0].split("=", 1)[1] if keks else None
        return status, wert or None, keks, [v for n, v in k if n.lower() == "set-cookie"]

    @classmethod
    def anmelden_https(cls, benutzer):
        """Meldet per JSON an wie über den eingetragenen Proxy mit HTTPS (X-Forwarded-Proto gilt nur von ihm) -> wie anmelden."""
        with mock.patch.object(cls.pf, "proxy", "127.0.0.1"):
            return cls.anmelden(benutzer, kopf={"X-Forwarded-Proto": "https"})

    def test_sofort_sync_warten_durch_den_anmeldedienst(self):
        """Sofort-Sync (16.12.2026): GET /api/stand/warten wartet durch den Anmeldedienst und wacht bei einer Änderung derselben Person auf;
        ohne Sitzung erreicht die Anfrage die App nie; ein Geräte-Schlüssel gilt dort nicht (nur Liste und Sync-Dateien)."""
        _, a, *_ = self.anmelden("anna")
        status, _, text = self.anfrage("GET", "/api/stand/warten", sitzung=a)
        self.assertEqual(status, 200, text)
        stand = json.loads(text)["stand"]
        threading.Timer(0.5, lambda: self.anfrage("PUT", "/api/tag", {"datum": "2031-05-06", "ho": "01:00"}, GLEICH, a)).start()
        beginn = time.monotonic()
        status, _, text = self.anfrage("GET", f"/api/stand/warten?seit={stand}", sitzung=a)
        self.assertEqual(status, 200, text)
        self.assertEqual(set(json.loads(text)), {"stand"})
        self.assertNotEqual(json.loads(text)["stand"], stand)
        self.assertLess(time.monotonic() - beginn, 15)                           # nicht erst nach der Frist (25 s)
        self.assertNotEqual(self.anfrage("GET", f"/api/stand/warten?seit={stand}")[0], 200)
        self.assertIsNone(anmeldedienst.ABLAGE_DATEI.fullmatch("/api/ablage/warten"))

    def test_warten_ueber_der_grenze_sofort_mit_stand(self):
        """Verbindungsgrenze (16.12.2026): Sind alle anmeldedienst.WARTE_GRENZE Warte-Plätze belegt, antwortet die echte App über den Anmeldedienst
        sofort mit 200 und dem aktuellen Stand, statt einen Platz bis zur Frist (25 s) zu halten."""
        _, a, *_ = self.anmelden("anna")
        stand = json.loads(self.anfrage("GET", "/api/stand/warten", sitzung=a)[2])["stand"]
        with mock.patch.object(self.pf.httpd, "warte_plaetze", threading.BoundedSemaphore(1)) as plaetze:
            plaetze.acquire()
            beginn = time.monotonic()
            status, _, text = self.anfrage("GET", f"/api/stand/warten?seit={stand}", sitzung=a)
        self.assertEqual((status, json.loads(text)), (200, {"stand": stand}))
        self.assertLess(time.monotonic() - beginn, 5)                            # nicht erst nach der Frist

    def stumme_weiterleitung(self, pfad):
        """Leitet die Anfrage an pfad zu einem stummen Ersatz-Dienst auf 127.0.0.1 (antwortet nie) -> (Verbindung des Browsers, Event „Dienst sah
        das Ende seiner Verbindung“). Umgeleitet wird nur in der Weiterleitung, nicht die Prüfung /health der Dienste."""
        dienst = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(dienst.close)
        ende = threading.Event()

        def annehmen():
            """Nimmt die weitergeleitete Anfrage an und liest bis zum Ende der Verbindung."""
            v, _ = dienst.accept()
            with v:
                try:
                    while v.recv(4096):
                        pass
                except OSError:
                    pass
            ende.set()
        threading.Thread(target=annehmen, daemon=True).start()
        echt = http.client.HTTPConnection
        client = types.SimpleNamespace(**vars(http.client))
        client.HTTPConnection = lambda host, port, **k: echt(host, dienst.getsockname()[1], **k)
        p = mock.patch.object(anmelde_weiterleitung, "http", types.SimpleNamespace(client=client))
        p.start()
        self.addCleanup(p.stop)
        _, a, *_ = self.anmelden("anna")
        browser = echt("127.0.0.1", self.port, timeout=30)
        self.addCleanup(browser.close)
        browser.request("GET", pfad, headers={"Cookie": f"{anmeldedienst.SITZUNG_COOKIE}={a}"})
        return browser, ende

    def test_sofort_sync_abbruch_schliesst_die_weiterleitung(self):
        """Bricht der Browser die Warte-Anfrage ab, schließt der Anmeldedienst die Verbindung zum Dienst der Person sofort (der gibt dann seinen
        Platz frei); Gegenprobe: solange der Browser verbunden ist, bleibt sie offen."""
        for pfad in ("/api/stand/warten?seit=1", "/api/ablage/warten?seit=0123456789abcdef"):
            with self.subTest(pfad=pfad):
                browser, ende = self.stumme_weiterleitung(pfad)
                self.assertFalse(ende.wait(2.5), "Verbindung zum Dienst endet, obwohl der Browser noch wartet")
                browser.close()
                self.assertTrue(ende.wait(2.0), "Verbindung zum Dienst bleibt nach dem Abbruch offen")

    def test_daten_getrennt(self):
        """Ein Tag bei anna ist bei ben nicht zu sehen; der Schreibzugriff der App geht durch den Anmeldedienst."""
        _, a, *_ = self.anmelden("anna")
        _, b, *_ = self.anmelden("ben@example.org")
        status, _, text = self.anfrage("PUT", "/api/tag", {"datum": "2031-03-04", "ho": "07:30"}, GLEICH, a)
        self.assertEqual(status, 200, text)
        self.assertIn(b"2031-03-04", self.anfrage("GET", "/api/export.json", sitzung=a)[2])
        self.assertNotIn(b"2031-03-04", self.anfrage("GET", "/api/export.json", sitzung=b)[2])

    def test_download(self):
        """Der CSV-Download kommt mit Typ und Dateiname durch."""
        _, a, *_ = self.anmelden("anna")
        status, kopf, text = self.anfrage("GET", "/api/export.csv", sitzung=a)
        kopf = {n.lower(): v for n, v in kopf}
        self.assertEqual(status, 200)
        self.assertTrue(kopf["content-type"].startswith("text/csv"))
        self.assertIn("attachment", kopf.get("content-disposition", ""))
        self.assertTrue(text)

    def test_ohne_sitzung_kein_zugriff(self):
        """Ohne Sitzung: Anmeldeseite, API 401 (Fehler im Format der App), Seiten werden zur Anmeldung umgeleitet."""
        status, kopf, text = self.anfrage("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b'action="/anmelden"', text)
        self.assertIn("Content-Security-Policy", dict(kopf))
        status, _, text = self.anfrage("GET", "/api/version")
        self.assertEqual(status, 401)
        self.assertIn("fehler", json.loads(text))
        self.assertEqual(self.anfrage("PUT", "/api/tag", {"datum": "2031-03-05", "ho": "01:00"}, GLEICH)[0], 401)
        status, kopf, _ = self.anfrage("GET", "/grundlage.js")
        self.assertEqual((status, dict(kopf)["Location"]), (303, "/anmelden"))
        self.assertEqual(self.anfrage("GET", "/api/version", sitzung="erfunden")[0], 401)
        status, kopf, _ = self.anfrage("GET", "/api/ablage")                    # ohne Sitzung und ohne Geräte-Schlüssel kein Sync
        self.assertEqual((status, dict(kopf).get(anmeldedienst.KOPF_DIENST)), (401, anmeldedienst.KOPF_ANMELDUNG))
        self.assertEqual(self.anfrage("PUT", "/api/ablage/abgleich-00000000000000aa.zsich", {"daten": ""}, GLEICH)[0], 401)

    def test_anmeldeseite(self):
        """N14: Feld „Benutzername oder E-Mail“ und Passwort, Weg zum Neu anlegen; keine Auswahl, die verrät, wer ein Konto hat."""
        text = self.anfrage("GET", "/")[2].decode()
        self.assertNotIn('type="radio"', text)
        self.assertIn('autocomplete="current-password"', text)
        self.assertIn('href="/neu"', text)
        self.assertIn('name="benutzer"', text)
        self.assertIn('autocomplete="username"', text)
        self.assertNotIn("Anna Ä", text)
        for kennung in self.ids.values():
            self.assertNotIn(kennung, text)
        eine = anmeldedienst.anmeldeformular([{"kennung": "p00000000", "anzeigename": "Anna"}], "<B>")
        self.assertIn('value="&lt;B&gt;"', eine)
        self.assertNotIn("Anna", eine)

    def test_anmelden_per_formular(self):
        """Formular-Anmeldung leitet auf / um und setzt das Cookie streng; über HTTPS mit Secure."""
        status, kopf, _ = self.formular_senden("/anmelden", kennung=self.ids["anna"], passwort=passwort("anna"))
        self.assertEqual((status, dict(kopf)["Location"]), (303, "/"))
        keks = self.kekse(kopf)[anmeldedienst.SITZUNG_COOKIE]
        for teil in ("HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(teil, keks)
        self.assertNotIn("Secure", keks)
        self.assertIn("Secure", self.anmelden_https("anna")[2])
        wert = keks.split(";")[0].split("=", 1)[1]
        self.assertEqual(self.anfrage("GET", "/api/version", sitzung=wert)[0], 200)

    def test_https_nur_vom_proxy(self):
        """Audit (niedrig): X-Forwarded-Proto gilt nur vom eingetragenen Proxy (ANMELDEDIENST_PROXY); von jeder anderen Gegenstelle kein Secure."""
        self.assertNotIn("Secure", self.anmelden("anna", kopf={"X-Forwarded-Proto": "https"})[2])
        with mock.patch.object(self.pf, "proxy", "127.0.0.2"):
            self.assertNotIn("Secure", self.anmelden("anna", kopf={"X-Forwarded-Proto": "https"})[2])
        self.assertIn("Secure", self.anmelden_https("anna")[2])

    def test_marke_nur_ueber_https(self):
        """Audit (niedrig): Die Marke „bekannter Browser“ gilt lange und ginge ohne TLS im Klartext übers Netz; sie kommt nur über HTTPS, dann mit Secure."""
        self.assertNotIn(anmeldedienst.BEKANNT_COOKIE, [k.split("=", 1)[0] for k in self.anmelden("anna")[3]])
        keks = next(k for k in self.anmelden_https("anna")[3] if k.startswith(anmeldedienst.BEKANNT_COOKIE + "="))
        for teil in ("HttpOnly", "Secure", "SameSite=Strict"):
            self.assertIn(teil, keks)

    def test_marke_laufzeit_begrenzt(self):
        """Audit (niedrig): Die Marke ist ein Inhaber-Token; sie gilt höchstens so lange wie eine Sitzung mit Verlängerung (SITZUNG_HOECHSTENS).
        Eine Marke mit späterem Ablauf (etwa von früher ausgegebenen 365 Tagen) gilt nicht, eine im Rahmen schon."""
        self.assertLessEqual(anmeldedienst.BEKANNT_MARKE_DAUER, anmeldedienst.SITZUNG_HOECHSTENS)
        keks = next(k for k in self.anmelden_https("anna")[3] if k.startswith(anmeldedienst.BEKANNT_COOKIE + "="))
        self.assertIn(f"Max-Age={anmeldedienst.BEKANNT_MARKE_DAUER};", keks)
        person = {"kennung": "p00000001", "hash": "ab" * 32}
        jetzt = int(time.time())
        self.assertTrue(anmeldedienst.bekannt_marke_gueltig(person, anmeldedienst.bekannt_marke(person, jetzt + anmeldedienst.BEKANNT_MARKE_DAUER - 60)))
        self.assertFalse(anmeldedienst.bekannt_marke_gueltig(person, anmeldedienst.bekannt_marke(person, jetzt + anmeldedienst.BEKANNT_MARKE_DAUER + 60)))

    def test_falsches_passwort(self):
        """Falsches Passwort und unbekannte ID: gleiche Antwort, keine Sitzung; der eingegebene Name bleibt im Formular stehen."""
        s1, w1, *_ = self.anmelden("ben@example.org", "falsch-falsch")
        s2, w2, *_ = self.anmelden("niemand", "falsch-falsch")
        self.assertEqual((s1, w1), (401, None))
        self.assertEqual((s2, w2), (401, None))
        self.assertEqual(self.anfrage("POST", "/anmelden", {"kennung": self.ids["ben@example.org"], "passwort": "x"}, GLEICH)[2],
                         self.anfrage("POST", "/anmelden", {"kennung": "p00000000", "passwort": "x"}, GLEICH)[2])
        status, _, text = self.formular_senden("/anmelden", benutzer="Ben@example.org", passwort="falsch")
        self.assertEqual(status, 401)
        self.assertIn('value="Ben@example.org"', text)
        self.assertNotIn('value="falsch"', text)

    def test_sperre_nach_fehlversuchen(self):
        """Nach zu vielen Fehlversuchen ist die Person gesperrt, auch für das richtige Passwort."""
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.anmelden("carla", "falsch-falsch")[0], 401)
        status, wert, *_ = self.anmelden("carla")
        self.assertEqual((status, wert), (429, None))

    def test_sperre_waechst(self):
        """Die Sperrzeit wächst mit jedem weiteren Fehlversuch und endet nach Ablauf."""
        s, jetzt = anmeldedienst.Sperre(), [1000.0]
        s.uhr = lambda: jetzt[0]
        for _ in range(s.GRENZE):
            s.fehlversuch("x")
        erste = s.gesperrt_bis("x") - jetzt[0]
        self.assertGreater(erste, 0)
        jetzt[0] += erste
        self.assertFalse(s.gesperrt("x"))
        s.fehlversuch("x")
        self.assertGreater(s.gesperrt_bis("x") - jetzt[0], erste)
        s.erfolg("x")
        self.assertFalse(s.gesperrt("x"))

    def test_fremde_herkunft_beim_anmelden(self):
        """Anmelden nur von der eigenen Seite."""
        daten = {"kennung": self.ids["anna"], "passwort": passwort("anna")}
        self.assertEqual(self.anfrage("POST", "/anmelden", daten, {"Origin": "http://boese.example"})[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmelden", daten, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmelden", daten, {"Origin": "null"})[0], 403)

    def test_fremder_host(self):
        """Ein fremder Name im Host-Kopf (DNS-Rebinding) kommt nicht durch, auch nicht zur Anmeldeseite."""
        self.assertEqual(self.anfrage("GET", "/", kopf={"Host": "boese.example"})[0], 421)

    def test_herkunftspruefung_der_app_greift_weiter(self):
        """Mit Sitzung, aber von fremder Seite: Die App selbst lehnt den Schreibzugriff ab."""
        _, a, *_ = self.anmelden("anna")
        status = self.anfrage("PUT", "/api/tag", {"datum": "2031-03-06", "ho": "01:00"}, {"Origin": "http://boese.example"}, a)[0]
        self.assertEqual(status, 403)
        status = self.anfrage("PUT", "/api/tag", {"datum": "2031-03-06", "ho": "01:00"}, {"Origin": f"http://127.0.0.1:{self.port}"}, a)[0]
        self.assertEqual(status, 200)

    def test_abmelden(self):
        """Abmelden beendet die Sitzung; die Abmeldeseite hat einen Knopf."""
        _, a, *_ = self.anmelden("anna")
        status, _, text = self.anfrage("GET", "/abmelden", sitzung=a)
        self.assertEqual(status, 200)
        self.assertIn(b'action="/abmelden"', text)
        status, kopf, _ = self.anfrage("POST", "/abmelden", b"", {**GLEICH, "Content-Type": FORMULAR}, a)
        self.assertEqual(status, 303)
        self.assertIn("Max-Age=0", self.kekse(kopf)[anmeldedienst.SITZUNG_COOKIE])
        self.assertEqual(self.anfrage("GET", "/api/version", sitzung=a)[0], 401)

    def test_abmelden_gemeinsamer_rechner(self):
        """Audit (niedrig): Abmelden mit „Gemeinsamer Rechner“ löscht auch die Marke „bekannter Browser“ (Max-Age=0); ohne das Häkchen bleibt sie,
        damit der eigene Browser bei einer Sperre über alle Adressen weiter hereinkommt."""
        _, a, *_ = self.anmelden_https("anna")
        text = self.anfrage("GET", "/abmelden", sitzung=a)[2].decode()
        self.assertIn(f'type="checkbox" name="{anmeldedienst.GEMEINSAM_FELD}"', text)
        self.assertIn("Angemeldet als Anna Ä.", text)
        kopf = self.anfrage("POST", "/abmelden", b"", {**GLEICH, "Content-Type": FORMULAR}, a)[1]
        self.assertNotIn(anmeldedienst.BEKANNT_COOKIE, self.kekse(kopf))
        self.assertNotIn("clear-site-data", [n.lower() for n, _ in kopf])          # ohne Häkchen bleiben die gemerkten Seiten der App
        _, a, *_ = self.anmelden_https("anna")
        kopf = self.anfrage("POST", "/abmelden", formular(**{anmeldedienst.GEMEINSAM_FELD: "1"}), {**GLEICH, "Content-Type": FORMULAR}, a)[1]
        self.assertIn("Max-Age=0", self.kekse(kopf)[anmeldedienst.BEKANNT_COOKIE])
        self.assertIn("Max-Age=0", self.kekse(kopf)[anmeldedienst.SITZUNG_COOKIE])
        self.assertEqual(dict(kopf).get("Clear-Site-Data"), '"storage"')           # Prüfung 21.11.2026: auch die gemerkten Seiten im localStorage löschen

    def test_cookie_nicht_beim_unterprozess(self):
        """Die Cookies des Anmeldedienstes bleiben bei ihm, andere Cookies (Demo, Akzent) und Host gehen weiter; hop-by-hop fällt weg."""
        kopf = anmeldedienst.kopf_weitergeben([("Host", "x.example"), ("Cookie", f"{anmeldedienst.SITZUNG_COOKIE}=geheim; ho_demo=1"),
                                           ("Connection", "close, X-Weg"), ("X-Weg", "1"), ("Content-Length", "5"), ("Origin", "http://x.example")])
        self.assertEqual(dict(kopf), {"Host": "x.example", "Cookie": "ho_demo=1", "Origin": "http://x.example"})
        self.assertNotIn("Cookie", dict(anmeldedienst.kopf_weitergeben([("Cookie", f"{anmeldedienst.SITZUNG_COOKIE}=geheim")])))
        self.assertEqual(dict(anmeldedienst.kopf_weitergeben([("Cookie", f"{anmeldedienst.PERSON_COOKIE}=p00000000; ho_demo=1")])), {"Cookie": "ho_demo=1"})
        # Update-Hinweis nur für Admins (06.12.2026): den Admin-Kopf setzt nur der Anmeldedienst, aus dem Browser fällt er weg
        self.assertEqual(anmeldedienst.kopf_weitergeben([("X-Zeiterfassung-Admin", "1"), ("x-zeiterfassung-admin", "1"), ("Host", "x.example")]), [("Host", "x.example")])
        self.assertEqual(anmeldedienst.umgebung({"ordner": "d", "port": 1}, "", 2)["HO_ANMELDEDIENST"], "1")
        _, b, *_ = self.anmelden("ben@example.org")
        echt = json.loads(self.anfrage("GET", "/api/export.json", sitzung=b)[2])
        demo = json.loads(self.anfrage("GET", "/api/export.json", {}, {"Cookie": "ho_demo=1"}, b)[2])
        self.assertNotEqual(echt, demo)

    def test_mobil_und_ablage(self):
        """Die Web-App unter /mobil/ und ihre Ablage gehen nach der Anmeldung, ohne Sitzung nicht."""
        self.assertEqual(self.anfrage("GET", "/mobil/")[0], 303)
        _, a, *_ = self.anmelden("anna")
        status, kopf, _ = self.anfrage("GET", "/mobil", sitzung=a)
        self.assertEqual((status, dict(kopf)["Location"]), (301, "/mobil/"))
        status, _, text = self.anfrage("GET", "/mobil/", sitzung=a)
        self.assertEqual((status, b"mobil" in text), (200, True))
        self.assertEqual(self.anfrage("GET", "/api/ablage", sitzung=a)[0], 200)

    def test_personen_cookie(self):
        """Anmelden setzt ho_person=<ID> (für die App lesbar, streng), Abmelden löscht es."""
        status, kopf, _ = self.formular_senden("/anmelden", kennung=self.ids["anna"], passwort=passwort("anna"))
        person = self.kekse(kopf)[anmeldedienst.PERSON_COOKIE]
        self.assertTrue(person.startswith(f"{anmeldedienst.PERSON_COOKIE}={self.ids['anna']};"))
        self.assertNotIn("HttpOnly", person)
        for teil in ("SameSite=Strict", "Path=/", f"Max-Age={anmeldedienst.SITZUNG_DAUER}"):
            self.assertIn(teil, person)
        self.assertIn("Secure", [k for k in self.anmelden_https("anna")[3] if k.startswith(anmeldedienst.PERSON_COOKIE)][0])
        wert = self.kekse(kopf)[anmeldedienst.SITZUNG_COOKIE].split(";")[0].split("=", 1)[1]
        kopf = self.anfrage("POST", "/abmelden", {}, GLEICH, wert)[1]
        self.assertIn("Max-Age=0", self.kekse(kopf)[anmeldedienst.PERSON_COOKIE])

    def test_kopf_mit_person(self):
        """Weitergeleitete Antworten mit Sitzung nennen den Anzeigenamen (URL-codiert); ohne Anzeigenamen ist es der ganze Benutzername."""
        _, a, *_ = self.anmelden("anna")
        self.assertEqual(dict(self.anfrage("GET", "/api/version", sitzung=a)[1])[anmeldedienst.PERSON_KOPF], urllib.parse.quote("Anna Ä"))
        _, b, *_ = self.anmelden("ben@example.org")
        self.assertEqual(dict(self.anfrage("GET", "/", sitzung=b)[1])[anmeldedienst.PERSON_KOPF], urllib.parse.quote("ben@example.org"))
        self.assertNotIn(anmeldedienst.PERSON_KOPF, dict(self.anfrage("GET", "/")[1]))

    def test_abmelden_per_fetch(self):
        """POST /abmelden mit JSON von der eigenen Seite antwortet 200 {"ok": true}; von fremder Seite 403."""
        _, a, *_ = self.anmelden("anna")
        self.assertEqual(self.anfrage("POST", "/abmelden", {}, {"Origin": "http://boese.example"}, a)[0], 403)
        status, kopf, text = self.anfrage("POST", "/abmelden", {}, GLEICH, a)
        self.assertEqual((status, json.loads(text)), (200, {"ok": True}))
        self.assertIn("Max-Age=0", self.kekse(kopf)[anmeldedienst.SITZUNG_COOKIE])
        self.assertEqual(self.anfrage("GET", "/api/version", sitzung=a)[0], 401)

    def test_name_aendern(self):
        """POST /anmeldedienst/name ändert den eigenen Anzeigenamen sofort; falsche Namen 400, fremde Herkunft 403, ohne Sitzung 401, ohne JSON 415."""
        _, c, *_ = self.anmelden("ben@example.org")
        weg = "/anmeldedienst/name"
        self.assertEqual(self.anfrage("POST", weg, {"name": "Neu"}, GLEICH)[0], 401)
        self.assertEqual(self.anfrage("POST", weg, {"name": "Neu"}, {"Origin": "http://boese.example"}, c)[0], 403)
        self.assertEqual(self.anfrage("POST", weg, b"name=Neu", {**GLEICH, "Content-Type": FORMULAR}, c)[0], 415)
        for falsch in ("", "  ", "x" * (anmeldedienst.ANZEIGENAME_MAX + 1), "Ben\nB", "Ben\x00", "Ben\u200b", "<b>", "Ben & B", 'Ben "B"', "Ben's", 5, None):
            status, _, text = self.anfrage("POST", weg, {"name": falsch}, GLEICH, c)
            self.assertEqual(status, 400, falsch)
            self.assertTrue(json.loads(text)["fehler"])
        status, _, text = self.anfrage("POST", weg, {"name": "ANNA ä"}, GLEICH, c)          # in der Auswahl nie zweimal derselbe Name
        self.assertEqual(status, 400)
        self.assertIn("gibt es schon", json.loads(text)["fehler"])
        self.assertEqual(self.anfrage("POST", weg, {"name": "BEN@example.org"}, GLEICH, c)[0], 200)   # der eigene Name in anderer Schreibung geht
        try:
            status, _, text = self.anfrage("POST", weg, {"name": " Benjamin Ü "}, GLEICH, c)
            self.assertEqual((status, json.loads(text)), (200, {"ok": True, "name": "Benjamin Ü"}))
            self.assertEqual(dict(self.anfrage("GET", "/api/version", sitzung=c)[1])[anmeldedienst.PERSON_KOPF], urllib.parse.quote("Benjamin Ü"))
            self.assertEqual(self.anfrage("GET", weg, sitzung=c)[0], 404)                   # nie an den Dienst: nur POST kennt der Anmeldedienst
            lang = "b" * 60 + "@example.org"                                             # 72 Zeichen mit @ und Punkt sind erlaubt
            self.assertEqual(self.anfrage("POST", weg, {"name": lang}, GLEICH, c)[0], 200)
        finally:
            self.anfrage("POST", weg, {"name": "ben@example.org"}, GLEICH, c)

    def test_erster_login_setzt_passwort(self):
        """Ohne Passwort angelegt: ohne Einmal-Code wie ein falsches Passwort (401); mit dem Code im Feld „Passwort“ erst „Passwort festlegen“
        (zweimal, mindestens 8 Zeichen), danach normal."""
        dora = self.ids["dora"]
        status, wert, *_ = self.anmelden("dora", "irgendwas-123")
        self.assertEqual((status, wert), (401, None))
        status, kopf, text = self.formular_senden("/anmelden", kennung=dora, passwort=self.dora_code)
        self.assertEqual(status, 200)
        self.assertNotIn(anmeldedienst.SITZUNG_COOKIE, self.kekse(kopf))
        self.assertIn("Passwort festlegen", text)
        self.assertIn('autocomplete="new-password"', text)
        self.assertIn('name="passwort2"', text)
        self.assertIn(f'name="benutzer" value="{dora}"', text)
        for eins, zwei in (("Neu-Geheim-12", "Neu-Geheim-22"), ("kurz", "kurz")):
            status, kopf, text = self.formular_senden("/anmelden", kennung=dora, passwort=eins, passwort2=zwei, code=self.dora_code)
            self.assertEqual(status, 400)
            self.assertNotIn(anmeldedienst.SITZUNG_COOKIE, self.kekse(kopf))
            self.assertIn('role="alert"', text)
        self.assertTrue(next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "dora").get("passwort_offen"))
        status, kopf, _ = self.formular_senden("/anmelden", kennung=dora, passwort="Neu-Geheim-12", passwort2="Neu-Geheim-12", code=self.dora_code)
        self.assertEqual(status, 303)
        self.assertIn(anmeldedienst.SITZUNG_COOKIE, self.kekse(kopf))
        dora = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "dora")
        self.assertNotIn("passwort_offen", dora)
        self.assertEqual(self.anmelden("dora", "Neu-Geheim-12")[0], 200)
        status, _, _ = self.formular_senden("/anmelden", kennung=dora, passwort="Andres-Pw-123", passwort2="Andres-Pw-123")
        self.assertEqual(status, 401)                                                        # einmal festgelegt, nie wieder ohne das alte

    def test_neu_anlegen(self):
        """Neu anlegen auf der Seite: Prüfungen mit deutschen Meldungen (Eingaben bleiben), dann Dienst sofort, direkt angemeldet, Ordner unter der Wurzel."""
        status, _, text = self.anfrage("GET", "/neu")
        text = text.decode()
        self.assertEqual(status, 200)
        for teil in ('action="/neu"', 'name="benutzer"', 'name="anzeige"', 'name="passwort2"', 'autocomplete="new-password"'):
            self.assertIn(teil, text)
        felder = {"benutzer": "eva@example.org", "anzeige": "", "passwort": "Eva-Geheim-12", "passwort2": "Eva-Geheim-12"}
        self.assertEqual(self.anfrage("POST", "/neu", formular(**felder), {"Origin": "http://boese.example", "Content-Type": FORMULAR})[0], 403)
        for falsch, meldung in (({"passwort": "kurz", "passwort2": "kurz"}, "Mindestens 12 Zeichen"), ({"passwort2": "Eva-Geheim-22"}, "verschieden"),
                                ({"benutzer": "e!"}, "Benutzername"), ({"benutzer": "ANNA"}, anmeldedienst.TEXT_BENUTZER_NICHT_FREI), ({"anzeige": "<E>"}, "Zeichen"),
                                ({"anzeige": "anna ä"}, "Anzeigenamen gibt es schon"), ({"anzeige": "BEN@example.org"}, "Anzeigenamen gibt es schon")):
            status, _, text = self.formular_senden("/neu", **{**felder, **falsch, "anzeige": falsch.get("anzeige", "Eva E")})
            self.assertEqual(status, 400, falsch)
            self.assertIn(meldung, text)
            self.assertIn(f'value="{falsch.get("benutzer", "eva@example.org")}"', text)
            self.assertNotIn("Eva-Geheim", text)                                             # Passwörter bleiben nie stehen
        with mock.patch.object(anmeldedienst.anmelde_personen, "MAX_PERSONEN", len(anmeldedienst.personen_lesen(self.liste))):
            status, _, text = self.formular_senden("/neu", **felder)
            self.assertEqual(status, 400)
            self.assertIn(str(len(anmeldedienst.personen_lesen(self.liste))), text)
        alte_sperre = self.pf.sperre_anlage
        self.pf.sperre_anlage = anmeldedienst.Sperre(1, anmeldedienst.ANLAGE_BASIS, anmeldedienst.ANLAGE_HOECHSTENS)
        try:
            status, kopf, _ = self.formular_senden("/neu", **felder)
            self.assertEqual((status, dict(kopf)["Location"]), (303, "/"))
            wert = self.kekse(kopf)[anmeldedienst.SITZUNG_COOKIE].split(";")[0].split("=", 1)[1]
            eva = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "eva@example.org")
            self.assertRegex(eva["kennung"], "^" + ID + "$")
            self.assertTrue(self.kekse(kopf)[anmeldedienst.PERSON_COOKIE].startswith(f"{anmeldedienst.PERSON_COOKIE}={eva['kennung']};"))
            self.assertEqual(eva["anzeigename"], "eva@example.org")
            self.assertEqual(os.path.dirname(os.path.abspath(eva["ordner"])), os.path.abspath(self.wurzel))
            self.assertTrue(os.path.isfile(os.path.join(eva["ordner"], "profile", "eigen.json")))
            status, _, text = self.anfrage("PUT", "/api/tag", {"datum": "2031-04-01", "ho": "03:00"}, GLEICH, wert)
            self.assertEqual(status, 200, text)
            self.assertIn(b"2031-04-01", self.anfrage("GET", "/api/export.json", sitzung=wert)[2])
            _, a, *_ = self.anmelden("anna")
            self.assertNotIn(b"2031-04-01", self.anfrage("GET", "/api/export.json", sitzung=a)[2])
            self.assertEqual(self.anfrage("GET", "/health")[0], 200)
            status, _, text = self.formular_senden("/neu", **{**felder, "benutzer": "fred"})
            self.assertEqual(status, 429)                                                    # Ratenbegrenzung je Adresse
            self.assertIn('value="fred"', text)
        finally:
            self.pf.sperre_anlage = alte_sperre

    def test_interner_anschluss(self):
        """Der interne Anschluss lauscht nur auf 127.0.0.1 und reicht ohne Anmeldung nur INTERN_WEGE an den Dienst der Person durch."""
        self.assertEqual(self.pf.intern[self.ids["anna"]].server_address, ("127.0.0.1", self.intern))
        self.assertNotIn(self.ids["ben@example.org"], self.pf.intern)
        _, a, *_ = self.anmelden("anna")
        self.anfrage("PUT", "/api/tag", {"datum": "2031-03-08", "ho": "02:00"}, GLEICH, a)
        v = http.client.HTTPConnection("127.0.0.1", self.intern, timeout=60)
        try:
            v.request("GET", "/api/export.json", headers=INTERN_KOPF)
            r = v.getresponse()
            # 404 statt 200 seit 19.11.2026 (Entscheidung der Leitung): ohne Anmeldung nie Exporte oder Datenbank, nur /health, /api/heute, /api/version
            self.assertEqual(r.status, 404)
            self.assertNotIn(b"2031-03-08", r.read())
            v.request("GET", "/api/heute", headers=INTERN_KOPF)
            self.assertEqual(v.getresponse().status, 200)        # erlaubter Weg kommt durch (Home Assistant hängt daran)
        finally:
            v.close()
        v = http.client.HTTPConnection("127.0.0.1", self.intern, timeout=60)
        try:
            v.request("GET", "/api/version", headers={"Host": "boese.example", **INTERN_KOPF})
            self.assertEqual(v.getresponse().status, 421)        # die Host-Prüfung der App greift auch hier (DNS-Rebinding)
        finally:
            v.close()

    def test_zu_grosser_koerper(self):
        """Über 8 MB lehnt schon der Anmeldedienst ab; Transfer-Encoding auch."""
        _, a, *_ = self.anmelden("anna")
        for kopf, erwartet in ((("Content-Length", str(anmeldedienst.MAX_BODY + 1)),), 413), ((("Transfer-Encoding", "chunked"),), 400):
            v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
            v.putrequest("PUT", "/api/tag")
            for n, w in (("Content-Type", "application/json"), ("Cookie", f"{anmeldedienst.SITZUNG_COOKIE}={a}"), *kopf):
                v.putheader(n, w)
            v.endheaders()
            self.assertEqual(v.getresponse().status, erwartet)
            v.close()

    def test_personendatei_ohne_klartext(self):
        """Die Personenliste enthält nur Hash und Salz, kein Passwort; ohne Passwort angelegt steht nur der Merker darin."""
        with open(self.liste, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn(passwort("anna"), text)
        personen = {p["benutzer"]: p for p in json.loads(text)["personen"]}
        self.assertEqual(set(personen["carla"]), {"kennung", "benutzer", "anzeigename", "ordner", "port", "salz", "hash", "runden"})
        self.assertEqual(personen["anna"]["intern"], self.intern)

    def test_neustart_nach_absturz(self):
        """Ein abgestürzter Unterprozess startet von selbst neu."""
        kennung = self.ids["ben@example.org"]
        alt = self.pf.prozesse[kennung]
        alt.kill()
        alt.wait()
        ende = time.monotonic() + WARTEN
        while time.monotonic() < ende and (self.pf.prozesse[kennung] is alt or self.anfrage("GET", "/health")[0] != 200):
            time.sleep(0.2)
        self.assertIsNot(self.pf.prozesse[kennung], alt)
        self.assertEqual(self.anfrage("GET", "/health")[0], 200)


DUMMY_APP = '''"""Kleiner Ersatz für app/server.py in Tests: antwortet auf alles mit Datenordner und Methode."""
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def antwort(self):
        laenge = len(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        d = json.dumps({"ok": True, "daten": os.environ["HO_DATEN"], "methode": self.command, "laenge": laenge,
                        "authorization": self.headers.get("Authorization"), "cookie": self.headers.get("Cookie"),
                        "admin": self.headers.get("X-Zeiterfassung-Admin"), "anmeldedienst": os.environ.get("HO_ANMELDEDIENST")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(d)

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = antwort


class Dienst(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"                  # wie app/server.py: unter Windows teilten sich sonst zwei Dienste einen Anschluss


dienst = Dienst(("127.0.0.1", int(os.environ["PORT"])), H)
print(f"Zeiterfassung-App läuft auf Port {os.environ['PORT']}", flush=True)   # wie app/server.py nach dem Binden
dienst.serve_forever()
'''

STUMMER_DIENST = '''"""Ersatz-Dienst, der seinen Anschluss belegt und auf jedes GET „fremd“ antwortet, aber nie die Startzeile schreibt."""
import os
from http.server import BaseHTTPRequestHandler, HTTPServer


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "5")
        self.end_headers()
        self.wfile.write(b"fremd")


HTTPServer(("127.0.0.1", int(os.environ["PORT"])), H).serve_forever()
'''

ENDET_SOFORT = '''"""Ersatz-Dienst, der endet, bevor er seinen Anschluss bindet (wie einer, der ihn an einen anderen Prozess verlor)."""
import sys

sys.exit(1)
'''

BINDET_NIE = '''"""Ersatz-Dienst, der läuft, aber nie einen Anschluss bindet."""
import time

time.sleep(600)
'''


def warten_bis_offen(port: int) -> None:
    """Wartet höchstens WARTEN, bis auf 127.0.0.1:port jemand Verbindungen annimmt."""
    ende = time.monotonic() + WARTEN
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return
        except OSError:
            if time.monotonic() > ende:
                raise
            time.sleep(0.1)


class KleinBasis(unittest.TestCase):
    """Je Test ein frischer Anmeldedienst mit kleinen Ersatz-Diensten (schnell, eigene Sperren); nur die Hilfen, ohne eigene Tests."""

    def setUp(self):
        """Leerer Ordner, Ersatz-Dienst als Datei."""
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.liste = os.path.join(self.tmp, "pf", anmeldedienst.PERSONEN_DATEI)
        self.app = os.path.join(self.tmp, "ersatz.py")
        with open(self.app, "w", encoding="utf-8") as f:
            f.write(DUMMY_APP)
        self.pf, self.ids = None, {}
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_sitzungen, "ATTRAPPE", {**anmeldedienst.ATTRAPPE, "runden": TEST_RUNDEN}))   # wie die Personen; volle Runden prüft test_sicherheit_anmeldedienst.AttrappeTest

    def anlegen(self, benutzer, **angaben) -> str:
        """Legt eine Person mit Testpasswort (passwort=None: beim ersten Anmelden) an -> ihre ID."""
        angaben = {"passwort": passwort(benutzer), "port": frei(), "runden": TEST_RUNDEN, **angaben}
        pw = angaben.pop("passwort")
        self.ids[benutzer] = anmeldedienst.person_anlegen(self.liste, benutzer, os.path.join(self.tmp, "daten-" + benutzer), pw, **angaben)["kennung"]
        return self.ids[benutzer]

    def anmeldedienst_starten(self, *personen, neu_offen=True, **pf_angaben):
        """Legt Personen an (benutzer oder (benutzer, angaben)) und startet den Anmeldedienst, ohne auf die Dienste zu warten.
        neu_offen: „Neu anlegen“ ausdrücklich öffnen (ab Werk zu, sobald es einen Admin gibt); False lässt den Schalter ungesetzt."""
        for eintrag in personen:
            benutzer, angaben = eintrag if isinstance(eintrag, tuple) else (eintrag, {})
            self.anlegen(benutzer, **angaben)
        if personen and neu_offen:
            neu_oeffnen(self.liste)
        # host 127.0.0.1 wie die Anfragen: auf 0.0.0.0 bekäme unter Windows ein anderer Prozess mit 127.0.0.1 und demselben Port die Anfragen
        self.pf = anmeldedienst.Anmeldedienst(os.path.dirname(self.liste), host="127.0.0.1", port=0, hosts="", app=self.app,
                                      personen_ordner=os.path.join(self.tmp, "personen"), **pf_angaben)
        self.pf.neustart_pause = 0.2
        self.port = self.pf.httpd.server_address[1]
        threading.Thread(target=self.pf.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()   # vor dem Aufräumen: beenden() wartet auf diese Schleife
        self.addCleanup(self.pf.beenden)                    # nicht tearDown: läuft auch, wenn setUp nach dem Start scheitert oder ein Test zweimal startet
        self.pf.starten()

    def starten(self, *personen, **pf_angaben):
        """Wie anmeldedienst_starten, dann warten, bis alle Dienste antworten."""
        self.anmeldedienst_starten(*personen, **pf_angaben)
        ende = time.monotonic() + WARTEN
        while self.anfrage("GET", "/health")[0] != 200:
            self.assertLess(time.monotonic(), ende, "Dienste antworten nicht")
            time.sleep(0.1)

    def anfrage(self, *args, **kw):
        """Eine Anfrage an diesen Anmeldedienst."""
        return anfrage_an(self.port, *args, **kw)

    def fremd_starten(self, port: int = 0) -> int:
        """Ein fremder Dienst auf 127.0.0.1:port (0: frei), der auf jedes GET mit 200 „fremd“ antwortet, bis der Test endet -> sein Anschluss."""
        fremd = anmeldedienst.ThreadingHTTPServer(("127.0.0.1", port), type("F", (anmeldedienst.BaseHTTPRequestHandler,), {
            "do_GET": lambda h: (h.send_response(200), h.send_header("Content-Length", "5"), h.end_headers(), h.wfile.write(b"fremd")),
            "log_message": lambda *a: None}))
        threading.Thread(target=fremd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(fremd.server_close)
        self.addCleanup(fremd.shutdown)
        return fremd.server_address[1]

    @staticmethod
    def sitzung_aus(kopf):
        """Der Wert des gesetzten Sitzungs-Cookies oder None."""
        keks = AnmeldedienstTest.kekse(kopf).get(anmeldedienst.SITZUNG_COOKIE, "")
        return (keks.split(";")[0].split("=", 1)[1] or None) if keks else None

    def anmelden(self, benutzer, pw=None):
        """Meldet per JSON mit dem Benutzernamen an (N14: wie das Formular) -> Sitzungswert (None ohne Erfolg)."""
        _, kopf, _ = self.anfrage("POST", "/anmelden", {"benutzer": benutzer, "passwort": pw or passwort(benutzer)}, GLEICH)
        return self.sitzung_aus(kopf)

    def parallel(self, anzahl, aufgabe):
        """Führt aufgabe(i) anzahl-mal gleichzeitig aus -> Liste der Ergebnisse."""
        ergebnisse = [None] * anzahl

        def lauf(i):
            """Führt aufgabe(i) aus und legt das Ergebnis an Stelle i ab."""
            ergebnisse[i] = aufgabe(i)
        faeden = [threading.Thread(target=lauf, args=(i,)) for i in range(anzahl)]
        for t in faeden:
            t.start()
        for t in faeden:
            t.join(60)
        return ergebnisse


class ErsatzDiensteEnden(unittest.TestCase):
    """Testleck 15.12.2026: Nach dem Lauf von KleinBasis-Tests lebt kein Ersatz-Dienst (ersatz.py) mehr, auch wenn setUp nach dem Start
    scheitert (tearDown entfällt dann) oder ein Test den Anmeldedienst zweimal startet."""

    def test_kein_ersatz_dienst_bleibt(self):
        """Startet die Fälle in einer eigenen Testklasse, merkt sich jeden Unterprozess und prüft danach, dass alle beendet sind."""
        kinder, echt = [], anmeldedienst.anmelde_betrieb.subprocess.Popen

        def merken(*args, **kw):
            """Popen wie immer, den Prozess für die Prüfung merken."""
            p = echt(*args, **kw)
            kinder.append(p)
            return p

        def aufraeumen():
            """Was der Prüfling übrig ließ, hart beenden (sonst leckt schon der rote Lauf)."""
            for p in kinder:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        self.addCleanup(aufraeumen)

        class StartDannFehler(KleinBasis):
            """setUp startet den Anmeldedienst und scheitert danach."""

            def setUp(self):
                """Wie KleinBasis, dann Start und Fehler."""
                super().setUp()
                self.starten("anna")
                raise RuntimeError("setUp scheitert nach dem Start")

            def test_nie(self):
                """Läuft nie, setUp scheitert vorher."""

        class ZweimalGestartet(KleinBasis):
            """Ein Test startet zweimal, ohne den ersten Anmeldedienst selbst zu beenden."""

            def test_zweimal(self):
                """Zwei Anmeldedienste nacheinander."""
                self.starten("anna")
                self.starten()

        with mock.patch.object(anmeldedienst.anmelde_betrieb.subprocess, "Popen", merken):
            suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(k) for k in (StartDannFehler, ZweimalGestartet))
            suite.run(unittest.TestResult())
        self.assertGreaterEqual(len(kinder), 2)
        self.assertEqual([p.args for p in kinder if p.poll() is None], [])


class KleinTest(KleinBasis):
    """Sperre nach Fehlversuchen, Anschlüsse, Grenzen."""

    def test_sperre_bei_gleichzeitigen_versuchen(self):
        """H2: Viele gleichzeitige Versuche für eine Person prüfen höchstens GRENZE (+ die gerade laufenden) Passwörter, der Rest ist gesperrt."""
        self.starten("anna")
        geprueft, echt = [], anmeldedienst.passwort_pruefen

        def langsam(person, pw):
            """Echte Passwortprüfung, aber 0,2 s langsamer; zählt die Aufrufe mit."""
            geprueft.append(1)
            time.sleep(0.2)
            return echt(person, pw)
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "passwort_pruefen", langsam):
            stati = self.parallel(20, lambda i: self.anfrage("POST", "/anmelden", {"kennung": self.ids["anna"], "passwort": f"falsch-{i}"}, GLEICH)[0])
        self.assertLessEqual(len(geprueft), anmeldedienst.Sperre.GRENZE + anmeldedienst.GLEICHZEITIG_RECHNEN - 1)
        self.assertEqual(set(stati), {401, 429})

    def test_anlage_grenze_bei_gleichzeitigen_anfragen(self):
        """M3: 20 gleichzeitige „Neu anlegen“ von einer Adresse legen höchstens ANLAGE_GRENZE Personen an."""
        self.starten("anna")
        angelegt = []

        def neu(benutzer, anzeige, pw, mail=""):
            """Ersatz für das Anlegen einer Person: merkt den Benutzer, wartet kurz und liefert einen erfundenen Eintrag."""
            angelegt.append(benutzer)
            time.sleep(0.1)
            return {"kennung": f"p{len(angelegt):08x}", "salz": "s", "anzeigename": benutzer, "benutzer": benutzer}
        with mock.patch.object(self.pf, "person_neu", neu), mock.patch.object(self.pf, "bereit", lambda p: None):
            self.parallel(20, lambda i: self.anfrage("POST", "/neu", {"benutzer": f"neu-{i}", "passwort": "Geheim-12345", "passwort2": "Geheim-12345"}, GLEICH))
        self.assertLessEqual(len(angelegt), anmeldedienst.ANLAGE_GRENZE)

    def test_neue_person_nie_auf_dem_anschluss_eines_laufenden_dienstes(self):
        """H3: Per Befehl gelöscht, Dienst läuft noch bis zum Neustart: eine neue Person bekommt nicht dessen Anschluss und sieht nie dessen Daten."""
        self.starten(("anna", {"port": anmeldedienst.ERSTER_PORT}))
        laufend = anmeldedienst.personen_lesen(self.liste)[0]["port"]          # ein anderer Prozess kann ERSTER_PORT schon belegen
        anmeldedienst.person_loeschen(self.liste, self.ids["anna"])
        status, kopf, _ = self.anfrage("POST", "/neu", {"benutzer": "eva", "passwort": "Geheim-12345", "passwort2": "Geheim-12345"}, GLEICH)
        self.assertEqual(status, 200)
        eva = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "eva")
        self.assertNotEqual(eva["port"], laufend)
        self.assertEqual(json.loads(self.anfrage("GET", "/api/x", sitzung=self.sitzung_aus(kopf))[2])["daten"], eva["ordner"])

    def test_nur_an_den_eigenen_dienst(self):
        """H3: Läuft der Dienst einer Person nicht (abgestürzt, Anschluss von einem fremden Prozess belegt), geht nichts an den Anschluss: 502."""
        self.starten("anna")
        wert = self.anmelden("anna")
        prozess = self.pf.prozesse[self.ids["anna"]]
        with mock.patch.object(self.pf, "_starten"):                 # die Wache startet in diesem Test nicht neu
            prozess.kill()
            prozess.wait()
            self.fremd_starten(anmeldedienst.personen_lesen(self.liste)[0]["port"])
            status, _, text = self.anfrage("GET", "/api/x", sitzung=wert)
        self.assertEqual(status, 502)
        self.assertNotIn(b"fremd", text)

    def test_belegter_anschluss_bekommt_beim_start_einen_neuen(self):
        """H3: Lauscht schon ein anderer Prozess auf dem Anschluss einer Person (ein zweiter Anmeldedienst, ein anderes Programm), bekommt sie
        beim Start einen freien, in der Liste und im Betrieb. Nichts geht an den anderen, auch die Gesundheitsprüfung nicht."""
        fremd = self.fremd_starten()
        self.starten(("anna", {"port": fremd}))
        status, _, text = self.anfrage("GET", "/api/x", sitzung=self.anmelden("anna"))
        self.assertNotIn(b"fremd", text)
        self.assertEqual((status, json.loads(text)["daten"]), (200, os.path.join(self.tmp, "daten-anna")))
        self.assertNotEqual(anmeldedienst.personen_lesen(self.liste)[0]["port"], fremd)

    def test_zwei_anmeldedienste_waehlen_verschiedene_neue_anschluesse(self):
        """Ist derselbe Anschluss bei zwei Anmeldediensten auf einem Rechner belegt, bekommen ihre Personen verschiedene neue: Das System vergibt sie.
        Der erste freie ab ERSTER_PORT wäre für beide derselbe, solange noch keiner der neuen Dienste ihn gebunden hat."""
        with open(self.app, "w", encoding="utf-8") as f:
            f.write(BINDET_NIE)
        belegt = self.fremd_starten()
        self.anmeldedienst_starten(("anna", {"port": belegt}))
        zweite = os.path.join(self.tmp, "zweiter", anmeldedienst.PERSONEN_DATEI)
        anmeldedienst.person_anlegen(zweite, "ben", os.path.join(self.tmp, "daten-ben"), passwort("ben"), port=belegt, runden=TEST_RUNDEN)
        pf2 = anmeldedienst.Anmeldedienst(os.path.dirname(zweite), host="127.0.0.1", port=0, app=self.app, personen_ordner=os.path.join(self.tmp, "personen-2"))
        threading.Thread(target=pf2.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()   # beenden() wartet auf diese Schleife
        self.addCleanup(pf2.beenden)
        pf2.starten()
        neu = {anmeldedienst.personen_lesen(liste)[0]["port"] for liste in (self.liste, zweite)}
        self.assertEqual(len(neu), 2)
        self.assertNotIn(belegt, neu)

    def test_neuer_anschluss_nach_ende_vor_der_startzeile(self):
        """Endet ein Dienst, bevor er sich mit der Startzeile meldet, startet die Wache ihn auf einem neuen Anschluss, auch wenn der alte
        gerade wieder frei aussieht: Um ihn streitet vielleicht ein anderer Anmeldedienst, der ihn im selben Augenblick vergeben hat."""
        with open(self.app, "w", encoding="utf-8") as f:
            f.write(ENDET_SOFORT)
        port = frei()
        self.anmeldedienst_starten(("anna", {"port": port}))
        erster, ende = self.pf.prozesse[self.ids["anna"]], time.monotonic() + WARTEN
        while self.pf.prozesse[self.ids["anna"]] is erster:
            self.assertLess(time.monotonic(), ende, "Die Wache startet den Dienst nicht neu")
            time.sleep(0.1)
        self.assertNotEqual(anmeldedienst.personen_lesen(self.liste)[0]["port"], port)

    def test_nichts_an_den_anschluss_vor_der_startzeile(self):
        """H3: Antwortet auf dem Anschluss etwas, das sich nicht mit der Startzeile in der Ausgabe des gestarteten Dienstes gemeldet hat
        (ein anderer Prozess nahm den Anschluss zwischen Prüfung und Start), geht nichts dorthin: Gesundheitsprüfung 503, Anfragen 502."""
        with open(self.app, "w", encoding="utf-8") as f:
            f.write(STUMMER_DIENST)
        port = frei()
        self.anmeldedienst_starten(("anna", {"port": port}))
        warten_bis_offen(port)
        wert = self.anmelden("anna")
        self.assertEqual(self.anfrage("GET", "/health")[0], 503)
        status, _, text = self.anfrage("GET", "/api/x", sitzung=wert)
        self.assertEqual(status, 502)
        self.assertNotIn(b"fremd", text)

    def test_interner_anschluss_nur_lesen(self):
        """M1: Der interne Anschluss (Home Assistant liest nur /api/heute) lässt nur GET und HEAD durch, sonst 405."""
        intern = frei()
        self.starten(("anna", {"intern": intern}), intern_token=INTERN_TOKEN)
        for methode, erwartet in (("GET", 200), ("HEAD", 200), ("POST", 405), ("PUT", 405), ("DELETE", 405), ("PATCH", 405)):
            v = http.client.HTTPConnection("127.0.0.1", intern, timeout=30)
            try:
                v.request(methode, "/api/heute", body=b"{}" if methode not in ("GET", "HEAD") else None, headers=INTERN_KOPF)
                self.assertEqual(v.getresponse().status, erwartet, methode)
            finally:
                v.close()

    def test_grosse_koerper_begrenzt(self):
        """M4: Große Körper (mit Sitzung) nur wenige zugleich; ist kein Platz frei, kommt nach kurzer Wartezeit 503."""
        self.starten("anna")
        wert = self.anmelden("anna")
        gross = b"x" * (anmeldedienst.OHNE_SITZUNG_MAX + 1)
        self.assertEqual(self.anfrage("PUT", "/api/x", gross, {"Content-Type": "application/json"}, wert)[0], 200)
        belegt = 0
        while belegt < anmeldedienst.GROSS_GLEICHZEITIG + 1 and self.pf.gross.acquire(timeout=1):
            belegt += 1
        self.assertEqual(belegt, anmeldedienst.GROSS_GLEICHZEITIG)
        try:
            with mock.patch.object(anmeldedienst, "GROSS_WARTEN", 0.1):
                self.assertEqual(self.anfrage("PUT", "/api/x", gross, {"Content-Type": "application/json"}, wert)[0], 503)
                self.assertEqual(self.anfrage("PUT", "/api/x", b"{}", {"Content-Type": "application/json"}, wert)[0], 200)   # kleine gehen weiter
        finally:
            for _ in range(belegt):
                self.pf.gross.release()

    def test_verbindungen_begrenzt(self):
        """M4: Sind alle Plätze für Verbindungen belegt, schließt der Anmeldedienst neue sofort, statt immer mehr Threads zu starten."""
        self.starten("anna")
        belegt = 0
        while belegt < anmeldedienst.MAX_VERBINDUNGEN + 1 and self.pf.httpd.plaetze.acquire(timeout=1):   # die letzte Anfrage gibt ihren Platz gerade frei
            belegt += 1
        self.assertEqual(belegt, anmeldedienst.MAX_VERBINDUNGEN)
        try:
            with self.assertRaises((ConnectionError, http.client.HTTPException)):
                self.anfrage("GET", "/health")
        finally:
            for _ in range(belegt):
                self.pf.httpd.plaetze.release()
        self.assertEqual(self.anfrage("GET", "/health")[0], 200)

    def test_kaputte_anfragen_ohne_absturz(self):
        """N2: Steuerzeichen im Pfad (http.client lehnt ab) und zu tief verschachteltes JSON ergeben 400 ohne interne Details."""
        self.starten("anna")
        wert = self.anmelden("anna")
        with socket.create_connection(("127.0.0.1", self.port), timeout=30) as s:   # Host als IP: ohne HO_HOSTS gilt sonst 421 (seit 19.11.2026)
            s.sendall(f"GET /a\x7fb HTTP/1.1\r\nHost: 127.0.0.1\r\nCookie: {anmeldedienst.SITZUNG_COOKIE}={wert}\r\n\r\n".encode("latin-1"))
            antwort = s.recv(4096)
        self.assertRegex(antwort[:20], rb"^HTTP/1\.[01] 400")
        self.assertNotIn(b"Traceback", antwort)
        status, _, text = self.anfrage("POST", "/anmelden", b"[" * 50000, {**GLEICH, "Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(text), {"fehler": anmeldedienst.TEXT_UNGUELTIG})

    def test_sitzungen_je_person_begrenzt(self):
        """N1: Höchstens SITZUNGEN_JE_PERSON je Person; die älteste dieser Person fällt weg, Sitzungen anderer Personen bleiben."""
        self.starten("anna", "ben")
        ben = self.anmelden("ben")
        anna = [self.anmelden("anna") for _ in range(anmeldedienst.SITZUNGEN_JE_PERSON + 1)]
        self.assertIsNone(self.pf.sitzung_person(anna[0]))
        self.assertIsNotNone(self.pf.sitzung_person(anna[1]))
        self.assertIsNotNone(self.pf.sitzung_person(anna[-1]))
        self.assertIsNotNone(self.pf.sitzung_person(ben))

    def test_adresse_hinter_dem_proxy(self):
        """M2: Nur wenn die Anfrage von ANMELDEDIENST_PROXY kommt, gilt der letzte Eintrag von X-Forwarded-For als Adresse; sonst die Gegenstelle."""
        def adresse(proxy, gegenstelle, xff):
            """Liefert die Adresse, die der Handler für Proxy, Gegenstelle und X-Forwarded-For ermittelt."""
            h = object.__new__(anmeldedienst.Handler)
            h.pf, h.client_address, h.headers = mock.Mock(proxy=proxy), (gegenstelle, 1), email.message.Message()
            for zeile in ([xff] if isinstance(xff, str) and xff else xff or []):
                h.headers["X-Forwarded-For"] = zeile
            return h._adresse()
        self.assertEqual(adresse("203.0.113.1", "203.0.113.1", "1.2.3.4, 5.6.7.8"), "@5.6.7.8")
        self.assertEqual(adresse("203.0.113.1", "203.0.113.2", "1.2.3.4"), "@203.0.113.2")
        self.assertEqual(adresse("", "203.0.113.1", "1.2.3.4"), "@203.0.113.1")
        self.assertEqual(adresse("203.0.113.1", "203.0.113.1", ""), "@203.0.113.1")
        self.assertEqual(adresse("203.0.113.1", "203.0.113.1", ["1.2.3.4", "6.6.6.6, 5.6.7.8"]), "@5.6.7.8")   # mehrere Kopfzeilen: zusammen, letzter Eintrag

    def test_koerper_mit_gesamtzeit(self):
        """M2: Wer den Körper Byte für Byte tröpfeln lässt, hält keinen Platz länger als KOERPER_ZEIT (jeder Schritt allein bliebe unter SOCKET_ZEIT)."""
        self.starten("anna")
        with mock.patch.object(anmeldedienst, "KOERPER_ZEIT", 1.0), socket.create_connection(("127.0.0.1", self.port), timeout=30) as s:
            s.sendall(b"POST /anmelden HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: 1000\r\n\r\n")
            s.settimeout(0.2)
            beginn = time.monotonic()
            while time.monotonic() - beginn < 8:
                try:
                    s.sendall(b" ")
                    s.recv(1)
                    break                                           # geschlossen (b"") oder beantwortet
                except TimeoutError:
                    continue
                except OSError:
                    break
            self.assertLess(time.monotonic() - beginn, 4)
        self.assertEqual(self.anfrage("GET", "/health")[0], 200)


class UebernahmeTest(unittest.TestCase):
    """Übernahme bestehender Datenordner beim Start (ANMELDEDIENST_UEBERNAHME), weil es auf dem Server kein Terminal gibt."""

    def setUp(self):
        """Ordner für Liste, Übernahme und Personen."""
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pfad = os.path.join(self.tmp, anmeldedienst.PERSONEN_DATEI)
        self.alt, self.personen = os.path.join(self.tmp, "uebernahme"), os.path.join(self.tmp, "personen")
        self.wurzeln = [self.alt, self.personen]

    def liste(self) -> list:
        """Die Personenliste."""
        return anmeldedienst.personen_lesen(self.pfad)

    @staticmethod
    def ohne_codes(meldungen: list) -> list:
        """Die Meldungen ohne die übernommenen Personen: nur Abgelehntes und Übersprungenes."""
        return [m for m in meldungen if not m.endswith("“ übernommen.")]

    def test_anlegen_beim_start_und_nur_einmal(self):
        """Fehlende Benutzer kommen mit „Passwort beim ersten Anmelden“ dazu (Anzeigename = Benutzername, intern nach @); vorhandene bleiben unverändert."""
        text = f"anna={self.alt}/anna@8099, ben@example.org={self.personen}/ben"
        self.assertEqual(self.ohne_codes(anmeldedienst.uebernehmen(self.pfad, text, self.wurzeln)), [])
        anna, ben = self.liste()
        self.assertEqual((anna["benutzer"], anna["anzeigename"], anna["ordner"], anna["intern"], anna["passwort_offen"]),
                         ("anna", "anna", os.path.normpath(f"{self.alt}/anna"), 8099, True))
        self.assertEqual((ben["benutzer"], ben["ordner"], "intern" in ben), ("ben@example.org", os.path.normpath(f"{self.personen}/ben"), False))
        with open(self.pfad, "rb") as f:
            vorher = f.read()
        self.assertEqual(anmeldedienst.uebernehmen(self.pfad, f"anna={self.alt}/anders@8100,ben@example.org={self.alt}/x", self.wurzeln), [])
        with open(self.pfad, "rb") as f:
            self.assertEqual(f.read(), vorher)

    def test_ungueltige_eintraege(self):
        """Ungültige Einträge melden einen Fehler und fehlen, gültige daneben kommen trotzdem an; Ordner nur unter den erlaubten Wurzeln."""
        draussen = os.path.join(self.tmp, "fremd")
        falsch = [f"a!={self.alt}/a", f"carl={draussen}", f"dora={self.alt}/../fremd", "emil=relativ/emil", f"fritz={self.alt}/fritz@abc",
                  "ohne-gleich", f"hans={self.alt}", f"ida={self.alt}/ida@99999"]
        meldungen = self.ohne_codes(anmeldedienst.uebernehmen(self.pfad, ",".join(falsch + [f"gina={self.alt}/gina"]), self.wurzeln))
        self.assertEqual(len(meldungen), len(falsch))
        self.assertEqual([p["benutzer"] for p in self.liste()], ["gina"])

    def test_admin_aus_der_uebernahme(self):
        """„!admin“ macht den Eintrag zum Admin, dann wird die erste Person es nicht von selbst; ohne „!admin“ wird die erste Admin.
        Gibt es noch keinen Admin, macht „!admin“ auch einen schon vorhandenen Benutzer zum Admin (sonst bliebe die Verwaltung leer)."""
        anmeldedienst.uebernehmen(self.pfad, f"anna={self.alt}/anna,ben={self.alt}/ben@8099!admin", self.wurzeln)
        self.assertEqual([(p["benutzer"], p.get("admin", False), p.get("intern")) for p in self.liste()], [("anna", False, None), ("ben", True, 8099)])
        os.remove(self.pfad)
        anmeldedienst.uebernehmen(self.pfad, f"anna={self.alt}/anna,ben={self.alt}/ben", self.wurzeln)
        self.assertEqual([p.get("admin", False) for p in self.liste()], [True, False])
        anmeldedienst.rolle_setzen(self.pfad, self.liste()[0]["kennung"], False, letzten_pruefen=False)
        anmeldedienst.uebernehmen(self.pfad, f"anna={self.alt}/anna,ben={self.alt}/ben!admin", self.wurzeln)
        self.assertEqual([p.get("admin", False) for p in self.liste()], [False, True])
        anmeldedienst.uebernehmen(self.pfad, f"anna={self.alt}/anna!admin", self.wurzeln)        # es gibt einen Admin: nichts ändern
        self.assertEqual([p.get("admin", False) for p in self.liste()], [False, True])

    def test_admin_wirkt_ohne_nicht_gesperrten_admin(self):
        """M1: Ist der einzige Admin gesperrt, gilt das wie kein Admin: „!admin“ macht den Eintrag zum Admin und hebt seine Sperre auf."""
        anmeldedienst.uebernehmen(self.pfad, f"anna={self.alt}/anna!admin,ben={self.alt}/ben", self.wurzeln)
        anna, ben = (p["kennung"] for p in self.liste())
        merker_setzen(self.pfad, anna, gesperrt=True)
        anmeldedienst.uebernehmen(self.pfad, f"ben={self.alt}/ben!admin", self.wurzeln)
        self.assertTrue(self.liste()[1].get("admin"))
        merker_setzen(self.pfad, ben, gesperrt=True)
        anmeldedienst.uebernehmen(self.pfad, f"anna={self.alt}/anna!admin", self.wurzeln)
        self.assertEqual([(p.get("admin", False), p.get("gesperrt", False)) for p in self.liste()], [(True, False), (True, True)])

    def test_geloeschter_ordner_kommt_nicht_zurueck(self):
        """N2: Wer gelöscht ist, kommt beim nächsten Start nicht über ANMELDEDIENST_UEBERNAHME zurück (Meldung im Log),
        bis der Ordner mit „uebernahme-freigeben <ordner>“ wieder frei ist."""
        text = f"anna={self.alt}/anna"
        anmeldedienst.uebernehmen(self.pfad, text, self.wurzeln)
        anmeldedienst.person_loeschen(self.pfad, self.liste()[0]["kennung"])
        self.assertEqual(anmeldedienst.liste_lesen(self.pfad)["geloescht_ordner"], [os.path.normpath(f"{self.alt}/anna")])
        meldungen = anmeldedienst.uebernehmen(self.pfad, text, self.wurzeln)
        self.assertEqual(self.liste(), [])
        self.assertEqual(len(meldungen), 1)
        self.assertIn("uebernahme-freigeben", meldungen[0])
        with mock.patch("builtins.print"):
            self.assertEqual(anmeldedienst.main(["uebernahme-freigeben", f"{self.alt}/anna/"], daten=self.tmp), 0)
            self.assertEqual(anmeldedienst.main(["uebernahme-freigeben", f"{self.alt}/anna"], daten=self.tmp), 1)
        self.assertEqual(self.ohne_codes(anmeldedienst.uebernehmen(self.pfad, text, self.wurzeln)), [])
        self.assertEqual([p["benutzer"] for p in self.liste()], ["anna"])

    def test_dienst_uebernimmt_aus_der_umgebung(self):
        """Der Start liest ANMELDEDIENST_UEBERNAHME, bevor er die Personen lädt; ein ungültiger Eintrag hält den Start nicht auf."""
        umgebung = {"ANMELDEDIENST_UEBERNAHME": f"anna={self.alt}/anna,b!", "ANMELDEDIENST_PERSONEN": self.personen}
        with mock.patch.dict(os.environ, umgebung), mock.patch.object(anmeldedienst, "UEBERNAHME_VORGABE", self.alt), \
                mock.patch.object(anmeldedienst, "Anmeldedienst", side_effect=RuntimeError("Halt")), mock.patch("builtins.print") as ausgabe:
            with self.assertRaises(RuntimeError):
                anmeldedienst.dienst(self.tmp)
        self.assertEqual([p["benutzer"] for p in self.liste()], ["anna"])
        self.assertIn("b!", " ".join(str(a) for c in ausgabe.call_args_list for a in c.args))


class AdminTest(KleinBasis):
    """Benutzername ändern, Admin-Rolle und ihre Rechte (JSON-API des Anmeldedienstes, nie an den Dienst), Papierkorb, erste Person."""

    def post(self, wert, weg, daten, kopf=GLEICH):
        """POST mit JSON -> (Status, Antwort als dict, Kopfzeilen)."""
        status, k, text = self.anfrage("POST", weg, daten, kopf, wert)
        return status, json.loads(text or b"{}"), k

    def personen(self, wert) -> dict:
        """GET /anmeldedienst/personen als dict."""
        status, _, text = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=wert)
        self.assertEqual(status, 200, text)
        return json.loads(text)

    def eintrag(self, benutzer):
        """Der Eintrag der Person in der Liste (oder None)."""
        return next((p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == benutzer), None)

    def warten_bis_erreichbar(self, wert):
        """Wartet, bis der Dienst hinter der Sitzung antwortet."""
        ende = time.monotonic() + WARTEN
        while self.anfrage("GET", "/api/x", sitzung=wert)[0] != 200:
            self.assertLess(time.monotonic(), ende)
            time.sleep(0.1)

    def neu_ueber_seite(self, benutzer) -> tuple:
        """Legt eine Person über /neu an (Ordner unter ANMELDEDIENST_PERSONEN) -> (ID, Sitzung)."""
        status, kopf, text = self.anfrage("POST", "/neu", {"benutzer": benutzer, "passwort": passwort(benutzer), "passwort2": passwort(benutzer)}, GLEICH)
        self.assertEqual(status, 200, text)
        self.ids[benutzer] = self.eintrag(benutzer)["kennung"]
        return self.ids[benutzer], self.sitzung_aus(kopf)

    def test_alte_ids_gelten_weiter(self):
        """IDs im alten Format (p und 8 Hex-Zeichen) bleiben gültig und werden nicht umgeschrieben."""
        self.starten(("anna", {"kennung": "p0000beef"}))
        status, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": "p0000beef", "passwort": passwort("anna")}, GLEICH)
        self.assertEqual(status, 200)
        self.assertTrue(AnmeldedienstTest.kekse(kopf)[anmeldedienst.PERSON_COOKIE].startswith(f"{anmeldedienst.PERSON_COOKIE}=p0000beef;"))
        self.assertEqual(self.eintrag("anna")["kennung"], "p0000beef")

    def test_benutzer_aendern(self):
        """POST /anmeldedienst/benutzer: Regeln wie beim Anlegen; ein Anzeigename gleich dem alten Benutzernamen wandert mit, ein eigener bleibt.
        Die Sitzung bleibt, der Kopf X-Zeiterfassung-Benutzer nennt den neuen Namen."""
        self.starten("anna", ("ben", {"anzeige": "Ben B"}), ("carl", {"anzeige": "neu.name"}))
        a, b = self.anmelden("anna"), self.anmelden("ben")
        weg = "/anmeldedienst/benutzer"
        self.assertEqual(self.anfrage("POST", weg, {"benutzer": "x-y-z"}, GLEICH)[0], 401)
        self.assertEqual(self.anfrage("POST", weg, {"benutzer": "x-y-z"}, {"Origin": "http://boese.example"}, a)[0], 403)
        self.assertEqual(self.anfrage("POST", weg, b"benutzer=x-y-z", {**GLEICH, "Content-Type": FORMULAR}, a)[0], 415)
        for falsch in ("ab", "an na", "BEN", None, 5, "x" * 81):
            status, antwort, _ = self.post(a, weg, {"benutzer": falsch})
            self.assertEqual(status, 400, falsch)
            self.assertTrue(antwort["fehler"])
        self.assertEqual(self.post(a, weg, {"benutzer": "neu.name"})[0], 400)                   # der Anzeigename wanderte mit und gäbe es dann doppelt
        self.assertEqual(self.post(a, weg, {"benutzer": "Anna2"})[:2], (200, {"ok": True, "benutzer": "anna2"}))
        self.assertEqual((self.eintrag("anna2")["anzeigename"], self.eintrag("anna2")["kennung"]), ("anna2", self.ids["anna"]))
        kopf = dict(self.anfrage("GET", "/api/x", sitzung=a)[1])
        self.assertEqual((kopf[anmeldedienst.BENUTZER_KOPF], kopf[anmeldedienst.PERSON_KOPF]), ("anna2", "anna2"))
        self.assertEqual(self.post(b, weg, {"benutzer": "benni@example.org"})[0], 200)
        self.assertEqual(self.eintrag("benni@example.org")["anzeigename"], "Ben B")
        self.assertEqual(dict(self.anfrage("GET", "/api/x", sitzung=b)[1])[anmeldedienst.BENUTZER_KOPF], urllib.parse.quote("benni@example.org"))
        self.assertEqual(self.anfrage("GET", weg, sitzung=a)[0], 200)                         # GET geht an den Dienst, nie an den Anmeldedienst-Weg
        self.assertEqual(json.loads(self.anfrage("GET", weg, sitzung=a)[2])["methode"], "GET")

    def test_mail_von_hand_kein_text_stoert_den_proxy_nicht(self):
        """Ein von Hand eingetragenes mail, das kein Text ist: Seiten über den Proxy bleiben 200 ohne Mail-Kopf, die Admin-Liste zeigt "" (kein TypeError)."""
        self.starten("anna")
        a = self.anmelden("anna")
        anmeldedienst._liste_aendern(self.liste, lambda liste: liste["personen"][0].update(mail=["x@example.org"]))
        status, kopf, _ = self.anfrage("GET", "/api/x", sitzung=a)
        self.assertEqual(status, 200)
        self.assertNotIn(anmeldedienst.MAIL_KOPF, dict(kopf))
        self.assertEqual([p["mail"] for p in self.personen(a)["personen"]], [""])

    def test_name_und_mail_aendern_fehlanfragen_zaehlen(self):
        """Keine Aufzählung von Konten: Fehlanfragen an /anmeldedienst/mail und /anmeldedienst/benutzer zählen je Adresse wie beim Neu anlegen;
        ab der Grenze 429, auch mit gültigen Angaben."""
        self.starten("anna", ("ben", {"mail": "ben@example.org"}))
        a = self.anmelden("anna")
        for weg, feld, vergeben, frei in (("/anmeldedienst/mail", "mail", "ben@example.org", "anna@example.org"), ("/anmeldedienst/benutzer", "benutzer", "ben", "anna2")):
            self.pf.sperre_neu_fehler = anmeldedienst.Sperre(2)
            for _ in range(2):
                self.assertEqual(self.post(a, weg, {feld: vergeben})[0], 400, weg)
            status, antwort, _ = self.post(a, weg, {feld: frei})
            self.assertEqual((status, antwort["fehler"]), (429, anmeldedienst.TEXT_GESPERRT), weg)

    def test_leer_fuehrt_zum_anlegen_und_erste_person_wird_admin(self):
        """Ohne Personen führt die Anmeldeseite zu „Neu anlegen“ (auch wenn der Schalter zu ist) mit Hinweis; die erste Person wird Admin."""
        os.makedirs(os.path.dirname(self.liste))
        anmeldedienst.liste_schreiben(self.liste, {"personen": [], "neu_anlegen_offen": False})
        self.starten()
        status, kopf, _ = self.anfrage("GET", "/")
        self.assertEqual((status, dict(kopf)["Location"]), (303, "/neu"))
        status, _, text = self.anfrage("GET", "/neu")
        self.assertEqual(status, 200)
        self.assertIn(anmeldedienst.TEXT_ERSTE_PERSON, text.decode())
        kennung, wert = self.neu_ueber_seite("anna")
        self.assertIs(self.eintrag("anna").get("admin"), True)
        self.assertEqual(dict(self.anfrage("GET", "/api/x", sitzung=wert)[1])[anmeldedienst.ADMIN_KOPF], "1")
        status, _, text = self.anfrage("GET", "/neu")                                           # jetzt gilt der Schalter
        self.assertIn(anmeldedienst.TEXT_NEU_ZU, text.decode())
        self.assertNotIn('action="/neu"', text.decode())
        self.assertEqual(self.anfrage("POST", "/neu", {"benutzer": "ben", "passwort": "Geheim-12345", "passwort2": "Geheim-12345"}, GLEICH)[0], 403)
        self.assertNotIn(b'href="/neu"', self.anfrage("GET", "/anmelden")[2])

    def test_neu_anlegen_nach_neuer_einrichtung_zu(self):
        """Prüfung 21.11.2026: Eine neue Einrichtung speichert mit der ersten Person „Neu anlegen“ = zu; der Admin öffnet es wieder."""
        self.starten("anna", "ben", neu_offen=False)                                          # anna ist die erste Person und Admin
        self.assertIs(anmeldedienst.liste_lesen(self.liste)["neu_anlegen_offen"], False)
        self.assertIn(anmeldedienst.TEXT_NEU_ZU, self.anfrage("GET", "/neu")[2].decode())
        self.assertNotIn(b'href="/neu"', self.anfrage("GET", "/anmelden")[2])
        self.assertEqual(self.anfrage("POST", "/neu", {"benutzer": "eva", "passwort": "Geheim-12345", "passwort2": "Geheim-12345"}, GLEICH)[0], 403)
        a = self.anmelden("anna")
        self.assertIs(self.personen(a)["neu_anlegen_offen"], False)
        self.post(a, "/anmeldedienst/admin/neu-anlegen", {"offen": True})
        self.assertIn(b'href="/neu"', self.anfrage("GET", "/anmelden")[2])
        self.neu_ueber_seite("eva")

    def test_neu_anlegen_bestehende_liste_bleibt_offen(self):
        """Eine Liste von vor dem 21.11.2026 (Personen, Schalter nie gesetzt) bleibt nach dem Update offen; weitere Personen ändern daran nichts."""
        self.anlegen("anna")
        liste = anmeldedienst.liste_lesen(self.liste)
        del liste["neu_anlegen_offen"]
        anmeldedienst.liste_schreiben(self.liste, liste)
        self.starten("ben", neu_offen=False)
        self.assertNotIn("neu_anlegen_offen", anmeldedienst.liste_lesen(self.liste))
        self.assertIn(b'action="/neu"', self.anfrage("GET", "/neu")[2])
        self.assertIn(b'href="/neu"', self.anfrage("GET", "/anmelden")[2])

    def test_rechte_nur_fuer_admins(self):
        """Admin-Wege: ohne Sitzung 401, Nicht-Admin 403, fremde Herkunft 403, ohne JSON 415; die Liste zeigt keine Pfade und Hashes."""
        self.starten("anna", "ben")
        a, b = self.anmelden("anna"), self.anmelden("ben")
        wege = ["/anmeldedienst/admin/loeschen", "/anmeldedienst/admin/papierkorb/leeren", "/anmeldedienst/admin/papierkorb/zurueck",
                "/anmeldedienst/admin/passwort-zuruecksetzen", "/anmeldedienst/admin/sperren", "/anmeldedienst/admin/neu-anlegen", "/anmeldedienst/admin/rolle",
                "/anmeldedienst/admin/test-mail", "/anmeldedienst/admin/smtp", "/anmeldedienst/admin/smtp/passwort-entfernen", "/anmeldedienst/admin/smtp/aus",
                "/anmeldedienst/admin/passwort-regeln", "/anmeldedienst/admin/einladung",
                "/anmeldedienst/admin/anmeldesperre-aufheben"]
        daten = {"id": self.ids["anna"], "name": "x", "benutzer": "x-y", "gesperrt": True, "offen": False, "admin": False}
        for weg in wege:
            self.assertEqual(self.anfrage("POST", weg, daten, GLEICH)[0], 401, weg)
            self.assertEqual(self.anfrage("POST", weg, daten, GLEICH, b)[0], 403, weg)
            self.assertEqual(self.anfrage("POST", weg, daten, {"Origin": "http://boese.example"}, a)[0], 403, weg)
            self.assertEqual(self.anfrage("POST", weg, b"id=x", {**GLEICH, "Content-Type": FORMULAR}, a)[0], 415, weg)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=b)[0], 403)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", kopf={"Sec-Fetch-Site": "cross-site"}, sitzung=a)[0], 403)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH)[0], 401)
        liste = self.personen(a)
        self.assertEqual(set(liste), {"personen", "neu_anlegen_offen", "neu_anlegen_einladung", "einladungen", "neu_anlegen_grund", "papierkorb", "mail_versand", "smtp_vorlagen", "smtp", "passwort_regeln", "anmeldesperren"})
        self.assertEqual(liste["personen"][0], {"id": self.ids["anna"], "benutzer": "anna", "mail": "", "anzeige": "anna", "admin": True, "gesperrt": False,
                                                "passwort_offen": False, "geraete": 0, "mail_bestaetigt": False})
        self.assertEqual(liste["personen"][1]["admin"], False)
        text = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=a)[2].decode()
        text = text.split(', "smtp_vorlagen": ')[0]            # die Vorlagen nennen die Ports der Mail-Anbieter (N15b), nie einen eigenen
        for geheim in ("ordner", "hash", "salz", "port", self.tmp.replace("\\", "\\\\")):
            self.assertNotIn(geheim, text)
        self.assertEqual(dict(self.anfrage("GET", "/api/x", sitzung=a)[1]).get(anmeldedienst.ADMIN_KOPF), "1")
        self.assertNotIn(anmeldedienst.ADMIN_KOPF, dict(self.anfrage("GET", "/api/x", sitzung=b)[1]))
        # Update-Hinweis des Servers (06.12.2026): der Dienst erfährt die Rolle nur vom Anmeldedienst, ein Kopf aus dem Browser macht niemanden zum Admin
        beim_dienst = lambda s, kopf=None: json.loads(self.anfrage("GET", "/api/update", kopf=kopf, sitzung=s)[2])
        self.assertEqual((beim_dienst(a)["admin"], beim_dienst(b)["admin"], beim_dienst(b, {anmeldedienst.ADMIN_KOPF: "1"})["admin"]), ("1", "0", "0"))
        self.assertEqual(beim_dienst(a)["anmeldedienst"], "1")

    def test_letzter_admin_geschuetzt(self):
        """Der letzte Admin kann weder die Rolle abgeben noch gesperrt oder gelöscht werden (409); mit einem zweiten Admin geht es."""
        self.starten("anna", "ben")
        a = self.anmelden("anna")
        anna = self.ids["anna"]
        for weg, daten in (("/anmeldedienst/admin/rolle", {"id": anna, "admin": False}), ("/anmeldedienst/admin/sperren", {"id": anna, "gesperrt": True}),
                           ("/anmeldedienst/admin/loeschen", {"id": anna})):
            status, antwort, _ = self.post(a, weg, daten)
            self.assertEqual(status, 409, weg)
            self.assertTrue(antwort["fehler"])
        self.assertEqual(self.post(a, "/anmeldedienst/selbst-loeschen", {"passwort": passwort("anna")})[0], 409)
        self.assertEqual(self.post(a, "/anmeldedienst/admin/rolle", {"id": self.ids["ben"], "admin": True})[:2], (200, {"ok": True}))
        self.assertEqual(self.post(a, "/anmeldedienst/admin/rolle", {"id": anna, "admin": False})[0], 200)
        self.assertNotIn("admin", self.eintrag("anna"))
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=a)[0], 403)   # gilt sofort
        b = self.anmelden("ben")
        self.assertEqual(self.post(b, "/anmeldedienst/admin/rolle", {"id": self.ids["ben"], "admin": False})[0], 409)

    def test_gesperrte_admins_zaehlen_nicht(self):
        """M1: Ein gesperrter Admin verwaltet nicht: A sperrt B (auch Admin) und kann sich danach das Recht nicht mehr nehmen (409)."""
        self.starten("anna", "ben")
        a = self.anmelden("anna")
        self.assertEqual(self.post(a, "/anmeldedienst/admin/rolle", {"id": self.ids["ben"], "admin": True})[0], 200)
        self.assertEqual(self.post(a, "/anmeldedienst/admin/sperren", {"id": self.ids["ben"], "gesperrt": True})[0], 200)
        self.assertEqual(self.post(a, "/anmeldedienst/admin/rolle", {"id": self.ids["anna"], "admin": False})[0], 409)
        self.assertEqual(self.post(a, "/anmeldedienst/selbst-loeschen", {"passwort": passwort("anna")})[0], 409)
        self.assertEqual(self.post(a, "/anmeldedienst/admin/rolle", {"id": self.ids["ben"], "admin": False})[0], 200)   # gesperrten Admin herabstufen geht

    def test_admin_recht_nach_dem_lesen_geprueft(self):
        """M2: Verliert die Person das Admin-Recht, während ihr Körper noch unterwegs ist, gilt das: 403, nichts geändert."""
        self.starten("anna", "ben", "carl")
        a = self.anmelden("anna")
        anmeldedienst.rolle_setzen(self.liste, self.ids["ben"], True)
        koerper = json.dumps({"id": self.ids["carl"], "gesperrt": True}).encode()
        with socket.create_connection(("127.0.0.1", self.port), timeout=30) as s:   # Host als IP: ohne HO_HOSTS gilt sonst 421 (seit 19.11.2026)
            s.sendall(f"POST /anmeldedienst/admin/sperren HTTP/1.1\r\nHost: 127.0.0.1\r\nSec-Fetch-Site: same-origin\r\nContent-Type: application/json\r\n"
                      f"Content-Length: {len(koerper)}\r\nCookie: {anmeldedienst.SITZUNG_COOKIE}={a}\r\n\r\n".encode() + koerper[:5])
            time.sleep(0.5)
            anmeldedienst.rolle_setzen(self.liste, self.ids["anna"], False)
            s.sendall(koerper[5:])
            antwort = s.recv(4096)
        self.assertRegex(antwort[:20], rb"^HTTP/1\.[01] 403")
        self.assertNotIn("gesperrt", self.eintrag("carl"))

    def test_ausfuehrender_muss_aktiver_admin_sein(self):
        """M2: Die Aktionen prüfen unter liste_lock auf frisch gelesenen Daten, ob der Ausführende noch Admin und nicht gesperrt ist."""
        self.starten("anna", "ben", "carl", papierkorb=os.path.join(self.tmp, "papierkorb"))
        anna, ben, carl = (self.ids[n] for n in ("anna", "ben", "carl"))
        anmeldedienst.rolle_setzen(self.liste, ben, True)
        merker_setzen(self.liste, ben, gesperrt=True)
        for von in (carl, ben, "p00000000"):
            for aktion in (lambda: self.pf.rolle(carl, True, von=von), lambda: self.pf.sperren(anna, True, von=von),
                           lambda: self.pf.loeschen(anna, von=von), lambda: self.pf.passwort_zuruecksetzen(anna, von=von),
                           lambda: self.pf.neu_schalten(False, von=von), lambda: self.pf.korb_leeren("x", von=von),
                           lambda: self.pf.korb_zurueck("x", "neu-name", von=von)):
                with self.assertRaises(anmeldedienst.KeinAdmin):
                    aktion()
        self.assertEqual([p.get("admin", False) for p in anmeldedienst.personen_lesen(self.liste)], [True, True, False])
        self.assertIsNone(self.pf.rolle(carl, True, von=anna))

    def test_entsperren_beendet_sitzungen(self):
        """N4: Entsperren beendet alte Sitzungen der Person (z. B. wenn ein Befehl sie gesperrt hatte, ohne dass der Dienst davon wusste)."""
        self.starten("anna", "ben")
        b = self.anmelden("ben")
        merker_setzen(self.liste, self.ids["ben"], gesperrt=True)
        self.pf.sperren(self.ids["ben"], False)
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=b)[0], 401)

    def test_papierkorb_ueber_geraetegrenze(self):
        """N3: Geht Umbenennen nicht (anderes Gerät, EXDEV), wird erst nach <ziel>.teil kopiert, dann umbenannt, dann die Quelle gelöscht.
        Einträge mit .teil zeigt der Papierkorb nie."""
        korb = os.path.join(self.tmp, "papierkorb")
        self.starten("anna", papierkorb=korb)
        a = self.anmelden("anna")
        eva, _ = self.neu_ueber_seite("eva")
        ordner = self.eintrag("eva")["ordner"]
        with open(os.path.join(ordner, "merker.txt"), "w", encoding="utf-8") as f:
            f.write("eva")
        with mock.patch.object(anmeldedienst.os, "replace", self.ohne_umbenennen(ordner)):
            self.assertEqual(self.post(a, "/anmeldedienst/admin/loeschen", {"id": eva})[:2], (200, {"ok": True}))
        self.assertFalse(os.path.exists(ordner))
        name = self.personen(a)["papierkorb"][0]["name"]
        self.assertTrue(os.path.isfile(os.path.join(korb, name, "merker.txt")))
        os.makedirs(os.path.join(korb, name + ".teil"))
        self.assertEqual([k["name"] for k in self.personen(a)["papierkorb"]], [name])

    def test_loeschen_fehler_beim_verschieben(self):
        """N3: Scheitert das Verschieben in den Papierkorb, bleibt die Person (Eintrag, Daten, Dienst) und es bleibt kein halber Eintrag liegen."""
        korb = os.path.join(self.tmp, "papierkorb")
        self.starten("anna", papierkorb=korb)
        a = self.anmelden("anna")
        eva, _ = self.neu_ueber_seite("eva")
        ordner = self.eintrag("eva")["ordner"]
        with open(os.path.join(ordner, "merker.txt"), "w", encoding="utf-8") as f:
            f.write("eva")

        def halb_kopiert(quelle, ziel, **_):
            """Ersatz für das Kopieren: legt das Ziel an und scheitert dann mit vollem Datenträger."""
            os.makedirs(ziel)
            raise OSError(errno.ENOSPC, "voll")
        with mock.patch.object(anmeldedienst.os, "replace", self.ohne_umbenennen(ordner)), mock.patch.object(anmeldedienst.anmelde_personen.shutil, "copytree", halb_kopiert):
            status, antwort, _ = self.post(a, "/anmeldedienst/admin/loeschen", {"id": eva})
        self.assertEqual((status, antwort), (500, {"fehler": anmeldedienst.TEXT_INTERN}))
        self.assertIsNotNone(self.eintrag("eva"))
        self.assertTrue(os.path.isfile(os.path.join(ordner, "merker.txt")))
        self.pf.bereit(self.eintrag("eva"))                                                  # der Dienst startet wieder
        self.assertTrue(self.pf.dienst_laeuft(self.eintrag("eva")))
        self.assertEqual(os.listdir(korb) if os.path.isdir(korb) else [], [])

    @staticmethod
    def ohne_umbenennen(ordner):
        """Ersatz für os.replace: Der Datenordner lässt sich nicht umbenennen (EXDEV, wie zwischen zwei Mounts), alles andere wie immer."""
        echt = os.replace

        def ersetzen(quelle, ziel, *args, **kw):
            """Ersatz für os.replace: der Datenordner lässt sich nicht umbenennen (EXDEV), alles andere läuft echt."""
            if os.path.normpath(quelle) == os.path.normpath(ordner):
                raise OSError(errno.EXDEV, "anderes Gerät")
            return echt(quelle, ziel, *args, **kw)
        return ersetzen

    def test_loeschen_stoppt_dienst_und_sitzungen(self):
        """Löschen: Dienst stoppt, Sitzungen enden, ID wandert nach „geloescht“; Daten unter ANMELDEDIENST_PERSONEN in den Papierkorb,
        übernommene Ordner bleiben (nur der Ordnername steht in der Antwort, kein Pfad)."""
        self.starten("anna", "ben", papierkorb=os.path.join(self.tmp, "papierkorb"))
        a = self.anmelden("anna")
        eva, e = self.neu_ueber_seite("eva")
        ordner = self.eintrag("eva")["ordner"]
        with open(os.path.join(ordner, "merker.txt"), "w", encoding="utf-8") as f:
            f.write("eva")
        prozess = self.pf.prozesse[eva]
        self.assertEqual(self.post(a, "/anmeldedienst/admin/loeschen", {"id": eva})[:2], (200, {"ok": True}))
        self.assertIsNotNone(prozess.poll())
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=e)[0], 401)
        self.assertIsNone(self.eintrag("eva"))
        self.assertIn(eva, anmeldedienst.liste_lesen(self.liste)["geloescht"])
        self.assertFalse(os.path.exists(ordner))
        korb = self.personen(a)["papierkorb"]
        self.assertEqual(len(korb), 1)
        self.assertRegex(korb[0]["name"], rf"^\d{{4}}-\d{{2}}-\d{{2}}_\d{{4}}_{eva}$")
        self.assertRegex(korb[0]["datum"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
        self.assertGreaterEqual(korb[0]["groesse"], 3)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "papierkorb", korb[0]["name"], "merker.txt")))
        os.makedirs(os.path.join(self.tmp, "daten-ben"))                                    # der Ersatz-Dienst legt keinen Ordner an
        status, antwort, _ = self.post(a, "/anmeldedienst/admin/loeschen", {"id": self.ids["ben"]})
        self.assertEqual((status, antwort), (200, {"ok": True, "hinweis": "Daten bleiben in daten-ben"}))
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "daten-ben")))
        self.assertEqual(len(self.personen(a)["papierkorb"]), 1)

    def test_papierkorb_wiederherstellen_und_leeren(self):
        """Wiederherstellen legt eine neue Person (neue ID, Passwort beim ersten Anmelden) mit den Daten an; Leeren löscht endgültig.
        Namen außerhalb des Papierkorbs (.., Pfade) gehen nicht."""
        self.starten("anna", papierkorb=os.path.join(self.tmp, "papierkorb"))
        a = self.anmelden("anna")
        eva, _ = self.neu_ueber_seite("eva")
        with open(os.path.join(self.eintrag("eva")["ordner"], "merker.txt"), "w", encoding="utf-8") as f:
            f.write("eva")
        self.post(a, "/anmeldedienst/admin/loeschen", {"id": eva})
        name = self.personen(a)["papierkorb"][0]["name"]
        for falsch in ("..", "../pf", f"{name}/..", os.path.join(self.tmp, "pf"), "", None, f"../papierkorb/{name}"):
            for weg in ("/anmeldedienst/admin/papierkorb/leeren", "/anmeldedienst/admin/papierkorb/zurueck"):
                self.assertEqual(self.post(a, weg, {"name": falsch, "benutzer": "eva2"})[0], 400, (weg, falsch))
        self.assertTrue(os.path.isfile(self.liste))
        self.assertEqual(self.post(a, "/anmeldedienst/admin/papierkorb/zurueck", {"name": name, "benutzer": "anna"})[0], 400)
        self.assertEqual(len(self.personen(a)["papierkorb"]), 1)
        self.assertEqual(self.post(a, "/anmeldedienst/admin/papierkorb/zurueck", {"name": name, "benutzer": "eva2"})[:2], (200, {"ok": True}))
        neu = self.eintrag("eva2")
        self.assertNotEqual(neu["kennung"], eva)
        self.assertTrue(neu["passwort_offen"])
        self.assertTrue(os.path.isfile(os.path.join(neu["ordner"], "merker.txt")))
        self.assertEqual(self.personen(a)["papierkorb"], [])
        self.assertIn(neu["kennung"], [p["kennung"] for p in self.pf.anmeldbar()])
        self.post(a, "/anmeldedienst/admin/loeschen", {"id": neu["kennung"]})
        name = self.personen(a)["papierkorb"][0]["name"]
        self.assertEqual(self.post(a, "/anmeldedienst/admin/papierkorb/leeren", {"name": name})[:2], (200, {"ok": True}))
        self.assertEqual(self.personen(a)["papierkorb"], [])
        self.assertEqual(os.listdir(os.path.join(self.tmp, "papierkorb")), [])

    def test_sperren_und_entsperren(self):
        """Gesperrt: Sitzungen enden, Dienst stoppt, Anmelden geht nicht, nicht in der Auswahl. Entsperren startet den Dienst wieder."""
        self.starten("anna", "ben")
        a, b = self.anmelden("anna"), self.anmelden("ben")
        ben = self.ids["ben"]
        prozess = self.pf.prozesse[ben]
        self.assertEqual(self.post(a, "/anmeldedienst/admin/sperren", {"id": ben, "gesperrt": True})[:2], (200, {"ok": True}))
        self.assertIsNotNone(prozess.poll())
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=b)[0], 401)
        self.assertIsNone(self.anmelden("ben"))
        self.assertNotIn(ben.encode(), self.anfrage("GET", "/anmelden")[2])
        self.assertTrue(next(p for p in self.personen(a)["personen"] if p["id"] == ben)["gesperrt"])
        self.assertEqual(self.anfrage("GET", "/health")[0], 200)                                # gesperrte zählen nicht als krank
        self.assertEqual(self.post(a, "/anmeldedienst/admin/sperren", {"id": ben, "gesperrt": "ja"})[0], 400)
        self.assertEqual(self.post(a, "/anmeldedienst/admin/sperren", {"id": ben, "gesperrt": False})[0], 200)
        b = self.anmelden("ben")
        self.assertIsNotNone(b)
        self.warten_bis_erreichbar(b)

    def test_anmeldesperren_anzeigen_und_aufheben(self):
        """Z10: Die Liste zeigt Namen, die nach Fehlversuchen gesperrt sind (ohne Adresse, ohne Hash), unbekannte Namen nur als Anzahl.
        Aufheben (nur Admins) gibt den Namen frei, schreibt sperren.json neu und vermerkt es im Log. Bekannte und unbekannte Namen antworten gleich."""
        self.starten("anna", "ben", "carl")
        a, c = self.anmelden("anna"), self.anmelden("carl")
        self.assertEqual(self.personen(a)["anmeldesperren"], {"namen": [], "unbekannt": 0, "adressen": 0})
        for name in ("ben", "niemand"):
            for _ in range(anmeldedienst.Sperre.GRENZE):
                self.assertEqual(self.anfrage("POST", "/anmelden", {"benutzer": name, "passwort": "falsch-falsch"}, GLEICH)[0], 401)
        bekannt = self.anfrage("POST", "/anmelden", {"benutzer": "ben", "passwort": "falsch-falsch"}, GLEICH)
        unbekannt = self.anfrage("POST", "/anmelden", {"benutzer": "niemand", "passwort": "falsch-falsch"}, GLEICH)
        self.assertEqual((bekannt[0], bekannt[2]), (unbekannt[0], unbekannt[2]))
        self.assertEqual(bekannt[0], 429)
        ben = self.ids["ben"]
        sperren = self.personen(a)["anmeldesperren"]
        self.assertEqual([(n["id"], n["benutzer"], n["anzeige"], n["name"], n["gesamt"]) for n in sperren["namen"]], [(ben, "ben", "ben", True, False)])
        self.assertGreater(sperren["namen"][0]["bis"], time.time())
        self.assertEqual((sperren["unbekannt"], sperren["adressen"]), (1, 0))
        text = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=a)[2].decode()
        for geheim in ("127.0.0.1", anmeldedienst.schluessel_hash("ben"), anmeldedienst.schluessel_hash("niemand"), "niemand"):
            self.assertNotIn(geheim, text)
        weg = "/anmeldedienst/admin/anmeldesperre-aufheben"
        self.assertEqual(self.post(c, weg, {"id": ben})[0], 403)
        self.assertEqual(self.post(a, weg, {"id": "p00000000"})[0], 400)
        aus = io.StringIO()
        with contextlib.redirect_stdout(aus):
            self.assertEqual(self.post(a, weg, {"id": ben})[:2], (200, {"ok": True}))
        self.assertIn(anmeldedienst.LOG_ANMELDESPERRE_AUF.format(kennung=ben, von=self.ids["anna"]), aus.getvalue())
        self.assertNotIn(passwort("ben"), aus.getvalue())
        self.assertEqual(self.personen(a)["anmeldesperren"], {"namen": [], "unbekannt": 1, "adressen": 0})
        with open(self.pf.sperren_datei, encoding="utf-8") as f:
            self.assertNotIn(anmeldedienst.schluessel_hash("ben"), f.read())
        self.assertIsNotNone(self.anmelden("ben"))

    def test_anmeldesperren_gesamt_und_adressen(self):
        """Z10: Die Gesamtsperre (über alle Adressen) und die Sperre beim Selbst-Löschen (ID als Schlüssel) zeigen die Person; Sperren je Adresse
        nur als Anzahl ohne die Adresse. Aufheben löst beide Sperren der Person, die Adress-Sperre bleibt."""
        self.starten("anna", "ben")
        a, ben = self.anmelden("anna"), self.ids["ben"]
        for _ in range(anmeldedienst.GESAMT_GRENZE):
            self.pf.sperre_gesamt.fehlversuch(ben)
            self.pf.sperre_gesamt.fehlversuch(anmeldedienst.NAME_VORSATZ + anmeldedienst.schluessel_hash("niemand"))
            self.pf.sperre_gesamt.fehlversuch(anmeldedienst.NAME_VORSATZ + anmeldedienst.schluessel_hash("ben"))   # Name gehämmert, als es ihn noch nicht gab
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.pf.sperre_person.fehlversuch(ben)
        for _ in range(anmeldedienst.ADRESSE_GRENZE):
            self.pf.sperre_adresse.fehlversuch("203.0.113.9")
        sperren = self.personen(a)["anmeldesperren"]
        self.assertEqual([(n["id"], n["name"], n["gesamt"]) for n in sperren["namen"]], [(ben, True, True)])
        self.assertEqual((sperren["unbekannt"], sperren["adressen"]), (1, 1))
        self.assertNotIn("203.0.113", self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=a)[2].decode())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.post(a, "/anmeldedienst/admin/anmeldesperre-aufheben", {"id": ben})[0], 200)
        self.assertFalse(self.pf.sperre_gesamt.gesperrt(ben) or self.pf.sperre_person.gesperrt(ben))
        self.assertTrue(self.pf.sperre_adresse.gesperrt("203.0.113.9"))
        self.assertEqual(self.personen(a)["anmeldesperren"], {"namen": [], "unbekannt": 1, "adressen": 1})

    def test_passwort_zuruecksetzen(self):
        """Zurücksetzen: Sitzungen der Person enden, beim nächsten Anmelden legt sie ein neues Passwort fest."""
        self.starten("anna", "ben")
        a, b = self.anmelden("anna"), self.anmelden("ben")
        self.assertEqual(self.post(a, "/anmeldedienst/admin/passwort-zuruecksetzen", {"id": self.ids["ben"]})[:2], (200, {"ok": True}))
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=b)[0], 401)
        self.assertEqual(self.anfrage("POST", "/anmelden", {"kennung": self.ids["ben"], "passwort": passwort("ben")}, GLEICH)[0], 401)   # wie falsch
        self.assertTrue(self.eintrag("ben")["passwort_offen"])
        self.assertNotIn("hash", self.eintrag("ben"))
        self.assertEqual(self.post(a, "/anmeldedienst/admin/passwort-zuruecksetzen", {"id": "gibt-es-nicht"})[0], 400)

    def test_selbst_loeschen(self):
        """Selbst löschen mit Passwort (falsch: 403, nach GRENZE Fehlversuchen gesperrt), danach abgemeldet und Daten im Papierkorb."""
        self.starten("anna", papierkorb=os.path.join(self.tmp, "papierkorb"))
        eva, e = self.neu_ueber_seite("eva")
        weg = "/anmeldedienst/selbst-loeschen"
        self.assertEqual(self.anfrage("POST", weg, {"passwort": passwort("eva")}, GLEICH)[0], 401)
        self.assertEqual(self.anfrage("POST", weg, {"passwort": passwort("eva")}, {"Origin": "http://boese.example"}, e)[0], 403)
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.post(e, weg, {"passwort": "falsch-falsch"})[0], 403)
        self.assertEqual(self.post(e, weg, {"passwort": passwort("eva")})[0], 429)
        self.pf.sperre_person.erfolg(eva)
        status, antwort, kopf = self.post(e, weg, {"passwort": passwort("eva")})
        self.assertEqual((status, antwort), (200, {"ok": True}))
        self.assertIn("Max-Age=0", AnmeldedienstTest.kekse(kopf)[anmeldedienst.SITZUNG_COOKIE])
        self.assertIsNone(self.eintrag("eva"))
        self.assertEqual(len(os.listdir(os.path.join(self.tmp, "papierkorb"))), 1)

    def test_schalter_neu_anlegen(self):
        """Der Admin schaltet „Neu anlegen“ ab und wieder an; zu: Seite mit freundlicher Meldung, kein Link, POST 403."""
        self.starten("anna", "ben")
        a, b = self.anmelden("anna"), self.anmelden("ben")
        self.assertEqual(self.post(b, "/anmeldedienst/admin/neu-anlegen", {"offen": False})[0], 403)
        self.assertEqual(self.post(a, "/anmeldedienst/admin/neu-anlegen", {"offen": "nein"})[0], 400)
        self.assertEqual(self.post(a, "/anmeldedienst/admin/neu-anlegen", {"offen": False})[:2], (200, {"ok": True}))
        self.assertFalse(self.personen(a)["neu_anlegen_offen"])
        status, _, text = self.anfrage("GET", "/neu")
        self.assertEqual(status, 200)
        self.assertIn(anmeldedienst.TEXT_NEU_ZU, text.decode())
        self.assertNotIn(b'href="/neu"', self.anfrage("GET", "/anmelden")[2])
        self.assertEqual(self.anfrage("POST", "/neu", {"benutzer": "eva", "passwort": "Geheim-12345", "passwort2": "Geheim-12345"}, GLEICH)[0], 403)
        self.post(a, "/anmeldedienst/admin/neu-anlegen", {"offen": True})
        self.assertIn(b'href="/neu"', self.anfrage("GET", "/anmelden")[2])
        self.neu_ueber_seite("eva")


class SeitenTest(unittest.TestCase):
    """Barrierefreiheit und Wege der Formulare (ohne laufenden Dienst); die Bilder dazu liegen in doku/design/anmeldedienst/."""

    PERSON = {"kennung": "p00000000", "anzeigename": "Anna"}

    @staticmethod
    def feld(text: str, name: str) -> str:
        """Das <input>-Tag mit diesem Namen."""
        return re.search(rf'<input [^>]*name="{name}"[^>]*>', text).group(0)

    def assertFehlerAmFeld(self, text: str, name: str):
        """Die Meldung hat eine id, das Feld verweist darauf, ist als ungültig markiert und hat den Fokus; kein anderes Feld hat ihn."""
        meldung_id = re.search(r'<p class="meldung" role="alert" id="([^"]+)"', text).group(1)
        feld = self.feld(text, name)
        self.assertRegex(feld, rf'aria-describedby="[^"]*\b{meldung_id}\b')
        self.assertIn('aria-invalid="true"', feld)
        self.assertEqual(text.count("autofocus"), 1)
        self.assertIn("autofocus", feld)

    def test_leer_ohne_formular(self):
        """Ohne Personen gibt es nichts zum Auswählen: kein Passwortfeld, kein leeres Fieldset, kein Alarm, nur der Weg zum Neu anlegen."""
        text = anmeldedienst.anmeldeformular([])
        self.assertNotIn("<fieldset", text)
        self.assertNotIn('type="password"', text)
        self.assertNotIn('role="alert"', text)
        self.assertIn(anmeldedienst.TEXT_KEINE_PERSON, text)
        self.assertIn('href="/neu"', text)

    def test_fehler_beim_anmelden_am_passwortfeld(self):
        """Falsches Passwort: Meldung ist mit dem Passwortfeld verknüpft, das den Fokus bekommt; ohne Fehler keine Markierung."""
        self.assertFehlerAmFeld(anmeldedienst.anmeldeformular([self.PERSON], "p00000000", anmeldedienst.TEXT_FALSCH), "passwort")
        self.assertNotIn("aria-invalid", anmeldedienst.anmeldeformular([self.PERSON]))

    def test_fehler_beim_festlegen_am_passwortfeld(self):
        """Ungleiche Passwörter beim Festlegen: Meldung am ersten Passwortfeld."""
        self.assertFehlerAmFeld(anmeldedienst.festlegeformular(self.PERSON, anmeldedienst.TEXT_PASSWORT_UNGLEICH), "passwort")
        self.assertNotIn("aria-invalid", anmeldedienst.festlegeformular(self.PERSON))

    def test_erste_person_ohne_weg_zurueck(self):
        """Für die erste Person: Hinweis auf die Admin-Rolle, aber kein „Zurück zur Anmeldung“ (das führte im Kreis wieder hierher)."""
        erste = anmeldedienst.neuformular(erste=True)
        self.assertIn(anmeldedienst.TEXT_ERSTE_PERSON, erste)
        self.assertNotIn('href="/anmelden"', erste)
        self.assertIn('href="/anmelden"', anmeldedienst.neuformular())

    def test_festlegen_mit_code_feld(self):
        """Seit 30.11.2026 kommt „Passwort festlegen“ erst nach dem gültigen Einmal-Code: Er geht verdeckt mit (maskiert), der Fokus liegt am
        ersten Passwortfeld. Die Anmeldeseite sagt am Passwortfeld, dass dort ohne Passwort der Einmal-Code hingehört (aria-describedby).
        Felder und Knöpfe der Seite sind mindestens 44 px hoch."""
        text = anmeldedienst.festlegeformular(self.PERSON, code='a"<b')
        self.assertIn('<input type="hidden" name="code" value="a&quot;&lt;b">', text)
        self.assertIn("autofocus", self.feld(text, "passwort"))
        anmelden = anmeldedienst.anmeldeformular([self.PERSON])
        self.assertIn(f'aria-describedby="{anmeldedienst.PASSWORT_HINWEIS_ID}"', self.feld(anmelden, "passwort"))
        self.assertIn(anmeldedienst.TEXT_CODE_HINWEIS, anmelden)
        with open(anmeldedienst.CSS, encoding="utf-8") as f:
            self.assertRegex(f.read(), r"input, button \{ min-height: 44px;")

    def test_name_erst_ohne_leerraum_gekuerzt(self):
        """Ein Name mit viel Leerraum vorn bleibt nach dem Kürzen erhalten (sonst trifft der verdeckt mitgeschickte Name niemanden mehr)."""
        name = " " * anmeldedienst.BENUTZER_MAX + "anna"
        self.assertIn('value="anna"', anmeldedienst.festlegeformular(self.PERSON, code="c", benutzer=name))
        self.assertIn('value="anna"', anmeldedienst.anmeldeformular([self.PERSON], name, anmeldedienst.TEXT_FALSCH))

    def test_festlegen_hat_weg_zurueck(self):
        """Wer die falsche Person gewählt hat, kommt von „Passwort festlegen“ zurück zur Auswahl."""
        self.assertIn('href="/anmelden"', anmeldedienst.festlegeformular(self.PERSON))

    def test_fehler_beim_neu_anlegen_am_passenden_feld(self):
        """Neu anlegen: der Fokus geht an das Feld, das den Fehler hat; Hinweis und Meldung bleiben beide verknüpft."""
        for meldung, name in ((anmeldedienst.passwort_regeln_text(anmeldedienst.PASSWORT_REGELN_WERK), "passwort"), (anmeldedienst.TEXT_PASSWORT_UNGLEICH, "passwort"),
                              (anmeldedienst.TEXT_NAME_DOPPELT, "anzeige"), (anmeldedienst.TEXT_NAME_ZEICHEN, "anzeige"),
                              (anmeldedienst.TEXT_NAME_LAENGE, "anzeige"), (anmeldedienst.TEXT_BENUTZER, "benutzer"),
                              (anmeldedienst.TEXT_BENUTZER_DOPPELT, "benutzer")):
            with self.subTest(meldung=meldung):
                text = anmeldedienst.neuformular(meldung, "eva", "Eva")
                self.assertFehlerAmFeld(text, name)
        self.assertIn("benutzer-hinweis", self.feld(anmeldedienst.neuformular(anmeldedienst.TEXT_BENUTZER, "eva"), "benutzer"))
        leer = anmeldedienst.neuformular()
        self.assertNotIn("aria-invalid", leer)
        self.assertIn("autofocus", self.feld(leer, "benutzer"))


class PersonenTest(unittest.TestCase):
    """Befehle und Regeln für die Personenliste (ohne laufenden Dienst)."""

    def setUp(self):
        """Leerer Ordner für die Personenliste."""
        self.tmp = tempfile.mkdtemp()
        self.pfad = os.path.join(self.tmp, anmeldedienst.PERSONEN_DATEI)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def befehl(self, *argv, passwoerter=()):
        """Führt einen Befehl aus; getpass liefert der Reihe nach die Passwörter -> (Rückgabewert von main, Ausgabe als Text)."""
        with mock.patch("getpass.getpass", side_effect=list(passwoerter)), mock.patch("builtins.print") as ausgabe:
            r = anmeldedienst.main(list(argv), daten=self.tmp)
        return r, " ".join(str(a) for c in ausgabe.call_args_list for a in c.args)

    def personen(self) -> list:
        """Die Personenliste im Test-Ordner."""
        return anmeldedienst.personen_lesen(self.pfad)

    def test_anlegen_liste_loeschen(self):
        """Anlegen gibt die ID aus, Liste zeigt ID, Benutzer, Anzeigename, Ordner und internen Anschluss, Löschen lässt den Datenordner stehen."""
        ordner = os.path.join(self.tmp, "daten-anna")
        os.makedirs(ordner)
        with open(os.path.join(ordner, "zeiterfassung.db"), "wb") as f:
            f.write(b"x")
        r, text = self.befehl("person-anlegen", "Anna", "--anzeige", "Anna A.", ordner, "--intern", "8099", passwoerter=PW)
        self.assertEqual(r, 0)
        person = self.personen()[0]
        self.assertRegex(person["kennung"], "^" + ID + "$")
        self.assertIn(person["kennung"], text)
        self.assertEqual((person["benutzer"], person["anzeigename"], person["port"]), ("anna", "Anna A.", anmeldedienst.ERSTER_PORT))
        self.assertTrue(anmeldedienst.passwort_pruefen(person, "Geheim-12345"))
        r, text = self.befehl("liste")
        for teil in (person["kennung"], "anna", "Anna A.", ordner, "8099"):
            self.assertIn(teil, text)
        self.assertEqual(self.befehl("person-loeschen", person["kennung"])[0], 0)
        self.assertEqual(self.personen(), [])
        self.assertTrue(os.path.isfile(os.path.join(ordner, "zeiterfassung.db")))

    def test_nur_nicht_gesperrte_admins_zaehlen(self):
        """M1: Den letzten nicht gesperrten Admin trifft weder Sperren noch Löschen noch Herabstufen; einen gesperrten Admin herabstufen geht."""
        anna = anmeldedienst.person_anlegen(self.pfad, "anna", os.path.join(self.tmp, "a"), None, admin=True)["kennung"]
        ben = anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "b"), None, admin=True)["kennung"]
        anmeldedienst.sperre_setzen(self.pfad, ben, True)
        for aenderung in (lambda: anmeldedienst.rolle_setzen(self.pfad, anna, False), lambda: anmeldedienst.sperre_setzen(self.pfad, anna, True),
                          lambda: anmeldedienst.person_loeschen(self.pfad, anna, letzten_pruefen=True)):
            with self.assertRaises(anmeldedienst.LetzterAdmin):
                aenderung()
        anmeldedienst.rolle_setzen(self.pfad, ben, False)
        self.assertEqual([p.get("admin", False) for p in self.personen()], [True, False])

    def test_admin_setzen_notausgang(self):
        """M1: „admin-setzen <id|benutzer>“ macht die Person zum Admin und hebt ihre Sperre auf (wenn sich alle Admins ausgesperrt haben)."""
        anna = anmeldedienst.person_anlegen(self.pfad, "anna", os.path.join(self.tmp, "a"), None)["kennung"]
        anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "b"), None)
        merker_setzen(self.pfad, anna, gesperrt=True)
        self.assertEqual(self.befehl("admin-setzen", "ben")[0], 0)
        self.assertEqual(self.befehl("admin-setzen", anna)[0], 0)
        self.assertEqual([(p.get("admin", False), p.get("gesperrt", False)) for p in self.personen()], [(True, False), (True, False)])
        self.assertEqual(self.befehl("admin-setzen", "niemand")[0], 1)

    def test_dateisperre_zwischen_prozessen(self):
        """I2: Ein Befehl in einem eigenen Prozess wartet, solange der Dienst die Liste gerade ändert, und schreibt danach."""
        with anmeldedienst.liste_sperre(self.pfad):
            befehl = subprocess.Popen([sys.executable, DIENST_PY, "person-anlegen", "anna", os.path.join(self.tmp, "a"), "--passwort-beim-ersten-login"],
                                      env={**os.environ, "ANMELDEDIENST_DATEN": self.tmp}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            time.sleep(1.5)
            self.assertIsNone(befehl.poll())
            self.assertFalse(os.path.exists(self.pfad))
        _, fehler = befehl.communicate(timeout=60)
        self.assertEqual(befehl.returncode, 0, fehler)
        self.assertEqual([p["benutzer"] for p in self.personen()], ["anna"])
        self.assertFalse(os.path.exists(self.pfad + anmeldedienst.SPERRE_ENDUNG))

    def test_veraltete_dateisperre(self):
        """I2: Eine Sperre älter als SPERRE_ALT (abgestürzter Prozess) wird entfernt, danach geht es weiter."""
        sperre = self.pfad + anmeldedienst.SPERRE_ENDUNG
        open(sperre, "w").close()
        alt = time.time() - anmeldedienst.SPERRE_ALT - 5
        os.utime(sperre, (alt, alt))
        self.assertEqual(self.befehl("person-anlegen", "anna", os.path.join(self.tmp, "a"), "--passwort-beim-ersten-login")[0], 0)
        self.assertFalse(os.path.exists(sperre))

    def test_anzeigename_vorgabe_ist_ganzer_benutzername(self):
        """Ohne Anzeigenamen gilt der ganze Benutzername bzw. die ganze E-Mail-Adresse, auch mit 80 Zeichen."""
        lang = "b" * (anmeldedienst.BENUTZER_MAX - len("@example.org")) + "@example.org"
        self.assertEqual(self.befehl("person-anlegen", "Ben@Example.org", os.path.join(self.tmp, "b"), passwoerter=PW)[0], 0)
        self.assertEqual(self.befehl("person-anlegen", lang, os.path.join(self.tmp, "c"), passwoerter=PW)[0], 0)
        self.assertEqual([(p["benutzer"], p["anzeigename"]) for p in self.personen()], [("ben@example.org", "ben@example.org"), (lang, lang)])

    def test_benutzername_regeln(self):
        """3 bis 80 Zeichen, a-z 0-9 . _ - oder eine E-Mail-Adresse; klein gespeichert."""
        for gut in ("anna", "a.b_c-d", "ben@example.org", "x@y.de"):
            self.assertEqual(anmeldedienst.benutzer_pruefen(gut.upper()), gut)
        for falsch in ("ab", "x" * (anmeldedienst.BENUTZER_MAX + 1), "an na", "anna!", "a@b", "@example.org", "a@@b.de", "<a>@b.de", None, ""):
            with self.assertRaises(ValueError):
                anmeldedienst.benutzer_pruefen(falsch)

    def test_anzeigename_doppelt_auch_in_anderer_schreibweise(self):
        """N4: Namen, die gleich aussehen (Vollbreite, ß/ss, zusammengesetzte Umlaute), gelten als doppelt."""
        anmeldedienst.person_anlegen(self.pfad, "anna", os.path.join(self.tmp, "a"), None, anzeige="Anna Straße Ä")
        for gleich in ("ＡＮＮＡ STRASSE Ä", "anna strasse Ä"):
            with self.assertRaises(ValueError, msg=gleich):
                anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "b"), None, anzeige=gleich)

    def test_belegte_anschluesse_von_aussen(self):
        """H3: Anschlüsse laufender Dienste (auch ohne Eintrag in der Liste) vergibt das Anlegen nicht neu."""
        p = anmeldedienst.person_anlegen(self.pfad, "anna", os.path.join(self.tmp, "a"), None, belegt={anmeldedienst.ERSTER_PORT, anmeldedienst.ERSTER_PORT + 1})
        self.assertEqual(p["port"], anmeldedienst.ERSTER_PORT + 2)

    def test_ids_eindeutig(self):
        """Die ID erzeugt der Anmeldedienst als UUID4: nie doppelt und nie wiederverwendet, auch nicht nach dem Löschen (Liste „geloescht“)."""
        erste = anmeldedienst.person_anlegen(self.pfad, "anna", os.path.join(self.tmp, "a"), "Geheim-12345", runden=TEST_RUNDEN)["kennung"]
        zweite = anmeldedienst.person_anlegen(self.pfad, "ben", os.path.join(self.tmp, "b"), None)["kennung"]
        self.assertRegex(erste, "^" + ID + "$")
        anmeldedienst.person_loeschen(self.pfad, erste)
        self.assertEqual(anmeldedienst.liste_lesen(self.pfad)["geloescht"], [erste])
        neu = "00000000-0000-4000-8000-00000000beef"
        with mock.patch("uuid.uuid4", side_effect=[uuid.UUID(erste), uuid.UUID(zweite), uuid.UUID(neu)]):
            self.assertEqual(anmeldedienst.person_anlegen(self.pfad, "carl", os.path.join(self.tmp, "c"), None)["kennung"], neu)
        self.assertEqual(anmeldedienst.liste_lesen(self.pfad)["geloescht"], [erste])           # Anlegen und Ändern behalten die Liste

    def test_erste_person_wird_admin(self):
        """Die zuerst angelegte Person wird Admin, weitere nicht; mit --admin wird auch eine weitere Admin."""
        self.assertEqual(self.befehl("person-anlegen", "anna", os.path.join(self.tmp, "a"), "--passwort-beim-ersten-login")[0], 0)
        self.assertEqual(self.befehl("person-anlegen", "ben", os.path.join(self.tmp, "b"), "--passwort-beim-ersten-login")[0], 0)
        self.assertEqual(self.befehl("person-anlegen", "carl", os.path.join(self.tmp, "c"), "--passwort-beim-ersten-login", "--admin")[0], 0)
        self.assertEqual([p.get("admin", False) for p in self.personen()], [True, False, True])

    def test_anlegen_prueft_eingaben(self):
        """Ungleiche oder zu kurze Passwörter, ungültiger Benutzername, relativer oder doppelter Ordner, doppelter Benutzer werden abgelehnt."""
        ordner = os.path.join(self.tmp, "d")
        self.assertNotEqual(self.befehl("person-anlegen", "anna", ordner, passwoerter=["Geheim-12345", "geheim-124"])[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "anna", ordner, passwoerter=["kurz", "kurz"])[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "an!na", ordner, passwoerter=PW)[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "anna", "--anzeige", "<A>", ordner, passwoerter=PW)[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "anna", "relativ", passwoerter=PW)[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "anna", ordner, "--unbekannt", passwoerter=PW)[0], 0)
        self.assertEqual(self.befehl("person-anlegen", "anna", ordner, passwoerter=PW)[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "ben", ordner, passwoerter=PW)[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "ANNA", os.path.join(self.tmp, "e"), passwoerter=PW)[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "ben", "--anzeige", "ANNA", os.path.join(self.tmp, "e"), passwoerter=PW)[0], 0)
        self.assertEqual(len(self.personen()), 1)

    def test_hoechstens_20_personen(self):
        """Mehr als MAX_PERSONEN Personen gehen nicht, auch nicht per Befehl."""
        for i in range(anmeldedienst.MAX_PERSONEN):
            anmeldedienst.person_anlegen(self.pfad, f"person-{i}", os.path.join(self.tmp, str(i)), None)
        with self.assertRaises(ValueError):
            anmeldedienst.person_anlegen(self.pfad, "eine-zu-viel", os.path.join(self.tmp, "x"), None)
        self.assertEqual(len(self.personen()), anmeldedienst.MAX_PERSONEN)

    def test_passwort_beim_ersten_login(self):
        """Mit --passwort-beim-ersten-login fragt der Befehl kein Passwort ab (läuft ohne Terminal); gespeichert ist nur der Merker."""
        r, text = self.befehl("person-anlegen", "anna", os.path.join(self.tmp, "a"), "--passwort-beim-ersten-login")
        self.assertEqual(r, 0)
        person = self.personen()[0]
        self.assertTrue(person["passwort_offen"])
        self.assertNotIn("hash", person)
        self.assertFalse(anmeldedienst.passwort_pruefen(person, ""))

    def test_passwort_setzen(self):
        """Neues Passwort gilt, altes nicht mehr, ein offener Merker fällt weg; unbekannte ID ist ein Fehler."""
        kennung = anmeldedienst.person_anlegen(self.pfad, "anna", os.path.join(self.tmp, "d"), None)["kennung"]
        self.assertEqual(self.befehl("passwort-setzen", kennung, passwoerter=["Neu-Geheim-12", "Neu-Geheim-12"])[0], 0)
        person = self.personen()[0]
        self.assertTrue(anmeldedienst.passwort_pruefen(person, "Neu-Geheim-12"))
        self.assertNotIn("passwort_offen", person)
        self.assertEqual(self.befehl("passwort-setzen", kennung, passwoerter=["Neu-Geheim-22", "Neu-Geheim-22"])[0], 0)
        self.assertFalse(anmeldedienst.passwort_pruefen(self.personen()[0], "Neu-Geheim-12"))
        self.assertNotEqual(self.befehl("passwort-setzen", "p00000000", passwoerter=["Neu-Geheim-12", "Neu-Geheim-12"])[0], 0)

    def test_interner_anschluss_beim_anlegen(self):
        """--intern legt den internen Anschluss fest; ungültige oder schon belegte Anschlüsse werden abgelehnt."""
        self.assertEqual(self.befehl("person-anlegen", "anna", os.path.join(self.tmp, "a"), "--intern", "8099", passwoerter=PW)[0], 0)
        self.assertEqual(self.personen()[0]["intern"], 8099)
        self.assertNotEqual(self.befehl("person-anlegen", "ben", os.path.join(self.tmp, "b"), "--intern", "x", passwoerter=PW)[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "ben", os.path.join(self.tmp, "b"), "--intern", "8099", passwoerter=PW)[0], 0)
        self.assertNotEqual(self.befehl("person-anlegen", "ben", os.path.join(self.tmp, "b"), "--intern", str(anmeldedienst.ERSTER_PORT), passwoerter=PW)[0], 0)
        self.assertEqual(self.befehl("person-anlegen", "carla", os.path.join(self.tmp, "c"), "--intern", str(anmeldedienst.ERSTER_PORT + 1), passwoerter=PW)[0], 0)
        self.assertEqual(self.befehl("person-anlegen", "ben", os.path.join(self.tmp, "b"), passwoerter=PW)[0], 0)
        ports = [p["port"] for p in self.personen()]
        self.assertEqual(ports, [anmeldedienst.ERSTER_PORT, anmeldedienst.ERSTER_PORT + 2, anmeldedienst.ERSTER_PORT + 3])   # automatische Anschlüsse überspringen belegte interne

    def test_profile_kopieren(self):
        """Alle *.json der Vorlage landen in <ordner>/profile/; vorhandene Dateien bleiben, anderes wird nicht kopiert."""
        vorlage, ordner = os.path.join(self.tmp, "vorlage"), os.path.join(self.tmp, "daten")
        os.makedirs(vorlage)
        os.makedirs(os.path.join(ordner, "profile"))
        for name, inhalt in (("a.json", "neu"), ("b.json", "neu"), ("c.txt", "neu")):
            with open(os.path.join(vorlage, name), "w", encoding="utf-8") as f:
                f.write(inhalt)
        with open(os.path.join(ordner, "profile", "b.json"), "w", encoding="utf-8") as f:
            f.write("alt")
        anmeldedienst.profile_kopieren(vorlage, ordner)
        self.assertEqual(sorted(os.listdir(os.path.join(ordner, "profile"))), ["a.json", "b.json"])
        with open(os.path.join(ordner, "profile", "b.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "alt")
        anmeldedienst.profile_kopieren("", ordner)                     # ohne Vorlage: nichts

    def test_umgebung_des_unterprozesses(self):
        """HO_HOSTS: leer bleibt leer (keine Prüfung), sonst kommt der eigene interne Anschluss dazu; {port} ist der äußere Anschluss."""
        person = {"kennung": "p00000000", "ordner": "/daten/d", "port": 8101}
        self.assertEqual(anmeldedienst.umgebung(person, "", 8000)["HO_HOSTS"], "")
        u = anmeldedienst.umgebung(person, "zeit.example,127.0.0.1:{port}", 8000)
        self.assertEqual(u["HO_HOSTS"], "zeit.example,127.0.0.1:8000,127.0.0.1:8101")
        self.assertEqual((u["HO_DATEN"], u["HOST"], u["PORT"]), ("/daten/d", "127.0.0.1", "8101"))
        self.assertNotIn("HO_PLATTFORM", u)
        u = anmeldedienst.umgebung({**person, "intern": 8099}, "zeit.example", 8000)
        self.assertEqual(u["HO_HOSTS"], "zeit.example,127.0.0.1:8101,127.0.0.1:8099")


ABLAGE_DATEI = "/api/ablage/abgleich-00000000000000aa.zsich"
# Wege, auf denen ein Geräte-Schlüssel nie gilt (Pfadtricks): jeweils 401 mit Kopf „anmeldung“
NICHT_ABLAGE = (("GET", "/api/version"), ("PUT", "/api/tag"), ("GET", "/api/export.json"), ("GET", "/"), ("DELETE", "/api/ablage"),
                ("DELETE", "/api/ablage/koppeln"), ("DELETE", "/api/ablage/abgleich-xyz.zsich"), ("DELETE", "/api/ablage/../tag"), ("PATCH", ABLAGE_DATEI),
                ("POST", ABLAGE_DATEI), ("HEAD", ABLAGE_DATEI), ("PUT", "/api/ablage"), ("PUT", "/api/ablage/koppeln"), ("GET", "/api/ablage/koppeln"),
                ("GET", "/API/ablage"), ("GET", "/api/ablageX"), ("GET", "/api/ablage/"), ("GET", "/api/ablage/..%2Ftag"),
                ("GET", "/api/ablage/%2e%2e/tag"), ("GET", "/api/ablage/../tag"), ("GET", "/api/ablage/a/b"),
                ("GET", "/api/ablage#x"), ("GET", ABLAGE_DATEI + "/x"), ("GET", "/anmeldedienst/geraete"), ("POST", "/anmeldedienst/geraet-entfernen"),
                ("GET", "/anmeldedienst/personen"), ("POST", "/anmeldedienst/admin/sperren"), ("POST", "/anmeldedienst/name"))


class GeraeteTest(KleinBasis):
    """Geräte-Anmeldung (POST /anmeldedienst/geraet) und Geräte-Schlüssel (Authorization: Bearer) nur für die Ablage der Synchronisierung."""

    def geraet(self, benutzer, pw=None, name="Test-PC", kopf=None):
        """Meldet ein Gerät an wie die App (JSON, ohne Origin/Sec-Fetch-Site) -> (Status, Antwort als dict, Kopfzeilen als dict)."""
        status, k, text = self.anfrage("POST", "/anmeldedienst/geraet", {"benutzer": benutzer, "passwort": pw or passwort(benutzer), "name": name}, kopf)
        return status, json.loads(text or b"{}"), dict(k)

    def schluessel(self, benutzer, **angaben) -> str:
        """Neuer Geräte-Schlüssel der Person."""
        status, antwort, _ = self.geraet(benutzer, **angaben)
        self.assertEqual(status, 200, antwort)
        return antwort["schluessel"]

    def mit(self, schluessel, methode="GET", pfad=ABLAGE_DATEI, koerper=None, kopf=None, sitzung=None):
        """Anfrage mit Geräte-Schlüssel -> (Status, Kopfzeilen als dict, Körper)."""
        status, k, text = self.anfrage(methode, pfad, koerper, {"Authorization": f"Bearer {schluessel}", **(kopf or {})}, sitzung)
        return status, dict(k), text

    def geraete_von(self, sitzung) -> list:
        """GET /anmeldedienst/geraete der angemeldeten Person."""
        status, _, text = self.anfrage("GET", "/anmeldedienst/geraete", kopf=GLEICH, sitzung=sitzung)
        self.assertEqual(status, 200, text)
        return json.loads(text)["geraete"]

    def test_anmeldung_geraet(self):
        """Richtig: 200 mit Schlüssel (43 Zeichen) und ID; in der Liste nur sha256, Salz der Person, Datum. Falsch, unbekannt und ungültiger Name: 401.
        Passwort offen 401 (wie falsch), gesperrte Person 403 (erst nach richtigem Passwort), fremde Seite 403, ohne JSON 415, Gerätename ungültig 400."""
        self.starten("anna", ("dora", {"passwort": None}), "eva")
        status, antwort, kopf = self.geraet("anna", name="Laptop")
        self.assertEqual(status, 200, antwort)
        self.assertEqual(set(antwort), {"schluessel", "id"})
        self.assertRegex(antwort["schluessel"], r"^[A-Za-z0-9_-]{43}$")
        self.assertRegex(antwort["id"], r"^[0-9a-f]{32}$")
        with open(self.liste, encoding="utf-8") as f:
            self.assertNotIn(antwort["schluessel"], f.read())
        person = next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "anna")
        seit = person["geraete"][0].pop("seit")                                                                 # Datum und Uhrzeit (ZEIT_FORMAT)
        self.assertRegex(seit, "^" + time.strftime("%Y-%m-%d") + r"T\d\d:\d\d$")
        self.assertEqual(person["geraete"], [{"id": antwort["id"], "name": "Laptop", "hash": hashlib.sha256(antwort["schluessel"].encode()).hexdigest(),
                                              "salz": person["salz"], "art": "App"}])
        self.assertEqual(self.geraet(self.ids["anna"], pw=passwort("anna"))[0], 200)                               # auch mit der ID statt des Benutzernamens
        self.assertEqual(self.geraet(" ANNA ", pw=passwort("anna"))[0], 200)
        status, antwort, kopf = self.geraet("anna", pw="falsch-falsch")
        self.assertEqual((status, antwort, kopf[anmeldedienst.KOPF_DIENST]), (401, {"fehler": anmeldedienst.TEXT_FALSCH}, anmeldedienst.KOPF_ANMELDUNG))
        for unbekannt in ("niemand", "a", "<x>", "x" * 200):
            self.assertEqual(self.geraet(unbekannt)[:2], (401, {"fehler": anmeldedienst.TEXT_FALSCH}), unbekannt)
        self.assertEqual(self.geraet("dora")[0], 401)                                          # offen wie falsch: verrät nicht, dass das Konto noch frei ist
        self.assertIsNotNone(self.eintrag_von("dora").get("passwort_offen"))                  # legt nie ein Passwort fest
        merker_setzen(self.liste, self.ids["eva"], gesperrt=True)
        self.assertEqual(self.geraet("eva", pw="falsch-falsch")[0], 401)
        self.assertEqual(self.geraet("eva")[0], 403)
        self.assertEqual(self.geraet("anna", kopf={"Origin": "http://boese.example"})[0], 403)
        self.assertEqual(self.geraet("anna", kopf={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/geraet", formular(benutzer="anna", passwort=passwort("anna"), name="x"))[0], 415)
        for name in ("x" * (anmeldedienst.GERAET_NAME_MAX + 1), "<img src=x>", "", "a\nb"):
            self.assertEqual(self.geraet("anna", name=name)[0], 400, name)
        self.pf.hosts = frozenset({"zeit.example"})
        self.assertEqual(self.geraet("anna")[0], 421)

    def eintrag_von(self, benutzer) -> dict:
        """Eintrag der Person in der Liste."""
        return next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == benutzer)

    def test_anmeldung_geraet_rechnet_immer(self):
        """Timing: unbekannter Benutzer und ungültiger Name rechnen genauso einen Hash (gegen die Attrappe) wie ein falsches Passwort."""
        self.starten("anna")
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "_ableiten", wraps=anmeldedienst._ableiten) as ableiten, \
                mock.patch.object(anmeldedienst.anmelde_sitzungen, "ATTRAPPE", {**anmeldedienst.ATTRAPPE, "runden": TEST_RUNDEN}):
            for benutzer in ("anna", "niemand", "<x>"):
                ableiten.reset_mock()
                self.assertEqual(self.geraet(benutzer, pw="falsch-falsch")[0], 401)
                self.assertEqual(ableiten.call_count, 1, benutzer)

    def test_anmeldung_geraet_gesperrt(self):
        """Dieselbe Sperre wie die Anmeldung: nach GRENZE Fehlversuchen 429, auch mit richtigem Passwort; gilt auch für /anmelden.
        Ein roher Name landet nie als Schlüssel in der Sperre."""
        self.starten("anna")
        self.geraet("unbekannt-1", pw="falsch-falsch")
        self.assertNotIn("unbekannt-1", self.pf.sperre_person.eintraege)
        for _ in range(anmeldedienst.Sperre.GRENZE):
            self.assertEqual(self.geraet("anna", pw="falsch-falsch")[0], 401)
        self.assertEqual(self.geraet("anna")[0], 429)
        self.assertIsNone(self.anmelden("anna"))

    def test_passwort_geaendert_waehrend_anmeldung(self):
        """Ändert sich das Passwort zwischen Prüfung und Speichern, gibt es keinen Schlüssel: 401 mit Anmeldedienst-Kopf (nicht 400)."""
        self.starten("anna")
        echt = anmeldedienst.passwort_pruefen

        def pruefen_und_aendern(person, pw):
            """Prüft das Passwort echt und ändert es gleich danach; liefert das Ergebnis der Prüfung."""
            ok = echt(person, pw)
            anmeldedienst.passwort_setzen(self.liste, self.ids["anna"], "Neues-Passwort-1", runden=TEST_RUNDEN)
            return ok
        with mock.patch.object(anmeldedienst.anmelde_sitzungen, "passwort_pruefen", pruefen_und_aendern):
            status, antwort, kopf = self.geraet("anna")
        self.assertEqual((status, antwort, kopf.get(anmeldedienst.KOPF_DIENST)), (401, {"fehler": anmeldedienst.TEXT_FALSCH}, anmeldedienst.KOPF_ANMELDUNG))
        self.assertEqual(self.eintrag_von("anna").get("geraete", []), [])

    def test_verlaengerung_gilt_nur_fuer_ihre_anfrage(self):
        """Der Merker der Verlängerung beginnt in jeder Anfrage leer: ein alter Wert (z. B. bei Keep-Alive) schickt nie ein Sitzungs-Cookie mit."""
        self.starten("anna")
        handler = self.pf.httpd.RequestHandlerClass
        handler._verlaengert = (99, "x")
        try:
            kopf = self.anfrage("GET", "/health")[1]
        finally:
            del handler._verlaengert
        self.assertNotIn(anmeldedienst.SITZUNG_COOKIE, AnmeldedienstTest.kekse(kopf))

    def test_hoechstens_zehn_geraete(self):
        """Je Person höchstens GERAETE_MAX: das älteste fällt weg und sein Schlüssel gilt nicht mehr."""
        self.starten("anna")
        schluessel = [self.schluessel("anna", name=f"G{i}") for i in range(anmeldedienst.GERAETE_MAX + 1)]
        self.assertEqual(len(self.eintrag_von("anna")["geraete"]), anmeldedienst.GERAETE_MAX)
        self.assertEqual(self.mit(schluessel[0])[0], 401)
        self.assertEqual(self.mit(schluessel[-1])[0], 200)

    def test_ablage_name_wie_app(self):
        """Der Anmeldedienst lässt genau die Dateinamen durch, die die App für die Synchronisierung kennt."""
        from daten import sicherung
        self.assertEqual(anmeldedienst.ABLAGE_DATEI.pattern, "/api/ablage/" + sicherung.SYNC_NAME.pattern)

    def test_bearer_nur_ablage(self):
        """Der Schlüssel gilt nur für GET /api/ablage, GET, PUT und DELETE /api/ablage/<Sync-Datei>; alles andere 401 (Kopf anmeldung), auch mit Pfadtricks.
        Authorization und Cookie kommen beim Dienst nicht an, keine Personen-Köpfe. Falscher Schlüssel: 401 geraet-ungueltig. Host-Prüfung gilt."""
        self.starten("anna")
        s = self.schluessel("anna")
        status, kopf, text = self.mit(s, pfad="/api/ablage", kopf={"Cookie": "ho_demo=1"})
        self.assertEqual(status, 200, text)
        antwort = json.loads(text)
        self.assertEqual((antwort["methode"], antwort["authorization"], antwort["cookie"]), ("GET", None, None))
        self.assertNotIn(anmeldedienst.PERSON_KOPF, kopf)
        self.assertEqual(json.loads(self.mit(s)[2])["methode"], "GET")
        self.assertEqual(json.loads(self.mit(s, "PUT", koerper={"daten": ""})[2])["methode"], "PUT")
        self.assertEqual(json.loads(self.mit(s, "DELETE", koerper={"nachweis": ""})[2])["methode"], "DELETE")   # seit 22.11.2026: Gerät entfernen
        self.assertEqual(self.anfrage("DELETE", ABLAGE_DATEI, {"nachweis": ""})[0], 401)                    # ohne Schlüssel nie
        self.assertEqual(self.mit(s, pfad="/api/ablage?x=1")[0], 200)                         # Abfrage geht roh an die App
        self.assertEqual(self.mit(s, pfad="//api/ablage")[0], 200)                            # http.server macht daraus /api/ablage, für Prüfung und Dienst gleich
        for methode, pfad in NICHT_ABLAGE:
            status, kopf, _ = self.mit(s, methode, pfad, {})
            self.assertEqual((status, kopf.get(anmeldedienst.KOPF_DIENST)), (401, anmeldedienst.KOPF_ANMELDUNG), (methode, pfad))
        for falsch in ("x" * 43, "", s + "x", f"{s} {s}"):
            status, kopf, _ = self.mit(falsch)
            self.assertEqual((status, kopf.get(anmeldedienst.KOPF_DIENST)), (401, anmeldedienst.KOPF_GERAET_UNGUELTIG), falsch)
        self.assertEqual(self.anfrage("GET", ABLAGE_DATEI, kopf={"Authorization": f"Basic {s}"})[0], 401)
        self.pf.hosts = frozenset({"zeit.example"})
        self.assertEqual(self.mit(s)[0], 421)

    def test_sitzung_gewinnt_bearer_oeffnet_keine_admin_wege(self):
        """Gültige Sitzung gewinnt, der Schlüssel wird dann nicht beachtet; Schlüssel mit fremdem oder abgelaufenem Cookie öffnet keinen Admin-Weg.
        Eine Authorization-Zeile geht auch mit Sitzung nicht an den Dienst."""
        self.starten("anna", "ben")
        a, s_b = self.anmelden("anna"), self.schluessel("ben")
        antwort = json.loads(self.mit("falsch", pfad="/api/x", sitzung=a)[2])
        self.assertEqual((antwort["daten"], antwort["authorization"]), (os.path.join(self.tmp, "daten-anna"), None))
        self.assertEqual(json.loads(self.mit(s_b, sitzung=a)[2])["daten"], os.path.join(self.tmp, "daten-anna"))
        for weg in ("/anmeldedienst/admin/sperren", "/anmeldedienst/admin/loeschen"):
            status, kopf, _ = self.mit(s_b, "POST", weg, {"id": self.ids["anna"], "gesperrt": True}, GLEICH, sitzung="abgelaufen")
            self.assertEqual((status, kopf.get(anmeldedienst.KOPF_DIENST)), (401, anmeldedienst.KOPF_ANMELDUNG), weg)
        self.assertFalse(self.eintrag_von("anna").get("gesperrt"))

    def test_grosser_put_mit_schluessel(self):
        """PUT über 64 KB geht mit gültigem Schlüssel ganz zum Dienst; ohne oder mit falschem Schlüssel gilt die Grenze ohne Sitzung (413)."""
        self.starten("anna")
        s = self.schluessel("anna")
        koerper = json.dumps({"daten": "x" * (anmeldedienst.OHNE_SITZUNG_MAX + 40_000)}).encode()
        kopf = {"Content-Type": "application/json"}
        status, _, text = self.mit(s, "PUT", koerper=koerper, kopf=kopf)
        self.assertEqual((status, json.loads(text)["laenge"]), (200, len(koerper)))
        self.assertEqual(self.anfrage("PUT", ABLAGE_DATEI, koerper, kopf)[0], 413)
        self.assertEqual(self.mit("y" * 43, "PUT", koerper=koerper, kopf=kopf)[0], 413)
        v = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)        # 1 MB angekündigt, falscher Schlüssel: 413 vor dem Lesen
        try:
            v.putrequest("PUT", ABLAGE_DATEI)
            for n, w in {"Authorization": "Bearer " + "y" * 43, "Content-Type": "application/json", "Content-Length": str(1024 * 1024)}.items():
                v.putheader(n, w)
            v.endheaders()
            self.assertEqual(v.getresponse().status, 413)
        finally:
            v.close()

    def test_sperre_waehrend_upload(self):
        """Wird die Person gesperrt, während ihr Körper noch kommt, geht die Anfrage nicht mehr an den Dienst (401)."""
        self.starten("anna", "ben")
        s, lesen = self.schluessel("ben"), anmeldedienst.Handler._lesen

        def langsam(handler, laenge):
            """Sperrt die Person, bevor der Körper gelesen wird, und liest ihn dann echt."""
            self.pf.sperren(self.ids["ben"], True)
            return lesen(handler, laenge)
        with mock.patch.object(anmeldedienst.Handler, "_lesen", langsam):
            status, kopf, _ = self.mit(s, "PUT", koerper={"daten": ""})
        self.assertEqual((status, kopf.get(anmeldedienst.KOPF_DIENST)), (401, anmeldedienst.KOPF_GERAET_UNGUELTIG))

    def test_schluessel_nach_passwort_sperre_loeschen_ungueltig(self):
        """Neues Passwort, Zurücksetzen, Sperre (auch nach dem Entsperren) und Löschen machen alle Schlüssel der Person ungültig."""
        self.starten("anna", "ben", "carl", "dora")
        s = {b: self.schluessel(b) for b in ("ben", "carl", "dora")}
        anmeldedienst.passwort_setzen(self.liste, self.ids["ben"], "Neues-Passwort-1", runden=TEST_RUNDEN)
        self.assertEqual(self.mit(s["ben"])[0], 401)
        self.pf.passwort_zuruecksetzen(self.ids["dora"])
        self.assertEqual(self.mit(s["dora"])[0], 401)
        self.assertEqual(self.mit(s["carl"])[0], 200)
        self.pf.sperren(self.ids["carl"], True)
        self.assertEqual(self.mit(s["carl"])[0], 401)
        self.pf.sperren(self.ids["carl"], False)
        self.assertEqual(self.mit(s["carl"])[0], 401)
        neu = self.schluessel("carl")
        self.pf.loeschen(self.ids["carl"])
        self.assertEqual(self.mit(neu)[0], 401)

    def test_geraete_liste_und_entfernen(self):
        """GET /anmeldedienst/geraete zeigt die eigenen (ohne hash/salz); entfernen geht für eigene, für fremde nur als Admin (sonst 403).
        Fremde Seite 403, ohne JSON 415. Die Admin-Liste zählt die Geräte."""
        self.starten("anna", "ben")
        a, b = self.anmelden("anna"), self.anmelden("ben")
        s_b = self.schluessel("ben", name="Handy")
        geraete = self.geraete_von(b)
        self.assertEqual([g["name"] for g in geraete], ["Handy"])
        self.assertRegex(geraete[0]["seit"], "^" + time.strftime("%Y-%m-%d") + r"T\d\d:\d\d$")
        self.assertEqual(set(geraete[0]), {"id", "name", "seit"})
        self.assertNotIn(b"hash", self.anfrage("GET", "/anmeldedienst/geraete", kopf=GLEICH, sitzung=b)[2])
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/geraete", kopf=GLEICH)[0], 401)
        self.assertEqual(self.anfrage("GET", "/anmeldedienst/geraete", kopf={"Sec-Fetch-Site": "cross-site"}, sitzung=b)[0], 403)
        self.assertEqual(self.geraete_von(a), [])
        weg, gid = "/anmeldedienst/geraet-entfernen", geraete[0]["id"]
        self.assertEqual(self.anfrage("POST", weg, {"id": gid}, GLEICH, a)[0], 400)            # nicht annas Gerät
        status, _, text = self.anfrage("GET", "/anmeldedienst/personen", kopf=GLEICH, sitzung=a)
        self.assertEqual([p["geraete"] for p in json.loads(text)["personen"]], [0, 1])
        self.assertNotIn(b"hash", text)
        s_a = self.schluessel("anna")
        a_id = self.geraete_von(a)[0]["id"]
        self.assertEqual(self.anfrage("POST", weg, {"id": a_id, "kennung": self.ids["anna"]}, GLEICH, b)[0], 403)
        self.assertEqual(self.anfrage("POST", weg, {"id": gid}, {"Origin": "http://boese.example"}, b)[0], 403)
        self.assertEqual(self.anfrage("POST", weg, {"id": gid}, {"Sec-Fetch-Site": "cross-site"}, b)[0], 403)
        self.assertEqual(self.anfrage("POST", weg, json.dumps({"id": gid}).encode(), {**GLEICH, "Content-Type": "text/plain"}, b)[0], 415)
        for falsch in ("../x", 5, None):
            self.assertEqual(self.anfrage("POST", weg, {"id": falsch}, GLEICH, b)[0], 400, falsch)
        self.assertEqual(self.anfrage("POST", weg, {"id": gid}, GLEICH, b)[0], 200)
        self.assertEqual(self.mit(s_b)[0], 401)
        s_b = self.schluessel("ben")
        self.assertEqual(self.anfrage("POST", weg, {"id": self.geraete_von(b)[0]["id"], "kennung": self.ids["ben"]}, GLEICH, a)[0], 200)
        self.assertEqual((self.mit(s_b)[0], self.mit(s_a)[0]), (401, 200))

    def test_falsche_schluessel_sperren_adresse_nicht(self):
        """Viele falsche Schlüssel zählen nicht in die Sperre je Adresse und lesen die Liste nicht je Anfrage; danach geht die Anmeldung."""
        self.starten("anna")
        self.schluessel("anna")
        self.assertEqual(self.mit("z" * 43)[0], 401)                                          # baut die Liste der Schlüssel im Speicher
        with mock.patch.object(anmeldedienst.anmelde_grund, "liste_lesen", wraps=anmeldedienst.liste_lesen) as lesen:
            for i in range(anmeldedienst.ADRESSE_GRENZE + 5):
                self.assertEqual(self.mit(f"{i:043d}")[0], 401)
        self.assertEqual(lesen.call_count, 0)
        self.assertEqual(self.pf.sperre_adresse.eintraege, {})
        self.assertTrue(self.anmelden("anna"))


class SitzungDateiTest(KleinBasis):
    """Sitzungen überleben einen Neustart (sitzungen.json neben der Liste, nur sha256 des Cookie-Werts) und verlängern sich gleitend."""

    def neu_starten(self):
        """Beendet den Anmeldedienst und startet einen neuen auf demselben Ordner (wie ein Neustart des Containers)."""
        self.pf.beenden()
        self.pf = None
        self.starten()

    def datei(self) -> str:
        """Pfad der Sitzungsdatei."""
        return os.path.join(os.path.dirname(self.liste), anmeldedienst.SITZUNGEN_DATEI)

    def eintraege(self) -> dict:
        """Inhalt der Sitzungsdatei."""
        with open(self.datei(), encoding="utf-8") as f:
            return json.load(f)

    @staticmethod
    def h(wert: str) -> str:
        """sha256 eines Cookie-Werts."""
        return hashlib.sha256(wert.encode()).hexdigest()

    def test_ueberlebt_neustart_ohne_cookie_wert(self):
        """Sitzung gilt nach dem Neustart weiter; die Datei kennt nur den sha256 des Werts. Abmelden entfernt sie auch aus der Datei."""
        self.starten("anna")
        a = self.anmelden("anna")
        with open(self.datei(), encoding="utf-8") as f:
            self.assertNotIn(a, f.read())
        self.assertEqual(set(self.eintraege()), {self.h(a)})
        if os.name == "posix":
            self.assertEqual(os.stat(self.datei()).st_mode & 0o777, 0o600)
        self.neu_starten()
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=a)[0], 200)
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=self.h(a))[0], 401)          # der Hash selbst ist kein Zugang
        self.anfrage("POST", "/abmelden", {}, GLEICH, a)
        self.assertEqual(self.eintraege(), {})
        self.neu_starten()
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=a)[0], 401)

    def test_widerruf_nach_neustart(self):
        """Abgelaufene fallen beim Laden weg; gesperrte Person und neues Passwort per Befehl (anderer Prozess) gelten nach dem Neustart nicht.
        Zurücksetzen durch den Admin entfernt die Sitzung aus der Datei."""
        self.starten("anna", "ben", "carl", "dora")
        a, b, c, d = (self.anmelden(n) for n in ("anna", "ben", "carl", "dora"))
        daten = self.eintraege()
        daten[self.h(a)]["ablauf"] = time.time() - 1
        anmeldedienst.liste_schreiben(self.datei(), daten)
        merker_setzen(self.liste, self.ids["ben"], gesperrt=True)
        anmeldedienst.passwort_setzen(self.liste, self.ids["dora"], "Neues-Passwort-1", runden=TEST_RUNDEN)
        self.neu_starten()
        self.assertNotIn(self.h(a), self.pf.sitzungen)
        for wert, status in ((a, 401), (b, 401), (c, 200), (d, 401)):
            self.assertEqual(self.anfrage("GET", "/api/x", sitzung=wert)[0], status)
        self.pf.passwort_zuruecksetzen(self.ids["carl"])
        self.assertNotIn(self.h(c), self.eintraege())

    def test_grenze_je_person_beim_laden(self):
        """Stehen mehr als SITZUNGEN_JE_PERSON Sitzungen einer Person in der Datei, bleiben beim Laden nur die neuesten."""
        self.starten("anna")
        self.anmelden("anna")
        eintrag = next(iter(self.eintraege().values()))
        daten = {f"{i:064x}": {**eintrag, "ablauf": eintrag["ablauf"] - 100 + i} for i in range(anmeldedienst.SITZUNGEN_JE_PERSON + 5)}
        anmeldedienst.liste_schreiben(self.datei(), daten)
        self.neu_starten()
        self.assertEqual(sorted(self.pf.sitzungen), sorted(daten)[5:])

    def test_kaputte_datei_ist_leer(self):
        """Eine kaputte Sitzungsdatei bringt den Anmeldedienst nicht zum Absturz; Anmelden geht danach."""
        self.starten("anna")
        for inhalt in ("{kaputt", "[1, 2]", '{"x": 5}', '{"x": {"kennung": 1}}', '{"x": {"kennung": "a", "salz": "b", "ablauf": "c", "beginn": 1}}'):
            with open(self.datei(), "w", encoding="utf-8") as f:
                f.write(inhalt)
            self.neu_starten()
            self.assertEqual(self.pf.sitzungen, {}, inhalt)
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=self.anmelden("anna"))[0], 200)

    def test_gleitende_verlaengerung(self):
        """Eine frische Sitzung schickt kein neues Cookie. Ist die letzte Verlängerung über einen Tag her, gilt sie wieder SITZUNG_DAUER ab jetzt,
        das Cookie kommt mit neuem Max-Age (auch auf eigenen Seiten) und die Datei wird geschrieben; die nächste Anfrage verlängert nicht noch einmal.
        Nie über SITZUNG_HOECHSTENS ab der Anmeldung hinaus."""
        self.starten("anna")
        a = self.anmelden("anna")
        s = self.h(a)
        self.assertNotIn(anmeldedienst.SITZUNG_COOKIE, AnmeldedienstTest.kekse(self.anfrage("GET", "/api/x", sitzung=a)[1]))
        alt = time.time() + anmeldedienst.SITZUNG_DAUER - 2 * anmeldedienst.VERLAENGERN_NACH
        kennung, salz, _, beginn = self.pf.sitzungen[s]
        self.pf.sitzungen[s] = (kennung, salz, alt, beginn)
        keks = AnmeldedienstTest.kekse(self.anfrage("GET", "/api/x", sitzung=a)[1])[anmeldedienst.SITZUNG_COOKIE]
        self.assertIn(f"Max-Age={anmeldedienst.SITZUNG_DAUER}", keks)
        self.assertTrue(keks.startswith(f"{anmeldedienst.SITZUNG_COOKIE}={a};"))
        self.assertIn("HttpOnly", keks)
        self.assertGreater(self.pf.sitzungen[s][2], alt + anmeldedienst.VERLAENGERN_NACH)
        self.assertGreater(self.eintraege()[s]["ablauf"], alt + anmeldedienst.VERLAENGERN_NACH)
        self.assertNotIn(anmeldedienst.SITZUNG_COOKIE, AnmeldedienstTest.kekse(self.anfrage("GET", "/api/x", sitzung=a)[1]))
        self.pf.sitzungen[s] = (kennung, salz, alt, beginn)
        self.assertIn(anmeldedienst.SITZUNG_COOKIE, AnmeldedienstTest.kekse(self.anfrage("GET", "/anmeldedienst/geraete", kopf=GLEICH, sitzung=a)[1]))
        jetzt = time.time()
        self.pf.sitzungen[s] = (kennung, salz, jetzt + 86400, jetzt - anmeldedienst.SITZUNG_HOECHSTENS + 5 * 86400)
        keks = AnmeldedienstTest.kekse(self.anfrage("GET", "/api/x", sitzung=a)[1])[anmeldedienst.SITZUNG_COOKIE]
        self.assertAlmostEqual(self.pf.sitzungen[s][2], self.pf.sitzungen[s][3] + anmeldedienst.SITZUNG_HOECHSTENS, delta=1)
        self.assertNotIn(f"Max-Age={anmeldedienst.SITZUNG_DAUER}", keks)
        self.pf.sitzungen[s] = (kennung, salz, jetzt + 86400, jetzt - anmeldedienst.SITZUNG_HOECHSTENS - 1)   # länger als 90 Tage her: ungültig
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=a)[0], 401)


# Eigene Wege des Dienstes (Methode, Weg); seit 14.12.2026 nur unter /anmeldedienst/… (Entscheidung des Entwicklers, ohne Brücke)
WEGE = (("POST", "/anmeldedienst/name"), ("POST", "/anmeldedienst/benutzer"),
              ("GET", "/anmeldedienst/personen"),
              ("POST", "/anmeldedienst/selbst-loeschen"), ("POST", "/anmeldedienst/geraet"),
              ("GET", "/anmeldedienst/geraete"), ("POST", "/anmeldedienst/geraet-entfernen"),
              ("POST", "/anmeldedienst/admin/loeschen"),
              ("POST", "/anmeldedienst/admin/papierkorb/leeren"),
              ("POST", "/anmeldedienst/admin/papierkorb/zurueck"),
              ("POST", "/anmeldedienst/admin/passwort-zuruecksetzen"),
              ("POST", "/anmeldedienst/admin/sperren"),
              ("POST", "/anmeldedienst/admin/neu-anlegen"), ("POST", "/anmeldedienst/admin/rolle"),
              ("POST", "/anmeldedienst/mail"), ("POST", "/anmeldedienst/admin/mail"),
              ("POST", "/anmeldedienst/admin/test-mail"),                    # N15
              ("POST", "/anmeldedienst/admin/smtp"),                              # N15c
              ("POST", "/anmeldedienst/admin/smtp/passwort-entfernen"),
              ("POST", "/anmeldedienst/admin/smtp/aus"),
              ("GET", "/anmeldedienst/sitzungen"), ("POST", "/anmeldedienst/sitzung-beenden"),   # Z5
              ("POST", "/anmeldedienst/sitzungen-beenden"),
              ("POST", "/anmeldedienst/admin/sitzungen-beenden"),
              ("POST", "/anmeldedienst/admin/passwort-regeln"),                # Z9
              ("POST", "/anmeldedienst/admin/anmeldesperre-aufheben"),   # Z10
              ("POST", "/anmeldedienst/admin/einladung"))                  # Sicherheit Punkt 14
CSS = "/anmeldedienst.css"
OHNE_SITZUNG_WEG = "/anmeldedienst/geraet"                 # der einzige eigene Weg ohne Sitzung (Geräte-Anmeldung)
NUR_ADMIN = tuple(w for w in WEGE if "/admin/" in w[1] or w[1].endswith("/personen"))
KOPF_NEU = "X-Zeiterfassung-Anmeldedienst"
FREMD = {"Sec-Fetch-Site": "cross-site"}
UMGEBUNG_ENDUNGEN = {"DATEN", "APP", "PERSONEN", "PROFILE", "SICHER", "INTERN_HOST", "INTERN_TOKEN", "UEBERNAHME", "PAPIERKORB", "PROXY", "NUR_HTTPS"}
# N15c: den E-Mail-Versand richtet nur die Verwaltung ein, nie die Umgebung


def ohne_dienst_umgebung(**werte) -> dict:
    """Die Umgebung des Tests ohne geerbte ANMELDEDIENST_*, dazu werte (für mock.patch.dict mit clear=True)."""
    return {**{k: v for k, v in os.environ.items() if not k.startswith("ANMELDEDIENST_")}, **werte}


class WegeTest(KleinBasis):
    """Die eigenen Wege unter /anmeldedienst/… mit ihren Schutzregeln; an jeder 401 steht der Kopf des Dienstes."""

    def einmal(self, methode, weg, **angaben) -> tuple:
        """Anfrage an weg; eine 401 trägt den Kopf des Dienstes -> (Status, Kopf als dict, Körper)."""
        status, kopf, text = self.anfrage(methode, weg, **angaben)
        kopf = dict(kopf)
        if status == 401:
            self.assertIsNotNone(kopf.get(KOPF_NEU), weg)
        return status, kopf, text

    def fehler_ohne_details(self, text, weg) -> None:
        """Eine Fehlerantwort hat genau den Schlüssel „fehler“ und nennt keine Pfade."""
        antwort = json.loads(text)
        self.assertEqual(set(antwort), {"fehler"}, weg)
        self.assertNotIn(self.tmp, antwort["fehler"], weg)

    def test_ohne_sitzung_401_mit_kopf(self):
        """Ohne Sitzung: alle Sitzungswege 401 mit dem Kopf „anmeldung“; die Geräte-Anmeldung ohne Angaben antwortet ohne Details.
        Ein mitgeschickter Kopf öffnet nichts."""
        self.starten("anna")
        for methode, neu in WEGE:
            status, kopf, text = self.einmal(methode, neu, koerper={}, kopf=GLEICH)
            if neu != OHNE_SITZUNG_WEG:
                self.assertEqual((status, kopf.get(KOPF_NEU)), (401, "anmeldung"), neu)
            self.fehler_ohne_details(text, neu)
        self.assertEqual(self.anfrage("GET", "/api/version", kopf={KOPF_NEU: "anmeldung"})[0], 401)

    def test_fremde_seite_ohne_json_und_kein_admin(self):
        """Mit Sitzung: fremde Seite 403 auf allen 14 Wegen, ohne JSON-Kopf 415 auf allen 12 POST-Wegen, kaputtes JSON gleich wie alt,
        wer kein Admin ist 403 auf der Liste und den Admin-Wegen."""
        self.starten("anna", "ben")
        a, b = self.anmelden("anna"), self.anmelden("ben")
        for methode, neu in WEGE:
            status, _, text = self.einmal(methode, neu, koerper={}, kopf=FREMD, sitzung=a)
            self.assertEqual(status, 403, neu)
            self.fehler_ohne_details(text, neu)
            if methode == "POST":
                self.assertEqual(self.einmal(methode, neu, koerper=b"{}", kopf=GLEICH, sitzung=a)[0], 415, neu)
                kaputt = self.einmal(methode, neu, koerper=b"{kaputt", kopf={**GLEICH, "Content-Type": "application/json"}, sitzung=a)
                self.fehler_ohne_details(kaputt[2], neu)
        for methode, neu in NUR_ADMIN:
            self.assertEqual(self.einmal(methode, neu, koerper={}, kopf=GLEICH, sitzung=b)[0], 403, neu)

    def test_get_auf_post_weg_und_unbekannte_wege(self):
        """GET auf einen POST-Weg: mit Sitzung an den Dienst der Person, ohne Sitzung 303 auf /anmelden. Wege, die nicht in der Tabelle stehen,
        gehen mit Sitzung an den Dienst (keine Vorsilben-Regel), ohne Sitzung wie jeder fremde Weg (POST 401, GET 303)."""
        self.starten("anna")
        a = self.anmelden("anna")
        for methode, neu in WEGE:
            if methode == "POST":
                status, kopf, _ = self.einmal("GET", neu, sitzung=a)
                self.assertEqual((status, anmeldedienst.PERSON_KOPF in kopf), (200, True), neu)
                status, kopf, _ = self.einmal("GET", neu)
                self.assertEqual((status, kopf.get("Location")), (303, "/anmelden"), neu)
        for weg in ("/anmeldedienst/unbekannt", "/anmeldedienst/admin/unbekannt", "/anmeldedienst/name/", "/anmeldedienst"):
            status, kopf, _ = self.anfrage("POST", weg, {}, GLEICH, sitzung=a)
            self.assertEqual((status, anmeldedienst.PERSON_KOPF in dict(kopf)), (200, True), weg)
        fremd = self.anfrage("POST", "/fremd/weg", {}, GLEICH)[::2]
        self.assertEqual(fremd[0], 401)
        for weg in ("/Anmeldedienst/name", "//anmeldedienst/name", "/anmeldedienstX/name", "/anmeldedienst/../anmeldedienst/name", "/anmeldedienst.cssX"):
            self.assertEqual(self.anfrage("POST", weg, {}, GLEICH)[::2], fremd, weg)
            status, kopf, _ = self.anfrage("GET", weg)
            self.assertEqual((status, dict(kopf).get("Location")), (303, "/anmelden"), weg)

    def test_neue_wege_wirken(self):
        """Unter dem neuen Weg: Name ändern, Geräte-Anmeldung, Geräteliste, Gerät entfernen (danach beide Köpfe „geraet-ungueltig“), Admin sperrt.
        Ein Geräte-Schlüssel öffnet keinen Weg des Dienstes."""
        self.starten("anna", "ben")
        a = self.anmelden("anna")
        status, _, text = self.anfrage("POST", "/anmeldedienst/name", {"name": "Anna A"}, GLEICH, sitzung=a)
        self.assertEqual((status, json.loads(text)), (200, {"ok": True, "name": "Anna A"}))
        falsch = {"benutzer": "anna", "passwort": "falsch-falsch", "name": "Laptop"}
        self.assertEqual(self.einmal("POST", "/anmeldedienst/geraet", koerper=falsch)[1].get(KOPF_NEU), "anmeldung")
        status, _, text = self.anfrage("POST", "/anmeldedienst/geraet", {"benutzer": "anna", "passwort": passwort("anna"), "name": "Laptop"})
        self.assertEqual(status, 200, text)
        geraet = json.loads(text)
        traeger = {"Authorization": "Bearer " + geraet["schluessel"]}
        self.assertEqual(self.anfrage("GET", "/api/ablage", kopf=traeger)[0], 200)
        for methode, neu in WEGE:
            status, kopf, _ = self.anfrage(methode, neu, {}, {**GLEICH, **traeger})
            self.assertEqual((status, dict(kopf).get(KOPF_NEU)), (401, "anmeldung"), neu)
        status, _, text = self.anfrage("GET", "/anmeldedienst/geraete", kopf=GLEICH, sitzung=a)
        self.assertEqual([g["id"] for g in json.loads(text)["geraete"]], [geraet["id"]])
        self.assertEqual(self.anfrage("POST", "/anmeldedienst/geraet-entfernen", {"id": geraet["id"]}, GLEICH, sitzung=a)[0], 200)
        status, kopf, _ = self.anfrage("GET", "/api/ablage", kopf=traeger)
        self.assertEqual((status, dict(kopf).get(KOPF_NEU)), (401, "geraet-ungueltig"))
        status, _, text = self.anfrage("POST", "/anmeldedienst/admin/sperren", {"id": self.ids["ben"], "gesperrt": True}, GLEICH, sitzung=a)
        self.assertEqual((status, json.loads(text)), (200, {"ok": True}))
        self.assertTrue(next(p for p in anmeldedienst.personen_lesen(self.liste) if p["benutzer"] == "ben").get("gesperrt"))

    def test_css_und_seiten_verlinken_es(self):
        """GET /anmeldedienst.css ohne Sitzung: 200 text/css. Die Seiten verlinken es."""
        self.starten("anna")
        status, kopf, _ = self.einmal("GET", CSS)
        self.assertEqual((status, kopf["Content-Type"].split(";")[0]), (200, "text/css"))
        self.assertIn('href="/anmeldedienst.css"', self.anfrage("GET", "/anmelden")[2].decode())

    def test_anmeldeseite_hell_und_dunkel_wie_das_system(self):
        """Entscheidung des Entwicklers 05.12.2026: Die App folgt ab Werk dem System (Automatisch); die Anmeldeseite ebenso."""
        self.starten("anna")
        css = self.anfrage("GET", "/anmeldedienst.css")[2].decode()
        self.assertIn("@media (prefers-color-scheme: dark)", css)
        self.assertIn("color-scheme: light dark;", css)
        self.assertIn('<meta name="color-scheme" content="light dark">', self.anfrage("GET", "/anmelden")[2].decode())

    def test_dienst_setzt_den_kopf_nicht(self):
        """Schickt der Dienst einer Person den Kopf des Anmeldedienstes, kommt er beim Browser nicht an."""
        with open(self.app, encoding="utf-8") as f:
            ersatz = f.read()
        mit_koepfen = ersatz.replace("self.send_response(200)\n", f'self.send_response(200)\n        self.send_header("{KOPF_NEU}", "x")\n')
        self.assertNotEqual(mit_koepfen, ersatz)
        with open(self.app, "w", encoding="utf-8") as f:
            f.write(mit_koepfen)
        self.starten("anna")
        status, kopf, _ = self.anfrage("GET", "/api/version", sitzung=self.anmelden("anna"))
        self.assertEqual(status, 200)
        self.assertFalse({KOPF_NEU.lower()} & {n.lower() for n, _ in kopf})


class UmgebungTest(unittest.TestCase):
    """umgebung_wert: ANMELDEDIENST_<endung>, sonst die Vorgabe; andere Vorsilben liest der Dienst nicht (seit 14.12.2026)."""

    def wert(self, endung, vorgabe="vorgabe", **umgebung) -> str:
        """umgebung_wert in einer Umgebung nur mit umgebung."""
        with mock.patch.dict(os.environ, ohne_dienst_umgebung(**umgebung), clear=True):
            return anmeldedienst.umgebung_wert(endung, vorgabe)

    def test_gesetzt_oder_vorgabe(self):
        self.assertEqual(self.wert("PROXY", ANMELDEDIENST_PROXY="neu-wert"), "neu-wert")
        self.assertEqual(self.wert("PROXY"), "vorgabe")
        self.assertEqual(self.wert("INTERN_HOST", anmeldedienst.INTERN_HOST, ANMELDEDIENST_INTERN_HOST=""), anmeldedienst.INTERN_HOST)

    def test_fremde_vorsilbe_zaehlt_nicht(self):
        """Ein Name mit anderer Vorsilbe und gleicher Endung (etwa die alte vor dem 14.12.2026) wird nicht gelesen."""
        alt = os.path.splitext(anmeldedienst.PERSONEN_DATEI_ALT)[0].upper() + "_PROXY"
        self.assertEqual(self.wert("PROXY", **{alt: "fremd", "ANMELDEDIENSTPROXY": "fremd"}), "vorgabe")

    def test_alle_namen_ueber_umgebung_wert(self):
        """Im Dienst liest nur umgebung_wert die Umgebung der Namen in UMGEBUNG_ENDUNGEN, für jeden genau eine Endung."""
        quelle = ""
        for pfad in glob.glob(os.path.join(WURZEL, "anmeldedienst", "*.py")):   # alle Teile des Dienstes
            with open(pfad, encoding="utf-8") as f:
                quelle += f.read()
        self.assertNotRegex(quelle, r"environ(\.get\(|\[)\s*[\"']ANMELDEDIENST_")
        self.assertEqual(set(re.findall(r'umgebung_wert\("(\w+)"', quelle)), UMGEBUNG_ENDUNGEN)


class PersonenDateiTest(unittest.TestCase):
    """Personenliste anmeldedienst.json; eine Liste unter altem Namen wird einmal umbenannt; Befehlszeile und Dienst wählen dieselbe Datei; beide da: kein Start."""

    def setUp(self):
        """Leerer Datenordner."""
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.neu, self.alt = os.path.join(self.tmp, "anmeldedienst.json"), os.path.join(self.tmp, anmeldedienst.PERSONEN_DATEI_ALT)

    def anlegen(self, pfad, benutzer="anna") -> None:
        """Eine Person direkt in die Datei pfad."""
        anmeldedienst.person_anlegen(pfad, benutzer, os.path.join(self.tmp, "daten-" + benutzer), passwort(benutzer), port=frei(), runden=TEST_RUNDEN)

    def befehl(self, *argv, **umgebung) -> tuple:
        """main(argv) mit diesem Datenordner (ANMELDEDIENST_DATEN) -> (Rückgabe, stdout, stderr)."""
        aus, fehler = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, ohne_dienst_umgebung(ANMELDEDIENST_DATEN=self.tmp, **umgebung), clear=True), \
                contextlib.redirect_stdout(aus), contextlib.redirect_stderr(fehler):
            return anmeldedienst.main(list(argv)), aus.getvalue(), fehler.getvalue()

    def dienst_liste(self) -> str:
        """Welche Datei der Dienst für diesen Ordner liest."""
        pf = anmeldedienst.Anmeldedienst(self.tmp, host="127.0.0.1", port=0)
        pf.httpd.server_close()
        return pf.liste

    def test_wahl_der_datei(self):
        """Keine Datei: die neue; nur neu: neu. Die Konstante trägt den neuen Namen."""
        self.assertEqual(anmeldedienst.PERSONEN_DATEI, "anmeldedienst.json")
        self.assertEqual((anmeldedienst.personen_datei(self.tmp), self.dienst_liste()), (self.neu, self.neu))
        self.anlegen(self.neu)
        self.assertEqual((anmeldedienst.personen_datei(self.tmp), self.dienst_liste()), (self.neu, self.neu))

    def test_alte_liste_wird_einmal_umbenannt(self):
        """Nur die Liste unter altem Namen (Bestand vor dem 23.11.2026): beim ersten Zugriff heißt sie anmeldedienst.json, Inhalt gleich,
        die alte ist weg; ein zweiter Zugriff ändert nichts (Entscheidung des Entwicklers 14.12.2026, ohne Brücke)."""
        self.anlegen(self.alt)
        with open(self.alt, "rb") as f:
            inhalt = f.read()
        self.assertEqual(anmeldedienst.personen_datei(self.tmp), self.neu)
        self.assertFalse(os.path.exists(self.alt))
        with open(self.neu, "rb") as f:
            self.assertEqual(f.read(), inhalt)
        self.assertEqual((anmeldedienst.personen_datei(self.tmp), self.dienst_liste()), (self.neu, self.neu))
        self.assertEqual([p["benutzer"] for p in anmeldedienst.personen_lesen(self.neu)], ["anna"])

    def test_beide_dateien_kein_start(self):
        """Beide Dateien: personen_datei, der Dienst und jeder Befehl verweigern (Rückgabe 1, Meldung nur mit Dateinamen); nichts wird geschrieben."""
        self.anlegen(self.alt)
        self.anlegen(self.neu, "ben")
        with self.assertRaises(anmeldedienst.Ungueltig) as e:
            anmeldedienst.personen_datei(self.tmp)
        self.assertIn("anmeldedienst.json", str(e.exception))
        self.assertIn(anmeldedienst.PERSONEN_DATEI_ALT, str(e.exception))
        self.assertNotIn(self.tmp, str(e.exception))
        self.assertRaises(anmeldedienst.Ungueltig, self.dienst_liste)
        vorher = {}
        for name in ("anmeldedienst.json", anmeldedienst.PERSONEN_DATEI_ALT):
            with open(os.path.join(self.tmp, name), "rb") as f:
                vorher[name] = f.read()
        with mock.patch.object(anmeldedienst, "dienst") as dienst:
            for argv in ((), ("liste",), ("person-anlegen", "dora", os.path.join(self.tmp, "daten-dora"), "--passwort-beim-ersten-login")):
                rueckgabe, _, fehler = self.befehl(*argv)
                self.assertEqual(rueckgabe, 1, argv)
                self.assertIn(anmeldedienst.PERSONEN_DATEI_ALT, fehler)
                self.assertNotIn(self.tmp, fehler)
        dienst.assert_not_called()
        for name, inhalt in vorher.items():
            with open(os.path.join(self.tmp, name), "rb") as f:
                self.assertEqual(f.read(), inhalt, name)

    def test_befehl_und_dienst_dieselbe_datei(self):
        """Bestand unter altem Namen: der erste Befehl benennt ihn um und schreibt in anmeldedienst.json, liste und Dienst lesen genau sie;
        keine zweite Liste. Ohne Bestand schreibt der Befehl anmeldedienst.json, und der Dienst liest genau sie."""
        self.anlegen(self.alt)
        self.assertEqual(self.befehl("person-anlegen", "dora", os.path.join(self.tmp, "daten-dora"), "--passwort-beim-ersten-login")[0], 0)
        self.assertEqual([p["benutzer"] for p in anmeldedienst.personen_lesen(self.neu)], ["anna", "dora"])
        self.assertFalse(os.path.exists(self.alt))
        self.assertIn("dora", self.befehl("liste")[1])
        self.assertEqual(self.dienst_liste(), self.neu)
        os.remove(self.neu)
        self.assertEqual(self.befehl("person-anlegen", "eva", os.path.join(self.tmp, "daten-eva"), "--passwort-beim-ersten-login")[0], 0)
        self.assertEqual(([p["benutzer"] for p in anmeldedienst.personen_lesen(self.neu)], self.dienst_liste()), (["eva"], self.neu))

    def test_temp_datei_folgt_der_liste(self):
        """Beim Schreiben trägt die Temp-Datei den Namen der Liste (.anmeldedienst-…)."""
        echt = tempfile.mkstemp
        for pfad, vorsilbe in ((self.neu, ".anmeldedienst-"),):
            with mock.patch.object(anmeldedienst.anmelde_grund.tempfile, "mkstemp", side_effect=lambda **angaben: echt(**angaben)) as temp:
                anmeldedienst.liste_schreiben(pfad, {"personen": []})
            self.assertEqual(temp.call_args.kwargs["prefix"], vorsilbe, pfad)

    def test_lesen_und_schreiben_zugleich(self):
        """Liest ein Faden die Liste, während ein anderer sie ersetzt, scheitert keiner (Windows verweigert os.replace und open kurz mit
        PermissionError; in der Post ginge sonst still eine Anlage samt Mail verloren)."""
        anmeldedienst.liste_schreiben(self.neu, {"personen": []})
        ende, fehler = time.monotonic() + 1.5, []

        def schleife(schritt):
            """Wiederholt schritt bis zum Ende, merkt Fehler."""
            while time.monotonic() < ende and not fehler:
                try:
                    schritt()
                except OSError as e:
                    fehler.append(repr(e))
        faeden = [threading.Thread(target=schleife, args=(lambda: anmeldedienst.liste_lesen(self.neu),)),
                  threading.Thread(target=schleife, args=(lambda: anmeldedienst.liste_schreiben(self.neu, {"personen": []}),))]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        self.assertEqual(fehler, [])

    def test_ersetzen_dauerhaft_verweigert(self):
        """Bleibt os.replace gesperrt, kommt der Fehler nach der Frist an, und keine Temp-Datei bleibt liegen."""
        with mock.patch.object(anmeldedienst.os, "replace", side_effect=PermissionError(13, "gesperrt")), \
                mock.patch.object(anmeldedienst.anmelde_grund, "LISTE_ZUGRIFF_FRIST", 0.2):
            with self.assertRaises(PermissionError):
                anmeldedienst.liste_schreiben(self.neu, {"personen": []})
        self.assertEqual([n for n in os.listdir(os.path.dirname(self.neu)) if n.startswith(".anmeldedienst-")], [])


class StartzeileTest(unittest.TestCase):
    """Die Startzeile von app/server.py ist die Schnittstelle zum Anmeldedienst: Erst nach ihr leitet er an den Dienst weiter."""

    def test_server_startzeile_passt_zum_anmeldedienst(self):
        """Die print-Zeile in app/server.py, mit eingesetzten Werten, erkennt der Anmeldedienst als Startzeile (START_ZEILE)."""
        with open(APP, encoding="utf-8") as f:
            vorlagen = re.findall(r'print\(f"(Zeiterfassung-App[^"]*)"', f.read())
        self.assertEqual(len(vorlagen), 1, "genau eine Startzeile in app/server.py erwartet")
        zeile = re.sub(r"\{[^}]*\}", "8000", vorlagen[0]).encode("utf-8")
        self.assertTrue(anmeldedienst.START_ZEILE.match(zeile), "Startzeile geändert: der Anmeldedienst leitet sonst nichts mehr weiter")


class UmzugTest(unittest.TestCase):
    """Befehl „umziehen“: übernommene Ordner nach <ablage>/<id>, Liste als anmeldedienst.json in einen neuen Datenordner, alles Alte bleibt liegen."""

    def setUp(self):
        """Bestand in einem Wegwerf-Ordner."""
        self.tmp = tempfile.mkdtemp(prefix="anmeldedienst-umzug-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.b = umzug_bestand(self.tmp)

    def umziehen(self, **kw) -> list:
        """umziehen() mit dem Bestand; kw wie probe oder ports."""
        return anmeldedienst.umziehen(self.b["daten"], self.b["ziel"], self.b["ablage"], **kw)

    def neue_liste(self) -> dict:
        """Die Liste im neuen Datenordner."""
        return anmeldedienst.liste_lesen(os.path.join(self.b["ziel"], anmeldedienst.PERSONEN_DATEI))

    def test_umzug_bitgleich_mit_anschluss_und_admin(self):
        """Beide Ordner liegen bitgleich unter <ablage>/<id>, die Liste nennt sie; Anschluss, interner Anschluss, Admin, Passwort bleiben.
        Alte Ordner, die alte Liste und sitzungen.json bleiben unverändert liegen (Rückweg); die Sitzungen kommen mit."""
        vorher = baum(self.tmp)
        self.umziehen()
        neu = {p["benutzer"]: p for p in self.neue_liste()["personen"]}
        for name in ("ida", "jonas"):
            alt = self.b[name]
            self.assertEqual(neu[name]["ordner"], os.path.join(self.b["ablage"], alt["kennung"]))
            self.assertEqual({k: v for k, v in neu[name].items() if k != "ordner"}, {k: v for k, v in alt.items() if k != "ordner"})
            self.assertEqual(baum(neu[name]["ordner"]), baum(alt["ordner"]))
        self.assertEqual((neu["ida"]["intern"], neu["ida"].get("admin"), neu["jonas"].get("admin")), (self.b["intern"], True, None))
        nachher = baum(self.tmp)
        self.assertEqual({k: v for k, v in nachher.items() if k in vorher}, vorher)
        self.assertEqual(nachher[os.path.join("neu", anmeldedienst.SITZUNGEN_DATEI)], b"{}")
        self.assertEqual(anmeldedienst.personen_datei(self.b["ziel"]), os.path.join(self.b["ziel"], anmeldedienst.PERSONEN_DATEI))

    def test_umzug_nimmt_versand_mit(self):
        """smtp.json und .smtp_schluessel kommen mit (Rechte erhalten, Inhalt gleich), nie in den Meldungen."""
        inhalte = {}
        for name, inhalt in ((anmeldedienst.SMTP_DATEI, b'{"host": "geheim-host"}'), (anmeldedienst.SMTP_SCHLUESSEL_DATEI, b"ab" * 32)):
            pfad = os.path.join(self.b["daten"], name)
            with open(pfad, "wb") as f:
                f.write(inhalt)
            os.chmod(pfad, 0o600)
            inhalte[name] = inhalt
        meldungen = "\n".join(self.umziehen())
        for name, inhalt in inhalte.items():
            neu = os.path.join(self.b["ziel"], name)
            with open(neu, "rb") as f:
                self.assertEqual(f.read(), inhalt)
            if os.name != "nt":
                self.assertEqual(os.stat(neu).st_mode & 0o777, 0o600)
        self.assertNotIn("geheim-host", meldungen)

    def test_probe_aendert_nichts(self):
        """--probe nennt, was passieren würde (beide Personen, die neue Liste), und legt nichts an."""
        vorher = baum(self.tmp), sorted(os.listdir(self.tmp))
        meldungen = "\n".join(self.umziehen(probe=True))
        self.assertIn(self.b["ida"]["kennung"], meldungen)
        self.assertIn(self.b["jonas"]["kennung"], meldungen)
        self.assertEqual((baum(self.tmp), sorted(os.listdir(self.tmp))), vorher)

    def test_probe_benennt_alte_liste_nicht_um(self):
        """--probe mit der Liste unter altem Namen (PERSONEN_DATEI_ALT) nennt beide Personen und lässt den Datenordner, auch den Dateinamen, wie er ist."""
        os.replace(self.b["liste"], os.path.join(os.path.dirname(self.b["liste"]), anmeldedienst.PERSONEN_DATEI_ALT))
        vorher = baum(self.tmp)
        meldungen = "\n".join(self.umziehen(probe=True))
        self.assertIn(self.b["jonas"]["kennung"], meldungen)
        self.assertEqual(baum(self.tmp), vorher)

    def test_kaputte_kopie_laesst_alles_wie_vorher(self):
        """Weicht eine kopierte Datei ab (hier jonas' Datenbank), bricht der Umzug ab: keine Liste, kein Zielordner, kein Rest."""
        vorher, echt = baum(self.tmp), shutil.copy2

        def kaputt(quelle, ziel, **kw):
            """Kopiert, verfälscht aber jonas' Datenbank."""
            echt(quelle, ziel, **kw)
            if os.fspath(quelle).endswith(os.path.join("jonas", "zeiterfassung.db")):
                with open(ziel, "r+b") as f:
                    f.seek(100)
                    f.write(b"kaputt")
        with mock.patch.object(anmeldedienst.anmelde_personen.shutil, "copy2", kaputt), self.assertRaises(anmeldedienst.Ungueltig):
            self.umziehen()
        self.assertEqual(baum(self.tmp), vorher)
        self.assertEqual(os.listdir(self.b["ablage"]) if os.path.isdir(self.b["ablage"]) else [], [])

    def test_kaputte_datenbank_wird_erkannt(self):
        """Eine Datenbank, die schon in der Quelle kaputt ist, besteht integrity_check auf der Kopie nicht: Abbruch, nichts angelegt."""
        db = os.path.join(self.b["alt"], "jonas", "zeiterfassung.db")
        with open(db, "r+b") as f:
            f.seek(4096 + 8)
            f.write(b"\xff" * 64)
        vorher = baum(self.tmp)
        with self.assertRaises(anmeldedienst.Ungueltig):
            self.umziehen()
        self.assertEqual(baum(self.tmp), vorher)

    def test_zweiter_aufruf_ist_ein_noop(self):
        """Nach dem Umzug ändert ein zweiter Aufruf nichts, auch nach dem Umstellen (Datenordner = neuer Ordner)."""
        self.umziehen()
        vorher = baum(self.tmp)
        self.assertTrue(self.umziehen())
        self.assertTrue(anmeldedienst.umziehen(self.b["ziel"], self.b["ziel"], self.b["ablage"]))
        self.assertEqual(baum(self.tmp), vorher)

    def test_laufender_dienst_verhindert_den_umzug(self):
        """Lauscht etwas auf dem Anschluss des Anmeldedienstes oder auf dem internen Anschluss einer Person, bricht der Umzug vor dem Kopieren ab."""
        vorher = baum(self.tmp)
        for anschluss in (0, self.b["intern"]):
            with socket.socket() as s:
                s.bind(("127.0.0.1", anschluss))
                s.listen()
                with self.assertRaises(anmeldedienst.Ungueltig):
                    self.umziehen(ports=[s.getsockname()[1]] if anschluss == 0 else [])
        self.assertEqual(baum(self.tmp), vorher)

    def test_ziel_gleich_datenordner_ist_fertig(self):
        """Ziel = jetziger Datenordner mit anmeldedienst.json: nichts zu tun (wie nach einem Umzug), nichts ändert sich."""
        vorher = baum(self.tmp)
        self.assertEqual(anmeldedienst.umziehen(self.b["daten"], self.b["daten"], self.b["ablage"]),
                         [anmeldedienst.TEXT_UMZUG_FERTIG.format(liste=self.b["liste"])])
        self.assertEqual(baum(self.tmp), vorher)

    def test_fehler_nach_dem_festschreiben_behaelt_den_umzug(self):
        """Scheitert etwas, nachdem die neue Liste steht (hier chmod), bleiben die neuen Ordner: sonst zeigte die Liste ins Leere."""
        echt = os.chmod

        def chmod(pfad, modus, *a, **kw):
            """Scheitert nur für die neue Liste."""
            if os.fspath(pfad).endswith(anmeldedienst.PERSONEN_DATEI):
                raise PermissionError("chmod")
            echt(pfad, modus, *a, **kw)
        with mock.patch.object(anmeldedienst.os, "chmod", chmod), self.assertRaises(PermissionError):
            self.umziehen()
        for p in self.neue_liste()["personen"]:
            self.assertEqual(baum(p["ordner"]), baum(self.b[p["benutzer"]]["ordner"]))

    def test_befehl_meldet_fehler_nach_dem_festschreiben_nicht_als_abbruch(self):
        """Die Befehlszeile meldet einen Fehler nach dem Festschreiben als „Umzug fertig“ mit Grund (Exit 1), nie als „nichts geändert“."""
        echt, fehler = os.chmod, io.StringIO()

        def chmod(pfad, modus, *a, **kw):
            """Scheitert nur für die neue Liste."""
            if os.fspath(pfad).endswith(anmeldedienst.PERSONEN_DATEI):
                raise PermissionError(errno.EPERM, "chmod")
            echt(pfad, modus, *a, **kw)
        with (mock.patch.dict(os.environ, {"ANMELDEDIENST_PERSONEN": self.b["ablage"], "PORT": str(frei())}),
              mock.patch.object(anmeldedienst.os, "chmod", chmod), mock.patch("sys.stderr", fehler), mock.patch("builtins.print", wraps=print)):
            self.assertEqual(anmeldedienst.main(["umziehen", self.b["ziel"]], daten=self.b["daten"]), 1)
        self.assertIn("Umzug fertig", fehler.getvalue())
        self.assertNotIn(anmeldedienst.TEXT_UMZUG_ABBRUCH, fehler.getvalue())
        self.assertEqual(len(self.neue_liste()["personen"]), 2)

    def test_ziel_mit_alter_liste_abgelehnt(self):
        """Liegt im Ziel schon eine Liste unter altem Namen (z. B. derselbe Ordner unter anderem Namen), lehnt der Umzug ab, auch bei --probe."""
        os.makedirs(self.b["ziel"])
        shutil.copyfile(self.b["liste"], os.path.join(self.b["ziel"], anmeldedienst.PERSONEN_DATEI_ALT))
        vorher = baum(self.tmp)
        for probe in (True, False):
            with self.assertRaises(anmeldedienst.Ungueltig):
                self.umziehen(probe=probe)
        self.assertEqual(baum(self.tmp), vorher)

    def test_zu_wenig_platz_abgelehnt(self):
        """Reicht der freie Platz nicht für alle Ordner plus Reserve, bricht der Umzug vor dem Kopieren ab, auch bei --probe."""
        vorher = baum(self.tmp)
        with mock.patch.object(anmeldedienst.anmelde_personen.shutil, "disk_usage", return_value=shutil._ntuple_diskusage(10**9, 10**9, 1000)):
            for probe in (True, False):
                with self.assertRaisesRegex(anmeldedienst.Ungueltig, "Platz"):
                    self.umziehen(probe=probe)
        self.assertEqual(baum(self.tmp), vorher)

    def test_journal_rest_abgelehnt(self):
        """Ein -journal neben einer Datenbank (Rest eines Absturzes) gibt eine eigene Meldung, auch bei --probe; nichts angelegt."""
        with open(os.path.join(self.b["alt"], "jonas", "zeiterfassung.db-journal"), "wb") as f:
            f.write(b"x")
        vorher = baum(self.tmp)
        for probe in (True, False):
            with self.assertRaisesRegex(anmeldedienst.Ungueltig, "Absturz"):
                self.umziehen(probe=probe)
        self.assertEqual(baum(self.tmp), vorher)

    def test_befehl(self):
        """Befehlszeile „umziehen <ziel> [--probe]“ mit ANMELDEDIENST_PERSONEN und PORT; ohne Ziel 2, nichts zu tun 0."""
        umgebung = {"ANMELDEDIENST_PERSONEN": self.b["ablage"], "PORT": str(frei())}
        with mock.patch.dict(os.environ, umgebung), mock.patch("builtins.print"):
            self.assertEqual(anmeldedienst.main(["umziehen", self.b["ziel"], "--probe"], daten=self.b["daten"]), 0)
            self.assertFalse(os.path.exists(self.b["ziel"]))
            self.assertEqual(anmeldedienst.main(["umziehen"], daten=self.b["daten"]), 2)
            self.assertEqual(anmeldedienst.main(["umziehen", self.b["daten"]], daten=self.b["daten"]), 0)
            self.assertEqual(anmeldedienst.main(["umziehen", self.b["ziel"]], daten=self.b["daten"]), 0)
        self.assertEqual(len(self.neue_liste()["personen"]), 2)


class ServerKopfTest(KleinBasis):
    """Kopfzeile Server nennt nie die Python-Version: eigene Seiten des Anmeldedienstes, Fehler, /health und weitergeleitete Antworten der App."""

    def server_kopf(self, kopf) -> str:
        """Wert der Kopfzeile Server aus einer Liste (Name, Wert); fehlt sie: leer."""
        return next((w for n, w in kopf if n.lower() == "server"), "")

    def test_ohne_python_version(self):
        self.starten("anna")
        sitzung = self.anmelden("anna")
        self.assertTrue(sitzung)
        faelle = {"Anmeldeseite": self.anfrage("GET", "/"), "health": self.anfrage("GET", "/health"),
                  "unbekannter Weg": self.anfrage("GET", "/anmeldedienst/gibtsnicht"),
                  "App weitergeleitet": self.anfrage("GET", "/api/version", sitzung=sitzung)}
        for name, (status, kopf, _) in faelle.items():
            with self.subTest(name, status=status):
                self.assertNotIn("Python", self.server_kopf(kopf))
                self.assertNotRegex(self.server_kopf(kopf), r"\d+\.\d+")
        self.assertEqual(faelle["App weitergeleitet"][0], 200)
        self.assertEqual(self.server_kopf(faelle["App weitergeleitet"][1]).strip(), "Zeiterfassung")   # einmal, der eigene Name
        self.assertEqual(sum(n.lower() == "server" for n, _ in faelle["App weitergeleitet"][1]), 1)


class ServerFundeTest(KleinBasis):
    """Prüfung Server 08.12.2026 (Nr. 28, 29, 33, 34, 35, 36): Neu anlegen, Sitzungs-Cookie unter HTTPS, Personenliste, /health, Köpfe."""
    NEU = {"benutzer": "anna", "anzeige": "Andere A", "passwort": "Geheim-12345", "passwort2": "Geheim-12345"}

    def zaehlen(self, ziel, name):
        """Ersetzt <name> im Teil des Anmeldedienstes, der ziel definiert, durch eine zählende Hülle um ziel -> Liste, die je Aufruf wächst."""
        aufrufe = []

        def huelle(*a, **kw):
            """Zählt den Aufruf und ruft das Original."""
            aufrufe.append(1)
            return ziel(*a, **kw)
        self.enterContext(mock.patch.object(sys.modules[ziel.__module__], name, huelle))
        return aufrufe

    def test_eigene_koepfe_nie_vom_browser(self):
        """Nr. 36: Personen-, Benutzer-, Code- und Dienstköpfe aus dem Browser kommen nie bei der App an (nur der Anmeldedienst setzt sie)."""
        fremd = [(k, "boese") for k in (anmeldedienst.PERSON_KOPF, anmeldedienst.BENUTZER_KOPF, anmeldedienst.CODE_KOPF,
                                         anmeldedienst.KOPF_DIENST, anmeldedienst.PERSON_KOPF.upper())]
        self.assertEqual(anmeldedienst.kopf_weitergeben([("Host", "x.example"), *fremd]), [("Host", "x.example")])

    def test_health_gemerkt(self):
        """Nr. 35: /health ohne Anmeldung fragt die Dienste nicht bei jedem Aufruf; ein gutes Ergebnis gilt GESUND_MERKEN Sekunden."""
        self.starten("anna")
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_betrieb, "GESUND_MERKEN", 60.0))
        self.assertEqual(self.anfrage("GET", "/health")[0], 200)
        gefragt = self.zaehlen(anmeldedienst._health_lesen, "_health_lesen")
        for _ in range(3):
            self.assertEqual(self.anfrage("GET", "/health")[0], 200)
        self.assertEqual(gefragt, [])

    def test_health_haengende_dienste(self):
        """Nr. 35: Hängende Dienste werden gleichzeitig gefragt (nicht nacheinander je GESUND_ZEIT), ein schlechtes Ergebnis gilt kurz."""
        gefragt = []
        zugleich = threading.Barrier(3)                    # nur wenn alle drei gleichzeitig fragen, öffnet sie

        def haengt(port):
            """Ein Dienst, der erst antwortet, wenn alle Dienste gleichzeitig gefragt sind (BrokenBarrierError, wenn nacheinander)."""
            gefragt.append(port)
            zugleich.wait(timeout=30)
            return None
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_betrieb, "_health_lesen", haengt))
        self.enterContext(mock.patch.object(anmeldedienst.anmelde_betrieb, "GESUND_SCHLECHT_MERKEN", 600))  # unter Last darf das Merken nicht ablaufen
        pf = mock.Mock(personen=[{"port": 1}, {"port": 2}, {"port": 3}], dienst_laeuft=lambda p: True, gesund_merker=(0.0, None))
        for _ in range(2):
            self.assertFalse(anmeldedienst.Anmeldedienst.gesundheit(pf)["ok"])
        self.assertEqual(sorted(gefragt), [1, 2, 3])

    def test_personenliste_einmal_je_anfrage(self):
        """Nr. 34: Eine Anfrage mit Sitzung parst die Personenliste höchstens einmal; eine gleich lange Änderung (neues Salz) wirkt sofort."""
        self.starten("anna")
        sitzung = self.anmelden("anna")
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=sitzung)[0], 200)
        gelesen = self.zaehlen(anmeldedienst.liste_lesen, "liste_lesen")
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=sitzung)[0], 200)
        self.assertLessEqual(len(gelesen), 1)
        anmeldedienst._liste_aendern(self.liste, lambda liste: liste["personen"][0].update(salz="0" * len(liste["personen"][0]["salz"])))
        self.assertEqual(self.anfrage("GET", "/api/x", sitzung=sitzung)[0], 401)

    def test_neu_ohne_hash_bei_doppeltem_namen(self):
        """Nr. 28: Ein vergebener Benutzername fällt vor dem Passwort-Hash auf (kein PBKDF2 für eine Anfrage, die ohnehin scheitert)."""
        self.starten("anna")
        gerechnet = self.zaehlen(anmeldedienst.passwort_hash, "passwort_hash")
        self.assertEqual(self.anfrage("POST", "/neu", self.NEU, GLEICH)[0], 400)
        self.assertEqual(gerechnet, [])

    def test_neu_fehler_zaehlen(self):
        """Nr. 28/29: Fehlgeschlagene Anlagen zählen je Adresse; ab der Grenze 429, auch mit gültigen Angaben (Namen raten bleibt begrenzt)."""
        self.starten("anna")
        self.pf.sperre_neu_fehler = anmeldedienst.Sperre(2)
        for _ in range(2):
            self.assertEqual(self.anfrage("POST", "/neu", self.NEU, GLEICH)[0], 400)
        status, _, text = self.anfrage("POST", "/neu", {**self.NEU, "benutzer": "eva", "anzeige": "Eva"}, GLEICH)
        self.assertEqual(status, 429)
        self.assertEqual(json.loads(text)["fehler"], anmeldedienst.TEXT_GESPERRT)

    def test_neu_meldung_ohne_vergeben(self):
        """Nr. 29: Neu anlegen sagt bei einem vergebenen Benutzernamen nicht „gibt es schon“, sondern nur, dass er nicht geht."""
        self.starten("anna")
        fehler = json.loads(self.anfrage("POST", "/neu", self.NEU, GLEICH)[2])["fehler"]
        self.assertEqual(fehler, anmeldedienst.TEXT_BENUTZER_NICHT_FREI)
        self.assertNotIn("gibt es schon", fehler)

    def test_sitzung_unter_https_mit_host_praefix(self):
        """Nr. 33: Unter HTTPS heißt das Sitzungs-Cookie __Host-ho_sitzung (Secure, Path=/, ohne Domain); eine dort ausgestellte Sitzung gilt
        nie unter dem alten Namen (kein Cookie-Tossing). ho_person bleibt (die App liest es). Über http im eigenen Netz bleibt alles wie bisher."""
        self.starten("anna", proxy="127.0.0.1")
        https = {**GLEICH, "X-Forwarded-Proto": "https"}
        _, kopf, _ = self.anfrage("POST", "/anmelden", {"kennung": self.ids["anna"], "passwort": passwort("anna")}, https)
        kekse = AnmeldedienstTest.kekse(kopf)
        keks = kekse[anmeldedienst.SITZUNG_COOKIE_SICHER]
        for teil in ("Secure", "Path=/", "HttpOnly"):
            self.assertIn(teil, keks)
        self.assertNotIn("Domain", keks)
        self.assertIn("Max-Age=0", kekse[anmeldedienst.SITZUNG_COOKIE])                       # ein altes ho_sitzung fällt weg
        self.assertIn(anmeldedienst.PERSON_COOKIE, kekse)
        wert = keks.split(";")[0].split("=", 1)[1]
        self.assertEqual(self.anfrage("GET", "/api/x", kopf={**https, "Cookie": f"{anmeldedienst.SITZUNG_COOKIE_SICHER}={wert}"})[0], 200)
        self.assertEqual(self.anfrage("GET", "/api/x", kopf=https, sitzung=wert)[0], 401)
        self.assertTrue(self.anmelden("anna"))                                                  # http: ho_sitzung wie bisher
        self.assertNotIn("Cookie", dict(anmeldedienst.kopf_weitergeben([("Cookie", f"{anmeldedienst.SITZUNG_COOKIE_SICHER}=geheim")])))

    def test_alte_sitzung_unter_https_gilt_bis_zum_ablauf(self):
        """Nr. 33, Alt-Vertrag: Eine vor der Umstellung (oder über http) ausgestellte Sitzung gilt unter HTTPS weiter als ho_sitzung;
        Abmelden unter HTTPS löscht beide Namen."""
        self.starten("anna", proxy="127.0.0.1")
        https = {**GLEICH, "X-Forwarded-Proto": "https"}
        alt = self.anmelden("anna")
        self.assertEqual(self.anfrage("GET", "/api/x", kopf=https, sitzung=alt)[0], 200)
        kekse = AnmeldedienstTest.kekse(self.anfrage("POST", "/abmelden", b"", https, alt)[1])
        for name in (anmeldedienst.SITZUNG_COOKIE, anmeldedienst.SITZUNG_COOKIE_SICHER):
            self.assertIn("Max-Age=0", kekse[name])
        self.assertEqual(self.anfrage("GET", "/api/x", kopf=https, sitzung=alt)[0], 401)


if __name__ == "__main__":
    unittest.main()
