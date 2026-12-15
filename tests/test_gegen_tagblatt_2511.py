# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Tagesblatt (Entscheidung des Entwicklers vom 26.11.2026, „GÜLTIGER ENDSTAND“), unabhängig vom Bau geschrieben.

Auftrag: Karte „Art des Tages“ mit den Knöpfen Homeoffice, Büro, Krank und „Mehr“ („Mehr“ klappt nur das Auswahlfeld „Art des Tages“ mit allen
übrigen Arten auf, aria-expanded, Fokus ins Feld; hat der Tag schon so eine Art, ist es von Anfang an offen). Darunter Karte „Zeiten“
(Aufklapper „Tageserfassung“ offen, „Einzelerfassung“ mit Kommen–Gehen–Pause, „Über 10 Stunden freigegeben“ nur bei Bedarf, Anmerkung).
Kein Sofort-Speichern: Ein Tipp belegt vor (Stunden = Tagessoll des Tages, Teilzeit beachten; vorhandene Werte nicht überschreiben),
gespeichert wird erst mit „Speichern“, und zwar genau die Werte im Blatt. Abbrechen lässt den Tag unverändert. Vorlagen für Anmerkungen
und Vermerk (Dienstreise/Fortbildung) sind weg; alte Felder gehen still durch.

Warum Chrome (Muster test_gegen_kacheln.messen): Auf- und Zuklappen (hidden), Fokus, Größe der Tippflächen und die Klick-Handler des Blatts
sind nur im echten Browser zu sehen. Der Treiber lädt index.html ohne anlauf.js, ersetzt api() durch einen Rekorder (GET aus Antworten des echten
Dienstes, Schreiben wird nur aufgezeichnet), öffnet tagBearbeiten() je Fall in einem eigenen iframe (375 px, Handy) und tippt wie eine Person.
Die aufgezeichneten PUT /api/tag gehen danach an den echten Dienst: so ist belegt, was gespeichert würde.

