# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Team werkzeug (Auftrag 29.11.2026), unabhängig vom Team geschrieben: Grenzfälle der Emulator-Wahl (W3), des Wartens auf zwei
gleiche Bilder (W1), der Schein-Uhr im Start-Wächter-Test (W2) und der Sperrliste für erzeugte Texte (W6). Rechenkern und Routen sind nicht berührt.
Private Beispielwerte sind zusammengesetzt: Diese Datei geht mit in die Weitergabe, deren Prüfung jede solche Zeile meldet."""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
EMULATOR = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_emulator.py")
MJS = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs")
NODE = shutil.which("node")


def emulator_laden():
    """Lädt pruef_emulator.py ohne Befehl (sys.argv leer), damit beim Laden nichts mit adb geschieht."""
    spez = importlib.util.spec_from_file_location("pruef_emulator_gegen_2911", EMULATOR)
    modul = importlib.util.module_from_spec(spez)
    with mock.patch("sys.argv", ["pruef_emulator.py"]):
        spez.loader.exec_module(modul)
    return modul


@unittest.skipUnless(os.path.isfile(EMULATOR), "nur im Quellprojekt")
class InstallierenWaehltNachGeraet(unittest.TestCase):
    """W3: „installieren“ liest die ABI des Geräts und installiert die passende APK; ohne bereites Gerät oder ohne APK installiert es nichts."""

    def setUp(self):
        """Lädt das Werkzeug für den Emulator."""
        self.emu = emulator_laden()

    def installieren(self, getprop: str, vorhanden=True) -> tuple:
        """Führt „installieren“ mit einer Attrappe für adb aus. getprop: Ausgabe von adb shell getprop. -> (Ausgabe, Liste der adb-Aufrufe)"""
        aufrufe = []

        def adb(*a, roh=False):
            """Ersatz für adb: merkt den Aufruf und liefert für getprop die vorgegebene Ausgabe, sonst „Success“."""
            aufrufe.append(a)
            return getprop if a[:2] == ("shell", "getprop") else "Success\r\n"
        ausgabe = io.StringIO()
        with mock.patch.object(self.emu, "adb", adb), mock.patch.object(self.emu.os.path, "isfile", return_value=vorhanden), \
                contextlib.redirect_stdout(ausgabe):
            self.emu.lauf("installieren", [])
        return ausgabe.getvalue(), aufrufe

    def installiert(self, aufrufe) -> list:
        """Pfade der APKs, die per adb install installiert wurden."""
        return [a[-1] for a in aufrufe if a[0] == "install"]

    def test_emulator_mit_windows_zeilenende(self):
        _, aufrufe = self.installieren("x86_64\r\n")
        self.assertEqual(self.installiert(aufrufe), [self.emu.EMULATOR_APK])

    def test_handy_bekommt_release_apk(self):
        _, aufrufe = self.installieren("arm64-v8a\n")
        self.assertEqual(self.installiert(aufrufe), [self.emu.RELEASE_APK])

    def test_kein_geraet_installiert_nichts(self):
        aus, aufrufe = self.installieren("adb.exe: no devices/emulators found\r\n")
        self.assertEqual(self.installiert(aufrufe), [])
        self.assertIn("Kein Gerät bereit", aus)

    def test_mehrere_geraete_installiert_nichts(self):
        aus, aufrufe = self.installieren("error: more than one device/emulator\n")
        self.assertEqual(self.installiert(aufrufe), [])
        self.assertIn("Kein Gerät bereit", aus)

    def test_leere_antwort_installiert_nichts(self):
        aus, aufrufe = self.installieren("")
        self.assertEqual(self.installiert(aufrufe), [])
        self.assertIn("Kein Gerät bereit", aus)

    def test_fehlende_apk_installiert_nichts(self):
        aus, aufrufe = self.installieren("x86_64\n", vorhanden=False)
        self.assertEqual(self.installiert(aufrufe), [])
        self.assertIn("APK fehlt", aus)
        self.assertIn("-Pemulator", aus)

    def test_ohne_android_sdk_ohne_traceback(self):
        """Fehlt adb (kein Android-SDK), meldet „installieren“ das in einer Zeile statt mit einem Traceback (Regel: Skripte robust)."""
        ausgabe = io.StringIO()
        with mock.patch.object(self.emu.subprocess, "run", side_effect=FileNotFoundError(2, "Das System kann die Datei nicht finden")), \
                contextlib.redirect_stdout(ausgabe):
            try:
                self.emu.lauf("installieren", [])
            except FileNotFoundError as fehler:
                self.fail(f"Traceback statt Meldung: {fehler!r}")
        self.assertTrue(ausgabe.getvalue().strip())

    def test_32_bit_emulator_nicht_als_x86_64(self):
        """Nur x86_64 bekommt die Emulator-Fassung; ein Gerät mit x86 (32 Bit) ist nicht der Emulator am Rechner."""
        self.assertEqual(self.emu.apk_fuer("x86"), self.emu.RELEASE_APK)


def bis_gleich_quelle() -> str:
    """RASTER_VERSUCHE und bisGleich aus pruef_design.mjs (Kopf bis zur ersten Zeile, die nur „}“ enthält)."""
    with open(MJS, encoding="utf-8") as f:
        quelle = f.read()
    konstante = re.search(r"^const RASTER_VERSUCHE = \d+;$", quelle, re.M).group(0)
    teil = quelle[quelle.index("async function bisGleich("):]
    return konstante + "\n" + teil[:re.search(r"\n\}\n", teil).end()]


@unittest.skipUnless(NODE and os.path.isfile(MJS), "node oder pruef_design.mjs fehlt")
class ZweiGleicheBilderGrenzfaelle(unittest.TestCase):
    """W1: bisGleich nimmt Bilder, bis eins wiederkommt (Befund 89; vorher nur zwei nacheinander), höchstens RASTER_VERSUCHE; Fehler der Aufnahme gehen nicht verloren."""

    def lauf(self, folge: list, versuche: str = "") -> dict:
        """bisGleich über folge (Texte; „!“ wirft einen Fehler). versuche: zweites Argument als JS oder leer (Vorgabe). -> {bild|fehler, aufnahmen}"""
        programm = bis_gleich_quelle() + f"""
