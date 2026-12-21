# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Auftrag Z3 (14.12.2026): Design-Lauf schneller ohne Verlust an Aussage. Gleiche Zustände, Breiten, Messungen und Bilder; die Teile werden
nach gemessener Zeit je Zustand ausgeglichen, und die Ausgabe zeigt je Teil, wohin die Zeit geht."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import unittest

try:
    import pruef_design
except ImportError:                                              # Weitergabe ohne Prüfwerkzeug
    pruef_design = None

MJS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "werkzeuge", "pruefen", "pruef_design.mjs")
NODE = shutil.which("node")


def quelle() -> str:
    """Quelltext von pruef_design.mjs."""
    with open(MJS, encoding="utf-8") as f:
        return f.read()


def funktion(kopf: str) -> str:
    """Quelltext einer obersten Funktion in pruef_design.mjs, vom Kopf bis zur ersten Zeile, die nur „}“ enthält."""
    teil = quelle()[quelle().index(kopf):]
    return teil[:re.search(r"\n\}\n", teil).start()]


def rechnen(ausdruck: str, anfang: str, ende: str):
    """Wertet ausdruck (JavaScript) mit dem Block anfang bis ende aus pruef_design.mjs aus; -> JSON-Wert."""
    text = quelle()
    block = text[text.index(anfang):text.index(ende)]
    aus = subprocess.run([NODE, "-e", f"{block}\nconsole.log(JSON.stringify({ausdruck}));"],
                         capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(aus.stdout)


@unittest.skipIf(not os.path.exists(MJS), "nur im Quellprojekt")
class SprungZeit(unittest.TestCase):
    """Layoutsprung: Die Wartezeit zwischen den beiden Lagen der Karten steht als eigener Schritt „sprung“ in „Zeit je Schritt“ (Profil, wohin die
    Zeit geht). Sie bleibt voll SPRUNG_MS: Nur den Rest zu warten brachte zu wenig (doku/messwerte.md Z3) und hätte das Bild früher aufgenommen als bei den Referenzen."""

    def test_messen_wartet_voll_und_gestoppt(self):
        m = funktion("async function messen(")
        self.assertRegex(m, r'gestoppt\("sprung",.*warte\(SPRUNG_MS\)')
        self.assertLess(m.index("warte(SPRUNG_MS)"), m.index("!== lage"))


def kombi(name, gewaehlt, alle=None, bilder=False, rundgang=0):
    """Kombination wie in pruef_design.mjs --liste (rundgang: Zahl der Seiten im Rundgang)."""
    return {"name": name, "gewaehlt": gewaehlt, "alle": alle or gewaehlt, "bilder": bilder, "rundgang": rundgang}


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class GewichteAusRaten(unittest.TestCase):
    """Verteilung auf die Teile nach gemessener Zeit je Zustand (build/design-dauer.json), auch im Gate und in Teilläufen. Vorher galt eine Messung
    nur aus ungefilterten Läufen und nur, wenn jede Kombination eine hatte; das Gate läuft immer mit --voll (gefiltert) und schrieb nie,
    seit dem 10.12.2026 (nur Dunkel) fehlten Kombinationen, darum lief jeder Lauf mit der Schätzung (Teile bis 1,2-mal so lang wie gemessen verteilt)."""

    def test_schluessel_mit_bildern(self):
        """Eine Gate-Breite mit Bildern misst anders als ohne: eigener Schlüssel."""
        self.assertEqual(pruef_design.dauer_schluessel(kombi("handy-390-dunkel", 5, bilder=True)), "handy-390-dunkel+bilder")
        self.assertEqual(pruef_design.dauer_schluessel(kombi("handy-390-dunkel", 5)), "handy-390-dunkel")

    def test_alle_gemessen(self):
        """Gewicht = Sekunden je Zustand mal gewählte Zustände, dazu der Rundgang je Seite mal Seiten; auch anteilig im Teillauf."""
        raten = {"a+bilder": {"je": 2.0, "rundgang": 10.0}, "b": {"je": 1.0, "rundgang": 0}}
        kombis = [kombi("a", 50, 600, bilder=True, rundgang=3), kombi("b", 40, 600)]
        self.assertEqual(pruef_design.gewichte(kombis, raten), {"a": 130.0, "b": 40.0})

    def test_messung_fuer_alle_arbeitskopien(self):
        """Die Messung liegt im build/ des Haupt-Repos: Das Gate läuft in einer frischen Arbeitskopie (ohne build/) und fände sonst keine."""
        from werkzeuge.workflow_neu import haupt_wurzel
        self.assertEqual(pruef_design.DAUER, os.path.join(haupt_wurzel(pruef_design.HIER), "build", "design-dauer.json"))

    def test_ohne_bilder_gilt_die_messung_mit_bildern_nicht(self):
        """Gemessen nur mit Bildern, gelaufen ohne: geschätzt (in Sekunden umgerechnet über die gemessenen Kombinationen)."""
        raten = {"a+bilder": {"je": 2.0, "rundgang": 0}, "b": {"je": 1.0, "rundgang": 0}}
        gewichte = pruef_design.gewichte([kombi("a", 10), kombi("b", 10)], raten)
        self.assertEqual(gewichte["b"], 10.0)
        self.assertEqual(gewichte["a"], 10.0)                          # Schätzung 10 Einheiten, Faktor 1,0 aus b

    def test_fehlende_messung_in_sekunden_geschaetzt(self):
        """Fehlt eine Messung, wird sie geschätzt und mit dem Median aus Messung durch Schätzung der übrigen in Sekunden umgerechnet;
        die gemessenen bleiben gemessen."""
        raten = {"a+bilder": {"je": 3.0, "rundgang": 0}, "b": {"je": 1.5, "rundgang": 0}, "c": {"je": 1.5, "rundgang": 0}}
        kombis = [kombi("a", 100, bilder=True), kombi("b", 100), kombi("c", 100), kombi("neu", 100)]
        gewichte = pruef_design.gewichte(kombis, raten)
        self.assertEqual(gewichte["a"], 300.0)
        self.assertEqual(gewichte["neu"], 150.0)                       # Schätzung 100, Faktor 1,5 (Median aus 1,5; 1,5; 1,5)

    def test_ohne_messung_oder_altes_format_geschaetzt(self):
        """Keine Messung oder eine Datei im alten Format (Sekunden je Kombination): reine Schätzung; der Rundgang anteilig nach Seiten
        (RUNDGANG_GEWICHT gilt für alle RUNDGANG_SEITEN; ein Rundgang über 2 Seiten im Teillauf wog vorher wie der volle)."""
        kombis = [kombi("a", 10, bilder=True, rundgang=2), kombi("b", 20)]
        erwartet = {"a": 10 * 2 + pruef_design.RUNDGANG_GEWICHT * 2 / pruef_design.RUNDGANG_SEITEN, "b": 20}
        self.assertEqual(pruef_design.gewichte(kombis, {}), erwartet)
        self.assertEqual(pruef_design.gewichte(kombis, {"a": 900, "b": 400}), erwartet)

    def test_rundgang_ohne_messung_geschaetzt(self):
        """Gemessen ohne Rundgang (Rundgang 0), gelaufen mit: Rundgang aus der Schätzung, umgerechnet wie oben."""
        raten = {"a+bilder": {"je": 1.0, "rundgang": 0}}
        gewichte = pruef_design.gewichte([kombi("a", 10, bilder=True, rundgang=4)], raten)
        self.assertEqual(gewichte["a"], 10 * 1.0 + pruef_design.RUNDGANG_GEWICHT * 4 / pruef_design.RUNDGANG_SEITEN * 0.5)   # Faktor 0,5: 10 s für 20 Einheiten


    def test_ohne_neue_messung_bleibt_die_datei_unberuehrt(self):
        """Liefern die Teile nichts (Teillauf mit Stabilitätsprobe, zu wenige Zustände), wird DAUER nicht neu geschrieben: Die Datei liegt im
        Haupt-Repo und gehört allen Arbeitskopien."""
        import tempfile
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        ziel, teil = os.path.join(ordner, "dauer.json"), os.path.join(ordner, "teil-1.json")
        with open(ziel, "w", encoding="utf-8") as f:
            f.write('{"a": 5}')
        with open(teil, "w", encoding="utf-8") as f:
            f.write("{}")
        os.utime(ziel, (1, 1))
        pruef_design.dauern_zusammenfuehren([teil, os.path.join(ordner, "fehlt.json")], ziel)
        self.assertEqual(os.path.getmtime(ziel), 1)
        with open(ziel, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"a": 5}')

    def test_altes_format_faellt_weg(self):
        """Einträge im alten Format (nur Sekunden, Schlüssel wie „handy-1280-hell“) liest _rate nicht mehr; beim Zusammenführen fallen sie weg,
        sonst blieben sie für immer in DAUER liegen."""
        import tempfile
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        ziel, teil = os.path.join(ordner, "dauer.json"), os.path.join(ordner, "teil-1.json")
        pruef_design._json_schreiben(ziel, {"alt": 686, "b": {"je": 2.0, "rundgang": 1.0}})
        pruef_design._json_schreiben(teil, {"a": {"je": 1.0, "rundgang": 0}})
        pruef_design.dauern_zusammenfuehren([teil], ziel)
        self.assertEqual(pruef_design.json_lesen(ziel), {"a": {"je": 1.0, "rundgang": 0}, "b": {"je": 2.0, "rundgang": 1.0}})

    def test_schreiben_atomar(self):
        """DAUER liegt im Haupt-Repo und gilt für alle Arbeitskopien: Bricht das Schreiben ab, bleibt der alte Inhalt ganz (Temp-Datei und
        os.replace), sonst läse ein anderer Lauf eine halbe Datei als {} und fiele still auf die Schätzung zurück."""
        from unittest import mock
        import tempfile
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        ziel = os.path.join(ordner, "dauer.json")
        pruef_design._json_schreiben(ziel, {"a": 5})
        with mock.patch.object(pruef_design.json, "dump", side_effect=OSError("voll")), self.assertRaises(OSError):
            pruef_design._json_schreiben(ziel, {"a": 6})
        self.assertEqual(pruef_design.json_lesen(ziel), {"a": 5})
        self.assertEqual(os.listdir(ordner), ["dauer.json"])                  # keine Temp-Datei bleibt liegen

    def test_gesperrt_verwirft_messung(self):
        """Hält ein anderer Lauf DAUER gerade offen (Windows: os.replace wirft PermissionError), geht nur die neue Messung verloren; der Lauf
        selbst bricht nicht ab (sonst stürzte ein fertiges Gate am Ende ab)."""
        from unittest import mock
        import tempfile
        ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ordner, True)
        ziel, teil = os.path.join(ordner, "dauer.json"), os.path.join(ordner, "teil-1.json")
        pruef_design._json_schreiben(ziel, {"a": 5})
        pruef_design._json_schreiben(teil, {"a": {"je": 1.0, "rundgang": 0}})
        ausgabe = io.StringIO()
        with mock.patch.object(pruef_design.os, "replace", side_effect=PermissionError("offen")), contextlib.redirect_stdout(ausgabe):
            pruef_design.dauern_zusammenfuehren([teil], ziel)
        self.assertIn(pruef_design.DAUER_BELEGT, ausgabe.getvalue())
        self.assertEqual(pruef_design.json_lesen(ziel), {"a": 5})
        self.assertEqual(sorted(os.listdir(ordner)), ["dauer.json", "teil-1.json"])

