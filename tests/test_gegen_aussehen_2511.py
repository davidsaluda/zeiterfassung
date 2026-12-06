# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Aussehen (Zweig aussehen-2611, Auftrag nacharbeit-2611/aussehen.md): Schalter „Glaseffekt“ (An/Aus, ho_glas; altes Automatisch gilt als An) und Auswahl
„Hintergrund“ (Aurora ab Werk seit 03.12.2026, Verlauf, Uni; ho_hintergrund), beides nur auf dem Gerät.

Unabhängig von test_akzentfarben, test_design und test_themen: Die Helfer aus app/web/darstellung.js laufen hier echt in Node (vm) mit einem kleinen
Ersatz für Seite und Speicher; geprüft wird, was die Person sieht und was gespeichert wird. Der Verlauf muss pixelgleich bleiben: Seine Werte stehen
hier als Text des Stands vor der Änderung (Commit 8bb3fa6a).

Rechenkern und Routen sind nicht geändert (nur app/web); die Grenzfälle aus CLAUDE.md zu Datum und Zeit (Jahreswechsel, Schaltjahr, Feiertage, Teilzeit,
0 Minuten, Mitternacht) und die Sicherheit der Routen betreffen diese Änderung darum nicht. Statt dessen Grenzen des Geräts (genau 4 Kerne bzw. GB,
fehlende Angaben), unbekannte und feindliche gespeicherte Werte und der Druck."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402

NODE = shutil.which("node")
WEB = os.path.join(HIER, "..", "app", "web")
APP = os.path.join(HIER, "..", "app")
AKZENTE = {"blau": "#007aff", "gruen": "#30a14e", "orange": "#ff9500", "rot": "#ff3b30", "violett": "#af52de", "graphit": "#8e8e93"}
HINTERGRUENDE = {"verlauf": "Verlauf", "aurora": "Aurora", "uni": "Uni"}          # laut Auftrag (Änderung 14:2x): genau diese drei
GLAS_WAHL = ("an", "aus")                                          # seit 29.11.2026 ohne „Automatisch“
VERLAUF_MAX = {"dunkel": 25, "hell": 40}   # Höchstanteil des Verlaufs je Modus (hell seit H1 Runde 2, 29.11.2026, wie AURORA_MAX)
AURORA_MAX = 40                                                    # höchstens so viel Prozent Akzent je Fleck von Aurora (darstellung.js)
FEINDLICH = '"><img src=x onerror=alert(1)>'

# Der Verlauf seit 29.11.2026 (Auftrag H1, drei klar verschiedene Hintergründe): schräg vom Akzent zum Nachbarton, einmal für beide Modi.
# Bis dahin musste hier der alte Eck-Verlauf (8bb3fa6a) Zeichen für Zeichen bleiben; er sah Aurora und Uni zu ähnlich. Seit 05.12.2026 nur im ersten
# Bildschirm, unten rechts in den Grund auslaufend (über die ganze Seite zeigte das Handy nur den Akzent).
VERLAUF = ("linear-gradient(160deg,color-mix(in srgb,var(--acc) var(--schimmer),transparent),color-mix(in srgb,var(--acc-2) var(--schimmer-2),transparent) "
           "min(calc(17.1vw + 47vh),50%),transparent min(calc(34.2vw + 94vh),100%)),"
           "linear-gradient(180deg,var(--bg-oben),var(--bg-unten) 70%,var(--bg))")

