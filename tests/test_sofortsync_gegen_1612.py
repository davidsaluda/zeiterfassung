# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Sofort-Sync (16.12.2026), geschrieben nach der Vorgabe, nicht nach dem Code: eine Long-Poll-GET-Route der eigenen Oberfläche
meldet, ob sich der Stand seit `seit` geändert hat. Arbeitet nur mit Wegwerf-Ordnern und einem Dienst auf 127.0.0.1, nie mit echten Daten.

Annahmen (beim Merge prüfen und unten eintragen):
- ROUTE: Pfad der Route (z. B. "/api/…"); leer = noch nicht eingetragen, dann sind alle Tests mit klarer Meldung rot.
- Abfrage `?seit=<Kennzeichen>`; ohne `seit` antwortet die Route sofort mit dem aktuellen Kennzeichen.
- Antwort ist ein JSON-Objekt mit genau einem Feld FELD (das Stand-Kennzeichen, Zahl oder Text).
- FRIST_UMGEBUNG: (Name, Wert, Obergrenze in s) einer Umgebungsvariablen für eine kleine Test-Frist; leer = die echte Frist (~25 s) läuft ab.
- Die Route ist auch auf der freigegebenen Oberfläche (8794) erreichbar, aber nur mit Zugang."""
import collections
import http.client
import json
import os
import socket
import threading
import time
import unittest
import urllib.parse
from unittest import mock

import server
from daten import sicherung
from daten import wecker
from tests import vorlage
from tests.test_ablage import im_netz_dieses_rechners

ROUTE = "/api/stand/warten"            # routen_sync.STAND_WARTEN
FELD = "stand"                          # Feld der Antwort mit dem Stand-Kennzeichen
FRIST_UMGEBUNG = ("", "", 0)            # (Name, Wert, Obergrenze in s) der Test-Frist; leer: echte Frist (wecker.WARTE_FRIST, ohne Umgebung)
FRIST_ECHT = 25                         # Vorgabe: höchstens ~25 s halten
SPIEL = 5                               # Zuschlag auf jede Frist für langsame Prüfrechner
SOFORT = 1.5                            # „sofort“: Antwort binnen dieser Sekunden
AUSLOESEN = 2.0                         # Vorgabe (3): Änderung löst die wartende Antwort binnen 2 s aus
NOCH_WARTEND = 0.3                      # so lange muss eine Anfrage ohne Änderung mindestens offen bleiben
GRENZE_HOECHSTENS = 4                   # wecker.WARTE_PLAETZE: so viele Warte-Anfragen bleiben offen; eine weitere beendet die älteste sofort mit 200
MISSBRAUCH = 60                         # wecker.MISSBRAUCH_GRENZE: so viele Warte-Anfragen je MISSBRAUCH_FENSTER, danach 429
KANARIE = "Kanarie-Notiz-4711"         # Notiz eines Tages, die nie in der Antwort stehen darf
KANARIE_TAG, KANARIE_ZEIT = "2027-03-01", "03:17"
SEIT_UNBEKANNT = "999999999999"           # ein Stand, den der Dienst nicht hat; die Route nimmt nur Ziffern (routen_sync.STAND_SEIT)
SEIT_UNGUELTIG = "unbekannt"            # kein Stand: 400 statt Warten (Eingabeprüfung)


class SofortSyncGegen(unittest.TestCase):
    """Prüft die Long-Poll-Route über HTTP gegen einen Test-Dienst je Test: sofortige Antwort bei Änderung, Frist ohne Änderung, Auslösen durch
    eine Buchung, Antwort ohne Tagesdaten, nur GET, volle Plätze (die älteste endet), Missbrauchsgrenze und Schutz auf 8794."""

    def setUp(self):
        """Bricht mit klarer Meldung ab, solange ROUTE fehlt; startet sonst einen eigenen Dienst (mit Test-Frist, falls vorgesehen)."""
        if not ROUTE:
            self.fail("ROUTE noch nicht eingetragen: Leitung trägt den Pfad der Long-Poll-Route oben in tests/test_sofortsync_gegen_1612.py ein")
        name, wert, _ = FRIST_UMGEBUNG
        if name:
            umgebung = mock.patch.dict(os.environ, {name: wert})
            umgebung.start()
            self.addCleanup(umgebung.stop)
        fenster = mock.patch.object(wecker, "_anfragen", collections.deque())   # Missbrauchsfenster je Test neu
        fenster.start()
        self.addCleanup(fenster.stop)
        vorlage.server_starten(self)

    def roh(self, methode, pfad, daten=None, port=None, kopf=None, frist=10.0):
        """Schickt eine Anfrage (JSON optional) an den Dienst und liefert (Status, Körper, Sekunden bis zur Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=frist)
        kopf = dict(kopf or {})
        if daten is not None:
            kopf["Content-Type"] = "application/json"
        anfang = time.monotonic()
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers=kopf)
            r = c.getresponse()
            return r.status, r.read(), time.monotonic() - anfang
        finally:
            c.close()

    def warten(self, seit=None, frist=10.0, port=None, kopf=None):
        """GET auf die Route, mit `seit` falls angegeben; liefert (Status, JSON oder Rohkörper, Sekunden)."""
        pfad = ROUTE + ("?seit=" + urllib.parse.quote(str(seit)) if seit is not None else "")
        s, b, dauer = self.roh("GET", pfad, port=port, kopf=kopf, frist=frist)
        try:
            return s, json.loads(b), dauer
        except ValueError:
            return s, b, dauer

    def kennzeichen(self):
        """Holt das aktuelle Stand-Kennzeichen (GET ohne `seit` antwortet sofort)."""
        s, antwort, dauer = self.warten()
        self.assertEqual(s, 200, antwort)
        self.assertLess(dauer, SOFORT, "GET ohne seit muss sofort antworten")
        self.assertIn(FELD, antwort)
        return antwort[FELD]

    def kommen(self):
        """Bucht Kommen im Homeoffice (POST /api/stempel) und prüft den Erfolg."""
        s, b, _ = self.roh("POST", "/api/stempel", {"aktion": "start", "art": "ho"})
        self.assertEqual(s, 200, b)

    def im_hintergrund_warten(self, seit, frist):
        """Startet eine Warte-Anfrage in einem Faden; liefert (Faden, Ergebnisliste)."""
        ergebnis = []
        faden = threading.Thread(target=lambda: ergebnis.append(self.warten(seit, frist=frist)), daemon=True)
        faden.start()
        return faden, ergebnis

    def test_1_antwortet_sofort_nach_aenderung(self):
        alt = self.kennzeichen()
        s, b, _ = self.roh("PUT", "/api/tag", {"datum": KANARIE_TAG, "ho": "1:00", "dst": "", "art": "", "notiz": ""})
        self.assertEqual(s, 200, b)
        s, antwort, dauer = self.warten(alt, frist=FRIST_ECHT + SPIEL)
        self.assertEqual(s, 200, antwort)
        self.assertLess(dauer, SOFORT, "Stand hat sich seit `seit` geändert: Antwort muss sofort kommen")
        self.assertNotEqual(antwort[FELD], alt)

    def test_2_haelt_hoechstens_bis_zur_frist(self):
        obergrenze = (FRIST_UMGEBUNG[2] or FRIST_ECHT) + SPIEL
        jetzt = self.kennzeichen()
        try:
            s, antwort, dauer = self.warten(jetzt, frist=obergrenze + SPIEL)
        except socket.timeout:
            self.fail(f"Ohne Änderung keine Antwort binnen {obergrenze + SPIEL} s: die Route hält länger als die Frist")
        self.assertEqual(s, 200, antwort)
        self.assertLessEqual(dauer, obergrenze, f"hielt {dauer:.1f} s, erlaubt höchstens {obergrenze} s")
        self.assertEqual(antwort[FELD], jetzt, "ohne Änderung bleibt das Kennzeichen gleich")

    def test_3_aenderung_loest_wartende_anfrage_aus(self):
        jetzt = self.kennzeichen()
        faden, ergebnis = self.im_hintergrund_warten(jetzt, FRIST_ECHT + SPIEL)
        time.sleep(NOCH_WARTEND)
        self.assertEqual(ergebnis, [], "ohne Änderung darf die Route nicht sofort antworten (sie muss warten)")
        anfang = time.monotonic()
        self.kommen()
        faden.join(AUSLOESEN)
        self.assertFalse(faden.is_alive(), f"Kommen löste die wartende Anfrage nicht binnen {AUSLOESEN} s aus")
        self.assertLessEqual(time.monotonic() - anfang, AUSLOESEN + 0.2)
        s, antwort, _ = ergebnis[0]
        self.assertEqual(s, 200, antwort)
        self.assertNotEqual(antwort[FELD], jetzt)

    def test_4_antwort_nur_mit_stand_kennzeichen(self):
        s, b, _ = self.roh("PUT", "/api/tag", {"datum": KANARIE_TAG, "ho": KANARIE_ZEIT, "dst": "", "art": "", "notiz": KANARIE})
        self.assertEqual(s, 200, b)
        self.kommen()
        s, b, _ = self.roh("GET", ROUTE + "?seit=" + urllib.parse.quote(SEIT_UNGUELTIG))
        self.assertEqual(s, 400, b)
        for verboten in (KANARIE, KANARIE_TAG, KANARIE_ZEIT):
            self.assertNotIn(verboten, b.decode("utf-8"))
        s, b, _ = self.roh("GET", ROUTE + "?seit=" + SEIT_UNBEKANNT)
        self.assertEqual(s, 200, b)
        text = b.decode("utf-8")
        antwort = json.loads(text)
        self.assertEqual(set(antwort), {FELD}, "die Antwort trägt nur das Stand-Kennzeichen")
        self.assertIsInstance(antwort[FELD], (str, int, float))
        self.assertLess(len(b), 256, text)
        for verboten in (KANARIE, KANARIE_TAG, KANARIE_ZEIT):
            self.assertNotIn(verboten, text)

    def test_5_nur_get(self):
        for methode in ("POST", "PUT", "DELETE"):
            s, b, dauer = self.roh(methode, ROUTE, {})                      # mit JSON-Kopf: abgelehnt wegen der Methode, nicht wegen des Kopfs
            self.assertTrue(400 <= s < 500, f"{methode}: {s} {b[:200]!r}")
            self.assertLess(dauer, SOFORT, methode)

    def test_6_volle_plaetze_beenden_die_aelteste(self):
        jetzt = self.kennzeichen()
        wartende = []
        for _ in range(GRENZE_HOECHSTENS):
            wartende.append(self.im_hintergrund_warten(jetzt, FRIST_ECHT + SPIEL))
            time.sleep(NOCH_WARTEND)                                          # feste Reihenfolge: die erste ist die älteste
        self.assertTrue(all(f.is_alive() for f, _ in wartende), "bei freien Plätzen warten alle")
        neue, neu_ergebnis = self.im_hintergrund_warten(jetzt, FRIST_ECHT + SPIEL)
        aelteste, ergebnis = wartende[0]
        aelteste.join(SOFORT)
        self.assertFalse(aelteste.is_alive(), "volle Plätze: die älteste Warte-Anfrage muss sofort enden")
        s, antwort, _ = ergebnis[0]
        self.assertEqual(s, 200, antwort)
        self.assertEqual(antwort, {FELD: jetzt}, "beendet mit dem aktuellen Stand, nur dem Kennzeichen")
        time.sleep(NOCH_WARTEND)
        self.assertEqual(neu_ergebnis, [], "die neue Warte-Anfrage wartet statt abgewiesen zu werden")
        self.assertTrue(all(f.is_alive() for f, _ in wartende[1:]), "nur die älteste endet")
        s, _, dauer = self.roh("GET", "/api/version")
        self.assertEqual(s, 200)
        self.assertLess(dauer, SOFORT, "bei vollen Plätzen bleibt der Dienst für andere Anfragen frei")
        self.kommen()                                                           # weckt alle: keine Warte-Anfrage bleibt für den nächsten Test stehen
        for faden, _ in wartende[1:] + [(neue, neu_ergebnis)]:
            faden.join(AUSLOESEN)
            self.assertFalse(faden.is_alive())

    def test_6b_missbrauch_bekommt_429(self):
        for nummer in range(MISSBRAUCH + 1):
            s, antwort, dauer = self.warten(SEIT_UNBEKANNT)
            self.assertLess(dauer, SOFORT)
            if s != 200:
                break
        self.assertEqual(nummer, MISSBRAUCH, f"429 erst nach {MISSBRAUCH} Warte-Anfragen im Fenster, hier nach {nummer}")
        self.assertEqual(s, 429, antwort)
        self.assertEqual(set(antwort), {"fehler"}, "429 ohne interne Angaben")

    def test_7_auf_8794_ohne_zugang_abgelehnt(self):
        os.environ["HO_PLATTFORM"] = "desktop"
        self.addCleanup(os.environ.pop, "HO_PLATTFORM", None)
        im_netz_dieses_rechners(self)
        alt, server.OBERFLAECHE_PORT = server.OBERFLAECHE_PORT, 0             # irgendein freier Anschluss
        try:
            s, b, _ = self.roh("PUT", "/api/abgleich", {"oberflaeche": True})
            self.assertEqual(s, 200, b)
            port = server._oberflaeche["dienst"].server_address[1]
            s, antwort, dauer = self.warten(port=port)
            self.assertEqual(s, 403, antwort)
            self.assertLess(dauer, SOFORT)
            s, antwort, _ = self.warten("x", port=port, kopf={"Cookie": "zugang=falsch"})
            self.assertEqual(s, 403, antwort)
            geheim = sicherung.geraet_lesen(self.ordner)["oberflaeche_zugang"]  # Gegenprobe: mit Zugang antwortet die Route dort
            s, keks, _ = self.roh_keks(port, "/?z=" + geheim)
            self.assertEqual(s, 303)
            s, antwort, _ = self.warten(port=port, kopf={"Cookie": keks})
            self.assertEqual(s, 200, antwort)
            self.assertIn(FELD, antwort)
        finally:
            server.oberflaeche_schalten(None, self.ordner, False)
            server.OBERFLAECHE_PORT = alt
            sicherung.geraet_aendern(self.ordner, oberflaeche=False)

    def roh_keks(self, port, pfad):
        """GET an 8794 zum Anmelden mit dem Geheimnis; liefert (Status, Cookie „name=wert“, Körper)."""
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            c.request("GET", pfad)
            r = c.getresponse()
            return r.status, (r.getheader("Set-Cookie") or "").split(";")[0], r.read()
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
