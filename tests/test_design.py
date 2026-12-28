# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Neues Design „Glas“ (Runde 2.8, design.md 7.1): Farbsätze, Glas mit Rückfall, Fokus, Bewegung, Druck und die Bausteine als Texttests über die Oberfläche.

Alles, was das neue Design messbar macht, steht hier zuerst rot (Runde 2.8, Team D0); die Teams D1 bis D2c machen es grün und nehmen dabei das Skip heraus.
Jeder Skip nennt das Thema, das ihn auflöst: D1 (Grundlage, darstellung.js, Reiter), D2a (Seiten Übersicht, Tag, Woche, Monat), D2b (Spielraum, Jahr, Urlaub, Krank,
Sondertage), D2c (Auswertung, Daten, Einstellungen, Hilfe, Anmeldedienst). Tests ohne Skip schützen, was heute schon gilt, und bleiben grün."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from webtext import WEB, lesen  # noqa: E402

SEITEN_A = ("start", "woche", "monat", "tag")                                                    # D2a
SEITEN_B = ("horest", "jahr", "urlaub", "krank", "sondertage")                                   # D2b
SEITEN_C = ("monatsnachweis", "export", "steuer", "sicherung", "sync", "einstellungen", "hilfe")  # D2c (Dateien seiten/<name>*.css)

# Variablen, die je nach Modus (hell, dunkel) andere Werte haben (design.md 7.1, Test 1)
# --bg-verlauf steht seit 29.11.2026 (Auftrag H1) nur einmal für beide Modi (aus --bg-oben, --bg-unten, --bg), daher nicht mehr in der Liste
MODUS_VARIABLEN = ("--bg --bg-oben --bg-unten --bg-schlimm --card --card-fest --pop --frei --rand --rand-aussen --line --knopf-rand --feld-rand --glanz --sh --sh-hoch "
                   "--tx --tx-2 --tx-3 --pille --pille-tx --reiter-zeichen --ho --ho-t --dst --dst-t --ok --ok-t --rot --rot-t --gelb --gelb-t "
                   "--gelbbg --c-urlaub --c-gleit --c-krank --c-kd --c-ez --c-frei --c-fam --nav-toenung --nav-hebung --leiste-hebung --leiste-deckung").split()
# Die Elemente mit Kachel-Charakter: dieselbe Auswahl in allen fünf Bewegungs-Regeln (design.md 3.14)
BEWEGT = ":is(.kachel.klickbar,.phase,.profil-wahl button,.varianten button)"
BAND_ACC = re.compile(r"(?:outline|border[a-z-]*|stroke|box-shadow)\s*:[^;{}]*var\(--acc\)")      # roher Akzent als Umriss, Rand, Ring, Fortschritt (F-FO1)
TOENUNG = re.compile(r"color-mix\((?:[^()]|\([^()]*\))*\)")                                       # Tönungen dürfen das rohe --acc behalten
KOMMENTAR = re.compile(r"/\*.*?\*/", re.S)


def norm(text: str) -> str:
    """CSS ohne Kommentare und ohne Leerraum: so sind Muster unabhängig von der Schreibweise vergleichbar."""
    return re.sub(r"\s+", "", KOMMENTAR.sub("", text))


def alle_stile() -> str:
    """Normalisierter Text aller Stile der Oberfläche in Ladereihenfolge."""
    return norm(lesen("style.css"))


def seiten_css(namen) -> str:
    """Unnormalisierter Text der seiten/<name>*.css der genannten Seiten (ohne Kommentare)."""
    texte = []
    for n in namen:
        for pfad in sorted(glob.glob(os.path.join(WEB, "seiten", f"{n}*.css"))):
            with open(pfad, encoding="utf-8") as f:
                texte.append(KOMMENTAR.sub("", f.read()))
    return "\n".join(texte)


def bloecke(css: str, kopf: str) -> list:
    """Inhalte aller Regeln im normalisierten css, deren Kopf (Auswahl oder at-Regel) genau kopf ist; verschachtelte Klammern gehören dazu."""
    ergebnis, start = [], 0
    while (i := css.find(kopf + "{", start)) >= 0:
        j, tiefe = i + len(kopf) + 1, 1
        while tiefe and j < len(css):
            tiefe += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        ergebnis.append(css[i + len(kopf) + 1:j - 1])
        start = j
    return ergebnis


def variablen(block: str) -> dict:
    """Variablen eines Blocks (normalisiert) als Name -> Wert."""
    return {n: w for n, w in re.findall(r"(--[a-z0-9-]+):([^;]*)", block)}


def offene_at_regeln(css: str, stelle: int) -> list:
    """Köpfe der at-Regeln und Regeln, in denen die Stelle im normalisierten css liegt (außen zuerst)."""
    kopf, offen = [], []
    for i, ch in enumerate(css[:stelle]):
        if ch == "{":
            offen.append("".join(kopf).split("}")[-1].split(";")[-1])
            kopf = []
        elif ch == "}":
            if offen:
                offen.pop()
            kopf = []
        elif ch == ";":
            kopf = []
        else:
            kopf.append(ch)
    return offen