# Ersatz für Browser, Speicher und Seite; danach darstellung.js, die Zeile segHtml aus grundlage.js und die Seite „Aussehen“ wie im Browser hintereinander.
# Eingabe (argv[1]): {"speicher": {...}, "nav": {...}, "auftrag": [[name, args...], ...]}; Ausgabe: Liste der Ergebnisse als JSON.
HARNESS = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const [web, eingabe] = [process.argv[1], JSON.parse(process.argv[2])];
const ctx = vm.createContext({console});
const lauf = (code, name) => vm.runInContext(code, ctx, {filename: name});
lauf(`var __sp = ${JSON.stringify(eingabe.speicher || {})};
  var speicher = {l: (k, v) => Object.prototype.hasOwnProperty.call(__sp, k) ? __sp[k] : v, s: (k, v) => { __sp[k] = String(v); }};
  var navigator = ${JSON.stringify(eingabe.nav || {})};
  var window = {matchMedia: () => ({matches: false, addEventListener() {}})};
  var location = {pathname: "/", protocol: "http:"};
  var __attr = {}, __stil = {};
  var document = {cookie: "", body: {dataset: {}}, querySelector: () => null, querySelectorAll: () => [],
    documentElement: {dataset: __attr, style: {setProperty: (k, v) => { __stil[k] = v; }},
      removeAttribute: n => { delete __attr[n.replace(/^data-/, "").replace(/-(.)/g, (_, c) => c.toUpperCase())]; }}};`, "ersatz.js");
lauf(fs.readFileSync(path.join(web, "darstellung.js"), "utf8"), "darstellung.js");
const gr = fs.readFileSync(path.join(web, "grundlage.js"), "utf8");
lauf(["const esc =", "const kl =", "const segHtml ="].map(a => gr.split("\n").find(z => z.startsWith(a)) || "").join("\n"), "grundlage-auszug.js");
lauf(fs.readFileSync(path.join(web, "seiten", "einstellungen_aussehen.js"), "utf8"), "einstellungen_aussehen.js");
lauf(`var ORT = "/", COOKIE_SICHER = "", $ = () => null, einstellungKeks = () => {};
  zeitSpalteAnpassen = () => {}; symbolFarbe = () => {}; schnellSymbole = () => {};
  var __auftrag = {
    glasName: w => glasName(w),
    hintergrundName: h => hintergrundName(h),
    hintergruende: () => HINTERGRUENDE,
    vorgaben: () => [GLAS_VORGABE, HINTERGRUND_VORGABE],
    akzentNachbar: c => akzentNachbar(c),
    schimmer: (c, d) => schimmerAnteil(c, d),
    nachbarAnteil: (c, d) => nachbarAnteil(c, d),
    darstellung: werte => { Object.assign(__sp, werte); darstellung(); return {attr: Object.assign({}, __attr), stil: Object.assign({}, __stil)}; },
    seite: () => seiteDarstellung(),
  };`, "auftrag.js");
