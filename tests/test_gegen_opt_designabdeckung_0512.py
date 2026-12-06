# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zur Abdeckung der Design-Prüfung (Auftrag 05.12.2026, Team designabdeckung), unabhängig vom Bauteam geschrieben.

Geprüft ohne Chrome über pruef_design.mjs --liste, die Zustands-Module (Node-Import) und die Dateien in doku/design:
ein Kontrast-Zustand misst jede Akzentfarbe × jeden Hintergrund der App × Hell/Dunkel auf Start, Tag, Monat, Einstellungen und
in einem Blatt bzw. einer Rückfrage, nur als Messung (keine Bilder, wenige Läufe); eine Messung „Verlauf im ersten Bildschirm
erkennbar“ mit Grenzwert als Konstante; Matrix und Befundliste liegen als Markdown vor. Die Namen der neuen Zustände legt das
Bauteam fest: Zwilling „<Zustand>/hintergruende“ (HINTERGRUND_ZWILLING in gemeinsam.mjs) und Zustand „<Seite>/hintergrund-erkennbar“
mit der Funktion farbAbstand in zustaende/gemeinsam.mjs (KONTRAST, ERKENNBAR, FARBABSTAND)."""
import glob
import json
import os
import re
import shutil
import subprocess
import unittest

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRUEFEN = os.path.join(HIER, "werkzeuge", "pruefen")
MJS = os.path.join(PRUEFEN, "pruef_design.mjs")
DARSTELLUNG = os.path.join(HIER, "app", "web", "darstellung.js")
ABDECKUNG = os.path.join(HIER, "doku", "design", "abdeckung-0512.md")
BEFUNDE = os.path.join(HIER, "doku", "design", "befunde-0512.md")
NODE = shutil.which("node")
OHNE_NODE = not os.path.exists(MJS) or not NODE
KONTRAST = re.compile(r"/hintergruende$")                 # Name des Kontrast-Zwillings des Bauteams (Akzent × Hintergrund)
ERKENNBAR = re.compile(r"/hintergrund-erkennbar$")         # Zustand der Messung „Hintergrund im ersten Bildschirm erkennbar“
FARBABSTAND = re.compile(r"farbAbstand\(")                # Aufruf der Messung „Verlauf erkennbar“ im Werkzeug
SEITEN_PFLICHT = ["start", "tag", "monat", "einstellungen"]
BLATT = re.compile(r"blatt|rueckfrage|dialog", re.I)       # repräsentativer Dialog (Blatt oder Rückfrage)
BREITEN = ["375", "390", "430", "768", "1280", "1920"]
LAEUFE_HOECHSTENS = 30                                    # Zustand × Kombination: „Laufzeit des Gates nicht stark erhöhen“; 24 + 6 für Glas aus (Runde 2, gemessen)
MESSUNG = re.compile(r"designMessen|kontrast\(")          # misst Schrift-/Bedienkontrast wie die übrigen Sonder-Zustände
GLAS_AUS = re.compile(r"-glas-aus-")                    # Sonder-Kombinationen mit Glaseffekt aus (Nacharbeit Runde 2)
HEIMNETZ = re.compile(r"\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b")

# Node-Skript: Mess-Skript des Hintergrund-Zwillings, angewandt auf einen leeren Zustand (die Zwillinge entstehen erst in pruef_design.mjs).
ZWILLING = r"""
import {pathToFileURL} from "node:url";
const {HINTERGRUND_ZWILLING} = await import(pathToFileURL(process.argv[1]).href);
process.stdout.write(JSON.stringify(HINTERGRUND_ZWILLING(["probe", "probe", ""])[2]));
"""


def lesen(pfad: str) -> str:
    """Inhalt der Datei pfad (UTF-8), leer, wenn sie fehlt."""
    if not os.path.exists(pfad):
        return ""
    with open(pfad, encoding="utf-8") as f:
        return f.read()


def liste(*argumente) -> dict:
    """pruef_design.mjs --liste mit den Argumenten (ohne Chrome). -> JSON der Ausgabe."""
    aus = subprocess.run([NODE, MJS, "--liste", *argumente], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout)


def zwilling_skript() -> str:
    """Skript, das der Hintergrund-Zwilling an jeden Zustand anhängt (Konstanten eingesetzt)."""
    aus = subprocess.run([NODE, "--input-type=module", "-e", ZWILLING, os.path.join(PRUEFEN, "zustaende", "gemeinsam.mjs")],
                         capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout)


def app_namen(konstante: str) -> list:
    """Schlüssel eines Objekts `const <konstante> = {…}` aus darstellung.js (Akzentfarben bzw. Hintergründe der App)."""
    with open(DARSTELLUNG, encoding="utf-8") as f:
        treffer = re.search(r"const " + konstante + r"\s*=\s*\{([^}]*)\}", f.read())
    return re.findall(r"(\w+)\s*:", treffer.group(1))


def kontrast_namen() -> list:
    """Namen aller Zustände der Liste, die an KONTRAST als neuer Kontrast-Zustand zu erkennen sind."""
    return sorted({z for n in liste()["phasen"].values() for z in n if KONTRAST.search(z)})


def gewaehlte_kombis(muster: str, *argumente) -> list:
    """Kombinationen (Name, bilder), in denen --nur muster mindestens einen Zustand wählt."""
    return [(k["name"], k["bilder"], k["gewaehlt"]) for k in liste("--nur", muster, *argumente)["kombis"] if k["gewaehlt"]]


def seite_von(name: str, zuordnung: dict) -> str:
    """Seite eines Zustands: aus der Zuordnung Bildname -> Seite der Liste, sonst der erste Teil des Namens."""
    return zuordnung.get(name.replace("/", "-"), name.split("/")[0])


@unittest.skipIf(OHNE_NODE, "nur im Quellprojekt mit Node")
class AppUndWerkzeugGleicheFarben(unittest.TestCase):
    """Grundlage der Matrix: Das Werkzeug kennt dieselben Akzentfarben wie die App (sonst fehlt eine Farbe still in jeder Messung)."""

    def test_akzentfarben_wie_in_der_app(self):
        """AKZENT_FARBEN in zustaende/gemeinsam.mjs = Schlüssel von AKZENTE in darstellung.js (6 Farben)."""
        with open(os.path.join(PRUEFEN, "zustaende", "gemeinsam.mjs"), encoding="utf-8") as f:
            werkzeug = json.loads(re.search(r"AKZENT_FARBEN\s*=\s*(\[[^\]]*\])", f.read()).group(1))
        self.assertEqual(werkzeug, app_namen("AKZENTE"))
        self.assertEqual(len(werkzeug), 6)

    def test_drei_hintergruende_in_der_app(self):
        """Die App bietet Verlauf, Aurora und Uni (Bezug für die Abdeckung je Hintergrund)."""
        self.assertEqual(sorted(app_namen("HINTERGRUENDE")), ["aurora", "uni", "verlauf"])


@unittest.skipIf(OHNE_NODE, "nur im Quellprojekt mit Node")
class KontrastZustand(unittest.TestCase):
    """Neuer Kontrast-Zustand: jede Akzentfarbe × jeder Hintergrund × Hell/Dunkel auf den repräsentativen Seiten, nur Messung."""

    @classmethod
    def setUpClass(cls):
        """Liste, Zustände und Skripte einmal lesen (Node-Aufrufe sind die teuren Schritte)."""
        cls.namen = kontrast_namen()
        cls.zuordnung = liste()["zustaende"]
        skript = zwilling_skript()
        cls.skripte = {n: skript for n in cls.namen}

    def test_es_gibt_kontrast_zustaende(self):
        """Mindestens ein Zwilling „<Zustand>/hintergruende“ steht in der Liste."""
        self.assertTrue(self.namen, "kein Zustand „<Zustand>/hintergruende“")

    def test_jede_pflichtseite_hat_einen(self):
        """Start, Tag, Monat und Einstellungen haben je einen Kontrast-Zustand."""
        seiten = {seite_von(n, self.zuordnung) for n in self.namen}
        for s in SEITEN_PFLICHT:
            with self.subTest(seite=s):
                self.assertIn(s, seiten)

    def test_blatt_oder_rueckfrage_dabei(self):
        """Ein Kontrast-Zustand misst ein offenes Blatt oder eine Rückfrage (Glas über dem Hintergrund)."""
        self.assertTrue([n for n in self.namen if BLATT.search(n)], self.namen)

    def test_skript_deckt_alle_akzente_und_hintergruende(self):
        """Jedes Kontrast-Skript setzt alle 6 Akzentfarben und alle 3 Hintergründe der App (Namen stehen nach dem Import im Skript)."""
        self.assertTrue(self.skripte, "keine Kontrast-Zustände in der Liste")
        for name, skript in self.skripte.items():
            for wert in app_namen("AKZENTE") + app_namen("HINTERGRUENDE"):
                with self.subTest(zustand=name, wert=wert):
                    self.assertIn(f'"{wert}"', skript)
            with self.subTest(zustand=name, wert="ho_hintergrund"):
                self.assertIn("ho_hintergrund", skript)

    def test_skript_misst_kontrast(self):
        """Gemessen wird wie in den Sonder-Zuständen (designMessen) oder mit eigener Kontrast-Rechnung, keine Bildreferenz je Kombination."""
        for name, skript in self.skripte.items():
            with self.subTest(zustand=name):
                self.assertRegex(skript, MESSUNG)

    def test_hell_und_dunkel(self):
        """Jeder Kontrast-Zustand läuft in einer hellen und einer dunklen Kombination oder schaltet die Farbe selbst um."""
        for name in self.namen:
            with self.subTest(zustand=name):
                kombis = [k for k, _b, _g in gewaehlte_kombis(f"^[^ ]+ {re.escape(name)}$")]
                selbst = "ho_farbe" in self.skripte.get(name, "")
                self.assertTrue(selbst or (any("-hell" in k for k in kombis) and any("-dunkel" in k for k in kombis)), kombis)

    def test_nie_mit_bildern_auch_nicht_im_gate(self):
        """Nur Messung: keine Kombination mit Bildern wählt einen Kontrast-Zustand, auch nicht mit --gate-bilder."""
        for schalter in ((), ("--gate-bilder",)):
            with self.subTest(schalter=schalter):
                mit_bild = [k for k, b, _g in gewaehlte_kombis(KONTRAST.pattern, *schalter) if b]
                self.assertEqual(mit_bild, [])

    def test_laufzeit_begrenzt(self):
        """Höchstens LAEUFE_HOECHSTENS Läufe (Zustand × Kombination) für alle Kontrast-Zustände zusammen."""
        self.assertLessEqual(sum(g for _k, _b, g in gewaehlte_kombis(KONTRAST.pattern)), LAEUFE_HOECHSTENS)

    def test_gewoehnliche_zustaende_unveraendert(self):
        """Die Zahl der übrigen Zustände bleibt: Der neue Zustand ersetzt nichts (Stand vor dem Auftrag: 477 in der Folge)."""
        folge = liste()["folge"]
        self.assertGreaterEqual(len([z for z in folge if not KONTRAST.search(z)]), 477)


@unittest.skipIf(OHNE_NODE, "nur im Quellprojekt mit Node")
class VerlaufErkennbar(unittest.TestCase):
    """Messwert „Verlauf im ersten Bildschirm erkennbar“: größter Farbabstand von 9 Punkten, Grenzwert als Konstante."""

    def test_messung_im_skript(self):
        """Ein Erkennbar-Zustand steht in der Liste, das Werkzeug misst einen Farbabstand und bewertet den Verlauf."""
        self.assertTrue([z for n in liste()["phasen"].values() for z in n if ERKENNBAR.search(z)], "kein Zustand „<Seite>/hintergrund-erkennbar“")
        self.assertRegex(lesen(MJS), FARBABSTAND)
        bewertet = re.search(r"ERKENNBAR_BEWERTET\s*=\s*(\[[^\]]*\])", lesen(os.path.join(PRUEFEN, "zustaende", "gemeinsam.mjs")))
        self.assertIn("verlauf", json.loads(bewertet.group(1)), "Verlauf wird nicht bewertet")

    def test_grenzwert_als_konstante(self):
        """Der Grenzwert steht als benannte Konstante im Werkzeug (CLAUDE.md: Zahlen als Konstanten), nicht als Zahl im Skript."""
        quellen = glob.glob(os.path.join(PRUEFEN, "**", "*.mjs"), recursive=True)
        text = "\n".join(lesen(q) for q in quellen)
        self.assertRegex(text, r"const\s+[A-Z_]*(FARBABSTAND|VERLAUF_ERKENNBAR|VERLAUF_ABSTAND|ERKENNBAR_GRENZE)[A-Z_]*\s*=\s*[\d{]")


@unittest.skipIf(OHNE_NODE, "nur im Quellprojekt mit Node")
class NacharbeitRunde2(unittest.TestCase):
    """Nacharbeit Runde 2 (06.12.2026): Hintergrund-Zwilling auch mit Glas aus, Kanten auf ganzen Pixeln zur Laufzeit."""

    def test_glas_aus_kombis_fahren_hintergruende(self):
        """Glas aus ändert die Flächenfarben: Alle 3 Glas-aus-Kombinationen fahren den Hintergrund-Zwilling."""
        self.assertEqual(len([k for k, _b, _g in gewaehlte_kombis(KONTRAST.pattern) if GLAS_AUS.search(k)]), 3)

    def test_akzent_zwilling_bleibt_ohne_glas_aus(self):
        """Der Akzente-Zwilling bleibt in den Akzente-Kombinationen (gemeinsame Fabrik zwilling)."""
        self.assertEqual([k for k, _b, _g in gewaehlte_kombis("/akzente$") if GLAS_AUS.search(k)], [])

    def test_zwilling_schaltet_glas_aus(self):
        """Der Zwilling läuft ohne SONDER_LAUF und schaltet das Glas darum selbst ab, wenn die Kombination es verlangt."""
        skript = zwilling_skript()
        self.assertIn("glasAus", skript)
        self.assertIn('"ho_glas"', skript)

    def test_zwilling_misst_kanten(self):
        """Kanten von Kopf, Leisten, Karten und Dialogen werden zur Laufzeit gemessen und als Art „kante“ gemeldet."""
        skript = zwilling_skript()
        self.assertIn('"kante"', skript)
        self.assertIn("getBoundingClientRect", skript)
        for teil in ("[role=dialog]", "[role=alertdialog]", "#inhalt .card"):   # Blatt und Rückfrage tragen die Rolle (blatt.js), nicht <dialog>
            with self.subTest(teil=teil):
                self.assertIn(teil, skript)


@unittest.skipUnless(os.path.exists(ABDECKUNG), "nur im Quellprojekt")
class DokuMatrix(unittest.TestCase):
    """doku/design/abdeckung-0512.md: Matrix Akzent × Hintergrund × Hell/Dunkel × Breite × Glas und gemessene Arten."""

    @classmethod
    def setUpClass(cls):
        """Matrix einmal lesen (in der Weitergabe fehlt doku/design, dann ist die Klasse übersprungen)."""
        cls.text = lesen(ABDECKUNG)

    def test_datei_da(self):
        """Die Matrix liegt in doku/design."""
        self.assertTrue(os.path.exists(ABDECKUNG), ABDECKUNG)

    def test_alle_achsen_genannt(self):
        """Jede Akzentfarbe, jeder Hintergrund, Hell, Dunkel, jede Prüfbreite und Glas an/aus stehen in der Matrix."""
        klein = self.text.lower()
        for wert in ["blau", "grün|gruen", "orange", "rot", "violett", "graphit", "verlauf", "aurora", "uni", "hell", "dunkel", "glas"] + BREITEN:
            with self.subTest(wert=wert):
                self.assertRegex(klein, wert)

    def test_messarten_genannt(self):
        """Kontrast, Überlappung und ganze Pixel bzw. Kanten sind als gemessene Arten genannt."""
        for art in ["kontrast", "überlapp|ueberlapp", "ganze pixel|kante"]:
            with self.subTest(art=art):
                self.assertRegex(self.text.lower(), art)

    def test_ist_tabelle(self):
        """Die Matrix ist eine Markdown-Tabelle (Kopf mit Trennzeile)."""
        self.assertRegex(self.text, r"\n\|[ :\-|]+\|\s*\n")


@unittest.skipUnless(os.path.exists(BEFUNDE), "nur im Quellprojekt")
class DokuBefunde(unittest.TestCase):
    """doku/design/befunde-0512.md: Befunde des --nur-Laufs auf dem Basis-Stand für die Fix-Runde."""

    def test_datei_da_und_nicht_leer(self):
        """Die Befundliste liegt vor und nennt Kontrast (auch „0 Befunde“ wäre eine Aussage, eine leere Datei nicht)."""
        self.assertTrue(os.path.exists(BEFUNDE), BEFUNDE)
        self.assertRegex(lesen(BEFUNDE).lower(), "kontrast")

    def test_verlauf_messwert_genannt(self):
        """Der Messwert „Verlauf erkennbar“ steht mit Ergebnis im Bericht (rot auf dem alten Stand ist erwartet)."""
        text = lesen(BEFUNDE).lower()
        self.assertRegex(text, r"verlauf")
        self.assertRegex(text, r"farbabstand|abstand")

    def test_aurora_als_offener_befund(self):
        """Das Modell --bg-schlimm ohne --acc-2/--acc-3 bei Aurora steht als offener Befund, nicht nur als Grenze (Ergebnis kann falsch grün sein)."""
        teile = lesen(BEFUNDE).split("## Offene Befunde", 1)
        self.assertEqual(len(teile), 2, "Abschnitt „Offene Befunde“ fehlt")
        self.assertIn("--acc-2", teile[1].split(chr(10) + "## ", 1)[0])


class DokuOhnePrivates(unittest.TestCase):
    """Beide Dateien ohne Heimnetz-Adressen (CLAUDE.md, Grenzen); Personennamen prüft test_urheber.NamenNirgends für alle Dateien."""

    def test_keine_adressen(self):
        """Keine IPv4-Adressen außer 127.0.0.1."""
        for pfad in (ABDECKUNG, BEFUNDE):
            if not os.path.exists(pfad):
                continue
            text = lesen(pfad)
            with self.subTest(datei=os.path.basename(pfad)):
                self.assertIsNone(HEIMNETZ.search(text))


if __name__ == "__main__":
    unittest.main()
