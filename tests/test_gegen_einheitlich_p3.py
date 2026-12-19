# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Paket P3 der Design-Einheitlichkeit (26.11.2026), unabhängig vom Bauteam geschrieben.

Abnahme-Punkte als Verhalten: Beschriftung jedes Felds (label for, aria-label oder aria-labelledby), Karten als Abschnitt mit eindeutigem Titel,
Tabellen mit Kopf auf Export und Monatsnachweis, Export-Downloads erreichbar, gemeinsame Zeitraum-Wahl ohne Verlust der anderen Wahl,
Monatsnachweis: Fehler am Feld (formFehler mit dem Feld), Eingabe bleibt bei Fehler stehen, Name bleibt beim Neuzeichnen im selben Monat.
Die Seiten laufen in Node mit erfundenen Antworten der API (keine Datenbank)."""
import os
import re
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_ui_abwesenheit import krank_antwort, node, urlaub_antwort  # noqa: E402
from test_ui_auswertung import STEUER, export_api, nachweis_api  # noqa: E402
from test_ui_auswertung import node as node_a  # noqa: E402

# Kleine DOM-Hülle für die Speicherwege des Monatsnachweises: Fehlerkasten, formFehler merkt sich Kasten, Text und Feld, Fokus wird gemerkt.
DOM = ("const BOX = {innerHTML: '', id: 'mn-u-fehler'}; let FEHLER = null, FOKUS = null;"
       "globalThis.$ = s => s === '#mn-u-fehler' ? BOX : null;"
       "globalThis.formFehler = (b, t, o) => { FEHLER = [b.id, t, o.feld && o.feld.id]; };"
       "globalThis.document = {querySelectorAll: () => [], getElementById: id => ({focus() { FOKUS = id; }})};")


def felder_ohne_namen(html: str) -> list:
    """Eingaben und Auswahllisten, die weder label for noch aria-label noch aria-labelledby haben (versteckte ausgenommen, z. B. das Datumsfeld hinter dem Kalender-Knopf des Kopfs)."""
    fuer = set(re.findall(r'<label for="([^"]+)"', html))
    fehlt = []
    for tag in re.findall(r"<(?:input|select|textarea)\b[^>]*>", html):
        if 'type="hidden"' in tag or 'aria-hidden="true"' in tag or "aria-label=" in tag or "aria-labelledby=" in tag:
            continue
        kennung = re.search(r'\bid="([^"]+)"', tag)
        if not kennung or kennung[1] not in fuer:
            fehlt.append(tag[:100])
    return fehlt


def abschnitte_ok(test: unittest.TestCase, html: str):
    """Keine Karte mit h2 als div; jede section mit aria-labelledby zeigt auf ein vorhandenes Element; Kennungen auf der Seite eindeutig."""
    test.assertNotRegex(html, r'<div class="card[^"]*"[^>]*>\s*<h2')
    for ziel in re.findall(r'<section class="card[^"]*"[^>]*aria-labelledby="([^"]+)"', html):
        test.assertIn(f'id="{ziel}"', html, ziel)
    ids = re.findall(r'\bid="([^"]+)"', html)
    test.assertEqual(sorted(i for i in set(ids) if ids.count(i) > 1), [])


def tabellen_mit_kopf(test: unittest.TestCase, html: str):
    """Mindestens eine Tabelle; jede mit thead, jedes th mit scope."""
    tabs = re.findall(r"<table.*?</table>", html, re.S)
    test.assertTrue(tabs)
    for t in tabs:
        test.assertIn("<thead>", t)
        test.assertNotRegex(t, r"<th(?![^>]*scope=)[ >]")


def export_seite(wahl: str = "null", **mehr) -> str:
    """HTML der Export-Seite; wahl ist die vorherige exportWahl als JS."""
    return node_a("seiten/export.js", f"(exportWahl = {wahl}, seiteExport())", {**export_api(), **mehr})


def nachweis(hash_="#/monatsnachweis", api=None) -> str:
    """HTML des Monatsnachweises November 2026."""
    return node_a("seiten/monatsnachweis.js", "seiteMonatsnachweis()", api or nachweis_api(), hash_=hash_)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Beschriftung(unittest.TestCase):
    """Jedes Feld der P3-Seiten hat einen Namen für Screenreader, über label for, aria-label oder aria-labelledby."""

    def test_export(self):
        self.assertEqual(felder_ohne_namen(export_seite()), [])

    def test_monatsnachweis(self):
        self.assertEqual(felder_ohne_namen(nachweis()), [])

    def test_monatsnachweis_mit_zweiter_unterschrift_und_eigenem_datum(self):
        html = nachweis(api=nachweis_api(gemerkt={"zweite": "1"}))
        self.assertIn('id="mn-u-vorgesetzt"', html)
        self.assertEqual(felder_ohne_namen(html), [])

    def test_urlaub_beide_ansichten(self):
        for ansicht in ("einfach", "erweitert"):
            html = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort()}, vorher=f"speicher.l = () => '{ansicht}';")
            self.assertEqual(felder_ohne_namen(html), [], ansicht)

    def test_konto_label_zeigt_auf_vorhandenes_feld(self):
        """Das Etikett „Herkunftsjahr“ gehört zum Zahlenfeld des Steppers (gleiche Kennung), nicht nur zum Text."""
        html = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort()}, vorher="speicher.l = () => 'erweitert';")
        js = webtext.lesen("seiten/urlaub.js")
        self.assertIn('<input id="${id}" type="number"', webtext.lesen("darstellung.js"))   # stepper trägt die Kennung am Zahlenfeld
        for kennung in ("k-jahr", "k-tage"):
            self.assertIn(f'<label for="{kennung}">', html)
            self.assertIn(f'stepper("{kennung}"', js)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Abschnitte(unittest.TestCase):
    """Karten sind section mit Titel; Kennungen eindeutig, auch wenn mehrere Karten auf einer Seite stehen."""

    def test_export(self):
        abschnitte_ok(self, export_seite())

    def test_export_leer(self):
        html = node_a("seiten/export.js", "seiteExport()", {"GET /zeitraeume": {"monate": []}})
        abschnitte_ok(self, html)
        self.assertIn('aria-labelledby="ex-leer-t"', html)
        self.assertNotIn("<select", html)

    def test_monatsnachweis(self):
        abschnitte_ok(self, nachweis())

    def test_monatsnachweis_leer_behaelt_kopf(self):
        """Monat ohne Eintrag: Leerzustand, aber Blättern bleibt möglich (kein Sackgasse)."""
        html = nachweis("#/monatsnachweis/2026/10", api={**nachweis_api(), "GET /monatsnachweis/2026/10": nachweis_api()["GET /monatsnachweis/2026/11"]})
        self.assertIn("Noch keine Einträge in diesem Monat.", html)
        self.assertIn('aria-label="Vorheriger Monat"', html)
        self.assertIn('href="#/monat/2026/10"', html)

    def test_urlaub_erweitert_mit_familientagen(self):
        html = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(familientage_aktiv=True)}, vorher="speicher.l = () => 'erweitert';")
        abschnitte_ok(self, html)

    def test_urlaub_einfach_mit_familientagen(self):
        html = node("seiten/urlaub.js", "urlaubKarten()", {"GET /urlaub/2026": urlaub_antwort(familientage_aktiv=True)}, vorher="speicher.l = () => 'einfach';")
        abschnitte_ok(self, html)
        self.assertIn('<div class="gitter paar">', html)

    def test_krank(self):
        abschnitte_ok(self, node("seiten/krank.js", "seiteKrank()", {"GET /krank/2026": krank_antwort(kranktage=2)}))

    def test_steuer(self):
        abschnitte_ok(self, node_a("seiten/steuer.js", "seiteSteuer()", {"GET /steuer/2026": STEUER}))

    def test_spielraum_karte_titel_passt(self):
        """HO-Spielraum: die Karte verweist auf die Kennung ihres eigenen h2 (Quelltext, die Seite braucht viele Bausteine)."""
        js = webtext.lesen("seiten/horest.js")
        self.assertIn('<h2 id="rest-${id}-t">', js)
        self.assertIn('<section class="card spiel${farbe === "gelb" ? " ring-gelb" : ""}" aria-labelledby="rest-${id}-t">', js)   # ring-gelb: Auftrag 19.12.2026
        self.assertNotIn('<div class="card spiel"', js)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class Tabellen(unittest.TestCase):
    """Auch Export-Vorschauen und Monatsnachweis-Vorschau haben Tabellenkopf mit scope."""

    def test_export_vorschauen(self):
        tabellen_mit_kopf(self, export_seite())

    def test_monatsnachweis_beide_ansichten(self):
        tabellen_mit_kopf(self, nachweis())
        mz = node_a("seiten/monatsnachweis.js", "seiteMonatsnachweis()", nachweis_api(), hash_="#/monatsnachweis", speicher={"ho_nachweis_zeiten": "1"})
        tabellen_mit_kopf(self, mz)
        self.assertIn('<th scope="col">Kommen</th>', mz)

    def test_vorschau_maskiert_texte(self):
        """Texte in der Vorschau-Tabelle kommen nie als HTML an (tabelleHtml maskiert nicht selbst, vorschauTabelle schon)."""
        html = node_a("seiten/export.js", "vorschauTabelle(['<b>K</b>'], [['<img src=x>']])")
        self.assertNotIn("<img", html)
        self.assertNotIn("<b>K", html)
        self.assertIn("&lt;img src=x&gt;", html)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ExportDownloads(unittest.TestCase):
    """Nach dem Umbau auf eine Karte „Zeitraum“ bleiben alle Dateien erreichbar und folgen der gemeinsamen Wahl."""

    def test_alle_links_zum_gewaehlten_zeitraum(self):
        html = export_seite()
        for pfad in ("api/monat/2026/11.pdf", "api/monat/2026/11.xlsx", "api/monat/2026/11.csv", "api/steuer/2026.pdf", "api/kalender/2026.ics",
                     "api/kalender.ics", "api/export.csv"):
            self.assertIn(f'href="{pfad}"', html, pfad)

    def test_kalender_dateiknoepfe_nennen_format(self):
        """D25: Die Datei-Knöpfe des Kalenders nennen das Format wie die anderen Karten (nicht nur „2026“ und „Alle Jahre“)."""
        html = export_seite()
        self.assertRegex(html, r'href="api/kalender/2026\.ics"[^>]*>ICS 2026</a>')
        self.assertRegex(html, r'href="api/kalender\.ics"[^>]*>ICS alle Jahre</a>')

    def test_ein_jahr_fuer_uebersicht_und_kalender(self):
        html = export_seite("{j: 2026, m: 1, nj: 2025}", **{"GET /monat/2026/1": {"tage": []}})
        self.assertIn('href="api/steuer/2025.pdf"', html)
        self.assertIn('href="api/kalender/2025.ics"', html)
        self.assertNotIn("api/steuer/2026.", html)
        self.assertNotIn("api/kalender/2026.", html)
        self.assertIn('href="api/monat/2026/1.pdf"', html)

    def test_eine_wahlkarte_mit_monat_und_jahr(self):
        html = export_seite()
        self.assertEqual(html.count('aria-labelledby="ex-wahl-t"'), 1)
        self.assertEqual(html.count("<select"), 2)
        self.assertIn('<option value="2026-11" selected>', html)
        self.assertIn('<option value="2026" selected>', html)
        self.assertNotIn('<option value="2026-02"', html)            # nur Monate mit Einträgen

    def test_wahl_ohne_jahreskarten_nur_monat(self):
        """Ohne Homeoffice-Übersicht und Kalender (Module aus) fehlt die Jahreswahl, der Monat bleibt wählbar."""
        html = node_a("seiten/export.js", "seiteExport()", export_api(), {"module_aus": ["nachweis", "ex_kalender"]})
        self.assertIn('id="ex-monat"', html)
        self.assertNotIn('id="ex-jahr"', html)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ExportWahl(unittest.TestCase):
    """Die gemeinsame Wahl: gültige Felder bleiben, ein Feld ändern lässt das andere stehen."""

    def wahl(self, alt: str) -> dict:
        """exportWahlPruefen mit Monaten Nov/Mär/Jan 2026 und Dez 2025."""
        return node_a("seiten/export.js", f"exportWahlPruefen({alt}, ['2026-11', '2026-03', '2026-01', '2025-12'], [2026, 2025])")

    def test_ohne_wahl_heute(self):
        self.assertEqual(self.wahl("null"), {"j": 2026, "m": 11, "nj": 2026})

    def test_gueltige_wahl_bleibt(self):
        self.assertEqual(self.wahl("{j: 2025, m: 12, nj: 2025}"), {"j": 2025, "m": 12, "nj": 2025})

    def test_ungueltiger_monat_faellt_auf_heute_jahr_bleibt(self):
        self.assertEqual(self.wahl("{j: 2026, m: 2, nj: 2025}"), {"j": 2026, "m": 11, "nj": 2025})

    def test_heute_ohne_eintrag_nimmt_neuesten(self):
        aufruf = "exportWahlPruefen(null, ['2025-12', '2025-03'], [2025])"
        self.assertEqual(node_a("seiten/export.js", aufruf), {"j": 2025, "m": 12, "nj": 2025})

    def test_monat_waehlen_laesst_jahr_stehen(self):
        aufruf = "(exportWahl = {j: 2026, m: 11, nj: 2025}, exportMonatWaehlen('2026-3'), [exportWahl, gezeigt])"
        self.assertEqual(node_a("seiten/export.js", aufruf), [{"j": 2026, "m": 3, "nj": 2025}, 1])

    def test_jahr_waehlen_laesst_monat_stehen(self):
        aufruf = "(exportWahl = {j: 2026, m: 3, nj: 2026}, exportJahrWaehlen('2025'), exportWahl)"
        self.assertEqual(node_a("seiten/export.js", aufruf), {"j": 2026, "m": 3, "nj": 2025})

    def test_heute_monat_setzt_nur_monat_zurueck(self):
        self.assertEqual(node_a("seiten/export.js", "(exportWahl = {j: 2025, m: 12, nj: 2025}, exportHeute('monat'), exportWahl)"), {"nj": 2025})

    def test_heute_jahr_setzt_nur_jahr_zurueck(self):
        self.assertEqual(node_a("seiten/export.js", "(exportWahl = {j: 2025, m: 12, nj: 2025}, exportHeute('nj'), exportWahl)"), {"j": 2025, "m": 12})

    def test_kaputter_monatswert_aendert_nichts(self):
        aufruf = "(exportWahl = {j: 2026, m: 3, nj: 2026}, exportMonatWaehlen('x'), [exportWahl, gezeigt])"
        self.assertEqual(node_a("seiten/export.js", aufruf), [{"j": 2026, "m": 3, "nj": 2026}, 0])


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class NachweisEingaben(unittest.TestCase):
    """Monatsnachweis: Fehler am Feld, keine verlorenen Eingaben, Fokus nach dem Speichern im selben Feld."""

    def lauf(self, aufruf: str, api=None) -> object:
        """Führt aufruf mit der DOM-Hülle aus."""
        return node_a("seiten/monatsnachweis.js", f"(async () => {{ {DOM} return {aufruf}; }})()", api or nachweis_api(), hash_="#/monatsnachweis")

    def test_fehler_beim_speichern_am_feld_und_eingabe_bleibt(self):
        """PUT schlägt fehl: Meldung über formFehler am Feld, kein Neuzeichnen (das Feld behält den Text), Link trägt die Eingabe weiter."""
        aufruf = ("(nachweisEinmal.monat = '2026-11', await nachweisUnterschrift('Berlin', {id: 'mn-u-ort', dataset: {feld: 'ort'}}),"
                  " [FEHLER, gezeigt, nachweisEinmal.offen, nachweisAbfrage(), FOKUS])")
        fehler, gezeigt, offen, abfrage, fokus = self.lauf(aufruf)
        self.assertEqual(fehler[0], "mn-u-fehler")
        self.assertEqual(fehler[2], "mn-u-ort")
        self.assertEqual(gezeigt, 0)
        self.assertEqual(offen, {"ort": "Berlin"})
        self.assertEqual(abfrage, "?ort=Berlin")
        self.assertIsNone(fokus)

    def test_speichern_ok_zeichnet_neu_und_fokus_bleibt(self):
        aufruf = "(await nachweisUnterschrift('Berlin', {id: 'mn-u-ort', dataset: {feld: 'ort'}}), [FEHLER, gezeigt, nachweisEinmal.offen, FOKUS])"
        self.assertEqual(self.lauf(aufruf, {**nachweis_api(), "PUT /nachweiskopf": {}}), [None, 1, {}, "mn-u-ort"])

    def test_name_bleibt_beim_neuzeichnen_im_selben_monat(self):
        api = nachweis_api(abfrage="?name=Anna")
        aufruf = ("(nachweisEinmal.monat = '2026-11', await nachweisUnterschrift('Anna', {id: 'mn-u-name', dataset: {feld: 'name'}}),"
                  " await seiteMonatsnachweis())")
        html = self.lauf(aufruf, api)
        self.assertIn('id="mn-u-name" data-feld="name" data-wechsel="nachweisUnterschrift" maxlength="80" autocomplete="name" value="Anna"', html)
        self.assertIn("api/monatsnachweis/2026/11.pdf?name=Anna", html)


if __name__ == "__main__":
    unittest.main()
