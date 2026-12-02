# Zeiterfassung. © 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Urheberkopf (Entscheidung 22.11.2026): Jede Skript-Datei (Python, JavaScript, Java) trägt in den ersten Zeilen den Urheberhinweis.
CSS, Gradle und erzeugte Ordner sind ausgenommen.

Sichtbar (Entscheidung des Entwicklers 24.11.2026): © und KI-Hinweis nur oben auf der Hilfe-Startseite und im Datenschutz,
nicht in der Fußzeile und nicht in den Exporten; die Fußzeile zeigt die Version und die Links „Über die App“ und „Datenschutz“."""
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

import urheber

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_hilfe import hilfe  # noqa: E402

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ENDUNGEN = (".py", ".js", ".mjs", ".java")
AUSGENOMMEN = {".git", "build", "dist", "docs", "fertige-apps", "graphify-out", "node_modules", "__pycache__", ".codegraph", ".gradle"}
HINWEIS = urheber.HINWEIS
# Open Source (Entscheidung des Entwicklers 01.12.2026): fester Text statt urheber.HINWEIS, damit eine Änderung dort den Test nicht mitzieht
HINWEIS_MIT = "© 2026 David Saluda. Lizenz: MIT (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic)."
HINWEIS_ALT = "© 2026 David Saluda. " + "Alle Rechte " + "vorbehalten."   # geteilt, damit dieser Test sich nicht selbst findet
BEITRAEGE = "Beiträge sind willkommen"
LIZENZ_DATEI = "LICENSE"   # Name der Lizenzdatei, wie GitHub sie erkennt (ohne Endung)
KOPFZEILEN = 4          # nach Shebang oder "use strict" darf der Hinweis in den ersten Zeilen stehen


def skript_dateien() -> list:
    """Alle Skript-Dateien des Projekts (Pfad relativ zur Wurzel), ohne erzeugte Ordner."""
    funde = []
    for ordner, unter, dateien in os.walk(WURZEL):
        unter[:] = [u for u in unter if u not in AUSGENOMMEN]
        funde += [os.path.relpath(os.path.join(ordner, d), WURZEL) for d in dateien if d.endswith(ENDUNGEN)]
    return sorted(funde)


class Urheberkopf(unittest.TestCase):
    """Prüft, dass jede Skript-Datei den Urheberhinweis trägt."""
    def test_jede_skript_datei_traegt_den_hinweis(self):
        """Der Hinweis steht in den ersten Zeilen; Python vor dem Modul-Docstring als Kommentar."""
        dateien = skript_dateien()
        self.assertGreater(len(dateien), 100)
        fehlt = []
        for rel in dateien:
            with open(os.path.join(WURZEL, rel), encoding="utf-8") as f:
                kopf = [f.readline() for _ in range(KOPFZEILEN)]
            if not any(HINWEIS in z and z.lstrip().startswith(("#", "//")) for z in kopf):
                fehlt.append(rel)
        self.assertEqual(fehlt, [], f"{len(fehlt)} Dateien ohne Urheberkopf")


ZEICHEN = "©"
KI = "Erstellt mit Unterstützung von KI (Claude, Anthropic)"


def web_datei(*teile) -> str:
    """Liest eine Datei unter WURZEL als Text."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
        return f.read()


def fusszeile() -> str:
    """Die Fußzeile aus app/web/index.html (footer class="fuss")."""
    return re.search(r'<footer class="fuss">.*?</footer>', web_datei("app", "web", "index.html"), re.S).group(0)


