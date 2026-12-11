# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Hinter dem Anmeldedienst steht „Abmelden“ genau einmal (Prüfbefund 24.11.2026, 430 px: zwei gleiche Symbole untereinander). abmeldenKnopf (grundlage.js)
legt ein Symbol im Kopf und einen Eintrag in der Seitenleiste an; seit Plan 09.12.2026 (D12, D15) zeigt das Token --kopf-abmelden das Symbol nicht:
am Rechner bleibt der beschriftete Eintrag der Seitenleiste, am Handy der Eintrag im Menü (darstellung.js menueBlatt, test_webapp).
Gemessen in Chrome ohne Fenster an einer Mini-Seite mit den echten Stilen, Kopf und Seitenleiste aus index.html und dem echten abmeldenKnopf."""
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
from webtext import WEB, block, lesen, stile  # noqa: E402

MIT_CHROME = unittest.skipUnless(BROWSER, "Chrome oder Edge fehlt")
HOEHE = 800
# Zählt die sichtbaren Abmelden-Knöpfe nach abmeldenKnopf
MESSUNG = """
const $ = s => document.querySelector(s);
const esc = t => String(t), kl = n => `data-klick="${n}"`, sym = () => '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16"/></svg>';
let PERSON = "";
%s
abmeldenKnopf("Anna%%20Beispiel");
const sichtbar = [...document.querySelectorAll("[data-klick=personAbmelden]")].filter(e => { const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0; });
const aus = {sichtbar: sichtbar.length, mitText: sichtbar.filter(e => e.innerText.trim()).length};
parent.document.body.insertAdjacentHTML("beforeend", "<pre id=aus>" + JSON.stringify(aus) + "</pre>");
"""


def _seite(design: str) -> str:
    """Mini-Seite: echte Stile, Seitenleiste und Kopf aus index.html, dazu abmeldenKnopf samt navAbmeldenInhalt (grundlage.js)."""
    index = lesen("index.html")
    kopf = index[index.index('<aside id="seite"'):index.index("</header>") + len("</header>")] + "</div>"
    grundlage = lesen("grundlage.js")
    hilfe = re.search(r"^const navAbmeldenInhalt = .*$", grundlage, re.M).group(0)   # Inhalt des Leisten-Eintrags, ruft abmeldenKnopf
    abmelden = hilfe + "\n" + block(grundlage, "function abmeldenKnopf(")
    basis = pathlib.Path(WEB).resolve().as_uri() + "/"
    stil = "".join(f'<link rel="stylesheet" href="{n}">' for n in stile())
    return (f'<!doctype html><html lang="de" data-theme="dark"><head><meta charset="utf-8"><base href="{basis}">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{stil}</head><body data-design="{design}">'
            f"{kopf}<script>{MESSUNG % abmelden}</script></body></html>")


@functools.lru_cache(maxsize=None)
def messen(design: str, breite: int) -> dict:
    """Misst einmal je Design und Breite; Rückgabe: Zahl der sichtbaren Abmelden-Knöpfe, davon mit sichtbarem Text."""
    with tempfile.TemporaryDirectory(prefix="pruef-abmelden-", ignore_cleanup_errors=True) as ordner:
        seite = pathlib.Path(ordner, "abmelden.html")
        # Chrome ohne Fenster ist mindestens 500 px breit: iframe in genau der Breite (eigene Medienabfragen), wie test_gegen_leisten
        seite.write_text(f'<!doctype html><body style="margin:0"><iframe style="border:0;width:{breite}px;height:{HOEHE}px" '
                         f'srcdoc="{html.escape(_seite(design), quote=True)}"></iframe></body>', encoding="utf-8")
        aus = subprocess.run([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={ordner}/profil", "--allow-file-access-from-files",
                              f"--window-size={max(breite, 800)},{HOEHE + 100}", "--dump-dom", seite.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120)
    treffer = re.search(r'<pre id="aus">(.*?)</pre>', aus.stdout, re.S)
    assert treffer, aus.stderr[-500:]
    return json.loads(treffer.group(1))


@MIT_CHROME
class AbmeldenEinmal(unittest.TestCase):
    """Je Darstellung genau ein Abmelden-Symbol; am breiten Rechner zusätzlich der beschriftete Eintrag in der Seitenleiste."""

    def test_web_nur_der_eintrag(self):
        """Rechner: nur der beschriftete Eintrag der Seitenleiste, kein Symbol im Kopf (Hilfe und Abmelden nur einmal, D15)."""
        for breite in (900, 1280):
            with self.subTest(breite=breite):
                self.assertEqual(tuple(messen("web", breite).values()), (1, 1))

    def test_handy_nicht_im_kopf(self):
        """Handy: kein Abmelden-Symbol im Kopf (dort nur Suche, Sync, Menü; Abmelden steht im Menü)."""
        self.assertEqual(messen("handy", 430)["sichtbar"], 0)

if __name__ == "__main__":
    unittest.main()