Handrechnung der Vorbelegung (Regeln ab Werk, Bayern, 40 Std./5 Tage = 08:00):
  Di 29.02.2028 (Schaltjahr und Faschingsdienstag, Soll 4 Std.) 04:00 · Di 22.02.2028 08:00 · Di 12.03.2030 Teilzeit 20 Std. 04:00 · Di 07.05.2030 Stunden je Tag „Di:360“ 06:00
  Di 09.04.2030 Elternzeit 0 Std. leer · Do 06.01.2028 Heilige Drei Könige leer · Do 31.12.2026 Silvester frei leer · Fr 01.01.2027 Neujahr leer
  Mo 07.02.2028 geplanter Urlaub: Tipp auf Homeoffice ergibt das Tagessoll 08:00 (der Tag ist ein Arbeitstag, nur die Art ändert sich)."""
import functools
import html
import http.client
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app")]
import server  # noqa: E402
from daten import konfig  # noqa: E402
from kern.regeln import Abschnitt  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402
from webtext import WEB, lesen  # noqa: E402
from tests import testhilfen  # noqa: E402,F401  Neuversuch beim Verbinden (WinError 10048 unter Last)

MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
SCHREIBEN = ("PUT", "POST", "DELETE", "PATCH")
MIN_TIPP = 44                                                 # px, Touch-Fläche (CLAUDE.md)
FEHLER_KG = "Kommen und Gehen: bitte prüfen."                 # erfundene Meldung des Dienstes, beginnt wie TAG_FEHLER_FELD „Kommen und Gehen“
ALTE_WOERTER = ("Dienstreise", "Fortbildung", "Außentermin", "Schulung", "Arzttermin", "Vorlage", "geprüft")

# Tage, die vor dem Chrome-Lauf im echten Dienst über PUT /api/tag angelegt werden (Datum -> Anfrage ohne Datum)
TAGE = {
    "2028-02-07": {"art": "urlaub"},                                            # Mo, geplanter Urlaub
    "2028-02-08": {"art": "krank", "attest": "2028-02-08"},                     # Di, Krank mit Attest
    "2028-02-09": {"art": "krank_dienst", "ho": "02:00"},                       # Mi, Krank im Dienst
    "2028-02-10": {"art": "", "eintraege": [{"art": "ho", "kommen": "08:00", "gehen": "10:00", "pause": ""},
                                            {"art": "dst", "kommen": "13:00", "gehen": "15:00", "pause": ""}]},   # Do, zwei Einträge
    "2028-02-11": {"art": "", "ho": "06:00"},                                   # Fr, nur Homeoffice
    "2028-02-14": {"art": "", "ho": "03:00", "dst": "04:00"},                   # Mo, gemischt
    "2028-02-15": {"art": "", "kommen": "18:00", "gehen": "26:00", "ort": "ho"},   # Di, über Mitternacht
    "2028-02-16": {"art": "", "ho": "10:00"},                                   # Mi, genau an der Tagesgrenze
    "2028-02-17": {"art": "", "ho": "09:59"},                                   # Do, eine Minute darunter
    "2026-11-20": {"art": "", "ho": "10:00"},                                   # Fr vor KAPPZEIT_AB: feste 10 Stunden
    "2026-11-19": {"art": "", "ho": "09:00"},                                   # Do vor KAPPZEIT_AB
    "2028-03-01": {"art": "", "ho": "09:00"},                                   # Mi nach KAPPZEIT_AB
}
MONATE = sorted({(int(d[:4]), int(d[5:7])) for d in [*TAGE, "2028-02-29", "2030-03-12", "2030-04-09", "2030-05-07", "2028-01-06", "2026-12-31", "2027-01-01"]})

# Fälle des Treibers: datum, schritte (tipp, waehle, feld, speichern, abbrechen), konfig (überschreibt KONFIG), alt (Felder einer alten Antwort), putFehler
FAELLE = {
    "frisch-ho": {"datum": "2028-02-29", "schritte": [["tipp", "ho"]]},
    "frisch-dst": {"datum": "2028-02-29", "schritte": [["tipp", "dst"]]},
    "frisch-krank": {"datum": "2028-02-29", "schritte": [["tipp", "ho"], ["tipp", "krank"]]},
    "frisch-mehr": {"datum": "2028-02-29", "schritte": [["tipp", "mehr"]]},
    "mehr-zu": {"datum": "2028-02-29", "schritte": [["tipp", "mehr"], ["tipp", "mehr"]]},
    "frisch-speichern": {"datum": "2028-02-22", "schritte": [["tipp", "ho"], ["speichern"]]},
    "teilzeit": {"datum": "2030-03-12", "schritte": [["tipp", "ho"]]},
    "tagesminuten": {"datum": "2030-05-07", "schritte": [["tipp", "dst"]]},
    "elternzeit": {"datum": "2030-04-09", "schritte": [["tipp", "ho"]]},
    "feiertag": {"datum": "2028-01-06", "schritte": [["tipp", "ho"]]},
    "silvester": {"datum": "2026-12-31", "schritte": [["tipp", "ho"]]},
    "neujahr": {"datum": "2027-01-01", "schritte": [["tipp", "dst"]]},
    "urlaub-da": {"datum": "2028-02-07", "schritte": []},
    "urlaub-zu-ho": {"datum": "2028-02-07", "schritte": [["tipp", "ho"]]},
    "attest-da": {"datum": "2028-02-08", "schritte": []},
    "kd-da": {"datum": "2028-02-09", "schritte": []},
    "eintraege-krank": {"datum": "2028-02-10", "schritte": [["tipp", "krank"], ["speichern"]]},
    "nur-ho-zu-buero": {"datum": "2028-02-11", "schritte": [["tipp", "dst"]]},
    "gemischt-ho": {"datum": "2028-02-14", "schritte": [["tipp", "ho"]]},
    "mitternacht-buero": {"datum": "2028-02-15", "schritte": [["tipp", "dst"]]},
    "frei-an-grenze": {"datum": "2028-02-16", "schritte": []},
    "frei-darunter": {"datum": "2028-02-17", "schritte": []},
    "frei-alt-10": {"datum": "2026-11-20", "schritte": []},
    "frei-alt-9-mit-regel": {"datum": "2026-11-19", "schritte": [], "konfig": {"tagesgrenze_min": 540}},
    "frei-neu-9-mit-regel": {"datum": "2028-03-01", "schritte": [], "konfig": {"tagesgrenze_min": 540}},
    "frei-getippt": {"datum": "2028-02-23", "schritte": [["feld", "#e-ho", "10:00"]]},
    "abbrechen": {"datum": "2028-02-24", "schritte": [["tipp", "ho"], ["tipp", "dst"], ["tipp", "krank"], ["tipp", "mehr"], ["waehle", "gleittag"],
                                                     ["feld", "#e-notiz", "nur getippt"], ["abbrechen"], ["verwerfen"]]},
    "weiter-bearbeiten": {"datum": "2028-02-24", "schritte": [["feld", "#e-notiz", "nur getippt"], ["abbrechen"], ["weiter"]]},
    "fragt-wieder": {"datum": "2028-02-24", "schritte": [["feld", "#e-notiz", "nur getippt"], ["abbrechen"], ["weiter"], ["abbrechen"]]},
    "vorbelegt-dann-urlaub": {"datum": "2028-02-21", "schritte": [["tipp", "ho"], ["tipp", "mehr"], ["waehle", "urlaub"], ["speichern"]]},
    "fehler-oeffnet": {"datum": "2028-02-25", "schritte": [["feld", "#e-kommen", "08:00"], ["feld", "#e-gehen", "12:00"], ["speichern"]], "putFehler": FEHLER_KG},
    "alte-felder": {"datum": "2028-02-28", "schritte": [], "alt": {"vermerk": "dienstreise", "geprueft": 1, "notiz": "Akte"}},
    "nur-homeoffice": {"datum": "2028-02-29", "schritte": [], "konfig": {"ho_modus": "nur"}},
    "nur-buero": {"datum": "2028-02-29", "schritte": [], "konfig": {"ho_modus": "kein"}},
}

TREIBER = """<script>
const FAELLE = %(faelle)s;
const warte = ms => new Promise(r => setTimeout(r, ms));
const sichtbar = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden";
function zustand(w) {
  const q = s => w.querySelector(s), v = s => q(s) ? q(s).value : null, mehr = q('[data-schnell="mehr"]');
  return {ho: v("#e-ho"), dst: v("#e-dst"), art: v("#e-art"), kommen: v("#e-kommen"), gehen: v("#e-gehen"), notiz: v("#e-notiz"),
    artOptionen: [...w.querySelectorAll("#e-art option")].map(o => o.value),
    mehrSichtbar: sichtbar(q("#e-mehr")), mehrExpanded: mehr ? mehr.getAttribute("aria-expanded") : null, mehrControls: mehr ? mehr.getAttribute("aria-controls") : null,
    pressed: Object.fromEntries([...w.querySelectorAll("[data-schnell]")].map(b => [b.dataset.schnell, b.getAttribute("aria-pressed")])),
    knoepfe: [...w.querySelectorAll("[data-schnell]")].map(b => { const r = b.getBoundingClientRect(); return {k: b.dataset.schnell, text: b.textContent.trim(), h: r.height, w: r.width, t: r.top}; }),
    fokus: document.activeElement ? document.activeElement.id : "",
    freiSichtbar: sichtbar(q("#frei-zeile")),
    details: [...w.querySelectorAll("details")].map(d => ({titel: d.querySelector("summary").textContent.trim(), offen: d.open})),
    karten: [...w.querySelectorAll("section")].map(s => ({titel: (document.getElementById(s.getAttribute("aria-labelledby")) || {}).textContent || "",
      kopf: (document.getElementById(s.getAttribute("aria-labelledby")) || {}).tagName || "", art: !!s.querySelector("#e-art"), mehr: !!s.querySelector('[data-schnell="mehr"]'),
      ho: !!s.querySelector("#e-ho"), kommen: !!s.querySelector("#e-kommen"), notiz: !!s.querySelector("#e-notiz"), notizTyp: (s.querySelector("#e-notiz") || {}).tagName || "",
      frei: !!s.querySelector("#frei-zeile"), t: s.getBoundingClientRect().top})),
    fehler: (q("#e-fehler") || {}).textContent || "", text: w.innerText, html: w.innerHTML,
    blattAuf: document.querySelector("#blatt").classList.contains("auf"), seiteBreit: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1};
}
async function schritt(w, s) {
  const [was, a, b] = s;
  if (was === "tipp") w.querySelector(`[data-schnell="${a}"]`).click();
  else if (was === "waehle") { const e = w.querySelector("#e-art"); e.value = a; e.dispatchEvent(new Event("change")); }
  else if (was === "feld") { const e = w.querySelector(a); e.value = b; e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("blur")); }
  else if (was === "speichern") w.querySelector("#e-ok").click();
  else if (was === "abbrechen") w.querySelector("#e-zu").click();
  else if (was === "weiter") document.querySelector("#frage-nein").click();
  else if (was === "verwerfen") { await warte(400); document.querySelector("#frage-ja").click(); }   // Schließen mit Eingaben fragt seit 05.12.2026 (Tippsperre 350 ms)
  await warte(60);
}
async function lauf(name) {
  const fall = FAELLE[name], A = __A, GESENDET = [];
  api = async (m, p, b) => {
    GESENDET.push([m, p, b === undefined ? null : JSON.parse(JSON.stringify(b))]);
    if (m !== "GET") { if (fall.putFehler) throw new Error(fall.putFehler); return {ok: true}; }
    if (p in A) return JSON.parse(JSON.stringify(A[p]));
    throw new Error("fehlt " + p);
  };
  KONFIG = {...A["/konfig"].werte, ...(fall.konfig || {})};
  try { localStorage.clear(); } catch (e) { /* ohne Speicher gilt der Standard */ }
  darstellung(); document.body.dataset.seite = "monat";
  const monat = JSON.parse(JSON.stringify(A[`/monat/${+fall.datum.slice(0, 4)}/${+fall.datum.slice(5, 7)}`]));
  if (fall.alt) Object.assign(monat.tage.find(t => t.datum === fall.datum), fall.alt);
  window.monatDaten = monat; window.famAktiv = monat.familientage_aktiv;
  await tagBearbeiten(fall.datum);
  await warte(60);
  const w = document.querySelector("#blatt-inh"), start = zustand(w);
  for (const s of fall.schritte) await schritt(w, s);
  return {start, ende: zustand(w), gesendet: GESENDET, design: document.body.dataset.design};
}
(async () => {
  const name = new URLSearchParams(location.search).get("fall");
  let aus;
  try { aus = await lauf(name); } catch (e) { aus = {fehler: String(e && e.stack || e)}; }
  parent.__fertig(name, aus);
})();
</script>"""

AUSSEN = """<!doctype html><body style="margin:0"><script>
const LISTE = %s, erg = {}; let k = 0;
window.__fertig = (n, a) => { erg[n] = a; setTimeout(naechster, 0); };
function naechster() {
  document.getElementById("f")?.remove();
  if (k >= LISTE.length) { const p = document.createElement("pre"); p.id = "aus"; p.textContent = JSON.stringify(erg); document.body.append(p); return; }
  const n = LISTE[k++], f = document.createElement("iframe");
  f.id = "f"; f.style.cssText = "border:0;width:375px;height:900px"; f.src = "innen.html?fall=" + encodeURIComponent(n); document.body.append(f);
}
naechster();
</script></body>"""


class Dienst:
    """Echter Dienst (server.erstellen) in einem Wegwerf-Ordner mit den Abschnitten und Tagen der Fälle; nur erfundene Daten."""

    def __init__(self):
        """Startet einen Server in einem Wegwerf-Ordner, erlaubt Stempeln über Mitternacht und legt die Abschnitte und Tage der Handrechnung
        an."""
        konfig.zuruecksetzen()
        self.httpd, self.db = server.erstellen(tempfile.mkdtemp(prefix="gegen-tagblatt-"), 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        konfig.setzen({"stempel_mitternacht": True})          # nur für den Tag über Mitternacht (Gehen 26:00)
        self.db.abschnitt_speichern(Abschnitt(date(2030, 3, 1), date(2030, 3, 31), 20, "teilzeit"))
        self.db.abschnitt_speichern(Abschnitt(date(2030, 4, 1), date(2030, 4, 30), 0, "elternzeit"))
        self.db.abschnitt_speichern(Abschnitt(date(2030, 5, 1), date(2030, 5, 31), 14, "teilzeit", "Mo,Di", tagesminuten="Mo:480,Di:360"))
        for datum, anfrage in TAGE.items():
            s, inhalt = self.senden("PUT", "/api/tag", {"datum": datum, **anfrage})
            assert s == 200, f"Tag {datum} nicht angelegt: {s} {inhalt[:200]!r}"

    def beenden(self):
        """Dienst anhalten, Regeln zurück auf ab Werk."""
        self.httpd.shutdown()
        self.httpd.server_close()
        konfig.zuruecksetzen()

    def senden(self, methode, pfad, koerper=None, kopf=None):
        """Anfrage von der eigenen Seite mit JSON-Kopf (kopf ergänzt oder ersetzt Kopfzeilen) -> (Status, Inhalt als Bytes)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            standard = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}"}
            c.request(methode, pfad, body=json.dumps(koerper).encode() if koerper is not None else None, headers={**standard, **(kopf or {})})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def json(self, pfad):
        """GET pfad als JSON (Status 200 verlangt)."""
        s, inhalt = self.senden("GET", pfad)
        assert s == 200, f"{pfad}: {s}"
        return json.loads(inhalt)

    def tag(self, iso):
        """Gespeicherter Tag (regeln.Tag) oder None."""
        return next((t for t in self.db.tage(int(iso[:4])) if t.datum.isoformat() == iso), None)

    def zeile(self, iso):
        """Tageszeile aus GET /api/monat."""
        return next(z for z in self.json(f"/api/monat/{int(iso[:4])}/{int(iso[5:7])}")["tage"] if z["datum"] == iso)


