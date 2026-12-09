# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Abdeckung der Design-Prüfung (Debugging 29.11.2026): Schrift 200 % meldet Befunde, 288 px entfällt (unter 320 CSS-px),
die neuen Dialoge laufen in allen Akzentfarben, zusätzliche Bildbreiten nur im Release-Gate."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MJS = os.path.join(HIER, "werkzeuge", "pruefen", "pruef_design.mjs")
sys.path.insert(0, HIER)
try:
    import pruef_design
except ImportError:                                                # fehlt in der Weitergabe-Kopie
    pruef_design = None
GATE_BREITEN = ["handy-390", "handy-430", "handy-768", "web-1920"]   # Bilder nur im Release-Gate (Entscheidung des Entwicklers 29.11.2026)


def liste(*argumente) -> dict:
    """pruef_design.mjs --liste mit den Argumenten, ohne Chrome. -> JSON der Ausgabe."""
    aus = subprocess.run([shutil.which("node"), MJS, "--liste", *argumente], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout)


@unittest.skipIf(not os.path.exists(MJS) or not shutil.which("node"), "nur im Quellprojekt mit Node")
class GrosseSchriftGeprueft(unittest.TestCase):
    """WCAG 1.4.4: Schrift 200 % meldet Befunde wie jede Kombination (kein „beobachten“ mehr, Debugging 29.11.2026 Runde 2). 288 px
    (375 px bei Zoom 130 %) liegt unter 320 CSS-px, der Grenze von WCAG 1.4.10, und entfällt."""

    def test_keine_kombination_beobachtet(self):
        """Keine Kombination nimmt Stellen nur auf, ohne Befund."""
        self.assertEqual([k["name"] for k in liste()["kombis"] if k.get("beobachten")], [])

    def test_schrift200_vorhanden(self):
        """Schrift 200 % am Handy wird weiter geprüft."""
        self.assertIn("handy-375-schrift200-dunkel", [k["name"] for k in liste()["kombis"]])

    def test_schrift130_auch_tablet_und_rechner(self):
        """Design-Abschluss 30.11.2026: Schrift 130 % auch bei 768 px (Tablet) und 1280 px (Rechner), nicht nur am Handy; nur Messung."""
        kombis = {k["name"]: k for k in liste()["kombis"]}
        for name in ("handy-768-schrift130-dunkel", "web-1280-schrift130-dunkel"):
            with self.subTest(name=name):
                self.assertIn(name, kombis)
                self.assertFalse(kombis[name]["bilder"])

    def test_unter_320_px_keine_kombination(self):
        """Keine Kombination unter 320 CSS-px (288 px entfällt); Zoom 985 und 640 px bleiben."""
        namen = [k["name"] for k in liste()["kombis"]]
        self.assertNotIn("handy-288-zoom130-dunkel", namen)
        self.assertIn("web-985-zoom130-dunkel", namen)
        self.assertIn("handy-640-zoom200-dunkel", namen)

    def test_kein_toter_rest(self):
        """Der Mechanismus „beobachten“ ist ganz entfernt."""
        with open(MJS, encoding="utf-8") as f:
            self.assertNotIn("beobacht", f.read())


# Dialoge und Zustände vom 29.11.2026, die bisher nur in Blau liefen (Urlaubsantrag Aufteilung, Elternzeit-Kürzung, Vorlagen,
# Über die App/Fehlerprotokoll, Umzug, Tastenkürzel, Sicherungs-Band)
AKZENT_ZUSTAENDE = ["urlaub/planen-aufteilung", "urlaub/elternzeit-gekuerzt", "tag/elternzeit-urlaub", "einstellungen/arbeitszeit-vorlage",
                    "leer/start-einrichtung-vorlage", "einstellungen/ueber-fehler", "einstellungen/ueber-leeren-rueckfrage", "leer/start-umzug",
                    "start/kuerzel-uebersicht", "woche/sichern-band", "woche/sichern-band-sync"]


