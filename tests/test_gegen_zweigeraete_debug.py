# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Ende-zu-Ende-Sync zweier Geräte (Debugging 29.11.2026): Grenzfälle, die test_zweigeraete_debug nicht abdeckt
(Jahreswechsel, Schaltjahr, Feiertag, 0 Minuten, Mitternacht, Elternzeit, Konflikt mit Wahl „dort“, wiederholtes Synchronisieren)
und die Schutzregeln der Sync-Routen (JSON-Kopf, Herkunft, Fehler ohne Echo, kein Löschen außerhalb der Ablage).
Zwei lokale Apps als eigene Prozesse über einen gemeinsamen Wegwerf-Ordner; alle Daten und Passwörter erfunden, keine Verbindung nach außen."""
import base64
import http.client
import json
import os
import shutil
import socket
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_zweigeraete_debug import PASSWORT, App, freier_anschluss  # noqa: E402
from daten import sicherung  # noqa: E402

SILVESTER, NEUJAHR = "2032-12-31", "2033-01-01"
SCHALTTAG = "2032-02-29"
EINHEIT = "2033-10-03"                    # Montag, Tag der Deutschen Einheit (bundesweit)
MO = "2033-05-02"
GITHUB_GIBT_ES_NICHT = "http://127.0.0.1:9"   # nur gebraucht, damit der Starter eine Adresse hat; die Tests nutzen GitHub nicht
RUNDEN_WIE_IM_BETRIEB = 600_000           # sicherung.RUNDEN; B nimmt das Koppel-Paket von A nur bis zu dieser Zahl an
MARKE = "Geheimer-Pfad-Gegentest-4711"   # darf in keiner Fehlermeldung zurückkommen


class GegenZweiGeraeteOrdner(unittest.TestCase):
    """Zwei Apps, ein gemeinsamer Ordner: Grenzfälle wandern unverändert von A nach B."""

    def setUp(self):
        """Startet zwei lokale Apps a und b in einem Temp-Ordner, ohne GitHub, auf freien Anschlüssen."""
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.a = App(os.path.join(self.t, "a"), GITHUB_GIBT_ES_NICHT, freier_anschluss())
        self.addCleanup(self.a.beenden)
        self.b = App(os.path.join(self.t, "b"), GITHUB_GIBT_ES_NICHT, freier_anschluss())
        self.addCleanup(self.b.beenden)
        self.gemeinsam = os.path.join(self.t, "cloud")
        os.makedirs(self.gemeinsam)
        for app in (self.a, self.b):
            app.ok("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})
            app.ok("PUT", "/api/abgleich", {"ordner": self.gemeinsam})

    def beide(self):
        """A, dann B, dann A: Danach kennt jede Seite den Stand der anderen."""
        for app in (self.a, self.b, self.a):
            self.assertTrue(app.sync()["letzter"]["ok"])

    def test_silvester_und_neujahr_wandern_ins_richtige_jahr(self):
        self.a.setzen(SILVESTER, ho="05:00")
        self.a.setzen(NEUJAHR, dst="03:15")
        self.beide()
        self.assertEqual((self.b.tag(SILVESTER)["ho"], self.b.tag(NEUJAHR)["dst"]), ("05:00", "03:15"))

    def test_schalttag_29_februar_wandert(self):
        self.a.setzen(SCHALTTAG, ho="07:42")
        self.beide()
        self.assertEqual(self.b.tag(SCHALTTAG)["ho"], "07:42")

    def test_eintrag_am_feiertag_wandert_und_sieht_auf_beiden_geraeten_gleich_aus(self):
        self.a.setzen(EINHEIT, ho="02:00")
        self.beide()
        self.assertEqual(self.b.tag(EINHEIT), self.a.tag(EINHEIT))

    def test_null_minuten_auf_a_ergibt_denselben_tag_auf_b(self):
        self.a.setzen(MO, ho="08:00")
        self.beide()
        self.a.setzen(MO, ho="00:00")
        self.beide()
        self.assertEqual(self.b.tag(MO), self.a.tag(MO))
        self.assertNotEqual(self.b.tag(MO)["ho"], "08:00")

    def test_kommen_gehen_bis_23_59_wandert_mit_kappzeit_gleich(self):
        """Gehen um 23:59 (letzte Minute vor Mitternacht): Kappzeit nach 20:00 rechnet B genauso wie A."""
        self.a.ok("PUT", "/api/tag", {"datum": MO, "kommen": "18:00", "gehen": "23:59", "ort": "ho", "art": "", "notiz": ""})
        self.beide()
        self.assertEqual(self.a.tag(MO)["ho"], "02:00")
        self.assertEqual(self.b.tag(MO), self.a.tag(MO))

    def test_gehen_nach_mitternacht_wird_abgelehnt_und_nichts_wandert(self):
        s, d = self.a.js("PUT", "/api/tag", {"datum": MO, "kommen": "22:00", "gehen": "24:30", "ort": "ho", "art": "", "notiz": ""})
        self.assertEqual(s, 400, d)
        self.beide()
        self.assertEqual(self.b.tag(MO)["ho"], "")

    def test_elternzeit_abschnitt_wandert(self):
        self.a.ok("POST", "/api/abschnitt", {"von": "2033-03-01", "bis": "2033-08-31", "wochenstunden": 0, "art": "elternzeit",
                                             "arbeitstage": "Mo,Di,Mi,Do,Fr"})
        self.beide()
        abschnitte = self.b.ok("GET", "/api/abschnitte")["abschnitte"]
        self.assertEqual([(x["von"], x["bis"], x["art"]) for x in abschnitte], [("2033-03-01", "2033-08-31", "elternzeit")])

    def test_konflikt_mit_wahl_dort_uebernimmt_den_fremden_eintrag_ueberall(self):
        self.a.setzen(MO, ho="08:00")
        self.b.setzen(MO, dst="06:00")
        self.a.sync()
        self.assertEqual(len(self.b.sync()["konflikte"]), 1)
        self.b.ok("POST", "/api/abgleich/entscheiden", {"art": "tag", "schluessel": MO, "wahl": "dort"})
        self.assertEqual((self.b.tag(MO)["ho"], self.b.tag(MO)["dst"]), ("08:00", ""))
        self.b.sync()
        stand = self.a.sync()
        self.assertEqual(stand["konflikte"], [])
        self.assertEqual((self.a.tag(MO)["ho"], self.a.tag(MO)["dst"]), ("08:00", ""))

    def test_ungueltige_wahl_wird_abgelehnt_ohne_echo_und_konflikt_bleibt(self):
        self.a.setzen(MO, ho="08:00")
        self.b.setzen(MO, dst="06:00")
        self.a.sync()
        self.b.sync()
        s, d = self.b.js("POST", "/api/abgleich/entscheiden", {"art": "tag", "schluessel": MO, "wahl": MARKE})
        self.assertEqual(s, 400)
        self.assertNotIn(MARKE, json.dumps(d))
        self.assertEqual(len(self.b.ok("GET", "/api/abgleich")["konflikte"]), 1)

    def test_zweimal_synchronisieren_ohne_aenderung_bringt_keinen_konflikt(self):
        self.a.setzen(MO, ho="08:00")
        self.beide()
        self.beide()
        self.assertEqual((self.a.sync()["konflikte"], self.b.sync()["konflikte"]), ([], []))
        self.assertEqual(self.b.tag(MO)["ho"], "08:00")


class GegenKoppelnPerCode(unittest.TestCase):
    """Befund 62: Koppeln per Code zwischen zwei Prozessen, danach Sync über die Ablage des Geräts, das den Code zeigt (Freigabe nur 127.0.0.1).
    Sync über den Anmeldedienst Ende zu Ende prüft tests/test_geraete_e2e.py (echter Server als Unterprozess)."""

    def setUp(self):
        """A mit Passwort, B noch ohne: B übernimmt den Schlüssel von A. Beide kennen denselben Anschluss der Freigabe; nur A bindet ihn."""
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        anschluss = freier_anschluss()
        self.a = App(os.path.join(self.t, "a"), GITHUB_GIBT_ES_NICHT, anschluss)
        self.addCleanup(self.a.beenden)
        self.b = App(os.path.join(self.t, "b"), GITHUB_GIBT_ES_NICHT, anschluss, runden=RUNDEN_WIE_IM_BETRIEB)
        self.addCleanup(self.b.beenden)
        self.a.ok("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})

    def code(self) -> str:
        """A zeigt einen Code (wie der Knopf „Gerät koppeln“) -> der Code vom Bildschirm."""
        self.a.ok("POST", "/api/abgleich/koppeln", {})
        return self.a.ok("GET", "/api/abgleich")["kopplung"]["code"]

    def test_gekoppelt_wandern_tage_in_beide_richtungen(self):
        self.a.setzen(SILVESTER, ho="08:00")
        self.b.setzen(NEUJAHR, dst="07:30")
        self.b.ok("POST", "/api/abgleich/koppeln/annehmen", {"code": self.code()})   # annehmen synchronisiert B gleich
        for app in (self.a, self.b):
            self.assertTrue(app.sync()["letzter"]["ok"])
        self.assertEqual((self.b.tag(SILVESTER)["ho"], self.a.tag(NEUJAHR)["dst"]), ("08:00", "07:30"))

    def test_ein_code_koppelt_genau_ein_geraet(self):
        code = self.code()
        self.b.ok("POST", "/api/abgleich/koppeln/annehmen", {"code": code})
        s, d = self.b.js("POST", "/api/abgleich/koppeln/annehmen", {"code": code, "bestaetigt": True})
        self.assertNotEqual(s, 200, d)

    def test_falscher_code_koppelt_nicht_und_verraet_nichts(self):
        self.code()
        falsch = base64.b32encode(socket.inet_aton("127.0.0.1") + bytes(6)).decode()
        s, d = self.b.js("POST", "/api/abgleich/koppeln/annehmen", {"code": falsch})
        self.assertEqual(s, 400, d)
        self.assertIn("Der Code stimmt nicht", d.get("fehler", ""))
        self.assertNotIn(self.t, json.dumps(d))
        self.assertFalse(self.b.ok("GET", "/api/abgleich").get("passwort"))   # kein Schlüssel übernommen


class GegenZweiProzesseUeberAnmeldedienst(unittest.TestCase):
    """Befund 62, zweiter Teil: zwei App-Prozesse (Desktop) synchronisieren über den eigenen Server hinter dem Anmeldedienst (echter Dienst als
    Unterprozess). test_geraete_e2e lässt beide Geräte in einem Prozess laufen; dort teilen sie die Regeln (konfig.CFG)."""

    def setUp(self):
        """Sync-Passwort im Datenordner der Person, Anmeldedienst mit ihr, danach A und B mit Benutzer und Passwort angemeldet und mit demselben Sync-Passwort."""
        import test_geraete_e2e as e2e
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        daten, personen, profile, _ = e2e.aufbau(self.t)
        os.makedirs(os.path.join(self.t, "daten-anna"), exist_ok=True)       # Server-Fund 16: ohne Sync-Passwort am Server keine Ablage
        sicherung.passwort_setzen(os.path.join(self.t, "daten-anna"), PASSWORT)
        pf = e2e.anmeldedienst_starten(daten, personen, profile)
        self.addCleanup(e2e.anmeldedienst_beenden, pf)
        server = f"http://127.0.0.1:{pf.httpd.server_address[1]}"
        self.a = App(os.path.join(self.t, "a"), GITHUB_GIBT_ES_NICHT, freier_anschluss())
        self.addCleanup(self.a.beenden)
        self.b = App(os.path.join(self.t, "b"), GITHUB_GIBT_ES_NICHT, freier_anschluss())
        self.addCleanup(self.b.beenden)
        for app in (self.a, self.b):
            app.ok("PUT", "/api/abgleich", {"server": server, "benutzer": e2e.BENUTZER, "passwort": e2e.PW})
            app.ok("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})

    def test_tage_wandern_in_beide_richtungen(self):
        self.a.setzen(SCHALTTAG, ho="08:00")
        self.b.setzen(EINHEIT, dst="07:30")
        for app in (self.a, self.b, self.a):
            self.assertTrue(app.sync()["letzter"]["ok"], app.ok("GET", "/api/abgleich")["letzter"])
        self.assertEqual((self.b.tag(SCHALTTAG)["ho"], self.a.tag(EINHEIT)["dst"]), ("08:00", "07:30"))

    def test_passwort_des_servers_steht_in_keiner_datei_der_geraete(self):
        import test_geraete_e2e as e2e
        for app in (self.a, self.b):
            with open(os.path.join(app.ordner, "geraet.json"), encoding="utf-8") as f:
                self.assertNotIn(e2e.PW, f.read())


class GegenSyncSchutz(unittest.TestCase):
    """Schutzregeln der Sync-Routen an einer echten lokalen App."""

    def setUp(self):
        """Startet eine lokale App ohne GitHub und setzt das Passwort für das Synchronisieren."""
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.a = App(os.path.join(self.t, "a"), GITHUB_GIBT_ES_NICHT, freier_anschluss())
        self.addCleanup(self.a.beenden)
        self.a.ok("POST", "/api/abgleich/passwort", {"passwort": PASSWORT})

    def roh(self, pfad: str, koerper: dict, kopf: dict):
        """POST mit frei gewählten Kopfzeilen -> (Status, Antwort als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.a.port, timeout=30)
        try:
            c.request("POST", pfad, body=json.dumps(koerper).encode(), headers=kopf)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def test_jetzt_ohne_json_kopf_wird_abgelehnt(self):
        s, _ = self.roh("/api/abgleich/jetzt", {"passwort": PASSWORT}, {"Content-Type": "text/plain"})
        self.assertEqual(s, 415)

    def test_jetzt_von_fremder_seite_wird_abgelehnt(self):
        s, _ = self.roh("/api/abgleich/jetzt", {"passwort": PASSWORT},
                        {"Content-Type": "application/json", "Origin": "http://boese.example"})
        self.assertEqual(s, 403)

    def test_passwort_setzen_mit_sec_fetch_site_cross_site_wird_abgelehnt(self):
        s, _ = self.roh("/api/abgleich/passwort", {"passwort": "Nur-ein-Test-2036"},
                        {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(s, 403)

    def test_unbekannter_ordner_meldet_fehler_ohne_den_pfad(self):
        s, d = self.a.js("PUT", "/api/abgleich", {"ordner": os.path.join(self.t, MARKE)})
        self.assertEqual(s, 400)
        self.assertNotIn(MARKE, json.dumps(d))

    def test_server_adresse_ohne_http_wird_abgelehnt_ohne_echo(self):
        s, d = self.a.js("PUT", "/api/abgleich", {"server": "javascript:" + MARKE})
        self.assertEqual(s, 400)
        self.assertNotIn(MARKE, json.dumps(d))

    def test_entfernen_mit_pfad_im_namen_loescht_nichts_ausserhalb(self):
        gemeinsam = os.path.join(self.t, "cloud")
        os.makedirs(gemeinsam)
        self.a.ok("PUT", "/api/abgleich", {"ordner": gemeinsam})
        opfer = os.path.join(self.t, "abgleich-00000000000000aa.zsich")
        with open(opfer, "wb") as f:
            f.write(b"bleibt")
        s, _ = self.a.js("POST", "/api/abgleich/entfernen", {"name": "../abgleich-00000000000000aa.zsich", "passwort": PASSWORT})
        self.assertEqual(s, 400)
        self.assertTrue(os.path.exists(opfer))

    def test_entfernen_des_eigenen_geraets_wird_abgelehnt(self):
        gemeinsam = os.path.join(self.t, "cloud")
        os.makedirs(gemeinsam)
        self.a.ok("PUT", "/api/abgleich", {"ordner": gemeinsam})
        self.a.sync()
        eigen = self.a.name()
        s, _ = self.a.js("POST", "/api/abgleich/entfernen", {"name": eigen, "passwort": PASSWORT})
        self.assertEqual(s, 400)
        self.assertIn(eigen, os.listdir(gemeinsam))


if __name__ == "__main__":
    unittest.main()
