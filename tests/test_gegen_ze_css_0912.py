# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zu „CSS bildneutral aufräumen“ (Auftrag 09.12.2026, Plan Team T4, Punkte D7, D13, D10, D6/D25), nur aus Auftrag und CLAUDE.md.

Geprüft wird statisch an grundlage.css, index.html und browserpruefung.js; das Bild selbst prüft der Design-Lauf (pruef_design.py --nur).
Bildneutral heißt hier: die Werte der Token und des Dunkel-Satzes bleiben gleich, nicht passende Literale bleiben (kein Snappen), nur Literale mit
genau dem Wert eines festen Tokens verschwinden. Grenzfälle des Rechenkerns (Jahreswechsel, Schaltjahr, Feiertage, Teilzeit/Elternzeit,
0 Minuten, Mitternacht) und Routen (JSON-Kopf, Origin, Fehler ohne Echo) berührt der Auftrag nicht; er ändert nur Stile und das Setzen von
data-theme. Grenzfälle hier: Automatisch hell und dunkel, gespeicherte Wahl gegen System, Speicher gesperrt, Druck (immer hell), CSP."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "..", "app")]
from webtext import WEB, lesen  # noqa: E402

WURZEL = os.path.join(WEB, "..", "..")
STIL = os.path.join(WEB, "grundlage.css")
MESSWERTE = os.path.join(WURZEL, "doku", "messwerte.md")
OPTIMIERUNG = os.path.join(WURZEL, "OPTIMIERUNG.md")
NODE = shutil.which("node")

# ---- Grundlinie vor dem Auftrag (Stand 047ebe9d0), gemessen am 09.12.2026
STIL_BYTES_VORHER = 105368              # Bytes mit LF-Zeilenenden (wie im Git), unabhängig vom Checkout
WICHTIG_VORHER = 75                     # Vorkommen von !important (nicht Zeilen); gedeckelt, nicht gesenkt
PRIM_REGELN_VORHER = 6                  # Regeln mit button.prim im Selektor
# Feste Token (nirgends überschrieben): ein Literal mit genau diesem Wert ist ohne Bildänderung ersetzbar
RADIUS_TOKEN = {"--r-klein": "10px", "--r-feld": "12px", "--r-mittel": "16px", "--r-gross": "26px", "--r-blatt": "30px", "--r-pille": "999px"}
DAUER_TOKEN = {"--dauer-1": "120ms", "--dauer-2": "200ms", "--dauer-3": "320ms"}
# Literale ohne gleichwertiges Token: müssen bleiben (--r schwankt je Design 20/26 px, 99px ist nicht 999px)
RADIUS_OHNE_TOKEN = {"3px", "20px", "99px"}
DAUER_OHNE_TOKEN = {".18s", ".15s"}   # .5s (Ring) seit Plan 09.12.2026 über --dauer-3 (D3)
DUNKEL_KENNUNG = "--card-fest:#15171d"
DUNKEL_VORHER = {
    "color-scheme": "dark", "--probe-hebung": "brightness(2.6) saturate(1.3)", "--bg": "#050608", "--bg-oben": "#0b0d14", "--bg-unten": "#050608",
    "--schimmer": "25%", "--aurora-kern": "0%",
    "--bg-schlimm": "color-mix(in srgb,var(--bg-oben) calc(100% - var(--schlimm-anteil,var(--schimmer))),var(--acc))",
    "--card": "rgba(255,255,255,.06)", "--card-fest": "#15171d", "--pop": "#1b1e25", "--frei": "rgba(255,255,255,.06)",
    "--rand": "rgba(255,255,255,.16)", "--rand-aussen": "rgba(0,0,0,.4)", "--line": "rgba(255,255,255,.10)", "--knopf-rand": "rgba(255,255,255,.18)",
    "--feld-rand": "rgba(255,255,255,.4)", "--glanz": "inset 0 1px 0 rgba(255,255,255,.22)",
    "--sh": "0 10px 30px rgba(0,0,0,.45),0 0 0 1px var(--rand-aussen)", "--sh-hoch": "0 24px 60px rgba(0,0,0,.6),0 0 0 1px var(--rand-aussen)",
    "--tx": "#f5f5f7", "--tx-2": "#bcc1ca", "--tx-3": "#a0a5af", "--pille": "#f5f5f7", "--pille-tx": "#0b0c10", "--reiter-zeichen": "0 0 0 transparent",
    "--ho": "#ff9f0a", "--ho-t": "#ffa820", "--dst": "#40c8e0", "--dst-t": "#4bcbe2", "--ok": "#30d158", "--ok-t": "#3cd462", "--rot": "#ff453a",
    "--rot-t": "#ff918a", "--gelb": "#ffd60a", "--gelb-t": "#ffd60a", "--gelbbg": "color-mix(in srgb,#ffd60a 16%,transparent)",
    "--c-urlaub": "#51cf66", "--c-gleit": "#9b7bff", "--c-krank": "#ff6b6b", "--c-kd": "#9aa1ac", "--c-ez": "#f06595", "--c-frei": "#38c7b4",
    "--c-fam": "#fcc419", "--c-feiertag": "#ff8787", "--acc-fg": "#91c6ff", "--acc-ui": "#4da2ff", "--nav-toenung": "34%",
    "--nav-hebung": "rgba(255,255,255,.08)", "--leiste-hebung": "color-mix(in srgb,#fff 8%,var(--card-fest))", "--leiste-deckung": "82%",   # G2 (14.12.2026): Tableiste deckender, ihre Pille deckend
    # Kontrast Hell (16.12.2026): Token für Werte, die vorher als Literal in den Regeln standen; dunkel dieselben Werte, also bildgleich
    "--hinweis-rot": "#ff6b61", "--kopf-knopf-grund": "color-mix(in srgb,var(--mut) 14%,transparent)",
    "--heute-grund": "color-mix(in srgb,var(--acc) 14%,transparent)"}


