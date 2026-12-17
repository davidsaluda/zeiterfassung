# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag 29.11.2026, Team werkzeug: Prüf- und Bauwerkzeuge (Sperrliste der Weitergabe, Testflackern, Emulator-Fassung, Bildvergleich, Design-Gate).
Private Beispielwerte sind zusammengesetzt: Diese Datei geht mit in die Weitergabe, deren Prüfung jede solche Zeile meldet."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

try:
    from werkzeuge.bauen import weitergabe_bauen                                        # fehlt in der Weitergabe-Kopie selbst
except ImportError:
    weitergabe_bauen = None


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class SperrlisteAuchFuerErzeugteTexte(unittest.TestCase):
    """W6: Die volle Suite prüft schon den kopierten Quelltext (test_sicherheit_weitergabe.SperrlisteSchonInDerSuite). Die Texte, die der Bau
    selbst erzeugt (compose.yaml, .gitignore der Kopie, compose.yaml im Server-Zip, README des App-Repos), sah die Sperrliste bisher erst im Bau."""

    def erzeugte_texte(self) -> dict:
        """Name -> Text aller Dateien, die weitergabe_bauen ohne Vorlage in der Quelle schreibt oder beim Bau verändert."""
        with open(os.path.join(weitergabe_bauen.QUELLE, "mobil", "web", "APP-REPO.md"), encoding="utf-8") as f:
            app_repo = f.read().replace(weitergabe_bauen.PAGES_PLATZHALTER, weitergabe_bauen.pages_adresse())
        return {"compose.yaml": weitergabe_bauen.COMPOSE, ".gitignore": weitergabe_bauen.GITIGNORE,
                weitergabe_bauen.NAS_ZIP + "/compose.yaml": weitergabe_bauen.nas_compose(), "App-Repo README.md": app_repo}

    def test_erzeugte_texte_ohne_fund(self):
        funde = [f for name, text in self.erzeugte_texte().items() for f in weitergabe_bauen.zeilen_funde(name, text.encode("utf-8"))]
        self.assertEqual(funde, [])

    def test_fund_in_einem_erzeugten_text(self):
        """Gegenprobe: Ein Treffer der Sperrliste in einer erzeugten Vorlage wird rot."""
        with mock.patch.object(weitergabe_bauen, "COMPOSE", weitergabe_bauen.COMPOSE + "# Ablage /volume" + "1/docker\n"):
            funde = [f for name, text in self.erzeugte_texte().items() for f in weitergabe_bauen.zeilen_funde(name, text.encode("utf-8"))]
        self.assertEqual([f.split(":")[0] for f in funde], ["compose.yaml"])


HIER = os.path.dirname(os.path.abspath(__file__))
CHROME_PROFIL = re.compile(r"--user-data-dir=\{(\w+)\}")                       # Chrome-Profil in einem Ordner des Tests (f-String)


def profil_ordner_ohne_nachsicht(text: str) -> list:
    """Zeilennummern, an denen ein Chrome-Profil in einem TemporaryDirectory liegt, das beim Löschen Fehler nicht übergeht
    (das nächste TemporaryDirectory davor, das den Ordner des Profils bindet, ohne ignore_cleanup_errors=True)."""
    zeilen, funde = text.splitlines(), []
    for nr, zeile in enumerate(zeilen):
        treffer = CHROME_PROFIL.search(zeile)
        if not treffer:
            continue
        bindung = re.compile(r"TemporaryDirectory\(.*\) as " + treffer.group(1) + r"\b")
        davor = next((z for z in reversed(zeilen[:nr]) if bindung.search(z)), None)
        if davor is not None and "ignore_cleanup_errors=True" not in davor:
            funde.append(nr + 1)
    return funde


