# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Runde 2.2 A1: acht Bereiche mit Reitern (aufbau.md 1 bis 3, 5, 6), Weiterleitung alter Adressen, Zahl am Symbol, klickbare Kachel (design.md 3.2, F-KZ3)
und die Reihenfolge der Übersicht (Festlegung A7). Die Logik in bausteine/bereiche.js, reiter.js und kennzahl.js wird in Node mit kleinen Platzhaltern
gerechnet."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.…“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402

BAUSTEINE = ("bausteine/bereiche.js", "bausteine/reiter.js", "bausteine/kennzahl.js", "bausteine/zeitnavi.js")
SEITEN_ALLE = ("start", "tag", "woche", "monat", "suche", "horest", "jahr", "urlaub", "krank", "sondertage", "monatsnachweis", "export", "steuer",
               "sicherung", "sync", "einstellungen", "hilfe")
# Platzhalter für Node: Grundlage-Namen, die die Bausteine erst beim Aufruf brauchen. WEG ersetzt navWeg (abgeschaltete Seiten je Fall).
PLATZHALTER = """let KONFIG = {}, WEG = [], ziel = null, gespeichert = {};
const modulAn = n => !(KONFIG.module_aus || []).includes(n);
const hoModus = () => KONFIG.ho_modus || "grenze";
const navWeg = n => WEG.includes(n);
const SEITEN = Object.fromEntries(%s.map(s => [s, 1]));
const HANDY_NAV = ["start", "zeit", "+", "homeoffice", "abwesenheit"];
const SYM = {start: 1, woche: 1, horest: 1, jahr: 1, urlaub: 1, export: 1, sicherung: 1, einstellungen: 1, hilfe: 1};
const document = {body: {dataset: {design: "web"}}};
const history = {replaceState: (a, b, h) => { ziel = h; }};
const location = {hash: ""};
const hashTeile = () => (location.hash.replace(/^#\\/?/, "") || "start").split("/");
const speicher = {l: (k, leer) => gespeichert[k] ?? leer, s: (k, v) => { gespeichert[k] = v; }};
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const md = n => ` data-modul="${n}"`;
const heute = new Date(2026, 10, 20, 12), iso = (j, m, t) => `${j}-${String(m).padStart(2, "0")}-${String(t).padStart(2, "0")}`;
""" % json.dumps(list(SEITEN_ALLE))


