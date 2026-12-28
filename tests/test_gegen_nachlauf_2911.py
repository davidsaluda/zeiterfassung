# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Auftrag 29.11.2026, Nachlauf (unabhängig vom Team geschrieben, nur Tests):
N1 Gleitzeit-Verlauf: Grenze „Zeitraum beginnt genau heute“ gegen „beginnt morgen“, Jahreswechsel, Schaltjahr, keine Anfrage für die Zukunft,
abgeschaltetes Modul. N2 Woche: die echten Aktionen Kommen, Weiter, Beginn ändern, Gehen und Pause zeichnen die Seite Woche sofort neu."""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from webtext import block, lesen  # noqa: E402
from test_ui_zeit import STUBS, node  # noqa: E402
from test_ui_abwesenheit import ZEIT_HELFER  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
ZUKUNFT = "liegt noch in der Zukunft"

# Server-Stub: antwortet mit dem angefragten Zeitraum ohne Punkte und zählt die Anfragen (globalThis.anfragen).
API_STUB = ("globalThis.anfragen = 0; const api = async (m, u) => { anfragen++; const q = new URLSearchParams(u.split('?')[1] || '');"
            " return {von: q.get('von'), bis: q.get('bis'), punkte: []}; };")


def karte(art, d, heute, konfig=None):
    """{html, anfragen}: Karte aus gleitzeitVerlauf(art, d) mit festem heute und dem Server-Stub."""
    vorher = STUBS + ZEIT_HELFER + f"const zeitHeuteIso = () => {json.dumps(heute)};" + API_STUB
    return node("bausteine/gleitzeit_verlauf.js", f"gleitzeitVerlauf({json.dumps(art)}, {json.dumps(d)}).then(html => ({{html, anfragen}}))",
                konfig=konfig, vorher=vorher)


@MIT_NODE
class VerlaufGrenzeHeute(unittest.TestCase):
    """N1: Beginnt der Zeitraum genau heute, zeigt die Karte „heute bis heute“; beginnt er morgen, den Leerzustand ohne Anfrage."""

    def test_tag_beginnt_heute(self):
        """Tag 27.11.2026, heute 18.11.2026: 10 Tage ab 18.11. – Zeitraumzeile mit einem Tag, kein Zukunftstext."""
        r = karte("tag", "2026-11-27", "2026-11-18")
        self.assertIn("Letzte 10 Tage: 18.11.2026 bis 18.11.2026", r["html"])
        self.assertNotIn(ZUKUNFT, r["html"])
        self.assertEqual(r["anfragen"], 1)

    def test_tag_beginnt_morgen(self):
        """Tag 28.11.2026, heute 18.11.2026: Beginn 19.11. nach heute – Leerzustand, keine Zeitraumzeile, keine Anfrage."""
        r = karte("tag", "2026-11-28", "2026-11-18")
        self.assertIn(ZUKUNFT, r["html"])
        self.assertNotIn("Letzte 10 Tage", r["html"])
        self.assertEqual(r["anfragen"], 0)

    def test_woche_beginnt_heute_montag(self):
        """Heute Mo 16.11.2026, Woche ab Mo 30.11.: Beginn 16.11. = heute – Zeitraumzeile „16.11.2026 bis 16.11.2026“."""
        r = karte("woche", "2026-11-30", "2026-11-16")
        self.assertIn("Letzte 3 Wochen: 16.11.2026 bis 16.11.2026", r["html"])
        self.assertNotIn(ZUKUNFT, r["html"])

    def test_woche_beginnt_montag_nach_heute(self):
        """Heute So 15.11.2026, Woche ab Mo 30.11.: Beginn Mo 16.11. nach heute – Leerzustand."""
        r = karte("woche", "2026-12-02", "2026-11-15")
        self.assertIn(ZUKUNFT, r["html"])
        self.assertEqual(r["anfragen"], 0)


@MIT_NODE
class VerlaufJahreswechselUndSchaltjahr(unittest.TestCase):
    """N1: Grenzen über den Jahreswechsel und im Schaltjahr."""

    def test_jahreswechsel_tag(self):
        """Heute Do 31.12.2026: Tag 09.01.2027 beginnt am 31.12. (bis heute), Tag 10.01.2027 beginnt am 01.01.2027 (Zukunft)."""
        self.assertIn("31.12.2026 bis 31.12.2026", karte("tag", "2027-01-09", "2026-12-31")["html"])
        r = karte("tag", "2027-01-10", "2026-12-31")
        self.assertIn(ZUKUNFT, r["html"])
        self.assertNotIn("bis 31.12.2026", r["html"])

    def test_jahreswechsel_monat(self):
        """Heute 31.12.2026: Februar 2027 (ab 01.12.2026) bis heute, März 2027 (ab 01.01.2027) Zukunft."""
        self.assertIn("Letzte 3 Monate: 01.12.2026 bis 31.12.2026", karte("monat", "2027-02-10", "2026-12-31")["html"])
        self.assertIn(ZUKUNFT, karte("monat", "2027-03-01", "2026-12-31")["html"])

    def test_schaltjahr_monat(self):
        """Heute Di 29.02.2028: April 2028 (ab 01.02.) endet am 29.02.; Mai 2028 (ab 01.03.) liegt in der Zukunft."""
        self.assertIn("Letzte 3 Monate: 01.02.2028 bis 29.02.2028", karte("monat", "2028-04-30", "2028-02-29")["html"])
        self.assertIn(ZUKUNFT, karte("monat", "2028-05-01", "2028-02-29")["html"])

    def test_schaltjahr_woche(self):
        """Heute Di 29.02.2028: Woche Mo 13.03.2028 (ab Mo 28.02.) bis heute, Woche Mo 20.03.2028 (ab Mo 06.03.) Zukunft."""
        self.assertIn("Letzte 3 Wochen: 28.02.2028 bis 29.02.2028", karte("woche", "2028-03-13", "2028-02-29")["html"])
        self.assertIn(ZUKUNFT, karte("woche", "2028-03-20", "2028-02-29")["html"])


@MIT_NODE
class VerlaufZukunftSonstiges(unittest.TestCase):
    """N1: Modul aus, Antwort mit Punkten trotz Zukunft, roher Stand für die Übersicht."""

    def test_modul_aus_keine_karte(self):
        """Gleitzeit abgeschaltet: auch für die Zukunft keine Karte und keine Anfrage."""
        r = karte("monat", "2027-03-15", "2026-11-18", konfig={"module_aus": ["gleitzeit"]})
        self.assertEqual(r, {"html": "", "anfragen": 0})

    def test_zukunft_mit_punkten_ohne_bild(self):
        """gleitzeitVerlaufHtml mit bis vor von zeigt den Leerzustand, auch wenn Punkte mitkommen (kein Bild, keine Tabelle)."""
        v = {"art": "woche", "von": "2026-12-01", "bis": "2026-11-18", "punkte": [{"datum": "2026-11-18", "m": 30}]}
        html = node("bausteine/gleitzeit_verlauf.js", f"gleitzeitVerlaufHtml({json.dumps(v)})", vorher=STUBS + ZEIT_HELFER)
        self.assertIn(ZUKUNFT, html)
        self.assertNotIn("<svg", html)
        self.assertNotIn("<table", html)
        self.assertIn('id="gz-verlauf-titel"', html)

    def test_roh_zukunft_ohne_punkte(self):
        """roh = true (wie die Übersicht): leerer Stand mit art, ohne Anfrage."""
        vorher = STUBS + ZEIT_HELFER + "const zeitHeuteIso = () => '2026-11-18';" + API_STUB
        r = node("bausteine/gleitzeit_verlauf.js", "gleitzeitVerlauf('tag', '2026-12-31', true).then(v => ({v, anfragen}))", vorher=vorher)
        self.assertEqual(r["anfragen"], 0)
        self.assertEqual(r["v"]["punkte"], [])
        self.assertEqual(r["v"]["art"], "tag")
        self.assertLess(r["v"]["bis"], r["v"]["von"])


# Stubs für die echten Aktionen der Stempeluhr; zeigen() zählt, formFehler und toastFehler merken den Fehler (dann wäre der Test ungültig).
# formFehler meldet wie das Original ohne Box als Toast; nie ein offenes Blatt (blattOffen); apiFehler lässt api scheitern, keine Vorschau (vorschauMeldet).
AKTION_STUBS = """
const wanduhr = (jetzt = new Date()) => jetzt;   // Dienst ohne eigenen Versatz
let gezeigt = 0, fehler = "", seite = "woche", apiFehler = "", getoastet = "";
const quoteAmpelLaufend = () => {};   // Quote-Karte nach der Aktion (Auftrag 14.12.2026), zeichnet die Seite nicht neu
let stempelDaten = {laeuft: true, art: "ho", start_text: "08:00", start_datum: "2026-11-18"}, stempelStandNr = 0;
const api = async (m, u, k) => { if (apiFehler) throw new Error(apiFehler);
  return {laeuft: ["start", "beginn"].includes(k.aktion), art: "ho", start_text: "08:00", start_datum: "2026-11-18", gebucht: "01:00", pause_min: 0}; };
