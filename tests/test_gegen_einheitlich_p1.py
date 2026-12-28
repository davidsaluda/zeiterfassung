# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Paket P1 der Design-Einheitlichkeit (26.11.2026), unabhängig vom Bauteam geschrieben.

Sie prüfen die Abnahme von P1 am Verhalten statt am Quelltext: Ein Speicher-Fehler des Dienstes (echter Fehlertext aus konfig) setzt den Fokus
auf das Feld, um das es geht, und lässt alle Eingaben stehen; nach dem Teilen der Karten landen die Werte jeder Karte unverändert in der Datenbank,
ohne die Werte der anderen Karten zu ändern; die Karten der Seite Synchronisieren behalten getippte Eingaben bei einem Fehler, jede Meldung
hat ihr Feld, jedes Eingabefeld eine Beschriftung; die Schreibwege von Sicherung und Synchronisieren verlangen weiter JSON-Kopf und eigene Herkunft."""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.dirname(HIER))
from webtext import lesen  # noqa: E402
from test_ui_abwesenheit import DATUM_ZU_ISO  # noqa: E402
from testhilfen import WANDUHR_OHNE_VERSATZ  # noqa: E402
from test_einheitlich_p1 import SYNC_FASSUNGEN, sync_html  # noqa: E402  (nur der Aufbau der Seite in Node, keine Erwartungen)
from tests.vorlage import SERVER_TAKT  # noqa: E402
from daten import konfig  # noqa: E402
import server  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")

# Kleine Seite in Node: jedes abgefragte Feld entsteht beim ersten Zugriff mit dem Wert „1“ (Haken aus); FOKUS merkt, welches Feld den Fokus bekam.
SEITE = r"""const window = globalThis; window.isSecureContext = true; window.matchMedia = () => ({matches: false, addEventListener() {}, addListener() {}});
window.addEventListener = () => {}; const NodeFilter = {SHOW_TEXT: 4};
let FOKUS = null, ZEIGEN = 0, KARTE_NEU = 0; const GESENDET = [];
function element(id) { return {id, value: VORGABE[id] ?? "1", checked: false, a: {}, innerHTML: "", style: {}, dataset: {}, hidden: false,
  setAttribute(k, v) { this.a[k] = String(v); }, removeAttribute(k) { delete this.a[k]; }, addEventListener() {}, focus() { FOKUS = this.id; },
  scrollIntoView() {}, closest() { return null; }, querySelector() { return null; }, querySelectorAll() { return []; }}; }
