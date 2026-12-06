# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Fehlerzustände (Debugging 29.11.2026): Lade-, Leer- und Fehlerzustände sichtbar, Eingaben gehen bei Fehlern nicht verloren."""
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
NICHT_BEREIT_STATUS = 503                                    # zeigt „Neu laden“: verwürfe hier die Änderung, die nur im Arbeitsspeicher steht


def antwort_bei_vollem_speicher(methode: str) -> dict:
    """Führt beantworten() aus kern.js mit node aus; das Festschreiben in den Browser-Speicher (syncfs) schlägt fehl wie bei vollem Speicher.
    Liefert Status und Inhalt der Antwort an die Seite, oder {"geworfen": Text}, wenn beantworten() wirft."""
    prog = "\n".join([
        'const py = {FS: {syncfs: (laden, fertig) => fertig(new DOMException("voll", "QuotaExceededError"))}};',
        'const anfrage = () => ({toJs: () => [200, [["Content-Type", "application/json"]], new TextEncoder().encode("{}")], destroy() {}});',
        *(js_auszug(KERN, n) for n in ("SPEICHER_VOLL", "SPEICHER_VOLL_STATUS", "dateisystemSichern", "speicherVoll", "beantworten")),
        f'beantworten({{methode: "{methode}", pfad: "/tag"}}).then(a => console.log(JSON.stringify({{status: a.status, kopf: a.kopf,'
        ' inhalt: JSON.parse(new TextDecoder().decode(a.koerper))})), e => console.log(JSON.stringify({geworfen: String(e)})));'])
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class SpeicherVollWebApp(unittest.TestCase):
    """Web-App ohne Server: Ist der Speicher des Browsers voll, meldet das Speichern es klar, statt „nicht bereit, neu laden“."""

    def test_schreiben_meldet_vollen_speicher(self):
        a = antwort_bei_vollem_speicher("PUT")
        self.assertNotIn("geworfen", a)                       # sonst macht sw.js daraus 503 „Die App ist nicht bereit. Bitte die Seite neu laden.“
        self.assertNotEqual(a["status"], NICHT_BEREIT_STATUS)
        self.assertGreaterEqual(a["status"], 400)
        self.assertIn("Speicher", a["inhalt"]["fehler"])
        self.assertNotIn("neu laden", a["inhalt"]["fehler"])  # Neuladen verwürfe die Änderung
        self.assertNotIn("QuotaExceeded", a["inhalt"]["fehler"])   # keine Technik im Text
        self.assertIn(["Content-Type", "application/json; charset=utf-8"], a["kopf"])

    def test_lesen_braucht_den_speicher_nicht(self):
        self.assertEqual(antwort_bei_vollem_speicher("GET")["status"], 200)


def fehler_knoepfe(seite: str, status: int, anmelden: bool = False) -> str:
    """Knöpfe der Fehlerseite (fehlerKnoepfe aus grundlage.js, mit node) für die Seite seite und den Status der Antwort."""
    prog = "\n".join([*(js_auszug(GRUNDLAGE, n) for n in ("esc", "kl", "NICHT_BEREIT_STATUS", "neuLadenKnopf", "fehlerKnoepfe")),
                      f"console.log(JSON.stringify(fehlerKnoepfe({{status: {status}, anmelden: {json.dumps(anmelden)}}}, {json.dumps(seite)})));"])
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FehlerseiteOhneSackgasse(unittest.TestCase):
    """Scheitert das Laden einer Seite (500, keine Verbindung ohne gemerkte Fassung), führt immer ein Knopf weiter."""

    def test_uebersicht_bietet_neu_versuchen(self):
        k = fehler_knoepfe("start", 500)
        self.assertIn('data-klick="zeigen"', k)               # „Zur Übersicht“ auf der Übersicht selbst ändert die Adresse nicht und tut nichts
        self.assertNotIn('href="#/start"', k)

    def test_andere_seite_neu_versuchen_und_zur_uebersicht(self):
        k = fehler_knoepfe("monat", 500)
        self.assertIn('data-klick="zeigen"', k)
        self.assertIn('href="#/start"', k)

    def test_nicht_bereit_nur_neu_laden(self):
        k = fehler_knoepfe("start", 503)
        self.assertIn('data-klick="neuLaden"', k)
        self.assertNotIn('data-klick="zeigen"', k)            # ein neuer Versuch hilft nicht, wenn der Rechenkern hängt

    def test_abgelaufene_anmeldung_fuehrt_zur_anmeldung(self):
        k = fehler_knoepfe("start", 401, anmelden=True)
        self.assertIn('data-klick="neuLaden"', k)            # neu laden: ohne Sitzung leitet der Anmeldedienst zur Anmeldeseite
        self.assertIn(">Anmelden<", k)
        self.assertNotIn('data-klick="zeigen"', k)            # ein neuer Versuch ohne Sitzung scheiterte wieder


class AnmeldungAbgelaufenErkannt(unittest.TestCase):
    """api() merkt eine 401 des Anmeldedienstes (Kopf „anmeldung“), damit die Fehlerseite zur Anmeldung führt."""

    def test_api_kennzeichnet_die_401_des_anmeldedienstes(self):
        api = js_auszug(GRUNDLAGE, "api")
        self.assertIn('r.status === 401 && [KOPF_DIENST, KOPF_DIENST_ALT].some(k => r.headers.get(k) === DIENST_ANMELDUNG)', api)
        self.assertIn('const KOPF_DIENST = "X-Zeiterfassung-Anmeldedienst", KOPF_DIENST_ALT = "X-Zeiterfassung-Pfoertner", DIENST_ANMELDUNG = "anmeldung";',
                      GRUNDLAGE)


if __name__ == "__main__":
    unittest.main()
