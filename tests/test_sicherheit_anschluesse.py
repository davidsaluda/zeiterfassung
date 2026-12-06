# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheit der Anschlüsse und der Kopplung (Prüfung vom 19.11.2026): Stand der Kopplung unter dem Schloss lesen, Freigabe der Ablage (8793)
nur im Netz, in dem die Person sie eingeschaltet hat, Koppeln ersetzt einen eigenen Server nur nach Bestätigung. Nur Wegwerf-Ordner, nur 127.0.0.1."""
import base64
import inspect
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
import urllib.error
import urllib.request

from routen import anschluesse
from routen import kopplung
from routen import routen_sync
import server
from daten import sicherung
from tests.vorlage import SERVER_TAKT
from tests.webtext import WEB

# Zwei Adressen im eigenen Rechner (Loopback): 8793 und 8794 binden an die Adresse des Netzes, also muss sie hier bindbar sein. Kein Heimnetz.
HIER, FREMD = "127.0.0.1", "127.0.0.2"
PASSWORT = "pruef-passwort-1"
CODE = base64.b32encode(bytes([127, 0, 0, 1]) + b"abcdef").decode()      # gültige Form: Adresse im eigenen Rechner, sechs Byte Geheimnis


def von_aussen_gesperrt(schloss) -> bool:
    """True, wenn ein anderer Faden das Schloss gerade nicht bekäme (es hält also jemand, z. B. der aufrufende Faden)."""
    erg = []

    def probe():
        """Versucht das Schloss ohne Warten und gibt es gleich wieder frei."""
        frei = schloss.acquire(blocking=False)
        if frei:
            schloss.release()
        erg.append(not frei)
    faden = threading.Thread(target=probe)
    faden.start()
    faden.join()
    return erg[0]


class MitOrdner(unittest.TestCase):
    """Wegwerf-Ordner, Plattform je Test, Anschluss 8793 auf einen freien Port umgebogen und nach jedem Test wieder zu."""

    def setUp(self):
        """Legt den Ordner an und merkt Plattform und Anschluss."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        gemerkt = unittest.mock.patch.dict(anschluesse._freigabe, {"dienst": None, "handler": None})   # leer beginnen, egal was ein Test davor zurückließ
        gemerkt.start()
        self.addCleanup(gemerkt.stop)
        plattform = unittest.mock.patch.dict(os.environ, HO_PLATTFORM="android")
        plattform.start()
        self.addCleanup(plattform.stop)
        port, anschluesse.FREIGABE_PORT = anschluesse.FREIGABE_PORT, 0
        self.addCleanup(setattr, anschluesse, "FREIGABE_PORT", port)
        self.addCleanup(anschluesse.freigabe_schalten, None, False)
        self.addCleanup(kopplung._kopplung.clear)
        # 8793 öffnet nur mit Sync-Passwort (FreigabeNurMitPasswort); fester Schlüssel statt passwort_setzen, das wäre je Test langsam
        sicherung.geraet_aendern(self.ordner, salz="00" * 16, schluessel="11" * 32)

    def starten(self):
        """Startet die App wie beim Öffnen auf dem Gerät und gibt den Dienst zurück (wird am Testende geschlossen)."""
        httpd, _ = server.erstellen(self.ordner, 0, "127.0.0.1", "", "")
        self.addCleanup(httpd.server_close)
        return httpd


class KopplungImStand(MitOrdner):
    """Prüft, dass Stand und Start der Kopplung unter dem Schloss lesen und schreiben."""
    def test_stand_liest_kopplung_unter_dem_schloss(self):
        """Schließt das andere Gerät die Kopplung genau während GET /api/abgleich ab, gibt es kein KeyError (500), sondern den Stand davor."""
        os.environ["HO_PLATTFORM"] = "desktop"
        h, _ = server.handler_erstellen(self.ordner, "")
        kopplung._kopplung.update(code="ABCD-EFGH-IJKL-MNOP", bis=time.monotonic() + 60, versuche=0, paket=b"p", schluessel=b"s")

        def uhr():
            """Ersatz für die Uhr: beendet die Kopplung des anderen Geräts genau jetzt."""
            kopplung._kopplung.clear()                                             # das andere Gerät ist genau jetzt fertig
            return time.monotonic()
        with unittest.mock.patch.object(routen_sync, "time", types.SimpleNamespace(monotonic=uhr)), \
                unittest.mock.patch.object(routen_sync, "freigabe_an", return_value=True):
            stand = h.__new__(h)._sync_stand()
        self.assertEqual(stand["kopplung"]["code"], "ABCD-EFGH-IJKL-MNOP")

    def test_kopplung_starten_schreibt_unter_dem_schloss(self):
        quelle = inspect.getsource(kopplung.koppeln_starten)
        self.assertLess(quelle.index("with _KOPPEL_SCHLOSS:"), quelle.index("_kopplung.clear()"))


