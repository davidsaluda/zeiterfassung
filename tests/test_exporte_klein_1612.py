# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abnahme 16.12.2026, Thema Exporte: Druckbild der Monatsseite und Vorschau „Alle erfassten Tage“."""
import json
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))

from webtext import block, lesen  # noqa: E402
from test_abfragen_0812 import _node  # noqa: E402
from test_uebersicht_anordnen import MIT_NODE  # noqa: E402

PDF = "api/monat/2026/12.pdf"
# Nicht in den Browser schicken: Die Web-App ohne Server hat vom Home-Bildschirm einen eigenen Speicher, im Browser fehlten die Daten.
APP_OHNE_TEILEN = "Dieses Gerät kann aus dieser Ansicht keine Dateien weitergeben. Speichern geht hier deshalb nicht."
# Mit Server liegen die Daten nach der Anmeldung auch im Browser vor, dort gibt es den Ausweg.
APP_OHNE_TEILEN_SERVER = APP_OHNE_TEILEN + " Öffne die Zeiterfassung dazu im Browser."


class MonatDruck(unittest.TestCase):
    """Der Link „Monatsübersicht als PDF“ zeigt eine Server-Adresse und gehört nicht aufs Papier."""

    def test_pdf_link_keindruck(self):
        self.assertIn('<a class="leise pdf keindruck" href="${pdf}">Monatsübersicht als PDF</a>', lesen("seiten/monat.js"))


