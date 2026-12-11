# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Kopf, Seitenleiste und Breiten nach den Skizzen (Plan 09.12.2026, D12, D15, D21; Skizzen Handy, Main, Breit).

Handy: Titel links, rechts nur Suche, Sync und Menü in einer Zeile; Hilfe zur Seite, Hell/Dunkel und Heute stehen im Menü. Banner (Demo, neue Version,
ohne Verbindung, neuer Stand) einzeilig mit Textknopf rechts. Rechner: Seitenleiste 248 px (ab 1440 px breiter), ohne Reihe der Schnell-Symbole, Hilfe nur
einmal (Navigation), Untergruppe Daten, Einstellungen, Hilfe mit Trennlinie; Suche, Sync und Hell/Dunkel rechts neben dem Titel. Ab 1600 px Inhalt bis
1480 px. Die Varianten hängen an Token in einem Block von grundlage.css (Vorgabe: ein Designwechsel muss schnell gehen).

Gemessen wie test_gegen_leisten: Mini-Seite mit den echten Stilen und dem echten Kopf aus index.html in Chrome ohne Fenster (iframe in der Prüfbreite)."""
import functools
import html
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_pruef_design import BROWSER  # noqa: E402
from webtext import GESAMT_SKRIPT, GESAMT_STIL, WEB, block, lesen, stile  # noqa: E402

MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
MIN_TIPP = 44                       # Touch-Fläche mindestens 44 px
TOLERANZ = 1                        # px
LEISTE = 248                        # Seitenleiste bis 1439 px (Skizze Main)
LEISTE_BREIT = 272                  # ab 1440 px (Skizze Breit)
MAIN_MAX = 1480                     # Inhalt ab 1600 px (D21)
BAND_HOEHE = 48                     # einzeiliges Banner: 44 px Textknopf plus Rand
HANDY_SICHTBAR = ("suche", "sync", "menue")
HANDY_IM_MENUE = ("hilfe", "farbe", "heute")
WEB_SICHTBAR = ("suche", "sync", "farbe", "heute")   # Heute: am Rechner kein Menü, Taste T nur auf den Seiten der Zeit
WEB_WEG = ("hilfe", "menue")
LAYOUT_BLOCK_ANFANG = "Layout-Token (Plan 09.12.2026"   # Block der Layout-Token in grundlage.css, bis zur ersten Regel, die sie liest
LAYOUT_BLOCK_ENDE = "#titel-hilfe{"
README_ALT = ("„Schnellzugriff“ (die Symbole oben)", "je Seite führt ein „?“ zum passenden Abschnitt")   # Befund 11: Stand vor D12
README_NEU = "Stand Plan 09.12.2026 (D12, D15, D21)"
WEITERGABE_ALT = "Das runde „?“ oben"   # Befund Runde 4: das „?“ ist seit D12 ausgeblendet (--kopf-hilfe:none)
WEITERGABE_NEU = ("Die Hilfe zur gerade offenen Seite öffnest du am Handy im Menü mit „Hilfe zu …“, "
                  "am Rechner mit dem Eintrag „Hilfe“ in der Seitenleiste.")
DESKTOP_NEU = "Seit 09.12.2026 (D12) fehlt das „?“ oben"   # auch in mobil/README.md
WEITERGABE_KOPF_ALT = ("gibt es dafür nur das Symbol oben", "sie fällt nur mit dem Abmelden-Knopf weg")   # vor D12: Abmelden im Kopf, Suche fiel weg

MESSUNG = """
const $ = s => document.querySelector(s);
$("#titel").textContent = "Abwesenheit";   // längster Titel einer Seite der Tableiste
$("#j-anzeige").textContent = "2026";       // Jahreswahl und Reiter wie auf der Seite Abwesenheit: der volle Kopf
const reiter = $("#reiter"); reiter.hidden = false; reiter.innerHTML = '<button role="tab">Urlaub</button><button role="tab">Krank</button><button role="tab">Sondertage</button>';
document.getElementById("sync-symbol").hidden = document.getElementById("titel-hilfe").hidden = false;
const r = e => { if (!e) return null; const b = e.getBoundingClientRect(), s = getComputedStyle(e);
  return {l: b.left, t: b.top, r: b.right, b: b.bottom, w: b.width, h: b.height, sichtbar: b.width > 0 && b.height > 0 && s.visibility !== "hidden"}; };
