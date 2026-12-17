# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 16.12.2026, Auswertung, Exporte und Kleines (Fassungen Web, Exporte, Windows, Server (Docker), Sync).

Je Fund ein Test: Kalender-Vorschau ohne Kürzung und mit Leerzustand, Gleitzeit „höchster Stand am“ nennt den Tag, an dem der Stand erreicht
wurde, Suche „Alle Jahre“ ohne 1970/2200 im Formular, Brückentag nennt Erholungsurlaub und Angesparten Urlaub getrennt, späteres Konto „noch
nicht nutzbar“, HO-Übersicht Vorschau wie PDF, ICS „Krank mit Attest“, CSV aller Tage mit Hinweis „Zeitumstellung“, Wiederherstellen prüft die
Datei vor der Rückfrage, Titel des Tag-Blatts mit zweistelligem Tag, Druck ohne „App beenden“, kein Fehler nach „App beenden“, kein zweiter
Download bei offenem Speichern-Dialog. Nur erfundene Tage, nie die echte Datenbank."""
import csv
import io
import json
import os
import re
import subprocess
import sys
import unittest
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from test_uebersicht_anordnen import MIT_NODE  # noqa: E402
from tests.test_gegen_jahreswechsel_debug import MESZ, MEZ, Uhr  # noqa: E402
from tests.vorlage import frisch  # noqa: E402
from ausgabe import dokument, export as exportformat  # noqa: E402
from daten import konfig, stempel  # noqa: E402
from kern import bericht, regeln, woche  # noqa: E402

HERBST_2027 = date(2027, 10, 31)                       # letzter Sonntag im Oktober 2027: doppelte Stunde 02:00–03:00


def _node(*teile: str) -> object:
    """Führt die Teile als ein Programm in einer eigenen async-Funktion aus; das Programm gibt sein Ergebnis mit aus(wert) als JSON zurück."""
    prog = "(async () => {\nconst aus = w => console.log(JSON.stringify(w));\n" + "\n".join(teile) + "\n})();"
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def zeile(text: str, kopf: str) -> str:
    """Die eine Zeile von text, die mit kopf beginnt (Konstanten und Einzeiler wie „const x = … ;“). ValueError, wenn sie fehlt."""
    treffer = [z for z in text.splitlines() if z.startswith(kopf)]
    if len(treffer) != 1:
        raise ValueError(f"{kopf!r}: {len(treffer)} Zeilen")
    return treffer[0]


EXPORT = lesen("seiten/export.js")
# Attrappen der Export-Seite: Arten wie ARTEN der Oberfläche (Auszug mit allen Arten, die als Termin in den Kalender kommen), Tabelle als Text.
EXPORT_ATTRAPPEN = """const esc = s => String(s);
const ARTEN = {"": "Arbeitstag", urlaub: "Erholungsurlaub", angespart: "Angesparter Urlaub", gleittag: "Gleittag", krank: "Krank", krank_attest: "Krank mit Attest",
  krank_dienst: "Krank im Dienst", familientag: "Familientag", sonderurlaub_tag: "Sonderurlaub", kind_krank: "Kind krank"};
