# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 08.12.2026, W0: Ganzseitenbilder der Design-Prüfung ohne captureBeyondViewport.

Jedes Ganzseitenbild (alle Breiten, nicht mehr nur die Gate-Breiten) entsteht mit dem Fenster auf Seitenhöhe (ganzeSeite). Damit das Layout dem
Gerät entspricht, schreibt __vorBild vorher jeden Wert aus einer Regel mit vh als px bei Gerätehöhe fest (hoeheFestschreiben) und hält das
resize-Ereignis von der App fern (monatKlebt, Tastatur-Erkennung). Wiki-Ausschnitte bleiben, wie sie sind."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_pruef_design import BROWSER  # noqa: E402

MJS = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs")
NODE = shutil.which("node")
MAX = int(re.search(r"BILD_HOEHE_MAX = (\d+)", open(MJS, encoding="utf-8").read()).group(1)) if os.path.exists(MJS) else 16000
FENSTER = {"width": 390, "height": 844, "screenWidth": 390, "screenHeight": 844, "deviceScaleFactor": 1, "mobile": True}


def quelle() -> str:
    """Quelltext von pruef_design.mjs."""
    with open(MJS, encoding="utf-8") as f:
        return f.read()


def funktion(name: str) -> str:
    """Quelltext der obersten Funktion name in pruef_design.mjs (Kopfzeile bis zur nächsten Zeile, die mit „}“ beginnt); leer, wenn sie fehlt."""
    treffer = re.search(rf"^(async )?function {name}\(.*?^}}", quelle(), re.S | re.M)
    return treffer.group(0) if treffer else ""


def hilfe(kopf: str) -> str:
    """Quelltext einer Hilfe in IN_DER_SEITE (ab kopf bis zur ersten Zeile, die nur „};“ enthält)."""
    teil = quelle()[quelle().index(kopf):]
    return teil[:re.search(r"\n *\};\n", teil).start()]


def node(skript: str):
    """Führt skript in Node aus; -> JSON-Wert der letzten Ausgabezeile."""
    aus = subprocess.run([NODE, "--input-type=module", "-e", skript], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout.strip().splitlines()[-1])


def kachel_lagen(seite: int, fenster: int = 844) -> list:
    """kachelLagen(seite, BILD_HOEHE_MAX, fenster) aus pruef_design.mjs."""
    return node(f"{funktion('kachelLagen')}\nconsole.log(JSON.stringify(kachelLagen({seite}, {MAX}, {fenster})));")


