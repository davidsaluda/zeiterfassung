# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, zwei Geräte echt: zwei lokale Apps (HO_PLATTFORM=desktop) als eigene Prozesse mit eigenem Datenordner gleichen über
die echten Routen ab. Wege: gemeinsamer Ordner, eigene Ablage über die Freigabe (nur 127.0.0.1) und eine Attrappe der GitHub-Schnittstelle auf
127.0.0.1. Eigene Prozesse, weil die Regeln (konfig.CFG) je Prozess gelten: In einem Prozess teilten zwei Apps ihre Einstellungen.
Alle Daten und Passwörter sind erfunden; es gibt keine Verbindung nach außen."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import http.client
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_github import REPO, TOKEN, Falsch  # noqa: E402
from tests.testhilfen import freier_anschluss  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
PASSWORT = "Nur-ein-Test-2034"
FALSCHES_PASSWORT = "Nur-ein-Test-2035"
MO, DI = "2033-05-02", "2033-05-03"
JETZT, UHR_BEGINN, UHR_GEBUCHT = "2033-05-04T10:00:00", "09:00", "01:00"   # Mittwoch; die Uhr steht, Gehen bucht also genau eine Stunde
FREMDE_DATEI = "abgleich-00000000000000ff.zsich"         # Name wie eine Sync-Datei, Inhalt kaputt
START_WARTEN = 30                                         # Sekunden, bis eine App ihren Anschluss meldet
# Starter je App: wenige PBKDF2-Runden (Tempo), GitHub zeigt auf die Attrappe, die Freigabe auf einen freien Anschluss an 127.0.0.1.
# Die Stempeluhr der Routen sieht die feste Zeit JETZT (Werktag in der Regelarbeitszeit, unabhängig von der Uhrzeit des Laufs).
# Ohne die Automatik von server.py: Synchronisiert wird nur, wenn der Test es sagt.
STARTER = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
import server
from daten import sicherung
from routen import anschluesse
sicherung.RUNDEN = int(os.environ.get("ZG_RUNDEN") or sicherung.RUNDEN_MIN)
sicherung.GitHubZiel.api = os.environ["ZG_GITHUB"]
anschluesse.FREIGABE_PORT = int(os.environ["ZG_FREIGABE"])
anschluesse.netz_adresse = lambda: "127.0.0.1"
anschluesse.eigene_adressen = lambda: ["127.0.0.1"]
from routen import kopplung
kopplung._im_eigenen_netz = lambda ip: ip.is_private   # beide Geräte laufen auf diesem Rechner (Loopback)
from datetime import datetime
from routen import routen_zeiten
from daten import stempel
class Fest(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromisoformat(os.environ["ZG_JETZT"])
routen_zeiten.datetime = stempel.datetime = Fest   # die Stempeluhr holt jetzt über stempel.jetzt()
httpd, db = server.erstellen(sys.argv[2], int(sys.argv[3]))
print(httpd.server_address[1], flush=True)
httpd.serve_forever()
"""


class App:
    """Eine lokale App als eigener Prozess mit eigenem Datenordner; js() spricht ihre Routen wie die Oberfläche (JSON-Kopf, eigene Seite)."""

    def __init__(self, ordner: str, github: str, freigabe: int, port: int = 0, runden: int = 0):
        """runden: PBKDF2-Runden, die die App höchstens annimmt (0: RUNDEN_MIN fürs Tempo). Das Koppeln braucht die vollen: Das Paket
        des anderen Geräts trägt sicherung.RUNDEN von dessen Import (Vorgabewert von packen), nicht die im Starter gesetzten."""
        umgebung = {k: v for k, v in os.environ.items() if not k.startswith("HO_")}
        umgebung.update(HO_PLATTFORM="desktop", ZG_GITHUB=github, ZG_FREIGABE=str(freigabe), ZG_JETZT=JETZT, PYTHONIOENCODING="utf-8",
                        ZG_RUNDEN=str(runden or ""))
        self.ordner, self.freigabe = ordner, freigabe
        self.prozess = subprocess.Popen([sys.executable, "-c", STARTER, APP, ordner, str(port)], env=umgebung,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        zeile = []
        leser = threading.Thread(target=lambda: zeile.append(self.prozess.stdout.readline()), daemon=True)
        leser.start()
        leser.join(START_WARTEN)
        if not zeile or not zeile[0].strip().isdigit():
            self.beenden()
            raise RuntimeError("Die App ist nicht gestartet")
        self.port = int(zeile[0])

    def js(self, methode: str, pfad: str, daten=None):
        """-> (Status, Antwort als dict)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, json.loads(r.read() or b"{}")
        finally:
            c.close()

    def ok(self, methode: str, pfad: str, daten=None) -> dict:
        """Wie js, verlangt aber Status 200."""
        s, d = self.js(methode, pfad, daten)
        assert s == 200, (pfad, s, d)
        return d

    def sync(self, passwort: str = PASSWORT) -> dict:
        """„Jetzt synchronisieren“ wie der Knopf -> Stand mit „letzter“ und „konflikte“."""
        return self.ok("POST", "/api/abgleich/jetzt", {"passwort": passwort})

    def tag(self, datum: str) -> dict:
        """Der Tag aus der Monatsansicht."""
        j, m, _ = datum.split("-")
        return next(t for t in self.ok("GET", f"/api/monat/{j}/{int(m)}")["tage"] if t["datum"] == datum)

    def setzen(self, datum: str, ho: str = "", dst: str = "") -> None:
        """Einen Tag speichern wie das Formular (leer: Tag löschen)."""
        self.ok("PUT", "/api/tag", {"datum": datum, "ho": ho, "dst": dst, "art": "", "notiz": ""})

    def name(self) -> str:
        """Name der Sync-Datei dieser App."""
        return self.ok("GET", "/api/abgleich")["dieses_geraet"]["name"]

    def beenden(self) -> None:
        """Prozess beenden und darauf warten (Windows gibt die Dateien erst danach frei)."""
        self.prozess.kill()
        self.prozess.wait(10)
        self.prozess.stdout.close()


class ZweiGeraete:
    """Fälle für jeden Weg (Mixin). Die Unterklasse richtet den Weg ein (weg_einrichten) und legt eine fremde Datei ab (fremd_ablegen)."""
    NACHWEIS = False                                      # die Ablage weist Schreiben ohne das Passwort ihres Hosts ab (Freigabe)

    def setUp(self):
        """Startet GitHub-Attrappe, A und B mit eigenem Wegwerf-Ordner, setzt das Passwort und richtet den Weg ein."""
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)          # zuerst registriert, läuft zuletzt: erst nach dem Beenden von A und B
        self.github = ThreadingHTTPServer(("127.0.0.1", 0), type("G", (Falsch,), {"dateien": {}, "gemerkt": {}, "sperre": 0}))
        threading.Thread(target=self.github.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.github.server_close)
        self.addCleanup(self.github.shutdown)
        adresse = f"http://127.0.0.1:{self.github.server_address[1]}"
        self.a = App(os.path.join(self.t, "a"), adresse, freier_anschluss())
        self.addCleanup(self.a.beenden)
        self.b = App(os.path.join(self.t, "b"), adresse, freier_anschluss())
        self.addCleanup(self.b.beenden)
        for app in (self.a, self.b):
            app.ok("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})
        self.weg_einrichten()

    def beide(self) -> None:
        """A, dann B, dann A: Danach kennt jede Seite den Stand der anderen."""
        for app in (self.a, self.b, self.a):
            self.assertTrue(app.sync()["letzter"]["ok"], app.ok("GET", "/api/abgleich")["letzter"])

    def test_1_eintrag_wandert_in_beide_richtungen(self):
        self.a.setzen(MO, ho="08:00")
        self.b.setzen(DI, dst="07:30")
        self.beide()
        self.assertEqual((self.b.tag(MO)["ho"], self.a.tag(DI)["dst"]), ("08:00", "07:30"))

    def test_2_gleichzeitig_geaendert_ist_konflikt_und_entscheidung_setzt_sich_durch(self):
        """DESKTOP.md, Regeln 3 und 6: Der eigene Eintrag bleibt, der fremde steht als Konflikt; die Entscheidung gewinnt danach überall."""
        self.a.setzen(MO, ho="08:00")
        self.b.setzen(MO, dst="06:00")
        self.a.sync()
        stand = self.b.sync()
        self.assertEqual([(k["art"], k["schluessel"]) for k in stand["konflikte"]], [("tag", MO)])
        self.assertEqual((self.b.tag(MO)["ho"], self.b.tag(MO)["dst"]), ("", "06:00"))
        self.b.ok("POST", "/api/abgleich/entscheiden", {"art": "tag", "schluessel": MO, "wahl": "hier"})
        self.b.sync()
        stand = self.a.sync()
        self.assertEqual(stand["konflikte"], [])
        self.assertEqual((self.a.tag(MO)["ho"], self.a.tag(MO)["dst"]), ("", "06:00"))

    def test_3_loeschen_wandert_und_papierkorb_holt_zurueck(self):
        self.a.setzen(MO, ho="08:00")
        self.beide()
        self.a.setzen(MO)                                              # Tag leeren = löschen, der Stand davor liegt im Papierkorb von A
        self.beide()
        self.assertEqual(self.b.tag(MO)["ho"], "")
        eintrag = next(e for e in self.a.ok("GET", "/api/papierkorb")["eintraege"] if e["datum"] == MO)
        self.a.ok("POST", "/api/papierkorb/wiederherstellen", {"id": eintrag["id"]})
        self.beide()
        self.assertEqual(self.b.tag(MO)["ho"], "08:00")

    def test_3b_endgueltig_geloeschter_eintrag_kommt_nicht_zurueck(self):
        """N13: Ein endgültig gelöschter Eintrag im Papierkorb bleibt weg, auch nach dem Synchronisieren; der Tag bleibt überall leer."""
        self.a.setzen(MO, ho="08:00")
        self.beide()
        self.a.setzen(MO)
        self.beide()
        eintrag = next(e for e in self.a.ok("GET", "/api/papierkorb")["eintraege"] if e["datum"] == MO)
        self.a.ok("POST", "/api/papierkorb/loeschen", {"id": eintrag["id"]})
        self.beide()
        self.assertFalse(any(e["datum"] == MO for e in self.a.ok("GET", "/api/papierkorb")["eintraege"]))
        self.assertEqual((self.a.tag(MO)["ho"], self.b.tag(MO)["ho"]), ("", ""))

    def test_4_einstellungen_und_abschnitte_wandern(self):
        self.a.ok("POST", "/api/abschnitt", {"von": "2033-01-01", "bis": "2033-12-31", "wochenstunden": 20, "art": "teilzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr"})
        self.a.ok("PUT", "/api/urlaub", {"jahr": 2033, "anspruch": 27})
        self.beide()
        abschnitte = self.b.ok("GET", "/api/abschnitte")["abschnitte"]
        self.assertEqual([(x["von"], x["art"], x["wochenstunden"]) for x in abschnitte], [("2033-01-01", "teilzeit", 20)])
        self.assertEqual(self.b.ok("GET", "/api/urlaub/2033")["anspruch"], 27)

    def test_5_laufende_uhr_bleibt_je_geraet_und_zaehlt_nie_doppelt(self):
        """Die Stempeluhr wandert nicht mit (DESKTOP.md). Bringt der Sync einen Eintrag, der die laufende Uhr schneidet, darf nichts doppelt zählen."""
        heute = JETZT[:10]
        self.a.ok("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": UHR_BEGINN})
        self.b.ok("POST", "/api/stempel", {"aktion": "start", "art": "ho", "beginn": UHR_BEGINN})
        self.beide()
        self.assertTrue(self.a.ok("GET", "/api/stempel")["laeuft"])
        self.assertTrue(self.b.ok("GET", "/api/stempel")["laeuft"])
        self.a.ok("POST", "/api/stempel", {"aktion": "stop"})
        self.assertEqual(self.a.tag(heute)["ho"], UHR_GEBUCHT)
        self.beide()
        self.assertEqual(self.b.tag(heute)["ho"], UHR_GEBUCHT)
        s, _ = self.b.js("POST", "/api/stempel", {"aktion": "stop"})
        self.assertEqual(s, 400)                                       # schneidet den Eintrag von A: abgelehnt, sonst zählte die Stunde zweimal
        self.assertEqual(self.b.tag(heute)["ho"], UHR_GEBUCHT)

    def test_6_geraet_entfernen_und_spaeter_wieder_dabei(self):
        self.a.setzen(MO, ho="08:00")
        self.b.setzen(DI, ho="04:00")
        self.beide()
        name_b = self.b.name()
        self.a.ok("POST", "/api/abgleich/entfernen", {"name": name_b, "passwort": PASSWORT})
        self.assertNotIn(name_b, self.namen())
        self.assertEqual(self.a.tag(DI)["ho"], "04:00")                 # Einträge bleiben
        self.assertTrue(self.b.sync()["letzter"]["ok"])
        self.assertIn(name_b, self.namen())                              # schreibt B wieder, ist es wieder dabei

    def test_7_falsches_passwort_oeffnet_nichts_und_verraet_nichts(self):
        self.b.ok("POST", "/api/abgleich/passwort", {"passwort": FALSCHES_PASSWORT})
        self.b.setzen(MO, ho="08:00")
        stand_b = self.b.sync(FALSCHES_PASSWORT)
        stand = self.a.sync()
        if self.NACHWEIS:                                  # schon die Ablage nimmt die Datei von B nicht an, B erfährt es
            self.assertEqual((stand_b["letzter"]["ok"], stand["letzter"]["gesperrt"]), (False, 0))
            self.assertNotIn(self.b.name(), self.namen())  # die Datei von B liegt nicht in der Ablage von A
        else:
            self.assertEqual((stand["letzter"]["ok"], stand["letzter"]["gesperrt"]), (False, 1))
        self.assertEqual(self.a.tag(MO)["ho"], "")
        for geheim in (PASSWORT, FALSCHES_PASSWORT, TOKEN, self.t):
            self.assertNotIn(geheim, json.dumps(stand) + json.dumps(stand_b))

    def test_8_kaputte_datei_haelt_den_rest_nicht_auf(self):
        self.b.setzen(MO, ho="08:00")
        self.b.sync()
        self.fremd_ablegen(FREMDE_DATEI, b"ZEITSICH" + b"\x00kaputt" * 20)
        stand = self.a.sync()
        self.assertFalse(stand["letzter"]["ok"])
        self.assertEqual(self.a.tag(MO)["ho"], "08:00")
        self.assertNotIn(self.t, json.dumps(stand))