ctx.__eingabe = eingabe.auftrag;
console.log(JSON.stringify(lauf("__eingabe.map(([n, ...a]) => __auftrag[n](...a))", "lauf.js")));
"""


def js(auftrag: list, speicher: dict = None, nav: dict = None) -> list:
    """Führt die Aufträge [[name, args...], ...] nacheinander in einem frischen Kontext aus (gemeinsamer Speicher) und gibt die Ergebnisse zurück."""
    eingabe = json.dumps({"speicher": speicher or {}, "nav": nav or {}, "auftrag": auftrag})
    lauf = subprocess.run([NODE, "-e", HARNESS, os.path.abspath(WEB), eingabe], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError("Node-Lauf fehlgeschlagen: " + lauf.stderr[-1500:])
    return json.loads(lauf.stdout)


def css() -> str:
    """grundlage.css ohne Kommentare."""
    with open(os.path.join(WEB, "grundlage.css"), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def knoepfe(html: str, gruppe: str) -> list:
    """[(data-v, class, aria-pressed, Inhalt)] der Knöpfe der Gruppe data-n=gruppe im HTML der Seite."""
    teil = re.search(rf'<div class="seg[^"]*" data-n="{gruppe}"[^>]*>(.*?)</div>', html, re.S)
    assert teil, f"Gruppe {gruppe} fehlt"
    return re.findall(r'<button type="button" class="([^"]*)" aria-pressed="(true|false)" data-v="([^"]*)">(.*?)</button>', teil.group(1), re.S)


SCHWACH = {"hardwareConcurrency": 2, "deviceMemory": 2}
STARK = {"hardwareConcurrency": 16, "deviceMemory": 8}


@unittest.skipUnless(NODE, "node fehlt")
class GlaseffektSchalter(unittest.TestCase):
    """glasName(wahl) seit 29.11.2026: nur „an“ und „aus“; „auto“ (älterer Stand) und jeder unbekannte Wert gelten als An, auf jedem Gerät."""

    def test_an_und_aus_fest(self):
        self.assertEqual(js([["glasName", "aus"], ["glasName", "an"]], nav=SCHWACH), ["aus", "an"])

    def test_unbekannter_wert_und_auto_wie_an(self):
        """„auto“ und ein unbekannter oder leerer Wert wirken wie An, nicht wie Aus."""
        for w in ("auto", "", "AUS", "An", "kaputt", None, "toString"):
            with self.subTest(wert=w):
                self.assertEqual(js([["glasName", w]], nav=SCHWACH), ["an"])

    def test_vorgabe_ist_an(self):
        """Ab Werk steht der Schalter auf An und der Hintergrund auf Aurora (seit 03.12.2026)."""
        self.assertEqual(js([["vorgaben"]]), [["an", "aurora"]])


@unittest.skipUnless(NODE, "node fehlt")
class HintergrundName(unittest.TestCase):
    """hintergrundName: genau Verlauf, Aurora, Uni; alles andere fällt still auf die Vorgabe Aurora zurück."""

    def test_genau_drei_hintergruende(self):
        """Laut Auftrag (Änderung 14:2x) nur Verlauf, Aurora und Uni, Verlauf zuerst; kein Raster und keine Wellen."""
        hg = js([["hintergruende"]])[0]
        self.assertEqual(list(hg.items()), list(HINTERGRUENDE.items()))

    def test_gueltige_namen_bleiben(self):
        """Die drei Namen bleiben, wie sie sind."""
        self.assertEqual(js([["hintergrundName", n] for n in HINTERGRUENDE]), list(HINTERGRUENDE))

    def test_unbekannte_und_alte_werte_werden_vorgabe(self):
        """Entfernte Muster, Großschreibung, leere Werte und Namen aus dem Objekt-Prototyp werden still die Vorgabe Aurora."""
        werte = ["raster", "wellen", "nacht", "Aurora", "UNI", "", " aurora", None, "toString", "__proto__", "constructor", "hasOwnProperty", FEINDLICH]
        self.assertEqual(js([["hintergrundName", w] for w in werte]), ["aurora"] * len(werte))


@unittest.skipUnless(NODE, "node fehlt")
class DarstellungSetztAttribute(unittest.TestCase):
    """darstellung(): Attribute an <html> und CSS-Variablen nach dem Speicher, ohne die Seite neu zu zeichnen."""

    def test_ab_werk_ohne_attribute(self):
        """Nichts gespeichert, starkes Gerät: weder data-hintergrund noch data-glas, Aurora gilt (Vorgabe seit 03.12.2026)."""
        attr = js([["darstellung", {}]], nav=STARK)[0]["attr"]
        self.assertNotIn("hintergrund", attr)
        self.assertNotIn("glas", attr)

    def test_verlauf_und_uni_setzen_das_attribut(self):
        """Verlauf und Uni stehen als data-hintergrund an <html>."""
        for h in ("verlauf", "uni"):
            with self.subTest(hintergrund=h):
                self.assertEqual(js([["darstellung", {"ho_hintergrund": h}]], nav=STARK)[0]["attr"].get("hintergrund"), h)

    def test_zurueck_auf_aurora_entfernt_das_attribut(self):
        """Wechsel Verlauf → Aurora nimmt das Attribut wieder weg (kein Rest des alten Hintergrunds)."""
        a, b = js([["darstellung", {"ho_hintergrund": "verlauf"}], ["darstellung", {"ho_hintergrund": "aurora"}]], nav=STARK)
        self.assertEqual(a["attr"].get("hintergrund"), "verlauf")
        self.assertNotIn("hintergrund", b["attr"])

    def test_unbekannter_wert_nimmt_altes_attribut_weg(self):
        """Uni, danach ein alter Wert „raster“: Attribut weg, also Verlauf, nicht weiter Uni und kein data-hintergrund=raster."""
        _, b = js([["darstellung", {"ho_hintergrund": "uni"}], ["darstellung", {"ho_hintergrund": "raster"}]], nav=STARK)
        self.assertNotIn("hintergrund", b["attr"])

    def test_glas_aus_und_wieder_an(self):
        """Aus setzt data-glas=aus; An nimmt es danach auch auf einem schwachen Gerät wieder weg."""
        a, b = js([["darstellung", {"ho_glas": "aus"}], ["darstellung", {"ho_glas": "an"}]], nav=SCHWACH)
        self.assertEqual(a["attr"].get("glas"), "aus")
        self.assertNotIn("glas", b["attr"])

    def test_glas_ohne_wahl_auf_schwachem_geraet_an(self):
        """Ohne gespeicherten Wert und mit „auto“ bleibt das Glas auch auf einem schwachen Gerät an (keine Abschaltung mehr seit 29.11.2026)."""
        for werte in ({}, {"ho_glas": "auto"}):
            with self.subTest(werte=werte):
                self.assertNotIn("glas", js([["darstellung", werte]], nav=SCHWACH)[0]["attr"])

    def test_nachbarton_und_anteil_gesetzt(self):
        """--acc-2 ist eine #rrggbb-Farbe, --aurora und --aurora-2 sind Prozentwerte von 0 bis AURORA_MAX, je Akzent in Hell und Dunkel."""
        for name in AKZENTE:
            for farbe in ("hell", "dunkel"):
                with self.subTest(akzent=name, farbe=farbe):
                    stil = js([["darstellung", {"ho_akzent": name, "ho_farbe": farbe}]], nav=STARK)[0]["stil"]
                    self.assertRegex(stil["--acc-2"], r"^#[0-9a-f]{6}$")
                    for name in ("--aurora", "--aurora-2"):
                        m = re.fullmatch(r"(\d+)%", stil[name])
                        self.assertTrue(m and 0 <= int(m.group(1)) <= AURORA_MAX, (name, stil[name]))


