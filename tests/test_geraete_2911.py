# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team geraete: P6 (Synchronisieren nennt die Geräte-ID dieses Geräts, „(dieses Gerät)“ in der Liste, GitHub-Empfehlung
„privates Repo“) und P19 (Einstellungen › Geräte und Anmeldung: Karte „Dieses Gerät“ mit Sprung zur Seite Synchronisieren).
Dienst in einem Wegwerf-Ordner, Oberfläche in Node mit kleinen Platzhaltern. Nie mit echten Daten."""
import http.client
import json
import os
import re
import sys
import tempfile
import threading
import types
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from daten import sicherung  # noqa: E402
from routen import anschluesse, routen_sync  # noqa: E402
import server  # noqa: E402
from tests.vorlage import SERVER_TAKT  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

FASSUNGEN = ("server", "desktop", "android", "browser")
DIESES_GERAET_ANGABEN = ("eigener_name", "fassung", "modell", "name_max")   # Liste der Geräte (01.12.2026): eigener Name, Fassung, Gerät grob, Grenze des Namens
# Platzhalter für Node: nur, was die geprüften Funktionen beim Aufruf brauchen
PLATZHALTER = """let PLATTFORM = "desktop", HASH = "", PERSON = "", DEMO = null;
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const kl = (f, ...a) => `data-klick="${f}" data-arg='${JSON.stringify(a)}'`;
const hashTeile = () => (HASH.replace(/^#\\/?/, "") || "start").split("/");
let NAV_WEG = [];
const navWeg = n => NAV_WEG.includes(n);
"""


def node(ausdruck: str, vorab: str = ""):
    """Lädt seiten/sync.js, seiten/einstellungen_geraete.js und syncGeraeteHtml (darstellung.js) mit den Platzhaltern in Node und liefert ausdruck (JSON)."""
    darstellung = webtext.lesen("darstellung.js")
    teile = [re.search(r"^const zeitpunktText = .*$", darstellung, re.M)[0], re.search(r"^const SYNC_GERAET_NEU = .*$", darstellung, re.M)[0],
             *(re.search(rf"^const {n} = .*$", darstellung, re.M)[0] for n in ("FASSUNG_NAMEN", "GERAET_ALT", "geraetVorgabe")),   # Namen der Liste (01.12.2026)
             webtext.block(darstellung, "function geraetName("),
             webtext.block(darstellung, "function syncGeraeteHtml(")]
    prog = "\n".join([PLATZHALTER, webtext.lesen("seiten/sync.js"), webtext.lesen("seiten/einstellungen_geraete.js"), *teile, vorab,
                      f"console.log(JSON.stringify({ausdruck}));"])
    return node_json(prog)


class DiesesGeraetImDienst(unittest.TestCase):
    """GET /api/abgleich nennt die eigene Kennung (Name der Sync-Datei und kurz wie in der Liste der anderen), in jeder Fassung, nie ein Geheimnis."""

    def starten(self, plattform: str) -> str:
        """Dienst der Fassung plattform in einem Wegwerf-Ordner. -> Ordner."""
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

    def stand(self) -> dict:
        """Antwort von GET /api/abgleich."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)
        try:
            c.request("GET", "/api/abgleich")
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            return json.loads(r.read())
        finally:
            c.close()

    def test_jede_fassung_nennt_die_eigene_kennung(self):
        for plattform in FASSUNGEN:
            with self.subTest(plattform):
                ordner = self.starten(plattform)
                kennung = sicherung.geraet_lesen(ordner)["geraet"]
                e = self.stand()["dieses_geraet"]
                self.assertEqual({k: e[k] for k in ("name", "kurz")}, {"name": sicherung.sync_name(kennung), "kurz": kennung[:6]})
                self.assertEqual(set(e) - {"name", "kurz"}, set(DIESES_GERAET_ANGABEN))     # seit 01.12.2026 dazu die Angaben der Liste der Geräte, kein Geheimnis

    def test_ohne_geheimnis_aus_der_geraetedatei(self):
        ordner = self.starten("android")
        geheim = {"schluessel": "5c" * 32, "ablage_schluessel": "geheimer-ablage-schluessel", "github_token": "geheimes-github-token",
                  "oberflaeche_zugang": "geheimer-zugang-0123", "salz": "7d" * 16}
        sicherung.geraet_aendern(ordner, github_repo="konto/repo", ablage_adresse="https://zeit.example", ablage_geraet="android Testgeraet", **geheim)
        text = json.dumps(self.stand()["dieses_geraet"])
        for feld, wert in geheim.items():
            self.assertNotIn(wert, text, feld)

    def test_freigegebene_oberflaeche_nennt_kein_eigenes_geraet(self):
        """Am Handy der freigegebenen Oberfläche wäre „dieses Gerät“ der Rechner: Die Antwort nennt dort keine Kennung."""
        ordner = self.starten("desktop")
        dienst = types.SimpleNamespace(fern=True, db=self.db, daten_ordner=ordner, _ziel=lambda: None)
        self.assertNotIn("dieses_geraet", routen_sync.SyncRouten._sync_stand(dienst))


E = {"name": "abgleich-0123456789abcdef.zsich", "kurz": "012345"}
ANDERES = {"name": "abgleich-fedcba9876543210.zsich", "kurz": "fedcba", "erstellt": "", "app": "", "abgemeldet": False, "veraltet": False}


class SyncSeite(unittest.TestCase):
    """P6: Die Liste der Geräte auf der Seite Synchronisieren nennt dieses Gerät mit „· dieses Gerät“, ohne Knopf zum Entfernen."""

    def test_eigenes_geraet_steht_in_der_liste(self):
        html = node(f"syncGeraeteHtml([{json.dumps(ANDERES)}], 30, {json.dumps(E)})")
        self.assertIn('id="sync-dieses-geraet"', html)
        self.assertIn("Gerät 012345 · dieses Gerät", html)
        self.assertLess(html.index("012345"), html.index("fedcba"))               # das eigene zuerst
        self.assertEqual(html.count("syncGeraetEntfernen"), 1)                    # nur das andere lässt sich entfernen

    def test_eigenes_geraet_auch_ohne_andere(self):
        html = node(f"syncGeraeteHtml([], 30, {json.dumps(E)})")
        self.assertIn("Gerät 012345 · dieses Gerät", html)
        self.assertNotIn("syncGeraetEntfernen", html)

    def test_ohne_kennung_wie_bisher(self):
        self.assertEqual(node("syncGeraeteHtml([], 30, undefined)"), "")

    def test_kennung_wird_maskiert(self):
        html = node("syncEigenesHtml({name: 'x', kurz: '<b>'})")
        self.assertNotIn("<b><", html.replace("<b>Gerät", ""))
        self.assertIn("&lt;b&gt;", html)

    def test_leerzustand_der_fuehrung_zeigt_die_kennung(self):
        """Ohne eingerichteten Sync (Führung) bleibt die Kennung sichtbar: Ziel des Sprungs aus den Einstellungen."""
        html = node(f"syncEinrichtenKarte({{dieses_geraet: {json.dumps(E)}}})", "SYNC_SCHRITT = null;")
        self.assertIn('id="sync-dieses-geraet"', html)

    def test_github_empfiehlt_ein_privates_repo(self):
        js = webtext.lesen("darstellung.js") + webtext.lesen("seiten/sync.js")
        self.assertEqual(js.count("Lege dafür ein privates Repo an."), 1)          # ein Text als Konstante
        self.assertEqual(js.count("${GITHUB_PRIVAT}"), 4)                         # Karte, Liste der Wege, Wahl und Angaben der Führung
        self.assertNotIn("privat oder öffentlich", js)


class GeraeteSeite(unittest.TestCase):
    """P19: Oben auf „Geräte und Anmeldung“ immer die Karte „Dieses Gerät“ (Geräte-ID, Name, Fassung); die ID springt zur Seite Synchronisieren."""

    def test_karte_mit_id_name_und_fassung(self):
        for plattform, fassung in (("desktop", "Windows-App"), ("android", "Android-App"), ("browser", "Web-App"), ("server", "Server (Docker)")):
            with self.subTest(plattform):
                html = node(f"eigenesGeraetKarte({{plattform: '{plattform}', dieses_geraet: {json.dumps(E)}}})")
                self.assertIn("<h2>Dieses Gerät</h2>", html)
                self.assertIn('href="#/sync/geraet"', html)
                self.assertIn('<a class="zeile ziel" href="#/sync/geraet"', html)   # D31: ganze Zeile als Ziel, Wert fett wie Name und Fassung
                self.assertIn("<span>Geräte-ID</span><b>012345</b></a>", html)
                self.assertNotIn('class="btn"', html)
                self.assertIn("Gerät 012345", html)
                self.assertIn(f"<b>{fassung}</b>", html)

    def test_ziel_zeile_mit_pfeil(self):
        """D31: Die Zeile „Geräte-ID“ ist als Ziel erkennbar (Pfeil ›), Schrift und Linie wie die übrigen Zeilen."""
        css = re.sub(r"\s+", "", webtext.lesen("seiten/einstellungen.css"))
        self.assertIn("a.zeile.ziel{color:var(--tx);text-decoration:none}", css)
        self.assertIn('a.zeile.ziel>b::after{content:"›"', css)

    def test_name_beim_server_wenn_angemeldet(self):
        html = node(f"eigenesGeraetKarte({{plattform: 'android', dieses_geraet: {json.dumps(E)}, server_anmeldung: {{angemeldet: true, geraet: 'android Handy'}}}})")
        self.assertIn("<b>android Handy</b>", html)

    def test_ohne_antwort_bleibt_die_karte_mit_der_fassung(self):
        html = node("eigenesGeraetKarte(null)", 'PLATTFORM = "browser";')
        self.assertIn("<h2>Dieses Gerät</h2>", html)
        self.assertIn("<b>Web-App</b>", html)
        self.assertNotIn("#/sync/geraet", html)

    def test_ohne_seite_synchronisieren_keine_verknuepfung(self):
        """Ist die Seite Synchronisieren abgeschaltet, steht die ID ohne Sprung da."""
        html = node(f"eigenesGeraetKarte({{plattform: 'server', dieses_geraet: {json.dumps(E)}}})", 'NAV_WEG = ["sync"];')
        self.assertIn("012345", html)
        self.assertNotIn("#/sync/geraet", html)

    def test_karte_steht_oben(self):
        js = webtext.lesen("seiten/einstellungen_geraete.js")
        einst = webtext.block(js, "async function einstGeraete(")
        self.assertIn('api("GET", "/abgleich")', einst)
        self.assertRegex(einst, r"return eigenesGeraetKarte\(")

    def test_sprung_markiert_den_eintrag_einmal(self):
        """#/sync/geraet: Eintrag markiert und im Fokus; danach steht die Adresse ohne Abschnitt da, damit ein Neuzeichnen den Fokus nicht nimmt."""
        js = webtext.lesen("seiten/sync.js")
        sprung = webtext.block(js, "function syncZumGeraet(")
        self.assertIn("SYNC_ZUM_GERAET", sprung)
        self.assertIn("ueberschriftZeigen", sprung)
        self.assertIn("classList.add", sprung)
        self.assertIn('history.replaceState(history.state, "", "#/sync")', sprung)
        self.assertIn("syncZumGeraet()", webtext.lesen("darstellung.js"))
        self.assertIn("#sync-dieses-geraet.markiert", webtext.lesen("seiten/sync.css"))


if __name__ == "__main__":
    unittest.main()
