# Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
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
from kern import bericht  # noqa: E402

# KW und Woche aus zeitnavi.js (ohne dessen Startzustand), die der Gleitzeit-Verlauf für seine Tabelle braucht
ZEIT_HELFER = "\n".join(webtext.block(webtext.lesen("bausteine/zeitnavi.js"), f"function {n}(") for n in ("isoZuDatum", "datumZuIso", "kwJahr", "zeitZeitraum"))
# Einzeilige Helfer der Grundlage, die die Seiten brauchen (werden aus dem Quelltext übernommen, nicht nachgebaut)
HELFER = ("const esc =", "const kl =", "const md =", "const pad =", "const komma =", "const anzahl =", "const tage =", "const minusHinweis =", "const de =",
          "const hhmm =", "const meldung =", "const ZAHL_VOR_PROZENT =", "const ZAHL_VOR_EINHEIT =", "const WERTPAAR =", "const SPANNE =", "const ORDNUNGSZAHL =", "const festText =", "const PLAN_VORLAUF_MONAT =", "const planungsjahre =", "const MONATE =", "const modulAn =", "const artAn =", "const ART_MODUL =", "const ARTEN =", "const aufzaehlung =",
          "const segHtml =", "const wertZeile =", "const karteMitTitel =", "const tabelleHtml =", "const leerHtml =", "const auswahlHeute =", "const auffuellZeile =", "const quoteKopfHtml =", "const KOPF_ZEIT =", "const KOPF_SPIELRAUM =",
          "const KOPF_NAMEN =", "const kopfHtml =", "const KONTO_TITEL =", "const kontoKarte =", "const ZEIT_JAHR_MIN =", "const ZEIT_KAL_GRENZEN =",
          "const VORLAGEN =", "const vorlagenKnoepfe =", "const DIENSTVERHAELTNISSE =")


def _helfer() -> str:
    """Die Zeilen aus HELFER aus allen Skripten (ARTEN kann über zwei Zeilen gehen: bis zum Semikolon)."""
    zeilen, aus, offen = webtext.lesen(webtext.GESAMT_SKRIPT).splitlines(), [], False
    for z in zeilen:
        if z.startswith(HELFER) or offen:
            aus.append(z)
            offen = not z.rstrip().endswith(";")
    return "\n".join(aus)


def node(seite: str, aufruf: str, api: dict = None, konfig: dict = None, vorher: str = "") -> object:
    """Lädt die Helfer, dauer.js und die Seite in Node, beantwortet api(m, pfad) aus dem Wörterbuch api (Schlüssel „GET /pfad“) und gibt das
    Ergebnis von aufruf (await erlaubt) als JSON zurück."""
    if seite == "seiten/urlaub.js" and "alterTagHinweis" not in vorher:   # planRaster nutzt den Baustein tagblatt.js (alte Tage, die nicht zählen); import hier, weil test_ui_zeit diese Datei lädt
        import test_ui_zeit
        vorher = test_ui_zeit.MIT_TAGBLATT + chr(10) + vorher
    prog = "\n".join([f"let KONFIG = {json.dumps({'ho_grenze': 80, 'ho_modus': 'grenze', **(konfig or {})})};",
                      "const window = globalThis; let jahr = 2026, monat = 11, zeigenZaehler = 0, heute = new Date(2026, 5, 15); const speicher = {l: (k, v) => v, s() {}};",
                      "const hoModus = () => KONFIG.ho_modus; const mitGrenze = () => hoModus() === 'grenze';",
                      "const einOrt = () => ({kein: 'dst', nur: 'ho'})[hoModus()] || ''; const sym = n => '';",
                      "const ring = () => '<i class=\"ring\"></i>'; const stepper = (id, wert, schritt, min, name) => `<input id=\"${id}\" type=\"number\" value=\"${wert}\"${name ? ` aria-label=\"${name}\"` : \"\"}>`;",
                      f"const ANTWORT = {json.dumps(api or {})}; const GESENDET = [];",
                      "async function api(m, p, b) { GESENDET.push([m, p, b]); const a = ANTWORT[m + ' ' + p]; if (a === undefined) throw new Error('keine Antwort: ' + m + ' ' + p); return a; }",
                      _helfer(), webtext.lesen("bausteine/dauer.js"), webtext.lesen("bausteine/quote_ampel.js"), webtext.lesen(seite), vorher,
                      f"(async () => console.log(JSON.stringify(await ({aufruf}))))();"])
    # über stdin statt -e: Windows begrenzt die Befehlszeile auf 32767 Zeichen (WinError 206), urlaub.js allein kommt nahe heran
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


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
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort()})
        self.assertIn("Keine Krankmeldungen in 2026.", html)
        self.assertIn("Art des Tages", html)                                  # der Weg zum Eintragen

    def test_kachel_krank_im_dienst_kurz(self):
        html = node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort()})
        self.assertIn("<span>Krank im Dienst</span>", html)
        self.assertNotIn("im Dienst (nicht gezählt)", html)


