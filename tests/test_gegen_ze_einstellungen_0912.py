# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests „Einstellungen ordnen“ (Plan T10, Punkte U7, U9, U15), unabhängig vom Bauteam geschrieben.
U15: nur lesende Vorschau-Route für Regeländerungen, Zahlen exakt wie beim Speichern (Orakel: Gleitzeit-Konto vor und nach PUT /api/konfig),
Grenzfälle Jahreswechsel, Schaltjahr, Feiertage, Teilzeit/Elternzeit, 0 Minuten, Mitternacht; Schutz der Route (JSON-Kopf, eigene Seite, Grenzen,
Fehler ohne Echo). U7 und U9: Karten „Regeln“ und „Module“ in Node gezeichnet (ganzes Skript-Bündel mit einer DOM-Attrappe).
Annahmen zur Schnittstelle (vom Bauteam nicht vorgegeben) stehen als Konstanten oben: Pfad, Methode und Feldnamen der Antwort."""
import html.parser
import http.client
import json
import os
import re
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from daten import konfig  # noqa: E402
from kern import bericht, woche  # noqa: E402
from tests import vorlage  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402
import server  # noqa: E402

# ---- Annahmen zur Vorschau-Route (wie POST /api/planung/vorschau und /api/krank/vorschau); das Bauteam passt sie hier an, wenn es anders heißt
VORSCHAU_METHODE = "POST"
VORSCHAU = "/api/konfig/vorschau"                          # Körper wie PUT /api/konfig: {"werte": {...}, "modus": ..., "ab": "JJJJ-MM-TT"}
FELD_TAGE = ("tage", "betroffene_tage", "betroffen", "anzahl_tage")            # erster vorhandener Name gilt
FELD_GLEITZEIT = ("gleitzeit_min", "konto_min", "aenderung_min", "gleitzeit_aenderung_min", "delta_min")
# Stichtag des Orakels: Gleitzeit-Konto am Ende von heute (woche.konto(db, heute)); „Ab heute“ ändert damit das Soll von heute mit.
JSON_KOPF = {"Content-Type": "application/json"}
FREMD = ({"Content-Type": "text/plain"}, {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
         {"Content-Type": "application/json", "Origin": "https://boese.example"})
MARKER = "<b>ECHO-7f3a</b>"                                # darf in keiner Fehlerantwort stehen

# Erfundene Tage über Schaltjahr, Feiertage (24.12., 01.01., 15.08.), Jahreswechsel und einen Eintrag über Mitternacht
TAGE = [{"datum": "2024-02-28", "ho": "8:00"}, {"datum": "2024-02-29", "dst": "8:00"}, {"datum": "2024-03-01", "ho": "7:30"},
        {"datum": "2025-03-03", "ho": "8:00"}, {"datum": "2025-08-15", "ho": "8:00"}, {"datum": "2025-09-15", "ho": "4:00"},
        {"datum": "2025-12-22", "ho": "8:00"}, {"datum": "2025-12-24", "dst": "2:00"}, {"datum": "2025-12-30", "ho": "8:00"},
        {"datum": "2026-01-02", "dst": "8:00"}]
MITTERNACHT_TAG = {"datum": "2025-11-14", "art": "", "kommen": "20:00", "gehen": "25:00", "pause": "0:30", "ort": "dst"}
ELTERNZEIT = {"von": "2025-05-01", "bis": "2025-06-30", "art": "elternzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr", "wochenstunden": 0}
TEILZEIT = {"von": "2025-09-01", "bis": "2025-10-31", "art": "teilzeit", "arbeitstage": "Mo,Di,Mi,Do,Fr", "wochenstunden": 20}

# ---- Oberfläche in Node: ganzes Bündel mit einer DOM-Attrappe; $(…) liest Felder aus TEST_FELDER, api und frage zeichnen auf
DOM_ATTRAPPE = r"""
const attrappe = new Proxy(function () {}, {get(t, k) { if (k === Symbol.toPrimitive) return () => "http://x/"; if (k === "then") return undefined; return attrappe; },
  apply() { return attrappe; }, construct() { return attrappe; }, set() { return true; }});
const TEST_FELDER = {};
const feld = () => new Proxy({value: "", checked: false}, {get(t, k) { return k in t ? t[k] : attrappe; }, set(t, k, v) { t[k] = v; return true; }});
globalThis.window = globalThis;
globalThis.document = new Proxy({}, {get(t, k) {
  if (k === "querySelector") return s => TEST_FELDER[s] || feld();
  if (k === "querySelectorAll") return () => [];
  if (k === "createTreeWalker") return () => ({nextNode: () => null});
  return attrappe; }});