const FELD = {}; const $ = s => s.startsWith("#") ? (FELD[s] ||= element(s.slice(1))) : null;
const document = {createTreeWalker: () => ({nextNode: () => null}), body: {dataset: {design: "web"}}, activeElement: null, cookie: "",
  documentElement: {style: {setProperty() {}}},
  querySelector: s => ({"input[name=r-modus]:checked": {value: "ab_datum"}, "input[name=ft-art]:checked": {value: "einmalig"}})[s] || null,
  querySelectorAll: s => s === "#r-tage input:checked" ? [{value: "Mo"}, {value: "Mi"}] : []};
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const kl = () => "", modulAn = () => true, weg = () => "", md = () => "", seitenCacheLeeren = () => {};
const zeigen = () => { ZEIGEN++; }; let KONFIG = {}, jahr = 2026, PLATTFORM = "desktop", PERSON = "", NETZ = false, KONFLIKTE = 0, EIGEN = "";
async function api(m, p, b) { GESENDET.push([m, p, b]); if (FEHLER) throw new Error(FEHLER); return {werte: {}}; }
let frage = async () => true;                            // Rückfrage vor einer rückwirkenden Änderung (U15): bestätigt
"""


def seite_lauf(skript: str, aufruf: str, fehler: str = "", vorgabe: dict = None, nachher: str = "") -> dict:
    """Lädt darstellung.js und skript in die kleine Seite, ruft aufruf auf (api scheitert mit fehler, wenn gesetzt) und liefert Fokus, Zeichnen,
    Gesendetes und alle Felder (Wert, Merkmale, Inhalt) als Wörterbuch."""
    prog = "\n".join([f"const FEHLER = {json.dumps(fehler)}, VORGABE = {json.dumps(vorgabe or {})};", SEITE, WANDUHR_OHNE_VERSATZ, DATUM_ZU_ISO, lesen("darstellung.js"), lesen("bausteine/dauer.js"), lesen(skript), "toast = () => {};", nachher,
                      f"(async () => {{ await {aufruf}; await new Promise(r => setTimeout(r, 0)); console.log(JSON.stringify({{FOKUS, ZEIGEN, KARTE_NEU, GESENDET,",
                      "  felder: Object.fromEntries(Object.entries(FELD).map(([k, e]) => [k, {wert: e.value, a: e.a, html: e.innerHTML}]))})); })();"])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def konfig_fehler(werte: dict) -> str:
    """Der echte Fehlertext, den der Dienst für die Werte werte meldet (konfig.pruefen); AssertionError, wenn sie gültig sind."""
    try:
        konfig.pruefen(werte)
    except konfig.KonfigFehler as e:
        return str(e)
    raise AssertionError(f"kein Fehler für {werte}")


# Fehlerhafte Eingabe je Regel (wie sie die Karte schicken kann) und das Feld, in dem die Person sie getippt hat.
REGELN_FEHLER = [({"bundesland": "XX"}, "r-bl"), ({"ho_modus": "x"}, "r-hm"), ({"ho_grenze": 101}, "r-ho"), ({"arbeitstage": ""}, "r-tage-Mo"),
                 ({"urlaub_tage": "x"}, "r-ut"), ({"zusatzurlaub_art": "x"}, "r-za"), ({"zusatzurlaub_tage": "x"}, "r-zt"), ({"gleittage_max": "x"}, "r-gt"),
                 ({"familientage_max": -1}, "r-ft"), ({"fasching_std": "99"}, "r-fa"), ({"wochenstunden": "0"}, "r-ws"),
                 ({"zutun_sicherung_tage": "x"}, "r-zs"), ({"zutun_saldo_grenze": "x"}, "r-zg"), ({"zutun_saldo_minus": "x"}, "r-zm"),
                 ({"gleitzeit_kappung": "x"}, "r-kp"), ({"kappung_stichtag": ""}, "r-ks"), ({"kappung_grenze_min": "x"}, "r-kg"), ({"kappung_ab_jahr": 0}, "r-ka"),
                 ({"pausen": [["", "00:30"]]}, "r-pa0"), ({"regelzeit": ["", "20:00"]}, "r-rb"), ({"tagesgrenze_min": 0}, "r-tm")]
KARTEN_FEHLER = [("kindKrankSpeichern", {"kind_krank_max": "x"}, "kk-max", "kk-fehler"), ("kindKrankSpeichern", {"kind_krank_dienst": "x"}, "kk-dienst", "kk-fehler"),
                 ("dienstverhaeltnisSpeichern", {"dienstverhaeltnis": "x"}, "dv-wahl", "dv-fehler"),
                 ("dienstverhaeltnisSpeichern", {"resturlaub_frist": "02-29"}, "dv-frist", "dv-fehler")]


@MIT_NODE
class FokusAufDemFeld(unittest.TestCase):
    """Abnahme P1: Jeder Speichern-Fehler mit Feld setzt den Fokus dorthin, der Fehler steht in der Karte (role=alert), nichts wird neu gezeichnet."""

    def pruefen(self, funktion: str, text: str, feld: str, box: str):
        """Ruft funktion mit dem Fehlertext text des Dienstes auf und prüft Fokus, Merkmale des Felds, Meldung und erhaltene Eingaben."""
        e = seite_lauf("seiten/einstellungen_arbeitszeit.js", f"{funktion}()", fehler=text)
        f = e["felder"]
        self.assertEqual(e["FOKUS"], feld, text)
        self.assertEqual(f["#" + feld]["a"].get("aria-invalid"), "true")
        self.assertEqual(f["#" + feld]["a"].get("aria-describedby"), box)
        self.assertIn('role="alert"', f["#" + box]["html"])
        self.assertIn(text.split(":")[0].replace("&", "&amp;"), f["#" + box]["html"])
        self.assertEqual(e["ZEIGEN"], 0, "bei einem Fehler darf die Seite nicht neu zeichnen (die Eingaben gingen verloren)")
        self.assertTrue(all(v["wert"] == "1" for k, v in f.items() if not k.endswith("-fehler")), "Eingaben verändert")

    def test_regeln_fehler_des_dienstes_am_feld(self):
        for werte, feld in REGELN_FEHLER:
            with self.subTest(regel=next(iter(werte))):
                self.pruefen("regelnSpeichern", konfig_fehler(werte), feld, "r-fehler")

    def test_falsches_ab_datum_am_datumsfeld(self):
        """„Ab einem Datum“ mit geleertem oder falschem Datumsfeld: Der Dienst meldet „Datum im Format JJJJ-MM-TT“; der Fokus gehört ins Feld #r-ab."""
        with self.assertRaises(konfig.KonfigFehler) as fehler:
            konfig._datum("")
        self.pruefen("regelnSpeichern", str(fehler.exception), "r-ab", "r-fehler")

    def test_abgetrennte_karten_fehler_am_feld(self):
        for funktion, werte, feld, box in KARTEN_FEHLER:
            with self.subTest(funktion=funktion, regel=next(iter(werte))):
                self.pruefen(funktion, konfig_fehler(werte), feld, box)

    def test_uebernahme_fehler_am_feld(self):
        self.pruefen("kappungSpeichern", "Genehmigte Übernahme: Jahr 1970 bis 2200, 0 bis 999:59 Stunden", "kp-ue", "kp-fehler")

    def test_feiertag_fehler_am_feld(self):
        """Eigener Feiertag: die Prüfung der Seite (Datum außerhalb des Jahrs) und die Texte des Dienstes führen ins Datums- bzw. Namensfeld."""
        daten = 'feiertagDaten = {liste: [], u: {jahr: 2026, erholung: 30, eigene_frei: []}};'
        faelle = [("2025-05-01", "", "ft-datum"),
                  ("2026-05-01", konfig_fehler({"feiertage_eigen": [["05-01", "x" * 500]]}), "ft-name"),
                  ("2026-05-01", konfig_fehler({"feiertage_eigen": [["13-45", "Tag"]]}), "ft-datum")]
        for datum, text, feld in faelle:
            with self.subTest(datum=datum, text=text):
                e = seite_lauf("seiten/einstellungen_arbeitszeit.js", "feiertagAnlegen()", fehler=text, vorgabe={"ft-datum": datum, "ft-name": "Tag"},
                               nachher=daten)
                self.assertEqual(e["FOKUS"], feld)
                self.assertIn('role="alert"', e["felder"]["#ft-fehler"]["html"])
                self.assertEqual(e["ZEIGEN"], 0)
                self.assertEqual((e["felder"]["#ft-datum"]["wert"], e["felder"]["#ft-name"]["wert"]), (datum, "Tag"))

    def test_fehler_ohne_feld_bleibt_in_der_karte(self):
        """Ein Fehler ohne erkennbares Feld (z. B. Speicherfehler) setzt keinen Fokus auf ein falsches Feld und steht trotzdem in der Karte."""
        e = seite_lauf("seiten/einstellungen_arbeitszeit.js", "regelnSpeichern()", fehler="Speichern gerade nicht möglich")
        self.assertIsNone(e["FOKUS"])
        self.assertIn("Speichern gerade nicht möglich", e["felder"]["#r-fehler"]["html"])
        self.assertEqual(e["ZEIGEN"], 0)