const vorschauMeldet = () => false, toastFehler = m => { getoastet = String(m); };
const zeigen = async () => { gezeigt++; }, seitenName = () => seite, blattZu = () => {}, blattZuOhneFrage = () => {}, stempelAnzeige = () => {};
const jetztZeit = () => "09:00", pad = n => String(n).padStart(2, "0"), gesperrt = f => f, rueckgaengigZeigen = () => true, meldungOben = () => {}, toast = () => {};
const formFehler = (el, m) => { if (!el) return toastFehler(m); el.innerHTML = m; fehler = String(m); }, $ = () => null, blattOffen = () => false, stempelBlatt = async () => {}, stempelFrueher = () => false;
const speicher = {s() {}, l() { return ""; }}, gehenText = () => "", zeitText = () => "", minuten = () => 0, STEMPEL_PAUSE = "Pause", PAUSE_MERKER = "ho_pause";
"""


@MIT_NODE
class WocheNachEchterAktion(unittest.TestCase):
    """N2: Auf den Seiten Woche und Übersicht zeichnen alle Stempel-Aktionen sofort neu; Tag und Monat nur Gehen und Pause."""

    def aktion(self, aufruf, seite):
        """Anzahl der zeigen()-Aufrufe nach der Aktion aufruf (z. B. kommenMit('ho')) auf der Seite seite."""
        r = self.lauf(aufruf, seite)
        self.assertEqual(r["fehler"], "", aufruf)
        return r["gezeigt"]

    def lauf(self, aufruf, seite, vorher=""):
        """{gezeigt, fehler, getoastet} nach der Aktion aufruf auf der Seite seite; vorher steht vor dem Aufruf (z. B. apiFehler setzen)."""
        uhr = lesen("stempeluhr.js")
        konstanten = "\n".join(z for z in uhr.splitlines() if z.startswith(("const STEMPEL_NEU_ZEICHNEN", "const STEMPEL_ZEITFELDER", "const uhrzeitVon")))
        teile = [block(uhr, f"{k}function {n}(") for k, n in (("", "stempelUebernehmen"), ("async ", "kommenMit"), ("async ", "schnellGehen"),
                                                               ("async ", "pauseMachen"), ("async ", "gehenSenden"), ("async ", "beginnSenden"),
                                                               ("", "erneutZeit"), ("", "erneutAnbieten"))]
        prog = "\n".join([AKTION_STUBS, konstanten, *teile, f"seite = {json.dumps(seite)};", vorher,
                          f"(async () => {{ await {aufruf}; console.log(JSON.stringify({{gezeigt, fehler, getoastet}})); }})();"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        if lauf.returncode:
            raise AssertionError(lauf.stderr)
        return json.loads(lauf.stdout)

    def test_fehler_ohne_blatt_als_toast(self):
        """Scheitert Kommen oder schnelles Gehen und öffnet stempelBlatt keine Box (z. B. Vorschau), kommt der Fehler als Toast statt als TypeError."""
        for aufruf in ("kommenMit('ho')", "schnellGehen()"):
            with self.subTest(aufruf=aufruf):
                r = self.lauf(aufruf, "woche", 'apiFehler = "Kaputt";')
                self.assertEqual(r["getoastet"], "Kaputt")

    def test_kommen_und_weiter_zeichnen_woche(self):
        """Kommen (kommenMit, auch Weiter nach der Pause) zeichnet Woche und Übersicht genau einmal neu."""
        for seite in ("woche", "start"):
            with self.subTest(seite=seite):
                self.assertEqual(self.aktion("kommenMit('ho')", seite), 1)

    def test_beginn_aendern_zeichnet_woche(self):
        """Beginn korrigieren auf der Woche: sofort neu (der Beginn steht im Band und in der Zeile von heute)."""
        self.assertEqual(self.aktion("beginnSenden('07:30')", "woche"), 1)

    def test_gehen_und_pause_zeichnen_woche(self):
        """Gehen (schnell und im Blatt) und Pause zeichnen die Woche neu."""
        for aufruf in ("schnellGehen()", "gehenSenden({art: 'ho', ende: '12:00', pause: null, freigabe: false})", "pauseMachen()"):
            with self.subTest(aufruf=aufruf):
                self.assertEqual(self.aktion(aufruf, "woche"), 1)

    def test_kommen_laesst_tag_und_monat_in_ruhe(self):
        """Kommen auf Tag, Monat, Einstellungen: kein Neuzeichnen (Eingaben dort bleiben; Tag folgt der Uhr selbst)."""
        for seite in ("tag", "monat", "einstellungen"):
            with self.subTest(seite=seite):
                self.assertEqual(self.aktion("kommenMit('dst')", seite), 0)

    def test_verwerfen_nutzt_denselben_weg(self):
        """Verwerfen ruft stempelUebernehmen(…, false) auf: Woche zeichnet damit neu (gleicher Weg wie Kommen)."""
        uhr = lesen("stempeluhr.js")
        self.assertRegex(uhr, r'const r = await api\("POST", "/stempel", \{aktion: "verwerfen"\}\); stempelUebernehmen\(r, false\)')
        self.assertIn('"woche"', next(z for z in uhr.splitlines() if z.startswith("const STEMPEL_NEU_ZEICHNEN")))


if __name__ == "__main__":
    unittest.main()
