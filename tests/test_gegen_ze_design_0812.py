# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Design-Optimierung B2 (Auftrag 08.12.2026, Fundliste design.md Nr. 1–11), geschrieben nur aus Auftrag und CLAUDE.md, nicht aus dem Bau.

Geprüft werden gemessene Ergebnisse, nicht der Wortlaut eines Vorschlags: Chrome ohne Fenster zeichnet index.html ohne anlauf.js (Muster
test_gegen_kacheln.py) mit allen echten Stilen und Skripten, je Fall in einem iframe der verlangten Breite (eigener Viewport, Medienabfragen wie am
Gerät). Ein Chrome-Lauf misst alle Fälle. Statisch geprüft wird nur, was der Auftrag wörtlich festlegt (Schnell-Abstand 14 px, Zahl 5, --tx-3 in
Aurora hell bleibt) und was sich in der Mini-Seite nicht zeigen lässt (Prüfwerkzeug, Zustände, Doku, Schriftskala).

Grenzfälle des Designs: Schwelle Handy/Web (900 px), 375 und 1920 px, Hell und Dunkel, 5 und 6 Schnell-Symbole (Server-Fassung zeigt zusätzlich
„Abmelden“, grundlage.js), Gleitzeit-Verlauf über den Jahreswechsel, im Jahr mit 53 KW (2026), im Schaltjahr (29.02.2028), mit 0 Minuten und leer.
Fund 11 (Übersicht 1280, erste Karte gestreckt) braucht die Antworten des Dienstes und ist hier nicht gemessen (test_gegen_kacheln.py,
Design-Lauf). Rechenkern und Routen ändern sich in B2 nicht; Tests zu JSON-Kopf, Origin und Fehlern ohne Echo gehören darum nicht hierher."""
import functools
import html
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app")]
from test_pruef_design import BROWSER  # noqa: E402
from webtext import WEB, lesen  # noqa: E402

MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
WURZEL = os.path.join(WEB, "..", "..")
ZUSTAENDE = os.path.join(WURZEL, "werkzeuge", "pruefen", "zustaende")
DOKU = os.path.join(WURZEL, "doku", "design-0812.md")

# ---- Maße aus Auftrag und CLAUDE.md
MIN_TIPP = 44                      # px Tippfläche (CLAUDE.md, gilt laut Auftrag auch im Web-Design)
TIPP_HALB = 21                     # px vom Mittelpunkt: noch innerhalb einer 44-px-Fläche (Rand 22 nicht mitgezählt)
SCHNELL_ABSTAND = 14               # px zwischen zwei Schnell-Symbolen (Auftrag Nr. 1)
SCHNELL_ZAHL = 5                   # Plätze der Schnell-Leiste (Auftrag Nr. 1)
MIN_ABSTAND_TIPPZIELE = 8          # px: darunter wirken Tippziele zusammengeklebt (Fund 1)
MIN_KARTENRAND = 4                 # px vom unteren Kartenrand (doku/design_pruefung.js, Fund „stößt“)
TOL = 0.01                         # px: Rauschen der Layout-Einheiten
TX3_AURORA_HELL = "#4f5462"        # gemessen 6,59:1, E6 erfüllt: bleibt (Auftrag)
WEB_AB = 900                       # px: ab hier Web-Design (darstellung.js weitMq)

# Fälle: Breite, Hell/Dunkel, sechstes Schnell-Symbol („Abmelden“ hinter dem Anmeldedienst)
FAELLE = {
    "375-hell": (375, False, False), "375-dunkel": (375, True, False), "390-hell": (390, False, False), "430-dunkel": (430, True, False),
    "768-hell": (768, False, False), "899-hell": (899, False, False), "900-hell": (900, False, False), "1024-hell": (1024, False, False),
    "1280-hell": (1280, False, False), "1280-dunkel": (1280, True, False), "1920-dunkel": (1920, True, False),
    "1024-sechs": (1024, False, True), "1280-sechs": (1280, False, True), "1920-sechs": (1920, True, True),
}
HOEHE = 1000
VERSUCHE = 4                       # Chrome-Läufe, bis jeder Fall gemeldet hat

# Gleitzeit-Verlauf: Antworten wie GET /gleitzeit/verlauf (nur erfundene Werte)
VERLAEUFE = {
    "jahr-53kw": {"art": "jahr", "jahr": 2026, "plus_min": 2400, "minus_min": 600,
                  "punkte": [{"datum": "2026-01-01", "saldo_min": 0}, {"datum": "2026-06-30", "saldo_min": 750}, {"datum": "2026-12-31", "saldo_min": -125}]},
    "schaltjahr": {"art": "jahr", "jahr": 2028, "plus_min": 2400, "minus_min": 600,
                   "punkte": [{"datum": "2028-02-28", "saldo_min": 59}, {"datum": "2028-02-29", "saldo_min": 61}, {"datum": "2028-03-01", "saldo_min": 1}]},
    "jahreswechsel-0min": {"art": "tag", "von": "2026-12-27", "bis": "2027-01-05", "plus_min": 0, "minus_min": 0,
                           "punkte": [{"datum": "2026-12-31", "saldo_min": 0}, {"datum": "2027-01-01", "saldo_min": 0}]},
    "leer": {"art": "jahr", "jahr": 2027, "plus_min": 2400, "minus_min": 600, "punkte": []},
}

TREIBER = r"""<script>
const __warten = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 50))));
const __r = e => { if (!e) return null; const b = e.getBoundingClientRect(), s = getComputedStyle(e);
  return {l: b.left, r: b.right, t: b.top, b: b.bottom, w: b.width, h: b.height, sichtbar: b.width > 0 && b.height > 0 && s.visibility !== "hidden" && s.display !== "none",
          radius: s.borderTopLeftRadius, schrift: s.fontSize, hoeheCss: s.height, id: e.id || e.className}; };
