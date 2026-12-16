# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Design Kopf, Leiste, 1920 px“ (Plan 09.12.2026, Welle 3, design.md D12, D15, D21), nur aus Auftrag, Skizzen und CLAUDE.md geschrieben.

Gemessen wird das Ergebnis, nicht der Wortlaut: Chrome ohne Fenster zeichnet index.html ohne anlauf.js (Muster test_gegen_ze_design_0812.py) mit
allen echten Stilen und Skripten, je Fall in einem iframe der verlangten Breite. Ein Chrome-Lauf misst alle Fälle.

D12 (Handy): Titel links, rechts nur Suche, Sync, Menü (auf Unterseiten dazu Zurück) in einer Zeile; Hilfe und Hell/Dunkel im Menü; Banner (Demo,
neue Version, keine Verbindung, neuer Stand) einzeilig mit Textknopf rechts; erste Karte mit Demo-Band bei ca. 120 px (Skizze Handy.png: 130 px).
D15 (Web): Seitenleiste 248 px, ab 1440 px breiter erlaubt; „Hilfe“ nur einmal; Daten, Einstellungen, Hilfe als Untergruppe mit Trennlinie;
aktiver Eintrag nicht nur über die Farbe erkennbar. D21: main höchstens 1480 px; die dreispaltige Übersicht ab 1600 px
prüft tests/test_gegen_kacheln.py (DreiSpalten) an der echten Übersicht.

