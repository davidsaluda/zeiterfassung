# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Platz am Handy und spätere Tage (Entscheidungen vom 22.11.2026 zu bfc-20, bfc-22 und der Zeile späterer Tage).

Eigene Datei, weil andere Teams parallel an den übrigen test_design*.py anfügen."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from test_ui_zeit import STUBS, TAGBLATT, node, tag  # noqa: E402
from test_pruef_design import BROWSER  # noqa: E402

SOLL_TEXT = re.compile(r'<span class="leer-tag soll-spaeter">Soll ([0-9:,]+)</span>')


def zeile(t: dict) -> str:
    """HTML der Tageszeile (Woche und Tag) für den Tag t."""
    return node(TAGBLATT, "tagZeileHtml(" + json.dumps(t) + ", '', saldoKlasse)", vorher=STUBS)


def soll_text(html: str) -> str:
    """„08:00“ aus der blassen Soll-Angabe, leer ohne sie."""
    m = SOLL_TEXT.search(html)
    return m.group(1) if m else ""


@unittest.skipUnless(shutil.which("node"), "node fehlt")
class SpaetereTageZeigenSoll(unittest.TestCase):
    """Spätere Tage zeigen blass „Soll 08:00“ statt nur „19 DO“; ohne Saldo, nur Anzeige (der Rechenkern bleibt)."""

    def test_spaeterer_arbeitstag(self):
        html = zeile(tag("2026-11-19", zukunft=True, soll_min=480))
        self.assertEqual(soll_text(html), "08:00")
        self.assertNotIn("saldo", html)

    def test_heute_und_frueher_ohne(self):
        """Bis heute bleibt „noch nichts eingetragen“ (dort fehlt wirklich etwas)."""
        html = zeile(tag("2026-11-19", zukunft=False, soll_min=480))
        self.assertEqual(soll_text(html), "")
        self.assertIn("noch nichts eingetragen", html)

    def test_mit_eintrag_ohne(self):
        """Geplanter Urlaub zeigt seine Art, kein Soll daneben."""
        self.assertEqual(soll_text(zeile(tag("2026-11-19", zukunft=True, soll_min=0, art="urlaub"))), "")

    def test_woche_mit_jahreswechsel_feiertag_wochenende_und_teilzeit_null(self):
        """KW 53/2037 (28.12.2037 bis 3.1.2038) aus bericht.woche: Mo Soll der Regeln, Di Elternzeit mit 0 Stunden, Mi 4 Stunden im Teilzeit-Abschnitt,
        Neujahr (Fr) und das Wochenende ohne Soll."""
        from daten.db import Db
        from kern import bericht
        from kern.regeln import Abschnitt
        with tempfile.TemporaryDirectory() as ordner:
            db = Db(os.path.join(ordner, "t.db"))
            db.abschnitt_speichern(Abschnitt(date(2037, 12, 29), date(2037, 12, 29), 0, "elternzeit", ""))
            db.abschnitt_speichern(Abschnitt(date(2037, 12, 30), date(2038, 12, 31), 20, "teilzeit", "Mi,Do,Fr", tagesminuten="Mi:240,Do:480,Fr:480"))
            tage = bericht.woche(db, 2037, 53)["tage"]
        texte = {t["datum"]: soll_text(zeile(t)) for t in tage}
        self.assertEqual(texte["2037-12-28"], "08:00")
        self.assertEqual(texte["2037-12-29"], "")
        self.assertEqual(texte["2037-12-30"], "04:00")
        for frei in ("2038-01-01", "2038-01-02", "2038-01-03"):
            self.assertEqual(texte[frei], "", frei)


# Mini-Seite 390 × 800 mit fester Leiste unten (60 px): Inhalt 760 px hoch, sein letzter Knopf endet unten am Inhalt. Ohne Fußzeile rollt die Seite nicht
# und der Knopf liegt unter der Leiste; mit Fußzeile (Innenabstand 80 px) rollt sie so weit, dass Knopf und Urheberhinweis darüber stehen.
UNTEN_SEITE = """<!doctype html><meta charset="utf-8"><style>body{margin:0;font:12px sans-serif}
#nav{position:fixed;left:0;right:0;bottom:0;height:60px;background:#eee}</style><body data-design="handy"><nav id="nav"><a href="#">Start</a></nav>
<div id="inhalt" style="height:760px;position:relative"><button id="letzter-knopf" style="position:absolute;bottom:0;min-height:44px">Bearbeiten</button></div>
{FUSS}<script>{MESSUNG}
document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(designMessen()).replace(/</g, "&lt;") + "</pre>");</script>"""
FUSS = '<footer class="fuss" style="padding-bottom:80px">Urheberhinweis</footer>'


