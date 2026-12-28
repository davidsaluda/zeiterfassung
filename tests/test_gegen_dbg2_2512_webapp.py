# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Durchgang 2, Web-App ohne Server, in echtem Chrome (Fehlersuche 25.12.2026).

(absturz) Ein Absturz des Rechenkerns lädt die Seite genau einmal neu, beim zweiten Mal binnen 30 s kommt die Meldung mit Knopf.
(harmlos) Eine abgelehnte Zusage im Arbeitsfaden und eine abgewiesene Anfrage laden nicht neu und lassen Eingaben stehen.
(abriss) Räumt der Browser die IndexedDB mitten im Betrieb, gehen auch gleichzeitige Speichervorgänge nicht verloren.
(sicherung) Sicherung laden und wiederherstellen kommt im Browser an; eine falsche Datei ändert nichts und verrät nichts.
(privat) Ohne IndexedDB (privates Fenster) erklärt die App es, statt zu hängen.
Bau, Dateiserver und Chrome-Steuerung kommen aus tests/test_gegen_starthaenger.py; Rot erwartet, solange eine Behebung fehlt."""
import concurrent.futures
import os
import shutil
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_starthaenger import GRUND, LAGER, TREIBER, _lauf, web_bauen  # noqa: E402

FAELLE = ("absturz", "harmlos", "abriss", "sicherung", "privat")
ANFANG = "const FAELLE = {"
HELFER = r"""
const faeden = [];                                           // Sitzungen der Arbeitsfäden (Rechenkern), der letzte ist der laufende
lauscher.push(m => { if (m.method === "Target.attachedToTarget" && m.params.targetInfo.type === "worker") faeden.push(m.params.sessionId); });
const imFaden = text => cdp("Runtime.evaluate", {expression: text, awaitPromise: true}, faeden.at(-1));
// Liest den Absturz-Merker (Zeitpunkt des letzten Neuladens) aus der Sitzung.
const absturzMerker = `Object.entries(sessionStorage).filter(([k]) => k.endsWith("ho_kern_absturz")).map(([, v]) => v)`;
// Öffnet die App und wartet auf die Übersicht, sonst Fehler mit Starttext.
async function starten() {
  await oeffnen();
  if (await bis(() => js(UEBERSICHT), 60000) === null) throw new Error("Die App startet nicht: " + await js(STARTTEXT));
}
// Speichert einen Tag mit 8:00 HO über die Schnittstelle.
const tagSetzen = datum => anfrage("PUT", "api/tag", {datum, ho: "8:00", dst: "", art: "", notiz: ""});
// Liefert die Daten der Tage mit HO im Februar 2027.
const tageLesen = () => js(`fetch("api/monat/2027/2").then(r => r.json()).then(m => m.tage.filter(t => t.ho && t.ho !== "00:00").map(t => t.datum))`);
// Wirft im Arbeitsfaden einen unbehandelten Fehler (Absturz des Rechenkerns).
const abstuerzen = () => imFaden(`setTimeout(() => { throw new Error("pruef-absturz"); }, 0)`);
"""
NEUE_FAELLE = ANFANG + r"""
  async absturz() {
    await starten();
    const vorher = await tagSetzen("2027-02-01");
    await js("window.__alt = true");
    await abstuerzen();
    const neuGeladen = await bis(() => js(UEBERSICHT), 60000) !== null;
    const merker = await js(absturzMerker);
    const tage = await tageLesen();
    await js("window.__zweites = true");
    await abstuerzen();
    await warte(3000);
    const nochDa = await js("window.__zweites === true");
    const meldung = await bis(() => js(NEU_LADEN_KNOPF), 10000) !== null;
    const fokus = await js(`!!document.activeElement?.closest("#start")`);   // Tastatur: der Knopf der Meldung hat den Fokus, nicht die Seite dahinter
    return {vorher, neuGeladen, merker, tage, nochDa, meldung, fokus, text: await js(STARTTEXT)};
  },
  async harmlos() {
    await starten();
    const vorher = await tagSetzen("2027-02-01");
    await js("window.__zeichen = true");
    await imFaden(`Promise.reject(new Error("pruef-harmlos"))`);
    const abgewiesen = await anfrage("PUT", "api/tag", {datum: "kein-datum"});
    await warte(2000);
    return {vorher, abgewiesen, nochDa: await js("window.__zeichen === true"), danach: await tagSetzen("2027-02-02"), merker: await js(absturzMerker)};
  },
  async abriss() {
    await starten();
    const vorher = await tagSetzen("2027-02-01");
    await cdp("Storage.clearDataForOrigin", {origin: ADRESSE.slice(0, -1), storageTypes: "indexeddb"}, seite);
    const tage = ["2027-02-02", "2027-02-03", "2027-02-04", "2027-02-05"];
    const status = await Promise.all(tage.map(tagSetzen));
    await oeffnen();
    const ms = await bis(() => js(UEBERSICHT), 60000);
    return {vorher, status, ms, tage: ms === null ? null : await tageLesen(), text: await js(STARTTEXT)};
  },
  async sicherung() {
    await starten();
    const vorher = await tagSetzen("2027-02-01");
    const daten = await js(`fetch("api/sicherung").then(r => r.arrayBuffer()).then(b => { let s = ""; const u = new Uint8Array(b); for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192)); return btoa(s); })`);
    await tagSetzen("2027-02-02");
    const senden = d => js(`fetch("api/sicherung/wiederherstellen", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({bestaetigt: true, daten: ${JSON.stringify(d)}})}).then(async r => ({status: r.status, text: await r.text()}))`);
    const falsch = await senden(Buffer.from("das ist keine Datenbank /Users/x/geheim.py").toString("base64"));
    const nachFalsch = await tageLesen();
    const echt = await senden(daten);
    await oeffnen();
    await bis(() => js(UEBERSICHT), 60000);
    return {vorher, groesse: (daten || "").length, falsch, nachFalsch, echt: echt && echt.status, tage: await tageLesen()};
  },
  async privat() {
    await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `Object.defineProperty(window, "indexedDB", {value: undefined})`}, seite);
    await oeffnen();
    const text = await bis(async () => (await js(STARTTEXT)).length > 0, 30000);
    return {text: await js(STARTTEXT), knopf: await js(`[...document.querySelectorAll("#start button")].length`), zeit: text};
  },
