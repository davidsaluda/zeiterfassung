# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design-Einheitlichkeit, Paket P1 (26.11.2026): Einstellungen, Synchronisieren, Sicherung und Hilfe nutzen die Muster des Katalogs
(einheitlich.md Abschnitt 1): Hinweis direkt nach dem Titel ohne eigenen Abstand, Zwischenüberschrift h3.unter, Hauptknopf prim, Löschen gef,
Formularfehler am Feld mit Fokus, Labels mit for, Leer- und Ladezustand aus den Helfern."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_design import alle_stile  # noqa: E402
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
# Skript-Dateien des Pakets P1
P1_SKRIPTE = ["darstellung.js", "seiten/einstellungen.js", "seiten/einstellungen_arbeitszeit.js", "seiten/einstellungen_aussehen.js",
              "seiten/einstellungen_geraete.js", "seiten/einstellungen_module.js", "seiten/einstellungen_person.js", "seiten/hilfe.js",
              "seiten/sicherung.js", "seiten/sync.js"]


def p1_text() -> str:
    """Alle Skripte des Pakets hintereinander."""
    return "\n".join(lesen(n) for n in P1_SKRIPTE)


def funktion(js: str, name: str) -> str:
    """Rumpf einer (auch asynchronen) Funktion bis zur schließenden Klammer in Spalte 0."""
    for kopf in (f"async function {name}(", f"function {name}("):
        if kopf in js:
            return block(js, kopf)
    raise AssertionError(f"Funktion {name} fehlt")


def knopf(js: str, aktion: str) -> str:
    """Das öffnende Tag des Knopfs, der die Aktion aktion auslöst (kl("aktion" …)); AssertionError, wenn es ihn nicht gibt."""
    m = re.search(r"<button[^<>]*\$\{kl\(\"" + re.escape(aktion) + r"\"[^<>]*>", js)
    if not m:
        raise AssertionError(f"Knopf {aktion} fehlt")
    return m.group(0)


class HinweisUndUeberschrift(unittest.TestCase):
    """Abstände und Zwischenüberschriften kommen aus den gemeinsamen Regeln, nicht aus Inline-Stilen oder Sonderregeln einer Seite."""

    def test_kein_inline_abstand(self):
        self.assertNotIn('data-stil="margin-top:0"', p1_text())

    def test_h3_in_karten_nur_als_unter(self):
        """Blatt-Titel (blatt(`…<h3>`) bleiben h3 ohne Klasse (gewollte Ebene), ebenso die Gruppen der Hilfe-Liste (<summary><h3>);
        jede andere Zwischenüberschrift in einer Karte ist h3.unter."""
        text = p1_text()
        ohne = [m.start() for m in re.finditer(r"<h3(?![^>]*class=\"unter\")[^>]*>", text)]
        fremd = [text[i - 40:i + 40] for i in ohne if "blatt(`" not in text[i - 40:i] and not text[:i].endswith("<summary>")]
        self.assertEqual(fremd, [])

    def test_sicherung_unterabschnitte_als_h3(self):
        self.assertNotIn("<h2 data-stil", lesen("seiten/sicherung.js"))

    def test_eine_regel_fuer_h3_unter(self):
        stile = alle_stile()
        self.assertEqual(len(re.findall(r"(?<![>\w.-])h3\.unter\{", stile)), 1)   # die Grundregel; Zusätze wie .card>h3.unter am Handy zählen nicht
        self.assertNotIn("#module-karte h3", stile)

    def test_ueber_diese_app_ohne_inline_rand(self):
        self.assertNotIn('data-stil="margin:0 16px 8px"', lesen("seiten/hilfe.js"))

    def test_ein_pfeil_fuer_alle_aufklapper(self):
        """Der Pfeil ›  der Aufklapper steht einmal in grundlage.css; die Hilfe-Liste setzt nur den Abstand nach rechts."""
        self.assertNotIn('content:"›"', lesen("seiten/hilfe.css").replace(" ", ""))
        self.assertIn("details.faq", lesen("grundlage.css"))


class KnopfRollen(unittest.TestCase):
    """Höchstens ein prim je Karte für die Hauptaktion, gef an jedem Knopf, der Daten oder Zugänge endgültig entfernt."""

    def test_hauptaktion_prim(self):
        for datei, aktion in [("seiten/einstellungen_geraete.js", "personUmbenennen"), ("seiten/einstellungen_module.js", "profilSpeichern")]:
            with self.subTest(aktion=aktion):
                self.assertIn('class="prim"', knopf(lesen(datei), aktion))

    def test_loeschen_gef(self):
        for datei, aktion in [("seiten/einstellungen_geraete.js", "selbstLoeschen"), ("seiten/einstellungen_geraete.js", "geraetEntfernen"),
                              ("seiten/einstellungen_geraete.js", "adminLoeschen"), ("seiten/einstellungen_geraete.js", "adminPapierkorbLeeren"),
                              ("seiten/einstellungen_module.js", "profilLoeschen"), ("darstellung.js", "syncGeraetEntfernen")]:
            with self.subTest(aktion=aktion):
                self.assertIn('class="gef"', knopf(lesen(datei), aktion))
        self.assertIn('id="sw-loeschen"', lesen("seiten/einstellungen_person.js"))
        self.assertIn('class="gef" id="sw-loeschen"', lesen("seiten/einstellungen_person.js"))

    def test_pruefen_beide_sekundaer(self):
        """„Daten prüfen“ und „App prüfen“ speichern nichts: beide sekundär, gleich aussehend."""
        js = lesen("seiten/sicherung.js")
        for aktion in ("datenPruefen", "appPruefen"):
            self.assertNotIn("prim", knopf(js, aktion))


