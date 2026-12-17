# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hauptknopf der Karte „Heute“ (Entscheidung des Entwicklers 16.12.2026): Gibt es nur einen Ort (nur Büro oder nur Homeoffice), nimmt er den
Schnellweg der mittleren Stempel-Taste (plusTaste: Kommen und Gehen sofort, mit Rückgängig; Uhr seit früherem Tag öffnet das Blatt) und heißt für den
Screenreader wie sie. Mit zwei Orten öffnet er weiter das Blatt mit Ortswahl (D1, 09.12.2026). Heute ist der 18.11.2026, 12:00 (Helfer node)."""
import json
import os
import re
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import lesen  # noqa: E402
from test_uebersicht_kacheln import MIT_NODE, laeuft, node  # noqa: E402

KARTE = "heuteKarte(stempelDaten || {laeuft: false, heute: {}}, {soll_tag: 480}, {datum: '2026-11-18'}, 'Mittwoch')"
NUR_BUERO, NUR_HO, ZWEI_ORTE = {"ho_modus": "kein"}, {"ho_modus": "nur"}, {"ho_modus": "grenze"}
# Ruft den Hauptknopf so auf wie ein Klick (Aktion aus data-klick) und meldet, welcher Weg lief: Kommen am Ort, Gehen sofort oder das Blatt.
KLICK = ("(() => { const html = " + KARTE + ", aktion = html.match(/id=\"hk-gehen\" data-klick=\"(\\w+)\"/)[1];"
         " vorschauMeldet = () => false; kommenMit = async art => 'kommen:' + art; schnellGehen = async () => 'gehen';"
         " stempelBlatt = async () => 'blatt'; return ({plusTaste, stempelBlatt})[aktion](); })()")


def _knopf(html: str) -> str:
    """Öffnendes Tag des Hauptknopfs #hk-gehen aus html."""
    return html[html.index('<button class="prim" data-modul="stempel" id="hk-gehen"'):].split(">", 1)[0]


@MIT_NODE
class EinOrtSofort(unittest.TestCase):
    """Nur ein Ort: der Hauptknopf bucht wie die Stempel-Taste sofort."""

    def test_kommen_bucht_am_einzigen_ort(self):
        for konfig, ort in ((NUR_BUERO, "dst"), (NUR_HO, "ho")):
            with self.subTest(ort):
                self.assertEqual(node(KLICK, konfig=konfig), f"kommen:{ort}")

    def test_gehen_bucht_sofort(self):
        self.assertEqual(node(KLICK, konfig=NUR_BUERO, stempel=laeuft()), "gehen")

    def test_name_wie_stempel_taste(self):
        self.assertIn('aria-label="Kommen buchen"', _knopf(node(KARTE, konfig=NUR_BUERO)))
        self.assertIn('aria-label="Gehen jetzt buchen, 12:00"', _knopf(node(KARTE, konfig=NUR_BUERO, stempel=laeuft())))

    def test_beschriftung_bleibt(self):
        self.assertIn(">Gehen (12:00)</button>", node(KARTE, konfig=NUR_BUERO, stempel=laeuft()))

    def test_seit_frueherem_tag_heisst_wie_blatt(self):
        """Läuft die Uhr seit gestern, öffnet schnellGehen das Blatt: der Name verspricht kein sofortiges Buchen."""
        st = laeuft(datum="2026-11-17", sekunden=20 * 3600)
        self.assertIn('aria-label="Gehen, jetzt 12:00, Stempeluhr öffnen"', _knopf(node(KARTE, konfig=NUR_BUERO, stempel=st)))

    def test_takt_haelt_namen(self):
        prog = ("(() => { const e = {textContent: 'alt', setAttribute(k, v) { this[k] = v; }, getAttribute(k) { return this[k]; }};"
                " $ = s => s === '#hk-gehen' ? e : null; gehenLaufend(); return e['aria-label']; })()")
        self.assertEqual(node(prog, konfig=NUR_BUERO, stempel=laeuft()), "Gehen jetzt buchen, 12:00")

    def test_blatt_bleibt_erreichbar(self):
        """Das Blatt der Stempeluhr (eigene Zeit, Verwerfen) bleibt über einen Textknopf erreichbar; das Band fehlt auf dem Live-Stand."""
        for stempel in (None, laeuft()):
            with self.subTest(laeuft=bool(stempel)):
                html = node(KARTE, konfig=NUR_BUERO, stempel=stempel)
                self.assertRegex(html, r'<button class="leise" id="hk-blatt" data-klick="stempelBlatt">Stempeluhr</button>')
                self.assertIn('data-klick="heuteEintragen"', html)

    def test_zwei_orte_ohne_zweiten_weg(self):
        """Mit zwei Orten öffnet schon der Hauptknopf das Blatt: kein zusätzlicher Textknopf."""
        self.assertNotIn("hk-blatt", node(KARTE, konfig=ZWEI_ORTE))
        self.assertNotIn("hk-blatt", node(KARTE, konfig={**NUR_BUERO, "module_aus": ["stempel"]}))

    def test_aktion_angemeldet(self):
        aktionen = re.search(r"const AKTIONEN = \{[^}]*\}", lesen("anlauf.js")).group()
        self.assertRegex(aktionen, r"\bplusTaste\b")


@MIT_NODE
class ZweiOrteBlatt(unittest.TestCase):
    """Zwei Orte: der Hauptknopf öffnet wie bisher das Blatt (D1)."""

    def test_kommen_oeffnet_blatt(self):
        self.assertEqual(node(KLICK, konfig=ZWEI_ORTE), "blatt")

    def test_gehen_oeffnet_blatt(self):
        self.assertEqual(node(KLICK, konfig=ZWEI_ORTE, stempel=laeuft()), "blatt")

    def test_namen_unveraendert(self):
        self.assertIn('aria-label="Kommen"', _knopf(node(KARTE, konfig=ZWEI_ORTE)))
        self.assertIn('aria-label="Gehen, jetzt 12:00, Stempeluhr öffnen"', _knopf(node(KARTE, konfig=ZWEI_ORTE, stempel=laeuft())))


if __name__ == "__main__":
    unittest.main()
