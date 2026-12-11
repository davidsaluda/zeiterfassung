# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Design-Abschluss 30.11.2026: Die Design-Prüfung erkennt abgeschnittene Eingabefelder (Datum der Suche bei Schrift 200 %: „01.01.:“),
und focus() rollt ein Feld nie unter die festen Leisten (WCAG 2.4.11)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_pruef_design import BROWSER  # noqa: E402
from webtext import lesen  # noqa: E402

MESSUNG = os.path.join(HIER, "..", "doku", "design_pruefung.js")
# Seite mit drei Feldern bei 32 px Schrift: zwei Datumsfelder nebeneinander (zu schmal), ein breites Datum, ein leeres Feld mit zu langem Platzhalter
# und ein Freitext mit langem Wert (rollt im Feld, gewollt)
SEITE = """<!doctype html><html lang="de"><body style="font:32px sans-serif;margin:0;width:375px"><div id="inhalt">
<div style="display:flex;gap:8px;width:300px"><input type="date" id="von" value="2026-01-01" style="flex:1;min-width:0;font:inherit">
<input type="date" id="bis" value="2026-12-31" style="flex:1;min-width:0;font:inherit"></div>
<input type="date" id="breit" value="2026-01-01" style="width:340px;font-size:16px">
<input type="text" id="platz" placeholder="hh:mm bis hh:mm" style="width:120px;font:inherit">
<input type="text" id="frei" value="ein sehr langer eigener Text in der Anmerkung" style="width:120px;font:inherit"></div>
<pre id="aus"></pre><script src="design_pruefung.js"></script>
<script>document.getElementById("aus").textContent = JSON.stringify(designMessen().abgeschnitten || []);</script></body></html>"""


def funde(seite: str = SEITE) -> list:
    """Öffnet seite in Chrome (ohne Fenster) mit design_pruefung.js und gibt die Funde aus, die seite in <pre id="aus"> schreibt (meist „abgeschnitten“)."""
    # Chrome gibt das Profil unter Last verzögert frei (WinError 145 „Verzeichnis nicht leer“, DawnGraphiteCache, 01.12.2026): Aufräumfehler
    # zählen nicht, das Ergebnis steht schon in aus
    with tempfile.TemporaryDirectory(prefix="pruef-abschluss-", ignore_cleanup_errors=True) as ordner:
        shutil.copy(MESSUNG, ordner)
        datei = os.path.join(ordner, "t.html")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(seite)
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--allow-file-access-from-files", "--virtual-time-budget=3000",
                              f"--user-data-dir={os.path.join(ordner, 'profil')}", "--dump-dom", "file:///" + datei.replace(os.sep, "/")],
                             capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus, re.S)
    return json.loads(treffer.group(1).replace("&quot;", '"')) if treffer else ["keine Ausgabe"]


@unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
class EingabefeldZuSchmal(unittest.TestCase):
    """Die Messung meldet Datum, Zeit und Zahl, die nicht ganz ins Feld passen, und leere Felder mit abgeschnittenem Platzhalter."""

    @classmethod
    def setUpClass(cls):
        """Misst die Eingabefelder einmal für alle Tests."""
        cls.funde = funde()

    def test_schmale_datumsfelder(self):
        for feld in ("input#von", "input#bis"):
            self.assertTrue(any(f.startswith(f"Eingabefeld zu schmal: {feld} ") for f in self.funde), self.funde)

    def test_platzhalter_eines_leeren_felds(self):
        self.assertTrue(any("input#platz" in f for f in self.funde), self.funde)

    def test_breites_feld_und_freitext_ohne_fund(self):
        self.assertFalse([f for f in self.funde if "input#breit" in f or "input#frei" in f])


class FokusNichtUnterLeisten(unittest.TestCase):
    """WCAG 2.4.11: Ein fokussiertes Feld rollt mit Abstand zu den festen Leisten ins Bild, auch im Blatt (eigener Rollbereich)."""

    def test_feld_der_seite_rollt_mit_abstand(self):
        """focus() rollt nur, wenn das Feld außerhalb des Fensters liegt, und übersieht die festen Leisten; scrollIntoView mit „nearest“
        beachtet scroll-padding (Leisten am Handy). Felder im Blatt holt dessen eigener Handler."""
        quelle = lesen("anlauf.js")
        self.assertIn('document.addEventListener("focusin", feldFreiHolen)', quelle)
        self.assertRegex(quelle, r'function feldFreiHolen\(e\) \{[^}]*scrollIntoView\(\{block: "nearest"')

    def test_felder_mit_rollrand(self):
        self.assertRegex(lesen("grundlage.css"), r":is\(input,select,textarea\)\{scroll-margin-block:")