class FreigabeNurImEigenenNetz(MitOrdner):
    """Prüft, dass die Ablage auf 8793 nur im eigenen Netz offen ist und das Netz beim Einschalten und Koppeln gemerkt wird."""
    def test_start_in_fremdem_netz_laesst_8793_zu(self):
        """Eingeschaltet in einem anderen Netz: Der Start öffnet den Anschluss nicht (Wert True: siehe AltwertTrue)."""
        sicherung.geraet_aendern(self.ordner, freigabe=FREMD)
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER]), \
                unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            self.starten()
        self.assertIsNone(anschluesse._freigabe["dienst"])
        self.assertFalse(anschluesse.freigabe_an(self.ordner))

    def test_start_im_selben_netz_oeffnet_8793(self):
        sicherung.geraet_aendern(self.ordner, freigabe=HIER)
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER]):
            self.starten()
        self.assertTrue(anschluesse.freigabe_an(self.ordner))

    def test_einschalten_merkt_das_netz(self):
        """Schaltet die Person die Freigabe in einem neuen Netz ein, öffnet der Anschluss, und dieses Netz gilt ab jetzt."""
        sicherung.geraet_aendern(self.ordner, freigabe=FREMD)
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER]), \
                unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            httpd = self.starten()
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            status, stand = self.anfrage(httpd, "PUT", "/api/abgleich", {"freigabe": True})
        self.assertEqual((status, stand["freigabe"]), (200, True))
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["freigabe"], HIER)
        status, _ = self.anfrage(httpd, "PUT", "/api/abgleich", {"freigabe": False})
        self.assertEqual((status, sicherung.geraet_lesen(self.ordner)["freigabe"]), (200, False))
        self.assertIsNone(anschluesse._freigabe["dienst"])

    def test_koppeln_starten_merkt_das_netz(self):
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        h, _ = server.handler_erstellen(self.ordner, "")
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            kopplung.koppeln_starten(h, self.ordner)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["freigabe"], HIER)
        self.assertTrue(anschluesse.freigabe_an(self.ordner))

    def test_koppeln_starten_ohne_netz(self):
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        h, _ = server.handler_erstellen(self.ordner, "")
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=""), self.assertRaises(kopplung.Fehler):
            kopplung.koppeln_starten(h, self.ordner)
        self.assertIsNone(anschluesse._freigabe["dienst"])

    def test_einschalten_ohne_netz_abgelehnt(self):
        """Ohne Netz gibt es keine Adresse zum Merken: abgelehnt wie beim Koppeln. Sonst stünde True in geraet.json, und der nächste Start
        in irgendeinem Netz (Hotel, Café) machte dieses still zum eigenen."""
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=""):
            httpd = self.starten()
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            status, antwort = self.anfrage(httpd, "PUT", "/api/abgleich", {"freigabe": True})
        self.assertEqual((status, antwort["fehler"]), (400, anschluesse.KEIN_NETZ))
        self.assertIs(sicherung.geraet_lesen(self.ordner)["freigabe"], False)
        self.assertIsNone(anschluesse._freigabe["dienst"])

    @staticmethod
    def anfrage(httpd, methode, pfad, daten):
        """JSON-Anfrage an den Dienst wie von der eigenen Seite -> (Status, Antwort)."""
        a = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}{pfad}", data=json.dumps(daten).encode(), method=methode,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(a, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read())


class MitNetz(MitOrdner):
    """Hilfen: die App in einem Netz starten, einen Durchgang der Automatik in einem Netz."""

    def angleichen(self, adressen):
        """Ein Durchgang der Automatik in einem Netz mit diesen Adressen -> ist 8793 danach offen?"""
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=adressen):
            anschluesse.freigabe_angleichen(self.ordner)
        return anschluesse._freigabe["dienst"] is not None

    def gestartet(self, gemerkt, adressen):
        """Startet die App in einem Netz mit diesen Adressen, die Freigabe steht in geraet.json auf gemerkt."""
        sicherung.geraet_aendern(self.ordner, freigabe=gemerkt)
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=adressen), \
                unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=adressen[0] if adressen else ""):
            self.starten()


class FreigabeFolgtDemNetz(MitNetz):
    """Die Automatik gleicht 8793 je Durchgang an das Netz an: Die App läuft weiter, das Netz wechselt (Ruhezustand, Café), oder sie startet,
    bevor das WLAN verbunden ist."""

    def test_start_ohne_netz_oeffnet_sobald_das_heimnetz_da_ist(self):
        self.gestartet(HIER, [])
        self.assertIsNone(anschluesse._freigabe["dienst"])
        self.assertFalse(self.angleichen([]))
        self.assertTrue(self.angleichen([HIER]))

    def test_netzwechsel_schliesst_und_zu_hause_wieder_offen(self):
        """Fremdes Netz bei laufender App: 8793 zu, das Heimnetz bleibt gemerkt, zurück zu Hause wieder offen."""
        self.gestartet(HIER, [HIER])
        self.assertTrue(anschluesse.freigabe_an(self.ordner))
        self.assertFalse(self.angleichen([FREMD]))
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["freigabe"], HIER)
        self.assertTrue(self.angleichen([HIER]))

    def test_ohne_netz_eingeschaltet_bleibt_wie_es_ist(self):
        """Wert True (ältere Fassung), Start ohne Netz: Die Automatik ändert nichts, beim Start zu bleibt zu (siehe AltwertTrue).
        Ausdrücklich offen bleibt offen: Route und Kopplung öffnen erst und schreiben die Adresse danach, dazwischen darf die Automatik nicht schließen."""
        self.gestartet(True, [])
        self.assertFalse(self.angleichen([HIER]))
        anschluesse.freigabe_schalten(server.handler_erstellen(self.ordner, "")[0], True, ausdruecklich=True, adresse=FREMD)
        self.assertTrue(self.angleichen([FREMD]))

    def test_ausgeschaltet_bleibt_zu_und_schliesst(self):
        """Freigabe aus: Die Automatik öffnet nie; ein noch offener Anschluss (Wettlauf mit dem Ausschalten) schließt im nächsten Durchgang."""
        self.gestartet(HIER, [HIER])
        sicherung.geraet_aendern(self.ordner, freigabe=False)
        self.assertFalse(self.angleichen([HIER]))
        self.assertFalse(self.angleichen([HIER]))

    def test_ausschalten_wirkt_sofort(self):
        """Die Route schließt erst und schreibt False danach: Ein Durchgang dazwischen liest noch die Adresse und darf 8793 nicht wieder öffnen."""
        self.gestartet(HIER, [HIER])
        anschluesse.freigabe_schalten(None, False)                               # geraet.json steht noch auf HIER (False ist noch nicht geschrieben)
        self.assertFalse(self.angleichen([HIER]))

    def test_nie_eingeschaltet_tut_nichts(self):
        sicherung.geraet_aendern(self.ordner, freigabe=HIER)
        self.assertFalse(self.angleichen([HIER]))                                 # kein Start, kein Schalter: kein Handler, kein Anschluss

    def test_belegter_anschluss_haelt_die_automatik_nicht_an(self):
        self.gestartet(HIER, [])
        with unittest.mock.patch.object(anschluesse, "Dienst", side_effect=OSError):
            self.assertFalse(self.angleichen([HIER]))
        self.assertTrue(self.angleichen([HIER]))                                  # nächster Durchgang

    def test_stand_meldet_pausierte_freigabe(self):
        """GET /api/abgleich: freigabe_pausiert, wenn die Person die Freigabe eingeschaltet hat, 8793 hier aber zu ist (anderes Netz, ohne Netz,
        Wert einer älteren Fassung). Die Karte sagt es dann, statt nur „aus“ zu zeigen. Sonst fehlt das Feld (Form wie im Golden Master)."""
        os.environ["HO_PLATTFORM"] = "desktop"
        for gemerkt, adressen, pausiert in ((HIER, [FREMD], True), (True, [], True), (True, [HIER], True), (HIER, [HIER], False), (False, [HIER], False)):
            with self.subTest(gemerkt=gemerkt, adressen=adressen):
                anschluesse.freigabe_schalten(None, False)
                self.gestartet(gemerkt, adressen)
                h = server.handler_erstellen(self.ordner, "")[0]
                with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=adressen):
                    stand = h.__new__(h)._sync_stand()
                self.assertEqual((stand["freigabe"], stand.get("freigabe_pausiert", False)), (not pausiert and bool(gemerkt), pausiert))
                if pausiert:
                    self.assertEqual(stand["freigabe_adressen"], [])