# Werte der vier Karten der Unterseite „Arbeitszeit und Regeln“ (andere als im Test des Bauteams) und was danach in den Regeln stehen muss.
KARTEN_WERTE = {"#r-bl": "NW", "#r-ut": "28", "#r-za": "keiner", "#r-zt": "0", "#r-ws": "38,5", "#r-fa": "", "#r-hm": "ohne", "#r-ho": "50", "#r-gt": "10",
                "#r-ft": "2", "#r-kp": "aus", "#r-ks": "31.03.", "#r-kg": "60", "#r-ka": "2028", "#r-rb": "07:00", "#r-re": "19:00", "#r-tm": "09:30",
                "#r-zs": "7", "#r-zg": "15", "#r-zm": "5", "#r-pa0": "06:00", "#r-pp0": "00:30", "#r-pa1": "", "#r-pp1": "", "#r-pa2": "", "#r-pp2": "", "#r-pa3": "", "#r-pp3": "", "#r-ab": "2026-02-01",
                "#kk-dienst": "eigen", "#kk-max": "9", "#dv-wahl": "angestellt", "#dv-frist": "15.04.", "#kp-ue": "3:15"}
REGELN_DANACH = {"bundesland": "NW", "urlaub_tage": 28, "zusatzurlaub_tage": 0, "wochenstunden": 38.5, "arbeitstage": "Mo,Mi", "fasching_std": None,
                 "ho_modus": "ohne", "gleittage_max": 10, "familientage_max": 2, "gleitzeit_kappung": "aus", "kappung_stichtag": "03-31",
                 "kappung_grenze_min": 3600, "kappung_ab_jahr": 2028, "regelzeit": [420, 1140], "tagesgrenze_min": 570, "zutun_sicherung_tage": 7,
                 "zutun_saldo_grenze": 15, "zutun_saldo_minus": 5, "pausen": [[360, 30]], "kind_krank_dienst": "eigen", "kind_krank_max": 9,
                 "dienstverhaeltnis": "angestellt"}