_dienst = None


def setUpModule():
    """Ein Dienst für alle Klassen dieser Datei."""
    global _dienst
    _dienst = Dienst()


def tearDownModule():
    """Dienst anhalten."""
    if _dienst:
        _dienst.beenden()


def _innen() -> str:
    """index.html ohne anlauf.js, Stile und Skripte per base aus app/web, Antworten des Dienstes und Treiber eingesetzt."""
    index = lesen("index.html")
    assert '<script src="anlauf.js"></script>' in index, "anlauf.js nicht mehr in index.html"
    index = index.replace('<script src="anlauf.js"></script>', "")
    antworten = {"/konfig": _dienst.json("/api/konfig")}
    for j, m in MONATE:
        antworten[f"/monat/{j}/{m}"] = _dienst.json(f"/api/monat/{j}/{m}")
    daten = f'<base href="{pathlib.Path(WEB).resolve().as_uri()}/"><script>window.__A = {json.dumps(antworten)};</script>'
    return index.replace("<head>", "<head>" + daten, 1).replace("</body>", TREIBER % {"faelle": json.dumps(FAELLE)} + "</body>")


@functools.lru_cache(maxsize=None)
def messen() -> dict:
    """Ein Chrome ohne Fenster spielt alle FAELLE nacheinander durch, je in einem iframe mit 375 px. Rückgabe: Fallname -> Ergebnis oder {"fehler"}."""
    with tempfile.TemporaryDirectory(prefix="pruef-tagblatt-", ignore_cleanup_errors=True) as ordner:
        pathlib.Path(ordner, "innen.html").write_text(_innen(), encoding="utf-8")
        seite = pathlib.Path(ordner, "aussen.html")
        seite.write_text(AUSSEN % json.dumps(list(FAELLE)), encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              "--virtual-time-budget=120000", "--window-size=1000,1000", "--dump-dom", seite.as_uri()],
                             capture_output=True, text=True, encoding="utf-8", timeout=600)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, "Lauf ohne Ergebnis: " + aus.stderr[-800:]
    return json.loads(html.unescape(treffer.group(1)))