const folge = {json.dumps(folge)}; let n = 0;
const nehmen = async () => {{ const b = folge[Math.min(n++, folge.length - 1)]; if (b === "!") throw new Error("Aufnahme kaputt"); return b; }};
bisGleich(nehmen{", " + versuche if versuche else ""}).then(bild => console.log(JSON.stringify({{bild, aufnahmen: n}})),
  e => console.log(JSON.stringify({{fehler: e.message, aufnahmen: n}})));"""
        aus = subprocess.run([NODE, "-"], input=programm, capture_output=True, text=True, encoding="utf-8", timeout=60)
        return json.loads(aus.stdout)

    def test_vorgabe_hoechstens_acht_aufnahmen(self):
        """Befund 89: unter Last bis zu vier verschiedene Fassungen hintereinander; mit acht Versuchen kommt eine wieder."""
        self.assertEqual(self.lauf(list("abcdefghij")), {"bild": "h", "aufnahmen": 8})

    def test_wiederkehrendes_bild_gilt(self):
        """Befund 89: Chrome lieferte unter Last abwechselnd zwei feste Fassungen (a, b, a, b); ein Bild, das wiederkommt, ist fertig."""
        self.assertEqual(self.lauf(["a", "b", "a", "b"]), {"bild": "a", "aufnahmen": 3})

    def test_gleich_beim_letzten_versuch(self):
        self.assertEqual(self.lauf(["a", "b", "c", "c"]), {"bild": "c", "aufnahmen": 4})

    def test_ein_versuch_nimmt_ein_bild(self):
        self.assertEqual(self.lauf(["a", "b"], "1"), {"bild": "a", "aufnahmen": 1})

    def test_fehler_der_aufnahme_kommt_an(self):
        self.assertEqual(self.lauf(["a", "!"]), {"fehler": "Aufnahme kaputt", "aufnahmen": 2})

    def test_leeres_bild_gilt_wie_jedes_andere(self):
        self.assertEqual(self.lauf(["", ""]), {"bild": "", "aufnahmen": 2})


try:
    from tests import test_starthaenger                                        # als Paket: auch bei „-m unittest tests.…“ (tests_laufen), sonst übersprungen
except ImportError:
    test_starthaenger = None


@unittest.skipUnless(test_starthaenger is not None and NODE, "test_starthaenger oder node fehlt")
class ScheinUhrSchwaechtNichts(unittest.TestCase):
    """W2: Die Schein-Uhr in test_starthaenger darf die Aussage nicht schwächen. Gegenprobe: Vergisst start.js, den Wächter vor dem Entfernen der
    Tafel zu löschen, muss der Folgestart-Test rot werden (der Wächter lädt neu, seit 19.12.2026 einmal selbst statt gleich zu melden);
    die Schein-Uhr stellt genau den Wächter (ab Werk START_WAECHTER_MS, nach dem Einrichten ERSTSTART_MS)."""

    def setUp(self):
        """Bereitet den Fall test_folgestart_wartet_nicht_auf_register aus test_starthaenger vor."""
        self.fall = test_starthaenger.StartDerWebApp("test_folgestart_wartet_nicht_auf_register")
        self.fall.setUp()

    def test_ersetzter_aufruf_ist_der_start_waechter(self):
        teil = self.fall.start[self.fall.start.index("waechter = setTimeout("):]
        self.assertRegex(teil[:teil.index("\n  }\n")], r"\}, frist\);\s*$")
        self.assertIn("function waechterStellen(netzphase, frist = START_WAECHTER_MS)", self.fall.start)   # ab Werk die Frist des Folgestarts

    def test_vergessenes_loeschen_wird_rot(self):
        ende = "    await (frueh || oberflaecheLaden());\n    clearTimeout(waechter);\n    seiteSperren(false);"
        self.assertIn(ende, self.fall.start)
        self.fall.start = self.fall.start.replace(ende, ende.replace("    clearTimeout(waechter);\n", ""))
        p = self.fall.lauf(fertig="p.entfernt")
        self.assertEqual((p["gestellt"], p["entfernt"], p["reload"]), (True, True, 1))

    def test_unveraendert_bleibt_still(self):
        p = self.fall.lauf(fertig="p.entfernt")
        self.assertEqual((p["gestellt"], p["entfernt"], p["fehler"], p["reload"]), (True, True, False, 0))


try:
    from werkzeuge.bauen import weitergabe_bauen                                # fehlt in der Weitergabe-Kopie selbst
except ImportError:
    weitergabe_bauen = None


@unittest.skipIf(weitergabe_bauen is None, "nur im Quellprojekt")
class SperrlisteFindetInJedemErzeugtenText(unittest.TestCase):
    """W6: Ein Fund der Sperrliste in JEDEM erzeugten Text wird früh rot, auch Muster, die nur für die Kopie gelten (NUR_KOPIE_VERBOTEN)."""

    def funde(self, name: str, text: str) -> list:
        """Funde der Sperrliste in text, wie der Bau sie für die Datei name meldet."""
        return weitergabe_bauen.zeilen_funde(name, text.encode("utf-8"))

    def test_heimnetz_adresse_in_gitignore(self):
        self.assertTrue(self.funde(".gitignore", weitergabe_bauen.GITIGNORE + "# " + "192." + "168.178.20\n"))

    def test_privates_netz_10_in_compose(self):
        self.assertTrue(self.funde("compose.yaml", weitergabe_bauen.COMPOSE + "# " + "10." + "0.0.7\n"))

    def test_mail_adresse_nur_kopie_muster(self):
        self.assertTrue(self.funde("App-Repo README.md", "Kontakt: jemand" + "@" + "firma-beispiel.de\n"))

    def test_noreply_adresse_bleibt_erlaubt(self):
        self.assertEqual(self.funde("App-Repo README.md", "Kontakt: 1+x" + "@" + "users.noreply.github.com\n"), [])

    def test_projektadresse_erlaubt(self):
        """Entscheidung des Entwicklers 01.12.2026: Die Kontaktadresse des Projekts steht in der Datenschutzerklärung und der Hilfe."""
        adresse = "zeiterfassung.app" + "@" + "icloud.com"
        for text in (f"Kontakt: {adresse}\n", f"Schreib an {adresse}.\n", f'<a href="mailto:{adresse}">{adresse}</a>\n'):
            with self.subTest(text=text):
                self.assertEqual(self.funde("docs/datenschutz.html", text), [])

    def test_andere_adressen_bleiben_gesperrt(self):
        """Nur genau die Projektadresse ist frei, nicht die Domain und nicht ähnliche Namen."""
        for adresse in ("x.zeiterfassung.app", "zeiterfassung.app+tag", "jemand", "zeiterfassung.apps", "meinzeiterfassung.app"):
            with self.subTest(adresse=adresse):
                self.assertTrue(self.funde("docs/datenschutz.html", "Kontakt: " + adresse + "@" + "icloud.com\n"))
        for domain in ("icloud.com.de", "icloud.community"):
            with self.subTest(domain=domain):
                self.assertTrue(self.funde("docs/datenschutz.html", "Kontakt: zeiterfassung.app" + "@" + domain + "\n"))

    def test_utf16_text_wird_auch_geprueft(self):
        """PowerShell schreibt UTF-16; die Sperrliste liest Texte mit Null-Bytes auch so."""
        daten = ("# " + "/volume" + "1/docker\n").encode("utf-16-le")
        self.assertTrue(weitergabe_bauen.zeilen_funde("compose.yaml", daten))

    def test_fund_nennt_zeile(self):
        funde = self.funde("compose.yaml", "a\nb\n# " + "/volume" + "1/x\n")
        self.assertEqual(len(funde), 1)
        self.assertIn("compose.yaml", funde[0])
        self.assertIn("3", funde[0])


if __name__ == "__main__":
    unittest.main()