class DesignGlas(unittest.TestCase):
    """Farbsätze, Glas, Fokus, Bewegung, Druck und Bausteine des neuen Designs, als Text geprüft (design.md 7.1)."""

    def test_farbsatz_hell_und_dunkel_vollstaendig(self):
        """Jede modusabhängige Variable steht hell (:root) und dunkel (einmal; „Automatisch“ setzt data-theme nach dem System)."""
        css = alle_stile()
        hell = variablen("".join(bloecke(css, ":root")))
        fest = [variablen(b) for k in bloecke(css, "@mediascreen") for b in bloecke(k, ":root[data-theme=dark]")]
        self.assertEqual(len(fest), 1, "Dunkel-Block fehlt oder steht doppelt")
        for name in MODUS_VARIABLEN:
            with self.subTest(variable=name):
                self.assertIn(name, hell)
                self.assertIn(name, fest[0])
        self.assertEqual(set(fest[0]) - set(hell), set(), "im Dunkel-Block steht eine Variable, die hell fehlt")

    def test_dunkel_nur_am_bildschirm(self):
        """Jede Dunkel-Regel steht in @media screen (beim Drucken gilt immer der helle Satz); außerhalb steht keine."""
        css = alle_stile()
        fehler = []
        for muster in ("[data-theme=dark]", "prefers-color-scheme:dark"):
            for m in re.finditer(re.escape(muster), css):
                koepfe = offene_at_regeln(css, m.start())
                kopf_hier = re.split(r"[{};]", css[:m.start()])[-1]                  # die Medienregel selbst ist an ihrer Bedingung noch nicht offen
                if not any(k.startswith("@mediascreen") for k in koepfe + [kopf_hier]):
                    fehler.append(css[max(0, m.start() - 40):m.start() + 40])
        self.assertEqual(len(fehler), 0, f"{len(fehler)} Dunkel-Regeln außerhalb von @media screen, z. B. {fehler[:2]}")

    def test_keine_farbvariablen_an_body(self):
        """F-G2: Farben stehen nur an :root; an body[data-design] nur Maße. --blur gibt es nicht mehr, die Systemschrift des Handys bleibt."""
        css = alle_stile()
        an_body = re.findall(r"body\[data-design[^{}]*\{[^{}]*--(?:bg|card|tx|mut|blur):", css)
        self.assertEqual(len(an_body), 0, f"{len(an_body)} Regeln setzen Farbvariablen an body[data-design]")
        self.assertNotIn("var(--blur)", css)
        self.assertIn(norm('body[data-design=handy]{font-family:-apple-system,"SF Pro Text","SF Pro Display"'), css)

    def test_karte_und_kachel_ohne_important(self):
        """F-M1: Kachel und Karte gewinnen über die Spezifität, nicht über !important; Abstände kommen aus --kachel-innen, --karte-luecke, --karte-innen."""
        css = alle_stile()
        kacheln = bloecke(css, "body[data-design].dash.kachel")
        self.assertTrue(kacheln, "Regel body[data-design] .dash .kachel fehlt")
        self.assertTrue(all("!important" not in b for b in kacheln + bloecke(css, ".dash.kachel")))
        self.assertIn("padding:var(--kachel-innen)", kacheln[0])
        self.assertTrue(any("gap:var(--karte-luecke)" in b for b in bloecke(css, ".dash")), ".dash ohne gap:var(--karte-luecke)")
        self.assertTrue(any("--karte-innen:0" in b for b in bloecke(css, "body[data-design=handy]")), "Handy ohne --karte-innen:0")

    def test_bg_ist_feste_farbe(self):
        """F-G5: --bg ist überall eine #rrggbb-Farbe, der Verlauf steht nur in den Hintergründen --bg-<name>, die --bg-img wählt (die Messung legt die Schichten über --bg)."""
        css = alle_stile()
        werte = re.findall(r"--bg:([^;}]*)", css)
        self.assertTrue(werte)
        self.assertTrue(all(re.fullmatch(r"#[0-9a-f]{6}(!important)?", w) for w in werte), werte)   # im Druck mit !important (schlägt die Inline-Werte)
        self.assertTrue(any("gradient" in w for w in re.findall(r"--bg-verlauf:([^;}]*)", css)), "--bg-verlauf mit Verlauf fehlt")

    def test_verlauf_ueber_die_ganze_seite(self):
        """Wunsch „mehr Glas“ (22.11.2026): Der Verlauf liegt auf body ohne background-size, also über die Fläche des ganzen Dokuments (keine Kante
        nach dem ersten Bildschirm, auch nicht im Ganzseitenbild); keine zweite Schicht, die den Akzent doppelt legte. Der Akzent-Anteil kommt aus
        --schimmer (je Farbe aus darstellung()), auch für --bg-schlimm."""
        css = norm(lesen("grundlage.css"))
        self.assertIn("background-image:var(--bg-img)", "".join(bloecke(css, "body[data-design]")))
        self.assertNotIn("body[data-design]::before", css)
        self.assertNotIn("background-size", "".join(bloecke(css, "body[data-design]")))
        for wert in re.findall(r"--bg-verlauf:([^;}]*)", css):
            if "gradient" in wert:
                self.assertNotRegex(wert, r"var\(--acc\)\d+%", "fester Akzent-Anteil im Verlauf")
                self.assertIn("var(--schimmer)", wert)
        self.assertTrue(all("var(--schimmer)" in w for w in re.findall(r"--bg-schlimm:(color-mix[^;}]*)", css)))

    def test_glas_mit_rueckfall(self):
        """F-F0, F-G6: Rückfälle ohne backdrop-filter, bei data-glas=aus und bei reduzierter Transparenz machen die Karte deckend; jedes backdrop-filter nutzt die Schalter."""
        css = alle_stile()
        deckend = "--card:var(--card-fest)!important"
        self.assertIn(norm("@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){:root{") + deckend, css)
        aus = ";--glas:none!important;--glas-karte:none!important;--glas-blatt:none!important"
        self.assertIn(":root[data-glas=aus]{" + deckend + aus, css)
        self.assertIn("@media(prefers-reduced-transparency:reduce){:root{" + deckend + aus, css)
        regeln = re.findall(r"\{([^{}]*backdrop-filter[^{}]*)\}", css)
        self.assertTrue(regeln)
        for r in regeln:
            with self.subTest(regel=r[:60]):
                self.assertRegex(r, r"(?<!-)backdrop-filter:var\(--glas(-karte|-blatt)?\)")
                self.assertRegex(r, r"-webkit-backdrop-filter:var\(--glas(-karte|-blatt)?\)")

    def test_glas_aus_schaltet_jede_unschaerfe_ab(self):
        """R1 (Glas-Leistung 21.11.): „Glas aus“ und reduzierte Transparenz schalteten nur das Kartenglas ab; Tableiste, Seitenleiste, Kopfleiste und Blatt
        blieben weich. Jede Variable, die ein backdrop-filter nutzt, wird in beiden Regeln none (gemessen: Sonder-Kombination glas-aus)."""
        css = alle_stile()
        genutzt = set(re.findall(r"(?<!-)backdrop-filter:var\((--[a-z-]+)\)", css))
        self.assertTrue(genutzt)
        for kopf in (":root[data-glas=aus]", "@media(prefers-reduced-transparency:reduce)"):
            block = "".join(bloecke(css, kopf))
            for var in genutzt:
                with self.subTest(regel=kopf, variable=var):
                    self.assertIn(f"{var}:none!important", block)
        # Ohne Unschärfe schien der Inhalt durch die gerollte Kopfleiste am Handy (Grund nur zu 72 % deckend): dort deckt sie dann ganz
        for kopf in (":root[data-glas=aus]", "@media(prefers-reduced-transparency:reduce)"):
            with self.subTest(regel=kopf, variable="--kopf-deckung"):
                self.assertIn("--kopf-deckung:100%!important", "".join(bloecke(css, kopf)))
        self.assertIn("background:color-mix(insrgb,var(--bg)var(--kopf-deckung),transparent)", "".join(bloecke(css, "body.gescrollt[data-design=handy].kopfleiste")))

    def test_glas_vorwaermen_beim_start(self):
        """Tempo B (Entscheidung des Entwicklers 15.12.2026): Chrome übersetzt die Unschärfe-Pipeline der GPU beim ersten Zeichnen einer kleinen
        Glas-Fläche (rund 100 ms); seit der Vorschau beim Start fiel das auf den ersten Besuch einer Jahresseite. Kurz nach der ersten echten Seite (nachErsterSeite)
        zeichnet die App einmal eine unsichtbare 1-px-Fläche mit demselben Glas und entfernt sie wieder; ohne Glas (aus, reduzierte Transparenz) ist
        var(--glas-karte) none, dann gibt es nichts zu übersetzen."""
        regel = "".join(bloecke(alle_stile(), ".glas-vorwaermen"))
        for teil in ("position:fixed", "width:1px", "height:1px", "pointer-events:none", "-webkit-backdrop-filter:var(--glas-karte)", "backdrop-filter:var(--glas-karte)"):
            self.assertIn(teil, regel)
        self.assertRegex(regel, r"opacity:\.0\d")
        grund, anlauf = lesen("grundlage.js"), lesen("anlauf.js")
        rumpf = grund[grund.index("function glasVorwaermen"):]
        rumpf = rumpf[:rumpf.index("\n}") + 2]
        for teil in ('"glas-vorwaermen"', 'setAttribute("aria-hidden", "true")', "document.body.append(", ".remove()", "requestAnimationFrame"):
            self.assertIn(teil, rumpf)
        self.assertIn("nachErsterSeite(glasVorwaermen)", anlauf)

    def test_glas_schalter(self):
        """Schalter „Glaseffekt“ (seit 29.11.2026 nur An und Aus, Entscheidung des Entwicklers) unter Einstellungen › Aussehen,
        gespeichert als ho_glas nur auf dem Gerät; darstellung() liest ihn über glasName."""
        aussehen, darst = lesen("seiten/einstellungen_aussehen.js"), lesen("darstellung.js")
        self.assertIn('name: "glas"', aussehen)
        self.assertIn('[["an", "An"], ["aus", "Aus"]]', aussehen)
        self.assertIn('glasName(speicher.l("ho_glas", GLAS_VORGABE)) === "aus"', darst)

    def test_hintergrund_auswahl(self):
        """Auswahl „Hintergrund“ unter Einstellungen › Aussehen: ein Knopf je Hintergrund (HINTERGRUENDE) mit kleiner Vorschau, gespeichert als
        ho_hintergrund nur auf dem Gerät (nicht im Profil, nicht in der Synchronisierung)."""
        aussehen, darst = lesen("seiten/einstellungen_aussehen.js"), lesen("darstellung.js")
        self.assertIn('name: "hintergrund"', aussehen)
        self.assertIn("hg-probe", aussehen)
        self.assertIn('speicher.l("ho_hintergrund", HINTERGRUND_VORGABE)', darst)
        self.assertIn('HINTERGRUENDE = {verlauf: "Verlauf", aurora: "Aurora", uni: "Uni"}', darst)
        for datei in ("anlauf.js", "seiten/start.js", "seiten/einstellungen_module.js"):
            with self.subTest(datei=datei):
                self.assertNotIn("hintergrund", lesen(datei).lower())

    def test_hintergruende_im_css(self):
        """Jeder Hintergrund hat eine Variable --bg-<name> (auch für die Vorschau); außer Aurora (Vorgabe seit 03.12.2026) setzt jeder --bg-img über data-hintergrund.
        Der Druck bleibt schlicht hell (--bg-img:none!important). Kein Bild von außen (url), kein Dauer-Animieren, keine Filter."""
        css = alle_stile()
        for name in ("verlauf", "aurora", "uni"):
            with self.subTest(name=name):
                self.assertRegex(css, rf"--bg-{name}:[^;}}]*gradient")
        for name in ("verlauf", "uni"):
            with self.subTest(name=name):
                self.assertIn(f"[data-hintergrund={name}]{{--bg-img:var(--bg-{name})", css)
        self.assertIn("--bg-img:var(--bg-aurora);", css)
        self.assertNotIn("raster]", css)   # nur zwei neue Hintergründe (Entscheidung des Entwicklers 26.11.2026), kein „Raster“
        werte = "".join(re.findall(r"--bg-(?:verlauf|aurora|uni):([^;}]*)", css))
        for verboten in ("url(", "animation", "filter"):
            self.assertNotIn(verboten, werte)
        self.assertIn("--bg-img:none!important", css)

    def test_design_ohne_wahl(self):
        """Darstellung nur automatisch (Verschlankung 25.11.2026): keine Wahl Web/Handy mehr, ho_design wird weder gezeigt noch gelesen."""
        aussehen, darst = lesen("seiten/einstellungen_aussehen.js"), lesen("darstellung.js")
        self.assertNotIn('seg("design"', aussehen)
        self.assertNotIn("ho_design", aussehen + darst)

    @staticmethod
    def darstellung_lauf(faelle: list) -> list:
        """Lässt darstellung() in node je Fall [gespeicherte Werte, Kerne, weit] laufen (bricht beim ersten setProperty ab, danach kommt nur
        noch die Farbe) und liefert je Fall [data-design, data-glas, data-hintergrund]."""
        programm = """const fs = require("fs"), vm = require("vm");
          const lauf = ([werte, kerne, weit]) => {
            const wurzel = {dataset: {}, style: {setProperty() { throw "halt"; }}, removeAttribute(n) { delete this.dataset[n.slice(5)]; }};
            const body = {dataset: {}};
            const ctx = vm.createContext({window: {matchMedia: () => ({matches: weit, addEventListener() {}})}, navigator: {hardwareConcurrency: kerne, deviceMemory: 8},
              speicher: {l: (k, v) => werte[k] ?? v}, document: {body, documentElement: wurzel}, zeitSpalteAnpassen: () => {}});
            vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
            try { vm.runInContext("darstellung()", ctx); } catch (e) { if (e !== "halt") throw e; }
            return [body.dataset.design, wurzel.dataset.glas ?? null, wurzel.dataset.hintergrund ?? null];
          };
          console.log(JSON.stringify(JSON.parse(process.argv[2]).map(lauf)));"""
        lauf = subprocess.run([shutil.which("node"), "-e", programm, os.path.join(WEB, "darstellung.js"), json.dumps(faelle)],
                              capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(lauf.stdout)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_gespeicherte_wahl(self):
        """ho_glas wirkt (26.11.2026): „aus“ schaltet das Glas ab, „an“ lässt es an; „auto“ (bis 29.11.2026) gilt als An, auch auf einem schwachen Gerät.
        ho_design (vor dem 25.11.2026) wirkt weiter nicht: die Darstellung folgt nur der Fensterbreite (weitMq). Geprüft am Verhalten von darstellung()."""
        faelle = [[{"ho_glas": "aus"}, 16, True, ["web", "aus", None]], [{"ho_glas": "an"}, 2, True, ["web", None, None]],
                  [{"ho_glas": "auto"}, 2, True, ["web", None, None]], [{}, 16, True, ["web", None, None]],
                  [{"ho_design": "web"}, 16, False, ["handy", None, None]], [{"ho_design": "handy"}, 16, True, ["web", None, None]],
                  [{"ho_design": "unsinn", "ho_glas": "unsinn"}, 16, False, ["handy", None, None]]]
        self.assertEqual(self.darstellung_lauf([f[:3] for f in faelle]), [f[3] for f in faelle])

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_hintergrund_nur_mit_bekanntem_namen(self):
        """Hintergrund (26.11.2026): ab Werk „Aurora“ (seit 03.12.2026) ohne Attribut, die anderen setzen data-hintergrund an :root;
        ein unbekannter Wert (auch „toString“) fällt still auf Aurora zurück."""
        faelle = [[{}, None], [{"ho_hintergrund": "aurora"}, None], [{"ho_hintergrund": "verlauf"}, "verlauf"], [{"ho_hintergrund": "uni"}, "uni"],
                  [{"ho_hintergrund": "raster"}, None], [{"ho_hintergrund": "unsinn"}, None], [{"ho_hintergrund": "toString"}, None]]
        self.assertEqual([r[2] for r in self.darstellung_lauf([[f[0], 16, False] for f in faelle])], [f[1] for f in faelle])

    def test_klammern_ausgeglichen(self):
        """Jedes Stylesheet schließt jede Klammer genau einmal: eine überzählige „}“ verschluckt still die nächste Regel (so fiel einmal der Glas-Rückfall weg)."""
        for name in lesen("index.html").split('rel="stylesheet" href="')[1:]:
            datei = name.split('"')[0]
            with self.subTest(datei=datei):
                tiefe, tiefste = 0, 0
                for zeichen in KOMMENTAR.sub("", lesen(datei)):
                    tiefe += {"{": 1, "}": -1}.get(zeichen, 0)
                    tiefste = min(tiefste, tiefe)
                self.assertEqual((tiefe, tiefste), (0, 0))

    def test_kein_fixed_hintergrund(self):
        """F-K1: kein background-attachment:fixed (es ruckelt am Handy und verträgt sich nicht mit dem Glas)."""
        self.assertNotIn("background-attachment:fixed", alle_stile())

    def test_kachel_ohne_knopf_im_link(self):
        """F-KZ3: Die klickbare Kachel ist ein div mit Link über die ganze Fläche (::after), nie ein Link mit Knopf darin (Schutz: seit Runde 2.2 erfüllt)."""
        js = lesen("app.js")
        self.assertNotIn('<a class="card kachel', js)
        self.assertIn('class="card kachel klickbar', js)
        self.assertIn('class="kachel-link"', js)
        self.assertIn('.kachel-link::after{content:"";position:absolute;inset:0', alle_stile())

    def test_bewegung_reduziert_ohne_heben(self):
        """F-BW2: Bei reduzierter Bewegung heben sich die Kacheln nicht (transform:none); es gibt nur eine allgemeine Regel, die die Dauer kürzt."""
        css = alle_stile()
        reduziert = "".join(bloecke(css, "@media(prefers-reduced-motion:reduce)"))
        self.assertIn(norm(BEWEGT) + ":is(:hover,:focus-visible,:active){transform:none}", reduziert)
        self.assertEqual(len(re.findall(r"\*,\*::before,\*::after\{[^}]*transition-duration:\.01ms", css)), 1)

    def test_bewegung_gleiche_auswahl(self):
        """Die Auswahl der bewegten Elemente ist in allen Regeln dieselbe (vier Auswahlen), damit keine hinterherhinkt."""
        css = alle_stile()
        listen = set(re.findall(r":is\(([^()]*?(?:\([^()]*\)[^()]*?)*)\)(?::is\(:hover|:hover|:focus-visible|:active|\{)", css))
        gemeint = {a for a in listen if ".kachel.klickbar" in a}
        self.assertEqual(gemeint, {norm(BEWEGT)[4:-1]}, "die :is(…)-Listen der Bewegung sind nicht gleich")
        self.assertGreaterEqual(css.count(norm(BEWEGT)), 5)

    def test_bewegung_nur_transform_und_opacity(self):
        """F-BW1: Die Kacheln bewegen sich nur über transform und box-shadow, Farbe und opacity; nie Breite, Höhe oder Lage."""
        css = alle_stile()
        uebergang = re.search(re.escape(norm(BEWEGT)) + r"\{transition:([^;}]*)", css)
        self.assertIsNotNone(uebergang, "Übergang der Kacheln fehlt")
        eigenschaften = set(re.findall(r"(?:^|,)([a-z-]+?)(?=var\(|\d)", uebergang.group(1)))      # normalisiert: „transformvar(--dauer-2)var(--kurve),…“
        self.assertIn("transform", eigenschaften)
        self.assertLessEqual(eigenschaften, {"transform", "box-shadow", "background-color", "opacity"})

    def test_heben_nur_mit_maus(self):
        """F-BW1: Das Heben beim Daraufzeigen steht in @media (hover:hover), damit am Handy nach dem Antippen nichts oben hängen bleibt."""
        css = alle_stile()
        offen = [m.start() for m in re.finditer(re.escape(norm(BEWEGT)) + r":hover\{transform", css)]
        self.assertTrue(offen, "Heben beim Daraufzeigen fehlt")
        for stelle in offen:
            self.assertTrue(any(k.startswith("@media(hover:hover)") for k in offene_at_regeln(css, stelle)))

    def test_fokus_mit_acc_ui(self):
        """F-FO1: Fokusringe, Ränder und Schalter in der Grundlage und den Bausteinen nehmen --acc-ui, nie das rohe --acc (11 von 14 Farben haben hell unter 3:1)."""
        css = TOENUNG.sub("", KOMMENTAR.sub("", "\n".join(lesen(n) for n in ("grundlage.css", *sorted(os.path.relpath(p, WEB).replace(os.sep, "/") for p in glob.glob(os.path.join(WEB, "bausteine", "*.css")))))))
        self.assertEqual(BAND_ACC.findall(css), [])
        self.assertIn("outline:var(--fokus-ring)", norm(css))

    def seiten_ohne_roh_acc(self, namen):
        """Fundstellen, an denen die Seiten das rohe --acc als Umriss, Rand, Ring oder Fortschritt nehmen (Tönungen ausgenommen)."""
        return BAND_ACC.findall(TOENUNG.sub("", seiten_css(namen)))

    def test_seiten_a_nutzen_acc_ui(self):
        """F-FO1 für Übersicht, Tag, Woche, Monat: Umriss, Rand, Ring und Fortschritt nehmen --acc-ui."""
        self.assertEqual(self.seiten_ohne_roh_acc(SEITEN_A), [])

    def test_seiten_b_nutzen_acc_ui(self):
        """F-FO1 für Spielraum, Jahr, Urlaub, Krank, Sondertage: heute ohne Fund (Schutz, damit D2b keinen einbaut)."""
        self.assertEqual(self.seiten_ohne_roh_acc(SEITEN_B), [])

    def test_seiten_c_nutzen_acc_ui(self):
        """F-FO1 für Auswertung, Daten, Einstellungen, Hilfe: Umriss, Rand, Ring und Fortschritt nehmen --acc-ui."""
        self.assertEqual(self.seiten_ohne_roh_acc(SEITEN_C), [])

    def test_datumsfeld_ios_mittig(self):
        """Meldung iPhone 22.11.2026: iOS-Safari setzt das Datum oben ins Feld. Der Wertkasten nimmt die volle Zeilenhöhe des Felds (Höhe ohne Rahmen),
        damit der Text senkrecht mittig steht; Chrome nutzt den Kasten nicht. Felder mit eigener Höhe (.modus) ziehen die Zeilenhöhe mit."""
        grund = norm(KOMMENTAR.sub("", lesen("grundlage.css")))
        wert = "input[type=date]::-webkit-date-and-time-value,input[type=time]::-webkit-date-and-time-value{"
        self.assertIn(wert, grund)
        regel = grund.split(wert, 1)[1].split("}", 1)[0]
        self.assertIn("line-height:calc(var(--h)-2px)", regel)
        self.assertIn("min-height:0", regel)
        self.assertNotIn("22px", regel)
        einst = norm(KOMMENTAR.sub("", lesen("seiten/einstellungen.css")))
        self.assertIn(norm(".modus input[type=date],.modus input[type=date]::-webkit-date-and-time-value{line-height:calc(var(--h) - 12px)"), einst)
        self.assertNotIn("#pl-von::-webkit-date-and-time-value", lesen("seiten/urlaub.css"))   # steht jetzt allgemein in der Grundlage

    def test_feldrand_3_zu_1(self):
        """F-E1: Felder, Stepper und Auswahlfelder haben den Rand --feld-rand (3:1), nie border:0 am Handy; hell rgba(60,60,67,.6), dunkel rgba(255,255,255,.4)."""
        css = alle_stile()
        for kopf in ("input,select", "body[data-design]input,body[data-design]select", ".stepper"):
            with self.subTest(regel=kopf):
                self.assertTrue(any("var(--feld-rand)" in b for b in bloecke(css, kopf)), f"{kopf} ohne var(--feld-rand)")
        self.assertEqual(re.findall(r"body\[data-design=handy\]input[^{}]*\{[^{}]*border:0", css), [])
        self.assertIn("--feld-rand:rgba(60,60,67,.6)", css)
        self.assertIn("--feld-rand:rgba(255,255,255,.4)", css)

    def test_akzent_ui_gesetzt(self):
        """F-AK2: darstellung() setzt --acc-ui, akzentBedien rechnet es; die Konstanten stehen im Quelltext (der Gleichheits-Test steht in test_akzentfarben.py)."""
        js = lesen("darstellung.js")
        self.assertIn('setProperty("--acc-ui"', js)
        self.assertRegex(js, r"function akzentBedien\(|const akzentBedien\s*=")
        for name in ("AKZENT_BEZUG", "AKZENT_ZIEL", "BEDIEN_ZIEL"):
            self.assertRegex(js, rf"\b{name}\s*=")

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_fehler_nennt_und_findet_das_feld(self):
        """UX-Prüfung 05.12.2026 Punkt 6: Eine Meldung ohne Feld („Ungültige Zeit …“) bekommt den Namen des Feldes davor (im Block mit dessen Namen),
        nennt sie ihn schon, bleibt sie; den Block nennt sie nur in der Liste mehrerer Blöcke (#e-liste), im Eintrag-Blatt mit einem Block nicht (Nachprüfung Runde 2); zeitFeldFalsch findet nach einer Ablehnung das erste Feld, dessen Zeit sich nicht lesen lässt (845 schon, 26:00 nur in einem Gehen-Feld wie
        im Kern, 25:30 in Kommen nicht; eine Pause „50“ sind 50 Minuten, Dauerfelder mit data-zeit="dauer" nach dauerNorm). Der Name ist nur der Text der Beschriftung ohne Zusatz in <small> („Ende“, nicht „Ende (jetzt vorbelegt)“)."""
        programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
          vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: (s, v) => v}; const document = {};`
            + fs.readFileSync(process.argv[1], "utf8") + fs.readFileSync(process.argv[2], "utf8") + `
          const feld = (name, gruppe, value = "", id = "", liste = true, zusatz = "") => ({value, id, dataset: {zeit: /pause|e-ho/.test(id) ? "dauer" : "uhr"}, labels: [{textContent: " " + name + " " + zusatz,
              childNodes: [{nodeType: 3, textContent: " " + name + " "}, ...(zusatz ? [{nodeType: 1, textContent: zusatz}] : [])]}], getAttribute: () => null,
            closest: s => !gruppe ? null : s.includes("role=group") ? {getAttribute: () => gruppe} : s === "#e-liste" && liste ? {} : null});
          const wurzel = (werte, id = "") => ({querySelectorAll: () => werte.map(v => feld("F" + v, "", v, id))});
          this.e = [feldName(feld("Stunden HO")), feldName(feld("Kommen", "Block 2")),
            mitFeldName(feld("Stunden HO"), "Ungültige Zeit"), mitFeldName(feld("Kommen"), "Kommen und Gehen fehlen"),
            zeitFeldFalsch(wurzel(["08:00", "", "25:99", "abc"]), "input")?.value, zeitFeldFalsch(wurzel(["845", "7"]), "input"),
            ["e-gehen", "e-hb", "e-db", "e-b1-gehen"].map(id => zeitFeldFalsch(wurzel(["26:00"], id), "input")),
            ["e-kommen", "e-hv", "e-ho", "e-b1-kommen"].map(id => zeitFeldFalsch(wurzel(["25:30"], id), "input")?.id),
            zeitFeldFalsch({querySelectorAll: () => [feld("Pause", "", "50", "e-pause"), feld("Gehen", "", "50", "e-gehen")]}, "input")?.id,
            mitFeldName(feld("Kommen", "Block 1", "", "ei-b0-kommen", false), "Ungültige Zeit (erlaubt: 00:00 bis 23:59, Format hh:mm)"),
            mitFeldName(feld("Ende", "", "25:00", "s-ende", false, "(jetzt vorbelegt)"), "Ungültige Zeit")];`, ctx);
          console.log(JSON.stringify(ctx.e));"""
        lauf = subprocess.run([shutil.which("node"), "-e", programm, os.path.join(WEB, "darstellung.js"), os.path.join(WEB, "bausteine", "dauer.js")],
                              capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(lauf.stdout), ["Stunden HO", "Block 2, Kommen", "Stunden HO: Ungültige Zeit", "Kommen und Gehen fehlen", "25:99", None,
                                                       [None] * 4, ["e-kommen", "e-hv", "e-ho", "e-b1-kommen"], "e-gehen",
                                                       "Kommen: Ungültige Zeit (erlaubt: 00:00 bis 23:59, Format hh:mm)", "Ende: Ungültige Zeit"])

    def test_stempeluhr_nennt_das_zeitfeld(self):
        """UX-Prüfung 05.12.2026 Punkt 6 (Nachprüfung Runde 3): Die Blätter der Stempeluhr nennen bei einer abgelehnten Zeit das Feld wie das Tagesblatt.
        Jede Meldung des Dienstes in #s-fehler gibt STEMPEL_ZEITFELDER mit, und die Liste kennt Beginn, Ende, Pause, „Gehen um“ und „Beginn korrigieren“
        (Nacharbeit Runde 3: mit {feld} fehlte dort die Kurzform)."""
        js = lesen("stempeluhr.js")
        felder = re.search(r'const STEMPEL_ZEITFELDER = "([^"]+)"', js)
        self.assertIsNotNone(felder, "STEMPEL_ZEITFELDER fehlt")
        self.assertEqual(set(felder.group(1).split(", ")), {"#s-beginn", "#s-ende", "#s-pause", "#gv-ende", "#bk-beginn"})
        aufrufe = re.findall(r'formFehler\(\$\("#s-fehler"\), e\.message[^;]*\)', js)
        self.assertGreaterEqual(len(aufrufe), 6)
        self.assertEqual([a for a in aufrufe if "zeitfelder: STEMPEL_ZEITFELDER}" not in a], [])
        self.assertIn('{feld: $("#bk-beginn"), zeitfelder: STEMPEL_ZEITFELDER}', js)          # Fokus bleibt im Feld, auch bei anderen Meldungen
        darst = lesen("darstellung.js")                                                     # mit feld und zeitfelder gilt beides
        self.assertIn("zeitfeld = !treffer && zeitfelder && text.startsWith(ZEIT_UNGUELTIG_ANFANG)", darst)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_schalter_rolle_und_trefferflaeche(self):
        """UX-Prüfung 05.12.2026 Punkt 5: beschriften gibt jedem Schalter einer Zeile role=switch (den Zustand meldet das Kästchen selbst, kein aria-checked);
        die Trefferfläche reicht ober- und unterhalb des 32 px hohen Schalters je 6 px weiter (44 px); die ganze Zeile schaltet (anlauf.js)."""
        programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
          vm.runInContext(`const window = {matchMedia: () => ({matches: false, addEventListener() {}})}; const speicher = {l: (s, v) => v};
            const NodeFilter = {SHOW_TEXT: 4}; const document = {createTreeWalker: () => ({nextNode: () => null})};` + fs.readFileSync(process.argv[1], "utf8") + `
          const s = {a: {}, setAttribute(k, v) { this.a[k] = v; }};
          beschriften({querySelectorAll: sel => sel === SCHALTER ? [s] : []}); this.e = [SCHALTER, s.a];`, ctx);
          console.log(JSON.stringify(ctx.e));"""
        lauf = subprocess.run([shutil.which("node"), "-e", programm, os.path.join(WEB, "darstellung.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(lauf.stdout), [".zeile > input[type=checkbox]", {"role": "switch"}])
        self.assertIn(".zeile>input[type=checkbox]::before{content:\"\";position:absolute;inset:-6px -2px}", lesen("grundlage.css"))
        self.assertNotIn("body[data-design=handy] .zeile>input[type=checkbox]::before", lesen("grundlage.css"))   # eine Regel für beide Darstellungen
        self.assertIn("schalterZeileTippen", lesen("anlauf.js"))

    def test_zeilen_mit_eigenem_inhalt_schalten_nur_am_schalter(self):
        """Nachprüfung 06.12.2026: Wo die Zeile mehr ist als ein Schalter (Profil mit Namen, Kachel mit Pfeilen), schaltet nur der Schalter selbst
        (Klasse nur-schalter); ein Tipp auf den Namen oder die Lücke neben den Pfeilen blendet nichts aus."""
        self.assertRegex(lesen("anlauf.js"), r'closest\?\.\("\.zeile:not\(\.nur-schalter\)"\)')
        self.assertIn(".zeile:not(.nur-schalter):has(>input[type=checkbox]:not(:disabled)){cursor:pointer}", lesen("grundlage.css"))
        self.assertIn('<div class="zeile nur-schalter"><span><b>${esc(x.name)}</b>', lesen("seiten/einstellungen_module.js"))
        self.assertIn('<li class="zeile nur-schalter" data-kachel="${k.id}">${GRIFF}<span>${esc(k.name)}</span>', lesen("seiten/einstellungen_aussehen.js"))   # Griff davor seit D9

    def test_farbe_vorgabe_auto(self):
        """Entscheidung des Entwicklers 05.12.2026 (vorher dunkel, Wunsch 22.11.2026): Ohne gespeicherte Wahl folgt die App dem System (FARBE_VORGABE);
        die Vorgabe steht nur in der Konstante."""
        for datei in sorted(glob.glob(os.path.join(WEB, "**", "*.js"), recursive=True)):
            with open(datei, encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r'"ho_farbe", "(dunkel|auto|hell)"', os.path.relpath(datei, WEB))
        self.assertIn('const FARBE_VORGABE = "auto"', lesen("app.js"))

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_ohne_wahl_folgt_dem_system(self):
        """Ohne gespeicherte Wahl ist die App hell bei hellem und dunkel bei dunklem System; eine gespeicherte Wahl (hell, auto, dunkel) bleibt."""
        programm = """const fs = require("fs"), vm = require("vm"); const ctx = vm.createContext({});
          vm.runInContext(`let wahl = "", system = false; const window = {matchMedia: () => ({matches: system, addEventListener() {}})};
            const speicher = {l: (s, v) => wahl || v}; const document = {};` + fs.readFileSync(process.argv[1], "utf8") + `
