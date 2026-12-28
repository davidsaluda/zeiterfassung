# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu Z3 „Design-Lauf schneller“ (Entscheidung des Entwicklers 14.12.2026): schneller nur ohne Verlust an Aussage.

Verglichen wird mit dem Stand vor Z3 (BASIS, per git archive in eine Temp-Kopie geholt): kein Zustand, keine Kombination, keine Auswahl, keine
Befundart und kein Messaufruf darf wegfallen, keine Ausnahme (ERLAUBT) dazukommen. Untergrenzen statt fester Zahlen, weil andere Zweige
(etwa die Glas-Messung) mit Absicht Zustände ergänzen. Dazu: Verteilung auf Teile lässt keine Kombination aus, ein Befund in einem Teil bleibt im
Ergebnis, Chrome und Prüf-Dienst bleiben auf 127.0.0.1.
"""
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock

try:
    import pruef_design
except ImportError:                                                # fehlt in der Weitergabe-Kopie
    pruef_design = None

BASIS = "02538b8a0"                                                # Stand vor Z3 (Arbeitskopien ze-design-tempo-1412*)
MJS = "werkzeuge/pruefen/pruef_design.mjs"
SCHALTER = "werkzeuge/pruefen/chrome_schalter.mjs"
ZUSTAENDE_ORDNER = "werkzeuge/pruefen/zustaende"
MESSUNG = "doku/design_pruefung.js"
BASIS_DATEIEN = ["werkzeuge/pruefen", MESSUNG]                     # genug für pruef_design.mjs --liste
AUSWAHLEN = ([], ["--voll", "-"], ["--voll", "urlaub"])            # voller Lauf, Gate-Stichprobe, Gate mit einer Seite voll
WARTEZEIT = 120
# Ausnahmen, die nach BASIS mit Grund dazukamen: je genau eine Zeile, eng auf einen neuen Zustand (kann keinen alten Befund verschlucken).
# 16.12.2026 (Notiz Heute): lange Anmerkung im Knopf der Karte Heute endet gewollt mit Punkten
NEUE_AUSNAHMEN = ('  [/^start\\/heute-notiz-gespeichert abgeschnitten: span „Zahnarzt /, "Lange Anmerkung im Knopf der Karte Heute endet gewollt einzeilig mit Punkten (sonst sprengte sie die Karte); ganz steht sie im Namen für den Screenreader und im Feld nach einem Tipp"],',
                  # 16.12.2026 (Sichtung): Programmfehler beim Zeichnen geht mit Absicht in die Konsole (Zustand tag/fehler-zeichnen)
                  '  [/^tag\\/fehler-zeichnen\\S* konsole: TypeError: Prüffehler beim Zeichnen/, "Der Zustand erzwingt einen Programmfehler beim Zeichnen; die Fehlerseite schreibt die technische Meldung mit Absicht in die Konsole statt auf die Seite (grundlage.seitenFehlerText)"],',
                  # 27.12.2026 (Durchgang 10): Die Rückfrage beim Speichern eines inzwischen geänderten Tages beruht auf einer gewollten 409
                  '  [/^tag\\/blatt-aenderung-rueckfrage[ -].*konsole: Failed to load resource: the server responded with a status of 409 /, "Gewollte Ablehnung 409 (Kennung tag_geaendert) beim Speichern eines inzwischen geänderten Tages: Der Browser meldet jede Antwort ab 400 so, die Rückfrage im Blatt ist die Behandlung"],',)


def _git():
    """Pfad zu git, None wenn nicht da."""
    return shutil.which("git")


def _basis_da() -> bool:
    """Ob das Quellprojekt mit Node, git und dem Commit BASIS vorliegt."""
    if pruef_design is None or not shutil.which("node") or not _git():
        return False
    aus = subprocess.run([_git(), "-C", pruef_design.HIER, "cat-file", "-e", f"{BASIS}^{{commit}}"], capture_output=True)
    return aus.returncode == 0


def _basis_auspacken(ziel: str):
    """Legt die Dateien aus BASIS_DATEIEN im Stand BASIS unter ziel ab."""
    roh = subprocess.run([_git(), "-C", pruef_design.HIER, "archive", "--format=tar", BASIS, *BASIS_DATEIEN],
                         capture_output=True, check=True, timeout=WARTEZEIT).stdout
    with tarfile.open(fileobj=io.BytesIO(roh)) as tar:
        tar.extractall(ziel, filter="data")


def _liste(wurzel: str, argumente: list) -> dict:
    """pruef_design.mjs --liste im Ordner wurzel. Rückgabe: gelesene JSON-Liste."""
    aus = subprocess.run([shutil.which("node"), os.path.join(wurzel, MJS), "--liste", *argumente], capture_output=True, text=True,
                         encoding="utf-8", timeout=WARTEZEIT, check=True, cwd=wurzel)
    return json.loads(aus.stdout)


def _lesen(wurzel: str, name: str) -> str:
    """Text der Datei name unter wurzel."""
    with open(os.path.join(wurzel, name), encoding="utf-8") as f:
        return f.read()


def _werkzeug_quelle(wurzel: str) -> str:
    """pruef_design.mjs, chrome_schalter.mjs und alle zustaende/*.mjs unter wurzel als ein Text."""
    ordner = os.path.join(wurzel, ZUSTAENDE_ORDNER)
    teile = [_lesen(wurzel, MJS), _lesen(wurzel, SCHALTER)]
    teile += [_lesen(ordner, n) for n in sorted(os.listdir(ordner)) if n.endswith(".mjs")]
    return "\n".join(teile)


def befundarten(quelle: str) -> set:
    """Arten aus melden(k, zustand, "<art>", …) im Werkzeug."""
    return set(re.findall(r'melden\(\w+, [\w.]+, "([a-z-]+)"', quelle))


def messaufrufe(quelle: str) -> set:
    """In der Seite aufgerufene Mess- und Hilfsfunktionen (__name( im Werkzeug, designMessen, designMarken …)."""
    return set(re.findall(r"\b(__[a-zA-Z]+|design[A-Z][a-zA-Z]+)\(", quelle))


def seitenfunktionen(quelle: str) -> set:
    """Namen, die das Werkzeug oder die Messung als window.<name> = … in der Seite anlegt."""
    return set(re.findall(r"window\.(\w+)\s*=[^=]", quelle))


def erlaubt_block(quelle: str) -> str:
    """Quelltext der Ausnahmen (const ERLAUBT_ALLE = [ … ];) samt Filter, der daraus ERLAUBT macht."""
    treffer = re.search(r"const ERLAUBT_ALLE = \[.*?\n\];\n(?://[^\n]*\n)*const ERLAUBT = [^\n]*", quelle, re.S)
    return treffer.group(0) if treffer else ""


def fetch_ziele(quelle: str) -> list:
    """Erstes Argument jedes fetch( im Werkzeug (Anfang bis Komma oder Klammer)."""
    return re.findall(r"fetch\(([^,)]*)", quelle)


def fremde_ziele(quelle: str) -> list:
    """fetch-Ziele mit fester Adresse außer http://127.0.0.1 (Ziele aus Variablen wie ADRESSE zählen als lokal, die Adresse prüft der Test einzeln)."""
    return [z for z in fetch_ziele(quelle) if z.lstrip("`\"'").startswith(("http:", "https:")) and not z.lstrip("`\"'").startswith("http://127.0.0.1")]


def plan_verluste(basis: dict, jetzt: dict, zugelassen: int = 0) -> list:
    """Was der Plan jetzt gegen basis verliert (Zustände, Seiten, Reihenfolge je Phase, Kombinationen, Auswahl, Bilder, Rundgang, neue Ausnahmen).
    zugelassen: Zahl der geprüften Ausnahmen aus NEUE_AUSNAHMEN, die jetzt mehr da sein dürfen. Rückgabe: Liste lesbarer Gründe, leer = nichts verloren."""
    gruende = []
    for name, seite in basis["zustaende"].items():
        if jetzt["zustaende"].get(name) != seite:
            gruende.append(f"Zustand {name} (Seite {seite}) fehlt oder hat eine andere Seite")
    for phase, namen in basis["phasen"].items():
        rest = iter(jetzt["phasen"].get(phase, []))
        if not all(n in rest for n in namen):                       # Teilfolge: Reihenfolge der alten Zustände bleibt
            gruende.append(f"Phase {phase}: alte Zustände fehlen oder stehen in anderer Reihenfolge")
    neu = {k["name"]: k for k in jetzt["kombis"]}
    for k in basis["kombis"]:
        n = neu.get(k["name"])
        if n is None:
            gruende.append(f"Kombination {k['name']} fehlt")
            continue
        for feld in ("gewaehlt", "alle"):
            if n[feld] < k[feld]:
                gruende.append(f"{k['name']}: {feld} {n[feld]} < {k[feld]}")
        for feld in ("bilder", "rundgang"):
            zahlen = all(type(w) is int for w in (n[feld], k[feld]))   # Z3 liefert beim Rundgang die Seitenzahl, der alte Plan ja/nein
            if (n[feld] < k[feld]) if zahlen else bool(n[feld]) != bool(k[feld]):
                gruende.append(f"{k['name']}: {feld} {n[feld]} statt {k[feld]}")
    if jetzt["ausnahmen"] != basis["ausnahmen"] + zugelassen:
        gruende.append("Ausnahmen (ERLAUBT) geändert: ein Befund könnte verschluckt werden")
    return gruende


@unittest.skipUnless(_basis_da(), "nur im Quellprojekt mit Node, git und dem Commit vor Z3")
class OhneVerlustAnAussage(unittest.TestCase):
    """Der beschleunigte Lauf prüft mindestens, was der Stand vor Z3 prüfte."""

    @classmethod
    def setUpClass(cls):
        """Holt den Stand BASIS in eine Temp-Kopie und liest beide Pläne je Auswahl einmal."""
        cls.basis_ordner = tempfile.mkdtemp()
        _basis_auspacken(cls.basis_ordner)
        cls.plaene = {tuple(a): (_liste(cls.basis_ordner, a), _liste(pruef_design.HIER, a)) for a in AUSWAHLEN}
        cls.quelle_basis = _werkzeug_quelle(cls.basis_ordner) + _lesen(cls.basis_ordner, MESSUNG)
        cls.quelle_jetzt = _werkzeug_quelle(pruef_design.HIER) + _lesen(pruef_design.HIER, MESSUNG)

    @classmethod
    def tearDownClass(cls):
        """Löscht die Temp-Kopie."""
        shutil.rmtree(cls.basis_ordner, True)

    def test_plan_verliert_nichts(self):
        """Je Auswahl (voll, Gate-Stichprobe, Gate mit Seite urlaub): alle alten Zustände mit ihrer Seite und Reihenfolge, alle Kombinationen mit
        mindestens so vielen gewählten Zuständen, Bilder und Rundgang wie vorher, ERLAUBT unverändert."""
        for auswahl, (basis, jetzt) in self.plaene.items():
            with self.subTest(auswahl=" ".join(auswahl) or "voll"):
                self.assertEqual(plan_verluste(basis, jetzt, len(NEUE_AUSNAHMEN)), [])

    def test_waechter_plan_erkennt_verlust(self):
        """Gegenprobe: ein fehlender Zustand, eine kleinere Auswahl, ein abgeschaltetes Bild und eine neue Ausnahme fallen auf."""
        basis = self.plaene[()][0]
        jetzt = json.loads(json.dumps(basis))
        self.assertEqual(plan_verluste(basis, jetzt), [])
        name = next(iter(jetzt["zustaende"]))
        del jetzt["zustaende"][name]
        jetzt["kombis"][0]["gewaehlt"] -= 1
        jetzt["kombis"][-1]["bilder"] = not jetzt["kombis"][-1]["bilder"]
        jetzt["ausnahmen"] += 1
        self.assertEqual(len(plan_verluste(basis, jetzt)), 4)
        self.assertEqual(len(plan_verluste(basis, jetzt, 1)), 3)                # eine zugelassene neue Ausnahme zählt nicht als Verlust

    def test_waechter_rundgang_seiten(self):
        """Gegenprobe Rundgang: Seitenzahl gegen Seitenzahl zählt weniger Seiten als Verlust (16 -> 15); gegen den alten Plan (ja/nein) zählt nur,
        ob der Rundgang bleibt."""
        def plan(rundgang):
            """Plan mit einer Kombination und dem Rundgang rundgang."""
            return {"zustaende": {}, "phasen": {}, "ausnahmen": 0,
                    "kombis": [{"name": "k", "gewaehlt": 1, "alle": 1, "bilder": False, "rundgang": rundgang}]}
        self.assertEqual(len(plan_verluste(plan(16), plan(15))), 1)
        self.assertEqual(plan_verluste(plan(16), plan(16)), [])
        self.assertEqual(plan_verluste(plan(True), plan(16)), [])
        self.assertEqual(len(plan_verluste(plan(True), plan(0))), 1)

    def test_ausnahmen_unveraendert(self):
        """Keine Ausnahme dazu, keine breiter: der Block ERLAUBT_ALLE und sein Filter sind Wort für Wort wie vorher (sonst wird ein Befund verschluckt),
        bis auf die Zeilen aus NEUE_AUSNAHMEN, die genau so dastehen."""
        alt = erlaubt_block(_lesen(self.basis_ordner, MJS))
        self.assertTrue(alt)
        jetzt = erlaubt_block(_lesen(pruef_design.HIER, MJS)).splitlines()
        for zeile in NEUE_AUSNAHMEN:
            self.assertEqual(jetzt.count(zeile), 1, zeile)
        self.assertEqual("\n".join(z for z in jetzt if z not in NEUE_AUSNAHMEN), alt)

    def test_befundarten_bleiben(self):
        """Jede Befundart, die das Werkzeug vorher melden konnte (bild, flackert, laden, sprung …), meldet es weiter."""
        self.assertLessEqual(befundarten(self.quelle_basis), befundarten(self.quelle_jetzt))
        self.assertIn("flackert", befundarten(self.quelle_jetzt))

    def test_messaufrufe_bleiben(self):
        """Jede Messung in der Seite (designMessen, __barriere, __ohneFokus, __lage, __quetsch, __umbruch …) läuft weiter, und jede
        Funktion, die das Werkzeug oder die Messung in der Seite anlegt, gibt es weiter."""
        self.assertLessEqual(messaufrufe(self.quelle_basis), messaufrufe(self.quelle_jetzt))
        self.assertLessEqual(seitenfunktionen(self.quelle_basis), seitenfunktionen(self.quelle_jetzt))

    def test_waechter_befund_und_messung(self):
        """Gegenprobe: ein entfernter Aufruf von __barriere und eine entfernte Art „flackert“ fallen auf."""
        ohne = self.quelle_basis.replace("__barriere(", "__x(").replace('"flackert"', '"x"')
        self.assertFalse(messaufrufe(self.quelle_basis) <= messaufrufe(ohne))
        self.assertFalse(befundarten(self.quelle_basis) <= befundarten(ohne))


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class BefundBleibtImErgebnis(unittest.TestCase):
    """Mehr Teile oder Seiten gleichzeitig dürfen keinen Befund verschlucken."""

    def test_rueckgabe_bei_befund(self):
        """pruef_design.mjs endet mit 1, wenn es Befunde oder fehlende Text-Referenzen gibt (Zeile im Quelltext)."""
        quelle = _lesen(pruef_design.HIER, MJS)
        self.assertRegex(quelle, r"code = gruppen\.size \|\| textFehlt\.length \? 1 : 0;")

    def _lauf(self, codes):
        """_teile_laufen mit Teilen, die mit codes enden (ohne node). Rückgabe: (Ergebnis, Gründe)."""
        prozesse = []
        for c in codes:
            p = mock.Mock()
            p.wait.return_value = p.poll.return_value = c
            prozesse.append(p)
        with mock.patch.object(pruef_design, "_teil_starten", side_effect=prozesse), \
                mock.patch.object(pruef_design, "_freie_ports", return_value=list(range(1, len(codes) + 1))):
            return pruef_design._teile_laufen("node", [], [[str(i)] for i in range(len(codes))], [f"d{i}" for i in range(len(codes))])

    def test_befund_in_einem_teil_bleibt(self):
        """Ein Teil mit Befund (1) unter vielen ohne (0) ergibt 1, egal an welcher Stelle; alle ohne Befund ergeben 0; Grenzfall ein Teil."""
        for anzahl in (1, 2, 8, 16):
            for stelle in range(anzahl):
                with self.subTest(teile=anzahl, stelle=stelle):
                    codes = [0] * anzahl
                    codes[stelle] = 1
                    self.assertEqual(self._lauf(codes), (1, []))
            self.assertEqual(self._lauf([0] * anzahl), (0, []))


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class VerteilungVollstaendig(unittest.TestCase):
    """Jede Kombination läuft in genau einem Teil, auch mit mehr Teilen als heute."""

    def pruefen(self, gewichte, teile):
        """Prüft, dass verteilen jede Kombination genau einmal und höchstens teile Teile liefert."""
        aus = pruef_design.verteilen(gewichte, teile)
        flach = [n for t in aus for n in t]
        self.assertEqual(sorted(flach), sorted(gewichte))
        self.assertLessEqual(len(aus), teile)
        self.assertEqual(aus, pruef_design.verteilen(dict(reversed(list(gewichte.items()))), teile))

    def test_grenzfaelle(self):
        """1 Teil, so viele Teile wie Kombinationen, mehr Teile als Kombinationen, gleiche Gewichte, Gewicht 0 und 34 Kombinationen auf 1 bis 40."""
        self.pruefen({"a": 1.0}, 1)
        self.pruefen({"a": 3.0, "b": 2.0}, 2)
        self.pruefen({"a": 3.0, "b": 2.0}, 5)
        self.pruefen({n: 1.0 for n in "abcdef"}, 4)
        self.pruefen({"a": 0.0, "b": 0.0, "c": 5.0}, 2)
        gewichte = {f"k{i:02}": float((i * 7) % 11 + 1) for i in range(34)}
        for teile in range(1, 41):
            with self.subTest(teile=teile):
                self.pruefen(gewichte, teile)

    def test_teile_zahl_grenzen(self):
        """Nie mehr Teile als der Speicher trägt oder HO_DESIGN_TEILE erlaubt, nie mehr als max(MIN_TEILE, Kerne), immer mindestens 1."""
        je = pruef_design.SPEICHER_JE_TEIL
        for kerne in (None, 1, 2, 4, 16, 64):
            for frei in (None, 0, je - 1, je, 3 * je, 1000 * je):
                for grenze in (None, 1, 3, 100):
                    with self.subTest(kerne=kerne, frei=frei, grenze=grenze):
                        zahl = pruef_design.teile_zahl(kerne, frei, grenze)
                        self.assertGreaterEqual(zahl, 1)
                        self.assertLessEqual(zahl, max(pruef_design.MIN_TEILE, kerne or 0))
                        if frei is not None:
                            self.assertLessEqual(zahl, max(1, frei // je))
                        if grenze:
                            self.assertLessEqual(zahl, grenze)


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class NurLokal(unittest.TestCase):
    """Mehr Chrome-Seiten oder wiederverwendete Dienste bleiben auf 127.0.0.1 (keine Verbindung nach außen, kein offener Debug-Port)."""

    def test_chrome_und_dienst_lokal(self):
        """Kein 0.0.0.0 und keine --remote-debugging-address im Werkzeug; der Prüf-Dienst bleibt auf 127.0.0.1; fetch nur lokal."""
        quelle = _werkzeug_quelle(pruef_design.HIER) + _lesen(pruef_design.HIER, "pruef_design.py")
        self.assertNotIn("0.0.0.0", quelle)
        self.assertNotIn("--remote-debugging-address", quelle)
        self.assertRegex(_lesen(pruef_design.HIER, MJS), r"ADRESSE = `http://127\.0\.0\.1:\$\{PORT\}`")
        self.assertEqual(fremde_ziele(_lesen(pruef_design.HIER, MJS)), [])

    def test_waechter_fremdes_ziel(self):
        """Gegenprobe: ein fetch an eine fremde Adresse fällt auf, lokale Ziele nicht."""
        self.assertEqual(fremde_ziele('fetch(`http://127.0.0.1:${p}/json`); fetch(`${ADRESSE}/x`); fetch("api" + p)'), [])
        self.assertEqual(len(fremde_ziele('fetch("https://example.org/x")')), 1)


if __name__ == "__main__":
    unittest.main()
