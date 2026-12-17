# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""S2 (Entscheidung des Entwicklers 09.12.2026): Die Ablage (Server und Anschluss 8793) gibt Sync-Dateien nur mit Lese-Nachweis heraus.
Die Liste nennt Salz, Runden und eine frische Zufallszahl, aber keine Probe (die erlaubte Raten des Passworts ohne Nachweis); GET einer Datei
verlangt HMAC über Zufallszahl und Namen. Dazu: neue Sync-Passwörter mindestens 12 Zeichen. Nur Wegwerf-Ordner und 127.0.0.1."""
import base64
import json
import os
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

import server
from daten import sicherung
from daten import sync
from routen import ziele
from tests import testhilfen
from tests.vorlage import SERVER_TAKT
from tests.speicherziel import TestZiel
import email.message
from unittest import mock

PASSWORT = "pruef-passwort-1"


class MitServer(unittest.TestCase):
    """Server mit Passwort und eigener Sync-Datei in einem Wegwerf-Ordner, schnelle Schlüsselrunden."""

    def setUp(self):
        """Startet den Server, setzt sein Passwort und legt seine eigene Sync-Datei ab."""
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.t.cleanup)
        alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_SICHERUNG_ZIEL")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in alt.items()])
        os.environ.pop("HO_SICHERUNG_ZIEL", None)
        os.environ["HO_PLATTFORM"] = "server"
        runden, sicherung.RUNDEN = sicherung.RUNDEN, sicherung.RUNDEN_MIN
        self.addCleanup(setattr, sicherung, "RUNDEN", runden)
        ziele._lese_fehler.clear()                                            # der Server ohne Anmeldedienst zählt falsche Nachweise je Adresse (127.0.0.1)
        self.addCleanup(ziele._lese_fehler.clear)
        self.daten = os.path.join(self.t.name, "server")
        self.httpd, self.db = server.erstellen(self.daten, 0)
        self.adresse = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        sicherung.passwort_setzen(self.daten, PASSWORT)
        self.assertTrue(sync.synchronisieren(self.db, self.daten, server.ablage_des_servers(self.daten))["ok"])
        self.name = sicherung.sync_name(sicherung.geraet_lesen(self.daten)["geraet"])

    def holen(self, pfad):
        """GET an den Server; -> (Status, Körper), auch bei HTTP-Fehlern."""
        try:
            with urllib.request.urlopen(self.adresse + pfad, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def liste(self):
        """Die Liste der Ablage als dict."""
        status, roh = self.holen("/api/ablage")
        self.assertEqual(status, 200)
        return json.loads(roh)

    def nachweis(self, zufall, name, schluessel=None):
        """Der Lese-Nachweis mit dem Schlüssel des Servers (oder einem anderen)."""
        g = sicherung.geraet_lesen(self.daten)
        return sicherung.lese_nachweis(bytes.fromhex(schluessel or g["schluessel"]), bytes.fromhex(g["salz"]), zufall, name)

    def datei_holen(self, name, zufall="", nachweis=""):
        """GET einer Datei der Ablage mit Zufallszahl und Nachweis in der Adresse (leer: ohne)."""
        abfrage = urllib.parse.urlencode({k: v for k, v in (("zufall", zufall), ("nachweis", nachweis)) if v})
        return self.holen(f"/api/ablage/{name}" + (f"?{abfrage}" if abfrage else ""))


class ListeOhneProbe(MitServer):
    """Die Liste verrät nichts, womit sich das Passwort ohne Nachweis raten ließe."""

    def test_liste_nennt_salz_runden_zufall_aber_keine_probe(self):
        ankuendigung = self.liste()["nachweis"]
        g = sicherung.geraet_lesen(self.daten)
        self.assertEqual((ankuendigung["salz"], ankuendigung["runden"]), (g["salz"], g["runden"]))
        self.assertNotIn("probe", ankuendigung)
        self.assertRegex(ankuendigung["zufall"], sicherung.ZUFALL.pattern)

    def test_jede_liste_hat_eine_neue_zufallszahl(self):
        self.assertNotEqual(self.liste()["nachweis"]["zufall"], self.liste()["nachweis"]["zufall"])


class LesenNurMitNachweis(MitServer):
    """GET /api/ablage/<Datei> nur mit gültigem Lese-Nachweis; sonst 403 mit Kennung, die Datei bleibt unverraten."""

    def test_ohne_nachweis_403_mit_klarer_meldung_fuer_aeltere_fassungen(self):
        status, roh = self.datei_holen(self.name)
        self.assertEqual(status, 403)
        antwort = json.loads(roh)
        self.assertEqual(antwort["kennung"], sicherung.NACHWEIS_KENNUNG)
        self.assertEqual(antwort["fehler"], sicherung.ABLAGE_LESEN_ALT)
        self.assertIn("aktualisieren", sicherung.ABLAGE_LESEN_ALT)

    def test_mit_richtigem_nachweis_200(self):
        zufall = self.liste()["nachweis"]["zufall"]
        status, roh = self.datei_holen(self.name, zufall, self.nachweis(zufall, self.name))
        self.assertEqual(status, 200)
        self.assertEqual(sicherung.kopf_lesen(roh)["salz"].hex(), sicherung.geraet_lesen(self.daten)["salz"])

    def test_falscher_schluessel_403(self):
        zufall = self.liste()["nachweis"]["zufall"]
        self.assertEqual(self.datei_holen(self.name, zufall, self.nachweis(zufall, self.name, "00" * 64))[0], 403)

    def test_nachweis_fuer_anderen_namen_403(self):
        zufall, anderer = self.liste()["nachweis"]["zufall"], "abgleich-00000000000000aa.zsich"
        self.assertEqual(self.datei_holen(self.name, zufall, self.nachweis(zufall, anderer))[0], 403)

    def test_abgelaufene_zufallszahl_403(self):
        zufall = ziele.zufall_neu(time.time() - ziele.ZUFALL_FRIST - 1)
        self.assertEqual(self.datei_holen(self.name, zufall, self.nachweis(zufall, self.name))[0], 403)

    def test_erfundene_zufallszahl_403(self):
        echt = self.liste()["nachweis"]["zufall"]
        erfunden = echt[:-1] + ("0" if echt[-1] != "0" else "1")
        self.assertEqual(self.datei_holen(self.name, erfunden, self.nachweis(erfunden, self.name))[0], 403)

    def test_unbekannte_datei_mit_nachweis_404(self):
        zufall, anderer = self.liste()["nachweis"]["zufall"], "abgleich-00000000000000aa.zsich"
        self.assertEqual(self.datei_holen(anderer, zufall, self.nachweis(zufall, anderer))[0], 404)


class FehlversucheGebremst(MitServer):
    """Falsche Lese-Nachweise auf der Freigabe (8793, ohne Anmeldung) zählen je Absender; danach 429, sonst ließe sich das Passwort ungebremst
    online raten. Ohne Absender (Server hinter dem Anmeldedienst: alle kämen vom Proxy) zählt nichts."""

    def pruefen(self, nachweis, absender="192.0.2.5"):
        """lesen_pruefen mit frischer Zufallszahl -> HTTP-Status (200 bei Erfolg)."""
        zufall = ziele.zufall_neu()
        try:
            ziele.lesen_pruefen(self.daten, self.name, zufall, nachweis or self.nachweis(zufall, self.name), absender)
            return 200
        except ziele.Fehler as e:
            return e.status

    def test_nach_zu_vielen_falschen_429_auch_mit_richtigem(self):
        for _ in range(ziele.LESE_VERSUCHE):
            self.assertEqual(self.pruefen("00" * 32), 403)
        self.assertEqual(self.pruefen("00" * 32), 429)
        self.assertEqual(self.pruefen(""), 429)
        self.assertEqual(self.pruefen("", absender="192.0.2.6"), 200)         # ein anderes Gerät liest weiter

    def test_sperre_endet_nach_dem_fenster(self):
        for _ in range(ziele.LESE_VERSUCHE):
            self.pruefen("00" * 32)
        spaeter = time.time() + ziele.LESE_FENSTER + 1
        with unittest.mock.patch.object(ziele.time, "time", return_value=spaeter):
            self.assertEqual(ziele._lese_gesperrt("192.0.2.5"), False)

    def test_ohne_absender_zaehlt_nichts(self):
        for _ in range(ziele.LESE_VERSUCHE + 1):
            self.assertEqual(self.pruefen("00" * 32, absender=""), 403)
        self.assertEqual(self.pruefen("", absender=""), 200)

    def test_sperre_traegt_kennung(self):
        for _ in range(ziele.LESE_VERSUCHE):
            self.pruefen("00" * 32)
        with self.assertRaises(ziele.Fehler) as fall:
            ziele.lesen_pruefen(self.daten, self.name, ziele.zufall_neu(), "", "192.0.2.5")
        self.assertEqual((fall.exception.status, fall.exception.kennung, str(fall.exception)), (429, sicherung.LESE_SPERRE_KENNUNG, sicherung.LESE_GESPERRT))

    def test_geraet_meldet_sperre_als_passwortfrage_nicht_als_anmeldung(self):
        """Auf 8793 gibt es keine Anmeldung: Die 429 der Lese-Sperre (mit Kennung) wird zum NachweisFehler mit LESE_GESPERRT. Eine 429 des
        Anmeldedienstes (ohne diese Kennung) bleibt AnmeldeFehler „gesperrt“."""
        import io
        ziel = sicherung.NetzZiel(self.adresse)
        for kennung, art in ((sicherung.LESE_SPERRE_KENNUNG, sicherung.NachweisFehler), ("", sicherung.AnmeldeFehler)):
            fehler = urllib.error.HTTPError(self.adresse, 429, "x", {}, io.BytesIO(json.dumps({"fehler": "egal", "kennung": kennung}).encode()))
            with self.subTest(kennung=kennung), unittest.mock.patch("daten.sicherung._oeffnen", side_effect=fehler), self.assertRaises(art) as fall:
                ziel._anfrage(self.adresse + "/api/ablage")
            if art is sicherung.NachweisFehler:
                self.assertEqual(str(fall.exception), sicherung.LESE_GESPERRT)
    def falsch_lesen(self, mal: int) -> int:
        """mal falsche Lese-Nachweise über HTTP an den Server -> Status der letzten Antwort."""
        for _ in range(mal):
            zufall = self.liste()["nachweis"]["zufall"]
            status, _ = self.datei_holen(self.name, zufall, "00" * 32)
        return status

    def test_server_ohne_anmeldedienst_zaehlt_die_adresse(self):
        """Ein Server ohne Anmeldedienst (etwa im Heimnetz über IP und Port) bremst Raten wie 8793: je Adresse des Absenders."""
        self.assertEqual(self.falsch_lesen(ziele.LESE_VERSUCHE), 403)
        self.assertEqual(self.falsch_lesen(1), 429)

    def test_hinter_dem_anmeldedienst_zaehlt_nichts(self):
        """Hinter dem Anmeldedienst kämen alle Anfragen vom Proxy: Ein Fremder sperrte sonst alle aus; dort bremst die Anmeldung."""
        with unittest.mock.patch.dict(os.environ, {"HO_ANMELDEDIENST": "1"}):
            self.assertEqual(self.falsch_lesen(ziele.LESE_VERSUCHE + 1), 403)


class SchreibenGebremst(MitServer):
    """Falsche Schreib-Nachweise (PUT /api/ablage/<datei>) zählen in denselben Zähler wie falsche Lese-Nachweise: Sonst wäre PUT das ungebremste
    Online-Orakel zum Raten des Passworts (auf 8793 und am Server ohne Anmeldedienst)."""

    FREMD = "abgleich-" + "ab" * 8 + sicherung.ENDUNG

    def falsch_schreiben(self, mal: int, nachweis: str = "00" * 32) -> int:
        """mal PUT mit falschem Nachweis -> Status der letzten Antwort."""
        roh = server.ablage_des_servers(self.daten).lesen(self.name)
        koerper = json.dumps({"daten": base64.b64encode(roh).decode(), "nachweis": nachweis}).encode()
        for _ in range(mal):
            a = urllib.request.Request(self.adresse + "/api/ablage/" + self.FREMD, data=koerper, method="PUT", headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(a, timeout=10) as r:
                    status = r.status
            except urllib.error.HTTPError as e:
                with e:
                    status = e.code
        return status

    def test_falsche_schreib_nachweise_sperren_lesen_und_schreiben(self):
        sync._EINGANG.clear()
        self.addCleanup(sync._EINGANG.clear)
        self.assertEqual(self.falsch_schreiben(ziele.LESE_VERSUCHE), 403)
        self.assertFalse(sync._EINGANG)                              # abgewiesen: weckt die Automatik des Servers nicht (Uhr-Sync 16.12.2026)
        self.assertEqual(self.falsch_schreiben(1), 429)
        zufall = self.liste()["nachweis"]["zufall"]
        self.assertEqual(self.datei_holen(self.name, zufall, self.nachweis(zufall, self.name))[0], 429)

    def test_ohne_nachweis_zaehlt_nicht(self):
        """Ein Gerät ohne Passwort sendet keinen Nachweis: kein Rateversuch."""
        self.assertEqual(self.falsch_schreiben(ziele.LESE_VERSUCHE + 1, ""), 403)

    def test_hinter_dem_anmeldedienst_zaehlt_nichts(self):
        with unittest.mock.patch.dict(os.environ, {"HO_ANMELDEDIENST": "1"}):
            self.assertEqual(self.falsch_schreiben(ziele.LESE_VERSUCHE + 1), 403)


class WebAppOhneSchluessel(MitServer):
    """Die Web-App ohne Passwort und ohne gemerkten Schlüssel sendet die Zufallszahl trotzdem mit: Dann meldet der Server „Passwort eingeben“
    (ABLAGE_NACHWEIS) statt „App aktualisieren“ (ABLAGE_LESEN_ALT)."""

    def test_zufall_ohne_nachweis_meldet_passwort(self):
        status, roh = self.datei_holen(self.name, self.liste()["nachweis"]["zufall"])
        self.assertEqual((status, json.loads(roh)["fehler"]), (403, sicherung.ABLAGE_NACHWEIS))

    def test_grundlage_sendet_zufall_immer(self):
        with open(os.path.join(os.path.dirname(server.__file__), "web", "grundlage.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("+ (zufall ? `?zufall=${encodeURIComponent(zufall)}` + (nachweis ?", js)    # ablageDatei: Zufallszahl auch ohne Nachweis


class GeraeteLesenWeiter(MitServer):
    """Geräte mit dem Passwort oder gemerktem Schlüssel gleichen weiter ab; ohne Passwort kommt die bekannte Passwortfrage."""

    def test_zwei_geraete_gleichen_mit_lese_nachweis_ab(self):
        (a, oa), (b, ob) = (testhilfen.geraet_anlegen(self.t.name, n, PASSWORT, "zeiterfassung.db") for n in ("a", "b"))
        a.tag_setzen(date(2028, 2, 29), 480, 0, "", "Schalttag")
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        self.assertTrue(sync.synchronisieren(b, ob, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        self.assertEqual([(t.datum, t.ho) for t in b.tage(2028)], [(date(2028, 2, 29), 480)])
        r = sync.synchronisieren(b, ob, sicherung.NetzZiel(self.adresse))                     # später ohne Passwort: Schlüssel des Servers gemerkt
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["gesperrt"], 0)

    def test_ohne_passwort_passwortfrage_statt_nicht_erreichbar(self):
        a, oa = testhilfen.geraet_anlegen(self.t.name, "a", PASSWORT, "zeiterfassung.db")
        r = sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse))
        self.assertEqual((r["ok"], r["fehler"]), (False, sicherung.ABLAGE_NACHWEIS))
        self.assertGreaterEqual(r["gesperrt"], 1)

    def test_schluessel_gemerkt_auch_ohne_datei_des_servers(self):
        """Liegt keine Datei des Servers in der Ablage (ihre Probe bestätigte sonst das Passwort), merkt das Gerät den Schlüssel, sobald die Ablage
        einen Nachweis angenommen hat; der nächste Lauf ohne Passwort geht."""
        os.remove(os.path.join(self.daten, "abgleich", self.name))
        a, oa = testhilfen.geraet_anlegen(self.t.name, "a", PASSWORT, "zeiterfassung.db")
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        self.assertIn(sicherung.geraet_lesen(self.daten)["salz"], sicherung.geraet_lesen(oa)["fremde"])
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse))["ok"])

    def test_falsches_passwort_wird_nicht_gemerkt(self):
        a, oa = testhilfen.geraet_anlegen(self.t.name, "a", PASSWORT, "zeiterfassung.db")
        self.assertFalse(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), "ganz-falsches-wort")["ok"])
        self.assertEqual(sicherung.geraet_lesen(oa)["fremde"], {})
        self.assertTrue(sync.synchronisieren(a, oa, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])   # danach geht das richtige

    def test_falscher_schluessel_bricht_das_lesen_ab(self):
        """Nach der ersten Abweisung mit falschem Schlüssel liest der Lauf keine weitere Datei: Auf 8793 zählte sonst jede gegen LESE_VERSUCHE
        und sperrte das Gerät auch für den nächsten Versuch mit dem richtigen Passwort aus. Die übrigen Dateien zählen als gesperrt."""
        for n in ("a", "b"):
            g, o = testhilfen.geraet_anlegen(self.t.name, n, PASSWORT, "zeiterfassung.db")
            self.assertTrue(sync.synchronisieren(g, o, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])
        c, oc = testhilfen.geraet_anlegen(self.t.name, "c", PASSWORT, "zeiterfassung.db")
        gelesen, lesen = [], sicherung.NetzZiel.lesen
        with unittest.mock.patch.object(sicherung.NetzZiel, "lesen", lambda z, name: gelesen.append(name) or lesen(z, name)):
            r = sync.synchronisieren(c, oc, sicherung.NetzZiel(self.adresse), "ganz-falsches-wort")
        self.assertEqual((r["ok"], len(gelesen), r["gesperrt"]), (False, 1, 3))
        self.assertTrue(sync.synchronisieren(c, oc, sicherung.NetzZiel(self.adresse), PASSWORT)["ok"])

class NeuesGeraetAlteAblage(unittest.TestCase):
    """Eine ältere Ablage nennt keine Zufallszahl (aber eine Probe): Dann liest das Gerät wie bisher ohne Nachweis."""

    def test_ohne_zufall_keine_abfrage_in_der_adresse(self):
        ziel = sicherung.NetzZiel("http://127.0.0.1:9")
        alt = {"dateien": [], "nachweis": {"salz": "00" * 16, "runden": sicherung.RUNDEN_MIN, "probe": "00" * 8}}
        gerufen = []
        with unittest.mock.patch.object(sicherung.NetzZiel, "_anfrage", lambda z, adresse, *a, **k: gerufen.append(adresse) or json.dumps(alt).encode()):
            ziel.sync_namen()
            ziel.schreib_schluessel = b"\x01" * 64
            ziel.lesen("abgleich-00000000000000aa.zsich")
        self.assertEqual(gerufen[-1], "http://127.0.0.1:9/api/ablage/abgleich-00000000000000aa.zsich")
        self.assertIsNotNone(ziel.ankuendigung)                                   # Schreib-Nachweis wie bisher möglich

    def test_mit_zufall_nachweis_in_der_adresse(self):
        ziel = sicherung.NetzZiel("http://127.0.0.1:9")
        zufall = ziele.zufall_neu()
        neu = {"dateien": [], "nachweis": {"salz": "00" * 16, "runden": sicherung.RUNDEN_MIN, "zufall": zufall}}
        gerufen = []
        with unittest.mock.patch.object(sicherung.NetzZiel, "_anfrage", lambda z, adresse, *a, **k: gerufen.append(adresse) or json.dumps(neu).encode()):
            ziel.sync_namen()
            ziel.schreib_schluessel = b"\x01" * 64
            ziel.lesen("abgleich-00000000000000aa.zsich")
        erwartet = sicherung.lese_nachweis(b"\x01" * 64, b"\x00" * 16, zufall, "abgleich-00000000000000aa.zsich")
        abfrage = urllib.parse.parse_qs(urllib.parse.urlsplit(gerufen[-1]).query)
        self.assertEqual(abfrage, {"zufall": [zufall], "nachweis": [erwartet]})


class SyncPasswortZwoelfZeichen(unittest.TestCase):
    """Neue Sync-Passwörter brauchen mindestens 12 Zeichen; ein schon gesetztes kürzeres bleibt gültig."""

    def test_elf_zeichen_abgelehnt_zwoelf_angenommen(self):
        with tempfile.TemporaryDirectory() as ordner:
            with self.assertRaises(sicherung.SicherungFehler) as f:
                sicherung.passwort_setzen(ordner, "a" * 11)
            self.assertIn("12", str(f.exception))
            sicherung.passwort_setzen(ordner, "a" * 12)
            self.assertTrue(sicherung.geraet_lesen(ordner)["schluessel"])

    def test_oberflaeche_prueft_dieselbe_laenge(self):
        """Die Oberfläche prüft vor dem Senden mit derselben Zahl wie Python und nennt nirgends mehr 8 Zeichen beim Sync-Passwort."""
        import re
        web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")
        with open(os.path.join(web, "grundlage.js"), encoding="utf-8") as f:
            self.assertEqual(int(re.search(r"const SYNC_PASSWORT_MIN = (\d+);", f.read())[1]), sicherung.SYNC_PASSWORT_MIN)
        for datei in ("darstellung.js", os.path.join("seiten", "sync.js"), os.path.join("seiten", "sicherung.js")):
            with open(os.path.join(web, datei), encoding="utf-8") as f:
                self.assertNotIn("mindestens 8 Zeichen", f.read(), datei)

    def test_hilfe_sagt_ehrlich_wo_ein_kurzes_passwort_gilt(self):
        """Ein älteres, kürzeres Passwort nimmt die App nur an, wenn es zu vorhandenen Sync-Dateien passt (Entscheidung der Leitung 10.12.2026)."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            hilfe = f.read()
        self.assertIn("<li>Ein neues Passwort braucht mindestens {sync_passwort_min} Zeichen.</li>"
                      "<li>Ein älteres, kürzeres nimmt die App an, wenn es zu den vorhandenen Sync-Dateien passt.</li>", hilfe)
        self.assertNotIn("nur per Code dazu", hilfe)

    def test_altes_kurzes_passwort_oeffnet_weiter(self):
        with tempfile.TemporaryDirectory() as ordner:
            salz = os.urandom(16)
            alt = sicherung.schluessel_ableiten("pw-12345", salz, sicherung.RUNDEN_MIN)        # vor dem 10.12.2026 gesetzt: 8 Zeichen
            sicherung.geraet_aendern(ordner, salz=salz.hex(), schluessel=alt.hex(), runden=sicherung.RUNDEN_MIN)
            gepackt = sicherung.packen(b"inhalt", "abgleich", alt, salz, sicherung.RUNDEN_MIN, "00000000000000aa", "2026-12-10T08:00:00")
            self.assertEqual(sicherung.auspacken(gepackt, passwort="pw-12345")[1], b"inhalt")