@unittest.skipIf(not os.path.exists(MJS) or not shutil.which("node"), "nur im Quellprojekt mit Node")
class AkzenteInDialogen(unittest.TestCase):
    """Kontrast WCAG AA je Akzentfarbe auch in den neuen Dialogen: je Zustand ein Zwilling „<Zustand>/akzente“ in derselben Phase."""

    def test_zwilling_in_derselben_phase(self):
        """Jeder Zwilling steht in der Phase seines Zustands."""
        phasen = liste()["phasen"]
        for z in AKZENT_ZUSTAENDE:
            with self.subTest(z):
                phase = next(p for p, namen in phasen.items() if z in namen)
                self.assertIn(z + "/akzente", phasen[phase])

    def test_nur_in_den_akzente_kombinationen(self):
        """Der Zwilling läuft in den Akzente-Kombinationen (hell, dunkel, Handy, Web), nie in Glas aus oder den gewöhnlichen."""
        muster = "^[^ ]+ urlaub/planen-aufteilung/akzente$"
        gewaehlt = {k["name"]: k["gewaehlt"] for k in liste("--nur", muster)["kombis"] if k["gewaehlt"]}
        self.assertEqual(sorted(gewaehlt), ["handy-375-akzente-dunkel", "handy-375-akzente-hell", "web-1280-akzente-dunkel", "web-1280-akzente-hell"])


@unittest.skipIf(pruef_design is None or not shutil.which("node"), "nur im Quellprojekt mit Node")
class GateBilder(unittest.TestCase):
    """Zusätzliche Bilder bei 390, 430, 768 und 1920 px (hell und dunkel) nur im Release-Gate, eigener Schalter."""

    def bilder(self, *argumente) -> dict:
        """Kombination -> ob sie Bilder aufnimmt (Standard-Kombinationen ohne Zusatz)."""
        return {k["name"]: k["bilder"] for k in liste(*argumente)["kombis"] if re.fullmatch(r"(handy|web)-\d+-(dunkel|hell)", k["name"])}

    def test_ohne_schalter_nur_375_und_1280(self):
        """Gewöhnliche Läufe bleiben bei 375 und 1280 px."""
        mit = sorted(n for n, b in self.bilder().items() if b)
        self.assertEqual(mit, ["handy-375-dunkel", "handy-375-hell", "web-1280-dunkel", "web-1280-hell"])

    def test_mit_schalter_auch_die_gate_breiten(self):
        """Mit dem Schalter nehmen auch 390, 430, 768 und 1920 px hell und dunkel Bilder auf, 360 px nicht."""
        b = self.bilder(pruef_design.GATE_BILDER)
        for breite in GATE_BREITEN + ["handy-375", "web-1280"]:
            for farbe in ("hell", "dunkel"):
                self.assertTrue(b[f"{breite}-{farbe}"], f"{breite}-{farbe}")
        self.assertFalse(b["handy-360-dunkel"])

    def test_schalter_ist_bekannt(self):
        """pruef_design.py nimmt den Schalter an (ohne Wert)."""
        self.assertIs(pruef_design.SCHALTER[pruef_design.GATE_BILDER], False)

    def test_gate_setzt_den_schalter(self):
        """Das Release-Gate (--gate) gibt den Schalter an pruef_design.mjs weiter, voll wie mit Auswahl der Seiten."""
        for dateien in (None, ["app/web/seiten/urlaub.js"]):
            with self.subTest(dateien), mock.patch.object(pruef_design, "_liste", return_value={"zustaende": {"urlaub": "urlaub", "start": "start"}}),                     mock.patch.object(pruef_design, "geaenderte_dateien", return_value=dateien), mock.patch("builtins.print"):
                self.assertIn(pruef_design.GATE_BILDER, pruef_design._gate_auswaehlen("node", [pruef_design.GATE]))



def funktion(name: str) -> str:
    """Quelltext der Funktion name in pruef_design.mjs (von ihrer Kopfzeile bis zur nächsten Zeile, die mit „}“ beginnt)."""
    with open(MJS, encoding="utf-8") as f:
        quelle = f.read()
    treffer = re.search(rf"^(async )?function {name}\(.*?^}}", quelle, re.S | re.M)
    return treffer.group(0) if treffer else ""


@unittest.skipIf(not os.path.exists(MJS), "nur im Quellprojekt")
class GateReferenzRuhig(unittest.TestCase):
    """Eine neue Gate-Referenz entsteht wie bei --erneuern erst aus zwei gleichen Bildern; sonst Befund, damit kein flackerndes Bild
    zur Referenz wird und das Gate im selben Lauf grün meldet."""

    def test_gate_referenz_nur_mit_zwei_gleichen_bildern(self):
        """referenzFehlt ruft bei einer Gate-Breite ruhigAufnehmen und meldet einen Befund, wenn die Seite nicht zur Ruhe kommt."""
        rumpf = funktion("referenzFehlt")
        self.assertIn("ruhigAufnehmen(", rumpf)
        self.assertRegex(rumpf, r"if \(!ruhig\)[^\n]*melden\(")

    def test_aufrufer_warten(self):
        """Beide Aufrufer warten auf referenzFehlt (sonst fehlt der Befund in der Zählung am Ende)."""
        for aufrufer in ("kachelMessen", "wikiAusschnitt"):
            self.assertIn("await referenzFehlt(", funktion(aufrufer), aufrufer)


