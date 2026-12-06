# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu den Fehlerzuständen (Debugging 29.11.2026), unabhängig vom Team geschrieben.

Prüft das Verhalten (mit node ausgeführt), nicht den Quelltext: api() bei 401/403/500/ohne Verbindung,
die Knöpfe der Fehlerseite und die Antwort der Web-App, wenn der Browser-Speicher voll ist."""
import json
import os
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_webapp import js_auszug  # noqa: E402
from webtext import lesen  # noqa: E402

KERN = lesen("mobil/web/kern.js", os.path.join(HIER, ".."))
GRUNDLAGE = lesen("grundlage.js")
KOPF_NEU, KOPF_ALT = "X-Zeiterfassung-Anmeldedienst", "X-Zeiterfassung-Pfoertner"   # neuer Anmeldedienst schickt beide, ein alter nur KOPF_ALT
NICHT_BEREIT_STATUS = 503


def node(prog: str) -> dict:
    """Führt das JavaScript prog mit node aus und liefert die eine JSON-Zeile, die es ausgibt."""
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def api_fehler(status: int, kopf: dict | None = None, koerper: str = "{}", ohne_netz: bool = False) -> dict:
    """Ruft api("PUT", "/tag") aus grundlage.js mit einer gestellten Antwort (Status, Köpfe, Körper) oder einem scheiternden fetch auf.
    Liefert den geworfenen Fehler als {meldung, status, anmelden, ohneNetz, offen} (offen = SCHREIBEN_OFFEN danach) oder {ok: true}."""
    holen = ('async () => { throw new TypeError("Failed to fetch"); }' if ohne_netz else
             f'async () => new Response({json.dumps(koerper)}, {{status: {status}, headers: {json.dumps(kopf or {})}}})')
    prog = "\n".join([
        'let ADMIN = false, BENUTZER = "", GELADEN = "", NEUE_VERSION = false, SCHREIBEN_OFFEN = 0;',
        'const abmeldenKnopf = () => {}, neueVersionMelden = () => {}, syncBald = () => {}, fehlerMerken = () => {};   // fehlerMerken: Fehlerprotokoll (eigene Tests)',
        f'globalThis.fetch = {holen};',
        *(js_auszug(GRUNDLAGE, n) for n in ("KEINE_VERBINDUNG", "KOPF_DIENST", "FEHLER_SPEICHER", "NICHT_BEREIT_STATUS", "api")),
        'api("PUT", "/tag", {a: 1}).then(() => console.log(JSON.stringify({ok: true})), e => console.log(JSON.stringify('
        '{meldung: e.message, status: e.status ?? null, anmelden: !!e.anmelden, ohneNetz: !!e.ohneNetz, offen: SCHREIBEN_OFFEN})));'])
    return node(prog)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ApiErkenntAbgelaufeneAnmeldung(unittest.TestCase):
    """Nur eine 401 des Anmeldedienstes mit Grund „anmeldung“ führt auf der Fehlerseite zur Anmeldung."""

    def test_401_des_neuen_dienstes_fuehrt_zur_anmeldung(self):
        self.assertTrue(api_fehler(401, {KOPF_NEU: "anmeldung", KOPF_ALT: "anmeldung"})["anmelden"])

    def test_401_eines_alten_dienstes_nur_mit_altem_kopf_fuehrt_zur_anmeldung(self):
        # Der alte Anmeldedienst schickt nur KOPF_ALT; sicherung.py erkennt ihn ebenfalls (ANMELDEDIENST_KOEPFE)
        self.assertTrue(api_fehler(401, {KOPF_ALT: "anmeldung"})["anmelden"])

    def test_401_mit_ungueltigem_geraet_fuehrt_nicht_zur_anmeldung(self):
        self.assertFalse(api_fehler(401, {KOPF_NEU: "geraet-ungueltig", KOPF_ALT: "geraet-ungueltig"})["anmelden"])

    def test_401_ohne_kopf_des_dienstes_fuehrt_nicht_zur_anmeldung(self):
        self.assertFalse(api_fehler(401, {}, '{"fehler": "Nicht angemeldet"}')["anmelden"])

    def test_403_mit_kopf_anmeldung_fuehrt_nicht_zur_anmeldung(self):
        self.assertFalse(api_fehler(403, {KOPF_NEU: "anmeldung"})["anmelden"])

    def test_wert_des_kopfs_muss_genau_stimmen(self):
        self.assertFalse(api_fehler(401, {KOPF_NEU: "anmeldung-x"})["anmelden"])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ApiFehlerOhneTechnik(unittest.TestCase):
    """Fehler der Schnittstelle kommen als kurze deutsche Meldung, ohne Technik, und lassen keinen Schreibzähler hängen."""

    def test_500_mit_meldung_des_servers(self):
        f = api_fehler(500, {}, '{"fehler": "Speichern fehlgeschlagen."}')
        self.assertEqual((f["meldung"], f["status"], f["anmelden"]), ("Speichern fehlgeschlagen.", 500, False))

    def test_500_ohne_json_koerper_zeigt_nur_den_status(self):
        f = api_fehler(500, {}, "<html>Traceback (most recent call last)</html>")
        self.assertEqual(f["meldung"], "Fehler 500")         # der rohe Körper (Traceback, HTML) kommt nie in die Meldung

    def test_ohne_verbindung_deutsche_meldung_statt_failed_to_fetch(self):
        f = api_fehler(0, ohne_netz=True)
        self.assertTrue(f["ohneNetz"])
        self.assertNotIn("Failed", f["meldung"])
        self.assertIn("nicht gespeichert", f["meldung"])

    def test_schreibzaehler_steht_nach_fehlern_wieder_auf_null(self):
        self.assertEqual(api_fehler(0, ohne_netz=True)["offen"], 0)
        self.assertEqual(api_fehler(500)["offen"], 0)


def fehler_knoepfe(seite: str, fehler: dict) -> str:
    """Knöpfe der Fehlerseite (fehlerKnoepfe aus grundlage.js, mit node) für die Seite seite und den Fehler fehler."""
    prog = "\n".join([*(js_auszug(GRUNDLAGE, n) for n in ("esc", "kl", "NICHT_BEREIT_STATUS", "neuLadenKnopf", "fehlerKnoepfe")),
                      f"console.log(JSON.stringify(fehlerKnoepfe({json.dumps(fehler)}, {json.dumps(seite)})));"])
    return node(prog)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FehlerseiteFuehrtWeiter(unittest.TestCase):
    """Jede Fehlerseite hat genau einen Weg weiter und, außer auf der Übersicht, den Link zur Übersicht."""

    def test_ohne_verbindung_ohne_status_bietet_neu_versuchen(self):
        k = fehler_knoepfe("monat", {"ohneNetz": True})
        self.assertIn('data-klick="zeigen"', k)
        self.assertIn('href="#/start"', k)

    def test_anmeldung_abgelaufen_auf_anderer_seite_mit_link_zur_uebersicht(self):
        k = fehler_knoepfe("jahr", {"status": 401, "anmelden": True})
        self.assertIn(">Anmelden<", k)
        self.assertIn('href="#/start"', k)
        self.assertNotIn('data-klick="zeigen"', k)

    def test_401_ohne_anmeldedienst_bietet_neu_versuchen_statt_anmelden(self):
        k = fehler_knoepfe("start", {"status": 401, "anmelden": False})
        self.assertNotIn(">Anmelden<", k)
        self.assertIn('data-klick="zeigen"', k)

    def test_genau_ein_knopf_vor_dem_link(self):
        for fehler in ({"status": 500}, {"status": 503}, {"status": 401, "anmelden": True}, {"ohneNetz": True}):
            with self.subTest(fehler=fehler):
                self.assertEqual(fehler_knoepfe("start", fehler).count("<button"), 1)


def antwort_kern(methode: str, festschreiben_scheitert: bool, status_python: int = 200) -> dict:
    """Führt beantworten() aus kern.js mit node aus; Python antwortet mit status_python, das Festschreiben (syncfs) gelingt oder scheitert.
    Liefert {status, inhalt} der Antwort an die Seite oder {geworfen: Text}."""
    syncfs = ('(laden, fertig) => fertig(new DOMException("quota", "QuotaExceededError"))' if festschreiben_scheitert
              else '(laden, fertig) => fertig(null)')
    prog = "\n".join([
        'console.error = () => {};',
        f'const py = {{FS: {{syncfs: {syncfs}}}}};',
        f'const anfrage = () => ({{toJs: () => [{status_python}, [["Content-Type", "application/json"]], new TextEncoder().encode(\'{{"x": 1}}\')], destroy() {{}}}});',
        *(js_auszug(KERN, n) for n in ("SPEICHER_VOLL", "SPEICHER_VOLL_STATUS", "dateisystemSichern", "speicherVoll", "beantworten")),
        f'beantworten({{methode: "{methode}", pfad: "/tag"}}).then(a => console.log(JSON.stringify({{status: a.status,'
        ' inhalt: JSON.parse(new TextDecoder().decode(a.koerper))})), e => console.log(JSON.stringify({geworfen: String(e)})));'])
    return node(prog)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class WebAppSpeicherVoll(unittest.TestCase):
    """Web-App ohne Server: Jeder Schreibzugriff meldet einen vollen Browser-Speicher klar; gelingt das Festschreiben, bleibt die Antwort unverändert."""

    def test_jeder_schreibzugriff_meldet_vollen_speicher(self):
        for methode in ("PUT", "POST", "DELETE"):
            with self.subTest(methode=methode):
                a = antwort_kern(methode, festschreiben_scheitert=True)
                self.assertNotIn("geworfen", a)
                self.assertNotEqual(a["status"], NICHT_BEREIT_STATUS)
                self.assertGreaterEqual(a["status"], 400)

    def test_meldung_ohne_technik(self):
        text = antwort_kern("PUT", festschreiben_scheitert=True)["inhalt"]["fehler"]
        for technik in ("Quota", "DOMException", "syncfs", "IndexedDB", "Error"):
            self.assertNotIn(technik, text)

    def test_gelungenes_festschreiben_laesst_die_antwort_von_python_stehen(self):
        self.assertEqual(antwort_kern("PUT", festschreiben_scheitert=False), {"status": 200, "inhalt": {"x": 1}})

    def test_ablehnung_von_python_bleibt_ablehnung(self):
        self.assertEqual(antwort_kern("PUT", festschreiben_scheitert=False, status_python=400)["status"], 400)

    def test_lesen_bei_vollem_speicher_unveraendert(self):
        self.assertEqual(antwort_kern("GET", festschreiben_scheitert=True), {"status": 200, "inhalt": {"x": 1}})


if __name__ == "__main__":
    unittest.main()