KURZ = "alt-1234"                                              # 8 Zeichen: vor dem 10.12.2026 erlaubt


def sync_datei(passwort: str, geraet: str = "00000000000000aa") -> bytes:
    """Eine Sync-Datei eines anderen Geräts, verschlüsselt mit diesem Passwort (eigenes Salz)."""
    salz = os.urandom(16)
    k = sicherung.schluessel_ableiten(passwort, salz, sicherung.RUNDEN_MIN)
    return sicherung.packen(b"inhalt", "abgleich", k, salz, sicherung.RUNDEN_MIN, geraet, "2026-12-10T08:00:00")


class AblageMitAnkuendigung(TestZiel):
    """Wie die Ablage seit 10.12.2026: gibt eine Datei nur heraus, wenn das Gerät den Schlüssel zur Ankündigung kennt (sonst NachweisFehler)."""

    def __init__(self, passwort: str):
        """Ablage mit eigenem Salz aus diesem Passwort und einer Sync-Datei, die damit verschlüsselt ist."""
        super().__init__("server")
        salz = os.urandom(16)
        self.ankuendigung = {"salz": salz, "runden": sicherung.RUNDEN_MIN, "probe": None, "zufall": "1-" + "0" * 16 + "-" + "0" * 32}
        self.richtig, self.schreib_schluessel = sicherung.schluessel_ableiten(passwort, salz, sicherung.RUNDEN_MIN), None
        self.dateien["abgleich-00000000000000aa.zsich"] = sync_datei(passwort)

    def lesen(self, name: str) -> bytes:
        """Die Datei nur mit dem richtigen Schlüssel der Ablage."""
        if self.schreib_schluessel != self.richtig:
            raise sicherung.NachweisFehler(sicherung.ABLAGE_NACHWEIS)
        return super().lesen(name)


