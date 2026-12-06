# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Erzeugt die Symbole und Startbilder der Web-App für den Home-Bildschirm (iPhone, Android) und trägt die Startbilder in app/web/index.html ein.

    python werkzeuge/bauen/symbole_bauen.py

Bauwerkzeug: braucht Pillow (nur hier, nicht in der App). Die Bilder liegen danach in app/web und gehören ins Git; neu bauen nur, wenn sich das
Symbol oder die Geräteliste ändert. iOS zeigt ein Startbild nur, wenn es genau so groß ist wie der Bildschirm: deshalb ein Bild je Gerätegröße,
je einmal hell und dunkel (sonst blitzt der Bildschirm beim Start weiß auf)."""
import os
import re

from PIL import Image, ImageDraw

WEB = os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")), "app", "web")
BLAU, WEISS = (0, 122, 255), (255, 255, 255)
HELL, DUNKEL = (242, 243, 247), (0, 0, 0)                  # Hintergrund der Handy-Darstellung (grundlage.css: --bg)
# Breite, Höhe (CSS-Punkte), Faktor: iPhone SE 1 / 8, SE 2+3 / 8 Plus / X bis 13 mini / XR, 11 / XS Max, 11 Pro Max / 12 bis 14, 16e /
# 12 bis 14 Plus-Größe / 14 Pro bis 16 / 14 Pro Max bis 16 Plus / 16 Pro, 17 / 16 Pro Max, 17 Pro Max / Air
GERAETE = ((320, 568, 2), (375, 667, 2), (414, 736, 3), (375, 812, 3), (414, 896, 2), (414, 896, 3), (390, 844, 3), (428, 926, 3),
           (393, 852, 3), (430, 932, 3), (402, 874, 3), (440, 956, 3), (420, 912, 3))
ANFANG, ENDE = "<!-- Startbilder (symbole_bauen.py) -->", "<!-- Ende Startbilder -->"
GLATT = 4                                                  # gezeichnet wird viermal so groß und dann verkleinert: glatte Kanten


def symbol(groesse: int, rand: float = 0.0, ecken: bool = True) -> Image.Image:
    """Die Stoppuhr aus icon.svg (Maße dort auf 180 bezogen). rand: Anteil freier Fläche ringsum (für „maskable“: Android schneidet das Symbol rund aus)."""
    n = groesse * GLATT
    bild = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    z = ImageDraw.Draw(bild)
    z.rounded_rectangle((0, 0, n - 1, n - 1), radius=n * 40 / 180 if ecken else 0, fill=BLAU)
    f = n * (1 - 2 * rand) / 180
    p = lambda x, y: (n * rand + x * f, n * rand + y * f)  # noqa: E731
    z.rounded_rectangle((*p(77, 26), *p(103, 37)), radius=4 * f, fill=WEISS)
    z.rectangle((*p(85, 36), *p(95, 48)), fill=WEISS)
    z.ellipse((*p(42, 54), *p(138, 150)), outline=WEISS, width=round(10 * f))
    for von, nach, breite in (((90, 102), (90, 72), 10), ((90, 102), (107, 114), 10), ((131, 61), (140, 52), 9)):
        z.line((*p(*von), *p(*nach)), fill=WEISS, width=round(breite * f))
        for x, y in (von, nach):                              # runde Enden
            r = breite * f / 2
            z.ellipse((p(x, y)[0] - r, p(x, y)[1] - r, p(x, y)[0] + r, p(x, y)[1] + r), fill=WEISS)
    return bild.resize((groesse, groesse), Image.LANCZOS)


def speichern(bild: Image.Image, name: str, farben: int = 64) -> None:
    """Wenige Farben genügen (Fläche, Symbol, Kanten): so bleibt jede Datei wenige Kilobyte groß."""
    bild.convert("RGB").quantize(farben, method=Image.MEDIANCUT, dither=Image.Dither.NONE).save(os.path.join(WEB, name), optimize=True)


def startbild(breite: int, hoehe: int, grund: tuple) -> Image.Image:
    """Startbild in breite × hoehe mit Grundfarbe grund und dem Symbol mittig (26 % der Breite)."""
    bild = Image.new("RGB", (breite, hoehe), grund)
    s = symbol(round(breite * 0.26))
    bild.paste(s, ((breite - s.width) // 2, (hoehe - s.height) // 2), s)
    return bild


def bauen() -> list:
    """-> die Zeilen für index.html."""
    for name, groesse in (("icon-192.png", 192), ("icon-512.png", 512)):
        flaeche = Image.new("RGB", (groesse, groesse), WEISS)
        s = symbol(groesse)
        flaeche.paste(s, (0, 0), s)
        speichern(flaeche, name)
    speichern(symbol(512, rand=0.12, ecken=False), "icon-maskable-512.png")
    zeilen = []
    for b, h, faktor in GERAETE:
        # die App folgt ohne Wahl dem System (darstellung.js FARBE_VORGABE "auto"): je ein Bild für helles und dunkles System
        for dunkel in (False, True):
            name = f"start-{b}x{h}-{faktor}{'-dunkel' if dunkel else ''}.png"
            speichern(startbild(b * faktor, h * faktor, DUNKEL if dunkel else HELL), name, 32)
            media = (f"(device-width: {b}px) and (device-height: {h}px) and (-webkit-device-pixel-ratio: {faktor}) and (orientation: portrait)"
                     + (" and (prefers-color-scheme: dark)" if dunkel else " and (prefers-color-scheme: light)"))
            zeilen.append(f'<link rel="apple-touch-startup-image" media="{media}" href="{name}">')
    return zeilen


def eintragen(zeilen: list) -> None:
    """Schreibt die Symbol-Zeilen zwischen ANFANG und ENDE in index.html (ersetzt einen alten Block, sonst vor das erste Symbol)."""
    pfad = os.path.join(WEB, "index.html")
    html = open(pfad, encoding="utf-8").read()
    block = ANFANG + "\n" + "\n".join(zeilen) + "\n" + ENDE
    if ANFANG in html:
        html = re.sub(re.escape(ANFANG) + r".*?" + re.escape(ENDE), lambda _: block, html, flags=re.S)
    else:
        html = html.replace('<link rel="icon"', block + '\n<link rel="icon"', 1)
    with open(pfad, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)


if __name__ == "__main__":
    zeilen = bauen()
    eintragen(zeilen)
    print(f"{len(zeilen)} Startbilder und 3 Symbole in {WEB}")
