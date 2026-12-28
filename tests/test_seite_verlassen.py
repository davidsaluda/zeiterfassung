# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Seitenwechsel mit ungespeicherten Eingaben (Restfund 27.12.2026): Einstellungen und die Notiz des Tages fragen an einer Stelle (hashchange)
„Änderungen verwerfen?“, aber nur, wenn wirklich ein Wert vom geladenen Stand abweicht. Die Logik rechnet Node mit Attrappen nach."""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import block, lesen  # noqa: E402
from tests.testhilfen import node_json  # noqa: E402


def abweichung(felder: list, merker: bool = True) -> bool:
    """Ruft eingabeAbweichend() mit Attrappen-Feldern (Eigenschaften je Feld) auf; meldet das Ergebnis."""
    grundlage = lesen("grundlage.js")
    teile = "\n".join([next(z for z in lesen("anlauf.js").splitlines() if z.startswith("const OHNE_MERKER")),
                       block(grundlage, "function feldAbweichend("), block(grundlage, "function eingabeAbweichend(")])
    prog = f"""const felder = {felder!r}.map(f => ({{matches: s => (f.merkmale || []).some(m => s.split(/,\\s*/).includes(m)), dataset: {{}}, ...f}}));
const inhalt = {{dataset: {{}}, querySelectorAll: () => felder}};
{'inhalt.dataset.geaendert = 1;' if merker else ''}
const $ = s => inhalt;
{teile}
console.log(JSON.stringify(eingabeAbweichend()));""".replace("True", "true").replace("False", "false").replace("None", "null")
    return node_json(prog)


class EingabeAbweichend(unittest.TestCase):
    """Rückfrage nur bei echter Abweichung vom geladenen Stand."""
    def test_geaenderter_text_weicht_ab(self):
        self.assertTrue(abweichung([{"type": "text", "tagName": "INPUT", "value": "neu", "defaultValue": "alt"}]))

    def test_zurueckgetippt_weicht_nicht_ab(self):
        self.assertFalse(abweichung([{"type": "text", "tagName": "INPUT", "value": "alt", "defaultValue": "alt"}]))

    def test_ohne_merker_keine_abweichung(self):
        """Ohne Eingabe seit dem Laden (oder nach dem Speichern) fragt nichts, auch wenn ein Wert per Skript gesetzt wurde."""
        self.assertFalse(abweichung([{"type": "text", "tagName": "INPUT", "value": "neu", "defaultValue": "alt"}], merker=False))

    def test_haken_und_auswahl(self):
        self.assertTrue(abweichung([{"type": "checkbox", "tagName": "INPUT", "checked": True, "defaultChecked": False}]))
        self.assertTrue(abweichung([{"type": "select-one", "tagName": "SELECT", "options": [{"selected": True, "defaultSelected": False}]}]))
        self.assertFalse(abweichung([{"type": "select-one", "tagName": "SELECT", "options": [{"selected": True, "defaultSelected": True}]}]))

    def test_notiz_vergleicht_mit_gespeichertem_text(self):
        """Die Notiz des Tages: gespeicherter Text (data-gespeichert) gilt, nicht der Wert im HTML von vor dem Speichern."""
        feld = {"type": "text", "tagName": "INPUT", "value": "neu", "defaultValue": "alt", "dataset": {"gespeichert": "neu"}}
        self.assertFalse(abweichung([feld]))

    def test_suche_und_nur_geraet_zaehlen_nicht(self):
        for merkmal in ("[type=search]", "[data-nur-geraet]", "[type=file]", "[data-navigation]"):
            self.assertFalse(abweichung([{"type": "text", "tagName": "INPUT", "value": "x", "defaultValue": "", "merkmale": [merkmal]}]), merkmal)


class NavigationsfelderFragenNie(unittest.TestCase):
    """Das Datumsfeld im Kopf (Tag, Woche, Monat, Nachweis) springt nur: Wer dort ein Datum wählt, bekommt keine Rückfrage."""
    def test_kopf_datumsfeld_ist_navigation(self):
        kopf = block(lesen("grundlage.js"), "const kopfHtml = ")
        self.assertRegex(kopf, r'<input id="\$\{kalId\}" type="date"[^>]*data-navigation')
        self.assertIn("[data-navigation]", next(z for z in lesen("anlauf.js").splitlines() if z.startswith("const OHNE_MERKER")))

    def test_nur_der_kopf_hat_das_merkmal(self):
        """Andere Felder (Einstellungen, Suche, Export) tragen es nicht: sie halten Eingaben oder zeichnen selbst neu."""
        treffer = [d for d in ("grundlage.js", "darstellung.js", "seiten/export.js", "seiten/suche.js", "seiten/einstellungen_person.js",
                               "seiten/einstellungen_arbeitszeit.js") if "data-navigation" in lesen(d) and d != "grundlage.js"]
        self.assertEqual(treffer, [])


class ZurueckBeiOffenemBlatt(unittest.TestCase):
    """Zurück (popstate) bei offenem Blatt und ungespeicherter Eingabe: Der eigene Schritt zurück der Rückfrage schließt das Blatt nicht."""
    def test_eigener_schritt_zurueck_laesst_blatt_und_eingabe(self):
        blatt = lesen("bausteine/blatt.js")
        teile = "\n".join([next(z for z in blatt.splitlines() if z.startswith("const SEITE_ZURUECK_WARTE_MS")),
                           next(z for z in blatt.splitlines() if z.startswith("function verlaufMerken(")), block(blatt, "function seiteZurueckGehen("),
                           block(blatt, "async function seiteVerlassenFragen("), block(blatt, "function seiteGewechselt("),
                           block(blatt, "function blattVerlauf(")])
        prog = f"""let antwort = false, geschlossen = 0, seiteZurueck = null, blattZuRueck = null, seiteStand = {{adresse: "#/einstellungen", tiefe: 1}};