class KurzesPasswortNurMitBeweis(unittest.TestCase):
    """Ein Sync-Passwort mit 8 bis 11 Zeichen nimmt passwort_setzen nur an, wenn es eine vorhandene Sync-Datei am Speicherort öffnet
    (Beweis, dass es das bestehende ist); sonst gelten 12. Unter 8 nie (Entscheidung der Leitung 10.12.2026)."""

    def setUp(self):
        """Wegwerf-Ordner für die Gerätedatei."""
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.ordner = d.name

    def ziel(self, *dateien) -> TestZiel:
        """Speicherort mit diesen Sync-Dateien."""
        z = TestZiel()
        for i, roh in enumerate(dateien):
            z.dateien[f"abgleich-{i:016x}.zsich"] = roh
        return z

    def gesetzt(self) -> bool:
        """Hat das Gerät jetzt einen Schlüssel?"""
        return bool(sicherung.geraet_lesen(self.ordner)["schluessel"])

    def test_passt_zu_vorhandener_datei_angenommen(self):
        sicherung.passwort_setzen(self.ordner, KURZ, ziele=[self.ziel(sync_datei(KURZ))])
        self.assertTrue(self.gesetzt())

    def test_passt_nicht_abgewiesen(self):
        with self.assertRaises(sicherung.SicherungFehler) as f:
            sicherung.passwort_setzen(self.ordner, KURZ, ziele=[self.ziel(sync_datei("ganz-anderes-passwort"))])
        self.assertIn("12", str(f.exception))
        self.assertFalse(self.gesetzt())

    def test_ohne_datei_oder_ziel_abgewiesen(self):
        weg = self.ziel(sync_datei(KURZ))
        weg.stoerung = "weg"
        for ziele_ in ([], [self.ziel()], [weg]):
            with self.assertRaises(sicherung.SicherungFehler, msg=ziele_):
                sicherung.passwort_setzen(self.ordner, KURZ, ziele=ziele_)
        self.assertFalse(self.gesetzt())

    def test_unter_acht_nie(self):
        with self.assertRaises(sicherung.SicherungFehler):
            sicherung.passwort_setzen(self.ordner, "kurz-12", ziele=[self.ziel(sync_datei("kurz-12"))])

    def test_eigener_schluessel_zaehlt_nicht_als_beweis(self):
        """Falle: Die Datei trägt das Salz des eigenen Schlüssels. Der Beweis muss aus dem eingegebenen Passwort kommen, nicht aus dem gemerkten."""
        sicherung.passwort_setzen(self.ordner, "langes-altes-passwort")
        g = sicherung.geraet_lesen(self.ordner)
        k, salz = bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"])
        eigene = sicherung.packen(b"x", "abgleich", k, salz, g["runden"], g["geraet"], "2026-12-10T08:00:00")
        sicherung.fremden_schluessel_merken(self.ordner, salz.hex(), k.hex())
        with self.assertRaises(sicherung.SicherungFehler):
            sicherung.passwort_setzen(self.ordner, "falsch-1", ziele=[self.ziel(eigene)])

    def test_ablage_mit_ankuendigung(self):
        """Am eigenen Server bzw. 8793 liest das Gerät die Datei mit einem Lese-Nachweis aus dem eingegebenen Passwort."""
        runden = unittest.mock.patch.object(sicherung, "RUNDEN", sicherung.RUNDEN_MIN)   # die Attrappe kündigt schnelle Runden an; weniger als RUNDEN nähme das Gerät nicht an
        runden.start()
        self.addCleanup(runden.stop)
        sicherung.passwort_setzen(self.ordner, KURZ, ziele=[AblageMitAnkuendigung(KURZ)])
        self.assertTrue(self.gesetzt())
        with self.assertRaises(sicherung.SicherungFehler):
            sicherung.passwort_setzen(tempfile.mkdtemp(dir=self.ordner), "falsch-12", ziele=[AblageMitAnkuendigung(KURZ)])

    def test_beleg_aus_der_web_app(self):
        """Die Web-App vom eigenen Server holt die Datei selbst (fetch) und reicht sie als Beleg herein."""
        sicherung.passwort_setzen(self.ordner, KURZ, belege=[sync_datei(KURZ)])
        self.assertTrue(self.gesetzt())
        with self.assertRaises(sicherung.SicherungFehler):
            sicherung.passwort_setzen(self.ordner, KURZ, belege=[b"keine sync-datei"])

    def test_liest_hoechstens_kurz_pruefen_max_dateien(self):
        """Nach KURZ_PRUEFEN_MAX Dateien fragt passwort_bekannt keine weitere an (jede Datei kann eine Netz- oder GitHub-Anfrage sein)."""
        z = self.ziel(*[sync_datei("ganz-anderes-passwort")] * (sicherung.KURZ_PRUEFEN_MAX + 2))
        gelesen = []
        lesen = z.lesen
        z.lesen = lambda name: gelesen.append(name) or lesen(name)
        self.assertFalse(sicherung.passwort_bekannt(KURZ, ziele=[z]))
        self.assertEqual(len(gelesen), sicherung.KURZ_PRUEFEN_MAX)

    def test_kaputte_datei_zaehlt_mit(self):
        """Auch eine Datei ohne lesbaren Kopf verbraucht einen der KURZ_PRUEFEN_MAX Versuche: Die passende fünfte wird nicht mehr gelesen."""
        z = self.ziel(*[sync_datei("ganz-anderes-passwort")] * 3, b"kaputt", sync_datei(KURZ))
        self.assertFalse(sicherung.passwort_bekannt(KURZ, ziele=[z]))

    def test_volle_belege_fragen_kein_ziel(self):
        """Füllen die Belege schon alle Versuche, wird kein Speicherort mehr gefragt."""
        z = self.ziel(sync_datei(KURZ))
        z.sync_namen = lambda: self.fail("Ziel gefragt")
        self.assertFalse(sicherung.passwort_bekannt(KURZ, ziele=[z], belege=[b"kaputt"] * sicherung.KURZ_PRUEFEN_MAX))

    def test_oberflaeche_weist_nur_unter_der_alten_grenze_selbst_ab(self):
        """8 bis 11 Zeichen entscheidet der Kern; die Oberfläche kennt dieselbe alte Grenze wie Python."""
        import re
        web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "web")
        with open(os.path.join(web, "grundlage.js"), encoding="utf-8") as f:
            self.assertEqual(int(re.search(r"const SYNC_PASSWORT_ALT_MIN = (\d+);", f.read())[1]), sicherung.PASSWORT_ALT_MIN)
        for datei in (os.path.join("seiten", "sync.js"), os.path.join("seiten", "sicherung.js")):
            with open(os.path.join(web, datei), encoding="utf-8") as f:
                self.assertIn("length < SYNC_PASSWORT_ALT_MIN", f.read(), datei)


