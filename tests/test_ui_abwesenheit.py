# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Oberfläche Runde 2.5, Bereiche Abwesenheit (Urlaub, Krank, Sondertage) und Homeoffice (Spielraum, Jahr).

Die Seiten laufen in Node mit erfundenen Antworten der API (nur Anzeige, keine Datenbank). Geprüft wird, was die Seite aus den Feldern
des Rechenkerns macht; gerechnet wird dort nicht."""
import json
import re
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.…“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
from kern import bericht
from kern import planung
from tests.testhilfen import node_json  # noqa: E402

# KW und Woche aus zeitnavi.js (ohne dessen Startzustand), die der Gleitzeit-Verlauf für seine Tabelle braucht
ZEIT_HELFER = "\n".join(webtext.block(webtext.lesen("bausteine/zeitnavi.js"), f"function {n}(") for n in ("isoZuDatum", "datumZuIso", "kwJahr", "zeitZeitraum"))
# Lokales Datum JJJJ-MM-TT aus zeitnavi.js: In der App steht es vor allen Seiten bereit (index.html), die Seiten rechnen nicht selbst um
DATUM_ZU_ISO = webtext.block(webtext.lesen("bausteine/zeitnavi.js"), "function datumZuIso(")
# Einzeilige Helfer der Grundlage, die die Seiten brauchen (werden aus dem Quelltext übernommen, nicht nachgebaut)
HELFER = ("const esc =", "const zahlFeld =", "const kl =", "const md =", "const pad =", "const komma =", "const anzahl =", "const tage =", "const minusHinweis =", "const de =",
          "const hhmm =", "const meldung =", "const ZAHL_VOR_PROZENT =", "const ZAHL_VOR_EINHEIT =", "const WERTPAAR =", "const SPANNE =", "const ORDNUNGSZAHL =", "const STUNDEN_GRENZE =", "const festText =", "const PLAN_VORLAUF_MONAT =", "const planungsjahre =", "const MONATE =", "const modulAn =", "const artAn =", "const ART_MODUL =", "const ARTEN =", "const aufzaehlung =",
          "const segHtml =", "const wertZeile =", "const karteMitTitel =", "const tabelleHtml =", "const leerHtml =", "const VOR_ERFASSUNG_SATZ =", "const vorErfassungHtml =", "const auswahlHeute =", "const auffuellZeile =", "const quoteKopfHtml =", "const KOPF_ZEIT =", "const KOPF_SPIELRAUM =",
          "const KOPF_NAMEN =", "const kopfHtml =", "const KONTO_TITEL =", "const kontoKarte =", "const ZEIT_JAHR_MIN =", "const ZEIT_KAL_GRENZEN =",
          "const VORLAGEN =", "const vorlagenKnoepfe =", "const DIENSTVERHAELTNISSE =", "const bueroWahlHtml =", "const PROGNOSE_OHNE_WERT =", "const AUTO_OHNE_TEMPO =", "const tempoQuote =", "const endeOffen =", "const endeQuote =", "const quoteFarbe =", "const PW_KONTO =", "const pwForm =")


def _helfer() -> str:
    """Die Zeilen aus HELFER aus allen Skripten (ARTEN kann über zwei Zeilen gehen: bis zum Semikolon)."""
    zeilen, aus, offen = webtext.lesen(webtext.GESAMT_SKRIPT).splitlines(), [], False
    for z in zeilen:
        if z.startswith(HELFER) or offen:
            aus.append(z)
            offen = not z.rstrip().endswith(";")
    return "\n".join(aus)


PLANBLATT = "bausteine/planblatt.js"
MIT_PLANBLATT = ("seiten/urlaub.js", "seiten/krank.js")      # Seiten, die das Planen-Blatt öffnen


# Stempeluhr aus (Monat und Jahr zählen mit laufendeMinuten und laufendesKonto mit, Auftrag 14.12.2026): ohne stempeluhr.js steht sie, heute wie oben
UHR_STEHT = "const laufendeMinuten = () => 0, laufendesKonto = () => 0; const zeitHeuteIso = () => datumZuIso(heute);"


def node(seite: str, aufruf: str, api: dict = None, konfig: dict = None, vorher: str = "") -> object:
    """Lädt die Helfer, dauer.js und die Seite in Node, beantwortet api(m, pfad) aus dem Wörterbuch api (Schlüssel „GET /pfad“) und gibt das
    Ergebnis von aufruf (await erlaubt) als JSON zurück."""
    if seite == "seiten/urlaub.js" and "alterTagHinweis" not in vorher:   # planRaster nutzt den Baustein tagblatt.js (alte Tage, die nicht zählen); import hier, weil test_ui_zeit diese Datei lädt
        import test_ui_zeit
        vorher = test_ui_zeit.MIT_TAGBLATT + chr(10) + vorher
    seiten = [PLANBLATT, seite] if seite in MIT_PLANBLATT else [seite]   # das Planen-Blatt (Urlaub planen, Krank eintragen) liegt im Baustein
    prog = "\n".join([f"let KONFIG = {json.dumps({'ho_grenze': 80, 'ho_modus': 'grenze', **(konfig or {})})};",
                      "const window = globalThis; let jahr = 2026, monat = 11, zeigenZaehler = 0, heute = new Date(2026, 5, 15); const speicher = {l: (k, v) => v, s() {}};",
                      "const hoModus = () => KONFIG.ho_modus; const mitGrenze = () => hoModus() === 'grenze';",
                      "const einOrt = () => ({kein: 'dst', nur: 'ho'})[hoModus()] || ''; const sym = n => ''; const wanduhr = () => heute;",
                      "const ring = () => '<i class=\"ring\"></i>'; const stepper = (id, wert, schritt, min, name) => `<input id=\"${id}\" type=\"number\" value=\"${wert}\"${name ? ` aria-label=\"${name}\"` : \"\"}>`;",
                      f"const ANTWORT = {json.dumps(api or {})}; const GESENDET = [];",
                      "async function api(m, p, b) { GESENDET.push([m, p, b]); const a = ANTWORT[m + ' ' + p]; if (a === undefined) throw new Error('keine Antwort: ' + m + ' ' + p); return a; }",
                      _helfer(), DATUM_ZU_ISO, webtext.lesen("bausteine/dauer.js"), webtext.lesen("bausteine/quote_ampel.js"), *map(webtext.lesen, seiten), vorher,
                      "" if "laufendeMinuten" in vorher else UHR_STEHT,
                      f"(async () => console.log(JSON.stringify(await ({aufruf}))))();"])
    return node_json(prog)


# Schließen und Wache des Blatts (bausteine/blatt.js) als Attrappe: ZU merkt, wie geschlossen wurde, blatt() setzt die Wache zurück wie das echte.
BLATT_ZU = """let blattWache = null, WACHEN = null; const ZU = []; const blattWachen = f => { WACHEN = f; };
  const blattZu = () => ZU.push("zu"), blattZuOhneFrage = () => ZU.push("ohne"); let VERWERFEN = true; const eingabenVerwerfenFrage = async () => VERWERFEN;"""


def krank_antwort(**mehr) -> dict:
    """Antwort von GET /api/krank/2026 ohne Kranktage; mehr ersetzt Felder."""
    return {"jahr": 2026, "kranktage": 0, "krank_start": 0, "attest": 0, "im_dienst": 0, "attest_fehlt": 0, "ohne_attest": 0, "liste": [], "phasen": [], **mehr}


PHASE_FREI = {"von": "2026-11-14", "bis": "2026-11-15", "von_text": "14.11.2026", "bis_text": "15.11.2026", "tage": 0, "im_dienst": 0, "status": "frei",
              "attest": "", "notiz": "", "tage_liste": [{"wt": "Sa", "datum": "14.11.", "zaehlt": False, "dienst": False},
                                                       {"wt": "So", "datum": "15.11.", "zaehlt": False, "dienst": False}]}
VOR_BEGINN = {"datum": "05.01.2026", "iso": "2026-01-05", "wt": "Mo", "art": "Krank", "zaehlt": False, "vor_beginn": True, "notiz": "", "attest": "",
              "hinweis": bericht.VOR_BEGINN}


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Krank(unittest.TestCase):
    """Reiter Krank: Status „frei“, Einträge vor „Erfassung gültig ab“ grau, Leerzustand."""

    def test_krank_status_vollstaendig(self):
        """Die Seite hat für jeden Status des Kerns einen Text; sonst bricht sie bei einer Phase nur am Wochenende."""
        js = webtext.lesen("seiten/krank.js")
        for s in bericht.KRANK_STATUS:
            self.assertIn(f"{s}: [", js, s)

    def test_phase_frei_zeichnet(self):
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(phasen=[PHASE_FREI])})
        self.assertIn("zählt nicht (kein Arbeitstag)", html)
        self.assertIn('<span class="sr">, zählt nicht</span>', html)       # nicht nur über die Farbe
        self.assertNotIn('<div class="phase-info"></div>', html)             # leere Zeile nur mit Text

    def test_tage_vor_beginn_grau_mit_hinweis(self):
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(krank_start=3, kranktage=3, liste=[VOR_BEGINN])})
        self.assertIn('class="card vor-beginn"', html)
        self.assertIn("Mo 05.01.2026", html)
        self.assertIn(bericht.VOR_BEGINN, html)
        self.assertIn("Seit Beginn der Erfassung keine Krankmeldungen.", html)       # keine leere Karte „Krankheitsphasen“

    def test_leer(self):
        """Leerzustand mit Satz; der Weg zum Eintragen ist der Knopf „Krank eintragen“ (UX-Prüfung 05.12.2026), nicht mehr „Art des Tages“."""
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort()})
        self.assertIn("Keine Krankmeldungen in 2026.", html)
        self.assertIn('data-klick="krankEintragen">Krank eintragen</button>', html)
        self.assertNotIn("Art des Tages", html)

    def test_knopf_auch_mit_phasen(self):
        """Der Knopf „Krank eintragen“ steht immer in der ersten Karte, unter den Kennzahlen wie „Urlaub planen“ (N11, Auftrag 12.12.2026), auch mit Phasen."""
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(phasen=[PHASE_FREI])})
        self.assertLess(html.index("Kranktage 2026"), html.index("<span>Krank im Dienst"))
        self.assertLess(html.index("<span>Krank im Dienst"), html.index("Krank eintragen</button>"))
        self.assertLess(html.index("Krank eintragen</button>"), html.index("Krankheitsphasen 2026"))

    def test_tag_im_dienst_erklaert(self):
        """N11: Ein Tag „Krank im Dienst“ in einer Phase sagt sichtbar „im Dienst“ und dem Screenreader „kein Kranktag“; ein freier Tag bleibt grau
        mit „zählt nicht“. Keiner ist durchgestrichen (die Durchstreichung war nicht erklärt)."""
        tage = [{"wt": "Mo", "datum": "30.11.", "zaehlt": False, "dienst": True}, {"wt": "Di", "datum": "01.12.", "zaehlt": True, "dienst": False},
                {"wt": "Sa", "datum": "05.12.", "zaehlt": False, "dienst": False}]
        phase = {**PHASE_FREI, "von": "2026-11-30", "bis": "2026-12-05", "von_text": "30.11.2026", "bis_text": "05.12.2026", "tage": 1, "im_dienst": 1,
                 "status": "ohne", "tage_liste": tage}
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(phasen=[phase])})
        self.assertIn('<span class="dienst">Mo 30.11. <small>im Dienst</small><span class="sr">, kein Kranktag</span></span>', html)
        self.assertIn('<span>Di 01.12.</span>', html)
        self.assertIn('<span class="aus">Sa 05.12.<span class="sr">, zählt nicht</span></span>', html)

    def test_blatt_krank_eintragen(self):
        """Blatt „Krank eintragen“ (planBlattOeffnen(true) aus dem Baustein planblatt.js): Titel, keine Art-Wahl, Feld Attest-Datum; vergangene Tage wählbar,
        Tage nach heute + 7 gesperrt; Vorschau und Eintragen gehen an /krank, mit Attest. „Urlaub planen“ danach beginnt neu mit Erholungsurlaub."""
        tage = [{"datum": f"2026-06-{t:02d}", "tag": t, "wt": "Mo", "soll": 480, "art": "", "feiertag": "", "frei": False} for t in range(1, 31)]
        vorher = """let BLATT = ""; const blatt = h => { BLATT = h; }; const $ = () => ({removeAttribute() {}, querySelector() {}, dataset: {}});
          const document = {activeElement: null}; Date.now = () => Date.parse("2026-06-15T12:00:00Z");
          const toastFehler = () => {}; const rueckgaengigZeigen = () => {}; const zeigen = () => {};""" + BLATT_ZU
        r = node("seiten/urlaub.js", """(async () => {
            await planBlattOeffnen(true); const krankHtml = BLATT;
            planVon = "2026-06-01"; planBis = "2026-06-03"; planAttest = "2026-06-02";
            const vorschau = planAnfrage(true), eintragen = planAnfrage(false);
            await planEintragen(); const gesendet = GESENDET.filter(g => g[0] === "POST"), nachEintragen = [planVon, planBis, planAttest];
            await planBlattOeffnen(); return {krankHtml, urlaubHtml: BLATT, vorschau, eintragen, gesendet, nachEintragen, art: planArt, von: planVon};
          })()""", {"GET /monat/2026/6": {"jahr": 2026, "monat": 6, "tage": tage}, "POST /krank": {"ok": True, "eingetragen": 3, "rueckgaengig": None}},
                 vorher=vorher)
        self.assertIn("<h3>Krank eintragen</h3>", r["krankHtml"])
        self.assertNotIn('id="pl-art"', r["krankHtml"])
        self.assertIn('id="pl-attest" type="date"', r["krankHtml"])
        self.assertNotIn("Nur Arbeitstage werden krank", r["krankHtml"])     # sagt der Satz davor schon (Wochenenden, Feiertage, freie Tage)
        self.assertIn("überspringt die App. Tage mit Arbeitszeit, Urlaub oder „Krank im Dienst“", r["krankHtml"])
        self.assertNotRegex(r["krankHtml"], r'data-tag="2026-06-01"[^>]*disabled')      # vergangene Tage wählbar
        self.assertNotRegex(r["krankHtml"], r'data-tag="2026-06-22"[^>]*disabled')      # heute 15.06. + 7
        self.assertRegex(r["krankHtml"], r'data-tag="2026-06-23"[^>]*disabled')
        self.assertEqual(r["vorschau"], ["/krank/vorschau", {"von": "2026-06-01", "bis": "2026-06-03", "attest": ""}])
        self.assertEqual(r["eintragen"], ["/krank", {"von": "2026-06-01", "bis": "2026-06-03", "attest": "2026-06-02"}])
        self.assertEqual(r["gesendet"], [["POST", "/krank", {"von": "2026-06-01", "bis": "2026-06-03", "attest": "2026-06-02"}]])
        self.assertEqual(r["nachEintragen"], ["", "", ""])
        self.assertIn("<h3>Urlaub planen</h3>", r["urlaubHtml"])
        self.assertEqual((r["art"], r["von"]), ("urlaub", ""))

    def test_blatt_monatswahl_per_tipp_auf_den_titel(self):
        """Tipp auf den Titel (Punkt 14, Bericht 16.12.2026) öffnet die Monatswahl: 12 Monate mit Jahr ‹ ›; vergangene Monate beim Planen gesperrt,
        der Titel meldet aria-expanded, ein Monat springt hin, schließt die Wahl und lässt Auswahl und Attest-Eingabe stehen; Jahr wechselt ohne Monat."""
        tage = lambda m: [{"datum": f"2026-{m:02d}-{t:02d}", "tag": t, "wt": "Mo", "soll": 480, "art": "", "feiertag": "", "frei": False} for t in range(1, 29)]
        vorher = """let BLATT = ""; const blatt = h => { BLATT = h; blattWache = null; }; const $ = () => ({removeAttribute() {}, querySelector() {}, dataset: {}, focus() {}});
          const document = {activeElement: null}; Date.now = () => Date.parse("2026-06-15T12:00:00Z");
          const toastFehler = () => {}; const rueckgaengigZeigen = () => {}; const zeigen = () => {};""" + BLATT_ZU
        r = node("seiten/urlaub.js", """(async () => {
            await planBlattOeffnen(); const zu = BLATT;
            planVon = "2026-06-16"; planMonateUmschalten(); await planBlattZeichnen(); const offen = BLATT, jahr = planWahlJahr;
            planWahlJahr = 2027; const naechstesJahr = planMonateKnoepfeHtml(); planWahlJahr = 2026;
            planMonatWaehlen("2026-09"); await planBlattZeichnen(); const gewaehlt = [planMonat, planWahlOffen, planVon, BLATT];
            return {zu, offen, jahr, naechstesJahr, gewaehlt};
          })()""", {f"GET /monat/2026/{m}": {"jahr": 2026, "monat": m, "tage": tage(m)} for m in (6, 9)}, vorher=vorher)
        self.assertIn('id="pl-titel"', r["zu"])
        self.assertIn('aria-expanded="false"', r["zu"])
        self.assertNotIn('id="pl-monate"', r["zu"])
        self.assertIn('aria-expanded="true"', r["offen"])
        self.assertEqual(r["offen"].count("data-monat="), 12)
        self.assertIn('aria-label="Juni 2026"', r["offen"])
        self.assertRegex(r["offen"], r'data-monat="2026-06" aria-pressed="true"')
        self.assertRegex(r["offen"], r'data-monat="2026-05"[^>]*disabled')           # vor heute: nichts zu planen
        self.assertNotRegex(r["offen"], r'data-monat="2026-06"[^>]*disabled')
        self.assertNotRegex(r["offen"], r'data-monat="2026-12"[^>]*disabled')
        self.assertEqual(r["jahr"], 2026)
        self.assertNotRegex(r["naechstesJahr"], r"disabled")                           # 2027 liegt ganz in der Zukunft
        self.assertEqual(r["gewaehlt"][:3], ["2026-09", False, "2026-06-16"])         # Auswahl bleibt über den Monatswechsel
        self.assertNotIn('id="pl-monate"', r["gewaehlt"][3])
        self.assertIn('aria-label="Monat wählen, September 2026"', r["gewaehlt"][3])

    def test_blatt_monatswahl_krank_sperrt_ferne_monate(self):
        """Bei „Krank eintragen“ sind Monate ganz nach heute + KRANK_VORAUS gesperrt, vergangene Monate wählbar."""
        r = node("seiten/urlaub.js", """(async () => { Date.now = () => Date.parse("2026-06-15T12:00:00Z"); planArt = "krank"; planMonat = "2026-06"; planWahlJahr = 2026; return planMonateKnoepfeHtml(); })()""")
        self.assertNotRegex(r, r'data-monat="2026-01"[^>]*disabled')
        self.assertNotRegex(r, r'data-monat="2026-06"[^>]*disabled')
        self.assertRegex(r, r'data-monat="2026-07"[^>]*disabled')

    def test_blatt_monatswahl_tastatur_und_escape(self):
        """Quelltext: Escape in der Monatswahl schließt nur sie (stopPropagation), Pfeiltasten springen um 1 und 3, Trefferflächen mind. 44 px."""
        js, css = webtext.lesen(PLANBLATT), webtext.lesen("bausteine/planblatt.css")
        self.assertIn('e.key === "Escape") { e.stopPropagation()', js)
        self.assertIn("ArrowDown: PLAN_MONAT_SPALTEN", js)
        for wahl in (".pl-titel{min-height:44px", ".plan-monate-raster button{min-height:44px", ".plan-jahr button{min-width:44px;min-height:44px"):
            self.assertIn(wahl, css)

    def test_blatt_wacht_ueber_auswahl_und_attest(self):
        """Schließen verwirft nie ungefragt: Das Planen-Blatt meldet sich mit blattWachen an; mit gewähltem Tag oder Attest-Datum ist die Wache gleich scharf
        (ein Tipp ins Raster ist keine Eingabe), ohne beides nicht. „Änderungen verwerfen“ leert die Auswahl, Eintragen schließt ohne Rückfrage."""
        tage = [{"datum": f"2026-06-{t:02d}", "tag": t, "wt": "Mo", "soll": 480, "art": "", "feiertag": "", "frei": False} for t in range(1, 31)]
        vorher = """let BLATT = ""; const blatt = h => { BLATT = h; blattWache = null; }; const $ = () => ({removeAttribute() {}, querySelector() {}, dataset: {}});
          const document = {activeElement: null}; Date.now = () => Date.parse("2026-06-15T12:00:00Z");
          const toastFehler = () => {}; const rueckgaengigZeigen = () => {}; const zeigen = () => {};""" + BLATT_ZU
        r = node("seiten/urlaub.js", """(async () => {
            await planBlattOeffnen(true); const leer = [blattWache, !!WACHEN];
            planAttest = "2026-06-02"; await planBlattZeichnen(); const mitAttest = !!blattWache;
            planAttest = ""; planVon = "2026-06-01"; await planBlattZeichnen(); const mitTag = !!blattWache;
            VERWERFEN = false; await blattWache(); const behalten = planVon;
            VERWERFEN = true; await blattWache(); const verworfen = [planVon, planBis, planAttest];
            planVon = "2026-06-01"; await planBlattZeichnen(); await planEintragen();
            return {leer, mitAttest, mitTag, behalten, verworfen, zu: ZU};
          })()""", {"GET /monat/2026/6": {"jahr": 2026, "monat": 6, "tage": tage}, "POST /krank": {"ok": True, "eingetragen": 1, "rueckgaengig": None}},
                 vorher=vorher)
        self.assertEqual(r["leer"], [None, True])          # angemeldet: die erste Eingabe (Attest-Feld) stellt sie scharf
        self.assertTrue(r["mitAttest"])
        self.assertTrue(r["mitTag"])
        self.assertEqual(r["behalten"], "2026-06-01")
        self.assertEqual(r["verworfen"], ["", "", ""])
        self.assertEqual(r["zu"], ["ohne"])

    def test_hilfe_krank_kurz_mit_grenze_voraus(self):
        """Hilfe „Krankheit und Attest“ nennt die Grenze planung.KRANK_VORAUS und keine unklare Formulierung („nicht still“)."""
        krank = webtext.lesen("seiten/hilfe.js").split("krank: {titel:", 1)[1].split(chr(10), 1)[0]
        self.assertIn(f"bis {planung.KRANK_VORAUS} Tage im Voraus", krank)
        self.assertNotIn("nicht still", krank)
        self.assertIn("Mit „Rückgängig“ in der Leiste nimmst du danach alles zurück", krank)   # der Knopf heißt so, „Hinweis“ war unklar
        self.assertIn("Kranktage zählen nur an Arbeitstagen", krank)                           # gilt auch für einzelne Tage, nicht nur fürs Blatt
        self.assertNotIn("über den Hinweis danach", krank)

    def test_keine_neuen_kranktage_nennt_attest_am_tag(self):
        """Liegen im Zeitraum nur schon eingetragene Kranktage, bleibt „Eintragen“ aus; das Blatt sagt dann, wo das Attest für sie hingehört
        (das Attest-Feld wirkt nur auf neue Tage). Beim Planen und ohne schon eingetragene Tage bleibt es beim kurzen Satz."""
        r = node("seiten/urlaub.js", """[(planArt = "krank", planKeineNeuenHtml({schon: 2, neu: []})), planKeineNeuenHtml({schon: 0, neu: []}),
            (planArt = "urlaub", planKeineNeuenHtml({schon: 2, neu: []}))]""")
        self.assertEqual(r[0], '<p class="hinweis">Keine neuen Tage im Zeitraum. Das Attest für schon eingetragene Kranktage trägst du am Tag ein.</p>')
        self.assertEqual(r[1], '<p class="hinweis">Keine neuen Tage im Zeitraum.</p>')
        self.assertEqual(r[2], r[1])

    def test_vorschau_nennt_neue_kranktage(self):
        """Vorschau im Blatt „Krank eintragen“: Zeile „Neue Kranktage“ statt des holprigen „Neu krank“."""
        js = webtext.lesen(PLANBLATT)
        self.assertIn('wertZeile("Neue Kranktage", anzahl(v.neu.length, "Tag", "Tage"))', js)
        self.assertNotIn('"Neu krank"', js)

    def test_krank_voraus_wie_im_kern(self):
        """Die Oberfläche sperrt dieselben Tage wie der Server: KRANK_VORAUS in planblatt.js gleich planung.KRANK_VORAUS."""
        self.assertIn(f'const PLAN_KRANK = "{planung.KRANK_ART}", KRANK_VORAUS = {planung.KRANK_VORAUS};', webtext.lesen(PLANBLATT))

    def test_warnkarte_text_als_absatz(self):
        """N11: Der Warntext steht als Absatz in der Karte; als <span> rückte am Handy nur die erste Zeile ein (Rand eines Inline-Elements).
        Rot wie die Warnung im Planblatt (hinweis rot), sonst sieht die Warnkarte aus wie jede andere; die Klasse warn hatte keine Farbe."""
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(attest_fehlt=1)})
        self.assertIn('<p class="hinweis rot">1 Tag ohne Attest nach den ersten 3 Kranktagen.', html)
        self.assertNotIn(".warn{", webtext.lesen("seiten/krank.css").replace(" ", ""))
        self.assertIn('<h2 id="kr-warn-t">Attest fehlt</h2>', html)        # Titel wie jede Karte; gibt am Handy auch den Abstand oben

    def test_kachel_krank_im_dienst_kurz(self):
        """Kennzahl „Krank im Dienst“ mit kurzem Zusatz „(kein Kranktag)“ in der Zeile (N11), kein langer Text."""
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort()})
        self.assertIn("<span>Krank im Dienst <small>(kein Kranktag)</small></span>", html)
        self.assertNotIn("im Dienst (nicht gezählt)", html)


def urlaub_antwort(**mehr) -> dict:
    """Antwort von GET /api/urlaub/2026 (Kind krank: 1 von 10 genommen)."""
    return {"jahr": 2026, "anspruch": 30, "uebertrag": 4, "genommen": 10, "rest": 24, "gleittage": 1, "gleittage_max": 2, "gleittage_rest": 1,
            "familientage_aktiv": False, "familientage": 0, "familientage_max": 0, "familientage_rest": 0, "sonderurlaub": 2, "kind_krank": 1,
            "kind_krank_max": 10, "kind_krank_rest": 9, "kind_krank_start": 0, "urlaub_start": 0, "gleittage_start": 0, "konten": [],
            "dienstbefreiung": 0, "befreit_min": 0, "befreit_tage": 0, "eigene_frei": ["2026-12-24"], "verlauf": [], "uebertrag_hand": False, "uebertrag_auto": 4, "angespart_genommen_jahr": 0, "brueckentage": [], "erholung": 30, "anspruch_hand": False, "anspruch_regel": 30, **mehr}


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Sondertage(unittest.TestCase):
    """Reiter Sondertage: Zähler Sonderurlaub und Kind krank je Jahr, Limit nur aus der API."""

    def seite(self, **mehr):
        """HTML der Seite mit der Antwort urlaub_antwort(**mehr); Freizeitkonto aus (seine Karte prüft test_freizeit_2911)."""
        return node("seiten/sondertage.js", "seiteSondertage()", {"GET /urlaub/2026": urlaub_antwort(**mehr)}, {"module_aus": ["freizeit"]})

    def test_zaehler_und_rest(self):
        html = self.seite()
        self.assertIn("Sonderurlaub 2026", html)
        self.assertIn("Kind krank 2026", html)
        self.assertIn("noch 9 von 10", html)
        self.assertIn('href="#/einstellungen/arbeitszeit/2026"', html)                      # Einstellungen im Jahr der Seite
        self.assertIn("Limit ändern", html)

    def test_karten_haengen_am_modul(self):
        html = self.seite()
        self.assertIn(' data-modul="sonderurlaub"', html)
        self.assertIn(' data-modul="kind_krank"', html)

    def test_limit_erreicht_ohne_fehlertext(self):
        html = self.seite(kind_krank=10, kind_krank_rest=0)
        self.assertIn("noch 0 von 10", html)
        self.assertIn("Das Limit für 2026 ist erreicht.", html)

    def test_kein_satz_zu_dienstreise_und_fortbildung(self):
        """N4: Dienstreise und Fortbildung stehen als Anmerkung am Tag, sie sind keine Abwesenheit."""
        js = webtext.lesen("seiten/sondertage.js")
        self.assertNotIn("Dienstreise", js)
        self.assertNotIn("Fortbildung", js)

    def test_startwert_kind_krank(self):
        html = self.seite(kind_krank=4, kind_krank_rest=6, kind_krank_start=3)
        self.assertIn("davon 3 aus Startwerten", html)

    def test_reiter_nur_bei_modul(self):
        """Reiter Sondertage sichtbar, wenn Modul sonderurlaub, kind_krank, (seit 29.11.2026) freizeit oder (seit 09.12.2026) dienstbefreiung an ist (teamplan 5.2)."""
        js = webtext.lesen(webtext.GESAMT_SKRIPT)
        zeilen = [z for z in js.splitlines() if z.startswith(("const SEITE_MODUL =", "const SONDERTAGE_MODULE =", "const navWeg =", "const modulAn ="))]
        for aus, weg in (([], False), (["sonderurlaub"], False), (["kind_krank"], False), (["sonderurlaub", "kind_krank"], False), (["sonderurlaub", "kind_krank", "freizeit"], False), (["sonderurlaub", "kind_krank", "freizeit", "dienstbefreiung"], True)):
            prog = "\n".join([f"const KONFIG = {{module_aus: {json.dumps(aus)}}}; const mitGrenze = () => true, hoModus = () => 'grenze';",
                              "const MIT_SYNC = [], PLATTFORM = 'web';", *zeilen, "console.log(JSON.stringify(navWeg('sondertage')));"])
            lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(json.loads(lauf.stdout), weg, aus)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Urlaub(unittest.TestCase):
    """Reiter Urlaub: Rechnung der Zeile „Gesamt“ als Unterzeile, keine Karte „Eigene freie Tage“ mehr (U18)."""

    def seite(self, ansicht="einfach"):
        """HTML der Urlaubskarten in der Ansicht."""
        return node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort()},
                    vorher=f"speicher.l = () => '{ansicht}';")

    def test_gesamt_rechnung_als_unterzeile(self):
        """Die Rechnung steht als Unterzeile in der Zeile „Gesamt“, kein freier Satz zwischen den Zeilen (D20)."""
        html = self.seite()
        karte = html[html.index(">Erholungsurlaub 2026</h2>"):html.index(">Gleittage 2026</h2>")]
        self.assertIn('<span class="bez">Gesamt<small>Jahresanspruch 30 + Übertrag 4 aus 2025</small></span>', karte)
        self.assertNotIn('<p class="hinweis">Gesamt =', karte)
        self.assertIn("änderst du unter „Erweitert“", html[html.index(">Gleittage 2026</h2>"):])

    def test_freie_tage_in_den_einstellungen(self):
        html = self.seite("erweitert")
        self.assertNotIn("Eigene freie Tage", html)
        self.assertNotIn('id="f-datum"', html)
        self.assertIn('href="#/einstellungen/arbeitszeit/2026"', html)                      # Einstellungen im Jahr der Seite

    def test_put_schickt_nur_die_eingabe(self):
        """PUT /api/urlaub behält, was fehlt (U18, seit 26.12.2026 im Dienst): Freie Tage und Anspruch gehen nicht ungefragt mit."""
        gesendet = node("seiten/urlaub.js", "(async () => { await urlaubKarten(); await urlaubPut({anspruch: 31}); return GESENDET.at(-1); })()",
                        {"GET /urlaub/2026": urlaub_antwort(), "PUT /urlaub": {"ok": True}}, vorher="const zeigen = () => {};")
        self.assertEqual(gesendet[2], {"jahr": 2026, "anspruch": 31})

    BRUECKE = {"urlaub": ["2026-05-15"], "von": "2026-05-14", "bis": "2026-05-17", "tage": 1, "frei": 4, "anlass": "<b>Fest</b>",
               "text": "Mit 1 Urlaubstag am Fr 15.05. hast du 4 Tage frei (Do 14.05. bis So 17.05., <b>Fest</b>)",
               "name": "<b>Fest</b>", "zeitraum": "Fr 15.05.", "sterne": 3, "rang": 0, "status": "offen", "geschenkt": 1,
               "geschenkt_text": "+1 Tag geschenkt durch Do 14.05. (<b>Fest</b>)", "beste": True}

    def vorschlag(self, tag, rang, **mehr):
        """Ein Vorschlag mit einem Urlaubstag am tag (JJJJ-MM-TT) und Rang rang; mehr ersetzt Felder."""
        return {**self.BRUECKE, "urlaub": [tag], "von": tag, "bis": tag, "name": f"Fest {tag}", "zeitraum": tag, "rang": rang, **mehr}

    def karte(self, liste, konfig=None, vorher=""):
        """HTML der Urlaub-Seite (einfache Ansicht) mit diesen Brückentage-Vorschlägen."""
        return node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(brueckentage=liste)}, konfig, vorher)

    def test_brueckentage_karte(self):
        """Zeile strukturiert (Name, Zeitraum, „1 Urlaubstag · 4 Tage am Stück“, „+1 Tag geschenkt …“ vom Server, Sterne mit Text für den
        Screenreader), alles maskiert; mit Urlaubsplanung als Knopf, ohne als Zeile; leer mit Hinweis (Entscheidung des Entwicklers 13.12.2026:
        „→ 10 Tage frei“ zeigte keinen Mehrwert, Wochenenden sind ohnehin frei)."""
        mit = self.karte([self.BRUECKE])
        self.assertIn('data-klick="brueckeEintragen"', mit)
        self.assertIn("&lt;b&gt;Fest&lt;/b&gt;", mit)
        self.assertNotIn("<b>Fest</b>", mit)
        for muss in ("Fr 15.05.", "1 Urlaubstag · 4 Tage am Stück", '<span class="br-geschenkt">+1 Tag geschenkt durch Do 14.05. (&lt;b&gt;Fest&lt;/b&gt;)</span>',
                     "3 von 3 Sternen", 'aria-hidden="true">★★★'):
            self.assertIn(muss, mit)
        self.assertNotIn("Tage frei", mit)
        ohne = self.karte([self.BRUECKE], {"module_aus": ["planung"]})
        self.assertNotIn("brueckeEintragen", ohne)
        self.assertIn("&lt;b&gt;Fest&lt;/b&gt;", ohne)
        self.assertIn("Keine Brückentage mehr in 2026.", self.seite())

    def test_top_drei_nach_rang_rest_eingeklappt_nach_datum(self):
        """Oben die drei besten (rang); darunter eingeklappt „Alle N Vorschläge“ in der Reihenfolge des Servers (Datum)."""
        liste = [self.vorschlag("2026-05-04", 4), self.vorschlag("2026-05-11", 2), self.vorschlag("2026-05-15", 0),
                 self.vorschlag("2026-06-05", 1), self.vorschlag("2026-10-02", 3)]
        html = self.karte(liste)
        oben, alle = html.split('<details class="auf br-alle"')
        self.assertEqual(re.findall(r"Fest (2026-\d\d-\d\d)", oben), ["2026-05-15", "2026-06-05", "2026-05-11"])
        self.assertIn("<summary>Alle 5 Vorschläge</summary>", alle)
        self.assertEqual(re.findall(r"Fest (2026-\d\d-\d\d)", alle), [v["urlaub"][0] for v in liste])
        self.assertNotIn(" open", alle.split(">")[0])                                   # ab Werk zu

    def test_oben_nur_der_beste_je_feiertag(self):
        """Entscheidung des Entwicklers 13.12.2026 (ersetzt das Auffüllen auf drei vom 06.12.2026): oben nur Vorschläge mit beste (der Server
        wählt je Feiertag einen), nach rang; weitere Varianten nur unter „Alle Vorschläge“, auch wenn oben dann weniger als drei stehen."""
        liste = [self.vorschlag("2026-05-04", 0), self.vorschlag("2026-05-05", 1, beste=False),
                 self.vorschlag("2026-06-05", 2), self.vorschlag("2026-06-08", 3, beste=False)]
        oben, alle = self.karte(liste).split('<details class="auf br-alle"')
        self.assertEqual(re.findall(r"Fest (2026-\d\d-\d\d)", oben), ["2026-05-04", "2026-06-05"])
        self.assertIn("<summary>Alle 4 Vorschläge</summary>", alle)

    def test_nur_varianten_ohne_besten_leer_oben(self):
        """Nur Varianten ohne besten (liefert der Server nie, nur Schutz): oben steht nichts, keine geht verloren, alle stehen unter „Alle“."""
        html = self.karte([self.vorschlag("2026-05-05", 0, beste=False)])
        self.assertIn("<summary>Alle 1 Vorschläge</summary>", html)

    def test_ohne_status_eingetragen(self):
        """Seit 06.12.2026 liefert der Server schon belegte Vorschläge nicht mehr: die Karte kennt nur noch „ueber_rest“ als Status,
        keinen Haken, kein „teilweise“, keinen Leertext „Alle Vorschläge sind schon eingetragen“."""
        js = webtext.lesen("seiten/urlaub.js")
        for alt in ("schon eingetragen", "teilweise eingetragen", '"eingetragen"', "Alle Vorschläge sind"):
            self.assertNotIn(alt, js)
        self.assertNotIn(".br-status.eingetragen", webtext.lesen("seiten/urlaub.css"))

    def test_alle_nach_monat_gruppiert(self):
        """Entscheidung des Entwicklers 06.12.2026: „Alle Vorschläge“ nach Monat des ersten Urlaubstags gruppiert, je Monat eine Überschrift h3
        („Mai 2026“), Monate aufsteigend, innerhalb in der Reihenfolge des Servers (Datum)."""
        liste = [self.vorschlag("2026-05-04", 4), self.vorschlag("2026-05-15", 0), self.vorschlag("2026-06-05", 1),
                 self.vorschlag("2026-10-02", 3), self.vorschlag("2026-10-30", 2)]
        alle = self.karte(liste).split('<details class="auf br-alle"')[1]
        self.assertEqual(re.findall(r'<h3 class="unter br-monat">([^<]*)</h3>', alle), ["Mai 2026", "Juni 2026", "Oktober 2026"])
        self.assertEqual(re.findall(r'br-monat">([^<]*)<|Fest (2026-\d\d-\d\d)', alle),
                         [("Mai 2026", ""), ("", "2026-05-04"), ("", "2026-05-15"), ("Juni 2026", ""), ("", "2026-06-05"),
                          ("Oktober 2026", ""), ("", "2026-10-02"), ("", "2026-10-30")])

    def test_alle_monat_am_jahreswechsel(self):
        """Jahreswechsel: Eine Brücke der Karte 2027, deren freie Tage am 31.12.2026 beginnen, steht unter „Januar 2027“ (erster Urlaubstag),
        nie unter „Dezember 2026“; Dezember 2027 steht zuletzt."""
        liste = [self.vorschlag("2027-01-04", 3, von="2026-12-31", bis="2027-01-06"), self.vorschlag("2027-05-07", 0),
                 self.vorschlag("2027-12-27", 1, bis="2028-01-01"), self.vorschlag("2027-12-30", 2)]
        html = node("seiten/urlaub.js", f"brueckenKarte(2027, {json.dumps(liste)})")
        self.assertEqual(re.findall(r'br-monat">([^<]*)<', html), ["Januar 2027", "Mai 2027", "Dezember 2027"])
        self.assertNotIn("2026<", html)

    def test_leerer_name_zeitraum_als_ueberschrift(self):
        """Ohne Namen steht der Zeitraum als Überschrift (fett) und nicht noch einmal darunter."""
        html = self.karte([self.vorschlag("2026-05-04", 0, name="", zeitraum="Mo 04.05.")])
        self.assertIn("<b>Mo 04.05.</b>", html)
        self.assertEqual(html.count("Mo 04.05."), 1)
        self.assertNotIn("<b></b>", html)

    def test_alle_offen_gemerkt(self):
        """Der Zustand „aufgeklappt“ kommt aus dem Speicher (ho_bruecken_alle); anlauf.js merkt ihn für jedes details mit data-merken."""
        liste = [self.vorschlag(f"2026-0{m}-01", m) for m in range(5, 10)]
        html = self.karte(liste, vorher="speicher.l = (k, v) => k === 'ho_bruecken_alle' ? '1' : v;")
        self.assertIn('<details class="auf br-alle" data-merken="ho_bruecken_alle" open>', html)
        self.assertIn("speicher.s(k, d.open", webtext.lesen("anlauf.js"))             # Auf- und Zuklappen schreibt den Schlüssel aus data-merken

    def test_zeile_bruecke_eine_regel(self):
        """.zeile.bruecke steht in urlaub.css nur einmal (zwei Regeln gaben doppelte Logik, justify-content wirkte nach der Spalte senkrecht)."""
        css = webtext.lesen("seiten/urlaub.css")
        self.assertEqual(len(re.findall(r"(?m)^\.zeile\.bruecke\{", css)), 1)
        self.assertNotIn("justify-content:flex-start", css.split(".zeile.bruecke{")[1].split("}")[0])

    def test_hinweis_direkt_unter_top_drei(self):
        """Der Hinweis zum Antippen steht unter den Top 3, vor „Alle Vorschläge“ (aufgeklappt rutschte er sonst unter bis zu 25 Zeilen)."""
        html = self.karte([self.vorschlag(f"2026-0{m}-01", m) for m in range(5, 10)])
        self.assertLess(html.index("Wähle einen Vorschlag"), html.index('<details class="auf br-alle"'))

    def test_sterne_ueber_hoechstwert_ohne_fehler(self):
        """Mehr Sterne als BRUECKE_STERNE_MAX (Server-Wert nur gekoppelt) wirft keinen RangeError, die leeren Sterne entfallen."""
        self.assertIn('aria-hidden="true">★★★★</span>', self.karte([self.vorschlag("2026-05-04", 0, sterne=4)]))

    def test_wenige_ohne_alle_block(self):
        """Höchstens drei Vorschläge: kein Block „Alle“."""
        self.assertNotIn("br-alle", self.karte([self.vorschlag("2026-05-04", 1), self.vorschlag("2026-06-05", 0)]))

    def test_status_resturlaub(self):
        """Mehr als der Resturlaub: „!“ und Text, bleibt antippbar (das Blatt warnt selbst); offen ohne Status-Text."""
        html = self.karte([self.vorschlag("2026-05-15", 0), self.vorschlag("2026-06-05", 1, status="ueber_rest")])
        self.assertNotIn("br-status", html.split("Fest 2026-05-15")[1].split("Fest 2026-06-05")[0])
        self.assertEqual(html.count('data-klick="brueckeEintragen"'), 2)
        self.assertIn("mehr als dein Rest an Erholungsurlaub (Angesparter Urlaub nicht mitgezählt)", html)
        self.assertIn('aria-hidden="true">!', html)

    def test_nur_das_gezeigte_jahr(self):
        """Ab November keine zweite Karte fürs Folgejahr mehr (Auftrag 05.12.2026: beim gezeigten Jahr bleiben)."""
        html = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(brueckentage=[self.BRUECKE])}, vorher="heute = new Date(2026, 10, 15);")
        self.assertIn(">Brückentage 2026</h2>", html)
        self.assertNotIn("Brückentage 2027", html)

    def test_bruecke_aus_gemerkter_seite(self):
        """Befund Debugging 05.12.2026: Die App zeigt beim Öffnen zuerst die gemerkte Seite (ho_seite_…); ein Tipp auf einen Vorschlag, bevor die
        frische Seite steht, warf „Cannot read properties of undefined“. Der Knopf trägt die Tage selbst, ohne Zustand aus dem Zeichnen."""
        html = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(brueckentage=[{**self.BRUECKE, "urlaub": ["2026-12-29", "2026-12-30"]}])})
        arg = re.search(r'data-klick="brueckeEintragen" data-arg="([^"]*)"', html)[1].replace("&quot;", '"')
        r = node("seiten/urlaub.js", f"(async () => {{ planArt = 'gleittag'; brueckeEintragen(...{arg}); return [planArt, planVon, planBis, geoeffnet]; }})()",
                 vorher="let geoeffnet = false; planBlattOeffnen = () => { geoeffnet = true; };")
        self.assertEqual(r, ["urlaub", "2026-12-29", "2026-12-30", True])

    def test_urlaub_speichern_aus_gemerkter_seite(self):
        """Befund Debugging 05.12.2026 (wie Brückentage): „Übertrag speichern“ und „Konto speichern“ auf der gemerkten Seite lasen window.urlaubDaten,
        das erst beim Zeichnen entsteht, und zeigten den Skriptfehler in der Karte. Seit 26.12.2026 braucht
        urlaubPut den Stand gar nicht mehr: Nur die Eingabe geht hinaus."""
        r = node("seiten/urlaub.js", "(async () => { await urlaubPut({uebertrag: 2}); return GESENDET.at(-1); })()",
                 {"GET /urlaub/2026": urlaub_antwort(erholung=29), "PUT /urlaub": {"ok": True}}, vorher="const zeigen = () => {};")
        self.assertEqual(r, ["PUT", "/urlaub", {"jahr": 2026, "uebertrag": 2}])

    def test_urlaub_speichern_nie_mit_stand_eines_anderen_jahres(self):
        """Gemerkte Seite 2026, gezeichnet war zuletzt 2025: urlaubPut darf die freien Tage von 2025 nie nach 2026 schreiben."""
        r = node("seiten/urlaub.js", "(async () => { window.urlaubDaten = {jahr: 2025, erholung: 28, eigene_frei: ['2025-12-24']}; await urlaubPut({uebertrag: 2}); return GESENDET.at(-1); })()",
                 {"GET /urlaub/2026": urlaub_antwort(erholung=30), "PUT /urlaub": {"ok": True}}, vorher="const zeigen = () => {};")
        self.assertEqual(r[2], {"jahr": 2026, "uebertrag": 2})

    def test_urlaub_speichern_nur_im_jahr_der_karte(self):
        """Nacharbeit F10: Die gemerkte Seite #/urlaub trägt kein Jahr. Steht sie für 2025 da, während `jahr` schon 2026 ist, darf ein in der
        Karte „Erholungsurlaub 2025“ eingetippter Wert nie nach 2026 gehen: die Knöpfe tragen ihr Jahr, urlaubPut bricht ohne Anfrage ab."""
        html = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(konten=[{"herkunft": 2024, "tage": 3, "genommen": 0,
                    "rest": 3, "nutzbar": True, "von_hand": True}], uebertrag_hand=True)}, vorher="speicher.l = () => 'erweitert';")
        for name in ("anspruchSpeichern", "uebertragSpeichern", "uebertragAuto", "kontoSpeichern"):
            self.assertIn(f'data-klick="{name}" data-arg="[2026]"', html.replace("&quot;", '"'))
        self.assertIn('data-klick="kontoLoeschen" data-arg="[2024,2026]"', html.replace("&quot;", '"'))
        r = node("seiten/urlaub.js", "(async () => { const m = await urlaubPut({anspruch: 31}, 2025).catch(e => e.message); return [m, GESENDET.length]; })()",
                 {"GET /urlaub/2026": urlaub_antwort(), "PUT /urlaub": {"ok": True}}, vorher="const zeigen = () => {};")
        self.assertEqual(r, ["Seite lädt noch, bitte gleich noch einmal.", 0])

    def test_bruecke_oeffnet_planen_blatt(self):
        """Ein Vorschlag setzt Art Urlaub und die Tage und öffnet das Blatt „Urlaub planen“ (kein eigener Buchungsweg)."""
        zwei = {**self.BRUECKE, "urlaub": ["2026-12-29", "2026-12-30"]}
        r = node("seiten/urlaub.js", "(async () => { planArt = 'gleittag'; brueckeEintragen(BRUECKE.urlaub[0], BRUECKE.urlaub.at(-1)); return [planArt, planVon, planBis, geoeffnet]; })()",
                 vorher=f"const BRUECKE = {json.dumps(zwei)}; let geoeffnet = false; planBlattOeffnen = () => {{ geoeffnet = true; }};")
        self.assertEqual(r, ["urlaub", "2026-12-29", "2026-12-30", True])


MONAT_DEZ = {"jahr": 2026, "monat": 12, "tage": [
    {"datum": f"2026-12-{t:02d}", "tag": t, "wt": "MoDiMiDoFrSaSo"[((t + 0) % 7) * 2:((t + 0) % 7) * 2 + 2], "frei": t in (25, 26) or (t + 0) % 7 in (5, 6),
     "wochenende": (t + 0) % 7 in (5, 6), "soll": not (t in (25, 26) or (t + 0) % 7 in (5, 6)),
     "tagessoll_zeit": "" if t in (25, 26) or (t + 0) % 7 in (5, 6) else "08:00", "art": "", "feiertag": "1. Weihnachtstag" if t == 25 else ""}
    for t in range(1, 32)]}                                     # 01.12.2026 ist ein Dienstag: (t + 0) % 7 == 1 heißt Di


class KontoNameAngespart(unittest.TestCase):
    """Sichtbare Texte nennen das Konto unverändert „Angesparter Urlaub“, groß und nicht gebeugt (Name der Art wie in der Hilfe)."""

    def test_urlaub_und_tagblatt_nutzen_den_namen(self):
        urlaub, blatt = webtext.lesen("seiten/urlaub.js"), webtext.lesen("bausteine/tagblatt.js")
        self.assertIn("Noch kein Angesparter Urlaub eingetragen.", urlaub)
        self.assertIn("Anspruch, Übertrag und „Angesparter Urlaub“ änderst du unter „Erweitert“.", urlaub)
        self.assertIn(">Konto (Angesparter Urlaub)</label>", blatt)
        for alt in ("kein angesparter Urlaub", "angesparten Urlaub änderst", "(angesparter Urlaub)"):
            self.assertNotIn(alt, urlaub + blatt)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class PlanenBlatt(unittest.TestCase):
    """M3: Blatt mit Monats-Raster; erster Tipp = erster Tag, zweiter = letzter (rückwärts getauscht), Vorschau aus /api/monat."""

    def test_zweiter_tipp_rueckwaerts_wird_getauscht(self):
        r = node("seiten/urlaub.js", "(() => { planTipp('2026-12-10'); planTipp('2026-12-03'); return [planVon, planBis]; })()")
        self.assertEqual(r, ["2026-12-03", "2026-12-10"])

    def test_dritter_tipp_beginnt_neu(self):
        r = node("seiten/urlaub.js", "(() => { planTipp('2026-12-03'); planTipp('2026-12-10'); planTipp('2026-12-15'); return [planVon, planBis]; })()")
        self.assertEqual(r, ["2026-12-15", ""])

    def test_arbeitstage_aus_dem_monat(self):
        """Soll-Tage im Zeitraum aus /api/monat, über Wochenende und Feiertag hinweg; Jahreswechsel: Tage anderer Monate fehlen nicht."""
        n = node("seiten/urlaub.js", f"planArbeitstage({json.dumps(MONAT_DEZ['tage'])}, '2026-12-21', '2026-12-31')")
        self.assertEqual(n, 8)                                     # 21.–24. und 28.–31.; 25. Feiertag, 26./27. Wochenende
        self.assertEqual(node("seiten/urlaub.js", f"planArbeitstage({json.dumps(MONAT_DEZ['tage'])}, '2026-12-25', '2026-12-25')"), 0)

    def test_arbeitstage_vor_dem_erfassungsbeginn(self):
        """Abnahme 16.12.2026: Vor dem Erfassungsbeginn hat ein Arbeitstag kein Soll (soll False), bleibt aber ein Arbeitstag laut Kalender (tagessoll_zeit)."""
        tage = [{**t, "soll": False, "vor_konto": True} if t["datum"] < "2026-12-28" else t for t in MONAT_DEZ["tage"]]
        self.assertEqual(node("seiten/urlaub.js", f"planArbeitstage({json.dumps(tage)}, '2026-12-21', '2026-12-31')"), 8)

    def test_arten_ohne_abgeschaltete_module(self):
        arten = node("seiten/urlaub.js", "planArten(false).map(a => a[0])", konfig={"module_aus": ["gleittage"]})
        self.assertIn("sonderurlaub_tag", arten)
        self.assertNotIn("kind_krank", arten)                     # nicht planbar (R5)
        self.assertNotIn("gleittag", arten)
        self.assertNotIn("sonderurlaub_tag", node("seiten/urlaub.js", "planArten(false).map(a => a[0])", konfig={"module_aus": ["sonderurlaub"]}))

    def test_raster_tastatur_und_zustand(self):
        html = node("seiten/urlaub.js", f"(() => {{ planVon = '2026-12-03'; planBis = '2026-12-04'; return planRaster({json.dumps(MONAT_DEZ)}); }})()")
        self.assertIn('role="grid"', html)
        self.assertIn('aria-pressed="true"', html)
        self.assertIn("1. Weihnachtstag", html)
        js = webtext.lesen(PLANBLATT)
        for taste in ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"):
            self.assertIn(taste, js)

    def test_name_des_feiertags_maskiert(self):
        m = json.loads(json.dumps(MONAT_DEZ))
        m["tage"][0]["feiertag"] = '<img src=x onerror="alert(1)">'
        html = node("seiten/urlaub.js", f"planRaster({json.dumps(m)})")
        self.assertNotIn("<img", html)

    def test_eintragen_zeigt_rueckgaengig(self):
        js = webtext.lesen(PLANBLATT)
        self.assertIn("rueckgaengigZeigen(", js)
        for alt in ("planLetzte", "function planRueckgaengig", "Letzte Eintragung rückgängig"):     # der Name bleibt leer, bis AKTIONEN ihn nicht mehr nennt
            self.assertNotIn(alt, js)
        r = node("seiten/urlaub.js", "(async () => { planArt = 'urlaub'; planVon = '2026-12-03'; planBis = '2026-12-04'; await planEintragen(); return [GESENDET.at(-1), GEZEIGT]; })()",
                 {"POST /planung": {"ok": True, "eingetragen": 2, "rueckgaengig": {"id": "r1", "text": "2 Tage Urlaub eingetragen."}}},
                 vorher="let GEZEIGT = null; const rueckgaengigZeigen = a => { GEZEIGT = a; }; const zeigen = () => {}; const toast = () => {};" + BLATT_ZU)
        self.assertEqual(r[0][2], {"art": "urlaub", "von": "2026-12-03", "bis": "2026-12-04", "angespart": 0})
        self.assertEqual(r[1]["rueckgaengig"]["id"], "r1")


def block(**mehr) -> dict:
    """Ein Block aus /api/horest (Monat oder Jahr)."""
    return {"titel": "November 2026", "ist": "100:00", "geplant": "40:00", "gesamt": "140:00", "grenze80": "112:00", "ho": "80:00", "quote": "80,00 %",
            "rot": False, "rest": "32:00", "rest_min": 1920, "ueberschritten": "00:00", "ueberschritten_min": 0, "rest_tage": 4, "rest_tage_std": "00:00",
            "ueber_tage": 0, "ueber_tage_std": "00:00", "tag_laenge": "08:00", **mehr}


def prognose(**mehr) -> dict:
    """Prognose aus /api/horest mit sechs Varianten (letzte rot)."""
    return {"auto_quote": "78,00 %", "auto_rot": False, "ohne_daten": False, "ende_offen": False, "buero_reicht_nicht": False, "noetig": "00:00", "noetig_tage": 0,
            "varianten": [{"rate": r, "quote": f"{90 - 5 * r},00 %", "rot": r == 5} for r in range(6)], **mehr}


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Spielraum(unittest.TestCase):
    """Reiter Spielraum: „Bei diesem Tempo“ liest auto_quote/auto_rot, ohne Daten ein Strich, keine Folgerung aus varianten.at(-1)."""

    def karte(self, p=None, **b):
        """HTML der Karte für block(**b) und die Prognose p."""
        return node("seiten/horest.js", f"restKarte({json.dumps(block(**b))}, 'm', {json.dumps(p)})")

    @staticmethod
    def wert_tempo(html):
        """Der Wert der Zeile „Bei diesem Tempo“ (erstes <b class=…> danach; die Hilfe davor hat keines)."""
        tempo = html[html.index("Bei diesem Tempo"):]
        return tempo[tempo.index("<b class="):]

    def test_tempo_liest_auto_quote(self):
        html = self.karte(prognose(auto_quote="83,00 %", auto_rot=True))
        self.assertTrue(self.wert_tempo(html).startswith('<b class="rot">83,00 %</b>'))

    def test_ohne_daten_strich(self):
        html = self.karte(prognose(ohne_daten=True, auto_quote="70,00 %"))
        self.assertTrue(self.wert_tempo(html).startswith('<b class="">–</b>'))
        self.assertNotIn("70,00 %", html)

    def test_keine_folgerung_aus_letzter_variante(self):
        js = webtext.lesen("seiten/horest.js")
        self.assertNotIn("varianten.at(-1)", js)
        self.assertNotIn("varianten[5]", js)
        self.assertIn("buero_reicht_nicht", js)
        self.assertIn("ohne_daten", js)

    def test_weniger_als_ein_tag(self):
        html = self.karte(None, rest_min=180, rest="03:00", rest_tage=0, rest_tage_std="03:00")
        self.assertIn("weniger als 1 Tag", html)
        self.assertNotIn("0 Tage und", html)

    def test_rote_zahl_wirklich_rot(self):
        self.assertIn(".spiel .zeile b.rot{", webtext.lesen("seiten/horest.css"))

    def seite(self, **p):
        """HTML der Seite für Monat- und Jahr-Prognose prognose(**p) mit gewählter Annahme (Felder der Jahres-Prognose)."""
        pr = prognose(status="sicher", jahr=2026, quote_ende="78,00 %", rate=1, rate_auto=1, rate_hand=False, restwochen=6, reserve="10:00", reserve_tage=1, **p)
        return node("seiten/horest.js", "seiteHoRest()",
                    {"GET /horest/2026/11": {"monat_block": block(), "jahr_block": block(titel="Jahr 2026"), "monat_prognose": pr, "jahr_prognose": pr}})

    def test_buero_wahl_in_der_jahr_karte(self):
        """D14 (N12): Die Wahl „Büro pro Woche“ steht als Abschnitt in der Jahr-Karte, kein eigener Kasten .prognose unter den Karten."""
        html = self.seite()
        self.assertNotIn('class="prognose', html)
        monat, jahr_karte = html.split("</section>")[:2]
        self.assertNotIn("varianten", monat)
        self.assertIn('<h3 class="unter"', jahr_karte)
        self.assertIn('class="varianten"', jahr_karte)
        self.assertIn("auto-knopf", jahr_karte)

    def test_jahresend_quote_nur_einmal(self):
        """D14 (N12): Mit „Automatisch“ steht die Quote am Jahresende nur in „Bei diesem Tempo“, nicht noch einmal in einem Kasten."""
        jahr_karte = self.seite().split("</section>")[1]
        self.assertEqual(jahr_karte.count("78,00 %"), 1)


def jahr_antwort(**gesamt) -> dict:
    """Antwort von GET /api/jahr/2026; Januar und Februar vor Beginn der Erfassung."""
    monate = [{"monat": m, "name": n, "summe": {"quote": 0.5, "ho_tage": 1, "dst_tage": 1, "urlaub": 0, "soll_tage": 20}, "rot": False, "vor_beginn": m < 3,
               "text": {"quote": "50,00 %", "ho": "08:00", "dst": "08:00", "ist": "16:00"}}
              for m, n in enumerate(["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"], 1)]
    return {"jahr": 2026, "monate": monate, "rot": False, "jahr_prognose": prognose(status="sicher"),
            "gesamt": {"quote": 0.5, "ho_tage": 12, "dst_tage": 12, "urlaub": 0, "soll_tage": 240, "start": None, **gesamt},
            "text": {"quote": "50,00 %", "ho": "96:00", "dst": "96:00", "ist": "192:00"}}


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Jahr(unittest.TestCase):
    """Reiter Jahr: kein Prognose-Block, Balken in der linken Karte, „Stand bis …“ bei Startwerten, Monate vor Beginn grau."""

    def seite(self, **gesamt):
        """HTML der Seite Jahr (ohne Modul Gleitzeit: keine Karte des Verlaufs)."""
        return node("seiten/jahr.js", "seiteJahr()", {"GET /jahr/2026": jahr_antwort(**gesamt)}, {"module_aus": ["gleitzeit"]}, ZEIT_HELFER + webtext.lesen("bausteine/gleitzeit_verlauf.js") + webtext.lesen("bausteine/formate.js"))

    def test_ohne_prognose_block(self):
        self.assertNotIn("jahresPrognoseHtml", webtext.lesen("seiten/jahr.js"))
        self.assertNotIn("Quote je Monat</h2>", self.seite())

    def test_balken_in_der_linken_karte(self):
        html = self.seite()
        erste = html[:html.index('<section class="card" aria-labelledby="jahr-monate-t">')]
        self.assertIn('<div class="balken">', erste)
        self.assertEqual(erste.count('class="card'), 1)

    def test_stand_bis_bei_startwerten(self):
        self.assertIn("Stand bis 28.02.2026 (Startwerte)", self.seite(start={"ab": "2026-03-01"}))
        self.assertNotIn("Stand bis", self.seite())

    def test_monate_vor_beginn_grau(self):
        html = self.seite()
        self.assertEqual(html.count('class="vor-beginn"'), 1)                # UX-Prüfung 05.12.2026: eine Zeile für alle Monate davor, ohne Sprung
        self.assertIn(bericht.VOR_BEGINN, html)

    # Jahresrückblick (22.11.2026): Krank-Kachel, Gleitzeit-Verlauf und Jahres-PDF; Module blendet CSS (data-modul) bzw. modulAn aus.
    VERLAUF = {"jahr": 2026, "punkte": [{"datum": "2026-01-04", "saldo_min": 30}], "plus_min": 600, "minus_min": 600}

    def rueckblick(self, konfig=None):
        """HTML der Seite Jahr mit dem Baustein Gleitzeit-Verlauf und einer Antwort für den Verlauf."""
        return node("seiten/jahr.js", "seiteJahr()", {"GET /jahr/2026": jahr_antwort(krank=3), "GET /gleitzeit/verlauf/2026": self.VERLAUF},
                    konfig, ZEIT_HELFER + webtext.lesen("bausteine/gleitzeit_verlauf.js") + webtext.lesen("bausteine/formate.js"))

    def test_krank_kachel(self):
        self.assertIn('<div data-modul="krank"><b>3</b><span>Krank</span></div>', self.rueckblick())

    def test_gleitzeit_verlauf(self):
        self.assertIn("Gleitzeit-Verlauf 2026", self.rueckblick())
        self.assertNotIn("Gleitzeit-Verlauf", self.rueckblick({"module_aus": ["gleitzeit"]}))

    def test_jahres_pdf_knopf(self):
        self.assertIn('<a class="btn prim" href="api/jahr/2026.pdf" aria-label="Jahresrückblick 2026: Jahres-PDF">Jahres-PDF</a>', self.rueckblick())   # exportKnoepfe (Einheitlichkeit P3)

    def test_pdf_name(self):
        quelle = re.search(r"function pdfName\(url\) \{.*?\n\}\n", webtext.lesen("grundlage.js"), re.S)[0]
        lauf = subprocess.run(["node", "-e", quelle + 'console.log(pdfName("api/jahr/2026.pdf"))'], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.stdout.strip(), "Zeiterfassung-Jahresrueckblick-2026.pdf")


class Zustaende(unittest.TestCase):
    """Zustände der Design-Prüfung für die Seiten dieses Bereichs (Namen nach oberflaeche-uebergaben 3 und 4)."""

    def test_zustaende_vorhanden(self):
        ordner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "werkzeuge", "pruefen", "zustaende")
        erwartet = {"krank.mjs": ["krank/phase-frei", "krank/vor-beginn"], "sondertage.mjs": ["sondertage/zaehler", "sondertage/limit-erreicht"],
                    "jahr.mjs": ["jahr/mit-startwerten", "jahr/ohne-spielraum", "jahr/ohne-homeoffice", "jahr/rueckblick"],
                    "horest.mjs": ["horest/ohne-daten"], "urlaub.mjs": ["urlaub/planung-eingetragen-rueckgaengig", "urlaub/planen-blatt", "urlaub/krank-und-sondertage-aus"]}
        for datei, namen in erwartet.items():
            with open(os.path.join(ordner, datei), encoding="utf-8") as f:
                text = f.read()
            for n in namen:
                self.assertIn(f'["{n}", ', text, datei)


class UrlaubsNamen(unittest.TestCase):
    """Prüferfund 30.11.2026: Erholungsurlaub und Angesparter Urlaub heißen überall genau so und stehen nie als Summe „Urlaub“ da."""

    def test_kacheln_monat_und_jahr(self):
        for seite, name in (("seiten/monat.js", 'reihe("Erholungsurlaub"'), ("seiten/jahr.js", "<span>Erholungsurlaub</span>")):   # Monat seit D5 als Reihe
            text = webtext.lesen(seite)
            self.assertIn(name, text, seite)
            self.assertNotIn("<span>Urlaub</span>", text, seite)

    def test_hilfe_uebersicht_nennt_beide_konten(self):
        hilfe = webtext.lesen("seiten/hilfe.js")
        ab = hilfe.index("const hilfeUebersichtTage")
        text = hilfe[ab:hilfe.index("\n//", ab)]                     # Pfeilfunktion über zwei Zeilen bis zum nächsten Kommentar
        self.assertIn('["Tage Erholungsurlaub", modulAn("urlaub")]', text)
        self.assertIn('["Tage Angesparter Urlaub", modulAn("angespart")]', text)
        self.assertNotIn("Urlaubstage", text)

    def test_kalender_namen(self):
        from ausgabe import export
        self.assertEqual((export.ICS_ARTEN["urlaub"], export.ICS_ARTEN["angespart"]), ("Erholungsurlaub", "Angesparter Urlaub"))

    def test_kalender_uid_bleibt_nach_der_umbenennung(self):
        """Termin-UID wie vor der Umbenennung („…-urlaub@“): sonst legt ein erneuter Import doppelte Termine an statt sie zu ersetzen."""
        import inspect
        from datetime import date
        from ausgabe import export
        from kern.regeln import Tag
        leer = {n: "" for n in inspect.signature(Tag).parameters}
        for art, tag in (("urlaub", 4), ("angespart", 6)):
            ics = export.kalender_ics([Tag(**{**leer, "datum": date(2036, 3, tag), "art": art})], lambda d: False).decode("utf-8")
            self.assertIn(f"UID:zeiterfassung-2036-03-0{tag}-urlaub@zeiterfassung", ics, art)


if __name__ == "__main__":
    unittest.main()