// Tippfläche: trifft ein Punkt TIPP_HALB px links/rechts/oben/unten der Mitte noch e (oder ein Kind, ein Pseudo-Element zählt zu e)?
const __treffer = (e, halb) => { const b = e.getBoundingClientRect(), x = (b.left + b.right) / 2, y = (b.top + b.bottom) / 2;
  return [[-halb, 0], [halb, 0], [0, -halb], [0, halb]].map(([dx, dy]) => { const p = document.elementFromPoint(x + dx, y + dy); return !!p && (p === e || e.contains(p)); }); };
(async () => {
  const fall = JSON.parse(decodeURIComponent(location.hash.slice(1))), aus = {name: fall.name};
  try {
    try { darstellung(); } catch (e) { aus.darstellung = String(e); }
    if (!document.body.dataset.design) document.body.dataset.design = innerWidth >= %(web_ab)d ? "web" : "handy";
    document.documentElement.dataset.theme = fall.dunkel ? "dark" : "light";
    aus.design = document.body.dataset.design;
    // Seitenleiste: Logo, Schnell-Symbole (5, mit „Abmelden“ 6), Seitennavigation wie anlauf.js
    for (const id of ["titel-hilfe", "sync-symbol"]) document.getElementById(id).hidden = false;
    if (fall.sechs) document.getElementById("menue").insertAdjacentHTML("beforebegin", '<button id="abmelden-knopf" class="rund leiste" type="button" aria-label="Abmelden" title="Abmelden">A</button>');
    schnellSymbole();
    document.getElementById("seitennav").innerHTML = BEREICHE.map(([b]) => navLink(b)).join("");
    // Jahr-Navigation sichtbar wie auf der Seite Jahr
    document.body.dataset.seite = "jahr";
    const jahr = document.querySelector(".jahr"); jahr.hidden = false; jahr.style.display = ""; document.getElementById("j-anzeige").textContent = "2026";
    document.getElementById("j-heute").hidden = false; document.getElementById("j-heute").textContent = "Heute";
    // Inhalt: Standardknopf und Feld, Hilfe-Knopf, Demo-Band, Gleitzeit-Verläufe, Hilfe-Karte
    const verlaeufe = %(verlaeufe)s;
    const gruppe = (id, n) => `<details class="hilfe-gruppe"><summary><h3 id="hg-${id}">Gruppe ${id}</h3><span class="hilfe-anzahl"><span aria-hidden="true">· </span>${n}<span class="sr"> Fragen</span></span></summary></details>`;
    document.getElementById("inhalt").innerHTML =
      `<div class="card" id="t-std"><h2>Prüfung</h2><div class="knoepfe"><button type="button" id="t-knopf">Stempeluhr</button></div><p>Rest im Jahr<span class="am-wort">&#8288;<button type="button" class="hilfe-knopf" id="t-hilfe" aria-label="Erklärung zu Rest">?</button></span></p>
         <label for="t-feld">Feld</label><input id="t-feld" type="text">
         <p>Rest <small>2 Tage (1 Tag = 7:48)</small></p><label for="t-text">Notiz</label><textarea id="t-text"></textarea>
         <label for="t-wahl">Wahl</label><select id="t-wahl"><option>A</option></select><input type="date" aria-label="Datum"><button type="button">Einfach</button></div>
       <div class="demo-band" id="t-band" role="status"><span><b>Demo</b></span><button type="button" id="t-band-knopf">Demo beenden</button></div>`
      + Object.entries(verlaeufe).map(([n, v]) => `<div id="gz-${n}">${gleitzeitVerlaufHtml(v)}</div>`).join("")
      + `<div class="card hilfe" id="t-hilfe-karte"><h2>Hilfe &amp; häufige Fragen</h2><div id="hilfe-liste">${gruppe("a", 3)}${gruppe("b", 2)}${gruppe("datenschutz", 1)}<p id="hilfe-leer" class="leer" role="status"></p></div></div>`;
    await __warten();
    for (const n of Object.keys(verlaeufe)) { const k = document.querySelector(`#gz-${n} > .card`); if (k?.querySelector("svg.gz-verlauf")) gzEinpassen(k, verlaeufe[n]); }
    await __warten();
    aus.schnell = [...document.querySelectorAll("#schnell > *")].map(__r).filter(x => x.sichtbar);
    aus.seite = __r(document.getElementById("seite"));
    aus.logo = __r(document.querySelector(".marke img"));
    aus.navSymbol = __r(document.querySelector("#seitennav a svg"));
    aus.tipp = {};
    for (const id of ["j-zurueck", "j-vor", "j-heute", "t-knopf", "t-feld", "t-hilfe"]) { const e = document.getElementById(id);
      aus.tipp[id] = {rect: __r(e), treffer: e && __r(e).sichtbar ? __treffer(e, %(halb)d) : null}; }
    aus.knopf = __r(document.getElementById("t-knopf")); aus.bandKnopf = __r(document.getElementById("t-band-knopf"));
    aus.gz = Object.fromEntries(Object.keys(verlaeufe).map(n => [n, {karte: __r(document.querySelector(`#gz-${n} > .card`)), bild: __r(document.querySelector(`#gz-${n} svg.gz-verlauf`))}]));
    aus.karten = [...document.querySelectorAll("#inhalt .card")].map(__r);
    aus.fuss = __r(document.querySelector("footer.fuss"));
    const hk = document.getElementById("t-hilfe-karte"), sums = hk.querySelectorAll("details.hilfe-gruppe > summary");
    aus.hilfeRest = hk.getBoundingClientRect().bottom - sums[sums.length - 1].getBoundingClientRect().bottom;
    aus.schriftBruch = [...document.querySelectorAll("body *")].filter(e => { const s = getComputedStyle(e); return s.display !== "none" && Math.abs(parseFloat(s.fontSize) - Math.round(parseFloat(s.fontSize))) > %(tol)s; })
      .map(e => `${e.tagName.toLowerCase()}${e.id ? "#" + e.id : ""}${typeof e.className === "string" && e.className ? "." + e.className.split(" ")[0] : ""} ${getComputedStyle(e).fontSize}`).slice(0, 20);
    const sprung = document.getElementById("sprung"); sprung.focus(); await __warten(); aus.sprung = __r(sprung);
  } catch (e) { aus.fehler = String(e && e.stack || e); }
  parent.postMessage(JSON.stringify(aus), "*");
})();
</script>"""

AUSSEN = """<!doctype html><html><body style="margin:0"><pre id="aus"></pre><script>
const faelle = %s, ergebnis = {};
addEventListener("message", ev => { const m = JSON.parse(ev.data); ergebnis[m.name] = m;
  document.getElementById("aus").textContent = JSON.stringify(ergebnis); });   // auch Teilergebnis: messen() nennt fehlende Fälle