class Dienst:
    """Eigener Dienst mit leerer Datenbank in einem Wegwerf-Ordner (nie die echte Datenbank)."""

    def __init__(self):
        """Startet einen Server mit leerer Datenbank in einem Wegwerf-Ordner."""
        self.ordner = tempfile.mkdtemp()
        self.httpd, self.db = server.erstellen(self.ordner, 0)
        threading.Thread(target=self.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()

    def frage(self, methode: str, pfad: str, daten=None, kopf: dict = None) -> tuple:
        """Status und Antwort (JSON, sonst Text) einer Anfrage; ohne kopf als JSON von der eigenen Seite."""
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)
        try:
            c.request(methode, pfad, body=json.dumps(daten).encode() if daten is not None else None,
                      headers=kopf if kopf is not None else {"Content-Type": "application/json"})
            r = c.getresponse()
            roh = r.read()
            try:
                return r.status, json.loads(roh)
            except ValueError:
                return r.status, roh.decode("utf-8", "replace")
        finally:
            c.close()

    def ende(self):
        """Dienst beenden, Ordner löschen."""
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.ordner, ignore_errors=True)


@MIT_NODE
class GespeicherteWerteNachDemTeilen(unittest.TestCase):
    """Riskanter Umbau „Karte Regeln teilen“: Was die vier Karten senden, landet im echten Dienst; keine Karte ändert die Werte einer anderen."""

    @classmethod
    def setUpClass(cls):
        """Startet einen eigenen Dienst für alle Tests."""
        cls.dienst = Dienst()

    @classmethod
    def tearDownClass(cls):
        """Beendet den Dienst."""
        cls.dienst.ende()

    def gesendet(self, funktion: str) -> list:
        """Was funktion der Unterseite mit den Feldern KARTEN_WERTE an die App schickt."""
        return seite_lauf("seiten/einstellungen_arbeitszeit.js", f"{funktion}()", vorgabe={k[1:]: v for k, v in KARTEN_WERTE.items()})["GESENDET"]

    def test_alle_karten_nacheinander(self):
        for funktion in ("regelnSpeichern", "kindKrankSpeichern", "dienstverhaeltnisSpeichern"):
            for methode, pfad, daten in self.gesendet(funktion):
                with self.subTest(funktion=funktion):
                    self.assertEqual(self.dienst.frage(methode, "/api" + pfad, daten)[0], 200, (funktion, daten))
        s, d = self.dienst.frage("GET", "/api/konfig")
        self.assertEqual(s, 200)
        werte = d["werte"]
        self.assertEqual({k: werte.get(k) for k in REGELN_DANACH}, REGELN_DANACH)

    def test_kind_krank_aendert_nur_kind_krank(self):
        """Speichern der Karte „Kind krank“ schickt nur deren zwei Werte; die Regeln der Karte „Regeln“ bleiben, wie sie sind."""
        (methode, pfad, daten), = self.gesendet("kindKrankSpeichern")
        self.assertEqual((methode, pfad, sorted(daten["werte"])), ("PUT", "/konfig", ["kind_krank_dienst", "kind_krank_max"]))

    def test_dienstverhaeltnis_ohne_eigene_frist_nur_der_dienst(self):
        (_, _, daten), = self.gesendet("dienstverhaeltnisSpeichern")
        self.assertEqual(daten["werte"], {"dienstverhaeltnis": "angestellt"})

    def test_uebernahme_eigener_weg(self):
        self.assertEqual(self.gesendet("kappungSpeichern"), [["PUT", "/kappung/2026", {"uebernahme": "3:15"}]])

    def test_regeln_schicken_keine_werte_der_abgetrennten_karten(self):
        """Nach dem Teilen gehören Kind krank und Dienstverhältnis nicht mehr zu „Regeln speichern“ (sonst überschriebe die eine Karte die andere)."""
        (_, _, daten), = [g for g in self.gesendet("regelnSpeichern") if g[0] == "PUT"]   # U15: davor die Vorschau (Datum in der Vergangenheit)
        self.assertFalse({"kind_krank_dienst", "kind_krank_max", "dienstverhaeltnis", "resturlaub_frist", "resturlaub_ansparen"} & set(daten["werte"]))