const inhalt = {{dataset: {{geaendert: 1}}}}, $ = () => inhalt, eingabenVerwerfenFrage = async () => antwort, eingabeAbweichend = () => true;
const document = {{activeElement: {{isConnected: false}}}}, blattOffen = () => true, blattZu = () => {{ geschlossen++; }}, blattEintrag = () => {{}}, blattZuOhneFrage = () => {{}}, zeigen = () => {{}};
const location = {{hash: "#/monat", href: "#/monat"}};
const history = {{state: {{tiefe: 2}}, replaceState: () => {{}}, back: () => {{}}, go: n => setTimeout(() => {{
  location.hash = location.href = "#/einstellungen"; history.state = {{tiefe: 1}}; blattVerlauf(); seiteGewechselt(); }}, 0)}};
let verlauf = {{adresse: "#/monat", blatt: false, tiefe: 2}};
{teile}
(async () => {{ await seiteVerlassenFragen(); console.log(JSON.stringify({{geschlossen, merker: "geaendert" in inhalt.dataset, hash: location.hash}})); }})();"""
        self.assertEqual(node_json(prog), {"geschlossen": 0, "merker": True, "hash": "#/einstellungen"})


class SeitenwechselFragt(unittest.TestCase):
    """Eine Stelle im Seitenwechsel (hashchange) fragt; „Weiter bearbeiten“ geht im Verlauf zurück."""
    def test_hashchange_fragt_an_einer_stelle(self):
        anlauf = lesen("anlauf.js")
        self.assertIn('window.addEventListener("hashchange", seiteGewechselt);', anlauf)
        teil = block(lesen("bausteine/blatt.js"), "function seiteGewechselt(")
        self.assertIn("eingabeAbweichend()", teil)
        self.assertIn("seiteVerlassenFragen()", teil)

    def test_bleiben_geht_im_verlauf_zurueck_und_ja_geht_zum_ziel(self):
        blatt = lesen("bausteine/blatt.js")
        teil = block(blatt, "async function seiteVerlassenFragen(")
        self.assertIn("seiteZurueckGehen()", teil)
        self.assertIn("eingabenVerwerfenFrage()", teil)
        self.assertIn("location.hash = ziel", teil)
        self.assertIn("focus(", teil)
        self.assertIn("history.go(", block(blatt, "function seiteZurueckGehen("))

    def test_nein_bleibt_ja_wechselt(self):
        """Ablauf mit Attrappen: nein lässt die Adresse stehen, ja löscht den Merker und setzt das Ziel."""
        blatt = lesen("bausteine/blatt.js")
        teile = "\n".join([next(z for z in blatt.splitlines() if z.startswith("const SEITE_ZURUECK_WARTE_MS")),
                           block(blatt, "function seiteZurueckGehen("), block(blatt, "async function seiteVerlassenFragen(")])
        prog = f"""let antwort, protokoll = [], seiteZurueck = null;
const inhalt = {{dataset: {{geaendert: 1}}}}, $ = () => inhalt, eingabenVerwerfenFrage = async () => antwort;
const fokus = {{isConnected: true, focus: () => protokoll.push("fokus")}};
const document = {{activeElement: fokus}};
let seiteStand = {{adresse: "#/start", tiefe: 0}};
const history = {{state: null, go: n => {{ protokoll.push("go" + n); setTimeout(() => seiteZurueck?.(), 0); }}, replaceState: () => protokoll.push("ersetzt")}};
const location = {{hash: "#/einstellungen"}};
{teile}
(async () => {{
  antwort = false; await seiteVerlassenFragen(); const nein = [protokoll.join(","), "geaendert" in inhalt.dataset, location.hash];
  protokoll = []; antwort = true; await seiteVerlassenFragen(); const ja = [protokoll.join(","), "geaendert" in inhalt.dataset, location.hash];
  console.log(JSON.stringify({{nein, ja}}));
}})();"""
        e = node_json(prog)
        self.assertEqual(e["nein"], ["go-1,fokus", True, "#/einstellungen"])
        self.assertEqual(e["ja"], ["go-1", False, "#/einstellungen"])


if __name__ == "__main__":
    unittest.main()
