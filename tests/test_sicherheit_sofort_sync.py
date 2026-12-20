# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sofort-Sync zwischen Server und Web-App (Entscheidung des Entwicklers 16.12.2026): Eine offene Seite wartet mit GET /api/stand/warten bzw.
GET /api/ablage/warten (Web-App vom eigenen Server) höchstens wecker.WARTE_FRIST Sekunden und erfährt eine Änderung sofort. Geprüft: Antwort
nur mit dem Stand-Kennzeichen, Frist, begrenzte Plätze, strenge Eingabe, nichts gemerkt, nicht auf 8793, nicht über 8794 ohne Zugang, die
Automatik wacht nach einer Meldung auf. Nur Wegwerf-Ordner und 127.0.0.1."""
import collections
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
import unittest.mock

import server
from daten import sicherung
from daten import sync
from daten import wecker
from routen import anschluesse
from tests.vorlage import SERVER_TAKT
from tests.test_sync_web_1612 import MIT_NODE, funktion, lauf, zeile
from tests.webtext import lesen

PASSWORT = "pruef-passwort-1"
SEITEN_NORMAL = 8                                           # so viele sichtbare Seiten einer Person gelten noch nicht als Missbrauch
KURZE_FRIST = 2.0                                           # statt wecker.WARTE_FRIST: die Tests warten nicht 25 s


class MitServer(unittest.TestCase):
    """Server (Docker) in einem Wegwerf-Ordner mit Sync-Passwort und eigener Sync-Datei; Frist der Warte-Routen verkürzt."""

    plattform = "server"

    def setUp(self):
        """Startet den Dienst und verkürzt die Frist."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        umgebung = unittest.mock.patch.dict(os.environ, HO_PLATTFORM=self.plattform)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        for name, wert in (("WARTE_FRIST", KURZE_FRIST), ("_anfragen", collections.deque())):
            p = unittest.mock.patch.object(wecker, name, wert)
            p.start()
            self.addCleanup(p.stop)
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        self.daten = os.path.join(t.name, "daten")
        self.httpd, self.db = server.erstellen(self.daten, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.port = self.httpd.server_address[1]

    def holen(self, pfad, port=None):
        """GET an den Dienst -> (Status, JSON, Sekunden bis zur Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=10)
        beginn = time.monotonic()
        c.request("GET", pfad, headers={"Host": f"127.0.0.1:{port or self.port}"})
        r = c.getresponse()
        roh = r.read()
        c.close()
        return r.status, json.loads(roh or b"{}"), time.monotonic() - beginn

    def spaeter(self, sekunden, aufgabe):
        """Führt aufgabe nach sekunden in einem eigenen Faden aus."""
        threading.Timer(sekunden, aufgabe).start()


class StandWarten(MitServer):
    """GET /api/stand/warten?seit=<Stand>: antwortet sofort bei anderem Stand, sonst bei der nächsten Änderung oder nach der Frist."""

    def test_anderer_stand_sofort_und_nur_das_kennzeichen(self):
        status, antwort, dauer = self.holen(f"/api/stand/warten?seit={self.db.gen + 7}")
        self.assertEqual((status, antwort), (200, {"stand": self.db.gen}))
        self.assertLess(dauer, KURZE_FRIST / 2)

    def test_ohne_aenderung_nach_der_frist(self):
        status, antwort, dauer = self.holen(f"/api/stand/warten?seit={self.db.gen}")
        self.assertEqual((status, antwort), (200, {"stand": self.db.gen}))
        self.assertGreaterEqual(dauer, KURZE_FRIST * 0.9)

    def test_aenderung_weckt_sofort(self):
        with unittest.mock.patch.object(wecker, "WARTE_FRIST", 5.0):
            vorher = self.db.gen
            self.spaeter(0.2, self.db._geaendert)
            status, antwort, dauer = self.holen(f"/api/stand/warten?seit={vorher}")
        self.assertEqual((status, antwort), (200, {"stand": vorher + 1}))
        self.assertLess(dauer, 2.0)

    def test_nicht_gemerkt(self):
        """Ein „unverändert“ nach der Frist darf nicht als gemerkte Antwort zurückkommen, sonst kreiste die Seite mit Sofort-Antworten."""
        self.assertIn("/api/stand/warten", server.NICHT_MERKEN)
        self.assertIn("/api/ablage/warten", server.NICHT_MERKEN)

    def test_ohne_seit_sofort(self):
        """Erster Blick der Seite: ohne seit sofort der aktuelle Stand."""
        status, antwort, dauer = self.holen("/api/stand/warten")
        self.assertEqual((status, antwort), (200, {"stand": self.db.gen}))
        self.assertLess(dauer, KURZE_FRIST / 2)

    def test_ungueltiger_stand_400(self):
        for seit in ("abc", "-1", "1.5", "9" * 20, "1%00"):
            with self.subTest(seit=seit):
                status, antwort, _ = self.holen(f"/api/stand/warten?seit={seit}")
                self.assertEqual(status, 400)
                self.assertNotIn("Traceback", json.dumps(antwort))

    def test_missbrauch_429_sofort(self):
        with unittest.mock.patch.object(wecker, "_anfragen", collections.deque([time.monotonic()] * wecker.MISSBRAUCH_GRENZE)):
            status, antwort, dauer = self.holen(f"/api/stand/warten?seit={self.db.gen}")
        self.assertEqual(status, 429)
        self.assertLess(dauer, KURZE_FRIST / 2)
        self.assertEqual(set(antwort), {"fehler"})

    def test_plaetze_werden_wieder_frei(self):
        for _ in range(wecker.WARTE_PLAETZE + 2):
            self.assertEqual(self.holen(f"/api/stand/warten?seit={self.db.gen + 1}")[0], 200)
        self.assertEqual(wecker._wartende, [])

    def test_nur_get(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/stand/warten?seit=0", body=b"{}", headers={"Content-Type": "application/json", "Host": f"127.0.0.1:{self.port}"})
        self.assertEqual(c.getresponse().status, 404)
        c.close()


class WeckerPlaetze(unittest.TestCase):
    """wecker.warten direkt: Volle Plätze beenden die älteste Warte-Anfrage mit dem aktuellen Stand, auch wenn sie gerade liest; nie mehr als
    WARTE_PLAETZE zugleich, keine hängenden Fäden, die Antwort ist nur das Kennzeichen; 429 (None) nur über MISSBRAUCH_GRENZE."""

    def setUp(self):
        """Eigene Liste der Wartenden und eigenes Missbrauchsfenster, kurze Frist."""
        for name, wert in (("_wartende", []), ("_anfragen", collections.deque()), ("WARTE_FRIST", KURZE_FRIST * 5)):
            p = unittest.mock.patch.object(wecker, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.stand = ["alt"]

    def starten(self, kennzeichen, seit="alt"):
        """Startet wecker.warten in einem Faden -> (Faden, Ergebnisliste)."""
        ergebnis = []
        faden = threading.Thread(target=lambda: ergebnis.append(wecker.warten(kennzeichen, seit)), daemon=True)
        faden.start()
        return faden, ergebnis

    def bis(self, bedingung):
        """Wartet höchstens KURZE_FRIST, bis bedingung() gilt."""
        ende = time.monotonic() + KURZE_FRIST
        while not bedingung() and time.monotonic() < ende:
            time.sleep(0.01)
        self.assertTrue(bedingung())

    def alle_wecken(self):
        """Neuer Stand und eine Meldung: Jede Warte-Anfrage endet."""
        self.stand[0] = "neu"
        wecker.melden()

    def test_verdraengt_mitten_im_lesen_endet_sofort(self):
        im_lesen, weiter = threading.Event(), threading.Event()
        erstes = [True]

        def langsam():
            """Erstes Lesen blockiert, bis der Test weiter sagt; danach sofort."""
            if erstes[0]:
                erstes[0] = False
                im_lesen.set()
                weiter.wait(KURZE_FRIST)
            return "alt"
        aelteste, ergebnis = self.starten(langsam)
        self.assertTrue(im_lesen.wait(KURZE_FRIST))
        andere = [self.starten(lambda: self.stand[0]) for _ in range(wecker.WARTE_PLAETZE)]
        self.bis(lambda: len(wecker._wartende) == wecker.WARTE_PLAETZE and all(f.is_alive() for f, _ in andere[:-1]))
        weiter.set()                                                     # Verdrängt, während sie las: Sie darf jetzt nicht 25 s schlafen
        aelteste.join(KURZE_FRIST / 2)
        self.assertFalse(aelteste.is_alive(), "verdrängt während des Lesens: muss sofort enden")
        self.assertEqual(ergebnis, ["alt"])
        self.bis(lambda: all(f.is_alive() for f, _ in andere) and len(wecker._wartende) == wecker.WARTE_PLAETZE)
        self.alle_wecken()
        for faden, _ in andere:
            faden.join(KURZE_FRIST)
        self.assertEqual(wecker._wartende, [])

    def test_plaetze_nie_ueberschritten(self):
        hoechstens = [0]
        schloss = threading.Lock()

        def kennzeichen():
            """Merkt, wie viele gerade als wartend gelten."""
            with schloss:
                hoechstens[0] = max(hoechstens[0], len(wecker._wartende))
            return self.stand[0]
        faeden = [self.starten(kennzeichen) for _ in range(wecker.WARTE_PLAETZE * 3)]
        self.bis(lambda: sum(f.is_alive() for f, _ in faeden) == wecker.WARTE_PLAETZE)
        self.alle_wecken()
        for faden, _ in faeden:
            faden.join(KURZE_FRIST)
            self.assertFalse(faden.is_alive(), "kein Faden bleibt hängen")
        self.assertLessEqual(hoechstens[0], wecker.WARTE_PLAETZE)
        self.assertEqual(sorted(e[0] for _, e in faeden), ["alt"] * (len(faeden) - wecker.WARTE_PLAETZE) + ["neu"] * wecker.WARTE_PLAETZE,
                         "verdrängte bekommen den Stand, geweckte den neuen; nichts sonst")
        self.assertEqual(wecker._wartende, [])

    def test_missbrauch_ohne_platz_und_ohne_verdraengen(self):
        for _ in range(wecker.MISSBRAUCH_GRENZE - 1):
            self.assertEqual(wecker.warten(lambda: "neu", "alt"), "neu")
        wartend, ergebnis = self.starten(lambda: self.stand[0])
        self.bis(lambda: len(wecker._wartende) == 1)
        self.assertIsNone(wecker.warten(lambda: "neu", "alt"), "über der Grenze: None (429)")
        self.assertTrue(wartend.is_alive(), "eine abgewiesene Anfrage verdrängt niemanden")
        self.alle_wecken()
        wartend.join(KURZE_FRIST)
        self.assertFalse(wartend.is_alive())

    def test_mehr_seiten_als_plaetze_ohne_429(self):
        """Seiten wie sofortWarten (grundlage.js): nach einer Antwort frühestens ABSTAND nach dem Beginn wieder. Mit mehr Seiten als Plätzen
        verdrängt jede neue Anfrage die älteste, die sofort wieder fragt; das darf bis SEITEN_NORMAL Seiten nie in 429 laufen.
        Zeitachse auf MASSSTAB verkürzt, das Missbrauchsfenster im selben Verhältnis."""
        massstab = 0.1
        abstand = 2.0 * massstab                                         # WARTEN_ABSTAND_MS
        fenster = wecker.MISSBRAUCH_FENSTER * massstab
        abgewiesen, halt = [], threading.Event()

        def seite():
            """Eine sichtbare Seite: fragt bis halt, merkt jede Abweisung."""
            while not halt.is_set():
                beginn = time.monotonic()
                if wecker.warten(lambda: "alt", "alt") is None:
                    abgewiesen.append(1)
                halt.wait(max(0.0, abstand - (time.monotonic() - beginn)))
        with unittest.mock.patch.object(wecker, "MISSBRAUCH_FENSTER", fenster):
            faeden = [threading.Thread(target=seite, daemon=True) for _ in range(SEITEN_NORMAL)]
            for f in faeden:
                f.start()
            time.sleep(fenster * 3)
            halt.set()
            self.stand[0] = "neu"
            wecker.melden()
            for f in faeden:
                f.join(KURZE_FRIST * 5)
        self.assertEqual(abgewiesen, [], f"{SEITEN_NORMAL} offene Seiten laufen in 429")
        self.assertTrue(all(not f.is_alive() for f in faeden))

    def test_fenster_laeuft_ab(self):
        with unittest.mock.patch.object(wecker, "_anfragen", collections.deque([time.monotonic() - wecker.MISSBRAUCH_FENSTER - 1] * wecker.MISSBRAUCH_GRENZE)):
            self.assertEqual(wecker.warten(lambda: "neu", "alt"), "neu")

    def test_getrennt_gibt_platz_sofort_frei(self):
        """Seite weg (Verbindung zu): ConnectionAbortedError binnen eines Takts, Platz frei; der Takt liest das Kennzeichen nicht neu."""
        weg, gelesen, fehler = threading.Event(), [], []

        def kennzeichen():
            """Zählt jedes Lesen."""
            gelesen.append(1)
            return "alt"

        def lauf():
            """wecker.warten mit Prüfung der Verbindung; merkt den Fehler."""
            try:
                wecker.warten(kennzeichen, "alt", weg.is_set)
            except ConnectionAbortedError as e:
                fehler.append(e)
        faden = threading.Thread(target=lauf, daemon=True)
        faden.start()
        self.bis(lambda: len(wecker._wartende) == 1)
        time.sleep(wecker.VERBINDUNG_TAKT * 2.5)
        self.assertTrue(faden.is_alive(), "offene Verbindung wartet weiter")
        self.assertEqual(len(gelesen), 1, "der Takt allein liest das Kennzeichen nicht neu (Ablage: Liste und Hash)")
        weg.set()
        faden.join(wecker.VERBINDUNG_TAKT * 2)
        self.assertFalse(faden.is_alive())
        self.assertEqual(len(fehler), 1)
        self.assertEqual(wecker._wartende, [])

    def test_takt_hoechstens_eine_sekunde(self):
        self.assertGreater(wecker.VERBINDUNG_TAKT, 0)
        self.assertLessEqual(wecker.VERBINDUNG_TAKT, 1.0)


LANGE_FRIST = 10.0                                          # länger als die Prüfzeit: ein freier Platz kommt dann nicht von der Frist
FREI_BINNEN = 2.0                                           # Sekunden, bis ein abgebrochener Platz frei sein muss


class AbbruchGibtPlatzFrei(MitServer):
    """Bricht eine Seite ihre Warte-Anfrage ab (pagehide, Verbergen), gibt der Server den Platz sofort frei und schreibt keine Antwort mehr
    (Entscheidung des Entwicklers 16.12.2026). Echte Verbindungen auf 127.0.0.1; die Frist ist lang, damit nur der Abbruch den Platz freigibt."""

    def setUp(self):
        """Server wie MitServer, Frist LANGE_FRIST, eigene Liste der Wartenden."""
        super().setUp()
        for name, wert in (("WARTE_FRIST", LANGE_FRIST), ("_wartende", [])):
            p = unittest.mock.patch.object(wecker, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def oeffnen(self, pfad):
        """Schickt GET pfad und liest nichts -> offene Verbindung (wartet am Server)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=LANGE_FRIST * 2)
        self.addCleanup(c.close)
        c.request("GET", pfad, headers={"Host": f"127.0.0.1:{self.port}"})
        return c

    def bis(self, bedingung, frist):
        """Wartet höchstens frist Sekunden, bis bedingung() gilt -> ob sie gilt."""
        ende = time.monotonic() + frist
        while not bedingung() and time.monotonic() < ende:
            time.sleep(0.02)
        return bedingung()

    def abbrechen_und_pruefen(self, pfad):
        """Öffnet eine Warte-Anfrage, schließt die Verbindung: der Platz ist binnen FREI_BINNEN frei."""
        c = self.oeffnen(pfad)
        self.assertTrue(self.bis(lambda: len(wecker._wartende) == 1, FREI_BINNEN), "Anfrage wartet nicht")
        c.close()
        self.assertTrue(self.bis(lambda: wecker._wartende == [], FREI_BINNEN), "Platz bleibt nach dem Abbruch belegt")

    def test_abbruch_stand_warten(self):
        self.abbrechen_und_pruefen(f"/api/stand/warten?seit={self.db.gen}")

    def test_abbruch_ablage_warten(self):
        sicherung.passwort_setzen(self.daten, PASSWORT)
        self.assertTrue(sync.synchronisieren(self.db, self.daten, server.ablage_des_servers(self.daten))["ok"])
        stand = self.holen("/api/ablage/warten")[1]["stand"]
        self.abbrechen_und_pruefen(f"/api/ablage/warten?seit={stand}")

    def test_gegenprobe_offene_verbindung_wartet_bis_zur_meldung(self):
        vorher = self.db.gen
        c = self.oeffnen(f"/api/stand/warten?seit={vorher}")
        self.assertTrue(self.bis(lambda: len(wecker._wartende) == 1, FREI_BINNEN))
        time.sleep(wecker.VERBINDUNG_TAKT * 2.5)
        self.assertEqual(len(wecker._wartende), 1, "offene Verbindung behält ihren Platz")
        self.db._geaendert()
        r = c.getresponse()
        self.assertEqual((r.status, json.loads(r.read())), (200, {"stand": vorher + 1}))

    def test_viele_abbrueche_ohne_haengende_faeden(self):
        """Sicherheit: mehr Abbrüche als Plätze nacheinander und zugleich; nie mehr als WARTE_PLAETZE belegt, danach alle frei und die Zahl
        der Fäden wieder wie vorher."""
        faeden_vorher = threading.active_count()
        for _ in range(wecker.WARTE_PLAETZE + 2):
            self.abbrechen_und_pruefen(f"/api/stand/warten?seit={self.db.gen}")
        offen = [self.oeffnen(f"/api/stand/warten?seit={self.db.gen}") for _ in range(wecker.WARTE_PLAETZE * 2)]
        self.assertTrue(self.bis(lambda: len(wecker._wartende) == wecker.WARTE_PLAETZE, FREI_BINNEN))
        self.assertLessEqual(len(wecker._wartende), wecker.WARTE_PLAETZE)
        for c in offen:
            c.close()
        self.assertTrue(self.bis(lambda: wecker._wartende == [], FREI_BINNEN), "Plätze bleiben belegt")
        self.assertTrue(self.bis(lambda: threading.active_count() <= faeden_vorher, FREI_BINNEN), "Fäden hängen")