def stil():
    """grundlage.css ohne Kommentare."""
    return re.sub(r"/\*.*?\*/", "", lesen(STIL), flags=re.S)


def stil_bytes():
    """Größe von grundlage.css in Bytes mit LF-Zeilenenden, damit CRLF-Checkouts gleich messen."""
    with open(STIL, "rb") as datei:
        return len(datei.read().replace(b"\r\n", b"\n"))


def regeln(css):
    """Liste (Selektor, Rumpf) der innersten Regeln."""
    return [(m.group(1).strip(), m.group(2)) for m in re.finditer(r"([^{}]*)\{([^{}]*)\}", css)]


def deklarationen(rumpf):
    """Dict Eigenschaft -> Wert eines Regelrumpfs."""
    paare = (t.split(":", 1) for t in (s.strip() for s in rumpf.split(";")) if ":" in t)
    return {k.strip(): v.strip() for k, v in paare}


def werte(css, muster):
    """Alle Werte der Eigenschaften, deren Name zum Muster passt (ohne !important)."""
    return [m.group(1).replace("!important", "").strip() for m in re.finditer(rf"(?:^|[;{{\s])(?:{muster})\s*:([^;}}]*)", css)]


def media_bloecke(css, bedingung):
    """Inhalte der @media-Blöcke, deren Bedingung den Text enthält (Klammern gezählt)."""
    bloecke = []
    for m in re.finditer(r"@media([^{]*)\{", css):
        if bedingung not in m.group(1):
            continue
        tiefe, i = 1, m.end()
        while tiefe and i < len(css):
            tiefe += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        bloecke.append((m.group(1), css[m.end():i - 1]))
    return bloecke


