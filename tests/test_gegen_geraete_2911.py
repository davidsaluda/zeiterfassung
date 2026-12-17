# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag 29.11.2026, Team geraete (P6 Synchronisieren nennt dieses Gerät, P19 Karte „Dieses Gerät“ mit Sprung).
Unabhängig vom Team geschrieben: Verhalten statt Quelltext, dazu Schutz der Sync-Routen (JSON-Kopf, Herkunft, Fehler ohne Echo, kein Geheimnis).
Dienst in Wegwerf-Ordnern, Oberfläche in Node mit kleinen Platzhaltern. Nie mit echten Daten.
Datumsgrenzfälle (Jahreswechsel, Schaltjahr, Feiertage, Teilzeit, Mitternacht) berührt dieser Teil nicht: Er rechnet keine Zeiten."""
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from daten import sicherung  # noqa: E402
from routen import anschluesse  # noqa: E402
import server  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

GEHEIM = {"schluessel": "9e" * 32, "salz": "4f" * 16, "ablage_schluessel": "gegen-ablage-schluessel-xyz",
          "github_token": "gegen-github-token-xyz", "oberflaeche_zugang": "gegen-zugang-4711"}
JSON_KOPF = {"Content-Type": "application/json"}


class Dienst(unittest.TestCase):
    """Dienst einer Fassung in einem Wegwerf-Ordner; Anfragen mit frei wählbaren Köpfen."""

    def starten(self, plattform: str) -> str:
        """Startet den Dienst der Fassung plattform. -> Datenordner."""
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        for patch in (unittest.mock.patch.dict(os.environ, HO_PLATTFORM=plattform), unittest.mock.patch.object(anschluesse, "FREIGABE_PORT", 0),
                      unittest.mock.patch.object(anschluesse, "OBERFLAECHE_PORT", 0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.httpd, self.db = server.erstellen(t.name, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        return t.name

    def anfrage(self, methode: str, pfad: str, daten=None, kopf=None):
        """-> (Status, Köpfe, Text der Antwort)."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None, headers=kopf or {})
            r = c.getresponse()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read().decode("utf-8")
        finally:
            c.close()


class KennungImDienst(Dienst):
    """P6/P19: GET /api/abgleich nennt dieses Gerät stabil und auch ohne eingerichteten Sync."""

    def test_kennung_ist_stabil_ueber_mehrere_abfragen(self):
        self.starten("desktop")
        erste = json.loads(self.anfrage("GET", "/api/abgleich")[2])["dieses_geraet"]
        zweite = json.loads(self.anfrage("GET", "/api/abgleich")[2])["dieses_geraet"]
        self.assertEqual(erste, zweite)

    def test_kurzform_ist_der_anfang_der_ganzen_kennung(self):
        ordner = self.starten("android")
        e = json.loads(self.anfrage("GET", "/api/abgleich")[2])["dieses_geraet"]
        kennung = sicherung.geraet_lesen(ordner)["geraet"]
        self.assertEqual(len(e["kurz"]), 6)
        self.assertTrue(kennung.startswith(e["kurz"]))
        self.assertIn(kennung, e["name"])

    def test_ohne_eingerichteten_sync_steht_die_kennung_trotzdem_da(self):
        """Frischer Ordner: kein Ziel, kein GitHub, kein Server, die Kennung ist trotzdem da (Sprungziel aus den Einstellungen)."""
        self.starten("browser")
        s = json.loads(self.anfrage("GET", "/api/abgleich")[2])
        self.assertIsNone(s.get("github"))
        self.assertRegex(s["dieses_geraet"]["kurz"], r"^[0-9a-f]{6}$")

    def test_kennung_bleibt_bei_neustart_des_dienstes_gleich(self):
        ordner = self.starten("desktop")
        vorher = json.loads(self.anfrage("GET", "/api/abgleich")[2])["dieses_geraet"]
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd, self.db = server.erstellen(ordner, 0)                    # zweiter Start auf demselben Ordner
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.assertEqual(json.loads(self.anfrage("GET", "/api/abgleich")[2])["dieses_geraet"], vorher)


