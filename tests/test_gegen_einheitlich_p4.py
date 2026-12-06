# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Paket P4 der Design-Einheitlichkeit (Tag-Blatt und Stempeluhr), nur aus dem Auftrag geschrieben (einheitlich.md, Abschnitt 1 und 3 „P4“).

Abnahme laut Auftrag, hier im gezeichneten Blatt geprüft (nicht im Quelltext):
- Keine Klassen `vb`/`einzelheiten` mehr, Aufklapper im Tag-Blatt sind `details.auf`, „Einzelerfassung“ hat eine id.
- Jedes Feld hat einen Namen über sein Label (Formularfeld: `<label for>`); jedes `for` zeigt auf ein Feld; die Ortswahl ist eine beschriftete Gruppe.
- Fehler beim Speichern: Der Aufklapper mit dem genannten Feld geht auf, das Feld ist als fehlerhaft markiert (aria-invalid, aria-describedby auf den
  Fehlerkasten), der Fokus bleibt im Blatt, keine Eingabe geht verloren, das Blatt bleibt offen.
- Stempeluhr: zentrierte Hinweise nur über `.hinweis.mitte` (kein `data-stil=text-align`), Aktionen in EINER Knopfreihe, `prim` zuerst,
  höchstens ein `prim` je Blatt (Ausnahme `.knoepfe.gross` mit der Ortswahl, Abschnitt 4), gefährliche Aktion ganz hinten.
- Tastatur: keine positive tabindex, beide Aufklapper per Tab erreichbar, „Speichern“ kommt nach den Feldern.