class KurzesPasswortUeberDieRouten(unittest.TestCase):
    """Die Routen reichen den Speicherort bzw. den Beleg an passwort_setzen weiter (Web-App ohne Server, gleiche Schnittstelle wie Desktop)."""

    def setUp(self):
        """Startet die Web-App ohne Server (web_start) in einem Wegwerf-Ordner."""
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mobil", "web"))
        import web_start
        self.web = web_start
        alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in alt.items()])
        ordner = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(ordner.cleanup)
        web_start.starten(ordner.name)
        self.addCleanup(web_start.beenden)

    def status(self, pfad, daten) -> int:
        """Status der Anfrage an die Web-App."""
        return self.web.anfrage("POST", pfad, "application/json", "", json.dumps(daten).encode())[0]

    def test_handysicherung_mit_belegen(self):
        beleg = base64.b64encode(sync_datei(KURZ)).decode()
        self.assertEqual(self.status("/api/handysicherung/passwort", {"passwort": KURZ}), 400)
        self.assertEqual(self.status("/api/handysicherung/passwort", {"passwort": KURZ, "belege": [beleg]}), 200)

    def test_veraltete_erste_datei(self):
        """Die erste Datei der Ablage hat ein anderes Salz (alter Stand eines entfernten Geräts): Die zweite beweist das Passwort trotzdem,
        wie bei Desktop und Android, die bis zu KURZ_PRUEFEN_MAX Dateien ihrer Speicherorte prüfen."""
        belege = [base64.b64encode(sync_datei(p)).decode() for p in ("ganz-anderes-passwort", KURZ)]
        self.assertEqual(self.status("/api/abgleich/passwort", {"passwort": KURZ, "belege": belege}), 200)

    def test_belege_falsch_400(self):
        beleg = base64.b64encode(sync_datei(KURZ)).decode()
        for falsch in (5, beleg, [5], ["kein base64!"], [beleg] * (sicherung.KURZ_PRUEFEN_MAX + 1)):
            self.assertEqual(self.status("/api/handysicherung/passwort", {"passwort": KURZ, "belege": falsch}), 400, falsch)

    def test_belege_nur_in_der_web_app(self):
        """Desktop, Android und Server lesen ihre Speicherorte selbst: Dort ist eine mitgeschickte Datei kein Beweis."""
        beleg = base64.b64encode(sync_datei(KURZ)).decode()
        with unittest.mock.patch("routen.routen_sync.plattform", return_value="desktop"):
            self.assertEqual(self.status("/api/handysicherung/passwort", {"passwort": KURZ, "belege": [beleg]}), 400)

    def test_sync_datei_im_eigenen_speicherort(self):
        """Hauptweg: Die Sync-Datei liegt am Speicherort dieses Geräts, ein Beleg ist nicht nötig."""
        with open(os.path.join(os.environ["HO_SICHERUNG_ZIEL"], "abgleich-00000000000000aa.zsich"), "wb") as f:
            f.write(sync_datei(KURZ))
        self.assertEqual(self.status("/api/abgleich/passwort", {"passwort": "falsch-1"}), 400)
        self.assertEqual(self.status("/api/abgleich/passwort", {"passwort": KURZ}), 200)