class SchutzDerSyncRouten(Dienst):
    """Schreiben über PUT /api/abgleich (Antwort mit Sync-Stand): nur mit JSON-Kopf, von der eigenen Seite, ohne Geheimnis und ohne Echo."""

    def setUp(self):
        """Startet die Desktop-Fassung und trägt erfundene Sync-Ziele (GitHub und eigener Server) in die Geräte-Datei ein."""
        self.ordner = self.starten("desktop")
        sicherung.geraet_aendern(self.ordner, github_repo="konto/repo", ablage_adresse="https://zeit.example", ablage_geraet="desktop Rechner", **GEHEIM)

    def test_schreibantwort_nennt_dieselbe_kennung_wie_der_stand(self):
        status, _, text = self.anfrage("PUT", "/api/abgleich", {"auto": False}, JSON_KOPF)
        self.assertEqual(status, 200, text)
        stand = json.loads(self.anfrage("GET", "/api/abgleich")[2])
        self.assertEqual(json.loads(text)["dieses_geraet"], stand["dieses_geraet"])

    def test_keine_antwort_mit_sync_stand_enthaelt_ein_geheimnis(self):
        for methode, daten, kopf in (("GET", None, {}), ("PUT", {"auto": False}, JSON_KOPF)):
            with self.subTest(methode):
                text = self.anfrage(methode, "/api/abgleich", daten, kopf)[2]
                for feld, wert in GEHEIM.items():
                    self.assertNotIn(wert, text, feld)

    def test_ohne_json_kopf_abgelehnt_ohne_kennung(self):
        status, _, text = self.anfrage("PUT", "/api/abgleich", {"auto": False}, {"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertNotIn(sicherung.geraet_lesen(self.ordner)["geraet"], text)

    def test_fremde_herkunft_abgelehnt(self):
        for kopf in ({"Origin": "https://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(kopf):
                status, _, text = self.anfrage("PUT", "/api/abgleich", {"auto": False}, {**JSON_KOPF, **kopf})
                self.assertEqual(status, 403)
                self.assertNotIn("dieses_geraet", text)

    def test_ungueltige_angabe_wird_nicht_zurueckgegeben(self):
        boese = "<script>alert(1)</script>"
        status, _, text = self.anfrage("PUT", "/api/abgleich", {"auto": boese}, JSON_KOPF)
        self.assertEqual(status, 400)
        self.assertNotIn(boese, text)
        self.assertNotIn("Traceback", text)

    def test_zu_lange_serveradresse_abgelehnt_ohne_echo(self):
        """Grenze 200 Zeichen für die Adresse des eigenen Servers; die Meldung wiederholt die Eingabe nicht."""
        lang = "https://" + "a" * 200 + ".example"
        status, _, text = self.anfrage("PUT", "/api/abgleich", {"server": lang}, JSON_KOPF)
        self.assertEqual(status, 400)
        self.assertNotIn("a" * 50, text)
        self.assertEqual(sicherung.geraet_lesen(self.ordner)["ablage_adresse"], "https://zeit.example")   # nichts gespeichert

    def test_stand_ist_fuer_fremde_seiten_nicht_lesbar(self):
        """Kein CORS-Freibrief: Eine fremde Webseite darf die Gerätekennung nicht auslesen."""
        _, kopf, _ = self.anfrage("GET", "/api/abgleich", kopf={"Origin": "https://fremd.example"})
        self.assertNotIn("access-control-allow-origin", kopf)


# Platzhalter für Node: nur, was die geprüften Funktionen beim Aufruf brauchen
PLATZHALTER = """let DEMO = null, PLATTFORM = "desktop", HASH = "", PERSON = "", NAV_WEG = [], ERSETZT = [], GEZEIGT = [], DOM = {};
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const kl = (f, ...a) => `data-klick="${f}" data-arg='${JSON.stringify(a)}'`;
const hashTeile = () => (HASH.replace(/^#\\/?/, "") || "start").split("/");
const navWeg = n => NAV_WEG.includes(n);
const window = {};
const $ = sel => DOM[sel] || null;
const history = {state: null, replaceState: (s, t, adresse) => ERSETZT.push(adresse)};
const ueberschriftZeigen = el => GEZEIGT.push(el.id);
let requestAnimationFrame = f => f();   // sofort: der Sprung kommt seit dem Befund 1920 px (Auftrag 29.11. gatefix) erst nach dem nächsten Bild
const eintrag = () => { const k = new Set(); return {id: "sync-dieses-geraet", klassen: k, classList: {add: c => k.add(c)}}; };
"""


def node(ausdruck: str, vorab: str = ""):
    """Lädt seiten/sync.js, seiten/einstellungen_geraete.js und syncGeraeteHtml (darstellung.js) in Node; führt vorab aus und liefert ausdruck (JSON)."""
    darstellung = webtext.lesen("darstellung.js")
    teile = [re.search(r"^const zeitpunktText = .*$", darstellung, re.M)[0], re.search(r"^const SYNC_GERAET_NEU = .*$", darstellung, re.M)[0],
             *(re.search(rf"^const {n} = .*$", darstellung, re.M)[0] for n in ("FASSUNG_NAMEN", "GERAET_ALT", "geraetVorgabe", "PW_KONTO", "pwForm")),   # Namen der Liste (01.12.2026), Formular um Passwortfelder (16.12.2026)
             webtext.block(darstellung, "function geraetName("),
             webtext.block(darstellung, "function syncGeraeteHtml(")]
    prog = "\n".join([PLATZHALTER, webtext.lesen("seiten/sync.js"), webtext.lesen("seiten/einstellungen_geraete.js"), *teile, vorab,
                      f"console.log(JSON.stringify({ausdruck}));"])
    return node_json(prog)


E = {"name": "abgleich-0123456789abcdef.zsich", "kurz": "012345"}


class SprungAufDenEintrag(unittest.TestCase):
    """P19: #/sync/geraet bringt den Eintrag dieses Geräts ins Bild, gibt ihm den Fokus und markiert ihn, genau einmal je Aufruf."""

    def test_sprung_markiert_zeigt_und_raeumt_die_adresse_auf(self):
        r = node("{klassen: [...DOM['#sync-dieses-geraet'].klassen], GEZEIGT, ERSETZT}",
                 "HASH = '#/sync/geraet'; seiteSync(); DOM['#sync-dieses-geraet'] = eintrag(); syncZumGeraet();")
        self.assertEqual(r, {"klassen": ["markiert"], "GEZEIGT": ["sync-dieses-geraet"], "ERSETZT": ["#/sync"]})

    def test_neuzeichnen_springt_nicht_noch_einmal(self):
        r = node("{GEZEIGT, ERSETZT}", "HASH = '#/sync/geraet'; seiteSync(); DOM['#sync-dieses-geraet'] = eintrag(); syncZumGeraet(); syncZumGeraet();")
        self.assertEqual(r, {"GEZEIGT": ["sync-dieses-geraet"], "ERSETZT": ["#/sync"]})

    def test_ohne_abschnitt_kein_sprung(self):
        r = node("{klassen: [...DOM['#sync-dieses-geraet'].klassen], GEZEIGT, ERSETZT}",
                 "HASH = '#/sync'; seiteSync(); DOM['#sync-dieses-geraet'] = eintrag(); syncZumGeraet();")
        self.assertEqual(r, {"klassen": [], "GEZEIGT": [], "ERSETZT": []})

    def test_sprung_wartet_bis_der_eintrag_gezeichnet_ist(self):
        """Erste Zeichnung (z. B. Laden) ohne Eintrag: Der Sprung bleibt offen und kommt mit der nächsten Zeichnung."""
        r = node("{GEZEIGT, ERSETZT}", "HASH = '#/sync/geraet'; seiteSync(); syncZumGeraet(); DOM['#sync-dieses-geraet'] = eintrag(); syncZumGeraet();")
        self.assertEqual(r, {"GEZEIGT": ["sync-dieses-geraet"], "ERSETZT": ["#/sync"]})

    def test_neuer_aufruf_ohne_abschnitt_vergisst_einen_offenen_sprung(self):
        r = node("GEZEIGT", "HASH = '#/sync/geraet'; seiteSync(); HASH = '#/sync'; seiteSync(); DOM['#sync-dieses-geraet'] = eintrag(); syncZumGeraet();")
        self.assertEqual(r, [])

    def test_adresse_mit_abschnitt_wird_nicht_umgeleitet(self):
        """Die Adressprüfung (bereiche.js) darf #/sync/geraet nicht auf #/sync kürzen, sonst ginge der Sprung verloren."""
        prog = webtext.lesen("bausteine/bereiche.js") + '\nconsole.log(JSON.stringify([neueAdresse(["sync", "geraet"])]));'
        aus = subprocess.run(["node"], input="globalThis.window = {}; globalThis.document = {};\n" + prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout
        self.assertEqual(json.loads(aus), [""])


class KarteDiesesGeraet(unittest.TestCase):
    """P19: Karte „Dieses Gerät“ in Randfällen: Handy an der freigegebenen Oberfläche, fremde Zeichen, unbekannte Fassung, Anmeldung ohne Namen."""

    def karte(self, s: dict, vorab: str = "") -> str:
        """HTML von eigenesGeraetKarte(s) aus Node; vorab: Platzhalter setzen (z. B. PLATTFORM)."""
        return node(f"eigenesGeraetKarte({json.dumps(s)})", vorab)

    def test_handy_an_der_freigegebenen_oberflaeche_zeigt_keine_fremde_kennung(self):
        html = self.karte({"plattform": "desktop", "fern": True})
        self.assertIn("Windows-App, vom Handy bedient", html)
        self.assertNotIn("Geräte-ID", html)
        self.assertNotIn("#/sync/geraet", html)

    def test_name_vom_server_wird_maskiert(self):
        html = self.karte({"plattform": "android", "dieses_geraet": E, "server_anmeldung": {"angemeldet": True, "geraet": '<img src=x onerror="a()">'}})
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)

    def test_angemeldet_ohne_namen_zeigt_die_kurzform(self):
        html = self.karte({"plattform": "android", "dieses_geraet": E, "server_anmeldung": {"angemeldet": True, "geraet": ""}})
        self.assertIn("<b>Gerät 012345</b>", html)

    def test_abgemeldet_zeigt_nicht_den_alten_servernamen(self):
        html = self.karte({"plattform": "android", "dieses_geraet": E, "server_anmeldung": {"angemeldet": False, "geraet": "altes Handy"}})
        self.assertNotIn("altes Handy", html)
        self.assertIn("<b>Gerät 012345</b>", html)

    def test_unbekannte_fassung_gilt_als_web_app(self):
        self.assertIn("<b>Web-App</b>", self.karte({"plattform": "toaster", "dieses_geraet": E}))

    def test_fassung_ohne_angabe_der_antwort_kommt_vom_geraet(self):
        self.assertIn("<b>Android-App</b>", self.karte({"dieses_geraet": E}, 'PLATTFORM = "android";'))

    def test_link_ist_per_tastatur_erreichbar_und_beschriftet(self):
        html = self.karte({"plattform": "desktop", "dieses_geraet": E})
        link = re.search(r"<a [^>]*>", html)[0]
        self.assertIn('href="#/sync/geraet"', link)                          # echter Link: Tab und Enter ohne Zusatzcode
        self.assertRegex(link, r'aria-label="[^"]*012345[^"]*Synchronisieren')

    def test_kurzform_mit_fremden_zeichen_bricht_den_link_nicht(self):
        html = self.karte({"plattform": "desktop", "dieses_geraet": {"name": "x", "kurz": '"><b>'}})
        self.assertNotIn('"><b>', html)
        self.assertEqual(html.count("<a "), html.count("</a>"))


class GithubEmpfehlung(unittest.TestCase):
    """P6: Wer GitHub wählt, liest in der Führung „Lege dafür ein privates Repo an.“"""

    def test_angaben_der_fuehrung_empfehlen_ein_privates_repo(self):
        html = node("syncAngabenHtml({plattform: 'desktop'})", "SYNC_WEG = 'github';")
        self.assertIn("Lege dafür ein privates Repo an.", html)
        self.assertNotIn("öffentlich", html)

    def test_eigener_eintrag_in_der_liste_hat_keinen_knopf_zum_entfernen(self):
        html = node(f"syncGeraeteHtml([], 30, {json.dumps(E)})")
        self.assertNotIn("<button", html)
        self.assertIn(" · dieses Gerät", html)


if __name__ == "__main__":
    unittest.main()