class FreigabeBindetAnDieAdresse(MitNetz):
    """Audit-Rest: 8793 lauscht nur an der Adresse des gemerkten Netzes, nicht an allen (0.0.0.0). Sonst stünde er über jeden anderen Adapter
    offen (VPN gemerkt, Café-WLAN daneben), und nach dem Aufwachen im fremden Netz bis zum nächsten Durchgang der Automatik."""

    def gebunden(self) -> str:
        """Die Adresse, an der 8793 gerade lauscht."""
        return anschluesse._freigabe["dienst"].server_address[0]

    def test_start_bindet_an_die_gemerkte_adresse(self):
        self.gestartet(HIER, [HIER, FREMD])
        self.assertEqual(self.gebunden(), HIER)

    def test_automatik_bindet_an_die_gemerkte_adresse(self):
        self.gestartet(HIER, [])
        self.assertTrue(self.angleichen([FREMD, HIER]))
        self.assertEqual(self.gebunden(), HIER)

    def test_einschalten_bindet_an_die_adresse_im_netz(self):
        """Ausdrücklich eingeschaltet: an die Adresse, die auch gemerkt wird; der Stand nennt nur sie."""
        sicherung.geraet_aendern(self.ordner, freigabe=False)
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[FREMD, HIER]),                 unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            httpd = self.starten()
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            status, stand = FreigabeNurImEigenenNetz.anfrage(httpd, "PUT", "/api/abgleich", {"freigabe": True})
        self.assertEqual(status, 200)
        self.assertEqual(self.gebunden(), HIER)
        self.assertEqual(stand["freigabe_adressen"], [f"http://{HIER}:{anschluesse.FREIGABE_PORT}"])

    def test_koppeln_bindet_an_die_adresse_im_code(self):
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            kopplung.koppeln_starten(server.handler_erstellen(self.ordner, "")[0], self.ordner)
        self.assertEqual(self.gebunden(), HIER)

    def test_erneut_einschalten_nach_adresswechsel_bindet_neu(self):
        """Audit-Rest M1: Offen an HIER, die Adresse im Netz ist jetzt FREMD (VPN, Kabel): Erneutes Einschalten bindet an FREMD,
        Merkwert und Bindung bleiben gleich. Sonst merkte die App FREMD, lauschte aber an HIER und sperrte sich aus."""
        self.gestartet(HIER, [HIER, FREMD])
        h = server.handler_erstellen(self.ordner, "")[0]
        anschluesse.freigabe_schalten(h, True, ausdruecklich=True, adresse=FREMD)
        self.assertEqual(self.gebunden(), FREMD)

    def test_neu_binden_am_selben_port(self):
        """Wie im Betrieb derselbe Port an beiden Adressen: Der neue Bind an FREMD gelingt, solange HIER noch offen ist (auch unter Windows)."""
        with socket.socket() as s:
            s.bind((HIER, 0))
            anschluesse.FREIGABE_PORT = s.getsockname()[1]
        self.gestartet(HIER, [HIER, FREMD])
        anschluesse.freigabe_schalten(server.handler_erstellen(self.ordner, "")[0], True, ausdruecklich=True, adresse=FREMD)
        self.assertEqual(anschluesse._freigabe["dienst"].server_address, (FREMD, anschluesse.FREIGABE_PORT))

    def test_koppeln_nach_adresswechsel_bindet_an_die_adresse_im_code(self):
        self.gestartet(HIER, [HIER, FREMD])
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=FREMD):
            kopplung.koppeln_starten(server.handler_erstellen(self.ordner, "")[0], self.ordner)
        self.assertEqual((self.gebunden(), sicherung.geraet_lesen(self.ordner)["freigabe"]), (FREMD, FREMD))

    def test_automatik_bindet_an_die_gemerkte_adresse_um(self):
        """Lauscht 8793 an einer anderen als der gemerkten Adresse, gleicht die Automatik die Bindung an den Merkwert an."""
        self.gestartet(HIER, [HIER, FREMD])
        sicherung.geraet_aendern(self.ordner, freigabe=FREMD)
        self.assertTrue(self.angleichen([HIER, FREMD]))
        self.assertEqual(self.gebunden(), FREMD)