@unittest.skipUnless(NODE, "node fehlt")
class NachbartonUndSchimmer(unittest.TestCase):
    """akzentNachbar dreht den Farbton um 40 Grad; schimmerAnteil bleibt für den Verlauf wie vorher."""

    def test_rot_wird_orange(self):
        """hsl(0, 100 %, 50 %) um 40 Grad gedreht ist hsl(40, 100 %, 50 %) = #ffaa00."""
        self.assertEqual(js([["akzentNachbar", "#ff0000"]]), ["#ffaa00"])

    def test_farbton_ueber_360_grad(self):
        """hsl(340, 100 %, 50 %) = #ff0055 wird hsl(20, 100 %, 50 %) = #ff5500 (Drehung über 360 Grad hinaus)."""
        self.assertEqual(js([["akzentNachbar", "#ff0055"]]), ["#ff5500"])

    def test_grau_bleibt_grau(self):
        """Ohne Sättigung gibt es keinen Farbton: Grau, Schwarz und Weiß bleiben."""
        werte = ["#808080", "#000000", "#ffffff"]
        self.assertEqual(js([["akzentNachbar", c] for c in werte]), werte)

    def test_schimmer_des_verlaufs_unveraendert(self):
        """schimmerAnteil mit zwei Angaben (Verlauf) liefert für Blau die Werte aus grundlage.css (dunkel 25 %, hell 26 %; hell vor H1 Runde 2 14 %) und bleibt unter VERLAUF_MAX."""
        dunkel, hell = js([["schimmer", AKZENTE["blau"], True], ["schimmer", AKZENTE["blau"], False]])
        self.assertEqual((dunkel, hell), (25, 26))
        for c in AKZENTE.values():
            for d in (True, False):
                with self.subTest(farbe=c, dunkel=d):
                    s, n = js([["schimmer", c, d], ["nachbarAnteil", c, d]])
                    self.assertTrue(0 <= n <= AURORA_MAX and 0 <= s <= VERLAUF_MAX["dunkel" if d else "hell"], (s, n))