class AblageWarten(MitServer):
    """GET /api/ablage/warten?seit=<Kennzeichen>: Web-App vom eigenen Server; wacht auf, wenn sich die Liste der Ablage ändert."""

    def setUp(self):
        """Passwort und eigene Sync-Datei des Servers."""
        super().setUp()
        sicherung.passwort_setzen(self.daten, PASSWORT)
        self.assertTrue(sync.synchronisieren(self.db, self.daten, server.ablage_des_servers(self.daten))["ok"])

    def test_erster_blick_sofort_mit_kennzeichen(self):
        status, antwort, dauer = self.holen("/api/ablage/warten")
        self.assertEqual(status, 200)
        self.assertEqual(set(antwort), {"stand"})
        self.assertRegex(antwort["stand"], r"\A[0-9a-f]{16}\Z")
        self.assertLess(dauer, KURZE_FRIST / 2)

    def test_gleiche_liste_wartet_bis_zur_frist(self):
        stand = self.holen("/api/ablage/warten")[1]["stand"]
        status, antwort, dauer = self.holen(f"/api/ablage/warten?seit={stand}")
        self.assertEqual((status, antwort), (200, {"stand": stand}))
        self.assertGreaterEqual(dauer, KURZE_FRIST * 0.9)

    def test_neue_datei_weckt(self):
        stand = self.holen("/api/ablage/warten")[1]["stand"]
        ziel = server.ablage_des_servers(self.daten)
        name = sicherung.sync_name("b" * 16)
        with unittest.mock.patch.object(wecker, "WARTE_FRIST", 5.0):
            self.spaeter(0.2, lambda: ziel.ablegen(name, b"neu"))
            status, antwort, dauer = self.holen(f"/api/ablage/warten?seit={stand}")
        self.assertEqual(status, 200)
        self.assertNotEqual(antwort["stand"], stand)
        self.assertLess(dauer, 2.0)

    def test_ungueltiges_kennzeichen_400(self):
        for seit in ("xyz", "0" * 17, "%2e%2e"):
            with self.subTest(seit=seit):
                self.assertEqual(self.holen(f"/api/ablage/warten?seit={seit}")[0], 400)

    def test_sync_aus_403(self):
        with unittest.mock.patch.object(sync, "aus", return_value=True):
            self.assertEqual(self.holen("/api/ablage/warten")[0], 403)


