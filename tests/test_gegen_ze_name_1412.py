# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests Auftrag 14.12.2026, T4/T5: Die Seite start heißt sichtbar „Live-Stand“ statt „Übersicht“.

Unabhängig vom Bauteam geschrieben. Geprüft wird nur, was die Person sieht oder hört (Zeichenketten der Oberfläche, Namen in Leiste und
Seitenleiste, Screenreader-Text, Hilfe, Doku); interne Namen (Seitenschlüssel start, #/start, Speicher-Schlüssel, Hilfe-Schlüssel) bleiben.
Andere Übersichten (Jahresübersicht, Homeoffice-Übersicht, Tastenkürzel-Übersicht) bleiben ausdrücklich, darum eine gezielte Liste statt
eines globalen Verbots. Der Rechenkern und keine Route ändern sich: Grenzfälle wie Jahreswechsel oder JSON-Kopf haben hier nichts zu prüfen.
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import webtext  # noqa: E402
from test_bereiche import BAUSTEINE, PLATZHALTER  # noqa: E402

WURZEL = Path(__file__).resolve().parent.parent
WEB = WURZEL / "app" / "web"
NAME_NEU = "Live-Stand"
NAME_ALT = "Übersicht"
BINDESTRICHE = "‑‐"                      # geschützter Bindestrich (U+2011) und Bindestrich (U+2010) gelten wie „-“
SEITE_START = "start"
# „Übersicht“ als eigenes Wort (nicht in Jahresübersicht, Homeoffice-Übersicht, lizenz-uebersicht)
ALT_WORT = re.compile(r"(?<![\w\-äöüÄÖÜß‑])Übersicht")
# Andere Übersichten, die bleiben: (Datei, Ausdruck um das Wort)
BLEIBT = (
    ("seiten/steuer.js", r"Übersicht (?:\$\{jahr\} herunterladen|$)"),                    # Homeoffice-Übersicht als Datei (Vorlagen-Stück endet vor ${jahr})
    ("seiten/hilfe.js", r'"Übersicht"'),                                                       # unsichtbares Suchwort (suchwort) des Abschnitts uebersicht_karten
)
# Grammatik: „Übersicht“ ist weiblich, „Live-Stand“ männlich. Ein mechanischer Tausch ließe diese Formen stehen.
FALSCHE_ARTIKEL = re.compile(r"\b(?:[Dd]ie|[Zz]ur|[Ii]n der|[Aa]uf der|[Aa]us der|[Vv]on der|[Ee]ine|[Dd]iese|[Ii]hre|[Hh]eute der|[Kk]arte Heute der)"
                             r"\s+Live[-‑]Stand(?![-‑\w])")      # „die Live-Stand-Seite“ ist richtig
# Dieselben Formen vor einem eingesetzten Namen (der Name steht als Konstante, darum oft „auf der ${…}“)
FALSCHE_ARTIKEL_EINGESETZT = re.compile(r"\b(?:[Dd]ie|[Zz]ur|[Ii]n der|[Aa]uf der|[Aa]us der|[Vv]on der|[Hh]eute der)\s+"
                                        r"\$\{[^}]*(?:start|LIVE|Live|STAND|Stand)[^}]*\}(?![-‑\w])")
DOKU = ("README.md", "WEITERGABE.md", "DESKTOP.md", "ENTWICKLER.md", "mobil/README.md")


def doku_dateien():
    """Doku-Dateien, die es in diesem Stand gibt (die Weitergabe-Kopie nimmt nicht jede mit)."""
    return [d for d in DOKU if (WURZEL / d).is_file()]
HUELLEN = (WURZEL / "mobil", WURZEL / "app" / "desktop.py")


def normal(text):
    """Text mit jedem Bindestrich-Zeichen als „-“, damit „Live‑Stand“ (geschützt) wie „Live-Stand“ zählt."""
    return re.sub(f"[{BINDESTRICHE}]", "-", text).replace("&#8209;", "-").replace("\\u2011", "-")


def web_skripte():
    """Pfade aller Skripte der Oberfläche (app/web, bausteine, seiten)."""
    return sorted([*WEB.glob("*.js"), *WEB.glob("bausteine/*.js"), *WEB.glob("seiten/*.js")])


REGEX_DAVOR = "(,=:[!&|?{};+-*%<>~^"                  # nach diesen Zeichen beginnt mit „/“ ein Regex-Literal, sonst ist es geteilt durch
ZEILE = "\n"
RUECKSTRICH = "\\"


def _ende_regex(text, i):
    """Ende des Regex-Literals ab dem „/“ an Stelle i (Klassen […] dürfen „/“ enthalten)."""
    j, klasse = i + 1, False
    while j < len(text) and text[j] != ZEILE:
        c = text[j]
        if c == RUECKSTRICH:
            j += 2
            continue
        if c == "[":
            klasse = True
        elif c == "]":
            klasse = False
        elif c == "/" and not klasse:
            return j + 1
        j += 1
    return j


def _code(text, i, raus, bis_klammer=False):
    """Liest Code ab i bis zum Ende (oder bis zur schließenden „}“ eines ${…}); sammelt Zeichenketten in raus. -> Ende."""
    n, tiefe, davor = len(text), 0, "("
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            e = text.find(ZEILE, i)
            i = n if e < 0 else e
            continue
        if text.startswith("/*", i):
            e = text.find("*/", i + 2)
            i = n if e < 0 else e + 2
            continue
        if c in "\"'":
            j = i + 1
            while j < n and text[j] not in (c, ZEILE):
                j += 2 if text[j] == RUECKSTRICH else 1
            raus.append((text.count(ZEILE, 0, i) + 1, text[i:j + 1]))
            i, davor = j + 1, "a"
            continue
        if c == "`":
            i, davor = _vorlage(text, i + 1, raus), "a"
            continue
        if c == "/" and davor in REGEX_DAVOR:
            i, davor = _ende_regex(text, i), "a"
            continue
        if c == "{":
            tiefe += 1
        elif c == "}":
            if bis_klammer and tiefe == 0:
                return i + 1
            tiefe -= 1
        if not c.isspace():
            davor = c
        i += 1
    return n


def _vorlage(text, i, raus):
    """Liest Vorlagen-Text ab i bis zum schließenden `; Text-Stücke gehen nach raus, ${…} wird als Code gelesen. -> Ende."""
    n, anfang = len(text), i
    while i < n:
        if text[i] == RUECKSTRICH:
            i += 2
            continue
        if text[i] == "`":
            raus.append((text.count(ZEILE, 0, anfang) + 1, text[anfang:i]))
            return i + 1
        if text.startswith("${", i):
            raus.append((text.count(ZEILE, 0, anfang) + 1, text[anfang:i]))
            i = anfang = _code(text, i + 2, raus, bis_klammer=True)
            continue
        i += 1
    return n


def zeichenketten(text):
    """Zeichenketten eines Skripts als (Zeile, Inhalt), ohne Kommentare und Regex-Literale; Vorlagen-Text ohne ${…}, Zeichenketten darin
    einzeln. Eigener kleiner Zerleger, weil die Weitergabe-Kopie test_namen nicht mitnimmt."""
    raus = []
    _code(text, 0, raus)
    return raus


def alte_namen(pfad):
    """Stellen, an denen eine Zeichenkette der Datei „Übersicht“ als eigenes Wort nennt, ohne die Ausnahmen aus BLEIBT."""
    rel = pfad.relative_to(WEB).as_posix()
    ausnahmen = [re.compile(m) for d, m in BLEIBT if d == rel]
    funde = []
    for zeile, s in zeichenketten(pfad.read_text(encoding="utf-8")):
        for m in ALT_WORT.finditer(s):
            umfeld = s[max(0, m.start() - 40):m.end() + 40]
            if not any(a.search(umfeld) for a in ausnahmen):
                funde.append(f"{rel}:{zeile}: …{umfeld}…")
    return funde


def knoten(ausdruck):
    """Wertet ausdruck mit den Bausteinen (wie test_bereiche.rechnen) in Node aus; Konstanten, die die Bausteine aus anderen Dateien
    brauchen (etwa der Name als Konstante in grundlage.js), stehen vorab als einfache Zeichenketten-Konstanten."""
    bausteine = "\n".join(webtext.lesen(n) for n in BAUSTEINE)
    alles = webtext.lesen(webtext.GESAMT_SKRIPT)
    vorab = []
    for name in sorted(set(re.findall(r"\b([A-Z][A-Z0-9_]{2,})\b", bausteine))):
        if re.search(rf"\b(?:const|let|var)\s+{name}\b", bausteine + PLATZHALTER):
            continue
        m = re.search(rf"\bconst\s+{name}\s*=\s*(\"[^\"\n]*\"|'[^'\n]*');", alles)
        if m:
            vorab.append(f"const {name} = {m.group(1)};")
    prog = "\n".join([PLATZHALTER, *vorab, bausteine, f"console.log(JSON.stringify({ausdruck}));"])
    lauf = subprocess.run(["node"], input=prog, capture_output=True, text=True, encoding="utf-8")
    if lauf.returncode:
        raise AssertionError(lauf.stderr.strip().splitlines()[-1] if lauf.stderr.strip() else "Node ohne Meldung")
    return json.loads(lauf.stdout)


def konstante(name, text):
    """Wert einer einfachen Zeichenketten-Konstante `const NAME = "…";` aus text, sonst None."""
    m = re.search(rf"\bconst\s+{name}\s*=\s*\"([^\"\n]*)\";", text)
    return m.group(1) if m else None


def namen_start(js):
    """Wert von NAMEN.start in grundlage.js: Zeichenkette direkt oder über eine Konstante aufgelöst."""
    roh = re.search(r"const NAMEN = \{\s*start:\s*([^,]+),", js).group(1).strip()
    if roh[0] in "\"'`":
        return roh[1:-1]
    return konstante(roh, webtext.lesen(webtext.GESAMT_SKRIPT)) or f"<unaufgelöst {roh}>"


class SichtbarerName(unittest.TestCase):
    """Name der Seite start in Leiste, Seitenleiste, Überschrift und NAMEN."""

    def test_bereich_start_heisst_live_stand(self):
        self.assertEqual(normal(knoten('bereichName("start")')), NAME_NEU)

    def test_reiter_start_heisst_live_stand(self):
        self.assertEqual(normal(knoten('bereichEintrag("start")[2][0][1]')), NAME_NEU)

    def test_namen_start_gleich_bereich(self):
        js = webtext.lesen("grundlage.js")
        self.assertEqual(normal(namen_start(js)), NAME_NEU)

    def test_tab_bricht_nicht_um(self):
        """Bindestrich im Tab darf nicht umbrechen: geschützter Bindestrich im Namen oder nowrap an der Beschriftung der Leiste."""
        name = knoten('bereichName("start")')
        beschriftung = knoten("""(() => { const lang = {textContent: ""}, kurz = {textContent: ""};
          const a = {dataset: {t: "start"}, querySelector: s => s === ".nav-lang" ? lang : kurz, setAttribute() {}, removeAttribute() {}};
          navBeschriften(a); return lang.textContent; })()""")
        stil = webtext.lesen(webtext.GESAMT_STIL)
        nowrap = re.search(r"(?:#nav(?![\w-])[^{}]*(?:\ba\b|\.nav-lang)[^{}]*|\.nav-lang[^{}]*)\{[^}]*white-space:\s*nowrap", stil)
        self.assertTrue("‑" in name + beschriftung or nowrap, f"weder U+2011 in {beschriftung!r} noch white-space:nowrap an #nav-Beschriftung")

    def test_screenreader_zahl_am_symbol(self):
        """aria-label am Abzeichen nennt den neuen Namen (zahlAmSymbol über bereichName)."""
        prog = """(() => { const a = {attr: {}, querySelector: () => null, insertAdjacentHTML() {}, removeAttribute(k) { delete this.attr[k]; },
          setAttribute(k, v) { this.attr[k] = v; }}; document.querySelectorAll = () => [a]; zahlAmSymbol(2); return a.attr["aria-label"]; })()"""
        self.assertEqual(normal(knoten(prog)), f"{NAME_NEU}, 2 Hinweise")

    def test_fehlerknopf_zum_live_stand(self):
        js = webtext.lesen("grundlage.js")
        rumpf = re.search(r"function fehlerKnoepfe\b.*?\n\}", js, re.S)
        self.assertIsNotNone(rumpf, "fehlerKnoepfe nicht gefunden")
        text = rumpf.group(0)
        self.assertNotIn("Zur Übersicht", text)
        self.assertTrue(re.search(r"Zum (?:Live[-‑]Stand|\$\{[^}]+\})", normal(text)), "Knopf heißt nicht „Zum Live-Stand“")

    def test_rundgang_schritt_heisst_live_stand(self):
        js = normal(webtext.lesen("darstellung.js"))
        # Titel als Wert oder als Getter (darstellung.js lädt in Tests auch ohne grundlage.js).
        schritt = re.search(r"\{(?:titel:\s*([^,]+)|get titel\(\)\s*\{\s*return ([^;]+);\s*\}),\s*text:\s*\(\)\s*=>\s*`[^`]*auf einen Blick", js)
        self.assertIsNotNone(schritt, "Rundgang-Schritt der Seite start nicht gefunden")
        self.assertRegex(schritt.group(1) or schritt.group(2), r"^(?:\"Live-Stand\"|[A-Za-z_$][\w.$]*(?:\(\"start\"\))?)$")

    def test_hilfe_suche_findet_live_stand(self):
        """Auch mit geschütztem Bindestrich findet die Hilfe-Suche „live-stand“, wie man es tippt."""
        hilfe = webtext.lesen("seiten/hilfe.js")
        teile = [re.search(rf"const {n} = .*?;\n", hilfe, re.S).group(0) for n in ("HILFE_UMLAUTE", "HILFE_FALTUNGEN", "hilfeFalten")]
        rumpf = re.search(r"function hilfeTrifft\b.*?\n\}", hilfe, re.S).group(0)
        name = knoten('bereichName("start")')
        prog = "\n".join([*teile, rumpf, f"console.log(JSON.stringify([hilfeTrifft({json.dumps(name)}, 'live-stand'), "
                                           f"hilfeTrifft({json.dumps(name)}, 'Live-Stand')]));"])
        lauf = subprocess.run(["node"], input=prog, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(lauf.returncode, 0, lauf.stderr.strip()[-300:])
        self.assertEqual(json.loads(lauf.stdout), [True, True])


class WaechterAlterName(unittest.TestCase):
    """Kein sichtbarer Text nennt die Seite start noch „Übersicht“; andere Übersichten bleiben."""

    def test_kein_sichtbarer_alter_name(self):
        funde = [f for p in web_skripte() for f in alte_namen(p)]
        self.assertEqual(funde, [], "\n" + "\n".join(funde))

    def test_index_html_ohne_alten_namen(self):
        html = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", (WEB / "index.html").read_text(encoding="utf-8"), flags=re.S)
        self.assertEqual(ALT_WORT.findall(html), [])

    def test_huellen_ohne_alten_namen(self):
        """Desktop- und Android-Hülle zeigen den Namen nicht als „Übersicht“ (Zeichenketten in Java und Python, ohne Bau-Ordner)."""
        funde = []
        for wurzel in HUELLEN:
            dateien = [wurzel] if wurzel.is_file() else [p for p in wurzel.rglob("*") if p.suffix in (".java", ".py", ".xml", ".js", ".html")
                                                         and not {"build", ".gradle", "node_modules", "assets"} & set(p.parts)]
            for p in dateien:
                text = p.read_text(encoding="utf-8", errors="replace")
                if p.suffix == ".py":
                    text = re.sub(r"#[^\n]*", "", text)
                elif p.suffix in (".java", ".js"):
                    text = re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)
                funde += [f"{p.relative_to(WURZEL).as_posix()}: {m.group(0)}" for m in ALT_WORT.finditer(text)]
        self.assertEqual(funde, [])

    def test_kein_falscher_artikel(self):
        """„die/zur/in der Live-Stand“ wären Reste eines mechanischen Tauschs (Übersicht ist weiblich, Live-Stand männlich)."""
        funde = [f"{p.relative_to(WEB).as_posix()}:{z}: {m.group(0)}" for p in web_skripte()
                 for z, s in zeichenketten(p.read_text(encoding="utf-8")) for m in FALSCHE_ARTIKEL.finditer(s)]
        funde += [f"{d}: {m.group(0)}" for d in doku_dateien() for m in FALSCHE_ARTIKEL.finditer((WURZEL / d).read_text(encoding="utf-8"))]
        self.assertEqual(funde, [])

    def test_kein_falscher_artikel_vor_eingesetztem_namen(self):
        """„auf der ${…}“ mit dem Namen als Konstante: im Quelltext sichtbar, in den Zeichenketten-Stücken nicht."""
        funde = [f"{p.relative_to(WEB).as_posix()}: {m.group(0)}" for p in web_skripte()
                 for m in FALSCHE_ARTIKEL_EINGESETZT.finditer(p.read_text(encoding="utf-8"))]
        self.assertEqual(funde, [])

    def test_einstellungen_kacheln_nennen_live_stand(self):
        js = normal(webtext.lesen("seiten/einstellungen_aussehen.js"))
        hinweis = re.search(r"<p class=\"hinweis\">Welche Kacheln[^<]*", js)
        self.assertIsNotNone(hinweis, "Hinweis der Karte „Kacheln anpassen“ nicht gefunden")
        self.assertRegex(hinweis.group(0), r"Live-Stand|\$\{")

    def test_hilfe_nennt_live_stand(self):
        hilfe = normal(webtext.lesen("seiten/hilfe.js"))
        titel = re.search(r"uebersicht_karten:\s*\{titel:\s*([\"`])(.*?)\1", hilfe)
        self.assertIsNotNone(titel)
        self.assertRegex(titel.group(2), r"Live-Stand|\$\{")


class BleibtIntern(unittest.TestCase):
    """Schutz gegen globales Ersetzen: interne Namen und andere Übersichten bleiben (grün vor und nach dem Umbau)."""

    def setUp(self):
        """Alle Skripte der Oberfläche in Ladereihenfolge."""
        self.js = webtext.lesen(webtext.GESAMT_SKRIPT)

    def test_adresse_und_speicher(self):
        self.assertEqual(konstante("ADRESSE_START", self.js), "#/start")
        self.assertEqual(konstante("UEBERSICHT_SPEICHER", self.js), "ho_uebersicht")
        self.assertEqual(konstante("KUERZEL_UEBERSICHT", self.js), "uebersicht")

    def test_seitenschluessel_start(self):
        self.assertEqual(knoten('BEREICHE[0][0]'), SEITE_START)
        self.assertEqual(knoten('BEREICHE[0][2][0][0]'), SEITE_START)
        self.assertRegex(self.js, r"const NAMEN = \{\s*start:")

    def test_hilfe_schluessel(self):
        hilfe = webtext.lesen("seiten/hilfe.js")
        for schluessel in ("uebersicht", "uebersicht_karten", "uebersicht_anordnen"):
            self.assertRegex(hilfe, rf"\n\s*{schluessel}: \{{titel:")

    def test_andere_uebersichten_bleiben(self):
        grundlage = webtext.lesen("grundlage.js")
        self.assertIn('jahr: "Jahresübersicht"', grundlage)
        self.assertIn('steuer: "Homeoffice-Übersicht"', grundlage)
        self.assertIn("Was steht in der Homeoffice-Übersicht?", webtext.lesen("seiten/hilfe.js"))
        for datei, muster in BLEIBT:
            self.assertRegex(webtext.lesen(datei), muster, datei)


class Doku(unittest.TestCase):
    """T5: Anleitungen nennen die Seite mit ihrem neuen Namen (Wiki und Vault liegen außerhalb des Repos, hier nicht geprüft)."""

    def test_doku_nennt_live_stand(self):
        fehlt = [d for d in doku_dateien() if NAME_NEU not in normal((WURZEL / d).read_text(encoding="utf-8"))]
        self.assertEqual(fehlt, [])


if __name__ == "__main__":
    unittest.main()