class ChromeProfilAufraeumen(unittest.TestCase):
    """W2: Chrome gibt sein Profil unter Last verzögert frei (WinError 145 beim Löschen); ein Test darf daran nicht rot werden.
    Jeder Testordner mit einem Chrome-Profil übergeht darum Fehler beim Aufräumen (der Temp-Ordner räumt pruef_design.alte_temp_ordner_loeschen)."""

    def test_jedes_profil_im_testordner_mit_nachsicht(self):
        funde = {}
        for pfad in sorted(glob.glob(os.path.join(HIER, "test_*.py"))):
            with open(pfad, encoding="utf-8") as f:
                stellen = profil_ordner_ohne_nachsicht(f.read())
            if stellen:
                funde[os.path.basename(pfad)] = stellen
        self.assertEqual(funde, {})

    def test_erkennt_fehlende_nachsicht(self):
        streng = 'with tempfile.TemporaryDirectory(prefix="p-") as ordner:\n    run([B, f"--user-data-dir={ordner}/profil"])\n'
        self.assertEqual(profil_ordner_ohne_nachsicht(streng), [2])
        self.assertEqual(profil_ordner_ohne_nachsicht(streng.replace('"p-")', '"p-", ignore_cleanup_errors=True)')), [])


class EmulatorWaehltSeineApk(unittest.TestCase):
    """W3: Die Release-APK enthält nur arm64-v8a und lässt sich im x86_64-Emulator nicht installieren (gewollt). pruef_emulator.py installiert
    darum je nach ABI des Geräts selbst die Emulator-Fassung (gradlew assembleRelease -Pemulator, build/android-emulator/) oder die Release-APK."""

    def setUp(self):
        """Lädt pruef_emulator.py frisch; überspringt den Test außerhalb des Quellprojekts."""
        import importlib.util
        pfad = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_emulator.py")
        if not os.path.isfile(pfad):
            self.skipTest("nur im Quellprojekt")
        spez = importlib.util.spec_from_file_location("pruef_emulator_2911", pfad)
        self.emu = importlib.util.module_from_spec(spez)
        with mock.patch("sys.argv", ["pruef_emulator.py"]):
            spez.loader.exec_module(self.emu)

    def test_x86_64_bekommt_die_emulator_fassung(self):
        self.assertEqual(self.emu.apk_fuer("x86_64"), self.emu.EMULATOR_APK)

    def test_handy_bekommt_die_release_apk(self):
        self.assertEqual(self.emu.apk_fuer("arm64-v8a"), self.emu.RELEASE_APK)

    def test_emulator_fassung_wie_im_bau(self):
        sys.path.insert(0, os.path.join(HIER, ".."))                                   # Stammordner: alles_bauen (fehlt in der Weitergabe)
        try:
            import alles_bauen
        except ImportError:
            self.skipTest("nur im Quellprojekt")
        self.assertEqual(os.path.normcase(self.emu.EMULATOR_APK), os.path.normcase(alles_bauen.EMULATOR_APK))
        self.assertEqual(os.path.normcase(self.emu.RELEASE_APK), os.path.normcase(alles_bauen.APK))


MJS = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs")


def mjs_funktion(kopf: str) -> str:
    """Quelltext einer Funktion in pruef_design.mjs vom Kopf bis zur ersten Zeile, die nur „}“ enthält."""
    with open(MJS, encoding="utf-8") as f:
        quelle = f.read()
    teil = quelle[quelle.index(kopf):]
    return teil[:re.search(r"\n\}\n", teil).end()]