class OberflaecheNurImEigenenNetz(MitNetz):
    """Audit-Rest: 8794 (Oberfläche fürs Handy) merkt sich wie 8793 das Netz, in dem die Person ihn eingeschaltet hat, öffnet beim Start und
    in der Automatik nur dort und lauscht nur an dieser Adresse. Wert True (ältere Fassung): pausiert, bis die Person neu einschaltet."""

    def setUp(self):
        """Desktop, 8794 auf einem freien Port, nach dem Test zu."""
        super().setUp()
        os.environ["HO_PLATTFORM"] = "desktop"
        gemerkt = unittest.mock.patch.dict(anschluesse._oberflaeche, {"dienst": None, "handler": None})
        gemerkt.start()
        self.addCleanup(gemerkt.stop)
        port, anschluesse.OBERFLAECHE_PORT = anschluesse.OBERFLAECHE_PORT, 0
        self.addCleanup(setattr, anschluesse, "OBERFLAECHE_PORT", port)
        self.addCleanup(anschluesse.oberflaeche_schalten, None, self.ordner, False)

    def im_netz_gestartet(self, gemerkt, adressen):
        """Startet die App in einem Netz mit diesen Adressen, die Oberflächen-Freigabe steht in geraet.json auf gemerkt."""
        sicherung.geraet_aendern(self.ordner, oberflaeche=gemerkt, oberflaeche_zugang="ab" * 16)
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=adressen),                 unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=adressen[0] if adressen else ""):
            return self.starten()

    def oberflaeche_angleichen(self, adressen) -> bool:
        """Ein Durchgang der Automatik in einem Netz mit diesen Adressen -> ist 8794 danach offen?"""
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=adressen):
            anschluesse.freigabe_angleichen(self.ordner)
        return anschluesse._oberflaeche["dienst"] is not None

    def test_start_in_fremdem_netz_laesst_8794_zu(self):
        self.im_netz_gestartet(FREMD, [HIER])
        self.assertIsNone(anschluesse._oberflaeche["dienst"])

    def test_start_im_netz_bindet_an_die_gemerkte_adresse(self):
        """Offen nur an der gemerkten Adresse; der QR-Code nennt genau sie, auch wenn das System gerade eine andere vorzöge."""
        self.im_netz_gestartet(HIER, [FREMD, HIER])
        self.assertEqual(anschluesse._oberflaeche["dienst"].server_address[0], HIER)
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=FREMD):
            self.assertTrue(anschluesse.oberflaeche_stand(self.ordner)["adresse"].startswith(f"http://{HIER}:"))

    def test_netzwechsel_schliesst_und_zu_hause_wieder_offen(self):
        self.im_netz_gestartet(HIER, [HIER])
        self.assertFalse(self.oberflaeche_angleichen([FREMD]))
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["oberflaeche"], HIER)
        self.assertTrue(self.oberflaeche_angleichen([HIER]))
        self.assertEqual(anschluesse._oberflaeche["dienst"].server_address[0], HIER)

    def test_altwert_true_bleibt_zu(self):
        self.im_netz_gestartet(True, [HIER])
        self.assertIsNone(anschluesse._oberflaeche["dienst"])
        self.assertFalse(self.oberflaeche_angleichen([HIER]))
        self.assertIs(sicherung.geraet_lesen(self.ordner)["oberflaeche"], True)

    def test_einschalten_merkt_das_netz(self):
        httpd = self.im_netz_gestartet(False, [HIER])
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[FREMD, HIER]),                 unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            status, _ = FreigabeNurImEigenenNetz.anfrage(httpd, "PUT", "/api/abgleich", {"oberflaeche": True})
        self.assertEqual(status, 200)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["oberflaeche"], HIER)
        self.assertEqual(anschluesse._oberflaeche["dienst"].server_address[0], HIER)
        status, _ = FreigabeNurImEigenenNetz.anfrage(httpd, "PUT", "/api/abgleich", {"oberflaeche": False})
        self.assertEqual((status, sicherung.geraet_lesen(self.ordner)["oberflaeche"]), (200, False))
        self.assertIsNone(anschluesse._oberflaeche["dienst"])
        self.assertFalse(self.oberflaeche_angleichen([HIER]))

    def test_erneut_einschalten_nach_adresswechsel_bindet_neu(self):
        """Audit-Rest M1 für 8794: offen an HIER, erneut eingeschaltet mit FREMD -> lauscht an FREMD, gemerkt FREMD, Geheimnis bleibt."""
        httpd = self.im_netz_gestartet(HIER, [HIER, FREMD])
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER, FREMD]),                 unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=FREMD):
            status, _ = FreigabeNurImEigenenNetz.anfrage(httpd, "PUT", "/api/abgleich", {"oberflaeche": True})
        self.assertEqual(status, 200)
        self.assertEqual(anschluesse._oberflaeche["dienst"].server_address[0], FREMD)
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual((g["oberflaeche"], g["oberflaeche_zugang"]), (FREMD, "ab" * 16))

    def test_automatik_bindet_8794_an_die_gemerkte_adresse_um(self):
        self.im_netz_gestartet(HIER, [HIER, FREMD])
        sicherung.geraet_aendern(self.ordner, oberflaeche=FREMD)
        self.assertTrue(self.oberflaeche_angleichen([HIER, FREMD]))
        self.assertEqual(anschluesse._oberflaeche["dienst"].server_address[0], FREMD)

    def test_einschalten_ohne_netz_abgelehnt(self):
        httpd = self.im_netz_gestartet(False, [])
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=""):
            status, antwort = FreigabeNurImEigenenNetz.anfrage(httpd, "PUT", "/api/abgleich", {"oberflaeche": True})
        self.assertEqual((status, antwort["fehler"]), (400, anschluesse.KEIN_NETZ))
        self.assertIs(sicherung.geraet_lesen(self.ordner)["oberflaeche"], False)
        self.assertIsNone(anschluesse._oberflaeche["dienst"])


