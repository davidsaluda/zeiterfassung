# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Sicherheitstests der Web-App ohne Server (mobil/web): Speicher je Person hinter dem Anmeldedienst, eigenes Dienst-Skript beim ersten Start,
Hinweis zum geteilten Speicher bei GitHub Pages. Prüfung vom 19.11.2026, Bereich „oberflaeche“."""
import os
import re
import unittest
import uuid

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.join(HIER, "..")
ANBINDUNG = os.path.join(WURZEL, "mobil", "web")
HINWEIS_PAGES = "teilen sich im Browser einen Speicher"


IN_DER_KOPIE = {("WEITERGABE.md",): ("README.md",)}   # in der Kopie für GitHub heißt WEITERGABE.md README.md (weitergabe_bauen)


def lesen(*teile: str) -> str:
    """Inhalt einer Datei des Projekts als Text; fehlt sie, ihr Name in der Kopie für GitHub (IN_DER_KOPIE)."""
    if not os.path.exists(os.path.join(WURZEL, *teile)):
        teile = IN_DER_KOPIE.get(teile, teile)
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def id_muster(text: str) -> re.Pattern:
    """Das Muster für die ID der Person (PERSON_MUSTER) aus einer JS-Datei als Python-Muster."""
    treffer = re.search(r"const PERSON_MUSTER = /(.+?)/;", text)
    if not treffer:
        raise AssertionError("PERSON_MUSTER fehlt")
    return re.compile(treffer.group(1))


class SpeicherJePerson(unittest.TestCase):
    """Hinter dem Anmeldedienst teilen sich alle Personen eines Browsers die Adresse …/mobil/ und damit den Speicher:
    Jede Person bekommt ihren eigenen Datenordner (IndexedDB), ohne Anmeldung startet die App dort nicht."""

    def setUp(self):
        """Liest start.js und kern.js der Web-App ohne Server."""
        self.start = lesen("mobil", "web", "start.js")
        self.kern = lesen("mobil", "web", "kern.js")

    def test_rechenkern_legt_die_daten_je_person_ab(self):
        self.assertNotIn('const DATEN = "/daten"', self.kern)
        self.assertIn('new URL(self.location.href).searchParams.get("p")', self.kern)
        self.assertIn('"/daten-" + PERSON', self.kern)

    def test_rechenkern_lehnt_eine_ungueltige_person_ab(self):
        # eine ungültige ID darf nie im gemeinsamen Ordner /daten landen
        self.assertIn('if (PERSON && !PERSON_MUSTER.test(PERSON)) throw new Error(', self.kern)
        self.assertLess(self.kern.index("PERSON_MUSTER.test(PERSON)) throw"), self.kern.index("await loadPyodide("))

    def test_start_gibt_die_person_an_den_rechenkern(self):
        self.assertIn('document.cookie.match(/(?:^|; )ho_person=([^;]*)/)', self.start)
        self.assertIn('new Worker("kern.js?v=" + VERSION + (person ? "&p=" + person : ""), { type: "module" })', self.start)

    def test_ohne_anmeldung_startet_die_app_hinter_dem_anmeldedienst_nicht(self):
        # nach Ablauf der Sitzung fehlt das Cookie: dann nicht in den gemeinsamen Ordner /daten ausweichen
        self.assertIn('localStorage.setItem(merker, "1")', self.start)
        self.assertIn('if (person === null) return halt(NICHT_ANGEMELDET, "Anmelden", () => { location.href = new URL("../", location.href).href; });', self.start)
        self.assertLess(self.start.index("const person = personFeststellen();"), self.start.index("dienstAnmelden();"))
        self.assertLess(self.start.index("if (person === null) return halt("), self.start.index("const bereit = kernStarten(person);"))

    def test_abgelaufene_anmeldung_ist_keine_sackgasse(self):
        # die App vom Home-Bildschirm hat keine Adressleiste: ohne Knopf käme die Person nicht zur Anmeldung zurück
        self.assertNotIn("halt(NICHT_ANGEMELDET, false)", self.start)
        self.assertIn("Deine Anmeldung ist abgelaufen.", self.start)
        self.assertIn("Deine Einträge bleiben auf diesem Gerät.", self.start)

    def test_geraete_von_vor_dem_update_starten_ohne_anmeldung_nicht(self):
        # die Oberfläche merkt sich die Person schon länger unter ho_person; Geräte mit nur diesem Merker dürfen offline nicht in /daten starten
        self.assertIn('const MERKER_ALT = "ho_person";', self.start)
        self.assertIn("localStorage.getItem(EIGEN + MERKER_ALT)", self.start)

    def test_wechsel_der_person_bei_offenem_fenster(self):
        # meldet sich in einem anderen Tab eine andere Person an, darf dieses Fenster nicht mit deren Sitzung weiterrechnen
        rumpf = self.start[self.start.index("function anfragenAnnehmen("):self.start.index("navigator.serviceWorker.startMessages();")]
        self.assertIn("function anfragenAnnehmen(bereit, person)", rumpf)
        # erst nach dem Warten auf den Rechenkern prüfen: Während er startet, kann die Person wechseln
        self.assertLess(rumpf.index("await bereit;"), rumpf.index("personFeststellen() !== person"))
        self.assertLess(rumpf.index("personFeststellen() !== person"), rumpf.index("anKern("))
        self.assertIn("location.reload();", rumpf)
        self.assertIn("anfragenAnnehmen(bereit, person);", self.start)

    def test_muster_passt_zu_den_ids_des_anmeldedienstes(self):
        muster = id_muster(self.start)
        self.assertEqual(muster.pattern, id_muster(self.kern).pattern)
        for gut in ("p0123abcd", str(uuid.uuid4())):
            self.assertTrue(muster.fullmatch(gut), gut)
        for schlecht in ("", "../daten", "a;b", "P0123ABCD", "a&p=b", "x" * 41):
            self.assertIsNone(muster.fullmatch(schlecht), schlecht)


class EigenesDienstSkript(unittest.TestCase):
    """Unter …/mobil/ des Servers steuert beim ersten Besuch das Dienst-Skript der Server-Oberfläche (Bereich /) die Seite.
    Das ist kein Folgestart: erst das eigene Dienst-Skript einrichten (Prüfsummen), keine falsche Meldung „neue Version“."""

    def setUp(self):
        """Liest start.js der Web-App ohne Server."""
        self.start = lesen("mobil", "web", "start.js")

    def test_erkennt_das_eigene_dienst_skript_an_der_adresse(self):
        self.assertIn('navigator.serviceWorker.controller?.scriptURL || "").startsWith(new URL("sw.js", location.href).href)', self.start)
        self.assertNotIn("!!navigator.serviceWorker.controller", self.start)
        self.assertNotIn("const erst = !navigator.serviceWorker.controller", self.start)
        self.assertNotIn("if (!navigator.serviceWorker.controller)", self.start)

    def test_erster_start_wartet_auf_das_eigene_dienst_skript(self):
        self.assertIn("const erst = !eigenerDienst();", self.start)
        self.assertIn("const hatte = eigenerDienst();", self.start)
        self.assertLess(self.start.index("if (erst) await dienstAnmelden();"), self.start.index("const bereit = kernStarten(person);"))


class HinweisGitHubPages(unittest.TestCase):
    """Alle GitHub-Pages-Seiten eines Kontos teilen sich die Adresse <konto>.github.io und damit den Speicher im Browser."""

    def test_hinweis_steht_wo_fremde_lesen(self):
        for teile in (("WEITERGABE.md",), ("mobil", "web", "APP-REPO.md")):
            self.assertIn(HINWEIS_PAGES, lesen(*teile), teile[-1])

    def test_hinweis_einfach_und_deutsch(self):
        for teile in (("WEITERGABE.md",), ("mobil", "web", "APP-REPO.md")):
            text = lesen(*teile)
            self.assertIn("gib der App eine eigene Domain oder ein eigenes Konto.", text, teile[-1])
            self.assertNotIn("Custom Domain", text, teile[-1])

    def test_keine_eigene_adresse_versprochen(self):
        self.assertNotIn("bekommt sie eine eigene Adresse", lesen("WEITERGABE.md"))



class EntfernenAmEigenenServer(unittest.TestCase):
    """22.11.2026: Die Web-App vom eigenen Server entfernt ein anderes Gerät auch in der Ablage des Servers (DELETE mit Nachweis wie NetzZiel.loeschen).
    Den Nachweis rechnet Python (POST /api/abgleich/nachweis mit „loeschen“), nur für die Datei eines anderen Geräts und nur über einen leeren Inhalt."""
    PASSWORT = "pruef-passwort-1"

    def setUp(self):
        """Startet die Web-App ohne Server in einem leeren Ordner (wie test_browser), mit Passwort und eigener Sync-Datei."""
        import json
        import sys
        import tempfile
        sys.path.insert(0, os.path.join(WURZEL, "mobil", "web"))
        import web_start
        from daten import sicherung
        self.json, self.web, self.sicherung = json, web_start, sicherung
        alt = {k: os.environ.get(k) for k in ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART")}
        ordner = tempfile.TemporaryDirectory()
        web_start.starten(ordner.name)
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in alt.items()])
        self.addCleanup(ordner.cleanup)
        self.addCleanup(web_start.beenden)
        self.assertEqual(self.anfrage("POST", "/api/handysicherung/passwort", {"passwort": self.PASSWORT})[0], 200)
        g = sicherung.geraet_lesen(ordner.name)
        self.eigene, self.ablage = sicherung.sync_name(g["geraet"]), sicherung.nachweis_ankuendigung(g)
        self.schluessel, self.salz = bytes.fromhex(g["schluessel"]), bytes.fromhex(g["salz"])

    def anfrage(self, methode, pfad, daten):
        """JSON-Anfrage an die Web-App -> (Status, Antwort als dict)."""
        status, _, inhalt = self.web.anfrage(methode, pfad, "application/json", "", self.json.dumps(daten).encode())
        return status, self.json.loads(inhalt)

    def test_nachweis_zum_loeschen_nur_fuer_fremde_datei(self):
        fremd, vorher = "abgleich-" + "b" * 16 + ".zsich", "ab" * 32
        status, antwort = self.anfrage("POST", "/api/abgleich/nachweis", {"ablage": self.ablage, "passwort": self.PASSWORT, "vorher": vorher, "loeschen": fremd})
        erwartet = self.sicherung.schreib_nachweis(self.schluessel, self.salz, fremd, self.sicherung.LOESCH_INHALT, vorher)
        self.assertEqual((status, antwort), (200, {"nachweis": erwartet}))
        self.assertNotIn(self.schluessel.hex(), self.json.dumps(antwort))
        for falsch in (self.eigene, "geraet.json", "../" + fremd, "abgleich-xyz.zsich", 5, ["x"], ""):
            with self.subTest(falsch=falsch):
                self.assertEqual(self.anfrage("POST", "/api/abgleich/nachweis", {"ablage": self.ablage, "passwort": self.PASSWORT, "vorher": vorher, "loeschen": falsch})[0], 400)
        self.assertEqual(self.anfrage("POST", "/api/abgleich/nachweis", {"ablage": self.ablage, "passwort": self.PASSWORT, "vorher": "", "loeschen": fremd})[0], 400)


class EntfernenReihenfolge(unittest.TestCase):
    """Web-App vom eigenen Server: erst DELETE in der Ablage des Servers (mit Nachweis zum Löschen), die App vergisst das Gerät erst danach.
    Weist die Ablage ab, bleibt das Gerät in der App stehen und die Karte nennt den Grund."""

    def lauf(self, status):
        """Führt syncGeraetEntfernen mit node aus; Ablage, App und Seite sind Attrappen. Rückgabe: Liste der Schritte."""
        import json
        import subprocess
        import sys
        sys.path.insert(0, HIER)
        from webtext import GESAMT_SKRIPT, lesen as web_lesen
        from test_webapp import js_auszug
        js = web_lesen(GESAMT_SKRIPT)
        attrappen = f"""