def node_json(programm: str):
    """Führt programm mit node aus und liefert die JSON-Ausgabe."""
    return json.loads(subprocess.run(["node", "-"], input=programm, capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(shutil.which("node") and os.path.isfile(MJS), "node oder pruef_design.mjs fehlt")
class BildErstNachFertigemRaster(unittest.TestCase):
    """W1: Das erste Bild eines Wiki-Ausschnitts wich manchmal von den folgenden ab. Beleg 28.11.2026: sicherung/app-pruefen-ok (375 px, dunkel)
    in zwei Varianten (untere Feldzeile 6 Stufen dunkler, Seite und DOM gleich); mit drei Aufnahmen davor in 4 von 4 Läufen gleich.
    aufnehmen() nimmt jeden Ausschnitt (clip: Wiki, Schalter ausschnitt) darum, bis zwei nacheinander byte-gleich sind."""

    def lauf(self, folge: list) -> dict:
        """bisGleich über eine Folge von Bildern (Texte); -> {bild: Ergebnis, aufnahmen: Zahl der Aufnahmen}."""
        return node_json(mjs_funktion("async function bisGleich(") + f"""
const folge = {json.dumps(folge)}; let n = 0;
bisGleich(async () => folge[Math.min(n++, folge.length - 1)], 4).then(bild => console.log(JSON.stringify({{bild, aufnahmen: n}})));""")

    def test_zwei_gleiche_sofort(self):
        self.assertEqual(self.lauf(["a", "a"]), {"bild": "a", "aufnahmen": 2})

    def test_erstes_bild_zu_frueh(self):
        self.assertEqual(self.lauf(["früh", "fertig", "fertig"]), {"bild": "fertig", "aufnahmen": 3})

    def test_unruhig_endet_nach_den_versuchen(self):
        self.assertEqual(self.lauf(["a", "b", "c", "d", "e", "f"]), {"bild": "d", "aufnahmen": 4})

    def test_nur_der_wiki_ausschnitt_wartet(self):
        """Nur ein Ausschnitt (clip) wartet auf zwei gleiche Bilder; weitere Ganzseitenbilder verschoben hohe Seiten (monat/aufgeklappt, 1280 px).
        Seit W0 (08.12.2026) nimmt ganzeSeite das eine Ganzseitenbild auf (tests/test_werkzeug_ganzseite_0812.py)."""
        self.assertIn("return clip ? await bisGleich(bild, RASTER_VERSUCHE, name) : await ganzeSeite(bild, name);", mjs_funktion("async function aufnehmen("))

    def warnungen(self, folge: list) -> list:
        """Warnungen (console.warn) von bisGleich über folge mit dem Namen „sicherung/app“; -> Liste der Texte."""
        return node_json(mjs_funktion("async function bisGleich(") + f"""
const folge = {json.dumps(folge)}, w = []; let n = 0; console.warn = t => w.push(t);
bisGleich(async () => folge[Math.min(n++, folge.length - 1)], 4, "sicherung/app").then(() => console.log(JSON.stringify(w)));""")

    def test_dauerhaft_unruhig_wird_gemeldet(self):
        """Nie zwei gleiche Bilder: Warnung mit Namen, damit anhaltende Unruhe nicht still im letzten Bild verschwindet."""
        w = self.warnungen(list("abcd"))
        self.assertEqual(len(w), 1)
        self.assertIn("sicherung/app", w[0])

    def test_erneuern_kennt_den_namen(self):
        """ruhigAufnehmen ist eine eigene Funktion: name muss Parameter sein, sonst bricht --erneuern mit ReferenceError ab."""
        kopf = mjs_funktion("async function ruhigAufnehmen(").splitlines()[0]
        self.assertRegex(kopf, r"\(bild, text, ausschnitt = null, name = \"\", maske = false\)")
        self.assertIn("ruhigAufnehmen(neu, textBild, ausschnitt, name, true)", mjs_funktion("async function kachelMessen("))

    def test_ruhig_ohne_warnung(self):
        self.assertEqual(self.warnungen(["a", "b", "b"]), [])

    def test_jeder_aufruf_nennt_den_namen(self):
        """Alle Aufrufe von aufnehmen() geben einen Bildnamen mit (auch ohne Ausschnitt, z. B. erkennbarMessen), sonst nennt die Warnung keinen Zustand."""
        with open(MJS, encoding="utf-8") as f:
            quelle = f.read()
        self.assertEqual(len(re.findall(r"await aufnehmen\(\w+_QUALITAET, (?:ausschnitt|wahl|null), (?!\"\")", quelle)), len(re.findall(r"await aufnehmen\(", quelle)))


if __name__ == "__main__":
    unittest.main()