class UeberOrdner(ZweiGeraete, unittest.TestCase):
    """Weg 1: ein gemeinsamer Ordner (wie ein Cloud-Ordner), beide über PUT /api/abgleich {ordner}."""

    def weg_einrichten(self):
        """Richtet den Weg ein: gemeinsamer Ordner für A und B."""
        self.gemeinsam = os.path.join(self.t, "cloud")
        os.makedirs(self.gemeinsam)
        for app in (self.a, self.b):
            app.ok("PUT", "/api/abgleich", {"ordner": self.gemeinsam})

    def namen(self) -> list:
        """Namen der Sync-Dateien im gemeinsamen Ordner."""
        return os.listdir(self.gemeinsam)

    def fremd_ablegen(self, name, roh):
        """Legt eine Datei ohne App in den gemeinsamen Ordner."""
        with open(os.path.join(self.gemeinsam, name), "wb") as f:
            f.write(roh)


class UeberFreigabe(ZweiGeraete, unittest.TestCase):
    """Weg 2: A gibt seine Ablage frei (nur 127.0.0.1), B trägt deren Adresse als eigenen Server ein."""
    NACHWEIS = True

    def weg_einrichten(self):
        """Richtet den Weg ein: A gibt frei, B nutzt die Freigabe als Server."""
        self.assertTrue(self.a.ok("PUT", "/api/abgleich", {"freigabe": True})["freigabe"])
        self.b.ok("PUT", "/api/abgleich", {"server": f"http://127.0.0.1:{self.a.freigabe}"})

    def namen(self) -> list:
        """Namen der Sync-Dateien in der Ablage von A."""
        return os.listdir(os.path.join(self.a.ordner, "abgleich"))

    def fremd_ablegen(self, name, roh):
        """Legt eine Datei ohne App in die Ablage von A."""
        with open(os.path.join(self.a.ordner, "abgleich", name), "wb") as f:
            f.write(roh)


class UeberGitHub(ZweiGeraete, unittest.TestCase):
    """Weg 3: dasselbe Repo bei GitHub (Attrappe auf 127.0.0.1)."""

    def weg_einrichten(self):
        """Richtet den Weg ein: A und B nutzen dasselbe Repo der Attrappe."""
        for app in (self.a, self.b):
            app.ok("PUT", "/api/abgleich", {"github": {"repo": REPO, "token": TOKEN}})

    def namen(self) -> list:
        """Namen der Sync-Dateien im Repo der Attrappe."""
        return list(self.github.RequestHandlerClass.dateien)

    def fremd_ablegen(self, name, roh):
        """Legt eine Datei ohne App in das Repo der Attrappe."""
        self.github.RequestHandlerClass.dateien[name] = roh


if __name__ == "__main__":
    unittest.main()