class NichtAufDerFreigabe(MitServer):
    """8793 (nur die Ablage für Geräte, ohne Zugang): Dort darf niemand Fäden mit Warten belegen."""

    plattform = "desktop"

    def test_ablage_warten_auf_8793_404(self):
        alt, server.FREIGABE_PORT = server.FREIGABE_PORT, 0
        self.addCleanup(setattr, server, "FREIGABE_PORT", alt)
        server.freigabe_schalten(self.httpd.RequestHandlerClass, True, ausdruecklich=True, adresse="127.0.0.1")
        self.addCleanup(server.freigabe_schalten, None, False)
        port = server._freigabe["dienst"].server_address[1]
        for pfad in ("/api/ablage/warten", "/api/stand/warten?seit=0"):
            with self.subTest(pfad=pfad):
                status, _, dauer = self.holen(pfad, port)
                self.assertEqual(status, 404)
                self.assertLess(dauer, KURZE_FRIST / 2)


class NichtUeber8794OhneZugang(MitServer):
    """8794 (Oberfläche fürs Handy): ohne Zugangs-Cookie 403, bevor gewartet wird."""

    plattform = "desktop"

    def test_ohne_cookie_403(self):
        for name, wert in (("netz_adresse", "127.0.0.1"), ("eigene_adressen", ["127.0.0.1"])):
            netz = unittest.mock.patch.object(anschluesse, name, return_value=wert)
            netz.start()
            self.addCleanup(netz.stop)
        alt, anschluesse.OBERFLAECHE_PORT = anschluesse.OBERFLAECHE_PORT, 0
        self.addCleanup(setattr, anschluesse, "OBERFLAECHE_PORT", alt)
        self.addCleanup(anschluesse.oberflaeche_schalten, None, self.daten, False)
        anschluesse.oberflaeche_schalten(self.httpd.RequestHandlerClass, self.daten, True, adresse="127.0.0.1")
        port = anschluesse._oberflaeche["dienst"].server_address[1]
        status, antwort, dauer = self.holen(f"/api/stand/warten?seit={self.db.gen}", port)
        self.assertEqual(status, 403)
        self.assertNotIn("stand", antwort)
        self.assertLess(dauer, KURZE_FRIST / 2)


