# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu W0 (Plan 08.12.2026, Welle 0): Ganzseitenbild der Design-Prüfung ohne captureBeyondViewport, unabhängig vom bauenden Team.

Geprüft wird das echte aufnehmen() aus werkzeuge/pruefen/pruef_design.mjs in einem echten Chrome ohne Fenster, auf einer kleinen Messseite
(nicht der App): Der Harness zieht aufnehmen() und IN_DER_SEITE mit allem, was sie brauchen, aus dem Quelltext (Deklarationen auf oberster
Ebene, Nebenwirkungen wie Chrome-Start und Ordner abgeschaltet) und ersetzt nur cdp() durch eine mitschreibende Fassung. So bleiben die Tests
grün oder rot nach dem Verhalten, nicht nach Namen im Quelltext.

Messseite: oben ein Block mit 100vh (blau), einer mit calc(50vh - 100px) (cyan) und einer mit min-height:25vh (orange), wie die vh-Formen
in app/web (height, calc, min-height), darunter Inhalt (grün), unten eine Endmarke (magenta) und Platz; dazu eine feste Seitenleiste über
die ganze Fensterhöhe (rot, wie #seite) und eine feste Leiste unten (gelb, wie #nav am Handy).

Erwartet für jedes Ganzseitenbild (kein Ausschnitt, nicht nur der sichtbare Teil), an allen Breiten, nicht nur an den Gate-Breiten:
- keine Aufnahme mit captureBeyondViewport, genau eine Aufnahme je Bild;
- Layout wie am Gerät: die vh-Blöcke sind im Bild so hoch wie am Gerät (aus der Fensterhöhe), nicht aus der Seitenhöhe gerechnet;
- die ganze Seite ist im Bild (Breite = Fenster, Höhe = Seitenhöhe, Endmarke unten), die Seitenleiste reicht bis zum Seitenende,
  die feste Leiste unten steht genau einmal im Bild (nicht gestreckt, nicht doppelt);
- danach (auch wenn die Aufnahme scheitert) hat das Fenster wieder die Maße des Geräts;
- drei Aufnahmen hintereinander sind byte-gleich (Akzeptanz W0 im Kleinen).
Grenzfälle: Seite kürzer als das Fenster (Überhang 0), sehr hohe Seite über BILD_HOEHE_MAX, Wiki-Ausschnitt (bleibt wie er ist: kein
Umstellen des Fensters, Aufnahme mit clip), nur sichtbarer Teil (sicht) ohne Umstellen des Fensters."""
import json
import os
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
LAUF_GRENZE = 300                      # s für den ganzen Harness (Chrome-Start, 10 Fälle, je bis zu drei Bilder)
VH_SPIEL = 2                           # px: Kante eines Farbblocks im JPEG (Qualität 55) darf so weit verwischen
HOEHE_SPIEL = 2                        # px: Bildhöhe gegen Seitenhöhe (Rundung von scrollHeight)
CALC_VH, CALC_ABZUG, MIN_VH = 50, 100, 25    # #calc: height calc(50vh - 100px), #mind: min-height 25vh
LEISTE_ANTEIL = 0.98                   # Anteil der Bildhöhe, den die rote Seitenleiste mindestens deckt
INHALT = 1500                          # px Inhalt unter dem 100vh-Block
RIESIG = 20000                         # px Inhalt: Seite über BILD_HOEHE_MAX (16000)
KURZ = 200                             # px Inhalt ohne 100vh-Block: Seite kürzer als jedes Fenster
ENDE, PLATZ, UNTEN = 20, 40, 30        # px: Endmarke, Platz darunter (für die feste Leiste), Höhe der festen Leiste unten
BLATT, BLATT_X_UNTEN, BLATT_X_MITTE = 40, 100, 160   # px: Höhe der Blätter (wie #blatt .inh) und ihr linker Rand im Bild
POP, POP_X = 40, 240                   # px: Höhe des offenen Popovers (wie .hilfe-pop, mittig) und sein linker Rand im Bild
POP_VOLL_X = 300                       # px: linker Rand des Popovers über die ganze Fensterhöhe (Inhalt unten, oliv)
VOLL_IMP_X, VOLL_IMP_POLSTER = 205, 40  # px: festes Element über die volle Höhe mit padding-bottom und !important im Stylesheet (navy)
VOLL_VH_X = 350                        # px: festes Element mit height 100vh statt inset (Inhalt unten, grau)

# Fälle: Name des Bildes (wie <Kombination>--<Zustand>.jpg), Fenster, Art der Seite und der Aufnahme. Gate-Breiten (390, 1920) und gewöhnliche (375, 1280).
GANZ = {"handy-375-dunkel--probe.jpg": (375, 812, True), "web-1280-hell--probe.jpg": (1280, 900, False),
        "handy-390-hell--probe.jpg": (390, 812, True), "web-1920-dunkel--probe.jpg": (1920, 900, False)}
FAELLE = ([{"name": n, "breite": b, "hoehe": h, "mobil": m, "seite": "voll", "art": "ganz", "mal": 3} for n, (b, h, m) in GANZ.items()]
          + [{"name": "handy-375-hell--kurz.jpg", "breite": 375, "hoehe": 812, "mobil": True, "seite": "kurz", "art": "ganz", "mal": 1},
             {"name": "handy-390-hell--riesig.jpg", "breite": 390, "hoehe": 812, "mobil": True, "seite": "riesig", "art": "ganz", "mal": 1},
             {"name": "handy-390-dunkel--start--wiki-probe.jpg", "breite": 390, "hoehe": 812, "mobil": True, "seite": "voll", "art": "wiki", "mal": 1},
             {"name": "handy-375-dunkel--probe sicht", "breite": 375, "hoehe": 812, "mobil": True, "seite": "voll", "art": "sicht", "mal": 1},
             {"name": "handy-390-hell--fehler.jpg", "breite": 390, "hoehe": 812, "mobil": True, "seite": "voll", "art": "fehler", "mal": 1},
             {"name": "web-1280-hell--fehler.jpg", "breite": 1280, "hoehe": 900, "mobil": False, "seite": "voll", "art": "fehler", "mal": 1}])

# Node-Harness: zieht aufnehmen() und IN_DER_SEITE samt Abhängigkeiten aus pruef_design.mjs, startet Chrome, nimmt jeden Fall auf, misst die Bilder
# in der Seite (Canvas) und schreibt das Ergebnis als JSON. Argumente: pruef_design.mjs, Chrome, Arbeitsordner, Fälle (JSON), --gate-bilder (wie im Gate).
HARNESS = r"""
import {readFileSync, writeFileSync, rmSync} from "node:fs";
import {spawn} from "node:child_process";
import {join, dirname, resolve} from "node:path";
import {pathToFileURL} from "node:url";
const [MJS, BROWSER, ORDNER, FAELLE_JSON] = process.argv.slice(2);
const FAELLE = JSON.parse(readFileSync(FAELLE_JSON, "utf-8"));
const ID = /[\p{L}_$][\p{L}\p{N}_$]*/gu;
const GESTELLT = new Set(["cdp", "js", "fenster", "unruheBelegen", "ws", "verbinden"]);
const NEBENWIRKUNG = /\b(spawn|spawnSync|mkdirSync|openSync|mkdtempSync|rmSync|writeFileSync|konfigFehler)\s*\(/;

// ---- Auszug aus pruef_design.mjs
const quelle = readFileSync(MJS, "utf-8"), zeilen = quelle.split("\n"), mjsUrl = pathToFileURL(resolve(MJS)).href;
const kompiliert = t => { try { new Function(t.replace(/import\.meta/g, "__im")); return true; } catch { return false; } };
const KOPF = /^(?:export\s+)?(async\s+function\*?|function\*?|class|const|let|var)\s+([\p{L}_$][\p{L}\p{N}_$]*)/u;
const decls = [], name2decl = new Map(), importe = [];
for (let i = 0; i < zeilen.length; i++) {
  if (/^import\s/.test(zeilen[i])) {
    importe.push(zeilen[i].replace(/from\s+"(\.[^"]+)"/, (_, p) => `from "${new URL(p, mjsUrl).href}"`)); continue; }
  const m = KOPF.exec(zeilen[i]); if (!m) continue;
  let j = i, text = zeilen[i];
  while (!kompiliert(text) && j + 1 < zeilen.length) text += "\n" + zeilen[++j];
  const art = m[1], namen = [m[2]];
  if (/^(const|let|var)$/.test(art)) for (const t of text.matchAll(/,\s*([\p{L}_$][\p{L}\p{N}_$]*)\s*=(?![=>])/gu)) namen.push(t[1]);
  const d = {i, text, art, namen: namen.filter(n => !name2decl.has(n))};
  decls.push(d); d.namen.forEach(n => name2decl.set(n, d)); i = j;
}
const genommen = new Set(), offen = ["aufnehmen", "IN_DER_SEITE", "BILD_HOEHE_MAX"];
while (offen.length) {
  const n = offen.pop(); if (GESTELLT.has(n)) continue;
  const d = name2decl.get(n); if (!d || genommen.has(d)) continue;
  genommen.add(d);
  if (!(/^(const|let|var)$/.test(d.art) && NEBENWIRKUNG.test(d.text))) for (const t of d.text.match(ID) || []) offen.push(t);
}
// Abgeschaltet: Werte mit Nebenwirkung und (bis nichts mehr dazukommt) Werte, die aus abgeschalteten berechnet werden
const wert = d => /^(const|let|var)$/.test(d.art), aus = new Set(decls.filter(d => genommen.has(d) && wert(d) && NEBENWIRKUNG.test(d.text)));
for (let mehr = true; mehr;) { mehr = false;
  const ausNamen = new Set([...aus].flatMap(d => d.namen));
  for (const d of genommen) if (wert(d) && !aus.has(d) && (d.text.match(ID) || []).some(t => ausNamen.has(t) && !d.namen.includes(t))) { aus.add(d); mehr = true; } }
const teile = decls.filter(d => genommen.has(d)).map(d => aus.has(d) ? `let ${d.namen.join(", ")};` : d.text.replace(/import\.meta\.url/g, JSON.stringify(mjsUrl)));
const vorspann = `
export let __cdp = null; export const cdpSetzen = f => { __cdp = f; };
const cdp = (m, p = {}) => __cdp(m, p);
async function js(text) {
  const r = await cdp("Runtime.evaluate", {expression: "(async () => { " + text + " })()", awaitPromise: true, returnByValue: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description?.split("\\n")[0] || r.exceptionDetails.text);
  return r.result.value;
}
export let fenster = null; export const fensterSetzen = f => { fenster = f; };
const unruheBelegen = async () => {};
`;
const auszug = join(ORDNER, "auszug.mjs");
writeFileSync(auszug, importe.join("\n") + "\n" + vorspann + teile.join("\n") + "\nexport {aufnehmen, IN_DER_SEITE, BILD_HOEHE_MAX};\n");
const A = await import(pathToFileURL(auszug).href);

// ---- Chrome
const warte = ms => new Promise(r => setTimeout(r, ms));
const profil = join(ORDNER, "profil");
const chrome = spawn(BROWSER, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profil}`, "--no-first-run", "--hide-scrollbars", "about:blank"], {stdio: "ignore"});
let ws, nr = 0; const warten = new Map();
const roh = (method, params = {}) => new Promise((ok, nein) => {
  const id = ++nr, zeit = setTimeout(() => { warten.delete(id); nein(new Error("Chrome antwortet nicht: " + method)); }, 60000);
  warten.set(id, {ok: w => { clearTimeout(zeit); ok(w); }, nein: f => { clearTimeout(zeit); nein(f); }});
  ws.send(JSON.stringify({id, method, params}));
});
let protokoll = [], scheitern = false;
A.cdpSetzen(async (method, params) => {
  if (method !== "Runtime.evaluate") protokoll.push({method, params: {...params, clip: params.clip ? "ja" : undefined}});
  if (method === "Page.captureScreenshot" && scheitern) { scheitern = false; throw new Error("Testfehler Aufnahme"); }
  return roh(method, params);
});
async function seiteJs(text) {
  const r = await roh("Runtime.evaluate", {expression: "(async () => { " + text + " })()", awaitPromise: true, returnByValue: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description?.split("\n")[0] || r.exceptionDetails.text);
  return r.result.value;
}
const ergebnis = {faelle: {}};
try {
  for (let i = 0; i < 60 && !ws; i++) {
    try {
      const port = readFileSync(join(profil, "DevToolsActivePort"), "utf-8").split("\n")[0];
      const tab = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page");
      if (tab) { const w = new WebSocket(tab.webSocketDebuggerUrl); await new Promise((ok, nein) => { w.onopen = ok; w.onerror = nein; }); ws = w; }
    } catch { /* Chrome startet noch */ }
    if (!ws) await warte(200);
  }
  if (!ws) throw new Error("Chrome antwortet nicht");
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { const o = warten.get(m.id); warten.delete(m.id); if (o) m.error ? o.nein(new Error(m.error.message)) : o.ok(m.result); } };
  for (const d of ["Runtime", "Page"]) await roh(d + ".enable");
  await roh("Page.addScriptToEvaluateOnNewDocument", {source: A.IN_DER_SEITE});
  await roh("Emulation.setEmulatedMedia", {features: [{name: "prefers-reduced-motion", value: "reduce"}]});
  ergebnis.bildHoeheMax = A.BILD_HOEHE_MAX;
  for (const f of FAELLE) {
    const r = ergebnis.faelle[f.name] = {bilder: [], fehler: null};
    try {
      const fenster = {width: f.breite, height: f.hoehe, screenWidth: f.breite, screenHeight: f.hoehe, deviceScaleFactor: 1, mobile: f.mobil};
      A.fensterSetzen(fenster);
      await roh("Emulation.setDeviceMetricsOverride", fenster);
      await roh("Emulation.setTouchEmulationEnabled", {enabled: f.mobil});
      const datei = join(ORDNER, `seite-${f.seite}.html`);
      await roh("Page.navigate", {url: pathToFileURL(datei).href + "?" + encodeURIComponent(f.name)});
      for (let i = 0; i < 100 && !(await seiteJs("return document.readyState === 'complete' && typeof __vorBild === 'function';").catch(() => false)); i++) await warte(50);
      r.seitenHoehe = await seiteJs("return document.documentElement.scrollHeight;");
      protokoll = [];
      for (let n = 0; n < f.mal; n++) {
        scheitern = f.art === "fehler";
        try {
          const b64 = await A.aufnehmen(55, f.art === "wiki" ? {element: "#ende", rand: 8} : null, f.name, f.art === "sicht");
          r.bilder.push(b64);
        } catch (e) { r.aufnahmeFehler = e.message; }
      }
      r.protokoll = protokoll;
      r.nachher = await seiteJs("return {innerWidth, innerHeight, hero: document.getElementById('hero')?.getBoundingClientRect().height ?? null, vollImp: document.getElementById('voll-imp').style.cssText, vollVh: document.getElementById('voll-vh').style.cssText};");
      r.gleich = r.bilder.length > 1 ? r.bilder.every(b => b === r.bilder[0]) : null;
      if (r.bilder.length) r.mass = await seiteJs(`
        const img = new Image(); img.src = "data:image/jpeg;base64,${r.bilder[0]}"; await img.decode();
        const c = new OffscreenCanvas(img.width, img.height), g = c.getContext("2d"); g.drawImage(img, 0, 0);
        const FARBEN = {cyan: [0, 255, 255], orange: [255, 128, 0], blau: [0, 0, 255], gruen: [0, 160, 0], rot: [255, 0, 0], magenta: [255, 0, 255], gelb: [255, 255, 0], weiss: [255, 255, 255], lila: [128, 0, 128], braun: [128, 64, 0], petrol: [0, 128, 128], oliv: [128, 128, 0], navy: [0, 0, 128], grau: [128, 128, 128]};
        const klasse = (r, gg, b) => { let best = "?", d0 = 9e9; for (const [n, [x, y, z]] of Object.entries(FARBEN)) { const d = Math.hypot(r - x, gg - y, b - z); if (d < d0) { d0 = d; best = n; } } return d0 < 90 ? best : "?"; };
        const spalte = x => { const d = g.getImageData(x, 0, 1, img.height).data, laeufe = [];
          for (let y = 0; y < img.height; y++) { const k = klasse(d[y * 4], d[y * 4 + 1], d[y * 4 + 2]), l = laeufe.at(-1); if (l && l[0] === k) l[2]++; else laeufe.push([k, y, 1]); }
          return laeufe; };
        return {breite: img.width, hoehe: img.height, mitte: spalte(50), leiste: spalte(20), rechts: spalte(img.width - 10), blattUnten: spalte(120), blattMitte: spalte(180), pop: spalte(260), popVoll: spalte(320), vollImp: spalte(220), vollVh: spalte(360)};`);
      r.bilder = r.bilder.map(b => b.length);
    } catch (e) { r.fehler = e.message; }
  }
} catch (e) { ergebnis.fehler = e.message; }
finally { try { ws?.close(); } catch {} const zu = new Promise(r => chrome.once("exit", r)); chrome.kill(); await Promise.race([zu, warte(5000)]); }   // erst nach dem Ende von Chrome ist das Profil löschbar
writeFileSync(join(ORDNER, "ergebnis.json"), JSON.stringify(ergebnis));
process.exit(0);
"""


def _seite(inhalt: int, hero: bool) -> str:
    """Messseite: vh-Blöcke (blau, cyan, orange; nur mit hero), Inhalt (grün), Endmarke (magenta), Platz; feste Seitenleiste (rot), feste Leiste
    unten (gelb), zwei feste Blätter über das ganze Fenster wie #blatt (Inhalt unten wie am Handy: lila, mittig wie im Web: braun) und ein offenes
    Popover ohne volle Höhe, senkrecht mittig wie .hilfe-pop (petrol), dazu eines über die ganze Fensterhöhe mit Inhalt unten (oliv)."""
    return (f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
html,body{{margin:0;background:#fff}} #hero{{height:100vh;background:rgb(0,0,255)}}
#calc{{height:calc({CALC_VH}vh - {CALC_ABZUG}px);background:rgb(0,255,255)}} #mind{{min-height:{MIN_VH}vh;background:rgb(255,128,0)}} #inhalt{{height:{inhalt}px;background:rgb(0,160,0)}}
#ende{{height:{ENDE}px;background:rgb(255,0,255)}} #platz{{height:{PLATZ}px}}
#leiste{{position:fixed;top:0;bottom:0;left:0;width:40px;background:rgb(255,0,0)}}
#unten{{position:fixed;bottom:0;left:60px;right:0;height:{UNTEN}px;background:rgb(255,255,0)}}
.blatt{{position:fixed;inset:0;display:flex;pointer-events:none}} .blatt div{{height:{BLATT}px;width:40px}}
#blatt-u{{align-items:flex-end;padding-left:{BLATT_X_UNTEN}px}} #blatt-u div{{background:rgb(128,0,128)}}
#blatt-m{{align-items:center;padding-left:{BLATT_X_MITTE}px}} #blatt-m div{{background:rgb(128,64,0)}}
#pop{{position:fixed;inset:0 auto 0 {POP_X}px;margin:auto 0;width:40px;height:{POP}px;border:0;padding:0;background:rgb(0,128,128)}}
#pop-voll{{position:fixed;inset:0 auto 0 {POP_VOLL_X}px;margin:0;width:40px;height:auto;border:0;padding:0;display:flex;align-items:flex-end;background:transparent}}
#pop-voll div{{height:{BLATT}px;width:40px;background:rgb(128,128,0)}}
#voll-imp{{position:fixed;inset:0 auto 0 {VOLL_IMP_X}px;width:30px;box-sizing:border-box;display:flex;align-items:flex-end;padding-bottom:{VOLL_IMP_POLSTER}px!important}}
#voll-vh{{position:fixed;top:0;left:{VOLL_VH_X}px;width:20px;height:100vh;box-sizing:border-box;display:flex;align-items:flex-end}}
#voll-imp div{{height:{BLATT}px;width:30px;background:rgb(0,0,128)}} #voll-vh div{{height:{BLATT}px;width:20px;background:rgb(128,128,128)}}
</style></head><body>{'<div id="hero"></div><div id="calc"></div><div id="mind"></div>' if hero else ''}<div id="inhalt"></div><div id="ende"></div><div id="platz"></div>
<div id="leiste"></div><div id="unten"></div><div class="blatt" id="blatt-u"><div></div></div><div class="blatt" id="blatt-m"><div></div></div>
<div id="voll-imp"><div></div></div><div id="voll-vh"><div></div></div>
<div id="pop" popover="manual"></div><div id="pop-voll" popover="manual"><div></div></div>
<script>for (const id of ["pop", "pop-voll"]) document.getElementById(id).showPopover()</script></body></html>""")


def _laeufe(laeufe: list, farbe: str) -> list:
    """Läufe [klasse, start, länge] einer Bildspalte mit dieser Farbe."""
    return [lauf for lauf in laeufe if lauf[0] == farbe]


@unittest.skipUnless(BROWSER and NODE and os.path.exists(MJS), "nur im Quellprojekt mit Node und Chrome")
class GanzseitenbildOhneUeberhang(unittest.TestCase):
    """W0: aufnehmen() im echten Chrome auf der Messseite (siehe Modul-Docstring)."""

    @classmethod
    def setUpClass(cls):
        """Startet den Harness einmal für alle Fälle (wie im Gate mit --gate-bilder) und liest das Ergebnis."""
        cls.ordner = tempfile.mkdtemp(prefix="gegen-ganzseite-")
        cls.addClassCleanup(shutil.rmtree, cls.ordner, ignore_errors=True)   # auch wenn setUpClass scheitert
        for name, (inhalt, hero) in {"voll": (INHALT, True), "kurz": (KURZ, False), "riesig": (RIESIG, True)}.items():
            with open(os.path.join(cls.ordner, f"seite-{name}.html"), "w", encoding="utf-8") as f:
                f.write(_seite(inhalt, hero))
        harness, faelle = os.path.join(cls.ordner, "harness.mjs"), os.path.join(cls.ordner, "faelle.json")
        with open(harness, "w", encoding="utf-8") as f:
            f.write(HARNESS)
        with open(faelle, "w", encoding="utf-8") as f:
            json.dump(FAELLE, f)
        lauf = subprocess.run([NODE, harness, os.path.abspath(MJS), BROWSER, cls.ordner, faelle, "--gate-bilder"],
                              capture_output=True, text=True, encoding="utf-8", timeout=LAUF_GRENZE)
        cls.stderr = lauf.stderr                                    # Warnungen von aufnehmen() (console.warn)
        pfad = os.path.join(cls.ordner, "ergebnis.json")
        if not os.path.exists(pfad):
            raise AssertionError(f"Harness ohne Ergebnis (Rückgabe {lauf.returncode}): {lauf.stderr[-2000:]}")
        with open(pfad, encoding="utf-8") as f:
            cls.erg = json.load(f)
        if cls.erg.get("fehler"):
            raise AssertionError("Harness: " + cls.erg["fehler"])

    def fall(self, name: str) -> dict:
        """Ergebnis des Falls name; ein Fehler im Harness macht den Test rot."""
        r = self.erg["faelle"][name]
        self.assertIsNone(r.get("fehler"), f"{name}: {r.get('fehler')}")
        return r

    def aufnahmen(self, r: dict) -> list:
        """Parameter aller Page.captureScreenshot eines Falls."""
        return [p["params"] for p in r["protokoll"] if p["method"] == "Page.captureScreenshot"]

    def fenster_wechsel(self, r: dict) -> list:
        """Parameter aller Emulation.setDeviceMetricsOverride während der Aufnahme eines Falls."""
        return [p["params"] for p in r["protokoll"] if p["method"] == "Emulation.setDeviceMetricsOverride"]

    def test_kein_capture_beyond_viewport(self):
        """Kein Ganzseitenbild mit captureBeyondViewport, an allen Breiten (bisher nur an den Gate-Breiten: 375 und 1280 px rot)."""
        for name in GANZ:
            with self.subTest(name):
                self.assertEqual([p for p in self.aufnahmen(self.fall(name)) if p.get("captureBeyondViewport")], [])

    def test_ein_bild_je_aufnahme(self):
        """Ganzseitenbild: genau eine Aufnahme in Chrome je aufnehmen() (ein Bild, kein bisGleich)."""
        for name in GANZ:
            with self.subTest(name):
                r = self.fall(name)
                self.assertEqual(len(self.aufnahmen(r)), len(r["bilder"]))

    def test_vh_wie_am_geraet(self):
        """Die vh-Blöcke (height 100vh, calc(50vh - 100px), min-height 25vh) sind im Bild so hoch wie am Gerät, nicht aus der verlängerten Seite gerechnet."""
        for name, (_, hoehe, _) in GANZ.items():
            soll = {"blau": hoehe, "cyan": hoehe * CALC_VH // 100 - CALC_ABZUG, "orange": hoehe * MIN_VH // 100}
            mitte = self.fall(name)["mass"]["mitte"]
            for farbe, px in soll.items():
                with self.subTest(name, block=farbe):
                    lauf = _laeufe(mitte, farbe)
                    self.assertEqual(len(lauf), 1, lauf)
                    self.assertLessEqual(abs(lauf[0][2] - px), VH_SPIEL, f"{farbe} im Bild {lauf[0][2]} px statt {px}")
                    self.assertEqual(_laeufe(mitte, "blau")[0][1], 0)

    def test_ganze_seite_im_bild(self):
        """Breite = Fenster, Höhe = Seitenhöhe am Gerät, Endmarke im Bild unter dem Inhalt."""
        for name, (breite, hoehe, _) in GANZ.items():
            with self.subTest(name):
                m = self.fall(name)["mass"]
                self.assertEqual(m["breite"], breite)
                seite = hoehe + hoehe * CALC_VH // 100 - CALC_ABZUG + hoehe * MIN_VH // 100 + INHALT + ENDE + PLATZ
                self.assertLessEqual(abs(m["hoehe"] - seite), HOEHE_SPIEL, m["hoehe"])
                self.assertEqual(len(_laeufe(m["mitte"], "magenta")), 1)
                self.assertGreaterEqual(_laeufe(m["mitte"], "gruen")[0][2], INHALT - VH_SPIEL)

    def test_seitenleiste_bis_zum_ende(self):
        """Die feste Seitenleiste über die ganze Fensterhöhe reicht im Bild bis zum Seitenende (Prüfbefund 24.11.2026)."""
        for name in GANZ:
            with self.subTest(name):
                m = self.fall(name)["mass"]
                rot = sum(lauf[2] for lauf in _laeufe(m["leiste"], "rot"))
                self.assertGreaterEqual(rot / m["hoehe"], LEISTE_ANTEIL)

    def test_feste_leiste_unten_genau_einmal(self):
        """Die feste Leiste unten (wie #nav) steht genau einmal im Bild, in ihrer Höhe (nicht gestreckt, nicht doppelt)."""
        for name in GANZ:
            with self.subTest(name):
                gelb = _laeufe(self.fall(name)["mass"]["rechts"], "gelb")
                self.assertEqual(len(gelb), 1, gelb)
                self.assertLessEqual(abs(gelb[0][2] - UNTEN), VH_SPIEL)

    def test_fenster_danach_wie_geraet(self):
        """Nach dem Bild hat das Fenster wieder die Maße des Geräts, die Seite rechnet 100vh wieder mit der Gerätehöhe."""
        for name, (breite, hoehe, _) in GANZ.items():
            with self.subTest(name):
                n = self.fall(name)["nachher"]
                self.assertEqual((n["innerWidth"], n["innerHeight"]), (breite, hoehe))
                self.assertEqual(round(n["hero"]), hoehe)

    def lage_wie_am_geraet(self, name: str, hoehe: int, faelle: tuple):
        """Prüft je (Spalte, Farbe, Oberkante am Gerät): Der längste Lauf dieser Farbe im Bild beginnt dort (JPEG-Kanten geben 1-px-Läufe)."""
        m = self.fall(name)["mass"]
        for spalte, farbe, oben in faelle:
            with self.subTest(name, farbe=farbe):
                lauf = max(_laeufe(m[spalte], farbe), key=lambda lauf: lauf[2], default=None)
                self.assertIsNotNone(lauf, m[spalte])
                self.assertLessEqual(abs(lauf[1] - oben), VH_SPIEL, f"{farbe} beginnt bei {lauf[1]} px statt {oben} (Fenster {hoehe} px)")

    def test_blatt_inhalt_wie_am_geraet(self):
        """Feste Elemente über das ganze Fenster (#blatt, Seitenleiste) halten ihren Inhalt an der Stelle wie am Gerät: Blatt unten (flex-end)
        endet an der Gerätehöhe, Blatt mittig (center) steht in der Mitte der Gerätehöhe, nicht der Seitenhöhe (Prüfbefund Runde 1, 09.12.2026)."""
        for name, (_, hoehe, _) in GANZ.items():
            self.lage_wie_am_geraet(name, hoehe, (("blattUnten", "lila", hoehe - BLATT), ("blattMitte", "braun", (hoehe - BLATT) // 2)))

    def test_popover_mittig_wie_am_geraet(self):
        """Ein offenes Popover ohne volle Höhe (wie .hilfe-pop: inset 0, margin auto) steht in der Mitte des Bildschirms wie am Gerät,
        nicht in der Mitte der ganzen Seite (Prüfbefund Runde 2, 09.12.2026)."""
        for name, (_, hoehe, _) in GANZ.items():
            self.lage_wie_am_geraet(name, hoehe, (("pop", "petrol", (hoehe - POP) // 2), ("popVoll", "oliv", hoehe - BLATT)))

    def test_volle_hoehe_mit_vh_wie_am_geraet(self):
        """Feste Elemente über die volle Höhe halten ihren Inhalt wie am Gerät (Prüfbefund Runde 3, 09.12.2026): padding-bottom mit !important im
        Stylesheet (navy: das Polster braucht selbst !important, sonst gewinnt die Regel) und height 100vh statt inset (grau: festgeschrieben, wächst
        nicht mit, kein Polster, sonst fällt sein Inhalt zusammen). Danach stehen ihre Inline-Stile wieder wie vorher (leer).
        Mit vh statt px im Polster bliebe navy auch ohne !important grün: hoeheFestschreiben setzt es vorher inline mit !important, und Chrome lässt
        einen überschriebenen Inline-Wert dann weiter gewinnen (gemessen 09.12.2026); das hängt an Chrome, nicht an der Regel."""
        for name, (_, hoehe, _) in GANZ.items():
            self.lage_wie_am_geraet(name, hoehe, (("vollImp", "navy", hoehe - VOLL_IMP_POLSTER - BLATT), ("vollVh", "grau", hoehe - BLATT)))
            with self.subTest(name, nachher="inline"):
                n = self.fall(name)["nachher"]
                self.assertEqual((n["vollImp"], n["vollVh"]), ("", ""))

    def test_drei_aufnahmen_byte_gleich(self):
        """Akzeptanz W0 im Kleinen: drei Ganzseitenbilder hintereinander derselben Seite sind byte-gleich."""
        for name in GANZ:
            with self.subTest(name):
                r = self.fall(name)
                self.assertEqual(len(r["bilder"]), 3, r.get("aufnahmeFehler"))
                self.assertTrue(r["gleich"])

    def test_kurze_seite(self):
        """Grenzfall Überhang 0: Seite kürzer als das Fenster: Bild in Fenstergröße, Fenster nie kleiner als das Gerät, danach wie vorher."""
        r = self.fall("handy-375-hell--kurz.jpg")
        self.assertEqual((r["mass"]["breite"], r["mass"]["hoehe"]), (375, 812))
        for p in self.fenster_wechsel(r):
            self.assertGreaterEqual(p.get("height", 812), 812)
        self.assertEqual((r["nachher"]["innerWidth"], r["nachher"]["innerHeight"]), (375, 812))
        self.assertEqual([p for p in self.aufnahmen(r) if p.get("captureBeyondViewport")], [])

    def test_sehr_hohe_seite(self):
        """Grenzfall über BILD_HOEHE_MAX: Es kommt ein Bild, oben der 100vh-Block in Gerätehöhe, danach hat das Fenster wieder Gerätemaß.
        Fenster höchstens BILD_HOEHE_MAX: Ein höheres zeichnet Chrome ab 16384 px nicht weiter, sondern wiederholt den Seitenanfang (gemessen
        09.12.2026: 100vh-Block noch einmal bei 16384 px). Im Bild (erste Kachel) darf der Anfang darum nur einmal stehen. Seit den Kacheln
        (09.12.2026) keine Warnung „nur die oberen … geprüft“ mehr: Die weiteren Kacheln nimmt messen() auf."""
        r = self.fall("handy-390-hell--riesig.jpg")
        self.assertEqual(len(r["bilder"]), 1, r.get("aufnahmeFehler"))
        blau = _laeufe(r["mass"]["mitte"], "blau")
        self.assertEqual(len(blau), 1, blau)
        self.assertEqual(blau[0][1], 0)
        self.assertLessEqual(abs(blau[0][2] - 812), VH_SPIEL)
        self.assertGreater(r["seitenHoehe"], self.erg["bildHoeheMax"])
        self.assertEqual(r["mass"]["hoehe"], self.erg["bildHoeheMax"])
        self.assertNotIn("nur die oberen", self.stderr)
        self.assertEqual((r["nachher"]["innerWidth"], r["nachher"]["innerHeight"]), (390, 812))
        # Polster fester Elemente nur um den Überhang des Fensters, nicht der ganzen Seite: sonst fällt ihr Inhalt zusammen (Prüfbefund Runde 2)
        self.assertGreaterEqual(sum(lauf[2] for lauf in _laeufe(r["mass"]["leiste"], "rot")) / r["mass"]["hoehe"], LEISTE_ANTEIL)
        self.lage_wie_am_geraet("handy-390-hell--riesig.jpg", 812, (("blattUnten", "lila", 812 - BLATT), ("blattMitte", "braun", (812 - BLATT) // 2),
                                                                    ("pop", "petrol", (812 - POP) // 2)))

    def test_wiki_ausschnitt_unveraendert(self):
        """Wiki-Ausschnitt bleibt, wie er ist: Aufnahme mit clip, das Fenster wird dafür nicht umgestellt, und das Bild zeigt das Element, auch
        wenn es weit unter dem ersten Bildschirm liegt (Endmarke bei etwa 2900 px, Fenster 812 px): klein, mit der Endmarke, ohne leere Fläche."""
        r = self.fall("handy-390-dunkel--start--wiki-probe.jpg")
        self.assertTrue(r["bilder"], r.get("aufnahmeFehler"))
        m = r["mass"]
        self.assertLessEqual(m["breite"], 390)
        self.assertLess(m["hoehe"], 812)
        self.assertEqual(len(_laeufe(m["mitte"], "magenta")), 1, m["mitte"])
        self.assertTrue(all(p.get("clip") == "ja" for p in self.aufnahmen(r)))
        self.assertEqual(self.fenster_wechsel(r), [])

    def test_sicht_ohne_umstellen(self):
        """Nur der sichtbare Teil (sicht): ohne captureBeyondViewport, ohne Umstellen des Fensters, Bild in Fenstergröße."""
        r = self.fall("handy-375-dunkel--probe sicht")
        self.assertEqual(self.fenster_wechsel(r), [])
        self.assertEqual([p for p in self.aufnahmen(r) if p.get("captureBeyondViewport")], [])
        self.assertEqual((r["mass"]["breite"], r["mass"]["hoehe"]), (375, 812))

    def test_fenster_zurueck_nach_fehler(self):
        """Scheitert die Aufnahme, kommt der Fehler bei aufnehmen() an, und das Fenster hat trotzdem wieder Gerätemaß (Gate- und gewöhnliche Breite)."""
        for name, (breite, hoehe) in {"handy-390-hell--fehler.jpg": (390, 812), "web-1280-hell--fehler.jpg": (1280, 900)}.items():
            with self.subTest(name):
                r = self.fall(name)
                self.assertIn("Testfehler", r.get("aufnahmeFehler") or "")
                self.assertEqual((r["nachher"]["innerWidth"], r["nachher"]["innerHeight"]), (breite, hoehe))
                wechsel = self.fenster_wechsel(r)
                if wechsel:
                    self.assertEqual((wechsel[-1]["width"], wechsel[-1]["height"]), (breite, hoehe))


if __name__ == "__main__":
    unittest.main()
