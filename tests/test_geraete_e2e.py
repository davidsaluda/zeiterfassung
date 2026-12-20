# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Ende-zu-Ende: Desktop-Geräte synchronisieren über den eigenen Server hinter dem Anmeldedienst (Vertrag „Geräte-Schlüssel“, 18.11.2026).
Echter Anmeldedienst (in diesem Prozess) mit echtem Dienst als Unterprozess, zwei echte App-Instanzen als Desktop-Geräte in Wegwerf-Ordnern.
Nie mit echten Daten: nur erfundene Tage."""
import http.client
import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from datetime import date, timedelta

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "anmeldedienst"))
sys.path.insert(0, os.path.join(WURZEL, "app"))
import anmeldedienst  # noqa: E402
from daten import konfig  # noqa: E402
import server  # noqa: E402
from daten import sicherung  # noqa: E402
from daten import sync  # noqa: E402
from daten.db import Db  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.testhilfen import freier_anschluss as frei  # noqa: E402

APP = os.path.join(WURZEL, "app", "server.py")
TEST_RUNDEN = 1000                                         # schnelle Hashes nur im Test
WARTEN = 30.0                                              # so lange darf der Dienst zum Starten brauchen
BENUTZER = "anna"
PW = "Passwort-anna-123"
PW_NEU = "Passwort-anna-456"
SYNC_PW = "abgleich-passwort-1"
GLEICH = {"Sec-Fetch-Site": "same-origin"}
KOPF = "X-Zeiterfassung-Anmeldedienst"
GROSS = 64 * 1024                                          # alte Körpergrenze des Anmeldedienstes ohne Sitzung


def anfrage_an(port, methode, pfad, koerper=None, kopf=None, sitzung=None):
    """Eine Anfrage an 127.0.0.1:port -> (Status, Kopfzeilen als dict, Körper). koerper als dict geht als JSON."""
    kopf = dict(kopf or {})
    if isinstance(koerper, dict):
        koerper = json.dumps(koerper).encode()
        kopf.setdefault("Content-Type", "application/json")
    if sitzung:
        kopf["Cookie"] = f"{anmeldedienst.SITZUNG_COOKIE}={sitzung}"
    v = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        v.request(methode, pfad, body=koerper, headers=kopf)
        r = v.getresponse()
        kopf = dict(r.getheaders())
        kopf["Set-Cookie"] = [w for n, w in r.getheaders() if n.lower() == "set-cookie"]   # mehrere Cookies: dict behielte nur das letzte
        return r.status, kopf, r.read()
    finally:
        v.close()


def anmeldedienst_starten(daten: str, personen: str, profile: str) -> anmeldedienst.Anmeldedienst:
    """Startet einen Anmeldedienst auf einem freien Anschluss mit den Diensten aus der Liste und wartet, bis /health 200 meldet."""
    pf = anmeldedienst.Anmeldedienst(daten, host="127.0.0.1", port=0, hosts="127.0.0.1:{port}", app=APP, personen_ordner=personen, profile=profile)
    pf.neustart_pause = 0.2
    pf.starten()
    threading.Thread(target=pf.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
    ende = time.monotonic() + WARTEN
    while time.monotonic() < ende:
        if anfrage_an(pf.httpd.server_address[1], "GET", "/health")[0] == 200:
            return pf
        time.sleep(0.2)
    pf.beenden()
    raise AssertionError("Dienst hinter dem Anmeldedienst antwortet nicht")


def anmeldedienst_beenden(pf: anmeldedienst.Anmeldedienst) -> None:
    """Hält Anmeldedienst, Anschluss und Dienste an."""
    pf.beenden()


def aufbau(tmp: str) -> tuple:
    """Personenliste mit anna anlegen -> (Ordner der Liste, Personen-Ordner, Profil-Vorlage, Kennung)."""
    daten = os.path.join(tmp, "anmeldedienst")
    profile = os.path.join(tmp, "profile-vorlage")
    os.makedirs(profile)
    with open(os.path.join(profile, "eigen.json"), "w", encoding="utf-8") as f:
        f.write("{}")
    kennung = anmeldedienst.person_anlegen(os.path.join(daten, anmeldedienst.PERSONEN_DATEI), BENUTZER, os.path.join(tmp, "daten-anna"), PW,
                                       port=frei(), runden=TEST_RUNDEN)["kennung"]
    return daten, os.path.join(tmp, "personen"), profile, kennung


def anmelden(port: int, kennung: str, pw: str = PW):
    """Browser-Anmeldung per JSON -> Sitzungswert (oder None)."""
    _, kopf, _ = anfrage_an(port, "POST", "/anmelden", {"kennung": kennung, "passwort": pw}, GLEICH)
    keks = next((w for w in kopf["Set-Cookie"] if w.startswith(anmeldedienst.SITZUNG_COOKIE + "=")), "")
    return keks.split(";")[0].split("=", 1)[1] if keks else None


class GeraeteHinterAnmeldedienst(unittest.TestCase):
    """Ein Ablauf in Schritten (test_1 … test_9 bauen aufeinander auf): Gerät 1 und 2 melden sich mit Benutzer und Passwort an,
    gleichen ab, Gerät 1 wird entfernt, danach ein neues Passwort."""

    @classmethod
    def setUpClass(cls):
        """Anmeldedienst mit anna starten, danach zwei Desktop-Geräte in diesem Prozess (HO_PLATTFORM erst jetzt: Der Dienst läuft als Server).
        Vorher das Sync-Passwort im Datenordner ihres Dienstes setzen: Ohne nimmt die Ablage nichts an (Server-Fund 16, 09.12.2026)."""
        cls.tmp = tempfile.mkdtemp()
        cls.runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        daten, personen, profile, cls.kennung = aufbau(cls.tmp)
        os.makedirs(os.path.join(cls.tmp, "daten-anna"), exist_ok=True)
        sicherung.passwort_setzen(os.path.join(cls.tmp, "daten-anna"), SYNC_PW)
        cls.liste = os.path.join(daten, anmeldedienst.PERSONEN_DATEI)
        cls.pf = anmeldedienst_starten(daten, personen, profile)
        cls.port = cls.pf.httpd.server_address[1]
        cls.adresse = f"http://127.0.0.1:{cls.port}"
        cls.alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_SICHERUNG_ZIEL")}
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        os.environ["HO_PLATTFORM"] = "desktop"
        cls.antworten = []                                   # alle Antworten der Geräte (für die Prüfung auf den Schlüssel)
        cls.geraete = {}
        for name in ("eins", "zwei"):
            ordner = os.path.join(cls.tmp, "geraet-" + name)
            httpd, db = server.erstellen(ordner, 0)
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            cls.geraete[name] = {"ordner": ordner, "httpd": httpd, "db": db, "port": httpd.server_address[1]}
        cls.ids = {}

    @classmethod
    def tearDownClass(cls):
        """Geräte und Anmeldedienst anhalten, Umgebung zurück, Wegwerf-Ordner löschen."""
        for g in cls.geraete.values():
            g["httpd"].shutdown()
            g["httpd"].server_close()
            getattr(g["db"], "schliessen", lambda: None)()
        anmeldedienst_beenden(cls.pf)
        sicherung.RUNDEN = cls.runden
        for k, v in cls.alt.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        konfig.zuruecksetzen()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def app(cls, geraet, methode, pfad, daten=None):
        """Anfrage an die App eines Geräts -> (Status, JSON oder Rohtext). Jede Antwort wird für test_8 gemerkt."""
        status, kopf, roh = anfrage_an(cls.geraete[geraet]["port"], methode, pfad, daten, GLEICH if daten is not None else None)
        cls.antworten.append(json.dumps(kopf).encode() + roh)
        try:
            return status, json.loads(roh)
        except ValueError:
            return status, roh

    @classmethod
    def einrichten(cls, geraet, **anmeldung):
        """Server-Adresse (und Anmeldung) im Gerät eintragen, wie die Oberfläche es tut."""
        return cls.app(geraet, "PUT", "/api/abgleich", {"server": cls.adresse, **anmeldung})

    @classmethod
    def synchronisieren(cls, geraet):
        """„Jetzt synchronisieren“ -> (Status, Stand)."""
        return cls.app(geraet, "POST", "/api/abgleich/jetzt", {"passwort": SYNC_PW})

    @classmethod
    def schluessel(cls, geraet) -> str:
        """Der gespeicherte Geräte-Schlüssel."""
        return sicherung.geraet_lesen(cls.geraete[geraet]["ordner"]).get("ablage_schluessel") or ""

    @classmethod
    def mit_schluessel(cls, schluessel):
        """GET /api/ablage am Anmeldedienst nur mit Bearer -> (Status, Kopfzeilen)."""
        status, kopf, _ = anfrage_an(cls.port, "GET", "/api/ablage", kopf={"Authorization": "Bearer " + schluessel})
        return status, kopf

    @classmethod
    def geraete_liste(cls):
        """„Meine Geräte“ mit Browser-Sitzung -> Liste."""
        status, _, roh = anfrage_an(cls.port, "GET", "/anmeldedienst/geraete", sitzung=anmelden(cls.port, cls.kennung, cls.aktuelles_pw()))
        assert status == 200, (status, roh)
        return json.loads(roh)["geraete"], roh

    @classmethod
    def aktuelles_pw(cls):
        """Passwort, das gerade gilt (test_9 ändert es)."""
        return getattr(cls, "pw", PW)

    def anmeldung_text(self, geraet) -> str:
        """Zustand der Server-Anmeldung aus GET /api/abgleich als Text."""
        status, stand = self.app(geraet, "GET", "/api/abgleich")
        self.assertEqual(status, 200)
        self.assertIn("server_anmeldung", stand)
        return json.dumps(stand["server_anmeldung"])

    def test_1_server_verlangt_anmeldung(self):
        """Ohne Benutzer/Passwort: klare Meldung, nichts gespeichert; falsches Passwort: abgelehnt, kein Schlüssel."""
        status, antwort = self.einrichten("eins")
        self.assertEqual(status, 400, antwort)
        self.assertIn("Der Server verlangt eine Anmeldung", antwort["fehler"])
        self.assertFalse(sicherung.geraet_lesen(self.geraete["eins"]["ordner"]).get("ablage_adresse"))
        status, antwort = self.einrichten("eins", benutzer=BENUTZER, passwort="falsch-falsch-1")
        self.assertEqual(status, 400, antwort)
        self.assertEqual(self.schluessel("eins"), "")

    def test_2_geraet_eins_richtet_ein_und_gleicht_ab(self):
        """Mit Benutzer und Passwort: Schlüssel gespeichert (43 Zeichen), Passwort nicht; Tag geht auf den Server."""
        status, antwort = self.einrichten("eins", benutzer=BENUTZER, passwort=PW)
        self.assertEqual(status, 200, antwort)
        self.assertEqual(len(self.schluessel("eins")), 43)
        with open(os.path.join(self.geraete["eins"]["ordner"], "geraet.json"), encoding="utf-8") as f:
            self.assertNotIn(PW, f.read())
        self.assertEqual(self.app("eins", "POST", "/api/abgleich/passwort", {"passwort": SYNC_PW})[0], 200)
        self.assertEqual(self.app("eins", "PUT", "/api/tag", {"datum": "2031-03-04", "ho": "07:30"})[0], 200)
        status, stand = self.synchronisieren("eins")
        self.assertEqual((status, stand["letzter"]["ok"]), (200, True), stand)
        liste, _ = self.geraete_liste()
        self.assertEqual(len(liste), 1)
        type(self).ids["eins"] = liste[0]["id"]

    def test_3_geraet_zwei_sieht_den_tag(self):
        """Gerät 2 meldet sich ebenso an und hat danach den Tag von Gerät 1."""
        self.assertEqual(self.einrichten("zwei", benutzer=BENUTZER, passwort=PW)[0], 200)
        self.assertEqual(self.app("zwei", "POST", "/api/abgleich/passwort", {"passwort": SYNC_PW})[0], 200)
        status, stand = self.synchronisieren("zwei")
        self.assertEqual((status, stand["letzter"]["ok"]), (200, True), stand)
        self.assertEqual(self.app("zwei", "GET", "/api/monat/2031/3")[1]["tage"][3]["ho"], "07:30")
        self.assertNotEqual(self.schluessel("eins"), self.schluessel("zwei"))
        liste, roh = self.geraete_liste()
        self.assertEqual(len(liste), 2)
        self.assertEqual({k for g in liste for k in g}, {"id", "name", "seit"})              # nie hash oder salz
        for s in (self.schluessel("eins"), self.schluessel("zwei")):
            self.assertNotIn(s.encode(), roh)
        type(self).ids["zwei"] = next(g["id"] for g in liste if g["id"] != self.ids["eins"])

    def test_4_grosse_sync_datei(self):
        """Eine Sync-Datei über 64 KB geht mit dem Schlüssel durch den Anmeldedienst (kein 413)."""
        db = self.geraete["eins"]["db"]
        db.tage_setzen([(date(2032, 1, 1) + timedelta(days=i), 465, 0, "", secrets.token_urlsafe(225), 0)   # zufällige Anmerkungen lassen sich kaum packen
                        for i in range(500)])                                                         # eine Transaktion: geprüft wird die Datei, nicht das Schreiben
        status, stand = self.synchronisieren("eins")
        self.assertEqual((status, stand["letzter"]["ok"]), (200, True), stand)
        ziel = sicherung.NetzZiel(self.adresse, schluessel=self.schluessel("zwei"))
        eigene = sicherung.sync_name(sicherung.geraet_lesen(self.geraete["eins"]["ordner"])["geraet"])
        ziel.sync_namen()                                                                     # Zufallszahl und Salz für den Lese-Nachweis (seit 10.12.2026)
        sync.schreib_schluessel_setzen(self.geraete["eins"]["ordner"], ziel, None)           # „eins“ kennt den Schlüssel des Servers
        self.assertGreater(len(ziel.lesen(eigene)), GROSS)
        status, stand = self.synchronisieren("zwei")
        self.assertEqual((status, stand["letzter"]["ok"]), (200, True), stand)
        self.assertEqual(self.app("zwei", "GET", "/api/monat/2033/5")[1]["tage"][13]["ho"], "07:45")   # 14.05.2033 = letzter der 500 Tage

    def test_5_nur_bearer_nur_ablage(self):
        """Der Schlüssel öffnet nur /api/ablage; alles andere 401 mit Kopf „anmeldung“."""
        bearer = {"Authorization": "Bearer " + self.schluessel("zwei")}
        self.assertEqual(self.mit_schluessel(self.schluessel("zwei"))[0], 200)
        for pfad in ("/api/version", "/api/export.json", "/anmeldedienst/geraete"):
            status, kopf, _ = anfrage_an(self.port, "GET", pfad, kopf=bearer)
            self.assertEqual(status, 401, pfad)
        status, kopf = self.mit_schluessel(secrets.token_urlsafe(32))
        self.assertEqual((status, kopf.get(KOPF)), (401, "geraet-ungueltig"))
        status, kopf, _ = anfrage_an(self.port, "GET", "/api/ablage")
        self.assertEqual((status, kopf.get(KOPF)), (401, "anmeldung"))

    def test_6_geraet_eins_entfernt(self):
        """„Meine Geräte“: Gerät 1 entfernen -> seine Synchronisierung meldet geraet-ungueltig, Gerät 2 läuft weiter."""
        alt_eins = self.schluessel("eins")
        sitzung = anmelden(self.port, self.kennung)
        status, _, roh = anfrage_an(self.port, "POST", "/anmeldedienst/geraet-entfernen", {"id": self.ids["eins"]}, GLEICH, sitzung)
        self.assertEqual(status, 200, roh)
        self.assertEqual([g["id"] for g in self.geraete_liste()[0]], [self.ids["zwei"]])
        status, kopf = self.mit_schluessel(alt_eins)
        self.assertEqual((status, kopf.get(KOPF)), (401, "geraet-ungueltig"))
        self.synchronisieren("eins")
        self.assertIn("geraet-ungueltig", self.anmeldung_text("eins"))
        self.assertEqual(self.app("zwei", "PUT", "/api/tag", {"datum": "2031-03-05", "ho": "06:00"})[0], 200)
        status, stand = self.synchronisieren("zwei")
        self.assertEqual((status, stand["letzter"]["ok"]), (200, True), stand)
        self.assertNotIn("geraet-ungueltig", self.anmeldung_text("zwei"))

    def test_7_schluessel_nicht_in_dateien(self):
        """Der Schlüssel steht nur in geraet.json, nicht in Datenbank, Sicherungen oder Exporten auf der Platte."""
        for name, g in self.geraete.items():
            s = self.schluessel(name).encode() or b"-nie-"
            for wurzel, _, dateien in os.walk(g["ordner"]):
                for datei in dateien:
                    if datei != "geraet.json":
                        with open(os.path.join(wurzel, datei), "rb") as f:
                            self.assertNotIn(s, f.read(), os.path.join(wurzel, datei))

    def test_8_schluessel_in_keiner_antwort(self):
        """Weder Stand, Export, Sicherung noch irgendeine bisherige Antwort der App enthält den Schlüssel."""
        for geraet in self.geraete:
            for pfad in ("/api/abgleich", "/api/export.json", "/api/export.csv", "/api/sicherung", "/api/sicherung/info", "/api/sicherung/liste"):
                self.app(geraet, "GET", pfad)
        schluessel = [self.schluessel(g).encode() for g in self.geraete if self.schluessel(g)]
        self.assertTrue(schluessel)
        for s in schluessel:
            for antwort in self.antworten:
                self.assertNotIn(s, antwort)

    def test_9_neues_passwort_macht_alle_ungueltig(self):
        """Neues Passwort (neues Salz): auch Gerät 2 ist abgemeldet; die Liste bleibt ohne gültige Geräte nutzbar."""
        alt_zwei = self.schluessel("zwei")
        anmeldedienst.passwort_setzen(self.liste, self.kennung, PW_NEU, runden=TEST_RUNDEN)
        type(self).pw = PW_NEU
        status, kopf = self.mit_schluessel(alt_zwei)
        self.assertEqual((status, kopf.get(KOPF)), (401, "geraet-ungueltig"))
        self.synchronisieren("zwei")
        self.assertIn("geraet-ungueltig", self.anmeldung_text("zwei"))
        status, antwort = self.einrichten("zwei", benutzer=BENUTZER, passwort=PW_NEU)  # neu anmelden geht wieder
        self.assertEqual(status, 200, antwort)
        self.assertEqual(self.mit_schluessel(self.schluessel("zwei"))[0], 200)


class SitzungUeberlebtNeustart(unittest.TestCase):
    """Eigener Anmeldedienst: Die Browser-Sitzung gilt nach einem Neustart des Anmeldedienstes weiter."""

    def setUp(self):
        """Personenliste in einem Wegwerf-Ordner."""
        self.tmp = tempfile.mkdtemp()
        self.daten, self.personen, self.profile, self.kennung = aufbau(self.tmp)
        self.pf = None

    def tearDown(self):
        """Anmeldedienst anhalten, Ordner löschen."""
        if self.pf is not None:
            anmeldedienst_beenden(self.pf)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sitzung_nach_neustart(self):
        """Anmelden, Anmeldedienst neu starten (neuer Prozesszustand), dieselbe Sitzung kommt weiter durch; eine erfundene nicht."""
        self.pf = anmeldedienst_starten(self.daten, self.personen, self.profile)
        sitzung = anmelden(self.pf.httpd.server_address[1], self.kennung)
        self.assertTrue(sitzung)
        self.assertEqual(anfrage_an(self.pf.httpd.server_address[1], "GET", "/api/version", sitzung=sitzung)[0], 200)
        anmeldedienst_beenden(self.pf)
        self.pf = None
        self.pf = anmeldedienst_starten(self.daten, self.personen, self.profile)
        port = self.pf.httpd.server_address[1]
        self.assertEqual(anfrage_an(port, "GET", "/api/version", sitzung=sitzung)[0], 200)
        self.assertEqual(anfrage_an(port, "GET", "/api/version", sitzung="erfunden")[0], 401)


class NachweisHinterAnmeldedienst(unittest.TestCase):
    """Schreib-Nachweis der Ablage (seit 21.11.2026) durch den Anmeldedienst: Der Dienst der Person hat ein Sync-Passwort. Feld „nachweis“ der Liste
    und des PUT sowie der 403-Text ABLAGE_NACHWEIS kommen unverändert durch; zwei Geräte mit Geräte-Schlüssel und Passwort gleichen ab."""

    @classmethod
    def setUpClass(cls):
        """Anmeldedienst mit anna starten; vorher das Sync-Passwort im Datenordner ihres Dienstes setzen (wie „Passwort festlegen“ dort)."""
        cls.tmp = tempfile.mkdtemp()
        cls.runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        daten, personen, profile, _ = aufbau(cls.tmp)
        os.makedirs(os.path.join(cls.tmp, "daten-anna"), exist_ok=True)
        sicherung.passwort_setzen(os.path.join(cls.tmp, "daten-anna"), SYNC_PW)
        cls.pf = anmeldedienst_starten(daten, personen, profile)
        cls.adresse = f"http://127.0.0.1:{cls.pf.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        """Anmeldedienst anhalten, Runden zurück, Wegwerf-Ordner löschen."""
        anmeldedienst_beenden(cls.pf)
        sicherung.RUNDEN = cls.runden
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def geraet(self, name):
        """Ein Gerät mit eigenem Ordner, demselben Sync-Passwort (eigenes Salz) und Geräte-Schlüssel -> (Db, Ordner, Ziel)."""
        ordner = os.path.join(self.tmp, "nachweis-" + name)
        os.makedirs(ordner)
        db = Db(os.path.join(ordner, "zeiterfassung.db"), sicherung.geraet_lesen(ordner)["geraet"])
        self.addCleanup(getattr(db, "schliessen", lambda: None))
        sicherung.passwort_setzen(ordner, SYNC_PW)
        ziel = lambda: sicherung.NetzZiel(self.adresse, schluessel=schluessel)   # noqa: E731  je Lauf ein frisches Ziel, wie die App
        schluessel = sicherung.NetzZiel(self.adresse).anmelden(BENUTZER, PW, name)
        return db, ordner, ziel

    def liegt(self, ordner, ziel) -> bool:
        """Liegt die Datei des Geräts in der Ablage?"""
        return sicherung.sync_name(sicherung.geraet_lesen(ordner)["geraet"]) in ziel().sync_namen()

    def test_nachweis_und_abweisung_kommen_durch(self):
        (a, oa, za), (b, ob, zb) = self.geraet("a"), self.geraet("b")
        z = za()
        z.sync_namen()
        self.assertTrue(z.ankuendigung)                                     # Feld „nachweis“ der Liste kommt durch den Anmeldedienst
        a.tag_setzen(date(2028, 2, 29), 480, 0, "", "Schalttag")
        with unittest.mock.patch.object(sicherung.NetzZiel, "nachweis_holen", lambda ziel, *x: None):
            r = sync.synchronisieren(a, oa, za(), SYNC_PW)
        self.assertEqual((r["ok"], r["fehler"]), (False, sicherung.ABLAGE_NACHWEIS))       # 403-Text kommt durch
        self.assertFalse(self.liegt(oa, za))
        self.assertTrue(sync.synchronisieren(a, oa, za(), SYNC_PW)["ok"])
        self.assertTrue(sync.synchronisieren(b, ob, zb(), SYNC_PW)["ok"])
        self.assertTrue(self.liegt(oa, za) and self.liegt(ob, zb))
        self.assertEqual([(t.datum, t.ho) for t in b.tage(2028)], [(date(2028, 2, 29), 480)])


if __name__ == "__main__":
    unittest.main()