class AltwertTrue(MitNetz):
    """Geräte, die vor dem Netz-Merken gekoppelt oder freigegeben wurden, haben in geraet.json nur True (Entscheidung der Leitung, 19.11.2026):
    True heißt „Netz unbekannt“ und gilt als pausiert. 8793 bleibt beim Start und bei laufender App zu, bis die Person die Freigabe ausdrücklich
    wieder einschaltet (dann gilt dieses Netz) oder neu koppelt. Nie still umschreiben: Der erste Start nach dem Update in einem fremden WLAN
    machte sonst dieses Netz dauerhaft zu „zu Hause“, mit 8793 dort offen ohne Anmeldung."""

    def stand(self, adressen):
        """GET /api/abgleich in der Desktop-Fassung in einem Netz mit diesen Adressen -> Antwort."""
        os.environ["HO_PLATTFORM"] = "desktop"
        h = server.handler_erstellen(self.ordner, "")[0]
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=adressen):
            return h.__new__(h)._sync_stand()

    def assertPausiert(self, adressen):
        """8793 zu, geraet.json unverändert True, der Stand meldet pausiert ohne Adressen."""
        self.assertIsNone(anschluesse._freigabe["dienst"])
        self.assertFalse(anschluesse.freigabe_an(self.ordner))
        self.assertIs(sicherung.geraet_lesen(self.ordner)["freigabe"], True)
        stand = self.stand(adressen)
        self.assertEqual((stand["freigabe"], stand.get("freigabe_pausiert"), stand["freigabe_adressen"]), (False, True, []))

    def test_start_zu_hause_bleibt_zu_und_meldet_pausiert(self):
        self.gestartet(True, [HIER])
        self.assertFalse(self.angleichen([HIER]))
        self.assertPausiert([HIER])

    def test_start_ohne_netz_bleibt_zu_und_meldet_pausiert(self):
        self.gestartet(True, [])
        self.assertFalse(self.angleichen([]))
        self.assertPausiert([])

    def test_ohne_einschalten_nie_geaendert(self):
        """Starts in verschiedenen Netzen und Durchgänge der Automatik schreiben geraet.json nie um."""
        for adressen in ([FREMD], [], [HIER]):
            with self.subTest(adressen=adressen):
                anschluesse.freigabe_schalten(None, False)
                self.gestartet(True, adressen)
                for netz in ([HIER], [FREMD], []):
                    self.assertFalse(self.angleichen(netz))
                self.assertPausiert(adressen)

    def test_einschalten_oeffnet_und_merkt_das_netz(self):
        """Erst das ausdrückliche Einschalten öffnet 8793 und merkt dieses Netz; danach gilt die Regel für eine gemerkte Adresse."""
        self.gestartet(True, [HIER])
        status, stand = self.einschalten({"freigabe": True})
        self.assertEqual((status, stand["freigabe"]), (200, True))
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["freigabe"], HIER)
        self.assertIsNotNone(anschluesse._freigabe["dienst"])
        self.assertFalse(self.angleichen([FREMD]))
        anschluesse.freigabe_schalten(None, False)
        self.gestartet(HIER, [FREMD])
        self.assertIsNone(anschluesse._freigabe["dienst"])
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["freigabe"], HIER)

    def test_neu_koppeln_merkt_das_netz(self):
        self.gestartet(True, [HIER])
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            kopplung.koppeln_starten(server.handler_erstellen(self.ordner, "")[0], self.ordner)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["freigabe"], HIER)
        self.assertIsNotNone(anschluesse._freigabe["dienst"])

    def einschalten(self, daten):
        """PUT /api/abgleich mit diesen Daten im eigenen Netz -> (Status, Antwort)."""
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER]),                 unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            httpd = self.starten()
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            return FreigabeNurImEigenenNetz.anfrage(httpd, "PUT", "/api/abgleich", daten)

    def test_spaeter_scheitern_merkt_das_netz_trotzdem(self):
        """Scheitert nach dem Öffnen ein späterer Teil derselben Anfrage (8794 belegt), ist das Netz schon gemerkt: Sonst bliebe 8793 bei True
        offen und folgte dem Netz nicht mehr (freigabe_angleichen kehrt bei True sofort zurück)."""
        self.gestartet(True, [HIER])
        os.environ["HO_PLATTFORM"] = "desktop"
        with unittest.mock.patch.object(routen_sync, "oberflaeche_schalten", side_effect=OSError):
            status, _ = self.einschalten({"freigabe": True, "oberflaeche": True})
        self.assertEqual(status, 400)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["freigabe"], HIER)
        self.assertFalse(self.angleichen([FREMD]))

    def test_schreibfehler_beim_einschalten_schliesst_wieder(self):
        """Lässt sich das Netz nicht merken (Speicher voll), schließt 8793 wieder und der Stand bleibt pausiert."""
        self.gestartet(True, [HIER])
        with unittest.mock.patch.object(sicherung, "_schreiben", side_effect=OSError):
            status, _ = self.einschalten({"freigabe": True})
        self.assertEqual(status, 503)
        self.assertPausiert([HIER])

    def test_schreibfehler_beim_koppeln_schliesst_wieder(self):
        """Lässt sich das Netz beim Koppeln nicht merken, schließt 8793 wieder und der Stand bleibt pausiert."""
        self.gestartet(True, [HIER])
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        with unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER),                 unittest.mock.patch.object(sicherung, "_schreiben", side_effect=OSError), self.assertRaises(OSError):
            kopplung.koppeln_starten(server.handler_erstellen(self.ordner, "")[0], self.ordner)
        self.assertPausiert([HIER])

    def test_aus_bleibt_aus(self):
        self.gestartet(False, [HIER])
        self.assertIsNone(anschluesse._freigabe["dienst"])
        self.assertIs(sicherung.geraet_lesen(self.ordner)["freigabe"], False)


