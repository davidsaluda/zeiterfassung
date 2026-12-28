# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fehlersuche Web-Oberfläche 25.12.2026: Abläufe mit Netzabbruch, Doppeltipp, Seitenwechsel und Mitternacht. Die echten Funktionen der Oberfläche
laufen in Node, Dienst und Dokument sind Stellvertreter."""
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testhilfen import WANDUHR_OHNE_VERSATZ, node_json  # noqa: E402
from webtext import block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def zeilen(datei: str, *anfaenge: str) -> str:
    """Einzeilige Festlegungen aus datei, die mit einem der anfaenge beginnen."""
    return "\n".join(z for z in lesen(datei).splitlines() if z.startswith(anfaenge))


def lauf(stellvertreter: str, teile: list, ablauf: str):
    """Führt ablauf (Rumpf einer async-Funktion mit return) nach stellvertreter und den Quelltexten teile in Node aus; Rückgabe des Ergebnisses."""
    return node_json("\n".join([stellvertreter, WANDUHR_OHNE_VERSATZ, *teile, f"(async () => {{ {ablauf} }})().then(r => console.log(JSON.stringify(r)));"]))


UHR = "stempeluhr.js"
# Dokument mit einem Blatt: blatt(html) legt die Elemente mit id an, $ findet sie. api scheitert ohne Netz und bricht nach zu vielen Anfragen ab.
UHR_STUBS = """
const anfragen = []; let dom = {}, toastText = "", ort = "ho", pause = true;
const element = () => ({innerHTML: "", dataset: {}, insertAdjacentHTML(o, h) { this.innerHTML += h; anlegen(h); }});
function anlegen(html) { for (const [, id] of html.matchAll(/id="([\\w-]+)"/g)) dom["#" + id] = element(); }
let blattAuf = false; const $ = s => dom[s] || null, blattOffen = () => blattAuf, blatt = html => { dom = {}; blattAuf = true; anlegen(html); };
const api = async (m, u, d) => { anfragen.push(d); if (anfragen.length > 5) { console.log(JSON.stringify("Endlosschleife")); process.exit(0); }
  throw Object.assign(new Error("Keine Verbindung"), {ohneNetz: true}); };
const vorschauMeldet = () => false, einOrt = () => ort, pauseHeute = () => pause, pauseGemerkt = () => ({seit: "10:30", art: "ho"}), jetztZeit = () => "11:00",
  uhrzeitVon = () => "11:00", esc = String, artWahl = () => "", artBinden = () => {}, artWert = () => "ho", gesperrt = f => f, orteText = () => "", kommenOrt = () => "ho",
  blattWachen = () => {}, eingabenVerwerfenFrage = 0, STEMPEL_ZEITFELDER = "", formFehler = (box, text) => { box.innerHTML = text; }, toastFehler = t => { toastText = t; };
