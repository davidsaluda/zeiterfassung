# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Unabhängige End-zu-End-Abläufe des Anmeldedienstes aus Sicht der Nutzer: Der Anmeldedienst läuft als eigener Prozess (`python anmeldedienst/anmeldedienst.py`,
Einstellungen nur über die Umgebung wie im Container), alle Schritte gehen über echtes HTTP mit selbst geführten Cookies.
Bewusst ohne Import von anmeldedienst.py: geprüft wird nur, was eine Person von außen sieht (README des Anmeldedienstes)."""
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
import urllib.parse
import uuid

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIENST_PY = os.path.join(WURZEL, "anmeldedienst", "anmeldedienst.py")
APP = os.path.join(WURZEL, "app", "server.py")
START_WARTEN = 30.0                                        # so lange darf der Anmeldedienst zum Starten brauchen
ENDE_WARTEN = 15.0                                         # so lange darf ein gestoppter Dienst zum Beenden brauchen
TAKT = 0.2
ZEIT = 60                                                  # Sekunden je Anfrage (Passwort-Hash mit voller Rundenzahl)
SITZUNG = "ho_sitzung"
PERSON = "ho_person"
PERSON_KOPF = "x-zeiterfassung-person"
BENUTZER_KOPF = "x-zeiterfassung-benutzer"
SPERR_GRENZE = 5                                           # README: Sperre nach 5 Fehlversuchen je Person
SPERR_PUFFER = 1                                           # anmeldedienst.py: höchstens GLEICHZEITIG_RECHNEN - 1 Versuche über der Grenze
PARALLEL = 20
UMGEBUNG_WEG = ("PFOERTNER_UEBERNAHME", "PFOERTNER_PROXY", "PFOERTNER_SICHER", "HO_PLATTFORM", "HO_DATEN")
UMGEBUNG_NEU = "ANMELDEDIENST_"                           # neue Namen gewinnen über PFOERTNER_*: geerbte fallen ganz weg
RADIO = re.compile(r'<input type="radio" name="kennung" value="([^"]+)"[^>]*>\s*([^<]+?)\s*</label>')
DIENST_START_ZEILE = re.compile(r"(?:Anmeldedienst|Pförtner) läuft auf Port (\d+)")   # mit PORT=0 wählt der Anmeldedienst beim Binden selbst; seine Startzeile nennt den Anschluss
DIENST_START = "Zeiterfassung-App läuft auf Port"
EXPORT = "/api/export.json"
PERSONEN_DATEI = "anmeldedienst.json"                      # neue Installation; den Bestand pfoertner.json prüft test_anmeldedienst_alt
CLARAS_TAG = "2031-06-09"                                  # steht nur in claras Daten
UMZUG_RUNDEN = 1000                                        # schnelle Hashes im Bestand des Umzugs; die Rundenzahl steht je Eintrag


class LaufenderAnmeldedienst:
    """Ein Anmeldedienst als eigener Prozess in einem leeren Temp-Ordner (Daten, Personen, Papierkorb); beenden() räumt Prozesse und Ordner weg."""

    def __init__(self, tmp: str = None, **werte):
        """Startet den Anmeldedienst und wartet, bis /health 200 meldet; scheitert der Start, ist schon aufgeräumt.
        tmp: vorhandener Ordner (bleibt beim Beenden liegen), werte: Umgebung über der Vorgabe (z. B. PFOERTNER_DATEN eines Bestands)."""
        self.eigener_ordner = tmp is None
        self.tmp = tmp or tempfile.mkdtemp(prefix="anmeldedienst-ablauf-")
        self.daten = werte.get("PFOERTNER_DATEN", os.path.join(self.tmp, "daten"))
        self.port = None
        env = {k: v for k, v in os.environ.items() if k not in UMGEBUNG_WEG and not k.startswith(UMGEBUNG_NEU)}
        env.update(PFOERTNER_DATEN=self.daten, PFOERTNER_PERSONEN=os.path.join(self.tmp, "personen"),
                   PFOERTNER_PAPIERKORB=os.path.join(self.tmp, "papierkorb"), PFOERTNER_PROFILE="", PFOERTNER_APP=APP,
                   PFOERTNER_INTERN_HOST="127.0.0.1", HOST="127.0.0.1", PORT="0", HO_HOSTS="127.0.0.1:{port}",
                   PYTHONIOENCODING="utf-8")
        env.update(werte)
        os.makedirs(self.daten, exist_ok=True)
        self.log = open(os.path.join(self.tmp, "anmeldedienst.log"), "wb")
        self.prozess = subprocess.Popen([sys.executable, "-u", DIENST_PY], env=env, stdout=self.log, stderr=subprocess.STDOUT, cwd=self.tmp)
        try:
            self._warten_bis_bereit()
        except BaseException:
            self.beenden()
            raise

    def _warten_bis_bereit(self) -> None:
        """Wartet, bis der Anmeldedienst seinen Anschluss nennt und /health 200 meldet; endet der Prozess vorher oder dauert es zu lange,
        AssertionError mit dem Protokoll."""
        ende = time.monotonic() + START_WARTEN
        while time.monotonic() < ende:
            if self.prozess.poll() is not None:
                break
            treffer = DIENST_START_ZEILE.search(self.protokoll())
            self.port = int(treffer[1]) if treffer else None
            try:
                if self.port and Browser(self).anfrage("GET", "/health")[0] == 200:
                    return
            except OSError:
                pass
            time.sleep(TAKT)
        raise AssertionError("Anmeldedienst startet nicht:\n" + self.protokoll()[-2000:])

    def protokoll(self) -> str:
        """Was der Anmeldedienst bisher ausgegeben hat, samt der Ausgabe seiner Dienste."""
        self.log.flush()
        with open(self.log.name, encoding="utf-8", errors="replace") as f:
            return f.read()

    def personen(self) -> list:
        """Die Personenliste einer neuen Installation (nur um Anschlüsse zu finden; die Abläufe selbst gehen über HTTP)."""
        with open(os.path.join(self.daten, PERSONEN_DATEI), encoding="utf-8") as f:
            daten = json.load(f)
        return daten["personen"] if isinstance(daten, dict) else daten

    def beenden(self) -> None:
        """Beendet den Anmeldedienst samt aller Dienste (unter Windows den ganzen Prozessbaum) und löscht den Temp-Ordner."""
        if self.prozess.poll() is None:
            if os.name == "nt":                            # terminate() träfe nur den Anmeldedienst, die Dienste liefen weiter
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.prozess.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                self.prozess.terminate()                   # SIGTERM: der Anmeldedienst beendet seine Dienste selbst
            try:
                self.prozess.wait(ENDE_WARTEN)
            except subprocess.TimeoutExpired:
                self.prozess.kill()
                self.prozess.wait()
        self.log.close()
        if not self.eigener_ordner:
            return
        for _ in range(20):                                # Windows gibt Dateien gerade beendeter Prozesse etwas verzögert frei
            shutil.rmtree(self.tmp, ignore_errors=True)
            if not os.path.exists(self.tmp):
                return
            time.sleep(TAKT)


class Browser:
    """Ein Browser einer Person: führt seine Cookies selbst und schickt Schreibzugriffe wie die eigene Seite (Origin, Sec-Fetch-Site)."""

    def __init__(self, pf: LaufenderAnmeldedienst):
        """Leerer Browser ohne Cookies."""
        self.pf, self.kekse = pf, {}

    def anfrage(self, methode: str, pfad: str, daten=None, kopf: dict = None, fremd: bool = False):
        """Eine Anfrage -> (Status, Kopfzeilen klein geschrieben als dict, Körper). daten als dict geht als JSON.
        fremd: ohne die Angaben der eigenen Seite. Set-Cookie der Antwort wird übernommen (Max-Age=0 löscht)."""
        kopf = dict(kopf or {})
        koerper = None
        if daten is not None:
            koerper = json.dumps(daten).encode()
            kopf.setdefault("Content-Type", "application/json")
        if not fremd:
            kopf.setdefault("Origin", f"http://127.0.0.1:{self.pf.port}")
            kopf.setdefault("Sec-Fetch-Site", "same-origin")
        if self.kekse:
            kopf.setdefault("Cookie", "; ".join(f"{n}={w}" for n, w in self.kekse.items()))
        v = http.client.HTTPConnection("127.0.0.1", self.pf.port, timeout=ZEIT)
        try:
            v.request(methode, pfad, body=koerper, headers=kopf)
            r = v.getresponse()
            text, zeilen = r.read(), r.getheaders()
        finally:
            v.close()
        for n, w in zeilen:
            if n.lower() == "set-cookie":
                self._keks_merken(w)
        return r.status, {n.lower(): w for n, w in zeilen}, text

    def _keks_merken(self, zeile: str) -> None:
        """Übernimmt eine Set-Cookie-Zeile; leerer Wert oder Max-Age=0 löscht das Cookie."""
        name, _, rest = zeile.partition("=")
        wert = rest.split(";")[0]
        if not wert or re.search(r";\s*max-age=0\b", zeile, re.I):
            self.kekse.pop(name.strip(), None)
        else:
            self.kekse[name.strip()] = wert

    def json(self, methode: str, pfad: str, daten=None, **kw):
        """Wie anfrage(), aber der Körper als JSON (oder None, wenn er keins ist)."""
        status, kopf, text = self.anfrage(methode, pfad, daten, **kw)
        try:
            return status, kopf, json.loads(text)
        except ValueError:
            return status, kopf, None


class Person:
    """Eine Test-Person mit Benutzername, Anzeigename, Passwort und (nach dem Anlegen) ihrer ID."""

    def __init__(self, benutzer: str, anzeige: str):
        """Passwort aus dem Benutzernamen (nur Test)."""
        self.benutzer, self.anzeige, self.passwort, self.kennung = benutzer, anzeige, f"pw-{benutzer}-12345", ""


def neu_anlegen(pf: LaufenderAnmeldedienst, person: Person) -> Browser:
    """Legt die Person über „Neu anlegen“ an -> ihr Browser, danach angemeldet. Merkt die ID aus dem Cookie ho_person."""
    b = Browser(pf)
    status, _, text = b.anfrage("POST", "/neu", {"benutzer": person.benutzer, "anzeige": person.anzeige,
                                                 "passwort": person.passwort, "passwort2": person.passwort})
    if status != 200:
        raise AssertionError(f"Neu anlegen von {person.benutzer}: {status} {text[:300]!r}")
    person.kennung = b.kekse.get(PERSON, "")
    return b


def alle_neu_anlegen(pf: LaufenderAnmeldedienst, *personen: Person) -> None:
    """Legt die Personen nacheinander über „Neu anlegen“ an. Nach der ersten (Admin) öffnet sie „Neu anlegen“: Eine neue Einrichtung schließt es."""
    erste = neu_anlegen(pf, personen[0])
    if erste.json("POST", "/pfoertner/admin/neu-anlegen", {"offen": True})[0] != 200:
        raise AssertionError("Die erste Person öffnet „Neu anlegen“ nicht")
    for person in personen[1:]:
        neu_anlegen(pf, person)


def anmelden(pf: LaufenderAnmeldedienst, person: Person, passwort: str = None):
    """Meldet in einem neuen Browser an, wie die Anmeldeseite es verlangt: die ID aus der Auswahl (Anzeigename) bzw. der Benutzername,
    falls die Seite ihn abfragt -> (Status, Browser)."""
    b = Browser(pf)
    seite = b.anfrage("GET", "/anmelden")[2].decode()
    daten = {"passwort": passwort if passwort is not None else person.passwort}
    daten["kennung"] = dict((n.strip(), k) for k, n in RADIO.findall(seite)).get(person.anzeige, person.kennung)
    if 'name="benutzer"' in seite:
        daten["benutzer"] = person.benutzer
    return b.anfrage("POST", "/anmelden", daten)[0], b


def direkt_lesen(port: int, pfad: str) -> bytes:
    """GET direkt an 127.0.0.1:port, am Anmeldedienst vorbei -> Körper einer Antwort 200, sonst leer (dort lauscht niemand oder etwas anderes)."""
    v = http.client.HTTPConnection("127.0.0.1", port, timeout=ZEIT)
    try:
        v.request("GET", pfad)
        r = v.getresponse()
        return r.read() if r.status == 200 else b""
    except OSError:
        return b""
    finally:
        v.close()


def admin_gebaut(b: Browser) -> bool:
    """Feature-Erkennung: Liefert /pfoertner/personen die Personenliste? (Ohne Admin-Verwaltung ginge der Pfad als 404 an die App.)"""
    status, _, daten = b.json("GET", "/pfoertner/personen")
    return status in (200, 403) and isinstance(daten, dict) and ("personen" in daten or status == 403)


def angemeldet(b: Browser) -> bool:
    """Hat der Browser eine gültige Sitzung (die App antwortet auf /api/version)?"""
    return b.anfrage("GET", "/api/version")[0] == 200


class LeererAnmeldedienstTest(unittest.TestCase):
    """Ein frisch gestarteter Anmeldedienst ohne Personen."""

    def setUp(self):
        """Eigener leerer Anmeldedienst je Test."""
        self.pf = LaufenderAnmeldedienst()
        self.addCleanup(self.pf.beenden)

    def test_ohne_personen_fuehrt_die_anmeldung_zum_neu_anlegen(self):
        """/ und /anmelden leiten ohne Personen auf /neu; dort steht das Formular für die erste Person."""
        b = Browser(self.pf)
        for pfad in ("/", "/anmelden"):
            status, kopf, _ = b.anfrage("GET", pfad)
            self.assertEqual((status, kopf.get("location")), (303, "/neu"), pfad)
        status, _, text = b.anfrage("GET", "/neu")
        self.assertEqual(status, 200)
        self.assertIn('action="/neu"', text.decode())
        self.assertEqual(b.anfrage("GET", "/api/version")[0], 401)

    def test_erste_person_wird_admin_zweite_nicht(self):
        """Die erste über „Neu anlegen“ angelegte Person ist Admin und sofort angemeldet, die zweite nicht Admin."""
        anna, bert = Person("anna", "Anna"), Person("bert", "Bert")
        leer = Browser(self.pf).anfrage("GET", "/neu")[2].decode()
        a = neu_anlegen(self.pf, anna)
        self.assertTrue(angemeldet(a))
        if not admin_gebaut(a):
            self.skipTest("Admin-Verwaltung noch nicht gebaut")
        self.assertIn("Admin", leer, "Hinweis für die erste Person")
        self.assertEqual(Browser(self.pf).anfrage("POST", "/neu", {"benutzer": "bert", "passwort": bert.passwort, "passwort2": bert.passwort})[0], 403)   # neue Einrichtung: zu
        self.assertEqual(a.json("POST", "/pfoertner/admin/neu-anlegen", {"offen": True})[0], 200)
        b = neu_anlegen(self.pf, bert)
        status, _, daten = a.json("GET", "/pfoertner/personen")
        self.assertEqual(status, 200)
        rollen = {p["benutzer"]: p["admin"] for p in daten["personen"]}
        self.assertEqual(rollen, {"anna": True, "bert": False})
        self.assertEqual(b.anfrage("GET", "/pfoertner/personen")[0], 403)


class AblaufTest(unittest.TestCase):
    """Ein Anmeldedienst mit anna (erste Person, Admin), bert und clara, alle über „Neu anlegen“."""

    @classmethod
    def setUpClass(cls):
        """Anmeldedienst starten und die drei Personen über die Seite anlegen."""
        cls.pf = LaufenderAnmeldedienst()
        try:
            cls.anna, cls.bert, cls.clara = Person("anna", "Anna A"), Person("bert", "Bert B"), Person("clara", "Clara C")
            alle_neu_anlegen(cls.pf, cls.anna, cls.bert, cls.clara)
        except BaseException:
            cls.pf.beenden()
            raise

    @classmethod
    def tearDownClass(cls):
        """Anmeldedienst und Dienste beenden, Temp-Ordner löschen."""
        cls.pf.beenden()

    def anmelden_ok(self, person: Person) -> Browser:
        """Meldet an und erwartet Erfolg -> der Browser."""
        status, b = anmelden(self.pf, person)
        self.assertEqual(status, 200, f"Anmelden {person.benutzer}")
        return b

    def test_ausgabe_der_dienste_steht_im_protokoll(self):
        """Die Dienste der Personen melden sich im Protokoll des Anmeldedienstes (wie in docker logs), mindestens eine Startzeile je Person."""
        protokoll = self.pf.protokoll()
        self.assertGreaterEqual(protokoll.count(DIENST_START), 3, protokoll[-3000:])

    def test_daten_bleiben_je_person_getrennt(self):
        """anna und bert schreiben je einen Tag über die App; keiner sieht den Tag des anderen, auch nicht mit fremdem ho_person-Cookie."""
        a, b = self.anmelden_ok(self.anna), self.anmelden_ok(self.bert)
        for browser, datum in ((a, "2031-05-06"), (b, "2031-05-07")):
            status, _, text = browser.anfrage("PUT", "/api/tag", {"datum": datum, "ho": "06:00"})
            self.assertEqual(status, 200, text)
        export_a = a.anfrage("GET", "/api/export.json")[2]
        export_b = b.anfrage("GET", "/api/export.json")[2]
        self.assertIn(b"2031-05-06", export_a)
        self.assertNotIn(b"2031-05-07", export_a)
        self.assertIn(b"2031-05-07", export_b)
        self.assertNotIn(b"2031-05-06", export_b)
        a.kekse[PERSON] = self.bert.kennung                                # nur die ID untergeschoben: zählt nicht
        export_a2 = a.anfrage("GET", "/api/export.json")[2]
        self.assertNotIn(b"2031-05-07", export_a2)

    def test_schreiben_von_fremder_seite_wird_abgelehnt(self):
        """Ein Schreibzugriff mit Sitzung, aber von einer fremden Seite, kommt nicht durch (Schutz der App greift hinter dem Anmeldedienst)."""
        a = self.anmelden_ok(self.anna)
        status, _, _ = a.anfrage("PUT", "/api/tag", {"datum": "2031-05-08", "ho": "01:00"},
                                 kopf={"Origin": "http://boese.example", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)
        self.assertNotIn(b"2031-05-08", a.anfrage("GET", "/api/export.json")[2])

    def test_abmelden_beendet_die_sitzung(self):
        """Nach dem Abmelden gilt die alte Sitzung nicht mehr, auch nicht, wenn jemand ihren Wert aufgehoben hat."""
        a = self.anmelden_ok(self.anna)
        alte = dict(a.kekse)
        self.assertTrue(angemeldet(a))
        status, _, daten = a.json("POST", "/abmelden", {})
        self.assertEqual((status, daten), (200, {"ok": True}))
        self.assertNotIn(SITZUNG, a.kekse)
        a.kekse = alte                                                     # gestohlenes Cookie wiederverwenden
        self.assertEqual(a.anfrage("GET", "/api/version")[0], 401)

    def test_anzeigename_aendern_wirkt_auf_anmeldeseite(self):
        """Der neue Anzeigename steht auf der Anmeldeseite und im Kopf der Antworten, der alte nicht mehr."""
        b = self.anmelden_ok(self.bert)
        status, _, daten = b.json("POST", "/pfoertner/name", {"name": "Bert Neu"})
        self.assertEqual((status, daten), (200, {"ok": True, "name": "Bert Neu"}))
        try:
            seite = Browser(self.pf).anfrage("GET", "/anmelden")[2].decode()
            namen = [n.strip() for _, n in RADIO.findall(seite)]
            self.assertIn("Bert Neu", namen)
            self.assertNotIn("Bert B", namen)
            kopf = b.anfrage("GET", "/api/version")[1]
            self.assertEqual(urllib.parse.unquote(kopf.get(PERSON_KOPF, "")), "Bert Neu")
        finally:
            b.json("POST", "/pfoertner/name", {"name": self.bert.anzeige})

    def test_anzeigename_doppelt_wird_abgelehnt(self):
        """Den Anzeigenamen einer anderen Person (groß/klein egal) bekommt man nicht."""
        b = self.anmelden_ok(self.bert)
        status, _, daten = b.json("POST", "/pfoertner/name", {"name": self.anna.anzeige.upper()})
        self.assertEqual(status, 400)
        self.assertIn("fehler", daten)

    def test_benutzername_aendern(self):
        """Neuer Benutzername gilt sofort (Kopf der Antworten). War der Anzeigename die Vorgabe (= Benutzername), wandert er mit:
        Auf der echten Anmeldeseite (Auswahl über den Anzeigenamen) steht dann nur der neue Name, und mit ihm klappt die Anmeldung."""
        b = self.anmelden_ok(self.bert)
        self.assertEqual(b.json("POST", "/pfoertner/name", {"name": self.bert.benutzer})[0], 200)   # Anzeigename = Benutzername wie ab Werk
        try:
            status, _, daten = b.json("POST", "/pfoertner/benutzer", {"benutzer": "bert.neu"})
            self.assertEqual((status, daten), (200, {"ok": True, "benutzer": "bert.neu"}))
            self.assertTrue(angemeldet(b), "Sitzung bleibt nach dem Umbenennen")
            self.assertEqual(urllib.parse.unquote(b.anfrage("GET", "/api/version")[1].get(BENUTZER_KOPF, "")), "bert.neu")
            namen = [n.strip() for _, n in RADIO.findall(Browser(self.pf).anfrage("GET", "/anmelden")[2].decode())]
            self.assertIn("bert.neu", namen)
            self.assertNotIn(self.bert.benutzer, namen)
            neu = Person("bert.neu", "bert.neu")                                # ohne ID: nur die Auswahl zählt
            neu.passwort = self.bert.passwort
            status, neu_b = anmelden(self.pf, neu)
            self.assertEqual(status, 200, "Anmeldung mit dem neuen Namen")
            self.assertTrue(angemeldet(neu_b))
        finally:
            b.json("POST", "/pfoertner/benutzer", {"benutzer": self.bert.benutzer})
            b.json("POST", "/pfoertner/name", {"name": self.bert.anzeige})

    def test_admin_routen_nur_fuer_admins(self):
        """bert (kein Admin) bekommt auf Liste und Aktionen 403 und kann niemanden löschen."""
        b = self.anmelden_ok(self.bert)
        if not admin_gebaut(b):
            self.skipTest("Admin-Verwaltung noch nicht gebaut")
        self.assertEqual(b.anfrage("GET", "/pfoertner/personen")[0], 403)
        for pfad, daten in (("/pfoertner/admin/loeschen", {"id": self.anna.kennung}), ("/pfoertner/admin/rolle", {"id": self.bert.kennung, "admin": True}),
                            ("/pfoertner/admin/sperren", {"id": self.anna.kennung, "gesperrt": True})):
            self.assertEqual(b.anfrage("POST", pfad, daten)[0], 403, pfad)
        self.assertEqual(anmelden(self.pf, self.anna)[0], 200)
        self.assertEqual(Browser(self.pf).anfrage("GET", "/pfoertner/personen")[0], 401)

    def test_admin_loescht_person(self):
        """anna löscht clara: claras Sitzung ist tot, ihr Dienst gestoppt, sie steht nicht mehr auf der Anmeldeseite und kommt nicht mehr hinein."""
        a, c = self.anmelden_ok(self.anna), self.anmelden_ok(self.clara)
        if not admin_gebaut(a):
            self.skipTest("Admin-Verwaltung noch nicht gebaut")
        self.assertEqual(c.anfrage("PUT", "/api/tag", {"datum": CLARAS_TAG, "ho": "06:00"})[0], 200)
        port = next(p["port"] for p in self.pf.personen() if p["kennung"] == self.clara.kennung)

        def claras_dienst() -> bool:
            """Antwortet auf ihrem Anschluss noch ihr Dienst? Ihr Tag zeigt es, nicht nur „Anschluss offen“: Den kann inzwischen ein anderer Prozess nutzen."""
            return CLARAS_TAG.encode() in direkt_lesen(port, EXPORT)
        self.assertTrue(claras_dienst())
        status, _, daten = a.json("POST", "/pfoertner/admin/loeschen", {"id": self.clara.kennung})
        self.assertEqual(status, 200, daten)
        self.assertEqual(c.anfrage("GET", "/api/version")[0], 401)
        ende = time.monotonic() + ENDE_WARTEN
        while claras_dienst() and time.monotonic() < ende:
            time.sleep(TAKT)
        self.assertFalse(claras_dienst(), "Dienst von clara läuft noch")
        self.assertNotIn(self.clara.anzeige, Browser(self.pf).anfrage("GET", "/anmelden")[2].decode())
        self.assertNotEqual(anmelden(self.pf, self.clara)[0], 200)
        self.assertTrue(angemeldet(a))
        self.assertEqual(Browser(self.pf).anfrage("GET", "/health")[0], 200)


class SperreTest(unittest.TestCase):
    """Sperre nach Fehlversuchen: eigener Anmeldedienst, damit die Sperren je Adresse die anderen Abläufe nicht treffen."""

    @classmethod
    def setUpClass(cls):
        """Anmeldedienst mit drei Personen: admin (erste), yara (nacheinander), zeno (gleichzeitig)."""
        cls.pf = LaufenderAnmeldedienst()
        try:
            cls.admin, cls.yara, cls.zeno = Person("admin", "Admin"), Person("yara", "Yara"), Person("zeno", "Zeno")
            alle_neu_anlegen(cls.pf, cls.admin, cls.yara, cls.zeno)
        except BaseException:
            cls.pf.beenden()
            raise

    @classmethod
    def tearDownClass(cls):
        """Anmeldedienst und Dienste beenden, Temp-Ordner löschen."""
        cls.pf.beenden()

    def test_fuenf_fehlversuche_sperren(self):
        """Nach 5 falschen Passwörtern ist die Person gesperrt (429), auch das richtige Passwort kommt dann nicht durch."""
        for i in range(SPERR_GRENZE):
            self.assertEqual(anmelden(self.pf, self.yara, "falsch-falsch")[0], 401, f"Versuch {i + 1}")
        self.assertEqual(anmelden(self.pf, self.yara, "falsch-falsch")[0], 429)
        self.assertEqual(anmelden(self.pf, self.yara)[0], 429)
        self.assertEqual(anmelden(self.pf, self.admin)[0], 200, "andere Person bleibt frei")

    def test_gleichzeitige_versuche_umgehen_die_sperre_nicht(self):
        """20 falsche Passwörter gleichzeitig: höchstens Grenze + Puffer werden wirklich geprüft (401), der Rest ist gesperrt (429)."""
        ergebnisse, fehler = [], []

        def versuchen():
            """Ein falscher Anmeldeversuch für zeno; merkt den Status."""
            try:
                ergebnisse.append(anmelden(self.pf, self.zeno, "falsch-falsch")[0])
            except Exception as e:                                          # im Thread: Fehler sammeln statt verschlucken
                fehler.append(repr(e))

        threads = [threading.Thread(target=versuchen) for _ in range(PARALLEL)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(ZEIT)
        self.assertEqual(fehler, [])
        self.assertEqual(len(ergebnisse), PARALLEL)
        geprueft = ergebnisse.count(401)
        self.assertLessEqual(geprueft, SPERR_GRENZE + SPERR_PUFFER, f"Status: {sorted(ergebnisse)}")
        self.assertGreaterEqual(geprueft, SPERR_GRENZE, f"Status: {sorted(ergebnisse)}")
        self.assertEqual(set(ergebnisse), {401, 429})
        self.assertEqual(anmelden(self.pf, self.zeno)[0], 429, "richtiges Passwort nach der Sperre")


def freier_anschluss() -> int:
    """Ein Anschluss, den das System gerade frei vergibt."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def passwort_eintrag(passwort: str) -> dict:
    """Salz, Hash und Rundenzahl wie in der Personenliste (PBKDF2-SHA256 über NFC); wenige Runden, damit der Test schnell bleibt."""
    salz = secrets.token_bytes(16)
    wert = hashlib.pbkdf2_hmac("sha256", unicodedata.normalize("NFC", passwort).encode(), salz, UMZUG_RUNDEN)
    return {"salz": salz.hex(), "hash": wert.hex(), "runden": UMZUG_RUNDEN}


