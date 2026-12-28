# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Bereich Zeit (Runde 2.3, Team A2): gemeinsames Datum für Tag, Woche und Monat, Blättern, „Heute“, Kalender, Wischen,
Tag als Reiter und am Rechner der Tag rechts daneben (aufbau.md 4, 11). Die reinen Regeln rechnet Node nach."""
import json
import os
import shutil
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen, tagformular  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402

HEUTE = "2026-11-19"
REINE = ("isoZuDatum", "datumZuIso", "kwJahr", "zeitZeitraum", "zeitParameter", "zeitDatumFuer", "zeitBlaetternDatum")
ZEIT_DATEIEN = ("bausteine/zeitnavi.js", "bausteine/tagblatt.js", "seiten/tag.js", "seiten/woche.js", "seiten/monat.js")


def js():
    """Alle Skripte der Web-App in Ladereihenfolge."""
    return lesen("app.js")


def node(ausdruecke: list) -> list:
    """Rechnet Ausdrücke mit den reinen Funktionen aus zeitnavi.js in Node; liefert die Ergebnisse als Liste."""
    text = lesen("bausteine/zeitnavi.js")
    konstanten = [z for z in text.splitlines() if z.startswith("const ZEIT_JAHR")]                # Grenzen und Wörter der Regeln
    quelle = "\n".join(konstanten + [block(text, f"function {n}(") for n in REINE])
    prog = quelle + "\nconsole.log(JSON.stringify([" + ",".join(ausdruecke) + "]));"
    return node_json(prog)


class ZeitGemeinsamesDatum(unittest.TestCase):
    """Prüft das gemeinsame Datum der Zeit-Seiten aus der Adresse, Blättern, Heute und die Rückfrage bei ungesicherten Änderungen."""
    def test_zeit_gemeinsames_datum(self):
        """Namen liegen in zeitnavi.js; die reinen Regeln greifen weder auf DOM, Adresse noch die Uhr zu."""
        navi = lesen("bausteine/zeitnavi.js")
        for name in ("let zeitDatum", "function zeitBlaettern(", "function zeitHeute(", "function zeitKalender(", "function zeitDaneben(",
                     *(f"function {n}(" for n in REINE)):
            self.assertIn(name, navi)
        for n in REINE:
            teil = block(navi, f"function {n}(")
            for verboten in ("document", "location", "window", "new Date()"):
                self.assertNotIn(verboten, teil, n)

    def test_keine_adresse_stempelt(self):
        """Eine Zeit-Adresse prüft und setzt nur das Datum; sie stempelt nie."""
        navi = lesen("bausteine/zeitnavi.js")
        for n in ("zeitParameter", "zeitDatumFuer", "zeitAnkommen"):
            teil = block(navi, f"function {n}(")
            for verboten in ("kommenMit(", "schnellGehen(", "/stempel"):
                self.assertNotIn(verboten, teil)

    def test_seiten_nehmen_das_datum_aus_der_adresse(self):
        """Tag, Woche und Monat übernehmen das geprüfte Datum als Erstes; Woche und Tag laden die Woche aus kwJahr."""
        alles = js()
        for kopf in ("async function seiteTag()", "async function seiteWoche()", "async function seiteMonat()"):
            teil = block(alles, kopf)
            self.assertIn("zeitAnkommen()", teil.splitlines()[1], kopf)
        for kopf in ("async function seiteTag()", "async function seiteWoche()"):
            self.assertIn("kwJahr(isoZuDatum(", block(alles, kopf))
        self.assertNotIn("window.wocheSel", block(alles, "async function seiteWoche()"))

    def test_blaettern_heute_kalender_in_allen_koepfen(self):
        """Jeder Zeit-Kopf hat ‹ ›, Kalender und „Heute“ über die gemeinsamen Funktionen."""
        alles = js()
        for kopf in ("async function seiteTag()", "async function seiteWoche()", "async function seiteMonat()"):
            teil = block(alles, kopf)
            self.assertIn("${kopfHtml(", teil, kopf)                                                   # ein Kopf-Baustein (25.11.2026) mit der Vorgabe KOPF_ZEIT
            self.assertNotIn("KOPF_SPIELRAUM", teil, kopf)
        grund = lesen("grundlage.js")
        baustein = grund[grund.index("const KOPF_ZEIT ="):grund.index("</div></div>`; };", grund.index("const kopfHtml ="))]
        for teil_soll in ('kl("zeitBlaettern", r)', "a.blaettern(-1)", "a.blaettern(1)", 'kl("zeitKalender", ', 'heute: "zeitHeute"', 'datum: "zeitKalenderDatum"', "${kl(a.heute)}${a.kuerzel ? ` title=\"Zu heute springen (${a.kuerzel})\" aria-keyshortcuts=\"${a.kuerzel}\"` : \"\"}>Heute</button>", 'kuerzel: "T"'):
            self.assertIn(teil_soll, baustein)
        for alt in ("function wocheWechsel(", "function wocheHeute(", "function wocheDatum(", "function wocheKalender("):
            self.assertNotIn(alt, alles)

    def test_heute_scrollt_nur_im_monat(self):
        """„Heute“ setzt das Datum auf heute; zum Tag scrollt nur der Monat (Entscheidung: der Monat öffnet sonst immer oben, auch beim Blättern)."""
        navi = lesen("bausteine/zeitnavi.js")
        heute = block(navi, "async function zeitHeute(")
        self.assertRegex(heute, r'if \(seite === "monat"\) window\.scrollHeute = true;')
        self.assertNotIn("scrollHeute", block(navi, "async function zeitBlaettern("))
        self.assertIn('".tag.heute, .kz.heute"', block(js(), "async function seiteMonat()"))   # auch im Raster

    def test_ungesicherte_aenderung_fragt_vorher(self):
        """Blättern, „Heute“, Kalender und ein anderer Tag fragen zuerst, wenn die Spalte ungesicherte Änderungen hat."""
        navi = lesen("bausteine/zeitnavi.js")
        self.assertIn("await zeitVerwerfenFrage(s.dataset.d)", block(navi, "async function zeitVerwerfenOk("))
        self.assertIn('frage(`Änderungen am ${', block(navi, "function zeitVerwerfenFrage("))
        self.assertIn("ZEIT_VERWERFEN_JA, true, null, ZEIT_VERWERFEN_NEIN)", block(navi, "function zeitVerwerfenFrage("))   # seit 05.12.2026 mit Gegenstand
        for n in ("async function zeitBlaettern(", "async function zeitHeute(", "async function zeitKalenderDatum(", "async function zeitTagWaehlen("):
            self.assertIn("await zeitVerwerfenOk()", block(navi, n), n)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ZeitRegelnRechnen(unittest.TestCase):
    """Die Rechenbeispiele aus aufbau.md 4 und 11, mit heute = 19.11.2026."""

    def test_datum_bleibt_beim_reiterwechsel(self):
        h = json.dumps(HEUTE)
        self.assertEqual(node([
            f'zeitDatumFuer(["woche","2026","9"], "2026-03-01", {h})',      # Tag → Woche → Tag behält 01.03. (Sonntag)
            f'zeitDatumFuer(["monat","2026","3"], "2026-03-15", {h})',      # Tag → Monat → Tag behält 15.03.
            f'zeitDatumFuer(["woche","2026","9"], "2026-11-19", {h})',      # frisch geöffnet: Montag der KW
            f'zeitDatumFuer(["monat","2026","11"], "2026-03-15", {h})',     # heute liegt im Monat
            f'zeitDatumFuer(["monat","2026","2"], "2026-11-19", {h})',      # weder alt noch heute: der Erste
            f'zeitDatumFuer(["tag","2026-03-01"], "2026-11-19", {h})',      # Tag setzt immer D
            f'zeitDatumFuer(["tag","2026-03-01","bearbeiten"], "2026-11-19", {h})',
            f'zeitDatumFuer(["woche"], "2026-03-01", {h})',                 # ohne Parameter bleibt das Datum
            f'zeitDatumFuer(["monat","2026","13"], "2026-03-01", {h})',     # ungültig: heute
            f'zeitDatumFuer(["tag","2026-02-30"], "2026-03-01", {h})',
        ]), ["2026-03-01", "2026-03-15", "2026-02-23", "2026-11-19", "2026-02-01", "2026-03-01", "2026-03-01", "2026-03-01", HEUTE, HEUTE])

    def test_blaettern_ueber_monats_und_jahresgrenzen(self):
        self.assertEqual(node([
            'zeitBlaetternDatum("monat", "2026-01-31", 1)', 'zeitBlaetternDatum("monat", "2028-01-31", 1)',   # gekappt, Schaltjahr
            'zeitBlaetternDatum("tag", "2026-12-31", 1)', 'zeitBlaetternDatum("woche", "2026-12-28", 1)',
            'zeitBlaetternDatum("tag", "2028-03-01", -1)', 'zeitBlaetternDatum("monat", "2027-01-15", -1)',
            'zeitBlaetternDatum("woche", "2027-01-04", -1)', 'zeitBlaetternDatum("monat", "2026-03-31", -1)',
            'zeitBlaetternDatum("tag", "2026-03-29", 1)', 'zeitBlaetternDatum("tag", "2026-10-25", 1)',      # Umstellung Sommer-/Winterzeit
        ]), ["2026-02-28", "2028-02-29", "2027-01-01", "2027-01-04", "2028-02-29", "2026-12-15", "2026-12-28", "2026-02-28",
             "2026-03-30", "2026-10-26"])

    def test_blaettern_stoppt_an_der_jahresgrenze(self):
        """Über 2200 und unter 1970 hinaus blättert nichts weiter (die Adresse wäre ungültig und zeigte heute)."""
        self.assertEqual(node([
            'zeitBlaetternDatum("tag", "2200-12-28", 1)', 'zeitBlaetternDatum("woche", "2200-12-22", 1)',
            'zeitBlaetternDatum("monat", "2200-12-15", 1)', 'zeitBlaetternDatum("monat", "2200-11-30", 1)',
            'zeitBlaetternDatum("tag", "1970-01-01", -1)', 'zeitBlaetternDatum("monat", "1970-01-15", -1)',
        ]), ["2200-12-28", "2200-12-22", "2200-12-15", "2200-12-30", "1970-01-01", "1970-01-15"])

    def test_parameter_pruefen(self):
        h = json.dumps(HEUTE)
        faelle = [["tag", "1969-12-31"], ["tag", "99999-05-01"], ["tag", "2026-02-30"], ["monat", "2026", "13"], ["woche", "2026", "54"],
                  ["woche", "2025", "53"], ["monat", "1969", "12"], ["monat", "2201", "1"], ["woche", "2026", "0"], ["monat", "2026", "x"],
                  ["tag", "2026-11-19", "loeschen"], ["monat", "2026"], ["tag", "2027-02-29"],
                  ["tag", "2200-12-29"], ["tag", "2200-12-31"],
                  ["woche", "2026", "53"], ["tag", "2200-12-28"], ["tag", "1970-01-01"], ["tag", "2028-02-29"], ["monat", "2026", "12"],
                  ["woche", "2020", "53"], ["tag", "2026-11-19", "bearbeiten"]]
        aus = node([f"zeitParameter({json.dumps(t)}, {h}).gueltig" for t in faelle])
        self.assertEqual(aus, [False] * 15 + [True] * 7)   # 29. bis 31.12.2200 liegen in KW 1 von 2201: die Wochenabfrage des Tages kennt dieses Jahr nicht
        self.assertEqual(node([f'zeitParameter(["tag","2026-11-19","bearbeiten"], {h}).bearbeiten', f'zeitParameter(["tag","2026-11-19"], {h}).bearbeiten',
                               f'zeitParameter(["woche","2026","53"], {h})', f'zeitParameter(["monat","2026","13"], {h})']),
                         [True, False, {"gueltig": True, "bearbeiten": False, "von": "2026-12-28", "bis": "2027-01-03"},
                          {"gueltig": False, "bearbeiten": False, "von": "2026-11-01", "bis": "2026-11-30"}])   # ungültig: der Zeitraum von heute

    def test_kalenderwoche_am_jahreswechsel(self):
        self.assertEqual(node(["kwJahr(new Date(2025, 11, 29))", "kwJahr(new Date(2027, 0, 1))", "kwJahr(new Date(2021, 0, 1))",
                               "kwJahr(new Date(2020, 11, 31))", "kwJahr(new Date(2021, 0, 4))", "kwJahr(new Date(2026, 1, 23))",
                               "kwJahr(isoZuDatum(\"2026-03-01\"))", "kwJahr(new Date(2024, 1, 29))"]),
                         [[2026, 1], [2026, 53], [2020, 53], [2020, 53], [2021, 1], [2026, 9], [2026, 9], [2024, 9]])


class KwAnEinerStelle(unittest.TestCase):
    """Prüft, dass die Kalenderwoche an einer Stelle gebildet wird."""
    def test_kw_in_den_zeit_dateien(self):
        """isoKw ist nur noch eine Hülle um kwJahr; in den Zeit-Dateien rechnet nur kwJahr die KW."""
        navi = lesen("bausteine/zeitnavi.js")
        self.assertIn("return kwJahr(d)[1];", block(navi, "function isoKw("))
        for datei in ZEIT_DATEIEN:
            text = lesen(datei)
            if datei == "bausteine/zeitnavi.js":
                text = text.replace(block(text, "function kwJahr("), "")
            self.assertNotIn("+ 4 - n", text, datei)
            self.assertNotIn("864e5 + 1", text, datei)

    def test_kw_an_einer_stelle(self):
        """Außer in kwJahr steht im ganzen Web-Code keine KW-Rechnung mehr."""
        alles = js()
        self.assertEqual(alles.count("+ 4 - n"), 1)


WISCH_FUNKTIONEN = ("wischRolltSelbst", "wischStart", "wischRichtung", "wischEnde")
# Nachbau der Seite für Node: Seite, Blatt, Breite, Zeiger und Ziel je Fall; ein Ziel kennt nur, ob es in WISCH_NICHT liegt und ob es selbst waagrecht rollt.
WISCH_BUEHNE = """
let FALL = {}, geblaettert = [], AUSWAHL = "";
const document = {body: {dataset: {}}}, innerWidth = 400;
const $ = () => ({classList: {contains: () => !!FALL.blatt}});
const getComputedStyle = e => ({overflowX: e.rollt ? "auto" : "visible"});
const getSelection = () => AUSWAHL;
function zeitBlaettern(r) { geblaettert.push(r); }
function ziel(f) {
  const inhalt = {id: "inhalt", scrollWidth: 400, clientWidth: 400, closest: () => null};
  const eltern = f.rollt ? {id: "", rollt: true, scrollWidth: 900, clientWidth: 400, parentElement: inhalt, closest: () => null} : inhalt;
  return {id: "", scrollWidth: 10, clientWidth: 10, parentElement: eltern, closest: () => f.nicht ? {} : null};
}
function fall(f) {
  FALL = f; geblaettert = []; document.body.dataset.seite = f.seite || "woche";
  const z = ziel(f), id = 1, art = f.art || "touch";
  AUSWAHL = f.vorher || "";                                                       // Markierung beim Aufsetzen, danach die beim Abheben
  wischStart({pointerType: art, isPrimary: true, pointerId: id, clientX: f.x0 ?? 200, clientY: 100, timeStamp: 0, target: z});
  if (f.zweiter) wischStart({pointerType: art, isPrimary: false, pointerId: 2, clientX: 250, clientY: 100, timeStamp: 50, target: z});
  AUSWAHL = f.markiert ?? f.vorher ?? "";
  wischEnde({pointerType: art, pointerId: f.andererZeiger ? 3 : id, clientX: (f.x0 ?? 200) + f.dx, clientY: 100 + (f.dy || 0), timeStamp: f.dt ?? 200, target: z});
  return geblaettert;
}
"""


def wischen(faelle: dict) -> dict:
    """Spielt je Fall eine Geste über wischStart und wischEnde aus zeitnavi.js in Node; liefert je Fall die Blätter-Richtungen ([] = nicht geblättert)."""
    text = lesen("bausteine/zeitnavi.js")
    konstanten = [z for z in text.splitlines() if z.startswith(("const ZEIT_SEITEN", "const WISCH_"))]
    quelle = "\n".join(konstanten + ["let wischAnfang = null;", WISCH_BUEHNE] + [block(text, f"function {n}(") for n in WISCH_FUNKTIONEN])
    prog = quelle + f"\nconst F = {json.dumps(faelle)};\nconsole.log(JSON.stringify(Object.fromEntries(Object.entries(F).map(([n, f]) => [n, fall(f)]))));"
    return node_json(prog)


class Wischen(unittest.TestCase):
    """Prüft das Wischen zwischen Zeiträumen und dass Tasten nicht in Reiterleiste und Spalte greifen."""
    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_wischen_faelle(self):
        """Blättert nur bei einer schnellen, waagrechten Geste mit einem Finger auf Tag, Woche oder Monat; nie beim Scrollen, Zoomen, in Feldern,
        Tabellen, waagrecht rollenden Bereichen (Diagramm), am Rand (Zurück-Geste von iOS und Android), bei offenem Blatt oder wenn die Geste Text markiert (eine schon vorher bestehende Markierung sperrt nicht)."""
        soll = {
            "links_vor": ({"dx": -120}, [1]), "rechts_zurueck": ({"dx": 120}, [-1]),
            "tag": ({"seite": "tag", "dx": -120}, [1]), "monat": ({"seite": "monat", "dx": 120}, [-1]),
            "stift": ({"art": "pen", "dx": -120}, [1]),
            "fremde_seite": ({"seite": "start", "dx": -120}, []), "maus": ({"art": "mouse", "dx": -120}, []),
            "zu_kurz": ({"dx": -59}, []), "genau_schwelle": ({"dx": -60}, [1]),
            "senkrecht": ({"dx": -80, "dy": 60}, []), "schraeg_grenze": ({"dx": -80, "dy": 40}, []),
            "zu_langsam": ({"dx": -120, "dt": 600}, []),
            "rand_links": ({"x0": 10, "dx": 120}, []), "rand_rechts": ({"x0": 390, "dx": -120}, []),
            "feld_tabelle_reiter": ({"nicht": True, "dx": -120}, []),
            "rollt_selbst": ({"rollt": True, "dx": -120}, []),
            "zweiter_finger": ({"zweiter": True, "dx": -120}, []),
            "anderer_zeiger": ({"andererZeiger": True, "dx": -120}, []),
            "blatt_offen": ({"blatt": True, "dx": -120}, []),
            "text_markiert": ({"markiert": "8:00", "dx": -120}, []),
            "markierung_vorher": ({"vorher": "8:00", "dx": -120}, [1]),
            "markierung_geaendert": ({"vorher": "8:00", "markiert": "8:00 bis", "dx": -120}, []),
        }
        ist = wischen({n: f for n, (f, _) in soll.items()})
        self.assertEqual(ist, {n: r for n, (_, r) in soll.items()})

    def test_rollende_bereiche_ohne_klassenliste(self):
        """Waagrecht rollende Bereiche (neue Karten wie der Gleitzeit-Verlauf) erkennt das Wischen selbst, Felder und Tabellen über WISCH_NICHT."""
        navi = lesen("bausteine/zeitnavi.js")
        self.assertIn("wischRolltSelbst(e.target)", block(navi, "function wischStart("))
        for teil in ("input", "select", "textarea", "[contenteditable]", ".tbl", "[role=tablist]", "#tag-daneben"):
            self.assertIn(teil, navi.split("const WISCH_NICHT = ", 1)[1].split("\n", 1)[0])

    def test_tasten_nicht_in_reiterleiste_und_spalte(self):
        taste = block(lesen("bausteine/zeitnavi.js"), "function zeitTaste(")
        self.assertIn('closest("[role=tablist], #tag-daneben")', taste)
        self.assertIn("e.altKey || e.ctrlKey || e.metaKey", taste)                                 # Alt+← ist „Zurück“ im Browser
        for teil in ('"ArrowLeft"', '"ArrowRight"', "zeitBlaettern(", "zeitHeute()"):
            self.assertIn(teil, taste)


class KuerzereWege(unittest.TestCase):
    """Prüft die Taste n für heute und dass die Hilfe das Wischen nennt."""
    def test_taste_n_traegt_heute_ein(self):
        """Am Rechner trägt „N“ von jeder Seite aus heute ein (ein Tastendruck statt Übersicht → „Heute eintragen“); nicht in Feldern, nicht bei offenem Blatt,
        nicht mit Strg, Alt oder ⌘ (Strg+N ist ein neues Fenster). Die Hilfe nennt die Taste."""
        taste = block(lesen("anlauf.js"), 'document.addEventListener("keydown"')
        feld = taste.index("if (/INPUT|SELECT|TEXTAREA/")
        n = taste.index('e.key === "n" || e.key === "N"')
        self.assertLess(feld, n)                                                            # erst die Sperre für Felder und Blatt
        self.assertIn("heuteEintragen()", taste[n:n + 200])
        self.assertIn("zeitVerwerfenOk()", taste[n:n + 200])                                 # ungesicherte Eingaben in der Spalte: erst fragen
        self.assertIn('!$("#einrichtung")', taste[n:n + 200])                                    # nicht während der Einrichtung
        self.assertIn("!e.altKey && !e.ctrlKey && !e.metaKey", taste[n - 80:n + 120])
        self.assertIn("!e.repeat", taste[n:n + 200])                                         # gehaltene Taste öffnet den Tag (und die Rückfrage) nur einmal
        self.assertIn("<b>N</b> trägt heute ein", lesen("seiten/hilfe.js"))

    def test_hilfe_nennt_wischen(self):
        self.assertRegex(lesen("seiten/hilfe.js"), r"monat_raster: \{[^\n]*[Ww]ischen")


class TagReiter(unittest.TestCase):
    """Prüft den Reiter Tag: aus der Woche, Bearbeiten am Handy, Fokus auf die Überschrift und dieselbe Zeile wie in der Woche."""
    def test_tag_aus_der_woche(self):
        """Der Tag liest GET /woche/<KW-Jahr>/<KW> (nur dort gibt es Ist, Soll und Saldo je Tag), keine neue Route."""
        tag = block(js(), "async function seiteTag()")
        self.assertIn('api("GET", `/woche/${kj}/${kw}`)', tag)
        self.assertIn("window.monatDaten = {tage: w.tage};", tag)
        self.assertIn("tagKarteHtml(t, saldoKlasse, titel)", tag)
        self.assertIn("tagHatEintrag(t) ? tagZeileHtml(t, heuteIso, saldoKlasse, true)", tag)          # einzeln: die Einträge stehen darunter (test_eintraege); mit Leerkarte ohne Leer-Satz (sichtfix 29.11.)

    def test_handy_bearbeiten_und_stempeluhr(self):
        tag = block(js(), "async function seiteTag()")
        self.assertIn('kl("tagBearbeiten", d)}>Bearbeiten</button>', tag)
        self.assertIn('kl("stempelBlatt")}>Stempeluhr</button>', tag)
        self.assertIn("zeitDaneben() ?", tag)                                                         # am Rechner ohne Knopf, das Formular steht daneben

    def test_bearbeiten_oeffnet_und_fokussiert_die_ueberschrift(self):
        navi = lesen("bausteine/zeitnavi.js")
        offen = block(navi, "async function zeitBearbeitenOeffnen(")
        self.assertIn("await tagBearbeiten(d, false, nachtragNehmen(d))", offen)
        self.assertIn("formularFokus()", offen)                                                      # ins Bild rollen (Fehler 09.12.2026)
        self.assertIn('h3.tabIndex = -1; ueberschriftFokus(h3, ', block(navi, "function formularFokus("))   # Rahmen nur nach Tastatur (sichtfix 29.11.)
        self.assertIn('history.replaceState(history.state, "", zeitAdresse("tag", d))', offen)               # nach dem Speichern nicht wieder öffnen

    def test_woche_und_tag_nutzen_dieselbe_zeile(self):
        alles = js()
        self.assertIn("function tagZeileHtml(z, heuteIso, vorz, einzeln, rechtsSoll)", lesen("bausteine/tagblatt.js"))
        self.assertIn("wocheZeilenHtml(w.tage, heuteIso)", block(alles, "async function seiteWoche()"))
        self.assertIn("tagZeileHtml(z, heuteIso, saldoKlasse) + (z.datum === heuteIso ? '<div id=\"tag-laufend\"></div>'", block(alles, "function wocheZeilenHtml("))   # dahinter unter heute die Zeile „läuft“ (29.11.2026)
        self.assertIn("function tagKarteHtml(t, vorz, titel)", lesen("bausteine/tagblatt.js"))


class TagDaneben(unittest.TestCase):
    """Prüft den Tag daneben am Rechner: Spalte nur auf der Seite Tag, Eingaben bleiben beim Breitenwechsel, gewählter Tag markiert."""
    def test_tag_daneben_am_rechner(self):
        html = lesen("index.html")
        self.assertIn('<aside id="tag-daneben" aria-label="Tag bearbeiten" hidden></aside>', html)
        self.assertLess(html.index("</main>"), html.index('id="tag-daneben"'))                       # außerhalb von #inhalt
        tb = block(lesen("bausteine/tagblatt.js"), "async function tagBearbeiten(")
        self.assertIn('const ziel = zeitDaneben() ? document.querySelector("#tag-daneben") : null', tb)
        self.assertIn("const $ = s => w.querySelector(s);", tb)                                      # alle Feldzugriffe über die Wurzel des Formulars
        self.assertNotIn("document.querySelector(\"#e-", tagformular())
        self.assertNotIn("document.querySelectorAll(\".e-kg-feld\")", tagformular())
        self.assertIn("if (!ziel) blattZuOhneFrage();", block(tb, "  const senden = async"))   # gespeichert: das Blatt fragt nicht mehr
        self.assertIn("if (ziel && location.hash === seite) await tagBearbeiten(datum);", block(tb, "  const senden = async"))
        self.assertIn("ziel.oninput = () => { ziel.dataset.geaendert = 1; };", tb)
        self.assertIn("zeitDatum = datum; zeitMarkieren();", block(tb, "  function zeigenIn("))       # auch „Heute eintragen“: Spalte und gemeinsames Datum gleich, sonst kippt sie beim Neuzeichnen zurück
        self.assertIn('$("#e-zu").onclick = async () => { if (!ziel) blattZu(); else if (await zeitVerwerfenOk()) await tagBearbeiten(datum); };', tb)   # Spalte: nach Rückfrage gespeicherter Stand (Auftrag 05.12.2026)

    def test_spalte_nur_am_rechner_auf_der_seite_tag(self):
        # K2 (25.11.2026): Woche und Monat springen beim Tipp zur Seite Tag, die Spalte daneben gibt es dort nicht mehr
        navi = lesen("bausteine/zeitnavi.js")
        self.assertIn('document.body.dataset.design === "web" && document.body.dataset.seite === "tag"', block(navi, "function zeitDaneben("))
        css = lesen("grundlage.css")
        self.assertNotIn("[data-seite=woche],[data-seite=monat]) #huelle", css)
        self.assertIn("body[data-design=web][data-seite=tag] #huelle{display:grid;", css)
        zu = block(navi, "function zeitDanebenZu(")
        for teil in ("s.hidden = true", 's.innerHTML = ""', "delete s.dataset.geaendert"):
            self.assertIn(teil, zu)

    def test_breitenwechsel_behaelt_eingaben(self):
        """Abnahme 30.11.2026: Rechner > Handy > Rechner auf der Seite Tag. Ungesicherte Eingaben der Spalte bleiben (nur versteckt), ohne Änderung
        und auf anderen Seiten wird sie geleert wie bisher. Die Aufrufer (Darstellung, Seitenwechsel) nutzen dieselbe Regel."""
        navi = lesen("bausteine/zeitnavi.js")
        quelle = "\n".join(block(navi, f"function {n}(") for n in ("zeitDaneben", "zeitDanebenZu", "zeitSpalteAnpassen"))
        prog = quelle + """