globalThis.localStorage = {getItem() { return null; }, setItem() {}, removeItem() {}};
globalThis.matchMedia = () => ({matches: false, addEventListener() {}}); globalThis.addEventListener = () => {};
globalThis.location = {hash: "", search: "", pathname: "/", href: "http://x/"}; globalThis.history = attrappe; globalThis.Image = class {};
globalThis.NodeFilter = {SHOW_TEXT: 4}; globalThis.requestAnimationFrame = () => 0; globalThis.MutationObserver = class { observe() {} }; globalThis.ResizeObserver = class { observe() {} };
"""
VORSCHAU_ANTWORT = {**{f: 212 for f in FELD_TAGE}, **{f: 200 for f in FELD_GLEITZEIT},   # 200 Minuten = 3:20 Stunden
                   "gleitzeit": "+03:20"}   # wie die Route: Änderung im Zeitformat der Person (woche.fmt_saldo)
MODULE_IN_KARTE = ["zutun", "woche", "monat", "stempel", "gleitzeit", "freizeit", "horest", "jahr", "urlaub", "gleittage", "familientage", "angespart",
                   "planung", "krank", "sonderurlaub", "kind_krank", "dienstbefreiung", "monatsnachweis", "export", "ex_pdf", "ex_office", "ex_daten",
                   "ex_kalender", "nachweis", "sicherung", "abgleich", "github", "koppeln", "hilfe"]
DATEIFORMATE = {"ex_pdf", "ex_office", "ex_daten", "ex_kalender"}
AUSWERTUNG = {"monatsnachweis", "export", "nachweis"}       # „nachweis“ ist die Seite Homeoffice-Übersicht, kein Dateiformat
REGEL_GRUPPEN = {"Arbeitszeit": ["r-ws", "r-tage-Mo"], "Homeoffice": ["r-hm", "r-ho"], "Urlaub und Gleittage": ["r-ut", "r-gt", "r-ft"],
                 "Pause und Kappzeit": ["r-pa0"], "Hinweise": ["r-zs", "r-zg", "r-zm"]}
VOREINSTELLUNGEN = ("Einfach", "Üblich", "Alles")


def _feld(antwort: dict, namen: tuple):
    """Wert des ersten vorhandenen Feldes aus namen; AssertionError mit den vorhandenen Schlüsseln, wenn keines da ist."""
    for n in namen:
        if n in antwort:
            return antwort[n]
    raise AssertionError(f"Antwort ohne eines der Felder {namen}: {sorted(antwort)}")


def _node(ausdruck: str, konfig_werte: dict, vorher: str = "") -> object:
    """Lädt das ganze Bündel mit DOM-Attrappe, setzt KONFIG und jahr, ersetzt api, frage, zeigen und toast durch Aufzeichner und gibt
    {"wert": <ausdruck>, "gesendet": [[m, p, b], …], "fragen": [Text, …]} zurück. vorher: weiteres JavaScript vor dem Ausdruck."""
    prog = "\n".join([DOM_ATTRAPPE, webtext.lesen(webtext.GESAMT_SKRIPT),
                      f";KONFIG = {json.dumps(konfig_werte)}; jahr = 2026; const GESENDET = [], FRAGEN = []; let FRAGE_JA = false;",
                      f"const VORSCHAU_ANTWORT = {json.dumps(VORSCHAU_ANTWORT)};",
                      "api = async (m, p, b) => { GESENDET.push([m, p, b ?? null]); return p.includes('vorschau') ? VORSCHAU_ANTWORT : {werte: KONFIG}; };",
                      "frage = async t => { FRAGEN.push(String(t)); return FRAGE_JA; }; zeigen = async () => {}; toast = () => {};",
                      "seitenCacheLeeren = () => {}; navAnpassen = () => {};",
                      vorher,
                      f"(async () => {{ const wert = await ({ausdruck}); console.log(JSON.stringify({{wert, gesendet: GESENDET, fragen: FRAGEN}})); process.exit(0); }})();"])
    return node_json(prog, letzte_zeile=True)


class _Knoten:
    """Ein Element der gezeichneten Karte: Tag, Attribute, Eltern-Index und gesammelter Text."""

    def __init__(self, tag: str, attrs: dict, eltern: int):
        """Legt den Knoten an (Text leer)."""
        self.tag, self.attrs, self.eltern, self.text = tag, attrs, eltern, ""


class _Baum(html.parser.HTMLParser):
    """Zerlegt HTML in eine flache Liste von _Knoten mit Eltern-Index (leere Elemente schließen sofort)."""
    LEER = {"input", "br", "img", "hr", "meta", "link", "source", "wbr"}

    def __init__(self, text: str):
        """Zerlegt text sofort."""
        super().__init__(convert_charrefs=True)
        self.knoten, self.offen = [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        """Neuer Knoten unter dem zuletzt offenen."""
        self.knoten.append(_Knoten(tag, dict(attrs), self.offen[-1] if self.offen else -1))
        if tag not in self.LEER:
            self.offen.append(len(self.knoten) - 1)

    def handle_endtag(self, tag):
        """Schließt bis zum passenden offenen Tag."""
        for i in range(len(self.offen) - 1, -1, -1):
            if self.knoten[self.offen[i]].tag == tag:
                del self.offen[i:]
                return

    def handle_data(self, data):
        """Text gehört jedem offenen Element."""
        for i in self.offen:
            self.knoten[i].text += data

    def vorfahren(self, i: int) -> list:
        """Indizes aller Vorfahren von Knoten i, nächster zuerst."""
        r, j = [], self.knoten[i].eltern
        while j >= 0:
            r.append(j)
            j = self.knoten[j].eltern
        return r

    def mit_id(self, ident: str) -> int:
        """Index des Knotens mit id; AssertionError, wenn er fehlt."""
        for i, k in enumerate(self.knoten):
            if k.attrs.get("id") == ident:
                return i
        raise AssertionError(f"Feld #{ident} fehlt")

    def gruppe(self, name: str) -> int:
        """Index des details-Elements, dessen summary name nennt; AssertionError, wenn es keines oder mehrere gibt."""
        treffer = [k.eltern for k in self.knoten if k.tag == "summary" and name in k.text and k.eltern >= 0 and self.knoten[k.eltern].tag == "details"]
        if len(treffer) != 1:
            raise AssertionError(f"Gruppe „{name}“: {len(treffer)} details mit passender Kopfzeile")
        return treffer[0]

    def kopf(self, details: int) -> str:
        """Text der summary des details-Elements."""
        return next(k.text for k in self.knoten if k.tag == "summary" and k.eltern == details)


def _regeln_karte(versionen_extra: list = ()) -> tuple:
    """Zeichnet die Karte „Regeln“ mit den eingebauten Regeln und Versionen aus versionen_extra ([(werte, modus, ab)]) -> (HTML, KONFIG-Werte)."""
    konfig.zuruecksetzen()
    db = vorlage.frisch()
    try:
        for werte, modus, ab in versionen_extra:
            konfig.aendern(werte, modus, ab)
        kf, kj = konfig.uebersicht(db), bericht.kappung_jahr(db, 2026)
    finally:
        konfig.zuruecksetzen()
    u = {"dienstverhaeltnis": "angestellt", "resturlaub_frist": "03-31", "resturlaub_ansparen": False, "kind_krank_dienst": "gesetzlich", "kind_krank_max": 15}
    return _node(f"regelnKarte({json.dumps(kf)}, {json.dumps(u)}, {json.dumps(kj)})", kf["werte"])["wert"], kf["werte"]


def _module_karte(module_aus: list) -> tuple:
    """Zeichnet die Karte „Module“ mit module_aus -> (HTML, KONFIG-Werte, Namen der Module)."""
    konfig.zuruecksetzen()
    kf = konfig.uebersicht(vorlage.frisch())
    werte = {**kf["werte"], "module_aus": module_aus}
    return _node(f"moduleKarte({json.dumps(kf.get('module') or {})}, false)", werte)["wert"], werte, kf.get("module") or {}


class RegelnKarteU7(unittest.TestCase):
    """U7: Karte „Regeln“ in eingeklappten Gruppen mit Kurzwerten, Feld-IDs bleiben, Liste der Gültigkeiten nur mit Änderungen."""

    @classmethod
    def setUpClass(cls):
        """Zeichnet die Karte einmal mit einer zweiten Version ab 01.03.2025 (nur Wochenstunden 20)."""
        cls.html, cls.werte = _regeln_karte([({"wochenstunden": 20}, "ab_datum", "2025-03-01")])
        cls.baum = _Baum(cls.html)

    def test_alle_bisherigen_feld_ids_bleiben(self):
        """Schutz (heute schon grün): jedes Feld aus REGELN_FEHLER_FELD und die Schalter der Karte behalten ihre id #r-…."""
        quelle = webtext.lesen("seiten/einstellungen_arbeitszeit.js")
        block = quelle[quelle.index("const REGELN_FEHLER_FELD"):quelle.index("];", quelle.index("const REGELN_FEHLER_FELD"))]
        ids = {s.lstrip("#") for s in re.findall(r'"(#r-[\w-]+)"', block)} | {"r-ha", "r-sy", "r-mh", "r-ek", "r-sm", "r-fa", "r-ab", "r-bl"}
        for ident in sorted(ids):
            with self.subTest(ident):
                self.baum.mit_id(ident)

    def test_vier_gruppen_und_hinweise_eingeklappt(self):
        """Gruppen Arbeitszeit, Homeoffice, Urlaub und Gleittage, Pause und Kappzeit, Hinweise als details, ab Werk zu (kein open)."""
        for name in REGEL_GRUPPEN:
            with self.subTest(name):
                self.assertNotIn("open", self.baum.knoten[self.baum.gruppe(name)].attrs)

    def test_felder_in_ihrer_gruppe(self):
        """Jedes Feld liegt in seiner Gruppe; die Zu-tun-Schwellen nur in „Hinweise“."""
        for name, felder in REGEL_GRUPPEN.items():
            g = self.baum.gruppe(name)
            for ident in felder:
                with self.subTest(gruppe=name, feld=ident):
                    self.assertIn(g, self.baum.vorfahren(self.baum.mit_id(ident)))

    def test_kopfzeilen_mit_kurzwerten(self):
        """Kopfzeile nennt den Kurzwert: Wochenstunden, HO-Grenze in %, Urlaubstage."""
        ws = float(self.werte["wochenstunden"])
        self.assertIn(f"{ws:g}".replace(".", ","), self.baum.kopf(self.baum.gruppe("Arbeitszeit")))
        self.assertIn(f"{self.werte['ho_grenze']} %", self.baum.kopf(self.baum.gruppe("Homeoffice")))
        self.assertIn(str(self.werte.get("urlaub_tage", 30)), self.baum.kopf(self.baum.gruppe("Urlaub und Gleittage")))

    def test_gueltigkeit_nennt_nur_geaenderte_werte(self):
        """Die Zeile „Ab 01.03.2025“ nennt 20 Std., aber nicht mehr Bundesland oder Urlaubstage (unverändert gegenüber der Version davor)."""
        zeile = next((k.text for k in self.baum.knoten if k.attrs.get("class") == "zeile" and "Ab 01.03.2025" in k.text), None)
        self.assertIsNotNone(zeile, "Zeile der Version ab 01.03.2025 fehlt")
        self.assertIn("20 Std.", zeile)
        self.assertNotIn("Bayern", zeile)
        self.assertNotIn("30 Urlaubstage", zeile)