def gate_bild(name: str) -> bool:
    """gateBild aus pruef_design.mjs mit gesetztem Schalter --gate-bilder in Node ausgewertet. -> ob das Bild eine Gate-Referenz bekommt."""
    with open(MJS, encoding="utf-8") as f:
        zeilen = [z for z in f.read().splitlines() if z.startswith(("const GATE_BILDER", "const gateBild"))]
    skript = "\n".join(["const hat = () => true;", *zeilen, f"process.stdout.write(String(gateBild({json.dumps(name)})));"])
    aus = subprocess.run([shutil.which("node"), "-e", skript], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True)
    return aus.stdout == "true"


@unittest.skipIf(not os.path.exists(MJS) or not shutil.which("node"), "nur im Quellprojekt mit Node")
class GateBildOhneWiki(unittest.TestCase):
    """Wiki-Ausschnitte bekommen keine Gate-Referenz: wikiAusschnitt übergibt keinen Text, writeFileSync(textRef, undefined) würfe sonst."""

    def test_gate_breite_ja(self):
        """Gewöhnliches Bild einer Gate-Breite bekommt eine Gate-Referenz."""
        self.assertTrue(gate_bild("handy-390-dunkel--start.jpg"))

    def test_wiki_ausschnitt_nein(self):
        """Wiki-Ausschnitt mit Gate-Breite im Namen bekommt keine."""
        self.assertFalse(gate_bild("handy-390-dunkel--wiki-jahr.jpg"))



def schwelle_fuer(name: str) -> dict:
    """schwelleFuer aus pruef_design.mjs (mit dem Block Feld-Vergleich) in Node ausgewertet, Schalter --gate-bilder gesetzt. -> Schwelle für das Bild."""
    with open(MJS, encoding="utf-8") as f:
        quelle = f.read()
    block = quelle[quelle.index("// ---- Feld-Vergleich"):quelle.index("// ---- Ende Feld-Vergleich")]
    zeilen = [z for z in quelle.splitlines() if z.startswith(("const GATE_BILDER", "const gateBreite", "const gateBild", "const schwelleFuer"))]
    skript = "\n".join(["const hat = () => true;", *zeilen, block, f"process.stdout.write(JSON.stringify(schwelleFuer({json.dumps(name)})));"])
    aus = subprocess.run([shutil.which("node"), "-e", skript], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True)
    return json.loads(aus.stdout)


@unittest.skipIf(not os.path.exists(MJS) or not shutil.which("node"), "nur im Quellprojekt mit Node")
class StrengerVergleichNurGateBreiten(unittest.TestCase):
    """W4: Die strenge Schwelle gilt nur für Bilder der Gate-Breiten. Ohne captureBeyondViewport entstehen seit W0 alle Ganzseitenbilder;
    375 und 1280 px und Wiki-Ausschnitte behalten die gewöhnliche Schwelle, damit die gewollten Referenzen grün bleiben."""

    def test_gate_breite_streng(self):
        """390, 430, 768 und 1920 px: Schwelle 3."""
        for name in GATE_BREITEN:
            with self.subTest(name):
                self.assertEqual(schwelle_fuer(f"{name}-hell--monat.jpg"), {"hell": 3, "farbe": 3})

    def test_sonst_gewoehnlich(self):
        """375 und 1280 px und Wiki-Ausschnitte: Schwelle 4."""
        for name in ("handy-375-dunkel--monat.jpg", "web-1280-hell--jahr.jpg", "handy-390-dunkel--start--wiki-start.jpg"):
            with self.subTest(name):
                self.assertEqual(schwelle_fuer(name), {"hell": 4, "farbe": 4})

    def test_aufnahme_ohne_ueberhang(self):
        """aufnehmen nimmt Ganzseitenbilder mit dem Fenster auf Seitenhöhe auf (ganzeSeite), seit W0 (08.12.2026) an allen Breiten, nicht mehr
        nur an den Gate-Breiten; Einzelheiten tests/test_werkzeug_ganzseite_0812.py."""
        rumpf = funktion("aufnehmen")
        self.assertNotIn("gateBreite(name)", rumpf)
        self.assertIn("ganzeSeite(", rumpf)