class LizenzMit(unittest.TestCase):
    """Open Source unter MIT (Entscheidung des Entwicklers 01.12.2026): ein Hinweis überall, LICENSE im Stammordner."""

    def test_hinweis_nennt_mit(self):
        """urheber.HINWEIS ist der neue Text, den jede Skript-Datei trägt."""
        self.assertEqual(HINWEIS_MIT, urheber.HINWEIS)

    def test_kein_alter_hinweis_mehr(self):
        """Keine Skript-Datei, index.html und die Datenschutz-Seite tragen den alten Hinweis „Alle Rechte vorbehalten“."""
        dateien = skript_dateien() + [os.path.join("app", "web", "index.html"), os.path.join("mobil", "web", "datenschutz.html")]
        alt = [rel for rel in dateien if HINWEIS_ALT in web_datei(rel)]
        self.assertEqual([], alt)

    def test_license_ist_mit(self):
        """LICENSE trägt den MIT-Text im Original mit der Zeile des Urhebers."""
        text = web_datei(LIZENZ_DATEI)
        self.assertTrue(text.startswith("MIT License\n\nCopyright (c) 2026 David Saluda\n\nPermission is hereby granted, free of charge,"))
        self.assertIn('THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND', text)

    def test_hilfe_und_datenschutz_nennen_mit(self):
        """Hilfe-Startseite (oben), Hilfe-Eintrag Datenschutz und datenschutz.html nennen die Lizenz MIT."""
        html = hilfe()["html"]
        self.assertIn("Lizenz: MIT", html[:html.index('class="hilfe-suche"')])
        eintrag = re.search(r'<details class="faq" data-abschnitt="datenschutz".*?</details>', html, re.S).group(0)
        self.assertIn("Lizenz: MIT", eintrag)
        self.assertIn("Lizenz: MIT", web_datei("mobil", "web", "datenschutz.html"))

    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")
    def test_weitergabe_nennt_beitraege_einmal(self):
        """WEITERGABE.md nennt den Satz über Beiträge nur einmal (keine doppelten Abschnitte zur Lizenz)."""
        self.assertEqual(1, web_datei("WEITERGABE.md").count(BEITRAEGE))


    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")
    def test_open_source_hinweis_in_den_anleitungen(self):
        """Seit 02.12.2026 Open Source: WEITERGABE.md (README des Quelltext-Repos) beginnt wie eine Open-Source-README mit Lizenz und Links;
        README.md und die README des App-Repos (mobil/web/APP-REPO.md) verlinken den Quelltext."""
        weitergabe = web_datei("WEITERGABE.md")
        self.assertTrue(weitergabe.startswith("# Zeiterfassung\n"))
        kopf = weitergabe.split("\n## ")[0]
        for teil in ("Open Source", "[MIT-Lizenz](LICENSE)", "erste öffentliche Version", "https://davidsaluda.github.io/zeiterfassung-app/",
                     "https://github.com/davidsaluda/zeiterfassung-app/releases/latest", "https://github.com/davidsaluda/zeiterfassung-app/wiki",
                     "https://github.com/davidsaluda/zeiterfassung-app/issues", "Pull Request"):
            self.assertIn(teil, kopf)
        for datei in (("README.md",), ("mobil", "web", "APP-REPO.md")):
            text = web_datei(*datei)
            self.assertIn("Open Source", text, datei)
            self.assertIn("(https://github.com/davidsaluda/zeiterfassung)", text, datei)

    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "mobil", "web", "datenschutz.html")), "nur im Quellprojekt")
    def test_datenschutz_nennt_quelltext_link(self):
        """Der Link „Quelltext auf GitHub“ steht in jeder Fassung, also auch auf Pages: die Datenschutzerklärung zählt ihn bei den Links mit."""
        text = web_datei("mobil", "web", "datenschutz.html")
        self.assertIn("Links zum Wiki, zu den Releases und zum Quelltext rufen GitHub erst auf, wenn du sie antippst.", text)