def messen(fuss: str, vorlage: str = UNTEN_SEITE) -> dict:
    """Misst die Mini-Seite (vorlage, {FUSS} ersetzt durch fuss) einmal in Chrome ohne Fenster und gibt die Befunde von designMessen zurück."""
    quelle = pathlib.Path(HIER, "..", "doku", "design_pruefung.js").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="pruef-unten-", ignore_cleanup_errors=True) as ordner:   # Chrome gibt das Profil unter Last verzögert frei (WinError 145)
        seite = pathlib.Path(ordner, "unten.html")
        seite.write_text(vorlage.replace("{FUSS}", fuss).replace("{MESSUNG}", quelle), encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil",
                              "--window-size=390,800", "--dump-dom", seite.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, aus.stderr[-500:]
    return json.loads(treffer.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


@unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
class UntenNichtsVerdeckt(unittest.TestCase):
    """bfc-20/bfc-22: Die Design-Prüfung meldet Inhalt, der auch ganz unten gerollt unter einer unteren Leiste läge (Art „verdeckt“)."""

    def test_kurze_seite_ohne_platz(self):
        self.assertTrue(any("Bearbeiten" in t for t in messen("").get("verdeckt", [])))

    def test_mit_platz_frei(self):
        self.assertEqual(messen(FUSS).get("verdeckt", []), [])


# Mini-Seite mit Tableiste (64 px) und Stempel-Taste (48 px): {FUSS} ist hier der Stil der Taste, wie bis 23.11.2026 (oben hinaus) oder mittig in der Leiste.
STEMPEL_SEITE = """<!doctype html><meta charset="utf-8"><style>body{margin:0;font:12px sans-serif}
#nav{position:fixed;left:0;right:0;bottom:10px;height:64px;display:flex;align-items:center;justify-content:center;background:#eee}
#nav .fab{width:48px;height:48px;border-radius:50%;border:0;{FUSS}}</style><body data-design="handy"><div id="inhalt"></div>
<nav id="nav"><button class="fab" id="fab" aria-label="Kommen">+</button></nav><script>{MESSUNG}
document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(designMessen()).replace(/</g, "&lt;") + "</pre>");</script>"""


@unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
class StempelTasteMessung(unittest.TestCase):
    """Auftrag 23.11.2026: Die Design-Prüfung meldet „leiste“, wenn die Stempel-Taste aus der Tableiste ragt oder nicht mittig darin sitzt."""

    def test_ragt_oben_hinaus(self):
        self.assertTrue(any("ragt" in t for t in messen("margin-top:-22px", STEMPEL_SEITE).get("leiste", [])))

    def test_mittig_frei(self):
        self.assertEqual(messen("margin:0", STEMPEL_SEITE).get("leiste", []), [])


class RueckgaengigLeisteAmHandy(unittest.TestCase):
    """bfc-20 (Entscheidung vom 22.11.2026): Die Leiste sitzt direkt über der Tableiste; solange sie steht, bekommt die Seite unten ihre gemessene Höhe dazu,
    und nach dem Speichern rollt die Seite den Tag über die Leiste (Messung im Zustand tag/gespeichert-rueckgaengig)."""

    def test_direkt_ueber_der_tableiste(self):
        from test_design import alle_stile
        css = alle_stile()                                       # ohne Leerzeichen
        self.assertIn("#rueck:not([hidden]){position:fixed;left:50%;bottom:var(--nav-platz,16px);", css)
        self.assertIn("body:has(#rueck:not([hidden])).fuss{padding-bottom:calc(var(--nav-platz,0px)+var(--rueck-h,56px)+16px)}", css)

    def test_hoehe_und_rollen(self):
        from webtext import lesen
        rueck, blatt = lesen("bausteine/rueckgaengig.js"), lesen(TAGBLATT)
        self.assertIn('leiste.hidden ? document.body.style.removeProperty("--rueck-h") : document.body.style.setProperty("--rueck-h", leiste.offsetHeight + "px")', rueck)
        self.assertIn("new ResizeObserver(", rueck)                 # Höhe folgt Umbruch und Schriftgröße (Schrift 130 %: drei statt zwei Zeilen)
        self.assertIn('rueckFreiRollen(tag, document.querySelector("#tag-knoepfe"));', blatt)
        self.assertIn('if (document.body.dataset.design !== "handy") return;', rueck)   # am Rechner rollt nichts


if __name__ == "__main__":
    unittest.main()