def rechnen(ausdruck: str, vorab: str = "", warten: bool = False):
    """Lädt die drei Bausteine mit den Platzhaltern in Node, führt vorab aus und liefert den Wert von ausdruck (JSON); warten: erst nach den
    offenen Promises (zutunLaden übergibt vor der Anfrage alte Merker)."""
    ausgabe = f"console.log(JSON.stringify({ausdruck}));"
    prog = "\n".join([PLATZHALTER, *(webtext.lesen(n) for n in BAUSTEINE), vorab, f"setTimeout(() => {{ {ausgabe} }});" if warten else ausgabe])
    # Programm über stdin: als Argument stößt es an die Längengrenze der Windows-Befehlszeile (WinError 206)
    return json.loads(subprocess.run(["node"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def tabelle(js: str, name: str):
    """JSON-fähiges Literal einer Konstante (eine Zeile oder bis zum ersten „];“ bzw. „};“)."""
    roh = re.search(rf"const {name} = (.*?[\]}}]);", js, re.S).group(1)
    return json.loads(re.sub(r"(\w+):", r'"\1":', roh) if roh.startswith("{") else roh)


class BereicheTabelle(unittest.TestCase):
    """aufbau.md 1: eine Tabelle BEREICHE ordnet jede Seite genau einem Bereich und Reiter zu."""

    @classmethod
    def setUpClass(cls):
        """Liest bausteine/bereiche.js einmal für alle Tests."""
        cls.js = webtext.lesen("bausteine/bereiche.js")

    def test_acht_bereiche_in_daves_reihenfolge(self):
        self.assertEqual(tabelle(self.js, "BEREICHE"), [
            ["start", "Live-Stand", [["start", "Live-Stand"]]],
            ["zeit", "Zeit", [["tag", "Tag"], ["woche", "Woche"], ["monat", "Monat"], ["suche", "Suche"]]],
            ["homeoffice", "Homeoffice", [["horest", "Spielraum"], ["jahr", "Jahr"]]],
            ["abwesenheit", "Abwesenheit", [["urlaub", "Urlaub"], ["krank", "Krank"], ["sondertage", "Sondertage"]]],
            ["auswertung", "Auswertung", [["monatsnachweis", "Monatsnachweis"], ["export", "Export"], ["steuer", "Steuer"]]],
            ["daten", "Daten", [["sicherung", "Sicherung"], ["sync", "Synchronisieren"]]],
            ["einstellungen", "Einstellungen", [["einstellungen", "Einstellungen"]]],
            ["hilfe", "Hilfe", [["hilfe", "Hilfe"]]]])

    def test_jede_seite_in_genau_einem_bereich(self):
        reiter = [s for _b, _n, liste in tabelle(self.js, "BEREICHE") for s, _t in liste]
        self.assertEqual(sorted(reiter), sorted(SEITEN_ALLE))
        self.assertEqual(len(reiter), len(set(reiter)))

    def test_startreiter_kurznamen_und_symbole(self):
        self.assertEqual(tabelle(self.js, "BEREICH_START"), {"zeit": "woche"})
        self.assertEqual(tabelle(self.js, "BEREICH_KURZ"), {"homeoffice": "HO", "abwesenheit": "Abwesend"})
        symbole = tabelle(self.js, "BEREICH_SYM")
        self.assertEqual(list(symbole), [b for b, _n, _r in tabelle(self.js, "BEREICHE")])
        sym = webtext.lesen("darstellung.js").split("const SYM = {", 1)[1].split("\n};", 1)[0]
        for name in symbole.values():
            self.assertIn(f"\n  {name}: '", sym, name)

    def test_einstellungen_symbol_ist_keine_sonne(self):
        """F10: Einstellungen ist ein Zahnrad (geschlossener Umriss mit Zähnen), keine Sonne mit Strahlen wie „Helle Darstellung“."""
        sym = webtext.lesen("darstellung.js").split("const SYM = {", 1)[1].split("\n};", 1)[0]
        zeile = lambda n: re.search(rf"\n  {n}: '([^']*)'", sym).group(1)
        einstellungen = zeile("einstellungen")
        self.assertNotEqual(einstellungen.count("M"), zeile("sonne").count("M"))
        self.assertIn("z", einstellungen.lower(), "Zahnrad braucht einen geschlossenen Umriss")

    def test_alte_adressen(self):
        self.assertEqual(tabelle(self.js, "ALTE_ADRESSEN"), {"planung": "urlaub/planung", "darstellung": "einstellungen/aussehen", "abgleich": "sync",
                                                             "mehr": "start", "admin": "einstellungen/geraete"})

    def test_unterseiten_der_einstellungen(self):
        self.assertEqual(tabelle(self.js, "UNTERSEITEN"), {"einstellungen": [["arbeitszeit", "Arbeitszeit und Regeln"], ["person", "Person und Startwerte"],
                                                                              ["aussehen", "Aussehen"], ["module", "Module und Profile"],
                                                                              ["geraete", "Geräte und Anmeldung"], ["ueber", "Über die App"]]})

    def test_zuletzt_gewaehlter_reiter_nur_in_der_sitzung(self):
        self.assertIn("const REITER_ZULETZT = {};", self.js)
        alles = webtext.lesen(webtext.GESAMT_SKRIPT)
        self.assertNotRegex(alles, r"speicher\.s\([^)]*REITER_ZULETZT")
        self.assertNotIn("ho_reiter", alles)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class BereicheRechnen(unittest.TestCase):
    """bereichVon, reiterSichtbar, bereichWeg, bereichZiel, bereichName und weg() mit Modulen, Modus und Design."""

    def test_bereich_von_jeder_seite(self):
        self.assertEqual(rechnen("['tag', 'monat', 'jahr', 'sondertage', 'steuer', 'sync', 'hilfe', 'gibtsnicht'].map(s => bereichVon(s)[0])"),
                         ["zeit", "zeit", "homeoffice", "abwesenheit", "auswertung", "daten", "hilfe", "start"])

    def test_abgeschalteter_reiter_fehlt(self):
        self.assertEqual(rechnen("reiterSichtbar('abwesenheit').map(r => r[0])", "WEG = ['krank'];"), ["urlaub", "sondertage"])
        self.assertEqual(rechnen("reiterSichtbar('homeoffice').map(r => r[0])", "WEG = ['horest'];"), ["jahr"])

    def test_seite_ohne_funktion_ist_kein_reiter(self):
        self.assertEqual(rechnen("reiterSichtbar('zeit').map(r => r[0])", "delete SEITEN.tag;"), ["woche", "monat", "suche"])

    def test_bereich_ohne_reiter_ist_weg(self):
        self.assertEqual(rechnen("[bereichWeg('daten'), bereichWeg('auswertung'), bereichWeg('start')]", "WEG = ['sicherung', 'sync', 'export'];"),
                         [True, False, False])

    def test_ziel_zuletzt_dann_start_dann_erster(self):
        self.assertEqual(rechnen("[bereichZiel('zeit'), bereichZiel('auswertung'), bereichZiel('daten')]"), ["#/woche/2026/47", "#/monatsnachweis", "#/sicherung"])
        self.assertEqual(rechnen("bereichZiel('zeit')", "REITER_ZULETZT.zeit = 'monat';"), "#/monat/2026/11")
        self.assertEqual(rechnen("bereichZiel('zeit')", "REITER_ZULETZT.zeit = 'tag'; zeitDatum = '2027-01-01';"), "#/tag/2027-01-01")   # gemeinsames Datum geht mit
        self.assertEqual(rechnen("bereichZiel('zeit')", "REITER_ZULETZT.zeit = 'monat'; WEG = ['monat'];"), "#/woche/2026/47")   # zuletzt gewählter ist weg
        self.assertEqual(rechnen("bereichZiel('zeit')", "WEG = ['woche'];"), "#/tag/2026-11-20")
        self.assertEqual(rechnen("bereichZiel('daten')", "WEG = ['sicherung', 'sync'];"), "#/start")

    def test_name_ohne_homeoffice(self):
        self.assertEqual(rechnen("[bereichName('homeoffice'), bereichName('daten')]"), ["Homeoffice", "Daten"])
        self.assertEqual(rechnen("[bereichName('homeoffice'), bereichKurz('homeoffice'), bereichKurz('abwesenheit')]", "KONFIG.ho_modus = 'kein';"),
                         ["Jahr", "", "Abwesend"])

    def test_weg_je_design(self):
        self.assertEqual(rechnen("[weg('urlaub'), weg('einstellungen', 'arbeitszeit'), weg('sync'), weg('start'), weg('woche'), weg('einstellungen', 'gibtsnicht')]"),
                         ["Abwesenheit → Urlaub", "Einstellungen → Arbeitszeit und Regeln", "Daten → Synchronisieren", "Live-Stand", "Zeit → Woche",
                          "Einstellungen"])
        self.assertEqual(rechnen("[weg('urlaub'), weg('export'), weg('einstellungen', 'module')]", "document.body.dataset.design = 'handy';"),
                         ["Abwesenheit → Urlaub", "Menü → Auswertung → Export", "Menü → Einstellungen → Module und Profile"])

    def test_menue_nur_bereiche_ausserhalb_der_leiste(self):
        self.assertEqual(rechnen("menueBereiche()"), ["auswertung", "daten", "einstellungen", "hilfe"])
        self.assertEqual(rechnen("menueBereiche()", "WEG = ['sicherung', 'sync'];"), ["auswertung", "einstellungen", "hilfe"])

    def test_zurueck_nur_ausserhalb_der_leiste(self):
        self.assertEqual(rechnen("['start', 'monat', 'horest', 'krank', 'export', 'sync', 'einstellungen', 'hilfe'].map(zurueckDa)"),
                         [False, False, False, False, True, True, True, True])

    def test_fenstertitel(self):
        self.assertEqual(rechnen("[fensterTitel('urlaub'), fensterTitel('start')]"), ["Urlaub", "Live-Stand"])
        self.assertEqual(rechnen("fensterTitel('jahr')", "WEG = ['horest'];"), "Homeoffice")                # eine Seite allein: Name des Bereichs
        self.assertEqual(rechnen("fensterTitel('einstellungen')", "location.hash = '#/einstellungen/person';"), "Person und Startwerte")

    def test_seitentitel(self):
        # Meldung 26.11.2026: auf den Unterseiten der Einstellungen stand oben überall „Einstellungen“; die Übersicht und Bereiche ohne Unterseite bleiben beim Bereich
        self.assertEqual(rechnen("UNTERSEITEN.einstellungen.map(([u]) => kopfTitel('einstellungen', u))"),
                         ["Arbeitszeit und Regeln", "Person und Startwerte", "Aussehen", "Module und Profile", "Geräte und Anmeldung", "Über die App"])
        self.assertEqual(rechnen("[kopfTitel('einstellungen', undefined), kopfTitel('einstellungen', 'gibtsnicht'), kopfTitel('urlaub', undefined), kopfTitel('monat', '2026')]"),
                         ["Einstellungen", "Einstellungen", "Abwesenheit", "Zeit"])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class AdressenUmstellen(unittest.TestCase):
    """aufbau.md 2: alte Adressen, Aliase der Bereiche und unbekannte Unterseiten, immer per replaceState und in einem Schritt."""

    def umstellen(self, adressen, vorab=""):
        """Setzt jede Adresse als Hash, ruft adresseUmstellen auf und liefert die Liste der neuen Ziele."""
        return rechnen(f"{json.dumps(adressen)}.map(h => {{ location.hash = h; ziel = null; adresseUmstellen(); return ziel; }})", vorab)

    def test_jede_alte_adresse_landet_am_richtigen_ort(self):
        self.assertEqual(self.umstellen(["#/planung", "#/darstellung", "#/abgleich", "#/abgleich/konflikte", "#/mehr", "#/admin"]),
                         ["#/urlaub/planung", "#/einstellungen/aussehen", "#/sync", "#/sync/konflikte", "#/start", "#/einstellungen/geraete"])

    def test_aliase_der_bereiche(self):
        self.assertEqual(self.umstellen(["#/zeit", "#/homeoffice", "#/abwesenheit", "#/auswertung", "#/daten"]),
                         ["#/woche/2026/47", "#/horest", "#/urlaub", "#/monatsnachweis", "#/sicherung"])
        self.assertEqual(self.umstellen(["#/homeoffice"], "WEG = ['horest'];"), ["#/jahr"])

    def test_unbekannte_unterseite_der_einstellungen(self):
        self.assertEqual(self.umstellen(["#/einstellungen/xyz", "#/einstellungen/geraete", "#/einstellungen"]), ["#/einstellungen", None, None])

    def test_gueltige_adressen_bleiben(self):
        self.assertEqual(self.umstellen(["", "#/", "#/start", "#/woche/2026/9", "#/monat/2026/3", "#/sync", "#/hilfe", "#/urlaub/planung", "#/gibtsnicht"]),
                         [None] * 9)

    def test_einstieg_anordnen_bleibt(self):
        """Der Knopf „Kacheln anpassen“ der Übersicht führt mit dritter Stufe zur Karte; die Adresse wird nicht umgestellt."""
        self.assertEqual(self.umstellen(["#/einstellungen/aussehen/anordnen"]), [None])

    def test_keine_kette(self):
        ziele = tabelle(webtext.lesen("bausteine/bereiche.js"), "ALTE_ADRESSEN").values()
        self.assertEqual(self.umstellen(["#/" + z for z in ziele]), [None] * len(ziele))

    def test_keine_adresse_stempelt(self):
        js = webtext.lesen("bausteine/bereiche.js")
        for name in ("function adresseUmstellen(", "function neueAdresse(", "function bereichZiel("):
            teil = webtext.block(js, name)
            for verboten in ("kommenMit(", "schnellGehen(", "/stempel", "kurzbefehl("):
                self.assertNotIn(verboten, teil, (name, verboten))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ZahlAmSymbol(unittest.TestCase):
    """aufbau.md 5: Zahl der sichtbaren Zu-tun-Einträge an „Live-Stand“ in Leiste und Seitenleiste, nur als Zahl, mit Text für den Screenreader."""

    LINKS = """const links = [0, 1].map(() => ({attr: {}, kinder: [], setAttribute(k, v) { this.attr[k] = String(v); }, removeAttribute(k) { delete this.attr[k]; }, hasAttribute(k) { return k in this.attr; }, closest() { return null; },
      querySelector() { return this.kinder[0] || null; }, insertAdjacentHTML(o, h) { this.kinder = [{html: h, remove: () => { this.kinder = []; }}]; }}));
    document.querySelectorAll = () => links;
    const lesen = () => links.map(a => [a.attr["aria-label"] ?? null, a.kinder.map(k => k.html).join("")]);"""

    def zahl(self, aufruf, vorab=""):
        """Führt den Aufruf mit den Links aus und liefert die Zahlen an den Symbolen."""
        return rechnen("lesen()", f"{self.LINKS} {vorab} {aufruf};")

    def test_zahl_und_text(self):
        eintraege = [{"id": "a", "stufe": "rot", "text": "x"}, {"id": "b", "stufe": "gelb", "text": "y"}, {"id": "c", "stufe": "unbekannt"}, None]
        self.assertEqual(self.zahl(f"zutunZahl({{eintraege: {json.dumps(eintraege)}}})"),
                         [["Live-Stand, 2 Hinweise", '<span class="zahl" aria-hidden="true">2</span>']] * 2)
        self.assertEqual(self.zahl("zahlAmSymbol(1)"), [["Live-Stand, 1 Hinweis", '<span class="zahl" aria-hidden="true">1</span>']] * 2)

    def test_alte_merker_verstecken_nichts_mehr(self):
        """Ausblenden filtert seit 16.12.2026 der Dienst (zutun.markieren, wandert mit dem Sync); alte Merker im Browser-Speicher zählen hier nicht mehr."""
        eintraege = [{"id": "a", "stufe": "gelb", "text": "x"}, {"id": "b", "stufe": "gelb", "text": "y"}, {"id": "c", "stufe": "rot", "text": "z"}]
        vorab = 'gespeichert.ho_zutun_aus = JSON.stringify(["a", "c"]); gespeichert.ho_zutun_spaeter = JSON.stringify({b: "2999-01-01T00:00:00Z"});'
        self.assertEqual(self.zahl(f"zutunZahl({{eintraege: {json.dumps(eintraege)}}})", vorab),
                         [["Live-Stand, 3 Hinweise", '<span class="zahl" aria-hidden="true">3</span>']] * 2)

    def test_ausgeblendete_zaehlen_nicht(self):
        """Der Dienst markiert Ausgeblendetes (zutun.markieren); die Zahl und die Karte lassen es weg."""
        eintraege = [{"id": "a", "stufe": "gelb", "text": "x", "ausgeblendet": True}, {"id": "b", "stufe": "rot", "text": "y"}]
        self.assertEqual(self.zahl(f"zutunZahl({{eintraege: {json.dumps(eintraege)}}})"),
                         [["Live-Stand, 1 Hinweis", '<span class="zahl" aria-hidden="true">1</span>']] * 2)

    def uebernehmen(self, vorab, api):
        """Führt zutunMerkerUebernehmen mit dem Platzhalter api aus; Rückgabe {"post": [Körper], "gespeichert": Speicher danach}."""
        prog = "\n".join([PLATZHALTER, *(webtext.lesen(n) for n in BAUSTEINE), "let DEMO = {aktiv: false}; const post = [];", api, vorab,
                          "zutunMerkerUebernehmen().then(() => console.log(JSON.stringify({post, gespeichert})));"])
        return json.loads(subprocess.run(["node"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)

    ALT = ('gespeichert.ho_zutun_aus = JSON.stringify(["a", "c"]);'
           'gespeichert.ho_zutun_spaeter = JSON.stringify({b: "2999-01-01T12:00:00Z", d: "2000-01-01T00:00:00Z"});')

    def test_alte_merker_einmal_uebernehmen(self):
        """Alte Merker gehen einmal an den Dienst (abgelaufene „Später“ nicht, gültige mit ihrem Bis-Datum als JJJJ-MM-TT in Ortszeit, update.md Befund 3),
        danach ist der Browser-Speicher leer."""
        r = self.uebernehmen(self.ALT, 'const api = async (m, p, b) => { post.push([m, p, b]); return {ok: true}; };')
        self.assertEqual(r["post"], [["POST", "/zutun/ausblenden", {"id": "b", "art": "spaeter", "bis": "2999-01-01"}], ["POST", "/zutun/ausblenden", {"id": "a", "art": "aus"}],
                                     ["POST", "/zutun/ausblenden", {"id": "c", "art": "aus"}]])
        self.assertEqual((r["gespeichert"]["ho_zutun_aus"], r["gespeichert"]["ho_zutun_spaeter"]), ("", ""))
        self.assertEqual(self.uebernehmen("", 'const api = async (m, p, b) => { post.push(b); };')["post"], [])     # nichts gemerkt: keine Anfrage

    def test_fehler_oder_demo_behalten_die_merker(self):
        for api in ('const api = async (m, p, b) => { post.push(b); throw new Error("weg"); };',
                    'DEMO = {aktiv: true}; const api = async (m, p, b) => { post.push(b); };'):
            with self.subTest(api=api):
                r = self.uebernehmen(self.ALT, api)
                self.assertEqual(json.loads(r["gespeichert"]["ho_zutun_aus"]), ["a", "c"])
                self.assertIn("b", json.loads(r["gespeichert"]["ho_zutun_spaeter"]))

    def test_kaputter_merker_gilt_als_leer(self):
        r = self.uebernehmen('gespeichert.ho_zutun_aus = "{kaputt"; gespeichert.ho_zutun_spaeter = JSON.stringify("abc");',
                             'const api = async (m, p, b) => { post.push(b); };')
        self.assertEqual(r["post"], [])

    def test_falsche_kennungen_halten_nichts_an(self):
        """Kennungen, die der Dienst ablehnte, gehen nicht mit; die übrigen werden übernommen und der Speicher danach geleert."""
        r = self.uebernehmen('gespeichert.ho_zutun_aus = JSON.stringify(["gut", "Böse", 7, {"a": 1}, "x".repeat(61)]);',
                             'const api = async (m, p, b) => { post.push(b); if (!/^[a-z0-9-]{1,60}$/.test(b.id)) throw new Error("400"); };')
        self.assertEqual(r["post"], [{"id": "gut", "art": "aus"}])
        self.assertEqual(r["gespeichert"]["ho_zutun_aus"], "")

    def test_null_und_modul_aus_ohne_zahl(self):
        eintraege = json.dumps([{"id": "a", "stufe": "rot", "text": "x"}])
        self.assertEqual(self.zahl(f"zahlAmSymbol(3); zutunZahl(null)"), [[None, ""]] * 2)
        self.assertEqual(self.zahl(f"zahlAmSymbol(3); zutunZahl({{eintraege: {eintraege}}})", "KONFIG.module_aus = ['zutun'];"), [[None, ""]] * 2)

    def test_karte_zu_tun_ausgeblendet_ohne_zahl(self):
        """Übersicht anordnen: Ist „Zu tun“ aus, zählt die Zahl nichts (auch keine roten Einträge, die gibt es dann auf der Übersicht nicht); Rückweg: wieder an."""
        eintraege = json.dumps([{"id": "a", "stufe": "rot", "text": "x"}, {"id": "b", "stufe": "gelb", "text": "y"}])
        aus = 'gespeichert.ho_uebersicht = JSON.stringify({folge: [], aus: ["zutun"]});'
        self.assertEqual(self.zahl(f"zahlAmSymbol(3); zutunZahl({{eintraege: {eintraege}}})", aus), [[None, ""]] * 2)
        andere = 'gespeichert.ho_uebersicht = JSON.stringify({folge: [], aus: ["krank"]});'
        self.assertEqual(self.zahl(f"zutunZahl({{eintraege: {eintraege}}})", andere),
                         [["Live-Stand, 2 Hinweise", '<span class="zahl" aria-hidden="true">2</span>']] * 2)
        self.assertEqual(self.zahl("zutunZahlSetzen(4)", aus), [[None, ""]] * 2)
        self.assertEqual(self.zahl("zutunZahlSetzen(4)"), [["Live-Stand, 4 Hinweise", '<span class="zahl" aria-hidden="true">4</span>']] * 2)

    def test_ausgeblendet_fragt_nicht_nach_zutun(self):
        """„Zu tun“ unter „Übersicht anordnen“ aus oder Modul aus: keine Anfrage an /api/zutun, also keine roten Einträge oben, keine Zahl,
        und die Warnungen zur Grenze stehen wieder an den Quoten-Karten (ZUTUN_IDS bleibt leer). Rückweg: Karte an, Anfrage wieder da."""
        fragen = 'var PLATTFORM = "app", gefragt = []; var api = (m, p) => { gefragt.push(p); return Promise.resolve(null); }; zutunLaden();'
        aus = 'gespeichert.ho_uebersicht = JSON.stringify({folge: [], aus: ["zutun"]});'
        self.assertEqual(rechnen("gefragt", aus + fragen), [])
        self.assertEqual(rechnen("gefragt", "KONFIG.module_aus = ['zutun'];" + fragen), [])
        self.assertEqual(rechnen("gefragt", fragen, warten=True), ["/zutun"])

    def test_nur_als_zahl(self):
        self.assertEqual(self.zahl('zahlAmSymbol("<b>5</b>")'), [[None, ""]] * 2)                           # keine Zahl: nichts ausgeben
        self.assertIn("Number(", webtext.block(webtext.lesen("bausteine/bereiche.js"), "function zahlAmSymbol("))

    def test_aufrufe(self):
        start = webtext.lesen("seiten/start.js")
        self.assertIn("zutunZahl(ztSicht)", webtext.block(start, "async function seiteStart("))
        self.assertIn('zutunZahlSetzen(document.querySelectorAll(".zutun li[data-zutun]").length)', webtext.block(start, "function zutunWeg("))
        for name in ("zutunGemerkt", "zutunLaden", "zutunMerkerUebernehmen", "zutunZahl"):
            self.assertNotRegex(start, rf"(function|const) {name}\b", name)                               # liegen im Baustein, die Grundlage ruft sie

    def test_aufrufe_in_der_grundlage(self):
        self.assertIn("zutunZahlLaden()", webtext.block(webtext.lesen("grundlage.js"), "async function beimZurueckkommen("))
        self.assertIn("zutunZahlLaden()", webtext.lesen("anlauf.js"))


class ReiterLeiste(unittest.TestCase):
    """aufbau.md 3: Reiter als WAI-ARIA-Tabs mit manueller Aktivierung, Hülle um den Inhalt, 44 px."""

    @classmethod
    def setUpClass(cls):
        """Liest bausteine/reiter.js einmal für alle Tests."""
        cls.js = webtext.lesen("bausteine/reiter.js")

    def test_ein_reiter_keine_leiste(self):
        zeichnen = webtext.block(self.js, "function reiterZeichnen(")
        self.assertIn("reiter.length < 2", zeichnen)
        self.assertIn("leiste.hidden = true", zeichnen)

    def test_tabs_nach_aria(self):
        for teil in ('role="tab"', 'aria-controls="reiter-inhalt"', '"aria-selected"', "tabIndex", 'setAttribute("aria-label", bereichName(b))',
                     'role="tabpanel" id="reiter-inhalt" aria-labelledby=',
                     "ArrowLeft: i - 1", "ArrowRight: i + 1", "Home: 0", "End: reiter.length - 1", 'e.key === "Enter" || e.key === " "'):
            self.assertIn(teil, self.js, teil)
        self.assertIn('role="tablist"', webtext.lesen("index.html"))

    def test_leiste_nur_bei_neuem_bereich_neu(self):
        zeichnen = webtext.block(self.js, "function reiterZeichnen(")
        self.assertIn("leiste.dataset.kennung !== kennung", zeichnen)                                      # sonst ginge der Fokus beim Neuzeichnen verloren

    def test_html_nur_aus_festen_konstanten(self):
        zeichnen = webtext.block(self.js, "function reiterZeichnen(")
        self.assertNotIn("esc(", zeichnen)
        self.assertIn("reiterSichtbar(b)", zeichnen)

    def test_reiter_44_px(self):
        css = webtext.lesen("bausteine/reiter.css")
        self.assertIn("#reiter button{flex:1 1 auto;min-height:44px;white-space:nowrap", css)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b")                                                  # keine festen Farben (teamplan 5.3)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ReiterRechnen(unittest.TestCase):
    """Tastatur und Hülle in Node mit einer Attrappe der Leiste."""

    LEISTE = """const knoepfe = ["woche", "monat", "tag"].map((s, i) => ({id: "reiter-" + s, dataset: {ziel: "#/" + s}, sel: i === 0,
      getAttribute(k) { return k === "aria-selected" ? String(this.sel) : null; }, focus() { fokus = this.id; }}));
    let fokus = "reiter-woche", verhindert = 0;
    const $ = s => s === "#reiter" ? {hidden: LEISTE_ZU, querySelectorAll: () => knoepfe, querySelector: () => knoepfe.find(k => k.sel)} : null;
    Object.defineProperty(document, "activeElement", {get: () => knoepfe.find(k => k.id === fokus)});
    const taste = key => reiterTaste({key, preventDefault() { verhindert++; }, stopPropagation() {}});"""

    def test_pfeile_pos1_ende_bewegen_nur_den_fokus(self):
        aus = rechnen("folge", f"let LEISTE_ZU = false; {self.LEISTE} const folge = ['ArrowRight', 'ArrowRight', 'ArrowRight', 'ArrowLeft', 'End', 'Home', 'x']"
                               ".map(k => { taste(k); return [fokus, location.hash]; });")
        self.assertEqual(aus, [["reiter-monat", ""], ["reiter-tag", ""], ["reiter-woche", ""], ["reiter-tag", ""], ["reiter-tag", ""], ["reiter-woche", ""],
                               ["reiter-woche", ""]])

    def test_enter_und_leertaste_waehlen(self):
        self.assertEqual(rechnen("[location.hash, REITER_ZULETZT]", f"let LEISTE_ZU = false; {self.LEISTE} fokus = 'reiter-monat'; taste('Enter');"),
                         ["#/monat/2026/11", {"zeit": "monat"}])
        self.assertEqual(rechnen("location.hash", f"let LEISTE_ZU = false; {self.LEISTE} fokus = 'reiter-tag'; taste(' ');"), "#/tag/2026-11-20")
        self.assertEqual(rechnen("location.hash", f"let LEISTE_ZU = false; {self.LEISTE} taste('Enter');"), "")   # gewählter Reiter: nichts

    def test_huelle_nur_mit_leiste(self):
        self.assertEqual(rechnen("reiterHuelle('<p>x</p>')", f"let LEISTE_ZU = false; {self.LEISTE}"),
                         '<div role="tabpanel" id="reiter-inhalt" aria-labelledby="reiter-woche"><p>x</p></div>')
        self.assertEqual(rechnen("reiterHuelle('<p>x</p>')", f"let LEISTE_ZU = true; {self.LEISTE}"), "<p>x</p>")


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class KlickbareKachel(unittest.TestCase):
    """design.md 3.2 F-KZ3: Kachel als div mit Link über die ganze Fläche (ein Hilfe-Knopf läge daneben, nie in einem Link)."""

    def test_markup(self):
        html = rechnen("[kachel('Urlaub', '12 Tage', 'von 30', 'urlaub', 'breit', 'urlaub'), kachel('Gleitzeit', '+1:00', 'heute', 'woche')]")
        muster = (r'^<div class="card kachel klickbar breit" data-modul="urlaub"><span class="kachel-kopf"><a class="kachel-link" href="#/urlaub" '
                  r'aria-describedby="k(\d+)-w k\1-z">Urlaub</a></span><b id="k\1-w">12 Tage</b><small id="k\1-z">von 30</small></div>$')
        self.assertRegex(html[0], muster)
        self.assertRegex(html[1], r'^<div class="card kachel klickbar "><span class="kachel-kopf">')        # ohne Modul kein data-modul
        self.assertNotIn("<button", "".join(html))                                                             # kein Knopf in einem Link
        self.assertNotRegex(webtext.lesen("bausteine/kennzahl.js"), r"\bhilfe\(\w")                         # hilfe() liegt in einer Seite (horest)
        nummern = re.findall(r'id="k(\d+)-w"', "".join(html))
        self.assertEqual(len(set(nummern)), 2)                                                               # IDs je Kachel verschieden

    def test_kopf_fuer_quote_karten(self):
        self.assertEqual(rechnen("kachelKopf('November', 'horest')"), '<span class="kachel-kopf"><a class="kachel-link" href="#/horest">November</a></span>')

    def test_css_flaeche_klickbar(self):
        css = webtext.lesen("seiten/start.css")
        for regel in (".kachel.klickbar{position:relative", '.kachel-link::after{content:"";position:absolute;inset:0;z-index:1',
                      ".kachel.klickbar .hilfe-knopf{position:relative;z-index:2}"):
            self.assertIn(regel, css)
        self.assertNotIn(".dash a.kachel", css)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b")


class UebersichtReihenfolge(unittest.TestCase):
    """aufbau.md 6, Festlegung A7: Heute, Quote (Monat, Jahr), Warnungen, Zu tun, Diese Woche, Gleitzeit, Urlaub, Freizeitkonto, Krank.
    Seit „Übersicht anordnen“ (22.11.2026) stehen die Karten ab der Quote in teile; gezeigt werden sie in der Folge von UEBERSICHT_KACHELN (test_uebersicht_anordnen)."""

    @classmethod
    def setUpClass(cls):
        """Holt seiteStart aus seiten/start.js und daraus den Teil ab der Tabelle der Kacheln."""
        start = webtext.block(webtext.lesen("seiten/start.js"), "async function seiteStart(")
        cls.start, cls.dash = start, start[start.index("const teile = {"):]

    def test_uebersicht_reihenfolge(self):
        teile = ["quotekarte_monat: ", "quotekarte_jahr: ", "zutun: zutunKarte(hinweise, ", "jahreswechsel: ",
                 "tag: heuteKachel(", "woche: wocheKachel(", "gleitzeit: gleitzeitKachel(", "urlaub: urlaubKachel(", 'kachel("Freizeitkonto"', 'kachel("Krank "', 'return `<div class="dash">']
        fest = ["${angebot}", "${heuteOben}", "${zutunOben}", "${uebersichtReihe(teile, stand)}"]
        self.assertIn('return `<div class="dash">${wahl}${angebot}${heuteOben}</div>`', self.start)   # Erster Start: Einrichtung, Demo-Angebot, Heute
        for folge in (teile, fest):
            orte = [self.dash.index(t, self.dash.index('return `<div class="dash">') if folge is fest else 0) for t in folge]
            self.assertEqual(orte, sorted(orte), folge)
        self.assertEqual(webtext.lesen("seiten/start.js").count("quoteKopfHtml("), 1)                                        # eine Quote-Karte je Zeitraum (quoteKarte, Plan 09.12.2026)
        self.assertEqual(webtext.lesen("seiten/start.js").count("[ml.summe.quote, ml.text.quote, quoteFarbe(qa, \"monat\", ml.rot) === \"rot\"]"), 1)   # startQuoteDaten (Auftrag 14.12.2026)
        self.assertEqual(webtext.lesen("seiten/start.js").count("[jl.gesamt.quote, jl.text.quote, quoteFarbe(qa, \"jahr\", jl.rot) === \"rot\", jl.jahr_prognose?.grenze]"), 1)   # Ring rot nur mit roter Ampel (Auftrag 19.12.2026)

    def test_keine_warnkarte_zum_monat(self):
        """Entscheidung des Entwicklers 26.11.2026: Seit es die Quote-Ampel gibt, sagt sie, ob der Monat über der Grenze liegt; die alte Warnkarte „Diesen Monat über …“
        ist weg. Seit Auftrag 29.11.2026 auch die Warnung zur Jahres-Prognose: das sagt die Quote-Ampel des Jahres."""
        for alt in ("Diesen Monat über", "warnung_monat", "warnungen.monat"):
            self.assertNotIn(alt, self.start)
        self.assertNotIn("Jahres-Prognose über", self.start)
        self.assertNotIn("warnung_jahr", self.dash)
        self.assertNotIn("Liegt ein Monat oder die Prognose über der Grenze", webtext.lesen("seiten/hilfe.js"))   # die Hilfe nennt dafür die Ampel

    def test_kachel_ohne_knopf_im_link(self):
        start = webtext.lesen("seiten/start.js")
        self.assertNotIn('<a class="card kachel', start)
        self.assertNotIn("const k = (", start)
        self.assertIn('class="card kachel klickbar quote q-${art}"', start)                                # Spalte je Zeitraum per Klasse (quoteKarte)
        self.assertIn('quoteKarte("monat", [`Quote ${MONATE[m - 1]}`, mitGrenze() ? "horest" : "monat", ', self.dash)   # mit Namen „HO-Quote …“ (Screenreader 05.12.2026)
        self.assertIn("quoteKarte(\"jahr\", [`Quote ${j}`, \"jahr\", ", self.dash)

    def test_ziele_und_namen(self):
        start = webtext.lesen("seiten/start.js")                                                         # Gleitzeit und Urlaub haben eigene Bauer
        for teil in ('kachel("Gleitzeit", ', 'WOCHE_GLEITZEIT, "k-gleitzeit", "gleitzeit", verlauf)', 'kachel("Urlaub", ', '"urlaub", "", "urlaub")', '"krank", "", "krank")'):
            self.assertIn(teil, start, teil)
        self.assertNotRegex(start, r'"klein[ "]')   # .dash>.klein gibt es seit Welle 3 nicht mehr (Reihen in start.css), die Klasse wäre ein toter Rest
        bereiche = webtext.lesen("bausteine/bereiche.js")
        for id_ in ("quotekarte_monat", "quotekarte_jahr"):   # mitGrenze() setzt zwei Orte voraus (grundlage.js), also genügt !einOrt()
            self.assertRegex(bereiche, r'id: "%s", name: "[^"]+", da: \(\) => !einOrt\(\)\}' % id_)
        self.assertNotIn("Gleitzeit-Konto", self.dash)
        self.assertNotIn("Urlaub verfügbar", self.dash)
        self.assertIn('href="#/einstellungen/arbeitszeit"', webtext.block(webtext.lesen("seiten/start.js"), "async function seiteStart("))

    def test_zustaende_der_design_pruefung(self):
        mjs = webtext.lesen("werkzeuge/pruefen/zustaende/start.mjs", os.path.join(webtext.WEB, "..", ".."))
        for name in ('"start/reihenfolge"', '"start/zahl-am-symbol"', '"start/weiterleitungen"', '"start/kachel-fokus"'):
            self.assertIn(name, mjs)
        self.assertIn('ziel: "#/einstellungen/geraete"', mjs)
        self.assertNotIn('ziel: "#/abgleich"', mjs)


class AusschnittGrundlage(unittest.TestCase):
    """Was der Ausschnitt A1 in grundlage.js, darstellung.js, anlauf.js und grundlage.css einsetzt (aufbau.md 3, 5)."""

    @classmethod
    def setUpClass(cls):
        """Liest das gebündelte Gesamtskript der Oberfläche einmal für alle Tests."""
        cls.js = webtext.lesen(webtext.GESAMT_SKRIPT)

    def test_handy_leiste_mit_bereichen(self):
        self.assertIn('const HANDY_NAV = ["start", "zeit", "+", "homeoffice", "abwesenheit"];', self.js)
        for alt in ("const WEB_GRUPPEN", "const TAB_NAMEN", "const UNTER ", "function seiteMehr", "mehr: seiteMehr", 'mehr: "Mehr"'):
            self.assertNotIn(alt, self.js, alt)
        anlauf = webtext.lesen("anlauf.js")
        self.assertIn('$("#seitennav").innerHTML = BEREICHE.map(([b]) => navLink(b)).join("");', anlauf)
        # Seit der Tableiste mit zwei Hälften (21.11.) baut navHaelfte die Einträge mit navLink
        self.assertIn('const navHaelfte = bs => `<div class="nav-haelfte">${bs.map(navLink).join("")}</div>`;', anlauf)
        self.assertIn("navHaelfte(HANDY_NAV.slice(0, NAV_MITTE))", anlauf.split('$("#nav").innerHTML = ', 1)[1].split("\n", 1)[0])

    def test_zeigen_mit_reitern(self):
        zeigen = webtext.block(self.js, "async function zeigen(")
        self.assertTrue(zeigen.split("{", 1)[1].lstrip().startswith("adresseUmstellen();"))
        self.assertLess(zeigen.index("reiterZeichnen(name)"), zeigen.index('$("#titel").textContent = kopfTitel(name, teile[1]);'))
        self.assertIn('document.title = fensterTitel(name) + " · Zeiterfassung";', zeigen)
        self.assertIn('$("#zurueck").classList.toggle("da", zurueckDa(name));', zeigen)
        schreiben = re.findall(r'\$\("#inhalt"\)\.innerHTML = ([^;]*);', zeigen)
        self.assertEqual(len(schreiben), 2)                                                                  # Platzhalter und Fehlerseite
        for s in schreiben:
            self.assertIn("reiterHuelle(", s)
        self.assertIn("inhaltSetzen(baender() + reiterHuelle(html), nurBeiAenderung)", zeigen)              # Seite: Band vor der Hülle
        self.assertIn("aktiv(a, a.dataset.t === b)", zeigen)                                                 # aktiv nach Bereich
        self.assertNotIn("#reiter", zeigen.split("activeElement?.closest(", 1)[1].split(")", 1)[0])          # Fokus auf #titel nur nach Wechsel über die Navigation

    def test_reiter_ohne_aria_pressed(self):
        self.assertIn('const GEWAEHLT = ".seg > button:not([role=tab]), .farben > button, .varianten > button, .auto-knopf";', self.js)

    def test_globale_tasten_nicht_in_der_reiterleiste(self):
        anlauf = webtext.lesen("anlauf.js")
        self.assertIn('if (document.activeElement?.closest("[role=tablist], #tag-daneben")) return;', anlauf)
        self.assertIn('$("#reiter").onclick = reiterKlick;', anlauf)
        self.assertIn('$("#reiter").onkeydown = reiterTaste;', anlauf)

    def test_jahresseiten_und_module(self):
        self.assertIn('const JAHRESSEITEN = ["jahr", "urlaub", "krank", "sondertage", "steuer"];', self.js)
        self.assertIn('monatsnachweis: "monatsnachweis"', self.js.split("const SEITE_MODUL = ")[1].split(";")[0])
        self.assertIn('(n === "sondertage" && !SONDERTAGE_MODULE.some(modulAn))', self.js)

    def test_menue_aus_bereichen(self):
        menue = webtext.block(self.js, "function menueBlatt(")
        self.assertIn("menueBereiche()", menue)
        self.assertIn("bereichName(b)", menue)
        self.assertNotIn('"horest", "krank"', menue)

    def test_zahl_und_kurznamen_im_css(self):
        css = webtext.lesen("grundlage.css")
        self.assertIn(".nav-kurz{display:none}", css)
        self.assertIn("@media (max-width:375px){#nav .nav-lang:has(+ .nav-kurz:not(:empty)){display:none}#nav .nav-kurz{display:inline}}", css)   # nur mit Kurznamen, sonst leere Pille (Runde 2.8)
        self.assertIn(".zahl{", css)


# Verlauf für den Blatt-Test: Einträge mit Adresse und Zustand; back() läuft wie im Browser später (Warteschlange) und feuert popstate,
# bei anderer Adresse danach hashchange (wie anlauf.js). Platzhalter für Blatt und Seite.
BLATT_VERLAUF = """const eintraege = [{href: "#/start", state: {tiefe: 0}}, {href: "#/monat", state: {tiefe: 1}}]; let pos = 1; const schritte = [];
const location = {get href() { return eintraege[pos].href; }};
const history = {get state() { return eintraege[pos].state; }, pushState(s, t, href) { eintraege.splice(pos + 1, Infinity, {href: href || location.href, state: s}); pos++; },
  replaceState(s, t, href) { eintraege[pos] = {href: href || location.href, state: s}; }, back() { schritte.push(-1); }};
function laufen() { while (schritte.length) { const alt = location.href; pos = Math.max(0, pos + schritte.shift()); blattVerlauf();
  if (location.href !== alt) { if (blattZuRueck) { const r = blattZuRueck; blattZuRueck = null; r(); } blattZuOhneFrage(); seiteImVerlauf(); } } }
function gehen(href) { eintraege.splice(pos + 1, Infinity, {href, state: null}); pos++; blattZu(); seiteImVerlauf(); }
class ResizeObserver { observe() {} disconnect() {} }
const knoten = () => ({innerHTML: "", attr: {}, childNodes: [], style: {setProperty() {}, removeProperty() {}}, querySelectorAll: () => [], classList: {on: new Set(), add(k) { this.on.add(k); }, remove(k) { this.on.delete(k); }, contains(k) { return this.on.has(k); }},
  setAttribute(k, v) { this.attr[k] = v; }, getAttribute(k) { return this.attr[k]; }, removeAttribute(k) { delete this.attr[k]; }, querySelector: () => null,
  focus() { document.activeElement = this; }, contains(e) { return e === this; }, replaceChildren() { this.innerHTML = "alt"; }});   // Fokus: nur das Element selbst zählt als darin
const DOM = {"#blatt": knoten(), "#blatt-inh": knoten(), "#frage-ja": knoten(), "#frage-nein": knoten()};
const $ = s => DOM[s], document = {activeElement: null, body: {children: []}, querySelector: () => null}, beschriften = () => {}, esc = t => t, rueckNachBlatt = () => {};
const stand = () => [location.href, DOM["#blatt"].classList.contains("auf")];
"""


def blatt_rechnen(ablauf: str):
    """Lädt bausteine/blatt.js mit dem Platzhalter-Verlauf, führt ablauf aus und liefert dessen Wert (JSON)."""
    prog = "\n".join([BLATT_VERLAUF, webtext.lesen("bausteine/blatt.js"), f"console.log(JSON.stringify((() => {{ {ablauf} }})()));"])
    return json.loads(subprocess.run(["node"], input=prog, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


class ZurueckSchliesstBlatt(unittest.TestCase):
    """Fehlermeldung 22.11.2026: Zurück (Browser, Wischgeste, Android-Taste, Alt+←) bei offenem Blatt (Tag, Menü, Stempeluhr) sprang auf die Seite davor,
    meist die Übersicht. Das Blatt hat jetzt einen eigenen Eintrag im Verlauf: Zurück schließt nur das Blatt, ein Zurück später geht zur Seite davor."""

    def test_zurueck_schliesst_nur_das_blatt(self):
        self.assertEqual(blatt_rechnen('blatt("<h3>Tag</h3>"); history.back(); laufen(); return stand();'), ["#/monat", False])

    def test_nach_knopf_schliessen_ein_zurueck_zur_seite_davor(self):
        """Der Eintrag eines per Knopf geschlossenen Blatts wird übersprungen, kein Druck auf Zurück bleibt ohne Wirkung."""
        self.assertEqual(blatt_rechnen('blatt("<h3>Tag</h3>"); blattZu(); history.back(); laufen(); return stand();'), ["#/start", False])

    def test_wieder_geoeffnet_ohne_neuen_eintrag(self):
        self.assertEqual(blatt_rechnen('blatt("x"); blattZu(); blatt("y"); blattZu(); return eintraege.length;'), 3)

    def test_rueckfrage_ueber_blatt_schliesst_zuerst(self):
        """Zurück über einer Rückfrage schließt nur sie, das Blatt darunter bleibt samt Eingaben; das nächste Zurück schließt das Blatt."""
        self.assertEqual(blatt_rechnen('blatt("<h3>Tag</h3>"); frage("Löschen?", "Löschen"); history.back(); laufen(); const a = stand();'
                                       ' history.back(); laufen(); return [a, stand()];'), [["#/monat", True], ["#/monat", False]])

    def test_nach_seitenwechsel_aus_dem_blatt(self):
        """Menü → Hilfe: Zurück führt zur Seite, auf der das Menü offen war, dann zur Seite davor."""
        self.assertEqual(blatt_rechnen('blatt("<h3>Menü</h3>"); gehen("#/hilfe"); history.back(); laufen(); const a = stand();'
                                       ' history.back(); laufen(); return [a, stand()];'), [["#/monat", False], ["#/start", False]])

    def test_ohne_blatt_wie_bisher(self):
        self.assertEqual(blatt_rechnen("history.back(); laufen(); return stand();"), ["#/start", False])

    def test_tiefe_zaehlt_die_seiten_davor(self):
        """Tiefe = Seiten der App vor diesem Eintrag; der Eintrag eines Blatts hat die Tiefe seiner Seite, ein Schritt zurück die alte."""
        self.assertEqual(blatt_rechnen('verlaufMerken(); gehen("#/hilfe"); const a = verlauf.tiefe; blatt("x"); const b = history.state.tiefe;'
                                       ' history.back(); history.back(); laufen(); return [a, b, verlauf.tiefe, location.href];'), [2, 2, 1, "#/monat"])

    def test_ohne_seite_davor_auch_nach_blatt_tiefe_null(self):
        """Direkt geöffnete Seite: Ein geöffnetes und per Knopf geschlossenes Blatt legt einen Eintrag an, der Zurück-Knopf führt trotzdem
        zur Übersicht (vorher hing das an history.length, das der Eintrag des Blatts erhöht)."""
        self.assertEqual(blatt_rechnen('eintraege.splice(0, Infinity, {href: "#/hilfe", state: {tiefe: 0}}); pos = 0; verlaufMerken();'
                                       ' blatt("x"); blattZu(); return [eintraege.length, verlauf.tiefe];'), [2, 0])

    def test_neue_adresse_behaelt_den_zustand(self):
        """Umstellen der Adresse (replaceState) behält Tiefe und Blatt-Eintrag."""
        for name, datei in (("adresseUmstellen", "bausteine/bereiche.js"), ("zeitBearbeitenOeffnen", "bausteine/zeitnavi.js"),
                            ("seiteEinstellungen", "seiten/einstellungen.js"), ("seiteStart", "seiten/start.js")):
            with self.subTest(name):
                self.assertNotIn("replaceState(null", webtext.lesen(datei))

    def test_anlauf_hoert_auf_popstate(self):
        anlauf = webtext.lesen("anlauf.js")
        self.assertIn('window.addEventListener("popstate", blattVerlauf);', anlauf)
        self.assertIn("blattZuOhneFrage(); seiteImVerlauf();", webtext.lesen("bausteine/blatt.js"))   # ein Seitenwechsel fragt nicht über der neuen Seite
        self.assertIn("else if (verlauf.tiefe > 0) history.back(); else location.hash = ADRESSE_START;", anlauf)
        self.assertNotIn("history.length", anlauf)


class FokusZurueckZumAusloeser(unittest.TestCase):
    """Funde 08.12.2026 Nr. 17: Safari (iPhone, Mac) fokussiert beim Tippen auf einen Knopf nicht. „Urlaub planen“ öffnete das Blatt, nach Esc
    stand der Fokus auf dem vorher fokussierten Element (#inhalt, nach Seitenwechsel #titel) statt auf dem Knopf (WebKit nachgestellt)."""

    KNOPF = ('const knopf = {isConnected: true, closest: () => knopf, focus() { document.activeElement = this; }};'
             ' const vorher = {isConnected: true, focus() { document.activeElement = this; }}; vorher.focus();')

    def test_getippter_knopf_ohne_fokus_bekommt_ihn_zurueck(self):
        self.assertTrue(blatt_rechnen(f'{self.KNOPF} blattKlickMerken({{target: knopf}}); blatt("<h3>Urlaub planen</h3>"); blattZu();'
                                      ' return document.activeElement === knopf;'))

    def test_fokuswechsel_nach_dem_tipp_gilt(self):
        """Ein Fokuswechsel nach dem Tipp (etwa neuAnbieten auf #titel) zählt: der alte Tipp ist vergessen."""
        self.assertTrue(blatt_rechnen(f'{self.KNOPF} blattKlickMerken({{target: knopf}}); vorher.focus(); blattFokusGewechselt();'
                                      ' blatt("<h3>Neu</h3>"); blattZu(); return document.activeElement === vorher;'))

    def test_tipp_daneben_merkt_nichts(self):
        self.assertTrue(blatt_rechnen(f'{self.KNOPF} blattKlickMerken({{target: {{closest: () => null}}}}); blatt("<h3>x</h3>"); blattZu();'
                                      ' return document.activeElement === vorher;'))

    def test_tipp_im_blatt_gilt_nicht_fuers_naechste(self):
        """Ein Tipp im Blatt (etwa „Eintragen“) wird gemerkt; nach dem Schließen öffnet ein Blatt ohne Tipp vom fokussierten Element aus."""
        self.assertTrue(blatt_rechnen(f'{self.KNOPF} blatt("<h3>a</h3>"); blattKlickMerken({{target: knopf}}); blattZu(); vorher.focus();'
                                      ' blatt("<h3>b</h3>"); blattZu(); return document.activeElement === vorher;'))

    def test_anlauf_meldet_tipp_und_fokus(self):
        anlauf = webtext.lesen("anlauf.js")
        self.assertIn('document.addEventListener("click", blattKlickMerken, true);', anlauf)
        self.assertIn('document.addEventListener("focusin", blattFokusGewechselt);', anlauf)


class RueckwegAusDerHilfe(unittest.TestCase):
    """Hilferunde 23.11.2026: Das „?“ neben dem Seitentitel merkt im Eintrag der Seite die Scrollposition; „Zurück zu <Seite>“ und die Zurück-Taste
    führen dorthin zurück, die Tiefe des Eintrags bleibt."""

    def test_zurueck_mit_scrollposition(self):
        self.assertEqual(blatt_rechnen('verlaufMerken(); globalThis.scrollY = 420; const neu = []; globalThis.HashChangeEvent = function (t) { this.type = t; };'
                                       ' globalThis.dispatchEvent = e => { neu.push(e.type); seiteImVerlauf(); };'
                                       ' hilfeOeffnen("#/hilfe/monat_raster", "Monat"); const vorn = [location.href, hilfeRueckName(), verlauf.tiefe];'
                                       ' hilfeZurueck(); laufen(); const y = scrollGemerkt();'
                                       ' return [neu, vorn, location.href, y, history.state.tiefe, scrollGemerkt(), hilfeRueckName()];'),
                         [["hashchange"], ["#/hilfe/monat_raster", "Monat", 2], "#/monat", 420, 1, None, ""])

    def test_ohne_frage_kein_rueckweg(self):
        """Über das Menü geöffnet: kein Knopf „Zurück zu …“, keine gemerkte Position."""
        self.assertEqual(blatt_rechnen('gehen("#/hilfe"); return [hilfeRueckName(), scrollGemerkt()];'), ["", None])

    def test_zeigen_stellt_die_position_wieder_her(self):
        zeigen = webtext.block(webtext.lesen("grundlage.js"), "async function zeigen(")
        self.assertIn("zeigen.y = scrollGemerkt();", zeigen)
        self.assertIn("scrollTo(0, zeigen.y || 0)", zeigen)
        self.assertIn("const y = zeigen.y ?? scrollY; zeigen.y = null;", zeigen)


if __name__ == "__main__":
    unittest.main()
