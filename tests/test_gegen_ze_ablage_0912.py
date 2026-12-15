# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Team T13 „Sicherheit mit Protokolländerung“ (Plan 09.12.2026, Punkte S2, S5, S7, S10, S14, S16 und Rest a aus T5), unabhängig vom
Bauteam geschrieben. Sie prüfen nur über Einstiege, die es schon gibt (HTTP-Routen, NetzZiel, Synchronisieren, passwort_setzen, github_verbinden,
Anmeldedienst), nie über neue Namen: Das Drahtformat des Lese-Nachweises legt das Bauteam fest, der Test sieht nur, ob ein Gerät mit dem
richtigen Schlüssel liest und alle anderen nicht. Nur Wegwerf-Ordner, nur 127.0.0.1, alle Werte erfunden, keine echte Datenbank, kein Netz nach außen."""
import http.client
import inspect
import json
import os
import tempfile
import threading
import time
import unittest
from datetime import date
from unittest import mock

import server
from daten import sicherung, sync
from routen import anschluesse
from routen.eingabe import Fehler
from routen.ziele import ablage_des_servers, eigene_ablage, github_verbinden
from tests import testhilfen
from tests.test_anmeldedienst import GLEICH, KleinBasis, anfrage_an, anmeldedienst, frei, passwort
import tests.test_sicherheit_anschluesse as anschluss_tests
from tests.test_sicherheit_anschluesse import HIER, MitNetz
from tests.vorlage import SERVER_TAKT

PASSWORT = "gegentest-ablage-passwort-2028"         # 30 Zeichen, erfunden
PASSWORT_ALT = "acht8zch"                           # 8 Zeichen: so kurz durfte es vor dem 09.12.2026 sein
MINDESTLAENGE = 12                                  # Entscheidung des Entwicklers 09.12.2026 (S2/E4): neue Sync-Passwörter mindestens 12 Zeichen
MARKE = "Marke-Echo-4q7z"                           # darf in keiner Fehlerantwort stehen
SCHALTTAG, SILVESTER = date(2028, 2, 29), date(2027, 12, 31)
COOKIE_DAUER_S = 7 * 24 * 3600                      # S5: Geräte-Cookie gilt 7 Tage, gleitend
INTERN_TOKEN = "intern-geheim-0912"                 # S14, erfunden
SPERR_HOECHSTENS = 30                               # so viele Fehlversuche reichen sicher für eine Sperre (heute 5)
NACH_DER_SPERRE_S = 2 * 3600                        # länger als die längste Sperre (heute eine Stunde)
GITHUB_PAT = "github_pat_" + "A1b2C3d4E5f6G7h8I9j0K1" + "_" + "x" * 59    # Form eines fein granulierten Tokens, erfunden
GITHUB_KLASSISCH = "ghp_" + "Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4J3i2"       # Form eines klassischen Tokens, erfunden
REPO = "ich/zeiterfassung-daten"


def roh_anfrage(port: int, methode: str, pfad: str, kopf: dict = None, koerper: bytes = None) -> tuple:
    """Rohe Anfrage an 127.0.0.1:port -> (Status, Kopfzeilen als dict mit kleinen Namen, Körper als Bytes)."""
    v = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        v.request(methode, pfad, body=koerper, headers=kopf or {})
        r = v.getresponse()
        return r.status, {k.lower(): w for k, w in r.getheaders()}, r.read()
    finally:
        v.close()


def probe_hex(daten: str) -> str:
    """Die Probe zum Schlüssel dieses Ordners: Mit ihr ließe sich jedes Passwort offline prüfen (S2)."""
    g = sicherung.geraet_lesen(daten)
    return sicherung._probe(bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"])).hex()


# --- S2: Lesen aus der Ablage nur mit Lese-Nachweis, am Server ------------------------------------------------------------------

class S2AmServer(unittest.TestCase):
    """Server-Fassung mit Sync-Passwort und eigener Sync-Datei in der Ablage (Aufbau wie test_ablage.AblageMitNachweis)."""

    def setUp(self):
        """Server in einem Wegwerf-Ordner, schnelle Schlüsselrunden, Passwort gesetzt, ein Tag am Schalttag und einer an Silvester, synchronisiert."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = t.name
        umgebung = mock.patch.dict(os.environ, HO_PLATTFORM="server")
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        runden = mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN)
        runden.start()
        self.addCleanup(runden.stop)
        self.daten = os.path.join(self.tmp, "server")
        self.httpd, self.db = server.erstellen(self.daten, 0)
        self.port = self.httpd.server_address[1]
        self.adresse = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def mit_passwort_und_datei(self, pw: str = PASSWORT) -> str:
        """Sync-Passwort am Server, zwei Tage an Grenzen, eigene Sync-Datei abgelegt -> deren Name."""
        if len(pw) >= MINDESTLAENGE:
            sicherung.passwort_setzen(self.daten, pw)
        else:                                                                    # kurzes Passwort einer älteren Fassung: passwort_setzen nähme es nicht mehr
            sicherung.geraet_aendern(self.daten, **self.alter_schluessel(pw))
        self.db.tag_setzen(SCHALTTAG, 480, 0, "", "Schalttag")
        self.db.tag_setzen(SILVESTER, 0, 300, "", "Silvester")
        self.assertTrue(sync.synchronisieren(self.db, self.daten, ablage_des_servers(self.daten))["ok"])
        return sicherung.sync_name(sicherung.geraet_lesen(self.daten)["geraet"])

    @staticmethod
    def alter_schluessel(pw: str) -> dict:
        """Felder für geraet.json wie nach passwort_setzen einer älteren Fassung, die auch 8 Zeichen annahm."""
        salz = bytes(range(16))
        return {"salz": salz.hex(), "schluessel": sicherung.schluessel_ableiten(pw, salz, sicherung.RUNDEN_MIN).hex(), "runden": sicherung.RUNDEN_MIN}

    def liste_roh(self) -> bytes:
        """GET /api/ablage ohne alles, wie ein fremdes Gerät im Netz."""
        status, _, koerper = roh_anfrage(self.port, "GET", "/api/ablage")
        self.assertEqual(status, 200, koerper)
        return koerper

    def test_liste_verraet_keine_probe(self):
        """Salz und Runden ja, die Probe nicht: ohne Probe lässt sich ein Passwort nicht offline prüfen."""
        self.mit_passwort_und_datei()
        koerper = self.liste_roh()
        self.assertNotIn(probe_hex(self.daten).encode(), koerper)
        self.assertNotIn(b'"probe"', koerper)

    def test_liste_bringt_frischen_zufall(self):
        """Zwei Abrufe der Liste kündigen verschiedene Zufallszahlen an: Ein mitgeschnittener Lese-Nachweis gilt nicht noch einmal."""
        self.mit_passwort_und_datei()
        erste, zweite = json.loads(self.liste_roh()), json.loads(self.liste_roh())
        self.assertEqual(erste.pop("dateien"), zweite.pop("dateien"))
        self.assertNotEqual(erste, zweite)                                       # wo der Zufall steht, legt das Bauteam fest

    def test_datei_ohne_nachweis_403_ohne_inhalt_und_ohne_echo(self):
        """Ein älteres Gerät oder ein Fremder holt eine Datei ohne Nachweis: 403, kein Byte der Datei, eine Meldung, kein Echo der Anfrage."""
        name = self.mit_passwort_und_datei()
        datei = ablage_des_servers(self.daten).lesen(name)
        status, kopf, koerper = roh_anfrage(self.port, "GET", f"/api/ablage/{name}?m={MARKE}", {"X-Marke": MARKE, "User-Agent": MARKE})
        self.assertEqual(status, 403, koerper[:200])
        self.assertNotIn(datei[:64], koerper)
        self.assertTrue(kopf.get("content-type", "").startswith("application/json"), kopf)
        fehler = json.loads(koerper).get("fehler", "")
        self.assertTrue(fehler and fehler != "Nicht gefunden", fehler)            # ältere Fassungen bekommen eine klare Meldung
        self.assertNotIn(MARKE, koerper.decode("utf-8", "replace"))
        self.assertNotIn("Traceback", koerper.decode("utf-8", "replace"))

    def test_datei_mit_unsinnigem_nachweis_403(self):
        """Ein Nachweis, der nur so aussieht (Kopf, Abfrage), öffnet nichts."""
        name = self.mit_passwort_und_datei()
        for pfad, kopf in ((f"/api/ablage/{name}?nachweis={'0' * 64}", {}), (f"/api/ablage/{name}", {"X-Nachweis": "0" * 64}),
                           (f"/api/ablage/{name}?nachweis=%00%0d%0a", {})):
            with self.subTest(pfad=pfad, kopf=kopf):
                self.assertIn(roh_anfrage(self.port, "GET", pfad, kopf)[0], (400, 403))

    def test_ungueltiger_name_bleibt_404(self):
        self.mit_passwort_und_datei()
        for name in ("..%2fgeraet.json", "abgleich-XYZ.zsich", "abgleich-" + "a" * 15 + ".zsich", "zeiterfassung.db"):
            with self.subTest(name=name):
                self.assertEqual(roh_anfrage(self.port, "GET", "/api/ablage/" + name)[0], 404)

    def test_ohne_passwort_am_host_gibt_es_nichts_zu_lesen(self):
        """Hat der Host kein Sync-Passwort, kann niemand einen Nachweis bilden: auch dann keine Datei ohne Nachweis heraus."""
        name = sicherung.sync_name("a" * 16)
        sicherung.OrdnerZiel(os.path.join(self.daten, "abgleich"), "lokal").ablegen(name, b"ZEIT-Fremddatei")
        status, _, koerper = roh_anfrage(self.port, "GET", f"/api/ablage/{name}")
        self.assertNotEqual(status, 200)
        self.assertNotIn(b"ZEIT-Fremddatei", koerper)

    def test_geraet_mit_richtigem_passwort_liest_weiter(self):
        """Gutfall über das echte Protokoll (NetzZiel): Ein Gerät mit dem Passwort holt die Tage des Servers, Schalttag und Silvester."""
        self.mit_passwort_und_datei()
        a, oa = testhilfen.geraet_anlegen(self.tmp, "a", PASSWORT, "zeiterfassung.db")
        r = sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)
        self.assertTrue(r["ok"], r)
        self.assertEqual({t.datum for t in a.tage(2028)} | {t.datum for t in a.tage(2027)}, {SCHALTTAG, SILVESTER})
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse))["ok"])   # später ohne Passwort: Schlüssel gemerkt

    def test_geraet_mit_falschem_passwort_bekommt_nichts(self):
        self.mit_passwort_und_datei()
        b, ob = testhilfen.geraet_anlegen(self.tmp, "b", "Falsches-Passwort-99", "zeiterfassung.db")
        r = sync.synchronisieren(b, ob, sicherung.NetzZiel(self.adresse), "Falsches-Passwort-99")
        self.assertFalse(r["ok"])
        self.assertEqual(list(b.tage(2028)) + list(b.tage(2027)), [])

    def test_altes_kurzes_passwort_am_host_gilt_weiter(self):
        """Ein Host, dessen Passwort aus einer älteren Fassung nur 8 Zeichen hat, bleibt für Geräte mit diesem Passwort lesbar (alte bleiben gültig)."""
        self.mit_passwort_und_datei(PASSWORT_ALT)
        a, oa = testhilfen.geraet_anlegen(self.tmp, "a", PASSWORT, "zeiterfassung.db")
        r = sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT_ALT)
        self.assertTrue(r["ok"], r)
        self.assertIn(SCHALTTAG, {t.datum for t in a.tage(2028)})