class RegelnRueckfrageU15(unittest.TestCase):
    """U15 in der Oberfläche: rückwirkend oder Datum in der Vergangenheit fragt mit den Zahlen der Vorschau; ab heute speichert ohne Frage."""

    def speichern(self, modus: str, ab: str = "", ja: bool = False) -> dict:
        """Ruft regelnSpeichern mit gewähltem Modus und Datum auf -> Aufzeichnung (gesendet, fragen)."""
        konfig.zuruecksetzen()
        werte = konfig.uebersicht(vorlage.frisch())["werte"]
        vorher = (f'TEST_FELDER["input[name=r-modus]:checked"] = {{value: {json.dumps(modus)}}}; TEST_FELDER["#r-ab"] = {{value: {json.dumps(ab)}}};'
                  f" FRAGE_JA = {json.dumps(ja)};")
        return _node("regelnSpeichern()", werte, vorher)

    def konfig_puts(self, r: dict) -> list:
        """Alle PUT /konfig der Aufzeichnung."""
        return [g for g in r["gesendet"] if g[0] == "PUT" and g[1] == "/konfig"]

    def test_rueckwirkend_fragt_mit_zahlen_und_speichert_bei_nein_nicht(self):
        """Rückwirkend: Vorschau vor dem Speichern, Rückfrage nennt 212 Tage und 3:20 Stunden; „nein“ schickt kein PUT /konfig."""
        r = self.speichern("rueckwirkend")
        self.assertTrue(any("vorschau" in g[1] for g in r["gesendet"]), r["gesendet"])
        self.assertEqual(len(r["fragen"]), 1, r["fragen"])
        self.assertIn("212", r["fragen"][0])
        self.assertIn("3:20", r["fragen"][0])
        self.assertEqual(self.konfig_puts(r), [])

    def test_rueckwirkend_mit_ja_speichert(self):
        """Rückwirkend mit „ja“: genau ein PUT /konfig mit modus rueckwirkend nach der Vorschau."""
        r = self.speichern("rueckwirkend", ja=True)
        puts = self.konfig_puts(r)
        self.assertEqual(len(puts), 1, r["gesendet"])
        self.assertEqual(puts[0][2]["modus"], "rueckwirkend")
        vorschau = [i for i, g in enumerate(r["gesendet"]) if "vorschau" in g[1]]
        self.assertTrue(vorschau, r["gesendet"])
        self.assertLess(vorschau[0], r["gesendet"].index(puts[0]))

    def test_datum_in_der_vergangenheit_fragt(self):
        """Ab einem Datum in der Vergangenheit (Jahreswechsel 31.12.2025): Rückfrage, ohne „ja“ kein Speichern."""
        r = self.speichern("ab_datum", "2025-12-31")
        self.assertEqual(len(r["fragen"]), 1, r["gesendet"])
        self.assertEqual(self.konfig_puts(r), [])

    def test_gestern_fragt(self):
        """Ab gestern (Grenze): Rückfrage."""
        r = self.speichern("ab_datum", (date.today() - timedelta(days=1)).isoformat())
        self.assertEqual(len(r["fragen"]), 1, r["gesendet"])

    def test_datum_heute_ohne_rueckfrage(self):
        """Ab einem Datum gleich heute (Grenze): keine Rückfrage, gespeichert wird sofort."""
        r = self.speichern("ab_datum", date.today().isoformat())
        self.assertEqual(r["fragen"], [])
        self.assertEqual(len(self.konfig_puts(r)), 1, r["gesendet"])

    def test_fehlerfeld_klappt_seine_gruppe_auf(self):
        """Meldet der Dienst „Wochenstunden: …“, bekommt das details um #r-ws das Attribut open (REGELN_FEHLER_FELD, formFehler)."""
        konfig.zuruecksetzen()
        werte = konfig.uebersicht(vorlage.frisch())["werte"]
        vorher = ('const OFFEN = []; TEST_FELDER["input[name=r-modus]:checked"] = {value: "ab_heute"};'
                  ' const gruppe = {setAttribute(k) { OFFEN.push(k); }, set open(v) { if (v) OFFEN.push("open"); }};'
                  ' TEST_FELDER["#r-ws"] = new Proxy({value: "99", closest: s => s === "details" ? gruppe : null, setAttribute() {}, addEventListener() {},'
                  ' focus() {}, scrollIntoView() {}}, {get(t, k) { return k in t ? t[k] : attrappe; }});'
                  ' TEST_FELDER["#r-fehler"] = {id: "r-fehler", innerHTML: "", closest: () => null, scrollIntoView() {}, querySelectorAll: () => []};'
                  ' api = async () => { throw new Error("Wochenstunden: zwischen 1 und 60"); };')
        r = _node("regelnSpeichern().then(() => OFFEN)", werte, vorher)
        self.assertIn("open", r["wert"])

    def test_ab_heute_ohne_rueckfrage(self):
        """Ab heute: keine Rückfrage, gespeichert wird sofort."""
        r = self.speichern("ab_heute")
        self.assertEqual(r["fragen"], [])
        self.assertEqual(len(self.konfig_puts(r)), 1, r["gesendet"])

    def test_kuenftiges_datum_ohne_rueckfrage(self):
        """Ab einem künftigen Datum: keine Rückfrage (nichts Vergangenes ändert sich)."""
        r = self.speichern("ab_datum", (date.today() + timedelta(days=30)).isoformat())
        self.assertEqual(r["fragen"], [])
        self.assertEqual(len(self.konfig_puts(r)), 1, r["gesendet"])