class HintergruendeImCss(unittest.TestCase):
    """grundlage.css: Verlauf wie festgelegt, Aurora ab Werk (03.12.2026), Verlauf und Uni zur Wahl, nur Systemmittel, Druck schlicht hell, Glas-Schalter wirkt."""

    def test_verlauf_zeichen_fuer_zeichen(self):
        """--bg-verlauf steht einmal mit dem Wert seit 05.12.2026; ab Werk zeigt --bg-img Aurora (03.12.2026)."""
        werte = re.findall(r"--bg-verlauf:(.*?);", css())
        self.assertEqual(werte, [VERLAUF])
        self.assertRegex(css(), r":root\{color-scheme:light;[^}]*--bg-img:var\(--bg-aurora\);")

    def test_nur_verlauf_und_uni_als_wahl(self):
        """Selektoren nur für verlauf und uni (Aurora ab Werk ohne Attribut); kein Raster und keine Wellen mehr im CSS."""
        self.assertEqual(sorted(re.findall(r"\[data-hintergrund=(\w+)\]", css())), ["uni", "verlauf"])
        self.assertEqual(sorted(re.findall(r"--bg-(aurora|uni|raster|wellen|nacht):", css())), ["aurora", "uni"])

    def test_kein_raster_mehr_in_der_oberflaeche(self):
        """Weder Skripte noch Stile kennen noch einen Hintergrund Raster oder Wellen."""
        alles = lesen("app.js") + lesen("style.css")
        self.assertNotRegex(alles, r"hintergrund[^\n]{0,40}(raster|wellen)|--bg-(raster|wellen)|data-hg=.?(raster|wellen)")

    def test_nur_systemmittel_ohne_animation(self):
        """Aurora und Uni: nur Verläufe aus Variablen, keine Bilder oder Adressen, kein Dauer-Animieren, keine Filter."""
        for name in ("aurora", "uni"):
            wert = re.search(rf"--bg-{name}:(.*?);", css()).group(1)
            with self.subTest(hintergrund=name):
                self.assertNotRegex(wert, r"url\(|https?:|image-set|animation|filter|@import")
                self.assertRegex(wert, r"^(radial|linear)-gradient\(")
        regeln = re.findall(r":root\[data-hintergrund=\w+\]\{([^}]*)\}", css())
        erlaubt = re.compile(r"--bg-img:var\(--bg-\w+\)(;--schlimm-anteil:var\(--(aurora|schimmer)\))?;?")   # jeder nennt der Messung seinen Anteil (--bg-schlimm)
        self.assertTrue(regeln and all(erlaubt.fullmatch(r) for r in regeln), regeln)

    def test_druck_bleibt_schlicht_hell(self):
        """Im Druck nimmt !important jeden Hintergrund weg, auch gegen die spezifischeren [data-hintergrund]-Regeln."""
        druck = re.search(r"@media print\{(.*?)\n\S", css(), re.S).group(1)
        self.assertIn("--bg-img:none!important", druck)
        self.assertIn("--bg:#ffffff!important", druck)

    def test_glas_aus_und_systemwunsch(self):
        """data-glas=aus und „Transparenz reduzieren“ schalten jede Unschärfe ab (gleiche Regeln wie vorher)."""
        regel = "{--card:var(--card-fest)!important;--glas:none!important;--glas-karte:none!important;--glas-blatt:none!important;--kopf-deckung:100%!important}"
        self.assertIn(":root[data-glas=aus]" + regel, css())
        self.assertIn("@media (prefers-reduced-transparency:reduce){:root" + regel + "}", css())

    def test_vorschau_je_hintergrund(self):
        """Jede Wahl hat eine Vorschau-Kachel aus derselben Variablen wie die Seite."""
        for name in ("aurora", "uni"):
            with self.subTest(hintergrund=name):
                self.assertIn(f".hg-probe[data-hg={name}]{{background-image:var(--bg-{name})}}", css())
        self.assertRegex(css(), r"\.hg-probe\{[^}]*background-image:var\(--bg-verlauf\)")