@unittest.skipIf(not os.path.exists(MJS) or not NODE, "nur im Quellprojekt mit Node")
class Kacheln(unittest.TestCase):
    """Auftrag 09.12.2026: Seiten über BILD_HOEHE_MAX werden in Kacheln ganz verglichen (je Kachel ein Bild <Name>--teil<N>.jpg mit eigener Referenz)."""

    def test_kurze_seite_eine_kachel(self):
        self.assertEqual(kachel_lagen(3000), [0])
        self.assertEqual(kachel_lagen(MAX), [0])

    def test_45000_px_drei_kacheln_nichts_ungeprueft(self):
        """Jede Kachel ist BILD_HOEHE_MAX hoch; aufeinanderfolgende überlappen mindestens um die Fensterhöhe (feste Leisten oben und unten
        verdecken in jeder Kachel einen Streifen, den die Nachbarkachel frei zeigt); die letzte endet am Seitenende."""
        lagen = kachel_lagen(45000)
        self.assertEqual(len(lagen), 3)
        self.assertEqual(lagen[0], 0)
        self.assertEqual(lagen[-1] + MAX, 45000)
        for a, b in zip(lagen, lagen[1:]):
            self.assertGreaterEqual(a + MAX - b, 844)
            self.assertLess(a, b)

    def test_knapp_ueber_der_grenze(self):
        self.assertEqual(kachel_lagen(MAX + 1), [0, 1])

    def kachel_name(self, teil: int, kacheln: int) -> str:
        """kachelName("k--hilfe-aufgeklappt.jpg", teil, kacheln)."""
        return node(f"{funktion('kachelName')}\nconsole.log(JSON.stringify(kachelName('k--hilfe-aufgeklappt.jpg', {teil}, {kacheln})));")

    def test_namen(self):
        self.assertEqual(self.kachel_name(0, 1), "k--hilfe-aufgeklappt.jpg")
        self.assertEqual(self.kachel_name(0, 3), "k--hilfe-aufgeklappt--teil1.jpg")
        self.assertEqual(self.kachel_name(2, 3), "k--hilfe-aufgeklappt--teil3.jpg")

    def reste(self, kacheln: int, vorhanden: list) -> list:
        """kachelReste("k--hilfe-aufgeklappt.jpg", kacheln, vorhanden)."""
        return sorted(node(f"{funktion('kachelReste')}\nconsole.log(JSON.stringify(kachelReste('k--hilfe-aufgeklappt.jpg', {kacheln}, {json.dumps(vorhanden)})));"))

    def test_alter_einzelname_wird_aufgeraeumt(self):
        """Erneuern in Kacheln: das alte Einzelbild (Bild und Text) und Kacheln über der neuen Zahl gehen; andere Bilder, Wiki-Ausschnitte bleiben."""
        vorhanden = ["k--hilfe-aufgeklappt.jpg", "k--hilfe-aufgeklappt.txt", "k--hilfe-aufgeklappt--teil1.jpg", "k--hilfe-aufgeklappt--teil4.jpg",
                     "k--hilfe-aufgeklappt--teil4.txt", "k--hilfe-aufgeklappt--wiki-x.jpg", "k--hilfe-aufgeklappt-mehr.jpg", "k--hilfe.jpg"]
        self.assertEqual(self.reste(3, vorhanden), ["k--hilfe-aufgeklappt--teil4.jpg", "k--hilfe-aufgeklappt--teil4.txt",
                                                    "k--hilfe-aufgeklappt.jpg", "k--hilfe-aufgeklappt.txt"])

    def test_wieder_kurz_raeumt_kacheln_auf(self):
        vorhanden = ["k--hilfe-aufgeklappt.jpg", "k--hilfe-aufgeklappt--teil1.jpg", "k--hilfe-aufgeklappt--teil1.txt", "k--hilfe-aufgeklappt--teil2.jpg"]
        self.assertEqual(self.reste(1, vorhanden), ["k--hilfe-aufgeklappt--teil1.jpg", "k--hilfe-aufgeklappt--teil1.txt", "k--hilfe-aufgeklappt--teil2.jpg"])

    def test_messen_vergleicht_jede_kachel(self):
        """messen: Bildteil je Kachel (kachel, kacheln) mit kachelName; Erneuern und angelegte Gate-Referenz räumen über referenzSchreiben auf;
        keine Warnung „nur die oberen … geprüft“ mehr, kein stilles Kappen (zuGross)."""
        self.assertIn("kachelMessen(", funktion("messen"))
        self.assertIn("kachelName(", funktion("kachelMessen"))
        self.assertIn("referenzSchreiben(", funktion("kachelMessen"))
        self.assertIn("referenzSchreiben(", funktion("referenzFehlt"))
        self.assertIn("kachelReste(", funktion("referenzSchreiben"))
        self.assertNotIn("nur die oberen", quelle())
        self.assertNotIn("zuGross", quelle())

    @unittest.skipUnless(os.path.isfile(os.path.join(HIER, "..", "pruef_design.py")), "pruef_design.py kommt nicht in die Quelltext-Kopie")
    def test_zuordnung_kachel_zum_zustand(self):
        """pruef_design.py ordnet eine Kachel-Referenz (Bild und Text) ihrem Zustand zu wie das Einzelbild."""
        sys.path.insert(0, os.path.join(HIER, ".."))
        import pruef_design
        for endung in ("jpg", "txt"):
            self.assertEqual(pruef_design._zustand_der_referenz(f"doku/design/referenz/handy-390-hell--hilfe-aufgeklappt--teil2.{endung}"), "hilfe-aufgeklappt")

    def test_befund_bild_findet_kachel(self):
        """bildZuBefund findet zum Zustand auch die Kachel-Bilder (erste Kachel), sonst stünde beim Befund kein Bild."""
        self.assertIn("kachelName(", funktion("bildZuBefund"))

    def test_kachel_scroll_vor_der_app_verborgen(self):
        """Bildlauf zur Kachel: scroll-Ereignisse von der App fern (sonst Sprungknopf mit Übergang, unruhige Kacheln)."""
        self.assertIn("__scrollFern", funktion("ganzeSeite"))
        self.assertIn("window.__scrollFern", quelle())


