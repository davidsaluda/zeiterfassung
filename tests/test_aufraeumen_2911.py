# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team aufraeumen: P20 (Rundgang „Neu in dieser Version“ entfällt, nach einem Update nur ein kurzer Hinweis mit Link auf die
Wiki-Seite der Neuigkeiten) und P22 (Glaseffekt nur An/Aus, ab Werk An, gespeichertes „auto“ gilt als An, keine Abschaltung schwacher Geräte)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import block, lesen  # noqa: E402

HIER = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HIER, "..", "app", "web")
ZUSTAENDE = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende")
SCHWACH = {"hardwareConcurrency": 2, "deviceMemory": 2}


def zustaende(datei: str) -> str:
    """Text einer Zustands-Datei der Design-Prüfung."""
    with open(os.path.join(ZUSTAENDE, datei), encoding="utf-8") as f:
        return f.read()


def darstellung_glas(werte: dict) -> str | None:
    """Lässt darstellung() in Node mit gespeicherten Werten auf einem schwachen Gerät laufen und liefert data-glas (None: Glas an)."""
    programm = """const fs = require("fs"), vm = require("vm");
      const [werte, nav] = JSON.parse(process.argv[2]);
      const wurzel = {dataset: {}, style: {setProperty() { throw "halt"; }}, removeAttribute(n) { delete this.dataset[n.slice(5)]; }};
      const ctx = vm.createContext({window: {matchMedia: () => ({matches: true, addEventListener() {}})}, navigator: nav,
        speicher: {l: (k, v) => k in werte ? werte[k] : v}, document: {body: {dataset: {}}, documentElement: wurzel}, zeitSpalteAnpassen: () => {}});
      vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
      try { vm.runInContext("darstellung()", ctx); } catch (e) { if (e !== "halt") throw e; }
      console.log(JSON.stringify(wurzel.dataset.glas ?? null));"""
    lauf = subprocess.run([shutil.which("node"), "-e", programm, os.path.join(WEB, "darstellung.js"), json.dumps([werte, SCHWACH])],
                          capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(lauf.stdout)


def glas_name(werte: list) -> list:
    """glasName(w) aus darstellung.js für jeden Wert in Node."""
    programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
      vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: () => "hell"}; const document = {};`
        + fs.readFileSync(process.argv[1], "utf8") + `\\nthis.g = glasName; this.v = GLAS_VORGABE;`, ctx);
      console.log(JSON.stringify([ctx.v, JSON.parse(process.argv[2]).map(w => ctx.g(w))]));"""
    lauf = subprocess.run([shutil.which("node"), "-e", programm, os.path.join(WEB, "darstellung.js"), json.dumps(werte)],
                          capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(lauf.stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class GlasAnAus(unittest.TestCase):
    """P22: Glaseffekt nur An/Aus; was ein älterer Stand gespeichert hat („auto“, kaputt, leer), gilt als An, nie als Fehler."""

    def test_vorgabe_an_und_auto_wird_an(self):
        vorgabe, namen = glas_name(["auto", "an", "aus", "", "unsinn", None, "toString"])
        self.assertEqual(vorgabe, "an")
        self.assertEqual(namen, ["an", "an", "aus", "an", "an", "an", "an"])

    def test_auto_auf_schwachem_geraet_bleibt_an(self):
        """Früher schaltete „Automatisch“ das Glas auf schwachen Geräten ab; jetzt gilt es als An, auf jedem Gerät."""
        self.assertIsNone(darstellung_glas({"ho_glas": "auto"}))
        self.assertIsNone(darstellung_glas({}))
        self.assertIsNone(darstellung_glas({"ho_glas": "an"}))
        self.assertEqual(darstellung_glas({"ho_glas": "aus"}), "aus")

    def test_wahl_nur_an_aus(self):
        self.assertIn('const GLAS_WAHL = [["an", "An"], ["aus", "Aus"]];', lesen("seiten/einstellungen_aussehen.js"))


class GlasOhneAutomatik(unittest.TestCase):
    """P22: die Abschaltung schwacher Geräte entfällt ersatzlos, auch in Hilfe und Design-Prüfung."""

    def test_keine_geraete_abfrage(self):
        for datei in ("darstellung.js", "seiten/einstellungen_aussehen.js"):
            with self.subTest(datei=datei):
                text = lesen(datei)
                for wort in ("GLAS_SCHWACH", "hardwareConcurrency", "deviceMemory"):
                    self.assertNotIn(wort, text)

    def test_design_pruefung_ohne_automatik(self):
        """Die Sonder-Kombination „Glas aus“ schaltet über den Schalter ab (ho_glas), nicht mehr über ein nachgebildetes schwaches Gerät."""
        for datei in ("gemeinsam.mjs",):
            with self.subTest(datei=datei):
                text = zustaende(datei)
                self.assertNotIn("GLAS_SCHWACH", text)
                self.assertNotIn("hardwareConcurrency", text)
        with open(os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs"), encoding="utf-8") as f:
            self.assertNotIn("GERAET_STARK", f.read())

    def test_hilfe_ohne_automatisch(self):
        text = block(lesen("seiten/hilfe.js"), "  aussehen: {")
        self.assertIn("Glaseffekt (An, Aus)", text)
        self.assertNotIn("schwach", text)

    def test_zustand_glas(self):
        self.assertRegex(zustaende("einstellungen.mjs"), r'\["einstellungen/aussehen-glas",')


# Nachgebaute Umgebung für den Hinweis nach einem Update: Speicher, Demo, Blatt (merkt den Inhalt), Version.
BUEHNE = """
let LAGER = {}, DEMO = null, BLATT = [], APP_VERSION = "20261129.1200";
const speicher = {l: (k, v) => k in LAGER ? LAGER[k] : v, s: (k, v) => { LAGER[k] = v; }};
const blattOffen = () => false, blatt = h => BLATT.push(h), $ = () => ({focus() {}}), ueberschriftFokus = h => h?.focus();   // Helfer aus grundlage.js (sichtfix 29.11.)
const kl = (a, ...w) => `data-klick="${a}"`;
const WIKI = "https://github.com/davidsaluda/zeiterfassung-app/wiki";
const wikiLink = (text, seite = "", mehr = "") => `<a href="${WIKI}${seite}" target="_blank" rel="noopener"${mehr}>${text}</a>`;
"""
FUNKTIONEN = ("neuErsterStart", "neuFaellig", "neuAnbieten", "neuHinweis")


def neu_lauf(programm: str):
    """Lädt Konstanten und Funktionen des Hinweises aus darstellung.js in die Bühne und gibt aus, was programm ausgibt (JSON)."""
    text = lesen("darstellung.js")
    konstanten = [z for z in text.splitlines() if z.startswith(("const NEU_", "let neu"))]
    quelle = "\n".join([BUEHNE] + konstanten + [block(text, f"function {n}(") for n in FUNKTIONEN])
    return json.loads(subprocess.run(["node", "-e", quelle + "\n" + programm], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class HinweisNachUpdate(unittest.TestCase):
    """P20: nach einem Update genau einmal ein Hinweis mit Link auf die Wiki-Seite der Neuigkeiten; nie auf einem neuen Gerät, bei gleicher
    Version, wenn abgeschaltet oder in der Demo."""

    def ablauf(self, vorher: str, **lage) -> list:
        """neuErsterStart(alte Version), dann neuAnbieten zweimal; liefert die Inhalte der geöffneten Blätter."""
        setzen = "".join(f"{k} = {json.dumps(v)};" for k, v in lage.items())
        return neu_lauf(f"""{setzen} neuErsterStart({json.dumps(vorher)}); neuAnbieten(); neuAnbieten(); console.log(JSON.stringify(BLATT));""")

    def test_update_zeigt_einmal_mit_wiki_link(self):
        blaetter = self.ablauf("20261126.2330")
        self.assertEqual(len(blaetter), 1)
        self.assertIn('href="https://github.com/davidsaluda/zeiterfassung-app/wiki/Neuigkeiten" target="_blank" rel="noopener"', blaetter[0])
        self.assertIn('data-klick="neuNichtMehr"', blaetter[0])
        self.assertIn('data-klick="blattZu"', blaetter[0])
        self.assertNotIn("Seite 1 von", blaetter[0])

    def test_nie_ohne_update(self):
        for name, vorher, lage in [("neues Gerät", "", {}), ("gleiche Version", "20261129.1200", {}),
                                   ("abgeschaltet", "20261126.2330", {"LAGER": {"ho_neu_zeigen": "aus"}}),
                                   ("Demo", "20261126.2330", {"DEMO": {"aktiv": True}}), ("Version unbekannt", "20261126.2330", {"APP_VERSION": ""})]:
            with self.subTest(name):
                self.assertEqual(self.ablauf(vorher, **lage), [])

    def test_verpasster_hinweis_kommt_beim_naechsten_laden(self):
        """War beim ersten Laden nach dem Update die Demo an (oder ein Blatt offen), kommt der Hinweis beim nächsten Laden; ho_appv ist dann schon
        die neue Version, die zuletzt behandelte Version merkt sich ho_neu_version."""
        erstes = neu_lauf("""DEMO = {aktiv: true}; neuErsterStart("20261126.2330"); neuAnbieten(); LAGER.ho_appv = APP_VERSION;
          DEMO = null; neuErsterStart(LAGER.ho_appv); neuAnbieten(); console.log(JSON.stringify([BLATT.length, LAGER.ho_neu_version ?? null]));""")
        self.assertEqual(erstes, [1, "20261129.1200"])

    def test_gezeigt_kommt_beim_naechsten_laden_nicht_wieder(self):
        zweimal = neu_lauf("""neuErsterStart("20261126.2330"); neuAnbieten(); LAGER.ho_appv = APP_VERSION;
          neuErsterStart(LAGER.ho_appv); neuAnbieten(); console.log(JSON.stringify(BLATT.length));""")
        self.assertEqual(zweimal, 1)


class RundgangNeuEntfaellt(unittest.TestCase):
    """P20: Rundgang „Neu in dieser Version“ ohne Reste; der Einführungs-Rundgang bleibt."""

    def test_keine_reste(self):
        quelle = lesen("darstellung.js") + lesen("anlauf.js")
        for name in ("neuSchritte", "neuRundgang", "neuAnsehen", "NEU_IN_VERSION", "NEU_MAX", "NEU_STAND", "NEU_GESEHEN"):
            with self.subTest(name=name):
                self.assertNotIn(name, quelle)
        self.assertNotIn("Jetzt ansehen", block(lesen("darstellung.js"), "function neuKarte("))

    def test_einfuehrung_bleibt(self):
        anlauf = lesen("anlauf.js")
        for aktion in ("rundgang", "rundgangStart", "neuNichtMehr"):
            self.assertRegex(anlauf, rf"const AKTIONEN = \{{[^}}]*\b{aktion}\b")
        self.assertIn("rundgangBlatt(", block(lesen("darstellung.js"), "function rundgang("))

    def test_karte_verlinkt_das_wiki(self):
        karte = block(lesen("darstellung.js"), "function neuKarte(")
        self.assertIn("wikiLink(", karte)
        self.assertIn("NEU_WIKI", karte)
        self.assertIn('data-wechsel="neuSchalten"', karte)

    def test_wiki_link_hat_44_px_tippflaeche(self):
        """Der Link steht als Knopf in .knoepfe (min-height var(--h)), nicht als Textzeile in <p> (Fund D29)."""
        karte = block(lesen("darstellung.js"), "function neuKarte(")
        self.assertNotIn("<p>${wikiLink(", karte)
        self.assertIn("""<div class="knoepfe">${wikiLink("Neuigkeiten im Wiki", NEU_WIKI, ' class="btn"')}</div>""", karte)
        self.assertRegex(lesen("grundlage.css"), r"\.knoepfe>\.btn[^{]*\{[^}]*min-height:var\(--h\)")

    def test_zustaende(self):
        self.assertNotIn("start/neu-in-version", zustaende("start.mjs"))
        self.assertRegex(zustaende("hilfe.mjs"), r'\["hilfe/was-ist-neu",')

    def test_hilfe_nennt_den_hinweis(self):
        text = block(lesen("seiten/hilfe.js"), "  anfang: {")
        self.assertNotIn("einen durch das Neue", text)
        self.assertTrue(re.search(r"nach einem Update ein(en)? (kurzen )?Hinweis", text))


if __name__ == "__main__":
    unittest.main()
