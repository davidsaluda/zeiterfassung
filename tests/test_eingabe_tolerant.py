# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""U1 (Plan 09.12.2026): Uhrzeit und Dauer tolerant eingeben. Nur die Oberfläche schreibt Kurzformen beim Verlassen des Felds auf hh:mm um
(ein Normalisierer in bausteine/dauer.js); der Kern (zeit.parse_hhmm) bleibt streng."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import webtext  # noqa: E402
from daten.konfig import Meldung  # noqa: E402
from kern.zeit import parse_hhmm  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")


def normiert(name, werte):
    """Ruft zeitNorm bzw. dauerNorm aus bausteine/dauer.js in Node für jede Eingabe auf (pad und hhmm aus darstellung.js)."""
    darst = webtext.lesen("darstellung.js").splitlines()
    helfer = [z for z in darst if z.startswith(("const pad =", "const hhmm ="))]
    prog = "\n".join(["let KONFIG = {};", *helfer, webtext.lesen("bausteine/dauer.js"),
                      f"console.log(JSON.stringify({json.dumps(werte)}.map({name})));"])
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@MIT_NODE
class UhrzeitKurzform(unittest.TestCase):
    """Uhrzeitfelder: „830“ → 08:30, „8“ → 08:00, „8.30“/„8,30“ → 08:30, „1745“ → 17:45; Unlesbares bleibt, wie es war (der Kern lehnt es ab)."""

    def test_kurzformen(self):
        ein = ["830", "8", "8.30", "8,30", "1745", "0830", "7:45", "26", "26:00", " 9 ", ""]
        self.assertEqual(normiert("zeitNorm", ein), ["08:30", "08:00", "08:30", "08:30", "17:45", "08:30", "07:45", "26:00", "26:00", "09:00", ""])

    def test_mehrdeutiges_bleibt(self):
        ein = ["83", "960", "8.3", "8:60", "48", "12345", "abc", "8.300", "1e3"]
        self.assertEqual(normiert("zeitNorm", ein), ein)


@MIT_NODE
class DauerKurzform(unittest.TestCase):
    """Dauerfelder (Pause, Pause einer Stufe der Pausenregel): „30“ → 0:30, „1,5“/„1.5“ → 1:30, „130“ → 1:30; zwei Nachkommastellen sind mehrdeutig (8,30)."""

    def test_kurzformen(self):
        ein = ["30", "45", "90", "0", "1,5", "1.5", "7,5", "130", "0045", "1:30", "8:00", ""]
        self.assertEqual(normiert("dauerNorm", ein), ["00:30", "00:45", "01:30", "00:00", "01:30", "01:30", "07:30", "01:30", "00:45", "01:30", "08:00", ""])

    def test_mehrdeutiges_bleibt(self):
        ein = ["8,30", "0,75", "960", "1.5.2", "abc", "12345", "1:60"]
        self.assertEqual(normiert("dauerNorm", ein), ein)


@MIT_NODE
class StundenKurzform(unittest.TestCase):
    """Stundenfelder (Tagesgrenze, Pausenschwelle): wie eine Uhrzeit („10“ → 10:00, „930“ → 09:30), dazu eine Nachkommastelle als Stunden („9,5“ → 09:30);
    zwei Nachkommastellen sind mehrdeutig."""

    def test_kurzformen(self):
        ein = ["10", "9,5", "9.5", "6,0", "930", "9:30", "0", ""]
        self.assertEqual(normiert("stundenNorm", ein), ["10:00", "09:30", "09:30", "06:00", "09:30", "09:30", "00:00", ""])

    def test_mehrdeutiges_bleibt(self):
        """Zwei Nachkommastellen („7,25“: 07:15 oder 07:25?) bleiben stehen, der Kern lehnt sie ab (wie bei dauerNorm)."""
        ein = ["0,75", "83", "960", "abc", "1.5.2", "7,25", "8,50", "8.30", "8,30"]
        self.assertEqual(normiert("stundenNorm", ein), ein)