@unittest.skipIf(not shutil.which("node"), "nur mit Node")
class JahresachseBeiGrosserSchrift(unittest.TestCase):
    """Schrift 200 % (24 px) am Handy: Die groben KW-Marken des Jahres („KW 1“, „KW 11“ …, je 10 KW) lagen aufeinander. Seit dem Merge mit
    kachel-schrift entfällt der Text einer Marke, der an den vorigen stieße (gzFreieTexte, die Linie bleibt); bei 12 px bleibt die Achse wie bisher."""

    def bild(self, breite, schrift):
        """Gleitzeit-Verlauf eines Jahres (gzBildSvg) mit Breite und Schrift."""
        from tests.test_ui_zeit import GleitzeitZeitraum
        v = {"jahr": 2026, "punkte": GleitzeitZeitraum.PUNKTE, "plus_min": 2400, "minus_min": 600}
        hilfe = GleitzeitZeitraum()
        return hilfe.js(f"gzBildSvg({json.dumps(v)}, {breite}, {schrift})"), hilfe

    def test_grosse_schrift_ohne_ueberlappung(self):
        """311 Einheiten breit (Karte bei 375 px), 24 px: grobe Marken mit Lücke nebeneinander, mindestens zwei."""
        bild, hilfe = self.bild(311, 24)
        b = hilfe.marken_bereiche(bild, 24)
        self.assertGreaterEqual(len(b), 2)
        self.assertTrue(all(r < l for (_, r), (l, _) in zip(b, b[1:])), b)

    def test_normale_schrift_unveraendert(self):
        """12 px: alle groben Marken KW 1, 11, 21, 31, 41, 51 wie bisher."""
        bild, _ = self.bild(311, 12)
        self.assertEqual(re.findall(r'<g class="kw grob[^"]*">.*?>([^<]*)</text>', bild), ["KW 1", "KW 11", "KW 21", "KW 31", "KW 41", "KW 51"])

    def test_marken_im_bild(self):
        """Kachel Gleitzeit bei 200 % (test_gegen_kacheln.Schrift): „KW 51“ ragte 6 px rechts aus dem Bild, weil nur der feste Randabstand
        den Anker wählte. Jeder grobe Text liegt ganz im Bild, bei jeder Breite und Schrift."""
        for breite in (280, 311, 328, 360):
            for schrift in (12, 16, 24):
                bild, hilfe = self.bild(breite, schrift)
                for links, rechts in hilfe.marken_bereiche(bild, schrift):
                    with self.subTest(breite=breite, schrift=schrift):
                        self.assertGreaterEqual(links, 0)
                        self.assertLessEqual(rechts, breite)


@unittest.skipIf(not os.path.exists(MJS), "nur im Quellprojekt")
class FokusNachGrosserSchrift(unittest.TestCase):
    """Design-Abschluss 30.11.2026: Bei Schrift 200 % lag ein Feld mit Fokus zeitweise 1 bis 7 px unter dem Bildrand (leer/sync-passwort-neu-zu-kurz,
    monat/tag-notiz-fokus, nur im vollen Lauf). Die Prüfung vergrößert die Schrift erst nach dem Klick-Skript; was die Seite danach noch nachzeichnet,
    wuchs nach dem neuen Fokus. Erst vergrößern, bis die Lage ruhig ist, dann den Fokus neu setzen und messen."""

    def quelle(self):
        """Quelltext von pruef_design.mjs."""
        with open(MJS, encoding="utf-8") as f:
            return f.read()

    def test_schrift_bis_die_lage_ruhig_ist(self):
        q = self.quelle()
        self.assertIn("window.__schriftRuhig = async f =>", q)
        hilfe = q.split("window.__schriftRuhig = async f =>", 1)[1].split(chr(10), 1)[0]
        self.assertIn("__schrift(f)", hilfe)
        self.assertIn("__lage()", hilfe)

    def test_fokus_erst_nach_ruhiger_lage(self):
        messen = self.quelle().split("async function messen(", 1)[1].split(chr(10) + "async function ", 1)[0]
        self.assertLess(messen.index("await __schriftRuhig("), messen.index("a.blur(); a.focus();"))


if __name__ == "__main__":
    unittest.main()