# Themen-Aktionen der Seite Synchronisieren mit Eingaben und dem Meldungsfeld ihrer Karte.
SYNC_THEMEN = [("syncServer()", "sync-srv-meldung", {"sync-server": "https://zeit.example", "sync-s-benutzer": "anna", "sync-s-passwort": "geheim"}),
               ("syncGithub()", "sync-gh-meldung", {"sync-gh-repo": "konto/sync", "sync-gh-token": "ghp_beispiel"}),
               ("syncOrdner()", "sync-ordner-meldung", {"sync-ordner": "C:/Sync"}),
               ("syncFreigabe(true)", "sync-netz-meldung", {}), ("syncOberflaeche(true)", "sync-netz-meldung", {}),
               ("syncKoppeln()", "sync-kp-meldung", {})]
KARTE_STUB = "async function syncKarte() { KARTE_NEU++; }"


@MIT_NODE
class SynchronisierenFehlerInDerKarte(unittest.TestCase):
    """Nach dem Teilen in Karten: Ein Fehler steht in der Karte des Themas, die Seite zeichnet nicht neu, Getipptes bleibt stehen."""

    def test_fehler_lassen_eingaben_stehen(self):
        for aufruf, box, eingaben in SYNC_THEMEN:
            with self.subTest(aktion=aufruf):
                vorher = "\n".join(f'$("#{b}");' for b in (box, "sync-meldung"))   # beide Meldungsfelder gibt es auf der Seite
                e = seite_lauf("seiten/sync.js", aufruf, fehler="Server nicht erreichbar", vorgabe=eingaben, nachher=KARTE_STUB + "\n" + vorher)
                self.assertEqual(e["KARTE_NEU"], 0)
                self.assertIn("Server nicht erreichbar", e["felder"]["#" + box]["html"])
                self.assertIn('role="alert"', e["felder"]["#" + box]["html"])
                self.assertEqual(e["felder"]["#sync-meldung"]["html"], "", "Fehler zusätzlich oben außer Sicht")
                self.assertEqual({k: e["felder"]["#" + k]["wert"] for k in eingaben}, eingaben)

    def test_erfolg_in_der_karte_des_themas(self):
        for aufruf, box, eingaben in SYNC_THEMEN:
            with self.subTest(aktion=aufruf):
                e = seite_lauf("seiten/sync.js", aufruf, vorgabe=eingaben, nachher=KARTE_STUB + f'\n$("#{box}");')
                self.assertEqual(e["KARTE_NEU"], 1)
                self.assertIn('class="hinweis"', e["felder"]["#" + box]["html"])