def urlaub_antwort(**mehr) -> dict:
    """Antwort von GET /api/urlaub/2026 (Kind krank: 1 von 10 genommen)."""
    return {"jahr": 2026, "anspruch": 30, "uebertrag": 4, "genommen": 10, "rest": 24, "gleittage": 1, "gleittage_max": 2, "gleittage_rest": 1,
            "familientage_aktiv": False, "familientage": 0, "familientage_max": 0, "familientage_rest": 0, "sonderurlaub": 2, "kind_krank": 1,
            "kind_krank_max": 10, "kind_krank_rest": 9, "kind_krank_start": 0, "urlaub_start": 0, "gleittage_start": 0, "konten": [],
            "eigene_frei": ["2026-12-24"], "verlauf": [], "uebertrag_hand": False, "uebertrag_auto": 4, "angespart_genommen_jahr": 0, "brueckentage": [], **mehr}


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
        """Reiter Sondertage sichtbar, wenn Modul sonderurlaub, kind_krank oder (seit 29.11.2026) freizeit an ist (teamplan 5.2)."""
        js = webtext.lesen(webtext.GESAMT_SKRIPT)
        zeilen = [z for z in js.splitlines() if z.startswith(("const SEITE_MODUL =", "const SONDERTAGE_MODULE =", "const navWeg =", "const modulAn ="))]
        for aus, weg in (([], False), (["sonderurlaub"], False), (["kind_krank"], False), (["sonderurlaub", "kind_krank"], False), (["sonderurlaub", "kind_krank", "freizeit"], True)):
            prog = "\n".join([f"const KONFIG = {{module_aus: {json.dumps(aus)}}}; const mitGrenze = () => true, hoModus = () => 'grenze';",
                              "const MIT_SYNC = [], PLATTFORM = 'web';", *zeilen, "console.log(JSON.stringify(navWeg('sondertage')));"])
            lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(json.loads(lauf.stdout), weg, aus)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Urlaub(unittest.TestCase):
    """Reiter Urlaub: Hinweis „Gesamt = …“ in der Karte, keine Karte „Eigene freie Tage“ mehr (U18)."""

    def seite(self, ansicht="einfach"):
        """HTML der Urlaubskarten in der Ansicht."""
        return node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort()},
                    vorher=f"speicher.l = () => '{ansicht}';")

    def test_gesamt_satz_in_der_karte(self):
        html = self.seite()
        karte = html[html.index(">Erholungsurlaub 2026</h2>"):html.index(">Gleittage 2026</h2>")]
        self.assertIn('<p class="hinweis">Gesamt = Jahresanspruch 30 + Übertrag 4 aus 2025.</p>', karte)
        self.assertIn("änderst du unter „Erweitert“", html[html.index(">Gleittage 2026</h2>"):])

    def test_freie_tage_in_den_einstellungen(self):
        html = self.seite("erweitert")
        self.assertNotIn("Eigene freie Tage", html)
        self.assertNotIn('id="f-datum"', html)
        self.assertIn('href="#/einstellungen/arbeitszeit/2026"', html)                      # Einstellungen im Jahr der Seite

    def test_put_schickt_eigene_frei_weiter(self):
        """PUT /api/urlaub schreibt das ganze Jahr: die freien Tage müssen mit, sonst gehen sie verloren (U18)."""
        gesendet = node("seiten/urlaub.js", "(async () => { await urlaubKarten(); await urlaubPut({anspruch: 31}); return GESENDET.at(-1); })()",
                        {"GET /urlaub/2026": urlaub_antwort(), "PUT /urlaub": {"ok": True}}, vorher="const zeigen = () => {};")
        self.assertEqual(gesendet[2]["eigene_frei"], ["2026-12-24"])

    BRUECKE = {"urlaub": ["2026-05-15"], "von": "2026-05-14", "bis": "2026-05-17", "tage": 1, "frei": 4, "anlass": "<b>Fest</b>",
               "text": "Mit 1 Urlaubstag am Fr 15.05. hast du 4 Tage frei (Do 14.05. bis So 17.05., <b>Fest</b>)"}

    def test_brueckentage_karte(self):
        """Karte „Brückentage“ zeigt den Satz des Servers maskiert; mit Urlaubsplanung als Knopf, ohne als Zeile; leer mit Hinweis."""
        mit = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(brueckentage=[self.BRUECKE])})
        self.assertIn('data-klick="brueckeEintragen"', mit)
        self.assertIn("&lt;b&gt;Fest&lt;/b&gt;", mit)
        self.assertNotIn("<b>Fest</b>", mit)
        ohne = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(brueckentage=[self.BRUECKE])}, {"module_aus": ["planung"]})
        self.assertNotIn("brueckeEintragen", ohne)
        self.assertIn("Mit 1 Urlaubstag am Fr 15.05.", ohne)
        self.assertIn("Keine Brückentage mehr in 2026.", self.seite())

    def test_ab_november_zwei_karten(self):
        """Folgejahr zum Jahresende (Entscheidung des Entwicklers vom 24.11.2026): ab 1.11. je eine Karte für das laufende und das Folgejahr,
        jede mit eigenem Leertext; ein Vorschlag des Folgejahres nennt sein Jahr. Vor dem 1.11. nur das gezeigte Jahr."""
        folge = {**self.BRUECKE, "urlaub": ["2027-05-07"]}
        html = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(), "GET /urlaub/2027": {"brueckentage": [folge]}},
                    vorher="heute = new Date(2026, 10, 1);")
        self.assertLess(html.index(">Brückentage 2026</h2>"), html.index(">Brückentage 2027</h2>"))
        self.assertIn("Keine Brückentage mehr in 2026.", html)
        self.assertIn('data-arg="[2027,0]"', html.replace("&quot;", ""))
        self.assertNotIn("Brückentage 2027", node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort()}, vorher="heute = new Date(2026, 9, 31);"))

    def test_bruecke_oeffnet_planen_blatt(self):
        """Ein Vorschlag setzt Art Urlaub und die Tage und öffnet das Blatt „Urlaub planen“ (kein eigener Buchungsweg)."""
        zwei = {**self.BRUECKE, "urlaub": ["2026-12-29", "2026-12-30"]}
        r = node("seiten/urlaub.js", "(async () => { window.brueckenDaten = {2026: [BRUECKE]}; planArt = 'gleittag'; brueckeEintragen(2026, 0); return [planArt, planVon, planBis, geoeffnet]; })()",
                 vorher=f"const BRUECKE = {json.dumps(zwei)}; let geoeffnet = false; planBlattOeffnen = () => {{ geoeffnet = true; }};")
        self.assertEqual(r, ["urlaub", "2026-12-29", "2026-12-30", True])


