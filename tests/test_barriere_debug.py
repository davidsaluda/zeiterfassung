# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Barrierefreiheit: Prüfschritt „barriere“ der Design-Prüfung (pruef_design.mjs) für WCAG 2.2 AA, den die
Messung bisher nicht kannte: Überschriften (eine h1, keine übersprungene Stufe), Landmarke main, Tab-Reihenfolge ohne tabindex > 0,
Verweise auf fehlende Kennungen, Fehler am Feld (aria-invalid mit aria-describedby), Dialog mit Namen, aria-modal und Fokus darin,
sichtbarer Fokus und Bewegung bei „weniger Bewegung“. Dazu der Zustand, in dem Esc ein Blatt schließt und der Fokus zurückkehrt."""
import json
import pathlib
import shutil
import subprocess
import unittest

WURZEL = pathlib.Path(__file__).resolve().parent.parent
MJS = WURZEL / "werkzeuge" / "pruefen" / "pruef_design.mjs"
URLAUB = WURZEL / "werkzeuge" / "pruefen" / "zustaende" / "urlaub.mjs"
ANFANG, ENDE = "// ---- Barriere-Messung", "// ---- Ende Barriere-Messung"

# Stand einer Seite ohne Fund, wie window.__barriere ihn sammelt
GUT = {"blatt": False, "h1": 1, "main": 1, "ueberschriften": [[1, "Übersicht"], [2, "Heute"], [3, "Woche"], [2, "Urlaub"]],
       "tabindexPositiv": [], "verweise": [], "ungueltig": [], "dialog": None, "ohneFokus": [], "bewegung": [], "weniger": True}


@unittest.skipIf(not shutil.which("node"), "Node fehlt")
class BarriereBefunde(unittest.TestCase):
    """barriereBefunde(stand): reine Regel, ein Text je Fund."""

    @classmethod
    def setUpClass(cls):
        """Liest den Quelltext mit barriereBefunde einmal für alle Tests."""
        cls.quelle = MJS.read_text(encoding="utf-8")

    def befunde(self, **anders):
        """Befunde für GUT mit den Abweichungen anders."""
        block = self.quelle[self.quelle.index(ANFANG):self.quelle.index(ENDE)]
        stand = json.dumps({**GUT, **anders}, ensure_ascii=False)
        aus = subprocess.run([shutil.which("node"), "-e", f"{block}\nconsole.log(JSON.stringify(barriereBefunde({stand})));"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_ohne_fund(self):
        self.assertEqual(self.befunde(), [])

    def test_genau_eine_h1(self):
        self.assertEqual(len(self.befunde(h1=0)), 1)
        self.assertIn("2 Überschriften h1", self.befunde(h1=2)[0])

    def test_uebersprungene_stufe(self):
        b = self.befunde(ueberschriften=[[1, "Übersicht"], [3, "Woche"]])
        self.assertEqual(len(b), 1)
        self.assertIn("h1 → h3", b[0])
        self.assertIn("Woche", b[0])
        self.assertEqual(self.befunde(ueberschriften=[[1, "A"], [2, "B"], [3, "C"], [2, "D"], [1, "E"]]), [])   # zurück ist erlaubt

    def test_im_dialog_ist_die_erste_stufe_frei(self):
        """Ein Blatt ist ein eigener Zusammenhang: seine erste Überschrift (h3) darf ohne h2 davor stehen, danach gilt die Reihenfolge."""
        dialog = {"name": True, "modal": True, "fokusDrin": True}
        self.assertEqual(self.befunde(blatt=True, dialog=dialog, ueberschriften=[[3, "Urlaub planen"], [4, "Art"]]), [])
        self.assertEqual(len(self.befunde(blatt=True, dialog=dialog, ueberschriften=[[3, "Urlaub planen"], [5, "Art"]])), 1)

    def test_landmarke_main(self):
        self.assertIn("main", self.befunde(main=0)[0])

    def test_tabindex_positiv(self):
        self.assertIn("button#x", self.befunde(tabindexPositiv=["button#x"])[0])

    def test_verweis_ins_leere(self):
        b = self.befunde(verweise=[["input#a", "aria-describedby", "weg"]])
        self.assertIn("aria-describedby", b[0])
        self.assertIn("weg", b[0])

    def test_fehler_am_feld_ohne_beschreibung(self):
        self.assertIn("aria-invalid", self.befunde(ungueltig=["input#e-gehen"])[0])

    def test_dialog(self):
        self.assertEqual(len(self.befunde(blatt=True, dialog={"name": False, "modal": False, "fokusDrin": False})), 3)

    def test_fokus_nicht_sichtbar(self):
        self.assertIn("a.kachel-link", self.befunde(ohneFokus=["a.kachel-link „Heute“"])[0])

    def test_bewegung_nur_bei_weniger_bewegung(self):
        self.assertEqual(len(self.befunde(bewegung=[["div.lade", 1200]])), 1)
        self.assertEqual(self.befunde(bewegung=[["div.lade", 1200]], weniger=False), [])

    def test_in_jeder_messung(self):
        """messen() ruft __barriere und meldet jeden Fund als Befundart „barriere“; der Fokus-Teil braucht Fokus-Emulation und läuft
        nur in den Kombinationen mit Bildern (Felder nie: ihr blur normalisiert Eingaben)."""
        messen = self.quelle[self.quelle.index("async function messen("):self.quelle.index("async function ruhigAufnehmen(")]
        self.assertIn("await barrierePruefen(k, zustand)", messen)
        pruefen = self.quelle[self.quelle.index("async function barrierePruefen("):self.quelle.index("// --erneuern: weitere Bilder")]
        for teil in ("__barriere(", "barriereBefunde(", '"barriere"', "__ohneFokus(", "fokusEmulieren(true)", "fokusEmulieren(vorher)"):
            self.assertIn(teil, pruefen)
        zustand = self.quelle[self.quelle.index("async function zustand("):self.quelle.index("async function mitDruck(")]
        self.assertIn("if (k.bilder && !p.anmeldedienst) await gestoppt(\"messen\", () => fokusPruefen(k, name))", zustand)   # nach allen Bildern
        self.assertLess(zustand.index("wikiAusschnitt("), zustand.index("fokusPruefen("))
        hilfe = self.quelle[self.quelle.index("const ohneFokus"):self.quelle.index("window.__barriere =")]
        self.assertIn("!alt.matches(FOKUS_BEHAELTER)) return aus", hilfe)   # nur ohne fokussiertes Bedienelement (Bild bleibt gleich)
        self.assertIn(":not(input, select, textarea)", self.quelle)


    def test_seitenhilfe_laesst_sich_uebersetzen(self):
        """Die Seitenhilfe steht in der Vorlage IN_DER_SEITE: Ein Fehler darin (etwa ein Kommentar, der den Rest der Zeile schluckt) bricht jeden Lauf
        mit „__ruhig is not defined“ ab. Der Teil wird wie in der Seite aufgelöst und von Node übersetzt."""
        anfang, ende = "  // Stand für barriereBefunde()", "  // Zahl und Einheit über einen Umbruch (untrennbar"
        teil = self.quelle[self.quelle.index(anfang):self.quelle.index(ende)]
        skript = "const roh = " + json.dumps(teil) + r"""; const text = eval("`" + roh.replace(/\$\{/g, "\\${") + "`");
            new Function("const wer = () => 1;" + text); console.log("true");"""
        aus = subprocess.run([shutil.which("node"), "-e", skript], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(aus.stdout.strip(), "true", aus.stderr[-500:])

class EscSchliesstBlatt(unittest.TestCase):
    """Zustand urlaub/blatt-esc: Blatt per Tastatur öffnen, Fokus darin, Esc schließt, Fokus zurück am Knopf."""

    def test_zustand_da(self):
        text = URLAUB.read_text(encoding="utf-8")
        self.assertTrue("Debugging 29.11. barriere" in text, "Block-Kommentar fehlt")
        z = text[text.index('"urlaub/blatt-esc"'):]
        z = z[:z.index("\n  [")] if "\n  [" in z else z
        self.assertIn("Escape", z)
        self.assertIn("activeElement", z)


if __name__ == "__main__":
    unittest.main()