"""


def _treiber() -> str:
    """Der Treiber aus test_gegen_starthaenger mit den Fällen dieser Datei."""
    if ANFANG not in TREIBER:
        raise AssertionError("Treiber umgebaut: Anfang der Fälle fehlt")
    return TREIBER.replace(ANFANG, HELFER + NEUE_FAELLE, 1)


@unittest.skipIf(GRUND, GRUND)
class WebAppImBrowser(unittest.TestCase):
    """Absturz, Speicher-Abriss, Sicherung und privates Fenster der Web-App ohne Server in Chrome."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App einmal und spielt alle Fälle parallel durch."""
        ordner = tempfile.mkdtemp(prefix="pruef-dbg2-")
        try:
            web, treiber = os.path.join(ordner, "web"), os.path.join(ordner, "treiber.mjs")
            web_bauen.bauen(web, LAGER)
            with open(treiber, "w", encoding="utf-8") as f:
                f.write(_treiber())
            with concurrent.futures.ThreadPoolExecutor(len(FAELLE)) as pool:
                cls.ergebnis = dict(zip(FAELLE, pool.map(lambda fall: _lauf(treiber, web, fall), FAELLE)))
        finally:
            shutil.rmtree(ordner, ignore_errors=True)

    def _fall(self, name: str) -> dict:
        """Ergebnis des Falls; rot, wenn der Treiber selbst scheiterte."""
        e = self.ergebnis[name]
        self.assertNotIn("fehler", e, e)
        return e

    def test_absturz_laedt_einmal_neu_dann_meldung_mit_knopf(self):
        e = self._fall("absturz")
        self.assertEqual(e["vorher"], 200, e)
        self.assertTrue(e["neuGeladen"], e)
        self.assertEqual(len(e["merker"]), 1, e)
        self.assertEqual(e["tage"], ["2027-02-01"], e)         # nichts ging beim Neuladen verloren
        self.assertTrue(e["nochDa"], "zweiter Absturz binnen 30 s darf nicht neu laden")
        # Die Starttafel ist nach dem Start aus dem Dokument entfernt (start.js, tafel.remove()): halt() schriebe ins Leere, die Person sähe nichts.
        self.assertTrue(e["meldung"], "zweiter Absturz: Meldung mit Knopf fehlt sichtbar")
        self.assertIn("abgestürzt", e["text"], e)

    def test_absturzmeldung_nimmt_den_tastaturfokus(self):
        """Sonst bediente Enter oder Tab die Seite hinter der Meldung, und der Knopf „Neu laden“ läge am Ende der Tab-Reihenfolge."""
        self.assertTrue(self._fall("absturz")["fokus"], "Fokus liegt nicht auf der Starttafel")

    def test_harmlose_fehler_laden_nicht_neu(self):
        e = self._fall("harmlos")
        self.assertEqual(e["vorher"], 200, e)
        self.assertGreaterEqual(e["abgewiesen"], 400, e)
        self.assertLess(e["abgewiesen"], 500, e)
        self.assertTrue(e["nochDa"], e)
        self.assertEqual(e["merker"], [], e)
        self.assertEqual(e["danach"], 200, e)

    def test_geraeumte_indexeddb_verliert_gleichzeitiges_speichern_nicht(self):
        e = self._fall("abriss")
        self.assertEqual(e["vorher"], 200, e)
        self.assertEqual(e["status"], [200] * 4, e)
        self.assertEqual(e["tage"], ["2027-02-01", "2027-02-02", "2027-02-03", "2027-02-04", "2027-02-05"], e)

    def test_sicherung_laden_und_wiederherstellen(self):
        e = self._fall("sicherung")
        self.assertGreater(e["groesse"], 100, e)
        self.assertGreaterEqual(e["falsch"]["status"], 400, e)
        self.assertNotIn("geheim", e["falsch"]["text"], e)       # keine Eingabe und kein Pfad im Fehlertext
        self.assertNotIn("Traceback", e["falsch"]["text"], e)
        self.assertEqual(e["nachFalsch"], ["2027-02-01", "2027-02-02"], e)
        self.assertEqual(e["echt"], 200, e)
        self.assertEqual(e["tage"], ["2027-02-01"], e)

    def test_privates_fenster_ohne_indexeddb_erklaert_sich(self):
        e = self._fall("privat")
        self.assertIn("nicht ausführen", e["text"], e)
        self.assertNotIn("indexeddb", e["text"].lower(), e)     # keine Technik für die Person


if __name__ == "__main__":
    unittest.main()