class WebAppLeseNachweis(unittest.TestCase):
    """Die Web-App vom eigenen Server (…/mobil/) holt die Lese-Nachweise für alle Dateien der Liste in einer Anfrage; der Schlüssel bleibt in Python."""

    def setUp(self):
        """Startet die Web-App ohne Server (web_start) in einem Wegwerf-Ordner."""
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mobil", "web"))
        import web_start
        self.web = web_start
        alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in alt.items()])
        ordner = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(ordner.cleanup)
        web_start.starten(ordner.name)
        self.addCleanup(web_start.beenden)

    def js(self, methode, pfad, daten=None):
        """Anfrage an die Web-App; -> (Status, JSON)."""
        status, _, inhalt = self.web.anfrage(methode, pfad, "application/json" if daten is not None else "", "", json.dumps(daten).encode() if daten is not None else b"")
        return status, json.loads(inhalt)

    def test_nachweise_fuer_alle_namen_mit_dem_passwort(self):
        self.assertEqual(self.js("POST", "/api/handysicherung/passwort", {"passwort": PASSWORT})[0], 200)
        with tempfile.TemporaryDirectory() as host:                                  # der Server mit eigenem Salz
            sicherung.passwort_setzen(host, PASSWORT)
            g = sicherung.geraet_lesen(host)
        zufall, namen = ziele.zufall_neu(), ["abgleich-00000000000000aa.zsich", "abgleich-00000000000000bb.zsich"]
        ablage = {**sicherung.nachweis_ankuendigung(g), "zufall": zufall}
        self.assertEqual(self.js("POST", "/api/abgleich/nachweis", {"ablage": ablage, "lesen": namen}), (200, {"nachweise": {}}))   # Schlüssel unbekannt
        status, antwort = self.js("POST", "/api/abgleich/nachweis", {"ablage": ablage, "lesen": namen, "passwort": PASSWORT})
        k, salz = bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"])
        self.assertEqual((status, antwort), (200, {"nachweise": {n: sicherung.lese_nachweis(k, salz, zufall, n) for n in namen}}))
        self.assertNotIn(g["schluessel"], json.dumps(antwort))

    def test_falsche_namen_400(self):
        ablage = {"salz": "00" * 16, "runden": sicherung.RUNDEN_MIN, "zufall": ziele.zufall_neu()}
        for falsch in (["geraet.json"], "abgleich-00000000000000aa.zsich", [5], ["abgleich-00000000000000aa.zsich"] * 101):
            self.assertEqual(self.js("POST", "/api/abgleich/nachweis", {"ablage": ablage, "lesen": falsch})[0], 400, falsch)

