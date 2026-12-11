# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""GitHub als Speicherort (sicherung.GitHubZiel): ein eigenes Repo, öffentlich oder privat, hält die verschlüsselten Sync-Dateien.
Die Tests sprechen nie mit GitHub: Ein kleiner Dienst auf 127.0.0.1 antwortet wie dessen Schnittstelle. Token und Repo sind erfunden."""
import base64
import hashlib
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from daten import sync  # noqa: E402
from daten import konfig  # noqa: E402
import server  # noqa: E402
from daten import sicherung  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.speicherziel import TestZiel  # noqa: E402
from tests import testhilfen

PASSWORT = "pruef-passwort-1"
REPO = "ich/zeiten"
TOKEN = "github_pat_" + "A1b2" * 10
BASIS = "/repos/" + REPO


class Falsch(BaseHTTPRequestHandler):
    """Antwortet wie die Schnittstelle von GitHub, soweit die App sie benutzt. Spielt dazu den Zwischenspeicher des Browsers nach (GitHub sendet
    „Cache-Control: private, max-age=60“): Ein GET ohne bedingten Kopf (If-None-Match) und ohne „Cache-Control: no-cache“ bekommt die alte Antwort."""
    dateien, privat, push, geschrieben, sperre, puts, gemerkt, ohne_frische = {}, True, True, 0, 0, 0, {}, 0

    def _frisch_verlangt(self):
        """Liefert, ob die Anfrage eine frische Antwort verlangt (If-None-Match oder no-cache)."""
        return bool(self.headers.get("If-None-Match")) or "no-cache" in (self.headers.get("Cache-Control") or "")

    def log_message(self, *_):
        """Schaltet das Protokoll des Testdienstes stumm."""
        pass

    def _json(self, status, d):
        """Sendet d als JSON mit dem Status."""
        roh = json.dumps(d).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def _erlaubt(self):
        """Liefert, ob das richtige Token mitkommt; sonst antwortet er mit 401."""
        if self.headers.get("Authorization") == "Bearer " + TOKEN:
            return True
        self._json(401, {"message": "Bad credentials"})
        return False

    def do_GET(self):
        """Beantwortet Repo-Abfrage, Liste und Inhalt der Dateien wie GitHub, mit Zwischenspeicher wie ein Browser."""
        k = type(self)
        if not self._erlaubt():
            return None
        if not self._frisch_verlangt():
            k.ohne_frische += 1
            if self.path in k.gemerkt:                      # wie der Browser: dieselbe Adresse innerhalb von 60 Sekunden aus dem Zwischenspeicher
                return self._json(200, k.gemerkt[self.path])
        if self.path == BASIS + "/contents/" and k.dateien:
            k.gemerkt[self.path] = [{"name": n, "sha": hashlib.sha1(d).hexdigest(), "type": "file"} for n, d in k.dateien.items()]
        if self.path == BASIS:
            return self._json(200, {"private": k.privat, "permissions": {"push": k.push}})
        if self.path == BASIS + "/contents/":
            if not k.dateien:
                return self._json(404, {"message": "This repository is empty."})
            return self._json(200, [{"name": n, "sha": hashlib.sha1(d).hexdigest(), "type": "file"} for n, d in k.dateien.items()])
        if self.path.startswith(BASIS + "/git/blobs/"):
            for d in k.dateien.values():
                if hashlib.sha1(d).hexdigest() == self.path.rsplit("/", 1)[1]:
                    return self._json(200, {"encoding": "base64", "content": base64.encodebytes(d).decode()})   # mit Zeilenumbrüchen, wie GitHub
        return self._json(404, {"message": "Not Found"})

    def do_PUT(self):
        """Legt eine Datei an oder ersetzt sie wie GitHub; Sperre und fehlendes sha führen zu Fehlern."""
        k = type(self)
        roh = self.rfile.read(int(self.headers["Content-Length"]))   # erst lesen, dann antworten: sonst bricht Windows die Verbindung manchmal ab (WinError 10053)
        if not self._erlaubt():
            return None
        k.puts += 1
        if k.sperre:
            return self._json(k.sperre, {"message": "Resource not accessible by personal access token"})
        name = self.path[len(BASIS + "/contents/"):]
        b = json.loads(roh)
        if name in k.dateien and "sha" not in b:            # wie GitHub: Ersetzen ohne Kennung ist ein ungültiger Auftrag
            return self._json(422, {"message": "Invalid request. sha wasn't supplied."})
        if not self.path.startswith(BASIS + "/contents/") or (name in k.dateien and b.get("sha") != hashlib.sha1(k.dateien[name]).hexdigest()):
            return self._json(409, {"message": "sha stimmt nicht"})
        k.dateien[name] = base64.b64decode(b["content"])
        k.geschrieben += 1
        return self._json(200, {"content": {"sha": hashlib.sha1(k.dateien[name]).hexdigest()}})

    def do_DELETE(self):
        """Löscht eine Datei wie GitHub; fehlende Datei 404, falsches sha 409."""
        k = type(self)
        roh = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not self._erlaubt():
            return None
        name = self.path[len(BASIS + "/contents/"):]
        if name not in k.dateien:
            return self._json(404, {"message": "Not Found"})
        if json.loads(roh or b"{}").get("sha") != hashlib.sha1(k.dateien[name]).hexdigest():
            return self._json(409, {"message": "sha stimmt nicht"})
        del k.dateien[name]
        return self._json(200, {"content": None, "commit": {}})


class GitHub(unittest.TestCase):
    """Prüft das Synchronisieren über ein eigenes GitHub-Repo gegen einen nachgebauten GitHub-Dienst: Lesen, Schreiben, Löschen, Fehler und
    Token bei Weiterleitung."""
    @classmethod
    def setUpClass(cls):
        """Startet den nachgebauten GitHub-Dienst und die Desktop-Fassung in einem Temp-Ordner, mit schnellen Schlüsselrunden."""
        cls.runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        cls.falsch = ThreadingHTTPServer(("127.0.0.1", 0), Falsch)
        threading.Thread(target=cls.falsch.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        cls.api_alt, sicherung.GitHubZiel.api = sicherung.GitHubZiel.api, f"http://127.0.0.1:{cls.falsch.server_address[1]}"
        cls.t = tempfile.TemporaryDirectory()
        cls.ordner = os.path.join(cls.t.name, "dienst")
        cls.httpd, cls.db = server.erstellen(cls.ordner, 0)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        """Stoppt beide Dienste und stellt GitHub-Adresse, Schlüsselrunden, Plattform und Voreinstellungen wieder her."""
        for dienst in (cls.httpd, cls.falsch):
            dienst.shutdown()
            dienst.server_close()
        sicherung.GitHubZiel.api, sicherung.RUNDEN = cls.api_alt, cls.runden
        os.environ.pop("HO_PLATTFORM", None)
        konfig.zuruecksetzen()

    def setUp(self):
        """Setzt die Plattform auf Desktop und leert den Zustand des nachgebauten GitHub-Dienstes."""
        os.environ["HO_PLATTFORM"] = "desktop"
        Falsch.dateien, Falsch.privat, Falsch.push, Falsch.geschrieben, Falsch.sperre, Falsch.puts, Falsch.gemerkt, Falsch.ohne_frische = {}, True, True, 0, 0, 0, {}, 0

    def geraet(self, name):
        """Legt ein Gerät mit eigener Datenbank und demselben Passwort an und liefert (Datenbank, Ordner)."""
        basis = os.path.join(self.t.name, self.id().rsplit(".", 1)[1])
        return testhilfen.geraet_anlegen(basis, name, PASSWORT, "zeiterfassung.db")

    def js(self, methode, pfad, daten=None):
        """Schickt eine Anfrage mit JSON-Kopf an die Desktop-Fassung und liefert (Status, JSON-Körper, roher Körper)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers={"Content-Type": "application/json"})
            r = c.getresponse()
            roh = r.read()
            return r.status, json.loads(roh), roh
        finally:
            c.close()

    def test_token_geht_bei_einer_weiterleitung_nicht_mit(self):
        """Prüfung 17.11.2026: urllib reicht bei einer Weiterleitung alle Kopfzeilen weiter, auch zu einem anderen Rechner und auf http.
        Das Token gehört nur zu GitHub."""
        gesehen = []

        class Fremd(BaseHTTPRequestHandler):
            """Fremder Testdienst: merkt die Kopfzeile Authorization und antwortet mit 404."""
            def log_message(self, *_):
                """Schaltet das Protokoll des Testdienstes stumm."""
                pass

            def do_GET(self):
                """Merkt die Kopfzeile Authorization und antwortet mit 404."""
                gesehen.append(self.headers.get("Authorization"))
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

        fremd = ThreadingHTTPServer(("127.0.0.1", 0), Fremd)

        class Weiter(Fremd):
            """Testdienst, der jede Anfrage zum fremden Dienst umleitet."""
            def do_GET(self):
                """Leitet mit 302 zum fremden Dienst um."""
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{fremd.server_address[1]}/fremd")
                self.send_header("Content-Length", "0")
                self.end_headers()

        weiter = ThreadingHTTPServer(("127.0.0.1", 0), Weiter)
        for dienst in (fremd, weiter):
            threading.Thread(target=dienst.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        try:
            ziel = sicherung.GitHubZiel(REPO, TOKEN)
            ziel.api = f"http://127.0.0.1:{weiter.server_address[1]}"
            with self.assertRaises(OSError):
                ziel.pruefen()
            self.assertEqual(gesehen, [])                    # Fund 08.12.2026: der Weiterleitung folgt die App gar nicht
        finally:
            for dienst in (fremd, weiter):
                dienst.shutdown()
                dienst.server_close()

    def test_ziel_liest_und_schreibt(self):
        ziel, name = sicherung.GitHubZiel(REPO, TOKEN), "abgleich-00000000000000aa.zsich"
        self.assertEqual(ziel.sync_namen(), [])                                       # leeres Repo ist kein Fehler
        ziel.ablegen(name, b"eins" * 400_000)                                             # über 1 MB: geht über die Blob-Adresse
        Falsch.dateien["README.md"] = b"fremd"
        frisch = sicherung.GitHubZiel(REPO, TOKEN)
        self.assertEqual(frisch.sync_namen(), [name])                                 # fremde Dateien im Repo zählen nicht
        self.assertEqual(frisch.lesen(name), b"eins" * 400_000)
        ziel.ablegen(name, b"zwei")                                                       # überschreiben braucht die Kennung der alten Fassung
        frisch.sync_namen()
        self.assertEqual(frisch.lesen(name), b"zwei")
        for fremd in ("README.md", "../geraet.json", "abgleich-xyz.zsich"):
            with self.assertRaises(sicherung.SicherungFehler):
                ziel.ablegen(fremd, b"x")
            with self.assertRaises(sicherung.SicherungFehler):
                ziel.lesen(fremd)

    def test_zweiter_sync_liest_die_liste_frisch(self):
        """Fehler 422 (22.11.2026): Der Browser hielt die Liste /contents/ bis 60 Sekunden vor. Ein zweiter Sync bekam die alte Liste ohne die eigene Datei
        und schickte PUT ohne sha. Jedes GET verlangt deshalb eine frische Antwort; der Nachbau antwortet sonst aus seinem Zwischenspeicher."""
        (a, ordner_a), (b, ordner_b) = self.geraet("a"), self.geraet("b")
        b.tag_setzen(date(2027, 1, 4), 465, 0, "", "von B")
        self.assertTrue(sync.synchronisieren(b, ordner_b, sicherung.GitHubZiel(REPO, TOKEN))["ok"])
        Falsch.gemerkt.clear()                                                            # nur der Browser von A merkt sich etwas
        self.assertTrue(sync.synchronisieren(a, ordner_a, sicherung.GitHubZiel(REPO, TOKEN), PASSWORT)["ok"])
        a.tag_setzen(date(2027, 1, 5), 480, 0, "", "von A")
        r = sync.synchronisieren(a, ordner_a, sicherung.GitHubZiel(REPO, TOKEN), PASSWORT)
        self.assertTrue(r["ok"], r)
        self.assertEqual(Falsch.ohne_frische, 0)                                          # kein GET darf aus einem Zwischenspeicher kommen
        self.assertEqual(Falsch.puts, Falsch.geschrieben)                                 # kein abgewiesenes PUT

    def test_ohne_aenderung_kein_neuer_commit(self):
        """Fund 14: Jedes Ablegen ist bei GitHub ein Commit mit der ganzen Datei. Ein Sync ohne Änderung legt deshalb nichts ab; erst eine Änderung tut es."""
        b, ordner_b = self.geraet("b")
        b.tag_setzen(date(2027, 1, 4), 465, 0, "", "von B")
        self.assertTrue(sync.synchronisieren(b, ordner_b, sicherung.GitHubZiel(REPO, TOKEN))["ok"])
        vorher = Falsch.puts
        for _ in range(2):
            self.assertTrue(sync.synchronisieren(b, ordner_b, sicherung.GitHubZiel(REPO, TOKEN))["ok"])
        self.assertEqual(Falsch.puts, vorher)
        b.tag_setzen(date(2027, 1, 5), 480, 0, "", "")
        self.assertTrue(sync.synchronisieren(b, ordner_b, sicherung.GitHubZiel(REPO, TOKEN))["ok"])
        self.assertEqual(Falsch.puts, vorher + 1)

    def test_put_mit_alter_kennung_wird_einmal_wiederholt(self):
        """Antwortet GitHub beim Ablegen mit 422 (sha fehlt) oder 409 (sha veraltet), holt das Ziel die Kennung frisch und versucht es genau einmal neu."""
        name = "abgleich-00000000000000aa.zsich"
        sicherung.GitHubZiel(REPO, TOKEN).ablegen(name, b"eins")
        for kennung, inhalt in (({}, b"zwei"), ({name: "0" * 40}, b"drei")):              # ohne sha (422) und mit veralteter sha (409)
            with self.subTest(kennung=kennung):
                ziel, vorher = sicherung.GitHubZiel(REPO, TOKEN), Falsch.puts
                ziel._kennung = dict(kennung)
                ziel.ablegen(name, inhalt)
                self.assertEqual((Falsch.dateien[name], Falsch.puts - vorher), (inhalt, 2))
        Falsch.sperre, vorher = 422, Falsch.puts                                          # bleibt es beim Fehler: kein dritter Versuch
        with self.assertRaises(sicherung.GitHubFehler):
            sicherung.GitHubZiel(REPO, TOKEN).ablegen(name, b"vier")
        self.assertEqual(Falsch.puts - vorher, 2)
        Falsch.sperre, vorher = 500, Falsch.puts                                          # andere Fehler werden nicht wiederholt
        with self.assertRaises(sicherung.GitHubFehler):
            sicherung.GitHubZiel(REPO, TOKEN).ablegen(name, b"vier")
        self.assertEqual(Falsch.puts - vorher, 1)

    def test_falsches_token_und_fehlendes_repo_sind_oserror(self):
        with self.assertRaises(OSError):
            sicherung.GitHubZiel(REPO, "falsch" * 5).sync_namen()
        with self.assertRaises(OSError):
            sicherung.GitHubZiel("ich/fehlt", TOKEN).pruefen()
        ohne_dienst = sicherung.GitHubZiel(REPO, TOKEN, warten=1)
        ohne_dienst.api = "http://127.0.0.1:9"
        with self.assertRaises(OSError):
            ohne_dienst.sync_namen()

    def test_zwei_geraete_gleichen_ueber_github_ab(self):
        (a, ordner_a), (b, ordner_b) = self.geraet("a"), self.geraet("b")
        a.tag_setzen(date(2027, 1, 4), 465, 0, "", "von A")
        self.assertTrue(sync.synchronisieren(a, ordner_a, sicherung.GitHubZiel(REPO, TOKEN))["ok"])
        r = sync.synchronisieren(b, ordner_b, sicherung.GitHubZiel(REPO, TOKEN), PASSWORT)
        self.assertEqual((r["ok"], r["geraete"], r["uebernommen"]), (True, 1, 1))
        self.assertEqual(Falsch.geschrieben, 2)
        for datei in Falsch.dateien.values():
            self.assertTrue(datei.startswith(sicherung.KENNUNG))                         # bei GitHub liegt nur Verschlüsseltes
            self.assertNotIn(b"von A", datei)

    def test_altes_geraet_entfernen_loescht_nur_seine_datei(self):
        """Seit 22.11.2026 (Auftrag): Nach einer Neuinstallation bleibt die Datei des alten Geräts im Repo und zählt mit.
        „Gerät entfernen“ löscht nur diese fremde Datei (DELETE mit sha); Einträge und die eigene Datei bleiben."""
        (a, ordner_a), (b, ordner_b) = self.geraet("a"), self.geraet("b")
        b.tag_setzen(date(2027, 1, 4), 465, 0, "", "von B")
        with mock.patch.object(sicherung, "VERSION", "20261201.1742"):         # echte Version im Kopf, unabhängig von der Prüfversion (Plan 8a)
            sync.synchronisieren(b, ordner_b, sicherung.GitHubZiel(REPO, TOKEN))
        sync.synchronisieren(a, ordner_a, sicherung.GitHubZiel(REPO, TOKEN), PASSWORT)
        eigene, fremde = (sicherung.sync_name(sicherung.geraet_lesen(o)["geraet"]) for o in (ordner_a, ordner_b))
        andere = sync.stand(a, ordner_a, None)["andere_geraete"]
        self.assertEqual([(g["name"], g["kurz"], g["veraltet"], g["abgemeldet"]) for g in andere], [(fremde, fremde[9:15], False, False)])
        self.assertTrue(andere[0]["erstellt"] and andere[0]["app"])
        alt = (datetime.now() - timedelta(days=sync.VERALTET_TAGE + 1)).isoformat(timespec="seconds")
        sicherung.geraet_aendern(ordner_a, sync_geraete={fremde: {**andere[0], "erstellt": alt}})
        self.assertTrue(sync.stand(a, ordner_a, None)["andere_geraete"][0]["veraltet"])     # länger als 30 Tage nichts geschrieben: Vorschlag
        self.assertEqual(sync.stand(a, ordner_a, None)["veraltet_tage"], sync.VERALTET_TAGE)   # die Oberfläche nennt die Grenze aus der App
        self.assertEqual(sync.entfernen(ordner_a, [sicherung.GitHubZiel(REPO, TOKEN)], fremde), 1)
        self.assertEqual(list(Falsch.dateien), [eigene])
        st = sync.stand(a, ordner_a, None)
        self.assertEqual((st["geraete_aktiv"], st["andere_geraete"]), (1, []))
        self.assertEqual([t.notiz for t in a.tage(2027)], ["von B"])                    # die Einträge bleiben
        for falsch in (eigene, "abgleich-xyz.zsich", "../" + fremde, 5):
            with self.subTest(name=falsch), self.assertRaises(ValueError):
                sync.entfernen(ordner_a, [sicherung.GitHubZiel(REPO, TOKEN)], falsch)
        self.assertEqual(list(Falsch.dateien), [eigene])

    def test_ohne_aenderung_kein_neuer_commit(self):
        """Jedes Ablegen ist bei GitHub ein Commit. Geschrieben wird nur, wenn sich der eigene Stand geändert hat, auch wenn dazwischen ein anderes Ziel synchronisiert."""
        a, ordner = self.geraet("a")
        a.tag_setzen(date(2027, 1, 5), 480, 0, "", "")
        github, ordner_ziel = sicherung.GitHubZiel(REPO, TOKEN), TestZiel()
        sync.synchronisieren(a, ordner, github)
        sync.synchronisieren(a, ordner, ordner_ziel)                                       # der Cloud-Ordner daneben vergisst den Stand bei GitHub nicht
        sync.synchronisieren(a, ordner, sicherung.GitHubZiel(REPO, TOKEN))
        self.assertEqual(Falsch.geschrieben, 1)
        a.tag_setzen(date(2027, 1, 6), 480, 0, "", "")
        sync.synchronisieren(a, ordner, ordner_ziel)                                       # der Ordner bekommt die Änderung zuerst …
        sync.synchronisieren(a, ordner, sicherung.GitHubZiel(REPO, TOKEN))                 # … GitHub trotzdem auch
        self.assertEqual(Falsch.geschrieben, 2)
        sicherung.passwort_setzen(ordner, PASSWORT + "-neu")                              # neues Passwort: die Datei bei GitHub neu verschlüsseln
        sync.synchronisieren(a, ordner, sicherung.GitHubZiel(REPO, TOKEN))
        self.assertEqual(Falsch.geschrieben, 3)

    def test_schnittstelle_verbinden_synchronisieren_trennen(self):
        s, d, roh = self.js("GET", "/api/abgleich")
        self.assertIsNone(d["github"])
        for falsch in ({"repo": "ohne-schraegstrich", "token": TOKEN}, {"repo": "ich/../x", "token": TOKEN}, {"repo": REPO, "token": "kurz"},
                       {"repo": REPO, "token": TOKEN + " \r\nX: y"}, {"repo": REPO}, "text", {"repo": "ich/fehlt", "token": TOKEN}, {"repo": REPO, "token": "f" * 40}):
            self.assertEqual(self.js("PUT", "/api/abgleich", {"github": falsch})[0], 400, falsch)
        Falsch.push = False
        self.assertEqual(self.js("PUT", "/api/abgleich", {"github": {"repo": REPO, "token": TOKEN}})[0], 400)     # Token darf nur lesen
        Falsch.push = True
        self.assertIsNone(self.js("GET", "/api/abgleich")[1]["github"])
        s, d, roh = self.js("PUT", "/api/abgleich", {"github": {"repo": REPO, "token": TOKEN}})
        self.assertEqual((s, d["github"]), (200, {"repo": REPO, "privat": True}))
        self.assertNotIn(TOKEN.encode(), roh)                                             # das Token verlässt das Gerät nie wieder
        self.assertTrue(d["auto"])                                                        # mit GitHub verbunden: gleicht von selbst ab (nach Änderungen, alle 15 Minuten)
        vorher = d["stand"]
        self.db.tag_setzen(date(2027, 1, 5), 480, 0, "", "")                              # wie eine Übernahme im Hintergrund
        self.assertNotEqual(self.js("GET", "/api/abgleich")[1]["stand"], vorher)          # daran erkennt eine offene Seite, dass sie neu zeichnen muss
        self.db.tag_setzen(date(2027, 1, 5), 0, 0, "", "")
        self.js("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})
        s, d, roh = self.js("POST", "/api/abgleich/jetzt", {})
        self.assertEqual((s, d["letzter"]["ok"]), (200, True), d)
        self.assertEqual(len(Falsch.dateien), 1)
        Falsch.privat = False                                                             # öffentliches Repo: seit 10.12.2026 abgelehnt (S7), die Verbindung bleibt
        self.assertEqual(self.js("PUT", "/api/abgleich", {"github": {"repo": REPO, "token": TOKEN}})[0], 400)
        self.assertEqual(self.js("GET", "/api/abgleich")[1]["github"]["repo"], REPO)
        self.assertIsNone(self.js("PUT", "/api/abgleich", {"github": None})[1]["github"])
        g = sicherung.geraet_lesen(self.ordner)
        self.assertEqual((g["github_repo"], g["github_token"]), ("", ""))

    def test_fehler_von_github_nennt_den_grund(self):
        self.js("PUT", "/api/abgleich", {"github": {"repo": REPO, "token": TOKEN}})
        self.addCleanup(self.js, "PUT", "/api/abgleich", {"github": None})
        self.js("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})
        for status in (403, 404):                                                         # Token ohne Schreibrecht: GitHub antwortet je nach Token mit 403 oder 404
            Falsch.sperre = status
            s, d, roh = self.js("POST", "/api/abgleich/jetzt", {})
            self.assertEqual(s, 400)
            self.assertIn("Contents: Read and write", roh.decode())
            self.assertNotIn(TOKEN.encode(), roh)
        Falsch.sperre = 0
        ohne_netz = sicherung.GitHubZiel.api
        sicherung.GitHubZiel.api = "http://127.0.0.1:9"                                   # nicht erreichbar
        try:
            s, d, roh = self.js("POST", "/api/abgleich/jetzt", {})
        finally:
            sicherung.GitHubZiel.api = ohne_netz
        self.assertEqual(s, 400)
        self.assertIn("GitHub", roh.decode())
        self.assertNotIn("Sicherungsziel", roh.decode())

    def test_kopplung_gibt_die_verbindung_weiter(self):
        _, ordner_a = self.geraet("a")
        _, ordner_b = self.geraet("b")
        sicherung.geraet_aendern(ordner_a, github_repo=REPO, github_token=TOKEN)
        server._koppel_merken(ordner_b, server._koppel_inhalt(sicherung.geraet_lesen(ordner_a)), uebernehmen=False)
        g = sicherung.geraet_lesen(ordner_b)
        self.assertEqual((g["github_repo"], g["github_token"], g["github_privat"], g["abgleich_auto"]), (REPO, TOKEN, True, True))   # öffentlich: KoppelnNurPrivatUndFein
        sicherung.geraet_aendern(ordner_a, github_repo="ich/anderes")                     # eine eigene Verbindung überschreibt die Kopplung nicht
        server._koppel_merken(ordner_b, server._koppel_inhalt(sicherung.geraet_lesen(ordner_a)), uebernehmen=False)
        self.assertEqual(sicherung.geraet_lesen(ordner_b)["github_repo"], REPO)
        kaputt = json.dumps({**json.loads(server._koppel_inhalt(sicherung.geraet_lesen(ordner_a))), "github": {"repo": "x/../y", "token": "a b"}}).encode()
        _, ordner_c = self.geraet("c")
        server._koppel_merken(ordner_c, kaputt, uebernehmen=False)                        # Unbrauchbares wird nicht übernommen
        self.assertEqual(sicherung.geraet_lesen(ordner_c)["github_repo"], "")

    def test_automatik_bleibt_stumm_ohne_verbindung(self):
        _, ordner = self.geraet("a")
        self.assertIsNone(server.github_ziel(ordner))                                     # nichts eingetragen
        sicherung.geraet_aendern(ordner, github_repo=REPO, github_token=TOKEN)
        self.assertIsInstance(server.github_ziel(ordner, pruefen=True), sicherung.GitHubZiel)
        sicherung.geraet_aendern(ordner, github_token="f" * 40)
        self.assertIsInstance(server.github_ziel(ordner, pruefen=True), sicherung.GitHubZiel)   # abgelehnt (seit 30.11.2026): der Sync meldet es sofort
        with mock.patch.object(sicherung.GitHubZiel, "sync_namen", side_effect=sicherung.GitHubFehler(sicherung.GITHUB_WEG)):
            self.assertIsNone(server.github_ziel(ordner, pruefen=True))                   # nicht erreichbar: kein Fehler, später wieder
        self.assertIsInstance(server.github_ziel(ordner), sicherung.GitHubZiel)           # von Hand: Der Fehler soll sichtbar werden


class Anzeige(unittest.TestCase):
    """Karte „GitHub als Speicherort“ in der Oberfläche (darstellung.js)."""

    def test_repo_in_eigener_zeile_unter_verbunden_mit(self):
        """Prüfbefund 24.11.2026: neben dem langen Repo-Namen brach die Beschriftung am Handy als „Verbunden mi|t“; Beschriftung, Repo und Art je eine Zeile."""
        js = open(os.path.join(os.path.dirname(__file__), "..", "app", "web", "darstellung.js"), encoding="utf-8").read()
        self.assertIn('<div class="zeile"><span>Verbunden mit<br><b>${esc(s.github.repo)}</b><br><small>', js)
        self.assertNotIn("Verbunden\\u00a0mit", js)


if __name__ == "__main__":
    unittest.main()