const aus = {titel: r($("#titel")), hilfe: r($("#titel-hilfe")), suche: r($("#suche-knopf")), sync: r($("#sync-symbol")), farbe: r($("#farb-knopf")),
  heute: r($("#zu-heute")), menue: r($("#menue")), seite: r($("#seite")), kopf: r($("#huelle > header")), schnell: r($("#schnell")),
  band: r($(".demo-band")), bandKnopf: r($(".demo-band button")), trenner: getComputedStyle($('#seitennav [data-t="daten"]'), "::before").height};
parent.document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(aus).replace(/</g, "&lt;") + "</pre>");
"""


def _band() -> str:
    """Demo-Banner aus demo.js (demoBanner) mit leerem Klick-Ziel: echte Teile und Klassen des Banners."""
    vorlage = re.search(r'`(<div class="demo-band">.*?</div>)`', block(lesen("demo.js"), "function demoBanner(")).group(1)
    return vorlage.replace('${kl("demoEnde")}', 'type="button"')


def _navigation() -> str:
    """Einträge der Seitenleiste wie anlauf.js (navLink): je Bereich ein Link mit data-t."""
    return "".join(f'<a href="#/{t}" data-t="{t}">{t}</a>' for t in ("start", "zeit", "homeoffice", "abwesenheit", "auswertung", "daten", "einstellungen", "hilfe"))


def _seite(design: str) -> str:
    """Mini-Seite: echte Stile, Seitenleiste und Kopf aus index.html, darunter das Demo-Banner im Inhalt."""
    index = lesen("index.html")
    kopf = index[index.index('<aside id="seite"'):index.index("</header>") + len("</header>")]
    kopf = kopf.replace('<nav id="seitennav" aria-label="Seiten"></nav>', f'<nav id="seitennav" aria-label="Seiten">{_navigation()}</nav>')
    basis = pathlib.Path(WEB).resolve().as_uri() + "/"
    stil = "".join(f'<link rel="stylesheet" href="{n}">' for n in stile())
    return (f'<!doctype html><html lang="de" data-theme="dark"><head><meta charset="utf-8"><base href="{basis}">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{stil}</head><body data-design="{design}" data-seite="start">'
            f'{kopf}<main id="inhalt">{_band()}</main></div><script>{MESSUNG}</script></body></html>')


@functools.lru_cache(maxsize=None)
def messen(design: str, breite: int, hoehe: int = 800) -> dict:
    """Misst die Mini-Seite einmal je Design und Fenstergröße; Rückgabe: Rechtecke von Titel, Kopf-Symbolen, Leiste, Kopf und Banner."""
    with tempfile.TemporaryDirectory(prefix="pruef-kopf-", ignore_cleanup_errors=True) as ordner:
        seite = pathlib.Path(ordner, "kopf.html")
        seite.write_text(f'<!doctype html><body style="margin:0"><iframe style="border:0;width:{breite}px;height:{hoehe}px" '
                         f'srcdoc="{html.escape(_seite(design), quote=True)}"></iframe></body>', encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              f"--window-size={max(breite, 800)},{hoehe + 100}", "--dump-dom", seite.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, aus.stderr[-500:]
    return json.loads(treffer.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


def mitte_y(x: dict) -> float:
    """Senkrechte Mitte eines gemessenen Rechtecks."""
    return (x["t"] + x["b"]) / 2


@MIT_CHROME
class HandyKopfEineZeile(unittest.TestCase):
    """Handy (375, 390, 430 px): Titel und die Symbole Suche, Sync, Menü stehen in einer Zeile, Titel links, Symbole rechts."""

    BREITEN = (375, 390, 430)

    def test_titel_und_symbole_in_einer_zeile(self):
        for breite in self.BREITEN:
            with self.subTest(breite=breite):
                m = messen("handy", breite)
                for name in HANDY_SICHTBAR:
                    self.assertTrue(m[name]["sichtbar"], name)
                    self.assertAlmostEqual(mitte_y(m[name]), mitte_y(m["titel"]), delta=TOLERANZ * 3, msg=name)
                    self.assertGreaterEqual(m[name]["l"], m["titel"]["r"] - TOLERANZ, name)

    def test_hilfe_farbe_heute_nicht_im_kopf(self):
        """Hilfe zur Seite, Hell/Dunkel und Heute stehen am Handy im Menü (darstellung.js menueBlatt), nicht im Kopf."""
        m = messen("handy", 390)
        for name in HANDY_IM_MENUE:
            self.assertFalse(m[name]["sichtbar"], name)

    def test_symbole_44(self):
        m = messen("handy", 375)
        for name in HANDY_SICHTBAR:
            self.assertGreaterEqual(min(m[name]["w"], m[name]["h"]), MIN_TIPP - 0.01, name)

    def test_banner_einzeilig(self):
        """Demo-Banner bei 375 px: eine Zeile, Textknopf rechts in derselben Zeile, mindestens 44 px hoch."""
        m = messen("handy", 375)
        self.assertLessEqual(m["band"]["h"], BAND_HOEHE + 2 * TOLERANZ, m["band"])
        self.assertAlmostEqual(mitte_y(m["bandKnopf"]), mitte_y(m["band"]), delta=TOLERANZ)
        self.assertGreaterEqual(m["bandKnopf"]["h"], MIN_TIPP - 0.01)


@MIT_CHROME
class RechnerKopfUndLeiste(unittest.TestCase):
    """Rechner: Leiste 248 px (ab 1440 px 272 px), keine Reihe der Schnell-Symbole, Suche, Sync, Hell/Dunkel rechts neben dem Titel."""

    def test_leiste_248(self):
        for breite in (1280, 1366):
            with self.subTest(breite=breite):
                self.assertAlmostEqual(messen("web", breite, 900)["seite"]["w"], LEISTE, delta=0.01)

    def test_leiste_breit_ab_1440(self):
        for breite in (1440, 1920):
            with self.subTest(breite=breite):
                self.assertAlmostEqual(messen("web", breite, 900)["seite"]["w"], LEISTE_BREIT, delta=0.01)

    def test_keine_schnell_reihe_in_der_leiste(self):
        m = messen("web", 1280, 900)
        self.assertTrue(m["schnell"] is None or not m["schnell"]["sichtbar"], m["schnell"])

    def test_symbole_neben_dem_titel(self):
        """Auch am schmalen Rechner (900, 1023 px) mit Jahreswahl im Kopf: kein Symbol bricht in eine zweite Zeile."""
        for breite in (900, 1023, 1280):
            m = messen("web", breite, 900)
            for name in WEB_SICHTBAR:
                with self.subTest(breite=breite, name=name):
                    self.assertTrue(m[name]["sichtbar"])
                    self.assertGreaterEqual(m[name]["l"], m["seite"]["r"])
                    self.assertGreaterEqual(m[name]["l"], m["titel"]["r"] - TOLERANZ)
                    self.assertAlmostEqual(mitte_y(m[name]), mitte_y(m["titel"]), delta=TOLERANZ * 3)
                    self.assertGreaterEqual(min(m[name]["w"], m[name]["h"]), MIN_TIPP - 0.01)

    def test_hilfe_nur_einmal(self):
        """Hilfe steht in der Navigation; das „?“ und das Menü fehlen am Rechner."""
        m = messen("web", 1280, 900)
        for name in WEB_WEG:
            self.assertFalse(m[name]["sichtbar"], name)

    def test_untergruppe_mit_trennlinie(self):
        """Daten, Einstellungen, Hilfe sind abgesetzt: Linie über „Daten“."""
        self.assertEqual(messen("web", 1280, 900)["trenner"], "1px")

    def test_inhalt_breit_ab_1600(self):
        """Ab 1600 px wird der Kopf (wie main) bis 1480 px breit, darunter wie bisher bis 1240 px."""
        self.assertAlmostEqual(messen("web", 1920, 900)["kopf"]["w"], MAIN_MAX, delta=0.01)
        self.assertLessEqual(messen("web", 1366, 900)["kopf"]["w"], 1240 + 0.01)


class LayoutToken(unittest.TestCase):
    """Ein Block mit den Layout-Token in grundlage.css: Leistenbreite, Höchstbreite des Inhalts und Kopf-Symbole."""

    def setUp(self):
        """grundlage.css ohne Kommentare."""
        self.css = re.sub(r"/\*.*?\*/", "", lesen("grundlage.css"), flags=re.S)

    def test_token_gesetzt(self):
        for muster in (r"--leiste-breite:\s*248px", r"--leiste-breite:\s*272px", r"--main-max:\s*1480px"):
            self.assertRegex(self.css, muster)

    def test_kein_totes_token(self):
        """Jedes Token des Layout-Blocks wird irgendwo gelesen (var() in einem Stil oder Name im Skript); ein totes Token wäre ein toter Rest."""
        roh = lesen("grundlage.css")
        anfang = roh.index(LAYOUT_BLOCK_ANFANG)
        teil = re.sub(r"/\*.*?\*/", "", roh[anfang:roh.index(LAYOUT_BLOCK_ENDE, anfang)], flags=re.S)
        gelesen = lesen(GESAMT_STIL) + lesen(GESAMT_SKRIPT)
        for name in sorted(set(re.findall(r"(--[\w-]+)\s*:", teil))):
            with self.subTest(token=name):
                self.assertIn(f"var({name}", gelesen)

    def test_nutzer_der_token(self):
        self.assertRegex(self.css, r"#seite\{[^}]*width:var\(--leiste-breite\)")
        self.assertRegex(self.css, r"main\{[^}]*max-width:var\(--main-max\)")

    def test_keine_schnell_reihe_mehr(self):
        self.assertNotIn("--schnell-zahl", self.css)
        self.assertNotIn('id="schnell"', lesen("index.html"))


@unittest.skipUnless(os.path.isfile(os.path.join(HIER, "..", "WEITERGABE.md")), "Weitergabe-Kopie: README.md ist dort WEITERGABE.md")
class ReadmeKopf(unittest.TestCase):
    """README beschreibt den Kopf nach D12: kein „?“ und keine Schnell-Symbole mehr, neuer Stand mit Handy und Rechner."""

    def test_stand_d12(self):
        """Alte Sätze fehlen, der Absatz zum Stand 09.12.2026 steht da."""
        text = pathlib.Path(HIER, "..", "README.md").read_text(encoding="utf-8")
        for alt in README_ALT:
            with self.subTest(alt=alt):
                self.assertNotIn(alt, text)
        self.assertIn(README_NEU, text)

    def test_weitergabe_ohne_rundes_fragezeichen(self):
        """WEITERGABE nennt die Hilfe zur Seite über Menü und Seitenleiste, nicht mehr über das runde „?“."""
        text = pathlib.Path(HIER, "..", "WEITERGABE.md").read_text(encoding="utf-8")
        for alt in (WEITERGABE_ALT, *WEITERGABE_KOPF_ALT):
            with self.subTest(alt=alt):
                self.assertNotIn(alt, text)
        self.assertIn(WEITERGABE_NEU, text)

    def test_desktop_nennt_stand_d12(self):
        """DESKTOP.md und mobil/README.md ergänzen zum „?“ und der Folge vom 29.11. den Stand 09.12.2026."""
        for datei in ("DESKTOP.md", "mobil/README.md"):
            with self.subTest(datei=datei):
                self.assertIn(DESKTOP_NEU, pathlib.Path(HIER, "..", datei).read_text(encoding="utf-8"))


class MenueAmHandy(unittest.TestCase):
    """Das Menü am Handy führt Hilfe zur Seite, Hell/Dunkel und Heute (die Knöpfe fehlen im Kopf)."""

    def test_eintraege(self):
        menue = block(lesen("darstellung.js"), "function menueBlatt(")
        for aktion in ("farbeUmschalten", "zumHeutigenTag"):
            self.assertIn(f'knopf("{aktion}"', menue)
        self.assertIn('$("#menue-hilfe")?.addEventListener("click", () => $("#titel-hilfe").click());', menue)
        self.assertIn('seiteWeg("hilfe") || seitenName() === "hilfe" ? ""', menue)   # auf der Hilfe selbst kein „Hilfe zu Hilfe“   # Hilfe zur Seite über das „?“ des Kopfs


class HilfeZurSeiteAmRechner(unittest.TestCase):
    """Am Rechner fehlt das „?“: Der Eintrag „Hilfe“ der Seitenleiste öffnet den Abschnitt zur gezeigten Seite (Nacharbeit Runde 1)."""

    def test_nav_hilfe_oeffnet_abschnitt(self):
        """Klick auf „Hilfe“ in der Leiste ruft navHilfe, das außerhalb der Hilfe die Aktion des „?“ (hilfeZuSeite) auslöst; mit Zusatztaste bleibt
        der Link ein Link. Über den Knopf statt direkt, weil die Grundlage keinen Code der Seite Hilfe erreichen darf (Seiten-Regel)."""
        self.assertIn('$("#seitennav a[data-t=hilfe]")?.addEventListener("click", navHilfe);', lesen("anlauf.js"))
        nav_hilfe = block(lesen("bausteine/blatt.js"), "function navHilfe(")
        for teil in ('seitenName() === "hilfe"', "e.ctrlKey", "e.preventDefault()", '$("#titel-hilfe").click()'):
            self.assertIn(teil, nav_hilfe)
        self.assertIn('id="titel-hilfe" class="rund leiste" type="button" data-klick="hilfeZuSeite"', lesen("index.html"))


class RundgangOhneFragezeichen(unittest.TestCase):
    """Der Rundgang nennt das „?“ im Kopf nicht mehr (seit D12 unsichtbar), sondern Menü und Seitenleiste (Befund Runde 3)."""

    def test_kein_fragezeichen_oben(self):
        """Kein „„?“ oben“ in darstellung.js; der Rundgang nennt „Hilfe zu …“ und „Hilfe“ in der Seitenleiste."""
        text = lesen("darstellung.js")
        self.assertNotIn("„?“ oben", text)
        self.assertIn("am Handy mit „Hilfe zu …“ im Menü, am Rechner mit „Hilfe“ in der Seitenleiste", text)


class AbmeldenEinzeilig(unittest.TestCase):
    """Leiste 248 px: „Abmelden (Name)“ bleibt einzeilig, ein langer Name endet mit „…“; der volle Text steht im title (Nacharbeit Runde 1)."""

    def test_name_gekuerzt(self):
        """Beide Stellen, die den Eintrag füllen, nutzen navAbmeldenInhalt; der Stil kürzt den Text in einer Zeile."""
        self.assertRegex(lesen("grundlage.css"), r"#nav-abmelden>span\{[^}]*white-space:nowrap[^}]*text-overflow:ellipsis")
        inhalt = block(lesen("grundlage.js"), "const navAbmeldenInhalt")
        self.assertIn("<span title=", inhalt)
        self.assertIn("title", inhalt)
        for datei in ("grundlage.js", "seiten/einstellungen_geraete.js"):
            with self.subTest(datei=datei):
                self.assertIn("navAbmeldenInhalt(", lesen(datei))


if __name__ == "__main__":
    unittest.main()