class WebAppHoltMehrereBelege(unittest.TestCase):
    """netzBelege (Web-App vom eigenen Server) holt bis zu KURZ_PRUEFEN_MAX Dateien der Ablage als Belege, wie Desktop und Android sie selbst
    prüfen: Eine veraltete erste Datei weist ein älteres Passwort sonst ab. Nacheinander, und nach der ersten Abweisung keine weitere Anfrage
    (jede abgewiesene zählt an der Ablage als Fehlversuch)."""

    def lauf(self, dateien: int, abgewiesen: tuple = ()) -> dict:
        """Führt netzBelege in Node mit nachgebautem fetch und api aus. dateien: so viele Dateien listet die Ablage; abgewiesen: Nummern der
        Dateien, die die Ablage mit 403 abweist. -> {belege, geholt (Namen der Datei-Abrufe), nachweis (Namen im Aufruf /abgleich/nachweis)}."""
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        from tests.test_einheitlich_p1 import funktion
        from tests.webtext import lesen
        quelle = lesen("grundlage.js")
        konstanten = [z for z in quelle.splitlines() if z.startswith(("const ABLAGE =", "const SYNC_PASSWORT_MIN =", "const KURZ_PRUEFEN_MAX ="))]
        prog = "\n".join([
            "const PLATTFORM = 'browser', EIGEN = true, aufPages = () => false, ohneNetz = () => false, netzFrist = () => undefined;",
            f"const namen = {json.dumps([f'abgleich-{i:016x}.zsich' for i in range(dateien)])}, abgewiesen = {json.dumps([f'abgleich-{i:016x}.zsich' for i in abgewiesen])};",
            "let geholt = [], nachweis = null;",
            "const dateiBase64 = async blob => blob;",
            "const api = async (m, p, d) => { nachweis = d.lesen; return {nachweise: Object.fromEntries(d.lesen.map(n => [n, 'n-' + n]))}; };",
            "const fetch = async url => { if (url === ABLAGE) return {json: async () => ({dateien: namen.map(name => ({name})), nachweis: {zufall: 'z'}})};",
            "  const name = decodeURIComponent(url.slice(ABLAGE.length + 1).split('?')[0]); geholt.push(name);",
            "  return {ok: !abgewiesen.includes(name), blob: async () => name}; };",
            *konstanten,
            "const ablageDatei = (name, zufall, nachweis) => fetch(ABLAGE + '/' + encodeURIComponent(name) + '?zufall=' + zufall + '&nachweis=' + nachweis);",
            funktion(quelle, "netzBelege"),
            "netzBelege('kurz-123').then(belege => console.log(JSON.stringify({belege, geholt, nachweis})));"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    def test_veraltete_erste_datei_geht_mit_der_zweiten_mit(self):
        erg = self.lauf(2)
        self.assertEqual(erg["belege"], ["abgleich-0000000000000000.zsich", "abgleich-0000000000000001.zsich"])
        self.assertEqual(erg["nachweis"], erg["geholt"])                     # ein Aufruf /abgleich/nachweis für alle Namen

    def test_hoechstens_kurz_pruefen_max(self):
        self.assertEqual(len(self.lauf(sicherung.KURZ_PRUEFEN_MAX + 2)["geholt"]), sicherung.KURZ_PRUEFEN_MAX)

    def test_nach_der_ersten_abweisung_keine_weitere_anfrage(self):
        erg = self.lauf(4, abgewiesen=(1,))
        self.assertEqual(erg["geholt"], ["abgleich-0000000000000000.zsich", "abgleich-0000000000000001.zsich"])
        self.assertEqual(erg["belege"], ["abgleich-0000000000000000.zsich"])

    def test_ohne_datei_leer(self):
        self.assertEqual(self.lauf(0)["belege"], [])

    def test_js_grenze_wie_python(self):
        from tests.webtext import lesen
        self.assertTrue(f"const KURZ_PRUEFEN_MAX = {sicherung.KURZ_PRUEFEN_MAX};" in lesen("grundlage.js"))

    def test_aufrufer_schicken_belege(self):
        from tests.webtext import lesen
        for datei in ("seiten/sync.js", "seiten/sicherung.js"):
            self.assertTrue("belege: await netzBelege(a)" in lesen(datei), datei)

    def test_entwickler_doku_nennt_belege(self):
        """ENTWICKLER.md beschreibt das Feld „belege“ (Liste) und netzBelege, nicht mehr die alten Namen „beleg“ und netzBeleg."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ENTWICKLER.md"), encoding="utf-8") as f:
            doku = f.read()
        self.assertNotIn("„beleg“", doku)
        self.assertNotIn("`netzBeleg`", doku)
        self.assertIn("„belege“ der Web-App vom eigenen Server, eine Liste mit höchstens `KURZ_PRUEFEN_MAX` Dateien als Base64, "
                      "die die Web-App per `netzBelege` selbst aus der Ablage holt; sonst 400 `BELEGE_FALSCH`", doku)


class HilfeNenntDieMeldungAlterApps(unittest.TestCase):
    """Eine ältere Windows- oder Android-App (bis 20261206.2055) zeigt bei jeder Abweisung mit Kennung ihren eigenen Text ABLAGE_NACHWEIS
    („Bitte hier einmal das Passwort eingeben“), nie ABLAGE_LESEN_ALT, auch wenn das Passwort stimmt. Die Hilfe sagt das, ohne festes Datum."""

    def test_hilfe_zitiert_die_meldung(self):
        with open(os.path.join(os.path.dirname(server.__file__), "web", "seiten", "hilfe.js"), encoding="utf-8") as f:
            hilfe = f.read()
        self.assertIn("Sie bittet dann immer wieder, hier einmal das Passwort einzugeben, auch wenn es stimmt.", hilfe)
        self.assertIn("einmal das Passwort eingeben", sicherung.ABLAGE_NACHWEIS)
        self.assertNotIn(sicherung.ABLAGE_OHNE_PASSWORT.split(". ")[0], hilfe)
        self.assertIn("mit einer älteren Version als dieser", hilfe)
        self.assertNotIn("Version vor dem 10.12.2026", hilfe)


# --- Sicherheit Welle 2 (16.12.2026, Fund 7) --------------------------------------------------------------------------------------

W2_PROXY, W2_FREMD, W2_ECHT = "192.0.2.1", "192.0.2.7", "198.51.100.9"   # Dokumentations-Adressen (RFC 5737)


class W2AbsenderHinterProxy(unittest.TestCase):
    """Fund 7: Ein Server ohne Anmeldedienst hinter dem eingetragenen Proxy (HO_PROXY) zählt falsche Nachweise je echter Adresse."""

    @staticmethod
    def handler(gegenstelle: str, weiter: str = "", nur_ablage: bool = False):
        """Handler ohne Verbindung mit Gegenstelle und X-Forwarded-For."""
        h = object.__new__(server.Handler)
        h.client_address, h.headers, h.nur_ablage = (gegenstelle, 1), email.message.Message(), nur_ablage
        if weiter:
            h.headers["X-Forwarded-For"] = weiter
        return h

    def test_absender(self):
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "server", "HO_PROXY": W2_PROXY}):
            os.environ.pop("HO_ANMELDEDIENST", None)
            self.assertEqual(self.handler(W2_PROXY, f"{W2_FREMD}, {W2_ECHT}")._absender(), W2_ECHT)     # nur der letzte Eintrag (vom Proxy)
            self.assertEqual(self.handler(W2_FREMD, W2_ECHT)._absender(), W2_FREMD)                    # nicht vom Proxy: Kopf zählt nicht
            self.assertEqual(self.handler(W2_PROXY, W2_ECHT, nur_ablage=True)._absender(), W2_PROXY)   # 8793: nie der Kopf
            self.assertEqual(self.handler(W2_PROXY)._absender(), W2_PROXY)
            self.assertEqual(self.handler(W2_PROXY, "2001:db8:1:2::5")._absender(), "2001:db8:1:2::/64")      # IPv6: das /64 (Adresswechsel im Netz)
            self.assertEqual(self.handler(W2_PROXY, "2001:db8:1:2:ffff::9")._absender(), "2001:db8:1:2::/64")
            self.assertEqual(self.handler(W2_PROXY, "::ffff:" + W2_ECHT)._absender(), W2_ECHT)                    # IPv4 in IPv6 als IPv4
            self.assertEqual(self.handler(W2_PROXY, "kaputt")._absender(), W2_PROXY)                              # unlesbar: die Gegenstelle
        with mock.patch.dict(os.environ, {"HO_PLATTFORM": "server"}):
            os.environ.pop("HO_PROXY", None)
            os.environ.pop("HO_ANMELDEDIENST", None)
            self.assertEqual(self.handler(W2_PROXY, W2_ECHT)._absender(), W2_PROXY)                    # ohne HO_PROXY wie bisher


if __name__ == "__main__":
    unittest.main()
