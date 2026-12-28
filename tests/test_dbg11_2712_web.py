# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Debugging Durchgang 11 (27.12.2026), Oberfläche: Funde der Handy-Läufe, je Fund ein Test."""
import json
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webtext import lesen  # noqa: E402
from test_eingabe_tolerant import MIT_NODE  # noqa: E402


def zahl_feld_ergebnisse(felder: dict) -> dict:
    """Ruft zahlFeld (darstellung.js) in Node mit einem Stand der Felder {Auswahl: value} auf -> {Auswahl: Ergebnis}."""
    zeile = next(z for z in lesen("darstellung.js").splitlines() if z.startswith("const zahlFeld ="))
    prog = f"const F = {json.dumps(felder)}; const $ = s => ({{value: F[s]}});\n{zeile}\nconsole.log(JSON.stringify(Object.fromEntries(Object.keys(F).map(k => [k, zahlFeld(k)]))));"
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@MIT_NODE
class LeereZahlfelderSindFehler(unittest.TestCase):
    """Fund 1: Ein geleertes Zahlenfeld (Urlaubstage, Gleittage …) wurde als 0 gespeichert, statt „ganze Zahl“ zu melden."""

    def test_leer_bleibt_leer_zahl_wird_zahl(self):
        """Leer und Leerzeichen bleiben Text (der Dienst nennt dann das Feld), Zahlen werden Zahlen, Komma zählt als Punkt."""
        erg = zahl_feld_ergebnisse({"#a": "", "#b": "  ", "#c": "0", "#d": "30", "#e": "7,5", "#f": "x"})
        self.assertEqual(erg["#a"], "")
        self.assertEqual(erg["#b"], "")
        self.assertEqual(erg["#c"], 0)
        self.assertEqual(erg["#d"], 30)
        self.assertEqual(erg["#e"], 7.5)
        self.assertEqual(erg["#f"], "x")

    def test_regeln_und_einrichtung_senden_keine_stille_null(self):
        """Kein Zahlenfeld der Regeln, der Einrichtung, von Kind krank und der Konten wird mit „+$(…).value“ zu 0 gemacht."""
        for datei, muster in (("seiten/einstellungen_arbeitszeit.js", r"\+\$\(\"#(r-(ut|zt|gt|ft|zs|zg|zm|kg|ka)|kk-max)\"\)\.value"),
                              ("seiten/start.js", r"\+\$\(\"#ei-(ut|grenze)\"\)\.value"), ("seiten/urlaub.js", r"\+\$\(\"#k-(jahr|tage)\"\)\.value")):
            self.assertEqual(re.findall(muster, lesen(datei)), [], datei)


def ho_regel(modus, grenze):
    """Ruft hoRegel (einstellungen_arbeitszeit.js) in Node auf, mit der Regel ho_grenze 80 -> Ergebnis als Wörterbuch."""
    kopf = lesen("seiten/einstellungen_arbeitszeit.js")
    start = kopf.index("function hoRegel(")
    funktion = kopf[start:kopf.index("\n}\n", start) + 3]
    prog = f"const KONFIG = {{ho_grenze: 80}};\n{funktion}\nconsole.log(JSON.stringify(hoRegel({json.dumps(modus)}, {json.dumps(grenze)})));"
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@MIT_NODE
class LeereHoGrenze(unittest.TestCase):
    """Fund 2: Eine geleerte HO-Grenze schaltete das Homeoffice still ab (0 % = „kein Homeoffice“), statt das Feld zu melden."""

    def test_leere_grenze_geht_leer_zum_dienst(self):
        """Im Modus „mit Grenze“ bleibt ein leeres Feld leer (der Dienst nennt „HO-Grenze“), der Modus wird nicht umgestellt."""
        self.assertEqual(ho_regel("grenze", ""), {"ho_modus": "grenze", "ho_grenze": ""})

    def test_null_und_hundert_bleiben_abkuerzungen(self):
        """0 % ist weiter „kein“, 100 % „ohne“; in anderen Modi stört ein leeres, verstecktes Feld nicht."""
        self.assertEqual(ho_regel("grenze", 0), {"ho_modus": "kein", "ho_grenze": 80})
        self.assertEqual(ho_regel("grenze", 100), {"ho_modus": "ohne", "ho_grenze": 100})
        self.assertEqual(ho_regel("kein", ""), {"ho_modus": "kein", "ho_grenze": 80})

    def test_formular_gibt_den_feldwert_unveraendert_weiter(self):
        """regelnFormWerte liest die Grenze mit zahlFeld, nicht mit „+“."""
        self.assertIn('hoRegel($("#r-hm").value, zahlFeld("#r-ho"))', lesen("seiten/einstellungen_arbeitszeit.js"))


def einst_klicks(doppelt: int) -> int:
    """Bindet einen asynchronen Speichern-Knopf mit einstBinden (seiten/einstellungen.js) und tippt ihn doppelt-mal schnell an -> Zahl der Aufrufe."""
    gl = lesen("grundlage.js")
    hilfen = "\n".join(z for z in gl.splitlines() if z.startswith(("const beschaeftigt =", "const gesperrt =")))
    sperren = gl[gl.index("function sperren("):gl.index("\n}\n", gl.index("function sperren(")) + 3]
    binden = lesen("seiten/einstellungen.js")
    binden = binden[binden.index("function einstBinden("):binden.index("\n}\n", binden.index("function einstBinden(")) + 3]
    prog = f"""const attr = {{}}; const knopf = {{getAttribute: k => attr[k] ?? null, setAttribute: (k, v) => {{ attr[k] = v; }}, removeAttribute: k => {{ delete attr[k]; }}}};
const document = {{getElementById: () => knopf}}; const window = {{}}; let aufrufe = 0;
{sperren}\n{hilfen}\n{binden}
einstBinden({{k: ["click", async () => {{ aufrufe++; await new Promise(r => setTimeout(r, 20)); }}]}}); window.nachher();
for (let i = 0; i < {doppelt}; i++) knopf.onclick({{currentTarget: knopf}});
setTimeout(() => console.log(aufrufe), 60);"""
    return int(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


@MIT_NODE
class SchnellesDoppeltesSpeichern(unittest.TestCase):
    """Fund 3: Die Speichern-Knöpfe der Einstellungen (Kind krank, Dienstverhältnis, Startwerte, Person …) schickten bei schnellem Mehrfachtippen
    jeden Tipp als eigene Anfrage; die Knöpfe mit data-klick sperren sich dagegen, die über einstBinden gebundenen nicht."""

    def test_zweiter_tipp_waehrend_der_aktion_zaehlt_nicht(self):
        """Drei Tipps hintereinander lösen die Aktion einmal aus."""
        self.assertEqual(einst_klicks(3), 1)


if __name__ == "__main__":
    unittest.main()