let zeitDatum = "2026-11-27";
const s = {hidden: false, innerHTML: "<form>", dataset: {d: "2026-11-27"}}, $ = () => s, document = {body: {dataset: {design: "web", seite: "tag"}}};
const lauf = (design, seite) => { document.body.dataset.design = design; document.body.dataset.seite = seite; zeitSpalteAnpassen(); return [s.hidden, s.innerHTML]; };
const aus = {};
s.dataset.geaendert = "1";
aus.handy = lauf("handy", "tag"); aus.handyNeu = lauf("handy", "tag"); aus.web = lauf("web", "tag");
aus.ohneAenderung = (delete s.dataset.geaendert, lauf("handy", "tag"));
s.hidden = false; s.innerHTML = "<form>"; s.dataset.geaendert = "1";
aus.andereSeite = lauf("handy", "woche");
s.hidden = false; s.innerHTML = "<form>"; s.dataset = {d: "2026-11-27", geaendert: "1"};
lauf("handy", "tag"); zeitDatum = "2026-11-28";                   // am Handy zum nächsten Tag geblättert
aus.andererTag = lauf("web", "tag");
console.log(JSON.stringify(aus));"""
        aus = node_json(prog)
        self.assertEqual(aus, {"handy": [True, "<form>"], "handyNeu": [True, "<form>"], "web": [False, "<form>"],
                               "ohneAenderung": [True, ""], "andereSeite": [True, ""], "andererTag": [True, ""]})
        self.assertIn("zeitSpalteAnpassen();", block(lesen("darstellung.js"), "function darstellung("))
        self.assertIn("zeitSpalteAnpassen();", block(lesen("grundlage.js"), "async function zeigen("))
        self.assertIn('if (!ziel && document.querySelector("#tag-daneben")?.dataset.geparkt) zeitDanebenZu();',     # das Blatt ersetzt die geparkte Spalte
                      block(lesen("bausteine/tagblatt.js"), "async function tagBearbeiten("))

    def test_gewaehlter_tag_markiert(self):
        mark = block(lesen("bausteine/zeitnavi.js"), "function zeitMarkieren(")
        self.assertIn('e.classList.toggle("gew", an)', mark)
        self.assertIn('e.setAttribute("aria-current", "date")', mark)
        for kopf in ("async function seiteTag()", "async function seiteWoche()", "async function seiteMonat()"):
            self.assertIn("zeitSpalte", block(js(), kopf), kopf)
        self.assertIn("e.onclick = () => zeitTagWaehlen(e.dataset.d)", block(lesen("bausteine/zeitnavi.js"), "function zeitSpalte("))


class MonatAbWerkRaster(unittest.TestCase):
    """Prüft, dass der Monat ab Werk als Raster erscheint."""
    def test_monat_ab_werk_raster(self):
        monat = block(js(), "async function seiteMonat()")
        self.assertIn('speicher.l("ho_monat_ansicht", "kalender")', monat)
        self.assertNotIn('"ho_monat_ansicht", "liste"', js())


class ZustaendeDerZeit(unittest.TestCase):
    """Zustände der Design-Prüfung, zuerst angelegt (rot), dann gebaut."""
    ORT = os.path.join(HIER, "..", "werkzeuge", "pruefen", "zustaende")

    def test_zustaende_angelegt(self):
        soll = {"tag.mjs": ['"tag/blatt"', '"tag/daneben"', '"tag/daneben-fehler"', '"tag/daneben-verwerfen"', '"tag/blaettern"'],
                "woche.mjs": ['"woche/tag-sprung"'],
                "monat.mjs": ['"monat/tag-sprung"', '"monat/gewischt"', '"monat/heute"']}
        for datei, namen in soll.items():
            with open(os.path.join(self.ORT, datei), encoding="utf-8") as f:
                text = f.read()
            for n in namen:
                self.assertIn(f"[{n},", text, datei)
        with open(os.path.join(self.ORT, "tag.mjs"), encoding="utf-8") as f:
            tag = f.read()
        eintraege = {e.split('"', 1)[0]: e for e in tag.split('\n  ["')[1:]}                  # je Zustand sein Text bis zum nächsten
        self.assertIn('{nur: "handy"}]', eintraege["tag/blatt"])
        self.assertIn('{nur: "web"}]', eintraege["tag/daneben"])

    def test_monat_zustaende_ohne_blatt_selektor(self):
        """Am Rechner öffnet der Tag in der Spalte; Klick-Skripte des Monats suchen das Formular nicht mehr nur im Blatt."""
        with open(os.path.join(self.ORT, "monat.mjs"), encoding="utf-8") as f:
            self.assertNotIn("#blatt-inh details", f.read())


if __name__ == "__main__":
    unittest.main()