@unittest.skipIf(not os.path.exists(MJS) or not NODE, "nur im Quellprojekt mit Node")
class DauerMessen(unittest.TestCase):
    """pruef_design.mjs misst je Kombination Sekunden je Zustand und den Rundgang je Seite (PRUEF_DAUER), nicht in Läufen mit Stabilitätsprobe."""
    ANFANG, ENDE = "// ---- Dauer je Zustand", "// ---- Ende Dauer je Zustand"

    def test_eintrag(self):
        """(Gesamt minus Rundgang) je Zustand und Rundgang je Seite. Keine Messung bei zu wenigen Zuständen (Rauschen) oder weniger als der Hälfte
        aller Zustände der Kombination: Im Gate laufen die Gate-Breiten oft nur mit einer Seite, die überschriebe sonst die Messung des vollen Laufs."""
        self.assertEqual(rechnen("dauerEintrag(130, 30, 50, 3, 60)", self.ANFANG, self.ENDE), {"je": 2, "rundgang": 10})
        self.assertEqual(rechnen("dauerEintrag(100, 0, 40, 0, 40)", self.ANFANG, self.ENDE), {"je": 2.5, "rundgang": 0})
        self.assertIsNone(rechnen("dauerEintrag(10, 0, 3, 0, 3)", self.ANFANG, self.ENDE))
        self.assertIsNone(rechnen("dauerEintrag(100, 0, 40, 0, 600)", self.ANFANG, self.ENDE))
        self.assertIsNotNone(rechnen("dauerEintrag(100, 0, 300, 0, 600)", self.ANFANG, self.ENDE))

    def test_schluessel_wie_python(self):
        """Derselbe Schlüssel wie pruef_design.dauer_schluessel."""
        self.assertEqual(rechnen('[dauerSchluessel({name: "x", bilder: true}), dauerSchluessel({name: "x", bilder: false})]', self.ANFANG, self.ENDE),
                         ["x+bilder", "x"])

    def test_geplant_und_alle_auf_derselben_grundlage(self):
        """dauerEintrag vergleicht die geplanten Zustände (p.liste je Phase aus phasenVon) mit allen der Kombination (ZUSTAENDE ohne Auswahl).
        Beide zählen dieselben Zustände samt Zwillingen („<Zustand>/kanten“): ungefiltert gleich viele, gefiltert die Laufreihenfolge so lang wie
        gewaehlt. Sonst griffe die Hälfte-Regel zu großzügig, und je mischte Zwillinge ein."""
        for argumente in ([], ["--nur", "kanten"]):
            with self.subTest(argumente=argumente):
                aus = json.loads(subprocess.run([NODE, MJS, "--liste", *argumente], capture_output=True, text=True, encoding="utf-8",
                                                timeout=60, check=True).stdout)
                erste = aus["kombis"][0]
                self.assertEqual(len(aus["folge"]), erste["gewaehlt"])
                if argumente:
                    self.assertTrue(aus["folge"] and all(n.endswith("/kanten") for n in aus["folge"]))
                else:
                    self.assertEqual([k["gewaehlt"] for k in aus["kombis"]], [k["alle"] for k in aus["kombis"]])

    def test_kombi_schreibt_nur_ohne_stabilitaetsprobe(self):
        """kombi() trägt die Messung unter dauerSchluessel ein, nur ohne STABIL (dort zählen zweite Bilder mit)."""
        k = funktion("async function kombi(")
        self.assertRegex(k, r"!STABIL[^\n]*DAUERN\[dauerSchluessel\(k\)\]")
        self.assertIn("seitenVon(k, einheit)", k)                       # Seiten des Rundgangs der Einheit (ganze Kombination oder Scheibe)