class Pruefversion(unittest.TestCase):
    """Plan 8a: Bis zum Release trägt jeder Stand dieselbe feste Prüfversion; die echte Version setzt release.py erst vor dem Packen."""

    def test_fester_text_ohne_zahl(self):
        """PRUEFVERSION ist ein fester Text ohne Ziffern (kein Commit, Datum oder Zähler), nur ASCII (Adresse ?v=, Kopf X-Version, ETag)."""
        self.assertRegex(urheber.PRUEFVERSION, r"^[a-z]+$")

    def test_version_ist_pruefversion_oder_echt(self):
        """VERSION ist die Prüfversion oder (nach dem Stempeln im Release) JJJJMMTT.HHMM; VEROEFFENTLICHT immer JJJJMMTT.HHMM."""
        self.assertTrue(urheber.VERSION == urheber.PRUEFVERSION or re.fullmatch(r"\d{8}\.\d{4}", urheber.VERSION), urheber.VERSION)
        self.assertRegex(urheber.VEROEFFENTLICHT, r"^\d{8}\.\d{4}$")

    def test_android_liest_die_zeile_version(self):
        """build.gradle liest nur die Zeile VERSION (nicht PRUEFVERSION) und gibt der Prüfversion versionCode 1, sonst JJJJMMTT.HHMM als Zahl."""
        with open(os.path.join(WURZEL, "mobil", "android", "app", "build.gradle"), encoding="utf-8") as f:
            gradle = f.read()
        lesen = re.search(r"=~ /(.+?)/\)\[0\]\[1\]", gradle)[1]
        self.assertEqual(urheber.VERSION, re.search(lesen, f'PRUEFVERSION = "{urheber.PRUEFVERSION}"\nVERSION = "{urheber.VERSION}"\n')[1])
        self.assertIn("versionCode appVersionCode", gradle)
        self.assertRegex(gradle, r'appVersion ==~ /\\d\{8\}\\\.\\d\{4\}/ \? .+ : 1\n')

    def test_anzeige_verstaendlich(self):
        """Die Prüfversion erscheint als verständlicher Satz, eine echte Version als Nummer; App (grundlage.js) und Exporte nutzen denselben Text."""
        self.assertEqual("Prüfversion (vor dem Release)", urheber.version_text(urheber.PRUEFVERSION))
        self.assertEqual("20261201.1742", urheber.version_text("20261201.1742"))
        with open(os.path.join(WURZEL, "app", "web", "grundlage.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn(f'const PRUEFVERSION = "{urheber.PRUEFVERSION}", PRUEFVERSION_TEXT = "{urheber.PRUEFVERSION_TEXT}";', js)
        for datei in ("anlauf.js", "seiten/einstellungen_ueber.js", "seiten/einstellungen_geraete.js", "seiten/hilfe.js", "darstellung.js"):
            with open(os.path.join(WURZEL, "app", "web", *datei.split("/")), encoding="utf-8") as f:
                self.assertIn("versionText(", f.read(), datei)


class UrheberSichtbar(unittest.TestCase):
    """Prüft, wo der Urheberhinweis sichtbar ist: oben auf der Hilfe-Startseite und im Datenschutz, nicht in Fußzeile und Exporten."""
    def test_fusszeile_ohne_urheber_mit_version_und_links(self):
        """Zwei Zeilen: Version, darunter „Über die App · Datenschutz“; kein © und kein KI-Hinweis."""
        fuss = fusszeile()
        self.assertNotIn(ZEICHEN, fuss)
        self.assertNotIn("KI", fuss)
        self.assertIn('Version <span id="app-version">', fuss)
        self.assertIn('<a href="#/hilfe">Über die App</a><span class="fuss-strich"> · </span><a id="datenschutz-link" href="#/hilfe/datenschutz">Datenschutz</a>', fuss)

    def test_exporte_ohne_urheber(self):
        """FUSS (Seitenfuß) und VERMERK (Zeile am Ende) der Exporte nennen nur App und Version."""
        for text in (urheber.FUSS, urheber.VERMERK):
            self.assertNotIn(ZEICHEN, text)
            self.assertNotIn("KI", text)
            self.assertIn(urheber.version_text(urheber.VERSION), text)

    def test_hilfe_startseite_oben(self):
        """© und KI-Hinweis stehen oben auf der Hilfe-Startseite, vor dem Suchfeld."""
        html = hilfe()["html"]
        suche = html.index('class="hilfe-suche"')
        self.assertIn(ZEICHEN, html[:suche])
        self.assertIn(KI, html[:suche])
        self.assertNotIn(ZEICHEN, html[html.index("<h2>Über diese App</h2>"):])   # nicht doppelt in „Über diese App“

    def test_datenschutz_eintrag(self):
        """Der Hilfe-Eintrag „Datenschutz“ trägt © und KI-Hinweis."""
        html = hilfe()["html"]
        eintrag = re.search(r'<details class="faq" data-abschnitt="datenschutz".*?</details>', html, re.S).group(0)
        self.assertIn(ZEICHEN, eintrag)
        self.assertIn(KI, eintrag)

    def test_fusslink_trifft_den_eintrag_in_jeder_fassung(self):
        """„Datenschutz“ der Fußzeile (#/hilfe/datenschutz) öffnet in jeder Fassung den Eintrag, nicht nur die Startseite."""
        for plattform in ("server", "desktop", "android", "browser"):
            with self.subTest(plattform=plattform):
                self.assertIn('data-abschnitt="datenschutz" open', hilfe(plattform=plattform, HASH="#/hilfe/datenschutz")["html"])

    def test_datenschutz_seite_der_pages(self):
        """Die Datenschutzerklärung der Pages-Seite (mobil/web/datenschutz.html) trägt sichtbar © und KI-Hinweis."""
        fuss = re.search(r"<footer>.*?</footer>", web_datei("mobil", "web", "datenschutz.html"), re.S).group(0)
        self.assertIn(ZEICHEN, fuss)
        self.assertIn(KI, fuss)


class WurzelOhneDateiOhneEndung(unittest.TestCase):
    """Plan 12c: Eine kaputte Umleitung in PowerShell („> D:\…“ an falscher Stelle) legte die Datei „D“ im Wurzelordner an, die fast ins Git
    kam. Im Wurzelordner liegt keine Datei ohne Endung (Punktdateien wie .gitignore ausgenommen)."""

    def test_keine_datei_ohne_endung(self):
        """Jede Datei im Wurzelordner hat eine Endung oder beginnt mit einem Punkt; ausgenommen LICENSE (MIT, seit 01.12.2026)."""
        ohne = [n for n in os.listdir(WURZEL) if os.path.isfile(os.path.join(WURZEL, n)) and not n.startswith(".") and not os.path.splitext(n)[1]
                and n != LIZENZ_DATEI]
        self.assertEqual([], ohne, "Datei ohne Endung im Wurzelordner, wohl eine kaputte Umleitung: löschen")


# Personenname (Auftrag des Entwicklers): der Vorname steht in keiner Datei; geteilt, damit dieser Test sich nicht selbst findet
VORNAME = re.compile(r"(?i)\b" + "da" + r"ves?\b")
BINAER_PROBE = 8192   # so viele Bytes reichen, um ein Nullbyte einer Binärdatei zu finden


def repo_dateien() -> list:
    """Alle Dateien, die Git im Repo führt (Pfad relativ zur Wurzel); leer, wenn kein Git-Repo vorliegt."""
    try:
        aus = subprocess.run(["git", "ls-files", "-z"], cwd=WURZEL, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [p for p in aus.decode("utf-8").split("\0") if p]


def text_oder_none(pfad: str):
    """Inhalt einer Textdatei; None bei Binärdatei (Nullbyte am Anfang) oder fehlender Datei."""
    try:
        with open(os.path.join(WURZEL, pfad), "rb") as f:
            roh = f.read()
    except OSError:
        return None
    return None if b"\0" in roh[:BINAER_PROBE] else roh.decode("utf-8", errors="replace")


class NamenNirgends(unittest.TestCase):
    """Prüft, dass kein Vorname des Entwicklers in Textdateien steht."""
    def test_kein_vorname_in_textdateien(self):
        """Keine Textdatei im Repo nennt den Vornamen des Entwicklers (Code, Kommentare, Tests, Doku, Aufträge)."""
        dateien = repo_dateien()
        if not dateien:
            self.skipTest("kein Git-Repo")
        funde = [f"{p}:{n}" for p in dateien if (text := text_oder_none(p)) is not None
                 for n, zeile in enumerate(text.splitlines(), 1) if VORNAME.search(zeile)]
        self.assertEqual([], funde[:20], f"{len(funde)} Stellen mit Vornamen: umformulieren („des Entwicklers“)")


# Open Source (Regel CLAUDE.md, Clean Code): jede Funktion, Methode und Klasse trägt eine kurze Beschreibung
JS_ENDUNGEN = (".js", ".mjs")
JS_FUNKTION = re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)")
BAU_ORDNER = ("build/", "docs/")   # gebaut: build/ und in der Quelltext-Kopie die fertige Web-App docs/ (mit fremdem Pyodide)


def _ohne_docstring_py(pfad: str, text: str) -> list:
    """Funktionen und Klassen einer Python-Datei ohne Docstring als „Datei:Zeile Name“; Testmethoden (test…) in tests/ zählen nicht."""
    import ast
    im_test = pfad.startswith("tests/")
    return [f"{pfad}:{k.lineno} {k.name}" for k in ast.walk(ast.parse(text))
            if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and ast.get_docstring(k) is None and not (im_test and k.name.startswith("test"))]


def _ohne_kommentar_js(pfad: str, text: str) -> list:
    """Benannte JavaScript-Funktionen ohne `//`- oder `*/`-Zeile direkt davor als „Datei:Zeile Name“."""
    zeilen = text.splitlines()
    funde = []
    for i, zeile in enumerate(zeilen):
        treffer = JS_FUNKTION.match(zeile)
        davor = zeilen[i - 1].strip() if i else ""
        if treffer and not (davor.startswith("//") or davor.endswith("*/")):
            funde.append(f"{pfad}:{i + 1} {treffer.group(1)}")
    return funde


def beschreibung_fehlt(dateien: list) -> list:
    """Alle Stellen ohne Beschreibung in den gegebenen .py-, .js- und .mjs-Dateien (ohne build/)."""
    funde = []
    for pfad in dateien:
        if not pfad.endswith((".py",) + JS_ENDUNGEN) or pfad.startswith(BAU_ORDNER) or (text := text_oder_none(pfad)) is None:
            continue
        if pfad.endswith(".py"):
            funde += _ohne_docstring_py(pfad, text)
        elif pfad.endswith(JS_ENDUNGEN):
            funde += _ohne_kommentar_js(pfad, text)
    return funde


class JedeFunktionBeschrieben(unittest.TestCase):
    """Open Source: Leser verstehen jede Funktion ohne den ganzen Code zu lesen."""

    def test_gebaute_web_app_zaehlt_nicht(self):
        """02.12.2026: In der Quelltext-Kopie liegt unter docs/ die gebaute Web-App samt fremdem Pyodide; deren Funktionen sind nicht unsere."""
        with mock.patch(__name__ + ".text_oder_none", lambda pfad: "function f() {}"):
            self.assertEqual([], beschreibung_fehlt(["docs/pyodide/pyodide.asm.mjs"]))
            self.assertEqual(["app/web/x.js:1 f"], beschreibung_fehlt(["app/web/x.js"]))

    def test_jede_funktion_hat_eine_beschreibung(self):
        """Python mit Docstring, JavaScript mit Kommentar direkt über `function name`; in tests/ ohne Testmethoden."""
        dateien = repo_dateien()
        if not dateien:
            self.skipTest("kein Git-Repo")
        funde = beschreibung_fehlt(dateien)
        self.assertEqual([], funde, f"{len(funde)} Stellen ohne Beschreibung")


if __name__ == "__main__":
    unittest.main()