Annahme der Schnittstelle (Auftrag „z. B.“): Die Layout-Token heißen --leiste-breite und --main-max, stehen nur in
grundlage.css und wirken, wenn man sie am body überschreibt (Designwechsel über einen Block). Ob „Heute“ (#zu-heute) im Handy-Kopf bleibt, lässt der
Auftrag offen; die Skizze zeigt nur Suche, Sync und Menü, darum gilt hier diese Menge.

Grenzfälle: Schwelle Handy/Web (899/900 px), Leistenstufe 1439/1440, Spaltenstufe 1599/1600/1601, 1920 hell und dunkel, längster Bereichsname im
Kopf, Sync ausgeschaltet, Server-Fassung mit Abmelden, Bereich „Daten“ abgeschaltet (keine verwaiste Trennlinie). Nicht in der Mini-Seite
messbar: Monat/Tag „Raster links, Details rechts“ ab 1600 px (braucht Daten; Design-Lauf). Rechenkern und Routen ändern sich nicht; Tests zu
Jahreswechsel, Schaltjahr, Feiertagen, Teilzeit, 0 Minuten, Mitternacht, JSON-Kopf, Origin und Fehlern ohne Echo gehören darum nicht hierher."""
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

# ---- Maße aus Auftrag, Skizzen und CLAUDE.md
MIN_TIPP = 44                      # px Tippfläche (CLAUDE.md)
TIPP_HALB = 21                     # px vom Mittelpunkt: noch innerhalb einer 44-px-Fläche
LEISTE_B = 248                     # px Seitenleiste (D15, Main.png)
LEISTE_BREIT_AB = 1440             # px: ab hier darf die Leiste breiter sein (D15)
MAIN_MAX = 1480                    # px höchste Inhaltsbreite (D21)
MAIN_ALT = 1240                    # px bisherige Höchstbreite (grundlage.css), bei 1920 zu schmal
DREI_SPALTEN_AB = 1600             # px: Übersicht dreispaltig (D21, Breit.png)
ERSTE_KARTE_MAX = 140              # px: erste Karte mit Demo-Band „bei ca. 120 px“ (Skizze 130 px), 20 px Spielraum
BAND_POLSTER_MAX = 12              # px Innenabstand oben bzw. unten: einzeiliges Band = höchstes Kind plus Polster (heute 10 px)
BAND_KNOPF_RECHTS = 24             # px: höchstens so weit steht der Textknopf vom rechten Bandrand
NAV_GRUPPE_MEHR = 8                # px: der Abstand vor der Untergruppe ist sichtbar größer als zwischen zwei Einträgen
TOL = 0.01                         # px Rauschen der Layout-Einheiten
ZEILE_NORMAL = 1.5                 # Zeilenhöhe „normal“ höchstens 1,5 × Schriftgröße
WEB_AB = 900                       # px: ab hier Web-Design (darstellung.js weitMq)
HOEHE = 1000                       # px Fensterhöhe je Fall
VERSUCHE = 4                       # Chrome-Läufe, bis jeder Fall gemeldet hat

KOPF_ERLAUBT = {"suche-knopf", "sync-symbol", "menue", "zurueck"}   # Handy-Kopf (D12, Handy.png); Zurück nur auf Unterseiten
KOPF_PFLICHT = {"suche-knopf", "menue"}                             # immer da; Sync nur mit Synchronisieren
UNTERGRUPPE = ("daten", "einstellungen", "hilfe")                   # D15: abgesetzt mit Trennlinie
OBERGRUPPE = ("start", "zeit", "homeoffice", "abwesenheit", "auswertung")
TOKEN = ("--leiste-breite", "--main-max")   # Annahme der Schnittstelle (siehe oben)
TOKEN_PROBE = {"--leiste-breite": "300px", "--main-max": "1200px"}
BANNER = ("demo", "version", "offline", "neuer-stand")

# Fälle: Breite, dunkel, Seite, Besonderheit (lang: längster Bereichsname, ohne-sync, sechs: Abmelden, ohne-daten, token: Token am body)
FAELLE = {
    "375-hell": (375, False, "start", ""), "375-dunkel": (375, True, "start", ""), "390-hell": (390, False, "start", ""),
    "430-dunkel": (430, True, "start", ""), "768-hell": (768, False, "start", ""), "899-hell": (899, False, "start", ""),
    "375-lang": (375, False, "einstellungen", "lang"), "375-ohne-sync": (375, False, "start", "ohne-sync"), "375-sechs": (375, False, "start", "sechs"),
    "900-hell": (900, False, "start", ""), "1280-hell": (1280, False, "start", ""), "1280-dunkel": (1280, True, "start", ""),
    "1439-hell": (1439, False, "start", ""), "1440-hell": (1440, False, "start", ""), "1599-hell": (1599, False, "start", ""),
    "1600-hell": (1600, False, "start", ""), "1601-hell": (1601, False, "start", ""), "1920-hell": (1920, False, "start", ""),
    "1920-dunkel": (1920, True, "start", ""), "1920-sechs": (1920, True, "start", "sechs"), "1280-ohne-daten": (1280, False, "start", "ohne-daten"),
    "1920-token": (1920, False, "start", "token"),
}
HANDY = [n for n, (b, *_) in FAELLE.items() if b < WEB_AB]
WEB_FAELLE = [n for n, (b, *_) in FAELLE.items() if b >= WEB_AB]
WEB_NORMAL = [n for n in WEB_FAELLE if FAELLE[n][3] in ("", "sechs")]

TREIBER = r"""<script>
const __warten = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 50))));
const __sicht = e => { if (!e) return false; const b = e.getBoundingClientRect(), s = getComputedStyle(e);
  return b.width > 0 && b.height > 0 && s.visibility !== "hidden" && s.display !== "none" && !e.closest("[hidden]"); };
const __r = e => { if (!e) return null; const b = e.getBoundingClientRect(), s = getComputedStyle(e);
  return {l: b.left, r: b.right, t: b.top, b: b.bottom, w: b.width, h: b.height, sichtbar: __sicht(e), id: e.id || String(e.className || e.tagName),
          farbe: s.color, grund: s.backgroundColor, schatten: s.boxShadow, randL: s.borderLeftWidth, gewicht: s.fontWeight, zeile: s.lineHeight, schrift: s.fontSize,
          vor: getComputedStyle(e, "::before").content, nach: getComputedStyle(e, "::after").content}; };
const __treffer = (e, halb) => { const b = e.getBoundingClientRect(), x = (b.left + b.right) / 2, y = (b.top + b.bottom) / 2;
  return [[-halb, 0], [halb, 0], [0, -halb], [0, halb]].every(([dx, dy]) => { const p = document.elementFromPoint(x + dx, y + dy); return !!p && (p === e || e.contains(p)); }); };
