# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Alt-Vertrag des Anmeldedienstes (bis 18.11.2026 „Pförtner“): Was installierte Apps, offene Tabs, Compose-Dateien und vorhandene Datenordner
von außen nutzen, muss nach jeder Umbenennung unverändert gelten (Plan „Anmeldedienst“ S1, Entscheidungen E1 bis E5).

Festgehalten: die 14 Wege /pfoertner/… und /pfoertner.css mit Methode, Status und Feldern der Antwort; der Kopf X-Zeiterfassung-Pfoertner an
jeder 401; eine vorhandene pfoertner.json samt sitzungen.json (Passwort, Geräte-Schlüssel, Sitzung, alte ID-Form, Sperre); die neun Umgebungsnamen
PFOERTNER_*; die Startzeile; die Weiterleitung an den Dienst einer Person; die Geräte-Anmeldung der Apps über app/daten/sicherung.py.

Schwarzkasten wie tests/test_anmeldedienst_ablauf.py: eigener Prozess, echtes HTTP, kein Import des Dienst-Moduls. Die kleinen Helfer (Prozess,
Browser) stehen bewusst hier noch einmal, damit der Vertrag nicht an den Ablauf-Tests hängt. Beim Umzug zog nur der Pfad zum Dienst mit.
Geprüft werden nur Status, Kopfnamen und -werte, JSON-Schlüssel, Datei- und Wegnamen, keine sichtbaren Texte (die ändern sich mit der Umbenennung)."""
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
import time
import unicodedata
import unittest
import uuid

from daten import sicherung
from tests.testhilfen import freier_anschluss  # noqa: E402

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKRIPT = os.path.join(WURZEL, "anmeldedienst", "anmeldedienst.py")   # seit dem Umzug (S4); vorher pfoertner/pfoertner.py
APP = os.path.join(WURZEL, "app", "server.py")
START_ZEILE = re.compile(r"(?:Anmeldedienst|Pförtner) läuft auf Port (\d+) für (\d+) Person\(en\)")
START_WARTEN = 30.0
ENDE_WARTEN = 15.0
TAKT = 0.2
ZEIT = 60                                                  # Sekunden je Anfrage (Passwort-Hash mit voller Rundenzahl)
UMGEBUNG_WEG = ("HO_PLATTFORM", "HO_DATEN")
UMGEBUNG_VORSILBEN = ("PFOERTNER_", "ANMELDEDIENST_")      # geerbte Werte beider Namen fallen weg: es gilt nur, was der Test setzt

ALT_KOPF = "x-zeiterfassung-pfoertner"
KOPF_ANMELDUNG = "anmeldung"
KOPF_GERAET_UNGUELTIG = "geraet-ungueltig"
PERSON_KOPF = "x-zeiterfassung-person"                     # nur auf weitergeleiteten Antworten: so unterscheidet der Test Dienst und App
BENUTZER_KOPF = "x-zeiterfassung-benutzer"
ADMIN_KOPF = "x-zeiterfassung-admin"
SITZUNG = "ho_sitzung"
SITZUNG_SICHER = "__Host-ho_sitzung"                      # neue Sitzungen unter HTTPS (seit 08.12.2026); alte unter SITZUNG gelten weiter
PERSON = "ho_person"
LISTE_ALT = "pfoertner.json"
SITZUNGEN = "sitzungen.json"

CSS_WEG = "/pfoertner.css"
GERAET_WEG = "/pfoertner/geraet"                           # einkompiliert in installierte Apps (app/daten/sicherung.py)
EIGENE_WEGE = (("POST", "/pfoertner/name"), ("POST", "/pfoertner/benutzer"), ("GET", "/pfoertner/personen"), ("POST", "/pfoertner/selbst-loeschen"),
               ("POST", GERAET_WEG), ("GET", "/pfoertner/geraete"), ("POST", "/pfoertner/geraet-entfernen"))
ADMIN_WEGE = tuple(("POST", "/pfoertner/admin/" + e) for e in ("loeschen", "papierkorb/leeren", "papierkorb/zurueck", "passwort-zuruecksetzen",
                                                               "sperren", "neu-anlegen", "rolle"))
WEGE = EIGENE_WEGE + ADMIN_WEGE
MIT_SITZUNG = tuple(w for w in WEGE if w[1] != GERAET_WEG)
POST_WEGE = tuple(w for w in WEGE if w[0] == "POST")

PERSON_FELDER = {"id", "benutzer", "mail", "anzeige", "admin", "gesperrt", "passwort_offen", "geraete", "mail_bestaetigt"}
KORB_FELDER = {"name", "datum", "groesse"}
GERAET_FELDER = {"id", "name", "seit"}
SCHLUESSEL_FORM = re.compile(r"[A-Za-z0-9_-]{43}")
INTERNE_SPUREN = ("Traceback", ".py", "Error")
RUNDEN_1825 = 600_000                                      # Rundenzahl der Passwort-Hashes im Stand 1825; sie steht je Eintrag in der Liste
SALZ_BYTES = 16
FREMD = {"Origin": "http://boese.example", "Sec-Fetch-Site": "cross-site"}
NUR_TEXT = {"Content-Type": "text/plain"}
INTERN_ADRESSE = "127.0.0.2"                               # nicht die Vorgabe 127.0.0.1: so zeigt sich, dass PFOERTNER_INTERN_HOST wirkt
PROXY_ADRESSE = "127.0.0.1"
ADRESSE_A, ADRESSE_B = "203.0.113.7", "203.0.113.8"        # Dokumentations-Adressen (RFC 5737)
ANLAGE_GRENZE = 5                                          # so viele neue Personen je Adresse, dann 429
PROFIL_DATEI = "alt-vertrag.json"


def skript() -> str:
    """Pfad des Dienstes: anmeldedienst/anmeldedienst.py (seit dem Umzug, vorher pfoertner/pfoertner.py)."""
    if not os.path.exists(SKRIPT):
        raise AssertionError(f"Dienst nicht gefunden: {SKRIPT}")
    return SKRIPT


def umgebung(werte: dict) -> dict:
    """Umgebung für Dienst und Befehle: die eigene ohne geerbte PFOERTNER_*/ANMELDEDIENST_*, dazu die gegebenen Werte."""
    env = {k: v for k, v in os.environ.items() if k not in UMGEBUNG_WEG and not k.startswith(UMGEBUNG_VORSILBEN)}
    env.update(PYTHONIOENCODING="utf-8", **werte)
    return env


def befehl(werte: dict, *args) -> str:
    """Führt eine Befehlszeile des Dienstes aus -> ihre Ausgabe; ein Ausgang ungleich 0 ist ein Fehler des Tests."""
    r = subprocess.run([sys.executable, skript(), *args], env=umgebung(werte), capture_output=True, text=True, encoding="utf-8", timeout=ZEIT)
    if r.returncode:
        raise AssertionError(f"{args}: {r.returncode} {r.stderr[-500:]}")
    return r.stdout


def kennung_aus_liste(werte: dict, benutzer: str) -> str:
    """Die ID einer Person laut Befehl „liste“ (Spalten ID, Benutzer, …)."""
    for zeile in befehl(werte, "liste").splitlines():
        spalten = zeile.split("\t")
        if len(spalten) > 1 and spalten[1] == benutzer:
            return spalten[0]
    raise AssertionError(f"{benutzer} fehlt in der Liste")


class LaufenderDienst:
    """Der Dienst als eigener Prozess mit den gegebenen Umgebungswerten; beenden() räumt den Prozessbaum ab, nicht den Ordner."""

    def __init__(self, tmp: str, werte: dict):
        """Startet den Dienst und wartet, bis seine Startzeile den Anschluss nennt und /health 200 meldet."""
        self.tmp, self.port, self.personen = tmp, None, None
        self.log = open(os.path.join(tmp, "dienst.log"), "wb")
        self.prozess = subprocess.Popen([sys.executable, "-u", skript()], env=umgebung(werte), stdout=self.log, stderr=subprocess.STDOUT, cwd=tmp)
        try:
            self._warten_bis_bereit()
        except BaseException:
            self.beenden()
            raise

    def _warten_bis_bereit(self) -> None:
        """Wartet auf Startzeile und /health 200; endet der Prozess vorher oder dauert es zu lange: AssertionError mit dem Protokoll."""
        ende = time.monotonic() + START_WARTEN
        while time.monotonic() < ende and self.prozess.poll() is None:
            treffer = START_ZEILE.search(self.protokoll())
            if treffer:
                self.port, self.personen = int(treffer[1]), int(treffer[2])
                try:
                    if Browser(self).anfrage("GET", "/health")[0] == 200:
                        return
                except OSError:
                    pass
            time.sleep(TAKT)
        raise AssertionError("Dienst startet nicht:\n" + self.protokoll()[-2000:])

    def protokoll(self) -> str:
        """Was der Dienst bisher ausgegeben hat."""
        self.log.flush()
        with open(self.log.name, encoding="utf-8", errors="replace") as f:
            return f.read()

    def beenden(self) -> None:
        """Beendet den Dienst samt der Dienste der Personen (unter Windows den ganzen Prozessbaum)."""
        if self.prozess.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.prozess.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                self.prozess.terminate()
            try:
                self.prozess.wait(ENDE_WARTEN)
            except subprocess.TimeoutExpired:
                self.prozess.kill()
                self.prozess.wait()
        self.log.close()


def ordner_loeschen(tmp: str) -> None:
    """Löscht den Temp-Ordner; Windows gibt Dateien gerade beendeter Prozesse etwas verzögert frei."""
    for _ in range(20):
        shutil.rmtree(tmp, ignore_errors=True)
        if not os.path.exists(tmp):
            return
        time.sleep(TAKT)


class Browser:
    """Ein Browser: führt seine Cookies selbst und schickt Schreibzugriffe wie die eigene Seite (Origin, Sec-Fetch-Site)."""

    def __init__(self, dienst: LaufenderDienst, kekse: dict = None):
        """Browser ohne oder mit gegebenen Cookies."""
        self.dienst, self.kekse = dienst, dict(kekse or {})

    def anfrage(self, methode: str, pfad: str, daten=None, kopf: dict = None, fremd: bool = False, roh: bytes = None):
        """Eine Anfrage -> (Status, Kopf klein geschrieben, Körper). daten (dict) geht als JSON, roh unverändert.
        fremd: ohne Origin und Sec-Fetch-Site (wie eine App). Set-Cookie wird übernommen (Max-Age=0 löscht)."""
        kopf = dict(kopf or {})
        koerper = roh
        if daten is not None:
            koerper = json.dumps(daten).encode()
            kopf.setdefault("Content-Type", "application/json")
        if not fremd:
            kopf.setdefault("Origin", f"http://127.0.0.1:{self.dienst.port}")
            kopf.setdefault("Sec-Fetch-Site", "same-origin")
        if self.kekse:
            kopf.setdefault("Cookie", "; ".join(f"{n}={w}" for n, w in self.kekse.items()))
        v = http.client.HTTPConnection("127.0.0.1", self.dienst.port, timeout=ZEIT)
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
        """Wie anfrage(), der Körper als JSON (None, wenn er keins ist)."""
        status, kopf, text = self.anfrage(methode, pfad, daten, **kw)
        try:
            return status, kopf, json.loads(text)
        except ValueError:
            return status, kopf, None


def angemeldet(b: Browser) -> bool:
    """Hat der Browser eine gültige Sitzung (die App antwortet auf /api/version)?"""
    return b.anfrage("GET", "/api/version")[0] == 200


class AltVertragTest(unittest.TestCase):
    """Gemeinsame Prüfungen der Antworten."""

    tmp = ""

    def fehler_pruefen(self, text: bytes, wo: str = "") -> None:
        """Fehlerantwort im Format {"fehler": …}, ohne Pfade, Programmzeilen oder Ausnahme-Namen."""
        daten = json.loads(text)
        self.assertEqual(set(daten), {"fehler"}, wo)
        klar = text.decode("utf-8")
        for spur in (*INTERNE_SPUREN, self.tmp, self.tmp.replace("\\", "\\\\")):
            self.assertNotIn(spur, klar, wo)

    def vom_dienst_selbst(self, kopf: dict, wo: str = "") -> None:
        """Die Antwort kam vom Anmeldedienst selbst, nicht weitergeleitet von der App einer Person."""
        self.assertNotIn(PERSON_KOPF, kopf, wo)


def passwort_eintrag(passwort: str) -> dict:
    """Salz, Hash und Rundenzahl eines Passworts wie im Stand 1825 (PBKDF2-SHA256 über NFC, Salz 16 Bytes, hex)."""
    salz = secrets.token_bytes(SALZ_BYTES)
    wert = hashlib.pbkdf2_hmac("sha256", unicodedata.normalize("NFC", passwort).encode(), salz, RUNDEN_1825)
    return {"salz": salz.hex(), "hash": wert.hex(), "runden": RUNDEN_1825}


def sha256(wert: str) -> str:
    """sha256 (hex), so stehen Geräte-Schlüssel und Sitzungen in den Dateien."""
    return hashlib.sha256(wert.encode()).hexdigest()


class Bestand:
    """Ein Datenordner, wie ihn eine Installation bis 1825 hinterlässt: pfoertner.json mit drei Personen (anna Admin mit internem Anschluss,
    Geräte-Schlüssel und Sitzung; ben mit der alten ID-Form; clara gesperrt) und sitzungen.json. Von Hand geschrieben, nicht vom heutigen Code:
    Neue Installationen schreiben nach der Umbenennung eine andere Datei, der Bestand bleibt aber so."""
    ANNA, BEN, CLARA = "0f1e2d3c-4b5a-4978-8a6b-5c4d3e2f1a0b", "p1a2b3c4d", "1a2b3c4d-5e6f-4a7b-9c8d-0e1f2a3b4c5d"

    def __init__(self, tmp: str):
        """Schreibt Liste und Sitzungen; merkt Passwörter, Geräte-Schlüssel, Sitzungs-Cookie und Ordner."""
        self.daten, self.personen_ordner = os.path.join(tmp, "daten"), os.path.join(tmp, "personen")
        self.passwort = {k: f"pw-{k}-12345" for k in ("anna", "ben", "clara")}
        self.ordner = {k: os.path.join(self.personen_ordner, k) for k in ("anna", "ben", "clara", "dora")}
        self.intern = freier_anschluss()
        self.schluessel, self.sitzung = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        anna = {"kennung": self.ANNA, "benutzer": "anna", "anzeigename": "Anna Beispiel", "ordner": self.ordner["anna"], "port": freier_anschluss(),
                **passwort_eintrag(self.passwort["anna"]), "intern": self.intern, "admin": True}
        anna["geraete"] = [{"id": uuid.uuid4().hex, "name": "Laptop", "hash": sha256(self.schluessel), "salz": anna["salz"], "seit": "2026-11-18"}]
        ben = {"kennung": self.BEN, "benutzer": "ben", "anzeigename": "Ben Muster", "ordner": self.ordner["ben"], "port": freier_anschluss(),
               **passwort_eintrag(self.passwort["ben"])}
        clara = {"kennung": self.CLARA, "benutzer": "clara", "anzeigename": "Clara Test", "ordner": self.ordner["clara"], "port": freier_anschluss(),
                 **passwort_eintrag(self.passwort["clara"]), "gesperrt": True}
        jetzt = time.time()
        os.makedirs(self.daten)
        self._schreiben(LISTE_ALT, {"personen": [anna, ben, clara], "geloescht": [], "geloescht_ordner": []})
        self._schreiben(SITZUNGEN, {sha256(self.sitzung): {"kennung": self.ANNA, "salz": anna["salz"], "ablauf": jetzt + 86400, "beginn": jetzt}})

    def _schreiben(self, name: str, inhalt: dict) -> None:
        """Schreibt eine JSON-Datei in den Datenordner."""
        with open(os.path.join(self.daten, name), "w", encoding="utf-8") as f:
            json.dump(inhalt, f, ensure_ascii=False, indent=1)

    def liste(self) -> dict:
        """Die Liste, wie sie jetzt auf der Platte steht."""
        with open(os.path.join(self.daten, LISTE_ALT), encoding="utf-8") as f:
            return json.load(f)


class VorhandeneListeTest(AltVertragTest):
    """A1, A3 bis A5: Ein Dienst startet auf einem Bestand aus 1825, nur mit alten Umgebungsnamen; vorher legt der Befehl person-anlegen dora an."""

    @classmethod
    def setUpClass(cls):
        """Bestand schreiben, dora per Befehl anlegen, Dienst starten (SICHER=1, interner Anschluss auf 127.0.0.2, Übernahme von anna)."""
        cls.tmp = tempfile.mkdtemp(prefix="anmeldedienst-alt-")
        try:
            cls.bestand = b = Bestand(cls.tmp)
            cls.werte = {"PFOERTNER_DATEN": b.daten, "PFOERTNER_APP": APP, "PFOERTNER_PERSONEN": b.personen_ordner, "PFOERTNER_PROFILE": "",
                         "PFOERTNER_SICHER": "1", "PFOERTNER_INTERN_HOST": INTERN_ADRESSE, "PFOERTNER_UEBERNAHME": f"anna={b.ordner['anna']}",
                         "PFOERTNER_PAPIERKORB": os.path.join(cls.tmp, "papierkorb"), "HOST": "127.0.0.1", "PORT": "0",
                         "HO_HOSTS": "127.0.0.1:{port}"}
            befehl(cls.werte, "person-anlegen", "dora", "--anzeige", "Dora Probe", b.ordner["dora"], "--passwort-beim-ersten-login")
            cls.dienst = LaufenderDienst(cls.tmp, cls.werte)
        except BaseException:
            ordner_loeschen(cls.tmp)
            raise

    @classmethod
    def tearDownClass(cls):
        """Dienst beenden, Temp-Ordner löschen."""
        cls.dienst.beenden()
        ordner_loeschen(cls.tmp)

    def anmelden(self, kennung: str, passwort: str):
        """Anmelden per JSON wie die App -> (Status, Kopf, Daten, Browser)."""
        b = Browser(self.dienst)
        status, kopf, daten = b.json("POST", "/anmelden", {"kennung": kennung, "passwort": passwort})
        return status, kopf, daten, b

    def test_startzeile_nennt_anschluss_und_personen(self):
        """Startzeile „… läuft auf Port <n> für <k> Person(en)“: anna, ben und dora laufen, clara ist gesperrt."""
        self.assertEqual(self.dienst.personen, 3)
        self.assertGreater(self.dienst.port, 0)

    def test_passwort_aus_der_alten_liste_gilt(self):
        """anna meldet sich mit dem Passwort aus pfoertner.json an; PFOERTNER_SICHER=1 setzt Secure auch über http."""
        status, kopf, daten, b = self.anmelden(Bestand.ANNA, self.bestand.passwort["anna"])
        self.assertEqual((status, daten), (200, {"ok": True}))
        self.assertIn("Secure", kopf.get("set-cookie", ""))
        self.assertEqual(b.kekse.get(PERSON), Bestand.ANNA)
        self.assertTrue(angemeldet(b))

    def test_alte_id_form_gilt(self):
        """ben hat eine ID der alten Form (p und 8 Hex-Zeichen) und meldet sich an."""
        status, _, daten, b = self.anmelden(Bestand.BEN, self.bestand.passwort["ben"])
        self.assertEqual((status, daten), (200, {"ok": True}))
        self.assertTrue(angemeldet(b))

    def test_gesperrte_person_kommt_nicht_hinein(self):
        """clara ist in der Liste gesperrt: auch mit richtigem Passwort keine Sitzung, die 401 trägt den alten Kopf."""
        status, kopf, daten, b = self.anmelden(Bestand.CLARA, self.bestand.passwort["clara"])
        self.assertEqual(status, 401)
        self.assertEqual(kopf.get(ALT_KOPF), KOPF_ANMELDUNG)
        self.assertFalse({SITZUNG, SITZUNG_SICHER} & set(b.kekse))

    def test_sitzung_aus_der_alten_datei_gilt_und_wird_weitergeleitet(self):
        """Das Cookie aus sitzungen.json öffnet die App von anna: Antwort der App mit Person, Benutzer und Admin im Kopf; Schreiben geht durch."""
        b = Browser(self.dienst, {SITZUNG: self.bestand.sitzung, PERSON: Bestand.ANNA})
        status, kopf, _ = b.anfrage("GET", "/api/version")
        self.assertEqual(status, 200)
        self.assertEqual((kopf.get(PERSON_KOPF), kopf.get(BENUTZER_KOPF), kopf.get(ADMIN_KOPF)), ("Anna%20Beispiel", "anna", "1"))
        self.assertEqual(b.anfrage("PUT", "/api/tag", {"datum": "2031-05-06", "ho": "06:00"})[0], 200)
        self.assertIn(b"2031-05-06", b.anfrage("GET", "/api/export.json")[2])

    def test_geraete_schluessel_aus_der_alten_liste_oeffnet_die_ablage(self):
        """A5: Der Geräte-Schlüssel aus pfoertner.json öffnet GET /api/ablage (Liste „dateien“), nichts sonst."""
        b = Browser(self.dienst)
        status, _, daten = b.json("GET", "/api/ablage", kopf={"Authorization": "Bearer " + self.bestand.schluessel}, fremd=True)
        self.assertEqual(status, 200)
        self.assertIn("dateien", daten)
        status, kopf, _ = b.anfrage("GET", "/api/version", kopf={"Authorization": "Bearer " + self.bestand.schluessel}, fremd=True)
        self.assertEqual((status, kopf.get(ALT_KOPF)), (401, KOPF_ANMELDUNG))

    def test_geraete_schluessel_entfernt_nur_fremde_sync_dateien(self):
        """22.11.2026: DELETE /api/ablage/<Sync-Datei> geht mit Geräte-Schlüssel zur App, die dort wie beim PUT prüft (Name, Nachweis, eigene Datei).
        Ohne Schlüssel 401, ein fremder Name öffnet den Schlüssel nicht (401), die Sync-Datei des Servers selbst bleibt (400)."""
        b, bearer = Browser(self.dienst), {"Authorization": "Bearer " + self.bestand.schluessel}
        self.assertEqual(b.json("GET", "/api/ablage", kopf=bearer, fremd=True)[0], 200)
        fremd = "/api/ablage/abgleich-" + "c" * 16 + ".zsich"
        self.assertEqual(b.anfrage("DELETE", fremd, {"nachweis": ""}, fremd=True)[0], 401)
        for pfad in ("/api/ablage/abgleich-xyz.zsich", "/api/ablage/geraet.json", "/api/ablage", "/api/ablage/koppeln"):
            self.assertEqual(b.anfrage("DELETE", pfad, {"nachweis": ""}, kopf=bearer, fremd=True)[0], 401, pfad)
        self.assertEqual(b.anfrage("DELETE", fremd, {"nachweis": ""}, kopf=bearer, fremd=True)[0], 404)          # bei der App angekommen: keine solche Datei
        from daten import sicherung
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.bestand.ordner["anna"])["geraet"])
        self.assertEqual(b.anfrage("DELETE", "/api/ablage/" + eigene, {"nachweis": ""}, kopf=bearer, fremd=True)[0], 400)
        name = fremd.rsplit("/", 1)[1]
        ablage = sicherung.OrdnerZiel(os.path.join(self.bestand.ordner["anna"], "abgleich"))       # eine fremde Datei liegt dort: der Schlüssel allein löscht sie nicht
        ablage.ablegen(name, sicherung.KENNUNG + b"x" * 64)
        self.addCleanup(ablage.loeschen, name)
        self.assertEqual(b.anfrage("DELETE", fremd, {"nachweis": "0" * 64}, kopf=bearer, fremd=True)[0], 403)
        self.assertIn(name, ablage.sync_namen())

    def test_keine_zweite_liste_dienst_und_befehl_nutzen_dieselbe(self):
        """E1: Neben pfoertner.json entsteht keine zweite Liste. dora (Befehl person-anlegen) steht darin (die Anmeldeseite nennt seit N14 keine Namen),
        eine Geräte-Anmeldung von ben schreibt in dieselbe Datei, der Befehl „liste“ liest sie."""
        status, _, daten = Browser(self.dienst).json("POST", GERAET_WEG, {"benutzer": "ben", "passwort": self.bestand.passwort["ben"], "name": "Handy"},
                                                     fremd=True)
        self.assertEqual(status, 200, daten)
        listen = {n for n in os.listdir(self.bestand.daten) if n.endswith(".json")}
        self.assertEqual(listen, {LISTE_ALT, SITZUNGEN})
        personen = {p["benutzer"]: p for p in self.bestand.liste()["personen"]}
        self.assertEqual(sorted(personen), ["anna", "ben", "clara", "dora"])
        self.assertEqual(len(personen["ben"]["geraete"]), 1)
        self.assertNotIn("Dora Probe", Browser(self.dienst).anfrage("GET", "/anmelden")[2].decode())
        self.assertEqual(kennung_aus_liste(self.werte, "dora"), personen["dora"]["kennung"])

    def test_uebernahme_legt_vorhandene_nicht_doppelt_an(self):
        """PFOERTNER_UEBERNAHME nennt anna, die schon in pfoertner.json steht: Es bleibt bei einem Eintrag mit ihrer ID und ihrem Ordner."""
        annas = [p for p in self.bestand.liste()["personen"] if p["benutzer"] == "anna"]
        self.assertEqual([(p["kennung"], p["ordner"]) for p in annas], [(Bestand.ANNA, self.bestand.ordner["anna"])])

    def test_interner_anschluss_auf_intern_host(self):
        """PFOERTNER_INTERN_HOST: Der interne Anschluss von anna lauscht auf 127.0.0.2 und reicht Lesezugriffe ohne Anmeldung durch, auf 127.0.0.1 nicht."""
        v = http.client.HTTPConnection(INTERN_ADRESSE, self.bestand.intern, timeout=ZEIT)
        try:
            v.request("GET", "/api/version", headers={"Host": f"127.0.0.1:{self.bestand.intern}"})
            self.assertEqual(v.getresponse().status, 200)
        finally:
            v.close()
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.bestand.intern), timeout=2).close()


class UmgebungUndWegeTest(AltVertragTest):
    """A3, A4, A6, A7: Ein neuer Dienst nur mit alten Umgebungsnamen. erik kommt über PFOERTNER_UEBERNAHME (Admin), fünf Personen über
    „Neu anlegen“ von einer Adresse hinter dem Proxy. Was ein Test ändert, stellt er zurück oder nutzt eine Person, die nur er verändert."""
    OPFER = ("nina", "sven", "paul", "lena", "sara")

    @classmethod
    def setUpClass(cls):
        """Dienst starten, erik legt sein Passwort fest, die fünf Personen legen sich an (alle von ADRESSE_A über den Proxy)."""
        cls.tmp = tempfile.mkdtemp(prefix="anmeldedienst-alt-")
        try:
            cls._starten()
        except BaseException:
            if hasattr(cls, "dienst"):
                cls.dienst.beenden()
            ordner_loeschen(cls.tmp)
            raise

    @classmethod
    def _starten(cls):
        """Ordner, Profilvorlage, Dienst und Personen anlegen."""
        cls.personen_ordner, cls.korb = os.path.join(cls.tmp, "personen"), os.path.join(cls.tmp, "papierkorb")
        profile = os.path.join(cls.tmp, "profile")
        os.makedirs(profile)
        with open(os.path.join(profile, PROFIL_DATEI), "w", encoding="utf-8") as f:
            f.write("{}")
        cls.werte = {"PFOERTNER_DATEN": os.path.join(cls.tmp, "daten"), "PFOERTNER_APP": APP, "PFOERTNER_PERSONEN": cls.personen_ordner,
                     "PFOERTNER_PROFILE": profile, "PFOERTNER_INTERN_HOST": "127.0.0.1",
                     "PFOERTNER_UEBERNAHME": f"erik={os.path.join(cls.personen_ordner, 'erik')}!admin", "PFOERTNER_PAPIERKORB": cls.korb,
                     "PFOERTNER_PROXY": PROXY_ADRESSE, "HOST": "127.0.0.1", "PORT": "0", "HO_HOSTS": "127.0.0.1:{port}"}
        os.makedirs(cls.werte["PFOERTNER_DATEN"])
        cls.dienst = LaufenderDienst(cls.tmp, cls.werte)
        cls.passwort = {n: f"pw-{n}-12345" for n in ("erik", "olaf") + cls.OPFER}
        cls.erik_id = kennung_aus_liste(cls.werte, "erik")
        cls.erik = Browser(cls.dienst)
        code = re.search(r"Einmal-Code[^:]*: (\S+)", befehl(cls.werte, "einmal-code", cls.erik_id))   # Übernahme nur mit Code, seit Sicherheit Nr. 6 vom Befehl, nie im Protokoll
        status, cls.erik_kopf, _ = cls.erik.anfrage("POST", "/anmelden", {"kennung": cls.erik_id, "passwort": cls.passwort["erik"],
                                                                          "passwort2": cls.passwort["erik"], "code": code[1] if code else ""})
        if status != 200:
            raise AssertionError(f"erik legt sein Passwort fest: {status}")
        if cls.erik.json("POST", "/pfoertner/admin/neu-anlegen", {"offen": True})[0] != 200:   # ab Werk zu, sobald es einen Admin gibt
            raise AssertionError("erik öffnet „Neu anlegen“")
        cls.browser = {n: cls.neu(n, ADRESSE_A)[1] for n in cls.OPFER}

    @classmethod
    def tearDownClass(cls):
        """Dienst beenden, Temp-Ordner löschen."""
        cls.dienst.beenden()
        ordner_loeschen(cls.tmp)

    @classmethod
    def neu(cls, name: str, adresse: str):
        """„Neu anlegen“ per JSON über den Proxy mit X-Forwarded-For -> (Status, Browser)."""
        b = Browser(cls.dienst)
        status, _, _ = b.anfrage("POST", "/neu", {"benutzer": name, "anzeige": name.title(), "passwort": cls.passwort[name],
                                                  "passwort2": cls.passwort[name]}, kopf={"X-Forwarded-For": adresse})
        return status, b

    def admin(self, weg: str, daten: dict):
        """Admin-Aktion als erik -> (Status, Daten); die Antwort kommt vom Dienst selbst."""
        status, kopf, antwort = self.erik.json("POST", "/pfoertner/admin/" + weg, daten)
        self.vom_dienst_selbst(kopf, weg)
        return status, antwort

    def personen(self) -> dict:
        """GET /pfoertner/personen als erik -> die ganze Antwort."""
        return self.erik.json("GET", "/pfoertner/personen")[2]

    def kennung(self, name: str) -> str:
        """ID einer angelegten Person aus ihrem Cookie ho_person."""
        return self.browser[name].kekse[PERSON]

    # --- Umgebung ---

    def test_uebernahme_macht_erik_zum_admin_ohne_secure(self):
        """PFOERTNER_UEBERNAHME legt erik an (Admin, Passwort beim ersten Anmelden); ohne PFOERTNER_SICHER kein Secure über http."""
        self.assertIn(ADMIN_KOPF, self.erik.anfrage("GET", "/api/version")[1])
        self.assertNotIn("Secure", self.erik_kopf.get("set-cookie", ""))
        self.assertTrue(os.path.isdir(os.path.join(self.personen_ordner, "erik")))

    def test_neue_person_unter_personen_mit_profilen(self):
        """PFOERTNER_PERSONEN und PFOERTNER_PROFILE: Der Ordner einer neuen Person ist <personen>/<id>, die Profilvorlage liegt darin unter profile/."""
        ordner = os.path.join(self.personen_ordner, self.kennung("nina"))
        self.assertTrue(os.path.isfile(os.path.join(ordner, "profile", PROFIL_DATEI)))

    def test_proxy_zaehlt_neue_personen_je_weitergeleiteter_adresse(self):
        """PFOERTNER_PROXY: Hinter dem Proxy zählt X-Forwarded-For. Nach fünf Anlagen von ADRESSE_A ist sie gesperrt (429), ADRESSE_B nicht."""
        self.assertEqual(len(self.OPFER), ANLAGE_GRENZE)
        self.assertEqual(self.neu("olaf", ADRESSE_A)[0], 429)
        status, b = self.neu("olaf", ADRESSE_B)
        self.assertEqual(status, 200)
        self.assertTrue(angemeldet(b))

    def korb_eintrag(self, kennung: str) -> dict:
        """Der Eintrag im Papierkorb (laut /pfoertner/personen) zur ID; er liegt auch als Ordner in PFOERTNER_PAPIERKORB."""
        eintrag = next(e for e in self.personen()["papierkorb"] if e["name"].endswith("_" + kennung))
        self.assertEqual(set(eintrag), KORB_FELDER)
        self.assertIn(eintrag["name"], os.listdir(self.korb))
        return eintrag

    def test_papierkorb_loeschen_zurueck_leeren(self):
        """PFOERTNER_PAPIERKORB und die Wege admin/loeschen, admin/papierkorb/zurueck, admin/papierkorb/leeren.
        Andere Tests können eigene Einträge hinterlassen (selbst-loeschen): verglichen wird nur, was dieser Test anlegt."""
        vorher = [e["name"] for e in self.personen()["papierkorb"]]
        self.assertEqual(self.admin("loeschen", {"id": self.kennung("lena")}), (200, {"ok": True}))
        self.assertFalse(angemeldet(self.browser["lena"]))
        name = self.korb_eintrag(self.kennung("lena"))["name"]
        self.assertEqual(self.admin("papierkorb/zurueck", {"name": name, "benutzer": "lena2"}), (200, {"ok": True}))
        lena2 = next(p["id"] for p in self.personen()["personen"] if p["benutzer"] == "lena2")
        self.assertEqual(self.admin("loeschen", {"id": lena2}), (200, {"ok": True}))
        name = self.korb_eintrag(lena2)["name"]
        self.assertEqual(self.admin("papierkorb/leeren", {"name": name}), (200, {"ok": True}))
        self.assertEqual([e["name"] for e in self.personen()["papierkorb"]], vorher)
        self.assertEqual(sorted(os.listdir(self.korb)), sorted(vorher))

    # --- Wege ---

    def test_css_unter_altem_namen(self):
        """GET /pfoertner.css ohne Sitzung: 200, text/css."""
        status, kopf, _ = Browser(self.dienst).anfrage("GET", CSS_WEG)
        self.assertEqual(status, 200)
        self.assertTrue(kopf["content-type"].startswith("text/css"))

    def test_ohne_sitzung_401_mit_altem_kopf(self):
        """Alle 13 Wege mit Sitzung antworten ohne Sitzung 401, Kopf X-Zeiterfassung-Pfoertner: anmeldung; ein mitgeschickter Kopf öffnet nichts."""
        b = Browser(self.dienst)
        for methode, weg in MIT_SITZUNG:
            status, kopf, text = b.anfrage(methode, weg, {} if methode == "POST" else None, kopf={"X-Zeiterfassung-Pfoertner": KOPF_ANMELDUNG})
            self.assertEqual((status, kopf.get(ALT_KOPF)), (401, KOPF_ANMELDUNG), weg)
            self.fehler_pruefen(text, weg)

    def test_fremde_seite_403(self):
        """Alle 14 Wege von einer fremden Seite (mit Sitzung, JSON): 403 vom Dienst selbst, nichts geändert."""
        for methode, weg in WEGE:
            status, kopf, text = self.erik.anfrage(methode, weg, {} if methode == "POST" else None, kopf=FREMD)
            self.assertEqual(status, 403, weg)
            self.vom_dienst_selbst(kopf, weg)
            self.fehler_pruefen(text, weg)

    def test_ohne_json_kopf_415(self):
        """Alle 12 POST-Wege mit Sitzung von der eigenen Seite, aber ohne JSON-Kopf: 415 vom Dienst selbst."""
        for _, weg in POST_WEGE:
            status, kopf, text = self.erik.anfrage("POST", weg, kopf=NUR_TEXT, roh=b"{}")
            self.assertEqual(status, 415, weg)
            self.vom_dienst_selbst(kopf, weg)
            self.fehler_pruefen(text, weg)

    def test_kaputtes_json_ohne_interna(self):
        """Kaputtes JSON auf einem Weg des Dienstes: 400 {"fehler"} ohne interne Details."""
        status, _, text = self.erik.anfrage("POST", "/pfoertner/name", kopf={"Content-Type": "application/json"}, roh=b'{"name": ')
        self.assertEqual(status, 400)
        self.fehler_pruefen(text)

    def test_get_auf_post_weg_geht_an_die_app(self):
        """GET auf einen POST-Weg: mit Sitzung an die App der Person weitergeleitet, ohne Sitzung zur Anmeldung umgeleitet."""
        self.assertIn(PERSON_KOPF, self.erik.anfrage("GET", "/pfoertner/name")[1])
        status, kopf, _ = Browser(self.dienst).anfrage("GET", "/pfoertner/name")
        self.assertEqual((status, kopf.get("location")), (303, "/anmelden"))

    def test_name_und_benutzer_aendern(self):
        """POST /pfoertner/name → {"ok", "name"}, POST /pfoertner/benutzer → {"ok", "benutzer"}; danach zurück."""
        b = self.browser["nina"]
        try:
            status, kopf, daten = b.json("POST", "/pfoertner/name", {"name": "Nina Neu"})
            self.assertEqual((status, daten), (200, {"ok": True, "name": "Nina Neu"}))
            self.vom_dienst_selbst(kopf)
            status, kopf, daten = b.json("POST", "/pfoertner/benutzer", {"benutzer": "nina.neu"})
            self.assertEqual((status, daten), (200, {"ok": True, "benutzer": "nina.neu"}))
            self.vom_dienst_selbst(kopf)
        finally:
            b.json("POST", "/pfoertner/name", {"name": "Nina"})
            b.json("POST", "/pfoertner/benutzer", {"benutzer": "nina"})

    def test_personen_liste_felder(self):
        """GET /pfoertner/personen (Admin): personen mit genau den Feldern, neu_anlegen_offen, papierkorb; vom Dienst selbst."""
        status, kopf, daten = self.erik.json("GET", "/pfoertner/personen")
        self.assertEqual(status, 200)
        self.vom_dienst_selbst(kopf)
        self.assertEqual(set(daten), {"personen", "neu_anlegen_offen", "neu_anlegen_grund", "papierkorb", "mail_versand", "smtp_vorlagen", "smtp"})
        self.assertTrue(daten["personen"])
        for p in daten["personen"]:
            self.assertEqual(set(p), PERSON_FELDER)

    def test_admin_wege_nur_fuer_admins(self):
        """nina (kein Admin) bekommt auf die Liste und alle 7 Admin-Wege 403."""
        b = self.browser["nina"]
        self.assertEqual(b.anfrage("GET", "/pfoertner/personen")[0], 403)
        for _, weg in ADMIN_WEGE:
            status, _, text = b.anfrage("POST", weg, {"id": self.erik_id})
            self.assertEqual(status, 403, weg)
            self.fehler_pruefen(text, weg)

    def test_rolle_geben_und_nehmen(self):
        """POST /pfoertner/admin/rolle {id, admin} → {"ok": true}."""
        self.assertEqual(self.admin("rolle", {"id": self.kennung("nina"), "admin": True}), (200, {"ok": True}))
        self.assertEqual(self.admin("rolle", {"id": self.kennung("nina"), "admin": False}), (200, {"ok": True}))

    def test_neu_anlegen_schalten(self):
        """POST /pfoertner/admin/neu-anlegen {offen} → {"ok": true}; der Schalter steht in der Personenliste."""
        try:
            self.assertEqual(self.admin("neu-anlegen", {"offen": False}), (200, {"ok": True}))
            self.assertIs(self.personen()["neu_anlegen_offen"], False)
        finally:
            self.assertEqual(self.admin("neu-anlegen", {"offen": True}), (200, {"ok": True}))

    def test_sperren_beendet_sitzung(self):
        """POST /pfoertner/admin/sperren {id, gesperrt} → {"ok": true}; die Sitzung der Person endet."""
        self.assertEqual(self.admin("sperren", {"id": self.kennung("sven"), "gesperrt": True}), (200, {"ok": True}))
        self.assertFalse(angemeldet(self.browser["sven"]))
        self.assertEqual(self.admin("sperren", {"id": self.kennung("sven"), "gesperrt": False}), (200, {"ok": True}))

    def test_passwort_zuruecksetzen(self):
        """POST /pfoertner/admin/passwort-zuruecksetzen {id} → {"ok": true}; die Person muss neu festlegen."""
        self.assertEqual(self.admin("passwort-zuruecksetzen", {"id": self.kennung("paul")}), (200, {"ok": True}))
        self.assertFalse(angemeldet(self.browser["paul"]))
        offen = next(p["passwort_offen"] for p in self.personen()["personen"] if p["id"] == self.kennung("paul"))
        self.assertIs(offen, True)

    def test_selbst_loeschen(self):
        """POST /pfoertner/selbst-loeschen {passwort} → {"ok": true}, danach abgemeldet."""
        b = self.browser["sara"]
        status, kopf, daten = b.json("POST", "/pfoertner/selbst-loeschen", {"passwort": self.passwort["sara"]})
        self.assertEqual((status, daten), (200, {"ok": True}))
        self.vom_dienst_selbst(kopf)
        self.assertFalse({SITZUNG, SITZUNG_SICHER} & set(b.kekse))

    def test_geraet_anmelden_ablage_entfernen(self):
        """A4, A5: POST /pfoertner/geraet ohne Cookies wie eine App → {schluessel, id}; der Schlüssel öffnet nur die Ablage,
        GET /pfoertner/geraete zeigt das Gerät, POST /pfoertner/geraet-entfernen macht ihn ungültig (401 geraet-ungueltig)."""
        app = Browser(self.dienst)
        status, kopf, daten = app.json("POST", GERAET_WEG, {"benutzer": "erik", "passwort": self.passwort["erik"], "name": "Testgeraet"}, fremd=True)
        self.assertEqual((status, set(daten)), (200, {"schluessel", "id"}))
        self.vom_dienst_selbst(kopf)
        self.assertRegex(daten["schluessel"], SCHLUESSEL_FORM)
        bearer = {"Authorization": "Bearer " + daten["schluessel"]}
        status, _, ablage = app.json("GET", "/api/ablage", kopf=bearer, fremd=True)
        self.assertEqual((status, ablage.get("dateien")), (200, []))
        status, kopf, _ = app.anfrage("GET", "/api/version", kopf=bearer, fremd=True)
        self.assertEqual((status, kopf.get(ALT_KOPF)), (401, KOPF_ANMELDUNG))
        status, kopf, liste = self.erik.json("GET", "/pfoertner/geraete")
        self.assertEqual(status, 200)
        self.vom_dienst_selbst(kopf)
        geraet = next(g for g in liste["geraete"] if g["id"] == daten["id"])
        self.assertEqual(set(geraet), GERAET_FELDER)
        status, _, antwort = self.erik.json("POST", "/pfoertner/geraet-entfernen", {"id": daten["id"]})
        self.assertEqual((status, antwort), (200, {"ok": True}))
        status, kopf, text = app.anfrage("GET", "/api/ablage", kopf=bearer, fremd=True)
        self.assertEqual((status, kopf.get(ALT_KOPF)), (401, KOPF_GERAET_UNGUELTIG))
        self.fehler_pruefen(text)

    def test_geraet_falsches_passwort_401_mit_altem_kopf(self):
        """POST /pfoertner/geraet mit unbekanntem Benutzer: 401, Kopf anmeldung; ohne JSON-Kopf und ohne Cookies: 415."""
        app = Browser(self.dienst)
        status, kopf, text = app.anfrage("POST", GERAET_WEG, {"benutzer": "niemand", "passwort": "falsch-falsch", "name": "x"}, fremd=True)
        self.assertEqual((status, kopf.get(ALT_KOPF)), (401, KOPF_ANMELDUNG))
        self.fehler_pruefen(text)
        self.assertEqual(app.anfrage("POST", GERAET_WEG, kopf=NUR_TEXT, roh=b"{}", fremd=True)[0], 415)

    def test_app_meldet_sich_ueber_sicherung_an(self):
        """A12: Der Weg der installierten Apps (sicherung.NetzZiel) holt am Dienst einen Schlüssel und liest die Ablage;
        ein ungültiger Schlüssel ergibt „geraet-ungueltig“, falsche Angaben „anmeldung“."""
        adresse = f"http://127.0.0.1:{self.dienst.port}"
        schluessel = sicherung.NetzZiel(adresse, ZEIT).anmelden("erik", self.passwort["erik"], "Desktop")
        self.assertEqual(sicherung.NetzZiel(adresse, ZEIT, schluessel).sync_namen(), [])
        with self.assertRaises(sicherung.AnmeldeFehler) as fehler:
            sicherung.NetzZiel(adresse, ZEIT, "A" * 43).sync_namen()
        self.assertEqual(fehler.exception.grund, KOPF_GERAET_UNGUELTIG)
        with self.assertRaises(sicherung.AnmeldeFehler) as fehler:
            sicherung.NetzZiel(adresse, ZEIT).anmelden("niemand", "falsch-falsch", "Desktop")
        self.assertEqual(fehler.exception.grund, KOPF_ANMELDUNG)


if __name__ == "__main__":
    unittest.main()