@unittest.skipIf(not os.path.exists(MJS), "nur im Quellprojekt")
class TeilDauer(unittest.TestCase):
    """Die Zeile „Zeit je Schritt“ nennt Teil und Gesamtdauer des Teils: Die Ausgaben der Teile laufen durcheinander, so ist je Teil
    zu sehen, wie ausgeglichen die Verteilung war (Messung vorher/nachher ohne vollen Lauf)."""

    def test_zeile_mit_teil_und_dauer(self):
        self.assertRegex(quelle(), r"Zeit je Schritt \(Teil \$\{TEIL\}/\$\{TEILE\}, [^\n]*performance\.now\(\)")


WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def lesen(name: str) -> str:
    """Text einer Datei im Stammordner (name relativ, etwa „README.md“)."""
    with open(os.path.join(WURZEL, name), encoding="utf-8") as f:
        return f.read()


@unittest.skipIf(pruef_design is None, "nur im Quellprojekt")
class DokuPasstZuGateTeile(unittest.TestCase):
    """Runde 2: README, ENTWICKLER und der Kopf der Gegentests nennen dieselbe Teilezahl wie pruef_design.GATE_TEILE;
    messwerte.md hält fest, dass der Gewinn von 15 % nicht sauber belegt ist, samt Restrisiko."""

    def test_readme(self):
        self.assertIn(f"höchstens {pruef_design.GATE_TEILE} Teile (`GATE_TEILE`)", lesen("README.md"))

    def test_entwickler(self):
        self.assertIn(f"Höchstens `GATE_TEILE` ({pruef_design.GATE_TEILE}) Teile", lesen("ENTWICKLER.md"))

    def test_kopf_gegentests(self):
        kopf = lesen(os.path.join("tests", "test_gegen_gate.py"))[:1500]
        self.assertNotIn("höchstens 6 Teile", kopf)
        self.assertIn("höchstens GATE_TEILE_HOECHSTENS Teile (am 23.11.2026: 6, seit 14.12.2026: 8)", kopf)

    def test_messwerte_ziel_nicht_belegt(self):
        text = lesen(os.path.join("doku", "messwerte.md"))
        abschnitt = text[text.index("## Design-Lauf schneller (Z3"):]
        self.assertIn("Gewinn ≥ 15 % nicht sauber belegt; 6 → 8 Teile bringen gemessen −12 %", abschnitt)
        self.assertIn("Restrisiko", abschnitt)


if __name__ == "__main__":
    unittest.main()
