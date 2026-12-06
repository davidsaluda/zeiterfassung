# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests (Black-Box) zum Auftrag des Entwicklers vom 23.11.2026 „Leisten“: geschrieben nur aus der Spezifikation, ohne den Code des bauenden Zweigs.

(1) Das Hilfe-„?“ (#titel-hilfe) steht als rundes Symbol bei den runden Kopfknöpfen: am Handy oben in der Kopfleiste links neben der Wolke
    (#sync-symbol), am Rechner bei den runden Knöpfen oben in der Seitenleiste (#schnell). Mindestens 44 px, Name „Hilfe zu <Seite>“,
    versteckt auf der Hilfe-Seite und bei Modul Hilfe aus; der Seitentitel steht allein.
(2) Die runde Stempel-Taste (#fab) in der Mitte der Handy-Tableiste liegt ganz in der Leiste, vertikal mittig zu den Reitern, mindestens 44 px.
(3) Standardfolge der Übersicht: zutun, jahreswechsel, monat, woche, gleitzeit, jahr, urlaub, krank, freizeit; gespeicherte Anordnungen bleiben.

Lage und Maße werden in Chrome ohne Fenster gemessen (Muster wie test_design_handyplatz.messen): eine Mini-Seite mit den echten Stilen aus index.html,
dem echten Kopf und der Seitenleiste aus index.html und einer Tableiste wie in anlauf.js. Gemessen werden gezeichnete Rechtecke, nicht CSS-Texte,
damit die Prüfung gilt, egal ob der Knopf per DOM (schnellSymbole) oder per CSS an seinen Platz kommt. Diese Tests dürfen auf main rot sein."""
import functools
import html
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_pruef_design import BROWSER  # noqa: E402
from test_uebersicht_anordnen import node as anordnen  # noqa: E402
from webtext import WEB, block, lesen, stile  # noqa: E402

MIT_NODE = unittest.skipUnless(shutil.which("node"), "node fehlt")
MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
MIN_TIPP = 44                       # Touch-Fläche mindestens 44 px (CLAUDE.md, Design und Bedienung)
TOLERANZ = 1                        # px: Rundung der Teilpixel
NEUE_FOLGE = ["tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "quote_monat", "monat", "quote_jahr", "jahr", "urlaub", "krank", "freizeit"]   # Entscheidung 24.11.2026 (vorher 23.11., 08:20: zutun zuerst); Quote-Ampel seit 25.11.2026, seit Auftrag 29.11.2026 zwei Ampeln je über ihrem Ring
ALTE_FOLGE = ["monat", "jahr", "zutun", "jahreswechsel", "woche", "gleitzeit", "urlaub", "freizeit", "krank"]   # Standard bis 23.11.2026

# Tableiste wie anlauf.js: zwei Hälften mit je zwei Reitern um den Stempelknopf (FAB wird aus anlauf.js gelesen, damit Änderungen am Knopf mitgehen).
REITER = '<a href="#/{t}" data-t="{t}"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16v16H4z"/></svg><span class="nav-lang">{n}</span><span class="nav-kurz" aria-hidden="true">{k}</span></a>'
MESSUNG = """
const $ = s => document.querySelector(s);
%s
for (const id of ["titel-hilfe", "sync-symbol"]) document.getElementById(id).hidden = false;
if (typeof schnellSymbole === "function") schnellSymbole();
const r = e => { if (!e) return null; const b = e.getBoundingClientRect(), s = getComputedStyle(e);
  return {l: b.left, t: b.top, r: b.right, b: b.bottom, w: b.width, h: b.height, sichtbar: b.width > 0 && b.height > 0 && s.visibility !== "hidden",
          rund: s.borderTopLeftRadius, eltern: e.parentElement ? (e.parentElement.id || e.parentElement.className) : ""}; };
const titel = $("#titel"), zeile = titel.parentElement;
const aus = {hilfe: r($("#titel-hilfe")), sync: r($("#sync-symbol")), farbe: r($("#farb-knopf")), heute: r($("#zu-heute")), jahr: r($(".jahr")), menue: r($("#menue")),
  kopfleiste: r($(".kopfleiste")), schnell: r($("#schnell")), seite: r($("#seite")), kopf: r($("#huelle > header")), titel: r(titel),
  titelNachbarn: [...zeile.children].filter(e => e !== titel).map(r).filter(x => x.sichtbar).length,
  hilfeInTitelzeile: !!$("#titel-hilfe").closest(".titel-zeile"),
  nav: r($("#nav")), fab: r($("#fab")), reiter: [...document.querySelectorAll("#nav a")].map(r)};
parent.document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(aus).replace(/</g, "&lt;") + "</pre>");
"""


def _seite(design: str) -> str:
    """Mini-Seite: echte Stile (file-URI über base), Seitenleiste und Kopf aus index.html, Tableiste wie anlauf.js, Messskript am Ende."""
    index, anlauf = lesen("index.html"), lesen("anlauf.js")
    kopf = index[index.index('<aside id="seite"'):index.index("</header>") + len("</header>")] + "</div>"   # #huelle schließen
    fab = re.search(r"const FAB = `(.*?)`;", anlauf).group(1)
    links = [REITER.format(t=t, n=n, k=k) for t, n, k in (("start", "Übersicht", ""), ("zeit", "Zeit", ""), ("homeoffice", "Homeoffice", "HO"),
                                                          ("abwesenheit", "Abwesenheit", "Abwesend"))]
    nav = f'<nav id="nav" aria-label="Hauptbereiche"><div class="nav-haelfte">{"".join(links[:2])}</div>{fab}<div class="nav-haelfte">{"".join(links[2:])}</div></nav>'
    darstellung = lesen("darstellung.js")
    schnell = block(darstellung, "function schnellSymbole(") if "function schnellSymbole(" in darstellung else ""
    basis = pathlib.Path(WEB).resolve().as_uri() + "/"
    stil = "".join(f'<link rel="stylesheet" href="{n}">' for n in stile())
    return (f'<!doctype html><html lang="de" data-theme="dark"><head><meta charset="utf-8"><base href="{basis}">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{stil}</head><body data-design="{design}">'
            f"{kopf}{nav}<script>{MESSUNG % schnell}</script></body></html>")


@functools.lru_cache(maxsize=None)
def messen(design: str, breite: int, hoehe: int = 800) -> dict:
    """Misst die Mini-Seite einmal je Design und Fenstergröße in Chrome ohne Fenster; Rückgabe: Rechtecke der Knöpfe und Leisten."""
    with tempfile.TemporaryDirectory(prefix="pruef-leisten-", ignore_cleanup_errors=True) as ordner:
        seite = pathlib.Path(ordner, "leisten.html")
        # Chrome ohne Fenster hält das Fenster mindestens 500 px breit: Die Seite läuft darum in einem iframe genau der verlangten Größe (eigener Viewport,
        # Medienabfragen wie am Gerät); srcdoc hat den Ursprung der äußeren Seite, das Messskript schreibt in sie.
        seite.write_text(f'<!doctype html><body style="margin:0"><iframe style="border:0;width:{breite}px;height:{hoehe}px" '
                         f'srcdoc="{html.escape(_seite(design), quote=True)}"></iframe></body>', encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              f"--window-size={max(breite, 800)},{hoehe + 100}", "--dump-dom", seite.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, aus.stderr[-500:]
    return json.loads(treffer.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


def mitte(x: dict) -> tuple:
    """Mittelpunkt (x, y) eines gemessenen Rechtecks."""
    return ((x["l"] + x["r"]) / 2, (x["t"] + x["b"]) / 2)


def innen(punkt: tuple, x: dict) -> bool:
    """Ob punkt im Rechteck x liegt (Ränder eingeschlossen)."""
    return x["l"] - TOLERANZ <= punkt[0] <= x["r"] + TOLERANZ and x["t"] - TOLERANZ <= punkt[1] <= x["b"] + TOLERANZ


# ---------------------------------------------------------------- (1) Hilfe-„?“ in der Symbolleiste


@MIT_CHROME
class HilfeAmHandy(unittest.TestCase):
    """Handy (390 × 800): Das „?“ sitzt oben in der Kopfleiste bei Wolke, Hell/Dunkel, Kalender und Menü, links neben der Wolke.
    Erwartete Stelle: #titel-hilfe in .kopfleiste (index.html) oder per schnellSymbole (darstellung.js) dorthin gesetzt."""

    def setUp(self):
        """Misst die Seite am Handy bei 390 px Breite."""
        self.m = messen("handy", 390)

    def test_in_der_kopfleiste(self):
        """Mittelpunkt des „?“ liegt im Rechteck der .kopfleiste (heute: in der Titelzeile darunter)."""
        self.assertTrue(innen(mitte(self.m["hilfe"]), self.m["kopfleiste"]), (self.m["hilfe"], self.m["kopfleiste"]))

    def test_links_neben_der_wolke(self):
        """Rechte Kante „?“ ≤ linke Kante Wolke, und kein anderer Kopfknopf (Hell/Dunkel, Kalender, Menü) liegt dazwischen."""
        h, s = self.m["hilfe"], self.m["sync"]
        self.assertLessEqual(h["r"], s["l"] + TOLERANZ)
        for name in ("farbe", "heute", "menue"):
            k = self.m[name]
            self.assertFalse(h["r"] - TOLERANZ <= k["l"] and k["r"] <= s["l"] + TOLERANZ, f"{name} steht zwischen „?“ und Wolke")

    def test_auf_einer_hoehe_mit_der_wolke(self):
        """Senkrechte Mitte „?“ = senkrechte Mitte Wolke (± 1 px): gleiche Zeile der Symbolleiste."""
        self.assertAlmostEqual(mitte(self.m["hilfe"])[1], mitte(self.m["sync"])[1], delta=TOLERANZ)

    def test_mindestens_44(self):
        """Breite und Höhe ≥ 44 px."""
        self.assertGreaterEqual(min(self.m["hilfe"]["w"], self.m["hilfe"]["h"]), MIN_TIPP - 0.01)

    def test_rund(self):
        """Rundes Symbol: Eckenradius ≥ halbe Breite (50 % wird als px gemeldet) oder „50%“."""
        h = self.m["hilfe"]
        rund = h["rund"]
        self.assertTrue(rund.endswith("%") and float(rund[:-1]) >= 50 or rund.endswith("px") and float(rund[:-2]) >= h["w"] / 2 - TOLERANZ, rund)

    def test_titel_steht_allein(self):
        """In der Zeile des Seitentitels (Elternelement von h1#titel) ist außer dem Titel nichts sichtbar; das „?“ steht nicht mehr in .titel-zeile."""
        self.assertEqual(self.m["titelNachbarn"], 0)
        self.assertFalse(self.m["hilfeInTitelzeile"])


@MIT_CHROME
class HilfeGleicheGroesse(unittest.TestCase):
    """Spezifikation „gleiche Größe ≥ 44 px“: das „?“ so groß wie die runden Nachbarknöpfe. Eigene Klasse, weil unklar ist, ob die Nachbarn
    (heute Handy 36 px button.leiste, Menü 40 px button.rund) mitwachsen sollen; Erwartung hier: „?“-Größe = Wolke-Größe (± 1 px)."""

    def test_handy_wie_die_wolke(self):
        m = messen("handy", 390)
        self.assertAlmostEqual(m["hilfe"]["w"], m["sync"]["w"], delta=TOLERANZ)
        self.assertAlmostEqual(m["hilfe"]["h"], m["sync"]["h"], delta=TOLERANZ)

    def test_rechner_wie_hell_dunkel(self):
        m = messen("web", 1280, 900)
        self.assertAlmostEqual(m["hilfe"]["w"], m["farbe"]["w"], delta=TOLERANZ)
        self.assertAlmostEqual(m["hilfe"]["h"], m["farbe"]["h"], delta=TOLERANZ)


@MIT_CHROME
class HilfeAmRechner(unittest.TestCase):
    """Rechner (1280 × 900): Das „?“ steht bei den runden Knöpfen oben in der Seitenleiste (#schnell unter dem Logo), nicht im Kopf über dem Inhalt.
    Erwartete Stelle: #titel-hilfe in #schnell (per schnellSymbole oder index.html)."""

    def setUp(self):
        """Misst die Seite im Web bei 1280 × 900."""
        self.m = messen("web", 1280, 900)

    def test_in_der_seitenleiste_oben(self):
        """Mittelpunkt „?“ liegt in #schnell (und damit in #seite), nicht im Kopf rechts der Seitenleiste."""
        punkt = mitte(self.m["hilfe"])
        self.assertTrue(innen(punkt, self.m["schnell"]), (self.m["hilfe"], self.m["schnell"]))
        self.assertFalse(innen(punkt, self.m["kopf"]) and not innen(punkt, self.m["seite"]))

    def test_auf_einer_hoehe_mit_hell_dunkel(self):
        """Gleiche Reihe wie der Hell/Dunkel-Knopf: senkrechte Mitten ± 1 px."""
        self.assertAlmostEqual(mitte(self.m["hilfe"])[1], mitte(self.m["farbe"])[1], delta=TOLERANZ)

    def test_mindestens_44(self):
        self.assertGreaterEqual(min(self.m["hilfe"]["w"], self.m["hilfe"]["h"]), MIN_TIPP - 0.01)

    def test_titel_steht_allein(self):
        self.assertEqual(self.m["titelNachbarn"], 0)
        self.assertFalse(self.m["hilfeInTitelzeile"])


def hilfe_knopf(seite: str, module_aus=()) -> dict:
    """Führt hilfeKnopfSetzen(seite) (bausteine/blatt.js) in Node mit einem Platzhalter-Knopf aus; fensterTitel liefert den Namen aus einer kleinen Tabelle
    (Woche, Urlaub, Hilfe). Rückgabe: {"hidden": …, "label": …, "platz": …} des Knopfs (platz: Klasse leer-platz gesetzt)."""
    prog = "\n".join([
        "const KNOPF = {hidden: false, a: {}, k: new Set(), setAttribute(k, v) { this.a[k] = v; }};",
        "KNOPF.classList = {toggle: (n, an) => an ? KNOPF.k.add(n) : KNOPF.k.delete(n)};",
        "const $ = s => s === '#titel-hilfe' ? KNOPF : null;",
        f"const AUS = {json.dumps(list(module_aus))}; const seiteWeg = s => AUS.includes(s); const modulAn = n => !AUS.includes(n);",
        "const fensterTitel = s => ({woche: 'Woche', urlaub: 'Urlaub', hilfe: 'Hilfe'})[s];",
        block(lesen("bausteine/blatt.js"), "function hilfeKnopfSetzen("),
        f"hilfeKnopfSetzen({json.dumps(seite)}); console.log(JSON.stringify({{hidden: KNOPF.hidden, label: KNOPF.a['aria-label'], platz: KNOPF.k.has('leer-platz')}}));"])
    lauf = subprocess.run(["node", "-e", prog], capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr)
    return json.loads(lauf.stdout)


@MIT_NODE
class HilfeName(unittest.TestCase):
    """Screenreader-Name „Hilfe zu <Seite>“, auf der Hilfe-Seite unsichtbar mit freiem Platz (leer-platz), bei Modul Hilfe aus versteckt (bausteine/blatt.js hilfeKnopfSetzen).
    Auf main schon grün; Wächter, dass der Umzug in die Symbolleiste das nicht verliert."""

    def test_name_mit_seite(self):
        """woche → „Hilfe zu Woche“, urlaub → „Hilfe zu Urlaub“, sichtbar."""
        self.assertEqual(hilfe_knopf("woche"), {"hidden": False, "label": "Hilfe zu Woche", "platz": False})
        self.assertEqual(hilfe_knopf("urlaub"), {"hidden": False, "label": "Hilfe zu Urlaub", "platz": False})

    def test_auf_der_hilfe_versteckt(self):
        """Auf der Hilfe selbst: nicht hidden, aber leer-platz (unsichtbar, die übrigen Symbole rücken nicht nach)."""
        k = hilfe_knopf("hilfe")
        self.assertEqual((k["hidden"], k["platz"]), (False, True))

    def test_modul_hilfe_aus_versteckt(self):
        self.assertTrue(hilfe_knopf("woche", module_aus=["hilfe"])["hidden"])

    def test_knopf_hat_kein_sichtbares_wort(self):
        """Rundes Symbol ohne Wort daneben: Der Knopf in index.html trägt nur „?“ (der Name steht im aria-label)."""
        knopf = re.search(r'<button[^>]*id="titel-hilfe"[^>]*>(.*?)</button>', lesen("index.html"), re.S)
        self.assertIsNotNone(knopf)
        self.assertEqual(re.sub(r"<[^>]+>", "", knopf.group(1)).strip(), "?")


# ---------------------------------------------------------------- (2) Stempel-Taste in der Tableiste


@MIT_CHROME
class StempelTasteInDerLeiste(unittest.TestCase):
    """Handy bei 375, 390 und 430 px: #fab liegt ganz in #nav (Oberkante Taste ≥ Oberkante Leiste, Unterkante ≤ Unterkante Leiste),
    senkrecht mittig zu den Reitern (± 1 px), mindestens 44 px. Heute ragt er mit margin-top:-22px rund 22 px über die Leiste.
    Erwartete Stelle: #nav .fab in grundlage.css."""

    BREITEN = (375, 390, 430)

    def test_oberkante_in_der_leiste(self):
        for breite in self.BREITEN:
            with self.subTest(breite=breite):
                m = messen("handy", breite)
                self.assertGreaterEqual(m["fab"]["t"], m["nav"]["t"] - 0.01, (m["fab"], m["nav"]))

    def test_unterkante_in_der_leiste(self):
        for breite in self.BREITEN:
            with self.subTest(breite=breite):
                m = messen("handy", breite)
                self.assertLessEqual(m["fab"]["b"], m["nav"]["b"] + 0.01)

    def test_mittig_zu_den_reitern(self):
        """Mitte der Taste = Mittel der senkrechten Mitten aller vier Reiter (± 1 px)."""
        for breite in self.BREITEN:
            with self.subTest(breite=breite):
                m = messen("handy", breite)
                reiter = sum(mitte(a)[1] for a in m["reiter"]) / len(m["reiter"])
                self.assertAlmostEqual(mitte(m["fab"])[1], reiter, delta=TOLERANZ)

    def test_mindestens_44(self):
        for breite in self.BREITEN:
            with self.subTest(breite=breite):
                fab = messen("handy", breite)["fab"]
                self.assertGreaterEqual(min(fab["w"], fab["h"]), MIN_TIPP - 0.01)


class StempelTasteOhneBrowser(unittest.TestCase):
    """Ohne Chrome: keine Regel für #nav .fab schiebt die Taste mit negativem Außenabstand nach oben (heute margin:-22px 6px 0)."""

    def test_kein_negativer_rand_oben(self):
        css = re.sub(r"/\*.*?\*/", "", lesen("style.css"), flags=re.S)
        regeln = re.findall(r"#nav \.fab\s*\{([^}]*)\}", css)
        self.assertTrue(regeln)
        for regel in regeln:
            self.assertNotRegex(regel, r"margin(-top)?\s*:\s*-", regel)


# ---------------------------------------------------------------- (3) Standardfolge der Übersicht


class UebersichtStandardTabelle(unittest.TestCase):
    """UEBERSICHT_KACHELN (bausteine/bereiche.js) nennt die Karten in der neuen Standardfolge."""

    def test_folge(self):
        tabelle = block(lesen("bausteine/bereiche.js"), "const UEBERSICHT_KACHELN = [")
        self.assertEqual(re.findall(r'\bid:\s*"(\w+)"', tabelle), NEUE_FOLGE)


@MIT_NODE
class UebersichtStandardRechnen(unittest.TestCase):
    """uebersichtLesen/uebersichtListe (bereiche.js) mit erfundenem Speicher (Helfer aus test_uebersicht_anordnen)."""

    def test_nichts_gespeichert(self):
        self.assertEqual(anordnen("uebersichtLesen()")["r"], {"folge": NEUE_FOLGE, "aus": []})

    def test_standard_knopf_leer_gespeichert(self):
        """„Standard“ speichert "" (einstellungen_aussehen.js): das liest sich als die neue Folge."""
        self.assertEqual(anordnen("uebersichtLesen()", "")["r"]["folge"], NEUE_FOLGE)

    def test_liste_im_standard(self):
        """Alle Module an, Modus „grenze“ (zwei Orte): die Liste der Einstellungen zeigt alle neun in der neuen Folge."""
        self.assertEqual(anordnen("uebersichtListe().map(k => k.id)")["r"], NEUE_FOLGE)

    def test_gespeicherte_alte_folge_bleibt(self):
        """Wer die alte Folge vollständig gespeichert hat, behält sie; nur die neue Kachel „Heute“ kommt vor „Diese Woche“ (24.11.2026), die Quote-Ampeln
        vor ihren Ring (Auftrag 29.11.2026)."""
        gespeichert = json.dumps({"folge": ALTE_FOLGE, "aus": ["woche"]})
        vor = {"woche": "tag", "monat": "quote_monat", "jahr": "quote_jahr"}
        mit_heute = [k for w in ALTE_FOLGE for k in ([vor[w], w] if w in vor else [w])]
        self.assertEqual(anordnen("uebersichtLesen()", gespeichert)["r"], {"folge": mit_heute, "aus": ["woche"]})

    def test_teilweise_gespeichert(self):
        """Gespeichert ["krank", "monat"]: diese zuerst, dann die übrigen in der NEUEN Standardfolge ohne krank und monat:
        tag, woche, gleitzeit, zutun, jahreswechsel, quote_jahr, jahr, urlaub, freizeit (Folge vom 24.11.2026, Quote-Ampeln seit Auftrag 29.11.2026;
        die Ampel des Monats rückt vor den gemerkten Monat)."""
        r = anordnen("uebersichtLesen().folge", json.dumps({"folge": ["krank", "monat"], "aus": []}))["r"]
        self.assertEqual(r, ["krank", "quote_monat", "monat", "tag", "woche", "gleitzeit", "zutun", "jahreswechsel", "quote_jahr", "jahr", "urlaub", "freizeit"])

    def test_schieben_im_neuen_standard(self):
        """„tag“ ist jetzt oben: nach oben geht nichts (Rand), nach unten tauscht es mit „woche“."""
        self.assertEqual(anordnen("uebersichtSchieben('tag', -1)")["werte"], {})
        werte = anordnen("uebersichtSchieben('tag', 1)")["werte"]
        self.assertEqual(json.loads(werte["ho_uebersicht"])["folge"][:3], ["woche", "tag", "gleitzeit"])   # Folge vom 24.11.2026


if __name__ == "__main__":
    unittest.main()