@MIT_NODE
class KurzformInDerMeldung(unittest.TestCase):
    """Lehnt der Dienst eine Zeit ab, nennt die Meldung die Kurzform passend zur Art des Felds."""

    def test_uhr_und_dauer(self):
        darst = webtext.lesen("darstellung.js").splitlines()
        helfer = [z for z in darst if z.startswith(("const pad =", "const hhmm ="))]
        prog = "\n".join(["let KONFIG = {};", *helfer, webtext.lesen("bausteine/dauer.js"),
                          'console.log(JSON.stringify([mitKurzform({dataset: {zeit: "uhr"}}, "X."), mitKurzform({dataset: {zeit: "dauer"}}, "X.")]));'])
        uhr, dauer = json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        self.assertIn("830", uhr)
        self.assertIn("1,5", dauer)
        self.assertTrue(uhr.startswith("X.") and dauer.startswith("X."))


class EinNormalisierer(unittest.TestCase):
    """Alle Zeit- und Dauerfelder tragen data-zeit und laufen über denselben Normalisierer; keine zweite Fassung."""

    DATEIEN = ("bausteine/tagblatt.js", "stempeluhr.js", "seiten/einstellungen_arbeitszeit.js")

    def test_jedes_zahlenfeld_traegt_data_zeit(self):
        for datei in self.DATEIEN:
            js = webtext.lesen(datei)
            for feld in re.findall(r"<input [^>]*inputmode=\"numeric\"[^>]*>", js):
                with self.subTest(datei=datei, feld=feld[:60]):
                    self.assertTrue(re.search(r'data-zeit="(uhr|dauer|stunden|\$\{[^}]+\})"', feld), feld[:80])

    def test_nur_eine_fassung(self):
        js = webtext.lesen(webtext.GESAMT_SKRIPT)
        self.assertEqual(js.count("function zeitNorm("), 1)
        self.assertEqual(js.count("function dauerNorm("), 1)
        self.assertNotIn("pauseNorm", js)
        self.assertIn("function zeitNorm(", webtext.lesen("bausteine/dauer.js"))

    def test_tagesgrenze_und_pausenschwelle_sind_stunden(self):
        """„10“ in der Tagesgrenze und „6“ in der Pausenschwelle meinen Stunden (10:00, 06:00), nicht Minuten; „9,5“ ist 09:30 (Gegentest
        U1Einstellungen); nur die Pause einer Stufe ist eine Dauer."""
        js = webtext.lesen("seiten/einstellungen_arbeitszeit.js")
        for feld in ('id="r-tm"', 'id="r-pa${i}"'):
            with self.subTest(feld=feld):
                self.assertIn(feld + ' data-zeit="stunden"', js)
        self.assertIn('id="r-pp${i}" data-zeit="dauer"', js)
        self.assertIn('minuten(stundenNorm($("#r-tm").value))', js)
        self.assertIn('[stundenNorm($(`#r-pa${i}`).value), dauerNorm($(`#r-pp${i}`).value)]', js)

    def test_stunden_je_tag_sind_stunden(self):
        """Nacharbeit Runde 2: „Stunden je Tag“ eines Teilzeit-Abschnitts lesen „630“ als 06:30 wie die anderen Stundenfelder, auch in der Summe
        der Wochenstunden und beim Speichern; die Übernahme der Gleitzeit (kp-ue) bleibt ohne Normalisierer (Vorzeichen)."""
        js = webtext.lesen("seiten/einstellungen_arbeitszeit.js")
        self.assertIn('id="a-t-${t}" data-zeit="stunden"', js)
        self.assertIn("dauerMinuten(stundenNorm(t))", webtext.block(js, "function wochenstundenNurAnzeige("))
        self.assertIn("[t, stundenNorm($(`#a-t-${t}`).value)]", webtext.block(js, "async function abschnittSpeichern("))
        self.assertNotIn('id="kp-ue" data-zeit', js)

    def test_ein_handler_beim_verlassen(self):
        self.assertIn('addEventListener("blur", feldNormieren, true)', webtext.lesen("anlauf.js"))


