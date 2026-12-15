# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Oberfläche Runde 2.1: Dauern über `zeitText(min)` (Regel `zeitformat`, funktionen.md 0.8) und die Seite „Synchronisieren“ unter `#/sync`
mit Weiterleitung der alten Adresse `#/abgleich` (namen.md 6.3)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                # tests/webtext.py (bei „-m unittest tests.…“ nicht von selbst auf dem Pfad)
import webtext  # noqa: E402

MINUS = "−"                                                              # Vorzeichen wie hhmm (typografisches Minus)


def zeit_texte(zeitformat, werte, vorz=False):
    """Ruft `zeitText` aus dauer.js in Node für jede Minutenzahl auf; zeitformat None heißt: Regel fehlt in KONFIG."""
    darstellung = webtext.lesen("darstellung.js").splitlines()
    helfer = [z for z in darstellung if z.startswith(("const pad =", "const hhmm ="))]
    konfig = {} if zeitformat is None else {"zeitformat": zeitformat}
    prog = "\n".join([f"let KONFIG = {json.dumps(konfig)};", *helfer, webtext.lesen("bausteine/dauer.js"),
                      f"console.log(JSON.stringify({json.dumps(werte)}.map(m => zeitText(m, {json.dumps(vorz)}))));"])
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class ZeitTextWeb(unittest.TestCase):
    """`zeitText(min, vorz)` schreibt Dauern im Format der Regel `zeitformat`; Uhrzeiten bleiben hh:mm."""

    def test_hhmm(self):
        self.assertEqual(zeit_texte("hhmm", [450, 0, 1440, 6000, -90, 1]), ["07:30", "00:00", "24:00", "100:00", MINUS + "01:30", "00:01"])

    def test_ohne_regel_gilt_hhmm(self):
        self.assertEqual(zeit_texte(None, [450]), ["07:30"])

    def test_dezimal_kaufmaennisch_gerundet(self):
        self.assertEqual(zeit_texte("dezimal", [450, 465, 440, 1, 0, 1320, 1440, 3]), ["7,50", "7,75", "7,33", "0,02", "0,00", "22,00", "24,00", "0,05"])

    def test_dezimal_negativ_rundet_vom_betrag(self):
        self.assertEqual(zeit_texte("dezimal", [-450, -1, -440]), [MINUS + "7,50", MINUS + "0,02", MINUS + "7,33"])

    def test_vorzeichen_fuer_salden(self):
        self.assertEqual(zeit_texte("hhmm", [90, 0, -90], vorz=True), ["+01:30", "00:00", MINUS + "01:30"])
        self.assertEqual(zeit_texte("dezimal", [90, 0, -90], vorz=True), ["+1,50", "0,00", MINUS + "1,50"])


class DauernNurUeberZeitText(unittest.TestCase):
    """Angezeigte Dauern laufen über zeitText; hhmm bleibt nur für Eingabefelder (die Leser verstehen hh:mm)."""

    def test_keine_eigene_dauer_formatierung_mehr(self):
        js = webtext.lesen(webtext.GESAMT_SKRIPT)
        self.assertNotIn("stundenText", js)
        self.assertIn("const zeitpunktText = ", js)                              # Zeitpunkte (Datum und Uhrzeit) haben einen eigenen Namen

    def test_konflikt_zeigt_zeitpunkt(self):
        """Die Zeit eines Konflikts ist ein Zeitpunkt (ISO), keine Dauer: zeitText gäbe „NaN:NaN“."""
        js = webtext.lesen("darstellung.js")
        self.assertIn('"geändert " + esc(zeitpunktText(k[wo].zeit))', js)
        self.assertNotIn("zeitText(k[wo].zeit)", js)

    def test_anzeigen_nutzen_zeittext(self):
        tagblatt = webtext.lesen("bausteine/tagblatt.js")
        self.assertIn('zahl("Saldo", zeitText(saldo, true), `saldo ${vorz(saldo)}`)', tagblatt)   # D18: drei Zahlen über wertZeile
        self.assertIn("Arbeitszeit ${zeitText(arbeit)} Std.", tagblatt)
        self.assertIn('$("#e-ho").value = hhmm(arbeit)', tagblatt)               # Eingabefeld bleibt hh:mm
        self.assertIn("zeitText(w.saldo_woche_min, true)", webtext.lesen("bausteine/tagblatt.js"))
        self.assertIn("${zeitText(saldoKw, true)}", webtext.lesen("seiten/monat.js"))


class SyncAdresse(unittest.TestCase):
    """Seitenschlüssel `sync` unter `#/sync`; alte Adressen leiten ohne Verlaufseintrag weiter (Lesezeichen gehen weiter)."""

    @classmethod
    def setUpClass(cls):
        """Liest das gesamte Skript der Oberfläche für alle Tests der Klasse."""
        cls.js = webtext.lesen(webtext.GESAMT_SKRIPT)

    def test_seitenschluessel_sync(self):
        self.assertIn("sync: seiteSync,", self.js)
        self.assertNotIn("abgleich: seiteSync", self.js)
        self.assertIn('sync: "abgleich"', self.js)                               # Seite „sync“, der Modul-Schlüssel bleibt
        self.assertNotIn('href="#/abgleich"', self.js)
        self.assertNotIn('"#/abgleich"', self.js)

    def test_alte_adressen_leiten_weiter(self):
        tabelle = re.search(r"const ALTE_ADRESSEN = \{([^}]*)\}", self.js).group(1)
        for alt, neu in (("abgleich", "sync"), ("planung", "urlaub/planung"), ("darstellung", "einstellungen/aussehen")):
            self.assertIn(f'{alt}: "{neu}"', tabelle)
        zeigen = re.split(r"async function zeigen\([^)]*\) \{", self.js, maxsplit=1)[1]   # Z11: zeigen(nurVorschau = false)
        self.assertTrue(zeigen.lstrip().startswith("adresseUmstellen();"))
        umstellen = self.js.split("function adresseUmstellen() {", 1)[1].split("\n}", 1)[0]
        self.assertIn("history.replaceState", umstellen)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_rest_der_adresse_bleibt(self):
        prog = "\n".join(["let ziel = null; const history = {replaceState: (a, b, h) => { ziel = h; }};",
                          "const location = {hash: ''};",
                          "const hashTeile = () => (location.hash.replace(/^#\\/?/, '') || 'start').split('/');",
                          webtext.lesen("bausteine/bereiche.js"),
                          "const aus = ['#/abgleich', '#/abgleich/konflikte', '#/planung', '#/darstellung', '#/sync', '#/monat/2026/3']",
                          "  .map(h => { location.hash = h; ziel = null; adresseUmstellen(); return ziel; });",
                          "console.log(JSON.stringify(aus));"])
        aus = json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        self.assertEqual(aus, ["#/sync", "#/sync/konflikte", "#/urlaub/planung", "#/einstellungen/aussehen", None, None])


if __name__ == "__main__":
    unittest.main()