class AutomatikGleichtAn(MitNetz):
    """server._lokale_automatik gleicht 8793 am Anfang jedes Durchgangs an das Netz an, auch wenn danach etwas scheitert."""

    def durchgang(self, ziel_holen):
        """Genau ein Durchgang der Automatik; ziel_holen wird darin gerufen und beendet sie danach."""
        halt = threading.Event()

        def holen():
            """Hält die Automatik nach diesem Durchgang an."""
            halt.set()
            return ziel_holen()
        server._lokale_automatik(None, self.ordner, halt, abstand=0, ziel_holen=holen)

    def test_zuerst_angleichen(self):
        reihe = []

        def ziel():
            """Merkt den Aufruf und lässt den Rest des Durchgangs scheitern."""
            reihe.append("ziel")
            raise RuntimeError
        with unittest.mock.patch.object(anschluesse, "freigabe_angleichen", side_effect=lambda d: reihe.append(("angleichen", d))):
            self.durchgang(ziel)
        self.assertEqual(reihe, [("angleichen", self.ordner), "ziel"])

    def test_netzwechsel_bei_laufender_app(self):
        self.gestartet(HIER, [HIER])

        def ziel():
            """Lässt den Rest des Durchgangs scheitern."""
            raise RuntimeError
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[FREMD]):
            self.durchgang(ziel)
        self.assertIsNone(anschluesse._freigabe["dienst"])