@MIT_NODE
class StundenImTagesblatt(unittest.TestCase):
    """Nacharbeit Runde 1: „Stunden HO“, „Stunden Büro“ und „Stunden ohne Uhrzeit“ sind Stunden wie die Tagesgrenze („8“ → 08:00, „7,5“ → 07:30),
    keine Dauer („8“ wäre 00:08 und würde stumm gespeichert). Nacharbeit Runde 2: auch die Dienstbefreiung („Feuerwehreinsatz 2“ ist 02:00,
    nicht 00:02); nur die Pause bleibt Dauer."""

    def test_stunden_ho_8_wird_08_00(self):
        darst = webtext.lesen("darstellung.js").splitlines()
        helfer = [z for z in darst if z.startswith(("const pad =", "const hhmm ="))]
        prog = "\n".join(["let KONFIG = {};", *helfer, webtext.lesen("bausteine/dauer.js"),
                          'console.log(JSON.stringify(["8", "7,5", "830", "2", "1,5"].map(value => feldWert({value, dataset: {zeit: "stunden"}}))));'])
        werte = json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        self.assertEqual(werte, ["08:00", "07:30", "08:30", "02:00", "01:30"])

    def test_felder_tragen_stunden(self):
        js = webtext.lesen("bausteine/tagblatt.js")
        for feld in ('id="e-ho" data-zeit="stunden"', 'id="e-dst" data-zeit="stunden"', 'id="e-befreit" data-zeit="stunden"'):
            with self.subTest(feld=feld):
                self.assertIn(feld, js)
        self.assertIn('data-zeit="${f === "kommen" || f === "gehen" ? "uhr" : f === "dauer" ? "stunden" : "dauer"}"', js)
        self.assertIn('ho: stundenNorm($("#e-ho").value), dst: stundenNorm($("#e-dst").value)', js)
        self.assertIn('befreit: ART_MIT_ZEIT.includes(art) ? stundenNorm($("#e-befreit").value)', js)


@MIT_NODE
class KurzformBeiFeldMeldung(unittest.TestCase):
    """Nacharbeit Runde 1: Die Regeln melden ein falsches Zeitformat mit Feldnamen („Pausenregel: Arbeitszeit als hh:mm“, konfig._minuten und
    REGELZEIT_FEHLER), nie mit „Ungültige Zeit“; formFehler ordnet das Feld über felder zu und hängt bei einem Zeitfeld die Kurzform an."""

    def lauf(self, aufruf):
        """Ruft kurzformBeiFormat aus bausteine/dauer.js in Node auf."""
        darst = webtext.lesen("darstellung.js").splitlines()
        helfer = [z for z in darst if z.startswith(("const pad =", "const hhmm ="))]
        prog = "\n".join(["let KONFIG = {};", *helfer, webtext.lesen("bausteine/dauer.js"), f"console.log(JSON.stringify({aufruf}));"])
        return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)

    def test_zeitfeld_mit_formatfehler(self):
        uhr, stunden, dauer = self.lauf('[["uhr", "Regelarbeitszeit: Beginn und Ende als hh:mm, Beginn vor dem Ende"], ["stunden", "Pausenregel: Arbeitszeit als hh:mm"],'
                                        ' ["dauer", "Pausenregel: Pause als hh:mm"]].map(([zeit, t]) => kurzformBeiFormat({dataset: {zeit}}, t))')
        self.assertIn("830 für 08:30", uhr)
        self.assertIn("830 für 08:30", stunden)
        self.assertIn("1,5 für 01:30", dauer)

    def test_sonst_unveraendert(self):
        r = self.lauf('[kurzformBeiFormat({dataset: {}}, "Bundesland: als hh:mm"), kurzformBeiFormat({dataset: {zeit: "uhr"}}, "Tagesgrenze: zwischen 0:01 und 24:00"),'
                      ' kurzformBeiFormat(null, "X als hh:mm")]')
        self.assertEqual(r, ["Bundesland: als hh:mm", "Tagesgrenze: zwischen 0:01 und 24:00", "X als hh:mm"])

    def test_form_fehler_nutzt_es(self):
        self.assertIn("else if (treffer) text = kurzformBeiFormat($(treffer), text);", webtext.block(webtext.lesen("darstellung.js"), "function formFehler("))


class KernBleibtStreng(unittest.TestCase):
    """parse_hhmm liest weiter nur h:mm bzw. hh:mm (Aufrufer stempel.py, routen_zeiten.py)."""

    def test_kurzformen_abgelehnt(self):
        for t in ("830", "8", "8.30", "8,30"):
            with self.subTest(t=t), self.assertRaises(Meldung):
                parse_hhmm(t)
        self.assertEqual(parse_hhmm("08:30"), 510)


if __name__ == "__main__":
    unittest.main()