Technik wie test_gegen_tagblatt_2511: echter Dienst mit erfundenen Tagen, index.html ohne anlauf.js in Chrome ohne Fenster (375 px), api() durch
einen Rekorder ersetzt (GET aus Antworten des Dienstes, Schreiben nur aufgezeichnet oder mit einem erfundenen Fehler abgelehnt)."""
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
import test_gegen_tagblatt_2511 as tb  # noqa: E402  (nur der Dienst mit seinen erfundenen Tagen; seine Testklassen laufen hier nicht)
from test_pruef_design import BROWSER  # noqa: E402
from webtext import WEB, lesen  # noqa: E402

MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
FEHLER_KG = "Kommen und Gehen: bitte prüfen."            # erfundene Meldung, beginnt wie der Feld-Schlüssel „Kommen und Gehen“
FEHLER_ALLG = "Speichern ging nicht."                    # erfundene Meldung ohne Feld
FEHLER_STEMPEL = "Beginn: bitte prüfen."
MONATE = [(2028, 2)]

TREIBER = r"""<script>
const warte = ms => new Promise(r => setTimeout(r, ms));
const sichtbar = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden";
const heuteIso = (plus = 0) => { const d = new Date(); d.setDate(d.getDate() + plus); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
// Zugänglicher Name eines Felds (vereinfacht wie im Browser): aria-labelledby, aria-label, label[for], umschließendes label
function name(e) {
  const by = e.getAttribute("aria-labelledby");
  if (by) return by.split(/\s+/).map(i => (document.getElementById(i) || {}).textContent || "").join(" ").trim();
  if (e.getAttribute("aria-label")) return e.getAttribute("aria-label").trim();
  if (e.id) { const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`); if (l) return l.textContent.trim(); }
  return (e.closest("label") || {}).textContent?.trim() || "";
}
function bild(w) {
  const felder = [...w.querySelectorAll("input:not([type=hidden]),select,textarea")];
  return {
    details: [...w.querySelectorAll("details")].map(d => ({id: d.id, klasse: d.className, titel: d.querySelector("summary").textContent.trim(), offen: d.open})),
    alteKlassen: w.querySelectorAll(".vb, .einzelheiten").length,
    stilZentriert: w.querySelectorAll('[data-stil*="text-align"]').length,
    inlineZentriert: [...w.querySelectorAll("[style]")].filter(e => /text-align/.test(e.getAttribute("style"))).length,
    felder: felder.map(e => ({id: e.id, name: name(e), wert: e.value})),
    forOhneZiel: [...w.querySelectorAll("label[for]")].map(l => l.htmlFor).filter(i => !document.getElementById(i)),
    ortGruppe: (() => { const g = w.querySelector("#e-ort"); return g ? {rolle: g.getAttribute("role") || "", name: name(g)} : null; })(),
    reihen: [...w.querySelectorAll(".knoepfe")].map(r => ({gross: r.classList.contains("gross"), knoepfe: [...r.querySelectorAll("button")].map(b => ({id: b.id, text: b.textContent.trim(), prim: b.classList.contains("prim"), gef: b.classList.contains("gef")}))})),
    mitte: [...w.querySelectorAll(".hinweis.mitte")].map(p => ({text: p.textContent.trim(), ausrichtung: getComputedStyle(p).textAlign})),
    tabPositiv: [...w.querySelectorAll("[tabindex]")].filter(e => e.tabIndex > 0).map(e => e.id || e.tagName),
    tabfolge: [...w.querySelectorAll("a[href],button,input,select,textarea,summary,[tabindex]")].filter(e => e.tabIndex >= 0 && !e.disabled && sichtbar(e)).map(e => e.id || (e.tagName === "SUMMARY" ? "summary:" + e.textContent.trim() : e.tagName)),
    fokusImBlatt: w.contains(document.activeElement), fokus: document.activeElement ? document.activeElement.id : "",
    fehler: ((w.querySelector("#e-fehler") || w.querySelector("#s-fehler")) || {}).textContent || "",
    fehlerAlarm: !!w.querySelector("#e-fehler [role=alert], #s-fehler [role=alert]"),
    invalid: [...w.querySelectorAll('[aria-invalid="true"]')].map(e => ({id: e.id, beschrieben: e.getAttribute("aria-describedby") || ""})),
    blattAuf: document.querySelector("#blatt").classList.contains("auf"),
  };
}
const feld = (w, s, wert) => { const e = w.querySelector(s); e.value = wert; e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("blur")); };
// Tastatur: Fokus auf den Knopf, dann auslösen (wie Enter)
const druecke = async (w, s) => { const b = w.querySelector(s); b.focus(); b.click(); await warte(80); };
const tag = async (datum) => { window.monatDaten = JSON.parse(JSON.stringify(__A[`/monat/${+datum.slice(0, 4)}/${+datum.slice(5, 7)}`])); window.famAktiv = monatDaten.familientage_aktiv; await tagBearbeiten(datum); await warte(60); };
const laeuft = (startDatum) => ({laeuft: true, art: "ho", start_text: "08:00", start_datum: startDatum, start: startDatum + "T08:00", sekunden: 3600, t0: Date.now(), heute: {ho: "", dst: ""}, live: []});
const FAELLE = {
  "tag-frisch": async (w) => { await tag("2028-02-22"); },
  "tag-bloecke": async (w) => { await tag("2028-02-10"); },
  "tag-fehler-feld": async (w) => {
    await tag("2028-02-25"); const z = w(); z.querySelector("#e-einzel").open = true;
    feld(z, "#e-kommen", "08:00"); feld(z, "#e-gehen", "12:00"); feld(z, "#e-notiz", "bleibt stehen");
    z.querySelector("#e-einzel").open = false; await warte(30);
    FEHLER.put = %(fkg)s; await druecke(z, "#e-ok");
  },
  "tag-fehler-allgemein": async (w) => {
    await tag("2028-02-25"); const z = w(); feld(z, "#e-ho", "03:00"); feld(z, "#e-notiz", "Notiz");
    FEHLER.put = %(fallg)s; await druecke(z, "#e-ok");
  },
  "stempel-kommen": async (w) => { stempelDaten = {laeuft: false, heute: {ho: "", dst: ""}}; await stempelBlatt(); await warte(40); },
  "stempel-kommen-fehler": async (w) => {
    stempelDaten = {laeuft: false, heute: {ho: "", dst: ""}}; await stempelBlatt(); await warte(40);
    const z = w(); feld(z, "#s-beginn", "07:45"); z.querySelector("#s-art button:last-child").click();
    FEHLER.put = %(fst)s; await druecke(z, "#s-start");
  },
  "stempel-laeuft": async (w) => { stempelDaten = laeuft(heuteIso()); await stempelBlatt(); await warte(40); },
  "stempel-laeuft-fehler": async (w) => {
    stempelDaten = laeuft(heuteIso()); await stempelBlatt(); await warte(40);
    const z = w(); feld(z, "#s-ende", "12:30"); feld(z, "#s-pause", "00:45");
    FEHLER.put = %(fallg)s; await druecke(z, "#s-stop");
  },
  "gehen-vergessen": async (w) => { stempelDaten = laeuft(heuteIso(-1)); gehenVergessenBlatt(480); await warte(40); },
  "schnell-kommen": async (w) => { stempelDaten = {laeuft: false, heute: {}}; schnellKommen(); await warte(40); },
  "weiter": async (w) => { stempelDaten = {laeuft: false, heute: {}}; weiterMachen(); await warte(40); },
};
const FEHLER = {put: ""};
(async () => {
  const name = new URLSearchParams(location.search).get("fall"), A = __A, GESENDET = [];
  let aus;
  try {
    api = async (m, p, b) => {
      if (m === "GET") { if (p in A) return JSON.parse(JSON.stringify(A[p])); throw new Error("fehlt " + p); }
      GESENDET.push([m, p, b === undefined ? null : JSON.parse(JSON.stringify(b))]);
      if (FEHLER.put) throw new Error(FEHLER.put);
      return {ok: true};
    };
    KONFIG = {...A["/konfig"].werte};
    try { localStorage.clear(); sessionStorage.clear(); } catch (e) { /* ohne Speicher gilt der Standard */ }
    darstellung(); document.body.dataset.seite = "monat";
    const w = () => document.querySelector("#blatt-inh");
    await FAELLE[name](w);
    aus = {bild: bild(w()), gesendet: GESENDET};
  } catch (e) { aus = {fehler: String(e && e.stack || e)}; }
  parent.__fertig(name, aus);
})();
</script>"""

FAELLE = ["tag-frisch", "tag-bloecke", "tag-fehler-feld", "tag-fehler-allgemein", "stempel-kommen", "stempel-kommen-fehler", "stempel-laeuft",
          "stempel-laeuft-fehler", "gehen-vergessen", "schnell-kommen", "weiter"]


@functools.lru_cache(maxsize=None)
def messen() -> dict:
    """Ein Chrome ohne Fenster spielt alle FAELLE nacheinander durch (je ein iframe, 375 px). Rückgabe: Fallname -> {bild, gesendet} oder {fehler}."""
    dienst = tb.Dienst()
    try:
        antworten = {"/konfig": dienst.json("/api/konfig")}
        for j, m in MONATE:
            antworten[f"/monat/{j}/{m}"] = dienst.json(f"/api/monat/{j}/{m}")
    finally:
        dienst.beenden()
    index = lesen("index.html")
    assert '<script src="anlauf.js"></script>' in index, "anlauf.js nicht mehr in index.html"
    daten = f'<base href="{pathlib.Path(WEB).resolve().as_uri()}/"><script>window.__A = {json.dumps(antworten)};</script>'
    treiber = TREIBER % {"fkg": json.dumps(FEHLER_KG), "fallg": json.dumps(FEHLER_ALLG), "fst": json.dumps(FEHLER_STEMPEL)}
    innen = index.replace('<script src="anlauf.js"></script>', "").replace("<head>", "<head>" + daten, 1).replace("</body>", treiber + "</body>")
    with tempfile.TemporaryDirectory(prefix="gegen-p4-", ignore_cleanup_errors=True) as ordner:
        pathlib.Path(ordner, "innen.html").write_text(innen, encoding="utf-8")
        seite = pathlib.Path(ordner, "aussen.html")
        seite.write_text(tb.AUSSEN % json.dumps(FAELLE), encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              "--virtual-time-budget=60000", "--window-size=1000,1000", "--dump-dom", seite.as_uri()],
                             capture_output=True, text=True, encoding="utf-8", timeout=600)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, "Lauf ohne Ergebnis: " + aus.stderr[-800:]
    return json.loads(html.unescape(treffer.group(1)))


def bild(name: str) -> dict:
    """Zustand des Blatts nach dem Fall; AssertionError, wenn der Fall nicht lief."""
    m = messen()[name]
    if "fehler" in m:
        raise AssertionError(f"{name}: {m['fehler'][:600]}")
    return m["bild"]


def werte(b: dict) -> dict:
    """Feldwerte des Blatts als id -> Wert."""
    return {f["id"]: f["wert"] for f in b["felder"] if f["id"]}


@MIT_CHROME
class TagBlattAufklapper(unittest.TestCase):
    """Tages- und Einzelerfassung nutzen den gemeinsamen Aufklapper details.auf; die alten Stile vb/einzelheiten gibt es im Blatt nicht mehr."""

    def test_keine_alten_klassen_im_blatt(self):
        for fall in ("tag-frisch", "tag-bloecke"):
            self.assertEqual(bild(fall)["alteKlassen"], 0, fall)

    def test_jeder_aufklapper_ist_details_auf(self):
        details = bild("tag-frisch")["details"]
        self.assertEqual([d["titel"] for d in details], ["Tageserfassung", "Einzelerfassung"])
        for d in details:
            self.assertIn("auf", d["klasse"].split(), d)

    def test_einzelerfassung_hat_eine_id_und_ist_bei_leerem_tag_zu(self):
        einzel = bild("tag-frisch")["details"][1]
        self.assertTrue(einzel["id"])
        self.assertFalse(einzel["offen"])

    def test_einzelerfassung_offen_bei_eintraegen(self):
        self.assertTrue(bild("tag-bloecke")["details"][1]["offen"])


@MIT_CHROME
class TagBlattBeschriftung(unittest.TestCase):
    """Jedes Feld hat einen Namen, jedes label[for] zeigt auf ein vorhandenes Feld, die Ortswahl ist eine Gruppe mit dem Namen „Wo?“."""

    def test_jedes_feld_hat_einen_namen(self):
        for fall in ("tag-frisch", "tag-bloecke"):
            ohne = [f["id"] for f in bild(fall)["felder"] if not f["name"]]
            self.assertEqual(ohne, [], fall)

    def test_kein_label_zeigt_ins_leere(self):
        for fall in ("tag-frisch", "tag-bloecke"):
            self.assertEqual(bild(fall)["forOhneZiel"], [], fall)

    def test_namen_der_zeitfelder(self):
        namen = {f["id"]: f["name"] for f in bild("tag-frisch")["felder"]}
        for feld, text in (("e-ho", "Stunden HO"), ("e-dst", "Stunden Büro"), ("e-kommen", "Kommen"), ("e-gehen", "Gehen"), ("e-pause", "Pause"),
                           ("e-hv", "Homeoffice von"), ("e-db", "Büro bis"), ("e-notiz", "Anmerkung")):
            self.assertEqual(namen.get(feld), text, feld)

    def test_ortswahl_ist_beschriftete_gruppe(self):
        g = bild("tag-frisch")["ortGruppe"]
        self.assertIsNotNone(g)
        self.assertIn(g["rolle"], ("group", "radiogroup"))
        self.assertEqual(g["name"], "Wo?")


@MIT_CHROME
class TagBlattTastatur(unittest.TestCase):
    """Fokus-Reihenfolge: keine positive tabindex, beide Aufklapper erreichbar, „Speichern“ nach den Feldern und vor „Abbrechen“."""

    def test_keine_positive_tabindex(self):
        self.assertEqual(bild("tag-frisch")["tabPositiv"], [])

    def test_folge_der_aufklapper_und_knoepfe(self):
        folge = bild("tag-frisch")["tabfolge"]
        for teil in ("summary:Tageserfassung", "summary:Einzelerfassung", "e-notiz", "e-ok", "e-zu"):
            self.assertIn(teil, folge)
        self.assertLess(folge.index("summary:Tageserfassung"), folge.index("summary:Einzelerfassung"))
        self.assertLess(folge.index("e-notiz"), folge.index("e-ok"))
        self.assertLess(folge.index("e-ok"), folge.index("e-zu"))


@MIT_CHROME
class TagBlattFehler(unittest.TestCase):
    """Fehler mit Feld: Aufklapper geht auf, Feld markiert, Fokus im Blatt, Eingaben bleiben. Fehler ohne Feld: Blatt offen, Eingaben bleiben."""

    def test_aufklapper_mit_dem_feld_geht_auf(self):
        details = {d["titel"]: d["offen"] for d in bild("tag-fehler-feld")["details"]}
        self.assertTrue(details["Einzelerfassung"])

    def test_feld_ist_markiert_und_mit_der_meldung_verbunden(self):
        b = bild("tag-fehler-feld")
        self.assertIn({"id": "e-kommen", "beschrieben": "e-fehler"}, b["invalid"])
        self.assertIn(FEHLER_KG, b["fehler"])
        self.assertTrue(b["fehlerAlarm"])

    def test_fokus_bleibt_im_blatt(self):
        for fall in ("tag-fehler-feld", "tag-fehler-allgemein"):
            b = bild(fall)
            self.assertTrue(b["blattAuf"], fall)
            self.assertTrue(b["fokusImBlatt"], f"{fall}: Fokus bei {b['fokus']!r}")

    def test_eingaben_bleiben_nach_fehler_mit_feld(self):
        w = werte(bild("tag-fehler-feld"))
        self.assertEqual((w["e-kommen"], w["e-gehen"], w["e-notiz"]), ("08:00", "12:00", "bleibt stehen"))

    def test_eingaben_bleiben_nach_fehler_ohne_feld(self):
        b = bild("tag-fehler-allgemein")
        w = werte(b)
        self.assertEqual((w["e-ho"], w["e-notiz"]), ("03:00", "Notiz"))
        self.assertIn(FEHLER_ALLG, b["fehler"])

    def test_gesendet_wurde_genau_einmal(self):
        tage = [g for g in messen()["tag-fehler-feld"]["gesendet"] if g[1] == "/tag"]
        self.assertEqual(len(tage), 1)
        self.assertEqual((tage[0][2]["kommen"], tage[0][2]["gehen"]), ("08:00", "12:00"))


STEMPEL_BLAETTER = ("stempel-kommen", "stempel-laeuft", "gehen-vergessen", "schnell-kommen", "weiter")


@MIT_CHROME
class StempeluhrHinweise(unittest.TestCase):
    """Zentrierte Hinweise nur über .hinweis.mitte, sichtbar zentriert; kein text-align über data-stil oder style."""

    def test_kein_zentrieren_per_stil(self):
        for fall in STEMPEL_BLAETTER:
            b = bild(fall)
            self.assertEqual((b["stilZentriert"], b["inlineZentriert"]), (0, 0), fall)

    def test_hinweis_mitte_ist_zentriert(self):
        for fall in ("stempel-kommen", "stempel-laeuft", "schnell-kommen", "weiter"):
            mitte = bild(fall)["mitte"]
            self.assertEqual(len(mitte), 1, fall)
            self.assertEqual(mitte[0]["ausrichtung"], "center", fall)


@MIT_CHROME
class StempeluhrKnopfreihen(unittest.TestCase):
    """Eine Knopfreihe je Blatt (außer der großen Ortswahl), prim zuerst, höchstens ein prim, gefährliche Aktion ganz hinten."""

    def reihen(self, fall):
        """Liefert die Knöpfe jeder Knopfreihe außer der großen Ortswahl für den Fall."""
        return [r["knoepfe"] for r in bild(fall)["reihen"] if not r["gross"]]

    def test_kommen_blatt_eine_reihe(self):
        r = self.reihen("stempel-kommen")
        self.assertEqual([[k["id"] for k in x] for x in r], [["s-start", "s-hand"]])
        self.assertTrue(r[0][0]["prim"])

    def test_gehen_vergessen_eine_reihe_in_fester_folge(self):
        r = self.reihen("gehen-vergessen")
        self.assertEqual([[k["id"] for k in x] for x in r], [["gv-buchen", "gv-mehr", "gv-spaeter"]])
        self.assertEqual([k["prim"] for k in r[0]], [True, False, False])

    def test_laufende_uhr_prim_vorn_verwerfen_abgesetzt(self):
        # seit 05.12.2026: „Laufende Zeit verwerfen“ steht als Textknopf unter der Reihe, nicht mehr als letzter Knopf in ihr
        r = self.reihen("stempel-laeuft")
        self.assertEqual(len(r), 1)
        self.assertTrue(r[0][0]["prim"])
        self.assertNotIn("s-weg", [k["id"] for k in r[0]])

    def test_hoechstens_ein_prim_ausser_grosser_ortswahl(self):
        for fall in STEMPEL_BLAETTER:
            prim = [k["id"] for x in self.reihen(fall) for k in x if k["prim"]]
            self.assertLessEqual(len(prim), 1, f"{fall}: {prim}")

    def test_schnell_kommen_behaelt_grosse_ortswahl(self):
        gross = [r for r in bild("schnell-kommen")["reihen"] if r["gross"]]
        self.assertEqual([k["id"] for k in gross[0]["knoepfe"]], ["k-ho", "k-dst"])


@MIT_CHROME
class StempeluhrBeschriftungUndFehler(unittest.TestCase):
    """Jedes Feld der Stempel-Blätter hat einen Namen; ein Fehler lässt Blatt und Eingaben stehen und markiert das Feld oder den Knopf."""

    def test_jedes_feld_hat_einen_namen(self):
        for fall in STEMPEL_BLAETTER:
            ohne = [f["id"] for f in bild(fall)["felder"] if not f["name"]]
            self.assertEqual(ohne, [], fall)

    def test_kommen_fehler_eingaben_bleiben(self):
        b = bild("stempel-kommen-fehler")
        self.assertTrue(b["blattAuf"])
        self.assertEqual(werte(b)["s-beginn"], "07:45")
        self.assertIn(FEHLER_STEMPEL, b["fehler"])
        self.assertTrue(b["fehlerAlarm"])
        self.assertTrue(b["fokusImBlatt"], b["fokus"])

    def test_gehen_fehler_eingaben_bleiben(self):
        b = bild("stempel-laeuft-fehler")
        self.assertTrue(b["blattAuf"])
        w = werte(b)
        self.assertEqual((w["s-ende"], w["s-pause"]), ("12:30", "00:45"))
        self.assertIn(FEHLER_ALLG, b["fehler"])
        self.assertTrue(b["fokusImBlatt"], b["fokus"])

    def test_kommen_fehler_schickt_den_gewaehlten_ort(self):
        post = [g for g in messen()["stempel-kommen-fehler"]["gesendet"] if g[1] == "/stempel"]
        self.assertEqual(len(post), 1)
        self.assertEqual((post[0][2]["art"], post[0][2]["beginn"]), ("dst", "07:45"))


if __name__ == "__main__":
    unittest.main()