const tabelleHtml = (kopf, zeilen) => `<table>${kopf.join("|")}${zeilen}</table>`;
const karteMitTitel = (id, titel, inhalt) => `<section id="${id}">${titel}${inhalt}</section>`;
const leerHtml = t => `<div class="leer">${t}</div>`;
const ANSEHEN = "?ansehen=1";
const exportKnoepfe = (links, titel) => links.map(([n, u]) => `<a class="btn" href="${u}">${n}</a>`).join("");"""
EXPORT_TEILE = [zeile(EXPORT, "const EXPORT_VORSCHAU"), zeile(EXPORT, "const KALENDER_OHNE"), zeile(EXPORT, "const vorschauTabelle"),
                block(EXPORT, "function exportKarte("), block(EXPORT, "function kalenderZeilen("), block(EXPORT, "function kalenderKarte(")]


def _tag(datum: str, art: str) -> dict:
    """Tag wie GET /export.json (nur Datum und Art)."""
    return {"datum": datum, "art": art}


@MIT_NODE
class KalenderVorschau(unittest.TestCase):
    """Export › Kalender: Die Vorschau zeigt alle Arten des Jahres (vorher nach 5 ohne Hinweis gekürzt); ein Jahr ohne Abwesenheiten zeigt einen
    Satz statt einer leeren Tabelle und nur den Knopf „ICS alle Jahre“."""

    SIEBEN = ["urlaub", "angespart", "gleittag", "krank", "krank_attest", "familientag", "sonderurlaub_tag"]

    def _karte(self, tage: list, jahr: int) -> str:
        """HTML von kalenderKarte(jahr, tage)."""
        return _node(EXPORT_ATTRAPPEN, *EXPORT_TEILE, f"aus(kalenderKarte({jahr}, {json.dumps(tage)}));")

    def test_alle_arten_in_der_vorschau(self):
        tage = [_tag(f"2026-03-{i + 2:02d}", a) for i, a in enumerate(self.SIEBEN)]
        html = self._karte(tage, 2026)
        for name in ["Erholungsurlaub", "Angesparter Urlaub", "Gleittag", "Krank", "Krank mit Attest", "Familientag", "Sonderurlaub"]:
            self.assertIn(f"<td>{name}</td>", html)

    def test_jahr_ohne_abwesenheit_mit_satz_und_knopf_alle_jahre(self):
        """Nur Arbeitstage und Krank im Dienst in 2026 (kein Termin), Urlaub nur 2025: Satz „Keine Abwesenheiten in 2026.“, ohne die Knöpfe
        des Jahres, aber mit „ICS alle Jahre“ (die Gesamtdatei hat den Urlaub aus 2025)."""
        html = self._karte([_tag("2026-03-02", ""), _tag("2026-03-03", "krank_dienst"), _tag("2025-03-03", "urlaub")], 2026)
        self.assertIn("Keine Abwesenheiten in 2026.", html)
        self.assertIn('href="api/kalender.ics"', html)
        self.assertNotIn("api/kalender/2026.ics", html)
        self.assertNotIn("<table>", html)

    def test_kein_jahr_mit_abwesenheit_ohne_knopf(self):
        """Keine Abwesenheit in irgendeinem Jahr: nur der Satz, kein Knopf (auch die Gesamtdatei wäre leer)."""
        html = self._karte([_tag("2026-03-02", ""), _tag("2025-03-03", "krank_dienst")], 2026)
        self.assertIn("Keine Abwesenheiten in 2026.", html)
        self.assertNotIn('class="btn"', html)

    def test_jahr_mit_abwesenheit_behaelt_knoepfe(self):
        html = self._karte([_tag("2026-03-02", "urlaub")], 2026)
        self.assertIn("ICS 2026", html)
        self.assertNotIn("Keine Abwesenheiten", html)


class UebersichtWiePdf(unittest.TestCase):
    """Export › Homeoffice-Übersicht: Die Vorschau beschriftet ihre Zeilen genau wie die PDF und Excel (bericht.uebersicht_zeilen)."""

    def test_vorschau_texte_aus_der_pdf(self):
        texte = re.findall(r'\["\w+", "([^"]+)"\]', lesen("bausteine/formate.js").split("UEBERSICHT_ZEILEN")[1].split("];")[0])
        self.assertTrue(texte)
        s = {k: 1 for _, k in bericht._ZEILEN} | {"befreit_min": 0, "start": None, "ho_stunden": "1", "dst_stunden": "1", "quote": "1", "befreit_stunden": ""}
        pdf = {z[0] for z in bericht.uebersicht_zeilen(s)}
        self.assertLessEqual(set(texte), pdf)


GZ = lesen("bausteine/gleitzeit_verlauf.js")
GZ_ATTRAPPEN = """const esc = s => String(s), gzArt = v => v.jahr ? "jahr" : "monat", gzGrenzen = v => [v.von, v.bis];
const gzSaldo = m => String(m), gzDatum = d => d.slice(8) + "." + d.slice(5, 7) + ".", gzGrenzenWeit = () => "";"""


@MIT_NODE
class GleitzeitHoechsterStand(unittest.TestCase):
    """Jahr und Monat nennen denselben Tag für den höchsten und niedrigsten Stand: den Tag, an dem er erreicht wurde (nicht den Sonntag der
    Jahresansicht, die nur einen Punkt je Woche hat)."""

    def _satz(self, v: dict) -> str:
        """gzSatz(v) der Oberfläche."""
        return _node(GZ_ATTRAPPEN, zeile(GZ, "const gzPunkte"), block(GZ, "function gzSatz("), f"aus(gzSatz({json.dumps(v)}));")

    def test_jahr_nennt_den_tag_aus_hoch_und_tief(self):
        v = {"jahr": 2026, "von": "2026-01-01", "bis": "2026-12-31", "punkte": [{"datum": "2026-11-22", "saldo_min": 0}, {"datum": "2026-11-29", "saldo_min": 600},
             {"datum": "2026-12-06", "saldo_min": 120}], "hoch": {"datum": "2026-11-27", "saldo_min": 600}, "tief": {"datum": "2026-11-18", "saldo_min": -60}}
        satz = self._satz(v)
        self.assertIn("höchster Stand 600 am 27.11.", satz)
        self.assertIn("niedrigster Stand -60 am 18.11.", satz)

    def test_ohne_hoch_und_tief_aus_den_punkten(self):
        v = {"von": "2026-11-01", "bis": "2026-11-30", "punkte": [{"datum": "2026-11-26", "saldo_min": 0}, {"datum": "2026-11-27", "saldo_min": 600},
             {"datum": "2026-11-28", "saldo_min": 600}]}
        self.assertIn("höchster Stand 600 am 27.11.", self._satz(v))


class GleitzeitSpitzen(unittest.TestCase):
    """woche.verlauf_spitzen: höchster und niedrigster Stand des Kontos über alle Tage (erster Tag, an dem er erreicht wird), gleich dem
    höchsten bzw. niedrigsten Punkt des täglichen Verlaufs. Ab Werk 40 h Mo–Fr = 480 je Tag, Bayern."""

    def setUp(self):
        """Voreinstellungen vor und nach dem Test."""
        self.addCleanup(konfig.zuruecksetzen)
        konfig.zuruecksetzen()

    def test_hoch_am_freitag_nicht_am_sonntag(self):
        """Mo 23.11.2026 bis Fr 27.11.2026 je 10:00 (= +120 je Tag), Mo 30.11. nichts: Stand Fr 27.11. +600, Sa und So gleich, Mo 30.11. +120.
        Erster Tag mit +600 ist der 27.11.; niedrigster Stand +120 am 23.11. (vor dem 30.11.)."""
        db = frisch()
        for i in range(5):
            db.tag_setzen(date(2026, 11, 23) + timedelta(days=i), 600, 0, "", "")
        s = woche.verlauf_spitzen(db, 2026, date(2026, 11, 30))
        self.assertEqual(s["hoch"], {"datum": "2026-11-27", "saldo_min": 600})
        self.assertEqual(s["tief"], {"datum": "2026-11-23", "saldo_min": 120})
        self.assertNotIn("2026-11-27", [p["datum"] for p in woche.verlauf(db, 2026, date(2026, 11, 30))])   # der Wochenverlauf hat nur So und heute

    def test_gleich_den_taeglichen_punkten(self):
        """Gleich dem höchsten und niedrigsten Punkt des täglichen Verlaufs (Zeitraum unter 100 Tagen), Jahreswechsel 2026/2027 mit Neujahr:
        Mo 28.12. 8:00 = 0, Di 29.12. nichts = −480 (tiefster), Mi 30.12. 12:00 = −240, 31.12. ohne Soll, 01.01.2027 (Neujahr) −240 = höchster in 2027."""
        db = frisch()
        db.tag_setzen(date(2026, 12, 28), 480, 0, "", "")
        db.tag_setzen(date(2026, 12, 30), 720, 0, "", "")
        heute = date(2027, 1, 10)
        taeglich = woche.verlauf(db, heute=heute, von=date(2026, 12, 1), bis=date(2027, 1, 31))
        hoch, tief = max(taeglich, key=lambda p: p["saldo_min"]), min(taeglich, key=lambda p: p["saldo_min"])
        self.assertEqual(woche.verlauf_spitzen(db, 2026, heute), {"hoch": {"datum": "2026-12-28", "saldo_min": 0}, "tief": {"datum": "2026-12-29", "saldo_min": -480}})
        s27 = woche.verlauf_spitzen(db, 2027, heute)
        self.assertEqual(s27["tief"], tief)
        self.assertEqual(s27["hoch"], {"datum": "2027-01-01", "saldo_min": -240})
        self.assertEqual(hoch, {"datum": "2026-12-28", "saldo_min": 0})

    def test_ohne_eintraege_leer(self):
        self.assertEqual(woche.verlauf_spitzen(frisch(), 2026, date(2026, 6, 1)), {})

    def test_kappung_stand_vor_dem_kappen_zaehlt(self):
        """Am Stichtag mit Kappung zählt wie im täglichen Verlauf der Stand vor dem Kappen als höchster Stand."""
        db = frisch()
        konfig.setzen({"gleitzeit_kappung": "an", "kappung_stichtag": "09-30", "kappung_grenze_min": 60, "kappung_ab_jahr": 2026})
        for i in range(5):
            db.tag_setzen(date(2026, 9, 21) + timedelta(days=i), 600, 0, "", "")      # Mo–Fr je +120: Stand Fr 25.09. +600
        heute = date(2026, 10, 30)
        taeglich = woche.verlauf(db, heute=heute, von=date(2026, 9, 1), bis=date(2026, 10, 30))
        self.assertIn("2026-09-30", [p["datum"] for p in taeglich])
        self.assertEqual(woche.verlauf_spitzen(db, 2026, heute)["hoch"], max(taeglich, key=lambda p: p["saldo_min"]))


SUCHE = lesen("seiten/suche.js")


@MIT_NODE
class SucheAlleJahre(unittest.TestCase):
    """„Alle Jahre“ lässt Von und Bis leer (kein 01.01.1970 bis 31.12.2200 im Formular); die Abfrage an den Dienst schickt dann die Grenzen."""

    def _lauf(self, prog: str) -> object:
        """Führt prog mit sucheZeitraum und sucheAbfrage aus (heute 16.12.2026)."""
        return _node("const heute = new Date(2026, 11, 16), pad = n => String(n).padStart(2, '0');",
                     zeile(lesen("bausteine/zeitnavi.js"), "const ZEIT_JAHR_MIN"), zeile(SUCHE, "const SUCHE_ZEITRAUM_VORGABE"),
                     block(SUCHE, "function sucheZeitraum("), block(SUCHE, "function sucheAbfrage("), prog)

    def test_alle_jahre_ohne_grenzdaten_im_formular(self):
        self.assertEqual(self._lauf("aus(sucheZeitraum('alle'));"), {"von": "", "bis": ""})

    def test_leere_felder_gehen_als_grenzen_an_den_dienst(self):
        abfrage = self._lauf("aus(String(sucheAbfrage({text: 'x', art: '', ort: '', von: '', bis: '', zeitraum: 'alle'})));")
        self.assertEqual(abfrage, "text=x&von=1970-01-01&bis=2200-12-31")

    def test_eigene_daten_bleiben(self):
        abfrage = self._lauf("aus(String(sucheAbfrage({text: '', art: 'urlaub', ort: '', von: '2026-01-01', bis: '2026-12-31', zeitraum: 'jahr'})));")
        self.assertEqual(abfrage, "art=urlaub&von=2026-01-01&bis=2026-12-31")


URLAUB = lesen("seiten/urlaub.js")


class BrueckeWortlaut(unittest.TestCase):
    """Brückentag über dem Rest: Der Text nennt Erholungsurlaub und Angesparten Urlaub getrennt (nie zusammengezählt)."""

    def test_status_nennt_beide_konten(self):
        text = zeile(URLAUB, "const BRUECKE_STATUS")
        self.assertIn("Erholungsurlaub", text)
        self.assertIn("Angesparte", text)
        self.assertNotIn("Resturlaub", text)


@MIT_NODE
class KontoNochNichtNutzbar(unittest.TestCase):
    """Urlaub › Erweitert in einem früheren Jahr: Ein Konto aus einem späteren Jahr ist „noch nicht“, ein verfallenes „nicht mehr“ nutzbar."""

    def _hinweis(self, herkunft: int, nutzbar: bool, jahr: int) -> str:
        """kontoNutzbarHinweis({herkunft, nutzbar}, jahr)."""
        return _node(block(URLAUB, "function kontoNutzbarHinweis("), f"aus(kontoNutzbarHinweis({{herkunft: {herkunft}, nutzbar: {json.dumps(nutzbar)}}}, {jahr}));")

    def test_spaeteres_konto_noch_nicht(self):
        self.assertIn("in 2022 noch nicht nutzbar", self._hinweis(2024, False, 2022))

    def test_verfallenes_konto_nicht_mehr(self):
        self.assertIn("in 2029 nicht mehr nutzbar", self._hinweis(2025, False, 2029))

    def test_herkunftsjahr_aufgebraucht_nicht_mehr(self):
        """Herkunft = Jahr ist nutzbar (urlaub.angespart_verfuegbar ab 0 Jahren); nicht nutzbar heißt dort: aufgebraucht, also „nicht mehr“."""
        self.assertIn("in 2026 nicht mehr nutzbar", self._hinweis(2026, False, 2026))

    def test_nutzbar_ohne_hinweis(self):
        self.assertEqual(self._hinweis(2025, True, 2026), "")


class IcsKrankMitAttest(unittest.TestCase):
    """ICS: Titel „Krank mit Attest“ wie in der App (ohne Klammern); die UID bleibt „krank“ (ein erneuter Import ersetzt statt doppelt)."""

    def test_titel_und_uid(self):
        t = regeln.Tag(date(2026, 3, 2))
        t.art = regeln.KRANK_ATTEST
        ics = exportformat.kalender_ics([t], lambda d: False, datetime(2026, 3, 3)).decode("utf-8")
        self.assertIn("SUMMARY:Krank mit Attest\r\n", ics)
        self.assertIn("UID:zeiterfassung-2026-03-02-krank@zeiterfassung", ics)


class CsvAlleTageZeitumstellung(Uhr):
    """CSV „Alle erfassten Tage“: Spalte „hinweis“ mit „Zeitumstellung“ am Umstellungstag und am Vortag über die Nacht, wie die Monats-CSV;
    Tage ohne Umstellung ohne Hinweis. Der Kalender lässt die Umstellungstage nicht weg (nur Tage, die nicht zählen)."""

    REGEL = {"regelzeit_an": False, "stempel_mitternacht": True, "tagesgrenze_an": False}

    def buchen(self, art: str, von: datetime, bis: datetime):
        """Kommen um von, Gehen um bis unter REGEL."""
        konfig.setzen(self.REGEL)
        stempel.start(self.db, art, von)
        stempel.stop(self.db, bis)

    def test_hinweis_wie_monat(self):
        sa = HERBST_2027 - timedelta(days=1)
        self.buchen("dst", datetime(sa.year, sa.month, sa.day, 22, 0, tzinfo=MESZ), datetime(2027, 10, 31, 3, 30, tzinfo=MEZ))
        self.buchen("ho", datetime(2027, 10, 29, 8, 0, tzinfo=MESZ), datetime(2027, 10, 29, 12, 0, tzinfo=MESZ))
        hinweise = dokument.hinweise_alle_tage(self.db, self.db.tage_alle())
        self.assertEqual(hinweise.get(sa.isoformat()), dokument.ZEITUMSTELLUNG)
        self.assertNotIn("2027-10-29", hinweise)
        zeilen = exportformat.mit_hinweisen(exportformat.alle_tage(self.db), hinweise)
        tabelle = list(csv.DictReader(io.StringIO(exportformat.tage_csv(zeilen).decode("utf-8-sig")), delimiter=";"))
        self.assertIn(dokument.ZEITUMSTELLUNG, {z.get("hinweis") or z.get("Hinweis") for z in tabelle})
        self.assertEqual({t.datum for t in dokument.zaehlende_tage(self.db, self.db.tage_alle())}, {t.datum for t in self.db.tage_alle()})


SICHERUNG = lesen("seiten/sicherung.js")


@MIT_NODE
class WiederherstellenErstPruefen(unittest.TestCase):
    """Wiederherstellen mit falscher Datei: Die App prüft die Datei beim Dienst (pruefen: true), bevor sie „Alles ersetzen?“ fragt."""

    def _lauf(self, fehler: str, einstieg: str = "wiederherstellen") -> dict:
        """einstieg() (wiederherstellen für .db, handyWiederDatei für .zsich) mit einer Datei; der Dienst antwortet auf die Prüfung mit fehler
        (leer = in Ordnung). Rückgabe: Anfragen, Zahl der Rückfragen, Meldung."""
        return _node(
            "const ANFRAGEN = [], FRAGEN = []; const box = {innerHTML: ''}; const datei = {name: 'x.db', size: 10};",
            "const $ = s => s === '#wh-fehler' ? box : s === '#wh-pw' ? {value: 'pruef-passwort-1'} : {files: [datei], accept: '.db'};",
            f"const api = async (m, p, b) => {{ ANFRAGEN.push({{p, pruefen: !!b.pruefen, bestaetigt: !!b.bestaetigt}}); if (b.pruefen && {json.dumps(fehler)}) throw new Error({json.dumps(fehler)}); return {{}}; }};",
            "const frage = async t => { FRAGEN.push(t); return false; }, meldung = t => `<div class=\"fehler\">${t}</div>`;",
            "const istZsich = () => false, dateiBase64 = async () => 'QUJD', dateiNameAmStueck = n => n, wartenZeigen = b => { b.innerHTML = 'warten'; };",
            "const WIEDERHERSTELLEN_FOLGEN = '', SICHERUNG_ERSETZEN_JA = 'Alles ersetzen';",
            block(SICHERUNG, "async function dateiVorpruefen("), block(SICHERUNG, f"async function {einstieg}("),
            f"await {einstieg}(); aus({{anfragen: ANFRAGEN, fragen: FRAGEN.length, box: box.innerHTML}});")

    def test_falsche_datei_ohne_rueckfrage(self):
        r = self._lauf("Die Datei ist keine Sicherung dieser App")
        self.assertEqual(r["fragen"], 0)
        self.assertIn("keine Sicherung", r["box"])
        self.assertEqual(r["anfragen"], [{"p": "/sicherung/wiederherstellen", "pruefen": True, "bestaetigt": False}])

    def test_verschluesselt_falsche_datei_ohne_rueckfrage(self):
        r = self._lauf("Die Datei ist keine verschlüsselte Sicherung dieser App (.zsich).", "handyWiederDatei")
        self.assertEqual(r["fragen"], 0)
        self.assertIn("keine verschlüsselte Sicherung", r["box"])
        self.assertEqual(r["anfragen"], [{"p": "/handysicherung/wiederherstellen", "pruefen": True, "bestaetigt": False}])

    def test_gute_datei_dann_rueckfrage(self):
        r = self._lauf("")
        self.assertEqual(r["fragen"], 1)
        self.assertEqual(len(r["anfragen"]), 1)                   # nach „Abbrechen“ kein Ersetzen


class TagBlattTitel(unittest.TestCase):
    """Titel des Tag-Blatts mit zweistelligem Tag („Mo 02.03.2026“) wie überall (de)."""

    def test_titel_mit_de(self):
        teil = block(lesen("bausteine/tagblatt.js"), "function tagFormularHtml(")
        self.assertIn("<h3>${z.wt} ${esc(de(datum))}</h3>", teil)


class DruckOhneAppBeenden(unittest.TestCase):
    """Desktop-Druck: „· App beenden“ in der Fußzeile steht nicht auf dem Papier."""

    def test_druckregel(self):
        css = lesen("grundlage.css")
        druck = css[css.index("@media print{"):]
        regel = druck[:druck.index("{display:none!important}")]
        self.assertIn("#app-beenden", regel)
        self.assertIn(".fuss-strich:has(+#app-beenden)", regel)


@MIT_NODE
class AppBeendenOhneFehler(unittest.TestCase):
    """Nach „App beenden“ ersetzt die App den Inhalt der Seite; der ResizeObserver des Kopfs darf dann keinen TypeError werfen."""

    def test_ohne_kopf_kein_fehler(self):
        anlauf = lesen("anlauf.js")
        r = _node("const $ = () => null, KOPF = 'header', scrollY = 0; const document = {body: {style: {setProperty() {}}}};",
                  zeile(anlauf, "function kopfEndeMerken("), "kopfEndeMerken(); aus('ok');")
        self.assertEqual(r, "ok")


@MIT_NODE
class PdfNurEinmal(unittest.TestCase):
    """Doppelklick auf einen PDF-Knopf bei offenem Speichern-Dialog: kein zweiter Dialog und kein Rückfall auf einen zweiten Download."""

    def test_zweiter_klick_waehrend_des_dialogs(self):
        grundlage = lesen("grundlage.js")
        r = _node("const DIALOGE = [], WEG = []; let fertig; const location = {set href(u) { WEG.push(u); }};",
                  "const pdfSpeichern = u => { DIALOGE.push(u); return new Promise(ok => { fertig = ok; }); };",
                  "const toastFehler = () => {}, alsApp = () => false;",
                  zeile(grundlage, "let pdfLaeuft"), block(grundlage, "async function pdfKlick("),
                  "const a = pdfKlick('api/monat/2026/12.pdf'); await pdfKlick('api/monat/2026/12.pdf'); fertig(); await a;",
                  "const b = pdfKlick('api/steuer/2026.pdf'); fertig(); await b; aus({dialoge: DIALOGE.length, weg: WEG});")
        self.assertEqual(r, {"dialoge": 2, "weg": []})


if __name__ == "__main__":
    unittest.main()


class SteuerWieExport(unittest.TestCase):
    """Seite Steuer und Export-Vorschau nehmen Zeilen und Reihenfolge aus derselben Liste (UEBERSICHT_ZEILEN)."""

    def test_eine_quelle_in_pdf_reihenfolge(self):
        texte = re.findall(r'\["\w+", "([^"]+)"\]', lesen("bausteine/formate.js").split("UEBERSICHT_ZEILEN")[1].split("];")[0])
        pdf = [z[0] for z in bericht.uebersicht_zeilen({k: 1 for _, k in bericht._ZEILEN} | {"befreit_min": 0, "start": None, "ho_stunden": "1", "dst_stunden": "1", "quote": "1", "befreit_stunden": ""})]
        self.assertEqual(texte, [z for z in pdf if z in texte])
        for datei in ("seiten/steuer.js", "seiten/export.js"):
            self.assertIn("UEBERSICHT_ZEILEN", lesen(datei))


class SyncSchalterUnterzeile(unittest.TestCase):
    """Die Unterzeile am Schalter „Automatisch synchronisieren“ nennt beide Takte (15 Minuten und 90 Sekunden), wie der Kopftext der Karte."""

    def test_beide_takte(self):
        zeile = next(z for z in lesen("darstellung.js").splitlines() if "<br><small>nach jeder Änderung" in z)
        self.assertIn("alle 15 Minuten", zeile)
        self.assertIn("alle 90 Sekunden", zeile)