class DunkelNurEinmal(unittest.TestCase):
    """D7: Dunkel-Farbsatz einmal, data-theme immer gesetzt, ohne inline-Skript (CSP script-src 'self')."""

    def test_dunkel_satz_genau_einmal(self):
        """Der Dunkel-Farbsatz steht genau einmal im Stil."""
        treffer = [s for s, r in regeln(stil()) if DUNKEL_KENNUNG in r.replace(" ", "")]
        self.assertEqual(len(treffer), 1, f"Dunkel-Satz {len(treffer)}-mal")

    def test_kein_prefers_color_scheme_mehr_im_stil(self):
        """Der Stil fragt prefers-color-scheme nicht mehr ab."""
        self.assertFalse("prefers-color-scheme" in stil(), "Automatisch muss über data-theme laufen, sonst bleibt der Satz doppelt")

    def test_dunkel_werte_unveraendert(self):
        """Die Werte des Dunkel-Satzes sind dieselben wie vorher."""
        rumpf = next(r for _, r in regeln(stil()) if DUNKEL_KENNUNG in r.replace(" ", ""))
        self.assertEqual(deklarationen(rumpf), DUNKEL_VORHER)

    def test_dunkel_nur_am_bildschirm(self):
        """Druck bleibt hell: der Dunkel-Satz steht nur in @media screen."""
        bloecke = [b for bed, b in media_bloecke(stil(), "screen") if DUNKEL_KENNUNG in b.replace(" ", "")]
        self.assertEqual(len(bloecke), 1)

    def test_index_ohne_inline_skript(self):
        """CSP verbietet inline-Skripte; eine Zeile im Kopf ginge nur mit Hash, der Auftrag verlangt dann einen anderen Weg."""
        html = lesen(os.path.join(WEB, "index.html"))
        ohne_src = [m.group(0) for m in re.finditer(r"<script\b(?![^>]*\bsrc=)[^>]*>", html)]
        self.assertEqual(ohne_src, [])

    def test_csp_bleibt_streng(self):
        """CSP erlaubt Skripte weiter nur von der eigenen Seite, ohne inline und ohne Hash."""
        server = lesen(os.path.join(WURZEL, "app", "server.py"))
        csp = re.search(r'CSP = \(("[^)]*)\)', server).group(1)
        self.assertIn("script-src 'self';", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertNotIn("sha256", csp.split("script-src", 1)[1].split(";", 1)[0])

    def test_darstellung_entfernt_data_theme_nicht(self):
        """Automatisch setzt light oder dark statt das Attribut zu entfernen."""
        self.assertFalse('removeAttribute("data-theme")' in lesen(os.path.join(WEB, "darstellung.js")), "darstellung.js entfernt data-theme")


@unittest.skipUnless(NODE, "node fehlt")
class VorabSetztThema(unittest.TestCase):
    """D7 gegen Aufblitzen: browserpruefung.js (läuft im Kopf vor dem ersten Zeichnen) setzt data-theme auch bei Automatisch."""

    SKRIPT = r"""
const fs = require("fs"), vm = require("vm");
const [datei, gespeichert, systemDunkel, gesperrt] = JSON.parse(process.argv[1]);
const attr = {};
const ctx = {
  location: {pathname: "/"},
  localStorage: {getItem: k => { if (gesperrt) throw new Error("gesperrt"); return k === "ho_farbe" ? gespeichert : null; }},
  matchMedia: q => ({matches: /prefers-color-scheme:\s*dark/.test(q) ? systemDunkel : false, addEventListener() {}}),
  document: {documentElement: {setAttribute: (k, v) => { attr[k] = String(v); }, removeAttribute: k => { delete attr[k]; },
                               dataset: new Proxy({}, {set: (o, k, v) => { attr["data-" + k] = String(v); return true; }})},
             addEventListener() {}, createElement() { return {setAttribute() {}, style: {}}; }, body: {}},
  CSS: {supports: () => true}, Object, Array, RegExp, addEventListener() {}, setTimeout() {},
};
ctx.window = ctx;
vm.runInNewContext(fs.readFileSync(datei, "utf8"), ctx);
process.stdout.write(JSON.stringify(attr["data-theme"] ?? null));
"""

    def thema(self, gespeichert, system_dunkel, gesperrt=False):
        """data-theme nach browserpruefung.js für gespeicherte Wahl und System."""
        arg = json.dumps([os.path.join(WEB, "browserpruefung.js"), gespeichert, system_dunkel, gesperrt])
        aus = subprocess.run([NODE, "-e", self.SKRIPT, arg], capture_output=True, text=True, timeout=30)
        self.assertEqual(aus.returncode, 0, aus.stderr[-500:])
        return json.loads(aus.stdout)

    def test_automatisch_dunkel(self):
        """Automatisch bei dunklem System setzt dark."""
        self.assertEqual(self.thema("auto", True), "dark")

    def test_automatisch_hell(self):
        """Automatisch bei hellem System setzt light."""
        self.assertEqual(self.thema("auto", False), "light")

    def test_ohne_wahl_folgt_system(self):
        """Ohne gespeicherte Wahl folgt data-theme dem System."""
        self.assertEqual(self.thema(None, True), "dark")
        self.assertEqual(self.thema(None, False), "light")

    def test_gespeicherte_wahl_schlaegt_system(self):
        """Hell oder Dunkel von Hand gilt gegen das System."""
        self.assertEqual(self.thema("hell", True), "light")
        self.assertEqual(self.thema("dunkel", False), "dark")

    def test_unbekannte_wahl_folgt_system(self):
        """Ein unbekannter gespeicherter Wert folgt dem System."""
        self.assertEqual(self.thema("lila", True), "dark")

    def test_speicher_gesperrt_folgt_system(self):
        """Gesperrter Speicher folgt dem System statt abzubrechen."""
        self.assertEqual(self.thema(None, True, gesperrt=True), "dark")


class BewegungReduziert(unittest.TestCase):
    """D13: prefers-reduced-motion in einem Block, Dauer-Token auf 0; die Kappung mit !important bleibt
    nur dort, weil Übergänge mit Literal-Dauer ohne Token (DAUER_OHNE_TOKEN) sonst weiterliefen."""

    def test_ein_block(self):
        """prefers-reduced-motion steht in genau einem Block."""
        self.assertEqual(stil().count("prefers-reduced-motion"), 1)

    def test_dauer_token_auf_null(self):
        """Im Block stehen alle Dauer-Token auf 0."""
        bloecke = media_bloecke(stil(), "prefers-reduced-motion")
        self.assertTrue(bloecke)
        inhalt = bloecke[0][1].replace(" ", "")
        for name in DAUER_TOKEN:
            self.assertRegex(inhalt, rf"{name}:0(ms|s)?[;}}]", name)

    def test_uebergangsdauer_mit_important_nur_im_block(self):
        """transition-duration mit !important gibt es nur einmal, im Block."""
        muster = r"transition-duration:[^;}]*!important"
        inhalt = media_bloecke(stil(), "prefers-reduced-motion")[0][1].replace(" ", "")
        self.assertEqual(len(re.findall(muster, stil().replace(" ", ""))), 1, "transition-duration mit !important")
        self.assertRegex(inhalt, muster)

    def test_token_werte_ausserhalb_unveraendert(self):
        """Dauer- und Radius-Token an :root haben ihre alten Werte."""
        root = deklarationen(next(r for s, r in regeln(stil()) if s == ":root" and "--dauer-1" in r))
        for name, wert in {**DAUER_TOKEN, **RADIUS_TOKEN}.items():
            self.assertEqual(root.get(name), wert, name)


class TokenStattLiteral(unittest.TestCase):
    """D10: Radien und Übergänge nur dort auf Token, wo der Wert identisch ist; kein Snappen."""

    def radien(self):
        """Alle Werte von border-*-radius."""
        return werte(stil(), r"border(?:-[a-z]+)*-radius")

    def test_keine_radius_literale_mit_tokenwert(self):
        """Kein Radius-Literal hat mehr den Wert eines festen Tokens."""
        feste = set(RADIUS_TOKEN.values())
        rest = [w for w in self.radien() if feste & set(w.split())]
        self.assertEqual(rest, [], "Literal mit Tokenwert bleibt")

    def test_radius_literale_ohne_token_bleiben(self):
        """Radien ohne gleichwertiges Token bleiben als Literal (nichts gesnappt)."""
        da = {t for w in self.radien() for t in w.split()}
        self.assertLessEqual(RADIUS_OHNE_TOKEN, da, "Literal ohne gleichwertiges Token verschwunden (Snappen?)")

    def dauern(self):
        """Alle Zeitangaben in transition und transition-duration."""
        return [t for w in werte(stil(), r"transition(?:-duration)?") for t in re.findall(r"(?<![\w-])\d*\.?\d+m?s\b", w)]

    def test_keine_dauer_literale_mit_tokenwert(self):
        """Keine Dauer als Literal hat mehr den Wert eines --dauer-Tokens."""
        ms = {int(v[:-2]) for v in DAUER_TOKEN.values()}
        rest = [d for d in self.dauern() if round(float(d.rstrip("ms")) * (1 if d.endswith("ms") else 1000)) in ms]
        self.assertEqual(rest, [])

    def test_tableiste_eigenes_token(self):
        """Handy-Tableiste rundet mit eigenem Token (30 px), nicht mit dem des Blatts, damit beide getrennt bleiben."""
        css = stil().replace(" ", "")
        self.assertIn("body[data-design=handy]#nav{border-radius:var(--r-leiste)}", css)
        self.assertRegex(css, r":root\{[^}]*--r-leiste:30px;")

    def test_dauer_literale_ohne_token_bleiben(self):
        """Dauern ohne gleichwertiges Token bleiben als Literal."""
        self.assertLessEqual(DAUER_OHNE_TOKEN, set(self.dauern()))


class Obergrenzen(unittest.TestCase):
    """D6/D25 und D13: !important gedeckelt, weniger button.prim-Regeln."""

    def test_important_gedeckelt(self):
        """!important kommt nicht öfter vor als vorher."""
        self.assertLessEqual(stil().count("!important"), WICHTIG_VORHER)

    def test_weniger_prim_regeln(self):
        """Es gibt weniger Regeln mit button.prim als vorher."""
        zahl = sum("button.prim" in s for s, _ in regeln(stil()))
        self.assertLess(zahl, PRIM_REGELN_VORHER)


@unittest.skipUnless(os.path.exists(MESSWERTE), "nur im Quellprojekt (Weitergabe ohne doku/messwerte.md)")
class Messwerte(unittest.TestCase):
    """CSS-Größe vorher/nachher in doku/messwerte.md; die Nachher-Zahl hängt nicht an der heutigen Datei,
    weil andere CSS-Änderungen desselben Release sie nach dem Merge verschieben."""

    def zahlen(self):
        """Text der Messwerte, Tausenderpunkte zwischen Ziffern entfernt."""
        text = lesen(MESSWERTE)
        self.assertIn("grundlage.css", text)
        return re.sub(r"(?<=\d)[.   ](?=\d{3}\b)", "", text)

    def test_vorher_steht_drin(self):
        """Die Messwerte nennen die Vorher-Größe von grundlage.css."""
        self.assertIn(str(STIL_BYTES_VORHER), self.zahlen())

    def test_nachher_steht_drin(self):
        """Zeile zu grundlage.css nennt neben der Vorher- auch eine Nachher-Zahl."""
        zeile = next(z for z in self.zahlen().splitlines() if "`grundlage.css`" in z and str(STIL_BYTES_VORHER) in z)
        zahlen = [int(z) for z in re.findall(r"\b\d{4,}\b", zeile)]
        self.assertTrue(any(z != STIL_BYTES_VORHER for z in zahlen), zeile)


@unittest.skipUnless(os.path.exists(OPTIMIERUNG), "nur im Quellprojekt (Weitergabe ohne OPTIMIERUNG.md)")
class OptimierungNennt(unittest.TestCase):
    """OPTIMIERUNG.md hält die Entscheidung zu D13 und den Rest aus D6/D25 (erledigt mit N4) fest, nicht nur die Messwerte."""

    def test_entscheidung_d13(self):
        """Die Kappung mit !important bleibt, die Dauer-Token stehen zusätzlich auf 0: als Entscheidung festgehalten."""
        self.assertIn("T4/D13: Kappung mit !important bleibt", lesen(OPTIMIERUNG))

    def test_rest_d6_d25_erledigt(self):
        """Zeilenregeln, web/handy-Paare und Knopf-Bausatz (Rest aus T4, D6/D25) stehen als mit N4 erledigt in OPTIMIERUNG.md."""
        self.assertIn("Erledigt mit N4 (13.12.2026), war offen aus T4 (D6/D25)", lesen(OPTIMIERUNG))


if __name__ == "__main__":
    unittest.main()