for (const [name, breite, dunkel, sechs] of faelle) { const f = document.createElement("iframe");
  f.style.cssText = `border:0;display:block;width:${breite}px;height:%dpx`;
  f.src = "innen.html#" + encodeURIComponent(JSON.stringify({name, dunkel, sechs})); document.body.append(f); }
</script></body></html>"""


def _innen() -> str:
    """index.html ohne anlauf.js (startet sonst die App mit Anfragen an den Dienst), Stile und Skripte per base aus app/web, Treiber am Ende."""
    index = lesen("index.html")
    assert '<script src="anlauf.js"></script>' in index, "anlauf.js nicht mehr in index.html"
    index = index.replace('<script src="anlauf.js"></script>', "")
    index = index.replace("<head>", f'<head><base href="{pathlib.Path(WEB).resolve().as_uri()}/">', 1)
    treiber = TREIBER % {"web_ab": WEB_AB, "verlaeufe": json.dumps(VERLAEUFE), "halb": TIPP_HALB, "tol": TOL}
    return index.replace("</body>", treiber + "</body>")


@functools.lru_cache(maxsize=None)
def messen() -> dict:
    """Ein Chrome ohne Fenster misst alle FAELLE; Rückgabe: Fallname → Messung (oder {"fehler": …}). Chrome beendet --dump-dom manchmal, bevor jedes
    iframe gemeldet hat; dann bis VERSUCHE-mal neu, danach AssertionError mit den fehlenden Fällen."""
    ergebnis = {}
    for _ in range(VERSUCHE):
        ergebnis = _ein_lauf()
        if set(ergebnis) >= set(FAELLE):
            return ergebnis
    raise AssertionError(f"Messung unvollständig, es fehlen {sorted(set(FAELLE) - set(ergebnis))}")


def _ein_lauf() -> dict:
    """Ein Chrome-Lauf über alle FAELLE; Rückgabe: was bis zum Ende gemeldet wurde."""
    with tempfile.TemporaryDirectory(prefix="pruef-design0812-", ignore_cleanup_errors=True) as ordner:
        pathlib.Path(ordner, "innen.html").write_text(_innen(), encoding="utf-8")
        seite = pathlib.Path(ordner, "aussen.html")
        seite.write_text(AUSSEN % (json.dumps([[n, b, d, s] for n, (b, d, s) in FAELLE.items()]), HOEHE), encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              "--virtual-time-budget=600000", "--window-size=2000,1100", "--dump-dom", seite.as_uri()],
                             capture_output=True, text=True, encoding="utf-8", timeout=600)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    return json.loads(html.unescape(treffer.group(1))) if treffer and treffer.group(1) else {}


def fall(name: str) -> dict:
    """Messung eines Falls; AssertionError mit dem Fehler des Treibers, wenn die Seite nicht gezeichnet wurde."""
    m = messen()[name]
    if "fehler" in m:
        raise AssertionError(f"{name}: Mini-Seite nicht gezeichnet: {m['fehler'][:600]}")
    return m


def web_faelle() -> list:
    """Namen der Fälle im Web-Design (Breite ab WEB_AB)."""
    return [n for n, (b, _, _) in FAELLE.items() if b >= WEB_AB]


def bruch(x: float) -> bool:
    """Ob ein Maß abseits ganzer Pixel liegt."""
    return abs(x - round(x)) > TOL


def css(name: str) -> str:
    """Stildatei aus app/web ohne Kommentare."""
    return re.sub(r"/\*.*?\*/", "", lesen(name), flags=re.S)


def alle_css() -> dict:
    """Alle Stildateien der Oberfläche (relativer Name → Text ohne Kommentare)."""
    aus = {}
    for ordner, _, namen in os.walk(WEB):
        for n in namen:
            if n.endswith(".css"):
                rel = os.path.relpath(os.path.join(ordner, n), WEB).replace(os.sep, "/")
                aus[rel] = css(rel)
    return aus


# ---------------------------------------------------------------- Messung selbst


@MIT_CHROME
class MessungLaeuft(unittest.TestCase):
    """Jeder Fall wurde gezeichnet und im verlangten Design gemessen (sonst wären alle anderen Ergebnisse wertlos)."""

    def test_alle_faelle_gemessen(self):
        """Jeder Fall liefert ein Ergebnis ohne Fehler, Design nach der Breite (Schwelle 900 px)."""
        for name, (breite, _, _) in FAELLE.items():
            with self.subTest(fall=name):
                self.assertEqual(fall(name)["design"], "web" if breite >= WEB_AB else "handy")


# ---------------------------------------------------------------- Fund 1 und 8: Seitenleiste


class SchnellLeisteVariablen(unittest.TestCase):
    """Fund 1, wörtlich im Auftrag: --schnell-abstand 14px, --schnell-zahl 5 im Web-Design."""

    def test_abstand_und_zahl(self):
        """grundlage.css setzt im Web-Design --schnell-abstand:14px und --schnell-zahl:5."""
        text = css("grundlage.css")
        self.assertRegex(text, rf"--schnell-abstand:\s*{SCHNELL_ABSTAND}px")
        self.assertRegex(text, rf"--schnell-zahl:\s*{SCHNELL_ZAHL}\b")


@MIT_CHROME
class SchnellSymboleSeitenleiste(unittest.TestCase):
    """Fund 1: Schnell-Symbole im Web-Design mit sichtbarer Lücke, in einer Reihe, Leiste auf ganzen Pixeln, rechts kein großer Leerraum."""

    def test_luecke_14_px(self):
        """Fünf Symbole (ohne Anmeldedienst): jede Lücke genau 14 px."""
        for name in ("1024-hell", "1280-hell", "1280-dunkel", "1920-dunkel"):
            k = fall(name)["schnell"]
            with self.subTest(fall=name):
                self.assertEqual(len(k), SCHNELL_ZAHL)
                self.assertEqual([round(b["l"] - a["r"], 2) for a, b in zip(k, k[1:])], [SCHNELL_ABSTAND] * (len(k) - 1))

    def test_rechts_kein_leerer_platz(self):
        """Hinter dem letzten Symbol bleibt bis zum Innenrand der Leiste weniger als ein Symbol mit Lücke frei (vorher 47 px)."""
        for name in ("1024-hell", "1280-hell", "1920-dunkel"):
            m = fall(name)
            k, links = m["schnell"], m["schnell"][0]["l"] - m["seite"]["l"]
            frei = (m["seite"]["r"] - links) - k[-1]["r"]
            with self.subTest(fall=name, frei=frei):
                self.assertLess(frei, SCHNELL_ABSTAND)

    def test_seitenleiste_ganzzahlig(self):
        """Breite und Kanten der Seitenleiste sind ganze Pixel (Regel 02.12.2026)."""
        for name in web_faelle():
            s = fall(name)["seite"]
            with self.subTest(fall=name):
                self.assertEqual([k for k in ("l", "r", "w") if bruch(s[k])], [], s)

    def test_sechs_symbole_mit_abmelden(self):
        """Grenzfall Server-Fassung hinter dem Anmeldedienst: „Abmelden“ ist das sechste Symbol. Alle bleiben in der Leiste, in einer Reihe,
        mit mindestens 8 px Abstand, auf ganzen Pixeln."""
        for name in ("1024-sechs", "1280-sechs", "1920-sechs"):
            m = fall(name)
            k, s = m["schnell"], m["seite"]
            with self.subTest(fall=name):
                self.assertEqual(len(k), SCHNELL_ZAHL + 1)
                self.assertEqual(len({round(x["t"]) for x in k}), 1, "Symbole brechen in eine zweite Reihe um")
                self.assertTrue(all(x["l"] >= s["l"] and x["r"] <= s["r"] for x in k), "Symbol ragt aus der Seitenleiste")
                self.assertTrue(all(b["l"] - a["r"] >= MIN_ABSTAND_TIPPZIELE for a, b in zip(k, k[1:])), [round(b["l"] - a["r"], 2) for a, b in zip(k, k[1:])])
                self.assertEqual([x["id"] for x in k if bruch(x["l"]) or bruch(x["w"])], [])

    def test_symbole_44_px(self):
        """Die Schnell-Symbole bleiben 44 × 44 px."""
        for name in web_faelle():
            for k in fall(name)["schnell"]:
                with self.subTest(fall=name, knopf=k["id"]):
                    self.assertGreaterEqual(min(k["w"], k["h"]), MIN_TIPP - TOL)


@MIT_CHROME
class EineLinkeFlucht(unittest.TestCase):
    """Fund 8: Logo, Schnell-Symbole und Nav-Symbole hatten drei linke Kanten (22, 16, 30). Das Logo steht danach in einer Flucht mit einer der beiden."""

    def test_logo_in_flucht(self):
        """Linke Kante des Logos = linke Kante des ersten Schnell-Symbols oder des ersten Nav-Symbols."""
        for name in web_faelle():
            m = fall(name)
            fluchten = {round(m["schnell"][0]["l"], 2), round(m["navSymbol"]["l"], 2)}
            with self.subTest(fall=name, logo=m["logo"]["l"], fluchten=fluchten):
                self.assertIn(round(m["logo"]["l"], 2), fluchten)


class ZustandSeitenleiste(unittest.TestCase):
    """Plan B2: „3 px an der Seitenleiste“ zuerst als Zustand mit Messung in ZUSTAENDE."""

    def test_zustand_mit_messung(self):
        """Ein Zustand mit eigener Kennung zur Seitenleiste bzw. Schnell-Leiste (nicht „tag/blatt-schnellwahl“, das ist die Schnellwahl im Tag-Blatt)."""
        gefunden = []
        for n in os.listdir(ZUSTAENDE):
            if n.endswith(".mjs"):
                with open(os.path.join(ZUSTAENDE, n), encoding="utf-8") as f:
                    gefunden += re.findall(r'\[\s*"([\w-]+/[\w-]*(?:seitenleiste|schnell(?!wahl))[\w-]*)"', f.read())
        self.assertNotEqual(gefunden, [], "kein Zustand <seite>/…seitenleiste… oder …schnell… (außer Schnellwahl) in werkzeuge/pruefen/zustaende")


# ---------------------------------------------------------------- Fund 3, 4, 9: Tippflächen


@MIT_CHROME
class TippflaechenWebDesign(unittest.TestCase):
    """Fund 3 und 4: mindestens 44 px Tippfläche auch im Web-Design (CLAUDE.md gilt für Web und Handy). Gemessen wird die Trefferfläche
    (elementFromPoint 21 px um die Mitte), damit ein sichtbar kleiner Knopf mit größerer Fläche (::before) zählt."""

    def _pruefen(self, ids: tuple):
        """Für jeden Fall (Web und Handy) und jede Kennung: alle vier Punkte treffen das Element."""
        for name in FAELLE:
            for id_ in ids:
                t = fall(name)["tipp"][id_]
                with self.subTest(fall=name, element=id_, rect=t["rect"] and (round(t["rect"]["w"], 1), round(t["rect"]["h"], 1))):
                    self.assertTrue(t["rect"] and t["rect"]["sichtbar"], "nicht sichtbar")
                    self.assertEqual(t["treffer"], [True] * 4)

    def test_jahr_pfeile_und_heute(self):
        """Jahr zurück, Jahr vor, Heute (vorher 34×32 und 67×32 im Web-Design)."""
        self._pruefen(("j-zurueck", "j-vor", "j-heute"))

    def test_hilfe_knopf(self):
        """.hilfe-knopf (vorher 28×28 im Web-Design); sichtbar darf er 28 px bleiben."""
        self._pruefen(("t-hilfe",))

    def test_standardknopf_und_feld(self):
        """Standardknopf in .knoepfe und Eingabefeld (vorher 40 px im Web-Design)."""
        self._pruefen(("t-knopf", "t-feld"))


@MIT_CHROME
class Sprunglink(unittest.TestCase):
    """Fund 9: „Zum Inhalt springen“ war bei Fokus 165 × 42 px."""

    def test_mindestens_44_px_hoch(self):
        """Bei Fokus mindestens 44 px hoch, in jeder Breite."""
        for name in FAELLE:
            s = fall(name)["sprung"]
            with self.subTest(fall=name, hoehe=s["h"]):
                self.assertGreaterEqual(s["h"], MIN_TIPP - TOL)


# ---------------------------------------------------------------- Fund 5: Knopfstile


@MIT_CHROME
class KnopfstileEinheitlich(unittest.TestCase):
    """Fund 5: „Demo beenden“ (36 px, Radius 10, 14 px) und „Stempeluhr“ (40 px, Radius 12, 16 px) sind zwei Sekundärknöpfe derselben Ansicht."""

    def test_demo_band_wie_standardknopf(self):
        """Höhe, Radius und Schriftgröße des Knopfs im Demo-Band gleichen dem Standardknopf, in jedem Design."""
        for name in FAELLE:
            m = fall(name)
            a, b = m["bandKnopf"], m["knopf"]
            with self.subTest(fall=name):
                self.assertEqual((round(a["h"]), a["radius"], a["schrift"]), (round(b["h"]), b["radius"], b["schrift"]))


class KnopfmasseAlsVariablen(unittest.TestCase):
    """Fund 5: Höhen und Radien der Knöpfe als Variablen; die feste 36/10 des Demo-Bands ist weg."""

    def test_demo_band_ohne_feste_masse(self):
        """Keine Regel für .demo-band button setzt min-height oder border-radius als feste Zahl."""
        funde = [r for r in re.findall(r"([^{}]*\.demo-band\s+(?:button|\.btn)[^{}]*)\{([^}]*)\}", css("grundlage.css"))
                 if re.search(r"(?:min-height|height|border-radius)\s*:\s*\d", r[1])]
        self.assertEqual(funde, [])


# ---------------------------------------------------------------- Fund 2 und 6: ganze Pixel auch unten


@MIT_CHROME
class GleitzeitVerlaufGanzePixel(unittest.TestCase):
    """Fund 2: SVG height:auto ergab Kartenhöhen wie 274,45 px; Unterkante von Karte, main, Hülle und Fußzeile lag auf halben Pixeln."""

    def test_bild_und_karte_ganzzahlig(self):
        """Höhe des Bilds und der Karte ganzzahlig (die Lage hängt an den Karten davor, die prüft der nächste Test): Jahr mit 53 KW, Schaltjahr,
        Jahreswechsel mit 0 Minuten, leer."""
        for name in FAELLE:
            for art, gz in fall(name)["gz"].items():
                with self.subTest(fall=name, verlauf=art, bild=gz["bild"] and gz["bild"]["h"], karte=gz["karte"]["b"]):
                    if art != "leer":
                        self.assertIsNotNone(gz["bild"], "kein Bild gezeichnet")
                        self.assertFalse(bruch(gz["bild"]["h"]))
                    self.assertFalse(bruch(gz["karte"]["h"]), "Höhe der Karte")

    def test_alle_karten_und_fuss_unten_ganzzahlig(self):
        """Fund 2 und 6: jede Karte im Inhalt und die Fußzeile enden auf ganzen Pixeln."""
        for name in FAELLE:
            m = fall(name)
            with self.subTest(fall=name):
                self.assertEqual([(k["id"], round(k["b"], 2)) for k in m["karten"] if bruch(k["b"])], [])
                self.assertFalse(bruch(m["fuss"]["t"]) or bruch(m["fuss"]["b"]), m["fuss"])


class UnterkanteInDenPruefungen(unittest.TestCase):
    """Fund 2: Die Prüfungen auf ganze Pixel kannten nur links, rechts, oben, Breite; Unterkante und Fußzeile kommen dazu (Test zuerst rot)."""

    def test_ganze_pixel_test_prueft_unterkante(self):
        """tests/test_design_ganze_pixel.py prüft auch Unterkante oder Höhe."""
        text = pathlib.Path(HIER, "test_design_ganze_pixel.py").read_text(encoding="utf-8")
        kanten = re.search(r"^KANTEN\s*=\s*\(([^)]*)\)", text, re.M)
        self.assertIsNotNone(kanten, "KANTEN fehlt")
        self.assertTrue({'"b"', '"h"'} & {x.strip() for x in kanten.group(1).split(",")}, kanten.group(0))

    def test_ganze_pixel_test_kennt_fusszeile(self):
        """tests/test_design_ganze_pixel.py misst die Fußzeile (fuss) mit."""
        self.assertRegex(pathlib.Path(HIER, "test_design_ganze_pixel.py").read_text(encoding="utf-8"), r"fuss")

    def test_zustaende_pruefen_unterkante_und_fuss(self):
        """Kantenprüfung der Zustände (gemeinsam.mjs): bottom oder height in KANTEN_SEITEN, Fußzeile in KANTEN_TEILE."""
        text = pathlib.Path(ZUSTAENDE, "gemeinsam.mjs").read_text(encoding="utf-8")
        seiten = re.search(r"const KANTEN_SEITEN = \[([^\]]*)\]", text).group(1)
        teile = re.search(r"const KANTEN_TEILE = \[([^\]]*)\]", text).group(1)
        self.assertTrue(re.search(r'"(bottom|height)"', seiten), seiten)
        self.assertIn("fuss", teile)


# ---------------------------------------------------------------- Fund 7: Schriftgrößen


@MIT_CHROME
class SchriftOhneBruch(unittest.TestCase):
    """Fund 7: 11,67 px und 13,33 px entstanden aus relativen Größen."""

    def test_keine_gebrochene_schriftgroesse(self):
        """Kein sichtbares Element der Mini-Seite hat eine Schriftgröße abseits ganzer Pixel."""
        for name in FAELLE:
            with self.subTest(fall=name):
                self.assertEqual(fall(name)["schriftBruch"], [])


class SchriftSkala(unittest.TestCase):
    """Fund 7: Schriftgrößen auf eine feste Skala als Variablen (README: „feste Stufen“)."""

    RELATIV = re.compile(r"font-size\s*:\s*(smaller|larger|[\d.]+(?:em|rem|%)|\d*\.\d+px)")
    # SVG-Text (z. B. .ring .m80 text) misst in Einheiten der viewBox, nicht in Bildschirm-Pixeln; ganze Zahlen dort ergäben keine ganzen Pixel
    SVG_TEXT = re.compile(r"[^{}]*\btext\{[^}]*\}")
    GENUTZT = re.compile(r"font-size\s*:\s*var\((--[\w-]+)")
    LITERAL = re.compile(r"(?<![\w-])font-size\s*:\s*(\d+)px")

    def test_keine_relativen_oder_gebrochenen_groessen(self):
        """Keine Stildatei setzt font-size relativ (em, rem, %, smaller, larger) oder mit Nachkommastellen in px."""
        funde = [f"{n}: {m.group(0)}" for n, t in alle_css().items() for m in self.RELATIV.finditer(self.SVG_TEXT.sub("", t))]
        self.assertEqual(funde, [])

    def test_skala_als_variablen(self):
        """Die Skala ergibt sich aus dem Gebrauch: Variablen, die als font-size:var(--…) genutzt werden und in grundlage.css einen px-Wert haben
        (mindestens 4 Stufen, Name egal); jede feste px-Größe in den Stilen ist eine Stufe dieser Skala."""
        alle, grund = alle_css(), css("grundlage.css")
        namen = {n for t in alle.values() for n in self.GENUTZT.findall(t)}
        skala = {int(m.group(1)) for n in namen for m in re.finditer(rf"{re.escape(n)}\s*:\s*(\d+)px", grund)}
        self.assertGreaterEqual(len(skala), 4, f"Schriftskala als Variablen fehlt (genutzt: {sorted(namen)}, Stufen: {sorted(skala)})")
        fremd = sorted({f"{n}: {w}px" for n, t in alle.items() for w in self.LITERAL.findall(t) if int(w) not in skala})
        self.assertEqual(fremd, [])


# ---------------------------------------------------------------- Fund 10


@MIT_CHROME
class HilfeLetzteGruppe(unittest.TestCase):
    """Fund 10: Letzte Gruppe „Datenschutz · 1 Frage“ stieß mit 3 px an den unteren Kartenrand (Hilfe 375/768)."""

    def test_abstand_zum_kartenrand(self):
        """Unterkante der letzten Gruppenzeile mindestens 4 px über der Unterkante der Karte, in jeder Breite."""
        for name in FAELLE:
            rest = fall(name)["hilfeRest"]
            with self.subTest(fall=name, rest=rest):
                self.assertGreaterEqual(rest, MIN_KARTENRAND)


# ---------------------------------------------------------------- unverändert und Doku


class AuroraHellBleibt(unittest.TestCase):
    """Fund 12 und Auftrag: --tx-3 in Aurora hell bleibt (gemessen 6,59:1, E6 erfüllt)."""

    def test_tx3_unveraendert(self):
        """grundlage.css enthält --tx-3 weiter mit #4f5462."""
        self.assertRegex(css("grundlage.css"), rf"--tx-3\s*:\s*{TX3_AURORA_HELL}")


@unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "alles_bauen.py")), "nur im Quellprojekt (die Weitergabe hat doku/ ohne design-0812.md)")
class DokuVorherNachher(unittest.TestCase):
    """Auftrag: jede Änderung mit Vorher/Nachher-Messwert in doku/design-0812.md."""

    def test_doku_mit_messwerten(self):
        """doku/design-0812.md gibt es, mit Vorher und Nachher und Fund 1 bis 11."""
        self.assertTrue(os.path.exists(DOKU), "doku/design-0812.md fehlt")
        text = pathlib.Path(DOKU).read_text(encoding="utf-8")
        self.assertRegex(text, r"(?i)vorher")
        self.assertRegex(text, r"(?i)nachher")
        fehlt = [n for n in range(1, 12) if not re.search(rf"(?m)(^|\||#)\s*(Nr\.?\s*|Fund\s*)?{n}\b", text)]
        self.assertEqual(fehlt, [])


if __name__ == "__main__":
    unittest.main()