MONAT_DEZ = {"jahr": 2026, "monat": 12, "tage": [
    {"datum": f"2026-12-{t:02d}", "tag": t, "wt": "MoDiMiDoFrSaSo"[((t + 0) % 7) * 2:((t + 0) % 7) * 2 + 2], "frei": t in (25, 26) or (t + 0) % 7 in (5, 6),
     "wochenende": (t + 0) % 7 in (5, 6), "soll": not (t in (25, 26) or (t + 0) % 7 in (5, 6)), "art": "", "feiertag": "1. Weihnachtstag" if t == 25 else ""}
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
        js = webtext.lesen("seiten/urlaub.js")
        for taste in ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"):
            self.assertIn(taste, js)

    def test_name_des_feiertags_maskiert(self):
        m = json.loads(json.dumps(MONAT_DEZ))
        m["tage"][0]["feiertag"] = '<img src=x onerror="alert(1)">'
        html = node("seiten/urlaub.js", f"planRaster({json.dumps(m)})")
        self.assertNotIn("<img", html)

    def test_eintragen_zeigt_rueckgaengig(self):
        js = webtext.lesen("seiten/urlaub.js")
        self.assertIn("rueckgaengigZeigen(", js)
        for alt in ("planLetzte", "function planRueckgaengig", "Letzte Eintragung rückgängig"):     # der Name bleibt leer, bis AKTIONEN ihn nicht mehr nennt
            self.assertNotIn(alt, js)
        r = node("seiten/urlaub.js", "(async () => { planArt = 'urlaub'; planVon = '2026-12-03'; planBis = '2026-12-04'; await planEintragen(); return [GESENDET.at(-1), GEZEIGT]; })()",
                 {"POST /planung": {"ok": True, "eingetragen": 2, "rueckgaengig": {"id": "r1", "text": "2 Tage Urlaub eingetragen."}}},
                 vorher="let GEZEIGT = null; const rueckgaengigZeigen = a => { GEZEIGT = a; }; const zeigen = () => {}; const blattZu = () => {}; const toast = () => {};")
        self.assertEqual(r[0][2], {"art": "urlaub", "von": "2026-12-03", "bis": "2026-12-04", "angespart": 0})
        self.assertEqual(r[1]["rueckgaengig"]["id"], "r1")


def block(**mehr) -> dict:
    """Ein Block aus /api/horest (Monat oder Jahr)."""
    return {"titel": "November 2026", "ist": "100:00", "geplant": "40:00", "gesamt": "140:00", "grenze80": "112:00", "ho": "80:00", "quote": "80,00 %",
            "rot": False, "rest": "32:00", "rest_min": 1920, "ueberschritten": "00:00", "ueberschritten_min": 0, "rest_tage": 4, "rest_tage_std": "00:00",
            "ueber_tage": 0, "ueber_tage_std": "00:00", "tag_laenge": "08:00", **mehr}


def prognose(**mehr) -> dict:
    """Prognose aus /api/horest mit sechs Varianten (letzte rot)."""
    return {"auto_quote": "78,00 %", "auto_rot": False, "ohne_daten": False, "buero_reicht_nicht": False, "noetig": "00:00", "noetig_tage": 0,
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
        self.assertEqual(html.count('class="klick vor-beginn"'), 2)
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
        self.assertEqual(lauf.stdout.strip(), "Jahresrueckblick-2026.pdf")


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
        for seite in ("seiten/monat.js", "seiten/jahr.js"):
            text = webtext.lesen(seite)
            self.assertIn("<span>Erholungsurlaub</span>", text, seite)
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
