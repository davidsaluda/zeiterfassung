# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
"""Gegentests zum Auftrag „Lizenz PolyForm Noncommercial, ohne alte MIT-Versionen“ (Entscheidung des Entwicklers 03.12.2026, ergänzt 05.12.2026).

Unabhängig vom Bauteam geschrieben: Die App steht unter PolyForm Noncommercial 1.0.0 („Source Available“, nicht Open Source nach OSI).
Kein Hinweis, dass frühere Versionen MIT bleiben; fremde Bausteine unter MIT bleiben MIT. Texte mit „MIT“ sind hier geteilt,
damit werkzeuge/urheber_ersetzen.py diese Datei nicht mit umschreibt."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WURZEL)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import urheber  # noqa: E402

M = "M" + "IT"                                                    # geteilt, siehe Modul-Beschreibung
POLYFORM = "PolyForm Noncommercial 1.0.0"
POLYFORM_IM_TEXT = re.compile(r"PolyForm Noncommercial (License )?1\.0\.0")      # Fließtext darf den amtlichen Namen mit „License“ tragen
HINWEIS_NEU = "© 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic)."
ANFANG_NEU = "© 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE)."
ANFANG_ALT_MIT = "© 2026 David Saluda. Lizenz: " + M + " (siehe LICENSE)."   # darf nirgends stehen (Wächter)
ANFANG_ALT_RECHTE = "© 2026 David Saluda. " + "Alle Rechte " + "vorbehalten."
KI = "Erstellt mit Unterstützung von KI (Claude, Anthropic)."
PFLICHTZEILE = "Required Notice: Copyright (c) 2026 David Saluda"
# SHA-256 des Lizenztexts (polyformproject/polyform-licenses 1.0.0, LF-Zeilenenden, ohne Leerraum am Anfang und Ende), 4562 Zeichen
ORIGINAL_SHA256 = "df23779e856a6e0136819f4072e903a9edcd091cbe4526e59e0fa6c4ec44bdd1"
WORT_MIT = re.compile(r"\b" + M + r"\b")                          # „MIT“ als Wort, nicht MIT_ADRESSE oder ZEITLIMIT
# Aussagen, die die App selbst Open Source nennen; ein verneinter Satz („nicht Open Source nach OSI“) bleibt erlaubt
OPEN_SOURCE_AUSSAGEN = ("ist Open Source", "Open Source unter", "## Open Source\n", "<b>Open Source</b>", "Open-Source-Version", "(Open Source")
GEWERBLICH_ERLAUBT = "auch gewerblich"
SOURCE_AVAILABLE = re.compile(r"source[- ]available", re.I)
FREMDE_TEILE = ("Baustein", "DRITTLIZENZEN", "fremd")              # Zeilen über fremde Teile dürfen deren MIT nennen
WERKZEUG_ERSETZEN = os.path.join("werkzeuge", "urheber_ersetzen.py")   # muss die alte Zeile nennen, um von ihr umzustellen (eigene Tests unten)
ANLEITUNGEN = (("README.md",), ("WEITERGABE.md",), ("ENTWICKLER.md",), ("DESKTOP.md",), ("mobil", "README.md"), ("mobil", "web", "APP-REPO.md"))
PLATTFORMEN = ("server", "desktop", "android", "browser")
DRITT_MIT = ("bottle", "Chaquopy", "pythonnet (Python.Runtime.dll)", "clr_loader (ClrLoader.dll)")   # fremde Teile, die MIT bleiben


def lesen(*teile) -> str:
    """Text einer Datei unter WURZEL (UTF-8, Zeilenenden wie in der Datei)."""
    with open(os.path.join(WURZEL, *teile), encoding="utf-8", newline="") as f:
        return f.read()


def bytes_lesen(*teile) -> bytes:
    """Inhalt einer Datei unter WURZEL als Bytes."""
    with open(os.path.join(WURZEL, *teile), "rb") as f:
        return f.read()


ARCHIV = ("tasks", "archiv", "optimierung-bis-0612.md")         # erledigte Abschnitte aus OPTIMIERUNG.md


def da(*teile) -> bool:
    """Ob die Datei im Projekt liegt (in der Weitergabe-Kopie fehlen manche)."""
    return os.path.isfile(os.path.join(WURZEL, *teile))


def lizenz_ohne_pflichtzeile() -> str:
    """LICENSE ab der zweiten Zeile, mit LF und ohne Leerraum am Rand."""
    text = lesen("LICENSE").replace("\r\n", "\n")
    return text.split("\n", 1)[1].strip() if "\n" in text else ""


class Lizenzdatei(unittest.TestCase):
    """LICENSE = Zeile „Required Notice“ und darunter wörtlich PolyForm Noncommercial 1.0.0; die Kopie in app/web/lizenzen ist byte-gleich."""

    def test_erste_zeile_ist_die_pflichtzeile(self):
        """Die Zeile „Required Notice:“ steht ganz oben (Abschnitt Notices der Lizenz verlangt sie in jeder Kopie)."""
        self.assertEqual(PFLICHTZEILE, lesen("LICENSE").replace("\r\n", "\n").split("\n", 1)[0])

    def test_rest_ist_wortgleich_mit_dem_original(self):
        """Der Rest ist Zeichen für Zeichen der Originaltext (Prüfsumme fest im Test, nicht aus dem Gedächtnis)."""
        self.assertEqual(ORIGINAL_SHA256, hashlib.sha256(lizenz_ohne_pflichtzeile().encode("utf-8")).hexdigest())

    def test_kein_mit_text_mehr(self):
        """Weder Überschrift noch Erlaubnis-Satz der alten Lizenz bleiben stehen."""
        text = lesen("LICENSE")
        self.assertNotIn(M + " License", text)
        self.assertNotIn("Permission is hereby granted", text)

    def test_pflichtzeile_nur_einmal(self):
        """Die Pflichtzeile steht einmal; die Beispielzeile im Lizenztext („Yoyodyne“) bleibt unverändert."""
        text = lesen("LICENSE")
        self.assertEqual(1, text.count(PFLICHTZEILE))
        self.assertIn("> Required Notice: Copyright Yoyodyne, Inc. (http://example.com)", text)

    def test_kopie_in_der_oberflaeche_byte_gleich(self):
        """app/web/lizenzen/Zeiterfassung-LICENSE.txt ist dieselbe Datei wie LICENSE (jede Fassung zeigt den Text)."""
        self.assertEqual(bytes_lesen("LICENSE"), bytes_lesen("app", "web", "lizenzen", "Zeiterfassung-LICENSE.txt"))

    @unittest.skipUnless(da("werkzeuge", "bauen", "weitergabe_bauen.py"), "nur im Quellprojekt")
    def test_quelltext_kopie_und_app_repo_nehmen_sie_mit(self):
        """LICENSE gehört zu STAMM_DATEIEN (Quelltext-Kopie); app_repo_bauen kopiert LIZENZ = „LICENSE“."""
        from werkzeuge.bauen import weitergabe_bauen
        self.assertEqual("LICENSE", weitergabe_bauen.LIZENZ)
        self.assertIn("LICENSE", weitergabe_bauen.STAMM_DATEIEN)


class Urheberzeile(unittest.TestCase):
    """Neue Urheberzeile in urheber.py, jeder Skript-Datei und index.html; nirgends mehr die alte mit MIT."""

    def test_hinweis_in_urheber_py(self):
        """urheber.HINWEIS ist genau der neue Text."""
        self.assertEqual(HINWEIS_NEU, urheber.HINWEIS)

    def test_index_html_traegt_die_neue_zeile(self):
        """index.html trägt den Hinweis als Kommentar in den ersten Zeilen."""
        kopf = lesen("app", "web", "index.html").splitlines()[:4]
        self.assertTrue(any(HINWEIS_NEU in z for z in kopf), kopf)

    def test_keine_datei_mit_alter_zeile(self):
        """Keine Skript-Datei, keine HTML-Seite der App trägt die Zeile „Lizenz: MIT“ (auch nicht mit <br>)."""
        from test_urheber import skript_dateien
        dateien = skript_dateien() + [os.path.join("app", "web", "index.html")]
        if da("mobil", "web", "datenschutz.html"):
            dateien.append(os.path.join("mobil", "web", "datenschutz.html"))
        alt = [rel for rel in dateien if ANFANG_ALT_MIT in lesen(rel)]
        self.assertEqual([], alt, f"{len(alt)} Dateien mit alter Zeile")


class HilfeUndDatenschutz(unittest.TestCase):
    """Hilfe-Startseite, Eintrag Datenschutz, „Über diese App“ und datenschutz.html nennen PolyForm, nirgends MIT oder Open Source."""

    @classmethod
    def setUpClass(cls):
        """Zeichnet die Hilfe je Fassung einmal (Node)."""
        from test_hilfe import hilfe
        cls.html = {p: hilfe(plattform=p)["html"] for p in PLATTFORMEN}

    def test_oben_auf_der_startseite(self):
        """Vor dem Suchfeld stehen Lizenz PolyForm und KI-Hinweis."""
        for p, html in self.html.items():
            with self.subTest(plattform=p):
                oben = html[:html.index('class="hilfe-suche"')]
                self.assertTrue(ANFANG_NEU in oben, oben[-300:])
                self.assertTrue(KI in oben, "KI-Hinweis fehlt")

    def test_eintrag_datenschutz(self):
        """Der Eintrag „Datenschutz“ nennt die neue Lizenz."""
        for p, html in self.html.items():
            with self.subTest(plattform=p):
                eintrag = re.search(r'<details class="faq" data-abschnitt="datenschutz".*?</details>', html, re.S).group(0)
                self.assertTrue(ANFANG_NEU in eintrag, "neue Zeile fehlt im Eintrag")

    def test_kein_mit_und_kein_open_source(self):
        """In keiner Fassung sagt die Hilfe „MIT“ oder nennt die App Open Source (auch nicht „frühere Versionen MIT“)."""
        for p, html in self.html.items():
            with self.subTest(plattform=p):
                self.assertIsNone(WORT_MIT.search(html), WORT_MIT.search(html) and html[WORT_MIT.search(html).start() - 80:][:160])
                self.assertEqual([], [a for a in OPEN_SOURCE_AUSSAGEN if a in html])
                self.assertNotIn(GEWERBLICH_ERLAUBT, html)

    def test_source_available_mit_link_zum_quelltext(self):
        """„Über diese App“ nennt die App „Source Available“ und behält den Link zum Quelltext."""
        for p, html in self.html.items():
            with self.subTest(plattform=p):
                self.assertTrue(SOURCE_AVAILABLE.search(html), "Source Available fehlt")
                self.assertIn("https://github.com/davidsaluda/zeiterfassung", html)

    def test_abschnitt_lizenzen_nennt_polyform(self):
        """Der Satz über die App selbst im Abschnitt „Fremde Bausteine und Lizenzen“ nennt PolyForm."""
        html = self.html["server"]
        abschnitt = re.search(r'<details class="faq lizenzen".*?</details>', html, re.S).group(0)
        self.assertTrue(POLYFORM in abschnitt, abschnitt[:300])

    @unittest.skipUnless(da("mobil", "web", "datenschutz.html"), "nur im Quellprojekt")
    def test_datenschutz_seite_der_pages(self):
        """Die Fußzeile von datenschutz.html trägt die neue Zeile (mit <br> vor dem KI-Hinweis), kein MIT."""
        text = lesen("mobil", "web", "datenschutz.html")
        fuss = re.search(r"<footer>.*?</footer>", text, re.S).group(0)
        self.assertTrue(ANFANG_NEU in fuss, fuss)
        self.assertIsNone(WORT_MIT.search(text))


class Anleitungen(unittest.TestCase):
    """README, WEITERGABE, ENTWICKLER, DESKTOP, mobil/README und die README des App-Repos: PolyForm, Source Available, kein MIT."""

    def anleitungen(self):
        """(Name, Text) der Anleitungen, die im Projekt liegen."""
        return [("/".join(t), lesen(*t)) for t in ANLEITUNGEN if da(*t)]

    def test_kein_mit_fuer_die_app(self):
        """Kein „MIT“ als Wort für die App: weder als ihre Lizenz noch als „frühere Versionen bleiben MIT“ (Zeilen über fremde Bausteine ausgenommen)."""
        for name, text in self.anleitungen():
            with self.subTest(datei=name):
                zeilen = [z for z in text.splitlines() if WORT_MIT.search(z) and not any(f in z for f in FREMDE_TEILE)]
                treffer = [z[:160] for z in zeilen]
                self.assertEqual([], treffer)

    def test_keine_open_source_aussage_und_nicht_gewerblich(self):
        """Keine Datei nennt die App Open Source oder erlaubt gewerbliche Nutzung."""
        for name, text in self.anleitungen():
            with self.subTest(datei=name):
                self.assertEqual([], [a for a in OPEN_SOURCE_AUSSAGEN if a in text])
                self.assertNotIn(GEWERBLICH_ERLAUBT, text)

    def test_jede_nennt_polyform_mit_link_auf_license(self):
        """Jede Anleitung nennt PolyForm Noncommercial 1.0.0 und verlinkt LICENSE."""
        for name, text in self.anleitungen():
            with self.subTest(datei=name):
                self.assertTrue(POLYFORM_IM_TEXT.search(text), f"{name}: PolyForm fehlt")
                self.assertTrue(re.search(r"\]\((\.\./)?LICENSE\)", text), f"{name}: Link auf LICENSE fehlt")

    @unittest.skipUnless(da("WEITERGABE.md"), "nur im Quellprojekt")
    def test_weitergabe_kopf_source_available(self):
        """Der Kopf der README des Quelltext-Repos sagt „Source Available“ und PolyForm."""
        kopf = lesen("WEITERGABE.md").split("\n## ")[0]
        self.assertTrue(SOURCE_AVAILABLE.search(kopf), "Source Available fehlt im Kopf")
        self.assertTrue(POLYFORM_IM_TEXT.search(kopf), "PolyForm fehlt im Kopf")


class Drittlizenzen(unittest.TestCase):
    """DRITTLIZENZEN.md: die App selbst unter PolyForm, fremde MIT-Bausteine bleiben MIT; beide Kopien byte-gleich."""

    def test_beide_kopien_byte_gleich(self):
        """Stammordner und app/web/lizenzen tragen dieselbe Datei."""
        if not da("DRITTLIZENZEN.md"):
            self.skipTest("nur im Quellprojekt")
        self.assertEqual(bytes_lesen("DRITTLIZENZEN.md"), bytes_lesen("app", "web", "lizenzen", "DRITTLIZENZEN.md"))

    def test_zeile_der_app(self):
        """Abschnitt „Die App selbst“: Zeiterfassung mit PolyForm und dem Text Zeiterfassung-LICENSE.txt."""
        text = lesen("app", "web", "lizenzen", "DRITTLIZENZEN.md")
        zeile = next(z for z in text.splitlines() if z.startswith("| Zeiterfassung |"))
        self.assertIn(f"| {POLYFORM} |", zeile)
        self.assertIn("`Zeiterfassung-LICENSE.txt`", zeile)
        self.assertIsNone(WORT_MIT.search(zeile))

    def test_einleitung_ohne_mit(self):
        """Der Satz über den eigenen Code vor der ersten Tabelle nennt PolyForm, nicht MIT."""
        text = lesen("app", "web", "lizenzen", "DRITTLIZENZEN.md")
        einleitung = text[:text.index("## Die App selbst")]
        self.assertTrue(POLYFORM in einleitung, einleitung[:300])
        self.assertIsNone(WORT_MIT.search(einleitung))

    def test_fremde_mit_bausteine_bleiben_mit(self):
        """bottle, Chaquopy, pythonnet und clr_loader stehen weiter unter MIT (nur die App wechselt)."""
        text = lesen("app", "web", "lizenzen", "DRITTLIZENZEN.md")
        for name in DRITT_MIT:
            with self.subTest(baustein=name):
                zeile = next(z for z in text.splitlines() if z.startswith(f"| {name} |"))
                self.assertIn(f"| {M} |", zeile)


class OberflaecheUndWerkzeuge(unittest.TestCase):
    """Quelltext der Oberfläche, Android-Hülle und Bau-Werkzeuge: kein MIT und kein „Open Source“ für die App (auch in Kommentaren und Commit-Texten)."""

    def dateien(self) -> list:
        """Skript- und Textdateien der Oberfläche, der Android-Hülle und der Bau-Werkzeuge (relativ zu WURZEL)."""
        orte = [("app", "web"), ("mobil", "android", "app", "src", "main"), ("werkzeuge",)]
        funde = []
        for ort in orte:
            for ordner, unter, namen in os.walk(os.path.join(WURZEL, *ort)):
                unter[:] = [u for u in unter if u not in ("lizenzen", "__pycache__", "node_modules")]   # fremde Lizenztexte bleiben, wie sie sind
                funde += [os.path.relpath(os.path.join(ordner, n), WURZEL) for n in namen
                          if n.endswith((".py", ".js", ".mjs", ".java", ".html", ".xml", ".md"))]
        return funde

    def test_kein_mit_als_wort(self):
        """„MIT“ als Wort kommt nirgends vor (die Urheberzeile ist umgestellt, Kommentare wie „(Open Source, MIT)“ sind weg)."""
        treffer = {}
        for rel in self.dateien():
            if rel == WERKZEUG_ERSETZEN:
                continue
            text = lesen(rel)
            stellen = [text[max(0, m.start() - 50):m.end() + 30] for m in WORT_MIT.finditer(text)]
            if stellen:
                treffer[rel] = stellen[:2]
        self.assertEqual({}, treffer)

    def test_keine_open_source_aussage(self):
        """Keine Datei (auch keine Workflow-Vorlage) nennt die App Open Source; Commit-Texte wie „Erste Open-Source-Version“ sind ersetzt."""
        vorlagen = os.path.join(".claude", "workflows", "vorlagen")
        namen = self.dateien() + ([os.path.join(vorlagen, n) for n in os.listdir(os.path.join(WURZEL, vorlagen))] if os.path.isdir(os.path.join(WURZEL, vorlagen)) else [])
        treffer = {rel: [a for a in OPEN_SOURCE_AUSSAGEN if a in lesen(rel)] for rel in namen if os.path.isfile(os.path.join(WURZEL, rel))}
        self.assertEqual({}, {k: v for k, v in treffer.items() if v})


class UrheberErsetzen(unittest.TestCase):
    """werkzeuge/urheber_ersetzen.py stellt die alte Zeile „Alle Rechte vorbehalten“ auf PolyForm um, idempotent; eine Zeile mit anderer Lizenz kennt es nicht."""

    def setUp(self):
        """Wegwerf-Repo mit typischen Dateien; Git kennt sie (ersetzen nimmt nur, was Git kennt)."""
        if not da("werkzeuge", "urheber_ersetzen.py"):
            self.skipTest("nur im Quellprojekt")
        from werkzeuge import urheber_ersetzen
        self.u = urheber_ersetzen
        self.ordner = tempfile.mkdtemp()
        self.dateien = {
            "a.py": f"# Zeiterfassung. {ANFANG_ALT_RECHTE} {KI}\r\n\"\"\"Doc.\"\"\"\r\n".encode("utf-8"),
            "b.html": f"<footer>{ANFANG_ALT_RECHTE}<br>{KI}</footer>\n".encode("utf-8"),
            "c.js": f"// Zeiterfassung. {ANFANG_ALT_RECHTE} {KI}\n".encode("utf-8"),
            "d.md": f"| bottle | 0.13.4 | {M} | Webserver |\nLizenz {M} der Bausteine\n".encode("utf-8"),
            "e.py": f"# Zeiterfassung. {HINWEIS_NEU}\n".encode("utf-8"),
            "CLAUDE.md": f"Urheberhinweis „{ANFANG_ALT_RECHTE}“\n".encode("utf-8"),
        }
        for name, inhalt in self.dateien.items():
            with open(os.path.join(self.ordner, name), "wb") as f:
                f.write(inhalt)
        for befehl in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", "-C", self.ordner, *befehl], check=True, capture_output=True)

    def tearDown(self):
        """Wegwerf-Repo entfernen."""
        import shutil
        shutil.rmtree(getattr(self, "ordner", ""), ignore_errors=True)

    def inhalt(self, name: str) -> bytes:
        """Bytes der Datei name im Wegwerf-Repo."""
        with open(os.path.join(self.ordner, name), "rb") as f:
            return f.read()

    def test_kein_muster_mit_anderer_lizenz(self):
        """Kein altes Muster nennt eine Lizenz (Entscheidung des Entwicklers 06.12.2026: nur PolyForm, keine früheren Lizenzstände)."""
        self.assertEqual([], [a for a in self.u.ALTE if b"Lizenz" in a or M.encode() in a])

    def test_alte_zeile_wird_polyform_und_crlf_bleibt(self):
        """Python-Kopf mit CRLF: nur der Text wechselt, die Zeilenenden bleiben."""
        self.u.ersetzen(self.ordner)
        self.assertEqual(f"# Zeiterfassung. {HINWEIS_NEU}\r\n\"\"\"Doc.\"\"\"\r\n".encode("utf-8"), self.inhalt("a.py"))

    def test_fassung_mit_br(self):
        """Die Fassung mit <br> (Hilfe, datenschutz.html) kommt mit."""
        self.u.ersetzen(self.ordner)
        self.assertEqual(f"<footer>{ANFANG_NEU}<br>{KI}</footer>\n".encode("utf-8"), self.inhalt("b.html"))

    def test_aeltere_zeile_alle_rechte_vorbehalten(self):
        """Die JavaScript-Kopfzeile wird ebenfalls PolyForm."""
        self.u.ersetzen(self.ordner)
        self.assertEqual(f"// Zeiterfassung. {HINWEIS_NEU}\n".encode("utf-8"), self.inhalt("c.js"))

    def test_fremdes_mit_und_ausnahmen_bleiben(self):
        """Tabellenzeilen fremder Bausteine, schon umgestellte Dateien und CLAUDE.md bleiben unverändert."""
        geaendert = self.u.ersetzen(self.ordner)
        for name in ("d.md", "e.py", "CLAUDE.md"):
            with self.subTest(datei=name):
                self.assertEqual(self.dateien[name], self.inhalt(name))
                self.assertNotIn(name, geaendert)
        self.assertEqual(["a.py", "b.html", "c.js"], sorted(geaendert))

    def test_zweiter_lauf_aendert_nichts(self):
        """Idempotent: Der zweite Lauf meldet keine Datei und lässt alle Bytes gleich."""
        self.u.ersetzen(self.ordner)
        vorher = {n: self.inhalt(n) for n in self.dateien}
        self.assertEqual([], self.u.ersetzen(self.ordner))
        self.assertEqual(vorher, {n: self.inhalt(n) for n in self.dateien})


@unittest.skipUnless(da("CLAUDE.md") and da("OPTIMIERUNG.md"), "nur im Quellprojekt")
class RegelnUndStand(unittest.TestCase):
    """CLAUDE.md nennt die neue Urheberzeile; OPTIMIERUNG.md führt die Lizenz als umgesetzt, ohne „bleiben MIT“."""

    def test_claude_md_urheberregel(self):
        """Abschnitt „Doku und Pflege“: neue Zeile, LICENSE unter PolyForm, kein MIT und keine Open-Source-Aussage."""
        text = lesen("CLAUDE.md")
        abschnitt = text[text.index("## Doku und Pflege"):text.index("## Dauerregeln")]
        self.assertTrue(f"„{HINWEIS_NEU}“" in abschnitt, "neue Urheberzeile fehlt")
        self.assertIsNone(WORT_MIT.search(abschnitt), abschnitt[:300])
        self.assertEqual([], [a for a in OPEN_SOURCE_AUSSAGEN if a in abschnitt])

    def test_optimierung_umgesetzt_ohne_alte_mit_versionen(self):
        """„Geplant“ ist zu „Umgesetzt“ geworden, die Entscheidung vom 05.12. (keine alten MIT-Versionen) steht drin."""
        text = lesen("OPTIMIERUNG.md") + (lesen(*ARCHIV) if da(*ARCHIV) else "")    # erledigte Abschnitte liegen seit 09.12.2026 im Archiv
        self.assertNotIn("## Geplant: Lizenz PolyForm", text)
        kopf = re.search(r"^## [^\n]*Lizenz PolyForm[^\n]*$", text, re.M)
        self.assertIsNotNone(kopf)
        self.assertIn("Umgesetzt", kopf.group(0))
        abschnitt = text[kopf.end():].split("\n## ")[0]
        self.assertIn("05.12.2026", abschnitt)


class Auslieferung(unittest.TestCase):
    """Der Server liefert den Lizenztext der App aus, wie die Hilfe ihn lädt; Fehler ohne Echo der Anfrage."""

    @classmethod
    def setUpClass(cls):
        """Server mit leerem Wegwerf-Ordner auf freiem Anschluss."""
        import server
        from tests.vorlage import SERVER_TAKT
        cls.httpd, _ = server.erstellen(tempfile.mkdtemp(), 0)
        threading.Thread(target=cls.httpd.serve_forever, kwargs=SERVER_TAKT, daemon=True).start()
        cls.basis = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        """Server beenden."""
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_lizenztext_der_app(self):
        """GET /lizenzen/Zeiterfassung-LICENSE.txt: 200, dieselben Bytes wie LICENSE, PolyForm statt MIT."""
        with urllib.request.urlopen(self.basis + "/lizenzen/Zeiterfassung-LICENSE.txt") as r:
            self.assertEqual(200, r.status)
            koerper = r.read()
        self.assertEqual(bytes_lesen("LICENSE"), koerper)
        self.assertIn(b"# PolyForm Noncommercial License 1.0.0", koerper)

    def test_unbekannte_datei_ohne_echo(self):
        """Ein Name mit Markup unter /lizenzen/ gibt 404; die Antwort wiederholt den Namen nicht."""
        name = "%3Cscript%3Ex%3C%2Fscript%3E.txt"
        with self.assertRaises(urllib.error.HTTPError) as fehler:
            urllib.request.urlopen(self.basis + "/lizenzen/" + name)
        self.assertEqual(404, fehler.exception.code)
        koerper = fehler.exception.read()
        self.assertNotIn(b"<script>", koerper)
        self.assertNotIn(b"script", koerper.lower())

    def test_kein_weg_aus_dem_ordner(self):
        """/lizenzen/../../LICENSE liefert nicht die Datei aus dem Stammordner (kein Pfad hinaus)."""
        try:
            with urllib.request.urlopen(self.basis + "/lizenzen/..%2F..%2F..%2FLICENSE") as r:
                koerper = r.read()
        except urllib.error.HTTPError as fehler:
            koerper = fehler.read()
        self.assertNotIn(PFLICHTZEILE.encode("utf-8"), koerper)


if __name__ == "__main__":
    unittest.main()