def formfehler_js() -> str:
    """Quelltext von formFehler mit der Prüfung, ob der Kasten zu sehen ist (fehlerKastenDa)."""
    js = lesen("darstellung.js")
    return next(z for z in js.splitlines() if z.startswith("const fehlerKastenDa")) + "\n" + funktion(js, "formFehler")


class Formularfehler(unittest.TestCase):
    """Speichern mit Eingabefeld: der Fehler steht am Feld (formFehler), das Feld bekommt den Fokus."""

    @MIT_NODE
    def test_formfehler_setzt_fokus_aufs_feld(self):
        js = formfehler_js()
        prog = "\n".join([
            "const meldung = t => `<div class=\"fehler\" role=\"alert\">${t}</div>`, zahlVorProzentFest = () => {}, $ = () => null;",
            "let fokus = 0; const document = {activeElement: null};",
            "let gerollt = 0; const feld = {a: {}, setAttribute(k, v) { this.a[k] = v; }, addEventListener() {}, removeAttribute() {}, closest: () => null, focus() { fokus++; }, scrollIntoView() { gerollt++; }};",
            "const box = {id: \"x-fehler\", innerHTML: \"\", closest: () => null, scrollIntoView() {}};",
            js, "formFehler(box, \"Wochenstunden: zwischen 1 und 60\", {feld});",
            "console.log(JSON.stringify({fokus, gerollt, beschrieben: feld.a[\"aria-describedby\"], ungueltig: feld.a[\"aria-invalid\"]}));"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        self.assertEqual(json.loads(lauf.stdout), {"fokus": 1, "gerollt": 1, "beschrieben": "x-fehler", "ungueltig": "true"})   # gerollt: auch wenn das Feld den Fokus schon hatte

    def zuletzt_gerollt(self) -> list:
        """Führt formFehler mit Feld in Node aus und liefert die Reihenfolge, in der Kasten und Feld ins Bild gerollt wurden, und ob das Feld den Fokus hat."""
        js = formfehler_js()
        prog = "\n".join([
            "const meldung = t => t, zahlVorProzentFest = () => {}, $ = () => null, gerollt = [];",
            "const document = {activeElement: null};",
            "const feld = {setAttribute() {}, addEventListener() {}, closest: () => null, focus() { document.activeElement = feld; }, scrollIntoView() { gerollt.push(\"feld\"); }};",
            "const box = {id: \"e-fehler\", innerHTML: \"\", closest: s => s === \"#blatt\" ? null : {}, scrollIntoView() { gerollt.push(\"kasten\"); }};",
            js, "formFehler(box, \"Stunden HO: zu viel\", {feld});",
            "console.log(JSON.stringify({gerollt, fokus: document.activeElement === feld}));"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    @MIT_NODE
    def test_feld_mit_fokus_wird_zuletzt_gerollt(self):
        """Folgepunkte Tag-Spalte (19.12.2026): Bis dahin rollte formFehler in der Spalte am Rechner zuletzt den Kasten; bei Schrift 130 % und 200 %
        lag das Feld mit Fokus dann über dem sichtbaren Teil der Karte (WCAG 2.4.11). Jetzt überall erst der Kasten, dann das Feld (nearest): passen
        beide zusammen ins Bild, bleiben beide sichtbar, sonst das Feld. Den Kasten in der Spalte prüft die Design-Prüfung (tag/daneben-fehler-schrift*)."""
        self.assertEqual(self.zuletzt_gerollt(), {"gerollt": ["kasten", "feld"], "fokus": True})

    def test_keine_sonderregel_fuer_die_spalte(self):
        """Die Ausnahme für die Spalte (SPALTE_MIT_LEISTE) ist weg, kein toter Rest."""
        self.assertNotIn("SPALTE_MIT_LEISTE", lesen("darstellung.js"))

    def test_speichern_mit_feld_nutzt_formfehler(self):
        orte = {"seiten/einstellungen_person.js": ["freizeitSetzen", "gleitzeitSetzen", "startwerteDatum", "startwerteSpeichern"],
                "seiten/einstellungen_module.js": ["profilSpeichern"],
                "seiten/einstellungen_arbeitszeit.js": ["regelnSpeichern", "kindKrankSpeichern", "dienstverhaeltnisSpeichern", "kappungSpeichern", "feiertagAnlegen"],
                "seiten/einstellungen_geraete.js": ["anAnmeldedienst", "adminPapierkorbZurueck"],
                "seiten/sicherung.js": ["handyPasswort"], "seiten/sync.js": ["syncPasswort", "syncKoppelnAnnehmen"]}
        for datei, namen in orte.items():
            js = lesen(datei)
            for name in namen:
                with self.subTest(funktion=name):
                    rumpf = funktion(js, name)
                    self.assertIn("formFehler(", rumpf)
                    self.assertNotIn("innerHTML = meldung(", rumpf)


class SyncMeldungInDerKarte(unittest.TestCase):
    """Nach dem Teilen in Karten: die Erfolgsmeldung steht in der Karte des Themas (nicht oben, außer Sicht), ohne Feld oben."""

    def lauf(self, feld: str) -> dict:
        """Führt syncSenden in Node mit nachgebauten Kästen aus und liefert, wo die Meldung zum Feld landet."""
        quelle = lesen("seiten/sync.js")
        js = funktion(quelle, "syncSenden") + "\n" + quelle[quelle.index("const syncBox ="):].split("\n")[0]
        prog = "\n".join([
            "const kasten = {}; const neu = id => (kasten[id] = {innerHTML: \"\", scrollIntoView() {}});",
            "const $ = s => kasten[s.slice(1)] || null, esc = t => t, meldung = t => t, seitenCacheLeeren = () => {}, api = async () => ({});",
            "let oben = null; async function syncKarte(s, hinweis) { neu(\"sync-meldung\"); neu(\"sync-gh-meldung\"); oben = hinweis || \"\"; }",
            js, f"syncSenden(\"PUT\", \"/abgleich\", {{}}, \"Gespeichert.\", {json.dumps(feld)}).then(() =>",
            "  console.log(JSON.stringify({oben, karte: kasten[\"sync-gh-meldung\"]?.innerHTML || \"\"})));"])
        lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        return json.loads(lauf.stdout)

    @MIT_NODE
    def test_erfolg_in_der_karte(self):
        e = self.lauf("#sync-gh-meldung")
        self.assertEqual(e["oben"], "")
        self.assertIn("Gespeichert.", e["karte"])

    @MIT_NODE
    def test_ohne_feld_oben(self):
        self.assertEqual(self.lauf(None)["oben"], "Gespeichert.")


class Beschriftungen(unittest.TestCase):
    """Jedes Label ist mit seinem Feld verbunden (for), die Wochentage sind eine benannte Gruppe."""

    def test_labels_mit_for(self):
        code = "\n".join(z for z in p1_text().splitlines() if not z.lstrip().startswith("//"))
        ohne = re.findall(r"<label>(?!<input)[^<]{0,60}", code)
        self.assertEqual(ohne, [])

    def test_tage_wahl_als_gruppe(self):
        js = lesen("seiten/einstellungen_arbeitszeit.js")
        for tage in re.findall(r'<div class="tage-wahl"[^>]*>', js):
            self.assertIn('role="group"', tage)
            self.assertIn("aria-labelledby=", tage)

    def test_gruppen_ueberschrift_ohne_for(self):
        """Die Überschrift einer Kästchen- oder Knopfgruppe zeigt auf kein Feld: sonst schaltet ein Klick darauf das erste Kästchen um."""
        js = lesen("seiten/einstellungen_arbeitszeit.js")
        for name in ("r-tage-name", "a-tage-name", "r-modus-name"):
            with self.subTest(name=name):
                self.assertRegex(js, r'<label id="' + name + r'"[ >]')
                self.assertNotRegex(js, r'<label id="' + name + r'"[^>]*\bfor=')

    def test_sync_labels_kurz(self):
        """Die lange Erklärung steht als Hinweis unter dem Feld, nicht im Label (einheitlich.md: darstellung.js:337/339)."""
        js = lesen("darstellung.js")
        for feld in ("sync-ordner", "sync-server"):
            label = re.search(r'<label for="' + feld + r'">([^<]*)</label>', js).group(1)
            self.assertLessEqual(len(label), 40, label)

    def test_mitternacht_nicht_doppelt_erklaert(self):
        """Kurz im Untertitel des Schalters, was „Aus“ heißt; der Hinweis darunter erklärt weiter, ohne es zu wiederholen."""
        js = lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertIn("<small>Aus: Ende spätestens 23:59 am Starttag</small>", js)
        self.assertNotIn('<p class="hinweis"${md("stempel")}>Aus:', js)


class LeerUndLaden(unittest.TestCase):
    """Leer- und Ladezustände kommen aus leerHtml bzw. .lade.klein statt als Freitext im Hinweis."""

    def test_sicherung(self):
        js = lesen("seiten/sicherung.js")
        self.assertIn('<div class="lade klein" role="status"', funktion(js, "seiteSicherung"))
        self.assertIn("leerHtml(PAPIERKORB_LEER)", funktion(js, "papierkorbLaden"))

    def test_geraete(self):
        js = lesen("seiten/einstellungen_geraete.js")
        self.assertIn("leerHtml(GERAETE_LEER", funktion(js, "einstGeraete"))
        self.assertIn("leerHtml(GERAETE_KEINS)", funktion(js, "geraeteKarte"))
        self.assertIn("leerHtml(PERSONEN_KORB_LEER)", funktion(js, "adminKarte"))


# Felder der Karte „Regeln“ und der abgetrennten Karten mit festen Werten: so bleibt prüfbar, dass jedes Speichern nach dem Teilen der Karte dasselbe sendet.
REGEL_FELDER = {"#r-bl": "BY", "#r-ha": True, "#r-sy": False, "#r-mh": True, "#r-ut": "30", "#r-za": "eigen", "#r-zt": "2", "#r-ek": True, "#r-ws": "40", "#r-fa": "4,5",
                "#r-hm": "grenze", "#r-ho": "60", "#r-gt": "12", "#r-ft": "3", "#r-kp": "an", "#r-ks": "30.09.", "#r-kg": "40", "#r-ka": "2027",
                "#r-rz": True, "#r-rb": "06:00", "#r-re": "20:00", "#r-tg": True, "#r-tm": "10:00", "#r-gh": True, "#r-gm": "09:55", "#r-zs": "14", "#r-zg": "20", "#r-zm": "10",
                "#r-sm": False, "#r-pa0": "06:00", "#r-pp0": "00:30", "#r-pa1": "09:00", "#r-pp1": "00:45", "#r-pa2": "", "#r-pp2": "", "#r-ab": "2026-07-01",
                "#kk-dienst": "eigen", "#kk-max": "12", "#dv-wahl": "eigen", "#dv-frist": "30.06.", "#dv-ansparen": True, "#kp-ue": "5:30"}
GESENDET_ERWARTET = {
    "regelnSpeichern": [["PUT", "/konfig", {"modus": "ab_datum", "ab": "2026-07-01", "werte": {
        "bundesland": "BY", "heiligabend_frei": True, "silvester_frei": False, "himmelfahrt_frei": True, "urlaub_tage": 30, "zusatzurlaub_art": "eigen",
        "zusatzurlaub_tage": 2, "elternzeit_kuerzen": True, "wochenstunden": "40", "arbeitstage": "Mo,Di,Mi", "fasching_std": "4,5", "ho_modus": "grenze", "ho_grenze": 60,
        "gleittage_max": 12, "familientage_max": 3, "gleitzeit_kappung": "an", "kappung_stichtag": "09-30", "kappung_grenze_min": 2400, "kappung_ab_jahr": 2027,
        "regelzeit_an": True, "regelzeit": ["06:00", "20:00"], "tagesgrenze_an": True, "tagesgrenze_min": 600, "gehen_hinweis_regelzeit": True, "gehen_hinweis_min": 595, "zutun_sicherung_tage": 14,
        "zutun_saldo_grenze": 20, "zutun_saldo_minus": 10, "stempel_mitternacht": False, "pausen": [["06:00", "00:30"], ["09:00", "00:45"]]}}]],
    "kindKrankSpeichern": [["PUT", "/konfig", {"modus": "ab_datum_folgend", "ab": "2026-01-01", "werte": {"kind_krank_dienst": "eigen", "kind_krank_max": 12}}]],
    "dienstverhaeltnisSpeichern": [["PUT", "/konfig", {"modus": "ab_datum_folgend", "ab": "2026-01-01", "werte": {
        "dienstverhaeltnis": "eigen", "resturlaub_frist": "06-30", "resturlaub_ansparen": True}}]],
    "kappungSpeichern": [["PUT", "/kappung/2026", {"uebernahme": "5:30"}]]}


# U15 (Plan 09.12.2026): Ein Datum in der Vergangenheit holt vor dem Speichern die Vorschau mit genau denselben Werten und fragt immer nach.
GESENDET_ERWARTET["regelnSpeichern"].insert(0, ["POST", "/konfig/vorschau", GESENDET_ERWARTET["regelnSpeichern"][0][2]])


def speichern_gesendet(name: str) -> list:
    """Ruft die Speicher-Funktion name der Unterseite „Arbeitszeit und Regeln“ mit den Feldern REGEL_FELDER auf und liefert, was sie an die App schickt."""
    from test_ui_abwesenheit import node
    darst = lesen("darstellung.js")
    felder = {k: ({"checked": v} if isinstance(v, bool) else {"value": v}) for k, v in REGEL_FELDER.items()}
    vorher = "\n".join([f"heute = new Date(); const FELD = {json.dumps(felder)};", "const $ = s => FELD[s] || null;",
                        "const document = {querySelector: s => s === 'input[name=r-modus]:checked' ? {value: 'ab_datum'} : null,",
                        "  querySelectorAll: s => s === '#r-tage input:checked' ? [{value: 'Mo'}, {value: 'Di'}, {value: 'Mi'}] : []};",
                        "const toast = () => {}, zeigen = () => {}, seitenCacheLeeren = () => {}, formFehler = (b, t) => { throw new Error(t); }, frage = async () => true;",
                        *[z for z in darst.splitlines() if z.startswith("const minuten =")]])
    antwort = {"PUT /konfig": {"werte": {}}, "PUT /kappung/2026": {}, "POST /konfig/vorschau": {"tage": 0, "gleitzeit_min": 0, "gleitzeit": "+00:00"}}
    return node("seiten/einstellungen_arbeitszeit.js", f"{name}().then(() => GESENDET)", api=antwort, vorher=vorher)


@MIT_NODE
class RegelnSpeichernUnveraendert(unittest.TestCase):
    """Riskanter Umbau „Karte Regeln teilen“: Jeder der vier Speicherwege schickt vorher und nachher genau dieselben Werte (kein Datenverlust)."""

    def test_gesendete_werte(self):
        for name, erwartet in GESENDET_ERWARTET.items():
            with self.subTest(speichern=name):
                self.assertEqual(speichern_gesendet(name), erwartet)


class RegelnGeteilt(unittest.TestCase):
    """Die Karte „Regeln“ hatte vier Speicherwege; jetzt hat jede Karte genau einen, als Hauptknopf (prim)."""

    def setUp(self):
        """Liest seiten/einstellungen_arbeitszeit.js."""
        self.js = lesen("seiten/einstellungen_arbeitszeit.js")

    def test_jeder_speicherknopf_ist_prim(self):
        for kennung in ("dv-speichern", "kk-speichern", "kp-speichern"):
            with self.subTest(knopf=kennung):
                self.assertRegex(self.js, r'<button type="button" class="prim" id="' + kennung + '"')
        self.assertIn('<button class="prim" ${kl("regelnSpeichern")}>', self.js)

    def test_eigene_karten(self):
        r = funktion(self.js, "regelnKarte")
        for titel in ("Regeln", "Dienstverhältnis", "Kind krank", "Gültigkeit der Regeln"):
            self.assertIn(f"<h2>{titel}</h2>", r)
        self.assertIn(f"<h2>Übernahme der Gleitzeit ${{jahr}}</h2>", funktion(self.js, "uebernahmeKarte"))

    def test_ein_speichern_je_karte(self):
        """Zwischen zwei Kartenanfängen der Unterseite steht höchstens ein Speicherknopf."""
        r = funktion(self.js, "regelnKarte") + funktion(self.js, "uebernahmeKarte") + funktion(self.js, "kappungTeil")
        knoepfe = ("dv-speichern", "kk-speichern", "kp-speichern", 'kl("regelnSpeichern")')
        for karte in re.split(r'<div class="card"', r):
            self.assertLessEqual(sum(karte.count(k) for k in knoepfe), 1, karte[:80])


# Synchronisieren in Node zeichnen (darstellung.js und seiten/sync.js mit kleinen Stellvertretern für Seite und App)
SYNC_STUBS = """const window = globalThis; window.isSecureContext = true; window.matchMedia = () => ({matches: false, addEventListener() {}, addListener() {}});
window.addEventListener = () => {}; const NodeFilter = {SHOW_TEXT: 4};
const document = {createTreeWalker: () => ({nextNode: () => null}), body: {dataset: {design: "web"}}, querySelector: () => null, querySelectorAll: () => [],
  cookie: "", documentElement: {style: {setProperty() {}}}};
const BOX = {innerHTML: "", querySelectorAll: () => [], querySelector: () => null}; const $ = s => s === "#sync-karte" ? BOX : null;
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const kl = (f, ...a) => `data-klick="${f}"${a.length ? ` data-arg='${JSON.stringify(a)}'` : ""}`;
const modulAn = () => true, weg = () => "Daten → Sicherung", autoLokal = () => true, syncSymbol = () => {};
const mitAblageFehler = s => s, syncEingerichtet = s => !!(s.ziel && s.ziel.eingerichtet), SERVER_ANMELDUNG_FEHLER = {anmeldung: "Anmeldung fehlgeschlagen"};
let KONFLIKTE = 0, PLATTFORM = "", EIGEN = "", DEMO = null;"""
SYNC_GRUND = {"ziel": {"eingerichtet": True, "art": "lokal"}, "passwort": True, "letzter": {"ok": True, "zeit": "2026-11-01T10:00:00", "geraete": 1, "uebernommen": 0},
              "konflikte": [], "geraete_aktiv": 2, "andere_geraete": [{"name": "abgleich-a1.zsich", "kurz": "a1", "erstellt": "2026-11-01T09:00:00"}],
              "github": None, "freigabe": False, "freigabe_adressen": [], "server": "", "ordner": "C:/Sync", "server_anmeldung": {}}
GRUNDLAGE_FUER_SYNC = ("const SYNC_PASSWORT_MIN ", "const SYNC_TAKT ", "const ZURUECK_ABSTAND_MS ", "const SYNC_WARTET_MS ", "const WOLKE_RUHE_MS ", "const syncAutoAn ")   # Konstanten aus grundlage.js, die darstellung.js und seiten/sync.js nutzen
# Fassungen: [Name, Stand der App, PERSON, NETZ]
DIESES_GERAET = {"name": "abgleich-0123456789abcdef.zsich", "kurz": "012345", "eigener_name": "", "fassung": "desktop", "modell": "Windows", "name_max": 40}
SYNC_FASSUNGEN = [["desktop", {"plattform": "desktop", "dieses_geraet": DIESES_GERAET}, "", False], ["android", {"plattform": "android"}, "", False], ["server", {"plattform": "server"}, "", False],
                  ["browser", {"plattform": "browser"}, "", False], ["browser-netz", {"plattform": "browser"}, "", True],
                  ["fern", {"plattform": "desktop", "fern": True}, "", False], ["anmeldedienst", {"plattform": "server"}, "Anna", False],
                  ["desktop-voll", {"plattform": "desktop", "github": {"repo": "konto/sync", "privat": True}, "freigabe": True, "freigabe_adressen": ["192.0.2.5:8793"],
                                    "server_anmeldung": {"angemeldet": True, "geraet": "Rechner"}, "kopplung": {"qr": "", "code": "ABCD-EFGH-JKLM-NPQR", "sekunden": 300},
                                    "konflikte": [{"art": "tag", "schluessel": "2026-11-02", "titel": "Mo 02.11.", "neuer": "dort",
                                                   "hier": {"text": "8:00", "zeit": ""}, "dort": {"text": "7:30", "zeit": ""}}]}, "", False]]
# Eingaben und Aktionen je Fassung vor dem Teilen der Karte (sortiert): Felder, data-klick, data-wechsel. Nach dem Teilen muss jede Fassung genau dieselben haben.
SYNC_BEDIENUNG = {
    "desktop": ["sync-code", "sync-geraet-name", "sync-gh-repo", "sync-gh-token", "sync-ordner", "sync-pw", "sync-pw1", "sync-pw2", "sync-s-benutzer", "sync-s-passwort", "sync-server",
                "sync-video", "syncAuto", "syncFreigabe", "syncGeraetEntfernen", "syncGeraetName", "syncGithub", "syncJetzt", "syncKoppeln", "syncKoppelnAnnehmen", "syncOberflaeche",
                "syncOrdner", "syncPasswort", "syncServer"],
    "android": ["sync-code", "sync-gh-repo", "sync-gh-token", "sync-pw", "sync-s-benutzer", "sync-s-passwort", "sync-server", "sync-video", "syncAuto", "syncFreigabe",
                "syncGeraetEntfernen", "syncGithub", "syncJetzt", "syncKoppeln", "syncKoppelnAnnehmen", "syncScannen", "syncServer"],
    "server": ["sync-gh-repo", "sync-gh-token", "sync-pw", "sync-pw1", "sync-pw2", "syncAuto", "syncGeraetEntfernen", "syncGithub", "syncJetzt", "syncPasswort"],
    "browser": ["sync-datei", "sync-gh-repo", "sync-gh-token", "sync-pw", "syncAuto", "syncDateiWaehlen", "syncEinlesen", "syncGeraetEntfernen", "syncGithub", "syncJetzt"],
    "browser-netz": ["sync-datei", "sync-pw", "syncAuto", "syncDateiWaehlen", "syncEinlesen", "syncGeraetEntfernen", "syncJetzt"],   # seit 10.12.2026 ohne GitHub (CSP)
    "fern": ["syncJetzt"],
    "anmeldedienst": ["sync-gh-repo", "sync-gh-token", "sync-pw", "sync-pw1", "sync-pw2", "syncAuto", "syncGeraetEntfernen", "syncGithub", "syncJetzt", "syncPasswort"],
    "desktop-voll": ["sync-code", "sync-ordner", "sync-pw", "sync-pw1", "sync-pw2", "sync-s-benutzer", "sync-s-passwort", "sync-server", "sync-video", "syncAlle",
                     "syncAlle", "syncAuto", "syncFreigabe", "syncGeraetEntfernen", "syncGithubTrennen", "syncJetzt", "syncKoppeln", "syncKoppelnAnnehmen",
                     "syncOberflaeche", "syncOrdner", "syncPasswort", "syncServer", "syncServerAbmelden", "syncWahl", "syncWahl"]}


def grundlage_konstanten() -> list:
    """Die Zeilen der Konstanten aus grundlage.js, die die Seite Synchronisieren braucht (aus der Quelle, nicht gedoppelt)."""
    js = lesen("grundlage.js")
    wartet = js[js.index("function syncWartet("):]
    return [z for z in js.splitlines() if z.startswith(GRUNDLAGE_FUER_SYNC)] + ["let SICHTBAR_SEIT = 0;", wartet[:wartet.index("\n}") + 2]]


def sync_html(stand: dict, person: str = "", netz: bool = False) -> str:
    """HTML der Seite Synchronisieren für den Stand stand (GET /api/abgleich) in Node."""
    s = {**SYNC_GRUND, **stand}
    prog = "\n".join([SYNC_STUBS, *grundlage_konstanten(), f"const PERSON = {json.dumps(person)}, NETZ = {json.dumps(netz)};", lesen("darstellung.js"),
                      lesen("seiten/sync.js"),
                      f"(async () => {{ await syncKarte({json.dumps(s)}); console.log(JSON.stringify(BOX.innerHTML)); }})();"])
    lauf = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def bedienung(html: str) -> list:
    """Kennungen der Felder und Namen der Aktionen (data-klick, data-wechsel) im HTML, sortiert."""
    felder = re.findall(r'<(?:input|select|textarea|video)\b[^>]*\bid="([^"]+)"', html)
    return sorted(felder + re.findall(r'data-(?:klick|wechsel)="([^"]+)"', html))


def karten(html: str) -> list:
    """Die Karten (div.card) der Seite Synchronisieren als HTML-Stücke, je vom Kartenanfang bis zum nächsten."""
    return [k for k in re.split(r'(?=<div class="card)', html) if k.startswith('<div class="card')]


@MIT_NODE
class SynchronisierenUnveraendert(unittest.TestCase):
    """Riskanter Umbau „Synchronisieren in Karten teilen“: In jeder Fassung bleiben alle Felder und Aktionen da (keine Einstellung geht verloren)."""

    def test_felder_und_aktionen_je_fassung(self):
        for name, stand, person, netz in SYNC_FASSUNGEN:
            with self.subTest(fassung=name):
                self.assertEqual(bedienung(sync_html(stand, person, netz)), SYNC_BEDIENUNG[name])


@MIT_NODE
class SynchronisierenInKarten(unittest.TestCase):
    """Statt einer Karte mit rund sechs Themen: je Thema eine Karte mit Titel und höchstens einem Hauptknopf; Meldungen in der Karte des Themas."""

    def test_karten_je_thema(self):
        # U10: eingerichtete Speicherorte (Ordner, Im selben Netz, GitHub) gleich unter der Hauptkarte, die übrigen danach im Aufklapper
        titel = {"desktop-voll": ["Mit anderen Geräten synchronisieren", "Cloud-Ordner", "Im selben Netz", "GitHub als Speicherort", "Konflikte (1)",
                                  "Eigener Server als Speicherort", "Geräte koppeln"],
                 "android": ["Mit anderen Geräten synchronisieren", "Konflikte", "Eigener Server als Speicherort", "Im selben Netz", "GitHub als Speicherort",
                             "Geräte koppeln"],
                 "server": ["Mit anderen Geräten synchronisieren", "Konflikte", "GitHub als Speicherort"],
                 "fern": ["Mit anderen Geräten synchronisieren", "Konflikte"]}
        fassungen = {n: (st, p, ne) for n, st, p, ne in SYNC_FASSUNGEN}
        for name, erwartet in titel.items():
            with self.subTest(fassung=name):
                html = sync_html(*fassungen[name])
                self.assertEqual([re.search(r"<h2>([^<]*)</h2>", k).group(1) for k in karten(html)], erwartet)

    def test_jede_karte_mit_inhalt_und_hoechstens_einem_hauptknopf(self):
        for name, stand, person, netz in SYNC_FASSUNGEN:
            html = sync_html(stand, person, netz)
            for k in karten(html):
                with self.subTest(fassung=name, karte=k[:60]):
                    self.assertRegex(k, r"^<div class=\"card[^>]*><h2>")
                    self.assertGreater(len(re.sub(r"<[^>]+>|\s", "", k.split("</h2>", 1)[1])), 0)
                    self.assertLessEqual(k.count('class="prim"'), 1)
                    self.assertEqual(html.count('id="sync-meldung"'), 1)
                    self.assertLessEqual(html.count('id="sync-pw"'), 1)

    def test_meldung_in_der_karte_des_themas(self):
        """Fehler beim Speichern von Ordner, Server, GitHub oder beim Koppeln stehen in der Karte, in der getippt wurde (die Eingaben bleiben stehen)."""
        js = lesen("seiten/sync.js")
        for name, box in [("syncOrdner", "#sync-ordner-meldung"), ("syncServer", "#sync-srv-meldung"), ("syncGithub", "#sync-gh-meldung"),
                          ("syncKoppelnAnnehmen", "#sync-kp-meldung"), ("syncKoppeln", "#sync-kp-meldung")]:
            with self.subTest(aktion=name):
                self.assertIn(box, funktion(js, name))
        html = sync_html(*[SYNC_FASSUNGEN[-1][i] for i in (1, 2, 3)])
        for box in ("sync-ordner-meldung", "sync-srv-meldung", "sync-kp-meldung"):
            self.assertEqual(html.count(f'id="{box}"'), 1, box)
        self.assertIn('id="sync-gh-meldung"', sync_html({"plattform": "desktop"}))


@MIT_NODE
class SyncFehlerAmFeld(unittest.TestCase):
    """Nachbesserung P1: Speichern von Server-Adresse, GitHub-Repo und Ordner zeigt den Fehler am Feld (Fokus, aria-invalid, aria-describedby)."""

    def test_fokus_im_feld_der_karte(self):
        from test_gegen_einheitlich_p1 import KARTE_STUB, seite_lauf   # erst hier: die Gegentests laden selbst diese Datei
        for aufruf, feld, box in [("syncServer()", "sync-server", "sync-srv-meldung"), ("syncGithub()", "sync-gh-repo", "sync-gh-meldung"),
                                  ("syncOrdner()", "sync-ordner", "sync-ordner-meldung")]:
            with self.subTest(aktion=aufruf):
                e = seite_lauf("seiten/sync.js", aufruf, fehler="Adresse ungültig", nachher=KARTE_STUB + f';$("#{box}");')
                self.assertEqual(e["FOKUS"], feld)
                self.assertEqual(e["felder"]["#" + feld]["a"], {"aria-invalid": "true", "aria-describedby": box})
                self.assertIn('role="alert"', e["felder"]["#" + box]["html"])

    def test_konfliktmeldung_mit_status_rolle(self):
        html = sync_html(*SYNC_FASSUNGEN[-1][1:])
        self.assertRegex(html, r'<div id="sync-k-meldung" role="status">')


ANLEITUNGEN = ["README.md", "WEITERGABE.md", "DESKTOP.md", "mobil/README.md", "mobil/web/README.md", "mobil/web/APP-REPO.md", "mobil/web/datenschutz.html"]


class NurSynchronisieren(unittest.TestCase):
    """Entscheidung des Entwicklers (26.11.2026): sichtbar überall „Synchronisieren“, auch in Meldungen, Knöpfen und Hilfe, nie „Synchronisierung“."""

    def test_sichtbare_texte(self):
        for datei in P1_SKRIPTE + ["grundlage.js"]:
            zeilen = [z for z in lesen(datei).splitlines() if "Synchronisierung" in z and not z.lstrip().startswith("//")]
            if datei == "grundlage.js":
                zeilen = [z for z in zeilen if "toast(" in z]          # nur die Meldung gehört zum Paket, Rest der Datei nicht
            with self.subTest(datei=datei):
                self.assertEqual(zeilen, [])

    @MIT_NODE
    def test_seite_ohne_altes_wort(self):
        for name, stand, person, netz in SYNC_FASSUNGEN + [["erstes-mal", {"plattform": "desktop", "letzter": None}, "", False]]:
            with self.subTest(fassung=name):
                self.assertNotIn("Synchronisierung", sync_html(stand, person, netz))

    def test_erster_start(self):
        zeilen = [z for z in lesen("seiten/start.js").splitlines() if "Synchronisierung" in z and not z.lstrip().startswith("//")]
        self.assertEqual(zeilen, [])

    def test_anleitungen_und_datenschutz(self):
        """Die Anleitungen und die Datenschutz-Seite sind Oberfläche für Fremde (Wiki-Texte im Repo)."""
        wurzel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        for datei in ANLEITUNGEN:
            if not os.path.exists(os.path.join(wurzel, datei)):
                continue                                     # Weitergabe-Kopie: WEITERGABE.md ist dort README.md (weitergabe_bauen), die steht schon in der Liste
            with open(os.path.join(wurzel, datei), encoding="utf-8") as f:
                with self.subTest(datei=datei):
                    self.assertNotIn("Synchronisierung", f.read())


if __name__ == "__main__":
    unittest.main()


class SperreOhneStundenAmFeldArt(unittest.TestCase):
    """Die Sperre „… wird kein Urlaub gebraucht“ (regeln.ABSCHNITT_IM) betrifft die Art: Jeder Satzanfang muss in TAG_FEHLER_FELD (tagblatt.js)
    auf #e-art zeigen, sonst bleibt der Fokus nach der Ablehnung außerhalb des Bildes (voller Design-Lauf 30.11.2026, Querformat)."""

    def test_jeder_satzanfang_trifft_die_art(self):
        sys.path.insert(0, os.path.join(HIER, "..", "app"))
        from kern import regeln
        js = lesen("bausteine/tagblatt.js")
        eintraege = re.findall(r'\["([^"]+)", "([^"]+)"\]', js[js.index("const TAG_FEHLER_FELD"):js.index("\n", js.index("];", js.index("const TAG_FEHLER_FELD")))])
        for satz in regeln.ABSCHNITT_IM.values():
            feld = next((f for anfang, f in eintraege if satz.startswith(anfang)), None)
            self.assertEqual(feld, "#e-art", satz)
