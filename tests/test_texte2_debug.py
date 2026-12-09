# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging 29.11.2026, Team Texte2: Entscheidungen des Entwicklers zu den offenen Textfragen (nur Wortlaut, interne Namen bleiben).
„Sync-Datei“ statt „Synchronisierungsdatei“, „Kommen um … gebucht“ statt „Eingebucht“, „Windows-App“ für das Programm am Rechner,
„(0 Std.)“ bei Abschnitts-Arten, „löschen“ nur, wenn Daten weg sind. Seit 01.12.2026 (ab-wortwahl): sichtbar „Speicherort“ statt „Ablage“,
„Std.“ auch bei den Arbeitszeit-Vorlagen."""
import ast
import shutil
import subprocess
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webtext  # noqa: E402
from test_texte_debug import code, texte  # noqa: E402
from daten import sync  # noqa: E402
from routen import routen_zeiten  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
SERVER_DATEIEN = ("routen/routen_sync.py", "routen/routen_ablage.py", "daten/sync.py", "desktop.py")
ALTE_NAMEN_RECHNER = ("Desktop-App", "Desktop-Fassung", "Rechner (Windows)", "Handy und Desktop")
WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
NUTZER_DOKU = ("DESKTOP.md", "WEITERGABE.md", "mobil/README.md", "mobil/web/README.md", "mobil/web/APP-REPO.md")


def alle_skripte() -> str:
    """Alle Skripte der Oberfläche wie im Browser, mit der Hilfe."""
    return "\n".join(webtext.lesen(n) for n in webtext.skripte())


def python_texte(datei: str) -> list:
    """Alle Zeichenketten einer Python-Datei ohne Docstrings (Kommentare sieht ast ohnehin nicht): die Meldungen und Konstanten."""
    with open(os.path.join(APP, datei), encoding="utf-8") as f:
        baum = ast.parse(f.read())
    doku = {id(k.body[0].value) for k in ast.walk(baum) if isinstance(k, (ast.Module, ast.ClassDef, ast.FunctionDef))
            and k.body and isinstance(k.body[0], ast.Expr) and isinstance(k.body[0].value, ast.Constant)}
    return [k.value for k in ast.walk(baum) if isinstance(k, ast.Constant) and isinstance(k.value, str) and id(k) not in doku]


class SyncDatei(unittest.TestCase):
    """Prüft, dass die Meldungen von Server und Synchronisierung „Sync-Datei“ sagen."""
    def test_server_meldungen_sagen_sync_datei(self):
        alt = [(d, t) for d in SERVER_DATEIEN for t in python_texte(d) if "Synchronisierungsdatei" in t]
        self.assertEqual(alt, [])

    def test_meldungen_von_sync(self):
        self.assertIn("Sync-Datei", sync.UNGUELTIG)
        self.assertIn("Sync-Datei", sync.PASSWORT_FALSCH)


class Speicherort(unittest.TestCase):
    """Sichtbar heißt der Ort der Sync-Dateien „Speicherort“; „Ablage“ bleibt nur intern (Routen /api/ablage, Namen im Code)."""

    def test_oberflaeche_sagt_speicherort(self):
        self.assertNotIn("Ablage", "\n".join(texte(alle_skripte())))
        for datei in ("seiten/sync.js", "darstellung.js"):             # texte() sieht verschachtelte Vorlagen nicht ganz
            self.assertNotIn("Erreichbar ist nur die Ablage", webtext.lesen(datei), datei)

    def test_server_meldungen_sagen_speicherort(self):
        dateien = SERVER_DATEIEN + ("daten/sicherung.py", "kern/zutun.py")
        alt = [(d, t) for d in dateien for t in python_texte(d) if "Ablage" in t]
        self.assertEqual(alt, [])

    def test_nachweis_sagt_speicherort(self):
        from daten import sicherung
        self.assertTrue(sicherung.ABLAGE_NACHWEIS.startswith("Der Speicherort "))


class StundenAlsStd(unittest.TestCase):
    """Stunden heißen sichtbar „Std.“, auch bei den Arbeitszeit-Vorlagen (die Achse des Gleitzeit-Verlaufs bleibt knapp bei „h“)."""

    def test_vorlagen_heissen_std(self):
        from daten import konfig
        self.assertEqual(list(konfig.VORLAGEN), ["Vollzeit 40 Std.", "Vollzeit 40,5 Std.", "Teilzeit 30 Std.", "Teilzeit 20 Std."])
        self.assertIn('"Vollzeit 40 Std.": {', webtext.lesen("grundlage.js"))
        self.assertNotIn("Vollzeit 40 h", webtext.lesen("seiten/hilfe.js"))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_toast_haelt_zahl_und_einheit_zusammen(self):
        """Toast „Vorlage „Teilzeit 30 Std.“ eingetragen …“ brach am Handy zwischen 30 und Std. um (Design-Prüfung 01.12.2026)."""
        from tests.test_webapp import js_auszug
        js = webtext.lesen("darstellung.js")
        teile = [js_auszug(js, n) for n in ("ZAHL_VOR_PROZENT", "ZAHL_VOR_EINHEIT", "WERTPAAR", "SPANNE", "ORDNUNGSZAHL", "STUNDEN_GRENZE", "festText", "toast")]
        attrappe = ("const feld = {classList: {toggle() {}, add() {}, remove() {}}, setAttribute() {}, textContent: ''};"
                    "const toastFeld = () => feld, toastDauer = () => 0, setTimeout = () => 0, clearTimeout = () => 0;")
        prog = "\n".join([attrappe, *teile, "toast('Vorlage „Teilzeit 30 Std.“ eingetragen.'); process.stdout.write(feld.textContent);"])
        aus = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8", check=True).stdout
        self.assertIn("30 Std.", aus)


class Stempeluhr(unittest.TestCase):
    """Prüft, dass die Stempeluhr „gebucht“ statt „eingebucht“ sagt, auch in der Meldung des Servers."""
    def test_kommen_gebucht_statt_eingebucht(self):
        js = "\n".join(texte(alle_skripte()))
        self.assertNotIn("Eingebucht", js)
        self.assertNotIn("(einbuchen)", js)
        self.assertIn("Kommen um ", webtext.lesen("stempeluhr.js"))

    def test_meldung_des_servers(self):
        self.assertEqual(routen_zeiten.EINGEBUCHT.format(start="08:12", ort="Büro"), "Kommen um 08:12 Uhr gebucht · Büro.")


class WindowsApp(unittest.TestCase):
    """Prüft, dass Oberfläche und Server „Windows-App“ sagen."""
    def test_oberflaeche_sagt_windows_app(self):
        js = "\n".join(texte(alle_skripte()))
        self.assertEqual([n for n in ALTE_NAMEN_RECHNER if n in js], [])

    def test_server_meldungen_sagen_windows_app(self):
        alt = [(d, t) for d in SERVER_DATEIEN for t in python_texte(d) if any(n in t for n in ALTE_NAMEN_RECHNER)]
        self.assertEqual(alt, [])


class AbschnittStunden(unittest.TestCase):
    """Prüft, dass ein Abschnitt mit 0 Stunden als „Std.“ angezeigt wird."""
    def test_null_stunden_als_std(self):
        az = code(webtext.lesen("seiten/einstellungen_arbeitszeit.js"))
        self.assertNotIn("0 h)", az)
        self.assertIn('sonderurlaub: "Unbezahlter Urlaub (0 Std.)"', az)


class LoeschenEntfernen(unittest.TestCase):
    """„entfernen“ nur, wenn Daten bleiben (Gerät aus der Liste), „löschen“, wenn sie weg sind."""

    def test_weg_ist_loeschen(self):
        az = code(webtext.lesen("seiten/einstellungen_arbeitszeit.js"))
        person = code(webtext.lesen("seiten/einstellungen_person.js"))
        urlaub = code(webtext.lesen("seiten/urlaub.js"))
        self.assertNotIn("entfernen\">✕", az)
        self.assertNotIn("} entfernt`", az)
        self.assertNotIn("Startwerte entfern", person)
        self.assertIn("Startwerte löschen", person)
        self.assertNotIn("entfernen", urlaub.split("kontoLoeschen", 1)[1].split("\n", 1)[0])
        self.assertIn("Konto gelöscht.", urlaub)

    def test_geraet_bleibt_entfernen(self):
        self.assertIn("Gerät entfernen", webtext.lesen("darstellung.js"))


if __name__ == "__main__":
    unittest.main()


class NutzerDoku(unittest.TestCase):
    """Nachbessern Runde 1: Anleitungen für Nutzer nennen das Programm am Rechner „Windows-App“."""

    def test_anleitungen_sagen_windows_app(self):
        alt = []
        for datei in NUTZER_DOKU:
            if datei == "WEITERGABE.md" and not os.path.isfile(os.path.join(WURZEL, datei)):   # Weitergabe-Kopie: dort README.md
                continue
            with open(os.path.join(WURZEL, datei), encoding="utf-8") as f:
                for nr, zeile in enumerate(f, 1):
                    alt += [(datei, nr, n) for n in ALTE_NAMEN_RECHNER + ("am Desktop",) if n in zeile]
        self.assertEqual(alt, [])

    def test_docstring_elternzeit_sagt_std(self):
        from kern import regeln
        self.assertIn("(0 Std.)", regeln.ist_elternzeit_tag.__doc__)
