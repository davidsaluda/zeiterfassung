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
        'const py = {FS: {syncfs: (laden, fertig) => fertig(new DOMException("voll", "QuotaExceededError")), filesystems: {IDBFS: {quit() {}}}}};',
        'const anfrage = () => ({toJs: () => [200, [["Content-Type", "application/json"]], new TextEncoder().encode("{}")], destroy() {}});',
        "const self = {}; let githubOkBis = 0;",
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
    prog = "\n".join([*(js_auszug(GRUNDLAGE, n) for n in ("esc", "kl", "NAME_START", "NICHT_BEREIT_STATUS", "neuLadenKnopf", "fehlerKnoepfe")),
                      f"console.log(JSON.stringify(fehlerKnoepfe({{status: {status}, anmelden: {json.dumps(anmelden)}}}, {json.dumps(seite)})));"])
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FehlerseiteOhneSackgasse(unittest.TestCase):
    """Scheitert das Laden einer Seite (500, keine Verbindung ohne gemerkte Fassung), führt immer ein Knopf weiter."""

    def test_uebersicht_bietet_neu_versuchen(self):
        k = fehler_knoepfe("start", 500)
        self.assertIn('data-klick="zeigen"', k)               # „Zum Live-Stand“ auf dem Live-Stand selbst ändert die Adresse nicht und tut nichts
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
        self.assertIn('r.status === 401 && r.headers.get(KOPF_DIENST) === DIENST_ANMELDUNG', api)
        self.assertIn('const KOPF_DIENST = "X-Zeiterfassung-Anmeldedienst", DIENST_ANMELDUNG = "anmeldung";', GRUNDLAGE)


def seiten_fehler_text(fehler_js: str) -> dict:
    """Text der Fehlerseite (seitenFehlerText aus grundlage.js, mit node) für das Fehlerobjekt fehler_js; dazu, ob die Konsole etwas bekam."""
    prog = "\n".join(["let konsole = 0; console.error = () => { konsole++; };",
                      *(js_auszug(GRUNDLAGE, n) for n in ("FEHLER_SEITE_TEXT", "seitenFehlerText")),
                      f"const t = seitenFehlerText({fehler_js}); console.log(JSON.stringify({{text: t, konsole}}));"])
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FehlerseiteOhneInterneMeldung(unittest.TestCase):
    """Programmfehler beim Zeichnen zeigen einen festen Text; die technische Meldung geht nur in die Konsole."""

    def test_programmfehler_zeigt_festen_text(self):
        a = seiten_fehler_text('new TypeError("Cannot read properties of undefined (reading \'x\')")')
        self.assertEqual(a["text"], "Die Seite ließ sich gerade nicht anzeigen. Bitte „Neu versuchen“ tippen.")
        self.assertEqual(a["konsole"], 1)

    def test_meldung_des_dienstes_bleibt(self):
        a = seiten_fehler_text('Object.assign(new Error("Datum fehlt."), {status: 400})')
        self.assertEqual(a["text"], "Datum fehlt.")

    def test_ohne_verbindung_bleibt(self):
        a = seiten_fehler_text('Object.assign(new Error("Keine Verbindung."), {ohneNetz: true})')
        self.assertEqual(a["text"], "Keine Verbindung.")

    def test_fehlerseite_nutzt_den_text(self):
        self.assertIn("meldung(seitenFehlerText(e))", js_auszug(GRUNDLAGE, "zeigen"))


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class FehlerseiteMitUeberschrift(unittest.TestCase):
    """Die Fehlerseite trägt eine h2 (für Screenreader): Die Spalte #tag-daneben mit ungesicherten Eingaben bleibt bei einem Programmfehler
    stehen, ihre h3 mit dem Datum folgt sonst direkt auf die h1 (Design-Befund tag/fehler-zeichnen 16.12.2026)."""

    def test_titel_ist_h2_nur_fuer_screenreader(self):
        prog = "\n".join([js_auszug(GRUNDLAGE, n) for n in ("FEHLER_SEITE_TITEL", "fehlerTitel")] + ["console.log(JSON.stringify(fehlerTitel()));"])
        html = json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        self.assertEqual(html, '<h2 class="sr">Seite nicht angezeigt</h2>')

    def test_fehlerseite_beginnt_mit_titel(self):
        self.assertIn("reiterHuelle(fehlerTitel() + meldung(seitenFehlerText(e))", js_auszug(GRUNDLAGE, "zeigen"))


class NotizFelderBegrenzt(unittest.TestCase):
    """Anmerkung am Live-Stand und im Tagblatt: höchstens so viele Zeichen, wie der Dienst speichert (regeln.NOTIZ_MAX)."""

    def test_konstante_wie_im_dienst(self):
        sys.path.insert(0, os.path.join(HIER, "..", "app"))
        from kern import regeln
        self.assertIn(f"const NOTIZ_MAX = {regeln.NOTIZ_MAX};", GRUNDLAGE)

    def test_felder_haben_maxlength(self):
        self.assertRegex(lesen("seiten/start.js"), r'id="hk-notiz-text"[^>]*maxlength="\$\{NOTIZ_MAX\}"')
        self.assertRegex(lesen("bausteine/tagblatt.js"), r'id="e-notiz"[^>]*maxlength="\$\{NOTIZ_MAX\}"')


if __name__ == "__main__":
    unittest.main()