def fall(name: str) -> dict:
    """Ergebnis eines Falls; AssertionError, wenn das Blatt nicht geöffnet werden konnte."""
    m = messen()[name]
    if "fehler" in m:
        raise AssertionError(f"{name}: Blatt nicht geöffnet: {m['fehler'][:600]}")
    return m


class EineMessung:
    """Mixin: misst einmal je Klasse (messen()). Mit setUpClass startet tests_laufen die Klasse als Ganzes statt je Methode in einem eigenen Prozess,
    der den ganzen Chrome-Lauf wiederholt (29.11.2026: zusammen 221 s statt rund 8 s je Klasse)."""

    @classmethod
    def setUpClass(cls):
        """Misst vor dem ersten Test der Klasse."""
        super().setUpClass()
        messen()


def schreiben(m: dict) -> list:
    """Aufgezeichnete Schreib-Anfragen (PUT, POST, DELETE, PATCH) eines Falls."""
    return [g for g in m["gesendet"] if g[0] in SCHREIBEN]


@MIT_CHROME
class KeinSofortSpeichern(EineMessung, unittest.TestCase):
    """Ein Tipp auf eine Art (auch „Mehr“ und das Auswahlfeld) schreibt nichts; erst „Speichern“ schickt genau ein PUT /tag."""

    def test_tipp_auf_jede_art_schreibt_nichts(self):
        for name in ("frisch-ho", "frisch-dst", "frisch-krank", "frisch-mehr", "mehr-zu", "teilzeit", "urlaub-zu-ho", "nur-ho-zu-buero", "gemischt-ho",
                     "mitternacht-buero", "frei-getippt"):
            with self.subTest(fall=name):
                self.assertEqual(schreiben(fall(name)), [])

    def test_abbrechen_nach_vielen_tipps_laesst_den_tag_unveraendert(self):
        m = fall("abbrechen")
        self.assertEqual(schreiben(m), [])
        self.assertFalse(m["ende"]["blattAuf"], "Blatt nach „Abbrechen“ noch offen")
        self.assertIsNone(_dienst.tag("2028-02-24"))

    def test_weiter_bearbeiten_laesst_die_eingaben_stehen(self):
        # Schließen mit Eingaben fragt (Auftrag 05.12.2026); „Weiter bearbeiten“ lässt Blatt und Eingabe stehen, nichts wird gesendet
        m = fall("weiter-bearbeiten")
        self.assertEqual(schreiben(m), [])
        self.assertTrue(m["ende"]["blattAuf"])
        self.assertEqual(m["ende"]["notiz"], "nur getippt")

    def test_nach_weiter_bearbeiten_fragt_schliessen_wieder(self):
        m = fall("fragt-wieder")
        self.assertTrue(m["ende"]["blattAuf"])
        self.assertIn("Weiter bearbeiten", m["ende"]["text"])

    def test_speichern_schickt_genau_einmal_die_werte_des_blatts(self):
        m = fall("frisch-speichern")
        w = schreiben(m)
        self.assertEqual(len(w), 1, w)
        methode, pfad, koerper = w[0]
        self.assertEqual((methode, pfad), ("PUT", "/tag"))
        self.assertEqual((koerper["datum"], koerper["ho"], koerper["dst"], koerper["art"]), ("2028-02-22", "08:00", "", ""))

    def test_gespeicherter_tag_im_dienst(self):
        # Der aufgezeichnete Körper geht an den echten Dienst: Di 22.02.2028 mit 08:00 Homeoffice, ohne Art
        koerper = schreiben(fall("frisch-speichern"))[0][2]
        s, inhalt = _dienst.senden("PUT", "/api/tag", koerper)
        self.assertEqual(s, 200, inhalt)
        t = _dienst.tag("2028-02-22")
        self.assertEqual((t.ho, t.dst, t.art), (480, 0, ""))