let stempelDaten = {laeuft: false, heute: {}};
"""


def uhr_teile() -> list:
    """Quelltext der Wege Kommen, Weiter und Blatt der Stempeluhr."""
    uhr = lesen(UHR)
    koepfe = [k for k in ("function weiterMachen(", "function weiterBlatt(", "async function kommenMit(", "function erneutZeit(", "function erneutAnbieten(",
                          "async function stempelBlatt(") if k in uhr]
    return [zeilen(UHR, "const STEMPEL_KOMMEN", "const STEMPEL_PAUSE", "const STEMPEL_WEITER"), *(block(uhr, k) for k in koepfe)]


@MIT_NODE
class WeiterMitEinemOrt(unittest.TestCase):
    """Profil mit nur einem Arbeitsort, Pause von heute: Das Blatt der Stempeluhr bucht nie von selbst."""

    def test_weiter_ohne_netz_fragt_einmal_und_meldet(self):
        """„Weiter“ ohne Verbindung: eine Anfrage, danach das Blatt mit der Meldung und „erneut versuchen“ (vorher Anfragen ohne Ende)."""
        r = lauf(UHR_STUBS, uhr_teile(), "await weiterMachen(); return {n: anfragen.length, fehler: $('#s-fehler')?.innerHTML || '', erneut: !!$('#k-erneut')};")
        self.assertNotEqual(r, "Endlosschleife")
        self.assertEqual(r["n"], 1)
        self.assertIn("Keine Verbindung", r["fehler"])
        self.assertTrue(r["erneut"])

    def test_blatt_oeffnen_bucht_nicht(self):
        """Der Knopf „Stempeluhr“ (Tag, Monat, Karte Heute) und „Gehen“ vom Widget öffnen in der Pause nur das Blatt."""
        r = lauf(UHR_STUBS, uhr_teile(), "await stempelBlatt(); return {n: anfragen.length, knopf: !!$('#w-ok')};")
        self.assertEqual(r, {"n": 0, "knopf": True})


# Dokument für die echte formFehler: der Kasten liegt im Blatt, blattAuf schaltet es.
FEHLER_STUBS = """
let toastText = "", blattAuf = true, gefunden = true;
const kasten = {innerHTML: "", id: "s-fehler", isConnected: true, closest: s => s === "#blatt" ? {} : null, scrollIntoView() {}};
const document = {activeElement: null}, blattOffen = () => blattAuf, meldung = t => t, zahlVorProzentFest = () => {}, toastFehler = t => { toastText = t; };
const ZEIT_UNGUELTIG_ANFANG = "Ungültige Zeit", KASTEN = () => gefunden ? kasten : null;
"""


@MIT_NODE
class FehlerGehtNieVerloren(unittest.TestCase):
    """Eine Fehlermeldung, deren Kasten nicht zu sehen ist, kommt als Meldung unten statt gar nicht."""

    def fehler(self, lage: str) -> dict:
        """Ruft formFehler in der Lage lage auf; Rückgabe {kasten, toast}."""
        return lauf(FEHLER_STUBS, [zeilen("darstellung.js", "const fehlerKastenDa"), block(lesen("darstellung.js"), "function formFehler(")],
                    f"{lage} formFehler(KASTEN(), 'Keine Verbindung'); return {{kasten: kasten.innerHTML, toast: toastText}};")

    def test_im_offenen_blatt_am_kasten(self):
        self.assertEqual(self.fehler(""), {"kasten": "Keine Verbindung", "toast": ""})

    def test_blatt_waehrend_der_anfrage_geschlossen(self):
        """Der Inhalt eines geschlossenen Blatts bleibt im Dokument stehen: Die Meldung dort sähe niemand („Pause“ und „Gehen“ schienen gebucht)."""
        self.assertEqual(self.fehler("blattAuf = false;")["toast"], "Keine Verbindung")

    def test_kasten_weg(self):
        """Seite inzwischen gewechselt: der Kasten fehlt (vorher TypeError, die Meldung ging verloren)."""
        self.assertEqual(self.fehler("gefunden = false;")["toast"], "Keine Verbindung")


@MIT_NODE
class KommenOhneNetzNachAltemBlatt(unittest.TestCase):
    """Kommen ohne Netz, nachdem schon einmal ein Blatt der Stempeluhr offen war: Das Blatt öffnet sich neu mit der Meldung."""

    def test_altes_geschlossenes_blatt(self):
        r = lauf(UHR_STUBS, uhr_teile(), "pause = false; await stempelBlatt(); blattAuf = false; await kommenMit('ho'); return {auf: blattAuf, erneut: !!$('#k-erneut')};")
        self.assertEqual(r, {"auf": True, "erneut": True})


class DoppeltippStempelTaste(unittest.TestCase):
    """Die mittlere Taste und „Weiter“ im Band buchen sofort: Ein zweiter Tipp während der Anfrage darf nicht noch einmal buchen."""

    def test_taste_und_band_gesperrt(self):
        self.assertIn('$("#fab").onclick = gesperrt(plusTaste);', lesen("anlauf.js"))
        self.assertIn("onclick = gesperrt(weiterMachen);", block(lesen(UHR), "function pauseBand("))


@MIT_NODE
class NotizUeberMitternacht(unittest.TestCase):
    """Notiz am Sonntag 27.12.2026 begonnen, nach Mitternacht (Montag, neue Kalenderwoche) gespeichert: Sie gehört zum Tag, an dem das Feld stand."""

    def test_notiz_bleibt_am_tag_des_felds(self):
        start = lesen("seiten/start.js")
        stubs = """