@unittest.skipUnless(NODE, "node fehlt")
class SeiteAussehen(unittest.TestCase):
    """Einstellungen › Aussehen: Glaseffekt und Hintergrund als Auswahl, genau ein Knopf gewählt, auch bei kaputten gespeicherten Werten."""

    def seite(self, speicher: dict) -> str:
        """HTML der Karte „Aussehen“ zu den gespeicherten Werten."""
        return js([["seite"]], speicher=speicher, nav=STARK)[0]

    def gewaehlt(self, html: str, gruppe: str) -> list:
        """Werte der gewählten Knöpfe einer Gruppe; Klasse on und aria-pressed müssen übereinstimmen."""
        k = knoepfe(html, gruppe)
        for klasse, gedrueckt, v, _ in k:
            self.assertEqual("on" in klasse.split(), gedrueckt == "true", f"{gruppe}/{v}: Klasse und aria-pressed verschieden")
        return [v for klasse, _, v, _ in k if "on" in klasse.split()]

    def test_ab_werk(self):
        """Nichts gespeichert: Glaseffekt An, Hintergrund Aurora gewählt (seit 03.12.2026); Reihenfolge und Beschriftung stimmen."""
        html = self.seite({})
        self.assertEqual([(v, t) for _, _, v, t in knoepfe(html, "glas")], [("an", "An"), ("aus", "Aus")])
        self.assertEqual([v for _, _, v, _ in knoepfe(html, "hintergrund")], list(HINTERGRUENDE))
        self.assertEqual(self.gewaehlt(html, "glas"), ["an"])
        self.assertEqual(self.gewaehlt(html, "hintergrund"), ["aurora"])

    def test_gespeicherte_wahl_ist_markiert(self):
        """Gespeichert Aus und Uni: genau diese Knöpfe sind gewählt."""
        html = self.seite({"ho_glas": "aus", "ho_hintergrund": "uni"})
        self.assertEqual(self.gewaehlt(html, "glas"), ["aus"])
        self.assertEqual(self.gewaehlt(html, "hintergrund"), ["uni"])

    def test_unbekannter_hintergrund_zeigt_vorgabe(self):
        """Ein alter Wert „raster“ zeigt die Vorgabe Aurora als gewählt (so wird er auch gezeichnet)."""
        self.assertEqual(self.gewaehlt(self.seite({"ho_hintergrund": "raster"}), "hintergrund"), ["aurora"])

    def test_unbekannter_glaswert_zeigt_an(self):
        """Ein kaputter Wert oder „auto“ in ho_glas wirkt wie An (glasName); die Seite muss dann auch An als gewählt zeigen, nicht keinen Knopf."""
        for w in ("kaputt", "", "AUS", "auto"):
            with self.subTest(wert=w):
                self.assertEqual(self.gewaehlt(self.seite({"ho_glas": w}), "glas"), ["an"])

    def test_feindlicher_wert_landet_nicht_im_html(self):
        """Ein manipulierter Speicherwert erscheint nirgends ungeprüft in der Seite (kein innerHTML mit ungeprüften Daten)."""
        html = self.seite({"ho_glas": FEINDLICH, "ho_hintergrund": FEINDLICH})
        self.assertNotIn("<img", html)
        self.assertNotIn("onerror", html)

    def test_vorschau_ist_fuer_screenreader_versteckt(self):
        """Jeder Hintergrund-Knopf hat eine Vorschau mit aria-hidden und den sichtbaren Namen als Text (barrierefreier Name)."""
        for _, _, v, inhalt in knoepfe(self.seite({}), "hintergrund"):
            with self.subTest(hintergrund=v):
                self.assertIn(f'<i class="hg-probe" data-hg="{v}" aria-hidden="true"></i>', inhalt)
                self.assertEqual(re.sub(r"<[^>]+>", "", inhalt), HINTERGRUENDE[v])

    def test_hinweise_fuer_beide_wahlen(self):
        """Unter beiden Wahlen steht ein Hinweis: Glas (schwache Geräte, Transparenz reduzieren) und Hintergrund (nur dieses Gerät, Druck hell)."""
        html = self.seite({})
        self.assertRegex(html, r"(?s)<label[^>]*>Glaseffekt</label>.*?<p class=\"hinweis\">[^<]*Transparenz reduzieren")
        self.assertRegex(html, r"(?s)<label[^>]*>Hintergrund</label>.*?<p class=\"hinweis\">[^<]*nur auf diesem Gerät[^<]*hell")


