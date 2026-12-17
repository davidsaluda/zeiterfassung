# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Oberfläche Runde 2.6, Bereich Auswertung: Export (je Export eine Karte mit Vorschau), Monatsnachweis und Steuer (Zeiträume statt Listen).

Die Seiten laufen in Node mit erfundenen Antworten der API (nur Anzeige, keine Datenbank). Geprüft wird, was die Seite aus den Feldern
des Rechenkerns macht; gerechnet wird dort nicht."""
import json
import os
import re
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.…“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402
from kern import bericht  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

# Einzeilige Helfer der Grundlage, die die Seiten brauchen (werden aus dem Quelltext übernommen, nicht nachgebaut)
HELFER = ("const esc =", "const kl =", "const md =", "const pad =", "const komma =", "const anzahl =", "const de =", "const iso =",
          "const hhmm =", "const MONATE =", "const modulAn =", "const ARTEN =", "const ANSEHEN =", "const leerHtml =", "const VOR_ERFASSUNG_SATZ =", "const vorErfassungHtml =", "const auswahlHeute =", "const wertZeile =", "const karteMitTitel =", "const tabelleHtml =", "const KOPF_NAMEN =", "const kopfHtml =")
BOESE = '<img src=x onerror="alert(1)">'                                      # Text aus der API, der nie als HTML ankommen darf


def _helfer() -> str:
    """Die Zeilen aus HELFER aus allen Skripten (ARTEN geht über mehrere Zeilen: bis zum Semikolon)."""
    zeilen, aus, offen = webtext.lesen(webtext.GESAMT_SKRIPT).splitlines(), [], False
    for z in zeilen:
        if z.startswith(HELFER) or offen:
            aus.append(z)
            offen = not z.rstrip().endswith(";")
    return "\n".join(aus)


def node(seite: str, aufruf: str, api: dict = None, konfig: dict = None, hash_: str = "", speicher: dict = None) -> object:
    """Lädt die Helfer, dauer.js, zeitnavi.js, formate.js und die Seite in Node (heute = 20.11.2026, Adresse hash_), beantwortet api(m, pfad) aus dem
    Wörterbuch api (Schlüssel „GET /pfad“) und gibt das Ergebnis von aufruf (await erlaubt) als JSON zurück."""
    prog = "\n".join([f"let KONFIG = {json.dumps({'ho_grenze': 80, 'ho_modus': 'grenze', **(konfig or {})})};",
                      "const window = globalThis; const heute = new Date(2026, 10, 20, 12); let jahr = 2026, monat = 11, exportWahl = null;",
                      f"const GEMERKT = {json.dumps(speicher or {})}; const speicher = {{l: (k, v) => GEMERKT[k] ?? v, s(k, v) {{ GEMERKT[k] = v; }}}};",
                      f"const location = {{hash: {json.dumps(hash_)}}}; const hashTeile = () => (location.hash.replace(/^#\\/?/, '') || 'start').split('/');",
                      "const hoModus = () => KONFIG.ho_modus; const einOrt = () => ({kein: 'dst', nur: 'ho'})[hoModus()] || ''; const sym = n => '';",
                      "const teilenMoeglich = () => false, teilenAn = () => false, alsApp = () => false, seiteWeg = s => false;",
                      "const weg = (s, u) => u ? 'Einstellungen → ' + u : 'Auswertung → Monatsnachweis'; let gezeigt = 0; const zeigen = () => { gezeigt++; };",
                      "const wegLink = (von, ziel) => `im Reiter <a href=\"#/${ziel}\">Monatsnachweis</a>`;",   # wie bereiche.wegLink im selben Bereich (test_ux_seiten_0512)
                      f"const ANTWORT = {json.dumps(api or {})}; const GESENDET = [];",
                      "async function api(m, p, b) { GESENDET.push([m, p, b]); const a = ANTWORT[m + ' ' + p]; if (a === undefined) throw new Error('keine Antwort: ' + m + ' ' + p); return a; }",
                      _helfer(), webtext.lesen("bausteine/dauer.js"), webtext.lesen("bausteine/zeitnavi.js"), webtext.lesen("bausteine/formate.js"), webtext.lesen(seite),
                      f"(async () => console.log(JSON.stringify(await ({aufruf}))))();"])
    return node_json(prog)


def monat_tag(tag: int, **mehr) -> dict:
    """Zeile von GET /api/monat/2026/11 (nur die Felder, die die Vorschau liest)."""
    return {"datum": f"2026-11-{tag:02d}", "tag": tag, "wt": "Mo", "ho": "", "dst": "", "art": "", "ist_soll_min": 0, **mehr}


TAGE_ALLE = [{"datum": "2025-12-30", "art": "urlaub", "ho_minuten": 0, "dienststelle_minuten": 0},
             {"datum": "2026-01-02", "art": "", "ho_minuten": 465, "dienststelle_minuten": 0},
             {"datum": "2026-01-05", "art": "", "ho_minuten": 180, "dienststelle_minuten": 300},
             {"datum": "2026-01-07", "art": "krank", "ho_minuten": 0, "dienststelle_minuten": 0},
             {"datum": "2026-01-08", "art": "urlaub", "ho_minuten": 0, "dienststelle_minuten": 0},
             {"datum": "2026-01-09", "art": "krank_dienst", "ho_minuten": 120, "dienststelle_minuten": 0},
             {"datum": "2026-03-02", "art": "gleittag", "ho_minuten": 0, "dienststelle_minuten": 0}]
STEUER = {"jahr": 2026, "quote": "73,2 %", "ho_stunden": "620:00", "dst_stunden": "227:00", "ho_tage": 80, "dst_tage": 30, "urlaub": 9, "angespart": 2,
          "gleittage": 1, "sonderurlaub": 1, "krank": 1, "krank_attest": 0, "kind_krank": 2, "krank_dienst": 1, "familientage": 0, "elternzeit_tage": 0,
          "start": None, "stand_bis": "", "krank_zeitraeume": [], "elternzeit_zeitraeume": []}


def export_api(**mehr) -> dict:
    """Antworten für die Export-Seite (November 2026 und 2025 mit Einträgen)."""
    return {"GET /zeitraeume": {"monate": ["2026-11", "2026-03", "2026-01", "2025-12"]},
            "GET /monat/2026/11": {"tage": [monat_tag(1, wt="So"), monat_tag(2, ho="07:45", ist_soll_min=465), monat_tag(3, art="urlaub"),
                                            monat_tag(4, ho="03:00", dst="05:00", ist_soll_min=480), monat_tag(5, dst="08:00", ist_soll_min=480),
                                            monat_tag(6, ho="07:00", ist_soll_min=420), monat_tag(9, ho="01:00", ist_soll_min=60)]},
            "GET /steuer/2026": STEUER, "GET /steuer/2025": {**STEUER, "jahr": 2025, "quote": "50,0 %"},
            "GET /export.json": {"anzahl": len(TAGE_ALLE), "tage": TAGE_ALLE}, **mehr}


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Export(unittest.TestCase):
    """Reiter Export (M5): erste Karte Teilen, dann eine Karte „Zeitraum“ mit der Wahl für alle Karten (Einheitlichkeit P3), je Export eine Karte
    mit Vorschau aus der JSON-Route und Format-Knöpfen."""

    def seite(self, konfig=None, **mehr):
        """HTML der Export-Seite."""
        return node("seiten/export.js", "seiteExport()", export_api(**mehr), konfig)

    def karten(self, html):
        """Überschriften der Karten in Reihenfolge."""
        return re.findall(r'<h2 id="ex-\w+-t">([^<]*)</h2>', html)

    def test_karten_in_reihenfolge(self):
        html = self.seite()
        self.assertEqual(self.karten(html), ["Zeitraum", "Monat November 2026", "Homeoffice-Übersicht 2026", "Kalender (Abwesenheiten)", "Alle erfassten Tage"])
        self.assertLess(html.index("Teilen-Menü"), html.index('id="ex-wahl-t"'))                     # „Teilen statt Herunterladen“ steht zuerst
        self.assertIn('im Reiter <a href="#/monatsnachweis">Monatsnachweis</a>', html)           # Verweiszeile, keine zweite Karte
        self.assertEqual(html.count('class="card'), 6)

    def test_vorschau_monat_fuenf_zeilen(self):
        """Erste fünf Tage mit Eintrag; HO und Büro als Text des Servers, Ist über zeitText aus Minuten, Art statt leerer Zeit."""
        html = self.seite()
        monat = html[html.index('id="ex-monat-t"'):html.index('id="ex-jahr-t"')]
        self.assertEqual(monat.count("<tr><td"), 5)
        self.assertIn("<td>2. Mo</td><td>07:45</td><td></td><td>07:45</td>", monat)
        self.assertIn("<td>3. Mo</td><td></td><td></td><td>Erholungsurlaub</td>", monat)
        self.assertNotIn("9. Mo", monat)                                                                # nur fünf Zeilen
        self.assertNotIn("1. So", monat)                                                                # Tage ohne Eintrag nicht

    def test_ist_im_dezimalformat(self):
        html = self.seite({"zeitformat": "dezimal"})
        self.assertIn("<td>7,75</td>", html)                                                             # 465 Minuten über zeitText

    def test_vorschau_uebersicht_kalender_alle_tage(self):
        html = self.seite()
        self.assertIn("<td>HO-Quote</td><td>73,2 %</td>", html)                                         # Texte wie die PDF (Debugging 16.12.2026)
        self.assertIn("<td>Tage im Büro (auch mit HO am selben Tag)</td><td>30</td>", html)
        kal = html[html.index('id="ex-kal-t"'):html.index('id="ex-alle-t"')]
        self.assertIn("<td>Erholungsurlaub</td><td>1</td>", kal)                                        # 2026: ein Urlaubstag (der 30.12.2025 zählt zu 2025)
        self.assertIn("<td>Krank</td><td>1</td>", kal)
        self.assertNotIn("Krank im Dienst", kal)                                                         # steht in keinem Kalender
        alle = html[html.index('id="ex-alle-t"'):]
        self.assertEqual(alle.count("<tr><td"), 5)
        self.assertIn("<td>30.12.2025</td><td>Erholungsurlaub</td><td></td>", alle)
        self.assertIn("<td>05.01.2026</td><td>Arbeitstag</td><td>08:00</td>", alle)                      # HO + Büro über zeitText, Art "" wie die Suche

    def test_format_links(self):
        html = self.seite()
        for pfad in ("api/monat/2026/11.pdf", "api/monat/2026/11.xlsx", "api/monat/2026/11.csv", "api/steuer/2026.pdf", "api/steuer/2026.xlsx", "api/kalender/2026.ics",
                     "api/kalender/2026.ics?ansehen=1", "api/kalender.ics", "api/export.csv"):
            self.assertIn(f'href="{pfad}"', html, pfad)
        for endung in ("docx", "odt", "ods", "md", "txt", "json", "xml"):            # nur noch nützliche Formate (25.11.2026)
            self.assertNotIn(f'.{endung}"', html, endung)

    def test_eine_wahl_fuer_alle_karten(self):
        """Monat und Jahr stehen zusammen oben in der Karte „Zeitraum“, je mit Etikett und „Heute“; das Jahr gilt für Homeoffice-Übersicht und Kalender."""
        html = node("seiten/export.js", "(exportWahl = {j: 2026, m: 3, nj: 2025}, seiteExport())", export_api(**{"GET /monat/2026/3": {"tage": []}}))
        self.assertIn('href="api/monat/2026/3.pdf"', html)
        self.assertIn('href="api/steuer/2025.pdf"', html)
        self.assertIn('href="api/kalender/2025.ics"', html)
        self.assertIn("<td>50,0 %</td>", html)
        wahl = html[html.index('id="ex-wahl-t"'):html.index('id="ex-monat-t"')]
        for feld in ("ex-monat", "ex-jahr"):
            self.assertIn(f'<label for="{feld}">', wahl)
            self.assertIn(f'<select id="{feld}"', wahl)
        self.assertEqual(html.count('class="heute-knopf"'), 2)
        self.assertEqual(html.count("<select"), 2)

    def test_heute_setzt_nur_das_eigene_feld(self):
        wahl = node("seiten/export.js", "(exportWahl = {j: 2026, m: 3, nj: 2025}, exportHeute('nj'), seiteExport().then(() => exportWahl))",
                    export_api(**{"GET /monat/2026/3": {"tage": []}}))
        self.assertEqual(wahl, {"j": 2026, "m": 3, "nj": 2026})
        wahl = node("seiten/export.js", "(exportWahl = {j: 2026, m: 3, nj: 2025}, exportHeute('monat'), seiteExport().then(() => exportWahl))", export_api())
        self.assertEqual(wahl, {"j": 2026, "m": 11, "nj": 2025})

    def test_jahr_wahl(self):
        wahl = node("seiten/export.js", "(exportWahl = {j: 2026, m: 11, nj: 2026}, exportJahrWaehlen('2025'), exportWahl)", export_api())
        self.assertEqual(wahl, {"j": 2026, "m": 11, "nj": 2025})

    def test_jahr_feld_nur_mit_jahres_karte(self):
        """Ohne Homeoffice-Übersicht und Kalender (Module aus) fragt die Karte „Zeitraum“ nur den Monat."""
        html = node("seiten/export.js", "seiteExport()", export_api(), {"module_aus": ["ex_kalender", "nachweis"]})
        self.assertIn('<select id="ex-monat"', html)
        self.assertNotIn('<select id="ex-jahr"', html)

    def test_karte_fehlt_ohne_links(self):
        """Eine Karte fehlt, wenn die Module alle ihre Links ausschließen; ihre Vorschau wird dann nicht geladen."""
        html = node("seiten/export.js", "seiteExport().then(h => [h, GESENDET.map(g => g[1])])", export_api(), {"module_aus": ["ex_kalender", "ex_daten", "nachweis"]})
        self.assertEqual(self.karten(html[0]), ["Zeitraum", "Monat November 2026"])
        self.assertNotIn("/export.json", html[1])
        self.assertNotIn("/steuer/2026", html[1])

    def test_leer(self):
        html = node("seiten/export.js", "seiteExport()", {"GET /zeitraeume": {"monate": []}})
        self.assertIn("Noch keine Einträge.", html)
        self.assertNotIn("<select", html)

    def test_texte_maskiert(self):
        html = self.seite(**{"GET /steuer/2026": {**STEUER, "quote": BOESE}})
        self.assertNotIn(BOESE, html)
        self.assertIn("&lt;img", html)


def nachweis_antwort(**mehr) -> dict:
    """Antwort von GET /api/monatsnachweis/2026/11 (drei Tage, Kopf gefüllt)."""
    return {"jahr": 2026, "monat": 11, "name": "November 2026", "kopf": {"name": "Vorname Nachname", "arbeitgeber": "Beispiel-Arbeitgeber", "personalnummer": "12345"},
            "tage": [{"datum": "2026-11-01", "tag": 1, "wt": "So", "frei": True, "kommen": "", "gehen": "", "pause": "", "stunden": "", "anmerkung": "Allerheiligen"},
                     {"datum": "2026-11-02", "tag": 2, "wt": "Mo", "frei": False, "kommen": "07:30", "gehen": "02:00 (+1)", "pause": "00:30", "stunden": "7:45", "anmerkung": ""},
                     {"datum": "2026-11-05", "tag": 5, "wt": "Do", "frei": False, "kommen": "", "gehen": "", "pause": "", "stunden": "", "anmerkung": "abwesend"}],
            "summe": {"stunden": "7:45", "urlaub": 0, "gleittage": 0, "freizeit": 0},
            "unterschrift": {"ort_datum": "", "name": "VORNAME NACHNAME", "zweite": False, "vorgesetzt": ""}, **mehr}


UNTERSCHRIFT_LEER = {"ort": "", "datum": "", "zweite": "", "vorgesetzt": ""}


def nachweis_api(monate=("2026-11", "2026-09"), abfrage="", gemerkt=None, **mehr) -> dict:
    """Antworten für den Monatsnachweis November 2026; gemerkt: Unterschrift-Angaben der Personendaten (GET /nachweiskopf)."""
    antwort = nachweis_antwort(**mehr)
    return {"GET /zeitraeume": {"monate": list(monate)}, f"GET /monatsnachweis/2026/11{abfrage}": antwort,
            "GET /nachweiskopf": {**antwort["kopf"], **UNTERSCHRIFT_LEER, **(gemerkt or {})}}


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Monatsnachweis(unittest.TestCase):
    """Reiter Monatsnachweis (funktionen.md 3): Monatswahl, Schalter „mit Beginn und Ende“, Vorschau, PDF und Word."""

    def seite(self, api=None, konfig=None, hash_="#/monatsnachweis", speicher=None):
        """HTML des Monatsnachweises."""
        return node("seiten/monatsnachweis.js", "seiteMonatsnachweis()", api or nachweis_api(), konfig, hash_, speicher)

    def test_monatswahl_im_kopf(self):
        """Monat im Kopf ‹ Titel › wie Tag, Woche und Monat (Einheitlichkeit P3, Einzelheiten in test_einheitlich_p3.NachweisKopf)."""
        html = self.seite()
        self.assertIn("<h2>November 2026</h2>", html)                                                  # Vorgabe: aktueller Monat
        self.assertIn('data-wechsel="nachweisMonatWaehlen"', html)
        self.assertIn('data-klick="nachweisHeute"', html)

    def test_monat_aus_der_adresse(self):
        api = {"GET /zeitraeume": {"monate": ["2026-11", "2026-09"]}, "GET /monatsnachweis/2026/9": nachweis_antwort(monat=9, name="September 2026"),
               "GET /nachweiskopf": {**nachweis_antwort()["kopf"], **UNTERSCHRIFT_LEER}}
        html = self.seite(api, hash_="#/monatsnachweis/2026/9")
        self.assertIn("<h2>September 2026</h2>", html)
        self.assertIn('href="api/monatsnachweis/2026/9.pdf"', html)

    def test_links_ohne_und_mit_zeiten(self):
        html = self.seite()
        self.assertIn('href="api/monatsnachweis/2026/11.pdf"', html)
        self.assertIn('href="api/monatsnachweis/2026/11.docx"', html)
        self.assertNotIn("mit-zeiten", html)
        self.assertNotIn("<th scope=\"col\">Kommen</th>", html)
        html = self.seite(speicher={"ho_nachweis_zeiten": "1"})
        self.assertIn('href="api/monatsnachweis/2026/11/mit-zeiten.pdf"', html)
        self.assertIn('href="api/monatsnachweis/2026/11/mit-zeiten.docx"', html)
        self.assertIn('<th scope="col">Kommen</th>', html)
        self.assertIn("02:00 (+1)", html)
        self.assertRegex(html, r'<input type="checkbox" id="mn-zeiten"[^>]* checked')

    def test_schalter_merkt_je_geraet(self):
        gemerkt = node("seiten/monatsnachweis.js", "(nachweisZeitenSchalten(true), [GEMERKT, gezeigt])", {})
        self.assertEqual(gemerkt, [{"ho_nachweis_zeiten": "1"}, 1])
        self.assertIn("mit Beginn und Ende", self.seite())

    def test_knoepfe_haengen_an_modulen(self):
        html = self.seite(konfig={"module_aus": ["ex_office"]})
        self.assertIn(".pdf", html)
        self.assertNotIn(".docx", html)

    def test_vorschau(self):
        html = self.seite()
        self.assertIn("Monatsnachweis November 2026", html)
        self.assertIn("Vorname Nachname", html)
        self.assertIn('<tr class="frei">', html)                                                         # Sonntag und Feiertag grau
        self.assertEqual(html.count('<tr class="frei">'), 1)                                             # U23: ein Werktag ist nie grau, auch bei Teilzeit
        self.assertIn("abwesend", html)
        self.assertIn("Arbeitsstunden gesamt", html)
        self.assertIn('<div class="nachweis-unterschrift" role="group" aria-label="Unterschrift">', html)
        self.assertIn("<small>Ort, Datum</small>", html)
        self.assertIn("<small>Unterschrift</small><b>VORNAME NACHNAME</b>", html)
        self.assertNotIn("<small>Vorgesetzter/Vorgesetzte</small>", html)
        self.assertNotIn("Name, Arbeitgeber und Personalnummer", html)

    def test_karte_unterschrift(self):
        html = self.seite()
        for feld in ('<label for="mn-u-ort">Ort</label>', '<label for="mn-u-datum">Datum</label>', '<label for="mn-u-name">Name unter der Unterschrift</label>',
                     'id="mn-u-zweite"', 'value="Vorname Nachname"', '<option value="" selected>leer (von Hand)</option>', '<option value="letzter">letzter Arbeitstag</option>'):
            self.assertIn(feld, html)
        self.assertNotIn('id="mn-u-eigen"', html)
        self.assertNotIn('id="mn-u-vorgesetzt"', html)                                                    # ab Werk ohne zweite Unterschrift
        self.assertEqual(html.count('data-wechsel="nachweisUnterschrift"'), 4)
        html = self.seite(nachweis_api(gemerkt={"ort": "Musterstadt", "datum": "heute", "zweite": "1", "vorgesetzt": "Anna Chefin"},
                                       unterschrift={"ort_datum": "Musterstadt, 20.11.2026", "name": "X", "zweite": True, "vorgesetzt": "ANNA CHEFIN"}))
        self.assertIn('<option value="heute" selected>', html)
        self.assertRegex(html, r'<input type="checkbox" id="mn-u-zweite"[^>]* checked')
        self.assertIn('value="Anna Chefin"', html)
        self.assertIn('<label for="mn-u-vorgesetzt">Name Vorgesetzter/Vorgesetzte</label>', html)
        self.assertIn('<div class="nachweis-unterschrift drei"', html)
        self.assertIn("<small>Vorgesetzter/Vorgesetzte</small><b>ANNA CHEFIN</b>", html)
        self.assertIn("Musterstadt, 20.11.2026", html)

    def test_name_und_eigenes_datum_nur_fuer_diesen_nachweis(self):
        # Name überschrieben und eigenes Datum: gehen nur als Abfrage an Vorschau und Dateien, nicht in die Personendaten
        aufruf = ("(async () => { nachweisEinmal = {monat: '2026-11', name: 'Erika M. & Co', datum: '2026-11-30', eigen: true, offen: {}}; "
                  "const html = await seiteMonatsnachweis(); return [html, GESENDET]; })()")
        abfrage = "?name=Erika+M.+%26+Co&datum=2026-11-30"
        html, gesendet = node("seiten/monatsnachweis.js", aufruf, nachweis_api(abfrage=abfrage), None, "#/monatsnachweis")
        self.assertIn(f'href="api/monatsnachweis/2026/11.pdf{abfrage.replace("&", "&amp;")}"', html)
        self.assertIn('id="mn-u-eigen"', html)
        self.assertIn('value="Erika M. &amp; Co"', html)
        self.assertFalse([g for g in gesendet if g[0] == "PUT"])

    def test_wahl_wird_gemerkt_name_nicht(self):
        aufruf = ("(async () => { const links = [{h: 'api/monatsnachweis/2026/11.pdf', getAttribute() { return this.h; }, setAttribute(k, v) { this.h = v; }}]; globalThis.document = {getElementById: () => null, querySelectorAll: () => links}; const e = f => ({dataset: {feld: f}, id: 'x'}); await nachweisUnterschrift('letzter', e('datum')); "
                  "await nachweisUnterschrift(true, e('zweite')); await nachweisUnterschrift('Ort A', e('ort')); await nachweisUnterschrift('Neu', e('name')); "
                  "await nachweisUnterschrift('eigen', e('datum')); return [GESENDET, nachweisEinmal.name, nachweisEinmal.eigen, gezeigt, links[0].h]; })()")
        api = {"PUT /nachweiskopf": {}}
        gesendet, name, eigen, gezeigt, link = node("seiten/monatsnachweis.js", aufruf, api)
        self.assertEqual(gesendet, [["PUT", "/nachweiskopf", {"datum": "letzter"}], ["PUT", "/nachweiskopf", {"zweite": "1"}], ["PUT", "/nachweiskopf", {"ort": "Ort A"}]])
        self.assertEqual((name, eigen, gezeigt), ("Neu", True, 5))
        self.assertEqual(link, "api/monatsnachweis/2026/11.pdf?name=Neu&datum=")                # sofort im Link, vor dem Neuzeichnen

    def test_klick_direkt_nach_aenderung_nimmt_sie_mit(self):
        # Ort ändern und sofort PDF klicken: Der Link trägt die Änderung schon, solange das Speichern noch läuft (sonst lieferte der Server den alten Ort)
        aufruf = ("(async () => { const links = [{h: 'api/monatsnachweis/2026/11.pdf', getAttribute() { return this.h; }, setAttribute(k, v) { this.h = v; }}]; "
                  "globalThis.document = {getElementById: () => null, querySelectorAll: () => links}; const waehrend = []; "
                  "api = async (m, p, b) => { waehrend.push(links[0].h); return {}; }; const e = f => ({dataset: {feld: f}, id: 'x'}); "
                  "await nachweisUnterschrift('Ort A', e('ort')); await nachweisUnterschrift(true, e('zweite')); await nachweisUnterschrift('Chefin', e('vorgesetzt')); "
                  "await nachweisUnterschrift('heute', e('datum')); return [waehrend, links[0].h]; })()")
        waehrend, danach = node("seiten/monatsnachweis.js", aufruf, {})
        self.assertEqual(waehrend, ["api/monatsnachweis/2026/11.pdf?ort=Ort+A", "api/monatsnachweis/2026/11.pdf?zweite=1",
                                    "api/monatsnachweis/2026/11.pdf?vorgesetzt=Chefin", "api/monatsnachweis/2026/11.pdf?datum=heute"])
        self.assertEqual(danach, "api/monatsnachweis/2026/11.pdf")                                     # gespeichert: wieder ohne Abfrage

    def test_kopf_fehlt(self):
        html = self.seite(nachweis_api(kopf={"name": "", "arbeitgeber": "", "personalnummer": ""}))
        self.assertIn("Name, Arbeitgeber und Personalnummer trägst du unter", html)
        self.assertIn('href="#/einstellungen/person"', html)

    def test_leer(self):
        html = self.seite(nachweis_api(monate=("2026-09",)))
        self.assertIn("Noch keine Einträge in diesem Monat.", html)
        self.assertIn('href="#/monat/2026/11"', html)
        self.assertNotIn("Arbeitsstunden gesamt", html)

    def test_texte_maskiert(self):
        tage = nachweis_antwort()["tage"]
        tage[1] = {**tage[1], "anmerkung": BOESE}
        html = self.seite(nachweis_api(kopf={"name": BOESE, "arbeitgeber": "", "personalnummer": ""}, tage=tage))
        self.assertNotIn(BOESE, html)
        self.assertEqual(html.count("&lt;img"), 3)                                                     # Anmerkung, Kopf und Feld „Name unter der Unterschrift“


ZEITRAUM = {"von": "09.03.2026", "bis": "10.03.2026", "tage": 2, "ab_vorjahr": False, "ins_folgejahr": False, "hinweis": "", "attest_tage": 2,
            "attest_text": "mit Attest", "attest_datum": "09.03.2026"}
START = {"ab": "2026-06-16", "ho_min": 6000, "dst_min": 2730, "urlaub": 10, "gleittage": 2, "krank": 3, "kind_krank": 1}


def zutun_mit(*kennungen, aus=()) -> str:
    """JS, das zutunLaden (Antwort mit den Kennungen) und zutunSichtbar (ohne die abgehakten in aus) ersetzt und die Aufrufe zählt."""
    eintraege = [{"id": k, "stufe": "info"} for k in kennungen]
    return (f"globalThis.ZUTUN_ABRUFE = 0; globalThis.zutunLaden = async () => (ZUTUN_ABRUFE++, {{eintraege: {json.dumps(eintraege)}}}); "
            f"globalThis.zutunSichtbar = a => a.eintraege.filter(e => !{json.dumps(list(aus))}.includes(e.id));")


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class NachweisVormonat(unittest.TestCase):
    """Fund MONAT (Bedienung 16.12.2026): In den ersten Tagen eines Monats öffnet der Nachweis ohne Monat in der Adresse den Vormonat, solange
    „Zu tun“ an dessen Nachweis erinnert (dieselbe Quelle, keine zweite Regel); „Heute“ öffnet immer den laufenden Monat."""

    def start(self, heute: str, zutun: str) -> list:
        """[Startmonat, Abrufe von Zu tun] am Tag heute (JJJJ-MM-TT) mit dem Zu-tun-Ersatz zutun."""
        j, m, t = (int(x) for x in heute.split("-"))
        aufruf = f"(async () => {{ {zutun} heute.setTime(new Date({j}, {m - 1}, {t}, 12).getTime()); return [await nachweisStartMonat(), ZUTUN_ABRUFE]; }})()"
        return node("seiten/monatsnachweis.js", aufruf)

    def test_erste_tage_mit_erinnerung_vormonat(self):
        self.assertEqual(self.start("2026-12-03", zutun_mit("sicherung", "monatsnachweis-2026-11")), ["2026-11-01", 1])

    def test_bis_zur_grenze_einschliesslich(self):
        self.assertEqual(self.start("2026-12-10", zutun_mit("monatsnachweis-2026-11"))[0], "2026-11-01")

    def test_nach_der_grenze_laufender_monat_ohne_abruf(self):
        self.assertEqual(self.start("2026-12-11", zutun_mit("monatsnachweis-2026-11")), ["2026-12-11", 0])

    def test_ohne_erinnerung_laufender_monat(self):
        self.assertEqual(self.start("2026-12-03", zutun_mit("sicherung"))[0], "2026-12-03")

    def test_abgehakt_laufender_monat(self):
        self.assertEqual(self.start("2026-12-03", zutun_mit("monatsnachweis-2026-11", aus=["monatsnachweis-2026-11"]))[0], "2026-12-03")

    def test_zutun_aus_laufender_monat(self):
        zutun = "globalThis.ZUTUN_ABRUFE = 0; globalThis.zutunLaden = async () => null; globalThis.zutunSichtbar = a => (a?.eintraege || []);"
        self.assertEqual(self.start("2026-12-03", zutun)[0], "2026-12-03")

    def test_jahreswechsel_dezember_des_vorjahres(self):
        self.assertEqual(self.start("2027-01-05", zutun_mit("monatsnachweis-2026-12"))[0], "2026-12-01")

    def test_fremde_kennung_zaehlt_nicht(self):
        self.assertEqual(self.start("2026-12-03", zutun_mit("monatsnachweis-2026-13x"))[0], "2026-12-03")

    def test_seite_ohne_monat_zeigt_vormonat(self):
        aufruf = f"(async () => {{ {zutun_mit('monatsnachweis-2026-11')} heute.setTime(new Date(2026, 11, 3, 12).getTime()); return await seiteMonatsnachweis(); }})()"
        html = node("seiten/monatsnachweis.js", aufruf, nachweis_api(), hash_="#/monatsnachweis")
        self.assertIn("<h2>November 2026</h2>", html)
        self.assertIn('href="api/monatsnachweis/2026/11.pdf"', html)

    def test_adresse_mit_monat_bleibt(self):
        api = {**nachweis_api(), "GET /monatsnachweis/2026/12": nachweis_antwort(monat=12, name="Dezember 2026")}
        aufruf = f"(async () => {{ {zutun_mit('monatsnachweis-2026-11')} heute.setTime(new Date(2026, 11, 3, 12).getTime()); return [await seiteMonatsnachweis(), ZUTUN_ABRUFE]; }})()"
        html, abrufe = node("seiten/monatsnachweis.js", aufruf, api, hash_="#/monatsnachweis/2026/12")
        self.assertIn("<h2>Dezember 2026</h2>", html)
        self.assertEqual(abrufe, 0)

    def test_heute_oeffnet_laufenden_monat_in_der_adresse(self):
        self.assertEqual(node("seiten/monatsnachweis.js", "(nachweisHeute(), [location.hash, gezeigt])", hash_="#/monatsnachweis/2026/9"), ["#/monatsnachweis/2026/11", 0])
        self.assertEqual(node("seiten/monatsnachweis.js", "(nachweisHeute(), [location.hash, gezeigt])", hash_="#/monatsnachweis/2026/11"), ["#/monatsnachweis/2026/11", 1])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Steuer(unittest.TestCase):
    """Reiter Steuer: Zeiträume statt der alten Listen, Sonderurlaub und Kind krank, Block der Startwerte (R8)."""

    def seite(self, konfig=None, **mehr):
        """HTML der Seite Steuer."""
        return node("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": {**STEUER, **mehr}}, konfig)

    def test_werte_nur_einmal(self):
        """D22: Die Leitzahl trägt nur Zahl und Etikett; Stunden und Gleittage stehen nur in den Zeilen, nicht noch einmal im Kasten."""
        html = self.seite()
        kerne = "".join(re.findall(r'<div class="spiel-kern[^"]*">.*?</div>', html, re.S))
        self.assertIn("73,2 %", kerne)
        for doppelt in ("620:00", "227:00", "Std.", "Gleittag"):
            self.assertNotIn(doppelt, kerne)
        self.assertEqual(html.count("620:00"), 1)
        self.assertEqual(html.count("227:00"), 1)
        self.assertIn("<span>Gleittage</span><b>1</b>", html)

    def test_liest_keine_alten_listen(self):
        js = webtext.lesen("seiten/steuer.js")
        self.assertNotIn("krank_liste", js)
        self.assertNotIn("elternzeit_liste", js)

    def test_zeitraeume(self):
        html = self.seite(krank_zeitraeume=[ZEITRAUM, {**ZEITRAUM, "von": "28.12.2026", "bis": "31.12.2026", "tage": 3, "attest_tage": 0, "attest_text": "ohne Attest",
                                                         "attest_datum": "", "hinweis": "geht 2027 weiter"}],
                          elternzeit_zeitraeume=[{"von": "01.01.2026", "bis": "30.04.2026", "tage": 85, "hinweis": "begann vor 2026"}])
        self.assertIn(">Kranktage 2026</h2>", html)                                               # Jahr statt Zähler im Titel (Einheitlichkeit P3)
        self.assertIn("09.03.2026 bis 10.03.2026", html)
        self.assertIn("Attest abgegeben am 09.03.2026", html)
        self.assertIn("ohne Attest", html)
        self.assertIn("geht 2027 weiter", html)
        self.assertIn(">Elternzeit 2026</h2>", html)
        self.assertIn("01.01.2026 bis 30.04.2026", html)
        self.assertIn("begann vor 2026", html)

    def test_formate_nach_modulen(self):
        """Endprüfung 23.11.2026: Die Knöpfe „Übersicht herunterladen“ folgen den Format-Modulen wie auf der Seite Export; ohne Format keine Karte."""
        alle = self.seite()
        for endung in ("pdf", "xlsx"):
            self.assertIn(f"api/steuer/2026.{endung}", alle)
        for endung in ("csv", "docx", "odt", "ods", "md", "txt", "json", "xml"):
            self.assertNotIn(f"api/steuer/2026.{endung}", alle)
        ohne_pdf = self.seite({"module_aus": ["ex_pdf"]})
        self.assertNotIn("api/steuer/2026.pdf", ohne_pdf)
        self.assertNotIn("herunterladen", self.seite({"module_aus": ["ex_pdf", "ex_office"]}))

    def test_leere_zeitraeume(self):
        """Auftrag 29.11.2026: ohne Zeitraum keine Karte (statt „Keine.“)."""
        html = self.seite()
        self.assertNotIn("Keine.", html)
        self.assertNotIn(">Kranktage 2026</h2>", html)
        self.assertNotIn(">Elternzeit 2026</h2>", html)

    def test_sonderurlaub_und_kind_krank(self):
        html = self.seite()
        self.assertIn("<span>Sonderurlaub (Tage)</span><b>1</b>", html)
        self.assertIn("<span>Kind krank (Tage)</span><b>2</b>", html)
        html = self.seite({"module_aus": ["sonderurlaub", "kind_krank"]})
        self.assertNotIn("Sonderurlaub", html)
        self.assertNotIn("Kind krank", html)

    def test_startwerte(self):
        html = self.seite(start=START, stand_bis="15.06.2026")
        self.assertIn(bericht.STAND_BIS.format(datum="15.06.2026"), html)
        self.assertIn(f"<span>{bericht.KRANK_VOR_BEGINN}</span><b>3</b>", html)

    def test_krank_vor_beginn_nur_ueber_null(self):
        """Wie die Exporte (bericht.uebersicht_zeilen, 23.11.2026): „davon vor Beginn der Erfassung“ nur bei einem Startwert > 0."""
        html = self.seite(start={**START, "krank": 0}, stand_bis="15.06.2026")
        self.assertIn(bericht.STAND_BIS.format(datum="15.06.2026"), html)
        self.assertNotIn(bericht.KRANK_VOR_BEGINN, html)
        self.assertNotIn(bericht.KRANK_VOR_BEGINN, self.seite())                                       # Folgejahr ohne Startwerte
        self.assertIn("<span>HO-Stunden</span><b>100:00</b>", html)                                     # Minuten über zeitText
        self.assertIn("<span>Büro-Stunden</span><b>45:30</b>", html)
        html = self.seite({"zeitformat": "dezimal"}, start=START, stand_bis="15.06.2026")
        self.assertIn("<b>45,50</b>", html)
        self.assertNotIn("Startwerte", self.seite())

    def test_texte_maskiert(self):
        html = self.seite(krank_zeitraeume=[{**ZEITRAUM, "attest_text": BOESE, "hinweis": BOESE}], quote=BOESE)
        self.assertNotIn(BOESE, html)

    def test_buero_statt_dienststelle(self):
        self.assertNotIn("Dienststelle", self.seite())


class KeinInnerHtml(unittest.TestCase):
    """Die drei Seiten geben HTML nur zurück; sie schreiben nie selbst in innerHTML und nutzen kein eval."""

    def test_quelltext(self):
        for name in ("seiten/export.js", "seiten/monatsnachweis.js", "seiten/steuer.js"):
            js = webtext.lesen(name)
            self.assertNotIn("innerHTML", js, name)
            self.assertNotRegex(js, r"\beval\(|new Function", name)


if __name__ == "__main__":
    unittest.main()