# --- S2: dasselbe auf dem Anschluss der Freigabe (8793) ----------------------------------------------------------------------

def ausdruecklich_einschalten(test: unittest.TestCase, werte: dict) -> dict:
    """Startet die App im Netz HIER und schaltet wie die Person per PUT /api/abgleich ein (nicht über die Automatik: die fragt künftig
    nach dem Heimnetz) -> Stand aus der Antwort."""
    with mock.patch.object(anschluesse, "eigene_adressen", return_value=[HIER]), mock.patch.object(anschluesse, "netz_adresse", return_value=HIER):
        httpd = test.starten()
        threading.Thread(target=httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        test.addCleanup(httpd.server_close)
        test.addCleanup(httpd.shutdown)
        status, stand = anschluss_tests.FreigabeNurImEigenenNetz.anfrage(httpd, "PUT", "/api/abgleich", werte)
    test.assertEqual(status, 200, stand)
    return stand


class S2AufDerFreigabe(MitNetz):
    """Android-Fassung im eigenen Netz, 8793 ausdrücklich eingeschaltet, eine fremde Sync-Datei in der eigenen Ablage."""

    def setUp(self):
        """Wie MitNetz, dazu die Freigabe eingeschaltet und eine Datei in der Ablage."""
        super().setUp()
        self.name = sicherung.sync_name("c" * 16)
        eigene_ablage(self.ordner).ablegen(self.name, b"ZEIT-Datei-eines-Handys")
        ausdruecklich_einschalten(self, {"freigabe": True})
        self.assertIsNotNone(anschluesse._freigabe["dienst"])
        self.port = anschluesse._freigabe["dienst"].server_address[1]

    def test_liste_ohne_probe(self):
        status, _, koerper = roh_anfrage(self.port, "GET", "/api/ablage")
        self.assertEqual(status, 200, koerper)
        self.assertNotIn(probe_hex(self.ordner).encode(), koerper)
        self.assertNotIn(b'"probe"', koerper)

    def test_datei_ohne_nachweis_403(self):
        status, _, koerper = roh_anfrage(self.port, "GET", f"/api/ablage/{self.name}", {"X-Marke": MARKE})
        self.assertEqual(status, 403, koerper[:200])
        self.assertNotIn(b"ZEIT-Datei-eines-Handys", koerper)
        self.assertNotIn(MARKE.encode(), koerper)


# --- S2/E4: neue Sync-Passwörter mindestens 12 Zeichen, alte bleiben gültig --------------------------------------------------------

class PasswortMindestlaenge(unittest.TestCase):
    """passwort_setzen ist der einzige Weg zu einem neuen Sync-Passwort (Oberfläche, Web-App, Kopplung rufen ihn)."""

    def setUp(self):
        """Wegwerf-Ordner, schnelle Runden."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ordner = t.name
        runden = mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN)
        runden.start()
        self.addCleanup(runden.stop)

    def test_elf_zeichen_abgelehnt(self):
        for pw in ("a" * (MINDESTLAENGE - 1), "ä" * (MINDESTLAENGE - 1), PASSWORT_ALT):
            with self.subTest(laenge=len(pw), pw=pw):
                with self.assertRaises(sicherung.SicherungFehler) as e:
                    sicherung.passwort_setzen(self.ordner, pw)
                self.assertIn(str(MINDESTLAENGE), str(e.exception))
                self.assertNotIn(pw, str(e.exception))                              # das Passwort steht nie in einer Meldung
        self.assertFalse(sicherung.geraet_lesen(self.ordner)["schluessel"])

    def test_zwoelf_zeichen_angenommen(self):
        """Die Grenze zählt Zeichen, nicht Bytes: 12 Umlaute sind 24 Bytes und reichen genauso."""
        for pw in ("a" * MINDESTLAENGE, "ü" * MINDESTLAENGE):
            with self.subTest(pw=pw):
                sicherung.passwort_setzen(self.ordner, pw)
                self.assertTrue(sicherung.geraet_lesen(self.ordner)["schluessel"])

    def test_alte_datei_mit_kurzem_passwort_bleibt_lesbar(self):
        """Eine Sicherung aus der Zeit, als 8 Zeichen reichten, öffnet mit ihrem Passwort weiter."""
        salz = bytes(16)
        schluessel = sicherung.schluessel_ableiten(PASSWORT_ALT, salz, sicherung.RUNDEN_MIN)
        roh = sicherung.packen(b"Inhalt vom 31.12.2027", "sqlite", schluessel, salz, sicherung.RUNDEN_MIN)
        self.assertEqual(sicherung.auspacken(roh, passwort=PASSWORT_ALT)[1], b"Inhalt vom 31.12.2027")


# --- S5: Oberflächen-Freigabe 8794 ------------------------------------------------------------------------------------------------

class S5Oberflaeche(MitNetz):
    """Desktop im eigenen Netz, 8794 offen an HIER mit dem Geheimnis aus dem QR-Code."""

    def setUp(self):
        """Wie test_sicherheit_anschluesse.OberflaecheNurImEigenenNetz, dazu gestartet."""
        super().setUp()
        os.environ["HO_PLATTFORM"] = "desktop"
        gemerkt = mock.patch.dict(anschluesse._oberflaeche, {"dienst": None, "handler": None})
        gemerkt.start()
        self.addCleanup(gemerkt.stop)
        port, anschluesse.OBERFLAECHE_PORT = anschluesse.OBERFLAECHE_PORT, 0
        self.addCleanup(setattr, anschluesse, "OBERFLAECHE_PORT", port)
        self.addCleanup(anschluesse.oberflaeche_schalten, None, self.ordner, False)
        stand = ausdruecklich_einschalten(self, {"oberflaeche": True})
        self.assertIsNotNone(anschluesse._oberflaeche["dienst"])
        self.port = anschluesse._oberflaeche["dienst"].server_address[1]
        self.link = "/" + stand["oberflaeche"]["adresse"].split("/", 3)[3]          # „/?z=…“ aus dem Link des QR-Codes

    def einloesen(self) -> tuple:
        """Das Handy öffnet den Link aus dem QR-Code -> (Status, Set-Cookie)."""
        status, kopf, _ = roh_anfrage(self.port, "GET", self.link)
        return status, kopf.get("set-cookie", "")

    def cookie(self) -> str:
        """Einmal einlösen -> „Name=Wert“ des Geräte-Cookies."""
        status, keks = self.einloesen()
        self.assertEqual(status, 303)
        return keks.split(";")[0]

    def test_geheimnis_gilt_einmal(self):
        self.assertEqual(self.einloesen()[0], 303)
        self.assertEqual(self.einloesen()[0], 403)                               # mitgeschnitten und nachgespielt: kein Zugang

    def test_cookie_sieben_tage(self):
        status, keks = self.einloesen()
        self.assertEqual(status, 303)
        self.assertIn(f"Max-Age={COOKIE_DAUER_S}", keks)
        self.assertIn("HttpOnly", keks)

    def test_cookie_nicht_im_klartext_in_geraet_json(self):
        """Nur sein Hash steht in geraet.json: Wer die Datei liest, kann sich damit nicht anmelden."""
        wert = self.cookie().split("=", 1)[1]
        self.assertTrue(wert)
        self.assertNotIn(wert, json.dumps(sicherung.geraet_lesen(self.ordner)))

    def test_cookie_oeffnet_und_verlaengert_sich(self):
        """Mit dem Geräte-Cookie geht die Oberfläche auf; nach einem Tag ohne Nutzung verlängert die Antwort es wieder auf 7 Tage (gleitend,
        höchstens einmal am Tag neu gesetzt, damit nicht jede Anfrage geraet.json schreibt)."""
        keks = self.cookie()
        self.assertEqual(roh_anfrage(self.port, "GET", "/api/version", {"Cookie": keks})[0], 200)
        handys = sicherung.geraet_lesen(self.ordner)["oberflaeche_handys"]
        for handy in handys:
            handy["zuletzt"] -= anschluesse.HANDY_VERLAENGERN + 1                    # letzte Verlängerung liegt über einen Tag zurück
        sicherung.geraet_aendern(self.ordner, oberflaeche_handys=handys)
        status, kopf, _ = roh_anfrage(self.port, "GET", "/api/version", {"Cookie": keks})
        self.assertEqual(status, 200)
        self.assertIn(f"Max-Age={COOKIE_DAUER_S}", kopf.get("set-cookie", ""))

    def test_falsches_cookie_403(self):
        name = self.cookie().split("=", 1)[0]
        self.assertEqual(roh_anfrage(self.port, "GET", "/api/version", {"Cookie": f"{name}={'0' * 64}"})[0], 403)


# --- S7: GitHub nur privat und nur mit fein granuliertem Token -------------------------------------------------------------------

class S7GitHub(unittest.TestCase):
    """github_verbinden ist der Weg jeder Fassung zu einem GitHub-Repo; die Probe bei GitHub ist hier ersetzt (kein Netz)."""

    def probe(self, privat: bool = True, schreiben: bool = True):
        """Ersetzt GitHubZiel.pruefen durch eine feste Antwort und gibt den Ersatz zurück."""
        p = mock.patch.object(sicherung.GitHubZiel, "pruefen", return_value={"privat": privat, "schreiben": schreiben})
        ersatz = p.start()
        self.addCleanup(p.stop)
        return ersatz

    def test_klassisches_token_abgelehnt_ohne_probe(self):
        ersatz = self.probe()
        with self.assertRaises(Fehler) as e:
            github_verbinden({"repo": REPO, "token": GITHUB_KLASSISCH})
        self.assertNotIn(GITHUB_KLASSISCH, str(e.exception))
        self.assertIn("github_pat_", str(e.exception))                            # die Meldung sagt, welches Token geht
        ersatz.assert_not_called()                                                # das Token geht gar nicht erst zu GitHub

    def test_klassisches_token_mit_leerzeichen_auch_abgelehnt(self):
        self.probe()
        with self.assertRaises(Fehler):
            github_verbinden({"repo": REPO, "token": "  " + GITHUB_KLASSISCH + "\n"})

    def test_oeffentliches_repo_abgelehnt(self):
        self.probe(privat=False)
        with self.assertRaises(Fehler) as e:
            github_verbinden({"repo": REPO, "token": GITHUB_PAT})
        self.assertNotIn(GITHUB_PAT, str(e.exception))
        self.assertIn("privat", str(e.exception))

    def test_privat_mit_fein_granuliertem_token_geht(self):
        self.probe()
        felder = github_verbinden({"repo": REPO, "token": GITHUB_PAT})
        self.assertEqual((felder["github_repo"], felder["github_token"], felder["github_privat"]), (REPO, GITHUB_PAT, True))

    def test_trennen_geht_weiter(self):
        self.assertEqual(github_verbinden(None)["github_token"], "")


# --- S10: /mobil/ am Server mit CSP als HTTP-Kopf ----------------------------------------------------------------------------------

class S10MobilCsp(unittest.TestCase):
    """Server-Fassung liefert die Web-App ohne Server unter /mobil/ aus."""

    def setUp(self):
        """Server mit einer Web-App aus einer Zeile in einem Wegwerf-Ordner."""
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        umgebung = mock.patch.dict(os.environ, HO_PLATTFORM="server")
        umgebung.start()
        self.addCleanup(umgebung.stop)
        webapp = os.path.join(t.name, "webapp")
        os.makedirs(webapp)
        with open(os.path.join(webapp, "index.html"), "w", encoding="utf-8") as f:
            f.write("<!doctype html><title>Web-App</title>")
        p = mock.patch.object(server, "WEBAPP", webapp)
        p.start()
        self.addCleanup(p.stop)
        self.httpd, _ = server.erstellen(os.path.join(t.name, "server"), 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def csp(self, pfad: str) -> str:
        """Content-Security-Policy-Kopf der Antwort auf pfad ('' ohne)."""
        status, kopf, _ = roh_anfrage(self.httpd.server_address[1], "GET", pfad)
        self.assertEqual(status, 200, pfad)
        return kopf.get("content-security-policy", "")

    def test_mobil_traegt_csp_kopf(self):
        for pfad in ("/mobil/", "/mobil/index.html"):
            with self.subTest(pfad=pfad):
                csp = self.csp(pfad)
                self.assertIn("connect-src 'self'", csp)
                self.assertNotIn("api.github.com", csp)

    def test_server_app_behaelt_ihre_csp(self):
        self.assertIn("default-src", self.csp("/"))


# --- S14: internes Token für die internen Anschlüsse des Anmeldedienstes ------------------------------------------------------------

class S14InternesToken(KleinBasis):
    """Annahme: ANMELDEDIENST_INTERN_TOKEN wird wie die anderen ANMELDEDIENST_-Werte aus der Umgebung gelesen; der Test setzt es über Bau, Start und Anfragen."""

    def intern_get(self, kopf: dict = None) -> int:
        """GET /api/heute am internen Anschluss -> Status."""
        return roh_anfrage(self.intern, "GET", "/api/heute", kopf)[0]

    def starten_mit(self, token):
        """Anna mit internem Anschluss; token None: Variable nicht gesetzt."""
        self.intern = frei()
        werte = {} if token is None else {"ANMELDEDIENST_INTERN_TOKEN": token}
        umgebung = mock.patch.dict(os.environ, werte)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        if token is None:
            os.environ.pop("ANMELDEDIENST_INTERN_TOKEN", None)
        # dienst() liest die Umgebung und reicht sie dem Konstruktor (wie INTERN_HOST); er blockiert, darum hier beides
        parameter = next((n for n in inspect.signature(anmeldedienst.Anmeldedienst).parameters if "token" in n), None)
        self.starten(("anna", {"intern": self.intern}), **({parameter: token} if parameter and token is not None else {}))

    def test_ohne_kopf_401(self):
        self.starten_mit(INTERN_TOKEN)
        self.assertEqual(self.intern_get(), 401)

    def test_falsches_token_401(self):
        self.starten_mit(INTERN_TOKEN)
        for wert in ("Bearer falsch", "Bearer " + INTERN_TOKEN[:-1], INTERN_TOKEN, "Basic " + INTERN_TOKEN):
            with self.subTest(wert=wert):
                self.assertEqual(self.intern_get({"Authorization": wert}), 401)

    def test_richtiges_token_200(self):
        self.starten_mit(INTERN_TOKEN)
        self.assertEqual(self.intern_get({"Authorization": "Bearer " + INTERN_TOKEN}), 200)

    def test_ohne_variable_trotzdem_401(self):
        """D1 (14.12.2026): Ohne gesetztes Token erzeugt der Anmeldedienst selbst eines; ohne Kopf bleibt der Anschluss zu."""
        self.starten_mit(None)
        self.assertEqual(self.intern_get(), 401)


# --- S16: Sperren überleben einen Neustart, Wanduhr ---------------------------------------------------------------------------------

class S16SperrenDauerhaft(KleinBasis):
    """Fehlanmeldungen über die echte Route; ein neues Anmeldedienst-Objekt auf demselben Ordner ist der Neustart des Containers."""

    def anmelden_status(self, pw: str = None) -> int:
        """POST /anmelden für anna -> Status."""
        daten = {"kennung": self.ids["anna"], "passwort": pw or passwort("anna")}
        return anfrage_an(self.port, "POST", "/anmelden", daten, GLEICH)[0]

    def gesperrt_starten(self):
        """Anna anlegen, Dienst starten, so oft falsch anmelden, bis die Person gesperrt ist."""
        self.anmeldedienst_starten("anna")
        for _ in range(SPERR_HOECHSTENS):
            if self.anmelden_status("falsch-falsch-123") == 429:
                break
        self.assertEqual(self.anmelden_status(), 429)

    def neu_starten(self):
        """Wie ein Neustart des Containers: alter Dienst weg, neuer auf demselben Ordner."""
        self.pf.beenden()
        self.anmeldedienst_starten()

    def test_sperre_bleibt_nach_neustart(self):
        self.gesperrt_starten()
        self.neu_starten()
        self.assertEqual(self.anmelden_status(), 429)

    def test_sperre_endet_nach_wanduhr_auch_ueber_neustart(self):
        """Läuft die Sperre nach der Wanduhr ab, während der Dienst steht, ist die Person danach frei (keine ewige Sperre aus der Datei)."""
        self.gesperrt_starten()
        jetzt = time.time()
        with mock.patch("time.time", return_value=jetzt + NACH_DER_SPERRE_S):
            self.neu_starten()
            self.assertEqual(self.anmelden_status(), 200)


# --- Rest c aus T5 (S13): Prüfsummen der Android-Abhängigkeiten -------------------------------------------------------------------

class RestCGradlePruefsummen(unittest.TestCase):
    """Ohne Überspringen (der T5-Gegentest überspringt, solange die Datei fehlt): Der Bau prüft jede Abhängigkeit per sha256."""

    def test_verification_metadata_mit_sha256(self):
        pfad = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobil", "android", "gradle", "verification-metadata.xml")
        self.assertTrue(os.path.isfile(pfad), "mobil/android/gradle/verification-metadata.xml fehlt")
        with open(pfad, encoding="utf-8") as f:
            inhalt = f.read()
        self.assertIn("<verify-metadata>true</verify-metadata>", inhalt)
        self.assertIn("<sha256 ", inhalt)


# --- Rest a aus T5: codes_nachtragen meldet auch abgelaufene Fristen ------------------------------------------------------------------

class RestACodesNachtragen(unittest.TestCase):
    """Grenzfall zur Frist: genau jetzt abgelaufen zählt als abgelaufen, ein gültiges Konto daneben bleibt still."""

    def test_frist_genau_jetzt_meldet_nur_dieses_konto(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        pfad = os.path.join(t.name, anmeldedienst.PERSONEN_DATEI)
        gueltig = anmeldedienst.person_anlegen(pfad, "anna", os.path.join(t.name, "anna"), None, einmal_hash=anmeldedienst.einmal_code()[1])
        ab = anmeldedienst.person_anlegen(pfad, "ben", os.path.join(t.name, "ben"), None, einmal_hash=anmeldedienst.einmal_code()[1])
        jetzt = 1830294000                                                       # 31.12.2027, 23:00 UTC: Jahreswechsel in Deutschland
        anmeldedienst._aendern(pfad, ab["kennung"], lambda q, _p: q.update(einmal_bis=jetzt))
        anmeldedienst._aendern(pfad, gueltig["kennung"], lambda q, _p: q.update(einmal_bis=jetzt + 1))
        with mock.patch("time.time", return_value=jetzt):
            meldungen = anmeldedienst.codes_nachtragen(pfad)
        self.assertEqual(len(meldungen), 1, meldungen)
        self.assertIn(f"einmal-code {ab['kennung']}", meldungen[0])


if __name__ == "__main__":
    unittest.main()