class FreigabeNurMitPasswort(MitNetz):
    """Nachprüfung 22.11.2026: Ohne Sync-Passwort nimmt die Ablage jede Datei ohne Nachweis an; wer 8793 im Netz erreicht, könnte Sync-Dateien
    ersetzen. Darum öffnet 8793 nur, wenn dieses Gerät ein Passwort hat: Einschalten wird abgelehnt, Start und Automatik lassen ihn zu."""

    def setUp(self):
        """Wie MitOrdner, aber ohne Passwort."""
        super().setUp()
        sicherung.geraet_aendern(self.ordner, salz="", schluessel="")

    def test_einschalten_ohne_passwort_abgelehnt(self):
        with unittest.mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER]), \
                unittest.mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
            httpd = self.starten()
            threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            status, antwort = FreigabeNurImEigenenNetz.anfrage(httpd, "PUT", "/api/abgleich", {"freigabe": True})
        self.assertEqual((status, antwort["fehler"]), (400, anschluesse.FREIGABE_OHNE_PASSWORT))
        self.assertIs(sicherung.geraet_lesen(self.ordner)["freigabe"], False)
        self.assertIsNone(anschluesse._freigabe["dienst"])

    def test_start_und_automatik_ohne_passwort_lassen_8793_zu(self):
        """Ein gemerktes Netz aus einer älteren Fassung (ohne Passwort eingeschaltet) öffnet weder beim Start noch in der Automatik;
        der Merkwert bleibt, mit Passwort öffnet der Anschluss wieder."""
        self.gestartet(HIER, [HIER])
        self.assertIsNone(anschluesse._freigabe["dienst"])
        self.assertFalse(self.angleichen([HIER]))
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["freigabe"], HIER)
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        self.assertTrue(self.angleichen([HIER]))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_fuehrung_schaltet_erst_nach_dem_passwort_ein(self):
        """Die Führung (sync.js) schaltete die Freigabe in Schritt 2 ein, vor dem Passwort in Schritt 3: Das lehnt der Dienst jetzt ab.
        Ohne Passwort geht Schritt 2 weiter ohne Einschalten, Schritt 3 schaltet nach dem Passwort ein; mit Passwort wie bisher in Schritt 2."""
        programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
          vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
          vm.runInContext(`var ein = 0, mitPasswort = false; SYNC_WEG = "freigabe"; api = async () => ({passwort: mitPasswort}); syncKarte = async () => {};
            syncFreigabe = async () => { ein++; return true; }; syncPasswort = async () => true;`, ctx);
          (async () => {
            const a = [await vm.runInContext("syncWegSpeichern()", ctx), ctx.ein];
            const b = [await vm.runInContext("syncPasswortSchritt()", ctx), ctx.ein];
            vm.runInContext("ein = 0; mitPasswort = true", ctx);
            const c = [await vm.runInContext("syncWegSpeichern()", ctx), ctx.ein];
            console.log(JSON.stringify([a, b, c]));
          })();"""
        lauf = subprocess.run([shutil.which("node"), "-e", programm, os.path.join(WEB, "seiten", "sync.js")],
                              capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(lauf.stdout), [[True, 0], [True, 1], [True, 1]])


class EinschaltenTraegtErstEin(MitOrdner):
    """Der Dienst steht schon in _freigabe bzw. _oberflaeche, bevor sein Faden Anfragen annimmt: Sonst schlösse _bearbeiten eine Anfrage
    in diesem Augenblick ohne Antwort (Prüfung „self.server is anschluesse._freigabe[...]“)."""

    def faden_prueft(self, eintrag):
        """Ersatz für threading in anschluesse -> (Liste, Patch). Beim Start des Fadens hält die Liste fest, ob eintrag() schon den Dienst nennt;
        danach läuft der Faden wirklich (shutdown wartet sonst ewig)."""
        gesehen = []

        def faden(target, daemon):
            """Wie threading.Thread, aber start() prüft vorher den Eintrag."""
            echt = threading.Thread(target=target, daemon=daemon)

            def start():
                """Prüft den Eintrag und startet den echten Faden."""
                gesehen.append(eintrag() is target.__self__)
                echt.start()
            return types.SimpleNamespace(start=start)
        return gesehen, unittest.mock.patch.object(anschluesse, "threading", types.SimpleNamespace(Thread=faden))

    def test_freigabe(self):
        h, _ = server.handler_erstellen(self.ordner, "")
        gesehen, ersatz = self.faden_prueft(lambda: anschluesse._freigabe["dienst"])
        with ersatz:
            anschluesse.freigabe_schalten(h, True, ausdruecklich=True, adresse=HIER)
        self.assertEqual(gesehen, [True])

    def test_oberflaeche(self):
        port, anschluesse.OBERFLAECHE_PORT = anschluesse.OBERFLAECHE_PORT, 0
        self.addCleanup(setattr, anschluesse, "OBERFLAECHE_PORT", port)
        h, _ = server.handler_erstellen(self.ordner, "")
        self.addCleanup(anschluesse.oberflaeche_schalten, h, self.ordner, False)
        gesehen, ersatz = self.faden_prueft(lambda: anschluesse._oberflaeche["dienst"])
        with ersatz:
            anschluesse.oberflaeche_schalten(h, self.ordner, True, adresse=HIER)
        self.assertEqual(gesehen, [True])


class KoppelnErsetztKeinenServer(MitOrdner):
    """Prüft, dass Koppeln einen eingetragenen Server nur nach Bestätigung ersetzt."""
    def setUp(self):
        """Ein Gerät, das schon mit einem eigenen Server synchronisiert (über den Anmeldedienst angemeldet)."""
        super().setUp()
        self.vorher = {"ablage_adresse": "https://server.example", "ablage_schluessel": "k" * 64, "ablage_geraet": "Handy"}
        sicherung.geraet_aendern(self.ordner, **self.vorher)

    def abgeglichen(self):
        """Die Server-Angaben, wie sie jetzt in geraet.json stehen."""
        g = sicherung.geraet_lesen(self.ordner)
        return {k: g[k] for k in self.vorher}

    def test_ohne_bestaetigung_abgelehnt_und_nichts_veraendert(self):
        for adresse, schluessel in (("https://server.example", "k" * 64), ("http://" + FREMD + ":8099", "")):
            with self.subTest(adresse=adresse):
                self.vorher.update(ablage_adresse=adresse, ablage_schluessel=schluessel)
                sicherung.geraet_aendern(self.ordner, **self.vorher)
                with unittest.mock.patch.object(sicherung, "NetzZiel", side_effect=AssertionError("darf das andere Gerät nicht fragen")), \
                        self.assertRaises(kopplung.Fehler) as f:
                    kopplung.koppeln_annehmen(self.ordner, CODE)
                self.assertEqual((f.exception.status, str(f.exception)), (409, sicherung.SERVER_STATT_KOPPELN))
                self.assertEqual(self.abgeglichen(), self.vorher)

    def test_mit_bestaetigung_wird_gekoppelt(self):
        with unittest.mock.patch.object(sicherung, "NetzZiel") as ziel:
            ziel.return_value._holen.side_effect = OSError
            with self.assertRaises(kopplung.Fehler):
                kopplung.koppeln_annehmen(self.ordner, CODE, ersetzen=True)
        ziel.assert_called_once()                                                  # bestätigt: Das andere Gerät wird gefragt

    def test_fruehere_kopplung_wird_ohne_rueckfrage_ersetzt(self):
        """Eine Adresse aus einer früheren Kopplung ist kein eigener Server: Neu koppeln (z. B. nach neuer IP) braucht keine Bestätigung."""
        sicherung.geraet_aendern(self.ordner, ablage_adresse=f"http://127.0.0.1:{sicherung.FREIGABE_PORT}", ablage_schluessel="")   # echter Anschluss (anschluesse.FREIGABE_PORT ist im Test umgebogen)
        with unittest.mock.patch.object(sicherung, "NetzZiel") as ziel:
            ziel.return_value._holen.side_effect = OSError
            with self.assertRaises(kopplung.Fehler):
                kopplung.koppeln_annehmen(self.ordner, CODE)
        ziel.assert_called_once()

    def test_route_reicht_die_bestaetigung_durch(self):
        h, _ = server.handler_erstellen(self.ordner, "")
        handler = h.__new__(h)
        for koerper, erwartet in (({"code": CODE}, False), ({"code": CODE, "bestaetigt": True}, True), ({"code": CODE, "bestaetigt": "ja"}, False)):
            with self.subTest(koerper=koerper), unittest.mock.patch.object(routen_sync, "koppeln_annehmen", side_effect=kopplung.Fehler("x", 409)) as annehmen, \
                    unittest.mock.patch.object(handler, "_body", return_value=koerper, create=True), self.assertRaises(kopplung.Fehler):
                handler._sync("POST", "/api/abgleich/koppeln/annehmen", False)
            annehmen.assert_called_once_with(self.ordner, CODE, ersetzen=erwartet)


    def test_text_endet_mit_der_rueckfrage(self):
        """U25: Die Oberfläche fragt bei 409 nach (Knöpfe „Trotzdem koppeln“ und „Abbrechen“) und zeigt dazu diesen Text. Er nennt beide Wege
        und verspricht kein „bestätige“, das zu keinem Knopf passt."""
        self.assertEqual(sicherung.SERVER_STATT_KOPPELN, "Dieses Gerät synchronisiert schon mit deinem eigenen Server. Koppeln würde diese Verbindung "
                         "samt Anmeldung ersetzen. Leere erst die Adresse des eigenen Servers oder kopple trotzdem.")
        self.assertNotIn("bestätige", sicherung.SERVER_STATT_KOPPELN)


class KopplungUnterSchloss(MitOrdner):
    """Prüft, dass das Merken der Kopplung unter dem Schloss läuft, keinen Passwortwechsel verliert und mit den Werkseinstellungen endet."""
    def test_merken_verliert_keinen_passwortwechsel(self):
        """Wechselt die Person das Passwort, während das andere Gerät gerade seinen Schlüssel schickt (8793 hält nur db.lock), bringt das Merken
        die dabei vergessenen alten Schlüssel nicht zurück."""
        sicherung.passwort_setzen(self.ordner, PASSWORT)
        sicherung.geraet_aendern(self.ordner, fremde={"aa" * 16: "bb" * 64})
        echt, erst = sicherung.geraet_lesen, [True]

        def lesen(daten):
            """Liest den Stand; genau nach dem ersten Lesen wechselt nebenher das Passwort (vergisst die gemerkten Schlüssel)."""
            g = echt(daten)
            if erst[0]:
                erst[0] = False
                sicherung.geraet_aendern(daten, fremde={})
            return g
        inhalt = json.dumps({"salz": "cc" * 16, "schluessel": "dd" * 64, "runden": sicherung.RUNDEN}).encode()
        with unittest.mock.patch.object(sicherung, "geraet_lesen", lesen):
            kopplung._koppel_merken(self.ordner, inhalt, uebernehmen=False)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["fremde"], {"cc" * 16: "dd" * 64})

    def test_merken_liest_und_schreibt_unter_dem_schloss(self):
        """GitHub-Angaben und eigener Schlüssel werden unter sicherung._schloss gelesen und geschrieben: Sonst schriebe das Merken mit einem
        Stand, den ein gleichzeitiger Passwortwechsel oder eine neue GitHub-Verbindung schon überholt hat."""
        github = {"repo": "konto/repo", "token": "t" * 40}
        for feld, uebernehmen in (("github_repo", False), ("schluessel", True)):
            with self.subTest(feld=feld):
                sicherung.geraet_aendern(self.ordner, github_repo="", schluessel="")
                echt, gehalten = sicherung.geraet_aendern, []

                def aendern(daten, **werte):
                    """Merkt, ob beim Schreiben von feld ein anderer Faden das Schloss nicht bekäme."""
                    if feld in werte:
                        gehalten.append(von_aussen_gesperrt(sicherung._schloss))
                    return echt(daten, **werte)
                inhalt = json.dumps({"salz": "cc" * 16, "schluessel": "dd" * 64, "runden": sicherung.RUNDEN, "github": github}).encode()
                with unittest.mock.patch.object(sicherung, "geraet_aendern", aendern):
                    kopplung._koppel_merken(self.ordner, inhalt, uebernehmen=uebernehmen)
                self.assertEqual(gehalten, [True])

    def test_runden_in_den_grenzen_der_schluesselableitung(self):
        """Runden außerhalb sicherung.RUNDEN_MIN bis RUNDEN_MAX nimmt das Merken nicht an: Mit so einem Schlüssel ließe sich keine Sync-Datei
        lesen (kopf_lesen begrenzt genauso), und zu viele Runden legten das Gerät lahm."""
        for runden, gilt in ((sicherung.RUNDEN_MIN - 1, False), (sicherung.RUNDEN_MAX + 1, False), (sicherung.RUNDEN_MIN, True), (sicherung.RUNDEN_MAX, True)):
            with self.subTest(runden=runden):
                sicherung.geraet_aendern(self.ordner, salz="", schluessel="", runden=sicherung.RUNDEN)
                inhalt = json.dumps({"salz": "cc" * 16, "schluessel": "dd" * 64, "runden": runden}).encode()
                if gilt:
                    kopplung._koppel_merken(self.ordner, inhalt, uebernehmen=True)
                else:
                    with self.assertRaises(kopplung.Fehler):
                        kopplung._koppel_merken(self.ordner, inhalt, uebernehmen=True)
                self.assertEqual(sicherung.geraet_lesen(self.ordner)["runden"], runden if gilt else sicherung.RUNDEN)

    def test_werkseinstellungen_beenden_die_kopplung(self):
        """Nach den Werkseinstellungen gilt kein Code mehr: Sonst nähme ein wartendes PUT /api/ablage/koppeln den Schlüssel und das Token
        des anderen Geräts in die geleerte geraet.json, und ein neues Einschalten der Freigabe lieferte das alte Paket aus."""
        os.environ["HO_PLATTFORM"] = "desktop"
        kopplung._kopplung.update(code="ABCD-EFGH-IJKL-MNOP", bis=time.monotonic() + 60, versuche=0, paket=b"p", schluessel=b"s")
        httpd = self.starten()
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        status, _ = FreigabeNurImEigenenNetz.anfrage(httpd, "POST", "/api/werkseinstellungen", {"bestaetigt": True})
        self.assertEqual(status, 200)
        self.assertEqual(kopplung._kopplung, {})


if __name__ == "__main__":
    unittest.main()
