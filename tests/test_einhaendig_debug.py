# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, einhändig: Stempel-Taste in der Pause und Tastenkürzel K, G, P und ? am Rechner.

Die Entscheidungen (welche Taste was tut, was die Stempel-Taste in der Pause bucht) laufen in Node mit erfundenen Helfern;
was am DOM hängt (ein Handler, Schalter, Hilfe, Prüf-Zustände), prüfen Ausschnitte des Quelltexts."""
import json
import os
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, block, lesen  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
ZUSTAENDE = os.path.join(WEB, "..", "..", "werkzeuge", "pruefen", "zustaende")


def node(programm: str):
    """Führt programm in Node aus und gibt die letzte Ausgabe als JSON zurück; AssertionError mit stderr bei Fehler."""
    lauf = subprocess.run(["node", "-e", programm], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


def konstanten(js: str, *namen: str) -> list:
    """Zeilen in Spalte 0, die eine der Konstanten namen festlegen."""
    return [z for z in js.splitlines() if z.startswith(tuple(f"const {n}" for n in namen))]


def aktion(ereignis: dict, an: bool = True) -> str:
    """kuerzelAktion für ein erfundenes keydown-Ereignis (fehlende Felder: false)."""
    js = lesen("stempeluhr.js")
    e = {"key": "", "repeat": False, "ctrlKey": False, "altKey": False, "metaKey": False, "shiftKey": False, **ereignis}
    return node("\n".join([*konstanten(js, "KUERZEL_UEBERSICHT", "STEMPEL_TASTEN"), block(js, "function kuerzelAktion("),
                           f"console.log(JSON.stringify(kuerzelAktion({json.dumps(e)}, {json.dumps(an)})));"]))


@MIT_NODE
class Kuerzel(unittest.TestCase):
    """K, G und P öffnen die Stempeluhr, ? die Übersicht; nie mit Strg, Alt, ⌘, gehalten oder abgeschaltet."""

    def test_buchstaben(self):
        for taste in "kgp":
            self.assertEqual(aktion({"key": taste}), taste)

    def test_feststelltaste_zaehlt_wie_klein(self):
        self.assertEqual(aktion({"key": "K"}), "k")

    def test_fragezeichen_mit_umschalt(self):
        self.assertEqual(aktion({"key": "?", "shiftKey": True}), "uebersicht")

    def test_umschalt_buchstabe_ist_kein_kuerzel(self):
        self.assertEqual(aktion({"key": "K", "shiftKey": True}), "")

    def test_mit_modifier_kein_kuerzel(self):
        for m in ("ctrlKey", "altKey", "metaKey"):
            self.assertEqual(aktion({"key": "g", m: True}), "", m)
            self.assertEqual(aktion({"key": "?", m: True}), "", m)

    def test_gehalten_kein_kuerzel(self):
        self.assertEqual(aktion({"key": "p", "repeat": True}), "")   # sonst kippte gehaltenes P zwischen Pause und Weiter

    def test_abgeschaltet(self):
        self.assertEqual(aktion({"key": "k"}, an=False), "")
        self.assertEqual(aktion({"key": "?", "shiftKey": True}, an=False), "")

    def test_andere_tasten(self):
        for taste in ("n", "t", "Enter", "Escape", "ArrowLeft", " ", "x"):
            self.assertEqual(aktion({"key": taste}), "", taste)

    def test_ziele_im_blatt(self):
        js = lesen("stempeluhr.js")
        ziele = node("\n".join([*konstanten(js, "KUERZEL_UEBERSICHT", "STEMPEL_TASTEN"), "console.log(JSON.stringify(STEMPEL_TASTEN));"]))
        self.assertEqual(ziele, {"k": ["#s-start", "#w-ok"], "g": ["#s-stop"], "p": ["#s-pausieren", "#w-ok"]})


def plus(lage: dict) -> str:
    """plusTaste mit erfundenen Helfern: lage = {stempel, laeuft, pause}; Rückgabe: Name der aufgerufenen Aktion."""
    js = lesen("stempeluhr.js")
    return node("\n".join([f"const L = {json.dumps(lage)};",
                           "const modulAn = () => L.stempel, pauseHeute = () => L.pause; let stempelDaten = {laeuft: L.laeuft};",
                           "const heuteEintragen = () => 'heuteEintragen', schnellGehen = () => 'schnellGehen', schnellKommen = () => 'schnellKommen', weiterMachen = () => 'weiterMachen';",
                           block(js, "function plusTaste("), "console.log(JSON.stringify(plusTaste()));"]))


@MIT_NODE
class StempelTaste(unittest.TestCase):
    """Die Stempel-Taste unten (Daumenbereich) macht in einer Pause von heute „Weiter“ wie die Karte Heute, nicht ein neues Kommen."""

    def test_pause_heute_weiter(self):
        self.assertEqual(plus({"stempel": True, "laeuft": False, "pause": True}), "weiterMachen")

    def test_ohne_pause_kommen(self):
        self.assertEqual(plus({"stempel": True, "laeuft": False, "pause": False}), "schnellKommen")

    def test_laeuft_gehen(self):
        self.assertEqual(plus({"stempel": True, "laeuft": True, "pause": False}), "schnellGehen")

    def test_modul_aus(self):
        self.assertEqual(plus({"stempel": False, "laeuft": False, "pause": True}), "heuteEintragen")

    def test_name_der_taste_in_der_pause(self):
        f = block(lesen("stempeluhr.js"), "function stempelAnzeige(")
        self.assertIn("pauseHeute() ? STEMPEL_WEITER_NAME", f)
        self.assertIn('const STEMPEL_WEITER_NAME = "Weiter (Kommen buchen)"', lesen("stempeluhr.js"))


class Quelltext(unittest.TestCase):
    """Ein Handler für alle Tasten, Schalter je Gerät, Hilfe und Prüf-Zustände."""

    def test_ein_handler_nach_eingabe_und_blatt(self):
        anlauf = lesen("anlauf.js")
        self.assertEqual(lesen("app.js").count("if (kuerzelTaste(e))"), 1)
        h = anlauf[anlauf.index('document.addEventListener("keydown"'):]
        self.assertLess(h.index('$("#blatt").classList.contains("auf")) return;'), h.index("if (kuerzelTaste(e)) return;"))
        self.assertLess(h.index("if (kuerzelTaste(e)) return;"), h.index('e.key === "n"'))

    def test_kuerzel_bucht_nicht_selbst(self):
        f = block(lesen("stempeluhr.js"), "async function stempelKuerzel(")
        self.assertIn("await stempelBlatt();", f)           # Bestätigung wie beim Klick auf die Karte Heute: im Blatt
        self.assertNotIn('api("POST"', f)

    def test_nicht_in_einrichtung_und_nur_mit_stempeluhr(self):
        f = block(lesen("stempeluhr.js"), "function kuerzelTaste(")
        self.assertIn('$("#einrichtung")', f)
        self.assertIn('modulAn("stempel")', f)
        self.assertIn("e.preventDefault()", f)

    def test_uebersicht_aus_liste(self):
        js = lesen("stempeluhr.js")
        self.assertIn("KUERZEL_LISTE.filter(", block(js, "function kuerzelUebersicht("))
        for t in ("K", "G", "P", "N", "?", "Esc"):
            self.assertIn(f'["{t}"', js)

    def test_schalter_je_geraet(self):
        js = lesen("seiten/einstellungen_aussehen.js")
        self.assertIn('data-wechsel="kuerzelSchalten"', block(js, "function kuerzelKarte("))
        self.assertIn("kuerzelKarte()", js)
        wechsel = next(z for z in lesen("anlauf.js").splitlines() if z.startswith("const WECHSEL"))
        self.assertIn("kuerzelSchalten", wechsel)
        self.assertIn('const KUERZEL = "ho_kuerzel"', lesen("app.js"))

    def test_hilfe(self):
        h = block(lesen("seiten/hilfe.js"), "const HILFE_TEXTE = {")
        for t in ("<b>K</b>", "<b>G</b>", "<b>P</b>", "(<b>?</b>)"):
            self.assertIn(t, h)

    def test_zustaende(self):
        with open(os.path.join(ZUSTAENDE, "start.mjs"), encoding="utf-8") as f:
            start = f.read()
        self.assertIn("Debugging 29.11. einhaendig", start)
        self.assertIn('"start/kuerzel-uebersicht"', start)
        self.assertIn('"start/kuerzel-pause"', start)
        with open(os.path.join(ZUSTAENDE, "einstellungen.mjs"), encoding="utf-8") as f:
            self.assertIn('"einstellungen/aussehen-kuerzel"', f.read())


if __name__ == "__main__":
    unittest.main()