const __name = e => (e.getAttribute("aria-label") || e.innerText || e.textContent || "").trim();
// Waagerechte Linien in wurzel: dünne Elemente (hr, Trenner) und Ränder oben/unten, dazu ::before/::after als dünne Linie am Elementrand.
const __linien = (wurzel, minB) => { const aus = [];
  for (const e of [wurzel, ...wurzel.querySelectorAll("*")]) { if (!__sicht(e)) continue; const b = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (b.width < minB) continue;
    if (b.height <= 3 && (s.backgroundColor !== "rgba(0, 0, 0, 0)" || parseFloat(s.borderTopWidth) > 0)) aus.push(b.top);
    if (parseFloat(s.borderTopWidth) >= 1 && s.borderTopStyle !== "none") aus.push(b.top);
    if (parseFloat(s.borderBottomWidth) >= 1 && s.borderBottomStyle !== "none") aus.push(b.bottom);
    for (const p of ["::before", "::after"]) { const q = getComputedStyle(e, p);
      if (q.content === "none" || q.display === "none") continue;
      const h = parseFloat(q.height), dick = parseFloat(q.borderTopWidth) || parseFloat(q.borderBottomWidth) || (h <= 3 ? h : 0);
      if (dick >= 0.5 && (q.backgroundColor !== "rgba(0, 0, 0, 0)" || dick === parseFloat(q.borderTopWidth) || dick === parseFloat(q.borderBottomWidth)))
        aus.push(p === "::before" ? b.top : b.bottom); } }
  return aus; };
(async () => {
  const fall = JSON.parse(decodeURIComponent(location.hash.slice(1))), aus = {name: fall.name};
  try {
    globalThis.SEITEN = Object.fromEntries(BEREICHE.flatMap(b => b[2]).map(([s]) => [s, () => ""]));   // sonst in anlauf.js
    try { darstellung(); } catch (e) { aus.darstellung = String(e); }
    if (!document.body.dataset.design) document.body.dataset.design = innerWidth >= %(web_ab)d ? "web" : "handy";
    document.documentElement.dataset.theme = fall.dunkel ? "dark" : "light";
    window.startEnde?.();   // erste Seite steht wie nach zeigen() (ohne anlauf.js bliebe der Kaltstart-Zustand, browserpruefung.js)
    document.body.dataset.seite = fall.seite;
    aus.design = document.body.dataset.design;
    if (fall.extra === "token") for (const [k, v] of Object.entries(%(token)s)) document.body.style.setProperty(k, v);
    // Kopf und Leiste wie anlauf.js: alle Symbole da, Sync nur mit Synchronisieren, Abmelden nur hinter dem Anmeldedienst
    document.getElementById("sync-symbol").hidden = fall.extra === "ohne-sync";
    try { hilfeKnopfSetzen(fall.seite); } catch (e) { aus.hilfeKnopf = String(e); }   // „?“ wie die App je Seite
    if (fall.extra === "sechs") document.getElementById("menue").insertAdjacentHTML("beforebegin", '<button id="abmelden-knopf" class="rund leiste" type="button" aria-label="Abmelden" title="Abmelden">A</button>');
    document.getElementById("seitennav").innerHTML = BEREICHE.map(([b]) => navLink(b)).join("");
    document.querySelectorAll("#seitennav a[data-t]").forEach(a => { try { navBeschriften(a); } catch (e) { aus.beschriften = String(e); } });
    if (fall.extra === "ohne-daten") document.querySelector('#seitennav a[data-t="daten"]').style.display = "none";   // wie grundlage.js bei abgeschaltetem Bereich
    const start = document.querySelector('#seitennav a[data-t="' + (fall.seite === "start" ? "start" : "einstellungen") + '"]');
    start.classList.add("on"); start.setAttribute("aria-current", "page");
    document.getElementById("zurueck").hidden = !zurueckDa(fall.seite);
    document.querySelector(".jahr").style.display = "none";   // wie grundlage.js auf Seiten ohne Jahr ([hidden] schlägt .jahr{display:flex} nicht)
    document.getElementById("titel").textContent = fall.extra === "lang" ? BEREICHE.map(b => b[1]).sort((a, b) => b.length - a.length)[0] : "Übersicht";
    // Inhalt: echtes Demo-Band, sechs neutrale Kacheln der Übersicht
    DEMO = {aktiv: true};
    const kacheln = Array.from({length: 6}, (_, i) => `<div class="card kachel" id="k${i}"><span>Kachel ${i}</span><b>1:00</b></div>`).join("");
    document.getElementById("inhalt").innerHTML = demoBanner() + `<div class="dash" id="t-dash">${kacheln}</div>`;
    await __warten();
    aus.kopf = __r(document.querySelector("header")); aus.titel = __r(document.getElementById("titel"));
    aus.main = __r(document.getElementById("inhalt")); aus.seiteLeiste = __r(document.getElementById("seite"));
    aus.ersteKarte = __r(document.querySelector("#inhalt .card")); aus.demoBand = __r(document.querySelector("#inhalt .demo-band"));
    aus.kopfSymbole = [...document.querySelectorAll("header button, header a")].filter(__sicht).map(e => ({id: e.id, ...__r(e), name: __name(e), tag: e.tagName,
      tab: e.tabIndex, svgOffen: [...e.querySelectorAll("svg")].filter(s => s.getAttribute("aria-hidden") !== "true").length, treffer: __treffer(e, %(halb)d)}));
    const imKopfOderLeiste = [...document.querySelectorAll("#seite a, #seite button, header a, header button")].filter(__sicht);
    aus.hilfeZahl = imKopfOderLeiste.filter(e => /^hilfe\b/i.test(__name(e))).length;   // auch „Hilfe zu …“ (das „?“)
    aus.nav = [...document.querySelectorAll("#seitennav > *")].filter(__sicht).map(e => ({...__r(e), bereich: e.dataset.t || e.id, name: __name(e)}));
    const nav = document.getElementById("seitennav");
    aus.linien = __sicht(nav) ? __linien(document.getElementById("seite"), nav.getBoundingClientRect().width / 2) : [];
    // Banner einzeln, je ganz oben im Inhalt
    aus.banner = {};
    const bandHtml = {demo: demoBanner(), version: neueVersionBand(), offline: OHNE_NETZ_BAND, "neuer-stand": NEUER_STAND_BAND};
    for (const [k, h] of Object.entries(bandHtml)) {
      document.getElementById("inhalt").innerHTML = h + `<div class="card" id="t-karte"><h2>Karte</h2></div>`;
      await __warten();
      const band = document.querySelector("#inhalt .demo-band"), text = band && band.querySelector("span"), knopf = band && band.querySelector("button, .btn");
      aus.banner[k] = band ? {band: __r(band), text: __r(text), knopf: __r(knopf), ueber: band.scrollWidth - band.clientWidth,
        treffer: knopf ? __treffer(knopf, %(halb)d) : false, karte: __r(document.getElementById("t-karte"))} : {fehlt: h.slice(0, 80)};
    }
    // Menü am Handy
    if (aus.design === "handy") { try { menueBlatt(); await __warten();
      aus.menue = [...document.querySelectorAll("#blatt-inh a, #blatt-inh button")].map(__name); } catch (e) { aus.menueFehler = String(e); } }
  } catch (e) { aus.fehler = String(e && e.stack || e); }
  parent.postMessage(JSON.stringify(aus), "*");
})();
</script>"""

AUSSEN = """<!doctype html><html><body style="margin:0"><pre id="aus"></pre><script>
const faelle = %s, ergebnis = {};
addEventListener("message", ev => { const m = JSON.parse(ev.data); ergebnis[m.name] = m;
  document.getElementById("aus").textContent = JSON.stringify(ergebnis); });
