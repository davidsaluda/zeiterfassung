# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Debugging 29.11.2026, Barrierefreiheit (unabhängig vom Team geschrieben): Prüfschritt „barriere“ der Design-Prüfung.

Teil 1 prüft die Regel barriereBefunde() an Grenzen (genau 100 ms, endlose Animation, Blatt mit freier erster Stufe, keine oder zwei
Landmarken, mehrere Funde zugleich, Grundstand BARRIERE_OHNE_FUND). Teil 2 lässt die Seitenhilfe __barriere/__ohneFokus in Chrome ohne
Fenster auf gebauten Seiten laufen (versteckte h1, aria-hidden, role=heading, Blatt zu/auf, Verweise, aria-invalid, tabindex, Dialog,
Animation, Fokusring mit den echten Stilen der App). Rechenkern und Routen sind nicht berührt: keine Zählregel-Grenzfälle nötig."""
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

WURZEL = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "tests"))
from test_pruef_design import BROWSER  # noqa: E402
from webtext import WEB, stile  # noqa: E402

MJS = WURZEL / "werkzeuge" / "pruefen" / "pruef_design.mjs"
QUELLE = MJS.read_text(encoding="utf-8")
NODE = shutil.which("node")
REGEL = QUELLE[QUELLE.index("// ---- Barriere-Messung"):QUELLE.index("// ---- Ende Barriere-Messung")]
HILFE_ANFANG, HILFE_ENDE = "  // Stand für barriereBefunde()", "  // Zahl und Einheit über einen Umbruch (untrennbar"
# Selektor-Name wie in der Seitenhilfe (dort weiter oben definiert)
WER = QUELLE[QUELLE.index("  const wer = e =>"):].split("\n", 1)[0]


def regel(stand: dict | None = None, ausdruck: str | None = None):
    """Führt barriereBefunde(stand) (oder einen eigenen Ausdruck im Regel-Block) in Node aus; Rückgabe: Liste der Befund-Texte."""
    los = ausdruck or f"barriereBefunde({json.dumps(stand, ensure_ascii=False)})"
    aus = subprocess.run([NODE, "-e", f"{REGEL}\nconsole.log(JSON.stringify({los}));"], capture_output=True, text=True, encoding="utf-8",
                         timeout=60, check=True)
    return json.loads(aus.stdout)


def ohne_fund(**anders) -> dict:
    """Grundstand ohne Fund (wie BARRIERE_OHNE_FUND) mit den Abweichungen anders."""
    return {"blatt": False, "h1": 1, "main": 1, "ueberschriften": [], "tabindexPositiv": [], "verweise": [], "ungueltig": [],
            "dialog": None, "bewegung": [], "weniger": True, "ohneFokus": [], **anders}


@unittest.skipUnless(NODE, "Node fehlt")
class RegelGrenzen(unittest.TestCase):
    """barriereBefunde: Grenzen und Kombinationen, die das Team nicht einzeln prüft."""

    def test_grundstand_der_fokuspruefung_meldet_nichts(self):
        """fokusPruefen baut auf BARRIERE_OHNE_FUND: Er selbst darf keinen Befund liefern, sonst meldete jeder Zustand einen Fehlalarm."""
        self.assertEqual(regel(ausdruck="barriereBefunde(BARRIERE_OHNE_FUND)"), [])

    def test_animation_genau_100_ms_ist_erlaubt(self):
        self.assertEqual(regel(ohne_fund(bewegung=[["div.x", 100]])), [])

    def test_animation_101_ms_wird_gemeldet(self):
        b = regel(ohne_fund(bewegung=[["div.x", 101]]))
        self.assertEqual(len(b), 1)
        self.assertIn("101 ms", b[0])

    def test_endlose_animation_wird_gemeldet(self):
        """Endlos (Infinity) kommt als MAX_SAFE_INTEGER aus der Seite: muss als Fund gelten."""
        self.assertEqual(len(regel(ohne_fund(bewegung=[["div.lade", 9007199254740991]]))), 1)

    def test_animation_ohne_dauer_ist_erlaubt(self):
        self.assertEqual(regel(ohne_fund(bewegung=[["?", 0]])), [])

    def test_blatt_erste_stufe_frei_danach_kein_sprung(self):
        self.assertEqual(regel(ohne_fund(blatt=True, ueberschriften=[[3, "Planen"], [4, "Mai"]])), [])
        b = regel(ohne_fund(blatt=True, ueberschriften=[[3, "Planen"], [5, "Mai"]]))
        self.assertEqual(len(b), 1)
        self.assertIn("h3 → h5", b[0])

    def test_seite_ohne_blatt_beginnt_nicht_mit_h2(self):
        """Ohne Blatt zählt die erste Überschrift ab Stufe 0: h2 als Erstes ist ein Sprung."""
        self.assertEqual(len(regel(ohne_fund(ueberschriften=[[2, "Heute"], [1, "Übersicht"]]))), 1)

    def test_keine_ueberschrift_ohne_sprungbefund(self):
        self.assertEqual(regel(ohne_fund(ueberschriften=[])), [])

    def test_keine_und_zwei_landmarken_main(self):
        self.assertIn("0 Landmarken main", regel(ohne_fund(main=0))[0])
        self.assertIn("2 Landmarken main", regel(ohne_fund(main=2))[0])

    def test_keine_h1(self):
        self.assertIn("0 Überschriften h1", regel(ohne_fund(h1=0))[0])

    def test_vollstaendiger_dialog_meldet_nichts(self):
        self.assertEqual(regel(ohne_fund(blatt=True, dialog={"name": True, "modal": True, "fokusDrin": True})), [])

    def test_fokusbefund_auch_ohne_weniger_bewegung(self):
        self.assertEqual(len(regel(ohne_fund(weniger=False, ohneFokus=["button#a „OK“"]))), 1)

    def test_mehrere_funde_werden_alle_gemeldet(self):
        stand = ohne_fund(h1=2, main=0, tabindexPositiv=["a#x", "a#y"], verweise=[["input#a", "aria-controls", "weg"]], ungueltig=["input#b"],
                          dialog={"name": False, "modal": True, "fokusDrin": True}, ohneFokus=["button#c"], bewegung=[["div#d", 500]])
        self.assertEqual(len(regel(stand)), 9)


# ---------------------------------------------------------------- Teil 2: Seitenhilfe in Chrome

# Jede Probe: [Name, HTML des body, Skript danach (optional)]; Ergebnis je Probe: __barriere() und __ohneFokus(). Blatt ohne Übergang:
# Es blendet per @starting-style aus Deckkraft 0 ein, und unter virtueller Zeit läuft der Übergang nie zu Ende (das Werkzeug misst nach __ruhig).
PROBEN = [
    ["versteckte_h1", "<main><h1>Eins</h1><h1 style='display:none'>Weg</h1><h2>Zwei</h2></main>", ""],
    ["aria_hidden", "<main><h1>Eins</h1><div aria-hidden='true'><h4>Schmuck</h4></div><h2>Zwei</h2></main>", ""],
    ["role_heading", "<main><h1>Eins</h1><div role='heading'>Ohne Stufe</div><div role='heading' aria-level='4'>Vier</div></main>", ""],
    ["blatt_zu", "<main><h1>Eins</h1></main><div id='blatt'><div id='blatt-inh'><h3>Im Blatt</h3></div></div>", ""],
    ["blatt_auf", "<main id='inhalt' inert><h1>Seite</h1><h2>Hinten</h2></main><div id='blatt' class='auf' style='transition:none'><div id='blatt-inh' role='dialog' "
                  "aria-modal='true' aria-label='Planen'><h3>Planen</h3><button id='zu'>Schließen</button></div></div>",
     "document.getElementById('zu').focus();"],
    ["blatt_ohne_alles", "<main><h1>Seite</h1></main><div id='blatt' class='auf' style='transition:none'><div id='blatt-inh'><h3>X</h3></div></div>", ""],
    ["verweise", "<main><h1>Eins</h1><p id='da'>Text</p><input id='f' aria-describedby='da weg'><button aria-controls='nix'>A</button></main>", ""],
    ["ungueltig", "<main><h1>Eins</h1><p id='leer'> </p><p id='fehl'>Pflichtfeld</p><input id='a' aria-invalid='true' aria-describedby='leer'>"
                  "<input id='b' aria-invalid='true' aria-describedby='fehl'><input id='c' aria-invalid='false'></main>", ""],
    ["tabindex", "<main><h1>Eins</h1><div id='p' tabindex='1'>x</div><div id='n' tabindex='0'>y</div><div id='m' tabindex='-1'>z</div></main>", ""],
    ["animation", "<main><h1>Eins</h1><div id='lang'>a</div><div id='endlos'>b</div></main>",
     "document.getElementById('lang').animate([{opacity: 0}, {opacity: 1}], {duration: 5000});"
     "document.getElementById('endlos').animate([{opacity: 0}, {opacity: 1}], {duration: 1000, iterations: Infinity});"],
    ["ohne_main", "<div><h1>Eins</h1></div>", ""],
    ["fokus", "<main id='inhalt'><h1>Eins</h1><button id='gut'>Gut</button><button id='ohne' style='outline:none!important'>Ohne</button>"
              "<input id='feld'><button id='aus' disabled style='outline:none!important'>Aus</button>"
              "<div inert><button id='gesperrt' style='outline:none!important'>Gesperrt</button></div></main>", ""],
    ["fokus_auf_knopf", "<main><h1>Eins</h1><button id='hat' style='outline:none!important'>Hat</button></main>",
     "document.getElementById('hat').focus();"],
]


def _hilfe() -> str:
    """Seitenhilfe-Teil der Vorlage IN_DER_SEITE, wie in der Seite aufgelöst (Escapes der Vorlage)."""
    roh = QUELLE[QUELLE.index(HILFE_ANFANG):QUELLE.index(HILFE_ENDE)]
    skript = "const roh = " + json.dumps(WER + "\n" + roh) + r"""; process.stdout.write(eval("`" + roh.replace(/\$\{/g, "\\${") + "`"));"""
    return subprocess.run([NODE, "-e", skript], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True).stdout


_ERGEBNIS = None


def ergebnis() -> dict:
    """Führt alle PROBEN einmal in Chrome ohne Fenster aus (echte Stile der App); Rückgabe {Name: {barriere, ohneFokus}}."""
    global _ERGEBNIS
    if _ERGEBNIS is None:
        lauf = f"""{_hilfe()}
const PROBEN = {json.dumps(PROBEN, ensure_ascii=False)}, aus = {{}};
for (const [name, koerper, skript] of PROBEN) {{
  document.getAnimations().forEach(a => a.cancel()); document.activeElement?.blur();
  document.getElementById("buehne").innerHTML = koerper; if (skript) new Function(skript)();
  aus[name] = {{barriere: __barriere(), ohneFokus: __ohneFokus()}};
}}
document.getElementById("buehne").innerHTML = ""; document.getElementById("aus").textContent = JSON.stringify(aus);"""
        basis = pathlib.Path(WEB).resolve().as_uri() + "/"
        stil = "".join(f'<link rel="stylesheet" href="{n}">' for n in stile())
        seite = (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><base href="{basis}">{stil}</head><body>'
                 f'<div id="buehne"></div><pre id="aus"></pre><script>window.addEventListener("load", () => {{ {lauf} }});</script></body></html>')
        with tempfile.TemporaryDirectory(prefix="gegen-barriere-", ignore_cleanup_errors=True) as ordner:
            datei = pathlib.Path(ordner, "probe.html")
            datei.write_text(seite, encoding="utf-8")
            aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil",
                                  "--allow-file-access-from-files", "--window-size=1280,900", "--virtual-time-budget=3000", "--dump-dom", datei.as_uri()],
                                 capture_output=True, text=True, encoding="utf-8", timeout=120)
        treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
        assert treffer and treffer.group(1).strip(), aus.stderr[-800:]
        _ERGEBNIS = json.loads(html.unescape(treffer.group(1)))
    return _ERGEBNIS


@unittest.skipUnless(NODE and BROWSER, "Node oder Chrome fehlt")
class SeitenhilfeInChrome(unittest.TestCase):
    """__barriere() und __ohneFokus() auf gebauten Seiten."""

    def b(self, name: str) -> dict:
        """Liefert das Ergebnis der Barriere-Prüfung für die gebaute Seite name."""
        return ergebnis()[name]["barriere"]

    def test_versteckte_h1_zaehlt_nicht(self):
        self.assertEqual(self.b("versteckte_h1")["h1"], 1)

    def test_aria_hidden_ueberschrift_zaehlt_nicht(self):
        self.assertEqual([s for s, _ in self.b("aria_hidden")["ueberschriften"]], [1, 2])

    def test_role_heading_ohne_stufe_gilt_als_h2(self):
        self.assertEqual([s for s, _ in self.b("role_heading")["ueberschriften"]], [1, 2, 4])

    def test_geschlossenes_blatt_zaehlt_nicht(self):
        st = self.b("blatt_zu")
        self.assertFalse(st["blatt"])
        self.assertEqual([s for s, _ in st["ueberschriften"]], [1])

    def test_offenes_blatt_nur_seine_ueberschriften_und_dialog_vollstaendig(self):
        st = self.b("blatt_auf")
        self.assertTrue(st["blatt"])
        self.assertEqual(st["ueberschriften"], [[3, "Planen"]])
        self.assertEqual(st["dialog"], {"name": True, "modal": True, "fokusDrin": True})
        self.assertEqual(regel(st), [])

    def test_offenes_blatt_ohne_name_modal_fokus_drei_befunde(self):
        self.assertEqual(len(regel(self.b("blatt_ohne_alles"))), 3)

    def test_verweise_nur_fehlende_kennungen(self):
        self.assertEqual(sorted((a, i) for _, a, i in self.b("verweise")["verweise"]), [("aria-controls", "nix"), ("aria-describedby", "weg")])

    def test_aria_invalid_braucht_fehlertext(self):
        self.assertEqual(self.b("ungueltig")["ungueltig"], ["input#a"])

    def test_nur_tabindex_ueber_0(self):
        self.assertEqual(self.b("tabindex")["tabindexPositiv"], ["div#p"])

    def test_laufende_animationen_mit_dauer(self):
        dauer = dict(self.b("animation")["bewegung"])
        self.assertEqual(dauer.get("div#lang"), 5000)
        self.assertEqual(dauer.get("div#endlos"), 9007199254740991)

    def test_ohne_main_wird_gemeldet(self):
        self.assertIn("0 Landmarken main", regel(self.b("ohne_main"))[0])

    def test_fokusring_der_app_gilt_unterdrueckter_wird_gemeldet(self):
        """Mit den echten Stilen der App hat ein Knopf einen Fokusring; outline:none ohne Ersatz fehlt. Felder, gesperrte und abgeschaltete
        Elemente werden nie geprüft."""
        fehlt = " ".join(ergebnis()["fokus"]["ohneFokus"])
        self.assertIn("button#ohne", fehlt)
        for nie in ("button#gut", "input#feld", "button#aus", "button#gesperrt"):
            self.assertNotIn(nie, fehlt)

    def test_fokus_auf_bedienelement_ueberspringt_pruefung(self):
        """Hat ein Knopf schon den Fokus, prüft __ohneFokus nichts (sonst änderte das Zurückgeben das Bild)."""
        self.assertEqual(ergebnis()["fokus_auf_knopf"]["ohneFokus"], [])


if __name__ == "__main__":
    unittest.main()