class ModuleKarteU9(unittest.TestCase):
    """U9: Module in eingeklappten Gruppen mit Zähler, Gruppe Dateiformate, Voreinstellung Einfach/Üblich/Alles nur über module_aus."""

    @classmethod
    def setUpClass(cls):
        """Zeichnet die Karte mit drei abgeschalteten Abwesenheits-Modulen."""
        cls.html, cls.werte, cls.namen = _module_karte(["planung", "sonderurlaub", "kind_krank"])
        cls.baum = _Baum(cls.html)

    def schalter(self, name: str) -> int:
        """Index des Schalters (data-name) eines Moduls; AssertionError, wenn er fehlt."""
        treffer = [i for i, k in enumerate(self.baum.knoten) if k.tag == "input" and k.attrs.get("data-name") == name]
        self.assertEqual(len(treffer), 1, name)
        return treffer[0]

    def test_jedes_modul_genau_ein_schalter(self):
        """Schutz (heute schon grün): kein Modul geht beim Umbau verloren oder steht doppelt."""
        for n in MODULE_IN_KARTE:
            with self.subTest(n):
                self.schalter(n)

    def test_abwesenheit_eingeklappt_mit_zaehler(self):
        """Gruppe Abwesenheit als details, zu, Kopfzeile „6 von 9 an“."""
        g = self.baum.gruppe("Abwesenheit")
        self.assertNotIn("open", self.baum.knoten[g].attrs)
        self.assertIn("6 von 9 an", self.baum.kopf(g))

    def test_dateiformate_als_eine_gruppe(self):
        """ex_pdf, ex_office, ex_daten und ex_kalender stehen in einer Gruppe „Dateiformate“, die Homeoffice-Übersicht („nachweis“) unter „Auswertung“."""
        for gruppe, module in (("Dateiformate", DATEIFORMATE), ("Auswertung", AUSWERTUNG)):
            g = self.baum.gruppe(gruppe)
            for n in sorted(module):
                with self.subTest(n):
                    self.assertIn(g, self.baum.vorfahren(self.schalter(n)))

    def voreinstellung(self, name: str) -> dict:
        """Löst die Voreinstellung name aus (data-klick oder data-wechsel am Element mit diesem Text oder darin) -> Aufzeichnung."""
        b = self.baum
        start = next((i for i, k in enumerate(b.knoten) if k.text.strip() == name), None)
        self.assertIsNotNone(start, f"Voreinstellung „{name}“ fehlt")
        kandidaten = [start] + [i for i, k in enumerate(b.knoten) if start in b.vorfahren(i)]
        ziel = next((b.knoten[i] for i in kandidaten if "data-klick" in b.knoten[i].attrs or "data-wechsel" in b.knoten[i].attrs), None)
        self.assertIsNotNone(ziel, f"Voreinstellung „{name}“ ohne data-klick/data-wechsel")
        if "data-klick" in ziel.attrs:
            aufruf = f"AKTIONEN[{json.dumps(ziel.attrs['data-klick'])}](...{ziel.attrs.get('data-arg') or '[]'})"
        else:
            el = {"value": ziel.attrs.get("value", ""), "checked": True, "dataset": {k[5:]: v for k, v in ziel.attrs.items() if k.startswith("data-")}}
            aufruf = f"WECHSEL[{json.dumps(ziel.attrs['data-wechsel'])}]({json.dumps(ziel.attrs.get('value', True))}, {json.dumps(el)})"
        return _node(aufruf, self.werte, "FRAGE_JA = true;")

    def gesendete_module(self, name: str) -> list:
        """Löst die Voreinstellung aus, prüft genau ein PUT /konfig mit modus ueberall und nur module_aus -> module_aus."""
        r = self.voreinstellung(name)
        puts = [g for g in r["gesendet"] if g[0] == "PUT" and g[1] == "/konfig"]
        self.assertEqual(len(puts), 1, r["gesendet"])
        self.assertEqual(puts[0][2]["modus"], "ueberall")
        self.assertEqual(set(puts[0][2]["werte"]), {"module_aus"})
        return puts[0][2]["werte"]["module_aus"]

    def test_alles_schaltet_alle_module_ein(self):
        """„Alles“ sendet module_aus leer."""
        self.assertEqual(self.gesendete_module("Alles"), [])

    def test_einfach_blendet_mehr_aus_als_ueblich(self):
        """„Einfach“ blendet bekannte Module aus, mindestens alles, was „Üblich“ ausblendet."""
        einfach, ueblich = set(self.gesendete_module("Einfach")), set(self.gesendete_module("Üblich"))
        self.assertTrue(einfach, "Einfach blendet nichts aus")
        self.assertLessEqual(einfach, set(konfig.MODULE))
        self.assertLessEqual(ueblich, einfach)


