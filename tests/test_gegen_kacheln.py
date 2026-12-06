# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zur Entscheidung des Entwicklers vom 24.11.2026 (Lauf 3, ersetzt „Kacheln paarweise“ vom 23.11.2026): geschrieben nur aus
der Entscheidung, nicht aus dem Code des Baus.

Auftrag: Handy: Heute-Karte, darunter die Kacheln „Heute“ | „Diese Woche“, dann der Rest. Computer: Heute-Karte | Gleitzeit, darunter Heute | Diese Woche,
dann Monat | Jahr (Ringe nebeneinander), Urlaub | Krank, Freizeit. Kleine Kacheln (Heute, Diese Woche, Urlaub, Krank, Freizeitkonto) stehen in jeder Breite
zu zweit, ab etwa 900 px Inhaltsbreite auch die breiten Karten je halbe Breite; Karten mit Knöpfen (Zu tun) bleiben ganz breit. Eine eigene Anordnung
(„Kacheln anpassen“) gilt so, wie sie gespeichert ist. Keine Lücken, Tippflächen 44 px, Schrift 130 %/200 % ohne Überlauf, die Verläufe (Balken in Heute
und Diese Woche, Konto-Linie in Gleitzeit) bleiben in ihrer Kachel. Lesereihenfolge = sichtbare Folge, mit einer gewollten Ausnahme: am Computer steht
Gleitzeit im Bild neben der Heute-Karte, im Quelltext (und am Handy) hinter Heute | Diese Woche.
Dazu: „Heute eingetragen · HO 07:11 · Büro –“ zeigt den Teil „Büro“ nicht, wenn Büro 0 ist (nur bei zwei Arbeitsorten; ein Ort wie bisher).