@unittest.skipIf(not os.path.exists(MJS) or not NODE, "nur im Quellprojekt mit Node")
class VhInPx(unittest.TestCase):
    """vhInPx ersetzt jede Länge in vh (auch dvh, svh, lvh) durch px bei der gegebenen Fensterhöhe, alles andere bleibt."""

    def umrechnen(self, wert: str, hoehe: int) -> str:
        """vhInPx(wert, hoehe) aus pruef_design.mjs."""
        return node(f"{funktion('vhInPx')}\nconsole.log(JSON.stringify(vhInPx({json.dumps(wert)}, {hoehe})));")

    def test_einfache_laenge(self):
        self.assertEqual(self.umrechnen("100vh", 800), "800px")

    def test_in_rechnung_und_verlauf(self):
        """Verlauf (grundlage.css) und Klammer der Seitenleiste: nur die vh-Teile ändern sich."""
        self.assertEqual(self.umrechnen("min(calc(17.1vw + 47vh),50%)", 800), "min(calc(17.1vw + 376px),50%)")
        self.assertEqual(self.umrechnen("round(up,clamp(8px,1.6vh,22px),1px)", 1000), "round(up,clamp(8px,16px,22px),1px)")

    def test_dynamische_einheiten_und_negativ(self):
        self.assertEqual(self.umrechnen("50dvh -2svh 10lvh", 800), "400px -16px 80px")

    def test_ohne_vh_unveraendert(self):
        """0 vh, andere Einheiten und Namen mit „vh“ ohne Zahl davor bleiben."""
        self.assertEqual(self.umrechnen("calc(10px + 2vw) var(--vh-x)", 800), "calc(10px + 2vw) var(--vh-x)")
        self.assertEqual(self.umrechnen("0vh", 800), "0px")


@unittest.skipIf(not os.path.exists(MJS) or not NODE, "nur im Quellprojekt mit Node")
class GanzeSeite(unittest.TestCase):
    """ganzeSeite: Fenster auf Seitenhöhe (höchstens BILD_HOEHE_MAX), ein Bild, danach wieder das Fenster der Kombination, auch nach einem Fehler."""

    def lauf(self, hoehe: int, fehler: bool = False, teil: int = 0) -> list:
        """ganzeSeite mit Schein-cdp und Schein-js (Seite hoehe px hoch, Kachel teil); -> Protokoll der Aufrufe, am Ende ["kacheln", Zahl].
        Bildlauf im Protokoll als ["scroll", y] (Schein-js liefert y als scrollY zurück)."""
        skript = f"""
const BILD_HOEHE_MAX = {MAX};
let fenster = {json.dumps(FENSTER)}, kachel = {teil}, kacheln = 1;
const protokoll = [];
const cdp = async (methode, p) => {{ protokoll.push([methode, p.height, p.screenHeight]); return {{}}; }};
const js = async code => {{ if (code.includes("scrollHeight")) return {hoehe}; const y = code.match(/scrollTo\\(0, (\\d+)\\)/);
  if (y) {{ protokoll.push(["scroll", +y[1]]); return +y[1]; }} protokoll.push(["js"]); }};
{funktion('kachelLagen')}
{funktion('ganzeSeite')}
try {{ await ganzeSeite(async () => {{ protokoll.push(["bild"]); if ({json.dumps(fehler)}) throw new Error("x"); return "b"; }}); }} catch {{ protokoll.push(["fehler"]); }}
protokoll.push(["kacheln", kacheln]);
console.log(JSON.stringify(protokoll));"""
        return node(skript)

    def test_ein_bild_auf_seitenhoehe_dann_zurueck(self):
        p = self.lauf(3000)
        self.assertEqual(p[0], ["Emulation.setDeviceMetricsOverride", 3000, 3000])
        self.assertEqual(sum(1 for z in p if z == ["bild"]), 1)
        self.assertEqual(p[-2], ["Emulation.setDeviceMetricsOverride", 844, 844])
        self.assertEqual(p[-1], ["kacheln", 1])
        self.assertNotIn("scroll", [z[0] for z in p])

    def test_kurze_seite_behaelt_fensterhoehe(self):
        self.assertEqual(self.lauf(500)[0][1], 844)

    def test_sehr_hohe_seite_in_kacheln(self):
        """Auftrag 09.12.2026: Höher als BILD_HOEHE_MAX (Chrome wiederholt darüber den Seitenanfang): Fenster BILD_HOEHE_MAX hoch, je Kachel
        ein Bildlauf an ihre Lage, danach wieder oben und das Fenster der Kombination. 45000 px: drei Kacheln."""
        lagen = kachel_lagen(45000)
        for teil, lage in enumerate(lagen):
            p = self.lauf(45000, teil=teil)
            self.assertEqual(p[0], ["Emulation.setDeviceMetricsOverride", MAX, MAX])
            self.assertEqual(p[-1], ["kacheln", 3])
            self.assertEqual([z[1] for z in p if z[0] == "scroll"], [lage, 0] if lage else [])
            self.assertLess(p.index(["bild"]), p.index(["Emulation.setDeviceMetricsOverride", 844, 844]))

    def test_kachel_fenster_zurueck_auch_nach_fehler(self):
        p = self.lauf(45000, fehler=True, teil=1)
        self.assertEqual([z[1] for z in p if z[0] == "scroll"][-1], 0)
        self.assertEqual(p[-3], ["Emulation.setDeviceMetricsOverride", 844, 844])
        self.assertEqual(p[-2], ["fehler"])

    def test_fenster_zurueck_auch_nach_fehler(self):
        p = self.lauf(3000, fehler=True)
        self.assertEqual(p[-3], ["Emulation.setDeviceMetricsOverride", 844, 844])
        self.assertEqual(p[-2], ["fehler"])