const feld = {value: "Arzt", dataset: {datum: "2026-12-27"}}, $ = () => feld, heute = new Date("2026-12-28T00:05"), zeitHeuteIso = () => "2026-12-28";
const isoZuDatum = d => new Date(d + "T00:00"), kwJahr = d => d.getDate() === 28 ? [2026, 53] : [2026, 52];
const api = async (m, u, d) => m === "PUT" ? (gesendet = d, {}) : (woche = u, {tage: [{datum: u.endsWith("/52") ? "2026-12-27" : "2026-12-28"}]});
let gesendet = null, woche = "", fehler = "";
const heuteNotizDaten = (z, notiz) => ({datum: z.datum, notiz}), notizNurImBlatt = () => false, rueckgaengigZeigen = () => true, HEUTE_NOTIZ_GESPEICHERT = "",
  zeigen = async () => {}, formFehler = (b, t) => { fehler = t; };
$("#x").focus = () => {};
"""
        r = lauf(stubs, [block(start, "function heuteWocheLaden("), block(start, "async function heuteNotizSpeichern(")],
                 "await heuteNotizSpeichern(); return {gesendet, woche, fehler};")
        self.assertEqual(r, {"gesendet": {"datum": "2026-12-27", "notiz": "Arzt"}, "woche": "/woche/2026/52", "fehler": ""})

    def test_nach_speichern_gilt_der_text_als_gespeichert(self):
        """Beim Neuzeichnen nach dem Speichern darf heuteNotizOffen das Feld nicht mehr als offen und geändert sehen (sonst öffnet es sich wieder)."""
        start = lesen("seiten/start.js")
        stubs = """
const feld = {value: "neu", dataset: {datum: "2026-12-27", gespeichert: "alt"}}, form = {hidden: false}, $ = s => s === "#hk-notiz-form" ? form : feld;
const api = async () => ({}), heuteNotizDaten = () => ({}), notizNurImBlatt = () => false, rueckgaengigZeigen = () => true, HEUTE_NOTIZ_GESPEICHERT = "",
  formFehler = () => {}, heuteWocheLaden = async () => ({tage: [{datum: "2026-12-27"}]}), isoZuDatum = d => d, toast = () => {};
let offenBeimZeichnen = "nie";
const zeigen = async () => { offenBeimZeichnen = heuteNotizOffen(); };
"""
        r = lauf(stubs, [block(start, "function heuteNotizOffen("), block(start, "async function heuteNotizSpeichern(")],
                 "await heuteNotizSpeichern(); return offenBeimZeichnen;")
        self.assertIsNone(r)

    def test_fokus_nur_zurueck_wenn_im_feld(self):
        """Nach dem Neuzeichnen holt die Notiz den Fokus nur zurück, wenn das Feld ihn vorher hatte."""
        start = lesen("seiten/start.js")
        stubs = """
let fokus = false, aktiv = null;
const feld = {value: "x", dataset: {datum: "d", gespeichert: ""}, focus() { fokus = true; }}, knopf = {}, form = {hidden: false};
const $ = s => s === "#hk-notiz-form" ? form : s === "#hk-notiz-knopf" ? knopf : s === "#hk-notiz-text" ? feld : {dataset: {}, replaceChildren() {}};
const document = {get activeElement() { return aktiv; }};
"""
        teile = [block(start, "function heuteNotizZeigen("), block(start, "function heuteNotizOffen("), block(start, "function heuteNotizWiederOeffnen(")]
        ablauf = "aktiv = %s; const o = heuteNotizOffen(); fokus = false; heuteNotizWiederOeffnen(o); return fokus;"
        self.assertFalse(lauf(stubs, teile, ablauf % "null"))
        self.assertTrue(lauf(stubs, teile, ablauf % "feld"))

    def test_wiedergeoeffnete_notiz_gilt_als_geaendert(self):
        """Das Neuzeichnen löscht dataset.geaendert; ohne neues Setzen fragt der Seitenwechsel nicht nach."""
        self.assertIn('$("#inhalt").dataset.geaendert = 1', block(lesen("seiten/start.js"), "function heuteNotizWiederOeffnen("))

    def test_feld_traegt_seinen_tag(self):
        self.assertIn('data-datum="${esc(t.datum)}"', block(lesen("seiten/start.js"), "function heuteNotizHtml("))


    def test_seitenstart_zaehlt_den_stand_der_uhr(self):
        """seiteStart setzt den Stand der Uhr: ohne Zählerschritt überschriebe ihn eine späte Antwort von stempelAuffrischen."""
        self.assertRegex(lesen("seiten/start.js"), r"stempelStandNr\+\+;\s*stempelDaten = st;")


if __name__ == "__main__":
    unittest.main()
