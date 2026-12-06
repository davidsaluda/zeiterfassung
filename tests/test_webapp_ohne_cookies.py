# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Die eigenständige Web-App (GitHub Pages) setzt keine Cookies (Entscheidung des Entwicklers, Datenschutz): Der Browser schickte sie bei jedem Abruf
an den Anbieter der Seite. Demo und Akzentfarbe liegen dort im Speicher; start.js baut daraus den Cookie-Text für den Rechenkern. Server, Desktop und
Android setzen die Cookies unverändert. Geprüft: gleicher Cookie-Text wie bisher außerhalb der Web-App, Speicher in der Web-App, Demo-Trennung,
Umstieg mit alten Cookies, Rechenkern liest Demo und Akzentfarbe aus dem gebauten Text."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "app"))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from test_webupdate import funktion  # noqa: E402

MOBIL = os.path.join(HIER, "..", "mobil", "web")
UMGEBUNG = ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART")

# Attrappen: document.cookie merkt jedes Setzen, liest den vorgegebenen Text; Speicher wie localStorage (Object.keys liefert die Schlüssel).
ATTRAPPEN = """
class Speicher { getItem(k) { return k in this ? this[k] : null; } setItem(k, v) { this[k] = String(v); } removeItem(k) { delete this[k]; } }
globalThis.localStorage = new Speicher();
const GESETZT = [];
let KEKS_TEXT = "";
globalThis.document = {get cookie() { return KEKS_TEXT; }, set cookie(v) { GESETZT.push(v); }, body: {dataset: {}}};
const aus = x => console.log(JSON.stringify(x));
"""