this.g = ([w, s]) => { wahl = w; system = s; return istDunkel(); };`, ctx);
          console.log(JSON.stringify(JSON.parse(process.argv[2]).map(w => ctx.g(w))));"""
        faelle = [[["", False], False], [["", True], True], [["hell", True], False], [["auto", False], False], [["dunkel", False], True]]
        pfad = os.path.join(WEB, "darstellung.js")
        lauf = subprocess.run([shutil.which("node"), "-e", programm, pfad, json.dumps([f[0] for f in faelle])], capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(lauf.stdout), [f[1] for f in faelle])

    def test_start_folgt_dem_system_ohne_blitz(self):
        """Vor dem ersten darstellung() gilt schon das System: html ohne data-theme (browserpruefung.js setzt es im Kopf nach dem System), iOS-Startbilder je hell und
        dunkel, Desktop-Ladeseite, Starttafel der Web-App und Android-Fenster (values, values-night) hell oder dunkel wie das System. Die Statusleiste (meta theme-color) folgt
        ebenso dem System, bis darstellung() beide auf die gewählte Grundfarbe setzt. Das Manifest kennt nur eine Grundfarbe: dunkel bleibt (auch theme_color) (kurzes Startbild der installierten Web-App unter Android, die Android-App hat ihr eigenes Fenster)."""
        html = lesen("index.html")
        self.assertIn('<html lang="de">', html)
        manifest = json.loads(lesen("manifest.webmanifest"))
        self.assertEqual(manifest["background_color"], "#050608")
        self.assertEqual(manifest["theme_color"], manifest["background_color"])   # Nachprüfung Runde 2: Titelleiste nicht mehr im Akzent
        self.assertEqual(re.findall(r'<meta name="theme-color"[^>]*>', html),
                         ['<meta name="theme-color" media="(prefers-color-scheme: light)" content="#f2f3f7">',
                          '<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#050608">'])
        self.assertIn('document.querySelectorAll("meta[name=theme-color]").forEach(', lesen("darstellung.js"))   # beide folgen danach der Wahl
        bilder = re.findall(r'<link rel="apple-touch-startup-image" media="[^"]+ and \(prefers-color-scheme: (light|dark)\)" href="([^"]+)">', html)
        self.assertEqual(len(bilder), 26)
        for modus, datei in bilder:
            self.assertEqual(datei.endswith("-dunkel.png"), modus == "dark", datei)
            self.assertTrue(os.path.isfile(os.path.join(WEB, datei)), datei)
        import desktop
        self.assertIn("color-scheme:light dark}", desktop.LADESEITE)
        with open(os.path.join(WEB, "..", "..", "mobil", "web", "start.css"), encoding="utf-8") as f:
            start = f.read()
        self.assertIn("@media (prefers-color-scheme: light)", start)          # Starttafel der Web-App, solange der Rechenkern lädt
        bg = re.search(r"--bg:(#[0-9a-f]{6});", lesen("grundlage.css")).group(1)  # heller Satz steht zuerst
        self.assertIn(f"#start {{ background: {bg};", start)
        with open(os.path.join(WEB, "..", "..", "werkzeuge", "bauen", "symbole_bauen.py"), encoding="utf-8") as f:
            hell = re.search(r"^HELL, DUNKEL = \((\d+), (\d+), (\d+)\)", f.read(), re.M).groups()
        self.assertEqual("#%02x%02x%02x" % tuple(map(int, hell)), bg)            # helle Startbilder in derselben Grundfarbe
        res = os.path.join(WEB, "..", "..", "mobil", "android", "app", "src", "main", "res")
        with open(os.path.join(res, "..", "AndroidManifest.xml"), encoding="utf-8") as f:
            self.assertIn('android:theme="@style/Fenster"', f.read())
        for ordner, eltern, licht in (("values", "Theme.Material.Light.NoActionBar", "true"), ("values-night", "Theme.Material.NoActionBar", "false")):
            with open(os.path.join(res, ordner, "fenster.xml"), encoding="utf-8") as f:
                stil = f.read()
            self.assertIn(f'parent="android:{eltern}"', stil)
            self.assertIn(f'<item name="android:windowLightStatusBar">{licht}</item>', stil)
            self.assertIn('<item name="android:statusBarColor">@color/fenster_grund</item>', stil)   # Android 7 bis 14: sonst Grau aus colorPrimaryDark
        with open(os.path.join(res, "values-night", "fenster.xml"), encoding="utf-8") as f:
            self.assertIn('<item name="android:navigationBarColor">@color/fenster_grund</item>', f.read())

    def test_systemwechsel_zeichnet_neu(self):
        """F-AK3: Wechselt das System zwischen Hell und Dunkel, rechnet die App bei „Automatisch“ die Farben neu und zeichnet die Seite neu."""
        js = lesen("app.js")
        m = re.search(r'prefers-color-scheme: dark\)"\)\.addEventListener\("change",(.*?)\);\n', js, re.S)
        self.assertIsNotNone(m, "Beobachter für den Systemwechsel fehlt")
        for aufruf in ("darstellung();", "seitenCacheLeeren();", "zeigen();"):
            self.assertIn(aufruf, m.group(1))

    def test_druck_hell(self):
        """3.16: Genau ein @media print; es erzwingt den hellen Satz mit !important und blendet Reiter, Kopf-Symbole, Meldung und Rückgängig aus."""
        css = alle_stile()
        druck = bloecke(css, "@mediaprint")
        self.assertEqual(len(druck), 1, "genau ein @media print")
        for var in ("--bg", "--card", "--card-fest", "--pop", "--sh", "--sh-hoch", "--glanz", "--glas"):
            self.assertRegex(druck[0], rf"{re.escape(var)}:[^;}}]*!important", var)
        for text in ("--bg-img:none!important", "--glas-karte:none!important", "--acc-fg:var(--tx)!important", "--acc-ui:#000!important"):
            self.assertIn(text, druck[0])
        for wahl in ("#reiter", ".kopfleiste>:not(.titel-allein)", "#toast", "#rueck"):
            self.assertIn(wahl, druck[0])
        self.assertIn(",.schnell,", druck[0])
        for wahl in (".kopf>button", ".kopf-rechts", ".demo-bandbutton", ".demo-band.btn"):   # Monats-Navigation und „Demo beenden“: auf Papier ohne Nutzen (bloecke entfernt Leerzeichen)
            self.assertIn(wahl, druck[0])          # Knopfreihen (Monats-PDF, Jahres-PDF, Bearbeiten) gehören nicht aufs Papier (Druckbild 26.11.2026)

    def test_druckbild_monat(self):
        """Druckbild Monat (30.11.2026, A4 aus Chrome): Die Links im Fuß kamen allein auf eine dritte Seite, die Farbpunkte der Legende fehlten
        ohne Hintergrundgrafik, und der Umschalter Raster/Liste stand auf dem Papier."""
        druck = bloecke(alle_stile(), "@mediaprint")[0]
        self.assertIn(".fuss-zwei", druck)
        self.assertRegex(druck, r"\.fuss\{[^}]*padding-bottom:0!important")     # Platz für die Leiste unten (--nav-platz) schob eine leere Seite nach
        self.assertIn("main{padding-bottom:0!important}", druck)          # ebenso der Innenrand unten von main (Web 56 px)
        # Farbflächen mit Aussage (Legende, Monatssäulen Jahr, Wochenbalken) druckt Chrome ohne „Hintergrundgrafiken“ sonst nicht
        farbe = re.search(r"([^{}]*)\{-webkit-print-color-adjust:exact;print-color-adjust:exact\}", druck)
        self.assertIsNotNone(farbe)
        self.assertEqual(set(farbe.group(1).split(",")), {"i.p", ".balkeni", ".wz", ".wzi", ".wz-marke::before", ".pl-t"})   # .pl-t: Leiste der Pausen (05.12.2026); Strich der Marke in ::before (10.12.2026)
        self.assertIn('klasse: "segmitte keindruck"', lesen("seiten/monat.js"))
        self.assertIn('klasse: "segmitte keindruck"', lesen("seiten/urlaub.js"))

    def test_druckbild_monatsnachweis(self):
        """Druckbild Monatsnachweis (30.11.2026): Gedruckt wird die Vorschau; die Karten mit Schaltern und Eingaben (Monatsnachweis, Unterschrift)
        füllten Seite 1, die Vorschau begann erst auf Seite 2."""
        js = lesen("seiten/monatsnachweis.js")
        self.assertIn('<section class="card keindruck" aria-labelledby="mn-u-titel">', js)
        self.assertIn('<section class="card keindruck" aria-labelledby="mn-titel">', js)
        self.assertIn('<section class="card" aria-labelledby="mn-vorschau">', js)

    def test_druck_ohne_update_leiste(self):
        """Druckbild Firefox (30.11.2026): Die feste Leiste der Web-App („Das Update der App …“, #neu-leiste) stand auf jeder Seite und verdeckte Tabellenzeilen."""
        with open(os.path.join(WEB, "..", "..", "mobil", "web", "start.css"), encoding="utf-8") as f:
            self.assertIn("@mediaprint{#neu-leiste{display:none}}", norm(f.read()))

    def test_druck_ohne_feste_bedienteile(self):
        """Druck-Messung 30.11.2026 (pruef_design, Art druckbild): Der Sprunglink (#sprung) ist fest positioniert und stünde auf jeder Seite über dem Inhalt.
        Ein offenes Blatt (#blatt) bleibt: Wer bei offenem Dialog druckt, will ihn sehen (die Messung nimmt Dialoge aus)."""
        ausblenden = re.search(r"([^{}]*)\{display:none!important\}", bloecke(alle_stile(), "@mediaprint")[0]).group(1).split(",")
        self.assertIn("#sprung", ausblenden)

    def test_druck_karten_brechen_zwischen_zeilen(self):
        """Druckbild 30.11.2026: break-inside:avoid auf ganzen Karten schob hohe Karten (Vorschau Monatsnachweis) ganz auf die nächste Seite und erzeugte in
        Chrome leere Schlussseiten (Urlaub ab rund 50 px mehr Inhalt, obwohl Platz frei war). Karten brechen nur zwischen ihren Zeilen; Zeilen ohne
        Tabelle bleiben ganz, Überschriften bleiben bei ihrem Inhalt."""
        druck = bloecke(alle_stile(), "@mediaprint")[0]
        self.assertIn(".card{break-inside:auto;", druck)
        self.assertNotIn(".card{break-inside:avoid", druck)
        self.assertIn(".card>:not(table,:has(table)){break-inside:avoid}", druck)
        self.assertIn(".card>h2{break-after:avoid}", druck)

    def test_druck_ohne_rand_der_seitenleiste(self):
        """Druckbild 30.11.2026: Der Schatten von #huelle zeichnet im Web-Design den Rand zur Seitenleiste. Die Leiste fehlt im Druck, der Rand
        blieb aber als dünne graue Linie links auf jedem Blatt (Firefox)."""
        druck = bloecke(alle_stile(), "@mediaprint")[0]
        self.assertIn("#huelle{box-shadow:none!important}", druck)

    def test_schrift_nur_vom_system(self):
        """F-G4: kein @font-face, kein @import, kein url(http…) in den Stilen (nur Systemschrift, nichts von fremden Adressen)."""
        css = lesen("style.css")
        for verboten in ("@font-face", "@import", "url(http", "url('http", 'url("http'):
            self.assertNotIn(verboten, css)

    def test_marke_mit_abstand_zur_navigation(self):
        """F-SL1: Die Marke lässt mindestens 12 px Abstand darunter (seit Plan 09.12.2026 zur Navigation, die Schnell-Symbole stehen im Kopf)."""
        self.assertIn("margin-bottom:round(up,clamp(12px", alle_stile())   # ganze Pixel (02.12.2026)

    def test_status_nie_nur_farbe(self):
        """F-KZ2: Eine Warnung der Übersicht trägt Text oder Symbol im Inhalt, nicht als ::before nur in der Farbe; Zu-tun-Einträge und Chips haben sym( oder Text."""
        css = seiten_css(("start",))
        self.assertNotIn('.dash .warn::before{content:"⚠', css)
        self.assertNotIn("WARN_ZEICHEN", lesen("seiten/start.js"))             # die Warnkarte entfiel 29.11.2026; die Quote-Ampeln zeigen Zeichen und Wort
        self.assertRegex(lesen("bausteine/quote_ampel.js"), r'zeichen: QA_SVG\(.*wort: "Nicht zu halten"')

    def test_neue_arten_als_ring(self):
        """F-F3, F-F4: Sonderurlaub und Kind krank sind Ringe (nicht nur Farbe), der Familientag hat einen eigenen Punkt."""
        css = alle_stile()
        for art in ("a-sonderurlaub_tag", "a-kind_krank"):
            self.assertRegex(css, rf"i\.p\.{art}\{{[^}}]*box-shadow:inset")
        self.assertIn("i.p.a-familientag{background:var(--c-fam)}", css)

    def test_zahl_am_symbol(self):
        """3.17: Die Zahl am Symbol der Leiste hat feste rote Fläche (--zahl-grund #c92a2a) mit weißer Schrift in beiden Modi."""
        css = alle_stile()
        regeln = bloecke(css, ":is(#nav,#seitennav).zahl")
        self.assertTrue(any("background:var(--zahl-grund)" in b and "color:#fff" in b for b in regeln), "Regel :is(#nav,#seitennav) .zahl mit --zahl-grund und weißer Schrift fehlt")
        self.assertIn("--zahl-grund:#c92a2a", css)

    def test_reiter_aussehen(self):
        """3.6: Der Reiter ist 44 px hoch und füllt die Leiste; der gewählte hat aria-selected; die Klasse heißt #reiter, nicht .reiter."""
        css = alle_stile()
        regel = "".join(bloecke(css, "#reiter[role=tab]"))
        self.assertIn("min-height:44px", regel)
        self.assertIn(norm("flex:1 1 auto"), regel)
        self.assertIn("#reiter[role=tab][aria-selected=true]{", css)
        self.assertEqual(bloecke(css, ".reiter"), [])

    def test_tableiste_kurznamen(self):
        """F-NV1: Bis 375 px zeigt die Tableiste die Kurznamen (.nav-kurz), darüber nur die langen; die Verknüpfung hat einen aria-label.
        Bis 21.11.2026 erst unter 360 px: bei 375 px brauchten „Homeoffice“ und „Abwesenheit“ 140 px, die Hälfte hatte 139,6 px (Auftrag)."""
        self.assertIn("const BEREICH_KURZ", lesen("app.js"))
        self.assertIn(".nav-kurz{display:none}@media(max-width:375px)", alle_stile())
        self.assertIn('class="nav-kurz" aria-', lesen("app.js"))


class DesignD4Leiste(unittest.TestCase):
    """Funde aus dem Bilder-Ansehen von Runde 2.8 D4 an Grundlage und Leisten (gemessen mit Chrome, siehe Rückgabe d4ui-a); die Messung
    selbst gehört in doku/design_pruefung.js, hier steht die Regel, die den Fund verhindert."""

    def test_zahl_an_der_symbolecke_web(self):
        """Web: Die Zahl hing mitten auf dem Symbol und stieß an den Text (0 px, zweistellig -5 px). Sie endet jetzt 6 px hinter dem Symbol und
        wächst nach links (translateX(-100%)), sitzt über dessen oberem Rand; Symbolgröße und Lage hängen an derselben Variable --symbol."""
        css = alle_stile()
        regel = "".join(bloecke(css, "#seitennav.zahl"))
        self.assertIn("transform:translateX(-100%)", regel)
        self.assertIn("left:calc(var(--nav-polster)+var(--symbol)+8px)", regel)
        self.assertIn("width:var(--symbol);height:var(--symbol)", "".join(bloecke(css, "#seitennav:is(a,button)svg")))

    def test_keine_gruppen_ueberschrift_in_der_seitenleiste(self):
        """„Person“ und „App“ standen ungestylt (groß, ohne Abstand) in der Seitenleiste: Die Regel .gruppe ist mit F-S1 (Runde 2.8) entfallen,
        Gruppen-Überschriften gibt es dort nicht mehr; „Abmelden (Name)“ und „App beenden“ erklären sich selbst."""
        self.assertNotIn('class="gruppe"', lesen("app.js"))
        self.assertEqual(bloecke(alle_stile(), ".gruppe"), [])

    def test_linkfarbe_im_fliesstext(self):
        """Links im Fließtext hatten Browser-Blau bzw. Lavendel; sie nehmen die Akzentschrift (--acc-fg, 4,5:1 für alle 6 Farben, test_akzentfarben)."""
        self.assertIn("color:var(--acc-fg", "".join(bloecke(alle_stile(), "a")))

    def test_tableiste_innenabstand(self):
        """Handy: „Abwesenheit“ in der aktiven Pille lag am Rand (2 px, bei 375 px ragte sie 1 px, bei 130 % Schrift 4 px hinaus). Jede Beschriftung hat 5 px
        Innenabstand, und kein Eintrag wird schmaler als sein Inhalt (die anderen geben Platz ab)."""
        css = alle_stile()
        self.assertIn("padding:7px5px6px", "".join(bloecke(css, "#nava")))
        self.assertIn("min-width:max-content", "".join(bloecke(css, "#nava")))

    def test_tagblatt_knoepfe_fuellen_jede_reihe(self):
        """Karte „Art des Tages“ (26.11.2026): Homeoffice, Büro, Krank und „Mehr“ füllen jede Reihe (vier: 2+2, drei: 2+1 ohne Lücke), mit 44 px Tippfläche;
        der gewählte Knopf trägt den Rahmen des gewählten Tags (nicht nur Farbe), auch im Windows-Kontrastmodus."""
        css = alle_stile()
        self.assertIn("display:flex;flex-wrap:wrap", "".join(bloecke(css, ".schnellwahl")))
        knopf = "".join(bloecke(css, ".schnellwahlbutton"))
        for teil in ("flex:11120px", "min-height:44px"):
            self.assertIn(teil, knopf)
        self.assertIn("box-shadow:inset0002pxvar(--acc-ui)", "".join(bloecke(css, ".schnellwahlbutton[aria-pressed=true]")))
        self.assertIn(".schnellwahl>[aria-pressed=true]", css.replace(" ", ""))

    def test_lizenz_liste_ohne_ueberlauf(self):
        """Hilfe, Lizenzen (22.11.2026): Die Übersicht ist eine Liste statt Rohtext; lange Namen brechen um, der Knopf „Lizenztext“ ist 44 px hoch."""
        css = norm(seiten_css(["hilfe"]))
        self.assertIn("overflow-wrap:anywhere", "".join(bloecke(css, ".lizenz-teil")))
        self.assertIn("min-height:44px", "".join(bloecke(css, "button.lizenz-knopf")))
        self.assertNotIn(".lizenz-dateien", css)
        # Lizenzblatt am Rechner 760 px breit: bei 768 px Fenster blieben 4 px Rand, es hält jetzt 16 px je Seite
        self.assertIn("max-width:min(760px,calc(100vw-32px))", "".join(bloecke(css, "body[data-design=web]#blatt.inh:has(.lizenz-text)")))

    def test_auswahlfeld_zeigt_den_ganzen_eintrag(self):
        """Design-Prüfung 22.11.2026 („Auswahlfeld zu schmal“, Web 360 bis 390 px): Neben der Seitenleiste blieben nach 24 px Innenabstand der Karte
        222 px, „Mecklenburg-Vorpommern“ braucht 242. Bis 699 px 12 px Innenabstand wie der Rand der Seite. Die Monatswahl neben „Heute“ wird nie
        schmaler als ihr längster Eintrag (min-width:auto), „Heute“ rückt sonst in die nächste Zeile."""
        css = norm(alle_stile())
        # seit 25.11.2026 Web erst ab 900 px (Verschlankung): die Regel für Web bis 699 px gilt nur noch im Druck
        self.assertIn("@mediaprintand(max-width:699px){body[data-design=web]{--karte-innen:var(--a-3);--kachel-innen:var(--a-3)}", css)

        self.assertIn("flex-wrap:wrap", "".join(bloecke(css, ".feld-heute")))
        self.assertIn("flex:11auto;width:auto;max-width:100%", "".join(bloecke(css, ".feld-heute>select")))
        self.assertNotIn(".feld-heute>select{flex:1;min-width:0}", css)
        self.assertNotIn(",.feld-heute>select{", css)

    def test_dateiname_rueckt_unter_den_knopf(self):
        """Design-Prüfung 22.11.2026 (sicherung/wiederherstellen-laedt, Web 360 und 375 px): Neben „Datei auswählen“ blieben 60 px, der Dateiname
        stand in drei Zeilen. Passt der Name nicht ganz neben den Knopf, steht er in der Zeile darunter (seit U4 10.12.2026: ganze Breite des Namens
        statt 10 em, weil .zsich länger ist und sonst abgeschnitten wurde; nie abgeschnitten)."""
        css = norm(seiten_css(["sicherung"]))
        self.assertIn("flex-wrap:wrap", "".join(bloecke(css, ".knoepfe.dateiwahl")))
        span = "".join(bloecke(css, ".knoepfe.dateiwahlspan"))
        self.assertIn("flex:10auto", span)
        self.assertIn("max-width:100%", span)
        self.assertNotIn("text-overflow:ellipsis", span)

    def test_anmerkung_im_nachweis_nie_gequetscht(self):
        """Design-Prüfung 22.11.2026 (monatsnachweis/mit-zeiten, Web 360 bis 390 px, Handy 375 px mit 130 % Schrift): Die Spalte Anmerkung schrumpfte
        auf 10 px, „Gleittag (Überstundenabbau)“ stand in 20 Zeilen. Sie behält 7 em; reicht die Karte nicht, rollt die Tabelle in ihrem Rahmen."""
        css = norm(seiten_css(["monatsnachweis"]))
        self.assertIn("min-width:7em", "".join(bloecke(css, ".nachweis.mit-zeitentd.anm")))
        self.assertIn("overflow-x:auto", "".join(bloecke(css, "body[data-seite=monatsnachweis].tbl")))

    def test_seitenleiste_so_hoch_wie_die_seite(self):
        """Ganzseitige Bilder am Rechner (web-1280-dunkel, Wiki): Grund und Rand der Seitenleiste endeten bei 900 px, weil die feste Leiste
        (position:fixed, top:0, bottom:0) nur so hoch ist wie das Fenster. Grund und Rand malt jetzt die Hülle (so hoch wie die Seite) als Schatten
        links neben sich; die Leiste selbst bleibt durchsichtig, sonst lägen zwei halbdurchsichtige Flächen übereinander."""
        css = norm(alle_stile())
        self.assertIn("body[data-design=web]#huelle{display:flow-root;padding-left:mod(100%,2px);box-shadow:-1px00var(--rand),calc(-1*var(--leiste-breite))00var(--card)}", css)
        self.assertIn("padding-left:var(--leiste-breite)", "".join(bloecke(css, "body[data-design=web]")))
        leiste = next(b for b in bloecke(css, "body[data-design=web]#seite") if "backdrop-filter" in b)   # die Regel des Glas-Designs
        self.assertIn("width:var(--leiste-breite)", leiste)
        self.assertIn("background:none", leiste)
        self.assertFalse([b for b in bloecke(css, "body[data-design=web]#seite") if "border-right" in b or "background:var(--card)" in b])   # auch die Grundregel

    def test_leistenbreite_als_token(self):
        """Plan 09.12.2026 (D15, Skizze Main): Die Breite der Seitenleiste steht an einer Stelle als Token (248 px, ab 1440 px 272 px), nicht mehr aus
        den Schnell-Symbolen errechnet (die stehen jetzt im Kopf); der Innenabstand bleibt --leiste-innen."""
        css = norm(alle_stile())
        self.assertIn("body[data-design=web]{--leiste-breite:248px;", css)
        self.assertIn("@media(min-width:1440px){body[data-design]{--leiste-breite:272px}}", css)
        self.assertIn("padding:calc(22px+var(--sicher-oben))var(--leiste-innen)22px", "".join(bloecke(css, "body[data-design=web]#seite")))   # oben unter der Statusleiste (Durchgang 10b)
        self.assertNotIn("--seite-b", css)

    def test_kachel_am_handy_ohne_doppelten_rand(self):
        """Entscheidung 23.11.2026: Kacheln der Übersicht haben am Handy 16 px Innenabstand (--kachel-innen); der Rand von 16 px, den die Kinder
        normaler Karten bekommen (die haben keinen Innenabstand), kam doppelt dazu (32 px, Erster Start bei 130 % Schrift zu schmal). Eine Stelle:
        Die Regel für Kinder von Karten gilt nicht in Kacheln der Übersicht, auch nicht in kleinen Kacheln (.klein, 23.11.2026)."""
        css = norm(alle_stile())
        self.assertIn("body[data-design=handy].card:not(.dash.kachel)>*:not(h2)", css)
        self.assertNotIn("body[data-design=handy].card>*:not(h2)", css)
        self.assertNotIn("#einrichtung>*{margin-inline:0}", css)

    def test_uebersicht_vier_spalten_nur_am_rechner(self):
        """Design-Prüfung 22.11.2026 (handy-1280, handy-1920): Die vier Spalten hingen an der Fensterbreite, im Handy-Design ist die Spalte aber
        höchstens 720 px breit; „von 40:00 in KW 47“ stand in 44 px Breite. Seit 23.11.2026 hängen die Spalten an der Breite der Inhaltsspalte
        (Container), nicht am Fenster und nicht am Design: vier kleine Kacheln erst ab 900 px Spalte."""
        css = norm(seiten_css(["start"]))
        self.assertIn("@containeruebersicht(min-width:860px){", css)
        self.assertNotIn("grid-template-columns:repeat(4,1fr)", css)

    def test_schnellwahl_mit_innenabstand(self):
        """Übergabe Team b: Im Tag-Panel (Web, neben dem Monat) saß der Farbpunkt von „Homeoffice“ am linken Rand; die Knöpfe haben 12 px Innenabstand
        (als Rückfall von --behaelter-pad: am Handy behält ein Hauptknopf dort seinen eigenen Abstand)."""
        self.assertIn("padding:var(--behaelter-pad,012px)", "".join(bloecke(alle_stile(), ".schnellwahlbutton")))


PRUEF_MJS = os.path.join(HIER, "..", "werkzeuge", "pruefen", "pruef_design.mjs")
# Entscheidung des Entwicklers 10.12.2026: nur Dunkel, Standard-Hintergrund und Standard-Akzent (keine Akzente-Kombinationen, kein Glas aus in Hell)
SONDER_KOMBIS = ("web-1280-glas-aus-dunkel handy-375-glas-aus-auto-dunkel web-1280-bewegung-reduziert-dunkel handy-375-bewegung-reduziert-dunkel web-1280-bewegung-normal-dunkel "
                 "web-1280-druck-dunkel web-1280-druck-auto-dunkel").split()
NEUE_ZUSTAENDE = ("leiste/abstand start/kachel-fokus start/kachel-hilfe start/kachel-gedrueckt einstellungen/aussehen-akzent-blau einstellungen/aussehen-akzent-orange").split()
HAUPTSEITEN = "start woche monat horest jahr urlaub krank export einstellungen hilfe".split()
ALTER_TAG_SONDER = ["monat/alter-tag-kein-werktag/kombi", "urlaub/planen-alter-tag/kombi",
                    "urlaub/planen-alter-tag-gewaehlt/kombi"]   # Debugging 29.11. ezhinweis: Rand und „!“ alter Tage; Restliste 30.11.: gewählt
# Zwillinge „<Zustand>/kanten“ (Kanten auf ganzen Pixeln) auf 6 Vertretern je Kombination in KANTEN_KOMBIS; Erkennbarkeit (2 Zustände) je Design in bewegung-reduziert
KANTEN_ZWILLINGE = 6
ERKENNBAR_ZUSTAENDE = 2
GLAS_ZUSTAENDE = 2                                     # Fund G1: Glas-Kontrast, nur in handy-375-bewegung-reduziert (GLAS_KOMBI)
ZWILLING_ENDUNGEN = ("/kanten", "/hintergrund-erkennbar")

@unittest.skipUnless(shutil.which("node"), "node fehlt")
class DesignPruefungNeu(unittest.TestCase):
    """Das Prüfwerkzeug kennt die Messungen des neuen Designs (Runde 2.8, Team D0): Sonder-Kombinationen, neue Zustände, rand3 und der ungünstigste Grund.
    Diese Tests sind grün: Das Werkzeug ist fertig, rot sind die Läufe der Prüfung, solange das Design fehlt (siehe OPTIMIERUNG.md, Runde 2.8)."""

    @staticmethod
    def liste(*argumente) -> dict:
        """Ausgabe von pruef_design.mjs --liste (Zustände, Kombinationen, Phasen), ohne Chrome."""
        aus = subprocess.run([shutil.which("node"), PRUEF_MJS, "--liste", *argumente], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
        return json.loads(aus.stdout)

    def test_sonder_kombinationen(self):
        """Die Sonder-Kombinationen (Glas aus, Bewegung, Druck) gibt es; jede misst je Hauptseite einmal, Glas aus und der Rechner mit Glas dazu die Kanten-Zwillinge,
        der Rechner mit Glas die Erkennbarkeit, das Handy mit Glas den Glas-Kontrast, und keine macht Bilder."""
        kombis = {k["name"]: k for k in self.liste()["kombis"]}
        for name in SONDER_KOMBIS:
            with self.subTest(kombi=name):
                self.assertIn(name, kombis)
                zwillinge = KANTEN_ZWILLINGE if re.search(r"-(glas-aus|bewegung-reduziert)-", name) else 0
                zwillinge += ERKENNBAR_ZUSTAENDE if "-bewegung-reduziert-" in name else 0
                zwillinge += GLAS_ZUSTAENDE if name == "handy-375-bewegung-reduziert-dunkel" else 0
                self.assertEqual(kombis[name]["gewaehlt"], len(HAUPTSEITEN) + len(ALTER_TAG_SONDER) + zwillinge)
                self.assertFalse(kombis[name]["bilder"])
                self.assertFalse(kombis[name]["rundgang"])

    def test_gewoehnliche_kombinationen_ohne_sonderzustaende(self):
        """Die Zustände „<Seite>/kombi“ laufen nur in den Sonder-Kombinationen, nie in den gewöhnlichen mit Bildern."""
        for name in ("web-1280-dunkel", "handy-375-dunkel"):
            folge = self.liste("--kombis", name)["folge"]
            self.assertTrue(folge)
            self.assertFalse([z for z in folge if z.endswith("/kombi")], name)
        sonder = [z for z in self.liste("--kombis", "web-1280-druck-dunkel")["folge"]]
        self.assertEqual(sorted(sonder), sorted([f"{s}/kombi" for s in HAUPTSEITEN] + ALTER_TAG_SONDER))
        glas_aus = self.liste("--kombis", "handy-375-glas-aus-auto-dunkel")["folge"]
        self.assertEqual(sorted(z for z in glas_aus if not z.endswith(ZWILLING_ENDUNGEN)), sorted(sonder))

    def test_neue_zustaende_stehen_in_den_phasen(self):
        """leiste/abstand, die Kachel-Zustände und die Akzent-Vorschau stehen in der Prüfung (jeder Zustand läuft in einer Phase)."""
        phasen = self.liste()["phasen"]
        vorhanden = {z for liste in phasen.values() for z in liste}
        self.assertEqual(sorted(z for z in NEUE_ZUSTAENDE if z not in vorhanden), [])

    def test_leiste_abstand_laeuft_in_den_hoehen_kombinationen(self):
        """leiste/abstand gehört wie leiste/passt zu den Kombinationen mit Fensterhöhe 600 bis 1080 px (nur Web)."""
        hoehen = {k["name"] for k in self.liste("--nur", "leiste/abstand")["kombis"]}
        self.assertIn("web-1280-hoehe600-dunkel", hoehen)
        self.assertFalse(any(n.startswith("handy-") for n in hoehen))

    def test_messung_kennt_rand3_und_ungunstigen_grund(self):
        """design_pruefung.js misst den Rand mit 3:1 (rand3), rechnet gegen den ungünstigsten Punkt des Verlaufs (--bg-schlimm) und kennt die Marken im Druck."""
        with open(os.path.join(HIER, "..", "doku", "design_pruefung.js"), encoding="utf-8") as f:
            quelle = f.read()
        for text in ("rand3", "--bg-schlimm", "window.designMarken", "KONTRAST_RAND = 3", "kachel-link", "#reiter [aria-selected=true]"):
            self.assertTrue(text in quelle, f"{text} fehlt in design_pruefung.js")


class DesignSeitenC(unittest.TestCase):
    """Runde 2.8, Team D2c: Vorschau der Akzentfarbe, Farbwahl und Anmeldeseite des Anmeldedienstes."""

    def test_vorschau_umriss_mit_bedienfarbe(self):
        """design.md 6.3: Die Vorschau hat einen Umriss-Knopf mit Rand in der Bedienfarbe (--acc-ui); Knopf und aktive Pille nehmen das Füllpaar
        --acc-k/--acc-t (D8, 10.12.2026; vorher Pille getönt mit --acc-fg), die Hervorhebung --acc-fg."""
        css = norm(seiten_css(["einstellungen"]))
        self.assertIn("border:2pxsolidvar(--acc-ui)", "".join(bloecke(css, ".demo-umriss")))
        for kopf in (".demo-knopf", ".demo-chip"):
            with self.subTest(regel=kopf):
                self.assertIn("background:var(--acc-k)", "".join(bloecke(css, kopf)))
                self.assertIn("color:var(--acc-t)", "".join(bloecke(css, kopf)))
        self.assertIn("color:var(--acc-fg)", "".join(bloecke(css, ".demo-text")))

    def test_gewaehlte_farbe_mit_umriss(self):
        """rand3: Die gewählte Farbe zeigt einen Umriss in --tx außerhalb des Kreises (gegen die Karte gemessen), nicht nur einen Rand in Kartenfarbe auf der Farbe."""
        css = norm(seiten_css(["einstellungen"]))
        self.assertIn("outline:3pxsolidvar(--tx)", "".join(bloecke(css, ".farbenbutton.on")))

    def test_anmeldeseite_farben_der_grundlage(self):
        """Die Anmeldeseite lädt grundlage.css nicht; sie übernimmt Grund, Karte, Text, Feldrand und Bedienfarbe (Blau) der Grundlage in Hell und Dunkel (wie das System, seit 05.12.2026)."""
        css = norm(lesen("anmeldedienst.css", os.path.join(os.path.dirname(HIER), "anmeldedienst")))
        for wert in ("#f2f3f7", "#050608", "#fff", "#15171d", "#0d0f14", "#f5f5f7", "rgba(60,60,67,.6)", "rgba(255,255,255,.4)", "#0068d9", "#4da2ff"):
            with self.subTest(wert=wert):
                self.assertIn(wert, css)

    def test_nachweis_tabelle_rollt_im_rahmen(self):
        """Bildfund 2.9: Reicht die Breite nicht, rollt die Tabelle in ihrem Rahmen statt die Seite zu weiten (Umbruch der Anmerkung: test_design_bfd)."""
        self.assertIn("overflow-x:auto", "".join(bloecke(norm(seiten_css(["monatsnachweis"])), "body[data-seite=monatsnachweis].tbl")))


class DesignBildfundeA(unittest.TestCase):
    """Runde bfa (Bildfunde 2.9-d4d): Vorschau-Chip bei hellem Akzent, Urlaub-Zeilen am Handy, Hinweis unter den Urlaubskarten."""

    def test_vorschau_chip_mit_rand_wie_knopf(self):
        """Fund 1: Bei Akzent Weiß verschwand der Chip „Aktiv“ im hellen Design; er bekommt denselben Rand (--acc-rand) wie der Knopf."""
        css = norm(seiten_css(["einstellungen"]))
        self.assertIn("box-shadow:inset0001pxvar(--acc-rand,transparent)", "".join(bloecke(css, ".demo-chip")))

    def test_urlaub_eingabe_rutscht_unter_die_beschriftung(self):
        """Fund 17/18: Bei 375 px brach „Jahresanspruch“ mitten im Wort; die Zeile bricht vor der Eingabe um, die Eingabe bleibt rechts."""
        css = norm(seiten_css(["urlaub"]))
        self.assertIn("flex-wrap:wrap", "".join(bloecke(css, ".zeile:has(>.eingabe)")))
        self.assertIn("margin-left:auto", "".join(bloecke(css, ".zeile.eingabe")))      # norm() nimmt das Leerzeichen aus „.zeile .eingabe“

    def test_hinweis_unter_karten_mit_kartenabstand(self):
        """Fund 8/19: Der Hinweis unter den Urlaubskarten klebte 4 px auf der Karte „Geplant“; er hält unten den Kartenabstand (14 px)."""
        css = norm(seiten_css(["urlaub"]))
        self.assertIn("margin-bottom:14px", "".join(bloecke(css, ".hinweis.nach-karten")))
        self.assertIn('<p class="hinweis nach-karten">Anspruch, Übertrag', lesen("seiten/urlaub.js"))

    def test_brueckentag_kasten_mit_kartenrand_am_handy(self):
        """Fund F7 (12.12.2026): Am Handy nimmt die Grundlage .zeile vom 16-px-Kartenrand aus; der umrandete Brückentag-Kasten lag so auf den Kartenkanten.
        Er rückt um das Token --kasten-einzug ein (Handy --a-4, sonst 0) und wird um beide Ränder schmaler (Knopf mit width:auto schrumpft auf den Inhalt);
        ein Token statt eines neuen Design-Schalters, weil deren Zahl nicht wachsen darf (D25)."""
        regel = "".join(bloecke(norm(seiten_css(["urlaub"])), ".card>.zeile.bruecke"))
        self.assertIn("margin-inline:var(--kasten-einzug,0px)", regel)
        self.assertIn("width:calc(100%-2*var(--kasten-einzug,0px))", regel)
        self.assertIn("--kasten-einzug:var(--a-4)", "".join(bloecke(norm(lesen("grundlage.css")), "body[data-design=handy]")))


class KeineTotenRegeln(unittest.TestCase):
    """Funde 08.12.2026 Nr. 9 bis 12: Regeln für Klassen und IDs, die kein Skript erzeugt (.ring .zone, .farbe-eigen, .drei-sp, #pl-von/#pl-bis)."""

    TOT = (".zone", ".farbe-eigen", ".drei-sp", "#pl-von", "#pl-bis")

    def test_keine_regel_ohne_element(self):
        for datei in glob.glob(os.path.join(WEB, "**", "*.css"), recursive=True):
            text = open(datei, encoding="utf-8").read()
            for name in self.TOT:
                with self.subTest(datei=os.path.relpath(datei, WEB), name=name):
                    self.assertIsNone(re.search(re.escape(name) + r"(?![\w-])", text))

class DesignTippflaechenBeideDesigns(unittest.TestCase):
    """Sichtung 08.12.2026, Funde 3, 4 und 9: Tippflächen mindestens 44 px gelten im Web-Design wie am Handy (Regel „Design und Bedienung“ gilt für
    Web und Handy; Tablet quer und Touch-Laptop zeigen das Web-Design). Vorher im Web-Design: Standardknöpfe und Felder 40 px, Jahr-Pfeile 34 × 32,
    „Heute“ in der Jahresleiste 32 px hoch, „?“ an den Zahlen 28 × 28, Segmente 34 px, „Automatisch“ 32 px, Sprunglink 42 px."""

    BEIDE = ("body[data-design] .jahr button", "body[data-design] .kopf button", "body[data-design] .seg button", "body[data-design] .kal-wahl button",
             "body[data-design] .stepper button", "body[data-design] .zeile button.gef", "body[data-design] .hilfe-knopf",
             "body[data-design] tr.klick td",   # Monatszeilen der Jahresübersicht (Sichtung 08.12.2026: im Web-Design 40 px)
             "body[data-design] .farben button")   # Akzentfarben unter Einstellungen › Aussehen (im Web-Design 40 × 40)

    def test_zaehler_innen_44(self):
        """Der Zähler (.stepper) ist so hoch wie die Felder daneben (var(--h)), Plus und Minus füllen ihn ganz (im Web-Design 44 px): der 1-px-Rand
        ist ein Umriss nach innen (outline-offset:-1px) statt border, nimmt also keine Höhe. Vorher 46 px außen, 2 px über den Nachbarn in .reihe."""
        regeln = "".join(bloecke(alle_stile(), ".stepper"))
        self.assertIn("height:var(--h)", regeln)
        self.assertNotIn("46px", regeln)
        self.assertIn("outline:1pxsolidvar(--feld-rand);outline-offset:-1px", regeln)   # bloecke() entfernt Leerzeichen
        self.assertNotIn("border:1px", regeln)

    def test_bedienhoehe_ab_werk_44(self):
        """--h (Standardknöpfe, Felder) ist an :root 44 px, am Handy bleibt sie 46 px."""
        css = alle_stile()
        self.assertEqual(variablen(bloecke(css, ":root")[0])["--h"], "44px")
        self.assertIn("--h:46px", "".join(bloecke(css, "body[data-design=handy]")))

    def test_regeln_gelten_in_beiden_designs(self):
        """Die 44-px-Regeln stehen unter body[data-design] (beide Designs), nicht mehr nur unter body[data-design=handy]."""
        css = alle_stile()
        for auswahl in self.BEIDE:
            with self.subTest(auswahl=auswahl):
                self.assertIn("44px", "".join(bloecke(css, norm(auswahl))), auswahl)
                self.assertNotIn("44px", "".join(bloecke(css, norm(auswahl.replace("body[data-design]", "body[data-design=handy]")))), auswahl)
        self.assertIn("height:44px!important", "".join(bloecke(css, "body[data-design].heute-knopf")))

    def test_knopf_alter_tag_44(self):
        """„Ändern oder leeren“ in der Karte zu einem alten Tag (tag.js, .kein-werktag-karte) war im Web-Design 40 px hoch, weil er nur die
        Grundregel button (Polster ohne Mindesthöhe) bekam: er steht jetzt in der Liste der Standardknöpfe mit min-height:var(--h)."""
        regeln = [inhalt for kopf, inhalt in re.findall(r"([^{}]+)\{([^{}]*)\}", alle_stile()) if ".kein-werktag-karte>button" in kopf.split(",")]
        self.assertTrue(any("min-height:var(--h)" in r for r in regeln), regeln)

    def test_heute_in_der_jahresleiste_nicht_niedriger(self):
        """Die alte Regel .jahr .heute-knopf{height:32px} ist weg: „Heute“ ist überall 44 px hoch."""
        self.assertNotIn("height:32px", "".join(bloecke(alle_stile(), ".jahr.heute-knopf")))

    def test_sprunglink_44(self):
        """„Zum Inhalt springen“ (nur bei Fokus sichtbar) war 42 px hoch."""
        self.assertIn("min-height:44px", "".join(bloecke(alle_stile(), ".sprung")))

    def test_design_pruefung_meldet_tippflaechen_in_beiden_designs(self):
        """doku/design_pruefung.js meldet Tippflächen unter 44 px auch im Web-Design."""
        with open(os.path.join(WEB, "..", "..", "doku", "design_pruefung.js"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("if (handy && (t.width < 43.5", text)
        self.assertIn("(t.width < 43.5 || t.height < 43.5)", text)


class DesignSeitenleisteFlucht(unittest.TestCase):
    """Sichtung 08.12.2026, Funde 4 und 8: In der Seitenleiste standen drei linke Kanten (Logo bei 22 px, Schnell-Symbole bei 16, Symbole der Navigation bei 30)
    und das Logo war als Link nur 34 px hoch. Jetzt beginnen Logo, Schnell-Symbole und die Pillen der Navigation an derselben Kante (Innenabstand der Leiste),
    das Logo ist mindestens 44 px hoch."""

    def test_logo_ohne_eigenen_rand_links(self):
        """.marke hat links und rechts keinen eigenen Rand mehr."""
        regel = "".join(bloecke(alle_stile(), ".marke"))
        self.assertRegex(regel, r"margin:2px0(22px)?(;|$)")

    def test_logo_44_hoch(self):
        self.assertIn("min-height:44px", "".join(bloecke(alle_stile(), ".marke")))


class DesignKnoepfeEinheitlich(unittest.TestCase):
    """Sichtung 08.12.2026, Fund 5: Zwei Nebenknöpfe derselben Ansicht sahen verschieden aus („Demo beenden“ 36 px, Radius 10, Schrift 14; „Stempeluhr“
    40 px, Radius 12, Schrift 16), „Automatisch“ 32 px, Radius 10, Schrift 13. Höhe, Radius und Schrift der Knöpfe kommen aus Variablen an :root."""

    def test_variablen_an_root(self):
        werte = variablen(bloecke(alle_stile(), ":root")[0])
        self.assertEqual((werte.get("--knopf-schrift"), werte.get("--knopf-schrift-klein")), ("var(--schrift-6)", "var(--schrift-4)"))   # 16 und 14 px

    def test_demo_band_wie_standardknopf(self):
        regel = "".join(bloecke(alle_stile(), ".demo-bandbutton,.demo-band.btn"))
        for teil in ("min-height:var(--h)", "border-radius:var(--rr)", "font-size:var(--knopf-schrift)"):
            self.assertIn(teil, regel)

    def test_automatisch_wie_standardknopf(self):
        regel = "".join(bloecke(alle_stile(), ".auto-knopf"))
        for teil in ("min-height:var(--h)", "border-radius:var(--rr)", "font-size:var(--knopf-schrift-klein)"):
            self.assertIn(teil, regel)


class DesignKeineUeberdecktenMasse(unittest.TestCase):
    """Sichtung 08.12.2026, Runde 2: Seit die Tippflächen-Regeln mit body[data-design] in beiden Designs gelten (darstellung.js setzt das Merkmal immer),
    sind die Maße der Grundregeln überdeckt. Tote Reste bleiben nicht stehen; Radius, Schrift und Farbe der Grundregeln gelten weiter."""

    # (Datei, Auswahl der Grundregel, Eigenschaften, die dort nicht mehr stehen dürfen)
    TOT = (("grundlage.css", ".hilfe-knopf", ("min-width", "min-height", "width", "height", "padding")),
           ("grundlage.css", ".kopf button", ("width", "height")),
           ("grundlage.css", ".stepper button", ("width",)),
           ("grundlage.css", ".jahr button", ("min-width",)),
           ("grundlage.css", "body[data-design=handy] .heute-knopf", ("height",)),
           ("grundlage.css", "body[data-design=handy] .kopf button", ("width", "height")),
           ("grundlage.css", ".heute-knopf", ("width", "height")),
           ("grundlage.css", ".kal-wahl button", ("width", "height")),
           ("grundlage.css", ".zeile>button.gef", ("min-width", "min-height")),
           ("grundlage.css", ".seg button", ("min-height",)),
           ("seiten/einstellungen.css", ".farben button", ("width", "height")))

    def test_grundregeln_ohne_ueberdeckte_masse(self):
        funde = []
        for datei, auswahl, eigenschaften in self.TOT:
            with open(os.path.join(WEB, datei), encoding="utf-8") as f:
                css = norm(f.read())
            kopf = re.escape(norm(auswahl))
            for inhalt in re.findall(rf"(?:^|}})(?:@media[^{{]*{{)?{kopf}{{([^}}]*)}}", css):
                eigen = {e.split(":")[0] for e in inhalt.split(";") if e}
                funde += [f"{datei} {auswahl} {e}" for e in eigenschaften if e in eigen]
        self.assertEqual(funde, [])


class DesignHilfeLetzteGruppe(unittest.TestCase):
    """Sichtung 08.12.2026, Fund 10: Die letzte Gruppe der Hilfe („Datenschutz · 1 Frage“) stieß bei 375 und 768 px mit 3 px an den unteren Kartenrand."""

    def test_letzte_gruppe_mit_abstand_unten(self):
        css = norm(seiten_css(["hilfe"]))
        self.assertIn("padding-bottom:var(--a-2)", "".join(bloecke(css, "details.hilfe-gruppe:last-of-type")))


class DesignHilfeGruppeErsteFrage(unittest.TestCase):
    """Design-Prüfung 19.12.2026 (hilfe/aufgeklappt, 360 px, in 2 von 4 Läufen): Zeile der Gruppe und erste Frage nur 2 px auseinander („stoesst“),
    weil der Abstand zur Hälfte am Außenabstand des summary hing (nur bei [open]); fiel er weg, blieben die 2 px der Frage. Der Abstand liegt jetzt
    ganz im Innenabstand der ersten sichtbaren Frage (6 px wie vorher 4 + 2), ohne [open] und ohne Außenabstand."""

    def test_kein_aussenabstand_am_summary(self):
        css = norm(seiten_css(["hilfe"]))
        self.assertNotIn("margin", "".join(bloecke(css, "details.hilfe-gruppe[open]>summary")))

    def test_erste_sichtbare_frage_traegt_den_abstand(self):
        css = norm(seiten_css(["hilfe"]))
        self.assertIn("padding-top:6px", "".join(bloecke(css, "details.hilfe-gruppe>details.faq")))
        self.assertIn("padding-top:2px", "".join(bloecke(css, "details.hilfe-gruppe>details.faq:not([hidden])~details.faq")))


class DesignSchriftSkala(unittest.TestCase):
    """Sichtung 08.12.2026, Fund 7: 6 bis 13 Schriftgrößen je Seite, darunter Bruchwerte (11,67 und 13,33 px aus <small> ohne eigene Größe, 18,72 px aus h3).
    Alle Schriftgrößen kommen aus einer festen Skala von Variablen an :root (--schrift-1 bis --schrift-16); Stellen, die relativ zur Umgebung kleiner
    sein müssen (<small>, Feierabend-Zeile), runden auf ganze Pixel."""

    SKALA = (11, 12, 13, 14, 15, 16, 17, 18, 20, 22, 24, 26, 28, 30, 34, 54)
    WERT = re.compile(r"(?<![\w-])font-size:([^;}]*)")
    KURZ = re.compile(r"(?<![\w-])font:\s*(?:\d{3}\s+)?(\d*\.?\d+)px")
    TOT_PARALLEL = (".farbe-eigen",)       # tote Regel, die ein paralleles Team (Aufräumen 08.12.2026) entfernt; danach diesen Eintrag löschen

    def test_skala_an_root(self):
        werte = variablen(bloecke(alle_stile(), ":root")[0])
        self.assertEqual([werte.get(f"--schrift-{i}") for i in range(1, len(self.SKALA) + 1)], [f"{px}px" for px in self.SKALA])

    def test_keine_feste_pixelgroesse_ausserhalb_der_skala(self):
        """font-size und font: nur über var(--schrift-…) (oder --knopf-schrift…), inherit, gerundete Rechnungen; Pixelzahlen in round/min/clamp aus der Skala."""
        funde = []
        for pfad in glob.glob(os.path.join(WEB, "**", "*.css"), recursive=True):
            with open(pfad, encoding="utf-8") as f:
                text = KOMMENTAR.sub("", f.read())
            for regel in re.findall(r"([^{}]*)\{([^{}]*)\}", text):
                kopf, inhalt = regel[0].strip(), regel[1]
                if any(a in kopf for a in self.TOT_PARALLEL):
                    continue
                for m in self.WERT.finditer(inhalt):
                    wert = m.group(1).replace("!important", "").strip()
                    if wert in ("inherit", "smaller") or wert.startswith("var(--schrift-") or wert.startswith("var(--knopf-schrift"):
                        continue
                    zahlen = [float(z) for z in re.findall(r"(\d*\.?\d+)px", re.sub(r",\s*1px\)", ")", wert))]   # Raster 1px von round() zählt nicht
                    fliessend = re.search(r"\d(?:cqi|vw|vh)\b", wert) and "round(" not in wert   # Größe nach Fenster oder Container ergibt Bruchteile (27,09 px)
                    if not wert.startswith(("round(", "min(", "clamp(")) or any(z not in self.SKALA for z in zahlen) or fliessend:
                        funde.append(f"{os.path.basename(pfad)}: {kopf[-40:]} font-size:{wert}")
                funde += [f"{os.path.basename(pfad)}: {kopf[-40:]} font: …{m.group(1)}px" for m in self.KURZ.finditer(inhalt)]
        self.assertEqual(funde, [])

    def test_small_rundet(self):
        """<small> ohne eigene Größe ist im Browser 1/1,2 der Umgebung (16 → 13,33 px); die Regel rundet auf ganze Pixel."""
        self.assertIn("font-size:round(calc(1em/1.2),1px)", "".join(bloecke(alle_stile(), "small")))


class Hochkontrast(unittest.TestCase):
    """D17 (Plan 09.12.2026): Im Windows-Kontrastmodus (forced-colors) behalten Ring, Gleitzeit-Linie und Grenzen, Säulen, Monatszellen und
    Hinweisblöcke ihre Bedeutung über Systemfarben bzw. einen Rand; prefers-contrast:more hebt --line, --knopf-rand und --tx-3 an."""

    @staticmethod
    def block(css: str, kopf: str) -> str:
        """Inhalt des @media-Blocks mit Kopf kopf (Klammern gezählt), ohne Leerraum."""
        css = re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
        start = css.index(kopf + "{") + len(kopf) + 1
        tiefe, i = 1, start
        while tiefe:
            tiefe += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        return css[start:i - 1]

    def test_forced_colors_traeger_der_bedeutung(self):
        """Ring (Fortschritt CanvasText, über der Grenze Highlight wie die Säulen, Bahn Canvas mit Rand), Verlauf (Linie Highlight, Grenzen CanvasText gestrichelt), Säulen, Zellen und Blöcke."""
        b = self.block(lesen("grundlage.css"), "@media(forced-colors:active)")
        # :root vorn: Seiten- und Baustein-Dateien (jahr.css, gleitzeit_verlauf.css) laden nach grundlage.css und gewinnen bei gleicher Spezifität
        for regel in (":root.ring.fort{stroke:CanvasText}", ":root.ring.rot.fort{stroke:Highlight}", ".ring{--ring-bahn:Canvas}", ":root.gz-verlauf.linie{stroke:Highlight}",
                      ":root.gz-verlauf.heute{fill:Highlight}", ":root.gz-verlauf.grenze{stroke:CanvasText;stroke-dasharray:43}",
                      ":root.gz-verlauf:is(.null,.raster,.kwline){stroke:GrayText}", ":root.gz-verlauf:is(.stunde,.kwtext,.grenze-text){fill:CanvasText}",
                      ":root.balkeni{background:CanvasText}", ":root.balkeni.rot{background:Highlight}", ":root.balkeni.nix{background:GrayText}",
                      ":root.balken.linie{border-top-color:CanvasText;opacity:1}", '.kz[class*="t-"],.prognose,.demo-band{border:1pxsolidCanvasText}'):
            with self.subTest(regel=regel):
                self.assertIn(regel, b)
        self.assertRegex(b, r"forced-color-adjust:none")

    def test_mehr_kontrast_hebt_token(self):
        """prefers-contrast:more hebt Linien, Knopfrand und dritte Schrift in Hell und Dunkel (gilt auch für :root[data-theme=dark])."""
        b = self.block(lesen("grundlage.css"), "@media(prefers-contrast:more)")
        self.assertTrue(b.startswith(":root,:root[data-theme]{"), b[:60])
        for token in ("--line:", "--knopf-rand:var(--feld-rand)", "--tx-3:var(--tx-2)"):
            with self.subTest(token=token):
                self.assertIn(token, b)

    def test_pruefung_hat_hochkontrast_kombination(self):
        """Die Design-Prüfung fährt eine Sonder-Kombination mit forced-colors und prefers-contrast:more (CDP Emulation.setEmulatedMedia)."""
        mjs = lesen("pruef_design.mjs", os.path.join(os.path.dirname(HIER), "werkzeuge", "pruefen"))
        self.assertIn('"hochkontrast", {hochkontrast: true}', mjs)
        self.assertIn('{name: "forced-colors", value: "active"}', mjs)
        self.assertIn('{name: "prefers-contrast", value: "more"}', mjs)
        gemeinsam = lesen("gemeinsam.mjs", os.path.join(os.path.dirname(HIER), "werkzeuge", "pruefen", "zustaende"))
        self.assertIn("if (k.hochkontrast)", gemeinsam)
        # Nicht nur „verschwindet“: Ring, Verlauf und Säulen müssen eine Systemfarbe tragen (sonst bliebe eine Autorfarbe unbemerkt)
        self.assertRegex(gemeinsam, r'SYSTEMFARBEN = \["CanvasText", "Highlight", "GrayText"\]')
        self.assertIn('" nicht in Systemfarbe ("', gemeinsam)
        for sel in (".ring .fort", ".gz-verlauf .linie", ".gz-verlauf .grenze", ".balken i:not(.nix)", ".balken .linie"):
            with self.subTest(sel=sel):
                self.assertRegex(gemeinsam, r'IN_SYSTEMFARBE = \[[^;]*\["%s"' % re.escape(sel))

    def test_pruefung_hat_mehr_kontrast_allein(self):
        """„Mehr Kontrast“ allein (normale Farben, ohne forced-colors) hat eine eigene Sonder-Kombination; die Messung vergleicht --line,
        --knopf-rand und --tx-3 mit den Werten ohne den Block (Nacharbeit D17)."""
        mjs = lesen("pruef_design.mjs", os.path.join(os.path.dirname(HIER), "werkzeuge", "pruefen"))
        self.assertIn('"mehr-kontrast", {mehrKontrast: true}', mjs)
        self.assertIn('...(k.mehrKontrast ? [{name: "prefers-contrast", value: "more"}] : [])', mjs)
        self.assertIn("mehrKontrast: k.mehrKontrast", mjs)
        gemeinsam = lesen("gemeinsam.mjs", os.path.join(os.path.dirname(HIER), "werkzeuge", "pruefen", "zustaende"))
        self.assertIn("if (k.mehrKontrast)", gemeinsam)
        for token in ("--line", "--knopf-rand", "--tx-3"):
            with self.subTest(token=token):
                self.assertRegex(gemeinsam, r"MEHR_KONTRAST_TOKEN = \[[^\]]*\"%s\"" % token)


if __name__ == "__main__":
    unittest.main()