for (const [name, breite, dunkel, seite, extra] of faelle) { const f = document.createElement("iframe");
  f.style.cssText = `border:0;display:block;width:${breite}px;height:%dpx`;
  f.src = "innen.html#" + encodeURIComponent(JSON.stringify({name, dunkel, seite, extra})); document.body.append(f); }
</script></body></html>"""


def _innen() -> str:
    """index.html ohne anlauf.js (startet sonst die App mit Anfragen an den Dienst), Stile und Skripte per base aus app/web, Treiber am Ende."""
    index = lesen("index.html")
    assert '<script src="anlauf.js"></script>' in index, "anlauf.js nicht mehr in index.html"
    index = index.replace('<script src="anlauf.js"></script>', "")
    index = index.replace("<head>", f'<head><base href="{pathlib.Path(WEB).resolve().as_uri()}/">', 1)
    return index.replace("</body>", TREIBER % {"web_ab": WEB_AB, "halb": TIPP_HALB, "token": json.dumps(TOKEN_PROBE)} + "</body>")


def _ein_lauf() -> dict:
    """Ein Chrome-Lauf über alle FAELLE; Rückgabe: was bis zum Ende gemeldet wurde."""
    with tempfile.TemporaryDirectory(prefix="pruef-kopf0912-", ignore_cleanup_errors=True) as ordner:
        pathlib.Path(ordner, "innen.html").write_text(_innen(), encoding="utf-8")
        seite = pathlib.Path(ordner, "aussen.html")
        seite.write_text(AUSSEN % (json.dumps([[n, *w] for n, w in FAELLE.items()]), HOEHE), encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              "--virtual-time-budget=600000", "--window-size=2000,1100", "--dump-dom", seite.as_uri()],
                             capture_output=True, text=True, encoding="utf-8", timeout=600)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    return json.loads(html.unescape(treffer.group(1))) if treffer and treffer.group(1) else {}


@functools.lru_cache(maxsize=None)
def messen() -> dict:
    """Misst alle FAELLE (bis VERSUCHE Läufe, Chrome endet manchmal vor dem letzten iframe); Rückgabe: Fallname → Messung."""
    ergebnis = {}
    for _ in range(VERSUCHE):
        ergebnis = _ein_lauf()
        if set(ergebnis) >= set(FAELLE):
            return ergebnis
    raise AssertionError(f"Messung unvollständig, es fehlen {sorted(set(FAELLE) - set(ergebnis))}")


def fall(name: str) -> dict:
    """Messung eines Falls; AssertionError mit dem Fehler des Treibers, wenn die Seite nicht gezeichnet wurde."""
    m = messen()[name]
    if "fehler" in m:
        raise AssertionError(f"{name}: Mini-Seite nicht gezeichnet: {m['fehler'][:600]}")
    return m


def bruch(x: float) -> bool:
    """Ob ein Maß abseits ganzer Pixel liegt."""
    return abs(x - round(x)) > TOL


def css_ohne_kommentar(pfad: str) -> str:
    """Stildatei ohne Kommentare."""
    return re.sub(r"/\*.*?\*/", "", pathlib.Path(pfad).read_text(encoding="utf-8"), flags=re.S)


def alle_css() -> dict:
    """Alle Stildateien der Oberfläche (relativer Name → Text ohne Kommentare)."""
    aus = {}
    for ordner, _, namen in os.walk(WEB):
        for n in namen:
            if n.endswith(".css"):
                p = os.path.join(ordner, n)
                aus[os.path.relpath(p, WEB).replace(os.sep, "/")] = css_ohne_kommentar(p)
    return aus


# ---------------------------------------------------------------- Messung selbst


@MIT_CHROME
class MessungLaeuft(unittest.TestCase):
    """Jeder Fall wurde gezeichnet und im verlangten Design gemessen (sonst wären alle anderen Ergebnisse wertlos)."""

    def test_alle_faelle_gemessen(self):
        """Jeder Fall liefert ein Ergebnis ohne Treiberfehler, Design nach der Breite (Schwelle 900 px)."""
        for name, (breite, *_) in FAELLE.items():
            with self.subTest(fall=name):
                self.assertEqual(fall(name)["design"], "web" if breite >= WEB_AB else "handy")

    def test_treiber_ohne_fehler(self):
        """Darstellung, Hilfe-Knopf, Beschriften der Leiste und Menü-Blatt liefen ohne Fehler; jeder Leisteneintrag hat einen Namen."""
        for name in FAELLE:
            m = fall(name)
            with self.subTest(fall=name):
                self.assertEqual({k: m[k] for k in ("darstellung", "hilfeKnopf", "beschriften", "menueFehler") if k in m}, {})
                self.assertEqual([e["bereich"] for e in m["nav"] if not e["name"]], [])

    def test_banner_alle_erzeugt(self):
        """Die echten Erzeuger der Banner liefern je ein Band (sonst prüft BannerEinzeilig nichts)."""
        for name in HANDY:
            for k in BANNER:
                with self.subTest(fall=name, banner=k):
                    self.assertIn("band", fall(name)["banner"][k])


# ---------------------------------------------------------------- D12: Handy-Kopf


@MIT_CHROME
class HandyKopf(unittest.TestCase):
    """D12: Titel links, rechts nur Suche, Sync, Menü in derselben Zeile; Hilfe und Hell/Dunkel nicht im Kopf."""

    def test_nur_suche_sync_menue(self):
        """Sichtbare Kopf-Knöpfe: höchstens Suche, Sync, Menü (und Zurück auf Unterseiten), mindestens Suche und Menü."""
        for name in HANDY:
            ids = {s["id"] for s in fall(name)["kopfSymbole"]}
            with self.subTest(fall=name, ids=sorted(ids)):
                self.assertLessEqual(ids, KOPF_ERLAUBT)
                self.assertGreaterEqual(ids, KOPF_PFLICHT)

    def test_sync_nur_wenn_eingeschaltet(self):
        """Grenzfall Synchronisieren aus: kein Sync-Symbol im Kopf; sonst ist es da."""
        self.assertNotIn("sync-symbol", {s["id"] for s in fall("375-ohne-sync")["kopfSymbole"]})
        self.assertIn("sync-symbol", {s["id"] for s in fall("375-hell")["kopfSymbole"]})

    def test_titel_und_symbole_in_einer_zeile(self):
        """Jedes rechte Symbol liegt mit seiner Mitte in der Höhe des Titels; der Titel endet links davon (auch mit dem längsten Bereichsnamen)."""
        for name in HANDY:
            m = fall(name)
            t, rechts = m["titel"], [s for s in m["kopfSymbole"] if s["id"] != "zurueck"]
            with self.subTest(fall=name, titel=(t["t"], t["b"])):
                self.assertTrue(rechts)
                for s in rechts:
                    self.assertTrue(t["t"] - TOL <= (s["t"] + s["b"]) / 2 <= t["b"] + TOL, (s["id"], s["t"], s["b"]))
                self.assertLessEqual(t["r"], min(s["l"] for s in rechts) + TOL)
                self.assertLessEqual(t["l"], min(s["l"] for s in rechts))

    def test_symbole_barrierefrei(self):
        """Kopf-Symbole: Knopf mit Namen für Screenreader, Bild für Screenreader verborgen, per Tab erreichbar, 44-px-Tippfläche."""
        for name in HANDY:
            for s in fall(name)["kopfSymbole"]:
                with self.subTest(fall=name, symbol=s["id"]):
                    self.assertEqual(s["tag"], "BUTTON")
                    self.assertTrue(s["name"])
                    self.assertEqual(s["svgOffen"], 0)
                    self.assertGreaterEqual(s["tab"], 0)
                    self.assertTrue(s["treffer"])

    def test_menue_hat_hilfe_und_hell_dunkel(self):
        """Hilfe und Hell/Dunkel stehen im Menü-Blatt (statt im Kopf)."""
        for name in ("375-hell", "430-dunkel", "768-hell"):
            m = fall(name)
            with self.subTest(fall=name, fehler=m.get("menueFehler")):
                eintraege = m.get("menue") or []
                self.assertTrue(any(re.search(r"\bHilfe\b", e) for e in eintraege), eintraege)
                self.assertTrue(any(re.search(r"(?i)hell|dunkel", e) for e in eintraege), eintraege)

    def test_erste_karte_oben(self):
        """Mit Demo-Band beginnt die erste Karte bei höchstens ERSTE_KARTE_MAX px (vorher ca. 250 px)."""
        for name in ("375-hell", "390-hell", "430-dunkel"):
            k = fall(name)["ersteKarte"]
            with self.subTest(fall=name, oben=k["t"]):
                self.assertLessEqual(k["t"], ERSTE_KARTE_MAX)


@MIT_CHROME
class BannerEinzeilig(unittest.TestCase):
    """D12: Demo, neue Version, keine Verbindung, neuer Stand: eine Zeile, Textknopf rechts, nichts ragt heraus, Knopf 44 px."""

    def test_eine_zeile(self):
        """Band nur so hoch wie Text oder Knopf plus Polster (kein Umbruch in zwei Reihen), Text in einer Zeile."""
        for name in HANDY:
            for k, b in fall(name)["banner"].items():
                with self.subTest(fall=name, banner=k):
                    self.assertLessEqual(b["band"]["h"], max(b["text"]["h"], b["knopf"]["h"]) + 2 * BAND_POLSTER_MAX)
                    zeile = b["text"]["zeile"]
                    zeile = float(zeile[:-2]) if zeile.endswith("px") else ZEILE_NORMAL * float(b["text"]["schrift"][:-2])
                    self.assertLess(b["text"]["h"], 1.5 * zeile)

    def test_knopf_rechts_in_der_zeile(self):
        """Textknopf rechts vom Text, in derselben Zeile, am rechten Rand des Bands."""
        for name in HANDY:
            for k, b in fall(name)["banner"].items():
                t, kn, band = b["text"], b["knopf"], b["band"]
                with self.subTest(fall=name, banner=k):
                    self.assertGreaterEqual(kn["l"], t["r"] - TOL)
                    self.assertTrue(t["t"] - TOL <= (kn["t"] + kn["b"]) / 2 <= t["b"] + kn["h"] / 2, (t, kn))
                    self.assertLessEqual(band["r"] - kn["r"], BAND_KNOPF_RECHTS)

    def test_nichts_ragt_heraus_und_tippflaeche(self):
        """Kein waagerechtes Überlaufen im Band (langer Text wird gekürzt, nicht verschoben); Knopf mit 44-px-Tippfläche."""
        for name in HANDY:
            for k, b in fall(name)["banner"].items():
                with self.subTest(fall=name, banner=k):
                    self.assertLessEqual(b["ueber"], 0)
                    self.assertTrue(b["treffer"])


# ---------------------------------------------------------------- D15: Seitenleiste


@MIT_CHROME
class Seitenleiste(unittest.TestCase):
    """D15: 248 px (ab 1440 breiter erlaubt), Hilfe einmal, Untergruppe mit Trennlinie, aktiver Eintrag klar."""

    def test_breite_248(self):
        """Unter 1440 px genau 248 px, ab 1440 mindestens 248 px; der Inhalt beginnt rechts der Leiste."""
        for name in WEB_NORMAL:
            m, breite = fall(name), FAELLE[name][0]
            s = m["seiteLeiste"]
            with self.subTest(fall=name, breite=s["w"]):
                if breite < LEISTE_BREIT_AB:
                    self.assertEqual(round(s["w"], 2), LEISTE_B)
                else:
                    self.assertGreaterEqual(s["w"], LEISTE_B)
                self.assertGreaterEqual(m["main"]["l"], s["r"] - TOL)

    def test_hilfe_nur_einmal(self):
        """In Leiste und Kopf gibt es genau einen sichtbaren Eintrag „Hilfe“ (vorher „?“ und Navigation)."""
        for name in WEB_FAELLE:
            with self.subTest(fall=name):
                self.assertEqual(fall(name)["hilfeZahl"], 1)

    def test_untergruppe_abgesetzt(self):
        """Vor der Untergruppe (Daten, Einstellungen, Hilfe) liegt eine Trennlinie und ein größerer Abstand; über ihr keine weitere Linie."""
        for name in WEB_NORMAL + ["1280-ohne-daten"]:
            m = fall(name)
            nav = [e for e in m["nav"] if e["bereich"] in OBERGRUPPE + UNTERGRUPPE]
            erste = next(i for i, e in enumerate(nav) if e["bereich"] in UNTERGRUPPE)
            davor, danach = nav[erste - 1], nav[erste]
            normal = max(b["t"] - a["b"] for a, b in zip(nav[:erste - 1], nav[1:erste]))
            linien = [y for y in m["linien"] if nav[0]["t"] - TOL <= y <= nav[-1]["b"] + TOL]
            with self.subTest(fall=name, zwischen=(davor["t"], danach["t"]), linien=linien):
                self.assertGreaterEqual(danach["t"] - davor["b"], normal + NAV_GRUPPE_MEHR)
                self.assertTrue(any(davor["b"] - 1 <= y <= danach["t"] + 1 for y in linien))
                self.assertFalse([y for y in linien if y < davor["b"] - 1])

    def test_aktiver_eintrag_nicht_nur_farbe(self):
        """Aktiver Eintrag: andere Schriftfarbe und zusätzlich Fläche, Balken, Rand, Schatten oder Schriftstärke (nicht nur Farbe)."""
        for name in WEB_NORMAL:
            nav = fall(name)["nav"]
            an, aus = nav[0], nav[1]
            with self.subTest(fall=name):
                self.assertNotEqual(an["farbe"], aus["farbe"])
                zeichen = [an[k] != aus[k] for k in ("grund", "schatten", "randL", "gewicht", "vor", "nach")]
                self.assertTrue(any(zeichen), an)


# ---------------------------------------------------------------- D21: Breiten und Spalten


@MIT_CHROME
class BreitenUndSpalten(unittest.TestCase):
    """D21: main höchstens 1480 px und bei 1920 breiter als bisher, Übersicht ab 1600 px dreispaltig, Kopf so breit wie der Inhalt."""

    def test_main_max_1480(self):
        """main nie breiter als 1480 px; bei 1920 px genau 1480 px (Platz reicht, vorher 1240 px)."""
        for name in WEB_NORMAL:
            with self.subTest(fall=name):
                self.assertLessEqual(fall(name)["main"]["w"], MAIN_MAX + TOL)
        for name in ("1920-hell", "1920-dunkel"):
            w = fall(name)["main"]["w"]
            with self.subTest(fall=name, breite=w):
                self.assertGreater(w, MAIN_ALT)
                self.assertEqual(round(w, 2), MAIN_MAX)

    def test_kopf_buendig_mit_inhalt(self):
        """Kopf und Inhalt stehen links bündig und gleich breit (Web)."""
        for name in WEB_NORMAL:
            m = fall(name)
            with self.subTest(fall=name):
                self.assertAlmostEqual(m["kopf"]["l"], m["main"]["l"], delta=TOL)
                self.assertAlmostEqual(m["kopf"]["w"], m["main"]["w"], delta=TOL)

    def test_token_wirken(self):
        """Designwechsel über einen Block: Token am body überschrieben, folgen Leiste und Inhalt (Annahme der Token-Namen)."""
        m = fall("1920-token")
        self.assertEqual(round(m["seiteLeiste"]["w"], 2), float(TOKEN_PROBE["--leiste-breite"][:-2]))
        self.assertEqual(round(m["main"]["w"], 2), float(TOKEN_PROBE["--main-max"][:-2]))


@MIT_CHROME
class GanzePixel(unittest.TestCase):
    """Regel 02.12.2026: Kanten von Kopf, Inhalt, Leiste, Band und Karten liegen in jedem Fall auf ganzen Pixeln (auch 1439/1599/1601)."""

    def test_kanten_ganzzahlig(self):
        """l, r, t, w von Kopf, main, Seitenleiste (Web), Demo-Band und erster Karte sind ganze Pixel."""
        for name in FAELLE:
            m = fall(name)
            teile = {"kopf": m["kopf"], "main": m["main"], "band": m["demoBand"], "karte": m["ersteKarte"]}
            if m["design"] == "web":
                teile["seite"] = m["seiteLeiste"]
            for teil, r in teile.items():
                with self.subTest(fall=name, teil=teil):
                    self.assertEqual([k for k in ("l", "r", "t", "w") if bruch(r[k])], [], r)


# ---------------------------------------------------------------- statisch


class TokenEinBlock(unittest.TestCase):
    """Auftrag: Layout-Varianten über Token in EINEM Block (Annahme der Token-Namen)."""

    def test_token_nur_in_grundlage(self):
        """Jedes Layout-Token wird in grundlage.css festgelegt und in keiner anderen Stildatei."""
        css = alle_css()
        for t in TOKEN:
            stellen = [n for n, text in css.items() if re.search(rf"{re.escape(t)}\s*:", text)]
            with self.subTest(token=t):
                self.assertEqual(stellen, ["grundlage.css"])

    def test_keine_alten_festwerte(self):
        """Die alte Höchstbreite 1240 px steht nirgends mehr; 1480 px steht nur als Wert eines Tokens."""
        for n, text in alle_css().items():
            with self.subTest(datei=n):
                self.assertEqual(re.findall(r"[^;{}]*max-width:\s*1240px", text), [])
                self.assertFalse([z for z in re.findall(r"[^;{}]*\b1480px", text) if not re.search(r"--[\w-]+\s*:\s*1480px$", z.strip())])


class PruefbreitenErgaenzt(unittest.TestCase):
    """Auftrag: neue Breiten (Stufen der Leiste und der Spalten) in test_design_ganze_pixel.BREITEN ergänzen."""

    def test_neue_breiten(self):
        """BREITEN enthält 1440 und 1600 px."""
        import test_design_ganze_pixel
        self.assertLessEqual({LEISTE_BREIT_AB, DREI_SPALTEN_AB}, set(test_design_ganze_pixel.BREITEN))


if __name__ == "__main__":
    unittest.main()