class SehrHoheSeite(unittest.TestCase):
    """Design-Abschluss 30.11.2026: hilfe/aufgeklappt bei Schrift 200 % brach mit „Page is too large“ ab. Seit 09.12.2026 nimmt ganzeSeite Seiten
    über BILD_HOEHE_MAX in Kacheln auf (tests/test_werkzeug_ganzseite_0812.py); ein stilles Kappen auf den oberen Teil gibt es nicht mehr."""

    def test_aufnehmen_kappt_nicht(self):
        quelle = lesen_mjs()
        self.assertRegex(quelle, r"const BILD_HOEHE_MAX = \d+;")
        aufnehmen = quelle.split("async function aufnehmen(", 1)[1].split(chr(10) + "async function ", 1)[0]
        self.assertNotIn("zuGross", aufnehmen)
        self.assertNotIn("SEITE_ZU_GROSS", quelle)


def lesen_mjs() -> str:
    """Quelltext von werkzeuge/pruefen/pruef_design.mjs."""
    with open(os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs"), encoding="utf-8") as f:
        return f.read()


class ReihenUndZaehlerGanz(unittest.TestCase):
    """Design-Abschluss 30.11.2026, Runde 3: Felder in Reihen und Zählern werden nicht abgeschnitten (360 px, Schrift 130/200 %),
    bei normaler Schrift bleiben Reihen und der Datumsknopf wie bisher nebeneinander."""

    def test_reihen_gehen_per_container_abfrage_auf_eine_spalte(self):
        css = lesen_web("grundlage.css")
        self.assertIn(":has(> .reihe){container-type:inline-size}", css)
        for art in ("input[type=date]", "> div:nth-child(3)", ".stepper"):
            self.assertRegex(css, r"@container \(width < [^)]+\)\)\{\.reihe:has\(" + re.escape(art))

    def test_zaehler_nie_schmaler_als_die_zahl(self):
        css = lesen_web("grundlage.css")
        self.assertIn(".stepper input{width:64px!important;", css)   # ohne field-sizing feste Breite wie bisher
        self.assertIn("@supports (field-sizing:content){" + chr(10) + "  .stepper input{width:auto!important;field-sizing:content;flex:1 0 auto;min-width:64px}", css)

    def test_datum_im_knopf_bricht_nur_bei_grosser_schrift_um(self):
        css = lesen_web("seiten/einstellungen.css")
        self.assertIn(".modus:has(input[type=date]){container-type:inline-size}", css)
        self.assertIn("@container (width < calc(13em + 60px)){.modus label:has(input[type=date]){flex-wrap:wrap}}", css)
        self.assertNotIn(".modus label:has(input[type=date]){flex-wrap:wrap}   ", css)


def lesen_web(name: str) -> str:
    """Quelltext einer Datei unter app/web."""
    with open(os.path.join(HIER, "..", "app", "web", *name.split("/")), encoding="utf-8") as f:
        return f.read()


DESIGN = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs")
# Auswahlfeld wie die Kappung am Handy bei Schrift 200 %: kartenbreit 307 px, Innenabstand 12 px, 32 px in der Schrift der App
KAPPUNG_SEITE = """<!doctype html><html lang="de"><body style="margin:0;width:375px;font:32px/1.4 -apple-system,'SF Pro Text','Segoe UI Variable Text','Segoe UI',system-ui,Arial,sans-serif">
<div id="inhalt"><select id="r-kp" style="font:inherit;width:307px;padding:0 12px;box-sizing:border-box">{optionen}</select></div>
<pre id="aus"></pre><script src="design_pruefung.js"></script>
<script>document.getElementById("aus").textContent = JSON.stringify(designMessen().abgeschnitten || []);</script></body></html>"""


def erlaubt_text() -> str:
    """Quelltext von pruef_design.mjs ab der Liste der Auswahlfeld-Ausnahmen bis zum Ende von ERLAUBT_ALLE."""
    with open(DESIGN, encoding="utf-8") as f:
        text = f.read()
    return text[text.index("const AUSWAHL_ZU_BREIT"):text.index("];", text.index("const ERLAUBT_ALLE = ["))]


@unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
class KappungBeiGrosserSchrift(unittest.TestCase):
    """Letzte Reste 30.11.2026: „Nach Dienstverhältnis“ war bei Schrift 200 % im kartenbreiten Feld r-kp abgeschnitten (307 px Text, 259 px Platz)."""

    def test_jeder_name_passt_ins_kartenbreite_feld(self):
        js = lesen_web("seiten/einstellungen_arbeitszeit.js")
        namen = re.findall(r'"([^"]+)"', re.search(r"const KAPPUNG_MODI = (\{[^}]*\})", js)[1])
        self.assertEqual(funde(KAPPUNG_SEITE.replace("{optionen}", "".join(f"<option>{n}</option>" for n in namen))), [])

    def test_hinweis_nennt_den_namen_wie_die_auswahl(self):
        js = lesen_web("seiten/einstellungen_arbeitszeit.js")
        name = re.search(r'const KAPPUNG_MODI = \{dienst: "([^"]+)"', js)[1]
        self.assertIn(f"„{name}“ heißt:", js)

    def test_keine_ausnahme_mehr_fuer_die_kappung(self):
        self.assertNotIn('"r-kp"', erlaubt_text())


class AuswahlAusnahmenJeFeld(unittest.TestCase):
    """Jede verbleibende Auswahlfeld-Ausnahme hat ihren eigenen Eintrag mit Messwert: kartenbreit und der Name breiter als der Platz."""

    def test_ein_eintrag_je_feld_mit_messwert(self):
        eintraege = re.findall(r'\["([a-z-]+)", "([^"]+)", (\d+), (\d+)\]', erlaubt_text())
        self.assertGreaterEqual(len(eintraege), 10)
        for feld, name, platz, breite in eintraege:
            with self.subTest(feld=feld):
                self.assertGreater(int(breite), int(platz) + 1, f"{name} passt ins Feld, dann keine Ausnahme")
        self.assertNotIn("select#(", erlaubt_text())


class SchriftOhneUebergang(unittest.TestCase):
    """Letzte Reste 30.11.2026: „sprung“ bei Schrift 200 % mit Bildern war ein Messfehler. Die reduzierte Bewegung (grundlage.css) gibt jedem Element
    Übergänge von 0,01 ms für alle Eigenschaften; bis zum nächsten Frame galt nach __schrift noch die alte Schriftgröße (gemessen: 16 statt 32 px),
    __lage las so die Lage vor der Vergrößerung."""

    def test_schrift_setzt_die_groesse_ohne_uebergang(self):
        with open(DESIGN, encoding="utf-8") as f:
            zeile = next(z for z in f if "window.__schrift = f =>" in z)
        self.assertIn('transitionProperty = "none"', zeile)

    def test_lage_erst_nach_den_eigenen_schritten_der_pruefung(self):
        """Gemessen 30.11.2026: __schriftRuhig und das neue Fokussieren rollen die Seite (scrollY 5477 -> 6146); __lage misst zum Fenster,
        die Lage davor meldete „sprung“, obwohl die Seite danach ruhig blieb."""
        with open(DESIGN, encoding="utf-8") as f:
            messen = f.read().split("async function messen(", 1)[1].split(chr(10) + "async function ", 1)[0]
        self.assertLess(messen.index("a.blur(); a.focus();"), messen.index("__lage()"))


# Blatt mit festem Kopf (wie #blatt .blatt-kopf in grundlage.css): Chrome klebt ein sticky-Element am Innenrand der Bildlaufzone, ein Kopf mit top:0
# und negativem Rand rutschte darum um das Polster über die erste Zeile (Sichtung 10.12.2026: „Es wird nichts gebucht.“ halb verdeckt)
BLATT_SEITE = """<!doctype html><html lang="de"><body style="font:16px sans-serif;margin:0"><div id="blatt" class="auf" style="position:fixed;inset:0;display:flex;align-items:center">
<div id="blatt-inh" class="inh" style="padding:18px;overflow:auto;max-height:90vh;width:300px;background:#fff">
<div class="blatt-kopf" style="position:sticky;top:{oben};margin:-18px -18px 0;padding:18px;background:#eee"><h3 style="margin:0">Titel</h3></div>
<p id="erste">Erste Zeile</p><div class="knoepfe blatt-fuss"><button>OK</button></div></div></div>
<pre id="aus"></pre><script src="design_pruefung.js"></script>
<script>document.getElementById("aus").textContent = JSON.stringify(designMessen().verdeckt || []);</script></body></html>"""


@unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
class BlattKopfVerdecktNichts(unittest.TestCase):
    """Die Messung meldet, wenn der feste Kopf eines Blatts die erste Inhaltszeile verdeckt."""

    def test_kopf_mit_top_null_verdeckt_die_erste_zeile(self):
        self.assertTrue(any(f.startswith("Blattkopf verdeckt die erste Zeile") for f in funde(BLATT_SEITE.replace("{oben}", "0"))))

    def test_kopf_am_rand_der_bildlaufzone_ohne_fund(self):
        self.assertEqual(funde(BLATT_SEITE.replace("{oben}", "-18px")), [])

    def test_ueberdeckung_ohne_sticky(self):
        """Die Messung hängt nicht an der Klebekante des Browsers: ein Kopf, der per Rand 10 px in die erste Zeile ragt, ist ein Fund."""
        seite = BLATT_SEITE.replace("position:sticky;top:{oben};margin:-18px -18px 0", "position:relative;z-index:1;margin:-18px -18px -10px").replace('<p id="erste">', '<p id="erste" style="margin:0">')
        self.assertTrue(any(f.startswith("Blattkopf verdeckt die erste Zeile") for f in funde(seite)))

    def test_grundlage_klebt_kopf_und_fuss_am_rand_der_bildlaufzone(self):
        """Kopf und Fuß des Blatts kleben um das Polster versetzt, sonst stehen sie im Ruhezustand über dem Inhalt."""
        css = lesen_web("grundlage.css")
        self.assertIn("#blatt .blatt-kopf{position:sticky;top:calc(-1 * var(--blatt-oben))", css)
        self.assertIn("#blatt .blatt-fuss{position:sticky;bottom:calc(-1 * var(--blatt-unten))", css)


if __name__ == "__main__":
    unittest.main()
