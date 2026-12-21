# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Nacharbeit aus der Abnahme 30.11.2026, Bereich Sync: fehlender Cloud-Ordner, nicht erreichbarer Server bei „Jetzt synchronisieren“ und
Koppeln per Code. Wegwerf-Ordner, erfundene Tage, Test-Passwort; der „Server“ ist ein geschlossener Anschluss auf diesem Rechner."""
import http.client
import json
import os
import random
import shutil
import socket
import tempfile
import threading
import time
import unittest
import unittest.mock
from datetime import date, timedelta

from daten import sicherung, sync
from daten.db import Db
from routen import anschluesse, kopplung
from routen.kopplung import koppeln_annehmen
from routen.ziele import ablage_des_servers, eigene_ablage, netz_ziel
import server
from tests.vorlage import SERVER_TAKT
from tests import testhilfen

PW = "Testpasswort-2033"
TAG = date(2033, 5, 2)
TOT = "http://127.0.0.1:9"                                   # dort lauscht niemand


class Grundlage(unittest.TestCase):
    """Wegwerf-Ordner und schnelle Schlüsselableitung."""

    def setUp(self):
        """Senkt die Schlüssel-Runden und legt einen Temp-Ordner an."""
        self._runden = sicherung.RUNDEN
        sicherung.RUNDEN = sicherung.RUNDEN_MIN
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.addCleanup(setattr, sicherung, "RUNDEN", self._runden)

    def geraet(self, name: str):
        """Ein Gerät mit eigenem Datenordner und Passwort: (Datenbank, Ordner)."""
        return testhilfen.geraet_anlegen(self.t, name, PW, "z.db")


class OrdnerFehlt(Grundlage):
    """Fund 2: Ein getrennter Cloud-Ordner wird nicht still neu angelegt, sondern als Fehler gemeldet (Wolke rot)."""

    def setUp(self):
        """Legt ein Gerät mit Wolken-Ordner als Ziel an und entfernt den Ordner wieder, als wäre das Laufwerk getrennt."""
        super().setUp()
        self.db, self.o = self.geraet("pc")
        self.wolke = os.path.join(self.t, "wolke")
        os.makedirs(self.wolke)
        sicherung.geraet_aendern(self.o, ziel_ordner=self.wolke)
        os.rmdir(self.wolke)                                  # Laufwerk getrennt, Cloud-Programm beendet

    def test_sync_meldet_fehlenden_ordner_und_legt_ihn_nicht_an(self):
        ziel = sicherung.ziel_aus_umgebung(self.o)
        with self.assertRaises(sicherung.SicherungFehler) as e:
            sync.synchronisieren(self.db, self.o, ziel, PW)
        self.assertEqual(str(e.exception), sicherung.ORDNER_WEG)
        self.assertFalse(os.path.exists(self.wolke))
        self.assertFalse(sicherung.geraet_lesen(self.o)["sync_ziele"]["ordner"]["ok"])

    def test_ablegen_legt_den_ordner_nicht_an(self):
        with self.assertRaises(OSError):
            sicherung.ziel_aus_umgebung(self.o).ablegen("abgleich-00000000000000ff.zsich", b"x")
        self.assertFalse(os.path.exists(self.wolke))

    def test_meldung_ohne_pfad(self):
        self.assertNotIn(self.t, sicherung.ORDNER_WEG)
        self.assertEqual(sicherung.ziel_fehler(sicherung.OrdnerFehler()), sicherung.ORDNER_WEG)

    def test_ordner_der_app_entsteht_weiter_von_selbst(self):
        """Den Ordner der Hülle (Android, Web-App) und die eigene Ablage legt die App selbst an: Dort ist ein fehlender Ordner kein Fehler."""
        hier = os.path.join(self.t, "uebergabe")
        with unittest.mock.patch.dict(os.environ, HO_SICHERUNG_ZIEL=hier, HO_SICHERUNG_ART="drive"):
            self.assertEqual(sync.synchronisieren(self.db, self.o, sicherung.ziel_aus_umgebung(self.o), PW)["ok"], True)
        self.assertTrue(os.path.isdir(hier))
        self.assertTrue(os.path.isdir(ablage_des_servers(self.o).ordner))


def _freier_anschluss() -> int:
    """Ein freier Port aus dem Bereich 30000 bis 39999: weit weg von den kurzlebigen Ports, die Browser und Dienste unter Last belegen (sonst antwortet dort ein anderer Dienst)."""
    for _ in range(200):
        port = random.randint(30000, 39999)
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise OSError("kein freier Port")


class Dienst(Grundlage):
    """Desktop-Fassung als Dienst auf einem freien Anschluss."""

    def setUp(self):
        """Startet einen Desktop-Server mit Passwort, die Freigabe auf einem freien Anschluss."""
        super().setUp()
        for patch in (unittest.mock.patch.dict(os.environ, HO_PLATTFORM="desktop"), unittest.mock.patch.object(anschluesse, "FREIGABE_PORT", 0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.o = os.path.join(self.t, "pc")
        os.makedirs(self.o)
        sicherung.passwort_setzen(self.o, PW)
        self.httpd, self.db = server.erstellen(self.o, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(anschluesse.freigabe_schalten, None, False)

    def js(self, methode, pfad, daten):
        """JSON-Anfrage wie von der eigenen Seite -> (Status, Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()


class ServerNichtErreichbar(Dienst):
    """Fund 1: „Jetzt synchronisieren“ mit eingetragenem, aber nicht erreichbarem Server meldet „nicht erreichbar“ statt „kein Sicherungsziel“."""

    def test_nicht_erreichbar_mit_kennung_und_roter_wolke(self):
        sicherung.geraet_aendern(self.o, ablage_adresse=TOT)
        status, antwort = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual((status, antwort["fehler"], antwort.get("kennung")), (400, sicherung.ZIEL_WEG, "wiederholen"))
        netz = sicherung.geraet_lesen(self.o)["sync_ziele"]["netz"]
        self.assertEqual((netz["ok"], netz["wiederholen"]), (False, True))
        self.assertEqual([z["ziel"] for z in self.js("GET", "/api/abgleich", {})[1]["fehler_ziele"]], ["netz"])     # Wolke rot je Ziel

    def test_abgewiesene_anmeldung_nennt_den_grund(self):
        sicherung.geraet_aendern(self.o, ablage_adresse="https://zeit.example", ablage_schluessel="s" * 43, ablage_fehler="anmeldung")
        with unittest.mock.patch("daten.sicherung.NetzZiel._holen", side_effect=sicherung.AnmeldeFehler("anmeldung")):
            status, antwort = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual((status, antwort["fehler"], antwort.get("kennung")), (400, sicherung.ANMELDUNG_NOETIG, None))
        self.assertEqual(sicherung.geraet_lesen(self.o)["ablage_fehler"], "anmeldung")

    def test_automatik_bleibt_still(self):
        sicherung.geraet_aendern(self.o, ablage_adresse=TOT)
        status, _ = self.js("POST", "/api/abgleich/jetzt", {"automatik": True})
        self.assertEqual(status, 200)

    def test_ein_totes_ziel_haelt_die_anderen_nicht_auf(self):
        """Der tote Server steht vor GitHub in der Reihenfolge: Das Ziel dahinter bekommt trotzdem die eigene Datei, gemeldet wird nur der Server."""
        wolke = os.path.join(self.t, "wolke")
        os.makedirs(wolke)
        hinten = sicherung.OrdnerZiel(wolke)
        hinten.merk = "github:"                                  # steht für das letzte Ziel der Liste
        tot = sicherung.NetzZiel(TOT, warten=2)
        tot.merk = "netz:"
        with unittest.mock.patch.object(server.Handler, "_sync_ziele", lambda h, **k: [tot, hinten]):
            status, antwort = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual((status, antwort["fehler"]), (400, sicherung.ZIEL_WEG))
        self.assertEqual(len(hinten.sync_namen()), 1)
        ziele = sicherung.geraet_lesen(self.o)["sync_ziele"]
        self.assertEqual((ziele["netz"]["ok"], ziele["github"]["ok"]), (False, True))


class KoppelnGleichtGleichAb(Dienst):
    """Fund 4: Nach dem Koppeln hat das neue Gerät sofort die Daten des Geräts mit dem Code, und dieses bald die des neuen (ohne Knopfdruck)."""

    def setUp(self):
        """Legt die Freigabe auf einen freien Anschluss an 127.0.0.1 und räumt die Kopplung nach dem Test auf."""
        super().setUp()
        frei = _freier_anschluss()
        for patch in (unittest.mock.patch.object(anschluesse, "FREIGABE_PORT", frei), unittest.mock.patch.object(anschluesse, "netz_adresse", return_value="127.0.0.1"),
                      unittest.mock.patch.object(kopplung, "_im_eigenen_netz", lambda ip: ip.is_private)):   # das andere Gerät ist dieser Rechner (Loopback)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(kopplung._partner.clear)
        self.addCleanup(kopplung._kopplung.clear)
        self.db.tag_setzen(TAG, 480, 0, "", "vom Rechner")

    def test_beide_seiten_haben_die_daten(self):
        status, stand = self.js("POST", "/api/abgleich/koppeln", {})
        self.assertEqual(status, 200, stand)
        self.assertIn(sicherung.sync_name(sicherung.geraet_lesen(self.o)["geraet"]), eigene_ablage(self.o).sync_namen())   # schon vor dem Annehmen abgelegt
        neu = os.path.join(self.t, "handy")
        os.makedirs(neu)
        db2 = Db(os.path.join(neu, "z.db"), sicherung.geraet_lesen(neu)["geraet"])
        db2.tag_setzen(TAG + timedelta(days=1), 0, 420, "", "vom Handy")
        sicherung.RUNDEN = self._runden                           # das Koppel-Paket trägt die Runden der Vorgabe; weniger lehnt das Annehmen nicht ab, mehr schon
        koppeln_annehmen(neu, stand["kopplung"]["code"])
        self.assertEqual(sync.synchronisieren(db2, neu, netz_ziel(neu, melden=True))["uebernommen"] > 0, True)
        self.assertIn(("tag", TAG.isoformat()), db2.saetze())
        frist = time.monotonic() + 20
        while ("tag", (TAG + timedelta(days=1)).isoformat()) not in self.db.saetze() and time.monotonic() < frist:
            time.sleep(0.1)
        self.assertIn(("tag", (TAG + timedelta(days=1)).isoformat()), self.db.saetze())

    def test_falscher_code_loest_keinen_sync_aus(self):
        """Sicherheit: Nur eine bestandene Kopplung merkt sich das Partnergerät; ein Fremder kann den Rechner nicht synchronisieren lassen."""
        self.js("POST", "/api/abgleich/koppeln", {})
        c = http.client.HTTPConnection("127.0.0.1", anschluesse.FREIGABE_PORT, timeout=10)
        try:
            c.request("PUT", "/api/ablage/koppeln", body=json.dumps({"daten": "AAAA"}).encode(), headers={"Content-Type": "application/json"})
            self.assertEqual(c.getresponse().status, 400)
        finally:
            c.close()
        self.assertEqual(kopplung._partner, {})
        self.assertFalse(kopplung.partner_angekommen(sicherung.sync_name("0" * 16)))


if __name__ == "__main__":
    unittest.main()