@MIT_CHROME
class Vorbelegung(EineMessung, unittest.TestCase):
    """Stunden nach dem Tipp = Tagessoll des Tages (Handrechnung oben); vorhandene Werte bleiben, nur der Ort wechselt."""

    def assertVorbelegt(self, name, ho, dst, art=""):
        """Prüft, dass das Blatt im Fall name nach dem Tipp HO, Büro und Art wie erwartet vorbelegt."""
        e = fall(name)["ende"]
        self.assertEqual((e["ho"], e["dst"], e["art"]), (ho, dst, art), name)

    def test_schaltjahr_faschingsdienstag_halber_tag(self):
        # 29.02.2028 ist Faschingsdienstag (Ostern 16.04.2028): Soll 4 Stunden ab Werk
        self.assertVorbelegt("frisch-ho", "04:00", "")
        self.assertVorbelegt("frisch-dst", "", "04:00")

    def test_teilzeit_halbes_soll(self):
        self.assertVorbelegt("teilzeit", "04:00", "")

    def test_stunden_je_tag(self):
        self.assertVorbelegt("tagesminuten", "", "06:00")

    def test_ohne_soll_bleibt_leer_statt_null(self):
        for name in ("elternzeit", "feiertag", "silvester"):
            with self.subTest(fall=name):
                self.assertVorbelegt(name, "", "")
        self.assertVorbelegt("neujahr", "", "")

    def test_krank_ganzer_tag_ohne_stunden(self):
        self.assertVorbelegt("frisch-krank", "", "", "krank")
        self.assertEqual(fall("frisch-krank")["ende"]["pressed"].get("krank"), "true")

    def test_vorhandene_stunden_wechseln_nur_den_ort(self):
        self.assertVorbelegt("nur-ho-zu-buero", "", "06:00")

    def test_gemischter_tag_bleibt(self):
        self.assertVorbelegt("gemischt-ho", "03:00", "04:00")

    def test_uhrzeiten_ueber_mitternacht_bleiben(self):
        e = fall("mitternacht-buero")["ende"]
        self.assertEqual((e["kommen"], e["gehen"], e["art"]), ("18:00", "26:00", ""))

    def test_geplanter_urlaub_zu_homeoffice_bekommt_das_tagessoll(self):
        # Der Tag hat Urlaub; der Tipp auf Homeoffice macht ihn zum Arbeitstag: vorbelegt wird das Tagessoll 08:00 (Auftrag: „Stunden = Tagessoll des Tages“)
        self.assertVorbelegt("urlaub-zu-ho", "08:00", "")