@MIT_NODE
class PdfLinkInDerApp(unittest.TestCase):
    """Abnahme 17.12.2026 (iPhone, App vom Home-Bildschirm): „Monatsübersicht als PDF“ öffnete die Datei im App-Fenster ohne Weg zurück.
    Der Klick-Abfang in anlauf.js muss jeden Link auf api/… fangen, nicht nur Knöpfe (.btn), damit auch dieser Textlink teilt bzw. speichert."""

    def klick(self, href: str, klassen: list, teilen_an: bool, teilen_moeglich: bool = True, als_app: bool = True, plattform: str = "browser") -> dict:
        """Löst den Klick-Handler aus anlauf.js an einem Link mit href und klassen aus; Rückgabe: preventDefault gerufen und die Aufrufe von dateiTeilen, pdfKlick und toast.
        closest prüft den Selektor wirklich (Klassen und href-Anfang), damit ein Abfang nur für .btn den Textlink verfehlt."""
        stubs = (f"let handler; const PLATTFORM = {json.dumps(plattform)}, AUFRUFE = {{teilen: [], pdf: [], toast: []}}; const teilenAn = () => {json.dumps(teilen_an)}, "
                 f"teilenMoeglich = () => {json.dumps(teilen_moeglich)}, alsApp = () => {json.dumps(als_app)}, toast = m => {{ AUFRUFE.toast.push(m); }}, handGesichert = () => {{}}, "
                 "dateiTeilen = async u => { AUFRUFE.teilen.push(u); }, pdfKlick = async u => { AUFRUFE.pdf.push(u); }; "
                 "const document = {addEventListener: (art, f) => { handler = f; }};")
        link = (f"const a = {{id: '', klassen: {json.dumps(klassen)}, getAttribute: () => {json.dumps(href)}, "
                "closest(sel) { const m = /^a((?:\\.[\\w-]+)*)\\[href\\^='([^']+)'\\]$/.exec(sel); if (!m) throw new Error('Selektor ' + sel); "
                "const passt = m[1].split('.').filter(Boolean).every(k => this.klassen.includes(k)) && this.getAttribute().startsWith(m[2]); "
                "return passt ? this : null; }};")
        lauf = "let verhindert = false; await handler({target: a, preventDefault() { verhindert = true; }}); aus({verhindert, ...AUFRUFE});"
        return _node(stubs, re.search(r"^const MELDUNG_APP_OHNE_TEILEN = .*;$", lesen("grundlage.js"), re.M)[0],
                     re.search(r"^const MELDUNG_IM_BROWSER = .*;$", lesen("grundlage.js"), re.M)[0], block(lesen("anlauf.js"), 'document.addEventListener("click", async ev =>'), link, lauf)

    def test_textlink_teilt_in_der_app(self):
        self.assertEqual(self.klick(PDF, ["leise", "pdf", "keindruck"], True), {"verhindert": True, "teilen": [PDF], "pdf": [], "toast": []})

    def test_textlink_ohne_teilen_speichert(self):
        self.assertEqual(self.klick(PDF, ["leise", "pdf", "keindruck"], False, als_app=False), {"verhindert": True, "teilen": [], "pdf": [PDF], "toast": []})

    def test_seitenlink_bleibt_unberuehrt(self):
        self.assertEqual(self.klick("#/sicherung", [], True), {"verhindert": False, "teilen": [], "pdf": [], "toast": []})

    def test_pdf_in_der_app_ohne_teilen_meldet_browser(self):
        """App vom Home-Bildschirm ohne Web-Share: pdfSpeichern fiele auf location.href zurück und öffnete die PDF ohne Weg zurück."""
        self.assertEqual(self.klick(PDF, ["leise", "pdf", "keindruck"], True, teilen_moeglich=False),
                         {"verhindert": True, "teilen": [], "pdf": [], "toast": [APP_OHNE_TEILEN]})

    def test_server_in_der_app_ohne_teilen_nennt_browser(self):
        """Fassung mit Server (Server (Docker), Windows-Freigabe): im Browser liegen die Daten nach der Anmeldung vor, die Meldung nennt den Ausweg."""
        for plattform in ("server", "desktop"):
            self.assertEqual(self.klick(PDF, ["leise", "pdf", "keindruck"], True, teilen_moeglich=False, plattform=plattform),
                             {"verhindert": True, "teilen": [], "pdf": [], "toast": [APP_OHNE_TEILEN_SERVER]})

    def test_pdf_ohne_app_ohne_teilen_speichert(self):
        """Browser ohne Web-Share (außerhalb der App vom Home-Bildschirm): die PDF geht an pdfKlick, keine Meldung."""
        self.assertEqual(self.klick(PDF, ["leise", "pdf", "keindruck"], False, teilen_moeglich=False, als_app=False),
                         {"verhindert": True, "teilen": [], "pdf": [PDF], "toast": []})

    def test_monatslink_zeigt_auf_api(self):
        self.assertIn("const pdf = `api/monat/${jahr}/${monat}.pdf`", lesen("seiten/monat.js"))


class AlleVorschau(unittest.TestCase):
    """Arbeitstage (Art "") zeigen in der Vorschau „Arbeitstag“ wie die Suche, nicht „–“."""

    def test_arbeitstag_statt_strich(self):
        quelle = lesen("seiten/export.js")
        funktion = re.search(r"function alleVorschau\(tage\) \{.*?\n\}\n", quelle, re.S)[0]
        konstanten = "".join(re.findall(r"^const EXPORT_[A-Z_]+ = [^;]+;", quelle, re.M))
        stubs = ('const ARTEN = {"": "–", urlaub: "Erholungsurlaub"}, de = d => d, zeitText = m => String(m), '
                 'vorschauTabelle = (k, z) => JSON.stringify(z);')
        tage = json.dumps([{"datum": "2026-03-02", "art": "", "ho_minuten": 60, "dienststelle_minuten": 0},
                           {"datum": "2026-03-03", "art": "urlaub", "ho_minuten": 0, "dienststelle_minuten": 0}])
        lauf = subprocess.run(["node", "-e", stubs + konstanten + funktion + f"console.log(alleVorschau({tage}))"],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        zeilen = json.loads(lauf.stdout)
        self.assertEqual([z[1] for z in zeilen], ["Arbeitstag", "Erholungsurlaub"])


if __name__ == "__main__":
    unittest.main()