class UmzugAblaufTest(unittest.TestCase):
    """Umzug wie auf der NAS: Ein Anmeldedienst mit pfoertner.json und zwei übernommenen Ordnern (ida mit internem Anschluss und Admin, jonas)
    läuft, beide schreiben einen Tag; Dienst stoppen, „umziehen <neuer Datenordner>“, Dienst ohne PFOERTNER_UEBERNAHME auf dem neuen Datenordner starten:
    beide melden sich mit ihrem Passwort an und sehen nur ihre Daten, ida bleibt Admin, sein interner Anschluss antwortet."""

    def setUp(self):
        """Bestand von Hand schreiben (ohne Import des Moduls), wie ihn PFOERTNER_UEBERNAHME hinterlässt."""
        self.tmp = tempfile.mkdtemp(prefix="anmeldedienst-umzug-")
        self.addCleanup(self._aufraeumen)
        self.ida, self.jonas = Person("ida", "ida"), Person("jonas", "jonas")
        self.ida.kennung, self.jonas.kennung = str(uuid.uuid4()), str(uuid.uuid4())
        self.alt, self.neu = os.path.join(self.tmp, "pfoertner-daten"), os.path.join(self.tmp, "anmeldedienst-daten")
        self.ablage, self.intern = os.path.join(self.tmp, "personen-ablage", "personen"), freier_anschluss()
        personen = []
        for p in (self.ida, self.jonas):
            os.makedirs(os.path.join(self.tmp, "uebernahme", p.benutzer))
            personen.append({"kennung": p.kennung, "benutzer": p.benutzer, "anzeigename": p.anzeige, "port": freier_anschluss(),
                             "ordner": os.path.join(self.tmp, "uebernahme", p.benutzer), **passwort_eintrag(p.passwort)})
        personen[0].update(intern=self.intern, admin=True)
        os.makedirs(self.alt)
        with open(os.path.join(self.alt, "pfoertner.json"), "w", encoding="utf-8") as f:
            json.dump({"personen": personen, "geloescht": [], "geloescht_ordner": []}, f)

    def _aufraeumen(self) -> None:
        """Temp-Ordner löschen; Windows gibt Dateien gerade beendeter Prozesse etwas verzögert frei."""
        for _ in range(20):
            shutil.rmtree(self.tmp, ignore_errors=True)
            if not os.path.exists(self.tmp):
                return
            time.sleep(TAKT)

    def starten(self, daten: str) -> LaufenderAnmeldedienst:
        """Anmeldedienst auf diesem Datenordner mit der Ablage des Bestands; beim Testende beendet."""
        pf = LaufenderAnmeldedienst(self.tmp, PFOERTNER_DATEN=daten, PFOERTNER_PERSONEN=self.ablage)
        self.addCleanup(pf.beenden)
        return pf

    def angemeldet_ok(self, pf: LaufenderAnmeldedienst, person: Person) -> Browser:
        """Meldet an und erwartet Erfolg -> der Browser."""
        status, b = anmelden(pf, person)
        self.assertEqual(status, 200, f"Anmelden {person.benutzer}")
        return b

    def umziehen(self, *args) -> subprocess.CompletedProcess:
        """Befehl „umziehen <neu> …“ bei gestopptem Dienst, Umgebung wie im Container."""
        env = {k: v for k, v in os.environ.items() if k not in UMGEBUNG_WEG and not k.startswith(UMGEBUNG_NEU)}
        env.update(PFOERTNER_DATEN=self.alt, PFOERTNER_PERSONEN=self.ablage, PORT=str(freier_anschluss()), PYTHONIOENCODING="utf-8")
        return subprocess.run([sys.executable, DIENST_PY, "umziehen", self.neu, *args], env=env, capture_output=True, text=True,
                              encoding="utf-8", timeout=ZEIT)

    def test_nach_dem_umzug_wie_vorher(self):
        """Vorher schreiben beide je einen Tag; --probe ändert nichts; nach dem Umzug läuft alles wie vorher, ein zweiter Aufruf ist ein No-op."""
        vorher = self.starten(self.alt)
        for person, datum in ((self.ida, "2031-03-03"), (self.jonas, "2031-03-04")):
            status, _, text = self.angemeldet_ok(vorher, person).anfrage("PUT", "/api/tag", {"datum": datum, "ho": "06:00"})
            self.assertEqual(status, 200, text)
        vorher.beenden()
        probe = self.umziehen("--probe")
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertFalse(os.path.exists(self.neu))
        lauf = self.umziehen()
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertEqual(sorted(os.listdir(self.ablage)), sorted([self.ida.kennung, self.jonas.kennung]))
        self.assertEqual(self.umziehen().returncode, 0)
        nachher = self.starten(self.neu)
        self.assertNotIn("PFOERTNER_UEBERNAHME", nachher.protokoll())
        ida, jonas = self.angemeldet_ok(nachher, self.ida), self.angemeldet_ok(nachher, self.jonas)
        export_ida, export_jonas = (b.anfrage("GET", EXPORT)[2] for b in (ida, jonas))
        self.assertIn(b"2031-03-03", export_ida)
        self.assertNotIn(b"2031-03-04", export_ida)
        self.assertIn(b"2031-03-04", export_jonas)
        self.assertEqual((ida.json("GET", "/pfoertner/personen")[0], jonas.json("GET", "/pfoertner/personen")[0]), (200, 403))
        self.assertTrue(direkt_lesen(self.intern, "/api/version"), "interner Anschluss antwortet nach dem Umzug nicht")


if __name__ == "__main__":
    unittest.main()
