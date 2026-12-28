# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Web-App ohne Server in echtem Chrome: Speicher des Browsers voll oder vom Browser geräumt (Fehlersuche 25.12.2026).

(geraeumt) Der Browser räumt den Speicher, während die App offen ist, und schließt dabei die Verbindung zur IndexedDB (am iPhone reißt sie auch nach
    der Rückkehr aus dem Hintergrund ab): Die nächste Änderung wird trotzdem dauerhaft gespeichert, samt allem davor.
(voll) Folgestart bei vollem Speicher, an dem schon beim Start etwas festzuschreiben ist (Tagessicherung): Die App startet, die Einträge lassen sich
    lesen und sichern; erst das Speichern meldet den vollen Speicher.
Bau, Dateiserver und Chrome-Steuerung kommen aus tests/test_gegen_starthaenger.py."""
import concurrent.futures
import os
import shutil
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_gegen_starthaenger import GRUND, LAGER, TREIBER, _lauf, web_bauen  # noqa: E402

FAELLE = ("geraeumt", "voll")
ANFANG = "const FAELLE = {"
NEUE_FAELLE = ANFANG + r"""
  async geraeumt() {
    await starten();
    const vorher = await tagSetzen("2027-02-01");
    await cdp("Storage.clearDataForOrigin", {origin: ADRESSE.slice(0, -1), storageTypes: "indexeddb"}, seite);
    await warte(500);
    const danach = await tagSetzen("2027-02-02");
    await starten();
    return {vorher, danach, tage: await tageLesen()};
  },
  async voll() {
    await starten();
    const vorher = await tagSetzen("2027-02-01");
    await cdp("Storage.overrideQuotaForOrigin", {origin: ADRESSE.slice(0, -1), quotaSize: 1000}, seite);
    await warte(31000);                                       // Chrome merkt sich den freien Platz 30 s
    await oeffnen();
    const ms = await bis(() => js(UEBERSICHT), 30000);
    return {vorher, ms, text: await js(STARTTEXT), tage: ms === null ? null : await tageLesen(), speichern: ms === null ? null : await tagSetzen("2027-02-02")};
  },"""
HELFER = r"""
// Öffnet die App und wartet auf die Übersicht.
async function starten() {
  await oeffnen();
  if (await bis(() => js(UEBERSICHT), 60000) === null) throw new Error("Die App startet nicht: " + await js(STARTTEXT));
}
const tagSetzen = datum => anfrage("PUT", "api/tag", {datum, ho: "8:00", dst: "", art: "", notiz: ""});
// Die Tage mit Homeoffice-Zeit im Februar 2027.
const tageLesen = () => js(`fetch("api/monat/2027/2").then(r => r.json()).then(m => m.tage.filter(t => t.ho && t.ho !== "00:00").map(t => t.datum))`);
"""


def _treiber() -> str:
    """Der Treiber aus test_gegen_starthaenger mit den Fällen dieser Datei."""
    if ANFANG not in TREIBER:
        raise AssertionError("Treiber umgebaut: Anfang der Fälle fehlt")
    return TREIBER.replace(ANFANG, HELFER + NEUE_FAELLE, 1)


@unittest.skipIf(GRUND, GRUND)
class SpeicherDesBrowsers(unittest.TestCase):
    """Räumen und Vollaufen des Browser-Speichers kosten keine Einträge und sperren niemanden aus."""

    @classmethod
    def setUpClass(cls):
        """Baut die Web-App einmal und spielt alle Fälle parallel durch."""
        ordner = tempfile.mkdtemp(prefix="pruef-speicher-")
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
        """Ergebnis des Falls; rot, wenn der Treiber scheiterte oder schon das erste Speichern nicht gelang."""
        e = self.ergebnis[name]
        self.assertNotIn("fehler", e, e)
        self.assertEqual(e["vorher"], 200, e)
        return e

    def test_geraeumter_speicher_verliert_keine_eintraege(self):
        e = self._fall("geraeumt")
        self.assertEqual(e["danach"], 200, e)
        self.assertEqual(e["tage"], ["2027-02-01", "2027-02-02"], e)

    def test_voller_speicher_sperrt_niemanden_aus(self):
        e = self._fall("voll")
        self.assertIsNotNone(e["ms"], e)
        self.assertEqual(e["tage"], ["2027-02-01"], e)
        self.assertEqual(e["speichern"], 507, e)


if __name__ == "__main__":
    unittest.main()