class VorschauBasis(unittest.TestCase):
    """Gemeinsamer Aufbau: eigener Dienst mit Wegwerf-Datenbank, Regeln danach wieder eingebaut."""

    def setUp(self):
        """Regeln zurücksetzen (auch nach dem Test) und Dienst starten."""
        konfig.zuruecksetzen()
        self.addCleanup(konfig.zuruecksetzen)
        vorlage.server_starten(self)

    def roh(self, methode, pfad, body=None, kopf=None):
        """Rohe HTTP-Anfrage -> (Status, Inhalt als Text)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(methode, pfad, body=body, headers=kopf if kopf is not None else JSON_KOPF)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()

    def js(self, methode, pfad, daten=None, kopf=None):
        """Anfrage mit JSON-Körper -> (Status, JSON-Antwort oder Text)."""
        s, text = self.roh(methode, pfad, json.dumps(daten).encode() if daten is not None else None, kopf)
        try:
            return s, json.loads(text)
        except ValueError:
            return s, text

    def vorschau(self, body, kopf=None):
        """Vorschau-Anfrage -> (Status, Antwort)."""
        return self.js(VORSCHAU_METHODE, VORSCHAU, body, kopf)

    def stand(self) -> tuple:
        """Was die Vorschau nie ändern darf: gespeicherte Regeln, Antwort von GET /api/konfig, Gleitzeit-Konto heute, Zahl der Tage."""
        return (self.db.meta_lesen("konfig"), self.js("GET", "/api/konfig")[1], woche.konto(self.db, date.today()), len(self.db.tage_alle()))

    def tage_anlegen(self, abschnitte: bool = True) -> None:
        """Legt die erfundenen Tage an (TAGE, ein Tag über Mitternacht, dafür rückwirkend „Stempeluhr über Mitternacht“) und wahlweise
        Elternzeit und Teilzeit als Abschnitte."""
        self.assertEqual(self.js("PUT", "/api/konfig", {"werte": {"stempel_mitternacht": True}, "modus": "rueckwirkend"})[0], 200)
        for t in TAGE + [MITTERNACHT_TAG]:
            self.assertEqual(self.js("PUT", "/api/tag", t)[0], 200, t)
        for a in (ELTERNZEIT, TEILZEIT) if abschnitte else ():
            self.assertEqual(self.js("POST", "/api/abschnitt", a)[0], 200, a)

    def anker(self) -> dict:
        """Eine gültige Vorschau liefert 200 mit beiden Zahlen (sonst wären Schutztests mit 403/415 auf einem fehlenden Pfad wertlos)."""
        s, d = self.vorschau({"werte": {"wochenstunden": 30}, "modus": "rueckwirkend"})
        self.assertEqual(s, 200, d)
        self.assertIsInstance(_feld(d, FELD_TAGE), int)
        self.assertIsInstance(_feld(d, FELD_GLEITZEIT), int)
        return d

    def wie_speichern(self, body: dict) -> dict:
        """Orakel: Vorschau ändert nichts, danach PUT /api/konfig mit demselben Körper; die Änderung des Kontos muss die Zahl der Vorschau sein."""
        vorher = self.stand()
        s, v = self.vorschau(body)
        self.assertEqual(s, 200, v)
        self.assertEqual(self.stand(), vorher, "Vorschau hat etwas geändert")
        s, d = self.js("PUT", "/api/konfig", body)
        self.assertEqual(s, 200, d)
        self.assertEqual(_feld(v, FELD_GLEITZEIT), woche.konto(self.db, date.today()) - vorher[2], body)
        return v


class VorschauRechnungU15(VorschauBasis):
    """U15: Zahlen der Vorschau exakt wie beim Speichern, Grenzfälle über das Orakel, nur lesend."""

    def test_anker(self):
        """Gültige Vorschau: 200, Tage und Änderung als ganze Zahlen."""
        self.tage_anlegen()
        self.anker()

    def test_rueckwirkend_wochenstunden_mit_teilzeit_und_elternzeit(self):
        """Rückwirkend 30 Std.: Abschnitte Teilzeit und Elternzeit behalten ihr Soll, Zahl wie beim Speichern, Tage > 0."""
        self.tage_anlegen()
        v = self.wie_speichern({"werte": {"wochenstunden": 30}, "modus": "rueckwirkend"})
        self.assertNotEqual(_feld(v, FELD_GLEITZEIT), 0)
        self.assertGreater(_feld(v, FELD_TAGE), 0)

    def test_jahreswechsel_ab_31_12(self):
        """Ab 31.12.2025 (Silvester frei) 30 Std.: wie beim Speichern; Tage höchstens Kalendertage bis heute."""
        self.tage_anlegen()
        v = self.wie_speichern({"werte": {"wochenstunden": 30}, "modus": "ab_datum", "ab": "2025-12-31"})
        self.assertLessEqual(_feld(v, FELD_TAGE), (date.today() - date(2025, 12, 31)).days + 1)

    def test_jahreswechsel_ab_01_01(self):
        """Ab 01.01.2026 (Feiertag) andere Arbeitstage: wie beim Speichern."""
        self.tage_anlegen()
        self.wie_speichern({"werte": {"wochenstunden": 32, "arbeitstage": "Mo,Di,Mi,Do"}, "modus": "ab_datum", "ab": "2026-01-01"})

    def test_schaltjahr_ab_29_02(self):
        """Ab 29.02.2024 vier Arbeitstage: wie beim Speichern."""
        self.tage_anlegen()
        self.wie_speichern({"werte": {"wochenstunden": 32, "arbeitstage": "Mo,Di,Mi,Do"}, "modus": "ab_datum", "ab": "2024-02-29"})

    def test_feiertage_bundesland_rueckwirkend(self):
        """Rückwirkend Berlin statt Bayern (15.08., Feiertage anders): wie beim Speichern."""
        self.tage_anlegen()
        self.wie_speichern({"werte": {"bundesland": "BE"}, "modus": "rueckwirkend"})

    def test_heiligabend_arbeitstag_rueckwirkend(self):
        """Rückwirkend 24.12. als Arbeitstag: wie beim Speichern, Änderung nicht 0 (24.12.2025 wird Soll-Tag)."""
        self.tage_anlegen()
        v = self.wie_speichern({"werte": {"heiligabend_frei": False}, "modus": "rueckwirkend"})
        self.assertNotEqual(_feld(v, FELD_GLEITZEIT), 0)

    def test_ab_heute_null(self):
        """Ab heute: Zahl wie beim Speichern (an einem Soll-Tag ändert sich das Soll von heute), höchstens 1 Tag betroffen."""
        self.tage_anlegen()
        v = self.wie_speichern({"werte": {"wochenstunden": 30}, "modus": "ab_heute"})
        self.assertLessEqual(_feld(v, FELD_TAGE), 1)

    def test_kuenftiges_datum_null(self):
        """Ab einem künftigen Datum: 0 Tage, Änderung 0."""
        self.tage_anlegen()
        v = self.wie_speichern({"werte": {"wochenstunden": 30}, "modus": "ab_datum", "ab": (date.today() + timedelta(days=40)).isoformat()})
        self.assertEqual(_feld(v, FELD_GLEITZEIT), 0)
        self.assertEqual(_feld(v, FELD_TAGE), 0)

    def test_gleiche_werte_null_minuten(self):
        """Rückwirkend dieselben Wochenstunden: Änderung 0 Minuten (was dann „betroffene Tage“ heißt, legt das Bauteam fest)."""
        self.tage_anlegen()
        aktuell = self.js("GET", "/api/konfig")[1]["werte"]["wochenstunden"]
        v = self.wie_speichern({"werte": {"wochenstunden": aktuell}, "modus": "rueckwirkend"})
        self.assertEqual(_feld(v, FELD_GLEITZEIT), 0)

    def test_mitternacht_regel_wie_speichern(self):
        """Rückwirkend „Stempeluhr über Mitternacht“ aus, obwohl ein Eintrag über Mitternacht gespeichert ist: Zahl wie beim Speichern."""
        self.tage_anlegen()
        self.wie_speichern({"werte": {"stempel_mitternacht": False}, "modus": "rueckwirkend"})

    def test_rueckwirkend_betrifft_mindestens_so_viele_tage_wie_ab_datum(self):
        """Dieselbe Änderung rückwirkend betrifft mindestens so viele Tage wie ab 31.12.2025."""
        self.tage_anlegen()
        werte = {"wochenstunden": 30}
        alle = _feld(self.vorschau({"werte": werte, "modus": "rueckwirkend"})[1], FELD_TAGE)
        teil = _feld(self.vorschau({"werte": werte, "modus": "ab_datum", "ab": "2025-12-31"})[1], FELD_TAGE)
        self.assertGreaterEqual(alle, teil)
        self.assertGreater(teil, 0)

    def test_ohne_eintraege_keine_aenderung(self):
        """Leere Datenbank: rückwirkend 30 Std. ändert im Konto höchstens das Soll von heute (woche._summe: ohne Eintrag zählt nur heute),
        nie mehr als einen Tag und nie ins Minus (weniger Soll)."""
        v = self.wie_speichern({"werte": {"wochenstunden": 30}, "modus": "rueckwirkend"})
        self.assertIn(_feld(v, FELD_GLEITZEIT), range(0, 8 * 60 + 1))

    def test_fehler_wie_speichern_und_nichts_geaendert(self):
        """Ungültige Regel (Wochenstunden außerhalb der Grenzen): Vorschau 400 mit derselben Meldung wie PUT /api/konfig, gespeichert ist nichts."""
        self.tage_anlegen()
        self.anker()
        body = {"werte": {"wochenstunden": 99, "arbeitstage": "Mo"}, "modus": "rueckwirkend"}
        vorher = self.stand()
        s, d = self.vorschau(body)
        self.assertEqual(self.stand(), vorher)
        self.assertEqual((s, d), self.js("PUT", "/api/konfig", body))
        self.assertEqual(s, 400)


class VorschauSchutzU15(VorschauBasis):
    """Schutz der Vorschau-Route: JSON-Kopf, eigene Seite, Grenzen, Fehler ohne Echo, nichts geändert."""

    def setUp(self):
        """Dienst mit Tagen; Anker zuerst (eine fehlende Route besteht die Ablehnungen sonst von selbst)."""
        super().setUp()
        self.tage_anlegen(abschnitte=False)
        self.anker()

    def test_nur_mit_json_kopf_und_von_der_eigenen_seite(self):
        """text/plain 415, fremde Seite (Sec-Fetch-Site, Origin) 403; Stand unverändert."""
        vorher = self.stand()
        for kopf in FREMD:
            with self.subTest(kopf):
                self.assertIn(self.vorschau({"werte": {"wochenstunden": 30}, "modus": "rueckwirkend"}, kopf)[0], (403, 415))
        self.assertEqual(self.stand(), vorher)

    def test_datum_ausserhalb_der_grenzen(self):
        """ab vor 1970, nach 2200, zu lang oder kein Text: 400, Antwort ohne die Eingabe."""
        for ab in ("1969-12-31", "2201-01-01", "2026-02-30", MARKER * 1000, ["2025-01-01"], {"a": 1}):
            with self.subTest(ab=str(ab)[:30]):
                s, d = self.vorschau({"werte": {"wochenstunden": 30}, "modus": "ab_datum", "ab": ab})
                self.assertEqual(s, 400, d)
                self.assertNotIn("ECHO-7f3a", json.dumps(d, ensure_ascii=False))

    def test_modus_unbekannt_ohne_echo(self):
        """Unbekannter Modus: 400 ohne Echo der Eingabe."""
        s, d = self.vorschau({"werte": {"wochenstunden": 30}, "modus": MARKER})
        self.assertEqual(s, 400, d)
        self.assertNotIn("ECHO-7f3a", json.dumps(d, ensure_ascii=False))

    def test_werte_kein_objekt(self):
        """werte als Liste oder Text: 400 ohne Echo."""
        for werte in ([1, 2], MARKER):
            with self.subTest(werte=str(werte)[:20]):
                s, d = self.vorschau({"werte": werte, "modus": "rueckwirkend"})
                self.assertEqual(s, 400, d)
                self.assertNotIn("ECHO-7f3a", json.dumps(d, ensure_ascii=False))

    def test_unbekannte_regel_ohne_echo(self):
        """Unbekannter Regelname mit Marker: 400 oder still verworfen, nie mit Echo, nie 500."""
        s, d = self.vorschau({"werte": {MARKER: 1}, "modus": "rueckwirkend"})
        self.assertIn(s, (200, 400), d)
        self.assertNotIn("ECHO-7f3a", json.dumps(d, ensure_ascii=False))

    def test_kaputtes_json(self):
        """Kein gültiges JSON: 400, Antwort ohne Interna (kein Traceback)."""
        s, text = self.roh(VORSCHAU_METHODE, VORSCHAU, b'{"werte": ', JSON_KOPF)
        self.assertEqual(s, 400, text)
        self.assertNotIn("Traceback", text)

    def test_zu_grosse_anfrage(self):
        """Körper über MAX_BODY: 413, nichts gelesen."""
        s, _ = self.roh(VORSCHAU_METHODE, VORSCHAU, None, {**JSON_KOPF, "Content-Length": str(server.MAX_BODY + 1)})
        self.assertEqual(s, 413)


if __name__ == "__main__":
    unittest.main()