@MIT_CHROME
class Mehr(EineMessung, unittest.TestCase):
    """„Mehr“ klappt nur das Auswahlfeld auf (aria-expanded, Fokus ins Feld), öffnet nichts anderes; offen von Anfang an bei einer Art ohne Knopf."""

    def test_frischer_tag_zu(self):
        s = fall("frisch-mehr")["start"]
        self.assertFalse(s["mehrSichtbar"])
        self.assertEqual((s["mehrExpanded"], s["mehrControls"]), ("false", "e-mehr"))

    def test_tipp_klappt_auf_mit_fokus(self):
        m = fall("frisch-mehr")
        e = m["ende"]
        self.assertTrue(e["mehrSichtbar"])
        self.assertEqual((e["mehrExpanded"], e["fokus"]), ("true", "e-art"))
        self.assertEqual([d["offen"] for d in e["details"]], [d["offen"] for d in m["start"]["details"]], "„Mehr“ darf die Zeiten nicht auf- oder zuklappen")

    def test_zweiter_tipp_klappt_zu(self):
        e = fall("mehr-zu")["ende"]
        self.assertFalse(e["mehrSichtbar"])
        self.assertEqual(e["mehrExpanded"], "false")

    def test_feld_hat_urlaub_und_gleittag(self):
        opt = fall("frisch-mehr")["ende"]["artOptionen"]
        for art in ("", "urlaub", "gleittag", "krank_dienst"):
            self.assertIn(art, opt)

    def test_geplanter_urlaub_offen(self):
        s = fall("urlaub-da")["start"]
        self.assertTrue(s["mehrSichtbar"])
        self.assertEqual((s["mehrExpanded"], s["art"]), ("true", "urlaub"))
        self.assertNotIn("true", [v for k, v in s["pressed"].items() if k != "mehr"])

    def test_krank_im_dienst_offen(self):
        s = fall("kd-da")["start"]
        self.assertTrue(s["mehrSichtbar"])
        self.assertEqual(s["art"], "krank_dienst")

    def test_krank_mit_attest_zu_und_knopf_krank_gewaehlt(self):
        s = fall("attest-da")["start"]
        self.assertFalse(s["mehrSichtbar"])
        self.assertEqual(s["pressed"].get("krank"), "true")