@unittest.skipIf(not os.path.exists(MJS), "nur im Quellprojekt")
class AufnahmeOhneUeberhang(unittest.TestCase):
    """aufnehmen: alle Ganzseitenbilder über ganzeSeite ohne captureBeyondViewport; Wiki-Ausschnitte (clip) und der erste Bildschirm (sicht) wie bisher."""

    def test_alle_ganzseitenbilder_ueber_ganze_seite(self):
        rumpf = funktion("aufnehmen")
        self.assertNotIn("gateBreite(name)", rumpf)
        self.assertIn("ganzeSeite(bild, name)", rumpf)
        self.assertIn("captureBeyondViewport: !!clip", rumpf)

    def test_vor_bild_schreibt_hoehe_fest_und_haelt_resize_fern(self):
        """__vorBild(fussZeigen, ganz): nur fürs Ganzseitenbild vh festschreiben und resize abfangen; festStrecken entfällt (das hohe Fenster
        streckt feste Flächen selbst). __nachBild setzt die vh-Werte vor den Schriftgrößen zurück (beide setzen font-size)."""
        vor, nach = hilfe("window.__vorBild"), hilfe("window.__nachBild")
        self.assertIn("ganz ? hoeheFestschreiben() : []", vor)
        self.assertIn('addEventListener("resize", resizeFern, true)', vor)
        self.assertNotIn("festStrecken", quelle())
        self.assertIn('removeEventListener("resize", resizeFern, true)', nach)
        self.assertLess(nach.index("__hoeheAlt"), nach.index("__vorBildAlt"))


@unittest.skipIf(not os.path.exists(MJS) or not BROWSER, "nur im Quellprojekt mit Chrome")
class HoeheFestschreibenImBrowser(unittest.TestCase):
    """hoeheFestschreiben in echtem Chrome: Werte aus Regeln mit vh stehen danach als px inline (!important), Variablen samt Verlauf ebenso;
    eine Regel in einer nicht greifenden @media-Regel ändert den Wert nicht; die Rückgabe enthält die alten Inline-Werte."""

    def test_im_browser(self):
        seite = f"""<!doctype html><html><head><style>
:root{{--v:calc(50vh + 1px)}}
#a{{min-height:100vh}}
@media (max-width:1px){{#a{{min-height:10vh}}}}
#b{{height:var(--v);margin:0}}
#c{{height:20px}}
</style></head><body><div id="a" style="color:red"></div><div id="b"></div><div id="c"></div><pre id="r"></pre><script>
{funktion('vhInPx')}
{funktion('hoeheFestschreiben')}
const alt = hoeheFestschreiben(), a = document.getElementById("a"), wurzel = document.documentElement;
document.getElementById("r").textContent = JSON.stringify({{h: innerHeight, a: a.style.getPropertyValue("min-height"), aVorrang: a.style.getPropertyPriority("min-height"),
  v: wurzel.style.getPropertyValue("--v"), c: document.getElementById("c").getAttribute("style"), alt: alt.map(x => [x[0].id || x[0].tagName, x[1], x[2]])}});
</script></body></html>"""
        with tempfile.TemporaryDirectory(dir=os.environ.get("TEMP"), ignore_cleanup_errors=True) as ordner:   # Chrome gibt sein Profil verzögert frei
            datei = os.path.join(ordner, "seite.html")
            with open(datei, "w", encoding="utf-8") as f:
                f.write(seite)
            aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--window-size=400,800", f"--user-data-dir={ordner}/profil",
                                  "--dump-dom", "file:///" + datei.replace("\\", "/")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        r = json.loads(re.search(r'<pre id="r">(.*?)</pre>', aus.stdout, re.S).group(1).replace("&quot;", '"'))
        self.assertEqual(r["a"], f"{r['h']}px")
        self.assertEqual(r["aVorrang"], "important")
        self.assertNotIn("vh", r["v"])
        self.assertIn(f"{r['h'] / 2:g}px", r["v"])
        self.assertIsNone(r["c"])
        self.assertIn(["a", "min-height", ""], r["alt"])


if __name__ == "__main__":
    unittest.main()