Warum Chrome statt Node (Muster test_uebersicht_anordnen.py): Paare und Tausch entstehen im CSS (Container-Abfrage); gemessen werden darum die gezeichneten
Rechtecke der echten Übersicht (Muster test_gegen_leisten.messen): alle Skripte und Stile aus index.html außer anlauf.js, seiteStart() mit den Antworten
des echten Dienstes (web_start, Demo mit festem Samen), Daten, die das Raster verändern, im Treiber festgelegt. Ein Chrome-Lauf misst alle Fälle nacheinander.
Grenze: anlauf.js fehlt; nach dem Ändern der Fenstergröße ruft der Treiber darstellung() wie der Zuhörer in anlauf.js, zeichnet aber nicht neu."""
import datetime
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
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app"), os.path.join(HIER, "..", "mobil", "web")]
from test_pruef_design import BROWSER, PHASEN_VOR_DER_TEILUNG  # noqa: E402
from webtext import WEB, lesen  # noqa: E402

MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
PRUEFEN = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen")

# ---- Namen (an den Bau anpassen)
SPEICHER = "ho_uebersicht"                                   # Schlüssel von „Übersicht anordnen“ im Gerät (speicher.s)
HEUTE_KLASSE = ".heute-karte"                                # Karte „Heute“
WARNUNG_KLASSE = ".warnungen"                                # Karte mit der Warnung zur Grenze (unter ihrer Quote)
INHALT = "#inhalt"                                           # Inhaltsspalte (index.html)
KOPF = ".kachel-kopf"                                        # Titelzeile einer klickbaren Kachel; sonst gilt TITEL_SEL
TITEL_SEL = "span, h2"
NUR_SR = ".sr"                                               # nur für den Screenreader (1 px, darf abgeschnitten sein)
API_PFADE = ["/konfig", "/gleitzeit", "/stempel", "/heute", "/zutun", "/jahreswechsel", "/profile", "/version", "/demo"]   # dazu die datierten aus _pfade();
#                                                              holt der Bau weitere GET, hier eintragen (sonst meldet test_messung_vollstaendig „fehlt …“)
QUOTE_AMPEL = "/quote/ampel"
KACHEL = ".kachel"                                           # jede Karte der Übersicht
DASH = ".dash"                                               # Raster der Übersicht
VERLAUF = ".mv"                                              # Verlauf (SVG) in der Kachel Gleitzeit (seit 25.11.2026 nur dort)
VERLAUF_LINIE = "svg"                                        # Bild des Verlaufs (Gleitzeit, wie die Karte der Seite Woche); gemessen wird seine Breite
VERLAUF_BALKEN = "rect"                                      # Balken: seit 25.11.2026 keine mehr (Heute, Diese Woche)
TITEL = [("zutun", "Zu tun"), ("tag", "Heute"), ("gleitzeit", "Gleitzeit"), ("woche", "Diese Woche"), ("jahr", "Jahr "), ("urlaub", "Urlaub"), ("krank", "Krank"),
         ("freizeit", "Freizeit")]                           # Name ← Anfang des Kachel-Titels; „monat“ = Monatsname (de-DE), „heute“ = HEUTE_KLASSE
KLEIN = ["tag", "woche", "urlaub", "krank", "freizeit"]      # kleine Kacheln, in jeder Breite zu zweit
BREIT = ["heute", "gleitzeit", "monat", "jahr"]
AUS_IMMER = ["zutun", "jahreswechsel"]                       # Inhalt hängt an Tag und Demo: ausgeblendet, damit das Raster feststeht
ZUSTAENDE = ["start/kacheln-paarweise", "start/kacheln-grosse-schrift"]
HILFE_EINTRAG = "uebersicht_karten: {"                       # Hilfe „Was zeigt die Übersicht?“ (seiten/hilfe.js)
HILFE_SATZ = r"nebeneinander|paarweise|zu zweit"
GLOBALE = ("api", "KONFIG", "speicher", "darstellung", "seiteStart")   # vom Treiber genutzt; fehlt eines, meldet test_messung_vollstaendig den Fehler

# Fester Tag für Antworten und Seite: der Text der Kachel Gleitzeit („KW …“, Monatsnamen) hängt vom Datum ab; mit dem Tagesdatum war der Test
# an manchen Tagen rot. Gewählt der ungünstigste Fall: ein Montag mit zweistelliger KW
# (letzte Marke „KW 49“ knapp vor dem rechten Rand des Verlaufs, ragte bei 200 % aus der Kachel, Debugging 30.11.2026).
HEUTE = datetime.date(2026, 11, 30)

# ---- Maße
MIN_TIPP = 44
TOL = 2                                                      # px: Teilpixel, Rand
HALB = (0.40, 0.56)                                          # Anteil an der Breite des Rasters (zwei je Reihe, mit Lücke)
VOLL = 0.98
VERLAUF_ANTEIL = 0.85                                        # Bild des Verlaufs mindestens so viel der Inhaltsbreite der Karte
HANDY = (375, 390, 430)
RECHNER = (1280, 1920)

ZUTUN_GELB = {"eintraege": [{"id": "tage-fehlen", "stufe": "gelb", "text": "3 Tage ohne Eintrag.", "knopf": "Monat", "ziel": "#/monat"}]}
# folge None: nichts gespeichert, es gilt die Standardfolge; tausch: Gleitzeit steht im Bild neben der Heute-Karte (Computer, Standardfolge)
FAELLE = {
    **{f"handy-{b}": {"breite": b, "folge": None} for b in HANDY},
    "handy-folge": {"breite": 375, "folge": ["woche", "urlaub", "gleitzeit", "krank", "freizeit", "tag", "monat", "jahr"]},
    "handy-mit-knoepfen": {"breite": 375, "folge": None, "ausAlle": ["jahreswechsel"], "monatRot": True, "zutun": ZUTUN_GELB},
    "tablet-768": {"breite": 768, "folge": None},
    **{f"rechner-{b}": {"breite": b, "folge": None, "tausch": True} for b in RECHNER},
    "rechner-eigene-folge": {"breite": 1280, "folge": ["tag", "woche", "urlaub", "krank", "gleitzeit", "monat", "jahr", "freizeit"]},
    "rechner-mit-zutun": {"breite": 1280, "folge": None, "ausAlle": ["jahreswechsel"], "zutun": ZUTUN_GELB, "tausch": True},
    "rechner-ungerade-breit": {"breite": 1280, "folge": ["gleitzeit", "jahr", "tag", "woche", "urlaub", "krank", "freizeit", "monat"], "aus": ["monat"]},
    "schrift-130": {"breite": 375, "folge": None, "schrift": 1.3},
    "schrift-200": {"breite": 375, "folge": None, "schrift": 2},
    "rechner-schrift-200": {"breite": 1280, "folge": None, "schrift": 2, "tausch": True},
    # Abwesenheit heute mit dem längsten Wort der Arten („Freizeitausgleich“): steht groß in Heute-Karte und Kachel Heute
    "schrift-200-art": {"breite": 375, "folge": None, "schrift": 2, "art": "freizeit"},
    "rechner-schrift-200-art": {"breite": 1280, "folge": None, "schrift": 2, "tausch": True, "art": "freizeit"},
    "groesse-wechsel": {"breite": 1280, "folge": None, "danach": 375},
    "buero-null": {"breite": 375, "folge": None, "stempel": {"ho": "07:11", "dst": ""}},
    "buero-da": {"breite": 375, "folge": None, "stempel": {"ho": "07:11", "dst": "01:30"}},
    "ein-ort": {"breite": 375, "folge": None, "stempel": {"ho": "07:11", "dst": ""}, "konfig": {"ho_modus": "nur"}},
}
RASTER_FAELLE = [n for n in FAELLE if not n.startswith(("buero", "ein-ort"))]
BEKANNTE = set(BREIT + KLEIN)                                # Kacheln, die test_messung_vollstaendig in jedem Fall erwartet (außer ausgeblendet)

TREIBER = """<script>
const FAELLE = %(faelle)s, TITEL = %(titel)s, SPEICHER = %(speicher)s, S = %(sel)s;
%(schrift)s
const warte = ms => new Promise(r => setTimeout(r, ms));
const sichtbar = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden";
const re = e => { const b = e.getBoundingClientRect(); return {l: b.left, t: b.top, r: b.right, b: b.bottom, w: b.width, h: b.height}; };
const klasse = e => e.getAttribute("class") || "";
function kachelName(e) {
  if (e.matches(S.heute)) return "heute";
  if (e.matches(S.warnung)) return "warnung";
  const t = ((e.querySelector(S.kopf) || e.querySelector(S.titel)) || {}).textContent?.trim() || "";
  if (t.startsWith(heute.toLocaleDateString("de-DE", {month: "long"}))) return "monat";
  for (const [n, p] of TITEL) if (t.startsWith(p)) return n;
  return "?" + t.slice(0, 30);
}
function ueberlauf(e) {
  const k = e.getBoundingClientRect(), aus = [];
  for (const d of e.querySelectorAll(S.verlauf + " *")) {   // der Verlauf auch senkrecht: Balken oder Linie unter- oder oberhalb der Kachel
    const b = d.getBoundingClientRect();
    if (sichtbar(d) && b.height > 0 && (b.bottom > k.bottom + 1 || b.top < k.top - 1)) aus.push(`${d.tagName}.${klasse(d)} ${Math.round(b.top)}..${Math.round(b.bottom)} außerhalb ${Math.round(k.top)}..${Math.round(k.bottom)}`);
  }
  if (e.scrollWidth > e.clientWidth + 1) aus.push(`Karte rollt ${e.scrollWidth} > ${e.clientWidth}`);
  for (const d of e.querySelectorAll("*")) {
    if (d.closest(S.sr) || !sichtbar(d)) continue;
    const b = d.getBoundingClientRect();
    if (b.width <= 1) continue;
    if (b.right > k.right + 1 || b.left < k.left - 1) aus.push(`${d.tagName}.${klasse(d)} ${Math.round(b.left)}..${Math.round(b.right)} außerhalb ${Math.round(k.left)}..${Math.round(k.right)}`);
    if (getComputedStyle(d).overflowX !== "visible" && d.scrollWidth > d.clientWidth + 1) aus.push(`abgeschnitten ${d.tagName}.${klasse(d)}`);
  }
  return aus;
}
function messung() {
  const i = document.querySelector(S.inhalt), dash = i.querySelector(S.dash), si = getComputedStyle(i);
  const ib = i.getBoundingClientRect();
  const kacheln = [...dash.querySelectorAll(S.kachel)].filter(sichtbar).map(e => {
    const s = getComputedStyle(e), linie = e.querySelector(S.verlauf + " " + S.linie);
    return {name: kachelName(e), ...re(e), ueber: ueberlauf(e), innen: e.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight),
            verlauf: linie && sichtbar(linie) ? linie.getBoundingClientRect().width : null, balken: e.querySelectorAll(S.verlauf + " " + S.balken).length};
  });
  const ziele = [...dash.querySelectorAll("a, button, input, select")].filter(sichtbar).map(e => ({was: e.getAttribute("aria-label") || e.textContent.trim().slice(0, 30), ...re(e)}));
  return {design: document.body.dataset.design, dash: re(dash), inhalt: {l: ib.left + parseFloat(si.paddingLeft), r: ib.right - parseFloat(si.paddingRight)},
          kacheln, ziele, seite: {sw: dash.scrollWidth, iw: dash.clientWidth}, heute: (dash.querySelector(S.heute) || {}).innerText || "", miss: __miss};
}
async function lauf(name) {
  const fall = FAELLE[name], A = JSON.parse(JSON.stringify(__A));
  // Unter Last hatte das iframe beim Start noch nicht seine Breite: darstellung() wählte bei 1280 px das Handy (Flackern). In der App stellt der
  // Zuhörer in anlauf.js das nach, hier fehlt er; darum warten, bis die Breite steht.
  for (let i = 0; i < 100 && innerWidth !== fall.breite; i++) await warte(10);
  // Was das Raster verändert, steht fest: keine Warnung zwischen den Ringen, Verlauf mit Punkten, Uhr steht, keine Familientage-Zeile
  A[__P.monat].rot = !!fall.monatRot;
  if (A[__P.jahr].jahr_prognose) A[__P.jahr].jahr_prognose.status = "unter";
  if (A[__P.jahr].urlaub) A[__P.jahr].urlaub.familientage_aktiv = false;
  const tag = (A[__P.woche].tage || []).find(t => t.datum === zeitHeuteIso());   // Art des Tags nicht aus der Demo: nur die Fälle mit „art“ sind abwesend
  if (tag) tag.art = fall.art || "";
  const v0 = A[__P.verlauf] || {};   // Verlauf der letzten 3 Wochen: Punkte am ersten und letzten Tag, damit es immer ein Bild gibt
  A[__P.verlauf] = {...v0, punkte: [v0.von, v0.bis].map((datum, i) => ({datum, saldo_min: [30, 60][i]}))};
  if (fall.zutun) A["/zutun"] = fall.zutun;
  A["/stempel"] = {laeuft: false, heute: fall.stempel || {ho: "", dst: ""}};
  api = async (m, p) => { if (p in A) return JSON.parse(JSON.stringify(A[p])); __miss.push(p); throw new Error("fehlt " + p); };
  KONFIG = {...A["/konfig"].werte, ...(fall.konfig || {})};
  try { localStorage.clear(); } catch (e) { /* ohne Speicher gilt der Standard */ }
  const aus = fall.ausAlle || [...S.ausImmer, ...(fall.aus || [])];
  speicher.s(SPEICHER, JSON.stringify(fall.folge ? {folge: fall.folge, aus} : {aus}));
  darstellung(); document.body.dataset.seite = "start";
  document.querySelector(S.inhalt).innerHTML = await seiteStart();
  // Am Gerät ist die Schrift schon groß, bevor nachher läuft (wie zeigen() in grundlage.js): erst dann passt sich das Bild der Kachel an Breite und Schrift an;
  // der zweite Aufruf vergrößert, was nachher neu gebaut hat (wie die Design-Prüfung)
  if (fall.schrift) __schrift(fall.schrift);
  if (window.nachher) { window.nachher(); window.nachher = null; }
  await warte(300);
  if (fall.schrift) { __schrift(fall.schrift); await warte(300); }
  if (fall.danach) { frameElement.style.width = fall.danach + "px"; await warte(200); darstellung(); await warte(300); }
  // Das Bild der Kachel Gleitzeit passt sich sonst erst im nächsten Bild des ResizeObservers an; unter Last kam die Messung davor (Flackern bei
  // doppelter Schrift). Einmal synchron einpassen, wie window.nachher es tut, damit gemessen wird, was stehen bleibt.
  if (typeof gzVerlaufEinpassen === "function") gzVerlaufEinpassen();
  return messung();
}
(async () => {
  const name = new URLSearchParams(location.search).get("fall");
  let aus;
  try { aus = await lauf(name); } catch (e) { aus = {fehler: String(e && e.stack || e), miss: __miss}; }
  parent.__fertig(name, aus);
})();
</script>"""

AUSSEN = """<!doctype html><body style="margin:0"><script>
const LISTE = %s, erg = {}; let k = 0;
window.__fertig = (n, a) => { erg[n] = a; setTimeout(naechster, 0); };
function naechster() {
  document.getElementById("f")?.remove();
  if (k >= LISTE.length) { const p = document.createElement("pre"); p.id = "aus"; p.textContent = JSON.stringify(erg); document.body.append(p); return; }
  const [n, b] = LISTE[k++], f = document.createElement("iframe");
  f.id = "f"; f.style.cssText = `border:0;width:${b}px;height:1000px`; f.src = "innen.html?fall=" + encodeURIComponent(n); document.body.append(f);
}
naechster();
</script></body>"""


def _pfade() -> dict:
    """Pfade der Antworten, die der Treiber festlegt (heutiges Datum wie seiteStart)."""
    h = HEUTE
    kj, kw, _ = h.isocalendar()
    return {"monat": f"/monat/{h.year}/{h.month}", "jahr": f"/jahr/{h.year}", "horest": f"/horest/{h.year}/{h.month}", "woche": f"/woche/{kj}/{kw}",
            "krank": f"/krank/{h.year}",
            # Verlauf der Kachel Gleitzeit (25.11.2026): letzte 3 Wochen bis heute wie die Karte der Seite Woche (gzZeitraum „woche“)
            "verlauf": f"/gleitzeit/verlauf?von={h - datetime.timedelta(days=h.weekday() + 14)}&bis={h}"}


def _antworten() -> dict:
    """Antworten des echten Dienstes (web_start, Wegwerf-Ordner, Demo mit festem Samen) für alle GET, die die Übersicht holt."""
    import web_start
    umgebung = ("HO_PLATTFORM", "HO_DATEN", "HO_SICHERUNG_ZIEL", "HO_SICHERUNG_ART", "HO_DEMO_SAMEN")
    alt = {k: os.environ.get(k) for k in umgebung}
    os.environ["HO_DEMO_SAMEN"] = "gegentest-kacheln"
    pfade = [*_pfade().values(), *API_PFADE]
    antworten = {}
    with tempfile.TemporaryDirectory(prefix="gegen-kacheln-", ignore_cleanup_errors=True) as ordner:
        web_start.starten(ordner)
        try:
            web_start.anfrage("POST", "/api/demo", "application/json", "", b"{}")
            for p in pfade:
                status, _, inhalt = web_start.anfrage("GET", "/api" + p, "", "ho_demo=1")
                if status == 200:
                    antworten[p] = json.loads(inhalt)
        finally:
            web_start.beenden()
            for k, v in alt.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    antworten[QUOTE_AMPEL] = {"stufe": ""}            # Quote-Ampel aus: die Raster hier stammen von vorher, ihre Kachel prüft die Design-Prüfung
    return antworten


def _schrift_funktion() -> str:
    """Die Vergrößerung der Schrift aus der Design-Prüfung (window.__schrift in pruef_design.mjs), damit beide gleich vergrößern."""
    with open(os.path.join(PRUEFEN, "pruef_design.mjs"), encoding="utf-8") as f:
        treffer = re.search(r"^\s*(window\.__schrift = .*)$", f.read(), re.M)
    assert treffer, "window.__schrift fehlt in pruef_design.mjs"
    return treffer.group(1)


def _innen() -> str:
    """index.html ohne anlauf.js, Stile und Skripte per base aus app/web, Antworten und Treiber eingesetzt."""
    index = lesen("index.html")
    assert '<script src="anlauf.js"></script>' in index, "anlauf.js nicht mehr in index.html"
    index = index.replace('<script src="anlauf.js"></script>', "")
    basis = pathlib.Path(WEB).resolve().as_uri() + "/"
    fest = f"new Date({HEUTE.year}, {HEUTE.month - 1}, {HEUTE.day}, 10, 30).getTime()"   # wie IN_DER_SEITE in pruef_design.mjs, vor grundlage.js (heute)
    uhr = f"const __fest = {fest}, __D = Date; window.Date = class extends __D {{ constructor(...a) {{ a.length ? super(...a) : super(__fest); }} static now() {{ return __fest; }} }};"
    daten = f'<base href="{basis}"><script>{uhr} window.__A = {json.dumps(_antworten())}; window.__P = {json.dumps(_pfade())}; window.__miss = [];</script>'
    index = index.replace("<head>", "<head>" + daten, 1)
    sel = {"heute": HEUTE_KLASSE, "warnung": WARNUNG_KLASSE, "kachel": KACHEL, "dash": DASH, "verlauf": VERLAUF, "linie": VERLAUF_LINIE, "balken": VERLAUF_BALKEN,
           "inhalt": INHALT, "kopf": KOPF, "titel": TITEL_SEL, "sr": NUR_SR, "ausImmer": AUS_IMMER}
    treiber = TREIBER % {"faelle": json.dumps(FAELLE), "titel": json.dumps(TITEL), "speicher": json.dumps(SPEICHER), "sel": json.dumps(sel),
                         "schrift": _schrift_funktion()}
    return index.replace("</body>", treiber + "</body>")


@functools.lru_cache(maxsize=None)
def messen() -> dict:
    """Ein Chrome ohne Fenster misst alle FAELLE nacheinander, je in einem iframe der verlangten Breite (Chrome hält das Fenster mindestens 500 px breit;
    das iframe hat einen eigenen Viewport, Medienabfragen wie am Gerät). Rückgabe: Fallname → Messung oder {"fehler": …}."""
    with tempfile.TemporaryDirectory(prefix="pruef-kacheln-", ignore_cleanup_errors=True) as ordner:
        pathlib.Path(ordner, "innen.html").write_text(_innen(), encoding="utf-8")
        seite = pathlib.Path(ordner, "aussen.html")
        seite.write_text(AUSSEN % json.dumps([[n, f["breite"]] for n, f in FAELLE.items()]), encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              "--virtual-time-budget=240000", "--window-size=2000,1100", "--dump-dom", seite.as_uri()],
                             capture_output=True, text=True, encoding="utf-8", timeout=600)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, "Messung ohne Ergebnis: " + aus.stderr[-800:]
    return json.loads(html.unescape(treffer.group(1)))


def fall(name: str) -> dict:
    """Messung eines Falls; AssertionError mit dem Fehler des Treibers, wenn die Übersicht nicht gezeichnet wurde."""
    m = messen()[name]
    if "fehler" in m:
        raise AssertionError(f"{name}: Übersicht nicht gezeichnet: {m['fehler'][:600]} (fehlende Antworten: {m.get('miss')})")
    return m


def kachel(m: dict, name: str) -> dict:
    """Gemessene Kachel nach Name (TITEL); AssertionError, wenn sie fehlt."""
    for k in m["kacheln"]:
        if k["name"] == name:
            return k
    raise AssertionError(f"Kachel {name} fehlt; gefunden: {[k['name'] for k in m['kacheln']]}")


def anteil(m: dict, k: dict) -> float:
    """Breite der Kachel als Anteil an der Breite des Rasters."""
    return k["w"] / m["dash"]["w"]


def reihen(m: dict) -> list:
    """Kacheln nach sichtbaren Reihen (gleiche Oberkante), jede Reihe von links nach rechts."""
    aus = []
    for k in sorted(m["kacheln"], key=lambda k: (round(k["t"]), k["l"])):
        if aus and abs(aus[-1][0]["t"] - k["t"]) <= TOL:
            aus[-1].append(k)
        else:
            aus.append([k])
    return [sorted(r, key=lambda k: k["l"]) for r in aus]


class Hilfen:
    """Gemeinsame Prüfungen der Messungen (Mixin)."""

    def assertAnteil(self, m, name, bereich, fallname=""):
        """Prüft, dass die Kachel name einen Anteil der Breite im Bereich einnimmt."""
        k = kachel(m, name)
        a = anteil(m, k)
        self.assertTrue(bereich[0] <= a <= bereich[1], f"{fallname}: {name} nimmt {a:.2f} der Breite, erwartet {bereich[0]}..{bereich[1]}")

    def assertVoll(self, m, name, fallname=""):
        """Prüft, dass die Kachel name die volle Breite einnimmt."""
        a = anteil(m, kachel(m, name))
        self.assertGreaterEqual(a, VOLL, f"{fallname}: {name} nimmt {a:.2f} der Breite, erwartet volle Breite")

    def assertNebeneinander(self, m, links, rechts, fallname=""):
        """Prüft, dass zwei Kacheln gleich hoch in einer Reihe stehen, links vor rechts."""
        a, b = kachel(m, links), kachel(m, rechts)
        self.assertLessEqual(abs(a["t"] - b["t"]), TOL, f"{fallname}: {links} und {rechts} nicht in einer Reihe ({a['t']:.0f} / {b['t']:.0f})")
        self.assertLessEqual(abs(a["h"] - b["h"]), TOL, f"{fallname}: {links} und {rechts} nicht gleich hoch ({a['h']:.0f} / {b['h']:.0f})")
        self.assertLess(a["l"], b["l"], f"{fallname}: {links} steht nicht links von {rechts}")


@MIT_CHROME
class Messung(unittest.TestCase):
    """Der Treiber zeichnet die echte Übersicht in jedem Fall (sonst sagen die anderen Tests nichts)."""

    def test_messung_vollstaendig(self):
        for name in FAELLE:
            with self.subTest(fall=name):
                m = fall(name)
                self.assertEqual(m["miss"], [], "Antworten fehlen")
                ohne_quote = FAELLE[name].get("konfig", {}).get("ho_modus") in ("nur", "kein")      # ein Arbeitsort: keine Quote-Ringe
                aus = FAELLE[name].get("ausAlle", AUS_IMMER + FAELLE[name].get("aus", []))
                for n in BREIT + KLEIN:
                    if n not in aus and not (ohne_quote and n in ("monat", "jahr")):
                        kachel(m, n)


def namen(m: dict) -> list:
    """Kachelnamen je sichtbarer Reihe."""
    return [[k["name"] for k in r] for r in reihen(m)]


@MIT_CHROME
class Handy(Hilfen, unittest.TestCase):
    """Schmale Inhaltsspalte (Handy, Tablet): Heute-Karte, darunter Heute | Diese Woche; kleine Kacheln zu zweit, breite über die ganze Breite."""

    def test_heute_und_woche_direkt_unter_der_heute_karte(self):
        for name in (*(f"handy-{b}" for b in HANDY), "tablet-768", "groesse-wechsel"):
            with self.subTest(fall=name):
                m = fall(name)
                self.assertEqual(namen(m)[:2], [["heute"], ["tag", "woche"]])
                self.assertNebeneinander(m, "tag", "woche", name)
                self.assertAnteil(m, "tag", HALB, name)

    def test_standard_raster(self):
        for name in (*(f"handy-{b}" for b in HANDY), "tablet-768"):
            with self.subTest(fall=name):
                self.assertEqual(namen(fall(name)), [["heute"], ["tag", "woche"], ["gleitzeit"], ["monat"], ["jahr"], ["urlaub", "krank"], ["freizeit"]])

    def test_breite_kacheln_volle_breite(self):
        for b in HANDY:
            m = fall(f"handy-{b}")
            for n in BREIT:
                with self.subTest(breite=b, kachel=n):
                    self.assertVoll(m, n, f"{b} px")

    def test_ungerade_zahl_letzte_volle_breite(self):
        for b in HANDY:
            with self.subTest(breite=b):
                self.assertVoll(fall(f"handy-{b}"), "freizeit", f"{b} px")

    def test_paare_folgen_der_anordnung(self):
        m = fall("handy-folge")
        self.assertEqual(namen(m), [["heute"], ["woche", "urlaub"], ["gleitzeit"], ["krank", "freizeit"], ["tag"], ["monat"], ["jahr"]])

    def test_karten_mit_knoepfen_breit_und_brechen_das_paar(self):
        """Zu tun und die Warnung unter dem Monat stehen ganz breit; die Paare davor und danach bleiben."""
        m = fall("handy-mit-knoepfen")
        self.assertVoll(m, "zutun", "mit Zu tun")
        for k in m["kacheln"]:
            if k["name"] == "warnung":
                self.assertGreaterEqual(anteil(m, k), VOLL, "Warnung nicht volle Breite")
        self.assertNebeneinander(m, "tag", "woche", "mit Zu tun")
        self.assertNebeneinander(m, "urlaub", "krank", "mit Zu tun")


@MIT_CHROME
class Rechner(Hilfen, unittest.TestCase):
    """Breite Inhaltsspalte: Karten je halbe Breite, Heute-Karte | Gleitzeit, Heute | Woche, Monat | Jahr, Urlaub | Krank, Freizeit; die Quoten Monat und Jahr
    stehen seit 02.12.2026 (Entscheidung des Entwicklers: je Zeitraum eine Spalte, Ampel über Ring) wieder nebeneinander, je halbe Breite."""

    STANDARD = [["heute", "gleitzeit"], ["tag", "woche"], ["monat", "jahr"], ["urlaub", "krank"], ["freizeit"]]

    def test_standard_raster(self):
        for b in RECHNER:
            with self.subTest(breite=b):
                m = fall(f"rechner-{b}")
                self.assertEqual(namen(m), self.STANDARD)
                for n in ("heute", "gleitzeit", "tag", "urlaub", "monat", "jahr"):
                    self.assertAnteil(m, n, HALB, f"{b} px")
                for n in ("freizeit",):
                    self.assertVoll(m, n, f"{b} px")

    def test_zutun_ganz_breit_paare_bleiben(self):
        self.assertEqual(namen(fall("rechner-mit-zutun")), [["heute", "gleitzeit"], ["tag", "woche"], ["zutun"], ["monat", "jahr"], ["urlaub", "krank"], ["freizeit"]])

    def test_eigene_anordnung_bleibt(self):
        """Ohne Heute, Woche, Gleitzeit hintereinander rückt nichts: die gespeicherte Folge füllt die Reihen der Reihe nach. Die Heute-Karte hat dann
        keinen Partner und steht ganz breit (Prüfbefund 24.11.2026: sonst rückte die erste Kachel neben sie und alle Paare danach verschoben sich)."""
        self.assertEqual(namen(fall("rechner-eigene-folge")), [["heute"], ["tag", "woche"], ["urlaub", "krank"], ["gleitzeit"], ["monat", "jahr"], ["freizeit"]])

    def test_nie_breiter_als_die_inhaltsspalte(self):
        for b in RECHNER:
            m = fall(f"rechner-{b}")
            with self.subTest(breite=b):
                self.assertGreaterEqual(m["dash"]["l"], m["inhalt"]["l"] - TOL)
                self.assertLessEqual(m["dash"]["r"], m["inhalt"]["r"] + TOL)
                for k in m["kacheln"]:
                    self.assertLessEqual(k["r"], m["dash"]["r"] + TOL, k["name"])
                    self.assertGreaterEqual(k["l"], m["dash"]["l"] - TOL, k["name"])


@MIT_CHROME
class Verlauf(Hilfen, unittest.TestCase):
    """Verlauf: Bild über die Breite der Kachel Gleitzeit; seit 25.11.2026 keine Balken mehr in Heute und Diese Woche."""

    def test_bild_volle_kartenbreite(self):
        for name in ("handy-375", "handy-430", "rechner-1280"):
            with self.subTest(fall=name):
                k = kachel(fall(name), "gleitzeit")
                self.assertIsNotNone(k["verlauf"], "kein Bild gezeichnet")
                self.assertGreaterEqual(k["verlauf"], VERLAUF_ANTEIL * k["innen"], f"Bild {k['verlauf']:.0f} px von {k['innen']:.0f} px Inhaltsbreite")

    def test_keine_balken_in_heute_und_woche(self):
        for name in ("handy-375", "rechner-1280"):
            for n in ("tag", "woche"):
                with self.subTest(fall=name, kachel=n):
                    self.assertEqual(kachel(fall(name), n)["balken"], 0)


@MIT_CHROME
class Raster(unittest.TestCase):
    """In jeder Breite und Anordnung: jede Reihe reicht von Rand zu Rand (keine Lücke), Lesereihenfolge = Bild (außer dem Tausch), kein waagrechtes Rollen."""

    def test_keine_luecken(self):
        for name in RASTER_FAELLE:
            m = fall(name)
            for r in reihen(m):
                with self.subTest(fall=name, reihe=[k["name"] for k in r]):
                    self.assertLessEqual(abs(r[0]["l"] - m["dash"]["l"]), TOL, "Reihe beginnt nicht am linken Rand")
                    self.assertLessEqual(abs(r[-1]["r"] - m["dash"]["r"]), TOL, "Reihe endet nicht am rechten Rand")

    def test_lesereihenfolge_ist_sichtbare_reihenfolge(self):
        """Einzige Ausnahme: am Computer mit Standardfolge steht Gleitzeit im Bild direkt hinter der Heute-Karte, im Quelltext hinter Heute | Woche."""
        for name in RASTER_FAELLE:
            with self.subTest(fall=name):
                m = fall(name)
                quelle = [k["name"] for k in m["kacheln"]]
                if FAELLE[name].get("tausch"):
                    quelle.remove("gleitzeit")
                    quelle.insert(quelle.index("heute") + 1, "gleitzeit")
                self.assertEqual([k["name"] for r in reihen(m) for k in r], quelle)

    def test_raster_rollt_nicht_waagrecht(self):
        for name in RASTER_FAELLE:
            with self.subTest(fall=name):
                s = fall(name)["seite"]
                self.assertLessEqual(s["sw"], s["iw"] + 1)


@MIT_CHROME
class Schrift(Hilfen, unittest.TestCase):
    """Schrift 130 % und 200 % (Vergrößerung wie die Design-Prüfung, __schrift): nichts ragt heraus, nichts abgeschnitten; bei 200 % am Handy untereinander."""

    def test_ohne_ueberlauf(self):
        for name in ("handy-375", "handy-430", "tablet-768", "rechner-1280", "schrift-130", "schrift-200", "rechner-schrift-200", "schrift-200-art",
                     "rechner-schrift-200-art"):
            for k in fall(name)["kacheln"]:
                with self.subTest(fall=name, kachel=k["name"]):
                    self.assertEqual(k["ueber"], [])

    def test_200_prozent_am_handy_untereinander(self):
        m = fall("schrift-200")
        for n in KLEIN:
            with self.subTest(kachel=n):
                self.assertVoll(m, n, "Schrift 200 %")


@MIT_CHROME
class Bedienung(unittest.TestCase):
    """Jede Tippfläche der Übersicht mindestens 44 × 44 px (Breiten mit Touch: Handy und Tablet)."""

    def test_tippflaechen_44(self):
        for name in ("handy-375", "handy-folge", "tablet-768", "schrift-130"):
            for z in fall(name)["ziele"]:
                with self.subTest(fall=name, ziel=z["was"]):
                    self.assertGreaterEqual(z["w"], MIN_TIPP - 0.5)
                    self.assertGreaterEqual(z["h"], MIN_TIPP - 0.5)



@MIT_CHROME
class Fenstergroesse(Hilfen, unittest.TestCase):
    """Windows-Fenster oder Android-Hülle wird schmaler (1280 → 375 px, ohne neu zu zeichnen): dann wie am Handy."""

    def test_nach_verkleinern_paarweise(self):
        m = fall("groesse-wechsel")
        self.assertEqual(m["design"], "handy")
        self.assertEqual(namen(m)[:3], [["heute"], ["tag", "woche"], ["gleitzeit"]])
        self.assertNebeneinander(m, "urlaub", "krank", "nach 1280 → 375 px")
        self.assertAnteil(m, "urlaub", HALB, "nach 1280 → 375 px")
        self.assertVoll(m, "gleitzeit", "nach 1280 → 375 px")


@MIT_CHROME
class HeuteZeile(unittest.TestCase):
    """„Heute eingetragen“: Büro 0 heißt kein Teil „Büro –“ (zwei Arbeitsorte); mit Büro-Zeit beide Teile; ein Ort wie bisher."""

    def zeile(self, name: str) -> str:
        """Die Zeile der Karte „Heute“ mit den gebuchten Zeiten (ohne Datum und Knöpfe)."""
        text = fall(name)["heute"].replace("\u00a0", " ")   # Ort und Wert stehen mit geschütztem Leerzeichen („HO 07:11“ ist eine Angabe)
        return next((z for z in text.splitlines() if "07:11" in z), text)

    def test_buero_null_fehlt(self):
        zeile = self.zeile("buero-null")
        self.assertIn("HO 07:11", zeile)
        self.assertNotIn("Büro –", zeile)
        self.assertNotIn("Büro", zeile)

    def test_buero_mit_zeit_bleibt(self):
        zeile = self.zeile("buero-da")
        self.assertIn("HO 07:11", zeile)
        self.assertIn("Büro 01:30", zeile)

    def test_ein_ort_wie_bisher(self):
        self.assertIn("Arbeitszeit 07:11", self.zeile("ein-ort"))


class Quelltext(unittest.TestCase):
    """Design-Zustände, Phasenliste, Hilfe-Satz, kein Personenname im Code."""

    def zustaende(self) -> str:
        """Liefert den Quelltext der Design-Zustände der Startseite."""
        with open(os.path.join(PRUEFEN, "zustaende", "start.mjs"), encoding="utf-8") as f:
            return f.read()

    def test_zustaende_in_start_mjs(self):
        text = self.zustaende()
        for z in ZUSTAENDE:
            with self.subTest(zustand=z):
                self.assertTrue(f'["{z}"' in text, f"Zustand {z} fehlt in zustaende/start.mjs")

    def test_zustaende_in_der_phasenliste(self):
        """Phase demo der Phasenliste (tests/test_pruef_design.py); die genaue Reihenfolge wie in den mjs-Dateien prüft test_pruef_design selbst."""
        demo = PHASEN_VOR_DER_TEILUNG["demo"]
        for z in ZUSTAENDE:
            with self.subTest(zustand=z):
                self.assertTrue(z in demo, f"{z} fehlt in PHASEN_VOR_DER_TEILUNG['demo']")

    def test_hilfe_nennt_kacheln_nebeneinander(self):
        zeile = next(z for z in lesen("seiten/hilfe.js").splitlines() if z.strip().startswith(HILFE_EINTRAG))
        self.assertRegex(zeile, HILFE_SATZ)

    def test_kein_personenname_im_code(self):
        name = "Da" + "ve"                                   # zusammengesetzt, damit diese Datei die Prüfung selbst besteht
        for wurzel, _, dateien in os.walk(WEB):
            for d in dateien:
                if d.endswith((".js", ".css", ".html")):
                    with open(os.path.join(wurzel, d), encoding="utf-8") as f:
                        self.assertNotIn(name, f.read(), d)


if __name__ == "__main__":
    unittest.main()