const PLATTFORM = "browser", NETZ = true, ABLAGE = "../api/ablage", ABLAGE_ABGELEHNT = "abgelehnt", schritte = [];
const frage = async () => true, $ = s => s === "#sync-meldung" ? {{}} : null, meldung = t => {{ schritte.push(["meldung", t]); return t; }};
const api = async (m, p, b) => {{ schritte.push([m, p, b]); return {{nachweis: "n1"}}; }};
const syncSenden = (m, p, b) => schritte.push([m, p, b]);
const fetch = async (url, o = {{}}) => {{ schritte.push([o.method || "GET", url, o.body || null]);
  return url === ABLAGE ? {{ok: true, json: async () => ({{dateien: [{{name: "abgleich-0123456789abcdef.zsich", summe: "ab"}}], nachweis: {{salz: "00"}}}})}}
    : {{ok: {json.dumps(status < 400)}, status: {status}, json: async () => ({{fehler: "Nachweis fehlt"}})}}; }};
globalThis.document = {{querySelector: () => null}};"""
        teile = [js_auszug(js, n) for n in ("NETZ_WARTEN_MS", "netzFrist", "SYNC_SERVER_WEG", "ablageFehlerText", "netzEntfernen", "syncGeraetEntfernen")]
        prog = "\n".join([attrappen, *teile, 'syncGeraetEntfernen("abgleich-0123456789abcdef.zsich", "012345").then(() => console.log(JSON.stringify(schritte)));'])
        return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)

    @unittest.skipUnless(__import__("shutil").which("node"), "node fehlt")
    def test_erst_der_server_dann_die_app(self):
        name = "abgleich-0123456789abcdef.zsich"
        schritte = self.lauf(200)
        self.assertEqual([s[:2] for s in schritte], [["GET", "../api/ablage"], ["POST", "/abgleich/nachweis"], ["DELETE", "../api/ablage/" + name], ["POST", "/abgleich/entfernen"]])
        self.assertEqual(schritte[1][2], {"ablage": {"salz": "00"}, "passwort": "", "vorher": "ab", "loeschen": name})
        self.assertEqual(schritte[2][2], '{"nachweis":"n1"}')

    @unittest.skipUnless(__import__("shutil").which("node"), "node fehlt")
    def test_abgewiesen_bleibt_das_geraet(self):
        schritte = self.lauf(403)
        self.assertEqual(schritte[-1], ["meldung", "Nachweis fehlt"])
        self.assertNotIn("/abgleich/entfernen", [s[1] for s in schritte])


def konstante(text: str, name: str) -> str:
    """Wert einer Konstante „const NAME = …;“ aus einer JS-Datei als Quelltext; Fehler, wenn sie fehlt."""
    treffer = re.search(r"const " + name + r" = (.+?);", text)
    if not treffer:
        raise AssertionError(name + " fehlt")
    return treffer.group(1)


class GleicheWerteInAllenSkripten(unittest.TestCase):
    """start.js, sw.js und die Oberfläche (grundlage.js) tauschen Nachrichten und Speicher-Namen aus, haben aber je eine eigene Konstante:
    Weicht eine ab, bricht der Start still (Bericht code-betrieb Punkt 15). Dieser Test macht jede Abweichung rot."""

    PAARE = ((("mobil", "web", "sw.js"), ("WARTET", "NICHT_BEREIT", "WEITER")),
             (("app", "web", "grundlage.js"), ("KEKS_SPEICHER", "KERN_LAEDT")))

    def test_konstanten_gleich_wie_in_start_js(self):
        start = lesen("mobil", "web", "start.js")
        for teile, namen in self.PAARE:
            andere = lesen(*teile)
            for name in namen:
                self.assertEqual(konstante(start, name), konstante(andere, name), "/".join(teile) + ": " + name)

    def test_alter_merker_ist_der_name_der_oberflaeche(self):
        self.assertIn("speicher.s(" + konstante(lesen("mobil", "web", "start.js"), "MERKER_ALT"), lesen("app", "web", "grundlage.js"))


if __name__ == "__main__":
    unittest.main()