@MIT_CHROME
class Karten(EineMessung, unittest.TestCase):
    """Zwei Karten, Reihenfolge, Inhalt, Aufklapper, Tippflächen, ein Ort im Profil."""

    def test_zwei_karten_in_reihenfolge(self):
        k = fall("frisch-ho")["start"]["karten"]
        self.assertEqual([x["titel"] for x in k], ["Art des Tages", "Zeiten"])
        self.assertLess(k[0]["t"], k[1]["t"])
        self.assertTrue(all(re.fullmatch(r"H[2-6]", x["kopf"]) for x in k), "Kartentitel sind Überschriften")

    def test_art_nur_oben_zeiten_nur_unten(self):
        art, zeiten = fall("frisch-ho")["start"]["karten"]
        self.assertTrue(art["art"] and art["mehr"])
        self.assertFalse(art["ho"] or art["kommen"] or art["notiz"])
        self.assertFalse(zeiten["art"] or zeiten["mehr"])
        self.assertTrue(zeiten["ho"] and zeiten["kommen"] and zeiten["notiz"])

    def test_anmerkung_ist_textfeld(self):
        self.assertIn(fall("frisch-ho")["start"]["karten"][1]["notizTyp"], ("INPUT", "TEXTAREA"))

    def test_aufklapper(self):
        frisch = fall("frisch-ho")["start"]["details"]
        self.assertEqual([(d["titel"], d["offen"]) for d in frisch], [("Tageserfassung", True), ("Einzelerfassung", False)])
        self.assertEqual([d["offen"] for d in fall("mitternacht-buero")["start"]["details"]], [True, True], "Tag mit Kommen–Gehen: Einzelerfassung offen")

    def test_knoepfe_und_tippflaechen(self):
        s = fall("frisch-ho")["start"]
        self.assertEqual([(k["k"], k["text"]) for k in s["knoepfe"]], [("ho", "Homeoffice"), ("dst", "Büro"), ("krank", "Krank"), ("mehr", "Mehr")])
        for k in s["knoepfe"]:
            self.assertGreaterEqual(min(k["h"], k["w"]), MIN_TIPP - 0.5, k)
        self.assertFalse(s["seiteBreit"], "waagerechtes Rollen bei 375 px")

    def test_ein_ort_im_profil(self):
        self.assertEqual([k["k"] for k in fall("nur-homeoffice")["start"]["knoepfe"]], ["ho", "krank", "mehr"])
        self.assertEqual([k["k"] for k in fall("nur-buero")["start"]["knoepfe"]], ["dst", "krank", "mehr"])


@MIT_CHROME
class Freigabe(EineMessung, unittest.TestCase):
    """„Über 10 Stunden freigegeben“ nur an oder über der Tagesgrenze der Regeln (vor KAPPZEIT_AB fest 10 Stunden) oder schon gesetzt."""

    def test_grenzen(self):
        for name, sichtbar in (("frei-an-grenze", True), ("frei-darunter", False), ("frei-alt-10", True), ("frei-alt-9-mit-regel", False),
                               ("frei-neu-9-mit-regel", True), ("frisch-ho", False)):
            with self.subTest(fall=name):
                self.assertEqual(fall(name)["start"]["freiSichtbar"], sichtbar)

    def test_erscheint_beim_tippen(self):
        m = fall("frei-getippt")
        self.assertFalse(m["start"]["freiSichtbar"])
        self.assertTrue(m["ende"]["freiSichtbar"])


@MIT_CHROME
class Speichern(EineMessung, unittest.TestCase):
    """Was „Speichern“ schickt, nimmt der echte Dienst so an; Fehler öffnen den passenden Aufklapper, Eingaben bleiben."""

    def test_krank_ueber_eintraegen_raeumt_den_tag(self):
        w = schreiben(fall("eintraege-krank"))
        self.assertEqual(len(w), 1)
        s, inhalt = _dienst.senden("PUT", "/api/tag", w[0][2])
        self.assertEqual(s, 200, inhalt)
        t = _dienst.tag("2028-02-10")
        self.assertEqual((t.art, t.ho, t.dst), ("krank", 0, 0))
        self.assertFalse(_dienst.zeile("2028-02-10").get("eintraege"), "Einträge nach Krank noch da")

    def test_vorbelegt_dann_urlaub_gewaehlt(self):
        # Tipp Homeoffice (08:00 vorbelegt), dann „Mehr“ › Erholungsurlaub, Speichern. Auftrag: „Tipp wählt die Art und belegt das Blatt vor“ (auch alles unter
        # „Mehr“); Urlaub ist ein ganzer Tag wie Krank. Die nur vorbelegten Stunden dürfen nicht mitgespeichert werden (sonst Saldo +08:00 an einem Urlaubstag).
        # Der Kern nimmt eine Art mit Stunden an (gearbeitet am Urlaubstag); geprüft wird, dass die Vorbelegung des ersten Tipps nicht überlebt.
        w = schreiben(fall("vorbelegt-dann-urlaub"))
        self.assertEqual(len(w), 1)
        self.assertEqual(w[0][2]["art"], "urlaub")
        s, inhalt = _dienst.senden("PUT", "/api/tag", w[0][2])
        if s == 200:
            t = _dienst.tag("2028-02-21")
            self.assertEqual((t.art, t.ho + t.dst), ("urlaub", 0), "vorbelegte Stunden des Homeoffice-Tipps nach Wahl Urlaub mitgespeichert")
        else:
            self.fail(f"Urlaub nach Vorbelegung abgelehnt ({s}): {inhalt[:200]!r}")

    def test_fehler_oeffnet_einzelerfassung_und_eingaben_bleiben(self):
        e = fall("fehler-oeffnet")["ende"]
        self.assertTrue(e["blattAuf"])
        self.assertEqual(dict((d["titel"], d["offen"]) for d in e["details"]).get("Einzelerfassung"), True)
        self.assertEqual((e["kommen"], e["gehen"]), ("08:00", "12:00"))
        self.assertIn(FEHLER_KG, e["fehler"])