def node(prog: str):
    """Führt prog mit node aus und liefert, was es als JSON ausgibt."""
    return json.loads(subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def zeile(js: str, name: str) -> str:
    """Zeile der Konstante name (const name = …) aus js."""
    return next(z for z in js.splitlines() if z.lstrip().startswith(f"const {name} = "))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class EinstellungKeks(unittest.TestCase):
    """einstellungKeks (grundlage.js): außerhalb der Web-App derselbe Cookie wie bisher, in der Web-App nur Speicher."""

    @classmethod
    def setUpClass(cls):
        """Liest grundlage.js für alle Tests der Klasse."""
        cls.js = lesen("grundlage.js")

    def lauf(self, ohne_cookie: bool, ort: str, sicher: str = ""):
        """Setzt Demo an, Demo aus und eine Akzentfarbe; liefert gesetzte Cookies und Speicher."""
        eigen = "" if ort == "/" else ort
        return node(f"""{ATTRAPPEN}
const ORT = "{ort}", EIGEN = "{eigen}", COOKIE_SICHER = "{sicher}", OHNE_COOKIE = {str(ohne_cookie).lower()};
const speicher = {{ l(k, v) {{ return localStorage.getItem(EIGEN + k) ?? v; }}, s(k, v) {{ localStorage.setItem(EIGEN + k, v); }} }};
{zeile(self.js, "KEKS_SPEICHER")}
{zeile(self.js, "KEKS_DAUER_S")}
{funktion(self.js, "einstellungKeks")}
einstellungKeks("ho_demo", "1"); einstellungKeks("ho_akzent_hex", "0a84ff"); einstellungKeks("ho_demo", "");
aus({{gesetzt: GESETZT, speicher: {{...localStorage}}}});""")

    def test_server_desktop_android_unveraendert(self):
        p = self.lauf(False, "/", "; Secure")
        self.assertEqual(p["gesetzt"], ["ho_demo=1; path=/; SameSite=Lax; max-age=31536000; Secure",
                                        "ho_akzent_hex=0a84ff; path=/; SameSite=Lax; max-age=31536000; Secure",
                                        "ho_demo=; path=/; SameSite=Lax; max-age=0; Secure"])
        self.assertEqual(p["speicher"], {})

    def test_webapp_setzt_kein_cookie(self):
        p = self.lauf(True, "/zeiterfassung-app/")
        self.assertEqual(p["gesetzt"], [])
        self.assertEqual(p["speicher"], {"/zeiterfassung-app/keks_ho_demo": "", "/zeiterfassung-app/keks_ho_akzent_hex": "0a84ff"})

    def test_webapp_an_der_wurzel_setzt_kein_cookie(self):
        # eigene Domain bei GitHub Pages: die Web-App liegt dann nicht in einem Unterordner
        p = self.lauf(True, "/")
        self.assertEqual(p["gesetzt"], [])
        self.assertEqual(p["speicher"]["keks_ho_akzent_hex"], "0a84ff")

    def test_merkmal_webapp_aus_der_startseite(self):
        # Nur die Startseite der Web-App (web_bauen.startseite) trägt data-skripte am body; die Seite des Servers nicht
        z = zeile(self.js, "OHNE_COOKIE")
        p = node(f"""{ATTRAPPEN}
const a = (() => {{ {z} return OHNE_COOKIE; }})();
document.body.dataset.skripte = "buendel.js";
const b = (() => {{ {z} return OHNE_COOKIE; }})();
document.body = null;
const c = (() => {{ {z} return OHNE_COOKIE; }})();
aus([a, b, c]);""")
        self.assertEqual(p, [False, True, False])

    def test_oberflaeche_setzt_cookies_nur_ueber_einstellungkeks(self):
        for name in ("darstellung.js", "demo.js"):
            with self.subTest(name):
                self.assertNotIn("document.cookie", lesen(name))
        self.assertIn('einstellungKeks("ho_demo"', lesen("demo.js"))
        self.assertIn('einstellungKeks("ho_akzent_hex"', lesen("darstellung.js"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class KekseFuerDenRechenkern(unittest.TestCase):
    """start.js: Cookie-Text für den Rechenkern aus dem Speicher, Umstieg alter Cookies."""

    @classmethod
    def setUpClass(cls):
        """Liest start.js der Handy-App für alle Tests der Klasse."""
        cls.js = lesen("start.js", MOBIL)

    def lauf(self, ort: str, keks_text: str, speicher: dict, protokoll: str = "https:"):
        """Übernimmt alte Cookies und baut den Cookie-Text; liefert Text, gesetzte Cookies und Speicher."""
        eigen = "" if ort == "/" else ort
        return node(f"""{ATTRAPPEN}
globalThis.location = {{protocol: "{protokoll}"}};
Object.assign(localStorage, {json.dumps(speicher)});
KEKS_TEXT = {json.dumps(keks_text)};
const ORT = "{ort}", EIGEN = "{eigen}";
{zeile(self.js, "KEKS_SPEICHER")}
{zeile(self.js, "FRUEHERE_KEKSE")}
{funktion(self.js, "alteKekseUebernehmen", "  ")}
{funktion(self.js, "kekse", "  ")}
alteKekseUebernehmen();
aus({{text: kekse(), gesetzt: GESETZT, speicher: {{...localStorage}}}});""")

    def test_text_aus_dem_speicher(self):
        p = self.lauf("/app/", "", {"/app/keks_ho_demo": "1", "/app/keks_ho_akzent_hex": "0a84ff", "/app/ho_gesichert": "x"})
        self.assertEqual(sorted(p["text"].split("; ")), ["ho_akzent_hex=0a84ff", "ho_demo=1"])
        self.assertEqual(p["gesetzt"], [])

    def test_demo_aus_fehlt_im_text(self):
        p = self.lauf("/app/", "", {"/app/keks_ho_demo": "", "/app/keks_ho_akzent_hex": "0a84ff"})
        self.assertEqual(p["text"], "ho_akzent_hex=0a84ff")

    def test_demo_der_server_oberflaeche_bleibt_draussen(self):
        # …/mobil/ auf dem Server: Das Demo-Cookie der Oberfläche darüber (path=/) darf die Web-App nicht in die Demo schalten und umgekehrt
        p = self.lauf("/mobil/", "ho_demo=1; ho_person=p1", {})
        self.assertEqual(p["text"], "")
        self.assertEqual(p["gesetzt"], [])
        self.assertEqual(p["speicher"], {})

    def test_umstieg_uebernimmt_und_loescht_alte_cookies(self):
        p = self.lauf("/mobil/", "ho_demo=1; m_ho_demo=1; m_ho_akzent_hex=ff9500", {})
        self.assertEqual(p["speicher"], {"/mobil/keks_ho_demo": "1", "/mobil/keks_ho_akzent_hex": "ff9500"})
        self.assertEqual(p["gesetzt"], ["m_ho_demo=; path=/mobil/; max-age=0; Secure", "m_ho_akzent_hex=; path=/mobil/; max-age=0; Secure"])
        self.assertEqual(sorted(p["text"].split("; ")), ["ho_akzent_hex=ff9500", "ho_demo=1"])

    def test_umstieg_neuer_wert_im_speicher_gilt(self):
        p = self.lauf("/mobil/", "m_ho_demo=1", {"/mobil/keks_ho_demo": ""})
        self.assertEqual(p["speicher"], {"/mobil/keks_ho_demo": ""})
        self.assertEqual(p["gesetzt"], ["m_ho_demo=; path=/mobil/; max-age=0; Secure"])
        self.assertEqual(p["text"], "")

    def test_umstieg_an_der_wurzel_ohne_vorsilbe(self):
        p = self.lauf("/", "ho_demo=1; ho_person=p1", {}, "http:")
        self.assertEqual(p["speicher"], {"keks_ho_demo": "1"})
        self.assertEqual(p["gesetzt"], ["ho_demo=; path=/; max-age=0"])
        self.assertEqual(p["text"], "ho_demo=1")

    def test_umstieg_vor_der_ersten_anfrage(self):
        # Sonst liefe die erste Anfrage nach dem Update ohne ho_demo, und eine Person in der Demo sähe ihre echten Daten
        los = funktion(self.js, "los", "  ")
        self.assertLess(los.index("alteKekseUebernehmen()"), los.index("anfragenAnnehmen("))


class RechenkernLiestDenText(unittest.TestCase):
    """Der Rechenkern der Web-App (web_start) liest Demo und Akzentfarbe aus dem Text von kekse() wie aus einem Cookie (server.py unverändert)."""

    def setUp(self):
        """Startet die Web-App ohne Server in einem Temp-Ordner und merkt die alte Umgebung."""
        sys.path.insert(0, MOBIL)
        import web_start
        self.web_start, self.ordner = web_start, tempfile.TemporaryDirectory()
        self.alt = {k: os.environ.get(k) for k in UMGEBUNG}
        web_start.starten(self.ordner.name)

    def tearDown(self):
        """Beendet die Web-App, entfernt den Temp-Ordner und stellt die Umgebung wieder her."""
        self.web_start.beenden()
        self.ordner.cleanup()
        for k, v in self.alt.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def ho(self, cookie: str) -> str:
        """HO-Zeit am 04.01.2027 aus Sicht der Anfrage mit diesem Cookie-Text."""
        status, _, inhalt = self.web_start.anfrage("GET", "/api/monat/2027/1", "", cookie)
        self.assertEqual(status, 200)
        return json.loads(inhalt)["tage"][3]["ho"]

    def akzent(self, cookie: str, monat: int) -> str:
        """Akzentfarbe der Exportdateien nach einer Anfrage mit diesem Cookie-Text (je Monat eigene Anfrage, sonst antwortet der Zwischenspeicher)."""
        from ausgabe import design
        self.assertEqual(self.web_start.anfrage("GET", f"/api/monat/2027/{monat}", "", cookie)[0], 200)
        return design.farbe()

    def test_demo_trennung(self):
        daten = json.dumps({"datum": "2027-01-04", "ho": "7:45", "dst": "", "art": "", "notiz": ""}).encode()
        self.assertEqual(self.web_start.anfrage("PUT", "/api/tag", "application/json", "", daten)[0], 200)
        self.assertEqual(self.ho(""), "07:45")
        self.assertNotEqual(self.ho("ho_akzent_hex=0a84ff; ho_demo=1"), "07:45")       # Demo-Datenbank, nicht die echten Daten
        self.assertEqual(self.ho("ho_akzent_hex=ff9500"), "07:45")                    # Demo aus: wieder die echten Daten

    def test_akzentfarbe_fuer_exporte(self):
        self.assertEqual(self.akzent("ho_akzent_hex=0a84ff", 2), "#0a84ff")
        self.assertEqual(self.akzent("ho_demo=1; ho_akzent_hex=ff9500", 3), "#ff9500")
        self.assertEqual(self.akzent("", 4), "#007aff")

if __name__ == "__main__":
    unittest.main()
