# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Urheberkopf (Entscheidung 22.11.2026): Jede Skript-Datei (Python, JavaScript, Java) trägt in den ersten Zeilen den Urheberhinweis.
CSS, Gradle und erzeugte Ordner sind ausgenommen.

Sichtbar (Entscheidung des Entwicklers 24.11.2026): © und KI-Hinweis nur oben auf der Hilfe-Startseite und im Datenschutz,
nicht in der Fußzeile und nicht in den Exporten; die Fußzeile zeigt die Version und die Links „Über die App“ und „Datenschutz“."""
import hashlib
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
# PolyForm Noncommercial (Entscheidung des Entwicklers 03.12.2026): fester Text statt urheber.HINWEIS, damit eine Änderung dort den Test nicht mitzieht
LIZENZ_NAME = "PolyForm Noncommercial 1.0.0"
HINWEIS_POLYFORM = f"© 2026 David Saluda. Lizenz: {LIZENZ_NAME} (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic)."
HINWEIS_ALT = "© 2026 David Saluda. " + "Alle Rechte " + "vorbehalten."   # geteilt, damit dieser Test sich nicht selbst findet
HINWEIS_MIT = "© 2026 David Saluda. Lizenz: " + "MIT (siehe LICENSE)."     # darf nirgends stehen (Wächter); geteilt wie HINWEIS_ALT
NOTICE = "Required Notice: Copyright (c) 2026 David Saluda\n\n"           # Zeile nach Abschnitt „Notices“ der Lizenz, vor dem Text
# SHA-256 des Lizenztexts (polyformproject/polyform-licenses 1.0.0, Zeilenenden LF): beweist, dass der Text wörtlich übernommen ist
POLYFORM_SHA256 = "c0ea4a896d2c8c394b29f9427589996db826cd501c512279ff0ed3ef48fabbe5"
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


class LizenzPolyForm(unittest.TestCase):
    """PolyForm Noncommercial 1.0.0 (Entscheidung des Entwicklers 03.12.2026, ohne alte MIT-Versionen seit 05.12.2026): ein Hinweis überall,
    LICENSE im Stammordner; „Source Available“ statt Open Source."""

    def test_hinweis_nennt_polyform(self):
        """urheber.HINWEIS ist der neue Text, den jede Skript-Datei trägt."""
        self.assertEqual(HINWEIS_POLYFORM, urheber.HINWEIS)

    def test_kein_alter_hinweis_mehr(self):
        """Keine Skript-Datei, index.html und die Datenschutz-Seite tragen einen alten Hinweis („Alle Rechte vorbehalten“ oder MIT)."""
        dateien = skript_dateien() + [os.path.join("app", "web", "index.html"), os.path.join("mobil", "web", "datenschutz.html")]
        alt = [rel for rel in dateien if HINWEIS_ALT in (t := web_datei(rel)) or HINWEIS_MIT in t]
        self.assertEqual([], alt)

    def test_license_ist_polyform_woertlich(self):
        """LICENSE = Zeile „Required Notice“ des Urhebers, Leerzeile, dann der PolyForm-Text wörtlich (Prüfsumme)."""
        text = web_datei(LIZENZ_DATEI)
        self.assertTrue(text.startswith(NOTICE + "# PolyForm Noncommercial License 1.0.0\n"))
        self.assertEqual(POLYFORM_SHA256, hashlib.sha256(text[len(NOTICE):].encode("utf-8")).hexdigest())

    def test_hilfe_und_datenschutz_nennen_polyform(self):
        """Hilfe-Startseite (oben), Hilfe-Eintrag Datenschutz und datenschutz.html nennen die Lizenz PolyForm Noncommercial."""
        html = hilfe()["html"]
        self.assertIn(f"Lizenz: {LIZENZ_NAME}", html[:html.index('class="hilfe-suche"')])
        eintrag = re.search(r'<details class="faq" data-abschnitt="datenschutz".*?</details>', html, re.S).group(0)
        self.assertIn(f"Lizenz: {LIZENZ_NAME}", eintrag)
        self.assertIn(f"Lizenz: {LIZENZ_NAME}", web_datei("mobil", "web", "datenschutz.html"))

    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")
    def test_weitergabe_nennt_beitraege_einmal(self):
        """WEITERGABE.md nennt den Satz über Beiträge nur einmal (keine doppelten Abschnitte zur Lizenz)."""
        self.assertEqual(1, web_datei("WEITERGABE.md").count(BEITRAEGE))


    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "WEITERGABE.md")), "nur im Quellprojekt")
    def test_lizenzhinweis_in_den_anleitungen(self):
        """Seit 05.12.2026 Source Available (PolyForm Noncommercial): WEITERGABE.md (README des Quelltext-Repos) beginnt mit Lizenz und Links;
        README.md und die README des App-Repos (mobil/web/APP-REPO.md) verlinken den Quelltext."""
        weitergabe = web_datei("WEITERGABE.md")
        self.assertTrue(weitergabe.startswith("# Zeiterfassung\n"))
        kopf = weitergabe.split("\n## ")[0]
        for teil in ("Source Available", "[PolyForm Noncommercial License 1.0.0](LICENSE)", "https://davidsaluda.github.io/zeiterfassung-app/",
                     "https://github.com/davidsaluda/zeiterfassung-app/releases/latest", "https://github.com/davidsaluda/zeiterfassung-app/wiki",
                     "https://github.com/davidsaluda/zeiterfassung-app/issues", "Pull Request"):
            self.assertIn(teil, kopf)
        for datei in (("README.md",), ("mobil", "web", "APP-REPO.md")):
            text = web_datei(*datei)
            self.assertIn("Source Available", text, datei)
            self.assertIn("PolyForm Noncommercial", text, datei)
            self.assertNotIn("MIT", text.replace("MIT-0", ""), datei)
            self.assertIn("(https://github.com/davidsaluda/zeiterfassung)", text, datei)

    @unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "mobil", "web", "datenschutz.html")), "nur im Quellprojekt")
    def test_datenschutz_nennt_quelltext_link(self):
        """Der Link „Quelltext auf GitHub“ steht in jeder Fassung, also auch auf Pages: die Datenschutzerklärung zählt ihn bei den Links mit."""
        text = web_datei("mobil", "web", "datenschutz.html")
        self.assertIn("Links zum Wiki, zu den Releases und zum Quelltext rufen GitHub erst auf, wenn du sie antippst.", text)


@unittest.skipUnless(os.path.isfile(os.path.join(WURZEL, "werkzeuge", "urheber_ersetzen.py")), "nur im Quellprojekt")   # fehlt in der Quelltext-Kopie
class UrheberErsetzen(unittest.TestCase):
    """werkzeuge/urheber_ersetzen.py stellt den alten Hinweis „Alle Rechte vorbehalten“ auf PolyForm um, idempotent; andere Lizenzstände kennt es nicht."""

    def setUp(self):
        """Lädt das Werkzeug als Modul."""
        sys.path.insert(0, WURZEL)
        from werkzeuge import urheber_ersetzen
        self.werkzeug = urheber_ersetzen

    def test_nur_ein_alter_hinweis(self):
        """Das Werkzeug kennt nur „Alle Rechte vorbehalten“ als alten Hinweis (Entscheidung des Entwicklers 06.12.2026: keine früheren Lizenzstände)."""
        self.assertEqual((HINWEIS_ALT.encode("utf-8"),), self.werkzeug.ALTE)

    def test_alte_hinweise_werden_polyform(self):
        """Der alte Hinweis in beiden Fassungen (Kopfzeile und Hilfe mit <br>) wird zum neuen; Zeilenenden bleiben."""
        alt = f"# Zeiterfassung. {HINWEIS_ALT} Erstellt mit\r\n<p>{HINWEIS_ALT}<br>Erstellt</p>\n".encode("utf-8")
        kurz = HINWEIS_POLYFORM.split(" Erstellt")[0]                     # bis „(siehe LICENSE).“
        self.assertEqual(f"# Zeiterfassung. {kurz} Erstellt mit\r\n<p>{kurz}<br>Erstellt</p>\n".encode("utf-8"), self.werkzeug.umstellen(alt))

    def test_zweiter_lauf_aendert_nichts(self):
        """Idempotent: Ein Text mit dem neuen Hinweis bleibt, wie er ist."""
        text = f"// Zeiterfassung. {HINWEIS_POLYFORM}\n".encode("utf-8")
        self.assertEqual(text, self.werkzeug.umstellen(text))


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
        with mock.patch.object(urheber, "VERSION", urheber.PRUEFVERSION):   # gilt auch im gestempelten Stand (Kopie-Tests im Release)
            self.assertEqual(f"{urheber.VERSIONSNAME} Prüfversion (vor dem Release)", urheber.version_text(urheber.PRUEFVERSION))
        self.assertEqual("20261201.1742", urheber.version_text("20261201.1742"))   # fremde Version: keine Namen
        with open(os.path.join(WURZEL, "app", "web", "grundlage.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn(f'const PRUEFVERSION = "{urheber.PRUEFVERSION}", PRUEFVERSION_TEXT = "{urheber.PRUEFVERSION_TEXT}";', js)
        for datei in ("anlauf.js", "seiten/einstellungen_ueber.js", "seiten/hilfe.js", "darstellung.js"):   # Karte „Neue Version“ seit 09.12.2026 unter „Über die App“
            with open(os.path.join(WURZEL, "app", "web", *datei.split("/")), encoding="utf-8") as f:
                self.assertIn("versionText(", f.read(), datei)

    def test_name_nur_vor_der_eigenen_version(self):
        """Der Anzeigename (Entscheidung des Entwicklers 26.12.2026) steht nur vor der eigenen Version, nie vor einer fremden; Stempel, Vergleich
        und Prüfversion bleiben unberührt: „1.1 20261228.0300“."""
        self.assertEqual("1.1", urheber.VERSIONSNAME)
        with mock.patch.object(urheber, "VERSION", "20261228.0300"):
            self.assertEqual("1.1 20261228.0300", urheber.version_text("20261228.0300"))
            self.assertEqual("20261227.0300", urheber.version_text("20261227.0300"))
        self.assertEqual("pruefversion", urheber.PRUEFVERSION)

    def test_oberflaeche_liest_den_namen_aus_der_antwort(self):
        """grundlage.js führt keinen eigenen Namen: APP_NAME kommt aus api/version (anlauf.js); versionText setzt ihn nur vor APP_VERSION."""
        with open(os.path.join(WURZEL, "app", "web", "grundlage.js"), encoding="utf-8") as f:
            js = f.read()
        with open(os.path.join(WURZEL, "app", "web", "anlauf.js"), encoding="utf-8") as f:
            self.assertIn("APP_NAME = d.name", f.read())
        zeile = re.search(r"function versionText\(v\) \{.*?\n\}", js, re.S)[0]
        pruef = "const PRUEFVERSION = 'pruefversion', PRUEFVERSION_TEXT = 'P'; let APP_VERSION = '20261228.0300', APP_NAME = '1.1';\n" + zeile
        for ausdruck, soll in (("versionText('20261228.0300')", "1.1 20261228.0300"), ("versionText('20261227.0300')", "20261227.0300"),
                               ("versionText('pruefversion')", "P")):
            lauf = subprocess.run(["node", "-e", pruef + f"\nconsole.log({ausdruck})"], capture_output=True, text=True, encoding="utf-8", timeout=30)
            self.assertEqual(soll, lauf.stdout.strip(), lauf.stderr)
        lauf = subprocess.run(["node", "-e", pruef.replace("APP_NAME = '1.1'", "APP_NAME = ''") + "\nconsole.log(versionText('20261228.0300'))"],
                              capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual("20261228.0300", lauf.stdout.strip())   # Name unbekannt (offline, alte Antwort): nur der Stempel


class UrheberSichtbar(unittest.TestCase):
    """Prüft, wo der Urheberhinweis sichtbar ist: oben auf der Hilfe-Startseite und im Datenschutz, nicht in Fußzeile und Exporten."""
    def test_fusszeile_ohne_urheber_mit_version_und_links(self):
        """Zwei Zeilen: Version, darunter „Über die App · Datenschutz“; kein © und kein KI-Hinweis."""
        fuss = fusszeile()
        self.assertNotIn(ZEICHEN, fuss)
        self.assertNotIn("KI", fuss)
        self.assertIn('Version <span id="app-version">', fuss)
        self.assertIn('<a href="#/hilfe" data-modul="hilfe">Über die App</a><span class="fuss-strich" data-modul="hilfe"> · </span><a id="datenschutz-link" href="#/hilfe/datenschutz" data-modul="hilfe">Datenschutz</a>', fuss)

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
        """Jede Datei im Wurzelordner hat eine Endung oder beginnt mit einem Punkt; ausgenommen LICENSE (seit 01.12.2026)."""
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


# Öffentlicher Quelltext (Regel CLAUDE.md, Clean Code): jede Funktion, Methode und Klasse trägt eine kurze Beschreibung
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
    """Öffentlicher Quelltext: Leser verstehen jede Funktion ohne den ganzen Code zu lesen."""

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


class FertigeAppsLizenz(unittest.TestCase):
    """fertige-apps/LIESMICH.md geht in die Quelltext-Kopie: Sie nennt PolyForm und keinen älteren Nutzungshinweis (Release 06.12.2026)."""

    def test_liesmich_nennt_polyform(self):
        with open(os.path.join(WURZEL, "fertige-apps", "LIESMICH.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("PolyForm Noncommercial 1.0.0", text)
        self.assertNotIn("nur privat", text)
        self.assertIn("Required Notice: Copyright (c) 2026 David Saluda", text)   # Pflicht bei Weitergabe (LICENSE, Abschnitt Notices)