class NurAufDemGeraet(unittest.TestCase):
    """ho_glas und ho_hintergrund bleiben im Browser-Speicher: nicht im Server, nicht im Profil, nicht in der Synchronisierung."""

    def test_server_kennt_die_schluessel_nicht(self):
        """Kein Python-Modul der App liest oder schreibt die beiden Schlüssel (keine Synchronisierung, keine Sicherung, kein Profil)."""
        for wurzel, _, dateien in os.walk(APP):
            for d in dateien:
                if d.endswith(".py"):
                    with open(os.path.join(wurzel, d), encoding="utf-8") as f:
                        text = f.read()
                    with self.subTest(datei=d):
                        self.assertNotRegex(text, r"ho_glas|ho_hintergrund|\bhintergrund\b\s*[:=]")

    def test_profil_sendet_nur_akzent_und_farbe(self):
        """Das Profil („Profil speichern“) überträgt weiter nur Akzent und Farbe, nicht Glas oder Hintergrund."""
        zeile = next(z for z in lesen("app.js").splitlines() if 'profilSenden("/profile"' in z)
        self.assertNotRegex(zeile, r"glas|hintergrund")

    def test_nur_ueber_speicher_gelesen(self):
        """Die Schlüssel kommen nur in darstellung.js und auf der Seite Aussehen vor."""
        for wurzel, _, dateien in os.walk(WEB):
            for d in dateien:
                if d.endswith(".js") and d not in ("darstellung.js", "einstellungen_aussehen.js"):
                    with open(os.path.join(wurzel, d), encoding="utf-8") as f:
                        with self.subTest(datei=d):
                            self.assertNotRegex(f.read(), r"ho_glas|ho_hintergrund")


class HilfeUndPruefung(unittest.TestCase):
    """Hilfe nennt beide Wahlen; die Design-Prüfung hat Zustände für Glas aus und die Auswahl Hintergrund."""

    def test_hilfe_nennt_glaseffekt_und_hintergruende(self):
        """Thema „aussehen“: Glaseffekt mit An/Aus (seit 29.11.2026) und Hintergrund mit Verlauf, Aurora, Uni; kein Raster."""
        thema = re.search(r"\n\s*aussehen: \{(.*?)\},\n", lesen("app.js"), re.S).group(1)
        self.assertIn("Glaseffekt (An, Aus)", thema)
        self.assertIn("Hintergrund (Verlauf, Aurora, Uni)", thema)
        self.assertNotIn("Raster", thema)

    def test_pruefzustaende_vorhanden(self):
        """einstellungen/aussehen-glas-aus und -hintergrund sowie je Hintergrund ein Zustand für start und monat."""
        with open(os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende", "einstellungen.mjs"), encoding="utf-8") as f:
            text = f.read()
        for name in ("einstellungen/aussehen-glas-aus", "einstellungen/aussehen-hintergrund"):
            with self.subTest(zustand=name):
                self.assertIn(f'["{name}", "einstellungen/aussehen"', text)
        with open(os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende", "gemeinsam.mjs"), encoding="utf-8") as f:
            self.assertIn('["verlauf", "uni"].map(h => [`${seite}/hintergrund-${h}`', f.read())


if __name__ == "__main__":
    unittest.main()