RUHEN_OBERGRENZE = 8.0                                     # Sekunden: Der volle Abstand wäre 10; unter Last darf das Aufwachen länger dauern


class AutomatikWachtAuf(unittest.TestCase):
    """wecker.ruhen: Die Automatik schläft „abstand“ Sekunden, nach einer Meldung aber nur noch AUFWACHEN_NACH (Bündeln wie sync.EINGANG_BUENDELN)."""

    def test_meldung_kuerzt_den_schlaf(self):
        with unittest.mock.patch.object(wecker, "AUFWACHEN_NACH", 0.3):
            threading.Timer(0.1, wecker.melden).start()
            beginn = time.monotonic()
            self.assertFalse(wecker.ruhen(threading.Event(), 10.0))
        self.assertLess(time.monotonic() - beginn, RUHEN_OBERGRENZE)

    def test_ohne_meldung_der_volle_abstand(self):
        beginn = time.monotonic()
        self.assertFalse(wecker.ruhen(threading.Event(), 0.4))
        self.assertGreaterEqual(time.monotonic() - beginn, 0.35)

    def test_halt_beendet(self):
        halt = threading.Event()
        threading.Timer(0.1, halt.set).start()
        beginn = time.monotonic()
        self.assertTrue(wecker.ruhen(halt, 10.0))
        self.assertLess(time.monotonic() - beginn, RUHEN_OBERGRENZE)

    def test_meldung_waehrend_eines_durchgangs_geht_nicht_verloren(self):
        """Meldet sich eine Änderung, während die Automatik noch arbeitet, schläft sie danach nicht den vollen Abstand."""
        with unittest.mock.patch.object(wecker, "AUFWACHEN_NACH", 0.3):
            gesehen = wecker.zahl()
            wecker.melden()                                                       # mitten im Durchgang
            beginn = time.monotonic()
            self.assertFalse(wecker.ruhen(threading.Event(), 10.0, gesehen))
        self.assertLess(time.monotonic() - beginn, RUHEN_OBERGRENZE)

    def test_ende_von_rueckgaengig_weckt(self):
        """Solange Rückgängig offen ist, überspringt die Automatik den Sync; sein Ende muss sie wecken, sonst wartete der Stand bis 60 s."""
        from daten import rueckgaengig
        attrappe = type("Db", (), {"_rueckgaengig": {"id": "x"}})()
        vorher = wecker.zahl()
        rueckgaengig.verwerfen(attrappe)
        self.assertGreater(wecker.zahl(), vorher)

    def test_automatik_uebergibt_den_stand_vom_beginn_des_durchgangs(self):
        import inspect
        quelle = inspect.getsource(server._lokale_automatik)
        self.assertIn("while not wecker.ruhen(halt, abstand, gesehen):", quelle)
        self.assertIn("gesehen = wecker.zahl()", quelle)

    def test_buendeln_laenger_als_der_eingang(self):
        """Erst nach EINGANG_BUENDELN nimmt die Automatik eine eingegangene Datei (sync._eingang_nehmen); früher wäre der Blick umsonst."""
        self.assertGreater(wecker.AUFWACHEN_NACH, sync.EINGANG_BUENDELN)

    def test_aenderung_und_ablage_melden(self):
        """Quellen der Meldung: jede Änderung der Datenbank und jede Datei, die in der Ablage landet oder verschwindet."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            from tests.vorlage import frisch
            db = frisch(os.path.join(t, "z.db"))
            ziel = sicherung.OrdnerZiel(os.path.join(t, "ablage"))
            name = sicherung.sync_name("c" * 16)
            for schritt in (db._geaendert, lambda: ziel.ablegen(name, b"x"), lambda: ziel.loeschen(name)):
                vorher = wecker.zahl()
                schritt()
                self.assertGreater(wecker.zahl(), vorher)


class DurchDenAnmeldedienst(unittest.TestCase):
    """Der Anmeldedienst reicht die Warte-Anfrage weiter, ohne sie vor der Frist der App abzubrechen (eigene Frist nicht nötig)."""

    def test_weiterleitung_wartet_laenger_als_die_frist(self):
        import re
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "anmeldedienst", "anmelde_weiterleitung.py"), encoding="utf-8") as f:
            weiter_zeit = int(re.search(r"^WEITER_ZEIT = (\d+)", f.read(), re.M)[1])
        self.assertGreater(weiter_zeit, wecker.WARTE_FRIST + 10)


class SeiteWartet(unittest.TestCase):
    """grundlage.js sofortWarten: eine offene Anfrage bei sichtbarer Seite, Änderung sofort, Fehler fällt auf SEITE_TAKT zurück."""

    def setUp(self):
        """Liest grundlage.js."""
        self.g = lesen("grundlage.js")

    def programm(self, antworten, zweiter_aufruf=False, erlaubt="true"):
        """sofortWarten mit erfundenem fetch (Antworten der Reihe nach, danach wird die Seite verborgen) und sofortigem setTimeout."""
        return lauf(zeile(self.g, "const SEITE_TAKT"), zeile(self.g, "const WARTEN_FRIST_MS"), zeile(self.g, "const WARTEN_ABSTAND_MS"), zeile(self.g, "let WARTEN_LAEUFT"),
                    zeile(self.g, "let WARTEN_AUS"), zeile(self.g, "let WARTEN_VERLASSEN"), zeile(self.g, "const ZU_VIELE"), zeile(self.g, "let WARTEN_ABBRUCH"), zeile(self.g, "const WARTEN_ENDE"),
                    "const SERVERFEHLER_AB = 500, modulAn = () => true;",
                    "const document = {hidden: false}; const ohneNetz = () => false; const adressen = [], pausen = []; let aenderungen = 0;",
                    f"const antworten = {json.dumps(antworten)};",
                    "const fetch = async url => { adressen.push(url); const a = antworten.shift(); if (!antworten.length) document.hidden = true;"
                    " if (a === 'netz') throw new Error('weg'); return {ok: a.status === 200, status: a.status, json: async () => ({stand: a.stand})}; };",
                    "const setTimeout = (f, ms) => { pausen.push(ms); f(); };",
                    funktion(self.g, "sofortWarten"),
                    f"const erster = sofortWarten('P', async () => {{ aenderungen++; }}, () => {erlaubt});",
                    f"if ({json.dumps(zweiter_aufruf)}) await sofortWarten('P', async () => {{ aenderungen += 100; }});",
                    "await erster; console.log(JSON.stringify({adressen, pausen, aenderungen, WARTEN_LAEUFT, WARTEN_AUS}));")

    @MIT_NODE
    def test_aenderung_sofort_ohne_seit_beim_ersten_blick(self):
        r = self.programm([{"status": 200, "stand": "a"}, {"status": 200, "stand": "a"}, {"status": 200, "stand": "b"}])
        self.assertEqual(r["adressen"], ["P", "P?seit=a", "P?seit=a"])
        self.assertEqual(r["aenderungen"], 1)
        self.assertFalse(r["WARTEN_LAEUFT"])

    @MIT_NODE
    def test_fehler_faellt_auf_den_takt_zurueck(self):
        for fehler in ({"status": 429}, {"status": 503}, "netz"):
            with self.subTest(fehler=fehler):
                r = self.programm([{"status": 200, "stand": "a"}, fehler, {"status": 200, "stand": "a"}])
                self.assertGreater(r["pausen"][1], 85000)                         # SEITE_TAKT abzüglich der Laufzeit der Anfrage
                self.assertEqual(r["aenderungen"], 0)

    @MIT_NODE
    def test_abweisung_beendet_fuer_diese_seite(self):
        """403/404 (Sync aus, alte App): nicht alle 90 s wieder fragen, sonst stünde jedes Mal ein Fehler in der Konsole (wie SERVER_OHNE_LISTE)."""
        for status in (401, 403, 404):
            with self.subTest(status=status):
                r = self.programm([{"status": 200, "stand": "a"}, {"status": status}, {"status": 200, "stand": "b"}])
                self.assertEqual(len(r["adressen"]), 2)
                self.assertTrue(r["WARTEN_AUS"])

    @MIT_NODE
    def test_nicht_erlaubt_fragt_nicht(self):
        """Wie der Takt: ohne Sync-Erlaubnis oder Automatik (Web-App) keine Anfrage."""
        r = self.programm([{"status": 200, "stand": "a"}], erlaubt="false")
        self.assertEqual(r["adressen"], [])

    @MIT_NODE
    def test_nur_eine_offene_anfrage(self):
        r = self.programm([{"status": 200, "stand": "a"}, {"status": 200, "stand": "a"}], zweiter_aufruf=True)
        self.assertEqual(r["aenderungen"], 0)
        self.assertEqual(len(r["adressen"]), 2)

    def abbruch_programm(self, ausloeser):
        """sofortWartenAn mit einer hängenden ersten Anfrage; ausloeser (pagehide oder verborgen) bricht sie ab, danach kommt die Seite zurück.
        Die zweite Anfrage antwortet, danach wird die Seite verborgen. Ergebnis: Adressen, Pausen, größte Zahl gleichzeitig offener Anfragen,
        ob die erste abgebrochen wurde, Meldungen in console.error/warn."""
        return lauf(zeile(self.g, "const SEITE_TAKT"), zeile(self.g, "const WARTEN_FRIST_MS"), zeile(self.g, "const WARTEN_ABSTAND_MS"), zeile(self.g, "let WARTEN_LAEUFT"),
                    zeile(self.g, "let WARTEN_AUS"), zeile(self.g, "let WARTEN_VERLASSEN"), zeile(self.g, "const ZU_VIELE"), zeile(self.g, "let WARTEN_ABBRUCH"), zeile(self.g, "const WARTEN_ENDE"),
                    "const SERVERFEHLER_AB = 500, modulAn = () => true, ohneNetz = () => false, erlaubt = () => true;",
                    "const document = {hidden: false}; const adressen = [], pausen = [], signale = [], meldungen = []; let offen = 0, hoechstens = 0;",
                    "console.error = console.warn = (...a) => meldungen.push(a.join(' '));",
                    "const zuhoerer = {}, sicht = []; const addEventListener = (typ, f) => { zuhoerer[typ] = f; }; const beimSichtwechsel = f => sicht.push(f);",
                    "const fetch = (url, opt) => { adressen.push(url); signale.push(opt.signal); offen++; hoechstens = Math.max(hoechstens, offen);"
                    " if (adressen.length > 1) { offen--; document.hidden = true; return Promise.resolve({ok: true, status: 200, json: async () => ({stand: 'a'})}); }"
                    " return new Promise((ok, nein) => opt.signal.addEventListener('abort', () => { offen--; nein(new DOMException('weg', 'AbortError')); })); };",
                    "const setTimeout = (f, ms) => { pausen.push(ms); f(); };",
                    funktion(self.g, "wartenAbbrechen"), funktion(self.g, "wartenVerlassen"), funktion(self.g, "sofortWarten"), funktion(self.g, "sofortWartenAn"),
                    "sofortWartenAn('P', async () => {}, erlaubt); await new Promise(r => globalThis.setTimeout(r, 10));",
                    ausloeser,
                    "await new Promise(r => globalThis.setTimeout(r, 10)); const nachAbbruch = WARTEN_LAEUFT;",
                    "document.hidden = false; sicht.forEach(f => f({type: 'visibilitychange'})); await new Promise(r => globalThis.setTimeout(r, 10));",
                    "console.log(JSON.stringify({adressen, pausen, hoechstens, nachAbbruch, ersteAbgebrochen: signale[0].aborted, meldungen, WARTEN_LAEUFT,"
                    " zwischen: globalThis.zwischen ?? null}));")

    @MIT_NODE
    def test_pagehide_bricht_ab(self):
        """Seite verlassen: die offene Anfrage bricht ab (gibt den Platz des Servers frei), ohne Fehlerpfad und ohne Konsolen-Meldung."""
        r = self.abbruch_programm("zuhoerer.pagehide({type: 'pagehide'});")
        self.assertTrue(r["ersteAbgebrochen"])
        self.assertFalse(r["nachAbbruch"])
        self.assertEqual(r["meldungen"], [])
        self.assertTrue(all(p < 85000 for p in r["pausen"]), r["pausen"])     # kein Rückfall auf SEITE_TAKT

    @MIT_NODE
    def test_zurueck_aus_bfcache_fragt_sofort(self):
        """Zurück aus dem bfcache (pageshow mit persisted): die Seite fragt sofort neu, nicht erst beim nächsten Sichtwechsel."""
        r = self.abbruch_programm("zuhoerer.pagehide({type: 'pagehide', persisted: true}); await new Promise(r => globalThis.setTimeout(r, 10));"
                                  " zuhoerer.pageshow?.({type: 'pageshow', persisted: true}); await new Promise(r => globalThis.setTimeout(r, 10));"
                                  " globalThis.zwischen = adressen.length;")
        self.assertEqual(r["zwischen"], 2)
        self.assertEqual(r["hoechstens"], 1)
        self.assertEqual(r["meldungen"], [])

    @MIT_NODE
    def test_nach_pagehide_keine_neue_anfrage(self):
        """Befund Vorab-Abnahme 16.12.2026: pagehide in der Pause zwischen zwei Anfragen (Neuladen) startet keine neue Anfrage der alten Seite,
        auch kein Sichtwechsel danach; erst die Rückkehr aus dem bfcache (pageshow mit persisted) fragt wieder."""
        tick = "await new Promise(r => globalThis.setTimeout(r, 10));"
        r = lauf(zeile(self.g, "const SEITE_TAKT"), zeile(self.g, "const WARTEN_FRIST_MS"), zeile(self.g, "const WARTEN_ABSTAND_MS"), zeile(self.g, "let WARTEN_LAEUFT"),
                 zeile(self.g, "let WARTEN_AUS"), zeile(self.g, "let WARTEN_VERLASSEN"), zeile(self.g, "const ZU_VIELE"), zeile(self.g, "let WARTEN_ABBRUCH"),
                 zeile(self.g, "const WARTEN_ENDE"), "const SERVERFEHLER_AB = 500, modulAn = () => true, ohneNetz = () => false;",
                 "const document = {hidden: false}; const adressen = []; let pause = null;",
                 "const zuhoerer = {}, sicht = []; const addEventListener = (typ, f) => { zuhoerer[typ] = f; }; const beimSichtwechsel = f => sicht.push(f);",
                 "const fetch = async url => { adressen.push(url); return {ok: true, status: 200, json: async () => ({stand: 'a'})}; };",
                 "const setTimeout = f => { pause = f; };",
                 funktion(self.g, "wartenAbbrechen"), funktion(self.g, "wartenVerlassen"), funktion(self.g, "sofortWarten"), funktion(self.g, "sofortWartenAn"),
                 "sofortWartenAn('P', async () => {});", tick,
                 "zuhoerer.pagehide({type: 'pagehide', persisted: true}); pause(); pause = null;", tick, "const nachPagehide = adressen.length;",
                 "sicht.forEach(f => f({type: 'visibilitychange'}));", tick, "const nachSicht = adressen.length;",
                 "zuhoerer.pageshow({type: 'pageshow', persisted: true});", tick,
                 "console.log(JSON.stringify({nachPagehide, nachSicht, nachPageshow: adressen.length}));")
        self.assertEqual(r, {"nachPagehide": 1, "nachSicht": 1, "nachPageshow": 2})

    @MIT_NODE
    def test_verborgen_bricht_ab_und_zurueck_fragt_sofort(self):
        """Verborgen bricht die offene Anfrage ab; beim Zurückkommen fragt die Seite sofort neu, nie zwei Anfragen gleichzeitig."""
        r = self.abbruch_programm("document.hidden = true; sicht.forEach(f => f({type: 'visibilitychange'}));")
        self.assertTrue(r["ersteAbgebrochen"])
        self.assertFalse(r["nachAbbruch"])
        self.assertEqual(r["adressen"], ["P", "P"])
        self.assertEqual(r["hoechstens"], 1)
        self.assertEqual(r["meldungen"], [])
        self.assertTrue(all(p < 85000 for p in r["pausen"]), r["pausen"])

    @MIT_NODE
    def test_neue_anfrage_bricht_alte_ab(self):
        """Vor jeder neuen Warte-Anfrage wird eine noch offene alte abgebrochen: nie zwei Plätze des Servers je Seite."""
        r = lauf(zeile(self.g, "const SEITE_TAKT"), zeile(self.g, "const WARTEN_FRIST_MS"), zeile(self.g, "const WARTEN_ABSTAND_MS"), zeile(self.g, "let WARTEN_LAEUFT"),
                 zeile(self.g, "let WARTEN_AUS"), zeile(self.g, "let WARTEN_VERLASSEN"), zeile(self.g, "const ZU_VIELE"), zeile(self.g, "let WARTEN_ABBRUCH"), zeile(self.g, "const WARTEN_ENDE"),
                 "const SERVERFEHLER_AB = 500, modulAn = () => true, ohneNetz = () => false; const document = {hidden: false};",
                 "const alt = new AbortController(); WARTEN_ABBRUCH = alt;",
                 "const fetch = async () => { document.hidden = true; return {ok: true, status: 200, json: async () => ({stand: 'a'})}; }; const setTimeout = (f, ms) => f();",
                 funktion(self.g, "sofortWarten"), "await sofortWarten('P', async () => {});",
                 "console.log(JSON.stringify({abgebrochen: alt.signal.aborted, grund: alt.signal.reason, gleich: alt.signal.reason === WARTEN_ENDE}));")
        self.assertTrue(r["abgebrochen"])
        self.assertTrue(r["gleich"])

    @MIT_NODE
    def test_zu_viele_ohne_konsole(self):
        """429: still auf den Takt zurück, keine eigene Meldung in der Konsole."""
        r = lauf(zeile(self.g, "const SEITE_TAKT"), zeile(self.g, "const WARTEN_FRIST_MS"), zeile(self.g, "const WARTEN_ABSTAND_MS"), zeile(self.g, "let WARTEN_LAEUFT"),
                 zeile(self.g, "let WARTEN_AUS"), zeile(self.g, "let WARTEN_VERLASSEN"), zeile(self.g, "const ZU_VIELE"), zeile(self.g, "let WARTEN_ABBRUCH"), zeile(self.g, "const WARTEN_ENDE"),
                 "const SERVERFEHLER_AB = 500, modulAn = () => true, ohneNetz = () => false; const document = {hidden: false}; const pausen = [], meldungen = [];",
                 "console.error = console.warn = (...a) => meldungen.push(a.join(' '));",
                 "const fetch = async () => { document.hidden = true; return {ok: false, status: 429}; }; const setTimeout = (f, ms) => { pausen.push(ms); f(); };",
                 funktion(self.g, "sofortWarten"), "await sofortWarten('P', async () => {});", "console.log(JSON.stringify({pausen, meldungen, WARTEN_AUS}));")
        self.assertEqual(r["meldungen"], [])
        self.assertGreater(r["pausen"][0], 85000)
        self.assertFalse(r["WARTEN_AUS"])

    def test_frist_laenger_als_die_des_servers(self):
        self.assertIn("const WARTEN_FRIST_MS = 35000;", self.g)
        self.assertGreater(35, wecker.WARTE_FRIST)

    def test_eingebunden(self):
        """Server, Desktop und Android warten auf den Datenstand, die Web-App vom eigenen Server auf die Liste der Ablage; beide wieder beim Zurückkommen."""
        start, netz = funktion(self.g, "syncStart"), funktion(self.g, "netzAutomatik")
        self.assertIn('sofortWartenAn("api/stand/warten", seiteNeuPruefen)', start)
        self.assertIn('sofortWartenAn(ABLAGE + "/warten", ablageListePruefen, ablageWartenErlaubt)', netz)
        an = funktion(self.g, "sofortWartenAn")
        self.assertIn("beimSichtwechsel(() => document.hidden ? wartenAbbrechen() : sofortWarten(pfad, beiAenderung, erlaubt))", an)
        self.assertIn('addEventListener("pagehide", wartenVerlassen)', an)


if __name__ == "__main__":
    unittest.main()