@MIT_CHROME
class OhneVermerkUndVorlagen(EineMessung, unittest.TestCase):
    """Alte Antwort mit Vermerk und „geprüft“: nichts davon im Blatt; keine Vorlagen-Knöpfe; die Anmerkung bleibt."""

    def test_nichts_altes_im_blatt(self):
        s = fall("alte-felder")["start"]
        for wort in ALTE_WOERTER:
            self.assertNotIn(wort, s["text"])
        self.assertNotIn("e-vermerk", s["html"])
        self.assertEqual(s["notiz"], "Akte")

    def test_frisches_blatt_ohne_vorlagen(self):
        s = fall("frisch-ho")["start"]
        for wort in ALTE_WOERTER:
            self.assertNotIn(wort, s["text"])


class RoutenMitAltenFeldern(unittest.TestCase):
    """PUT /api/tag einer Seite alter Version: Vermerk und „geprüft“ still ignoriert, Schutzregeln unverändert, Fehler ohne Echo."""

    BOESE = "<img src=x onerror=alert(1)>"

    def test_alte_felder_still_ignoriert_ohne_echo(self):
        s, inhalt = _dienst.senden("PUT", "/api/tag", {"datum": "2029-01-02", "ho": "08:00", "art": "", "vermerk": self.BOESE, "geprueft": 7})
        self.assertEqual(s, 200, inhalt)
        self.assertNotIn(b"onerror", inhalt)
        t = _dienst.tag("2029-01-02")
        self.assertEqual((t.ho, t.notiz), (480, ""))
        self.assertFalse(hasattr(t, "vermerk"))

    def test_ohne_json_kopf_und_von_fremder_seite_nichts_geschrieben(self):
        koerper = {"datum": "2029-01-03", "ho": "08:00", "art": "", "vermerk": "dienstreise"}
        self.assertEqual(_dienst.senden("PUT", "/api/tag", koerper, {"Content-Type": "text/plain"})[0], 415)
        for kopf in ({"Origin": "http://fremd.example"}, {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(_dienst.senden("PUT", "/api/tag", koerper, kopf)[0], 403, kopf)
        self.assertIsNone(_dienst.tag("2029-01-03"))

    def test_grenzen_ohne_echo(self):
        for datum in ("1969-12-31", "2201-01-01", "2029-02-29"):          # 2029 ist kein Schaltjahr
            with self.subTest(datum=datum):
                s, inhalt = _dienst.senden("PUT", "/api/tag", {"datum": datum, "ho": "08:00", "art": "", "vermerk": self.BOESE})
                self.assertEqual(s, 400)
                self.assertNotIn(b"onerror", inhalt)          # eingabe.datum nennt das Datum gekürzt (älter als dieser Zweig); das alte Feld vermerk nie

    def test_antworten_ohne_alte_felder(self):
        _dienst.senden("PUT", "/api/tag", {"datum": "2029-01-04", "dst": "07:00", "art": "", "notiz": "Akte", "vermerk": "fortbildung", "geprueft": 1})
        for pfad in ("/api/monat/2029/1", "/api/woche/2029/1"):
            with self.subTest(pfad=pfad):
                tage = _dienst.json(pfad)["tage"]
                self.assertTrue(tage)
                for z in tage:
                    self.assertFalse({"vermerk", "geprueft"} & set(z), z["datum"])
        s, csv = _dienst.senden("GET", "/api/monat/2029/1.csv")
        self.assertEqual(s, 200)
        for wort in ("Vermerk", "Fortbildung", "geprüft"):
            self.assertNotIn(wort, csv.decode("utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