def alle_sync_seiten() -> dict:
    """HTML der Seite Synchronisieren je Fassung (Aufbau aus test_einheitlich_p1)."""
    return {name: sync_html(stand, person, netz) for name, stand, person, netz in SYNC_FASSUNGEN}


@MIT_NODE
class SynchronisierenBeschriftungUndRollen(unittest.TestCase):
    """Jede Karte hat ihr Meldungsfeld (Status-Rolle), keine Kennung doppelt, jedes Feld eine Beschriftung."""

    @classmethod
    def setUpClass(cls):
        """Liest alle Seiten zum Synchronisieren einmal für alle Tests."""
        cls.seiten = alle_sync_seiten()

    def test_jedes_meldungsfeld_aus_sync_js_wird_gezeichnet(self):
        """Ein Feld, das eine Aktion nennt, aber keine Karte zeichnet, schickte die Meldung still nach oben (#sync-meldung)."""
        genannt = set(re.findall(r'"#(sync-[a-z-]+-meldung)"', lesen("seiten/sync.js")))
        self.assertGreaterEqual(len(genannt), 5)
        alles = "".join(self.seiten.values())
        for box in sorted(genannt):
            with self.subTest(box=box):
                self.assertIn(f'id="{box}"', alles)

    def test_meldungsfelder_mit_status_rolle(self):
        """Erfolgsmeldungen der Karten (<p class="hinweis">) werden vorgelesen, wenn das Feld role=status hat (Muster-Katalog: Erfolg/Info role=status)."""
        for name, html in self.seiten.items():
            # sync-k-meldung ausgenommen: syncWahl und syncAlle schicken keinen Erfolgstext, das Ergebnis zeigt die neu gezeichnete Konfliktliste
            for tag in re.findall(r'<div id="sync-(?!k-)[a-z-]*meldung"[^>]*>', html):
                with self.subTest(fassung=name, feld=tag):
                    self.assertIn('role="status"', tag)

    def test_keine_kennung_doppelt(self):
        for name, html in self.seiten.items():
            with self.subTest(fassung=name):
                ids = re.findall(r'\bid="([^"]+)"', html)
                self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [])

    def test_jedes_feld_beschriftet(self):
        for name, html in self.seiten.items():
            fuer = set(re.findall(r'<label[^>]*\bfor="([^"]+)"', html))
            for tag in re.findall(r"<(?:input|select|textarea)\b[^>]*>", html):
                if re.search(r'type="(?:hidden|file)"', tag):
                    continue
                with self.subTest(fassung=name, feld=tag[:80]):
                    kennung = re.search(r'\bid="([^"]+)"', tag)
                    self.assertTrue("aria-label" in tag or (kennung and kennung.group(1) in fuer), tag)


    def test_sichtbar_nur_synchronisieren(self):
        """Entscheidung des Entwicklers (26.11.2026): sichtbar überall „Synchronisieren“, nie das alte Wort (interne Namen bleiben)."""
        for name, html in self.seiten.items():
            with self.subTest(fassung=name):
                text = re.sub(r"<[^>]+>|abgleich-[0-9a-f]+\.zsich", " ", html)   # der Name der Sync-Datei ist ein echter Dateiname, kein Wort der Oberfläche
                self.assertEqual(re.findall(r"\w*[Aa]bgleich\w*", text), [])


P1_SKRIPTE = ["darstellung.js", "seiten/einstellungen.js", "seiten/einstellungen_arbeitszeit.js", "seiten/einstellungen_aussehen.js",
              "seiten/einstellungen_geraete.js", "seiten/einstellungen_module.js", "seiten/einstellungen_person.js", "seiten/hilfe.js",
              "seiten/sicherung.js", "seiten/sync.js"]


