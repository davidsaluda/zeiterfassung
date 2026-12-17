# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Team T1 „Release-Werkzeuge schneller“ (Plan 09.12.2026, Punkte A1, A2, A10, A11, A13, A22, A28), unabhängig vom Bauteam geschrieben.

Geprüft wird über die vorhandenen Einstiege (release.main mit Attrappe, tests_laufen.main, weitergabe_bauen.pruefen, release.js mit eigenem
Node-Platzhalter, nachweisen beim Ausrollen und Zurückholen). Neue Schnittstellen sind nur angenommen, wo es keinen Einstieg gibt:
- Hüllenprüfung (A2): weitergabe_bauen.huelle_pruefen, Aufruf mit dem Ordner, Rückgabe Liste der Funde (nur Bezüge, die in QUELLE liegen).
- release_zeiten (A13): Aufruf als Programm mit dem Pfad der Zeitdatei als einzigem Argument, je Schritt eine Zeile mit seinem Text.
Nie Netz, nie ein echter Bau, nie die echte Ablage. Pfade, die die Hüllenprüfung lesen könnte, entstehen erst zur Laufzeit (sonst meldete sie
diese Datei selbst). In der Weitergabe-Kopie fehlen release.py, die Vorlagen und test_release.py: dann übersprungen statt rot."""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
BAUEN = os.path.join(WURZEL, "werkzeuge", "bauen")
QUELLPROJEKT = os.path.isfile(os.path.join(BAUEN, "release" + ".py"))   # fehlt in der GitHub-Kopie
try:
    from werkzeuge.bauen import release, weitergabe_bauen, wiki_bilder
    from werkzeuge.bauen import zeiterfassung_ausrollen as ausrollen
    from werkzeuge.bauen import zeiterfassung_zurueck as zurueck
    from tests import test_release as tr
    from tests import test_workflow_neu as wn
except ImportError:                                            # Weitergabe-Kopie ohne Bau- und Release-Werkzeuge
    QUELLPROJEKT = False
import tests_laufen  # noqa: E402

NEUE_VERSION, ALTE_VERSION = "20261209.2300", "20261209.2010"
ADRESSE = "https://beispiel.invalid/health"                    # erfunden, nie aufgelöst: urlopen ist eine Attrappe
STARTZEILE = "Anmeldedienst läuft auf Port 8099"                # wie ausrollen.DIENST_START
MESSWERTE = "doku/messwerte.md"                                 # einzige Stelle für Zeitangaben; ältere Stände als messwerte-<TTMM>.md
FORTSETZEN_NR = 27
FORTSETZEN_GRUND = (f"Abbruch bei Schritt {FORTSETZEN_NR}: Tests in der Kopie rot. Fortsetzen ab diesem Schritt (ohne neue Version, ohne neuen Bau "
                    f"und ohne zweiten Commit): py -3.15 release" + f".py --anhang … --notiz … --veroeffentlichen --ab-schritt {FORTSETZEN_NR} --ohne-gate")
VEROEFFENTLICHEN_HOECHSTENS = 3                                # so oft darf release.js nach rot höchstens neu ansetzen, dann Halt


# ---------------------------------------------------------------- Hilfen

def release_geruest(test: unittest.TestCase):
    """Das Gerüst aus tests/test_release.py (Ziel-Repos, Ablage im Temp-Ordner, git und Zustände als Attrappe) für test, ohne dessen Tests
    hier noch einmal zu sammeln. -> Instanz von tr.Release mit starten(), git, zustaende, ziele."""
    fall = tr.Release("test_summen_im_format_von_sha256sum")
    fall.setUp()
    test.addCleanup(fall.doCleanups)
    return fall


def schritt_nummer(ausgabe: str, wort: str) -> int:
    """Nummer des ersten Schritts („== N. …“), dessen Text wort enthält. Fehler: AssertionError ohne Treffer."""
    for nummer, text in re.findall(r"^== (\d+)\. (.*)$", ausgabe, re.M):
        if wort in text:
            return int(nummer)
    raise AssertionError(f"kein Schritt mit {wort!r}")


def fortsetzen_nummer(ausgabe: str) -> int:
    """Nummer aus „--ab-schritt N“ der Abbruchmeldung."""
    treffer = re.search(r"--ab-schritt (\d+)", ausgabe)
    assert treffer, ausgabe[-800:]
    return int(treffer[1])


class Antwort:
    """Antwort von urlopen: Status und JSON-Körper wie GET /health der App ({"ok", "version", …}), als Kontextmanager."""

    def __init__(self, version: str, status: int = 200):
        """version: gemeldete Version; status: HTTP-Status."""
        self.status, self.code = status, status
        self.koerper = json.dumps({"ok": True, "version": version, "alter_nachtsicherung_stunden": 1, "platz_frei_prozent": 50.0}).encode()

    def read(self, *_):
        """Körper der Antwort."""
        return self.koerper

    def getcode(self):
        """Status wie urllib."""
        return self.status

    def __enter__(self):
        """Kontextmanager wie urlopen."""
        return self

    def __exit__(self, *_):
        """Nichts zu schließen."""
        return False


class Gesundheit:
    """Statt urllib.request.urlopen: beantwortet die Abrufe der Reihe nach mit versionen (die letzte gilt für alle weiteren) und zählt sie."""

    def __init__(self, *versionen: str):
        """versionen: je Abruf die gemeldete Version."""
        self.versionen, self.abrufe = list(versionen), 0

    def __call__(self, *_, **__):
        """Einen Abruf beantworten."""
        self.abrufe += 1
        return Antwort(self.versionen.pop(0) if len(self.versionen) > 1 else self.versionen[0])


# ---------------------------------------------------------------- A1: Weitergabe und Wiki-Aufnahme zwischenspeichern

@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne release.py")
class ZwischenspeicherWeitergabeWiki(unittest.TestCase):
    """A1: Bricht ein Release hinter der Wiki-Aufnahme ab (letztes Release: Kopie-Tests), wiederholt ein Fortsetzen ab der Weitergabe weder die
    Weitergabe der Quelltext-Kopie noch die Wiki-Aufnahme (320 s), solange ihre Eingaben gleich sind. Jede andere Eingabe und jeder rote Schritt
    lassen sie wieder laufen."""

    def setUp(self):
        """Gerüst; erster Lauf bricht bei den Kopie-Tests ab (Wächter-Tests in der Kopie), Nummern der Schritte gemerkt."""
        self.r = release_geruest(self)
        self.kopie = self.r.ziele[1][0]
        code, aus = self.r.starten(tr.Attrappe({tr.WAECHTER: (1, "rot")}), "--veroeffentlichen")
        self.assertEqual(1, code, aus[-800:])
        self.weitergabe_nr = schritt_nummer(aus, "weitergabe_bauen.py " + self.kopie)
        self.aufnahme_nr = schritt_nummer(aus, "--erneuern")
        self.assertLess(self.weitergabe_nr, self.aufnahme_nr)

    def fortsetzen(self, ab: int, attrappe=None) -> tuple:
        """Zweiter Lauf wie im letzten Release: --ab-schritt ab mit --ohne-gate. -> (Rückgabe, Ausgabe, Attrappe)."""
        a = attrappe or tr.Attrappe()
        code, aus = self.r.starten(a, "--veroeffentlichen", "--ohne-gate", "--ab-schritt", str(ab))
        return code, aus, a

    def weitergabe_laeufe(self, a) -> list:
        """Aufrufe der Weitergabe in die Quelltext-Kopie (nicht ins App-Repo)."""
        return [b for b in a.mit("weitergabe_bauen.py") if b[-1] == self.kopie]

    def test_gleicher_stand_ueberspringt_weitergabe_und_aufnahme(self):
        """Gleiche Eingaben: Weitergabe der Kopie und Wiki-Aufnahme entfallen, die Kopie-Tests laufen wieder, der Lauf wird grün."""
        code, aus, a = self.fortsetzen(self.weitergabe_nr)
        self.assertEqual(0, code, aus[-800:])
        self.assertEqual([], self.weitergabe_laeufe(a))
        self.assertEqual([], a.mit("--erneuern"))
        self.assertTrue(a.mit(tr.WAECHTER), "Kopie-Tests müssen wieder laufen (sie waren rot)")

    def test_anderer_app_stand_wiederholt_beides(self):
        """Anderer App-Stand: Weitergabe und Wiki-Aufnahme laufen wieder. Eine Änderung am App-Code ändert app_stand und den Arbeitsbaum
        (baum_summe ohne Pfade, Schlüssel der Weitergabe); git ist hier echt und der Baum gleich, darum beide als Hebel. Die Summe der
        Prüfwerkzeuge bleibt echt: die Aufnahme hängt so allein an app_stand."""
        echt = release.baum_summe
        with mock.patch.object(release, "app_stand", lambda: "anderer-stand"), \
                mock.patch.object(release, "baum_summe", lambda *pfade: echt(*pfade) if pfade else "anderer-baum"):
            code, aus, a = self.fortsetzen(self.weitergabe_nr)
        self.assertEqual(1, len(self.weitergabe_laeufe(a)), aus[-800:])
        self.assertEqual(1, len(a.mit("--erneuern")), aus[-800:])

    def test_anderes_pyodide_lager_wiederholt_weitergabe(self):
        """Die Weitergabe baut docs der Kopie aus dem Pyodide-Lager (weitergabe_bauen.lager_ort, ignoriert, nicht im Arbeitsbaum): ein anderes
        Lager bei gleicher Version (etwa ein neu gebauter eigener Kern) lässt sie wieder laufen."""
        from werkzeuge.bauen import weitergabe_bauen
        with tempfile.TemporaryDirectory() as lager:
            with open(os.path.join(lager, "pyodide.asm.wasm"), "wb") as f:
                f.write(b"neuer Kern")
            with mock.patch.object(weitergabe_bauen, "lager_ort", lambda: lager):
                code, aus, a = self.fortsetzen(self.weitergabe_nr)
        self.assertEqual(1, len(self.weitergabe_laeufe(a)), aus[-800:])

    def test_andere_zustandsliste_wiederholt_aufnahme(self):
        """Ein neuer Zustand der Design-Prüfung (neue oder geänderte Datei unter werkzeuge/pruefen/zustaende, im Schlüssel über
        AUFNAHME_WERKZEUGE): die Wiki-Aufnahme läuft wieder. Nachgestellt über baum_summe für diese Pfade (kein Schreiben in die Quelle)."""
        echt = release.baum_summe

        def summe(*pfade):
            """Wie baum_summe, nur die Prüfwerkzeuge samt Zuständen anders."""
            return echt(*pfade) + ("-neuer-zustand" if pfade == tuple(release.AUFNAHME_WERKZEUGE) else "")
        with mock.patch.object(release, "baum_summe", summe):
            code, aus, a = self.fortsetzen(self.weitergabe_nr)
        self.assertEqual(1, len(a.mit("--erneuern")), aus[-800:])

    def test_geaenderte_kopie_am_ziel_wiederholt_weitergabe(self):
        """Liegt in der Kopie am Ziel inzwischen etwas anderes, entfällt die Weitergabe trotz gleicher Eingaben nicht."""
        with open(os.path.join(self.kopie, "fremd.txt"), "w", encoding="utf-8") as f:
            f.write("von Hand dazugelegt")
        code, aus, a = self.fortsetzen(self.weitergabe_nr)
        self.assertEqual(1, len(self.weitergabe_laeufe(a)), aus[-800:])

    def test_kaputter_merker_wiederholt_beides(self):
        """Unlesbare Merker in der Ablage (außer den schon vorhandenen) gelten als nicht gemerkt: beides läuft, kein Absturz."""
        bekannt = {release.GATE_STAND, release.FORTSCHRITT, release.KOPIE_GRUEN}
        for name in os.listdir(release.ABLAGE):
            if name.endswith(".json") and name not in bekannt:
                with open(os.path.join(release.ABLAGE, name), "w", encoding="utf-8") as f:
                    f.write("{kaputt")
        code, aus, a = self.fortsetzen(self.weitergabe_nr)
        self.assertNotIn("Traceback", aus)
        self.assertEqual(0, code, aus[-800:])
        self.assertEqual(1, len(a.mit("--erneuern")), aus[-800:])
        self.assertEqual(1, len(self.weitergabe_laeufe(a)), aus[-800:])


@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne release.py")
class RoteAufnahmeNieGemerkt(unittest.TestCase):
    """A1, Gegenprobe: Ein roter Schritt wird nie als erledigt gemerkt."""

    def test_rote_wiki_aufnahme_laeuft_beim_fortsetzen_wieder(self):
        """Wiki-Aufnahme rot, Fortsetzen ab ihr: sie läuft wieder."""
        r = release_geruest(self)
        code, aus = r.starten(tr.Attrappe({"--erneuern": (1, "1 Befunde")}), "--veroeffentlichen")
        self.assertEqual(1, code, aus[-800:])
        nummer = fortsetzen_nummer(aus)
        a = tr.Attrappe()
        code, aus = r.starten(a, "--veroeffentlichen", "--ohne-gate", "--ab-schritt", str(nummer))
        self.assertEqual(1, len(a.mit("--erneuern")), aus[-800:])


# ---------------------------------------------------------------- A10: Gate-Stand bleibt nach dem Fortsetzen gefüllt

@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne release.py")
class GateStandBleibt(unittest.TestCase):
    """A10: Im letzten Release stand in gate-stand.json „commit: "", gruen: []“. Nachgestellt: Gate ganz grün, Abbruch nach dem Stempeln,
    Fortsetzen mit --ab-schritt N --ohne-gate (so ruft release.js es auf). gate_neu leerte dabei den Stand (der gestempelte Baum zählt als
    geänderter App-Code, darum commit leer). Bleibt das Fortsetzen rot, muss der grüne Stand noch da sein, damit --gate-fortsetzen greift.
    Nach einem grünen Release ist der Stand gewollt gelöscht (ein voller Lauf vor jedem Release, CLAUDE.md), darum endet das Fortsetzen hier rot."""

    def setUp(self):
        """Erster Lauf: Gate grün, Abbruch bei den Kopie-Tests; danach trägt der Arbeitsbaum die gestempelte Version (git status)."""
        self.r = release_geruest(self)
        code, aus = self.r.starten(tr.Attrappe({tr.WAECHTER: (1, "rot")}), "--veroeffentlichen")
        self.assertEqual(1, code, aus[-800:])
        self.nummer = fortsetzen_nummer(aus)
        self.gruen_vorher = self.stand()["gruen"]
        self.assertIn(release.GATE_TESTS, self.gruen_vorher)
        self.r.git.status = [" M app/urheber.py"]

    def stand(self) -> dict:
        """Inhalt von gate-stand.json."""
        with open(os.path.join(release.ABLAGE, release.GATE_STAND), encoding="utf-8") as f:
            return json.load(f)

    def test_fortsetzen_ohne_gate_leert_den_gruenen_stand_nicht(self):
        """Nach --ab-schritt N --ohne-gate (wieder rot): Commit und alle grünen Teile wie nach dem Gate."""
        code, aus = self.r.starten(tr.Attrappe({tr.WAECHTER: (1, "rot")}), "--veroeffentlichen", "--ohne-gate", "--ab-schritt", str(self.nummer))
        self.assertEqual(1, code, aus[-800:])
        stand = self.stand()
        self.assertEqual(tr.GEMERKT, stand.get("commit"))
        for teil in self.gruen_vorher:
            self.assertIn(teil, stand.get("gruen", []), teil)

    def test_gate_fortsetzen_greift_danach(self):
        """Nach dem Fortsetzen verlangt --gate-fortsetzen keinen vollen Lauf (seit dem gemerkten Commit kein App-Code geändert)."""
        self.r.starten(tr.Attrappe({tr.WAECHTER: (1, "rot")}), "--veroeffentlichen", "--ohne-gate", "--ab-schritt", str(self.nummer))
        self.r.git.status = []
        a = tr.Attrappe()
        code, aus = self.r.starten(a, "--gate-fortsetzen")
        self.assertNotIn(release.VOLLER_LAUF, aus)
        self.assertEqual(0, code, aus[-800:])
        self.assertEqual([], [b for b in a.mit("pruef_design.py") if "--gate" in b], "kein voller Design-Lauf")

    def test_app_code_geaendert_verlangt_weiter_vollen_lauf(self):
        """Schutz (bleibt): Ist seit dem gemerkten Commit App-Code geändert, lehnt --gate-fortsetzen ab."""
        self.r.git.status = []
        self.r.git.kopf, self.r.git.geaendert = tr.JETZT, ["app/regeln.py"]
        code, aus = self.r.starten(tr.Attrappe(), "--gate-fortsetzen")
        self.assertEqual(1, code)
        self.assertIn(release.VOLLER_LAUF, aus)


# ---------------------------------------------------------------- A2: Hüllenprüfung der Kopie und tests_laufen --abbrechen

def huelle_funktion():
    """Die Hüllenprüfung in weitergabe_bauen (huelle_pruefen; „erster Name mit huelle“ traf die Hilfe _huelle_bezuege). -> Funktion oder None."""
    return getattr(weitergabe_bauen, "huelle_pruefen", None)


def schreiben(ordner: str, rel: str, text: str) -> None:
    """Datei rel unter ordner mit text anlegen (Ordner dazu)."""
    pfad = os.path.join(ordner, *rel.split("/"))
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text)


@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne Bauwerkzeuge")
class HuelleDerKopie(unittest.TestCase):
    """A2: Was Tests oder Werkzeuge der Kopie beim Laden brauchen (statischer JS-Import, Python-Import) und in der Quelle liegt, muss in der
    Kopie liegen; sonst ein Fund mit dem Namen, in Sekunden statt nach 6 Minuten Kopie-Tests (letztes Release: chrome_schalter fehlte, per
    statischem Import aus pruef_design.mjs geladen). Pfadliterale, require und spawn zählen nicht: In einer frischen Kopie (10.12.2026) fehlten
    145 so genannte Ziele, fast alle Testdaten oder bewusst nicht weitergegebene Werkzeuge, deren Tests sich überspringen; require und spawn
    auf eigene .mjs/.json gibt es im Projekt nicht."""

    def funde(self, ordner: str) -> str:
        """Funde der Kopie (pruefen und, wenn vorhanden, die Hüllenprüfung) als Text."""
        huelle = huelle_funktion()
        return "\n".join(weitergabe_bauen.pruefen(ordner) + (list(huelle(ordner)) if huelle else []))

    def fall(self, verweis: str, rel_ziel: str, datei: str, fehlt: bool) -> str:
        """Quelle und Kopie im Temp-Ordner: datei mit verweis in beiden, rel_ziel in der Quelle und nur wenn nicht fehlt in der Kopie
        (die Hüllenprüfung meldet nur, was in QUELLE liegt). -> Funde als Text."""
        quelle, ordner = tempfile.mkdtemp(), tempfile.mkdtemp()
        for o in (quelle, ordner):
            self.addCleanup(shutil.rmtree, o, True)
            schreiben(o, datei, verweis)
        inhalt = "// da\n" if rel_ziel.endswith(".mjs") else "# da\n"
        for o in (quelle,) if fehlt else (quelle, ordner):
            schreiben(o, rel_ziel, inhalt)
        with mock.patch.object(weitergabe_bauen, "QUELLE", quelle):
            return self.funde(ordner)

    def faelle(self) -> list:
        """(Art, Text mit Verweis, Pfad des Ziels, Datei mit dem Verweis); Endungen erst hier zusammengesetzt."""
        mjs, py = ".m" + "js", ".p" + "y"
        pruefen = "werkzeuge/pruefen/"
        return [
            ("import (JS, letztes Release)", f'import {{chromeSchalter}} from "./chrome_schalter{mjs}";\n',
             f"{pruefen}chrome_schalter{mjs}", f"{pruefen}huelle_design{mjs}"),
            ("import (JS)", f"import {{ teil }} from './huelle_teil{mjs}'\n", f"{pruefen}huelle_teil{mjs}", f"{pruefen}huelle_haupt{mjs}"),
            ("import (Python)", "from werkzeuge.pruefen import huelle_modul\n", f"{pruefen}huelle_modul{py}", "tests/test_huelle" + py),
            ("import as (Python, Runde 3)", "from werkzeuge.pruefen import huelle_modul as hm\n", f"{pruefen}huelle_modul{py}", "tests/test_huelle" + py),
            ("import in Klammern über Zeilen (Python, Runde 3)", "from werkzeuge.pruefen import (\n    anderes as a,\n    huelle_modul,\n)\n",
             f"{pruefen}huelle_modul{py}", "tests/test_huelle" + py),
        ]

    def test_fehlende_datei_ist_ein_fund_mit_namen(self):
        """Je Art des Verweises: fehlt das Ziel, nennt ein Fund seinen Dateinamen."""
        for art, verweis, ziel, datei in self.faelle():
            with self.subTest(art):
                self.assertIn(ziel.rsplit("/", 1)[1], self.fall(verweis, ziel, datei, fehlt=True))

    def test_vorhandene_datei_ist_kein_fund(self):
        """Gegenprobe: liegt das Ziel in der Kopie, kein Fund dazu."""
        for art, verweis, ziel, datei in self.faelle():
            with self.subTest(art):
                self.assertNotIn(ziel.rsplit("/", 1)[1], self.fall(verweis, ziel, datei, fehlt=False))

    def test_quelle_selbst_ohne_fund(self):
        """Die Hüllenprüfung über die Quelle findet nichts: sonst bräche jedes Release ab (Namen in Testdaten wie die Geräte-Datei sind keine
        Verweise auf Dateien der Kopie)."""
        huelle = huelle_funktion()
        self.assertIsNotNone(huelle, "keine Hüllenprüfung (Funktion mit „huelle“) in weitergabe_bauen")
        self.assertEqual([], list(huelle(WURZEL)))


class Abbrechen(unittest.TestCase):
    """A2: tests_laufen.py --abbrechen beendet beim ersten Rot; ohne Schalter und bei grün wie bisher. Alles als Attrappe, kein Testprozess."""

    MODULE = ["test_a", "test_b", "test_c", "test_d"]

    def lauf(self, *schalter: str, rot=("test_a",), rot_mal=None) -> tuple:
        """tests_laufen.main mit gestellter Auswahl, einem Arbeiter und gestellten Läufen (rot: diese Module; rot_mal: so viele Läufe eines
        Moduls aus rot sind rot, danach grün, ohne: immer). -> (Rückgabe, Ausgabe, gestartet)."""
        gestartet = []

        def lauf(modul, ordner=None, laufend=None):
            """Statt eines Testprozesses: merkt das Modul, antwortet grün oder rot."""
            gestartet.append(modul)
            ist_rot = modul in rot and (rot_mal is None or gestartet.count(modul) <= rot_mal)
            return tests_laufen.Ergebnis(modul, not ist_rot, 1, "FAIL" if ist_rot else "", 0.1)

        aus = io.StringIO()
        with mock.patch.dict(os.environ, {"LAUF_SPERRE": "aus"}), \
                mock.patch.object(tests_laufen, "auswahl", lambda argumente: (list(self.MODULE), [])), \
                mock.patch.object(tests_laufen, "testdateien", lambda: list(self.MODULE)), \
                mock.patch.object(tests_laufen, "einheiten", lambda module, dauer: list(module)), \
                mock.patch.object(tests_laufen, "dauer_lesen", lambda: {}), \
                mock.patch.object(tests_laufen, "dauer_merken", lambda dauer: None), \
                mock.patch.object(tests_laufen, "nachlaufen", lambda ergebnisse, einzeln=None: ([e for e in ergebnisse if not e.ok], [])), \
                mock.patch.object(tests_laufen, "GLEICHZEITIG", 1), \
                mock.patch.object(tests_laufen, "lauf", lauf), contextlib.redirect_stdout(aus):
            code = tests_laufen.main(list(schalter))
        return code, aus.getvalue(), gestartet

    def test_erstes_rot_beendet(self):
        """Mit --abbrechen: Rückgabe 1, Zusammenfassung mit „rot: 1,“, nicht alle Teile gestartet."""
        code, aus, gestartet = self.lauf("--abbrechen")
        self.assertEqual(1, code, aus)
        self.assertIn("rot: 1,", aus)
        self.assertLess(len(gestartet), len(self.MODULE), gestartet)

    def test_rot_unter_last_aber_allein_gruen_flackert(self):
        """Runde 3: Rot im Lauf und beim Neulauf unter Last, aber allein grün (dritter Lauf nach dem Beenden der übrigen Teile): flackernd,
        nicht rot; die beendeten und übrigen Teile laufen danach weiter, Rückgabe 0."""
        code, aus, gestartet = self.lauf("--abbrechen", rot_mal=2)
        self.assertEqual(0, code, aus)
        self.assertIn("rot: 0, flackert: 1,", aus)
        self.assertEqual(3, gestartet.count("test_a"), gestartet)
        self.assertEqual(sorted(self.MODULE), sorted(set(gestartet)))

    def test_auch_allein_rot_bricht_ab(self):
        """Runde 3: Erst wenn die Datei auch allein (dritter Lauf) rot ist, zählt sie rot und der Lauf endet."""
        code, aus, gestartet = self.lauf("--abbrechen")
        self.assertEqual(1, code, aus)
        self.assertEqual(3, gestartet.count("test_a"), gestartet)

    def test_abbruch_mit_seit_ohne_kopie(self):
        """Runde 3: --abbrechen --seit mit einer roten Datei endet ohne Weitergabe-Kopie (kopie_berichten baut sie, das dauert Minuten);
        ohne Rot startet die Kopie wie bisher."""
        for rot, erwartet in ((("test_a",), 0), ((), 1)):
            with self.subTest(rot=rot), mock.patch.object(tests_laufen, "geaenderte_testdateien", lambda geaendert: ["test_a"]),                     mock.patch.object(tests_laufen, "kopie_berichten", return_value=True) as kopie:
                self.lauf("--abbrechen", "--seit", "HEAD", rot=rot)
                self.assertEqual(erwartet, kopie.call_count)

    def test_alles_gruen_wie_ohne_schalter(self):
        """Mit --abbrechen und allem grün: alle Teile, Rückgabe 0, „rot: 0,“."""
        code, aus, gestartet = self.lauf("--abbrechen", rot=())
        self.assertEqual(0, code, aus)
        self.assertIn("rot: 0,", aus)
        self.assertEqual(sorted(self.MODULE), sorted(gestartet))

    def test_ohne_schalter_laufen_alle(self):
        """Schutz (bleibt): ohne --abbrechen laufen auch nach einem Rot alle Teile."""
        code, aus, gestartet = self.lauf()
        self.assertEqual(1, code, aus)
        self.assertEqual(sorted(self.MODULE), sorted(gestartet))

    @unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne release.py")
    def test_kopie_tests_brechen_beim_ersten_rot_ab(self):
        """release.kopie_testen startet tests_laufen.py in der Kopie mit --abbrechen."""
        self.assertIn("--abbrechen", release.KOPIE_TESTS_PARALLEL)


# ---------------------------------------------------------------- A22: release.js setzt nach Abbruch mit --ab-schritt fort

STUB_FOLGE = r"""
const args = __ARGS__
const phase = () => {}, log = () => {}
const parallel = async (fs) => Promise.all(fs.map((f) => f()))
const pipeline = async (xs, ...st) => Promise.all(xs.map(async (x, i) => { let r = x; for (const s of st) r = await s(r, x, i); return r }))
const AUFRUFE = []
const ANTWORTEN = __ANTWORTEN__
const agent = async (text, opt) => {
  const label = opt.label.split(':')[0]
  AUFRUFE.push({ label, text })
  if (AUFRUFE.length > 200) throw new Error('Schleife: über 200 Agenten')
  const folge = ANTWORTEN[label]
  const antwort = Array.isArray(folge) ? (folge.length > 1 ? folge.shift() : folge[0]) : folge
  return { gruen: true, grund: '', bericht: '', ...(antwort || {}) }
}
"""


def release_folge(antworten: dict, **mehr) -> dict:
    """release.js unter node mit Platzhalter-Agenten, die je Label der Reihe nach antworten (letzte Antwort gilt weiter); mehr: weitere args
    (etwa ab_schritt). -> {aufrufe: [{label, text}], ergebnis, fehler}"""
    rumpf = wn.lauffaehig("release")
    args = {"notiz": "Neu: alles.", "anhaenge": ["anhang/app.exe"], "freigabe": True, "datum": "2026-12-09", **mehr}
    skript = (STUB_FOLGE.replace("__ARGS__", json.dumps(args)).replace("__ANTWORTEN__", json.dumps(antworten)) + "(async () => {\n" + rumpf
              + "\n})().then((ergebnis) => console.log(JSON.stringify({ aufrufe: AUFRUFE, ergebnis, fehler: null })),"
              " (f) => console.log(JSON.stringify({ aufrufe: AUFRUFE, ergebnis: null, fehler: String(f && f.message || f) })))\n")
    with tempfile.TemporaryDirectory() as tmp:
        pfad = os.path.join(tmp, "release_folge.mjs")
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(skript)
        lauf = subprocess.run(["node", pfad], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if lauf.returncode:
        raise AssertionError(lauf.stderr[-600:])
    return json.loads(lauf.stdout.strip().splitlines()[-1])


VEROEFFENTLICHEN_BEFEHL = re.compile(r"`([^`]*release\.py[^`]*--veroeffentlichen[^`]*)`")   # Befehl in Backticks, nicht „OHNE --veroeffentlichen“


def veroeffentlichen_aufrufe(lauf: dict) -> list:
    """Je Agenten-Aufruf, der release.py mit --veroeffentlichen startet: (Auftragstext, Befehl)."""
    return [(a["text"], befehl[1]) for a in lauf["aufrufe"] for befehl in [VEROEFFENTLICHEN_BEFEHL.search(a["text"])] if befehl]


@unittest.skipUnless(QUELLPROJEKT and shutil.which("node"), "GitHub-Kopie oder node fehlt")
class ReleaseFortsetzen(unittest.TestCase):
    """A22: Nach einem Abbruch beim Veröffentlichen meldet der Agent die Schrittnummer (ab_schritt), release.js hält und nennt sie; ein neuer
    Lauf mit args.ab_schritt setzt mit --ab-schritt fort, nie von vorn. Keine Wiederholung im selben Lauf: ein roter Schritt wird ohne Korrektur
    nicht grün, und das Veröffentlichen wirkt nach außen. Ohne Nummer oder bei bleibendem Rot hält der Ablauf."""

    ROT = {"gruen": False, "ab_schritt": FORTSETZEN_NR, "grund": FORTSETZEN_GRUND}
    VORARBEIT = ("mergen", "bauen", "gate")                          # entfällt beim Fortsetzen

    def test_halt_nennt_die_nummer(self):
        """Rot mit Nummer: Halt beim Veröffentlichen, der Grund nennt args.ab_schritt = 27."""
        lauf = release_folge({"veroeffentlichen": self.ROT})
        self.assertIsNone(lauf["fehler"])
        self.assertEqual("Veröffentlichen", (lauf["ergebnis"] or {}).get("halt"))
        self.assertIn(f"args.ab_schritt = {FORTSETZEN_NR}", json.dumps(lauf["ergebnis"], ensure_ascii=False))

    def test_fortsetzen_mit_der_gelesenen_nummer(self):
        """Neuer Lauf mit ab_schritt 27: genau ein Aufruf mit --ab-schritt 27 und DESIGN_PRUEFUNG=aus, ohne Mergen, Bauen und Gate. Ohne
        --ohne-gate: Nur so prüft release.py, dass der App-Stand seit dem grünen Gate gleich ist (FORTSETZEN_OHNE_GATE, Runde 3)."""
        lauf = release_folge({"veroeffentlichen": {"gruen": True}}, ab_schritt=FORTSETZEN_NR)
        self.assertIsNone(lauf["fehler"])
        aufrufe = veroeffentlichen_aufrufe(lauf)
        self.assertEqual(1, len(aufrufe), aufrufe)
        text, befehl = aufrufe[0]
        self.assertIn(f"--ab-schritt {FORTSETZEN_NR}", befehl)
        self.assertNotIn("--ohne-gate", befehl)
        self.assertIn("DESIGN_PRUEFUNG=aus", text)
        self.assertEqual([], [a["label"] for a in lauf["aufrufe"] if a["label"] in self.VORARBEIT])
        self.assertNotEqual("Veröffentlichen", (lauf["ergebnis"] or {}).get("halt"))

    def test_fortsetzen_ohne_falsche_angaben(self):
        """Beim Fortsetzen lief das Gate nicht in diesem Ablauf und die Version wird nicht neu gesetzt: Der Auftrag sagt das nicht, er nennt
        fortschritt.json; ohne ab_schritt bleibt der Satz zum Gate."""
        text, _ = veroeffentlichen_aufrufe(release_folge({"veroeffentlichen": {"gruen": True}}, ab_schritt=FORTSETZEN_NR))[0]
        self.assertNotIn("gerade grün", text)
        self.assertNotIn("setzt die Version", text)
        self.assertIn("fortschritt.json", text)
        text, _ = veroeffentlichen_aufrufe(release_folge({"veroeffentlichen": {"gruen": True}}))[0]
        self.assertIn("gerade grün", text)

    def test_fortsetzen_nie_mit_ohne_gate(self):
        """Runde 3: Weder der erste Lauf noch das Fortsetzen weisen an, mit --ohne-gate fortzusetzen; mit --ohne-gate ließe release.py die
        Prüfung des App-Stands aus, und nach einer Änderung am App-Code liefe die Veröffentlichung mit vorher gebauten Apps weiter."""
        for ab in (None, FORTSETZEN_NR):
            with self.subTest(ab_schritt=ab):
                text, _ = veroeffentlichen_aufrufe(release_folge({"veroeffentlichen": {"gruen": True}}, **({} if ab is None else {"ab_schritt": ab})))[0]
                self.assertNotRegex(text, r"--ab-schritt \d+ --ohne-gate|--ohne-gate --ab-schritt")
                self.assertIn("ohne --ohne-gate", text)
                self.assertIn("FORTSETZEN_OHNE_GATE", text)

    def test_ab_schritt_nur_ganze_zahl(self):
        """args.ab_schritt geht in eine Befehlszeile: Text wird abgelehnt, bevor ein Agent startet."""
        lauf = release_folge({}, ab_schritt="27; rm")
        self.assertIsNotNone(lauf["fehler"])
        self.assertEqual([], lauf["aufrufe"])

    def test_nie_ein_zweites_veroeffentlichen_von_vorn(self):
        """Nach rot mit Nummer startet kein Aufruf release.py --veroeffentlichen ohne --ab-schritt."""
        lauf = release_folge({"veroeffentlichen": [self.ROT, {"gruen": True}]})
        for _, befehl in veroeffentlichen_aufrufe(lauf)[1:]:
            self.assertRegex(befehl, r"--ab-schritt \d+")

    def test_ohne_nummer_halt(self):
        """Schutz: rot ohne Nummer (Abbruch vor der Version): Halt beim Veröffentlichen, kein weiterer Lauf."""
        lauf = release_folge({"veroeffentlichen": {"gruen": False, "grund": "Bausteine nicht geprüft"}})
        self.assertEqual("Veröffentlichen", (lauf["ergebnis"] or {}).get("halt"))
        self.assertEqual(1, len(veroeffentlichen_aufrufe(lauf)))

    def test_bleibend_rot_endet(self):
        """Schutz: immer rot mit Nummer: der Ablauf endet mit Halt beim Veröffentlichen nach höchstens wenigen Anläufen."""
        lauf = release_folge({"veroeffentlichen": self.ROT})
        self.assertIsNone(lauf["fehler"])
        self.assertEqual("Veröffentlichen", (lauf["ergebnis"] or {}).get("halt"))
        self.assertLessEqual(len(veroeffentlichen_aufrufe(lauf)), VEROEFFENTLICHEN_HOECHSTENS)


# ---------------------------------------------------------------- A11: erst /health mit neuer Version, dann Protokoll einmal

@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne Ausroll-Werkzeuge")
class AusrollenGesundheitMitVersion(unittest.TestCase):
    """A11: zeiterfassung_ausrollen.nachweisen wartet auf /health 200 MIT der neuen Version, liest danach das Protokoll genau einmal.
    Widerspricht bewusst tests/test_ausrollen_debug.py (Protokoll bis PROTOKOLL_VERSUCHE mal): der Plan ersetzt die Blicke durch das Warten."""

    def setUp(self):
        """Ziel im Temp-Ordner, Version Quelle = Ziel = NEUE_VERSION, keine Wartezeit, Protokoll als zählende Attrappe."""
        self.ziel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ziel, True)
        self.werte = {"ziel": self.ziel, "helfer": self.ziel, "gesundheit": ADRESSE, "projekt": ausrollen.CONTAINER, "ssh": "", "start": ""}
        self.protokoll_zeilen, self.protokoll_blicke = [STARTZEILE], 0
        for ziel, wert in (("version_lesen", lambda ordner: NEUE_VERSION), ("PAUSE", lambda s: None),
                           ("protokoll_seit_neustart", self.protokoll)):
            p = mock.patch.object(ausrollen, ziel, wert)
            p.start()
            self.addCleanup(p.stop)

    def protokoll(self, werte, marke):
        """Statt protokoll_seit_neustart: zählt die Blicke. -> (Zeilen, Quelle)."""
        self.protokoll_blicke += 1
        return list(self.protokoll_zeilen), ""

    def nachweisen(self, gesundheit: Gesundheit) -> list:
        """ausrollen.nachweisen mit der Attrappe für urlopen. -> Nachweis. Fehler: ausrollen.Abbruch."""
        nachweis = []
        with mock.patch.object(urllib.request, "urlopen", gesundheit):
            ausrollen.nachweisen(self.werte, "0", nachweis)
        return nachweis

    def test_alte_version_zaehlt_nicht_als_gesund(self):
        """200 mit alter Version zweimal, dann die neue: drei Abrufe, danach das Protokoll genau einmal."""
        g = Gesundheit(ALTE_VERSION, ALTE_VERSION, NEUE_VERSION)
        self.nachweisen(g)
        self.assertEqual(3, g.abrufe)
        self.assertEqual(1, self.protokoll_blicke)

    def test_neue_version_kommt_nie(self):
        """Nur die alte Version: Abbruch ohne Adresse in der Meldung, das Protokoll gilt nicht als Nachweis."""
        with self.assertRaises(ausrollen.Abbruch) as fehler:
            self.nachweisen(Gesundheit(ALTE_VERSION))
        self.assertNotIn("beispiel.invalid", str(fehler.exception))

    def test_protokoll_leer_einmal_gelesen(self):
        """Gesund mit neuer Version, Protokoll leer: Abbruch nach genau einem Blick (keine starren 30 s mehr)."""
        self.protokoll_zeilen = []
        with self.assertRaises(ausrollen.Abbruch):
            self.nachweisen(Gesundheit(NEUE_VERSION))
        self.assertEqual(1, self.protokoll_blicke)

    def test_erst_503_dann_neue_version(self):
        """Schutz: zuerst 503 (Dienst startet), dann 200 mit neuer Version: grün, Nachweis nennt /health."""
        antworten = [Antwort(NEUE_VERSION, 503), Antwort(NEUE_VERSION)]

        def abruf(*_, **__):
            """503 als HTTPError wie urllib, danach 200."""
            a = antworten.pop(0) if len(antworten) > 1 else antworten[0]
            if a.status != 200:
                raise urllib.error.HTTPError(ADRESSE, a.status, "Service Unavailable", {}, None)
            return a

        nachweis = self.nachweisen(abruf)
        self.assertTrue(any("/health" in z for z in nachweis), nachweis)


@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne Ausroll-Werkzeuge")
class ZurueckGesundheitMitVersion(unittest.TestCase):
    """A11: zeiterfassung_zurueck.nachweisen wartet ebenso auf /health mit der Version der Kopie (der Rückweg-Neustart wurde einmal nicht bestätigt)."""

    def setUp(self):
        """Ordner im Temp-Ordner, Version am Ziel = Kopie, Log mit Startzeile, keine Wartezeit."""
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.werte = {zurueck.ORDNER: self.ordner, zurueck.ADRESSE: "https://beispiel.invalid", zurueck.LOG: ["log"]}
        for ziel, wert in (("version_in", lambda ordner: ALTE_VERSION), ("PAUSE", lambda s: None),
                           ("ausfuehren", lambda argv, name: STARTZEILE + "\n")):
            p = mock.patch.object(zurueck, ziel, wert)
            p.start()
            self.addCleanup(p.stop)

    def maengel(self, gesundheit: Gesundheit) -> list:
        """zurueck.nachweisen mit der Attrappe (ABRUFEN und urlopen). -> Mängel."""
        with mock.patch.object(zurueck, "ABRUFEN", gesundheit), mock.patch.object(urllib.request, "urlopen", gesundheit), \
                contextlib.redirect_stdout(io.StringIO()):
            return zurueck.nachweisen(self.werte, ALTE_VERSION)

    def test_erst_die_falsche_version_dann_die_kopie(self):
        """Zurück auf ALTE_VERSION: /health meldet erst noch die neue, dann die alte: keine Mängel, mindestens zwei Abrufe."""
        g = Gesundheit(NEUE_VERSION, ALTE_VERSION)
        self.assertEqual([], self.maengel(g))
        self.assertGreaterEqual(g.abrufe, 2)

    def test_version_kommt_nie(self):
        """/health meldet immer die falsche Version: ein Mangel zu /health, ohne Adresse."""
        maengel = self.maengel(Gesundheit(NEUE_VERSION))
        self.assertTrue(any("/health" in m for m in maengel), maengel)
        self.assertFalse(any("beispiel.invalid" in m for m in maengel), maengel)


# ---------------------------------------------------------------- A13: release_zeiten.py

def zeilen(*laeufe) -> str:
    """Inhalt einer Zeitdatei: je Lauf (Zeitpunkt-Präfix, [(Nummer, Sekunden, Text)]) die Zeilen wie release.gemessen."""
    return "".join(f"{zeit}\t{sek:.1f}\t{nr}. {text}\n" for zeit, schritte in laeufe for nr, sek, text in schritte)


@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne Bauwerkzeuge")
class ReleaseZeiten(unittest.TestCase):
    """A13: release_zeiten nennt je Schritt Median der letzten 5 Läufe, Streuung und Wiederholungen aus der Zeitdatei.
    Annahme: Aufruf mit dem Pfad der Zeitdatei als einzigem Argument, je Schritt eine Zeile mit seinem Text (ohne Nummer)."""

    PROGRAMM = os.path.join(BAUEN, "release_zeiten" + ".py")

    def aufruf(self, inhalt) -> subprocess.CompletedProcess:
        """Das Programm über eine Zeitdatei mit inhalt (None: Datei fehlt). -> Ergebnis des Prozesses."""
        self.assertTrue(os.path.isfile(self.PROGRAMM), "release_zeiten fehlt in werkzeuge/bauen")
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        pfad = os.path.join(ordner, "schrittzeiten.tsv")
        if inhalt is not None:
            with open(pfad, "w", encoding="utf-8", newline="\n") as f:
                f.write(inhalt)
        return subprocess.run([sys.executable, self.PROGRAMM, pfad], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=60, cwd=WURZEL)

    def zeile(self, ausgabe: str, text: str) -> str:
        """Die Ausgabezeile zu einem Schritt."""
        treffer = [z for z in ausgabe.splitlines() if text in z]
        self.assertTrue(treffer, f"keine Zeile zu {text!r}:\n{ausgabe}")
        return treffer[0]

    def assertMedian(self, zeile: str, wert: int):
        """wert steht als Zahl (auch mit ,0 oder .0) in zeile."""
        self.assertRegex(zeile, rf"(?<![\d.,]){wert}(?:[.,]0)?(?![\d.,]*\d)", zeile)

    def laeufe(self, werte, text="Bau alles") -> str:
        """Je Wert ein Lauf mit nur diesem Schritt, Tage fortlaufend über den Schalttag 29.02.2028."""
        tage = ["2028-02-27", "2028-02-28", "2028-02-29", "2028-03-01", "2028-03-02", "2028-03-03", "2028-03-04", "2028-03-05"]
        return zeilen(*[(f"{tage[i]} 12:00", [(11, w, text)]) for i, w in enumerate(werte)])

    def test_median_der_letzten_fuenf(self):
        """Sechs Läufe, der älteste ein Ausreißer (1 500 s): Median der letzten fünf (30), der Ausreißer zählt nicht."""
        r = self.aufruf(self.laeufe([1500, 10, 20, 30, 40, 50]))
        self.assertEqual(0, r.returncode, r.stderr[-800:])
        zeile = self.zeile(r.stdout, "Bau alles")
        self.assertMedian(zeile, 30)
        self.assertNotIn("1500", zeile.replace(" ", "").replace(".", ""))

    def test_genau_fuenf_und_weniger(self):
        """Genau fünf Läufe: Median aller fünf; drei Läufe: Median der drei."""
        for werte, median in (([5, 50, 20, 40, 10], 20), ([10, 60, 20], 20)):
            with self.subTest(werte=werte):
                r = self.aufruf(self.laeufe(werte))
                self.assertEqual(0, r.returncode, r.stderr[-800:])
                self.assertMedian(self.zeile(r.stdout, "Bau alles"), median)

    def test_null_sekunden(self):
        """Ein Schritt mit 0,0 s in jedem Lauf: Median 0, kein Fehler (keine Division durch null in der Streuung)."""
        r = self.aufruf(self.laeufe([0, 0, 0]))
        self.assertEqual(0, r.returncode, r.stderr[-800:])
        self.assertMedian(self.zeile(r.stdout, "Bau alles"), 0)

    def test_kaputte_zeilen_und_fehlende_datei(self):
        """Kaputte Zeilen fallen weg; eine fehlende Datei endet ohne Traceback."""
        inhalt = "kaputt\n2028-01-01 10:00\tkeine-zahl\t11. Bau alles\n" + self.laeufe([7])
        r = self.aufruf(inhalt)
        self.assertEqual(0, r.returncode, r.stderr[-800:])
        self.assertMedian(self.zeile(r.stdout, "Bau alles"), 7)
        r = self.aufruf(None)
        self.assertNotIn("Traceback", r.stderr + r.stdout)

    def test_wiederholung_im_release_ueber_mitternacht_und_jahreswechsel(self):
        """Ein Release wie am 09.12.: zweimal Abbruch bei den Kopie-Tests, Fortsetzen ab der Weitergabe, über Mitternacht und den Jahreswechsel.
        Weitergabe, Wiki-Aufnahme und Kopie-Tests sind als wiederholt genannt, der Abschluss (einmal) nicht."""
        vor = [(1, 0.1, "Signierschlüssel vorhanden"), (9, 6.0, "Bausteine prüfen")]
        mitte = [(21, 14.5, "Weitergabe bauen"), (23, 320.0, "Wiki aufnehmen"), (27, 360.0, "Kopie testen")]
        inhalt = zeilen(("2027-12-31 23:40", vor + [(11, 165.0, "Bau alles")] + mitte), ("2027-12-31 23:55", vor + mitte),
                        ("2028-01-01 00:10", vor + mitte + [(28, 0.7, "Abschluss")]))
        r = self.aufruf(inhalt)
        self.assertEqual(0, r.returncode, r.stderr[-800:])
        for text in ("Weitergabe bauen", "Wiki aufnehmen", "Kopie testen"):
            self.assertRegex(self.zeile(r.stdout, text), r"(?i)wiederhol", text)
        self.assertNotRegex(self.zeile(r.stdout, "Abschluss"), r"(?i)wiederhol")
        self.assertNotRegex(self.zeile(r.stdout, "Bau alles"), r"(?i)wiederhol")


# ---------------------------------------------------------------- A28: Zeitangaben nur an einer Stelle

@unittest.skipUnless(QUELLPROJEKT, "GitHub-Kopie ohne Vorlagen")
class ZeitenNurInMesswerten(unittest.TestCase):
    """A28: Die veraltete Angabe „Probe der Kopie 27 min“ steht nirgends mehr; Vorlagen-README und ENTWICKLER verweisen auf doku/messwerte."""

    DATEIEN = (os.path.join(".claude", "workflows", "vorlagen", "README.md"), "ENTWICKLER.md", "CLAUDE.md")
    MIT_VERWEIS = DATEIEN[:2]

    def lesen(self, rel: str) -> str:
        """Text einer Datei im Projekt."""
        with open(os.path.join(WURZEL, rel), encoding="utf-8") as f:
            return f.read()

    def test_keine_veraltete_kopie_dauer(self):
        """„27 min“ für die Probe der Kopie steht in keiner der Dateien."""
        for rel in self.DATEIEN:
            with self.subTest(rel):
                self.assertNotRegex(self.lesen(rel), r"Probe der Kopie\s+27\s*min")

    def test_verweis_auf_messwerte(self):
        """Der Zeitplan-Absatz verweist auf doku/messwerte statt eigene Zahlen zu führen."""
        for rel in self.MIT_VERWEIS:
            with self.subTest(rel):
                absatz = next((z for z in self.lesen(rel).splitlines() if "Zeitplan nur aus gemessenen Dauern" in z), "")
                self.assertIn("doku/messwerte", absatz, rel)

    def test_vorlagen_ohne_eigene_dauer(self):
        """Die Kommentare der Workflow-Vorlagen nennen keine Dauer in Minuten (veraltet sonst), nur den Verweis auf doku/messwerte."""
        ordner = os.path.join(".claude", "workflows", "vorlagen")
        for name in sorted(os.listdir(os.path.join(WURZEL, ordner))):
            if name.endswith(".js"):
                with self.subTest(name):
                    kommentare = [z for z in self.lesen(os.path.join(ordner, name)).splitlines() if z.lstrip().startswith("//")]
                    self.assertEqual([], [z for z in kommentare if re.search(r"\d+[- ]?min\b", z)])

    def test_design_lauf_ohne_eigene_dauer(self):
        """Die Dauer des vollen Design-Laufs steht nur in doku/messwerte, nicht in README oder ENTWICKLER (dort zwei verschiedene Zahlen)."""
        for rel in ("README.md", "ENTWICKLER.md"):
            with self.subTest(rel):
                self.assertNotRegex(self.lesen(rel), r"ganzer Lauf dauert etwa \d+|rund \d+ Minuten bei \d+ Kombinationen")

    def test_messwerte_unter_festem_namen(self):
        """Runde 3: Zeitangaben stehen in MESSWERTE ohne Datum im Namen; kein Werkzeug, keine Vorlage und kein Dokument außer dem Archiv
        verweist auf einen datierten Stand, sonst zieht jede neue Messung viele Stellen nach (A28)."""
        self.assertTrue(self.lesen(MESSWERTE))
        for rel in ("ENTWICKLER.md", "README.md", ".claude/workflows/vorlagen/README.md", ".claude/workflows/vorlagen/release.js",
                    ".claude/workflows/vorlagen/pruefrunde.js"):
            with self.subTest(rel):
                self.assertNotRegex(self.lesen(rel), r"messwerte-\d{4}\.md")

    def test_messwerte_ohne_schrittnummer(self):
        """Schrittnummern verschieben sich, sobald release.py einen Schritt einfügt: Messwerte und der Absatz zum Zwischenspeicher nennen Namen."""
        absatz = next((z for z in self.lesen("ENTWICKLER.md").splitlines() if z.startswith("Zwischenspeicher und Hüllenprüfung")), "")
        for rel, text in ((MESSWERTE, self.lesen(MESSWERTE)), ("ENTWICKLER.md", absatz)):
            with self.subTest(rel):
                self.assertTrue(text)
                self.assertNotRegex(text, r"Schritte? \d+")


if __name__ == "__main__":
    unittest.main()