class LabelsMitFeld(unittest.TestCase):
    """Abnahme P1 „Alle Labels mit for“: Jedes for zeigt auf ein Feld, das es wirklich gibt (ein for ins Leere ist schlechter als keins)."""

    def test_for_zeigt_auf_vorhandene_kennung(self):
        alles = lesen("app.js")
        for datei in P1_SKRIPTE:
            for ziel in sorted(set(re.findall(r'<label[^>]*\bfor="([a-z0-9-]+)"', lesen(datei)))):
                with self.subTest(datei=datei, label=ziel):
                    vorhanden = f'id="{ziel}"' in alles or re.search(r'stepper\("' + re.escape(ziel) + '"', alles)
                    basis = re.sub(r"-?(Mo|\d)$", "", ziel)          # Gruppen: tageWahl("r-tage") → r-tage-Mo, `r-pa${i}` → r-pa0, `a-t-${t}` → a-t-Mo
                    erzeugt = any(m in alles for m in (f'tageWahl("{basis}"', f'id="{basis}${{', f'id="{basis}-${{'))
                    self.assertTrue(vorhanden or erzeugt, ziel)


def schreibwege() -> list:
    """Schreibende Routen (Methode, Pfad unter /api) der Seiten Sicherung und Synchronisieren, wie sie im Quelltext stehen (ohne Platzhalter)."""
    js = lesen("seiten/sicherung.js") + lesen("seiten/sync.js")
    wege = re.findall(r'(?:api|syncSenden)\("(PUT|POST|DELETE)", "(/[^"$]+)"', js)
    return sorted(set(wege))


class SchreibwegeGeschuetzt(unittest.TestCase):
    """Abnahme P1 (Sicherheit): Auch nach dem Umbau nehmen alle Schreibwege von Sicherung und Synchronisieren nur JSON von der eigenen Seite an."""

    @classmethod
    def setUpClass(cls):
        """Startet einen eigenen Dienst für alle Tests."""
        cls.dienst = Dienst()

    @classmethod
    def tearDownClass(cls):
        """Beendet den Dienst."""
        cls.dienst.ende()

    def test_wege_gefunden(self):
        wege = schreibwege()
        for erwartet in (("PUT", "/abgleich"), ("POST", "/abgleich/jetzt"), ("POST", "/sicherung/wiederherstellen"), ("POST", "/papierkorb/wiederherstellen"),
                         ("POST", "/papierkorb/loeschen")):
            self.assertIn(erwartet, wege)

    def test_ohne_json_kopf_abgelehnt(self):
        for methode, pfad in schreibwege():
            with self.subTest(weg=f"{methode} {pfad}"):
                s, d = self.dienst.frage(methode, "/api" + pfad, {}, kopf={"Content-Type": "text/plain"})
                self.assertEqual(s, 415)
                self.assertNotIn("Traceback", json.dumps(d))

    def test_fremde_seite_abgelehnt(self):
        for kopf in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "https://boese.example"}):
            for methode, pfad in schreibwege():
                with self.subTest(weg=f"{methode} {pfad}", kopf=kopf):
                    s, _ = self.dienst.frage(methode, "/api" + pfad, {}, kopf={"Content-Type": "application/json", **kopf})
                    self.assertEqual(s, 403)

    def test_abgelehnter_weg_aendert_nichts(self):
        vorher = self.dienst.frage("GET", "/api/abgleich")
        self.dienst.frage("PUT", "/api/abgleich", {"auto": False, "ordner": "C:/fremd"}, kopf={"Content-Type": "application/json", "Origin": "https://boese.example"})
        self.dienst.frage("PUT", "/api/abgleich", {"auto": False, "ordner": "C:/fremd"}, kopf={"Content-Type": "text/plain"})
        self.assertEqual(self.dienst.frage("GET", "/api/abgleich"), vorher)


if __name__ == "__main__":
    unittest.main()
